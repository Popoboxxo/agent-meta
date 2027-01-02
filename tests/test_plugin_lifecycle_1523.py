"""Issue #1523 P0a — plugin-lifecycle schema, project-overlay allowlist, profile
validation and the lifecycle role's model tier.

Scope under test (P0a only: no profiles resolver, no provisioning):

* a project may activate plugins (``enabled``/``params``/``version``/
  ``secrets-ref``/``description``) but never supply the installer surface;
* project catalog overlays (file + inline) are rejected with
  ``PLUGIN_OVERRIDE_FORBIDDEN`` instead of being merged;
* framework ``lifecycle:`` blocks are validated (allowed keys, types, enums);
* ``plugins-profile`` is validated and has **no** silent default;
* the lifecycle role is registered with the ``fast`` model tier.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.io import SyncError  # noqa: E402
from lib.plugin_lifecycle import (  # noqa: E402
    ACTIVATION_ALLOWED_KEYS,
    CATALOG_OVERRIDE_FORBIDDEN_KEYS,
    LIFECYCLE_ADAPTERS,
    PLUGIN_LIFECYCLE_ROLE,
    PLUGIN_LIFECYCLE_ROLE_TIER,
    PLUGIN_PROFILE_IDS,
    validate_activation_overlay,
    validate_catalog_lifecycle,
    validate_catalog_overrides,
    validate_plugins_profile,
)
from lib.plugins import load_plugin_catalog, resolve_active_external_tools  # noqa: E402

_SCHEMA = json.loads((REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _framework_catalog(root: Path, plugins: dict) -> Path:
    _write(root / "config" / "plugin-catalog.yaml", {"version": "1.0.0", "plugins": plugins})
    return root


def _role_defaults() -> dict:
    return yaml.safe_load((REPO_ROOT / "config" / "role-defaults.yaml").read_text(encoding="utf-8"))


def _valid_lifecycle() -> dict:
    """A honcho-like multi-component lifecycle block (issue #1523 §11e.1)."""
    return {
        "mode": "managed",
        "trust": "verified",
        "scope": "user",
        "adapter": "docker-compose",
        "version": "0.9.2",
        "source": "github:plastic-labs/honcho",
        "checksum": "sha256:" + "0" * 64,
        "backup-before-upgrade": True,
        "migration-check": True,
        "install": {
            "adapter": "docker-compose",
            "package": "honcho",
            "version": "0.9.2",
            "argv": ["docker", "compose", "pull"],
        },
        "init": {
            "adapter": "exec",
            "argv": ["hermes", "honcho", "setup", "--non-interactive"],
            "scope": "user",
            "fingerprint": ["~/.hermes/honcho.json"],
            "idempotent": True,
        },
        "verify": {"adapter": "exec", "argv": ["honcho", "--version"], "timeout": 30},
        "health": {"adapter": "honcho-roundtrip", "timeout": 30},
        "requires": ["postgres", "pgvector"],
        "stack": [
            {
                "id": "server",
                "adapter": "docker-compose",
                "compose": "deploy/honcho/compose.yaml",
                "image": "ghcr.io/plastic-labs/honcho:0.9.2",
                "requires": ["postgres", "pgvector"],
                "backup-before-upgrade": True,
                "health": {"adapter": "honcho-roundtrip", "timeout": 30},
            },
            {
                "id": "client",
                "adapter": "agent-plugin",
                "package": "honcho-ai",
                "version": "2.5.0",
                "config": "honcho.json",
            },
            {"id": "mcp", "adapter": "none", "connection-ref": "honcho"},
        ],
    }


# ---------------------------------------------------------------------------
# plugins-profile: known values, unknown rejected, no silent default
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", PLUGIN_PROFILE_IDS)
def test_known_profiles_are_accepted(profile):
    assert validate_plugins_profile({"plugins-profile": profile}) == profile


def test_absent_profile_is_not_replaced_by_a_default():
    """No silent fallback: absence means today's behaviour, not 'standard'."""
    assert validate_plugins_profile({}) is None
    assert validate_plugins_profile(None) is None


def test_unknown_profile_is_rejected_with_the_valid_list():
    with pytest.raises(SyncError) as exc:
        validate_plugins_profile({"plugins-profile": "turbo"})
    message = str(exc.value)
    assert message.startswith("PLUGIN_PROFILE_UNKNOWN:")
    assert "turbo" in message
    for valid in PLUGIN_PROFILE_IDS:
        assert valid in message


@pytest.mark.parametrize("value", [1, True, "", "  ", ["standard"]])
def test_profile_type_errors_are_rejected(value):
    with pytest.raises(SyncError) as exc:
        validate_plugins_profile({"plugins-profile": value})
    assert str(exc.value).startswith("PLUGIN_PROFILE_INVALID:")


# ---------------------------------------------------------------------------
# Project activation overlay: allowed keys, forbidden installer surface
# ---------------------------------------------------------------------------

def test_valid_activation_overlay_is_accepted():
    validate_activation_overlay({
        "plugins": {
            "serena": {
                "enabled": True,
                "params": {"workspace": "demo"},
                "version": "0.1.4",
                "secrets-ref": "SERENA_TOKEN",
                "description": "code intelligence",
            },
            "graphify": {"enabled": False},
        }
    })


def test_activation_list_shorthand_is_accepted():
    validate_activation_overlay({"plugins": ["graphify", "serena"]})


@pytest.mark.parametrize("key", sorted(CATALOG_OVERRIDE_FORBIDDEN_KEYS | {
    "connection", "tools", "hooks", "permitted-injections", "kind"}))
def test_activation_overlay_rejects_every_non_activation_key(key):
    with pytest.raises(SyncError) as exc:
        validate_activation_overlay({"plugins": {"serena": {"enabled": True, key: {}}}})
    message = str(exc.value)
    assert message.startswith("PLUGIN_OVERRIDE_FORBIDDEN:")
    assert key in message
    assert "allowed" in message


@pytest.mark.parametrize("entry", [{"enabled": "yes"}, {"params": []},
                                   {"version": 3}, {"secrets-ref": ""},
                                   {"description": 1}])
def test_activation_overlay_value_types_are_checked(entry):
    with pytest.raises(SyncError) as exc:
        validate_activation_overlay({"plugins": {"serena": entry}})
    assert str(exc.value).startswith("PLUGIN_OVERRIDE_FORBIDDEN:")


def test_activation_overlay_rejects_non_mapping_entry():
    with pytest.raises(SyncError) as exc:
        validate_activation_overlay({"plugins": {"serena": "enabled"}})
    assert str(exc.value).startswith("PLUGIN_OVERRIDE_FORBIDDEN:")


# ---------------------------------------------------------------------------
# Project catalog overlays: rejected, never silently merged
# ---------------------------------------------------------------------------

def test_project_catalog_file_may_not_set_lifecycle(tmp_path):
    meta = _framework_catalog(tmp_path / "agent-meta", {
        "serena": {"kind": "mcp-server", "enabled-by-default": False,
                   "description": "framework"},
    })
    project = tmp_path / "project"
    _write(project / ".meta-config" / "plugin-catalog.yaml", {
        "plugins": {"serena": {"lifecycle": {"mode": "managed"}}},
    })

    with pytest.raises(SyncError) as exc:
        load_plugin_catalog(agent_meta_root=meta, project_root=project, config={})
    assert str(exc.value).startswith("PLUGIN_OVERRIDE_FORBIDDEN:")
    assert "lifecycle" in str(exc.value)


@pytest.mark.parametrize("key", sorted(CATALOG_OVERRIDE_FORBIDDEN_KEYS))
def test_inline_catalog_override_may_not_set_installer_keys(key):
    with pytest.raises(SyncError) as exc:
        validate_catalog_overrides(
            {"serena": {key: {"adapter": "uv-tool"}}}, source="inline",
            framework_ids=frozenset())
    assert str(exc.value).startswith("PLUGIN_OVERRIDE_FORBIDDEN:")
    assert key in str(exc.value)


def test_inline_catalog_override_rejects_lifecycle_through_loader(tmp_path):
    meta = _framework_catalog(tmp_path / "agent-meta", {
        "honcho": {"kind": "mcp-server", "enabled-by-default": False},
    })
    config = {"plugin-catalog": {"honcho": {"uninstall": {"argv": ["rm"]}}}}
    with pytest.raises(SyncError) as exc:
        load_plugin_catalog(agent_meta_root=meta, config=config)
    assert str(exc.value).startswith("PLUGIN_OVERRIDE_FORBIDDEN:")


def test_valid_overlay_still_merges_with_precedence(tmp_path):
    """Bestandsschutz: legitimate overrides keep today's three-layer precedence."""
    meta = _framework_catalog(tmp_path / "agent-meta", {
        "graphify": {"kind": "cli-tool", "description": "framework",
                     "enabled-by-default": False},
    })
    project = tmp_path / "project"
    _write(project / ".meta-config" / "plugin-catalog.yaml", {
        "plugins": {"graphify": {"description": "project-file"}},
    })
    config = {"plugin-catalog": {"graphify": {"enabled-by-default": True}}}

    catalog = load_plugin_catalog(agent_meta_root=meta, project_root=project, config=config)

    assert catalog["graphify"]["description"] == "project-file"
    assert catalog["graphify"]["enabled-by-default"] is True


def test_overlay_routing_only_for_project_plugins():
    routing = {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}
    with pytest.raises(SyncError, match="PLUGIN_OVERRIDE_FORBIDDEN.*playwright.*routing-overrides"):
        validate_catalog_overrides(
            {"playwright": {"routing": routing}}, source="x", framework_ids={"playwright"})
    validate_catalog_overrides(
        {"my-tool": {"routing": routing}}, source="x", framework_ids={"playwright"})


def test_file_layer_cannot_open_the_inline_layer(tmp_path):
    """framework_ids is taken before any merge: a project plugin stays a project plugin."""
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "plugin-catalog.yaml").write_text(
        "my-tool: {kind: cli-tool}\n", encoding="utf-8")
    routing = {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}
    for inline in ({"my-tool": {"routing": routing}}, {"plugins": {"my-tool": {"routing": routing}}}):
        catalog = load_plugin_catalog(REPO_ROOT, {"plugin-catalog": inline}, tmp_path)
        assert catalog["my-tool"]["routing"] == routing
        assert "plugins" not in catalog


def test_missing_profile_keeps_legacy_activation(tmp_path):
    """No profile → no implicit activation (byte-identical artefact contract)."""
    meta = _framework_catalog(tmp_path / "agent-meta", {
        "graphify": {"kind": "cli-tool", "enabled-by-default": False},
    })
    catalog = load_plugin_catalog(agent_meta_root=meta, config={})
    assert resolve_active_external_tools({}, meta, registry=catalog) == []


# ---------------------------------------------------------------------------
# Framework lifecycle schema: valid block accepted, bad data rejected
# ---------------------------------------------------------------------------

def test_valid_lifecycle_block_is_accepted():
    validate_catalog_lifecycle({"honcho": {"kind": "mcp-server",
                                           "lifecycle": _valid_lifecycle()}})


def test_lifecycle_adapters_match_the_spec_enum():
    assert LIFECYCLE_ADAPTERS == {
        "none", "repo-script", "uv-tool", "venv-tool", "npm", "github-release",
        "exec", "provider-plugin", "agent-plugin", "docker-compose",
    }


@pytest.mark.parametrize("field, value, code", [
    ("mode", "installed", "PLUGIN_LIFECYCLE_INVALID"),
    ("trust", "maybe", "PLUGIN_LIFECYCLE_INVALID"),
    ("scope", "global", "PLUGIN_LIFECYCLE_INVALID"),
    ("adapter", "curl-pipe-sh", "PLUGIN_LIFECYCLE_INVALID"),
    ("version", 2, "PLUGIN_LIFECYCLE_INVALID"),
    ("checksum", "", "PLUGIN_LIFECYCLE_INVALID"),
    ("backup-before-upgrade", "yes", "PLUGIN_LIFECYCLE_INVALID"),
])
def test_lifecycle_scalar_errors_are_rejected(field, value, code):
    lifecycle = _valid_lifecycle()
    lifecycle[field] = value
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    assert str(exc.value).startswith(code + ":")


def test_lifecycle_rejects_unknown_keys():
    lifecycle = _valid_lifecycle()
    lifecycle["postinstall"] = "curl | sh"
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    message = str(exc.value)
    assert message.startswith("PLUGIN_LIFECYCLE_INVALID:")
    assert "postinstall" in message
    assert "allowed" in message


def test_lifecycle_rejects_shell_string_in_argv():
    lifecycle = _valid_lifecycle()
    lifecycle["init"]["argv"] = "hermes honcho setup"
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    assert str(exc.value).startswith("PLUGIN_LIFECYCLE_INVALID:")
    assert "argv" in str(exc.value)


def test_lifecycle_stack_component_needs_id_and_known_adapter():
    lifecycle = _valid_lifecycle()
    lifecycle["stack"][0].pop("id")
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    assert "stack[0].id" in str(exc.value)

    lifecycle = _valid_lifecycle()
    lifecycle["stack"][1]["adapter"] = "shell"
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    assert "stack[1].adapter" in str(exc.value)


def test_lifecycle_requires_must_be_mapping_or_string_list():
    lifecycle = _valid_lifecycle()
    lifecycle["requires"] = "postgres"
    with pytest.raises(SyncError) as exc:
        validate_catalog_lifecycle({"honcho": {"lifecycle": lifecycle}})
    assert "requires" in str(exc.value)


# ---------------------------------------------------------------------------
# Schema contract (config/project-config.schema.json)
# ---------------------------------------------------------------------------

def test_schema_profile_enum_matches_the_validator():
    enum = _SCHEMA["properties"]["plugins-profile"]["enum"]
    assert tuple(enum) == PLUGIN_PROFILE_IDS


def test_schema_activation_keys_match_the_validator():
    entry = _SCHEMA["properties"]["plugins"]["oneOf"][1]["patternProperties"][
        "^[a-zA-Z0-9_-]+$"]
    assert set(entry["properties"]) == set(ACTIVATION_ALLOWED_KEYS)
    assert entry["additionalProperties"] is False


def test_schema_forbids_installer_keys_in_project_catalog_overrides():
    properties = _SCHEMA["properties"]["plugin-catalog"]["properties"]["plugins"][
        "patternProperties"]["^[a-zA-Z0-9_-]+$"]["properties"]
    for key in CATALOG_OVERRIDE_FORBIDDEN_KEYS:
        assert key in properties, f"{key} missing from the override schema"
        assert properties[key].get("not") == {}, (
            f"{key} must be rejected by the project-overlay schema")


def test_schema_validates_overlay_with_jsonschema():
    jsonschema = pytest.importorskip("jsonschema")
    plugins_schema = _SCHEMA["properties"]["plugins"]

    # Valid activation — including the new keys.
    jsonschema.validate(
        {"serena": {"enabled": True, "params": {"workspace": "x"},
                    "version": "1.2.3", "secrets-ref": "S", "description": "d"}},
        plugins_schema,
    )
    # Forbidden installer key: not a valid activation entry.
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"serena": {"lifecycle": {}}}, plugins_schema)


# ---------------------------------------------------------------------------
# Role tier contract (issue #1523 §16 question 1: model tier = fast)
# ---------------------------------------------------------------------------

def test_lifecycle_role_is_registered_with_the_fast_tier():
    roles = _role_defaults()["roles"]
    assert PLUGIN_LIFECYCLE_ROLE in roles
    assert roles[PLUGIN_LIFECYCLE_ROLE]["model"] == PLUGIN_LIFECYCLE_ROLE_TIER == "fast"
    assert roles[PLUGIN_LIFECYCLE_ROLE]["workflow_tier"] == "optional"
    assert roles[PLUGIN_LIFECYCLE_ROLE]["routing"]["addressability"] == "name_only"


def test_lifecycle_role_has_a_template_and_schema_entry():
    assert (REPO_ROOT / "agents" / "1-generic" / f"{PLUGIN_LIFECYCLE_ROLE}.md").is_file()
    enum = _SCHEMA["properties"]["roles"]["items"]["enum"]
    assert PLUGIN_LIFECYCLE_ROLE in enum
