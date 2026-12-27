"""Schema contract tests for local model routing keys (PLAN task-3).

SPEC-local-model-routing IC-2, AC 51 / AC 57 / AC 63 / AC 67 / AC 81.

Pins the declarative contract in ``config/project-config.schema.json`` and
``schemas/provider-entry.schema.json`` (D1-D11):
- local routing flags and the provider-only ``local-workers`` switch
- ``local-delegation`` shape (D3, D9 ``on-zero-write``, D10
  ``runtime-instructions`` default ``true``) in global and provider scope
- ``orchestrator.delegation`` limits (D5 thresholds, D9 ``local-max-files`` 1,
  D11 ``spawn-limits`` global 9-class object with ``int >= 1 | null``)
- optional ``local-models`` on a provider registry entry

Runtime defaults live in ``scripts/lib/config.py``; the schema ``default``
annotations here are documentary and pinned so they cannot drift silently.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PROJECT_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"
_PROVIDER_ENTRY_SCHEMA_PATH = _REPO_ROOT / "schemas" / "provider-entry.schema.json"

_SPAWN_CLASSES = (
    "local",
    "free",
    "preferred",
    "nano",
    "fast",
    "balanced",
    "powerful",
    "max",
    "ultra",
)

_SPAWN_DEFAULTS = {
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

_LOCAL_DELEGATION_KEYS = {
    "mode",
    "allowed-roles",
    "max-task-size",
    "on-zero-write",
    "runtime-instructions",
}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _project_schema() -> dict:
    return _load(_PROJECT_SCHEMA_PATH)


def _validator() -> "jsonschema.Draft7Validator":
    return jsonschema.Draft7Validator(_project_schema())


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _errors(config: dict) -> list:
    return sorted(_validator().iter_errors(config), key=lambda e: list(e.path))


def _orch_props() -> dict:
    return _project_schema()["properties"]["orchestrator"]["properties"]


def _provider_props() -> dict:
    return _orch_props()["provider-overrides"]["additionalProperties"]["properties"]


def _assert_local_delegation_shape(schema: dict) -> None:
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    props = schema["properties"]
    assert set(props) == _LOCAL_DELEGATION_KEYS
    assert props["mode"]["enum"] == ["off", "allowlist", "all-workers"]
    assert props["mode"]["default"] == "off"
    assert props["allowed-roles"]["type"] == "array"
    assert props["allowed-roles"]["items"]["type"] == "string"
    assert props["allowed-roles"]["items"]["minLength"] == 1
    assert props["allowed-roles"]["uniqueItems"] is True
    assert props["allowed-roles"]["default"] == []
    assert props["max-task-size"]["enum"] == ["S", "M", None]
    assert props["max-task-size"]["default"] is None
    assert props["on-zero-write"]["enum"] == ["block", "escalate"]
    assert props["on-zero-write"]["default"] == "block"
    assert props["runtime-instructions"]["type"] == "boolean"
    assert props["runtime-instructions"]["default"] is True


# --- local routing keys -----------------------------------------------------


def test_task_3_schema_keys():
    orch = _orch_props()

    # Global local routing flags (D1/D3).
    for flag in ("ignore-local", "allow-local-for-security"):
        assert orch[flag]["type"] == "boolean"
        assert orch[flag]["default"] is False

    # Global local-delegation shape incl. D9 on-zero-write and D10 switch.
    _assert_local_delegation_shape(orch["local-delegation"])

    # local-workers is provider-only; it must not exist in global scope.
    assert "local-workers" not in orch

    provider = _provider_props()
    for flag in ("ignore-local", "allow-local-for-security"):
        assert provider[flag]["type"] == "boolean"
    assert provider["local-workers"]["type"] == "boolean"
    assert provider["local-workers"]["default"] is False

    # Provider collector mirrors free-models entry shape (D2).
    assert provider["local-models"]["type"] == "array"
    assert provider["local-models"]["items"] == provider["free-models"]["items"]

    # Provider local-delegation has the same shape incl. D10 default true.
    _assert_local_delegation_shape(provider["local-delegation"])

    # A full local block validates cleanly.
    full = _config(
        orchestrator={
            "ignore-local": True,
            "allow-local-for-security": True,
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer", "tester"],
                "max-task-size": "M",
                "on-zero-write": "escalate",
                "runtime-instructions": False,
            },
            "provider-overrides": {
                "Opencode": {
                    "ignore-local": False,
                    "allow-local-for-security": True,
                    "local-models": [
                        "local/qwen",
                        {"model": "local/llama", "best_for": "Docs"},
                    ],
                    "local-workers": True,
                    "local-delegation": {
                        "mode": "all-workers",
                        "allowed-roles": [],
                        "max-task-size": None,
                        "on-zero-write": "block",
                        "runtime-instructions": True,
                    },
                }
            },
        }
    )
    errors = _errors(full)
    assert errors == [], "\n".join(f"{list(e.path)}: {e.message}" for e in errors)


@pytest.mark.parametrize(
    "local_delegation",
    [
        {"unknown": True},
        {"mode": "dynamic"},
        {"max-task-size": "L"},
        {"on-zero-write": "retry"},
        {"runtime-instructions": "false"},
        {"runtime-instructions": 1},
        {"runtime-instructions": None},
        {"allowed-roles": ["a", "a"]},
        {"allowed-roles": [1]},
        {"allowed-roles": [""]},
        {"allowed-roles": "developer"},
        "not-an-object",
    ],
)
def test_task_3_local_delegation_rejects_invalid_global(local_delegation):
    config = _config(orchestrator={"local-delegation": local_delegation})
    assert _errors(config), f"expected schema rejection for {local_delegation!r}"


@pytest.mark.parametrize(
    "local_delegation",
    [
        {"unknown": True},
        {"mode": "dynamic"},
        {"on-zero-write": "retry"},
        {"runtime-instructions": "true"},
        {"runtime-instructions": None},
        "not-an-object",
    ],
)
def test_task_3_local_delegation_rejects_invalid_provider(local_delegation):
    config = _config(
        orchestrator={"provider-overrides": {"Opencode": {"local-delegation": local_delegation}}}
    )
    assert _errors(config), f"expected schema rejection for {local_delegation!r}"


def test_task_3_provider_local_models_constraints():
    provider = _provider_props()
    choice_items = provider["local-models"]["items"]["oneOf"]
    assert len(choice_items) == 2
    assert any(item.get("type") == "string" for item in choice_items)
    object_choice = next(item for item in choice_items if item.get("type") == "object")
    assert object_choice["required"] == ["model"]
    assert object_choice["additionalProperties"] is False
    assert object_choice["properties"]["best_for"]["maxLength"] == 120

    ok = _config(
        orchestrator={
            "provider-overrides": {
                "Claude": {"local-models": ["local/a", {"model": "local/b", "best_for": "Docs"}]}
            }
        }
    )
    assert _errors(ok) == []

    too_long = _config(
        orchestrator={
            "provider-overrides": {
                "Claude": {"local-models": [{"model": "local/b", "best_for": "x" * 121}]}
            }
        }
    )
    assert _errors(too_long)

    unknown_key = _config(
        orchestrator={
            "provider-overrides": {
                "Claude": {"local-models": [{"model": "local/b", "typo": 1}]}
            }
        }
    )
    assert _errors(unknown_key)


# --- delegation limits (D5/D9) ---------------------------------------------


def test_task_3_delegation_limits_schema():
    delegation = _orch_props()["delegation"]
    assert delegation["type"] == "object"
    assert delegation["additionalProperties"] is False
    props = delegation["properties"]
    assert "max_depth" in props  # existing key preserved
    for key in ("task-sizes", "max-files-per-dispatch", "local-max-files", "spawn-limits"):
        assert key in props, key

    task_sizes = props["task-sizes"]
    assert task_sizes["type"] == "object"
    assert task_sizes["additionalProperties"] is False
    assert set(task_sizes["properties"]) == {"S", "M", "L", "XL"}
    for cls, default in (("S", 2), ("M", 8), ("L", 20)):
        prop = task_sizes["properties"][cls]
        assert prop["type"] == "integer"
        assert prop["minimum"] == 1
        assert prop["default"] == default
    xl = task_sizes["properties"]["XL"]
    assert xl["type"] == ["integer", "null"]
    assert xl["minimum"] == 1
    assert xl["default"] is None

    max_files = props["max-files-per-dispatch"]
    assert max_files["type"] == ["integer", "null"]
    assert max_files["minimum"] == 1
    assert max_files["default"] is None

    local_max_files = props["local-max-files"]
    assert local_max_files["type"] == "integer"
    assert local_max_files["minimum"] == 1
    assert local_max_files["default"] == 1

    # Accept defaults, custom thresholds and explicit nulls.
    accepted = _config(
        orchestrator={
            "delegation": {
                "task-sizes": {"S": 2, "M": 8, "L": 20, "XL": None},
                "max-files-per-dispatch": None,
                "local-max-files": 2,
            }
        }
    )
    assert _errors(accepted) == []
    accepted_custom = _config(
        orchestrator={
            "delegation": {
                "task-sizes": {"S": 1, "M": 3, "L": 10, "XL": 30},
                "max-files-per-dispatch": 5,
                "local-max-files": 1,
            }
        }
    )
    assert _errors(accepted_custom) == []


@pytest.mark.parametrize(
    "delegation",
    [
        {"task-sizes": {"S": 0, "M": 8, "L": 20, "XL": None}},
        {"task-sizes": {"S": 2, "M": 8, "L": 20, "XL": 0}},
        {"task-sizes": {"S": "2", "M": 8, "L": 20, "XL": None}},
        {"task-sizes": {"S": True, "M": 8, "L": 20, "XL": None}},
        {"task-sizes": {"S": 2, "M": 8, "L": 20, "XL": None, "XXL": 40}},
        {"task-sizes": "not-an-object"},
        {"max-files-per-dispatch": 0},
        {"max-files-per-dispatch": "2"},
        {"max-files-per-dispatch": True},
        {"local-max-files": 0},
        {"local-max-files": None},
        {"local-max-files": "1"},
        {"local-max-files": True},
    ],
)
def test_task_3_delegation_limits_rejects_invalid(delegation):
    config = _config(orchestrator={"delegation": delegation})
    assert _errors(config), f"expected schema rejection for {delegation!r}"


# --- D11 spawn limits -------------------------------------------------------


def test_task_3_spawn_limits_schema():
    delegation = _orch_props()["delegation"]
    limits = delegation["properties"]["spawn-limits"]
    assert limits["type"] == "object"
    assert limits["additionalProperties"] is False
    assert set(limits["properties"]) == set(_SPAWN_CLASSES)

    description = limits.get("description", "")
    assert "null" in description.lower()
    assert "default" in description.lower()
    assert "max-parallel-agents" in description

    for cls in _SPAWN_CLASSES:
        cls_schema = limits["properties"][cls]
        assert cls_schema["type"] == "object"
        assert cls_schema["additionalProperties"] is False
        assert set(cls_schema["properties"]) == {"max-parallel", "max-total"}
        for key in ("max-parallel", "max-total"):
            prop = cls_schema["properties"][key]
            assert prop["type"] == ["integer", "null"], (cls, key)
            assert prop["minimum"] == 1, (cls, key)
            assert prop["default"] == _SPAWN_DEFAULTS[cls][key], (cls, key)
            prop_description = prop.get("description", "").lower()
            assert "default" in prop_description, (cls, key)
            assert "null" in prop_description, (cls, key)
            if key == "max-total":
                assert "unlimited" in prop_description, (cls, key)
            else:
                assert "max-parallel-agents" in prop_description, (cls, key)

    # Global-only: provider-overrides must not define delegation/spawn-limits.
    provider = _provider_props()
    assert "spawn-limits" not in provider
    assert "delegation" not in provider

    # Top-level max-parallel-agents schema stays unchanged (Audit N-26).
    top = _project_schema()["properties"]["max-parallel-agents"]
    assert top["type"] == "integer"
    assert top["minimum"] == 1
    assert top["maximum"] == 5
    assert top["default"] == 2


def test_task_3_spawn_limits_accepts_partial_and_explicit_null():
    partial = _config(
        orchestrator={
            "delegation": {
                "spawn-limits": {
                    "local": {"max-parallel": None, "max-total": 2},
                    "ultra": {"max-parallel": 5},
                    "free": {"max-total": None},
                    "balanced": {},
                }
            }
        }
    )
    errors = _errors(partial)
    assert errors == [], "\n".join(f"{list(e.path)}: {e.message}" for e in errors)

    explicit_null = _config(
        orchestrator={
            "delegation": {
                "spawn-limits": {
                    "local": {"max-parallel": None, "max-total": None},
                    "max": {"max-parallel": 1, "max-total": None},
                }
            }
        }
    )
    assert _errors(explicit_null) == []

    # Empty spawn-limits block is valid (all classes fall back to defaults).
    assert _errors(_config(orchestrator={"delegation": {"spawn-limits": {}}})) == []


@pytest.mark.parametrize(
    "limits",
    [
        {"bogus": {}},
        {"local": {"bogus": 1}},
        {"local": {"max-parallel": 0}},
        {"local": {"max-parallel": -1}},
        {"local": {"max-parallel": "unlimited"}},
        {"local": {"max-parallel": "null"}},
        {"local": {"max-parallel": True}},
        {"local": {"max-parallel": []}},
        {"local": {"max-parallel": {}}},
        {"local": {"max-total": 0}},
        {"local": {"max-total": "unlimited"}},
        {"local": {"max-total": True}},
        {"local": {"max-total": []}},
        {"local": 3},
        "not-an-object",
    ],
)
def test_task_3_spawn_limits_rejects_invalid(limits):
    config = _config(orchestrator={"delegation": {"spawn-limits": limits}})
    assert _errors(config), f"expected schema rejection for {limits!r}"


def test_task_3_spawn_limits_rejected_in_provider_scope():
    config = _config(
        orchestrator={
            "provider-overrides": {
                "Opencode": {
                    "delegation": {"spawn-limits": {"local": {"max-total": 2}}}
                }
            }
        }
    )
    assert _errors(config)
    config_direct = _config(
        orchestrator={
            "provider-overrides": {
                "Opencode": {"spawn-limits": {"local": {"max-total": 2}}}
            }
        }
    )
    assert _errors(config_direct)


# --- provider registry entry schema -----------------------------------------


def test_task_3_provider_entry_local_models():
    schema = _load(_PROVIDER_ENTRY_SCHEMA_PATH)
    entry_props = schema["definitions"]["providerEntry"]["properties"]

    assert entry_props["local-models"] == {"$ref": "#/definitions/modelChoiceList"}
    assert "modelChoiceList" in schema["definitions"]
    assert "modelChoice" in schema["definitions"]

    base_entry = {"agents_dir": ".acme/agents", "context_file": "ACME.md"}
    validator = jsonschema.Draft7Validator(schema)

    valid = {
        "Acme": {
            **base_entry,
            "local-models": [
                "local/qwen",
                {"model": "local/llama", "best_for": "Docs"},
            ],
        }
    }
    errors = list(validator.iter_errors(valid))
    assert errors == [], "\n".join(f"{list(e.path)}: {e.message}" for e in errors)

    # Without local-models the entry stays valid (optional key).
    assert list(validator.iter_errors({"Acme": base_entry})) == []

    too_long = {
        "Acme": {
            **base_entry,
            "local-models": [{"model": "local/llama", "best_for": "x" * 121}],
        }
    }
    assert list(validator.iter_errors(too_long))

    unknown_key = {
        "Acme": {
            **base_entry,
            "local-models": [{"model": "local/llama", "typo": 1}],
        }
    }
    assert list(validator.iter_errors(unknown_key))
