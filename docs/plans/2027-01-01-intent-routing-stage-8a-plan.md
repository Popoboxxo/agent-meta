---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Etappe 8a (Admin-UI: Übersicht, „Wohin?“, Lücken, Regelebene) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
**Goal:** Der Nutzer sieht das ganze Routing an einer Stelle, probiert Dateilisten und Anfragetexte aus, findet Lücken und prüft Szenarien, ohne etwas zu speichern.

**Architecture:** Alle Routing-Endpunkte ziehen aus `scripts/admin-server.py` in `scripts/lib/admin_routing.py`, als Mixin-Klasse mit eigenen Routentabellen. Die Berechnungen liegen ohne HTTP in `scripts/lib/routing_insight.py`. Die neuen Ansichten liegen in `docs/ui/admin-routing.js`, einem Modul mit genau einer festen Route. 8a schreibt keine Datei.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla-JS (ES-Modul), Node nur in Tests.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-14, IC-15 „Regelebene“, Stufe 8a)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Modul für die Endpunkte, Übersicht, „Wohin?“, Lücken, Regelebene der Simulation |
| Hängt ab von | 3, 4, 5 und 6a (gemergt). 6b, 6c und 7 sind keine Voraussetzung; fehlt die Skala noch, bleibt das Feld „Complexity“ leer |
| PR #1885 | gemergt (324842ac); er ändert `_guard_dry_run` und `_route_put_config` in derselben Datei |
| Issues | Teilstück von #1273 |
| AC | 33, 43, 44, 45 (Zwischenstand), 32 für die Ansichten ohne Schreiben, 28 |
| Budget (IC-10) | 0 Bytes, keine erzeugte Agentendatei ändert sich |
| Risiko | mittel: großer Umzug in einer Datei, die auch V2, 3, 4 und 6a ändern. Verhalten bleibt gleich, die vorhandenen Tests sind der Beleg |
| Aufwand | L, rund 10 Dateien, etwa 10 bis 14 Agentenläufe, 7 Tasks |
| Rückweg | Git-Revert; keine Datenmigration |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- 8a schreibt weder Manifest noch `project.yaml`. Jede neue Route ist lesend, auch die mit POST.
- Eine Antwort auf einen Anfragetext nennt nie ein Ziel. Der Satz „Das Ziel wählt das LLM.“ steht fest in der Ansicht.
- Servertexte kommen nur als Text in die Seite, nie über `innerHTML`.
- Nach jeder Änderung am Inline-Skript: `python3 tests/test_ui_security_csp_1593_1594.py --fix`. `admin-routing.js` braucht keinen Hash, weil `script-src` schon `'self'` enthält (`docs/ui/admin-ui.html:6`).
- Kein Vergleich mit einem Providernamen; neue Python-Module unter 600 Zeilen; kein Importzyklus.
- Kein LLM-Lauf.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/admin_routing.py` | `RoutingService`, Mixin `RoutingRoutes` | 2, 4 |
| Create `scripts/lib/routing_insight.py` | reine Berechnung: „Wohin?“, Lücken | 3 |
| Modify `scripts/admin-server.py` | Umzug, Route für das Skript | 2 |
| Create `docs/ui/admin-routing.js` | Übersicht, „Wohin?“, Lücken, Regelebene | 5 |
| Modify `docs/ui/admin-ui.html` | Import, Routen, Navigation, Einbau im Rollen-Editor | 5 |
| Create `tests/test_routing_insight.py` | Berechnung | 3 |
| Create `tests/test_admin_routing_insight.py` | Endpunkte, Ort der Endpunkte, UI | 2, 4, 5 |
| Modify `tests/test_admin_routing_api.py`, `tests/test_pipeline_editing.py`, `tests/test_ui_batch_4_1593_1594.py` | Anpassung an den Umzug | 2, 4, 5 |
| Modify `docs/api/admin-ui-reference.md`, `CHANGELOG.md` | Doku | 6 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** `class RoutingService` `scripts/admin-server.py:3329`, `DRAFT_SECTIONS` `:3339`, `_effective_config` `:3349`, `_resolve` `:3387`, `get_model` `:3395`, `get_preview` `:3473`; `_routing_service` `:6106`; `_is_public_get_path` `:6171`; Routentabellen `:6310-6422`; Handler `:6562-6598`; `_serve_ui` `:8580`, `_read_ui_bundle` `:5901`; `_guard_routing_overrides_write` `:8922`, Aufrufer `:8682` und `:8818`; `ServiceContext` `:3030`. In der UI: Modul ab `docs/ui/admin-ui.html:873`, `Router` `:1429`, Navigation `:2034`, `renderSyncHint` `:10313`, `viewProjectRouting` `:10348`, Registrierung `:15435`, Hilfe-Zuordnung `:15570`. V2, 3, 4, 6a und PR #1885 verschieben diese Zeilen; nach Namen suchen.

**Überschneidung mit den Vorab-Korrekturen:** V1 und V3 ändern `docs/ui/admin-ui.html`, V2 ändert `scripts/admin-server.py` und `scripts/lib/pipelines.py`. V2 Task 10 (R-08) ändert `_route_post_routing_preview`, das hier umzieht. V1 bis V3 müssen deshalb vor Task 2 gemergt sein; sonst geht ihre Änderung beim Umzug verloren.

## Interfaces

**Konsumiert:** `resolve_routing_model` (1a); `load_routing_manifest` (2); `RoutingModel.sources` (3); `effective_signal_pipelines`, `project_collision_findings`, `load_collision_baseline` (4); `trigger_hits`, `owned_triggers`, `load_scenarios`, `check_scenarios`, `CheckReport`, `PROJECT_FILE` (5); `matches_glob`, `select_specialists`, `RoutingModel.selections`, `.path_groups` (6a); falls vorhanden `RoutingModel.complexity` (6b).

**Produziert:**

```python
# scripts/lib/routing_insight.py
def explain_files(model, selection: str, *, files: Sequence[str], size: str | None = None,
                  complexity: str | None = None) -> dict: ...
def explain_task(model, pipelines: Mapping[str, Mapping], task: str) -> dict: ...
def uncovered_files(model, files: Iterable[str]) -> list[dict]: ...
def routing_gaps(model, pipelines: Mapping[str, Mapping], *, intents: Collection[str],
                 cases: Sequence[Mapping], files: Sequence[str] | None) -> dict: ...

# scripts/lib/admin_routing.py
class RoutingService:          # get_model, get_preview wie bisher; neu:
    def explain(self, body: Mapping) -> dict: ...
    def gaps(self) -> dict: ...
    def simulate(self, sections: Mapping) -> dict: ...
class RoutingRoutes:           # Mixin von AdminRequestHandler
    GET_ROUTES: ClassVar[dict[str, str]]
    POST_ROUTES: ClassVar[dict[str, str]]
```

| Endpunkt | Eingabe | Antwort |
|---|---|---|
| `POST /api/routing/explain` | `{files, size, complexity, selection}` oder `{task}`, dazu optional `sections` | Dateien: `{selection, size, complexity, roles: [{role, rule, source}], inactive, undecided: [{rule, when, roles}], violations}`; Text: `{candidates: [{owner, hits, priority, not_for}], check, violations}` |
| `GET /api/routing/gaps` | – | `{examples, scenarios, intents, inactive, selections, files, violations}` |
| `POST /api/routing/simulate` | `{sections}` optional | `{cases, saved, draft, changed}` |
| `GET /admin-routing.js` | – | das Skript, ohne Token wie `/` |

```js
// docs/ui/admin-routing.js, genau ein Export
createRoutingViews({ el, api, a11yField, router, renderError, renderSyncHint })
  // -> { nav, takeFocus, explainPanel, simulationPanel, overview, explain, gaps, simulation }
```

8b ergänzt das Mixin um `PUT_ROUTES` und `DELETE_ROUTES` und die Ansichten um Editoren. 9 ergänzt `sim-runs`.

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-29 | IC-14 nennt Dateilisten „aus `git diff --name-only <basis>`“. Der Endpunkt `explain` hat aber kein Feld für die Basis | A: Der Nutzer fügt die Ausgabe ein; die Ansicht zeigt den Befehl. B: neues Feld `base`, der Server startet Git mit Nutzereingabe | **A**: bleibt beim festgelegten Endpunkt und gibt keinen Text des Browsers an Git. Für die Konsole gibt es `scripts/select_specialists.py --base` | 8a | nein |
| OE-30 | IC-14: Das Modulmuster gilt als Vorbild für #1273, ist aber nicht beschrieben. `scripts/lib/admin_routing.py` kann `admin-server.py` nicht importieren | A: Mixin-Klasse mit Handlern und Routentabellen, `AdminRequestHandler(RoutingRoutes, BaseHTTPRequestHandler)`. B: freie Funktionen und je Route ein Weiterleiter im Server | **A**: Die Namen der Handler bleiben, `_resolve_route` löst sie wie heute per `getattr` auf, die vorhandenen Tests laufen unverändert weiter | 8a | nein |
| OE-31 | IC-14: „Das JavaScript der Ansicht liegt in `docs/ui/admin-routing.js`.“ Der vorhandene Rollen-Editor `viewProjectRouting` (rund 520 Zeilen) liegt im HTML | A: neue Ansichten im Modul, der Rollen-Editor bleibt und bindet sie ein. B: den Editor mit umziehen | **A**: B verschiebt viel Code ohne neue Funktion und ändert alle Tests, die ihn aus dem HTML schneiden. AC-45 betrifft nur `admin-server.py` | 8a, 8b | nein |

Schon vorgeschlagen und hier angewendet: OE-15 (AC-61 auf 6a und 8b verteilt; 8a löscht nichts).

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2, 3"] --> W3["Welle 3: Task 4"] --> W4["Welle 4: Task 5"] --> W5["Welle 5: Task 6"] --> W6["Welle 6: Task 7"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | task-1 | — | — | 1 |
| 2 | task-2, task-3 | task-2 ↔ task-3 | — | 2 |
| 3 | task-4 | — | — | 1 |
| 4 | task-5 | — | — | 1 |
| 5 | task-6 | — | — | 1 |
| 6 | task-7 | — | — | 1 |

Task 2 und 3 haben keine gemeinsame Datei. Nicht parallel zu einer anderen Etappe, die `scripts/admin-server.py` oder `docs/ui/admin-ui.html` ändert.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P8a | PR-S8a, Branch `feat/intent-routing-admin-overview` | task-1 bis task-7 | alle `Verification:` grün beobachtet; Zeilenzahl vorher und nachher im PR-Text; Browserbeleg aus Task 5 |

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Ausgangsstand messen | tester | P8a | — | — | — | — |
| 2 | Endpunkte umziehen | senior-developer | P8a | task-1 | task-3 | — | `refactor: move routing endpoints to lib/admin_routing` |
| 3 | „Wohin?“ und Lücken berechnen | developer | P8a | task-1 | task-2 | — | `feat: compute routing answers and gaps` |
| 4 | Neue Endpunkte | developer | P8a | task-2, task-3 | — | — | `feat: add routing explain, gaps and simulate endpoints` |
| 5 | Ansichten | developer | P8a | task-4 | — | — | `feat: add routing overview, where-to, gaps and rule check views` |
| 6 | Doku | documenter | P8a | task-5 | — | — | `docs: describe the routing overview views` |
| 7 | Push und PR | git | P8a | task-6 | — | — | — |

### Task 1: Ausgangsstand messen

**Agent:** tester
**Files:**
- Modify: — (nur Messung, Ergebnis unter „Messung“ und im PR-Text)
**Interfaces:** AC-45. **Produces:** Zeilenzahl vor Stufe 8. **Consumes:** —
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `wc -l scripts/admin-server.py` → eine Zahl steht unter „Messung“

- [ ] Step 1: `git log --oneline -20 origin/main` prüfen: 3, 4, 5, 6a, V1 bis V3 und PR #1885 sind enthalten. Fehlt eines, anhalten.
- [ ] Step 2: `wc -l scripts/admin-server.py` auf genau diesem Stand ausführen und als `gemessen: admin-server.py vor 8 = <n> Zeilen (<sha>)` eintragen. 8b vergleicht mit derselben Zahl, nicht mit dem Stand nach 8a.
- [ ] Step 3: `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py tests/test_pipeline_editing.py tests/test_ui_batch_4_1593_1594.py` ausführen und das Ergebnis notieren. Ist schon hier etwas rot, im PR nennen und nicht in dieser Etappe beheben.

### Task 2: Endpunkte umziehen

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/admin_routing.py` — `RoutingService`, `RoutingRoutes`
- Modify: `scripts/admin-server.py` — entfernt beides, erbt das Mixin, liefert das Skript aus
- Create: `docs/ui/admin-routing.js` — vorerst nur der Export mit leerem Ergebnis
- Create: `tests/test_admin_routing_insight.py` — Ort der Endpunkte, Auslieferung
- Modify: `tests/test_admin_routing_api.py` — nur Stellen, die `admin_server.RoutingService` nennen
**Interfaces:** IC-14 (API), AC-33, AC-45, OE-30. **Produces:** `RoutingRoutes`, `GET /admin-routing.js`. **Consumes:** `ServiceContext`, `_send_json`, `_read_body`, `_validate_project_section_schema` des Handlers.
**Depends on:** task-1
**Parallel with:** task-3
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_insight.py tests/test_admin_routing_api.py tests/test_pipeline_editing.py tests/test_import_acyclicity.py` → vorher fehlt `lib.admin_routing`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
"""Routing endpoints outside admin-server.py (IC-14): location, answers, views."""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "tests"))

from tests.test_admin_routing_api import _make_handler, admin_server  # noqa: E402

SERVER = (REPO_ROOT / "scripts" / "admin-server.py").read_text(encoding="utf-8")


def test_routing_endpoints_live_in_their_own_module():                                    # AC-45
    from lib.admin_routing import RoutingRoutes, RoutingService

    assert issubclass(admin_server.AdminRequestHandler, RoutingRoutes)
    assert "class RoutingService" not in SERVER
    assert not re.findall(r"def (_route_\w*routing\w*|_guard_routing_\w+)", SERVER)
    handlers = {**RoutingRoutes.GET_ROUTES, **RoutingRoutes.POST_ROUTES}
    assert all(path.startswith("/api/routing/") for path in handlers)
    assert all(hasattr(RoutingRoutes, name) for name in handlers.values())
    assert RoutingService.__module__ == "lib.admin_routing"


def test_every_routing_route_is_registered_once():
    from lib.admin_routing import RoutingRoutes

    cls = admin_server.AdminRequestHandler
    assert RoutingRoutes.GET_ROUTES.items() <= cls._GET_EXACT_ROUTES.items()
    assert RoutingRoutes.POST_ROUTES.items() <= cls._POST_EXACT_ROUTES.items()
    assert '"/api/routing/' not in SERVER


def _get(path: str):
    cls = admin_server.AdminRequestHandler
    handler, sent = cls.__new__(cls), {}
    cls.root = REPO_ROOT
    handler.path = path

    def _no_token():
        raise admin_server.AuthError("no token")

    handler._check_token = _no_token
    handler._send_bytes = lambda body, content_type, status=200: sent.update(
        body=body, type=content_type, status=status)
    handler._send_json = lambda payload, status=200, **_kw: sent.update(payload=payload, status=status)
    handler.do_GET()
    return sent


def test_script_is_public_and_the_only_new_static_file():
    """An import statement cannot send the Authorization header."""
    reply = _get("/admin-routing.js")
    assert reply["status"] == 200 and reply["type"] == "text/javascript; charset=utf-8"
    assert reply["body"] == (REPO_ROOT / "docs" / "ui" / "admin-routing.js").read_bytes()
    for path in ("/admin-routing.js/../admin-ui.html", "/admin-other.js", "/api/routing/model"):
        assert _get(path)["status"] == 401, path
```

- [ ] Step 2: `RoutingService` unverändert nach `scripts/lib/admin_routing.py` verschieben (Stand nach 4 und 6a, mit allen dort ergänzten Feldern). Importe im Modulkopf: `copy`, `typing`. Die Importe innerhalb der Methoden bleiben, mit `from lib.…`, weil der Server sie erst bei Bedarf lädt.
- [ ] Step 3: Mixin anlegen. Die drei Handler und der Guard ziehen mit ihrem Rumpf um:

```python
class RoutingRoutes:
    """Routing handlers of the admin server (spec IC-14).

    Mixed into ``AdminRequestHandler``, which provides ``_send_json``,
    ``_read_body``, ``_service_context`` and ``_validate_project_section_schema``.
    ``admin-server.py`` only merges the two route tables. Nothing here imports
    the server, so there is no cycle.
    """

    GET_ROUTES: ClassVar[dict[str, str]] = {
        "/api/routing/model": "_route_get_routing_model",
        "/api/routing/preview": "_route_get_routing_preview",
    }
    POST_ROUTES: ClassVar[dict[str, str]] = {
        "/api/routing/preview": "_route_post_routing_preview",
        "/api/routing/select": "_route_post_routing_select",
    }

    def _routing_service(self) -> RoutingService:
        return RoutingService(self._service_context())
```

Der Handler für `/api/routing/select` heißt so, wie Etappe 6a ihn genannt hat; Task 4 löscht ihn. `_guard_routing_overrides_write` ruft heute `_ensure_scripts_on_path(self.__class__.root)` auf. Das entfällt: Das Modul kommt selbst aus `lib`, der Pfad steht also schon. Was Etappe 3 und 4 in diesem Guard ergänzt haben, zieht mit um.

- [ ] Step 4: In `admin-server.py`:

```python
from lib.admin_routing import RoutingRoutes  # noqa: E402

class AdminRequestHandler(RoutingRoutes, BaseHTTPRequestHandler):
    _GET_EXACT_ROUTES: ClassVar[dict[str, str]] = {
        "/": "_serve_ui",
        "/admin-routing.js": "_serve_routing_script",
        # all other entries stay as they are, without the /api/routing/ lines
        **RoutingRoutes.GET_ROUTES,
    }
```

`_POST_EXACT_ROUTES` bekommt `**RoutingRoutes.POST_ROUTES`. `_is_public_get_path` vergleicht mit `("/", "/favicon.png", "/admin-routing.js")`; der Docstring nennt den Grund aus dem Test.

`_serve_ui` und die neue Route teilen sich die Auslieferung:

```python
    def _serve_bundle(self, name: str, content_type: str) -> None:
        path = resolve_asset(self.root, "docs", "ui", name)
        if not path.exists():
            raise FileNotFoundError(f"docs/ui/{name} (UI bundle missing)")
        info = path.stat()
        self._send_bytes(_read_ui_bundle(str(path), info.st_mtime_ns, info.st_size), content_type)

    def _serve_ui(self) -> None:
        self._serve_bundle("admin-ui.html", "text/html; charset=utf-8")

    def _serve_routing_script(self) -> None:
        self._serve_bundle("admin-routing.js", "text/javascript; charset=utf-8")
```

- [ ] Step 5: `docs/ui/admin-routing.js` mit `export function createRoutingViews() { return {}; }` anlegen, damit die Route etwas ausliefert.
- [ ] Step 6: `git grep -n "RoutingService\|_guard_routing_overrides_write\|_route_get_routing" -- scripts tests` ausführen; jeder Treffer außerhalb des neuen Moduls nutzt den geerbten Namen oder wird angepasst.
- [ ] Step 7: Tests grün, commit

### Task 3: „Wohin?“ und Lücken berechnen

**Agent:** developer
**Files:**
- Create: `scripts/lib/routing_insight.py` — reine Funktionen ohne HTTP und ohne Dateizugriff
- Create: `tests/test_routing_insight.py` — je Lückenart ein Treffer und ein Nicht-Treffer
**Interfaces:** IC-14 („Wohin?“, Lücken), AC-43, AC-44. **Produces:** `explain_files`, `explain_task`, `uncovered_files`, `routing_gaps`. **Consumes:** `select_specialists`, `trigger_hits`, `owned_triggers`, `matches_glob`.
**Depends on:** task-1
**Parallel with:** task-2
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_insight.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
"""Answers and gaps of the routing views (IC-14), computed without HTTP."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import routing_insight as ri  # noqa: E402
from lib.routing_manifest import framework_routing_model  # noqa: E402
from lib.routing_selection import select_specialists  # noqa: E402


def _role(**routing):
    return {"routing": {"triggers": ["Bauen"], "examples": {"de": ["Baue es."], "en": ["Build it."]},
                        "intents": ["build"], **routing}}


def _model(roles=None, *, targets=None, rules=()):
    roles = roles or {"developer": _role()}
    return SimpleNamespace(
        roles=roles, targets=tuple(targets if targets is not None else roles), sources={},
        selections={"review": {"pick": "all", "rules": list(rules)}},
        path_groups={"sensitive": ["**/auth/**"]}, security_roles=())


UI_RULE = {"id": "ui", "source": "framework", "paths": ["**/*.tsx"], "roles": ["ui-reviewer"]}
OPEN_RULE = {"id": "x-law", "source": "extension", "when": "Rechtstexte", "roles": ["developer"]}


@pytest.mark.parametrize("files", [[], ["src/auth/login.ts"], ["src/ui/Form.tsx", "README.md"]])
def test_file_answer_equals_select_specialists(files):                                    # AC-43
    model = framework_routing_model(REPO_ROOT)
    expected = select_specialists(model, "review", files=files)
    answer = ri.explain_files(model, "review", files=files)
    assert tuple(entry["role"] for entry in answer["roles"]) == expected.roles
    assert tuple(answer["inactive"]) == expected.inactive
    assert answer["complexity"] == expected.complexity


def test_file_answer_names_rule_source_and_open_rules():
    model = _model({"developer": _role(), "ui-reviewer": _role()}, rules=[UI_RULE, OPEN_RULE])
    answer = ri.explain_files(model, "review", files=["a/Form.tsx"])
    assert answer["roles"] == [{"role": "ui-reviewer", "rule": "ui", "source": "framework"}]
    assert answer["undecided"] == [{"rule": "x-law", "when": "Rechtstexte", "roles": ["developer"]}]


def _keys(value):
    if isinstance(value, dict):
        return set(value) | {key for item in value.values() for key in _keys(item)}
    return {key for item in value for key in _keys(item)} if isinstance(value, list) else set()


def test_text_answer_lists_hits_but_never_a_target():                                     # AC-43
    roles = {"developer": _role(priority=10),
             "tester": _role(triggers=["bauen und testen", "Testen"], priority=20,
                             not_for=[{"when": "Nur ausführen", "delegate_to": "test-executor"}])}
    pipelines = {"bugfix": {"signal_keywords": ["Testen"]}}
    answer = ri.explain_task(_model(roles), pipelines, "Bitte bauen und testen.")
    owners = {entry["owner"]: entry["hits"] for entry in answer["candidates"]}
    assert owners["developer"] == ["Bauen"] and "pipeline:bugfix" in owners
    assert answer["check"] == ["pipeline", "not_for", "priority"]
    assert not _keys(answer) & {"target", "role", "result"}


def test_text_without_hits_has_nothing_to_check():
    answer = ri.explain_task(_model(), {}, "Wie ist das Wetter?")
    assert answer == {"candidates": [], "check": []}


def _gaps(model, pipelines=None, *, intents=("build",), cases=None, files=()):
    cases = [{"id": "m-1", "expected": {"target": "developer"}}] if cases is None else cases
    pipelines = {"p": {"stages": [{"id": "r", "select": "review"}]}} if pipelines is None else pipelines
    return ri.routing_gaps(model, pipelines, intents=intents, cases=cases, files=list(files))


def test_complete_model_has_no_gaps():                                                    # AC-44
    gaps = _gaps(_model({"developer": _role(), "ui-reviewer": _role()}, rules=[UI_RULE]),
                 cases=[{"id": "m-1", "expected": {"target": "developer", "accept": ["ui-reviewer"]}}],
                 files=["a/Form.tsx"])
    assert gaps == {"examples": [], "scenarios": [], "intents": [], "inactive": [],
                    "selections": [], "files": []}


@pytest.mark.parametrize("kind,gaps,expected", [                                          # AC-44
    ("examples", lambda: _gaps(_model({"developer": _role(examples={"de": ["x"]})})),
     [{"role": "developer", "missing": ["en"]}]),
    ("examples", lambda: _gaps(_model({"developer": _role(examples=["x"])})),
     [{"role": "developer", "missing": ["de", "en"]}]),
    ("scenarios", lambda: _gaps(_model(), cases=[]), ["developer"]),
    ("intents", lambda: _gaps(_model(), intents=("build", "unused")), ["unused"]),
    ("inactive", lambda: _gaps(_model(rules=[UI_RULE])),
     [{"from": "selections.review.ui", "to": "ui-reviewer"}]),
    ("inactive", lambda: _gaps(_model({"developer": _role(
        not_for=[{"when": "x", "delegate_to": "planner"}])})),
     [{"from": "roles.developer.not_for", "to": "planner"}]),
    ("inactive", lambda: _gaps(_model({"developer": _role(
        not_for=[{"when": "x", "delegate_to": "pipeline:gone"}])})),
     [{"from": "roles.developer.not_for", "to": "pipeline:gone"}]),
    ("selections", lambda: _gaps(_model(), pipelines={}), ["review"]),
    ("files", lambda: _gaps(_model(rules=[UI_RULE]), files=["a.py", "b/c.py", "Makefile", "d.tsx"]),
     [{"extension": ".py", "count": 2, "example": "a.py"},
      {"extension": "Makefile", "count": 1, "example": "Makefile"}]),
])
def test_each_gap_kind_is_found(kind, gaps, expected):
    assert gaps()[kind] == expected


def test_name_only_and_inactive_roles_are_no_gap():
    roles = {"developer": _role(), "git": _role(addressability="name_only", examples={}),
             "tester": _role(examples={})}
    gaps = _gaps(_model(roles, targets=["developer", "git"]))
    assert gaps["examples"] == [] and gaps["scenarios"] == []


def test_path_groups_count_as_coverage_and_when_rules_do_not():
    rule = {"id": "security", "source": "framework", "path-groups": ["sensitive"], "roles": ["developer"]}
    model = _model(rules=[rule, OPEN_RULE])
    assert ri.uncovered_files(model, ["src/auth/login.ts", "x.py"]) == [
        {"extension": ".py", "count": 1, "example": "x.py"}]


def test_unknown_file_list_is_not_reported_as_complete():
    assert ri.routing_gaps(_model(), {}, intents=(), cases=[], files=None)["files"] is None
```

- [ ] Step 2: Umsetzen

```python
"""What the routing views show without writing anything (IC-14).

Pure functions over a resolved model. They never name a target for a request
text: that decision belongs to the LLM.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Collection, Iterable, Mapping, Sequence

from .path_glob import matches_glob
from .routing_scenarios import owned_triggers
from .routing_selection import select_specialists
from .routing_text import trigger_hits

LANGUAGES = ("de", "en")
REVIEW = "review"


def _routing(info: Mapping) -> Mapping:
    return info.get("routing") or {}


def explain_files(model, selection: str, *, files: Sequence[str], size: str | None = None,
                  complexity: str | None = None) -> dict:
    """``select_specialists`` with the rule and source behind every role."""
    result = select_specialists(model, selection, files=files, size=size, complexity=complexity)
    rules = {rule["id"]: rule for rule in model.selections[selection]["rules"]}

    def source(reason: str) -> str:
        if reason in rules:
            return rules[reason]["source"]
        # "matrix:S/C4": a changed cell is listed as "<selection>.S/C4".
        return model.sources.get(f"{selection}.{reason.rpartition(':')[2]}", "framework")

    return {
        "selection": selection,
        "size": size or "M",
        "complexity": result.complexity,
        "roles": [{"role": role, "rule": result.reasons[role], "source": source(result.reasons[role])}
                  for role in result.roles],
        "inactive": list(result.inactive),
        "undecided": [{"rule": rule_id, "when": rules[rule_id]["when"],
                       "roles": list(rules[rule_id]["roles"])} for rule_id in result.undecided],
    }


def explain_task(model, pipelines: Mapping[str, Mapping], task: str) -> dict:
    """Owners whose triggers occur in *task*, and which IC-8 rule is left to check."""
    candidates = []
    for owner, triggers in owned_triggers(model, pipelines).items():
        hits = trigger_hits(task, triggers)
        if hits:
            routing = _routing(model.roles.get(owner) or {})
            candidates.append({"owner": owner, "hits": hits, "priority": routing.get("priority"),
                               "not_for": list(routing.get("not_for") or [])})
    check = []
    if any(entry["owner"].startswith("pipeline:") for entry in candidates) and len(candidates) > 1:
        check.append("pipeline")
    if any(entry["not_for"] for entry in candidates):
        check.append("not_for")
    if sum(not entry["owner"].startswith("pipeline:") for entry in candidates) > 1:
        check.append("priority")
    return {"candidates": candidates, "check": check}


def uncovered_files(model, files: Iterable[str]) -> list[dict]:
    """Files no path rule of ``review`` covers, grouped by extension."""
    patterns = [
        pattern for rule in (model.selections.get(REVIEW) or {}).get("rules", ())
        for pattern in (*rule.get("paths", ()),
                        *(item for group in rule.get("path-groups", ())
                          for item in model.path_groups.get(group, ())))]
    groups: dict[str, dict] = {}
    for name in files:
        if any(matches_glob(pattern, name, groups=True) for pattern in patterns):
            continue
        path = PurePosixPath(name)
        entry = groups.setdefault(path.suffix or path.name,
                                  {"extension": path.suffix or path.name, "count": 0, "example": name})
        entry["count"] += 1
    return sorted(groups.values(), key=lambda entry: (-entry["count"], entry["extension"]))


def _inactive_references(model, pipelines: Mapping[str, Mapping]) -> list[dict]:
    active = {*model.targets, *(f"pipeline:{name}" for name in pipelines)}
    found = [(f"selections.{name}.{rule['id']}", role)
             for name, entry in model.selections.items() for rule in entry["rules"] for role in rule["roles"]]
    found += [(f"roles.{name}.not_for", entry["delegate_to"])
              for name, info in model.roles.items() if name in model.targets
              for entry in _routing(info).get("not_for") or ()]
    return [{"from": origin, "to": target} for origin, target in found if target not in active]


def routing_gaps(model, pipelines: Mapping[str, Mapping], *, intents: Collection[str],
                 cases: Sequence[Mapping], files: Sequence[str] | None) -> dict:
    """Hints, never errors. ``pipelines`` are all effective ones; ``files=None`` means unknown."""
    keyword = {name: _routing(info) for name, info in model.roles.items()
               if name in model.targets and _routing(info).get("triggers")
               and _routing(info).get("addressability") != "name_only"}
    examples = []
    for name, routing in sorted(keyword.items()):
        own = routing.get("examples")
        # A plain list carries no language, so neither one is proven.
        missing = [lang for lang in LANGUAGES if not (isinstance(own, Mapping) and own.get(lang))]
        if missing:
            examples.append({"role": name, "missing": missing})
    expected = [case.get("expected") or {} for case in cases]
    tested = {target for entry in expected for target in (entry.get("target"), *(entry.get("accept") or ()))}
    used_intents = {intent for info in model.roles.values() for intent in _routing(info).get("intents") or ()}
    used_selections = {stage.get("select") for pipeline in pipelines.values()
                       for stage in pipeline.get("stages") or () if isinstance(stage, Mapping)}
    return {
        "examples": examples,
        "scenarios": sorted(set(keyword) - tested),
        "intents": sorted(set(intents) - used_intents),
        "inactive": _inactive_references(model, pipelines),
        "selections": sorted(set(model.selections) - used_selections),
        "files": None if files is None else uncovered_files(model, files),
    }
```

- [ ] Step 3: Prüfen, ob `owned_triggers` Pipelines als `pipeline:<name>` liefert (Plan 4, `Collision`) und ob `RoutingModel.targets` mit `in` abgefragt werden darf. Beides steht so in den Plänen 4 und 6a; der Code war beim Schreiben noch nicht da.
- [ ] Step 4: Laufzeit messen: `routing_gaps` über `git ls-files` dieses Repos. Dauert es länger als zwei Sekunden, `uncovered_files` auf einen gemeinsamen kompilierten Ausdruck umstellen, falls `path_glob` ihn anbietet; die Zahl steht im PR.
- [ ] Step 5: Tests grün, commit

### Task 4: Neue Endpunkte

**Agent:** developer
**Files:**
- Modify: `scripts/lib/admin_routing.py` — `explain`, `gaps`, `simulate`, Felder in `get_model`
- Modify: `tests/test_admin_routing_insight.py` — Antworten, Ablehnungen, kein Schreiben
- Modify: `tests/test_admin_routing_api.py`, `tests/test_pipeline_editing.py` — `test_select_endpoint_answers_like_the_function` aus 6a zieht um
**Interfaces:** IC-14 (API), IC-15 (Regelebene), AC-43, AC-44. **Produces:** drei Endpunkte; `get_model()["intents"]`, `["complexity"]`. **Consumes:** Task 2 und 3; `check_scenarios`, `load_scenarios`.
**Depends on:** task-2, task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_insight.py tests/test_admin_routing_api.py tests/test_pipeline_editing.py` → vorher HTTP 404 auf `/api/routing/explain`, danach grün

- [ ] Step 1: Tests schreiben (rot), in `tests/test_admin_routing_insight.py`

```python
@pytest.fixture
def call(tmp_path, monkeypatch):
    """Framework files come from the repository, project.yaml from a throw-away root."""
    monkeypatch.setattr(admin_server.AdminRequestHandler, "mode", "super_admin", raising=False)
    _make_handler(tmp_path)
    cls = admin_server.AdminRequestHandler
    (tmp_path / ".meta-config" / "project.yaml").write_text("project:\n  name: demo\n", encoding="utf-8")

    def _call(method, path, body=None):
        handler, reply = cls.__new__(cls), {}
        handler.path = path
        handler._check_token = handler._check_origin = lambda: None
        handler._send_json = lambda payload, status=200, **_kw: reply.update(payload=payload, status=status)
        raw = b"" if body is None else json.dumps(body).encode("utf-8")
        handler.headers, handler.rfile = {"Content-Length": str(len(raw))}, io.BytesIO(raw)
        getattr(handler, f"do_{method}")()
        return reply["status"], reply["payload"]

    _call.project = tmp_path / ".meta-config" / "project.yaml"
    return _call


def test_explain_answers_for_files_and_writes_nothing(call):                               # AC-43
    before = sorted(call.project.parent.iterdir())
    status, body = call("POST", "/api/routing/explain",
                        {"selection": "review", "files": ["src/auth/login.ts"]})
    assert status == 200
    assert "security-auditor" in [r["role"] for r in body["roles"]] + body["inactive"]
    assert sorted(call.project.parent.iterdir()) == before


def test_explain_uses_the_unsaved_draft(call):
    draft = {"routing-overrides": {"roles": {"developer": {"triggers": ["Zauberwort"]}}}}
    request = {"task": "Bitte Zauberwort anwenden"}
    assert call("POST", "/api/routing/explain", request)[1]["candidates"] == []
    status, body = call("POST", "/api/routing/explain", {**request, "sections": draft})
    assert status == 200 and [c["owner"] for c in body["candidates"]] == ["developer"]
    assert "Zauberwort" not in call.project.read_text(encoding="utf-8")


@pytest.mark.parametrize("body", [
    None, [], {}, {"task": ""}, {"task": 1}, {"task": "x", "files": ["a"]},
    {"selection": "review", "files": "a"}, {"selection": "review", "files": ["/etc/passwd"]},
    {"selection": "review", "files": ["../x"]}, {"selection": "review", "files": ["a"] * 5001},
    {"selection": "nope", "files": ["a"]}, {"selection": "review", "files": ["a"], "size": "XS"},
    {"selection": "review", "files": ["a"], "target": "developer"},
    {"task": "x", "sections": {"hooks": {}}},
])
def test_bad_explain_bodies_are_400(call, body):
    assert call("POST", "/api/routing/explain", body)[0] == 400


def test_old_select_route_is_gone(call):
    assert call("POST", "/api/routing/select", {"selection": "review", "files": []})[0] == 404


def test_gaps_endpoint_reports_every_kind(call):                                           # AC-44
    status, body = call("GET", "/api/routing/gaps")
    assert status == 200
    assert {"examples", "scenarios", "intents", "inactive", "selections", "files"} <= set(body)
    assert isinstance(body["files"], list)                 # the repository is a git checkout


def test_gaps_without_git_say_unknown(call, monkeypatch):
    from lib import admin_routing

    def _no_git(*_args, **_kwargs):
        raise OSError("git")

    monkeypatch.setattr(admin_routing.subprocess, "run", _no_git)
    assert call("GET", "/api/routing/gaps")[1]["files"] is None


def test_simulate_compares_the_draft_with_the_saved_state(call):
    scenarios = call.project.parent / "routing-scenarios.yaml"
    scenarios.write_text(yaml.safe_dump({"schema": 1, "cases": [
        {"id": "x-1", "task": "Zauberwort bitte", "expected": {"target": "developer"}}]}), encoding="utf-8")
    status, body = call("POST", "/api/routing/simulate", {})
    assert status == 200 and body["draft"] is None and body["cases"] > 1
    assert body["saved"]["cases"]["x-1"] == "kein Treffer"
    draft = {"routing-overrides": {"roles": {"developer": {"triggers": ["Zauberwort"]}}}}
    _status, body = call("POST", "/api/routing/simulate", {"sections": draft})
    assert {"id": "x-1", "before": "kein Treffer", "after": "eindeutig"} in body["changed"]


def test_unreadable_scenario_file_is_400(call):
    (call.project.parent / "routing-scenarios.yaml").write_text("cases: {}\n", encoding="utf-8")
    assert call("POST", "/api/routing/simulate", {})[0] == 400


def test_model_names_the_intents_and_the_scale(call):
    body = call("GET", "/api/routing/model")[1]
    assert "build" in body["intents"] or body["intents"]
    assert set(body["complexity"]) >= {"order", "default"}
```

`developer` muss für diese Tests aktiv sein. Ohne `roles` im Projekt ist das nach heutigem Verhalten so; scheitert `test_explain_uses_the_unsaved_draft` daran, bekommt die Projektdatei der Fixture `roles: [developer, security-auditor]`.

- [ ] Step 2: Dienst ergänzen

```python
SIZES = ("S", "M", "L", "XL")
MAX_FILES = 5000
_EXPLAIN_KEYS = {"task", "files", "size", "complexity", "selection", "sections"}
_MANUAL_CATALOG = ("tests", "routing-llm-eval", "roles", "catalog.manual.yaml")


def _checked_files(files: Any) -> list[str]:
    if not isinstance(files, list) or not all(isinstance(name, str) and name for name in files):
        raise ValueError("'files' must be a list of paths")
    if len(files) > MAX_FILES:
        raise ValueError(f"'files' has more than {MAX_FILES} entries")
    for name in files:
        if name.startswith("/") or ".." in name.split("/"):
            raise ValueError(f"'files' takes paths relative to the repository: {name!r}")
    return files
```

Methoden von `RoutingService`:

```python
    def _snapshot(self, sections: Mapping) -> tuple:
        """Config, active set, model, signal pipelines and violations of a state."""
        from lib.pipelines import effective_signal_pipelines

        config, problems = self._effective_config(dict(sections))
        active, model = self._resolve(config)
        pipelines = effective_signal_pipelines(self._ctx.agent_meta_root(), config, active)
        return config, model, pipelines, problems + list(model.violations)

    def explain(self, body: Mapping) -> dict:
        """Answer "where to?" for files or a request text; never names a target for a text."""
        from lib.routing_insight import explain_files, explain_task

        unknown = sorted(set(body) - _EXPLAIN_KEYS)
        if unknown:
            raise ValueError("unknown key: " + ", ".join(unknown))
        keys = set(body) - {"sections"}
        task = body.get("task")
        if "task" in keys and (keys != {"task"} or not isinstance(task, str) or not task.strip()):
            raise ValueError("'task' must be a non-empty text and stand alone")
        if "task" not in keys:
            files = _checked_files(body.get("files"))
            if body.get("size") not in (None, *SIZES):
                raise ValueError("'size' must be one of " + ", ".join(SIZES))
            if not isinstance(body.get("selection"), str):
                raise ValueError("'selection' is required")
        _config, model, pipelines, problems = self._snapshot(body.get("sections") or {})
        answer = explain_task(model, pipelines, task) if "task" in keys else explain_files(
            model, body["selection"], files=files, size=body.get("size"),
            complexity=body.get("complexity"))
        return {**answer, "violations": problems}

    def _scenarios(self) -> list[dict]:
        """Maintained framework cases (framework repository only) plus the project's own."""
        from lib.routing_scenarios import PROJECT_FILE, load_scenarios

        cases = []
        if self._ctx.mode == "super_admin":
            cases += load_scenarios(self._ctx.agent_meta_root().joinpath(*_MANUAL_CATALOG))
        own = self._ctx.config_manager.resolve_path("project").with_name(Path(PROJECT_FILE).name)
        return cases + (load_scenarios(own, project=True) if own.exists() else [])

    def _tracked_files(self) -> list[str] | None:
        """``git ls-files``, or ``None`` when git cannot answer."""
        try:
            done = subprocess.run(["git", "ls-files", "-z"], cwd=self._ctx.root, check=True,
                                  capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return [name for name in done.stdout.decode("utf-8", "replace").split("\0") if name]

    def gaps(self) -> dict:
        from lib.pipelines import apply_overrides, load_quality_pipelines
        from lib.routing_insight import routing_gaps
        from lib.routing_manifest import load_routing_manifest

        root = self._ctx.agent_meta_root()
        config, model, _signals, problems = self._snapshot({})
        pipelines = apply_overrides(load_quality_pipelines(str(root)), config.get("quality-pipelines"))
        return {**routing_gaps(model, pipelines, intents=load_routing_manifest(root)["intents"],
                               cases=self._scenarios(), files=self._tracked_files()),
                "violations": problems}

    def simulate(self, sections: Mapping) -> dict:
        """Rule level (IC-15) for the saved state and, if given, a draft."""
        cases = self._scenarios()
        saved = self._rule_report(cases, {})
        draft = self._rule_report(cases, sections) if sections else None
        changed = [] if draft is None else [
            {"id": case_id, "before": saved["cases"].get(case_id), "after": after}
            for case_id, after in draft["cases"].items() if saved["cases"].get(case_id) != after]
        return {"cases": len(cases), "saved": saved, "draft": draft, "changed": changed}

    def _rule_report(self, cases: list, sections: Mapping) -> dict:
        from lib.pipelines import load_quality_pipelines
        from lib.consistency.routing_collisions import load_collision_baseline
        from lib.routing_scenarios import check_scenarios
        from lib.routing_source import load_routed_roles

        root = self._ctx.agent_meta_root()
        config, model, pipelines, problems = self._snapshot(sections)
        known = {*load_routed_roles(root), *model.roles,
                 *(f"pipeline:{name}" for name in (*load_quality_pipelines(str(root)), *pipelines))}
        overrides = config.get("routing-overrides")
        own = overrides.get("resolved-collisions") if isinstance(overrides, dict) else None
        report = check_scenarios(cases, model, pipelines, known=known,
                                 entries=[*load_collision_baseline(root), *(own or [])])
        return {"errors": [*problems, *report.errors], "skipped": list(report.skipped),
                "counts": dict(report.counts), "heldout": dict(report.heldout),
                "clarify": dict(report.clarify), "resolved": report.resolved,
                "cases": dict(report.cases)}
```

Hat Etappe 5 die Zusammenstellung für `--check --project` in eine eigene Funktion gelegt, ruft `_rule_report` diese auf, statt sie zu wiederholen. `load_collision_baseline` liegt laut Etappe 4 unter `lib.consistency.routing_collisions`.

`get_model` bekommt zwei Felder:

```python
            "intents": dict(load_routing_manifest(root)["intents"]),
            "complexity": {"order": [], "default": None, **dict(getattr(model, "complexity", None) or {})},
```

- [ ] Step 3: Mixin: Routen und ein gemeinsamer Weg für Fehler und Entwürfe

```python
    GET_ROUTES = {
        "/api/routing/model": "_route_get_routing_model",
        "/api/routing/preview": "_route_get_routing_preview",
        "/api/routing/gaps": "_route_get_routing_gaps",
    }
    POST_ROUTES = {
        "/api/routing/preview": "_route_post_routing_preview",
        "/api/routing/explain": "_route_post_routing_explain",
        "/api/routing/simulate": "_route_post_routing_simulate",
    }

    def _send_routing(self, answer: Callable[[], dict]) -> None:
        """``SyncError`` and ``ValueError`` describe the input, so they are HTTP 400.

        ``do_GET`` would turn both into a generic 500.
        """
        from lib.io import SyncError

        try:
            payload = answer()
        except (SyncError, ValueError) as exc:
            return self._send_json({"error": "bad_request", "detail": str(exc)}, status=400)
        return self._send_json(payload)

    def _checked_draft(self, sections: Any) -> dict:
        """Draft sections of a request body; only routing sections, never written."""
        if sections is None:
            return {}
        if not isinstance(sections, dict):
            raise ValueError("'sections' must be an object")
        foreign = sorted(set(sections) - set(RoutingService.DRAFT_SECTIONS))
        if foreign:
            raise ValueError("section not allowed in a draft: " + ", ".join(foreign))
        if not isinstance(sections.get("routing-overrides") or {}, dict):
            raise ValueError("'routing-overrides' must be an object")
        if "quality-pipelines" in sections:
            self._validate_project_section_schema("quality-pipelines", sections["quality-pipelines"])
        return sections

    def _route_get_routing_gaps(self) -> None:
        self._send_routing(self._routing_service().gaps)

    def _route_post_routing_explain(self) -> None:
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected a JSON object")
        draft = self._checked_draft(body.get("sections"))
        self._send_routing(lambda: self._routing_service().explain({**body, "sections": draft}))

    def _route_post_routing_simulate(self) -> None:
        body = self._read_body() or {}
        if not isinstance(body, dict) or set(body) - {"sections"}:
            raise ValueError("expected a JSON object with the optional key 'sections'")
        draft = self._checked_draft(body.get("sections"))
        self._send_routing(lambda: self._routing_service().simulate(draft))
```

`_route_post_routing_preview` nutzt `_checked_draft` statt der eigenen Kopie. Nach V2 Task 10 (R-08) prüft sie Pipelines mit `check_pipeline_config`; diese Fassung wandert dann in `_checked_draft`. `_route_get_routing_model` nutzt `_send_routing`.

- [ ] Step 4: `/api/routing/select` samt Handler löschen, `git grep -n "routing/select" -- scripts docs/ui docs/api tests` ist danach bis auf den Test aus Step 1 leer.
- [ ] Step 5: Tests grün, commit

### Task 5: Ansichten

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-routing.js` — Übersicht, „Wohin?“, Lücken, Regelebene
- Modify: `docs/ui/admin-ui.html` — Import, vier Routen, Navigation im Rollen-Editor, Hilfe-Zuordnung, CSP-Meta
- Modify: `tests/test_admin_routing_insight.py` — Verhalten in Node
- Modify: `tests/test_ui_batch_4_1593_1594.py` — `routingViews` in den Stubs
**Interfaces:** IC-14 (Ansichten, „Wohin?“), IC-15 („In der Admin-UI“, Regelebene), AC-32, AC-43, OE-29, OE-31. **Produces:** `createRoutingViews`. **Consumes:** Endpunkte aus Task 4; `el`, `a11yField`, `renderError`, `renderSyncHint`, `router`, `api`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_insight.py tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py` → vorher liefert `createRoutingViews` ein leeres Objekt, danach grün; Browserprüfung nach Step 6

- [ ] Step 1: Tests schreiben (rot)

```python
from test_ui_batch_4_1593_1594 import _JS_EL, _JS_ROUTING_DOM, _html, _run_node, _slice  # noqa: E402

SCRIPT = (REPO_ROOT / "docs" / "ui" / "admin-routing.js").read_text(encoding="utf-8")

_MODEL = {
    "roles": {"developer": {}, "tester": {}}, "pipelines": {"bugfix": {}},
    "intents": {"build": {}}, "sources": {"developer.triggers": "framework", "tester.triggers": "override"},
    "selections": {"review": {"pick": "all", "rules": [
        {"id": "ui", "source": "framework", "paths": ["**/*.tsx"], "roles": ["ui-reviewer"]}]}},
    "selection_users": {"review": ["quality_pipelines.bugfix.stages.review"]},
    "complexity": {"order": ["C4", "C2"], "default": "C2"}, "collisions": [],
    "violations": ["routing.invalid-entry: override: routing-overrides.roles.tester.priority: bad"],
    "warnings": [], "notes": []}


def _views(body: str, replies: dict) -> dict:
    """Run *body* with ``views`` built on the shared fake DOM and canned replies."""
    script = "\n".join([
        _JS_ROUTING_DOM, _JS_EL,
        _slice(_html(), "function a11yField(", "/** Shared JSON editor"),
        SCRIPT.replace("export function", "function"),
        f"const replies = {json.dumps(replies)}; const sent = []; const went = [];",
        """
        const answer = async (path, body) => {
          sent.push([path, body === undefined ? null : body]);
          if (!(path in replies)) throw new Error("no reply for " + path);
          return replies[path];
        };
        const views = createRoutingViews({ el, a11yField, api: { get: answer, post: answer },
          router: { navigate: (route) => went.push(route) },
          renderError: (err) => el("div", { role: "alert" }, [err.message]),
          renderSyncHint: async (box) => { box.textContent = "sync state"; } });
        (async () => { const out = {};""",
        body,
        "console.log(JSON.stringify(out)); })();",
    ])
    return json.loads(_run_node(script))


_GAPS = {"examples": [{"role": "tester", "missing": ["en"]}], "scenarios": [], "intents": ["unused"],
         "inactive": [], "selections": [], "files": [{"extension": ".py", "count": 2, "example": "a.py"}],
         "violations": []}


def test_overview_counts_and_jumps_to_the_field():
    out = _views("""
    const view = await views.overview(); document.root = view;
    out.text = view.textContent;
    await fire(byLabel(view, "Open routing-overrides.roles.tester.priority"), "click");
    out.went = went; out.focus = views.takeFocus(); out.again = views.takeFocus();
    """, {"/api/routing/model": _MODEL, "/api/routing/gaps": _GAPS})
    assert "sync state" in out["text"]
    for part in ("Roles2", "Intents1", "Selections1", "Pipelines1", "override1"):
        assert part in out["text"]
    assert out["went"] == ["/project/routing"]
    assert out["focus"] == "routing-overrides.roles.tester.priority" and out["again"] is None


_ANSWER = {"roles": [{"role": "ui-reviewer", "rule": "ui", "source": "framework"}], "inactive": ["x-role"],
           "undecided": [{"rule": "x-law", "when": "Rechtstexte", "roles": ["developer"]}],
           "size": "M", "complexity": None, "violations": []}


def test_where_to_sends_files_and_shows_rule_source_and_open_rules():
    out = _views(f"""
    const panel = views.explainPanel({json.dumps(_MODEL)}, () => ({{ "routing-overrides": {{ a: 1 }} }}));
    byId(panel, "explain-files").value = " a/Form.tsx \\n\\nb.py";
    await fire(button(panel, "Check files"), "click");
    out.sent = sent[0]; out.text = byId(panel, "explain-result").textContent;
    """, {"/api/routing/explain": _ANSWER})
    assert out["sent"] == ["/api/routing/explain", {
        "files": ["a/Form.tsx", "b.py"], "selection": "review", "sections": {"routing-overrides": {"a": 1}}}]
    for part in ("ui-reviewer", "framework", "x-role", "Rechtstexte", "The LLM decides"):
        assert part in out["text"]


def test_where_to_for_a_text_shows_hits_and_the_fixed_sentence():                          # AC-43
    reply = {"candidates": [{"owner": "developer", "hits": ["Bauen"], "priority": 5, "not_for": []}],
             "check": ["priority"], "violations": []}
    out = _views(f"""
    const panel = views.explainPanel({json.dumps(_MODEL)}, () => null);
    byId(panel, "explain-task").value = "Bitte bauen";
    await fire(button(panel, "Find triggers"), "click");
    out.sent = sent[0]; out.text = byId(panel, "explain-result").textContent;
    """, {"/api/routing/explain": reply})
    assert out["sent"] == ["/api/routing/explain", {"task": "Bitte bauen"}]
    assert out["text"].startswith("Das Ziel wählt das LLM.") and "Bauen" in out["text"]


def test_gaps_say_none_or_unknown_instead_of_staying_empty():
    out = _views("out.text = (await views.gaps()).textContent;",
                 {"/api/routing/gaps": {**_GAPS, "files": None}})
    assert "tester" in out["text"] and "en" in out["text"] and "unused" in out["text"]
    assert "No gap." in out["text"] and "git could not list" in out["text"]


def test_rule_check_shows_saved_and_draft_numbers():
    report = {"errors": [], "skipped": [], "counts": {"eindeutig": 1}, "heldout": {}, "clarify": {},
              "resolved": 0, "cases": {"x-1": "eindeutig"}}
    out = _views("""
    const panel = views.simulationPanel(() => ({ "routing-overrides": {} }));
    await fire(button(panel, "Check scenarios"), "click");
    out.text = byId(panel, "simulation-result").textContent;
    """, {"/api/routing/simulate": {"cases": 1, "saved": {**report, "counts": {"kein Treffer": 1}},
                                    "draft": report, "changed": [
                                        {"id": "x-1", "before": "kein Treffer", "after": "eindeutig"}]}})
    assert "x-1" in out["text"] and "kein Treffer" in out["text"] and "eindeutig" in out["text"]


def test_a_failed_request_is_announced_and_the_button_works_again():
    out = _views(f"""
    const panel = views.explainPanel({json.dumps(_MODEL)}, () => null);
    const run = button(panel, "Check files");
    await fire(run, "click");
    const result = byId(panel, "explain-result");
    out.text = result.textContent; out.role = result.attrs.role; out.disabled = run.disabled;
    """, {})
    assert "no reply" in out["text"] and out["role"] == "status" and out["disabled"] is False


def test_views_are_wired_and_never_use_html():                                             # AC-32
    html = _html()
    assert SCRIPT.count("export ") == 1 and "innerHTML" not in SCRIPT
    assert 'import { createRoutingViews } from "/admin-routing.js";' in html
    for name in ("overview", "explain", "gaps", "simulation"):
        assert f'router.register("/project/routing/{name}", routingViews.{name})' in html
        assert f'"project/routing/{name}": "project_instance-routing"' in html
```

- [ ] Step 2: `docs/ui/admin-routing.js`

```js
/*
 * Routing views of the admin UI (spec IC-14): overview, "where to?", gaps and
 * the free rule check. Served by one fixed route of admin-server.py. Server
 * text is only ever added as text nodes.
 */
export function createRoutingViews({ el, api, a11yField, router, renderError, renderSyncHint }) {
  const VIEWS = [
    ["/project/routing/overview", "Overview"],
    ["/project/routing", "Roles"],
    ["/project/routing/explain", "Where to?"],
    ["/project/routing/gaps", "Gaps"],
    ["/project/routing/simulation", "Simulation"],
  ];
  const CHECKS = {
    pipeline: "A pipeline and another candidate match: the pipeline comes first.",
    not_for: "A candidate has boundaries (not_for): check whether one applies.",
    priority: "Several roles match: the higher priority wins.",
  };
  let focusPath = null;

  const nav = (current) => el("nav", { "aria-label": "Routing views", class: "btn-row" },
    VIEWS.map(([route, label]) => el("button", { type: "button", class: "btn",
      "aria-current": route === current ? "page" : null,
      onclick: () => router.navigate(route) }, [label])));

  /** Path the role editor should focus after a jump; reading clears it. */
  const takeFocus = () => { const path = focusPath; focusPath = null; return path; };

  const cellOf = (value) => (value !== null && typeof value === "object" ? value : String(value));
  const table = (caption, heads, rows) => el("table", { class: "table" }, [
    el("caption", {}, [caption]),
    el("thead", {}, [el("tr", {}, heads.map((head) => el("th", { scope: "col" }, [head])))]),
    el("tbody", {}, rows.map((row) => el("tr", {}, row.map((value) => el("td", {}, [cellOf(value)]))))),
  ]);

  const page = async (title, route, build) => {
    const wrap = el("div", {}, [el("h1", {}, [title]), nav(route)]);
    try { await build(wrap); }
    catch (err) { wrap.appendChild(renderError(err)); }
    return wrap;
  };

  const routeOf = (path) => (path.startsWith("routing-overrides.") ? "/project/routing"
    : /^quality[-_]pipelines/.test(path) ? "/pipelines" : null);

  // Message format: "<code>: <source>: <path>: <text>".
  const findingList = (messages) => el("ul", {}, messages.map((message) => {
    const path = message.split(": ")[2] || "";
    const item = el("li", {}, [message]);
    const route = routeOf(path);
    if (route) {
      item.appendChild(el("button", { type: "button", class: "btn btn-ghost", "aria-label": `Open ${path}`,
        onclick: () => { focusPath = path; router.navigate(route); } }, ["Open"]));
    }
    return item;
  }));

  /** Button plus live region; a failed request is shown there. */
  const runner = (label, result, request, show) => {
    const button = el("button", { type: "button", class: "btn btn-primary" }, [label]);
    button.addEventListener("click", async () => {
      button.disabled = true;
      result.textContent = "Checking…";
      try { result.replaceChildren(...show(await request())); }
      catch (err) { result.textContent = `Check failed: ${err.message}`; }
      finally { button.disabled = false; }
    });
    return button;
  };
  const resultBox = (id) => el("div", { id, role: "status", "aria-live": "polite" });
  const withDraft = (body, sections) => (sections ? { ...body, sections } : body);

  const overview = () => page("Routing — Overview", "/project/routing/overview", async (wrap) => {
    const model = await api.get("/api/routing/model");
    const sync = el("div", { role: "status", "aria-live": "polite" });
    wrap.appendChild(sync);
    const size = (value) => Object.keys(value || {}).length;
    wrap.appendChild(table("Entries", ["Kind", "Count"], [
      ["Roles", size(model.roles)], ["Intents", size(model.intents)],
      ["Selections", size(model.selections)], ["Pipelines", size(model.pipelines)],
      ["Open collisions", (model.collisions || []).length]]));
    const sources = {};
    for (const source of Object.values(model.sources || {})) {
      for (const name of String(source).split(", ")) sources[name] = (sources[name] || 0) + 1;
    }
    wrap.appendChild(table("Sources", ["Source", "Values"], Object.entries(sources).sort()));
    wrap.appendChild(table("Selections", ["Selection", "Rule", "Source", "Condition", "Roles", "Used by"],
      Object.entries(model.selections || {}).flatMap(([name, entry]) => entry.rules.map((rule) => [
        name, rule.id, rule.source,
        [...(rule.paths || []), ...(rule["path-groups"] || []), ...(rule.when ? [`when: ${rule.when}`] : [])].join(", "),
        rule.roles.join(", "), ((model.selection_users || {})[name] || []).join(", ") || "no stage"]))));
    const findings = [...(model.violations || []), ...(model.warnings || []), ...(model.notes || [])];
    wrap.appendChild(el("h2", {}, ["Findings"]));
    wrap.appendChild(findings.length ? findingList(findings) : el("p", {}, ["No findings."]));
    renderSyncHint(sync);
  });

  const showFiles = (answer) => [
    ...(answer.violations.length ? [findingList(answer.violations)] : []),
    answer.roles.length
      ? table("Specialists", ["Role", "Rule", "Source"], answer.roles.map((r) => [r.role, r.rule, r.source]))
      : el("p", {}, ["No specialist: the role of the stage takes over."]),
    el("p", {}, [`Size ${answer.size}` + (answer.complexity ? `, complexity ${answer.complexity}` : "")]),
    ...(answer.inactive.length ? [el("p", {}, [`Matched but not active here: ${answer.inactive.join(", ")}`])] : []),
    ...(answer.undecided.length ? [table("Open rules. The LLM decides whether they apply.",
      ["Rule", "Topic", "Roles"], answer.undecided.map((r) => [r.rule, r.when, r.roles.join(", ")]))] : []),
  ];
  const showTask = (answer) => [
    el("p", { lang: "de" }, ["Das Ziel wählt das LLM."]),
    ...(answer.violations.length ? [findingList(answer.violations)] : []),
    answer.candidates.length
      ? table("Triggers found", ["Candidate", "Triggers", "Priority", "Boundaries"],
        answer.candidates.map((c) => [c.owner, c.hits.join(", "), c.priority ?? "—",
          c.not_for.map((n) => `${n.when} → ${n.delegate_to}`).join("; ") || "—"]))
      : el("p", {}, ["No trigger occurs in this text."]),
    ...answer.check.map((rule) => el("p", {}, [CHECKS[rule]])),
  ];

  /** ``getSections`` returns the unsaved draft, or null for the saved state. */
  const explainPanel = (model, getSections) => {
    const files = el("textarea", { id: "explain-files", rows: 6, spellcheck: "false" });
    const select = (id, values) => el("select", { id }, values.map((v) => el("option", { value: v }, [v || "default"])));
    const selection = select("explain-selection", Object.keys(model.selections || {}));
    const size = select("explain-size", ["", "S", "M", "L", "XL"]);
    const complexity = select("explain-complexity", ["", ...((model.complexity || {}).order || [])]);
    const task = el("textarea", { id: "explain-task", rows: 3 });
    const result = resultBox("explain-result");
    return el("div", { class: "panel" }, [
      el("h2", {}, ["Where to?"]),
      a11yField({ id: "explain-files", label: "Files, one per line", control: files,
        help: "Paste a list, for example the output of: git diff --name-only <base>" }),
      a11yField({ id: "explain-selection", label: "Selection", control: selection }),
      a11yField({ id: "explain-size", label: "Size", control: size }),
      a11yField({ id: "explain-complexity", label: "Complexity", control: complexity }),
      runner("Check files", result, () => api.post("/api/routing/explain", withDraft({
        files: files.value.split("\n").map((line) => line.trim()).filter(Boolean),
        selection: selection.value,
        ...(size.value ? { size: size.value } : {}),
        ...(complexity.value ? { complexity: complexity.value } : {}),
      }, getSections())), showFiles),
      a11yField({ id: "explain-task", label: "Request text", control: task,
        help: "Shows which triggers occur in the text. It does not predict a target." }),
      runner("Find triggers", result, () => api.post("/api/routing/explain",
        withDraft({ task: task.value }, getSections())), showTask),
      result,
    ]);
  };
  const explain = () => page("Routing — Where to?", "/project/routing/explain", async (wrap) => {
    wrap.appendChild(explainPanel(await api.get("/api/routing/model"), () => null));
  });

  const gaps = () => page("Routing — Gaps", "/project/routing/gaps", async (wrap) => {
    const found = await api.get("/api/routing/gaps");
    wrap.appendChild(el("p", {}, ["Gaps are hints, not errors."]));
    const section = (title, heads, rows) => {
      wrap.appendChild(el("h2", {}, [title]));
      wrap.appendChild(rows.length ? table(title, heads, rows) : el("p", {}, ["No gap."]));
    };
    section("Roles without an example in German or English", ["Role", "Missing"],
      found.examples.map((e) => [e.role, e.missing.join(", ")]));
    section("Roles without a scenario", ["Role"], found.scenarios.map((name) => [name]));
    section("Intents without a role", ["Intent"], found.intents.map((name) => [name]));
    section("References to inactive roles or pipelines", ["From", "To"], found.inactive.map((e) => [e.from, e.to]));
    section("Selections no stage uses", ["Selection"], found.selections.map((name) => [name]));
    if (found.files === null) {
      wrap.appendChild(el("h2", {}, ["Files without a review rule"]));
      wrap.appendChild(el("p", {}, ["Unknown: git could not list the files."]));
    } else {
      section("Files without a review rule", ["Extension", "Files", "Example"],
        found.files.map((e) => [e.extension, e.count, e.example]));
    }
  });

  const showReport = (reply) => {
    const states = [["Saved", reply.saved], ...(reply.draft ? [["Draft", reply.draft]] : [])];
    const keys = [...new Set(states.flatMap(([, report]) => Object.keys(report.counts)))].sort();
    return [
      el("p", {}, [`${reply.cases} cases. This proves unambiguous data, not how an LLM decides.`]),
      table("Trigger situation", ["State", ...keys, "Resolved", "Skipped", "Errors"],
        states.map(([name, r]) => [name, ...keys.map((k) => r.counts[k] || 0), r.resolved, r.skipped.length,
          r.errors.length])),
      ...states.filter(([, r]) => r.errors.length).map(([, r]) => findingList(r.errors)),
      ...(reply.changed.length ? [table("Changed by the draft", ["Case", "Saved", "Draft"],
        reply.changed.map((c) => [c.id, c.before ?? "—", c.after]))] : []),
    ];
  };
  const simulationPanel = (getSections) => {
    const result = resultBox("simulation-result");
    return el("div", { class: "panel" }, [
      el("h2", {}, ["Check scenarios"]),
      el("p", {}, ["Free rule check, no model call."]),
      runner("Check scenarios", result,
        () => api.post("/api/routing/simulate", withDraft({}, getSections())), showReport),
      result,
    ]);
  };
  const simulation = () => page("Routing — Simulation", "/project/routing/simulation", async (wrap) => {
    wrap.appendChild(simulationPanel(() => null));
  });

  return { nav, takeFocus, explainPanel, simulationPanel, overview, explain, gaps, simulation };
}
```

- [ ] Step 3: `docs/ui/admin-ui.html`
  - Erste Anweisung im Modul nach `"use strict";`: `import { createRoutingViews } from "/admin-routing.js";`
  - Vor `viewProjectRouting`: `const routingViews = createRoutingViews({ el, api, a11yField, router, renderError, renderSyncHint });`
  - In `viewProjectRouting` nach der Überschrift `wrap.appendChild(routingViews.nav("/project/routing"));`.
  - Vor `return wrap;`:

```js
  const draftSections = () => ({ "routing-overrides": overrides });
  wrap.appendChild(routingViews.explainPanel(model, draftSections));
  wrap.appendChild(routingViews.simulationPanel(draftSections));
  const jump = routingViews.takeFocus();
  // The router attaches the view after this function returns.
  if (jump) setTimeout(() => focusRemoved(jump), 0);
```

  - Das Formular „Files, one per line“ / „Check selection“ aus Etappe 6a entfällt hier, weil `explainPanel` es ersetzt. Die lesende Tabelle der Auswahlen zieht in die Übersicht; im Rollen-Editor entfällt sie.
  - In `init()` neben der vorhandenen Registrierung vier Zeilen der Form `router.register("/project/routing/overview", routingViews.overview);`, ebenso `explain`, `gaps`, `simulation`.
  - Hilfe-Zuordnung (`"project/routing": …`) um die vier Pfade mit demselben Wert `project_instance-routing` ergänzen.
  - Die Seitenleiste behält den einen Eintrag „Routing“. Damit er auch auf den Unterseiten markiert ist, vergleicht `Router.resolve` zusätzlich `hash.startsWith(n.dataset.route + "/")`, außer bei `"/"`.
- [ ] Step 4: `_ROUTING_STUBS` in `tests/test_ui_batch_4_1593_1594.py` bekommt `const routingViews = { nav: () => el("nav"), takeFocus: () => null, explainPanel: () => el("div"), simulationPanel: () => el("div") };`.
- [ ] Step 5: `python3 tests/test_ui_security_csp_1593_1594.py --fix`, dann den Befehl aus „Verification“.
- [ ] Step 6: Browserprüfung mit eigenem Server: `python3 scripts/admin-server.py --host 127.0.0.1 --port <freier-port> --root <probe-projekt> --no-viz`, Probe-Projekt unter `.tmp/`. Nur Tastatur: alle fünf Ansichten öffnen; einen Befund in der Übersicht öffnen, der Fokus steht danach im Feld; im Rollen-Editor einen Trigger ändern und ohne Speichern „Find triggers“ und „Check scenarios“ auslösen; Konsole ohne CSP-Meldung. Mit eingerichtetem Token erneut laden: Die Seite zeigt den Login, das Skript lädt. Danach `git status --short` im Probe-Projekt: keine Änderung. Die vier verbotenen Browser-Werkzeuge bleiben ungenutzt. Nur den eigenen Server über seine Prozess-ID beenden.
- [ ] Step 7: Tests grün, commit

### Task 6: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/api/admin-ui-reference.md` — vier Ansichten, drei Endpunkte, Quellenangabe auf `scripts/lib/admin_routing.py`
- Modify: `CHANGELOG.md` — neue Ansichten, entfernte Route `/api/routing/select`
- Modify: `docs/plans/2027-01-01-intent-routing-stage-8a-plan.md` — Checkboxen, Messwerte
**Interfaces:** IC-14. **Produces:** Anleitung. **Consumes:** Task 1 bis 5.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `git grep -n "api/routing/select" -- docs/api docs/guides docs/ui scripts` → keine Treffer; `python3 scripts/consistency-check.py` → 0 ERROR; `wc -l scripts/admin-server.py` → kleiner als der Wert aus Task 1

- [ ] Step 1: Abschnitt „Routing“: je Ansicht ein Absatz. „Where to?“ sagt im ersten Satz, dass es für Texte kein Ziel nennt; „Check scenarios“, dass es Daten prüft und kein LLM.
- [ ] Step 2: Endpunkte mit Eingabe, Antwort und den HTTP-400-Fällen aus Task 4.
- [ ] Step 3: Befehle ausführen, Ergebnisse notieren, commit

### Task 7: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S8a. **Consumes:** alle Commits.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8a
**PR:** PR-S8a
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [ ] Step 1: Branch aktualisieren, nach dem Rebase den CSP-Hash neu setzen, pushen, PR mit Zeilenzahl vorher und nachher öffnen; kein Merge ohne Freigabe

## Messung

Task 1 trägt den Ausgangswert ein, Task 6 den Wert nach 8a. Beim Schreiben des Plans wurde nichts gemessen. Erwartung aus den Zeilennummern oben: Dienst, Handler und Guard machen zusammen rund 290 Zeilen aus, dazu kommt, was 3, 4 und 6a dort ergänzen.

## Review Focus

1. **Umzug ohne Verlust:** Jede Zeile, die V2, 3, 4 und 6a im Dienst oder Guard ergänzt haben, ist im neuen Modul. Die vorhandenen Tests müssen ohne inhaltliche Änderung grün sein.
2. **Kein Ziel für Texte:** weder in der Antwort noch in der Ansicht, auch nicht bei genau einem Kandidaten.
3. **Ausfall des Skripts:** Scheitert der Import, startet die ganze UI nicht. Die Route liegt deshalb neben `/` und braucht kein Token; ein Framework-Submodul ohne die Datei ergäbe eine leere Seite. HTML und Skript kommen immer aus demselben Stand.
4. **Entwurf:** „Wohin?“ und die Regelebene rechnen im Rollen-Editor mit dem Entwurf, auf ihren eigenen Seiten mit dem gespeicherten Stand.
5. **Laufzeit:** Lücken über alle Dateien des Repos, siehe Task 3, Step 4.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- Im eigenen Repo: `GET /api/routing/gaps` liefert keine HTTP-500; die Zahlen aus „Check scenarios“ für ein Projekt stimmen mit `python3 scripts/run_role_routing_eval.py --check --project <probe>` überein.

## Self-Review

- Zehn Pflichtfelder je Task, `Files:` vor `Interfaces:`. Task 2 und 3 haben keine gemeinsame Datei.
- AC-Abdeckung: 43 und 44 (Task 3, 4, 5), 45 (Task 1, 2, 6; Endstand in 8b), 33 (Task 2, 3), 32 für die vier neuen Ansichten (Task 5), 28 (kein erzeugter Text). AC-30, 41, 42, 61 (Rest) und 75 gehören zu 8b, weil hier nichts geschrieben wird.
- Auf 8b verschoben, weil es schreibt: Szenario aus der Eingabe anlegen, `GET`/`PUT /api/routing/scenarios`, Entwürfe für das Manifest, Sprung zu Einträgen von Manifest und `routing-extensions`.
- Nicht geprüft: Namen der Hilfsfunktionen im Runner nach Etappe 5; ob `model.roles` im Projekt auch inaktive Rollen enthält (dann meldet „Intents ohne Rolle“ weniger); ob ein vorhandener Test die Liste öffentlicher Pfade festschreibt; ob ein Zielprojekt die UI über einen Proxy unter einem Unterpfad ausliefert, dann passt `/admin-routing.js` nicht. Der Code in diesem Plan ist nicht gelaufen.
