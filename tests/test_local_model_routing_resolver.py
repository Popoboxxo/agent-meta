"""Resolver local source, scope flags, local-workers path and security guard.

Covers IC-1 and AC 1-14 of SPEC-local-model-routing for
``scripts/lib/model_resolution.py``:

* ``_SOURCE_TOKENS`` includes ``local``; ``_resolve_tier_to_model("local")``
  uses only the active local collector (never free/preferred).
* ``resolve_model_collectors`` returns local entries and ``ignore["local"]``.
* ``resolve_routing_scope`` adds ``ignore-local`` and
  ``allow-local-for-security`` with per-key provider > global > default.
* Orchestrator pin ``local`` resolves from the local pool and raises the
  existing ``orchestrator-model.*`` errors for ignored/empty local pools.
* ``local-workers: true`` (provider scope, literal boolean) resolves workers
  after model-overrides and before role-defaults, bypassing presets,
  model_range, SE focus and ignore-tiers.
* Explicit local static paths for security-critical roles are blocked with
  ``model-routing.security-local-blocked`` without ``allow-local-for-security``.
* Fallback order and the BC matrix stay unchanged without local configuration.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib import model_resolution
from scripts.lib.errors import SyncError
from scripts.lib.model_resolution import (
    _SOURCE_TOKENS,
    _collector_entries,
    _collector_fallback,
    _resolve_orchestrator_pin,
    _resolve_tier_to_model,
    resolve_model,
    resolve_model_collectors,
    resolve_routing_scope,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PROVIDER = "Synthetic"
_LOCAL = "synthetic/local-a"
_LOCAL_SECOND = "synthetic/local-b"
_TIER_MODEL = "synthetic/tier-balanced"
_FREE_MODEL = "synthetic/free-a"
_PREFERRED_MODEL = "synthetic/pref-a"


class _RecordingLog:
    """Minimal log sink that records warnings and debug messages."""

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.debugs: list[tuple[str, str]] = []

    def warn(self, message: str, p0: bool = False) -> None:
        self.warnings.append(message)

    def debug(self, target: str, message: str) -> None:
        self.debugs.append((target, message))


def _provider_config(
    *,
    model_tiers: dict | None = None,
    free: list | None = None,
    preferred: list | None = None,
    local: list | None = None,
    aliases: dict | None = None,
    model_format: str | None = None,
    capabilities: list | None = None,
) -> dict:
    entry: dict = {}
    if model_tiers is not None:
        entry["model-tiers"] = model_tiers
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
    return {_PROVIDER: entry}


def _project(
    *,
    role: str = "developer",
    token: str | None = None,
    orchestrator: dict | None = None,
    extra: dict | None = None,
) -> dict:
    config: dict = {"tier-preset": "Empty", "tier-presets": {"Empty": {}}}
    if token is not None:
        config["model-overrides"] = {_PROVIDER: {role: token}}
    if orchestrator is not None:
        config["orchestrator"] = orchestrator
    if extra:
        config.update(extra)
    return config


def _resolve(
    role: str,
    project_config: dict,
    provider_config: dict | None = None,
    log: _RecordingLog | None = None,
) -> str:
    return resolve_model(
        role,
        project_config,
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=provider_config if provider_config is not None else {},
        log=log,
    )


# --------------------------------------------------------------------------
# Red-before anchor test (task-1)
# --------------------------------------------------------------------------

def test_task_1_local_source():
    assert _SOURCE_TOKENS == frozenset({"free", "preferred", "local"})

    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL},
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
        local=[_LOCAL, _LOCAL_SECOND],
    )
    assert _resolve_tier_to_model("local", _PROVIDER, provider_config, {}) == _LOCAL

    scope = resolve_routing_scope(
        {"orchestrator": {"ignore-local": True, "allow-local-for-security": True}},
        _PROVIDER,
    )
    assert scope["ignore-local"] is True
    assert scope["allow-local-for-security"] is True

    collectors = resolve_model_collectors(_PROVIDER, provider_config, {})
    assert [entry["model"] for entry in collectors["local"]] == [_LOCAL, _LOCAL_SECOND]
    assert collectors["ignore"]["local"] is False

    log = _RecordingLog()
    # Without a local token the existing tier path is unchanged (BC).
    assert (
        _resolve("developer", _project(token="balanced"), provider_config, log)
        == _TIER_MODEL
    )
    # An explicit local token resolves the active local collector only.
    assert _resolve("developer", _project(token="local"), provider_config, log) == _LOCAL
    # The provider-scope orchestrator pin local resolves through the same pool.
    pin_project = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"model": "local"}}}
    )
    assert _resolve("orchestrator", pin_project, provider_config) == _LOCAL
    assert log.warnings == []


# --------------------------------------------------------------------------
# Local source token resolution
# --------------------------------------------------------------------------

def test_local_token_first_active_local_model():
    provider_config = _provider_config(
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
        local=[_LOCAL, _LOCAL_SECOND],
    )
    assert _resolve_tier_to_model("local", _PROVIDER, provider_config, {}) == _LOCAL
    ignored_project = {
        "orchestrator": {"provider-overrides": {_PROVIDER: {"ignore-local": True}}}
    }
    assert (
        _resolve_tier_to_model("local", _PROVIDER, provider_config, ignored_project)
        == ""
    )


def test_local_token_never_falls_back_to_free_or_preferred():
    empty_local = _provider_config(
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
        local=[],
    )
    assert _resolve_tier_to_model("local", _PROVIDER, empty_local, {}) == ""

    ignored_local = _provider_config(
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
        local=[_LOCAL],
    )
    ignored_project = {"orchestrator": {"ignore-local": True}}
    assert (
        _resolve_tier_to_model("local", _PROVIDER, ignored_local, ignored_project) == ""
    )

    log = _RecordingLog()
    assert _resolve("developer", _project(token="local"), empty_local, log) == ""
    assert len(log.warnings) == 1
    warning = log.warnings[0]
    assert warning.startswith("model-source.unmapped")
    assert "'local'" in warning and _PROVIDER in warning

    ignored_log = _RecordingLog()
    assert (
        _resolve(
            "developer",
            _project(
                token="local",
                orchestrator={"ignore-local": True},
            ),
            ignored_local,
            ignored_log,
        )
        == ""
    )
    assert ignored_log.warnings and ignored_log.warnings[0].startswith(
        "model-source.unmapped"
    )


def test_local_token_accepted_in_model_positions():
    provider_config = _provider_config(local=[_LOCAL])
    assert _resolve("developer", _project(token="local"), provider_config) == _LOCAL
    assert (
        _resolve(
            "developer",
            _project(extra={"tier-overrides": {"developer": "local"}}),
            provider_config,
        )
        == _LOCAL
    )
    assert (
        _resolve(
            "developer",
            _project(extra={"model-override-all": {_PROVIDER: "local"}}),
            provider_config,
        )
        == _LOCAL
    )
    pin_project = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"model": "local"}}}
    )
    assert _resolve("orchestrator", pin_project, provider_config) == _LOCAL


# --------------------------------------------------------------------------
# Collector resolution
# --------------------------------------------------------------------------

def test_collectors_include_local_and_ignore_local():
    provider_config = _provider_config(local=["synthetic/local-plain"], free=[_FREE_MODEL])
    project_config = {
        "orchestrator": {"provider-overrides": {_PROVIDER: {"ignore-local": True}}}
    }
    collectors = resolve_model_collectors(_PROVIDER, provider_config, project_config)
    assert [entry["model"] for entry in collectors["local"]] == ["synthetic/local-plain"]
    assert collectors["ignore"] == {
        "tiers": False,
        "free": False,
        "preferred": False,
        "local": True,
    }

    default_collectors = resolve_model_collectors(_PROVIDER, _provider_config(), {})
    assert default_collectors["local"] == []
    assert default_collectors["ignore"]["local"] is False


def test_local_models_project_list_replaces_registry_wholly():
    provider_config = _provider_config(
        local=[{"model": "registry/local", "best_for": "registry"}]
    )
    project_config = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "local-models": [
                        "project/local",
                        {"model": "project/local-2", "best_for": "fast tasks"},
                    ]
                }
            }
        }
    }
    entries = _collector_entries(
        _PROVIDER, provider_config, project_config, "local-models"
    )
    assert entries == [
        {"model": "project/local", "best_for": ""},
        {"model": "project/local-2", "best_for": "fast tasks"},
    ]
    assert resolve_model_collectors(_PROVIDER, provider_config, project_config)["local"] == entries

    registry_only = resolve_model_collectors(_PROVIDER, provider_config, {})
    assert registry_only["local"] == [
        {"model": "registry/local", "best_for": "registry"}
    ]

    empty_project = {
        "orchestrator": {"provider-overrides": {_PROVIDER: {"local-models": []}}}
    }
    assert (
        resolve_model_collectors(_PROVIDER, provider_config, empty_project)["local"]
        == []
    )


def test_local_models_format_applied_once(monkeypatch):
    provider_config = _provider_config(
        model_format="local/{model}",
        local=["plain", {"model": "local/ready", "best_for": "x"}],
    )
    calls: list[str] = []
    original = model_resolution.apply_model_format

    def counting_apply(model: str, provider_config_arg: dict | None, provider: str) -> str:
        calls.append(model)
        return original(model, provider_config_arg, provider)

    monkeypatch.setattr(model_resolution, "apply_model_format", counting_apply)
    entries = _collector_entries(_PROVIDER, provider_config, {}, "local-models")
    assert calls == ["plain", "local/ready"]
    assert entries == [
        {"model": "local/plain", "best_for": ""},
        {"model": "local/ready", "best_for": "x"},
    ]
    # The resolved model is not double-prefixed by the wrapper application.
    assert _resolve("developer", _project(token="local"), provider_config) == "local/plain"


# --------------------------------------------------------------------------
# Scope flags
# --------------------------------------------------------------------------

def test_routing_scope_local_flags_defaults_and_precedence():
    defaults = resolve_routing_scope({}, _PROVIDER)
    assert defaults["ignore-local"] is False
    assert defaults["allow-local-for-security"] is False
    assert model_resolution._ROUTING_SCOPE_DEFAULTS["ignore-local"] is False
    assert model_resolution._ROUTING_SCOPE_DEFAULTS["allow-local-for-security"] is False

    project_config = {
        "orchestrator": {
            "ignore-local": True,
            "allow-local-for-security": True,
            "provider-overrides": {_PROVIDER: {"ignore-local": False}},
        }
    }
    scope = resolve_routing_scope(project_config, _PROVIDER)
    # Provider scope wins per key, including an explicit false over global true.
    assert scope["ignore-local"] is False
    assert scope["allow-local-for-security"] is True

    inherited = resolve_routing_scope(project_config, "OtherProvider")
    assert inherited["ignore-local"] is True
    assert inherited["allow-local-for-security"] is True


# --------------------------------------------------------------------------
# Orchestrator pin local handling
# --------------------------------------------------------------------------

def test_orchestrator_pin_local_resolves_first_local_model():
    provider_config = _provider_config(local=[_LOCAL, _LOCAL_SECOND], free=[_FREE_MODEL])
    project_config = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"model": "local"}}}
    )
    log = _RecordingLog()
    assert (
        _resolve_orchestrator_pin("orchestrator", project_config, _PROVIDER, provider_config, log)
        == _LOCAL
    )
    assert _resolve("orchestrator", project_config, provider_config) == _LOCAL
    assert _resolve_orchestrator_pin("developer", project_config, _PROVIDER, provider_config) is None
    assert log.warnings == []


def test_orchestrator_pin_local_ignored_raises():
    provider_config = _provider_config(local=[_LOCAL], free=[_FREE_MODEL])
    project_config = _project(
        orchestrator={
            "provider-overrides": {
                _PROVIDER: {"model": "local", "ignore-local": True}
            }
        }
    )
    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve_orchestrator_pin("orchestrator", project_config, _PROVIDER, provider_config)
    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve("orchestrator", project_config, provider_config)


def test_orchestrator_pin_local_empty_pool_raises_without_fallback():
    provider_config = _provider_config(
        free=[_FREE_MODEL], preferred=[_PREFERRED_MODEL], local=[]
    )
    project_config = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"model": "local"}}}
    )
    with pytest.raises(SyncError, match="orchestrator-model.unresolved"):
        _resolve_orchestrator_pin("orchestrator", project_config, _PROVIDER, provider_config)
    with pytest.raises(SyncError, match="orchestrator-model.unresolved"):
        _resolve("orchestrator", project_config, provider_config)


# --------------------------------------------------------------------------
# local-workers path
# --------------------------------------------------------------------------

def test_local_workers_sync_all_workers_except_orchestrator():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL, "fast": "synthetic/fast"},
        local=[_LOCAL, _LOCAL_SECOND],
    )
    project_config = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"local-workers": True}}}
    )
    log = _RecordingLog()
    assert _resolve("developer", project_config, provider_config, log) == _LOCAL
    assert _resolve("tester", project_config, provider_config, log) == _LOCAL
    assert _resolve("explorer", project_config, provider_config, log) == _LOCAL
    assert log.warnings == []
    # The orchestrator stays on the normal pin/tier pipeline.
    assert _resolve("orchestrator", project_config, provider_config, log) == _TIER_MODEL


def test_local_workers_precedence_overrides_win():
    provider_config = _provider_config(
        model_tiers={"fast": "synthetic/fast", "balanced": _TIER_MODEL},
        local=[_LOCAL],
    )
    base_orchestrator = {
        "provider-overrides": {_PROVIDER: {"local-workers": True}}
    }

    model_override = _project(orchestrator=base_orchestrator)
    model_override["model-overrides"] = {_PROVIDER: {"developer": "fast"}}
    assert _resolve("developer", model_override, provider_config) == "synthetic/fast"

    tier_override = _project(orchestrator=base_orchestrator)
    tier_override["tier-overrides"] = {"developer": "fast"}
    assert _resolve("developer", tier_override, provider_config) == "synthetic/fast"

    tier_override_local = _project(orchestrator=base_orchestrator)
    tier_override_local["tier-overrides"] = {"developer": "local"}
    assert _resolve("developer", tier_override_local, provider_config) == _LOCAL


def test_local_workers_bypasses_model_range_and_ignore_tiers():
    provider_config = _provider_config(
        model_tiers={
            "nano": "synthetic/tier-nano",
            "fast": "synthetic/tier-fast",
            "balanced": "synthetic/tier-balanced",
            "powerful": "synthetic/tier-powerful",
        },
        local=[_LOCAL],
        free=[_FREE_MODEL],
    )
    range_and_size = {
        "tier-preset": "Normal",
        "routing-overrides": {"roles": {"developer": {"size_class": "M"}}},
        "model_range": {"M": {"min": "nano", "max": "nano"}},
    }
    # Control: without local-workers the model_range clamp lowers balanced to nano.
    control = _project(extra=range_and_size)
    assert _resolve("developer", control, provider_config) == "synthetic/tier-nano"

    project_config = _project(
        orchestrator={
            "provider-overrides": {
                _PROVIDER: {"local-workers": True, "ignore-tiers": True}
            }
        },
        extra=range_and_size,
    )
    log = _RecordingLog()
    assert _resolve("developer", project_config, provider_config, log) == _LOCAL
    assert log.warnings == []


def test_local_workers_bypasses_se_focus_and_presets():
    provider_config = _provider_config(
        model_tiers={
            "balanced": "synthetic/tier-balanced",
            "powerful": "synthetic/tier-powerful",
        },
        local=[_LOCAL],
    )
    control = _project(extra={"se-focus": True})
    # Under se-focus the se-* role tier is upgraded from balanced to powerful.
    assert _resolve("se-developer", control, provider_config) == "synthetic/tier-powerful"

    project_config = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"local-workers": True}}},
        extra={"se-focus": True},
    )
    assert _resolve("se-developer", project_config, provider_config) == _LOCAL


def test_local_workers_requires_literal_provider_boolean():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL}, local=[_LOCAL]
    )
    for bad in ("true", "false", 1, 0, [True], {"enabled": True}, None):
        project_config = _project(
            orchestrator={"provider-overrides": {_PROVIDER: {"local-workers": bad}}}
        )
        assert _resolve("developer", project_config, provider_config) == _TIER_MODEL, repr(bad)

    # Global local-workers is not a provider-scope value and is ignored.
    project_config = _project(
        orchestrator={"local-workers": True, "provider-overrides": {_PROVIDER: {}}}
    )
    assert _resolve("developer", project_config, provider_config) == _TIER_MODEL


def test_local_workers_empty_pool_warns_unresolved():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL}, free=[_FREE_MODEL]
    )
    project_config = _project(
        orchestrator={"provider-overrides": {_PROVIDER: {"local-workers": True}}}
    )
    log = _RecordingLog()
    assert _resolve("developer", project_config, provider_config, log) == ""
    assert len(log.warnings) == 1
    warning = log.warnings[0]
    assert warning.startswith("local-workers.unresolved")
    assert _PROVIDER in warning
    assert "'developer'" in warning


def test_local_workers_ignored_pool_warns_unresolved():
    provider_config = _provider_config(local=[_LOCAL])
    project_config = _project(
        orchestrator={
            "provider-overrides": {
                _PROVIDER: {"local-workers": True, "ignore-local": True}
            }
        }
    )
    log = _RecordingLog()
    assert _resolve("developer", project_config, provider_config, log) == ""
    assert len(log.warnings) == 1
    assert log.warnings[0].startswith("local-workers.unresolved")


# --------------------------------------------------------------------------
# Security guard for explicit local static paths
# --------------------------------------------------------------------------

def _explicit_local_project(case: str) -> dict:
    if case == "override-all":
        return _project(extra={"model-override-all": {_PROVIDER: "local"}})
    if case == "provider-model-override":
        return _project(
            extra={"model-overrides": {_PROVIDER: {"code-reviewer": "local"}}}
        )
    if case == "flat-model-override":
        return _project(extra={"model-overrides": {"code-reviewer": "local"}})
    if case == "tier-override":
        return _project(extra={"tier-overrides": {"code-reviewer": "local"}})
    if case == "local-workers":
        return _project(
            orchestrator={"provider-overrides": {_PROVIDER: {"local-workers": True}}}
        )
    raise AssertionError(case)


@pytest.mark.parametrize(
    "case",
    [
        "override-all",
        "provider-model-override",
        "flat-model-override",
        "tier-override",
        "local-workers",
    ],
)
def test_security_guard_blocks_explicit_local_paths(case):
    provider_config = _provider_config(
        model_tiers={
            "balanced": _TIER_MODEL,
            "powerful": "synthetic/tier-powerful",
            "fast": "synthetic/tier-fast",
        },
        local=[_LOCAL],
        capabilities=["model-overrides-flat"],
    )
    log = _RecordingLog()
    assert _resolve("code-reviewer", _explicit_local_project(case), provider_config, log) == ""
    assert len(log.warnings) == 1
    warning = log.warnings[0]
    assert warning.startswith("model-routing.security-local-blocked")
    assert "'code-reviewer'" in warning

    allowed_project = _explicit_local_project(case)
    allowed_project.setdefault("orchestrator", {})["allow-local-for-security"] = True
    allowed_log = _RecordingLog()
    assert _resolve("code-reviewer", allowed_project, provider_config, allowed_log) == _LOCAL
    assert allowed_log.warnings == []


def test_security_guard_provider_false_overrides_global_optin():
    provider_config = _provider_config(local=[_LOCAL])
    project_config = _project(
        orchestrator={
            "allow-local-for-security": True,
            "provider-overrides": {_PROVIDER: {"allow-local-for-security": False}},
        },
        extra={"model-overrides": {_PROVIDER: {"code-reviewer": "local"}}},
    )
    log = _RecordingLog()
    assert _resolve("code-reviewer", project_config, provider_config, log) == ""
    assert len(log.warnings) == 1
    assert log.warnings[0].startswith("model-routing.security-local-blocked")

    # A provider-level true opt-in overrides a global false.
    allowed_project = _project(
        orchestrator={
            "allow-local-for-security": False,
            "provider-overrides": {_PROVIDER: {"allow-local-for-security": True}},
        },
        extra={"model-overrides": {_PROVIDER: {"code-reviewer": "local"}}},
    )
    assert _resolve("code-reviewer", allowed_project, provider_config) == _LOCAL


def test_security_guard_role_defaults_local_path(monkeypatch):
    provider_config = _provider_config(local=[_LOCAL])
    original = model_resolution.load_roles_config

    def fake_load_roles_config(root):
        config = original(root)
        config["roles"]["code-reviewer"]["model"] = "local"
        return config

    monkeypatch.setattr(model_resolution, "load_roles_config", fake_load_roles_config)
    log = _RecordingLog()
    assert _resolve("code-reviewer", _project(), provider_config, log) == ""
    assert len(log.warnings) == 1
    assert log.warnings[0].startswith("model-routing.security-local-blocked")

    allowed_project = _project(orchestrator={"allow-local-for-security": True})
    assert _resolve("code-reviewer", allowed_project, provider_config) == _LOCAL


def test_local_token_non_security_role_resolves_without_optin():
    provider_config = _provider_config(local=[_LOCAL])
    log = _RecordingLog()
    assert _resolve("developer", _project(token="local"), provider_config, log) == _LOCAL
    assert log.warnings == []


# --------------------------------------------------------------------------
# Tier-less fallback and BC matrix
# --------------------------------------------------------------------------

def test_collector_fallback_order_unchanged_and_never_local():
    provider_config = _provider_config(
        free=[_FREE_MODEL], preferred=[_PREFERRED_MODEL], local=[_LOCAL]
    )
    log = _RecordingLog()
    assert (
        _resolve(
            "developer",
            _project(orchestrator={"ignore-tiers": True}),
            provider_config,
            log,
        )
        == _FREE_MODEL
    )
    assert log.warnings == []

    assert (
        _resolve(
            "developer",
            _project(orchestrator={"ignore-tiers": True, "ignore-free": True}),
            provider_config,
            log,
        )
        == _PREFERRED_MODEL
    )
    assert (
        _resolve(
            "developer",
            _project(
                orchestrator={
                    "ignore-tiers": True,
                    "ignore-free": True,
                    "ignore-preferred": True,
                }
            ),
            provider_config,
            log,
        )
        == ""
    )
    assert (
        _collector_fallback(
            _PROVIDER,
            provider_config,
            {
                "orchestrator": {
                    "ignore-tiers": True,
                    "ignore-free": True,
                    "ignore-preferred": True,
                }
            },
            "developer",
        )
        == ""
    )


def test_collector_fallback_free_security_guard_unchanged():
    provider_config = _provider_config(free=[_FREE_MODEL], local=[_LOCAL])
    log = _RecordingLog()
    assert (
        _resolve(
            "code-reviewer",
            _project(orchestrator={"ignore-tiers": True}),
            provider_config,
            log,
        )
        == ""
    )
    assert len(log.warnings) == 1
    assert log.warnings[0].startswith("model-routing.security-free-blocked")


def test_free_preferred_source_token_semantics_unchanged():
    free_missing = _provider_config(free=[], preferred=[_PREFERRED_MODEL], local=[_LOCAL])
    assert _resolve_tier_to_model("free", _PROVIDER, free_missing, {}) == _PREFERRED_MODEL
    preferred_missing = _provider_config(free=[_FREE_MODEL], preferred=[], local=[_LOCAL])
    assert (
        _resolve_tier_to_model("preferred", _PROVIDER, preferred_missing, {})
        == _FREE_MODEL
    )
    both_missing = _provider_config(free=[], preferred=[], local=[_LOCAL])
    assert _resolve_tier_to_model("free", _PROVIDER, both_missing, {}) == ""
    assert _resolve_tier_to_model("preferred", _PROVIDER, both_missing, {}) == ""


def test_bc_matrix_without_new_keys_unchanged():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL},
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
    )
    project_config = _project(token="balanced")
    assert _resolve("developer", project_config, provider_config) == _TIER_MODEL

    scope = resolve_routing_scope(project_config, _PROVIDER)
    assert scope["ignore-local"] is False
    assert scope["allow-local-for-security"] is False

    collectors = resolve_model_collectors(_PROVIDER, provider_config, project_config)
    assert collectors["local"] == []
    assert collectors["ignore"]["local"] is False

    # Even with local-models present, existing paths stay untouched unless a
    # local token / local-workers is configured explicitly.
    provider_config_with_local = _provider_config(
        model_tiers={"balanced": _TIER_MODEL},
        free=[_FREE_MODEL],
        preferred=[_PREFERRED_MODEL],
        local=[_LOCAL],
    )
    assert _resolve("developer", project_config, provider_config_with_local) == _TIER_MODEL
    assert (
        _resolve(
            "developer",
            _project(orchestrator={"ignore-tiers": True}),
            provider_config_with_local,
        )
        == _FREE_MODEL
    )
