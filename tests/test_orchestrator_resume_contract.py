"""#1004 part E (IC-6, AC-11): orchestrator handback + resume contract.

The handback state machine itself (#1176) is pinned by
``tests/test_orchestrator_handback_contract.py``. This file pins the **resume**
branch added by #1004: the entry point after a ``waiting`` wave, the
no-reorder rule, the ``final-with-open-ledger`` violation and the read-only
guarantee.

The contract only ships inside an active spec/plan workflow, so the render
assertions run with ``SPEC_PLAN_WORKFLOW_ENABLED`` enabled and the last check
proves the block is stripped again when the workflow is off.

No LLM, no network, no provider seam: plain template assertions.

Run: python3 -m pytest tests/test_orchestrator_resume_contract.py -q
"""
from __future__ import annotations

from pathlib import Path

from scripts.lib.variables import strip_inactive_conditional_blocks

REPO_ROOT = Path(__file__).resolve().parents[1]
ORCHESTRATOR = REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
REFERENCE = REPO_ROOT / "agents" / "1-generic" / "_wf-orchestrator-reference.md"
LEDGER_RULE = REPO_ROOT / "rules" / "1-generic" / "plan-ledger.md"

#: Stable anchor of the resume subsection in §7 (BARRIER protocol).
RESUME_HEADING = "### 7a. Resume nach einer Welle"
#: §8 follows the resume subsection; the section slice ends there.
NEXT_SECTION = "## 8. Reflection loop"
#: The contract is gated by the spec/plan workflow.
WORKFLOW_FLAG = "SPEC_PLAN_WORKFLOW_ENABLED"


def _render(workflow_enabled: bool = True) -> str:
    text = ORCHESTRATOR.read_text(encoding="utf-8")
    return strip_inactive_conditional_blocks(
        text, {WORKFLOW_FLAG: "true" if workflow_enabled else "false"}
    )


def _resume_section(workflow_enabled: bool = True) -> str:
    rendered = _render(workflow_enabled)
    assert RESUME_HEADING in rendered, f"resume subsection {RESUME_HEADING!r} missing"
    start = rendered.index(RESUME_HEADING)
    end = rendered.index(NEXT_SECTION, start)
    return rendered[start:end]


def _between(text: str, start: str, end: str) -> str:
    assert start in text, start
    assert end in text, end
    return text[text.index(start):text.index(end)]


# ---------------------------------------------------------------------------
# IC-6(2): resume entry point is the existing read-only --rehydrate path
# ---------------------------------------------------------------------------

def test_resume_references_rehydrate():
    section = _resume_section()
    assert "python3 scripts/sync.py --rehydrate" in section
    assert "read-only" in section
    # The semantics owner names the same entry point (O5: no second full text).
    assert "--rehydrate" in LEDGER_RULE.read_text(encoding="utf-8")
    # Workflow off -> no resume block at all (no reference to a gated rule).
    assert RESUME_HEADING not in _render(workflow_enabled=False)


# ---------------------------------------------------------------------------
# IC-6(3): resume happens exactly at next_task_ref
# ---------------------------------------------------------------------------

def test_resume_references_next_task_ref():
    section = _resume_section()
    assert "next_task_ref" in section
    assert "next_task_ref" in LEDGER_RULE.read_text(encoding="utf-8")
    assert "next_task_ref" in REFERENCE.read_text(encoding="utf-8")


def test_resume_forbids_reordering():
    section = _resume_section()
    assert "nie umsortieren" in section
    assert "nie überspringen" in section
    rule = LEDGER_RULE.read_text(encoding="utf-8")
    assert "umsortier" in rule
    assert "überspring" in rule
    assert "fail-closed" in rule


# ---------------------------------------------------------------------------
# IC-6(1): waiting is not terminal and names the open plan task
# ---------------------------------------------------------------------------

def test_waiting_is_not_terminal():
    section = _resume_section()
    assert "`waiting` ist nicht terminal" in section
    assert "plan_ref" in section and "task_id" in section
    # Output contract: the waiting form carries the resume pointer as a field.
    rendered = _render()
    waiting_form = _between(
        rendered, "Waiting form (turn ends", "Final form (only with"
    )
    assert "PLAN_RESUME:" in waiting_form


# ---------------------------------------------------------------------------
# IC-6(4): final with an open ledger stays the documented violation
# ---------------------------------------------------------------------------

def test_final_with_open_ledger_is_violation():
    section = _resume_section()
    assert "final-with-open-ledger" in section
    assert "nicht als Erfolg" in section
    assert "ERROR" in section


# ---------------------------------------------------------------------------
# IC-6(5): resume writes nothing but through the dedicated writers
# ---------------------------------------------------------------------------

def test_resume_writes_nothing():
    section = _resume_section()
    assert "schreibt nichts" in section
    assert "--checkpoint" in section
    assert "--update-plan-ledger" in section
    assert "main_chat" in section
