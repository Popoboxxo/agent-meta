---
pipeline_stages:
  implement: 1
status: DRAFT
date: 2027-01-01
spec-id: SPEC-intent-routing-manifest
klasse: L
---
# Intent-Routing Vorab-PRs V1, V2, V3 Implementation Plan

> Status: DRAFT
> **Unfertig:** Alle 14 Tasks sind vorhanden, aber in Kurzform. Es fehlt: Gegenlesen, ausformulierte Testfälle bei einzelnen Schritten, die Task-Übersichtstabelle, `docs/INDEX.md`-Zeile. Nichts wurde ausgeführt.
> Übersicht der Etappen: `docs/plans/2027-01-01-intent-routing-stages-2-9-overview-plan.md`.

**Goal:** Befunde vor Etappe 3 (V1) und vor 6a (V2, V3) in drei PRs beheben.
**Architecture:** Nur vorhandene Funktionen korrigieren.  **Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS.
**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (APPROVED; IC-13, IC-16)
Stand `origin/main` @ 5d34fc0c. Befunde: `docs/analysis/2027-01-01-intent-routing-implementation-review.md` (Branch `chore/intent-routing-review`).

## Bereits behoben (am Code gelesen)

Kein Punkt ist vollständig behoben. Teilweise: #1857 `dry_run` vor 403 ist für `role-defaults` und Pipeline-Routen erledigt (`scripts/admin-server.py:6711-6717`, `tests/test_pipeline_editing.py:586`). R-06: `max_iterations < 1` wird nur beim direkten `loop` abgewiesen (`scripts/lib/pipelines.py:854-857`).

## PR #1885

Ändert `_guard_dry_run` (neu `_guard_base_hash`), `_route_put_config`, `CHANGELOG.md`. Task 8 erst nach dessen Merge. `_new_findings`, `render_section`, `_route_post_routing_preview` sind nicht berührt. V2 beginnt nach #1885.

## PRs

| | V1 `fix/routing-preview-layout` | V2 `fix/pipeline-config-checks` | V3 `fix/pipeline-editor-a11y` |
|---|---|---|---|
| Ziel | #1878, Routing-Ansicht mit Maus bedienbar | Schreibweg meldet statt zu schlucken | Editor per Tastatur und Screenreader, keine stillen Werte |
| Abhängig | — | #1885 | — (Rebase nach V2/V1, CSP neu) |
| Dateien | 3 | 10 | 3 |
| Risiko | gering | mittel (strengere Prüfung, alle POST-Routen) | gering bis mittel |
| Aufwand (geschätzt) | S, 2–3 Läufe | L, 10–14 Läufe | M, 4–6 Läufe |
| Rückweg | Git-Revert | Git-Revert, keine Datenmigration | Git-Revert samt CSP-Hash |

## Global Constraints

- **Routing:** Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`.
- Tests: `python3 -m pytest -p no:homeassistant <Dateien>`. Volle Suite nur in CI.
- Nach Änderung am Inline-Skript: `python3 tests/test_ui_security_csp_1593_1594.py --fix`.
- `tests/fixtures/ac01-baseline` bleibt unverändert. Jeder Task ergänzt `CHANGELOG.md` (`[Unreleased]`, `Fixed`).

## File Structure

`docs/ui/admin-ui.html` (1, 11–14), `scripts/lib/pipelines.py` (2, 4, 5), `scripts/lib/config.py` (3), `scripts/admin-server.py` (6–10), `docs/guides/quality-pipelines.md` (5, 9), `CHANGELOG.md`, Tests: `test_ui_responsive_1593.py`, `test_pipelines.py`, `test_pipeline_editing.py`, `test_admin_routing_api.py`, `test_ui_batch_4_1593_1594.py`.

## Offene Entscheidungen

| ID | Frage | Optionen | Empfehlung |
|---|---|---|---|
| VE-1 | #1878 Ausweichen der Tabelle | A Spalte scrollt; B Vorschau unter ca. 1600 px darunter | A |
| VE-2 | #1857 Kommentar über gelöschtem Eintrag | A geht mit, 409 `lossy`; B bleibt, Hinweis | A |
| VE-3 | R-07 welche unbekannten Schlüssel | A nur mit ähnlichem Namen; B alle | A |
| VE-4 | #1880 Obergrenze 20 | A nur Ganzzahl ab 1; B auch >20, dann auch Server | A |
| VE-5 | #1876 Nicht-Text-Schlüssel | A 200, Schlüssel bleibt; B 400 | A |

## Parallelisierungs-Matrix

| Welle | Tasks | parallel_with | conflicts_with | Batch |
|---|---|---|---|---|
| 1 | 1; 12, 14, 13 | getrennte Branches | `admin-ui.html`: zweiter Merge rebased | 2 |
| 2 | 2 bis 11 | — | gemeinsame Dateien, strikt nacheinander | 1 |

## Phasen- und PR-Grenzen

| Phase | PR | Tasks | Gate |
|---|---|---|---|
| P1 | V1 | 1 | Tests, Browserbeleg, CI |
| P2 | V2 | 2–11 | alle `Verification:` grün, Baseline-Diff leer |
| P3 | V3 | 12, 14, 13 | Tests, CSP, Browserbeleg |

## Browserprüfung

Wegwerf-Klon: `python3 scripts/admin-server.py --host 127.0.0.1 --port 7562 --root <klon>`; vor dem Speichern `GET /api/mode` prüfen. Keine verbotenen Playwright-Werkzeuge. Nur den selbst gestarteten Server beenden.

## Tasks

### Task 1: #1878 (R-16)
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html:200-204`, `tests/test_ui_responsive_1593.py`, `CHANGELOG.md`
**Interfaces:** AC-32
**Depends on:** — 
**Parallel with:** task-12
**Conflicts with:** task-12
**Phase:** P1
**PR:** V1
**Review-Findings:** R-16 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_responsive_1593.py` → vorher `CSS rule not found`, danach grün
- [ ] Roter Test: `rule = _rule(_css(_html()), ".grid-routing > *"); assert "min-width: 0" in rule and "overflow-x: auto" in rule`
- [ ] Umsetzung: `.grid-routing > * { min-width: 0; overflow-x: auto; }` nach `.grid-routing`
- [ ] Browser: `#/project/routing`, 1280x900, 1440x900, 1920x1080, 375x800; per Maus „Reset Priority — developer“, „Direct dispatch — developer“, „Reset developer to default“ (ggf. quer scrollen), kein „intercepts pointer events“; `Tab` bis „Reset developer to default“, `Enter`
- [ ] Commit `fix(admin-ui): keep routing table inside its column`

### Task 2: #1851 (R-05)
**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py:451,1145,1500,1583`, `tests/test_pipelines.py`, `CHANGELOG.md`
**Interfaces:** `_mapping`
**Depends on:** —
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** R-05 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py` → vorher rot, danach grün
- [ ] Roter Test (Helfer `_sync`, `_SEQ`): Stage `{**_SEQ, "mode": "conditional", "condition": c}` mit `c` in `None`, `"dod_flag"`, je unter `custom-pipelines.c` und `overrides.quick-fix`; `assert variables["QUALITY_PIPELINES_ENABLED"] == "true"`, `"`bugfix`" in variables["PIPELINE_MATCH_TABLE"]`
- [ ] Erwartet: `"false"`, Warnung `NoneType ... not iterable`
- [ ] Umsetzung: an allen vier Stellen `_mapping(stage.get("condition"))`
- [ ] Commit `fix: tolerate null pipeline stage condition`

### Task 3: #1877
**Agent:** developer
**Files:**
- Modify: `scripts/lib/config.py:6170,6188`, `tests/test_pipelines.py`, `CHANGELOG.md`
**Interfaces:** `_one_log_line`
**Depends on:** task-2
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_active_set_filter.py`
- [ ] Roter Test: Pipeline mit Stages `{"id":"s\nx","mode":"loop","loop_ref":"no\npair"}` und `{"id":"g\ny","agent":"ghost\nrole"}` (fehlende Rolle verhindert das Rendern, sonst `SyncError`); Warnungen mit `active-set.pipeline-dropped:` oder `not found in reflection_pairs`: mindestens 2, keine enthält `"\n"`, eine enthält `no\\npair`
- [ ] Umsetzung: `unmapped.append(_one_log_line(f"quality-pipelines: {err}"))` und `unmapped.append(_one_log_line(format_pipeline_drop(...)))`
- [ ] Commit `fix(config): escape control characters in pipeline warnings`

### Task 4: R-12
**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py` (`_generate_pipeline_block`), `tests/test_pipelines.py`, `CHANGELOG.md`
**Interfaces:** neu `_single_line(value)`
**Depends on:** task-3
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** R-12 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_ac01_render_identity.py`
- [ ] Roter Test: `_generate_pipeline_block` (Provider `"Claude"`) mit `task="t\n\n## 99. Injected"`, sequentiell und in `parallel_group`; keine Zeile beginnt mit `## `, `block.count("t ## 99. Injected") == 2`
- [ ] Umsetzung: rekursiv über dict/list; Text mit `value.splitlines() != [value]` wird `" ".join(p.strip() for p in value.splitlines() if p.strip())`. Aufruf `stage = _single_line(stage)` am Schleifenanfang, ebenso auf das Ergebnis von `resolve_stage_loop`
- [ ] Baseline-Abweichung melden, nicht neu pinnen
- [ ] Commit `fix: render pipeline stage texts on one line`

### Task 5: R-07
**Agent:** developer
**Files:**
- Modify: `scripts/lib/pipelines.py` (`pipeline_config_notices:886`), `tests/test_pipelines.py`, `docs/guides/quality-pipelines.md`, `CHANGELOG.md`
**Interfaces:** Hinweis `pipeline.unknown-key`; AC-57
**Depends on:** task-4
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** R-07 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipelines.py tests/test_pipeline_editing.py`
- [ ] Roter Test: `{"overides": {}, "custom-pipelines": {"c": {"descripton": "d", "x-own": 1, "stages": [{**_SEQ, "agnt": "developer"}]}}}` → genau 3 Warnungen `pipeline.unknown-key: ` mit `'overrides'`, `'description'`, `'agent'`; keine zu `x-own`. Zweiter Test: ausgelieferte Pipelines als custom erzeugen keinen solchen Hinweis
- [ ] Umsetzung: bekannte Schlüssel = `_PIPELINE_SHAPE` + `stages, approval_default, accepts_plan_ref` bzw. `_STAGE_SHAPE` + `mode, requires_approval`, vereinigt mit allen Schlüsseln der Framework-Pipelines; Abschnitt: `overrides, custom-pipelines`. Meldung nur bei `difflib.get_close_matches(str(key), sorted(known), n=1, cutoff=0.8)`: `pipeline.unknown-key: <override|custom>: <pfad>.<key>: unknown key without effect, did you mean '<name>'?`. Stages als Liste und Mapping prüfen
- [ ] Commit `feat: warn about misspelled pipeline keys`

### Task 6: #1875
**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py:4503-4583`, `tests/test_pipeline_editing.py`, `CHANGELOG.md`
**Interfaces:** `_new_findings(old, new, changed, entries)`
**Depends on:** task-5
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py`
- [ ] Roter Test: Framework-Datei mit `a`, `a: b`, `a:b`, `a.b` (`yaml.safe_dump`); `PUT /api/pipelines/a` → 200 (heute 400); `PUT /api/pipelines/a.b` geändert → 400, Fehler nennen nur `.a.b: `
- [ ] Umsetzung: Eigentümer eines Befunds ist `max((e for e in entries if rest.startswith((e + ":", e + "."))), key=len, default=None)` mit `rest = finding.split(": ", 2)[2]`; blockiert, wenn `finding not in old or owner in changed`. Beide Aufrufer übergeben die Eintragspfade aus `_by_path`
- [ ] Commit `fix(admin): match findings to the longest pipeline name`

### Task 7: #1876
**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py:4128` (`_build_dict_child`), `tests/test_pipeline_editing.py`, `CHANGELOG.md`
**Interfaces:** `_indent_yaml_dump`, VE-5
**Depends on:** task-6
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → vorher 500
- [ ] Roter Test: Schlüssel `None, 123, True, 1.5` in der Framework-Datei; `PUT /api/pipelines/c` und `DELETE /api/pipelines/docs-update` → 200, Schlüssel bleibt
- [ ] Umsetzung: erste Anweisung `if not isinstance(k, str): return self._indent_yaml_dump({k: v}, base_indent) + ["\n"]`
- [ ] Commit `fix(admin): save pipelines next to non-string keys`

### Task 8: #1857
**Agent:** senior-developer
**Files:**
- Modify: `scripts/admin-server.py` (`render_section`, `_parses_to`, `_build_role_defaults_section_body`, `_guard_dry_run`, `_dispatch_post`), `tests/test_pipeline_editing.py`, `CHANGELOG.md`
**Interfaces:** VE-2; `SUPER_ADMIN_FILES`, `PROJECT_FILES`
**Depends on:** task-7, PR #1885
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_admin_server.py tests/test_admin_config_write_lock.py`
- [ ] Rote Tests: (1) nur Reihenfolge umgedreht, `PUT /api/pipelines?allow_lossy=1` → Dateireihenfolge umgedreht; (2) `docs-update.x-flag` erst `1`, dann `True` → gespeichert `is True`; (3) `POST /api/nope?dry_run=1` → 404, `project_admin` `PUT /api/config/export?dry_run=1` → 403; (4) Kommentar `  # about docs-update` darüber, `DELETE` → 409 `lossy`, mit `allow_lossy=1` 200 und Kommentar weg
- [ ] Umsetzung: Vergleiche mit `repr(alt) == repr(neu)` statt `==` (`render_section`, beide Blockvergleiche); `_parses_to` zusätzlich `repr(loaded.get(key)) != repr(expected.get(key))`. In `_guard_dry_run` statt Sonderfall `role-defaults`: `key = path.removeprefix("/api/config/")`; return, wenn `key != path and key in SUPER_ADMIN_FILES and key not in PROJECT_FILES` und Modus nicht `super_admin`. In `_dispatch_post` erst Route, Subserver und Plugin-Route bestimmen, ohne Treffer `FileNotFoundError`, dann `_guard_dry_run`. Beide `deleted_indices.update(range(...))` beziehen die direkt darüber stehenden Kommentarzeilen ein (`while start and body_lines[start-1].lstrip().startswith("#"): start -= 1`)
- [ ] Commit `fix(admin): keep order, type and comment changes on save`

### Task 9: R-06
**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py` (`_framework_save_errors`), `tests/test_pipeline_editing.py`, `docs/guides/quality-pipelines.md`, `CHANGELOG.md`
**Interfaces:** `reflection.out-of-range`, `.duplicate-id`, `.invalid-type`
**Depends on:** task-8
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** R-06 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py` → vorher 200
- [ ] Roter Test: `PUT /api/reflection-pairs` mit `max_iterations` `0, -3, "x", True`, doppeltem Paar, Nicht-Mapping → 400, Code `<code>: framework: `, Datei byteidentisch
- [ ] Umsetzung: `_pair_findings(framework)`: je Eintrag Mapping prüfen, `id` eindeutig, `type(rounds) is int and rounds >= 1` (Standard 1); Pfad `reflection_pairs.<id>` bzw. `reflection_pairs[<index>]`. An `before`/`after` anhängen; `changed` und `entries` um die Paare (`_changed_entries`, `_by_path`, nach `id`) erweitern
- [ ] Commit `fix(admin): validate reflection pairs on save`

### Task 10: R-08
**Agent:** developer
**Files:**
- Modify: `scripts/admin-server.py:6594-6596`, `tests/test_admin_routing_api.py`, `CHANGELOG.md`
**Interfaces:** `project_save_errors`, `_assert_no_findings`
**Depends on:** task-9
**Parallel with:** —
**Conflicts with:** —
**Phase:** P2
**PR:** V2
**Review-Findings:** R-08 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_admin_routing_api.py`
- [ ] Roter Test: gespeichert `{"overrides": {"quick-fix": {"stages": "x"}}}`, Vorschau mit demselben Abschnitt liefert `result["provider"] == "Claude"` (heute `ValueError`)
- [ ] Umsetzung: `existing = _as_dict(config_manager.read("project")); _assert_no_findings(self._pipeline_service().project_save_errors(existing, {**existing, "quality-pipelines": sections["quality-pipelines"]}))`
- [ ] Commit `fix(admin): preview pipelines with the save check`

### Task 11: #1862
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`savePipelines`, `resetPipeline`, CSP), `tests/test_pipeline_editing.py`, `CHANGELOG.md`
**Interfaces:** `dropEntry`, `frameworkState`
**Depends on:** task-10
**Parallel with:** —
**Conflicts with:** task-12, task-13, task-14
**Phase:** P2
**PR:** V2
**Review-Findings:** —
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py`
- [ ] Roter Test (`_run_editor`, `_FRAMEWORK`, `target=None`): PUT anhalten (Muster `_change_while_saving`), vorher „Delete stage 1 (developer)“, während des PUT „Reset pipeline p“, danach erneut speichern → zweiter Body `{}`, `router.dirty` nach dem ersten `True`
- [ ] Umsetzung: `let resetWhileSaving = new Set();`; in `savePipelines` nach `const sent`: `const reset = resetWhileSaving = new Set();`; in `saved` vor `render()`: je Name `dropEntry("overrides", name); loaded[name] = frameworkState(name);`, nach `saveDone`: `if (reset.size) router.setDirty(true);`; im Callback von `resetPipeline`: `resetWhileSaving.add(name)`
- [ ] Browser: `#/pipelines`, 1280x900, Stage von `quick-fix` löschen, speichern, „Reset“ mit `Enter`, speichern → kein Override. Zeitfenster nur per Node-Test belegbar
- [ ] Commit `fix(admin-ui): apply reset made during a pipeline save`

### Task 12: #1879 (R-13)
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`renderForm`, `stageCard`, Reset, Delete, CSP), `tests/test_ui_batch_4_1593_1594.py`, `CHANGELOG.md`
**Interfaces:** IDs `pl-<n>-<i>-left|right|delete`, `pl-<n>-add`, `pipeline-add`
**Depends on:** —
**Parallel with:** task-1
**Conflicts with:** task-1, task-11
**Phase:** P3
**PR:** V3
**Review-Findings:** R-13 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py tests/test_ui_security_csp_1593_1594.py`
- [ ] Roter Test (zwei Stages): `document.activeElement.id` nach „Move stage 1 right“ = `pl-0-1-right`, „Move stage 2 left“ = `pl-0-0-left`, „Add stage to p“ = `pl-0-2-id`, „Delete stage 3 (developer)“ = `pl-0-1-delete`, „Delete pipeline“ = `pipeline-add`; „Reset pipeline p“ (`target=None`) = `pl-0-desc`
- [ ] Umsetzung: `refresh = (focusId) => { markDirty(); renderForm(); syncJson(); if (focusId) document.getElementById(focusId)?.focus(); }`; Knöpfe bekommen die IDs, Basis `uid.slice(0, uid.lastIndexOf("-"))`; nach Löschen Nachbar oder `-add`. `focusPipeline(name)` setzt `pl-<index>-desc`, sonst `pipeline-add`, am Ende von Reset und Delete
- [ ] Browser: 1280x900 und 375x800, nur `Tab`/`Enter`: Verschieben, Add, Löschen, „Delete pipeline“, „Reset“; Fokus wie oben
- [ ] Commit `fix(admin-ui): keep focus in the pipeline editor`

### Task 13: #1880 (R-14)
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html:6233-6250` (`loopControls`, CSP), `tests/test_ui_batch_4_1593_1594.py`, `CHANGELOG.md`
**Interfaces:** Meldefeld `<uid>-max-error`, VE-4
**Depends on:** task-14
**Parallel with:** —
**Conflicts with:** task-11
**Phase:** P3
**PR:** V3
**Review-Findings:** R-14 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py`
- [ ] Roter Test: Eingaben `-3, 0, "", 1.5` per `type` und `emit(..., "change")` → Feld `"3"`, gespeichert `3`, Meldung enthält `whole number`
- [ ] Umsetzung: in `rounds` Listener auf `change`: bei `!Number.isInteger(v) || v < 1` alten Wert zurücksetzen, `aria-invalid`, Text „Not applied: max iterations is a whole number from 1.“ (`class="field-error"`, `role="alert"`, per `aria-describedby`); sonst übernehmen. `loopControls` erhält `node`; der Aufrufer setzt `loop.max_iterations = v` ohne Rückfall auf 1
- [ ] Browser: 1280x900, `-3`, `0`, leer, je `Tab` → alter Wert und Meldung; `5` → Meldung weg, Diff zeigt 5
- [ ] Commit `fix(admin-ui): reject invalid max iterations at the field`

### Task 14: #1881 (R-17)
**Agent:** developer
**Files:**
- Modify: `docs/ui/admin-ui.html` (`pipelineBlock`, `stageCard`, CSP), `tests/test_ui_batch_4_1593_1594.py`, `CHANGELOG.md`
**Interfaces:** AC-32
**Depends on:** task-12
**Parallel with:** —
**Conflicts with:** task-11
**Phase:** P3
**PR:** V3
**Review-Findings:** R-17 fixed
**Verification:** `python3 -m pytest -p no:homeassistant tests/test_ui_batch_4_1593_1594.py tests/test_ui_security_csp_1593_1594.py`
- [ ] Roter Test (`_ONE`): `byLabel(view, "Pipeline p")` und `byLabel(view, "p, stage 1")` haben `role="group"`; `pl-0-0-id` liegt in der Stage-Gruppe
- [ ] Umsetzung: Block `role: "group", "aria-label": `Pipeline ${name}``; `stageCard(..., uid, pipelineName)` mit `role: "group", "aria-label": `${pipelineName}, stage ${idx + 1}``
- [ ] Browser: 1280x900, `browser_snapshot` zeigt die Gruppen; `Tab`-Reihenfolge unverändert
- [ ] Commit `fix(admin-ui): label pipeline and stage groups`

## Live-Verifikation

- Je Task `verified: <befehl> → <ergebnis>` notieren. V2: Probe-Sync ohne geänderte erzeugte Dateien. UI: Browserbeleg im PR-Text.

## Nicht geprüft

- Keine Tests, kein Sync, kein Server. Fehlschläge und Code sind aus dem Quelltext abgeleitet.
- Nicht behandelt: mehrzeilige `description` in der Match-Tabelle; Tippfehler in `role-defaults.yaml`; stiller Rückfall in der Ansicht „Reflection pairs“.

## Self-Review

- 13 Befunde in 14 Tasks-Nummern 1–14 (V1: 1, V2: 2–11 = zehn, V3: 12–14). Gegenlesen steht aus.
