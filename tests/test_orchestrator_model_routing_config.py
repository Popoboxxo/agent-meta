"""Schema tests for the orchestrator model-routing keys (OMR-01).

SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07 (IC-1, AC-1/AC-8/AC-9/AC-17):
``config/project-config.schema.json`` must accept the orthogonal routing axis
under ``orchestrator`` (global) and ``orchestrator.provider-overrides.<P>``:

- ``model`` (pin, string), ``model-routing`` (``static`` default |
  ``orchestrator-decides``), ``ignore-tiers``/``ignore-free``/
  ``ignore-preferred`` and ``allow-free-for-security`` (booleans, false).
- Provider scope additionally carries the collectors (``free-models``/
  ``preferred-models``, each a list of string or ``{model, best_for}``) and
  ``model-literal-overrides`` (role -> literal StringMap).
- ``orchestrator.provider-overrides.<P>`` keeps ``additionalProperties: false``
  so a typo stays a validation error instead of a silently ignored key.

The keys are additive only: a config without them still validates (AC-1).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _validator() -> "jsonschema.Draft7Validator":
    return jsonschema.Draft7Validator(_schema())


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _errors(config: dict) -> list:
    return sorted(_validator().iter_errors(config), key=lambda e: list(e.path))


def _full_block() -> dict:
    return {
        "model": "powerful",
        "model-routing": "orchestrator-decides",
        "ignore-tiers": True,
        "ignore-free": False,
        "ignore-preferred": True,
        "allow-free-for-security": True,
        "provider-overrides": {
            "Opencode": {
                "model": "opencode-go/kimi-k3",
                "model-routing": "orchestrator-decides",
                "ignore-tiers": True,
                "ignore-free": False,
                "ignore-preferred": True,
                "allow-free-for-security": False,
                "free-models": [
                    {
                        "model": "opencode-go/deepseek-v4.1-flash",
                        "best_for": "Schnelle Routine-Tasks, einfache Bugfixes",
                    },
                    "opencode-go/qwen3.7-plus",
                ],
                "preferred-models": [
                    {
                        "model": "opencode-go/deepseek-v4-pro",
                        "best_for": "Komplexe Architektur, Security-Reviews",
                    }
                ],
                "model-literal-overrides": {"orchestrator": "pro"},
            }
        },
    }


def test_orchestrator_model_routing_schema_accepts_full_block():
    errors = _errors(_config(orchestrator=_full_block()))
    assert errors == [], "\n".join(f"{list(e.path)}: {e.message}" for e in errors)

    # The block is declarative: defaults and enums are pinned so a later edit
    # cannot silently change the contract the validator (OMR-09) relies on.
    orch = _schema()["properties"]["orchestrator"]["properties"]
    assert orch["model-routing"]["enum"] == ["static", "orchestrator-decides"]
    assert orch["model-routing"]["default"] == "static"
    assert orch["model"]["type"] == "string"
    for flag in (
        "ignore-tiers",
        "ignore-free",
        "ignore-preferred",
        "allow-free-for-security",
    ):
        assert orch[flag]["type"] == "boolean", flag
        assert orch[flag]["default"] is False, flag

    provider = orch["provider-overrides"]["additionalProperties"]
    assert provider["additionalProperties"] is False
    for key in (
        "model",
        "model-routing",
        "ignore-tiers",
        "ignore-free",
        "ignore-preferred",
        "allow-free-for-security",
        "free-models",
        "preferred-models",
        "model-literal-overrides",
    ):
        assert key in provider["properties"], key


def test_orchestrator_model_routing_schema_rejects_unknown_enum():
    for scope in ("global", "provider"):
        orchestrator = {"model-routing": "dynamic"}
        if scope == "provider":
            orchestrator = {"provider-overrides": {"Opencode": {"model-routing": "dynamic"}}}
        errors = _errors(_config(orchestrator=orchestrator))
        assert errors, f"{scope}: `model-routing: dynamic` must be rejected"
        messages = " ".join(e.message for e in errors)
        assert "dynamic" in messages, messages
        assert "orchestrator-decides" in messages, messages


def test_orchestrator_provider_override_rejects_unknown_key():
    errors = _errors(
        _config(orchestrator={"provider-overrides": {"Opencode": {"bogus": 1}}})
    )
    assert errors, "provider-overrides must keep additionalProperties: false"


def test_orchestrator_model_routing_absence_is_valid():
    assert _errors(_config()) == []
