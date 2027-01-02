"""Structured intent-routing tool definitions (issue #264).

Covers the generation-side pipeline introduced by #264:

- ``delegation_table.get_routing_rules()`` — data layer (activation filters,
  routing_patterns resolution, orchestrator exclusion, pipeline routes).
- ``agents.build_routing_tool_definition()`` — provider-neutral tool definition.
- ``agents.render_routing_tool_definition()`` — mechanism-keyed format
  serialization (json / yaml_text_block, same value domain as the existing
  ``handoff_format`` capability key).
- ``agents.build_routing_tool_definitions_for_providers()`` — per-provider
  emission driven purely by config capability keys.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from scripts.lib.agents import (
    ROUTING_TOOL_NAME,
    build_routing_tool_definition,
    build_routing_tool_definitions_for_providers,
    render_routing_tool_definition,
)
from scripts.lib.delegation_table import get_routing_rules
from scripts.lib.roles import load_roles_config
from scripts.lib.routing_source import load_routed_roles

_AGENT_META_ROOT = Path(".")

# Standard flag set used by the existing delegation-table tests: SE cascade,
# knowledge engine and developer tiers disabled → those roles stay filtered out.
_BASE_VARIABLES: dict = {
    "SE_ENABLED": "false",
    "VALIDATOR_ENABLED": "true",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "DEVELOPER_TIERS_ENABLED": "false",
}


# ---------------------------------------------------------------------------
# Config data integrity (guards the routing_patterns migration itself)
# ---------------------------------------------------------------------------

def test_role_defaults_keep_keywords_in_a_single_source():
    """IC-15 Nr. 15: keywords live only in ``routing_patterns.keywords``."""
    roles = load_roles_config(_AGENT_META_ROOT)["roles"]
    offenders = sorted(
        role for role, info in roles.items()
        if "intent_keywords" in (info.get("routing") or {})
    )
    assert offenders == [], (
        "routing.intent_keywords must not exist - single source is "
        f"routing_patterns.keywords; offenders: {offenders}"
    )


def test_roles_without_routing_stay_patternless():
    """Non-keyword roles carry the new ``addressability`` semantics (AC A5).

    Migrated for SPEC dynamic-routing-template-slimming: previously this pinned
    four patternless roles. Now ``openscad-developer`` HAS real routing_patterns
    (addressability keyword), ``intern-developer``/``principal-developer`` are
    ``name_only`` (reason required, no patterns) and ``orchestrator`` is
    ``excluded``. ``provider-expert`` is registered as ``name_only`` per SPEC
    ROUTING-LANGUAGE-779-780 D-H5 (wrapper base, explicit name dispatch only).
    Only keyword roles may carry a routable patterns block.
    """
    roles = load_routed_roles(_AGENT_META_ROOT)

    for role in ("intern-developer", "orchestrator", "principal-developer"):
        assert not (roles[role]["routing"].get("triggers")
                    or roles[role]["routing"].get("examples"))

    openscad = roles["openscad-developer"]
    assert openscad["routing"]["addressability"] == "keyword"
    assert (openscad["routing"].get("triggers")
            or openscad["routing"].get("examples"))

    for role in ("intern-developer", "principal-developer", "provider-expert"):
        routing = roles[role]["routing"]
        assert routing["addressability"] == "name_only"
        assert routing["name_only_reason"].strip()
        assert not (routing.get("triggers") or routing.get("examples"))

    assert roles["orchestrator"]["routing"]["addressability"] == "excluded"


# ---------------------------------------------------------------------------
# get_routing_rules — data layer
# ---------------------------------------------------------------------------

def test_get_routing_rules_excludes_orchestrator_and_inactive_groups():
    # ``validator`` is a config-only gate (activation_groups.validator:
    # roles_membership any ["validator"]); VALIDATOR_ENABLED is not a gate source
    # anymore (RVW-24). Drive the membership through the project config fixture.
    config = {"roles": ["validator"]}
    rules = get_routing_rules(_AGENT_META_ROOT, config, dict(_BASE_VARIABLES))
    enum = rules["target_agents"]
    assert "orchestrator" not in enum, "anti-recursion: no self-route target"
    assert not [n for n in enum if n.startswith("se-")]
    assert not [n for n in enum if n.startswith("knowledge-")]
    assert "junior-developer" not in enum
    assert "senior-developer" not in enum
    assert "principal-developer" not in enum
    assert "validator" in enum
    assert not [r["agent"] for r in rules["rules"] if r["agent"] == "orchestrator"]


def test_validator_gate_is_config_driven():
    """Complement to the migrated validator assertion: the gate itself is
    resolved from ``roles_membership`` config, not from the legacy variable."""
    from scripts.lib.roles import resolve_activation_gates

    assert resolve_activation_gates(_AGENT_META_ROOT, {})["validator"]["enabled"] is False
    assert resolve_activation_gates(
        _AGENT_META_ROOT, {"roles": ["validator"]}
    )["validator"]["enabled"] is True


def test_get_routing_rules_respects_roles_whitelist():
    config = {"roles": ["developer", "tester"]}
    rules = get_routing_rules(_AGENT_META_ROOT, config, dict(_BASE_VARIABLES))
    assert rules["target_agents"] == ["developer", "tester"]
    assert {r["agent"] for r in rules["rules"]} == {"developer", "tester"}


def test_get_routing_rules_includes_role_metadata():
    rules = get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))
    dev = next(r for r in rules["rules"] if r["agent"] == "developer")
    assert dev["tier"] == "required"
    assert dev["parallel"] is True
    assert dev["orchestrator_only"] is False
    # Derived from the config so future keyword sharpening does not re-pin this test.
    expected_keywords = (load_routed_roles(_AGENT_META_ROOT)["developer"]
                         ["routing"]["triggers"])
    assert dev["keywords"] == expected_keywords
    assert dev["examples"]
    assert dev["output_contract"] == "dev-result-v1"
    assert "task-spec-v1" in dev["input_contracts"]
    triage = next(r for r in rules["rules"] if r["agent"] == "bug-feature-analyzer")
    assert triage["orchestrator_only"] is True
    # Patternless escalation role: in the enum (dispatchable through the
    # escalation gate) but without a keyword rule. ``developer_tiers`` is a
    # config-driven group (roles_membership all junior+senior) — enabled via
    # the project role list, not the legacy variable gate (RVW-14).
    with_tiers = get_routing_rules(
        _AGENT_META_ROOT,
        {"roles": ["junior-developer", "senior-developer", "principal-developer"]},
        dict(_BASE_VARIABLES),
    )
    assert "principal-developer" in with_tiers["target_agents"]
    assert not [r for r in with_tiers["rules"] if r["agent"] == "principal-developer"]


def test_get_routing_rules_sorted_and_deterministic():
    a = get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))
    b = get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))
    assert a == b
    assert a["target_agents"] == sorted(a["target_agents"])
    rule_agents = [r["agent"] for r in a["rules"]]
    assert rule_agents == sorted(rule_agents)


def test_get_routing_rules_pipeline_routes():
    pipelines = {
        "feature-lifecycle": {"signal_keywords": ["Feature implementieren", "neues Feature"]},
        "quick-fix": {"signal_keywords": ["Bug fixen"]},
        "empty-pipeline": {"signal_keywords": []},
    }
    rules = get_routing_rules(
        _AGENT_META_ROOT, {}, dict(_BASE_VARIABLES), pipelines=pipelines
    )
    assert rules["pipelines"] == [
        {"route": "pipeline", "pipeline": "feature-lifecycle",
         "keywords": ["Feature implementieren", "neues Feature"]},
        {"route": "pipeline", "pipeline": "quick-fix", "keywords": ["Bug fixen"]},
    ]
    # Default pipelines=None keeps the artifact pipeline-free (backward compat).
    assert get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))["pipelines"] == []


def test_get_routing_rules_ignores_legacy_intent_keywords(tmp_path):
    """IC-15 Nr. 15: only routing_patterns.keywords route; legacy is ignored."""
    root = tmp_path
    (root / "config").mkdir()
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n"
        "  legacy-role:\n"
        "    model: fast\n"
        "    workflow_tier: required\n"
        "    routing:\n"
        "      addressability: name_only\n"
        "      name_only_reason: probe\n"
        "      intent_keywords:\n"
        "      - Legacy-Keyword\n"
        "      parallel: true\n"
        "  explicit-role:\n"
        "    model: fast\n"
        "    workflow_tier: optional\n"
        "    routing:\n"
        "      addressability: keyword\n"
        "  patternless-role:\n"
        "    model: fast\n"
        "    routing:\n"
        "      addressability: name_only\n"
        "      name_only_reason: probe\n",
        encoding="utf-8",
    )
    (root / "config" / "routing").mkdir()
    (root / "config" / "routing" / "manifest.yaml").write_text(
        "schema: 1\n"
        "intents: {}\n"
        "roles:\n"
        "  explicit-role:\n"
        "    triggers: [Explicit-Keyword]\n"
        "    examples: [\"Nutze den explicit-role.\"]\n",
        encoding="utf-8",
    )
    variables = {k: "false" for k in _BASE_VARIABLES}
    template_roles = {"legacy-role", "explicit-role", "patternless-role"}
    rules = get_routing_rules(root, {}, variables, template_roles=template_roles)
    agents = {r["agent"]: r for r in rules["rules"]}
    assert "legacy-role" not in agents, "legacy intent_keywords must not route"
    assert agents["explicit-role"]["keywords"] == ["Explicit-Keyword"]
    assert agents["explicit-role"]["examples"]
    assert "legacy-role" in rules["target_agents"]
    assert "patternless-role" in rules["target_agents"]
    assert "patternless-role" not in agents


def test_get_routing_rules_language_param_is_threaded(tmp_path):
    """Design C (#780): ``language`` selects language-tagged examples; flat
    lists stay a no-op passthrough and keywords stay language-neutral."""
    root = tmp_path
    (root / "config").mkdir()
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n"
        "  flat-role:\n"
        "    model: fast\n"
        "    workflow_tier: optional\n"
        "    routing:\n"
        "      addressability: keyword\n"
        "  tagged-role:\n"
        "    model: fast\n"
        "    workflow_tier: optional\n"
        "    routing:\n"
        "      addressability: keyword\n",
        encoding="utf-8",
    )
    (root / "config" / "routing").mkdir()
    (root / "config" / "routing" / "manifest.yaml").write_text(
        "schema: 1\n"
        "intents: {}\n"
        "roles:\n"
        "  flat-role:\n"
        "    triggers: [Canonical-Keyword]\n"
        "    examples: [\"Flat example.\"]\n"
        "  tagged-role:\n"
        "    triggers: [Canonical-Keyword]\n"
        "    examples:\n"
        "      en: [\"English example.\"]\n"
        "      de: [\"Deutsches Beispiel.\"]\n",
        encoding="utf-8",
    )
    variables = {k: "false" for k in _BASE_VARIABLES}
    template_roles = {"flat-role", "tagged-role"}

    def rules_for(language):
        data = get_routing_rules(
            root, {}, variables, template_roles=template_roles, language=language
        )
        return {r["agent"]: r for r in data["rules"]}

    en = rules_for("English")
    de = rules_for("Deutsch")
    # Flat list: identical regardless of language (passthrough no-op).
    assert en["flat-role"]["examples"] == ["Flat example."]
    assert de["flat-role"]["examples"] == ["Flat example."]
    # Keywords stay canonical/language-neutral in both.
    assert en["tagged-role"]["keywords"] == ["Canonical-Keyword"]
    assert de["tagged-role"]["keywords"] == ["Canonical-Keyword"]
    # Language-tagged examples resolve per language.
    assert en["tagged-role"]["examples"] == ["English example."]
    assert de["tagged-role"]["examples"] == ["Deutsches Beispiel."]
    # Unknown language falls back deterministically to the first variant.
    unknown = rules_for("Klingon")
    assert unknown["tagged-role"]["examples"] == ["English example."]
    # Default (no language arg) does not crash and yields a flat passthrough.
    default = get_routing_rules(
        root, {}, variables, template_roles=template_roles
    )
    default_agents = {r["agent"]: r for r in default["rules"]}
    assert default_agents["flat-role"]["examples"] == ["Flat example."]


# Pilot selection for AC3 (SPEC-ROUTING-LANGUAGE-779-780, S3 / O1):
# the spec fixes only the STRUCTURAL criterion — a role with an existing
# routing_patterns block whose flat examples list is migrated to a
# language-tagged {"Deutsch": [...], "English": [...]} mapping. Names/count are
# left open (O1), so `tester` is chosen as a representative keyword role: it
# satisfies the criterion and is not bound by an exact-example pin in the
# frozen regression suite (unlike `developer`, pinned in
# tests/test_routing_lines_compact.py::test_compact_default_renders_lines_instead_of_tool_json).
# Exactly one role carries the mapping because KNOWN_EXAMPLE_OVERLAPS is frozen
# empty and the overlap detector counts the mapping keys ("Deutsch"/"English")
# as example tokens — a second mapping role would create a new uncontrolled
# overlap.
_PILOT_ROLES = ("tester",)


def test_pilot_roles_render_language_specific_examples():
    """AC3 (#779 IT-4 / #780): pilot roles resolve distinct DE/EN examples from
    the same canonical, language-neutral keyword source."""
    roles = load_routed_roles(_AGENT_META_ROOT)
    pilot_roles = [
        name for name in _PILOT_ROLES
        if isinstance((roles[name].get("routing") or {}).get("examples"), dict)
    ]
    assert pilot_roles == list(_PILOT_ROLES), (
        "every pilot role must carry a language-tagged examples mapping"
    )

    config = {"roles": pilot_roles}
    by_language = {
        language: {
            rule["agent"]: rule
            for rule in get_routing_rules(
                _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), language=language
            )["rules"]
        }
        for language in ("Deutsch", "English")
    }
    for name in pilot_roles:
        de = by_language["Deutsch"][name]
        en = by_language["English"][name]
        assert de["examples"] and en["examples"], f"{name}: empty language variant"
        assert de["examples"] != en["examples"], f"{name}: DE/EN examples identical"
        assert de["keywords"], f"{name}: pilot must be keyword-routable"
        assert de["keywords"] == en["keywords"], (
            f"{name}: keywords changed with the language"
        )


# ---------------------------------------------------------------------------
# build_routing_tool_definition — neutral tool definition
# ---------------------------------------------------------------------------

def test_build_routing_tool_definition_shape():
    definition = build_routing_tool_definition(
        _AGENT_META_ROOT, {}, dict(_BASE_VARIABLES)
    )
    assert definition["tool"]["name"] == ROUTING_TOOL_NAME
    schema = definition["tool"]["input_schema"]
    assert schema["required"] == ["intent", "target_agent"]
    enum = schema["properties"]["target_agent"]["enum"]
    assert enum == get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))["target_agents"]
    assert "orchestrator" not in enum
    assert definition["routing"]["rules"]
    # Deterministic/idempotent output (two calls → equal dicts).
    assert definition == build_routing_tool_definition(
        _AGENT_META_ROOT, {}, dict(_BASE_VARIABLES)
    )


def test_build_routing_tool_definition_embeds_pipelines():
    pipelines = {"quick-fix": {"signal_keywords": ["Bug fixen"]}}
    definition = build_routing_tool_definition(
        _AGENT_META_ROOT, {}, dict(_BASE_VARIABLES), pipelines=pipelines
    )
    assert definition["routing"]["pipelines"] == [
        {"route": "pipeline", "pipeline": "quick-fix", "keywords": ["Bug fixen"]}
    ]


# ---------------------------------------------------------------------------
# render_routing_tool_definition — format dispatch
# ---------------------------------------------------------------------------

def _sample_definition() -> dict:
    return build_routing_tool_definition(
        _AGENT_META_ROOT, {"roles": ["developer", "tester"]}, dict(_BASE_VARIABLES)
    )


def test_render_json_round_trip():
    definition = _sample_definition()
    rendered = render_routing_tool_definition(definition, "json")
    assert json.loads(rendered) == definition
    assert f'"name":"{ROUTING_TOOL_NAME}"' in rendered


def test_render_json_is_compact_single_line():
    """G7 (#1161): the json render drops indentation/whitespace — same data,
    no newline inside the payload, >=25% smaller than an indent=2 dump."""
    definition = _sample_definition()
    rendered = render_routing_tool_definition(definition, "json")
    pretty = json.dumps(definition, indent=2, ensure_ascii=False) + "\n"
    assert json.loads(rendered) == json.loads(pretty)
    assert rendered.endswith("\n") and "\n" not in rendered[:-1]
    assert len(rendered.encode("utf-8")) <= 0.75 * len(pretty.encode("utf-8"))


def test_render_yaml_text_block_round_trip():
    definition = _sample_definition()
    rendered = render_routing_tool_definition(definition, "yaml_text_block")
    assert yaml.safe_load(rendered) == definition


def test_render_unknown_format_fails_closed():
    with pytest.raises(ValueError) as excinfo:
        render_routing_tool_definition(_sample_definition(), "xml_tool")
    message = str(excinfo.value)
    assert "xml_tool" in message
    assert "json" in message and "yaml_text_block" in message
    # No provider names may leak into the mechanism-key error.
    assert "Claude" not in message and "Opencode" not in message


# ---------------------------------------------------------------------------
# build_routing_tool_definitions_for_providers — config-driven emission
# ---------------------------------------------------------------------------

def test_build_for_providers_follows_handoff_format_capability():
    # format: json pins the legacy tool-envelope path this test is about
    # (compact is the default since PR 4.1).
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT,
        {"roles": ["developer", "tester"], "routing-overrides": {"format": "json"}},
        dict(_BASE_VARIABLES),
        providers=["Claude", "Continue", "Codex", "KimiCode"],
    )
    definition = _sample_definition()

    def _without_name_index(payload):
        return {**payload, "routing": {
            k: v for k, v in payload["routing"].items() if k != "name_index"
        }}

    # roster_in_harness=true → name_index dropped (AC-R3); false → full.
    assert json.loads(rendered["Claude"]) == _without_name_index(definition)
    assert json.loads(rendered["Codex"]) == _without_name_index(definition)
    assert yaml.safe_load(rendered["Continue"]) == definition
    assert yaml.safe_load(rendered["KimiCode"]) == _without_name_index(definition)
    # Format differences come from config only — same payload, different envelope.
    assert rendered["Claude"] != rendered["Continue"]


def test_build_for_providers_unknown_provider_fails_soft():
    """Missing capability entry → "" (PAL missing-definition semantics), not a crash."""
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, {}, dict(_BASE_VARIABLES), providers=["NotAProvider"]
    )
    assert rendered == {"NotAProvider": ""}


# ---------------------------------------------------------------------------
# compact profile branch (IC-04, Task 2b.1)
# ---------------------------------------------------------------------------

def test_compact_profile_swaps_the_tool_envelope_for_routing_lines():
    """``context-profile: compact`` + ``ROUTE_INTENT_CALLABLE=false`` renders the
    IC-04 line block instead of the json/yaml tool envelope. No ``tool{}``."""
    config = {"roles": ["developer", "tester"], "context-profile": "compact"}
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), providers=["Claude", "Continue"]
    )
    for provider in ("Claude", "Continue"):
        body = rendered[provider]
        assert not body.lstrip().startswith("{")
        assert '"tool"' not in body
        assert all("|" in line for line in body.splitlines())


def test_full_prerender_stays_the_tool_definition():
    """With format: json the per-provider render is byte-identical to the
    serialized tool definition (legacy rollback, AC-R1)."""
    config = {"roles": ["developer", "tester"], "routing-overrides": {"format": "json"}}
    definition = build_routing_tool_definition(_AGENT_META_ROOT, config, dict(_BASE_VARIABLES))
    rendered = build_routing_tool_definitions_for_providers(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), providers=["Claude", "Continue"]
    )
    # Claude has roster_in_harness=true → name_index dropped (AC-R3).
    assert json.loads(rendered["Claude"]) == {**definition, "routing": {
        k: v for k, v in definition["routing"].items() if k != "name_index"
    }}
    assert yaml.safe_load(rendered["Continue"]) == definition


# ---------------------------------------------------------------------------
# Placeholder wiring (orchestrator consolidation, roadmap phase 4b)
# ---------------------------------------------------------------------------

def test_build_variables_prerenders_intent_routing_tools_per_provider():
    """build_variables stores the provider-mapped prerender under
    ``_INTENT_ROUTING_TOOL_DEFS`` — the wiring source for the
    ``{{INTENT_ROUTING_TOOLS}}`` placeholder in orchestrator.md. The
    prerender covers every active provider of this repo's own config."""
    from scripts.lib.config import build_variables, load_config

    config = load_config(_AGENT_META_ROOT / ".meta-config" / "project.yaml")
    # Pin the legacy envelope so the prerender is parseable JSON (compact is
    # the default since PR 4.1).
    config["routing-overrides"] = {"format": "json"}
    variables, unmapped = build_variables(config, _AGENT_META_ROOT, _AGENT_META_ROOT)
    assert [w for w in unmapped
            if not w.startswith("routing.security-role-inactive:")] == [], unmapped
    prerender = variables["_INTENT_ROUTING_TOOL_DEFS"]
    assert prerender, "empty prerender — resolve_providers returned no provider"
    for provider, text in prerender.items():
        assert isinstance(text, str), f"{provider}: non-string prerender"
    # At least one json-format provider (Opencode is active in this config)
    # must carry a parseable route_intent definition.
    json_providers = [p for p, t in prerender.items() if t.strip().startswith("{")]
    assert json_providers, "no json-format prerender despite active json providers"
    for provider in json_providers:
        assert json.loads(prerender[provider])["tool"]["name"] == ROUTING_TOOL_NAME


def test_build_provider_vars_resolves_intent_routing_tools(tmp_path):
    """``_build_provider_vars`` resolves ``INTENT_ROUTING_TOOLS`` for the
    provider currently being synced and shadows the prerender key over the
    shared variables dict."""
    from scripts.lib.agent_sync import _build_provider_vars

    variables = {
        "_INTENT_ROUTING_TOOL_DEFS": {"Opencode": '{"name": "route_intent"}',
                                      "Gemini": '{"name": "route_intent"}'},
        "INTENT_ROUTING_TABLE": "table",
    }
    merged = _build_provider_vars({}, "Opencode", variables, tmp_path,
                                    active_set=frozenset())
    assert merged["INTENT_ROUTING_TOOLS"] == '{"name": "route_intent"}'
    # The prerender key stays present but must not leak into a placeholder
    # value; other providers' entries remain for their own sync runs.
    assert merged["_INTENT_ROUTING_TOOL_DEFS"] == variables["_INTENT_ROUTING_TOOL_DEFS"]
    gemini_merged = _build_provider_vars({}, "Gemini", variables, tmp_path,
                                          active_set=frozenset())
    assert gemini_merged["INTENT_ROUTING_TOOLS"] != merged["INTENT_ROUTING_TOOLS"] or \
        gemini_merged is not merged


def test_build_provider_vars_empty_without_prerender(tmp_path):
    """Missing prerender key (legacy variables dicts) → "" (fail-soft)."""
    from scripts.lib.agent_sync import _build_provider_vars

    merged = _build_provider_vars({}, "Opencode", {}, tmp_path,
                                    active_set=frozenset())
    assert merged["INTENT_ROUTING_TOOLS"] == ""


def test_intent_routing_tools_placeholder_substitutes_cleanly():
    """End-to-end wiring check: the orchestrator template's
    ``{{INTENT_ROUTING_TOOLS}}`` placeholder substitutes to the rendered
    definition for every ACTIVE provider of this repo's config — no open
    placeholder and no missing-variable warning in the output. The parse
    side mirrors each provider's ``handoff_format`` (json vs
    yaml_text_block).

    The provider set is resolved from the config instead of a hardcoded
    tuple: the prerender (``_INTENT_ROUTING_TOOL_DEFS``) covers active
    providers only (see
    ``test_build_variables_prerenders_intent_routing_tools_per_provider``),
    so an inactive provider legitimately resolves to "" (fail-soft PAL
    semantics, see ``test_build_for_providers_unknown_provider_fails_soft``).
    Iterating Mammouth — deactivated in this repo's project.yaml by #695 —
    made this test compare an empty body against yaml.safe_load("") is None.
    Format-dispatch coverage for non-active handoff formats lives in
    test_render_json_round_trip / test_render_yaml_text_block_round_trip /
    test_build_for_providers_follows_handoff_format_capability.
    """
    from scripts.lib.config import build_variables, load_config
    from scripts.lib.agent_sync import _build_provider_vars
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine
    from scripts.lib.providers import load_providers_config, resolve_providers
    from scripts.lib.variables import substitute
    from scripts.lib.log import SyncLog

    config = load_config(_AGENT_META_ROOT / ".meta-config" / "project.yaml")
    # Parseable tool envelope for the format-dispatch assertions (the compact
    # default is covered in test_routing_compact_default.py).
    config["routing-overrides"] = {"format": "json"}
    variables, _ = build_variables(config, _AGENT_META_ROOT, _AGENT_META_ROOT)
    template = (_AGENT_META_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    assert "{{INTENT_ROUTING_TOOLS}}" in template, "placeholder missing from template"
    engine = DelegationSyntaxEngine(config_dir=_AGENT_META_ROOT / "config")
    provider_config = load_providers_config(_AGENT_META_ROOT)
    active_providers = resolve_providers(config, provider_config)
    assert active_providers, "no active providers resolved from this repo's config"
    # The prerender contract mirrors the active provider set exactly.
    assert set(variables["_INTENT_ROUTING_TOOL_DEFS"]) == set(active_providers)
    for provider in active_providers:
        tool_format = str(engine.get_capabilities(provider).get("handoff_format") or "")
        merged = _build_provider_vars({}, provider, variables, _AGENT_META_ROOT,
                                          active_set=frozenset())
        log = SyncLog()
        rendered = substitute(
            "before\n\n{{INTENT_ROUTING_TOOLS}}\n\nafter", merged, "test", log
        )
        assert "INTENT_ROUTING_TOOLS" not in rendered, (
            f"{provider}: placeholder left unsubstituted"
        )
        assert rendered.strip().startswith("before")
        assert rendered.strip().endswith("after")
        # The rendered body is a parseable tool definition in this provider's
        # handoff_format (json → JSON, yaml_text_block → YAML).
        body = rendered.strip().removeprefix("before").removesuffix("after").strip()
        if tool_format == "json":
            parsed = json.loads(body)
        elif tool_format == "yaml_text_block":
            parsed = yaml.safe_load(body)
        else:  # pragma: no cover — all active providers carry a known format
            pytest.fail(f"{provider}: unexpected handoff_format '{tool_format}'")
        assert parsed["tool"]["name"] == ROUTING_TOOL_NAME
        assert not [w for w in log.warnings if "INTENT_ROUTING_TOOLS" in w]


def test_has_route_intent_tool_defaults_false_for_every_provider():
    """``route_intent_tool`` is fail-safe false until a harness registers the
    generated definition as a callable tool (live proof only). No provider may
    ship ``true`` without that proof, so the runtime default is the routing-rules
    fallback."""
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine

    capabilities = yaml.safe_load(
        (_AGENT_META_ROOT / "config" / "provider-capabilities.yaml").read_text(
            encoding="utf-8"
        )
    )["capabilities"]
    assert capabilities, "capability matrix is empty"
    engine = DelegationSyntaxEngine(config_dir=_AGENT_META_ROOT / "config")
    for provider in capabilities:
        assert engine.has_route_intent_tool(provider) is False, (
            f"{provider}: route_intent_tool must be false — no harness registers "
            "route_intent as a callable tool (live proof required to flip)"
        )
    assert engine.has_route_intent_tool("NotAProvider") is False


def test_build_provider_vars_route_intent_callable_defaults_false(tmp_path):
    """``_build_provider_vars`` resolves ``ROUTE_INTENT_CALLABLE`` from the
    capability getter; without a capability entry it is the fail-safe ``false``."""
    from scripts.lib.agent_sync import _build_provider_vars

    merged = _build_provider_vars({}, "Opencode", {}, tmp_path,
                                    active_set=frozenset())
    assert merged["ROUTE_INTENT_CALLABLE"] == "false"


def _render_intent_routing_section(provider, monkeypatch=None, callable_value=None):
    """Render the template's §3 exactly like the sync pipeline (substitute,
    then strip inactive conditionals) so the capability branch is observable."""
    from scripts.lib.agent_sync import _build_provider_vars
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine
    from scripts.lib.log import SyncLog
    from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

    if callable_value is not None:
        monkeypatch.setattr(
            DelegationSyntaxEngine, "has_route_intent_tool",
            lambda self, _provider: callable_value,
        )
    template = (
        _AGENT_META_ROOT / "agents" / "1-generic" / "orchestrator.md"
    ).read_text(encoding="utf-8")
    section = template[
        template.index("## 3. Intent routing"):
        template.index("## 4. Developer tier selection")
    ]
    merged = _build_provider_vars({}, provider, dict(_BASE_VARIABLES), _AGENT_META_ROOT,
                                   active_set=frozenset())
    rendered = substitute(section, merged, "test", SyncLog())
    return strip_inactive_conditional_blocks(rendered, merged)


def test_orchestrator_section3_renders_fallback_without_route_intent_tool(monkeypatch):
    """``ROUTE_INTENT_CALLABLE=false`` (all providers today) must render the
    routing-rules fallback and must NOT mandate a call to an unregistered tool."""
    rendered = _render_intent_routing_section("Opencode", monkeypatch, callable_value=False)
    assert "kein** natives `route_intent`-Tool registriert" in rendered
    assert "Rufe `route_intent` auf, BEVOR du delegierst" not in rendered
    assert "ROUTE_INTENT_CALLABLE" not in rendered
    assert "{{else}}" not in rendered


def test_orchestrator_section3_renders_mandate_with_route_intent_tool(monkeypatch):
    """``ROUTE_INTENT_CALLABLE=true`` (only after a live proof) renders the
    mandate and suppresses the fallback branch."""
    rendered = _render_intent_routing_section("Opencode", monkeypatch, callable_value=True)
    assert "Rufe `route_intent` auf, BEVOR du delegierst" in rendered
    assert "kein** natives `route_intent`-Tool registriert" not in rendered
    assert "ROUTE_INTENT_CALLABLE" not in rendered
    assert "{{else}}" not in rendered



# --- IC-18 no. 4 / AC-47 (part): input_contracts need an active producer ------------

_P10_ROLES = [
    "orchestrator", "developer", "tester", "documenter", "git", "requirements",
    "planner", "code-reviewer", "explorer", "release",
]


def _rules_by_agent(rules_data):
    return {rule["agent"]: rule for rule in rules_data["rules"]}


def _p10_rules(use_shared_active_set):
    from scripts.lib.active_set import compute_active_set

    config = {"roles": list(_P10_ROLES)}
    active = None
    if use_shared_active_set:
        root = _AGENT_META_ROOT.resolve()
        active = compute_active_set(config, root, root, warn_sink=[])
    return get_routing_rules(
        _AGENT_META_ROOT, config, dict(_BASE_VARIABLES), active_set=active
    )


@pytest.mark.parametrize("use_shared_active_set", [False, True])
def test_p10_input_contracts_all_have_an_active_producer(use_shared_active_set):
    from scripts.lib.active_set import compute_active_set

    root = _AGENT_META_ROOT.resolve()
    active = compute_active_set({"roles": list(_P10_ROLES)}, root, root, warn_sink=[])
    rules = _rules_by_agent(_p10_rules(use_shared_active_set))
    registry = load_roles_config(_AGENT_META_ROOT)["roles"]
    removed = 0
    for agent, rule in rules.items():
        declared = (registry[agent].get("handoff") or {}).get("input_contracts") or []
        for contract in rule["input_contracts"]:
            assert active.producers.get(contract), (agent, contract)
        removed += len(declared) - len(rule["input_contracts"])
    # p10 lacks e.g. the producers of a11y-audit-v1 / db-schema-v1 -> something was filtered.
    assert removed > 0
    assert "a11y-audit-v1" not in rules["developer"]["input_contracts"]


@pytest.mark.parametrize("use_shared_active_set", [False, True])
def test_task_spec_contract_stays_because_the_orchestrator_produces_it(use_shared_active_set):
    rules = _rules_by_agent(_p10_rules(use_shared_active_set))
    registry = load_roles_config(_AGENT_META_ROOT)["roles"]
    holders = [
        agent for agent, rule in rules.items()
        if "task-spec-v1" in ((registry[agent].get("handoff") or {}).get("input_contracts") or [])
    ]
    assert holders, "fixture assumption: some routed role consumes task-spec-v1"
    for agent in holders:
        assert "task-spec-v1" in rules[agent]["input_contracts"]


def test_default_input_contracts_are_unchanged():
    # Default (no roles key): every declared input contract has an active producer.
    rules = get_routing_rules(_AGENT_META_ROOT, {}, dict(_BASE_VARIABLES))
    registry = load_roles_config(_AGENT_META_ROOT)["roles"]
    for rule in rules["rules"]:
        declared = (registry[rule["agent"]].get("handoff") or {}).get("input_contracts") or []
        assert rule["input_contracts"] == [str(c) for c in declared if str(c).strip()]
