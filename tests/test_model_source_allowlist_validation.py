"""Load-time validation for the model source allowlist (IC-3, AC 6-13).

Covers the extended ``scripts.lib.config._validate_model_routing``:

* shape errors (non-list, empty list, unknown tokens, duplicate/non-string
  entries), one finding per category and never crashing on malformed values;
* literal-boolean validation for ``apply-to-orchestrator`` at both scopes;
* same-scope ``allowed-sources`` x ``ignore-*`` conflicts and the valid
  cross-scope intersection;
* ``local-workers`` conflicts with an allowlist excluding ``local`` and the
  explicit ``ignore-local`` path;
* ``model-override-all`` conflicts for source tokens, tier tokens and concrete
  pool members, plus unclassified literals;
* ``model-inherit-main-chat`` stays load-valid;
* orchestrator pin handling with ``apply-to-orchestrator`` false/true;
* the existing empty-pool / local-delegation paths driven by the allowlist.
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from scripts.lib.active_set import ActiveSet
from scripts.lib.config import _validate_model_routing

_CONFIG_PATH = Path("project.yaml")


def _active_set(*roles: str) -> ActiveSet:
    role_set = frozenset(roles)
    return ActiveSet(
        roles=role_set,
        routable=role_set,
        known_roles=role_set,
        sources={role: "framework" for role in roles},
        gates={},
        gate_dropped=(),
        missing_template=(),
        producers={},
        raw_roles=None,
    )


_PROVIDERS: dict = {
    "Claude": {
        "model-format": "{model}",
        "model-tiers": {
            "nano": "claude-haiku-5-5",
            "fast": "claude-haiku-5-5",
            "balanced": "claude-sonnet-5-5",
            "powerful": "claude-opus-5-5",
        },
        "free-models": [],
        "preferred-models": [],
        "local-models": [],
        "capabilities": ["model-overrides-flat"],
    },
    "Opencode": {
        "model-format": "{model}",
        "model-tiers": {
            "fast": "opencode-fast",
            "balanced": "opencode-balanced",
            "powerful": "opencode-powerful",
        },
        "free-models": ["opencode-free-1"],
        "preferred-models": ["opencode-preferred-1"],
        "local-models": ["opencode-local-1"],
    },
}


def _config(orchestrator: dict | None = None, **extra) -> dict:
    config: dict = {"ai-providers": ["Opencode"]}
    if orchestrator is not None:
        config["orchestrator"] = orchestrator
    config.update(extra)
    return config


def _run(config: dict, *, active=(), providers: dict | None = None) -> None:
    _validate_model_routing(
        config,
        _CONFIG_PATH,
        copy.deepcopy(_PROVIDERS if providers is None else providers),
        _active_set(*active),
    )


def _expect_error(
    capsys, config: dict, code: str, *, active=(), providers: dict | None = None
) -> str:
    with pytest.raises(SystemExit) as excinfo:
        _run(config, active=active, providers=providers)
    assert excinfo.value.code == 1
    stderr = capsys.readouterr().err
    assert f"ERROR: {_CONFIG_PATH}: {code}: " in stderr, (
        f"expected {code!r} in stderr:\n{stderr}"
    )
    return stderr


def _expect_ok(
    capsys, config: dict, *, active=(), providers: dict | None = None
) -> str:
    _run(config, active=active, providers=providers)
    stderr = capsys.readouterr().err
    assert "ERROR" not in stderr, stderr
    return stderr


def test_allowed_sources_shape_errors(capsys):
    for value in ("local", 1, {"local": True}):
        _expect_error(
            capsys,
            _config({"allowed-sources": value}),
            "allowed-sources.invalid",
        )
    _expect_error(
        capsys, _config({"allowed-sources": []}), "allowed-sources.empty"
    )
    for token in ("paid", "all", "cloud"):
        stderr = _expect_error(
            capsys,
            _config({"allowed-sources": [token]}),
            "allowed-sources.unknown-source",
        )
        for allowed in ("tiers", "free", "preferred", "local"):
            assert allowed in stderr

    _expect_error(
        capsys,
        _config({"allowed-sources": ["local", "local"]}),
        "allowed-sources.invalid",
    )
    _expect_error(
        capsys,
        _config({"allowed-sources": ["local", 7]}),
        "allowed-sources.invalid",
    )

    # Provider scope shapes use the same codes.
    _expect_error(
        capsys,
        _config({"provider-overrides": {"Opencode": {"allowed-sources": "free"}}}),
        "allowed-sources.invalid",
    )
    _expect_error(
        capsys,
        _config({"provider-overrides": {"Opencode": {"allowed-sources": []}}}),
        "allowed-sources.empty",
    )
    _expect_error(
        capsys,
        _config(
            {"provider-overrides": {"Opencode": {"allowed-sources": ["paid"]}}}
        ),
        "allowed-sources.unknown-source",
    )

    # A list with several problems reports one finding per category, no crash.
    stderr = _expect_error(
        capsys,
        _config({"allowed-sources": ["paid", "local", "local", 7]}),
        "allowed-sources.invalid",
    )
    assert stderr.count("allowed-sources.invalid:") == 1
    assert stderr.count("allowed-sources.unknown-source:") == 1


@pytest.mark.parametrize("value", ["true", "false", 0, 1, None, [], {}])
def test_apply_to_orchestrator_flag_type_global_and_provider(capsys, value):
    _expect_error(
        capsys,
        _config({"apply-to-orchestrator": value}),
        "allowed-sources.flag-type",
    )
    _expect_error(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {"apply-to-orchestrator": value}
                }
            }
        ),
        "allowed-sources.flag-type",
    )


def test_ignore_conflict_same_scope_and_cross_scope_intersection(capsys):
    stderr = _expect_error(
        capsys,
        _config({"allowed-sources": ["local"], "ignore-free": True}),
        "allowed-sources.ignore-conflict",
    )
    assert "ignore-free" in stderr

    # The conflict also applies when allowed-sources is explicitly null.
    _expect_error(
        capsys,
        _config({"allowed-sources": None, "ignore-free": True}),
        "allowed-sources.ignore-conflict",
    )

    stderr = _expect_error(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "allowed-sources": ["local"],
                        "ignore-free": True,
                    }
                }
            }
        ),
        "allowed-sources.ignore-conflict",
    )
    assert "ignore-free" in stderr

    # Cross-scope flags intersect instead of conflicting.
    _expect_ok(
        capsys,
        _config(
            {
                "ignore-free": True,
                "provider-overrides": {
                    "Opencode": {"allowed-sources": ["local", "free"]}
                },
            }
        ),
    )


def test_local_workers_conflicts_and_explicit_ignore(capsys):
    stderr = _expect_error(
        capsys,
        _config(
            {
                "allowed-sources": ["free"],
                "provider-overrides": {"Opencode": {"local-workers": True}},
            }
        ),
        "allowed-sources.local-workers-conflict",
    )
    assert "local-workers.ignored-local" not in stderr
    assert "local-workers.unresolved" not in stderr

    stderr = _expect_error(
        capsys,
        _config(
            {
                "allowed-sources": ["free"],
                "provider-overrides": {
                    "Opencode": {
                        "local-workers": True,
                        "ignore-local": True,
                    }
                },
            }
        ),
        "local-workers.ignored-local",
    )
    assert "allowed-sources.local-workers-conflict" not in stderr

    _expect_ok(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "allowed-sources": ["local"],
                        "local-workers": True,
                    }
                }
            }
        ),
    )


def test_override_all_conflicts_and_unclassified_literal(capsys):
    stderr = _expect_error(
        capsys,
        _config(
            {"allowed-sources": ["free"]},
            **{"model-override-all": {"Opencode": "local"}},
        ),
        "allowed-sources.override-all-conflict",
    )
    assert "local" in stderr

    stderr = _expect_error(
        capsys,
        _config(
            {"allowed-sources": ["free"]},
            **{"model-override-all": {"Opencode": "balanced"}},
        ),
        "allowed-sources.override-all-conflict",
    )
    assert "tiers" in stderr

    stderr = _expect_error(
        capsys,
        _config(
            {"allowed-sources": ["local"]},
            **{"model-override-all": {"Opencode": "opencode-free-1"}},
        ),
        "allowed-sources.override-all-conflict",
    )
    assert "free" in stderr

    # An unclassified literal stays load-valid (consistency warning only).
    _expect_ok(
        capsys,
        _config(
            {"allowed-sources": ["free"]},
            **{"model-override-all": {"Opencode": "custom-unlisted-model"}},
        ),
    )


def test_inherit_main_chat_is_not_a_load_error(capsys):
    _expect_ok(
        capsys,
        _config(
            {"allowed-sources": ["free"]},
            **{"model-inherit-main-chat": {"Opencode": True}},
        ),
    )


def test_orchestrator_pin_with_allowlist(capsys):
    # apply-to-orchestrator false: the pin is not bound by the allowlist.
    _expect_ok(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "model": "local",
                        "allowed-sources": ["free"],
                        "apply-to-orchestrator": False,
                    }
                }
            }
        ),
    )
    _expect_error(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "model": "local",
                        "allowed-sources": ["free"],
                        "apply-to-orchestrator": True,
                    }
                }
            }
        ),
        "orchestrator-model.ignored-source",
    )

    # Explicit ignore-tiers keeps its pre-allowlist pin behavior: the tier pin
    # still resolves and is not rejected as an ignored source while the free
    # pool keeps the effective pool non-empty.
    _expect_ok(
        capsys,
        _config(
            {
                "model": "powerful",
                "ignore-tiers": True,
            }
        ),
    )

    # Tier pin rejected only when the orchestrator view excludes tiers.
    _expect_ok(
        capsys,
        _config({"model": "powerful", "allowed-sources": ["free"]}),
    )
    _expect_ok(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "model": "powerful",
                        "allowed-sources": ["free"],
                        "apply-to-orchestrator": False,
                    }
                }
            }
        ),
    )
    _expect_error(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "model": "powerful",
                        "allowed-sources": ["free"],
                        "apply-to-orchestrator": True,
                    }
                }
            }
        ),
        "orchestrator-model.ignored-source",
    )


def test_allowlist_driven_empty_pool_and_local_delegation(capsys):
    # No local path on Claude: [local] leaves the effective pool empty.
    _expect_error(
        capsys,
        _config({"allowed-sources": ["local"]}, **{"ai-providers": ["Claude"]}),
        "model-routing.empty-pool",
    )

    # Local excluded by the allowlist drives the existing local-delegation error.
    stderr = _expect_error(
        capsys,
        _config(
            {
                "allowed-sources": ["free"],
                "provider-overrides": {
                    "Opencode": {
                        "local-delegation": {
                            "mode": "allowlist",
                            "allowed-roles": ["developer"],
                        }
                    }
                },
            }
        ),
        "local-delegation.unresolved",
    )
    assert "allowed-sources." not in stderr
