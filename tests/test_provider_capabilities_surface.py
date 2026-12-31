"""#1412 Gemini part -- per-surface runtime-gate data (AC-1412-3, AC-1412-4).

``runtime-gate-by-surface`` (provider-capabilities.yaml) maps a surface profile
(#1411) to a gate value; without a selected profile or without the key the
provider-wide ``runtime_gate`` applies. Antigravity facts stay
UNVERIFIED / [LIVE-OFFEN] (#860).

Run: python3 -m pytest tests/test_provider_capabilities_surface.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.hook_target import hook_target_status  # noqa: E402
from lib.consistency.runtime_gate_status import (  # noqa: E402
    _STATE_BY_TIER,
    runtime_gate_status_lines,
)
from lib.providers import (  # noqa: E402
    effective_runtime_gate_tier,
    load_provider_capabilities,
    load_providers_config,
    provider_runtime_gate_tier,
)
from lib.runtime_gate import RUNTIME_GATE_TIER_RANK  # noqa: E402
from lib.surface_view import (  # noqa: E402
    UnknownSurfaceProfile,
    effective_entry,
    resolve_runtime_gate,
    resolve_runtime_model_capability,
)

CAPS = yaml.safe_load(
    (REPO_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8")
)["capabilities"]


def _config(profile=None):
    config = {"ai-providers": ["Gemini"]}
    if profile is not None:
        config["provider-options"] = {"Gemini": {"surface-profile": profile}}
    return config


def _gate(profile=None):
    config = _config(profile)
    pcfg = load_providers_config(REPO_ROOT, config)
    return resolve_runtime_gate("Gemini", config, pcfg, CAPS)


def test_gemini_declares_gate_per_surface():
    # #1680/#1430 PR C: gemini-cli selects the verified settings.json hook contract.
    by_surface = CAPS["Gemini"]["runtime-gate-by-surface"]
    assert by_surface == {"antigravity": "hook", "gemini-cli": "hook"}
    assert CAPS["Gemini"]["runtime_gate"] == "hook"  # provider-wide fallback


def test_surfaces_match_declared_profiles():
    pcfg = load_providers_config(REPO_ROOT, _config())
    profiles = set(pcfg["Gemini"]["surface-profiles"])
    assert set(CAPS["Gemini"]["runtime-gate-by-surface"]) <= profiles


def test_resolution_distinguishes_antigravity_and_cli():
    # Both profiles now declare the hook tier (#1680); the unprofiled default
    # also falls back to runtime_gate: hook but fails the hook-target check.
    assert _gate("antigravity") == "hook"
    assert _gate("gemini-cli") == "hook"


def test_no_profile_falls_back_to_runtime_gate():
    assert _gate() == "hook"


def test_provider_without_key_falls_back():
    config = {"ai-providers": ["Claude"]}
    pcfg = load_providers_config(REPO_ROOT, config)
    assert resolve_runtime_gate("Claude", config, pcfg, CAPS) == "hook"


def test_status_line_default_unchanged_and_per_profile():
    def line(profile):
        config = _config(profile)
        pcfg = load_providers_config(REPO_ROOT, config)
        return runtime_gate_status_lines(config, pcfg, REPO_ROOT)

    default_lines = line(None)
    assert default_lines == ["Gemini: hook (enforced)"]
    assert line("antigravity") == ["Gemini: hook (enforced)"]
    assert line("gemini-cli") == ["Gemini: hook (enforced)"]


def test_surface_advisory_never_shows_enforced():
    caps = {"X": {"runtime_gate": "hook", "runtime-gate-by-surface": {"p": "advisory"}}}
    pcfg = {"X": {"hook_protocol": "claude-code-json", "has_hooks": True,
                  "surface-profiles": {"p": {}}}}
    config = {"ai-providers": ["X"], "provider-options": {"X": {"surface-profile": "p"}}}
    from lib import providers as providers_lib
    assert providers_lib.provider_runtime_gate_tier(pcfg["X"], caps["X"]) == "hook"
    lines = _status(config, pcfg, caps)
    assert lines == ["X: advisory (advisory)"]
    assert "(enforced)" not in lines[0]


def _status(config, pcfg, caps):
    from unittest import mock
    with mock.patch("lib.consistency.runtime_gate_status.providers_lib."
                    "load_provider_capabilities", return_value=caps):
        with mock.patch("lib.consistency.runtime_gate_status.providers_lib."
                        "resolve_providers", return_value=config["ai-providers"]):
            return runtime_gate_status_lines(config, pcfg, REPO_ROOT)


def test_selected_profile_missing_in_map_falls_back():
    caps = {"X": {"runtime_gate": "hook", "runtime-gate-by-surface": {"other": "advisory"}}}
    pcfg = {"X": {"surface-profiles": {"p": {}, "other": {}}}}
    config = {"provider-options": {"X": {"surface-profile": "p"}}}
    assert resolve_runtime_gate("X", config, pcfg, caps) == "hook"


def test_null_map_entry_falls_back_to_runtime_gate():
    caps = {"X": {"runtime_gate": "hook", "runtime-gate-by-surface": {"p": None}}}
    pcfg = {"X": {"surface-profiles": {"p": {}}}}
    config = {"provider-options": {"X": {"surface-profile": "p"}}}
    assert resolve_runtime_gate("X", config, pcfg, caps) == "hook"


def test_wrapped_capabilities_document_accepted():
    caps = {"capabilities": CAPS}
    config = _config("gemini-cli")
    pcfg = load_providers_config(REPO_ROOT, config)
    assert resolve_runtime_gate("Gemini", config, pcfg, caps) == "hook"


def test_unknown_surface_profile_does_not_abort_status_line():
    config = _config("bogus")
    pcfg = load_providers_config(REPO_ROOT, _config())  # bogus would raise here
    lines = runtime_gate_status_lines(config, pcfg, REPO_ROOT)
    assert lines == ["Gemini: hook (enforced)"]


def test_all_surface_gate_values_are_valid_tiers():
    valid = {"hook", "plugin", "permission", "advisory"}
    for provider, caps in CAPS.items():
        for surface, value in (caps.get("runtime-gate-by-surface") or {}).items():
            assert value in valid, (provider, surface, value)


def test_effective_tier_follows_selected_surface():
    """AC-1428.1: the effective tier follows provider-options.surface-profile."""

    def effective(profile=None):
        config = _config(profile)
        pcfg = load_providers_config(REPO_ROOT, config)
        return effective_runtime_gate_tier("Gemini", config, pcfg, CAPS)

    assert effective("gemini-cli") == "hook"
    assert effective("antigravity") == "hook"
    assert effective() == "hook"


def test_effective_tier_keeps_permission_without_flags():
    """AC-1428.2: the registry is unwrapped, never forwarded raw (F5)."""
    config = {
        "ai-providers": ["Opencode"],
        "provider-options": {"Opencode": {"surface-version": "v1"}},
    }
    pcfg = load_providers_config(REPO_ROOT, config)
    pc = pcfg["Opencode"]
    assert not pc.get("has_hooks")
    assert not pc.get("has_plugins")
    wrapped = {"capabilities": load_provider_capabilities(REPO_ROOT)}
    assert effective_runtime_gate_tier("Opencode", config, pcfg, wrapped) == "permission"


def test_effective_tier_matches_flags_without_profile():
    """AC-1428.3: no profile selection is byte-identical to the flag tier."""
    pcfg = load_providers_config(REPO_ROOT, {})
    for provider, pc in pcfg.items():
        caps = CAPS.get(provider, {})
        assert effective_runtime_gate_tier(provider, {}, pcfg, CAPS) == (
            provider_runtime_gate_tier(pc, caps)
        ), provider


def test_surface_maps_only_declare_advisory_or_hook():
    """AC-1428.7: the config invariant behind the unmodified permission branch."""
    for provider, caps in CAPS.items():
        by_surface = caps.get("runtime-gate-by-surface") or {}
        assert set(by_surface.values()) <= {"advisory", "hook"}, provider
        if caps.get("runtime_gate") == "permission":
            assert not by_surface, provider


def test_effective_tier_is_never_stronger_than_declared():
    """AC-1428.8: a surface declaration may only weaken, never strengthen.

    The baseline uses the explicit v1 surface (the pre-#1727 default): the v2
    default resolves the verified plugin tier above the declared capability
    label by design, so the "declaration may only weaken" invariant is checked
    on the surface-less v1 baseline.
    """
    for provider, caps in CAPS.items():
        by_surface = caps.get("runtime-gate-by-surface") or {}
        for surface in by_surface:
            config = {"provider-options": {provider: {"surface-profile": surface}}}
            pcfg = load_providers_config(REPO_ROOT, config)
            declared = resolve_runtime_gate(provider, config, pcfg, CAPS)
            effective = effective_runtime_gate_tier(provider, config, pcfg, CAPS)
            assert RUNTIME_GATE_TIER_RANK[effective] <= RUNTIME_GATE_TIER_RANK[declared], (
                provider,
                surface,
            )
        base_config = {"provider-options": {provider: {"surface-version": "v1"}}}
        base_pcfg = load_providers_config(REPO_ROOT, base_config)
        declared = resolve_runtime_gate(provider, base_config, base_pcfg, CAPS)
        effective = effective_runtime_gate_tier(provider, base_config, base_pcfg, CAPS)
        assert RUNTIME_GATE_TIER_RANK[effective] <= RUNTIME_GATE_TIER_RANK[declared], provider


def test_status_line_parity_with_effective_tier():
    """AC-1428.11 / #1680: the status-line state matches the helper tier; a
    hook-tier mismatch on the default surface reads ``not enforced: ...``."""
    for profile in ("gemini-cli", "antigravity", None):
        config = _config(profile)
        pcfg = load_providers_config(REPO_ROOT, config)
        tier = effective_runtime_gate_tier("Gemini", config, pcfg, CAPS)
        lines = runtime_gate_status_lines(config, pcfg, REPO_ROOT)
        assert lines and lines[0].startswith("Gemini: "), profile
        state = lines[0].rsplit("(", 1)[1].rstrip(")")
        if tier == "hook":
            status, _reason = hook_target_status(
                effective_entry(pcfg["Gemini"], profile))
            if status != "match":
                assert state.startswith("not enforced:"), (profile, tier, lines)
                continue
        assert state == _STATE_BY_TIER[tier], (profile, tier, lines)


# --- IC-3 runtime model-override capability (SPEC-ORCHESTRATOR-MODEL-ROUTING) ---

_RUNTIME_MODEL_BASE = {
    "supported": False,
    "verified_state": "UNVERIFIED",
    "tool_param": None,
    "value_kind": None,
    "token_map": {},
    "probe_ref": None,
}


def _runtime_caps(overlay=None):
    declaration = dict(_RUNTIME_MODEL_BASE)
    if overlay is not None:
        declaration["by-surface"] = {"surface-a": overlay}
    return {"X": {"runtime_model_override": declaration}}


def _runtime_pcfg():
    return {"X": {"surface-profiles": {"surface-a": {}}}}


def test_resolve_runtime_model_capability_without_profile():
    caps = _runtime_caps({"supported": True, "tool_param": "model"})
    resolved = resolve_runtime_model_capability("X", {}, _runtime_pcfg(), caps)
    assert resolved["supported"] is False
    assert resolved["tool_param"] is None
    assert resolved["verified_state"] == "UNVERIFIED"


def test_resolve_runtime_model_capability_antigravity_overlay():
    caps = _runtime_caps({
        "supported": True,
        "verified_state": "DOCUMENTED",
        "tool_param": "model",
        "value_kind": "enum-token",
    })
    config = {"provider-options": {"X": {"surface-profile": "surface-a"}}}
    resolved = resolve_runtime_model_capability("X", config, _runtime_pcfg(), caps)
    assert resolved["supported"] is True
    assert resolved["verified_state"] == "DOCUMENTED"
    assert resolved["tool_param"] == "model"
    assert resolved["value_kind"] == "enum-token"
    # base keys not overridden stay inherited
    assert resolved["token_map"] == {}
    assert resolved["probe_ref"] is None


def test_gemini_runtime_model_capability_is_surface_scoped():
    """AC-19: the Antigravity overlay never leaks into the CLI surface."""
    base = resolve_runtime_model_capability("Gemini", {}, load_providers_config(REPO_ROOT), CAPS)
    assert base["supported"] is False
    assert base["tool_param"] is None

    cli_config = _config("gemini-cli")
    cli = resolve_runtime_model_capability(
        "Gemini", cli_config, load_providers_config(REPO_ROOT, cli_config), CAPS)
    assert cli["supported"] is False
    assert cli["tool_param"] is None

    ag_config = _config("antigravity")
    antigravity = resolve_runtime_model_capability(
        "Gemini", ag_config, load_providers_config(REPO_ROOT, ag_config), CAPS)
    assert antigravity["supported"] is True
    assert antigravity["verified_state"] == "UNVERIFIED"
    assert antigravity["tool_param"] == "model"
    assert antigravity["value_kind"] == "enum-token"
    assert antigravity["token_map"] == {}


def test_resolve_runtime_model_capability_wrapped_document_and_unknown_provider():
    caps = {"capabilities": _runtime_caps()}
    resolved = resolve_runtime_model_capability("X", {}, _runtime_pcfg(), caps)
    assert resolved["supported"] is False
    assert resolve_runtime_model_capability("Unknown", {}, {}, caps) == {}


def test_resolve_runtime_model_capability_unknown_profile_raises():
    caps = _runtime_caps()
    config = {"provider-options": {"X": {"surface-profile": "bogus"}}}
    with pytest.raises(UnknownSurfaceProfile):
        resolve_runtime_model_capability("X", config, _runtime_pcfg(), caps)


def test_missing_provider_registry_entry_names_the_missing_entry():
    config = {"provider-options": {"Missing": {"surface-profile": "x"}}}
    with pytest.raises(UnknownSurfaceProfile, match="has no entry"):
        resolve_runtime_gate("Missing", config, {}, CAPS)
