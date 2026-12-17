"""Tests for scripts/lib/rules.py's 'channel: skill' lazy-rule mechanism and
the Continue alwaysApply: false + description frontmatter (token-efficiency
review, 2026-08-14: rules-preset 'silent' turned out to be a no-op on Claude
Code — .claude/skills/<name>/SKILL.md is the only real lazy-load channel).
"""

from pathlib import Path

import pytest

from scripts.lib.log import SyncLog
from scripts.lib.rules import (
    _build_always_apply_frontmatter,
    render_skill_channel_bodies,
    resolve_rules,
    sync_embedded_rule_files,
    sync_rules,
)
from scripts.lib.skill_channel import (
    first_body_line_after_h1,
    provider_supports_skill_channel,
    resolve_skill_description,
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_generic_rules(agent_meta_root: Path) -> None:
    _write(
        agent_meta_root / "rules" / "1-generic" / "sync-interface.md",
        "# Sync Interface\n\n> Use when running sync.py.\n\nBody paragraph one.\n",
    )
    _write(
        agent_meta_root / "rules" / "1-generic" / "branch-guard.md",
        "# Branch Guard\n\nAlways use feature branches.\n",
    )


# ---------------------------------------------------------------------------
# first_body_line_after_h1 / resolve_skill_description
# ---------------------------------------------------------------------------

def test_first_body_line_after_h1_strips_blockquote():
    content = "# Title\n\n> A tagline.\n\nMore text.\n"
    assert first_body_line_after_h1(content) == "A tagline."


def test_first_body_line_after_h1_skips_blank_and_heading_lines():
    content = "# Title\n\n\n## Subheading\n\nActual first line.\n"
    assert first_body_line_after_h1(content) == "Actual first line."


def test_resolve_skill_description_prefers_explicit_skill_description():
    opts = {"skill-description": "Explicit description."}
    content = "# Title\n\nFallback text.\n"
    assert resolve_skill_description(opts, content) == "Explicit description."


def test_resolve_skill_description_falls_back_to_first_body_line():
    content = "# Title\n\nFallback text.\n"
    assert resolve_skill_description({}, content) == "Fallback text."


def test_description_precedence():
    content = "# Title\n\nFirst body line.\n"
    # skill-description > description > first body line after the H1.
    assert resolve_skill_description(
        {"skill-description": "Skill desc.", "description": "Declared desc."}, content,
    ) == "Skill desc."
    assert resolve_skill_description(
        {"description": "Declared desc."}, content,
    ) == "Declared desc."
    assert resolve_skill_description({}, content) == "First body line."


# ---------------------------------------------------------------------------
# provider_supports_skill_channel
# ---------------------------------------------------------------------------

def test_provider_supports_skill_channel_claude_with_skills_dir():
    pc = {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}
    assert provider_supports_skill_channel("Claude", pc) is True


def test_provider_supports_skill_channel_false_without_capability():
    # Claude's skills_dir alone is not enough — the capability flag (issue
    # #751) is what the dispatch now keys on, never the provider name.
    assert provider_supports_skill_channel("Claude", {"skills_dir": ".claude/skills"}) is False


@pytest.mark.parametrize("provider", ["Gemini", "Copilot", "Mammouth", "Continue",
                                      "Codex", "ZCode", "KimiCode"])
def test_provider_supports_skill_channel_excludes_non_allowlisted(provider):
    assert provider_supports_skill_channel(provider, {"skills_dir": f".{provider.lower()}/skills"}) is False


def test_provider_supports_skill_channel_false_without_skills_dir():
    assert provider_supports_skill_channel("Claude", {}) is False


# ---------------------------------------------------------------------------
# _build_always_apply_frontmatter
# ---------------------------------------------------------------------------

def test_build_always_apply_frontmatter_adds_description():
    out = _build_always_apply_frontmatter("# Title\n\nBody.\n", "A description.")
    assert "alwaysApply: false" in out
    assert 'description: "A description."' in out
    assert out.endswith("# Title\n\nBody.\n")


def test_build_always_apply_frontmatter_no_description_when_empty():
    out = _build_always_apply_frontmatter("# Title\n\nBody.\n", "")
    assert "alwaysApply: false" in out
    assert "description:" not in out


# ---------------------------------------------------------------------------
# sync_rules() — channel: skill routing
# ---------------------------------------------------------------------------

def test_options_override_replaces_whole_dict(tmp_path):
    # Project override wins over the preset and REPLACES the whole options
    # dict (no per-key merge): alwaysApply falls back to the default.
    agent_meta_root = tmp_path / "agent-meta"
    _write(
        agent_meta_root / "config" / "rules-presets.yaml",
        "presets:\n"
        "  default:\n"
        "    house-style:\n"
        "      channel: skill\n"
        "      alwaysApply: false\n",
    )

    resolved = resolve_rules(
        {"rules": {"house-style": {"channel": "rule"}}}, agent_meta_root,
    )

    assert resolved["house-style"] == {"channel": "rule"}


def test_sync_rules_channel_skill_writes_skill_md_not_rules_dir(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)

    config = {"rules": {"sync-interface": {"channel": "skill", "skill-description": "Use when syncing."}}}
    provider_config = {"Claude": {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}}

    sync_rules(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )

    skill_path = project_root / ".claude" / "skills" / "sync-interface" / "SKILL.md"
    rule_path = project_root / ".claude" / "rules" / "sync-interface.md"
    assert skill_path.exists()
    assert not rule_path.exists()
    text = skill_path.read_text(encoding="utf-8")
    assert text.startswith("---\nname: sync-interface\n")
    assert 'description: "Use when syncing."' in text
    assert "# Sync Interface" in text
    assert "Body paragraph one." in text
    # Untouched rule stays a plain rules_dir file.
    assert (project_root / ".claude" / "rules" / "branch-guard.md").exists()


def test_sync_rules_channel_skill_content_preserved_verbatim(tmp_path):
    # No information loss: the full original rule body (including a
    # "Bekannte Grenzen" style section) must survive the move unchanged.
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(
        agent_meta_root / "rules" / "1-generic" / "sync-interface.md",
        "# Sync Interface\n\n> tagline\n\nBody.\n\n## Bekannte Grenzen\n\nEdge case text.\n",
    )
    config = {"rules": {"sync-interface": {"channel": "skill"}}}
    provider_config = {"Claude": {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}}

    sync_rules(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )

    text = (project_root / ".claude" / "skills" / "sync-interface" / "SKILL.md").read_text(encoding="utf-8")
    assert "## Bekannte Grenzen" in text
    assert "Edge case text." in text


def test_sync_rules_channel_skill_ignored_for_gemini(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)

    config = {"rules": {"sync-interface": {"channel": "skill"}}}
    provider_config = {"Gemini": {"skills_dir": ".gemini/skills", "rules_dir": ".gemini/rules"}}

    sync_rules(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        provider="Gemini", provider_config=provider_config, variables={},
        rules_dir=".gemini/rules",
        active_set=frozenset(),
    )

    assert not (project_root / ".gemini" / "skills" / "sync-interface" / "SKILL.md").exists()
    assert (project_root / ".gemini" / "rules" / "sync-interface.md").exists()


def test_sync_rules_channel_skill_reverts_to_rules_dir_when_disabled(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    provider_config = {"Claude": {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}}

    sync_rules(
        agent_meta_root, project_root, {"rules": {"sync-interface": {"channel": "skill"}}},
        SyncLog(), dry_run=False, provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )
    skill_path = project_root / ".claude" / "skills" / "sync-interface" / "SKILL.md"
    rule_path = project_root / ".claude" / "rules" / "sync-interface.md"
    assert skill_path.exists()
    assert not rule_path.exists()

    # Preset/override reverts to normal — old SKILL.md must be cleaned up and
    # the skill's now-empty directory removed, rule file restored.
    sync_rules(
        agent_meta_root, project_root, {}, SyncLog(), dry_run=False,
        provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )
    assert not skill_path.exists()
    assert not skill_path.parent.exists()
    assert rule_path.exists()


def test_sync_rules_channel_skill_dry_run_does_not_write(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    provider_config = {"Claude": {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}}

    sync_rules(
        agent_meta_root, project_root, {"rules": {"sync-interface": {"channel": "skill"}}},
        SyncLog(), dry_run=True, provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )
    assert not (project_root / ".claude" / "skills" / "sync-interface" / "SKILL.md").exists()
    assert not (project_root / ".claude" / "rules" / "sync-interface.md").exists()


def test_sync_rules_channel_skill_shares_index_with_external_skills(tmp_path):
    # Regression test: skills_dir's ".agent-meta-managed" index is shared
    # with scripts/lib/skills.py — writing a channel:skill rule must not
    # wipe out an existing external-skill entry already tracked there.
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    provider_config = {"Claude": {"skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"]}}

    index_path = project_root / ".claude" / "skills" / ".agent-meta-managed"
    _write(index_path, "graphify\n")

    sync_rules(
        agent_meta_root, project_root, {"rules": {"sync-interface": {"channel": "skill"}}},
        SyncLog(), dry_run=False, provider="Claude", provider_config=provider_config, variables={},
        active_set=frozenset(),
    )

    managed = set(index_path.read_text(encoding="utf-8").split())
    assert managed == {"graphify", "sync-interface"}


# ---------------------------------------------------------------------------
# render_skill_channel_bodies() — the single pure render source (IC-5, #1427)
# ---------------------------------------------------------------------------

def _lazy_provider_config(skills_dir: str = ".alpha/skills", **extra) -> dict:
    """A synthetic lazy-skill provider: no native rules channel, has skills."""
    return {"Alpha": {"skills_dir": skills_dir, "has_rules": False, **extra}}


def _lazy_rules_config() -> dict:
    return {"rules": {
        "sync-interface": {"embed": False, "skill-description": "Use when syncing."},
        "branch-guard": {"embed": False},
    }}


def test_render_skill_channel_bodies_matches_written_files(tmp_path):
    """The renderer's dict IS the on-disk byte content (T14 precursor)."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    config = _lazy_rules_config()
    provider_config = _lazy_provider_config()

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Alpha", provider_config,
        {}, SyncLog(), active_set=frozenset(),
    )
    assert set(bodies) == {"sync-interface", "branch-guard"}

    sync_embedded_rule_files(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        variables={}, provider="Alpha", provider_config=provider_config,
        active_set=frozenset(),
    )
    for stem, text in bodies.items():
        on_disk = (project_root / ".alpha" / "skills" / stem / "SKILL.md")
        assert on_disk.read_text(encoding="utf-8") == text, stem
        # Final content, frontmatter included — not a body that gets re-wrapped.
        assert text.startswith(f"---\nname: {stem}\n")
        assert 'description: "Use when syncing."' in text or stem == "branch-guard"


def test_render_skill_channel_bodies_returns_empty_without_lazy_channel(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    config = _lazy_rules_config()

    # Native-rules provider: its skill bodies come from sync_rules() instead.
    native = {"Native": {"skills_dir": ".native/skills", "has_rules": True}}
    assert render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Native", native, {}, SyncLog(),
        active_set=frozenset(),
    ) == {}

    # No resolved skills_dir at all.
    bare = {"Bare": {"has_rules": False}}
    assert render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Bare", bare, {}, SyncLog(),
        active_set=frozenset(),
    ) == {}


def test_render_skill_channel_bodies_emits_no_log_action(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    log = SyncLog()

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, _lazy_rules_config(), "Alpha",
        _lazy_provider_config(), {}, log, active_set=frozenset(),
    )

    assert bodies  # something to render
    assert log.actions == []
    assert log.skipped == []
    assert log.unchanged == []
    assert not project_root.exists()  # pure: no directory created either


def test_render_skill_channel_bodies_uses_the_effective_entry(tmp_path):
    """SKILLS_DIR renders the discovery-resolved value (IC-9, §C1.2)."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(
        agent_meta_root / "rules" / "1-generic" / "artifact-locations.md",
        "# Artifact Locations\n\nLazy skills live in `{{SKILLS_DIR}}`.\n",
    )
    config = {"rules": {"artifact-locations": {"embed": False}}}
    provider_config = {"Alpha": {
        "has_rules": False,
        "skills_dir": ".alpha/skills",
        "agent-discovery": True,
        "discovery": {"skills_dir": ".agents/skills"},
    }}

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Alpha", provider_config,
        {}, SyncLog(), active_set=frozenset(),
    )
    assert "`.agents/skills`" in bodies["artifact-locations"]
    assert ".alpha/skills" not in bodies["artifact-locations"]


def test_render_skill_channel_bodies_renders_discovery_only_skills_dir(tmp_path):
    """A discovery-only ``skills_dir`` must render, not bail as unrenderable.

    Reviewer finding on 1a67022b (§C1.3): the channel gate read the RAW entry,
    so a provider that declares ``skills_dir`` only on the discovery surface
    (``agent-discovery: true`` + ``discovery.skills_dir``) was reported as
    having no resolved target while ``shared_skills.resolve_skills_targets``
    -- the gate's target set -- reported the path. The provider then rendered
    ``{}`` and failed closed on a supported configuration.
    """
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(
        agent_meta_root / "rules" / "1-generic" / "artifact-locations.md",
        "# Artifact Locations\n\nLazy skills live in `{{SKILLS_DIR}}`.\n",
    )
    config = {"rules": {"artifact-locations": {"embed": False}}}
    provider_config = {"Alpha": {
        "has_rules": False,
        "rules_read_channels": ["embedded", "skills"],
        "agent-discovery": True,
        "discovery": {"skills_dir": ".agents/skills"},
        # Deliberately NO top-level skills_dir.
    }}

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Alpha", provider_config,
        {}, SyncLog(), active_set=frozenset(),
    )
    assert bodies, "discovery-only skills_dir must render, not return {}"
    assert "`.agents/skills`" in bodies["artifact-locations"]


def test_channel_skill_without_skills_channel_is_reported_explicitly(tmp_path):
    """#1593: the documented fallback to the native rule file is never silent.

    A ``channel: skill`` option on a provider without the lazy skills channel
    keeps writing the native rule file (existing contract), but the report now
    carries an INFO note naming the fallback.
    """
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _make_generic_rules(agent_meta_root)
    log = SyncLog()

    sync_rules(
        agent_meta_root, project_root,
        {"rules": {"sync-interface": {"channel": "skill"}}},
        log, dry_run=False, provider="Gemini",
        provider_config={"Gemini": {"skills_dir": ".gemini/skills",
                                    "rules_dir": ".gemini/rules"}},
        variables={}, rules_dir=".gemini/rules",
        active_set=frozenset(),
    )

    assert (project_root / ".gemini" / "rules" / "sync-interface.md").exists()
    assert not (project_root / ".gemini" / "skills" / "sync-interface").exists()
    assert any(
        "channel: skill unsupported for Gemini" in info for info in log.infos
    ), log.infos
