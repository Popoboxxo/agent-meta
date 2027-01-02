"""Trigger collision pairs of intent routing (IC-9, AC-22)."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))
if str(_ROOT) not in sys.path:
    sys.path.append(str(_ROOT))

from lib.consistency import routing_collisions as rc
from lib.consistency.report import Severity


def _model(**roles):
    """roles: name=[triggers] or name={routing fields}."""
    full = {name: {"routing": {"addressability": "keyword",
                               **(value if isinstance(value, dict) else {"triggers": value})}}
            for name, value in roles.items()}
    return SimpleNamespace(roles=full, targets=tuple(sorted(full)))


def _pipes(**signals):
    return {name: {"signal_keywords": value} for name, value in signals.items()}


@pytest.mark.parametrize("left,right,rule", [
    ("Docs", "docs", "exact"),
    ("docs", "sdk docs", "token"), ("OWASP.", "owasp check", "token"),
    ("design", "systemdesign", "substring"),
    ("doc", "docker", None), ("Bug melden", "Bug beheben", None),
])
def test_rules_between_every_kind_of_owner(left, right, rule):
    pairs = [
        rc.find_collisions(_model(a=[left], b=[right]), {}),
        rc.find_collisions(_model(a=[left]), _pipes(p=[right])),
        rc.find_collisions(_model(), _pipes(p=[left], q=[right])),
    ]
    assert [[c.rule for c in found] for found in pairs] == [[rule] if rule else []] * 3


def test_same_owner_and_name_only_roles_do_not_count():
    assert rc.find_collisions(_model(a=["docs", "sdk docs"]), {}) == []
    silent = _model(a=["docs"], b={"triggers": ["docs"], "addressability": "name_only"})
    assert rc.find_collisions(silent, {}) == []


def test_pair_text_is_sorted_and_independent_of_the_order():
    one = rc.find_collisions(_model(b=["Docs"], a=["docs"]), {})[0]
    assert one.pair == "a:docs ~ b:Docs"
    assert rc.find_collisions(_model(a=["docs"]), _pipes(p=["Docs"]))[0].pair == (
        "a:docs ~ pipeline:p:Docs")


def test_framework_comparison_is_fast_enough():
    from lib.routing_manifest import framework_routing_model

    started = time.monotonic()
    rc.find_collisions(framework_routing_model(_ROOT), {})
    assert time.monotonic() - started < 10   # guard against quadratic surprises, not a benchmark


_DELEGATED = {"triggers": ["Docs"], "not_for": [{"when": "Nur lesen", "delegate_to": "b"}]}


def _check(model, entries=(), surface="framework", pipes=None, stock=()):
    return [(f.severity.value, f.check) for f in rc.check_routing_collisions(
        model, pipes or {}, list(entries), surface=surface, stock=stock)]


@pytest.mark.parametrize("surface,exact,token,substring", [
    ("framework", "ERROR", "ERROR", "WARNING"), ("validate", "ERROR", "WARNING", "INFO"),
    ("sync", "WARNING", "INFO", None), ("admin", "ERROR", "WARNING", "WARNING"),
])
def test_severity_table(surface, exact, token, substring):
    for left, right, severity in (("Docs", "docs", exact), ("docs", "sdk docs", token),
                                  ("design", "systemdesign", substring)):
        expected = [(severity, "routing.collision")] if severity else []
        assert _check(_model(a=[left], b=[right]), surface=surface) == expected


@pytest.mark.parametrize("a,entry,resolved", [
    (_DELEGATED, {"resolved_by": "not_for"}, True),
    (["Docs"], {"resolved_by": "not_for"}, False),
    ({"triggers": ["Docs"], "priority": 70}, {"resolved_by": "priority"}, True),
    (["Docs"], {"resolved_by": "priority"}, False),
    ({"triggers": ["Docs"], "priority": 50}, {"resolved_by": "priority"}, False),
    (["Docs"], {"resolved_by": "accepted", "reason": "bewusst"}, True),
    (["Docs"], {"resolved_by": "accepted"}, False),
])
def test_an_entry_must_be_backed_by_the_data(a, entry, resolved):
    found = _check(_model(a=a, b=["docs"]), [{"pair": "a:Docs ~ b:docs", **entry}])
    assert found == ([] if resolved else [("ERROR", "routing.collision-baseline")])


@pytest.mark.parametrize("a", [_DELEGATED, {"triggers": ["Docs"], "priority": 51}])
def test_data_without_an_entry_changes_nothing(a):
    assert _check(_model(a=a, b=["docs"])) == [("ERROR", "routing.collision")]


def test_an_entry_resolves_exactly_one_pair():
    model = _model(a=["Docs", "Plan"], b=["docs", "plan"])
    entry = {"pair": "a:Docs ~ b:docs", "resolved_by": "accepted", "reason": "bewusst"}
    findings = rc.check_routing_collisions(model, {}, [entry], surface="framework")
    assert [f.message.count("Plan") for f in findings] == [1]


def test_open_entries_give_one_summary_line_and_stale_ones_fail():
    model = _model(a=["Docs"], b=["docs"])
    assert _check(model, [{"pair": "a:Docs ~ b:docs"}]) == [("INFO", "routing.collision")]
    assert _check(model, [{"pair": "a:Docs ~ b:docs"}, {"pair": "a:Old ~ b:old"}]) == [
        ("ERROR", "routing.collision-baseline"), ("INFO", "routing.collision")]
    stale = [{"pair": "a:Old ~ b:old", "resolved_by": "accepted", "reason": "x"}]
    assert _check(_model(a=["X1"]), stale, surface="validate") == [
        ("WARNING", "routing.collision-baseline")]


def test_pipelines_have_no_priority():
    entry = {"pair": "pipeline:p:Docs ~ pipeline:q:docs", "resolved_by": "priority"}
    assert _check(_model(), [entry], pipes=_pipes(p=["Docs"], q=["docs"])) == [
        ("ERROR", "routing.collision-baseline")]


def test_missing_framework_baseline_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "BASELINE_RELPATH", str(tmp_path / "missing.yaml"))
    assert [f.severity for f in rc.framework_collision_findings(_ROOT)] == [Severity.ERROR]


OPEN_BASELINE_ENTRIES = {"exact": 1, "token": 78, "substring": 547}   # measured from the file


def test_framework_baseline_is_current_and_does_not_grow():
    findings = rc.framework_collision_findings(_ROOT)
    assert [f.severity for f in findings] == [Severity.INFO], [f.message for f in findings[:5]]
    assert rc.open_entry_counts(_ROOT) == OPEN_BASELINE_ENTRIES


def _project_findings(config, surface):
    from lib.active_set import compute_active_set
    from lib.routing_manifest import resolve_routing_model

    nowhere = _ROOT / ".tmp" / "no-project"
    config = {"ai-providers": ["Claude"], **config}
    active = compute_active_set(config, _ROOT, nowhere, warn_sink=[])
    model = resolve_routing_model(_ROOT, nowhere, config, active)
    return rc.project_collision_findings(_ROOT, config, model, active, surface=surface)


def _tester(*extra, **top):
    from lib.routing_source import load_routed_roles

    own = load_routed_roles(_ROOT)["tester"]["routing"]["triggers"]
    return {"routing-overrides": {"roles": {"tester": {"triggers": [*own, *extra]}}, **top}}


def test_project_without_own_triggers_is_silent():
    for surface in ("validate", "sync", "admin"):
        assert _project_findings({}, surface) == []


def test_repeating_stock_and_adding_a_harmless_trigger_is_silent():
    assert _project_findings(_tester("Zwiebelprobe"), "validate") == []


def test_own_exact_collision_fails_validate_but_not_sync():
    config = _tester("Bugfix")
    assert [f.severity for f in _project_findings(config, "validate")][0] == Severity.ERROR
    assert {f.severity for f in _project_findings(config, "sync")} <= {
        Severity.WARNING, Severity.INFO}


def test_accepted_project_entry_resolves_the_pair():
    config = _tester("Bugfix", **{"resolved-collisions": [
        {"pair": "developer:Bugfix ~ tester:Bugfix", "resolved_by": "accepted", "reason": "bewusst"}]})
    assert all("developer:Bugfix" not in f.message for f in _project_findings(config, "validate"))


def test_openscad_developer_has_no_exact_collisions():
    """SPEC R5: the domain-specific openscad-developer triggers collide with no other owner exactly."""
    from lib.pipelines import load_quality_pipelines
    from lib.routing_manifest import framework_routing_model

    collisions = rc.find_collisions(
        framework_routing_model(_ROOT), load_quality_pipelines(str(_ROOT)))
    exact = [c for c in collisions
             if c.rule == "exact" and "openscad-developer" in (c.left[0], c.right[0])]
    assert exact == []


def test_effective_signal_pipelines_pins_the_repo_pipeline_set():
    """Pin the effective pipeline set of this repo (names and sizes) explicitly."""
    from lib.active_set import compute_active_set
    from lib.io import yaml_safe_load
    from lib.pipelines import effective_signal_pipelines

    config_path = _ROOT / ".meta-config" / "project.yaml"
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml_safe_load(handle) or {}
    active = compute_active_set(config, _ROOT, _ROOT, warn_sink=[])
    effective = effective_signal_pipelines(_ROOT, config, active)
    assert sorted(effective) == [
        "bugfix", "concept-development", "concept-driven-dev", "docs-update",
        "feature-lifecycle", "quick-fix", "refactor"]
    assert {name: len(pipeline["signal_keywords"])
            for name, pipeline in effective.items()} == {
        "bugfix": 3, "concept-development": 4, "concept-driven-dev": 4,
        "docs-update": 4, "feature-lifecycle": 7, "quick-fix": 3, "refactor": 4}


def test_duplicate_triggers_of_one_owner_yield_one_pair():
    model = _model(a=["Docs"], b=["docs", "Docs", "DOCS"])
    assert len(rc.find_collisions(model, {})) == 1
    assert [(f.severity.value, f.check) for f in rc.check_routing_collisions(
        model, {}, [], surface="validate")] == [("ERROR", "routing.collision")]
    hints = rc.collision_hints(model, {}, [])
    assert [hint["pair"] for hint in hints] == ["a:Docs ~ b:docs"]


def test_duplicate_project_triggers_report_one_pair():
    config = _tester("Bugfix", "Bugfix")
    findings = [f for f in _project_findings(config, "validate")
                if "'developer':'Bugfix' ~ 'tester':'Bugfix'" in f.message]
    assert len(findings) == 1
    assert findings[0].severity is Severity.ERROR


@pytest.mark.parametrize("left,right", [
    ("Docs ~ x", "docs ~ x"),
    ("sdk:docs", "SDK:docs"),
])
def test_pair_text_with_separators_is_matched_as_a_whole_string(left, right):
    """Review Focus 1: '~' and ':' inside a trigger never split the pair text."""
    model = _model(a=[left], b=[right])
    collision = rc.find_collisions(model, {})[0]
    assert collision.rule == "exact"
    assert collision.pair == f"a:{left} ~ b:{right}"
    entry = {"pair": collision.pair, "resolved_by": "accepted", "reason": "bewusst"}
    assert rc.check_routing_collisions(model, {}, [entry], surface="framework") == []
    split = {"pair": collision.pair.split(" ~ ")[0], "resolved_by": "accepted",
             "reason": "bewusst"}
    assert rc.check_routing_collisions(model, {}, [split], surface="framework") != []


def test_stale_baseline_entry_names_the_write_command():
    """Review Focus 3: the stale-baseline text names the --write command."""
    findings = rc.check_routing_collisions(
        _model(a=["X1"]), {}, [{"pair": "a:Old ~ b:old", "resolved_by": "accepted",
                                "reason": "x"}], surface="framework")
    stale = [f for f in findings if f.check == rc.CHECK_BASELINE]
    assert len(stale) == 1
    assert "python3 scripts/lib/consistency/routing_collisions.py --write" in stale[0].suggestion


def test_triple_ownership_needs_three_entries():
    """Review Focus 4: three owners give three pairs and need three entries."""
    model = _model(a=["Docs"], b=["docs"], c=["docs"])
    assert len(rc.find_collisions(model, {})) == 3
    one = {"pair": "a:Docs ~ b:docs", "resolved_by": "accepted", "reason": "bewusst"}
    open_pairs = [f for f in rc.check_routing_collisions(
        model, {}, [one], surface="framework") if f.check == rc.CHECK_COLLISION]
    assert len(open_pairs) == 2
    entries = [
        one,
        {"pair": "a:Docs ~ c:docs", "resolved_by": "accepted", "reason": "bewusst"},
        {"pair": "b:docs ~ c:docs", "resolved_by": "accepted", "reason": "bewusst"},
    ]
    assert rc.check_routing_collisions(model, {}, entries, surface="framework") == []


def test_skill_roles_count_in_framework_scope():
    """Review Focus 5: skill roles and their triggers belong to the framework scope."""
    from lib.routing_manifest import framework_routing_model

    model = framework_routing_model(_ROOT)
    skill_triggers = [
        (role, trigger) for role in model.skill_targets
        for trigger in (model.roles[role].get("routing") or {}).get("triggers") or []]
    assert skill_triggers
    roles = {role for role, _trigger in skill_triggers}
    collisions = rc.find_collisions(model, {})
    assert any(owner in roles
               for collision in collisions for owner in (collision.left[0], collision.right[0]))


def test_duplicate_project_entry_rates_warning_in_lint_and_hint():
    """Lint and admin hints share one severity evaluation (review MAJOR)."""
    model = _model(a=["Docs"], b=["docs"])
    entry = {"pair": "a:Docs ~ b:docs", "resolved_by": "accepted", "reason": "bewusst"}
    findings = rc.check_routing_collisions(
        model, {}, [entry, dict(entry)], surface="admin")
    assert [(f.severity.value, f.check) for f in findings] == [
        ("WARNING", "routing.collision-baseline")]
    assert rc.collision_hints(model, {}, [entry, dict(entry)])[0]["severity"] == "WARNING"


def test_entry_for_a_pure_stock_pair_is_named_as_framework_stock():
    """Review NIT: a stock pair needs no project entry."""
    model = _model(a=["Docs"], b=["docs"])
    entries = [{"pair": "a:Docs ~ b:docs", "resolved_by": "accepted", "reason": "x"}]
    findings = rc.check_routing_collisions(
        model, {}, entries, surface="validate", stock=[("a", "Docs"), ("b", "docs")])
    assert len(findings) == 1
    assert "framework stock pair" in findings[0].message
    assert "no project entry" in findings[0].message


def test_new_framework_pair_suggests_remeasuring_the_baseline():
    """Review NIT: a new framework pair also points at the measured baseline."""
    findings = rc.check_routing_collisions(
        _model(a=["Docs"], b=["docs"]), {}, [], surface="framework")
    assert len(findings) == 1
    assert "python3 scripts/lib/consistency/routing_collisions.py --write" in findings[0].suggestion
    assert "review decision" in findings[0].suggestion
