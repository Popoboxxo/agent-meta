"""Driver seam ``_MODEL_ROUTING_DRIVER_KEYS`` and driven extension (task-7).

Covers IC-5 / AC 27 / AC 61 of SPEC-local-model-routing:

* additive ``_MODEL_ROUTING_DRIVER_KEYS`` entries (``ignore-local``,
  ``allow-local-for-security``, ``local-models``, ``local-workers``,
  ``local-delegation``);
* ``_model_routing_driven(config, provider)`` returns true on any local signal
  in any scope or on a static local worker assignment (orchestrator-only pin
  excluded);
* per-provider merge at the existing seam without project-wide leakage;
* BC: no keys keeps driven false and merges nothing; old routing keys keep the
  same driven result and old flag values;
* D10 explicitly adds no new driver key: ``local-delegation`` (including only
  ``runtime-instructions: false``) already drives the provider-effective
  ``ORCH_LOCAL_RUNTIME_INSTRUCTIONS``;
* D11 spawn limits are global base vars: no driver key, no ``_model_routing_flags``
  key, driven semantics unchanged.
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
from scripts.lib.config import build_variables, load_config  # noqa: E402
from scripts.lib.providers import load_providers_config  # noqa: E402
from scripts.lib.variables import _model_routing_flags  # noqa: E402

_PROVIDER = "Alpha"
_OTHER = "Beta"
_LOCAL_KEYS = (
    "ignore-local",
    "allow-local-for-security",
    "local-models",
    "local-workers",
    "local-delegation",
)
_ALLOWLIST_KEYS = (
    "allowed-sources",
    "apply-to-orchestrator",
)
_LEGACY_KEYS = (
    "model-routing",
    "model",
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "free-models",
    "preferred-models",
)

#: Old boolean gates and value flags (must be absent when nothing is driven).
_LEGACY_BOOLEAN_FLAGS = (
    "ORCH_MODEL_ROUTING_DECIDES",
    "ORCH_MODEL_ROUTING_EFFECTIVE",
    "ORCH_MODEL_ROUTING_DEGRADED",
    "ORCH_MODEL_FIXED_SET",
    "ORCH_DYNAMIC_TIERS",
    "ORCH_DYNAMIC_FREE",
    "ORCH_DYNAMIC_PREFERRED",
)
_LEGACY_VALUE_FLAGS = ("ORCH_MODEL_FIXED", "ORCH_MODEL_POOL_BLOCK")

#: New flags that are NOT set as base variables in ``_build_orch_variables``
#: (the D9/D10/D11 base vars have defaults there; the rest prove "no merge").
_NON_BASE_NEW_FLAGS = (
    "ORCH_DYNAMIC_LOCAL",
    "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE",
    "ORCH_LOCAL_DELEGATION_DEGRADED",
    "ORCH_LOCAL_DELEGATION_MODE",
    "ORCH_LOCAL_DELEGATION_ROLES",
    "ORCH_LOCAL_DELEGATION_MAX_SIZE",
    "ORCH_LOCAL_DELEGATION_BLOCK",
)


def _provider_entry(provider: str = _PROVIDER) -> dict:
    return {
        provider: {
            "model-format": "{model}",
            "model-tiers": {
                "nano": f"{provider.lower()}-nano",
                "fast": f"{provider.lower()}-fast",
                "balanced": f"{provider.lower()}-balanced",
                "powerful": f"{provider.lower()}-powerful",
                "max": f"{provider.lower()}-max",
                "ultra": f"{provider.lower()}-ultra",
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


def _flags(config: dict, provider: str = _PROVIDER, providers: dict | None = None) -> dict:
    return _model_routing_flags(
        config, provider, _providers() if providers is None else providers
    )


def _seam_config(orchestrator_extra: dict | None = None, **extra) -> dict:
    """Loaded golden-config fixture with explicit ``orchestrator`` overrides."""
    config = load_config(
        _REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml"
    )
    merged = dict(config)
    orch = dict(config.get("orchestrator") or {})
    if orchestrator_extra:
        for key, value in orchestrator_extra.items():
            if (
                key == "delegation"
                and isinstance(orch.get("delegation"), dict)
                and isinstance(value, dict)
            ):
                orch["delegation"] = {**orch["delegation"], **value}
            else:
                orch[key] = value
    merged["orchestrator"] = orch
    merged.update(extra)
    return merged


def _seam_vars(
    config: dict, tmp_path: Path, *, provider: str = "Opencode"
) -> dict:
    """Run the production ``_build_provider_vars`` seam for one provider."""
    from scripts.lib.agent_sync import _build_provider_vars

    registry = load_providers_config(_REPO_ROOT)
    variables, _warnings = build_variables(config, _REPO_ROOT, tmp_path)
    return _build_provider_vars(
        registry.get(provider) or {},
        provider,
        variables,
        _REPO_ROOT,
        config=config,
        active_set=frozenset(),
    )


# ---------------------------------------------------------------------------
# Named red-before anchor test
# ---------------------------------------------------------------------------


def test_task_7_driver_seam(tmp_path):
    """Driver seam: additive keys, driven predicate, provider merge, BC, D10/D11."""
    # Additive driver key extension; D10/D11 contribute no new driver key.
    assert set(_MODEL_ROUTING_DRIVER_KEYS) == (
        set(_LEGACY_KEYS) | set(_LOCAL_KEYS) | set(_ALLOWLIST_KEYS)
    )
    assert "runtime-instructions" not in _MODEL_ROUTING_DRIVER_KEYS
    assert "spawn-limits" not in _MODEL_ROUTING_DRIVER_KEYS
    assert "delegation" not in _MODEL_ROUTING_DRIVER_KEYS

    # No keys: not driven and nothing merged through the production seam.
    assert _model_routing_driven({}, _PROVIDER) is False
    empty_merged = _seam_vars(_seam_config(), tmp_path / "empty")
    for name in (
        _LEGACY_BOOLEAN_FLAGS
        + _LEGACY_VALUE_FLAGS
        + _NON_BASE_NEW_FLAGS
    ):
        assert name not in empty_merged, name

    # Old routing keys keep driven true and identical old flag values.
    legacy = _config(
        {
            "model-routing": "orchestrator-decides",
            "free-models": [{"model": "alpha-free-project", "best_for": "Routine"}],
        }
    )
    assert _model_routing_driven(legacy, _PROVIDER) is True
    legacy_flags = _flags(legacy)
    assert legacy_flags["ORCH_MODEL_ROUTING_DECIDES"] == "true"
    assert legacy_flags["ORCH_MODEL_ROUTING_EFFECTIVE"] == "false"
    assert legacy_flags["ORCH_MODEL_ROUTING_DEGRADED"] == "true"
    assert legacy_flags["ORCH_MODEL_FIXED_SET"] == "false"
    assert legacy_flags["ORCH_DYNAMIC_TIERS"] == "true"
    assert legacy_flags["ORCH_DYNAMIC_FREE"] == "true"
    assert legacy_flags["ORCH_DYNAMIC_PREFERRED"] == "true"
    # Additive local flags stay false/empty/default-ON.
    assert legacy_flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert legacy_flags["ORCH_LOCAL_WORKERS"] == "false"
    assert legacy_flags["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert legacy_flags["ORCH_LOCAL_DELEGATION_DEGRADED"] == "false"
    assert legacy_flags["ORCH_LOCAL_DELEGATION_BLOCK"] == ""
    assert legacy_flags["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert legacy_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert legacy_flags["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert legacy_flags["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert legacy_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"

    # Any local signal in any scope drives every provider.
    local_cfg = _config(
        {
            "provider-overrides": {
                _PROVIDER: {
                    "local-models": [{"model": "alpha-local-1", "best_for": "offline"}]
                }
            }
        }
    )
    assert _model_routing_driven(local_cfg, _PROVIDER) is True
    assert _model_routing_driven(local_cfg, _OTHER) is True

    # Non-local provider gets provider-effective false/empty blocks (no leak).
    other_flags = _flags(local_cfg, _OTHER)
    assert other_flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert other_flags["ORCH_LOCAL_WORKERS"] == "false"
    assert other_flags["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert other_flags["ORCH_LOCAL_DELEGATION_BLOCK"] == ""
    assert other_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert other_flags["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert other_flags["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert other_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    assert other_flags["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"

    # Static local worker assignment triggers driven (no orchestrator keys).
    static_cfg = _config(**{"model-overrides": {_PROVIDER: {"developer": "local"}}})
    assert _model_routing_driven(static_cfg, _PROVIDER) is True
    static_flags = _flags(static_cfg)
    assert static_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert static_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "true"

    # Orchestrator-only local pin does not leak into mini-task/local flags nor
    # drive another provider.
    pin_cfg = _config(
        {"provider-overrides": {_PROVIDER: {"model": "local"}}}
    )
    assert _model_routing_driven(pin_cfg, _PROVIDER) is True
    assert _model_routing_driven(pin_cfg, _OTHER) is False
    pin_flags = _flags(pin_cfg, _PROVIDER)
    assert pin_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert pin_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    assert pin_flags["ORCH_DYNAMIC_LOCAL"] == "false"

    # D10: runtime-instructions: false in provider scope drives provider-
    # effective ORCH_LOCAL_RUNTIME_INSTRUCTIONS=false via local-delegation key.
    d10_cfg = _config(
        {
            "provider-overrides": {
                _PROVIDER: {"local-delegation": {"runtime-instructions": False}}
            }
        }
    )
    assert _model_routing_driven(d10_cfg, _PROVIDER) is True
    assert _model_routing_driven(d10_cfg, _OTHER) is True
    assert _flags(d10_cfg, _PROVIDER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert _flags(d10_cfg, _OTHER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"

    # D11: spawn-limits alone adds no _model_routing_flags key and keeps driven
    # semantics unchanged.
    d11_cfg = _config(
        {
            "delegation": {
                "spawn-limits": {
                    "balanced": {"max-parallel": 2, "max-total": 4}
                }
            }
        }
    )
    assert _model_routing_driven(d11_cfg, _PROVIDER) is False
    assert set(_flags(d11_cfg, _PROVIDER)) == set(_flags({}, _PROVIDER))
    assert _flags(d11_cfg, _PROVIDER) == _flags({}, _PROVIDER)
    assert not any("SPAWN" in key for key in _flags(d11_cfg, _PROVIDER))


# ---------------------------------------------------------------------------
# Granular coverage of the Step-1 list
# ---------------------------------------------------------------------------


def test_task_7_no_keys_keeps_driven_false_and_merges_nothing(tmp_path):
    """BC: a config without routing/local keys drives nothing and merges none."""
    for config in ({}, _config(), {"orchestrator": {"delegation": {"max_depth": 10}}}):
        assert _model_routing_driven(config, _PROVIDER) is False
        assert _model_routing_driven(config, _OTHER) is False

    merged = _seam_vars(_seam_config(), tmp_path)
    for name in _LEGACY_BOOLEAN_FLAGS + _LEGACY_VALUE_FLAGS + _NON_BASE_NEW_FLAGS:
        assert name not in merged, name


def test_task_7_old_routing_keys_keep_old_flags(tmp_path):
    """Only old routing keys: still driven, old flag values unchanged."""
    config = _config(
        {
            "model-routing": "orchestrator-decides",
            "model": "balanced",
            "ignore-free": True,
        }
    )
    assert _model_routing_driven(config, _PROVIDER) is True
    flags = _flags(config)
    assert flags["ORCH_MODEL_ROUTING_DECIDES"] == "true"
    assert flags["ORCH_MODEL_FIXED_SET"] == "true"
    assert flags["ORCH_MODEL_FIXED"] == "alpha-balanced"
    assert flags["ORCH_DYNAMIC_FREE"] == "false"
    assert flags["ORCH_DYNAMIC_TIERS"] == "true"
    assert flags["ORCH_DYNAMIC_PREFERRED"] == "true"
    # Additive local flags remain default values.
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert flags["ORCH_LOCAL_WORKERS"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_MODE"] == "off"
    assert flags["ORCH_LOCAL_DELEGATION_ROLES"] == ""
    assert flags["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == ""
    assert flags["ORCH_LOCAL_DELEGATION_BLOCK"] == ""
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert flags["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"

    # Seam merges the driven flags (production path).
    merged = _seam_vars(
        _seam_config({"model-routing": "orchestrator-decides"}), tmp_path
    )
    assert merged["ORCH_MODEL_ROUTING_DECIDES"] == "true"
    assert merged["ORCH_DYNAMIC_LOCAL"] == "false"
    assert merged["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"


@pytest.mark.parametrize(
    ("scope", "local_key", "value"),
    [
        ("orchestrator", "ignore-local", True),
        ("orchestrator", "allow-local-for-security", True),
        ("orchestrator", "local-models", [{"model": "alpha-local-1"}]),
        ("orchestrator", "local-workers", True),
        ("orchestrator", "local-delegation", {"mode": "off"}),
        ("provider", "ignore-local", True),
        ("provider", "allow-local-for-security", True),
        ("provider", "local-models", [{"model": "alpha-local-1"}]),
        ("provider", "local-workers", True),
        ("provider", "local-delegation", {"mode": "off"}),
    ],
)
def test_task_7_any_local_signal_drives_every_provider(scope, local_key, value):
    """Any of the five local keys in any scope drives every provider."""
    if scope == "orchestrator":
        config = _config({local_key: value})
    else:
        config = _config(
            {"provider-overrides": {_PROVIDER: {local_key: value}}}
        )
    assert _model_routing_driven(config, _PROVIDER) is True
    assert _model_routing_driven(config, _OTHER) is True


@pytest.mark.parametrize(
    "local_signal",
    [
        {"local-models": [{"model": "alpha-local-1", "best_for": "offline"}]},
        {"local-delegation": {"mode": "all-workers"}},
        {"local-workers": True},
        {"ignore-local": True},
        {"allow-local-for-security": True},
    ],
)
def test_task_7_non_local_provider_gets_false_and_empty_blocks(local_signal):
    """A provider without local config gets false/empty provider flags."""
    config = _config(
        {"provider-overrides": {_PROVIDER: dict(local_signal)}}
    )
    assert _model_routing_driven(config, _OTHER) is True
    flags = _flags(config, _OTHER)
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert flags["ORCH_LOCAL_WORKERS"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_DEGRADED"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_MODE"] == "off"
    assert flags["ORCH_LOCAL_DELEGATION_ROLES"] == ""
    assert flags["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == ""
    assert flags["ORCH_LOCAL_DELEGATION_BLOCK"] == ""
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert flags["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    # D10 default-ON base survives for a non-local provider.
    assert flags["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"


@pytest.mark.parametrize(
    "extra",
    [
        {"model-override-all": {_PROVIDER: "local"}},
        {"model-overrides": {_PROVIDER: {"developer": "local"}}},
        {"model-overrides": {"developer": "local"}},
        {"tier-overrides": {"developer": "local"}},
    ],
)
def test_task_7_static_local_assignment_triggers_driven(extra, tmp_path):
    """Static local worker assignment drives the merge without orchestrator keys."""
    config = _config(**extra)
    assert _model_routing_driven(config, _PROVIDER) is True
    flags = _flags(config)
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    assert flags["ORCH_LOCAL_MINI_TASK_BLOCK"] != ""


def test_task_7_static_local_assignment_drives_seam(tmp_path):
    """Production seam merges static-assignment local flags."""
    config = _seam_config(
        **{"model-overrides": {"Claude": {"developer": "local"}}}
    )
    assert _model_routing_driven(config, "Claude") is True
    merged = _seam_vars(config, tmp_path, provider="Claude")
    assert merged["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert merged["ORCH_DELEGATION_CAP_ACTIVE"] == "true"


def test_task_7_orchestrator_only_pin_does_not_leak(tmp_path):
    """provider-overrides.<P>.model=local is not a worker path and stays local."""
    config = _config({"provider-overrides": {_PROVIDER: {"model": "local"}}})
    assert _model_routing_driven(config, _PROVIDER) is True
    assert _model_routing_driven(config, _OTHER) is False
    flags = _flags(config, _PROVIDER)
    assert flags["ORCH_MODEL_FIXED_SET"] == "true"
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    # Another provider receives no local flags at all (not driven).
    assert _flags(config, _OTHER)["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"


def test_task_7_d10_runtime_instructions_drives_via_local_delegation_key(tmp_path):
    """D10 adds no driver key: local-delegation already drives the flag."""
    assert "runtime-instructions" not in _MODEL_ROUTING_DRIVER_KEYS

    provider_cfg = _config(
        {
            "provider-overrides": {
                _PROVIDER: {"local-delegation": {"runtime-instructions": False}}
            }
        }
    )
    assert _model_routing_driven(provider_cfg, _PROVIDER) is True
    assert _model_routing_driven(provider_cfg, _OTHER) is True
    assert _flags(provider_cfg, _PROVIDER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert _flags(provider_cfg, _OTHER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"

    global_cfg = _config({"local-delegation": {"runtime-instructions": False}})
    assert _model_routing_driven(global_cfg, _PROVIDER) is True
    assert _flags(global_cfg, _PROVIDER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert _flags(global_cfg, _OTHER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"

    # Production seam: provider-effective overwrite of the base "true".
    seam_cfg = _seam_config(
        {
            "provider-overrides": {
                "Opencode": {"local-delegation": {"runtime-instructions": False}}
            }
        }
    )
    assert _model_routing_driven(seam_cfg, "Opencode") is True
    assert _model_routing_driven(seam_cfg, "Claude") is True
    opencode = _seam_vars(seam_cfg, tmp_path / "opencode", provider="Opencode")
    claude = _seam_vars(seam_cfg, tmp_path / "claude", provider="Claude")
    assert opencode["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert claude["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"


def test_task_7_d11_spawn_limits_adds_no_flags_and_keeps_driven(tmp_path):
    """D11 spawn-limits is global base config: no driver key, no provider flags."""
    assert "spawn-limits" not in _MODEL_ROUTING_DRIVER_KEYS
    assert "delegation" not in _MODEL_ROUTING_DRIVER_KEYS

    spawn_limits = {
        "local": {"max-parallel": 1, "max-total": 1},
        "balanced": {"max-parallel": 2, "max-total": 4},
    }
    config = _config({"delegation": {"spawn-limits": spawn_limits}})
    assert _model_routing_driven(config, _PROVIDER) is False
    assert _model_routing_driven(config, _OTHER) is False
    base_flags = _flags({}, _PROVIDER)
    flags = _flags(config, _PROVIDER)
    assert set(flags) == set(base_flags)
    assert flags == base_flags
    assert not any("SPAWN" in name for name in flags)

    seam_cfg = _seam_config({"delegation": {"spawn-limits": spawn_limits}})
    assert _model_routing_driven(seam_cfg, "Opencode") is False
    merged = _seam_vars(seam_cfg, tmp_path, provider="Opencode")
    for name in _LEGACY_BOOLEAN_FLAGS + _LEGACY_VALUE_FLAGS + _NON_BASE_NEW_FLAGS:
        assert name not in merged, name
    # D11 base variables are still rendered globally (not via provider merge).
    assert "SPAWN_LIMITS" in str(merged.get("ORCH_SPAWN_LIMITS_BLOCK", "")) or (
        merged.get("ORCH_SPAWN_LIMITS_BLOCK", "") != ""
    )
    assert merged.get("ORCH_SPAWN_LIMITS_CONFIGURED") == "true"
