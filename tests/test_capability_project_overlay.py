"""Project opt-in capability overlay (issue #1700).

Consumer projects cannot edit the framework's read-only
``config/provider-capabilities.yaml``. They enable the allow-listed opt-in
flags through ``provider-options.<Provider>.capabilities`` in the project
config instead:

1. only flags named in the explicit ``opt_in_capabilities`` allowlist in
   ``config/provider-capabilities.yaml`` are overridable; factual keys
   (``route_intent_tool``, ``supports-permission-deny``, ``runtime_gate``,
   ``*_verified_state``, ...) stay untouched;
2. the overlay resolves in one place (``load_provider_capabilities``) and is
   registered by config loading / ``load_providers_config`` so every consumer
   that only passes the framework root sees the same effective view (snapshot
   replaced on reload, cleared explicitly or by a config without options,
   returned dicts are isolated copies);
3. unknown ``provider-options.<P>`` keys (validated per provider) and invalid
   overlay entries warn instead of being silently ignored;
4. the project-config schema models the ``capabilities`` map for all
   registered providers.

Run: python3 -m pytest tests/test_capability_project_overlay.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import providers  # noqa: E402
from lib.config import load_config  # noqa: E402

_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


@pytest.fixture(autouse=True)
def _reset_active_project_config():
    providers.clear_active_project_config()
    yield
    providers.clear_active_project_config()


def _base() -> dict:
    return providers.load_provider_capabilities(_REPO_ROOT)


# --- allowlist ---------------------------------------------------------------


def test_allowlist_contains_opt_in_flags_and_excludes_factual_keys():
    allow = providers.opt_in_capability_flags(_REPO_ROOT)
    for flag in (
        "hermes-plugin-export",
        "hermes-plugin-skills",
        "opencode-agent-hidden",
        "subagent-max-turns",
        "antigravity-plugin-export",
        "hook-stop",
        "hook-exec-args-form",
    ):
        assert flag in allow, flag
    for factual in (
        "route_intent_tool",
        "supports-permission-deny",
        "runtime_gate",
        "runtime_model_override",
        "surface_verified_state",
        "topology_verified_state",
        "subagent-shell-verified-state",
        "dispatch_signature_verified_state",
        "commands",
        "hooks",
        "skills",
        "roster_in_harness",
        "agents_md_visible_to_subagents",
    ):
        assert factual not in allow, factual
    # Every allow-listed key must be a bool false in the base registry.
    base = _base()
    for flag in allow:
        declared = [
            entry[flag]
            for entry in base.values()
            if isinstance(entry, dict) and flag in entry
        ]
        assert declared and all(value is False for value in declared), flag


def test_explicit_allowlist_metadata_is_authoritative(tmp_path):
    """The allowlist comes from the YAML metadata, not a value heuristic."""
    yaml_path = tmp_path / "config" / "provider-capabilities.yaml"
    yaml_path.parent.mkdir(parents=True)
    yaml_path.write_text(
        "capabilities:\n"
        "  P:\n"
        "    route_intent_tool: false\n"
        "    hook-stop: false\n",
        encoding="utf-8",
    )
    # Missing metadata fails closed: no flag is overridable.
    assert providers.opt_in_capability_flags(tmp_path) == frozenset()
    project = {
        "provider-options": {"P": {"capabilities": {"route_intent_tool": True}}}
    }
    assert providers.load_provider_capabilities(tmp_path, project)["P"]["route_intent_tool"] is False
    assert any(
        "route_intent_tool" in w and "not an opt-in capability flag" in w
        for w in providers.provider_option_warnings(tmp_path, project)
    )
    # Explicit metadata admits only the named flag.
    yaml_path.write_text(
        "opt_in_capabilities:\n"
        "  - hook-stop\n"
        "capabilities:\n"
        "  P:\n"
        "    route_intent_tool: false\n"
        "    hook-stop: false\n",
        encoding="utf-8",
    )
    assert providers.opt_in_capability_flags(tmp_path) == frozenset({"hook-stop"})
    effective = providers.load_provider_capabilities(
        tmp_path,
        {"provider-options": {"P": {"capabilities": {"hook-stop": True, "route_intent_tool": True}}}},
    )
    assert effective["P"]["hook-stop"] is True
    assert effective["P"]["route_intent_tool"] is False


# --- overlay resolution ------------------------------------------------------


def test_overlay_enables_allowlisted_flags_without_mutating_registry():
    project = {
        "provider-options": {
            "Hermes": {
                "capabilities": {
                    "hermes-plugin-export": True,
                    "hermes-plugin-skills": True,
                }
            },
            "Opencode": {"capabilities": {"opencode-agent-hidden": True}},
        }
    }
    effective = providers.load_provider_capabilities(_REPO_ROOT, project)
    assert effective["Hermes"]["hermes-plugin-export"] is True
    assert effective["Hermes"]["hermes-plugin-skills"] is True
    assert effective["Opencode"]["opencode-agent-hidden"] is True
    assert effective["Opencode"]["opencode-agent-color"] is False
    # The base view stays untouched (isolated copy).
    base = _base()
    assert base["Hermes"]["hermes-plugin-export"] is False
    assert base["Opencode"]["opencode-agent-hidden"] is False


def test_overlay_ignores_factual_and_invalid_values_with_warnings():
    project = {
        "provider-options": {
            "Hermes": {
                "capabilities": {
                    "hermes-plugin-export": True,
                    "hermes-plugin-mcp": "true",   # non-bool -> ignored
                    "runtime_gate": "hook",         # factual -> non-overridable
                    "surface_verified_state": {},   # factual -> non-overridable
                    "bogus-flag": True,             # unknown -> ignored
                }
            }
        }
    }
    effective = providers.load_provider_capabilities(_REPO_ROOT, project)
    assert effective["Hermes"]["hermes-plugin-export"] is True
    assert effective["Hermes"]["hermes-plugin-mcp"] is False
    base = _base()
    assert effective["Hermes"]["runtime_gate"] == base["Hermes"]["runtime_gate"]
    assert effective["Hermes"]["surface_verified_state"] == base["Hermes"]["surface_verified_state"]
    assert "bogus-flag" not in effective["Hermes"]

    warnings = providers.provider_option_warnings(_REPO_ROOT, project)
    joined = "\n".join(warnings)
    assert "runtime_gate" in joined and "not an opt-in capability flag" in joined
    assert "surface_verified_state" in joined
    assert "bogus-flag" in joined
    assert "must be a boolean" in joined


def test_overlay_cannot_override_route_intent_tool_or_supports_permission_deny():
    project = {
        "provider-options": {
            "Hermes": {
                "capabilities": {
                    "route_intent_tool": True,
                    "supports-permission-deny": True,
                    "runtime_gate": "hook",
                    "hermes-plugin-export": True,
                }
            }
        }
    }
    effective = providers.load_provider_capabilities(_REPO_ROOT, project)
    base = _base()
    assert effective["Hermes"]["route_intent_tool"] is False
    assert effective["Hermes"]["supports-permission-deny"] is False
    assert effective["Hermes"]["runtime_gate"] == base["Hermes"]["runtime_gate"]
    assert effective["Hermes"]["hermes-plugin-export"] is True
    joined = "\n".join(providers.provider_option_warnings(_REPO_ROOT, project))
    for key in ("route_intent_tool", "supports-permission-deny", "runtime_gate"):
        assert key in joined and "not an opt-in capability flag" in joined


def test_overlay_explicit_false_is_accepted_noop():
    project = {"provider-options": {"Hermes": {"capabilities": {"hermes-plugin-export": False}}}}
    assert providers.load_provider_capabilities(_REPO_ROOT, project)["Hermes"]["hermes-plugin-export"] is False


def test_absent_or_empty_overlay_is_byte_identical_base():
    base = _base()
    assert providers.load_provider_capabilities(_REPO_ROOT, {}) == base
    assert providers.load_provider_capabilities(_REPO_ROOT, {"provider-options": {}}) == base
    assert providers.load_provider_capabilities(
        _REPO_ROOT, {"provider-options": {"Hermes": {}}}
    ) == base


# --- one effective view across consumers -------------------------------------


def test_load_providers_config_registers_overlay_for_root_only_consumers():
    project = {
        "provider-options": {
            "Hermes": {"capabilities": {"hermes-plugin-export": True}}
        }
    }
    providers.load_providers_config(_REPO_ROOT, project)
    assert providers.load_provider_capabilities(_REPO_ROOT)["Hermes"]["hermes-plugin-export"] is True
    # A config without provider-options clears the snapshot again.
    providers.load_providers_config(_REPO_ROOT, {})
    assert providers.load_provider_capabilities(_REPO_ROOT)["Hermes"]["hermes-plugin-export"] is False


def test_config_load_registers_overlay_and_warns_on_unknown_option(tmp_path, capsys):
    config_path = tmp_path / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        "project:\n"
        "  name: overlay\n"
        "  prefix: ov\n"
        "  short: overlay\n"
        "ai-providers:\n"
        "- Hermes\n"
        "provider-options:\n"
        "  Hermes:\n"
        "    hermes-plugin-export: true\n"
        "    capabilities:\n"
        "      hermes-plugin-export: true\n",
        encoding="utf-8",
    )
    load_config(config_path)
    stderr = capsys.readouterr().err
    assert "WARNING" in stderr
    assert "provider-options.Hermes.hermes-plugin-export" in stderr
    assert "capabilities.hermes-plugin-export" in stderr
    # Config loading registered the overlay: root-only consumers see it.
    assert providers.load_provider_capabilities(_REPO_ROOT)["Hermes"]["hermes-plugin-export"] is True


def test_provider_option_warnings_empty_for_known_project_options():
    assert providers.provider_option_warnings(
        _REPO_ROOT,
        {"provider-options": {"Opencode": {"surface-version": "v2"}}},
    ) == []


def test_provider_option_warnings_are_validated_per_provider():
    warnings = providers.provider_option_warnings(
        _REPO_ROOT,
        {"provider-options": {"Hermes": {"surface-version": "v2"}}},
    )
    assert any(
        "provider-options.Hermes.surface-version" in w and "unknown provider option" in w
        for w in warnings
    ), warnings
    # A key valid only for Continue is unknown for Opencode.
    warnings = providers.provider_option_warnings(
        _REPO_ROOT,
        {"provider-options": {"Opencode": {"prompt-mode": "slim"}}},
    )
    assert any("provider-options.Opencode.prompt-mode" in w for w in warnings), warnings


def test_provider_option_warnings_report_unknown_provider_names():
    warnings = providers.provider_option_warnings(
        _REPO_ROOT,
        {"provider-options": {"NoSuchProvider": {"capabilities": {"hook-stop": True}}}},
    )
    assert any(
        "provider-options.NoSuchProvider" in w and "unknown provider" in w
        for w in warnings
    ), warnings


def test_unmodeled_provider_invalid_capability_types_warn_and_are_ignored():
    project = {
        "provider-options": {
            "Hermes": {
                "capabilities": {
                    "hermes-plugin-export": "true",
                    "hook-stop": 1,
                }
            }
        }
    }
    effective = providers.load_provider_capabilities(_REPO_ROOT, project)
    assert effective["Hermes"]["hermes-plugin-export"] is False
    assert effective["Hermes"]["hook-stop"] is False
    joined = "\n".join(providers.provider_option_warnings(_REPO_ROOT, project))
    assert "provider-options.Hermes.capabilities.hermes-plugin-export" in joined
    assert "must be a boolean" in joined
    assert "provider-options.Hermes.capabilities.hook-stop" in joined


def test_provider_option_non_mapping_block_warns():
    warnings = providers.provider_option_warnings(
        _REPO_ROOT, {"provider-options": {"Hermes": "yes"}}
    )
    assert any(
        "provider-options.Hermes" in w and "must be a mapping" in w for w in warnings
    ), warnings


def test_active_snapshot_is_replaced_on_reload_and_cleared_explicitly():
    first = {"provider-options": {"Hermes": {"capabilities": {"hermes-plugin-export": True}}}}
    second = {"provider-options": {"Opencode": {"capabilities": {"opencode-agent-hidden": True}}}}
    providers.set_active_project_config(_REPO_ROOT, first)
    assert providers.load_provider_capabilities(_REPO_ROOT)["Hermes"]["hermes-plugin-export"] is True
    providers.set_active_project_config(_REPO_ROOT, second)
    effective = providers.load_provider_capabilities(_REPO_ROOT)
    assert effective["Hermes"]["hermes-plugin-export"] is False
    assert effective["Opencode"]["opencode-agent-hidden"] is True
    providers.clear_active_project_config(_REPO_ROOT)
    assert providers.load_provider_capabilities(_REPO_ROOT) == _base()


def test_returned_capabilities_are_isolated_copies():
    project = {
        "provider-options": {
            "Hermes": {"capabilities": {"hermes-plugin-export": True}}
        }
    }
    providers.set_active_project_config(_REPO_ROOT, project)
    # Mutating the project dict after registration has no effect.
    project["provider-options"]["Hermes"]["capabilities"]["hermes-plugin-export"] = False
    first = providers.load_provider_capabilities(_REPO_ROOT)
    assert first["Hermes"]["hermes-plugin-export"] is True
    # Mutating the returned dict must not leak into the snapshot or base cache.
    first["Hermes"]["hermes-plugin-export"] = False
    first["Hermes"]["runtime_gate"] = "forged"
    second = providers.load_provider_capabilities(_REPO_ROOT)
    assert second["Hermes"]["hermes-plugin-export"] is True
    assert second["Hermes"]["runtime_gate"] != "forged"
    providers.clear_active_project_config(_REPO_ROOT)
    assert _base()["Hermes"]["hermes-plugin-export"] is False


# --- schema ------------------------------------------------------------------


jsonschema = pytest.importorskip("jsonschema")

_MODELLED = (
    "Claude", "Gemini", "Continue", "Opencode", "Mammouth",
    "Copilot", "Codex", "ZCode", "KimiCode", "Hermes",
)


def _schema() -> dict:
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def test_schema_models_capabilities_overlay_as_boolean_map():
    props = _schema()["properties"]["provider-options"]["properties"]
    for provider in _MODELLED:
        block = props[provider]
        assert block["additionalProperties"] is False, provider
        caps = block["properties"]["capabilities"]
        assert caps["type"] == "object", provider
        assert caps["additionalProperties"] == {"type": "boolean"}, provider


def test_schema_covers_every_registered_provider():
    registered = providers.registered_provider_names(_REPO_ROOT)
    props = _schema()["properties"]["provider-options"]["properties"]
    for provider in registered:
        assert provider in props, provider
        assert "capabilities" in props[provider]["properties"], provider


def test_schema_accepts_boolean_overlay_and_rejects_non_boolean():
    schema = _schema()
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Hermes"],
    }
    jsonschema.validate(
        {**base, "provider-options": {
            "Hermes": {"capabilities": {"hermes-plugin-export": True}},
            "Claude": {"capabilities": {"hook-stop": False}},
        }},
        schema,
    )
    for provider in _MODELLED:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(
                {**base, "provider-options": {
                    provider: {"capabilities": {"hermes-plugin-export": "true"}}
                }},
                schema,
            )
