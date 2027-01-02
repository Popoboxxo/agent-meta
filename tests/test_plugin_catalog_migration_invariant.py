"""Byte-identity migration invariant: the unified plugin-catalog must carry the
exact same per-entry data as the two legacy registries (frozen fixtures), and
must render byte-identical rule-content for every one of the 7 pre-existing
entries. Mirrors tests/test_conventions_migration_invariant.py (#521).
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.external_tools import _generate_tool_rule_content  # noqa: E402
from lib.mcp import _generate_rule_content  # noqa: E402
from lib.plugins import load_plugin_catalog, plugins_of_kind  # noqa: E402

_FIX = REPO_ROOT / "tests" / "fixtures" / "legacy-registries"
# Entries retired from the catalog after the migration (#1266: its process
# flag `--mode` never existed); the frozen fixture keeps them as legacy evidence.
_RETIRED = {"a2a-handoff"}
_LEGACY_MCP = {
    name: definition
    for name, definition in yaml.safe_load(
        (_FIX / "mcp-registry.yaml").read_text(encoding="utf-8"))["mcp-servers"].items()
    if name not in _RETIRED
}
_LEGACY_TOOLS = yaml.safe_load((_FIX / "external-tools-registry.yaml").read_text(encoding="utf-8"))["external-tools"]

# Keys the catalog adds on top of the legacy schema (ignored by all renderers).
# ``routing`` carries the intent-routing fragments (SPEC-intent-routing-manifest,
# stage 3), which live only in the catalog and never in the legacy registries.
_ADDED_KEYS = {
    "kind", "origin-type", "availability-probe", "binary",
    "external-plugin-id-prefix", "plugin-preferred", "routing",
}

# Tool-list key rename (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07 IC-1/IC-2): the
# catalog now says ``allowed_tools``/``blocked_tools``. The frozen legacy
# fixture keeps the historical names, so normalise them before comparing — only
# the key names may differ, the lists themselves must stay byte-identical.
_TOOL_KEY_MAP = {"allowed": "allowed_tools", "blocked": "blocked_tools"}

#: ``reqogniloom`` migrates its tool surface deliberately
#: (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07 IC-1/IC-2/IC-4): the 54-tool
#: allow-list becomes role tool-domains and the server block grows
#: ``workspace.llm_system_prompt``. Every other key stays byte-identical; the
#: new shape is asserted in test_reqogniloom_manifest_consistency.py.
_MIGRATED_TOOL_SURFACE = {"reqogniloom"}

# viz-logger: #1709 resolves the script path via {{AGENT_META_ROOT}} (submodule-
# safe) and adds probe-path. Connection args and probe-path intentionally differ
# from the frozen legacy fixture; other fields remain byte-identical.
_MIGRATED_CONNECTION_PATHS = {"viz-logger"}


def _normalize_tools(definition: dict) -> dict:
    tools = definition.get("tools")
    if not isinstance(tools, dict):
        return definition
    renamed = {_TOOL_KEY_MAP.get(key, key): value for key, value in tools.items()}
    return {**definition, "tools": renamed}


def _catalog():
    return load_plugin_catalog(agent_meta_root=REPO_ROOT)


def test_all_seven_legacy_entries_present():
    catalog = _catalog()
    for name in list(_LEGACY_MCP) + list(_LEGACY_TOOLS):
        assert name in catalog, f"{name} missing from plugin-catalog.yaml"


def test_mcp_entry_data_is_byte_identical():
    mcp = plugins_of_kind(_catalog(), "mcp-server")
    for name, legacy_def in _LEGACY_MCP.items():
        migrated = {k: v for k, v in mcp[name].items() if k not in _ADDED_KEYS}
        expected = _normalize_tools(legacy_def)
        if name in _MIGRATED_TOOL_SURFACE:
            # PR C (IC-7/AC-16) also rewrites ``agent-hint`` into a domain guide
            # and adds ``plugin-preferred``; both are intentional migrations.
            migrated = {
                k: v for k, v in migrated.items() if k not in ("tools", "agent-hint")
            }
            expected = {
                k: v for k, v in expected.items() if k not in ("tools", "agent-hint")
            }
            assert set(mcp[name]["tools"]) == {"allowed_tools", "blocked_tools"}
        if name in _MIGRATED_CONNECTION_PATHS:
            # #1709: AGENT_META_ROOT-based path + probe-path are intentional.
            migrated = {
                k: v for k, v in migrated.items() if k not in ("connection", "probe-path")
            }
            expected = {k: v for k, v in expected.items() if k not in ("connection", "probe-path")}
            conn = mcp[name]["connection"]
            assert conn["args"] == ["{{AGENT_META_ROOT}}/scripts/viz-logger.py", "--mcp"]
            assert mcp[name].get("probe-path") == "{{AGENT_META_ROOT}}/scripts/viz-logger.py"
        assert migrated == expected, f"{name} data drifted from legacy registry"


def test_cli_tool_entry_data_is_byte_identical():
    tools = plugins_of_kind(_catalog(), "cli-tool")
    for name, legacy_def in _LEGACY_TOOLS.items():
        migrated = {k: v for k, v in tools[name].items() if k not in _ADDED_KEYS}
        assert migrated == legacy_def, f"{name} data drifted from legacy registry"


def test_rendered_rule_content_is_byte_identical():
    catalog = _catalog()
    for name, legacy_def in _LEGACY_MCP.items():
        if name in _MIGRATED_TOOL_SURFACE:
            continue  # the domain migration changes this body on purpose
        if name in _MIGRATED_CONNECTION_PATHS:
            continue  # #1709: AGENT_META_ROOT path changes the rendered command
        assert _generate_rule_content(name, catalog[name]) == _generate_rule_content(
            name, _normalize_tools(legacy_def))
    for name, legacy_def in _LEGACY_TOOLS.items():
        got = _generate_tool_rule_content(name, catalog[name], {}, REPO_ROOT)
        want = _generate_tool_rule_content(name, legacy_def, {}, REPO_ROOT)
        assert got == want


def test_project_atlas_seed_present_and_disabled():
    catalog = _catalog()
    assert catalog["projectatlas"]["kind"] == "mcp-server"
    assert catalog["projectatlas"]["enabled-by-default"] is False
    assert catalog["projectatlas"]["binary"] == "projectatlas"
    assert catalog["projectatlas"]["connection"]["command"] == "projectatlas"
    assert catalog["projectatlas"]["connection"]["args"] == []
    assert catalog["projectatlas"]["config-generated-by"] == "projectatlas init"
    assert "--mcp" not in catalog["projectatlas"]["connection"]["args"]
    assert "project-atlas" not in catalog
