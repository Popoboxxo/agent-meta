"""The three ``blocked`` consumers survive the key rename (SPEC IC-2, AC-11).

``tools.blocked_tools`` is the block source for the native deny rules, the
always-on guardrail list and the generated MCP skill body. None of the three may
interpret ``allowed_domains`` (domains are a role concern). The key rename is
backwards compatible (SPEC IC-1): a catalog entry that only carries the legacy
``tools.blocked`` keeps blocking, and an entry with both key forms blocks the
union — a rename must never silently unblock a tool. ``--validate`` warns about
the legacy-only form and errors on the ambiguous mixed form.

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
from lib.registry_query import (  # noqa: E402
    blocked_tools_of,
    build_mcp_guardrails_list,
    load_mcp_registry,
)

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


def test_legacy_blocked_key_still_blocks_in_all_three_consumers():
    """IC-1: a legacy-only entry keeps blocking -- the rename unblocks nothing.

    This is the backward-compatibility contract for consumer/project catalogs
    that were never migrated to ``tools.blocked_tools``.
    """
    entry = {"tools": {"allowed": ["requirement.get"],
                       "blocked": ["workspace.delete"]}}
    assert build_mcp_deny_rules({"x": entry}, ["x"]) == ["mcp__x__workspace.delete"]
    assert "`workspace.delete`" in build_mcp_guardrails_list({"x": entry}, ["x"])
    assert "`workspace.delete`" in _generate_rule_content("x", entry)
    assert blocked_tools_of(entry) == ["workspace.delete"]


def test_both_key_forms_block_the_union():
    """Both keys present -> union, so neither surface silently wins."""
    entry = {"tools": {"blocked_tools": ["workspace.close"],
                       "blocked": ["workspace.delete"]}}
    assert blocked_tools_of(entry) == ["workspace.close", "workspace.delete"]
    assert build_mcp_deny_rules({"x": entry}, ["x"]) == [
        "mcp__x__workspace.close", "mcp__x__workspace.delete",
    ]
    guardrails = build_mcp_guardrails_list({"x": entry}, ["x"])
    assert "`workspace.close`" in guardrails and "`workspace.delete`" in guardrails
    body = _generate_rule_content("x", entry)
    assert "`workspace.close`" in body and "`workspace.delete`" in body


def test_legacy_blocked_key_survives_a_project_scoped_catalog(tmp_path):
    """Regression (CI): a consumer ``.meta-config/plugin-catalog.yaml`` that
    still uses ``tools.blocked`` must reach the rendered guardrail body.

    Shape of the failing fixture in ``test_shared_skills_conflict.py``: the
    project root overrides one server with the legacy key only.
    """
    project_root = tmp_path / "consumer"
    (project_root / ".meta-config").mkdir(parents=True)
    (project_root / ".meta-config" / "plugin-catalog.yaml").write_text(
        "plugins:\n"
        "  home-assistant:\n"
        "    tools:\n"
        "      blocked:\n"
        "      - consumer-only-tool\n",
        encoding="utf-8",
    )
    config = {"plugins": {"home-assistant": {"enabled": True}}}
    registry = load_mcp_registry(_REPO_ROOT, config, project_root)
    assert registry["home-assistant"]["tools"]["blocked"] == ["consumer-only-tool"]
    guardrails = build_mcp_guardrails_list(registry, ["home-assistant"])
    assert "`consumer-only-tool`" in guardrails
    rules = build_mcp_deny_rules(registry, ["home-assistant"])
    assert "mcp__home-assistant__consumer-only-tool" in rules
    # The override deep-merges: the shipped blocked_tools of that entry stay
    # enforced next to the consumer's legacy entry (union, nothing dropped).
    shipped = (
        yaml.safe_load((_REPO_ROOT / "config" / "plugin-catalog.yaml").read_text(
            encoding="utf-8"))["plugins"]["home-assistant"]["tools"]["blocked_tools"]
    )
    for tool in shipped:
        assert f"mcp__home-assistant__{tool}" in rules
