"""Opt-in OpenCode SKILL.md discovery fields (issue #1534).

The documented skill frontmatter controls ``metadata.opencode/autoinvoke`` and
``disable-model-invocation`` are emitted only when the provider sets their
capability flag and the project configures the value. Default off means the
generated SKILL.md stays byte-identical.

Run: python3 -m pytest tests/test_opencode_skill_metadata.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog  # noqa: E402
from lib.rules import render_skill_channel_bodies  # noqa: E402
from lib.skill_channel import (  # noqa: E402
    build_skill_frontmatter,
    skill_discovery_fields,
    write_skill_channel_rule,
)

_BOTH_FLAGS = {
    "opencode-skill-autoinvoke-metadata": True,
    "opencode-skill-disable-model-invocation": True,
}
_OPTIONS = {
    "provider-options": {
        "Opencode": {
            "skill-autoinvoke": False,
            "skill-disable-model-invocation": True,
        }
    }
}


def _caps_root(tmp_path: Path, caps: dict) -> Path:
    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "config" / "provider-capabilities.yaml").write_text(
        yaml.safe_dump({"capabilities": {"Opencode": caps}}), encoding="utf-8",
    )
    return root


# ---------------------------------------------------------------------------
# build_skill_frontmatter
# ---------------------------------------------------------------------------


def test_default_frontmatter_is_byte_identical():
    assert build_skill_frontmatter("stem", "desc", "BODY") == (
        '---\nname: stem\ndescription: "desc"\n---\n\nBODY'
    )
    # An empty description falls back to the name, as before.
    assert build_skill_frontmatter("stem", "", "B") == (
        '---\nname: stem\ndescription: "stem"\n---\n\nB'
    )


def test_metadata_and_disable_fields_render():
    text = build_skill_frontmatter(
        "stem", "desc", "BODY",
        metadata={"opencode/autoinvoke": False},
        disable_model_invocation=True,
    )
    assert text == (
        "---\n"
        "name: stem\n"
        'description: "desc"\n'
        "metadata:\n"
        "  opencode/autoinvoke: false\n"
        "disable-model-invocation: true\n"
        "---\n\nBODY"
    )
    frontmatter = yaml.safe_load(text.split("---", 2)[1])
    assert frontmatter["metadata"] == {"opencode/autoinvoke": False}
    assert frontmatter["disable-model-invocation"] is True


def test_disable_false_is_explicit_not_omitted():
    fm = yaml.safe_load(
        build_skill_frontmatter(
            "s", "d", "B", disable_model_invocation=False,
        ).split("---", 2)[1]
    )
    assert fm["disable-model-invocation"] is False


# ---------------------------------------------------------------------------
# skill_discovery_fields (capability gate)
# ---------------------------------------------------------------------------


def test_no_option_renders_nothing_even_with_flags(tmp_path):
    root = _caps_root(tmp_path, _BOTH_FLAGS)
    assert skill_discovery_fields(root, {}, "Opencode") == ({}, None)


def test_flags_off_warns_and_renders_nothing(tmp_path):
    root = _caps_root(tmp_path, {})
    log = SyncLog()
    assert skill_discovery_fields(root, _OPTIONS, "Opencode", log) == ({}, None)
    assert len(log.warnings) == 2
    assert all("opencode-skill-" in warning for warning in log.warnings)


def test_flags_on_renders_the_configured_values(tmp_path):
    root = _caps_root(tmp_path, _BOTH_FLAGS)
    log = SyncLog()
    assert skill_discovery_fields(root, _OPTIONS, "Opencode", log) == (
        {"opencode/autoinvoke": False}, True,
    )
    assert log.warnings == []


def test_non_bool_option_warns_and_renders_nothing(tmp_path):
    root = _caps_root(tmp_path, _BOTH_FLAGS)
    config = {"provider-options": {"Opencode": {
        "skill-autoinvoke": "false",
        "skill-disable-model-invocation": 1,
    }}}
    log = SyncLog()
    assert skill_discovery_fields(root, config, "Opencode", log) == ({}, None)
    assert len(log.warnings) == 2


def test_non_bool_flag_value_never_enables(tmp_path):
    root = _caps_root(tmp_path, {
        "opencode-skill-autoinvoke-metadata": "true",
        "opencode-skill-disable-model-invocation": "true",
    })
    assert skill_discovery_fields(root, _OPTIONS, "Opencode") == ({}, None)


# ---------------------------------------------------------------------------
# writers
# ---------------------------------------------------------------------------


def test_writer_default_is_byte_identical(tmp_path):
    project_root = tmp_path / "project"
    target = project_root / ".opencode" / "skills"
    write_skill_channel_rule(
        "stem", "# T\n\nbody\n", {"skill-description": "d"}, target,
        project_root, SyncLog(), dry_run=False, src_label="rules/1-generic/x.md",
    )
    assert (target / "stem" / "SKILL.md").read_text(encoding="utf-8") == (
        '---\nname: stem\ndescription: "d"\n---\n\n# T\n\nbody\n'
    )


def test_writer_emits_the_opted_in_fields(tmp_path):
    project_root = tmp_path / "project"
    target = project_root / ".opencode" / "skills"
    write_skill_channel_rule(
        "stem", "# T\n\nbody\n", {"skill-description": "d"}, target,
        project_root, SyncLog(), dry_run=False, src_label="rules/1-generic/x.md",
        metadata={"opencode/autoinvoke": False}, disable_model_invocation=True,
    )
    fm = yaml.safe_load(
        (target / "stem" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    )
    assert fm["metadata"] == {"opencode/autoinvoke": False}
    assert fm["disable-model-invocation"] is True


def test_render_skill_channel_bodies_end_to_end(tmp_path):
    """The lazy rules channel renders the opt-in fields from the capability data."""
    agent_meta_root = _caps_root(
        tmp_path,
        {
            **_BOTH_FLAGS,
            "rules_read_channels": ["embedded", "skills"],
        },
    )
    (agent_meta_root / "rules" / "1-generic").mkdir(parents=True)
    (agent_meta_root / "rules" / "1-generic" / "sync-interface.md").write_text(
        "# Sync Interface\n\n> Use when syncing.\n\nBody.\n", encoding="utf-8",
    )
    project_root = tmp_path / "project"
    provider_config = {"Opencode": {"skills_dir": ".opencode/skills", "has_rules": False}}
    config = {**_OPTIONS, "rules": {"sync-interface": {"embed": False}}}

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, config, "Opencode", provider_config,
        {}, SyncLog(), active_set=frozenset(),
    )
    assert set(bodies) == {"sync-interface"}
    frontmatter = yaml.safe_load(bodies["sync-interface"].split("---", 2)[1])
    assert frontmatter["metadata"] == {"opencode/autoinvoke": False}
    assert frontmatter["disable-model-invocation"] is True
