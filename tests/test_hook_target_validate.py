"""``hook-target`` validate check (#1430, IC-2).

Matrix on the real registry (Gemini is the only hook-enabled provider with a
protocol AND a product today) plus synthetic malformed entries, the
protocol->product parity (AC-1430-3) and the provider-agnostic guard.

Run: python3 -m pytest -q tests/test_hook_target_validate.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.hook_target import (  # noqa: E402
    CHECK_HOOK_TARGET,
    check_hook_targets,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.providers import (  # noqa: E402
    HOOK_PROTOCOL_PRODUCT,
    SUPPORTED_HOOK_PROTOCOLS,
    load_providers_config,
)

_GEMINI_CLI = {"provider-options": {"Gemini": {"surface-profile": "gemini-cli"}}}
_ANTIGRAVITY = {"provider-options": {"Gemini": {"surface-profile": "antigravity"}}}


def _findings(config) -> list:
    registry = load_providers_config(_REPO_ROOT, config)
    return check_hook_targets(config, registry)


# ------------------------------------------------------------- real registry

def test_explicit_gemini_cli_profile_is_an_error():
    """The gemini-cli surface names the CLI, but the inherited Antigravity
    protocol registers in .agents/hooks.json -> ERROR naming both sides."""
    findings = _findings(_GEMINI_CLI)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert finding.check == CHECK_HOOK_TARGET
    assert ".agents/hooks.json" in finding.message
    assert "gemini-cli" in finding.message
    assert "antigravity" in finding.message


def test_antigravity_profile_is_clean():
    assert _findings(_ANTIGRAVITY) == []


def test_no_profile_selection_warns():
    """Default surface (no explicit profile): same mismatch, WARNING only
    (spec OQ-3/OQ-8) -- the exit code is unaffected."""
    findings = _findings({})
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].check == CHECK_HOOK_TARGET


def test_profile_override_wins_over_the_block_product():
    """Effective product = profile over block; a raw registry entry is
    overlaid exactly like apply_surface_profiles does."""
    entry = {
        "has_hooks": True,
        "hook_protocol": "antigravity-hooks-json",
        "hooks_config_file": ".agents/hooks.json",
        "hook_product": "gemini-cli",
        "surface-profiles": {"antigravity": {"hook_product": "antigravity"}},
    }
    config = {"provider-options": {"X": {"surface-profile": "antigravity"}}}
    assert check_hook_targets(config, {"X": entry}) == []
    # Without the profile the block default is the mismatch (WARNING).
    findings = check_hook_targets({}, {"X": entry})
    assert [f.severity for f in findings] == [Severity.WARNING]


# -------------------------------------------------------- no-finding paths

def test_missing_hook_product_yields_no_finding():
    registry = {"X": {"has_hooks": True, "hook_protocol": "claude-code-json"}}
    assert check_hook_targets({}, registry) == []


def test_artifact_names_the_registration_document_then_the_hooks_dir():
    """The message names hooks_config_file when present, else hooks_dir."""
    base = {"has_hooks": True, "hook_protocol": "antigravity-hooks-json",
            "hook_product": "gemini-cli"}
    (config_file,) = check_hook_targets(
        {}, {"X": dict(base, hooks_config_file=".x/hooks.json", hooks_dir=".x/hooks")})
    assert ".x/hooks.json" in config_file.message
    (hooks_dir,) = check_hook_targets(
        {}, {"X": dict(base, hooks_dir=".x/hooks")})
    assert ".x/hooks" in hooks_dir.message


def test_artifact_falls_back_to_the_provider_hook_default():
    """Neither artifact key: still one finding, naming the default."""
    (finding,) = check_hook_targets(
        {}, {"X": {"has_hooks": True, "hook_protocol": "antigravity-hooks-json",
                   "hook_product": "gemini-cli"}})
    assert "(provider hook default)" in finding.message


def test_unknown_or_unsupported_protocol_yields_no_finding():
    registry = {
        "X": {"has_hooks": True, "hook_protocol": "not-a-protocol",
              "hook_product": "claude-code"},
        "Y": {"has_hooks": True, "hook_protocol": None,
              "hook_product": "claude-code"},
        # has_hooks false: never checked, whatever the product says.
        "Z": {"has_hooks": False, "hook_protocol": "antigravity-hooks-json",
              "hook_product": "gemini-cli"},
    }
    assert check_hook_targets({}, registry) == []


# ------------------------------------------------------------------ parity

def test_supported_protocols_and_product_table_are_in_parity():
    """AC-1430-3: every supported protocol has a product entry and vice versa
    (the gemini-cli entry arrives with its protocol in PR C)."""
    assert set(HOOK_PROTOCOL_PRODUCT) == SUPPORTED_HOOK_PROTOCOLS
    assert all(HOOK_PROTOCOL_PRODUCT.values())


# --------------------------------------------------------------- malformed

def test_malformed_config_never_raises():
    assert check_hook_targets(None, None) == []
    assert check_hook_targets([], "not-a-mapping") == []
    assert check_hook_targets({}, {"X": None}) == []
    assert check_hook_targets({}, {"X": "not-a-mapping"}) == []
    # Unhashable protocol + a profile body of the wrong shape: skip, no raise.
    assert check_hook_targets(
        {"provider-options": {"X": {"surface-profile": "p"}}},
        {"X": {"has_hooks": True, "hook_protocol": ["list"],
               "surface-profiles": {"p": "not-a-mapping"}}},
    ) == []
    # Unknown profile selection is the surface-profile check's finding.
    assert check_hook_targets(
        {"provider-options": {"X": {"surface-profile": "nope"}}},
        {"X": {"has_hooks": True, "hook_protocol": "claude-code-json",
               "hook_product": "antigravity"}},
    ) == []
    # provider-options of the wrong type: no selection -> WARNING, no raise.
    findings = check_hook_targets(
        {"provider-options": []},
        {"X": {"has_hooks": True, "hook_protocol": "claude-code-json",
               "hook_product": "antigravity"}},
    )
    assert [f.severity for f in findings] == [Severity.WARNING]
    # Non-string product: reported (never blindly trusted), still no raise.
    (finding,) = check_hook_targets(
        {}, {"X": {"has_hooks": True, "hook_protocol": "claude-code-json",
                   "hook_product": {"nested": "mapping"}}})
    assert "{'nested': 'mapping'}" in finding.message


# ------------------------------------------------------ provider neutrality

def test_module_contains_no_provider_literal():
    """The guarded literals derive from the registry, so a new provider is
    covered without editing this list."""
    registry = yaml.safe_load(
        (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    text = (_REPO_ROOT / "scripts" / "lib" / "consistency" / "hook_target.py").read_text(
        encoding="utf-8")
    for literal in sorted(registry["providers"]):
        assert literal not in text, f"provider literal {literal!r} in module"
