# tests/test_routing_fragments.py
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_fragments as rf  # noqa: E402
from lib.consistency.routing_fragments_check import check_routing_targets  # noqa: E402
from lib.role_config import load_roles_config  # noqa: E402

_ROLES = ("developer", "tester", "e2e-tester", "security-auditor")
_SKILL = {"triggers": ["Gridfinity"], "examples": {"de": ["Plane ein Raster."]}}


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
    ({"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}, "selections": {}},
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
