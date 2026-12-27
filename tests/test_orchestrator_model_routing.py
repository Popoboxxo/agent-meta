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
* The ignore switches are applied during resolution (OMR-05): ``ignore-tiers``
  drops preset/provider tier overrides and the se-focus upgrade, the collector
  fallback fills the gap (free before preferred), a pinned orchestrator and
  security-critical roles without opt-in never fall back, and an unmapped tier
  stays ``""`` instead of silently downgrading to the free pool.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib import model_resolution, roles
from scripts.lib.errors import SyncError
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

    monkeypatch.setattr(model_resolution, "apply_model_format", counting_apply)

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
    assert collectors["ignore"] == {
        "tiers": False,
        "free": False,
        "preferred": False,
        "local": False,
    }

    scope = resolve_routing_scope({}, "Opencode")
    assert scope["ignore-tiers"] is False
    assert scope["ignore-free"] is False
    assert scope["ignore-preferred"] is False
    assert scope["ignore-local"] is False

    # A single provider override flips only that flag.
    scoped = resolve_model_collectors(
        "Opencode",
        {},
        {"orchestrator": {"provider-overrides": {"Opencode": {"ignore-preferred": True}}}},
    )
    assert scoped["ignore"] == {
        "tiers": False,
        "free": False,
        "preferred": True,
        "local": False,
    }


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
# Ignore switches applied during resolution (IC-4 steps 3-5, AC-3..AC-6)
# --------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PROVIDER = "Synthetic"
_TIER_MODEL = "synthetic/tier-balanced"
_FREE_MODEL = "synthetic/free-a"
_PREFERRED_MODEL = "synthetic/pref-a"


def _provider_config(
    *,
    model_tiers: dict | None = None,
    free: list | None = None,
    preferred: list | None = None,
    aliases: dict | None = None,
) -> dict:
    entry: dict = {}
    if model_tiers is not None:
        entry["model-tiers"] = model_tiers
    if aliases is not None:
        entry["model-aliases"] = aliases
    if free is not None:
        entry["free-models"] = free
    if preferred is not None:
        entry["preferred-models"] = preferred
    return {_PROVIDER: entry}


def _default_provider_config() -> dict:
    return _provider_config(
        model_tiers={"balanced": _TIER_MODEL},
        free=[_FREE_MODEL],
        preferred=[{"model": _PREFERRED_MODEL, "best_for": "preference"}],
    )


def _project(role: str = "developer", token: str = "balanced", orchestrator: dict | None = None) -> dict:
    config: dict = {
        # The empty project-local preset isolates registry tiers from preset
        # tiers ("Empty" defines none).
        "tier-preset": "Empty",
        "tier-presets": {"Empty": {}},
        "model-overrides": {_PROVIDER: {role: token}},
    }
    if orchestrator is not None:
        config["orchestrator"] = orchestrator
    return config


class _RecordingLog:
    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.debugs: list[tuple[str, str]] = []

    def warn(self, message: str, p0: bool = False) -> None:
        self.warnings.append(message)

    def debug(self, target: str, message: str) -> None:
        self.debugs.append((target, message))


def _resolve(
    role: str = "developer",
    token: str = "balanced",
    orchestrator: dict | None = None,
    provider_config: dict | None = None,
    log: _RecordingLog | None = None,
) -> str:
    return roles.resolve_model(
        role,
        _project(role=role, token=token, orchestrator=orchestrator),
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=(
            provider_config if provider_config is not None else _default_provider_config()
        ),
        log=log,
    )


def _single_unmapped_warning(
    log: _RecordingLog, prefix: str = "model-tier.unmapped"
) -> str:
    """Return the one expected warning and pin its prefix, provider and role.

    An ``any(... in warning)`` check would also pass on an unrelated warning,
    so this asserts exactly one warning was recorded and that it carries the
    provider and role context.
    """
    assert len(log.warnings) == 1, log.warnings
    warning = log.warnings[0]
    assert warning.startswith(prefix), warning
    assert _PROVIDER in warning, warning
    assert "'developer'" in warning, warning
    return warning


@pytest.mark.parametrize(
    "ignore_tiers, ignore_free, ignore_preferred, expected",
    [
        # Routing-effective tiers → the tier wins regardless of collector flags.
        (False, False, False, _TIER_MODEL),
        (False, False, True, _TIER_MODEL),
        (False, True, False, _TIER_MODEL),
        (False, True, True, _TIER_MODEL),
        # ignore-tiers → collector fallback, free before preferred (Q2).
        (True, False, False, _FREE_MODEL),
        (True, False, True, _FREE_MODEL),
        (True, True, False, _PREFERRED_MODEL),
        (True, True, True, ""),
    ],
)
def test_ignore_matrix(ignore_tiers, ignore_free, ignore_preferred, expected):
    orchestrator = {
        "ignore-tiers": ignore_tiers,
        "ignore-free": ignore_free,
        "ignore-preferred": ignore_preferred,
    }
    assert _resolve(orchestrator=orchestrator) == expected


def test_concrete_id_survives_ignore_tiers():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL}, free=[_FREE_MODEL]
    )
    assert (
        _resolve(
            token="synthetic/concrete-id",
            orchestrator={"ignore-tiers": True},
            provider_config=provider_config,
        )
        == "synthetic/concrete-id"
    )


def test_alias_resolved_with_and_without_ignore_tiers():
    provider_config = _provider_config(
        model_tiers={"fast": "synthetic/fast"},
        aliases={"sonnet": "synthetic/sonnet-x"},
        free=[_FREE_MODEL],
    )
    assert _resolve(token="sonnet", provider_config=provider_config) == "synthetic/sonnet-x"
    assert (
        _resolve(
            token="sonnet",
            orchestrator={"ignore-tiers": True},
            provider_config=provider_config,
        )
        == "synthetic/sonnet-x"
    )


def test_unmapped_tier_does_not_downgrade_to_free():
    provider_config = _provider_config(
        model_tiers={"fast": "synthetic/fast"}, free=[_FREE_MODEL]
    )
    log = _RecordingLog()
    assert _resolve(token="balanced", provider_config=provider_config, log=log) == ""
    assert any("model-tier.unmapped" in warning for warning in log.warnings)


# --------------------------------------------------------------------------
# #1501 finding #2: an unmapped tier must never silently yield "" (which
# means "no model: field" → main-chat inheritance, a cost risk). Every path
# that can return "" for a tier-shaped token warns; IC-4 is unchanged (an
# unmapped tier still never downgrades to the free pool).
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model_tiers",
    [
        {"fast": "synthetic/fast"},  # tier absent from the registry table
        {"fast": "synthetic/fast", "balanced": ""},  # explicit empty value
        {"fast": "synthetic/fast", "balanced": None},  # YAML null value
    ],
    ids=["absent", "empty-string", "yaml-null"],
)
def test_override_all_unmapped_tier_warns(model_tiers):
    provider_config = _provider_config(model_tiers=model_tiers)
    log = _RecordingLog()
    config = _project()
    config["model-override-all"] = {_PROVIDER: "balanced"}

    resolved = roles.resolve_model(
        "developer",
        config,
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=provider_config,
        log=log,
    )

    assert resolved == ""
    warning = _single_unmapped_warning(log)
    assert "'balanced'" in warning


@pytest.mark.parametrize(
    "aliases, model_tiers",
    [
        ({"sonnet": ""}, {}),  # empty alias mapping value
        ({}, {}),  # alias unknown and no fallback tier mapping
    ],
    ids=["empty-alias-value", "no-alias-and-no-fallback-tier"],
)
def test_unmapped_alias_warns(aliases, model_tiers):
    provider_config = _provider_config(model_tiers=model_tiers, aliases=aliases)
    log = _RecordingLog()

    assert _resolve(token="sonnet", provider_config=provider_config, log=log) == ""
    warning = _single_unmapped_warning(log)
    assert "'sonnet'" in warning


@pytest.mark.parametrize(
    "model_tiers",
    [
        {"balanced": "fast"},  # mapping value is a tier that does not resolve
        {"balanced": "fast", "fast": "powerful"},  # still tier-shaped after re-resolution
    ],
    ids=["unresolvable-tier-value", "still-tier-after-reresolution"],
)
def test_tier_valued_mapping_that_never_resolves_warns(model_tiers):
    provider_config = _provider_config(model_tiers=model_tiers)
    log = _RecordingLog()

    assert _resolve(provider_config=provider_config, log=log) == ""
    _single_unmapped_warning(log)


def test_empty_tier_override_warns():
    """An explicit empty ``tier-overrides`` value must warn instead of
    silently yielding '' (= main-chat inheritance)."""
    provider_config = _provider_config(model_tiers={"balanced": _TIER_MODEL})
    log = _RecordingLog()
    config = _project()
    config.pop("model-overrides")
    config["tier-overrides"] = {"developer": ""}

    resolved = roles.resolve_model(
        "developer",
        config,
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=provider_config,
        log=log,
    )

    assert resolved == ""
    _single_unmapped_warning(log)


def test_unconfigured_role_does_not_warn():
    """A project-added role without a role-defaults entry and without any
    override is not an unmapped tier: it must stay silent (debug only) instead
    of warning on every sync."""
    provider_config = _provider_config(model_tiers={"balanced": _TIER_MODEL})
    log = _RecordingLog()
    config = {"tier-preset": "Empty", "tier-presets": {"Empty": {}}}

    resolved = roles.resolve_model(
        "project-added-role",
        config,
        _REPO_ROOT,
        provider=_PROVIDER,
        provider_config=provider_config,
        log=log,
    )

    assert resolved == ""
    assert log.warnings == []
    assert any(
        "project-added-role" in message for _, message in log.debugs
    ), log.debugs


@pytest.mark.parametrize(
    "mapping, expected",
    [
        ({}, ""),
        ({"balanced": None}, ""),
        ({"balanced": ""}, ""),
        ({"balanced": False}, ""),
        ({"balanced": "synthetic/tier-balanced"}, "synthetic/tier-balanced"),
    ],
    ids=["missing", "yaml-null", "empty-string", "yaml-false", "model-id"],
)
def test_mapping_value_normalizes_empty_values(mapping, expected):
    assert roles._mapping_value(mapping, "balanced") == expected


def test_yaml_false_mapping_value_is_not_injected_as_model():
    """``model-tiers: {balanced: false}`` means "no model", not the truthy
    string "False" (which would be injected as a model ID)."""
    provider_config = _provider_config(model_tiers={"balanced": False})
    log = _RecordingLog()

    assert _resolve(provider_config=provider_config, log=log) == ""
    warning = _single_unmapped_warning(log)
    assert warning == (
        "model-tier.unmapped: tier 'balanced' has no mapping for "
        f"provider '{_PROVIDER}' (role 'developer')"
    )


def test_source_token_without_active_collector_warns():
    provider_config = _provider_config(model_tiers={})
    log = _RecordingLog()

    assert _resolve(token="free", provider_config=provider_config, log=log) == ""
    warning = _single_unmapped_warning(log, prefix="model-source.unmapped")
    assert "'free'" in warning


def test_empty_tiers_falls_back_to_collector():
    provider_config = _provider_config(
        model_tiers={}, free=[_FREE_MODEL], preferred=[_PREFERRED_MODEL]
    )
    assert _resolve(provider_config=provider_config) == _FREE_MODEL


def test_security_role_never_free_without_opt_in(capsys):
    provider_config = _provider_config(model_tiers={}, free=[_FREE_MODEL])

    assert _resolve(role="code-reviewer", provider_config=provider_config) == ""
    assert "model-routing.security-free-blocked" in capsys.readouterr().err

    assert (
        _resolve(
            role="code-reviewer",
            provider_config=provider_config,
            orchestrator={"allow-free-for-security": True},
        )
        == _FREE_MODEL
    )


@pytest.mark.parametrize(
    "token, ignore_free, ignore_preferred, expected",
    [
        ("free", False, False, _FREE_MODEL),
        ("free", True, False, _PREFERRED_MODEL),
        ("free", True, True, ""),
        ("preferred", False, False, _PREFERRED_MODEL),
        ("preferred", False, True, _FREE_MODEL),
        ("preferred", True, True, ""),
    ],
)
def test_source_token_uses_collector_and_respects_ignore(
    token, ignore_free, ignore_preferred, expected
):
    orchestrator = {"ignore-free": ignore_free, "ignore-preferred": ignore_preferred}
    assert _resolve(token=token, orchestrator=orchestrator) == expected


def test_resolve_model_skips_tier_reresolution_under_ignore_tiers(monkeypatch):
    monkeypatch.setattr(model_resolution, "_resolve_model_raw", lambda *args, **kwargs: "balanced")
    provider_config = _provider_config(model_tiers={"balanced": _TIER_MODEL})

    # Without ignore-tiers the wrapper re-resolves the raw tier token ...
    assert (
        roles.resolve_model(
            "developer", {}, _REPO_ROOT, provider=_PROVIDER, provider_config=provider_config
        )
        == _TIER_MODEL
    )
    # ... under ignore-tiers it is skipped (the raw resolver owes a final value).
    assert (
        roles.resolve_model(
            "developer",
            {"orchestrator": {"ignore-tiers": True}},
            _REPO_ROOT,
            provider=_PROVIDER,
            provider_config=provider_config,
        )
        == "balanced"
    )


def test_pinned_orchestrator_skips_collector_fallback():
    provider_config = _provider_config(model_tiers={}, free=[_FREE_MODEL])

    # No pin: the orchestrator takes the collector fallback like any role.
    assert _resolve(role="orchestrator", provider_config=provider_config) == _FREE_MODEL

    # An effective pin suppresses the fallback (never a pinned silent choice):
    # the concrete pin is returned verbatim, never the free pool.
    assert (
        _resolve(
            role="orchestrator",
            provider_config=provider_config,
            orchestrator={"model": "synthetic/pinned-id"},
        )
        == "synthetic/pinned-id"
    )


# --------------------------------------------------------------------------
# Orchestrator model pin — stage 0 (IC-4, AC-7)
# --------------------------------------------------------------------------

def test_pin_wins_over_inherit_and_override_all(monkeypatch):
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL}, free=[_FREE_MODEL]
    )
    config = {
        "tier-preset": "Empty",
        "tier-presets": {"Empty": {}},
        "orchestrator": {"model": "balanced"},
        "model-override-all": {_PROVIDER: "synthetic/override-all"},
        "model-inherit-main-chat": {_PROVIDER: True},
    }

    def _resolve_config(project_config: dict) -> str:
        return roles.resolve_model(
            "orchestrator",
            project_config,
            _REPO_ROOT,
            provider=_PROVIDER,
            provider_config=provider_config,
        )

    # Control: without the pin override-all wins; inherit alone yields "".
    no_pin = {key: value for key, value in config.items() if key != "orchestrator"}
    assert _resolve_config(no_pin) == "synthetic/override-all"
    inherit_only = {key: value for key, value in no_pin.items() if key != "model-override-all"}
    assert _resolve_config(inherit_only) == ""

    # The pin bypasses both stages and is formatted exactly once.
    calls: list[str] = []
    original = roles.apply_model_format

    def counting_apply(model: str, provider_config: dict | None, provider: str) -> str:
        calls.append(model)
        return original(model, provider_config, provider)

    monkeypatch.setattr(model_resolution, "apply_model_format", counting_apply)
    assert _resolve_config(config) == _TIER_MODEL
    assert calls == [_TIER_MODEL]


def test_tier_pin_resolves_under_ignore_tiers():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL}, free=[_FREE_MODEL]
    )

    # ignore-tiers would hand the role to the collector fallback ...
    assert (
        _resolve(
            role="orchestrator",
            orchestrator={"ignore-tiers": True},
            provider_config=provider_config,
        )
        == _FREE_MODEL
    )
    # ... but the pin resolves through the provider tier table regardless.
    assert (
        _resolve(
            role="orchestrator",
            orchestrator={"model": "balanced", "ignore-tiers": True},
            provider_config=provider_config,
        )
        == _TIER_MODEL
    )


def test_unresolved_pin_raises_sync_error():
    # A free collector exists, yet an unmapped tier pin never falls back to it.
    provider_config = _provider_config(model_tiers={}, free=[_FREE_MODEL])
    with pytest.raises(SyncError, match="orchestrator-model.unresolved"):
        _resolve(
            role="orchestrator",
            orchestrator={"model": "balanced"},
            provider_config=provider_config,
        )


def test_free_pin_with_ignored_source_raises():
    provider_config = _provider_config(free=[_FREE_MODEL], preferred=[_PREFERRED_MODEL])

    with pytest.raises(SyncError, match="orchestrator-model.ignored-source"):
        _resolve(
            role="orchestrator",
            orchestrator={"model": "free", "ignore-free": True},
            provider_config=provider_config,
        )
    # A non-ignored source pin resolves to the collector entry.
    assert (
        _resolve(
            role="orchestrator",
            orchestrator={"model": "free"},
            provider_config=provider_config,
        )
        == _FREE_MODEL
    )


def test_pin_not_applied_to_worker_roles():
    provider_config = _provider_config(
        model_tiers={"balanced": _TIER_MODEL, "fast": "synthetic/fast"}
    )
    orchestrator = {"model": "balanced"}

    # Worker roles keep their own resolution, the pin never leaks into them.
    assert (
        _resolve(
            role="developer",
            token="fast",
            orchestrator=orchestrator,
            provider_config=provider_config,
        )
        == "synthetic/fast"
    )
    assert (
        _resolve(
            role="tester",
            token="synthetic/concrete",
            orchestrator=orchestrator,
            provider_config=provider_config,
        )
        == "synthetic/concrete"
    )


# --------------------------------------------------------------------------
# Invariants
# --------------------------------------------------------------------------

def test_tier_sequence_unchanged():
    assert _TIER_SEQUENCE == ["nano", "fast", "balanced", "powerful", "max", "ultra"]
    assert _KNOWN_TIERS == {"nano", "fast", "balanced", "powerful", "max", "ultra"}
    # free/preferred/local are source tokens, not tiers.
    assert _SOURCE_TOKENS == frozenset({"free", "preferred", "local"})
    assert _SOURCE_TOKENS.isdisjoint(_KNOWN_TIERS)
