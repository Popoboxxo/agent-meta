---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Etappe 4 (Kollisions-Lint) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Neue Überschneidungen von Triggern und Pipeline-Signalen fallen beim Schreiben auf. Bekannte stehen in einer gemessenen Baseline. Projekte bestätigen ihre eigenen.

**Architecture:** Eine reine Funktion `find_collisions` vergleicht alle Trigger. Eine zweite bewertet die Paare gegen Einträge und liefert Befunde je Oberfläche. Vier Aufrufer nutzen sie: `consistency-check.py`, `--validate`, Sync, Admin.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; DECISION 4 und 5, IC-9, IC-11, Migration, Stufe 4)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Kollisionen je Trigger-Paar finden, bekannte verwalten, neue melden |
| Hängt ab von | Etappe 2; Etappe 3 vor Etappe 4 (OE-9), weil beide `admin-server.py`, `admin-ui.html`, Schema und `sync_pipeline.py` ändern. Routen-Korrektur gemergt |
| PR #1885 | gemergt (324842ac) |
| Issues | keins zugeordnet |
| AC | 22, 23, 25, 26, 28, 32 (Funktionen der Stufe), 33 |
| Budget (IC-10) | 0 Bytes |
| Risiko | mittel: `--validate` bekommt einen neuen ERROR, der die CI von Projekten brechen kann; die Zahl der Teilwort-Paare ist höher als in der Spec geschätzt (OE-5) |
| Aufwand | L, rund 20 Dateien, etwa 12 bis 16 Agentenläufe |
| Rückweg | Git-Revert. Ein Projekt mit `resolved-collisions` muss den Schlüssel danach entfernen, sonst bricht der Sync mit `routing.field-not-allowed` ab |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Kollisionen brechen nie einen Sync ab. Schweregrade genau nach der Tabelle in IC-9; `substring` nie über WARNING.
- Kein Trigger, kein `not_for` und keine Priorität ändert sich hier. Auflösungen kommen in Etappe 7.
- Keine erzeugte Agenten-Datei ändert sich (Budget 0).
- Python 3.9, Stdlib + PyYAML, kein Providername im Vergleich. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/consistency/routing_collisions.py` | Paare finden, bewerten, Baseline schreiben | 1, 2 |
| Create `config/routing/collision-baseline.yaml` | gemessener Bestand | 2 |
| Create `tests/test_routing_collisions.py` | Regeln, Einträge, Oberflächen | 1–4 |
| Modify `scripts/lib/consistency/template_rubric.py` | gemeinsames Lesen der Einträge mit Pfad und Feldnamen | 2 |
| Modify `scripts/lib/pipelines.py` | `effective_signal_pipelines` | 1 |
| Modify `scripts/consistency-check.py`, `scripts/lib/cli_commands.py`, `scripts/lib/sync_pipeline.py`, `scripts/lib/consistency/active_set_refs.py` | Aufrufer, Ablösung | 3 |
| Modify `scripts/lib/routing_manifest.py`, `config/project-config.schema.json`, `scripts/admin-server.py`, `docs/ui/admin-ui.html` | `resolved-collisions`, Speichern, Anzeige | 3, 4, 5 |
| Modify `config/known-issues.yaml`, Tests, Doku, `CHANGELOG.md` | Ablösung der alten Kennung | 3, 6 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `check_keyword_overlap` in `scripts/lib/consistency/active_set_refs.py:473`, Kennung `CHECK_KEYWORD_OVERLAP` `:58`; eingehängt in `scripts/lib/sync_pipeline.py` (Liste der Sync-End-Prüfungen, um Zeile 3004); `_routing_overlap_findings` in `scripts/admin-server.py:780`; `load_baseline` in `scripts/lib/consistency/template_rubric.py`, `write_baseline` `:429`; `KNOWN_KEYWORD_OVERLAPS` in `tests/test_routing_overlap.py:28`; Eintrag `routing-keyword-overlap-active` in `config/known-issues.yaml:521`; `_handle_validate` in `scripts/lib/cli_commands.py:2467`.

**Letzter dokumentierter Umfang (überholt):** Der gemergte Korrekturplan (`docs/plans/2027-01-01-intent-routes-correction-plan.md:187`) nennt 4 exakte, 70 Token- und 495 Teilwort-Paare. Die früheren Zahlen 66 und 426 sind laut Korrekturplan überholt. Die Spec schätzte rund 80 Teilwort-Paare. Task 2 misst verbindlich.

## Interfaces

**Konsumiert:** `RoutingModel`, `framework_routing_model`, `match_triggers`, `load_quality_pipelines`, `apply_overrides`, `filter_pipelines_by_active_set`.

**Produziert:**

```python
# scripts/lib/consistency/routing_collisions.py
CHECK_COLLISION = "routing.collision"
CHECK_BASELINE = "routing.collision-baseline"
BASELINE_RELPATH = "config/routing/collision-baseline.yaml"

@dataclass(frozen=True)
class Collision:
    rule: str                       # "exact" | "token" | "substring"
    left: tuple[str, str]           # (Besitzer, Trigger); Pipeline als "pipeline:<name>"
    right: tuple[str, str]
    @property
    def pair(self) -> str: ...      # "<besitzer>:<trigger> ~ <besitzer>:<trigger>", sortiert

def find_collisions(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> list[Collision]: ...
def check_routing_collisions(
    model: RoutingModel, pipelines: Mapping[str, Mapping], entries: Sequence[Mapping[str, str]],
    *, surface: str, stock: Collection[tuple[str, str]] = ()) -> list[Finding]: ...
    # surface: "framework" | "validate" | "sync" | "admin"
def framework_collision_findings(agent_meta_root: Path) -> list[Finding]: ...
def project_collision_findings(agent_meta_root: Path, config: Mapping[str, Any],
    model: RoutingModel, active_set, *, surface: str) -> list[Finding]: ...
def is_resolved(collision: Collision, entry: Mapping[str, str], model: RoutingModel) -> bool: ...
def load_collision_baseline(agent_meta_root: Path) -> list[dict[str, str]]: ...

# scripts/lib/consistency/template_rubric.py
def load_baseline_entries(path: Path, label: str, *, required: Sequence[str]) -> list[dict]: ...

# scripts/lib/pipelines.py
def effective_signal_pipelines(agent_meta_root: Path, config: Mapping[str, Any], active_set) -> dict: ...
```

`is_resolved` und `load_collision_baseline` braucht Etappe 5 für die Trigger-Lage und Etappe 7 für die Auflösung.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"]
  W3 --> W4["Welle 4: Task 4"] --> W5["Welle 5: Task 5"] --> W6["Welle 6: Task 6"] --> W7["Welle 7: Task 7"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2 | — | — | 1 |
| 3 | task-3 | — | — | 1 |
| 4 | task-4 | — | — | 1 |
| 5 | task-5 | — | — | 1 |
| 6 | task-6 | — | — | 1 |
| 7 | task-7 | — | — | 1 |

Kein Parallelbetrieb: Jeder Task baut auf der Datei des vorigen auf.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P4 | PR-S4, Branch `feat/intent-routing-collisions` | task-1 bis task-7 | alle `Verification:` grün beobachtet; Zahl der offenen Einträge im PR-Text; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Paare finden | senior-developer | P4 | — | — | — | `feat: find routing trigger collisions` |
| 2 | Einträge, Bewertung, Baseline | senior-developer | P4 | task-1 | — | — | `feat: add routing collision baseline` |
| 3 | Aufrufer umstellen, Altes löschen | developer | P4 | task-2 | — | — | `refactor: replace keyword overlap check` |
| 4 | Projekt-Einträge und Speichern | developer | P4 | task-3 | — | — | `feat(admin): check collisions on save` |
| 5 | UI | developer | P4 | task-4 | — | — | `feat(admin-ui): show and accept collisions` |
| 6 | Doku | documenter | P4 | task-5 | — | — | `docs: describe routing collisions` |
| 7 | Push und PR | git | P4 | task-6 | — | — | — |

### Task 1: Paare finden

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/consistency/routing_collisions.py` — `Collision`, `find_collisions`
- Create: `tests/test_routing_collisions.py` — Regelmatrix
- Modify: `scripts/lib/pipelines.py` — `effective_signal_pipelines`
**Interfaces:** IC-9, AC-22. **Produces:** `find_collisions`, `effective_signal_pipelines`. **Consumes:** `match_triggers`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py` → vorher `ModuleNotFoundError`, danach grün
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py` → vorher ImportError (Modul fehlte), danach 10 passed; Framework-Lauf 0,89 s (< 1 s, kein lru_cache nötig)

- [x] Step 1: Test schreiben (rot)

```python
# tests/test_routing_collisions.py
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.consistency import routing_collisions as rc  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402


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
```

- [x] Step 2: Umsetzen

```python
@dataclass(frozen=True)
class Collision:
    """Two triggers of different owners that overlap (IC-9)."""

    rule: str
    left: tuple[str, str]
    right: tuple[str, str]

    @property
    def pair(self) -> str:
        return " ~ ".join(f"{owner}:{trigger}" for owner, trigger in (self.left, self.right))


def _owned_triggers(model, pipelines) -> list[tuple[str, str]]:
    owned = [(role, trigger) for role, info in model.roles.items()
             if (info.get("routing") or {}).get("addressability", "keyword") == "keyword"
             for trigger in (info.get("routing") or {}).get("triggers") or []]
    return sorted(owned + [(f"pipeline:{name}", signal) for name, pipeline in pipelines.items()
                           for signal in pipeline.get("signal_keywords") or []])


def find_collisions(model, pipelines) -> list[Collision]:
    """Every overlapping trigger pair of different owners, strongest rule only."""
    found = []
    for left, right in itertools.combinations(_owned_triggers(model, pipelines), 2):
        if left[0] != right[0]:
            rule = match_triggers(left[1], right[1])
            if rule:
                found.append(Collision(rule, left, right))
    return found
```

Im Projektumfang zählt nur, wer Ziel ist: Der Aufrufer übergibt ein Modell, dessen `roles` auf `model.targets` eingeschränkt sind (`dataclasses.replace`). Dauert der Framework-Lauf über eine Sekunde, bekommt `_words` in `scripts/lib/routing_text.py` ein `functools.lru_cache`; sonst nicht.

- [x] Step 3: `effective_signal_pipelines` in `pipelines.py`: `load_quality_pipelines` → `apply_overrides` mit `config["quality-pipelines"]` → `se-`-Pipelines nur bei `se-focus` → nur Listen als `stages` → `filter_pipelines_by_active_set` → nur mit Signalen. Das ist die Logik aus `filter_effective_pipelines` in `scripts/gen_routing_llm_eval_catalog.py`; das Skript ruft ab jetzt diese Funktion auf, bis Etappe 5 es löscht. Ein Test vergleicht beide Ergebnisse für dieses Repo.
- [x] Step 4: Test grün, commit

### Task 2: Einträge, Bewertung, Baseline

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/consistency/routing_collisions.py` — Bewertung, Baseline, `--write`
- Modify: `scripts/lib/consistency/template_rubric.py` — `load_baseline_entries`, `load_baseline` nutzt sie
- Create: `config/routing/collision-baseline.yaml` — gemessen
- Modify: `tests/test_routing_collisions.py` — Einträge und Pin
**Interfaces:** IC-9, DECISION 5, AC-23, AC-25. **Produces:** `check_routing_collisions`, `is_resolved`, `load_collision_baseline`. **Consumes:** Task 1.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py tests/test_template_rubric_lint.py` → vorher fehlt `check_routing_collisions`, danach grün
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py tests/test_template_rubric_lint.py` → vorher 18 failed/522 passed/116 skipped, danach 540 passed/116 skipped; `python3 scripts/lib/consistency/routing_collisions.py --write` → Exit 0, 629 Paare (exact 4, token 78, substring 547), offen 1/78/547, idempotent

- [x] Step 1: Tests schreiben (rot)

```python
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


OPEN_BASELINE_ENTRIES = {"exact": 0, "token": 0, "substring": 0}   # set from the measured file


def test_framework_baseline_is_current_and_does_not_grow():
    findings = rc.framework_collision_findings(_ROOT)
    assert [f.severity for f in findings] == [Severity.INFO], [f.message for f in findings[:5]]
    assert rc.open_entry_counts(_ROOT) == OPEN_BASELINE_ENTRIES
```

Die drei Nullen ersetzt Step 4 durch die gemessenen Zahlen. Bis dahin ist genau dieser Test rot.

- [x] Step 2: Bewertung

```python
_SEVERITY = {
    "framework": {"exact": "ERROR", "token": "ERROR", "substring": "WARNING"},
    "validate": {"exact": "ERROR", "token": "WARNING", "substring": "INFO"},
    "sync": {"exact": "WARNING", "token": "INFO", "substring": None},
    "admin": {"exact": "ERROR", "token": "WARNING", "substring": "WARNING"},
}


def _routing(model, owner: str) -> Mapping[str, Any]:
    return (model.roles.get(owner) or {}).get("routing") or {}


def is_resolved(collision, entry, model) -> bool:
    """Whether the data really back the reason an entry names."""
    (left, _), (right, _) = collision.left, collision.right
    kind = entry.get("resolved_by")
    if kind == "accepted":
        return bool(str(entry.get("reason") or "").strip())
    if kind == "not_for":
        return any(case.get("delegate_to") == other
                   for owner, other in ((left, right), (right, left))
                   for case in _routing(model, owner).get("not_for") or [])
    if kind == "priority" and not any(o.startswith("pipeline:") for o in (left, right)):
        return (_routing(model, left).get("priority") or 50) != (
            _routing(model, right).get("priority") or 50)
    return False
```

`check_routing_collisions`:

1. Paare suchen; im Projekt bleiben nur Paare, bei denen mindestens ein `(besitzer, trigger.casefold())` nicht in `stock` steht.
2. Kein Eintrag: Befund nach `_SEVERITY`; die Meldung nennt beide Besitzer, beide Trigger, die Regel und den fertigen Eintragstext.
3. Eintrag ohne `resolved_by`: im Framework offen, gezählt für die Summenzeile; im Projekt ungültig (ERROR bei `validate` und `admin`, WARNING bei `sync`).
4. Eintrag mit `resolved_by`, aber `is_resolved` falsch: `routing.collision-baseline`, gleicher Schweregrad wie in Punkt 3, im Framework ERROR.
5. Eintrag ohne zugehöriges Paar oder doppelter Eintrag: im Framework ERROR, im Projekt WARNING.
6. Im Framework genau eine INFO-Zeile mit den Zahlen je Regel.

Ergebnis sortiert nach Schweregrad, dann Paar.

- [x] Step 3: `load_baseline_entries(path, label, required=…)` zieht Lesen, Formprüfung und Fehlerklasse aus `load_baseline`. `load_baseline` ruft sie mit `("rule", "role")` auf; seine Tests bleiben unverändert grün.
- [x] Step 4: Schreiben über `python3 scripts/lib/consistency/routing_collisions.py --write`: Vorhandene Einträge bleiben samt `resolved_by` und `reason`, verschwundene Paare entfallen, neue kommen ohne `resolved_by` dazu, sortiert, eine Zeile je Paar im Fluss-Format. Kopf: erzeugt, nur schrumpfen, Zahl je Regel. Danach `OPEN_BASELINE_ENTRIES` auf die gemessenen Zahlen setzen und die vier früheren Einträge aus `KNOWN_KEYWORD_OVERLAPS` mit ihrer Begründung als `accepted` übernehmen, soweit sie nach der Routen-Korrektur noch bestehen.
- [x] Step 5: Tests grün, commit

### Task 3: Aufrufer umstellen, Altes löschen

**Agent:** developer
**Files:**
- Modify: `scripts/consistency-check.py` — `framework_collision_findings`
- Modify: `scripts/lib/cli_commands.py` — `_handle_validate`, Übergabe an die Sync-End-Prüfungen
- Modify: `scripts/lib/sync_pipeline.py` — Prüfliste
- Modify: `scripts/lib/consistency/active_set_refs.py` — `check_keyword_overlap` und Kennung entfernen
- Modify: `scripts/lib/routing_manifest.py` — Ladefehler der Einträge
- Modify: `scripts/admin-server.py` — `_routing_overlap_findings` ruft `find_collisions` auf
- Modify: `config/known-issues.yaml` — Detektor `{check: routing.collision, source: sync-log}`
- Modify: `tests/test_routing_keyword_overlap_check.py`, `tests/test_routing_priority.py`, `tests/test_sync_end_checks.py`, `tests/test_doctor_runner.py`, `tests/test_doctor_fixtures.py`, `tests/test_known_issues_registry.py`, `tests/test_role_routing_eval_catalog.py` — neue Kennung
- Delete: `tests/test_routing_overlap.py` — ersetzt durch Baseline; der OpenSCAD-Fall zieht nach `tests/test_routing_collisions.py`
**Interfaces:** IC-9, AC-25, AC-26. **Produces:** Befunde auf drei Oberflächen. **Consumes:** Task 2.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py tests/test_sync_end_checks.py tests/test_doctor_runner.py tests/test_doctor_fixtures.py tests/test_known_issues_registry.py tests/test_routing_priority.py tests/test_role_routing_eval_catalog.py` und `python3 scripts/consistency-check.py` → vorher rot, danach grün und 0 ERROR
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_routing_collisions.py tests/test_sync_end_checks.py tests/test_doctor_runner.py tests/test_doctor_fixtures.py tests/test_known_issues_registry.py tests/test_routing_priority.py tests/test_role_routing_eval_catalog.py tests/test_consistency_runner_parity.py tests/test_consistency_checks.py` → 339 passed, 0 ERROR; `python3 scripts/consistency-check.py` → Exit 0, 0 ERROR, 43 WARN, INFO-Zeile `routing.collision: known routing collisions: exact 1, token 78, substring 547`; `python3 scripts/sync.py --validate` → Exit 0; `python3 scripts/sync.py --dry-run` → 0 actions

- [x] Step 1: Tests schreiben (rot)

```python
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
```

„Bugfix“ ist heute Trigger von `developer`. Vor dem Schreiben im Manifest prüfen, ob die Routen-Korrektur ihn geändert hat.

- [x] Step 2: `project_collision_findings` baut `stock` aus `framework_routing_model(root)` und den Signalen aller Framework-Pipelines, liest `routing-overrides.resolved-collisions` und ruft `check_routing_collisions` mit dem auf `targets` eingeschränkten Modell auf.
- [x] Step 3: `_handle_validate` nimmt die Befunde in `_strict_findings` auf und zählt ERRORs wie die übrigen. Der Sync gibt sie über `_log_context_finding` aus. Das Modell kommt wie in Etappe 3 über `extra`. Im Framework-Repo zeigt `--validate` über `consistency-check` nur die INFO-Summenzeile; der Exitcode bleibt 0.
- [x] Step 4: Löschen: `check_keyword_overlap`, `CHECK_KEYWORD_OVERLAP`, `KNOWN_KEYWORD_OVERLAPS`. `tests/test_role_routing_eval_catalog.py` liest die Überschneidungen künftig aus `gen._overlap_index` und prüft gegen `exact`-Paare aus `find_collisions`. Bis Task 4 braucht die Admin-Schreibprüfung noch eine Quelle: `_routing_overlap_findings` ruft ab hier `find_collisions` auf und filtert `rule == "exact"`; `unittest.mock` entfällt schon jetzt. Damit gehört `scripts/admin-server.py` auch zu diesem Task.
- [x] Step 5: Tests grün, commit

### Task 4: Projekt-Einträge und Speichern

**Agent:** developer
**Files:**
- Modify: `scripts/lib/routing_manifest.py` — Schlüssel `resolved-collisions` prüfen
- Modify: `config/project-config.schema.json` — gleicher Schlüssel
- Modify: `scripts/admin-server.py` — `_guard_routing_overrides_write`, `get_model`, `get_preview`
- Modify: `tests/test_admin_routing_api.py`, `tests/test_routing_manifest.py`, `tests/fixtures/topology-golden/schema-property-paths.json` — Fälle
**Interfaces:** IC-9, IC-11, AC-26, AC-31. **Produces:** `collisions` in Modell und Vorschau. **Consumes:** `project_collision_findings`.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py tests/test_routing_manifest.py` → vorher `routing.field-not-allowed` für `resolved-collisions`, danach grün
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py tests/test_routing_manifest.py` → vorher 21 failed/378 passed, danach 399 passed; `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0; `python3 scripts/sync.py --dry-run` → 0 actions

- [x] Step 1: Tests schreiben (rot)

```python
_BUGFIX_PAIR = {"pair": "developer:Bugfix ~ tester:Bugfix", "resolved_by": "accepted",
                "reason": "bewusst"}


def test_new_exact_collision_is_rejected_until_it_is_accepted(tmp_path):
    handler, _captured = _make_handler(tmp_path)
    data = {"roles": {"tester": {"triggers": ["Bugfix"]}}}
    with pytest.raises(ValueError, match="developer:Bugfix ~ tester:Bugfix"):
        _put_routing(handler, data)
    assert not _project_file(tmp_path).exists()
    _put_routing(handler, {**data, "resolved-collisions": [_BUGFIX_PAIR]})
    assert _project_file(tmp_path).exists()


def test_token_collision_is_saved_and_reported(tmp_path):
    handler, captured = _make_handler(tmp_path)
    _put_routing(handler, {"roles": {"tester": {"triggers": ["Bugfix melden"]}}})
    assert captured["status"] == 200
    hints = handler._routing_service().get_model()["collisions"]
    assert {"pair": "developer:Bugfix ~ tester:Bugfix melden", "rule": "token"}.items() <= hints[0].items()


@pytest.mark.parametrize("entries", [
    "x", [{}], [{"pair": "a:b ~ c:d"}], [{"pair": "a:b ~ c:d", "resolved_by": "maybe"}],
    [{"pair": "a:b ~ c:d", "resolved_by": "accepted"}],
])
def test_malformed_project_entries_are_rejected(tmp_path, entries):
    handler, _captured = _make_handler(tmp_path)
    with pytest.raises(ValueError, match="resolved-collisions"):
        _put_routing(handler, {"resolved-collisions": entries})
```

- [x] Step 2: Resolver prüft die Form: Liste von Mappings mit `pair`, `resolved_by` aus drei Werten, `reason` bei `accepted` (Text nach IC-7, höchstens 250 Zeichen), sonst Verletzung `routing.invalid-entry`. Der Schlüssel ist neu, daher ohne Übergangsfrist.
- [x] Step 3: Der Guard weist jeden ERROR der Oberfläche `admin` ab, der im gespeicherten Stand nicht schon besteht. Die Antwort auf ein erfolgreiches Speichern bleibt unverändert; Hinweise liefern `get_model` und `get_preview` im Feld `collisions` als Liste `{pair, rule, left, right, severity, resolvable_by}`. Auch Trigger aus `routing-extensions` und `project-roles` laufen durch dieselbe Prüfung.
- [x] Step 4: `_routing_overlap_findings`, `_routing_overlap_tokens` und `_ROUTING_OVERLAP_LOCK` samt Kommentar entfernen; `get_preview` liefert `lint` aus `project_collision_findings`, damit die vorhandene Anzeige weiter funktioniert.
- [x] Step 5: Tests grün, commit

### Task 5: UI

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` — `viewProjectRouting`
- Modify: `tests/test_admin_routing_api.py` — statische Prüfung
**Interfaces:** IC-11, AC-32. **Produces:** Anzeige und „Überschneidung bestätigen“. **Consumes:** `model.collisions`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py -k collision` → vorher fehlt `collisionBox`, danach grün; Browserprüfung: Paar erscheint an beiden Rollen, Bestätigen und Zurücknehmen per Tastatur
**Beleg:** verified: `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py -k collision` → vorher 1 failed, danach 4 passed; ganze Datei 104 passed; CSP-Hash neu erzeugt (`python3 tests/test_ui_security_csp_1593_1594.py --fix`, `sha256-oG758V+E9rNkBf2u+SJiifCddbQUEHvGYW9BKvmy6IA=`), `tests/test_ui_security_csp_1593_1594.py` → 54 passed
verified: Browserprüfung e2e-tester → Paar an beiden Besitzern, Accept/Withdraw per Tastatur, Reason-Pflicht; Findings F1/F2 (Fokus) behoben, F3 (Withdraw nur mit Trigger-Änderung speicherbar) dokumentiert
verified: Fokus-Fix → `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py -k collision` vorher 2 failed, danach 5 passed; ganze Datei 105 passed; CSP-Hash neu (`python3 tests/test_ui_security_csp_1593_1594.py --fix`, `sha256-eEsyetriDW4Fd5Ajkj1jfzvOSzvS+9gHU+HVCkb6VDU=`), `tests/test_ui_security_csp_1593_1594.py` → 54 passed
verified: Review-F3 → Withdraw für exakte Paare (`rule: exact`) deaktiviert (`disabled`) mit sichtbarem/assistivem Hinweis („Change a trigger first to withdraw.“, `aria-describedby`/`title`), Fokus-/ID-Fix aus `d83363b9` bleibt; Test `test_ui_collision_withdraw_is_disabled_for_exact_pairs` in `tests/test_admin_routing_api.py`, `docs/api/admin-ui-reference.md` aktualisiert
verified: NIT Fokus → blockiertes Withdraw trägt `aria-disabled="true"` statt `disabled` (fokussierbar, Klick-/Enter-Guard `if (withdrawBlocked) return;`), Hinweis `aria-describedby`/`title` bleibt; Test `test_ui_collision_withdraw_is_disabled_for_exact_pairs` angepasst; CSP-Hash neu (`python3 tests/test_ui_security_csp_1593_1594.py --fix`, `sha256-oInTwF/7DMXYPur8iu5qecDUYbwfpAjpeeeKnGgWWNk=`)

- [x] Step 1: Test schreiben (rot): Ansicht enthält `collisionBox(`, den Knopftext `Accept overlap`, ein Eingabefeld mit verknüpfter Beschriftung und kein `innerHTML`.
- [x] Step 2: Umsetzen

```javascript
  const resolved = () => overrides["resolved-collisions"] || [];
  const setResolved = (list) => {
    if (list.length) overrides["resolved-collisions"] = list;
    else delete overrides["resolved-collisions"];
    edited();
  };
  // Shown at both owners; only a pair with a project trigger can be accepted here.
  const collisionBox = (name) => el("ul", { class: "field-help" },
    (model.collisions || []).filter(c => c.left[0] === name || c.right[0] === name).map(c => {
      const other = c.left[0] === name ? c.right : c.left;
      const entry = resolved().find(r => r.pair === c.pair);
      const label = `${c.rule}: overlaps ${other[0]} ("${other[1]}")`;
      return el("li", {}, [label, " ", el("button", { type: "button", class: "btn btn-ghost",
        "aria-label": `${entry ? "Withdraw acceptance" : "Accept overlap"} — ${c.pair}`,
        onclick: () => entry
          ? setResolved(resolved().filter(r => r !== entry))
          : askReason(c.pair, reason => setResolved(
              [...resolved(), { pair: c.pair, resolved_by: "accepted", reason }])),
      }, [entry ? "Withdraw" : "Accept overlap"])]);
    }));
```

`askReason(pair, onSave)` nutzt den vorhandenen Dialog-Helfer aus „Add pipeline“ (Name vor dem Schreiben nachsehen) mit Pflichtfeld „Reason“; ein leerer Text schließt den Dialog nicht. Der Fokus kehrt zum auslösenden Knopf zurück (`focusControl`).

- [x] Step 3: Test grün, Browserprüfung durch `e2e-tester`, commit

### Task 6: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/api/admin-ui-reference.md` — `collisions`, `resolved-collisions`
- Modify: `docs/guides/framework-reference.md` — Kollisionen lesen und lösen
- Modify: `docs/api/cli-reference.md` — neuer ERROR in `--validate`
- Modify: `CHANGELOG.md` — Migrationshinweis
- Modify: `docs/plans/2027-01-01-intent-routing-stage-4-plan.md` — Checkboxen und Belege
**Interfaces:** Migration, Zeile Stufe 4. **Produces:** Doku. **Consumes:** Task 2 bis 5.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0
**Beleg:** verified: `python3 scripts/consistency-check.py` → Exit 0, 0 ERROR, 43 WARN; `python3 scripts/sync.py --validate` → Exit 0; `python3 scripts/sync.py --dry-run` → Exit 0, 0 actions; `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/pytest-s4-t6 tests/test_known_issues_registry.py tests/test_docs_consistency_cli_flags.py` → 68 passed, `tests/test_consistency_checks.py` → 16 passed; Probe-Projekt `/var/tmp/s4-t6-probe` mit `routing-overrides.roles.tester.triggers: ["Bugfix"]`: Sync → Exit 0 mit WARNUNG `routing.collision: exact collision: 'developer':'Bugfix' ~ 'tester':'Bugfix'`, `--validate` → Exit 1 mit ERROR `routing.collision`; mit Eintrag `developer:Bugfix ~ tester:Bugfix` (`resolved_by: accepted`, Begründung nicht leer) → `--validate` Exit 0

- [x] Step 1: Regeln, Schweregrade, Eintragsformat mit Beispiel; Warnung, dass `--validate` bei eigenen exakten Kollisionen scheitert, samt beiden Auswegen
- [x] Step 2: Befehle ausführen, Ergebnis notieren, commit

### Task 7: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S4. **Consumes:** alle Commits.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P4
**PR:** PR-S4
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün
**Beleg:** verified: `gh pr checks 1892` → alle Pflichtprüfungen grün (`test 3.9`/`3.12`, `subprocess-shard`, `validate`, `validate-gate`, `orchestration-gate`, `scenarios`, `issue-hygiene`, `Repowise review`; `refresh-durations` skipping); `gh pr view 1892` → state OPEN, mergeable MERGEABLE, mergeStateStatus CLEAN, head `63d62954`
verified: Etappe 4 wurde laut Nutzerauftrag auf dem bestehenden Branch `feat/intent-routing-manifest` (PR #1892, Etappen 2+3+4) gestapelt statt auf eigenem Branch `feat/intent-routing-collisions`/PR-S4 — kein Rebase, kein Force-Push, kein Merge
verified: Commit `63d62954` entfernt die veralteten `.test_durations`-Einträge der gelöschten `tests/test_routing_overlap.py` und baut `framework_routing_model` ohne zweiten `compute_active_set`-Aufruf (Ursache des roten `test_active_set_consumers_identity`)

- [x] Step 1: Branch aktualisieren, Baseline nach dem Rebase neu messen, pushen, PR mit den drei gemessenen Zahlen öffnen; kein Merge ohne Freigabe

## Review Focus

1. **Trigger mit `~` oder `:`:** Der Paartext ist nur ein Schlüssel und wird nie zerlegt. Vergleiche laufen über den ganzen Text.
2. **Bestand nach Text, nicht nach Quelle:** Ein Override, der Framework-Trigger wiederholt, darf nichts melden.
3. **Rebase:** Jeder andere PR, der Trigger ändert, macht die Baseline veraltet. Der Fehlertext nennt den Schreibbefehl.
4. **Dreifachbesitz:** Gehört derselbe Trigger drei Rollen, sind es drei Paare und drei Einträge.
5. **Skill-Rollen im Framework-Umfang:** zählen mit, auch wenn sie in keinem Projekt aktiv sind.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Probe-Projekt mit `tester: [Bugfix]`: Sync läuft mit WARNING, `--validate` endet mit Exit 1, mit Eintrag Exit 0.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`; keine parallelen Tasks.
- AC-22, 23, 25, 26 haben je genau einen Haupttask (Tabelle in der Übersicht).
- Abweichung zur Spec-Dateiliste: `known-issues.yaml` und Doctor-Tests kommen dazu, weil sie die alte Kennung nennen.
- Nicht geprüft: Laufzeit des Vergleichs; gemessene Zahl der Paare.
