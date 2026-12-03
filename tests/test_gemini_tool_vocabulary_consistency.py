"""Consistency checks for the terminal/command tool vocabulary (#1171).

Issue #1171 pins the invariant that a provider's Bash tool name is spelled
identically across its three configuration surfaces. Two models apply:
explicit surface profiles (gemini-cli, antigravity) are aligned and pinned by
parametrized tests; the DEFAULT profile keeps its legacy mixed vocabulary until
the #860 runtime probe, so its single-surface invariant test is
xfail(strict=True): it becomes a hard failure the moment the values are
aligned, prompting removal of the marker.

The second test is data-driven over the YAML keys: any provider that declares
a ``tool-name-map["Bash"]`` override must also carry a ``terminal_tool`` entry.
It contains no provider-name branching.

Run: python3 -m pytest tests/test_gemini_tool_vocabulary_consistency.py -q
"""

from pathlib import Path

import pytest

from scripts.lib.frontmatter import load_provider_tools_config
from scripts.lib.providers import load_providers_config

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.xfail(strict=True, reason="Default-Profil, Flip nach #860 (#1171)")
def test_bash_vocabulary_is_single_per_gemini_surface():
    """Pin the target invariant: one spelling of the Bash tool per surface.

    Default profile only: ``bash_tool_name == terminal_tool == code_execution``
    but the agent-transform map says ``run_command`` — the assertion fails,
    which is the expected xfail until the #860 runtime probe (flip).
    """
    pc = load_providers_config(REPO_ROOT)["Gemini"]
    mapped = pc["agent-transform"]["tool-name-map"]["Bash"]
    terminal = load_provider_tools_config(REPO_ROOT)["terminal_tool"]["Gemini"]
    assert pc["bash_tool_name"] == terminal == mapped


def test_every_provider_with_bash_tool_map_has_terminal_tool():
    """Data-driven: a Bash name override implies a non-empty terminal_tool.

    Iterates the provider keys from ``ai-providers.yaml`` itself — no provider
    name is hardcoded here, so the check holds for any added surface.
    """
    providers = load_providers_config(REPO_ROOT)
    terminal_tools = load_provider_tools_config(REPO_ROOT)["terminal_tool"]

    for name, cfg in providers.items():
        tool_name_map = (cfg.get("agent-transform") or {}).get("tool-name-map") or {}
        if not tool_name_map.get("Bash"):
            continue
        assert terminal_tools.get(name), (
            f"{name}: tool-name-map['Bash'] is set but terminal_tool is missing/empty"
        )


# #1171: per explicit surface profile the three vocabulary sources agree.
# gemini-cli: run_shell_command (gemini-cli base-declarations.ts:56, retrieved
# 2026-12-01, verified from source); antigravity: run_command (Antigravity docs
# https://antigravity.google/docs/tools -- UNVERIFIED / [LIVE-OFFEN] until #860).
@pytest.mark.parametrize("profile,expected", [
    ("gemini-cli", "run_shell_command"),
    ("antigravity", "run_command"),
])
def test_bash_vocabulary_consistent_per_profile(profile, expected):
    from scripts.lib.surface_view import resolve_surface_view

    config = {"provider-options": {"Gemini": {"surface-profile": profile}}}
    providers = load_providers_config(REPO_ROOT, config)
    view = resolve_surface_view(
        "Gemini", config, providers, load_provider_tools_config(REPO_ROOT), {})
    mapped = view["tool-name-map"]["Bash"]
    assert view["bash_tool_name"] == view["terminal_tool"] == mapped == expected


def test_default_profile_keeps_documented_divergence():
    from scripts.lib.surface_view import resolve_surface_view

    providers = load_providers_config(REPO_ROOT)
    view = resolve_surface_view(
        "Gemini", {}, providers, load_provider_tools_config(REPO_ROOT), {})
    assert view["surface-profile"] is None
    assert (view["bash_tool_name"], view["terminal_tool"], view["tool-name-map"]["Bash"]) == (
        "code_execution", "code_execution", "run_command")


def test_hook_known_tool_names_accepts_both_profile_names():
    """Neither shell name is demanded or rejected by the hook allow-list check."""
    from scripts.lib.consistency.hook_known_tool_names import (
        check_unknown_tool_names,
        load_expected_tool_names,
    )

    findings = check_unknown_tool_names(REPO_ROOT, REPO_ROOT, {}, {})
    text = " ".join(f.message for f in findings)
    for name in ("run_shell_command", "run_command"):
        assert f"'{name}'" not in text
    expected = {n.casefold() for n in load_expected_tool_names(REPO_ROOT)}
    assert "run_shell_command" not in expected


def test_every_surface_profile_has_consistent_bash_vocabulary():
    """Data-driven: every declared profile of every provider is consistent.

    Profiles that set a shell name must set all three sources to one value.
    No provider or profile name is hardcoded.
    """
    from scripts.lib.surface_view import declared_surface_profiles, resolve_surface_view

    raw = load_providers_config(REPO_ROOT)
    tools = load_provider_tools_config(REPO_ROOT)
    checked = 0
    for provider, entry in raw.items():
        for profile, body in declared_surface_profiles(entry).items():
            if "bash_tool_name" not in body:
                continue
            config = {"provider-options": {provider: {"surface-profile": profile}}}
            view = resolve_surface_view(
                provider, config, load_providers_config(REPO_ROOT, config), tools, {})
            mapped = view["tool-name-map"].get("Bash")
            assert view["bash_tool_name"] == view["terminal_tool"] == mapped, (
                f"{provider}/{profile}: {view['bash_tool_name']!r} / "
                f"{view['terminal_tool']!r} / {mapped!r}")
            checked += 1
    assert checked >= 2
