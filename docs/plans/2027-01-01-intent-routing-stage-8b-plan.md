---
pipeline_stages:
  implement: 2
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappe 8b (Admin-UI: Bearbeiten und Speichern) Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Übersicht, Reihenfolge, offene Entscheidungen (OE-n): `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.
> **Knappe Fassung:** Kernverhalten mit Test- und Umsetzungscode; weitere Testfälle stehen je Task als Liste.
**Goal:** Alle Routing-Daten sind in der Admin-UI bearbeitbar: Rollen, Intents, Auswahlen, Pfadgruppen, Einstufung und Szenarien, im Framework-Repo wahlweise als Standard oder nur für dieses Projekt.

**Architecture:** Ein geprüfter Schreibweg für alle YAML-Dateien: Entwurf anwenden, prüfen, Text erzeugen, Kommentarverlust melden, schreiben. Der Abschnitts-Editor zieht dafür nach `scripts/lib/yaml_section_edit.py`. Änderungen am Manifest beschreibt `scripts/lib/routing_edit.py` als reine Funktionen; geprüft wird mit demselben Resolver wie beim Sync, nur mit dem Entwurf statt der Datei.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla-JS, Node nur in Tests.

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Status APPROVED; IC-14, IC-16 „Löschen“, IC-17 „Anpassung im Projekt“, Stufe 8b)

## Kopf der Etappe

| Punkt | Wert |
|---|---|
| Ziel | Editoren samt Schreibwegen für Manifest, Projekt und Szenarien |
| Hängt ab von | 8a und 6c (gemergt), damit auch 2 bis 6b |
| PR #1885 | gemergt (`_locked_project_config`, `_BASE_HASH_PATHS`) |
| Issues | Teilstück von #1273 |
| AC | 30, 32, 41, 42, 45 (Endstand), 61 (Rest: Manifest-Einträge, Pfadgruppen), 75, 33, 28 |
| Budget (IC-10) | 0 Bytes |
| Risiko | hoch: schreibt Framework- und Projektdateien. Schutz: Prüfung vor dem Schreiben, Hash, Sperre, Sicherung, Bestätigung bei Kommentarverlust (R-09) |
| Aufwand | XL, rund 14 Dateien, etwa 14 bis 20 Agentenläufe, 9 Tasks |
| Rückweg | Git-Revert. Geschriebene Dateien bleiben gültig |

## Global Constraints

- **Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`; der Main Chat reicht nur den Brief ein und dispatcht keine Worker direkt.
- Nichts wird geschrieben, solange die Prüfung eine neue Verletzung findet. Jede Ablehnung (400, 403, 404, 409) und jeder `dry_run` lässt alle Dateien byteidentisch.
- Sperren: beim Manifest erst `_ROLE_DEFAULTS_WRITE_LOCK`, dann `_PROJECT_CONFIG_WRITE_LOCK`. Keine dritte Sperre.
- Die UI startet keinen Sync. JavaScript mischt keine Skala; es fragt den Server mit dem Entwurf.
- Nach jeder Änderung am Inline-Skript: `python3 tests/test_ui_security_csp_1593_1594.py --fix`.
- Kein Vergleich mit einem Providernamen; neue Python-Module unter 600 Zeilen; kein Importzyklus; kein LLM-Lauf.
- Erzeugte Dateien nur per `python3 scripts/sync.py`. Testaufruf: `python3 -m pytest -p no:homeassistant <Dateien>`.

## File Structure

| Datei | Zweck | Task |
|---|---|---|
| Create `scripts/lib/yaml_section_edit.py` | Abschnitts-Editor als Textfunktion, geprüftes Speichern (Umzug) | 2 |
| Modify `scripts/admin-server.py` | nutzt das Modul, `save_document`, Routentabellen | 2, 3, 4 |
| Modify `scripts/lib/routing_source.py` | `manifest_draft` | 2 |
| Create `scripts/lib/routing_edit.py` | Änderung, Nutzer, Prüfung, Szenarien | 3, 5 |
| Modify `scripts/lib/admin_routing.py` | Schreibrouten, Vergleiche, Modellfelder | 3, 4, 5 |
| Modify `scripts/lib/routing_insight.py` | `scale_view` | 4 |
| Modify `docs/ui/admin-routing.js`, `docs/ui/admin-ui.html` | Editoren, Ziel, Bestätigung | 6, 7 |
| Create `tests/test_routing_edit.py`, `tests/test_admin_routing_edit.py` | Funktionen, Schreibwege, UI | 2 bis 7 |
| Modify `docs/api/admin-ui-reference.md`, `docs/guides/framework-reference.md`, `CHANGELOG.md` | Doku | 8 |

**Echte Fundstellen (`origin/main` @ 5d34fc0c):** in `scripts/admin-server.py`: `SaveRejectedError` `:1731`, Sperren `:1970`/`:1974`, `_parses_to` `:3838`, `RoleDefaultsEditor` `:3880`, `_split_dict_children` `:4016`, `_build_role_defaults_section_body` `:4108`, `render_section` `:4288`, `save_checked` `:4322`, `update_section` `:4344`, `_file_hash` bis `_finish_checked_save` `:4400-4437`, `_assert_unused` `:4484`, `_guard_dry_run` `:6708`, `_write_project_section` `:8758`. UI: `confirmPipelineSave` `docs/ui/admin-ui.html:5589`, `stageCard` `:6100`. Nach 8a und den Vorab-Korrekturen verschoben; nach Namen suchen.

**Zwei Fehler im vorhandenen Editor** (aus dem Code gelesen, Task 2 belegt sie zuerst mit Tests):

1. `_split_dict_children` (`:4030`) hält eine eingerückte Kommentarzeile mit Doppelpunkt für einen Schlüssel; der Editor löscht sie dann. Verletzt AC-42.
2. `_scalar_dump` (`:4126`) schreibt einen geänderten Text als `abc` plus Zeile `...`. Das beendet das YAML-Dokument, `_parses_to` lehnt ab, und der ganze Abschnitt wird ohne Kommentare neu geschrieben. Betrifft jeden Intent.

**Überschneidung mit den Vorab-Korrekturen:** V2 Task 7 und 8 ändern `_build_dict_child`, `_parses_to`, `render_section` und die Löschschleifen; V3 ändert `savePipelines` und `deletePipeline`. Diese Fassungen ziehen mit um. PR #1885 ändert `_guard_dry_run` und `_route_put_config`.

## Interfaces

**Konsumiert:** `RoutingRoutes`, `RoutingService`, `createRoutingViews` (8a); `selection_users`, `path_group_users` (6a); `render_rating`, `render_matrix` (6b); `routing.scale-drift` und `routing.invalid-scale` als HTTP 400 (6c); `framework_collision_findings`, `askReason` (4); `scenario_problems`, `PROJECT_FILE` (5); `_locked_project_config` (PR #1885).

**Produziert:**

```python
# scripts/lib/yaml_section_edit.py (umgezogen, Namen bleiben)
class SectionEditor:
    def render_text(self, text: str, key: str, value: Any) -> str: ...
# scripts/admin-server.py
class RoleDefaultsEditor(SectionEditor):
    def __init__(self, ctx, path: Path | None = None, *, framework: bool = True) -> None: ...
    def save_document(self, change, check, *, what, base_hash=None, dry_run=False,
                      allow_lossy=False, extra=None) -> dict: ...
# scripts/lib/routing_source.py
@contextmanager
def manifest_draft(document: Mapping) -> Iterator[None]: ...
# scripts/lib/routing_edit.py
def manifest_change(section: str, name: str, body: Any) -> dict: ...                 # ValueError
def apply_change(document: Mapping, change: Mapping) -> dict: ...                    # FileNotFoundError
def entry_users(document, project, pipelines, section: str, name: str) -> list[str]: ...
def removed_users(document, project, pipelines, change: Mapping) -> dict[str, list[str]]: ...
def manifest_errors(root: Path, old: Mapping, new: Mapping, resolve: Callable[[], Any]) -> list[str]: ...
def apply_scenario(document: Mapping, case_id: str, case: Any, *, project: bool) -> dict: ...
# scripts/lib/routing_insight.py
def scale_view(model, base_model, cells: Sequence[Mapping]) -> dict | None: ...
```

| Endpunkt | Inhalt | Antwort |
|---|---|---|
| `PUT /api/routing/manifest/{roles,intents,selections,path-groups}/<name>` | `{entry, rename_from?}` | wie `PUT /api/pipelines/<name>`; 400, 403, 404, 409 (`stale`, `in_use`, `lossy`) |
| `DELETE` auf denselben Pfad | – | 409 `in_use` mit `used_by` |
| `PUT /api/routing/manifest/complexity` | `{entry, matrix?}` | wie oben |
| `PUT /api/routing/project` | `{sections: {routing-overrides?, routing-extensions?}}`; `null` entfernt | wie oben, Datei `project.yaml` |
| `POST /api/routing/preview` | zusätzlich `manifest: {section, name, body}` und `diff: true` | zusätzlich `yaml_diff`, `text_diff`, `scale` |
| `GET /api/routing/scenarios` | – | `{framework: [...] oder null, project: [...], base_hash}` |
| `PUT /api/routing/scenarios/<id>` | `{target: "framework" oder "project", case}`; `case: null` löscht | wie oben |

`GET /api/routing/model` bekommt `manifest` (nur `super_admin`, sonst `null`), `extensions`, `can_edit_framework`, `base_hash: {manifest, project}`, `scale`.

## Neue offene Entscheidungen

Alle OE-n dieses Abschnitts sind am 2027-01-01 vom Nutzer entschieden (Ergebnis siehe Übersicht: alle A, außer OE-21 = B).

| ID | Widerspruch und Fundort | Optionen | Empfehlung | Etappe | Blockiert Start |
|---|---|---|---|---|---|
| OE-32 | IC-14: je Endpunkt „ein Eintrag“. Umbenennen eines Intents ändert aber auch Rollen; eine neue Framework-Klasse ist ohne Matrixspalte ungültig | A: diese zwei Folgeänderungen im selben Schreiben. B: ein Eintrag je Aufruf | **A**: bei B ist eine neue Klasse nicht speicherbar | 8b | ja, Task 3 |
| OE-33 | IC-14: „andere Bereiche werden hier nicht verschoben“, der Editor soll aber wiederverwendet werden, und AC-45 begrenzt `admin-server.py` | A: nur den Text-Teil nach `lib` ziehen. B: Editor hineinreichen | **A**: kein Verhalten ändert sich, Namen bleiben importiert | 8b | nein |
| OE-34 | Eine Klasse und ihre Zellen liegen in zwei Abschnitten von `project.yaml`; der vorhandene Endpunkt schreibt nur einen | A: `PUT /api/routing/project` schreibt beide. B: zwei Aufrufe | **A**: kein halber Stand nach einem Fehler | 8b | nein |
| OE-35 | Ziel für Szenarien ist `catalog.manual.yaml`; dort liegen auch Kern- und `heldout`-Fälle, die die Messung absichern | A: diese Fälle in der UI nur lesbar. B: alles änderbar | **A**: ihre Zahl ist durch Tests festgelegt | 8b | nein |
| OE-36 | IC-14: Rolle „auf `name_only` stellen“; im Framework liegt `addressability` in `role-defaults.yaml` | A: im Projekt umstellen, im Framework Verweis auf die Rollen-Ansicht. B: eigener Schreibweg | **A**: entspricht der Zeile „Rechte- und Modellfelder“ | 8b | nein |

Angewendet: OE-15, OE-24, OE-31.

## Parallelisierungs-Matrix

```mermaid
flowchart TD
  W1["Welle 1: Task 1"] --> W2["Welle 2: Task 2"] --> W3["Welle 3: Task 3"] --> W4["Welle 4: Task 4"] --> W5["Welle 5: Task 5"] --> W6["Welle 6: Task 6"] --> W7["Welle 7: Task 7"] --> W8["Welle 8: Task 8"] --> W9["Welle 9: Task 9"]
```

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 bis 9 | je ein Task, task-1 bis task-9 | — | — | 1 |

Task 3, 4 und 5 ändern alle `scripts/lib/admin_routing.py`, Task 6 und 7 beide `docs/ui/admin-routing.js`. Etappe 9 darf bis zu ihrem UI-Teil daneben laufen.

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P8b | PR-S8b, Branch `feat/intent-routing-admin-editors` | task-1 bis task-9 | alle `Verification:` grün beobachtet; AC-45 gegen den Wert „vor 8“; Browserbeleg aus Task 7; offene Befunde: keine |

Wird der PR zu groß: Schnitt nach Task 5 (Server zuerst, UI danach).

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Ausgangsstand messen | tester | P8b | — | — | — | — |
| 2 | Gemeinsamer Schreibweg | senior-developer | P8b | task-1 | — | — | `refactor: share the checked yaml section editor` |
| 3 | Manifest schreiben | senior-developer | P8b | task-2 | — | — | `feat: edit the routing manifest through the admin api` |
| 4 | Projekt schreiben, Vergleiche, Skala | senior-developer | P8b | task-3 | — | — | `feat: save project routing with comment protection` |
| 5 | Szenarien | developer | P8b | task-4 | — | — | `feat: edit routing scenarios through the admin api` |
| 6 | UI: Ziel, Rollen, Intents, Pipelines | developer | P8b | task-5 | — | — | `feat: edit routing roles and intents in the admin ui` |
| 7 | UI: Spezialisten, Einstufung, Szenario | developer | P8b | task-6 | — | — | `feat: edit specialists and the rating scale in the admin ui` |
| 8 | Doku | documenter | P8b | task-7 | — | — | `docs: describe routing editors` |
| 9 | Push und PR | git | P8b | task-8 | — | — | — |

### Task 1: Ausgangsstand messen

**Agent:** tester
**Files:**
- Modify: — (nur Messung, Ergebnis unter „Messung“)
**Interfaces:** AC-45. **Produces:** Vergleichswert. **Consumes:** Wert „vor 8“ aus Plan 8a, Task 1.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `wc -l scripts/admin-server.py` → Zahl steht neben dem Wert vor 8

- [ ] Step 1: Prüfen, dass 8a und 6c gemergt sind und `git grep -n "_locked_project_config" scripts/admin-server.py` trifft. Sonst anhalten.
- [ ] Step 2: Messen; `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_routing_api.py tests/test_admin_routing_insight.py tests/test_admin_server.py` → Ergebnis notieren.

### Task 2: Gemeinsamer Schreibweg

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/yaml_section_edit.py` — umgezogener Text-Teil
- Modify: `scripts/admin-server.py` — Importe, `RoleDefaultsEditor`, `save_document`
- Modify: `scripts/lib/routing_source.py` — `manifest_draft`
- Create: `tests/test_routing_edit.py` — Editor, Entwurf
**Interfaces:** IC-14, AC-42, AC-45, OE-33. **Produces:** `SectionEditor`, `save_document`, `manifest_draft`. **Consumes:** Editor mit den Korrekturen aus V2.
**Depends on:** task-1
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_edit.py tests/test_pipeline_editing.py tests/test_admin_server.py tests/test_admin_issue_1681_1685.py tests/test_import_acyclicity.py` → vorher `ModuleNotFoundError`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
"""Editing the routing manifest as text and as data (IC-14)."""
import copy
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.routing_source import load_routing_manifest, manifest_draft  # noqa: E402
from lib.yaml_section_edit import SectionEditor  # noqa: E402

SMALL = """\
schema: 1
intents:
  # codes: short names, used in the table
  build: "Umsetzen"
  review: "Prüfen"   # kept
roles:
  # first: see the guide
  developer:
    triggers: [Bauen]
  # second: no triggers yet
  tester:
    triggers: [Testen]  # kept too
"""


@pytest.mark.parametrize("section,name,value,old,new", [                                  # AC-42
    ("roles", "developer", {"triggers": ["Umbauen"]}, "    triggers: [Bauen]\n", "    triggers:\n    - Umbauen\n"),
    ("intents", "build", "Code schreiben", '  build: "Umsetzen"\n', "  build: Code schreiben\n"),
])
def test_only_the_changed_entry_is_rewritten(section, name, value, old, new):
    document = yaml.safe_load(SMALL)
    document[section][name] = value
    assert SectionEditor().render_text(SMALL, section, document[section]) == SMALL.replace(old, new)


def test_draft_replaces_the_file_only_inside_the_block():
    stored = load_routing_manifest(REPO_ROOT)
    draft = copy.deepcopy(stored)
    draft["intents"]["x-new"] = "Neu"
    with manifest_draft(draft):
        load_routing_manifest(REPO_ROOT)["intents"].clear()       # readers get their own copy
        assert "x-new" in load_routing_manifest(REPO_ROOT)["intents"]
    assert load_routing_manifest(REPO_ROOT) == stored
```

Weiterer Fall: am echten Manifest je Abschnitt einen Eintrag ändern; alle Zeilen außerhalb dieses Eintrags sind gleich.

- [ ] Step 2: Umzug, unverändert: `SaveRejectedError`, `_section_header_re`, `_parses_to`, `_dump_section_fresh`, die statischen Helfer und `_build_role_defaults_section_body`, `_file_hash`, `_assert_fresh`, `_assert_no_findings`, `_finish_checked_save`, `_assert_unused`. `admin-server.py` importiert sie unter den alten Namen. `SectionEditor.render_text` ist der Rumpf von `render_section`, arbeitet auf dem übergebenen Text und gibt nur den neuen Text zurück. `_finish_checked_save` und `_assert_no_findings` bekommen `what: str = "pipeline config"` für die Meldung.
- [ ] Step 3: Die zwei Fehler beheben

```python
# _split_dict_children, condition of the outer loop
            if (indent == base_indent and ":" in stripped
                    and not stripped.startswith(("-", "#"))):

# _build_dict_child, scalar branches (new entry: ["\n"] instead of trailing)
                    # A scalar dumped on its own ends with "...", which closes the document.
                    return self._indent_yaml_dump({k: v}, base_indent) + trailing
```

`ID_LISTS = ("reflection_pairs", "cases")` ersetzt an beiden Stellen den Vergleich mit `"reflection_pairs"`; `cases` braucht Task 5.

- [ ] Step 4: `save_document` in `RoleDefaultsEditor`

```python
    def save_document(self, change, check, *, what, base_hash=None, dry_run=False,
                      allow_lossy=False, extra=None) -> dict:
        """Change, check and write the whole file under both write locks."""
        path = self.path()                       # own path or role-defaults.yaml
        self._assert_writable(path)
        with _ROLE_DEFAULTS_WRITE_LOCK, _PROJECT_CONFIG_WRITE_LOCK:
            _assert_fresh(path, base_hash)
            old = self.load()
            new = change(copy.deepcopy(old))
            errors = check(old, new, self._ctx.config_manager.read("project"))
            before = after = path.read_text(encoding="utf-8") if path.exists() else ""
            for key, value in new.items():
                if repr(old.get(key)) != repr(value):
                    after = self.render_text(after, key, value)
            return _finish_checked_save(
                path, before, after, errors, [],
                lambda: {**self._write_text(after), **(extra or {})},
                dry_run=dry_run, allow_lossy=allow_lossy, what=what)
```

`save_checked` ruft es mit `lambda doc: {**doc, key: change(doc.get(key))}` und `_framework_save_errors` auf. `_write_text` ist der hintere Teil von `update_section` (Sicherung, temporäre Datei, `os.replace`, Cache leeren). Bei `framework=False` entfällt nur die Prüfung auf `super_admin`; der Schutz der Projektwurzel bleibt.

- [ ] Step 5: `manifest_draft`

```python
_DRAFT: ContextVar[Mapping | None] = ContextVar("routing_manifest_draft", default=None)


@contextmanager
def manifest_draft(document: Mapping) -> Iterator[None]:
    """Let every reader in this thread see *document* instead of the file."""
    token = _DRAFT.set(document)
    try:
        yield
    finally:
        _DRAFT.reset(token)
```

`load_routing_manifest` nimmt `copy.deepcopy(_DRAFT.get())`, wenn gesetzt, statt der Datei; alle Prüfungen danach bleiben.

- [ ] Step 6: Tests grün, commit

### Task 3: Manifest schreiben

**Agent:** senior-developer
**Files:**
- Create: `scripts/lib/routing_edit.py` — Änderung, Nutzer, Prüfung
- Modify: `scripts/lib/admin_routing.py` — Routen `PUT` und `DELETE`
- Modify: `scripts/admin-server.py` — Tabellen, `_guard_dry_run`, `_section_store`
- Create: `tests/test_admin_routing_edit.py` — Schreibwege
**Interfaces:** IC-14 (API), AC-41, AC-42, AC-61, OE-32. **Produces:** Funktionen in `routing_edit.py`. **Consumes:** `save_document`, `manifest_draft`, `selection_users`, `path_group_users`.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_routing_edit.py tests/test_admin_routing_edit.py tests/test_import_acyclicity.py` → vorher HTTP 404, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
"""Write paths of the routing editors: right file, 403, 409, comments (IC-14)."""
import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from tests.test_pipeline_editing import _set_mode, _sha, api  # noqa: E402,F401

MANIFEST = Path("config/routing/manifest.yaml")
CATALOG = Path("tests/routing-llm-eval/roles/catalog.manual.yaml")


@pytest.fixture
def edit(api, tmp_path):  # noqa: F811
    for name in (MANIFEST, CATALOG):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / name, tmp_path / name)
    api.manifest, api.catalog = tmp_path / MANIFEST, tmp_path / CATALOG
    api.scenarios = api.project.with_name("routing-scenarios.yaml")
    return api


def _files(edit) -> dict:
    return {path: path.read_bytes() for path in (
        edit.manifest, edit.framework, edit.project, edit.catalog, edit.scenarios) if path.exists()}


def _changed(edit, before: dict) -> set:
    after = _files(edit)
    return {path for path in {*before, *after} if before.get(path) != after.get(path)}


def _manifest(edit) -> dict:
    return yaml.safe_load(edit.manifest.read_text(encoding="utf-8"))


def _put(edit, path, entry, query="", **more):
    return edit("PUT", f"/api/routing/manifest/{path}{query}", {"entry": entry, **more})


def _changes(edit) -> dict:
    """One valid change per manifest row of the table in IC-14."""
    data = _manifest(edit)
    review = data["selections"]["review"]
    return {
        "roles/developer": {**data["roles"]["developer"], "priority": 42},
        "intents/x-probe": "Probe",
        "selections/review": {**review, "rules": list(reversed(review["rules"]))},
        "path-groups/sensitive": [*data["path-groups"]["sensitive"], "**/x-probe/**"],
        "complexity": {**data["complexity"], "default": data["complexity"]["order"][0]}}


def test_each_manifest_row_changes_only_the_manifest(edit):                               # AC-41
    for path, entry in _changes(edit).items():
        before = _files(edit)
        status, reply = _put(edit, path, entry, "?allow_lossy=1")
        assert status == 200, (path, reply)
        assert _changed(edit, before) == {edit.manifest} and reply["base_hash"] == _sha(edit.manifest)


def test_project_mode_and_stale_hash_change_nothing(edit, tmp_path, monkeypatch):         # AC-41
    before, changes = _files(edit), _changes(edit)
    for path, entry in changes.items():
        assert _put(edit, path, entry, "?base_hash=" + "0" * 64)[0] == 409, path
    _set_mode(monkeypatch, tmp_path, "project_admin")
    for path, entry in changes.items():
        assert _put(edit, path, entry)[0] == 403, path
    assert _files(edit) == before


@pytest.mark.parametrize("path,user", [                                                   # AC-61
    ("selections/review", "stages.review"), ("path-groups/sensitive", "floor-for"),
    ("path-groups/delivery", "security")])
def test_used_entries_cannot_be_removed(edit, path, user):
    before = _files(edit)
    status, reply = edit("DELETE", f"/api/routing/manifest/{path}")
    assert (status, reply["error"]) == (409, "in_use") and _files(edit) == before
    assert any(user in found for found in reply["used_by"])


def test_renaming_an_intent_renames_it_in_its_roles(edit):                                # OE-32
    data = _manifest(edit)
    role, intent = next((name, entry["intents"][0]) for name, entry in data["roles"].items()
                        if entry.get("intents"))
    status, reply = _put(edit, "intents/x-renamed", data["intents"][intent], "?allow_lossy=1",
                         rename_from=intent)
    assert status == 200, reply
    assert intent not in _manifest(edit)["intents"]
    assert "x-renamed" in _manifest(edit)["roles"][role]["intents"]


def test_new_framework_class_needs_its_matrix_column(edit):                               # AC-75
    data = _manifest(edit)
    scale, matrix = data["complexity"], data["selections"]["implement"]["matrix"]
    base = scale["order"][1]
    entry = {**scale, "order": [*scale["order"][:2], "C9", *scale["order"][2:]],
             "levels": {**scale["levels"], "C9": {"base": base, "short": "Probe", "criteria": [
                 {"id": "probe", "ask": "Ist es eine Probe?", "yes": "Eine Probe.",
                  "no": {"task": "Anderes.", "level": base, "why": "Keine Probe."}}]}}}
    assert _put(edit, "complexity", entry, "?allow_lossy=1")[0] == 400
    column = {size: {**row, "C9": row[base]} for size, row in matrix.items()}
    assert _put(edit, "complexity", entry, "?allow_lossy=1", matrix=column)[0] == 200
```

Weitere Fälle: `dry_run` schreibt nichts und zeigt den Vergleich; Kommentar im Eintrag → 409 `lossy`, mit `allow_lossy=1` 200; Löschen eines benutzten Intents nennt Framework- und Projektrollen; Umbenennen einer benutzten Auswahl → 409; unbenutzter Intent löschbar, zweites Löschen 404; 400 bei unbekanntem Abschnitt, falschem Typ, unbekannter Rolle, Name mit Großbuchstaben oder `/`, `entry: null` per `PUT`. Braucht der Resolver im Wegwerf-Root weitere Dateien (etwa `agents/`), kopiert die Fixture sie (nicht geprüft).

- [ ] Step 2: `scripts/lib/routing_edit.py`

```python
"""Changes the routing editors make to the manifest (IC-14), as pure functions.

A change is ``{"section", "name", "entry", "rename_from"?, "matrix"?}``;
``entry: None`` deletes. Preview and save use the same description.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Callable, Mapping

from .io import SyncError
from .routing_manifest import framework_routing_model
from .routing_selection import path_group_users, selection_users
from .routing_source import load_routed_roles, manifest_draft, manifest_location_findings

_TYPES = {"roles": dict, "intents": str, "selections": dict, "path-groups": list}
_NAME = re.compile(r"[a-z][a-z0-9-]{0,49}")


def _mapping(value: Any) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def manifest_change(section: str, name: str, body: Any) -> dict:
    """Check the form of a request; the content is judged by the resolver."""
    scale = section == "complexity"
    if not scale and section not in _TYPES:
        raise ValueError(f"unknown manifest section: {section!r}")
    allowed = {"entry", "matrix"} if scale else {"entry", "rename_from"}
    if not isinstance(body, Mapping) or "entry" not in body or set(body) - allowed:
        raise ValueError("expected an object with the keys: " + ", ".join(sorted(allowed)))
    if scale:
        if name or not all(isinstance(value, Mapping) for value in body.values()):
            raise ValueError("complexity takes no name; its values are objects")
    else:
        for label in (name, body.get("rename_from", name)):
            if not isinstance(label, str) or not _NAME.fullmatch(label):
                raise ValueError(f"invalid name: {label!r}")
        if body["entry"] is not None and type(body["entry"]) is not _TYPES[section]:
            raise ValueError(f"{section}.{name}: expected a {_TYPES[section].__name__}")
    return {**copy.deepcopy(dict(body)), "section": section, "name": name}


def apply_change(document: Mapping, change: Mapping) -> dict:
    new = copy.deepcopy(dict(document))
    section, name, entry = change["section"], change["name"], change["entry"]
    if section == "complexity":
        new["complexity"] = entry
        if "matrix" in change:
            new["selections"]["implement"]["matrix"] = change["matrix"]
        return new
    entries = dict(_mapping(new.get(section)))
    old_name = change.get("rename_from", name)
    if (entry is None or old_name != name) and old_name not in entries:
        raise FileNotFoundError(f"{section}.{old_name}")
    if old_name != name:
        if name in entries:
            raise ValueError(f"{section}.{name} already exists")
        entries = {name if key == old_name else key: value for key, value in entries.items()}
        if section == "intents":
            for role in new["roles"].values():
                if old_name in (role.get("intents") or ()):
                    role["intents"] = [name if code == old_name else code for code in role["intents"]]
    if entry is None:
        del entries[name]
    else:
        entries[name] = entry
    new[section] = entries
    return new


def entry_users(document, project, pipelines, section, name) -> list[str]:
    """Everything that refers to one manifest entry, in the framework and the project."""
    project = _mapping(project)
    overrides, extensions = (_mapping(project.get(key)) for key in ("routing-overrides", "routing-extensions"))
    if section == "intents":
        return [f"{prefix}roles.{role}.intents"
                for prefix, roles in (("", document.get("roles")), ("routing-overrides.", overrides.get("roles")))
                for role, entry in _mapping(roles).items() if name in (_mapping(entry).get("intents") or ())]
    own = [f"{key}.{section}.{name}" for key, part in (("routing-overrides", overrides), ("routing-extensions", extensions))
           if name in _mapping(part.get(section))]
    if section == "selections":
        return [*selection_users(name, pipelines, project), *own]
    if section == "path-groups":
        levels = _mapping(_mapping(document.get("complexity")).get("levels"))
        return [*path_group_users(name, _mapping(document.get("selections"))),
                *(f"routing-extensions.{user}" for user in
                  path_group_users(name, _mapping(extensions.get("selections")))),
                *(f"complexity.levels.{level}.floor-for" for level, entry in levels.items()
                  if name in (_mapping(entry).get("floor-for") or ())), *own]
    return []


def removed_users(document, project, pipelines, change) -> dict[str, list[str]]:
    """Users that block a change; renaming an intent takes its manifest roles along."""
    section, name, entry = change["section"], change["name"], change["entry"]
    gone = change.get("rename_from", name)
    if section == "complexity" or (gone == name and entry is not None):
        return {}
    users = entry_users(document, project, pipelines, section, gone)
    if section == "intents" and entry is not None:
        users = [user for user in users if user.startswith("routing-overrides.")]
    return {f"{section}.{gone}": users}


def _findings(root: Path, document: Mapping, resolve: Callable[[], Any]) -> list[str]:
    from .consistency.report import Severity
    from .consistency.routing_collisions import framework_collision_findings

    with manifest_draft(document):
        try:
            return list(dict.fromkeys([
                *framework_routing_model(root).violations,
                *(": ".join(finding) for finding in
                  manifest_location_findings(load_routed_roles(root), document)),
                *resolve().violations,
                *(finding.message for finding in framework_collision_findings(root)
                  if finding.severity is Severity.ERROR)]))
        except SyncError as error:
            return [str(error)]


def manifest_errors(root, old, new, resolve) -> list[str]:
    """Findings *new* adds; ``resolve`` builds the project's model, so an edit cannot break it."""
    stored = set(_findings(root, old, resolve))
    return [finding for finding in _findings(root, new, resolve) if finding not in stored]
```

Nicht geprüft: Ort von `Severity`; Reihenfolge der drei Texte von `manifest_location_findings`; dass `framework_routing_model` Auswahl und Skala mitprüft. Vor dem Umsetzen nachsehen.

- [ ] Step 3: Routen im Mixin

```python
    PUT_PREFIX_ROUTES = (("/api/routing/manifest/", "_route_put_routing_manifest"),)
    DELETE_PREFIX_ROUTES = (("/api/routing/manifest/", "_route_delete_routing_manifest"),)

    def _save_manifest(self, change: dict, options: Mapping) -> dict:
        """Check and write one change; the store answers 403 outside super_admin."""
        root, service = self._service_context().agent_meta_root(), self._routing_service()

        def _change(document: dict) -> dict:
            project = self._service_context().config_manager.read("project")
            _assert_unused(removed_users(document, project, load_quality_pipelines(str(root)), change))
            return apply_change(document, change)

        def _resolve():
            return service._resolve(service._effective_config({})[0])[1]

        return self._section_store(root / MANIFEST_FILE).save_document(
            _change, lambda old, new, _project: manifest_errors(root, old, new, _resolve),
            what="routing manifest", **options)

    def _route_put_routing_manifest(self, suffix: str) -> None:
        section, _, name = suffix.partition("/")
        change = manifest_change(section, name, self._read_body())
        if change["entry"] is None:
            raise ValueError("use DELETE to remove an entry")
        self._send_json(self._save_manifest(change, self._save_options()))

    def _route_delete_routing_manifest(self, suffix: str) -> None:
        section, _, name = suffix.partition("/")
        self._send_json(self._save_manifest(
            manifest_change(section, name, {"entry": None}), self._save_options()))
```

- [ ] Step 4: `admin-server.py`: Präfixtabellen mit `*RoutingRoutes.PUT_PREFIX_ROUTES` und `*RoutingRoutes.DELETE_PREFIX_ROUTES`; `_section_store(path, **options)` gibt `RoleDefaultsEditor(self._service_context(), path, **options)` zurück; `_guard_dry_run` und `_BASE_HASH_PATHS` bekommen den Präfix `/api/routing/`.
- [ ] Step 5: Tests grün, commit

### Task 4: Projekt schreiben, Vergleiche, Skala

**Agent:** senior-developer
**Files:**
- Modify: `scripts/lib/admin_routing.py` — `PUT /api/routing/project`, Vorschau, Modellfelder
- Modify: `scripts/lib/routing_insight.py` — `scale_view`
- Modify: `scripts/admin-server.py` — `_write_project_section` delegiert
- Modify: `tests/test_admin_routing_edit.py`, `tests/test_routing_insight.py`, `tests/test_admin_routing_api.py` — Verträge
**Interfaces:** IC-14 („Speichern“, Kommentarschutz), IC-17, AC-41, AC-42, AC-75, OE-34. **Produces:** `_save_routing_sections`, `scale_view`, `yaml_diff`, `text_diff`. **Consumes:** `_locked_project_config`, `_finish_checked_save`, Guard aus 3, 4, 6a, 6c.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_edit.py tests/test_routing_insight.py tests/test_admin_routing_api.py tests/test_pipeline_editing.py` → vorher HTTP 404 auf `/api/routing/project`, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
OWN = {"after": "C2", "base": "C3", "short": "fremder Dienst über fertige Bibliothek",
       "takes": ["new-dependency"], "criteria": [
           {"id": "x-service", "ask": "Ruft der Code einen fremden Dienst auf?", "yes": "Zahlungsanbieter."}]}


def _extend(**parts):
    return {"routing-extensions": {"schema": 1, **parts}}


def _override(**parts):
    return {"routing-overrides": parts}


ROWS = [                                                                                  # AC-41
    _override(roles={"developer": {"priority": 42}}),
    _override(selections={"review": {"disable-rules": ["ui"]}}),
    _override(complexity={"default": "C3"}),
    {**_extend(complexity={"levels": {"x-C2b": OWN}}), **_override(selections={"implement": {"cells": [
        {"size": "S", "level": "x-C2b", "role": "developer", "replaces": "senior-developer"}]}})},
    _extend(**{"path-groups": {"sensitive": ["src/billing/**"]}}),
    _extend(roles={"tester": {"triggers": ["Zauberlauf"]}}),
    _extend(selections={"papers": {"pick": "all", "rules": [
        {"id": "x-docs", "paths": ["docs/**"], "roles": ["documenter"]}]}})]


@pytest.mark.parametrize("sections", ROWS)
@pytest.mark.parametrize("mode", ["super_admin", "project_admin"])
def test_each_project_row_changes_only_project_yaml(edit, tmp_path, monkeypatch, mode, sections):
    _set_mode(monkeypatch, tmp_path, mode)
    before = _files(edit)
    status, reply = edit("PUT", "/api/routing/project", {"sections": sections})
    assert status == 200, reply
    assert _changed(edit, before) == {edit.project}
    stored = yaml.safe_load(edit.project.read_text(encoding="utf-8"))
    assert {key: stored[key] for key in sections} == sections


def test_project_comments_need_consent_on_both_routes(edit):                              # AC-42
    edit.write_project("project:\n  name: demo\nrouting-overrides:\n  # why\n  format: json\n")
    before, data = _files(edit), {"format": "compact"}
    for path, body in (("/api/routing/project", {"sections": {"routing-overrides": data}}),
                       ("/api/config/project/section", {"section": "routing-overrides", "data": data})):
        status, reply = edit("PUT", path, body)
        assert (status, reply["error"]) == (409, "lossy") and _files(edit) == before, path


def _level(**changes):
    return _extend(complexity={"levels": {"x-C2b": {**OWN, **changes}}})


@pytest.mark.parametrize("sections", [                                                    # AC-75
    _level(takes=["gone"]), _level(takes=["access"]), _level(after="C9"), _level(base="C9"),
    _override(complexity={"default": "C9"}),
    _override(selections={"implement": {"cells": [
        {"size": "S", "level": "C9", "role": "developer", "replaces": "developer"}]}}),
    _extend(complexity={"levels": {"C9": {"criteria": [{"id": "x-a", "ask": "Frage?", "yes": "Ja."}]}}}),
    {"hooks": {}}, {}])
def test_drifted_references_are_400_and_write_nothing(edit, sections):
    before = _files(edit)
    assert edit("PUT", "/api/routing/project", {"sections": sections})[0] == 400
    assert _files(edit) == before


def test_preview_returns_both_diffs_and_writes_nothing(edit):
    before = _files(edit)
    status, body = edit("POST", "/api/routing/preview", {
        "provider": "Claude", "diff": True, "sections": _override(complexity={"default": "C3"})})
    assert status == 200 and "default: C3" in body["yaml_diff"] and body["text_diff"]
    assert _files(edit) == before
```

Weitere Fälle: `null` entfernt einen Abschnitt; Vorschau einer Manifeständerung zeigt beide Vergleiche; `model` nennt Hashes, `can_edit_framework`, `manifest: null` im Projektmodus; `scale_view` liefert je Zelle `framework`, `base`, `project`, `outdated`.

- [ ] Step 2: `scale_view`

```python
def scale_view(model, base_model, cells: Sequence[Mapping]) -> dict | None:
    """Effective scale with the origin of every cell; ``base_model`` has no project cells."""
    scale, matrix = model.complexity, (model.selections.get("implement") or {}).get("matrix")
    if not scale or not matrix:
        return None
    base = base_model.selections["implement"]["matrix"]
    own = {(cell.get("size"), cell.get("level")): cell for cell in cells if isinstance(cell, Mapping)}

    def cell(size: str, level: str) -> dict:
        inherited, stored = (base.get(size) or {}).get(level), own.get((size, level))
        origin = ("outdated" if stored and stored.get("replaces") != inherited else "project" if stored
                  else "base" if level.startswith("x-") else "framework")
        return {"role": matrix[size].get(level), "inherited": inherited, "origin": origin}

    return {**{key: scale[key] for key in ("order", "default", "framework-default", "levels")},
            "cells": {size: {level: cell(size, level) for level in scale["order"]} for size in matrix}}
```

- [ ] Step 3: Der Guard liefert seine Befunde als Liste (`_routing_section_errors(existing, candidate) -> list[str]`); `_guard_routing_overrides_write` bleibt als Hülle und wirft wie heute `ValueError`. Schreiben:

```python
    ROUTING_SECTIONS = ("routing-overrides", "routing-extensions")

    def _save_routing_sections(self, sections: Any, options: Mapping) -> dict:
        """Check and write both routing sections of ``project.yaml`` in one go."""
        if not isinstance(sections, dict) or not sections or set(sections) - set(self.ROUTING_SECTIONS):
            raise ValueError("expected 'sections' with " + " and/or ".join(self.ROUTING_SECTIONS))
        for name, data in sections.items():
            if data is not None and not isinstance(data, dict):
                raise ValueError(f"{name}: expected a mapping")
            self._validate_project_section_schema(name, data)      # skips routing-overrides
        with self._locked_project_config() as manager:
            path = manager.resolve_path("project")
            _assert_fresh(path, options["base_hash"])
            existing = _as_dict(manager.read("project"))
            candidate = {key: value for key, value in {**existing, **sections}.items()
                         if key not in sections or value is not None}
            self._assert_selections_unused(existing, candidate)    # check from stage 6a, task 9
            errors = self._routing_section_errors(existing, candidate)
            before, after, _patched = manager.render("project", candidate, path)
            return _finish_checked_save(
                path, before or "", after, errors, [],
                lambda: manager.write("project", candidate, allow_lossy=True),
                dry_run=options["dry_run"], allow_lossy=options["allow_lossy"], what="routing config")
```

`PUT_ROUTES = {"/api/routing/project": "_route_put_routing_project"}`; der Handler verlangt genau den Schlüssel `sections`. `_write_project_section` ruft für beide Abschnitte `_save_routing_sections({section: data}, options)`, wie heute für `quality-pipelines`. Signatur von `_locked_project_config`: nicht geprüft.

- [ ] Step 4: Vorschau. Mit `diff: true` laufen die Probeläufe von `_save_manifest` und `_save_routing_sections` nacheinander (nie verschachtelt, die Sperren sind nicht wiedereintrittsfähig); ihre `diff`-Texte ergeben `yaml_diff`. `text_diff` ist `difflib.unified_diff` über den erzeugten Text vorher und nachher: Block aus `get_preview`, `render_matrix`, `render_rating`, `render_selections`; der Nachher-Stand entsteht unter `manifest_draft(apply_change(stored, change))`. Bei Verletzungen bleibt `text_diff` leer. `scale` kommt aus dem Entwurf: Modell einmal mit und einmal ohne `routing-overrides.selections.implement.cells` auflösen.
- [ ] Step 5: `get_model` ergänzen; Hashes vor dem Lesen bilden, wie `PipelineService.read_state`. Vorhandene Tests, die über Kommentare hinweg speichern, bekommen `?allow_lossy=1`; jede Stelle steht im PR-Text.
- [ ] Step 6: Tests grün, commit

### Task 5: Szenarien

**Agent:** developer
**Files:**
- Modify: `scripts/lib/routing_edit.py` — `apply_scenario`
- Modify: `scripts/lib/admin_routing.py` — zwei Routen
- Modify: `tests/test_admin_routing_edit.py` — Verträge
**Interfaces:** IC-14 (Zeile „Szenarien“), IC-15 (API), AC-41, OE-35. **Produces:** `GET /api/routing/scenarios`, `PUT /api/routing/scenarios/<id>`. **Consumes:** `_section_store`, `load_scenarios`, `scenario_problems`.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_edit.py -k scenario` → vorher HTTP 404, danach grün

- [ ] Step 1: Tests schreiben (rot)

```python
def _case(case_id, **more):
    return {"id": case_id, "lang": "de", "category": "paraphrase", "task": "Baue den Export ein.",
            "expected": {"target": "developer", "tier_escalation": False}, "reason": "probe", **more}


def _put_case(edit, target, case_id, case):
    return edit("PUT", f"/api/routing/scenarios/{case_id}", {"target": target, "case": case})


@pytest.mark.parametrize("target,case_id", [("framework", "m-x-probe"), ("project", "x-probe")])
def test_scenario_row_changes_only_its_file(edit, target, case_id):                       # AC-41
    path = edit.catalog if target == "framework" else edit.scenarios
    before = _files(edit)
    status, reply = _put_case(edit, target, case_id, _case(case_id))
    assert status == 200 and _changed(edit, before) == {path}, reply
    assert _case(case_id) in edit("GET", "/api/routing/scenarios")[1][target]


def test_rejected_scenarios_write_nothing(edit):
    protected = next(case for case in yaml.safe_load(edit.catalog.read_text(encoding="utf-8"))["cases"]
                     if case.get("heldout"))
    before = _files(edit)
    for target, case_id, case, status in (
            ("project", "m-x", _case("m-x"), 400), ("project", "x-a", _case("x-b"), 400),
            ("project", "x-a", _case("x-a", task="--agent=git push"), 400),
            ("framework", protected["id"], None, 400), ("project", "x-gone", None, 404)):
        assert _put_case(edit, target, case_id, case)[0] == status, case_id
    assert _files(edit) == before
```

Weitere Fälle: im Projektmodus Ziel `framework` → 403 und Liste `null`; die übrigen Zeilen des Katalogs bleiben beim Anlegen und Löschen gleich (AC-42).

- [ ] Step 2: Umsetzen

```python
def apply_scenario(document: Mapping, case_id: str, case: Any, *, project: bool) -> dict:
    """File with one case added, replaced or (``None``) removed.

    Core and heldout cases are the fixed yardstick of the simulation, so the
    editors never touch them.
    """
    cases = list(document.get("cases") or [])
    index = next((i for i, entry in enumerate(cases) if entry.get("id") == case_id), None)
    if case is None and index is None:
        raise FileNotFoundError(f"scenario not found: {case_id}")
    if case is not None and (not isinstance(case, Mapping) or case.get("id") != case_id):
        raise ValueError("'case' must be an object whose id matches the path")
    for entry in (case, None if index is None else cases[index]):
        if entry and (entry.get("heldout") or entry.get("core")):
            raise ValueError(f"{case_id}: core and heldout cases are edited by hand only")
    position = len(cases) if index is None else index
    cases[position:position + 1] = [] if case is None else [copy.deepcopy(dict(case))]
    return {**({"schema": 1} if project else {}), **document, "cases": cases}
```

Die Route prüft `{"target", "case"}`, wählt `catalog.manual.yaml` oder `routing-scenarios.yaml` neben `project.yaml` und ruft `_section_store(path, framework=target == "framework").save_document(...)` mit `scenario_problems(new["cases"], project=...)` als Prüfung auf.

- [ ] Step 3: Tests grün, commit

### Task 6: UI: Ziel, Rollen, Intents, Pipelines

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-routing.js` — Ziel, Felder, drei Ansichten, Kollisionen
- Modify: `docs/ui/admin-ui.html` — `confirmPipelineSave` verallgemeinert, Rollentabelle, Routen
- Modify: `tests/test_admin_routing_edit.py` — Verhalten in Node
**Interfaces:** IC-14, AC-30, AC-32, OE-36. **Produces:** `session`, `targetBar`, `saveProject`, `saveManifest`, `fieldOf`, `rowEditor`; Ansichten `role`, `intents`, `pipelines`. **Consumes:** Endpunkte aus Task 3 und 4.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_edit.py tests/test_admin_routing_insight.py tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py` → vorher fehlen die Ansichten, danach grün

- [ ] Step 1: Tests schreiben (rot). `_views` aus 8a bekommt `clone`, `confirmSave`, `router.setDirty`, `router.resolve` im gestellten Umfeld; `confirmSave` zeichnet `{url, method, base, payload}` auf.

```python
def test_role_entry_writes_the_changed_field_to_the_project():                            # AC-32
    out = _saved("""
    const view = await views.role(); document.root = view;
    const en = byId(view, "role-examples.en"); en.value = "Build it.\\nImplement it."; await fire(en, "change");
    await fire(button(view, "Save"), "click");
    """)
    save = out["saves"][0]
    assert (save["url"], save["base"]) == ("/api/routing/project", "p1")
    assert save["payload"]["sections"]["routing-overrides"] == {"roles": {"developer": {"examples": {
        "de": ["Baue es."], "en": ["Build it.", "Implement it."]}}}}
```

Weitere Fälle: Ziel „framework“ → `PUT /api/routing/manifest/roles/developer` mit Hash des Manifests; Intents im Projekt ohne Knöpfe, im Framework löschbar (`method: "delete"`); „Reset“ entfernt das Feld; Zusatz-Trigger landen in `routing-extensions`; Sprung zur Stage.

- [ ] Step 2: `confirmPipelineSave`: `target.method === "delete"` schickt `api.delete(url)`; `target.extra()` liefert vor dem Dialog weitere Knoten (zweiter Vergleich). Sonst unverändert.
- [ ] Step 3: Kern in `docs/ui/admin-routing.js`

```js
  let target = "project";
  const session = async () => {
    const [model, providers] = await Promise.all([api.get("/api/routing/model"), api.get("/api/providers").catch(() => [])]);
    const first = (Array.isArray(providers) ? providers : [])[0] || "";
    return { model, provider: typeof first === "string" ? first : (first.name || first.id || ""),
      framework: !!model.can_edit_framework && target === "framework",
      overrides: clone(model.overrides || {}), extensions: clone(model.extensions || {}), manifest: clone(model.manifest || {}) };
  };
  /** ``null`` removes a section, so an emptied draft leaves no empty key behind. */
  const draftOf = (state) => ({
    "routing-overrides": Object.keys(state.overrides).length ? state.overrides : null,
    "routing-extensions": Object.keys(state.extensions).some((key) => key !== "schema") ? { schema: 1, ...state.extensions } : null });
  const textDiff = (state, body) => async () => {
    const reply = await api.post("/api/routing/preview", { provider: state.provider, diff: true, sections: {}, ...body });
    return [el("h3", {}, ["Generated routing text"]), el("pre", {}, [reply.text_diff || "(no changes)"])];
  };
  const done = (status) => { const again = () => { router.setDirty(false); router.resolve(); };
    return { reload: again, saved: again, failed: (message) => { status.textContent = `Not saved: ${message}`; } }; };
  const saveProject = (state, status) => confirmSave({ url: "/api/routing/project", file: "project.yaml",
    baseHash: state.model.base_hash.project, extra: textDiff(state, { sections: draftOf(state) }), ...done(status) },
    { sections: draftOf(state) });
  const saveManifest = (state, status, section, name, body, method) => confirmSave({
    url: `/api/routing/manifest/${section}${name ? `/${name}` : ""}`, file: "manifest.yaml", method,
    baseHash: state.model.base_hash.manifest,
    extra: textDiff(state, { manifest: { section, name, body: body || { entry: null } } }), ...done(status) }, body);
```

Nach jedem Speichern zeigt die Ansicht über `renderSyncHint`, ob ein Sync nötig ist.

- [ ] Step 4: Bausteine und Ansichten nach dieser Tabelle. Jedes Feld hat eine verknüpfte Beschriftung (`a11yField`), jede Liste Knöpfe „Move up“, „Move down“, „Remove“, „Add“ mit `aria-label` samt Eintragsname; nach jeder Aktion steht der Fokus auf dem nächsten sinnvollen Knopf. Leere Werte entfernen den Schlüssel.

| Ansicht | Felder | Schreibt Projekt | Schreibt Framework |
|---|---|---|---|
| Role entry | Triggers, Beispiele de/en (eine je Zeile), Priority, Intents (Auswahl), Boundaries (`when`, `delegate_to` als Auswahl aus Rollen und Pipelines) | `routing-overrides.roles.<r>`; der erste geänderte Teil übernimmt den wirksamen Wert, weil ein Override das ganze Feld ersetzt | `roles/<r>` |
| dort zusätzlich | Additional triggers; Knopf „Name only“ | `routing-extensions.roles.<r>.triggers`; `addressability: name_only` | Verweis auf die Rollen-Ansicht (OE-36) |
| Intents | Code, Bedeutung, Rollen; neu, umbenennen, löschen | nur lesen | `intents/<code>` mit `rename_from` |
| Pipelines | Signale, Stages, Auswahl, Grund für ausgefallene | – | –; Knopf je Stage öffnet `/pipelines` an der Stage über `data-routing-stage` |
| Gaps and collisions | Kollisionen zuerst; „Open“ springt in die Rollentabelle, dort bestätigt `askReason` aus Etappe 4 | `routing-overrides.resolved-collisions` | – |

Der Knopf „Save“ der vorhandenen Rollentabelle läuft ebenfalls über `confirmPipelineSave` und `/api/routing/project`. `not_for` ist im Override seit Etappe 2 erlaubt und im Projekt bearbeitbar.

- [ ] Step 5: Routen und Hilfe-Zuordnung registrieren, Hash setzen, Tests grün, commit

### Task 7: UI: Spezialisten, Einstufung, Szenario

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-routing.js` — Ansichten `specialists`, `rating`, Szenario aus „Where to?“
- Modify: `docs/ui/admin-ui.html` — zwei Routen, Hilfe-Zuordnung
- Modify: `tests/test_admin_routing_edit.py` — Verhalten in Node, AC-30
**Interfaces:** IC-14, IC-17, AC-30, AC-32, AC-75. **Produces:** `specialists`, `rating`. **Consumes:** Bausteine aus Task 6, `scale`, Szenario-Endpunkt.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_edit.py tests/test_admin_routing_insight.py tests/test_ui_security_csp_1593_1594.py` → vorher fehlen die Ansichten, danach grün; Browserprüfung nach Step 4

- [ ] Step 1: Tests schreiben (rot). `_RATED` ist das Modell mit zwei Klassen `C1`, `C2`, Größe `S`, einer Projektzelle S/C2.

```python
def test_cell_change_fills_replaces_and_reset_removes_it():                               # AC-75, AC-32
    out = _saved("""
    const view = await views.rating(); document.root = view;
    const cell = byLabel(view, "Role for S and C1"); cell.value = "senior-developer"; await fire(cell, "change");
    await fire(byLabel(view, "Reset S and C2"), "click");
    await fire(button(view, "Save"), "click");
    """, _RATED)
    assert out["saves"][0]["payload"]["sections"]["routing-overrides"] == {"selections": {"implement": {"cells": [
        {"size": "S", "level": "C1", "role": "senior-developer", "replaces": "junior-developer"}]}}}


def test_empty_cell_is_marked_and_locks_saving():                                         # AC-75
    out = _saved("""
    let view = await views.rating(); document.root = view;
    const pick = byId(view, "routing-target"); pick.value = "framework"; await fire(pick, "change");
    view = await views.rating(); document.root = view;
    byId(view, "class-new").value = "C9"; await fire(byId(view, "class-new"), "change");
    await fire(button(view, "Add class"), "click");
    const cell = byLabel(view, "Role for S and C9");
    out.marked = cell.attrs["aria-invalid"]; out.locked = button(view, "Save").disabled;
    cell.value = "developer"; await fire(cell, "change"); out.free = button(view, "Save").disabled;
    """, _RATED)
    assert (out["marked"], out["locked"], out["free"]) == ("true", True, False)
```

Weitere Fälle: neue Projektklasse bekommt `x-`; Löschen einer Klasse entfernt ihre Zellen und den Standard; „Keep“ an einer veralteten Zelle erneuert `replaces`; Framework-Regel ab- und wieder anschaltbar; Szenario aus dem Anfragetext geht an `/api/routing/scenarios/x-…`.

- [ ] Step 2: Kern der Einstufung

```js
    const cells = () => ((((state.overrides.selections || {}).implement || {}).cells) || []);
    const without = (size, level) => cells().filter((cell) => cell.size !== size || cell.level !== level);
    /** The server merges the draft; the browser only shows the result. */
    const refresh = async () => {
      router.setDirty(true);
      if (!state.framework) {
        const reply = await api.post("/api/routing/preview", { provider: state.provider, sections: draftOf(state) });
        status.textContent = reply.violations.join("\n");
        scale = reply.scale || scale;
      }
      paint();
    };
    const setCell = (size, level, role, inherited) => {
      if (state.framework) state.manifest.selections.implement.matrix[size][level] = role;
      else write(state.overrides, "selections.implement.cells", role === inherited ? without(size, level)
        : [...without(size, level), { size, level, role, replaces: inherited }]);
      return refresh();
    };
```

`write(record, path, value)` setzt einen verschachtelten Wert und entfernt leere Schlüssel samt leerer Eltern. Im Framework-Ziel baut die Ansicht die Tabelle direkt aus dem Manifest-Entwurf; fehlt eine Zelle, bekommt das Feld `aria-invalid="true"`, den Text „missing“, und „Save“ ist gesperrt.

- [ ] Step 3: Übrige Funktionen

| Ansicht | Funktion | Schreibt |
|---|---|---|
| Rating | Klasse anlegen (`after`, `base` wird vorbelegt, `takes`, `short`, Kriterien mit Beispiel und Gegenbeispiel), verfeinern, löschen; Standard wählen | Projekt: `routing-extensions.complexity.levels`, `routing-overrides.complexity.default`; Framework: `complexity` mit `matrix` in einem Aufruf |
| Rating | je Zelle Herkunft: Framework, inherited from base, Project, Project outdated | – |
| Specialists | Framework-Regeln je Kontrollkästchen ab- und anschalten | `routing-overrides.selections.<n>.disable-rules` |
| Specialists | eigene Regeln: Name, Pfade, Pfadgruppen, `when`, Rollen; Reihenfolge; neue Auswahl | Projekt: `routing-extensions.selections`; Framework: `selections/<n>` |
| Specialists | Pfadgruppen; Liste der Stages je Auswahl; inaktive Rollen markiert | Projekt hängt nur an (`routing-extensions.path-groups`); Framework: `path-groups/<n>` |
| Where to? | „Save as scenario“ mit Name und erwartetem Ziel (Auswahl) | `/api/routing/scenarios/<id>` |
| Simulation | eigene Szenarien auflisten und löschen | dasselbe |

- [ ] Step 4: AC-30 auf Serverseite: nach dem Speichern von `routing-extensions` in einem synchronisierten Probe-Projekt liefert `/api/sync/state` `in_sync: false`, nach dem Sync `true` (Muster aus Etappe 1b, neue Abschnitte als Parameter). Browserprüfung durch `e2e-tester` mit eigenem Server wie Plan 8a, Task 5, Step 6, einmal Probe-Projekt (`project_admin`), einmal Wegwerfkopie des Repos unter `.tmp/` (`super_admin`), nur Tastatur: je neuem Feld ändern, Vergleich, speichern, „Sync required“, Sync in der Konsole, zurücksetzen; Datei von außen ändern → Entwurf bleibt; Kommentar → eigener Knopf; Framework-Ziel ändert nur `config/routing/manifest.yaml`. Die vier verbotenen Browser-Werkzeuge bleiben ungenutzt.
- [ ] Step 5: Tests grün, commit

### Task 8: Doku

**Agent:** documenter
**Files:**
- Modify: `docs/api/admin-ui-reference.md` — Editoren, Endpunkte, Ablehnungen
- Modify: `docs/guides/framework-reference.md` — „Was wird wohin geschrieben“, Kommentare im Manifest
- Modify: `CHANGELOG.md` — Editoren, Kommentarschutz, zwei behobene Editor-Fehler
- Modify: `docs/plans/2027-01-01-intent-routing-stage-8b-plan.md` — Checkboxen, Messwerte
**Interfaces:** IC-14. **Produces:** Anleitung. **Consumes:** Task 1 bis 7.
**Depends on:** task-7
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `wc -l scripts/admin-server.py` → nicht größer als „vor 8“; `wc -l scripts/lib/admin_routing.py scripts/lib/routing_edit.py scripts/lib/routing_insight.py scripts/lib/yaml_section_edit.py` → jede Datei unter 600; `python3 scripts/consistency-check.py` → 0 ERROR

- [ ] Step 1: Festhalten: Kommentare im Manifest stehen über einem Eintrag, eine ganze Auswahl ist ein Eintrag; Kern- und `heldout`-Fälle nur von Hand.
- [ ] Step 2: Befehle ausführen, Ergebnisse notieren, commit

### Task 9: Push und PR

**Agent:** git
**Files:**
- Modify: — (nur Git)
**Interfaces:** —. **Produces:** PR-S8b. **Consumes:** alle Commits.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P8b
**PR:** PR-S8b
**Review-Findings:** —
**Verification:** `gh pr checks` → alle Pflichtprüfungen grün

- [ ] Step 1: Branch aktualisieren, CSP-Hash neu setzen, pushen, PR mit Zeilenzahlen und Browserbeleg öffnen; kein Merge ohne Freigabe

## Messung

Trägt Task 1 und Task 8 ein. Beim Schreiben des Plans wurde nichts gemessen.

## Review Focus

1. **Datenverlust:** kein Weg der Routing-Ansichten am Kommentarschutz vorbei.
2. **Entwurf:** `manifest_draft` muss jeden Leser erreichen; wer das Manifest an `load_routing_manifest` vorbei liest, prüft die alte Datei.
3. **Umzug:** Tests zu Pipelines und Paaren bleiben inhaltlich unverändert grün.
4. **Sperren:** Probeläufe der Vorschau nacheinander, nie verschachtelt.

## Live-Verifikation

- Task notiert nach dem Lauf `verified: <befehl> → <ergebnis>`; „grün angenommen" ist kein Beleg.
- In der Wegwerfkopie einen Intent umbenennen, `python3 scripts/sync.py --validate` → Exit 0, `git diff --stat` nennt nur das Manifest.

## Self-Review

- Zehn Pflichtfelder je Task. Alle Tasks laufen nacheinander.
- AC-Abdeckung: 30 (Task 7), 32 (Task 6, 7), 41 (Task 3, 4, 5), 42 (Task 2 bis 5), 45 (Task 1, 8), 61 Rest (Task 3), 75 (Task 3, 4, 7), 33 (Task 2, 3, 8), 28 (kein erzeugter Text). „Kollision bestätigen“ deckt Etappe 4, „Pipeline-Felder“ 1c.
- Nicht geprüft: Signatur von `_locked_project_config`; ob `patch_top_level` bei zwei geänderten Abschnitten die Nachbarn byteidentisch lässt; Pfad der Rollen-Ansicht; Pflichtfelder des Szenario-Validators. Die Ansichten in Task 6 und 7 sind nur im Kern als Code ausgeschrieben, der Rest als Tabelle. Der Code ist nicht gelaufen.
