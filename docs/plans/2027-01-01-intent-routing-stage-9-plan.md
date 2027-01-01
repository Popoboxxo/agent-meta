---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Etappe 9 (Simulation mit Modell) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
> **Knappe Fassung:** Kernverhalten mit Test- und Umsetzungscode; weitere Testfälle stehen je Task als Liste.
**Goal:** Der Nutzer lässt auf ausdrücklichen Start ein echtes Modell über die Szenarien routen oder einstufen, sieht Treffer, Verwechslungen und Stabilität und vergleicht zwei Läufe ehrlich.

**Architecture:** `scripts/lib/routing_simulation.py` enthält Auswahl, Export, Bewertung und Vergleich als reine Funktionen. Der Runner `scripts/run_role_routing_eval.py` bekommt `--export`, `--score`, `--scope`, `--estimate-hash`, `--max-calls`, `--run-dir`. Die Admin-UI startet denselben Runner als eigenen Prozess; es gibt keinen zweiten Modellweg.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Bash-Wrapper, Vanilla-JS. Tests rufen nur ein Ersatzprogramm auf, nie ein Modell.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-15, Stufe 9)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Export, Modelllauf mit Freigabe, Bewertung, Vergleich, UI |
| Hängt ab von | 5 (Szenarien), 6b (`rating`), 8a (Ansicht „Simulation“); nach 7 zählt der Katalog 87 erzeugte Fälle mehr |
| PR #1885 | keine gemeinsame Funktion |
| Issues | – |
| AC | 47, 48, 49, 50, 51 (Wrapper), 52, 74, 28, 33 |
| Budget (IC-10) | 0 Bytes |
| Risiko | mittel: Kosten und hängende Prozesse. Schutz: Freigabe mit Hash, Obergrenze, Abbruch der Prozessgruppe |
| Aufwand | L, rund 14 Dateien, etwa 10 bis 14 Agentenläufe, 8 Tasks |
| Rückweg | Git-Revert; Läufe liegen nur unter `.tmp/routing-sim/` |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- **Kein Modellaufruf in dieser Etappe**, auch nicht zum Ausprobieren. Ein echter Lauf braucht den Nutzer: Schätzung, dann „ja“.
- Ohne Kennung der Schätzung und „ja“ startet nichts. Kein Workflow unter `.github/workflows/` ruft den Runner ohne `--check` auf.
- Höchstens 300 Aufrufe je Lauf; mehr nur in der Konsole mit `--max-calls`.
- Ein ungültiges Ergebnis zählt als falsch und wird nie wiederholt.
- Nur eigene Prozesse beenden.
- Kein Vergleich mit einem Providernamen; neue Logik nicht in den Runner (schon 1262 Zeilen); neue Module unter 600 Zeilen.
- Nach jeder Änderung am Inline-Skript: `python3 tests/test_ui_security_csp_1593_1594.py --fix`.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_simulation.py` | Umfang, Export, Bewertung, Vergleich | 1, 2 |
| Modify `tests/routing-llm-eval/provider-claude.sh`, `provider-opencode.sh` | `--`, eigener Prompt, Aufräumen | 3 |
| Create `tests/routing-llm-eval/output-contract-rating.md` | Antwortform für `rating` | 1 |
| Modify `scripts/run_role_routing_eval.py` | neue Schalter, Hash, Prozessgruppe | 4 |
| Create `scripts/lib/routing_sim_runs.py` | Läufe der UI: Start, Stand, Abbruch | 5 |
| Modify `scripts/lib/admin_routing.py`, `docs/ui/admin-routing.js` | Endpunkte, Ansicht | 5, 6 |
| Create `tests/test_routing_simulation.py`, `tests/test_routing_sim_runs.py` | Verträge | 1 bis 6 |
| Modify `tests/test_error_handling_1593_b2_eval.py`, `tests/test_eval_baseline_schema.py`, `tests/test_tmp_sink_pin_policy.py`, `tests/routing-llm-eval/README.md` | `--approval yes` braucht jetzt den Hash | 4 |
| Create `docs/guides/routing-simulation.md`; Modify `docs/INDEX.md`, `docs/api/cli-reference.md`, `CHANGELOG.md` | Doku | 7 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `scripts/run_role_routing_eval.py`: `load_catalog` `:132`, `parse_prediction` `:158`, `compute_case_outcomes` `:216`, `estimate_for` `:696`, `call_provider` `:831` (argv `:868`, `subprocess.run` `:870`: ein Zeitablauf beendet nur die Shell, nicht ihre Kinder), `run_class` `:890`, `build_parser` `:966`, `run_with_approval` **ohne Hash** `:1161`. `scripts/lib/eval_gate.py`: `mcnemar_exact` `:88`, `estimate_cost` `:148`, `estimate_hash` `:208` (Hash über das ganze Dict), `run_with_approval` `:269` mit `approved_estimate_hash`. `provider-opencode.sh:109-124`: beendet jeden `opencode`-Prozess, der während des Laufs neu erschien, auch fremde. `provider-claude.sh:98-101`: Text ohne `--`. Testaufrufe mit `--approval yes`: `tests/test_error_handling_1593_b2_eval.py:154`, `tests/test_eval_baseline_schema.py:352,386`, `tests/test_tmp_sink_pin_policy.py:206`, `README.md:68`.

## Interfaces

**Konsumiert:** `load_scenarios`, `PROJECT_FILE` (5); `compute_metrics(..., active_targets=)`, `compute_case_outcomes` mit `accept` und `forbidden` (5); `check_rating`, `cell_role`, `RoutingModel.complexity` (6b); `mcnemar_exact`, `estimate_hash`, `run_with_approval` (vorhanden); `RoutingRoutes`, `createRoutingViews` (8a).

**Produziert:**

```python
# scripts/lib/routing_simulation.py
SCOPES = ("core", "rating", "maintained", "project")
MAX_CALLS = 300
def select_cases(maintained, project, scope: str) -> list[dict]: ...
def request_text(case: Mapping) -> str: ...
def router_prompt(agent_text: str, contract: str, extra: Sequence[str] = ()) -> str: ...
def export_run(directory: Path, cases, prompt: str, *, catalog_hash: str, seed: int) -> dict: ...
def load_answers(directory: Path) -> tuple[dict, dict[str, dict[int, Any]]]: ...   # key, Fall -> Lauf -> Antwort
def score_targets(cases, answers, *, active_targets=None) -> dict: ...
def score_ratings(cases, answers, model) -> dict: ...
def compare_runs(before: Mapping, after: Mapping) -> dict: ...

# scripts/lib/routing_sim_runs.py
class SimRuns:
    def estimate(self, request: Mapping) -> dict: ...
    def start(self, request: Mapping) -> dict: ...
    def status(self, run_id: str) -> dict: ...
    def abort(self, run_id: str) -> dict: ...
```

| Schalter oder Endpunkt | Bedeutung |
|---|---|
| `--scope core\|rating\|maintained\|project\|all` | Umfang; `all` ist der heutige volle Katalog und bleibt Standard des vorhandenen Aufrufs |
| `--export <dir>`, `--score <dir>` | ohne Modellaufruf |
| `--estimate-hash <hash>`, `--max-calls <n>`, `--run-dir <dir>` | Freigabe, Obergrenze, Ablage von `answers.jsonl` und `result.json` |
| `POST /api/routing/sim-runs` | `{provider, model, scope, repeats, estimate_hash, approval}`; andere Schlüssel 400; ohne Hash nur die Schätzung; mit Hash und `"ja"` Start; falscher Hash 409; über 300 Aufrufe 400; ohne eingerichtetes Token 403 |
| `GET` / `DELETE /api/routing/sim-runs/<id>` | Stand und Ergebnis / Abbruch |

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-37 | `--approval yes` startet heute ohne Hash (`run_role_routing_eval.py:1161`); AC-48 verbietet das. Vier Testaufrufe und die README nutzen es | A: sofort verlangen, Aufrufe anpassen. B: Übergangsfrist | **A**: betrifft Kosten; kein Workflow nutzt den Aufruf | 9 | nein |
| OE-38 | IC-15 führt Läufe über Wrapper als `isolation: process`; laut Spec ungeprüft, ob `claude -p` im Wegwerf-Ordner nutzerweite Anweisungen lädt | A: bis zum Beleg `convention` schreiben. B: `process` annehmen | **A**: ein falsches Etikett macht Vergleiche wertlos; der Beleg braucht einen Lauf des Nutzers | 9 | nein |
| OE-39 | `provider-opencode.sh` beendet fremde, gleichzeitig gestartete `opencode`-Prozesse | A: nur Prozesse mit der eigenen Markierung in der Umgebung beenden, dazu die Prozessgruppe. B: nur die Gruppe | **A**: `opencode serve` löst sich laut Kommentar ab und verlässt die Gruppe womöglich. Liest `/proc`, also nur Linux; sonst bleibt es bei der Gruppe | 9 | nein |
| OE-40 | IC-15 exportiert `files` als eigenes Feld, der Wrapper nimmt aber nur einen Text | A: Dateien als Liste an den Text hängen. B: Dateien im Wrapper-Weg weglassen | **A**: sonst misst `rating` ohne Pfade, also ohne Untergrenze | 9 | nein |
| OE-41 | IC-15 rechnet mit rund 122 gepflegten Fällen. Nach 5 bis 7 sind es mehr; dazu kommen 87 erzeugte `rx-`-Fälle | A: Zahl nie fest, Schätzung zählt den Katalog; `maintained` ohne `rating`, `selection` und erzeugte. B: Obergrenze anheben | **A**: über 300 Aufrufe lehnt die UI ab, die Konsole hat `--max-calls` | 9 | nein |
| OE-42 | Die Prüfung „erzeugte Dateien aktuell“ dauert und hält die Sync-Sperre | A: Runner vergleicht nur den frisch gerenderten Routing-Block mit der Datei und warnt. B: voller Abgleich | **A**: genau dieser Text ist der Prüfling | 9 | nein |
| OE-43 | Die Spec nennt `baseline/` als Ziel „im vorhandenen Format“; der Runner schreibt es heute nach jedem Lauf | A: mit `--run-dir` nur dorthin, Baseline nur ohne diesen Schalter. B: immer beides | **A**: eine Baseline entsteht nur absichtlich | 9 | nein |

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1, 3"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 4"] --> W4["Welle 4: Task 5"] --> W5["Welle 5: Task 6"] --> W6["Welle 6: Task 7"] --> W7["Welle 7: Task 8"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-3 | task-1 ↔ task-3 | — | 2 |
| 2 | task-2 | — | — | 1 |
| 3 | task-4 | — | — | 1 |
| 4 | task-5 | — | — | 1 |
| 5 | task-6 | — | — | 1 |
| 6 | task-7 | — | — | 1 |
| 7 | task-8 | — | — | 1 |

Task 1 bis 4 können neben 8b laufen. Task 5 und 6 ändern `scripts/lib/admin_routing.py` und `docs/ui/admin-routing.js`, die auch 8b ändert; sie beginnen nach dessen Merge.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P9 | PR-S9, Branch `feat/intent-routing-simulation` | task-1 bis task-8 | alle `Verification:` grün beobachtet; kein Modellaufruf; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Umfang und Export | senior-developer | P9 | — | task-3 | — | `feat: export routing scenarios for a simulation` |
| 2 | Bewertung und Vergleich | senior-developer | P9 | task-1 | — | — | `feat: score and compare routing simulations` |
| 3 | Wrapper | developer | P9 | — | task-1 | — | `fix(eval): treat prompts as text and clean up own processes` |
| 4 | Runner und Freigabe | senior-developer | P9 | task-2, task-3 | — | — | `feat: bind routing eval runs to an approved estimate` |
| 5 | Endpunkte | senior-developer | P9 | task-4 | — | — | `feat: start routing simulations through the admin api` |
| 6 | UI | developer | P9 | task-5 | — | — | `feat: run and compare routing simulations in the admin ui` |
| 7 | Doku | documenter | P9 | task-6 | — | — | `docs: add the routing simulation guide` |
| 8 | Push und PR | git | P9 | task-7 | — | — | — |

### Task 1: Umfang und Export

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_simulation.py` — Umfang, Text, Export
- Create: `tests/routing-llm-eval/output-contract-rating.md` — Antwortform für `rating`
- Create: `tests/test_routing_simulation.py` — Verträge
**Interfaces:** IC-15 („Export“), AC-47, AC-50, OE-40, OE-41. **Produces:** `select_cases`, `request_text`, `router_prompt`, `export_run`, `load_answers`. **Consumes:** Fallformat aus 5 und 6b.
**Depends on:** —
**Parallel with:** task-3
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_simulation.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
"""Export, scoring and comparison of routing simulations (IC-15)."""
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import routing_simulation as sim  # noqa: E402


def _case(case_id, target="developer", **more):
    return {"id": case_id, "task": f"Aufgabe {case_id}", "expected": {"target": target}, **more}


CASES = [_case("m-core-a-de", core=True), _case("m-b"), _case("m-held-a", heldout=True),
         _case("g-mail-de", category="rating", core=True, files=["src/a.py"],
               expected={"size": "S", "complexity": "C2", "criterion": ["feature"]}),
         _case("s-x", category="selection")]


@pytest.mark.parametrize("scope,ids", [
    ("core", ["m-core-a-de"]), ("maintained", ["m-core-a-de", "m-b", "m-held-a"]),
    ("rating", ["g-mail-de"]), ("project", ["x-1"])])
def test_scope(scope, ids):
    assert [case["id"] for case in sim.select_cases(CASES, [_case("x-1")], scope)] == ids


def test_router_sees_neither_answers_nor_case_ids(tmp_path):                              # AC-47
    prompt = sim.router_prompt("---\nname: x\n---\nRegeln", "Antworte als JSON.")
    sim.export_run(tmp_path, CASES[:3], prompt, catalog_hash="h", seed=7)
    router = tmp_path / "router"
    assert (router / "prompt.md").read_text(encoding="utf-8").startswith("Regeln")
    requests = [json.loads(line) for line in (router / "requests.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {entry["id"] for entry in requests} == {"r-001", "r-002", "r-003"}
    assert all(set(entry) <= {"id", "task", "files"} for entry in requests)
    visible = "".join(path.read_text(encoding="utf-8") for path in router.iterdir())
    assert not any(word in visible for word in ("m-core", "m-held", "expected", "heldout"))
    key = json.loads((tmp_path / "key.json").read_text(encoding="utf-8"))
    assert set(key["cases"].values()) == {"m-core-a-de", "m-b", "m-held-a"}


def test_answers_are_matched_and_never_repeated(tmp_path):                                # AC-50
    sim.export_run(tmp_path, CASES[:2], "P", catalog_hash="h", seed=7)
    key = json.loads((tmp_path / "key.json").read_text(encoding="utf-8"))
    neutral = {case: name for name, case in key["cases"].items()}
    (tmp_path / "answers.jsonl").write_text("\n".join([
        json.dumps({"id": neutral["m-b"], "repeat": 1, "target": "tester", "tier_escalation": False}),
        json.dumps({"id": neutral["m-b"], "repeat": 1, "target": "developer"}), "no json",
        json.dumps({"id": "r-999", "repeat": 1, "target": "x"})]), encoding="utf-8")
    _key, answers = sim.load_answers(tmp_path)
    assert answers["m-b"][1]["target"] == "tester" and answers["m-core-a-de"] == {}


def test_files_are_part_of_the_request_text():                                            # OE-40
    assert sim.request_text(CASES[3]).endswith("- src/a.py")
```

Weitere Fälle: Reihenfolge ist gemischt und bei gleichem `seed` gleich; `export_run` überschreibt keinen Ordner mit Antworten; der Prompt des Projekts kommt aus dessen erzeugter Orchestrator-Datei.

- [ ] Step 2: Umsetzen

```python
"""Routing simulations: what the router gets to see and how answers are scored (IC-15)."""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

SCOPES = ("core", "rating", "maintained", "project")
MAX_CALLS = 300
RULE_CATEGORIES = ("rating", "selection")       # answered by a script, not by a target


def select_cases(maintained: Sequence[Mapping], project: Sequence[Mapping], scope: str) -> list[dict]:
    if scope not in SCOPES:
        raise ValueError(f"unknown scope {scope!r}; allowed: " + ", ".join(SCOPES))
    if scope == "rating":
        return [dict(case) for case in maintained if case.get("category") == "rating"]
    pool = [case for case in (project if scope == "project" else maintained)
            if case.get("category") not in RULE_CATEGORIES]
    return [dict(case) for case in pool if scope != "core" or case.get("core")]


def request_text(case: Mapping) -> str:
    """Task text plus its file list; a wrapper takes only one text."""
    files = case.get("files") or ()
    return str(case["task"]) + ("\n\nBetroffene Dateien:\n" + "\n".join(f"- {name}" for name in files) if files else "")


def router_prompt(agent_text: str, contract: str, extra: Sequence[str] = ()) -> str:
    """Generated orchestrator text without frontmatter, extra files, then the answer format."""
    if agent_text.startswith("---\n"):
        agent_text = agent_text.split("\n---\n", 1)[1]
    return "\n\n".join(part.strip() for part in (agent_text, *extra, contract)) + "\n"


def export_run(directory: Path, cases: Sequence[Mapping], prompt: str, *, catalog_hash: str, seed: int) -> dict:
    """Write ``router/`` (all the router may read) and ``key.json`` (the solution)."""
    if (directory / "answers.jsonl").exists():
        raise ValueError(f"{directory} already holds answers")
    order = list(cases)
    random.Random(seed).shuffle(order)  # noqa: S311 - order only, no secret
    names = {f"r-{index:03d}": case for index, case in enumerate(order, 1)}
    router = directory / "router"
    router.mkdir(parents=True, exist_ok=True)
    (router / "prompt.md").write_text(prompt, encoding="utf-8")
    (router / "requests.jsonl").write_text("".join(json.dumps(
        {"id": name, "task": case["task"], **({"files": list(case["files"])} if case.get("files") else {})},
        ensure_ascii=False) + "\n" for name, case in names.items()), encoding="utf-8")
    key = {"cases": {name: case["id"] for name, case in names.items()}, "catalog_hash": catalog_hash,
           "prompt_hash": hashlib.sha256(prompt.encode("utf-8")).hexdigest(), "batched": True}
    (directory / "key.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    return key


def load_answers(directory: Path) -> tuple[dict, dict[str, dict[int, Any]]]:
    """Answers by case and repeat. The first answer counts; broken lines stay unanswered."""
    key = json.loads((directory / "key.json").read_text(encoding="utf-8"))
    answers: dict[str, dict[int, Any]] = {case: {} for case in key["cases"].values()}
    for line in (directory / "answers.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
            case, repeat = key["cases"][entry["id"]], int(entry.get("repeat", 1))
        except (ValueError, KeyError, TypeError):
            continue
        answers[case].setdefault(repeat, entry)
    return key, answers
```

- [ ] Step 3: `output-contract-rating.md` verlangt genau ein JSON `{"rating": "rating: size=…"}` mit der Zeile aus §4 oder `{"rating": "look: <was fehlt>"}`. Für `rating` gehen `_rating.md` und `_selections.md` als `extra` in den Prompt.
- [ ] Step 4: Tests grün, commit

### Task 2: Bewertung und Vergleich

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/routing_simulation.py` — `score_targets`, `score_ratings`, `compare_runs`
- Modify: `tests/test_routing_simulation.py` — feste Antworten, feste Werte
**Interfaces:** IC-15 („Bewertung“), AC-49, AC-74. **Produces:** drei Funktionen. **Consumes:** `mcnemar_exact`, `check_rating`, `cell_role`.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_simulation.py` → vorher `AttributeError`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
def _answers(**by_case):
    return {case.replace("_", "-"): {index: None if target is None else {"target": target}
                                     for index, target in enumerate(targets, 1)}
            for case, targets in by_case.items()}


def test_fixed_answers_give_fixed_numbers():                                              # AC-49
    cases = [_case("a"), _case("b", expected={"target": "git", "accept": ["release"], "not": ["tester"]}), _case("c")]
    result = sim.score_targets(cases, _answers(
        a=["developer"] * 3, b=["release", "tester", "release"], c=["git", "git", None]))
    assert (result["answers"], result["hits"], result["forbidden"], result["invalid"]) == (9, 5, 1, 1)
    assert result["stability"] == {"stable right": 1, "changing": 1, "stable wrong": 1}
    assert result["confusion"] == [["developer", "git", 2], ["git", "tester", 1]]
    assert result["verdicts"] == {"a": True, "b": True, "c": False}


def _run(verdicts, **more):
    return {"catalog_hash": "h", "provider": "p", "model": "m", "isolation": "convention",
            "batched": False, "repeats": 3, "scope": "core", "verdicts": verdicts, **more}


def test_six_equal_changes_are_needed_for_a_difference():                                 # AC-49
    names = [str(index) for index in range(24)]
    before = _run({name: False for name in names})
    assert sim.compare_runs(before, _run({n: int(n) < 5 for n in names}))["proven"] is False
    assert sim.compare_runs(before, _run({n: int(n) < 6 for n in names}))["proven"] is True


@pytest.mark.parametrize("change", [{"model": "x"}, {"isolation": "process"}, {"batched": True}, {"catalog_hash": "x"},
                                    {"repeats": 1}, {"scope": "rating"}])
def test_different_conditions_are_not_compared(change):                                   # AC-49
    with pytest.raises(ValueError, match=next(iter(change))):
        sim.compare_runs(_run({"a": True}), _run({"a": True}, **change))


def _rating(size="S/1", level="C2", criterion="feature", role="developer"):
    return {"rating": f'rating: size={size} complexity={level} criterion={criterion} evidence="x" via=matrix role={role}'}


def test_every_rating_metric(monkeypatch):                                                # AC-74
    from types import SimpleNamespace

    model = SimpleNamespace(complexity={"order": ["C1", "C2", "C3", "C4"]}, selections={"implement": {}})
    cells = {"C1": "junior-developer", "C2": "developer", "C3": "developer", "C4": "senior-developer"}
    monkeypatch.setattr(sim, "cell_role", lambda _model, _entry, _size, level: cells[level])
    monkeypatch.setattr(sim, "check_rating", lambda *_args, **_kw: [])
    expected = {"size": "S", "complexity": "C3", "criterion": ["feature"]}
    cases = [{"id": name, "group": "g", "task": "t", "expected": expected} for name in "abcd"] + [
        {"id": "e", "group": "h", "task": "t", "expected": {"action": "look"}}]
    result = sim.score_ratings(cases, {
        "a": {1: _rating(level="C3")}, "b": {1: _rating(level="C2")}, "c": {1: _rating(level="C1")},
        "d": {1: {"rating": "look: Datei"}}, "e": {1: _rating(level="C2")}}, model)
    assert result["exact"] == 1 and result["size"] == 3
    assert (result["off_by_one"], result["off_by_more"]) == (1, 1)
    assert (result["too_low"], result["too_low_weaker_role"]) == (2, 1)
    assert result["other_class_same_role"] == 1
    assert result["look"] == {"right": 0, "needless": 1, "guessed": 1}
    assert result["confusion"] == [["C3", "C1", 1], ["C3", "C2", 1]]
```

Weitere Fälle: gerade Zahl der Wiederholungen → Vergleich abgelehnt; erzeugte Fälle stehen getrennt und nicht in der Hauptzahl; Ziel im Projekt inaktiv → ausgelassen, nicht falsch; `accept_complexity` zählt als genau; Formfehler aus `check_rating`; Stabilität über `group`.

- [ ] Step 2: Umsetzen

```python
from .eval_gate import mcnemar_exact
from .routing_complexity import cell_role, check_rating

_SAME = ("catalog_hash", "provider", "model", "isolation", "batched", "scope", "repeats")


def _stability(verdicts: Sequence[bool]) -> str:
    return "stable right" if all(verdicts) else "changing" if any(verdicts) else "stable wrong"


def _pairs(confusion: Counter) -> list[list]:
    return [[*pair, count] for pair, count in sorted(confusion.items())]


def score_targets(cases, answers, *, active_targets=None) -> dict:
    """Numbers for target answers. Missing or broken answers are wrong."""
    hits = forbidden = invalid = total = 0
    confusion, stability, verdicts, skipped = Counter(), Counter(), {}, []
    for case in cases:
        expected = case["expected"]
        if active_targets is not None and expected["target"] not in {*active_targets, "ASK"}:
            skipped.append(case["id"])
            continue
        allowed = {expected["target"], *(expected.get("accept") or ())}
        given = [(answer or {}).get("target") for _repeat, answer in sorted(answers.get(case["id"], {}).items())]
        given = given or [None]
        right = [target in allowed for target in given]
        total, hits = total + len(given), hits + sum(right)
        invalid += sum(target is None for target in given)
        forbidden += sum(target in (expected.get("not") or ()) for target in given)
        confusion.update((expected["target"], target) for target, ok in zip(given, right) if target and not ok)
        stability[_stability(right)] += 1
        verdicts[case["id"]] = sum(right) * 2 > len(right)
    return {"answers": total, "hits": hits, "forbidden": forbidden, "invalid": invalid, "skipped": skipped,
            "confusion": _pairs(confusion), "stability": dict(stability), "verdicts": verdicts}


def _rated(answer: Any) -> tuple[str | None, str | None, str]:
    """``(size, level, text)``; ``look`` and broken lines have no level."""
    text = str((answer or {}).get("rating") or "")
    fields = dict(part.split("=", 1) for part in text.split() if "=" in part)
    return fields.get("size", "").split("/")[0] or None, fields.get("complexity"), text


def score_ratings(cases, answers, model) -> dict:
    """Numbers for rating lines; "too low" stands apart because it costs quality."""
    order = model.complexity["order"]
    implement = model.selections["implement"]
    count, confusion, look, stability = Counter(), Counter(), Counter(right=0, needless=0, guessed=0), Counter()
    groups, verdicts, form = defaultdict(set), {}, []
    for case in cases:
        expected, rights = case["expected"], []
        for _repeat, answer in sorted(answers.get(case["id"], {1: None}).items()) or [(1, None)]:
            size, level, text = _rated(answer)
            looked = text.startswith("look:")
            count["answers"] += 1
            if expected.get("action") == "look":
                look["right" if looked else "guessed"] += 1
                rights.append(looked)
                continue
            if looked:
                look["needless"] += 1
                rights.append(False)
                continue
            problems = check_rating(model, text, files=case.get("files") or ())
            if problems or level not in order:
                form.append([case["id"], "; ".join(problems) or "unknown class"])
                rights.append(False)
                continue
            groups[case.get("group")].add(level)
            right = level in {expected["complexity"], *(expected.get("accept_complexity") or ())}
            rights.append(right)
            count["exact"] += right
            count["size"] += size == expected["size"]
            if right:
                continue
            distance = order.index(level) - order.index(expected["complexity"])
            weaker = cell_role(model, implement, expected["size"], level) != cell_role(
                model, implement, expected["size"], expected["complexity"])
            count["off_by_one" if abs(distance) == 1 else "off_by_more"] += 1
            count["other_class_same_role"] += not weaker
            count["too_low"] += distance < 0
            count["too_low_weaker_role"] += distance < 0 and weaker
            confusion[(expected["complexity"], level)] += 1
        stability[_stability(rights)] += 1
        verdicts[case["id"]] = sum(rights) * 2 > len(rights)
    names = ("answers", "exact", "size", "off_by_one", "off_by_more", "too_low", "too_low_weaker_role",
             "other_class_same_role")
    return {**{name: int(count[name]) for name in names}, "look": dict(look), "confusion": _pairs(confusion),
            "form_errors": form, "stability": dict(stability), "verdicts": verdicts,
            "groups_with_one_class": sum(len(levels) == 1 for levels in groups.values())}


def compare_runs(before: Mapping, after: Mapping) -> dict:
    """Paired comparison on majority verdicts; refuses unequal conditions."""
    different = [name for name in _SAME if before.get(name) != after.get(name)]
    if different:
        raise ValueError("not comparable, different: " + ", ".join(different))
    if before["repeats"] % 2 == 0:
        raise ValueError("not comparable: an even number of repeats has no majority")
    old, new = before["verdicts"], after["verdicts"]
    shared = sorted(set(old) & set(new))
    better = [case for case in shared if new[case] and not old[case]]
    worse = [case for case in shared if old[case] and not new[case]]
    p_value = mcnemar_exact(len(better), len(worse))
    return {"better": better, "worse": worse, "p_value": p_value, "proven": p_value < 0.05}
```

`catalog_hash` ist der Hash über Text und Erwartung der gelaufenen Fälle; er ändert sich nicht, wenn nur das Routing geändert wird, sonst wäre kein Vorher-Nachher-Vergleich möglich. Der Prompt-Hash steht daneben im Ergebnis. Rückgabetyp von `mcnemar_exact` vor dem Umsetzen prüfen.

- [ ] Step 3: Tests grün, commit

### Task 3: Wrapper

**Agent:** developer
**Files:**
- Modify: `tests/routing-llm-eval/provider-claude.sh` — `--`, `EVAL_PROMPT_FILE`, Abbruch
- Modify: `tests/routing-llm-eval/provider-opencode.sh` — dasselbe, Aufräumen nur eigener Prozesse
- Modify: `tests/test_agent_eval_framework.py` — Ersatzprogramm
**Interfaces:** IC-15 („Sicherheit“), AC-51, AC-52, OE-39. **Produces:** Aufrufform `<wrapper> --agent <rolle> -- <text>`. **Consumes:** —
**Depends on:** —
**Parallel with:** task-1
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_agent_eval_framework.py` → vorher scheitert der neue Test, weil `--agent=git` die Rolle ändert, danach grün

- [ ] Step 1: Test schreiben (rot)

```python
@pytest.mark.parametrize("wrapper,program", [("provider-claude.sh", "claude"), ("provider-opencode.sh", "opencode")])
def test_text_after_the_separator_is_never_an_option(tmp_path, wrapper, program):         # AC-51
    fake, log = tmp_path / program, tmp_path / "argv"
    fake.write_text(f'#!/bin/bash\nprintf "%s\\0" "$@" > "{log}"\n', encoding="utf-8")
    fake.chmod(0o755)
    prompt = tmp_path / "prompt.md"
    prompt.write_text("---\nmode: subagent\n---\nEigener Prompt\n", encoding="utf-8")
    done = subprocess.run(
        ["bash", str(EVAL_DIR / wrapper), "--agent", "orchestrator", "--", "--agent=git"],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "EVAL_PROMPT_FILE": str(prompt)},
        capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    argv = log.read_text(encoding="utf-8").split("\0")
    assert argv[argv.index("--") + 1] == "--agent=git"
    assert "git" not in argv
```

Weitere Fälle: ein gleichzeitig laufender fremder Prozess namens `opencode` überlebt; nach `SIGTERM` an den Wrapper läuft kein eigener mehr.

- [ ] Step 2: Beide Wrapper

```bash
    --)
      PROMPT="${2:-}"     # everything after -- is text, never an option
      break
      ;;
```

```bash
SRC_AGENT="${EVAL_PROMPT_FILE:-$REPO_ROOT/.claude/agents/${ROLE}.md}"   # opencode: .opencode/agents
```

`claude -p … -- "$PROMPT"` und `opencode run … --dir "$RUN_DIR" -- "$PROMPT"`: erst die Optionen, dann `--`, dann der Text. Ob beide Programme `--` so verstehen, ist nicht geprüft; `claude --help` und `opencode run --help` nachsehen (kein Modellaufruf). Versteht eines es nicht, geht der Text über die Standardeingabe.

- [ ] Step 3: Aufräumen in `provider-opencode.sh` statt des Vergleichs der Prozess-IDs

```bash
export AGENT_META_EVAL_RUN="$RUN_DIR"     # inherited by every process this run starts
cleanup() {
  local pid
  for pid in $(pgrep -x opencode 2>/dev/null || true); do
    # Only our own: `opencode serve` detaches, so the process group is not enough.
    if tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | grep -qxF "AGENT_META_EVAL_RUN=$RUN_DIR"; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  rm -rf "$RUN_DIR"
}
trap cleanup EXIT
trap 'exit 143' TERM INT
```

- [ ] Step 4: Tests grün, commit

### Task 4: Runner und Freigabe

**Agent:** senior-developer
**Files:**
- Modify: `scripts/run_role_routing_eval.py` — Schalter, Hash, Obergrenze, Prozessgruppe, Ablage
- Modify: `tests/test_routing_simulation.py` — Ablauf mit Ersatz-Wrapper
- Modify: `tests/test_error_handling_1593_b2_eval.py`, `tests/test_eval_baseline_schema.py`, `tests/test_tmp_sink_pin_policy.py`, `tests/routing-llm-eval/README.md` — Hash beim Aufruf
**Interfaces:** IC-15 (Kosten und Freigabe), AC-48, AC-50, AC-52, AC-74, OE-37, OE-38, OE-42, OE-43. **Produces:** neue Schalter; `result.json`. **Consumes:** Task 1 bis 3, `eval_gate`.
**Depends on:** task-2, task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_simulation.py tests/test_error_handling_1593_b2_eval.py tests/test_eval_baseline_schema.py tests/test_tmp_sink_pin_policy.py tests/test_role_routing_eval_catalog.py` → vorher startet `--approval yes` ohne Hash, danach grün

- [ ] Step 1: Tests schreiben (rot). `fake_eval` ist ein Ordner mit `provider-fake.sh`, das jeden Aufruf in eine Datei schreibt und `{"target": "developer", "tier_escalation": false}` ausgibt.

```python
def _main(fake_eval, *extra):
    return runner.main(["--model-class", "x=fake/m", "--scope", "core", "--non-interactive",
                        "--run-dir", str(fake_eval / "run"), *extra], eval_dir=fake_eval)


def test_no_call_without_the_hash_of_the_estimate(fake_eval, capsys):                     # AC-48
    for extra in ((), ("--approval", "yes"), ("--approval", "ja", "--estimate-hash", "0" * 64)):
        assert _main(fake_eval, *extra) == 2
    assert not (fake_eval / "calls").exists()
    assert _main(fake_eval, "--estimate-only") == 0
    found = re.search(r"\b[0-9a-f]{64}\b", capsys.readouterr().out).group()
    assert _main(fake_eval, "--approval", "ja", "--estimate-hash", found) == 0
    assert len((fake_eval / "calls").read_text(encoding="utf-8").splitlines()) == 72
    result = json.loads((fake_eval / "run" / "result.json").read_text(encoding="utf-8"))
    assert result["isolation"] == "convention" and result["batched"] is False and result["repeats"] == 3


def test_more_than_300_calls_need_an_explicit_limit(fake_eval):
    assert _main(fake_eval, "--repeat", "15", "--estimate-only") == 2
    assert _main(fake_eval, "--repeat", "15", "--estimate-only", "--max-calls", "400") == 0


def test_timeout_ends_the_whole_process_group(tmp_path):                                  # AC-52
    (tmp_path / "provider-slow.sh").write_text(
        f"#!/bin/bash\nsleep 60 &\necho $! > {tmp_path}/pid\nwait\n", encoding="utf-8")
    with pytest.raises(subprocess.TimeoutExpired):
        runner.call_provider("slow", "m", "x", REPO_ROOT / "README.md", 1.0, tmp_path, env=dict(os.environ))
    pid = int((tmp_path / "pid").read_text())
    for _ in range(50):
        stat = Path(f"/proc/{pid}/stat")
        if not stat.exists() or stat.read_text().split()[2] == "Z":
            return
        time.sleep(0.1)
    pytest.fail("child survived")


def test_no_workflow_runs_the_eval():                                                     # AC-48
    for path in (REPO_ROOT / ".github" / "workflows").glob("*.y*ml"):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert "run_role_routing_eval.py" not in line or "--check" in line, path
```

Weitere Fälle: interaktive Frage im selben Prozess braucht keinen Hash; `--export` und `--score` starten keinen Wrapper; `--scope rating` verlangt dieselbe Freigabe; `--project` nutzt eigene Fälle und den Prompt des Projekts; Lauf ohne `--run-dir` schreibt die Baseline wie heute; veralteter Orchestrator-Text ergibt eine Warnung.

- [ ] Step 2: Aufruf in eigener Prozessgruppe

```python
    argv = [shell, script.name, "--agent", "orchestrator", "--", prompt]
    try:
        proc = subprocess.Popen(argv, cwd=str(eval_dir), env=child_env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                start_new_session=os.name == "posix")
    except OSError as exc:
        raise ProviderError("cannot start provider '{}': {}".format(provider, exc))
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    finally:
        if proc.poll() is None:
            _stop_group(proc)
```

```python
def _stop_group(proc: subprocess.Popen) -> None:
    """End the wrapper and everything it started: first politely, so its trap can clean up."""
    for name in ("SIGTERM", "SIGKILL"):
        try:
            if os.name == "posix":
                os.killpg(proc.pid, getattr(signal, name))
            else:
                proc.terminate()
            proc.wait(timeout=5)
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue
```

Nach dem regulären Ende des Wrappers schickt `_stop_group` nichts. `main` setzt `signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))`; `SystemExit` läuft durch das `finally`, ein Abbruch räumt also auf. Tests, die `subprocess.run` ersetzen (`tests/test_eval_baseline_schema.py:400-428`), stellen auf `Popen` um und erwarten `--` vor dem Text.

- [ ] Step 3: Freigabe

```python
    estimate.update(scope=args.scope, catalog_hash=corpus_hash, prompt_hash=prompt_hash)   # part of the hash
    limit = args.max_calls or sim.MAX_CALLS
    if estimate["calls"] > limit:
        print("error: {} calls exceed the limit of {}; pass --max-calls to allow more".format(
            estimate["calls"], limit), file=sys.stderr)
        return 2
```

`--max-calls` gilt nur mit `--scope core|rating|maintained|project`; `all` behält das heutige Verhalten, zeigt aber dieselbe Schätzung. Wer über `--approval` zustimmt, braucht `--estimate-hash`; fehlt er, gilt `awaiting-approval`, Exit 2, mit der Kennung in der Meldung. Die interaktive Frage übergibt den Hash der eben gezeigten Schätzung selbst. `run_with_approval(..., approved_estimate_hash=...)`. Die Schätzung nennt zusätzlich: „Zählt auf dein Plan-Kontingent, sofern die CLI mit einem Plan angemeldet ist.“ Für `rating` kommt die Länge von `_rating.md` und `_selections.md`, geteilt durch vier, zu `task_tokens_per_case`.

- [ ] Step 4: Ablauf mit `--run-dir`: `export_run`, je Aufruf eine Zeile in `answers.jsonl` (sofort geschrieben, das ist der Fortschritt), danach `result.json` mit `provider`, `model`, `isolation`, `batched: false`, `scope`, `repeats`, `catalog_hash`, `prompt_hash`, Zeit und den Werten aus Task 2. Der Prompt geht über `EVAL_PROMPT_FILE`, die Antwortform über `EVAL_OUTPUT_CONTRACT`. `--score <dir>` schreibt dasselbe aus fremden Antworten mit `isolation: convention`, `batched: true`. Der Ordner muss unter der Projektwurzel liegen.
- [ ] Step 5: `isolation` bleibt `convention`, bis der Nutzer den Beleg aus der Anleitung (Task 7, Step 2) erbracht hat (OE-38).
- [ ] Step 6: Tests grün, commit

### Task 5: Endpunkte

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_sim_runs.py` — Läufe starten, lesen, abbrechen
- Modify: `scripts/lib/admin_routing.py` — drei Routen
- Create: `tests/test_routing_sim_runs.py` — Verträge mit Ersatz-Runner
**Interfaces:** IC-15 (API), AC-48, AC-52. **Produces:** `SimRuns`. **Consumes:** Runner aus Task 4, `AdminRequestHandler.admin_token`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_sim_runs.py tests/test_import_acyclicity.py` → vorher HTTP 404, danach grün

- [ ] Step 1: Tests schreiben (rot). Die Fixture `sim_api` liefert einen Aufruf wie `call` aus `tests/test_admin_routing_insight.py`, ein gesetztes Token und einen Ersatz-Runner, der die Schätzung ausgibt beziehungsweise wartet.

```python
REQUEST = {"provider": "fake", "model": "m1", "scope": "core", "repeats": 3}


def test_estimate_then_start_then_abort(sim_api):                                         # AC-48, AC-52
    status, reply = sim_api("POST", "/api/routing/sim-runs", REQUEST)
    assert status == 200 and reply["calls"] == 72 and "id" not in reply
    approved = {**REQUEST, "estimate_hash": reply["estimate_hash"], "approval": "ja"}
    assert sim_api("POST", "/api/routing/sim-runs", {**approved, "estimate_hash": "0" * 64})[0] == 409
    status, run = sim_api("POST", "/api/routing/sim-runs", approved)
    assert status == 200
    assert sim_api("POST", "/api/routing/sim-runs", approved)[0] == 409          # one run at a time
    assert sim_api("GET", f"/api/routing/sim-runs/{run['id']}")[1]["state"] == "running"
    assert sim_api("DELETE", f"/api/routing/sim-runs/{run['id']}")[1]["state"] == "aborted"
    assert sim_api.child_is_gone()


@pytest.mark.parametrize("change", [
    {"provider": "../x"}, {"provider": "none"}, {"model": "--agent=git"}, {"model": "gone"}, {"scope": "all"},
    {"repeats": 0}, {"repeats": 4}, {"repeats": True}, {"timeout": 1}, {"approval": "ja"}])
def test_other_values_are_400(sim_api, change):                                           # AC-52
    assert sim_api("POST", "/api/routing/sim-runs", {**REQUEST, **change})[0] == 400


def test_start_needs_a_configured_token(sim_api, monkeypatch):                            # AC-48
    monkeypatch.setattr(sim_api.handler_class, "admin_token", None, raising=False)
    assert sim_api("POST", "/api/routing/sim-runs", REQUEST)[0] == 403
```

Weitere Fälle: unbekannte ID und `../` → 404; über 300 Aufrufe → 400 mit Hinweis auf die Konsole; `maintained` mit zwei Wiederholungen ist erlaubt; fertiger Lauf liefert `result`.

- [ ] Step 2: Umsetzen

```python
"""Simulation runs started from the admin UI: one at a time, as a runner process (IC-15)."""
_KEYS = {"provider", "model", "scope", "repeats", "estimate_hash", "approval"}
_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")


class SimRuns:
    _lock = threading.Lock()
    _current: ClassVar[tuple[str, subprocess.Popen] | None] = None

    def __init__(self, root: Path, runner: Path, providers: Collection[str], models: Collection[str]) -> None:
        self._root, self._runner = root, runner
        self._providers, self._models = frozenset(providers), frozenset(models)
        self._runs = root / ".tmp" / "routing-sim"

    def _argv(self, request: Mapping) -> list[str]:
        """Checked command; every value comes from a closed list, so nothing is free text."""
        if set(request) - _KEYS:
            raise ValueError("unknown key: " + ", ".join(sorted(set(request) - _KEYS)))
        repeats = request.get("repeats", 3)
        if type(repeats) is not int or not 1 <= repeats <= 3:
            raise ValueError("'repeats' must be 1, 2 or 3")
        for key, allowed in (("provider", self._providers), ("model", self._models), ("scope", SCOPES)):
            if request.get(key) not in allowed:
                raise ValueError(f"'{key}' is unknown")
        return [sys.executable, str(self._runner), "--non-interactive", "--scope", request["scope"],
                "--repeat", str(repeats), "--model-class", f"ui={request['provider']}/{request['model']}"]

    def start(self, request: Mapping) -> dict:
        """Start an approved run; the runner checks the estimate hash once more."""
        argv = self._argv(request)
        if request.get("approval") != "ja":
            raise ValueError("'approval' must be \"ja\"")
        if request["estimate_hash"] != self.estimate(request)["estimate_hash"]:
            raise SaveRejectedError(409, "stale", "the estimate changed; confirm the new one")
        with self._lock:
            if self._current and self._current[1].poll() is None:
                raise SaveRejectedError(409, "busy", "a simulation is already running")
            run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
            directory = self._runs / run_id
            directory.mkdir(parents=True)
            with (directory / "runner.log").open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [*argv, "--run-dir", str(directory), "--approval", "ja", "--estimate-hash",
                     request["estimate_hash"]], cwd=self._root, stdout=log, stderr=subprocess.STDOUT,
                    start_new_session=True)
            type(self)._current = (run_id, process)
        return {"id": run_id, "state": "running"}
```

`estimate` ruft denselben Befehl mit `--estimate-only --json` auf; der Runner gibt dafür Schätzung und `estimate_hash` als JSON aus. `status` prüft die ID mit `_ID.fullmatch` (sonst `FileNotFoundError`), zählt die Zeilen in `answers.jsonl` und liefert `running`, `done` (mit `result.json`), `failed` (letzte Zeilen von `runner.log`) oder `aborted`. `abort` schickt dem Runner `SIGTERM`, wartet zehn Sekunden, dann `SIGKILL` an dessen Gruppe, und schreibt die Datei `aborted`. Startet der Server neu, gilt ein Lauf ohne `result.json` und ohne eigenen Prozess als `failed`.

- [ ] Step 3: Routen: `POST` prüft zuerst, ob `self.__class__.admin_token` gesetzt ist (sonst `{"error": "token_required"}`, 403). Ohne `estimate_hash` antwortet `estimate`, `approval` ohne Hash ist 400. `providers` sind die vorhandenen Dateien `provider-*.sh`, `models` die IDs der Modell-Registry des Providers (`ModelsService._registry_model_ids_by_provider`, `scripts/admin-server.py:5380`; Form nicht geprüft). `GET /api/routing/sim-runs` listet die Läufe mit Kopf, damit auch Ergebnisse aus `--score` erscheinen.
- [ ] Step 4: Tests grün, commit

### Task 6: UI

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-routing.js` — Ansicht „Simulation“
- Modify: `tests/test_routing_sim_runs.py` — Verhalten in Node
**Interfaces:** IC-15 („In der Admin-UI“), IC-14. **Produces:** Start, Fortschritt, Ergebnis, Vergleich. **Consumes:** Endpunkte aus Task 5, `compare_runs` über `GET /api/routing/sim-runs/<id>?compare=<id>`.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_sim_runs.py tests/test_admin_routing_insight.py tests/test_ui_security_csp_1593_1594.py` → vorher fehlt der Knopf „Show estimate“, danach grün; Browserprüfung nach Step 3

- [ ] Step 1: Test schreiben (rot)

```python
def test_start_is_possible_only_after_the_estimate():
    estimate = {"calls": 72, "input_tokens": 1300000, "cases": 24, "estimate_hash": "h1", "text": "Zählt auf dein Plan-Kontingent"}
    out = _views("""
    const panel = views.runPanel({ fake: ["m1"] });
    out.before = button(panel, "Start") === undefined;
    await fire(button(panel, "Show estimate"), "click");
    out.text = byId(panel, "run-estimate").textContent;
    replies["/api/routing/sim-runs"] = { id: "r1", state: "running" };
    await fire(button(panel, "Start"), "click");
    out.sent = sent[1][1];
    """, {"/api/routing/sim-runs": estimate})
    assert out["before"] is True and "72" in out["text"] and "Plan-Kontingent" in out["text"]
    assert out["sent"]["estimate_hash"] == "h1" and out["sent"]["approval"] == "ja"
```

- [ ] Step 2: Umsetzen

```js
  const runPanel = (models) => {
    const pick = (id, label, values) => {
      const control = el("select", { id }, values.map((v) => el("option", { value: v }, [v])));
      return [control, a11yField({ id, label, control })];
    };
    const [provider, providerField] = pick("run-provider", "Provider", Object.keys(models));
    const [model, modelField] = pick("run-model", "Model", models[provider.value] || []);
    const [scope, scopeField] = pick("run-scope", "Cases", ["core", "rating", "maintained", "project"]);
    const [repeats, repeatsField] = pick("run-repeats", "Repeats", ["3", "1", "2"]);
    const box = el("div", { id: "run-estimate", role: "status", "aria-live": "polite" });
    const request = () => ({ provider: provider.value, model: model.value, scope: scope.value, repeats: Number(repeats.value) });
    provider.addEventListener("change", () => model.replaceChildren(
      ...(models[provider.value] || []).map((v) => el("option", { value: v }, [v]))));
    // A changed choice needs a new estimate; the old approval must not fit it.
    for (const control of [provider, model, scope, repeats]) control.addEventListener("change", () => box.replaceChildren());
    const fail = (err) => { box.textContent = err.message; };
    return el("div", { class: "panel" }, [el("h2", {}, ["Ask a real model"]), providerField, modelField, scopeField, repeatsField,
      el("button", { type: "button", class: "btn", onclick: async () => {
        try {
          const asked = request();
          const e = await api.post("/api/routing/sim-runs", asked);
          box.replaceChildren(
            el("p", {}, [`${e.cases} cases × ${asked.repeats} repeats = ${e.calls} calls, about ${e.input_tokens} input tokens.`]),
            el("p", { lang: "de" }, [e.text]),
            el("button", { type: "button", class: "btn btn-danger", onclick: async () => {
              try { watch((await api.post("/api/routing/sim-runs", { ...asked, estimate_hash: e.estimate_hash, approval: "ja" })).id, box); }
              catch (err) { fail(err); }
            } }, ["Start"]));
        } catch (err) { fail(err); }
      } }, ["Show estimate"]), box]);
  };
```

`watch(id, box)` fragt alle drei Sekunden `GET /api/routing/sim-runs/<id>` ab, solange die Ansicht im Dokument ist, zeigt `answers von calls` und den Knopf „Abort“ (`api.delete`). Das Ergebnis zeigt als erste Zahl die gepflegten Fälle, daneben erzeugte getrennt: Treffer, verboten, ungültig, Stabilität, Verwechslungen als Tabelle, Liste der falschen Fälle mit Sprung zur Rolle; bei `rating` „zu niedrig“ als eigene Zeile. Zwei Läufe aus der Liste lassen sich vergleichen; ist nichts belegt, steht dort „kein belegbarer Unterschied“ (`lang="de"`), bei ungleichen Bedingungen der Grund des Servers. Für andere Wege zeigt die Ansicht die zwei Befehle mit `--export` und `--score`.

- [ ] Step 3: Browserprüfung durch `e2e-tester` mit eigenem Server wie Plan 8a, Task 5, Step 6, mit Token und einem Ersatz-Wrapper `provider-fake.sh` in einer Wegwerfkopie: Schätzung, Start, Fortschritt, Abbruch, Vergleich, nur Tastatur. Kein echter Provider. Die vier verbotenen Browser-Werkzeuge bleiben ungenutzt.
- [ ] Step 4: Tests grün, commit

### Task 7: Doku

**Agent:** documenter
**Files:**
- Create: `docs/guides/routing-simulation.md` — Anleitung
- Modify: `docs/INDEX.md` — Zeile für die Anleitung
- Modify: `docs/api/cli-reference.md`, `docs/api/admin-ui-reference.md`, `tests/routing-llm-eval/README.md` — Schalter, Endpunkte
- Modify: `CHANGELOG.md` — `--approval` braucht `--estimate-hash`
- Modify: `docs/plans/2027-01-01-intent-routing-stage-9-plan.md` — Checkboxen
**Interfaces:** IC-15. **Produces:** Anleitung. **Consumes:** Task 1 bis 6.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `git grep -n "approval yes" -- docs/guides docs/api tests/routing-llm-eval/README.md` → jeder Treffer nennt `--estimate-hash`; `python3 scripts/consistency-check.py` → 0 ERROR; `wc -l scripts/lib/routing_simulation.py scripts/lib/routing_sim_runs.py` → je unter 600

- [ ] Step 1: Drei Wege mit fertigen Befehlen: Wrapper, Export für andere Werkzeuge, UI. Dazu: was die Zahlen sagen, warum sechs gleiche Änderungen nötig sind, was ein voller Lauf kostet (Zahl aus `--estimate-only`, nicht geschätzt).
- [ ] Step 2: Beleg für `isolation: process`, den der Nutzer selbst startet: eine auffällige Anweisung in seine nutzerweite Datei schreiben, einen Lauf mit einem Fall starten, prüfen, ob sie wirkt, und wieder entfernen. Bis dahin `convention`.
- [ ] Step 3: Befehle ausführen, Ergebnisse notieren, commit

### Task 8: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S9. **Consumes:** alle Commits.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P9
**PR:** PR-S9
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [ ] Step 1: Branch aktualisieren, CSP-Hash neu setzen, pushen, PR öffnen; kein Merge ohne Freigabe

## Messung

Keine Messung mit Modell. `--estimate-only` für `core`, `rating` und `maintained` ausführen und die drei Zeilen in den PR-Text übernehmen. Beim Schreiben des Plans wurde nichts gemessen; 72 und 180 Aufrufe folgen aus 24 und 60 Fällen mit drei Wiederholungen.

## Review Focus

1. **Kein Start ohne Zustimmung:** kein Weg an Hash und „ja“ vorbei, auch nicht über die UI.
2. **Keine fremden Prozesse:** Aufräumen trifft nur die eigene Markierung oder Gruppe.
3. **Ehrliche Zahlen:** erzeugte Fälle nie in der Hauptzahl, ungültig ist falsch, „zu niedrig“ sichtbar.
4. **Router sieht keine Lösung:** `key.json` liegt außerhalb von `router/`.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Nach dem Merge startet der Nutzer bei Bedarf selbst einen Lauf; das ist kein Gate dieser Etappe.

## Self-Review

- Zehn Pflichtfelder je Task. Task 1 und 3 haben keine gemeinsame Datei.
- AC-Abdeckung: 47 (Task 1), 48 (Task 4, 5), 49 (Task 2), 50 (Task 1, 4), 51 Wrapper (Task 3), 52 (Task 3, 4, 5), 74 (Task 2, 4), 33 (Task 1, 7), 28 (kein erzeugter Agententext).
- Nicht geprüft: ob `claude` und `opencode run` `--` verstehen; ob `opencode serve` die Umgebung erbt; Rückgabe von `mcnemar_exact` und `cell_role` bei Sonderfällen; Form der Modell-Registry; ob `check_rating` bei fremdem `via` Formfehler meldet, die hier als falsch zählen. Der Code in diesem Plan ist nicht gelaufen.
