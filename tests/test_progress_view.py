"""Issue #1279: read side of the checkpoint store / progress file.

Pins the ``--progress-report`` extension: the CheckpointStore session state
is rendered read-only (one row per session, newest first, completed/total per
task identity), an explicitly requested session never falls back to an
unrelated ``current.md``, and the human-readable progress file is shown
verbatim (bounded) only when no session file exists.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import sync  # noqa: E402
from lib.checkpoint import Checkpoint, CheckpointStore  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.progress_view import render_checkpoint_progress  # noqa: E402


def _checkpoint(task_id: str, status: str, *, agent: str = "developer",
                description: str = "", plan_id: str = "p",
                timestamp: float | None = None) -> Checkpoint:
    return Checkpoint(
        task_id=task_id,
        agent=agent,
        task_description=description or "Task " + task_id,
        status=status,
        plan_id=plan_id,
        timestamp=timestamp,
    )


def _ctx(tmp_path: Path, **overrides) -> SimpleNamespace:
    values = {
        "progress_report": "",
        "progress_update": False,
        "style": None,
        "session_id": None,
        "plan": None,
        "plan_id": None,
        "task": None,
        "agent": None,
        "status": None,
        "checkpoint": False,
    }
    values.update(overrides)
    return SimpleNamespace(
        args=SimpleNamespace(**values),
        project_root=tmp_path,
        config={},
        log=SyncLog(),
        agent_meta_root=_REPO_ROOT,
    )


# --- render_checkpoint_progress ------------------------------------------------


def test_empty_store_renders_nothing(tmp_path):
    assert render_checkpoint_progress(tmp_path) == ""


def test_session_table_shows_latest_task_and_done_counter(tmp_path):
    store = CheckpointStore(project_root=tmp_path)
    store.save_checkpoint(
        "s1", _checkpoint("task-1", "in_progress", timestamp=100.0))
    store.save_checkpoint(
        "s1", _checkpoint("task-1", "completed", timestamp=200.0))
    store.save_checkpoint(
        "s1", _checkpoint("task-2", "failed", timestamp=300.0))

    output = render_checkpoint_progress(tmp_path)

    assert "## Checkpoint sessions" in output
    assert "`s1`" in output
    assert "1/2" in output  # one completed task of two task identities
    assert "`failed`" in output  # newest task
    assert "`developer`" in output


def test_session_filter_shows_only_that_session(tmp_path):
    store = CheckpointStore(project_root=tmp_path)
    store.save_checkpoint("s1", _checkpoint("task-1", "completed"))
    store.save_checkpoint("s2", _checkpoint("task-1", "in_progress"))

    output = render_checkpoint_progress(tmp_path, session_id="s2")

    assert "`s2`" in output
    assert "`s1`" not in output


def test_explicit_session_without_checkpoints_never_falls_back(tmp_path):
    progress = tmp_path / ".meta-viz" / "progress"
    progress.mkdir(parents=True)
    (progress / "current.md").write_text("# unrelated\n", encoding="utf-8")

    assert render_checkpoint_progress(tmp_path, session_id="missing") == ""


def test_corrupt_session_is_skipped(tmp_path):
    checkpoints = tmp_path / ".meta-viz" / "checkpoints"
    checkpoints.mkdir(parents=True)
    (checkpoints / "broken.json").write_text("{not json", encoding="utf-8")

    assert render_checkpoint_progress(tmp_path) == ""


def test_progress_file_is_the_fallback_without_sessions(tmp_path):
    progress = tmp_path / ".meta-viz" / "progress"
    progress.mkdir(parents=True)
    (progress / "current.md").write_text(
        "## live entry\n| Agent | Task |\n", encoding="utf-8")

    output = render_checkpoint_progress(tmp_path)

    assert "## Progress file" in output
    assert "live entry" in output


def test_progress_file_fallback_is_bounded(tmp_path):
    progress = tmp_path / ".meta-viz" / "progress"
    progress.mkdir(parents=True)
    (progress / "current.md").write_text(
        "HEAD\n" + "x" * 20000 + "\nNEWEST\n", encoding="utf-8")

    output = render_checkpoint_progress(tmp_path)

    assert "HEAD" in output  # small head survives
    assert "NEWEST" in output  # newest tail survives
    assert "… (truncated) …" in output


def test_configurable_checkpoint_dir_is_used(tmp_path):
    config = {"progress": {"dir": ".run/progress", "checkpoint-dir": ".run/checkpoints"}}
    store = CheckpointStore.from_config(tmp_path, config)
    store.save_checkpoint("s1", _checkpoint("task-1", "completed"))

    output = render_checkpoint_progress(tmp_path, config=config)

    assert ".run/checkpoints" in output
    assert "`s1`" in output


# --- --progress-report integration --------------------------------------------


def _run_report(ctx) -> int:
    with pytest.raises(SystemExit) as exc:
        sync._handle_progress_report(ctx)
    return int(exc.value.code or 0)


def test_report_renders_checkpoint_sessions_without_event_store(tmp_path, capsys):
    CheckpointStore(project_root=tmp_path).save_checkpoint(
        "s1", _checkpoint("task-1", "in_progress"))

    assert _run_report(_ctx(tmp_path)) == 0

    output = capsys.readouterr().out
    assert "## Checkpoint sessions" in output
    assert "`s1`" in output


def test_report_style_off_suppresses_checkpoint_sessions(tmp_path, capsys):
    CheckpointStore(project_root=tmp_path).save_checkpoint(
        "s1", _checkpoint("task-1", "in_progress"))

    assert _run_report(_ctx(tmp_path, style="off")) == 0

    assert capsys.readouterr().out == ""


def test_report_with_session_id_keeps_scope(tmp_path, capsys):
    store = CheckpointStore(project_root=tmp_path)
    store.save_checkpoint("s1", _checkpoint("task-1", "in_progress"))
    store.save_checkpoint("s2", _checkpoint("task-1", "completed"))

    assert _run_report(_ctx(tmp_path, session_id="s1")) == 0

    output = capsys.readouterr().out
    assert "`s1`" in output
    assert "`s2`" not in output
