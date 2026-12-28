"""#1756: compact reference skills must be registered in the skills managed index."""
from __future__ import annotations

from pathlib import Path

from lib import context as context_mod
from lib import context_profile, rule_channels, rules, skill_channel
from lib.external_tools_drift import scan_injection_drift
from lib.log import SyncLog


def test_compact_reference_skill_registered_in_managed_index(monkeypatch, tmp_path):
    agent_meta_root = Path(__file__).resolve().parents[1]
    project_root = tmp_path / "project"
    skills_dir = project_root / ".claude" / "skills"
    skills_dir.mkdir(parents=True)

    monkeypatch.setattr(
        skill_channel, "skill_discovery_fields", lambda *args, **kwargs: ({}, False),
    )
    monkeypatch.setattr(
        context_profile,
        "context_profile_variables",
        lambda *args, **kwargs: {"CONTEXT_PROFILE_COMPACT": "true"},
    )
    monkeypatch.setattr(
        rule_channels,
        "provider_channel_caps",
        lambda *args, **kwargs: {"Claude": {"skills_dir": ".claude/skills", "has_rules": False}},
    )
    monkeypatch.setattr(rules, "lazy_skill_stems", lambda *args, **kwargs: frozenset())
    monkeypatch.setattr(
        context_mod,
        "compact_reference_skill_rules",
        lambda *args, **kwargs: [
            ("branch-guard", "## Reference\n\nDetails.\n", {}, "rules/1-generic/branch-guard.md")
        ],
    )

    config = {"platforms": [], "ai-providers": ["Claude"]}
    provider_config = {
        "Claude": {
            "skills_dir": ".claude/skills",
            "agents_dir": ".claude/agents",
            "rules_dir": ".claude/rules",
        }
    }
    log = SyncLog()

    context_mod.sync_compact_reference_skills(
        agent_meta_root,
        project_root,
        config,
        {},
        log,
        False,
        "Claude",
        provider_config=provider_config,
    )

    skill_md = skills_dir / "branch-guard" / "SKILL.md"
    assert skill_md.is_file()
    assert "Details." in skill_md.read_text(encoding="utf-8")

    index = skills_dir / ".agent-meta-managed"
    assert index.is_file()
    assert "branch-guard" in index.read_text(encoding="utf-8").splitlines()

    findings = scan_injection_drift(agent_meta_root, project_root, config, provider_config)
    claude = findings.get("Claude", [])
    assert not any("branch-guard" in str(f.get("path", "")) for f in claude)
