"""Plan ledger writer -- round-trip against ``parse_plan_ledger``.

Covers AC-07..AC-10 of the progress/ledger system design
(``SPEC-PROGRESS-LEDGER-2026-09-13``, IC-05): checkbox toggling per task block,
untouched neighbours, parser ``complete`` guarantee, first ``Status:`` write,
missing-plan and unknown-task error behaviour, no-op write avoidance and the
handler's exit codes.
"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import plan_ledger  # noqa: E402
from lib.approval import (  # noqa: E402
    PROVENANCE_RE,
    is_approved_status,
    provenance_line_numbers,
)
from lib.consistency.spec_plan import _APPROVED_RE, parse_plan_ledger  # noqa: E402
from lib.plan_ledger import (  # noqa: E402
    MODE,
    handle_update_plan_ledger,
    set_plan_status,
    update_plan_ledger,
)

PLAN_NAME = "2026-09-13-demo.md"

PLAN = (
    "# Demo Implementation Plan\n"
    "> Status: geplant\n"
    "\n"
    "### Task 1: First\n"
    "- [ ] a\n"
    "- [ ] b\n"
    "\n"
    "### Task 2: Second\n"
    "- [ ] c\n"
    "\n"
)


def _plan(tmp_path: Path, text: str = PLAN) -> Path:
    path = tmp_path / PLAN_NAME
    path.write_text(text, encoding="utf-8")
    return path


def _ctx(tmp_path: Path, *, plan=None, tasks=None, status=None, open_=False,
         dry_run=False, project_root=None, approved_by=None, config=None):
    args = SimpleNamespace(
        update_plan_ledger=plan,
        task=tasks,
        status=status,
        open=open_,
        dry_run=dry_run,
        approved_by=approved_by,
    )
    return SimpleNamespace(args=args,
                           project_root=project_root or tmp_path,
                           log=MagicMock(),
                           config=config)


# ---------------------------------------------------------------------------
# AC-07 -- toggle one task on
# ---------------------------------------------------------------------------

def test_toggle_task_on_matches_parser(tmp_path, monkeypatch):
    path = _plan(tmp_path)
    writes = []
    real_write_atomic = plan_ledger.write_atomic

    def spy(target, content, *args, **kwargs):
        writes.append(content)
        return real_write_atomic(target, content, *args, **kwargs)

    monkeypatch.setattr(plan_ledger, "write_atomic", spy)

    result = update_plan_ledger(path, {"task-1": True})

    assert result.ok is True
    assert result.reason is None
    assert result.tasks_updated == ("task-1",)
    assert result.checkboxes_toggled == 2
    assert result.unmatched == ()

    ledger = parse_plan_ledger(path)
    assert ledger["checkboxes"] == 3
    assert ledger["checked"] == 2
    assert ledger["complete"] is False

    # Other task untouched.
    assert "- [ ] c" in path.read_text(encoding="utf-8")

    # Atomic single write and disk content equals the built document.
    assert len(writes) == 1
    assert writes[0] == path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# AC-08 -- toggle one task off, neighbours untouched
# ---------------------------------------------------------------------------

def test_toggle_task_off_and_others_untouched(tmp_path):
    text = (
        "# Demo\n> Status: complete\n"
        "### Task 1: A\n- [x] a\n"
        "### Task 2: B\n- [x] b\n- [x] c\n"
        "### Task 3: C\n- [x] d\n"
    )
    path = _plan(tmp_path, text)

    result = update_plan_ledger(path, {"task-2": False})

    assert result.checkboxes_toggled == 2
    assert result.tasks_updated == ("task-2",)

    written = path.read_text(encoding="utf-8")
    assert "- [ ] b" in written
    assert "- [ ] c" in written
    assert "- [x] a" in written
    assert "- [x] d" in written
    assert parse_plan_ledger(path)["complete"] is False


# ---------------------------------------------------------------------------
# AC-09 -- all closed => parser complete; status read back
# ---------------------------------------------------------------------------

def test_all_closed_parser_complete_true(tmp_path):
    path = _plan(tmp_path)

    update_plan_ledger(path, {"task-1": True, "task-2": True})
    result = set_plan_status(path, "complete")

    assert result.ok is True
    ledger = parse_plan_ledger(path)
    assert ledger["checkboxes"] == 3
    assert ledger["checked"] == 3
    assert ledger["complete"] is True
    assert ledger["status"] == "complete"


def test_status_written_and_read_back(tmp_path):
    path = _plan(tmp_path, "# Demo Implementation Plan\n")

    result = set_plan_status(path, "IN PROGRESS")

    assert result.ok is True
    assert result.status == "IN PROGRESS"
    assert result.tasks_updated == ()
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Demo Implementation Plan\n> Status: IN PROGRESS")
    assert parse_plan_ledger(path)["status"] == "IN PROGRESS"


def test_status_replaces_only_first_existing_line(tmp_path):
    path = _plan(tmp_path, "# Demo\n> Status: geplant\n> Status: other\n")

    set_plan_status(path, "complete")

    text = path.read_text(encoding="utf-8")
    assert "> Status: complete" in text
    assert "> Status: other" in text
    assert text.count("Status:") == 2
    assert parse_plan_ledger(path)["status"] == "complete"


# ---------------------------------------------------------------------------
# AC-10 -- missing plan and unknown task
# ---------------------------------------------------------------------------

def test_missing_plan_reason_plan_not_found(tmp_path):
    path = tmp_path / "does-not-exist.md"

    result = update_plan_ledger(path, {"task-1": True})

    assert result.ok is False
    assert result.reason == "plan-not-found"
    assert result.checkboxes_toggled == 0
    assert not path.exists()


def test_unknown_task_in_unmatched_others_written(tmp_path):
    path = _plan(tmp_path)

    result = update_plan_ledger(path, {"task-1": True, "task-99": True})

    assert result.ok is True
    assert result.unmatched == ("task-99",)
    assert result.tasks_updated == ("task-1",)
    assert result.checkboxes_toggled == 2
    assert parse_plan_ledger(path)["checked"] == 2


# ---------------------------------------------------------------------------
# No-op and dry-run write avoidance
# ---------------------------------------------------------------------------

def test_no_change_no_write(tmp_path, monkeypatch):
    path = _plan(tmp_path, "# Demo\n> Status: complete\n### Task 1: A\n- [x] a\n")
    before = path.read_text(encoding="utf-8")
    calls = []
    monkeypatch.setattr(plan_ledger, "write_atomic",
                        lambda *args, **kwargs: calls.append(args))

    result = update_plan_ledger(path, {"task-1": True})

    assert calls == []
    assert path.read_text(encoding="utf-8") == before
    assert result.ok is True
    assert result.checkboxes_toggled == 0
    assert result.tasks_updated == ()


def test_dry_run_reports_but_does_not_write(tmp_path):
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")

    result = update_plan_ledger(path, {"task-1": True}, status="IN PROGRESS",
                                dry_run=True)

    assert result.dry_run is True
    assert result.ok is True
    assert result.checkboxes_toggled == 2
    assert result.status == "IN PROGRESS"
    assert path.read_text(encoding="utf-8") == before


# ---------------------------------------------------------------------------
# CLI handler (M3: manual validation => exit code 1)
# ---------------------------------------------------------------------------

def test_handler_marks_task_and_exits_0(tmp_path):
    path = _plan(tmp_path)

    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(
            _ctx(tmp_path, plan=PLAN_NAME, tasks=["1"])
        )

    assert exc.value.code == 0
    assert parse_plan_ledger(path)["checked"] == 2


def test_handler_sets_mode(tmp_path):
    _plan(tmp_path)
    ctx = _ctx(tmp_path, plan=PLAN_NAME, tasks=["1"])

    with pytest.raises(SystemExit):
        handle_update_plan_ledger(ctx)

    assert ctx.mode == MODE


def test_handler_missing_plan_arg_exits_1(tmp_path):
    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(_ctx(tmp_path, plan=None, tasks=["1"]))
    assert exc.value.code == 1


def test_handler_without_action_exits_1(tmp_path):
    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(_ctx(tmp_path, plan=PLAN_NAME))
    assert exc.value.code == 1


def test_handler_unknown_task_exits_1(tmp_path):
    _plan(tmp_path)
    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(
            _ctx(tmp_path, plan=PLAN_NAME, tasks=["99"])
        )
    assert exc.value.code == 1


def test_handler_open_resets_checkboxes(tmp_path):
    path = _plan(tmp_path, "# Demo\n### Task 1: A\n- [x] a\n")

    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(
            _ctx(tmp_path, plan=PLAN_NAME, tasks=["1"], open_=True)
        )

    assert exc.value.code == 0
    assert "- [ ] a" in path.read_text(encoding="utf-8")


def test_handler_rejects_path_outside_project_root(tmp_path):
    outside = tmp_path.parent / "outside-plan.md"
    outside.write_text("# Outside\n- [ ] a\n", encoding="utf-8")
    project_root = tmp_path / "project"
    project_root.mkdir()

    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(
            _ctx(project_root, plan=str(outside), tasks=["1"],
                 project_root=project_root)
        )

    assert exc.value.code == 1
    assert "- [ ] a" in outside.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# #1337 -- approval delegation guard, provenance maintenance, equivalence
# ---------------------------------------------------------------------------

_DATED_APPROVED = "APPROVED (2026-12-09)"
_PROVENANCE = "> approved-by: user-instruction 2026-12-09"
_DELEGATED = "delegated"

# Same-line statuses the writer may see. The equivalence claim (AC-1337-19) is
# that the writer's guard and the validator's marker regex agree on ALL of them.
_STATUS_EQUIVALENCE_CORPUS = [
    "APPROVED",
    "APPROVED (2026-12-09)",
    "**APPROVED**",
    " APPROVED ",
    "approved",
    "APPROVED_WITH_NOTES",
    "APPROVEDBY",
    "draft",
    "",
]


@pytest.mark.parametrize("status", _STATUS_EQUIVALENCE_CORPUS)
def test_is_approved_status_equivalent_to_validator(status):
    """AC-1337-19: writer view == validator view for single-line statuses."""
    assert is_approved_status(status) == bool(
        _APPROVED_RE.search("> Status: " + status)
    )


def test_writer_refuses_approved_in_user_only_mode(tmp_path):
    """AC-1337-6: the default mode never writes an APPROVED status."""
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = set_plan_status(path, _DATED_APPROVED)
    assert result.ok is False
    assert result.reason.startswith("approval-refused:")
    assert "user-only" in result.reason
    assert result.status is None and result.tasks_updated == ()
    assert path.read_text(encoding="utf-8") == before


def test_writer_bold_approved_detected_like_validator(tmp_path):
    """AC-1337-19: ``**APPROVED**`` is caught by the guard, not smuggled."""
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = set_plan_status(path, "**APPROVED**")
    assert result.ok is False
    assert "user-only" in result.reason
    assert path.read_text(encoding="utf-8") == before


def test_writer_refuses_approved_with_provenance_in_user_only_mode(tmp_path):
    """AC-1337-9: --approved-by does not unlock a user-only project."""
    path = _plan(tmp_path)
    result = set_plan_status(path, _DATED_APPROVED, approved_by="user-instruction")
    assert result.ok is False
    assert "user-only" in result.reason


def test_writer_refuses_undated_approved_in_delegated_mode(tmp_path):
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = set_plan_status(path, "APPROVED", approved_by="user-instruction",
                             approval_mode=_DELEGATED)
    assert result.ok is False
    assert "dated status" in result.reason
    assert path.read_text(encoding="utf-8") == before


def test_writer_refuses_delegated_approved_without_approved_by(tmp_path):
    """AC-1337-7: delegated still needs the explicit provenance actor."""
    path = _plan(tmp_path)
    result = set_plan_status(path, _DATED_APPROVED, approval_mode=_DELEGATED)
    assert result.ok is False
    assert "--approved-by" in result.reason


def test_writer_refuses_wrong_approved_by(tmp_path):
    """AC-1337-10 (library path): only 'user-instruction' is accepted."""
    path = _plan(tmp_path)
    result = set_plan_status(path, _DATED_APPROVED, approved_by="orchestrator",
                             approval_mode=_DELEGATED)
    assert result.ok is False
    assert result.reason == (
        "approval-refused: approved-by must be exactly 'user-instruction'"
    )


def test_writer_refuses_approved_by_without_approved_status(tmp_path):
    """AC-1337-7 (second half): provenance without an APPROVED status."""
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = set_plan_status(path, "in progress", approved_by="user-instruction",
                             approval_mode=_DELEGATED)
    assert result.ok is False
    assert "requires an APPROVED status" in result.reason
    assert path.read_text(encoding="utf-8") == before


def test_writer_refuses_multiline_status_without_creating_marker(tmp_path):
    """AC-1337-18: a smuggled second line must not create an APPROVED marker."""
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = set_plan_status(path, "draft\n> Status: APPROVED",
                             approval_mode=_DELEGATED)
    assert result.ok is False
    assert "single line" in result.reason
    assert path.read_text(encoding="utf-8") == before


def test_writer_refuses_trailing_newline_status(tmp_path):
    path = _plan(tmp_path)
    result = set_plan_status(path, "APPROVED\n", approval_mode=_DELEGATED)
    assert result.ok is False
    assert "single line" in result.reason


def test_writer_delegated_approved_writes_exactly_one_provenance_line(tmp_path):
    """AC-1337-8: status + exactly one provenance line directly below it."""
    path = _plan(tmp_path)
    result = set_plan_status(path, _DATED_APPROVED, approved_by="user-instruction",
                             approval_mode=_DELEGATED)
    assert result.ok is True
    text = path.read_text(encoding="utf-8")
    assert "> Status: APPROVED (2026-12-09)\n" + _PROVENANCE + "\n" in text
    lines = text.splitlines()
    assert provenance_line_numbers(text) == [lines.index(_PROVENANCE)]
    assert PROVENANCE_RE.fullmatch(_PROVENANCE)


def test_writer_delegated_approved_is_idempotent(tmp_path):
    path = _plan(tmp_path)
    kwargs = dict(approved_by="user-instruction", approval_mode=_DELEGATED)
    set_plan_status(path, _DATED_APPROVED, **kwargs)
    once = path.read_text(encoding="utf-8")
    result = set_plan_status(path, _DATED_APPROVED, **kwargs)
    assert result.ok is True
    assert path.read_text(encoding="utf-8") == once
    assert once.count("approved-by:") == 1


def test_writer_replaces_stale_provenance(tmp_path):
    path = _plan(
        tmp_path,
        "# Demo\n> Status: APPROVED (2026-12-01)\n"
        "> approved-by: user-instruction 2026-12-01\n",
    )
    set_plan_status(path, _DATED_APPROVED, approved_by="user-instruction",
                    approval_mode=_DELEGATED)
    text = path.read_text(encoding="utf-8")
    assert "2026-12-01" not in text
    assert text.count("approved-by:") == 1


def test_writer_cleanup_on_non_approved_status_keeps_fenced_example(tmp_path):
    """AC-1337-21: real provenance is removed, a quoted example in a fence stays."""
    fenced = "```markdown\n> approved-by: user-instruction 2026-12-01\n```\n"
    path = _plan(
        tmp_path,
        "# Demo\n> Status: APPROVED (2026-12-09)\n" + _PROVENANCE + "\n" + fenced,
    )
    result = set_plan_status(path, "in progress")
    assert result.ok is True
    text = path.read_text(encoding="utf-8")
    assert "> Status: in progress" in text
    assert provenance_line_numbers(text) == []
    assert "> approved-by: user-instruction 2026-12-01" in text


def test_provenance_line_numbers_mixed_fence_markers():
    """A fence opened with ~~~ is not closed by a ``` line inside it."""
    text = (
        "~~~\n"
        "```\n"
        "> approved-by: user-instruction 2026-12-01\n"
        "~~~\n"
        "> approved-by: user-instruction 2026-12-02\n"
    )
    assert provenance_line_numbers(text) == [4]


def test_provenance_line_numbers_backtick_fence_ignores_tilde_line():
    """A fence opened with ``` is not closed by a ~~~ line inside it."""
    text = (
        "```\n"
        "~~~\n"
        "> approved-by: user-instruction 2026-12-01\n"
        "```\n"
        "> approved-by: user-instruction 2026-12-02\n"
    )
    assert provenance_line_numbers(text) == [4]


def test_writer_checkbox_only_update_keeps_header_and_provenance(tmp_path):
    """AC-1337-21 (second half) / IC-5 #11: status=None changes no header."""
    path = _plan(
        tmp_path,
        "# Demo\n> Status: APPROVED (2026-12-09)\n" + _PROVENANCE + "\n"
        "### Task 1: A\n- [ ] a\n",
    )
    result = update_plan_ledger(path, {"task-1": True})
    assert result.ok is True
    text = path.read_text(encoding="utf-8")
    assert "> Status: APPROVED (2026-12-09)" in text
    assert text.count("approved-by:") == 1
    assert "- [x] a" in text


def test_writer_refusal_blocks_checkbox_updates_too(tmp_path):
    """IC-5: the guard runs before any mutation, including checkbox updates."""
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    result = update_plan_ledger(
        path, {"task-1": True}, status="APPROVED",
        approved_by="user-instruction", approval_mode=_DELEGATED,
    )
    assert result.ok is False
    assert result.checkboxes_toggled == 0
    assert result.tasks_updated == ()
    assert path.read_text(encoding="utf-8") == before


def test_handler_delegated_sets_approved_with_provenance(tmp_path):
    path = _plan(tmp_path)
    ctx = _ctx(
        tmp_path, plan=PLAN_NAME, status=_DATED_APPROVED,
        approved_by="user-instruction",
        config={"spec-plan-workflow": {"approval": {"mode": "delegated"}}},
    )
    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(ctx)
    assert exc.value.code == 0
    assert _PROVENANCE in path.read_text(encoding="utf-8")


def test_handler_user_only_refuses_approved_exits_1(tmp_path):
    path = _plan(tmp_path)
    before = path.read_text(encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        handle_update_plan_ledger(_ctx(tmp_path, plan=PLAN_NAME, status="APPROVED"))
    assert exc.value.code == 1
    assert path.read_text(encoding="utf-8") == before


# ---------------------------------------------------------------------------
# IC-4 / review F5 -- document-level rewrite postcondition
# ---------------------------------------------------------------------------

_FINDINGS_PLAN = (
    "# Demo Implementation Plan\n"
    "> Status: geplant\n"
    "\n"
    "### Task 1: First\n"
    "**Review-Findings:** RVW-2026-12-20-001-1 fixed \u2192 task-2\n"
    "- [ ] a\n"
    "\n"
    "### Task 2: Second\n"
    "- [ ] b\n"
)


def test_status_write_preserves_review_findings_block(tmp_path):
    """F5: the postcondition covers ``--status``; task content stays intact."""
    path = _plan(tmp_path, _FINDINGS_PLAN)
    result = set_plan_status(path, "IN PROGRESS")
    assert result.ok, result.reason
    written = path.read_text(encoding="utf-8")
    assert "**Review-Findings:** RVW-2026-12-20-001-1 fixed \u2192 task-2" in written
    assert "> Status: IN PROGRESS" in written
    assert "- [ ] a" in written and "- [ ] b" in written


def test_postcondition_allows_markers_and_status_only():
    """F5: the postcondition is a real check, not a tautology.

    It accepts the two legitimate edit classes (marker state, status header)
    and rejects any other document change, so the refusal branch is reachable.
    """
    original = _FINDINGS_PLAN
    toggled = original.replace("- [ ] a", "- [x] a")
    assert plan_ledger._rewrite_changes_content(
        original, toggled, {"task-1"},
    ) is False
    restatus = original.replace("> Status: geplant", "> Status: done")
    assert plan_ledger._rewrite_changes_content(original, restatus, set()) is False
    assert plan_ledger._rewrite_changes_content(original, original, set()) is False

    lost = original.replace("Review-Findings", "Review-Finding")
    assert plan_ledger._rewrite_changes_content(original, lost, {"task-1"}) is True
    foreign = original.replace("- [ ] b", "- [x] b")
    assert plan_ledger._rewrite_changes_content(
        original, foreign, {"task-1"},
    ) is True


def test_corrupting_status_rewrite_is_refused(tmp_path, monkeypatch):
    """F5: a status path that touches task content is refused, not written."""
    path = _plan(tmp_path, _FINDINGS_PLAN)
    before = path.read_text(encoding="utf-8")

    def _corrupting(text, status, provenance_line):
        return text.replace("- [ ] a", "- [ ] a!").replace(
            "> Status: geplant", f"> Status: {status}",
        )

    monkeypatch.setattr(plan_ledger, "_rewrite_status", _corrupting)
    result = set_plan_status(path, "IN PROGRESS")
    assert result.ok is False
    assert result.reason == "ledger-rewrite-changed-content"
    assert path.read_text(encoding="utf-8") == before
