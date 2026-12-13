"""Opt-in OpenCode agent mechanics (issue #1534).

Covers the agent-frontmatter mechanics split from #1419 (audit finding 12):

* ``permissions``: the documented ``external_directory`` action;
* ``agents``: the documented ``hidden``, ``color`` and ``steps`` options.

Contract under test: every mechanic is gated by its own capability flag
(default off -> byte-identical output), driven by data only, and an opt-in
renders exactly the documented field. A configured option without its flag or
with an invalid value warns instead of disappearing silently.

Run: python3 -m pytest tests/test_opencode_agent_mechanics.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import provider_transform  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_TEMPLATE = (
    "---\n"
    "name: template-developer\n"
    "description: old description\n"
    "tools:\n"
    "  - Read\n"
    "  - Write\n"
    "  - Bash\n"
    "  - Agent\n"
    "---\n"
    "\n"
    "Body content.\n"
)


def _render(content: str = _TEMPLATE, **kwargs) -> str:
    return provider_transform._transform_frontmatter_for_opencode_v2(
        content, "developer", "new description", "m", "", "gen", _REPO_ROOT,
        **kwargs,
    )


def _frontmatter(content: str) -> dict:
    return yaml.safe_load(content.split("---", 2)[1]) or {}


# ---------------------------------------------------------------------------
# permissions: external_directory
# ---------------------------------------------------------------------------


def test_external_directory_default_is_byte_identical():
    """Without opt-in the permission list keeps its three closed-world actions."""
    default = _render()
    assert _frontmatter(default)["permissions"] == [
        {"action": "edit", "resource": "*", "effect": "allow"},
        {"action": "shell", "resource": "*", "effect": "allow"},
        {"action": "subagent", "resource": "*", "effect": "allow"},
    ]
    assert default == _render(external_directory=False)


def test_external_directory_opt_in_appends_the_documented_action():
    """Opt-in adds exactly one ``external_directory`` deny, keeping the rest."""
    fm = _frontmatter(_render(external_directory=True))
    assert fm["permissions"] == [
        {"action": "edit", "resource": "*", "effect": "allow"},
        {"action": "shell", "resource": "*", "effect": "allow"},
        {"action": "subagent", "resource": "*", "effect": "allow"},
        {"action": "external_directory", "resource": "*", "effect": "deny"},
    ]


def test_external_directory_never_widens_another_action():
    """A read-only role keeps every deny; the new entry is additive only."""
    read_only = (
        "---\nname: t\ndescription: d\ntools:\n  - Read\n---\n\nBody.\n"
    )
    with_opt_in = _frontmatter(_render(read_only, external_directory=True))
    without = _frontmatter(_render(read_only))
    assert with_opt_in["permissions"][:-1] == without["permissions"]
    assert with_opt_in["permissions"][-1] == {
        "action": "external_directory", "resource": "*", "effect": "deny",
    }


def test_v1_mapper_ignores_external_directory():
    """The frozen v1 ``permission:`` map is untouched by the v2-only mechanic."""
    assert "external_directory" not in provider_transform._map_claude_tools_to_opencode_permissions(
        ["Read", "Write", "Bash", "Agent"],
    )


# ---------------------------------------------------------------------------
# agents: hidden, color, steps
# ---------------------------------------------------------------------------


def test_agent_options_rendered_last_so_steps_win():
    """Extra fields are applied after the template/resolved steps."""
    fm = _frontmatter(
        _render(
            _TEMPLATE.replace("---\n\nBody", "steps: 40\n---\n\nBody"),
            extra_fields={"hidden": True, "color": "#ff6b6b", "steps": 7},
        )
    )
    assert fm["hidden"] is True
    assert fm["color"] == "#ff6b6b"
    assert fm["steps"] == 7
    assert "maxSteps" not in fm


def test_agent_options_absent_renders_nothing():
    fm = _frontmatter(_render(extra_fields={}))
    for key in ("hidden", "color"):
        assert key not in fm
    assert "steps" not in fm


def _options(config: dict, caps: dict, role: str = "developer") -> tuple[dict, SyncLog]:
    log = SyncLog()
    resolved = provider_transform._opencode_agent_frontmatter_options(
        config, "Opencode", role, caps, log,
    )
    return resolved, log


_ALL_CAPS = {
    "opencode-agent-hidden": True,
    "opencode-agent-color": True,
    "opencode-agent-steps": True,
}


def test_agent_options_require_their_flag():
    """A configured option without its capability is warned about and skipped."""
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": True},
    }}}}
    resolved, log = _options(config, {})
    assert resolved == {}
    assert any("opencode-agent-hidden" in w for w in log.warnings)


def test_agent_options_render_with_their_flag():
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": True, "color": "#AABBCC", "steps": 3},
    }}}}
    resolved, log = _options(config, _ALL_CAPS)
    assert resolved == {"hidden": True, "color": "#AABBCC", "steps": 3}
    assert log.warnings == []


def test_agent_options_invalid_values_are_skipped_with_a_warning():
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": "yes", "color": "red", "steps": 0},
    }}}}
    resolved, log = _options(config, _ALL_CAPS)
    assert resolved == {}
    assert len(log.warnings) == 3


def test_agent_options_unknown_role_is_a_noop():
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": True},
    }}}}
    resolved, log = _options(config, _ALL_CAPS, role="orchestrator")
    assert resolved == {}
    assert log.warnings == []


def test_agent_options_non_bool_flag_value_never_enables():
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": True},
    }}}}
    resolved, _ = _options(config, {"opencode-agent-hidden": "true"})
    assert resolved == {}


# ---------------------------------------------------------------------------
# wiring through the public transform
# ---------------------------------------------------------------------------


def test_public_transform_applies_the_opted_in_fields():
    """`_apply_agent_transform` wires caps + project options into the builder."""
    provider_config = {
        "Opencode": {
            "agent-transform": {
                "frontmatter-mechanism": "opencode-native-v2",
                "tools-format": "skip",
            },
        },
    }
    caps = {
        "Opencode": {
            "opencode-permission-external-directory": True,
            "opencode-agent-hidden": True,
            "opencode-agent-color": True,
            "opencode-agent-steps": True,
        },
    }
    config = {"provider-options": {"Opencode": {"agent-frontmatter": {
        "developer": {"hidden": True, "color": "#AABBCC", "steps": 5},
    }}}}
    out = provider_transform.transform_agent_content_for_provider(
        _TEMPLATE, provider="Opencode", role="developer", name="developer",
        description="desc", generated_from="gen", config=config,
        agent_meta_root=_REPO_ROOT, project_root=_REPO_ROOT,
        target_path=_REPO_ROOT / ".opencode" / "agents" / "developer.md",
        provider_config=provider_config, log=SyncLog(),
        provider_capabilities=caps,
    )
    fm = _frontmatter(out)
    assert fm["hidden"] is True
    assert fm["color"] == "#AABBCC"
    assert fm["steps"] == 5
    assert fm["permissions"][-1] == {
        "action": "external_directory", "resource": "*", "effect": "deny",
    }
