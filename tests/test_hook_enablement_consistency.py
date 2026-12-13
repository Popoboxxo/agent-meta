"""Unit tests for lib.consistency.hook_drift.check_hook_enablement_consistency
(#712 + #714): a hook that SHOULD be active (enabled_by_default header or a
project.yaml hooks.<name>.enabled override) but is missing from disk and/or
unregistered in settings.json currently fails OPEN -- the tool call it should
guard goes through unguarded, silently.
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.hook_drift import check_hook_enablement_consistency
from lib.consistency.report import Severity

_HOOK_SOURCE = """\
#!/bin/bash
# hook: my-guard
# version: 1.0.0
# event: PreToolUse
# enabled_by_default: {enabled}
exit 0
"""

_PROVIDER_CONFIG = {
    "Claude": {"hooks_dir": ".claude/hooks", "settings_file": ".claude/settings.json"},
}
_CONFIG = {"platforms": []}


def _write_source(agent_meta_root: Path, name: str, enabled: str = "true") -> None:
    d = agent_meta_root / "hooks" / "1-generic"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(_HOOK_SOURCE.format(enabled=enabled), encoding="utf-8")


def _write_managed(project_root: Path, names: list[str]) -> Path:
    d = project_root / ".claude" / "hooks"
    d.mkdir(parents=True, exist_ok=True)
    (d / ".agent-meta-managed").write_text("\n".join(names) + "\n", encoding="utf-8")
    return d


def _write_settings(project_root: Path, commands: list[str]) -> None:
    hooks = [{"hooks": [{"type": "command", "command": c}]} for c in commands]
    settings_dir = project_root / ".claude"
    settings_dir.mkdir(parents=True, exist_ok=True)
    import json
    (settings_dir / "settings.json").write_text(
        json.dumps({"hooks": {"PreToolUse": hooks}}), encoding="utf-8"
    )


def test_enabled_hook_missing_from_disk_is_an_error(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    _write_managed(project_root, ["my-guard.sh"])  # deployed per index, but...
    _write_settings(project_root, ["bash .claude/hooks/my-guard.sh"])
    # ... the file itself was never actually written to disk.

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert findings[0].check == "hooks.enabled-but-missing-file"
    assert "my-guard.sh" in findings[0].message


def test_enabled_hook_deployed_but_not_registered_is_an_error(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = _write_managed(project_root, ["my-guard.sh"])
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    _write_settings(project_root, [])  # settings.json has no entry for it

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert findings[0].check == "hooks.enabled-but-not-registered"


def test_enabled_and_registered_hook_has_no_findings(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = _write_managed(project_root, ["my-guard.sh"])
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    _write_settings(project_root, ["bash .claude/hooks/my-guard.sh"])

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


def test_anchored_registration_is_recognised_as_registered(tmp_path):
    """Issue #851: once the cwd-independent anchored form is deployed, the
    consistency check must still recognise the hook as registered (the parser
    is the inverse of the anchored writer, not of the legacy form only)."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = _write_managed(project_root, ["my-guard.sh"])
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    _write_settings(
        project_root, ["bash ${CLAUDE_PROJECT_DIR}/.claude/hooks/my-guard.sh"]
    )

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == [], findings


def test_disabled_by_default_hook_is_never_flagged(tmp_path):
    # This is the #714 "false reproduction" case: enabled_by_default:false and
    # no project.yaml opt-in is normal "copied but not enabled" state.
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "graphify-read-guard.sh", enabled="false")
    hooks_dir = _write_managed(project_root, ["graphify-read-guard.sh"])
    (hooks_dir / "graphify-read-guard.sh").write_text(
        _HOOK_SOURCE.format(enabled="false"), encoding="utf-8"
    )
    _write_settings(project_root, [])  # correctly not registered

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


def test_antigravity_protocol_registration_is_read_from_hooks_config_file(tmp_path):
    # Provider-agnostic (#712/#714): a provider whose hook_protocol is
    # antigravity-hooks-json registers hooks as top-level keys in its
    # hooks_config_file, NOT as `bash <dir>/<file>` in settings.json.
    # Applying the Claude convention to it would false-positive. Mirrors the
    # real Gemini config in config/ai-providers.yaml.
    import json

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = project_root / ".agents" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / ".agent-meta-managed").write_text("my-guard.sh\n", encoding="utf-8")
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    (project_root / ".agents" / "hooks.json").write_text(
        json.dumps({"my-guard": {"PreToolUse": []}}), encoding="utf-8"
    )
    provider_config = {
        "Gemini": {
            "hooks_dir": ".agents/hooks",
            "settings_file": ".gemini/settings.json",
            "hook_protocol": "antigravity-hooks-json",
            "hooks_config_file": ".agents/hooks.json",
        }
    }

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, provider_config)

    assert findings == []


def test_antigravity_protocol_unregistered_hook_is_still_flagged(tmp_path):
    import json

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = project_root / ".agents" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / ".agent-meta-managed").write_text("my-guard.sh\n", encoding="utf-8")
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    (project_root / ".agents" / "hooks.json").write_text(json.dumps({}), encoding="utf-8")
    provider_config = {
        "Gemini": {
            "hooks_dir": ".agents/hooks",
            "settings_file": ".gemini/settings.json",
            "hook_protocol": "antigravity-hooks-json",
            "hooks_config_file": ".agents/hooks.json",
        }
    }

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, provider_config)

    assert len(findings) == 1
    assert findings[0].check == "hooks.enabled-but-not-registered"


def test_gemini_cli_protocol_registration_is_read_from_settings_file(tmp_path):
    """#1430 IC-7: the event-keyed `hooks` block in settings_file is the
    registration artifact for GEMINI_CLI_HOOK_PROTOCOL -- a deployed hook
    registered there is not flagged, and an unregistered one is."""
    import json

    from lib.providers import GEMINI_CLI_HOOK_PROTOCOL

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-guard.sh", enabled="true")
    hooks_dir = project_root / ".gemini" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / ".agent-meta-managed").write_text("my-guard.sh\n", encoding="utf-8")
    (hooks_dir / "my-guard.sh").write_text(_HOOK_SOURCE.format(enabled="true"), encoding="utf-8")
    settings = project_root / ".gemini" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    provider_config = {"Gemini": {
        "hooks_dir": ".gemini/hooks",
        "settings_file": ".gemini/settings.json",
        "hook_protocol": GEMINI_CLI_HOOK_PROTOCOL,
    }}

    settings.write_text(json.dumps({"hooks": {"BeforeTool": [
        {"hooks": [{"type": "command", "command": "bash .gemini/hooks/my-guard.sh"}]}]}}),
        encoding="utf-8")
    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, provider_config)
    assert findings == [], findings

    settings.write_text(json.dumps({"hooks": {}}), encoding="utf-8")
    findings = check_hook_enablement_consistency(project_root, agent_meta_root, _CONFIG, provider_config)
    assert len(findings) == 1
    assert findings[0].check == "hooks.enabled-but-not-registered"


def test_project_yaml_opt_in_override_is_respected(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "dod-push-check.sh", enabled="false")
    _write_managed(project_root, ["dod-push-check.sh"])  # not deployed, no settings entry
    _write_settings(project_root, [])
    config = {"platforms": [], "hooks": {"dod-push-check": {"enabled": True}}}

    findings = check_hook_enablement_consistency(project_root, agent_meta_root, config, _PROVIDER_CONFIG)

    assert len(findings) == 1
    assert findings[0].check == "hooks.enabled-but-missing-file"


# ---------------------------------------------------------------------------
# Capability-gated events (#1529/#1530): mirrors sync_hooks' registration
# ---------------------------------------------------------------------------

_GATED_HOOK_SOURCE = """\
#!/bin/bash
# hook: my-lifecycle
# version: 1.0.0
# event: SessionStart
# event_capability: hook-session-start
# extra_events: SubagentStart=hook-subagent-start
# enabled_by_default: true
exit 0
"""


def _write_gated_source(agent_meta_root: Path) -> None:
    d = agent_meta_root / "hooks" / "1-generic"
    d.mkdir(parents=True, exist_ok=True)
    (d / "my-lifecycle.sh").write_text(_GATED_HOOK_SOURCE, encoding="utf-8")


def _write_capabilities(agent_meta_root: Path, flags: dict) -> None:
    d = agent_meta_root / "config"
    d.mkdir(parents=True, exist_ok=True)
    lines = ["capabilities:", "  Claude:"]
    lines += [f"    {key}: {str(value).lower()}" for key, value in flags.items()]
    (d / "provider-capabilities.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _gated_project(tmp_path: Path, flags: dict):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_gated_source(agent_meta_root)
    _write_capabilities(agent_meta_root, flags)
    hooks_dir = _write_managed(project_root, ["my-lifecycle.sh"])
    (hooks_dir / "my-lifecycle.sh").write_text(_GATED_HOOK_SOURCE, encoding="utf-8")
    _write_settings(project_root, [])
    config = {"platforms": [], "hooks": {"my-lifecycle": {"enabled": True}}}
    return project_root, agent_meta_root, config


def test_all_events_capability_gated_off_is_not_flagged(tmp_path):
    """Enabled hook, but every event is gated off for the provider: not drift."""
    project_root, agent_meta_root, config = _gated_project(
        tmp_path, {"hook-session-start": False, "hook-subagent-start": False})

    findings = check_hook_enablement_consistency(
        project_root, agent_meta_root, config, _PROVIDER_CONFIG)

    assert findings == [], [f.check for f in findings]


def test_capability_on_but_unregistered_is_still_flagged(tmp_path):
    """With one flag on, a missing registration stays an error (#714)."""
    project_root, agent_meta_root, config = _gated_project(
        tmp_path, {"hook-session-start": False, "hook-subagent-start": True})

    findings = check_hook_enablement_consistency(
        project_root, agent_meta_root, config, _PROVIDER_CONFIG)

    assert len(findings) == 1
    assert findings[0].check == "hooks.enabled-but-not-registered"


def test_missing_file_is_reported_even_when_capability_gated_off(tmp_path):
    """The missing-file check (#712) is not capability-gated: a vanished guard
    script fails open regardless of which events would be registered."""
    project_root, agent_meta_root, config = _gated_project(
        tmp_path, {"hook-session-start": False, "hook-subagent-start": False})
    (project_root / ".claude" / "hooks" / "my-lifecycle.sh").unlink()

    findings = check_hook_enablement_consistency(
        project_root, agent_meta_root, config, _PROVIDER_CONFIG)

    assert [finding.check for finding in findings] == [
        "hooks.enabled-but-missing-file"]


# ---------------------------------------------------------------------------
# viz-log: same authority as sync_hooks (spec #1479, Rev. 1.5, AC-1479.6(b))
# ---------------------------------------------------------------------------

_VIZ_LOG_SOURCE = """\
#!/bin/bash
# hook: viz-log
# version: 1.2.0
# event: PreToolUse
# enabled_by_default: false
exit 0
"""


def _write_viz_log(agent_meta_root: Path, project_root: Path) -> None:
    source_dir = agent_meta_root / "hooks" / "1-generic"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "viz-log.sh").write_text(_VIZ_LOG_SOURCE, encoding="utf-8")
    hooks_dir = _write_managed(project_root, ["viz-log.sh"])
    (hooks_dir / "viz-log.sh").write_text(_VIZ_LOG_SOURCE, encoding="utf-8")


def test_viz_log_explicit_enable_without_required_source_is_not_flagged(tmp_path):
    """An intentionally unregistered viz-log is not 'enabled but not registered'."""
    cases = [
        {"enabled": True, "mode": "full", "event_source": "mcp"},
        {"enabled": True, "mode": "full", "event_source": "none"},
        {"enabled": True, "mode": "off", "event_source": "hook"},
        {"enabled": True, "mode": "static", "event_source": "hook"},
        {"enabled": False, "mode": "full", "event_source": "hook"},
    ]
    for viz_cfg in cases:
        agent_meta_root = tmp_path / ("agent-meta-" + "-".join(
            str(v) for v in viz_cfg.values()))
        project_root = agent_meta_root / "project"
        _write_viz_log(agent_meta_root, project_root)
        _write_settings(project_root, [])  # intentionally not registered
        config = {
            "platforms": [],
            "viz": viz_cfg,
            "hooks": {"viz-log": {"enabled": True}},
        }

        findings = check_hook_enablement_consistency(
            project_root, agent_meta_root, config, _PROVIDER_CONFIG)

        assert findings == [], (viz_cfg, [f.check for f in findings])


def test_viz_log_required_but_unregistered_is_still_flagged(tmp_path):
    """When the helper is true, the #714 guard still fires."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = agent_meta_root / "project"
    _write_viz_log(agent_meta_root, project_root)
    _write_settings(project_root, [])
    config = {
        "platforms": [],
        "viz": {"enabled": True, "mode": "full", "event_source": "hook"},
        "hooks": {"viz-log": {"enabled": True}},
    }

    findings = check_hook_enablement_consistency(
        project_root, agent_meta_root, config, _PROVIDER_CONFIG)

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert findings[0].check == "hooks.enabled-but-not-registered"
