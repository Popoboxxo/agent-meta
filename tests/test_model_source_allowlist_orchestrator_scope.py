"""Role-aware model source allowlist application (IC-1, AC 12-16, 22).

Covers ``scripts/lib/model_resolution.py`` role plumbing (worker roles apply
the allowlist; the orchestrator role only with ``apply-to-orchestrator``),
the orchestrator pin guard, the collector fallback (no excluded source, no
new fallback), the A2A guard ``resolve_model_override`` via the effective
collector ignore map and the ``_classify_model_source`` helper.
"""
from __future__ import annotations

import pytest

from scripts.lib.delegation_syntax import DelegationSyntaxEngine
from scripts.lib.errors import SyncError
from scripts.lib.model_resolution import (
    _classify_model_source,
    _collector_fallback,
    _resolve_orchestrator_pin,
    has_routing_effective_tiers,
    resolve_local_delegation,
    resolve_model,
)
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PROVIDER = "Synthetic"
_FREE = "synthetic/free-a"
_PREFERRED = "synthetic/pref-a"
_LOCAL = "synthetic/local-a"
_TIER_POWERFUL = "synthetic/tier-powerful"
_TIER_BALANCED = "synthetic/tier-balanced"

_PROVIDER_CONFIG = {
    _PROVIDER: {
        "model-tiers": {
            "balanced": _TIER_BALANCED,
            "powerful": _TIER_POWERFUL,
        },
        "free-models": [_FREE],
        "preferred-models": [_PREFERRED],
        "local-models": [_LOCAL],
    }
}


class _RecordingLog:
    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.debugs: list[tuple[str, str]] = []

    def warn(self, message: str, p0: bool = False) -> None:
        self.warnings.append(message)

    def debug(self, target: str, message: str) -> None:
        self.debugs.append((target, message))


def _resolve(role: str, project: dict, provider_config: dict | None = None, log=None):
    return resolve_model(
        role,
        project,
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=provider_config if provider_config is not None else _PROVIDER_CONFIG,
        log=log,
    )


# --------------------------------------------------------------------------
# AC 12: orchestrator pin with apply-to-orchestrator false/true
# --------------------------------------------------------------------------

def test_source_pin_allowed_when_apply_to_orchestrator_false():
    project = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model": "local",
                    "allowed-sources": ["free"],
                }
            }
        }
    }
    assert _resolve("orchestrator", project) == _LOCAL


def test_source_pin_rejected_when_apply_to_orchestrator_true():
    project = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model": "local",
                    "allowed-sources": ["free"],
                    "apply-to-orchestrator": True,
                }
            }
        }
    }
    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve("orchestrator", project)


def test_source_pin_allowed_by_allowlist_resolves():
    project = {
        "orchestrator": {
            "allowed-sources": ["free"],
            "apply-to-orchestrator": True,
            "provider-overrides": {_PROVIDER: {"model": "free"}},
        }
    }
    assert _resolve("orchestrator", project) == _FREE


def test_tier_pin_rejected_when_apply_and_tiers_excluded():
    project = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model": "powerful",
                    "allowed-sources": ["free"],
                    "apply-to-orchestrator": True,
                }
            }
        }
    }
    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve("orchestrator", project)


def test_legacy_alias_pin_rejected_when_apply_and_tiers_excluded():
    project = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model": "opus",
                    "allowed-sources": ["local"],
                    "apply-to-orchestrator": True,
                }
            }
        }
    }
    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve("orchestrator", project)


def test_tier_pin_allowed_when_apply_to_orchestrator_false():
    project = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model": "powerful",
                    "allowed-sources": ["free"],
                }
            }
        }
    }
    assert _resolve("orchestrator", project) == _TIER_POWERFUL


def test_tier_pin_allowed_with_tiers_allowlist():
    project = {
        "orchestrator": {
            "allowed-sources": ["tiers"],
            "apply-to-orchestrator": True,
            "provider-overrides": {_PROVIDER: {"model": "powerful"}},
        }
    }
    assert _resolve("orchestrator", project) == _TIER_POWERFUL


def test_explicit_ignore_tiers_tier_pin_behavior_unchanged():
    # Existing BC behavior: an explicit ignore-tiers flag alone does not turn a
    # tier pin into an ignored-source error.
    project = {"orchestrator": {"model": "powerful", "ignore-tiers": True}}
    assert _resolve_orchestrator_pin(
        "orchestrator", project, _PROVIDER, _PROVIDER_CONFIG
    ) == _TIER_POWERFUL


# --------------------------------------------------------------------------
# AC 13-14: worker resolution and collector fallback
# --------------------------------------------------------------------------

def test_worker_local_only_with_local_workers_resolves_local_model():
    project = {
        "orchestrator": {
            "allowed-sources": ["local"],
            "provider-overrides": {_PROVIDER: {"local-workers": True}},
        }
    }
    assert _resolve("developer", project) == _LOCAL


def test_worker_excluded_source_token_yields_empty_with_unmapped_warning():
    project = {
        "model-overrides": {_PROVIDER: {"developer": "free"}},
        "orchestrator": {"allowed-sources": ["local"]},
    }
    log = _RecordingLog()
    assert _resolve("developer", project, log=log) == ""
    assert any("model-source.unmapped" in warning for warning in log.warnings)


def test_worker_tier_token_no_free_pick_when_local_only():
    provider_config = {
        _PROVIDER: {
            "free-models": [_FREE],
            "preferred-models": [_PREFERRED],
            "local-models": [_LOCAL],
        }
    }
    project = {
        "tier-preset": "Empty",
        "tier-presets": {"Empty": {}},
        "model-overrides": {_PROVIDER: {"developer": "balanced"}},
        "orchestrator": {"allowed-sources": ["tiers"]},
    }
    log = _RecordingLog()
    assert _resolve("developer", project, provider_config=provider_config, log=log) == ""
    assert any("model-tier.unmapped" in warning for warning in log.warnings)


def test_collector_fallback_never_returns_excluded_source():
    project = {"orchestrator": {"allowed-sources": ["local"]}}
    assert (
        _collector_fallback(
            _PROVIDER, _PROVIDER_CONFIG, project, "developer", _RecordingLog()
        )
        == ""
    )


def test_collector_fallback_returns_allowed_source():
    project = {"orchestrator": {"allowed-sources": ["local", "free"]}}
    assert (
        _collector_fallback(_PROVIDER, _PROVIDER_CONFIG, project, "developer")
        == _FREE
    )


def test_orchestrator_role_plumbing_follows_apply_to_orchestrator():
    # apply-to-orchestrator false: allowlist does not restrict the orchestrator
    # role, tiers stay effective and resolve through the tier table.
    project_off = {
        "orchestrator": {
            "allowed-sources": ["free"],
            "provider-overrides": {_PROVIDER: {}},
        }
    }
    assert _resolve("orchestrator", project_off) == _TIER_BALANCED

    # apply-to-orchestrator true: tiers excluded -> orchestrator collector
    # fallback uses only the allowed free pool.
    project_on = {
        "orchestrator": {
            "allowed-sources": ["free"],
            "apply-to-orchestrator": True,
        }
    }
    assert _resolve("orchestrator", project_on) == _FREE


def test_has_routing_effective_tiers_defaults_to_worker_view():
    project = {"orchestrator": {"allowed-sources": ["local"]}}
    assert has_routing_effective_tiers(_PROVIDER, _PROVIDER_CONFIG, project) is False
    assert (
        has_routing_effective_tiers(
            _PROVIDER, _PROVIDER_CONFIG, project, apply_allowlist=False
        )
        is True
    )


# --------------------------------------------------------------------------
# AC 15: A2A resolve_model_override rejects models in excluded pools
# --------------------------------------------------------------------------

_A2A_PROVIDER = "Test"
_A2A_PROVIDER_CONFIG = {
    _A2A_PROVIDER: {
        "model-format": "test/{model}",
        "model-tiers": {"fast": "cheap", "balanced": "mid", "powerful": "strong"},
    }
}


@pytest.fixture()
def routing_engine(tmp_path):
    config_dir = tmp_path / "agent-meta" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "role-defaults.yaml").write_text(
        "roles:\n"
        "  developer:\n    model: balanced\n"
        "tester:\n    model: fast\n"
        "tier-override-policy:\n"
        "  security-critical-roles:\n"
        "  - security-auditor\n",
        encoding="utf-8",
    )
    return DelegationSyntaxEngine(config_dir=config_dir)


def _a2a_project(global_extra: dict | None = None) -> dict:
    orchestrator: dict = {
        "provider-overrides": {
            _A2A_PROVIDER: {
                "free-models": ["free-a"],
                "preferred-models": ["pref-a"],
                "local-models": ["local-a"],
            }
        }
    }
    if global_extra:
        orchestrator.update(global_extra)
    return {
        "tier-presets": {"Normal": {"tiers": {}}},
        "orchestrator": orchestrator,
    }


def _envelope(model_override: str) -> dict:
    return {
        "protocol_version": "1.0.0",
        "handoff_id": "HOFF-20261231-001",
        "source_agent": "orchestrator",
        "target_agent": "developer",
        "payload": {"t": "Fix the thing", "model_override": model_override},
        "delegation_depth": 1,
    }


def test_a2a_override_rejected_for_excluded_pool(routing_engine):
    project = _a2a_project({"allowed-sources": ["local"]})
    result = routing_engine.resolve_model_override(
        _envelope("test/free-a"),
        _A2A_PROVIDER,
        project_config=project,
        provider_config=_A2A_PROVIDER_CONFIG,
    )
    assert result["applied"] is False
    assert any("model-override.outside-pool" in err for err in result["errors"])


def test_a2a_override_applied_for_allowed_pool(routing_engine):
    project = _a2a_project({"allowed-sources": ["local", "free"]})
    result = routing_engine.resolve_model_override(
        _envelope("test/free-a"),
        _A2A_PROVIDER,
        project_config=project,
        provider_config=_A2A_PROVIDER_CONFIG,
    )
    assert result["applied"] is True
    assert result["effective"] == "test/free-a"


# --------------------------------------------------------------------------
# AC 22: excluded local keeps the existing ignored-local basis
# --------------------------------------------------------------------------

def test_excluded_local_compiles_to_ignore_local_without_policy_change():
    project = {
        "orchestrator": {
            "allowed-sources": ["free"],
            "local-delegation": {"mode": "all-workers"},
        }
    }
    policy = resolve_local_delegation(project, _PROVIDER)
    # D10 policy resolution is unchanged; the allowlist only compiles to
    # ignore-local (basis of the existing ignored-local rejection).
    assert policy["mode"] == "all-workers"
    assert policy["runtime-instructions"] is True
    assert _resolve("developer", project) == _FREE


# --------------------------------------------------------------------------
# _classify_model_source
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("free", "free"),
        ("preferred", "preferred"),
        ("local", "local"),
        ("balanced", "tiers"),
        ("powerful", "tiers"),
        ("sonnet", "tiers"),
        (_FREE, "free"),
        (_PREFERRED, "preferred"),
        (_LOCAL, "local"),
        ("synthetic/unknown-model", None),
        ("", None),
        (None, None),
        (123, None),
    ],
)
def test_classify_model_source_basic(value, expected):
    assert (
        _classify_model_source(_PROVIDER, _PROVIDER_CONFIG, {}, value) == expected
    )


def test_classify_model_source_conservative_pool_order():
    provider_config = {
        _PROVIDER: {
            "free-models": ["shared-model"],
            "preferred-models": ["shared-model"],
            "local-models": ["shared-model", "local-only"],
        }
    }
    assert (
        _classify_model_source(_PROVIDER, provider_config, {}, "shared-model") == "free"
    )
    assert (
        _classify_model_source(_PROVIDER, provider_config, {}, "local-only") == "local"
    )


def test_classify_model_source_tier_mappings():
    # Provider model-tiers mapping.
    assert (
        _classify_model_source(_PROVIDER, _PROVIDER_CONFIG, {}, _TIER_BALANCED)
        == "tiers"
    )
    # provider-tier-overrides mapping.
    project_pto = {"provider-tier-overrides": {_PROVIDER: {"balanced": "custom-tier-model"}}}
    assert (
        _classify_model_source(_PROVIDER, _PROVIDER_CONFIG, project_pto, "custom-tier-model")
        == "tiers"
    )
    # Active preset mapping (project-local preset).
    project_preset = {
        "tier-preset": "Custom",
        "tier-presets": {"Custom": {"tiers": {"balanced": "preset-tier-model"}}},
    }
    assert (
        _classify_model_source(
            _PROVIDER, _PROVIDER_CONFIG, project_preset, "preset-tier-model"
        )
        == "tiers"
    )


def test_classify_model_source_pool_membership_ignores_allowlist():
    project = {"orchestrator": {"allowed-sources": ["local"]}}
    assert _classify_model_source(_PROVIDER, _PROVIDER_CONFIG, project, _FREE) == "free"


def test_classify_model_source_never_raises_on_malformed_inputs():
    assert _classify_model_source(None, None, None, "whatever") is None
    assert _classify_model_source(_PROVIDER, [], "not-a-dict", "shared") is None
