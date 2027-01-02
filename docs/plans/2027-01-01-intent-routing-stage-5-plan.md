---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Etappe 5 (Szenarien und Regelebene) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Ein einziger Routing-Katalog und eine kostenlose Prüfung `--check`, die in CI, CLI und später in der UI läuft.

**Architecture:** Ein reines Modul `scripts/lib/routing_scenarios.py` lädt Fälle, prüft sie und bestimmt die Trigger-Lage. `run_role_routing_eval.py --check` ist nur die Befehlszeile davor.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest. Kein Netz, kein Provider.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-15 Regelebene, Stufe 5)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Szenarien in einem Format, Regelebene mit Trigger-Lage und Baseline, Projekt-Szenarien |
| Hängt ab von | Etappe 2 und Etappe 4 (Etappe 4 liefert `effective_signal_pipelines` und `is_resolved`). Routen-Korrektur gemergt, weil sie Fälle und Generator ändert |
| PR #1885 | ohne Einfluss |
| Issues | keins zugeordnet |
| AC | 28, 33, 46 (ohne Spezialisten), 51 (Validator) |
| Budget (IC-10) | 0 Bytes |
| Risiko | gering: nur Test- und Eval-Werkzeuge. Der Umbau der Kataloge kann Fälle verlieren; Task 2 hält ihre IDs fest |
| Aufwand | L, rund 19 Dateien (drei gelöscht), etwa 10 bis 14 Agentenläufe |
| Rückweg | Git-Revert |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Keine Etappe startet einen kostenpflichtigen LLM-Lauf (Entscheidung 6).
- Die 24 Kernfälle und 12 Umschreibungen entstehen hier und ändern sich in Etappe 7 nicht mehr. Trigger und Beispiele übernehmen den Wortlaut der Umschreibungen nicht.
- Die Selection-Fälle kommen erst in 6a, die Fälle `rating` in 6b.
- Python 3.9, Stdlib + PyYAML. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/routing_scenarios.py` | Laden, Prüfen, Trigger-Lage | 1 |
| Modify `scripts/lib/routing_text.py` | `trigger_hits` | 1 |
| Create `tests/test_routing_scenarios.py` | Verträge | 1, 4 |
| Modify `scripts/gen_role_routing_eval_catalog.py` | Pipeline-Fälle | 2 |
| Delete `scripts/gen_routing_llm_eval_catalog.py`, `tests/routing-llm-eval/catalog.manual.yaml`, `tests/routing-llm-eval/catalog.generated.yaml` | zweiter Katalog | 2 |
| Modify `tests/routing-llm-eval/roles/catalog.manual.yaml`, `tests/routing-llm-eval/roles/catalog.generated.yaml` | überführte und neue Fälle | 2, 3 |
| Modify `scripts/gen_promptfoo_config.py`, `tests/routing-llm-eval/{list_cases.py,run_eval.sh,promptfooconfig.generated.yaml}` | nur noch Verhaltensfälle | 2 |
| Modify `scripts/run_role_routing_eval.py` | `accept`, `not`, aktive Ziele, `--check` | 4 |
| Create `tests/routing-llm-eval/roles/trigger-baseline.yaml` | gemessene Lage | 4 |
| Modify Tests, README, Doku | Anpassung | 2, 5 |
| Modify `docs/specs/2026-12-31-intent-routing-manifest-spec.md` | Spec-Nachträge OE-1, OE-3, OE-4, OE-7 | 7 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `compute_case_outcomes` in `scripts/run_role_routing_eval.py:216`, `compute_metrics` `:255`, `build_parser` `:966`, `main` `:1066`, `load_catalog` `:132`; `_contains_run` und `_words` in `scripts/lib/routing_text.py`; Test der Frische des alten Katalogs in `tests/test_agent_eval_framework.py:229`; Eintrag des alten Skripts in `tests/test_runtime_config_readers.py:50`; Test der inaktiven Ziele in `tests/test_error_handling_1593_b2_eval.py:91`.

**Zahl der überführten Fälle:** Die Spec nennt 22. Auf `origin/main` sind es 22. Die Routen-Korrektur entfernt laut Plan `dis-quick-fix-02` („triagieren“), weil „Triage“ aus `quick-fix` verschwindet. Danach sind es 21 (OE-7).

## Interfaces

**Konsumiert:** `framework_routing_model`, `resolve_routing_model`, `effective_signal_pipelines`, `is_resolved`, `load_collision_baseline` (die drei zuletzt genannten aus Etappe 4), `text_problem`.

**Produziert:**

```python
# scripts/lib/routing_text.py
def trigger_hits(text: str, triggers: Iterable[str]) -> list[str]: ...
    # Trigger, die als ganze Wortfolge im Text stehen. Etappe 8a nutzt sie für „Wohin?“.

# scripts/lib/routing_scenarios.py
SCENARIO_SCHEMA = 1
PROJECT_FILE = ".meta-config/routing-scenarios.yaml"
SITUATIONS = ("eindeutig", "mehrdeutig", "irreführend", "kein Treffer")

@dataclass(frozen=True)
class CheckReport:
    errors: tuple[str, ...]
    skipped: tuple[str, ...]            # Ziel im Projekt inaktiv
    counts: Mapping[str, int]           # Lage -> Anzahl, ohne heldout und ohne ASK
    heldout: Mapping[str, int]
    clarify: Mapping[str, int]          # Fälle mit Ziel ASK, eigene Zeile
    resolved: int                       # aufgelöste "mehrdeutig"
    cases: Mapping[str, str]            # Fall-ID -> Lage

def load_scenarios(path: Path, *, project: bool = False) -> list[dict]: ...      # ValueError
def scenario_problems(cases: Sequence[Mapping], *, project: bool = False) -> list[str]: ...
def owned_triggers(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> dict[str, list[str]]: ...
def trigger_situation(task: str, allowed: Collection[str],
                      triggers: Mapping[str, Sequence[str]]) -> tuple[str, tuple[str, ...]]: ...
def check_scenarios(cases, model, pipelines, *, known: Collection[str],
                    entries: Sequence[Mapping] = (), baseline: Mapping | None = None) -> CheckReport: ...

# scripts/run_role_routing_eval.py
def compute_metrics(cases, predictions, *, active_targets: Collection[str] | None = None) -> dict: ...
```

6a ergänzt Fälle mit `category: selection` in `check_scenarios`, 6b `rating`, 9 nutzt `load_scenarios` und `compute_case_outcomes`.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1, 2 und 7"] --> W2["Welle 2: Task 3"] --> W3["Welle 3: Task 4"] --> W4["Welle 4: Task 5"] --> W5["Welle 5: Task 6"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-2, task-7 | task-1, task-2, task-7 | — | 3 |
| 2 | task-3 | — | — | 1 |
| 3 | task-4 | — | — | 1 |
| 4 | task-5 | — | — | 1 |
| 5 | task-6 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P5 | PR-S5, Branch `feat/intent-routing-scenarios` | task-1 bis task-7 | alle `Verification:` grün beobachtet; Lage vorher und heute im PR-Text; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Szenarien und Trigger-Lage | senior-developer | P5 | — | task-2 | — | `feat: add routing scenario checks` |
| 2 | Kataloge zusammenführen | developer | P5 | — | task-1 | — | `refactor: merge routing eval catalogs` |
| 3 | Kernfälle aufnehmen | tester | P5 | task-1, task-2 | — | — | `test: add core routing scenarios` |
| 4 | Runner `--check` und Baseline | developer | P5 | task-3 | — | — | `feat: check routing scenarios without a model` |
| 5 | Doku | documenter | P5 | task-4 | — | — | `docs: describe routing scenarios` |
| 6 | Push und PR | git | P5 | task-5, task-7 | — | — | — |
| 7 | Spec-Nachträge zu OE-1, OE-3, OE-4, OE-7 | developer | P5 | — | task-1, task-2 | — | `docs(spec): record intent routing decisions in the manifest spec` |

### Task 1: Szenarien und Trigger-Lage

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_scenarios.py` — reine Logik
- Modify: `scripts/lib/routing_text.py` — `trigger_hits`
- Create: `tests/test_routing_scenarios.py` — Verträge
**Interfaces:** IC-15, AC-51 (Validator). **Produces:** alles unter „Produziert“ in `routing_scenarios.py`. **Consumes:** `RoutingModel`.
**Depends on:** —
**Parallel with:** task-2, task-7
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_import_acyclicity.py` → vorher ImportError, danach 23 passed; `scripts/lib/routing_scenarios.py` 280 Zeilen

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_scenarios.py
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
```

- [x] Step 2: Umsetzen

```python
def trigger_hits(text: str, triggers: Iterable[str]) -> list[str]:
    """Triggers that occur in *text* as a whole word run, in the given order."""
    words = _words(text)
    return [trigger for trigger in triggers if _contains_run(words, _words(trigger))]
```

```python
def trigger_situation(task, allowed, triggers):
    """How the triggers alone point for *task*: ``(situation, other owners hit)``."""
    hit = {owner for owner, own in triggers.items() if trigger_hits(task, own)}
    others = tuple(sorted(hit - set(allowed)))
    if hit & set(allowed):
        return ("mehrdeutig" if others else "eindeutig"), others
    return ("irreführend" if others else "kein Treffer"), others
```

`check_scenarios`:

1. `allowed` ist `target` plus `accept`. Jedes Ziel aus `target`, `accept`, `not` muss in `known` stehen oder `ASK` sein, sonst Fehler.
2. Liegt `target` nicht in `model.targets` beziehungsweise nicht unter den wirksamen Pipelines mit Signalen, wird der Fall übersprungen.
3. Fälle mit `heldout: true` zählen in `heldout`, Fälle mit `ASK` in `clarify`, alle anderen in `counts`.
4. „Mehrdeutig“ gilt als aufgelöst, wenn für jeden anderen Besitzer ein Eintrag besteht, den `is_resolved` bestätigt und dessen Paar einen Treffer des richtigen Ziels nennt.
5. Steigt `counts["irreführend"]` über die Baseline, ist das ein Fehler. Er nennt die betroffenen Fall-IDs und die falschen Besitzer.

- [x] Step 3: Tests grün, commit

### Task 2: Kataloge zusammenführen

**Agent:** developer
**Files:**
- Modify: `scripts/gen_role_routing_eval_catalog.py` — Pipeline-Fälle
- Modify: `scripts/gen_promptfoo_config.py`, `tests/routing-llm-eval/list_cases.py`, `tests/routing-llm-eval/run_eval.sh`, `tests/routing-llm-eval/promptfooconfig.generated.yaml` — nur `catalog.behavior.yaml`
- Modify: `tests/routing-llm-eval/roles/catalog.manual.yaml`, `tests/routing-llm-eval/roles/catalog.generated.yaml` — überführte und erzeugte Fälle
- Delete: `scripts/gen_routing_llm_eval_catalog.py`, `tests/routing-llm-eval/catalog.manual.yaml`, `tests/routing-llm-eval/catalog.generated.yaml` — zweiter Katalog
- Modify: `tests/test_role_routing_eval_catalog.py`, `tests/test_agent_eval_framework.py`, `tests/test_runtime_config_readers.py`, `.gitattributes` — Anpassung
**Interfaces:** IC-15 Migration, AC-46 (ein Katalog). **Produces:** Fälle `kp-<pipeline>-NN` und `mp-…`. **Consumes:** `effective_signal_pipelines` (Etappe 4; dieser Task nutzt sie nur).
**Depends on:** —
**Parallel with:** task-1, task-7
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py tests/test_agent_eval_framework.py tests/test_runtime_config_readers.py` → vorher rot, danach grün
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py tests/test_agent_eval_framework.py tests/test_runtime_config_readers.py` → 68 passed; `python3 scripts/gen_role_routing_eval_catalog.py --check` und `python3 scripts/gen_promptfoo_config.py --check` → Exit 0; 21 `mp-*`-Fälle überführt, 28 `kp-*` erzeugt; Folgetests `tests/test_routing_collisions.py`, `tests/test_admin_routing_api.py` → 153 passed

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_role_routing_eval_catalog.py
_MOVED = {
    "mp-mkw-bugfix-01", "mp-gen-bugfix-01", "mp-mkw-bugfix-02", "mp-mkw-feature-lifecycle-01",
    "mp-gen-feature-lifecycle-01", "mp-mkw-docs-update-01", "mp-gen-docs-update-01",
    "mp-mkw-refactor-01", "mp-gen-refactor-01", "mp-mkw-concept-development-01",
    "mp-gen-concept-development-01", "mp-dis-quick-fix-01", "mp-neg-01", "mp-neg-02", "mp-neg-03",
    "mp-amb-01", "mp-drift-feature-lifecycle-01", "mp-drift-quick-fix-01", "mp-drift-refactor-01",
    "mp-drift-docs-update-01", "mp-drift-concept-development-01",
}   # plus "mp-dis-quick-fix-02" when the route correction kept it (OE-7)


def test_every_former_pipeline_case_moved():
    ids = {case["id"] for case in _manual_cases()}
    assert _MOVED <= ids


def test_there_is_one_routing_catalog():
    eval_dir = REPO_ROOT / "tests" / "routing-llm-eval"
    assert sorted(p.name for p in eval_dir.glob("catalog.*.yaml")) == ["catalog.behavior.yaml"]
    assert not (REPO_ROOT / "scripts" / "gen_routing_llm_eval_catalog.py").exists()


def test_every_unambiguous_pipeline_signal_has_a_case():
    generated = [c for c in _generated_cases() if c["id"].startswith("kp-")]
    assert generated and all(c["expected"]["target"].startswith("pipeline:") for c in generated)
    assert len({c["task"].casefold() for c in generated}) == len(generated)
```

`_manual_cases` und `_generated_cases` sind in der Datei unter anderem Namen vorhanden oder werden als zwei Zeilen ergänzt; vor dem Schreiben nachsehen.

- [x] Step 2: Überführen. Jeder Fall wird eine Zeile im Format der Rollenfälle: `pipeline: X` wird `expected: {target: "pipeline:X", tier_escalation: false}`; `category`, `lang` und Text bleiben, `reason` kommt aus dem bisherigen Kommentar oder nennt die Herkunft. Sonderfälle:

| Fall | Neu |
|---|---|
| neg-01 (Wetter) | `target: ASK`, `not:` alle sieben Pipelines mit Signalen |
| neg-02 (Test-Suite ausführen) | `target: test-executor`, `not:` wie oben |
| neg-03 (Authentifizierung erklären) | `target: explorer`, `not:` wie oben |
| amb-01 | `target: pipeline:bugfix`, `accept: ["pipeline:quick-fix", "pipeline:refactor"]` |

Die Liste der Pipelines mit Signalen liest der Umsetzende aus `config/role-defaults.yaml`; die Zahl sieben ist dort zu bestätigen.

- [x] Step 3: Generator ergänzt je Pipeline einen Fall pro Signal. Signale, die zwei Pipelines oder zusätzlich eine Rolle besitzen, bekommen keinen `kp-`-Fall, weil die vorhandene Regel für Überschneidungen (`overlap_token`, Ziel `ASK`) sie abdeckt oder die Pipeline laut IC-8 vorgeht. Der Kopfkommentar nennt diese Regel.
- [x] Step 4: Tests der Kataloge anpassen: erlaubte Schlüssel in `expected` sind `target`, `tier_escalation`, `accept`, `not`; Präfixregel erlaubt `m-` und `mp-`; Obergrenze gepflegter Fälle 120 → 160 (64 heute, 21 oder 22 überführt, 36 neu aus Task 3).
- [x] Step 5: `gen_promptfoo_config.py` und `list_cases.py` auf `catalog.behavior.yaml` einschränken, Konfiguration neu erzeugen. Der Kommentar in `.gitattributes` und der Eintrag in `test_runtime_config_readers.py` verlieren das gelöschte Skript.
- [x] Step 6: Tests grün, commit

### Task 3: Kernfälle aufnehmen

**Agent:** tester
**Files:**
- Modify: `tests/routing-llm-eval/roles/catalog.manual.yaml` — 24 Kernfälle, 12 Umschreibungen
- Modify: `tests/test_role_routing_eval_catalog.py` — Zählung und Schutz der Umschreibungen
**Interfaces:** IC-15, Entscheidung 10. **Produces:** Fälle mit `core` und `heldout`. **Consumes:** Format aus Task 2.
**Depends on:** task-1, task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py -k "core or heldout"` → vorher 0 Kernfälle, danach grün
**Beleg:** verified: 24 Kernfälle + 12 `heldout`; `python3 -m pytest -p no:homeassistant tests/test_role_routing_eval_catalog.py -k "core or heldout"` → 2 passed; volle Datei `tests/test_role_routing_eval_catalog.py` → 28 passed

- [x] Step 1: Test schreiben (rot)

```python
def test_core_cases_cover_twelve_requests_in_two_languages():
    core = [c for c in _manual_cases() if c.get("core")]
    assert len(core) == 24
    groups = {}
    for case in core:
        groups.setdefault(case["group"], set()).add(case["lang"])
    assert len(groups) == 12 and all(langs == {"de", "en"} for langs in groups.values())
    assert {c["group"] for c in _manual_cases() if c.get("heldout")} == set(groups)


def test_heldout_wording_is_not_copied_into_the_routes():
    from lib.routing_manifest import framework_routing_model

    texts = {c["task"].casefold() for c in _manual_cases() if c.get("heldout")}
    assert len(texts) == 12
    for info in framework_routing_model(REPO_ROOT).roles.values():
        for text in (info.get("routing") or {}).get("examples") or []:
            assert str(text).casefold() not in texts
```

Hinweis: Bei `examples` als `{de, en}` prüft dieser Test nur die Sprachschlüssel; Plan 7, Task 2 ersetzt ihn (`docs/plans/2027-01-01-intent-routing-stage-7-plan.md`).

- [x] Step 2: Fälle eintragen. ID `m-core-<gruppe>-de|en` mit `core: true`, `m-held-<gruppe>` mit `heldout: true` und `lang: de`. `tier_escalation` ist `false`, außer bei `issue-triage`.

| Gruppe | Ziel | Kernfall de | Kernfall en | Umschreibung (`heldout`) |
|---|---|---|---|---|
| system-design | concept-architect | Entwirf die Architektur für unser neues Benachrichtigungssystem. | Design the architecture for our new notification system. | Wie sollen die Bausteine des Meldedienstes zusammenspielen? Mach einen Vorschlag. |
| bug-fix | pipeline:bugfix, `accept: [developer]` | Behebe den Bug: Die Summe im Warenkorb ist falsch. | Fix the bug: the cart total is wrong. | Im Warenkorb kommt Quatsch raus, bring das wieder in Ordnung. |
| bug-report | feedback, `not: [developer, "pipeline:bugfix"]` | Ich will nur einen Bug melden, bitte nicht beheben. | I only want to report a bug, please do not fix it. | Halte den Absturz beim Export als Ticket fest, repariert wird später. |
| issue-triage | bug-feature-analyzer, `tier_escalation: true` | Bitte das Issue 42 triagieren. | Please triage issue 42. | Schau dir Ticket 42 an und sag, ob es Fehler oder Wunsch ist und wie dringend. |
| system-not-ui | concept-architect, `not: [ui-ux-designer]` | Erstelle ein System-Design für die Datenhaltung, keine Oberfläche. | Create a system design for data storage, not a user interface. | Es geht um Speicherung und Schnittstellen, nicht um Masken. Entwirf das Ganze. |
| concept-review | concept-reviewer, `not: [ui-ux-designer]` | Prüfe das Design-Dokument zur Mandantentrennung auf Lücken. | Review the design document on tenant isolation for gaps. | Lies den Entwurf zur Mandantentrennung kritisch und nenne Schwachstellen. |
| external-docs | technical-writer | Schreibe eine Doku für externe Leser unserer API. | Write documentation for external readers of our API. | Leute außerhalb des Teams sollen verstehen, wie man unsere Schnittstelle anbindet. Schreib das auf. |
| release-notes | release | Schreibe die Release Notes für Version 2.1. | Write the release notes for version 2.1. | Fasse für die Nutzer zusammen, was sich in 2.1 geändert hat, wir veröffentlichen morgen. |
| run-tests | test-executor, `not: [tester]` | Nur die vorhandenen Tests ausführen, keine neuen schreiben. | Only run the existing tests, do not write new ones. | Lass die Suite einmal durchlaufen und nenne mir die Fehlschläge. |
| browser-a11y | e2e-tester | Prüfe die Barrierefreiheit im Browserlauf mit Tastatur. | Check accessibility in a browser run with the keyboard. | Geh die echte Seite ohne Maus durch und schau, ob alles erreichbar ist. |
| wiki-cleanup | knowledge-gardener | Räume das Wiki auf: tote Links und doppelte Tags. | Clean up the wiki: dead links and duplicate tags. | In der Wissenssammlung sind Verweise kaputt und Schlagworte doppelt, bring das in Form. |
| sprint-planning | product-manager, `not: [planner]` | Plane den nächsten Sprint mit Prioritäten. | Plan the next sprint with priorities. | Was nehmen wir uns für die kommenden zwei Wochen vor, und was zuerst? |

Widerspricht ein vorhandener Fall der Routen-Korrektur einem Kernfall im Wortlaut, bleibt der Kernfall und der ältere bekommt `accept` oder entfällt mit Grund im PR.

- [x] Step 3: Test grün, commit

### Task 4: Runner `--check` und Baseline

**Agent:** developer
**Files:**
- Modify: `scripts/run_role_routing_eval.py` — `--check`, `--project`, `accept`, `not`, aktive Ziele
- Create: `tests/routing-llm-eval/roles/trigger-baseline.yaml` — gemessene Zahlen
- Modify: `tests/test_routing_scenarios.py`, `tests/test_error_handling_1593_b2_eval.py` — Fälle
**Interfaces:** IC-15, AC-46. **Produces:** `--check [--project <pfad>]`, `compute_metrics(…, active_targets=…)`. **Consumes:** Task 1, `framework_routing_model`.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_error_handling_1593_b2_eval.py` und `python3 scripts/run_role_routing_eval.py --check` → vorher `unrecognized arguments: --check`, danach grün und Exit 0
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_error_handling_1593_b2_eval.py` → 35 passed; `python3 scripts/run_role_routing_eval.py --check` → Exit 0, `eindeutig 486, mehrdeutig 122, irreführend 32, kein Treffer 119`; `heldout: irreführend=1`, `ASK: irreführend=7`, `aufgelöst 17`, `übersprungen 0`; `tests/test_eval_baseline_schema.py tests/test_eval_gate.py` → 57 passed; Vorher/Heute-Tabelle der Kernfälle im PR-Text #1892 (Task 6)

- [x] Step 1: Tests schreiben (rot)

```python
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
```

- [x] Step 2: `correct` wird `target in {expected_target} | accept`; neues Feld `forbidden`. `wrong_pipeline` wertet eine Pipeline aus `accept` nicht als falsch. `compute_metrics` nutzt `active_targets`, wenn übergeben, sonst das bisherige Verhalten; der vorhandene Test in `tests/test_error_handling_1593_b2_eval.py:91` bleibt grün. Der Lauf übergibt die aktiven Ziele des Modells.
- [x] Step 3: `--check` verzweigt in `main` direkt nach dem Parsen, vor Modellklassen, Kontextmessung und Preisdatei. Ohne `--project`: Framework-Modell, alle Pipelines mit Signalen, Trigger-Baseline, Kollisions-Baseline. Mit `--project`: `compute_active_set`, `resolve_routing_model`, `effective_signal_pipelines`, Projektdatei ohne Baseline; fehlt die Datei, steht „keine Szenarien“ und der Exitcode ist 0. Verletzungen des Modells sind Fehler. Exit 0 in Ordnung, 1 bei Fehlern, 2 bei unlesbarer Datei.
- [x] Step 4: Ausgabe: je Lage eine Zeile, dann `heldout`, `ASK`, aufgelöste, übersprungene Fälle, dann Fehler. Am Ende ein Satz: Die Prüfung belegt eindeutige Daten, nicht das Verhalten eines LLM.
- [x] Step 5: Baseline messen und schreiben: `{schema: 1, measured: <Datum>, counts: {…}}`. Nur `irreführend` ist gesperrt; die übrigen Zahlen sind Auskunft. Sinkt `irreführend`, verlangt der Framework-Test die kleinere Zahl, damit die Grenze nicht stehen bleibt.
- [x] Step 6: Vorher-Stand einmalig messen: dieselben Fälle gegen die Trigger aus `git show 2555cdd8:config/role-defaults.yaml` (Stand vor der Routen-Korrektur). Das Ergebnis je Kernfall kommt als Tabelle in den PR-Text, nicht ins Repo; die Vorher/Heute-Tabelle wird mit Task 6 in den PR-Text aufgenommen. Etappe 7 nutzt als Vorher die hier eingecheckte Baseline.
- [x] Step 7: Tests grün, commit

### Task 5: Doku

**Agent:** documenter
**Files:**
- Modify: `tests/routing-llm-eval/README.md` — ein Katalog, `--check`, Felder
- Modify: `docs/api/cli-reference.md` — neue Optionen
- Modify: `docs/guides/framework-reference.md` — Projekt-Szenarien schreiben
- Modify: `docs/CODEBASE_OVERVIEW.md` — gelöschtes Skript entfernen
- Modify: `docs/concepts/planned/orchestrator-routing-test-suite.md` — Hinweis im Kopf: abgelöst durch IC-15
- Modify: `rules/2-platform/agent-meta-conventions.md` — nur falls das gelöschte Skript dort genannt ist
- Modify: `CHANGELOG.md` — Zusammenführung
- Modify: `docs/plans/2027-01-01-intent-routing-stage-5-plan.md` — Checkboxen und Belege
**Interfaces:** IC-15. **Produces:** Anleitung. **Consumes:** Task 1 bis 4.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `git grep -n "gen_routing_llm_eval_catalog" -- docs/api docs/guides docs/CODEBASE_OVERVIEW.md rules scripts tests` → keine Treffer; `python3 scripts/consistency-check.py` → 0 ERROR
**Beleg:** verified: `git grep -n "gen_routing_llm_eval_catalog" -- docs/api docs/guides docs/CODEBASE_OVERVIEW.md rules scripts tests` → keine Treffer (Exit 1; negativ-Assertion in `tests/test_role_routing_eval_catalog.py:52` nutzt jetzt die Glob-Form `assert not list((REPO_ROOT / "scripts").glob("gen_routing_*_catalog.py"))` ohne den Literalnamen); `python3 scripts/consistency-check.py` → Exit 0, 0 ERROR, 43 WARN; `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/pytest-s5-t5 tests/test_role_routing_eval_catalog.py` → 28 passed in 10.04s

- [x] Step 1: README und Referenz mit einem vollständigen Projektbeispiel; der Satz über die Aussagekraft steht im ersten Absatz
- [x] Step 2: Befehle ausführen, Ergebnis notieren, commit. `knowledge/sources/` bleibt unberührt (unveränderliche Quellen)

### Task 6: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S5. **Consumes:** alle Commits.
**Depends on:** task-5, task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün
**Beleg:** verified: `gh pr checks 1892` → alle 22 Prüfungen grün (`test 3.9`/`3.12`, `subprocess-shard`, `scenarios`, `validate`, `validate-gate`, `orchestration-gate`, `changes`, `issue-hygiene`, `Repowise review`; `refresh-durations` skipping); `gh pr view 1892` → state OPEN, mergeable MERGEABLE, mergeStateStatus CLEAN, head `c44a8fd3`; PR-Body #1892 um `## Etappe 5 — Szenarien und Regelebene` inkl. Vorher/Heute-Tabelle der Kernfälle ergänzt; Branch `feat/intent-routing-manifest` weiterverwendet (gestapelt mit Etappen 2–4, PR #1892; kein eigener Branch/PR-S5, kein Rebase/Force-Push, kein Merge)

- [x] Step 1: Branch aktualisieren, Kataloge nach dem Rebase neu erzeugen, pushen, PR mit Vorher/Heute-Tabelle öffnen; kein Merge ohne Freigabe

### Task 7: Spec-Nachträge zu OE-1, OE-3, OE-4, OE-7

**Agent:** developer
**Files:**
- Modify: `docs/specs/2026-12-31-intent-routing-manifest-spec.md` — IC-2, AC-46, Stufe 7
**Interfaces:** IC-2, IC-15, AC-46; OE-1, OE-3, OE-4, OE-7. **Produces:** Spec im Stand der am 2027-01-01 entschiedenen Optionen. **Consumes:** Übersicht, Tabelle der offenen Entscheidungen.
**Depends on:** —
**Parallel with:** task-1, task-2
**Conflicts with:** —
**Phase:** P5
**PR:** PR-S5
**Review-Findings:** M-02 des Reviews `docs/reviews/2027-01-01-intent-routing-plans-review.md`
**Verification:** `git grep -n "22 überführte" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → kein Treffer; `git grep -n "| Security-Audit |" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → vor Schritt 4 kein Treffer, danach die neue Tabellenzeile zu Entscheidung 10; `git grep -n "detail_file" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → IC-2 nennt das Feld; `git diff --stat -- docs/specs/` → genau eine Datei
**Beleg:** verified: `git grep -n "22 überführte" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → kein Treffer; `git grep -n "| Security-Audit |" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → Treffer (neue Tabellenzeile zu Entscheidung 10); `git grep -n "detail_file" -- docs/specs/2026-12-31-intent-routing-manifest-spec.md` → IC-2 nennt das Feld; `git diff --stat -- docs/specs/` → genau eine Datei

- [x] Step 1: IC-2 um `warnings` und `detail_file` ergänzen (OE-1). Fundstelle: `class RoutingModel` (beim Schreiben nach dem Namen suchen, nicht nach der Zeile).
- [x] Step 2: AC-46 auf 21 überführte Fälle ändern und den Grund nennen: `dis-quick-fix-02` entfällt mit der Routen-Korrektur (OE-7). Fundstelle: Aufzählung der Abnahmekriterien, Punkt 46 (heute :1989).
- [x] Step 3: Stufe 7: den Satz, `quick-fix` und `bugfix` teilen „Bug fixen“ und „Bug beheben“, prüfen und streichen (OE-3). Revision 14 hat ihn bereits durch „`quick-fix` verliert dabei …“ ersetzt (heute :2182); steht die alte Fassung noch, entfernen.
- [x] Step 4: Tabelle zu Entscheidung 10: Zeile `| Security-Audit | security-auditor | not_for an code-reviewer |` ergänzen und den Fall `m-coll-audit-sec-de` und `-en` aus Etappe 7 nennen (OE-4). Den Satz „Zusätzlich zur Tabelle …“ (heute :2184) auf den entschiedenen Stand bringen. AC-27 und OE-3 prüfen: für `quick-fix` und `bugfix` bleibt es ohne Baseline-Eintrag, `code-reviewer` zu `security-auditor` bleibt `resolved_by: accepted` wie in IC-9.
- [x] Step 5: Prüfen (Befehle aus `Verification:`), Ergebnis notieren, commit.

## Review Focus

1. **Satzzeichen und Bindestriche:** „Design-Dokument“ zählt als zwei Wörter; der Trigger „Design“ trifft dort. Das ist gewollt und macht `concept-review` heute vermutlich irreführend.
2. **Ziel `name_only`:** hat eine Zeile, aber keinen Trigger. Die Lage ist dann „kein Treffer“ oder „irreführend“, kein Fehler.
3. **Projekt ohne Pipelines:** Ein Fall mit `pipeline:…` wird übersprungen, auch wenn `accept` eine aktive Rolle nennt.
4. **Corpus-Hash:** Alte Messungen in `baselines/` bleiben gültige Historie, sind aber mit dem neuen Katalog nicht vergleichbar. README nennt das.
5. **Verlorene Fälle:** `_MOVED` im Test ist die Grenze, nicht die Zahl.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- `python3 scripts/run_role_routing_eval.py --check` bei getrenntem Netz ausführen.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`; Task 1, 2 und 7 haben keine gemeinsame Datei.
- AC-46 (Regelebene ohne Spezialisten) und AC-51 (Validator) haben je einen Haupttask; den Spec-Nachtrag zu AC-46 und den übrigen entschiedenen Optionen führt Task 7 aus.
- Etappe 5 hängt von Etappe 4 ab (`effective_signal_pipelines`, `is_resolved`); Task 2 legt nichts in `scripts/lib/pipelines.py` an.
- Nicht geprüft: Wie viele Kernfälle heute irreführend sind (Spec sagt bewusst keinen Wert voraus).
