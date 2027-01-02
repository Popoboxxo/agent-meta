import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_scenarios as rs  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402
from lib.routing_text import trigger_hits  # noqa: E402

_TRIGGERS = {"feedback": ["Bug melden"], "developer": ["Bug", "Bugfix"],
             "pipeline:bugfix": ["Bug beheben"]}


def _case(**changes):
    return {"id": "m-x", "task": "Bitte den Bug melden.", "expected": {"target": "feedback"},
            **changes}


def _model(**roles):
    full = {name: {"routing": {"addressability": "keyword", "triggers": triggers}}
            for name, triggers in roles.items()}
    return SimpleNamespace(roles=full, targets=tuple(sorted(full)))


def test_hits_need_whole_words_in_order():
    assert trigger_hits("Bitte den Bug melden.", ["Bug melden", "bug", "Bugfix", "melden Bug"]) == [
        "Bug melden", "bug"]


@pytest.mark.parametrize("task,allowed,situation,others", [
    ("Bitte Bug beheben", {"pipeline:bugfix", "developer"}, "eindeutig", ()),
    ("Bitte den Bug melden", {"feedback"}, "mehrdeutig", ("developer",)),
    ("Ein Bug ist da", {"feedback"}, "irreführend", ("developer",)),
    ("Etwas klemmt", {"feedback"}, "kein Treffer", ()),
])
def test_trigger_situation(task, allowed, situation, others):
    assert rs.trigger_situation(task, allowed, _TRIGGERS) == (situation, others)


@pytest.mark.parametrize("cases,text", [
    ([_case(task="--agent=git push everything")], "must not start with '-'"),
    ([_case(task="  -x")], "must not start with '-'"),
    ([_case(task="")], "task"),
    ([_case(), _case()], "duplicate"),
    ([_case(expected={})], "expected.target"),
    ([_case(expected={"target": "feedback", "accept": "developer"})], "expected.accept"),
    ([_case(expected={"target": "feedback", "not": ["feedback"]})], "expected.not"),
])
def test_invalid_cases_are_named(cases, text):
    problems = rs.scenario_problems(cases)
    assert len(problems) == 1 and text in problems[0] and "m-x" in problems[0]


def test_project_ids_need_their_prefix():
    assert "x-" in rs.scenario_problems([_case()], project=True)[0]
    assert rs.scenario_problems([_case(id="x-1")], project=True) == []


def _selection(**changes):
    return {"id": "s-x", "category": "selection", "selection": "review",
            "files": ["src/ui/Form.tsx"],
            "expected": {"specialists": ["frontend-reviewer", "ui-reviewer"]}, **changes}


def test_selection_case_compares_exactly():
    model = framework_routing_model(_ROOT)
    known = set(model.roles)
    assert rs.check_scenarios([_selection()], model, {}, known=known).errors == ()
    wrong = _selection(expected={"specialists": ["ui-reviewer"]})
    assert "s-x" in rs.check_scenarios([wrong], model, {}, known=known).errors[0]


@pytest.mark.parametrize("change,text", [
    ({"files": []}, "files"), ({"selection": None}, "selection"),
    ({"expected": {"target": "ui-reviewer"}}, "specialists"), ({"size": "XS"}, "size"),
])
def test_invalid_selection_cases(change, text):
    assert text in rs.scenario_problems([_selection(**change)])[0]


def test_selection_specialist_order_matters():
    model = framework_routing_model(_ROOT)
    known = set(model.roles)
    reversed_case = _selection(expected={"specialists": ["ui-reviewer", "frontend-reviewer"]})
    errors = rs.check_scenarios([reversed_case], model, {}, known=known).errors
    assert len(errors) == 1 and "s-x" in errors[0]


def test_selection_cases_stay_out_of_the_trigger_situation():
    model = framework_routing_model(_ROOT)
    report = rs.check_scenarios([_selection()], model, {}, known=set(model.roles))
    assert report.errors == ()
    assert sum(report.counts.values()) == 0
    assert sum(report.heldout.values()) == 0
    assert sum(report.clarify.values()) == 0
    assert report.skipped == ()
    assert "s-x" not in report.cases


def test_selection_active_roles_replace_the_active_targets():
    model = framework_routing_model(_ROOT)
    known = set(model.roles)
    inactive = _selection(active_roles=["code-reviewer"], expected={"specialists": []})
    assert rs.check_scenarios([inactive], model, {}, known=known).errors == ()
    active = _selection(active_roles=["code-reviewer"])
    errors = rs.check_scenarios([active], model, {}, known=known).errors
    assert len(errors) == 1 and "s-x" in errors[0]


def test_unknown_selection_is_reported_with_the_case_id():
    model = framework_routing_model(_ROOT)
    errors = rs.check_scenarios(
        [_selection(selection="nope")], model, {}, known=set(model.roles)).errors
    assert len(errors) == 1 and "s-x" in errors[0] and "nope" in errors[0]


def _rating(**changes):
    expected = {"size": "S", "complexity": "C2", "criterion": ["behaviour"], "accept_complexity": []}
    return {"id": "g-x-de", "category": "rating", "lang": "de", "group": "x",
            "task": "Leere Listen beim Versand überspringen.", "files": ["src/mail/send.py"],
            "expected": expected, **changes}


def _errors(case):
    model = framework_routing_model(_ROOT)
    return rs.check_scenarios([case], model, {}, known=set(model.roles)).errors


def _expect(**changes):
    return {"expected": {**_rating()["expected"], **changes}}


def test_valid_rating_cases():
    assert _errors(_rating()) == ()
    assert _errors(_rating(expected={"action": "look"})) == ()
    assert _errors(_rating(files=["src/auth/a.py"],
                           **_expect(complexity="C4", criterion=["path-floor"]))) == ()


@pytest.mark.parametrize("change,text", [
    (_expect(criterion=["access"]), "access"),
    (_expect(criterion=[]), "criterion"),
    (_expect(criterion="behaviour"), "criterion"),
    (_expect(criterion=[1]), "criterion"),
    (_expect(criterion=[""]), "criterion"),
    (_expect(complexity="C9"), "C9"),
    (_expect(complexity=1), "complexity"),
    (_expect(accept_complexity=1), "accept_complexity"),
    (_expect(accept_complexity=["C3", 1]), "accept_complexity"),
    (_expect(size="XS"), "size"),
    (_expect(size=["S"]), "size"),
    (_expect(accept_complexity=["C9"]), "C9"),
    ({"files": ["src/auth/a.py"]}, "floor"),
    ({"task": "Jetzt: Nicht mehr benutzte Importe entfernen."}, "example of the grid"),
    ({"expected": {"target": "developer"}}, "expected"),
    ({"expected": None}, "expected"),
    ({"expected": {"action": "guess"}}, "action"),
    ({"group": None}, "group"),
    ({"group": 1}, "group"),
])
def test_invalid_rating_cases(change, text):
    found = [*rs.scenario_problems([_rating(**change)]), *_errors(_rating(**change))]
    assert any(text in message for message in found), found


def test_rating_problem_rejects_malformed_types_instead_of_crashing():
    model = framework_routing_model(_ROOT)
    assert "expected" in rs._rating_problem({"task": "x", "expected": None}, model)
    assert "criterion" in rs._rating_problem(
        {"task": "x", "expected": {"complexity": "C2", "criterion": "behaviour"}}, model)


def test_rating_coverage_gaps_skips_malformed_cases():
    model = framework_routing_model(_ROOT)
    cases = [
        _rating(expected=None),
        _rating(expected={"criterion": "behaviour"}),
        _rating(expected={"criterion": [1]}),
        "not a mapping",
    ]
    gaps = rs.rating_coverage_gaps(cases, model)
    assert gaps and all(isinstance(name, str) for name in gaps)


def test_selection_case_with_a_class():
    case = {"id": "s-x", "category": "selection", "selection": "implement", "size": "S",
            "complexity": "C3", "files": ["src/a.py"], "expected": {"specialists": ["senior-developer"]}}
    assert _errors(case) == ()
    assert _errors({**case, "expected": {"specialists": ["junior-developer"]}})


@pytest.mark.parametrize("rule_case", [_selection(), _rating()])
def test_selection_cases_never_reach_the_model_run(monkeypatch, rule_case):
    import run_role_routing_eval as runner

    normal = {"id": "m-y", "role": "developer", "category": "paraphrase",
              "lang": "de", "task": "Baue die Exportfunktion ein.",
              "expected": {"target": "developer", "tier_escalation": False}}
    seen = []

    def fake_provider(provider, model_id, prompt, contract, timeout, eval_dir=None,
                      env=None, root=None):
        seen.append(prompt)
        return '{"target": "developer"}'

    monkeypatch.setattr(runner, "call_provider", fake_provider)
    monkeypatch.setattr(runner, "_tmp_sink_env", lambda base=None, *, root=None: {})
    result = runner.run_class(
        model_class={"name": "selftest", "provider": "p", "model_id": "m"},
        cases=[rule_case, normal], repeat=1,
        contract=_ROOT / "contract.md", timeout=1, active_targets={"developer"})
    assert seen == ["Baue die Exportfunktion ein."]
    assert list(result["runs"][0]["case_outcomes"]) == ["m-y"]


@pytest.mark.parametrize("rule_case", [_selection(), _rating()])
def test_selection_cases_never_enter_the_cost_estimate(rule_case):
    import run_role_routing_eval as runner

    normal = {"id": "m-y", "role": "developer", "category": "paraphrase",
              "lang": "de", "task": "Baue die Exportfunktion ein.",
              "expected": {"target": "developer", "tier_escalation": False}}
    options = dict(model_classes=[{"model_id": "synthetic-model"}], repeat=2,
                   report={"tokens_est": 1000}, price_file=_ROOT / "missing-price.yaml",
                   price_date=None, price_source=None, today="2027-01-01")
    mixed = runner.estimate_for(cases=[rule_case, normal], **options)
    plain = runner.estimate_for(cases=[normal], **options)
    assert mixed == plain
    assert mixed["cases"] == 1 and mixed["calls"] == 2


@pytest.mark.parametrize("text", ["schema: 2\ncases: []\n", "cases: {}\n", "- 1\n", "a: ["])
def test_unreadable_files_raise(tmp_path, text):
    path = tmp_path / "s.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="s.yaml"):
        rs.load_scenarios(path)


def test_unknown_target_is_an_error_and_inactive_is_skipped():
    model = _model(feedback=["Bug melden"])
    cases = [_case(id="a", expected={"target": "nobody"}),
             _case(id="b", expected={"target": "developer"})]
    report = rs.check_scenarios(cases, model, {}, known={"feedback", "developer"})
    assert len(report.errors) == 1 and "nobody" in report.errors[0]
    assert report.skipped == ("b",)


def test_rising_misleading_count_fails_and_heldout_is_separate():
    model = _model(feedback=["Bug melden"], developer=["Bug"])
    misleading = {"task": "Ein Bug ist da"}
    cases = [_case(id="a", **misleading), _case(id="b", heldout=True, **misleading)]
    known = {"feedback", "developer"}
    report = rs.check_scenarios(cases, model, {}, known=known, baseline={"irreführend": 0})
    assert "irreführend" in report.errors[0]
    assert (report.counts["irreführend"], report.heldout["irreführend"]) == (1, 1)
    assert rs.check_scenarios(cases, model, {}, known=known,
                              baseline={"irreführend": 1}).errors == ()


def test_clarify_cases_do_not_count_as_misleading():
    model = _model(developer=["Bug"])
    report = rs.check_scenarios([_case(task="Ein Bug?", expected={"target": "ASK"})], model, {},
                                known={"developer"})
    assert (report.errors, report.counts["irreführend"], report.clarify["irreführend"]) == ((), 0, 1)


def test_shipped_catalog_passes_without_net_or_provider(monkeypatch, capsys):
    """AC-46: runs inside pytest."""
    import socket

    import run_role_routing_eval as runner

    def forbidden(*_args, **_kwargs):
        raise AssertionError("--check must not start anything")

    monkeypatch.setattr(runner, "call_provider", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    assert runner.main(["--check"]) == 0
    assert "irreführend" in capsys.readouterr().out


def test_project_scenarios_are_checked(tmp_path, capsys):
    import run_role_routing_eval as runner

    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "project.yaml").write_text("ai-providers: [Claude]\nroles: [tester]\n", encoding="utf-8")
    scenarios = meta / "routing-scenarios.yaml"
    scenarios.write_text(
        'cases:\n  - {id: x-1, task: "Schreibe Tests.", expected: {target: tester}}\n'
        '  - {id: x-2, task: "Baue es.", expected: {target: developer}}\n', encoding="utf-8")
    assert runner.main(["--check", "--project", str(tmp_path)]) == 0
    assert "x-2" in capsys.readouterr().out                      # inactive: skipped, counted
    scenarios.write_text(
        'cases:\n  - {id: x-1, task: "Schreibe Tests.", expected: {target: nobody}}\n',
        encoding="utf-8")
    assert runner.main(["--check", "--project", str(tmp_path)]) == 1


def test_accept_and_not_decide_the_outcome():
    import run_role_routing_eval as runner

    case = {"id": "a", "task": "x", "expected": {
        "target": "pipeline:bugfix", "accept": ["developer"], "not": ["feedback"]}}
    for target, correct, forbidden in (("pipeline:bugfix", True, False),
                                       ("developer", True, False), ("feedback", False, True)):
        outcome = runner.compute_case_outcomes([case], {"a": {"target": target}})["a"]
        assert (outcome["correct"], outcome["forbidden"]) == (correct, forbidden)


def test_inactive_dispatch_uses_the_active_targets():
    import run_role_routing_eval as runner

    case = {"id": "a", "task": "x", "expected": {"target": "tester"}}
    wrong = {"a": {"target": "developer"}}
    assert runner.compute_metrics([case], wrong, active_targets={"tester", "developer"})[
        "inactive_role_dispatch"] == 0.0
    assert runner.compute_metrics([case], wrong, active_targets={"tester"})[
        "inactive_role_dispatch"] == 100.0


def test_framework_baseline_matches_measured_misleading_count(capsys):
    import run_role_routing_eval as runner

    path = _ROOT / "tests" / "routing-llm-eval" / "roles" / "trigger-baseline.yaml"
    baseline = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert baseline["schema"] == 1
    assert baseline["measured"]
    assert runner.main(["--check"]) == 0
    measured = next(
        int(line.split(":", 1)[1].strip())
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("irreführend:"))
    assert baseline["counts"]["irreführend"] == measured
