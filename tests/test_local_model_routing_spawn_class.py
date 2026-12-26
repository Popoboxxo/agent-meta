"""D11 spawn-class classifier ``classify_spawn_class`` (task-20).

Covers IC-1 (D11), AC 84, AC 87, AC 94 and AC 95 of SPEC-local-model-routing:

* Single-class precedence: explicit local path (rule 1) -> source pool
  membership in conservative order ``free`` -> ``preferred`` -> ``local``
  (rule 2) -> tier token / legacy alias / ``model-tiers`` mapping with
  highest-cost tier wins (rule 3) -> documented default ``balanced`` (rule 4).
* All nine classes are reachable; worker dispatches only (``role=
  "orchestrator"`` / provider orchestrator pin is informational only and never
  resolved through static worker paths).
* ``role`` resolves only static worker paths (``local-workers``,
  ``model-override-all.<P>``, ``model-overrides.<P>.<role>``, flat
  ``model-overrides.<role>``, ``tier-overrides.<role>``,
  ``role-defaults.<role>.model``); a configured dynamic ``local-delegation``
  policy alone never yields ``local`` unless the chosen model/source is local.
* Defensive on malformed/non-mapping inputs (never raises), no provider-name
  branch, no change to the frozen resolver constants.
"""
from __future__ import annotations

import copy
import inspect
from pathlib import Path

from scripts.lib import model_resolution

_PROVIDER = "Synthetic"
_OTHER = "OtherProvider"
_REPO_ROOT = Path(__file__).resolve().parent.parent

_LOCAL = "synthetic/local-a"
_LOCAL_SECOND = "synthetic/local-b"
_FREE = "synthetic/free-a"
_PREFERRED = "synthetic/pref-a"
_OPAQUE = "opaque/literal-model"

_ALL_CLASSES = {
    "local",
    "free",
    "preferred",
    "nano",
    "fast",
    "balanced",
    "powerful",
    "max",
    "ultra",
}


def _pc(
    *,
    tiers: dict | None = None,
    free: list | None = None,
    preferred: list | None = None,
    local: list | None = None,
    aliases: dict | None = None,
    model_format: str | None = None,
    capabilities: list | None = None,
    provider: str = _PROVIDER,
) -> dict:
    entry: dict = {}
    if tiers is not None:
        entry["model-tiers"] = tiers
    if free is not None:
        entry["free-models"] = free
    if preferred is not None:
        entry["preferred-models"] = preferred
    if local is not None:
        entry["local-models"] = local
    if aliases is not None:
        entry["model-aliases"] = aliases
    if model_format is not None:
        entry["model-format"] = model_format
    if capabilities is not None:
        entry["capabilities"] = capabilities
    return {provider: entry}


def _classify(project_config, provider_config=None, *, provider=_PROVIDER, **kwargs):
    return model_resolution.classify_spawn_class(
        provider,
        provider_config if provider_config is not None else {},
        project_config,
        **kwargs,
    )


# --------------------------------------------------------------------------
# Red-before anchor test (task-20)
# --------------------------------------------------------------------------


def test_task_20_spawn_classifier():
    assert model_resolution._SPAWN_SOURCE_CLASSES == ("free", "preferred", "local")
    assert model_resolution._SPAWN_TIER_CLASSES == (
        "nano",
        "fast",
        "balanced",
        "powerful",
        "max",
        "ultra",
    )
    assert model_resolution._SPAWN_TIER_ALIASES == {
        "haiku": "fast",
        "sonnet": "balanced",
        "opus": "powerful",
    }
    assert model_resolution.UNCLASSIFIED_SPAWN_CLASS == "balanced"

    provider_config = _pc(
        tiers={"nano": "synthetic/tier-nano", "balanced": "synthetic/tier-balanced"},
        free=[_FREE],
        preferred=[_PREFERRED],
        local=[_LOCAL],
    )
    project_config: dict = {}

    # All nine classes are reachable through the documented rules.
    assert _classify(project_config, provider_config, source="local") == "local"
    assert _classify(project_config, provider_config, model=_FREE) == "free"
    assert _classify(project_config, provider_config, model=_PREFERRED) == "preferred"
    assert _classify(project_config, provider_config, model=_LOCAL) == "local"
    for tier in ("nano", "fast", "balanced", "powerful", "max", "ultra"):
        assert _classify(project_config, provider_config, tier=tier) == tier

    seen = {
        _classify(project_config, provider_config, source="local"),
        _classify(project_config, provider_config, model=_FREE),
        _classify(project_config, provider_config, model=_PREFERRED),
        *{
            _classify(project_config, provider_config, tier=tier)
            for tier in ("nano", "fast", "balanced", "powerful", "max", "ultra")
        },
    }
    assert seen == _ALL_CLASSES


# --------------------------------------------------------------------------
# Rule 1: explicit local path wins over pool / tier
# --------------------------------------------------------------------------


def test_explicit_local_tokens_win_over_pools_and_tiers():
    provider_config = _pc(
        tiers={"powerful": _FREE, "max": _LOCAL},
        free=[_FREE],
        preferred=[_PREFERRED],
        local=[_LOCAL, _FREE],
    )
    assert _classify({}, provider_config, source="local", model=_FREE) == "local"
    assert _classify({}, provider_config, model="local") == "local"
    assert _classify({}, provider_config, tier="local") == "local"
    # Even a model ID that is in the free pool classifies local via source.
    assert _classify({}, provider_config, model=_FREE, source="local") == "local"


def test_static_local_worker_paths():
    provider_config = _pc(
        tiers={"balanced": "synthetic/tier-balanced"},
        free=[_FREE],
        preferred=[_PREFERRED],
        local=[_LOCAL],
    )

    local_workers = {
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"local-workers": True}},
        }
    }
    assert _classify(local_workers, provider_config, role="developer") == "local"
    # Explicit local path wins even when the caller passes a free-pool model.
    assert (
        _classify(local_workers, provider_config, role="developer", model=_FREE)
        == "local"
    )

    override_all = {"model-override-all": {_PROVIDER: "local"}}
    assert _classify(override_all, provider_config, role="developer") == "local"
    assert _classify(override_all, provider_config) == "local"

    provider_override = {
        "model-overrides": {_PROVIDER: {"developer": "local"}}
    }
    assert _classify(provider_override, provider_config, role="developer") == "local"
    assert _classify(provider_override, provider_config, role="tester") != "local"

    flat_override = {"model-overrides": {"developer": "local"}}
    assert (
        _classify(
            flat_override,
            _pc(
                free=[_FREE],
                local=[_LOCAL],
                capabilities=["model-overrides-flat"],
            ),
            role="developer",
        )
        == "local"
    )

    tier_override = {"tier-overrides": {"developer": "local"}}
    assert _classify(tier_override, provider_config, role="developer") == "local"
    assert _classify(tier_override, provider_config, role="tester") != "local"


def test_role_defaults_local_path(monkeypatch):
    provider_config = _pc(local=[_LOCAL])
    original = model_resolution.load_roles_config

    def fake_load_roles_config(root):
        config = copy.deepcopy(original(root))
        config["roles"]["developer"]["model"] = "local"
        return config

    monkeypatch.setattr(model_resolution, "load_roles_config", fake_load_roles_config)
    assert _classify({}, provider_config, role="developer") == "local"
    # A role without a static local default is not local.
    assert _classify({}, provider_config, role="tester") != "local"


def test_static_worker_precedence_matches_resolver():
    provider_config = _pc(
        tiers={"balanced": "synthetic/tier-balanced"},
        free=[_FREE],
        local=[_LOCAL],
    )
    base = {"orchestrator": {"provider-overrides": {_PROVIDER: {"local-workers": True}}}}

    # Explicit per-role model override and tier override win over local-workers.
    model_override = dict(base)
    model_override["model-overrides"] = {_PROVIDER: {"developer": "balanced"}}
    assert (
        _classify(
            model_override, provider_config, role="developer", tier="balanced"
        )
        == "balanced"
    )

    tier_override = dict(base)
    tier_override["tier-overrides"] = {"developer": "balanced"}
    assert (
        _classify(tier_override, provider_config, role="developer", tier="balanced")
        == "balanced"
    )

    # model-override-all short-circuits local-workers as well.
    override_all = {
        "model-override-all": {_PROVIDER: "balanced"},
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"local-workers": True}}
        },
    }
    assert (
        _classify(override_all, provider_config, role="developer", tier="balanced")
        == "balanced"
    )


# --------------------------------------------------------------------------
# Rule 2: source pool membership, conservative order, source beats tier
# --------------------------------------------------------------------------


def test_source_beats_tier_preferred_powerful_maps_to_preferred():
    provider_config = _pc(
        tiers={"powerful": _PREFERRED, "max": _FREE},
        free=[_FREE],
        preferred=[_PREFERRED],
    )
    assert _classify({}, provider_config, model=_PREFERRED) == "preferred"
    assert _classify({}, provider_config, model=_FREE) == "free"
    assert (
        _classify(
            {}, provider_config, model=_PREFERRED, tier="powerful"
        )
        == "preferred"
    )


def test_conservative_pool_order_free_preferred_local():
    provider_config = _pc(
        tiers={"max": _FREE},
        free=[_FREE],
        preferred=[_FREE, _PREFERRED],
        local=[_FREE, _PREFERRED, _LOCAL],
    )
    # Model in all three pools -> free (conservative order).
    assert _classify({}, provider_config, model=_FREE) == "free"
    # Model in preferred + local -> preferred.
    assert _classify({}, provider_config, model=_PREFERRED) == "preferred"
    # Model only in local -> local.
    assert _classify({}, provider_config, model=_LOCAL) == "local"


def test_ignored_pools_are_not_active():
    provider_config = _pc(free=[_FREE], preferred=[_PREFERRED], local=[_LOCAL])
    project_config = {
        "orchestrator": {"ignore-free": True, "ignore-local": True}
    }
    assert _classify(project_config, provider_config, model=_FREE) == "balanced"
    assert _classify(project_config, provider_config, model=_PREFERRED) == "preferred"
    assert _classify(project_config, provider_config, model=_LOCAL) == "balanced"


def test_source_fallback_for_non_matching_model():
    provider_config = _pc(free=[_FREE], preferred=[_PREFERRED])
    assert _classify({}, provider_config, source="preferred") == "preferred"
    assert _classify({}, provider_config, source="free") == "free"
    assert (
        _classify({}, provider_config, source="preferred", model=_PREFERRED)
        == "preferred"
    )
    # Source wins over an explicit tier.
    assert (
        _classify({}, provider_config, source="free", tier="powerful") == "free"
    )


# --------------------------------------------------------------------------
# Rule 3: tier tokens, legacy aliases, multi-tier highest-cost mapping
# --------------------------------------------------------------------------


def test_tier_tokens_and_legacy_aliases():
    provider_config = _pc(tiers={"balanced": "synthetic/tier-balanced"})
    for tier in ("nano", "fast", "balanced", "powerful", "max", "ultra"):
        assert _classify({}, provider_config, tier=tier) == tier
        assert _classify({}, provider_config, model=tier) == tier

    assert _classify({}, provider_config, tier="haiku") == "fast"
    assert _classify({}, provider_config, tier="sonnet") == "balanced"
    assert _classify({}, provider_config, tier="opus") == "powerful"
    assert _classify({}, provider_config, model="haiku") == "fast"
    assert _classify({}, provider_config, model="sonnet") == "balanced"
    assert _classify({}, provider_config, model="opus") == "powerful"


def test_multi_tier_model_resolves_highest_cost_tier():
    model = "synthetic/multi"
    provider_config = _pc(
        tiers={
            "nano": model,
            "fast": model,
            "balanced": model,
            "powerful": model,
            "max": model,
            "ultra": model,
        }
    )
    assert _classify({}, provider_config, model=model) == "ultra"

    provider_config = _pc(tiers={"fast": model, "powerful": model})
    assert _classify({}, provider_config, model=model) == "powerful"

    provider_config = _pc(tiers={"nano": model, "balanced": model, "max": model})
    assert _classify({}, provider_config, model=model) == "max"

    provider_config = _pc(tiers={"nano": model, "fast": model})
    assert _classify({}, provider_config, model=model) == "fast"

    provider_config = _pc(tiers={"nano": model})
    assert _classify({}, provider_config, model=model) == "nano"


def test_multi_tier_model_with_provider_model_format():
    provider_config = _pc(
        tiers={"balanced": "multi-model", "powerful": "multi-model"},
        model_format="fmt/{model}",
    )
    assert _classify({}, provider_config, model="fmt/multi-model") == "powerful"
    assert _classify({}, provider_config, model="multi-model") == "powerful"


# --------------------------------------------------------------------------
# Rule 4: unclassified fallback
# --------------------------------------------------------------------------


def test_unclassified_literal_defaults_to_balanced():
    provider_config = _pc(
        tiers={"balanced": "synthetic/tier-balanced"},
        free=[_FREE],
        preferred=[_PREFERRED],
        local=[_LOCAL],
    )
    assert _classify({}, provider_config, model=_OPAQUE) == "balanced"
    assert _classify({}, provider_config) == "balanced"
    assert (
        _classify({}, provider_config, model="synthetic/unknown", tier="bogus")
        == "balanced"
    )
    # Never exempt: the unclassified fallback is the documented literal.
    assert model_resolution.UNCLASSIFIED_SPAWN_CLASS == "balanced"


# --------------------------------------------------------------------------
# Dynamic local-delegation policy never yields local on its own
# --------------------------------------------------------------------------


def test_dynamic_policy_alone_never_yields_local():
    policy_project = {
        "orchestrator": {
            "local-delegation": {
                "mode": "all-workers",
                "allowed-roles": ["developer"],
            },
            "provider-overrides": {_PROVIDER: {}},
        }
    }
    provider_config = _pc(free=[_FREE], tiers={"powerful": _FREE})
    assert _classify(policy_project, provider_config, role="developer") == "balanced"
    assert (
        _classify(policy_project, provider_config, role="developer", model=_FREE)
        == "free"
    )
    assert (
        _classify(policy_project, provider_config, role="developer", model=_OPAQUE)
        == "balanced"
    )

    # Chosen model/source is local -> local.
    pc_local = _pc(local=[_LOCAL])
    assert (
        _classify(policy_project, pc_local, role="developer", model=_LOCAL)
        == "local"
    )
    assert (
        _classify(policy_project, pc_local, role="developer", source="local")
        == "local"
    )
    # Allowed dynamic local pick of a model that is also in the free pool.
    pc_both = _pc(free=[_FREE], local=[_FREE])
    assert (
        _classify(policy_project, pc_both, role="developer", model=_FREE) == "local"
    )

    # Role not allowed by the allowlist -> pool/tier rules stay authoritative.
    allowlist_project = {
        "orchestrator": {
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["tester"],
            },
            "provider-overrides": {_PROVIDER: {}},
        }
    }
    assert (
        _classify(allowlist_project, pc_both, role="developer", model=_FREE)
        == "free"
    )


# --------------------------------------------------------------------------
# Role orchestration scope is informational only
# --------------------------------------------------------------------------


def test_orchestrator_role_is_informational_only():
    provider_config = _pc(
        tiers={"balanced": "synthetic/tier-balanced"},
        free=[_FREE],
        local=[_LOCAL],
    )
    local_workers = {
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"local-workers": True}},
        }
    }
    # Static worker paths do not resolve the orchestrator role.
    assert _classify(local_workers, provider_config, role="orchestrator") != "local"

    # Provider orchestrator pin is not a static worker path either.
    pin_project = {
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"model": "local"}},
        }
    }
    assert _classify(pin_project, provider_config, role="orchestrator") != "local"

    # Explicit inputs still produce a deterministic (informational) class.
    assert _classify(pin_project, provider_config, role="orchestrator", source="local") == "local"
    assert _classify(pin_project, provider_config, role="orchestrator", model=_FREE) == "free"

    # Explicit local static path is skipped for orchestrator but workers get local.
    assert _classify(local_workers, provider_config, role="developer") == "local"


# --------------------------------------------------------------------------
# Defensive inputs and provider-agnosticism
# --------------------------------------------------------------------------


def test_malformed_inputs_never_raise():
    malformed_configs = [
        None,
        [],
        "broken",
        1,
        True,
        {"orchestrator": "not-a-mapping"},
        {"orchestrator": {"local-delegation": ["bad"]}},
        {"model-overrides": "bad", "tier-overrides": []},
        {"model-override-all": "bad"},
    ]
    malformed_registries = [
        None,
        [],
        "broken",
        1,
        True,
        {_PROVIDER: "not-a-mapping"},
        {_PROVIDER: {"model-tiers": [], "free-models": "bad"}},
        {_PROVIDER: {"local-models": [None, 1, {"model": ["bad"]}]}},
        {_PROVIDER: {"model-format": 1}},
    ]
    malformed_kwargs = [
        {},
        {"role": None},
        {"role": "developer"},
        {"role": 42},
        {"model": 123},
        {"model": ["x"]},
        {"model": None},
        {"source": 7},
        {"source": "unknown"},
        {"tier": {"a": 1}},
        {"tier": "bogus"},
        {"role": "developer", "model": 3, "source": [], "tier": {}},
        {"role": "orchestrator", "model": _FREE, "source": "local"},
    ]
    for project_config in malformed_configs:
        for provider_config in malformed_registries:
            for kwargs in malformed_kwargs:
                result = _classify(project_config, provider_config, **kwargs)
                assert result in _ALL_CLASSES

    # Weird provider argument does not raise either.
    for provider in (None, 42, [], {}, True):
        result = model_resolution.classify_spawn_class(
            provider, {}, {}, role="developer", model=_FREE
        )
        assert result in _ALL_CLASSES


def test_no_provider_name_branch():
    source = inspect.getsource(model_resolution)
    assert "if provider ==" not in source
    assert "provider !=" not in source

    def registry(name: str) -> dict:
        return {
            name: {
                "free-models": [f"{name}/free"],
                "preferred-models": [f"{name}/pref"],
                "local-models": [f"{name}/local"],
                "model-tiers": {"powerful": f"{name}/tier-powerful"},
            }
        }

    cases = [
        ({"model": "{p}/free"}, "free"),
        ({"model": "{p}/pref"}, "preferred"),
        ({"model": "{p}/local"}, "local"),
        ({"model": "{p}/tier-powerful"}, "powerful"),
        ({"source": "local"}, "local"),
        ({"model": "opaque"}, "balanced"),
    ]
    for provider in ("Alpha", "Beta", _OTHER):
        for kwargs, expected in cases:
            expanded = {
                key: value.format(p=provider) if isinstance(value, str) else value
                for key, value in kwargs.items()
            }
            assert (
                _classify({}, registry(provider), provider=provider, **expanded)
                == expected
            )


def test_frozen_resolver_vocabulary_unchanged():
    assert model_resolution._SOURCE_TOKENS == frozenset(
        {"free", "preferred", "local"}
    )
    assert model_resolution._KNOWN_TIERS == {
        "nano",
        "fast",
        "balanced",
        "powerful",
        "max",
        "ultra",
    }
