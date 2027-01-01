"""Call-site contract for the ``template_roles`` / ``warn_sink`` parameters.

Builders called without explicit template roles must resolve the generatable
set lazily and never raise ``ValueError``; the parameters are passed through
the whole chain ``get_active_agents_data`` → ``get_intent_routing_table`` →
``build_routing_tool_definition`` → ``build_routing_tool_definitions_for_providers``.
"""
from __future__ import annotations

import ast
from pathlib import Path

from scripts.lib.agents import (
    build_agent_hints,
    build_agent_table,
    build_routing_tool_definition,
    build_routing_tool_definitions_for_providers,
)
from scripts.lib.delegation_table import (
    get_active_agents_data,
    get_intent_routing_table,
    get_routing_rules,
)
from scripts.lib.roles import resolve_active_roles, resolve_template_roles

_AGENT_META_ROOT = Path(".")


def test_call_sites_resolve_lazily_without_value_error():
    assert get_routing_rules(_AGENT_META_ROOT, {}, {})["target_agents"]
    assert get_active_agents_data(_AGENT_META_ROOT, {}, {})
    assert get_intent_routing_table(_AGENT_META_ROOT, {}, {})
    assert build_agent_hints({}, _AGENT_META_ROOT)
    assert build_agent_table({}, _AGENT_META_ROOT)[0]
    assert build_routing_tool_definition(_AGENT_META_ROOT, {}, {})


def test_routing_definition_enum_matches_data_layer():
    definition = build_routing_tool_definition(_AGENT_META_ROOT, {}, {})
    enum = definition["tool"]["input_schema"]["properties"]["target_agent"]["enum"]
    assert enum == get_routing_rules(_AGENT_META_ROOT, {}, {})["target_agents"]


def test_intent_routing_table_accepts_template_roles_and_sink():
    template_roles = resolve_template_roles(_AGENT_META_ROOT, {})
    sink: list[str] = []
    table = get_intent_routing_table(
        _AGENT_META_ROOT,
        {},
        {},
        template_roles=template_roles,
        warn_sink=sink,
    )
    assert table
    assert sink == sorted(set(sink))


def test_provider_builder_passes_sink_through():
    config: dict = {}
    template_roles = resolve_template_roles(_AGENT_META_ROOT, config)
    layer2 = resolve_active_roles(
        _AGENT_META_ROOT,
        config,
        require_template=True,
        template_roles=template_roles,
    )
    dropped = sorted(layer2)[0]
    sink: list[str] = []
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT,
        config,
        {},
        ["Claude"],
        template_roles=template_roles - {dropped},
        warn_sink=sink,
    )
    assert f"active role without template: {dropped}" in sink
    assert "Claude" in rendered


_MODEL_CONSUMERS = {
    "get_routing_rules",
    "build_routing_tool_definition",
    "build_routing_tool_definitions_for_providers",
    "build_direct_dispatch_section",
    "render_routing_detail",
}


def test_every_scripts_call_passes_the_model():
    """AC-7: a call without ``model`` would silently drop the project overrides."""
    seen, missing = set(), []
    for path in sorted((_AGENT_META_ROOT / "scripts").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", None))
            if name in _MODEL_CONSUMERS:
                seen.add(name)
                if "model" not in {keyword.arg for keyword in node.keywords}:
                    missing.append(f"{path}:{node.lineno} {name}")
    assert seen == _MODEL_CONSUMERS
    assert missing == []


def test_get_active_agents_data_ignores_overrides():
    """AC-9: the agent table of the entry files stays independent of overrides."""
    config = {"routing-overrides": {"roles": {
        "tester": {"addressability": "name_only", "name_only_reason": "by name"}}}}
    assert (get_active_agents_data(_AGENT_META_ROOT, config, {}, include_name_only=False)
            == get_active_agents_data(_AGENT_META_ROOT, {}, {}, include_name_only=False))


def test_get_active_agents_data_ignores_project_skill_and_extension_fragments():
    """AC-9: project roles, skills and extensions never enter the entry table."""
    config = {
        "project-roles": {"auditor": {
            "short_desc": "audits one contract",
            "routing": {"schema": 1, "addressability": "keyword",
                        "triggers": ["Vertragsprüfung"],
                        "examples": ["Prüfe den Vertrag."]}}},
        "routing-extensions": {"schema": 1, "roles": {
            "tester": {"triggers": ["Regressionslauf"]}}},
        "external-skills": {"home-organization": {"enabled": True}},
    }
    assert (get_active_agents_data(_AGENT_META_ROOT, config, {}, include_name_only=False)
            == get_active_agents_data(_AGENT_META_ROOT, {}, {}, include_name_only=False))
