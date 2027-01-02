import copy
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib import routing_complexity as rc  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402
from lib.routing_source import load_routing_manifest  # noqa: E402
from lib.tier_mapping import task_size_limits  # noqa: E402


def _section():
    return copy.deepcopy(load_routing_manifest(ROOT)["complexity"])


def _criterion(section, level, index=0):
    return section["levels"][level]["criteria"][index]


def test_shipped_scale_is_valid():
    assert rc.complexity_findings(_section()) == []
    scale = framework_routing_model(ROOT).complexity
    assert (scale["order"], scale["default"]) == (("C1", "C2", "C3", "C4"), "C2")
    assert (scale["floor"], scale["floor-for"]) == ("C4", ("sensitive", "contract"))
    assert [name for name in scale["order"] if rc.is_raised(scale, name)] == ["C3", "C4"]


def _set(level, key, value):
    return lambda s: _criterion(s, level).__setitem__(key, value)


def _drop(level, key):
    return lambda s: _criterion(s, level).pop(key)


@pytest.mark.parametrize("change,text", [
    (lambda s: s["levels"]["C1"].__setitem__("criteria", []), "1-8 criteria"),
    (lambda s: s["levels"]["C1"]["criteria"].extend(
        {"id": f"extra-{n}", "ask": "Ist es so?", "yes": "Ja."} for n in range(7)), "1-8 criteria"),
    (_set("C3", "ask", "x" * 160 + "?"), "ask"),
    (_set("C3", "ask", "Kein Fragezeichen"), "end with '?'"),
    (_set("C3", "yes", "x" * 101), "yes"),
    (_drop("C3", "yes"), "yes"),
    (_drop("C3", "no"), "no"),
    (_drop("C4", "no"), "no"),
    (lambda s: _criterion(s, "C3")["no"].__setitem__("level", "C3"), "another class"),
    (lambda s: _criterion(s, "C3")["no"].__setitem__("level", "C9"), "another class"),
    (lambda s: _criterion(s, "C3")["no"].pop("why"), "why"),
    (_set("C1", "id", "access"), "duplicate"),
    (_set("C1", "id", "path-floor"), "reserved"),
    (_set("C1", "id", "Text Only"), "id"),
    (_set("C1", "extra", 1), "extra"),
    (lambda s: s["levels"]["C1"].__setitem__("short", "x" * 81), "short"),
    (lambda s: s["levels"]["C3"].__setitem__("floor-for", ["sensitive", "contract"]), "floor-for"),
    (lambda s: s["levels"]["C4"].pop("floor-for"), "floor-for"),
    (lambda s: s["levels"]["C4"].__setitem__("floor-for", ["sensitive"]), "floor-for"),
    (lambda s: s.__setitem__("order", ["C1", "C2", "C3"]), "order"),
    (lambda s: s.__setitem__("default", "C9"), "default"),
    (lambda s: s["levels"]["C1"].__setitem__("base", "C9"), "base"),
])
def test_invalid_grid_is_named(change, text):
    section = _section()
    change(section)
    found = rc.complexity_findings(section)
    assert any(text in message for message in found), found
    assert all(message.startswith("routing.invalid-scale: framework: complexity") for message in found)


def test_counter_example_is_optional_up_to_the_default():
    section = _section()
    for level in ("C1", "C2"):
        for criterion in section["levels"][level]["criteria"]:
            criterion.pop("no", None)
    assert rc.complexity_findings(section) == []


def test_a_fifth_class_needs_no_code_change():
    section = _section()
    section["order"].insert(2, "Mid")
    section["levels"]["Mid"] = {"short": "dazwischen", "base": "C3", "criteria": [
        {"id": "between", "ask": "Liegt es dazwischen?", "yes": "Ein Fall dazwischen.",
         "no": {"task": "Ein anderer Fall.", "level": "C2", "why": "Gewöhnlich."}}]}
    assert rc.complexity_findings(section) == []
    scale = rc.build_scale(section)
    assert scale["order"] == ("C1", "C2", "Mid", "C3", "C4") and rc.is_raised(scale, "Mid")


def test_code_and_schema_do_not_know_class_names():
    for name in ("scripts/lib/routing_complexity.py", "scripts/lib/routing_selection.py",
                 "scripts/lib/routing_scenarios.py", "scripts/lib/standalone.py",
                 "config/project-config.schema.json"):
        assert not re.search(r"\bC[1-4]\b", (ROOT / name).read_text(encoding="utf-8")), name


def test_non_string_level_key_is_an_error_not_a_crash():
    section = _section()
    section["levels"] = {1: {"short": "x", "criteria": []}}
    section["order"] = [1]
    section["default"] = "1"
    found = rc.complexity_findings(section)
    assert found and all(message.startswith("routing.invalid-scale") for message in found)


def test_yaml_booleans_become_names_again():
    assert rc.plain_keys({True: "a", False: {"x": True}, "l": [{True: 1}]}) == {
        "yes": "a", "no": {"x": True}, "l": [{"yes": 1}]}


def test_duplicate_keys_in_the_manifest_are_an_error(tmp_path):
    target = tmp_path / "config" / "routing" / "manifest.yaml"
    target.parent.mkdir(parents=True)
    text = (ROOT / "config" / "routing" / "manifest.yaml").read_text(encoding="utf-8")
    target.write_text(text + "\ncomplexity: {}\n", encoding="utf-8")
    with pytest.raises(Exception, match="duplicate key 'complexity'"):
        load_routing_manifest(tmp_path)


@pytest.mark.parametrize("config,expected", [
    ({}, {"S": 2, "M": 8, "L": 20, "XL": None}),
    ({"orchestrator": {"delegation": {"task-sizes": {"S": 3, "M": True}}}},
     {"S": 3, "M": 8, "L": 20, "XL": None}),
    (None, {"S": 2, "M": 8, "L": 20, "XL": None}),
])
def test_size_limits_come_from_the_project(config, expected):
    assert task_size_limits(config) == expected


# --- Stage 6b Task 4: _rating.md (IC-17) -------------------------------------

def test_rating_file_is_complete_and_small():
    model = framework_routing_model(ROOT)
    text, scale = rc.render_rating(model), model.complexity
    positions = [text.index(f"## {name}:") for name in reversed(scale["order"])]
    assert positions == sorted(positions)
    for level in scale["levels"].values():
        for criterion in level["criteria"]:
            assert text.count(f"- `{criterion['id']}`:") == 1
            counter = criterion.get("no", {})
            for example in (criterion["ask"], criterion["yes"], counter.get("task"), counter.get("why")):
                assert example is None or text.count(example) == 1, example
    for phrase in ("Hinzufügen ist kein Ändern", "`path-floor`", "`none`", "`unknown`", "Lockfiles",
                   "höchstens einmal", "`ROOT_CAUSE`", "via=plan", "via=matrix", "via=stage",
                   "via=fallback", "via=rule:<id>", "≤ 2", "3–8", "9–20"):
        assert phrase in text, phrase
    assert len(text.encode("utf-8")) < 8500


def test_rule_texts_name_only_existing_criteria():
    """The prose rules are code; a renamed criterion must not leave them behind."""
    scale = framework_routing_model(ROOT).complexity
    known = {c["id"] for level in scale["levels"].values() for c in level["criteria"]}
    assert set(rc.RULE_CRITERIA) <= known
    assert all(f"`{name}`" in rc.render_rating(framework_routing_model(ROOT)) for name in rc.RULE_CRITERIA)
