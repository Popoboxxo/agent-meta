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


def test_effective_signal_pipelines_matches_catalog_filter():
    from lib.active_set import compute_active_set
    from lib.pipelines import effective_signal_pipelines

    from scripts import gen_routing_llm_eval_catalog as gen

    config = gen.load_project_config(gen.DEFAULT_PROJECT_CONFIG)
    active = compute_active_set(config, _ROOT, _ROOT, warn_sink=[])
    assert effective_signal_pipelines(_ROOT, config, active) == (
        gen.filter_effective_pipelines(_ROOT, config))
