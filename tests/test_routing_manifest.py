"""Routing model resolver and validation (intent-routing plan, Task 2).

Covers IC-4 to IC-7 of ``docs/specs/2026-12-31-intent-routing-manifest-spec.md``
as far as stage 1a goes: framework roles plus ``routing-overrides``.
"""
from __future__ import annotations

import ast
import copy
import json
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import config as config_lib
from lib import routing_fragments as rf
from lib import routing_manifest as rm
from lib.active_set import compute_active_set
from lib.delegation_table import get_routing_rules
from lib.intent_routing import _VALID_FORMATS
from lib.model_resolution import _model_range_bracket
from lib.role_config import load_roles_config
from lib.routing_source import MANIFEST_FILE, load_routed_roles
from lib.tier_mapping import MODEL_RANGE_DEFAULT

_FRAMEWORK = load_roles_config(_ROOT)["roles"]
_ROUTED = load_routed_roles(_ROOT)
_PROTECTED = ("security-auditor", "code-reviewer")
_FORBIDDEN = {
    "Cc": "\n", "Cf": "\u200b", "Zl": "\u2028", "Zp": "\u2029",
    "pipe": "|", "backtick": "`", "lt": "<", "gt": ">", "open": "{", "close": "}",
}


def _config(roles=None, **top) -> dict:
    overrides = dict(top)
    if roles is not None:
        overrides["roles"] = roles
    return {"ai-providers": ["Claude"], "routing-overrides": overrides}


def resolve_config(config: dict) -> rm.RoutingModel:
    active = compute_active_set(config, _ROOT, _ROOT / ".tmp" / "no-project", warn_sink=[])
    return rm.resolve_routing_model(_ROOT, _ROOT / ".tmp" / "no-project", config, active)


def resolve(roles=None, **top) -> rm.RoutingModel:
    return resolve_config(_config(roles, **top))


def _routing(model: rm.RoutingModel, role: str) -> dict:
    return model.roles[role]["routing"]


def _triggers(model: rm.RoutingModel, role: str) -> list:
    return model.roles[role]["routing"].get("triggers", [])


def _codes(messages) -> list:
    return [message.split(": ", 1)[0] for message in messages]


def _patch_fragments(monkeypatch, *, skills=None, plugins=None) -> None:
    """Fragment data until stage 3 task 5 ships the shipped registry entries."""
    monkeypatch.setattr(rf, "load_external_skills_config",
                        lambda _root: {"repos": {}, "skills": skills or {}})
    monkeypatch.setattr(rf, "load_plugin_catalog", lambda *_a, **_k: plugins or {})


def _plugin_fragment(role: str, triggers: list[str], kind: str = "mcp-server") -> dict:
    return {"kind": kind, "routing": {"schema": 1, "roles": {role: {"triggers": triggers}}}}


# --- grace period: rows of "Ungültige Override-Werte" ----------------------

GRACE_CASES = [
    ("direct_dispatch", True, "operation"),
    ("triggers", [], "1-12"),
    ("addressability", "excluded", "name_only"),
    ("priority", 0, "1-100"),
    ("priority", 200, "1-100"),
    ("priority", 70.5, "1-100"),
    ("priority", "70", "1-100"),
    ("triggers", [f"trigger {n}" for n in range(13)], "1-12"),
    ("triggers", ["x"], "2-60"),
    ("triggers", ["x" * 61], "2-60"),
    ("triggers", ["a;b"], "';'"),
    ("triggers", ["a|b"], "'|'"),
    ("triggers", [" padded"], "whitespace"),
    ("triggers", [""], "empty"),
    ("triggers", None, "list"),
    ("triggers", "Regression", "list"),
    ("triggers", [404], "text"),
    ("examples", None, "list"),
    ("examples", ["a", "b", "c", "d"], "at most 3"),
    ("examples", ["x" * 161], "1-160"),
    ("examples", {"fr": ["Teste."]}, "'fr'"),
    ("examples", {"de": "Teste."}, "list"),
    ("intents", ["no-such-intent"], "no-such-intent"),
    ("intents", "test", "list"),
    ("intents", [["test"]], "list"),
    ("size_class", "XXL", "S, M, L, XL"),
    ("size_class", ["S"], "S, M, L, XL"),
    ("orchestrator_only", "yes", "true or false"),
    ("direct_dispatch", None, "true or false"),
]


@pytest.mark.parametrize("field,value,needle", GRACE_CASES)
def test_grace_value_is_ignored_and_warned(field, value, needle):
    model = resolve(roles={"tester": {"name_only_reason": "kept", field: value}})
    assert not model.violations
    assert any(f"routing-overrides.roles.tester.{field}" in w and needle in w
               for w in model.warnings)
    assert model.sources["tester.name_only_reason"] == "override"  # other fields still apply
    assert model.sources.get(f"tester.{field}") != "override"
    baseline = resolve(roles={}).roles["tester"]
    assert _routing(model, "tester").get("triggers") == baseline["routing"].get("triggers")
    assert _routing(model, "tester").get("examples") == baseline["routing"].get("examples")
    assert _routing(model, "tester").get(field) == baseline["routing"].get(field)
    assert rm.routing_write_errors(model)


@pytest.mark.parametrize("value", [None, 5, "", "x" * 251, "a|b"])
def test_grace_name_only_reason(value):
    model = resolve(roles={"tester": {"priority": 70, "name_only_reason": value}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"]
    assert "name_only_reason" in model.warnings[0]
    assert _routing(model, "tester")["priority"] == 70


@pytest.mark.parametrize("entry", [None, [], "keyword"])
def test_role_entry_with_wrong_type_is_ignored_and_warned(entry):
    model = resolve(roles={"tester": entry})
    assert not model.violations
    assert "routing-overrides.roles.tester: " in model.warnings[0]
    assert rm.routing_write_errors(model)


def test_bool_priority_is_a_type_error_not_priority_one():
    model = resolve(roles={"tester": {"priority": True}})
    assert model.roles["tester"].get("priority") is None
    assert _routing(model, "tester").get("priority") is None
    assert any("priority" in w for w in model.warnings)
    assert resolve(roles={"tester": {"priority": 1}}).roles["tester"]["routing"]["priority"] == 1


def test_unknown_intent_has_its_own_code():
    model = resolve(roles={"tester": {"intents": ["tset"]}})
    assert _codes(model.warnings) == ["routing.unknown-intent"]


def test_orchestrator_override_never_becomes_effective():
    model = resolve(roles={"orchestrator": {
        "addressability": "keyword", "triggers": ["Alles"], "size_class": "L"}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"] * 2
    assert _routing(model, "orchestrator")["addressability"] == "excluded"
    assert not (_routing(model, "orchestrator").get("triggers")
                or _routing(model, "orchestrator").get("examples"))
    assert _routing(model, "orchestrator")["size_class"] == "L"  # drives the model bracket
    assert "orchestrator" not in model.targets


# --- valid values ----------------------------------------------------------

@pytest.mark.parametrize("field,value", [
    ("priority", 1), ("priority", 100), ("addressability", "keyword"),
    ("name_only_reason", "r" * 250), ("orchestrator_only", True),
    ("direct_dispatch", False), ("intents", ["test", "docs"]), ("intents", []),
    ("size_class", "XL"),
])
def test_valid_routing_value_replaces_the_framework_value(field, value):
    model = resolve(roles={"tester": {field: value}})
    assert (model.violations, model.warnings) == ((), ())
    assert _routing(model, "tester")[field] == value
    assert model.sources[f"tester.{field}"] == "override"
    assert rm.routing_write_errors(model) == []


_SCHEMA = json.loads(
    (_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
_OVERRIDES_SCHEMA = _SCHEMA["properties"]["routing-overrides"]
_ROLE_SCHEMA = _OVERRIDES_SCHEMA["properties"]["roles"]["additionalProperties"]

# AC-1: one valid value per schema key of routing-overrides.roles.<role>.
# A new schema key without an entry here fails the parametrized test below.
_EFFECT_VALUES = {
    "triggers": ["Regressionstest"],
    "examples": ["Teste das Feature."],
    "priority": 70,
    "addressability": "name_only",
    "name_only_reason": "Nur über den Namen erreichbar",
    "orchestrator_only": True,
    "intents": ["test", "docs"],
    "size_class": "XL",
    "direct_dispatch": False,
    "not_for": [{"when": "Nur ausführen", "delegate_to": "test-executor"}],
}


def test_effect_values_cover_exactly_the_schema_keys():
    assert set(_EFFECT_VALUES) == set(_ROLE_SCHEMA["properties"])


@pytest.mark.parametrize("field", sorted(_ROLE_SCHEMA["properties"]))
def test_valid_value_for_each_schema_key_changes_the_resolved_role(field):
    value = _EFFECT_VALUES[field]
    model = resolve(roles={"tester": {field: value}})
    baseline = resolve(roles={}).roles["tester"]
    assert (model.violations, model.warnings) == ((), ())
    assert model.sources[f"tester.{field}"] == "override"
    changed = model.roles["tester"]["routing"]
    assert changed != baseline["routing"]


def test_size_class_override_moves_the_model_bracket_with_model_range():
    config = {
        "model_range": MODEL_RANGE_DEFAULT,
        "routing-overrides": {"roles": {"git": {"size_class": "XL"}}},
    }
    framework_only = {"model_range": MODEL_RANGE_DEFAULT}
    assert _model_range_bracket("git", framework_only, _ROOT) == ("nano", "balanced")
    assert _model_range_bracket("git", config, _ROOT) == ("powerful", "max")
    assert resolve(roles={"git": {"size_class": "XL"}}).roles["git"]["routing"]["size_class"] == "XL"


def test_size_class_override_beats_the_legacy_section():
    both = {"model_range": MODEL_RANGE_DEFAULT,
            "routing": {"roles": {"git": {"size_class": "S"}}},
            "routing-overrides": {"roles": {"git": {"size_class": "XL"}}}}
    legacy = {key: both[key] for key in ("model_range", "routing")}
    assert _model_range_bracket("git", both, _ROOT) == ("powerful", "max")
    assert _model_range_bracket("git", legacy, _ROOT) == ("nano", "balanced")
    warnings = resolve_config({**_config(), "routing": legacy["routing"]}).warnings
    assert _codes(warnings) == ["config.deprecated-key"]
    assert "routing-overrides.roles.git.size_class" in warnings[0]


@pytest.mark.parametrize("examples", [
    ["Teste das."], {"de": ["Teste das."], "en": ["Test it."]},
    {"Deutsch": ["Teste das."], "English": ["Test it."]}, [], {"de": ["x" * 160] * 3},
])
def test_triggers_and_examples_replace_the_whole_list(examples):
    triggers = ["ab", "x" * 60]
    model = resolve(roles={"tester": {"triggers": triggers, "examples": examples}})
    assert (model.violations, model.warnings) == ((), ())
    assert model.roles["tester"]["routing"]["triggers"] == triggers
    assert model.roles["tester"]["routing"]["examples"] == examples
    assert model.sources["tester.triggers"] == model.sources["tester.examples"] == "override"
    assert model.sources["developer.triggers"] == "framework"


def test_direct_dispatch_true_is_valid_with_owner_texts():
    model = resolve(roles={"git": {"direct_dispatch": True}})
    assert (model.violations, model.warnings) == ((), ())
    assert model.sources["git.direct_dispatch"] == "override"


def test_name_only_drops_triggers_and_examples():
    model = resolve(roles={"tester": {"addressability": "name_only"}})
    assert (model.violations, model.warnings) == ((), ())
    routing = model.roles["tester"]["routing"]
    assert not (routing.get("triggers") or routing.get("examples"))
    assert "tester.triggers" not in model.sources


def test_triggers_on_a_name_only_role_are_noted_not_silent():
    model = resolve(roles={"tester": {"addressability": "name_only", "triggers": ["Regression"]}})
    assert not model.violations
    assert _codes(model.notes) == ["routing.no-effect"]
    assert "tester.triggers" not in model.sources


def test_keyword_role_without_trigger_or_example_is_an_error():
    model = resolve(roles={"intern-developer": {"addressability": "keyword"},
                           "junior-developer": {"priority": 60}})
    assert _codes(model.violations) == ["routing.invalid-entry"]
    assert "routing-overrides.roles.intern-developer" in model.violations[0]


def test_keyword_role_without_trigger_stays_in_grace_when_its_triggers_do():
    """AC-4: an accepted legacy value must never abort the sync, not even indirectly."""
    model = resolve(roles={"intern-developer": {
        "addressability": "keyword", "triggers": [], "priority": 60}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"] * 2
    assert _routing(model, "intern-developer")["addressability"] == "name_only"
    assert _routing(model, "intern-developer")["priority"] == 60


# --- immediate errors ------------------------------------------------------

def test_unknown_role_suggests_nearest_name():
    model = resolve(roles={"tseter": {"priority": 70}})
    assert model.violations[0].startswith("routing.unknown-role: ")
    assert "tester" in model.violations[0]


@pytest.mark.parametrize("field", ["keywords", "parallel", "direct_dispatch_order", 7])
def test_role_key_that_is_not_allowed_is_an_error(field):
    model = resolve(roles={"tester": {field: ["x"], "priority": 70}})
    assert _codes(model.violations) == ["routing.field-not-allowed"]
    assert f"routing-overrides.roles.tester.{field}: " in model.violations[0]


@pytest.mark.parametrize("key", ["rules", "direct-dispatch-enabled"])
def test_top_level_key_that_is_not_allowed_is_an_error(key):
    model = resolve(**{key: True})
    assert _codes(model.violations) == ["routing.field-not-allowed"]
    assert f"routing-overrides.{key}: " in model.violations[0]


_VALID_COLLISION_ENTRY = {"pair": "a:Docs ~ b:docs", "resolved_by": "accepted",
                          "reason": "bewusst"}


@pytest.mark.parametrize("entry", [
    _VALID_COLLISION_ENTRY,
    {"pair": "a:Docs ~ b:docs", "resolved_by": "not_for"},
    {"pair": "a:Docs ~ b:docs", "resolved_by": "priority"},
])
def test_valid_project_collision_entry_is_accepted(entry):
    model = resolve(**{"resolved-collisions": [entry]})
    assert (model.violations, model.warnings) == ((), ())


@pytest.mark.parametrize("value", [
    "x", None, {}, ["x"], [{}], [{"pair": "a:b ~ c:d"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "maybe"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted", "reason": ""}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted", "reason": "x" * 251}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted", "reason": "a|b"}],
    [{"pair": "", "resolved_by": "not_for"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "not_for", "extra": 1}],
])
def test_invalid_project_collision_entry_is_an_error(value):
    model = resolve(**{"resolved-collisions": value})
    assert model.violations
    assert set(_codes(model.violations)) == {"routing.invalid-entry"}
    assert "routing-overrides.resolved-collisions" in " ".join(model.violations)


def test_routing_extensions_pick_schema_matches_the_validator():
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft7Validator(_SCHEMA["properties"]["routing-extensions"])
    for pick in ("all", "one", "some"):
        fragment = {"schema": 1, "selections": {"papers": {"pick": pick, "rules": [
            {"id": "docs", "paths": ["docs/**"], "roles": ["tester"]}]}}}
        model = resolve_config({"ai-providers": ["Claude"],
                                "routing-extensions": fragment})
        assert validator.is_valid(fragment) == (not model.violations), pick
    assert validator.is_valid({"schema": 1, "selections": {"papers": {
        "pick": "one", "rules": [
            {"id": "docs", "paths": ["docs/**"], "roles": ["tester"]}]}}})


def test_resolved_collisions_schema_matches_the_validator():
    jsonschema = pytest.importorskip("jsonschema")
    node = _OVERRIDES_SCHEMA["properties"]["resolved-collisions"]
    validator = jsonschema.Draft7Validator(node)
    for value in ([], [_VALID_COLLISION_ENTRY],
                  [{"pair": "a:b ~ c:d", "resolved_by": "not_for"}],
                  "x", None, [{}], [{"pair": "a:b ~ c:d"}],
                  [{"pair": "a:b ~ c:d", "resolved_by": "maybe"}],
                  [{"pair": "a:b ~ c:d", "resolved_by": "accepted"}],
                  [{"pair": "a:b ~ c:d", "resolved_by": "accepted", "reason": ""}],
                  [{"pair": "a:b ~ c:d", "resolved_by": "accepted", "reason": "x" * 251}],
                  [{"pair": "", "resolved_by": "not_for"}],
                  [{"pair": "a:b ~ c:d", "resolved_by": "not_for", "extra": 1}]):
        model = resolve(**{"resolved-collisions": value})
        assert validator.is_valid(value) == (not model.violations), value


@pytest.mark.parametrize("schema", [2, 0, "1", True, None])
def test_unsupported_schema_is_an_error(schema):
    model = resolve(schema=schema)
    assert _codes(model.violations) == ["routing.unsupported-schema"]
    assert "supported: 1" in model.violations[0]


def test_schema_one_is_accepted():
    model = resolve(schema=1, format="compact", **{"detail-file": False})
    assert (model.violations, model.warnings, model.notes) == ((), (), ())


@pytest.mark.parametrize("value", ["table", None, ["json"]])
def test_invalid_format_is_an_error(value):
    model = resolve(format=value)
    assert _codes(model.violations) == ["routing.invalid-entry"]
    assert "routing-overrides.format: " in model.violations[0]


def test_unquoted_yaml_off_names_the_fix():
    assert 'format: "off"' in resolve(format=False).violations[0]


def test_provider_override_allows_only_format():
    config = _config()
    config["provider-overrides"] = {
        "P1": {"routing-overrides": {"roles": {}}},
        "P2": {"routing-overrides": {"format": "bad"}},
        "P3": {"routing-overrides": {"format": "json"}},
        "P4": {"other": 1},
    }
    violations = resolve_config(config).violations
    assert _codes(violations) == ["routing.field-not-allowed", "routing.invalid-entry"]
    assert "provider-overrides.P1.routing-overrides.roles: " in violations[0]
    assert "provider-overrides.P2.routing-overrides.format: " in violations[1]


@pytest.mark.parametrize("section", ["overrides", "custom-pipelines"])
@pytest.mark.parametrize("signal", ["a;b", "a|b", "", " Hotfix", "a\nb"])
def test_forbidden_pipeline_signal_is_an_error(section, signal):
    config = _config()
    config["quality-pipelines"] = {section: {"quick-fix": {"signal_keywords": ["ok", signal]}}}
    model = resolve_config(config)
    assert _codes(model.violations) == ["routing.invalid-entry"]
    assert f"quality-pipelines.{section}.quick-fix.signal_keywords: " in model.violations[0]


def test_missing_framework_files_are_reported_not_raised(tmp_path):
    active = compute_active_set({}, _ROOT, tmp_path, warn_sink=[])
    model = rm.resolve_routing_model(tmp_path, tmp_path, _config({"tester": {}}), active)
    assert _codes(model.violations) == ["routing.missing-entry"]


# --- warnings --------------------------------------------------------------

def test_override_of_an_inactive_role_warns_and_has_no_effect():
    config = _config({"tester": {"priority": 70}})
    config["roles"] = ["developer"]
    model = resolve_config(config)
    assert not model.violations
    assert _codes(model.warnings) == ["routing.inactive-role"]
    assert "priority" not in _routing(model, "tester")
    assert "tester" not in model.targets
    assert rm.routing_write_errors(model) == []


def test_override_of_an_inactive_skill_role_warns():
    model = resolve(roles={"quality-auditor": {"priority": 40}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.inactive-role"]
    assert "quality-auditor" not in model.targets
    assert rm.routing_write_errors(model) == []


# --- stage 3: fragments in the resolver (IC-5, IC-6, AC-6, AC-16 to AC-21) ---

def test_extension_appends_and_framework_growth_stays_visible(monkeypatch):
    """AC-20: an extension adds, it does not freeze the framework list."""
    config = {**_config(), "routing-extensions": {
        "schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf", "TDD"]}}}}
    before = _triggers(resolve_config(config), "tester")
    assert before[-1] == "Regressionslauf"
    assert [t.casefold() for t in before].count("tdd") == 1        # no duplicate
    grown = copy.deepcopy(_ROUTED)
    grown["tester"]["routing"]["triggers"].append("Neuer Framework-Trigger")
    monkeypatch.setattr(rm, "load_routed_roles", lambda _root: grown)
    assert "Neuer Framework-Trigger" in _triggers(resolve_config(config), "tester")


def test_override_replaces_the_contribution_too():
    config = {**_config({"tester": {"triggers": ["Nur dieser"]}}), "routing-extensions": {
        "schema": 1, "roles": {"tester": {"triggers": ["Regressionslauf"]}}}}
    model = resolve_config(config)
    assert _triggers(model, "tester") == ["Nur dieser"]
    assert model.sources["tester.triggers"] == "override"


def test_contribution_keeps_a_name_only_role_without_trigger():
    config = {
        **_config({"tester": {"addressability": "name_only", "name_only_reason": "by name"}}),
        "routing-extensions": {"schema": 1, "roles": {
            "tester": {"triggers": ["Regressionslauf"]}}},
    }
    model = resolve_config(config)
    routing = (model.roles["tester"].get("routing") or {})
    assert routing.get("addressability") == "name_only"
    assert not routing.get("triggers")
    assert "tester.triggers" not in model.sources


def test_plugin_trigger_disappears_with_the_plugin():
    config = {**_config(), "plugins": {"playwright": {"enabled": True}}}
    on = resolve_config(config)
    assert "Playwright" in _triggers(on, "e2e-tester")
    assert on.sources["e2e-tester.triggers"] == "framework, plugin:playwright"
    config["plugins"]["playwright"]["enabled"] = False
    assert "Playwright" not in _triggers(resolve_config(config), "e2e-tester")


def test_inactive_role_in_extension_warns_and_in_plugin_is_info(monkeypatch):
    _patch_fragments(monkeypatch, plugins={
        "playwright": _plugin_fragment("e2e-tester", ["Playwright"])})
    config = {**_config(), "roles": ["developer"], "plugins": {"playwright": {"enabled": True}},
              "routing-extensions": {"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}}}
    model = resolve_config(config)
    assert _codes(model.warnings) == ["routing.inactive-role"]
    assert any("plugin:playwright" in note for note in model.notes)
    assert sum("selection: selections.review:" in note for note in model.notes) == 5


def test_inactive_selection_roles_are_reported_even_when_all_are_inactive():
    config = _config()
    config["roles"] = ["developer"]
    model = resolve_config(config)
    notes = [note for note in model.notes
             if note.startswith("routing.inactive-role: selection: selections.review:")]
    assert len(notes) == 5
    for role in ("frontend-reviewer", "ui-reviewer", "database-reviewer",
                 "backend-reviewer", "security-auditor"):
        assert any(role in note for note in notes)


def test_skill_role_can_be_overridden_and_is_a_target():
    config = {**_config({"home-organization-specialist": {"priority": 30}}),
              "external-skills": {"home-organization": {"enabled": True}}}
    model = resolve_config(config)
    assert (model.violations, model.warnings) == ((), ())
    assert model.skill_targets == ("home-organization-specialist",)
    assert "home-organization-specialist" in model.targets
    rules = get_routing_rules(_ROOT, config, {}, model=model)
    assert "home-organization-specialist" in rules["target_agents"]
    assert next(r for r in rules["rules"]
                if r["agent"] == "home-organization-specialist")["priority"] == 30


def test_reversed_plugin_order_gives_the_same_rules(monkeypatch):
    _patch_fragments(monkeypatch, plugins={
        "alpha": _plugin_fragment("tester", ["Alpha"]),
        "zeta": _plugin_fragment("tester", ["Zeta"])})
    first = {**_config(), "plugins": {"alpha": {"enabled": True}, "zeta": {"enabled": True}}}
    second = {**_config(), "plugins": {"zeta": {"enabled": True}, "alpha": {"enabled": True}}}
    model_a, model_b = resolve_config(first), resolve_config(second)
    assert model_a.sources["tester.triggers"] == model_b.sources["tester.triggers"]
    assert (get_routing_rules(_ROOT, first, {}, model=model_a)
            == get_routing_rules(_ROOT, second, {}, model=model_b))


@pytest.mark.parametrize("change", [
    {"routing-overrides": {"format": "off", "roles": {"tester": {"priority": 70}}}},
    {"orchestrator": {"mode": "main-chat"}},
    {"orchestrator": {"provider-overrides": {"Claude": {"mode": "main-chat"}}}},
    {"provider-overrides": {"Claude": {"routing-overrides": {"format": "off"}}}},
])
def test_overrides_without_routing_block_warn(change):
    model = resolve_config({**_config({"tester": {"priority": 70}}), **change})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.no-surface"]
    assert rm.routing_write_errors(model) == []


def test_format_off_without_role_overrides_is_silent():
    assert resolve(format="off").warnings == ()


def test_one_provider_with_a_routing_block_is_a_surface():
    config = _config({"tester": {"priority": 70}})
    config["ai-providers"] = ["Claude", "Gemini"]
    config["provider-overrides"] = {"Claude": {"routing-overrides": {"format": "off"}}}
    assert resolve_config(config).warnings == ()


@pytest.mark.parametrize("trigger", ["owasp", "Security Check", "Code"])
def test_new_trigger_matching_a_protected_role_warns(trigger):
    model = resolve(roles={"tester": {"triggers": [trigger]}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.protected-trigger"]
    assert _triggers(model, "tester") == [trigger]  # allowed, only visible
    assert rm.routing_write_errors(model) == []


def test_protection_holds_while_the_protected_role_is_inactive():
    config = _config({"tester": {"triggers": ["OWASP"]}})
    config["roles"] = ["tester"]
    assert _codes(resolve_config(config).warnings) == ["routing.protected-trigger"]


@pytest.mark.parametrize("override", [
    {"triggers": ["Security", "OWASP"]}, {"addressability": "name_only"}])
def test_taking_triggers_from_a_protected_role_warns(override):
    model = resolve(roles={"security-auditor": override})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.protected-trigger"]
    assert "Audit" in model.warnings[0]


@pytest.mark.parametrize("role", _PROTECTED)
def test_repeating_own_framework_trigger_of_protected_role_is_silent(role):
    own = [t.upper() for t in _ROUTED[role]["routing"]["triggers"]]
    assert resolve(roles={role: {"triggers": own}}).warnings == ()


def test_repeating_a_framework_trigger_that_overlaps_a_protected_role_is_silent():
    own = _ROUTED["dependency-auditor"]["routing"]["triggers"]
    assert "package audit" in own
    assert resolve(roles={"dependency-auditor": {"triggers": own}}).warnings == ()


def test_legacy_top_level_keys_warn_with_the_replacement():
    model = resolve(pipelines={"quick-fix": {"signal_keywords": ["Hotfix"]}},
                    **{"table-in-orchestrator": "auto"})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.deprecated-key"] * 2
    assert "quality-pipelines.overrides.quick-fix.signal_keywords" in model.warnings[0]
    assert "routing-overrides.table-in-orchestrator" in model.warnings[1]
    assert len(rm.routing_write_errors(model)) == 2


# --- text rules (IC-7) -----------------------------------------------------

_TEXT_FIELDS = {
    "framework": ("triggers", "examples", "name_only_reason", "not_for",
                  "direct_dispatch_operation", "direct_dispatch_condition"),
    "override": ("triggers", "examples", "name_only_reason", "not_for"),
    "project-role": ("triggers", "examples", "name_only_reason", "not_for",
                     "direct_dispatch_operation", "direct_dispatch_condition"),
    "skill": ("triggers", "examples", "not_for"),
    "contribution": ("triggers",),
}


def _text_entry(kind: str, text: str) -> dict:
    values = {"triggers": [text], "examples": {"de": [text]}, "name_only_reason": text,
              "not_for": [{"when": text}], "direct_dispatch_operation": text,
              "direct_dispatch_condition": text}
    return {field: values[field] for field in _TEXT_FIELDS[kind]}


@pytest.mark.parametrize("char", _FORBIDDEN.values(), ids=_FORBIDDEN)
def test_every_forbidden_character_is_rejected_in_every_text_field(char):
    text = f"ab{char}cd"
    for kind in _TEXT_FIELDS:
        entry = _text_entry(kind, text)
        findings = rm.validate_routing_entry(
            entry, path="p", kind=kind, known_targets=(), intents=())
        for field in entry:
            assert any(f": p.{field}: " in f for f in findings), (kind, field)
        assert all(char not in f for f in findings if char == "\n")
    config = _config()
    config["quality-pipelines"] = {"custom-pipelines": {"x": {"signal_keywords": [text]}}}
    assert resolve_config(config).violations


@pytest.mark.parametrize("char", _FORBIDDEN.values(), ids=_FORBIDDEN)
def test_every_forbidden_character_is_rejected_in_skill_and_plugin_fragments(
        monkeypatch, tmp_path, char):
    text = f"ab{char}cd"
    _patch_fragments(monkeypatch, skills={"s": {
        "role": "grid", "approved": True, "enabled-by-default": True,
        "routing": {"schema": 1, "roles": {"grid": {
            "triggers": [text], "examples": {"de": ["ok"]}}}}}},
        plugins={"p": _plugin_fragment("tester", [text], kind="cli-tool")})
    found = rf.collect_sources(
        _ROOT, tmp_path, {"plugins": {"p": {"enabled": True}}}, framework_roles=_FRAMEWORK)
    assert _codes(found.errors) == ["routing.invalid-entry"] * 2
    config = {"plugins": {"p": {"enabled": False}},
              "external-skills": {"s": {"enabled": False}},
              "routing-extensions": {"schema": 1, "roles": {"tester": {"triggers": [text]}}}}
    assert _codes(rf.collect_sources(
        _ROOT, tmp_path, config, framework_roles=_FRAMEWORK).errors) == ["routing.invalid-entry"]


def test_semicolon_is_only_allowed_in_the_reason():
    entry = {"triggers": ["a;b"], "examples": ["a;b"], "name_only_reason": "a;b"}
    findings = rm.validate_routing_entry(
        entry, path="p", kind="override", known_targets=(), intents=())
    assert [f.split(": ")[2] for f in findings] == ["p.examples", "p.triggers"]


def test_framework_entry_rules_are_stricter_than_overrides():
    def check(entry):
        return rm.validate_routing_entry(
            entry, path="p", kind="framework", known_targets=(), intents=())

    assert check({"addressability": "excluded", "parallel": True}) == []
    assert check({"addressability": "name_only"})       # reason is mandatory
    assert check({"addressability": "keyword"})         # needs a trigger or an example
    assert check({"direct_dispatch": True})             # needs operation and condition
    assert check({"direct_dispatch_order": "first"})
    assert check("keyword")


@pytest.mark.parametrize("left,right,expected", [
    ("Docs", "docs", "exact"),
    ("docs", "sdk docs", "token"),
    ("OWASP.", "owasp", "token"),
    ("CI/CD", "ci-cd pipeline", "token"),
    ("sdk docs", "docs sdk", "substring"),
    ("design", "Systemdesign", "substring"),
    ("log", "changelog", None),
    ("Tests", "Release", None),
    ("&", "V&V", None),
])
def test_match_triggers(left, right, expected):
    assert rm.match_triggers(left, right) == expected
    assert rm.match_triggers(right, left) == expected


# --- model contract --------------------------------------------------------

def test_shipped_framework_data_has_no_findings():
    model = resolve(roles={})
    assert (model.violations, model.warnings) == ((), ())
    assert model.notes == ()
    assert model.roles == _ROUTED
    assert "override" not in model.sources.values()


def test_model_roles_feed_the_existing_rule_builder():
    """Same role shape as today: ``get_routing_rules`` keeps the only merge logic."""
    config = _config({})
    active = compute_active_set(config, _ROOT, _ROOT / ".tmp" / "no-project", warn_sink=[])
    model = rm.resolve_routing_model(_ROOT, _ROOT, config, active)
    today = get_routing_rules(_ROOT, config, {}, active_set=active)
    assert get_routing_rules(_ROOT, config, {}, active_set=active, model=model) == today
    assert list(model.targets) == today["target_agents"]


def test_resolver_does_not_mutate_inputs():
    config = _config({"tester": {"triggers": ["Regression"], "examples": {"de": ["Teste."]}},
                      "git": {"priority": 200}})
    before, framework = copy.deepcopy(config), copy.deepcopy(_FRAMEWORK)
    model = resolve_config(config)
    _triggers(model, "tester").append("later")
    assert config == before
    assert load_roles_config(_ROOT)["roles"] == framework


@pytest.mark.parametrize("config", [
    {}, {"routing-overrides": None}, {"routing-overrides": {"roles": None}},
])
def test_absent_overrides_are_silent(config):
    model = resolve_config(config)
    assert (model.violations, model.warnings, model.notes) == ((), (), ())


@pytest.mark.parametrize("config", [
    {"routing-overrides": "x"},
    {"routing-overrides": ["x"]},
    {"routing-overrides": {"roles": ["tester"], "pipelines": 3, "detail-file": "no", 1: 2}},
    {"routing-overrides": {"roles": {1: {}, None: None, "tester": {None: 1}}}},
    {"provider-overrides": ["x"], "quality-pipelines": ["x"]},
    {"provider-overrides": {"P": {"routing-overrides": 5}}},
    {"quality-pipelines": {"overrides": 1, "custom-pipelines": {"x": None, 2: {"signal_keywords": 3}}}},
    {"ai-providers": ["NoSuchProvider"], "orchestrator": "x",
     "routing-overrides": {"roles": {"tester": {"priority": 5}}}},
])
def test_malformed_config_never_raises(config):
    active = compute_active_set({}, _ROOT, _ROOT / ".tmp" / "no-project", warn_sink=[])
    before = copy.deepcopy(config)
    model = rm.resolve_routing_model(_ROOT, _ROOT, config, active)
    assert config == before
    for messages in (model.violations, model.warnings, model.notes):
        assert list(messages) == sorted(set(messages))
        assert all(m.startswith("routing.") and m.count(": ") >= 3 for m in messages)


# --- the resolver never raises ---------------------------------------------

def _resolve_against(root: Path, config) -> rm.RoutingModel:
    active = compute_active_set({}, _ROOT, _ROOT / ".tmp" / "no-project", warn_sink=[])
    return rm.resolve_routing_model(root, root, config, active)


def _framework_root(tmp_path: Path, role_defaults, manifest=None) -> Path:
    """A minimal framework root with a manifest and the given role-defaults."""
    (tmp_path / "config" / "routing").mkdir(parents=True)
    if manifest is None:
        manifest = {"schema": 1, "intents": {"fix": "Bugfix"}, "roles": {}}
    (tmp_path / MANIFEST_FILE).write_text(yaml.safe_dump(manifest), encoding="utf-8")
    (tmp_path / "config" / "role-defaults.yaml").write_text(
        yaml.safe_dump(role_defaults), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("config", [None, [], "x"])
def test_non_mapping_config_is_reported_not_raised(config):
    model = _resolve_against(_ROOT, config)
    assert _codes(model.violations) == ["routing.invalid-entry"]
    assert "config: expected a mapping" in model.violations[0]


@pytest.mark.parametrize("content", [b"- x\n", b"roles: \xff\n"], ids=["list", "not-utf-8"])
def test_unusable_role_defaults_is_reported_not_raised(tmp_path, content):
    root = _framework_root(tmp_path, {})
    (root / "config" / "role-defaults.yaml").write_bytes(content)
    model = _resolve_against(root, {})
    assert set(_codes(model.violations)) == {"routing.missing-entry"}


def test_non_text_entry_in_security_critical_roles_is_skipped(tmp_path):
    root = _framework_root(
        tmp_path,
        {"roles": {"tester": {"routing": {"addressability": "keyword"}}},
         "tier-override-policy": {"security-critical-roles": [{"a": 1}, "tester"]}},
        manifest={"schema": 1, "intents": {}, "roles": {"tester": {"triggers": ["Test"]}}})
    model = _resolve_against(root, {})
    assert model.violations == ()


# --- replacement text, message shape ---------------------------------------

@pytest.mark.parametrize("signals", [["fix, now", "C: drive", "ok"], ["a\nb", '"q"', "ü ]"], ["\x7f\x85\u2028\u2029 \U0001f600"]])
def test_pipelines_replacement_is_valid_yaml(signals):
    warning = resolve(pipelines={"quick-fix": {"signal_keywords": signals}}).warnings[0]
    snippet = warning.split("replace it with ", 1)[1].removesuffix(rm._GRACE_HINT)
    assert yaml.safe_load(snippet) == {
        "quality-pipelines.overrides.quick-fix.signal_keywords": signals}


def test_role_key_with_a_newline_stays_on_one_line():
    violation = resolve(roles={"te\nster": {}}).violations[0]
    assert len(violation.splitlines()) == 1


# --- rules that must not silently disappear --------------------------------

def test_invalid_framework_entry_is_a_violation(tmp_path):
    root = _framework_root(
        tmp_path,
        {"roles": {"tester": {"routing": {"addressability": "keyword"}}}},
        manifest={"schema": 1, "intents": {},
                  "roles": {"tester": {"triggers": ["Test"], "priority": 0}}})
    violations = _resolve_against(root, {}).violations
    assert _codes(violations) == ["routing.invalid-entry"]
    assert ": framework: roles.tester.priority: " in violations[0]


def test_forbidden_framework_pipeline_signal_is_a_violation(tmp_path):
    root = _framework_root(tmp_path, {
        "roles": {"tester": {"routing": {"addressability": "name_only",
                                        "name_only_reason": "probe"}}},
        "quality_pipelines": {"quick-fix": {"signal_keywords": ["a|b"]}},
    })
    violations = _resolve_against(root, {}).violations
    assert _codes(violations) == ["routing.invalid-entry"]
    assert ": framework: quality_pipelines.quick-fix.signal_keywords: " in violations[0]


def test_substring_only_match_on_a_protected_trigger_is_silent():
    assert rm.match_triggers("Securit", "Security") == "substring"
    assert resolve(roles={"tester": {"triggers": ["Securit"]}}).warnings == ()


def test_protected_role_is_not_compared_with_its_own_triggers():
    own = _ROUTED["security-auditor"]["routing"]["triggers"]
    assert any(rm.match_triggers("Security Check", t) == "token" for t in own)
    triggers = [*own, "Security Check"]
    assert resolve(roles={"security-auditor": {"triggers": triggers}}).warnings == ()


def test_wrong_detail_file_type_warns_and_rejects_a_save():
    model = resolve(**{"detail-file": "no"})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"]
    assert "routing-overrides.detail-file: " in model.warnings[0]
    assert model.warnings[0].endswith("(ignored for now, will become an error)")
    assert rm.routing_write_errors(model) == list(model.warnings)


@pytest.mark.parametrize("value", [[], "", 0, False, "x"])
@pytest.mark.parametrize("config_of,bucket,path", [
    (lambda v: {"routing-overrides": v}, "violations", "routing-overrides: "),
    (lambda v: {"routing-overrides": {"roles": v}}, "warnings", "routing-overrides.roles: "),
    (lambda v: {"provider-overrides": {"P": {"routing-overrides": v}}}, "violations",
     "provider-overrides.P.routing-overrides: "),
])
def test_non_mapping_block_is_reported(config_of, bucket, path, value):
    messages = getattr(resolve_config(config_of(value)), bucket)
    assert _codes(messages) == ["routing.invalid-entry"]
    assert path + "expected a mapping" in messages[0]


def test_every_trigger_is_validated():
    model = resolve(roles={"tester": {"triggers": ["ok", "a;b"]}})
    assert _codes(model.warnings) == ["routing.invalid-entry"]


def test_priority_above_the_range_is_rejected():
    model = resolve(roles={"tester": {"priority": 101}})
    assert _codes(model.warnings) == ["routing.invalid-entry"]


def test_grace_warning_says_it_will_become_an_error():
    warning = resolve(roles={"tester": {"priority": 0}}).warnings[0]
    assert warning.endswith("(ignored for now, will become an error)")


# --- project config schema (plan Task 4, AC-5) ------------------------------

# (field, value) pairs that schema and validator must judge the same way.
AGREEMENT_CASES = [
    ("triggers", ["ok"]), ("triggers", []), ("triggers", ["x"]), ("triggers", ["x" * 61]),
    ("triggers", [f"trigger {n}" for n in range(13)]), ("triggers", "ok"), ("triggers", [1]),
    ("examples", []), ("examples", ["a"]), ("examples", {"de": ["a"]}), ("examples", "a"),
    ("examples", ["a", "b", "c", "d"]), ("examples", ["x" * 161]), ("examples", {"de": "a"}),
    ("priority", 1), ("priority", 100), ("priority", 0), ("priority", 101),
    ("priority", "5"), ("priority", True),
    ("addressability", "keyword"), ("addressability", "name_only"),
    ("addressability", "excluded"),
    ("name_only_reason", "why"), ("name_only_reason", ""), ("name_only_reason", "x" * 251),
    ("orchestrator_only", False), ("orchestrator_only", "no"),
    ("direct_dispatch", False), ("direct_dispatch", 0),
    ("intents", []), ("intents", "test"), ("intents", [1]),
    ("size_class", "S"), ("size_class", "M"), ("size_class", "L"), ("size_class", "XL"),
    ("size_class", "XXL"),
]


# Probe values for the top-level keys; the resolver judges each key, not a list.
_TOP_PROBES = {
    "schema": rm.SCHEMA_VERSION, "format": "auto", "detail-file": True, "roles": {},
    "pipelines": {"quick-fix": {"signal_keywords": ["Hotfix"]}},
    "table-in-orchestrator": "auto", "resolved-collisions": [],
}


def test_schema_and_validator_agree_on_top_level_keys():
    accepted = set()
    for key in sorted(set(_OVERRIDES_SCHEMA["properties"]) | set(_TOP_PROBES) | {"zz-unknown"}):
        model = resolve_config({"ai-providers": ["Claude"],
                                "routing-overrides": {key: _TOP_PROBES.get(key, 1)}})
        if rm._NOT_ALLOWED not in _codes(model.violations):
            accepted.add(key)
    assert accepted == set(_OVERRIDES_SCHEMA["properties"])


def test_schema_and_validator_agree_on_fields_types_and_enums():
    assert set(_ROLE_SCHEMA["properties"]) == set(rm._FIELDS["override"])
    assert _ROLE_SCHEMA["additionalProperties"] is False
    top = _OVERRIDES_SCHEMA["properties"]
    assert top["schema"]["enum"] == [rm.SCHEMA_VERSION]
    assert set(top["format"]["enum"]) == set(_VALID_FORMATS)
    provider = _SCHEMA["properties"]["provider-overrides"]["additionalProperties"]
    scoped = provider["properties"]["routing-overrides"]
    assert list(scoped["properties"]) == ["format"] and scoped["additionalProperties"] is False
    assert scoped["properties"]["format"]["enum"] == top["format"]["enum"]
    deprecated = [top["pipelines"], top["table-in-orchestrator"],
                  _SCHEMA["properties"]["admin-ui"]["properties"]["auto-sync-on-save"]]
    assert all(node["deprecated"] is True for node in deprecated)


@pytest.mark.parametrize("field,value", AGREEMENT_CASES)
def test_schema_and_validator_agree_on_values(field, value):
    jsonschema = pytest.importorskip("jsonschema")
    by_schema = jsonschema.Draft7Validator(_ROLE_SCHEMA).is_valid({field: value})
    findings = rm.validate_routing_entry(
        {field: value}, path="roles.tester", kind="override",
        known_targets=_FRAMEWORK, intents=[])
    assert by_schema == (not findings)


def _load(tmp_path: Path, extra: dict) -> dict:
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({
        "project": {"name": "probe", "prefix": "pr"}, "ai-providers": ["Claude"], **extra,
    }), encoding="utf-8")
    return config_lib.load_config(path)


@pytest.mark.parametrize("has_jsonschema", [True, False])
def test_out_of_range_override_warns_once_and_does_not_abort(
        monkeypatch, capsys, tmp_path, has_jsonschema):  # Review Focus 2
    if has_jsonschema:
        pytest.importorskip("jsonschema")
    monkeypatch.setattr(config_lib, "_JSONSCHEMA_AVAILABLE", has_jsonschema)
    config = _load(tmp_path, {
        "routing-overrides": {"roles": {"tester": {"priority": 200, "triggers": []}}},
        "provider-overrides": {"Claude": {"routing-overrides": {"format": False}}},
    })
    captured = capsys.readouterr()
    assert "priority" not in captured.out + captured.err
    assert "routing-overrides" not in captured.out + captured.err
    assert config["provider-overrides"]["Claude"]["routing-overrides"]["format"] == "off"
    model = resolve_config(config)
    assert not model.violations
    assert sum("tester.priority" in w for w in model.warnings) == 1


@pytest.mark.parametrize("has_jsonschema", [True, False])
def test_unknown_routing_keys_are_left_to_the_resolver(monkeypatch, tmp_path, has_jsonschema):
    monkeypatch.setattr(config_lib, "_JSONSCHEMA_AVAILABLE", has_jsonschema)
    config = _load(tmp_path, {
        "routing-overrides": {"typo": 1, "roles": {"tester": {"keywords": []}}},
        "provider-overrides": {"Claude": {"routing-overrides": {"roles": {}}}},
    })
    assert _codes(resolve_config(config).violations) == ["routing.field-not-allowed"] * 3


@pytest.mark.parametrize("extra", [
    {"delegation": {"typo": 1}},
    {"provider-overrides": {"Claude": {"typo": 1}}},
])
def test_other_unknown_keys_still_abort(tmp_path, extra):
    pytest.importorskip("jsonschema")
    with pytest.raises(SystemExit):
        _load(tmp_path, extra)


def test_old_pipelines_key_warns_with_ready_to_paste_replacement(tmp_path):
    config = _load(tmp_path, {"routing-overrides": {
        "pipelines": {"quick-fix": {"signal_keywords": ["Hotfix"]}}}})
    warning = resolve_config(config).warnings[0]
    assert "quality-pipelines.overrides.quick-fix.signal_keywords" in warning


def test_table_in_orchestrator_and_auto_sync_warn_as_ineffective(tmp_path):
    config = _load(tmp_path, {
        "routing-overrides": {"table-in-orchestrator": "auto"},
        "admin-ui": {"auto-sync-on-save": False},
    })
    model = resolve_config(config)
    assert not model.violations
    assert [w.split(": ")[2] for w in model.warnings] == [
        "admin-ui.auto-sync-on-save", "routing-overrides.table-in-orchestrator"]
    assert all("has no effect" in w for w in model.warnings)
    # The admin-ui key is no routing value: it must not block a routing save.
    assert [w for w in rm.routing_write_errors(model) if "admin-ui" in w] == []


# --- AC-33: routing text carries no provider name ---------------------------

def test_routing_modules_contain_no_provider_name_literal():
    providers = yaml.safe_load((_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    names = set(providers["providers"])
    assert names
    for rel in ("scripts/lib/routing_manifest.py", "scripts/lib/routing_text.py",
                "scripts/lib/routing_scale.py"):
        tree = ast.parse((_ROOT / rel).read_text(encoding="utf-8"), filename=rel)
        literals = {node.value for node in ast.walk(tree)
                    if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        assert not names & literals, (rel, sorted(names & literals))


# --- not_for (Task 4, IC-4 to IC-6, AC-24) --------------------------------

NOT_FOR = [{"when": "Bug nur melden", "delegate_to": "feedback"}]


def test_not_for_override_reaches_the_rule():
    model = resolve(roles={"developer": {"not_for": NOT_FOR}})
    assert (model.violations, model.warnings) == ((), ())
    rules = get_routing_rules(_ROOT, _config(), {}, model=model)["rules"]
    assert next(r for r in rules if r["agent"] == "developer")["not_for"] == NOT_FOR


@pytest.mark.parametrize("target", ["nobody", "developer", "orchestrator", "pipeline:nope"])
def test_unknown_self_or_orchestrator_delegate_aborts(target):
    model = resolve(roles={"developer": {"not_for": [{"when": "Bug melden", "delegate_to": target}]}})
    assert _codes(model.violations) == ["routing.unknown-delegate"]


@pytest.mark.parametrize("value", [
    "x", [{}], [{"when": "x"}], [{"when": "a;b"}], [{"when": "ok", "then": "x"}],
    [{"when": "ok", "delegate_to": None}], [{"when": f"Fall {n}"} for n in range(4)]])
def test_malformed_not_for_override_is_in_grace(value):
    model = resolve(roles={"developer": {"not_for": value}})
    assert not model.violations
    assert _codes(model.warnings) == ["routing.invalid-entry"]


@pytest.mark.parametrize("not_for", [[{"delegate_to": "tester"}], ["x"]])
def test_malformed_framework_not_for_never_raises(tmp_path, not_for):
    root = _framework_root(
        tmp_path,
        {"roles": {"tester": {"routing": {"addressability": "keyword"}}}},
        manifest={"schema": 1, "intents": {},
                  "roles": {"tester": {"triggers": ["Test"], "not_for": not_for}}})
    model = _resolve_against(root, {})
    assert _codes(model.violations) == ["routing.invalid-entry"]


@pytest.mark.parametrize("chain", [
    {"developer": "tester", "tester": "developer"},
    {"developer": "tester", "tester": "feedback", "feedback": "developer"}])
def test_chain_for_the_same_case_is_a_cycle(chain):
    model = resolve(roles={role: {"not_for": [{"when": "Bug melden", "delegate_to": target}]}
                           for role, target in chain.items()})
    assert _codes(model.violations) == ["routing.not-for-cycle"]
    assert all(role in model.violations[0] for role in chain)


def test_name_only_project_role_drops_triggers_examples_and_not_for():
    """M-04/IC-5: name_only removes the keyword surface from the result."""
    config = {"ai-providers": ["Claude"], "project-roles": {"billing": {
        "short_desc": "Abrechnung",
        "routing": {"schema": 1, "addressability": "name_only",
                    "name_only_reason": "only by name",
                    "triggers": ["SEPA"], "examples": ["Rechne ab."],
                    "not_for": [{"when": "Code ändern", "delegate_to": "developer"}]}}}}
    model = resolve_config(config)
    assert (model.violations, model.warnings) == ((), ())
    routing = model.roles["billing"]["routing"]
    assert routing["addressability"] == "name_only"
    assert not (routing.get("triggers") or routing.get("examples") or routing.get("not_for"))
    for field in ("triggers", "examples", "not_for"):
        assert f"billing.{field}" not in model.sources
    rules = get_routing_rules(_ROOT, config, {}, model=model)["rules"]
    assert not any(rule["agent"] == "billing" for rule in rules)


def test_not_for_cycle_over_a_project_role_reports_actual_sources():
    """m-04: the cycle message names project/override, not a fixed pair."""
    config = {"ai-providers": ["Claude"],
              "project-roles": {"billing": {
                  "short_desc": "Abrechnung",
                  "routing": {"schema": 1, "addressability": "keyword",
                              "triggers": ["SEPA"],
                              "not_for": [{"when": "Bug melden",
                                           "delegate_to": "developer"}]}}},
              "routing-overrides": {"roles": {"developer": {
                  "not_for": [{"when": "Bug melden", "delegate_to": "billing"}]}}}}
    model = resolve_config(config)
    assert _codes(model.violations) == ["routing.not-for-cycle"]
    message = model.violations[0]
    assert "project" in message and "override" in message
    assert "project-roles" in message and "routing-overrides.roles" in message


@pytest.mark.parametrize("config_of", [
    lambda: {**_config(), "routing-extensions": {"schema": 1, "roles": {
        "tester": {"triggers": ["OWASP"]}}}},
    lambda: {**_config(), "project-roles": {"billing": {
        "short_desc": "Abrechnung",
        "routing": {"schema": 1, "addressability": "keyword", "triggers": ["OWASP"]}}}},
])
def test_protected_trigger_in_project_source_warns_and_takes_effect(config_of):
    """AC-21: project extension/project role warns and the trigger still works."""
    config = config_of()
    model = resolve_config(config)
    assert not model.violations
    assert _codes(model.warnings) == ["routing.protected-trigger"]
    rules = get_routing_rules(_ROOT, config, {}, model=model)["rules"]
    assert any("OWASP" in rule["keywords"] for rule in rules)


@pytest.mark.parametrize("char", ["\x1b", "\u202e"])
def test_control_characters_in_field_keys_are_escaped(char):
    model = resolve(roles={"tester": {f"bad{char}": 1}})
    assert model.violations
    assert all(char not in message for message in model.violations)
    assert any(f"\\u{ord(char):04x}" in message for message in model.violations)


def test_framework_routing_model_collects_all_skills_and_plugins():
    """M-03: framework_routing_model runs with everything=True."""
    model = rm.framework_routing_model(_ROOT)
    assert "quality-auditor" in model.skill_targets
    assert "home-organization-specialist" in model.roles
    assert "Playwright" in _triggers(model, "e2e-tester")
    assert "Graphify" in _triggers(model, "explorer")
    assert model.violations == ()


def test_active_skill_fragment_renders_its_own_routing_line(monkeypatch):
    """AC-17: an active approved skill with a fragment gets a rendered line."""
    from lib.agents import render_routing_lines

    _patch_fragments(monkeypatch, skills={"grid": {
        "role": "grid-specialist", "approved": True, "enabled-by-default": True,
        "short_desc": "Gridfinity layouts",
        "routing": {"schema": 1, "roles": {"grid-specialist": {
            "triggers": ["Gridfinity"], "examples": {"de": ["Plane ein Raster."]}}}}}})
    config = {**_config(), "external-skills": {"grid": {"enabled": True}}}
    model = resolve_config(config)
    assert model.skill_targets == ("grid-specialist",)
    rules = get_routing_rules(_ROOT, config, {}, model=model)["rules"]
    lines = render_routing_lines(rules, [], [])
    line = next(line for line in lines.splitlines()
                if line.startswith("grid-specialist|"))
    assert "Gridfinity" in line


def test_mutual_references_for_different_cases_are_fine():
    model = resolve(roles={
        "developer": {"not_for": [{"when": "Bug nur melden", "delegate_to": "feedback"}]},
        "feedback": {"not_for": [{"when": "Fehler beheben", "delegate_to": "developer"}]}})
    assert model.violations == ()


def test_inactive_delegate_drops_only_the_target():
    config = {**_config({"developer": {"not_for": NOT_FOR}}), "roles": ["developer", "tester"]}
    infos = []
    rules = get_routing_rules(_ROOT, config, {}, model=resolve_config(config), info_sink=infos)
    rule = next(r for r in rules["rules"] if r["agent"] == "developer")
    assert rule["not_for"] == [{"when": "Bug nur melden"}]
    assert len(infos) == 1 and "feedback" in infos[0]


def test_unquoted_yes_survives_the_config_load(tmp_path):
    """PyYAML turns the key into True; the schema check must not see that."""
    from lib.config import load_config
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir()
    path.write_text(
        "ai-providers: [Claude]\nrouting-extensions:\n  schema: 1\n  complexity:\n    levels:\n"
        "      C3:\n        criteria:\n          - id: x-run\n            ask: 'Ist das so?'\n"
        "            yes: 'Ein Beispiel.'\n", encoding="utf-8")
    config = load_config(path)
    criterion = config["routing-extensions"]["complexity"]["levels"]["C3"]["criteria"][0]
    assert sorted(criterion) == ["ask", "id", "yes"]
