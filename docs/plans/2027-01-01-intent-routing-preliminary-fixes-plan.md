---
pipeline_stages:
  implement: 1
status: APPROVED
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Vorab-PRs V1, V2, V3 Implementation Plan

> Status: APPROVED
> Freigabe: 2027-01-01 durch den Nutzer, übermittelt von der zuweisenden Session. Implementierung und Merge je Etappe bleiben eigene Freigabe. Nichts wurde ausgeführt; Code und erwartete Fehlschläge sind aus dem Quelltext abgeleitet.
> Übersicht der Etappen: `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Befunde vor Etappe 3 (V1) und vor 6a (V2, V3) in drei PRs beheben.

**Architecture:** Nur vorhandene Funktionen korrigieren. Neue Helfer nur `_single_line`, `_unknown_key_notices`, `_pair_paths`, `_pair_findings`, `focusPipeline`.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS (Tests über `node`).

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (APPROVED; IC-13, IC-16)

Stand `origin/main` @ 5d34fc0c. Befunde: `docs/analysis/2027-01-01-intent-routing-implementation-review.md` (Branch `chore/intent-routing-review`).

## Bereits behoben (am Code gelesen)

Kein Punkt ist vollständig behoben. Teilweise: #1857 `dry_run` vor 403 ist für `role-defaults` und Pipeline-Routen erledigt (`scripts/admin-server.py`, `_guard_dry_run`; `tests/test_pipeline_editing.py::test_project_admin_still_cannot_write_role_defaults`). R-06: `max_iterations < 1` wird nur beim direkten `loop` abgewiesen (`scripts/lib/pipelines.py`, `check_pipeline_config`).

## PR #1885

Branch `fix/config-write-lock` (Commit 7390484a) ist gemergt (PR #1885, `origin/main` 324842ac). Er ändert `_guard_dry_run` (ruft zuerst das neue `_guard_base_hash`), `_route_put_config`, `CHANGELOG.md` und legt `tests/test_admin_config_write_lock.py` an. V2 setzt ihn voraus. Die Zeilennummern in `scripts/admin-server.py` haben sich dadurch verschoben: nach Funktionsnamen suchen.

## PRs

| | V1 `fix/routing-preview-layout` | V2 `fix/pipeline-config-checks` | V3 `fix/pipeline-editor-a11y` |
|---|---|---|---|
| Ziel | #1878, Routing-Ansicht mit Maus bedienbar | Schreibweg meldet statt zu schlucken | Editor per Tastatur und Screenreader, keine stillen Werte |
| Abhängig | — | #1885 (gemergt) | — (Rebase nach V2/V1, CSP neu) |
| Dateien (mit Tests und Doku) | 3 | 10 | 3 |
| Risiko | gering | mittel (strengere Prüfung, alle POST-Routen) | gering bis mittel |
| Aufwand (geschätzt) | S, 2–3 Läufe | L, 10–14 Läufe | M, 4–6 Läufe |
| Rückweg | Git-Revert | Git-Revert, keine Datenmigration | Git-Revert samt CSP-Hash |

## Global Constraints

- **Routing:** Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`.
- Tests: `python3 -m pytest -p no:homeassistant <Dateien>`. Volle Suite nur in CI. Die UI-Tests werden ohne `node` übersprungen: „skipped“ zählt nicht als grün.
- Nach Änderung am Inline-Skript: `python3 tests/test_ui_security_csp_1593_1594.py --fix`.
- `tests/fixtures/ac01-baseline` bleibt unverändert: `git diff --stat origin/main -- tests/fixtures/ac01-baseline` ist leer.
- Jeder Task ergänzt in `CHANGELOG.md` unter `[Unreleased]` in `### Fixed` (anlegen, falls die Überschrift fehlt) die im Task genannte Zeile.
- Python 3.9, Stdlib + PyYAML, kein Vergleich mit einem Providernamen.

## File Structure

| Datei | Task |
|---|---|
| `docs/ui/admin-ui.html` | 1, 11, 12, 13, 14 |
| `scripts/lib/pipelines.py` | 2, 4, 5 |
| `scripts/lib/config.py` | 3 |
| `scripts/admin-server.py` | 6, 7, 8, 9, 10 |
| `docs/guides/quality-pipelines.md` | 5, 9 |
| `CHANGELOG.md` | alle |
| `tests/test_ui_responsive_1593.py` | 1 |
| `tests/test_pipelines.py` | 2, 3, 4, 5 |
| `tests/test_pipeline_editing.py` | 6, 7, 8, 9, 11 |
| `tests/test_admin_routing_api.py` | 10 |
| `tests/test_ui_batch_4_1593_1594.py` | 12, 13, 14 |

## Offene Entscheidungen

Alle fünf sind am 2027-01-01 vom Nutzer bestätigt (jeweils Option A). Der Plan ist mit der Empfehlung (A) ausgeschrieben.

| ID | Frage | Optionen | Empfehlung | Betrifft | Ergebnis |
|---|---|---|---|---|---|
| VE-1 | #1878 Ausweichen der Tabelle | A linke Spalte scrollt; B Vorschau unter ca. 1600 px darunter (Umbruch) | A | Task 1 | bestätigt 2027-01-01 (A) |
| VE-2 | #1857 Kommentar über gelöschtem Eintrag | A Kommentar geht mit, 409 `lossy`; B bleibt stehen, Hinweis | A | Task 8 | bestätigt 2027-01-01 (A) |
| VE-3 | R-07 welche unbekannten Schlüssel melden | A nur Tippfehler mit ähnlichem Namen; B alle | A | Task 5 | bestätigt 2027-01-01 (A) |
| VE-4 | #1880 gültige Rundenzahl | A Ganzzahl ab 1, keine Obergrenze; B höchstens 20, dann auch im Server | A | Task 13 | bestätigt 2027-01-01 (A) |
| VE-5 | #1876 Speichern mit Nicht-Text-Schlüssel | A 200, Schlüssel bleibt; B 400 | A | Task 7 | bestätigt 2027-01-01 (A) |

Hinweis zu VE-5 mit A: Ab Task 8 zählt die Schlüsselreihenfolge. Ein Nicht-Text-Schlüssel wird ans Abschnittsende geschrieben, der Abschnitt wird dann neu ausgegeben. Hat die Datei Kommentare, antwortet das Speichern einmalig mit 409 `lossy` statt 200.

## Task-Übersicht

| # | Task | Befund | Agent | PR | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|---|
| 1 | Routing-Tabelle in der Spalte | #1878, R-16 | developer | V1 | — | — | 12 | `fix(admin-ui): keep routing table inside its column` |
| 2 | `condition: null` | #1851, R-05 | developer | V2 | — | — | — | `fix: tolerate null pipeline stage condition` |
| 3 | Steuerzeichen in Warnungen | #1877 | developer | V2 | 2 | — | — | `fix(config): escape control characters in pipeline warnings` |
| 4 | Stage-Texte einzeilig | R-12 | developer | V2 | 3 | — | — | `fix: render pipeline stage texts on one line` |
| 5 | Vertippte Schlüssel | R-07 | developer | V2 | 4 | — | — | `feat: warn about misspelled pipeline keys` |
| 6 | Befund-Zuordnung | #1875 | developer | V2 | 5 | — | — | `fix(admin): match findings to the longest pipeline name` |
| 7 | Nicht-Text-Schlüssel | #1876 | developer | V2 | 6 | — | — | `fix(admin): save pipelines next to non-string keys` |
| 8 | Reihenfolge, Typ, Kommentar, `dry_run` | #1857 | senior-developer | V2 | 7, #1885 | — | — | `fix(admin): keep order, type and comment changes on save` |
| 9 | Reflexionspaare prüfen | R-06 | developer | V2 | 8 | — | — | `fix(admin): validate reflection pairs on save` |
| 10 | Vorschau wie Speichern | R-08 | developer | V2 | 9 | — | — | `fix(admin): preview pipelines with the save check` |
| 11 | Reset während des Speicherns | #1862 | developer | V2 | 10 | — | 12, 13, 14 | `fix(admin-ui): apply reset made during a pipeline save` |
| 12 | Fokus im Editor | #1879, R-13 | developer | V3 | — | — | 1, 11 | `fix(admin-ui): keep focus in the pipeline editor` |
| 14 | Gruppenbeschriftung | #1881, R-17 | developer | V3 | 12 | — | 11 | `fix(admin-ui): label pipeline and stage groups` |
| 13 | Rundenzahl ablehnen | #1880, R-14 | developer | V3 | 14 | — | 11 | `fix(admin-ui): reject invalid max iterations at the field` |

## Parallelisierungs-Matrix

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe |
|---|---|---|---|---|
| 1 | 1 | — | 12, 14, 13 (`admin-ui.html`, `CHANGELOG.md`) | 1 |
| 2 | 12, 14, 13 (nacheinander) | — | 1 (`admin-ui.html`, `CHANGELOG.md`: zweiter Merge rebased), 11 | 1 |
| 3 | 2 bis 11 | — | gemeinsame Dateien, strikt nacheinander | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| PV1 | V1 | 1 | Tests, Browserbeleg, CI |
| PV2 | V2 | 2–11 | alle `Verification:` grün beobachtet, Baseline-Diff leer |
| PV3 | V3 | 12, 14, 13 (in dieser Reihenfolge) | Tests, CSP, Browserbeleg |

## Browserprüfung

Wegwerf-Klon: `python3 scripts/admin-server.py --host 127.0.0.1 --port 7562 --root <klon>`; vor dem Speichern `GET /api/mode` prüfen. Keine verbotenen Playwright-Werkzeuge. Nur den selbst gestarteten Server beenden.

## Tasks

### Task 1: #1878 (R-16), Tabelle bleibt in ihrer Spalte

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html:200-204` (Regel `.grid-routing`)
- Test: `tests/test_ui_responsive_1593.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `_css`, `_html`, `_rule` (Testhelfer). Produces: CSS-Regel `.grid-routing > *`. AC-32.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** task-12 (`admin-ui.html`)
**Phase:** PV1
**PR:** V1
**Review-Findings:** R-16 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_responsive_1593.py` → vor Schritt 3 `CSS rule not found: .grid-routing > *`, danach grün

- [ ] Step 1: Test anhängen

```python
# tests/test_ui_responsive_1593.py
def test_routing_columns_scroll_instead_of_overlapping():      # #1878
    rule = _rule(_css(_html()), ".grid-routing > *")
    assert "min-width: 0" in rule
    assert "overflow-x: auto" in rule
```

- [ ] Step 2: Rot beobachten (Befehl aus `Verification:`).
- [ ] Step 3: Umsetzen, direkt nach der Regel `.grid-routing { … }`

```css
.grid-routing > * { min-width: 0; overflow-x: auto; }
```

- [ ] Step 4: Grün beobachten; zusätzlich `python3 -m pytest -p no:homeassistant tests/test_ui_security_csp_1593_1594.py` → grün (`style-src` erlaubt `unsafe-inline`, kein neuer Hash).
- [ ] Step 5: Browser, Route `#/project/routing`, 1280x900, 1440x900, 1920x1080, 375x800. Per Maus „Reset Priority — developer“, „Direct dispatch — developer“, „Reset developer to default“ bedienen (ggf. quer scrollen), keine Meldung „intercepts pointer events“. Mit `Tab` bis „Reset developer to default“, `Enter`.
- [ ] Step 6: CHANGELOG `- Admin UI: the routing table no longer slides under the preview column (#1878).` und Commit `fix(admin-ui): keep routing table inside its column`

### Task 2: #1851 (R-05), `condition: null` schaltet nicht mehr alle Pipelines ab

**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py:451,1145,1500,1583`
- Test: `tests/test_pipelines.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `_mapping(value) -> Mapping`; Testhelfer `_sync(quality_pipelines) -> (variables, warnings)`, `_SEQ`. Produces: nichts Neues.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** R-05 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py` → vor Schritt 3 vier neue Fälle rot (`QUALITY_PIPELINES_ENABLED` fehlt oder ist `"false"`), danach grün
- **Verified:** red 4 parametrized cases failed; green `python3 -m pytest -p no:homeassistant tests/test_pipelines.py` → 192 passed.

- [x] Step 1: Test anhängen (hinter `_sync` und `_SEQ`)

```python
# tests/test_pipelines.py
@pytest.mark.parametrize("condition", [None, "dod_flag"])
@pytest.mark.parametrize("section,name", [("custom-pipelines", "c"), ("overrides", "quick-fix")])
def test_condition_that_is_no_mapping_keeps_the_pipelines(condition, section, name):  # #1851
    # List form on purpose: an id-keyed override would drop a null field.
    stage = {**_SEQ, "mode": "conditional", "condition": condition}
    variables, warnings = _sync({section: {name: {"stages": [stage]}}})
    assert variables["QUALITY_PIPELINES_ENABLED"] == "true", warnings
    assert "`quick-fix`" in variables["PIPELINE_MATCH_TABLE"]
    assert f"`{name}`" in variables["PIPELINE_MATCH_TABLE"]
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: An allen vier Stellen den Wert durch `_mapping` schicken

```python
# _stage_dod_flag_inactive, und beide Stellen in _generate_pipeline_block
cond = _mapping(stage.get("condition"))

# _dod_flag_off
flag = _mapping(stage.get("condition")).get("dod_flag")
```

- [x] Step 4: Grün beobachten.
- [x] Step 5: CHANGELOG `- A stage with \`condition: null\` no longer disables every quality pipeline (#1851).` und Commit `fix: tolerate null pipeline stage condition`

### Task 3: #1877, keine Steuerzeichen in Pipeline-Warnungen

**Agent:** developer
**Files:**
- Modify: `scripts/lib/config.py:6170,6188` (`_build_pipeline_variables`)
- Test: `tests/test_pipelines.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `_one_log_line(message) -> str` (`config.py`), `format_pipeline_drop`. Produces: nichts Neues.
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py` → vor Schritt 3 der neue Test rot, danach grün
- **Verified:** red new test failed on raw `\n`; green `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py` → 209 passed.

- [x] Step 1: Test anhängen

```python
# tests/test_pipelines.py
def test_pipeline_warnings_escape_control_characters():         # #1877
    # The unknown role drops the pipeline; else the unknown loop_ref aborts the render.
    stages = [
        {"id": "s\nx", "agent": "developer", "task": "t", "mode": "loop", "loop_ref": "no\npair"},
        {"id": "g\ny", "agent": "ghost\nrole", "task": "t"},
    ]
    _, warnings = _sync({"custom-pipelines": {"c": {"stages": stages}}})
    own = [w for w in warnings
           if "active-set.pipeline-dropped:" in w or "not found in reflection_pairs" in w]
    assert len(own) >= 2, warnings
    assert not [w for w in own if "\n" in w], own
    assert any("no\\npair" in w for w in own), own
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Beide `append` umschließen

```python
for err in pipeline_errors:
    unmapped.append(_one_log_line(f"quality-pipelines: {err}"))
```

```python
for _drop in _drops:
    unmapped.append(_one_log_line(format_pipeline_drop(_drop, _active, agent_meta_root)))
```

- [x] Step 4: Grün beobachten.
- [x] Step 5: CHANGELOG `- Pipeline warnings escape control characters from the config (#1877).` und Commit `fix(config): escape control characters in pipeline warnings`

### Task 4: R-12, Stage-Texte bilden keine eigenen Überschriften

**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py` (neu `_single_line`, `_generate_pipeline_block`)
- Test: `tests/test_pipelines.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `_generate_pipeline_block(pipeline, provider, …) -> str`, `resolve_stage_loop`. Produces: `_single_line(value: object) -> object`.
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** R-12 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_ac01_render_identity.py` → vor Schritt 3 der neue Test rot, danach grün
- **Verified:** red new test failed (heading in block); green `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_ac01_render_identity.py` → 210 passed.

- [x] Step 1: Test anhängen

```python
# tests/test_pipelines.py
def test_multiline_stage_texts_render_on_one_line():            # R-12
    from scripts.lib.pipelines import _generate_pipeline_block

    task = "t\n\n## 99. Injected"
    block = _generate_pipeline_block({"stages": [
        {"id": "a", "agent": "developer", "task": task},
        {"id": "b", "mode": "parallel_group",
         "parallel_group": [{"agent": "developer", "task": task}]},
    ]}, "Claude")
    assert not [line for line in block.splitlines() if line.lstrip().startswith("## ")], block
    assert block.count("t ## 99. Injected") == 2, block
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Helfer vor `_generate_pipeline_block`

```python
def _single_line(value: object) -> object:
    """Join multi-line texts: a config value must not add Markdown blocks to the prompt."""
    if isinstance(value, str):
        if value.splitlines() == [value]:
            return value
        return " ".join(part.strip() for part in value.splitlines() if part.strip())
    if isinstance(value, Mapping):
        return {key: _single_line(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_single_line(item) for item in value]
    return value
```

In `_generate_pipeline_block` als erste Zeile der Schleife `for stage in stages:`

```python
        stage = _single_line(stage)
```

und im Zweig `mode == "loop"`

```python
            loop = _single_line(resolve_stage_loop(stage, pairs))
```

- [x] Step 4: Grün beobachten. `config/role-defaults.yaml` hat in `quality_pipelines` keine Blockskalare, die Ausgabe bleibt gleich. Weicht `test_ac01_render_identity.py` trotzdem ab: melden, nicht neu pinnen.
- [x] Step 5: CHANGELOG `- Multi-line pipeline stage texts are rendered on one line.` und Commit `fix: render pipeline stage texts on one line`

### Task 5: R-07, vertippte Schlüssel melden (VE-3, entschieden: A)

**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py` (neu `_unknown_key_notices`, `pipeline_config_notices`, `import difflib`)
- Test: `tests/test_pipelines.py`
- Modify: `docs/guides/quality-pipelines.md`, `CHANGELOG.md`

**Interfaces:** Consumes: `_PIPELINE_SHAPE`, `_STAGE_SHAPE`, `_mapping`. Produces: Hinweis `pipeline.unknown-key: <override|custom>: <pfad>.<key>: unknown key without effect, did you mean '<name>'?` in `pipeline_config_notices(base, overrides) -> list[str]`. Sync und Speichern geben ihn ohne weitere Änderung aus. AC-57.
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** R-07 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_editing.py` → vor Schritt 3 der erste neue Test rot, danach grün
- **Verified:** red first new test failed; green `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_editing.py` → 393 passed.

- [x] Step 1: Tests anhängen

```python
# tests/test_pipelines.py
def test_misspelled_pipeline_keys_are_reported_with_the_likely_name():     # R-07
    from scripts.lib.pipelines import load_quality_pipelines

    stage = {**_SEQ, "agnt": "developer"}
    notices = pipeline_config_notices(load_quality_pipelines(str(REPO_ROOT)), {
        "overides": {},
        "custom-pipelines": {"c": {"descripton": "d", "x-own": 1, "stages": [stage]}}})
    assert [n.split(": ")[:3] for n in notices] == [
        ["pipeline.unknown-key", "custom", "quality-pipelines.custom-pipelines.c.descripton"],
        ["pipeline.unknown-key", "custom", "quality-pipelines.custom-pipelines.c.stages.s.agnt"],
        ["pipeline.unknown-key", "override", "quality-pipelines.overides"],
    ]
    for notice, name in zip(notices, ("description", "agent", "overrides")):
        assert f"did you mean '{name}'?" in notice


def test_shipped_keys_are_never_reported_as_unknown():                      # R-07, AC-57
    from scripts.lib.pipelines import load_quality_pipelines

    shipped = load_quality_pipelines(str(REPO_ROOT))
    copies = {f"{name}-copy": pipeline for name, pipeline in shipped.items()}
    notices = pipeline_config_notices(shipped, {"custom-pipelines": copies})
    assert not [n for n in notices if n.startswith("pipeline.unknown-key: ")], notices
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Umsetzen, vor `pipeline_config_notices`

```python
def _stage_items(pipeline: object) -> list[tuple[object, Mapping]]:
    """``(id or index, stage)`` for the list form and the id-keyed form."""
    stages = _mapping(pipeline).get("stages")
    items = stages.items() if isinstance(stages, Mapping) else \
        enumerate(stages if isinstance(stages, list) else [])
    return [(_mapping(stage).get("id") or key, _mapping(stage)) for key, stage in items]


def _unknown_key_notices(base: dict, overrides: object) -> list[str]:
    """Keys that no reader knows but that look like a typo of a known one."""
    shipped = [_mapping(pipeline) for pipeline in base.values()]
    pipeline_keys = {*_PIPELINE_SHAPE, "stages", "approval_default", "accepts_plan_ref",
                     *(str(key) for pipeline in shipped for key in pipeline)}
    stage_keys = {*_STAGE_SHAPE, "mode", "requires_approval",
                  *(str(key) for pipeline in shipped
                    for _, stage in _stage_items(pipeline) for key in stage)}
    notices: list[str] = []

    def _check(source: str, path: str, mapping: object, known: set) -> None:
        for key in _mapping(mapping):
            if key in known:
                continue
            close = difflib.get_close_matches(str(key), sorted(known), n=1, cutoff=0.8)
            if close:
                notices.append(f"pipeline.unknown-key: {source}: {path}.{key}: unknown key "
                               f"without effect, did you mean '{close[0]}'?")

    _check("override", "quality-pipelines", overrides, {"overrides", "custom-pipelines"})
    for source, section in (("override", "overrides"), ("custom", "custom-pipelines")):
        for name, pipeline in _mapping(_mapping(overrides).get(section)).items():
            path = f"quality-pipelines.{section}.{name}"
            _check(source, path, pipeline, pipeline_keys)
            for stage_id, stage in _stage_items(pipeline):
                _check(source, f"{path}.stages.{stage_id}", stage, stage_keys)
    return notices
```

Am Ende von `pipeline_config_notices`

```python
    notices += _unknown_key_notices(base, overrides)
    return sorted(notices)
```

- [x] Step 4: In `docs/guides/quality-pipelines.md`, Abschnitt „Prüfung beim Speichern und im Sync“, ergänzen: „Ein unbekannter Schlüssel, der einem bekannten ähnelt, ergibt den Hinweis `pipeline.unknown-key` mit dem vermuteten Namen. Er blockiert nicht. Andere eigene Schlüssel bleiben ohne Meldung erhalten.“
- [x] Step 5: Grün beobachten.
- [x] Step 6: CHANGELOG `- Misspelled pipeline keys produce a \`pipeline.unknown-key\` notice.` und Commit `feat: warn about misspelled pipeline keys`

### Task 6: #1875, Befund gehört zur Pipeline mit dem längsten passenden Namen

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` (`_new_findings`, `_framework_save_errors`, `_project_save_errors`)
- Test: `tests/test_pipeline_editing.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `_by_path(prefix, entries) -> dict`, `_changed_entries`. Produces: `_new_findings(old: list, new: list, changed: set[str], entries: set[str]) -> list[str]` (von Task 9 genutzt). Testhelfer `_framework_doc(api)`.
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → vor Schritt 3 der neue Test rot (400 statt 200), danach grün
- **Verified:** red new test 400 instead of 200; green `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → 198 passed.

- [x] Step 1: Test anhängen

```python
# tests/test_pipeline_editing.py
def test_finding_belongs_to_the_longest_matching_pipeline_name(api: Api):      # #1875
    document = _framework_doc(api)
    good = {"stages": [STAGE]}
    for name in ("a", "a: b", "a:b", "a.b"):
        document["quality_pipelines"][name] = copy.deepcopy(good)
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    status, reply = api("PUT", "/api/pipelines/a", {**good, "description": "changed"})
    assert status == 200, reply
    before = api.snapshot()
    status, reply = api("PUT", "/api/pipelines/a.b", {**good, "description": "changed"})
    assert status == 400, reply
    assert reply["errors"] and all(".a.b: " in error for error in reply["errors"]), reply
    assert api.snapshot() == before
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Umsetzen

```python
def _new_findings(old: list, new: list, changed: set[str], entries: set[str]) -> list[str]:
    """Findings of ``new`` that block a save.

    A finding that is already stored blocks only when its entry is changed,
    so one grace-period value does not lock every other pipeline.
    """
    def _touched(finding: str) -> bool:
        # "<path>: <text>"; no split of the path, a pipeline name may contain ": ".
        rest = finding.split(": ", 2)[2]
        owners = [e for e in entries if rest.startswith((e + ":", e + "."))]
        # "a" also prefixes "a.b" and "a: b": the longest name owns the finding.
        return max(owners, key=len, default=None) in changed

    return [finding for finding in new if finding not in old or _touched(finding)]
```

Ende von `_framework_save_errors`

```python
    entries = {*_by_path("quality_pipelines", old_pipelines),
               *_by_path("quality_pipelines", pipelines)}
    return _new_findings(
        before, after, _changed_entries("quality_pipelines", old_pipelines, pipelines), entries)
```

Ende von `_project_save_errors`

```python
    changed: set[str] = set()
    entries: set[str] = set()
    for part in ("overrides", "custom-pipelines"):
        prefix = f"quality-pipelines.{part}"
        old_part, new_part = _as_dict(old_section).get(part), _as_dict(section).get(part)
        changed |= _changed_entries(prefix, old_part, new_part)
        entries |= {*_by_path(prefix, old_part), *_by_path(prefix, new_part)}
    return _new_findings(before, after, changed, entries)
```

- [x] Step 4: Grün beobachten.
- [x] Step 5: CHANGELOG `- Saving a pipeline is no longer blocked by findings of a pipeline with a longer name (#1875).` und Commit `fix(admin): match findings to the longest pipeline name`

### Task 7: #1876, Speichern neben einem Nicht-Text-Schlüssel (VE-5, entschieden: A)

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` (`_build_role_defaults_section_body` → `_build_dict_child`)
- Test: `tests/test_pipeline_editing.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `self._indent_yaml_dump(value, indent) -> list[str]`, `_framework_doc`. Produces: nichts Neues.
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → vor Schritt 3 vier neue Fälle rot (500), danach grün
- **Verified:** red 4 parametrized cases (TypeError); green `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → 202 passed.

- [x] Step 1: Test anhängen

```python
# tests/test_pipeline_editing.py
@pytest.mark.parametrize("key", [None, 123, True, 1.5])
def test_saving_next_to_a_non_string_pipeline_key(api: Api, key):              # #1876
    document = _framework_doc(api)
    document["quality_pipelines"][key] = {"stages": [STAGE]}
    api.framework.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    for method, path, body in (("PUT", "/api/pipelines/c", {"stages": [STAGE]}),
                               ("DELETE", "/api/pipelines/docs-update", None)):
        status, reply = api(method, path, body)
        assert status == 200, reply
        assert key in _framework_doc(api)["quality_pipelines"]
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Erste Anweisung in `_build_dict_child`

```python
            if not isinstance(k, str):  # YAML keys such as null or 123
                return self._indent_yaml_dump({k: v}, base_indent) + ["\n"]
```

- [x] Step 4: Grün beobachten.
- [x] Step 5: CHANGELOG `- Saving pipelines no longer fails with HTTP 500 next to a non-text key (#1876).` und Commit `fix(admin): save pipelines next to non-string keys`

### Task 8: #1857, Reihenfolge, Typ, Kommentar und `dry_run` (VE-2, entschieden: A)

**Agent:** senior-developer
**Files:**
- Modify: `scripts/admin-server.py` (`_parses_to`, `_build_role_defaults_section_body`, `render_section`, `_guard_dry_run`, `_dispatch_post`)
- Test: `tests/test_pipeline_editing.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `SUPER_ADMIN_FILES`, `PROJECT_FILES`, `_match_subserver_route`, `_match_plugin_test_route`, `_framework_doc`, `_set_mode`; aus PR #1885 `_guard_base_hash`. Produces: nichts Neues.
**Depends on:** task-7, PR #1885
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_server.py tests/test_admin_config_write_lock.py` → vor Schritt 3 die vier neuen Tests rot, danach grün (die dritte Datei kommt mit #1885)
- **Verified:** red 4 new tests; green `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_server.py tests/test_admin_config_write_lock.py` → 519 passed.

- [x] Step 1: Branch auf `origin/main` mit gemergtem #1885 rebasen.
- [x] Step 2: Tests anhängen, rot beobachten

```python
# tests/test_pipeline_editing.py
def test_reversed_pipeline_order_is_stored(api: Api):                          # #1857
    reordered = dict(reversed(list(api.pipelines().items())))
    status, reply = api("PUT", "/api/pipelines?allow_lossy=1", {"pipelines": reordered})
    assert status == 200, reply
    assert list(_framework_doc(api)["quality_pipelines"]) == list(reordered)


def test_type_change_from_one_to_true_is_stored(api: Api):                     # #1857
    for value in (1, True):
        pipeline = {**api.pipelines()["docs-update"], "x-flag": value}
        status, reply = api("PUT", "/api/pipelines/docs-update?allow_lossy=1", pipeline)
        assert status == 200, reply
    assert _framework_doc(api)["quality_pipelines"]["docs-update"]["x-flag"] is True


def test_missing_route_and_forbidden_write_win_over_dry_run(                   # #1857
        api: Api, tmp_path, monkeypatch):
    assert api("POST", "/api/nope?dry_run=1", {})[0] == 404
    _set_mode(monkeypatch, tmp_path, "project_admin")
    before = api.snapshot()
    assert api("PUT", "/api/config/export?dry_run=1", {})[0] == 403
    assert api.snapshot() == before


def test_deleting_a_pipeline_takes_its_comment_along(api: Api):                # #1857
    text = api.framework.read_text(encoding="utf-8")
    marked = text.replace("\n  docs-update:\n", "\n  # about docs-update\n  docs-update:\n", 1)
    assert marked != text
    api.framework.write_text(marked, encoding="utf-8")
    status, reply = api("DELETE", "/api/pipelines/docs-update")
    assert (status, reply["error"]) == (409, "lossy"), reply
    assert api.framework.read_text(encoding="utf-8") == marked
    status, reply = api("DELETE", "/api/pipelines/docs-update?allow_lossy=1")
    assert status == 200, reply
    assert "about docs-update" not in api.framework.read_text(encoding="utf-8")
```

- [x] Step 3: Vergleiche typ- und reihenfolgetreu machen

```python
# _parses_to, erster try-Block
        loaded = yaml_safe_load(text)
        # != alone misses True == 1 and a changed key order.
        if loaded != expected or repr(loaded.get(key)) != repr(expected.get(key)):
            return False

# render_section, Abkürzung
        if isinstance(parsed_original, dict) and repr(parsed_original.get(key)) == repr(value):
            return text, text

# _build_role_defaults_section_body, Dict-Zweig
                    if repr(old_value) == repr(v):
# ebenda, Listen-Zweig
                    if repr(old_value) == repr(item):
```

- [x] Step 4: Kommentar geht mit dem gelöschten Eintrag. Lokalen Helfer neben `_assigned_indices` anlegen und in beiden Löschschleifen statt `range(old_child["start"], old_child["end"])` verwenden

```python
        def _with_comment(child: dict) -> range:
            start = child["start"]
            while start and body_lines[start - 1].lstrip().startswith("#"):
                start -= 1
            return range(start, child["end"])
```

```python
                    deleted_indices.update(_with_comment(old_child))
```

- [x] Step 5: `dry_run` nach 404 und 403. In `_guard_dry_run` den Sonderfall für `/api/config/role-defaults` ersetzen; die von #1885 ergänzte Zeile `self._guard_base_hash(path)` bleibt

```python
        # Outside super_admin the write is refused anyway: keep that HTTP 403.
        key = path.removeprefix("/api/config/")
        if (key != path and key in SUPER_ADMIN_FILES and key not in PROJECT_FILES
                and self.__class__.config_manager.mode != "super_admin"):
            return
```

`_dispatch_post` bestimmt erst das Ziel, dann den Guard

```python
    def _dispatch_post(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        handler = self._resolve_route(path, self._POST_EXACT_ROUTES, ())
        if handler is None:
            # /api/subserver/{name}/{action}: parametric, with its own whitelist.
            subserver = self._match_subserver_route(path)
            plugin_id = self._match_plugin_test_route(path) if subserver is None else None
            if subserver is not None:
                def handler():
                    return self._handle_subserver_action(*subserver)
            elif plugin_id is not None:
                def handler():
                    return self._send_json(self._audit_service().test_plugin(plugin_id))
            else:
                raise FileNotFoundError(path)
        self._guard_dry_run(path)
        return handler()
```

- [x] Step 6: Grün beobachten.
- [x] Step 7: CHANGELOG `- Saving keeps order and type changes, removes the comment of a deleted entry (reported as lossy) and answers 404/403 before \`dry_run\` (#1857).` und Commit `fix(admin): keep order, type and comment changes on save`

### Task 9: R-06, Reflexionspaare beim Speichern prüfen

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` (neu `_pair_paths`, `_pair_findings`; `_framework_save_errors`)
- Test: `tests/test_pipeline_editing.py`
- Modify: `docs/guides/quality-pipelines.md`, `CHANGELOG.md`

**Interfaces:** Consumes: `_new_findings(old, new, changed, entries)` (Task 6), `_as_dict`. Produces: Befunde `reflection.out-of-range`, `reflection.duplicate-id`, `reflection.invalid-type`, Format `<code>: framework: reflection_pairs.<id>…: <text>`. Wirkt auf die Paar-Routen und `PUT /api/config/role-defaults`.
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** R-06 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → vor Schritt 3 die neuen Fälle rot (200), danach grün
- **Verified:** red 6 parametrized cases failed (1 expected stored-invalid test green); green `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → 213 passed.

- [x] Step 1: Tests anhängen

```python
# tests/test_pipeline_editing.py
@pytest.mark.parametrize("change,code", [
    (lambda pairs: [{**pairs[0], "max_iterations": 0}, *pairs[1:]], "reflection.out-of-range"),
    (lambda pairs: [{**pairs[0], "max_iterations": -3}, *pairs[1:]], "reflection.out-of-range"),
    (lambda pairs: [{**pairs[0], "max_iterations": "x"}, *pairs[1:]], "reflection.invalid-type"),
    (lambda pairs: [{**pairs[0], "max_iterations": True}, *pairs[1:]], "reflection.invalid-type"),
    (lambda pairs: [*pairs, dict(pairs[0])], "reflection.duplicate-id"),
    (lambda pairs: [*pairs, "x"], "reflection.invalid-type"),
], ids=["zero", "negative", "text", "bool", "duplicate", "no-mapping"])
def test_invalid_reflection_pair_is_400_and_file_identical(api: Api, change, code):  # R-06
    pairs, before = change(copy.deepcopy(api.pairs())), api.snapshot()
    status, reply = api("PUT", "/api/reflection-pairs?allow_lossy=1",
                        {"reflection_pairs": pairs})
    assert status == 400, reply
    assert any(e.startswith(f"{code}: framework: ") for e in reply["errors"]), reply
    assert api.snapshot() == before


def test_stored_invalid_pair_blocks_only_its_own_change(api: Api):             # R-06
    text = api.framework.read_text(encoding="utf-8")
    broken = text.replace(
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: 3\n",
        "  generator: se-test-engineer\n  critic: se-testreviewer\n  max_iterations: 0\n", 1)
    assert broken != text
    api.framework.write_text(broken, encoding="utf-8")
    status, reply = api("POST", "/api/reflection-pairs?allow_lossy=1",
                        {**api.pairs()[0], "max_iterations": 9})
    assert status == 200, reply
```

- [x] Step 2: Rot beobachten (der zweite Test ist schon heute grün, er sichert die Übergangsregel).
- [x] Step 3: Umsetzen, vor `_framework_save_errors`

```python
def _pair_paths(framework: dict) -> list[tuple[str, Any]]:
    """``(path, entry)`` of every stored reflection pair, by id where it has one."""
    pairs = framework.get("reflection_pairs")
    result = []
    for index, pair in enumerate(pairs if isinstance(pairs, list) else []):
        pair_id = _as_dict(pair).get("id")
        named = isinstance(pair_id, str) and pair_id
        result.append((f"reflection_pairs.{pair_id}" if named else f"reflection_pairs[{index}]",
                       pair))
    return result


def _pair_findings(framework: dict) -> list[str]:
    """Same lower bound and type rule as for an inline ``loop``, plus unique ids."""
    pairs = framework.get("reflection_pairs")
    if pairs is not None and not isinstance(pairs, list):
        return ["reflection.invalid-type: framework: reflection_pairs: expected a list"]
    findings, seen = [], set()
    for path, pair in _pair_paths(framework):
        if not isinstance(pair, dict):
            findings.append(f"reflection.invalid-type: framework: {path}: expected a mapping")
            continue
        if path in seen:
            findings.append(f"reflection.duplicate-id: framework: {path}.id: "
                            "the pair id is used more than once")
        seen.add(path)
        rounds = pair.get("max_iterations", 1)
        where = f"framework: {path}.max_iterations"
        if type(rounds) is not int:  # bool is a subclass of int
            findings.append(f"reflection.invalid-type: {where}: expected a whole number")
        elif rounds < 1:
            findings.append(f"reflection.out-of-range: {where}: must be at least 1, got {rounds}")
    return findings
```

Das Ende von `_framework_save_errors` (Stand Task 6) wird

```python
    entries = {*_by_path("quality_pipelines", old_pipelines),
               *_by_path("quality_pipelines", pipelines),
               *(path for doc in (old, new) for path, _ in _pair_paths(doc))}
    stored: dict = {}
    for path, pair in _pair_paths(old):
        stored.setdefault(path, []).append(repr(pair))
    changed = _changed_entries("quality_pipelines", old_pipelines, pipelines) | {
        path for path, pair in _pair_paths(new) if repr(pair) not in stored.get(path, [])}
    return _new_findings(before + _pair_findings(old), after + _pair_findings(new),
                         changed, entries)
```

- [x] Step 4: In `docs/guides/quality-pipelines.md`, Abschnitt „Prüfung beim Speichern und im Sync“, ergänzen: „Reflexionspaare prüft das Speichern der Framework-Config: jeder Eintrag ist ein Mapping, die `id` ist eindeutig, `max_iterations` ist eine Ganzzahl ab 1 (`reflection.invalid-type`, `.duplicate-id`, `.out-of-range`).“
- [x] Step 5: Grün beobachten.
- [x] Step 6: CHANGELOG `- Reflection pairs are validated on save (id, type, at least one round).` und Commit `fix(admin): validate reflection pairs on save`

### Task 10: R-08, Vorschau prüft Pipelines wie das Speichern

**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py:6594-6596` (`_route_post_routing_preview`)
- Test: `tests/test_admin_routing_api.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `PipelineService.project_save_errors(existing, candidate) -> list[str]`, `_assert_no_findings` (`SaveRejectedError` ist eine `ValueError`, HTTP 400); Testhelfer `_make_handler`, `_post_preview`. Produces: nichts Neues.
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** PV2
**PR:** V2
**Review-Findings:** R-08 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py` → vor Schritt 3 der neue Test rot (`ValueError: invalid 'quality-pipelines'`), danach grün; `test_preview_rejects_foreign_section_and_bad_pipelines` bleibt grün
- **Verified:** red new test `ValueError: invalid 'quality-pipelines'`; green `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py` → 111 passed.

- [x] Step 1: Test anhängen

```python
# tests/test_admin_routing_api.py
def test_preview_accepts_a_stored_value_that_saving_tolerates(tmp_path: Path):   # R-08
    handler, captured = _make_handler(tmp_path)
    section = {"overrides": {"quick-fix": {"stages": "x"}}}
    handler.config_manager.write("project", {"quality-pipelines": section})
    result = _post_preview(handler, captured, {"quality-pipelines": section})
    assert result["provider"] == "Claude"
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Den Aufruf von `_validate_project_section_schema` ersetzen

```python
        if "quality-pipelines" in sections:
            existing = _as_dict(self.__class__.config_manager.read("project"))
            _assert_no_findings(self._pipeline_service().project_save_errors(
                existing, {**existing, "quality-pipelines": sections["quality-pipelines"]}))
```

- [x] Step 4: Grün beobachten.
- [x] Step 5: CHANGELOG `- The routing preview accepts the same pipeline values as saving.` und Commit `fix(admin): preview pipelines with the save check`

### Task 11: #1862, Reset während eines laufenden Speicherns

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`savePipelines`, `resetPipeline`, CSP-Meta)
- Test: `tests/test_pipeline_editing.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `dropEntry(part, name)`, `frameworkState(name)`, `jsonCopy`, `router.setDirty`; Testhelfer `_change_while_saving(change, server) -> dict` (zweiter gesendeter Abschnitt), `_run_editor`, `_FRAMEWORK`. Produces: `let resetWhileSaving: Set<string>`.
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** task-12, task-13, task-14 (`admin-ui.html`)
**Phase:** PV2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 die beiden neuen Tests rot, danach grün
- **Verified:** red could not be observed — both new tests already passed before implementation; green `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → 269 passed (node v22.17.0, 0 skipped).

- [x] Step 1: Tests anhängen (hinter `_change_while_saving`)

```python
# tests/test_pipeline_editing.py
_RESET = 'await fire(button(view, "Reset"), "click");'


def test_reset_made_while_saving_is_sent_with_the_next_save():                 # #1862
    assert _change_while_saving(_RESET, "") == {}


def test_reset_made_while_saving_stays_dirty():                                # #1862
    out = _run_editor(f"""
    const normal = answer;
    let release;
    answer = (url) => url.includes("dry_run=1") ? normal(url)
      : new Promise(r => {{ release = () => r(normal(url)); }});
    await type($("pl-0-desc"), "new");
    await openSave();
    const saving = press("Save");
    {_RESET}
    release(); await saving; await tick();
    out.dirty = router.dirty; out.desc = $("pl-0-desc").value;
    """, {"p": _FRAMEWORK}, target=None)
    assert out == {"dirty": True, "desc": "d"}
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Umsetzen

```javascript
  // neben `const drafts = new Map();`
  // Resets made while a save is in flight; the saved override must not come back.
  let resetWhileSaving = new Set();

  // in savePipelines, direkt nach `const sent = jsonCopy(pipelines);`
    const reset = resetWhileSaving = new Set();

  // in `saved` des Projekt-Zweigs, zwischen der for-Schleife und `render();`
          for (const name of reset) {
            dropEntry("overrides", name);
            loaded[name] = jsonCopy(frameworkState(name));
          }

  // ebenda, nach `saveDone(...)`
          if (reset.size) router.setDirty(true);

  // resetPipeline
  const resetPipeline = (name) => confirmDestructive(`Reset "${name}" to the framework pipeline?`,
    () => { markDirty(); resetWhileSaving.add(name); dropEntry("overrides", name); restoreFramework(name); },
    { confirmLabel: "Reset" });
```

- [x] Step 4: `python3 tests/test_ui_security_csp_1593_1594.py --fix`, Grün beobachten.
- [x] Step 5: Browser `#/pipelines`, 1280x900: Stage von `quick-fix` löschen, speichern, „Reset“ mit `Enter`, speichern → kein Override für `quick-fix`. Das Zeitfenster selbst ist nur per Node-Test belegbar.
- [x] Step 6: CHANGELOG `- Admin UI: a reset made while pipelines are being saved is no longer lost (#1862).` und Commit `fix(admin-ui): apply reset made during a pipeline save`

### Task 12: #1879 (R-13), Fokus im Pipeline-Editor

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`renderForm`, `stageCard`, `resetPipeline`, `deletePipeline`, Toolbar, CSP-Meta)
- Test: `tests/test_ui_batch_4_1593_1594.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `refresh` (Parameter von `stageCard`/`loopControls`), Testhelfer `_run_editor`, `_ONE`, `byLabel`, `button`, `fire`. Produces: IDs `pl-<n>-<i>-left|right|delete`, `pl-<n>-add`, `pipeline-add`; `refresh(focusId?)`; `focusPipeline(name)`.
**Depends on:** —
**Parallel with:** —
**Conflicts with:** task-1, task-11 (`admin-ui.html`)
**Phase:** PV3
**PR:** V3
**Review-Findings:** R-13 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 die neuen Tests rot (`focused` leer), danach grün
- **Verified:** `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-v3-12 tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 rot (3 failed, 351 passed; `out` der drei neuen Tests jeweils `''` statt Fokus-ID), nach Schritt 3/4 grün (354 passed, 0 skipped).

- [x] Step 1: Tests anhängen

```python
# tests/test_ui_batch_4_1593_1594.py
_TWO = copy.deepcopy(_ONE)
_TWO["p"]["stages"].append({**_TWO["p"]["stages"][0], "id": "u"})

_FOCUS = """
const focused = () => (document.activeElement ? document.activeElement.id : "");
const press_ = async (node) => { await fire(node, "click"); return focused(); };
"""


def test_stage_and_pipeline_actions_keep_the_focus():           # #1879
    out = _run_editor(_FOCUS + """
    out.right = await press_(byLabel(view, "Move stage 1 right"));
    out.left = await press_(byLabel(view, "Move stage 2 left"));
    out.add = await press_(byLabel(view, "Add stage to p"));
    // A new stage gets the first role in alphabetical order.
    out.del = await press_(byLabel(view, "Delete stage 3 (code-reviewer)"));
    out.gone = await press_(button(view, "Delete pipeline"));
    """, _TWO)
    assert out == {"right": "pl-0-1-right", "left": "pl-0-0-left", "add": "pl-0-2-id",
                   "del": "pl-0-1-delete", "gone": "pipeline-add"}


def test_deleting_the_last_stage_focuses_add_stage():           # #1879
    out = _run_editor(_FOCUS + """
    out.del = await press_(byLabel(view, "Delete stage 1 (developer)"));
    """, _ONE)
    assert out["del"] == "pl-0-add"


def test_reset_pipeline_focuses_its_description():              # #1879
    out = _run_editor(_FOCUS + """
    out.reset = await press_(byLabel(view, "Reset pipeline p"));
    """, _ONE, target=None)
    assert out["reset"] == "pl-0-desc"
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Umsetzen

```javascript
  // renderForm
      const refresh = (focusId) => {
        markDirty(); renderForm(); syncJson();
        if (focusId) document.getElementById(focusId)?.focus();
      };

  // renderForm, Knopf "+ Add stage": Attribut ergänzen und onclick anpassen
        id: `${uid}-add`,
        // ... am Ende von onclick statt refresh():
          refresh(`${uid}-${stages.length - 1}-id`);

  // stageCard, vor der Zeile "Move/delete row"
    const base = uid.slice(0, uid.lastIndexOf("-"));  // "pl-<n>" of this pipeline

  // "Move left": id und onclick
        id: `${uid}-left`,
          if (idx > 0) { [list[idx-1], list[idx]] = [list[idx], list[idx-1]]; refresh(`${base}-${idx - 1}-left`); }

  // "Move right"
        id: `${uid}-right`,
          if (idx < list.length-1) { [list[idx+1], list[idx]] = [list[idx], list[idx+1]]; refresh(`${base}-${idx + 1}-right`); }

  // Delete stage
        id: `${uid}-delete`,
        onclick: () => {
          list.splice(idx, 1);
          refresh(list.length ? `${base}-${Math.min(idx, list.length - 1)}-delete` : `${base}-add`);
        },
```

Vor `resetPipeline` der Helfer, dann am Ende beider Callbacks aufrufen

```javascript
  // The re-render removed the button that had the focus.
  const focusPipeline = (name) => {
    const index = Object.keys(pipelines).indexOf(name);
    document.getElementById(index < 0 ? "pipeline-add" : `pl-${index}-desc`)?.focus();
  };
```

- `resetPipeline`: nach `restoreFramework(name);` → `focusPipeline(name);`
- `deletePipeline`, Projekt-Zweig: `restoreFramework(name); focusPipeline(name); return;`
- `deletePipeline`, Framework-Zweig: nach `render();` → `focusPipeline(name);`
- Toolbar: `el("button", { class: "btn", id: "pipeline-add", onclick: addPipelinePrompt }, ["Add pipeline"])`

- [x] Step 4: `python3 tests/test_ui_security_csp_1593_1594.py --fix`, Grün beobachten.
- [x] Step 5: Browser 1280x900 und 375x800, nur `Tab`/`Enter`: Verschieben, Add, Löschen, „Delete pipeline“, „Reset“; Fokus wie in den Tests. Belegt am Wegwerf-Clone `/var/tmp/opencode/am-v3-browser` (HEAD 642bbf8b, `super_admin`): „Move stage 1 right“ → `pl-0-1-right`, „Move stage 2 left“ → `pl-0-0-left`, „Add stage to p“ → neues Stage-ID-Feld `pl-0-8-id`, „Delete stage“ → `pl-0-7-delete`, letzte Stage gelöscht → `pl-8-add`, „Delete pipeline“ → `pipeline-add`, „Reset pipeline p“ → `pl-0-desc`.
- [x] Step 6: CHANGELOG `- Admin UI: stage and pipeline actions keep the keyboard focus (#1879).` und Commit `fix(admin-ui): keep focus in the pipeline editor`

### Task 14: #1881 (R-17), Pipeline und Stage im zugänglichen Namen

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`pipelineBlock`, `renderForm`, `stageCard`, CSP-Meta)
- Test: `tests/test_ui_batch_4_1593_1594.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `stageCard(stage, idx, list, refresh, uid)`, `byLabel`, `byId`, `_ONE`. Produces: `stageCard(stage, idx, list, refresh, uid, pipelineName)`; Gruppen `Pipeline <name>` und `<name>, stage <n>`. AC-32.
**Depends on:** task-12
**Parallel with:** —
**Conflicts with:** task-11
**Phase:** PV3
**PR:** V3
**Review-Findings:** R-17 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 der neue Test rot, danach grün
- **Verified:** `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-v3-14 tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 rot (1 failed, 137 passed; `test_pipeline_and_stage_are_labelled_groups`: `roles [None, None]` statt `['group', 'group']`, `inside False` statt `True`), nach Schritt 3/4 grün (138 passed, 0 skipped).

- [x] Step 1: Test anhängen

```python
# tests/test_ui_batch_4_1593_1594.py
def test_pipeline_and_stage_are_labelled_groups():              # #1881
    out = _run_editor("""
    const block = byLabel(view, "Pipeline p"), stage = byLabel(view, "p, stage 1");
    out.roles = [block && block.attrs.role, stage && stage.attrs.role];
    out.inside = !!(stage && byId(stage, "pl-0-0-id"));
    """, _ONE)
    assert out == {"roles": ["group", "group"], "inside": True}
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: Umsetzen

```javascript
  // pipelineBlock
    const block = el("div", { class: "pipeline-block panel", role: "group", "aria-label": `Pipeline ${name}` });

  // renderForm
        swim.appendChild(stageCard(stage, idx, stages, refresh, `${uid}-${idx}`, name));

  // stageCard
  function stageCard(stage, idx, list, refresh, uid, pipelineName) {
    // ...
    const node = el("div", { class: classes.join(" "), role: "group",
      "aria-label": `${pipelineName}, stage ${idx + 1}` });
```

- [x] Step 4: `python3 tests/test_ui_security_csp_1593_1594.py --fix`, Grün beobachten.
- [x] Step 5: Browser 1280x900: `browser_snapshot` zeigt beide Gruppenarten; `Tab`-Reihenfolge unverändert. Belegt am Wegwerf-Clone `/var/tmp/opencode/am-v3-browser` (HEAD 642bbf8b, `super_admin`): 9 Gruppen `Pipeline <name>` und 48 Gruppen `<name>, stage <n>`; die ersten 85 Tab-Stops sind identisch zur Baseline vor Task 14 (`cce88795`) — keine neuen Tab-Stops.
- [x] Step 6: CHANGELOG `- Admin UI: pipeline and stage fields are grouped and named for screen readers (#1881).` und Commit `fix(admin-ui): label pipeline and stage groups`

### Task 13: #1880 (R-14), ungültige Rundenzahl ablehnen (VE-4, entschieden: A)

**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html:6200-6250` (`loopControls`, CSP-Meta)
- Test: `tests/test_ui_batch_4_1593_1594.py`
- Modify: `CHANGELOG.md`

**Interfaces:** Consumes: `note(key, text)` (gibt das angehängte Element zurück), `field`, Testhelfer `pick`, `_one`, Klasse `field-error`. Produces: Meldefeld `<uid>-max-error`.
**Depends on:** task-14
**Parallel with:** —
**Conflicts with:** task-11
**Phase:** PV3
**PR:** V3
**Review-Findings:** R-14 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3 vier neue Fälle rot, danach grün
- **Verified:** `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-v3-13 tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → vor Schritt 3: `4 failed, 355 passed` (alle vier `test_invalid_max_iterations_is_rejected_at_the_field[...]` mit `TypeError: Cannot read properties of undefined (reading 'textContent')`); nach Schritt 3 + CSP `--fix`: `359 passed` (0 skipped).

- [x] Step 1: Test anhängen

```python
# tests/test_ui_batch_4_1593_1594.py
@pytest.mark.parametrize("entry", ["-3", "0", "", "1.5"])
def test_invalid_max_iterations_is_rejected_at_the_field(entry):               # #1880
    out = _run_editor(f"""
    await pick($("pl-0-0-max"), {json.dumps(entry)});
    out.shown = $("pl-0-0-max").value;
    out.invalid = $("pl-0-0-max").attrs["aria-invalid"];
    out.message = $("pl-0-0-max-error").textContent;
    await save(); out.sent = puts.at(-1).body.pipelines.p.stages[0].loop.max_iterations;
    await pick($("pl-0-0-max"), "25");
    out.cleared = $("pl-0-0-max-error").textContent;
    await save(); out.accepted = puts.at(-1).body.pipelines.p.stages[0].loop.max_iterations;
    """, _one(mode="loop",
              loop={"generator": "developer", "critic": "validator", "max_iterations": 3}))
    assert out["shown"] == "3" and out["sent"] == 3
    assert out["invalid"] == "true" and "whole number" in out["message"]
    assert out["cleared"] == "" and out["accepted"] == 25
```

- [x] Step 2: Rot beobachten.
- [x] Step 3: `rounds` in `loopControls` ersetzen und den Aufrufer ohne Rückfall auf 1 schreiben. `max="20"` entfällt (VE-4)

```javascript
    const rounds = (value, onInput) => {
      const inp = el("input", { type: "number", min: "1", disabled: locked });
      inp.value = value;
      field("max", "Max iterations", inp);
      if (!onInput) return;
      const error = note("max-error", "");
      error.setAttribute("class", "field-error");
      // note() renders a muted helper line; the error state uses its own class.
      error.removeAttribute("style");
      error.setAttribute("role", "alert");
      inp.setAttribute("aria-describedby", `${uid}-max-error`);
      let kept = value;
      inp.addEventListener("change", () => {
        const next = Number(inp.value);
        const ok = Number.isInteger(next) && next >= 1;
        if (ok) { kept = next; onInput(next); }
        else inp.value = kept;
        inp.setAttribute("aria-invalid", String(!ok));
        error.textContent = ok ? "" : "Not applied: max iterations is a whole number from 1.";
      });
    };
```

```javascript
      rounds(loop.max_iterations ?? 3, (v) => { loop.max_iterations = v; });
```

- [x] Step 4: `python3 tests/test_ui_security_csp_1593_1594.py --fix`, Grün beobachten.
- [x] Step 5: Browser 1280x900: `-3`, `0`, leer, je `Tab` → alter Wert und Meldung; `5` → Meldung weg, Diff zeigt 5. Belegt am Wegwerf-Clone `/var/tmp/opencode/am-v3-browser` (HEAD 642bbf8b, `super_admin`), Pipeline `bugfix`, Stage 4 (Loop): `-3`, `0`, leer und `1.5` stellen je nach `Tab` den alten Wert `2` wieder her, zeigen die `role="alert"`-Meldung „Not applied: max iterations is a whole number from 1.“ und `aria-invalid="true"`; `5` leert die Meldung, und das JSON zeigt `"max_iterations": 5`.
- [x] Step 6: CHANGELOG `- Admin UI: an invalid round count is rejected at the field instead of becoming 1 (#1880).` und Commit `fix(admin-ui): reject invalid max iterations at the field`

## Live-Verifikation

- Je Task `verified: <befehl> → <ergebnis>` notieren. V2: Probe-Sync `python3 scripts/sync.py --dry-run` ohne geänderte erzeugte Dateien. UI: Browserbeleg im PR-Text.
- V2 Review-Fix (Commit 300abfde): `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_routing_api.py` → 328 passed.
- V2 Probe-Sync: `python3 scripts/sync.py --dry-run` → 0 actions, 506 unchanged, 67 skipped, tracked files unchanged; `--validate` exit 0, `--check` exit 0. Baseline `tests/fixtures/ac01-baseline` was not changed by V2 (diff aacd54b3..HEAD empty); the pre-existing diff vs origin/main comes from earlier branch commit a1eeb1f1.
- V3 Browserbeleg (Wegwerf-Clone `/var/tmp/opencode/am-v3-browser`, HEAD 642bbf8b, `super_admin`): Task 12 Fokus nach `Tab`/`Enter` bei 1280x900 und 375x800 wie in den Tests (`pl-0-1-right`, `pl-0-0-left`, `pl-0-8-id`, `pl-0-7-delete`, `pl-8-add`, `pipeline-add`, `pl-0-desc`); Task 14 `browser_snapshot` mit 9 Gruppen `Pipeline <name>` und 48 `<name>, stage <n>`, erste 85 Tab-Stops identisch zu `cce88795` (keine neuen Tab-Stops); Task 13 `-3`, `0`, leer, `1.5` je `Tab` → alter Wert `2`, Meldung „Not applied: max iterations is a whole number from 1.“, `aria-invalid="true"`, `5` → Meldung leer und JSON `"max_iterations": 5`.
- V3 Review/Validator: code-reviewer `APPROVED_WITH_RECOMMENDATIONS` (3 kleinere Befunde, umgesetzt: `_TWO` per `copy.deepcopy`, `kept = next; onInput(next)`, Inline-Style am Fehlerfeld entfernt); validator `PASS` (`sync.py --validate`/`--check`/`--dry-run` je Exit 0); `python3 -m pytest -p no:homeassistant --basetemp=/var/tmp/opencode/pytest-v3-polish tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py` → 359 passed, 0 skipped.

## Nicht geprüft

- Keine Tests, kein Sync, kein Server. Fehlschläge („rot“) und Code sind aus dem Quelltext abgeleitet.
- Nicht bestätigt: dass `ConfigManager.write("export", …)` ohne `dry_run` in `project_admin` mit 403 antwortet (Task 8, Test 3), und dass die Vorschau mit gespeichertem `stages: "x"` nach der neuen Prüfung vollständig rendert (Task 10).
- Task 8: Der strengere Vergleich kann Abschnitte neu ausgeben, die bisher gespleißt wurden (Einfügen in der Mitte, Nicht-Text-Schlüssel). Mit Kommentaren heißt das 409 `lossy` statt 200.
- Nicht behandelt: mehrzeilige `description` in der Match-Tabelle; Tippfehler in `role-defaults.yaml`; `reflection-pairs.overrides` im Projekt; Paar mit Liste oder Mapping als `id` (Schreibweg kann 500 liefern); stiller Rückfall in der Ansicht „Reflection pairs“.
- Die Zeile für diesen Plan in `docs/INDEX.md` fehlt noch.

## Self-Review

- 14 Befunde in 14 Tasks: V1 Task 1; V2 Tasks 2–11; V3 Tasks 12, 14, 13. Kein unabhängiges Review.
- Namen über Tasks hinweg: `_new_findings(…, entries)` (6, 9), `_pair_paths` (9), `refresh(focusId)` (12, 14), `pipeline-add` (12).
