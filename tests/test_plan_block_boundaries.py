"""#1004 Phase 2 re-review (R1-R6): parser boundaries.

The re-review found five blocking and one advisory defect. Each test below pins
one of them, at the seam where the defect lived:

- **R1** — the ledger writer and ``parse_task_ledgers`` ran the last task block
  to EOF, so ``--update-plan-ledger`` toggled the checkboxes of a trailing
  ``## Self-Review`` and the document-level postcondition whitelisted the change
  as "inside a targeted task".
- **R2** — ``Review-Findings:`` was read as a single line, so a list form was
  invisible and the deferred gate was bypassed.
- **R3** — the structural opt-in scanned raw text, so a fenced example table or
  example heading opted a legacy plan in.
- **R4** — a fenced ``##`` inside a task truncated the block (false missing
  ``Verification``).
- **R5** — the phase key collapsed ``Phase 1`` and ``Phase 2`` into one phase.
- **R6** — the two completeness readers (``parse_plan_ledger`` and
  ``parse_task_ledgers``) disagreed about a plan with a trailing checklist.

The suite is boundary-first: every numeric assertion is backed by a unit
assertion on the shared splitter, so a future rewrite cannot re-introduce the
defect behind a green integration test.

The final block (§F1–F6) pins the #1664 review findings: the phase table needs
its ``PR``/``Gate`` boundary column, the matrix section and the checkbox markers
are read through the fence scan, letter/Roman phases group correctly, and a
duplicate task header or an unclosed fence is never silent.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.report import Severity
from lib.consistency.spec_plan import (
    _check_plan_review_findings,
    _check_plan_task_contract,
    _mermaid_matrix_findings,
    _PARALLEL_SECTION_RE,
    _phase_key,
    _phase_table_task_ids,
    check_spec_plan_workflow,
    parse_plan_ledger,
    parse_plan_task_contracts,
    parse_task_ledgers,
)
from lib.plan_blocks import (
    checkbox_states,
    iter_task_blocks,
    section_lines,
    unclosed_fence_line,
    without_fenced_blocks,
)
from lib.plan_ledger import update_plan_ledger

_ENABLED = {"spec-plan-workflow": {"enabled": True}, "max-parallel-agents": 4}

_VERIFICATION = "python3 -m pytest tests/test_x.py -q → 1 passed"

_SELF_REVIEW = (
    "\n## Self-Review\n"
    "- [ ] every gate green\n"
    "- [ ] spec reread\n"
)


def _task(
    task_id: str,
    *,
    steps: tuple[bool, ...] = (False,),
    phase: str = "P1",
    review: str | None = "—",
    review_lines: tuple[str, ...] = (),
    verification: str | None = _VERIFICATION,
    extra: str = "",
) -> str:
    """One minimal task block.

    ``review=None``/``verification=None`` omit the field; ``review_lines``
    writes the list form (bare ``**Review-Findings:**`` followed by one line
    per finding) instead of the one-line form.
    """
    lines = [
        f"### Task {task_id}: task {task_id}",
        "**Agent:** developer",
        "**Files:**",
        f"- Modify: file{task_id}.py",
        "**Depends on:** —",
    ]
    if review_lines:
        lines.append("**Review-Findings:**")
        lines.extend(review_lines)
    elif review is not None:
        lines.append(f"**Review-Findings:** {review}")
    if verification is not None:
        lines.append(f"**Verification:** {verification}")
    lines.append(f"**Phase:** {phase} · **PR:** PR-1")
    lines.extend(f"- [{'x' if done else ' '}] Step {index + 1}" for index, done in enumerate(steps))
    if extra:
        lines.append(extra)
    return "\n".join(lines) + "\n"


def _write_plan(tmp_path: Path, plan: str) -> Path:
    (tmp_path / "docs" / "plans").mkdir(parents=True, exist_ok=True)
    path = tmp_path / "docs" / "plans" / "2026-12-21-demo.md"
    path.write_text(plan, encoding="utf-8")
    return path


def _run(tmp_path: Path, plan: str):
    _write_plan(tmp_path, plan)
    return check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)


def _contract(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_task_contract"]


def _review(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_review_findings"]


def _matrix(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_parallel_matrix"]


# ---------------------------------------------------------------------------
# R1 -- a block ends at the next `##` section, not at EOF
# ---------------------------------------------------------------------------

def test_splitter_ends_block_at_next_section_heading():
    """R1 (unit): the last block stops at ``## Self-Review``, not at EOF."""
    plan = _task("1") + _SELF_REVIEW
    blocks = iter_task_blocks(plan)
    assert [block.task_id for block in blocks] == ["task-1"]
    assert blocks[0].end == plan.index("## Self-Review")


def test_trailing_section_checkboxes_are_no_task_steps():
    """R1 (reader): a ``## Self-Review`` checklist is outside every task."""
    plan = _task("1", steps=(True,)) + _SELF_REVIEW
    ledgers = parse_task_ledgers(Path("unused.md"), plan)
    assert ledgers["task-1"]["total"] == 1
    assert ledgers["task-1"]["complete"] is True


def test_update_plan_ledger_leaves_trailing_checklist_untouched(tmp_path):
    """R1 (writer): toggling tasks never touches a trailing checklist."""
    plan = _task("1") + _task("2") + _SELF_REVIEW
    path = _write_plan(tmp_path, plan)

    result = update_plan_ledger(path, {"task-1": True, "task-2": True})

    assert result.ok, result.reason
    assert result.checkboxes_toggled == 2
    written = path.read_text(encoding="utf-8")
    assert written.endswith("- [ ] every gate green\n- [ ] spec reread\n")
    assert written == plan.replace("- [ ] Step 1", "- [x] Step 1")


def test_postcondition_does_not_whitelist_trailing_checkboxes():
    """R1 (postcondition): a trailing toggle is a content change, not allowed."""
    from lib import plan_ledger

    original = _task("1") + _SELF_REVIEW
    toggled = original.replace("- [ ] every gate green", "- [x] every gate green")
    assert plan_ledger._rewrite_changes_content(original, toggled, {"task-1"}) is True


# ---------------------------------------------------------------------------
# R6 -- both completeness readers use the same bound
# ---------------------------------------------------------------------------

def test_document_and_task_ledger_agree_on_trailing_checklist():
    """R6: a finished plan is complete although ``## Self-Review`` is open."""
    plan = _task("1", steps=(True, True)) + _task("2", steps=(True,)) + _SELF_REVIEW

    document = parse_plan_ledger(Path("unused.md"), plan)
    per_task = parse_task_ledgers(Path("unused.md"), plan)

    assert document["checkboxes"] == sum(i["total"] for i in per_task.values()) == 3
    assert document["checked"] == 3
    assert document["complete"] is True
    assert all(info["complete"] for info in per_task.values())


def test_legacy_plan_without_tasks_keeps_document_scope():
    """R6: a plan without task headers still counts its document checkboxes."""
    document = parse_plan_ledger(
        Path("unused.md"), "# Legacy\n> Status: complete\n- [x] a\n- [x] b\n",
    )
    assert document["checkboxes"] == 2
    assert document["complete"] is True


# ---------------------------------------------------------------------------
# R2 -- Review-Findings is a region, not a line
# ---------------------------------------------------------------------------

def test_review_findings_list_form_blocks_phase_close(tmp_path):
    """R2: a deferred finding on a continuation line still blocks the phase."""
    plan = (
        _task(
            "1", steps=(True,),
            review_lines=(
                "- RVW-2026-12-21-007-1 deferred → task-2 (round cap reached)",
                "- RVW-2026-12-21-007-2 fixed → task-1",
            ),
        )
        + _task("2", steps=(True,))
    )
    findings = _review(_run(tmp_path, plan))
    errors = [f for f in findings if f.severity == Severity.ERROR]
    assert len(errors) == 1, [f.message for f in findings]
    assert "RVW-2026-12-21-007-1" in errors[0].message


def test_review_findings_list_form_declares_ids(tmp_path):
    """R2: both ids of the list form count as declared findings."""
    plan = (
        _task(
            "1", steps=(True,),
            review_lines=(
                "- RVW-2026-12-21-007-1 fixed → task-2",
                "- RVW-2026-12-21-007-2 accepted → task-1 (documented)",
            ),
        )
        + _task("2", steps=(False,))
    )
    warnings = [
        f for f in _review(_run(tmp_path, plan)) if f.severity == Severity.WARNING
    ]
    assert warnings == [], [f.message for f in warnings]


def test_review_findings_region_stops_at_next_field(tmp_path):
    """R2: a ``fixed`` behind the next field label is no disposition."""
    plan = (
        _task("1", review="RVW-2026-12-21-008-1 → task-2", steps=(True,))
        + "**Verification:** pytest -q fixed → 1 passed\n"
        + _task("2", steps=(False,))
    )
    findings = _review(_run(tmp_path, plan))
    assert len(findings) == 1, [f.message for f in findings]
    assert "RVW-2026-12-21-008-1" in findings[0].message


def test_review_findings_region_stops_at_blank_line(tmp_path):
    """R2: a blank line ends the region — the note below declares nothing."""
    plan = (
        _task("1", review="RVW-2026-12-21-009-1 → task-2", steps=(True,))
        + "\nRVW-2026-12-21-009-1 fixed → task-2\n"
        + _task("2", steps=(False,))
    )
    findings = _review(_run(tmp_path, plan))
    assert len(findings) == 1, [f.message for f in findings]
    assert "RVW-2026-12-21-009-1" in findings[0].message


# ---------------------------------------------------------------------------
# R3 -- a fenced example opts nothing in
# ---------------------------------------------------------------------------

_FENCED_TABLE = (
    "\n```markdown\n"
    "| Phase | PR | Tasks | Gate |\n"
    "|---|---|---|---|\n"
    "| P1 | PR-1 | T1 | green |\n"
    "```\n"
)


def test_fenced_example_table_does_not_opt_legacy_plan_in(tmp_path):
    """R3: a fenced phase table is documentation, not a structural opt-in."""
    legacy = (
        "### Task 1: legacy\n"
        "**Agent:** developer\n"
        "**Files:**\n- Modify: a.py\n"
        "**Depends on:** —\n"
        "- [ ] Step 1\n"
        + _FENCED_TABLE
    )
    assert _contract(_run(tmp_path, legacy)) == []
    assert _review(_run(tmp_path, legacy)) == []


def test_fenced_matrix_heading_does_not_opt_legacy_plan_in(tmp_path):
    """R3: a fenced ``## Parallelisierungs-Matrix`` is no section."""
    legacy = (
        "### Task 1: legacy\n"
        "**Agent:** developer\n"
        "**Files:**\n- Modify: a.py\n"
        "**Depends on:** —\n"
        "- [ ] Step 1\n"
        "\n```markdown\n## Parallelisierungs-Matrix\n```\n"
    )
    assert _contract(_run(tmp_path, legacy)) == []


def test_fenced_example_contract_field_is_no_statement():
    """R3 (unit): a fenced field line is not read into the contract."""
    text = (
        "### Task 1: x\n"
        "```markdown\n**Parallel with:** task-99\n**Phase:** P9\n```\n"
        "**Verification:** pytest -q → 1 passed\n"
    )
    contract = parse_plan_task_contracts(text)[0]
    assert contract.parallel_with == ()
    assert contract.phase == ""


def test_fenced_example_parallel_edge_creates_no_matrix_error(tmp_path):
    """R3: a fenced example edge must not reach the matrix validator."""
    legacy = (
        "### Task 1: legacy\n"
        "**Agent:** developer\n"
        "**Files:**\n- Modify: a.py\n"
        "**Depends on:** —\n"
        "- [ ] Step 1\n"
        "\n```markdown\n**Parallel with:** task-99\n```\n"
        "\n### Task 2: legacy two\n"
        "**Agent:** developer\n"
        "**Files:**\n- Modify: b.py\n"
    )
    assert _matrix(_run(tmp_path, legacy)) == []


# ---------------------------------------------------------------------------
# R4 -- a fenced heading inside a task does not truncate the block
# ---------------------------------------------------------------------------

def test_fenced_heading_inside_task_keeps_block_open():
    """R4 (unit): the block runs past a fenced ``##`` heading."""
    plan = (
        "### Task 1: x\n"
        "```markdown\n## Example Section\n```\n"
        "**Verification:** pytest -q → 1 passed\n"
        "### Task 2: y\n"
    )
    blocks = iter_task_blocks(plan)
    assert blocks[0].end == plan.index("### Task 2")
    assert "Verification" in plan[blocks[0].body_start:blocks[0].end]


def test_fenced_heading_inside_task_keeps_verification(tmp_path):
    """R4: a fenced ``##`` before ``Verification:`` is no false positive."""
    plan = (
        "### Task 1: x\n"
        "**Agent:** developer\n"
        "**Files:**\n- Modify: a.py\n"
        "**Depends on:** —\n"
        "**Review-Findings:** —\n"
        "**Phase:** P1 · **PR:** PR-1\n"
        "```markdown\n## Example Section\n```\n"
        f"**Verification:** {_VERIFICATION}\n"
        "- [ ] Step 1\n"
    )
    # Only the missing phase table/mermaid pair may fire; no task field warning.
    messages = [f.message for f in _contract(_run(tmp_path, plan))]
    assert not any("Verification" in message for message in messages), messages


def test_fenced_task_header_is_no_block():
    """R4 (unit): an example ``### Task`` header opens no block."""
    plan = "### Task 1: x\n```\n### Task 99: example\n```\n- [ ] Step 1\n"
    assert [block.task_id for block in iter_task_blocks(plan)] == ["task-1"]


# ---------------------------------------------------------------------------
# R5 -- the phase key keeps the numeric suffix
# ---------------------------------------------------------------------------

def test_phase_key_keeps_numeric_suffix():
    """R5: ``Phase 1`` and ``Phase 2`` are two phases; decoration still merges."""
    assert _phase_key("Phase 1") == "p1"
    assert _phase_key("Phase 2") == "p2"
    assert _phase_key("P1") == "p1"
    assert _phase_key("P1 — Demo") == "p1"
    assert _phase_key("P1 - Demo") == "p1"
    assert _phase_key("P2 Backend") == "p2"
    assert _phase_key("—") == ""
    assert _phase_key("") == ""


def test_phase_word_phases_do_not_share_a_closure(tmp_path):
    """R5: an open ``Phase 2`` must not mask a closed ``Phase 1`` deferral."""
    plan = (
        _task(
            "1", steps=(True,), phase="Phase 1",
            review="RVW-2026-12-21-010-1 deferred → task-2 (round cap)",
        )
        + _task("2", steps=(True,), phase="Phase 2")
        + _task("3", steps=(False,), phase="Phase 2")
    )
    findings = _review(_run(tmp_path, plan))
    errors = [f for f in findings if f.severity == Severity.ERROR]
    assert len(errors) == 1, [f.message for f in findings]
    assert "Phase 1" in errors[0].message


# ---------------------------------------------------------------------------
# Nits -- fence closing length, indented fences
# ---------------------------------------------------------------------------

def test_shorter_fence_does_not_close_a_longer_block():
    """Fence-close length: a 3-backtick line stays content of a 4-backtick block."""
    text = "````markdown\n```\n## Fake Section\n````\n## Real Section\n"
    scan = without_fenced_blocks(text)
    assert "Fake Section" not in scan
    assert "## Real Section" in scan


def test_longer_fence_closes_and_indented_fences_count():
    """An indented longer fence closes the block (CommonMark tolerance)."""
    text = "```\n## Fake\n  `````\n## Real\n"
    scan = without_fenced_blocks(text)
    assert "Fake" not in scan
    assert "## Real" in scan


# ---------------------------------------------------------------------------
# Regression: the approved #1004 plan stays clean through the new bounds
# ---------------------------------------------------------------------------

def test_approved_plan_stays_clean_with_bounded_blocks():
    """The contract plan itself must not be flagged by its own boundaries."""
    plan_path = (
        REPO_ROOT / "docs" / "plans"
        / "2026-12-20-planner-parallel-plan-contract-plan.md"
    )
    text = plan_path.read_text(encoding="utf-8")
    findings: list = []
    _check_plan_task_contract(REPO_ROOT, [plan_path], {plan_path: text}, findings)
    _check_plan_review_findings(REPO_ROOT, [plan_path], {plan_path: text}, findings)
    assert findings == [], [f.message for f in findings]


# ---------------------------------------------------------------------------
# F1 -- the phase table is the contract's table, not any table with a phase
# ---------------------------------------------------------------------------

def test_group_overview_table_is_no_phase_table():
    """F1 (unit): ``Gruppe | Phase | Tasks | Inhalt`` carries no phase boundary."""
    text = (
        "## Task-Gruppen und Phasen\n"
        "| Gruppe | Phase | Tasks | Inhalt |\n"
        "|---|---|---|---|\n"
        "| F1-A | 1 | 1, 6 | Schema und Settings |\n"
    )
    assert _phase_table_task_ids(text) == (None, False)


def test_phase_table_needs_tasks_and_a_boundary_cell():
    """F1 (unit): all three cells are required, in any order and spelling."""
    for header in (
        "| Phase | Owner |",
        "| Phase | Tasks | Owner |",
        "| Phase | Gate | Owner |",
    ):
        text = f"{header}\n|---|---|\n| P1 | x |\n"
        assert _phase_table_task_ids(text) == (None, False), header
    ids, present = _phase_table_task_ids(
        "| Phase | Tasks | Gate |\n|---|---|---|\n| P1 | T1, T2 | green |\n"
    )
    assert present is True
    assert ids == {"task-1", "task-2"}


def test_fleet_plan_group_table_is_no_contract_opt_in():
    """F1: the fleet-server plan's group table must not opt it in (88 findings).

    Regression fixture: that plan declares a ``Gruppe | Phase | Tasks | Inhalt``
    overview and no IC-1 field. The two-cell matcher read it as the contract's
    phase table and produced one warning per missing field of every task.
    """
    rel = "docs/plans/2026-10-23-fleet-server-f1-plan.md"
    findings = check_spec_plan_workflow(
        REPO_ROOT, _ENABLED, agent_meta_root=REPO_ROOT, changed_files={rel},
    )
    assert findings == [], [f.message for f in findings]


# ---------------------------------------------------------------------------
# F2 -- the matrix section is located on the fence-aware scan
# ---------------------------------------------------------------------------

def test_matrix_section_ignores_a_fenced_example_heading():
    """F2 (unit): a fenced example heading opens no section."""
    text = (
        "```markdown\n## Parallelisierungs-Matrix\n```\n"
        "## Parallelisierungs-Matrix\n"
        "Kein Diagramm.\n"
    )
    section = section_lines(text, _PARALLEL_SECTION_RE)
    assert section is not None
    assert [scan_line.line.strip() for scan_line in section] == ["Kein Diagramm."]
    assert [scan_line.opens_fence for scan_line in section] == [None]


def test_matrix_section_accepts_its_own_mermaid_block():
    """F2: a real ``mermaid`` fence in the real section satisfies AC-6."""
    text = (
        "## Parallelisierungs-Matrix\n"
        "```mermaid\nflowchart TD\n  T1 --> T2\n```\n"
    )
    assert _mermaid_matrix_findings("plan.md", text) == []


def test_mermaid_example_nested_in_a_fence_is_no_matrix():
    """F2: a ```mermaid inside a ````markdown example is documentation."""
    text = (
        "## Parallelisierungs-Matrix\n"
        "````markdown\n"
        "```mermaid\nflowchart TD\n  T1 --> T2\n```\n"
        "````\n"
    )
    findings = _mermaid_matrix_findings("plan.md", text)
    assert len(findings) == 1, [f.message for f in findings]
    assert "has no '```mermaid' block" in findings[0].message


def test_fenced_example_section_cannot_shadow_the_real_section():
    """F2: an example section with a diagram must not hide the real gap."""
    text = (
        "````markdown\n"
        "## Parallelisierungs-Matrix\n"
        "```mermaid\nflowchart TD\n  T1 --> T2\n```\n"
        "````\n"
        "## Parallelisierungs-Matrix\n"
        "Nur ASCII, kein Diagramm.\n"
    )
    findings = _mermaid_matrix_findings("plan.md", text)
    assert len(findings) == 1, [f.message for f in findings]
    assert "has no '```mermaid' block" in findings[0].message


def test_only_a_fenced_example_section_reports_the_missing_section():
    """F2: a fenced example heading is no section at all."""
    text = "```markdown\n## Parallelisierungs-Matrix\n```\n"
    findings = _mermaid_matrix_findings("plan.md", text)
    assert len(findings) == 1, [f.message for f in findings]
    assert "has no '## Parallelisierungs-Matrix' section" in findings[0].message


# ---------------------------------------------------------------------------
# F4 -- a fenced example checkbox is neither counted nor toggled
# ---------------------------------------------------------------------------

_FENCED_CHECKBOX = "```markdown\n- [ ] Step example\n```"


def test_fenced_example_checkbox_is_not_counted():
    """F4 (unit): parsers count only unfenced checkboxes."""
    plan = _task("1", steps=(True,), extra=_FENCED_CHECKBOX)
    ledger = parse_plan_ledger(Path("plan.md"), plan)
    assert ledger["checkboxes"] == 1
    assert ledger["checked"] == 1
    assert ledger["complete"] is True
    assert parse_task_ledgers(Path("plan.md"), plan)["task-1"]["total"] == 1
    assert checkbox_states(plan) == ("x",)


def test_fenced_example_checkbox_is_not_toggled(tmp_path):
    """F4: the writer leaves a fenced example checkbox untouched."""
    path = _write_plan(tmp_path, _task("1", steps=(False,), extra=_FENCED_CHECKBOX))
    result = update_plan_ledger(path, {"task-1": True})
    assert result.ok and result.checkboxes_toggled == 1
    text = path.read_text(encoding="utf-8")
    assert "- [x] Step 1" in text
    assert "- [ ] Step example" in text


def test_writer_toggles_nothing_when_only_a_fenced_checkbox_is_open(tmp_path):
    """F4: an open example checkbox does not make the task look unfinished."""
    plan = _task("1", steps=(True,), extra=_FENCED_CHECKBOX)
    path = _write_plan(tmp_path, plan)
    result = update_plan_ledger(path, {"task-1": True})
    assert result.ok
    assert result.checkboxes_toggled == 0
    assert path.read_text(encoding="utf-8") == plan


# ---------------------------------------------------------------------------
# F3 -- letter and Roman phase keys
# ---------------------------------------------------------------------------

def test_phase_key_accepts_letters_and_roman_numerals():
    """F3: ``Phase A`` and ``Phase IV`` name phases; words keep their key."""
    assert _phase_key("Phase A") == "pa"
    assert _phase_key("P-A") == "pa"
    assert _phase_key("Phase A — Demo") == "pa"
    assert _phase_key("Phase IV") == "piv"
    assert _phase_key("Phase IV — Demo") == "piv"
    assert _phase_key("Phase Doku") == "doku"
    assert _phase_key("Phase A") != _phase_key("Phase B")


def test_letter_phases_group_for_the_deferred_gate(tmp_path):
    """F3: a decorated ``Phase A — Demo`` closes the ``Phase A`` deferral."""
    plan = (
        _task(
            "1", steps=(True,), phase="Phase A",
            review="RVW-2026-12-21-011-1 deferred → task-2 (round cap)",
        )
        + _task("2", steps=(True,), phase="Phase A — Demo")
    )
    errors = [
        finding for finding in _review(_run(tmp_path, plan))
        if finding.severity == Severity.ERROR
    ]
    assert len(errors) == 1, [f.message for f in _review(_run(tmp_path, plan))]
    assert "Phase A" in errors[0].message


def test_letter_phase_closes_independently_of_an_open_sibling(tmp_path):
    """F3: an open ``Phase B`` must not mask the closed ``Phase A`` deferral."""
    plan = (
        _task(
            "1", steps=(True,), phase="Phase A",
            review="RVW-2026-12-21-012-1 deferred → task-2 (round cap)",
        )
        + _task("2", steps=(False,), phase="Phase B")
    )
    errors = [
        finding for finding in _review(_run(tmp_path, plan))
        if finding.severity == Severity.ERROR
    ]
    assert len(errors) == 1, [f.message for f in _review(_run(tmp_path, plan))]
    assert "Phase A" in errors[0].message


# ---------------------------------------------------------------------------
# F5/F6 -- duplicate task headers and an unclosed fence are never silent
# ---------------------------------------------------------------------------

def test_duplicate_task_header_warns(tmp_path):
    """F5: two blocks with one id leave one of them unread — always reported."""
    plan = _task("1", steps=(True,)) + _task("1", steps=(False,))
    messages = [finding.message for finding in _contract(_run(tmp_path, plan))]
    assert any("declared by 2" in message for message in messages), messages


def test_duplicate_task_header_warns_for_a_legacy_plan(tmp_path):
    """F5: the finding is not behind the contract gate."""
    legacy = (
        "### Task 1: legacy\n**Agent:** developer\n- [ ] Step 1\n"
        "### Task 1: legacy again\n**Agent:** developer\n- [ ] Step 1\n"
    )
    messages = [finding.message for finding in _contract(_run(tmp_path, legacy))]
    assert any("declared by 2" in message for message in messages), messages


def test_unclosed_fence_warns(tmp_path):
    """F6: an unclosed fence swallows the plan behind it — reported by line."""
    plan = _task("1", steps=(True,)) + "```markdown\n**Phase:** P1\n"
    findings = _contract(_run(tmp_path, plan))
    closed = [f for f in findings if "never closed" in f.message]
    assert len(closed) == 1, findings
    assert closed[0].severity == Severity.WARNING
    assert "line 10" in closed[0].message


def test_closed_fence_reports_nothing():
    """F6 (unit): a balanced document has no unclosed fence."""
    assert unclosed_fence_line("```\nx\n```\n") is None
    assert unclosed_fence_line("~~~\nx\n~~~\n") is None
    assert unclosed_fence_line("no code here\n") is None
    assert unclosed_fence_line("a\n~~~js\nx\n") == 2
