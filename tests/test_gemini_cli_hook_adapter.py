"""Tests for the Gemini CLI hook payload adapter (issue #1430, PR C).

Covers ``hooks/1-generic/gemini-cli-json-adapter.sh``: normalizes the Gemini
CLI tool/event vocabulary to the Claude Code contract the generic hook
scripts parse, exports the adapter-owned project anchor, and passes the
target hook's exit code, stdout and stderr through unchanged.

The adapter map is pinned against the profile source of truth
(``config/ai-providers.yaml`` -> ``Gemini.surface-profiles.gemini-cli
.agent-transform.tool-name-map``), so a profile rename cannot silently leave
the hook scripts speaking a vocabulary the guards block.

Run: python3 -m pytest tests/test_gemini_cli_hook_adapter.py -q
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_ADAPTER_SOURCE = _REPO_ROOT / "hooks" / "1-generic" / "gemini-cli-json-adapter.sh"
_PROVIDERS_CONFIG = _REPO_ROOT / "config" / "ai-providers.yaml"


def _adapter_fixture(tmp_path: Path, target_body: str) -> Path:
    """Copy the adapter next to a fake target hook (SCRIPT_DIR resolves here)."""
    hooks_dir = tmp_path / "hooks"
    hooks_dir.mkdir()
    shutil.copy(_ADAPTER_SOURCE, hooks_dir / _ADAPTER_SOURCE.name)
    (hooks_dir / "target.sh").write_text(target_body, encoding="utf-8")
    return hooks_dir


def _run_adapter(
    hooks_dir: Path,
    payload: str,
    target: str = "target.sh",
    env: dict | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess:
    base_env = dict(os.environ)
    # Hermetic: the anchor tests set these explicitly, everything else must
    # not inherit them from the pytest process.
    for var in ("GEMINI_PROJECT_DIR", "AM_PROJECT_DIR", "PWD"):
        base_env.pop(var, None)
    if env:
        base_env.update(env)
    return subprocess.run(  # noqa: S603
        ["bash", str(hooks_dir / _ADAPTER_SOURCE.name), target],
        input=payload,
        capture_output=True,
        text=True,
        cwd=cwd or hooks_dir,
        env=base_env,
        timeout=SCRIPT_TIMEOUT,
    )


_CAPTURE_TARGET = '#!/bin/bash\ncat > "$ADAPTER_TEST_OUT"\nexit 0\n'


def _capture(tmp_path: Path) -> tuple[str, Path]:
    return _CAPTURE_TARGET, tmp_path / "received.json"


def _received(out_file: Path) -> dict:
    return json.loads(out_file.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("native", "canonical"),
    [
        ("run_shell_command", "Bash"),
        ("write_file", "Write"),
        ("replace", "Edit"),
        ("read_file", "Read"),
    ],
)
def test_tool_name_is_normalized_from_profile_vocabulary(tmp_path, native, canonical):
    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    result = _run_adapter(
        hooks_dir,
        json.dumps({"hook_event_name": "BeforeTool", "tool_name": native}),
        env={"ADAPTER_TEST_OUT": str(out_file)},
    )
    assert result.returncode == 0, result.stderr
    assert _received(out_file)["tool_name"] == canonical


def test_unknown_tool_name_passes_through(tmp_path):
    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    result = _run_adapter(
        hooks_dir,
        json.dumps({"tool_name": "mcp__some_server__some_tool"}),
        env={"ADAPTER_TEST_OUT": str(out_file)},
    )
    assert result.returncode == 0, result.stderr
    assert _received(out_file)["tool_name"] == "mcp__some_server__some_tool"


@pytest.mark.parametrize(
    ("native", "canonical"),
    [
        ("BeforeTool", "PreToolUse"),
        ("AfterTool", "PostToolUse"),
        ("AfterAgent", "Stop"),
        ("BeforeAgent", "BeforeAgent"),
    ],
)
def test_hook_event_name_is_normalized(tmp_path, native, canonical):
    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    result = _run_adapter(
        hooks_dir,
        json.dumps({"hook_event_name": native, "tool_name": "read_file"}),
        env={"ADAPTER_TEST_OUT": str(out_file)},
    )
    assert result.returncode == 0, result.stderr
    assert _received(out_file)["hook_event_name"] == canonical


def test_payload_fields_are_preserved(tmp_path):
    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    payload = {
        "session_id": "session-1",
        "transcript_path": "/tmp/transcript.json",
        "cwd": "/work/project",
        "hook_event_name": "BeforeTool",
        "timestamp": "2026-12-10T12:00:00Z",
        "tool_name": "run_shell_command",
        "tool_input": {"command": "ls -la", "nested": {"list": [1, 2, 3]}},
        "mcp_context": {"server": "srv"},
    }
    result = _run_adapter(
        hooks_dir, json.dumps(payload), env={"ADAPTER_TEST_OUT": str(out_file)}
    )
    assert result.returncode == 0, result.stderr
    received = _received(out_file)
    assert received["tool_name"] == "Bash"
    assert received["hook_event_name"] == "PreToolUse"
    assert set(received) == set(payload)
    for key, value in payload.items():
        if key in ("tool_name", "hook_event_name"):
            continue
        assert received[key] == value


def test_target_exit_code_and_streams_are_passed_through(tmp_path):
    hooks_dir = _adapter_fixture(
        tmp_path,
        '#!/bin/bash\necho "target-stdout"\necho "target-stderr" >&2\nexit 2\n',
    )
    result = _run_adapter(hooks_dir, json.dumps({"tool_name": "run_shell_command"}))
    assert result.returncode == 2
    assert result.stdout == "target-stdout\n"
    assert result.stderr == "target-stderr\n"


#: A payload far larger than a pipe buffer (~64 KiB), so a target that never
#: reads stdin really closes the pipe under the feeder's feet.
_OVERSIZED_PAYLOAD_BYTES = 300_000


def _oversized_payload() -> str:
    return json.dumps(
        {"tool_name": "run_shell_command", "pad": "x" * _OVERSIZED_PAYLOAD_BYTES}
    )


def test_verdict_is_the_target_status_when_it_ignores_stdin(tmp_path):
    """#1594: `set -o pipefail` let the FEEDER decide the verdict.

    Every fail-open arm of a target hook (`[ -f lib ] || exit 0`, its early
    `exit 0` before `cat`) exits WITHOUT draining stdin. With a payload larger
    than a pipe buffer `printf` then hit EPIPE, `$?` became 141 and the adapter
    reported a failure the target never asked for. The documented contract is
    the target's own exit code.
    """
    hooks_dir = _adapter_fixture(tmp_path, "#!/bin/bash\nexit 0\n")
    result = _run_adapter(hooks_dir, _oversized_payload())
    assert result.returncode == 0, result.stderr


def test_target_nonzero_status_survives_a_large_payload(tmp_path):
    """#1594: the fix must not lose the real block verdict either."""
    hooks_dir = _adapter_fixture(
        tmp_path, '#!/bin/bash\necho "blocked" >&2\nexit 2\n'
    )
    result = _run_adapter(hooks_dir, _oversized_payload())
    assert result.returncode == 2
    assert result.stderr == "blocked\n"


def test_missing_target_warns_and_exits_zero(tmp_path):
    hooks_dir = _adapter_fixture(tmp_path, "#!/bin/bash\nexit 0\n")
    result = _run_adapter(hooks_dir, "{}", target="does-not-exist.sh")
    assert result.returncode == 0
    assert result.stdout == ""
    assert "does-not-exist.sh" in result.stderr


@pytest.mark.parametrize("target", ["../target.sh", "sub/target.sh"])
def test_target_name_with_path_components_is_rejected(tmp_path, target):
    hooks_dir = _adapter_fixture(tmp_path, "#!/bin/bash\nexit 0\n")
    marker = tmp_path / "marker.txt"
    escaping_target = (
        tmp_path / "target.sh" if target == "../target.sh" else hooks_dir / target
    )
    escaping_target.parent.mkdir(parents=True, exist_ok=True)
    escaping_target.write_text(
        '#!/bin/bash\nprintf ran > "$ADAPTER_TEST_OUT"\nexit 0\n', encoding="utf-8"
    )
    result = _run_adapter(
        hooks_dir, "{}", target=target, env={"ADAPTER_TEST_OUT": str(marker)}
    )
    assert result.returncode == 0
    assert result.stderr
    assert not marker.exists()


def test_project_dir_anchor_is_exported(tmp_path):
    out_file = tmp_path / "anchor.txt"
    hooks_dir = _adapter_fixture(
        tmp_path,
        '#!/bin/bash\nprintf "%s" "${AM_PROJECT_DIR-}" > "$ADAPTER_TEST_OUT"\nexit 0\n',
    )
    workdir = tmp_path / "work"
    workdir.mkdir()

    # GEMINI_PROJECT_DIR wins over an inherited AM_PROJECT_DIR.
    result = _run_adapter(
        hooks_dir,
        "{}",
        env={
            "ADAPTER_TEST_OUT": str(out_file),
            "GEMINI_PROJECT_DIR": "/gemini/project",
            "AM_PROJECT_DIR": "/inherited",
        },
        cwd=workdir,
    )
    assert result.returncode == 0, result.stderr
    assert out_file.read_text(encoding="utf-8") == "/gemini/project"

    # Without GEMINI_PROJECT_DIR the inherited AM_PROJECT_DIR is kept.
    result = _run_adapter(
        hooks_dir,
        "{}",
        env={"ADAPTER_TEST_OUT": str(out_file), "AM_PROJECT_DIR": "/inherited"},
        cwd=workdir,
    )
    assert result.returncode == 0, result.stderr
    assert out_file.read_text(encoding="utf-8") == "/inherited"

    # Neither set: the CLI working directory is the anchor.
    result = _run_adapter(
        hooks_dir,
        "{}",
        env={"ADAPTER_TEST_OUT": str(out_file)},
        cwd=workdir,
    )
    assert result.returncode == 0, result.stderr
    assert Path(out_file.read_text(encoding="utf-8")).resolve() == workdir.resolve()


@pytest.mark.parametrize("payload", ["this is not json", "[1, 2, 3]"])
def test_unparseable_payload_is_passed_through_raw(tmp_path, payload):
    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    result = _run_adapter(
        hooks_dir, payload, env={"ADAPTER_TEST_OUT": str(out_file)}
    )
    assert result.returncode == 0, result.stderr
    assert out_file.read_text(encoding="utf-8") == payload


def test_adapter_map_covers_profile_tool_name_map(tmp_path):
    providers = yaml.safe_load(_PROVIDERS_CONFIG.read_text(encoding="utf-8"))["providers"]
    claude_to_native = providers["Gemini"]["surface-profiles"]["gemini-cli"][
        "agent-transform"
    ]["tool-name-map"]
    # The profile maps Claude -> native; the adapter must invert every pair.
    native_to_claude = {native: claude for claude, native in claude_to_native.items()}
    assert native_to_claude, "profile tool-name-map is empty"
    assert len(native_to_claude) == len(claude_to_native), (
        "profile tool-name-map has duplicate native names"
    )

    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    for native, claude in native_to_claude.items():
        result = _run_adapter(
            hooks_dir,
            json.dumps({"tool_name": native}),
            env={"ADAPTER_TEST_OUT": str(out_file)},
        )
        assert result.returncode == 0, result.stderr
        assert _received(out_file)["tool_name"] == claude, native


def test_adapter_event_map_covers_profile_hook_event_map(tmp_path):
    providers = yaml.safe_load(_PROVIDERS_CONFIG.read_text(encoding="utf-8"))["providers"]
    claude_to_native = providers["Gemini"]["surface-profiles"]["gemini-cli"][
        "hook_event_map"
    ]
    # The profile maps agent-meta -> native; the adapter must invert every pair.
    native_to_claude = {native: claude for claude, native in claude_to_native.items()}
    assert native_to_claude, "profile hook_event_map is empty"
    assert len(native_to_claude) == len(claude_to_native), (
        "profile hook_event_map has duplicate native names"
    )

    target_body, out_file = _capture(tmp_path)
    hooks_dir = _adapter_fixture(tmp_path, target_body)
    for native, claude in native_to_claude.items():
        result = _run_adapter(
            hooks_dir,
            json.dumps({"hook_event_name": native}),
            env={"ADAPTER_TEST_OUT": str(out_file)},
        )
        assert result.returncode == 0, result.stderr
        assert _received(out_file)["hook_event_name"] == claude, native


def test_adapter_is_valid_shell():
    result = subprocess.run(  # noqa: S603
        ["bash", "-n", str(_ADAPTER_SOURCE)],
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr
