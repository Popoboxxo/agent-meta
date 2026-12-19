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
import re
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
from lib.mcp import _generate_rule_content  # noqa: E402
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


def test_role_key_case_and_underscore_variants_share_one_lookup(tmp_path):
    """#1593/B5: role keys are canonicalized at every lookup.

    ``role-defaults.yaml`` spells the role ``Code_Reviewer`` while the project
    overrides use ``code-reviewer``; before the normalization the override was
    silently dropped and a spurious ``mcp.role-domains-missing`` ERROR was
    reported for the same role.
    """
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"Code_Reviewer": {"mcp-servers": [SERVER]}},
        manifest_tools=_TOOLS,
    )

    findings = check_mcp_tool_domains(
        root, {"mcp-role-tool-overrides": {"code-reviewer": {SERVER: ["alpha"]}}}
    )

    assert findings == []


def test_server_override_matches_a_role_key_with_another_spelling(tmp_path):
    """#1593/B5: the ``mcp-role-overrides`` lookup normalizes the same way."""
    root = _write_root(
        tmp_path,
        plugins={SERVER: _plugin({"blocked_tools": [], "allowed_tools": []})},
        roles={"planner": {"mcp-servers": [], "mcp-tool-domains": {SERVER: ["alpha"]}}},
        manifest_tools=_TOOLS,
    )

    findings = check_mcp_tool_domains(
        root, {"mcp-role-overrides": {"Planner": [SERVER]}}
    )

    grouped = _checks(findings)
    assert CHECK_ROLE_DOMAINS_MISSING not in grouped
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


# --- AC-16: the lazy skill stays lazy and never drifts from the manifest ----

LAZY_RULES = _REPO_ROOT / "rules" / "1-generic" / "use-lazy-rules.md"
_BACKTICK_TOKEN_RE = re.compile(r"`([^`\n]+)`")
_TOOL_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
_DOMAIN_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def test_lazy_rules_keep_the_reqogniloom_row():
    """AC-16: 318 tools must not enter the always-on context window."""
    text = LAZY_RULES.read_text(encoding="utf-8")
    row = re.search(r"^\|\s*mcp-reqogniloom\s*\|", text, re.MULTILINE)
    assert row, "the mcp-reqogniloom row must stay in the lazy-load table"
    row_line = text[row.start():text.find("\n", row.start())]
    assert "SKILL.md" not in row_line  # the row points at the skill, not inline


def test_agent_hint_names_only_manifest_domains():
    """Every backticked domain of the hint exists in the vendored manifest."""
    hint = CATALOG["plugins"][SERVER]["agent-hint"]
    tokens = _BACKTICK_TOKEN_RE.findall(hint)
    named = {token for token in tokens if _DOMAIN_TOKEN_RE.match(token)}
    known = set(domains(load_manifest(_REPO_ROOT, SERVER)))
    assert named, "the hint must name the tool domains"
    assert named <= known, f"unknown domains in the agent-hint: {named - known}"
    # Every tool token in the hint must be a manifest tool, never a typo.
    tools = set(_TOOL_TOKEN_RE.findall(" ".join(tokens)))
    manifest_tools = {
        tool["name"] for tool in load_manifest(_REPO_ROOT, SERVER)["tools"]
    }
    assert tools <= manifest_tools, tools - manifest_tools


def test_agent_hint_covers_every_role_domain():
    """The guide maps tasks to the six role sets, so all their domains appear."""
    hint = CATALOG["plugins"][SERVER]["agent-hint"]
    tokens = set(_BACKTICK_TOKEN_RE.findall(hint))
    roles = load_roles_config(_REPO_ROOT)["roles"]
    for role in SIX:
        for domain in roles[role]["mcp-tool-domains"][SERVER]:
            assert domain in tokens, f"{role} domain '{domain}' missing from hint"


def test_generated_skill_body_has_no_individual_tool_table():
    """AC-16: the generated body carries prose and the block list, no tool table."""
    entry = dict(CATALOG["plugins"][SERVER])
    body = _generate_rule_content(SERVER, entry)
    assert "## Erlaubte Tools" not in body
    assert not [line for line in body.splitlines() if line.startswith("|")]
    # Tool-shaped backtick tokens may only be blocked tools (IC-2).
    tokens = set(_BACKTICK_TOKEN_RE.findall(body))
    tools = {token for token in tokens if _TOOL_TOKEN_RE.match(token)}
    assert tools <= set(entry["tools"]["blocked_tools"]), (
        tools - set(entry["tools"]["blocked_tools"])
    )

