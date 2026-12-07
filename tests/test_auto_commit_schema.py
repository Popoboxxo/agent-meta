"""auto_commit config schema (issue #694): mode enum, trigger enum, and the
two invalid-combination rules -- triggers set without mode: auto, and
mode: custom / triggers containing "custom" without a custom_script."""

import json
import sys
from pathlib import Path

import jsonschema
import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _base_config(auto_commit: dict) -> dict:
    return {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
        "roles": ["orchestrator", "developer", "git"],
        "auto_commit": auto_commit,
    }


def test_mode_off_is_valid_minimal():
    jsonschema.validate(_base_config({"mode": "off"}), _schema())


def test_mode_auto_with_triggers_is_valid():
    jsonschema.validate(
        _base_config({"mode": "auto", "triggers": ["task-boundary", "context-pressure"]}),
        _schema(),
    )


def test_invalid_mode_value_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_base_config({"mode": "sometimes"}), _schema())


def test_invalid_trigger_value_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "auto", "triggers": ["whenever-i-feel-like-it"]}),
            _schema(),
        )


def test_duplicate_triggers_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "auto", "triggers": ["per-edit", "per-edit"]}),
            _schema(),
        )


def test_file_count_threshold_must_be_positive_int():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "auto", "triggers": ["file-count-threshold"], "file_count_threshold": 0}),
            _schema(),
        )


def test_triggers_without_mode_auto_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "suggest", "triggers": ["task-boundary"]}),
            _schema(),
        )


def test_empty_triggers_list_allowed_under_any_mode():
    jsonschema.validate(_base_config({"mode": "suggest", "triggers": []}), _schema())


def test_mode_custom_without_custom_script_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_base_config({"mode": "custom"}), _schema())


def test_mode_custom_with_null_custom_script_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "custom", "custom_script": None}), _schema(),
        )


def test_mode_custom_with_custom_script_is_valid():
    jsonschema.validate(
        _base_config({"mode": "custom", "custom_script": "scripts/should-commit.sh"}),
        _schema(),
    )


def test_custom_trigger_without_custom_script_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "auto", "triggers": ["custom"]}), _schema(),
        )


# --------------------------------------------------------------------------- #
# authority_overrides (issue #1181)                                            #
# --------------------------------------------------------------------------- #


def _with_overrides(value: dict) -> dict:
    return _base_config({
        "mode": "auto",
        "triggers": ["task-boundary"],
        "authority_overrides": value,
    })


def _grant(**overrides) -> dict:
    entry = {"authority": "direct", "acknowledge_full_shell": True}
    entry.update(overrides)
    return entry


def test_authority_overrides_direct_with_ack_is_valid():
    jsonschema.validate(
        _with_overrides({"documenter": _grant()}), _schema(),
    )


def test_authority_overrides_scalar_shorthand_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _with_overrides({"documenter": "direct"}), _schema(),
        )


def test_authority_overrides_missing_ack_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _with_overrides({"documenter": {"authority": "direct"}}), _schema(),
        )


def test_authority_overrides_ack_must_be_true():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _with_overrides({"documenter": _grant(acknowledge_full_shell=False)}),
            _schema(),
        )


def test_authority_overrides_rejects_unknown_value():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _with_overrides({"documenter": _grant(authority="notify")}), _schema(),
        )


def test_authority_overrides_rejects_unknown_subkey():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _with_overrides({"documenter": _grant(extra=1)}), _schema(),
        )


def test_authority_overrides_rejects_bad_role_name():
    for bad_name in ("Documenter", "_x"):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(
                _with_overrides({bad_name: _grant()}), _schema(),
            )


def test_authority_overrides_default_is_empty_object():
    ac = _schema()["properties"]["auto_commit"]["properties"]["authority_overrides"]
    assert ac["default"] == {}


def test_authority_overrides_enum_is_exactly_direct():
    ac = _schema()["properties"]["auto_commit"]["properties"]["authority_overrides"]
    enum = ac["additionalProperties"]["properties"]["authority"]["enum"]
    assert set(enum) == {"direct"}


# --- Issue #1482: secret_scan_mode enum ------------------------------------

@pytest.mark.parametrize("mode", ["commit", "manual", "off"])
def test_secret_scan_mode_accepts_documented_values(mode):
    jsonschema.validate(_base_config({"mode": "off", "secret_scan_mode": mode}), _schema())


def test_invalid_secret_scan_mode_rejected():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"mode": "off", "secret_scan_mode": "sometimes"}), _schema())


def test_legacy_secret_scan_boolean_still_valid():
    jsonschema.validate(_base_config({"mode": "off", "secret_scan": True}), _schema())
    jsonschema.validate(_base_config({"mode": "off", "secret_scan": False}), _schema())
