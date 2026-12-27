"""Load-time validation for local model routing (task-5, IC-3).

Covers the extended ``scripts.lib.config._validate_model_routing``:

* scope/type checks for ``ignore-local``, ``allow-local-for-security``,
  ``local-workers`` and ``local-delegation``;
* collector union duplicate detection across ``free ∪ preferred ∪ local`` and
  the existing collector codes for local entries;
* pool and security checks (empty pool mentioning local, pure local security
  pool, narrowed free-only predicate and mixed free+local no-error);
* ``local-workers`` conflicts and orthogonality with ``orchestrator-decides``;
* explicit static local assignment security error;
* effective ``local-delegation`` checks (invalid, unknown-role,
  security-role-blocked, unresolved, on-zero-write-invalid);
* D10 ``runtime-instructions`` literal-boolean validation (one finding per
  offending scope, near-miss key stays ``local-delegation.invalid``, valid
  boolean accepted in every mode incl. ``off``, absent key silent);
* existing orchestrator pin codes for local pins, error collection before
  exit, robustness and BC preservation.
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


# ---------------------------------------------------------------------------
# Named red-before anchor tests
# ---------------------------------------------------------------------------


def test_task_5_routing_validation(capsys):
    # --- Scope/type checks: ignore-local / allow-local-for-security.
    _expect_error(
        capsys, _config({"ignore-local": "yes"}), "model-routing.ignore-type"
    )
    _expect_error(
        capsys,
        _config({"allow-local-for-security": 1}),
        "model-routing.flag-type",
    )

    # --- local-workers scope/type checks.
    for value in (True, False, "true", None):
        stderr = _expect_error(
            capsys,
            _config({"local-workers": value}),
            "local-workers.scope-invalid",
        )
        assert "local-workers" in stderr
    for value in ("true", 1, None, ["true"]):
        stderr = _expect_error(
            capsys,
            _config({"provider-overrides": {"Opencode": {"local-workers": value}}}),
            "model-routing.local-workers-type",
        )
        assert "local-workers" in stderr

    # --- local-workers conflicts (effective literal true).
    lw = {"provider-overrides": {"Opencode": {"local-workers": True}}}
    stderr = _expect_error(
        capsys,
        _config(lw, **{"model-override-all": {"Opencode": "balanced"}}),
        "local-workers.override-all-conflict",
    )
    assert "Opencode" in stderr
    _expect_error(
        capsys,
        _config(lw, **{"model-inherit-main-chat": {"Opencode": True}}),
        "local-workers.inherit-conflict",
    )
    stderr = _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"local-workers": True, "ignore-local": True}
            }
        }),
        "local-workers.ignored-local",
    )
    assert "local-workers.unresolved" not in stderr
    # ignored-local also suppresses unresolved even when the local list is empty.
    stderr = _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {
                    "local-workers": True,
                    "ignore-local": True,
                    "local-models": [],
                }
            }
        }),
        "local-workers.ignored-local",
    )
    assert "local-workers.unresolved" not in stderr

    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"local-workers": True, "local-models": []}
            }
        }),
        "local-workers.unresolved",
    )

    stderr = _expect_error(
        capsys,
        _config(lw),
        "local-workers.security-blocked",
        active=("code-reviewer",),
    )
    assert "code-reviewer" in stderr
    # local-workers is covered by its own code, not security-local-override.
    assert "model-routing.security-local-override" not in stderr
    _expect_ok(
        capsys,
        _config(
            {
                "provider-overrides": {
                    "Opencode": {
                        "local-workers": True,
                        "allow-local-for-security": True,
                    }
                }
            }
        ),
        active=("code-reviewer",),
    )
    # Orthogonality: local-workers + orchestrator-decides is not an error.
    _expect_ok(
        capsys,
        _config(
            {
                "model-routing": "orchestrator-decides",
                "provider-overrides": {"Opencode": {"local-workers": True}},
            }
        ),
    )

    # --- Collector union across free ∪ preferred ∪ local.
    for override in (
        {"local-models": ["dup", "dup"]},
        {
            "free-models": ["shared"],
            "preferred-models": [],
            "local-models": ["shared"],
        },
        {
            "free-models": [],
            "preferred-models": ["shared-2"],
            "local-models": ["shared-2"],
        },
    ):
        _expect_error(
            capsys,
            _config({"provider-overrides": {"Opencode": override}}),
            "model-collector.duplicate",
        )

    # Collector entry codes apply identically to local entries.
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"local-models": [{"model": ""}]}
            }
        }),
        "model-collector.empty-model",
    )
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {
                    "local-models": [{"model": "ok-local", "best_for": "x" * 121}]
                }
            }
        }),
        "model-collector.best-for-invalid",
    )
    patterned = copy.deepcopy(_PROVIDERS)
    patterned["Opencode"]["agent-transform"] = {"model-pattern": r"^[^/]+/[^/]+$"}
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {
                    "free-models": [],
                    "preferred-models": [],
                    "local-models": ["no-slash"],
                }
            }
        }),
        "model-collector.invalid-model",
        providers=patterned,
    )

    # --- Empty pool mentions local.
    stderr = _expect_error(
        capsys,
        _config({
            "ignore-tiers": True,
            "ignore-free": True,
            "ignore-preferred": True,
            "provider-overrides": {"Opencode": {"local-models": []}},
        }),
        "model-routing.empty-pool",
    )
    assert "local" in stderr

    # --- Pure local security pool.
    pure_local = {
        "ignore-tiers": True,
        "ignore-free": True,
        "ignore-preferred": True,
    }
    stderr = _expect_error(
        capsys,
        _config(pure_local),
        "model-routing.security-local-only",
        active=("code-reviewer",),
    )
    assert "code-reviewer" in stderr
    _expect_ok(
        capsys,
        _config({**pure_local, "allow-local-for-security": True}),
        active=("code-reviewer",),
    )
    _expect_ok(capsys, _config(pure_local))

    # --- Mixed free+local: neither free-only nor local-only hard error.
    mixed = _config({"ignore-tiers": True, "ignore-preferred": True})
    _expect_ok(capsys, mixed, active=("code-reviewer",))

    # --- Existing orchestrator pin codes for local pins.
    _expect_error(
        capsys,
        _config({"model": "local"}),
        "orchestrator-model.global-nonportable",
    )
    _expect_ok(
        capsys,
        _config({"provider-overrides": {"Opencode": {"model": "local"}}}),
    )
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"model": "local", "ignore-local": True}
            }
        }),
        "orchestrator-model.ignored-source",
    )
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"model": "local", "local-models": []}
            }
        }),
        "orchestrator-model.unresolved",
    )

    # --- Explicit static local assignment security check.
    cfg = _config({"model-routing": "static"})
    cfg["model-override-all"] = {"Opencode": "local"}
    stderr = _expect_error(
        capsys,
        cfg,
        "model-routing.security-local-override",
        active=("code-reviewer",),
    )
    assert "Opencode" in stderr and "code-reviewer" in stderr
    assert "model-override-all.Opencode" in stderr

    cfg = _config({"model-routing": "static"})
    cfg["model-overrides"] = {"Opencode": {"code-reviewer": "local"}}
    stderr = _expect_error(
        capsys,
        cfg,
        "model-routing.security-local-override",
        active=("code-reviewer",),
    )
    assert "model-overrides.Opencode.code-reviewer" in stderr

    flat_cfg = _config(
        {
            "model-routing": "static",
            "provider-overrides": {"Claude": {"local-models": ["claude-local-1"]}},
        }
    )
    flat_cfg["ai-providers"] = ["Claude"]
    flat_cfg["model-overrides"] = {"code-reviewer": "local"}
    stderr = _expect_error(
        capsys,
        flat_cfg,
        "model-routing.security-local-override",
        active=("code-reviewer",),
    )
    assert "model-overrides.code-reviewer" in stderr

    cfg = _config({"model-routing": "static"})
    cfg["tier-overrides"] = {"code-reviewer": "local"}
    stderr = _expect_error(
        capsys,
        cfg,
        "model-routing.security-local-override",
        active=("code-reviewer",),
    )
    assert "tier-overrides.code-reviewer" in stderr

    opt_in = _config(
        {"model-routing": "static", "allow-local-for-security": True}
    )
    opt_in["model-overrides"] = {"Opencode": {"code-reviewer": "local"}}
    _expect_ok(capsys, opt_in, active=("code-reviewer",))

    non_security = _config({"model-routing": "static"})
    non_security["model-overrides"] = {"Opencode": {"developer": "local"}}
    _expect_ok(capsys, non_security, active=("developer",))

    # --- Effective local-delegation checks.
    _expect_error(
        capsys,
        _config({"local-delegation": "allowlist"}),
        "local-delegation.invalid",
    )
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {"local-delegation": ["mode"]}
            }
        }),
        "local-delegation.invalid",
    )
    _expect_error(
        capsys,
        _config({"local-delegation": {"mode": "off", "bogus": 1}}),
        "local-delegation.invalid",
    )
    for bad_mode in ("dynamic", ["off"], 1, None):
        _expect_error(
            capsys,
            _config({"local-delegation": {"mode": bad_mode}}),
            "local-delegation.invalid",
        )
    _expect_error(
        capsys,
        _config({
            "local-delegation": {"mode": "allowlist", "allowed-roles": ["developer", "developer"]}
        }),
        "local-delegation.invalid",
    )
    for bad_roles in ("developer", None, 1, [123], [None], [["developer"]]):
        _expect_error(
            capsys,
            _config({"local-delegation": {"allowed-roles": bad_roles}}),
            "local-delegation.unknown-role",
        )
    _expect_error(
        capsys,
        _config({"local-delegation": {"allowed-roles": ["ghost-role-xyz"]}}),
        "local-delegation.unknown-role",
    )
    for bad_size in ("XL", 1, True, [], {"size": "S"}):
        _expect_error(
            capsys,
            _config({
                "local-delegation": {
                    "mode": "allowlist",
                    "max-task-size": bad_size,
                }
            }),
            "local-delegation.invalid",
        )

    for bad_ozw in ("retry", "BLOCK", None, True, False, 1, [], {}, ["block"]):
        stderr = _expect_error(
            capsys,
            _config({"local-delegation": {"on-zero-write": bad_ozw}}),
            "local-delegation.on-zero-write-invalid",
        )
        assert "local-delegation.invalid" not in stderr
    for valid_ozw in ("block", "escalate"):
        for mode in ("off", "allowlist", "all-workers"):
            block = {"mode": mode, "on-zero-write": valid_ozw}
            if mode == "allowlist":
                block["allowed-roles"] = ["developer"]
            _expect_ok(capsys, _config({"local-delegation": block}))

    _expect_error(
        capsys,
        _config({
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer"],
            },
            "provider-overrides": {"Opencode": {"local-models": []}},
        }),
        "local-delegation.unresolved",
    )
    _expect_error(
        capsys,
        _config({
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {"Opencode": {"ignore-local": True}},
        }),
        "local-delegation.unresolved",
    )
    stderr = _expect_error(
        capsys,
        _config(
            {
                "local-delegation": {
                    "mode": "allowlist",
                    "allowed-roles": ["code-reviewer"],
                }
            }
        ),
        "local-delegation.security-role-blocked",
        active=("code-reviewer",),
    )
    assert "code-reviewer" in stderr
    _expect_ok(
        capsys,
        _config({
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["code-reviewer"],
            },
            "allow-local-for-security": True,
        }),
        active=("code-reviewer",),
    )
    # Provider allowed-roles override wins per key over global.
    _expect_ok(
        capsys,
        _config({
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["code-reviewer"],
            },
            "provider-overrides": {
                "Opencode": {
                    "local-delegation": {"allowed-roles": ["developer"]}
                }
            },
        }),
        active=("code-reviewer",),
    )
    # Empty allowlist / all-workers with security role / inert static mode are
    # consistency concerns only, not hard load errors.
    _expect_ok(
        capsys,
        _config({"local-delegation": {"mode": "allowlist", "allowed-roles": []}}),
    )
    _expect_ok(
        capsys,
        _config({"local-delegation": {"mode": "all-workers"}}),
        active=("code-reviewer",),
    )
    _expect_ok(
        capsys,
        _config({
            "model-routing": "static",
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer"],
            },
        }),
    )


def test_task_5_runtime_instructions_validation(capsys):
    # Non-boolean runtime-instructions -> local-delegation.runtime-instructions-invalid.
    for bad in ("true", "false", 0, 1, None, [], {}, ["true"], 1.0):
        stderr = _expect_error(
            capsys,
            _config({"local-delegation": {"runtime-instructions": bad}}),
            "local-delegation.runtime-instructions-invalid",
        )
        assert "local-delegation.invalid" not in stderr

    # Provider scope only.
    stderr = _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {
                    "local-delegation": {"runtime-instructions": "false"}
                }
            }
        }),
        "local-delegation.runtime-instructions-invalid",
    )
    assert "orchestrator.provider-overrides.Opencode.local-delegation" in stderr

    # One line per offending scope (global + provider).
    stderr = _expect_error(
        capsys,
        _config({
            "local-delegation": {"runtime-instructions": "false"},
            "provider-overrides": {
                "Opencode": {
                    "local-delegation": {"runtime-instructions": 0}
                }
            },
        }),
        "local-delegation.runtime-instructions-invalid",
    )
    assert stderr.count("local-delegation.runtime-instructions-invalid") == 2
    assert "orchestrator.local-delegation" in stderr
    assert "orchestrator.provider-overrides.Opencode.local-delegation" in stderr

    # Near-miss key stays local-delegation.invalid (never the D10 code).
    for block_cfg in (
        _config({"local-delegation": {"runtime-instruction": False}}),
        _config({
            "provider-overrides": {
                "Opencode": {"local-delegation": {"runtime-instruction": True}}
            }
        }),
    ):
        stderr = _expect_error(
            capsys, block_cfg, "local-delegation.invalid"
        )
        assert "runtime-instructions-invalid" not in stderr

    # Valid literal booleans are accepted in every mode incl. off, in both
    # scopes; absent key is silent too.
    for mode in ("off", "allowlist", "all-workers"):
        for value in (True, False):
            block = {"mode": mode, "runtime-instructions": value}
            if mode == "allowlist":
                block["allowed-roles"] = ["developer"]
            _expect_ok(capsys, _config({"local-delegation": block}))
            _expect_ok(
                capsys,
                _config({
                    "local-delegation": {"mode": "off"},
                    "provider-overrides": {
                        "Opencode": {"local-delegation": dict(block)}
                    },
                }),
            )
    _expect_ok(capsys, _config({"local-delegation": {"mode": "allowlist", "allowed-roles": ["developer"]}}))
    _expect_ok(capsys, _config({"model-routing": "static"}))
    stderr = _expect_ok(capsys, _config())
    assert "runtime-instructions" not in stderr


def test_task_5_collects_all_findings_and_robustness(capsys):
    stderr = _expect_error(
        capsys,
        _config({
            "ignore-local": "yes",
            "allow-local-for-security": "yes",
            "local-delegation": {
                "on-zero-write": "bogus",
                "runtime-instructions": "false",
                "unknown-key": 1,
            },
            "provider-overrides": {
                "Opencode": {
                    "local-workers": "yes",
                    "local-delegation": {"mode": "bad", "on-zero-write": None},
                }
            },
        }),
        "model-routing.ignore-type",
    )
    for code in (
        "model-routing.flag-type",
        "model-routing.local-workers-type",
        "local-delegation.invalid",
        "local-delegation.on-zero-write-invalid",
        "local-delegation.runtime-instructions-invalid",
    ):
        assert code in stderr, f"missing {code}:\n{stderr}"
    assert stderr.count("ERROR:") >= 6

    # Malformed/unhashable values never raise raw Python exceptions.
    malformed = [
        _config({
            "local-delegation": {
                "allowed-roles": [["x"], {"a": 1}, None, 3],
                "mode": ["off"],
                "max-task-size": ["S"],
                "on-zero-write": ["block"],
                "runtime-instructions": {"x": 1},
                "unknown-key": [1],
            }
        }),
        _config({
            "provider-overrides": {
                "Opencode": {
                    "local-delegation": "nope",
                    "local-workers": ["x"],
                    "ignore-local": {},
                    "allow-local-for-security": [],
                }
            }
        }),
        _config({
            "local-workers": [],
            "local-delegation": {"allowed-roles": "developer"},
        }),
    ]
    for cfg in malformed:
        with pytest.raises(SystemExit) as excinfo:
            _run(cfg)
        assert excinfo.value.code == 1
        stderr = capsys.readouterr().err
        assert "ERROR:" in stderr


def test_task_5_bc_preservation(capsys):
    # Existing config without new keys: no new findings.
    _expect_ok(capsys, _config({"model-routing": "static"}))
    _expect_ok(
        capsys,
        _config({
            "ignore-tiers": True,
            "ignore-preferred": True,
            "allow-free-for-security": True,
            "provider-overrides": {"Opencode": {"local-models": []}},
        }),
        active=("code-reviewer",),
    )

    providers_no_local = copy.deepcopy(_PROVIDERS)
    providers_no_local["Opencode"]["local-models"] = []

    # Pure free pool keeps model-routing.security-free-only.
    _expect_error(
        capsys,
        _config({
            "ignore-tiers": True,
            "ignore-preferred": True,
        }),
        "model-routing.security-free-only",
        active=("code-reviewer",),
        providers=providers_no_local,
    )

    # Duplicates free/preferred keep model-collector.duplicate.
    _expect_error(
        capsys,
        _config({
            "provider-overrides": {
                "Opencode": {
                    "free-models": ["shared"],
                    "preferred-models": ["shared"],
                }
            }
        }),
        "model-collector.duplicate",
    )

    # Empty pool keeps model-routing.empty-pool (message now names local).
    stderr = _expect_error(
        capsys,
        _config({
            "ignore-tiers": True,
            "ignore-free": True,
            "ignore-preferred": True,
        }),
        "model-routing.empty-pool",
        providers=providers_no_local,
    )
    assert "local" in stderr
