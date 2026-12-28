"""Antigravity lifecycle events: registration shape and adapter translation.

Issue #1535 (split from #1419 audit finding 12). The documented Antigravity
events ``SessionStart``, ``Stop`` (``decision: "continue"``), ``PreInvocation``
and ``PostInvocation`` are adopted opt-in:

* the hooks.json writer uses the documented FLAT handler list for all four
  (matcher ignored) -- ``SessionStart`` was missing from the flat-shape set;
* every event registers only when the hook declares it and the provider sets
  its capability flag (default off -> unchanged registration);
* ``antigravity-json-adapter.sh`` translates the Claude-contract verdicts:
  Stop block -> ``{"decision": "continue", "reason": ...}`` (and
  ``continuationActive`` -> ``stop_hook_active``), SessionStart context ->
  ``injectSteps`` systemMessage.

Sources: https://antigravity.google/docs/hooks (retrieved 2026-11-30).

Run: python3 -m pytest tests/test_antigravity_hook_events.py -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import sync_hooks  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_ADAPTER_SOURCE = _REPO_ROOT / "hooks" / "1-generic" / "antigravity-json-adapter.sh"

#: One lifecycle hook declaring the four documented events; each event is
#: gated by its own capability flag (the #1529/#1530 header mechanism).
_HOOK_SOURCE = """\
#!/bin/bash
# hook: test-lifecycle
# version: 1.0.0
# event: SessionStart
# matcher: Bash
# event_capability: hook-session-start
# extra_events: Stop=hook-stop, PreInvocation=hook-pre-invocation, PostInvocation=hook-post-invocation
# requires: antigravity-hooks-json
# description: test lifecycle events
# enabled_by_default: true

exit 0
"""

_EVENT_FLAGS = {
    "SessionStart": "hook-session-start",
    "Stop": "hook-stop",
    "PreInvocation": "hook-pre-invocation",
    "PostInvocation": "hook-post-invocation",
}


def _gemini_pc() -> dict:
    return load_providers_config(_REPO_ROOT)["Gemini"]


@pytest.fixture
def agent_meta_root(tmp_path):
    root = tmp_path / "agent-meta"
    generic = root / "hooks" / "1-generic"
    generic.mkdir(parents=True)
    (generic / "test-lifecycle.sh").write_text(_HOOK_SOURCE, encoding="utf-8")
    shutil.copy(_ADAPTER_SOURCE, generic / _ADAPTER_SOURCE.name)
    return root


@pytest.fixture
def project_root(tmp_path):
    p = tmp_path / "project"
    p.mkdir()
    return p


def _sync(agent_meta_root, project_root, caps: dict, log=None):
    log = log or SyncLog()
    sync_hooks(
        agent_meta_root, project_root,
        {"platforms": [], "hooks": {}}, log, dry_run=False,
        provider="Gemini",
        provider_config=load_providers_config(
            _REPO_ROOT, {"provider-options": {"Gemini": {"surface-profile": "antigravity"}}}),
        provider_capabilities=caps,
    )
    return log


def _hooks_json(project_root: Path) -> dict:
    path = project_root / ".agents" / "hooks.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------

def test_default_registers_no_lifecycle_event(agent_meta_root, project_root):
    """AC-1535-2: every flag off -> no event entry at all."""
    _sync(agent_meta_root, project_root, caps={})

    entry = _hooks_json(project_root).get("test-lifecycle")
    assert entry in (None, {}), entry


@pytest.mark.parametrize("event,flag", sorted(_EVENT_FLAGS.items()))
def test_per_event_opt_in_registers_exactly_that_event(
    agent_meta_root, project_root, event, flag
):
    """One flag on -> exactly its event, in the documented flat shape."""
    _sync(agent_meta_root, project_root, caps={flag: True})

    entry = _hooks_json(project_root)["test-lifecycle"]
    assert set(entry) == {event}
    handlers = entry[event]
    assert isinstance(handlers, list) and len(handlers) == 1
    handler = handlers[0]
    # Flat shape: no matcher wrapper, no nested hooks array.
    assert set(handler) == {"type", "command"}
    assert handler["type"] == "command"
    assert handler["command"] == (
        "bash ./hooks/antigravity-json-adapter.sh test-lifecycle.sh")


def test_non_bool_flag_never_registers(agent_meta_root, project_root):
    """Fail-safe: a quoted "true" is not an opt-in."""
    _sync(agent_meta_root, project_root,
          caps={flag: "true" for flag in _EVENT_FLAGS.values()})

    assert _hooks_json(project_root).get("test-lifecycle") in (None, {})


def test_all_events_merge_under_one_hook_name(agent_meta_root, project_root):
    """The four events live under one top-level hook name, none overwritten."""
    _sync(agent_meta_root, project_root,
          caps={flag: True for flag in _EVENT_FLAGS.values()})

    entry = _hooks_json(project_root)["test-lifecycle"]
    assert set(entry) == set(_EVENT_FLAGS)
    for handlers in entry.values():
        assert set(handlers[0]) == {"type", "command"}


def test_base_matcher_never_leaks_into_flat_events(agent_meta_root, project_root):
    """The base matcher (Bash) filters the base event only; flat events ignore it."""
    _sync(agent_meta_root, project_root,
          caps={flag: True for flag in _EVENT_FLAGS.values()})

    entry = _hooks_json(project_root)["test-lifecycle"]
    # SessionStart is a flat event too (matcher ignored), never the matcher form.
    assert "matcher" not in json.dumps(entry)


# ---------------------------------------------------------------------------
# adapter translation
# ---------------------------------------------------------------------------

def _adapter_fixture(tmp_path: Path, target_body: str) -> Path:
    d = tmp_path / "agy"
    d.mkdir()
    shutil.copy(_ADAPTER_SOURCE, d / "antigravity-json-adapter.sh")
    (d / "target.sh").write_text(target_body, encoding="utf-8")
    return d


def _run_adapter(fixture_dir: Path, payload: dict, env_out: Path | None = None):
    env = dict(os.environ)
    env.pop("AM_PROJECT_DIR", None)
    env.pop("CLAUDE_PROJECT_DIR", None)
    if env_out is not None:
        env["ADAPTER_TEST_OUT"] = str(env_out)
    return subprocess.run(  # noqa: S603
        ["bash", str(fixture_dir / "antigravity-json-adapter.sh"), "target.sh"],
        input=json.dumps(payload), capture_output=True, text=True,
        cwd=fixture_dir, env=env, timeout=SCRIPT_TIMEOUT,
    )


_STOP_PAYLOAD = {
    "hookEventName": "Stop",
    "executionNum": 0,
    "terminationReason": "NO_TOOL_CALL",
    "fullyIdle": True,
    "continuationActive": False,
    "workspacePaths": ["/ws"],
}
_SESSION_START_PAYLOAD = {
    "hookEventName": "SessionStart",
    "workspacePaths": ["/ws"],
    "cwd": "/ws",
}


def test_adapter_stop_exit2_becomes_continue(tmp_path):
    fixture = _adapter_fixture(
        tmp_path, '#!/bin/bash\necho "pending tasks remain" >&2\nexit 2\n')

    result = _run_adapter(fixture, _STOP_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    decision = json.loads(result.stdout)
    assert decision == {"decision": "continue", "reason": "pending tasks remain"}


def test_adapter_stop_block_json_becomes_continue(tmp_path):
    fixture = _adapter_fixture(
        tmp_path,
        '#!/bin/bash\nprintf \'{"decision": "block", "reason": "DoD gate"}\\n\'\n',
    )

    result = _run_adapter(fixture, _STOP_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {"decision": "continue", "reason": "DoD gate"}


def test_adapter_stop_without_verdict_emits_nothing(tmp_path):
    fixture = _adapter_fixture(tmp_path, '#!/bin/bash\nexit 0\n')

    result = _run_adapter(fixture, _STOP_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == ""


def test_adapter_stop_maps_continuation_active_to_stop_hook_active(tmp_path):
    out_file = tmp_path / "received.json"
    fixture = _adapter_fixture(
        tmp_path, '#!/bin/bash\ncat > "$ADAPTER_TEST_OUT"\nexit 0\n')

    result = _run_adapter(fixture, {**_STOP_PAYLOAD, "continuationActive": True},
                          env_out=out_file)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    received = json.loads(out_file.read_text(encoding="utf-8"))
    assert received["hook_event_name"] == "Stop"
    assert received["stop_hook_active"] is True


def test_adapter_session_start_translates_additional_context(tmp_path):
    fixture = _adapter_fixture(
        tmp_path,
        '#!/bin/bash\nprintf \'%s\\n\' \'{"hookSpecificOutput": '
        '{"hookEventName": "SessionStart", "additionalContext": "pending: 2"}}\'\n',
    )

    result = _run_adapter(fixture, _SESSION_START_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "pending: 2"}}],
    }


def test_adapter_session_start_translates_plain_stdout(tmp_path):
    fixture = _adapter_fixture(tmp_path, '#!/bin/bash\necho "plain context"\n')

    result = _run_adapter(fixture, _SESSION_START_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "plain context"}}],
    }


def test_adapter_session_start_without_context_emits_nothing(tmp_path):
    fixture = _adapter_fixture(tmp_path, '#!/bin/bash\nexit 0\n')

    result = _run_adapter(fixture, _SESSION_START_PAYLOAD)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == ""


@pytest.mark.parametrize("event", ["PreInvocation", "PostInvocation"])
def test_adapter_non_blocking_events_never_emit_a_verdict(tmp_path, event):
    """A target exit 2 (or block JSON) carries no meaning on these events."""
    fixture = _adapter_fixture(
        tmp_path,
        '#!/bin/bash\necho "boom" >&2\n'
        'printf \'{"decision": "block", "reason": "x"}\\n\'\nexit 2\n',
    )

    result = _run_adapter(fixture, {"hookEventName": event,
                                    "workspacePaths": ["/ws"]})

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == ""


_PRETOOL_USE_PAYLOAD = {
    "hookEventName": "PreToolUse",
    "toolCall": {
        "name": "run_command",
        "args": {"CommandLine": "echo ok", "Cwd": "/ws"},
    },
    "stepIdx": 1,
    "conversationId": "conv-1",
    "workspacePaths": ["/ws"],
    "transcriptPath": "/ws/transcript.json",
}


@pytest.mark.parametrize(
    "payload",
    [
        _PRETOOL_USE_PAYLOAD,
        _STOP_PAYLOAD,
        _SESSION_START_PAYLOAD,
        {"hookEventName": "PreInvocation", "workspacePaths": ["/ws"]},
        {"hookEventName": "PostInvocation", "workspacePaths": ["/ws"]},
    ],
)
def test_adapter_real_event_payloads_emit_no_shell_expansion_stderr(
    tmp_path, payload
):
    """Issue #1579: backticks in embedded Python must never run as shell commands."""
    out_file = tmp_path / "received.json"
    fixture = _adapter_fixture(
        tmp_path, '#!/bin/bash\ncat > "$ADAPTER_TEST_OUT"\nexit 0\n')

    result = _run_adapter(fixture, payload, env_out=out_file)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout == ""
    received = json.loads(out_file.read_text(encoding="utf-8"))
    assert received["hook_event_name"] == payload["hookEventName"]
    if payload is _STOP_PAYLOAD:
        assert received["stop_hook_active"] is False


def test_adapter_stop_continuation_active_reaches_target_without_stderr(tmp_path):
    """Issue #1579 regression: mapping arrives, shell stays silent."""
    out_file = tmp_path / "received.json"
    fixture = _adapter_fixture(
        tmp_path, '#!/bin/bash\ncat > "$ADAPTER_TEST_OUT"\nexit 0\n')

    result = _run_adapter(
        fixture, {**_STOP_PAYLOAD, "continuationActive": True},
        env_out=out_file,
    )

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    received = json.loads(out_file.read_text(encoding="utf-8"))
    assert received["stop_hook_active"] is True
