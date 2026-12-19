"""Regression tests for issue #1594-82: a refused status write was swallowed.

``close_out_plan_ledger`` checked the ``LedgerWriteResult`` of the checkbox
write (``update_plan_ledger``) but discarded the one returned by
``set_plan_status``. A plan whose status write is refused (approval guard, I/O
error) then kept ``Status: IN PROGRESS`` although every task was done — with no
trace in the log.
"""

import logging
from pathlib import Path
from types import SimpleNamespace

from scripts.lib.plan_closeout import close_out_plan_ledger

PLAN = (
    "# Demo Implementation Plan\n"
    "> Status: geplant\n"
    "\n"
    "### Task 1: First\n"
    "- [ ] a\n"
    "\n"
)


def _write_plan(tmp_path: Path) -> Path:
    path = tmp_path / "2026-09-13-demo.md"
    path.write_text(PLAN, encoding="utf-8")
    return path


def _success(task_id: str) -> SimpleNamespace:
    return SimpleNamespace(task_id=task_id, status="success")


def test_successful_close_out_marks_the_plan_complete(tmp_path, caplog):
    path = _write_plan(tmp_path)

    with caplog.at_level(logging.WARNING, logger="lib.plan_closeout"):
        close_out_plan_ledger(path, [_success("1")])

    text = path.read_text(encoding="utf-8")
    assert "- [x] a" in text
    assert "Status: complete" in text
    assert "plan status not written" not in caplog.text


def test_refused_status_write_is_logged(tmp_path, caplog, monkeypatch):
    """The discarded result is now surfaced as a warning."""
    path = _write_plan(tmp_path)

    from scripts.lib import plan_ledger

    def _refuse(*args, **kwargs):
        return plan_ledger.LedgerWriteResult(
            plan_path=str(path),
            ok=False,
            reason="approval-refused: test",
            tasks_updated=(),
            checkboxes_toggled=0,
            unmatched=(),
            status=None,
            dry_run=False,
        )

    monkeypatch.setattr(plan_ledger, "set_plan_status", _refuse)

    with caplog.at_level(logging.WARNING, logger="lib.plan_closeout"):
        close_out_plan_ledger(path, [_success("1")])

    messages = [record.getMessage() for record in caplog.records]
    assert any("plan status not written" in message for message in messages), messages
    assert any("approval-refused: test" in message for message in messages), messages
    # The checkbox write still happened: the plan is semantically done, only
    # the status line is stale.
    assert "- [x] a" in path.read_text(encoding="utf-8")


def test_io_failure_on_the_status_write_is_logged(tmp_path, caplog, monkeypatch):
    """End-to-end: a failing atomic replace surfaces, and never raises.

    The task is already checked, so the only write of this close-out is the
    status line — the failing ``os.replace`` hits exactly that write.
    """
    path = tmp_path / "2026-09-13-demo.md"
    path.write_text(PLAN.replace("- [ ] a", "- [x] a"), encoding="utf-8")
    calls = {"n": 0}

    def _failing_write(target, content):
        calls["n"] += 1
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("scripts.lib.plan_ledger.write_atomic", _failing_write)

    with caplog.at_level(logging.WARNING, logger="lib.plan_closeout"):
        close_out_plan_ledger(path, [_success("1")])

    assert calls["n"] == 1, "only the status write should have been attempted"
    assert "plan status not written" in caplog.text
    assert "io-error" in caplog.text


def test_no_ledger_path_is_a_noop():
    close_out_plan_ledger(None, [_success("1")])
