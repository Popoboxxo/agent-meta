"""IC-3: store paths, scope identifiers and the base snapshot merge/read.

Part 1 pins AC-1357.17 on the library side: a scope id can never escape
``runs/``, ``progress_root`` bypasses path resolution, and the progress
directory honours the project's ``progress.dir`` block. There is no default
bucket: an empty scope stays ``None``.

Part 2 pins AC-1357.3/AC-1357.4: the map envelope keeps the last value per key,
a corrupt store is tolerated (read) and overwritten (merge), only
``<progress.dir>/runs/*.json`` is ever written, and a missing scope warns
without writing.
"""
from __future__ import annotations

import json
import logging
import sys
from dataclasses import replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lib.progress as progress  # noqa: E402
from lib.progress import (  # noqa: E402
    ProgressEvent,
    merge_progress,
    read_progress,
    resolve_scope_id,
    safe_scope_id,
    scope_file,
)


class _Log:
    """Minimal log stand-in: records warnings, ignores everything else."""

    def __init__(self):
        self.warnings = []

    def warning(self, message):
        self.warnings.append(message)


def _store(tmp_path, scope="s1"):
    return tmp_path / "runs" / (scope + ".json")


def test_safe_scope_id_blocks_traversal(tmp_path):
    for raw in ("../../etc/passwd", "..", "a/b", "a\\b"):
        scope = safe_scope_id(raw)
        assert "/" not in scope
        assert "\\" not in scope
        assert ".." not in scope
        target = scope_file(tmp_path, raw, progress_root=tmp_path)
        assert target.parent == tmp_path / "runs"
        assert target.suffix == ".json"


def test_safe_scope_id_empty_and_length():
    assert safe_scope_id("") == "unnamed"
    assert safe_scope_id("a" * 100) == "a" * 64


def test_resolve_scope_id_precedence():
    assert resolve_scope_id(session_id="s1", plan_id="p1") == "s1"
    assert resolve_scope_id(session_id="", plan_id="p1") == "p1"
    assert resolve_scope_id(session_id=None, plan_id=None) is None
    assert resolve_scope_id(session_id="", plan_id="") is None


def test_scope_file_uses_runs_and_progress_root_bypass(tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("progress_dir must not be called with progress_root")

    monkeypatch.setattr(progress, "progress_dir", _boom)
    target = scope_file(tmp_path, "../escape", progress_root=tmp_path)
    assert target == tmp_path / "runs" / "escape.json"


def test_progress_dir_reads_project_progress_block(tmp_path):
    config = {"progress": {"dir": "state/progress"}}
    assert progress.progress_dir(tmp_path, config) == tmp_path / "state" / "progress"
    assert progress.progress_dir(tmp_path, {}) == tmp_path / ".meta-viz" / "progress"


def test_merge_roundtrip_last_value_wins(tmp_path):
    log = _Log()
    event = ProgressEvent(task_id="task-1", plan_id="p", percent=10)
    assert progress.merge_progress(
        tmp_path, [event], scope_id="s1", progress_root=tmp_path, log=log
    ) == 1
    assert progress.merge_progress(
        tmp_path, [event], scope_id="s1", progress_root=tmp_path, log=log
    ) == 1
    assert progress.merge_progress(
        tmp_path, [replace(event, percent=75)],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 1

    files = list((tmp_path / "runs").glob("*.json"))
    assert files == [_store(tmp_path)]
    envelope = json.loads(files[0].read_text(encoding="utf-8"))
    assert envelope["schema_version"] == 1
    assert envelope["scope_id"] == "s1"
    assert envelope["updated_at"]
    assert list(envelope["events"]) == ["p#task-1"]
    assert envelope["events"]["p#task-1"]["percent"] == 75
    assert log.warnings == []


def test_corrupt_store_is_tolerated_and_overwritten(tmp_path, caplog):
    target = _store(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text("{not json", encoding="utf-8")

    caplog.set_level(logging.WARNING)
    assert read_progress(tmp_path, scope_id="s1", progress_root=tmp_path) == []
    assert any(
        "progress: unreadable store" in message for message in caplog.messages
    )

    log = _Log()
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1")],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 1
    assert "progress: unreadable store" in log.warnings
    envelope = json.loads(target.read_text(encoding="utf-8"))
    assert "task-1" in envelope["events"]


def test_merge_only_writes_runs_files(tmp_path, monkeypatch):
    written = []
    real_write_atomic = progress.write_atomic

    def _record(path, content, *args, **kwargs):
        written.append(Path(path))
        return real_write_atomic(path, content, *args, **kwargs)

    monkeypatch.setattr(progress, "write_atomic", _record)
    progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1")],
        scope_id="s1", progress_root=tmp_path, log=_Log(),
    )

    assert written == [_store(tmp_path)]
    assert all(path.parent == tmp_path / "runs" for path in written)
    assert not any(path.name in {"current.md", "events.jsonl"} for path in written)
    assert not any("checkpoints" in path.parts for path in written)
    assert sorted(path.name for path in (tmp_path / "runs").iterdir()) == ["s1.json"]
    assert not list(tmp_path.rglob("*.lock"))


def test_merge_returns_written_event_count(tmp_path):
    log = _Log()
    two = [ProgressEvent(task_id="task-1"), ProgressEvent(task_id="task-2")]
    assert progress.merge_progress(
        tmp_path, two, scope_id="s1", progress_root=tmp_path, log=log
    ) == 2
    assert progress.merge_progress(
        tmp_path, [], scope_id="s1", progress_root=tmp_path, log=log
    ) == 0


def test_merge_without_scope_warns_and_writes_nothing(tmp_path):
    log = _Log()
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1")],
        progress_root=tmp_path, log=log,
    ) == 0
    assert "progress: no scope" in log.warnings
    assert not (tmp_path / "runs").exists()
