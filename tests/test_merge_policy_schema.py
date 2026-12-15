"""Schema tests for issue #783: git.merge-policy / git.merge-enforcement."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _git_properties() -> dict:
    return _schema()["properties"]["git"]["properties"]


def test_git_schema_declares_merge_policy_enum():
    prop = _git_properties()["merge-policy"]
    assert set(prop["enum"]) == {"manual", "agent-allowed"}
    assert prop["type"] == "string"
    jsonschema.validate(_config(git={"merge-policy": "manual"}), _schema())
    jsonschema.validate(_config(git={"merge-policy": "agent-allowed"}), _schema())
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_config(git={"merge-policy": "auto"}), _schema())


def test_git_schema_declares_merge_enforcement_enum():
    prop = _git_properties()["merge-enforcement"]
    assert set(prop["enum"]) == {"off", "warn", "deny"}
    assert prop["type"] == "string"
    for value in ("off", "warn", "deny"):
        jsonschema.validate(
            _config(git={"merge-enforcement": value}), _schema()
        )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_config(git={"merge-enforcement": "strict"}), _schema())


def test_git_schema_defaults_are_manual_and_off():
    props = _git_properties()
    assert props["merge-policy"]["default"] == "manual"
    assert props["merge-enforcement"]["default"] == "off"


def test_git_schema_rejects_unknown_merge_key():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _config(git={"merge-policyy": "manual"}), _schema()
        )


def test_git_schema_provider_overrides_closed():
    schema = _schema()
    jsonschema.validate(
        _config(
            git={
                "merge-policy": "manual",
                "merge-enforcement": "off",
                "provider-overrides": {
                    "Claude": {"merge-policy": "agent-allowed", "merge-enforcement": "warn"},
                    "Opencode": {"merge-policy": "manual"},
                },
            }
        ),
        schema,
    )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _config(git={"provider-overrides": {"Claude": {"merge-policy": "auto"}}}),
            schema,
        )
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _config(git={"provider-overrides": {"Claude": {"merge-policy": "manual", "x": 1}}}),
            schema,
        )


def test_git_null_block_validates():
    jsonschema.validate(_config(git=None), _schema())
