"""Spec/Plan-Workflow consistency parser and checks (design §7.3, D9).

Two layers live here:

1. ``parse_plan_ledger`` — reads the human-readable ledger of a plan document
   (checkbox list + ``Status:`` header) and exposes it as structured data. The
   plan/ledger view is the human-readable recovery source; the machine-readable
   recovery source is the :class:`~lib.checkpoint.CheckpointStore` round-trip
   (D2).
2. ``check_spec_plan_workflow`` — the standalone validator behind
   ``sync.py --validate-spec-plan`` (F12). It scans the consumer project's
   spec/plan/spike artifacts and reports findings for required sections,
   placeholders, traceability, approval markers, ledger format and the plan
   dependency graph (F6 — graph validator only, ``execute_plan`` is out of
   scope). When the master switch resolves to ``false`` it is a no-op and
   returns ``[]`` (§10.1).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .report import Finding, Severity
from .ledger_drift import check_ledger_drift as _check_ledger_drift
from ..approval import (
    APPROVED_STATUS_RE,
    PROVENANCE_RE,
    is_valid_iso_date,
    provenance_line_numbers,
    resolve_approval_mode,
    status_date,
)
from ..plan_blocks import (
    checkbox_states,
    iter_task_blocks,
    section_lines,
    unclosed_fence_line,
    without_fenced_blocks,
)
from ..plan_identity import TASK_HEADER_RE, normalize_task_id

if TYPE_CHECKING:
    from ..orchestration import FanoutTask

REQUIRED_SPEC_SECTIONS = (
    "## Problem", "## Ziel", "## Nicht-Ziele", "## Interface Contracts",
    "## Datenfluss", "## Acceptance Criteria", "## Offene Fragen",
    "## Trace-Anker",
)
REQUIRED_PLAN_SECTIONS = (
    "**Goal:**", "**Architecture:**", "**Tech Stack:**", "**Spec:**",
    "## Global Constraints", "## File Structure", "pipeline_stages",
)

_WORKFLOW_BLOCK = "spec-plan-workflow"
_DEFAULT_INCLUDE = ("*.md",)
_DEFAULT_SPECS_DIR = "docs/specs"
_DEFAULT_PLANS_DIR = "docs/plans"
_DEFAULT_SPIKES_DIR = "docs/spikes"

#: Framework-owned conventions; deliberately NOT read from
#: ``artifact-locations.legacy[]`` (that list serves the ``legacy-write``
#: baseline check and has different semantics — two consumers would drift).
LEGACY_SPEC_DIRS: tuple[str, ...] = (
    "docs/superpowers/specs",
    "docs/specifications",
    "docs/design",
)

#: Legacy plan storage (#1510). Each legacy candidate carries a role that
#: selects its canonical comparison class: specs -> ``classes.specs.path``,
#: plans -> ``classes.plans.path``.
LEGACY_PLAN_DIRS: tuple[str, ...] = (
    "docs/superpowers/plans",
)

# Template name patterns (design §5.1 M6-cr): a file is a workflow artifact only
# when it matches exactly one of these; anything else is legacy (WARNING).
_SPIKE_RE = re.compile(r".*-spike\.md$")
_DESIGN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-.+-design\.md$")
_SPEC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-.+-spec\.md$")
_DATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")

# Hyphen-aware task header. The single source of truth lives in
# ``plan_identity`` so parser, ledger writer and validator cannot drift (IC-07).
_TASK_HEADER_RE = TASK_HEADER_RE
# Looser dialect detector (`### T1 — x`, `## Task 1:`); only feeds the approval
# gate and the no-tasks warning, never the ledger parser.
_TASK_LIKE_HEADER_RE = re.compile(
    r"(?m)^#{2,4}[ \t]+(?:Task[ \t]+)?T?[0-9]+[A-Za-z0-9._-]*[ \t]*(?::|[—–)-])"
)

_AGENT_FIELD_RE = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?Agent:(?:\*\*)?[ \t]*([\w.-]+)"
)
_DEPENDS_RE = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?Depends on:(?:\*\*)?[ \t]*(.+?)[ \t]*$"
)
_FILES_FIELD_RE = re.compile(r"\b(?:Modify|Create):[ \t]*`?([^\s,;`)]+)`?")
# Issue #848: the ``Files:`` sub-block is the ONLY ownership source. The block
# runs from the ``Files:`` header (bold or plain, like the sibling parsers) up
# to the next KNOWN task field header (``Interfaces:``, ``Agent:``,
# ``Depends on:``, ...), also bold or plain. Prose and ``Interfaces:`` paths
# must not count.
_FILES_HEADER_RE = re.compile(r"(?im)^[ \t]*(?:\*\*)?Files:(?:\*\*)?[ \t]*")
# Restrict the boundary to the task field headers actually used in
# ``writing-plans.md`` and ``docs/plans/**`` (a ``Files:`` block is a short list
# of ``Modify:``/``Create:`` lines). A bold/plain label outside this set — e.g.
# an in-block ``**Note:**`` — must NOT truncate the ownership block.
_FIELD_HEADER_RE = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?(?:Interfaces|Agent|Depends on|Steps|Acceptance|"
    r"Verify|Provider-Agnostik|Ziel-AK|Verifikation|Akzeptanz|Kontext|Ziel|"
    # #1004 IC-8: the parallel-matrix fields terminate the ownership block too,
    # so ``**Parallel with:**`` (etc.) can never turn its text into ownership.
    r"Parallel with|Conflicts with|Phase|PR|Review-Findings|Verification)"
    r":(?:\*\*)?[ \t]*"
)
_SPEC_FIELD_RE = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?Spec:(?:\*\*)?[ \t]*(.+?)[ \t]*$"
)
_SPEC_ID_RE = re.compile(r"spec-id:[ \t]*([A-Za-z0-9._-]+)")
# Approval marker: `> Status: APPROVED` and bold `**Status:** APPROVED` both
# count (real design docs use the bold form; carry-forward from Task 9 review).
# Single source: lib/approval.py -- the ledger writer uses the same regex so
# writer and validator can never diverge (issue #1337).
_APPROVED_RE = APPROVED_STATUS_RE
_PLACEHOLDER_PATTERNS = (
    ("TODO", re.compile(r"\bTODO\b")),
    ("TBD", re.compile(r"\bTBD\b")),
    ("<platzhalter>", re.compile(re.escape("<platzhalter>"))),
    ("...", re.compile(r"(?m)^[ \t]*\.\.\.[ \t]*$")),
    (
        "empty Interfaces",
        re.compile(r"(?m)^[ \t]*(?:\*\*)?Interfaces:(?:\*\*)?[ \t]*$"),
    ),
)

# #1004 IC-1/IC-8: the plan-matrix task fields. ``Phase`` and ``PR`` share one
# line in the contract (``**Phase:** P1 · **PR:** PR-1``), so a field value is
# cut at the next bold sibling label instead of at the end of the line.
_FIELD_LABEL_SPLIT_RE = re.compile(r"[ \t]*·[ \t]*(?=\*\*[A-Za-z][\w-]*:\*\*)")
#: A line-leading field label (``**Verification:**``, ``Review-Findings:``).
#: Ends the region of the field above it (review R2). Labels may contain blanks
#: (``Depends on``, ``Parallel with``).
_FIELD_LABEL_LINE_RE = re.compile(
    r"^[ \t]*(?:\*\*)?[A-Za-z][\w-]*(?:[ \t][A-Za-z][\w-]*)*:(?:\*\*)?"
)
_TASK_ID_TOKEN_RE = re.compile(r"task-\d+|\d+")
#: The IC-1 task-contract fields that only a plan declaring the new contract
#: carries. Their presence (not their validity) is the gate that keeps legacy
#: plans silent (R3): a plan without any of them is never audited here.
_CONTRACT_FIELD_LABELS: tuple[str, ...] = (
    "Parallel with", "Conflicts with", "Phase", "PR",
    "Review-Findings", "Verification",
)
#: Values that spell "none" in an IC-1 field. ``—`` is the contract marker;
#: the ASCII/word variants are tolerated so a plan is not flagged for spelling
#: (IC-1: ``—`` marks "keine" and is not a placeholder).
_NONE_FIELD_VALUES = frozenset({"—", "–", "-", "--", "none", "keine", "n/a", "— —"})

#: IC-3/IC-5/AC-6 structural markers. The section name is the contract's
#: literal heading (``writing-plans.md``); an added suffix (``(Wellen)``,
#: ``— Scheduling``) is tolerated, only the name is binding. The phase table is
#: identified by its ``Phase`` + ``Tasks`` + ``PR``/``Gate`` header cells, so
#: neither the wave table, the task-group overview nor the task overview table
#: can be mistaken for it (review F1/F6/F7).
_PARALLEL_SECTION_RE = re.compile(
    r"(?im)^##[ \t]+Parallelisierungs-Matrix\b[^\n]*$"
)
#: Header cells of the phase table, compared through
#: :func:`_normalize_header_cell` (lowercase, decoration and separators
#: stripped). The task-list cell names the tasks, the boundary cell names the
#: phase gate — the contract's ``| Phase | PR | Tasks | Gate |`` carries both.
_PHASE_TABLE_TASK_HEADERS = frozenset({"tasks", "taskids", "tasksids"})
_PHASE_TABLE_GATE_HEADERS = frozenset({"pr", "prs", "gate", "gates"})
_INTERFACES_HEADER_RE = re.compile(r"(?im)^[ \t]*(?:\*\*)?Interfaces:(?:\*\*)?")
_TABLE_SEPARATOR_RE = re.compile(r"[ \t]*\|[-: |]+\|[ \t]*")

#: F2/R5 phase identity. Only the *leading* phase token is normalized: ``P1``,
#: ``Phase 1``, ``P1 — Demo`` and ``P1 - Demo`` name phase 1, while ``P1`` and
#: ``P2`` stay two phases. The token is a number, a Roman numeral or a letter
#: (review F3) and must end at a word boundary, so a spelled-out phase keeps its
#: word key. The first version cut the key at the first dash/whitespace run,
#: which collapsed ``Phase 1`` and ``Phase 2`` into ``phase`` and let one
#: phase's deferral close the other (review R5).
_PHASE_TOKEN_RE = re.compile(
    r"^(?:phase|p)[ \t]*[-–—]?[ \t]*(\d+|[ivxlcdm]+|[a-z])\b", re.IGNORECASE
)
#: Fallback for a phase value without a numeric ``P``/``Phase`` token: cut the
#: decoration at the first dash/whitespace run.
_PHASE_KEY_SPLIT_RE = re.compile(r"[ \t]*[—–-][ \t]*|[ \t]+")
#: Leading ``Phase``/``P`` word of a spelled-out phase value, dropped before the
#: name is used as the key (``Phase: Fundament`` -> ``fundament``).
_PHASE_LEAD_WORD_RE = re.compile(r"(?i)(?:phase|p)\b[ \t]*")

#: IC-4 finding ids reuse the SE-cascade format
#: (``rules/1-generic/se-cascade-review-lifecycle.md:23-25``). A *declared*
#: finding is an id followed by a disposition; every other occurrence inside a
#: ``Review-Findings:`` field is a *reference* that must point at a declared
#: finding. Both sets are built from the field regions only (review F3): a
#: fenced example or a prose ``fixed`` elsewhere must not count as a
#: declaration.
_REVIEW_FINDING_ID_RE = re.compile(r"RVW-\d{4}-\d{2}-\d{2}-\d+-[A-Za-z0-9]+")
_REVIEW_DISPOSITION_RE = re.compile(r"\b(fixed|accepted|deferred)\b", re.IGNORECASE)


@dataclass(frozen=True)
class PlanTaskContract:
    """The ten-field view of one ``### Task`` block (IC-1, IC-8).

    A **side object**: the plan document contract is read into this shape
    without adding fields to :class:`~lib.orchestration.FanoutTask` (spec
    "Nicht-Ziele": no dataclass/schema change). :func:`_parse_plan_tasks`
    keeps returning ``FanoutTask`` for the graph validator; the parallel
    matrix and the task-contract checks read this object.

    Empty strings mean "field absent", not "no value declared": the contract
    spells "none" as ``—``, which is preserved verbatim.
    """

    task_id: str
    target_agent: str
    prompt: str
    files_touched: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    parallel_with: tuple[str, ...] = ()
    conflicts_with: tuple[str, ...] = ()
    phase: str = ""
    pr: str = ""
    review_findings: str = ""
    verification: str = ""


def parse_plan_ledger(plan_path: Path, text: str | None = None) -> dict:
    """Parse a plan's checkbox ledger and ``Status:`` header.

    Checkbox scope (review R6): when the document declares task blocks, only
    the checkboxes *inside* those blocks count — the same bound
    :func:`parse_task_ledgers` uses, so the document view and the per-task view
    cannot disagree about a plan's completeness. A trailing checklist such as
    ``## Self-Review`` is no task step and must not keep a finished plan
    "incomplete". A fenced example checkbox counts for neither (review F4): the
    fence scan in :mod:`lib.plan_blocks` decides that for the writer and both
    parsers alike. A document without a single task header falls back to the
    whole text (legacy plan), which is what the writer's round-trip guarantee
    is stated against.

    *text* is the already-read document when the caller has it, so the file is
    not read from disk a second time.
    """
    if text is None:
        text = plan_path.read_text(encoding="utf-8") if plan_path.exists() else ""
    blocks = iter_task_blocks(text)
    if blocks:
        states = tuple(
            state
            for block in blocks
            for state in checkbox_states(
                text, start=block.header_start, end=block.end,
            )
        )
    else:
        states = checkbox_states(text)
    checked = sum(1 for box in states if box.lower() == "x")
    match = re.search(r"^\s*>?\s*Status:\s*(.+?)\s*$", text, flags=re.MULTILINE)
    status = match.group(1).strip() if match else None
    return {
        "checkboxes": len(states),
        "checked": checked,
        "complete": bool(states) and checked == len(states),
        "status": status,
    }


def parse_task_ledgers(plan_path: Path, text: str | None = None) -> dict:
    """Return the per-task ledger counts of a plan document.

    Blocks come from the shared section-bounded, fence-aware splitter
    (:func:`lib.plan_blocks.iter_task_blocks`), the same one the ledger writer
    uses: a block ends at the next task header, at the next ``##`` section
    heading or at EOF, and headings inside fenced code blocks are ignored
    (review R1/R4/R6). Inside a block only line-leading ``- [ ]`` / ``- [x]``
    checkboxes outside fenced code blocks are counted (review F4): a fenced
    example checkbox is no task step, and the ledger writer treats it the same
    way. Task ids are normalized with
    :func:`~lib.plan_identity.normalize_task_id`.

    Result: ``{"<task-id>": {"total": int, "checked": int, "complete": bool,
    "start": int, "end": int}}`` where ``start``/``end`` are character offsets
    of the whole block (the matching header up to the block end).

    *text* is the already-read document when the caller has it, so the file is
    not read from disk a second time.
    """
    if text is None:
        text = plan_path.read_text(encoding="utf-8") if plan_path.exists() else ""
    ledgers: dict = {}
    for block in iter_task_blocks(text):
        states = checkbox_states(
            text, start=block.header_start, end=block.end,
        )
        checked = sum(1 for box in states if box.lower() == "x")
        ledgers[block.task_id] = {
            "total": len(states),
            "checked": checked,
            "complete": bool(states) and checked == len(states),
            "start": block.header_start,
            "end": block.end,
        }
    return ledgers


def check_spec_plan_workflow(
    project_root: Path,
    config: dict | None = None,
    *,
    agent_meta_root: Path | None = None,
    changed_files: set[str] | None = None,
) -> list[Finding]:
    """Validate the consumer project's spec/plan workflow artifacts.

    Checks: required sections (incl. ``pipeline_stages``), no-placeholder,
    spec↔plan↔task↔test traceability, approval markers, ledger checkbox
    format, the plan dependency graph (``FanoutPlan``/``validate_plan``), the
    plan parallel matrix (#1004: ``Parallel with``/``Conflicts with`` groups
    via ``lib.orchestration.validate_parallel_matrix``), the IC-1/IC-3/IC-5
    task contract and the IC-4 review findings.
    An unreadable artifact is reported once (``spec_plan_unreadable``,
    WARNING) and excluded from every content check instead of being evaluated
    as an empty document (B19).

    Effective activation via the Plan-Modus bundle aspect
    ``consistency-noop`` (``resolve_spec_plan_bundle(...)``); when it resolves
    to ``false`` this is a no-op that returns ``[]`` (§10.1).
    """
    project_root = Path(project_root)
    if config is None:
        config = _load_config(project_root)
    if not isinstance(config, dict):
        config = {}

    root = _resolve_agent_meta_root(project_root, agent_meta_root)
    dod = _resolve_dod(config, root)
    bundle = _spec_plan_bundle(config, root, dod)
    if not bundle.get("consistency-noop"):
        return []

    block = config.get(_WORKFLOW_BLOCK)
    if not isinstance(block, dict):
        block = {}

    required = bool(dod.get("spec-plan-required", False))
    # Single source: the resolved `dod-traceability` aspect (seed AND the DoD
    # flag). Reading the raw DoD key here would let aspect and enforcement drift.
    task_test_traceability = bool(bundle["dod-traceability"])

    findings: list[Finding] = []
    artifacts = _collect_artifacts(project_root, block, changed_files, findings)
    texts = _load_texts(project_root, artifacts, findings)
    # An unreadable artifact is reported once and then excluded: evaluating it
    # as an empty document would fabricate missing-section/placeholder findings
    # for a file nobody could read (B19).
    readable = [(path, role) for path, role in artifacts if path in texts]

    specs = [path for path, role in readable if role == "spec"]
    plans = [path for path, role in readable if role == "plan"]

    _check_required_sections(project_root, readable, texts, required, findings)
    _check_placeholders(project_root, readable, texts, findings)
    _check_traceability(
        project_root, specs, plans, texts, task_test_traceability, findings,
    )
    _check_approval_markers(project_root, plans, texts, findings)
    _check_approval_provenance(
        project_root, specs + plans, texts, findings,
        resolve_approval_mode(block),
    )
    _check_task_detection(project_root, plans, texts, findings)
    _check_ledger_format(project_root, plans, findings)
    _check_ledger_drift(project_root, plans, texts, findings, block.get("ledger-drift"))
    _check_plan_graph(project_root, plans, texts, findings)
    _check_plan_parallel_matrix(
        project_root, plans, texts, findings, _resolve_max_parallel(config),
    )
    _check_plan_task_contract(project_root, plans, texts, findings)
    _check_plan_review_findings(project_root, plans, texts, findings)
    from .checkpoint_tracking import check_checkpoint_references
    findings.extend(check_checkpoint_references(project_root, plans))
    return findings


def check_spec_plan_locations(
    project_root: Path,
    config: dict | None = None,
    *,
    agent_meta_root: Path | None = None,
) -> list[Finding]:
    """Report spec/plan documents that live in a known legacy location.

    Runs against the **consumer project** (``project_root``), unlike the rest
    of this module: the framework checkout only provides the seed
    (``agent_meta_root``). Severity follows the resolved Plan-Modus seed:
    ``WARNING`` while the workflow is off (the state the issue describes),
    ``INFO`` once it is active — there the legacy tree is a normal, configured
    location, so the message must not read as a defect (AC-1406.4 stays
    warning-free).

    The canonical comparison path is the resolved ``artifact-locations``
    matrix (``classes.<role>.path``) — the same source the agent prompts use,
    never the deprecated ``spec-plan-workflow.paths`` alias.

    Fail-closed, fail-soft: without a config or without ``agent_meta_root``
    the seed cannot be proven, so nothing is reported (no ``raise``). A
    missing or unreadable candidate directory, an invalid matrix preset
    (``ArtifactLocationsError``) or a canonical path equal to the legacy one
    yields no finding as well; only top-level ``.md`` files are counted, never
    their content.
    """
    project_root = Path(project_root)
    if not isinstance(config, dict) or agent_meta_root is None:
        return []
    root = Path(agent_meta_root)
    try:
        dod = _resolve_dod(config, root)
        bundle = _spec_plan_bundle(config, root, dod)
    except Exception:  # noqa: BLE001 — unprovable state must not raise
        return []
    severity = (
        Severity.INFO if bundle.get("consistency-noop") else Severity.WARNING
    )

    try:
        from ..artifact_locations import (
            ArtifactLocationsError,
            resolve_artifact_locations,
        )

        matrix = resolve_artifact_locations(config, root, project_root)
    except ArtifactLocationsError:
        return []

    findings: list[Finding] = []
    for legacy, class_name, noun in (
        *((path, "specs", "spec") for path in LEGACY_SPEC_DIRS),
        *((path, "plans", "plan") for path in LEGACY_PLAN_DIRS),
    ):
        canonical = matrix.classes[class_name].path
        if (project_root / legacy).resolve() == (project_root / canonical).resolve():
            continue
        count = _count_top_level_md(project_root / legacy)
        if not count:
            continue
        findings.append(
            Finding(
                severity,
                "spec_plan_legacy_location",
                _rel(project_root, project_root / legacy),
                f"{count} {noun} document(s) in '{legacy}'; canonical is "
                f"'{canonical}'",
                suggestion=(
                    f"set artifact-locations.classes.{class_name}.path: "
                    f"{canonical} (the matrix is authoritative) or migrate the "
                    "files; legacy locations are never adopted automatically. "
                    f"To keep '{legacy}' deliberately, declare it in "
                    "spec-plan-workflow.paths.legacy"
                ),
            )
        )
    return findings


def _count_top_level_md(directory: Path) -> int:
    """Count top-level ``*.md`` files, treating an unreadable dir as empty."""
    try:
        if not directory.is_dir():
            return 0
        return sum(1 for path in directory.glob(*_DEFAULT_INCLUDE) if path.is_file())
    except OSError:
        return 0


def _load_config(project_root: Path) -> dict:
    """Load ``<project_root>/.meta-config/project.yaml`` (lazy import).

    ``load_config`` expects a ``Path`` (not ``str``). A missing config file is
    treated as an empty config so the standalone validator does not abort.
    """
    config_path = project_root / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return {}
    from ..config import load_config

    return load_config(config_path)


def _resolve_agent_meta_root(
    project_root: Path, agent_meta_root: Path | None,
) -> Path:
    if agent_meta_root is not None:
        return Path(agent_meta_root)
    from ..providers import resolve_agent_meta_root

    return resolve_agent_meta_root(project_root)


def _resolve_dod(config: dict, agent_meta_root: Path) -> dict:
    from ..dod import resolve_dod

    return resolve_dod(config, agent_meta_root)


def _spec_plan_bundle(config: dict, agent_meta_root: Path, dod: dict) -> dict:
    from ..dod import resolve_spec_plan_bundle

    return resolve_spec_plan_bundle(config, agent_meta_root, dod=dod)


def _collect_artifacts(
    project_root: Path,
    block: dict,
    changed_files: set[str] | None,
    findings: list[Finding],
) -> list[tuple[Path, str]]:
    """Scan configured dirs and return ``(path, role)`` template artifacts.

    Non-template files (Bestand without the workflow naming pattern) yield a
    WARNING with check ``spec_plan_legacy`` — never an ERROR, and never a move.
    """
    paths_block = block.get("paths")
    paths = paths_block if isinstance(paths_block, dict) else {}
    scan_block = block.get("scan")
    scan = scan_block if isinstance(scan_block, dict) else {}

    include = scan.get("include") or list(_DEFAULT_INCLUDE)
    changed_only = bool(scan.get("changed-files-only", True))

    canonical_dirs = (
        paths.get("specs") or _DEFAULT_SPECS_DIR,
        paths.get("plans") or _DEFAULT_PLANS_DIR,
        paths.get("spikes") or _DEFAULT_SPIKES_DIR,
    )
    legacy_dirs = paths.get("legacy") or []

    def _changed_ok(path: Path) -> bool:
        if changed_files is None or not changed_only:
            return True
        rel = _rel(project_root, path)
        return rel in changed_files or path.as_posix() in changed_files

    artifacts: list[tuple[Path, str]] = []
    seen: set[Path] = set()
    for directory, is_legacy in [
        *((d, False) for d in canonical_dirs),
        *((d, True) for d in legacy_dirs),
    ]:
        for path in _glob(project_root / directory, include):
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            if not _changed_ok(path):
                continue
            if not _matches_template(path.name):
                findings.append(
                    Finding(
                        Severity.WARNING,
                        "spec_plan_legacy",
                        _rel(project_root, path),
                        "file does not match a spec/plan/spike template pattern "
                        "— read as legacy, not migrated",
                        suggestion="rename to the workflow template pattern if this "
                                   "file participates in the spec/plan workflow",
                    )
                )
                continue
            artifacts.append((path, _classify(path.name)))
    artifacts.sort(key=lambda entry: _rel(project_root, entry[0]))
    return artifacts


def _glob(directory: Path, include: list[str]) -> list[Path]:
    if not directory.is_dir():
        return []
    matches: list[Path] = []
    for pattern in include:
        matches.extend(directory.glob(pattern))
    return sorted(matches)


def _matches_template(name: str) -> bool:
    """True when *name* is a dated workflow artifact or a spike document.

    ``_DATED_RE`` subsumes ``_DESIGN_RE``/``_SPEC_RE`` on purpose (every
    ``-design.md``/``-spec.md`` name is dated), so listing them here again was
    an unreachable branch (B24). The role decision stays in :func:`_classify`,
    which is where ``_SPEC_RE``/``_DESIGN_RE`` are actually evaluated.
    """
    return bool(_SPIKE_RE.match(name) or _DATED_RE.match(name))


def _classify(name: str) -> str:
    if _SPIKE_RE.match(name):
        return "spike"
    if _DESIGN_RE.match(name) or _SPEC_RE.match(name):
        return "spec"
    return "plan"


# Absolute references inside document text: POSIX ``/x``, Windows ``C:\x`` and
# UNC/verbatim ``\\host\x``. Detected explicitly because ``Path.is_absolute``
# does not recognise a Windows drive path on POSIX (and vice versa).
_ABSOLUTE_REF_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/])")


def _contained_reference(
    project_root: Path, ref: str,
) -> tuple[Path | None, str | None]:
    """Resolve a document-text path reference inside *project_root* (#1593).

    A ``**Spec:**`` value (and a task's ``Files:`` entry) comes from document
    text and is therefore untrusted: it may be absolute, carry ``..`` segments
    or name a symlink that resolves outside the repository. The validator must
    never follow such a reference -- it would read arbitrary host files and
    turn an existence check into a filesystem oracle.

    Returns ``(resolved, None)`` for a reference that stays inside the project
    root after ``realpath`` (the usual case, unresolved specs included) and
    ``(None, reason)`` otherwise; the caller reports ``reason`` as a finding.
    """
    candidate = ref.strip()
    if not candidate:
        return None, "empty reference"
    if _ABSOLUTE_REF_RE.match(candidate) or Path(candidate).is_absolute():
        return None, "absolute path"
    try:
        resolved = (project_root / candidate).resolve()
        resolved.relative_to(project_root.resolve())
    except (OSError, RuntimeError, ValueError):
        # RuntimeError: symlink loop. ValueError: outside the root.
        return None, "resolves outside the project root"
    return resolved, None


def _read_optional(path: Path) -> str | None:
    """Text of *path*, or ``None`` when it cannot be read.

    Used where "unreadable" must not collapse into "empty" (B19): an unreadable
    referenced spec must not be reported as "not APPROVED", and an unreadable
    artifact must not be evaluated as an empty document.
    """
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _load_texts(
    project_root: Path,
    artifacts: list[tuple[Path, str]],
    findings: list[Finding],
) -> dict[Path, str]:
    """Read every artifact once; an unreadable one is a WARNING (B19).

    A file that cannot be read is *not* an empty document: returning ``""``
    would make the section/placeholder checks report fabricated findings. The
    caller excludes unreadable artifacts from every content check.
    """
    texts: dict[Path, str] = {}
    for path, _role in artifacts:
        try:
            texts[path] = path.read_text(encoding="utf-8")
        except OSError as exc:
            findings.append(
                Finding(
                    Severity.WARNING,
                    "spec_plan_unreadable",
                    _rel(project_root, path),
                    "artifact cannot be read "
                    f"({type(exc).__name__}) -- content checks were skipped "
                    "instead of evaluating it as an empty document",
                    suggestion="make the artifact readable (permissions, "
                               "encoding) so the spec/plan checks can evaluate it",
                )
            )
    return texts


def _rel(project_root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _check_required_sections(
    project_root: Path,
    artifacts: list[tuple[Path, str]],
    texts: dict[Path, str],
    required: bool,
    findings: list[Finding],
) -> None:
    severity = Severity.ERROR if required else Severity.WARNING
    for path, role in artifacts:
        if role == "spike":
            continue
        sections = REQUIRED_SPEC_SECTIONS if role == "spec" else REQUIRED_PLAN_SECTIONS
        text = texts.get(path, "")
        for section in sections:
            if section not in text:
                findings.append(
                    Finding(
                        severity,
                        "spec_plan_required_sections",
                        _rel(project_root, path),
                        f"missing required section '{section}'",
                        suggestion=f"add the '{section}' section to the template",
                    )
                )


def _check_placeholders(
    project_root: Path,
    artifacts: list[tuple[Path, str]],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    for path, _role in artifacts:
        text = texts.get(path, "")
        for label, pattern in _PLACEHOLDER_PATTERNS:
            if pattern.search(text):
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "spec_plan_no_placeholder",
                        _rel(project_root, path),
                        f"placeholder '{label}' found",
                        suggestion="replace the placeholder with concrete content",
                    )
                )


def _check_traceability(
    project_root: Path,
    specs: list[Path],
    plans: list[Path],
    texts: dict[Path, str],
    task_test_traceability: bool,
    findings: list[Finding],
) -> None:
    # §7.3: traceability findings are ERROR only when the DoD flag
    # ``spec-plan-traceability`` is enabled, otherwise WARNING.
    severity = Severity.ERROR if task_test_traceability else Severity.WARNING
    referenced_plan_text = "\n".join(texts.get(plan, "") for plan in plans)

    for plan in plans:
        match = _SPEC_FIELD_RE.search(texts.get(plan, ""))
        if not match:
            findings.append(
                Finding(
                    severity,
                    "spec_plan_traceability",
                    _rel(project_root, plan),
                    "plan has no '**Spec:**' reference",
                    suggestion="reference the approved spec via '**Spec:** <path>'",
                )
            )
            continue
        ref = match.group(1).strip().strip("`").strip()
        spec_path, rejection = _contained_reference(project_root, ref)
        if spec_path is None:
            # #1593: the reference is untrusted document text -- report it
            # instead of resolving it (an absolute/escaping path must never
            # be opened or probed).
            findings.append(
                Finding(
                    severity,
                    "spec_plan_traceability",
                    _rel(project_root, plan),
                    f"referenced spec '{ref}' is not a project-relative path "
                    f"({rejection})",
                    suggestion="reference the spec by a repo-relative path "
                               "inside the project root",
                )
            )
        elif not spec_path.exists():
            findings.append(
                Finding(
                    severity,
                    "spec_plan_traceability",
                    _rel(project_root, plan),
                    f"referenced spec '{ref}' does not exist",
                    suggestion="fix the '**Spec:**' path or create the spec",
                )
            )

    for spec in specs:
        match = _SPEC_ID_RE.search(texts.get(spec, ""))
        if not match:
            continue
        spec_id = match.group(1)
        if not re.search(
            rf"(?<![\w.-]){re.escape(spec_id)}(?![\w.-])", referenced_plan_text
        ):
            findings.append(
                Finding(
                    severity,
                    "spec_plan_traceability",
                    _rel(project_root, spec),
                    f"spec-id '{spec_id}' is not referenced by any plan",
                    suggestion="reference the spec-id in the plan's Trace-Anker",
                )
            )

    if not task_test_traceability:
        return

    for plan in plans:
        text = texts.get(plan, "")
        tasks = _parse_plan_tasks(text)
        if not tasks:
            continue
        haystack = _test_mapping_haystack(project_root, text, tasks)
        for task in tasks:
            tokens = _id_tokens(task.task_id)
            if not any(token.lower() in haystack.lower() for token in tokens):
                findings.append(
                    Finding(
                        Severity.ERROR,
                        "spec_plan_traceability",
                        _rel(project_root, plan),
                        f"task '{task.task_id}' has no matching test name",
                        suggestion="name the task's test after the task id "
                                   "(spec-plan-traceability is enabled)",
                    )
                )


def _test_mapping_haystack(
    project_root: Path, text: str, tasks: list[FanoutTask],
) -> str:
    names: list[str] = []
    for task in tasks:
        for rel_file in task.files_touched:
            # #1593: also a document-text path -- never read outside the root.
            candidate, _rejection = _contained_reference(project_root, rel_file)
            if candidate is None or "test" not in candidate.name.lower():
                continue
            if not candidate.is_file():
                continue
            names.extend(re.findall(
                r"(?m)^\s*def\s+(test_\w+)", _read_optional(candidate) or "",
            ))
    names.extend(line for line in text.splitlines() if "test" in line.lower())
    return "\n".join(names)


def _check_approval_markers(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    for plan in plans:
        text = texts.get(plan, "")
        match = _SPEC_FIELD_RE.search(text)
        if not match:
            continue
        has_tasks = (
            bool(_parse_plan_tasks(text))
            or bool(_TASK_LIKE_HEADER_RE.search(text))
            or parse_plan_ledger(plan, text)["checkboxes"] > 0
        )
        if not has_tasks:
            continue
        ref = match.group(1).strip().strip("`").strip()
        spec_path, _rejection = _contained_reference(project_root, ref)
        if spec_path is None or not spec_path.exists():
            # #1593: an absolute/escaping reference is never opened (the
            # traceability check already reports it as a finding).
            continue
        spec_text = _read_optional(spec_path)
        if spec_text is None:
            continue  # unreadable: never reported as "not APPROVED" (B19)
        if not _APPROVED_RE.search(spec_text):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "spec_plan_approval_marker",
                    _rel(project_root, plan),
                    f"spec '{ref}' is not APPROVED although the plan has tasks",
                    suggestion="approve the spec ('Status: APPROVED') before "
                               "scheduling plan tasks",
                )
            )


def _check_approval_provenance(
    project_root: Path,
    docs: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
    approval_mode: str,
) -> None:
    """Audit the approval provenance trail (issue #1337, IC-6).

    In ``delegated`` mode only: every APPROVED spec/plan needs exactly one
    well-formed provenance line directly below its APPROVED status line, and
    no other ``approved-by`` line anywhere outside fenced code blocks.

    WARNING, never ERROR: a direct user edit is legitimate and
    indistinguishable from an agent edit, so this check audits the trail -- it
    cannot prove who wrote the marker. At most ONE finding per document is
    emitted: rules run in order (count -> placement/format -> date binding)
    and the first failing rule wins.
    """
    if approval_mode != "delegated":
        return
    for doc in docs:
        text = texts.get(doc, "")
        approved = _APPROVED_RE.search(text)
        provenance = provenance_line_numbers(text)
        expected = 1 if approved else 0
        if len(provenance) != expected:
            findings.append(Finding(
                Severity.WARNING,
                "spec_plan_approval_provenance",
                _rel(project_root, doc),
                f"approval provenance: expected {expected}, found {len(provenance)}",
                suggestion="write exactly one '> approved-by: user-instruction "
                           "<YYYY-MM-DD>' directly below an APPROVED status line, "
                           "or remove stray approved-by lines",
            ))
            continue
        if not approved:
            continue
        line_start = text.rfind("\n", 0, approved.start()) + 1
        line_end = text.find("\n", approved.end())
        status_line = text[
            line_start: line_end if line_end != -1 else len(text)
        ]
        following = text[line_end + 1:] if line_end != -1 else ""
        following_lines = following.splitlines()
        # Strict binding: the provenance line must be the IMMEDIATELY next line.
        # AC-1337-20 requires a blank line between status and provenance to
        # WARN (an old line further down must not satisfy the check).
        next_line = following_lines[0] if following_lines else ""
        match = PROVENANCE_RE.fullmatch(next_line)
        if match is None:
            findings.append(Finding(
                Severity.WARNING,
                "spec_plan_approval_provenance",
                _rel(project_root, doc),
                "approval provenance line is missing directly below the "
                "APPROVED status line (or is malformed)",
                suggestion="the line directly below the status must be "
                           "'> approved-by: user-instruction <YYYY-MM-DD>'",
            ))
            continue
        provenance_date = match.group(1)
        status_day = status_date(status_line)
        if (not is_valid_iso_date(provenance_date)
                or status_day is None
                or provenance_date != status_day):
            findings.append(Finding(
                Severity.WARNING,
                "spec_plan_approval_provenance",
                _rel(project_root, doc),
                "approval provenance date does not match the APPROVED status "
                "date (or one of them is not a valid calendar date)",
                suggestion="date the status as 'APPROVED (<YYYY-MM-DD>)' and "
                           "repeat the same date in the provenance line",
            ))


def _check_task_detection(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    for plan in plans:
        text = texts.get(plan, "")
        if _TASK_LIKE_HEADER_RE.search(text) and not _parse_plan_tasks(text):
            findings.append(
                Finding(
                    Severity.WARNING,
                    "spec_plan_no_tasks_detected",
                    _rel(project_root, plan),
                    "task-like headers found but no canonical task parsed",
                    suggestion="use '### Task <id>: <title>'",
                )
            )


def _check_ledger_format(
    project_root: Path, plans: list[Path], findings: list[Finding],
) -> None:
    for plan in plans:
        ledger = parse_plan_ledger(plan)
        if ledger["checkboxes"] > 0 and ledger["status"] is None:
            findings.append(
                Finding(
                    Severity.WARNING,
                    "spec_plan_ledger_format",
                    _rel(project_root, plan),
                    "plan has checkboxes but no 'Status:' line",
                    suggestion="add a '> Status:' header line to the plan",
                )
            )


def _check_plan_graph(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    from ..orchestration import (
        FanoutPlan,
        validate_plan,
    )

    for plan in plans:
        tasks = _parse_plan_tasks(texts.get(plan, ""))
        if not tasks:
            continue
        # A plan document is modelled as a SEQUENTIAL plan (its tasks carry
        # ``Depends on:`` edges). Per the design contract
        # (spec-plan-workflow-design §3.1/§7.3), file-overlap errors belong to
        # a ``parallel_group`` fanout only — ``validate_plan`` skips the
        # overlap check for sequential plans (issue #848). Cycle/deadlock and
        # over-commitment checks remain active.
        fanout = FanoutPlan(
            kind="sequential",
            tasks=tuple(tasks),
            max_parallel=len(tasks),
        )
        for error in validate_plan(fanout):
            findings.append(
                Finding(
                    Severity.ERROR,
                    "spec_plan_plan_graph",
                    _rel(project_root, plan),
                    error,
                    suggestion="resolve the dependency cycle/deadlock before "
                               "dispatching the plan",
                )
            )


def _check_plan_parallel_matrix(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
    max_parallel: int,
) -> None:
    """Validate the plan's parallel matrix (IC-2 (a)-(e), #1004).

    Only plans that actually declare a matrix statement (``Parallel with`` or
    ``Conflicts with``) are validated: a plan without statements has nothing
    to check, and flagging its singleton groups would turn every legacy plan
    into an ERROR (R3). Groups and checks live in
    :func:`lib.orchestration.validate_parallel_matrix` (single implementation).

    Fail-soft: an unexpected validator error becomes a finding, never an
    aborted validation run (IC-8).
    """
    from ..orchestration import validate_parallel_matrix

    for plan in plans:
        contracts = parse_plan_task_contracts(texts.get(plan, ""))
        if not any(c.parallel_with or c.conflicts_with for c in contracts):
            continue
        try:
            errors = validate_parallel_matrix(contracts, max_parallel=max_parallel)
        except Exception as exc:  # noqa: BLE001 — fail-soft per IC-8
            errors = [
                f"parallel matrix could not be validated "
                f"({type(exc).__name__}: {exc})"
            ]
        for error in errors:
            findings.append(
                Finding(
                    Severity.ERROR,
                    "spec_plan_parallel_matrix",
                    _rel(project_root, plan),
                    error,
                    suggestion="make the parallel group disjoint, drop the "
                               "'Parallel with' statement, or split the wave "
                               "into several barrier batches",
                )
            )


def _check_plan_task_contract(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    """Audit the IC-1/IC-3/IC-5 task-document contract of the declared plans.

    Covers the whole contract (#1004 AC-6/AC-7/AC-10):

    - a ``Parallel with``/``Conflicts with`` value that is neither the ``—``
      marker nor a list of task ids produces no matrix edge and would pass
      silently (review F5),
    - a missing/empty ``Phase:`` or ``PR:`` and a task that is missing from the
      phase table (IC-3/AC-7),
    - a missing ``Verification:`` or one without a ``→ <expectation>``
      (IC-5/AC-10),
    - a ``**Files:**`` block behind ``**Interfaces:**`` — the ownership block
      then swallows prose paths into a "parallelisable" task (IC-1),
    - a matrix section without a ``mermaid`` block, or without the section at
      all (AC-6).

    Two document-level findings are *not* gated, because they describe the
    document itself and not the contract it declares (review F5/F6):

    - a task id declared by two ``### Task`` headers — the ledger readers keep
      one block per id, so the steps and findings of the other block are
      invisible,
    - an unclosed code fence — everything behind it counts as example text, so
      the tasks behind it disappear from every reader of this module.

    WARNING (IC-8), never ERROR: a malformed statement degrades the schedule,
    it does not corrupt the plan. Two gates keep legacy plans silent (R3): the
    malformed-value half runs for a plan that carries at least one IC-1 field,
    the structure half only for a plan that opts into the contract — a task
    ``Phase:`` or the matrix/phase-table sections (review F4). Both gates, the
    phase table and the task blocks are read from one fence-stripped copy of
    the document (review R3): a fenced example table or example section heading
    is documentation and must never opt a legacy plan in. Fail-soft per IC-8.
    """
    for plan in plans:
        text = texts.get(plan, "")
        rel = _rel(project_root, plan)
        try:
            # One fence-stripped view for every structural read (review R3).
            scan = without_fenced_blocks(text)
            blocks = _iter_task_blocks(scan)
            findings.extend(_document_structure_findings(rel, text, blocks))
            # Two gates keep legacy plans silent (R3). The malformed-value half
            # runs for a plan that carries at least one IC-1 field; the
            # structure half needs a structural opt-in: a task ``Phase:`` or one
            # of the contract sections (matrix, phase table) — a plan that
            # forgot ``Phase:`` but ships the sections must still be audited
            # (review F4).
            structural = _declares_structural_contract(scan)
            if not structural and not _declares_task_contract(scan):
                continue
            if not structural:
                for task_id, _title, block in blocks:
                    findings.extend(
                        _malformed_matrix_value_findings(rel, task_id, block),
                    )
                continue
            table_ids, has_phase_table = _phase_table_task_ids(scan)
            findings.extend(_mermaid_matrix_findings(rel, text))
            if not has_phase_table:
                findings.append(
                    Finding(
                        Severity.WARNING,
                        "spec_plan_task_contract",
                        rel,
                        "plan declares the task contract but has no phase table "
                        "('| Phase | PR | Tasks | Gate |' under "
                        "'## Phasen- und PR-Grenzen') — the phase gates are "
                        "not auditable",
                        suggestion="add the phase/PR table with one row per "
                                   "phase and its tasks",
                    )
                )
            for task_id, _title, block in blocks:
                findings.extend(
                    _task_contract_findings(rel, task_id, block, table_ids),
                )
        except Exception as exc:  # noqa: BLE001 — fail-soft per IC-8
            findings.append(
                Finding(
                    Severity.WARNING,
                    "spec_plan_task_contract",
                    rel,
                    f"task contract could not be checked "
                    f"({type(exc).__name__}: {exc})",
                    suggestion="fix the plan's task blocks so the contract "
                               "fields parse",
                )
            )


def _document_structure_findings(
    rel: str, text: str, blocks: list[tuple[str, str, str]],
) -> list[Finding]:
    """F5/F6: duplicate task headers and an unclosed code fence.

    Both are ungated on purpose: they are properties of the document, not
    statements of the contract, and both make content *invisible* to every
    reader of this module — a duplicate id leaves one block unread, an unclosed
    fence swallows the rest of the plan. Silence here would be a silent audit
    gap (IC-8).
    """
    out: list[Finding] = []
    counts: dict[str, int] = {}
    for task_id, _title, _block in blocks:
        counts[task_id] = counts.get(task_id, 0) + 1
    for task_id in sorted(counts):
        if counts[task_id] < 2:
            continue
        out.append(
            Finding(
                Severity.WARNING,
                "spec_plan_task_contract",
                rel,
                f"task id '{task_id}' is declared by {counts[task_id]} "
                "'### Task' headers — the ledger keeps one block per id, so "
                "the steps and findings of all but the last block are "
                "invisible",
                suggestion="give every task block a unique id"
                           " ('### Task <n>: <title>')",
            )
        )
    line = unclosed_fence_line(text)
    if line is not None:
        out.append(
            Finding(
                Severity.WARNING,
                "spec_plan_task_contract",
                rel,
                f"the code fence opened on line {line} is never closed — "
                "everything behind it counts as example text and is not "
                "audited (no task blocks, no checkboxes)",
                suggestion="close the fence with a matching ``` (or ~~~) line",
            )
        )
    return out


def _task_contract_findings(
    rel: str,
    task_id: str,
    block: str,
    table_ids: set[str] | None,
) -> list[Finding]:
    """The per-task half of the contract audit (IC-1, IC-3, IC-5)."""
    out: list[Finding] = []

    def _warn(message: str, suggestion: str) -> None:
        out.append(
            Finding(
                Severity.WARNING, "spec_plan_task_contract", rel, message,
                suggestion=suggestion,
            )
        )

    phase = _task_field_value(block, "Phase")
    pr = _task_field_value(block, "PR")
    for label, value in (("Phase", phase), ("PR", pr)):
        if value is None or not value or value.lower() in _NONE_FIELD_VALUES:
            _warn(
                f"task '{task_id}': '{label}' is missing — every contract "
                "task names its phase and PR (IC-3)",
                f"write '**{label}:** <value>' in the task block",
            )

    verification = _task_field_value(block, "Verification")
    if (
        verification is None
        or not verification
        or verification.lower() in _NONE_FIELD_VALUES
    ):
        _warn(
            f"task '{task_id}': no '**Verification:**' line — a task without "
            "live verification is incomplete (IC-5)",
            "name the red-before/green-after commands with their expectation "
            "('python3 -m pytest <file> -q → 1 passed')",
        )
    elif "→" not in verification:
        _warn(
            f"task '{task_id}': 'Verification' names no expectation — a "
            "command without '→ <expectation>' proves nothing (IC-5)",
            "add '→ <expected result>' to every verification command",
        )

    files_header = _FILES_HEADER_RE.search(block)
    interfaces = _INTERFACES_HEADER_RE.search(block)
    if files_header and interfaces and interfaces.start() < files_header.start():
        _warn(
            f"task '{task_id}': '**Files:**' stands behind '**Interfaces:**' "
            "— the ownership block is unbounded and prose paths become "
            "ownership (IC-1)",
            "move the '**Files:**' block in front of '**Interfaces:**'",
        )

    if (
        table_ids is not None
        and phase
        and phase.lower() not in _NONE_FIELD_VALUES
        and _normalize_task_id(task_id) not in table_ids
    ):
        _warn(
            f"task '{task_id}': declares Phase '{phase}' but is missing from "
            "the phase table ('| Phase | PR | Tasks | Gate |')",
            "list the task in the Tasks column of its phase row",
        )

    out.extend(_malformed_matrix_value_findings(rel, task_id, block))

    return out


def _malformed_matrix_value_findings(
    rel: str, task_id: str, block: str,
) -> list[Finding]:
    """F5: a ``Parallel with``/``Conflicts with`` value without a task id."""
    out: list[Finding] = []
    for label in ("Parallel with", "Conflicts with"):
        raw = _task_field_value(block, label)
        if raw is None:
            continue
        value = raw.strip()
        if value.lower() in _NONE_FIELD_VALUES:
            continue
        if _task_ids(value):
            continue
        message = (
            f"task '{task_id}': '{label}' is empty — write task "
            "ids or '—' for no edges"
            if not value
            else f"task '{task_id}': '{label}' value '{value}' "
            "names no task id — the edge is dropped without a "
            "parallel-matrix finding"
        )
        out.append(
            Finding(
                Severity.WARNING,
                "spec_plan_task_contract",
                rel,
                message,
                suggestion="name the partner tasks as 'task-<n>' or write "
                           "'—' for no edges",
            )
        )
    return out


def _mermaid_matrix_findings(rel: str, text: str) -> list[Finding]:
    """AC-6: the matrix section must carry a ``mermaid`` block.

    Both questions are asked of the fence scan (review F2). The section is
    located on the *unfenced* lines: a fenced example heading opens nothing, so
    an example ``## Parallelisierungs-Matrix`` behind a code fence cannot shadow
    the real section, and a section literal in prose cannot satisfy the check
    either. Inside the real section only a line that actually *opens* a fence
    counts, and its info string must start with ``mermaid``: a ```` ```mermaid ````
    example nested in a ```` ````markdown ```` block is a documented diagram, not
    the plan's own.
    """
    section = section_lines(text, _PARALLEL_SECTION_RE)
    if section is None:
        return [
            Finding(
                Severity.WARNING,
                "spec_plan_task_contract",
                rel,
                "plan declares the task contract but has no "
                "'## Parallelisierungs-Matrix' section — the schedule is not "
                "auditable (AC-6)",
                suggestion="add the '## Parallelisierungs-Matrix' section with "
                           "a mermaid flowchart of the waves",
            )
        ]
    if any(
        scan_line.opens_fence is not None
        and scan_line.opens_fence.strip().lower().startswith("mermaid")
        for scan_line in section
    ):
        return []
    return [
        Finding(
            Severity.WARNING,
            "spec_plan_task_contract",
            rel,
            "the '## Parallelisierungs-Matrix' section has no '```mermaid' "
            "block — ASCII stays an optional addition, mermaid is mandatory "
            "(AC-6)",
            suggestion="diagram the waves as a mermaid flowchart inside the "
                       "matrix section",
        )
    ]


def _markdown_tables(text: str):
    """Yield ``(header_cells, rows)`` for every GFM table in *text*."""
    lines = text.splitlines()
    index = 0
    while index < len(lines) - 1:
        if lines[index].lstrip().startswith("|") and _TABLE_SEPARATOR_RE.fullmatch(
            lines[index + 1]
        ):
            header = _table_cells(lines[index])
            rows: list[list[str]] = []
            index += 2
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append(_table_cells(lines[index]))
                index += 1
            yield header, rows
        else:
            index += 1


def _table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _phase_table_task_ids(text: str) -> tuple[set[str] | None, bool]:
    """Task ids listed in the phase table, and whether such a table exists.

    The phase table is the contract's ``| Phase | PR | Tasks | Gate |`` shape
    and is identified by its header (review F1/F7): a ``Phase`` cell, a
    task-list cell (``Tasks``, ``Task-IDs``, ``Task IDs``) **and** a phase
    boundary cell (``PR`` or ``Gate``), in any column order and with any extra
    columns. All three are required, because the header alone is the opt-in
    signal for the whole task contract at :func:`_declares_structural_contract`.

    A table that names a phase and its tasks but no phase boundary is a
    task-group overview, not the contract's phase table: the fleet-server plan's
    ``| Gruppe | Phase | Tasks | Inhalt |`` matched the old two-cell matcher and
    opted a legacy plan into a contract it never declared (88 findings). The
    wave table (``Welle``/``Tasks``) and the task overview table
    (``#``/``Task``/``Agent``/``Phase``) stay excluded as well: neither carries
    the plural task-list header next to ``Phase``.

    Task ids are normalized, so ``T1``, ``task-1`` and ``1`` compare equal.
    """
    for header, rows in _markdown_tables(text):
        normalized = [_normalize_header_cell(cell) for cell in header]
        if "phase" not in normalized:
            continue
        tasks_index = next(
            (
                index
                for index, cell in enumerate(normalized)
                if cell in _PHASE_TABLE_TASK_HEADERS
            ),
            None,
        )
        if tasks_index is None:
            continue
        if not any(cell in _PHASE_TABLE_GATE_HEADERS for cell in normalized):
            continue
        ids: set[str] = set()
        for row in rows:
            if tasks_index >= len(row):
                continue
            for token in _TASK_ID_TOKEN_RE.findall(row[tasks_index]):
                ids.add(_normalize_task_id(token))
        return ids, True
    return None, False


def _normalize_header_cell(cell: str) -> str:
    """Lowercase table header cell without decoration or separators."""
    return re.sub(r"[\s_-]+", "", cell.strip("*_ `")).lower()


def _check_plan_review_findings(
    project_root: Path,
    plans: list[Path],
    texts: dict[Path, str],
    findings: list[Finding],
) -> None:
    """Audit IC-4 review findings and the phase gate (AC-8, AC-9).

    Two rules, both for plans that opt into the contract — the same structural
    gate as the task audit (``Phase:`` field, matrix section or phase table;
    review F4), evaluated on the fence-stripped document (review R3):

    1. **RVW id without finding** (WARNING): every ``RVW-YYYY-MM-DD-NNN-<k>``
       written in a ``Review-Findings:`` field must be *declared* somewhere —
       an id followed by a disposition (``fixed|accepted|deferred``). An id
       that only appears as a bare reference is a typo or a copied finding.
       Both sets come from the field regions only, with fenced blocks removed
       (review F3), so an example or a prose ``fixed`` elsewhere cannot
       suppress or fabricate a declaration.
    2. **Closed phase with a deferred finding** (ERROR): a phase whose tasks
       are all checked off must not carry a ``deferred`` finding — the round
       cap is reached, so the phase does not close (IC-4). Phases compare by
       their normalized key, so ``P1`` and ``P1 — Demo`` are one phase while
       ``Phase 1`` and ``Phase 2`` stay two (review F2/R5).

    A ``Review-Findings:`` field is read as a **region** (review R2): the field
    line plus its continuation lines up to the next field label, heading or
    blank line. The one-line form is a region of one line, so the contract's
    spelling keeps working; a list form (``**Review-Findings:**`` followed by
    one finding per line) is no longer invisible and cannot bypass the deferred
    gate.

    A phase closure is derived mechanically from the task ledgers (all leading
    checkboxes ``- [x]``), never guessed. Fail-soft per IC-8.
    """
    for plan in plans:
        text = texts.get(plan, "")
        rel = _rel(project_root, plan)
        try:
            scan = without_fenced_blocks(text)
            if not _declares_structural_contract(scan):
                continue
            blocks = _iter_task_blocks(scan)
            declared: dict[str, set[str]] = {}
            referenced: set[str] = set()
            deferred_by_phase: dict[str, list[str]] = {}
            for task_id, _title, block in blocks:
                raw = _task_field_region(block, "Review-Findings") or ""
                if not raw:
                    continue
                referenced.update(_REVIEW_FINDING_ID_RE.findall(raw))
                phase_key = _phase_key(_task_field_value(block, "Phase") or "")
                for finding_id, disposition in _review_finding_declarations(raw):
                    declared.setdefault(finding_id, set()).add(task_id)
                    if disposition == "deferred" and phase_key:
                        deferred_by_phase.setdefault(phase_key, []).append(
                            finding_id
                        )
            for finding_id in sorted(referenced - set(declared)):
                findings.append(
                    Finding(
                        Severity.WARNING,
                        "spec_plan_review_findings",
                        rel,
                        f"RVW id '{finding_id}' is referenced but no finding "
                        "declares it — write '<id> <disposition> → <task>' in "
                        "the source task (IC-4)",
                        suggestion="fix the id, or record the finding with its "
                                   "disposition in the task's 'Review-Findings'",
                    )
                )
            findings.extend(
                _deferred_phase_findings(
                    rel,
                    parse_plan_task_contracts(scan),
                    deferred_by_phase,
                    {
                        task_id: _block_is_complete(block)
                        for task_id, _title, block in blocks
                    },
                ),
            )
        except Exception as exc:  # noqa: BLE001 — fail-soft per IC-8
            findings.append(
                Finding(
                    Severity.WARNING,
                    "spec_plan_review_findings",
                    rel,
                    f"review findings could not be checked "
                    f"({type(exc).__name__}: {exc})",
                    suggestion="fix the plan's 'Review-Findings' lines so they "
                               "parse",
                )
            )


def _review_finding_declarations(raw: str) -> list[tuple[str, str]]:
    """``(id, disposition)`` findings declared in *raw* (IC-4 form).

    A declaration is ``<RVW-ID> <disposition>``; the disposition belongs to the
    id that precedes it, so one line can carry several findings.
    """
    matches = list(_REVIEW_FINDING_ID_RE.finditer(raw or ""))
    declarations: list[tuple[str, str]] = []
    for position, match in enumerate(matches):
        end = (
            matches[position + 1].start()
            if position + 1 < len(matches)
            else len(raw)
        )
        disposition = _REVIEW_DISPOSITION_RE.search(raw, match.end(), end)
        if disposition is not None:
            declarations.append((match.group(0), disposition.group(1).lower()))
    return declarations


def _phase_key(phase: str) -> str:
    """Normalized phase identity (review F2/F3/R5): ``P1`` == ``P1 — Demo``.

    Only the *leading* phase token is normalized: ``P1``, ``Phase 1``,
    ``P1 — Demo`` and ``P1 - Demo`` all yield ``p1``, while ``Phase 2`` stays
    ``p2``. The numeric suffix is preserved — the first implementation cut the
    key at the first dash/whitespace run and collapsed ``Phase 1`` and
    ``Phase 2`` into one phase, so one phase's deferral could close the other.

    Letters and Roman numerals name a phase as well (review F3): ``P-A``,
    ``Phase A`` and ``Phase A — Demo`` yield ``pa``, ``Phase IV`` yields
    ``piv``. The token must stand alone (word boundary), so a phase spelled as
    a word keeps its word key: ``Phase Doku`` yields ``doku``, never ``pd``.

    A value without a leading ``P``/``Phase`` token falls back to its first
    word after the ``Phase`` word, so ``Fundament`` and ``Phase: Fundament``
    share a key while ``Fundament`` and ``Doku`` stay two phases. An empty or
    ``—`` phase yields ``""`` — the caller skips it instead of inventing a
    phase. The key groups, it never feeds a message.
    """
    value = phase.strip()
    if not value or value.lower() in _NONE_FIELD_VALUES:
        return ""
    token = _PHASE_TOKEN_RE.match(value)
    if token is not None:
        raw = token.group(1)
        return "p" + (str(int(raw)) if raw.isdigit() else raw.lower())
    # A spelled-out phase (``Phase: Fundament``) keys on its name, not on the
    # literal ``Phase`` word: taking the first word made every word phase share
    # the key ``phase``, so one phase's closure closed all of them.
    lead = _PHASE_LEAD_WORD_RE.match(value)
    fallback = _PHASE_KEY_SPLIT_RE.split(
        value[lead.end():] if lead is not None else value, maxsplit=1,
    )[0].strip().lower()
    return fallback if fallback not in _NONE_FIELD_VALUES else ""


def _deferred_phase_findings(
    rel: str,
    contracts: tuple[PlanTaskContract, ...],
    deferred_by_phase: dict[str, list[str]],
    completed: dict[str, bool],
) -> list[Finding]:
    """ERROR per closed phase that still carries a deferred finding.

    Phases group by :func:`_phase_key`, so a task writing ``Phase: P1`` and a
    table row decorated as ``P1 — Demo`` count as the same phase (review F2).
    A phase closes only when every task in it has checked leading checkboxes;
    the checkboxes are read from the bounded task block, so a trailing plan
    section cannot make the last task look complete (review F1).
    """
    if not deferred_by_phase:
        return []
    by_phase: dict[str, tuple[str, list[str]]] = {}
    for contract in contracts:
        key = _phase_key(contract.phase)
        if not key:
            continue
        display, task_ids = by_phase.get(key, (contract.phase.strip(), []))
        task_ids.append(contract.task_id)
        by_phase[key] = (display, task_ids)
    out: list[Finding] = []
    for key, (display, task_ids) in by_phase.items():
        if not all(completed.get(task_id) for task_id in task_ids):
            continue  # open phase: not a phase closure
        deferred = sorted(set(deferred_by_phase.get(key, [])))
        if not deferred:
            continue
        out.append(
            Finding(
                Severity.ERROR,
                "spec_plan_review_findings",
                rel,
                f"phase '{display}' is closed although deferred finding(s) "
                f"{', '.join(deferred)} remain in its tasks — a phase with a "
                "'deferred' finding does not close (IC-4)",
                suggestion="resolve the finding (fixed/accepted with reason) "
                           "or keep the phase open and report to main_chat",
            )
        )
    return out


def _declares_task_contract(text: str) -> bool:
    """True when at least one task block carries an IC-1 contract field.

    The gate that keeps legacy plans silent (R3): only a plan that opts into
    the ten-field contract is audited by :func:`_check_plan_task_contract`.
    """
    for _task_id, _title, block in _iter_task_blocks(text):
        for label in _CONTRACT_FIELD_LABELS:
            if _task_field_value(block, label) is not None:
                return True
    return False


def _declares_structural_contract(text: str) -> bool:
    """True when the plan opts into the #1004 structural contract (IC-3).

    The opt-in is any of: a task ``Phase:`` field, the
    ``## Parallelisierungs-Matrix`` section, or a phase table (review F4).
    Gating on ``Phase:`` alone missed exactly the plan that needs the check
    most — one with matrix and phase table but tasks that forgot ``Phase:``.
    A legacy plan carries none of the three, so it stays silent (R3): a legacy
    ``**PR:**`` label (``2a``, ``F-PR1``) is not a structural opt-in, and a
    task-group table that names phase and tasks but no phase boundary is no
    phase table (review F1).
    """
    if any(
        _task_field_value(block, "Phase") is not None
        for _task_id, _title, block in _iter_task_blocks(text)
    ):
        return True
    if _PARALLEL_SECTION_RE.search(text):
        return True
    return _phase_table_task_ids(text)[1]


def _resolve_max_parallel(config: dict) -> int:
    """Effective parallel ceiling from ``max-parallel-agents`` (IC-2, O1).

    Default and ceiling are imported from :mod:`lib.config` (single source:
    schema default 2, schema maximum 5) instead of duplicating the literals
    here. An unusable value (missing, non-integer, below 1) falls back to the
    default, and everything above the ceiling is clamped to it — the matrix
    check must never abort the validation run and must never grant more
    parallelism than the schema allows.
    """
    from ..config import DEFAULT_MAX_PARALLEL_AGENTS, MAX_PARALLEL_AGENTS_CEILING

    try:
        value = int(config.get("max-parallel-agents", DEFAULT_MAX_PARALLEL_AGENTS))
    except (TypeError, ValueError):
        return DEFAULT_MAX_PARALLEL_AGENTS
    if value < 1:
        return DEFAULT_MAX_PARALLEL_AGENTS
    return min(value, MAX_PARALLEL_AGENTS_CEILING)


def _files_ownership(block: str) -> tuple[str, ...]:
    """Extract ``Modify:``/``Create:`` ownership from a task's ``**Files:**`` block.

    Scoped to the header-bounded sub-block (issue #848): a task's prose and
    its ``**Interfaces:**`` paths frequently mention ``Modify:``/``Create:``
    for illustration, but only the declared ``**Files:**`` block is real
    ownership. Returns the paths in first-seen order, de-duplicated.
    """
    header = _FILES_HEADER_RE.search(block)
    if not header:
        return ()
    rest = block[header.end():]
    boundary = _FIELD_HEADER_RE.search(rest)
    files_block = rest[: boundary.start()] if boundary else rest
    seen: list[str] = []
    for path in _FILES_FIELD_RE.findall(files_block):
        if path not in seen:
            seen.append(path)
    return tuple(seen)


def _task_field_value(block: str, label: str) -> str | None:
    """Value of a task field ``label`` (bold or plain), or ``None``.

    Line-leading fields and inline siblings (``**Phase:** P1 · **PR:** PR-1``)
    are both supported; the value stops at the next bold sibling label.
    """
    match = re.search(
        rf"(?im)(?:^|[ \t]·[ \t]*)(?:\*\*)?{re.escape(label)}:(?:\*\*)?[ \t]*([^\n]*)",
        block,
    )
    if match is None:
        return None
    value = _FIELD_LABEL_SPLIT_RE.split(match.group(1), maxsplit=1)[0]
    return value.strip()


def _task_field_region(block: str, label: str) -> str | None:
    """Value of a task field **including its continuation lines**, or ``None``.

    A field is a region, not a line (review R2): the field line carries the
    inline value, the following lines belong to it until a blank line, a
    heading or the next field label ends it. Reading only the first line made a
    list form invisible — ``**Review-Findings:**`` with one finding per line
    declared nothing, so a ``deferred`` finding could not block its phase
    closure.

    A one-line field returns exactly :func:`_task_field_value`'s value, so the
    contract's canonical spelling is unchanged. Continuation lines are stripped
    and newline-joined; the value never contains a blank line.

    The caller passes fence-free text (:func:`without_fenced_blocks`), so a
    fenced example line can never become a declaration.
    """
    match = re.search(
        rf"(?im)(?:^|[ \t]·[ \t]*)(?:\*\*)?{re.escape(label)}:(?:\*\*)?[ \t]*([^\n]*)",
        block,
    )
    if match is None:
        return None
    first = _FIELD_LABEL_SPLIT_RE.split(match.group(1), maxsplit=1)[0].strip()
    line_end = block.find("\n", match.end())
    if line_end < 0:
        return first
    parts = [first] if first else []
    for line in block[line_end + 1:].splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            break
        if _FIELD_LABEL_LINE_RE.match(line):
            break
        parts.append(stripped)
    return "\n".join(parts)


def _task_ids(raw: str) -> tuple[str, ...]:
    """Task ids named in a field value, normalized and de-duplicated.

    ``—`` (the contract's "none") and prose yield an empty tuple, so a field
    without edges can never fabricate a dependency.
    """
    ids: list[str] = []
    for token in _TASK_ID_TOKEN_RE.findall(raw):
        task_id = _normalize_task_id(token)
        if task_id not in ids:
            ids.append(task_id)
    return tuple(ids)


def _dependencies(block: str) -> tuple[str, ...]:
    """``Depends on:`` ids of a task block (line-leading field, as before)."""
    ids: list[str] = []
    for dep_match in _DEPENDS_RE.finditer(block):
        for task_id in _task_ids(dep_match.group(1)):
            if task_id not in ids:
                ids.append(task_id)
    return tuple(ids)


def _iter_task_blocks(text: str) -> list[tuple[str, str, str]]:
    """Split *text* into ``(task_id, title, block)`` per canonical task header.

    Thin projection of the shared section-bounded splitter
    (:func:`lib.plan_blocks.iter_task_blocks`) into ``(id, title, body)`` so both
    projections (:func:`_parse_plan_tasks` → ``FanoutTask`` and
    :func:`parse_plan_task_contracts` → :class:`PlanTaskContract`) can never
    split blocks differently — and neither can the ledger writer (review R1/R6).

    A block ends at the next task header, at the next ``##`` section heading or
    at EOF, whichever comes first; headings inside fenced code blocks are
    ignored, so a fenced ``##`` in a task body cannot truncate the block
    (review R4). Without the section bound the last task ran to EOF and
    swallowed the trailing plan sections (``## Deviations``,
    ``## Self-Review``, ...): their prose was read as task fields.
    """
    return [
        (block.task_id, block.title, text[block.body_start:block.end])
        for block in iter_task_blocks(text)
    ]


def _block_is_complete(block: str) -> bool:
    """True when a task block has leading checkboxes and all of them are checked.

    The block comes from the fence-stripped scan, so the fence-aware reader is
    a no-op here — it is used anyway, because one checkbox pattern for the
    writer and every reader is the point (review F4).
    """
    states = checkbox_states(block)
    return bool(states) and all(state.lower() == "x" for state in states)


def parse_plan_task_contracts(text: str) -> tuple[PlanTaskContract, ...]:
    """Read every ``### Task`` block into a :class:`PlanTaskContract`.

    Fills the ten IC-1 fields. Ownership is the ``**Files:**`` block only
    (issue #848); the matrix fields terminate that block (IC-8), so a
    ``Modify:`` mention next to ``**Parallel with:**`` is never ownership.

    Fenced blocks are removed first (review R3): a fenced example task,
    example table or example field line is documentation, not a statement of
    the plan — it must not opt a legacy plan into the contract nor invent a
    parallel edge.
    """
    contracts: list[PlanTaskContract] = []
    for task_id, title, block in _iter_task_blocks(without_fenced_blocks(text)):
        agent_match = _AGENT_FIELD_RE.search(block)
        contracts.append(
            PlanTaskContract(
                task_id=task_id,
                target_agent=agent_match.group(1) if agent_match else "developer",
                prompt=title or task_id,
                files_touched=_files_ownership(block),
                dependencies=_dependencies(block),
                parallel_with=_task_ids(
                    _task_field_value(block, "Parallel with") or ""
                ),
                conflicts_with=_task_ids(
                    _task_field_value(block, "Conflicts with") or ""
                ),
                phase=_task_field_value(block, "Phase") or "",
                pr=_task_field_value(block, "PR") or "",
                review_findings=_task_field_region(block, "Review-Findings") or "",
                verification=_task_field_value(block, "Verification") or "",
            )
        )
    return tuple(contracts)


def _parse_plan_tasks(text: str) -> list[FanoutTask]:
    """Build one :class:`~lib.orchestration.FanoutTask` per ``### Task`` block.

    Only the graph-relevant fields are populated: ``task_id`` (normalized to
    ``task-<number>``), ``target_agent`` (``Agent:`` field, default
    ``developer``), ``prompt`` (task title), ``files_touched`` (the
    ``Modify:``/``Create:`` paths declared inside the ``**Files:**``
    sub-block) and ``dependencies`` (``Depends on:`` ids).

    The parallel-matrix fields live in :func:`parse_plan_task_contracts`
    instead — no ``FanoutTask`` field is added (IC-2).
    """
    from ..orchestration import FanoutTask

    tasks: list[FanoutTask] = []
    for task_id, title, block in _iter_task_blocks(text):
        agent_match = _AGENT_FIELD_RE.search(block)
        tasks.append(
            FanoutTask(
                task_id=task_id,
                target_agent=agent_match.group(1) if agent_match else "developer",
                prompt=title or task_id,
                files_touched=_files_ownership(block),
                dependencies=_dependencies(block),
            )
        )
    return tasks


def _normalize_task_id(raw: str) -> str:
    """Delegate to the single shared implementation (IC-07)."""
    return normalize_task_id(raw)


def _id_tokens(task_id: str) -> tuple[str, ...]:
    normalized = task_id.lower()
    tokens = {normalized, normalized.replace("-", "_")}
    if normalized.startswith("task-"):
        tokens.add("task" + normalized[len("task-"):])
    return tuple(sorted(tokens))
