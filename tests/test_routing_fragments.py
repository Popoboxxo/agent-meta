# tests/test_routing_fragments.py
import copy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_fragments as rf  # noqa: E402
from lib import routing_selection as rs  # noqa: E402
from lib.active_set import ActiveSet  # noqa: E402
from lib.consistency.routing_fragments_check import check_routing_targets  # noqa: E402
from lib.role_config import load_roles_config  # noqa: E402
from lib.routing_manifest import resolve_routing_model  # noqa: E402

_ROLES = ("developer", "tester", "e2e-tester", "security-auditor")
_SPECIALISTS = ("frontend-reviewer", "ui-reviewer", "database-reviewer",
                "backend-reviewer", "security-auditor")
_EXTRA_ROLES = ("tester", "validator", "documenter", "explorer")
_IMPLEMENTERS = ("junior-developer", "developer", "senior-developer", "principal-developer",
                 "frontend-component-engineer", "refactoring-specialist")
_SKILL = {"triggers": ["Gridfinity"], "examples": {"de": ["Plane ein Raster."]}}
_PROJECT_ROLE = {"short_desc": "Abrechnung", "routing": {
    "addressability": "keyword", "triggers": ["SEPA"]}}
_PY_RULE = {"id": "x-all", "paths": ["**/*.py"], "roles": ["tester"]}


def _resolve(config=None):
    roles = frozenset(_SPECIALISTS + _EXTRA_ROLES + _IMPLEMENTERS)
    active = ActiveSet(roles=roles, routable=roles, known_roles=roles, sources={}, gates={},
                       gate_dropped=(), missing_template=(), producers={}, raw_roles=None)
    return resolve_routing_model(_ROOT, _ROOT / ".tmp" / "no-project", config or {}, active)


def _fragment(role, entry, **extra):
    return {"schema": 1, "roles": {role: entry}, **extra}


@pytest.fixture
def collect(monkeypatch, tmp_path):
    def run(config=None, *, skills=None, plugins=None, everything=False):
        monkeypatch.setattr(rf, "load_external_skills_config",
                            lambda _root: {"repos": {}, "skills": skills or {}})
        monkeypatch.setattr(rf, "load_plugin_catalog", lambda *_a, **_k: plugins or {})
        return rf.collect_sources(_ROOT, tmp_path, config or {}, framework_roles=_ROLES,
                                  everything=everything)
    return run


def _skill(entry=_SKILL, role="grid", fragment_role=None, **extra):
    return {"role": role, "approved": True, "enabled-by-default": True, "description": "Grid",
            "routing": _fragment(fragment_role or role, entry), **extra}


def _codes(messages):
    return [message.split(": ", 1)[0] for message in messages]


def test_active_approved_skill_is_an_owner(collect):
    found = collect(skills={"s": _skill()})
    assert found.errors == ()
    assert [(s.name, s.kind, s.role) for s in found.sources] == [("skill:s", "skill", "grid")]


@pytest.mark.parametrize("change,warnings", [
    ({"enabled-by-default": False}, []),
    ({"approved": False}, ["routing.skill-not-approved"]),
    ({"approved": "yes"}, ["routing.skill-not-approved"]),
])
def test_inactive_or_unapproved_skill_gives_no_source(collect, change, warnings):
    found = collect(skills={"s": {**_skill(), **change}})
    assert (found.sources, found.errors, _codes(found.warnings)) == ((), (), warnings)


def test_unapproved_skill_warning_names_wrapper_and_missing_line(collect):
    """m-01/AC-17: the warning explains both facts: wrapper exists, no line."""
    found = collect(skills={"s": {**_skill(), "approved": False}})
    assert _codes(found.warnings) == ["routing.skill-not-approved"]
    warning = found.warnings[0]
    assert "wrapper is still generated" in warning
    assert "gets no routing line" in warning


def test_plugins_come_sorted_and_before_the_extension(collect):
    plugins = {pid: {"kind": "cli-tool", "routing": _fragment("tester", {"triggers": [trigger]})}
               for pid, trigger in (("zeta", "Zeta"), ("alpha", "Alpha"))}
    config = {"plugins": {"zeta": {"enabled": True}, "alpha": {"enabled": True}},
              "routing-extensions": _fragment("tester", {"triggers": ["Regressionslauf"]})}
    found = collect(config, plugins=plugins)
    assert [s.name for s in found.sources] == ["plugin:alpha", "plugin:zeta", "extension"]


@pytest.mark.parametrize("fragment,code", [
    ({"roles": {"tester": {"triggers": ["X1"]}}}, "routing.unsupported-schema"),
    ({"schema": 2, "roles": {"tester": {"triggers": ["X1"]}}}, "routing.unsupported-schema"),
    ({"schema": 1}, "routing.invalid-entry"),
    (None, "routing.invalid-entry"),
    ({"schema": 1, "roles": {"tester": None}}, "routing.invalid-entry"),
    ({"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}, "complexity": {}},
     "routing.field-not-allowed"),
    (_fragment("tester", {"triggers": ["X1"], "examples": ["y"]}), "routing.field-not-allowed"),
    (_fragment("tester", {"triggers": [f"T{n}" for n in range(5)]}), "routing.invalid-entry"),
    (_fragment("nobody", {"triggers": ["X1"]}), "routing.unknown-role"),
    (_fragment("developer", {"triggers": ["OWASP"]}), "routing.protected-trigger"),
    (_fragment("developer", {"triggers": ["Code Review"]}), "routing.protected-trigger"),
    (_fragment("developer", {"triggers": ["Code Review starten"]}), "routing.protected-trigger"),
])
def test_invalid_plugin_fragment(collect, fragment, code):
    found = collect({"plugins": {"p": {"enabled": True}}},
                    plugins={"p": {"kind": "cli-tool", "routing": fragment}})
    assert _codes(found.errors) == [code]
    assert found.sources == ()
    inactive = collect({"plugins": {"p": {"enabled": False}}},
                       plugins={"p": {"kind": "cli-tool", "routing": fragment}})
    assert inactive.errors == ()


@pytest.mark.parametrize("entry,code", [
    ({"triggers": ["Grid"]}, "routing.invalid-entry"),
    ({**_SKILL, "priority": 51}, "routing.invalid-entry"),
    ({**_SKILL, "size_class": "S"}, "routing.field-not-allowed"),
    ({**_SKILL, "triggers": ["OWASP."]}, "routing.protected-trigger"),
    ({**_SKILL, "triggers": ["OWASP"]}, "routing.protected-trigger"),
    ({**_SKILL, "examples": {"de": ["Starte ein Audit, sofort."]}}, "routing.protected-trigger"),
    ({**_SKILL, "examples": {"de": ["Prüfe das mit OWASP."]}}, "routing.protected-trigger"),
])
def test_invalid_skill_entry(collect, entry, code):
    assert _codes(collect(skills={"s": _skill(entry)}).errors) == [code]


def test_skill_may_only_describe_its_own_role(collect):
    found = collect(skills={"s": _skill(fragment_role="developer")})
    assert _codes(found.errors) == ["routing.field-not-allowed"]


@pytest.mark.parametrize("skills", [
    {"s": _skill(role="tester")},
    {"a": _skill(), "b": _skill()},
])
def test_two_owners_conflict(collect, skills):
    assert _codes(collect(skills=skills).errors) == ["routing.owner-conflict"]


def test_project_role_old_form_is_read_with_a_warning(collect):
    role = {"short_desc": "x", "routing": {"addressability": "keyword"},
            "routing_patterns": {"keywords": ["SEPA"], "examples": ["Prüfe SEPA."]}}
    found = collect({"project-roles": {"billing": role}})
    assert found.sources[0].entry == {
        "addressability": "keyword", "triggers": ["SEPA"], "examples": ["Prüfe SEPA."]}
    assert _codes(found.warnings) == ["config.deprecated-key"]
    assert "project-roles.billing.routing" in found.warnings[0]


def test_both_forms_at_once_are_an_error(collect):
    role = {"short_desc": "x", "routing": {"triggers": ["SEPA"]},
            "routing_patterns": {"keywords": ["SEPA"]}}
    assert _codes(collect({"project-roles": {"billing": role}}).errors) == ["routing.invalid-entry"]


def test_project_role_routing_may_carry_schema(collect):
    role = {"short_desc": "x", "routing": {"schema": 1, "addressability": "keyword",
                                           "triggers": ["SEPA"]}}
    found = collect({"project-roles": {"billing": role}})
    assert found.errors == ()
    assert found.sources[0].entry == {"addressability": "keyword", "triggers": ["SEPA"]}


def test_project_role_routing_rejects_another_schema_version(collect):
    role = {"short_desc": "x", "routing": {"schema": 2, "addressability": "keyword",
                                           "triggers": ["SEPA"]}}
    found = collect({"project-roles": {"billing": role}})
    assert _codes(found.errors) == ["routing.unsupported-schema"]


@pytest.mark.parametrize("config", [
    {"routing-extensions": _fragment("developer", {"triggers": ["OWASP"]})},
    {"project-roles": {"billing": {"short_desc": "x", "routing": {
        "addressability": "keyword", "triggers": ["OWASP"]}}}},
])
def test_project_sources_may_take_protected_triggers_visibly(collect, config):
    found = collect(config)
    assert found.errors == ()
    assert _codes(found.warnings) == ["routing.protected-trigger"]


def test_everything_collects_inactive_approved_skill(collect):
    found = collect(skills={"s": _skill(**{"enabled-by-default": False})}, everything=True)
    assert [s.name for s in found.sources] == ["skill:s"]


def test_everything_ignores_errors_in_unapproved_skills(collect):
    skill = {**_skill(), "approved": False, "routing": {"schema": 1}}
    found = collect(skills={"s": skill}, everything=True)
    assert (found.sources, found.errors, found.warnings) == ((), (), ())


def test_everything_collects_inactive_plugin_without_config(collect):
    plugins = {"p": {"kind": "cli-tool", "routing": _fragment("tester", {"triggers": ["X1"]})}}
    found = collect(plugins=plugins, everything=True)
    assert [s.name for s in found.sources] == ["plugin:p"]


def test_every_shipped_fragment_is_valid():
    found = rf.collect_sources(_ROOT, _ROOT / ".tmp" / "no-project", {},
                               framework_roles=load_roles_config(_ROOT)["roles"], everything=True)
    assert found.errors == ()
    assert {s.name for s in found.sources} == {
        "plugin:graphify", "plugin:playwright", "skill:home-organization",
        "skill:opengrid-openscad", "skill:reqogniloom-change-manager",
        "skill:reqogniloom-quality-auditor", "skill:reqogniloom-requirements-architect",
        "skill:reqogniloom-risk-analyst", "skill:reqogniloom-test-engineer"}


def test_missing_wrapper_of_an_active_skill_is_reported(tmp_path):
    model = SimpleNamespace(skill_targets=("grid",))
    capabilities = {"P": {"agents_dir": "agents", "agent_ext": ".md"}}
    found = check_routing_targets(tmp_path, ["P"], capabilities, None, model=model)
    assert [(f.severity.value, f.check) for f in found] == [("WARNING", "routing.target-missing")]
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "grid.md").write_text("x", encoding="utf-8")
    assert check_routing_targets(tmp_path, ["P"], capabilities, None, model=model) == []


# --- M-02: not_for delegate_to may name a pipeline (IC-6) -------------------

def test_project_role_not_for_accepts_a_framework_pipeline(collect):
    role = {"short_desc": "x", "routing": {
        "addressability": "keyword", "triggers": ["SEPA"],
        "not_for": [{"when": "Bug melden", "delegate_to": "pipeline:quick-fix"}]}}
    found = collect({"project-roles": {"billing": role}})
    assert found.errors == ()


def test_project_role_not_for_accepts_a_project_pipeline(collect):
    role = {"short_desc": "x", "routing": {
        "addressability": "keyword", "triggers": ["SEPA"],
        "not_for": [{"when": "Bug melden", "delegate_to": "pipeline:my-custom"}]}}
    config = {"project-roles": {"billing": role},
              "quality-pipelines": {"custom-pipelines": {"my-custom": {"signal_keywords": ["X"]}}}}
    assert collect(config).errors == ()


def test_skill_not_for_accepts_a_pipeline(collect):
    entry = {**_SKILL, "not_for": [{"when": "Raster planen", "delegate_to": "pipeline:quick-fix"}]}
    found = collect(skills={"s": _skill(entry)})
    assert found.errors == ()


def test_unknown_pipeline_delegate_is_rejected(collect):
    entry = {**_SKILL, "not_for": [{"when": "Raster planen", "delegate_to": "pipeline:nope"}]}
    assert _codes(collect(skills={"s": _skill(entry)}).errors) == ["routing.unknown-delegate"]


# --- m-02: control characters in fragment keys stay escaped ----------------

@pytest.mark.parametrize("char", ["\x1b", "\u202e"])
def test_control_characters_in_fragment_keys_are_escaped(collect, char):
    escaped = f"\\u{ord(char):04x}"
    found = collect(
        {"project-roles": {char + "billing": {"short_desc": "x", "routing": {
            "addressability": "keyword", "triggers": ["SEPA"]}}},
         "plugins": {"p": {"enabled": True}},
         "routing-extensions": _fragment("tester" + char, {"triggers": ["X1"]})},
        plugins={"p": {"kind": "cli-tool", "routing": _fragment("dev" + char, {"triggers": ["X1"]})}})
    assert found.errors
    assert all(char not in message for message in found.errors)
    assert any(escaped in message for message in found.errors)


# --- M-01: the wrapper file is always <role>.md, never agent_ext ------------

@pytest.mark.parametrize("ext", [".md", ".toml"])
def test_wrapper_file_is_role_md_for_any_agent_ext(tmp_path, ext):
    model = SimpleNamespace(skill_targets=("grid",))
    capabilities = {"P": {"agents_dir": "agents", "agent_ext": ext}}
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "grid.md").write_text("x", encoding="utf-8")
    assert check_routing_targets(tmp_path, ["P"], capabilities, None, model=model) == []
    (tmp_path / "agents" / "grid.md").unlink()
    found = check_routing_targets(tmp_path, ["P"], capabilities, None, model=model)
    assert [(f.check, f.file) for f in found] == [("routing.target-missing", "agents/grid.md")]


# --- Stage 6a Task 5: fragments extend selections (IC-12, AC-34) ------------

def _fragment_skill(role="grid", selection=None, **fragment_extra):
    routing = {"schema": 1, "roles": {role: _SKILL}, **fragment_extra}
    if selection is not None:
        routing["selections"] = selection
    return {"role": role, "approved": True, "enabled-by-default": True,
            "description": "Grid", "routing": routing}


def _plugin_config(fragment, *, project_roles=None, enabled=True):
    config = {"plugins": {"p": {"enabled": enabled}}}
    if project_roles:
        config["project-roles"] = project_roles
    plugins = {"p": {"kind": "cli-tool", "routing": fragment}}
    return config, plugins


def test_skill_selection_rule_with_own_role_is_valid(collect):
    rule = {"id": "grid", "paths": ["**/*.grid"], "roles": ["grid"]}
    found = collect(skills={"s": _fragment_skill(
        selection={"review": {"rules": [rule]}})})
    assert found.errors == ()
    assert [c.name for c in found.selection_contributions] == ["review"]


def test_skill_selection_rejects_foreign_role_path_groups_and_new_selection(collect):
    rule = {"id": "x-rule", "paths": ["**/*.py"], "roles": ["developer"]}
    foreign = collect(skills={"s": _fragment_skill(
        selection={"review": {"rules": [rule]}})})
    assert _codes(foreign.errors) == ["routing.field-not-allowed"]
    groups = collect(skills={"s": _fragment_skill(
        path_groups={"sensitive": ["**/x/**"]})})
    assert _codes(groups.errors) == ["routing.field-not-allowed"]
    new_selection = collect(skills={"s": _fragment_skill(
        selection={"papers": {"rules": [
            {"id": "docs", "paths": ["docs/**"], "roles": ["grid"]}]}})})
    assert _codes(new_selection.errors) == ["routing.invalid-entry"]


def test_plugin_selection_rule_with_framework_role_is_valid(collect):
    fragment = {"schema": 1, "selections": {"review": {"rules": [
        {"id": "py", "paths": ["**/*.py"], "roles": ["tester"]}]}}}
    config, plugins = _plugin_config(fragment)
    found = collect(config, plugins=plugins)
    assert found.errors == ()
    assert [c.name for c in found.selection_contributions] == ["review"]


def test_plugin_selection_rejects_project_role_path_groups_and_new_selection(collect):
    project_rule = {"id": "billing", "paths": ["src/billing/**"], "roles": ["billing"]}
    config, plugins = _plugin_config(
        {"schema": 1, "selections": {"review": {"rules": [project_rule]}}},
        project_roles={"billing": _PROJECT_ROLE})
    assert _codes(collect(config, plugins=plugins).errors) == ["routing.field-not-allowed"]
    config, plugins = _plugin_config(
        {"schema": 1, "path-groups": {"sensitive": ["**/x/**"]}})
    assert _codes(collect(config, plugins=plugins).errors) == ["routing.field-not-allowed"]
    config, plugins = _plugin_config(
        {"schema": 1, "selections": {"papers": {"pick": "all", "rules": [
            {"id": "docs", "paths": ["docs/**"], "roles": ["tester"]}]}}})
    assert _codes(collect(config, plugins=plugins).errors) == ["routing.invalid-entry"]


def test_extension_selection_rule_new_selection_and_pattern_are_valid(collect):
    billing_rule = {"id": "billing", "paths": ["src/billing/**"], "roles": ["billing"]}
    config = {"project-roles": {"billing": _PROJECT_ROLE}, "routing-extensions": {
        "schema": 1,
        "selections": {
            "review": {"rules": [billing_rule]},
            "papers": {"pick": "all", "rules": [
                {"id": "docs", "paths": ["docs/**"], "roles": ["tester"]}]}},
        "path-groups": {"sensitive": ["**/secrets/**"]}}}
    found = collect(config)
    assert found.errors == ()
    assert sorted(c.name for c in found.selection_contributions) == ["papers", "review"]
    assert [c.name for c in found.path_group_contributions] == ["sensitive"]


def test_extension_rule_may_reference_existing_path_group(collect):
    valid = {"routing-extensions": {"schema": 1, "selections": {"review": {"rules": [
        {"id": "auth", "path-groups": ["sensitive"], "roles": ["tester"]}]}}}}
    found = collect(valid)
    assert found.errors == ()
    assert [c.name for c in found.selection_contributions] == ["review"]
    unknown = {"routing-extensions": {"schema": 1, "selections": {"review": {"rules": [
        {"id": "auth", "path-groups": ["missing-group"], "roles": ["tester"]}]}}}}
    bad = collect(unknown)
    assert _codes(bad.errors) == ["routing.invalid-entry"]
    assert any("unknown path group" in error for error in bad.errors)


def test_plugin_rule_may_reference_existing_path_group(collect):
    rule = {"id": "auth", "path-groups": ["sensitive"], "roles": ["tester"]}
    config, plugins = _plugin_config(
        {"schema": 1, "selections": {"review": {"rules": [rule]}}})
    assert collect(config, plugins=plugins).errors == ()
    bad_rule = {**rule, "path-groups": ["missing-group"]}
    config, plugins = _plugin_config(
        {"schema": 1, "selections": {"review": {"rules": [bad_rule]}}})
    assert _codes(collect(config, plugins=plugins).errors) == ["routing.invalid-entry"]


def test_skill_rule_may_reference_existing_path_group(collect):
    rule = {"id": "grid", "path-groups": ["sensitive"], "roles": ["grid"]}
    found = collect(skills={"s": _fragment_skill(
        selection={"review": {"rules": [rule]}})})
    assert found.errors == ()


def test_extension_selection_rejects_tenth_pattern_new_group_and_orchestrator(collect):
    too_many = {"schema": 1, "path-groups": {
        "sensitive": [f"**/p{n}/**" for n in range(11)]}}
    assert _codes(collect({"routing-extensions": too_many}).errors) == ["routing.invalid-entry"]
    new_group = {"schema": 1, "path-groups": {"brand-new": ["**/x/**"]}}
    assert _codes(collect({"routing-extensions": new_group}).errors) == ["routing.invalid-entry"]
    orchestrator = {"schema": 1, "selections": {"review": {"rules": [
        {"id": "bad", "paths": ["**/*.py"], "roles": ["orchestrator"]}]}}}
    assert _codes(collect({"routing-extensions": orchestrator}).errors) == ["routing.invalid-entry"]


def test_override_disable_rules_accepts_plain_and_fragment_ids_and_rejects_bad_input():
    model = _resolve({"routing-overrides": {"selections": {
        "review": {"disable-rules": ["ui"]}}}})
    assert model.violations == ()
    assert "ui" not in {r["id"] for r in model.selections["review"]["rules"]}
    config = {
        "routing-extensions": {"schema": 1, "selections": {"review": {"rules": [_PY_RULE]}}},
        "routing-overrides": {"selections": {
            "review": {"disable-rules": ["extension:x-all"]}}}}
    model = _resolve(config)
    assert model.violations == ()
    assert "extension:x-all" not in {r["id"] for r in model.selections["review"]["rules"]}
    unknown = _resolve({"routing-overrides": {"selections": {
        "review": {"disable-rules": ["nope"]}}}})
    assert _codes(unknown.violations) == ["routing.invalid-entry"]
    rules_override = _resolve({"routing-overrides": {"selections": {
        "review": {"rules": [_PY_RULE]}}}})
    assert _codes(rules_override.violations) == ["routing.field-not-allowed"]


def _extension(rule):
    return {"routing-extensions": {"schema": 1, "selections": {"review": {"rules": [rule]}}}}


def _roles(model, path):
    return set(rs.select_specialists(model, "review", files=[path]).roles)


def test_fragments_only_add_reviewers():
    base = _resolve({})
    more = _resolve(_extension({"id": "x-all", "paths": ["**/*.py"], "roles": ["tester"]}))
    for path in ("src/ui/Form.tsx", "app/api/x.py", "src/auth/login.ts", "docs/guide.md"):
        assert _roles(base, path) <= _roles(more, path)
    assert "tester" in _roles(more, "app/api/x.py")


def test_disabled_security_rule_warns():
    model = _resolve({"routing-overrides": {"selections": {"review": {"disable-rules": ["security"]}}}})
    assert _roles(model, "src/auth/login.ts") == set()
    assert any(w.startswith("routing.security-rule-disabled:") for w in model.warnings)


def test_nine_active_roles_warn():
    model = _resolve(_extension({"id": "x-many", "paths": ["**/*.py"],
                                 "roles": ["tester", "validator", "documenter", "explorer"]}))
    assert any(w.startswith("routing.selection-size:") for w in model.warnings)
    assert not any(w.startswith("routing.selection-size:") for w in _resolve({}).warnings)


# --- Stage 6b Task 3: fragments on pick: one (IC-12) -------------------------

def _implement(rule, **extra):
    return {"routing-extensions": {"schema": 1, "selections": {"implement": {"rules": [rule], **extra}}}}


@pytest.mark.parametrize("paths,valid", [
    (["src/grid/**"], True), (["**/*.scad"], True),
    (["**"], False), (["**/*"], False), (["**/*.*"], False), (["src/**", "**/*"], False),
    (["**/[A-Z]*"], False), (None, False),
])
def test_skill_needs_a_real_path_to_take_over_an_implementation(collect, paths, valid):
    rule = {"id": "own", "roles": ["grid"],
            **({"paths": paths} if paths else {"when": "Rasterteile"})}
    skill = _skill()
    skill["routing"]["selections"] = {"implement": {"rules": [rule]}}
    assert (collect(skills={"s": skill}).errors == ()) is valid


def test_plugin_cannot_join_a_single_choice_selection(collect):
    fragment = {"schema": 1, "selections": {"implement": {
        "rules": [{"id": "x", "paths": ["src/**"], "roles": ["tester"]}]}}}
    found = collect({"plugins": {"p": {"enabled": True}}},
                    plugins={"p": {"kind": "cli-tool", "routing": fragment}})
    assert len(found.errors) == 1 and "implement" in found.errors[0]


def test_project_rule_wins_and_matrix_stays_framework_only():
    rule = {"id": "x-own", "paths": ["src/core/**"], "roles": ["tester"]}
    model = _resolve(_implement(rule))
    assert rs.select_specialists(model, "implement", files=["src/core/a.py"], size="XL",
                                 complexity="C4").roles == ("tester",)
    assert _resolve(_implement(rule, matrix={})).violations


def test_clamped_matrix_role_warns_only_when_configured():
    from lib.tier_mapping import MODEL_RANGE_DEFAULT
    config = {"model_range": MODEL_RANGE_DEFAULT,
              "routing-overrides": {"roles": {"senior-developer": {"size_class": "S"}}}}

    def clamped(config):
        return [w for w in _resolve(config).warnings if w.startswith("routing.matrix-clamped:")]
    assert clamped({}) == clamped({"model_range": MODEL_RANGE_DEFAULT}) == []
    assert len(clamped(config)) == 1
    assert all(word in clamped(config)[0] for word in ("senior-developer", "powerful", "balanced"))
    assert clamped({**config, "tier-overrides": {"senior-developer": "powerful"}}) == []


_SCALE = {"routing-extensions": {"schema": 1, "complexity": {"levels": {"x-C2b": {
    "after": "C2", "base": "C3", "short": "fremder Dienst", "takes": ["new-dependency"]}}}},
    "routing-overrides": {"complexity": {"default": "C2"}, "selections": {"implement": {"cells": [
        {"size": "S", "level": "x-C2b", "role": "developer", "replaces": "senior-developer"}]}}}}


def test_project_scale_reaches_the_model_and_the_overview():
    model = _resolve(_SCALE)
    assert (model.violations, model.warnings) == ((), _resolve({}).warnings)
    assert rs.select_specialists(model, "implement", files=["src/a.py"], size="S",
                                 complexity="x-C2b").roles == ("developer",)
    overridden = {key for key, source in model.sources.items() if source == "override"}
    assert {"complexity.x-C2b", "complexity.default", "implement.S/x-C2b"} <= overridden


def test_project_rule_may_name_a_project_class():
    rule = {"id": "x-pay", "paths": ["src/pay/**"], "complexity": ["x-C2b"], "roles": ["tester"]}
    config = copy.deepcopy(_SCALE)
    config["routing-extensions"]["selections"] = {"implement": {"rules": [rule]}}

    def role(level):
        return rs.select_specialists(_resolve(config), "implement", files=["src/pay/a.py"], size="M",
                                     complexity=level).roles
    assert role("x-C2b") == ("tester",) and role("C3") == ("senior-developer",)
    rule["complexity"] = ["x-Gone"]
    assert any("x-Gone" in violation for violation in _resolve(config).violations)
    rule["complexity"] = ["Gone"]
    model = _resolve(config)
    assert model.violations == () and any(w.startswith("routing.scale-drift:") for w in model.warnings)


@pytest.mark.parametrize("config", [
    {"routing-overrides": {"complexity": {"default": "C2", "levels": {}}}},
    {"routing-overrides": {"selections": {"review": {"cells": []}}}},
])
def test_scale_keys_are_only_allowed_in_their_place(config):
    assert any(v.startswith("routing.field-not-allowed:") for v in _resolve(config).violations)


def test_skill_and_plugin_cannot_change_the_scale(collect):
    scale = _SCALE["routing-extensions"]["complexity"]
    skill = _skill()
    skill["routing"]["complexity"] = scale
    assert _codes(collect(skills={"s": skill}).errors) == ["routing.field-not-allowed"]
    plugin = {"kind": "cli-tool", "routing": {"schema": 1, "complexity": scale}}
    found = collect({"plugins": {"p": {"enabled": True}}}, plugins={"p": plugin})
    assert _codes(found.errors) == ["routing.field-not-allowed"]


def test_null_cells_is_rejected():                                                  # M1
    config = copy.deepcopy(_SCALE)
    config["routing-overrides"]["selections"]["implement"]["cells"] = None
    model = _resolve(config)
    assert any(v.startswith("routing.invalid-entry:")
               and "routing-overrides.selections.implement.cells" in v
               and "expected a list" in v for v in model.violations), model.violations


@pytest.mark.parametrize("cells", [None, {}, "x", 3])
def test_invalid_cells_leave_the_framework_scale_in_force(cells):                   # F1
    config = copy.deepcopy(_SCALE)
    config["routing-overrides"]["selections"]["implement"]["cells"] = cells
    model = _resolve(config)
    framework = _resolve({})
    assert model.violations
    assert model.complexity == framework.complexity
    assert model.selections["implement"]["matrix"] == framework.selections["implement"]["matrix"]
    assert "x-C2b" not in model.complexity["order"]


def test_project_rule_on_resting_project_class_warns_and_rests():                   # m1
    config = copy.deepcopy(_SCALE)
    config["routing-extensions"]["complexity"]["levels"]["x-C2b"]["takes"] = ["gone-criterion"]
    config["routing-extensions"]["selections"] = {"implement": {"rules": [
        {"id": "x-pay", "paths": ["src/pay/**"], "complexity": ["x-C2b"], "roles": ["tester"]}]}}
    model = _resolve(config)
    assert model.violations == ()
    assert any(w.startswith("routing.scale-drift:")
               and "routing-extensions.selections.implement.rules[0].complexity" in w
               for w in model.warnings), model.warnings
    assert all(not r["id"].endswith(":x-pay")
               for r in model.selections["implement"]["rules"])
