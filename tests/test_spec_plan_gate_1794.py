"""Issue #1794: spec/plan pipeline guard in the prompt contracts.

Bounded prompt/rule/contract fix for the spec/plan pipeline:

* the orchestrator is a router, never a repo-file writer; materialization is
  delegated to the author role, write denials are re-dispatched to a
  write-capable role, and a second denial blocks to ``main_chat``;
* the 6-step chain ``classify -> spec-draft -> concept-reviewer report ->
  user approval -> plan (only against Status: APPROVED) -> execute`` is
  explicit, with review mandatory for M/L/XL;
* the concept-specifier writes the draft before the review and never sets
  ``Status: APPROVED`` before explicit user approval;
* the planner plans only against an approved spec and materializes the plan;
* the concept-reviewer must write a report before the approval stage, and its
  verdict is not the document status;
* the master rule carries the same chain and materialization/blocker rules.
"""
from __future__ import annotations

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _text(rel: str) -> str:
    return (_REPO_ROOT / rel).read_text(encoding="utf-8")


def _frontmatter_version(rel: str) -> str:
    for line in _text(rel).splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip().strip('"')
    raise AssertionError(f"no version in {rel}")


def test_orchestrator_six_step_chain_includes_review():
    text = _text("agents/1-generic/orchestrator.md")
    chain = (
        "classify → spec-draft (concept-specifier; XL concept-architect) → "
        "concept-reviewer report → user approval → plan (planner, nur gegen "
        "Status: APPROVED) → execute"
    )
    assert chain in text
    assert "Phasen `classify → spec → approve → plan → execute`" not in text
    assert "**spec-draft:**" in text
    assert "`concept-reviewer`" in text
    assert "Ohne Review-Report keine Approve-Stage" in text


def test_orchestrator_review_is_mandatory_for_m_l_xl():
    text = _text("agents/1-generic/orchestrator.md")
    for row in (
        "Stages specify → review → approve → plan",
        "Stages specify → review (Loop) → approve → plan",
        "Systemdesign + specify, dann review → approve → plan",
    ):
        assert row in text, row


def test_orchestrator_forbids_repo_writes_and_delegates_materialization():
    text = _text("agents/1-generic/orchestrator.md")
    assert "schreibt/ändert NIE Repo-Dateien" in text
    for marker in (
        "ARTIFACT_SPECS_DIR",
        "ARTIFACT_PLANS_DIR",
        "ARTIFACT_REVIEWS_DIR",
        "Code",
        "Checkpoint-/Status-",
    ):
        assert marker in text, marker
    assert "Write`/`Edit` sind nur für eigene Checkpoint-/Status-" in text
    # Tools line has the explicit precision.
    tools = text[text.index("<tools>"): text.index("</tools>")]
    assert "ONLY own checkpoint/status control files" in tools
    assert "NEVER repo files (specs, plans, reviews, code)" in tools


def test_orchestrator_write_denial_recovery_and_blocker():
    text = _text("agents/1-generic/orchestrator.md")
    assert "write-fähige Rolle" in text
    assert "`developer`/`junior-developer`" in text
    assert "exaktem" in text and "Pfad und Inhalt" in text
    assert "zweite Verweigerung" in text
    assert "HANDOFF_STATE: final" in text
    assert "PLAN_STATUS: blocked" in text
    assert "Blocker-" in text and "main_chat" in text
    assert "kein Workaround, kein `done`" in text


def test_orchestrator_completion_contract_fields_and_d9():
    text = _text("agents/1-generic/orchestrator.md")
    for field in ("ARTIFACT_PATHS:", "REVIEW_STATUS:", "APPROVAL_STATUS:"):
        assert text.count(field) >= 2, field
    contract = text[text.index("**Completion (Abschluss"):]
    assert "D9 write proof" in contract
    assert "Status: APPROVED" in contract
    assert "ARTIFACT_PATHS" in contract


def test_concept_specifier_writes_draft_before_review():
    text = _text("agents/1-generic/concept-specifier.md")
    assert "Write the draft BEFORE the review" in text
    assert "`Status: Entwurf` (DRAFT)" in text
    assert "ARTIFACT_SPECS_DIR" in text
    assert "approval stage (user approval)" in text
    assert "`Status: APPROVED` is set only after explicit user approval" in text
    assert "write the revision back" in text
    assert "nur auf explizite Nutzeranweisung" in text
    assert "Provenienz-Zeile" in text


def test_planner_requires_approved_spec_and_materializes_plan():
    text = _text("agents/1-generic/planner.md")
    assert "plan only against a spec document marked `Status: APPROVED`" in text
    assert "review verdict `APPROVED` without the document marker is not enough" in text
    assert "Materialize the plan draft yourself" in text
    assert "STATUS: failed" in text and "exact path and full plan content" in text
    assert "`developer`/`junior-developer`" in text
    assert "PLAN_STATUS: blocked" in text


def test_concept_reviewer_report_before_approval_and_verdict_not_status():
    text = _text("agents/1-generic/concept-reviewer.md")
    assert "ARTIFACT_REVIEWS_DIR" in text
    assert "REPORT_FILE" in text
    assert "before the approval stage may start" in text
    assert "Review verdict != document status" in text
    assert "never sets `Status: APPROVED`" in text
    assert "The approve stage starts only when the written review report" in text


def test_spec_plan_workflow_rule_chain_and_materialization():
    text = _text("rules/1-generic/spec-plan-workflow.md")
    assert "classify → spec → review → approve → plan → execute" in text
    assert "| **M**" in text and "specify → review → approve → plan" in text
    assert "| **L**" in text and "specify → review (Loop) → approve → plan" in text
    assert "| **XL**" in text and "specify (vorgelagertes Systemdesign) → review → approve → plan" in text
    assert "## Materialisierung" in text
    assert "`developer`/`junior-developer`" in text
    assert "Kein Abschluss (`done`) ohne existierende" in text
    assert "`Status: Entwurf` (DRAFT)" in text
    assert "Review-Report" in text


def test_reference_documents_write_denial_and_spec_plan_proof():
    text = _text("agents/1-generic/_wf-orchestrator-reference.md")
    assert "Write/Edit verweigert" in text
    assert "`developer`/`junior-developer`" in text
    assert "`PLAN_STATUS: blocked`" in text
    assert "Spec/Plan/Review proof" in text
    assert "existing path" in text
    assert "written review report" in text
    assert "`Status: APPROVED` marker" in text


def test_versions_bumped():
    assert _frontmatter_version("agents/1-generic/orchestrator.md") == "8.26.0"
    assert _frontmatter_version("agents/1-generic/concept-specifier.md") == "1.7.0"
    assert _frontmatter_version("agents/1-generic/planner.md") == "1.11.0"
    assert _frontmatter_version("agents/1-generic/concept-reviewer.md") == "1.11.0"
