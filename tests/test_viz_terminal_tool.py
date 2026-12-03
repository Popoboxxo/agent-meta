"""#1171: viz terminal tool follows the resolved surface view (per profile).

Run: python3 -m pytest tests/test_viz_terminal_tool.py -q
"""
from pathlib import Path

import pytest

from scripts.lib.errors import SyncError
from scripts.lib.providers import load_providers_config
from scripts.lib.viz import _get_terminal_tool, inject_viz_prompt_block

REPO_ROOT = Path(__file__).resolve().parents[1]

# profile -> expected shell tool name (AG value UNVERIFIED / [LIVE-OFFEN] until #860)
PROFILE_SHELL = {"gemini-cli": "run_shell_command", "antigravity": "run_command"}


def _cfg(profile: str) -> dict:
    return {"provider-options": {"Gemini": {"surface-profile": profile}}}


@pytest.mark.parametrize("profile,expected", sorted(PROFILE_SHELL.items()))
def test_terminal_tool_per_profile(profile, expected):
    assert _get_terminal_tool("Gemini", REPO_ROOT, _cfg(profile)) == expected


def test_default_profile_and_no_config_unchanged():
    assert _get_terminal_tool("Gemini", REPO_ROOT) == "code_execution"
    assert _get_terminal_tool("Gemini", REPO_ROOT, {}) == "code_execution"
    assert _get_terminal_tool("Claude", REPO_ROOT, _cfg("gemini-cli")) == "Bash"


def test_no_agent_meta_root_returns_none():
    assert _get_terminal_tool("Gemini", None, _cfg("gemini-cli")) is None


def test_unknown_profile_is_an_error():
    with pytest.raises(SyncError):
        _get_terminal_tool("Gemini", REPO_ROOT, _cfg("no-such-profile"))


@pytest.mark.parametrize("profile,expected", sorted(PROFILE_SHELL.items()))
def test_inject_viz_prompt_block_passes_config(profile, expected):
    out = inject_viz_prompt_block(
        "---\nname: x\n---\nbody\n", "developer", "Gemini", True,
        agent_meta_root=REPO_ROOT, config=_cfg(profile))
    assert f"`{expected}`-Tool" in out


def test_inject_viz_prompt_block_default_without_config():
    out = inject_viz_prompt_block(
        "---\nname: x\n---\nbody\n", "developer", "Gemini", True,
        agent_meta_root=REPO_ROOT)
    assert "`code_execution`-Tool" in out


@pytest.mark.parametrize("profile,expected", sorted(PROFILE_SHELL.items()))
def test_registry_bash_name_matches_under_profile(profile, expected):
    pc = load_providers_config(REPO_ROOT, _cfg(profile))["Gemini"]
    assert pc["bash_tool_name"] == expected
    assert pc["agent-transform"]["tool-name-map"]["Bash"] == expected


def test_sync_caller_passes_config(monkeypatch):
    """agent_sync body-injection hands the project config to the viz block."""
    from scripts.lib import agent_sync, viz
    from scripts.lib.log import SyncLog

    seen = {}

    def fake(content, role, provider, viz_enabled, model="", agent_meta_root=None,
             viz_debug=False, config=None):
        seen["config"] = config
        return content

    monkeypatch.setattr(viz, "inject_viz_prompt_block", fake)
    cfg = {"viz": {"enabled": True, "mode": "dynamic"}, **_cfg("gemini-cli")}
    agent_sync._apply_agent_body_injections(
        "---\nname: x\n---\nbody\n", role="developer", name="developer",
        provider="Gemini", config=cfg, variables={}, log=SyncLog(),
        agent_meta_root=REPO_ROOT, debug_mode=False)
    assert seen.get("config") is cfg
