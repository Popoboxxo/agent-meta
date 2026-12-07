"""viz event writers (#1267) — shared writer, normalizer, hook, CLI and consumer.

Spec: docs/specs/2026-12-07-viz-event-writers-spec.md (APPROVED 2026-12-07)
Plan: docs/plans/2026-12-07-viz-event-writers-pr-a-plan.md (PR-A, Tasks 1-5)

Run: python3 -m pytest tests/test_viz_event_writers.py -q
"""
from __future__ import annotations

import importlib.util
import json
import multiprocessing
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from lib import viz
from lib.viz import append_event, normalize_event, write_event

_REPO_ROOT = Path(__file__).resolve().parents[1]
_VIZ_LOGGER = _REPO_ROOT / "scripts" / "viz-logger.py"

_SPEC = importlib.util.spec_from_file_location("viz_logger", _VIZ_LOGGER)
viz_logger = importlib.util.module_from_spec(_SPEC)
assert _SPEC is not None and _SPEC.loader is not None
_SPEC.loader.exec_module(viz_logger)

_HOOK = _REPO_ROOT / "hooks" / "1-generic" / "lib" / "hook_gate_viz_log.py"
_VIZ_REPORT = _REPO_ROOT / "scripts" / "viz-report.py"

_T1 = "2026-01-01T00:00:00+00:00"
_T2 = "2026-01-01T00:01:00+00:00"
_T3 = "2026-01-01T00:02:00+00:00"


def _load_viz_report():
    spec = importlib.util.spec_from_file_location("viz_report", _VIZ_REPORT)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _session_events(trailing: dict) -> list[dict]:
    # The trailing line is what exposes P1: every event with a ts used to
    # overwrite session_end, so a config line after the last agent event
    # stretched the window. Order: start, end, config.
    return [
        {"ts": _T1, "event": "agent_start", "agent": "a"},
        {"ts": _T2, "event": "agent_end", "agent": "a", "status": "success"},
        trailing,
    ]


def _load_hook_module():
    spec = importlib.util.spec_from_file_location("hook_gate_viz_log", _HOOK)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _flag_value(cmd: list[str], flag: str) -> str:
    return cmd[cmd.index(flag) + 1]


def _read_events(root: Path) -> list[dict]:
    lines = (root / ".meta-viz" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def _run_viz_logger(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_VIZ_LOGGER), *args],
        capture_output=True,
        text=True,
        timeout=120,
    )


# ---------------------------------------------------------------------------
# A1 — shared writer and normalizer (Task 1)
# ---------------------------------------------------------------------------


def test_a1_append_event_writes_one_line(tmp_path):
    assert append_event(tmp_path, {"event": "agent_start", "agent": "tester"}) is True

    events = _read_events(tmp_path)
    assert len(events) == 1
    assert events[0]["event"] == "agent_start"
    assert events[0]["agent"] == "tester"
    assert events[0]["ts"]


def test_a1_append_event_keeps_given_ts(tmp_path):
    ts = "2026-01-01T00:00:00+00:00"
    assert append_event(tmp_path, {"ts": ts, "event": "agent_start", "agent": "tester"}) is True

    assert _read_events(tmp_path)[0]["ts"] == ts


def test_a1_append_event_failure_returns_false(tmp_path, capsys):
    (tmp_path / ".meta-viz").write_text("not a directory", encoding="utf-8")

    assert append_event(tmp_path, {"event": "agent_start", "agent": "tester"}) is False
    assert "Warnung: Konnte Event nicht schreiben" in capsys.readouterr().err


def test_a1_normalize_event_config_watcher_line():
    ts = "2026-01-01T00:00:00+00:00"

    assert normalize_event({
        "ts": ts,
        "type": "config-modified",
        "path": ".meta-config/project.yaml",
    }) == {
        "ts": ts,
        "event": "config_change",
        "agent": "admin-server",
        "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"},
    }


def test_a1_normalize_event_conforming_passthrough():
    event = {"ts": "2026-01-01T00:00:00+00:00", "event": "agent_start", "agent": "tester"}

    assert normalize_event(event) == event


def test_a1_normalize_event_unknown_keeps_keys():
    normalized = normalize_event({"ts": "2026-01-01T00:00:00+00:00", "foo": "bar"})

    assert normalized["foo"] == "bar"
    assert normalized["event"] == ""


def test_a1_write_event_delegates(tmp_path, monkeypatch):
    calls = []

    def recorder(project_root, event, *, session_id=None, log=None):
        calls.append((project_root, event, session_id, log))
        return True

    monkeypatch.setattr(viz, "append_event", recorder)

    write_event(tmp_path, {"event": "x"}, session_id="s1")

    assert calls == [(tmp_path, {"event": "x"}, "s1", None)]


# ---------------------------------------------------------------------------
# A2 — viz-logger facade and append CLI (Task 2)
# ---------------------------------------------------------------------------


def test_a2_write_event_safe_delegates(monkeypatch):
    calls = []

    def recorder(project_root, event, *, session_id=None, log=None):
        calls.append((project_root, event))
        return True

    monkeypatch.setattr(viz_logger, "append_event", recorder)

    viz_logger.write_event_safe({"event": "agent_start"})

    assert calls == [(viz_logger.PROJECT_ROOT, {"event": "agent_start"})]


def test_a2_append_event_cli_writes_one_line(tmp_path):
    result = _run_viz_logger(
        "--append-event", "--root", str(tmp_path),
        "--event", "tool_call", "--agent", "tester", "--provider", "Claude",
        "--tool", "Bash",
    )

    assert result.returncode == 0, result.stderr
    events = _read_events(tmp_path)
    assert len(events) == 1
    assert events[0]["event"] == "tool_call"
    assert events[0]["tool"] == "Bash"


def test_a2_append_event_cli_fail_open(tmp_path):
    root = tmp_path / "not-a-directory"
    root.write_text("x", encoding="utf-8")

    result = _run_viz_logger(
        "--append-event", "--root", str(root),
        "--event", "tool_call", "--agent", "tester",
    )

    assert result.returncode == 0
    assert "Warnung:" in result.stderr
    assert "Traceback" not in result.stderr


# ---------------------------------------------------------------------------
# A3 — hook delegates to the append CLI (Task 3)
# ---------------------------------------------------------------------------


def test_a3_hook_delegates_with_explicit_root(tmp_path, monkeypatch):
    hook = _load_hook_module()
    script = tmp_path / "scripts" / "viz-logger.py"
    script.parent.mkdir()
    script.write_text("", encoding="utf-8")
    monkeypatch.setenv("SOC_AGENT_META_ROOT", str(tmp_path))
    monkeypatch.setenv("AM_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("AGENT_NAME", "tester")
    monkeypatch.setenv("AGENT_PROVIDER", "Claude")

    calls = []

    def recorder(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(hook.subprocess, "run", recorder)

    result = hook.main([], json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))

    assert result == 0
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd[0] == sys.executable
    assert _flag_value(cmd, "--root") == str(tmp_path)
    assert _flag_value(cmd, "--event") == "tool_call"
    assert _flag_value(cmd, "--tool") == "Bash"
    assert _flag_value(cmd, "--payload") == '{"command_preview": "ls"}'
    assert kwargs["timeout"] == 5


def test_a3_hook_fail_open_without_script(tmp_path, monkeypatch):
    hook = _load_hook_module()
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SOC_AGENT_META_ROOT", raising=False)
    monkeypatch.delenv("AM_PROJECT_DIR", raising=False)
    monkeypatch.setattr(hook, "_find_append_script", lambda: None)
    calls = []
    monkeypatch.setattr(hook.subprocess, "run", lambda *args, **kwargs: calls.append(args))

    result = hook.main([], json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))

    assert result == 0
    assert calls == []
    assert not (tmp_path / ".meta-viz").exists()


# ---------------------------------------------------------------------------
# A5 — consumer normalizes and shows config_change (Task 5)
# ---------------------------------------------------------------------------


def test_a5_config_change_is_not_in_session_window():
    mod = _load_viz_report()
    events = _session_events({
        "ts": _T3,
        "event": "config_change",
        "agent": "admin-server",
        "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"},
    })

    state = mod.build_session_state(events, user_window=True)

    assert state["session_start"] == datetime.fromisoformat(_T1)
    assert state["session_end"] == datetime.fromisoformat(_T2)
    assert state["duration_sec"] == 60.0
    assert state["agents"]["a"]["ended_at"] == datetime.fromisoformat(_T2)


def test_a5_legacy_config_line_does_not_move_window():
    mod = _load_viz_report()
    events = _session_events({
        "ts": _T3,
        "type": "config-modified",
        "path": ".meta-config/project.yaml",
    })

    state = mod.build_session_state(events, user_window=True)

    assert state["session_start"] == datetime.fromisoformat(_T1)
    assert state["session_end"] == datetime.fromisoformat(_T2)
    assert state["duration_sec"] == 60.0


def test_a5_config_change_has_timeline_entry():
    mod = _load_viz_report()
    events = _session_events({
        "ts": _T3,
        "event": "config_change",
        "agent": "admin-server",
        "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"},
    })

    timeline = mod.build_session_state(events, user_window=True)["timeline"]

    entries = [entry for entry in timeline if entry["icon"] == "⚙"]
    assert len(entries) == 1
    assert "config-modified" in entries[0]["msg"]
    assert ".meta-config/project.yaml" in entries[0]["msg"]


# ---------------------------------------------------------------------------
# B1 — stale lockfile expiry (PR-B, Task 1)
# ---------------------------------------------------------------------------


def test_b1_stale_lock_is_expired(tmp_path):
    (tmp_path / ".meta-viz").mkdir()
    lock = tmp_path / ".meta-viz" / "events.lock"
    lock.write_text("", encoding="utf-8")
    stale = time.time() - 60
    os.utime(lock, (stale, stale))

    assert append_event(tmp_path, {"event": "agent_start", "agent": "a"}) is True

    events = _read_events(tmp_path)
    assert len(events) == 1
    assert not lock.exists()


# ---------------------------------------------------------------------------
# B2 — lock-free O_APPEND fallback (PR-B, Task 2)
# ---------------------------------------------------------------------------


def _mp_append_worker(root: str, worker_id: int, count: int) -> None:
    for i in range(count):
        append_event(Path(root), {
            "event": "tool_call",
            "agent": f"w{worker_id}",
            "payload": {"i": i},
        })


def test_b2_fresh_lock_falls_back_to_append(tmp_path, monkeypatch, capsys):
    (tmp_path / ".meta-viz").mkdir()
    lock = tmp_path / ".meta-viz" / "events.lock"
    lock.write_text("", encoding="utf-8")
    monkeypatch.setattr(viz.time, "sleep", lambda seconds: None)

    assert append_event(tmp_path, {"event": "tool_call", "agent": "a"}) is True

    assert len(_read_events(tmp_path)) == 1
    assert lock.exists()
    err_lines = [line for line in capsys.readouterr().err.splitlines() if line]
    assert len(err_lines) == 1
    assert "O_APPEND" in err_lines[0]


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="POSIX O_APPEND atomicity; Windows boundary documented in append_event",
)
def test_b2_multiprocess_appends(tmp_path, monkeypatch):
    monkeypatch.setattr(viz, "_acquire_lock", lambda lockfile: False)
    ctx = multiprocessing.get_context("fork")
    workers = [
        ctx.Process(target=_mp_append_worker, args=(str(tmp_path), worker_id, 25))
        for worker_id in range(4)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=60)
        assert worker.exitcode == 0

    lines = (tmp_path / ".meta-viz" / "events.jsonl").read_text(
        encoding="utf-8").splitlines()
    assert len(lines) == 100
    events = [json.loads(line) for line in lines]
    assert {(ev["agent"], ev["payload"]["i"]) for ev in events} == {
        (f"w{worker_id}", i) for worker_id in range(4) for i in range(25)
    }
    assert not (tmp_path / ".meta-viz" / "events.lock").exists()


# ---------------------------------------------------------------------------
# C1 — legacy log rotation (PR-C, Task 1)
# ---------------------------------------------------------------------------


def test_c1_rotate_moves_oversized_log(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_bytes(b"x" * 100)

    archived = viz.rotate_legacy_event_log(tmp_path, max_bytes=10)

    assert archived is not None
    assert archived.parent == viz_dir / "archive"
    assert archived.name.startswith("events.jsonl.")
    assert not legacy.exists()
    assert archived.read_bytes() == b"x" * 100


def test_c1_rotate_noop_below_cap(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_bytes(b"x" * 5)

    assert viz.rotate_legacy_event_log(tmp_path, max_bytes=10) is None
    assert legacy.read_bytes() == b"x" * 5


def test_c1_rotate_dry_run_writes_nothing(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_bytes(b"x" * 100)

    planned = viz.rotate_legacy_event_log(tmp_path, max_bytes=10, dry_run=True)

    assert planned is not None
    assert planned.parent == viz_dir / "archive"
    assert planned.name.startswith("events.jsonl.")
    assert legacy.read_bytes() == b"x" * 100
    archive = viz_dir / "archive"
    assert not archive.exists() or list(archive.iterdir()) == []


def test_c1_append_event_rotates_first(tmp_path, monkeypatch):
    monkeypatch.setattr(viz, "LEGACY_MAX_BYTES", 10)
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    (viz_dir / "events.jsonl").write_bytes(b"x" * 100)

    assert append_event(tmp_path, {"event": "agent_start", "agent": "tester"}) is True

    archives = list((viz_dir / "archive").glob("events.jsonl.*"))
    assert len(archives) == 1
    assert archives[0].read_bytes() == b"x" * 100
    events = _read_events(tmp_path)
    assert len(events) == 1
    assert events[0]["event"] == "agent_start"


def test_c1_rotate_replace_failure_is_bounded(tmp_path, monkeypatch):
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_bytes(b"x" * 100)
    calls = []

    def failing_replace(src, dst):
        calls.append((src, dst))
        raise OSError("simulated failure")

    monkeypatch.setattr(viz.os, "replace", failing_replace)

    assert viz.rotate_legacy_event_log(tmp_path, max_bytes=10) is None
    assert len(calls) == 2
    assert legacy.read_bytes() == b"x" * 100


# ---------------------------------------------------------------------------
# C2 — archive retention in cleanup (PR-C, Task 2)
# ---------------------------------------------------------------------------


def _age(path: Path, days: int) -> None:
    old = time.time() - days * 86400
    os.utime(path, (old, old))


def test_c2_cleanup_prunes_archive_by_retention(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    archive = viz_dir / "archive"
    archive.mkdir(parents=True)
    archived = archive / "events.jsonl.20260101T000000000000Z"
    archived.write_text("{}\n", encoding="utf-8")
    session_file = viz_dir / "events-deadbeef.jsonl"
    session_file.write_text("{}\n", encoding="utf-8")
    _age(archived, 8)
    _age(session_file, 8)

    viz.cleanup_old_sessions(tmp_path, retention_days=7)

    assert not archived.exists()
    assert not session_file.exists()


def test_c2_cleanup_dry_run_keeps_archive(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    archive = viz_dir / "archive"
    archive.mkdir(parents=True)
    archived = archive / "events.jsonl.20260101T000000000000Z"
    archived.write_text("{}\n", encoding="utf-8")
    session_file = viz_dir / "events-deadbeef.jsonl"
    session_file.write_text("{}\n", encoding="utf-8")
    _age(archived, 8)
    _age(session_file, 8)

    viz.cleanup_old_sessions(tmp_path, retention_days=7, dry_run=True)

    assert archived.exists()
    assert session_file.exists()


def test_c2_cleanup_rotates_oversized_legacy(tmp_path, monkeypatch):
    monkeypatch.setattr(viz, "LEGACY_MAX_BYTES", 10)
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    (viz_dir / "events.jsonl").write_bytes(b"x" * 100)

    viz.cleanup_old_sessions(tmp_path)

    assert len(list((viz_dir / "archive").glob("events.jsonl.*"))) == 1
    legacy = viz_dir / "events.jsonl"
    assert not legacy.exists() or legacy.stat().st_size == 0
