---
pipeline_stages:
  implement: 16
status: APPROVED
date: 2026-12-31
spec-id: SPEC-intent-routing-manifest
klasse: XL
---
# Intent-Routing Etappen 1a, 1b, 1c Implementation Plan

> Status: APPROVED (2026-12-31, Freigabe: User)
> Ausführung: je Task frischer Subagent mit Review; Start erst auf ausdrückliches Go des Users.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Jeder angenommene Routing-Override wirkt oder meldet sich, der Orchestrator-Text erklärt die Zeilen richtig, und Pipelines sind verlustfrei bearbeitbar, auch im Projekt.

**Architecture:** 1a baut einen Resolver (`scripts/lib/routing_manifest.py`) auf der heutigen Datenform; Sync, `--validate`, Admin-API und Vorschau nutzen dasselbe `RoutingModel`. 1b ändert nur den Orchestrator-Text und die Beispielauswahl. 1c gibt Pipelines eine gemeinsame Prüffunktion und macht den Editor im Framework und im Projekt vollständig.

**Tech Stack:** Python 3.9, Stdlib + PyYAML, pytest, Vanilla JS in `docs/ui/admin-ui.html` (Tests über `node`).

**Spec:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (Revision 12; IC-4 bis IC-8, IC-10, IC-11, IC-13, IC-14, IC-16, Abschnitt „Stufen“). Der User hat sie laut Auftrag am 2026-12-31 freigegeben. Ein formales Review-APPROVED fehlt: K1–K5 wurden nach der letzten Review-Runde eingearbeitet und nicht erneut geprüft.

**Aufwand:** Überblick bei Bedarf vom `effort-estimator`; dieser Plan nennt keine Zahlen.

## Voraussetzungen vor Task 1

- [ ] Die Statuszeile der Spec steht auf `APPROVED` (beim Schreiben dieses Plans noch DRAFT).
- [ ] Spec, Analyse und dieser Plan sind committet; beim Schreiben waren sie untracked.
- [ ] Dieser Plan ist vom User freigegeben.
- [ ] Nur für 1c: Branch `fix/pipeline-editor-loop-ref` (Commit `633285ea`) ist in `main`. Der Fix wird hier **nicht** noch einmal geplant.

## Global Constraints

- Python 3.9, nur Stdlib + PyYAML, kein Vergleich mit einem Providernamen, kein Importzyklus (AC-33, `tests/test_import_acyclicity.py`).
- „Fehler“ heißt: `SyncError` vor dem ersten Schreiben, ERROR in `--validate`, HTTP 400. „Übergangsfrist“ heißt: Feld ignoriert, WARNING mit Pfad und Korrektur, neues Speichern sofort HTTP 400.
- Meldungsformat: `"<code>: <quelle>: <pfad>: <meldung>"`, sortiert, ohne Dubletten.
- Ohne Overrides bleiben in 1a alle generierten Dateien byteidentisch. Budgetzuwachs 1a: 0. 1b: höchstens 0, Ersparnis **E** wird gemessen. Kein neuer Pin in `tests/test_context_budgets.py`.
- Nicht Teil: `not_for`, Manifest-Datei, `routing-extensions`, Fragmente, `select`/`rework_from`, neue Kollisionsregeln, Vorrang von `size_class` gegenüber `task_class`. Bis Stufe 4 bleibt die heutige Ablehnung exakter Überschneidungen.
- Generierte Dateien (`.claude/`, `.gemini/`, `.opencode/`, `AGENTS.md`, `CLAUDE.md`) nie von Hand ändern, nur per `python3 scripts/sync.py`.
- Tests immer als `python3 -m pytest <Dateien>`; volle Suite nur in der CI. Keine Worktrees.
- Symbole gelten vor Zeilennummern: Die Zeilen sind durch Lesen erhoben (`main @ e37c8a12` als Basis) und verschieben sich in `admin-ui.html` nach dem Fix-Merge.
- Rollen: Code-Tasks enthalten ihre eigenen Unit-Tests (TDD). Abnahmetests, Goldens und Messungen macht `tester`, Doku und CHANGELOG `documenter`, Commits, Push und PR `git`.
- Sprache: Code, Commits und UI-Texte Englisch; interne Doku Deutsch; feste UI-Texte aus der Spec werden sinngleich ins Englische übertragen.
- Jeder Commit endet mit:

```text
Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01X59S4DW7zkWeQhy1nDRrfW
```

## Review Focus

Fünf wahrscheinliche Fehler, die kein Akzeptanzkriterium direkt trifft. Jeder ist im genannten Task durch einen Test festgehalten.

1. **Bool als Zahl:** `priority: true` ist in Python ein `int`. Es muss als falscher Typ gelten, nicht als Priorität 1. → Task 2
2. **`jsonschema` hebelt die Übergangsfrist aus:** Ist die Bibliothek installiert, darf ein Altwert wie `priority: 200` den Sync nicht schon in `_validate_config` abbrechen oder doppelt melden. → Task 4
3. **Abfrage überschreibt den Sync-Status:** `GET /api/sync/state` darf den Status des letzten echten Syncs nicht ändern und muss einen laufenden Sync respektieren. → Task 6
4. **Unvollständiger Sammel-PUT:** Ein Client mit altem Stand schickt weniger Pipelines. Das darf eine benutzte Pipeline nicht still löschen. → Task 18
5. **Vorhandene Listenform:** Hat ein Projekt `overrides.<p>.stages` schon als Liste, darf die UI nicht in die Form nach ID wechseln und dabei Stages oder Reihenfolge verlieren. → Task 20

## File Structure

| Datei | Zweck | Etappe |
|---|---|---|
| Create `scripts/lib/routing_manifest.py` | Prüfung je Eintrag, Resolver, `RoutingModel` | 1a |
| Modify `scripts/lib/delegation_table.py`, `intent_routing.py`, `agents.py` | nehmen das Modell statt eigener Merge-Logik | 1a, 1b (`agents.py`) |
| Modify `scripts/lib/config.py` | Modell einmal bauen und weiterreichen; Pipeline-Prüfung im Sync | 1a, 1c |
| Modify `scripts/lib/sync_pipeline.py`, `cli_commands.py` | `routing-details.md` prüfbar; `--validate` | 1a |
| Modify `scripts/admin-server.py`, `docs/ui/admin-ui.html` | Routing-API und Ansicht; Pipelines | 1a, 1c |
| Modify `config/project-config.schema.json` | Grenzen, Altschlüssel; Stage-Felder | 1a, 1c |
| Modify `.meta-config/project.yaml` | wirkungslosen Schlüssel `auto-sync-on-save` entfernen | 1a |
| Modify `agents/1-generic/orchestrator.md` | Zeilenerklärung und Reihenfolge | 1b |
| Modify `scripts/lib/pipelines.py`, `config_audit.py` | Mischregeln, `check_pipeline_config`, Rollenverweise | 1c |
| Modify `docs/api/admin-ui-reference.md`, `docs/guides/quality-pipelines.md`, `CHANGELOG.md` | Doku | je Etappe |
| Create `tests/test_routing_manifest.py`, `tests/test_pipeline_editing.py` | neue Verträge | 1a, 1c |

## Etappen und PRs

| Etappe | Branch | Tasks | Hängt ab von |
|---|---|---|---|
| 1a | `feat/routing-resolver` | 1–10 | — |
| 1b | `feat/routing-orchestrator-text` | 11–15 | 1a in `main` |
| 1c | `feat/pipeline-editing` | 16–23 | Fix-Branch und 1a in `main` |

1c braucht inhaltlich nur den „Sync nötig“-Hinweis aus 1a. Beide Etappen ändern aber dieselben Dateien (`admin-server.py`, `admin-ui.html`, Schema). Deshalb laufen sie nacheinander. 1b und 1c überschneiden sich nur im CHANGELOG; die Reihenfolge der beiden ist tauschbar. Innerhalb einer Etappe laufen Tasks nacheinander; das spart Konflikte in den großen Dateien.

## Task-Übersicht

| # | Task | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | Ausgangslage von `sync.py --check` messen | tester | — | Exit-Code und Laufzeit für Repo und Probe-Projekt liegen vor; bei Exit ungleich 0 ist die Ursache benannt |
| 2 | Routing-Prüfung und Resolver bauen | senior-developer | 1 | `tests/test_routing_manifest.py` grün; jeder Fall aus IC-6 (1a) liefert genau seinen Code |
| 3 | Modell in Sync, Rendering und Validierung nutzen | senior-developer | 2 | ein Resolver-Aufruf je Sync; Goldens ohne Diff; Fehler brechen vor dem ersten Schreiben ab |
| 4 | Schema angleichen und Altschlüssel ankündigen | developer | 3 | gleiche Meldungen mit und ohne `jsonschema`; Repo-Sync ohne neue WARNING |
| 5 | Admin-API für Modell, Entwurfsvorschau und Schreibprüfung | developer | 4 | ungültiger Wert ergibt auf beiden Speicherwegen HTTP 400 bei byteidentischer Datei |
| 6 | Sync-Zustand abfragen und Detaildatei prüfbar machen | developer | 5 | `in_sync` liefert `true`, `false` und `null` gemäß AC-30; veraltete Detaildatei ergibt Exit 1 |
| 7 | Routing-Ansicht der Admin-UI umbauen | developer | 6 | kein Bedienelement erzeugt einen abgelehnten Wert; Node- und A11y-Tests grün |
| 8 | Abnahmetests für 1a | tester | 7 | AC 1–10, 12, 15, 28–33 haben je einen grünen Test |
| 9 | Doku und CHANGELOG für 1a | documenter | 8 | jede neue Route und jeder Altschlüssel steht in Referenz oder CHANGELOG |
| 10 | Commits, Push und PR für 1a | git | 9 | PR offen, CI grün, kein Merge |
| 11 | Vertragstests für den Orchestrator-Text zuerst anpassen | tester | 10 | neue Asserts scheitern am alten Text aus dem erwarteten Grund |
| 12 | Orchestrator-Text und erstes Beispiel umsetzen | developer | 11 | Tests aus Task 11 grün; Zweig für natives `route_intent` unverändert |
| 13 | Goldens neu erzeugen und Ersparnis E messen | tester | 12 | Budgettest ohne neuen Pin grün; E in Bytes je Orchestrator-Datei notiert |
| 14 | CHANGELOG für 1b | documenter | 13 | Eintrag nennt die geänderte Reihenfolge und E |
| 15 | Commits, Push und PR für 1b | git | 14 | PR offen, CI grün, E in der Beschreibung |
| 16 | Mischregeln und gemeinsame Pipeline-Prüfung | senior-developer | 10 | alle Fälle aus IC-16 (1c) getestet; ausgelieferte Pipelines ohne Befund |
| 17 | Pipeline-Schema und Config-Audit vervollständigen | developer | 16 | jedes gelesene Stage-Feld steht im Schema; Rollen aus `plan-driven` werden gemeldet |
| 18 | Pipeline-API mit Prüfung, Hash und Nutzerschutz | senior-developer | 17 | HTTP 400 und 409 lassen die Datei byteidentisch |
| 19 | Pipeline-Editor vervollständigen | developer | 18 | Rundlauf ohne Änderung ergibt für jede Pipeline dieselben Daten |
| 20 | Pipelines im Projekt bearbeiten | developer | 19 | nur geänderte Felder im Override; `role-defaults.yaml` byteidentisch |
| 21 | Abnahmetests für 1c | tester | 20 | AC 53 (Teil), 57–61 (Teil) haben je einen grünen Test |
| 22 | Doku und CHANGELOG für 1c | documenter | 21 | Anleitung beschreibt Projektmodus, `null` und Listenform |
| 23 | Commits, Push und PR für 1c | git | 22 | PR offen, CI grün, kein Merge |

---

## Etappe 1a: Resolver, ehrliche Overrides, Vorschau

### Task 1: Ausgangslage von `sync.py --check` messen

**Agent:** `tester` · **Depends on:** — · **Files:** keine Änderung

**Interfaces:** Produces: Zahlen für Task 6 (Zeitgrenze) und die PR-Beschreibung.

- [x] **Step 1:** Auf dem Etappen-Branch `python3 scripts/sync.py` ausführen, danach `time python3 scripts/sync.py --check; echo $?`. Dasselbe in einem Probe-Projekt unter `.tmp/`.
- [x] **Step 2:** Erwartet: beide Male Exit 0 direkt nach dem Sync. Bei Exit 1 die Ausgabe auswerten: „N file(s) out of sync“ oder ein anderer Fehler (Ende von `--check`, `cli_commands.py:3208-3227`).
- [x] **Step 3:** Bei Exit ungleich 0 anhalten und Datei samt Ursache an den Orchestrator melden. Der behebt das über einen `developer`-Auftrag, bevor Task 6 beginnt; sonst zeigt der Hinweis in der UI dauerhaft falsch „Sync nötig“.

### Task 2: Routing-Prüfung und Resolver

**Agent:** `senior-developer` · **Depends on:** 1

**Files:**
- Create: `scripts/lib/routing_manifest.py`
- Test: `tests/test_routing_manifest.py` (neu)

**Interfaces:**
- Consumes: `config/role-defaults.yaml` (`roles.<r>.routing_patterns`, `roles.<r>.routing`), `config/routing/intents.yaml` (Intent-Namen), `active_set`.
- Produces:

```python
@dataclass(frozen=True)
class RoutingModel:
    roles: Mapping[str, Mapping[str, Any]]   # effective values per role
    targets: tuple[str, ...]                 # renderable roles, sorted
    sources: Mapping[str, str]               # "developer.triggers" -> "framework" | "override"
    violations: tuple[str, ...]              # abort sync / HTTP 400
    warnings: tuple[str, ...]                # grace period and WARNING codes
    notes: tuple[str, ...]                   # INFO

def resolve_routing_model(agent_meta_root: Path, project_root: Path,
                          config: Mapping[str, Any], active_set) -> RoutingModel: ...
def validate_routing_entry(entry: Any, *, path: str, kind: str,
                           known_targets: Collection[str], intents: Collection[str]) -> list[str]: ...
def match_triggers(left: str, right: str) -> Optional[str]: ...   # "exact" | "token" | "substring" | None
def routing_write_errors(model: RoutingModel) -> list[str]: ...   # violations + grace findings, for HTTP 400
```

Abweichungen von der Signatur der Spec, bewusst: `selections`, `path_groups` und `complexity` fehlen, weil sie vor 6a/6b keinen Inhalt haben. `warnings` ist von `notes` getrennt, weil der Sync beide verschieden ausgibt. `routing_write_errors` hält die Regel „Speichern ist strenger als Sync“ an einer Stelle.

Regeln:

| Feld | Gültig in `routing-overrides.roles.<r>` |
|---|---|
| `triggers` | Liste, 1–12 Einträge, je 2–60 Zeichen |
| `examples` | Liste oder Map `de`/`en`, je Sprache höchstens 3, je 160 Zeichen |
| `priority` | `int` 1–100, kein `bool` |
| `addressability` | `keyword`, `name_only` |
| `name_only_reason` | Text, höchstens 250 Zeichen |
| `orchestrator_only`, `direct_dispatch` | `bool`; `direct_dispatch: true` nur, wenn das Framework Operation und Bedingung liefert (heute vier Rollen) |
| `intents` | Namen aus dem Vokabular |
| `size_class` | `S`, `M`, `L`, `XL` |

- Oberste Ebene: `schema` (nur 1), `format`, `detail-file` und `roles`; `direct-dispatch-enabled` gehört zu `orchestrator` und ist hier ein nicht erlaubter Schlüssel; Altschlüssel `pipelines` und `table-in-orchestrator` nur mit WARNING.
- Sofortiger Fehler: unbekannter oder nicht erlaubter Schlüssel, unbekannte Rolle (mit `difflib`-Vorschlag), ungültiges `format`, höhere `schema`, anderer Schlüssel als `format` unter `provider-overrides.<P>.routing-overrides`, verbotene Zeichen in Pipeline-Signalen.
- Verboten sind die Unicode-Kategorien Cc, Cf, Zl, Zp und die Zeichen `|`, `` ` ``, `<`, `>`, `{`, `}`; in Triggern, Beispielen und Signalen auch `;`. Ebenso leerer Text und Leerzeichen am Rand.
- `name_only` entfernt Trigger und Beispiele im Ergebnis. Eine Keyword-Rolle ohne Trigger und ohne Beispiel ist ein Fehler.
- WARNING: `routing.inactive-role`, `routing.no-surface`, `routing.protected-trigger` (neuer Trigger passt `exact` oder `token` auf einen Framework-Trigger von `tier-override-policy.security-critical-roles`, oder einer geschützten Rolle werden Trigger genommen).
- Der Resolver wirft nie und verändert keine Eingabe.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
@pytest.mark.parametrize("field,value,needle", GRACE_CASES)   # every row of "Ungültige Override-Werte"
def test_grace_value_is_ignored_and_warned(field, value, needle):
    model = resolve(roles={"tester": {"name_only_reason": "kept", field: value}})
    assert not model.violations
    assert any(f"routing-overrides.roles.tester.{field}" in w and needle in w for w in model.warnings)
    assert model.sources["tester.name_only_reason"] == "override"      # other fields still apply
    assert routing_write_errors(model)

def test_bool_priority_is_a_type_error_not_priority_one():   # Review Focus 1
    model = resolve(roles={"tester": {"priority": True}})
    assert model.roles["tester"].get("priority") is None
    assert any("priority" in w for w in model.warnings)

def test_unknown_role_suggests_nearest_name():
    model = resolve(roles={"tseter": {"priority": 70}})
    assert model.violations[0].startswith("routing.unknown-role: ")
    assert "tester" in model.violations[0]

def test_shipped_framework_data_has_no_findings():
    model = resolve(roles={})
    assert (model.violations, model.warnings) == ((), ())

def test_resolver_does_not_mutate_inputs(): ...
def test_every_forbidden_character_is_rejected_in_every_text_field(): ...
def test_repeating_own_framework_trigger_of_protected_role_is_silent(): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_routing_manifest.py` → FAIL, Modul fehlt.
- [x] **Step 3:** Modul umsetzen. Heutige Merge-Logik aus `get_routing_rules` (`delegation_table.py:298-452`) und `_derive_addressability` (`:79-94`) wiederverwenden, nicht nachbauen.
- [x] **Step 4:** `python3 -m pytest tests/test_routing_manifest.py tests/test_import_acyclicity.py` → PASS.
- [x] **Step 5:** Commit-Vorschlag melden: `feat(routing): add routing model resolver and validation`

### Task 3: Modell in Sync, Rendering und Validierung nutzen

**Agent:** `senior-developer` · **Depends on:** 2

**Files:**
- Modify: `scripts/lib/config.py` (`_build_orch_variables`, `build_variables` ab ca. 6340)
- Modify: `scripts/lib/delegation_table.py` (`get_routing_rules`)
- Modify: `scripts/lib/intent_routing.py` (`build_direct_dispatch_section`, `render_routing_detail`)
- Modify: `scripts/lib/agents.py` (`build_routing_tool_definition`, `_routing_line_flags`, `render_routing_lines`, `_render_compact_routing`, `build_routing_tool_definitions_for_providers`)
- Modify: `scripts/lib/cli_commands.py` (`_handle_validate`)
- Test: `tests/test_routing_lines_compact.py`, `tests/test_routing_compact_default.py`, `tests/test_project_role_active_set.py`, `tests/test_active_role_call_sites.py`

**Interfaces:**
- Consumes: `RoutingModel`, `resolve_routing_model`.
- Produces: `get_routing_rules(..., model: RoutingModel | None = None)` ersetzt den Parameter `role_defs`. `build_direct_dispatch_section`, `render_routing_detail`, `build_routing_tool_definition` und `build_routing_tool_definitions_for_providers` bekommen ebenfalls `model=None`. Ohne Modell verhalten sie sich wie heute (Bestandstests).

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_priority_override_renders_prio_flag_last():
    line = role_line(render(overrides={"roles": {"tester": {"priority": 70}}}), "tester")
    assert line.split("|")[1].split(",")[-1] == "prio:70"

def test_no_prio_flag_without_priority(): ...
def test_format_off_renders_empty_block(): ...
def test_invalid_format_raises_sync_error_before_first_write(tmp_path): ...   # tree hash before == after
def test_every_scripts_call_passes_the_model(): ...                         # AST scan, AC-7
def test_sync_lists_effective_overrides_as_role_dot_field(): ...
def test_sync_without_overrides_prints_no_override_line(): ...
def test_get_active_agents_data_ignores_overrides(): ...                    # AC-9
```

- [x] **Step 2:** `python3 -m pytest tests/test_routing_lines_compact.py tests/test_routing_compact_default.py tests/test_active_role_call_sites.py` → neue Tests FAIL.
- [x] **Step 3:** In `build_variables` das Modell einmal bauen, **vor** `_build_orch_variables`, sobald `active_set` feststeht. Bei `violations` einen `SyncError` mit allen Meldungen werfen. `warnings` als `log.warning`, `notes` als `log.note` ausgeben, dazu eine INFO-Zeile mit den wirksamen Overrides.
- [x] **Step 4:** Modell durchreichen. Der breite `except` in `_render_compact_routing` entfällt. `off` bekommt einen eigenen Zweig mit leerem Text. Das Flag `prio:<N>` steht als letztes und nur bei gesetzter Priorität.
- [x] **Step 5:** `_guard_routing_keyword` durch die gemeinsame Zeichenprüfung aus `routing_manifest.py` ersetzen. `render_routing_lines` ruft sie weiter auf, damit ein direkter Aufruf ohne Modell bei `;` und `|` wie heute mit Rolle und Text abbricht (`test_routing_lines_compact.py:145-155`).
- [x] **Step 6:** Die drei `role_defs`-Aufrufe in `tests/test_project_role_active_set.py:300-373` auf `model` umstellen.
- [x] **Step 7:** In `_handle_validate` prüfen, ob der `SyncError` aus `build_variables` als Fehler mit Exit 1 ankommt; sonst als `Finding(Severity.ERROR, …)` aufnehmen. Keine zweite Prüflogik.
- [x] **Step 8:** `python3 -m pytest tests/test_routing_lines_compact.py tests/test_routing_compact_default.py tests/test_project_role_active_set.py tests/test_active_role_call_sites.py tests/test_routing_tool_definitions.py tests/test_routing_priority.py tests/test_direct_dispatch_generated.py tests/test_model_range_render.py tests/test_active_set_consumers_identity.py tests/test_developer_tiers_gate.py` → PASS.
- [x] **Step 9:** `python3 scripts/sync.py --check` → Ergebnis wie in Task 1 (kein Diff durch 1a).
- [x] **Step 10:** Commit-Vorschlag: `feat(routing): resolve routing overrides once per sync`

### Task 4: Schema angleichen und Altschlüssel ankündigen

**Agent:** `developer` · **Depends on:** 3

**Files:**
- Modify: `config/project-config.schema.json` (`routing-overrides` 3602-3651, `admin-ui.auto-sync-on-save` 2963)
- Modify: `scripts/lib/config.py` (`_validate_config`, 1842-1974), `scripts/lib/routing_manifest.py`
- Modify: `.meta-config/project.yaml` (Schlüssel `admin-ui.auto-sync-on-save`, Zeile 357, entfernen)
- Test: `tests/test_routing_manifest.py`, `tests/fixtures/topology-golden/schema-property-paths.json`

**Interfaces:** Produces: Schema mit `examples`, `name_only_reason`, `schema`, Grenzen und ohne `excluded`. Altschlüssel `pipelines`, `table-in-orchestrator`, `auto-sync-on-save` bleiben mit `"deprecated": true`.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_schema_and_validator_agree_on_fields_types_and_enums(): ...            # AC-5
@pytest.mark.parametrize("has_jsonschema", [True, False])
def test_out_of_range_override_warns_once_and_does_not_abort(monkeypatch, has_jsonschema): ...  # Review Focus 2
def test_old_pipelines_key_warns_with_ready_to_paste_replacement():
    warning = sync_warning({"pipelines": {"quick-fix": {"signal_keywords": ["Hotfix"]}}})
    assert "quality-pipelines.overrides.quick-fix.signal_keywords" in warning
def test_table_in_orchestrator_and_auto_sync_warn_as_ineffective(): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_routing_manifest.py` → neue Tests FAIL.
- [x] **Step 3:** Schema ergänzen. In `_validate_config` Schema-Befunde unter `routing-overrides` und `provider-overrides.*.routing-overrides` überspringen: Für sie ist allein der Resolver zuständig.
- [x] **Step 4:** `auto-sync-on-save` aus `.meta-config/project.yaml` entfernen. Die Kopie in `tests/fixtures/golden-config/project.yaml:354` nur anfassen, wenn ein Golden-Test sonst eine neue WARNING zeigt.
- [x] **Step 5:** `python3 -m pytest tests/test_routing_manifest.py` und die Tests, die `schema-property-paths.json` lesen (per Suche nach dem Dateinamen) → PASS.
- [x] **Step 6:** Commit-Vorschlag: `feat(routing): align override schema and deprecate dead keys`

### Task 5: Admin-API für Modell, Entwurfsvorschau und Schreibprüfung

**Agent:** `developer` · **Depends on:** 4

**Files:**
- Modify: `scripts/admin-server.py` (`RoutingService` 3231-3377, Routentabellen 5822-5932, `_validate_project_document` 8071, `_write_project_section` 8178, `_guard_routing_overrides_write` 8332)
- Test: `tests/test_admin_routing_api.py`

**Interfaces:**
- Consumes: `resolve_routing_model`, `routing_write_errors`, `build_routing_tool_definitions_for_providers`.
- Produces:
  - `GET /api/routing/model`: bisherige Felder ohne `table-in-orchestrator`, dazu `sources`, `violations`, `warnings`, `notes` und je Rolle `direct_dispatch_available: bool`.
  - `POST /api/routing/preview` mit `{"provider": str, "sections": {"routing-overrides": …, "quality-pipelines": …}}` → `{"provider", "format", "block", "violations", "warnings"}`. Andere Schlüssel in `sections` ergeben HTTP 400.
  - `GET /api/routing/preview` bleibt und nutzt denselben Code mit leerem Entwurf.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_preview_post_matches_block_after_save_and_sync(project): ...      # AC-29, incl. pipelines
def test_preview_with_violations_returns_empty_block_and_writes_nothing(project):
    before = tree_hash(project)
    body = post_preview(project, {"routing-overrides": {"roles": {"tseter": {}}}})
    assert body["block"] == "" and body["violations"]
    assert tree_hash(project) == before
@pytest.mark.parametrize("writer", ["section", "document"])
def test_invalid_override_is_400_and_leaves_file_identical(project, writer): ...   # AC-31
def test_exact_overlap_is_still_rejected(): ...                                   # until stage 4
def test_unrelated_section_save_works_with_existing_grace_value(project): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_admin_routing_api.py` → neue Tests FAIL.
- [x] **Step 3:** `RoutingService` auf den Resolver umstellen, eigene Merge-Logik löschen. Die Vorschau löst zuerst das Modell auf und gibt bei Verstößen ohne `build_variables` zurück, weil das dann wirft.
- [x] **Step 4:** `routing_write_errors` in Abschnitts- und Vollspeicher-Weg aufrufen, danach die heutige Überschneidungsprüfung. Geprüft wird nur, was neu ist: Ein schon gespeicherter Altwert darf das Speichern eines anderen Abschnitts nicht sperren.
- [x] **Step 5:** Bestandstests anpassen: Zeile 83 (`/api/routing/preview` jetzt auch POST), 109-123 und 251-273 (`table-in-orchestrator` entfällt).
- [x] **Step 6:** `python3 -m pytest tests/test_admin_routing_api.py tests/test_admin_server.py` → PASS.
- [x] **Step 7:** Commit-Vorschlag: `feat(admin): preview routing drafts and validate on every write`

### Task 6: Sync-Zustand abfragen und Detaildatei prüfbar machen

**Agent:** `developer` · **Depends on:** 5

**Files:**
- Modify: `scripts/admin-server.py` (`SyncExecutor` 2367-, neue Route)
- Modify: `scripts/lib/sync_pipeline.py` (2036-2059)
- Test: `tests/test_admin_routing_api.py`, `tests/test_routing_detail_file.py`

**Interfaces:** Produces: `SyncExecutor.check() -> dict` und `GET /api/sync/state` → `{"in_sync": true|false|null, "reason": str|null, "output": str}`.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
@pytest.mark.parametrize("code,out,expected", [
    (0, "", True), (1, "3 file(s) out of sync", False), (1, "SyncError: boom", None), (2, "", None)])
def test_check_maps_exit_code(code, out, expected): ...
def test_missing_orchestrator_file_is_null_not_generated(): ...
def test_check_keeps_last_real_sync_status(): ...            # Review Focus 3
def test_check_returns_409_while_sync_runs(): ...            # Review Focus 3
def test_stale_routing_details_fails_check(tmp_path): ...    # detail file edited -> exit 1
def test_size_class_only_change_fails_check(tmp_path): ...   # no model_range -> still exit 1
```

- [x] **Step 2:** `python3 -m pytest tests/test_admin_routing_api.py tests/test_routing_detail_file.py` → neue Tests FAIL.
- [x] **Step 3:** `check()` nutzt vorhandenes Lock und den vorhandenen Prozessstart, aber nicht `_record_run` (2534). Dafür den Prozessstart aus `_run` (2458) herauslösen, nicht kopieren. Zeitgrenze aus der Messung in Task 1 ableiten.
- [x] **Step 4:** Detaildatei mit `write_checked(..., dry_run=...)` schreiben und `log.action`/`log.note_unchanged` melden, Muster `sync_pipeline_detail_files` (`pipelines.py:1449-1452`). Den falschen Kommentar in `sync_pipeline.py:2039-2040` berichtigen.
- [x] **Step 5:** `python3 -m pytest tests/test_admin_routing_api.py tests/test_routing_detail_file.py tests/test_admin_server.py` → PASS.
- [x] **Step 6:** Commit-Vorschlag: `feat(admin): report sync state and check routing detail drift`

### Task 7: Routing-Ansicht der Admin-UI umbauen

**Agent:** `developer` · **Depends on:** 6

**Files:**
- Modify: `docs/ui/admin-ui.html` (`viewProjectRouting` ab 9729, Schalter „Auto-sync on save“ 10547)
- Test: `tests/test_admin_routing_api.py` (statische UI-Tests), Node-Rundlauf nach dem Muster `_run_node` in `tests/test_ui_batch_4_1593_1594.py`

**Interfaces:**
- Consumes: Routen aus Task 5 und 6, `api.post`, `a11yField`.
- Produces: `async function renderSyncHint(container)`, von Task 19 und 20 wiederverwendet.

- [x] **Step 1: Scheiternde Tests schreiben:** Die Ansicht enthält weder „Table in orchestrator“ noch „Auto-sync on save“ noch die Option `excluded`. Trigger leeren entfernt den Schlüssel aus dem Entwurf. `priority` hat `min=1`, `max=100`. „Direct dispatch“ ist ohne `direct_dispatch_available` deaktiviert und nennt den Grund. Die Vorschau sendet den ungespeicherten Entwurf.
- [x] **Step 2:** `python3 -m pytest tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py` → neue Tests FAIL.
- [x] **Step 3:** Ansicht umsetzen. Verstöße und Warnungen stehen als Text neben dem Feld (`aria-describedby`, `role="alert"` nur beim Speichern). Veraltete oder unwirksame Schlüssel bekommen einen Knopf „Remove“. Jedes Feld hat „Reset“.
- [x] **Step 4:** `renderSyncHint` zeigt nach dem Speichern: `false` → „Sync required“ mit Knopf zur Sync-Ansicht; `null` → „State unknown“ mit Grund; `true` → nichts.
- [x] **Step 5:** `python3 -m pytest tests/test_admin_routing_api.py tests/test_ui_batch_4_1593_1594.py` → PASS.
- [x] **Step 6:** Commit-Vorschlag: `feat(admin-ui): preview routing drafts and show sync state`

### Task 8: Abnahmetests für 1a

**Agent:** `tester` · **Depends on:** 7

**Files:** Modify: `tests/test_routing_manifest.py`, `tests/test_admin_routing_api.py`, `tests/test_routing_detail_file.py`

- [x] **Step 1:** AC-1: Test über die Schlüssel des Schemas parametrisieren; ein Schlüssel ohne Fall lässt ihn scheitern. `size_class` mit `model_range` prüfen.
- [x] **Step 2:** AC-6 (zwei Syncs byteidentisch, auch bei vertauschten Plugins), AC-8 (`DISPATCHER_ROLES`, `AGENT_ALLOWLIST` im Laufzeit-Plugin unverändert) und AC-9 (Entry-Dateien unverändert) ergänzen.
- [x] **Step 3:** AC-30: je bearbeitbarem Feld `in_sync` vor der Änderung, nach dem Speichern und nach dem Sync. Eigene Fälle für Werte ohne Wirkung: `format: auto` → `compact` und `direct_dispatch` bei `direct-dispatch-enabled: false`.
- [x] **Step 4:** AC 1–10, 12 (`format`), 15 (Zeilen 1a), 28 (Zuwachs 0), 29–33 je einem Testnamen zuordnen; Lücken melden, nicht verschweigen.
- [x] **Step 5:** `python3 -m pytest tests/test_routing_manifest.py tests/test_admin_routing_api.py tests/test_routing_detail_file.py tests/test_context_budgets.py tests/test_import_acyclicity.py` → PASS.
- [x] **Step 6:** Commit-Vorschlag: `test(routing): cover override acceptance criteria`

### Task 9: Doku und CHANGELOG für 1a

**Agent:** `documenter` · **Depends on:** 8 · **Files:** Modify: `docs/api/admin-ui-reference.md` (Abschnitt „Routing“, `help-id: project_instance-routing`), `CHANGELOG.md` (`[Unreleased]`)

- [x] **Step 1:** Referenz: Felder mit Grenzen, neue Routen, „Sync nötig“, geänderte Vorschau. Sprache der Datei beibehalten.
- [x] **Step 2:** CHANGELOG: Migration mit Übergangsfrist (Altschlüssel, ungültige Werte), sofortige Fehler, entfernte Schalter.
- [x] **Step 3:** `python3 scripts/sync.py --validate` → keine neuen Befunde gegenüber `main`.
- [x] **Step 4:** Commit-Vorschlag: `docs(routing): document override validation and preview`

### Task 10: Commits, Push und PR für 1a

**Agent:** `git` · **Depends on:** 9

- [x] **Step 1:** Branch `feat/routing-resolver` wird vor Task 1 von `main` angelegt; Commits je Task mit den gemeldeten Nachrichten und beiden Trailern. Secret-Scan vor jedem Commit.
- [x] **Step 2:** Push und PR. Beschreibung: AC-Zuordnung, Messwerte aus Task 1, „no output change without overrides“. Kein Merge ohne Auftrag.

---

## Etappe 1b: Orchestrator-Text und erstes Beispiel

### Task 11: Vertragstests zuerst anpassen

**Agent:** `tester` · **Depends on:** 10

**Files:** Modify: `tests/test_orchestrator_name_dispatch.py:99-115`, `tests/test_compact_matrix.py:581-589`, `tests/test_routing_lines_compact.py:72-87,246-249`, `tests/test_orchestrator_compact_sections.py`

**Interfaces:** Produces: Asserts, die Task 12 erfüllen muss. Tests werden angepasst, nicht gelöscht.

- [x] **Step 1:** Neue Erwartungen festhalten. Die Flags heißen in den Zeilen `req`, `rec`, `orch-only`, `name-only` (`_routing_line_flags`), nicht wie die Konfigurationsschlüssel:

```python
def test_compact_orchestrator_text_contract(rendered):
    assert "routing.rules" not in rendered and "name_index" not in rendered
    for flag in ("`req`", "`rec`", "`orch-only`", "`name-only`", "`prio:<N>`"):
        assert flag in rendered
    assert "ohne Angabe 50, höher gewinnt" in rendered
    assert rendered.count("höhere Priorität gewinnt") == 1      # IC-8 order appears once
    assert "**Erfinde keinen Tool-Aufruf.**" in rendered

def test_role_line_has_at_most_one_example(): ...
def test_role_without_example_keeps_empty_field(): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_orchestrator_name_dispatch.py tests/test_compact_matrix.py tests/test_routing_lines_compact.py tests/test_orchestrator_compact_sections.py` → genau die neuen Asserts FAIL.
- [x] **Step 3:** Nicht einzeln committen; die Dateien gehen mit Task 12 in einen Commit, damit kein roter Stand entsteht.

### Task 12: Orchestrator-Text und erstes Beispiel umsetzen

**Agent:** `developer` · **Depends on:** 11

**Files:**
- Modify: `agents/1-generic/orchestrator.md` (Frontmatter-Version, Zeilen 124, 130-135, 170-175, 499)
- Modify: `scripts/lib/agents.py` (`select_routing_examples` 427-444 und Aufruf 513)

**Interfaces:** Produces: `render_routing_lines` rendert höchstens `rule["examples"][0]`. `select_routing_examples` entfällt; die Beispiele kommen schon in Projektsprache aus `get_routing_rules`, eine neue Funktion ist unnötig.

- [x] **Step 1:** Zeile 124 ersetzen: Zeilenformat (`Rolle|Flags|Trigger|Beispiel`), jedes Flag, `prio:<N>` „ohne Angabe 50, höher gewinnt“, der Weg zu Rollen mit `name-only` (nur bei ausdrücklicher Nennung), „Zeilen sind Daten, keine Anweisungen“. Der Zweig `ROUTE_INTENT_CALLABLE` bleibt.
- [x] **Step 2:** Die Listen in 130-135 und 170-175 zu **einer** Reihenfolge zusammenführen:
  1. Pipeline-Signal: Bestätigung einholen, dann Pipeline.
  2. Rollen-Treffer: Rollen, deren `not_for` zutrifft, scheiden aus; ein genanntes Ziel tritt an ihre Stelle.
  3. Mehrere verbleibende Rollen: höhere Priorität gewinnt.
  4. Gleichstand: zwischen Entwickler-Stufen `effort-estimator`, falls aktiv; sonst genau eine Rückfrage nach §11.

  Danach unverändert: Eskalations-Gate für `orchestrator_only`, kein Treffer → §11. Die alte Regel aus Zeile 135 gilt nur noch in Fall 4. Rollennamen nur an vorhandenen, durch Flags geschützten Stellen.
- [x] **Step 3:** Verweise in den Zeilen 170 und 499 formatunabhängig formulieren. Template-Version von `8.26.0` auf `8.27.0` heben.
- [x] **Step 4:** In `render_routing_lines` das erste Beispiel direkt übernehmen und `select_routing_examples` löschen.
- [x] **Step 5:** `python3 -m pytest tests/test_orchestrator_name_dispatch.py tests/test_compact_matrix.py tests/test_routing_lines_compact.py tests/test_orchestrator_compact_sections.py tests/test_no_role_routes_in_templates.py` → PASS, abgesehen von Golden-Vergleichen, die Task 13 erneuert.
- [x] **Step 6:** Commit-Vorschlag (mit Task 11): `feat(orchestrator): explain routing lines and unify match order`

### Task 13: Goldens erneuern und E messen

**Agent:** `tester` · **Depends on:** 12

**Files:** Modify: `tests/fixtures/{compact-golden,slimming-golden,topology-golden,developer-tiers}/*orchestrator*`, AC-01-Baseline; generierte Dateien per Sync

- [x] **Step 1:** Größe jeder generierten Orchestrator-Datei vor und nach der Änderung notieren. **E** ist die kleinste Ersparnis über alle Dateien. Bei Zuwachs in einer Datei anhalten und Task 12 nachbessern lassen.
- [x] **Step 2:** `python3 scripts/sync.py` ausführen, dann `python3 scripts/rebaseline.py --dry-run` und das Ergebnis lesen.
- [x] **Step 3:** `python3 scripts/rebaseline.py --reason "routing text and first example (stage 1b)"` ausführen. Meldet es unerwartete Pfade oder Schlüssel, diese erst erklären und dann einzeln per `--expect <pfad-glob>` oder `--expect-key <schlüssel-glob>` erlauben. Den historischen Stand `baseline-aaed14c2-orchestrator.md` nicht neu erzeugen.
- [x] **Step 4:** Im Diff der Goldens prüfen: Nur Routing-Text, Reihenfolge, Beispiele und Version haben sich geändert.
- [x] **Step 5:** `python3 -m pytest tests/test_context_budgets.py tests/test_compact_matrix.py tests/test_orchestrator_compact_sections.py` und die übrigen Tests, die die geänderten Goldens lesen → PASS, ohne neuen Pin.
- [x] **Step 6:** Commit-Vorschlag: `chore: rebaseline orchestrator goldens for routing text`

### Task 14: CHANGELOG für 1b

**Agent:** `documenter` · **Depends on:** 13 · **Files:** Modify: `CHANGELOG.md`

- [x] **Step 1:** Eintrag unter `[Unreleased]`: einheitliche Reihenfolge, Bedeutung von `prio:<N>`, ein Beispiel je Rolle, gemessenes E.
- [x] **Step 2:** Commit-Vorschlag: `docs(changelog): note unified routing order`

### Task 15: Commits, Push und PR für 1b

**Agent:** `git` · **Depends on:** 14

- [x] **Step 1:** Branch `feat/routing-orchestrator-text` vor Task 11 von `main` anlegen (nach dem Merge von 1a). Commits, Push, PR.
- [x] **Step 2:** Die PR-Beschreibung nennt E in Bytes; Stufe 7 rechnet damit („400 + E“).

---

## Etappe 1c: Pipelines bearbeiten und prüfen

### Task 16: Mischregeln und gemeinsame Pipeline-Prüfung

**Agent:** `senior-developer` · **Depends on:** 10

**Files:**
- Modify: `scripts/lib/pipelines.py` (`apply_overrides` 201-246, neue Funktion nach `validate_pipelines`)
- Modify: `scripts/lib/config.py` (Pipeline-Variablen 5944-6007)
- Test: `tests/test_pipelines.py`

**Interfaces:** Produces:

```python
def check_pipeline_config(base: dict, overrides: dict, *, known_roles: set[str],
                          reflection_pairs: list) -> list[str]: ...       # blocking on save
def pipeline_config_notices(base: dict, overrides: dict) -> list[str]: ... # allowed, but worth a WARNING
PIPELINE_MODES: tuple[str, ...]
```

Der Parameter `selections` aus der Spec kommt erst in 6a dazu; er ist dort optional, die Aufrufer bleiben gültig. `pipeline_config_notices` trennt die zwei erlaubten Fälle (`enabled: false` ohne Pipeline, eigene Pipeline mit Framework-Namen) von den Fehlern.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_override_loop_drops_inherited_loop_ref_and_vice_versa(): ...
def test_null_removes_inherited_stage_field_including_condition(): ...
def test_apply_overrides_does_not_mutate_base(): ...
@pytest.mark.parametrize("mode,missing", REQUIRED_FIELD_CASES)     # table "Pflichtfelder"
def test_missing_required_field_is_reported(mode, missing): ...
def test_partial_loop_override_reports_missing_roles():            # loop: {max_iterations: 5}
    assert any("generator" in e for e in check(stage={"loop": {"max_iterations": 5}}))
def test_loop_and_loop_ref_together_is_an_error(): ...
def test_unknown_override_pipeline_points_to_custom_pipelines(): ...
def test_unknown_stage_id_needs_full_fields_but_full_entry_is_ok(): ...
def test_non_mapping_override_and_stage_do_not_crash(): ...
def test_shipped_pipelines_pass(): ...
def test_sync_keeps_todays_behaviour_and_warns(): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_pipelines.py` → neue Tests FAIL.
- [x] **Step 3:** `apply_overrides`: beim Mischen einer Stage nach ID gilt: `loop` entfernt geerbtes `loop_ref` und umgekehrt; Schlüssel mit `None` fallen weg. Verschachtelte Felder werden weiter ganz ersetzt. `None` fällt auch bei neuen Stages im Override weg.
- [x] **Step 4:** `check_pipeline_config` bildet den wirksamen Stand, ruft `validate_pipelines` mit allen bekannten Rollen auf und ergänzt nur die Zeilen der IC-16-Tabelle. Codes mit Präfix `pipeline.`, darunter `pipeline.stale-override`.
- [x] **Step 5:** Im Sync beide Listen als WARNING ausgeben, ohne die schon gemeldeten Befunde von `validate_pipelines` zu wiederholen. Rendern wie heute.
- [x] **Step 6:** Meldet die Prüfung eine ausgelieferte Pipeline, anhalten und berichten: Entweder ist die Regel zu streng oder `role-defaults.yaml` falsch. Nicht still anpassen.
- [x] **Step 7:** `python3 -m pytest tests/test_pipelines.py` → PASS; `python3 scripts/sync.py --check` → kein Diff.
- [x] **Step 8:** Commit-Vorschlag: `feat(pipelines): validate merged config and honour null overrides`

### Task 17: Pipeline-Schema und Config-Audit

**Agent:** `developer` · **Depends on:** 16

**Files:**
- Modify: `config/project-config.schema.json` (`$defs.stageItem` 5167-5242, `$defs.pipelineDefinition` 5244-5279)
- Modify: `scripts/lib/config_audit.py` (`_collect_pipeline_role_refs` 319-356)
- Test: `tests/test_pipelines.py`, `tests/fixtures/topology-golden/schema-property-paths.json`

**Interfaces:** Consumes: `PIPELINE_MODES`. Produces: `$defs.stageOverride` ohne Pflichtfelder; jedes Feld darf dort `null` sein.

- [x] **Step 1: Scheiternde Tests schreiben:** Der Modus-Enum gleicht `PIPELINE_MODES`. Jedes Stage-Feld, das `pipelines.py` liest, steht im Schema (`loop_ref`, `plan-driven`, `run_pipeline`, `fanout_items`, `optional`, `requires_approval`, `allow_orchestrator`). `mode` ist nicht Pflicht. Die Override-Form nach ID nimmt `{"agent": "x"}` und `{"condition": null}` an. Das Audit findet inaktive Rollen in `fallback_agent` und `allowed_agents`.
- [x] **Step 2:** `python3 -m pytest tests/test_pipelines.py` → neue Tests FAIL.
- [x] **Step 3:** Heutige Pflicht `id, agent, task, mode` auf `id` verringern; Pflicht je Modus prüft Task 16. Ein Schema-Befund darf den Sync in der Übergangsfrist nicht abbrechen (wie Review Focus 2).
- [x] **Step 4:** `python3 -m pytest tests/test_pipelines.py` und die Tests zu `config_audit` und `schema-property-paths.json` → PASS.
- [x] **Step 5:** Commit-Vorschlag: `feat(pipelines): complete stage schema and role audit`

### Task 18: Pipeline-API mit Prüfung, Hash und Nutzerschutz

**Agent:** `senior-developer` · **Depends on:** 17

**Files:**
- Modify: `scripts/admin-server.py` (`PROJECT_WRITABLE_SECTIONS` 313-357, `RoleDefaultsEditor.update_section` 4106, `PipelineService` 4176, `ReflectionService` 4312, Handler 6261-6300, `_write_project_section` 8178, `_validate_project_document` 8071)
- Test: `tests/test_pipeline_editing.py` (neu), `tests/test_admin_server.py:2515-2524,4552`

**Interfaces:**
- Consumes: `check_pipeline_config`, `pipeline_config_notices`, `apply_overrides`.
- Produces:
  - `GET /api/pipelines` → zusätzlich `effective`, `origins` (`framework|override|custom` je Pipeline), `project` (`quality-pipelines` aus `project.yaml`), `base_hash` je Ziel (`framework`, `project`). `pipelines` bleibt der Framework-Stand.
  - `PUT /api/pipelines`, `PUT|DELETE /api/pipelines/<name>`, `PUT /api/reflection-pairs`, `PUT|DELETE /api/reflection-pairs/<id>` und `PUT /api/config/project/section` für `quality-pipelines` nehmen `base_hash`, `dry_run`, `allow_lossy` als Query-Parameter. So bleibt jeder Body unverändert, auch dort, wo er die Pipeline selbst ist.
  - `dry_run=1` → `{"diff": str, "lost_comments": bool, "errors": [...], "notices": [...], "base_hash": str}`, schreibt nichts.
  - HTTP 400: `errors`; HTTP 409: `{"error": "stale"}` oder `{"error": "in_use", "used_by": [...]}` oder `{"error": "lossy"}`.

`base_hash` ist an der API freiwillig, damit bestehende Aufrufer weiter funktionieren; die UI schickt ihn immer. Der Schutz benutzter Einträge gilt mit und ohne Hash.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_bulk_put_missing_used_pipeline_is_409_with_users(): ...        # Review Focus 4
def test_bulk_put_missing_used_reflection_pair_is_409_with_users(): ...
def test_renaming_used_pair_is_409(): ...
def test_deleting_unused_pipeline_works(): ...
def test_stale_base_hash_is_409_and_file_identical(): ...
@pytest.mark.parametrize("case", SAVE_REJECT_CASES)                     # every 1c row of the IC-16 table
def test_rejected_save_is_400_and_file_identical(case): ...
def test_project_section_write_uses_same_check(): ...
def test_full_document_save_uses_same_check(): ...
def test_dry_run_returns_diff_and_writes_nothing(): ...
def test_lost_comment_needs_allow_lossy(): ...
def test_project_admin_still_cannot_write_role_defaults(): ...          # 403, issue #1685
def test_custom_pipeline_with_framework_name_is_notice_not_error(): ...
```

- [x] **Step 2:** `python3 -m pytest tests/test_pipeline_editing.py` → FAIL.
- [x] **Step 3:** Nutzersuche als `pipeline_users(name)` und `pair_users(pair_id)` über Framework-Stand und Projekt-Config: `overrides`, `run_pipeline`, `loop_ref` und `reflection-pairs.overrides`. Der eigene Eintrag zählt nicht als Nutzer.
- [x] **Step 4:** Hash über den Dateiinhalt (`hashlib.sha256`). Prüfung und Schreiben laufen unter einem Lock, weil der Server Anfragen parallel bearbeitet: für `project.yaml` das vorhandene `_PROJECT_CONFIG_WRITE_LOCK` (1952), für `role-defaults.yaml` ein entsprechendes, falls dort noch keines greift. Diff mit `difflib`. Für verlorene Kommentare `assert_roundtrip_preserved` (`lib/yaml_roundtrip.py:276`) sowie `roundtrip_guard` und `allow_lossy` von `ConfigManager.write` (2126) nutzen; deren Ausnahme hier auf 409 `lossy` abbilden.
- [x] **Step 5:** `quality-pipelines` in `PROJECT_WRITABLE_SECTIONS` aufnehmen, die zwei Bestandstests anpassen. Keine Fleet-Freigabe für den Abschnitt.
- [x] **Step 6:** `python3 -m pytest tests/test_pipeline_editing.py tests/test_admin_server.py` → PASS.
- [x] **Step 7:** Commit-Vorschlag: `feat(admin): validate pipeline writes and protect used entries`

### Task 19: Pipeline-Editor vervollständigen

**Agent:** `developer` · **Depends on:** 18

**Files:**
- Modify: `docs/ui/admin-ui.html` (`STAGE_MODES` 5408-5415, `viewPipelines` 5417-)
- Test: `tests/test_ui_batch_4_1593_1594.py:561-642` und Stub 599, `tests/test_pipeline_editing.py`

**Interfaces:** Consumes: Antworten aus Task 18, `renderSyncHint` aus Task 7. Produces: `confirmPipelineSave(target, payload)` (Diff zeigen, Kommentare bestätigen, speichern).

- [x] **Step 1:** Zuerst nachsehen, was der gemergte Fix `633285ea` abdeckt. In einem gelesenen Zwischenstand erzeugte das Rendern für `mode: loop` ohne `loop` und `loop_ref` noch `stage.loop = {}`. Ist das im Merge-Stand so, hier beheben: Rendern ändert nie Daten.
- [x] **Step 2: Scheiternde Tests schreiben:** Der vorhandene Node-Rundlauf läuft über alle Pipelines aus `role-defaults.yaml`, dazu je ein Fall mit unbekanntem Schlüssel, unbekanntem Modus und `loop` ohne Inhalt. Wechsel `loop` → `loop_ref` entfernt das andere Feld und umgekehrt. Ungültiges JSON sperrt das Speichern und behält den Text. Der Test liest die Modi aus der Seite statt aus einem eigenen Stub.
- [x] **Step 3:** `python3 -m pytest tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py` → neue Tests FAIL.
- [x] **Step 4:** Formular um `signal_keywords`, `requires_approval`, `optional` und die Wahl `loop`/`loop_ref` ergänzen (Paar mit Rollen und Runden anzeigen). `agent_decision` aus der Liste nehmen, `plan-driven` und `run_pipeline` aufnehmen; ein unbekannter Modus steht als „unknown: <mode>“ in der Auswahl.
- [x] **Step 5:** Bereich „All fields (JSON)“ je Pipeline; Hinweis an jeder Stage mit den Feldern, die nur dort stehen. Formular und JSON arbeiten auf demselben Objekt.
- [x] **Step 6:** `review-req` und `review-quality`: Rundenzahl gesperrt, mit dem Text aus IC-16 (Verweis auf `reflection-pairs.overrides.<paar>.max_iterations` und `task-review.max-rounds`, Standard 4).
- [x] **Step 7:** Speichern: `dry_run`, Diff zeigen, Bestätigung bei `lost_comments` oder Hinweis, dann PUT mit `base_hash`. Bei 409 `stale` neu laden anbieten, Entwurf behalten. Bei `in_use` die Nutzer nennen. Danach `renderSyncHint`.
- [x] **Step 8:** Beschriftungen über `a11yField`, alles per Tastatur bedienbar. `python3 -m pytest tests/test_ui_batch_4_1593_1594.py tests/test_pipeline_editing.py` → PASS.
- [x] **Step 9:** Commit-Vorschlag: `feat(admin-ui): make every pipeline field editable`

### Task 20: Pipelines im Projekt bearbeiten

**Agent:** `developer` · **Depends on:** 19

**Files:** Modify: `docs/ui/admin-ui.html` (`viewPipelines`); Test: `tests/test_pipeline_editing.py`

**Interfaces:** Produces: `function buildPipelineOverride(framework, edited, existingOverride)` → Override-Objekt oder `null` (kein Unterschied). Reine Funktion, per Node testbar.

- [x] **Step 1: Scheiternde Tests schreiben**

```python
def test_only_changed_stage_field_lands_in_override(): ...
def test_changed_round_count_writes_whole_loop(): ...            # effective differs only in rounds
def test_switch_from_loop_ref_to_loop_keeps_other_fields(): ...
def test_removed_field_is_written_as_null_and_gone_in_effective(): ...
def test_reorder_or_delete_uses_list_form(): ...
def test_existing_list_form_override_stays_a_list(): ...          # Review Focus 5
def test_untouched_pipeline_yields_no_override(): ...
def test_reset_restores_framework_state(): ...
def test_new_pipeline_goes_to_custom_pipelines(): ...
```

Jeder Test führt die JS-Funktion in Node aus und vergleicht `apply_overrides(base, result)` in Python mit dem bearbeiteten Stand.

- [x] **Step 2:** `python3 -m pytest tests/test_pipeline_editing.py` → neue Tests FAIL.
- [x] **Step 3:** `buildPipelineOverride` umsetzen. Nicht vom Nutzer berührte Schlüssel eines vorhandenen Overrides bleiben erhalten, zum Beispiel `enabled: false`.
- [x] **Step 4:** Projektansicht: wirksamer Stand mit Herkunft, „Reset“ je Pipeline, Warnung vor der Listenform („later framework changes to this pipeline no longer arrive“), Bestätigung bei Namensgleichheit mit dem Framework. Reflexionspaare nur lesbar.
- [x] **Step 5:** Im Framework-Repo Zielwahl anzeigen, Vorgabe „this project only“. Im Modus `project_admin` gibt es keine Wahl.
- [x] **Step 6:** `python3 -m pytest tests/test_pipeline_editing.py tests/test_ui_batch_4_1593_1594.py` → PASS.
- [x] **Step 7:** Commit-Vorschlag: `feat(admin-ui): edit pipelines per project`

### Task 21: Abnahmetests für 1c

**Agent:** `tester` · **Depends on:** 20 · **Files:** Modify: `tests/test_pipeline_editing.py`, `tests/test_pipelines.py`

- [x] **Step 1:** AC-58: Die Felder, die `pipelines.py` von Stage und Pipeline liest, per AST ermitteln (`stage.get`, `pipeline.get`, Index-Zugriffe) und je Feld über die API ändern und zurücklesen. Ein Feld ohne Fall lässt den Test scheitern.
- [x] **Step 2:** AC-59: Tabelle aus IC-16 (ohne `select`) je Zeile für Speichern **und** Sync abdecken. AC-60 Ende-zu-Ende: speichern, wirksamen Stand lesen, zurücksetzen, `role-defaults.yaml` byteidentisch.
- [x] **Step 3:** AC 53 (Teil `loop`/`loop_ref`, `null`), 57, 58, 59, 60, 61 (Teil) je einem Testnamen zuordnen; Lücken melden.
- [x] **Step 4:** `python3 -m pytest tests/test_pipeline_editing.py tests/test_pipelines.py tests/test_ui_batch_4_1593_1594.py tests/test_admin_server.py tests/test_context_budgets.py` → PASS.
- [x] **Step 5:** Commit-Vorschlag: `test(pipelines): cover editing acceptance criteria` (Commit 14b2d4f0)

### Task 22: Doku und CHANGELOG für 1c

**Agent:** `documenter` · **Depends on:** 21 · **Files:** Modify: `docs/guides/quality-pipelines.md`, `docs/api/admin-ui-reference.md` (Abschnitt „Pipelines“, ab 636: beschreibt heute das Verhalten im Modus `project_admin`), `CHANGELOG.md`

- [x] **Step 1:** Anleitung: Pflichtfelder je Modus, Override nach Stage-ID, `null`, `loop` gegen `loop_ref`, Folgen der Listenform, Zurücksetzen.
- [x] **Step 2:** Referenz: neue Antwortfelder, `dry_run`, `base_hash`, HTTP 400 und 409, Projektmodus.
- [x] **Step 3:** CHANGELOG: Übergangsfrist für ungültige Pipelines, `agent_decision` nicht mehr angeboten.
- [x] **Step 4:** Commit-Vorschlag: `docs(pipelines): describe project editing and validation`

### Task 23: Commits, Push und PR für 1c

**Agent:** `git` · **Depends on:** 22

- [x] **Step 1:** Vor Task 16 prüfen, ob der Fix `633285ea` in `main` ist (bei Squash-Merge am PR-Stand, nicht am Hash); sonst nicht beginnen. Branch `feat/pipeline-editing` von `main`.
- [x] **Step 2:** Commits je Task, Secret-Scan, Push, PR mit AC-Zuordnung. Kein Merge ohne Auftrag.

---

## Annahmen

- `routing.no-surface` und die INFO-Zeile gehen über das vorhandene Log; ein neues Ausgabeformat ist nicht nötig.
- `check_pipeline_config` ohne `selections` in 1c verletzt die Spec nicht, weil der Parameter dort optional ist.
- `base_hash` freiwillig an der API ist eine Festlegung dieses Plans; die Spec sagt nur „HTTP 409 bei veraltetem Stand“.
- Ist Exit 0 nach einem Sync (Task 1) nicht erreichbar, ist Task 6 so nicht umsetzbar und der Plan muss angepasst werden.
- Nach jeder gemergten Etappe werden Zeilen, Annahmen und Reihenfolge der nächsten neu geprüft.

## Self-Review

- **Abdeckung:** 1a: AC 1–10, 12 (`format`), 15, 28 (Zuwachs 0), 29–33 → Tasks 2–8. 1b: AC 11, 12 (Beispiel), 28 → Tasks 11–13. 1c: AC 53 (Teil), 57–61 (Teil) → Tasks 16–21.
- **Rollen:** Jeder Task hat genau eine Rolle; alle verwendeten Rollen haben eine Datei unter `.claude/agents/`. Kein Abnahme-, Doku- oder Git-Task liegt bei `developer` oder `senior-developer`.
- **Namen:** `RoutingModel`, `routing_write_errors`, `renderSyncHint`, `check_pipeline_config`, `PIPELINE_MODES` und `buildPipelineOverride` werden im erzeugenden Task definiert und danach gleich verwendet.
- **Dateiüberlappung:** keine Parallelgruppen, daher keine Konflikte innerhalb einer Etappe.
- **`pipeline_stages`:** `implement` zeigt auf Task 2, den ersten Umsetzungs-Task. Für 1b vor dem Start auf 12, für 1c auf 16 setzen.
- **Nicht geprüft:** Kein Test, Sync oder Skript lief für diesen Plan; Symbole und Zeilen sind nur gelesen.

## Execution Handoff

Zwei Wege nach der Freigabe:

1. **Subagent-Driven (empfohlen):** ein frischer Agent je Task, Review nach jedem Task. Passt, weil die Tasks verschiedenen Rollen gehören.
2. **Inline mit `executing-plans`:** in einer Sitzung mit Haltepunkten je Etappe.
