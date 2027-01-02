import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib.routing_complexity import is_raised, render_rating  # noqa: E402
from lib.routing_manifest import (  # noqa: E402
    framework_active_set, framework_routing_model, resolve_routing_model,
)
from lib.routing_scale import known_rule_levels, merge_scale  # noqa: E402
from lib.routing_selection import check_rating, select_specialists  # noqa: E402

# The project example of IC-17, word for word; unquoted yes: must survive PyYAML.
EXAMPLE = yaml.safe_load("""
levels:
  x-C2b:
    after: C2
    base: C3
    short: "fremder Dienst über fertige Bibliothek"
    takes: [new-dependency]
    criteria:
      - id: x-external-service
        ask: "Ruft der geänderte Code einen fremden Dienst auf?"
        yes: "Zahlungsanbieter über dessen Bibliothek anbinden."
  C3:
    criteria:
      - id: x-billing-run
        ask: "Ändert sich die Reihenfolge im Rechnungslauf?"
        yes: "Gutschriften vor den Rechnungen buchen."
""")
CELL = {"size": "S", "level": "x-C2b", "role": "developer", "replaces": "senior-developer"}


def _framework():
    model = framework_routing_model(ROOT)
    return copy.deepcopy(dict(model.complexity)), copy.deepcopy(model.selections["implement"]["matrix"])


def _merge(extension=EXAMPLE, framework=None, **overrides):
    scale, matrix = framework or _framework()
    return merge_scale(scale, matrix, extension=copy.deepcopy(extension),
                       known_roles=set(framework_routing_model(ROOT).roles), **overrides)


def _ids(result, level):
    return [criterion["id"] for criterion in result.scale["levels"][level]["criteria"]]


def _codes(messages):
    return sorted({message.split(": ", 1)[0] for message in messages})


def _model(result):
    model = framework_routing_model(ROOT)
    entry = {**model.selections["implement"], "matrix": result.matrix}
    return replace(model, complexity=result.scale,
                   selections={**model.selections, "implement": entry})


def _resolve(config):
    return resolve_routing_model(ROOT, ROOT / ".tmp" / "no-project", config,
                                 framework_active_set(ROOT))


def test_example_of_the_spec():                                                     # AC-70, row 26
    result = _merge(cells=[CELL])
    assert (result.errors, result.warnings) == ((), ())
    assert result.scale["order"] == ("C1", "C2", "x-C2b", "C3", "C4")
    assert [result.matrix[size]["x-C2b"] for size in ("S", "M", "L", "XL")] == [
        "developer", "senior-developer", "senior-developer", "principal-developer"]
    assert _merge().matrix["S"]["x-C2b"] == "senior-developer"
    assert _ids(result, "x-C2b") == ["new-dependency", "x-external-service"]
    assert "new-dependency" not in _ids(result, "C3") and _ids(result, "C3")[-1] == "x-billing-run"
    assert result.effective == ("complexity.C3", "complexity.x-C2b", "implement.S/x-C2b")


def test_every_consumer_understands_the_project_class():
    model = _model(_merge(cells=[CELL]))

    def role(files, size="S"):
        return select_specialists(model, "implement", files=files, size=size, complexity="x-C2b")
    assert role(["src/pay.py"]).roles == ("developer",)
    assert role([f"src/m{n}.py" for n in range(12)], "L").undecided == ()           # rule for C2 stays out
    assert role(["src/auth/a.py"]).complexity == "C4"
    text = render_rating(model)
    assert text.index("## C3") < text.index("## x-C2b") < text.index("## C2")
    assert text.count("- `new-dependency`:") == 1 and "requests durch httpx ersetzen." in text
    assert check_rating(model, 'rating: size=S/1 complexity=x-C2b criterion=x-external-service '
                               'evidence="x" via=matrix role=developer') == []


def test_without_entries_nothing_changes():
    scale, matrix = _framework()
    result = _merge(extension=None)
    assert (result.scale, result.matrix) == (scale, matrix)
    assert (result.errors, result.warnings, result.effective) == ((), (), ())


def test_outdated_cell_keeps_the_project_role():                                     # AC-71
    scale, matrix = _framework()
    matrix["S"]["C3"] = "developer"
    result = _merge(framework=(scale, matrix), cells=[{**CELL, "role": "junior-developer"}])
    assert _codes(result.warnings) == ["routing.cell-outdated"]
    assert "senior-developer" in result.warnings[0] and "developer" in result.warnings[0]
    assert result.matrix["S"]["x-C2b"] == "junior-developer"
    matrix["M"]["C3"] = "developer"
    assert _merge(framework=(scale, matrix)).matrix["M"]["x-C2b"] == "developer"     # inherited cell follows


def _with(level, **changes):
    extension = copy.deepcopy(EXAMPLE)
    entry = extension["levels"].setdefault(level, {})
    entry.update(changes)
    for key in [key for key, value in changes.items() if value is None]:
        entry.pop(key)
    return extension


OWN = {"id": "x-one", "ask": "Ist das so?", "yes": "Ein Beispiel."}


def _class(after, base, number=1):
    return {"after": after, "base": base, "short": "eigene Klasse",
            "criteria": [{**OWN, "id": f"x-own-{number}"}]}


@pytest.mark.parametrize("call,text", [
    (dict(extension=[]), "mapping"),
    (dict(extension={"levels": {}, "order": []}), "order"),
    (dict(extension=_with("C2b", **_class("C3", "C4"))), "x-"),
    (dict(extension=_with("x-lower", **_class("C3", "C4"))), "name"),
    (dict(extension=_with("x-C2b", **{"floor-for": ["sensitive"]})), "floor-for"),
    (dict(extension=_with("C4", **{"floor-for": []})), "floor-for"),
    (dict(extension=_with("C3", short="neu")), "short"),
    (dict(extension=_with("x-C2b", base=None)), "base"),
    (dict(extension=_with("x-C2b", after=None)), "after"),
    (dict(extension=_with("x-C2b", after="x-Gone")), "x-Gone"),
    (dict(extension=_with("x-Gone", criteria=[OWN])), "x-Gone"),
    (dict(extension=_with("x-C2b", after="C3", base="C1")), "base"),
    (dict(extension=_with("x-Two", **_class("C2", "C3"))), "same place"),
    (dict(extension={"levels": {"x-A": {**_class("C1", "C2"), "takes": ["runtime"]},
                                "x-B": {**_class("C2", "C3", 2), "takes": ["runtime"]}}}), "runtime"),
    (dict(extension=_with("x-C2b", criteria=[{**OWN, "id": "own"}])), "x-"),
    (dict(extension=_with("x-C2b", criteria=[OWN, OWN])), "duplicate"),
    (dict(extension=_with("x-C2b", criteria=[{"id": "x-one", "ask": "Ohne Frage", "yes": "A"}])), "?"),
    (dict(extension=_with("x-C2b", criteria=[
        {**OWN, "no": {"task": "Etwas.", "level": "x-Gone", "why": "Darum."}}])), "x-Gone"),
    (dict(extension=_with("x-C2b", takes=None, criteria=None)), "criteria"),
    (dict(default="x-Gone"), "x-Gone"),
    (dict(default=["C2"]), "default"),
    (dict(cells=[{key: value for key, value in CELL.items() if key != "replaces"}]), "replaces"),
    (dict(cells=[CELL, CELL]), "duplicate"),
    (dict(cells=[{**CELL, "size": "XS"}]), "size"),
    (dict(cells=[{**CELL, "level": "x-Gone"}]), "x-Gone"),
    (dict(cells=[{**CELL, "role": "nobody"}]), "nobody"),
    (dict(cells=[{**CELL, "role": "orchestrator"}]), "orchestrator"),
    (dict(cells={}), "list"),
])
def test_scale_errors_stop_the_sync(call, text):                                     # AC-72, first part
    result = _merge(**call)
    assert _codes(result.errors) == ["routing.invalid-scale"]
    assert any(text in message for message in result.errors), result.errors
    scale, matrix = _framework()
    assert (result.scale, result.matrix) == (scale, matrix)


def test_at_most_four_extra_classes():
    scale, matrix = _framework()
    for number in (5, 6):                                          # room for a fifth place
        scale["order"] += (f"C{number}",)
        scale["levels"][f"C{number}"] = {"short": "s", "criteria": (), "base": "C4"}
        for row in matrix.values():
            row[f"C{number}"] = row["C4"]
    places = [_class(f"C{n}", f"C{n}", n) for n in range(1, 6)]
    extension = {"levels": {f"x-N{n}": entry for n, entry in enumerate(places)}}
    assert any("at most 4" in e for e in _merge(extension, (scale, matrix)).errors)
    extension["levels"].pop("x-N4")
    assert _merge(extension, (scale, matrix)).errors == ()


def _without_criterion(name):
    def change(scale, _matrix):
        for level in scale["levels"].values():
            level["criteria"] = tuple(c for c in level["criteria"] if c["id"] != name)
    return change


def _to_floor(name):
    def change(scale, _matrix):
        moved = next(c for level in scale["levels"].values() for c in level["criteria"] if c["id"] == name)
        _without_criterion(name)(scale, None)
        scale["levels"][scale["floor"]]["criteria"] += (moved,)
    return change


def _insert_between(scale, matrix):
    scale["order"] = ("C1", "C2", "Mid", "C3", "C4")
    scale["levels"]["Mid"] = {"short": "dazwischen", "base": "C3", "criteria": ({**OWN, "id": "mid"},)}
    for row in matrix.values():
        row["Mid"] = "developer"


def _rename(old, new):
    def change(scale, matrix):
        scale["order"] = tuple(new if name == old else name for name in scale["order"])
        scale["levels"][new] = scale["levels"].pop(old)
        for row in matrix.values():
            row[new] = row.pop(old)
    return change


def _drifted(change, **call):
    scale, matrix = _framework()
    change(scale, matrix)
    result = _merge(framework=(scale, matrix), **call)
    assert result.errors == () and "routing.scale-drift" in _codes(result.warnings), result
    return result


ONLY_TAKES = _with("x-C2b", criteria=None)


@pytest.mark.parametrize("change", [_without_criterion("new-dependency"), _to_floor("new-dependency")])
def test_lost_criterion_is_skipped_and_the_class_stays(change):                      # fallback row 1
    assert _ids(_drifted(change), "x-C2b") == ["x-external-service"]


def test_class_without_criteria_rests_with_its_cells_and_default():                  # rows 2, 3
    result = _drifted(_without_criterion("new-dependency"), extension=ONLY_TAKES,
                      cells=[CELL], default="x-C2b")
    assert result.scale["order"] == ("C1", "C2", "C3", "C4") and result.scale["default"] == "C2"
    assert all("x-C2b" not in row for row in result.matrix.values())


def test_new_framework_class_in_between_keeps_place_and_base():                      # row 4
    result = _drifted(_insert_between, cells=[CELL])
    assert result.scale["order"] == ("C1", "C2", "x-C2b", "Mid", "C3", "C4")
    assert result.scale["levels"]["x-C2b"]["base"] == "C3" and result.matrix["S"]["x-C2b"] == "developer"


@pytest.mark.parametrize("old", ["C2", "C3"])
def test_lost_place_or_base_rests_and_returns_the_criteria(old):                     # row 5
    extension = {"levels": {"x-C2b": EXAMPLE["levels"]["x-C2b"]}}
    change = _rename(old, "New")

    def renamed(scale, matrix):
        change(scale, matrix)
        scale["default"] = scale["framework-default"] = "New" if old == "C2" else "C2"
    result = _drifted(renamed, extension=extension, cells=[CELL])
    assert "x-C2b" not in result.scale["order"]
    assert "new-dependency" in _ids(result, "New" if old == "C3" else "C3")


@pytest.mark.parametrize("call", [
    dict(cells=[{"size": "S", "level": "C1", "role": "developer", "replaces": "junior-developer"}]),
    dict(default="C1"),
    dict(extension={"levels": {"C1": {"criteria": [OWN]}}}),
    dict(extension=_with("x-C2b", criteria=[
        {**OWN, "no": {"task": "Etwas.", "level": "C1", "why": "Darum."}}])),
])
def test_reference_to_a_lost_class_does_not_count(call):                             # row 6
    result = _drifted(_rename("C1", "Low"), **call)
    assert result.scale["default"] == "C2" and result.matrix["S"]["Low"] == "junior-developer"
    assert all(c.get("no", {}).get("level") != "C1" or c["id"][:2] != "x-"
               for level in result.scale["levels"].values() for c in level["criteria"])


def test_floor_class_is_protected():
    result = _merge(extension=_with("x-C2b", takes=["new-dependency", "access"]))
    assert _codes(result.warnings) == ["routing.scale-drift"]
    assert "access" in _ids(result, "C4") and "access" not in _ids(result, "x-C2b")


def test_floor_holds_between_classes_above_and_below():
    extension = {"levels": {"x-Below": _class("C3", "C4", 1), "x-Above": _class("C4", "C4", 2)}}
    model = _model(_merge(extension))
    for given, expected in (("x-Below", "C4"), ("C1", "C4"), ("x-Above", "x-Above")):
        assert select_specialists(model, "implement", files=["src/auth/a.py"], size="S",
                                  complexity=given).complexity == expected
    assert is_raised(model.complexity, "x-Below")


@pytest.mark.parametrize("level,warned", [("C4", True), ("C3", False)])
def test_changed_role_at_the_floor_warns(level, warned):
    cell = {"size": "S", "level": level, "role": "developer", "replaces": "senior-developer"}
    assert _codes(_merge(cells=[cell]).warnings) == (["routing.floor-role-changed"] if warned else [])


def test_project_default_does_not_move_the_raised_border():
    scale = _merge(default="C3").scale
    assert scale["default"] == "C3" and is_raised(scale, "C3") and not is_raised(scale, "C2")


@pytest.mark.parametrize("levels,kept,lost", [
    (["C2", "C3"], ["C2", "C3"], []), (["C2", "Old"], ["C2"], ["Old"]), (["Old"], None, ["Old"]),
])
def test_rule_levels_follow_the_scale(levels, kept, lost):                           # OE-25
    rule, missing = known_rule_levels({"id": "x-a", "complexity": levels}, ("C1", "C2", "C3", "C4"))
    assert (rule and rule["complexity"], missing) == (kept, lost)


@pytest.mark.parametrize("level", [["C1"], {"name": "C1"}, 3])
def test_non_text_counter_level_is_an_error_not_a_crash(level):                     # B1
    extension = _with("x-C2b", criteria=[
        {**OWN, "id": "x-own", "no": {"task": "Etwas.", "level": level, "why": "Darum."}}])
    result = _merge(extension)
    assert _codes(result.errors) == ["routing.invalid-scale"]
    scale, matrix = _framework()
    assert (result.scale, result.matrix) == (scale, matrix)
    model = _resolve({"routing-extensions": {"schema": 1, "complexity": extension}})
    assert _codes(model.violations) == ["routing.invalid-scale"]


@pytest.mark.parametrize("takes", ["new-dependency", 123, ["new-dependency", 7]])
def test_takes_must_be_a_list_of_text(takes):                                       # M1
    result = _merge(_with("x-C2b", takes=takes))
    assert _codes(result.errors) == ["routing.invalid-scale"]
    assert any("takes" in message for message in result.errors)
    scale, matrix = _framework()
    assert (result.scale, result.matrix) == (scale, matrix)


@pytest.mark.parametrize("criteria", [None, {"id": "x-one"}, "x-one"])
def test_refinement_needs_a_criteria_list(criteria):                                # M1
    extension = copy.deepcopy(EXAMPLE)
    extension["levels"]["C3"]["criteria"] = criteria
    result = _merge(extension=extension)
    assert _codes(result.errors) == ["routing.invalid-scale"]
    assert any("criteria" in message for message in result.errors)
    scale, matrix = _framework()
    assert (result.scale, result.matrix) == (scale, matrix)
    assert "complexity.C3" not in result.effective


def test_cells_none_still_means_unset_in_merge_scale():                             # M1
    result = _merge(cells=None)
    assert (result.errors, result.warnings) == ((), ())


@pytest.mark.parametrize("entry", [
    _class("x-A", "C3", 2),
    _class("C2", "x-A", 2),
])
def test_active_project_class_cannot_be_after_or_base(entry):                       # M2
    extension = {"levels": {"x-A": _class("C1", "C2", 1), "x-B": entry}}
    result = _merge(extension)
    assert _codes(result.errors) == ["routing.invalid-scale"]
    assert any("x-A" in message for message in result.errors), result.errors


def test_mutual_project_class_reference_is_an_error_not_drift():                    # F2
    extension = {"levels": {
        "x-A": _class("x-B", "C2", 1),
        "x-B": _class("x-A", "C2", 2),
    }}
    result = _merge(extension)
    assert _codes(result.errors) == ["routing.invalid-scale"]
    assert len(result.errors) == 2
    assert all("cycle" in message for message in result.errors), result.errors
    assert any("x-A" in message and "x-B" in message for message in result.errors)
    assert result.warnings == ()
    scale, matrix = _framework()
    assert (result.scale, result.matrix) == (scale, matrix)


@pytest.mark.parametrize("entry", [
    _class("x-A", "C3", 2),
    _class("C2", "x-A", 2),
])
def test_resting_project_class_reference_is_drift(entry):                           # M2
    resting = {"after": "C1", "base": "C2", "short": "ruht", "takes": ["gone-criterion"]}
    result = _merge({"levels": {"x-A": resting, "x-B": entry}})
    assert result.errors == ()
    assert "routing.scale-drift" in _codes(result.warnings)
    assert result.scale["order"] == ("C1", "C2", "C3", "C4")


def test_counter_example_to_resting_project_class_does_not_count():                 # m1
    extension = {"levels": {
        "x-Rest": {"after": "C1", "base": "C2", "short": "ruht",
                   "takes": ["gone-criterion"]},
        "C3": {"criteria": [
            {"id": "x-counter", "ask": "Ist das so?", "yes": "Ein Beispiel.",
             "no": {"task": "Etwas anderes.", "level": "x-Rest", "why": "Darum."}}]}}}
    result = _merge(extension)
    assert result.errors == ()
    drift = [w for w in result.warnings
             if "counter example does not count" in w and "x-Rest" in w]
    assert drift, result.warnings
    criterion = next(c for c in result.scale["levels"]["C3"]["criteria"]
                     if c["id"] == "x-counter")
    assert "no" not in criterion
    assert "complexity.C3" in result.effective
