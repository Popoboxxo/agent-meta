"""Resolver core for the model source allowlist (IC-1, AC 1-5).

Covers ``scripts/lib/model_resolution.py``:
``resolve_source_allowlist``, ``resolve_effective_routing_scope`` and the
additive ``allowlist`` metadata of ``resolve_model_collectors`` /
``has_routing_effective_tiers``.
"""
from __future__ import annotations

import pytest

from scripts.lib.model_resolution import (
    _ALLOWLIST_SOURCE_IGNORE_KEYS,
    _SOURCE_ALLOWLIST_TOKENS,
    has_routing_effective_tiers,
    resolve_effective_routing_scope,
    resolve_model_collectors,
    resolve_routing_scope,
    resolve_source_allowlist,
)

_PROVIDER = "Synthetic"
_PROVIDER_CONFIG = {
    _PROVIDER: {
        "model-tiers": {"balanced": "synthetic/tier-balanced"},
        "free-models": ["synthetic/free-a"],
        "preferred-models": ["synthetic/pref-a"],
        "local-models": ["synthetic/local-a"],
    }
}


def _project(orchestrator: dict | None = None) -> dict:
    config: dict = {}
    if orchestrator is not None:
        config["orchestrator"] = orchestrator
    return config


# --------------------------------------------------------------------------
# AC 1-2: allowlist compiles to ignore flags + excluded metadata
# --------------------------------------------------------------------------

def test_local_only_allowlist_maps_to_ignore_and_excluded():
    project = _project({"allowed-sources": ["local"]})

    assert resolve_source_allowlist(project, _PROVIDER) == {
        "allowed-sources": ["local"],
        "apply-to-orchestrator": False,
    }
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == {
        "tiers": True,
        "free": True,
        "preferred": True,
        "local": False,
    }
    assert collectors["allowlist"] == {
        "allowed": ["local"],
        "excluded": ["tiers", "free", "preferred"],
    }
    # Existing collector keys keep their shape.
    assert [entry["model"] for entry in collectors["local"]] == ["synthetic/local-a"]


@pytest.mark.parametrize(
    ("allowed", "expected_ignore", "expected_excluded"),
    [
        (
            ["free"],
            {"tiers": True, "free": False, "preferred": True, "local": True},
            ["tiers", "preferred", "local"],
        ),
        (
            ["local", "free"],
            {"tiers": True, "free": False, "preferred": True, "local": False},
            ["tiers", "preferred"],
        ),
        (
            ["tiers"],
            {"tiers": False, "free": True, "preferred": True, "local": True},
            ["free", "preferred", "local"],
        ),
    ],
)
def test_allowlist_modes(allowed, expected_ignore, expected_excluded):
    project = _project({"allowed-sources": allowed})
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == expected_ignore
    assert collectors["allowlist"]["allowed"] == allowed
    assert collectors["allowlist"]["excluded"] == expected_excluded


def test_effective_scope_combines_explicit_flag_and_allowlist():
    project = _project(
        {
            "ignore-free": True,
            "provider-overrides": {
                _PROVIDER: {"allowed-sources": ["local", "free"]}
            },
        }
    )
    # Cross-scope intersection: explicit ignore-free stays effective even
    # though the provider allowlist includes free.
    scope = resolve_effective_routing_scope(project, _PROVIDER)
    assert scope["ignore-free"] is True
    assert scope["ignore-tiers"] is True
    assert scope["ignore-preferred"] is True
    assert scope["ignore-local"] is False
    # resolve_routing_scope itself stays explicit-flags-only.
    explicit = resolve_routing_scope(project, _PROVIDER)
    assert explicit["ignore-free"] is True
    assert explicit["ignore-tiers"] is False


def test_effective_scope_apply_allowlist_false_returns_explicit_scope():
    project = _project({"allowed-sources": ["tiers"]})
    scope = resolve_effective_routing_scope(project, _PROVIDER, apply_allowlist=False)
    assert scope == resolve_routing_scope(project, _PROVIDER)
    assert scope["ignore-free"] is False


# --------------------------------------------------------------------------
# AC 3: absent/null backward compatible
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "project",
    [
        {},
        {"orchestrator": {}},
        {"orchestrator": {"allowed-sources": None}},
        {
            "orchestrator": {
                "allowed-sources": None,
                "provider-overrides": {_PROVIDER: {"allowed-sources": None}},
            }
        },
    ],
)
def test_absent_or_null_is_unrestricted(project):
    assert resolve_source_allowlist(project, _PROVIDER) == {
        "allowed-sources": None,
        "apply-to-orchestrator": False,
    }
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == {
        "tiers": False,
        "free": False,
        "preferred": False,
        "local": False,
    }
    assert collectors["allowlist"] == {"allowed": None, "excluded": []}


def test_ignored_collectors_without_allowlist_unchanged():
    project = _project({"ignore-free": True})
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == {
        "tiers": False,
        "free": True,
        "preferred": False,
        "local": False,
    }
    assert collectors["allowlist"] == {"allowed": None, "excluded": []}


def test_apply_allowlist_false_keeps_explicit_ignore_and_empty_excluded():
    project = _project({"allowed-sources": ["local"], "ignore-free": True})
    collectors = resolve_model_collectors(
        _PROVIDER, _PROVIDER_CONFIG, project, apply_allowlist=False
    )
    assert collectors["ignore"] == {
        "tiers": False,
        "free": True,
        "preferred": False,
        "local": False,
    }
    assert collectors["allowlist"] == {
        "allowed": ["local"],
        "excluded": [],
    }


# --------------------------------------------------------------------------
# AC 4: provider list replaces global list wholly
# --------------------------------------------------------------------------

def test_provider_list_replaces_global_wholly():
    project = _project(
        {
            "allowed-sources": ["local"],
            "provider-overrides": {_PROVIDER: {"allowed-sources": ["free"]}},
        }
    )
    assert resolve_source_allowlist(project, _PROVIDER)["allowed-sources"] == ["free"]
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == {
        "tiers": True,
        "free": False,
        "preferred": True,
        "local": True,
    }


def test_provider_null_replaces_global_list():
    project = _project(
        {
            "allowed-sources": ["local"],
            "provider-overrides": {_PROVIDER: {"allowed-sources": None}},
        }
    )
    assert resolve_source_allowlist(project, _PROVIDER)["allowed-sources"] is None


def test_provider_without_allowlist_inherits_global():
    project = _project(
        {
            "allowed-sources": ["local"],
            "provider-overrides": {"Other": {"allowed-sources": ["free"]}},
        }
    )
    assert resolve_source_allowlist(project, _PROVIDER)["allowed-sources"] == ["local"]


# --------------------------------------------------------------------------
# AC 5: apply-to-orchestrator inheritance and fail-closed normalization
# --------------------------------------------------------------------------

def test_apply_to_orchestrator_precedence_and_inherit():
    global_true = _project({"apply-to-orchestrator": True})
    assert resolve_source_allowlist(global_true, _PROVIDER)["apply-to-orchestrator"] is True

    provider_false_wins = _project(
        {
            "apply-to-orchestrator": True,
            "provider-overrides": {_PROVIDER: {"apply-to-orchestrator": False}},
        }
    )
    assert (
        resolve_source_allowlist(provider_false_wins, _PROVIDER)[
            "apply-to-orchestrator"
        ]
        is False
    )

    provider_true_wins = _project(
        {
            "apply-to-orchestrator": False,
            "provider-overrides": {_PROVIDER: {"apply-to-orchestrator": True}},
        }
    )
    assert (
        resolve_source_allowlist(provider_true_wins, _PROVIDER)[
            "apply-to-orchestrator"
        ]
        is True
    )

    inherited = _project(
        {
            "apply-to-orchestrator": True,
            "provider-overrides": {_PROVIDER: {"allowed-sources": ["free"]}},
        }
    )
    assert resolve_source_allowlist(inherited, _PROVIDER)["apply-to-orchestrator"] is True


@pytest.mark.parametrize("bad_value", ["true", "false", 0, 1, None, [], {}])
def test_apply_to_orchestrator_non_bool_fails_closed(bad_value):
    project = _project(
        {
            "apply-to-orchestrator": True,
            "provider-overrides": {_PROVIDER: {"apply-to-orchestrator": bad_value}},
        }
    )
    assert (
        resolve_source_allowlist(project, _PROVIDER)["apply-to-orchestrator"] is False
    )


# --------------------------------------------------------------------------
# Defensive normalization: malformed inputs never raise
# --------------------------------------------------------------------------

@pytest.mark.parametrize(
    "project",
    [
        None,
        {},
        {"orchestrator": "not-a-mapping"},
        {"orchestrator": {"provider-overrides": "not-a-mapping"}},
        {"orchestrator": {"provider-overrides": {_PROVIDER: "not-a-mapping"}}},
        {"orchestrator": {"allowed-sources": "local"}},
        {"orchestrator": {"allowed-sources": []}},
        {"orchestrator": {"allowed-sources": [1, None, "free", "bogus", "free"]}},
    ],
)
def test_malformed_inputs_never_raise(project):
    result = resolve_source_allowlist(project, _PROVIDER)
    assert set(result) == {"allowed-sources", "apply-to-orchestrator"}
    assert isinstance(result["apply-to-orchestrator"], bool)
    scope = resolve_effective_routing_scope(project, _PROVIDER)
    assert set(scope) >= set(resolve_routing_scope({}, _PROVIDER))
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert set(collectors["ignore"]) == set(_SOURCE_ALLOWLIST_TOKENS)
    assert set(collectors["allowlist"]) == {"allowed", "excluded"}
    has_routing_effective_tiers(_PROVIDER, _PROVIDER_CONFIG, project)


def test_normalization_drops_non_strings_and_unknown_tokens():
    project = _project({"allowed-sources": [1, None, "local", "bogus", "free", "local"]})
    assert resolve_source_allowlist(project, _PROVIDER)["allowed-sources"] == [
        "local",
        "free",
    ]


def test_unknown_only_list_excludes_every_source():
    project = _project({"allowed-sources": ["paid", "all"]})
    assert resolve_source_allowlist(project, _PROVIDER)["allowed-sources"] == []
    collectors = resolve_model_collectors(_PROVIDER, _PROVIDER_CONFIG, project)
    assert collectors["ignore"] == {
        "tiers": True,
        "free": True,
        "preferred": True,
        "local": True,
    }
    assert collectors["allowlist"]["excluded"] == list(_SOURCE_ALLOWLIST_TOKENS)


def test_has_routing_effective_tiers_uses_effective_scope():
    project = _project({"allowed-sources": ["local"]})
    assert has_routing_effective_tiers(_PROVIDER, _PROVIDER_CONFIG, project) is False
    assert (
        has_routing_effective_tiers(
            _PROVIDER, _PROVIDER_CONFIG, project, apply_allowlist=False
        )
        is True
    )


def test_ignore_key_map_covers_canonical_tokens():
    assert set(_ALLOWLIST_SOURCE_IGNORE_KEYS) == set(_SOURCE_ALLOWLIST_TOKENS)
    assert _ALLOWLIST_SOURCE_IGNORE_KEYS["tiers"] == "ignore-tiers"
