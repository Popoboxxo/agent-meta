"""The three ``blocked`` consumers survive the key rename (SPEC IC-2, AC-11).

``tools.blocked_tools`` is the single block source for the native deny rules,
the always-on guardrail list and the generated MCP skill body. None of the three
may interpret ``allowed_domains`` (domains are a role concern) and a legacy
``tools.blocked`` must not silently keep working — ``--validate`` reports it.

Run: python3 -m pytest tests/test_mcp_blocked_consumers.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.mcp import _generate_rule_content  # noqa: E402
from lib.mcp_deny import build_mcp_deny_rules  # noqa: E402
from lib.registry_query import build_mcp_guardrails_list  # noqa: E402

SERVER = "reqogniloom"
CATALOG = yaml.safe_load(
    (_REPO_ROOT / "config" / "plugin-catalog.yaml").read_text(encoding="utf-8")
)
ENTRY = CATALOG["plugins"][SERVER]
BLOCKED = ENTRY["tools"]["blocked_tools"]

#: The A.6 namespace groups AC-11 names explicitly.
EXPECTED_GROUPS = ("admin.", "permissions.", "user.", "audit.", "events.")


def test_catalog_declares_the_19_blocked_tools():
    assert len(BLOCKED) == 19
    for group in EXPECTED_GROUPS:
        assert any(tool.startswith(group) for tool in BLOCKED), group
    for tool in ("workspace.close", "workspace.reactivate", "workspace.delete",
                 "workspace.llm_system_prompt"):
        assert tool in BLOCKED


def test_deny_rules_carry_every_blocked_tool():
    rules = build_mcp_deny_rules({SERVER: ENTRY}, [SERVER])
    for tool in BLOCKED:
        assert f"mcp__{SERVER}__{tool}" in rules
    assert len(rules) == len(BLOCKED)


def test_guardrails_list_carries_every_blocked_tool():
    guardrails = build_mcp_guardrails_list({SERVER: ENTRY}, [SERVER])
    assert f"- **{SERVER}:**" in guardrails
    for tool in BLOCKED:
        assert f"`{tool}`" in guardrails


def test_skill_body_carries_every_blocked_tool():
    body = _generate_rule_content(SERVER, ENTRY)
    assert "## Verbotene Tools (ABSOLUT — keine Ausnahmen)" in body
    for tool in BLOCKED:
        assert f"- `{tool}`" in body


def test_skill_body_has_no_allowed_tool_table_after_migration():
    """``allowed_tools`` is empty: domains come from the role, not the catalog."""
    body = _generate_rule_content(SERVER, ENTRY)
    assert "## Erlaubte Tools" not in body
    assert f"`mcp__{SERVER}__requirement.get`" not in body


def test_consumers_do_not_expand_allowed_domains():
    """Domains are a role concern; a server-level domain list must not leak."""
    entry = {
        "tools": {
            "allowed_tools": [],
            "blocked_tools": [],
            "allowed_domains": ["admin", "permissions"],
        }
    }
    assert build_mcp_deny_rules({"x": entry}, ["x"]) == []
    guardrails = build_mcp_guardrails_list({"x": entry}, ["x"])
    assert "admin" not in guardrails and "permissions" not in guardrails
    assert "## Erlaubte Tools" not in _generate_rule_content("x", entry)


def test_legacy_blocked_key_is_no_longer_read():
    """A legacy-only entry contributes nothing; --validate flags the key."""
    entry = {"tools": {"allowed": ["requirement.get"],
                       "blocked": ["workspace.delete"]}}
    assert build_mcp_deny_rules({"x": entry}, ["x"]) == []
    assert "workspace.delete" not in build_mcp_guardrails_list({"x": entry}, ["x"])
    assert "workspace.delete" not in _generate_rule_content("x", entry)
