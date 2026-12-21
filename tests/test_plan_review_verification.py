"""#1004 Tasks 5-6 (IC-3, IC-4, IC-5, IC-8): findings and verification.

Pins the second half of the plan contract:

- the ledger writer (``--update-plan-ledger``) leaves everything except the
  checkbox markers byte-identical, so a ``Review-Findings:`` block survives the
  rewrite (IC-4),
- ``spec_plan_review_findings`` reports an ``RVW-…`` id that is referenced but
  never declared as a finding, and turns a phase closure with a ``deferred``
  finding into an ERROR (IC-4, AC-8/AC-9),
- ``spec_plan_task_contract`` reports a missing ``Phase:``/``PR:``, a task that
  is missing from the phase table, a missing ``**Verification:**`` or one
  without a ``→`` expectation, a missing mermaid matrix and ``Files:`` after
  ``Interfaces:`` (IC-3, IC-5, AC-6/AC-7/AC-10),
- a legacy plan without any IC-1 field stays silent (R3),
- the approved #1004 plan itself stays clean (the check must not flag its own
  contract).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.report import Severity
from lib.consistency.spec_plan import check_spec_plan_workflow
from lib.plan_ledger import update_plan_ledger

_ENABLED = {"spec-plan-workflow": {"enabled": True}, "max-parallel-agents": 4}

_GOOD_SPEC = (
    "# Demo — Spec\n> Status: APPROVED (2026-12-20)\n"
    "## Problem\nDemo-Problem\n"
    "## Ziel\nDemo-Ziel\n"
    "## Nicht-Ziele\nDemo-Nicht-Ziel\n"
    "## Interface Contracts\n"
    "## Datenfluss\n"
    "## Acceptance Criteria\n1. AC-1\n"
    "## Offene Fragen + Risiken\n"
    "## Trace-Anker: spec-id: SPEC-demo\n"
)

_MERMAID_SECTION = (
    "## Parallelisierungs-Matrix\n"
    "```mermaid\n"
    "flowchart TD\n"
    "  T1 --> T2\n"
    "```\n"
)

_PHASE_SECTION = (
    "## Phasen- und PR-Grenzen\n"
    "| Phase | PR | Tasks | Gate |\n"
    "|---|---|---|---|\n"
    "| P1 — Demo | PR-1 | T1, T2 | all gates green |\n"
)

_PLAN_HEADER = (
    "# Demo Implementation Plan\n> Status: geplant\n"
    "**Goal:** demo\n**Architecture:** demo\n**Tech Stack:** demo\n"
    "**Spec:** docs/specs/2026-12-20-demo-design.md\n"
    "## Global Constraints\n- stdlib only\n"
    "## File Structure\n- Create: docs/specs/x.md\n"
    "## Trace-Anker: spec-id: SPEC-demo\n"
    "---\npipeline_stages:\n  implement: 1\n---\n"
)

_VERIFICATION = "python3 -m pytest tests/test_x.py -q → 1 passed"


def _task_block(
    task_id: str,
    *,
    files: tuple[str, ...] = ("a.py",),
    phase: str | None = "P1",
    pr: str | None = "PR-1",
    review: str = "—",
    verification: str | None = _VERIFICATION,
    checked: bool = False,
    files_after_interfaces: bool = False,
) -> str:
    """One contract-conforming ``### Task`` block (IC-1 field order).

    ``phase``/``pr``/``verification`` set to ``None`` omit the field entirely;
    ``files_after_interfaces`` puts the ``**Files:**`` block behind
    ``**Interfaces:**`` (the IC-1 error path).
    """
    phase_line = ""
    if phase is not None:
        phase_line = f"**Phase:** {phase}"
        if pr is not None:
            phase_line += f" · **PR:** {pr}"
        phase_line += "\n"
    elif pr is not None:
        phase_line = f"**PR:** {pr}\n"
    files_block = "**Files:**\n" + "".join(
        f"- Modify: {path}\n" for path in files
    )
    interfaces = "**Interfaces:** IC-1, IC-5\n"
    verification_line = (
        f"**Verification:** {verification}\n" if verification is not None else ""
    )
    steps = f"- [{'x' if checked else ' '}] Step 1: do it\n"
    head = f"### Task {task_id}: task {task_id}\n**Agent:** developer\n"
    if files_after_interfaces:
        body = interfaces + files_block
    else:
        body = files_block + interfaces
    tail = (
        "**Depends on:** —\n"
        f"**Review-Findings:** {review}\n"
        f"{verification_line}{phase_line}{steps}"
    )
    return head + body + tail


def _plan_doc(*blocks: str, header: str = _PLAN_HEADER) -> str:
    return header + _MERMAID_SECTION + _PHASE_SECTION + "\n".join(blocks)


def _write_plan(tmp_path: Path, plan: str) -> Path:
    (tmp_path / "docs" / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "plans").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "specs" / "2026-12-20-demo-design.md").write_text(
        _GOOD_SPEC, encoding="utf-8",
    )
    plan_path = tmp_path / "docs" / "plans" / "2026-12-20-demo.md"
    plan_path.write_text(plan, encoding="utf-8")
    return plan_path


def _run(tmp_path: Path, plan: str, config: dict | None = None):
    _write_plan(tmp_path, plan)
    effective = _ENABLED if config is None else config
    return check_spec_plan_workflow(
        tmp_path, effective, agent_meta_root=REPO_ROOT,
    )


def _contract_findings(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_task_contract"]


def _review_findings(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_review_findings"]


def test_update_plan_ledger_preserves_review_findings(tmp_path):
    """IC-4: the checkbox rewrite changes nothing but the checkbox markers."""
    review = (
        "RVW-2026-12-20-001-1 fixed → task-2; "
        "RVW-2026-12-20-001-2 accepted → task-2 (cannot be tested before p1)"
    )
    plan = _plan_doc(
        _task_block("1", review=review),
        _task_block("2", review="—"),
    )
    plan_path = _write_plan(tmp_path, plan)

    result = update_plan_ledger(plan_path, {"task-1": True, "task-2": True})
    assert result.ok, result.reason
    assert result.checkboxes_toggled == 2

    written = plan_path.read_text(encoding="utf-8")
    # Byte-identical apart from the two markers — the findings block survives.
    assert written == plan.replace("- [ ]", "- [x]")
    assert f"**Review-Findings:** {review}" in written


def test_unknown_rvw_id_warns(tmp_path):
    """IC-4: an RVW id that is no declared finding is a WARNING."""
    plan = _plan_doc(
        _task_block(
            "1", review="RVW-2026-12-20-042-1 → task-2 (copy of an old review)",
        ),
        _task_block(
            "2", review="RVW-2026-12-20-041-1 fixed → task-1",
        ),
    )
    findings = _review_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "RVW-2026-12-20-042-1" in findings[0].message
    # The declared finding (with disposition) is not reported.
    assert "RVW-2026-12-20-041-1" not in findings[0].message


def test_deferred_finding_blocks_phase_close(tmp_path):
    """AC-9: a closed phase carrying a ``deferred`` finding is an ERROR."""
    deferred = (
        "RVW-2026-12-20-003-1 deferred → task-3 (round cap reached, "
        "owner informed)"
    )
    closed = _plan_doc(
        _task_block("1", review=deferred, checked=True),
        _task_block("2", checked=True),
    )
    findings = _review_findings(_run(tmp_path, closed))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.ERROR
    assert "P1" in findings[0].message
    assert "RVW-2026-12-20-003-1" in findings[0].message

    # An open phase (unchecked steps) is not a phase closure: WARNING-free.
    open_phase = _plan_doc(
        _task_block("1", review=deferred),
        _task_block("2"),
    )
    findings = _review_findings(_run(tmp_path, open_phase))
    assert [f for f in findings if f.severity == Severity.ERROR] == []

    # A resolved finding does not block the closure either.
    fixed = closed.replace("deferred →", "fixed →")
    findings = _review_findings(_run(tmp_path, fixed))
    assert [f for f in findings if f.severity == Severity.ERROR] == []


def test_missing_verification_warns(tmp_path):
    """IC-5/AC-10: a task without ``**Verification:**`` is a WARNING."""
    plan = _plan_doc(
        _task_block("1", verification=None),
        _task_block("2"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-1" in findings[0].message
    assert "Verification" in findings[0].message


def test_verification_without_expectation_warns(tmp_path):
    """IC-5/AC-10: a command without a ``→ <expectation>`` is incomplete."""
    plan = _plan_doc(
        _task_block("1", verification="python3 -m pytest tests/test_x.py -q"),
        _task_block("2"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-1" in findings[0].message
    assert "→" in findings[0].message


def test_task_without_phase_warns(tmp_path):
    """IC-3/AC-7: a task without ``Phase:`` is a WARNING."""
    plan = _plan_doc(
        _task_block("1", phase=None, pr="PR-1"),
        _task_block("2"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-1" in findings[0].message
    assert "Phase" in findings[0].message


def test_task_without_pr_warns(tmp_path):
    """IC-3/AC-7: a phase without its ``PR:`` is a WARNING."""
    plan = _plan_doc(
        _task_block("1", pr=None),
        _task_block("2"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-1" in findings[0].message
    assert "PR" in findings[0].message


def test_task_missing_from_phase_table_warns(tmp_path):
    """IC-3/AC-7: every task with a ``Phase:`` must be in the phase table."""
    hidden = _task_block("3")
    plan = _plan_doc(
        _task_block("1"),
        _task_block("2"),
        hidden,
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-3" in findings[0].message
    assert "phase table" in findings[0].message


def test_missing_mermaid_matrix_warns(tmp_path):
    """AC-6: the matrix section without a ``mermaid`` block is a WARNING."""
    ascii_only = _PLAN_HEADER + (
        "## Parallelisierungs-Matrix\n"
        "Welle 1: T1, T2\nWelle 2: T3\n"
    ) + _PHASE_SECTION + _task_block("1") + _task_block("2")
    findings = _contract_findings(_run(tmp_path, ascii_only))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "mermaid" in findings[0].message.lower()

    # A plan without the section at all is reported as well.
    without_section = _PLAN_HEADER + _PHASE_SECTION + (
        _task_block("1") + _task_block("2")
    )
    findings = _contract_findings(_run(tmp_path, without_section))
    assert len(findings) == 1, findings
    assert "Parallelisierungs-Matrix" in findings[0].message


def test_files_after_interfaces_warns(tmp_path):
    """IC-1: ``Files:`` behind ``Interfaces:`` is a WARNING (ownership drift)."""
    plan = _plan_doc(
        _task_block("1", files_after_interfaces=True),
        _task_block("2"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "task-1" in findings[0].message
    assert "Files" in findings[0].message


def test_legacy_plan_without_new_fields_stays_silent(tmp_path):
    """R3: a plan without any IC-1 field is never audited by the new checks."""
    legacy = _PLAN_HEADER + (
        "### Task 1: legacy\n"
        "**Agent:** developer\n"
        "**Files:**\n"
        "- Modify: a.py\n"
        "**Depends on:** —\n"
        "- [ ] Step 1: do it\n"
    )
    findings = _run(tmp_path, legacy)
    assert _contract_findings(findings) == []
    assert _review_findings(findings) == []


def test_trailing_deferred_finding_does_not_close_phase(tmp_path):
    """F1: the last task block ends at the next ``##`` heading.

    A trailing section that mentions a ``deferred`` finding is no task field:
    without the bound the last block ran to EOF and the false disposition
    closed the phase as an ERROR.
    """
    plan = _plan_doc(
        _task_block("1", checked=True),
        _task_block("2", review="—", checked=True),
    ) + (
        "## Deviations\n"
        "RVW-2026-12-20-900-1 deferred → task-2 (round cap)\n"
    )
    assert _review_findings(_run(tmp_path, plan)) == []


def test_verification_in_trailing_section_is_no_task_field(tmp_path):
    """F1: a ``Verification:`` line in a trailing section is no task field.

    Without the bound the last block swallowed the section, so the missing
    IC-5 ``Verification:`` of the last task went unnoticed.
    """
    plan = _plan_doc(
        _task_block("1", checked=True),
        _task_block("2", verification=None, checked=True),
    ) + (
        "## Notes\n"
        "**Verification:** pytest -q → 1 passed\n"
    )
    contract = _contract_findings(_run(tmp_path, plan))
    assert len(contract) == 1, contract
    assert "task-2" in contract[0].message
    assert "Verification" in contract[0].message


def test_trailing_phase_prose_does_not_unlock_legacy_plan(tmp_path):
    """F1: a ``Phase:`` line in a trailing section is no structural opt-in."""
    legacy = _PLAN_HEADER + (
        "### Task 1: legacy\n"
        "**Agent:** developer\n"
        "**Files:**\n"
        "- Modify: a.py\n"
        "**Depends on:** —\n"
        "- [ ] Step 1: do it\n"
        "## Notes\n"
        "**Phase:** P1 (prose, not a task field)\n"
    )
    findings = _run(tmp_path, legacy)
    assert _contract_findings(findings) == []
    assert _review_findings(findings) == []


def test_rvw_outside_review_findings_field_is_ignored(tmp_path):
    """F1/F3: an RVW id in a trailing section is no field reference."""
    plan = _plan_doc(
        _task_block("1"),
        _task_block("2"),
    ) + "## Trace-Anker\nRVW-2026-12-20-777-1 → task-1\n"
    assert _review_findings(_run(tmp_path, plan)) == []


def test_phase_key_normalizes_dash_and_whitespace():
    """F2: the phase key cuts at the first dash/whitespace run."""
    from lib.consistency.spec_plan import _phase_key

    assert _phase_key("P1") == "p1"
    assert _phase_key("P1 — Demo") == "p1"
    assert _phase_key("P1 - Demo") == "p1"
    assert _phase_key("P2 Backend") == "p2"
    assert _phase_key("—") == ""
    assert _phase_key("") == ""


def test_decorated_phase_is_one_phase_for_the_gate(tmp_path):
    """F2: ``P1`` and ``P1 — Demo`` are one phase — no premature closure.

    Splitting the phase by its raw string made the decorated sub-group look
    closed although the second task of the same phase is still open (false
    ERROR). Both spellings must group under one key, and the ERROR fires only
    once every task of the phase is checked.
    """
    deferred = "RVW-2026-12-20-004-1 deferred → task-2 (round cap)"
    open_phase = _plan_doc(
        _task_block("1", phase="P1 — Demo", review=deferred, checked=True),
        _task_block("2", phase="P1", checked=False),
    )
    assert _review_findings(_run(tmp_path, open_phase)) == []

    closed_phase = _plan_doc(
        _task_block("1", phase="P1 — Demo", review=deferred, checked=True),
        _task_block("2", phase="P1", checked=True),
    )
    findings = _review_findings(_run(tmp_path, closed_phase))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.ERROR
    assert "P1" in findings[0].message
    assert "RVW-2026-12-20-004-1" in findings[0].message


def test_fenced_example_does_not_declare_finding(tmp_path):
    """F3: a fenced example never declares an RVW id."""
    reference = "RVW-2026-12-20-042-1 → task-2 (copied)"
    example = (
        "Beispiel:\n"
        "```markdown\n"
        "**Review-Findings:** RVW-2026-12-20-042-1 fixed → task-2\n"
        "```\n"
    )
    plan = _plan_doc(
        _task_block("1", review=reference) + example,
        _task_block("2"),
    )
    findings = _review_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert findings[0].severity == Severity.WARNING
    assert "RVW-2026-12-20-042-1" in findings[0].message


def test_prose_fixed_does_not_declare_finding(tmp_path):
    """F3: a prose ``fixed`` in the same block is no disposition."""
    reference = "RVW-2026-12-20-043-1 → task-2 (copy)"
    plan = _plan_doc(
        _task_block("1", review=reference)
        + "\nDieser Punkt ist fixed, siehe task 2.\n",
        _task_block("2"),
    )
    findings = _review_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert "RVW-2026-12-20-043-1" in findings[0].message


def test_matrix_and_phase_table_without_phase_field_are_audited(tmp_path):
    """F4: the sections are the opt-in, even when every task forgot ``Phase:``."""
    plan = _plan_doc(
        _task_block("1", phase=None, pr="PR-1"),
        _task_block("2", phase=None, pr="PR-1"),
    )
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 2, findings
    assert {finding.severity for finding in findings} == {Severity.WARNING}
    assert all("Phase" in finding.message for finding in findings)
    assert {finding.message.split(":")[0] for finding in findings} == {
        "task 'task-1'", "task 'task-2'",
    }


def test_review_findings_checked_without_phase_field(tmp_path):
    """F4: the RVW check does not depend on a task ``Phase:`` field."""
    plan = _plan_doc(
        _task_block("1", phase=None, review="RVW-2026-12-20-044-1 → task-2"),
        _task_block("2", phase=None),
    )
    findings = _review_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert "RVW-2026-12-20-044-1" in findings[0].message
    assert findings[0].severity == Severity.WARNING


def test_matrix_section_heading_suffix_is_tolerated(tmp_path):
    """F6: ``## Parallelisierungs-Matrix (Wellen)`` is the same section."""
    plan = _PLAN_HEADER + (
        "## Parallelisierungs-Matrix (Wellen)\n"
        "```mermaid\nflowchart TD\n  T1 --> T2\n```\n"
    ) + _PHASE_SECTION + _task_block("1") + _task_block("2")
    assert _contract_findings(_run(tmp_path, plan)) == []


def test_phase_table_accepts_flexible_columns(tmp_path):
    """F7: any column order/name carries the task list, the overview does not."""
    plan = _PLAN_HEADER + _MERMAID_SECTION + (
        "## Phasen- und PR-Grenzen\n"
        "| Gate | Task-IDs | Phase | Owner |\n"
        "|---|---|---|---|\n"
        "| green | T1, T2 | P1 — Demo | dev |\n"
    ) + _task_block("1") + _task_block("2")
    assert _contract_findings(_run(tmp_path, plan)) == []


def test_task_overview_table_is_no_phase_table(tmp_path):
    """F7: the task overview (singular ``Task``) is not the phase table."""
    plan = _PLAN_HEADER + _MERMAID_SECTION + (
        "## Task-Übersicht\n"
        "| # | Task | Agent | Phase |\n"
        "|---|---|---|---|\n"
        "| 1 | Task eins | developer | P1 |\n"
    ) + _task_block("1") + _task_block("2")
    findings = _contract_findings(_run(tmp_path, plan))
    assert len(findings) == 1, findings
    assert "phase table" in findings[0].message


def test_approved_plan_has_no_contract_or_findings_warnings():
    """Regression: the approved #1004 plan satisfies its own contract.

    Without this guard a check could flag the plan that defines it — the plan
    declares all ten fields, the phase table and the mermaid matrix, so no
    ``spec_plan_task_contract``/``spec_plan_review_findings`` finding may fire.
    """
    from lib.consistency.spec_plan import (
        _check_plan_review_findings,
        _check_plan_task_contract,
    )

    plan_path = (
        REPO_ROOT / "docs" / "plans"
        / "2026-12-20-planner-parallel-plan-contract-plan.md"
    )
    text = plan_path.read_text(encoding="utf-8")
    findings: list = []
    _check_plan_task_contract(REPO_ROOT, [plan_path], {plan_path: text}, findings)
    _check_plan_review_findings(REPO_ROOT, [plan_path], {plan_path: text}, findings)
    assert findings == [], [f.message for f in findings]
