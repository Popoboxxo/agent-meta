"""check_spec_plan_workflow: required sections incl. pipeline_stages,
no-placeholder, traceability, approval marker, ledger format, plan graph.
effective_enabled=false returns [] (no-op)."""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.checkpoint import Checkpoint, CheckpointStore
from lib.approval import provenance_line_numbers
from lib.consistency.report import Severity
from lib.consistency.spec_plan import (
    _parse_plan_tasks,
    check_spec_plan_workflow,
    parse_task_ledgers,
)

_ENABLED = {"spec-plan-workflow": {"enabled": True}}
_DISABLED = {"spec-plan-workflow": {"enabled": False}}

_GOOD_SPEC = (
    "# Demo — Spec\n> Status: APPROVED (2026-09-13)\n"
    "## Problem\nDemo-Problem\n"
    "## Ziel\nDemo-Ziel\n"
    "## Nicht-Ziele\nDemo-Nicht-Ziel\n"
    "## Interface Contracts\n"
    "## Datenfluss\n"
    "## Acceptance Criteria\n1. AC-1\n"
    "## Offene Fragen + Risiken\n"
    "## Trace-Anker: spec-id: SPEC-demo\n"
)


def _plan(text: str) -> str:
    return (
        "# Demo Implementation Plan\n> Status: geplant\n"
        "**Goal:** demo\n**Architecture:** demo\n**Tech Stack:** demo\n"
        "**Spec:** docs/specs/2026-09-13-demo-design.md\n"
        "## Global Constraints\n- stdlib only\n"
        "## File Structure\n- Create: docs/specs/x.md\n"
        "## Trace-Anker: spec-id: SPEC-demo\n"
        "---\npipeline_stages:\n  implement: 1\n---\n"
        + text
    )


def _write(tmp_path: Path, spec: str, plan: str) -> Path:
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "plans").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "2026-09-13-demo-design.md").write_text(spec, encoding="utf-8")
    (tmp_path / "docs" / "plans" / "2026-09-13-demo.md").write_text(plan, encoding="utf-8")
    return tmp_path


def test_disabled_returns_empty(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("- [x] Task 1\n"))
    assert check_spec_plan_workflow(
        tmp_path, _DISABLED, agent_meta_root=REPO_ROOT,
    ) == []


def test_good_artifacts_pass(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )
    assert findings == []


def test_missing_pipeline_stages_is_error(tmp_path):
    plan = _plan("- [x] Task 1\n").replace(
        "pipeline_stages:\n  implement: 1\n", "",
    )
    _write(tmp_path, _GOOD_SPEC, plan)
    findings = check_spec_plan_workflow(
        tmp_path, {**_ENABLED, "dod": {"spec-plan-required": True}},
        agent_meta_root=REPO_ROOT,
    )
    checks = {f.check for f in findings}
    assert "spec_plan_required_sections" in checks
    assert any(f.severity == Severity.ERROR for f in findings)


def test_placeholder_is_error(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("- [ ] TBD\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )
    assert any(f.check == "spec_plan_no_placeholder" for f in findings)


def test_plan_graph_no_false_positive_on_acyclic_plan(tmp_path):
    plan = _plan(
        "### Task 1\n**Files:** Modify: a.py\n### Task 2\n**Files:** Modify: b.py\n"
    )
    _write(tmp_path, _GOOD_SPEC, plan)
    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )
    assert not any(f.check == "spec_plan_plan_graph" and f.severity == Severity.ERROR
                   for f in findings)


def test_parse_plan_tasks_hyphen_header():
    # G-03/AC-01: hyphenated ids must yield the full id, not ``task``; the old
    # numeric ``### Task <n>`` form keeps working.
    tasks = _parse_plan_tasks(
        "### Task task-1: Hyphen\n"
        "### Task 2 \u2014 Numeric\n"
        "### Task task-3: Third\n"
    )
    assert [t.task_id for t in tasks] == ["task-1", "task-2", "task-3"]
    assert tasks[0].prompt == "Hyphen"
    assert tasks[1].prompt == "Numeric"


def test_parse_plan_tasks_files_block_is_only_ownership_source():
    """Issue #848: prose and ``**Interfaces:**`` paths are not ownership.

    Only ``Modify:``/``Create:`` declarations inside the ``**Files:**``
    sub-block (up to the next bold ``**<Field>:**`` header) count.
    """
    tasks = _parse_plan_tasks(
        "### Task 1: alpha\n"
        "Prose explaining Modify: scripts/shared.py and Create: b.py.\n"
        "**Files:** Modify: a.py, Create: b.py\n"
        "**Interfaces:** Create: scripts/shared.py\n"
        "**Agent:** developer\n"
        "### Task 2: beta\n"
        "**Files:**\n"
        "- Modify: c.py\n"
        "**Interfaces:** Modify: scripts/shared.py\n"
    )
    assert [t.task_id for t in tasks] == ["task-1", "task-2"]
    assert tasks[0].files_touched == ("a.py", "b.py")
    assert tasks[1].files_touched == ("c.py",)


def test_parse_plan_tasks_files_block_accepts_plain_field_headers():
    """Issue #848 (F1): the ownership block must accept plain field headers.

    Like the sibling parsers, the ``Files:``/field headers are bold-optional.
    A plain ``Interfaces:`` line after the block is a boundary (its paths are
    not ownership), a plain ``Files:`` header still captures ownership, and a
    label outside the known field set (``**Note:**``) must not truncate the
    block.
    """
    tasks = _parse_plan_tasks(
        "### Task 1: alpha\n"
        "Files: Modify: a.py\n"
        "**Note:** a remark that must not truncate the block\n"
        "Create: b.py\n"
        "Interfaces: Create: scripts/shared.py\n"
        "### Task 2: beta\n"
        "Files: Modify: c.py, Create: d.py\n"
    )
    assert [t.task_id for t in tasks] == ["task-1", "task-2"]
    # Plain ``Files:`` captured; the unknown ``**Note:**`` label did not end
    # the block, so ``Create: b.py`` was still owned.
    assert tasks[0].files_touched == ("a.py", "b.py")
    # The plain ``Interfaces:`` header terminated the block before its paths.
    assert "scripts/shared.py" not in tasks[0].files_touched
    assert tasks[1].files_touched == ("c.py", "d.py")


def test_plan_graph_sequential_plan_sharing_files_has_no_overlap_error(tmp_path):
    """Issue #848: a sequential ``Depends on:`` chain may reuse files.

    File-overlap errors belong to ``parallel_group`` fanout only, so the
    plan-graph check must not flag a sequential plan.
    """
    plan = _plan(
        "### Task 1: alpha\n"
        "**Agent:** developer\n**Files:** Modify: scripts/shared.py\n"
        "### Task 2: beta\n"
        "**Agent:** tester\n**Files:** Modify: scripts/shared.py\n"
        "**Depends on:** task-1\n"
    )
    # Guard against a vacuous pass: the plan must actually yield both tasks.
    assert [t.task_id for t in _parse_plan_tasks(plan)] == ["task-1", "task-2"]
    _write(tmp_path, _GOOD_SPEC, plan)
    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )
    assert not any(
        f.check == "spec_plan_plan_graph" and f.severity == Severity.ERROR
        for f in findings
    ), str(findings)


def test_parse_task_ledgers_counts_and_offsets(tmp_path):
    text = (
        "### Task 1: First\n"
        "- [x] Step a\n"
        "- [ ] Step b\n"
        "### Task task-2: Second\n"
        "- [x] Step c\n"
        "- [X] Step d\n"
        "### Task 3: Empty\n"
    )
    plan = tmp_path / "2026-09-13-demo.md"
    plan.write_text(text, encoding="utf-8")

    ledgers = parse_task_ledgers(plan)
    assert set(ledgers) == {"task-1", "task-2", "task-3"}

    first = ledgers["task-1"]
    assert first["total"] == 2
    assert first["checked"] == 1
    assert first["complete"] is False

    second = ledgers["task-2"]
    assert second["total"] == 2
    assert second["checked"] == 2
    assert second["complete"] is True

    # A block without checkboxes is present but never ``complete``.
    empty = ledgers["task-3"]
    assert empty["total"] == 0
    assert empty["checked"] == 0
    assert empty["complete"] is False

    # Offsets span header -> next header / end of document.
    assert text[first["start"]:first["end"]] == text[:text.index("### Task task-2")]
    assert text[first["start"]:first["end"]].startswith("### Task 1:")
    assert text[second["start"]:second["end"]].startswith("### Task task-2:")
    assert second["end"] == empty["start"]
    assert empty["end"] == len(text)

    # Missing plan file degrades to an empty ledger instead of raising.
    assert parse_task_ledgers(tmp_path / "missing.md") == {}


def test_parse_task_ledgers_normalizes_ids(tmp_path):
    plan = tmp_path / "2026-09-13-demo.md"
    plan.write_text(
        "### Task 1: Numeric\n- [x] a\n"
        "### Task task-2: Canonical\n- [ ] b\n"
        "### Task TASK-3: Upper\n- [x] c\n",
        encoding="utf-8",
    )
    ledgers = parse_task_ledgers(plan)
    assert set(ledgers) == {"task-1", "task-2", "task-3"}
    assert ledgers["task-2"]["complete"] is False
    assert ledgers["task-3"]["complete"] is True


# ---------------------------------------------------------------------------
# Ledger drift against the checkpoint store (AC-15/AC-16/AC-34, M2)
# ---------------------------------------------------------------------------

def _checkpoint(tmp_path: Path, task_id: str, status: str,
                plan_id: str = "2026-09-13-demo") -> None:
    CheckpointStore(project_root=tmp_path).save_checkpoint(
        "sess-1",
        Checkpoint(
            task_id=task_id,
            agent="developer",
            task_description="demo",
            status=status,
            plan_id=plan_id,
        ),
    )


def _drift(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_ledger_drift"]


def test_drift_ledger_ahead_of_checkpoints(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [x] Step a\n"))
    _checkpoint(tmp_path, "task-1", "in_progress")

    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )

    drift = _drift(findings)
    assert len(drift) == 1
    assert drift[0].severity == Severity.WARNING


def test_drift_checkpoint_ahead_of_ledger(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [ ] Step a\n"))
    _checkpoint(tmp_path, "task-1", "completed")

    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )

    assert len(_drift(findings)) == 1


def test_drift_status_complete_but_ledger_open(tmp_path):
    plan = _plan("### Task 1: First\n- [ ] Step a\n").replace(
        "> Status: geplant", "> Status: complete",
    )
    _write(tmp_path, _GOOD_SPEC, plan)
    _checkpoint(tmp_path, "task-1", "in_progress")

    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )

    assert len(_drift(findings)) == 1


def test_drift_skipped_without_sessions(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [x] Step a\n"))

    findings = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
    )

    assert _drift(findings) == []


def test_drift_disabled_flag_suppresses_finding(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [x] Step a\n"))
    _checkpoint(tmp_path, "task-1", "in_progress")
    config = {
        "spec-plan-workflow": {
            "enabled": True,
            "ledger-drift": {"enabled": False},
        },
    }

    findings = check_spec_plan_workflow(
        tmp_path, config, agent_meta_root=REPO_ROOT,
    )

    assert _drift(findings) == []


def test_drift_severity_override(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [x] Step a\n"))
    _checkpoint(tmp_path, "task-1", "in_progress")
    config = {
        "spec-plan-workflow": {
            "enabled": True,
            "ledger-drift": {"severity": "ERROR"},
        },
    }

    findings = check_spec_plan_workflow(
        tmp_path, config, agent_meta_root=REPO_ROOT,
    )

    drift = _drift(findings)
    assert len(drift) == 1
    assert drift[0].severity == Severity.ERROR


def test_drift_is_changed_files_scoped(tmp_path):
    # AC-34 (F4): a mismatching plan that is not in changed_files stays silent,
    # the same plan being changed is drift-checked.
    _write(tmp_path, _GOOD_SPEC, _plan("### Task 1: First\n- [x] Step a\n"))
    _checkpoint(tmp_path, "task-1", "in_progress")

    out_of_scope = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT, changed_files=set(),
    )
    assert _drift(out_of_scope) == []

    in_scope = check_spec_plan_workflow(
        tmp_path, _ENABLED, agent_meta_root=REPO_ROOT,
        changed_files={"docs/plans/2026-09-13-demo.md"},
    )
    assert len(_drift(in_scope)) == 1


_DRAFT_SPEC = "# Demo — Spec\n> Status: DRAFT\n"


def test_dashed_task_headers_still_trigger_approval_gate(tmp_path):
    _write(tmp_path, _DRAFT_SPEC, _plan("### T1 — step one\n### T2 — step two\n"))
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    assert any(f.check == "spec_plan_approval_marker" and f.severity == Severity.ERROR
               for f in findings)


def test_task_like_headers_without_parsed_tasks_report_explicit_finding(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### T1 — step one\n"))
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    assert any(f.check == "spec_plan_no_tasks_detected" and f.severity == Severity.WARNING
               for f in findings)


def test_canonical_task_headers_produce_no_new_findings(tmp_path):
    _write(tmp_path, _GOOD_SPEC, _plan("### Task T1: step one\n"))
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    assert not any(f.check == "spec_plan_no_tasks_detected" for f in findings)
    assert not any(f.check == "spec_plan_approval_marker" for f in findings)


def test_bold_approved_value_counts_as_approved(tmp_path):
    spec = _GOOD_SPEC.replace("> Status: APPROVED (2026-09-13)", "> Status: **APPROVED** — 2026-09-13")
    _write(tmp_path, spec, _plan("### T1 — step one\n"))
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    assert not any(f.check == "spec_plan_approval_marker" for f in findings)


def test_classify_spec_suffix_is_spec():
    from lib.consistency.spec_plan import _classify
    assert _classify("2026-11-09-x-spec.md") == "spec"
    assert _classify("2026-11-09-x-design.md") == "spec"
    assert _classify("2026-11-09-x-plan.md") == "plan"
    assert _classify("2026-11-09-x-spike.md") == "spike"


# ---------------------------------------------------------------------------
# B24 -- the template gate has no unreachable branch
# ---------------------------------------------------------------------------

def test_template_gate_accepts_design_and_spec_names():
    """The gate still accepts every name ``_classify`` can turn into a role."""
    from lib.consistency.spec_plan import _matches_template

    for name in (
        "2026-11-09-x-spec.md",
        "2026-11-09-x-design.md",
        "2026-11-09-x-plan.md",
        "x-spike.md",
    ):
        assert _matches_template(name)
    assert not _matches_template("x-plan.md")


def test_template_gate_does_not_repeat_the_subsumed_patterns():
    """B24: ``_DATED_RE`` subsumes ``-design``/``-spec``; listing them is dead."""
    import lib.consistency.spec_plan as spec_plan_mod

    source = Path(spec_plan_mod.__file__).read_text(encoding="utf-8")
    gate = source.split("def _matches_template", 1)[1].split("\ndef ", 1)[0]
    body = gate.rsplit('"""', 1)[-1]  # the docstring may name the patterns

    assert "_DESIGN_RE" not in body
    assert "_SPEC_RE" not in body
    # The surviving gate is spike-or-dated, which covers both suffixes.
    assert "_DATED_RE" in body
    assert "_SPIKE_RE" in body


# ---------------------------------------------------------------------------
# B19 -- an unreadable artifact is not an empty document
# ---------------------------------------------------------------------------

def test_unreadable_artifact_warns_instead_of_reading_it_as_empty(tmp_path, monkeypatch):
    _write(tmp_path, _GOOD_SPEC, _plan("- [x] Task 1\n"))
    spec_path = tmp_path / "docs" / "specs" / "2026-09-13-demo-design.md"
    original = Path.read_text

    def _read_text(self, *args, **kwargs):
        if self == spec_path:
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _read_text)

    findings = check_spec_plan_workflow(
        tmp_path,
        {**_ENABLED, "dod": {"spec-plan-required": True}},
        agent_meta_root=REPO_ROOT,
    )

    # Exactly one WARNING for the unreadable file -- no fabricated
    # missing-section/placeholder/approval findings for it.
    assert [finding.check for finding in findings] == ["spec_plan_unreadable"]
    finding = findings[0]
    assert finding.severity is Severity.WARNING
    assert finding.file == "docs/specs/2026-09-13-demo-design.md"
    assert "cannot be read" in finding.message
    assert finding.suggestion


def test_empty_artifact_is_still_evaluated(tmp_path):
    """Contrast case: a readable empty spec keeps its content findings (B19)."""
    _write(tmp_path, "", _plan("- [x] Task 1\n"))

    findings = check_spec_plan_workflow(
        tmp_path,
        {**_ENABLED, "dod": {"spec-plan-required": True}},
        agent_meta_root=REPO_ROOT,
    )

    assert not any(finding.check == "spec_plan_unreadable" for finding in findings)
    assert any(
        finding.check == "spec_plan_required_sections"
        and finding.file == "docs/specs/2026-09-13-demo-design.md"
        for finding in findings
    )


def test_spec_suffix_file_is_not_blamed_for_missing_spec_field(tmp_path):
    (tmp_path / "docs" / "specs").mkdir(parents=True)
    (tmp_path / "docs" / "plans").mkdir(parents=True)
    (tmp_path / "docs" / "specs" / "2026-09-13-demo-spec.md").write_text(
        _GOOD_SPEC.replace("SPEC-demo", "SPEC-demo2"), encoding="utf-8")
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    spec_fs = [f for f in findings if f.file.endswith("-spec.md")]
    assert not any("no '**Spec:**' reference" in f.message for f in spec_fs)
    assert any("spec-id 'SPEC-demo2' is not referenced by any plan" in f.message
               for f in spec_fs)


# ---------------------------------------------------------------------------
# #1337 -- approval provenance check (delegated mode only)
# ---------------------------------------------------------------------------

_DELEGATED = {
    "spec-plan-workflow": {"enabled": True, "approval": {"mode": "delegated"}},
}
_PROVENANCE = "> approved-by: user-instruction 2026-09-13"


def _provenance_findings(findings):
    return [f for f in findings if f.check == "spec_plan_approval_provenance"]


def _insert_after_status(spec: str, line: str) -> str:
    status_line = next(
        entry for entry in spec.splitlines() if "Status:" in entry
    )
    return spec.replace(status_line, status_line + "\n" + line, 1)


def test_provenance_check_ignored_in_user_only(tmp_path):
    """AC-1337-12: the default mode never emits the provenance check."""
    _write(tmp_path, _GOOD_SPEC, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)
    assert _provenance_findings(findings) == []


def test_provenance_missing_warns_once_in_delegated(tmp_path):
    """AC-1337-11: exactly one WARNING, never an ERROR."""
    _write(tmp_path, _GOOD_SPEC, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    prov = _provenance_findings(findings)
    assert len(prov) == 1
    assert prov[0].severity == Severity.WARNING
    assert "expected 1, found 0" in prov[0].message
    assert not any(f.severity == Severity.ERROR and
                   f.check == "spec_plan_approval_provenance" for f in findings)


def test_provenance_valid_dated_pair_has_no_finding(tmp_path):
    """AC-1337-13 (positive case)."""
    spec = _insert_after_status(_GOOD_SPEC, _PROVENANCE)
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert _provenance_findings(findings) == []


def test_provenance_invalid_calendar_date_warns(tmp_path):
    """AC-1337-13: shape-valid but impossible calendar day."""
    spec = _insert_after_status(
        _GOOD_SPEC, "> approved-by: user-instruction 2026-13-99",
    )
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    prov = _provenance_findings(findings)
    assert len(prov) == 1
    assert "date" in prov[0].message


def test_provenance_undated_status_warns(tmp_path):
    """AC-1337-13: provenance date cannot be bound without a status date."""
    spec = _GOOD_SPEC.replace(
        "> Status: APPROVED (2026-09-13)", "> Status: APPROVED",
    )
    spec = _insert_after_status(spec, _PROVENANCE)
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert len(_provenance_findings(findings)) == 1


def test_provenance_mismatched_date_warns(tmp_path):
    spec = _insert_after_status(
        _GOOD_SPEC, "> approved-by: user-instruction 2026-01-01",
    )
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert len(_provenance_findings(findings)) == 1


def test_provenance_separated_by_blank_line_warns(tmp_path):
    """AC-1337-20: a blank line breaks the binding to the status line."""
    spec = _insert_after_status(_GOOD_SPEC, "\n" + _PROVENANCE)
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    prov = _provenance_findings(findings)
    assert len(prov) == 1
    assert "directly below" in prov[0].message


def test_provenance_far_below_warns_once(tmp_path):
    """At most one finding per document: rule 3 passes, rule 4 warns."""
    spec = _insert_after_status(_GOOD_SPEC, "\n## Section\n\n" + _PROVENANCE)
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert len(_provenance_findings(findings)) == 1


def test_provenance_fenced_example_does_not_count(tmp_path):
    """A quoted example inside a fence is not a real provenance line."""
    spec = (_GOOD_SPEC + "\n```markdown\n"
            "> approved-by: user-instruction 2026-09-13\n```\n")
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    prov = _provenance_findings(findings)
    assert len(prov) == 1
    assert "expected 1, found 0" in prov[0].message


def test_provenance_real_line_plus_fenced_example_counts_once(tmp_path):
    spec = _insert_after_status(_GOOD_SPEC, _PROVENANCE)
    spec += ("\n```markdown\n> approved-by: user-instruction 2026-01-01\n```\n")
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert _provenance_findings(findings) == []


def test_provenance_check_covers_plans_too(tmp_path):
    plan = _plan("> Status: APPROVED (2026-09-13)\n- [x] Task 1\n")
    _write(tmp_path, _insert_after_status(_GOOD_SPEC, _PROVENANCE), plan)
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    plan_findings = [
        f for f in _provenance_findings(findings)
        if f.file.endswith("2026-09-13-demo.md")
    ]
    assert len(plan_findings) == 1


def test_provenance_line_numbers_multiline_document():
    """AC-1337-24: (?m) anchors per line, not just line 1."""
    text = ("# Demo\n\nSome prose\n> Status: APPROVED (2026-12-09)\n"
            + _PROVENANCE + "\n```\n> approved-by: quoted\n```\n")
    assert provenance_line_numbers(text) == [4]


def test_provenance_not_in_first_line_is_found(tmp_path):
    """AC-1337-24: no false 'expected 1, found 0' for a multi-line document."""
    spec = _insert_after_status(_GOOD_SPEC, _PROVENANCE)
    assert spec.splitlines()[0].startswith("#")
    _write(tmp_path, spec, _plan("- [x] Task 1\n"))
    findings = check_spec_plan_workflow(
        tmp_path, _DELEGATED, agent_meta_root=REPO_ROOT,
    )
    assert _provenance_findings(findings) == []
