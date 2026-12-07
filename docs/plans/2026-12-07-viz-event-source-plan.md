---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Step 1 (Task 1, Agent `developer`)
status: geplant
date: 2026-12-07
rev: 1
spec-id: SPEC-viz-event-source-2026-12-07
klasse: L / Bounded (2 PRs)
base-commit: 6111eac848ea9897edd3633c0ff8cc562d93c104
branches:
  - feat/viz-event-source-pr1
  - feat/viz-event-source-pr2
refs:
  - "#1479"
  - "#1272"
  - "#1267"
  - "#752"
  - "#1390"
---

# viz.event_source (#1479) Implementation Plan

> Status: geplant, Rev. 1. Spec `APPROVED` (Rev. 1.3, 2026-12-07).
> **Zwei PRs, sequenziell:** PR-1 (T1–T9: Config + Sync + Status-Artefakt),
> PR-2 (T10–T12: Dashboard + Doku) erst nach dem Merge von PR-1.
> Arbeit ausschließlich im Worktree `.tmp/worktrees/viz-source`.

**Goal:** Ein neuer Config-Key `viz.event_source` (`hook` | `mcp` | `none`, Default
`hook`) steuert, woher Viz-Events kommen: `hook` bleibt verhaltens-identisch zu
heute, `mcp` registriert keinen Hook und ist im Dashboard als *best-effort*
markiert, `none` schaltet Hook **und** Prompt-Block ab und ist im Sync-Log
explizit sichtbar. Die aufgelöste Quelle wird als deterministisches
Status-Artefakt `.meta-viz/viz-source.json` geschrieben und von `/api/state`
samt Badge und Leerzustands-Begründung im Dashboard angezeigt; ein ungültiger
Wert ist in `--validate`/`--check` ein harter Fehler (Exit 1).

**Architecture:** Der Key lebt im bestehenden `viz`-Block
(`config/project-config.schema.json:2796-2870`) und wird an genau zwei
Verzweigungspunkten ausgewertet: `scripts/lib/hooks.py` (Registrierung des
`viz-log`-Hooks, autoritativ für `viz-log`) und `scripts/lib/agent_sync.py`
(Prompt-Block-Gate). Die Auflösung passiert in `scripts/lib/viz.py` als *pure*
Funktion `resolve_event_source(...)`, die die Hook-Verfügbarkeit ausschließlich
aus übergebenen Provider-Mengen ableitet; persistiert wird über
`io.write_checked(...)` in der neuen Stage 11b von `cli_commands.py`
(`--check`-Guard). Der harte Fehlerpfad ist ein eigener Gate in
`scripts/sync.py` nach dem Muster von `_run_artifact_gate`. Das Dashboard liest
das Artefakt tolerant (`read_event_source`) und ändert nur Text und Badge, nie
die "leer oder nicht"-Entscheidung.

**Tech Stack:** Python 3.9 (`from __future__ import annotations`), Stdlib +
dokumentierte PyYAML-Ausnahme; JSON-Schema (Draft ohne externe Validierung);
pytest (`unittest`-Muster für WSGI-Tests, `pytest.importorskip` für Playwright);
POSIX-sh Hook; Vanilla-JS im Dashboard.

**Spec:** docs/specs/2026-12-07-viz-event-source-spec.md

## Trace-Anker

- `spec-id: SPEC-viz-event-source-2026-12-07`
  (`docs/specs/2026-12-07-viz-event-source-spec.md`, Rev. 1.3, `APPROVED`
  2026-12-07).
- Issue **#1479** (Teil 2 von **#1272**; Teil 1 =
  `SPEC-viz-origin-guard-2026-12-06`, gemerged).
- Acceptance-Criteria-Bereich: **AC-1479.1 .. AC-1479.16** (16 Kriterien).
- Abgrenzung: **#1267** (Writer-Vereinheitlichung) bleibt Nicht-Ziel; **#752**
  (fehlendes gitignoriertes Ziel ist kein Drift) und **#1390** (kein
  Zurückschreiben von Config-Keys) sind bindende Randbedingungen.

## Global Constraints

- **Keine fünfte Schreibstelle** an `.meta-viz/events.jsonl`. Die vier
  bestehenden Writer (`scripts/lib/viz.py:543`, `scripts/viz-logger.py`,
  `hooks/1-generic/lib/hook_gate_viz_log.py:45`, `scripts/admin-server.py:2158`)
  bleiben unberührt; sie werden nur als Baseline gezählt (AC-1479.14).
- **Kein `if provider == ...`** in irgendeiner berührten Datei. Verfügbarkeit
  kommt ausschließlich aus `provider_hooks_supported(...)` bzw. aus den
  übergebenen Provider-Mengen (AC-1479.15).
- **`--check`-Ausgabe bleibt bei gültiger Konfiguration byte-identisch**
  (IC-11/AC-19, `scripts/lib/sync_pipeline.py:1914-1916`): der Writer läuft
  hinter `if not getattr(ctx.args, "check", False):`, der Gate meldet nur bei
  ungültigem Wert.
- **Rebaseline ausschließlich** der zwei `viz-log.sh`-Einträge
  (`Claude/.claude/hooks/viz-log.sh:140`, `Gemini/.agents/hooks/viz-log.sh:629`)
  mit schriftlicher Begründung; **0** weitere Einträge dürfen sich bewegen.
- **Arbeitsort:** Worktree `.tmp/worktrees/viz-source`, nie der Haupt-Checkout;
  `PATH="$HOME/.local/bin:$PATH"`, `gh` liegt unter `~/.local/bin/gh`.
- **Artefakt-Erzeugung** nur bei `viz.enabled is true` **oder** bereits
  vorhandener Datei (D7); kein `.gitignore`-Change.
- **Schema-Default wird nicht materialisiert:** die Property ist optional mit
  `default` und wird nie in gerenderte `project.yaml` zurückgeschrieben
  (Präzedenz #1390/R3).
- **Anzeige-Regel:** Badge und Leerzustand lesen nur `configured`, `degraded`
  und `resolved` — niemals `effective` (Spec, Abschnitt Status-Artefakt).
- **Python 3.9-kompatibel**, nur Stdlib (PyYAML als dokumentierte Ausnahme);
  neue Module beginnen mit `from __future__ import annotations`.
- **Task-ID-Konvention:** Header-Form `### Task 1 (T1): Titel`. Der
  kanonische Parser (`TASK_HEADER_RE`,
  `scripts/lib/plan_identity.py:27-30`) akzeptiert nur `### Task 1`; ein
  `Depends on: T1` wird deshalb auf `task-1` normalisiert und bleibt damit
  graph-validierbar. Die Kurz-ID `T1` ist die Referenz in Prosa und Tabellen.
- Alle 12 Tasks sind **sequenziell** (ein Plan, ein Branches-Paar, keine
  Parallel-Gruppe) — Datei-Ownership ist trotzdem pro Task deklariert.
- **Commit-Split (Nachtrag Review):** Die 9 per-Task-Commits der Tasks 1–9
  wurden zu einem 3-Commit-Split des PR zusammengefasst (Deviation; Begründung:
  der fertige Baum lässt sich nicht reproduzierbar in Einzel-Commits
  zurückschneiden).
- **Eine Regel für `viz-log` (Rev. 1.5):** `viz_log_required(config)` in
  `scripts/lib/viz.py` ist die einzige Wahrheit für "ist `viz-log` erforderlich";
  `scripts/lib/consistency/hook_drift.py` (AC-1479.6b) MUSS denselben Helper
  konsumieren — keine zweite Ableitung, kein Provider-Name.

## File Structure

**PR-1 — Config + Sync + Status-Artefakt**

- Modify: `config/project-config.schema.json` — Property `viz.event_source`
  (`enum` + `default`) im `viz`-Objekt (T1).
- Modify: `scripts/lib/viz.py` — `EVENT_SOURCES`, `DEFAULT_EVENT_SOURCE`,
  `VIZ_SOURCE_FILENAME`, `parse_event_source`, `viz_log_required`,
  `validate_event_source`, `resolve_event_source`, `write_event_source`,
  `read_event_source` (T2–T4).
- Modify: `scripts/lib/hooks.py` — `viz_active` inkl. `event_source == "hook"`;
  autoritativer Auto-Enable-Zweig für `viz-log` (T5).
- Modify: `scripts/lib/consistency/hook_drift.py` — `should_be_active` uses
  `viz_log_required` (AC-1479.6b).
- Modify: `tests/test_hook_enablement_consistency.py` — regression cases for the
  explicit-enable-without-source configs (AC-1479.6b).
- Modify: `scripts/lib/agent_sync.py` — Prompt-Block-Gate zusätzlich
  `parse_event_source(...) != "none"` (T6).
- Modify: `scripts/lib/cli_commands.py` — Stage 11b ruft `write_event_source`
  nach `_sync_stage_gitignore(...)` (T7).
- Modify: `scripts/lib/sync_pipeline.py` — `sync_hooks(...)` erhält
  `emit_viz_source_warning=not args.check` (Review F2, Rev. 1.4).
- Modify: `scripts/sync.py` — `_run_viz_source_gate(ctx)` neben
  `_run_artifact_gate` (T8).
- Modify: `hooks/1-generic/viz-log.sh` — korrigierter Kopfkommentar (Q-A, T9).
- Modify: `tests/test_ac01_render_identity.py` — `_SKIP_RE`-Zeile für
  `.meta-viz/viz-source.json` (T9).
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — genau 2 rebaselinete
  Einträge (T9).
- Modify: `tests/test_orchestrator_topology_docs.py` — AC-26-Allow-List um
  `viz.event_source` (die Schemapfad-Sperre gilt für jede neue Property).
- Create: `tests/test_viz_event_source.py` — Schema-, Parse-, Resolve-,
  Write/Read-, Hook-, Stage- und Gate-Tests (T1–T8).

**PR-2 — Dashboard + Doku (erst nach Merge von PR-1)**

- Modify: `scripts/viz-report.py` — `source`-Block in `/api/state` (T10).
- Modify: `docs/ui/live-dashboard.html` — `#source-badge`, `#empty-reason`,
  Updates **vor** `if (!hasData) return;` (T11).
- Create: `tests/test_viz_source_state.py` — HTTP-Tests für den `source`-Block
  in `/api/state` über echtes Loopback (T10).
- Create: `tests/test_viz_source_dashboard.py` — statischer Markup-Test und
  DOM-Test mit gestubbtem `/api/state` (T11).
- Create: `tests/_viz_report_server.py` — Subprozess-Harness, der
  `scripts/viz-report.py` für Tests auf einem freien Loopback-Port startet
  (T10, T11).
- Modify: `docs/api/viz-api.md` — `source` im `/api/state`-Vertrag (T12).
- Modify: `docs/architecture/01-layer-model.md` — `event_source` +
  korrigierte Kopier-/Registrierungstabelle + Anker (T12).
- Modify: `docs/guides/features/hooks.md` — `event_source` als zusätzliche
  Bedingung (T12).
- Modify: `docs/api/admin-ui-reference.md` — nur Zeilenanker (T12).
- Modify: `docs/INDEX.md` — eine Zeile für die Spec (T12).

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | schema property `viz.event_source` | developer | — | Schema-Test liest Enum-Menge und Default exakt (AC-1479.1) |
| 2 | `parse_event_source` + `validate_event_source` | developer | T1 | Lenient-Parse-Fälle und WARN-only-Fall grün (AC-1479.2, AC-1479.13) |
| 3 | `resolve_event_source` (pure) | developer | T2 | 5-Zeilen-Tabelle plus `degraded`/`hook_deployed`-Assertions grün (AC-1479.8) |
| 4 | `write_event_source` + `read_event_source` | developer | T3 | Determinismus-, Dry-Run- und D7-Fälle grün (AC-1479.7) |
| 5 | `hooks.py`-Verzweigung | senior-developer | T2 | Registrierung folgt `event_source`, Widerspruchs-Warnung, Gegenprobe ohne Warnung (AC-1479.4, AC-1479.6) |
| 6 | `agent_sync.py`-Prompt-Gate | developer | T2 | `mcp` hat Block, `none` hat keinen Block und eine `log.note`-Zeile (AC-1479.5) |
| 7 | Stage 11b in `cli_commands.py` | developer | T4 | Datei entsteht im Sync, fehlt bei `--check`, Append-Scan zählt vier Writer (AC-1479.7, AC-1479.14) |
| 8 | `_run_viz_source_gate` in `sync.py` | developer | T2 | Exit 1 bei `http`, Exit 0 bei `mcp`, WARN-only bei `none`, Provider-Scan sauber (AC-1479.12, AC-1479.15) |
| 9 | `viz-log.sh`-Kopf + Rebaseline | developer | T5 | genau 2 Hash-Einträge bewegt, `hook_gate_viz_log.py` byte-identisch (AC-1479.3) |
| 10 | `source` in `/api/state` | developer | T9 | WSGI-Fälle `resolved` false/true und `degraded` true grün (AC-1479.9, AC-1479.15) |
| 11 | Dashboard-Badge und Leerzustand | frontend-component-engineer | T10 | statischer Reihenfolge-Test plus DOM-Test mit beiden `degraded`-Fällen (AC-1479.10, AC-1479.11) |
| 12 | Doku und Anker | technical-writer | T11 | alle sechs Doku-Stellen tragen `source`/`event_source`, Anker gezogen (AC-1479.16) |

---

### Task 1 (T1): Schema-Property `viz.event_source` (fail → pass)

**Files:**
- Create: `tests/test_viz_event_source.py` — `test_t1_schema_event_source_enum_and_default`
- Modify: `config/project-config.schema.json` — `viz.properties.event_source`

**Interfaces:** Produces: `config/project-config.schema.json` →
`properties.viz.properties.event_source` = `{"type": "string", "enum": ["hook","mcp","none"], "default": "hook"}` plus `description` (Wortlaut aus der Spec), direkt nach `properties.viz.properties.mode` (`:2805-2809`).
Consumes: nichts (reine Schemadaten); Test liest die Datei mit `json.load` und prüft `viz.viz_event_source` sowie ein Top-Level-`event_source` als **nicht** vorhanden.
**Depends on:** — (Startpunkt des Plans)

- [x] Step 1: `test_t1_schema_event_source_enum_and_default` schreiben: Schema laden, `enum` exakt `["hook","mcp","none"]`, `default == "hook"`, kein `viz.viz_event_source`, kein Top-Level-`event_source`; Lauf zeigt `KeyError`/`assert`-Fehler (fail).
- [x] Step 2: Property im `viz`-Objekt einfügen (Wortlaut aus Spec, Abschnitt "Geändert: `config/project-config.schema.json`"); `additionalProperties: false` (`:2868-2869`) bleibt unverändert.
- [x] Step 3: `python3 -m pytest tests/test_viz_event_source.py -q -k t1_schema` — grün; zusätzlich `python3 scripts/sync.py --validate-config-only` — Exit 0 (keine Schema-Warnung).
- [ ] Step 4: Commit `feat: add viz.event_source to the project config schema (#1479)`.

### Task 2 (T2): Lenient-Parse und harte Validierung

**Files:**
- Modify: `scripts/lib/viz.py` — `EVENT_SOURCES`, `DEFAULT_EVENT_SOURCE`, `parse_event_source`, `validate_event_source`
- Modify: `tests/test_viz_event_source.py` — `test_t2_parse_event_source_lenient`, `test_t2_validate_event_source_warn_only`

**Interfaces:** Produces: `scripts/lib/viz.py:EVENT_SOURCES` (`tuple[str, ...] = ("hook", "mcp", "none")`), `scripts/lib/viz.py:DEFAULT_EVENT_SOURCE` (`str = "hook"`), `scripts/lib/viz.py:parse_event_source(value: object, log: SyncLog | None = None) -> str`, `scripts/lib/viz.py:validate_event_source(config: dict) -> list[tuple[str, str]]`.
Consumes: `scripts/lib/log.py:SyncLog.warn` (bestehend) für die Lenient-Warnung; `config["viz"]` als `dict`.
**Depends on:** T1 (Schema-Property entscheidet, welchen Wert `parse_event_source` je sieht)

- [x] Step 1: `test_t2_parse_event_source_lenient` schreiben: `parse_event_source(None) == "hook"`, `parse_event_source("hook") == "hook"`, `parse_event_source("mcp") == "mcp"`, `parse_event_source("none") == "none"`; für `"http"`, `123`, `["hook"]` jeweils Rückgabe `"hook"` **und** mit `log` genau eine Warnung, deren Text `viz.event_source` enthält; kein `raise`. Lauf: `ImportError`/`AttributeError` (fail).
- [x] Step 2: `parse_event_source` implementieren (nicht-`str` oder unbekannter Wert ⇒ Warnung über `log` falls übergeben, Rückgabe Default; niemals `raise`).
- [x] Step 3: `test_t2_validate_event_source_warn_only` schreiben und `validate_event_source` implementieren: ERROR-Tuple, wenn `viz.event_source` vorhanden und nicht in `EVENT_SOURCES` (Meldung nennt Key, abgelehnten Wert und alle drei erlaubten Werte); WARNING-Tuple, wenn `event_source == "none"` bei `viz.enabled is True` und `mode in ("dynamic","full")`; leere Liste sonst.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t2_` — grün; Commit `feat: add event-source parse and validate helpers to lib/viz (#1479)`.

### Task 3 (T3): `resolve_event_source` — eine Wahrheit für `effective`

**Files:**
- Modify: `scripts/lib/viz.py` — `resolve_event_source`
- Modify: `tests/test_viz_event_source.py` — `test_t3_resolve_event_source_effective_table`

**Interfaces:** Produces: `scripts/lib/viz.py:resolve_event_source(config: dict, *, providers_with_hooks: Sequence[str], all_providers: Sequence[str], mcp_server_active: bool) -> dict` mit den Schlüsseln `schema_version`, `configured`, `effective`, `degraded`, `hook_deployed`, `reason`, `viz_enabled`, `viz_mode`, `hook_providers`, `hook_missing_providers`, `mcp_server_active`; keine I/O, keine Uhr.
Consumes: `scripts/lib/viz.py:parse_event_source` (T2); `config["viz"]` (`enabled`, `mode`, `event_source`).
**Depends on:** T2 (nutzt `parse_event_source` und `EVENT_SOURCES`)

- [x] Step 1: `test_t3_resolve_event_source_effective_table` als Tabellentest über die fünf Zeilen der `effective`-Ableitung schreiben (viz disabled ⇒ `none`/`viz-disabled`; `hook` + nicht-leer ⇒ `hook`; `hook` + leer ⇒ `mcp`/`degraded`; `mcp` ⇒ `mcp` ohne `degraded`; `none` ⇒ `none`), plus `hook_deployed`- und `hook_missing_providers`-Assertion; Lauf (fail).
- [x] Step 2: `resolve_event_source` implementieren — `hook_providers` = Schnitt von `providers_with_hooks` mit `all_providers`, `hook_missing_providers` = Differenz, `degraded` genau bei `configured == "hook"` und leerem `hook_providers`; `reason` aus der geschlossenen Menge.
- [x] Step 3: Zusatz-Assertions im selben Test: `mcp_server_active=False` bei `configured == "mcp"` setzt `reason: "mcp-server-inactive"`, lässt `degraded` aber `False`; Rückgabe ist JSON-serialisierbar (`json.dumps(payload)` ohne Fehler).
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t3_` — grün; Commit `feat: resolve effective viz event source from provider hooks (#1479)`.

### Task 4 (T4): Status-Artefakt schreiben und tolerant lesen

**Files:**
- Modify: `scripts/lib/viz.py` — `VIZ_SOURCE_FILENAME`, `write_event_source`, `read_event_source`
- Modify: `tests/test_viz_event_source.py` — `test_t4_write_event_source_deterministic_and_dry_run`, `test_t4_read_event_source_tolerant`

**Interfaces:** Produces: `scripts/lib/viz.py:VIZ_SOURCE_FILENAME` (`str = "viz-source.json"`), `scripts/lib/viz.py:write_event_source(project_root: Path, agent_meta_root: Path, config: dict, *, log: SyncLog, dry_run: bool, provider_config: dict, active_providers: Sequence[str]) -> dict | None`, `scripts/lib/viz.py:read_event_source(project_root: Path) -> dict | None`.
Consumes: `scripts/lib/io.py:write_checked` (Dry-Run-Overlay, Secret-Scan, #752-Regel), `scripts/lib/registry_query.py:resolve_active_mcp_servers` für `mcp_server_active`, `scripts/lib/providers.py:provider_hooks_supported` beim Aufrufer.
**Depends on:** T3 (persistiert das von `resolve_event_source` erzeugte Payload)

- [x] Step 1: `test_t4_write_event_source_deterministic_and_dry_run` schreiben: zweimal `write_event_source` in `tmp_path` mit identischer Config ⇒ byte-identische Datei (kein Timestamp); `dry_run=True` mit abweichendem Altinhalt ⇒ Rückgabe-Payload ungleich Dateiinhalt, Datei unverändert, genau eine Action-Zeile im `SyncLog`; `dry_run=True` ohne Datei in einem Git-Repo mit bereits ignoriertem `.meta-viz/` ⇒ keine Action-Zeile und keine Datei; `viz.enabled: false` ohne Datei ⇒ `None` und keine Datei; `viz.enabled: false` mit vorhandener Datei ⇒ Datei wird auf `reason: "viz-disabled"` umgeschrieben. Lauf (fail).
- [x] Step 2: `write_event_source` implementieren: `resolve_event_source` aufrufen, Zielpfad `.meta-viz/viz-source.json` aus dem Verzeichnis von `viz.event_log` ableiten, `io.write_checked(...)` verwenden, bei `configured: "none"` und bei `degraded` eine sichtbare `log.note`-Zeile mit `event_source` emittieren.
- [x] Step 3: `test_t4_read_event_source_tolerant` schreiben und `read_event_source` implementieren: fehlende Datei ⇒ `None`; kaputtes JSON ⇒ `None`; fremde `schema_version` ⇒ `None`; gültige Datei ⇒ `dict`; niemals `raise`.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t4_` — grün; Commit `feat: persist resolved viz event source as a status artefact (#1479)`.

### Task 5 (T5): Registrierung folgt `event_source` (autoritativ für `viz-log`)

**Files:**
- Modify: `scripts/lib/hooks.py` — `viz_active` (`:600-605`), Auto-Enable-Zweig (`:692-698`)
- Modify: `scripts/lib/consistency/hook_drift.py` — `should_be_active` konsumiert `viz_log_required` (AC-1479.6b)
- Modify: `tests/test_viz_event_source.py` — `test_t5_viz_log_registration_follows_event_source`
- Modify: `tests/test_hook_enablement_consistency.py` — Regression für explizites Enable ohne erforderliche Quelle (AC-1479.6b)

**Interfaces:** Produces: `scripts/lib/hooks.py:viz_active` als `bool`-Ausdruck `viz_log_required(config)`; Warnung über `SyncLog.warn`, wenn `viz_active` falsch ist und `hooks["viz-log"]["enabled"] is True`; `scripts/lib/viz.py:viz_log_required(config: dict) -> bool` als gemeinsame Regel, referenziert von `scripts/lib/consistency/hook_drift.py` (`should_be_active`, AC-1479.6b).
Consumes: `scripts/lib/viz.py:parse_event_source` (T2); `scripts/lib/config.py` (`resolve_hook_enabled`, unverändert für alle anderen Hooks).
**Depends on:** T2 (`parse_event_source` im `viz_active`-Ausdruck)

- [x] Step 1: `test_t5_viz_log_registration_follows_event_source` schreiben: Sync-Szenarien in `tmp_path` mit Provider Claude — (a) `event_source: mcp` **plus** `hooks: {viz-log: {enabled: true}}` ⇒ kein `viz-log`-Eintrag in `.claude/settings.json` und genau eine Warnung, die `viz.event_source` und `hooks.viz-log.enabled` nennt; (b) `event_source: none` ⇒ kein Eintrag; (c) `event_source: hook` **plus** `hooks: {viz-log: {enabled: false}}` ⇒ Eintrag vorhanden und **keine** Warnung; (d) `event_source: mcp` ⇒ `viz-log.sh` liegt weiterhin auf Platte und im Managed-Index. Lauf (fail).
- [x] Step 2: `viz_active`-Ausdruck um den `event_source`-Term erweitern; `hook` bleibt verhaltens-identisch, weil der Default `hook` ist.
- [x] Step 3: Auto-Enable-Zweig für `viz-log` auf `is_enabled = viz_active` umstellen und die Widerspruchs-Warnung ergänzen; Deployment (`:657`, `:663`), Stale-Cleanup (`:737-749`), Managed-Index (`:751-764`) und Registrierungs-Writer (`:770-790`) unangetastet lassen.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t5_` und `python3 -m pytest tests/test_provider_hooks_consistency.py tests/test_hook_registration_invariant.py tests/test_provider_hooks_config.py tests/test_config_null_blocks.py -q` — grün; Commit `feat: make viz-log registration follow viz.event_source (#1479)`.

### Task 6 (T6): Prompt-Block-Gate

**Files:**
- Modify: `scripts/lib/agent_sync.py` — Viz-Prompt-Gate (`:1245-1249`)
- Modify: `tests/test_viz_event_source.py` — `test_t6_prompt_block_gate`

**Interfaces:** Produces: `scripts/lib/agent_sync.py`-Gate-Bedingung um `parse_event_source(viz_cfg.get("event_source")) != "none"` erweitert; `scripts/lib/viz.py:inject_viz_prompt_block(...)` bleibt **unverändert**.
Consumes: `scripts/lib/viz.py:parse_event_source` (T2), `inject_viz_prompt_block` (bestehend, `scripts/lib/viz.py:793-822`).
**Depends on:** T2 (`parse_event_source` im Gate)

- [x] Step 1: `test_t6_prompt_block_gate` schreiben: Sync in `tmp_path` mit `viz: {enabled: true, mode: full, event_source: mcp}` ⇒ generierter Agent enthält den Block **und** den String `log_viz_event`; mit `event_source: none` ⇒ Block fehlt in jedem generierten Agenten **und** der gerenderte Sync-Log enthält eine `log.note`-Zeile mit dem Teilstring `event_source: none`. Lauf (fail).
- [x] Step 2: Gate-Bedingung in `agent_sync.py` erweitern (nur die Bedingung, nicht `inject_viz_prompt_block`).
- [x] Step 3: `test_t6_prompt_block_gate` grün; Gegenprobe `python3 -m pytest tests/test_viz_terminal_tool.py -q` (bestehende Erwartungen für `hook` unverändert grün).
- [ ] Step 4: Commit `feat: gate the viz prompt block on viz.event_source (#1479)`.

### Task 7 (T7): Stage 11b schreibt das Artefakt (kein fünfter Writer)

**Files:**
- Modify: `scripts/lib/cli_commands.py` — Stage 11b nach `_sync_stage_gitignore(...)` (`:2278-2281`), innerhalb `with _track_writer_targets(...)` (`:2254`)
- Modify: `tests/test_viz_event_source.py` — `test_t7_stage11b_writes_artefact`, `test_t7_no_fifth_event_log_writer`

**Interfaces:** Produces: Aufruf `write_event_source(ctx.project_root, ctx.agent_meta_root, config, log=ctx.log, dry_run=ctx.args.dry_run, provider_config=provider_config, active_providers=providers)` hinter `if not getattr(ctx.args, "check", False):`.
Consumes: `scripts/lib/viz.py:write_event_source` (T4), `_track_writer_targets` und `_sync_stage_gitignore` (bestehend, Stage 11).
**Depends on:** T4 (ruft `write_event_source` in der neuen Stage auf)

- [x] Step 1: `test_t7_stage11b_writes_artefact` schreiben: normaler Sync in `tmp_path` mit `viz.enabled: true` ⇒ `.meta-viz/viz-source.json` existiert mit `schema_version: 1`; derselbe Sync mit `--check` ⇒ Datei existiert **nicht** und die `--check`-Ausgabe entspricht dem Lauf ohne die Änderung (Byte-Vergleich der Log-Zeilen). Lauf (fail).
- [x] Step 2: `test_t7_no_fifth_event_log_writer` schreiben: Quelltext-Scan über `scripts/` und `hooks/` nach Append-Operationen (`open(..., "a")` / `open(..., "a", encoding=...)`) auf dem Event-Log-Pfad ⇒ genau die vier Baseline-Stellen, keine fünfte. Lauf (fail, weil der Test selbst noch nicht existiert bzw. die Zahl prüft).
- [x] Step 3: Stage 11b einfügen — **nach** `_sync_stage_gitignore(...)`, **innerhalb** von `_track_writer_targets`, hinter dem `--check`-Guard; `test_t7_`-Fälle grün.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t7_` und `python3 -m pytest tests/test_sync_validation_gate.py -q` — grün; Commit `feat: write the viz event source artefact in sync stage 11b (#1479)`.

### Task 8 (T8): Harter Gate in `sync.py` (`--check`/`--validate`)

**Files:**
- Modify: `scripts/sync.py` — `_run_viz_source_gate(ctx)`, Aufruf neben `_run_artifact_gate` (`:1148`)
- Modify: `tests/test_viz_event_source.py` — `test_t8_viz_source_gate_exit_codes`, `test_t8_provider_agnostic_scan`

**Interfaces:** Produces: `scripts/sync.py:_run_viz_source_gate(ctx) -> None` (Modell `_run_artifact_gate`, `:261-287`): gibt bei `check`/`validate`/`validate_config_only` jede Severity-Zeile auf `sys.stderr` aus (`X` für ERROR, `!` für sonst) und beendet bei mindestens einem ERROR mit `sys.exit(1)`.
Consumes: `scripts/lib/viz.py:validate_event_source` (T2); `ctx.args`, `ctx.config` (bestehend).
**Depends on:** T2 (`validate_event_source` liefert die Severity-Tupel)

- [x] Step 1: `test_t8_viz_source_gate_exit_codes` schreiben: `python3 scripts/sync.py --validate` in `tmp_path` mit `viz: {event_source: http}` ⇒ Exit 1 und eine stderr-Zeile mit `viz.event_source`, dem abgelehnten Wert und allen drei erlaubten Werten; gleiches Verhalten für `--check`; mit `event_source: mcp` ⇒ Exit 0; mit `viz: {enabled: true, mode: full, event_source: none}` ⇒ Exit 0 und genau eine `!`-Zeile, kein `X`. Lauf (fail).
- [x] Step 2: `_run_viz_source_gate` implementieren und direkt neben `_run_artifact_gate` aufrufen — **vor** `_dispatch(ctx)` (`:1150`), nicht in `load_config`/`_validate_config` (dort würde `sys.exit` jeden Runtime-Leser treffen).
- [x] Step 3: `test_t8_provider_agnostic_scan` schreiben: Quelltext-Assertion über `scripts/lib/viz.py`, `scripts/lib/hooks.py`, `scripts/lib/agent_sync.py`, `scripts/lib/sync_pipeline.py`, `scripts/sync.py`, `scripts/viz-report.py` — kein Provider-Name als Verzweigung (`provider ==`, `provider in (...)` gegen Literalnamen). Beide Tests grün.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_source.py -q -k t8_` — grün; Commit `feat: reject an invalid viz.event_source in check and validate (#1479)`.

### Task 9 (T9): `viz-log.sh`-Kopfkommentar + Rebaseline (genau 2 Einträge)

**Files:**
- Modify: `hooks/1-generic/viz-log.sh` — Kopfkommentar `:9-11`
- Modify: `tests/test_ac01_render_identity.py` — `_SKIP_RE` (`:1326-1330`)
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Einträge `:140`, `:629`
- Modify: `tests/test_viz_event_source.py` — `test_t9_rebaseline_scope`

**Interfaces:** Produces: korrigierter Kommentar („immer kopiert; registriert nur bei `viz.enabled`, `mode in ("dynamic","full")` und `event_source: hook`“), `_SKIP_RE`-Muster für `.meta-viz/viz-source.json`, zwei rebaselinete Hash-Einträge.
Consumes: `scripts/rebaseline.py` (bestehend), `tests/fixtures/ac01-baseline/hashes.json` als Baseline.
**Depends on:** T5 (die geänderte Registrierungslogik ist die Ursache der beiden Hash-Bewegungen)

- [x] Step 1: `test_t9_rebaseline_scope` schreiben: `pytest tests/test_ac01_render_identity.py` ist grün; `git diff --numstat tests/fixtures/ac01-baseline/hashes.json` nennt genau zwei geänderte Zeilen; `git diff` über `hooks/1-generic/lib/hook_gate_viz_log.py` ist leer (byte-identisch, `:118`/`:607` unverändert). Lauf (fail).
- [x] Step 2: Kopfkommentar `:9-11` auf das reale Verhalten korrigieren (kopiert immer, Registrierung bedingt über `viz.enabled`, `mode` und `event_source: hook`).
- [x] Step 3: `_SKIP_RE`-Zeile für `.meta-viz/viz-source.json` in `tests/test_ac01_render_identity.py` ergänzen; danach `python3 scripts/rebaseline.py` mit schriftlicher Begründung im Aufruf/PR-Body laufen lassen — genau die zwei Einträge `Claude/.claude/hooks/viz-log.sh:140` und `Gemini/.agents/hooks/viz-log.sh:629` bewegen sich.
- [ ] Step 4: `python3 -m pytest tests/test_ac01_render_identity.py -q` und `python3 -m pytest tests/test_viz_event_source.py -q -k t9_` — grün; Commit `docs: correct the viz-log hook header and rebaseline two hashes (#1479)`.

### Task 10 (T10): `source`-Block in `/api/state` (PR-2)

**Files:**
- Modify: `scripts/viz-report.py` — `/api/state`-Handler (`:782-811`)
- Create: `tests/test_viz_source_state.py` — `test_t10_api_state_source_block`
- Create: `tests/_viz_report_server.py` — Subprozess-Harness für `viz-report.py`

**Interfaces:** Produces: `scripts/viz-report.py` `/api/state` liefert zusätzlichen Top-Level-Key `source` = `{"configured", "effective", "degraded", "reason", "best_effort", "resolved"}`; `best_effort` genau `True` bei `effective == "mcp"`.
Consumes: `scripts/lib/viz.py:read_event_source` (T4); `scripts/viz-report.py:build_session_state(...)` bleibt unverändert.
**Depends on:** T4, T9 (liest das Artefakt; beginnt den zweiten PR nach dem Merge des ersten)

- [x] Step 1: `test_t10_api_state_source_block` schreiben (WSGI-Aufruf wie `tests/test_viz_subserver_live.py:56-79`): ohne `.meta-viz/viz-source.json` ⇒ HTTP 200, `source.resolved is False`, alle übrigen `source`-Felder `None`, `agents == {}`; mit Datei `{"configured": "hook", "degraded": true, "effective": "mcp", "reason": "provider-without-hook-protocol"}` ⇒ `source.degraded is True` und `source.best_effort is True`. Lauf (fail).
- [x] Step 2: `source`-Block im `/api/state`-Handler neben `build_session_state(...)` setzen (Rückgabeform `:111-118` bleibt stabil), `read_event_source` tolerant aufrufen.
- [x] Step 3: `test_t10_api_state_source_block` grün; `test_t8_provider_agnostic_scan` erneut grün für die geänderte `viz-report.py`.
- [ ] Step 4: Commit `feat: expose the resolved viz source on /api/state (#1479)`.

### Task 11 (T11): Dashboard-Badge und Leerzustand (PR-2)

**Files:**
- Modify: `docs/ui/live-dashboard.html` — `#source-badge`, `#empty-reason`, Update **vor** `if (!hasData) return;` (`:663-665`)
- Modify: `tests/test_viz_source_dashboard.py` — `test_t11_dashboard_markup_order`, `test_t11_dashboard_source_states`

**Interfaces:** Produces: DOM-Elemente `#source-badge` (Header) und `#empty-reason` (Leerzustand), beide aus `state.source` gespeist; Textmatrix gemäß Spec (fünf Zeilen).
Consumes: `state.source` aus T10 (`configured`, `degraded`, `resolved`).
**Depends on:** T10 (`source`-Block muss im `/api/state`-Payload existieren)

- [x] Step 1: `test_t11_dashboard_markup_order` schreiben (statisch, Muster `tests/test_viz_subserver_live.py:120-127`): beide IDs existieren, im JS wird `source.` gelesen, und der Index der Badge-/Reason-Zuweisung ist kleiner als der Index von `if (!hasData) return;`. Lauf (fail).
- [x] Step 2: `test_t11_dashboard_source_states` schreiben (DOM-Test nach Playwright-Muster `:169-206`, `pytest.importorskip("playwright")`, Skip ohne Chromium): ein Testlauf mit gestubbtem `/api/state` (`timeline: []`, `agents: {}`) prüft **beide** Fälle — `source: {degraded: true, configured: "hook"}` ⇒ Badge-Text enthält `eingeschränkt`; `source: {degraded: false, configured: "hook"}` ⇒ `#empty-reason` enthält `Noch keine Events` und **nicht** `eingeschränkt`, Badge sichtbar. Lauf (fail).
- [x] Step 3: Markup und Update-Reihenfolge in `docs/ui/live-dashboard.html` implementieren (Textmatrix exakt; `hasData` bleibt einzige Sichtbarkeitsregel), beide Tests grün.
- [ ] Step 4: Commit `feat: show the viz event source in the live dashboard (#1479)`.

### Task 12 (T12): Doku und Anker (PR-2)

**Files:**
- Modify: `docs/api/viz-api.md` — `source` im `/api/state`-Vertrag (`:21-70`) + Feldtabelle + Hinweis auf das Sync-Artefakt
- Modify: `docs/architecture/01-layer-model.md` — `event_source` + korrigierte Kopier-/Registrierungstabelle + Anker (`:81-96`)
- Modify: `docs/guides/features/hooks.md` — `event_source` als zusätzliche Bedingung (`:179`)
- Modify: `docs/api/admin-ui-reference.md` — Zeilenanker (`:267-268`)
- Modify: `docs/INDEX.md` — eine Zeile für die Spec (Muster `:302-306`)

**Interfaces:** Produces: dokumentierter `source`-Vertrag, korrigierte Layer-Tabelle („kopiert immer, registriert bedingt“) mit `event_source`, gezogene Anker, ein Index-Eintrag.
Consumes: T1–T11 (Feldnamen und Verhalten), Spec Abschnitt „Geändert: `scripts/viz-report.py` + `docs/ui/live-dashboard.html`“.
**Depends on:** T11 (dokumentiert den finalen Feldnamen- und Textstand des zweiten PR)

- [x] Step 1: `docs/api/viz-api.md` ergänzen: `source` im Response-Beispiel (`:39-70`) und in der Feldtabelle (`configured`, `effective`, `degraded`, `reason`, `best_effort`, `resolved`), plus Satz „`.meta-viz/viz-source.json` ist ein Sync-Artefakt, kein Event“.
- [x] Step 2: `docs/architecture/01-layer-model.md:81-96` korrigieren: Kopier-Spalte (kopiert immer, nicht „bei off/static nicht kopiert“), Formel durch `hooks.py:600-605` inkl. `viz.enabled` und `event_source == "hook"` ersetzen, veralteten Anker „Zeile ~230-247“ durch die echte Zeilenangabe ersetzen.
- [x] Step 3: `docs/guides/features/hooks.md:179` (`event_source` als Bedingung), `docs/api/admin-ui-reference.md:267-268` (nur Anker) und eine `docs/INDEX.md`-Zeile für die Spec (Muster `:302-306`) nachziehen.
- [ ] Step 4: `grep -rn "Zeile ~230-247" docs/architecture/ docs/guides/` ⇒ 0 Treffer (die eingefrorene Spec und dieser Plan zitieren den Anker legitim, `docs/` insgesamt ist deshalb nicht prüfbar); Commit `docs: document the viz event source across the viz docs (#1479)`.

## Self-Review

**AC → Task → Test** (jedes AC hat mindestens einen beobachtbaren Test; kein
AC bleibt ohne Task):

| AC | Task(s) | Test / Nachweis | Warum der Test das AC belegt |
|---|---|---|---|
| AC-1479.1 | T1 | `test_t1_schema_event_source_enum_and_default` | liest das Schema und vergleicht Enum-Menge und Default exakt; prüft die beiden verbotenen Key-Orte als abwesend |
| AC-1479.2 | T2 | `test_t2_parse_event_source_lenient` | sechs Aufrufe inkl. `None`, `123`, `["hook"]`; Warnungszählung pro Fall; kein `raise` |
| AC-1479.3 | T9, T5 | `test_t9_rebaseline_scope`, `test_t5_viz_log_registration_follows_event_source` | Hash-Diff auf genau zwei Zeilen begrenzt, `hook_gate_viz_log.py`-Diff leer, `hook`-Registrierung identisch zur Ausgabe ohne Key |
| AC-1479.4 | T5, T6 | `test_t5_viz_log_registration_follows_event_source`, `test_t6_prompt_block_gate` | vier Teil-Assertions (a)–(d) des AC in einem Test; CLI-Fall über `viz-logger.py --root` |
| AC-1479.5 | T6, T5 | `test_t6_prompt_block_gate` | kein Block in den Agenten **und** `log.note`-Zeile mit `event_source: none` im gerenderten Log |
| AC-1479.6 | T5 + T8 | `test_t5_viz_log_registration_follows_event_source`, `test_t8_viz_source_gate_exit_codes`, `test_viz_log_explicit_enable_without_required_source_is_not_flagged` | (a) registration/warning: Positiv- **und** Negativ-Assertion im selben Test (Warnung bei `mcp` + `enabled: true`, keine Warnung bei `hook` + `enabled: false`); (b) `--validate` stays exit 0 via `hook_drift` (three explicit-enable-without-source configs, no `hooks.enabled-but-not-registered`) |
| AC-1479.7 | T4, T7 | `test_t4_write_event_source_deterministic_and_dry_run`, `test_t7_stage11b_writes_artefact` | Determinismus, Dry-Run mit/ohne Datei, `--check`-Abwesenheit und D7-Fälle (e) sind je eine Assertion |
| AC-1479.8 | T3 | `test_t3_resolve_event_source_effective_table` | Tabellentest über alle fünf `effective`-Zeilen plus `degraded`/`hook_deployed`/`mcp-server-inactive`-Assertions |
| AC-1479.9 | T10 | `test_t10_api_state_source_block` | WSGI-Aufruf mit und ohne Datei; `resolved` false mit lauter `None`-Feldern und HTTP 200, `degraded` true mit Datei |
| AC-1479.10 | T11 | `test_t11_dashboard_markup_order` | beide IDs, `source.`-Zugriff und Index-Vergleich gegen `if (!hasData) return;` |
| AC-1479.11 | T11 | `test_t11_dashboard_source_states` | beide `degraded`-Fälle in einem DOM-Test, damit ein No-op nicht grün wird |
| AC-1479.12 | T8 | `test_t8_viz_source_gate_exit_codes` | Exit-Codes 1/1/0 plus stderr-Inhalt; Gegenprobe `mcp` ⇒ Exit 0 |
| AC-1479.13 | T2, T8 | `test_t2_validate_event_source_warn_only`, `test_t8_viz_source_gate_exit_codes` | WARNING-Tuple ohne ERROR-Tuple; Lauf endet Exit 0 mit genau einer `!`-Zeile |
| AC-1479.14 | T7 | `test_t7_no_fifth_event_log_writer` | Append-Scan (nicht Textvorkommen) zählt exakt die vier Baseline-Stellen |
| AC-1479.15 | T8, T10 | `test_t8_provider_agnostic_scan` | Quelltext-Assertion über die sechs Dateien, in T10 für `viz-report.py` erneut ausgeführt |
| AC-1479.16 | T12 | `grep`-Nachweis in Step 4 + Review der sechs Doku-Stellen | jede der sechs in der Spec genannten Stellen ist explizit ein Task-Schritt; der veraltete Anker muss auf 0 Treffer fallen |

**Form-Checks (writing-plans):**

- Plan-Header vollständig: `**Goal:**`, `**Architecture:**`, `**Tech Stack:**`,
  `**Spec:**` (nur der Pfad, damit die Existenzprüfung greift), `## Global
  Constraints`, `## File Structure`, `pipeline_stages` im Frontmatter.
- `pipeline_stages.implement: 1` ist **int** und zeigt auf Step 1 der
  Task-Übersicht, dessen Agent `developer` in der `allowed_agents`-Menge der
  `implement`-Stage liegt (`config/role-defaults.yaml`).
- Jeder Task hat `**Files:**` (Create/Modify inkl. Testdatei) und ein
  **nicht-leeres** `**Interfaces:**` mit `Datei:Symbol:Signatur`; keine
  Dateiüberschneidung innerhalb einer Parallel-Gruppe (es gibt keine — der Plan
  ist sequenziell, `validate_plan` prüft nur Zyklen/Deadlocks).
- Kein Platzhalter: keine offenen Marker, keine leeren Interfaces, jede
  Commit-Message ist konkret und ≤ 72 Zeichen.
- Traceability: `spec-id: SPEC-viz-event-source-2026-12-07` ↔
  `docs/specs/2026-12-07-viz-event-source-spec.md` ↔ T1–T12 ↔ Testnamen
  (`test_t1_` bis `test_t12_`) ist durchgängig.
- PR-Split bindend: T1–T9 = PR-1, T10–T12 = PR-2; PR-2 liest das Artefakt aus
  PR-1 und ist ohne dessen Merge nicht testbar.
- Nicht-Ziele eingehalten: kein neuer Writer an `events.jsonl`, kein
  `provider ==`-Zweig, keine Änderung an `viz.mode`-Semantik, kein
  Auto-Fallback `hook → mcp`, kein Rebaseline außer den zwei Einträgen.

**Re-Planning:** Nach T9 (PR-1 gemerged) und nach T12 (PR-2) Annahmen
gegenprüfen: bewegt der Schema-Default weitere Baseline-Einträge (dann Default
nicht materialisieren, nicht rebaselinen, R3), weicht die `effective`-Tabelle
von der Realität ab, und bleibt `--check` byte-identisch (IC-11/AC-19).
