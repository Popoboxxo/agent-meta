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
import multiprocessing
import os
import sys
import time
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
    truncated = safe_scope_id("a" * 100)
    assert len(truncated) == 64
    assert truncated != "a" * 64
    assert safe_scope_id("b" * 100) != truncated
    assert safe_scope_id("a" * 64) == "a" * 64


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


def test_merge_without_scope_warns_via_logger_when_log_is_none(tmp_path, caplog):
    caplog.set_level(logging.WARNING)
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1")],
        progress_root=tmp_path,
    ) == 0
    assert any("progress: no scope" in message for message in caplog.messages)


def test_newer_schema_refuses_write_and_keeps_file(tmp_path, caplog):
    target = _store(tmp_path)
    target.parent.mkdir(parents=True)
    payload = {
        "schema_version": 2,
        "scope_id": "s1",
        "updated_at": "2026-12-09T10:00:00+00:00",
        "brand_new_field": {"nested": True},
        "events": {
            "p#task-1": {"task_id": "task-1", "plan_id": "p", "percent": 40},
        },
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    before = target.read_bytes()

    caplog.set_level(logging.WARNING)
    events = read_progress(tmp_path, scope_id="s1", progress_root=tmp_path)
    assert [(event.task_id, event.percent) for event in events] == [("task-1", 40)]
    assert any("progress: schema_version" in message for message in caplog.messages)

    log = _Log()
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1", percent=90)],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 0
    assert "progress: schema_version" in log.warnings
    assert target.read_bytes() == before


def test_missing_schema_version_is_one(tmp_path):
    target = _store(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text(
        json.dumps({"events": {"task-1": {"task_id": "task-1"}}}), encoding="utf-8"
    )

    log = _Log()
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-2")],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 1
    envelope = json.loads(target.read_text(encoding="utf-8"))
    assert envelope["schema_version"] == 1
    assert set(envelope["events"]) == {"task-1", "task-2"}

    target.write_text(json.dumps({"schema_version": "2", "events": {}}), encoding="utf-8")
    before = target.read_bytes()
    log = _Log()
    assert progress.merge_progress(
        tmp_path, [ProgressEvent(task_id="task-3")],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 0
    assert "progress: schema_version" in log.warnings
    assert target.read_bytes() == before


def test_read_aggregates_by_parsed_ts_and_filename_tiebreak(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()

    def _write(name, events):
        envelope = {"schema_version": 1, "scope_id": name, "events": events}
        (runs / name).write_text(json.dumps(envelope), encoding="utf-8")

    _write("older.json", {
        "task-1": {"task_id": "task-1", "ts": "2026-12-09T10:00:00Z", "percent": 10},
    })
    _write("newer.json", {
        "task-1": {"task_id": "task-1", "ts": "2026-12-09T11:00:00+00:00", "percent": 90},
    })

    events = read_progress(tmp_path, progress_root=tmp_path)
    assert [(event.task_id, event.percent) for event in events] == [("task-1", 90)]

    _write("a.json", {
        "task-2": {"task_id": "task-2", "ts": "2026-12-09T10:00:00+00:00", "percent": 20},
    })
    _write("b.json", {
        "task-2": {"task_id": "task-2", "ts": "2026-12-09T10:00:00+00:00", "percent": 80},
    })
    events = read_progress(tmp_path, progress_root=tmp_path)
    assert {event.task_id: event.percent for event in events}["task-2"] == 80
    assert [event.task_id for event in events] == ["task-1", "task-2"]


def test_merge_normalizes_status_and_skips_empty_task_id(tmp_path):
    log = _Log()
    written = progress.merge_progress(
        tmp_path,
        [
            ProgressEvent(task_id="task-1", status="bogus"),
            ProgressEvent(task_id="", status="done"),
        ],
        scope_id="s1", progress_root=tmp_path, log=log,
    )
    assert written == 1
    assert any("status-unknown" in message for message in log.warnings)
    envelope = json.loads(_store(tmp_path).read_text(encoding="utf-8"))
    assert list(envelope["events"]) == ["task-1"]
    assert envelope["events"]["task-1"]["status"] == "running"


# --------------------------------------------------------------------------
# Part 3: O_EXCL lock, concurrency and symlink containment (AC-1357.16/19).
# --------------------------------------------------------------------------

LOCK_STALE_SECONDS = 30


def _lock_path(tmp_path, scope="s1"):
    return tmp_path / "runs" / (scope + ".json.lock")


def _seed_store(tmp_path, scope="s1"):
    assert merge_progress(
        tmp_path, [ProgressEvent(task_id="task-0", percent=5)],
        scope_id=scope, progress_root=tmp_path, log=_Log(),
    ) == 1
    return _store(tmp_path, scope)


def test_lock_timeout_writes_nothing(tmp_path):
    target = _seed_store(tmp_path)
    before = target.read_bytes()
    lock = _lock_path(tmp_path)
    lock.write_text("held", encoding="utf-8")
    try:
        log = _Log()
        assert merge_progress(
            tmp_path, [ProgressEvent(task_id="task-1", percent=90)],
            scope_id="s1", progress_root=tmp_path, log=log,
        ) == 0
        assert "progress: lock timeout" in log.warnings
        assert target.read_bytes() == before
        assert lock.exists()
    finally:
        lock.unlink()


def test_stale_lock_is_removed_after_restat(tmp_path):
    lock = _lock_path(tmp_path)
    lock.parent.mkdir(parents=True)
    lock.write_text("stale", encoding="utf-8")
    old = time.time() - (LOCK_STALE_SECONDS + 30)
    os.utime(lock, (old, old))

    log = _Log()
    assert merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1", percent=42)],
        scope_id="s1", progress_root=tmp_path, log=log,
    ) == 1
    assert not lock.exists()
    assert "progress: lock timeout" not in log.warnings
    envelope = json.loads(_store(tmp_path).read_text(encoding="utf-8"))
    assert envelope["events"]["task-1"]["percent"] == 42


def test_lock_is_held_during_write_and_removed_after(tmp_path, monkeypatch):
    held_during_write = []
    real_write_atomic = progress.write_atomic

    def _observe(path, content, *args, **kwargs):
        path = Path(path)
        held_during_write.append((path.parent / (path.name + ".lock")).exists())
        return real_write_atomic(path, content, *args, **kwargs)

    monkeypatch.setattr(progress, "write_atomic", _observe)
    assert merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1")],
        scope_id="s1", progress_root=tmp_path, log=_Log(),
    ) == 1
    assert held_during_write == [True]
    assert not _lock_path(tmp_path).exists()


def _merge_worker(project_root, task_id, barrier):
    barrier.wait(timeout=10)
    merge_progress(
        Path(project_root),
        [ProgressEvent(task_id=task_id, percent=50)],
        scope_id="s1",
        progress_root=Path(project_root),
        log=_Log(),
    )


def test_two_processes_do_not_lose_updates(tmp_path):
    ctx = multiprocessing.get_context("fork")
    barrier = ctx.Barrier(2)
    processes = [
        ctx.Process(target=_merge_worker, args=(str(tmp_path), task_id, barrier))
        for task_id in ("task-a", "task-b")
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=30)
        assert process.exitcode == 0

    envelope = json.loads(_store(tmp_path).read_text(encoding="utf-8"))
    assert {"task-a", "task-b"} <= set(envelope["events"])


def test_symlink_escape_is_refused(tmp_path):
    root = tmp_path / "progress"
    runs = root / "runs"
    runs.mkdir(parents=True)
    outside = tmp_path / "outside.json"
    outside.write_text("untouched", encoding="utf-8")
    (runs / "s1.json").symlink_to(outside)

    log = _Log()
    assert merge_progress(
        tmp_path, [ProgressEvent(task_id="task-1", percent=99)],
        scope_id="s1", progress_root=root, log=log,
    ) == 0
    assert "progress: target outside progress dir" in log.warnings
    assert outside.read_text(encoding="utf-8") == "untouched"
