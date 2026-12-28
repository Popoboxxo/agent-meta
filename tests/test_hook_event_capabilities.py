"""Event-capability registrations for hooks (issue #1529).

Covers the two opt-in Claude Code hook events split from #1419 (audit
finding 12):

* ``PostToolUseFailure`` -- the failure payload carries ``error`` and
  ``is_interrupt`` instead of a tool result; the failure gate in
  ``sync-on-config-change.sh`` reads them.
* ``FileChanged`` -- ``file_path``/``event``, no decision control, fires for
  any writer (editor, Bash, external process).

Contract under test:

1. Data invariant: every registered provider declares both capability flags as
   booleans and both default to ``false`` (opt-in, byte-identical default).
2. Generator: with the flags off, the registration artifact is unchanged (no
   ``PostToolUseFailure``/``FileChanged`` event key); with a flag on, the hook
   gains exactly that registration -- driven by the capability data, never a
   provider-name branch.
3. Script: a PostToolUseFailure payload with ``error``/``is_interrupt`` does
   not sync; a FileChanged payload for the config path does (editor write),
   a non-config path or ``unlink`` does not.

Run: python3 -m pytest tests/test_hook_event_capabilities.py -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import (  # noqa: E402
    hook_event_enabled_for_provider,
    hook_extra_events,
    hook_registered_events,
    sync_hooks,
)
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_BASH = shutil.which("bash") or "bash"
_HOOK = _REPO_ROOT / "hooks" / "1-generic" / "sync-on-config-change.sh"
_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_CONFIG_REL = Path(".meta-config") / "project.yaml"
_HOOK_CFG = {"sync-on-config-change": {"enabled": True}}

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


# --- 1. data invariant ------------------------------------------------------


def test_every_provider_declares_both_event_capabilities():
    """Every registered provider carries both flags explicitly, default false."""
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        for flag in ("hook-post-tool-use-failure", "hook-file-changed"):
            assert flag in caps, f"{name}: missing {flag}"
            assert isinstance(caps[flag], bool), f"{name}.{flag} must be a bool"
            assert caps[flag] is False, (
                f"{name}.{flag} must default to false (opt-in, #1529)"
            )


def test_flags_document_the_doc_url_and_retrieval_date():
    """AC-1529-1: every new flag records its doc URL and retrieval date."""
    text = _CAPABILITIES.read_text(encoding="utf-8")
    header = text.split("capabilities:", 1)[0]
    for flag in ("hook-post-tool-use-failure", "hook-file-changed"):
        assert flag in header
    assert "https://code.claude.com/docs/en/hooks" in header
    assert "2026-11-30" in header


# --- 2. generator ----------------------------------------------------------


def _sync(project_root: Path, caps: dict, hooks_cfg: dict | None = None,
          provider: str = "Claude") -> None:
    log = SyncLog()
    config = {"platforms": [], "hooks": hooks_cfg if hooks_cfg is not None else _HOOK_CFG}
    sync_hooks(
        _REPO_ROOT, project_root, config, log, dry_run=False,
        provider=provider, provider_config=load_providers_config(_REPO_ROOT),
        provider_capabilities=caps,
    )


def _settings(project_root: Path) -> dict:
    return json.loads(
        (project_root / ".claude" / "settings.json").read_text(encoding="utf-8")
    )


def _event_entries(settings: dict, event: str) -> list:
    return settings.get("hooks", {}).get(event, [])


def test_default_keeps_the_legacy_registration_unchanged(tmp_path):
    """AC-1529-2: without opt-in no new event key appears."""
    _sync(tmp_path, caps={})

    settings = _settings(tmp_path)
    assert _event_entries(settings, "PostToolUse"), "sanity: base registration missing"
    assert _event_entries(settings, "PostToolUseFailure") == []
    assert _event_entries(settings, "FileChanged") == []


def test_non_bool_flag_never_enables(tmp_path):
    """Fail-safe: only a real bool ``true`` opts in (same as commands)."""
    _sync(tmp_path, caps={"hook-file-changed": "true"})

    assert _event_entries(_settings(tmp_path), "FileChanged") == []


def test_post_tool_use_failure_registration_is_capability_driven(tmp_path):
    _sync(tmp_path, caps={"hook-post-tool-use-failure": True})

    settings = _settings(tmp_path)
    entries = _event_entries(settings, "PostToolUseFailure")
    assert entries, "the opted-in PostToolUseFailure registration is missing"
    assert entries[0]["matcher"] == "Write|Edit"
    assert "sync-on-config-change" in json.dumps(entries)
    # The base event stays registered.
    assert _event_entries(settings, "PostToolUse")
    assert _event_entries(settings, "FileChanged") == []


def test_file_changed_registration_is_capability_driven(tmp_path):
    _sync(tmp_path, caps={"hook-file-changed": True})

    settings = _settings(tmp_path)
    entries = _event_entries(settings, "FileChanged")
    assert entries, "the opted-in FileChanged registration is missing"
    assert entries[0]["matcher"] == "project.yaml|project.yaml.local"
    assert "sync-on-config-change" in json.dumps(entries)
    assert _event_entries(settings, "PostToolUseFailure") == []


def test_both_events_merge_under_one_antigravity_hook_name(tmp_path):
    """A second event must not overwrite the first in the hooks.json writer."""
    log = SyncLog()
    config = {"platforms": [], "hooks": _HOOK_CFG}
    provider_config = load_providers_config(
        _REPO_ROOT, {"provider-options": {"Gemini": {"surface-profile": "antigravity"}}})
    sync_hooks(
        _REPO_ROOT, tmp_path, config, log, dry_run=False,
        provider="Gemini", provider_config=provider_config,
        provider_capabilities={"hook-post-tool-use-failure": True,
                               "hook-file-changed": True},
    )

    hooks_json = json.loads(
        (tmp_path / ".agents" / "hooks.json").read_text(encoding="utf-8")
    )
    registered = hooks_json["sync-on-config-change"]
    assert set(registered) == {"PostToolUse", "PostToolUseFailure", "FileChanged"}, registered


def test_extra_events_parser():
    meta = {"extra_events": "PostToolUseFailure=hook-post-tool-use-failure, "
                            "FileChanged=hook-file-changed:project.yaml|project.yaml.local"}
    assert hook_extra_events(meta) == [
        ("PostToolUseFailure", "hook-post-tool-use-failure", ""),
        ("FileChanged", "hook-file-changed", "project.yaml|project.yaml.local"),
    ]
    # Malformed entries are ignored, never guessed.
    assert hook_extra_events({"extra_events": "NoEquals, event=, =cap"}) == []
    assert hook_extra_events({}) == []


def test_registered_events_is_the_single_gating_decision():
    """The writer and the drift check share one gating helper (no second copy)."""
    meta = {
        "event": "SessionStart",
        "event_capability": "hook-session-start",
        "extra_events": "SubagentStart=hook-subagent-start:sub, "
                        "FileChanged=hook-file-changed",
    }
    assert hook_registered_events(meta, {}) == (False, [])
    assert hook_registered_events(meta, {"hook-subagent-start": True}) == (
        False, [("SubagentStart", "sub", "hook-subagent-start")])
    # A non-bool value never enables, same strict reading as everywhere else.
    assert hook_registered_events(meta, {"hook-session-start": "true"}) == (False, [])
    assert hook_registered_events(meta, {"hook-session-start": True}) == (True, [])

    base, extras = hook_registered_events(
        meta, {"hook-session-start": True, "hook-file-changed": True})
    assert base is True
    assert extras == [("FileChanged", "", "hook-file-changed")]

    assert hook_event_enabled_for_provider(meta, {}) is False
    assert hook_event_enabled_for_provider(meta, {"hook-file-changed": True}) is True


# --- 3. script behaviour ----------------------------------------------------

#: Stub sync.py recording the call (same contract as
#: tests/test_hook_sync_on_config_change.py).
_STUB = """\
import os, pathlib, sys
pathlib.Path(os.environ["SOC_TEST_MARKER"]).write_text(
    "args=" + " ".join(sys.argv[1:]) + "\\n", encoding="utf-8")
"""


def _env(**extra: str) -> dict:
    env = dict(os.environ)
    for key in ("AM_PROJECT_DIR", "SOC_AGENT_META_ROOT",
                "SOC_SYNC_ON_CONFIG_CHANGE", "SOC_TEST_MARKER"):
        env.pop(key, None)
    env.update(extra)
    return env


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    (root / _CONFIG_REL).write_text("name: demo-project\n", encoding="utf-8")
    scripts = root / ".agent-meta" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "sync.py").write_text(_STUB, encoding="utf-8")
    return root


def _run(payload: dict, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_BASH, str(_HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        timeout=60,
    )


def test_post_tool_use_failure_payload_reaches_the_failure_gate(tmp_path):
    root = _project(tmp_path)
    marker = tmp_path / "sync-called"
    env = _env(AM_PROJECT_DIR=str(root), SOC_TEST_MARKER=str(marker))

    for failure in ({"error": "Exit code 1\nboom", "is_interrupt": False},
                    {"error": "", "is_interrupt": True}):
        payload = {"hook_event_name": "PostToolUseFailure",
                   "tool_name": "Write",
                   "tool_input": {"file_path": str(root / _CONFIG_REL)},
                   **failure}
        result = _run(payload, root, env)
        assert result.returncode == 0, result.stderr
        assert not marker.exists(), f"failure gate let a failed call through: {failure}"

    # A success payload still syncs (the gate stays fail-open for it).
    result = _run({"tool_name": "Write",
                   "tool_input": {"file_path": str(root / _CONFIG_REL)},
                   "tool_response": {"success": True}}, root, env)
    assert result.returncode == 0, result.stderr
    assert marker.exists()


@pytest.mark.parametrize("file_event", ["change", "add", ""])
def test_file_changed_payload_syncs_the_config(tmp_path, file_event):
    """An editor write is caught: FileChanged is not tool-bound."""
    root = _project(tmp_path)
    marker = tmp_path / "sync-called"

    payload = {"hook_event_name": "FileChanged",
               "file_path": str(root / _CONFIG_REL),
               "event": file_event,
               "cwd": str(root)}
    result = _run(payload, tmp_path, _env(SOC_TEST_MARKER=str(marker)))

    assert result.returncode == 0, result.stderr
    assert marker.exists(), result.stderr


def test_file_changed_ignores_non_config_and_unlink(tmp_path):
    root = _project(tmp_path)
    marker = tmp_path / "sync-called"
    env = _env(AM_PROJECT_DIR=str(root), SOC_TEST_MARKER=str(marker))

    for payload in (
        {"hook_event_name": "FileChanged", "file_path": str(root / "README.md"),
         "event": "change"},
        {"hook_event_name": "FileChanged", "file_path": str(root / _CONFIG_REL),
         "event": "unlink"},
    ):
        result = _run(payload, root, env)
        assert result.returncode == 0, result.stderr
        assert not marker.exists(), payload
