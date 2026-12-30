"""#1444: UNVERIFIED provider surfaces are visible at build time (IC-1444-1/-3).

The doctor keeps its per-surface INFO findings (11). The sync build adds one
run-level warning line per active provider with target-bearing UNVERIFIED
surfaces, so a project can see that generated artifacts may be ignored without
opening ``provider-capabilities.yaml``.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.consistency.surface_verification import unverified_surfaces  # noqa: E402
from lib.providers import load_provider_capabilities  # noqa: E402
from lib.sync_pipeline import _surface_unverified_notice  # noqa: E402

_EXPECTED = {
    "Claude": ["commands", "mcp", "settings"],
    "Gemini": ["commands", "mcp", "settings", "skills"],
    "Opencode": ["commands", "mcp", "settings", "skills"],
}

_RATIONALE_EVIDENCE = re.compile(
    r"unverified|not verified|no runtime|missing evidence|source gap|probe|verify",
    re.IGNORECASE,
)


def _caps():
    return load_provider_capabilities(_ROOT)


def test_unverified_surfaces_counts_eleven_pairs():
    caps = _caps()
    pairs = {
        provider: unverified_surfaces(caps.get(provider) or {})
        for provider in _EXPECTED
    }
    assert pairs == _EXPECTED
    assert sum(len(surfaces) for surfaces in pairs.values()) == 11


def test_unverified_surfaces_ignores_untargeted_surfaces():
    caps = _caps()
    # workspace_agents_autoload is UNVERIFIED but has no target key.
    assert "workspace_agents_autoload" not in unverified_surfaces(caps["Claude"])
    assert "agents" not in unverified_surfaces(caps["Claude"])


def test_unverified_surfaces_is_fail_safe():
    assert unverified_surfaces({}) == []
    assert unverified_surfaces(None) == []  # type: ignore[arg-type]
    assert unverified_surfaces({"surface_verified_state": []}) == []  # type: ignore[arg-type]


def test_notice_has_one_deterministic_line_per_active_provider():
    providers = ["Claude", "Gemini", "Opencode"]
    lines = _surface_unverified_notice(providers, _caps())
    assert len(lines) == 3
    assert lines == _surface_unverified_notice(providers, _caps())  # idempotent
    assert lines[0] == (
        "surface-unverified: Claude commands, mcp, settings "
        "(generated artifacts may be ignored; verify the surface at runtime "
        "or accept the documented gap; rationale: provider-capabilities.yaml "
        "surface_rationale)")
    assert all(line.startswith("surface-unverified: ") for line in lines)
    assert [line.split()[1] for line in lines] == providers


def test_notice_is_empty_without_registry_or_surfaces():
    caps = _caps()
    assert _surface_unverified_notice(["Claude"], {}) == []
    assert _surface_unverified_notice([], caps) == []
    assert _surface_unverified_notice(["Continue"], {}) == []


def test_every_unverified_target_surface_has_a_quality_rationale():
    caps = _caps()
    for provider, expected in _EXPECTED.items():
        rationale = caps[provider].get("surface_rationale") or {}
        assert sorted(rationale) == expected, provider
        for surface in expected:
            text = str(rationale[surface])
            assert len(text) >= 40, (provider, surface, text)
            assert not re.search(r"TODO|TBD|FIXME", text, re.IGNORECASE), (
                provider, surface, text)
            assert _RATIONALE_EVIDENCE.search(text), (provider, surface, text)
