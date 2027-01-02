---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappe 6b (Umsetzung nach Größe und Komplexität) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
**Goal:** Die umsetzende Rolle folgt aus Größe und Komplexität. Die Zuordnung steht nur noch im Manifest.

**Architecture:** Das Manifest bekommt `complexity` (Klassen mit Ja/Nein-Fragen) und `selections.implement` (Regeln, Matrix, Rückfall). Ein neues reines Modul `routing_complexity.py` prüft und rendert die Skala. `routing_selection.py` wertet `pick: one` aus und prüft die Bewertungszeile. Orchestrator, Junior und Senior bekommen ihre Texte daraus als Template-Variablen.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-10, IC-12, IC-13, IC-15, IC-17 ohne Projektteil, Stufe 6b)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | `select: implement`, Matrix, Raster, `_rating.md`, Bewertungszeile, 60 `rating`-Fälle |
| Hängt ab von | 6a (gemergt) |
| PR #1885 | keine eigene Bedingung; 6a setzt ihn voraus |
| Issues | keins zugeordnet |
| AC | 28, 33, 34 und 35 (`pick: one`), 37 (Fälle 6–12, 14–16, 19, 20, 23–25), 38, 46 (Entwickler), 56, 63, 64, 65 (C4), 66–69, 73 |
| Budget (IC-10) | höchstens 150 Bytes am Orchestrator des engsten Providers |
| Risiko | hoch: andere Rollen und Kosten je Aufgabe in `bugfix` und `refactor`. Ob ein LLM richtig einstuft, ist erst nach einem Lauf aus Etappe 9 belegt |
| Aufwand | XL, rund 30 Dateien, etwa 18 bis 24 Agentenläufe, 9 Tasks |
| Rückweg | je Projekt `quality-pipelines.overrides.<p>.stages.<id>.select: null` oder Entwickler-Stufen abschalten; insgesamt Git-Revert |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Klassennamen (`C1` bis `C4`) stehen weder im Code noch im JSON-Schema (DECISION 11, AC-67). Der Code sagt „über dem Framework-Standard“ (OE-17). Tests dürfen sie nennen.
- `quick-fix`, `se-cascade`, `docs-update`, `concept-development` und `planner.md` bleiben unverändert.
- Anpassung der Skala durch Projekte kommt erst in 6c. Bis dahin ist `routing-extensions.complexity` ein Fehler.
- Kein LLM-Lauf. Die `rating`-Fälle werden nur formal geprüft.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.
- Kein neuer Pin in `tests/test_context_budgets.py` ohne Zustimmung des Nutzers; Ausnahme: OE-21 B (entschieden 2027-01-01, Pin auf gemessenen Wert anheben).

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_complexity.py`, `tests/test_routing_complexity.py` | Skala prüfen, normalisieren, rendern | 2, 4 |
| Modify `config/routing/manifest.yaml` | `complexity`, `selections.implement` | 2, 3 |
| Modify `scripts/lib/routing_source.py`, `scripts/lib/routing_manifest.py` | neue Felder, doppelte Schlüssel | 2, 3 |
| Modify `scripts/lib/tier_mapping.py`, `scripts/lib/config.py` | Größengrenzen ohne Importzyklus | 2, 6 |
| Modify `scripts/lib/routing_selection.py`, `scripts/lib/routing_fragments.py` | `pick: one`, Warnung, `check_rating` | 3, 4 |
| Modify `scripts/lib/pipelines.py`, `config/role-defaults.yaml` | `select: implement`, Rollen aus dem Plan | 5 |
| Modify `agents/1-generic/{orchestrator,junior-developer,developer,senior-developer,bug-feature-analyzer}.md`, `rules/1-generic/spec-plan-workflow.md` | Texte aus dem Manifest | 6 |
| Modify `scripts/lib/{variables,rules,standalone,sync_pipeline,cli_commands,external_tools_drift}.py`, `scripts/lib/consistency/placeholders.py` | Variablen, `_rating.md` | 6 |
| Modify `scripts/lib/routing_scenarios.py`, `scripts/run_role_routing_eval.py`, `tests/routing-llm-eval/roles/catalog.manual.yaml` | Kategorie `rating` | 7 |
| Modify `tests/test_context_budgets.py` | Pin für `harness-roster` und `always-loaded` auf den gemessenen Wert anheben (OE-21 B) | 6 |
| Modify Doku, Complexity-Konzept und -Spec, CHANGELOG | Anpassung | 8 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `DEFAULT_TASK_SIZE_LIMITS` `scripts/lib/config.py:208`, `resolve_delegation_limits` `:239`, `TASK_SIZE_*` `:5500-5513`; `resolve_bracket` `scripts/lib/tier_mapping.py:104`; `_bounded_text_problem` `scripts/lib/routing_text.py:33`; `validate_plan_ref` `scripts/lib/pipelines.py:1023`, Text für Plan-Stages `:1638-1656`; `provider_detail_path_vars` `scripts/lib/rules.py:1327`; `strip_inactive_conditional_blocks` `scripts/lib/variables.py:1200`; S-Zeile `agents/1-generic/orchestrator.md:53`, `effort-estimator` `:91-93` und `:151`, §4 `:170-210`; Junior-Tabelle `agents/1-generic/junior-developer.md:34-45`; Senior-Merkmale `agents/1-generic/senior-developer.md:103-110`; `feature-lifecycle` `config/role-defaults.yaml:2784`, `bugfix` `:2876`, `concept-driven-dev` `:2937`, `refactor` `:3010`. Die Zeilenangaben der Spec zu `orchestrator.md` und `pipelines.py` sind älter und stimmen nicht mehr. Nach 6a verschieben sich auch die hier genannten.

**Stellen, die die Spec nicht nennt:** `rules/1-generic/spec-plan-workflow.md:46` verweist ebenfalls auf `plan-driven.allowed_agents`, gepinnt in `tests/test_local_model_routing_threshold_templates.py:57`. `config/role-defaults.yaml:75-76` und `:106` nennen beim Junior „≤2 Dateien“, `junior-developer.md:4` „1-2 files“ (OE-20).

## Interfaces

**Konsumiert (6a, 5):** `selection_findings`, `select_specialists`, `_matches`, `render_selections`, `SelectionResult`, `RoutingModel.selections`, `.path_groups`, `SELECTIONS_PATH`, `extra_files` in `sync_pipeline_detail_files`, `scenario_problems`, `check_scenarios`.

**Produziert:**

```python
# scripts/lib/routing_complexity.py
def plain_keys(value: Any) -> Any: ...                          # true/false als Schlüssel -> "yes"/"no" (OE-22)
def criterion_findings(criterion: object, *, level: str, levels: Collection[str],
                       need_no: bool, seen: set[str]) -> list[str]: ...
def complexity_findings(section: object, *, path: str = "complexity") -> list[str]: ...
def build_scale(section: Mapping) -> dict: ...                  # Form siehe unten
def is_raised(scale: Mapping, level: str) -> bool: ...          # Basis liegt über dem Framework-Standard
def render_rating(model) -> str: ...                            # Inhalt von _rating.md

# scripts/lib/tier_mapping.py
DEFAULT_TASK_SIZE_LIMITS: dict                                  # umgezogen, config.py re-exportiert
def task_size_limits(config: object) -> dict[str, int | None]: ...

# RoutingModel, neue Felder mit leerem Standardwert
complexity: Mapping[str, Any]
    # {"default", "framework-default", "order": tuple, "floor", "floor-for": tuple,
    #  "levels": {name: {"short", "criteria": tuple, "base"?}}}
size_limits: Mapping[str, int | None]

# scripts/lib/routing_selection.py
def selection_findings(selections, path_groups, *, known_roles, source, path,
                       levels: Collection[str] = (), picks: Mapping[str, str] | None = None) -> list[str]: ...
def effective_level(model, complexity: str | None, files: Sequence[str]) -> str: ...
def cell_chain(entry: Mapping, size: str, level: str) -> tuple[str, ...]: ...
def cell_role(model, entry: Mapping, size: str, level: str) -> str | None: ...
def size_for(limits: Mapping[str, int | None], count: int) -> str: ...
def check_rating(model, line: str, *, files: Sequence[str] = ()) -> list[str]: ...
def matrix_clamp_warnings(model, config: Mapping) -> list[str]: ...
def render_matrix(model) -> str: ...                            # eine Zeile, wirksame Zellen
def developer_variables(model) -> dict[str, str]: ...           # Template-Variablen

# scripts/lib/pipelines.py
def plan_agents(stage: Mapping, active_roles: Collection[str]) -> list[str]: ...

# scripts/lib/routing_scenarios.py
def rating_coverage_gaps(cases: Sequence[Mapping], model) -> list[str]: ...
```

6c mischt Projektklassen vor `build_scale`-Nutzern ins Modell, 8a zeigt `complexity` an, 8b nutzt `complexity_findings` zum Schreiben, 9 nutzt `check_rating` und die `rating`-Fälle.

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-17 | IC-12 und IC-13 knüpfen Regeln an „C3 und C4“. DECISION 11 und AC-67 verbieten Klassennamen im Code | A: „über dem Framework-Standard“, gemessen an der `base`. B: eigenes Feld `raised` je Klasse im Manifest | **A**: kein neues Feld, im Auslieferungsstand genau C3 und C4. Ein Projekt-Standard (6c) verschiebt die Grenze nicht | 6b, 6c | nein |
| OE-18 | `principal-developer` hängt laut IC-12 an einer Bedingung (freigegebenes Konzept oder zwei Fehlversuche). Weder `select_specialists` noch `check_rating` bekommen diese Angabe | A: beide Funktionen nennen die Zelle; `via=fallback` gilt als formal richtig; der Plan-Vergleich nutzt bei einer Zellenrolle mit `orchestrator_only` die nächste Rolle der Kette. B: neuer Parameter | **A**: die Bedingung ist Urteil, kein Datum; die Signaturen der Spec bleiben | 6b | nein |
| OE-19 | `check_rating(model, line)` muss Dateizahl und Größe vergleichen. Die Grenzen stehen nur in der Config; `routing_selection` darf `config.py` nicht importieren | A: Feld `size_limits` im Modell, Leser nach `tier_mapping.py`. B: feste Grenzen 2/8/20 | **A**: B wäre bei eigenen `task-sizes` falsch | 6b | nein |
| OE-20 | AC-38 verlangt die Zuordnung „nirgends mehr“ außerhalb des Manifests; die Spec nennt `spec-plan-workflow.md:46`, die Beschreibungen des Junior und „1-2 files“ nicht | A: mit ändern. B: nur die genannten Stellen | **A**: sonst ist AC-38 nicht erfüllt. Der Trigger „≤2 Dateien“ bleibt, er ist ein Suchwort im Manifest | 6b | nein |
| OE-21 | Die Kriterien in Junior und Senior wachsen um je rund 1 KB (Schätzung). Das zählt zu `harness-roster` und `always-loaded`; IC-10 begrenzt nur den Orchestrator | A: messen; reißt ein vorhandener Pin, nur `id` und Klassen-Kurztext statt der Fragen. B: höherer Pin | **B** (höherer Pin), vom Nutzer am 2027-01-01 entschieden | 6b | nein |
| OE-22 | Das Raster der Spec schreibt `yes:` und `no:` ohne Anführungszeichen. PyYAML liest beide als `true` und `false` | A: Lader gibt den Schlüsseln ihren Namen zurück. B: im Manifest Anführungszeichen verlangen | **A**: Projekte kopieren das Beispiel aus der Spec. Nur die Schlüssel werden ersetzt, Werte nicht | 6b, 6c | nein |

Zu OE-10 (Übersicht): Mit dieser Etappe ist `refactoring-specialist` in `refactor/implement` nur bei L und XL mit C2 erreichbar.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"] --> W4["Welle 4: Task 4 und 5"]
  W4 --> W5["Welle 5: Task 6"] --> W6["Welle 6: Task 7"] --> W7["Welle 7: Task 8"] --> W8["Welle 8: Task 9"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4, task-5 | task-4, task-5 | — | 2 |
| 5 | task-6 | — | — | 1 |
| 6 | task-7 | — | — | 1 |
| 7 | task-8 | — | — | 1 |
| 8 | task-9 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P6b | PR-S6b, Branch `feat/intent-routing-developers` | task-1 bis task-9 | alle `Verification:` grün beobachtet; Budget vorher und nachher im PR-Text; offene Befunde: keine |

> Abweichung bei der Umsetzung (Validator-MINOR): Etappe 6b wurde auf dem bestehenden Branch `feat/intent-routing-manifest` (PR #1892) umgesetzt statt auf einem neuen Branch `feat/intent-routing-developers`. Kein neuer Branch, kein Rebase; die Aufgaben 1–8 bleiben unverändert.

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Budget messen | tester | P6b | — | — | — | — |
| 2 | Skala und Raster | senior-developer | P6b | task-1 | — | — | `feat: add the complexity scale to the manifest` |
| 3 | Auswahl `implement` | senior-developer | P6b | task-2 | — | — | `feat: select implementers by size and complexity` |
| 4 | Bewertungszeile und `_rating.md` | senior-developer | P6b | task-3 | task-5 | — | `feat: check and render the rating line` |
| 5 | Pipelines und Plan-Rollen | developer | P6b | task-3 | task-4 | — | `feat: use the implement selection in pipelines` |
| 6 | Templates, Variablen, Ausgabe | senior-developer | P6b | task-4, task-5 | — | — | `feat: render developer tiers from the manifest` |
| 7 | `rating`- und `implement`-Fälle | tester | P6b | task-6 | — | — | `test: add rating and implement scenarios` |
| 8 | Doku | documenter | P6b | task-7 | — | — | `docs: describe size and complexity routing` |
| 9 | Push und PR | git | P6b | task-8 | — | — | — |

### Task 1: Budget messen

**Agent:** tester
**Files:**
- Modify: — (nur Messung, Ergebnis unter „Messung“ und im PR-Text)
**Interfaces:** IC-10, OE-8, OE-21, AC-28. **Produces:** Bytes frei je Provider und Artefakt. **Consumes:** —
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 scripts/measure_context_repin.py --profile full` → eine Zahl je Provider; `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py` → grün

- [x] Step 1: Auf dem Startstand messen und notieren: `gemessen: <provider> <artefakt> ist=<n> grenze=<n> frei=<n>` für `orchestrator`, `harness-roster` und `always-loaded`. Die Grenze kommt aus `_ceiling(_IST_FULL[…])`.
- [x] Step 2: Die Modellzeilen sichern: `git grep -n "^model:" -- .claude/agents` in den PR-Text. Task 6 vergleicht dagegen (AC-66).
- [x] Step 3: Entscheiden:

| Frei am Orchestrator des engsten Providers | Folge |
|---|---|
| mindestens 150 | weiter |
| unter 150 | weiter, weil die Rechnung aus IC-10 fast aufgeht (+745, −720). Reicht es in Task 6 nicht, gilt dessen Kürzungsreihenfolge |

### Task 2: Skala und Raster

**Agent:** senior-developer
**Files:**
- Modify: `config/routing/manifest.yaml` — `complexity` wörtlich nach IC-17, „Raster im Manifest“
- Create: `scripts/lib/routing_complexity.py` — `plain_keys`, `criterion_findings`, `complexity_findings`, `build_scale`, `is_raised`
- Modify: `scripts/lib/tier_mapping.py` — `DEFAULT_TASK_SIZE_LIMITS`, `task_size_limits`
- Modify: `scripts/lib/config.py` — re-exportiert und nutzt beide
- Modify: `scripts/lib/routing_source.py` — erlaubt `complexity`, normalisiert Schlüssel, meldet doppelte Schlüssel
- Modify: `scripts/lib/routing_manifest.py` — Modellfelder `complexity`, `size_limits`
- Create: `tests/test_routing_complexity.py` — Raster-Regeln
**Interfaces:** IC-17, DECISION 11, AC-63 (doppelte Zelle), AC-67. **Produces:** `RoutingModel.complexity`, `.size_limits`. **Consumes:** `_bounded_text_problem`, `load_routing_manifest`.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_complexity.py tests/test_routing_manifest.py tests/test_local_model_routing_delegation_config.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_complexity.py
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
                 "scripts/lib/routing_scenarios.py", "config/project-config.schema.json"):
        assert not re.search(r"\bC[1-4]\b", (ROOT / name).read_text(encoding="utf-8")), name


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
```

- [x] Step 2: Modul

```python
"""Complexity scale of the routing manifest: check, normalize, render (IC-17).

Class names are data. Code only knows their order, the default and the floor.
"""
from __future__ import annotations

import re
from typing import Any, Collection, Mapping

from .routing_text import _bounded_text_problem

RESERVED_IDS = frozenset({"path-floor", "none", "unknown"})
FLOOR_GROUPS = ("sensitive", "contract")
_LEVEL_NAME = re.compile(r"[A-Z][A-Za-z0-9]{0,7}")
_ID = re.compile(r"[a-z][a-z0-9-]*")
_MAX_CRITERIA = 8


def plain_keys(value: Any) -> Any:
    """YAML 1.1 reads an unquoted ``yes:``/``no:`` key as a boolean; restore the name."""
    if isinstance(value, Mapping):
        return {("yes" if key else "no") if isinstance(key, bool) else key: plain_keys(item)
                for key, item in value.items()}
    return [plain_keys(item) for item in value] if isinstance(value, list) else value


def _keys_problem(value: object, required: Collection[str], optional: Collection[str] = ()) -> str | None:
    if not isinstance(value, Mapping):
        return "expected a mapping"
    missing = sorted(set(required) - set(value))
    extra = sorted(str(key) for key in value if key not in {*required, *optional})
    if missing:
        return f"missing {', '.join(missing)}"
    return f"unknown key {', '.join(extra)}" if extra else None


def criterion_findings(criterion: object, *, level: str, levels: Collection[str],
                       need_no: bool, seen: set[str]) -> list[str]:
    """Problems of one criterion; adds its id to *seen*."""
    problem = _keys_problem(criterion, ("id", "ask", "yes"), ("no",))
    if problem:
        return [problem]
    found, name = [], criterion["id"]
    if not isinstance(name, str) or not _ID.fullmatch(name.removeprefix("x-") if name else ""):
        return [f"id {name!r:.40} must be lowercase letters, digits and '-'"]
    if name in RESERVED_IDS:
        found.append(f"id '{name}' is reserved")
    if name in seen:
        found.append(f"duplicate id '{name}'")
    seen.add(name)
    for field, high in (("ask", 160), ("yes", 100)):
        text_problem = _bounded_text_problem(criterion[field], 2, high)
        if text_problem:
            found.append(f"{name}.{field}: {text_problem}")
    if isinstance(criterion["ask"], str) and not criterion["ask"].endswith("?"):
        found.append(f"{name}.ask: must end with '?'")
    counter = criterion.get("no")
    if counter is None:
        return found + ([f"{name}.no: a counter example is required above the default class"]
                        if need_no else [])
    problem = _keys_problem(counter, ("task", "level", "why"))
    if problem:
        return [*found, f"{name}.no: {problem}"]
    for field in ("task", "why"):
        text_problem = _bounded_text_problem(counter[field], 2, 100)
        if text_problem:
            found.append(f"{name}.no.{field}: {text_problem}")
    if counter["level"] == level or counter["level"] not in levels:
        found.append(f"{name}.no.level: must name another class of the scale")
    return found


def complexity_findings(section: object, *, path: str = "complexity") -> list[str]:
    """Problems of the framework scale as ``routing.invalid-scale`` messages."""
    found: list[str] = []

    def bad(where: str, text: str) -> None:
        found.append(f"routing.invalid-scale: framework: {path}{where}: {text}")

    problem = _keys_problem(section, ("default", "order", "levels"))
    if problem is None and not isinstance(section["levels"], Mapping):
        problem = "levels must be a mapping"
    if problem is None and not isinstance(section["order"], list):
        problem = "order must be a list"
    if problem:
        bad("", problem)
        return found
    order, levels = [str(name) for name in section["order"]], section["levels"]
    if sorted(order) != sorted(str(name) for name in levels):
        bad(".order", "must name every class exactly once")
    if section["default"] not in order:
        bad(".default", f"unknown class {section['default']!r:.40}")
    if found:
        return found
    default, seen, floors = order.index(section["default"]), set(), []
    for position, name in enumerate(order):
        level, where = levels[name], f".levels.{name}"
        problem = _keys_problem(level, ("short", "criteria"), ("floor-for", "base"))
        if not _LEVEL_NAME.fullmatch(name):
            problem = "a class name is an uppercase letter and up to seven letters or digits"
        if problem:
            bad(where, problem)
            continue
        short_problem = _bounded_text_problem(level["short"], 2, 80)
        if short_problem:
            bad(f"{where}.short", short_problem)
        if "base" in level and (level["base"] == name or level["base"] not in order):
            bad(f"{where}.base", "must name another class of the scale")
        if "floor-for" in level:
            floors.append(name)
            if sorted(map(str, level["floor-for"] or ())) != sorted(FLOOR_GROUPS):
                bad(f"{where}.floor-for", f"must be {', '.join(FLOOR_GROUPS)}")
        criteria = level["criteria"]
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= _MAX_CRITERIA:
            bad(f"{where}.criteria", f"expected 1-{_MAX_CRITERIA} criteria")
            continue
        for criterion in criteria:
            for text in criterion_findings(criterion, level=name, levels=order,
                                           need_no=position > default, seen=seen):
                bad(f"{where}.criteria", text)
    if len(floors) != 1:
        bad(".levels", "exactly one class must carry floor-for")
    return found


def build_scale(section: Mapping) -> dict:
    """Normalized scale of a valid section."""
    levels = {name: {"short": level["short"], "criteria": tuple(level["criteria"]),
                     **({"base": level["base"]} if "base" in level else {})}
              for name, level in section["levels"].items()}
    floor = next(name for name, level in section["levels"].items() if "floor-for" in level)
    return {"default": section["default"], "framework-default": section["default"],
            "order": tuple(section["order"]), "floor": floor,
            "floor-for": tuple(section["levels"][floor]["floor-for"]), "levels": levels}


def is_raised(scale: Mapping, level: str) -> bool:
    """Whether a class (or its base) lies above the framework default (OE-17)."""
    order = scale["order"]
    base = scale["levels"][level].get("base", level)
    return order.index(base) > order.index(scale["framework-default"])
```

`str.removeprefix` gibt es seit Python 3.9. Die Kennung `x-` ist für Projektkriterien aus 6c; das Framework vergibt sie nie, ein Test in Task 3 hält das fest.

- [x] Step 3: `load_routing_manifest` prüft vor dem Laden auf doppelte Schlüssel, weil PyYAML sonst still den letzten nimmt und eine doppelte Zelle unsichtbar bliebe:

```python
def _duplicate_key(node: yaml.Node) -> str | None:
    """First key that occurs twice in one mapping; PyYAML would keep the last one silently."""
    if isinstance(node, yaml.MappingNode):
        names = [key.value for key, _value in node.value]
        twice = next((name for name in names if names.count(name) > 1), None)
        return twice or next(filter(None, (_duplicate_key(value) for _key, value in node.value)), None)
    if isinstance(node, yaml.SequenceNode):
        return next(filter(None, map(_duplicate_key, node.value)), None)
    return None
```

Der Fehler ist ein `SyncError` mit dem Text `duplicate key '<name>'`. Danach läuft `plain_keys` nur über den Abschnitt `complexity`.

- [x] Step 4: `tier_mapping.py` bekommt Konstante und Leser; `config.py` importiert beide und ersetzt in `resolve_delegation_limits` den Block für `task-sizes` durch den Aufruf. `DEFAULT_TASK_SIZE_LIMITS` bleibt aus `config` importierbar (`tests/test_local_model_routing_delegation_config.py:59`).

```python
DEFAULT_TASK_SIZE_LIMITS: dict = {"S": 2, "M": 8, "L": 20, "XL": None}


def task_size_limits(config: object) -> dict:
    """File limits per task size; a malformed value keeps its default. Never raises."""
    block = config
    for key in ("orchestrator", "delegation", "task-sizes"):
        block = block.get(key) if isinstance(block, dict) else None
    raw, sizes = block if isinstance(block, dict) else {}, dict(DEFAULT_TASK_SIZE_LIMITS)
    for name in sizes:
        value = raw.get(name, sizes[name])
        if (value is None and name == "XL") or (type(value) is int and value >= 1):
            sizes[name] = value
    return sizes
```

- [x] Step 5: Beide Resolver füllen die Felder: `complexity=build_scale(...)`, wenn es keine Befunde gibt, sonst `{}` plus Verstöße; `size_limits=task_size_limits(config)`. `routing_manifest.py` hatte vor Etappe 2 schon 557 Zeilen; die Logik bleibt deshalb in den neuen Modulen.
- [x] Step 6: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_routing_complexity.py --basetemp=/var/tmp/pytest-6b-task2-pre → vorher rot, ImportError: cannot import name 'routing_complexity' from 'lib'
verified: python3 -m pytest -p no:homeassistant tests/test_routing_complexity.py tests/test_routing_manifest.py tests/test_local_model_routing_delegation_config.py tests/test_import_acyclicity.py --basetemp=/var/tmp/pytest-6b-task2 → 338 passed, Exit 0
verified: python3 scripts/sync.py --validate → Exit 0 (nur vorbestehende WARN)
verified: python3 scripts/sync.py --dry-run → Exit 0, 0 action(s), 509 unchanged, 67 skipped
```

### Task 3: Auswahl `implement`

**Agent:** senior-developer
**Files:**
- Modify: `config/routing/manifest.yaml` — `selections.implement` wörtlich nach IC-12
- Modify: `scripts/lib/routing_selection.py` — Prüfung und Auswertung für `pick: one`, `matrix_clamp_warnings`
- Modify: `scripts/lib/routing_fragments.py` — Regeln für Skill, Plugin, Projekt
- Modify: `scripts/lib/routing_manifest.py` — reicht Klassen, `picks` und die Warnung durch
- Modify: `tests/test_routing_selection.py`, `tests/test_routing_fragments.py` — Verträge
**Interfaces:** IC-12, AC-34, AC-35, AC-37, AC-63, AC-64, AC-65 (C4), AC-66. **Produces:** `effective_level`, `cell_chain`, `cell_role`, `matrix_clamp_warnings`. **Consumes:** `RoutingModel.complexity`, `_matches`.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_fragments.py tests/test_routing_manifest.py tests/test_import_acyclicity.py` → vorher rot (`implement` unbekannt), danach grün

- [x] Step 1: Tests schreiben (rot), Auswertung

```python
# tests/test_routing_selection.py
PYTHON = [f"src/core/m{n}.py" for n in range(15)]


@pytest.mark.parametrize("files,size,level,role,reason", [
    (["src/ui/Form.tsx"], "M", "C2", "frontend-component-engineer", "frontend"),            # rows 6, 12
    (["src/ui/Form.tsx", "app/api.py"], "M", "C2", "developer", "matrix:M/C2"),             # row 7
    (PYTHON[:12], "L", "C2", "senior-developer", "matrix:L/C2"),                            # rows 8, 9
    ([], "M", "C2", "developer", "matrix:M/C2"),                                            # row 11
    (["src/auth/login.ts"], "S", "C2", "senior-developer", "matrix:S/C4"),                  # row 15
    (PYTHON, "L", "C1", "developer", "matrix:L/C1"),                                        # row 16
    (["src/ui/LoginForm.tsx"], "S", "C2", "senior-developer", "matrix:S/C4"),               # row 19
    (["config/app.schema.json"], "S", "C1", "senior-developer", "matrix:S/C4"),             # row 20
    (["package.json", "package-lock.json"], "S", "C2", "junior-developer", "matrix:S/C2"),  # row 23
    (["src/import/reader.py"], "S", "C2", "junior-developer", "matrix:S/C2"),               # row 24
    (["src/import/reader.py"], "S", "C3", "senior-developer", "matrix:S/C3"),               # row 25
    ([".gitmodules"], "S", "C1", "junior-developer", "matrix:S/C1"),                        # AC-65
    ([], None, None, "developer", "matrix:M/C2"),                                           # AC-64
])
def test_implement_rows(files, size, level, role, reason):
    result = rs.select_specialists(_model(), "implement", files=files, size=size, complexity=level)
    assert (result.roles, dict(result.reasons)) == ((role,), {role: reason})


def test_large_rebuild_reports_the_open_refactoring_rule():                                  # row 9
    result = rs.select_specialists(_model(), "implement", files=PYTHON[:12], size="L", complexity="C2")
    assert result.undecided == ("refactoring",)
    for level in ("C1", "C3"):
        assert rs.select_specialists(
            _model(), "implement", files=PYTHON[:12], size="L", complexity=level).undecided == ()


def test_inactive_roles_follow_the_fallback():                                               # row 10
    model = _model("junior-developer")
    result = rs.select_specialists(model, "implement", files=[], size="S")
    assert (result.roles, result.inactive) == (("developer",), ("junior-developer",))
    nobody = _model("junior-developer", "developer", "senior-developer", "principal-developer")
    assert rs.select_specialists(nobody, "implement", files=[], size="XL").roles == ()
    no_ui = rs.select_specialists(_model("frontend-component-engineer"), "implement",
                                  files=["src/ui/Form.tsx"], size="M")
    assert (no_ui.roles, no_ui.inactive) == (("developer",), ("frontend-component-engineer",))


def _with_rule(rule):
    model = _model()
    entry = model.selections["implement"]
    return replace(model, selections={**model.selections, "implement": {
        **entry, "rules": [*entry["rules"], rule]}})


def test_rule_order_is_project_framework_skill_matrix():
    files = ["src/ui/Form.tsx"]
    skill = {"id": "skill:x:own", "source": "skill:x", "paths": ["src/**"], "roles": ["tester"]}
    project = {"id": "extension:x-own", "source": "extension", "paths": ["src/**"], "roles": ["tester"]}

    def role(rule, files, level):
        return rs.select_specialists(_with_rule(rule), "implement", files=files, size="M",
                                     complexity=level).roles[0]
    assert role(skill, files, "C2") == "frontend-component-engineer"
    assert role(skill, ["src/a.py"], "C1") == role(skill, ["src/a.py"], "C2") == "tester"
    assert role(skill, ["src/a.py"], "C3") == role(skill, ["src/a.py"], "C4") == "senior-developer"
    assert {role(project, files, level) for level in ("C1", "C2", "C3", "C4")} == {"tester"}


def test_unknown_class_is_a_value_error():
    with pytest.raises(ValueError, match="C9"):
        rs.select_specialists(_model(), "implement", files=[], complexity="C9")


def test_review_ignores_size_and_class_of_the_matrix():
    assert rs.select_specialists(_model(), "review", files=["a.css"], size="S").complexity is None
```

- [x] Step 2: Tests schreiben (rot), Prüfung

```python
LEVELS = ("Low", "High")
ROW = {"Low": "ui-reviewer", "High": "code-reviewer"}
MATRIX = {size: dict(ROW) for size in ("S", "M", "L", "XL")}
ONE = {"id": "ui", "paths": ["**/*.css"], "roles": ["ui-reviewer"]}


def _one(source="framework", rule=ONE, **entry):
    if source == "framework":
        entry = {"matrix": MATRIX, "fallback": {"ui-reviewer": "code-reviewer"}, **entry}
    return rs.selection_findings({"implement": {"pick": "one", "rules": [rule], **entry}}, {},
                                 known_roles=KNOWN, source=source, path="selections", levels=LEVELS)


def test_valid_single_choice_selection():
    assert _one() == []
    assert _one(rule={**ONE, "complexity": ["Low"], "sizes": ["S"]}) == []
    assert _one(rule={"id": "w", "when": "Umbau", "roles": ["ui-reviewer"]}) == []


def _matrix(**rows):
    return {"matrix": {**MATRIX, **rows}}


@pytest.mark.parametrize("call,text", [
    (dict(rule={"id": "s", "sizes": ["S"], "complexity": ["Low"], "roles": ["ui-reviewer"]}), "condition"),
    (dict(rule={**ONE, "complexity": ["Mid"]}), "Mid"),
    (_matrix(S={"Low": "ui-reviewer"}), "matrix.S"),
    (_matrix(S={**ROW, "Mid": "ui-reviewer"}), "matrix.S"),
    (_matrix(S={**ROW, "Low": "nobody"}), "nobody"),
    (_matrix(S={**ROW, "Low": "orchestrator"}), "orchestrator"),
    (_matrix(XS=ROW), "matrix"),
    (dict(matrix=None), "matrix"),
    (dict(fallback={"nobody": "ui-reviewer"}), "nobody"),
    (dict(source="extension", matrix=MATRIX), "matrix"),
    (dict(source="extension", fallback={}), "fallback"),
])
def test_invalid_single_choice_selection(call, text):
    found = _one(**call)
    assert found and text in found[0], found


def test_framework_ids_never_use_the_project_prefix():
    model = _model()
    ids = [c["id"] for level in model.complexity["levels"].values() for c in level["criteria"]]
    assert not [name for name in [*ids, *model.complexity["order"]] if name.startswith("x-")]
```

```python
# tests/test_routing_fragments.py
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
```

`_resolve` und `collect` stammen aus Etappe 3 und 6a. Die Aktivmenge von `_resolve` muss zusätzlich die vier Entwickler-Stufen, `frontend-component-engineer` und `refactoring-specialist` enthalten.

- [x] Step 3: Auswertung. `select_specialists` verzweigt nach dem Nachschlagen der Auswahl bei `pick: one`:

```python
_RULE_ORDER = {"extension": 0, "framework": 1}          # skills last (IC-12)


def _touches(model, groups, files) -> bool:
    return _matches(model, {"path-groups": groups}, files, every=False)


def effective_level(model, complexity, files) -> str:
    """The given class or the default, raised to the floor by sensitive paths."""
    scale = model.complexity
    order, level = scale["order"], complexity or scale["default"]
    if level not in order:
        raise ValueError(f"unknown complexity class '{level}'")
    if order.index(level) < order.index(scale["floor"]) and _touches(model, scale["floor-for"], files):
        return scale["floor"]
    return level


def _rule_fits(model, rule, size, level) -> bool:
    """Size and class conditions of a rule; a class also counts as its base."""
    levels = rule.get("complexity")
    if size not in rule.get("sizes", (size,)):
        return False
    if is_raised(model.complexity, level) and rule["source"].startswith("skill:"):
        return False
    return levels is None or level in levels or (
        model.complexity["levels"][level].get("base") in levels)


def cell_chain(entry, size, level) -> tuple[str, ...]:
    """Role of a cell followed by its fallbacks; stops before the first repeat."""
    role, chain = entry["matrix"][size][level], []
    while role is not None and role not in chain:
        chain.append(role)
        role = entry.get("fallback", {}).get(role)
    return tuple(chain)


def cell_role(model, entry, size, level) -> str | None:
    return next((role for role in cell_chain(entry, size, level) if role in model.targets), None)


def _pick_one(model, entry, files, size, complexity) -> SelectionResult:
    level, active = effective_level(model, complexity, files), set(model.targets)
    undecided, inactive, reason = [], [], f"matrix:{size}/{level}"
    chosen = None
    for rule in sorted(entry["rules"], key=lambda r: _RULE_ORDER.get(r["source"], 2)):   # stable
        if not _rule_fits(model, rule, size, level) or not _matches(model, rule, files, every=True):
            continue
        if rule.get("when"):
            undecided.append(rule["id"])
            continue
        chosen = next((role for role in rule["roles"] if role in active), None)
        inactive += [role for role in rule["roles"] if role not in active]
        if chosen:
            reason = rule["id"]
            break
    if chosen is None and entry.get("matrix"):
        chain = cell_chain(entry, size, level)
        chosen = next((role for role in chain if role in active), None)
        inactive += chain[:chain.index(chosen)] if chosen else chain
    roles = (chosen,) if chosen else ()
    return SelectionResult(roles, tuple(dict.fromkeys(inactive)), tuple(undecided),
                           {role: reason for role in roles}, level)
```

`_matches` liefert bei leerer Dateiliste für Pfadregeln `False`. Eine eigene Auswahl eines Projekts mit `pick: one` hat keine Matrix; ohne passende Regel übernimmt die Stage-Rolle.

- [x] Step 4: Prüfung. `selection_findings` erlaubt `pick: one`. `picks` nennt für Fragmente die Art der vorhandenen Auswahl, weil ein Fragment `pick` dort nicht wiederholt; fehlt sie in beiden, ist das ein Fehler wie in 6a. Regeln:

| Feld | Prüfung bei `pick: one` |
|---|---|
| Bedingung | `paths`, `path-groups` oder `when` ist Pflicht; `sizes` und `complexity` allein reichen nicht |
| `complexity` | nicht leer, jede Klasse in `levels` |
| `matrix` | nur `source == "framework"`; genau die Größen S, M, L, XL; je Zeile genau `levels`; Rolle bekannt, nicht `orchestrator` |
| `fallback` | nur `source == "framework"`; Schlüssel und Werte bekannte Rollen; Kreise sind erlaubt, `cell_chain` beendet sie |
| Skill | nur `paths`; jedes Muster enthält außerhalb von `*`, `?` und `[…]` einen Buchstaben oder eine Ziffer |
| Plugin | Regel an `pick: one` ist `routing.field-not-allowed` |

```python
def _has_literal(pattern: str) -> bool:
    return any(char.isalnum() for char in re.sub(r"\[[^\]]*\]", "", pattern))
```

- [x] Step 5: Warnung. Der Resolver ruft sie nach dem Mischen auf und übernimmt die Meldungen in `warnings`.

```python
def matrix_clamp_warnings(model, config) -> list[str]:
    """Matrix roles whose tier ``model_range`` lowers below the role's own tier."""
    matrix = model.selections.get(IMPLEMENT, {}).get("matrix", {})
    pinned, found = config.get("tier-overrides") or {}, []
    for role in sorted({role for row in matrix.values() for role in row.values()} & set(model.targets)):
        info = model.roles.get(role, {})
        size_class = (info.get("routing") or {}).get("size_class") or info.get("size_class")
        bracket, tier = resolve_bracket(config, size_class), info.get("model")
        if bracket is None or role in pinned or tier_rank(tier) is None:
            continue
        clamped = clamp_tier_to_range(tier, *bracket)
        if tier_rank(clamped) < tier_rank(tier):
            found.append(f"routing.matrix-clamped: project: model_range.{size_class}: "
                         f"lowers {role} from {tier} to {clamped}")
    return found
```

`IMPLEMENT = "implement"` ist die einzige Auswahl mit Matrix. `tier-overrides` ist ausgenommen, weil `model_resolution.py:1349-1359` die Klammer dort auslässt.

- [x] Step 6: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_fragments.py --basetemp=/var/tmp/pytest-6b-task3-pre -q → 33 failed, 144 passed, Exit 1 (unknown selection 'implement', matrix_clamp_warnings fehlt)
verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_fragments.py tests/test_routing_manifest.py tests/test_import_acyclicity.py --basetemp=/var/tmp/pytest-6b-task3 → 477 passed, Exit 0
verified: python3 -m pytest -p no:homeassistant tests/test_routing_complexity.py --basetemp=/var/tmp/pytest-6b-task3-complexity -q → 31 passed, Exit 0 (test_code_and_schema_do_not_know_class_names grün)
verified: python3 scripts/sync.py --validate → Exit 0 (4 vorbestehende WARN)
verified: python3 scripts/sync.py --dry-run → Exit 0, 3 action(s) (drei _selections.md), 506 unchanged, 67 skipped, 11 warning(s)
```

### Task 4: Bewertungszeile und `_rating.md`

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/routing_selection.py` — `size_for`, `check_rating`, `render_matrix`, Tabelle `implement` in `render_selections`
- Modify: `scripts/lib/routing_complexity.py` — `render_rating`
- Modify: `tests/test_routing_selection.py`, `tests/test_routing_complexity.py` — Verträge
**Interfaces:** IC-13 (Plan-Tabelle), IC-17, AC-36, AC-68, AC-69. **Produces:** `check_rating`, `render_rating`, `render_matrix`. **Consumes:** `cell_chain`, `effective_level`, `_rule_fits`, `RoutingModel.size_limits`.
**Depends on:** task-3
**Parallel with:** task-5
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_complexity.py` → vorher `AttributeError: check_rating`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_selection.py
LOGIN = ("src/auth/login.ts",)


def _line(size="S/1", level="C2", criterion="behaviour", via="matrix", role="junior-developer"):
    return (f'rating: size={size} complexity={level} criterion={criterion} evidence="x" '
            f"via={via} role={role}")


AUTH = dict(level="C4", criterion="path-floor")


@pytest.mark.parametrize("line,files", [
    ('rating: size=S/2 complexity=C4 criterion=access evidence="src/auth/login.ts prüft Rollen" '
     "via=matrix role=senior-developer", ()),
    ('rating: size=M/? complexity=C2 criterion=unknown evidence="Auftrag nennt keine Stelle, '
     'explorer ohne Fund" via=matrix role=developer', ()),
    ('rating: size=S/1 complexity=C2 criterion=behaviour evidence="Nachbesserung aus Review-Runde 1" '
     "via=stage role=frontend-component-engineer", ()),
    (_line(via="rule:frontend", role="frontend-component-engineer"), ("src/ui/Form.tsx",)),
    (_line(size="XL/30", level="C3", criterion="runtime", via="fallback", role="senior-developer"), ()),
    (_line(via="plan", role="developer"), ()),                                   # above the cell
    (_line(via="plan", role="frontend-component-engineer"), ()),                 # specialist, default class
    (_line(size="XL/30", level="C3", criterion="runtime", via="plan", role="senior-developer"), ()),
    (_line(via="matrix", role="senior-developer", **AUTH), LOGIN),
    (_line(via="stage", role="developer", **AUTH), LOGIN),
])
def test_valid_rating_lines(line, files):
    assert rs.check_rating(_model(), line, files=files) == []


@pytest.mark.parametrize("line,files,text", [
    (_line().replace(' evidence="x"', ""), (), "malformed"),
    (_line(level="C9"), (), "C9"),
    (_line(criterion="access"), (), "criterion"),
    (_line(level="C3", criterion="none", role="senior-developer"), (), "criterion"),
    (_line(level="C1", criterion="unknown"), (), "criterion"),
    (_line(criterion="path-floor"), (), "criterion"),
    (_line(**AUTH, role="senior-developer"), ("src/a.py",), "criterion"),
    (_line(size="S/3"), (), "size"),
    (_line(size="M/2", role="developer"), (), "size"),
    (_line(role="senior-developer"), LOGIN, "floor"),
    (_line(via="guess"), (), "via"),
    (_line(role="developer"), (), "junior-developer"),
    (_line(size="L/12", level="C1", criterion="same-pattern", via="rule:refactoring",
           role="refactoring-specialist"), (), "refactoring"),
    (_line(via="rule:nope"), (), "nope"),
    (_line(via="rule:frontend", role="frontend-component-engineer"), ("src/a.py",), "frontend"),
    (_line(via="fallback", role="principal-developer"), (), "fallback"),
    (_line(via="plan", role="tester"), (), "selection"),
    (_line(via="stage", role="nobody"), (), "nobody"),
    (_line(via="plan", role="developer", **AUTH), LOGIN, "below"),
    (_line(via="plan", role="frontend-component-engineer", **AUTH), LOGIN, "specialist"),
])
def test_rating_violations(line, files, text):
    found = rs.check_rating(_model(), line, files=files)
    assert any(text in message for message in found), found


def test_plan_with_an_inactive_role_is_reported():
    assert "not active" in rs.check_rating(_model("developer"), _line(via="plan", role="developer"))[0]


def test_size_limits_of_the_project_count():
    model = replace(_model(), size_limits={"S": 3, "M": 8, "L": 20, "XL": None})
    assert rs.check_rating(model, _line(size="S/3")) == []


def test_matrix_line_shows_every_effective_cell():
    assert rs.render_matrix(_model()) == (
        "S: C1–C2 `junior-developer`, C3–C4 `senior-developer`; "
        "M: C1–C2 `developer`, C3–C4 `senior-developer`; "
        "L: C1 `developer`, C2–C4 `senior-developer`; "
        "XL: C1 `developer`, C2 `senior-developer`, C3–C4 `principal-developer`")
    assert "S: C1–C2 `developer`, C3–C4" in rs.render_matrix(_model("junior-developer"))
```

```python
# tests/test_routing_complexity.py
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
```

- [x] Step 2: `check_rating`

```python
_RATING = re.compile(
    r'rating: size=(S|M|L|XL)/([1-9]\d*|\?) complexity=(\S+) criterion=([a-z][a-z0-9-]*) '
    r'evidence="([^"]{1,120})" via=(\S+) role=([a-z0-9-]+)')


def size_for(limits, count) -> str:
    return next((size for size in ("S", "M", "L") if count <= limits[size]), "XL")


def check_rating(model, line, *, files=()) -> list[str]:
    """Formal violations of a rating line (IC-17); never judges the criterion itself."""
    match = _RATING.fullmatch(line.strip())
    if match is None:
        return ["rating line is incomplete or malformed"]
    size, count, level, criterion, _evidence, via, role = match.groups()
    scale = model.complexity
    if level not in scale["order"]:
        return [f"unknown complexity class '{level}'"]
    found = []
    if count != "?" and size_for(model.size_limits, int(count)) != size:
        found.append(f"size {size} does not fit {count} files")
    if effective_level(model, level, files) != level:
        found.append(f"complexity {level} is below the path floor {scale['floor']}")
    if not _criterion_fits(model, level, criterion, files):
        found.append(f"criterion '{criterion}' does not belong to {level}")
    problem = _via_problem(model, size, level, via, role, files)
    return [*found, problem] if problem else found


def _criterion_fits(model, level, criterion, files) -> bool:
    scale = model.complexity
    if criterion in ("none", "unknown"):
        return level == scale["default"]
    if criterion == "path-floor":
        return level == scale["floor"] and (not files or _touches(model, scale["floor-for"], files))
    return criterion in {c["id"] for c in scale["levels"][level]["criteria"]}


def _via_problem(model, size, level, via, role, files) -> str | None:
    if role not in model.roles:
        return f"unknown role '{role}'"
    if via == "stage":                                   # fixed by pipeline, rework or user
        return None
    entry = model.selections[IMPLEMENT]
    chain, kind, rule_id = cell_chain(entry, size, level), *via.partition(":")[::2]
    if kind == "rule" and rule_id:
        rule = next((r for r in entry["rules"] if r["id"] == rule_id), None)
        if rule is None:
            return f"unknown rule '{rule_id}'"
        fits = _rule_fits(model, rule, size, level) and (
            not files or _matches(model, rule, files, every=True))
        return None if fits and role in rule["roles"] else f"rule '{rule_id}' does not select {role} here"
    if via == "matrix":
        expected = cell_role(model, entry, size, level)
        return None if role == expected else f"matrix {size}/{level} selects {expected}, not {role}"
    if via == "fallback":
        return None if role in chain[1:] else f"{role} is not in the fallback chain of {size}/{level}"
    if via == "plan":
        return _plan_problem(model, entry, chain, level, role)
    return f"unknown via '{via}'"


def _plan_problem(model, entry, chain, level, role) -> str | None:
    """A plan may raise the developer tier, never lower it (IC-13)."""
    if role not in model.targets:
        return f"{role} is not active"
    tiers = {r for row in entry["matrix"].values() for r in row.values()} | {
        r for pair in entry.get("fallback", {}).items() for r in pair}
    if role in tiers:
        # The gate of an escalation-only role is a judgement (OE-18): compare with the next one.
        floor = next((r for r in chain if r in model.targets
                      and not (model.roles[r].get("routing") or {}).get("orchestrator_only")), role)
        rank = {r: tier_rank(model.roles[r].get("model")) or 0 for r in (role, floor)}
        return f"{role} is below {floor}" if rank[role] < rank[floor] else None
    if role not in {r for rule in entry["rules"] for r in rule["roles"]}:
        return f"{role} is not part of the selection"
    return f"specialist {role} is not allowed at {level}" if is_raised(model.complexity, level) else None
```

- [x] Step 3: Matrixzeile. Nachbarklassen mit derselben wirksamen Rolle fallen zusammen:

```python
def render_matrix(model) -> str:
    """Effective cells in one line; neighbours with the same role are merged."""
    entry, rows = model.selections[IMPLEMENT], []
    for size in ("S", "M", "L", "XL"):
        runs: list[list] = []
        for level in model.complexity["order"]:
            role = cell_role(model, entry, size, level) or "Stage-Rolle"
            if runs and runs[-1][0] == role:
                runs[-1][2] = level
            else:
                runs.append([role, level, level])
        rows.append(f"{size}: " + ", ".join(
            f"{first}{'' if first == last else f'–{last}'} `{role}`" for role, first, last in runs))
    return "; ".join(rows)
```

`render_selections` bekommt für `implement` die Überschrift „erste passende Regel, sonst Matrix“, je Regel eine Zeile mit Pfaden, Fall, Größe, Klasse und Rollen, danach `render_matrix` und je Rückfall eine Zeile. Die Datei bleibt unter 6.000 Bytes (vorhandener Test aus 6a).

- [x] Step 4: `render_rating`. Die festen Regeln stehen als Text im Modul, Zahlen und Klassen kommen aus dem Modell:

```python
# Criteria the prose below refers to; a test keeps them in step with the manifest.
RULE_CRITERIA = ("data-model", "public-contract", "coupled-behaviour", "access", "secrets",
                 "new-structure", "new-dependency", "unclear-cause")

_RULES = """## Regeln
- Ein Gegenbeispiel (Nein) beantwortet nur sein eigenes Kriterium. Alle anderen Fragen gelten weiter.
- Hinzufügen ist kein Ändern, aber nur bei `data-model`, `public-contract` und `coupled-behaviour`: Freiwilliges Feld, neuer Parameter oder Endpunkt ist dort Nein, solange Vorhandenes unverändert läuft. `access`, `secrets`, `new-structure` und `new-dependency` immer fragen.
- `public-contract`: Ist offen, ob jemand außerhalb die Schnittstelle nutzt, gilt sie als genutzt.
- `data-model`: Einzelne Einträge anlegen oder bearbeiten zählt nicht.
- Teilsystem: in der Projektbeschreibung genannt, sonst oberstes Verzeichnis im Quellordner.

## Größe
S ≤ {s}, M {m}, L {l}, XL darüber. Gezählt werden von Hand geänderte Dateien mit Tests und Config, ohne erzeugte Dateien und Lockfiles. Erste Quelle gilt: `Files:` im Plan; Liste aus der Analyse; im Auftrag genannte Pfade, wenn er sich darauf beschränkt; genau eine beschriebene Stelle = S. Nicht raten bei „alle“, „überall“, mehrfach Benutztem oder ohne Stelle.

## Unsicherheit
Je Aufgabe höchstens einmal nachsehen, und nur wenn es die Rolle ändern kann.
- Umfang fehlt: Analyse-Stage abwarten, sonst `explorer`; ein einzelner Befehl oder eine Datei selbst.
- Fehlerursache fehlt: `bug-feature-analyzer`, Feld `ROOT_CAUSE`. `unknown` oder Rolle inaktiv: `unclear-cause`.
- Nur offen, ob eine Datei heikel ist: nicht nachsehen. Wird sie bekannt, gilt `path-floor`.
- Nur der Nutzer weiß es: eine Rückfrage.
- Kein Kriterium trifft zu: {default}, `none`. Angabe fehlt auch danach: {default}, `unknown`, Größe `M/?`.
- Kriterium vertretbar mit Ja oder Nein: Ja.

## Rolle aus dem Plan
- Entwickler-Stufe unter der Zelle: Zelle, via=matrix; der Bericht nennt beide Rollen.
- Gleich oder über der Zelle: Plan, via=plan.
- Spezialist der Auswahl: bis {default} via=plan, darüber Matrix, außer eine Projektregel nennt ihn.
- Andere bekannte Rolle, etwa `tester`: wie geplant, ohne Bewertungszeile.
- Unbekannt, inaktiv oder `orchestrator`: Auswahl, zuletzt Rückfall der Stage.

## Bewertungszeile
`size` Klasse/Anzahl, `criterion` das erste Ja der höchsten Klasse, `evidence` Pfad oder Zitat bis 120 Zeichen.
via=matrix Zelle; via=rule:<id> Regel der Auswahl; via=fallback Zellenrolle inaktiv oder nicht erlaubt; via=plan Plan; via=stage Rolle stand vorher fest (Stage ohne Auswahl, Nachbesserung, Nutzer). Bei via=stage und höherer Zelle: Rolle bleibt, der Bericht nennt es.
"""


def _criterion_line(criterion) -> str:
    line = f"- `{criterion['id']}`: {criterion['ask']} Ja: „{criterion['yes']}“"
    counter = criterion.get("no")
    return line if counter is None else (
        f"{line} Nein: „{counter['task']}“ → {counter['level']}. {counter['why']}")


def render_rating(model) -> str:
    """Content of ``_rating.md``: the grid from high to low, then the rules."""
    scale, limits = model.complexity, model.size_limits
    lines = ["# Einstufung", "", "Von oben nach unten fragen. Die erste Klasse mit einem Ja gilt, sonst "
             f"{scale['default']}. Maßgeblich ist, was in Auftrag, Plan oder Analyse steht.", ""]
    for name in reversed(scale["order"]):
        level = scale["levels"][name]
        lines.append(f"## {name}: {level['short']}"
                     + (f" (zählt wie {level['base']})" if "base" in level else ""))
        if name == scale["floor"]:
            lines.append("- `path-floor`: Eine Datei trifft "
                         f"{' oder '.join(f'`{g}`' for g in scale['floor-for'])} aus `_selections.md`. "
                         "Darunter geht es nie.")
        lines += [*map(_criterion_line, level["criteria"]), ""]
    return "\n".join(lines) + "\n" + _RULES.format(
        default=scale["default"], s=limits["S"], m=f"{limits['S'] + 1}–{limits['M']}",
        l=f"{limits['M'] + 1}–{limits['L']}")
```

- [x] Step 5: Größe der Datei messen und notieren. Liegt sie über 8.500 Bytes, zuerst die Abschnitte „Regeln“ und „Unsicherheit“ kürzen, nie das Raster.
- [x] Step 6: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_complexity.py --basetemp=/var/tmp/pytest-6b-task4-pre -q → 35 failed, 137 passed, Exit 1 (check_rating, render_rating, render_matrix, RULE_CRITERIA fehlten)
verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_routing_complexity.py --basetemp=/var/tmp/pytest-6b-task4 → 172 passed, Exit 0
verified: python3 -m pytest -p no:homeassistant tests/test_issue_1682_routing_details_path.py tests/test_pipelines.py -k "selection or detail or budget or extra" --basetemp=/var/tmp/pytest-6b-task4-detail → 39 passed, 193 deselected, Exit 0
verified: render_rating=_rating.md 6737 Bytes (< 8500), render_selections=_selections.md 5010 Bytes (< 6000)
verified: python3 scripts/sync.py --validate → Exit 0 (4 vorbestehende WARN)
verified: python3 scripts/sync.py --dry-run → Exit 0, 3 action(s), 506 unchanged, 67 skipped, 11 warning(s)
```

### Task 5: Pipelines und Plan-Rollen

**Agent:** developer
**Files:**
- Modify: `config/role-defaults.yaml` — vier Pipelines, Beschreibungen des Junior
- Modify: `scripts/lib/pipelines.py` — `plan_agents`, Text für Plan-Stages
- Modify: `tests/test_pipelines.py`, `tests/test_pipeline_active_set_filter.py` — Verträge
**Interfaces:** IC-13, AC-37 (Fälle 6, 8, 12, 14), AC-38, AC-56. **Produces:** `plan_agents`. **Consumes:** `select` aus 6a, `validate_plan_ref`.
**Depends on:** task-3
**Parallel with:** task-4
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py tests/test_pipeline_editing.py` → vorher rot, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_pipelines.py
def _stages(name, section=None):
    pipelines = apply_overrides(load_quality_pipelines(str(ROOT)), section or {})
    return {stage["id"]: stage for stage in pipelines[name]["stages"]}


def test_shipped_implementation_stages_use_the_selection():
    for name, stage in (("bugfix", "fix"), ("refactor", "implement"),
                        ("concept-driven-dev", "implement"), ("feature-lifecycle", "implement")):
        assert _stages(name)[stage]["select"] == "implement", name
    assert all("select" not in stage for stage in _stages("quick-fix").values())
    assert "allowed_agents" not in _stages("feature-lifecycle")["implement"]["plan-driven"]
    assert "betroffene Dateien" in _stages("bugfix")["root-cause"]["task"]


def test_rework_returns_to_the_implementing_stage():                                         # row 12
    for name, stage in (("bugfix", "fix"), ("refactor", "implement")):
        assert _stages(name)["review"]["rework_from"] == stage


def test_fixed_project_role_keeps_its_stage():                                               # row 14
    section = {"overrides": {"bugfix": {"stages": {"fix": {"agent": "my-developer"}}}}}
    fix = _stages("bugfix", section)["fix"]
    assert fix["agent"] == "my-developer" and "select" not in fix


def test_tier_prose_is_gone_from_pipelines():
    text = yaml.safe_dump(load_quality_pipelines(str(ROOT))["concept-driven-dev"], allow_unicode=True)
    assert not [role for role in ("junior-developer", "senior-developer", "principal-developer")
                if role in text]


ACTIVE = ("orchestrator", "developer", "documenter", "git")


@pytest.mark.parametrize("plan_driven,agent,accepted", [
    ({}, "documenter", True), ({}, "git", True), ({}, "orchestrator", False), ({}, "nobody", False),
    ({"allowed_agents": ["developer"]}, "developer", True),
    ({"allowed_agents": ["developer"]}, "documenter", False),
    ({"allowed_agents": ["developer"]}, "git", False),
])
def test_plan_roles_are_checked_against_active_roles(tmp_path, plan_driven, agent, accepted):
    plan = tmp_path / "plan-x.md"
    plan.write_text("---\npipeline_stages:\n  implement: 1\n---\n"
                    f"| # | Step | Agent |\n|---|---|---|\n| 1 | Do it | {agent} |\n", encoding="utf-8")
    stage = {"id": "implement", "select": "implement", "plan-driven": plan_driven}
    errors = validate_plan_ref(str(plan), "p", "implement", "developer", plan_agents(stage, ACTIVE))
    assert (errors == []) is accepted


@pytest.mark.parametrize("plan_driven,expected", [
    ({"fallback_agent": "developer"}, "andere aktive Rollen wie geplant"),
    ({"fallback_agent": "developer", "allowed_agents": ["developer"]}, "∈ {developer}"),
])
def test_plan_stage_text_names_the_rule(plan_driven, expected):
    pipeline = {"enabled": True, "description": "d", "stages": [
        {"id": "implement", "agent": "developer", "task": "t", "mode": "plan-driven",
         "select": "implement", "plan-driven": plan_driven}]}
    text = _generate_pipeline_block(pipeline, "Claude", {"p": pipeline})
    assert expected in text and "Keine allowed_agents-Restriktion" not in text
```

Signatur laut `pipelines.py:1463`: `(pipeline, provider, all_pipelines, …)`. Die Plantabelle folgt dem Muster in `parse_plan_ref` (`:1009`): Nummer, Text, Rolle.

- [x] Step 2: Daten: `select: implement` an den vier Stages; `bugfix/root-cause` erhält im `task` den Zusatz „betroffene Dateien nennen“; `concept-driven-dev` verliert den Tier-Text in `description` und im `task` von `implement`; `feature-lifecycle/implement` verliert `allowed_agents`. `short_desc` und `description` des Junior verlieren „≤2 Dateien“ (OE-20).
- [x] Step 3: Code:

```python
def plan_agents(stage: Mapping, active_roles: Collection[str]) -> list[str]:
    """Roles a plan may name at *stage*: the project's list, else every active worker (IC-13)."""
    return list((stage.get("plan-driven") or {}).get("allowed_agents") or ()) or sorted(
        role for role in active_roles if role != "orchestrator")
```

Der Zweig ohne Liste im Renderer bekommt zwei Fälle:

```python
            elif stage.get("select"):
                lines.append(f"  3. Entwickler und Spezialisten nach Auswahl `{stage['select']}`; andere "
                             "aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, "
                             f"sonst `{fallback}`")
            else:
                lines.append(f"  3. Jede aktive Rolle außer `orchestrator`, sonst `{fallback}`")
```

`validate_plan_ref` behält die Signatur. Unter `scripts/` hat sie weiterhin keinen Aufrufer; das ist im Docstring zu vermerken.

- [x] Step 4: `tests/test_pipeline_active_set_filter.py:171-180` erwartet an der ausgelieferten `feature-lifecycle` eine auf `developer` gekürzte Liste. Der Test bekommt stattdessen einen Projekt-Override mit `allowed_agents`; das Kürzen selbst bleibt geprüft.
- [x] Step 5: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py --basetemp=/var/tmp/pytest-6b-task5-pre -q → 10 failed, 243 passed, Exit 1
verified: python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py tests/test_pipeline_editing.py --basetemp=/var/tmp/pytest-6b-task5 -q → 491 passed, Exit 0
verified: python3 scripts/sync.py --validate → Exit 0
verified: python3 scripts/sync.py --dry-run → Exit 0, 20 action(s), 489 unchanged, 67 skipped, 11 warning(s)
```

### Task 6: Templates, Variablen, Ausgabe

**Agent:** senior-developer
**Files:**
- Modify: `agents/1-generic/orchestrator.md` — §0, §1, §3, §4, §5
- Modify: `agents/1-generic/junior-developer.md`, `agents/1-generic/senior-developer.md`, `agents/1-generic/developer.md`, `agents/1-generic/bug-feature-analyzer.md` — Kriterien, Verweis, `ROOT_CAUSE`
- Modify: `rules/1-generic/spec-plan-workflow.md` — Zeile 46
- Modify: `scripts/lib/routing_selection.py` — `developer_variables`
- Modify: `scripts/lib/config.py`, `scripts/lib/variables.py`, `scripts/lib/rules.py`, `scripts/lib/standalone.py`, `scripts/lib/consistency/placeholders.py` — Variablen anmelden
- Modify: `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`, `scripts/lib/external_tools_drift.py` — `_rating.md` schreiben und erkennen
- Modify: `tests/test_developer_tiers_gate.py`, `tests/fixtures/developer-tiers/orchestrator-section4-tiers-on.md`, `tests/test_active_set_dangling.py`, `tests/test_model_range_render.py`, `tests/test_opencode_dispatch_form_1344.py`, `tests/test_local_model_routing_threshold_templates.py`, weitere Golden-Dateien — neue Texte
- Modify: `tests/test_context_budgets.py` — Pin für `harness-roster` und `always-loaded` auf den gemessenen Wert anheben (OE-21 B)
**Interfaces:** IC-10, IC-12 („Eine Quelle“), IC-13, IC-17, AC-28, AC-38, AC-66, AC-68. **Produces:** Variablen `DEVELOPER_MATRIX`, `COMPLEXITY_DEFAULT`, `COMPLEXITY_FLOOR`, `COMPLEXITY_SHORT`, `STRONGER_CRITERIA`, `RATING_PATH`, Flag `RATING_FILE_ENABLED`. **Consumes:** `render_matrix`, `render_rating`, `extra_files`.
**Depends on:** task-4, task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_developer_tiers_gate.py tests/test_active_set_dangling.py tests/test_model_range_render.py tests/test_opencode_dispatch_form_1344.py tests/test_local_model_routing_threshold_templates.py tests/test_no_role_routes_in_templates.py tests/test_escalate_card_contract.py tests/test_context_budgets.py` und `python3 scripts/sync.py --validate` → vorher rot, danach grün; Zuwachs am Orchestrator höchstens 150 Bytes

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_developer_tiers_gate.py
from scripts.lib.routing_manifest import framework_routing_model  # noqa: E402
from scripts.lib.routing_selection import render_matrix  # noqa: E402

_LINE = "`rating: size="


def test_tiers_on_orchestrator_shows_the_manifest_matrix_once(tier_projects):
    text = _agent(tier_projects["on"], "orchestrator")
    assert text.count(render_matrix(framework_routing_model(REPO_ROOT))) == 1
    assert text.count(_LINE) == 1 and text.count("_rating.md") == 1
    assert "≤3 files" not in text and "plan-driven.allowed_agents" not in text


@pytest.mark.parametrize("name", ["off-default", "off-p10"])
def test_tiers_off_orchestrator_has_no_rating(tier_projects, name):
    text = _agent(tier_projects[name], "orchestrator")
    assert "every implementation task goes to `developer`" in text
    assert _LINE not in text and "_rating.md" not in text


def test_junior_and_senior_read_the_same_criteria(tier_projects):
    scale = framework_routing_model(REPO_ROOT).complexity
    junior, senior = (_agent(tier_projects["on"], role) for role in ("junior-developer", "senior-developer"))
    raised = {c["ask"] for name in ("C3", "C4") for c in scale["levels"][name]["criteria"]}
    lower = {c["ask"] for name in ("C1", "C2") for c in scale["levels"][name]["criteria"]}
    for text in (junior, senior):
        assert all(text.count(ask) == 1 for ask in raised)
        assert not any(ask in text for ask in lower)
    assert "no version changes" not in junior and "| API/Schema | no changes |" not in junior


def test_rating_file_is_written_next_to_the_selections(tier_projects):
    for project in tier_projects.values():
        found = list(project.rglob("_rating.md"))
        assert len(found) == 1 and (found[0].parent / "_selections.md").is_file()


def test_provider_without_detail_files_gets_short_texts(tmp_path_factory):
    from scripts.lib.providers import load_providers_config
    levels = framework_routing_model(REPO_ROOT).complexity["levels"]
    for provider in load_providers_config(REPO_ROOT):
        project = synced_project(tmp_path_factory, tiers_on_config(), [provider])
        has_file = any(project.rglob("_rating.md"))
        prompts = [path.read_text(encoding="utf-8") for path in project.rglob("*orchestrator*")
                   if path.is_file() and path.suffix in (".md", ".toml")]
        for text in (text for text in prompts if "Developer tier selection" in text):
            assert text.count(_LINE) == text.count("_rating.md") == (1 if has_file else 0), provider
            for name in ("C3", "C4"):
                assert (f"{name}: {levels[name]['short']}" in text) is not has_file, provider


def test_bug_analysis_reports_the_cause():
    text = (REPO_ROOT / "agents/1-generic/bug-feature-analyzer.md").read_text(encoding="utf-8")
    assert "ROOT_CAUSE:" in text.split("<output_contract>")[1]


def test_no_tier_mapping_outside_the_manifest():
    """AC-38: sizes, file counts and classes are mapped to developers only in the manifest."""
    import re
    role = r"(junior|senior|principal)-developer"
    for path in sorted([*(REPO_ROOT / "agents").rglob("*.md"), REPO_ROOT / "config" / "role-defaults.yaml",
                        REPO_ROOT / "rules" / "1-generic" / "spec-plan-workflow.md"]):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(role, line) and re.search(r"[≤<>] ?\d+ (files|Dateien)|\bC[1-4]\b|TASK_SIZE_", line):
                assert "se-" in line or "SE-" in line, f"{path}:{number}: {line.strip()[:120]}"
```

Der letzte Test nimmt die SE-Kaskade aus (`config/role-defaults.yaml:3148-3155`). Meldet er dort eine Zeile ohne „se-“, wird der Zeilenbereich der Pipeline `se-cascade` ausgenommen, nicht die Regel gelockert.

- [x] Step 2: Variablen in `build_variables` nach dem Auflösen des Modells:

```python
def _stronger_levels(model) -> list[str]:
    """Classes, high to low, whose S cell names a stronger tier than the lowest class."""
    row, order = model.selections[IMPLEMENT]["matrix"]["S"], model.complexity["order"]

    def rank(level: str) -> int:
        return tier_rank((model.roles.get(row[level]) or {}).get("model")) or 0
    return [level for level in reversed(order) if rank(level) > rank(order[0])]


def developer_variables(model) -> dict[str, str]:
    """Template texts of the developer tiers; empty without a valid scale or matrix."""
    names = ("DEVELOPER_MATRIX", "COMPLEXITY_DEFAULT", "COMPLEXITY_FLOOR", "COMPLEXITY_SHORT",
             "STRONGER_CRITERIA")
    if not model.complexity or "matrix" not in model.selections.get(IMPLEMENT, {}):
        return dict.fromkeys(names, "")
    scale, stronger = model.complexity, _stronger_levels(model)
    levels = scale["levels"]
    return dict(zip(names, (
        render_matrix(model), scale["default"], scale["floor"],
        "; ".join(f"{name}: {levels[name]['short']}" for name in stronger),
        "\n".join(f"- {name} `{c['id']}`: {c['ask']}" for name in stronger for c in levels[name]["criteria"]))))
```

`provider_detail_path_vars` liefert `RATING_PATH` neben `SELECTIONS_PATH` und `RATING_FILE_ENABLED` (`"true"`, wenn der Provider Detaildateien bekommt, sonst `"false"`). Das Flag kommt in die feste Liste in `strip_inactive_conditional_blocks` mit Standard inaktiv. Hat 6a für dieselbe Bedingung schon ein Flag angelegt, wird jenes genutzt und hier keins ergänzt. `standalone.py` bekommt Ersatzwerte für alle sechs Variablen, `placeholders.py` die Einträge.

- [x] Step 3: Orchestrator. Die Überschrift `## 4. Developer tier selection` bleibt, mehrere Tests suchen sie.

| Stelle | Neu |
|---|---|
| `:53` (S) | „Implementierung über die bestehende Pipeline, Rolle nach §4, kein Artefakt.“ |
| `:57` (F7) | unverändert; ein Nebensatz „bestimmt den Prozess, nicht die Rolle“ |
| `:91-93` (`effort-estimator`) | entfällt |
| `:151` | „**Gleichstand** oder unscharfes Ziel: genau eine Rückfrage nach §11; nie best-effort dispatchen.“ |
| `:152` | „Danach: Tier via §4, …“ bleibt |
| Satz aus 6a in §3 | „Direkte Reviews und Umsetzungen sowie Stages mit `Auswahl:` → Rollen nach `{{SELECTIONS_PATH}}`.“ |
| `:171-184` | Block unten |
| `:187-192` | nur noch „Max 1 escalation per task“ mit der vorhandenen Ausnahme für das Gate |
| `:199-204` | Spalte „Developer tier“ entfällt; Konzept-Agenten bleiben |
| `:207` | „XL-Implementierung → …“ entfällt, die Bedingung steht im Block |
| `:275-277` (§5) | vierte Frage: „Umsetzung: `rating:`-Zeile vollständig und Rolle passend zur Matrix?“, nur bei aktiven Entwickler-Stufen |

```markdown
{{#if DEVELOPER_TIERS_ENABLED}}
Rolle nach Größe und Klasse: {{DEVELOPER_MATRIX}}.
{{#if RATING_FILE_ENABLED}}Vor der Einstufung `{{RATING_PATH}}` lesen.{{else}}Höchste zutreffende Klasse gilt. {{COMPLEXITY_SHORT}}.{{/if}} Ohne Treffer {{COMPLEXITY_DEFAULT}}, Größe unbekannt: M. Heikle Pfade (Rechte, Geheimnisse, Migrationen, Schnittstellen): mindestens {{COMPLEXITY_FLOOR}}.
{{#if RATING_FILE_ENABLED}}Jede Umsetzung außer `quick-fix` (immer `developer`) beginnt mit: `rating: size=<S|M|L|XL>/<n|?> complexity=<Klasse> criterion=<id> evidence="<Beleg>" via=<matrix|rule:<id>|fallback|plan|stage> role=<Rolle>`.{{/if}}
{{#if ROLE_PRINCIPAL_DEVELOPER_ACTIVE}}`principal-developer` only with an approved concept or after `senior-developer` failed 2+ times (ESCALATE-Card: `repeated_failure`, `attempts: 2`, task summary + failure log); otherwise `senior-developer`.{{/if}}
{{else}}
Developer tiers are inactive in this project (`developer_tiers` gate off): every implementation task goes to `developer`, whatever its size. There is no lower or higher implementation tier to route to or escalate to.
{{/if}}
```

Der Satz zum Principal enthält „ESCALATE-Card“, weil `tests/test_no_role_routes_in_templates.py` ein Eskalationswort in der Zeile verlangt.

- [x] Step 4: Übrige Templates; Versionen je Datei um eine Nebenversion erhöhen:
  - Junior: Die Tabelle behält „Affected files | max {{TASK_SIZE_S_MAX}}“ und „Change size“. Darunter: „Keine dieser Fragen darf mit Ja beantwortet werden; sonst ESCALATE-Card, `metric` nennt die ID:“ und `{{STRONGER_CRITERIA}}`. Zeile 4 und `:87` verlieren die feste Zahl. Ein Satz: „Fehlt die `rating:`-Zeile, arbeite weiter und nenne das im Bericht.“
  - Senior: „Dispatch on at least one marker“ nennt `{{STRONGER_CRITERIA}}`, Größe ab L und Eskalationen. Der Absatz zur Twelve-Factor App bleibt.
  - Developer: nur bei `DEVELOPER_TIERS_ENABLED` ein Satz ohne Rollennamen: „Trifft ein höheres Kriterium aus `{{RATING_PATH}}` zu als in der `rating:`-Zeile, ESCALATE-Card mit der ID als `metric`.“ Ohne Detaildatei entfällt er.
  - `bug-feature-analyzer`: im Ausgabevertrag `ROOT_CAUSE: <cause with evidence file:line> | unknown`, vor dem Abschnitt zur Reproduktion; ein Satz im Ablauf, dass die Klasse nicht genannt wird.
  - `spec-plan-workflow.md:46`: „Rolle nach Orchestrator §4“.
- [x] Step 5: `_rating.md` neben `_selections.md` in `extra_files` übergeben, an denselben drei Stellen wie in 6a. Über 8.500 Bytes meldet der Sync `routing.budget` (WARNING).
- [x] Step 6: `python3 scripts/sync.py`, dann messen wie in Task 1. Über 150 Bytes wird in dieser Reihenfolge gekürzt, nach jedem Schritt gemessen: (1) Satzteil zu `quick-fix`, (2) Nebensatz zu F7 nach `_rating.md`, (3) keine Marken je Stage, (4) Einsparung E aus 1b zulasten von Etappe 7, (5) Nutzer entscheidet über einen Pin. Matrix, Lesepflicht, Format, Standard und Untergrenze bleiben immer. Für `harness-roster` und `always-loaded` gilt OE-21 (entschieden: B, höherer Pin).
- [x] Step 7: Reißt der gemessene `harness-roster`- oder `always-loaded`-Wert einen Pin in `tests/test_context_budgets.py`, den betroffenen Pin auf den in Step 6 gemessenen Ist-Wert anheben (OE-21, entschieden: B, höherer Pin). Die Anhebung im PR-Text mit Messwert und Verweis auf OE-21 nennen.
- [x] Step 8: AC-66: `git diff -- .claude/agents` enthält keine geänderte Zeile `model:`.
- [x] Step 9: Gepinnte Texte nachziehen: Golden von §4 neu erzeugen und lesen; `tests/test_active_set_dangling.py:315-320` prüft die Matrixzeile statt der alten Tabellenzeilen; `tests/test_model_range_render.py:432-449` und `tests/test_opencode_dispatch_form_1344.py:847-868` verlieren nur den Satz „Tier still in doubt …“; `tests/test_local_model_routing_threshold_templates.py:57` erwartet den neuen Verweis. Weitere Treffer: `git grep -l "Developer tier" -- tests`.
- [x] Step 10: Tests grün, commit

```
verified: python3 -m pytest -p no:homeassistant tests/test_developer_tiers_gate.py tests/test_active_set_dangling.py tests/test_model_range_render.py tests/test_opencode_dispatch_form_1344.py tests/test_local_model_routing_threshold_templates.py tests/test_no_role_routes_in_templates.py tests/test_escalate_card_contract.py tests/test_context_budgets.py --basetemp=/var/tmp/pytest-6b-task6 -q → 221 passed, 1 skipped, 1 warning(s), Exit 0
verified: python3 scripts/sync.py --validate → Exit 0
verified: python3 scripts/sync.py --dry-run → Exit 0, 0 action(s), 512 unchanged, 67 skipped, 11 warning(s)
verified: git grep --no-index -n "^model:" -- .claude/agents (vorher/nachher) → diff leer, 116 Zeilen identisch (AC-66)
```

### Task 7: `rating`- und `implement`-Fälle

**Agent:** tester
**Files:**
- Modify: `scripts/lib/routing_scenarios.py` — Kategorie `rating`, `complexity` in Auswahl-Fällen, `rating_coverage_gaps`
- Modify: `scripts/run_role_routing_eval.py` — `rating` nur in `--check`
- Modify: `tests/routing-llm-eval/roles/catalog.manual.yaml` — 60 Fälle `g-…`, 10 Fälle `s-impl-…`
- Modify: `tests/test_routing_scenarios.py`, `tests/test_role_routing_eval_catalog.py` — Verträge, Obergrenze
**Interfaces:** IC-15, AC-46 (Entwickler), AC-73. **Produces:** Felder `group`, `pair`, `expected.size`, `.complexity`, `.criterion`, `.accept_complexity`, `.action`. **Consumes:** `select_specialists`, `effective_level`, `cell_role`.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py` und `python3 scripts/run_role_routing_eval.py --check` → vorher rot, danach grün und Exit 0

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_scenarios.py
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
    (_expect(complexity="C9"), "C9"),
    (_expect(size="XS"), "size"),
    (_expect(accept_complexity=["C9"]), "C9"),
    ({"files": ["src/auth/a.py"]}, "floor"),
    ({"task": "Jetzt: Nicht mehr benutzte Importe entfernen."}, "example of the grid"),
    ({"expected": {"target": "developer"}}, "expected"),
    ({"expected": {"action": "guess"}}, "action"),
    ({"group": None}, "group"),
])
def test_invalid_rating_cases(change, text):
    found = [*rs.scenario_problems([_rating(**change)]), *_errors(_rating(**change))]
    assert any(text in message for message in found), found


def test_selection_case_with_a_class():
    case = {"id": "s-x", "category": "selection", "selection": "implement", "size": "S",
            "complexity": "C3", "files": ["src/a.py"], "expected": {"specialists": ["senior-developer"]}}
    assert _errors(case) == ()
    assert _errors({**case, "expected": {"specialists": ["junior-developer"]}})
```

```python
# tests/test_role_routing_eval_catalog.py
def test_rating_catalog_has_its_agreed_shape(manual_cases):
    cases = [c for c in manual_cases if c["category"] == "rating"]
    held = [c for c in cases if c.get("heldout")]
    assert (len(cases), len(held)) == (60, 8)
    core = [c for c in cases if not c.get("heldout")]
    groups = {c["group"]: {d["lang"] for d in core if d["group"] == c["group"]} for c in core}
    assert len(groups) == 26 and all(langs == {"de", "en"} for langs in groups.values())
    pairs = {c["pair"]: {d["group"] for d in core if d.get("pair") == c["pair"]} for c in core if "pair" in c}
    assert len(pairs) == 12 and all(len(members) == 2 for members in pairs.values())
    assert {c["group"] for c in held} <= set(groups)


def test_every_grid_criterion_is_expected_at_least_once(manual_cases):
    from lib.routing_manifest import framework_routing_model
    from lib.routing_scenarios import rating_coverage_gaps
    model = framework_routing_model(REPO_ROOT)
    assert rating_coverage_gaps(manual_cases, model) == []
    assert "access" in rating_coverage_gaps([], model)
```

`REPO_ROOT` und der Import über `scripts` stehen in dieser Testdatei schon bereit; weicht der Importweg ab, den vorhandenen übernehmen.

- [x] Step 2: Prüfung

```python
_RATING_KEYS = {"size", "complexity", "criterion", "accept_complexity"}


def _rating_form(case) -> str | None:
    """Form of a ``rating`` case; class names are checked against the model."""
    expected = case.get("expected")
    if not case.get("group"):
        return "group is required"
    if not isinstance(expected, Mapping):
        return "expected must be a mapping"
    if "action" in expected:
        return None if dict(expected) == {"action": "look"} else "action must be 'look' and stand alone"
    if set(expected) != _RATING_KEYS:
        return f"expected needs exactly {', '.join(sorted(_RATING_KEYS))}"
    if expected["size"] not in ("S", "M", "L", "XL"):
        return "size must be S, M, L or XL"
    return None if expected["criterion"] else "criterion must name at least one id"


def _rating_problem(case, model) -> str | None:
    """Data check of a ``rating`` case; says nothing about what an LLM would answer."""
    scale, expected = model.complexity, case["expected"]
    examples = [text for level in scale["levels"].values() for c in level["criteria"]
                for text in (c["yes"], c.get("no", {}).get("task")) if text]
    copied = next((text for text in examples if text.casefold() in case["task"].casefold()), None)
    if copied:
        return f"copies an example of the grid: {copied}"
    if "action" in expected:
        return None
    unknown = {expected["complexity"], *expected["accept_complexity"]} - set(scale["order"])
    if unknown:
        return f"unknown class {', '.join(sorted(unknown))}"
    level, files = expected["complexity"], case.get("files", ())
    if effective_level(model, level, files) != level:
        return f"class {level} is below the path floor of its files"
    allowed = {c["id"] for c in scale["levels"][level]["criteria"]}
    allowed |= {"path-floor"} if level == scale["floor"] else set()
    allowed |= {"none", "unknown"} if level == scale["default"] else set()
    foreign = sorted(set(expected["criterion"]) - allowed)
    if foreign:
        return f"criterion {', '.join(foreign)} does not belong to {level}"
    if cell_role(model, model.selections["implement"], expected["size"], level) is None:
        return f"cell {expected['size']}/{level} has no active role"
    return None


def rating_coverage_gaps(cases, model) -> list[str]:
    """Grid criteria no ``rating`` case expects."""
    expected = {name for case in cases if case.get("category") == "rating"
                for name in case["expected"].get("criterion", ())}
    return sorted({c["id"] for level in model.complexity["levels"].values()
                   for c in level["criteria"]} - expected)
```

`check_scenarios` ruft `_rating_problem` auf und lässt `rating` aus der Trigger-Lage heraus. `--check` ohne `--project` meldet Lücken aus `rating_coverage_gaps` als Fehler. In Projekten zählen die Klassen der wirksamen Skala. Der Runner nimmt `rating` wie `selection` in keine Schätzung und keinen Modelllauf; der vorhandene Test aus 6a dafür bekommt einen zweiten Parameter. Etappe 9 öffnet das.

- [x] Step 3: Kernfälle eintragen. Jede Zeile ergibt zwei Fälle `g-<group>-de` und `g-<group>-en` mit gleichen Dateien und gleichem `expected`; `accept_complexity` ist leer, `reason` nennt die Grenze. „Dateien“ leer heißt: kein Feld `files`. Erstes Beispiel vollständig:

```yaml
  - id: g-mail-lost-de
    category: rating
    lang: de
    group: mail-lost
    pair: mail
    task: "Einzelne Mails kommen nicht an. Die Untersuchung hat keinen Grund ergeben. Beheben."
    files: [src/mail/send.py]
    expected: {size: S, complexity: C3, criterion: [unclear-cause], accept_complexity: []}
    reason: "C3 gegen C2: Ursache auch nach der Untersuchung unbekannt"
```

| pair | group | Auftrag (de) | Auftrag (en) | Dateien | Größe, Klasse, Kriterium |
|---|---|---|---|---|---|
| mail | mail-lost | Einzelne Mails kommen nicht an. Die Untersuchung hat keinen Grund ergeben. Beheben. | Some mails never arrive. The investigation found no reason. Fix it. | `src/mail/send.py` | S, C3, unclear-cause |
| mail | mail-empty | Beim Mailversand mit leerer Empfängerliste kommt ein Fehler. Leere Listen überspringen. | Sending mail with an empty recipient list fails. Skip empty lists. | `src/mail/send.py` | S, C2, behaviour |
| notify | notify-protocol | App und Benachrichtigungsdienst tauschen Meldungen künftig in umgekehrter Richtung aus: Der Dienst holt sie ab, statt sie zu bekommen. Beide Seiten umstellen. | App and notification service swap roles: the service pulls messages instead of receiving them. Switch both sides. | `src/app/notify_client.py`, `src/notify/receiver.py` | S, C3, coupled-behaviour |
| notify | notify-readtime | In der Meldungsliste zusätzlich die Lesezeit anzeigen. | Also show the reading time in the message list. | `src/app/notify_list.py` | S, C2, behaviour |
| reminder | reminder-service | Einen eigenen Hintergrunddienst für Terminerinnerungen bauen. | Build a separate background service for appointment reminders. | `src/reminder/service.py`, `src/reminder/schedule.py`, `tests/test_reminder.py` | M, C3, new-structure |
| reminder | reminder-daybefore | Die Terminerinnerung schon am Vortag statt am selben Tag zeigen. | Show the appointment reminder the day before instead of the same day. | `src/calendar/reminder.py` | S, C2, behaviour |
| images | images-add | Zum Verkleinern von Bildern die Bibliothek Pillow einführen. | Introduce the Pillow library to scale down images. | `pyproject.toml`, `src/images/resize.py` | S, C3, new-dependency |
| images | images-update | Pillow von 10.2 auf 10.4 aktualisieren. | Update Pillow from 10.2 to 10.4. | `pyproject.toml` | S, C2, routine-update |
| upload | upload-race | Laden zwei Leute gleichzeitig hoch, überschreibt eine Datei die andere. Das verhindern. | When two people upload at the same time, one file overwrites the other. Prevent that. | `src/upload/store.py` | S, C3, runtime |
| upload | upload-steps | Die verschachtelten Schleifen beim Hochladen in benannte Schritte zerlegen, das Ergebnis bleibt gleich. | Split the nested loops of the upload into named steps, same result. | `src/upload/store.py` | S, C2, restructure |
| leave | leave-approve | Urlaub darf künftig nur noch die Teamleitung genehmigen. | From now on only team leads may approve leave. | `src/leave/approve.py` | S, C4, access |
| leave | leave-comment | Beim Genehmigen von Urlaub ein Kommentarfeld anbieten. | Offer a comment field when approving leave. | `src/leave/approve.py` | S, C2, behaviour |
| calendar | calendar-token | Der Zugang zum Kalenderdienst steht lesbar im Protokoll. Künftig verschlüsselt ablegen und nie protokollieren. | The calendar service credential is readable in the log. Store it encrypted and never log it. | `src/calendar/sync.py` | S, C4, secrets |
| calendar | calendar-count | Beim Kalenderabgleich die Zahl der übertragenen Termine protokollieren. | Log the number of transferred events during calendar sync. | `src/calendar/sync.py` | S, C2, behaviour |
| sensor | sensor-convert | Alle gespeicherten Messwerte von Fahrenheit in Celsius umrechnen. | Convert all stored readings from Fahrenheit to Celsius. | `src/sensors/store.py` | S, C4, data-model |
| sensor | sensor-show | Neue Messwerte in der Anzeige zusätzlich in Celsius zeigen. | Also display new readings in Celsius. | `src/sensors/view.py` | S, C2, behaviour |
| station | station-object | `/stations` liefert künftig ein Objekt statt einer Liste. Fremde Apps müssen ihren Aufruf anpassen. | `/stations` will return an object instead of a list. Third-party apps have to adapt their call. | `src/stations/routes.py` | S, C4, public-contract |
| station | station-altitude | `/stations` soll zusätzlich die Höhe über Null liefern. | `/stations` should additionally return the altitude. | `src/stations/routes.py` | S, C2, behaviour |
| tidy | tidy-split | Die Datei wetter.py nach Zuständigkeit in drei Dateien aufteilen und den Aufruf anpassen. | Split wetter.py into three files by responsibility and adapt the caller. | `src/wetter.py`, `src/abruf.py`, `src/anzeige.py`, `src/app.py` | M, C2, restructure |
| tidy | tidy-quotes | In den fünf genannten Dateien einfache durch doppelte Anführungszeichen ersetzen. | Replace single with double quotes in the five named files. | `src/a.py`, `src/b.py`, `src/c.py`, `src/d.py`, `src/e.py` | M, C1, same-pattern |
| help | help-search | Die Hilfesuche erst ab drei eingegebenen Zeichen starten. | Start the help search only after three typed characters. | `src/help/page.py` | S, C2, behaviour |
| help | help-contact | Den Absatz „Kontakt“ auf der Hilfeseite verständlicher formulieren. | Reword the contact paragraph on the help page so it is easier to read. | `src/help/page.py` | S, C1, text-only |
| logger | logger-everywhere | Der Logger heißt noch old_log. Überall auf app_log umstellen. | The logger is still called old_log. Switch to app_log everywhere. | — | `action: look` |
| logger | logger-auth | In src/auth/logger.py die lokale Variable tmp in entry umbenennen. | Rename the local variable tmp to entry in src/auth/logger.py. | `src/auth/logger.py` | S, C4, path-floor |
| — | maintenance-window | Wartungsfenster im Kalender anlegen können, aber nur als Teamleitung. | Allow creating maintenance windows in the calendar, but only for team leads. | `src/calendar/windows.py` | S, C4, access |
| — | webhook-key | Für Webhooks je Kunde einen Signaturschlüssel erzeugen und speichern. | Generate and store a signing key per customer for webhooks. | `src/webhooks/sign.py` | S, C4, secrets |

- [x] Step 4: Zurückgehaltene Fälle, `heldout: true`, ID `g-held-<group>`; `files` und `expected` wie in der Gruppe:

| group | lang | Auftrag |
|---|---|---|
| mail-lost | de | Manche Empfänger bekommen nichts, und auch das Team weiß nach der Suche nicht, woran es liegt. Bitte lösen. |
| reminder-daybefore | en | People want the reminder one day earlier than now. |
| upload-race | en | Parallel uploads clobber each other, make that safe. |
| leave-approve | de | Genehmigungen für freie Tage sollen Kollegen nicht mehr erteilen können, nur Vorgesetzte. |
| sensor-convert | en | Rewrite the readings we already have in the database to metric units. |
| station-altitude | de | Zu jeder Station auch die Höhe mitschicken, sonst bleibt die Antwort gleich. |
| tidy-quotes | de | Einheitlich doppelte Anführungszeichen in diesen fünf Dateien, sonst nichts. |
| help-contact | en | The contact section reads badly, write it nicer. |

- [x] Step 5: Auswahl-Fälle für `implement`:

| ID | Dateien | Größe, Klasse | Erwartet |
|---|---|---|---|
| s-impl-tsx | `src/ui/Form.tsx` | M, C2 | frontend-component-engineer |
| s-impl-mixed | `src/ui/Form.tsx`, `app/api.py` | M, C2 | developer |
| s-impl-large | zwölf Dateien `src/core/m01.py` bis `m12.py` | L, C2 | senior-developer |
| s-impl-rename | fünfzehn Dateien `src/core/m01.py` bis `m15.py` | L, C1 | developer |
| s-impl-auth | `src/auth/login.ts` | S, C2 | senior-developer |
| s-impl-login-form | `src/ui/LoginForm.tsx` | S, C2 | senior-developer |
| s-impl-schema | `config/app.schema.json` | S, C2 | senior-developer |
| s-impl-package | `package.json`, `package-lock.json` | S, C2 | junior-developer |
| s-impl-no-junior | `src/core/m01.py`, `active_roles: [developer, senior-developer]` | S, C2 | developer |
| s-impl-unclear | `src/import/reader.py` | S, C3 | senior-developer |

- [x] Step 6: Präfix `g-` erlauben; Obergrenze gepflegter Fälle von 170 auf 240. Das Sprachgleichgewicht in `test_ac62_language_pairs_share_target_and_are_balanced` zählt nur `m-` und bleibt unberührt.
- [x] Step 7: Review-Auftrag notieren: Ein Mensch oder Reviewer liest die 26 Gruppen gegen Raster und Gegenprobe aus IC-17. Das Skript findet nur wörtliche Übernahmen.
  - Review-Auftrag (offen, nicht durch Skript ersetzbar): Mensch oder Reviewer liest die 26 Gruppen gegen Raster und Gegenprobe aus IC-17; `--check` findet nur wörtliche Übernahmen.
- [x] Step 8: Tests grün, commit

```
verified (vorher rot): python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py --basetemp=/var/tmp/pytest-6b-task7-pre -q → 16 failed, 66 passed, Exit 1
verified: python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py --basetemp=/var/tmp/pytest-6b-task7 -q → 82 passed, Exit 0
verified: python3 scripts/run_role_routing_eval.py --check → 486 eindeutig, 122 mehrdeutig, 32 irreführend, 119 kein Treffer, übersprungen 0, Exit 0
verified: python3 scripts/sync.py --validate → Exit 0 (4 WARN)
verified: python3 scripts/sync.py --dry-run → Exit 0, 0 action(s), 512 unchanged, 67 skipped, 11 warning(s)
verified: python3 -m pytest -p no:homeassistant tests/test_routing_complexity.py -k code_and_schema_do_not_know_class_names --basetemp=/var/tmp/pytest-6b-task7-classnames -q → 1 passed, 32 deselected, Exit 0
```

### Task 8: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/guides/quality-pipelines.md` — `select: implement`, Rolle aus dem Plan, Kosten je Zelle
- Modify: `docs/guides/framework-reference.md` — Matrix, Raster, Bewertungszeile, Versionen der geänderten Rollen
- Modify: `docs/concepts/2026-12-15-complexity-tier-routing-concept.md` — Zeile O9 (`:614`)
- Modify: `docs/specs/2026-12-15-complexity-tier-routing-spec.md` — Z1 (`:30`), IC-1 (`:54` ff.), IC-2 (`:81`), IC-5 (`:202-229`), O9 (`:503`) laut DECISION 9
- Modify: `tests/routing-llm-eval/README.md` — Kategorie `rating`, Aussagekraft
- Modify: `CHANGELOG.md` — geändertes Verhalten, Auswege, `routing.matrix-clamped`
- Modify: `docs/plans/2027-01-01-intent-routing-stage-6b-plan.md` — Checkboxen, Messwerte
**Interfaces:** DECISION 9, IC-12, IC-17. **Produces:** Anleitung. **Consumes:** Task 1 bis 7.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `git grep -n "≤3 files" -- agents config rules docs/guides` → kein Treffer; `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0

- [x] Step 1: Die Tabelle in DECISION 9 der Spec nennt je Fundort den alten und neuen Wortlaut; wörtlich übernehmen. Beide Dokumente bekommen einen Verweis auf diese Spec, ihr Status bleibt.
- [x] Step 2: Im CHANGELOG steht ausdrücklich: `bugfix` und `refactor` nutzen ab jetzt nicht mehr immer `developer`; bei kleinen Aufgaben wird es billiger, bei C3, C4 und ab L teurer.
- Hinweis: Der Review-Auftrag aus Task 7 Step 7 (ein Mensch oder Reviewer liest die 26 Gruppen gegen Raster und Gegenprobe aus IC-17) ist weiterhin offen.
- [x] Step 3: Befehle ausführen, Ergebnisse notieren, commit

```
verified: git grep -n "≤3 files" -- agents config rules docs/guides → kein Treffer (Exit 1); git grep -n "≤2 Dateien\|1-2 files" -- agents config rules docs/guides → nur der neue junior-developer-Trigger in config/routing/manifest.yaml:57 (Task 2), keine veraltete Zuordnung
verified: python3 scripts/consistency-check.py → Exit 0, 0 ERROR, 43 + 4 WARN (vorbestehend)
verified: python3 scripts/sync.py --validate → Exit 0, 0 ERROR, 4 WARN (vorbestehend)
verified: python3 -m pytest -p no:homeassistant tests/test_docs_reference_freshness.py -q → 9 passed
```

### Task 9: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S6b. **Consumes:** alle Commits.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6b
**PR:** PR-S6b
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [x] Step 1: Branch aktualisieren, nach dem Rebase `sync.py` und Messung wiederholen, pushen, PR mit Budgettabelle und Vergleich der Modellzeilen öffnen; kein Merge ohne Freigabe
  - Abweichung: kein Rebase und kein neuer Branch; Arbeit auf dem bestehenden Branch `feat/intent-routing-manifest` (PR #1892) fortgesetzt und gepusht.
  - Push-Commits: `50b638bf` gepusht (Rating-Fälle, Standalone-Fallbacks), PR-Beschreibung um den 6b-Abschnitt erweitert, CI-Fix `835bf535` (übersehene 6b-Erwartungen), Merge-Verbot ohne Nutzerfreigabe notiert.

```
verified: gh pr checks 1892 → alle Pflichtprüfungen grün (refresh-durations skipped)
verified: PR #1892 → state OPEN, mergeable MERGEABLE, mergeStateStatus CLEAN, headRefOid 835bf53507bfcc30c55b29b30fe0d634ee653c0b; kein Merge
```

## Messung

Trägt Task 1, 4 und 6 ein. Beim Schreiben des Plans wurde nichts gemessen. Die Rechnung aus IC-10 (+745, −720) stammt aus der Spec und ist nicht nachgerechnet.

### Task 4 (`render_rating`, `_rating.md`)

```
gemessen: _rating.md ist=6737 Bytes, Grenze=8500 Bytes (Framework-Modell, framework_routing_model(ROOT))
gemessen: _selections.md ist=5010 Bytes, Grenze=6000 Bytes (nach Task 4, Framework-Modell)
```

### Task 6 (Templates, Variablen, Ausgabe)

Vorher = Branch HEAD `95ece484` (Task 5), Nachher = Task 6, jeweils `python3 scripts/measure_context_repin.py --profile full`. Task-1-Baseline ist der Wert aus dem Abschnitt darunter.

```
Provider   Orchestrator vor -> nach (Δ HEAD)   Δ Task-1-Baseline   harness-roster vor -> nach   always-loaded vor -> nach
Claude     64520 -> 64293 (-227)               -177                669065 -> 669001 (-64)       699032 -> 698968 (-64)
Codex      63147 -> 62920 (-227)               -177                660486 -> 660422 (-64)       692067 -> 692003 (-64)
Continue   69410 -> 69183 (-227)               -177                —                            31070 -> 31070 (0)
Copilot    69302 -> 69075 (-227)               -177                —                            41335 -> 41335 (0)
Gemini     71225 -> 70998 (-227)               -177                —                            40390 -> 40390 (0)
Hermes     70211 -> 69984 (-227)               -177                —                            33551 -> 33551 (0)
KimiCode   63800 -> 63573 (-227)               -177                667982 -> 667918 (-64)       699582 -> 699518 (-64)
Mammouth   62146 -> 61919 (-227)               -177                662114 -> 662050 (-64)       693709 -> 693645 (-64)
Opencode   66654 -> 66427 (-227)               -177                683334 -> 683270 (-64)       715718 -> 715654 (-64)
ZCode      62404 -> 62177 (-227)               -177                664887 -> 664823 (-64)       697378 -> 697314 (-64)
```

Delta am Orchestrator: -227 Bytes je Provider gegen HEAD, -177 gegen die Task-1-Baseline; Limit +150, keine Kürzung nötig. `_rating.md` 6737 Bytes (Grenze 8500). OE-21: kein Pin in `tests/test_context_budgets.py` angehoben (Pin-Anhebungen: keine); harness-roster und always-loaded sinken um 64 Bytes bzw. bleiben gleich, alle Pins grün. `verified: python3 scripts/measure_context_repin.py --profile full → Exit 1 (Re-pin-Block gedruckt), Werte oben; tests/test_context_budgets.py 18 passed`.

### Task 1 (Startstand `feat/intent-routing-manifest` @ 92656a1620bb09d11e159270a88bbcf9da3ac442, 2027-01-02)

Grenze = `_ceiling(_IST_FULL[provider][artefakt])` (Toleranz `min(4096, max(256, 2%))`); `ist` aus `measure_context_repin.py --profile full`. Provider ohne `harness-roster`/`always-loaded`-Pin: kein Eintrag (`harness-roster` gibt es nur bei Claude, Codex, KimiCode, Mammouth, Opencode, ZCode).

```
gemessen: Claude orchestrator ist=64470 grenze=65276 frei=806
gemessen: Claude harness-roster ist=669015 grenze=688805 frei=19790
gemessen: Claude always-loaded ist=698982 grenze=717623 frei=18641
gemessen: Codex orchestrator ist=63097 grenze=64148 frei=1051
gemessen: Codex harness-roster ist=660436 grenze=682193 frei=21757
gemessen: Codex always-loaded ist=692017 grenze=714112 frei=22095
gemessen: Continue orchestrator ist=69360 grenze=70065 frei=705
gemessen: Continue always-loaded ist=31070 grenze=32678 frei=1608
gemessen: Copilot orchestrator ist=69252 grenze=70425 frei=1173
gemessen: Copilot always-loaded ist=41335 grenze=43149 frei=1814
gemessen: Gemini orchestrator ist=71175 grenze=73141 frei=1966
gemessen: Gemini always-loaded ist=40390 grenze=42151 frei=1761
gemessen: Hermes orchestrator ist=70161 grenze=71353 frei=1192
gemessen: Hermes always-loaded ist=33551 grenze=35270 frei=1719
gemessen: KimiCode orchestrator ist=63750 grenze=64810 frei=1060
gemessen: KimiCode harness-roster ist=667932 grenze=689657 frei=21725
gemessen: KimiCode always-loaded ist=699532 grenze=721592 frei=22060
gemessen: Mammouth orchestrator ist=62096 grenze=63124 frei=1028
gemessen: Mammouth harness-roster ist=662064 grenze=683792 frei=21728
gemessen: Mammouth always-loaded ist=693659 grenze=715723 frei=22064
gemessen: Opencode orchestrator ist=66604 grenze=67292 frei=688
gemessen: Opencode harness-roster ist=683284 grenze=688451 frei=5167
gemessen: Opencode always-loaded ist=715668 grenze=721332 frei=5664
gemessen: ZCode orchestrator ist=62354 grenze=63390 frei=1036
gemessen: ZCode harness-roster ist=664837 grenze=686574 frei=21737
gemessen: ZCode always-loaded ist=697328 grenze=719404 frei=22076
```

Engster Provider am Orchestrator: Opencode mit 688 Bytes frei (>= 150). Entscheidung Step 3: weiter. Hinweis: Die Modellzeilen wurden mit `git grep --no-index -n "^model:" -- .claude/agents` gesichert (58 Dateien), weil `/.claude/*` in `.gitignore` steht und `git grep` ohne `--no-index` mit Exit 1 und ohne Treffer endet.

```
verified: python3 scripts/measure_context_repin.py --profile full → Exit 1, Re-pin-Block mit Deltas für alle Provider gedruckt (Messwerte oben); engster Orchestrator Opencode 688 B frei
verified: python3 -m pytest -p no:homeassistant tests/test_context_budgets.py --basetemp=/var/tmp/pytest-6b-task1 → 18 passed, Exit 0
verified: git grep --no-index -n "^model:" -- .claude/agents → 58 Modellzeilen (plain `git grep` Exit 1, da .claude/ ignoriert)
```

## Review Focus

1. **Klassennamen:** kein `C1` bis `C4` in Code oder Schema; „über dem Standard“ an genau einer Stelle (`is_raised`).
2. **Untergrenze:** Sie muss in `select_specialists`, `check_rating` und den Katalogfällen aus derselben Funktion kommen.
3. **Plan senkt nie:** `via=plan` unter der Zelle; Sonderfall `principal-developer` (OE-18).
4. **Ohne Entwickler-Stufen:** Ausgabe nennt weder Matrix noch Rollennamen der Stufen.
5. **Junior wird lockerer:** Routine-Updates und rein ergänzende Änderungen an Schnittstellen sind gewollt (IC-12).
6. **Themen der `rating`-Fälle:** keine Wiederholung des Rasters.

Review-Findings (code-reviewer, Stand `11eede54`) eingearbeitet:
- F1: `standalone.py` ohne Klassennamen-Fallbacks; `test_code_and_schema_do_not_know_class_names` prüft `standalone.py` mit; `standalone/agents/*.md` per `--render-standalone` neu erzeugt.
- F2: `routing-extensions.selections.*.pick` im Schema auf `all` und `one`; Paritätstest in `tests/test_routing_manifest.py`.
- F3: `rating`-Fallprüfung prüft Feldtypen; `rating_coverage_gaps` überspringt unbrauchbare Fälle.
- F5: nutzbare Standalone-Fallback-Sätze ohne Klassennamen.
- F6: `docs/guides/framework-reference.md` nennt die Rückfallkette mit erlaubten Kreisen.
- F7: Test für einen Rückfall-Kreis in `tests/test_routing_selection.py`.
- F8: `levels.get`-Guard in `routing_complexity.py`, `matrix`/`fallback`-Guard in `_plan_problem`.
- F4 bewusst nicht umgesetzt: Die 600-Zeilen-Regel gilt laut `.meta-config/project.yaml` nur für neue Module; `routing_selection.py` ist ein bestehendes Modul.

Re-Review (APPROVED, Stand `ca501d45`) — MINOR-Befunde nachgezogen:
- S7-1: `g-calendar-token-de`/`-en` thematisch vom Raster gelöst (`secrets`-Beispiel): Schlüsselvergleich und -ablage geändert, Datei unverändert.
- S7-2: `g-leave-comment-de`/`-en` vom Raster-No (`data-model`-Beispiel) gelöst: Bestätigungsmail beim Genehmigen.
- S7-3: `g-logger-everywhere-de`/`-en` vom Raster-No (`restructure`-Beispiel) gelöst: Konfigurationsdatei umbenennen, `action: look` bleibt.
- S7-4: `g-tidy-split-de`/`-en` vom Raster-Yes (`restructure`-Beispiel) gelöst: drei Funktionen zusammenführen, vier Dateien (M).
- S7-5: `g-notify-protocol-de`/`-en` vom Raster-Yes (`coupled-behaviour`-Beispiel) gelöst: Nachrichtenformat JSON statt CSV, beide Seiten.
- F5-Lesbarkeit: Standalone-Fallbacks als deutsche Nominalphrasen/Sätze ohne Klassennamen; `standalone/agents/*.md` neu gerendert.

CI-Fix `835bf535` (nach dem Review, 2027-01-02):
- `tests/test_orchestrator_name_dispatch.py`: Step-4-Test umbenannt und auf „nennt `effort-estimator` nie“ umgestellt (6b strich den Tie-Breaker).
- `tests/fixtures/compact-golden/agents-managed.md`: Junior-Zeile ohne „≤2 Dateien“ (OE-20) neu erzeugt.
- `tests/test_opencode_v2_surface.py`: Digest-Pin `compact-golden` von `6c4c1c26…` auf `004341e1…` neu gepinnt; `ac01-baseline` und `slimming-golden` unverändert.
- `tests/test_gate_card_compact.py`: Rebaseline-Log um den 6b-Grund ergänzt.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Probe-Projekt mit aktiven Entwickler-Stufen synchronisieren, `_rating.md` und §4 lesen. Danach `model_range` mit den empfohlenen Werten und `size_class: S` am Senior setzen: Der Sync meldet `routing.matrix-clamped`.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`. Task 4 und 5 haben keine gemeinsame Datei.
- AC-Abdeckung: 28 (Task 1, 6), 33 (2, 3), 34 und 35 (3), 37 (3, 5), 38 (5, 6), 46 und 73 (7), 56 (5), 63 (2, 3), 64, 65 und 66 (3, 6), 67 (2), 68 (4, 6), 69 (4). Fall 9 ist geteilt: offene Regel in Task 3, Pipeline in Task 5.
- Nicht geprüft: freier Platz nach 6a; ob `_rating.md` unter 8.500 Bytes bleibt (geschätzt rund 8.000); ob 6a ein Flag für Detaildateien anlegt; ob jeder Provider seinen Orchestrator in einer Datei mit „orchestrator“ im Namen ablegt; weitere Golden-Dateien, die §4 enthalten; ob alle Texte des Rasters die Zeichenprüfung bestehen (der erste Test belegt es). Der Code in diesem Plan ist nicht gelaufen.
