"""Schema keys for the model source allowlist (SPEC-model-source-allowlist IC-2, AC 21).

Plain dict assertions on ``config/project-config.schema.json``: both scopes
(global ``orchestrator`` and ``orchestrator.provider-overrides.<P>``) expose
``allowed-sources`` (array|null, enum tiers|free|preferred|local, uniqueItems,
minItems 1) and ``apply-to-orchestrator`` (boolean); only the global scope
carries the documented defaults (``null`` / ``false``).
"""
from __future__ import annotations

import json
from pathlib import Path

_SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "project-config.schema.json"
)
_EXPECTED_TOKENS = ["tiers", "free", "preferred", "local"]


def _orchestrator_properties() -> dict:
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema["properties"]["orchestrator"]["properties"]


def _provider_override_properties() -> dict:
    orchestrator = _orchestrator_properties()
    return orchestrator["provider-overrides"]["additionalProperties"]["properties"]


def test_global_allowed_sources_shape():
    prop = _orchestrator_properties()["allowed-sources"]
    assert prop["type"] == ["array", "null"]
    assert prop["items"]["type"] == "string"
    assert prop["items"]["enum"] == _EXPECTED_TOKENS
    assert prop["uniqueItems"] is True
    assert prop["minItems"] == 1
    assert prop["default"] is None
    assert "local-only" in prop["description"]
    assert "free-only" in prop["description"]
    assert "local+free" in prop["description"]


def test_global_apply_to_orchestrator_shape():
    prop = _orchestrator_properties()["apply-to-orchestrator"]
    assert prop["type"] == "boolean"
    assert prop["default"] is False
    assert "provider" in prop["description"].lower()


def test_provider_override_allowed_sources_shape():
    prop = _provider_override_properties()["allowed-sources"]
    assert prop["type"] == ["array", "null"]
    assert prop["items"]["type"] == "string"
    assert prop["items"]["enum"] == _EXPECTED_TOKENS
    assert prop["uniqueItems"] is True
    assert prop["minItems"] == 1
    # Provider variants exist only in the keys actually set.
    assert "default" not in prop


def test_provider_override_apply_to_orchestrator_shape():
    prop = _provider_override_properties()["apply-to-orchestrator"]
    assert prop["type"] == "boolean"
    assert "default" not in prop
