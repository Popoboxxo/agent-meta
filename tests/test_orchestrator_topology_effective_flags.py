"""Effective-topology render flags (G2, AC-15/AC-16/AC-21/AC-30).

Issue #1190, plan §5 Tasks 1 and 3.

``_effective_topology_flags`` reports the *resolved* position, not the
declaration:

    ORCH_TOPOLOGY_EFFECTIVE          resolution.effective (never "", never "none")
    ORCH_TOPOLOGY_EFFECTIVE_SOURCE   resolution.source (audit flag)
    ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT source != "derived" (Rev. 2, K-1)
    ORCH_TOPOLOGY_EFFECTIVE_{PRIMARY,SUBAGENT,HYBRID}
                                     exactly one is "true"
    ORCH_TOPOLOGY_INERT              "true" iff mode == "main-chat"

``ORCH_TOPOLOGY_EXPLICIT`` (from the unchanged ``_topology_flags``) keeps
answering "did the user write it?" and must not be conflated with the
effective flags. AC-21 pins the negative invariant: the mode never changes the
resolution.

Task 3 adds the global (provider-LESS) basis in
``config._build_orch_variables``. That dict is explicitly *non-authoritative*:
every provider-scoped render seam overwrites the seven flags via
``_provider_topology_flags`` (T4–T6). The AC-30 ratchet below fails if a render
seam starts reading (or importing) the global basis directly.

Rebaseline (issue #1344): the Opencode ``unset-derived-subagent`` golden body
was re-pinned via ``render_orchestrator`` after the dispatch vocabulary moved
from ``task(subagent_type=…)`` to ``subagent(agent=…)``; the frozen 8.11.1
frontmatter pins are kept, only the rendered body was regenerated.
Rebaseline (issue #1414, commit f250b454): the Opencode capability
``subagent-background: always`` replaces the #506 sync-call paragraph and the
#1176 wait-strategy line in the Opencode render; exactly those two body lines
were re-pinned in ``orchestrator.unset-derived-subagent.opencode.md`` and
``orchestrator.derived-primary.opencode.md`` (frontmatter pins unchanged).
Rebaseline (#1176 waiting-handback contract, 2026-12-08): the Opencode render
gained the waiting-handback text (§7 barrier rules 3/4, wait strategy, output
contract block); the four changed/added body hunks were re-pinned in
``orchestrator.unset-derived-subagent.opencode.md`` (frontmatter and provenance
pins unchanged) and ``orchestrator.derived-primary.opencode.md`` (full render).
No other provider golden changed (``subagent-background: always`` is
Opencode-only).
Rebaseline (SPEC-delegation-first-orchestrator, 2026-12-17): the orchestrator
template 8.19.0 -> 8.20.0 adds the gated §1a Direct-Read Policy and the
``Research Brief`` §6 format. The three equality-compared orchestrator goldens
(``orchestrator.declared-primary.md``, ``orchestrator.declared-subagent.md``,
``orchestrator.derived-primary.opencode.md``) were regenerated via
``render_orchestrator``; the masked-baseline comparisons
(``orchestrator.unset-derived-subagent.*``) keep their frozen 8.11.1 pins and
strip the delegation-first deviations via
``_strip_delegation_first_deviations`` in this module and
``tests/test_orchestrator_topology_docs.py``.
Rebaseline (intent-routing stage 6a, 2027-01-02): the gated ``Auswahl:``
pointer line and the pipeline ``Auswahl:`` / ``Nachbesserung:`` marks change
all nine ``orchestrator.unset-derived-subagent.*`` fixtures and the three
equality goldens; all were re-rendered via ``render_orchestrator``, the
masked-baseline masks stay unchanged.

Deviation after the ``aaed14c2`` freeze (#1400): the working-tree orchestrator
gained one unconditional line (Rule ``delivery-contract``). The frozen goldens
are the baseline replay and must not be hand-edited (see
``tests/fixtures/topology-golden/README.md``), so the line is stripped from the
current render before the body comparison.

Run: python3 -m pytest tests/test_orchestrator_topology_effective_flags.py -q
"""
from __future__ import annotations

import ast
import inspect
import re
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib import config as config_module  # noqa: E402
from scripts.lib.topology import (  # noqa: E402
    VALID_TOPOLOGIES,
    TopologyResolution,
    resolve_topology,
)
from scripts.lib.variables import (  # noqa: E402
    _effective_topology_flags,
    _topology_flags,
)

#: Provider-scoped render seams (plan §5 Tasks 4–6). From T4 onward they MUST
#: call the provider-aware helper; touching the global basis is AC-30 failure.
_RENDER_SEAMS = (
    "rules.py",
    "context.py",
    "agent_sync.py",
    "sync_pipeline.py",
    "agents.py",
    "isolation.py",
    "provider_transform.py",
)

#: The provider-less helper under ratchet — only ``config.py`` may call/import it.
_GLOBAL_BASIS_HELPER = "_effective_topology_flags"

_LIB_ROOT = _REPO_ROOT / "scripts" / "lib"

_POSITION_FLAGS = (
    "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY",
    "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT",
    "ORCH_TOPOLOGY_EFFECTIVE_HYBRID",
)

_ALL_MODES = ("strict", "advisory", "main-chat")

# (declared, effective, source) — one entry per position, at least one per
# source value, plus a declared-but-degraded case.
_TRIPLES = (
    (None, "primary", "derived"),
    (None, "subagent", "derived"),
    ("primary", "primary", "project"),
    ("subagent", "subagent", "provider-override"),
    ("hybrid", "hybrid", "project"),
    ("primary", "subagent", "project"),
)


def _resolution(declared, effective, source) -> TopologyResolution:
    degraded_from = declared if declared is not None and declared != effective else None
    return TopologyResolution(
        declared=declared,
        effective=effective,
        source=source,
        derived_from="providers.Claude.primary-role" if source == "derived" else None,
        degraded_from=degraded_from,
        degradation_reason=(
            f"degraded from {declared}" if degraded_from is not None else None
        ),
        verification_state="DOCUMENTED",
    )


def test_effective_flags_report_resolution_not_declaration():
    flags = {
        **_topology_flags("", explicit=False, source="derived"),
        **_effective_topology_flags(
            _resolution(None, "primary", "derived"), mode="strict"
        ),
    }

    assert flags["ORCH_TOPOLOGY_EFFECTIVE"] == "primary"
    assert flags["ORCH_TOPOLOGY_EXPLICIT"] == "false"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_PRIMARY"] == "true"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_SOURCE"] == "derived"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT"] == "false"


def test_effective_topology_is_never_none():
    for declared, effective, source in _TRIPLES:
        flags = _effective_topology_flags(
            _resolution(declared, effective, source), mode="strict"
        )

        assert flags["ORCH_TOPOLOGY_EFFECTIVE"] in VALID_TOPOLOGIES, (
            declared,
            effective,
            source,
        )
        assert flags["ORCH_TOPOLOGY_EFFECTIVE"] != ""
        assert flags["ORCH_TOPOLOGY_EFFECTIVE"] != "none"


def test_exactly_one_position_flag_is_true():
    for declared, effective, source in _TRIPLES:
        flags = _effective_topology_flags(
            _resolution(declared, effective, source), mode="advisory"
        )

        values = [flags[flag] for flag in _POSITION_FLAGS]
        assert values.count("true") == 1, (declared, effective, source)
        assert all(value in {"true", "false"} for value in values)
        assert flags[f"ORCH_TOPOLOGY_EFFECTIVE_{effective.upper()}"] == "true"


def test_inert_is_true_only_for_main_chat():
    resolution = _resolution(None, "primary", "derived")

    for mode in _ALL_MODES:
        flags = _effective_topology_flags(resolution, mode=mode)
        expected = "true" if mode == "main-chat" else "false"
        assert flags["ORCH_TOPOLOGY_INERT"] == expected, mode


def test_resolve_topology_ignores_mode():
    config = {
        "orchestrator": {"provider-overrides": {"Claude": {"topology": "primary"}}}
    }
    provider_config = {"Claude": {"primary-role": "orchestrator"}}
    capabilities = {
        "topology_support": {"primary": True, "subagent": True, "hybrid": True},
        "topology_degrade": {"primary": None, "subagent": None, "hybrid": None},
        "topology_verified_state": {
            "primary": "DOCUMENTED",
            "subagent": "DOCUMENTED",
            "hybrid": "DOCUMENTED",
        },
    }

    resolutions = [
        resolve_topology(
            config,
            "Claude",
            provider_config=provider_config,
            capabilities=capabilities,
            mode=mode,
            active_set=None,
        )
        for mode in _ALL_MODES
    ]

    assert {resolution.effective for resolution in resolutions} == {"primary"}
    assert {resolution.source for resolution in resolutions} == {"provider-override"}


# --- Task 3: the provider-less (non-authoritative) global basis -------------


def _global_orch_vars(orchestrator_cfg: dict) -> dict:
    """Run the real global builder and return the produced variables dict."""
    variables: dict = {}
    config_module._build_orch_variables(
        variables,
        [],
        {"orchestrator": orchestrator_cfg},
        _REPO_ROOT,
        project_root=_REPO_ROOT,
    )
    return variables


def test_global_block_is_declared_or_failsafe():
    unset = _global_orch_vars({})

    assert unset["ORCH_TOPOLOGY_EFFECTIVE"] == "subagent"
    assert unset["ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT"] == "false"
    assert unset["ORCH_TOPOLOGY_EFFECTIVE_PRIMARY"] == "false"
    assert unset["ORCH_TOPOLOGY_INERT"] == "false"
    assert unset["ORCH_TOPOLOGY_EFFECTIVE_SOURCE"] == "derived"
    # The declaration flags keep their IC-4 meaning and are not rewritten.
    assert unset["ORCH_TOPOLOGY"] == ""
    assert unset["ORCH_TOPOLOGY_EXPLICIT"] == "false"

    declared = _global_orch_vars({"topology": "primary"})

    assert declared["ORCH_TOPOLOGY_EFFECTIVE"] == "primary"
    assert declared["ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT"] == "true"
    assert declared["ORCH_TOPOLOGY_EFFECTIVE_SOURCE"] == "project"
    assert declared["ORCH_TOPOLOGY_EFFECTIVE_PRIMARY"] == "true"
    assert declared["ORCH_TOPOLOGY"] == "primary"
    assert declared["ORCH_TOPOLOGY_EXPLICIT"] == "true"

    # Unknown value fails safe to "subagent" here; the hard enum error stays in
    # _validate_orchestrator_topology.
    bogus = _global_orch_vars({"topology": "bogus"})

    assert bogus["ORCH_TOPOLOGY_EFFECTIVE"] == "subagent"
    assert bogus["ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT"] == "true"
    assert bogus["ORCH_TOPOLOGY"] == ""  # _topology_flags fails closed


def test_global_block_honours_main_chat():
    flags = _global_orch_vars({"mode": "main-chat"})

    assert flags["ORCH_MODE_MAIN_CHAT"] == "true"
    assert flags["ORCH_TOPOLOGY_INERT"] == "true"
    # INERT expresses the main-chat case; the position basis is unchanged.
    assert flags["ORCH_TOPOLOGY_EFFECTIVE"] == "subagent"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT"] == "true"


def test_global_block_is_documented_as_non_authoritative():
    source = inspect.getsource(config_module._build_orch_variables)

    assert "non-authoritative basis" in source, (
        "the global basis block must be documented as non-authoritative "
        "(RVW2-1190-09) so no seam treats it as a provider resolution"
    )

    # The produced values are the fail-safe basis, not a provider resolution:
    # a provider override must never leak into the provider-less dict.
    flags = _global_orch_vars(
        {"provider-overrides": {"Claude": {"topology": "primary"}}}
    )

    assert flags["ORCH_TOPOLOGY_EFFECTIVE"] == "subagent"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT"] == "false"
    assert flags["ORCH_TOPOLOGY_EFFECTIVE_SOURCE"] == "derived"
    assert flags["ORCH_TOPOLOGY"] == ""


def _basis_references(path: Path) -> tuple[list[int], list[int]]:
    """Return (call line numbers, import line numbers) for the global helper."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    calls: list[int] = []
    imports: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            is_basis_call = (
                isinstance(func, ast.Name) and func.id == _GLOBAL_BASIS_HELPER
            ) or (
                isinstance(func, ast.Attribute)
                and func.attr == _GLOBAL_BASIS_HELPER
            )
            if is_basis_call:
                calls.append(node.lineno)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == _GLOBAL_BASIS_HELPER:
                    imports.append(node.lineno)
    return calls, imports


def test_no_render_seam_reads_the_global_basis():
    """AC-30 ratchet: only config.py may consume the provider-less basis."""
    definition = (_LIB_ROOT / "variables.py").read_text(encoding="utf-8")
    assert f"def {_GLOBAL_BASIS_HELPER}(" in definition, (
        "ratchet target vanished from variables.py — update the ratchet with "
        "the new helper name instead of deleting it"
    )

    callers: dict[str, list[int]] = {}
    importers: dict[str, list[int]] = {}
    for path in sorted(_LIB_ROOT.rglob("*.py")):
        rel = path.relative_to(_LIB_ROOT).as_posix()
        if rel == "variables.py":  # the definition itself
            continue
        calls, imports = _basis_references(path)
        if calls:
            callers[rel] = calls
        if imports:
            importers[rel] = imports

    assert list(callers) == ["config.py"], (
        f"only the global builder may call {_GLOBAL_BASIS_HELPER}; "
        f"render seams must use _provider_topology_flags. Found: {callers}"
    )
    assert list(importers) == ["config.py"], (
        f"only the global builder may import {_GLOBAL_BASIS_HELPER}; "
        f"direct imports bypass the provider override. Found: {importers}"
    )

    # Explicit per-seam pin: a seam must neither call nor import the basis.
    for seam in _RENDER_SEAMS:
        assert seam not in callers, (
            f"render seam {seam} calls the provider-less "
            f"{_GLOBAL_BASIS_HELPER} — use _provider_topology_flags (AC-30)"
        )
        assert seam not in importers, (
            f"render seam {seam} imports the provider-less "
            f"{_GLOBAL_BASIS_HELPER} — use _provider_topology_flags (AC-30)"
        )



# --- Task 21: end-state byte identity (AC-16/AC-27) ------------------------

_TOPOLOGY_GOLDEN = _REPO_ROOT / "tests" / "fixtures" / "topology-golden"
_ORCHESTRATOR_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"

#: Sentinel for "the project does not write the key" (the derived state).
_UNSET = object()

#: The baseline commit of the plan (§2 M0): the template BEFORE the topology
#: gate was introduced. ``orchestrator.unset-derived-subagent.<provider>.md``
#: freezes that source rendered with the CURRENT renderer.
_BASELINE_TEMPLATE_COMMIT = "aaed14c2"

#: The baseline source is frozen as a committed fixture: ``git show`` exits 128
#: on a shallow CI clone, so the test must never depend on repository history.
_BASELINE_TEMPLATE_FIXTURE = (
    _TOPOLOGY_GOLDEN / f"baseline-{_BASELINE_TEMPLATE_COMMIT}-orchestrator.md"
)

#: Frontmatter lines that legitimately move with a template release. The body
#: (everything after the closing ``---``) must stay byte-identical.
_VOLATILE_FRONTMATTER_KEYS = ("version", "generated-from")

#: Deviation after the ``aaed14c2`` freeze: an unconditional orchestrator line
#: (Rule ``delivery-contract``, #1400) was added to the working-tree template.
#: It is orthogonal to the topology gate, so the baseline replay can never
#: contain it; re-pinning the frozen fixtures would break the replay contract
#: documented in ``tests/fixtures/topology-golden/README.md``. Strip exactly
#: that line (and its preceding blank line) from the current body before the
#: byte-identity comparison.
_UNCONDITIONAL_AFTER_BASELINE = (
    "Delivery sequence and proof at the handoff boundary: Rule `delivery-contract`."
)

#: #1549: second unconditional orchestrator paragraph added after the freeze
#: (dispatch verification). Same rule as #1400: strip it from the current body,
#: never re-pin the frozen baseline replay.
_UNCONDITIONAL_AFTER_BASELINE_1549 = (
    '**Dispatch verification (issue #1549, details: `rules/1-generic/worker-liveness.md`):** (1) After every dispatch, verify the child session really exists and runs (session ID resolves, first report/tool round arrives) — a tool-call block emitted as text is NOT a dispatch; resend it as a real tool call. (2) Never follow-up a completed child; new work always starts a FRESH session. (3) A passive wait needs a heartbeat and a per-dispatch timeout instead of waiting forever; set the deadline at dispatch (task-class defaults: small 15 min / no-activity 10 min, medium 30/20, long-running 90/60 upper bound) and record it in the tracker/checkpoint. (4) Shell probes during dispatch/debug follow `rules/1-generic/worker-shell-hygiene.md` (targeted paths/globs, `-m`/`--max-count`, `timeout N`; no unbounded `grep ... | head` scans); the harness/shell timeout is the external counterpart.'
)

#: #1772: follow-up to #1549 — same dispatch-verification paragraph now
#: carries task-relative deadlines and shell-hygiene reference. Strip both the
#: pre-#1772 and post-#1772 forms so baseline-replay comparisons stay valid.
_UNCONDITIONAL_AFTER_BASELINE_1549_LEGACY = (
    '**Dispatch verification (issue #1549, details: `rules/1-generic/worker-liveness.md`):** (1) After every dispatch, verify the child session really exists and runs (session ID resolves, first report/tool round arrives) — a tool-call block emitted as text is NOT a dispatch; resend it as a real tool call. (2) Never follow-up a completed child; new work always starts a FRESH session. (3) A passive wait needs a heartbeat and a timeout instead of waiting forever.'
)


#: #960: third unconditional orchestrator paragraph added after the freeze
#: (the §4 model_range tier bracket). Same rule as #1400/#1549: strip it from
#: the current body, never re-pin the frozen baseline replay.
_UNCONDITIONAL_AFTER_BASELINE_960 = (
    "**Model range (Taskgröße → Tier-Klammer):** Die Tier-Klammer je Taskgröße (`S`/`M`/`L`/`XL`) stammt aus dem optionalen top-level Block `model_range` der Projekt-Config (`.meta-config/project.yaml`). Der Sync klemmt Rollen mit deklariertem `size_class` bereits beim Rendern in diese Klammer. Ein `payload.tier_override` gewinnt gegenüber der Klammer (AC-4), muss aber innerhalb der Klammer gewählt und als `tier_override=<tier> (applied|rejected: <reason>)` protokolliert werden. Keine zweite Wahrheit: die Empfehlungstabelle (P2) wird hier nicht dupliziert — maßgeblich sind `MODEL_RANGE_DEFAULT` (`scripts/lib/tier_mapping.py`) und ADR 0010 (`docs/adr/0010-model-range-tier-clamp.md`)."
)


#: #1004 part E: the §7a resume subsection is unconditional template text added
#: after the freeze (its gate is the spec/plan workflow, not the topology key).
#: Same rule as #1400/#1549/#960: strip it from the current body, never re-pin
#: the frozen baseline replay. The leading newline is matched without a
#: preceding blank line because the Opencode validate branch renders the
#: heading directly after the §7 paragraph.
_RESUME_SECTION_RE = re.compile(
    r"\n### 7a\. Resume nach einer Welle \(Teil E, #1004\)\n.*?"
    r"(?=\n## 8\. Reflection loop)",
    re.S,
)

#: #1004 part E also extends the waiting output contract (a provider-conditional
#: block: only a background-dispatch provider renders it). Both lines are
#: post-baseline template text, so they are stripped like the section above.
_UNCONDITIONAL_AFTER_BASELINE_1004 = (
    "PLAN_RESUME: <plan_ref>#<task_id> | none   # open plan task of this wave (resume entry, #1004)",
    "- `PLAN_RESUME` points at the open plan task (`plan_ref` + `task_id`, #1004) while a ledger drives the wave; `none` when none does — the next turn resumes exactly there (§7a).",
)


def _strip_resume_section(body: str) -> str:
    """Strip the post-baseline §7a resume subsection and its contract lines."""
    body = _RESUME_SECTION_RE.sub("", body)
    for line in _UNCONDITIONAL_AFTER_BASELINE_1004:
        body = body.replace("\n" + line, "")
    return body


_DELEGATION_FIRST_SECTION_RE = re.compile(
    r"\n\n### 1a\. Delegation-first — Direct-Read Policy\n.*?"
    r"(?=\n\n## 2\. Pipeline match check)",
    re.S,
)
_BRIEF_BLOCK_RE = re.compile(
    r"\n\n\*\*(?:Context format|Research Brief) \(mandatory\):\*\*\n.*?"
    r"(?=\n\n## 7\. BARRIER protocol)",
    re.S,
)


def _strip_delegation_first_deviations(body: str) -> str:
    """Strip the post-baseline delegation-first template wave (SPEC-DF).

    The masked-baseline fixtures replay the pre-topology ``aaed14c2`` template
    and keep their frozen provenance pins. The orchestrator template later
    gained the gated §1a Direct-Read Policy and replaced the legacy ``Context
    format`` block with the ``Research Brief`` block; both are orthogonal to
    topology, so the current body is reverted to the baseline-era shape before
    the byte-identity comparison (the baseline keeps its legacy block stripped
    by the same helper).
    """
    body = _DELEGATION_FIRST_SECTION_RE.sub("", body)
    return _BRIEF_BLOCK_RE.sub("", body)


#: D9/D10/D11 (local model routing, task-8/16): unconditional post-baseline
#: template additions orthogonal to the topology gate. The frozen baseline
#: goldens replay the pre-topology template and must not be re-pinned, so the
#: current body is reverted to the baseline shape before comparison.
_D10_SECTION_RE = re.compile(
    r"\n\n## 4b\. Runtime local-delegation instructions\n.*?"
    r"(?=\n\n## 5\. Pre-delegation self-validation gate)",
    re.S,
)
_SPAWN_LIMITS_BLOCK_RE = re.compile(
    r"\n\n?Spawn-Limits \(per model class;.*?"
    r"\n- Audit: record spawn-class=<class> [^\n]*",
    re.S,
)
_D9_WRITE_VERIFICATION_RE = re.compile(
    r"\n\n\*\*Write verification \(D9, unconditional[^\n]*"
    r"(?:\n\*\*Runtime local instruction pointer:\*\*[^\n]*)?",
)
_D9_D11_RECOVERY_RE = re.compile(
    r"\n\n\*\*Failed write verification \(D9, §6\):\*\*[^\n]*"
    r"\n\*\*Spawn-limit recovery \(D11; §6 block\):\*\*[^\n]*",
)
_D11_SPAWN_COUNTERS_RE = re.compile(
    r"\n\*\*Spawn counters \(D11, tracker/checkpoint, assignment-scoped\):\*\*\n.*?"
    r"never auto-proceeding\)\.",
    re.S,
)
_BARRIER_WRITE_PROOF_SENTENCE = (
    " A report claiming `done`/`success` without write proof (§6) is captured as "
    "`status: failed` — never as success: it must not enter the status table as "
    "success, the BARRIER success count, or the success summary"
)
_LOCAL_DELEGATION_MENTION_RE = re.compile(
    r"\n\*\*Local delegation mention:\*\*[^\n]*",
)


def _strip_local_routing_sections(body: str) -> str:
    """Strip the post-baseline D9/D10/D11 local-routing template additions."""
    body = _D10_SECTION_RE.sub("", body)
    body = _D9_WRITE_VERIFICATION_RE.sub("", body)
    body = _D9_D11_RECOVERY_RE.sub("", body)
    body = _SPAWN_LIMITS_BLOCK_RE.sub("", body)
    body = _D11_SPAWN_COUNTERS_RE.sub("", body)
    body = _LOCAL_DELEGATION_MENTION_RE.sub("", body)
    return body.replace(_BARRIER_WRITE_PROOF_SENTENCE, "")


def _strip_unconditional_after_baseline(body: str) -> str:
    for line in (
        _UNCONDITIONAL_AFTER_BASELINE,
        _UNCONDITIONAL_AFTER_BASELINE_1549,
        _UNCONDITIONAL_AFTER_BASELINE_1549_LEGACY,
        _UNCONDITIONAL_AFTER_BASELINE_960,
    ):
        body = body.replace("\n\n" + line, "")
    body = _strip_delegation_first_deviations(body)
    body = _strip_resume_section(body)
    body = _strip_local_routing_sections(body)
    return _strip_ask_user_guide(body)


#: Ask-user guide markers (#1113): a second post-baseline, topology-independent
#: template addition, gated on the ``ASK_USER_*`` flags. Its rendered text is
#: provider-dependent (native tool name), so it is stripped by marker instead
#: of a frozen literal.
_ASK_USER_GUIDE_START = ("**Frage-Tool:**", "**Frage-Guide (Relay/Prosa)")
_ASK_USER_GUIDE_END = ("\n\n## ", "\n\n**Fail-closed")


def _strip_ask_user_guide(text: str) -> str:
    """Remove the rendered ask-user guide between its markers and the next anchor."""
    starts = [i for i in (
        text.find("\n\n" + marker) for marker in _ASK_USER_GUIDE_START
    ) if i != -1]
    if not starts:
        return text
    start = min(starts)
    ends = [i for i in (
        text.find(anchor, start) for anchor in _ASK_USER_GUIDE_END
    ) if i != -1]
    end = min(ends) if ends else len(text)
    return text[:start] + text[end:]


def orchestrator_template_at(commit: str) -> str:
    """Return the orchestrator template frozen for *commit* (baseline source).

    Reads the committed fixture
    ``tests/fixtures/topology-golden/baseline-<commit>-orchestrator.md`` instead
    of ``git show <commit>:agents/1-generic/orchestrator.md`` — a shallow CI
    clone carries no history for the baseline commit.
    """
    fixture = _TOPOLOGY_GOLDEN / f"baseline-{commit}-orchestrator.md"
    assert fixture.is_file(), (
        f"missing committed baseline fixture {fixture.relative_to(_REPO_ROOT).as_posix()} — "
        f"generate it once with `git show "
        f"{_BASELINE_TEMPLATE_COMMIT}:agents/1-generic/orchestrator.md` in a full clone"
    )
    return fixture.read_text(encoding="utf-8")


def _provider_config(provider: str, config: dict):
    from scripts.lib.providers import load_providers_config

    provider_config = load_providers_config(_REPO_ROOT, config)
    if provider not in provider_config:  # pragma: no cover - guard for config edits
        raise AssertionError(f"provider {provider!r} not in ai-providers registry")
    return provider_config


def render_orchestrator(
    provider: str,
    project_root: Path,
    *,
    template_text: str | None = None,
    topology=_UNSET,
    active_set=frozenset(),
) -> str:
    """Render ``agents/1-generic/orchestrator.md`` through the real sync path.

    Mirrors ``sync_agents_for_provider`` for ONE role without writing into the
    repository (everything lands in *project_root*). *topology* overrides the
    project declaration: the ``_UNSET`` sentinel REMOVES the key, which is the
    derived state (all ``ORCH_TOPOLOGY_*`` declaration flags fail closed).

    *template_text* renders arbitrary template bytes through the SAME pipeline
    (used to replay the ``aaed14c2`` baseline with the current renderer);
    ``None`` reads the working-tree template.
    """
    import copy

    from scripts.lib.agent_sync import (
        _apply_content_pipeline,
        _build_provider_vars,
        _finalize_agent_content,
        _parse_frontmatter_yaml,
        _resolve_sync_targets,
        _tools_can_spawn,
    )
    from scripts.lib.config import build_variables, load_config
    from scripts.lib.frontmatter import extract_frontmatter_field
    from scripts.lib.log import SyncLog

    project_root = Path(project_root)
    project_root.mkdir(parents=True, exist_ok=True)
    # A consumer project is a Git root; otherwise no hook prose is rendered.
    subprocess.run(["git", "init", "-q"], cwd=project_root, check=True)

    config = copy.deepcopy(load_config(_REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml"))
    orchestrator_cfg = dict(config.get("orchestrator") or {})
    if topology is _UNSET:
        orchestrator_cfg.pop("topology", None)
    else:
        orchestrator_cfg["topology"] = topology
    config["orchestrator"] = orchestrator_cfg

    text = (
        template_text
        if template_text is not None
        else _ORCHESTRATOR_TEMPLATE.read_text(encoding="utf-8")
    )
    lead, _sep, _body = text.partition("\n---")
    assert lead.startswith("---"), "orchestrator template lost its frontmatter"

    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    provider_config = _provider_config(provider, config)
    log = SyncLog()
    pc, _role_map, _overrides, target_dir = _resolve_sync_targets(
        provider, provider_config, _REPO_ROOT, project_root, config, True, log
    )
    assert pc is not None, f"{provider} provider config missing"

    source_path = _ORCHESTRATOR_TEMPLATE
    target_path = target_dir / "orchestrator.md"
    can_spawn = _tools_can_spawn(_parse_frontmatter_yaml(text).get("tools"))
    source_version = extract_frontmatter_field(text, "version")
    description = (
        extract_frontmatter_field(text, "description") or "Orchestrator fixture."
    )

    details_dir = f".{provider.lower()}/pipeline-details"
    variables.setdefault("PIPELINE_DETAILS_DIR", details_dir)
    merged = _build_provider_vars(
        pc, provider, variables, _REPO_ROOT, config=config, active_set=active_set
    )
    merged.setdefault("PIPELINE_DETAILS_DIR", details_dir)

    content = _apply_content_pipeline(
        text, config, provider, merged,
        "agents/1-generic/orchestrator.md", None, _REPO_ROOT, log,
    )
    return _finalize_agent_content(
        content, "orchestrator", "orchestrator.md", source_path, provider,
        provider_config, source_version, description, can_spawn, config,
        _REPO_ROOT, project_root, target_path, variables, False, log,
        active_set=active_set,
    )


def _split_frontmatter(text: str) -> tuple[str, str]:
    assert text.startswith("---\n")
    end = text.index("\n---\n", 3)
    return text[4:end], text[end + 5:]


def _frontmatter_delta(expected: str, actual: str) -> list[tuple[str, str]]:
    """Return the ``(expected_line, actual_line)`` pairs of the frontmatter diff."""
    import difflib

    expected_fm, _ = _split_frontmatter(expected)
    actual_fm, _ = _split_frontmatter(actual)
    pairs: list[tuple[str, str]] = []
    for line in difflib.ndiff(expected_fm.splitlines(), actual_fm.splitlines()):
        if line.startswith("- "):
            pairs.append((line[2:], ""))
        elif line.startswith("+ "):
            if pairs and pairs[-1][1] == "":
                pairs[-1] = (pairs[-1][0], line[2:])
            else:
                pairs.append(("", line[2:]))
    return pairs


#: #1418: a provider that strips the release pins (Gemini) keeps them in the
#: ``agent-meta-provenance`` comment right after the frontmatter instead.
_PROVENANCE_LINE_PREFIX = "<!-- agent-meta-provenance:"


def _provenance_pins(body: str) -> tuple[str, dict[str, str]]:
    """Body with the provenance release pins masked, plus the masked values."""
    import re

    pins: dict[str, str] = {}
    pin_re = re.compile(
        r"\b(" + "|".join(map(re.escape, _VOLATILE_FRONTMATTER_KEYS)) + r")=(\S+)")

    def _mask(match):
        pins[match.group(1)] = match.group(2)
        return f"{match.group(1)}=<PIN>"

    lines = [
        pin_re.sub(_mask, line) if line.startswith(_PROVENANCE_LINE_PREFIX) else line
        for line in body.split("\n")
    ]
    return "\n".join(lines), pins


#: Ask-user surface lines (#1113): post-baseline template additions to the
#: frontmatter -- the canonical tool token and its Opencode-family permission
#: mapping. Topology-independent, like the guide stripped from the body above.
_ASK_USER_FRONTMATTER_LINES = ("- AskUserQuestion", "  question: allow")

# Batch 4 (#1708, #1723, #1743, #1772): post-baseline template deltas
# orthogonal to topology. The frozen aaed14c2 goldens replay the pre-topology
# template and must not be re-pinned, so current output is normalized to the
# baseline shape before the byte-identity comparison.
_BATCH4_SINGLE_SHOT_HANDBACK_RE = re.compile(
    r"\n\*\*Hand-back \(background dispatch, single-shot, issue #1723\):\*\*[^\n]*"
)
_BATCH4_CHECKPOINT_REWRITES = [
    (
        "resume context. It writes nothing. A legacy manual `.meta-viz/checkpoint-<ts>.json`\n"
        "format remains readable for backward compatibility, but the runtime does not\n"
        "write it.",
        "resume context. It writes nothing. The manual `.meta-viz/checkpoint-<ts>.json` format\n"
        "documented above remains readable for backward compatibility, but the runtime does not\n"
        "write it.",
    ),
    (
        "distinct from any manually-written checkpoint format), it writes `.meta-viz/progress/current.md`",
        "distinct from the manually-written checkpoint format above), it writes `.meta-viz/progress/current.md`",
    ),
    (
        "is for a human glancing at the repo, not parsed by any code path.",
        "is for a human glancing at the repo, not parsed by any code path — no replacement for the manually\n"
        "written checkpoint format above.",
    ),
]


def _strip_batch4_template_deltas(body: str) -> str:
    """Normalize Batch 4 post-baseline template deltas to baseline shape."""
    body = body.replace(
        "- **Task tracking (if available)** — plan/status",
        "- **TodoWrite** — plan/status",
    )
    body = _BATCH4_SINGLE_SHOT_HANDBACK_RE.sub("", body)
    for new, old in _BATCH4_CHECKPOINT_REWRITES:
        body = body.replace(new, old)
    return body


_BATCH4_FRONTMATTER_LINES = ("  - TodoWrite", "- TodoWrite")


def _assert_body_identity(baseline: str, current: str) -> None:
    """AC-16/AC-27: only the two version pins may differ, the body never does."""
    _, baseline_body = _split_frontmatter(baseline)
    _, current_body = _split_frontmatter(current)
    baseline_body, baseline_pins = _provenance_pins(baseline_body)
    current_body, current_pins = _provenance_pins(current_body)
    baseline_body = _strip_unconditional_after_baseline(baseline_body)
    current_body = _strip_unconditional_after_baseline(current_body)
    baseline_body = _strip_batch4_template_deltas(baseline_body)
    current_body = _strip_batch4_template_deltas(current_body)
    assert baseline_body == current_body, (
        "an unset `orchestrator.topology` (derived subagent) changed the "
        "rendered body of the orchestrator — the topology gate must be a "
        "no-op in that state (AC-16/AC-27)"
    )

    delta = [
        (expected, actual)
        for expected, actual in _frontmatter_delta(baseline, current)
        if actual not in _ASK_USER_FRONTMATTER_LINES
        and expected not in _BATCH4_FRONTMATTER_LINES
        and actual not in _BATCH4_FRONTMATTER_LINES
    ]
    comment_keys = [
        key for key in _VOLATILE_FRONTMATTER_KEYS
        if baseline_pins.get(key) != current_pins.get(key)
    ]
    # When the golden was rebaselined to the current template, the two pins may
    # be identical; the body identity check above is still the real ratchet.
    if delta or comment_keys:
        keys = [line.split(":", 1)[0] for line, _ in delta] + comment_keys
        assert keys == list(_VOLATILE_FRONTMATTER_KEYS), (
            "an unset topology may only move `version` and `generated-from` in the "
            f"frontmatter; unexpected delta: {delta!r}"
        )


_ACTIVE_PROVIDERS = ("Claude", "Opencode", "Gemini")


@pytest.mark.parametrize("provider", _ACTIVE_PROVIDERS)
def test_unset_topology_subagent_render_is_byte_identical(provider, tmp_path):
    """AC-16/AC-27: declaring nothing renders the pre-topology bytes.

    The fixture is the ``aaed14c2`` template replayed through the CURRENT
    renderer (never hand-written). The working-tree template must produce the
    same body for every active provider when the key is missing and the
    provider's ``primary-role`` is absent from the ActiveSet (derived
    ``subagent``).
    """
    golden_path = _TOPOLOGY_GOLDEN / f"orchestrator.unset-derived-subagent.{provider.lower()}.md"
    assert golden_path.is_file(), (
        f"missing frozen baseline {golden_path.name} — regenerate it by replaying "
        f"the committed fixture "
        f"`{_BASELINE_TEMPLATE_FIXTURE.relative_to(_REPO_ROOT).as_posix()}` "
        "through render_orchestrator(provider, ...)"
    )
    baseline = golden_path.read_text(encoding="utf-8")

    current = render_orchestrator(provider, tmp_path / "current")
    _assert_body_identity(baseline, current)

    # The state under test really is "derived subagent": the else branch of
    # both conditionals (neither primary nor explicit) must have rendered.
    _, body = _split_frontmatter(current)
    assert "**Singleton:** Self-spawn" in body, (
        f"{provider}: the unset-key/derived state did not render the legacy "
        "singleton branch — the byte-identity claim would be vacuous"
    )
    assert "**Singleton (session entry):**" not in body
    assert "**Singleton (subagent):**" not in body


# --- O15 (PR D / P11): render goldens for the 6 remaining providers ---------
# The byte-identity ratchet above froze the unset-topology/derived-subagent
# render for only 3 of 9 registered providers (Claude, Opencode, Gemini —
# O15). These 6 goldens close that gap. Each golden is the aaed14c2 baseline
# template replayed through the CURRENT renderer for that provider (never hand
# written); only `version`/`generated-from` may drift in the frontmatter, the
# body is byte-frozen. Codex renders a native TOML document and has no
# Markdown frontmatter delimiter, so its body is compared inside
# `developer_instructions` while the `# version:` comment may drift.

_MISSING_PROVIDERS = ("Continue", "Copilot", "Mammouth", "Codex", "ZCode", "KimiCode")
_CODEX_BODY_MARKER = 'developer_instructions = """'


def _codex_body(text: str) -> str:
    """The developer_instructions body of a Codex TOML agent document."""
    start = text.index(_CODEX_BODY_MARKER) + len(_CODEX_BODY_MARKER)
    end = text.index('"""', start)
    return text[start:end]


@pytest.mark.parametrize("provider", _MISSING_PROVIDERS)
def test_unset_topology_golden_for_remaining_providers(provider, tmp_path):
    """O15: the 6 providers without a frozen baseline now have one, and their
    unset-topology render stays byte-identical to it (version pin excepted)."""
    golden_path = (
        _TOPOLOGY_GOLDEN
        / f"orchestrator.unset-derived-subagent.{provider.lower()}.md"
    )
    assert golden_path.is_file(), (
        f"missing frozen baseline {golden_path.name} — regenerate it by replaying "
        f"`{_BASELINE_TEMPLATE_FIXTURE.relative_to(_REPO_ROOT).as_posix()}` "
        f"through render_orchestrator('{provider}', ...)"
    )
    golden = golden_path.read_text(encoding="utf-8")
    current = render_orchestrator(provider, tmp_path / "current")

    if provider == "Codex":
        assert _strip_unconditional_after_baseline(
            _codex_body(golden)
        ) == _strip_unconditional_after_baseline(_codex_body(current)), (
            "Codex: the unset-topology render changed the orchestrator body"
        )
    else:
        _assert_body_identity(golden, current)


def test_frozen_baseline_fixture_replays_the_baseline_template(tmp_path):
    """The unset-derived-subagent golden matches the current renderer (no hand edits).

    Renders the current working-tree template through the current renderer and
    requires byte identity with the frozen
    ``orchestrator.unset-derived-subagent.claude.md`` golden. Rebaseline the
    golden when an intentional template change lands (Batch 4 and later).
    """
    replayed = render_orchestrator("Claude", tmp_path / "replay")
    frozen = (
        _TOPOLOGY_GOLDEN / "orchestrator.unset-derived-subagent.claude.md"
    ).read_text(encoding="utf-8")
    assert replayed == frozen, (
        "the frozen unset-derived-subagent golden drifted from the current "
        "template rendered with the current renderer — rebaseline the golden"
    )


def test_default_effective_is_primary_or_subagent():
    """AC-16: the effective position is always a real position, never empty.

    Covers the provider-less default basis (the repo's own declared config) and
    the provider-scoped resolution for every active provider, with the key
    unset (both derived outcomes) and declared.
    """
    import copy

    from scripts.lib.config import load_config
    from scripts.lib.variables import _provider_topology_flags

    variables, _ = config_module.build_variables(
        load_config(_REPO_ROOT / ".meta-config" / "project.yaml"),
        _REPO_ROOT,
        _REPO_ROOT,
    )
    assert variables["ORCH_TOPOLOGY_EFFECTIVE"] in {"primary", "subagent"}
    assert variables["ORCH_TOPOLOGY_EFFECTIVE"] not in {"", "none", "hybrid"}

    unset = copy.deepcopy(load_config(_REPO_ROOT / ".meta-config" / "project.yaml"))
    orchestrator_cfg = dict(unset.get("orchestrator") or {})
    orchestrator_cfg.pop("topology", None)
    unset["orchestrator"] = orchestrator_cfg

    for provider in _ACTIVE_PROVIDERS:
        for active_set in (frozenset({"orchestrator"}), frozenset()):
            flags = _provider_topology_flags(
                unset, provider, agent_meta_root=_REPO_ROOT,
                mode="strict", active_set=active_set,
            )
            assert flags["ORCH_TOPOLOGY_EFFECTIVE"] in {"primary", "subagent"}, (
                provider, active_set, flags["ORCH_TOPOLOGY_EFFECTIVE"]
            )
            assert flags["ORCH_TOPOLOGY_EFFECTIVE"] not in {"", "none", "hybrid"}
