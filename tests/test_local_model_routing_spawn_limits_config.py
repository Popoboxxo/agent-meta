"""D11 spawn-limit config helpers, validators, base vars and render block (task-21).

Covers IC-2/IC-3/IC-5 (D11), AC 81, 82, 83, 85, 87, 89, 93, 95 of
SPEC-local-model-routing:

* ``SPAWN_LIMIT_CLASSES`` (9 classes) and the exact ``DEFAULT_SPAWN_LIMITS``
  matrix (``None`` = unlimited).
* ``resolve_spawn_limits``: absent block/class/key -> built-in default,
  explicit ``null`` stays ``None`` (never replaced by the default), explicit
  int >= 1 overrides, unknown classes/subkeys ignored, defensive per-key
  fallback and never raises.
* ``resolve_max_parallel_agents``: default 2, int 1..5, malformed/absent ->
  default, above the ceiling -> 5 defensively.
* ``resolve_effective_spawn_limits``: ``max-parallel = min(global, class cap)``
  (explicit null class cap -> global), always int >= 1; ``max-total``
  unchanged (int | None).
* ``_validate_delegation`` spawn-limits codes: non-mapping block/class,
  unknown class key, unknown subkey -> ``delegation.spawn-limits.invalid``;
  invalid ``max-parallel`` -> ``delegation.spawn-limits.max-parallel-invalid``;
  invalid ``max-total`` -> ``delegation.spawn-limits.max-total-invalid``;
  explicit ``null`` valid for both keys in every class; a class cap above the
  global ceiling stays valid (no load error); findings collected before exit.
* ``_validate_max_parallel_agents`` (unconditional in ``_validate_config``):
  present top-level ``max-parallel-agents`` outside 1..5 / non-int / bool ->
  ``max-parallel-agents.invalid``; ``None`` treated defensively as absent.
* ``_build_orch_variables``: ``ORCH_SPAWN_LIMITS_BLOCK`` (all 9 classes with
  effective values, configured/clamped notes, ``unlimited``, classification
  precedence, worker-only scope, tracker ``SPAWN_COUNTS``/``SPAWN_INFLIGHT``,
  stop-and-tell exceed rule, audit format) and
  ``ORCH_SPAWN_LIMITS_CONFIGURED`` (``"true"`` iff the block is present and a
  mapping).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib import config as config_module
from scripts.lib.config import _build_orch_variables

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = Path(".meta-config/project.yaml")

_ALL_CLASSES = (
    "local", "free", "preferred",
    "nano", "fast", "balanced", "powerful", "max", "ultra",
)

_EXPECTED_DEFAULTS = {
    "local": {"max-parallel": 1, "max-total": 1},
    "free": {"max-parallel": 4, "max-total": None},
    "preferred": {"max-parallel": 3, "max-total": 4},
    "nano": {"max-parallel": 4, "max-total": None},
    "fast": {"max-parallel": 4, "max-total": None},
    "balanced": {"max-parallel": 3, "max-total": 4},
    "powerful": {"max-parallel": 1, "max-total": 2},
    "max": {"max-parallel": 1, "max-total": 1},
    "ultra": {"max-parallel": 1, "max-total": 1},
}


def _base_config(**orchestrator_extra):
    config = {
        "project": {"prefix": "tp", "short": "Test", "name": "Test Project"},
        "roles": ["developer", "validator"],
    }
    if orchestrator_extra:
        config["orchestrator"] = orchestrator_extra
    return config


def _top_config(top: dict | None = None, **orchestrator_extra):
    config = _base_config(**orchestrator_extra)
    if top:
        config.update(top)
    return config


def _orch_variables(config):
    variables: dict = {}
    _build_orch_variables(variables, [], config, _REPO_ROOT)
    return variables


def _delegation_errors(config, capsys):
    with pytest.raises(SystemExit) as excinfo:
        config_module._validate_delegation(config, _CONFIG_PATH)
    assert excinfo.value.code == 1
    return capsys.readouterr().err


def _no_delegation_error(config, capsys):
    config_module._validate_delegation(config, _CONFIG_PATH)
    assert capsys.readouterr().err == ""


def _max_parallel_errors(config):
    # PR #1774 cluster D: the validator raises a catchable SyncError instead
    # of a deep SystemExit; return its message for the existing content checks.
    with pytest.raises(config_module.SyncError) as excinfo:
        config_module._validate_max_parallel_agents(config, _CONFIG_PATH)
    return str(excinfo.value)


def _class_lines(block: str) -> dict:
    lines = {}
    for line in block.splitlines():
        # Spawn class rows are nested bullets (``  - <class>: …``) under the
        # "Effective per-class limits" parent bullet; tolerate leading indent.
        stripped = line.lstrip()
        if not stripped.startswith("- "):
            continue
        head = stripped[2:].split(": ", 1)[0]
        if head in _ALL_CLASSES:
            lines[head] = line
    return lines


# ---------------------------------------------------------------------------
# Named red-before anchor tests
# ---------------------------------------------------------------------------


def test_task_21_spawn_limits_helpers():
    assert config_module.SPAWN_LIMIT_CLASSES == _ALL_CLASSES
    assert len(set(config_module.SPAWN_LIMIT_CLASSES)) == 9
    assert config_module.DEFAULT_SPAWN_LIMITS == _EXPECTED_DEFAULTS

    defaults = {cls: dict(_EXPECTED_DEFAULTS[cls]) for cls in _ALL_CLASSES}

    # Absent config / block / delegation -> full default matrix.
    assert config_module.resolve_spawn_limits({}) == defaults
    assert config_module.resolve_spawn_limits(_base_config()) == defaults
    for bad in (None, [], "x", 1, True):
        assert config_module.resolve_spawn_limits(bad) == defaults
    for orch_extra in (
        {"delegation": {}},
        {"delegation": None},
        {"delegation": "nope"},
        {"delegation": {"spawn-limits": {}}},
    ):
        assert (
            config_module.resolve_spawn_limits(_base_config(**orch_extra))
            == defaults
        )

    # Absent class / absent key -> default per key.
    partial = _base_config(
        delegation={
            "spawn-limits": {
                "local": {"max-total": 3},
                "nano": {"max-parallel": 2},
            }
        }
    )
    limits = config_module.resolve_spawn_limits(partial)
    assert limits["local"] == {"max-parallel": 1, "max-total": 3}
    assert limits["nano"] == {"max-parallel": 2, "max-total": None}
    for cls in _ALL_CLASSES:
        if cls not in ("local", "nano"):
            assert limits[cls] == _EXPECTED_DEFAULTS[cls], cls

    # Explicit null stays None (never replaced by the default).
    null_cfg = _base_config(
        delegation={
            "spawn-limits": {
                "local": {"max-parallel": None, "max-total": None},
                "balanced": {"max-total": None},
                "nano": {"max-parallel": None},
                "ultra": {"max-parallel": None, "max-total": None},
            }
        }
    )
    null_limits = config_module.resolve_spawn_limits(null_cfg)
    assert null_limits["local"] == {"max-parallel": None, "max-total": None}
    assert null_limits["balanced"] == {"max-parallel": 3, "max-total": None}
    assert null_limits["nano"] == {"max-parallel": None, "max-total": None}
    assert null_limits["ultra"] == {"max-parallel": None, "max-total": None}

    # Explicit int >= 1 overrides.
    custom = _base_config(
        delegation={
            "spawn-limits": {
                "local": {"max-parallel": 2, "max-total": 5},
                "ultra": {"max-parallel": 1, "max-total": 1},
                "free": {"max-total": 7},
            }
        }
    )
    custom_limits = config_module.resolve_spawn_limits(custom)
    assert custom_limits["local"] == {"max-parallel": 2, "max-total": 5}
    assert custom_limits["ultra"] == {"max-parallel": 1, "max-total": 1}
    assert custom_limits["free"] == {"max-parallel": 4, "max-total": 7}

    # Defensive per-key fallback; unknown class keys and subkeys ignored.
    malformed = _base_config(
        delegation={
            "spawn-limits": {
                "local": "not-a-map",
                "free": [],
                "preferred": 1,
                "nano": None,
                "unknown-class": {"max-parallel": 9},
                "fast": {
                    "max-parallel": 0,
                    "max-total": -1,
                    "unknown-subkey": 9,
                },
                "balanced": {"max-parallel": "3", "max-total": True},
                "powerful": {"max-parallel": "unlimited", "max-total": []},
                "max": {"max-parallel": 1.5, "max-total": {}},
                "ultra": {"max-parallel": False, "max-total": "null"},
            }
        }
    )
    malformed_limits = config_module.resolve_spawn_limits(malformed)
    assert set(malformed_limits) == set(_ALL_CLASSES)
    for cls in _ALL_CLASSES:
        assert malformed_limits[cls] == _EXPECTED_DEFAULTS[cls], cls

    # resolve_max_parallel_agents: default 2, int 1..5, malformed -> 2,
    # above ceiling -> 5 defensively.
    assert config_module.resolve_max_parallel_agents({}) == 2
    assert config_module.resolve_max_parallel_agents(_base_config()) == 2
    for bad in (None, [], "x", 1, True):
        assert config_module.resolve_max_parallel_agents(bad) == 2
    for valid in (1, 2, 3, 4, 5):
        assert (
            config_module.resolve_max_parallel_agents(
                {"max-parallel-agents": valid}
            )
            == valid
        )
    assert (
        config_module.resolve_max_parallel_agents({"max-parallel-agents": 6})
        == 5
    )
    assert (
        config_module.resolve_max_parallel_agents({"max-parallel-agents": 99})
        == 5
    )
    for bad in (
        None, 0, -1, True, False, "3", "many", [], {}, ["5"], 2.5,
    ):
        assert (
            config_module.resolve_max_parallel_agents(
                {"max-parallel-agents": bad}
            )
            == 2
        ), bad

    # resolve_effective_spawn_limits: default global 2 clamps nano/fast/free
    # (4), balanced/preferred (3) and keeps local/ultra/max/powerful at 1.
    default_eff = config_module.resolve_effective_spawn_limits(
        _base_config()
    )
    assert default_eff == {
        "local": {"max-parallel": 1, "max-total": 1},
        "free": {"max-parallel": 2, "max-total": None},
        "preferred": {"max-parallel": 2, "max-total": 4},
        "nano": {"max-parallel": 2, "max-total": None},
        "fast": {"max-parallel": 2, "max-total": None},
        "balanced": {"max-parallel": 2, "max-total": 4},
        "powerful": {"max-parallel": 1, "max-total": 2},
        "max": {"max-parallel": 1, "max-total": 1},
        "ultra": {"max-parallel": 1, "max-total": 1},
    }

    eff5 = config_module.resolve_effective_spawn_limits(
        _top_config({"max-parallel-agents": 5})
    )
    assert eff5["nano"] == {"max-parallel": 4, "max-total": None}
    assert eff5["fast"] == {"max-parallel": 4, "max-total": None}
    assert eff5["free"] == {"max-parallel": 4, "max-total": None}
    assert eff5["balanced"] == {"max-parallel": 3, "max-total": 4}
    assert eff5["preferred"] == {"max-parallel": 3, "max-total": 4}
    assert eff5["local"] == {"max-parallel": 1, "max-total": 1}
    assert eff5["powerful"] == {"max-parallel": 1, "max-total": 2}
    assert eff5["max"] == {"max-parallel": 1, "max-total": 1}
    assert eff5["ultra"] == {"max-parallel": 1, "max-total": 1}

    eff1 = config_module.resolve_effective_spawn_limits(
        _top_config({"max-parallel-agents": 1})
    )
    assert all(vals["max-parallel"] == 1 for vals in eff1.values())

    # Explicit null class max-parallel -> global ceiling.
    null_cap = config_module.resolve_effective_spawn_limits(
        _top_config(
            {"max-parallel-agents": 4},
            delegation={
                "spawn-limits": {
                    "local": {"max-parallel": None, "max-total": None},
                    "nano": {"max-parallel": None},
                }
            },
        )
    )
    assert null_cap["local"] == {"max-parallel": 4, "max-total": None}
    assert null_cap["nano"] == {"max-parallel": 4, "max-total": None}

    # Class cap above global accepted and effectively clamped.
    clamped = config_module.resolve_effective_spawn_limits(
        _base_config(
            delegation={"spawn-limits": {"nano": {"max-parallel": 5}}}
        )
    )
    assert clamped["nano"] == {"max-parallel": 2, "max-total": None}
    assert clamped["free"]["max-parallel"] == 2

    high_global = config_module.resolve_effective_spawn_limits(
        _top_config(
            {"max-parallel-agents": 5},
            delegation={"spawn-limits": {"ultra": {"max-parallel": 3}}},
        )
    )
    assert high_global["ultra"] == {"max-parallel": 3, "max-total": 1}

    # Custom max-total stays; explicit null stays None (unlimited).
    custom_total = config_module.resolve_effective_spawn_limits(
        _base_config(
            delegation={
                "spawn-limits": {
                    "balanced": {"max-total": 9},
                    "local": {"max-total": None},
                }
            }
        )
    )
    assert custom_total["balanced"] == {"max-parallel": 2, "max-total": 9}
    assert custom_total["local"] == {"max-parallel": 1, "max-total": None}

    # Effective max-parallel is always int >= 1, max-total int >= 1 | None,
    # even on malformed input.
    for cfg in (
        _top_config(
            {"max-parallel-agents": "bad"},
            delegation={"spawn-limits": "bad"},
        ),
        {},
        None,
    ):
        eff = config_module.resolve_effective_spawn_limits(cfg)
        assert set(eff) == set(_ALL_CLASSES)
        for cls in _ALL_CLASSES:
            parallel = eff[cls]["max-parallel"]
            assert isinstance(parallel, int) and not isinstance(
                parallel, bool
            ), cls
            assert parallel >= 1, cls
            total = eff[cls]["max-total"]
            assert total is None or (
                isinstance(total, int)
                and not isinstance(total, bool)
                and total >= 1
            ), cls


def test_task_21_spawn_limits_validators(capsys):
    # Missing spawn-limits/delegation emits nothing; explicit null and valid
    # values (incl. a class cap above the global ceiling) are accepted.
    valid_configs = [
        {},
        {"orchestrator": None},
        {"orchestrator": "not-a-mapping"},
        _base_config(),
        _base_config(delegation={}),
        _base_config(delegation=None),
        _base_config(delegation="not-a-mapping"),
        _base_config(delegation={"spawn-limits": {}}),
        _base_config(
            delegation={
                "spawn-limits": {
                    "local": {"max-parallel": None, "max-total": None}
                }
            }
        ),
        _base_config(
            delegation={
                "spawn-limits": {
                    cls: {"max-parallel": None, "max-total": None}
                    for cls in _ALL_CLASSES
                }
            }
        ),
        _base_config(
            delegation={
                "spawn-limits": {
                    cls: {"max-parallel": 1, "max-total": 2}
                    for cls in _ALL_CLASSES
                }
            }
        ),
        _base_config(
            delegation={"spawn-limits": {"nano": {"max-parallel": 5}}}
        ),
        _base_config(
            delegation={"spawn-limits": {"local": {"max-total": 9}}}
        ),
        _base_config(
            delegation={
                "spawn-limits": {"local": {"max-parallel": 1}},
                "local-max-files": 1,
            }
        ),
    ]
    for config in valid_configs:
        _no_delegation_error(config, capsys)

    # Non-mapping spawn-limits block -> delegation.spawn-limits.invalid.
    for bad_block in ("nope", None, [], 1, True, 2.5):
        stderr = _delegation_errors(
            _base_config(delegation={"spawn-limits": bad_block}), capsys
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: delegation.spawn-limits.invalid: " in stderr
        ), (bad_block, stderr)
        assert "orchestrator.delegation.spawn-limits" in stderr
        assert "delegation.spawn-limits.max-parallel-invalid" not in stderr
        assert "delegation.spawn-limits.max-total-invalid" not in stderr

    # Unknown class key -> delegation.spawn-limits.invalid.
    for bad_class_key in ("turbo", "Local", "unknown", "free ", 1):
        stderr = _delegation_errors(
            _base_config(
                delegation={
                    "spawn-limits": {bad_class_key: {"max-parallel": 1}}
                }
            ),
            capsys,
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: delegation.spawn-limits.invalid: " in stderr
        ), (bad_class_key, stderr)
        assert repr(bad_class_key) in stderr, (bad_class_key, stderr)

    # Class value not a mapping -> delegation.spawn-limits.invalid.
    for bad_class in ("nope", None, [], 1, True):
        stderr = _delegation_errors(
            _base_config(delegation={"spawn-limits": {"local": bad_class}}),
            capsys,
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: delegation.spawn-limits.invalid: " in stderr
        ), (bad_class, stderr)
        assert "orchestrator.delegation.spawn-limits.local" in stderr

    # Unknown subkey -> delegation.spawn-limits.invalid.
    for bad_subkey in ("max-par", "parallel", "total", "maxParallel", "bogus"):
        stderr = _delegation_errors(
            _base_config(
                delegation={"spawn-limits": {"local": {bad_subkey: 1}}}
            ),
            capsys,
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: delegation.spawn-limits.invalid: " in stderr
        ), (bad_subkey, stderr)
        assert repr(bad_subkey) in stderr, (bad_subkey, stderr)

    # Invalid max-parallel / max-total values (bool, 0, negative, strings
    # incl. "unlimited"/"null", list, mapping, float).
    bad_values = (
        0, -1, -5, True, False, "3", "unlimited", "null", "1",
        [], [2], {}, {"n": 1}, 1.5,
    )
    for key, code in (
        ("max-parallel", "delegation.spawn-limits.max-parallel-invalid"),
        ("max-total", "delegation.spawn-limits.max-total-invalid"),
    ):
        for bad in bad_values:
            stderr = _delegation_errors(
                _base_config(
                    delegation={"spawn-limits": {"local": {key: bad}}}
                ),
                capsys,
            )
            assert f"ERROR: {_CONFIG_PATH}: {code}: " in stderr, (
                key, bad, stderr,
            )
            assert "orchestrator.delegation.spawn-limits.local" in stderr
            assert key in stderr
            assert "delegation.spawn-limits.invalid" not in stderr

    # Explicit null accepted for both keys in every class.
    for cls in _ALL_CLASSES:
        for cfg in (
            _base_config(
                delegation={
                    "spawn-limits": {cls: {"max-parallel": None}}
                }
            ),
            _base_config(
                delegation={"spawn-limits": {cls: {"max-total": None}}}
            ),
            _base_config(
                delegation={
                    "spawn-limits": {
                        cls: {"max-parallel": None, "max-total": None}
                    }
                }
            ),
        ):
            _no_delegation_error(cfg, capsys)

    # Class cap above the global ceiling is valid at load time.
    _no_delegation_error(
        _top_config(
            {"max-parallel-agents": 2},
            delegation={"spawn-limits": {"balanced": {"max-parallel": 5}}},
        ),
        capsys,
    )

    # All findings collected before exit 1; existing codes still reported.
    stderr = _delegation_errors(
        _base_config(
            delegation={
                "spawn-limits": {
                    "turbo": {"max-parallel": 1},
                    "local": {"max-parallel": 0, "max-total": -1},
                    "balanced": {"max-paral": 2},
                    "free": "not-a-map",
                    "ultra": {"max-parallel": "unlimited"},
                }
            }
        ),
        capsys,
    )
    assert "delegation.spawn-limits.invalid" in stderr
    assert "delegation.spawn-limits.max-parallel-invalid" in stderr
    assert "delegation.spawn-limits.max-total-invalid" in stderr
    assert stderr.count("ERROR:") == 6, stderr

    stderr = _delegation_errors(
        _base_config(
            delegation={
                "local-max-files": 0,
                "spawn-limits": "bad",
            }
        ),
        capsys,
    )
    assert "delegation.local-max-files.invalid" in stderr
    assert "delegation.spawn-limits.invalid" in stderr

    # Malformed / unhashable-ish keys never raise raw exceptions.
    for malformed in (
        _base_config(delegation={"spawn-limits": {1: {"max-parallel": 1}}}),
        _base_config(
            delegation={
                "spawn-limits": {"local": {"max-parallel": ["x"]}}
            }
        ),
        _base_config(
            delegation={
                "spawn-limits": {"local": {"max-total": {"x": 1}}}
            }
        ),
    ):
        with pytest.raises(SystemExit) as excinfo:
            config_module._validate_delegation(malformed, _CONFIG_PATH)
        assert excinfo.value.code == 1
        assert "ERROR:" in capsys.readouterr().err


def test_task_21_spawn_limits_render():
    default_vars = _orch_variables(_base_config())
    assert default_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    block = default_vars["ORCH_SPAWN_LIMITS_BLOCK"]
    assert isinstance(block, str) and block
    assert "{{" not in block

    # All 9 classes with effective max-parallel and max-total (N/unlimited).
    lines = _class_lines(block)
    assert set(lines) == set(_ALL_CLASSES)
    assert "max-parallel=1" in lines["local"]
    assert "max-total=1" in lines["local"]
    assert "max-parallel=2" in lines["free"]
    assert "max-total=unlimited" in lines["free"]
    assert "clamped" in lines["free"]
    assert "max-parallel=2" in lines["preferred"]
    assert "max-total=4" in lines["preferred"]
    assert "max-parallel=2" in lines["nano"]
    assert "max-total=unlimited" in lines["nano"]
    assert "max-parallel=2" in lines["fast"]
    assert "max-total=unlimited" in lines["fast"]
    assert "max-parallel=2" in lines["balanced"]
    assert "max-total=4" in lines["balanced"]
    assert "max-parallel=1" in lines["powerful"]
    assert "max-total=2" in lines["powerful"]
    assert "max-parallel=1" in lines["max"]
    assert "max-total=1" in lines["max"]
    assert "max-parallel=1" in lines["ultra"]
    assert "max-total=1" in lines["ultra"]

    # Contract content: classification precedence, worker-only scope,
    # orchestrator-spawn exclusion, tracker counters/timing, reset, stop rule
    # with options and audit format.
    for token in (
        "SPAWN_COUNTS",
        "SPAWN_INFLIGHT",
        "SPAWN_COUNTS[class]++",
        "SPAWN_INFLIGHT[class]++",
        "main_chat",
        "orchestrator",
        "worker dispatches only",
        "stop and tell",
        "new assignment",
        "spawn-class",
        "free -> preferred -> local",
        "balanced",
        "retries",
        "re-dispatches",
        "audit",
        "§11",
        "unlimited",
        "max-parallel",
        "max-total",
    ):
        assert token in block, token

    # Configured values render; explicit null stays visible (no default).
    configured = _top_config(
        {"max-parallel-agents": 5},
        delegation={
            "spawn-limits": {
                "local": {"max-parallel": None, "max-total": 2},
                "balanced": {"max-total": None},
                "nano": {"max-parallel": 3},
            }
        },
    )
    cfg_vars = _orch_variables(configured)
    assert cfg_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "true"
    cfg_block = cfg_vars["ORCH_SPAWN_LIMITS_BLOCK"]
    cfg_lines = _class_lines(cfg_block)
    assert "max-parallel=5" in cfg_lines["local"]
    assert "explicit null" in cfg_lines["local"]
    assert "no class cap" in cfg_lines["local"]
    assert "max-total=2" in cfg_lines["local"]
    assert "configured" in cfg_lines["local"]
    assert "max-parallel=3" in cfg_lines["balanced"]
    assert "max-total=unlimited" in cfg_lines["balanced"]
    assert "explicit null" in cfg_lines["balanced"]
    assert "max-parallel=3" in cfg_lines["nano"]
    assert "configured" in cfg_lines["nano"]
    assert "max-total=unlimited" in cfg_lines["nano"]
    # Global 5: free default cap 4 is not clamped; ultra stays 1.
    assert "max-parallel=4" in cfg_lines["free"]
    assert "max-parallel=1" in cfg_lines["ultra"]

    # Configured class cap above the global ceiling renders clamped.
    clamped_cfg = _top_config(
        {"max-parallel-agents": 2},
        delegation={
            "spawn-limits": {"nano": {"max-parallel": 5, "max-total": None}}
        },
    )
    clamped_block = _orch_variables(clamped_cfg)["ORCH_SPAWN_LIMITS_BLOCK"]
    clamped_line = _class_lines(clamped_block)["nano"]
    assert "max-parallel=2" in clamped_line
    assert "clamped" in clamped_line
    assert "5" in clamped_line
    assert "max-total=unlimited" in clamped_line
    assert "explicit null" in clamped_line

    # ORCH_SPAWN_LIMITS_CONFIGURED: present + mapping -> "true", else "false".
    for spawn_limits, expected in (
        ({}, "true"),
        ({"local": {}}, "true"),
        ({"local": {"max-parallel": 1}}, "true"),
        ("nope", "false"),
        (None, "false"),
        ([], "false"),
        (1, "false"),
    ):
        cfg = _base_config(delegation={"spawn-limits": spawn_limits})
        assert (
            _orch_variables(cfg)["ORCH_SPAWN_LIMITS_CONFIGURED"] == expected
        ), spawn_limits
    assert (
        _orch_variables(_base_config())["ORCH_SPAWN_LIMITS_CONFIGURED"]
        == "false"
    )
    assert (
        _orch_variables(
            _base_config(delegation="nope")
        )["ORCH_SPAWN_LIMITS_CONFIGURED"]
        == "false"
    )
    assert (
        _orch_variables(
            _base_config(delegation=None)
        )["ORCH_SPAWN_LIMITS_CONFIGURED"]
        == "false"
    )

    # Global-only: provider-overrides spawn-limits neither flips the gate nor
    # changes the rendered limits.
    provider_only = _base_config(
        **{
            "provider-overrides": {
                "Claude": {
                    "delegation": {"spawn-limits": {"local": {"max-total": 9}}}
                }
            }
        }
    )
    provider_vars = _orch_variables(provider_only)
    assert provider_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    provider_local = _class_lines(provider_vars["ORCH_SPAWN_LIMITS_BLOCK"])[
        "local"
    ]
    assert "max-total=1" in provider_local

    # Malformed values never raise during rendering; invalid configured
    # values fall back to built-in defaults and are flagged in the block.
    for bad_cfg in (
        _top_config({"max-parallel-agents": "bad"}),
        _base_config(delegation={"spawn-limits": "bad"}),
        _base_config(delegation={"spawn-limits": {"local": "bad"}}),
        _base_config(
            delegation={
                "spawn-limits": {
                    "local": {"max-parallel": -1, "max-total": "x"}
                }
            }
        ),
    ):
        variables = _orch_variables(bad_cfg)
        rendered = variables["ORCH_SPAWN_LIMITS_BLOCK"]
        assert isinstance(rendered, str) and rendered
        assert "max-parallel=" in rendered
        assert set(_class_lines(rendered)) == set(_ALL_CLASSES)

    bad_value_block = _orch_variables(
        _base_config(delegation={"spawn-limits": {"local": {"max-parallel": "x"}}})
    )["ORCH_SPAWN_LIMITS_BLOCK"]
    bad_local = _class_lines(bad_value_block)["local"]
    assert "max-parallel=1" in bad_local
    assert "malformed" in bad_local


def test_task_21_max_parallel_agents_validator(capsys):
    # Absent, valid 1..5 and explicit null (defensive unset) are accepted.
    for config in (
        {},
        {"orchestrator": "not-a-mapping"},
        _base_config(),
        {"max-parallel-agents": None},
        {"max-parallel-agents": 1},
        {"max-parallel-agents": 2},
        {"max-parallel-agents": 3},
        {"max-parallel-agents": 4},
        {"max-parallel-agents": 5},
    ):
        config_module._validate_max_parallel_agents(config, _CONFIG_PATH)
        assert capsys.readouterr().err == "", config

    # Malformed values (0, >5, bool, strings, list, mapping, float) -> ERROR
    # max-parallel-agents.invalid naming value, range 1..5 and default 2.
    bad_values = (
        0, -1, 6, 7, 100, True, False, "3", "unlimited", "null",
        [], ["2"], {}, {"value": 2}, 2.5,
    )
    for bad in bad_values:
        message = _max_parallel_errors({"max-parallel-agents": bad})
        assert "max-parallel-agents.invalid: " in message, (bad, message)
        detail = message.split("max-parallel-agents.invalid: ", 1)[1]
        assert "max-parallel-agents" in detail
        assert "1..5" in detail
        assert "default 2" in detail
        assert repr(bad) in detail or str(bad) in detail, (bad, detail)

    # Unconditional in _validate_config, independent of orchestrator and
    # delegation blocks (no orchestrator key present). The in-process channel
    # is a catchable SyncError, not a deep SystemExit (PR #1774 cluster D); the
    # CLI load boundary maps it to ERROR + rc 1 and admin to HTTP 400.
    for bad in (6, 0, True, "3"):
        with pytest.raises(config_module.SyncError) as excinfo:
            config_module._validate_config(
                {"max-parallel-agents": bad}, _CONFIG_PATH
            )
        message = str(excinfo.value)
        assert "max-parallel-agents.invalid: " in message, (bad, message)

    # Explicit top-level null is accepted by the unconditional validator too.
    config_module._validate_max_parallel_agents(
        {"max-parallel-agents": None}, _CONFIG_PATH
    )
    assert capsys.readouterr().err == ""
