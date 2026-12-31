"""Driver seam and pool flags for the model source allowlist (IC-5, AC 17, 3).

Covers:

* additive ``_MODEL_ROUTING_DRIVER_KEYS`` entries (``allowed-sources`` and
  ``apply-to-orchestrator``);
* ``_model_routing_driven`` true when either key is set in the global or
  provider scope;
* pool flags (``ORCH_DYNAMIC_*``, ``ORCH_MODEL_POOL_BLOCK``) reflect only the
  allowed active sources, and ``ORCH_DYNAMIC_LOCAL`` turns false when local is
  excluded;
* BC: without the new keys the output is identical to the baseline.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

import pytest  # noqa: E402

from scripts.lib.agent_sync import (  # noqa: E402
    _MODEL_ROUTING_DRIVER_KEYS,
    _model_routing_driven,
)
from scripts.lib.variables import _model_routing_flags  # noqa: E402

_PROVIDER = "Alpha"
_OTHER = "Beta"


def _provider_entry(provider: str = _PROVIDER) -> dict:
    return {
        provider: {
            "model-format": "{model}",
            "model-tiers": {
                "nano": f"{provider.lower()}-nano",
                "fast": f"{provider.lower()}-fast",
                "balanced": f"{provider.lower()}-balanced",
                "powerful": f"{provider.lower()}-powerful",
            },
            "free-models": [
                {"model": f"{provider.lower()}-free-1", "best_for": "Routine"}
            ],
            "preferred-models": [f"{provider.lower()}-preferred-1"],
            "local-models": [f"{provider.lower()}-local-1"],
            "capabilities": ["model-overrides-flat"],
        }
    }


def _providers() -> dict:
    data = _provider_entry(_PROVIDER)
    data.update(_provider_entry(_OTHER))
    return data


def _config(orchestrator: dict | None = None, **extra) -> dict:
    config: dict = {
        "ai-providers": [_PROVIDER, _OTHER],
        "orchestrator": orchestrator if orchestrator is not None else {},
    }
    config.update(extra)
    return config


def _flags(
    config: dict,
    provider: str = _PROVIDER,
    providers: dict | None = None,
) -> dict:
    return _model_routing_flags(
        config, provider, _providers() if providers is None else providers
    )


def test_driver_keys_include_allowlist_keys():
    assert "allowed-sources" in _MODEL_ROUTING_DRIVER_KEYS
    assert "apply-to-orchestrator" in _MODEL_ROUTING_DRIVER_KEYS


@pytest.mark.parametrize(
    "orchestrator",
    [
        {"allowed-sources": ["free"]},
        {"apply-to-orchestrator": True},
        {"provider-overrides": {_PROVIDER: {"allowed-sources": ["free"]}}},
        {"provider-overrides": {_PROVIDER: {"apply-to-orchestrator": True}}},
    ],
)
def test_any_allowlist_key_drives_routing(orchestrator):
    config = _config(orchestrator)
    assert _model_routing_driven(config, _PROVIDER) is True
    if "provider-overrides" not in orchestrator:
        assert _model_routing_driven(config, _OTHER) is True


def test_pool_flags_reflect_allowed_sources_only():
    config = _config(
        {"provider-overrides": {_PROVIDER: {"allowed-sources": ["free"]}}}
    )
    flags = _flags(config, _PROVIDER)
    assert flags["ORCH_DYNAMIC_FREE"] == "true"
    assert flags["ORCH_DYNAMIC_PREFERRED"] == "false"
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert flags["ORCH_DYNAMIC_TIERS"] == "false"
    pool = flags["ORCH_MODEL_POOL_BLOCK"]
    assert "alpha-free-1" in pool
    assert "alpha-preferred-1" not in pool
    assert "alpha-local-1" not in pool


def test_dynamic_local_false_when_local_excluded():
    baseline_orchestrator = {
        "model-routing": "orchestrator-decides",
        "local-delegation": {"mode": "all-workers"},
    }
    baseline = _flags(_config(baseline_orchestrator), _PROVIDER)
    assert baseline["ORCH_DYNAMIC_LOCAL"] == "true"

    restricted = _config(
        {
            **baseline_orchestrator,
            "provider-overrides": {
                _PROVIDER: {"allowed-sources": ["free"]}
            },
        }
    )
    assert _model_routing_driven(restricted, _PROVIDER) is True
    flags = _flags(restricted, _PROVIDER)
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert "alpha-local-1" not in flags["ORCH_MODEL_POOL_BLOCK"]
    assert "alpha-free-1" in flags["ORCH_MODEL_POOL_BLOCK"]


def test_no_new_keys_keeps_baseline_bytes_and_driven_false():
    base_flags = _flags({}, _PROVIDER)
    for config in (
        {},
        _config(),
        _config({"delegation": {"max_depth": 10}}),
    ):
        assert _model_routing_driven(config, _PROVIDER) is False
        assert _flags(config, _PROVIDER) == base_flags

    # Equivalent legacy keys still produce the same output as before.
    legacy_config = _config(
        {"provider-overrides": {_PROVIDER: {"ignore-local": True}}}
    )
    assert _model_routing_driven(legacy_config, _PROVIDER) is True
    legacy_flags = _flags(legacy_config, _PROVIDER)
    assert legacy_flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert "alpha-local-1" not in legacy_flags["ORCH_MODEL_POOL_BLOCK"]
