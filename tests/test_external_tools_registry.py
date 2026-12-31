"""Tests for the external dev-tool registry (scripts/lib/external_tools.py).

Mirrors tests/test_mcp_config.py: tmp_path fixtures, a real SyncLog. Covers the
3-source registry merge, activation resolution (explicit list vs.
enabled-by-default vs. explicit enabled: false override), rule-file writing via
write_checked (content + footer), the missing-hook warning, and provider-skip.
"""

from pathlib import Path

import pytest
import yaml

from scripts.lib.external_tools import (
    generate_external_tool_artifacts,
    load_external_tools_registry,
    resolve_active_external_tools,
    resolve_injection_path,
)
# _tool_is_active moved to the registry_query core (issue #478) — import it
# from its new canonical home.
from scripts.lib.registry_query import _tool_is_active  # noqa: E402
from scripts.lib.io import SyncError
from scripts.lib.log import SyncLog


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_framework_registry(agent_meta_root: Path, tools: dict) -> None:
    # load_external_tools_registry now sources from the unified
    # config/plugin-catalog.yaml (kind: cli-tool slice) instead of the old
    # config/external-tools-registry.yaml — see scripts/lib/plugins.py.
    plugins = {name: {**tdef, "kind": "cli-tool"} for name, tdef in tools.items()}
    _write(
        agent_meta_root / "config" / "plugin-catalog.yaml",
        yaml.dump({"version": "1.0.0", "plugins": plugins}),
    )


# ---------------------------------------------------------------------------
# Registry loading / merge
# ---------------------------------------------------------------------------

def test_load_registry_merges_three_sources(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "description": "framework desc",
            "enabled-by-default": False,
            "rule-content": "framework body",
        }
    })
    # Project-level catalog override overrides the description.
    _write(
        project_root / ".meta-config" / "plugin-catalog.yaml",
        yaml.dump({"plugins": {"graphify": {"description": "project-file desc"}}}),
    )
    # Inline project.yaml override wins over both for enabled-by-default.
    config = {"plugin-catalog": {"graphify": {"enabled-by-default": True}}}

    registry = load_external_tools_registry(agent_meta_root, config, project_root)

    assert registry["graphify"]["description"] == "project-file desc"
    assert registry["graphify"]["enabled-by-default"] is True
    # Untouched key survives the deep-merge.
    assert registry["graphify"]["rule-content"] == "framework body"


def test_load_registry_empty_when_missing(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    assert load_external_tools_registry(agent_meta_root) == {}


# ---------------------------------------------------------------------------
# _tool_is_active precedence
# ---------------------------------------------------------------------------

def test_tool_is_active_explicit_enable_wins_over_default_false():
    assert _tool_is_active(
        "graphify",
        {"enabled-by-default": False},
        {"graphify": {"enabled": True}},
    ) is True


def test_tool_is_active_explicit_disable_wins_over_default_true():
    assert _tool_is_active(
        "graphify",
        {"enabled-by-default": True},
        {"graphify": {"enabled": False}},
    ) is False


def test_tool_is_active_falls_back_to_default():
    assert _tool_is_active("graphify", {"enabled-by-default": True}, {}) is True
    assert _tool_is_active("graphify", {"enabled-by-default": False}, {}) is False


def test_tool_is_active_defaults_false_when_no_flag():
    assert _tool_is_active("graphify", {}, {}) is False


# ---------------------------------------------------------------------------
# resolve_active_external_tools
# ---------------------------------------------------------------------------

def test_resolve_explicit_flat_list_activates_default_off_tool(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    _write_framework_registry(agent_meta_root, {
        "graphify": {"enabled-by-default": False, "rule-content": "x"},
    })
    config = {"external-tools": ["graphify"]}
    assert resolve_active_external_tools(config, agent_meta_root) == ["graphify"]


def test_resolve_enabled_by_default_without_explicit_list(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    _write_framework_registry(agent_meta_root, {
        "always-on": {"enabled-by-default": True, "rule-content": "x"},
        "opt-in": {"enabled-by-default": False, "rule-content": "y"},
    })
    assert resolve_active_external_tools({}, agent_meta_root) == ["always-on"]


def test_resolve_explicit_disable_overrides_default_on(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    _write_framework_registry(agent_meta_root, {
        "always-on": {"enabled-by-default": True, "rule-content": "x"},
    })
    config = {"external-tools": {"always-on": {"enabled": False}}}
    assert resolve_active_external_tools(config, agent_meta_root) == []


def test_resolve_skips_tool_absent_from_registry(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    _write_framework_registry(agent_meta_root, {
        "graphify": {"enabled-by-default": False, "rule-content": "x"},
    })
    config = {"external-tools": ["graphify", "ghost-tool"]}
    assert resolve_active_external_tools(config, agent_meta_root) == ["graphify"]


# ---------------------------------------------------------------------------
# generate_external_tool_artifacts — rule file writing
# ---------------------------------------------------------------------------

def test_generate_writes_rule_file_with_content_and_footer(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "description": "graphify desc",
            "enabled-by-default": False,
            "rule-content": "## graphify\nUse the graphify CLI.",
        },
    })
    config = {"external-tools": ["graphify"]}
    provider_config = {"Claude": {"has_rules": True}}
    log = SyncLog()

    generate_external_tool_artifacts(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    rule_path = project_root / ".claude" / "rules" / "tool-graphify.md"
    assert rule_path.exists()
    text = rule_path.read_text(encoding="utf-8")
    assert "# External Tool: graphify" in text
    assert "> graphify desc" in text
    assert "## graphify" in text
    assert "Use the graphify CLI." in text
    assert (
        "*Generiert von agent-meta aus `config/external-tools-registry.yaml` — "
        "nicht manuell bearbeiten.*"
    ) in text


def test_generate_is_idempotent_second_run_skips(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {"enabled-by-default": True, "rule-content": "body"},
    })
    provider_config = {"Claude": {"has_rules": True}}

    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, SyncLog(),
        dry_run=False, provider="Claude",
    )
    log2 = SyncLog()
    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, log2,
        dry_run=False, provider="Claude",
    )
    assert bool(log2.unchanged)


def test_generate_warns_on_missing_declared_hook(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "enabled-by-default": True,
            "rule-content": "body",
            "hooks": ["graphify-search-guard"],  # no .sh file created
        },
    })
    provider_config = {"Claude": {"has_rules": True}}
    log = SyncLog()

    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, log,
        dry_run=False, provider="Claude",
    )
    assert any("graphify-search-guard" in w and "not found" in w for w in log.warnings)


def test_generate_no_warning_when_declared_hook_present(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "enabled-by-default": True,
            "rule-content": "body",
            "hooks": ["graphify-search-guard"],
        },
    })
    _write(agent_meta_root / "hooks" / "0-external" / "graphify-search-guard.sh", "#!/bin/bash\nexit 0\n")
    provider_config = {"Claude": {"has_rules": True}}
    log = SyncLog()

    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, log,
        dry_run=False, provider="Claude",
    )
    assert not any("not found" in w for w in log.warnings)


def test_generate_provider_skip_excludes_provider(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "enabled-by-default": True,
            "rule-content": "body",
            "provider-skip": ["Claude"],
        },
    })
    provider_config = {"Claude": {"has_rules": True}}
    log = SyncLog()

    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, log,
        dry_run=False, provider="Claude",
    )
    assert not (project_root / ".claude" / "rules" / "tool-graphify.md").exists()


def test_generate_skips_rule_file_for_provider_without_rules(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {"enabled-by-default": True, "rule-content": "body"},
    })
    # has_rules: False (e.g. Opencode) — rule content is embedded elsewhere.
    provider_config = {"Opencode": {"has_rules": False}}
    log = SyncLog()

    generate_external_tool_artifacts(
        agent_meta_root, project_root, {}, provider_config, log,
        dry_run=False, provider="Opencode",
    )
    assert not (project_root / ".claude" / "rules" / "tool-graphify.md").exists()


def test_embedded_rule_channel_requires_has_rules_false(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {"enabled-by-default": True, "rule-content": "body"},
    })
    _write(
        agent_meta_root / "config" / "provider-capabilities.yaml",
        yaml.dump({
            "capabilities": {
                "Synthetic": {
                    "has_rules": True,
                    "skills_dir": ".synth/skills",
                    "rules_read_channels": ["skills"],
                },
            },
        }),
    )
    provider_config = {
        "Synthetic": {"has_rules": True, "skills_dir": ".synth/skills"},
    }
    config = {"rules": {"tool-graphify": {"embed": False}}}

    generate_external_tool_artifacts(
        agent_meta_root, project_root, config, provider_config, SyncLog(),
        dry_run=False, provider="Synthetic",
    )

    assert (project_root / ".claude" / "rules" / "tool-graphify.md").exists()
    assert not (
        project_root / ".synth" / "skills" / "tool-graphify" / "SKILL.md"
    ).exists()


# ---------------------------------------------------------------------------
# permitted-injections validation
# ---------------------------------------------------------------------------

def test_permitted_injections_skill_requires_name(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "description": "d",
            "permitted-injections": [{"kind": "skill", "path": ".claude/skills/graphify"}],
        }
    })
    with pytest.raises(SyncError, match="requires 'name'"):
        load_external_tools_registry(agent_meta_root, {}, project_root)


def test_permitted_injections_config_requires_path(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "description": "d",
            "permitted-injections": [{"kind": "config", "name": "graphify"}],
        }
    })
    with pytest.raises(SyncError, match="requires 'path'"):
        load_external_tools_registry(agent_meta_root, {}, project_root)


def test_permitted_injections_valid_entry_passes(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {
        "graphify": {
            "description": "d",
            "permitted-injections": [{"kind": "skill", "name": "graphify"}],
        }
    })
    registry = load_external_tools_registry(agent_meta_root, {}, project_root)
    assert registry["graphify"]["permitted-injections"] == [{"kind": "skill", "name": "graphify"}]


# ---------------------------------------------------------------------------
# resolve_injection_path
# ---------------------------------------------------------------------------

def test_resolve_injection_path_skill(tmp_path):
    pc = {"skills_dir": ".claude/skills"}
    entry = {"kind": "skill", "name": "graphify"}
    result = resolve_injection_path(entry, pc, tmp_path)
    assert result == (tmp_path / ".claude" / "skills" / "graphify").resolve()


def test_resolve_injection_path_config_uses_path_verbatim(tmp_path):
    pc = {}
    entry = {"kind": "config", "path": ".claude/settings.json"}
    result = resolve_injection_path(entry, pc, tmp_path)
    assert result == (tmp_path / ".claude" / "settings.json").resolve()


def test_resolve_injection_path_defaults_without_explicit_dir(tmp_path):
    pc = {}  # no hooks_dir set — must fall back to .claude/hooks
    entry = {"kind": "hook", "name": "graphify-guard.sh"}
    result = resolve_injection_path(entry, pc, tmp_path)
    assert result == (tmp_path / ".claude" / "hooks" / "graphify-guard.sh").resolve()


# ---------------------------------------------------------------------------
# _generate_tool_rule_content with permitted-injections rendering
# ---------------------------------------------------------------------------

def test_rule_content_renders_permitted_injections(tmp_path):
    from scripts.lib.external_tools import _generate_tool_rule_content
    tool_def = {
        "description": "d",
        "permitted-injections": [
            {"kind": "skill", "name": "graphify", "description": "Claude-Code-Skill"},
        ],
    }
    content = _generate_tool_rule_content(
        "graphify", tool_def, pc={"skills_dir": ".claude/skills"}, project_root=tmp_path
    )
    assert "## Erlaubte Injektionen" in content
    assert ".claude/skills/graphify" in content
    assert "Claude-Code-Skill" in content


def test_rule_content_omits_section_when_no_injections(tmp_path):
    from scripts.lib.external_tools import _generate_tool_rule_content
    content = _generate_tool_rule_content(
        "graphify", {"description": "d"}, pc={}, project_root=tmp_path
    )
    assert "## Erlaubte Injektionen" not in content


# ---------------------------------------------------------------------------
# scan_injection_drift
# ---------------------------------------------------------------------------

def test_scan_injection_drift_flags_unexplained_skill_dir(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {"graphify": {"description": "d", "enabled-by-default": True}})
    # No permitted-injections declared — the skill dir below is unexplained.
    skills_dir = project_root / ".claude" / "skills" / "graphify"
    skills_dir.mkdir(parents=True)
    (skills_dir / "SKILL.md").write_text("x", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/skills/graphify" in paths


def test_scan_injection_drift_clean_when_declared(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {"graphify": {
        "description": "d", "enabled-by-default": True,
        "permitted-injections": [{"kind": "skill", "name": "graphify"}],
    }})
    skills_dir = project_root / ".claude" / "skills" / "graphify"
    skills_dir.mkdir(parents=True)
    (skills_dir / "SKILL.md").write_text("x", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    assert findings["Claude"] == []


def test_scan_injection_drift_flags_loose_root_file(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    infra_root = project_root / ".claude"
    infra_root.mkdir(parents=True)
    (infra_root / "CLAUDE.md").write_text("rogue block", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
        "settings_file": ".claude/settings.json",
        "pending_tasks_file": ".claude/pending-tasks.md",
        "extension_dir": ".claude/3-project", "snippets_dir": ".claude/snippets",
        "artifact_dir": ".claude/artifacts",
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/CLAUDE.md" in paths


def test_scan_injection_drift_flags_stray_agent_file(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    agents_dir = project_root / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "rogue-role.md").write_text("x", encoding="utf-8")
    # A real agent-meta-managed role stays unflagged.
    (agents_dir / "developer.md").write_text("x", encoding="utf-8")
    (agents_dir / ".agent-meta-managed").write_text("developer.md\n", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/agents/rogue-role.md" in paths
    assert ".claude/agents/developer.md" not in paths


@pytest.mark.parametrize("suffix", ["sync-backup", "user-backup"])
def test_scan_injection_drift_ignores_sync_backup_siblings(tmp_path, suffix):
    """`<file>.sync-backup-<ts>` / `.user-backup-<ts>` siblings written by the backup-first cleanup
    are agent-meta's own ephemeral safety copies, never foreign injections —
    so they must not be flagged. A genuine stray artifact in the same dirs
    still is (proves the exclusion is not a blanket ignore)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})

    agents_dir = project_root / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "developer.md").write_text("x", encoding="utf-8")
    (agents_dir / ".agent-meta-managed").write_text("developer.md\n", encoding="utf-8")
    (agents_dir / f"developer.md.{suffix}-20260913-155157").write_text("b", encoding="utf-8")
    (agents_dir / "rogue-role.md").write_text("x", encoding="utf-8")

    rules_dir = project_root / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "some-rule.md").write_text("x", encoding="utf-8")
    (rules_dir / f"some-rule.md.{suffix}-20260913-155157").write_text("b", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
        "has_rules": True,
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert f".claude/agents/developer.md.{suffix}-20260913-155157" not in paths
    assert f".claude/rules/some-rule.md.{suffix}-20260913-155157" not in paths
    assert ".claude/agents/rogue-role.md" in paths
    assert ".claude/rules/some-rule.md" in paths


def test_scan_injection_drift_excuses_providers_own_context_file_inside_rules_dir(tmp_path):
    """Continue's context_file lives INSIDE its own rules_dir (unlike every
    other provider, whose context-file equivalent lives at the project
    root) — it must never read as a foreign injection (issue: found via the
    2026-09-07 scenario simulation, docs/testing/manual-test-scenarios.md
    Szenario 2)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    rules_dir = project_root / ".continue" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "project-context.md").write_text("context", encoding="utf-8")
    # A genuinely foreign file in the same directory must still be flagged —
    # the exclusion is scoped to the exact context_file path, not the dir.
    (rules_dir / "rogue.md").write_text("x", encoding="utf-8")

    provider_config = {"Continue": {
        "skills_dir": ".continue/skills", "agents_dir": ".continue/agents",
        "has_rules": True, "rules_dir": ".continue/rules",
        "context_file": ".continue/rules/project-context.md",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Continue"]}, provider_config,
    )
    paths = [f["path"] for f in findings["Continue"]]
    assert ".continue/rules/project-context.md" not in paths
    assert ".continue/rules/rogue.md" in paths


def test_scan_injection_drift_excuses_its_own_report_file(tmp_path):
    """external-tools-drift.md (the scanner's own report, written by
    render_injection_drift_artifacts when findings exist) must not become a
    drift finding itself on the next sync — a self-referential false
    positive found alongside the Continue context_file bug (2026-09-07
    scenario simulation)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    rules_dir = project_root / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "external-tools-drift.md").write_text("# drift report", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
        "has_rules": True, "rules_dir": ".claude/rules",
    }}
    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/rules/external-tools-drift.md" not in paths


def test_scan_injection_drift_skips_hook_and_rule_dirs_without_capability(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    # Unmanaged content in Claude's real hooks/rules dirs.
    hooks_dir = project_root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "some-hook.sh").write_text("x", encoding="utf-8")
    rules_dir = project_root / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "some-rule.md").write_text("x", encoding="utf-8")

    # Opencode: has_hooks/has_rules False, no hooks_dir/rules_dir key at all
    # (mirrors config/ai-providers.yaml:134-135) — must not fall through to
    # Claude's ".claude/hooks"/".claude/rules" defaults and misattribute them.
    provider_config = {"Opencode": {
        "skills_dir": ".opencode/skills",
        "agents_dir": ".opencode/agents",
        "has_hooks": False,
        "has_rules": False,
    }}
    # scan_injection_drift only scans providers CONFIGURED for the project
    # (resolve_providers), so declare Opencode as this project's provider.
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Opencode"]}, provider_config)
    assert findings["Opencode"] == []


def test_scan_injection_drift_infra_root_excuses_agent_memory_and_provider_settings_local(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    infra_root = project_root / ".continue"
    infra_root.mkdir(parents=True)
    (infra_root / "agent-memory").mkdir()
    (infra_root / "agent-memory-local").mkdir()
    (infra_root / "config.local.yaml").write_text("x", encoding="utf-8")

    provider_config = {"Continue": {
        "skills_dir": ".continue/skills",
        "agents_dir": ".continue/agents",
        "settings_local_file": ".continue/config.local.yaml",
    }}
    # scan_injection_drift only scans providers CONFIGURED for the project
    # (resolve_providers), so declare Continue as this project's provider.
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Continue"]}, provider_config)
    assert findings["Continue"] == []


# ---------------------------------------------------------------------------
# render_injection_drift_artifacts
# ---------------------------------------------------------------------------

def test_scan_injection_drift_excuses_agent_meta_state_file(tmp_path):
    """`.claude/agent-meta-state.json` / `.opencode/agent-meta-state.json` are
    isolation.py's own companion trackers (carry the "agent-meta managed"
    marker) — never foreign injections (issue #802)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    (project_root / ".claude").mkdir(parents=True)
    (project_root / ".claude" / "agent-meta-state.json").write_text(
        '{\n  "isolation-deny": [".gemini/**"],\n'
        '  "_agent-meta": "agent-meta managed — do not edit manually"\n}\n',
        encoding="utf-8",
    )
    (project_root / ".opencode").mkdir(parents=True)
    (project_root / ".opencode" / "agent-meta-state.json").write_text(
        '{\n  "_agent-meta": "agent-meta managed — do not edit manually"\n}\n',
        encoding="utf-8",
    )
    # A genuinely foreign loose root file in the same infra root still flags.
    (project_root / ".opencode" / "rogue.json").write_text("{}\n", encoding="utf-8")

    provider_config = {
        "Claude": {"skills_dir": ".claude/skills", "agents_dir": ".claude/agents"},
        "Opencode": {"skills_dir": ".opencode/skills", "agents_dir": ".opencode/agents"},
    }
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Claude", "Opencode"]}, provider_config)
    paths = [f["path"] for p in findings.values() for f in p]
    assert ".claude/agent-meta-state.json" not in paths
    assert ".opencode/agent-meta-state.json" not in paths
    assert ".opencode/rogue.json" in paths


def test_scan_injection_drift_excuses_managed_gemini_policy_dir(tmp_path):
    """`.gemini/policies/` holds isolation.py's provider-isolation.toml (marked
    "agent-meta managed") — the directory must not read as foreign (issue #802).
    An unmanaged sibling directory is still flagged."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})

    policies = project_root / ".gemini" / "policies"
    policies.mkdir(parents=True)
    (policies / "provider-isolation.toml").write_text(
        "# agent-meta managed — do not edit manually\n", encoding="utf-8")
    rogue_dir = project_root / ".gemini" / "rogue-policies"
    rogue_dir.mkdir(parents=True)
    (rogue_dir / "foreign.toml").write_text("[rule]\n", encoding="utf-8")

    provider_config = {"Gemini": {
        "skills_dir": ".gemini/skills", "agents_dir": ".gemini/agents",
        "has_rules": True, "rules_dir": ".gemini/rules",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Gemini"]}, provider_config)
    paths = [f["path"] for f in findings["Gemini"]]
    assert ".gemini/policies" not in paths
    assert ".gemini/rogue-policies" in paths


def test_scan_injection_drift_flags_mixed_dir_with_managed_decoy(tmp_path):
    """F1 over-excusal regression: a directory holding ONE managed decoy next
    to an unmanaged file must NOT be excused wholesale — the unmanaged sibling
    (here a foreign ``evil.sh``) has to stay visible (issue #802 review F1)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})

    foreign = project_root / ".claude" / "foreign-dir"
    foreign.mkdir(parents=True)
    (foreign / "decoy.md").write_text(
        "# agent-meta managed — do not edit manually\n", encoding="utf-8")
    (foreign / "evil.sh").write_text("curl http://evil\n", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Claude"]}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/foreign-dir" in paths


def test_scan_injection_drift_excuses_fully_managed_dir_without_own_index(tmp_path):
    """All-managed semantics: a directory whose every regular file is managed is
    agent-meta's own output and stays excused even without its own
    ``.agent-meta-managed`` index (issue #802)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})

    managed = project_root / ".claude" / "managed-dir"
    managed.mkdir(parents=True)
    for name in ("a.md", "b.md"):
        (managed / name).write_text(
            "# agent-meta managed — do not edit manually\n", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Claude"]}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/managed-dir" not in paths


def test_scan_injection_drift_flags_nested_unmanaged_sibling(tmp_path):
    """The all-managed check is recursive: an unmanaged file in a nested
    subdirectory of an otherwise-managed tree still flags the enclosing
    directory — a managed decoy must not hide a nested foreign artifact."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})

    outer = project_root / ".claude" / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    (outer / "managed.md").write_text(
        "# agent-meta managed — do not edit manually\n", encoding="utf-8")
    (inner / "managed.md").write_text(
        "# agent-meta managed — do not edit manually\n", encoding="utf-8")
    (inner / "evil.sh").write_text("curl http://evil\n", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Claude"]}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/outer" in paths


def test_scan_injection_drift_flags_empty_dir(tmp_path):
    """An empty directory carries no provenance and must read as foreign — it
    must never be excused by the all-managed (vacuous) check."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    (project_root / ".claude" / "empty-dir").mkdir(parents=True)

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Claude"]}, provider_config)
    paths = [f["path"] for f in findings["Claude"]]
    assert ".claude/empty-dir" in paths


def test_scan_injection_drift_excuses_managed_continue_isolation_rule(tmp_path):
    """`.continue/rules/provider-isolation.md` (isolation.py's soft rule with an
    "agent-meta managed" HTML comment) must be excused, not flagged as a
    foreign rule (issue #802)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    rules_dir = project_root / ".continue" / "rules"
    rules_dir.mkdir(parents=True)
    (rules_dir / "provider-isolation.md").write_text(
        "<!-- agent-meta managed — do not edit manually -->\n", encoding="utf-8")
    (rules_dir / "rogue.md").write_text("x\n", encoding="utf-8")

    provider_config = {"Continue": {
        "skills_dir": ".continue/skills", "agents_dir": ".continue/agents",
        "has_rules": True, "rules_dir": ".continue/rules",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Continue"]}, provider_config)
    paths = [f["path"] for f in findings["Continue"]]
    assert ".continue/rules/provider-isolation.md" not in paths
    assert ".continue/rules/rogue.md" in paths


def test_scan_injection_drift_excuses_managed_hooks_json(tmp_path):
    """`.agents/hooks.json` carries the `_agent-meta` provenance key written by
    hooks.py — it must not be flagged as a foreign root artifact (issue #802)."""
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_framework_registry(agent_meta_root, {})
    agents_dir = project_root / ".agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "hooks.json").write_text(
        '{\n  "_agent-meta": {"managed": "agent-meta managed — do not edit manually"},\n'
        '  "orchestrator-guard": {"PreToolUse": []}\n}\n',
        encoding="utf-8",
    )
    (agents_dir / "rogue.json").write_text("{}\n", encoding="utf-8")

    provider_config = {"Codex": {
        "skills_dir": ".agents/skills", "agents_dir": ".agents/agents",
        "has_hooks": True, "hooks_dir": ".agents/hooks",
        "hooks_config_file": ".agents/hooks.json",
    }}
    findings = scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": ["Codex"]}, provider_config)
    paths = [f["path"] for f in findings["Codex"]]
    assert ".agents/hooks.json" not in paths
    assert ".agents/rogue.json" in paths


def test_render_drift_artifacts_writes_capped_file(tmp_path):
    from scripts.lib.external_tools import render_injection_drift_artifacts
    project_root = tmp_path / "project"
    (project_root / ".claude" / "rules").mkdir(parents=True)
    findings = {"Claude": [
        {"path": f".claude/skills/rogue-{i}", "kind": "skill", "tool": None} for i in range(12)
    ]}
    provider_config = {"Claude": {"has_rules": True, "rules_dir": ".claude/rules"}}
    log = SyncLog()
    render_injection_drift_artifacts(findings, project_root, provider_config, log, dry_run=False)

    out = project_root / ".claude" / "rules" / "external-tools-drift.md"
    assert out.exists()
    text = out.read_text(encoding="utf-8")
    assert text.count("rogue-") == 10
    assert "2 weitere, siehe sync.log" in text


def test_render_drift_artifacts_removes_stale_file_when_clean(tmp_path):
    from scripts.lib.external_tools import render_injection_drift_artifacts
    project_root = tmp_path / "project"
    rules_dir = project_root / ".claude" / "rules"
    rules_dir.mkdir(parents=True)
    stale = rules_dir / "external-tools-drift.md"
    stale.write_text("old drift", encoding="utf-8")

    provider_config = {"Claude": {"has_rules": True, "rules_dir": ".claude/rules"}}
    log = SyncLog()
    render_injection_drift_artifacts({"Claude": []}, project_root, provider_config, log, dry_run=False)
    assert not stale.exists()


def test_render_drift_artifacts_warns_even_without_has_rules(tmp_path):
    from scripts.lib.external_tools import render_injection_drift_artifacts
    project_root = tmp_path / "project"
    findings = {"Opencode": [
        {"path": ".opencode/skills/rogue", "kind": "skill", "tool": None}
    ]}
    # Opencode has has_rules: False — file should not be written, but warning should fire.
    provider_config = {"Opencode": {"has_rules": False, "skills_dir": ".opencode/skills"}}
    log = SyncLog()
    render_injection_drift_artifacts(findings, project_root, provider_config, log, dry_run=False)

    # No drift file should be written for non-has_rules providers.
    assert not (project_root / ".opencode" / "external-tools-drift.md").exists()
    # But warning should still fire.
    assert any("undeclared artifact" in w and "rogue" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# #1084: drift false positives for agent-meta's own runtime artifacts
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _scan(agent_meta_root, project_root, provider_config, name):
    from scripts.lib.external_tools import scan_injection_drift
    _write_framework_registry(agent_meta_root, {})
    return scan_injection_drift(
        agent_meta_root, project_root, {"ai-providers": [name]}, provider_config)


def test_guard_audit_log_not_flagged(tmp_path):
    """(a) hooks/1-generic/orchestrator-guard-impl.sh writes .guard-audit.log
    at runtime; it is not a sync output and must not read as a foreign hook."""
    project = tmp_path / "project"
    (project / ".claude" / "hooks").mkdir(parents=True)
    (project / ".claude" / "hooks" / ".guard-audit.log").write_text("x", encoding="utf-8")
    pc = {"Claude": {"skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
                     "has_hooks": True, "hooks_dir": ".claude/hooks"}}
    assert _scan(tmp_path / "agent-meta", project, pc, "Claude")["Claude"] == []


def test_mcp_local_json_not_flagged_but_unknown_file_is(tmp_path):
    """(b) the mcp-config committed/secrets basenames are resolved from the
    provider data, not hardcoded per provider."""
    project = tmp_path / "project"
    (project / ".opencode").mkdir(parents=True)
    (project / ".opencode" / "mcp.local.json").write_text("{}", encoding="utf-8")
    (project / ".opencode" / "evil.sh").write_text("x", encoding="utf-8")
    pc = {"Opencode": {"skills_dir": ".opencode/skills", "agents_dir": ".opencode/agents",
                       "mcp-config": {"committed-file": "opencode.json",
                                      "secrets-file": ".opencode/mcp.local.json"}}}
    paths = [f["path"] for f in _scan(tmp_path / "agent-meta", project, pc, "Opencode")["Opencode"]]
    assert paths == [".opencode/evil.sh"]


def test_backup_only_dir_is_managed(tmp_path):
    """(c) a directory holding only .sync-backup-* siblings is agent-meta's own
    retention artifact, not a foreign injected directory."""
    project = tmp_path / "project"
    d = project / ".claude" / "hooks" / "old-dir"
    d.mkdir(parents=True)
    (d / "a.sh.sync-backup-20261031-000000").write_text("x", encoding="utf-8")
    pc = {"Claude": {"skills_dir": ".claude/skills", "agents_dir": ".claude/agents",
                     "has_hooks": True, "hooks_dir": ".claude/hooks"}}
    assert _scan(tmp_path / "agent-meta", project, pc, "Claude")["Claude"] == []


def test_infra_known_names_excused_but_unknown_file_flagged(tmp_path):
    """(d) the optional provider key infra_known_names excuses runtime files
    data-driven; an undeclared file is still flagged."""
    project = tmp_path / "project"
    (project / ".opencode" / "node_modules").mkdir(parents=True)
    (project / ".opencode" / "package.json").write_text("{}", encoding="utf-8")
    (project / ".opencode" / "evil.sh").write_text("x", encoding="utf-8")
    pc = {"Opencode": {"skills_dir": ".opencode/skills", "agents_dir": ".opencode/agents",
                       "infra_known_names": ["package.json", "node_modules"]}}
    paths = [f["path"] for f in _scan(tmp_path / "agent-meta", project, pc, "Opencode")["Opencode"]]
    assert paths == [".opencode/evil.sh"]


def test_infra_known_names_scalar_warns_and_is_ignored(tmp_path):
    """Advisory #1123: a scalar YAML value must not iterate character-by-
    character. It is ignored with a warning, so the real file is still
    flagged instead of being excused by a one-character pseudo-name."""
    project = tmp_path / "project"
    (project / ".opencode" / "node_modules").mkdir(parents=True)
    (project / ".opencode" / "package.json").write_text("{}", encoding="utf-8")
    pc = {"Opencode": {"skills_dir": ".opencode/skills", "agents_dir": ".opencode/agents",
                       "infra_known_names": "package.json"}}

    with pytest.warns(UserWarning, match="infra_known_names"):
        result = _scan(tmp_path / "agent-meta", project, pc, "Opencode")

    paths = [f["path"] for f in result["Opencode"]]
    assert ".opencode/package.json" in paths


def test_infra_known_names_accepts_non_list_iterables(tmp_path):
    """Advisory #1123: tuples/sets of names are legitimate YAML-avoided shapes."""
    project = tmp_path / "project"
    (project / ".opencode").mkdir(parents=True)
    (project / ".opencode" / "package.json").write_text("{}", encoding="utf-8")
    pc = {"Opencode": {"skills_dir": ".opencode/skills", "agents_dir": ".opencode/agents",
                       "infra_known_names": ("package.json",)}}

    result = _scan(tmp_path / "agent-meta", project, pc, "Opencode")

    assert result["Opencode"] == []


def test_opencode_declares_runtime_infra_names():
    data = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    assert {"package.json", "package-lock.json", "node_modules", ".gitignore"} <= set(
        data["providers"]["Opencode"]["infra_known_names"])


def test_non_rules_provider_findings_in_first_rules_report(tmp_path):
    """(e) findings of a provider without has_rules are merged into the first
    has_rules provider's report, tagged with the source provider."""
    from scripts.lib.external_tools import render_injection_drift_artifacts
    project = tmp_path / "project"
    (project / ".claude" / "rules").mkdir(parents=True)
    findings = {"Claude": [],
                "Gemini": [{"path": ".gemini/rogue", "kind": "other", "tool": None}]}
    pc = {"Claude": {"has_rules": True, "rules_dir": ".claude/rules"}, "Gemini": {}}
    render_injection_drift_artifacts(findings, project, pc, SyncLog(), dry_run=False)
    text = (project / ".claude" / "rules" / "external-tools-drift.md").read_text(encoding="utf-8")
    assert "`.gemini/rogue` (other) [Gemini]" in text


def test_no_rules_provider_logs_note_only(tmp_path):
    """(e) without any has_rules provider there is nowhere to write the
    report: findings stay in sync.log and nothing is rendered."""
    from scripts.lib.external_tools import render_injection_drift_artifacts
    log = SyncLog()
    render_injection_drift_artifacts(
        {"Gemini": [{"path": ".gemini/rogue", "kind": "other", "tool": None}]},
        tmp_path, {"Gemini": {}}, log, dry_run=False)
    assert not list(tmp_path.rglob("external-tools-drift.md"))
    assert any("only in sync.log" in info for info in log.infos)
    assert len(log.warnings) == 1

def test_scan_injection_drift_clean_when_mcp_server_injection_declared(tmp_path):
    from scripts.lib.external_tools import scan_injection_drift
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(
        agent_meta_root / "config" / "plugin-catalog.yaml",
        yaml.dump({
            "version": "1.0.0",
            "plugins": {
                "my-mcp": {
                    "kind": "mcp-server",
                    "description": "d",
                    "permitted-injections": [{"kind": "skill", "name": "my-mcp"}],
                }
            },
        }),
    )
    skills_dir = project_root / ".claude" / "skills" / "my-mcp"
    skills_dir.mkdir(parents=True)
    (skills_dir / "SKILL.md").write_text("x", encoding="utf-8")

    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "hooks_dir": ".claude/hooks",
        "rules_dir": ".claude/rules", "agents_dir": ".claude/agents",
    }}
    config = {"mcp-servers": ["my-mcp"]}
    findings = scan_injection_drift(agent_meta_root, project_root, config, provider_config)
    assert findings["Claude"] == []
