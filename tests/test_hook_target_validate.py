"""``hook-target`` validate check (#1430, IC-2).

Matrix on the real registry (Gemini is the only hook-enabled provider with a
protocol AND a product today) plus synthetic malformed entries, the
protocol->product parity (AC-1430-3) and the provider-agnostic guard.

Run: python3 -m pytest -q tests/test_hook_target_validate.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.hook_target import (  # noqa: E402
    CHECK_HOOK_TARGET,
    check_hook_event_maps,
    check_hook_targets,
    hook_target_status,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.consistency.runtime_gate_status import runtime_gate_status_lines  # noqa: E402
from lib.providers import (  # noqa: E402
    GEMINI_CLI_HOOK_PROTOCOL,
    HOOK_PROTOCOL_PRODUCT,
    SUPPORTED_HOOK_PROTOCOLS,
    load_providers_config,
)

_GEMINI_CLI = {"provider-options": {"Gemini": {"surface-profile": "gemini-cli"}}}
_ANTIGRAVITY = {"provider-options": {"Gemini": {"surface-profile": "antigravity"}}}


def _findings(config) -> list:
    registry = load_providers_config(_REPO_ROOT, config)
    return check_hook_targets(config, registry)


def _status(config) -> list[str]:
    registry = load_providers_config(_REPO_ROOT, config)
    return runtime_gate_status_lines(config, registry, _REPO_ROOT)


def _status_with_caps(config, provider_config, caps) -> list[str]:
    with mock.patch("lib.consistency.runtime_gate_status.providers_lib."
                    "load_provider_capabilities", return_value=caps):
        with mock.patch("lib.consistency.runtime_gate_status.providers_lib."
                        "resolve_providers",
                        return_value=list(config.get("ai-providers", []))):
            return runtime_gate_status_lines(config, provider_config, _REPO_ROOT)


# ------------------------------------------------- enforcement status (#1680)

@pytest.mark.parametrize("protocol,expected", sorted(HOOK_PROTOCOL_PRODUCT.items()))
def test_status_line_enforced_only_for_matching_hook_product(protocol, expected):
    caps = {"X": {"runtime_gate": "hook"}}
    config = {"ai-providers": ["X"]}
    match = {"has_hooks": True, "hook_protocol": protocol, "hook_product": expected}
    assert _status_with_caps(config, {"X": match}, caps) == ["X: hook (enforced)"]

    other = f"{expected}-other"
    mismatch = {"has_hooks": True, "hook_protocol": protocol, "hook_product": other}
    (line,) = _status_with_caps(config, {"X": mismatch}, caps)
    assert line.startswith("X: hook (not enforced:")
    assert protocol in line and expected in line and other in line
    assert "(enforced)" not in line


def test_status_line_gemini_cli_profile_is_enforced():
    config = {"ai-providers": ["Gemini"], **_GEMINI_CLI}
    assert _findings(config) == []
    assert _status(config) == ["Gemini: hook (enforced)"]


def test_status_line_antigravity_profile_is_enforced():
    config = {"ai-providers": ["Gemini"], **_ANTIGRAVITY}
    assert _findings(config) == []
    assert _status(config) == ["Gemini: hook (enforced)"]


def test_status_line_fresh_gemini_reports_not_enforced_mismatch():
    """Fresh Gemini default: check_hook_targets warns and the status line names
    the same mismatch -- the two lines no longer contradict each other."""
    config = {"ai-providers": ["Gemini"]}
    findings = _findings(config)
    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert findings[0].check == CHECK_HOOK_TARGET
    (line,) = _status(config)
    assert line.startswith("Gemini: hook (not enforced:")
    assert "mismatch" in line
    assert "antigravity" in line and "gemini-cli" in line
    assert "(enforced)" not in line


def test_status_line_claude_remains_enforced():
    config = {"ai-providers": ["Claude"]}
    assert _status(config) == ["Claude: hook (enforced)"]


def test_status_line_missing_hook_product_reports_not_enforced():
    """Hook provider without hook_product: missing-product line, no raise."""
    caps = {"X": {"runtime_gate": "hook"}}
    config = {"ai-providers": ["X"]}
    entry = {"has_hooks": True, "hook_protocol": "claude-code-json"}
    status, reason = hook_target_status(entry)
    assert status == "missing-product"
    assert "hook_product" in reason
    (line,) = _status_with_caps(config, {"X": entry}, caps)
    assert line.startswith("X: hook (not enforced:")
    assert "hook_product" in line
    assert "(enforced)" not in line


@pytest.mark.parametrize(
    "runtime_gate,expected",
    [("permission", "X: permission (partial)"), (None, "X: advisory (advisory)")],
)
def test_status_line_non_hook_tiers_ignore_hook_product_mismatch(runtime_gate, expected):
    """Only the hook tier consults hook_target_status; permission/advisory
    tiers never render 'not enforced' even with a mismatched hook_product."""
    caps = {"X": {"runtime_gate": runtime_gate}} if runtime_gate else {}
    config = {"ai-providers": ["X"]}
    entry = {
        "has_hooks": False,
        "hook_protocol": "claude-code-json",
        "hook_product": "antigravity",
    }
    assert _status_with_caps(config, {"X": entry}, caps) == [expected]


def test_fallback_registry_claude_reports_enforced(tmp_path):
    """Fallback Claude entry carries hook_product claude-code, so the status
    line agrees with the real registry instead of reporting missing-product."""
    provider_config = load_providers_config(tmp_path)
    assert set(provider_config) == {"Claude"}
    config = {"ai-providers": ["Claude"]}
    assert runtime_gate_status_lines(config, provider_config, _REPO_ROOT) == [
        "Claude: hook (enforced)"
    ]


# ------------------------------------------------------------- real registry

def test_explicit_gemini_cli_profile_is_clean():
    """PR C: the gemini-cli profile registers the hooks in the artifact the CLI
    reads (.gemini/settings.json), so the hook-target check has no finding."""
    assert _findings(_GEMINI_CLI) == []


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
    (the gemini-cli entry is part of PR C)."""
    assert set(HOOK_PROTOCOL_PRODUCT) == SUPPORTED_HOOK_PROTOCOLS
    assert all(HOOK_PROTOCOL_PRODUCT.values())


def test_profile_hook_protocols_are_whitelisted():
    """Sequence trap (spec §7A, R8), invariant over the WHOLE registry: a
    profile that sets hook_protocol must use a supported protocol -- otherwise
    provider_hooks_supported() turns false for the selected profile and hooks
    are silently not deployed."""
    registry = load_providers_config(_REPO_ROOT, {})
    declared = [
        (provider, name, body.get("hook_protocol"))
        for provider, entry in registry.items()
        for name, body in (entry.get("surface-profiles") or {}).items()
        if isinstance(body, dict) and body.get("hook_protocol") is not None
    ]
    assert declared, "no profile declares hook_protocol -- invariant would be vacuous"
    for provider, name, protocol in declared:
        assert protocol in SUPPORTED_HOOK_PROTOCOLS, (provider, name, protocol)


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


def test_gemini_cli_protocol_is_supported_with_writer():
    """PR C: the writer exists, so the protocol is whitelisted and mapped to
    its product (sequence trap, spec §7A: profile activation follows)."""
    assert GEMINI_CLI_HOOK_PROTOCOL in SUPPORTED_HOOK_PROTOCOLS
    assert GEMINI_CLI_HOOK_PROTOCOL in HOOK_PROTOCOL_PRODUCT
    assert HOOK_PROTOCOL_PRODUCT[GEMINI_CLI_HOOK_PROTOCOL] == "gemini-cli"


# ------------------------------------------------------------- event map (IC-4)

def _hook_root(tmp_path: Path, *events: str) -> Path:
    """Synthetic agent-meta checkout whose hook sources declare *events*."""
    d = tmp_path / "agent-meta" / "hooks" / "1-generic"
    d.mkdir(parents=True, exist_ok=True)
    for i, event in enumerate(events):
        (d / f"h{i}.sh").write_text(
            f"#!/bin/bash\n# hook: h{i}\n# version: 1.0.0\n# event: {event}\nexit 0\n",
            encoding="utf-8",
        )
    return tmp_path / "agent-meta"


def _event_findings(
    tmp_path: Path,
    event_map,
    *,
    events: tuple[str, ...] = ("PreToolUse", "PostToolUse"),
    config: dict | None = None,
    entry: dict | None = None,
) -> list:
    root = _hook_root(tmp_path, *events)
    provider_entry = dict(entry or {"has_hooks": True})
    if event_map is not _ABSENT:
        provider_entry["hook_event_map"] = event_map
    return check_hook_event_maps(config or {}, {"X": provider_entry}, root)


class _Absent:
    """Sentinel: the hook_event_map key is not written at all."""


_ABSENT = _Absent()


def test_valid_event_map_has_no_findings(tmp_path):
    assert _event_findings(
        tmp_path, {"PreToolUse": "BeforeTool", "PostToolUse": "AfterTool"}) == []


def test_non_mapping_event_map_is_a_warning(tmp_path):
    (finding,) = _event_findings(tmp_path, ["PreToolUse"])
    assert finding.severity == Severity.WARNING
    assert finding.check == CHECK_HOOK_TARGET
    assert "must be a mapping" in finding.message


def test_unknown_agent_meta_event_is_a_warning(tmp_path):
    (finding,) = _event_findings(tmp_path, {"NotAnEvent": "BeforeTool"})
    assert finding.severity == Severity.WARNING
    assert finding.check == CHECK_HOOK_TARGET
    assert "not an agent-meta runtime event" in finding.message
    # The known set is named -- derived, never a second hardcoded list.
    assert "PreToolUse" in finding.message


def test_non_runtime_event_is_not_a_valid_key(tmp_path):
    """`Manual` is declared by a source but excluded from the runtime set."""
    (finding,) = _event_findings(
        tmp_path, {"Manual": "BeforeTool"}, events=("PreToolUse", "Manual"))
    assert "not an agent-meta runtime event" in finding.message


def test_canonical_events_come_from_hook_metadata(tmp_path):
    """A new `# event:` in a hook source is valid without editing code."""
    assert _event_findings(tmp_path, {"CustomEvent": "X"}, events=("CustomEvent",)) == []


def test_empty_or_non_string_target_is_a_warning(tmp_path):
    findings = _event_findings(tmp_path, {"PreToolUse": "", "PostToolUse": 3})
    assert [f.severity for f in findings] == [Severity.WARNING, Severity.WARNING]
    assert all("non-empty string" in f.message for f in findings)


def test_missing_or_null_event_map_has_no_findings(tmp_path):
    """An absent map stays silent (AC-1430-4)."""
    assert _event_findings(tmp_path, _ABSENT) == []
    assert _event_findings(tmp_path, None) == []


def test_real_registry_has_no_event_map_findings_without_profile():
    """No profile selected: the block carries no map, so nothing to check."""
    assert check_hook_event_maps(
        {}, load_providers_config(_REPO_ROOT, {}), _REPO_ROOT) == []


def test_event_map_is_read_from_the_selected_profile(tmp_path):
    entry = {
        "has_hooks": True,
        "surface-profiles": {"p": {"hook_event_map": {"Bogus": "X"}}},
    }
    assert _event_findings(tmp_path, _ABSENT, entry=entry) == []
    findings = _event_findings(
        tmp_path, _ABSENT, entry=entry,
        config={"provider-options": {"X": {"surface-profile": "p"}}})
    assert len(findings) == 1


def test_gemini_cli_event_map_validation_green_with_stop_hook_source(tmp_path):
    """PR C: the shipped gemini-cli map names the CLI events, and a hook root
    that declares every mapped agent-meta event validates without findings.

    The real hook sources have no `Stop` event today (the map's `Stop` key
    would warn -- plan R11); this synthetic root supplies one so the map itself
    is proven complete."""
    registry = load_providers_config(_REPO_ROOT, {})
    profile = registry["Gemini"]["surface-profiles"]["gemini-cli"]
    assert profile["hook_event_map"] == {
        "PreToolUse": "BeforeTool",
        "PostToolUse": "AfterTool",
        "Stop": "AfterAgent",
    }
    root = _hook_root(tmp_path, "PreToolUse", "PostToolUse", "Stop")
    assert check_hook_event_maps(_GEMINI_CLI, registry, root) == []


def test_gemini_cli_real_root_reports_only_the_expected_stop_warning():
    """Pin the real-root behaviour: no hook source declares `Stop`, so the
    shipped `Stop: AfterAgent` entry is the ONE expected WARNING.

    If this fails because a `Stop` hook source now exists, remove the
    expected-WARNING note from docs/providers/gemini-cli.md instead of
    loosening this assertion."""
    registry = load_providers_config(_REPO_ROOT, {})
    findings = check_hook_event_maps(_GEMINI_CLI, registry, _REPO_ROOT)
    assert [f.severity for f in findings] == [Severity.WARNING]
    assert [f.check for f in findings] == [CHECK_HOOK_TARGET]
    assert "'Stop'" in findings[0].message


def test_event_map_never_raises_on_malformed_input(tmp_path):
    root = _hook_root(tmp_path, "PreToolUse")
    assert check_hook_event_maps(None, None, root) == []
    assert check_hook_event_maps([], "not-a-mapping", root) == []
    assert check_hook_event_maps({}, {"X": None}, root) == []
    # has_hooks is not exactly true: not a hook provider, nothing to check.
    assert check_hook_event_maps(
        {}, {"X": {"has_hooks": "yes", "hook_event_map": ["x"]}}, root) == []
    # Non-string key + non-string target: two findings, still no raise.
    findings = check_hook_event_maps(
        {}, {"X": {"has_hooks": True, "hook_event_map": {1: ["x"]}}}, root)
    assert len(findings) == 2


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
