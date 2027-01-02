import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_scenarios as rs  # noqa: E402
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
