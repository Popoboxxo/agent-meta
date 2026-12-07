"""ReqogniLoom manifest ↔ catalog ↔ roles consistency and the IC-8 findings.

SPEC ``SPEC-REQOGNILOOM-ACTIVATION-2026-12-07``: the vendored snapshot is the
single proof source. This module pins

* that the shipped catalog/role declarations stay inside the snapshot, and
* that every ``mcp.*`` finding of IC-8 fires on a negative fixture, at ERROR
  severity, without echoing a secret.

Run: python3 -m pytest tests/test_reqogniloom_manifest_consistency.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.mcp_tool_domains import (  # noqa: E402
    CHECK_DOMAIN_UNKNOWN,
    CHECK_LEGACY_TOOL_KEYS,
    CHECK_MANIFEST_INTEGRITY,
    CHECK_MANIFEST_MISSING,
    CHECK_ROLE_DOMAINS_MISSING,
    CHECK_TOOL_UNKNOWN,
    check_mcp_tool_domains,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.mcp_manifest import MANIFEST_DIR, domains, load_manifest  # noqa: E402
from lib.roles import load_roles_config  # noqa: E402

SERVER = "reqogniloom"
CATALOG = yaml.safe_load(
    (_REPO_ROOT / "config" / "plugin-catalog.yaml").read_text(encoding="utf-8")
)
SIX = (
    "requirements", "validator", "planner",
    "concept-specifier", "concept-architect", "knowledge-querier",
)


def _checks(findings) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for finding in findings:
        grouped.setdefault(finding.check, []).append(finding.message)
    return grouped


def _write_root(
    root: Path,
    *,
    plugins: dict,
    roles: dict,
    manifest_tools: list[dict] | None = None,
    manifest_server: str = SERVER,
    tool_count: int | None = None,
) -> Path:
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "plugin-catalog.yaml").write_text(
        yaml.safe_dump({"plugins": plugins}), encoding="utf-8"
    )
    (config_dir / "role-defaults.yaml").write_text(
        yaml.safe_dump({"roles": roles}), encoding="utf-8"
    )
    if manifest_tools is not None:
        manifest = {
            "snapshot": {
                "server": manifest_server,
                "server_version": "1.0.0",
                "source": "x/tool-manifest.json",
                "source_commit": "deadbeef",
                "exported_with": "python manage.py export_tool_manifest",
                "vendored_at": "2026-12-07",
                "tool_count": (
                    len(manifest_tools) if tool_count is None else tool_count
                ),
                "prefix_count": len({tool["prefix"] for tool in manifest_tools}),
                "note": "fixture",
            },
            "generated_from": f"{manifest_server}==unknown",
            "tool_count": len(manifest_tools),
            "tools": manifest_tools,
        }
        path = root / MANIFEST_DIR / f"{manifest_server}.tool-manifest.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest), encoding="utf-8")
    return root


_TOOLS = [
    {"name": "alpha.read", "prefix": "alpha", "is_write": False},
    {"name": "alpha.write", "prefix": "alpha", "is_write": True},
]


def _plugin(tools: dict, **extra) -> dict:
    return {
        "kind": "mcp-server",
        "enabled-by-default": False,
        **extra,
        "tools": tools,
    }


# --- shipped state is consistent -------------------------------------------


def test_shipped_tree_has_no_manifest_or_domain_findings():
    findings = check_mcp_tool_domains(_REPO_ROOT, {})
    assert findings == []


def test_playwright_and_honcho_do_not_need_a_manifest():
    """IC-3/F7: `mcp.manifest-missing` is scoped to domain-declaring servers."""
    messages = _checks(check_mcp_tool_domains(_REPO_ROOT, {})).get(
        CHECK_MANIFEST_MISSING, []
    )
    joined = " ".join(messages)
    assert "playwright" not in joined and "honcho" not in joined


def test_catalog_block_and_allow_entries_exist_in_the_manifest():
    manifest = load_manifest(_REPO_ROOT, SERVER)
    names = {tool["name"] for tool in manifest["tools"]}
    tools = CATALOG["plugins"][SERVER]["tools"]
    for tool in tools["blocked_tools"] + tools["allowed_tools"]:
        assert tool in names, tool


def test_every_declared_role_domain_exists_in_the_manifest():
    known = domains(load_manifest(_REPO_ROOT, SERVER))
    roles = load_roles_config(_REPO_ROOT)["roles"]
    for role in SIX:
        for domain in roles[role]["mcp-tool-domains"][SERVER]:
            assert domain in known, (role, domain)


# --- IC-8 negative fixtures -------------------------------------------------

def test_legacy_tool_keys_warn_for_a_consumer_catalog(tmp_path):
    """IC-1/IC-8: legacy-only keeps working (the consumers fall back), so the
    finding is a WARNING, not a hard error for unmigrated project catalogs."""
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"allowed": ["alpha.read"], "blocked": ["a"]})},
        roles={},
    )
    findings = check_mcp_tool_domains(root, {})
    assert [f.check for f in findings].count(CHECK_LEGACY_TOOL_KEYS) == 1
    legacy = [f for f in findings if f.check == CHECK_LEGACY_TOOL_KEYS]
    assert legacy[0].severity is Severity.WARNING
    assert "tools.blocked" in legacy[0].message


def test_legacy_tool_keys_mixed_with_the_suffixed_form_are_an_error(tmp_path):
    """Both key forms on one entry are ambiguous -> ERROR (no silent precedence)."""
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({
            "blocked": ["a"],
            "blocked_tools": ["a"],
        })},
        roles={},
    )
    findings = check_mcp_tool_domains(root, {})
    legacy = [f for f in findings if f.check == CHECK_LEGACY_TOOL_KEYS]
    assert len(legacy) == 1
    assert legacy[0].severity is Severity.ERROR


def test_manifest_missing_is_an_error_for_domain_servers(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER],
                           "mcp-tool-domains": {SERVER: ["alpha"]}}},
    )
    grouped = _checks(check_mcp_tool_domains(root, {}))
    assert CHECK_MANIFEST_MISSING in grouped
    assert "mcp-manifests" in grouped[CHECK_MANIFEST_MISSING][0]


def test_manifest_integrity_is_an_error(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER],
                           "mcp-tool-domains": {SERVER: ["alpha"]}}},
        manifest_tools=_TOOLS,
        tool_count=99,
    )
    grouped = _checks(check_mcp_tool_domains(root, {}))
    assert CHECK_MANIFEST_INTEGRITY in grouped
    assert "tool_count" in grouped[CHECK_MANIFEST_INTEGRITY][0]


def test_unknown_domain_names_domain_and_known_list(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER],
                           "mcp-tool-domains": {SERVER: ["beta"]}}},
        manifest_tools=_TOOLS,
    )
    grouped = _checks(check_mcp_tool_domains(root, {}))
    message = grouped[CHECK_DOMAIN_UNKNOWN][0]
    assert "beta" in message and "alpha" in message


def test_unknown_blocked_tool_is_an_error(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": ["alpha.ghost"],
                                  "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER],
                           "mcp-tool-domains": {SERVER: ["alpha"]}}},
        manifest_tools=_TOOLS,
    )
    grouped = _checks(check_mcp_tool_domains(root, {}))
    assert "alpha.ghost" in grouped[CHECK_TOOL_UNKNOWN][0]


def test_role_without_domains_is_an_error(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER]}},
        manifest_tools=_TOOLS,
    )
    grouped = _checks(check_mcp_tool_domains(root, {}))
    assert "planner" in grouped[CHECK_ROLE_DOMAINS_MISSING][0]


def test_project_tool_override_counts_as_a_domain_declaration(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [SERVER]}},
        manifest_tools=_TOOLS,
    )
    findings = check_mcp_tool_domains(
        root, {"mcp-role-tool-overrides": {"planner": {SERVER: ["alpha"]}}}
    )
    grouped = _checks(findings)
    assert CHECK_ROLE_DOMAINS_MISSING not in grouped
    assert CHECK_DOMAIN_UNKNOWN not in grouped
    assert findings == []


def test_findings_never_echo_a_secret(tmp_path):
    root = _write_root(
        tmp_path,
        plugins={
            SERVER: _plugin(
                {"blocked_tools": ["alpha.ghost"], "allowed_tools": []},
                connection={
                    "type": "sse",
                    "url": "{{MCP_URL}}/mcp/sse/",
                    "headers": {"X-API-Key": "{{API_KEY}}"},
                },
                secrets=["MCP_URL", "API_KEY"],
            )
        },
        roles={"planner": {"mcp-servers": [SERVER],
                           "mcp-tool-domains": {SERVER: ["alpha"]}}},
        manifest_tools=_TOOLS,
    )
    rendered = " ".join(f.message for f in check_mcp_tool_domains(root, {}))
    assert "{{" not in rendered and "API_KEY" not in rendered


def test_declared_domain_list_matches_the_guide_table_source():
    """The role defaults are the only source the guide table may mirror."""
    roles = load_roles_config(_REPO_ROOT)["roles"]
    assert set(SIX) <= set(roles)
    for role in SIX:
        assert roles[role]["mcp-servers"] == [SERVER]
