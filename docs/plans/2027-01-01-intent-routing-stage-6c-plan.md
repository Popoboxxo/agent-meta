---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: M
---
# Intent-Routing Etappe 6c (Skala und Matrix je Projekt) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
**Goal:** Projekte ergänzen Komplexitätsklassen, ändern einzelne Zellen und den Standard in ihrer YAML-Datei. Ein Framework-Update bricht das nicht und verändert es nicht still.

**Architecture:** Ein reines Modul `routing_scale.py` mischt Projektangaben in die normalisierte Skala und Matrix des Frameworks. Es liefert Ergebnis, Fehler und Warnungen. Alle Nutzer aus 6b (Auswahl, Bewertungszeile, `_rating.md`, Templates) lesen danach nur das gemischte Modell und ändern sich nicht.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-17 „Anpassung durch ein Projekt“, IC-6, DECISION 11, Stufe 6c)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | `routing-extensions.complexity`, `routing-overrides.complexity.default`, `routing-overrides.selections.implement.cells` |
| Hängt ab von | 6b (gemergt) |
| PR #1885 | keine eigene Bedingung; 6a setzt ihn voraus |
| Issues | keins zugeordnet |
| AC | 28, 33, 37 (Fall 26), 70, 71, 72 |
| Budget (IC-10) | 0 Bytes; ohne Projekteintrag byteidentische Ausgabe |
| Risiko | mittel: viele Fehler- und Rückfallwege, kleine Wirkung ohne Projekteintrag |
| Aufwand | M, rund 9 Dateien, etwa 6 bis 9 Agentenläufe, 4 Tasks |
| Rückweg | Projekteinträge löschen; insgesamt Git-Revert |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Keine Bedienung in der UI. Sie folgt in 8b. Der vorhandene Schreibweg weist ungültige Angaben trotzdem ab.
- Klassennamen stehen weder im Code noch im JSON-Schema. Tests dürfen sie nennen.
- Größenklassen bleiben fest (DECISION 11).
- Kein Nutzer des Modells bekommt einen Sonderfall für Projektklassen. Braucht einer das, ist die Mischung falsch.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_scale.py`, `tests/test_routing_scale.py` | Projektangaben mischen | 1 |
| Modify `scripts/lib/routing_manifest.py`, `scripts/lib/routing_fragments.py` | Schlüssel erlauben, Ergebnis ins Modell | 2 |
| Modify `scripts/lib/config.py`, `config/project-config.schema.json` | Schlüssel `yes`/`no`, Schema | 2 |
| Modify `tests/test_routing_manifest.py`, `tests/test_admin_routing_api.py` | Sync, Speichern, unveränderte Ausgabe | 2 |
| Modify `docs/guides/framework-reference.md`, `CHANGELOG.md` | Anleitung | 3 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `_GRACE_CODES` `scripts/lib/routing_manifest.py:56`, `_Resolver.apply_overrides` `:372`, `resolve_routing_model` `:527`, `routing_write_errors` `:554`; `_finalize_config` `scripts/lib/config.py:1130`, `_is_judged_elsewhere` `:1865`; Übersichtszeile `scripts/lib/cli_commands.py:1059-1061`; `_guard_routing_overrides_write` `scripts/admin-server.py:8922`; `routing-overrides` `config/project-config.schema.json:3603-3670`. Die Etappen 2 bis 6b verschieben diese Stellen.

**Abweichung von der Dateiliste der Spec:** Sie nennt `routing_manifest.py` und `routing_selection.py`. Die Mischung kommt in ein eigenes Modul, weil `routing_manifest.py` schon 557 Zeilen hat und die Grenze für neue Module 600 ist.

## Interfaces

**Konsumiert (6b):** Skala aus `build_scale` (`default`, `framework-default`, `order`, `floor`, `floor-for`, `levels`), `criterion_findings`, `plain_keys`, `selections.implement.matrix`, `select_specialists`, `render_rating`, `render_matrix`.

**Produziert:**

```python
# scripts/lib/routing_scale.py
@dataclass(frozen=True)
class ScaleResult:
    scale: dict                     # gleiche Form wie build_scale
    matrix: dict                    # {size: {level: role}}, auch für Projektklassen vollständig
    errors: tuple[str, ...]         # routing.invalid-scale
    warnings: tuple[str, ...]       # routing.scale-drift, .cell-outdated, .floor-role-changed
    effective: tuple[str, ...]      # "complexity.x-C2b", "complexity.default", "implement.S/x-C2b"

def merge_scale(scale: Mapping, matrix: Mapping, *, extension: object = None, default: object = None,
                cells: object = None, known_roles: Collection[str] = ()) -> ScaleResult: ...
def known_rule_levels(rule: Mapping, order: Sequence[str]) -> tuple[dict | None, list[str]]: ...   # OE-25
```

Meldungen folgen `<code>: <quelle>: <pfad>: <text>` mit Pfaden, die `_guard_routing_overrides_write` auflösen kann. 8b ruft `merge_scale` für die Vorschau von „Einstufung“ auf.

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-23 | IC-17 verlangt: `base` liegt direkt unter oder über dem Platz. Die Rückfall-Tabelle lässt eine Framework-Klasse dazwischen zu und verlangt dann nur `routing.scale-drift`. Beide Lagen sehen gleich aus | A: `base` weiter oben ist Drift (Sync läuft, Speichern 400), `base` unterhalb von `after` ist ein Fehler. B: beides Fehler | **A**: nur die obere Lage kann durch ein Update entstehen; B bräche AC-72 | 6c | nein |
| OE-24 | IC-17: eine Projektklasse „erbt die ganze Spalte ihrer `base`“. Offen ist, ob eine vom Projekt geänderte Zelle dieser `base` mit vererbt wird | A: geerbt wird der Framework-Wert. B: der wirksame Wert | **A**: `replaces` bleibt ein Vergleich mit dem Framework, und die Reihenfolge der Einträge ist egal | 6c, 8b | nein |
| OE-25 | IC-12 macht eine unbekannte Klasse in `complexity` einer Regel zum Fehler. Fällt eine Framework-Klasse weg, bräche eine Projektregel damit den Sync, obwohl IC-17 das für angepasste Skalen ausschließt. Die Rückfall-Tabelle nennt Regeln nicht | A: wie Drift: der Name zählt nicht; bleibt keiner übrig, ruht die Regel. B: Fehler lassen | **A**: gleiche Ursache, gleiche Behandlung. Ein unbekannter Name mit `x-` bleibt ein Fehler | 6c | nein |

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"] --> W4["Welle 4: Task 4"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P6c | PR-S6c, Branch `feat/intent-routing-project-scale` | task-1 bis task-4 | alle `Verification:` grün beobachtet; Ausgabe ohne Projekteintrag unverändert; offene Befunde: keine |

Diese Etappe kann neben Etappe 7 laufen. Gemeinsame Dateien sind `CHANGELOG.md` und `docs/guides/framework-reference.md`; der zweite PR löst das beim Rebase.

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Skala mischen | senior-developer | P6c | — | — | — | `feat: merge project classes into the complexity scale` |
| 2 | Resolver, Schema, Speichern | developer | P6c | task-1 | — | — | `feat: accept project complexity scales` |
| 3 | Doku | documenter | P6c | task-2 | — | — | `docs: explain project complexity scales` |
| 4 | Push und PR | git | P6c | task-3 | — | — | — |

### Task 1: Skala mischen

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_scale.py` — `merge_scale`, `known_rule_levels`
- Create: `tests/test_routing_scale.py` — Skalenprüfung, Rückfall-Tabelle
**Interfaces:** IC-17, AC-37 (Fall 26), AC-70, AC-71, AC-72. **Produces:** `ScaleResult`, `merge_scale`, `known_rule_levels`. **Consumes:** `criterion_findings`, `plain_keys`, Modell aus 6b.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6c
**PR:** PR-S6c
**Review-Findings:** B1, M1, M2, m1 eingearbeitet (16616f6a), F1, F2 eingearbeitet (a007b966); n1 (nit) bewusst offen; Re-Review APPROVED
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_scale.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_scale.py
import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib.routing_complexity import is_raised, render_rating  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402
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
```

- [x] Step 2: Modul

```python
"""Merges the project's classes, cells and default into the framework scale (IC-17).

Two outcomes for a bad reference: an ``x-`` name that does not exist is a typo of the project
(error). Anything else may stem from a framework update, so the sync goes on with a fixed
fallback and ``routing.scale-drift``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Collection, Mapping, Sequence

from .routing_complexity import criterion_findings, plain_keys
from .routing_text import _bounded_text_problem, _shown

OWN_PREFIX = "x-"
MAX_OWN_CLASSES = 4
_OWN_NAME = re.compile(r"x-[A-Z][A-Za-z0-9]{0,7}")
_LEVELS = "routing-extensions.complexity.levels"
_DEFAULT = "routing-overrides.complexity.default"
_CELLS = "routing-overrides.selections.implement.cells"
_CELL_KEYS = ("size", "level", "role", "replaces")


@dataclass(frozen=True)
class ScaleResult:
    """Effective scale and matrix; with errors both are those of the framework."""

    scale: dict
    matrix: dict
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    effective: tuple[str, ...] = ()


class _Merger:
    def __init__(self, scale: Mapping, matrix: Mapping, known_roles: Collection[str]) -> None:
        self.scale, self.matrix, self.known_roles = scale, matrix, known_roles
        self.framework: tuple[str, ...] = tuple(scale["order"])
        self.levels = {name: dict(level) for name, level in scale["levels"].items()}
        self.owner = {c["id"]: name for name, level in self.levels.items() for c in level["criteria"]}
        self.declared: Mapping = {}
        self.own: dict[str, Mapping] = {}
        self.places: dict[str, str] = {}
        self.seen = set(self.owner)
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.effective: list[str] = []

    def bad(self, path: str, text: str) -> None:
        self.errors.append(f"routing.invalid-scale: project: {path}: {text}")

    def warn(self, code: str, path: str, text: str) -> None:
        self.warnings.append(f"routing.{code}: project: {path}: {text}")

    def missing(self, path: str, name: object, text: str) -> None:
        """A reference to something unknown: typo for ``x-`` names, else drift."""
        if isinstance(name, str) and not (name.startswith(OWN_PREFIX) and name not in self.own):
            self.warn("scale-drift", path, f"{_shown(name)} is not in the scale (any more), {text}")
        else:
            self.bad(path, f"unknown class {_shown(name)}")

    # -- classes -----------------------------------------------------------

    def read(self, extension: object) -> None:
        if extension is None:
            return
        section = plain_keys(extension)
        if not isinstance(section, Mapping) or not isinstance(section.get("levels"), Mapping):
            self.bad("routing-extensions.complexity", "expected a mapping with 'levels'")
            return
        extra = sorted(str(key) for key in section if key != "levels")
        if extra:
            self.bad("routing-extensions.complexity", f"unknown key {', '.join(extra)}")
        self.declared = section["levels"]
        self.own = {name: entry for name, entry in self.declared.items()
                    if isinstance(entry, Mapping) and {"after", "base"} & set(entry)}
        if len(self.own) > MAX_OWN_CLASSES:
            self.bad(_LEVELS, f"at most {MAX_OWN_CLASSES} extra classes, got {len(self.own)}")
        takes = [name for entry in self.own.values() for name in _names(entry.get("takes"))]
        for name in sorted({name for name in takes if takes.count(name) > 1}):
            self.bad(_LEVELS, f"criterion '{name}' is taken twice")

    def _own_problem(self, name: object, entry: Mapping) -> str | None:
        allowed = {"after", "base", "short", "takes", "criteria"}
        extra = sorted(str(key) for key in entry if key not in allowed)
        if extra:
            return f"{', '.join(extra)} is not allowed for a project class"
        if not isinstance(name, str) or not _OWN_NAME.fullmatch(name):
            return "the name of a project class is x-, an uppercase letter and up to seven letters or digits"
        gone = [key for key in ("after", "base", "short") if key not in entry]
        if gone:
            return f"missing {', '.join(gone)}"
        if not entry.get("takes") and not entry.get("criteria"):
            return "needs takes or criteria"
        return _bounded_text_problem(entry["short"], 2, 80)

    def add_classes(self) -> None:
        for name, entry in self.own.items():
            path = f"{_LEVELS}.{name}"
            problem = self._own_problem(name, entry)
            if problem:
                self.bad(path, problem)
                continue
            unknown = [entry[key] for key in ("after", "base") if entry[key] not in self.framework]
            for reference in unknown:
                self.missing(path, reference, "the project class rests and its criteria go back")
            if unknown or not self._base_fits(path, entry):
                continue
            if entry["after"] in self.places.values():
                self.bad(path, f"another class has the same place after {entry['after']}")
                continue
            criteria = self._taken(path, entry) + self._criteria(path, name, entry.get("criteria"))
            if not criteria:
                self.warn("scale-drift", path, "no criterion is left, the project class rests")
                continue
            self.places[name] = entry["after"]
            self.levels[name] = {"short": entry["short"], "base": entry["base"],
                                 "criteria": tuple(criteria)}
            self.effective.append(f"complexity.{name}")

    def _base_fits(self, path: str, entry: Mapping) -> bool:
        """``base`` is the class right below or above the place (OE-23)."""
        distance = self.framework.index(entry["base"]) - self.framework.index(entry["after"])
        if distance < 0:
            self.bad(path, "base must be the class directly below or above the place")
        elif distance > 1:
            self.warn("scale-drift", path, "another class lies between after and base, both are kept")
        return distance >= 0

    def _taken(self, path: str, entry: Mapping) -> list:
        taken = []
        for name in _names(entry.get("takes")):
            source = self.owner.get(name)
            if source is None or source == self.scale["floor"]:
                self.warn("scale-drift", path, f"takes '{name}' does not count: " + (
                    "unknown criterion" if source is None else "it belongs to the floor class"))
                continue
            level = self.levels[source]
            taken += [c for c in level["criteria"] if c["id"] == name]
            level["criteria"] = tuple(c for c in level["criteria"] if c["id"] != name)
        return taken

    def _criteria(self, path: str, level: str, criteria: object) -> list:
        if criteria is None:
            return []
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= 8:
            self.bad(path, "expected 1-8 criteria")
            return []
        known, accepted = {*self.framework, *self.own}, []
        for criterion in criteria:
            counter = criterion.get("no") if isinstance(criterion, Mapping) else None
            if isinstance(counter, Mapping) and "level" in counter and counter["level"] not in known:
                self.missing(path, counter["level"], "the counter example does not count")
                criterion = {key: value for key, value in criterion.items() if key != "no"}
            found = criterion_findings(criterion, level=level, levels=known, need_no=False, seen=self.seen)
            if not found and not criterion["id"].startswith(OWN_PREFIX):
                found = [f"id '{criterion['id']}' must start with {OWN_PREFIX}"]
            for text in found:
                self.bad(path, text)
            accepted += [] if found else [criterion]
        return accepted

    def refine_classes(self) -> None:
        for name, entry in self.declared.items():
            if name in self.own:
                continue
            path = f"{_LEVELS}.{name}"
            if not isinstance(entry, Mapping) or set(entry) != {"criteria"}:
                extra = sorted(str(key) for key in entry if key != "criteria") if isinstance(
                    entry, Mapping) else []
                self.bad(path, f"only criteria may be added to a class, got {', '.join(extra) or 'none'}")
            elif name not in self.framework:
                self.missing(path, name, "its criteria do not count")
            else:
                added = self._criteria(path, name, entry["criteria"])
                self.levels[name]["criteria"] += tuple(added)
                self.effective.append(f"complexity.{name}")

    # -- default and cells -------------------------------------------------

    def order(self) -> tuple[str, ...]:
        by_place = {after: name for name, after in self.places.items()}
        return tuple(name for level in self.framework for name in (level, by_place.get(level)) if name)

    def default(self, value: object) -> str:
        if value is None:
            return self.scale["default"]
        if isinstance(value, str) and value in self.levels:
            self.effective.append("complexity.default")
            return value
        self.missing(_DEFAULT, value, "the framework default applies")
        return self.scale["default"]

    def cells(self, cells: object, order: Sequence[str]) -> dict:
        matrix = {size: {level: row[self._column(level)] for level in order}
                  for size, row in self.matrix.items()}
        if cells is None:
            return matrix
        if not isinstance(cells, list):
            self.bad(_CELLS, "expected a list")
            return matrix
        seen: set[tuple] = set()
        for cell in cells:
            problem = self._cell_problem(cell, seen)
            if problem:
                self.bad(_CELLS, problem)
                continue
            size, level, role, replaces = (cell[key] for key in _CELL_KEYS)
            if level not in order:
                if level not in self.own:                  # a resting class already has its warning
                    self.missing(_CELLS, level, f"the cell {size} does not count")
                continue
            inherited = matrix[size][level]
            if replaces != inherited:
                self.warn("cell-outdated", _CELLS, f"{size}/{level}: replaces names {replaces}, the "
                          f"framework now uses {inherited}; {role} stays, confirm with replaces: {inherited}")
            if role != inherited and order.index(level) >= order.index(self.scale["floor"]):
                self.warn("floor-role-changed", _CELLS,
                          f"{size}/{level}: {role} instead of {inherited} for sensitive changes")
            matrix[size][level] = role
            self.effective.append(f"implement.{size}/{level}")
        return matrix

    def _column(self, level: str) -> str:
        """Framework column of a class; project classes inherit the one of their base (OE-24)."""
        return self.levels[level]["base"] if level in self.places else level

    def _cell_problem(self, cell: object, seen: set) -> str | None:
        if not isinstance(cell, Mapping) or set(cell) != set(_CELL_KEYS):
            return f"a cell needs exactly {', '.join(_CELL_KEYS)}"
        if not all(isinstance(value, str) for value in cell.values()):
            return "all values of a cell are text"
        if cell["size"] not in self.matrix:
            return f"unknown size {_shown(cell['size'])}"
        if cell["role"] not in self.known_roles or cell["role"] == "orchestrator":
            return f"{_shown(cell['role'])} is not a role that can implement"
        place = (cell["size"], cell["level"])
        if place in seen:
            return f"duplicate cell {'/'.join(place)}"
        seen.add(place)
        return None


def _names(value: object) -> list[str]:
    return [name for name in value if isinstance(name, str)] if isinstance(value, list) else []


def merge_scale(scale, matrix, *, extension=None, default=None, cells=None, known_roles=()) -> ScaleResult:
    """Effective scale and matrix of a project; never raises for project data."""
    merger = _Merger(scale, matrix, known_roles)
    merger.read(extension)
    merger.add_classes()
    merger.refine_classes()
    order = merger.order()
    effective_default = merger.default(default)
    effective_matrix = merger.cells(cells, order)
    if merger.errors:
        return ScaleResult(dict(scale), {size: dict(row) for size, row in matrix.items()},
                           tuple(merger.errors), tuple(merger.warnings))
    merged = {**scale, "default": effective_default, "order": order, "levels": merger.levels}
    return ScaleResult(merged, effective_matrix, (), tuple(merger.warnings),
                       tuple(sorted(merger.effective)))


def known_rule_levels(rule: Mapping, order: Sequence[str]) -> tuple[dict | None, list[str]]:
    """The rule without classes the framework dropped; ``None`` when no class is left (OE-25)."""
    levels = rule.get("complexity")
    if not isinstance(levels, list):
        return dict(rule), []
    lost = [name for name in levels if name not in order and not str(name).startswith(OWN_PREFIX)]
    kept = [name for name in levels if name not in lost]
    return ({**rule, "complexity": kept} if kept else None), lost
```

Ein ruhender eigener Name im `default` steht in `self.own` und ergibt deshalb Drift, kein Fehler. Werte, die kein Text sind, meldet `missing` als Fehler.

- [x] Step 3: Tests grün, Zeilen zählen (unter 600), commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_routing_scale.py tests/test_import_acyclicity.py → 54 passed, Exit 0
verified: wc -l scripts/lib/routing_scale.py → 273
```

### Task 2: Resolver, Schema, Speichern

**Agent:** developer
**Files:**
- Modify: `scripts/lib/routing_manifest.py` — `complexity` und `cells` in `routing-overrides`, Mischung, `_GRACE_CODES`, Quellen
- Modify: `scripts/lib/routing_fragments.py` — `complexity` nur in `routing-extensions`
- Modify: `scripts/lib/config.py` — Schlüssel vor der Schemaprüfung zurückgeben
- Modify: `config/project-config.schema.json` — Form der drei Blöcke
- Modify: `tests/test_routing_manifest.py`, `tests/test_routing_fragments.py`, `tests/test_admin_routing_api.py` — Verträge
**Interfaces:** IC-6, IC-11, IC-17, AC-28, AC-70 (byteidentisch), AC-72 (Speichern). **Produces:** wirksame `RoutingModel.complexity` und Matrix. **Consumes:** `merge_scale`, `known_rule_levels`.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6c
**PR:** PR-S6c
**Review-Findings:** Re-Review APPROVED, keine offenen Befunde
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_routing_fragments.py tests/test_admin_routing_api.py tests/test_routing_selection.py tests/test_context_budgets.py tests/test_ac01_render_identity.py` → vorher `routing.field-not-allowed` für `complexity`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_fragments.py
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
```

```python
# tests/test_routing_manifest.py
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
```

```python
# tests/test_admin_routing_api.py
@pytest.mark.parametrize("overrides", [
    {"complexity": {"default": "Gone"}},
    {"selections": {"implement": {"cells": [
        {"size": "S", "level": "Gone", "role": "developer", "replaces": "developer"}]}}},
])
def test_saving_a_drifted_scale_is_rejected(tmp_path: Path, overrides):
    """A sync tolerates a lost class with a warning, a new save does not (IC-17)."""
    handler = _make_handler(tmp_path)
    before = _project_file(tmp_path).read_bytes()
    with pytest.raises(ValueError, match="routing.scale-drift"):
        _put_routing(handler, overrides)
    assert _project_file(tmp_path).read_bytes() == before
```

Das Muster für Ablehnung ohne Schreiben steht in `test_put_routing_overrides_unknown_role_rejected_without_write` (`tests/test_admin_routing_api.py:215`); Ausnahme oder Statuscode von dort übernehmen.

- [x] Step 2: Resolver. Nach dem Mischen der Fragmente, vor der Prüfung der Regeln:

```python
    def merge_scale(self) -> None:
        """Project classes, default and cells (IC-17); the floor stays with the framework."""
        entry = self.selections.get(IMPLEMENT)
        if not self.complexity or not entry or "matrix" not in entry:
            return                                      # a broken framework scale is reported already
        overrides = _mapping(self.config.get("routing-overrides"))
        result = merge_scale(
            self.complexity, entry["matrix"],
            extension=_mapping(self.config.get("routing-extensions")).get("complexity"),
            default=_mapping(overrides.get("complexity")).get("default"),
            cells=_mapping(_mapping(overrides.get("selections")).get(IMPLEMENT)).get("cells"),
            known_roles=self.active_set.known_roles)
        self.violations.update(result.errors)
        self.warnings.update(result.warnings)
        self.complexity = result.scale
        self.selections[IMPLEMENT] = {**entry, "matrix": result.matrix}
        self.sources.update(dict.fromkeys(result.effective, "override"))
```

`self.selections` und `self.complexity` sind die Zwischenstände aus 6a und 6b; heißen sie dort anders, gelten jene Namen. Die Übersichtszeile in `cli_commands.py:1059` liest `sources` und zeigt Klassen und Zellen damit ohne Änderung. Vorher prüfen, dass kein Leser von `sources` nur `<rolle>.<feld>` erwartet (`git grep -n "\.sources" -- scripts docs/ui`).

- [x] Step 3: Erlaubte Schlüssel: `routing-overrides.complexity` mit genau `default`; `cells` nur unter einer Auswahl mit `matrix`, sonst `routing.field-not-allowed`. In `_ENVELOPE` ist `complexity` nur für die Quelle `routing-extensions` erlaubt; ein Umschlag, der nur `complexity` trägt, ist gültig.
- [x] Step 4: Projektregeln laufen vor `selection_findings` durch `known_rule_levels`; verlorene Namen ergeben `routing.scale-drift` mit dem Pfad der Regel. `levels` für `selection_findings` ist die wirksame Reihenfolge, für Framework-Regeln die des Frameworks.
- [x] Step 5: `_GRACE_CODES` bekommt `routing.scale-drift`. Damit weist `routing_write_errors` ein Speichern ab, das Drift **neu** einführt, und lässt ein Speichern an anderer Stelle zu, wenn die Drift schon bestand. `routing.cell-outdated` und `routing.floor-role-changed` blockieren nie. Der Guard `_guard_routing_overrides_write` läuft seit Etappe 3 auch bei `routing-extensions`.
- [x] Step 6: `_finalize_config` ruft vor `_validate_config` `plain_keys` auf `routing-extensions.complexity` auf. `_is_judged_elsewhere` nimmt `routing-extensions` auf, falls Etappe 3 das nicht getan hat; sonst beendet eine Verletzung den Sync mit `jsonschema` anders als ohne.
- [x] Step 7: Schema, nur Form und Typen:

```json
"complexity": {
  "type": "object",
  "additionalProperties": false,
  "required": ["levels"],
  "properties": {
    "levels": {
      "type": "object",
      "description": "Own classes start with x- and need after and base; any other name adds criteria to a framework class.",
      "additionalProperties": {
        "type": "object",
        "additionalProperties": false,
        "properties": {
          "after": {"type": "string"},
          "base": {"type": "string"},
          "short": {"type": "string", "minLength": 2, "maxLength": 80},
          "takes": {"type": "array", "items": {"type": "string"}},
          "criteria": {
            "type": "array", "minItems": 1, "maxItems": 8,
            "items": {
              "type": "object",
              "additionalProperties": false,
              "required": ["id", "ask", "yes"],
              "properties": {
                "id": {"type": "string", "pattern": "^x-[a-z][a-z0-9-]*$"},
                "ask": {"type": "string", "minLength": 2, "maxLength": 160},
                "yes": {"type": "string", "minLength": 2, "maxLength": 100},
                "no": {
                  "type": "object",
                  "additionalProperties": false,
                  "required": ["task", "level", "why"],
                  "properties": {
                    "task": {"type": "string", "minLength": 2, "maxLength": 100},
                    "level": {"type": "string"},
                    "why": {"type": "string", "minLength": 2, "maxLength": 100}
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
```

Unter `routing-overrides` kommen `complexity: {default: <text>}` und je Auswahl `cells` als Liste aus Objekten mit den vier Pflichtfeldern dazu; `size` ist `S`, `M`, `L` oder `XL`. Der vorhandene Abgleich Schema gegen Validator (`tests/test_routing_manifest.py:698`) erfasst den neuen Schlüssel.

- [x] Step 8: `python3 scripts/sync.py` in diesem Repo: `git status --short` zeigt keine geänderte erzeugte Datei. Golden- und Hash-Tests bleiben ohne neuen Stand grün.
- [x] Step 9: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_routing_manifest.py tests/test_routing_fragments.py tests/test_admin_routing_api.py tests/test_routing_selection.py tests/test_context_budgets.py tests/test_ac01_render_identity.py tests/test_routing_scale.py tests/test_import_acyclicity.py → 721 passed, Exit 0
verified: python3 scripts/sync.py → Exit 0, keine geänderte erzeugte Datei
verified: python3 scripts/sync.py --validate → Exit 0, 0 Fehler
```

### Task 3: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/guides/framework-reference.md` — Anpassung mit dem Beispiel aus IC-17, Rückfall-Tabelle, Grenzen
- Modify: `CHANGELOG.md` — neue Schlüssel, drei Warnungen, Regel für spätere Umbenennungen
- Modify: `docs/plans/2027-01-01-intent-routing-stage-6c-plan.md` — Checkboxen
**Interfaces:** IC-17. **Produces:** Anleitung. **Consumes:** Task 1 und 2.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6c
**PR:** PR-S6c
**Review-Findings:** —
**Verification:** Das YAML-Beispiel der Anleitung in ein Probe-Projekt unter `.tmp/` kopieren und `python3 scripts/sync.py --config <probe>/.meta-config/project.yaml --init` ausführen → Exit 0, Übersichtszeile nennt `complexity.x-C2b`; `python3 scripts/consistency-check.py` → 0 ERROR

- [x] Step 1: Anleitung: eigene Klasse, verfeinerte Klasse, Zelle mit `replaces`, Standard. Dazu ein Satz, was `routing.cell-outdated` verlangt, und der Hinweis, dass eine höhere Zahl an Klassen keine genauere Einstufung belegt.
- [x] Step 2: Regel für das Framework selbst festhalten: Wer ein Kriterium oder eine Klasse entfernt, umbenennt oder verschiebt, nennt im CHANGELOG den alten und neuen Namen.
- [x] Step 3: Befehle ausführen, Ergebnisse notieren, commit

```
verified: python3 scripts/sync.py --config .tmp/probe-6c/.meta-config/project.yaml --init → Exit 0, 96 action(s), 16 warning(s); routing-overrides (in effect: complexity.C3, complexity.default, complexity.x-C2b, implement.S/x-C2b)
verified: Live-Verifikation .tmp/probe-6c/.claude/pipeline-details: _rating.md → ## C3 < ## x-C2b < ## C2 (Zeilen 12/19/23); _selections.md Matrixzeile S → C1–C2 `junior-developer`, x-C2b `developer`, C3–C4 `senior-developer`
verified: python3 scripts/consistency-check.py → Exit 0, 0 ERROR, 43 WARN (report.completeness in docs/analysis/evidence)
verified: python3 scripts/sync.py --check → Exit 0, 0 action(s), 512 unchanged, 11 warning(s); git status --short unverändert (keine erzeugte Datei)
verified: python3 scripts/sync.py --dry-run → Exit 0, 0 action(s), 512 unchanged, 11 warning(s); git status --short unverändert (keine erzeugte Datei)
verified: python3 scripts/sync.py → Exit 0, 2 action(s), 518 unchanged, 11 warning(s); git status --short unverändert (keine erzeugte Datei)
```

  Hinweis: Das Probe-Projekt unter `.tmp/probe-6c` ergänzte `roles: [orchestrator, developer, junior-developer, senior-developer]`, sonst fehlen die Entwickler-Stufen und die Matrixzeile zeigt nur `developer`. Die Probe-Datei ist ignoriert und nicht gestaged.

### Task 4: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S6c. **Consumes:** alle Commits.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6c
**PR:** PR-S6c
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [x] Step 1: Branch aktualisieren, nach dem Rebase `sync.py` wiederholen, pushen, PR öffnen; kein Merge ohne Freigabe

```
verified: git push origin feat/intent-routing-manifest → 893899cc..4591940f (Exit 0)
verified: git ls-remote origin refs/heads/feat/intent-routing-manifest → 4591940f
verified: PR #1892 aktualisiert, kein Merge
verified: Endstand-Push von a007b966 und diesem Ledger-Commit erfolgt danach durch die git-Rolle, CI-Lauf wird dort geprüft
```

## Messung

Nur ein Nachweis: Der Orchestrator ist ohne Projekteintrag byteidentisch (Task 2, Step 8). Mit einer Projektklasse wächst die Matrixzeile im Projekt; das zählt nicht zum Budget des Frameworks.

## Review Focus

1. **Fehler gegen Drift:** Ein Tippfehler mit `x-` bricht ab, alles andere läuft mit Warnung weiter.
2. **Untergrenze:** Kein Weg nimmt der Klasse mit `floor-for` ein Kriterium oder verschiebt sie.
3. **Keine Teilwirkung:** Bei einem Fehler gilt die ganze Skala des Frameworks.
4. **Ruhende Klasse:** Ihre Zellen erzeugen keine zweite Meldung.
5. **Ohne Eintrag:** byteidentisch.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Probe-Projekt aus Task 3: `_rating.md` enthält `x-C2b` zwischen C3 und C2, §4 nennt `x-C2b` in Zeile S mit `developer`.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`. Alle Tasks laufen nacheinander.
- AC-Abdeckung: 28 und 33 (Task 2, 1), 37 Fall 26, 70 und 71 (Task 1), 72 (Task 1 Sync, Task 2 Speichern).
- Jede Zeile der Rückfall-Tabelle hat einen Testfall; der Kommentar nennt ihre Nummer.
- Nicht geprüft: Namen der Zwischenstände im Resolver nach 6a und 6b; ob Etappe 3 `_is_judged_elsewhere` schon erweitert; ob ein Leser von `sources` andere Schlüssel nicht verträgt. Der Code in diesem Plan ist nicht gelaufen.
