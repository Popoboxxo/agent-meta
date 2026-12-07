"""Role tool-domain sets, generator wiring and the IC-4 precedence matrix.

SPEC ``SPEC-REQOGNILOOM-ACTIVATION-2026-12-07`` IC-4/IC-5, AC-2/AC-9/AC-10.
Per-role tool counts are measured from the vendored tag manifest (318 tools) and
pinned as a change detector: a manifest update that silently widens or narrows a
role fails here instead of changing the generated frontmatter unnoticed.

Run: python3 -m pytest tests/test_mcp_role_domains.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.agent_sync import resolve_mcp_tools_for_role, sync_agents_for_provider  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.mcp_manifest import ManifestDomainError, load_manifest  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.roles import load_roles_config  # noqa: E402

SERVER = "reqogniloom"

#: The six binding role sets (IC-4) and their tag-baseline tool counts.
ROLE_SETS = {
    "requirements": {"domains": ["requirement", "needs", "traceability"],
                     "allow_write": True, "tools": 30},
    "validator": {"domains": ["requirement", "traceability", "test"],
                  "allow_write": False, "tools": 11},
    "planner": {"domains": ["requirement", "architecture", "work_item", "milestone"],
                "allow_write": True, "tools": 40},
    "concept-specifier": {"domains": ["requirement", "architecture", "glossary"],
                          "allow_write": True, "tools": 31},
    "concept-architect": {"domains": ["architecture", "requirement", "adr", "risk"],
                          "allow_write": True, "tools": 38},
    "knowledge-querier": {"domains": ["artifact", "requirement", "glossary", "summary"],
                          "allow_write": False, "tools": 10},
}


def _config(**extra) -> dict:
    config = {"plugins": {SERVER: {"enabled": True}}}
    config.update(extra)
    return config


def _tools(role: str, **extra) -> list[str]:
    return resolve_mcp_tools_for_role(role, _config(**extra), _REPO_ROOT)


# --- role defaults ----------------------------------------------------------


@pytest.mark.parametrize("role", sorted(ROLE_SETS))
def test_role_defaults_declare_the_binding_domains(role):
    cfg = load_roles_config(_REPO_ROOT)["roles"][role]
    assert cfg.get("mcp-servers") == [SERVER]
    assert cfg.get("mcp-tool-domains", {}).get(SERVER) == ROLE_SETS[role]["domains"]
    assert (
        cfg.get("mcp-allow-write", {}).get(SERVER) is ROLE_SETS[role]["allow_write"]
    )


@pytest.mark.parametrize("role", sorted(ROLE_SETS))
def test_effective_tool_count_matches_the_tag_manifest(role):
    tools = _tools(role)
    assert len(tools) == ROLE_SETS[role]["tools"], sorted(tools)
    assert len(set(tools)) == len(tools)


@pytest.mark.parametrize("role", sorted(ROLE_SETS))
def test_only_namespaced_manifest_tools_are_bound(role):
    import yaml

    manifest = load_manifest(_REPO_ROOT, SERVER)
    names = {tool["name"] for tool in manifest["tools"]}
    catalog = yaml.safe_load(
        (_REPO_ROOT / "config" / "plugin-catalog.yaml").read_text(encoding="utf-8")
    )
    blocked = set(catalog["plugins"][SERVER]["tools"]["blocked_tools"])
    for tool in _tools(role):
        assert tool.startswith(f"mcp__{SERVER}__")
        bare = tool.split("__", 2)[2]
        assert bare in names, tool
        assert bare not in blocked, tool


@pytest.mark.parametrize("role", ["validator", "knowledge-querier"])
def test_read_only_roles_never_bind_a_write_tool(role):
    manifest = load_manifest(_REPO_ROOT, SERVER)
    write_tools = {
        f"mcp__{SERVER}__{tool['name']}"
        for tool in manifest["tools"] if tool.get("is_write")
    }
    assert not write_tools & set(_tools(role))
    assert _tools(role)


def test_unlisted_role_gets_no_reqogniloom_tools():
    assert _tools("developer") == []


# --- IC-4 precedence matrix -------------------------------------------------

# level 1 — project deactivation wins over every declaration.
def test_project_deactivation_wins_over_domains():
    config = {
        "plugins": {SERVER: {"enabled": False}},
        "mcp-role-tool-overrides": {"requirements": {SERVER: ["requirement"]}},
    }
    assert resolve_mcp_tools_for_role(
        "requirements", config, _REPO_ROOT
    ) == []


# level 2 — project tool override replaces the role domains completely.
def test_project_tool_override_replaces_the_domains():
    tools = _tools(
        "requirements",
        **{"mcp-role-tool-overrides": {"requirements": {SERVER: ["glossary"]}}},
    )
    prefixes = {tool.split("__", 2)[2].split(".", 1)[0] for tool in tools}
    assert prefixes == {"glossary"}
    assert len(tools) == 7  # the glossary domain alone
    assert f"mcp__{SERVER}__requirement.get" not in tools


def test_empty_project_tool_override_disables_the_server():
    tools = _tools(
        "requirements",
        **{"mcp-role-tool-overrides": {"requirements": {SERVER: []}}},
    )
    assert tools == []


# level 3 — project server override replaces mcp-servers.
def test_project_server_override_wins_over_role_defaults():
    assert resolve_mcp_tools_for_role(
        "requirements", _config(**{"mcp-role-overrides": {"requirements": []}}),
        _REPO_ROOT,
    ) == []

    tools = _tools(
        "developer",
        **{
            "mcp-role-overrides": {"developer": [SERVER]},
            "mcp-role-tool-overrides": {"developer": {SERVER: ["summary"]}},
        },
    )
    assert tools == [
        f"mcp__{SERVER}__summary.get", f"mcp__{SERVER}__summary.refresh",
    ]


# level 5 — the catalog block always beats an allowed domain.
def test_catalog_block_wins_over_an_allowed_domain():
    tools = _tools(
        "planner",
        **{"mcp-role-tool-overrides": {"planner": {SERVER: ["workspace"]}}},
    )
    assert f"mcp__{SERVER}__workspace.get_context" in tools
    for blocked in ("workspace.close", "workspace.reactivate", "workspace.delete",
                    "workspace.llm_system_prompt"):
        assert f"mcp__{SERVER}__{blocked}" not in tools


def test_role_blocked_tools_sharpen_the_server_block(monkeypatch):
    """The optional role-level ``mcp-blocked-tools`` adds to the server block."""
    import lib.roles as roles_module

    real = roles_module.load_roles_config

    def patched(root):
        data = real(root)
        data = {**data, "roles": {**data["roles"]}}
        planner = dict(data["roles"]["planner"])
        planner["mcp-blocked-tools"] = {SERVER: ["requirement.outdate"]}
        data["roles"]["planner"] = planner
        return data

    monkeypatch.setattr(roles_module, "load_roles_config", patched)
    tools = _tools(
        "planner",
        **{"mcp-role-tool-overrides": {"planner": {SERVER: ["requirement"]}}},
    )
    assert f"mcp__{SERVER}__requirement.outdate" not in tools
    assert f"mcp__{SERVER}__requirement.get" in tools


# --- fail-closed generator path --------------------------------------------


def test_unknown_domain_raises_in_the_resolver():
    with pytest.raises(ManifestDomainError, match="bogus"):
        _tools(
            "requirements",
            **{"mcp-role-tool-overrides": {"requirements": {SERVER: ["bogus"]}}},
        )


# --- generated frontmatter (AC-10) -----------------------------------------

SIX = sorted(ROLE_SETS)


def _render(tmp_path: Path, config: dict) -> tuple[Path, SyncLog]:
    provider_config = load_providers_config(_REPO_ROOT)
    log = SyncLog()
    config = {"project": {"name": "PRB-render"}, **config}
    sync_agents_for_provider(
        _REPO_ROOT, tmp_path, config, {"COMMUNICATION_LANGUAGE": "Deutsch"},
        log, dry_run=False, provider="Claude", provider_config=provider_config,
    )
    return tmp_path / ".claude" / "agents", log


def test_generated_frontmatter_binds_the_effective_set(tmp_path):
    config = _config(roles=SIX, platforms=[], **{"knowledge-engine": {"enabled": True}})
    agents_dir, log = _render(tmp_path, config)
    assert log.errors == []
    for role in SIX:
        text = (agents_dir / f"{role}.md").read_text(encoding="utf-8")
        bound = sorted({
            name for name in text.split() if name.startswith(f"mcp__{SERVER}__")
        })
        assert len(bound) == ROLE_SETS[role]["tools"], (role, bound)
        assert sorted(_tools(role)) == bound


def test_generated_frontmatter_of_other_roles_stays_clean(tmp_path):
    config = _config(roles=SIX, platforms=[], **{"knowledge-engine": {"enabled": True}})
    agents_dir, _ = _render(tmp_path, config)
    for path in agents_dir.glob("*.md"):
        if path.stem in SIX:
            continue
        assert f"mcp__{SERVER}__" not in path.read_text(encoding="utf-8"), path.name


def test_broken_domain_degrades_the_role_to_no_tools(tmp_path):
    config = _config(
        roles=SIX,
        platforms=[],
        **{
            "knowledge-engine": {"enabled": True},
            "mcp-role-tool-overrides": {"requirements": {SERVER: ["bogus_domain"]}},
        },
    )
    agents_dir, log = _render(tmp_path, config)
    assert any("mcp.manifest-domain" in warning for warning in log.warnings)
    assert log.errors == []
    text = (agents_dir / "requirements.md").read_text(encoding="utf-8")
    assert f"mcp__{SERVER}__" not in text
    # The healthy roles are untouched by the broken one.
    planner = (agents_dir / "planner.md").read_text(encoding="utf-8")
    assert planner.count(f"mcp__{SERVER}__") >= ROLE_SETS["planner"]["tools"]
