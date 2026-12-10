"""Orchestrator model routing — source resolution (SPEC-ORCHESTRATOR-MODEL-ROUTING).

Pins the OMR-04 contracts in ``scripts/lib/roles.py`` (IC-4):

* ``resolve_routing_scope`` resolves each shared routing key per provider with
  the precedence ``provider-overrides.<P>`` > global ``orchestrator`` > default.
* ``resolve_model_collectors`` normalizes every ``modelChoice`` entry to
  ``{"model": str, "best_for": str}``, runs each entry through
  ``apply_model_format`` exactly once, and lets a project list **replace** the
  registry list wholly (never append).
* ``has_routing_effective_tiers`` is false under ``ignore-tiers`` and true only
  when the provider registry or the active preset defines tiers.
* ``_TIER_SEQUENCE``/``_KNOWN_TIERS`` stay untouched; ``free``/``preferred`` are
  source tokens, never tiers.
"""
from __future__ import annotations

from scripts.lib import roles
from scripts.lib.roles import (
    _KNOWN_TIERS,
    _SOURCE_TOKENS,
    _TIER_SEQUENCE,
    has_routing_effective_tiers,
    resolve_model_collectors,
    resolve_routing_scope,
)

# --------------------------------------------------------------------------
# Scope precedence (IC-4)
# --------------------------------------------------------------------------

def test_scope_precedence_provider_override_wins():
    project_config = {
        "orchestrator": {
            "model": "balanced",
            "model-routing": "static",
            "ignore-tiers": False,
            "allow-free-for-security": False,
            "provider-overrides": {
                "Opencode": {
                    "model": "opencode-go/kimi-k3",
                    "model-routing": "orchestrator-decides",
                    "ignore-tiers": True,
                    "allow-free-for-security": True,
                }
            },
        }
    }

    opencode = resolve_routing_scope(project_config, "Opencode")
    assert opencode["model"] == "opencode-go/kimi-k3"
    assert opencode["model-routing"] == "orchestrator-decides"
    assert opencode["ignore-tiers"] is True
    assert opencode["allow-free-for-security"] is True

    # A provider without an override inherits the global value.
    claude = resolve_routing_scope(project_config, "Claude")
    assert claude["model"] == "balanced"
    assert claude["model-routing"] == "static"
    assert claude["ignore-tiers"] is False
    assert claude["allow-free-for-security"] is False


# --------------------------------------------------------------------------
# Collectors: replacement, normalization, single model-format application
# --------------------------------------------------------------------------

def test_registry_list_replaced_not_appended():
    provider_config = {
        "Opencode": {
            "free-models": [
                {"model": "opencode-go/registry-free", "best_for": "registry"},
            ],
            "preferred-models": ["opencode-go/registry-preferred"],
        }
    }
    project_config = {
        "orchestrator": {
            "provider-overrides": {
                "Opencode": {"free-models": ["opencode-go/project-free"]}
            }
        }
    }

    collectors = resolve_model_collectors("Opencode", provider_config, project_config)

    # The project list replaces the registry list wholly.
    assert [entry["model"] for entry in collectors["free"]] == ["opencode-go/project-free"]
    # An untouched collector keeps the registry list.
    assert [entry["model"] for entry in collectors["preferred"]] == [
        "opencode-go/registry-preferred"
    ]

    # An explicit empty project list also replaces (explicit wins wholly).
    empty_project = {
        "orchestrator": {"provider-overrides": {"Opencode": {"free-models": []}}}
    }
    assert resolve_model_collectors("Opencode", provider_config, empty_project)["free"] == []

    # Without any project override the registry list is used as-is.
    registry_only = resolve_model_collectors("Opencode", provider_config, {})
    assert [entry["model"] for entry in registry_only["free"]] == [
        "opencode-go/registry-free"
    ]


def test_collector_format_applied_once(monkeypatch):
    provider_config = {
        "Mammouth": {
            "model-format": "mammouth/{model}",
            "free-models": [
                "plain-model",
                {"model": "mammouth/already-formatted", "best_for": "ready"},
            ],
        }
    }

    calls: list[str] = []
    original = roles.apply_model_format

    def counting_apply(model: str, provider_config: dict | None, provider: str) -> str:
        calls.append(model)
        return original(model, provider_config, provider)

    monkeypatch.setattr(roles, "apply_model_format", counting_apply)

    collectors = resolve_model_collectors("Mammouth", provider_config, {})

    # Exactly one application per collector entry.
    assert calls == ["plain-model", "mammouth/already-formatted"]
    # Normalized to {model, best_for} and never double-prefixed.
    assert collectors["free"] == [
        {"model": "mammouth/plain-model", "best_for": ""},
        {"model": "mammouth/already-formatted", "best_for": "ready"},
    ]


# --------------------------------------------------------------------------
# Ignore flags
# --------------------------------------------------------------------------

def test_ignore_flags_default_false():
    collectors = resolve_model_collectors("Opencode", {}, {})
    assert collectors["ignore"] == {"tiers": False, "free": False, "preferred": False}

    scope = resolve_routing_scope({}, "Opencode")
    assert scope["ignore-tiers"] is False
    assert scope["ignore-free"] is False
    assert scope["ignore-preferred"] is False

    # A single provider override flips only that flag.
    scoped = resolve_model_collectors(
        "Opencode",
        {},
        {"orchestrator": {"provider-overrides": {"Opencode": {"ignore-preferred": True}}}},
    )
    assert scoped["ignore"] == {"tiers": False, "free": False, "preferred": True}


# --------------------------------------------------------------------------
# Effective tiers
# --------------------------------------------------------------------------

def test_routing_effective_tiers_false_when_ignored():
    provider_config = {"Opencode": {"model-tiers": {"fast": "opencode-go/deepseek-v4.1-flash"}}}

    # Registry tiers are effective by default.
    assert has_routing_effective_tiers("Opencode", provider_config, {}) is True
    # ... but never under ignore-tiers (global or provider-scoped).
    assert (
        has_routing_effective_tiers(
            "Opencode", provider_config, {"orchestrator": {"ignore-tiers": True}}
        )
        is False
    )
    assert (
        has_routing_effective_tiers(
            "Opencode",
            provider_config,
            {"orchestrator": {"provider-overrides": {"Opencode": {"ignore-tiers": True}}}},
        )
        is False
    )

    # The active project-local preset's tiers count as effective tiers.
    project_preset = {
        "tier-preset": "Local",
        "tier-presets": {"Local": {"tiers": {"fast": "local-model"}}},
    }
    assert has_routing_effective_tiers("Synthetic", {}, project_preset) is True
    assert (
        has_routing_effective_tiers(
            "Synthetic", {}, {**project_preset, "orchestrator": {"ignore-tiers": True}}
        )
        is False
    )
    # A preset without tiers leaves the source empty (no silent tier).
    assert (
        has_routing_effective_tiers(
            "Synthetic",
            {},
            {"tier-preset": "Empty", "tier-presets": {"Empty": {"mapping": {}}}},
        )
        is False
    )


# --------------------------------------------------------------------------
# Invariants
# --------------------------------------------------------------------------

def test_tier_sequence_unchanged():
    assert _TIER_SEQUENCE == ["nano", "fast", "balanced", "powerful", "max", "ultra"]
    assert _KNOWN_TIERS == {"nano", "fast", "balanced", "powerful", "max", "ultra"}
    # free/preferred are source tokens, not tiers.
    assert _SOURCE_TOKENS == frozenset({"free", "preferred"})
    assert _SOURCE_TOKENS.isdisjoint(_KNOWN_TIERS)
