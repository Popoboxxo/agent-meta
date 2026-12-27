"""Delegation limits, validator and base variables (task-4).

Covers IC-2/IC-3/IC-5 (D5/D9/D10) of SPEC-local-model-routing:

* ``DEFAULT_TASK_SIZE_LIMITS`` / ``DEFAULT_MAX_FILES_PER_DISPATCH`` /
  ``DEFAULT_LOCAL_MAX_FILES`` / ``DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS``.
* ``resolve_delegation_limits``: absent keys, partial overrides, finite XL,
  caps and defensive normalization (never raises).
* ``_validate_delegation``: invalid/non-monotone error codes with the
  ``ERROR: <path>: <code>: <message>`` channel, non-mapping delegation blocks
  ignored, multiple findings collected.
* ``_build_orch_variables`` threshold/cap placeholders, XL range, base D9
  defaults, ``ORCH_LOCAL_ON_ZERO_WRITE`` global effective/block,
  ``ORCH_LOCAL_DELEGATION_CONFIGURED`` and D10 base
  ``ORCH_LOCAL_RUNTIME_INSTRUCTIONS == "true"``.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib import config as config_module
from scripts.lib.config import _build_orch_variables

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CONFIG_PATH = Path(".meta-config/project.yaml")


def _base_config(**orchestrator_extra):
    config = {
        "project": {"prefix": "tp", "short": "Test", "name": "Test Project"},
        "roles": ["developer", "validator"],
    }
    if orchestrator_extra:
        config["orchestrator"] = orchestrator_extra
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


def _assert_no_delegation_error(config, capsys):
    config_module._validate_delegation(config, _CONFIG_PATH)
    assert capsys.readouterr().err == ""


def test_task_4_limits():
    assert config_module.DEFAULT_TASK_SIZE_LIMITS == {
        "S": 2,
        "M": 8,
        "L": 20,
        "XL": None,
    }
    assert config_module.DEFAULT_MAX_FILES_PER_DISPATCH is None
    assert config_module.DEFAULT_LOCAL_MAX_FILES == 1

    defaults = {
        "task-sizes": {"S": 2, "M": 8, "L": 20, "XL": None},
        "max-files-per-dispatch": None,
        "local-max-files": 1,
    }
    assert config_module.resolve_delegation_limits({}) == defaults
    assert config_module.resolve_delegation_limits(_base_config()) == defaults

    custom = _base_config(
        delegation={
            "task-sizes": {"S": 1, "M": 4, "L": 10, "XL": 30},
            "max-files-per-dispatch": 3,
            "local-max-files": 2,
        }
    )
    assert config_module.resolve_delegation_limits(custom) == {
        "task-sizes": {"S": 1, "M": 4, "L": 10, "XL": 30},
        "max-files-per-dispatch": 3,
        "local-max-files": 2,
    }

    # Missing task-size keys are filled from the defaults.
    partial = _base_config(delegation={"task-sizes": {"M": 10}})
    assert config_module.resolve_delegation_limits(partial)["task-sizes"] == {
        "S": 2,
        "M": 10,
        "L": 20,
        "XL": None,
    }

    # Malformed values fall back per key and never raise.
    malformed = _base_config(
        delegation={
            "task-sizes": {"S": 0, "M": "x", "L": True, "XL": "10"},
            "max-files-per-dispatch": 0,
            "local-max-files": 0,
        }
    )
    assert config_module.resolve_delegation_limits(malformed) == defaults
    for bad in (None, [], "x", 1, True):
        assert config_module.resolve_delegation_limits(bad) == defaults
    assert (
        config_module.resolve_delegation_limits(_base_config(delegation="nope"))
        == defaults
    )

    # Base variables: default thresholds and caps.
    variables = _orch_variables(_base_config())
    assert variables["TASK_SIZE_S_MAX"] == "2"
    assert variables["TASK_SIZE_M_MIN"] == "3"
    assert variables["TASK_SIZE_M_MAX"] == "8"
    assert variables["TASK_SIZE_L_MIN"] == "9"
    assert variables["TASK_SIZE_L_MAX"] == "20"
    assert variables["TASK_SIZE_XL_RANGE"] == ">20"
    assert variables["MAX_FILES_PER_DISPATCH"] == ""
    assert variables["MAX_FILES_PER_DISPATCH_SET"] == "false"
    assert variables["LOCAL_MAX_FILES"] == "1"

    # Custom thresholds incl. finite XL range (en dash) and caps.
    custom_vars = _orch_variables(custom)
    assert custom_vars["TASK_SIZE_S_MAX"] == "1"
    assert custom_vars["TASK_SIZE_M_MIN"] == "2"
    assert custom_vars["TASK_SIZE_M_MAX"] == "4"
    assert custom_vars["TASK_SIZE_L_MIN"] == "5"
    assert custom_vars["TASK_SIZE_L_MAX"] == "10"
    assert custom_vars["TASK_SIZE_XL_RANGE"] == "11\u201330"
    assert custom_vars["MAX_FILES_PER_DISPATCH"] == "3"
    assert custom_vars["MAX_FILES_PER_DISPATCH_SET"] == "true"
    assert custom_vars["LOCAL_MAX_FILES"] == "2"

    # Base D9 defaults and cap gate.
    assert variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert variables["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert variables["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert variables["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    assert custom_vars["ORCH_DELEGATION_CAP_ACTIVE"] == "true"

    # Base ORCH_LOCAL_ON_ZERO_WRITE: global effective enum when present,
    # otherwise "block" (defensive normalization).
    assert variables["ORCH_LOCAL_ON_ZERO_WRITE"] == "block"
    assert (
        _orch_variables(
            _base_config(**{"local-delegation": {"on-zero-write": "escalate"}})
        )["ORCH_LOCAL_ON_ZERO_WRITE"]
        == "escalate"
    )
    assert (
        _orch_variables(
            _base_config(**{"local-delegation": {"on-zero-write": "bogus"}})
        )["ORCH_LOCAL_ON_ZERO_WRITE"]
        == "block"
    )
    assert (
        _orch_variables(_base_config(**{"local-delegation": "not-a-map"}))[
            "ORCH_LOCAL_ON_ZERO_WRITE"
        ]
        == "block"
    )
    provider_override = _base_config(
        **{
            "provider-overrides": {
                "Claude": {"local-delegation": {"on-zero-write": "escalate"}}
            }
        }
    )
    assert _orch_variables(provider_override)["ORCH_LOCAL_ON_ZERO_WRITE"] == "block"

    # ORCH_LOCAL_DELEGATION_CONFIGURED across global/provider scopes.
    assert variables["ORCH_LOCAL_DELEGATION_CONFIGURED"] == "false"
    for orchestrator in (
        {"local-delegation": {"mode": "allowlist"}},
        {"local-delegation": {"mode": "all-workers"}},
        {"provider-overrides": {"Opencode": {"local-delegation": {"mode": "allowlist"}}}},
        {"provider-overrides": {"Opencode": {"local-workers": True}}},
    ):
        assert (
            _orch_variables(_base_config(**orchestrator))[
                "ORCH_LOCAL_DELEGATION_CONFIGURED"
            ]
            == "true"
        ), orchestrator
    for orchestrator in (
        {"local-delegation": {"mode": "off"}},
        {"provider-overrides": {"Opencode": {"local-workers": False}}},
        {"provider-overrides": {"Opencode": {"local-delegation": {"mode": "off"}}}},
        {"provider-overrides": "bad"},
    ):
        assert (
            _orch_variables(_base_config(**orchestrator))[
                "ORCH_LOCAL_DELEGATION_CONFIGURED"
            ]
            == "false"
        ), orchestrator

    # Malformed delegation block renders default threshold variables.
    malformed_vars = _orch_variables(_base_config(delegation={"task-sizes": "bad"}))
    assert malformed_vars["TASK_SIZE_S_MAX"] == "2"
    assert malformed_vars["TASK_SIZE_M_MIN"] == "3"
    assert malformed_vars["TASK_SIZE_M_MAX"] == "8"
    assert malformed_vars["TASK_SIZE_L_MIN"] == "9"
    assert malformed_vars["TASK_SIZE_L_MAX"] == "20"
    assert malformed_vars["TASK_SIZE_XL_RANGE"] == ">20"


def test_task_4_runtime_instruction_base():
    assert config_module.DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS is True
    assert (
        _orch_variables(_base_config())["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    )
    # The base value stays "true" (provider-effective flags overwrite per
    # provider); global false must not change the provider-less base.
    global_false = _base_config(
        **{"local-delegation": {"runtime-instructions": False}}
    )
    assert (
        _orch_variables(global_false)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    )


def test_task_4_validation_valid_and_ignored_configs(capsys):
    for config in (
        {},
        {"orchestrator": "not-a-mapping"},
        {"orchestrator": None},
        _base_config(),
        _base_config(delegation={}),
        _base_config(delegation=None),
        _base_config(delegation="nope"),
        _base_config(delegation=1),
        _base_config(delegation=True),
        _base_config(delegation=["task-sizes"]),
        _base_config(
            delegation={"task-sizes": {"S": 2, "M": 8, "L": 20, "XL": None}}
        ),
        _base_config(
            delegation={"task-sizes": {"S": 1, "M": 4, "L": 10, "XL": 30}}
        ),
        _base_config(
            delegation={"max-files-per-dispatch": None, "local-max-files": 2}
        ),
        _base_config(delegation={"max_depth": 10}),
    ):
        _assert_no_delegation_error(config, capsys)


def test_task_4_validation_invalid_values(capsys):
    cases = [
        ("task-sizes", "not-a-map", "delegation.task-sizes.invalid"),
        ("task-sizes", {"XXL": 5}, "delegation.task-sizes.invalid"),
        ("task-sizes", {"S": 0}, "delegation.task-sizes.invalid"),
        ("task-sizes", {"M": True}, "delegation.task-sizes.invalid"),
        ("task-sizes", {"L": "20"}, "delegation.task-sizes.invalid"),
        ("task-sizes", {"XL": 0}, "delegation.task-sizes.invalid"),
        ("task-sizes", {"XL": 2.5}, "delegation.task-sizes.invalid"),
        (
            "max-files-per-dispatch",
            0,
            "delegation.max-files-per-dispatch.invalid",
        ),
        (
            "max-files-per-dispatch",
            "3",
            "delegation.max-files-per-dispatch.invalid",
        ),
        (
            "max-files-per-dispatch",
            True,
            "delegation.max-files-per-dispatch.invalid",
        ),
        ("local-max-files", 0, "delegation.local-max-files.invalid"),
        ("local-max-files", None, "delegation.local-max-files.invalid"),
        ("local-max-files", "2", "delegation.local-max-files.invalid"),
        ("local-max-files", True, "delegation.local-max-files.invalid"),
    ]
    for key, value, code in cases:
        stderr = _delegation_errors(
            _base_config(delegation={key: value}), capsys
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: {code}: " in stderr
        ), f"{key}={value!r} missing {code}:\n{stderr}"


def test_task_4_validation_non_monotone(capsys):
    cases = [
        {"S": 5, "M": 5},
        {"S": 5, "M": 3},
        {"S": 2, "M": 10, "L": 9},
        {"L": 5},  # default M=8 >= L=5
        {"XL": 15},  # default L=20 >= XL=15
    ]
    for task_sizes in cases:
        stderr = _delegation_errors(
            _base_config(delegation={"task-sizes": task_sizes}), capsys
        )
        assert (
            f"ERROR: {_CONFIG_PATH}: delegation.task-sizes.non-monotone: "
            in stderr
        ), f"{task_sizes!r} not flagged non-monotone:\n{stderr}"


def test_task_4_validation_collects_all_findings(capsys):
    stderr = _delegation_errors(
        _base_config(
            delegation={
                "max-files-per-dispatch": 0,
                "local-max-files": 0,
            }
        ),
        capsys,
    )
    assert "delegation.max-files-per-dispatch.invalid" in stderr
    assert "delegation.local-max-files.invalid" in stderr


def test_task_4_validate_config_hook(capsys):
    with pytest.raises(SystemExit) as excinfo:
        config_module._validate_config(
            _base_config(delegation={"local-max-files": 0}), _CONFIG_PATH
        )
    assert excinfo.value.code == 1
    assert "delegation.local-max-files.invalid" in capsys.readouterr().err
