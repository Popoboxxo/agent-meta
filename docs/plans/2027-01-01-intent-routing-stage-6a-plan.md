---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappe 6a (Spezialisten im Review) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
**Goal:** Reviews bekommen passende Prüfer nach den geänderten Dateien, in Pipelines und bei direkten Aufträgen.

**Architecture:** Auswahlen und Pfadgruppen stehen im Manifest. Ein reines Modul `routing_selection.py` prüft sie, wertet sie aus und rendert `_selections.md`. Pipelines verweisen mit `select` und `rework_from` darauf. Der Orchestrator liest die Datei nur bei Bedarf.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-10, IC-12, IC-13, IC-16, Stufe 6a)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | `select: review`, `rework_from`, `_selections.md`, Kontrollskript; `reviewers.yaml` verschwindet |
| Hängt ab von | 1c (gemergt), 2, 3, 5 sowie V2 und V3. Etappe 4 ist keine Bedingung |
| PR #1885 | gemergt (324842ac): Task 9 nutzt den gesperrten Schreibweg |
| Issues | keins zugeordnet |
| AC | 28, 32 (neue Felder und Auswahlprüfung, Task 9), 33, 34 (`pick: all`), 35 (`pick: all`), 36, 37 (Fälle 1–5, 13, 17, 18, 21, 22, Migrationsfall), 39, 40, 46 (Reviewer), 53 (Rest), 54, 55, 57–60 (`select`, `rework_from`), 61 (Projekt-Auswahl und fehlende Auswahl), 62, 65 (ohne C4) |
| Budget (IC-10) | höchstens 250 Bytes am Orchestrator des engsten Providers |
| Risiko | hoch: Reviews verhalten sich in Projekten mit aktiven Spezialisten ohne Zutun anders und kosten mehr Läufe. Die Mischregeln für Overrides sind fehleranfällig |
| Aufwand | XL, rund 32 Dateien, etwa 18 bis 24 Agentenläufe, 11 Tasks |
| Rückweg | je Projekt `quality-pipelines.overrides.<p>.stages.<id>.select: null` oder `disable-rules`; insgesamt Git-Revert |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- `feature-lifecycle` bekommt keine Review-Stage. Nur ihre Beschreibung wird berichtigt (Entscheidung 12).
- Keine Funktion dieser Etappe nimmt einen Anfragetext entgegen (Entscheidung 11).
- `pick: one`, `matrix`, `fallback` und `complexity` weist die Prüfung bis 6b ab.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.
- Kein neuer Pin in `tests/test_context_budgets.py` ohne Zustimmung des Nutzers.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/path_glob.py`, `tests/test_path_glob.py` | Glob-Abgleich mit `{a,b}` | 2 |
| Modify `scripts/lib/secret_scan_allow.py` | nutzt das neue Modul, ohne Gruppen | 2 |
| Create `scripts/lib/routing_selection.py`, `tests/test_routing_selection.py` | Prüfen, Auswerten, Rendern | 3, 4 |
| Modify `config/routing/manifest.yaml`; Delete `config/routing/reviewers.yaml` | `selections.review`, `path-groups` | 3 |
| Modify `scripts/lib/routing_source.py`, `scripts/lib/routing_manifest.py` | neue Modellfelder | 3 |
| Modify `scripts/lib/routing_fragments.py`, `config/project-config.schema.json` | Regeln aus Skill, Plugin, Projekt | 5 |
| Modify `scripts/lib/pipelines.py`, `config/role-defaults.yaml` | `select`, `rework_from`, Marken | 6 |
| Modify `scripts/lib/{config,agent_sync,cli_commands,sync_pipeline,external_tools_drift}.py` | Aufrufer, `_selections.md`, Warnungen | 6, 7 |
| Modify `agents/1-generic/{orchestrator,code-reviewer,database-reviewer}.md`; Create `scripts/select_specialists.py` | Nutzungsregeln, Kontrolle | 7 |
| Modify `scripts/lib/routing_scenarios.py`, `tests/routing-llm-eval/roles/catalog.manual.yaml` | Kategorie `selection` | 8 |
| Modify `scripts/admin-server.py`, `docs/ui/admin-ui.html` | Auswahl je Stage, Nutzerliste, Dateiprüfung | 9 |
| Modify Doku, CHANGELOG | Anpassung | 10 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `_merge_stage` `scripts/lib/pipelines.py:215`, `apply_overrides` `:231`, `_STAGE_SHAPE` `:689`, `check_pipeline_config` `:779`, `_generate_pipeline_block` `:1463`, `sync_pipeline_detail_files` `:1681`; Aufrufer von `apply_overrides`: `scripts/lib/config.py:6124`, `scripts/lib/agent_sync.py:1427`, `scripts/lib/cli_commands.py` (Test-Repo-Zweig ab `:366`), `scripts/admin-server.py:3448`, `:4571`, `:4575`, `:4620`; Glob in `scripts/lib/secret_scan_allow.py:133-214`; JS-Spiegel `mergeStage` und `FORM_STAGE_KEYS` in `docs/ui/admin-ui.html`. Ein Pipelinename beginnt mit Buchstabe oder Ziffer (`pipelines.py:64`), deshalb stößt `_selections.md` mit keiner Pipeline-Datei zusammen.

## Interfaces

**Konsumiert:** `load_routing_manifest`, `framework_routing_model`, `collect_sources`, `_ENVELOPE`, `load_scenarios`, `check_scenarios`, `_locked_project_config` (PR #1885), `_finish_checked_save`.

**Produziert:**

```python
# scripts/lib/path_glob.py
def glob_error(pattern: Any, *, groups: bool = False) -> str | None: ...
def expand_groups(pattern: str) -> tuple[str, ...]: ...        # {a,b}; höchstens 3 Gruppen, nicht verschachtelt
def matches_glob(pattern: str, rel_path: str, *, groups: bool = False) -> bool: ...

# scripts/lib/routing_selection.py
@dataclass(frozen=True)
class SelectionResult:                                          # Felder nach IC-12
    roles: tuple[str, ...]
    inactive: tuple[str, ...]
    undecided: tuple[str, ...]
    reasons: Mapping[str, str]
    complexity: str | None

def selection_findings(selections: object, path_groups: object, *, known_roles: Collection[str],
                       source: str, path: str) -> list[str]: ...
def select_specialists(model, selection: str, *, files: Sequence[str],
                       size: str | None = None, complexity: str | None = None) -> SelectionResult: ...
def render_selections(model, pipelines: Mapping[str, Mapping]) -> str: ...
def selection_users(name: str, framework_pipelines: Mapping, project: Mapping) -> list[str]: ...
def path_group_users(name: str, selections: Mapping) -> list[str]: ...

# RoutingModel, neue Felder mit leerem Standardwert
selections: Mapping[str, Mapping]            # {"review": {"pick": "all", "rules": [{"id", "source", ...}]}}
path_groups: Mapping[str, tuple[str, ...]]
security_roles: tuple[str, ...]              # tier-override-policy.security-critical-roles (OE-13)

# scripts/lib/pipelines.py
def apply_overrides(base, overrides, *, reflection_pairs: list = ()) -> dict: ...
def check_pipeline_config(base, overrides, *, known_roles, reflection_pairs,
                          selections: Collection[str] | None = None) -> list[str]: ...
def lost_security_selections(base: Mapping, effective: Mapping, model) -> list[str]: ...
def sync_pipeline_detail_files(..., extra_files: Mapping[str, str] | None = None) -> None: ...
```

6b ergänzt `pick: one`, 8a nutzt `select_specialists`, 8b `selection_users` und `path_group_users`.

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-13 | IC-12 sortiert Sicherheitsrollen zuerst, gibt `select_specialists` aber nur das Modell; `RoutingModel` kennt diese Rollen nicht | A: Feld `security_roles` ergänzen. B: Datei in der Funktion lesen | **A**, die Funktion bleibt rein | 6a | nein |
| OE-15 | „Zuordnung zu Stufen“ legt AC-61 (Auswahl, Pfadgruppe) in 6a. Die Löschwege für das Manifest entstehen laut IC-14 erst in 8b | A: 6a schützt Projekt-Auswahlen und den Sync, 8b die Manifest-Einträge. B: Löschweg vorziehen | **A** | 6a, 8b | nein |
| OE-16 | In diesem Repo sind laut IC-12 alle fünf Review-Spezialisten inaktiv. Ab 6a warnt hier jeder Sync wegen `security-auditor` | A: Warnung hinnehmen. B: nur `security-auditor` aktivieren, kostet Läufe und eine Routing-Zeile. C: alle fünf aktivieren | **A** für 6a; B als eigener kleiner Auftrag nach Messung des Budgets | 6a | nein |

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1 und 2"] --> W2["Welle 2: Task 3"] --> W3["Welle 3: Task 4 und 5"] --> W4["Welle 4: Task 6"] --> W5["Welle 5: Task 7"] --> W6["Welle 6: Task 8 und 9"] --> W7["Welle 7: Task 10, dann 11"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1, task-2 | task-1, task-2 | — | 2 |
| 2 | task-3 | — | — | 1 |
| 3 | task-4, task-5 | task-4, task-5 | — | 2 |
| 4 | task-6 | — | — | 1 |
| 5 | task-7 | — | — | 1 |
| 6 | task-8, task-9 | task-8, task-9 | — | 2 |
| 7 | task-10 | — | — | 1 |
| 8 | task-11 | — | — | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P6a | PR-S6a, Branch `feat/intent-routing-reviewers` | task-1 bis task-11 | alle `Verification:` grün beobachtet; Budget vorher und nachher im PR-Text; offene Befunde: keine |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Budget messen | tester | P6a | — | task-2 | — | — |
| 2 | Glob-Modul | developer | P6a | — | task-1 | — | `refactor: share the path glob matcher` |
| 3 | Auswahl-Daten und Prüfung | senior-developer | P6a | task-1, task-2 | — | — | `feat: add specialist selections to the manifest` |
| 4 | Auswertung und `_selections.md` | senior-developer | P6a | task-3 | task-5 | — | `feat: select review specialists by path` |
| 5 | Fragmente und Abschalten | developer | P6a | task-3 | task-4 | — | `feat: let fragments extend selections` |
| 6 | Pipeline-Felder und Mischregeln | senior-developer | P6a | task-4, task-5 | — | — | `feat: support select and rework_from in stages` |
| 7 | Ausgabe, Templates, Kontrollskript | senior-developer | P6a | task-6 | — | — | `feat: run review specialists before the code review` |
| 8 | Selection-Fälle | tester | P6a | task-7 | task-9 | — | `test: add specialist selection scenarios` |
| 9 | Admin-API und UI | developer | P6a | task-7 | task-8 | — | `feat: edit stage selections in the admin ui` |
| 10 | Doku | documenter | P6a | task-8, task-9 | — | — | `docs: describe review specialists` |
| 11 | Push und PR | git | P6a | task-10 | — | — | — |

### Task 1: Budget messen

**Agent:** tester
**Files:**
- Modify: — (nur Messung, Ergebnis unter „Messung“ und im PR-Text)
**Interfaces:** IC-10, OE-8, AC-28. **Produces:** Bytes frei je Provider. **Consumes:** —
**Depends on:** —
**Parallel with:** task-2
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `python3 scripts/measure_context_repin.py --profile full` → eine Zahl je Provider; `python3 -m pytest -p no:homeassistant tests/test_context_budgets.py` → grün

- [x] Step 1: Auf dem Startstand messen. Frei ist die Grenze aus `_ceiling(_IST_FULL[…])` minus Messwert. Notieren: `gemessen: <provider> ist=<n> grenze=<n> frei=<n>` für alle Provider. Der kleinste Wert zählt.
- [x] Step 2: Entscheiden:

| Frei beim engsten Provider | Folge |
|---|---|
| mindestens 400 (250 für 6a, 150 für 6b) | weiter |
| 250 bis 399 | 6a starten; Nutzer informieren, dass 6b nach OE-8 zuerst bei Etappe 7 spart |
| unter 250 | stoppen; Nutzerentscheidung OE-8 |

- [x] Step 3: Reicht es in Task 7 nicht, gilt die Reihenfolge aus IC-10: (1) Satz kürzen, (2) keine Marken je Stage, `_selections.md` listet die Stages auf, (3) Einsparung E aus 1b zulasten von Etappe 7, (4) Nutzer über einen neuen Pin entscheiden lassen. Jeder Schritt wird gemessen und im PR genannt.

### Task 2: Glob-Modul

**Agent:** developer
**Files:**
- Create: `scripts/lib/path_glob.py` — umgezogene Funktionen, Gruppen
- Modify: `scripts/lib/secret_scan_allow.py` — importiert sie
- Create: `tests/test_path_glob.py` — Verträge
**Interfaces:** IC-12 (Muster). **Produces:** `glob_error`, `expand_groups`, `matches_glob`. **Consumes:** —
**Depends on:** —
**Parallel with:** task-1
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** RVW-09
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_path_glob.py tests/test_import_acyclicity.py` und die vorhandenen Tests des Secret-Scans (`git grep -l secret_scan_allow -- tests`) → vorher `ModuleNotFoundError`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_path_glob.py
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib.path_glob import expand_groups, glob_error, matches_glob  # noqa: E402


@pytest.mark.parametrize("pattern,path,expected", [
    ("**/*.{tsx,css}", "src/ui/Form.tsx", True),
    ("**/*.{tsx,css}", "Form.css", True),                 # ** matches zero directories
    ("**/*.{tsx,css}", "src/ui/Form.ts", False),
    ("**/.env*", ".env.local", True),                     # leading dot is an ordinary character
    ("**/{auth,login}[A-Z.]*", "src/authService.ts", True),
    ("**/{auth,login}[A-Z.]*", "src/author.ts", False),
    ("**/{a,b}{_,-}{c,d}.py", "x/b-c.py", True),
    ("docs/**", "docs", True),
])
def test_groups_match(pattern, path, expected):
    assert matches_glob(pattern, path, groups=True) is expected


def test_expansion_is_the_product():
    assert expand_groups("{a,b}/{c,d}") == ("a/c", "a/d", "b/c", "b/d")


@pytest.mark.parametrize("pattern", [
    "../x", "/abs", "a/{b,{c,d}}", "a/{b", "a/b}", "{{x}}", "a/{b,}", "a/{b/c,d}",
    "{a,b}{a,b}{a,b}{a,b}", "a b", "a/[a-z]x", "ä/*.py", 3, "",
])
def test_invalid_group_patterns_are_named(pattern):
    assert glob_error(pattern, groups=True)


def test_secret_scan_still_reads_braces_literally():
    """Widening the allow-list syntax would weaken the secret scan."""
    assert matches_glob("tests/{a,b}.py", "tests/a.py") is False
    assert matches_glob("tests/{a,b}.py", "tests/{a,b}.py") is True
```

- [x] Step 2: `_has_literal`, `_glob_error`, `_match_segments`, `_matches_glob`, `_normalize_rel_path` unverändert umziehen. `secret_scan_allow.py` importiert sie unter den alten Namen, damit Aufrufer und Tests gleich bleiben. Der Secret-Scan behandelt `{` heute als normales Zeichen; das bleibt so.

```python
_GROUP = re.compile(r"\{([^{}/]*)\}")


@lru_cache(maxsize=512)
def expand_groups(pattern: str) -> tuple[str, ...]:
    """Every pattern a ``{a,b}`` pattern stands for, in reading order."""
    match = _GROUP.search(pattern)
    if match is None:
        return (pattern,)
    head, tail = pattern[:match.start()], expand_groups(pattern[match.end():])
    return tuple(head + option + rest for option in match.group(1).split(",") for rest in tail)


def matches_glob(pattern: str, rel_path: str, *, groups: bool = False) -> bool:
    patterns = expand_groups(pattern) if groups else (pattern,)
    return any(_matches_glob(single, rel_path) for single in patterns)
```

`glob_error(..., groups=True)` prüft zuerst Zeichensatz (die Klassen `[A-Z]` und `[A-Z.]` vorher entfernen), Klammerpaare, höchstens drei Gruppen und leere Teile. Danach läuft die vorhandene Prüfung über jedes Ergebnis von `expand_groups`; der erste Grund gilt.

- [x] Step 3: Das größte Muster ergibt rund 180 Einzelmuster. 500 Pfade gegen alle Gruppen einmal messen und notieren. Ist es spürbar langsam, den Cache von `_match_segments` vergrößern, nicht das Muster ändern.
- [x] Step 4: Tests grün, commit

### Task 3: Auswahl-Daten und Prüfung

**Agent:** senior-developer
**Files:**
- Modify: `config/routing/manifest.yaml` — `selections.review`, `path-groups` wörtlich nach IC-12
- Delete: `config/routing/reviewers.yaml` — abgelöst
- Create: `scripts/lib/routing_selection.py` — `selection_findings`
- Modify: `scripts/lib/routing_source.py` — Leser erlaubt `selections`, `path-groups`
- Modify: `scripts/lib/routing_manifest.py` — Modellfelder, Befunde weiterreichen
- Create: `tests/test_routing_selection.py` — Feldregeln, Pfadtreffer
- Modify: `tests/test_review_fleet.py`, `tests/test_artifact_locations_templates.py` — prüfen Manifest statt `reviewers.yaml`
**Interfaces:** IC-12, AC-33, AC-34 (Feldregeln), AC-39 (`reviewers.yaml`), AC-65 ohne C4. **Produces:** `RoutingModel.selections`, `.path_groups`, `.security_roles`. **Consumes:** `glob_error`, `text_problem`.
**Depends on:** task-1, task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_review_fleet.py tests/test_artifact_locations_templates.py tests/test_routing_manifest.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_routing_selection.py
import inspect
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib import routing_selection as rs  # noqa: E402
from lib.path_glob import matches_glob  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402

KNOWN = {"ui-reviewer", "security-auditor", "code-reviewer", "orchestrator"}
RULE = {"id": "ui", "paths": ["**/*.css"], "roles": ["ui-reviewer"]}


def _findings(*rules):
    return rs.selection_findings({"review": {"pick": "all", "rules": list(rules)}}, {},
                                 known_roles=KNOWN, source="framework", path="selections")


def test_valid_rule_has_no_finding():
    assert _findings(RULE) == []


@pytest.mark.parametrize("change,text", [
    ({"id": "UI"}, "id"),
    ({"paths": ["../x"]}, "paths"),
    ({"paths": ["**/*.css"] * 11}, "paths"),
    ({"paths": []}, "paths"),
    ({"path-groups": ["nope"]}, "path-groups"),
    ({"sizes": ["XS"]}, "sizes"),
    ({"complexity": ["C1"]}, "complexity"),             # only with pick: one
    ({"when": "x"}, "when"),
    ({"roles": []}, "roles"),
    ({"roles": ["nobody"]}, "nobody"),
    ({"roles": ["orchestrator"]}, "orchestrator"),
    ({"extra": 1}, "extra"),
])
def test_invalid_rule_fields_are_named(change, text):
    found = _findings({**RULE, **change})
    assert len(found) == 1 and text in found[0] and found[0].startswith("routing.")


def test_rule_without_condition_duplicates_and_too_many_are_rejected():
    assert "condition" in _findings({"id": "ui", "roles": ["ui-reviewer"]})[0]
    assert "duplicate" in _findings(RULE, RULE)[0]
    assert _findings(*({**RULE, "id": f"r{n}"} for n in range(21)))


SENSITIVE = """permissions.py authentication.py authorization.py sessions.py tokens.py passwords.py
oauth2.py authService.ts loginForm.tsx user_auth_service.py useAuth.ts encryption.py authenticate.ts
authz.py oauth2Client.ts permissionsService.ts secretsManager.ts apiKeys.ts api_keys.py migration.py
rbacService.ts aclMiddleware.ts user_credentials.py credential.py authentication/x.py jwt/x.py
tokens/x.css db/migrate/001_add.rb alembic/versions/ab12_add.py""".split()
DELIVERY = """Pipfile Pipfile.lock .npmrc bun.lockb .circleci/config.yml requirements/dev.txt
api.Dockerfile .agent-meta .gitmodules package-lock.json .github/workflows/ci.yml""".split()


def _in(group, path):
    patterns = framework_routing_model(ROOT).path_groups[group]
    return any(matches_glob(p, path, groups=True) for p in patterns)


@pytest.mark.parametrize("path", SENSITIVE)
def test_sensitive_paths(path):
    assert _in("sensitive", path) and _in("sensitive", f"src/deep/{path}")


@pytest.mark.parametrize("path", ["AuthorCard.tsx", "author.py", "tokenizer.py", "src/orders/service.py"])
def test_harmless_paths(path):
    assert not _in("sensitive", path)


@pytest.mark.parametrize("path", DELIVERY)
def test_delivery_paths_are_not_sensitive(path):
    assert _in("delivery", path) and not _in("sensitive", path)


def test_every_shipped_pattern_has_a_hit_and_a_miss():
    """AC-65: one table row per pattern; a new pattern without a row fails."""
    groups = framework_routing_model(ROOT).path_groups
    assert set(PATTERN_CASES) == {p for group in groups.values() for p in group}
    for pattern, (hit, miss) in PATTERN_CASES.items():
        assert matches_glob(pattern, hit, groups=True) and not matches_glob(pattern, miss, groups=True)


def test_old_reviewer_matrix_is_gone():
    assert not (ROOT / "config" / "routing" / "reviewers.yaml").exists()
```

`PATTERN_CASES` ordnet jedem Muster aus IC-12 ein Paar (Treffer, Nicht-Treffer) zu, etwa `"**/*.{proto,graphql}": ("api/user.proto", "api/user.py")`.

- [x] Step 2: `selection_findings` liefert `"<code>: <quelle>: <pfad>: <text>"` mit `routing.invalid-entry`, `routing.unknown-role`, `routing.field-not-allowed`. Grenzen aus IC-12: höchstens 20 Regeln je Auswahl und Quelle, 1–10 Muster, 1–5 Rollen, 2–60 Zeichen in `when`, Framework-Gruppen höchstens 25 Muster. Namen von Auswahlen und Gruppen folgen der Regel für `id`.
- [x] Step 3: `framework_routing_model` prüft und füllt die drei Felder. Im Modell trägt jede Regel zusätzlich `source: framework`. Der Hinweis auf lange Reports mit `{{ARTIFACT_REVIEWS_DIR}}` aus `reviewers.yaml` zieht in den Kopfkommentar des Abschnitts und in die Nutzungsregeln (Task 4).
- [x] Step 4: Die zwei vorhandenen Testdateien auf das Manifest umstellen; dieselben Rollen bleiben geprüft.
- [x] Step 5: Tests grün, commit

### Task 4: Auswertung und `_selections.md`

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/routing_selection.py` — `select_specialists`, `render_selections`
- Modify: `tests/test_routing_selection.py` — Auswertung, Rendern
**Interfaces:** IC-12, IC-13, AC-35, AC-36, AC-37 (Fälle 1–5, 13, 17, 18, 21, Migration). **Produces:** beide Funktionen. **Consumes:** Modellfelder aus Task 3.
**Depends on:** task-3
**Parallel with:** task-5
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_selection.py` → vorher `AttributeError: select_specialists`, danach grün

- [x] Step 1: Tests schreiben (rot)

```python
def _model(*inactive):
    model = framework_routing_model(ROOT)
    return replace(model, targets=tuple(t for t in model.targets if t not in inactive))


@pytest.mark.parametrize("files,roles", [
    (["src/ui/Form.tsx"], ("frontend-reviewer", "ui-reviewer")),                       # row 1
    (["db/migrations/0042_add.sql"], ("security-auditor", "database-reviewer")),      # row 2
    (["app/services/billing.py"], ("backend-reviewer",)),                             # row 3
    (["docs/guide.md"], ()),                                                          # rows 4, 18
    (["src/auth/login.ts"], ("security-auditor",)),                                   # row 17
    (["package-lock.json", ".github/workflows/ci.yml"], ("security-auditor",)),       # row 21
    (["db/migrate/001_add.rb"], ("security-auditor", "database-reviewer")),           # migration
    (["alembic/versions/ab12_add.py"], ("security-auditor", "database-reviewer")),
    ([], ()),
])
def test_review_rows(files, roles):
    result = rs.select_specialists(_model(), "review", files=files)
    assert (result.roles, result.inactive, result.complexity) == (roles, (), None)
    assert set(result.reasons) == set(roles)


def test_inactive_specialists_are_reported_not_selected():                            # row 5
    result = rs.select_specialists(
        _model("frontend-reviewer", "ui-reviewer"), "review", files=["src/ui/Form.tsx"])
    assert (result.roles, result.inactive) == ((), ("frontend-reviewer", "ui-reviewer"))


def test_when_rules_stay_undecided_and_the_result_is_stable():
    model = _model()
    rules = [*model.selections["review"]["rules"],
             {"id": "money", "source": "framework", "when": "Zahlungsverkehr", "roles": ["ui-reviewer"]}]
    model = replace(model, selections={"review": {"pick": "all", "rules": rules}})
    files = ["src/auth/login.ts", "app/api/x.py"]
    first = rs.select_specialists(model, "review", files=files)
    assert first.undecided == ("money",) and first.roles == ("security-auditor", "backend-reviewer")
    assert first == rs.select_specialists(model, "review", files=list(files))
    assert "task" not in inspect.signature(rs.select_specialists).parameters


def test_unknown_selection_is_a_value_error():
    with pytest.raises(ValueError, match="nope"):
        rs.select_specialists(_model(), "nope", files=[])


def test_rendered_file_matches_the_rules():
    model = _model("database-reviewer")
    text = rs.render_selections(model, {})
    for rule in model.selections["review"]["rules"]:
        assert text.count(f"`{rule['id']}`") == 1
    assert "Hier nicht aktiv: database-reviewer" in text
    for phrase in ("MISSING_SPECIALISTS", "BLOCKED", "höchstens einmal", "vorläufig", "rework_from"):
        assert phrase in text
    assert len(rs.render_selections(_model(), {}).encode("utf-8")) < 6000


def test_review_request_without_paths():                                              # row 13
    # Without paths nothing is selected; the follow-up run is rule text for the orchestrator.
    assert rs.select_specialists(_model(), "review", files=[]).roles == ()
    assert "ohne Pfade" in rs.render_selections(_model(), {})
    # With named paths row 13 equals row 1.
    assert rs.select_specialists(_model(), "review", files=["src/ui/Form.tsx"]).roles == (
        "frontend-reviewer", "ui-reviewer")
```

- [x] Step 2: Umsetzen

```python
def _matches(model, rule, files, *, every: bool) -> bool:
    patterns = [*rule.get("paths", ()), *(p for group in rule.get("path-groups", ())
                                          for p in model.path_groups[group])]
    if not patterns:
        return True
    hits = [any(matches_glob(p, path, groups=True) for p in patterns) for path in files]
    return bool(hits) and (all(hits) if every else any(hits))


def select_specialists(model, selection, *, files, size=None, complexity=None):
    """Specialists for *files* (IC-12); never looks at a request text."""
    entry = model.selections.get(selection)
    if entry is None:
        raise ValueError(f"unknown selection '{selection}'")
    active, size = set(model.targets), size or "M"
    found, undecided = {}, []
    for rule in entry["rules"]:
        if size not in rule.get("sizes", (size,)) or not _matches(model, rule, files, every=False):
            continue
        if rule.get("when"):
            undecided.append(rule["id"])
            continue
        for role in rule["roles"]:
            found.setdefault(role, rule["id"])
    ordered = sorted(found, key=lambda role: role not in model.security_roles)   # stable
    roles = tuple(role for role in ordered if role in active)
    return SelectionResult(roles, tuple(role for role in ordered if role not in active),
                           tuple(undecided), {role: found[role] for role in roles}, None)
```

Regeln aus Fragmenten bekommen beim Mischen (Task 5) die ID `<quelle>:<id>`, passend zu `disable-rules`. Diese Funktion gibt die ID unverändert weiter.

- [x] Step 3: `render_selections` schreibt Nutzungsregeln, Pfadgruppen und je Auswahl eine Tabelle. Die Nutzungsregeln sind kurze Sätze zu: Spezialisten zuerst, danach Stage-Rolle mit Gesamturteil; Wellen mit `max-parallel-agents`, Sicherheitsrollen zuerst; wer ab Runde 2 läuft; Dateien aus `ARTIFACTS`; `MISSING_SPECIALISTS` ergibt ein vorläufiges Urteil und höchstens einmal einen Nachlauf mit abschließendem `code-reviewer`; weiter fehlende Sicherheitsrolle ergibt `BLOCKED`; Bedeutung von `rework_from`; Review-Auftrag ohne Pfade (der Satz enthält wörtlich „ohne Pfade“: erst `code-reviewer`, dann fehlende Spezialisten, dann abschließend `code-reviewer`; AC-37 Fall 13); inaktive Rollen und ungeprüfte Gebiete im Bericht nennen; Ablage langer Reports.
- [x] Step 4: Tests grün, commit

### Task 5: Fragmente und Abschalten

**Agent:** developer
**Files:**
- Modify: `scripts/lib/routing_fragments.py` — Umschlag, Regeln je Quelle
- Modify: `scripts/lib/routing_manifest.py` — Mischung, `disable-rules`, Warnungen
- Modify: `config/project-config.schema.json` — `routing-extensions.selections`, `.path-groups`, `routing-overrides.selections`
- Modify: `tests/test_routing_fragments.py` — Fragmenttabelle
**Interfaces:** IC-12 (Fragmente), AC-34 (Fragmenttabelle, `pick: all`), AC-36 (neun Rollen), AC-65 (kein Entfernen). **Produces:** Regeln mit `source`; Warnungen `routing.selection-size`, `routing.security-rule-disabled`. **Consumes:** `selection_findings`, `collect_sources`.
**Depends on:** task-3
**Parallel with:** task-4
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** RVW-03, RVW-04, RVW-05
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_routing_manifest.py` → vorher `routing.field-not-allowed` für `selections`, danach grün

- [x] Step 1: Tests schreiben (rot). Die Testdatei stammt aus Etappe 3; Namen ihrer Helfer vor dem Schreiben nachsehen. Je Zeile ein gültiger und ein abgewiesener Fall:

| Quelle | Gültig | Abgewiesen |
|---|---|---|
| Skill | Regel an `review` mit der eigenen Rolle | fremde Rolle; `path-groups`; neue Auswahl |
| Plugin | Regel an `review` mit Framework-Rolle | Projektrolle; `path-groups`; neue Auswahl |
| `routing-extensions` | Regel, neue Auswahl, Muster an `sensitive` | elftes Muster; neue Pfadgruppe; `roles: [orchestrator]` |
| `routing-overrides` | `selections.review.disable-rules: [ui]` und `<quelle>:<id>` | unbekannte ID; `rules` im Override |

```python
def _extension(rule):
    return {"routing-extensions": {"schema": 1, "selections": {"review": {"rules": [rule]}}}}


def _roles(model, path):
    return set(rs.select_specialists(model, "review", files=[path]).roles)


def test_fragments_only_add_reviewers():
    base = _resolve({})
    more = _resolve(_extension({"id": "x-all", "paths": ["**/*.py"], "roles": ["tester"]}))
    for path in ("src/ui/Form.tsx", "app/api/x.py", "src/auth/login.ts", "docs/guide.md"):
        assert _roles(base, path) <= _roles(more, path)
    assert "tester" in _roles(more, "app/api/x.py")


def test_disabled_security_rule_warns():
    model = _resolve({"routing-overrides": {"selections": {"review": {"disable-rules": ["security"]}}}})
    assert _roles(model, "src/auth/login.ts") == set()
    assert any(w.startswith("routing.security-rule-disabled:") for w in model.warnings)


def test_nine_active_roles_warn():
    model = _resolve(_extension({"id": "x-many", "paths": ["**/*.py"],
                                 "roles": ["tester", "validator", "documenter", "explorer"]}))
    assert any(w.startswith("routing.selection-size:") for w in model.warnings)
    assert not any(w.startswith("routing.selection-size:") for w in _resolve({}).warnings)
```

`_resolve` ruft `resolve_routing_model` mit einer Aktivmenge auf, die alle fünf Spezialisten und die vier Zusatzrollen enthält.

- [x] Step 2: `_ENVELOPE` um `selections` und `path-groups` erweitern. `_envelope_problem` verlangt ein nicht leeres `roles`; künftig genügt einer der drei Schlüssel. Ein Umschlag nur mit `schema` bleibt ein Fehler.
- [x] Step 3: Mischen: Regeln anhängen, Muster anhängen, `disable-rules` zuletzt. Eine neue Auswahl aus `routing-extensions` braucht `pick`; `pick: one` weist die Prüfung bis 6b ab.
- [x] Step 4: Ein inaktiver Spezialist ergibt eine INFO-Zeile. Ist `security-auditor` inaktiv und nutzt eine aktive Pipeline `review`, ist es eine WARNING; diese Bedingung wertet Task 7 aus, wo die Pipelines bekannt sind.
- [x] Step 5: Tests grün, commit

### Task 6: Pipeline-Felder und Mischregeln

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/pipelines.py` — Form, Prüfung, Mischregeln, Marken
- Modify: `config/role-defaults.yaml` — `bugfix`, `refactor`, `concept-driven-dev`, Beschreibung von `feature-lifecycle`
- Modify: `scripts/lib/config.py`, `scripts/lib/agent_sync.py`, `scripts/lib/cli_commands.py`, `scripts/admin-server.py` — Aufrufer geben Reflexionspaare und Auswahlen mit
- Modify: `tests/test_pipelines.py`, `tests/test_pipeline_editing.py` — Regeln
**Interfaces:** IC-13, IC-16, AC-39, AC-53 (Rest), AC-58 und AC-59 (neue Felder), AC-61 (fehlende Auswahl), AC-37 (Fall 22). **Produces:** `select`, `rework_from`, `lost_security_selections`. **Consumes:** `RoutingModel.selections`.
**Depends on:** task-4, task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** RVW-07
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_editing.py` → vorher rot (Felder unbekannt), danach grün

- [x] Step 1: Tests schreiben (rot)

```python
_LOOP = {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}
_BASE = {"p": {"stages": [
    {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential", "select": "review"},
    {"id": "review", "agent": "developer", "task": "t", "mode": "loop", "select": "review",
     "rework_from": "fix", "loop": _LOOP}]}}
_PAIRS = [{"id": "own", "generator": "my-dev", "critic": "code-reviewer"}]


@pytest.mark.parametrize("stage,override,select,rework", [
    ("fix", {"agent": "my-dev"}, None, None),
    ("fix", {"agent": "developer"}, "review", None),
    ("fix", {"agent": "my-dev", "select": "review"}, "review", None),
    ("review", {"agent": "code-reviewer"}, "review", "fix"),               # only the critic counts
    ("review", {"loop": {**_LOOP, "max_iterations": 5}}, "review", "fix"),
    ("review", {"loop": {**_LOOP, "critic": "validator"}}, None, "fix"),
    ("review", {"loop": {**_LOOP, "generator": "my-dev"}}, "review", None),
    ("review", {"loop_ref": "own"}, "review", None),
    ("review", {"select": None}, None, "fix"),
])
def test_override_drops_inherited_selection_only_for_another_role(stage, override, select, rework):
    result = apply_overrides(_BASE, {"overrides": {"p": {"stages": {stage: override}}}},
                             reflection_pairs=_PAIRS)
    merged = next(s for s in result["p"]["stages"] if s["id"] == stage)
    assert (merged.get("select"), merged.get("rework_from")) == (select, rework)


@pytest.mark.parametrize("change,text", [
    ({"mode": "fanout"}, "select"), ({"select": "nope"}, "nope"), ({"rework_from": "gone"}, "gone"),
])
def test_invalid_selection_fields_are_findings(change, text):
    stage = {"id": "s", "agent": "developer", "task": "t", "mode": "loop", "loop": _LOOP,
             "select": "review", **change}
    found = check_pipeline_config(
        {"p": {"stages": [stage]}}, {}, known_roles={"developer", "code-reviewer"},
        reflection_pairs=[], selections={"review"})
    assert any(text in finding for finding in found)


_ONLY_FIX = [{"id": "fix", "agent": "developer", "task": "t", "mode": "sequential"}]


@pytest.mark.parametrize("section", [
    {"overrides": {"bugfix": {"stages": {"review": {"select": None}}}}},                     # row 22
    {"overrides": {"bugfix": {"stages": {"review": {"loop": {**_LOOP, "critic": "validator"}}}}}},
    {"overrides": {"bugfix": {"stages": _ONLY_FIX}}},
    {"custom-pipelines": {"bugfix": {"stages": _ONLY_FIX}}},
])
def test_lost_security_review_is_reported(section):
    base = load_quality_pipelines(str(ROOT))
    model = framework_routing_model(ROOT)
    lost = lost_security_selections(base, apply_overrides(base, section), model)
    assert len(lost) == 1 and "bugfix" in lost[0]
    assert lost[0].startswith("routing.security-rule-disabled:")
    assert lost_security_selections(base, base, model) == []
```

- [x] Step 2: `_merge_stage` bekommt die Paare und wendet nach dem vorhandenen Mischen an:

```python
def _loop_role(stage: Mapping, pairs: list, key: str) -> object:
    return (resolve_stage_loop(stage, pairs) or {}).get(key) if stage.get("mode") == "loop" else None


def _stage_role(stage: Mapping, pairs: list) -> object:
    """Who is responsible for the stage: the critic of a loop, else ``agent``."""
    return _loop_role(stage, pairs, "critic") or stage.get("agent")
```

Weicht `_stage_role` vom Framework-Wert ab und fehlt `select` im Override, entfällt das geerbte `select`. Für `rework_from` gilt dasselbe mit `_loop_role(..., "generator")`. Ohne Paare und mit nicht auflösbarem `loop_ref` darf kein Absturz entstehen; eigener Fall.

- [x] Step 3: `_STAGE_SHAPE` um `"select": str, "rework_from": str` erweitern. `check_pipeline_config` meldet: `select` in `parallel_group`, `fanout`, `run_pipeline`; unbekannte Auswahl; `rework_from` außerhalb von `loop`, auf eine fehlende oder die eigene Stage. Eine unbekannte Auswahl in einer wirksamen Pipeline bricht den Sync mit Pipeline und Stage ab, ohne Übergangsfrist: Vor 6a konnte niemand `select` nutzen. `_stage_roles` bleibt unverändert, damit ein fehlender Spezialist keine Pipeline entfernt (AC-35); ein Test hält das fest.
- [x] Step 4: Renderer: Nach der Stage-Zeile steht „Auswahl: `review`“, bei `rework_from` zusätzlich „Nachbesserung: Rolle aus `fix`“. Nur wenn `_selections.md` für den Provider entsteht.
- [x] Step 5: Daten nach IC-13, Tabelle „Änderungen an den Pipelines“, Spalte 6a. `refactor/review` behält `agent: developer`. Die Beschreibung von `feature-lifecycle` verliert das Wort „Review“.
- [x] Step 6: Alle genannten Aufrufer anpassen; die wirksamen Paare liegen in `config.py` (`_effective_pairs`) und `admin-server.py:4548` schon vor. `lost_security_selections` vergleicht Framework-Stand und wirksamen Stand je Pipeline gleichen Namens; abgeschaltete Pipelines zählen nicht. Der Sync ruft sie nur auf, wenn `security-auditor` aktiv ist.
- [x] Step 7: Der Wächter für Stage-Felder in `tests/test_pipeline_editing.py:1318` verlangt für beide Felder je einen Fall; ergänzen.
- [x] Step 8: Tests grün, commit

### Task 7: Ausgabe, Templates, Kontrollskript

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/pipelines.py` — `extra_files` in `sync_pipeline_detail_files`
- Modify: `scripts/lib/sync_pipeline.py`, `scripts/lib/cli_commands.py`, `scripts/lib/external_tools_drift.py` — `_selections.md` schreiben und als eigene Datei erkennen
- Modify: `agents/1-generic/orchestrator.md`, `agents/1-generic/code-reviewer.md`, `agents/1-generic/database-reviewer.md` — Satz, Feld, Verweis
- Create: `scripts/select_specialists.py` — Kontrolle gegen den Diff
- Create: `tests/test_select_specialists_cli.py` — Kontrollskript
- Modify: `tests/test_pipelines.py`, Golden-Dateien — Ausgabe
**Interfaces:** IC-10, IC-13, AC-28, AC-36 (Größe im Projekt), AC-40, AC-54, AC-55. **Produces:** `_selections.md`, Variable `SELECTIONS_PATH`. **Consumes:** `render_selections`.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** RVW-01, RVW-02, RVW-03, RVW-06, RVW-09
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_select_specialists_cli.py tests/test_pipelines.py tests/test_context_budgets.py tests/test_review_fleet.py` und `python3 scripts/sync.py --validate` → vorher rot, danach grün; Zuwachs höchstens 250 Bytes

- [x] Step 1: Tests schreiben (rot)

```python
# tests/test_select_specialists_cli.py
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "ai-providers: [Claude]\nroles: [orchestrator, code-reviewer, security-auditor]\n",
        encoding="utf-8")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "base")
    return tmp_path


def _run(repo, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "select_specialists.py"), *args],
                          cwd=repo, capture_output=True, text=True)


def test_reports_untracked_files_too(repo):
    (repo / "src").mkdir()
    (repo / "src" / "login.py").write_text("x\n", encoding="utf-8")
    result = _run(repo, "--base", "HEAD")
    assert result.returncode == 0, result.stderr
    assert "security-auditor" in result.stdout and "src/login.py" in result.stdout


@pytest.mark.parametrize("args", [
    (), ("--base", "--output=x"), ("--base", "nope"), ("--base", "HEAD", "--task", "x")])
def test_takes_nothing_but_a_git_base(repo, args):
    assert _run(repo, *args).returncode == 2
```

```python
# tests/test_pipelines.py
def test_orchestrator_names_the_selection_file_once_or_never(rendered_orchestrators):
    for provider, (text, has_file) in rendered_orchestrators.items():
        assert text.count("_selections.md") == (1 if has_file else 0), provider


def test_code_reviewer_contract():
    text = (ROOT / "agents/1-generic/code-reviewer.md").read_text(encoding="utf-8")
    assert "MISSING_SPECIALISTS" in text and "{{SELECTIONS_PATH}}" in text
    assert "Domain specialists (after this pass" not in text
    assert "after `code-reviewer` pass" not in text
```

`rendered_orchestrators` ist ein Probe-Sync je Provider nach dem Muster der Fixture `measured` in `tests/test_context_budgets.py:192`.

- [x] Step 2: `sync_pipeline_detail_files` schreibt `extra_files` über `safe_path` und `write_checked` und trägt sie in `now_managed` ein. Aufrufer übergeben `_selections.md`, auch ohne aktive Pipeline mit `select`. Über 6.000 Bytes meldet der Sync `routing.budget` (WARNING); ein Fall mit künstlich vielen Regeln prüft das.
- [x] Step 3: Orchestrator, ein Satz in §3 nach der Match-Reihenfolge, nur bei gesetzter Variable:

```markdown
Direkte Reviews und Stages mit `Auswahl:` → Rollen nach `{{SELECTIONS_PATH}}`.
```

- [x] Step 4: `code-reviewer.md`: Tabelle und Bedingung im Block `<constraints>` durch zwei Sätze ersetzen: Spezialisten laufen vorher, du fasst zusammen und verantwortest das Urteil; Regeln in `{{SELECTIONS_PATH}}`. Im `<output_contract>` kommt `MISSING_SPECIALISTS: <rolle — grund> | none`. Nur bei gesetztem `subagent-shell` ruft er das Skript mit `--base <ref>` auf, sonst vergleicht er die Dateien selbst. Vorher nachsehen, ob es dafür schon eine Template-Variable gibt; sonst aus der Provider-Fähigkeit ableiten, nie aus dem Namen. `database-reviewer.md:46` verweist auf dieselbe Datei.
- [x] Step 5: Skript, rund 40 Zeilen: nur `--base` (Pflicht, `allow_abbrev=False`); Ref per `git rev-parse --verify --quiet --end-of-options` auf einen Commit auflösen; Dateien aus `git diff --name-only -z <commit>` und `git ls-files --others --exclude-standard -z`; Modell für das aktuelle Verzeichnis. Ausgabe je Rolle mit Regel und Dateien, danach inaktive Rollen und offene Regeln. Exit 0, bei Eingabefehlern 2.
- [x] Step 6: Messen wie in Task 1. Zuwachs und genutzten Ausweichschritt notieren.
- [x] Step 7: `python3 scripts/sync.py`; Golden-Dateien nur erneuern, wo der Unterschied gelesen und gewollt ist; Tests grün, commit

### Task 8: Selection-Fälle

**Agent:** tester
**Files:**
- Modify: `scripts/lib/routing_scenarios.py` — Kategorie `selection`
- Modify: `scripts/run_role_routing_eval.py` — Selection-Fälle nie an ein Modell geben
- Modify: `tests/routing-llm-eval/roles/catalog.manual.yaml` — Fälle `s-…`
- Modify: `tests/test_routing_scenarios.py`, `tests/test_role_routing_eval_catalog.py` — Verträge, Obergrenze
**Interfaces:** IC-15, AC-46 (Reviewer). **Produces:** `expected.specialists`, `selection`, `active_roles`. **Consumes:** `select_specialists`, `check_scenarios`.
**Depends on:** task-7
**Parallel with:** task-9
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py` und `python3 scripts/run_role_routing_eval.py --check` → vorher rot, danach grün und Exit 0

- [x] Step 1: Tests schreiben (rot)

```python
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
```

- [x] Step 2: Selection-Fälle brauchen `files` und `expected.specialists`, kein `task`. Sie zählen nicht zur Trigger-Lage. `active_roles` ersetzt für diesen Fall die aktiven Ziele.
- [x] Step 3: Zehn Fälle eintragen:

| ID | Dateien | Erwartet |
|---|---|---|
| s-review-tsx | `src/ui/Form.tsx` | frontend-reviewer, ui-reviewer |
| s-review-migration | `db/migrations/0042_add.sql` | security-auditor, database-reviewer |
| s-review-backend | `app/services/billing.py` | backend-reviewer |
| s-review-docs | `docs/guide.md` | keine |
| s-review-inactive | `src/ui/Form.tsx`, `active_roles: [code-reviewer]` | keine |
| s-review-auth | `src/auth/login.ts` | security-auditor |
| s-review-supply-chain | `package-lock.json`, `.github/workflows/ci.yml` | security-auditor |
| s-review-rails | `db/migrate/001_add.rb` | security-auditor, database-reviewer |
| s-review-alembic | `alembic/versions/ab12_add.py` | security-auditor, database-reviewer |
| s-review-mixed | `src/ui/Form.tsx`, `app/api/x.py` | frontend-reviewer, ui-reviewer, backend-reviewer |

- [x] Step 4: Präfix `s-` erlauben; Obergrenze gepflegter Fälle von 160 auf 170. Ein Test belegt, dass der Runner keinen Selection-Fall in Schätzung oder Modelllauf nimmt.
- [x] Step 5: Tests grün, commit

### Task 9: Admin-API und UI

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` — Nutzer, Schreibprüfung, Modellausgabe, Dateiprüfung
- Modify: `docs/ui/admin-ui.html` — Felder im Pipeline-Editor, lesende Ansicht
- Modify: `tests/test_pipeline_editing.py`, `tests/test_admin_routing_api.py` — Verträge
**Interfaces:** IC-11, IC-16, AC-57 und AC-60 (neue Felder), AC-61 (Auswahl im Projekt), AC-62. **Produces:** `get_model()["selections"]`, `["path_groups"]`, `["selection_users"]`; `POST /api/routing/select`. **Consumes:** `selection_users`, `select_specialists`.
**Depends on:** task-7
**Parallel with:** task-8
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** RVW-08
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py` → vorher rot, danach grün; Browserprüfung nach Step 6

- [x] Step 1: Tests schreiben (rot)

```python
def test_removing_a_used_project_selection_is_409_with_users(api):
    """AC-61; names stages of overrides and own pipelines too (AC-62)."""
    rule = {"id": "x-docs", "paths": ["docs/**"], "roles": ["documenter"]}
    api.write_project(yaml.safe_dump({
        "project": {"name": "demo"},
        "routing-extensions": {"schema": 1, "selections": {"papers": {"pick": "all", "rules": [rule]}}},
        "quality-pipelines": {
            "overrides": {"bugfix": {"stages": {"review": {"select": "papers"}}}},
            "custom-pipelines": {"own": {"stages": [{**STAGE, "mode": "sequential", "select": "papers"}]}}}}))
    before = api.project.read_bytes()
    status, body = api.save_section({"schema": 1, "roles": {"tester": {"triggers": ["X1"]}}},
                                    section="routing-extensions")
    assert status == 409 and body["used_by"] == [
        "quality-pipelines.custom-pipelines.own.stages.s",
        "quality-pipelines.overrides.bugfix.stages.review"]
    assert api.project.read_bytes() == before


def test_select_endpoint_answers_like_the_function(api):
    status, body = api("POST", "/api/routing/select",
                       {"selection": "review", "files": ["src/auth/login.ts"]})
    assert status == 200 and "security-auditor" in body["roles"] + body["inactive"]
    assert api("POST", "/api/routing/select", {"task": "Prüfe das"})[0] == 400
```

Das Fixture `api` muss zusätzlich `config/routing/manifest.yaml` kopieren, falls Etappe 2 das nicht schon getan hat.

- [x] Step 2: `_stage_users(..., "select", name)` wiederverwenden. Die Prüfung läuft im gesperrten Abschnitt vor dem Schreiben.
- [x] Step 3: Die Route heißt `/api/routing/select`. Etappe 8a ersetzt sie durch `POST /api/routing/explain` aus IC-14 und löscht sie.
- [x] Step 4: Pipeline-Editor: `select` als `choiceSelect` mit allen Auswahlen und „none“, nur bei erlaubten Modi; `rework_from` als Auswahl früherer Stages, nur bei `loop`. „none“ schreibt im Projekt `null`. `mergeStage` und `applyPipelineOverride` übernehmen die Regeln aus Task 6; der vorhandene Abgleich JS gegen Python (`tests/test_pipeline_editing.py:648`) bekommt die neun Fälle aus Task 6.
- [x] Step 5: Lesende Ansicht in `viewProjectRouting`: je Auswahl eine Tabelle mit Regel, Quelle, Bedingung, Rollen (inaktive markiert) und Nutzern; darunter ein Feld „Files, one per line“ und der Knopf „Check selection“. Beschriftungen verknüpft, Ergebnis in `role="status"`, kein `innerHTML`.
- [x] Step 6: Browserprüfung mit eigenem Server: `python3 scripts/admin-server.py --root <probe-projekt> --port <freier-port> --no-viz`, Probe-Projekt unter `.tmp/`. Nur Tastatur: Auswahl setzen, speichern, zurücksetzen, Dateiprüfung auslösen. Die vier verbotenen Browser-Werkzeuge aus `mcp-guardrails` bleiben ungenutzt. Nur den eigenen Server über seine Prozess-ID beenden.
- [x] Step 7: Tests grün, commit

### Task 10: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/guides/quality-pipelines.md` — `select`, `rework_from`, Mischregeln, Kosten
- Modify: `docs/guides/framework-reference.md` — Auswahl, Pfadgruppen, Abschalten
- Modify: `docs/api/admin-ui-reference.md`, `docs/api/cli-reference.md` — Endpunkt, Skript
- Modify: `CHANGELOG.md` — geändertes Verhalten, Auswege, neue Warnungen
- Modify: `docs/plans/2027-01-01-intent-routing-stage-6a-plan.md` — Checkboxen, Messwerte
**Interfaces:** IC-13. **Produces:** Anleitung. **Consumes:** Task 1 bis 9.
**Depends on:** task-8, task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `git grep -n "reviewers.yaml" -- agents config scripts docs/guides tests` → nur die Prüfung auf Abwesenheit; `python3 scripts/consistency-check.py` → 0 ERROR; `python3 scripts/sync.py --validate` → Exit 0

- [x] Step 1: je Ausweg ein fertiges YAML-Beispiel; Rechenbeispiel der Läufe aus IC-13 übernehmen
- [x] Step 2: Befehle ausführen, Ergebnisse notieren, commit

### Task 11: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S6a. **Consumes:** alle Commits.
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** —
**Phase:** P6a
**PR:** PR-S6a
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [ ] Step 1: Branch aktualisieren, nach dem Rebase `sync.py` und Messung wiederholen, pushen, PR mit Budgettabelle öffnen; kein Merge ohne Freigabe

## Messung

### Task 1 — Startstand `ab30d9af`, Profil `full`, Orchestrator

Quelle: `python3 scripts/measure_context_repin.py --profile full` (Fixture `measured` aus `tests/test_context_budgets.py`, Pin `_IST_FULL`). Format `gemessen: <provider> ist=<n> grenze=<n> frei=<n>`.

Grenze je Provider = `_ceiling(pin)` mit `pin = _IST_FULL[provider]["orchestrator"]`. Die tatsächliche Formel im Skript (`scripts/measure_context_repin.py:35-45`) ist `_ceiling(ist) = ist + min(4096, max(256, int(ist * 0.02)))` mit `TOLERANCE_MAX_BYTES = 4096`, `TOLERANCE_MIN_BYTES = 256`, `TOLERANCE_RATIO = 0.02`; in `tests/test_context_budgets.py:676-679` wird sie auf den Pin angewandt (`FULL_BUDGET_CEILINGS = {provider: {artifact: _ceiling(size) ...}}`), nicht auf den aktuellen Messwert.

```text
gemessen: Claude ist=64316 grenze=65276 frei=960
gemessen: Codex ist=62944 grenze=64148 frei=1204
gemessen: Continue ist=69204 grenze=70065 frei=861
gemessen: Copilot ist=69098 grenze=70425 frei=1327
gemessen: Gemini ist=71021 grenze=73141 frei=2120
gemessen: Hermes ist=70007 grenze=71353 frei=1346
gemessen: KimiCode ist=63593 grenze=64810 frei=1217
gemessen: Mammouth ist=61940 grenze=63124 frei=1184
gemessen: Opencode ist=66448 grenze=67292 frei=844
gemessen: ZCode ist=62201 grenze=63390 frei=1189
```

- Engster Provider: **Opencode** mit `frei=844`.
- Kategorie Step 2: mindestens 400 → **weiter**. 6a-Rahmen: höchstens 250 Bytes.
- `verified: python3 -m pytest -p no:homeassistant tests/test_context_budgets.py → 18 passed, Exit 0`.

### Task 7 — nach Task 7, Profil `full`, Orchestrator

Quelle: `python3 scripts/measure_context_repin.py --profile full`; je Provider vorher → nachher mit Zuwachs:

```text
Claude   64369 → 64470 (+101)
Codex    62997 → 63097 (+100)
Continue 69257 → 69360 (+103)
Copilot  69151 → 69252 (+101)
Gemini   71074 → 71175 (+101)
Hermes   70060 → 70161 (+101)
KimiCode 63646 → 63750 (+104)
Mammouth 61993 → 62096 (+103)
Opencode 66501 → 66604 (+103)
ZCode    62254 → 62354 (+100)
```

- Maximum der Task-7-Änderung: **+104** ≤ 250 → kein Ausweichschritt aus IC-10 nötig.
- `tests/test_context_budgets.py` grün ohne neuen Pin (`verified: python3 -m pytest -p no:homeassistant tests/test_context_budgets.py → grün`).

### Finaler Stand nach der Review-Fix-Runde (`4fd7e256`, Rebaseline `42d8a9d3`)

Die Review-Fixes änderten nach `tests/test_ac01_render_identity.py` (20 von 1425 Hashes) nur das `code-reviewer`-Artefakt und `pipeline-details/_selections.md`; der Orchestrator war nicht betroffen. Die Task-7-Messwerte gelten für den finalen Orchestrator fort; der Lauf in Task 10 hat sie mit `python3 scripts/measure_context_repin.py --profile full` bestätigt (alle zehn Provider unverändert).

| Provider | final `ist` | Zuwachs gegen Task 1 | frei gegen `grenze` (`_ceiling(pin)`) |
|---|---:|---:|---:|
| Claude | 64470 | +154 | 806 |
| Codex | 63097 | +153 | 1051 |
| Continue | 69360 | +156 | 705 |
| Copilot | 69252 | +154 | 1173 |
| Gemini | 71175 | +154 | 1966 |
| Hermes | 70161 | +154 | 1192 |
| KimiCode | 63750 | +157 | 1060 |
| Mammouth | 62096 | +156 | 1028 |
| Opencode | 66604 | +156 | 688 |
| ZCode | 62354 | +153 | 1036 |

- Gesamtzuwachs gegen Task 1: Maximum **+157** (KimiCode), am engsten Provider Opencode **+156**.
- Rahmen ≤ 250 Bytes: **eingehalten** (ja); kein Provider über 250, kein neuer Pin.
- Alle Werte bleiben außerdem unter ihrer `_ceiling`-Grenze (`frei` ≥ 0).

## Review Focus

1. **Mischregeln:** Python und JavaScript müssen dieselben neun Fälle gleich lösen.
2. **Listenform:** Ein Override mit Stage-Liste hat kein `select`. Das ist gewollt und ergibt die Warnung.
3. **Dieses Repo:** siehe OE-16.
4. **Secret-Scan:** Der Umzug des Glob-Abgleichs darf die Allowlist nicht erweitern.
5. **Sonderpfade:** Muster mit führendem Punkt und der Submodul-Pfad `.agent-meta` ohne Unterpfad.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Probe-Projekt mit aktivem `security-auditor` und `ui-reviewer` synchronisieren, `_selections.md` lesen, `scripts/select_specialists.py --base HEAD` auf einer geänderten Datei ausführen.

```text
Task 1: verified: python3 scripts/measure_context_repin.py --profile full → engster Provider Opencode frei=844 (weiter); python3 -m pytest -p no:homeassistant tests/test_context_budgets.py → 18 passed, Exit 0.
Task 2: verified: python3 -m pytest -p no:homeassistant tests/test_path_glob.py tests/test_import_acyclicity.py und Secret-Scan-Tests → 27 passed + 71 passed.
Task 3: verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py tests/test_review_fleet.py tests/test_artifact_locations_templates.py tests/test_routing_manifest.py tests/test_import_acyclicity.py → 403 passed.
Task 4: verified: python3 -m pytest -p no:homeassistant tests/test_routing_selection.py → 74 passed; Begleitlauf → 299 passed; _selections.md im Framework 4193 Bytes.
Task 5: verified: python3 -m pytest -p no:homeassistant tests/test_routing_fragments.py tests/test_routing_manifest.py → 353 passed + 77 passed; python3 scripts/sync.py --validate → Exit 0.
Task 6: verified: python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_editing.py → 435 passed + 430 passed; python3 scripts/sync.py --dry-run → 12 Aktionen.
Task 7: verified: python3 -m pytest -p no:homeassistant tests/test_select_specialists_cli.py tests/test_pipelines.py tests/test_context_budgets.py tests/test_review_fleet.py → 254 passed; python3 scripts/select_specialists.py --base HEAD → Exit 0.
Task 8: verified: python3 -m pytest -p no:homeassistant tests/test_routing_scenarios.py tests/test_role_routing_eval_catalog.py → 65 passed; python3 scripts/run_role_routing_eval.py --check → Exit 0.
Task 9: verified: python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py → 441 passed + 277 passed; CSP-Hash aktualisiert.
Review-Fix-Runde: verified: python3 -m pytest -p no:homeassistant <betroffene Testdateien> → 1036 passed + 166 passed; python3 scripts/sync.py --validate → Exit 0 mit neuer WARNUNG routing.security-role-inactive.
Task 10: verified: git grep -n "reviewers.yaml" -- agents config scripts docs/guides tests → nur die Abwesenheitsprüfung in tests/test_routing_selection.py:181; python3 scripts/consistency-check.py → 0 ERROR, 43 WARN, Exit 0; python3 scripts/sync.py --validate → Exit 0, 4 WARN inkl. routing.security-role-inactive; python3 scripts/measure_context_repin.py --profile full → Exit 1 (Re-pin-Block), alle zehn Orchestrator-Werte wie in der Tabelle oben, Maximum +157 Bytes (KimiCode), engster Provider Opencode +156 ≤ 250.
```

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`. Task 4 und 5 sowie 8 und 9 haben keine gemeinsame Datei.
- AC-61 ist auf zwei Etappen verteilt (OE-15): Projekt-Auswahl und Sync-Abbruch hier, Manifest-Einträge und Pfadgruppen in 8b.
- Nicht geprüft: freier Platz nach der Routen-Korrektur; ob eine Template-Variable für `subagent-shell` existiert; ob Golden-Dateien die Pipelines enthalten. Der Code in diesem Plan ist nicht gelaufen.
