"""Auto-checkpoint hook for subagent dispatch/return (#1743).

Covers the Python helper ``hooks/1-generic/lib/hook_subagent_checkpoint.py``
and the shell hook ``hooks/1-generic/subagent-checkpoint.sh``.

Contract:
- PostToolUse for Agent/Task/subagent writes one in_progress checkpoint.
- SubagentStop writes one completed/failed checkpoint with truncated report.
- Both share the same task_id when a dispatch mapping exists.
- Unknown/malformed payloads fail open (no crash, no write).
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.checkpoint import CheckpointStore  # noqa: E402

_BASH = shutil.which("bash") or "bash"
_HOOK_SH = _REPO_ROOT / "hooks" / "1-generic" / "subagent-checkpoint.sh"
_HELPER = _REPO_ROOT / "hooks" / "1-generic" / "lib" / "hook_subagent_checkpoint.py"

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


def _load_helper():
    spec = importlib.util.spec_from_file_location("hook_subagent_checkpoint", _HELPER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # dataclasses (used by lib modules) expect the module in sys.modules during
    # decoration; keep the helper importable the same way production does.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run_hook(payload: dict, cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("AM_PROJECT_DIR", None)
    env["AM_PROJECT_DIR"] = str(cwd)
    return subprocess.run(
        [_BASH, str(_HOOK_SH)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        timeout=60,
    )


def _store(root: Path) -> CheckpointStore:
    return CheckpointStore(project_root=root, agent_meta_root=_REPO_ROOT)


def test_parse_payload_defensive():
    mod = _load_helper()
    assert mod.parse_payload("") == {}
    assert mod.parse_payload("{") == {}
    assert mod.parse_payload("[]") == {}
    assert mod.parse_payload('{"a": 1}') == {"a": 1}


def test_dispatch_posttooluse_writes_in_progress(tmp_path):
    mod = _load_helper()
    payload = {
        "hook_event_name": "PostToolUse",
        "session_id": "sess-1",
        "tool_name": "Agent",
        "tool_use_id": "toolu_123",
        "tool_input": {"subagent_type": "developer", "description": "Fix the bug"},
    }
    action = mod.handle_payload(tmp_path, payload)
    assert action == "posttooluse"

    session = _store(tmp_path).load_session("sess-1")
    assert session is not None
    cps = session["checkpoints"]
    assert len(cps) == 1
    cp = cps[0]
    assert cp["status"] == "in_progress"
    assert cp["agent"] == "developer"
    assert cp["task_description"] == "Fix the bug"
    assert cp["task_id"] == "dispatch-toolu_123"


def test_subagent_stop_shares_task_id_and_writes_completed(tmp_path):
    mod = _load_helper()
    dispatch = {
        "hook_event_name": "PostToolUse",
        "session_id": "sess-2",
        "tool_name": "Task",
        "tool_use_id": "toolu_abc",
        "tool_input": {"subagent_type": "tester", "description": "Run tests"},
    }
    stop = {
        "hook_event_name": "SubagentStop",
        "session_id": "sess-2",
        "agent_id": "agent-7",
        "agent_type": "tester",
        "last_assistant_message": "STATUS: done\nAll green.",
    }
    assert mod.handle_payload(tmp_path, dispatch) == "posttooluse"
    assert mod.handle_payload(tmp_path, stop) == "subagentstop"

    session = _store(tmp_path).load_session("sess-2")
    cps = session["checkpoints"]
    assert len(cps) == 2
    assert cps[0]["status"] == "in_progress"
    assert cps[1]["status"] == "completed"
    assert cps[0]["task_id"] == "dispatch-toolu_abc"
    assert cps[1]["task_id"] == "dispatch-toolu_abc"
    assert cps[1]["agent"] == "tester"
    assert "All green" in (cps[1]["status_summary"] or "")


def test_subagent_stop_failed_status_maps_to_failed(tmp_path):
    mod = _load_helper()
    mod.handle_payload(
        tmp_path,
        {
            "hook_event_name": "PostToolUse",
            "session_id": "sess-3",
            "tool_name": "Agent",
            "tool_use_id": "toolu_fail",
            "tool_input": {"subagent_type": "developer", "description": "Do thing"},
        },
    )
    mod.handle_payload(
        tmp_path,
        {
            "hook_event_name": "SubagentStop",
            "session_id": "sess-3",
            "agent_id": "agent-9",
            "agent_type": "developer",
            "last_assistant_message": "STATUS: failed\nCould not build.",
        },
    )
    cps = _store(tmp_path).load_session("sess-3")["checkpoints"]
    assert cps[1]["status"] == "failed"
    assert cps[1]["task_id"] == cps[0]["task_id"]


def test_subagent_stop_without_mapping_falls_back(tmp_path):
    mod = _load_helper()
    payload = {
        "hook_event_name": "SubagentStop",
        "session_id": "sess-4",
        "agent_id": "agent-x",
        "agent_type": "reviewer",
        "last_assistant_message": "STATUS: done",
    }
    assert mod.handle_payload(tmp_path, payload) == "subagentstop"
    cps = _store(tmp_path).load_session("sess-4")["checkpoints"]
    assert len(cps) == 1
    assert cps[0]["task_id"] == "dispatch-agent-x"
    assert cps[0]["status"] == "completed"


def test_non_dispatch_posttooluse_is_ignored(tmp_path):
    mod = _load_helper()
    payload = {
        "hook_event_name": "PostToolUse",
        "session_id": "sess-5",
        "tool_name": "Bash",
        "tool_use_id": "toolu_bash",
        "tool_input": {"command": "echo hi"},
    }
    assert mod.handle_payload(tmp_path, payload) is None
    assert _store(tmp_path).load_session("sess-5") is None


def test_missing_fields_fail_open(tmp_path):
    mod = _load_helper()
    # Should not raise.
    assert mod.handle_payload(tmp_path, {}) is None
    assert mod.handle_payload(tmp_path, {"hook_event_name": "PostToolUse"}) is None
    assert mod.handle_payload(tmp_path, {"hook_event_name": "SubagentStop"}) == "subagentstop"


def test_shell_hook_posttooluse_writes_checkpoint(tmp_path):
    (tmp_path / ".meta-config").mkdir(parents=True)
    payload = {
        "hook_event_name": "PostToolUse",
        "session_id": "sess-sh",
        "tool_name": "Agent",
        "tool_use_id": "toolu_sh",
        "cwd": str(tmp_path),
        "tool_input": {"subagent_type": "developer", "description": "Shell hook test"},
    }
    result = _run_hook(payload, tmp_path)
    assert result.returncode == 0, result.stderr
    session = _store(tmp_path).load_session("sess-sh")
    assert session is not None
    assert session["checkpoints"][0]["status"] == "in_progress"


def test_shell_hook_ignores_non_dispatch_tool(tmp_path):
    (tmp_path / ".meta-config").mkdir(parents=True)
    payload = {
        "hook_event_name": "PostToolUse",
        "session_id": "sess-no",
        "tool_name": "Bash",
        "tool_use_id": "toolu_no",
        "cwd": str(tmp_path),
        "tool_input": {"command": "echo hi"},
    }
    result = _run_hook(payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert _store(tmp_path).load_session("sess-no") is None
