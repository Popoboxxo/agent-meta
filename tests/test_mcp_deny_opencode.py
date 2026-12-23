"""Issue #1707: OpenCode native MCP deny rules.

``tools.blocked_tools`` from the plugin catalog must be enforced natively in
OpenCode, not only as a prompt convention:

* v2 document shape: ``permissions: [{action: "<server>_<tool>", resource: "*",
  effect: "deny"}]`` appended at the end of the global list;
* v1 document shape: matching flat ``permission: {"<server>_<tool>": "deny"}``
  keys;
* OpenCode name normalization: every character other than letters, digits,
  ``_`` and ``-`` becomes ``_`` (``workspace.delete`` -> ``workspace_delete``);
* managed entries live in the shared ``.opencode/agent-meta-state.json``
  namespace ``mcp-deny`` (provenance marker, sibling namespaces preserved).

Run: python3 -m pytest tests/test_mcp_deny_opencode.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog  # noqa: E402
from lib.mcp_deny import (  # noqa: E402
    MCP_DENY_CAPABILITY,
    MCP_DENY_STATE_KEY,
    build_mcp_deny_rules,
    normalize_opencode_mcp_name,
    opencode_mcp_tool_action,
    sync_mcp_deny,
    validate_mcp_deny,
)
from lib.provider_transform import (  # noqa: E402
    _map_claude_tools_to_opencode_permissions,
    map_tools_to_opencode_v2_permissions,
)
from lib.providers import load_provider_capabilities  # noqa: E402

_REGISTRY = {
    "alpha": {
        "tools": {
            "allowed_tools": ["read"],
            "blocked_tools": ["delete", "admin.restore", "workspace.delete"],
        }
    },
    "home-assistant": {"tools": {"blocked_tools": ["HassTurnOn"]}},
    "beta": {"tools": {"blocked_tools": ["drop"]}},
    "quiet": {"tools": {"blocked_tools": []}},
}

_V1_PC = {
    "Opencode": {
        "settings_file": "opencode.json",
        "isolation-mechanism": "opencode-permissions",
    }
}
_V2_PC = {
    "Opencode": {
        "settings_file": "opencode.json",
        "isolation-mechanism": "opencode-permissions",
        "mcp-config": {
            "committed-file": "opencode.json",
            "format": "opencode-json-v2",
        },
        "agent-transform": {"frontmatter-mechanism": "opencode-native-v2"},
    }
}
_CAPS = {"Opencode": {MCP_DENY_CAPABILITY: True}}
_NO_CAPS = {"Opencode": {MCP_DENY_CAPABILITY: False}}

_STATE_REL = Path(".opencode") / "agent-meta-state.json"


def _settings(tmp_path: Path, data: dict | None = None) -> Path:
    path = tmp_path / "opencode.json"
    if data is not None:
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _state_path(tmp_path: Path) -> Path:
    return tmp_path / _STATE_REL


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sync(
    tmp_path: Path,
    active: list[str],
    *,
    provider_config: dict = _V1_PC,
    caps: dict = _CAPS,
    dry_run: bool = False,
) -> SyncLog:
    log = SyncLog()
    sync_mcp_deny(
        tmp_path, "Opencode", provider_config, _REGISTRY, active,
        log, dry_run, capabilities=caps,
    )
    return log


def _rules(active: list[str]) -> list[str]:
    return build_mcp_deny_rules(_REGISTRY, active)


# --- normalization ---------------------------------------------------------


def test_normalization_maps_every_non_action_character_to_underscore():
    assert normalize_opencode_mcp_name("workspace.delete") == "workspace_delete"
    assert normalize_opencode_mcp_name("a/b c?d") == "a_b_c_d"
    assert normalize_opencode_mcp_name("mcp-atlassian") == "mcp-atlassian"


def test_opencode_mcp_tool_action_uses_server_and_tool():
    assert opencode_mcp_tool_action(
        "mcp__reqogniloom__workspace.delete"
    ) == "reqogniloom_workspace_delete"
    assert opencode_mcp_tool_action(
        "mcp__mcp-atlassian__get.pages"
    ) == "mcp-atlassian_get_pages"
    assert opencode_mcp_tool_action("not-a-rule") is None
    assert opencode_mcp_tool_action("mcp__onlyserver") is None


def test_capability_declared_true_for_opencode():
    caps = load_provider_capabilities(_REPO_ROOT)
    assert caps["Opencode"][MCP_DENY_CAPABILITY] is True


# --- v1: flat permission map ------------------------------------------------


def test_v1_writes_flat_permission_keys_and_preserves_user_entries(tmp_path):
    _settings(tmp_path, {"model": "x", "permission": {"edit": "allow"}})
    _sync(tmp_path, ["alpha", "home-assistant"])

    document = _read_json(tmp_path / "opencode.json")
    assert document["model"] == "x"
    assert document["permission"]["edit"] == "allow"
    assert document["permission"]["alpha_delete"] == "deny"
    assert document["permission"]["alpha_admin_restore"] == "deny"
    assert document["permission"]["alpha_workspace_delete"] == "deny"
    assert document["permission"]["home-assistant_HassTurnOn"] == "deny"
    assert "permissions" not in document

    state = _read_json(_state_path(tmp_path))
    assert state[MCP_DENY_STATE_KEY] == _rules(["alpha", "home-assistant"])
    assert state["_agent-meta"] == "agent-meta managed — do not edit manually"


def test_v1_preserves_sibling_state_namespaces(tmp_path):
    state_path = _state_path(tmp_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"isolation-deny": [".claude/**"], "opencode-v2-keys": {"a": 1}}),
        encoding="utf-8",
    )
    _sync(tmp_path, ["alpha"])

    state = _read_json(state_path)
    assert state["isolation-deny"] == [".claude/**"]
    assert state["opencode-v2-keys"] == {"a": 1}
    assert state[MCP_DENY_STATE_KEY] == _rules(["alpha"])


def test_v1_removes_stale_managed_keys_only(tmp_path):
    _settings(tmp_path, {"permission": {"edit": "allow", "user_key": "deny"}})
    _sync(tmp_path, ["alpha", "beta"])
    _sync(tmp_path, ["beta"])

    permission = _read_json(tmp_path / "opencode.json")["permission"]
    assert permission["edit"] == "allow"
    assert permission["user_key"] == "deny"
    assert "alpha_delete" not in permission
    assert "alpha_admin_restore" not in permission
    assert "alpha_workspace_delete" not in permission
    assert permission["beta_drop"] == "deny"
    assert _read_json(_state_path(tmp_path))[MCP_DENY_STATE_KEY] == _rules(["beta"])


def test_v1_overwrites_allow_for_blocked_action(tmp_path):
    _settings(tmp_path, {"permission": {"alpha_delete": "allow"}})
    _sync(tmp_path, ["alpha"])
    assert _read_json(tmp_path / "opencode.json")["permission"]["alpha_delete"] == "deny"


# --- v2: ordered permissions list -------------------------------------------


def test_v2_appends_deny_triples_after_existing_rules(tmp_path):
    user_entry = {"action": "edit", "resource": "*", "effect": "allow"}
    _settings(tmp_path, {"model": "x", "permissions": [user_entry]})
    _sync(tmp_path, ["alpha", "home-assistant"], provider_config=_V2_PC)

    document = _read_json(tmp_path / "opencode.json")
    assert document["model"] == "x"
    assert document["permissions"][0] == user_entry
    assert document["permissions"][1:] == [
        {"action": "alpha_admin_restore", "resource": "*", "effect": "deny"},
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
        {"action": "alpha_workspace_delete", "resource": "*", "effect": "deny"},
        {"action": "home-assistant_HassTurnOn", "resource": "*", "effect": "deny"},
    ]
    assert "permission" not in document

    state = _read_json(_state_path(tmp_path))
    assert state[MCP_DENY_STATE_KEY] == _rules(["alpha", "home-assistant"])
    assert state["_agent-meta"] == "agent-meta managed — do not edit manually"


def test_v2_deny_wins_over_later_global_allow(tmp_path):
    _settings(tmp_path, {"permissions": [
        {"action": "alpha_delete", "resource": "*", "effect": "allow"},
    ]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    permissions = _read_json(tmp_path / "opencode.json")["permissions"]
    assert permissions == [
        {"action": "alpha_delete", "resource": "*", "effect": "allow"},
        {"action": "alpha_admin_restore", "resource": "*", "effect": "deny"},
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
        {"action": "alpha_workspace_delete", "resource": "*", "effect": "deny"},
    ]


def test_v2_resync_reappends_managed_deny_after_later_allow(tmp_path):
    user_entry = {"action": "read", "resource": "*", "effect": "allow"}
    _settings(tmp_path, {"permissions": [user_entry]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    settings_path = tmp_path / "opencode.json"
    document = _read_json(settings_path)
    later_allow = {"action": "alpha_delete", "resource": "*", "effect": "allow"}
    document["permissions"].append(later_allow)
    settings_path.write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8",
    )

    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    permissions = _read_json(settings_path)["permissions"]
    assert permissions == [
        user_entry,
        {"action": "alpha_admin_restore", "resource": "*", "effect": "deny"},
        {"action": "alpha_workspace_delete", "resource": "*", "effect": "deny"},
        later_allow,
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
    ]
    assert validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    ) == []
    assert _read_json(_state_path(tmp_path))[MCP_DENY_STATE_KEY] == _rules(["alpha"])


def test_v2_resync_reappends_managed_deny_after_later_non_star_allow(tmp_path):
    _settings(tmp_path, {})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    settings_path = tmp_path / "opencode.json"
    document = _read_json(settings_path)
    later_allow = {"action": "alpha_delete", "resource": "**", "effect": "allow"}
    document["permissions"].append(later_allow)
    settings_path.write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8",
    )

    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    permissions = _read_json(settings_path)["permissions"]
    assert permissions.count(later_allow) == 1
    assert permissions[-1] == {
        "action": "alpha_delete", "resource": "*", "effect": "deny",
    }
    assert validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    ) == []

    log = _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    assert log.actions == [], "third sync must be stable after the re-append"
    assert _read_json(settings_path)["permissions"] == permissions


def test_v2_resync_keeps_managed_denies_before_later_gate_triples(tmp_path):
    gate_tail = [
        {"action": "edit", "resource": "**", "effect": "deny"},
        {"action": "shell", "resource": "**", "effect": "deny"},
    ]
    _settings(tmp_path, {})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    settings_path = tmp_path / "opencode.json"
    document = _read_json(settings_path)
    document["permissions"].extend(gate_tail)
    settings_path.write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8",
    )
    expected = [
        {"action": "alpha_admin_restore", "resource": "*", "effect": "deny"},
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
        {"action": "alpha_workspace_delete", "resource": "*", "effect": "deny"},
        *gate_tail,
    ]
    state_before = _read_json(_state_path(tmp_path))

    log = _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    assert _read_json(settings_path)["permissions"] == expected
    assert log.actions == [], "second sync must not rewrite/reorder the list"
    assert _read_json(_state_path(tmp_path)) == state_before

    dry_log = _sync(tmp_path, ["alpha"], provider_config=_V2_PC, dry_run=True)
    assert _read_json(settings_path)["permissions"] == expected
    assert dry_log.actions == [], "dry-run must be stable on the synced tree"


def test_v2_unmanaged_deny_overridden_by_later_wildcard_allow_is_repaired(tmp_path):
    user_deny = {"action": "alpha_delete", "resource": "*", "effect": "deny"}
    later_allow = {"action": "alpha_delete", "resource": "**", "effect": "allow"}
    _settings(tmp_path, {"permissions": [user_deny, later_allow]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    permissions = _read_json(tmp_path / "opencode.json")["permissions"]
    assert permissions[:2] == [user_deny, later_allow]
    assert permissions.count(user_deny) == 2, "managed deny must be re-appended"
    assert validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    ) == []

    log = _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    assert log.actions == [], "second sync must be stable after the re-append"


def test_v2_unmanaged_deny_overridden_by_later_allow_is_repaired(tmp_path):
    user_deny = {"action": "alpha_delete", "resource": "*", "effect": "deny"}
    later_allow = {"action": "alpha_delete", "resource": "*", "effect": "allow"}
    _settings(tmp_path, {"permissions": [user_deny, later_allow]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    permissions = _read_json(tmp_path / "opencode.json")["permissions"]
    assert permissions[:2] == [user_deny, later_allow]
    assert permissions[-1] == {
        "action": "alpha_workspace_delete", "resource": "*", "effect": "deny",
    }
    assert validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    ) == []


def test_v2_removes_stale_managed_triples_only(tmp_path):
    user_entry = {"action": "read", "resource": "*", "effect": "allow"}
    _settings(tmp_path, {"permissions": [user_entry]})
    _sync(tmp_path, ["alpha", "beta"], provider_config=_V2_PC)
    _sync(tmp_path, ["beta"], provider_config=_V2_PC)

    permissions = _read_json(tmp_path / "opencode.json")["permissions"]
    assert permissions[0] == user_entry
    actions = [entry["action"] for entry in permissions[1:]]
    assert actions == ["beta_drop"]
    assert _read_json(_state_path(tmp_path))[MCP_DENY_STATE_KEY] == _rules(["beta"])


def test_v2_identical_user_triple_is_not_duplicated_or_claimed(tmp_path):
    user_triple = {"action": "alpha_delete", "resource": "*", "effect": "deny"}
    _settings(tmp_path, {"permissions": [user_triple]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    _sync(tmp_path, ["quiet"], provider_config=_V2_PC)

    permissions = _read_json(tmp_path / "opencode.json")["permissions"]
    assert permissions.count(user_triple) == 1
    assert not _state_path(tmp_path).exists()


def test_v2_preserves_sibling_state_namespaces(tmp_path):
    state_path = _state_path(tmp_path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps({"opencode-v2-permissions": {"triples": []}}),
        encoding="utf-8",
    )
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    state = _read_json(state_path)
    assert state["opencode-v2-permissions"] == {"triples": []}
    assert state[MCP_DENY_STATE_KEY] == _rules(["alpha"])


# --- surface switch, dry run, data-loss guards ------------------------------


def test_v1_to_v2_switch_removes_v1_keys_and_writes_v2_triples(tmp_path):
    _settings(tmp_path, {"permission": {"edit": "allow"}})
    _sync(tmp_path, ["alpha"], provider_config=_V1_PC)
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)

    document = _read_json(tmp_path / "opencode.json")
    assert "alpha_delete" not in document.get("permission", {})
    assert document["permission"] == {"edit": "allow"}
    assert {"action": "alpha_delete", "resource": "*", "effect": "deny"} in document["permissions"]


def test_v2_to_v1_switch_removes_v2_triples_and_writes_v1_keys(tmp_path):
    _settings(tmp_path, {"permissions": [{"action": "read", "resource": "*", "effect": "allow"}]})
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    _sync(tmp_path, ["alpha"], provider_config=_V1_PC)

    document = _read_json(tmp_path / "opencode.json")
    assert document["permissions"] == [
        {"action": "read", "resource": "*", "effect": "allow"},
    ]
    assert document["permission"]["alpha_delete"] == "deny"


@pytest.mark.parametrize("provider_config", [_V1_PC, _V2_PC])
def test_dry_run_writes_nothing(tmp_path, provider_config):
    _settings(tmp_path, {})
    _sync(tmp_path, ["alpha"], provider_config=provider_config, dry_run=True)
    assert _read_json(tmp_path / "opencode.json") == {}
    assert not _state_path(tmp_path).exists()


@pytest.mark.parametrize("provider_config", [_V1_PC, _V2_PC])
def test_unparseable_settings_file_is_kept(tmp_path, provider_config):
    path = tmp_path / "opencode.json"
    path.write_text("{not json", encoding="utf-8")
    _sync(tmp_path, ["alpha"], provider_config=provider_config)
    assert path.read_text(encoding="utf-8") == "{not json"
    assert not _state_path(tmp_path).exists()


def test_v1_non_object_permission_is_skipped(tmp_path):
    original = json.dumps({"permission": "allow"})
    (tmp_path / "opencode.json").write_text(original, encoding="utf-8")
    _sync(tmp_path, ["alpha"])
    assert (tmp_path / "opencode.json").read_text(encoding="utf-8") == original
    assert not _state_path(tmp_path).exists()


def test_v2_non_list_permissions_is_skipped(tmp_path):
    original = json.dumps({"permissions": {"action": "edit"}})
    (tmp_path / "opencode.json").write_text(original, encoding="utf-8")
    _sync(tmp_path, ["alpha"], provider_config=_V2_PC)
    assert (tmp_path / "opencode.json").read_text(encoding="utf-8") == original
    assert not _state_path(tmp_path).exists()


@pytest.mark.parametrize("provider_config", [_V1_PC, _V2_PC])
def test_no_blocked_tools_creates_no_file_or_state(tmp_path, provider_config):
    _sync(tmp_path, ["quiet"], provider_config=provider_config)
    assert not (tmp_path / "opencode.json").exists()
    assert not _state_path(tmp_path).exists()


def test_capability_false_keeps_prompt_convention(tmp_path):
    _settings(tmp_path, {"model": "x"})
    _sync(tmp_path, ["alpha"], caps=_NO_CAPS)
    assert _read_json(tmp_path / "opencode.json") == {"model": "x"}
    assert not _state_path(tmp_path).exists()


# --- --validate -------------------------------------------------------------


@pytest.mark.parametrize("provider_config", [_V1_PC, _V2_PC])
def test_validate_flags_missing_and_is_clean_after_sync(tmp_path, provider_config):
    findings = validate_mcp_deny(
        tmp_path, "Opencode", provider_config, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    )
    assert any("mcp__alpha__delete" in message for message in findings)

    _sync(tmp_path, ["alpha"], provider_config=provider_config)
    assert validate_mcp_deny(
        tmp_path, "Opencode", provider_config, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    ) == []


def test_validate_v2_flags_deny_overridden_by_later_allow(tmp_path):
    _settings(tmp_path, {"permissions": [
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
        {"action": "alpha_delete", "resource": "*", "effect": "allow"},
    ]})
    findings = validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    )
    assert any("mcp__alpha__delete" in message for message in findings)


def test_validate_v2_flags_deny_overridden_by_later_wildcard_allow(tmp_path):
    _settings(tmp_path, {"permissions": [
        {"action": "alpha_delete", "resource": "*", "effect": "deny"},
        {"action": "alpha_delete", "resource": "**", "effect": "allow"},
    ]})
    findings = validate_mcp_deny(
        tmp_path, "Opencode", _V2_PC, _REGISTRY, ["alpha"],
        capabilities=_CAPS,
    )
    assert any("mcp__alpha__delete" in message for message in findings)


def test_validate_silent_without_capability(tmp_path):
    assert validate_mcp_deny(
        tmp_path, "Opencode", _V1_PC, _REGISTRY, ["alpha"],
        capabilities=_NO_CAPS,
    ) == []


# --- precedence: generated agents never emit an allow for an MCP action -----


def test_generated_agent_permissions_never_allow_an_mcp_action():
    """Agent rules are appended after global rules (last match wins).

    The generated agent surfaces map only the known tool actions; an MCP tool
    token in a template's ``tools`` list must never become an agent-level allow
    that would cancel the global MCP deny.
    """
    v1 = _map_claude_tools_to_opencode_permissions(
        ["Write", "mcp__alpha__delete", "mcp__alpha__admin.restore"],
    )
    assert v1 == {"edit": "allow"}
    assert "alpha_delete" not in v1

    v2 = map_tools_to_opencode_v2_permissions(
        ["Write", "mcp__alpha__delete", "mcp__alpha__admin.restore"],
    )
    assert {entry["action"] for entry in v2} == {"edit", "shell", "subagent"}
    assert all(entry["action"] not in {"alpha_delete", "alpha_admin_restore"} for entry in v2)
