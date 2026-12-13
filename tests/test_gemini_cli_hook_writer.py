"""Tests for the Gemini CLI settings.json hook registration writer (issue #1430, PR C).

Covers ``scripts/lib/hooks.py::_update_gemini_cli_settings_hooks`` (read-modify-write
merge of the event-keyed ``hooks`` block in ``.gemini/settings.json``) and
``_gemini_cli_adapter_command`` (the adapter command shape registered per hook).

Run: python3 -m pytest tests/test_gemini_cli_hook_writer.py -q
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import (  # noqa: E402
    GEMINI_CLI_ADAPTER_SCRIPT,
    _gemini_cli_adapter_command,
    _update_gemini_cli_settings_hooks,
    parse_hook_settings_command,
    sync_hooks,
)
from lib.log import SyncLog  # noqa: E402
from lib.providers import GEMINI_CLI_HOOK_PROTOCOL  # noqa: E402

_REPO_ROOT = Path(__file__).resolve().parent.parent

_SETTINGS_REL = ".gemini/settings.json"
_HOOKS_DIR = ".gemini/hooks"
_ANCHOR = "${GEMINI_PROJECT_DIR}"
_EVENT_MAP = {
    "PreToolUse": "BeforeTool",
    "PostToolUse": "AfterTool",
    "Stop": "AfterAgent",
}


def _provider_config(**overrides) -> dict:
    pc = {
        "settings_file": _SETTINGS_REL,
        "hooks_dir": _HOOKS_DIR,
        "hook_event_map": dict(_EVENT_MAP),
        "hook-command-anchor": _ANCHOR,
    }
    pc.update(overrides)
    return pc


def _active(filename="orchestrator-guard.sh", event="PreToolUse", matcher="Bash"):
    return {
        "name": Path(filename).stem,
        "event": event,
        "matcher": matcher,
        # Deliberately not the command the writer is expected to register:
        # the protocol writer builds its own adapter command from "file".
        "command": "ignored-by-writer",
        "file": filename,
    }


def _run(
    project_root: Path,
    *,
    previously=(),
    now=(),
    active=(),
    provider_config=None,
    dry_run=False,
    exec_args_form=False,
) -> SyncLog:
    log = SyncLog()
    _update_gemini_cli_settings_hooks(
        project_root,
        set(previously),
        set(now),
        list(active),
        log,
        dry_run,
        provider_config if provider_config is not None else _provider_config(),
        exec_args_form,
    )
    return log


def _settings_path(project_root: Path) -> Path:
    return project_root / _SETTINGS_REL


def _write_settings(project_root: Path, document) -> Path:
    path = _settings_path(project_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(document, str):
        path.write_text(document, encoding="utf-8")
    else:
        # Canonical formatting (same serializer as the writer) so "unchanged"
        # assertions test semantics, not whitespace.
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def _load_settings(project_root: Path) -> dict:
    return json.loads(_settings_path(project_root).read_text(encoding="utf-8"))


def _anchor_command(filename: str = "orchestrator-guard.sh") -> str:
    return (
        f'AM_PROJECT_DIR="{_ANCHOR}" bash "{_ANCHOR}"/{_HOOKS_DIR}/'
        f"{GEMINI_CLI_ADAPTER_SCRIPT} {filename}"
    )


def _commands(settings: dict, event: str) -> list[str]:
    return [
        handler["command"]
        for entry in settings["hooks"].get(event, [])
        for handler in entry.get("hooks", [])
    ]


# ---------------------------------------------------------------------------
# Merge semantics
# ---------------------------------------------------------------------------

def test_missing_settings_file_is_created_without_permissions_block(tmp_path):
    _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    settings = _load_settings(tmp_path)
    # The Claude writer seeds a permissions block for a new file; the Gemini
    # CLI settings template has none, so the writer must not invent one.
    assert "permissions" not in settings
    assert _commands(settings, "BeforeTool") == [_anchor_command()]


def test_foreign_settings_keys_and_user_hooks_are_preserved(tmp_path):
    _write_settings(tmp_path, {
        "theme": "Default",
        "selectedAuthType": "oauth-personal",
        "mcpServers": {"srv": {"command": "node", "args": ["server.js"]}},
        "context": {"fileName": "AGENTS.md"},
        "hooks": {
            "BeforeTool": [{
                "matcher": "Bash",
                "hooks": [{"type": "command", "command": "./scripts/mine.sh"}],
            }],
            # Foreign event value that is not a list: kept, but warned about.
            "CustomEvent": "keep-me",
        },
    })

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    settings = _load_settings(tmp_path)
    assert settings["theme"] == "Default"
    assert settings["selectedAuthType"] == "oauth-personal"
    assert settings["mcpServers"] == {"srv": {"command": "node", "args": ["server.js"]}}
    assert settings["context"] == {"fileName": "AGENTS.md"}
    assert settings["hooks"]["CustomEvent"] == "keep-me"
    assert "./scripts/mine.sh" in _commands(settings, "BeforeTool")
    assert _anchor_command() in _commands(settings, "BeforeTool")
    assert any("CustomEvent" in w and "not a list" in w for w in log.warnings)


def test_managed_entries_are_replaced_without_duplicates(tmp_path):
    # A previous run of this writer left an adapter registration behind; the
    # next run must replace it, not stack a second one on top.
    _write_settings(tmp_path, {
        "hooks": {"BeforeTool": [{
            "hooks": [{"type": "command", "command": _anchor_command()}],
        }]},
    })

    _run(tmp_path, previously={"orchestrator-guard.sh"},
         now={"orchestrator-guard.sh"}, active=[_active()])

    settings = _load_settings(tmp_path)
    assert _commands(settings, "BeforeTool").count(_anchor_command()) == 1


def test_stale_managed_entries_are_removed(tmp_path):
    _write_settings(tmp_path, {
        "hooks": {
            "BeforeTool": [{
                "hooks": [
                    {"type": "command", "command": f"bash {_HOOKS_DIR}/old-guard.sh"},
                ],
            }],
            "AfterTool": [{
                "hooks": [{"type": "command", "command": "./scripts/mine.sh"}],
            }],
        },
    })

    _run(tmp_path, previously={"old-guard.sh"}, now=set(), active=[])

    settings = _load_settings(tmp_path)
    assert "BeforeTool" not in settings["hooks"]
    assert _commands(settings, "AfterTool") == ["./scripts/mine.sh"]
    # OQ-6: the top-level hooks key stays even when it becomes empty.
    assert "hooks" in settings


def test_empty_hooks_key_from_template_is_kept(tmp_path):
    _write_settings(tmp_path, {
        "theme": "Default",
        "selectedAuthType": "oauth-personal",
        "hooks": {},
    })

    log = _run(tmp_path)

    settings = _load_settings(tmp_path)
    assert settings["hooks"] == {}
    assert any(_SETTINGS_REL in u for u in log.unchanged)


# ---------------------------------------------------------------------------
# Error paths: warn and leave the file untouched
# ---------------------------------------------------------------------------

def test_malformed_json_warns_and_leaves_file_unchanged(tmp_path):
    path = _write_settings(tmp_path, "{not valid json")

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    assert any("could not be parsed" in w for w in log.warnings)
    assert path.read_text(encoding="utf-8") == "{not valid json"


def test_non_object_json_warns_and_leaves_file_unchanged(tmp_path):
    path = _write_settings(tmp_path, "[]\n")

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    assert any("not a JSON object" in w for w in log.warnings)
    assert path.read_text(encoding="utf-8") == "[]\n"


def test_non_object_hooks_key_warns_and_leaves_file_unchanged(tmp_path):
    path = _write_settings(tmp_path, {"hooks": []})

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    assert any("'hooks' is not a JSON object" in w for w in log.warnings)
    assert json.loads(path.read_text(encoding="utf-8")) == {"hooks": []}


def test_second_run_is_idempotent(tmp_path):
    first = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])
    assert any("registered hooks" in action for action in first.actions)
    content = _settings_path(tmp_path).read_text(encoding="utf-8")

    second = _run(tmp_path, previously={"orchestrator-guard.sh"},
                  now={"orchestrator-guard.sh"}, active=[_active()])

    assert _settings_path(tmp_path).read_text(encoding="utf-8") == content
    assert any(_SETTINGS_REL in u for u in second.unchanged)


def test_exec_form_second_run_is_idempotent(tmp_path):
    """Review finding: the writer must recognise its own exec-form output on
    re-sync (`command` + `args`), not only the shell-string form -- otherwise
    every run appends a duplicate entry."""
    first = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()],
                 exec_args_form=True)
    assert any("registered hooks" in action for action in first.actions)
    settings = _load_settings(tmp_path)
    handlers = [
        handler
        for entry in settings["hooks"]["BeforeTool"]
        for handler in entry.get("hooks", [])
    ]
    assert len(handlers) == 1
    assert handlers[0]["command"] == "env"
    assert "args" in handlers[0]
    content = _settings_path(tmp_path).read_text(encoding="utf-8")

    second = _run(tmp_path, previously={"orchestrator-guard.sh"},
                  now={"orchestrator-guard.sh"}, active=[_active()],
                  exec_args_form=True)

    assert _settings_path(tmp_path).read_text(encoding="utf-8") == content
    assert any(_SETTINGS_REL in u for u in second.unchanged)


def test_noop_run_does_not_reformat_foreign_settings(tmp_path):
    # Review finding F1: with nothing stale and no active entries there is no
    # effective change, so a foreign settings.json must not be re-serialized
    # (that silently reformats the user's file without logging an action).
    original = (
        '{"theme":"Default", "hooks":{"BeforeTool":[{"hooks":'
        '[{"type":"command","command":"./scripts/mine.sh"}]}]}}'
    )
    path = _write_settings(tmp_path, original)

    log = _run(tmp_path, previously={"orchestrator-guard.sh"},
               now={"orchestrator-guard.sh"}, active=[])

    assert path.read_text(encoding="utf-8") == original
    assert not log.actions


def test_active_but_nothing_registered_does_not_reformat_settings(tmp_path):
    # Review finding: active entries existed but none was registered (no
    # event map), so only a re-serialization would differ -- no rewrite.
    original = '{"theme":"Default", "hooks":{}}'
    path = _write_settings(tmp_path, original)

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()],
               provider_config=_provider_config(hook_event_map=None))

    assert path.read_text(encoding="utf-8") == original
    assert any("hook_event_map" in w for w in log.warnings)
    assert not log.actions


def test_missing_settings_file_key_warns_and_writes_nothing(tmp_path):
    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()],
               provider_config=_provider_config(settings_file=None))

    assert any("settings_file" in w for w in log.warnings), log.warnings
    assert not (tmp_path / ".gemini").exists()


def test_foreign_non_list_event_value_blocks_registration(tmp_path):
    original = '{"hooks": {"BeforeTool": "not-a-list"}}'
    path = _write_settings(tmp_path, original)

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()])

    assert path.read_text(encoding="utf-8") == original
    assert any("BeforeTool" in w and "not a list" in w for w in log.warnings)
    assert not log.actions


# ---------------------------------------------------------------------------
# Event map: data-driven routing, no silent skip
# ---------------------------------------------------------------------------

def test_missing_event_map_warns_and_registers_nothing(tmp_path):
    _write_settings(tmp_path, {"hooks": {}})

    log = _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active()],
               provider_config=_provider_config(hook_event_map=None))

    assert _load_settings(tmp_path)["hooks"] == {}
    assert any("hook_event_map" in w for w in log.warnings)
    assert not log.actions


def test_event_map_routes_events(tmp_path):
    active = [
        _active("orchestrator-guard.sh", "PreToolUse"),
        _active("repo-containment.sh", "PostToolUse"),
        _active("lifecycle-check.sh", "Stop"),
    ]

    _run(tmp_path, now={entry["file"] for entry in active}, active=active)

    settings = _load_settings(tmp_path)
    assert set(settings["hooks"]) == {"BeforeTool", "AfterTool", "AfterAgent"}
    assert _anchor_command("orchestrator-guard.sh") in _commands(settings, "BeforeTool")
    assert _anchor_command("repo-containment.sh") in _commands(settings, "AfterTool")
    assert _anchor_command("lifecycle-check.sh") in _commands(settings, "AfterAgent")


def test_no_matcher_is_emitted(tmp_path):
    _run(tmp_path, now={"orchestrator-guard.sh"}, active=[_active(matcher="Bash")])

    entry = _load_settings(tmp_path)["hooks"]["BeforeTool"][0]
    assert entry == {"hooks": [{"type": "command", "command": _anchor_command()}]}
    assert "matcher" not in entry


# ---------------------------------------------------------------------------
# Adapter command shape
# ---------------------------------------------------------------------------

def test_adapter_command_uses_project_dir_anchor():
    assert _gemini_cli_adapter_command(
        "orchestrator-guard.sh", _HOOKS_DIR, _ANCHOR,
    ) == (
        'AM_PROJECT_DIR="${GEMINI_PROJECT_DIR}" bash '
        '"${GEMINI_PROJECT_DIR}"/.gemini/hooks/gemini-cli-json-adapter.sh '
        "orchestrator-guard.sh"
    )


def test_adapter_command_without_anchor_is_cwd_relative():
    assert _gemini_cli_adapter_command("orchestrator-guard.sh", _HOOKS_DIR) == (
        "bash .gemini/hooks/gemini-cli-json-adapter.sh orchestrator-guard.sh"
    )


# ---------------------------------------------------------------------------
# Parser: adapter command shapes (Task 2)
# ---------------------------------------------------------------------------

def test_parse_hook_settings_command_recognises_adapter_form():
    anchored = _gemini_cli_adapter_command(
        "orchestrator-guard.sh", _HOOKS_DIR, _ANCHOR,
    )
    assert parse_hook_settings_command(anchored, _HOOKS_DIR) == "orchestrator-guard.sh"

    unquoted = (
        f"AM_PROJECT_DIR={_ANCHOR} bash {_ANCHOR}/{_HOOKS_DIR}/"
        f"{GEMINI_CLI_ADAPTER_SCRIPT} orchestrator-guard.sh"
    )
    assert parse_hook_settings_command(unquoted, _HOOKS_DIR) == "orchestrator-guard.sh"

    unanchored = _gemini_cli_adapter_command("orchestrator-guard.sh", _HOOKS_DIR)
    assert parse_hook_settings_command(unanchored, _HOOKS_DIR) == "orchestrator-guard.sh"


def test_parse_hook_settings_command_rejects_extra_adapter_arguments():
    command = (
        _gemini_cli_adapter_command("orchestrator-guard.sh", _HOOKS_DIR, _ANCHOR)
        + " extra.sh"
    )
    assert parse_hook_settings_command(command, _HOOKS_DIR) is None


# ---------------------------------------------------------------------------
# Protocol dispatch through sync_hooks (Task 5)
# ---------------------------------------------------------------------------

_HOOK_SOURCE = """\
#!/bin/bash
# hook: orchestrator-guard
# version: 1.0.0
# event: PreToolUse
# matcher: ""
# description: test guard
# enabled_by_default: true

exit 0
"""


def test_protocol_dispatch_writes_settings_json(tmp_path):
    """The protocol is dispatched to the settings.json writer, not the legacy
    Claude writer: a synthetic hook root registers in .gemini/settings.json."""
    agent_meta_root = tmp_path / "agent-meta"
    generic = agent_meta_root / "hooks" / "1-generic"
    generic.mkdir(parents=True)
    (generic / "orchestrator-guard.sh").write_text(_HOOK_SOURCE, encoding="utf-8")
    shutil.copy(
        _REPO_ROOT / "hooks" / "1-generic" / GEMINI_CLI_ADAPTER_SCRIPT,
        generic / GEMINI_CLI_ADAPTER_SCRIPT,
    )
    project_root = tmp_path / "project"
    project_root.mkdir()

    log = SyncLog()
    sync_hooks(
        agent_meta_root, project_root, {"platforms": [], "hooks": {}}, log,
        dry_run=False, provider="Gemini",
        provider_config={"Gemini": {
            "has_hooks": True,
            "hook_protocol": GEMINI_CLI_HOOK_PROTOCOL,
            "hooks_dir": _HOOKS_DIR,
            "settings_file": _SETTINGS_REL,
            "hook_event_map": {"PreToolUse": "BeforeTool"},
            "hook-command-anchor": _ANCHOR,
        }},
    )

    settings = _load_settings(project_root)
    assert _commands(settings, "BeforeTool") == [_anchor_command()]
    assert not (project_root / ".claude" / "settings.json").exists()
