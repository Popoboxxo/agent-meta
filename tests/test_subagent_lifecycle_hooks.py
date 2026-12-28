"""Subagent lifecycle hooks (issue #1530).

Covers the three opt-in Claude Code events split from #1419 (audit finding
12), all served by one hook script ``hooks/1-generic/subagent-lifecycle.sh``:

* ``SessionStart`` -- injects the provider's pending-tasks file as context.
* ``SubagentStart`` -- can't block creation, injects the role extension
  ``<extension_dir>/<agent_type>-ext.md`` as context.
* ``SubagentStop`` -- ``decision: "block"`` + ``reason`` keeps the subagent
  running; the DoD gate blocks a hand-back report without a ``STATUS`` line
  and never blocks twice (``stop_hook_active``).

Contract under test:

1. Data invariant: every registered provider declares the three capability
   flags as booleans and all default to ``false`` (opt-in, byte-identical
   default), each documented with the doc URL and retrieval date.
2. Generator: with the flags off, no lifecycle event is registered; each flag
   registers exactly its event -- driven by the capability data, never a
   provider-name branch.
3. Script: pending tasks are injected (and only when open items exist), the
   prefixed role extension is injected for the matching agent type, unsafe or
   ambiguous agent types inject nothing, and the stop gate blocks/allow per
   report contract.

Run: python3 -m pytest tests/test_subagent_lifecycle_hooks.py -v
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

from tests.capability_docs import assert_flag_documented

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hook_plugins import sync_hook_lib  # noqa: E402
from lib.hooks import (  # noqa: E402
    hook_event_capability,
    hook_extra_events,
    parse_hook_metadata,
    sync_hooks,
)
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_BASH = shutil.which("bash") or "bash"
_HOOK_SOURCE = _REPO_ROOT / "hooks" / "1-generic" / "subagent-lifecycle.sh"
_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_HOOK_CFG = {"subagent-lifecycle": {"enabled": True}}

#: capability flag -> the event it gates.
_FLAG_EVENTS = {
    "hook-session-start": "SessionStart",
    "hook-subagent-start": "SubagentStart",
    "hook-subagent-stop": "SubagentStop",
}
_FLAGS = tuple(_FLAG_EVENTS)
_EVENTS = tuple(_FLAG_EVENTS.values())

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


# --- 1. data invariant ------------------------------------------------------


def test_every_provider_declares_the_three_lifecycle_capabilities():
    """Every registered provider carries all three flags explicitly, default false."""
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        for flag in _FLAGS:
            assert flag in caps, f"{name}: missing {flag}"
            assert isinstance(caps[flag], bool), f"{name}.{flag} must be a bool"
            assert caps[flag] is False, (
                f"{name}.{flag} must default to false (opt-in, #1530)"
            )


def test_flags_document_the_doc_url_and_retrieval_date():
    """AC-1530-1: every new flag records its doc URL and retrieval date."""
    header = _CAPABILITIES.read_text(encoding="utf-8").split("capabilities:", 1)[0]
    for flag in _FLAGS:
        assert_flag_documented(
            header, flag, ("https://code.claude.com/docs/en/hooks",))


def test_hook_header_declares_the_three_capabilities():
    """The hook source itself names one capability per mechanic."""
    meta = parse_hook_metadata(_HOOK_SOURCE.read_text(encoding="utf-8"))
    assert meta.get("hook") == "subagent-lifecycle"
    assert meta.get("event") == "SessionStart"
    assert hook_event_capability(meta) == "hook-session-start"
    assert hook_extra_events(meta) == [
        ("SubagentStart", "hook-subagent-start", ""),
        ("SubagentStop", "hook-subagent-stop", ""),
    ]


# --- 2. generator -----------------------------------------------------------


def _sync(project_root: Path, caps: dict, provider: str = "Claude",
          hooks_cfg: dict | None = None, surface_profile: str | None = None) -> None:
    log = SyncLog()
    config = {
        "platforms": [],
        "hooks": hooks_cfg if hooks_cfg is not None else _HOOK_CFG,
    }
    if surface_profile:
        config["provider-options"] = {provider: {"surface-profile": surface_profile}}
    provider_config = load_providers_config(_REPO_ROOT, config if surface_profile else None)
    sync_hooks(
        _REPO_ROOT, project_root, config, log, dry_run=False,
        provider=provider, provider_config=provider_config,
        provider_capabilities=caps,
    )
    sync_hook_lib(
        _REPO_ROOT, project_root, config, log, dry_run=False,
        provider=provider, provider_config=provider_config,
    )


def _settings(project_root: Path) -> dict:
    return json.loads(
        (project_root / ".claude" / "settings.json").read_text(encoding="utf-8")
    )


def _event_entries(settings: dict, event: str) -> list:
    return settings.get("hooks", {}).get(event, [])


def test_default_registers_no_lifecycle_event(tmp_path):
    """AC-1530-2: without opt-in no lifecycle event key appears."""
    _sync(tmp_path, caps={})

    settings = _settings(tmp_path)
    for event in _EVENTS:
        assert _event_entries(settings, event) == [], event
    # The script itself is still deployed (hooks are always copied, like rules).
    assert (tmp_path / ".claude" / "hooks" / "subagent-lifecycle.sh").exists()


def test_disabled_hook_registers_nothing_even_with_flags(tmp_path):
    """Project opt-in stays the first gate: enable is still required."""
    _sync(tmp_path, caps={flag: True for flag in _FLAGS}, hooks_cfg={})

    settings = _settings(tmp_path)
    for event in _EVENTS:
        assert "subagent-lifecycle" not in json.dumps(
            _event_entries(settings, event)
        ), event


@pytest.mark.parametrize("flag", _FLAGS)
def test_non_bool_flag_never_enables(tmp_path, flag):
    """Fail-safe: only a real bool ``true`` opts in (same as commands)."""
    _sync(tmp_path, caps={flag: "true"})

    for event in _EVENTS:
        assert _event_entries(_settings(tmp_path), event) == [], event


@pytest.mark.parametrize("flag,event", sorted(_FLAG_EVENTS.items()))
def test_each_flag_registers_exactly_its_event(tmp_path, flag, event):
    _sync(tmp_path, caps={flag: True})

    settings = _settings(tmp_path)
    entries = _event_entries(settings, event)
    assert entries, f"the opted-in {event} registration is missing"
    assert "subagent-lifecycle" in json.dumps(entries)
    for other in _EVENTS:
        if other != event:
            assert _event_entries(settings, other) == [], other


def test_all_flags_merge_under_one_antigravity_hook_name(tmp_path):
    """A second/third event must not overwrite the first in the hooks.json writer."""
    _sync(tmp_path, caps={flag: True for flag in _FLAGS}, provider="Gemini",
          surface_profile="antigravity")

    hooks_json = json.loads(
        (tmp_path / ".agents" / "hooks.json").read_text(encoding="utf-8")
    )
    assert set(hooks_json["subagent-lifecycle"]) == set(_EVENTS)


# --- 3. script behaviour ----------------------------------------------------


def _deploy(tmp_path: Path, caps: dict | None = None) -> Path:
    _sync(tmp_path, caps=caps or {})
    return tmp_path / ".claude" / "hooks" / "subagent-lifecycle.sh"


def _run(hook: Path, payload: dict, cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key in ("AM_PROJECT_DIR",):
        env.pop(key, None)
    env["AM_PROJECT_DIR"] = str(cwd)
    return subprocess.run(
        [_BASH, str(hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        timeout=60,
    )


def _context(result: subprocess.CompletedProcess, event: str) -> str:
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    specific = output["hookSpecificOutput"]
    assert specific["hookEventName"] == event
    return specific["additionalContext"]


def test_session_start_injects_pending_tasks(tmp_path):
    hook = _deploy(tmp_path)
    pending = tmp_path / ".claude" / "pending-tasks.md"
    pending.parent.mkdir(parents=True, exist_ok=True)
    pending.write_text(
        "# Ausstehende Lifecycle-Tasks\n\n- [ ] **agent-meta-manager** run sync.py\n",
        encoding="utf-8",
    )

    payload = {"hook_event_name": "SessionStart", "source": "startup",
               "cwd": str(tmp_path)}
    context = _context(_run(hook, payload, tmp_path), "SessionStart")
    assert "run sync.py" in context
    assert "pending-tasks.md" in context


def test_session_start_ignores_a_missing_or_resolved_file(tmp_path):
    hook = _deploy(tmp_path)
    payload = {"hook_event_name": "SessionStart", "source": "startup",
               "cwd": str(tmp_path)}

    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""

    pending = tmp_path / ".claude" / "pending-tasks.md"
    pending.parent.mkdir(parents=True, exist_ok=True)
    pending.write_text("# Ausstehende Lifecycle-Tasks\n\n- [x] done\n", encoding="utf-8")
    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "", "a resolved file must not be injected"


def test_project_root_falls_back_to_the_payload_cwd(tmp_path):
    """Without the adapter anchor, the payload cwd walk-up finds the project."""
    hook = _deploy(tmp_path)
    (tmp_path / ".meta-config").mkdir(exist_ok=True)
    pending = tmp_path / ".claude" / "pending-tasks.md"
    pending.write_text("- [ ] from-cwd\n", encoding="utf-8")
    env = dict(os.environ)
    env.pop("AM_PROJECT_DIR", None)

    result = subprocess.run(
        [_BASH, str(hook)],
        input=json.dumps({"hook_event_name": "SessionStart",
                          "cwd": str(tmp_path)}),
        capture_output=True, text=True, cwd=str(tmp_path), env=env, timeout=60,
    )
    assert "from-cwd" in _context(result, "SessionStart")


def test_relative_payload_cwd_outside_a_project_terminates(tmp_path):
    """Review finding: a relative cwd (".") must not loop the root walk-up."""
    hook = _deploy(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    env = dict(os.environ)
    env.pop("AM_PROJECT_DIR", None)

    result = subprocess.run(
        [_BASH, str(hook)],
        input=json.dumps({"hook_event_name": "SessionStart", "cwd": "."}),
        capture_output=True, text=True, cwd=str(elsewhere), env=env, timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_subagent_start_injects_the_role_extension(tmp_path):
    hook = _deploy(tmp_path)
    ext_dir = tmp_path / ".claude" / "3-project"
    ext_dir.mkdir(parents=True)
    (ext_dir / "am-senior-developer-ext.md").write_text(
        "PROJECT-EXT-MARKER\n", encoding="utf-8")

    payload = {"hook_event_name": "SubagentStart", "agent_type": "senior-developer",
               "agent_id": "agent-1", "cwd": str(tmp_path)}
    context = _context(_run(hook, payload, tmp_path), "SubagentStart")
    assert "PROJECT-EXT-MARKER" in context


def test_subagent_start_accepts_the_bare_extension_name(tmp_path):
    hook = _deploy(tmp_path)
    ext_dir = tmp_path / ".claude" / "3-project"
    ext_dir.mkdir(parents=True)
    (ext_dir / "senior-developer-ext.md").write_text("BARE-MARKER\n", encoding="utf-8")

    payload = {"hook_event_name": "SubagentStart", "agent_type": "senior-developer"}
    context = _context(_run(hook, payload, tmp_path), "SubagentStart")
    assert "BARE-MARKER" in context


@pytest.mark.parametrize("agent_type", [
    "Explore",                      # built-in, no extension
    "my-plugin:reviewer",           # plugin-scoped: not a plain role name
    "../../etc/passwd",             # path traversal attempt
    "",                             # missing field
])
def test_subagent_start_ignores_unknown_or_unsafe_agent_types(tmp_path, agent_type):
    hook = _deploy(tmp_path)
    ext_dir = tmp_path / ".claude" / "3-project"
    ext_dir.mkdir(parents=True)
    (ext_dir / "am-senior-developer-ext.md").write_text("X\n", encoding="utf-8")

    result = _run(hook, {"hook_event_name": "SubagentStart",
                         "agent_type": agent_type}, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def test_subagent_start_is_ambiguous_safe(tmp_path):
    """Two candidates for the same role: inject nothing instead of guessing."""
    hook = _deploy(tmp_path)
    ext_dir = tmp_path / ".claude" / "3-project"
    ext_dir.mkdir(parents=True)
    (ext_dir / "am-senior-developer-ext.md").write_text("A\n", encoding="utf-8")
    (ext_dir / "zz-senior-developer-ext.md").write_text("B\n", encoding="utf-8")

    result = _run(hook, {"hook_event_name": "SubagentStart",
                         "agent_type": "senior-developer"}, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


@pytest.mark.parametrize("message", [
    "I changed some files.",
    "RESULT: done\nARTIFACTS: src/x.py",
])
def test_subagent_stop_blocks_a_report_without_status(tmp_path, message):
    hook = _deploy(tmp_path)
    payload = {"hook_event_name": "SubagentStop", "stop_hook_active": False,
               "agent_type": "senior-developer", "last_assistant_message": message}

    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    assert "STATUS" in decision["reason"]


@pytest.mark.parametrize("message", [
    "STATUS: done\nRESULT: implemented",
    "work summary\n\nSTATUS: partial",
    "**STATUS:** failed",
    "STATUS: blocked",
    "STATUS: escalate",
])
def test_subagent_stop_allows_a_report_with_status(tmp_path, message):
    hook = _deploy(tmp_path)
    payload = {"hook_event_name": "SubagentStop", "stop_hook_active": False,
               "last_assistant_message": message}

    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def test_subagent_stop_never_blocks_twice(tmp_path):
    """stop_hook_active marks the run caused by the gate: allow it."""
    hook = _deploy(tmp_path)
    payload = {"hook_event_name": "SubagentStop", "stop_hook_active": True,
               "last_assistant_message": "no status line"}

    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


@pytest.mark.parametrize("payload", [
    {"hook_event_name": "SubagentStop"},                      # missing message
    {"hook_event_name": "SubagentStop", "last_assistant_message": "   "},  # empty
    {},                                                       # missing event
    {"hook_event_name": "SomethingElse"},                      # unknown event
])
def test_missing_fields_fail_open(tmp_path, payload):
    hook = _deploy(tmp_path)
    result = _run(hook, payload, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""
