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

from lib.consistency.runtime_gate_status import runtime_gate_status_lines  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.surface_view import resolve_runtime_gate  # noqa: E402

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
    by_surface = CAPS["Gemini"]["runtime-gate-by-surface"]
    assert by_surface == {"antigravity": "hook", "gemini-cli": "advisory"}
    assert CAPS["Gemini"]["runtime_gate"] == "hook"  # provider-wide fallback


def test_surfaces_match_declared_profiles():
    pcfg = load_providers_config(REPO_ROOT, _config())
    profiles = set(pcfg["Gemini"]["surface-profiles"])
    assert set(CAPS["Gemini"]["runtime-gate-by-surface"]) <= profiles


def test_resolution_distinguishes_antigravity_and_cli():
    assert _gate("antigravity") == "hook"
    assert _gate("gemini-cli") == "advisory"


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

    assert line(None) == ["Gemini: hook (enforced)"]
    assert line("antigravity") == ["Gemini: hook (enforced)"]
    assert line("gemini-cli") == ["Gemini: advisory (advisory)"]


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
    assert resolve_runtime_gate("Gemini", config, pcfg, caps) == "advisory"


def test_unknown_surface_profile_does_not_abort_status_line():
    config = _config("bogus")
    pcfg = load_providers_config(REPO_ROOT, _config())  # bogus would raise here
    lines = runtime_gate_status_lines(config, pcfg, REPO_ROOT)
    assert lines == ["Gemini: hook (enforced)"]  # falls back to runtime_gate


def test_all_surface_gate_values_are_valid_tiers():
    valid = {"hook", "plugin", "permission", "advisory"}
    for provider, caps in CAPS.items():
        for surface, value in (caps.get("runtime-gate-by-surface") or {}).items():
            assert value in valid, (provider, surface, value)
