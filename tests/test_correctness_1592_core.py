"""Regression tests for issue #1592 correctness cluster (WP4: C11-C14, C16-C18, C28-C30).

Each test is a negative test pinning one hardened fail-soft/fail-closed path.
Run: python3 -m pytest tests/test_correctness_1592_core.py -q
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import lib.progress as progress  # noqa: E402
from lib import artifact_migration, conventions, meta_optimizer, standalone, viz  # noqa: E402
from lib.orchestration import (  # noqa: E402
    BarrierEntry,
    FanoutPlan,
    FanoutTask,
    execute_plan,
)
from lib.progress import ProgressEvent  # noqa: E402
from lib.progress_view import _time_text, render_checkpoint_progress  # noqa: E402
from lib.runtime import SubagentBarrierRuntime, SubagentTask  # noqa: E402


class _Log:
    def __init__(self) -> None:
        self.warnings: list[str] = []

    def warning(self, message: str) -> None:
        self.warnings.append(message)


def _load_viz_report():
    spec = importlib.util.spec_from_file_location(
        "viz_report_correctness_1592", _SCRIPTS / "viz-report.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


# --- C11: missing dispatcher entries must fail closed ----------------------------


def test_c11_missing_dispatcher_entries_are_fail_closed():
    plan = FanoutPlan(
        kind="fanout",
        tasks=(
            FanoutTask(task_id="t1", target_agent="developer", prompt="do t1"),
            FanoutTask(task_id="t2", target_agent="tester", prompt="do t2"),
        ),
    )

    class EmptyDispatcher:
        def dispatch(self, tasks):
            return []

    result = execute_plan(plan, EmptyDispatcher())
    assert result.status == "failed"


# --- C12: lock acquisition OSError must not escape merge_progress ----------------


def test_c12_merge_progress_handles_lock_oserror(tmp_path, monkeypatch):
    def _deny_open(*_args, **_kwargs):
        raise PermissionError("lock denied")

    monkeypatch.setattr(progress.os, "open", _deny_open)
    log = _Log()
    written = progress.merge_progress(
        tmp_path,
        [ProgressEvent(task_id="task-1")],
        scope_id="s1",
        progress_root=tmp_path,
        log=log,
    )
    assert written == 0
    assert any("progress: lock timeout" in message for message in log.warnings)


# --- C13: invalid field values are normalized before persistence -----------------


def test_c13_merge_persists_only_normalized_fields(tmp_path):
    log = _Log()
    event = ProgressEvent(
        task_id="task-1",
        title="x" * (progress.MAX_FIELD_CHARS + 50),
        percent=150,
        artifacts=tuple(f"a{i}" for i in range(progress.MAX_ARTIFACTS + 5)),
    )
    assert progress.merge_progress(
        tmp_path, [event], scope_id="s1", progress_root=tmp_path, log=log
    ) == 1
    assert any("field-too-long" in message for message in log.warnings)
    assert any("percent-out-of-range" in message for message in log.warnings)

    envelope = json.loads((tmp_path / "runs" / "s1.json").read_text(encoding="utf-8"))
    stored = envelope["events"]["task-1"]
    assert len(stored["title"]) == progress.MAX_FIELD_CHARS
    assert stored["percent"] == 100
    assert len(stored["artifacts"]) == progress.MAX_ARTIFACTS


# --- C14: corrupt timestamps render as a dash, never raise -----------------------


def test_c14_corrupt_timestamp_renders_dash(tmp_path):
    assert _time_text(float("nan")) == "—"
    assert _time_text(1e20) == "—"

    checkpoints = tmp_path / ".meta-viz" / "checkpoints"
    checkpoints.mkdir(parents=True)
    raw = (
        '{"session_id": "s1", "updated_at": '
        + ("9" * 400)
        + ', "checkpoints": [{"task_id": "task-1", "agent": "developer", '
        '"task_description": "x", "status": "completed", "timestamp": 100.0}]}'
    )
    (checkpoints / "s1.json").write_text(raw, encoding="utf-8")

    output = render_checkpoint_progress(tmp_path)
    assert "## Checkpoint sessions" in output
    assert "—" in output


# --- C16: global timeout is a hard bound on execute() ----------------------------


def test_c16_global_timeout_bounds_wall_clock_time():
    runtime = SubagentBarrierRuntime(max_workers=2)

    def _slow():
        time.sleep(0.5)
        return "late"

    started = time.perf_counter()
    result = runtime.execute(
        [SubagentTask(task_id="t1", subagent_type="developer", prompt="p", func=_slow)],
        global_timeout=0.1,
    )
    elapsed = time.perf_counter() - started

    assert result.status == "timeout"
    assert elapsed < 0.35


# --- C17: standalone render survives invalid conventions presets -----------------


def test_c17_standalone_render_does_not_crash_on_invalid_conventions(
    monkeypatch, capsys
):
    def _raise(_config, _root):
        raise ValueError("conventions domain 'release': applies_to_roles invalid")

    # Issue #1593: standalone.py now hoists `resolve_conventions` to module
    # level, so `render_standalone_agent` resolves the name through
    # lib.standalone's namespace. Patch the consumer module attribute.
    monkeypatch.setattr(standalone, "resolve_conventions", _raise)
    output = standalone.render_standalone_agent("git", _REPO_ROOT)

    assert "Standalone Persona" in output
    assert "conventions:" in capsys.readouterr().err


# --- C18: read_events skips valid non-object JSON lines --------------------------


def test_c18_read_events_skips_non_object_json_events(tmp_path):
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    (viz_dir / "events.jsonl").write_text(
        "123\n[1]\n"
        '{"ts": "2026-01-01T00:00:00+00:00", "event": "agent_start", "agent": "a"}\n',
        encoding="utf-8",
    )

    events = viz.read_events(
        tmp_path, since=datetime(2020, 1, 1, tzinfo=timezone.utc)
    )
    assert [event.get("agent") for event in events] == ["a"]


# --- C28: viz-report skips events with invalid ts --------------------------------


def test_c28_viz_report_skips_invalid_timestamp_events():
    mod = _load_viz_report()
    now = datetime.now(timezone.utc).isoformat()
    events = [
        {"ts": "not-a-timestamp", "event": "agent_start", "agent": "bad"},
        {"ts": now, "event": "agent_start", "agent": "good"},
    ]

    state = mod.build_session_state(events)

    assert "good" in state["agents"]
    assert "bad" not in state["agents"]


# --- C29: artifact migration honours 4-space indentation -------------------------


def test_c29_merge_assignments_derives_indentation_from_file():
    text = (
        "artifact-locations:\n"
        "    enabled: true\n"
        "    classes:\n"
        "        docs:\n"
        "            path: docs\n"
        "repo_containment:\n"
        "    tmp-sink:\n"
        "        path: .tmp-4\n"
    )
    merged = artifact_migration._merge_assignments(
        text, [(("artifact-locations", "classes", "scratch", "path"), ".tmp-4")]
    )

    assert merged.count("classes:") == 1
    doc = yaml.safe_load(merged)
    assert doc["artifact-locations"]["enabled"] is True
    assert doc["artifact-locations"]["classes"]["docs"]["path"] == "docs"
    assert doc["artifact-locations"]["classes"]["scratch"]["path"] == ".tmp-4"


# --- C30: key span removal continues across blank/comment lines ------------------


def test_c30_remove_keys_removes_block_scalar_across_blank_line():
    text = (
        "variables:\n"
        "  UNUSED: |\n"
        "    first line\n"
        "    # comment inside block\n"
        "\n"
        "    second after blank\n"
        "  KEEP: value\n"
    )
    after, _removed = meta_optimizer._remove_keys(text, ["variables.UNUSED"])

    assert "first line" not in after
    assert "# comment inside block" not in after
    assert "second after blank" not in after
    assert yaml.safe_load(after) == {"variables": {"KEEP": "value"}}
