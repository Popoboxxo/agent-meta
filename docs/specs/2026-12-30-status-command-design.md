# Agent-Status-Reporter (`/status`, `sync.py --agent-status`) — Design

> Status: Entwurf (2026-12-30)
> Revision: Rev. 4 (2026-12-30) — Review-Runde 3 eingearbeitet (MAJOR-1, MINOR 1–7, INFO-2); Status bleibt `Entwurf`.
> Issue: #1720 — feat: provider-agnostic agent status reporter for the main chat (unified, configurable format + fleet liveness check)
> Verwandt: #1672 (Watchdog: Detect/Interrupt/Rescue — **out of scope**), #1357 (progress events/store), #1773 (keine Micro-Subagent-Spawns), #681 (worker-liveness guidance)
> spec-id: SPEC-status-command-2026-12-30
> Zuordnung: Systemdesign (XL / Architectural). Implementierbare Spec: `docs/specs/2026-12-30-status-command-spec.md`
> Klassifikation: **XL / Architectural** (F7: öffentliche Command-/CLI-/Config-Contracts, Schema-Änderung, mehrere Subsystem-Grenzen; ~24–30 Dateien inkl. Tests/Doku/Rebaseline)
> Freigabe: `Status: Entwurf` — erst nach expliziter Nutzer-Freigabe (`APPROVED` mit Datum) und Entscheidung Q1–Q9 der Spec darf ein Plan oder Code entstehen. **Q2 ist bindende Freigabebedingung:** Q2 muss vor `Status: APPROVED` entschieden sein; AC-STATUS-25 hängt an Q2.
> Sprache: Deutsch (interne Doku), Code/Symbole/Commits Englisch

## 1. Problem

Die Main Chat ist das einzige Fenster auf Orchestrator und Worker. Es gibt heute keine
einheitliche, provider-agnostische Sicht auf alle Agenten einer Session:

- `snippets/orchestrator/status-table.md` verlangt nur eine Batch-Tabelle
  (`Agent | Task | Status`) mit eigenem Vokabular `in_progress` — kein Liveness, kein Plan-Bezug,
  keine Lücken.
- Checkpoint-Store (`scripts/lib/checkpoint.py`, autoritativ), Progress-Store (#1357,
  `scripts/lib/progress.py`), Plan-Ledger (`scripts/lib/consistency/spec_plan.py`),
  Handoff/Rehydrate (`scripts/lib/rehydrate.py`, `recovery.py`) und Viz-Events
  (`scripts/lib/viz.py`) liefern getrennte Teilansichten und Formate.
- Im Issue #1720 waren Hintergrund-Worker in einer OpenCode-Session unsichtbar; nur manuelles
  Nachfragen half. Der Orchestrator hatte dort keine Shell, um Worker selbst zu prüfen.

## 2. Ziel

1. Read-only Aggregator `scripts/lib/status_view.py` führt die vorhandenen Quellen zu einem
   `StatusSnapshot` zusammen — fail-soft, mit Quellen-Status und `SourceGap` statt geratener
   Werte.
2. CLI `sync.py --agent-status` und dünner prompt-only Command `commands/1-generic/status.md`
   rendern denselben Snapshot als `table | list | compact | json` mit Detailgrad
   `summary | normal | full`.
3. Provider-neutraler Config-Block `agent_status` (enabled, cadence, interval_seconds, format,
   detail, liveness) mit fail-soft-Normalisierung und Findings.
4. Ehrliches Liveness-Vokabular `alive | suspect_stalled | dead | unknown | not_applicable` mit
   Task-Klassen-Schwellen aus `rules/1-generic/worker-liveness.md:18-22` (S 10/15, M 20/30,
   L/XL 60/90 min für No-activity/Hard-Deadline) und optionalem globalen Override; `dead` nur
   bei Überschreiten der Hard-Deadline oder einem Terminal-/Abbruchsignal, ohne Aktion.
5. Ein Task-Status-Vokabular aus `lib.progress.STATUSES` (`pending|running|blocked|done|failed`),
   Legacy-Aliase akzeptiert, Unbekanntes als Lücke; das Issue-Vokabular
   `running|stalled|blocked|done|dead|unknown` wird explizit auf `(status, liveness)` abgebildet
   (Spec IC-2), `blocked_reason` wird quellbasiert belegt (sonst `SourceGap(missing)`).
6. Provider-Parität über das Capability-Flag `commands` (7 Provider); Codex/KimiCode/Hermes
   nutzen dokumentierten CLI-Fallback; explizite Provider-×-`commands`-Matrix in
   `docs/howto/agent-status.md` und `docs/api/cli-reference.md`. Kein `if provider == ...`.
7. Collector-Schnittstelle bleibt für #1672 wiederverwendbar, ohne Aktionen in diesem Scope.

## 3. Nicht-Ziele

- **Kein #1672:** keine Stall-Aktion, kein Interrupt/`SendMessage`/`TaskStop`/`send_input`/
  `close_agent`, kein WIP-Rescue, keine Session-Reconciliation, keine Prozessbäume.
- Kein neuer Agent, keine neue Rolle, kein `requires_roles`, kein Agent-Dispatch.
- Kein Daemon, kein Poller, kein Scheduler/Timer; `cadence`/`interval_seconds` sind advisory.
- Keine Persistenz: `status_view` schreibt nichts, auch nicht in `.meta-viz/`.
- Keine Provider-API-Abfrage aus Bibliothek/CLI; `git`/`gh` nur optional read-only im
  Command-Prompt.
- Kein Ersatz/geändertes Verhalten von `--progress-report`, `--rehydrate`, `--checkpoint`,
  `/handoff`; keine Änderung an Agent-Templates oder `progress.py`.
- **Keine Usage-Skill-Änderung** (`.opencode/skills/`, `.gemini/skills/`): Das Issue nennt
  Usage-Skills als berührte Fläche; bewusst nicht in diesem Scope, weil ein neuer/geänderter
  Skill die Provider-Renderfläche und Rebaseline ohne Funktionsgewinn erweitert (Command-Prompt,
  CLI-Fallback und `docs/howto/agent-status.md` decken die Nutzung). Follow-up-Issue für eine
  Skill-Verweisung auf `/status` (nicht Teil dieser Spec).

## 4. Ist-Stand (verifiziert am Arbeitsbaum 2026-12-30)

| Fläche | Beleg | Relevanz |
|---|---|---|
| Checkpoint-Store (autoritativ) | `scripts/lib/checkpoint.py:260-307` (`Checkpoint`: **kein** `role`/`started_at`; Felder `task_id`/`agent`/`task_description`/`status_summary`/`next_step`/`result`/`timestamp` in `:292-307`; `timestamp` Epoch-`float` `:288`), `:417-432` (`_guard_dir`), `:569-575` (`session_id`/`updated_at`), `:628-680` (`load_session`/`list_sessions`), `:251-257` (`CheckpointPathError`), `:104` (`validate_session_id`) | Session/Task/Agent/Status/Timestamp/`task_ref`; `blocked_reason`-Quelle; `role` regelbasiert `""`, `started_at` = Min der eigenen Zeilen-Records |
| Progress-Store (#1357) | `scripts/lib/progress.py` (`STATUSES`, `STATUS_ALIASES`, `read_progress`, `plan_progress`) | kanonisches Status-Vokabular, Events, Plan-Projektion |
| Progress-View (#1279) | `scripts/lib/progress_view.py` (`render_checkpoint_progress`) | bestehende Checkpoint-Tabelle, nicht fleet-fähig |
| Rehydrate/Recovery | `scripts/lib/rehydrate.py`, `scripts/lib/recovery.py` (`find_resumable_session`, `build_resume_context`) | read-only Resume-Kontext, Ledger-Drift |
| Plan-Ledger | `scripts/lib/consistency/spec_plan.py` (`parse_task_ledgers`), `scripts/lib/plan_identity.py` (`TASK_HEADER_RE`, `derive_plan_id`, `make_task_ref`) | Tasks, Checkbox-Zähler, offene Tasks |
| Viz-Events | `scripts/lib/viz.py:1375-1386` (`list_sessions`, `events-*.jsonl`), `:820` (`EVENT_LOG = "events.jsonl"`), `:1081-1091` (`get_event_log_path` Legacy-Fallback), `:1337-1372` (`read_events`); Event-Namen `session_start`/`session_end`/`agent_start`/`agent_end`/`delegate_out`/`tool_call`/`log`/`config_change` (`scripts/viz-report.py:176-229`), `agent_end`-Status-Enum `success|error` (`scripts/viz-logger.py:210-214`), Default `done` (`viz-report.py:192`) | Aktivitäts-Timestamps (niedrige Präzedenz, zeilengebunden); Terminal-Signal nur `session_end` oder `agent_end` mit Nicht-Erfolgsstatus; Legacy-Log Session-Kandidat mit `session_id=None` |
| Orchestrator-Tabelle | `snippets/orchestrator/status-table.md` | Pflicht-Report an Batch-Ende/BARRIER; Vokabular `in_progress`; Q2 Option A ändert sie nicht (m-12) |
| Plan-Frontmatter-Klasse | `docs/plans/2026-12-06-handoff-command-plan.md:8` (`klasse: M (…)`), `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9` (`class: XL`), weitere `docs/plans/*.md` | Einzige belegbare Task-Klassen-Quelle (M-4); `Checkpoint`/`Progress` tragen kein Klassenfeld |
| Recovery/Rehydrate | `scripts/lib/recovery.py:49-75` (`ResumeContext`/`RecoverySource`, kein Blocked-Reason-Feld), `:326-329` (`note` = `status_summary`/`task_description`) | Keine `blocked_reason`-Quelle (m-6); read-only Resume-Kontext bleibt Präzedenz 4 |
| Command-Präzedenz | `commands/1-generic/handoff.md`, `docs/specs/2026-12-06-handoff-command-spec.md` | Prompt-only Command, 7 Provider-Renders, 3 Index-Namen, Rebaseline-Fallen |
| Capabilities | `config/provider-capabilities.yaml:486-1700` (`commands: true` an `:510` Claude, `:639` Opencode, `:780` Gemini, `:945` Continue, `:1057` Copilot, `:1177` Mammouth, `:1436` ZCode; `commands: false` an `:1311` Codex, `:1556` KimiCode, `:1700` Hermes; `worker_control_tools`) | Command-Parität ohne Provider-Namen; Matrix in Howto/CLI-Reference |
| Schema-Defaults | `config/project-config.schema.json` `progress.display`; `scripts/lib/config.py:_load_schema_defaults` | kein verschachteltes `default` (AC-1357.14) |
| Read-only CLI-Muster | `scripts/sync.py:326-350` (`_validate_progress_flags`), `:1425-1469` (`_MODE_HANDLERS`), `:1473-1475` (`_STDOUT_CLEAN_MODES`), `:1567-1579` (Dry-Run-/Stdout-Umleitung um `_build_context`, `:1580-1581` `ctx is None` → return), `:1542-1549` (Framework-Checkout-Exit 3); `scripts/lib/cli_commands.py:837-1048` (`_build_context`; `:908-909` Dry-Run-Banner, `:914-918` Enum-Aufrufe mit `dry_run=args.dry_run`, `:959` Auto-Detect-Banner, `:961-970` Setup-Wizard, `:986-995`/`:1001-1005` Config-Exit 1, `:1063-1071` Harness-Guard-Exit 1); `scripts/lib/schema.py:102-113`, `:201-212` (Write nur bei `dry_run=False`); `scripts/lib/setup.py:30-46`, `:378-579` (interaktiver Wizard, Dry-Run-Ausgabe `:553-560`) | Modus-Exklusivität, `ctx.read_only=True`, Exit 0; M1: `agent_status` in `_STDOUT_CLEAN_MODES` hält stdout rein (Banner/Findings → stderr); M-2: `allow_setup=False` verhindert Wizard/Prompts ohne Config |

## 5. Designentscheidung (ADR-Stil)

### ADR-1 — Option C: geteilte read-only Bibliothek + CLI + dünner Command

- **Kontext:** #1720 lässt offen zwischen dediziertem Agent (A), Orchestrator-Duty (B) und
  geteilter Quelle mit #1672 (C).
- **Entscheidung (Empfehlung):** Option C — `scripts/lib/status_view.py` als reine
  Read-only-Bibliothek, `sync.py --agent-status` als CLI-Fassade, `commands/1-generic/status.md`
  als prompt-only Wrapper. Kein Agent, keine Rolle, kein Daemon.
- **Konsequenzen:** deterministisch testbar ohne Netz/`gh`; funktioniert überall mit read-only
  Dateizugriff; kein Rekursionsproblem; #1672 kann `collect_status` später nutzen. Grenze:
  proaktives Pushen in die Main Chat ist damit nicht gelöst (§9, Spec Q2).
- **Alternativen:** A (dedizierter Agent) bräuchte neues Template/Rebaseline aller
  Provider-Renders, hätte Rekursionsproblem und in der Issue-Session dieselbe Shell-Grenze;
  B (Orchestrator-Duty) scheitert dort an fehlender Shell, kostet Orchestrator-Kontext und ist
  nicht deterministisch reproduzierbar.

### ADR-2 — Kein Daemon, kein Poller, keine Aktionen

- **Entscheidung:** Bibliothek ist zustandslos/einlesend; `cadence`/`interval_seconds` werden
  validiert, aber nie in Timer/Loops übersetzt. Aktionen bleiben bei #1672.
- **Konsequenzen:** kein Flutungsrisiko, kein Hintergrundprozess; Proaktivität braucht einen
  Träger im Harness/Orchestrator (Spec Q2).

### ADR-3 — Ein Status-Vokabular, keine zweite Terminologie

- **Entscheidung:** `status_view` importiert `STATUSES`/`STATUS_ALIASES` aus `lib.progress`.
  Unbekannte Rohwerte werden **nicht** über `progress.normalize_status` still zu `running`,
  sondern als `SourceGap` mit leerer Statuszelle ausgewiesen. Liveness ist ein getrenntes
  Vokabular (`alive | suspect_stalled | dead | unknown | not_applicable`) mit **einer**
  autoritativen Auswertungsreihenfolge (Spec IC-2, M-3): `liveness_enabled=False` oder
  `pending|blocked|done|failed` → `not_applicable`; leerer/unbekannter Status → `unknown`
  (nicht `not_applicable`); nur `running` wird nach Timestamp/Deadline/Terminal-Signal
  klassifiziert. Die Mapping-Tabelle des Issue-Vokabulars
  `running|stalled|blocked|done|dead|unknown` ist reine Darstellung und muss dieser Reihenfolge
  folgen; `dead` gilt nur für `running` (oder leer→`running`) mit belegtem Terminal-Signal
  (`session_end` bzw. `agent_end` mit Status außerhalb `None`/`""`/`success`/`done`/`completed`,
  neuer als der `running`-Record und nicht von neuerem `agent_start`/Erfolg überholt, M-5) oder
  Hard-Deadline-Überschreitung. `agent_end` mit Erfolg ist normale Fertigmeldung (Konflikt →
  `SourceGap(deviation)`, nicht `dead`). `blocked_reason` wird nur aus Checkpoint
  `status_summary`/`next_step`/`result` und Progress `details`/`impact` belegt (m-6: keine
  Recovery-Quelle); fehlt er bei `status="blocked"`, entsteht `SourceGap(kind="missing")`.
  `dead` löst keine Aktion aus.
- **Konsequenzen:** eine Wahrheit für Task-Status; ehrliche Degradation; `progress.py` bleibt
  unverändert; `Checkpoint` (`checkpoint.py:260-307`) fehlen `role`/`started_at` und keine
  Quelle hat ein separates Rollenfeld → `role` ist regelbasiert `""` (m-4), `started_at` =
  Minimum der gültigen, aware-UTC-normalisierten Zeitstempel der **eigenen** Zeilen-Records
  (Checkpoint-Epoch-Float und Progress-/Viz-ISO-Strings; naiv/unparsebar ungültig; keine
  session-weiten Events; `None` ohne gültigen Zeitstempel, m-10).

### ADR-4 — Config-Defaults dokumentiert, nicht im Schema materialisiert

- **Entscheidung:** Top-Level-Block `agent_status` ohne `default`-Keywords in verschachtelten
  Properties; Defaults in `description` und `resolve_agent_status_config` (Findings im Format
  `agent_status.<key>: <problem>; using <default>`).
- **Konsequenzen:** `--fill-defaults`-Byte-Identität bleibt stabil; ungültige Config bricht
  keinen Sync.

### ADR-5 — Read-only-CLI über `_STDOUT_CLEAN_MODES` + `allow_setup=False` (M1/M-1/M-2)

- **Kontext:** `_build_context` ruft im Self-Host-Repo (`agent_meta_root == cwd`,
  `scripts/lib/cli_commands.py:914-918`) `update_roles_enum`/`update_providers_enum` **immer**
  auf; beide lesen das Schema und schreiben `config/project-config.schema.json` nur, wenn
  `dry_run=False` (`scripts/lib/schema.py:102-113`, `:201-212`, `write_atomic` an
  `:113`/`:212`). `_build_context` druckt ein Dry-Run-Banner (`cli_commands.py:908-909`) und
  das Auto-Detect-Banner auf stdout (`:959`) und startet ohne auflösbare Config den
  interaktiven Setup-Wizard (`:961-970` → `scripts/lib/setup.py:378-579`; Prompts/Preview auch
  im Dry-Run, `setup.py:30-46`, `:553-560`).
- **Entscheidung:** `"agent_status"` (Parser-Dest `sync.py:626-1102`) in `_STDOUT_CLEAN_MODES`
  (`sync.py:1473-1475`) aufnehmen. Der bestehende Zweig in `main()` (`sync.py:1567-1577`) setzt
  vor `_build_context` `args.dry_run=True` und leitet stdout per `redirect_stdout(sys.stderr)`
  um. Zusätzlich erhält `_build_context(args, agent_meta_root, log, *, allow_setup: bool =
  True)` den Schalter `allow_setup`; `main()` übergibt `allow_setup=not
  getattr(args, "agent_status", False)`. Bei `allow_setup=False` und fehlender Config nach
  Auto-Detect wird **kein** `run_setup_wizard` aufgerufen, sondern ein `_SyncContext` mit den
  Pflicht-Basiswerten `args`, `log`, `agent_meta_root` (`cli_commands.py:530-533`) sowie
  `config={}`, `project_root=Path.cwd()`, `config_path=cwd/".meta-config"/"project.yaml"`,
  `variables={}`, `platforms=[]`, `viz_cfg={}` und
  `harness=<Ergebnis von _resolve_and_guard_harness(args, agent_meta_root, Path.cwd(), log)>`
  (nicht hart `None`) geliefert; der Handler ergänzt
  `SourceGap(source="config", kind="missing")` und rendert die Defaults (Exit 0).
- **Konsequenzen:** **stdout** enthält nur die gerenderte Ausgabe (`table`/`list`/`compact`)
  bzw. ist leer bei `enabled: false`; bei `--format json` ist stdout ein einzelnes gültiges
  JSON-Objekt. **stderr** darf Dry-Run-/Auto-Detect-Banner und Config-Findings tragen (nie als
  Fehler gewertet; Fehler nur über Exit-Codes). Keine Schema-Writes, keine Wizard-Prompts/
  -Ausgaben, keine Writes/WTTY-Abhängigkeit; kein neuer Sonderpfad im Framework;
  `_validate_hash_report_flags` (`sync.py:237-245`) lehnt `--hash-report` automatisch mit ab.
  Exit-Codes bleiben: 0 Erfolg (auch ohne Quellen/Config), 2 Usage/Validator, 1 unsichere
  Session/Config-Lade-/Guard-Fehler (`cli_commands.py:986-1005`, `:1069-1071`), 3 fehlender
  Framework-Checkout (`sync.py:1542-1549`).

### ADR-6 — Vollständiger Modus-Validator für Early-/Global-/Modifier-Flags (M2/m-1)

- **Entscheidung:** `_validate_agent_status_flags(parser, args)` wird in `main()`
  (`sync.py:1517-1524`) vor `--scan-staged` (`:1530`) und vor `_build_context` (`:1567`)
  registriert und lehnt `--agent-status` gegen **alle** Prädikate aus `_MODE_HANDLERS`
  (`sync.py:1425-1469`) außer dem eigenen Prädikat/Handler `agent_status` (analog
  `_validate_progress_flags`, `sync.py:340-345`), alle Early-/Global-Flags (`--clear-cache`, `--test-plugin`,
  `--update-models`, `--adopt-upstream`, `--render-standalone`, `--admin-only`, `--admin`,
  `--add-skill`, `--setup`, `--scan-staged`, `--hash-report`, `--init`, `--check`,
  `--dry-run`) sowie die Sync-/Ausgabe-Modifier (`--json`, `--fail-on-p0`, `--viz`,
  `--viz-mode`) ab (Exit 2); Diagnose über `_handler_flag_name` (`sync.py:180-188`).
  Kompatibel bleiben `--config`, `--no-local-config` und `--harness`; die verbleibenden in
  Spec IC-3 gelisteten Begleitflags sind ohne ihren (abgelehnten) Elternmodus inert, kein
  Fehler. Nicht inert sind `--include-semantic`, `--accept`, `--accept-runtime`, `--preview`:
  `_validate_optimize_flags` (`sync.py:281-282`) bzw. `_validate_apply_flags`
  (`sync.py:310-317`) lehnen sie ohne ihren Elternmodus bereits ab (Exit 2).
- **Konsequenzen:** kein Early-Exit oder Seitenpfad kann den Validator umgehen; parametrisierte
  Tests decken die vollständige Liste ab (inkl. erlaubter und inerter Flags).

## 6. Komponenten

| Komponente | Ort | Aufgabe |
|---|---|---|
| Aggregator/Renderer | `scripts/lib/status_view.py` (neu) | `resolve_agent_status_config`, `normalize_agent_status`, `classify_liveness` (inkl. `dead_after_minutes`/`terminal_signaled`; autoritative Reihenfolge M-3), `collect_status`, `render_status` (Kopf mit `Scope`/`Session` in allen Formaten, M-7); Dataclasses `SourceGap`, `AgentStatusRow` (inkl. `blocked_reason`, `role` regelbasiert `""`), `StatusSnapshot` (`session_id=None` bei Legacy), `AgentStatusConfig`; Imports nur Stdlib + `lib.progress` (`STATUSES`, `STATUS_ALIASES`, `read_progress`), `lib.checkpoint`, `lib.recovery`, `lib.viz`, `lib.consistency.spec_plan`, `lib.plan_identity`; kein eigener Progress-Pfad-Resolver; Plan-Frontmatter-Klassen-Token (M-4) |
| CLI-Modus | `scripts/sync.py`, `scripts/lib/cli_commands.py` (geändert) | `--agent-status` exklusiv read-only; Flags `--session`, `--all`, `--format`, `--detail`; `ctx.read_only=True`; Exit 0 auch bei fehlenden Quellen/ohne Config; stdout-Purity (nur Render-Ausgabe bzw. leer/JSON; M-1); M-2: `_build_context(..., *, allow_setup=True)`, Aufruf mit `allow_setup=False` für `--agent-status` → kein Setup-Wizard, Defaults + `SourceGap(config, missing)`; M1: `agent_status` in `_STDOUT_CLEAN_MODES` (`:1473-1475`); M2: `_validate_agent_status_flags` vor `--scan-staged`/`_build_context` (`:1517-1531`); Exit-Codes 0/1/2/3 |
| Command | `commands/1-generic/status.md` (neu) | prompt-only, `allowed-tools: ["Bash","Read","Glob"]`, ruft `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS` |
| Schema | `config/project-config.schema.json` | Top-Level `agent_status`, `additionalProperties: false`, Enums, `liveness`-Block (`stall_after_minutes` `minimum: 1`, m-5) |
| Doku | `docs/api/slash-commands.md`, `docs/guides/features/commands.md`, `docs/api/cli-reference.md`, `docs/howto/agent-status.md`, `README.md`, `CHANGELOG.md`, `docs/INDEX.md` | Referenzen, Howto, Zähler 26→27, Änderungslog, Index zweistufig (m-2; separat Orchestrator) |
| Tests | `tests/test_status_view.py`, `tests/test_agent_status_cli.py`, `tests/test_status_command.py` | Fixture-basiert, ohne `gh`/Netz/Subprozess; Read-only-Beweis; Schema-/Frontmatter-/Doku-Konsistenz |
| Rebaseline | `tests/fixtures/ac01-baseline/hashes.json`, `tests/test_opencode_v2_surface.py`, `.meta-config/rebaseline-log.jsonl` | 7 Renders + 7 Managed-Indizes (3 Namensformen) + 7 `generated-file-hashes.json` = 21 Keys |

## 7. Datenquellen und Präzedenz

Präzedenz pro Feld (erste Quelle gewinnt, niedrigere füllt nur Lücken):

1. **Checkpoint-Store** (`.meta-viz/checkpoints`, `CheckpointStore.from_config`) — autoritativ
   für Session/Agent/Task/Status/`task_ref`/`next_step`/Timestamp.
2. **Plan-Ledger** (`parse_task_ledgers` + `TASK_HEADER_RE`, `derive_plan_id`) — Tasks,
   Checkbox-Zähler (Tasks und Steps), offener/next Task, Plan-Referenz; Plan-Frontmatter
   `klasse:`/`class:` liefert den Task-Klassen-Token für die Liveness-Schwellen (M-4; Präzedenz
   `docs/plans/2026-12-06-handoff-command-plan.md:8`, `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9`).
3. **Progress-Store** (`lib.progress.read_progress`, `scripts/lib/progress.py:648-700`, löst den
   Progress-Root über `progress_dir` selbst auf; **kein** eigener Resolver in `status_view.py`)
   — Events mit `agent`, `status`, `percent`, `step/total`, `details`, `impact`, `ts`.
4. **Handoff/Rehydrate** (`lib.recovery` read-only; optional letzter Handoff-Block unter
   Scratch) — füllt Session-/Next-Step-Lücken; kein Schreiben; liefert **keine**
   `blocked_reason`-Quelle (`recovery.py:49-75` hat kein solches Feld, m-6).
5. **Viz-Events** (`viz.read_events` inkl. Legacy-`events.jsonl`, `viz.list_sessions`) — letzte
   zeilengebundene Aktivitätszeitpunkte (niedrigste Präzedenz) und belegte Terminal-Signale
   (M-5); session-weite Events zählen nie als per-Row-`started_at` (m-10). Viz-`task_id` ist eine
Korrelations-UUID (`scripts/viz-logger.py:223-226`), keine Task-ID; die Viz-Zeilen-ID fällt
daher praktisch auf `agent` zurück (erwartetes Verhalten, kein Widerspruch zu `task_ref`). Die
Checkpoint-Fallback-Identität `(session_id, agent, task_id, task_description)` stützt sich auf
`checkpoint.py:292-307` (Felder) und `:569-575` (`session_id`, da `to_dict()` es nicht enthält).

**Zeitnormalisierung (m-10):** Checkpoint-`timestamp` ist Epoch-`float` (`checkpoint.py:288`),
Progress-/Viz-`ts` sind ISO-Strings; beides wird als aware UTC `datetime` normalisiert
(Epoch → `datetime.fromtimestamp(v, tz=timezone.utc)`; ISO mit `Z`/Offset → UTC). Naive oder
unparsebare Werte sind ungültig (keine „Reparatur“), zählen nicht für Liveness und werden
gegen `None`/ungültig behandelt.

**Session-Kandidaten und -Auswahl (m3/m-11):** Kandidaten sind die Vereinigung aus
(1) Checkpoint-Session-Dateien (`CheckpointStore.list_sessions`, `checkpoint.py:673-680`,
Zeitstempel `updated_at` Epoch-UTC, `checkpoint.py:569-575`/`:702`, Fallback `created_at`, sonst
`None`), (2) `viz.list_sessions(project_root)` (`viz.py:1375-1386`, Glob `events-*.jsonl`,
jüngstes gültiges `ts`) und (3) dem Legacy-Log `.meta-viz/events.jsonl` (`viz.py:820`
`EVENT_LOG`, gelesen über `viz.read_events`, `viz.py:1337-1372`; Kandidat mit
`session_id=None`). Verglichen wird in normalisierter aware UTC; Kandidaten ohne gültigen
Zeitstempel ranken deterministisch zuletzt. `scope="current"` ohne `--session` nimmt den
Kandidaten mit dem größten Zeitstempel (Tie-Break: Checkpoint vor Viz, dann lexikographisch
größere Session-ID); gewinnt das Legacy-Log, ist `Snapshot.session_id=None`.
`CheckpointPathError` (`checkpoint.py:251-257`, aus `_guard_dir` `:417-432`) wird
`SourceGap(source="checkpoint", kind="unavailable")`; fehlt jeder Kandidat → leere Ausgabe,
Gaps, Exit 0. `scope="all"` vereinigt alle Kandidaten.

Abweichungen werden nicht gemittelt: höhere Präzedenz bleibt sichtbar, Abweichung wird
`SourceGap(kind="deviation")` (bei `detail="full"` mit Quellwerten). Fehlende Quelle →
`SourceGap(kind="missing"|"unavailable")`; fehlt jedes Aktivitätssignal, ist Liveness `unknown`,
nie `alive`. `blocked_reason` folgt derselben Präzedenz (Checkpoint
`status_summary`/`next_step`/`result` zuerst, dann Progress `details`/`impact`; keine dritte
Quelle, m-6); ohne Grund → `blocked_reason=""` + `SourceGap(missing)`. `role` ist regelbasiert
`""` (m-4); `started_at` = Minimum gültiger, aware-UTC-normalisierter Zeitstempel der **eigenen**
Zeilen-Records (Checkpoint/Progress/zeilengebundene Viz-Events; keine session-weiten Events;
sonst `None`).
`status_view` schreibt nichts (keine direkten Write-/Lock-/`mkdir`-/Subprocess-APIs;
`progress.py:28` importiert `write_atomic` transitiv, das ist zulässig).
Optionale `git`/`gh`-Anreicherung nur im Command-Prompt; nicht verfügbar → Lücke.

## 8. Status- und Liveness-Vokabular

- **Task-Status:** `pending | running | blocked | done | failed` (aus `lib.progress.STATUSES`);
  Aliase `in_progress→running`, `completed→done`, `timeout→failed`; unbekannt → Gap + leere
  Zelle.
- **Liveness (M-3, autoritative Reihenfolge wie Spec IC-2):** `liveness.enabled: false` oder
  `pending|blocked|done|failed` → `not_applicable`; leerer/unbekannter Status → `unknown`
  (nicht `not_applicable`); nur `running`: belegtes Terminal-Signal → `dead`; ohne gültigen
  Timestamp/ungültige Schwelle → `unknown`; Alter > Hard-Deadline (`dead_after_minutes`) →
  `dead`; Alter > weiche Schwelle → `suspect_stalled`; sonst `alive` (nur „Aktivität im
  Fenster beobachtet“, kein Prozess-/Session-Beweis). Naive/unparsebare Zeitstempel gelten als
  `unknown`, nicht als „aktuell“.
- **Terminal-Signal (M-5):** exakt `session_end` derselben Session ODER `agent_end` mit
  `status not in (None, "", "success", "done", "completed")` (Code-Status-Enum `success`/`error`,
  `viz-logger.py:210-214`; Report-Default `done`, `viz-report.py:192`), jeweils für dieselbe
  Identität (`task_id`/`task_ref`, sonst `agent`), strikt neuer als der jüngste
  `running`-Record und nicht von einem jüngeren `agent_start`/erfolgreichen `agent_end`
  überholt (nur der jüngste Record pro Identität zählt). `agent_end` mit Erfolg ist normale
  Fertigmeldung → bei Statuskonflikt `SourceGap(deviation)`, **nicht** `dead`. `dead` löst
  keine Aktion aus (#1672 out of scope).
- **Issue-#1720-Vokabular → `(status, liveness)` (M3/M-3, nur Darstellung):** `running` →
  `running` + `classify_liveness`; `stalled` → `running` + `classify_liveness` (nur
  `suspect_stalled`, wenn die Regeln es ergeben); `blocked` → `blocked`/`not_applicable` +
  `blocked_reason`; `done` → `done`/`not_applicable`; `dead` → `dead` nur mit belegtem
  Terminal-Signal/Hard-Deadline (für die Zuordnung gilt die Zeilen-Einstufung `running`; bei
  leerem Quellstatus wird dafür `running` angenommen und `classify_liveness` erhält `running` —
  leerer Status bleibt dort `unknown`, Schritt 3), sonst Regel-Ergebnis +
  `SourceGap(deviation)`; `unknown` → `unknown` bzw. Quellstatus gemäß Reihenfolge (`unknown` ≠
  `not_applicable` bei leerem Status). Rohwerte werden nie ungeprüft gespeichert; die Tabelle
  darf `classify_liveness` nie widersprechen.
- **Schwellen:** S 10 min (Hard 15), M 20 (30), L/XL 60 (90) aus
  `rules/1-generic/worker-liveness.md:18-22`; Quelle ist der Plan-Frontmatter-Token
  `klasse:`/`class:` (`_PLAN_CLASS_RE`, M-4), `agent_status.liveness.stall_after_minutes`
  überschreibt das No-activity-Fenster; unbekannte/fehlende Task-Klasse folgt Spec Q5
  (Empfehlung 10/15). `collect_status` hat keinen `task_class`-Parameter; die Klassen-Tabelle
  ist zusätzlich direkt über `classify_liveness(threshold_minutes=…, dead_after_minutes=…)`
  testbar. Keine Check-ins, keine Worker-Control-Tools, kein Interrupt.

## 9. Proaktive Aktualisierung — ehrliche Grenzen

Issue-AK: „mindestens ein proaktives Update erreicht die Main Chat ohne Nachfrage“. Eine
provider-agnostische Bibliothek/CLI kann nicht in die Main Chat pushen; Push ist Harness-Sache.

- **On-demand (Default):** `/status` bzw. `sync.py --agent-status`.
- **Event (`cadence: event`, advisory):** Der Orchestrator-Vertrag verlangt bereits eine
  Status-Tabelle bei jedem Batch-Mitglieds-Abschluss und BARRIER
  (`snippets/orchestrator/status-table.md`). Dort kann derselbe Renderer
  (`--agent-status --format compact`) laufen — sofern der Orchestrator einen read-only Pfad
  hat. Genau der fehlte in der Issue-Session; dort bleibt manueller Aufruf nötig. **Option A
  (m-12):** nur diese Call-/Renderer-Nutzung wird dokumentiert/getestet; **keine** Änderung an
  `snippets/orchestrator/status-table.md` oder Orchestrator-Templates — eine Template-Änderung
  wäre neuer Scope und müsste Scope/Rebaseline (21 Keys) explizit revidieren.
- **Intervall (`cadence: interval`):** rein advisory; kein Timer/Poller.
- **Tier-A-Chat-Push:** existiert heute nur als `current.md`-Schreibpfad
  (`CheckpointStore._write_progress_file`) und ist kein generischer Main-Chat-Push.

Der Issue-AK ist durch die Bibliothek allein nicht vollständig erfüllbar. Spec Q2 entscheidet
zwischen Event-Pfad am BARRIER (Empfehlung), Verweis an #1672 oder Hook/Timer (größerer Scope).
**Q2 ist bindende Freigabebedingung:** Q2 muss vor `Status: APPROVED` entschieden sein;
AC-STATUS-25 ist bis dahin nicht abnehmbar (Info aus Review-Runde 1).

## 10. Provider-Parität

- Command-Rendering hängt allein an `commands: true` in
  `config/provider-capabilities.yaml`: 7 Provider erhalten `commands/1-generic/status.md`
  (Claude `:510`, Opencode `:639`, Gemini `:780`, Continue `:945`, Copilot `:1057`, Mammouth
  `:1177`, ZCode `:1436`); Codex (`:1311`), KimiCode (`:1556`), Hermes (`:1700`)
  (`commands: false`) nutzen dokumentiert den CLI-Fallback.
- Die vollständige Provider-×-`commands`-Matrix (10 Provider, Flag-Wert, Command vs.
  CLI-Fallback) steht in `docs/howto/agent-status.md` und `docs/api/cli-reference.md`
  (m1); abgeleitet aus `config/provider-capabilities.yaml:486-1700`.
- Keine Provider-Namen im Code, keine Provider-Equality-Zweige.
- Liveness-Aussage ist überall gleich konservativ, weil sie nur lokale Artefakte liest und
  keine Provider-API behauptet.

## 11. Change Surface und Rebaseline

Neu: `scripts/lib/status_view.py`, `commands/1-generic/status.md`,
`docs/howto/agent-status.md`, drei Testdateien.

Geändert: `scripts/sync.py`, `scripts/lib/cli_commands.py` (`_build_context(...,
allow_setup=True)`-Hook M-2), `config/project-config.schema.json`,
`docs/api/slash-commands.md`, `docs/guides/features/commands.md`, `docs/api/cli-reference.md`,
`README.md`, `CHANGELOG.md`, `docs/INDEX.md` (Orchestrator), `tests/fixtures/ac01-baseline/hashes.json`,
`tests/test_opencode_v2_surface.py` (Digest), `.meta-config/rebaseline-log.jsonl`.

**`docs/INDEX.md` (M5/m-2, zweistufig, nie gemischt; `specs` = `indexed`, `plans` = `indexed`,
`howto` = `aggregate:task recipes`, `rules/1-generic/doc-index-freshness.md:22,24,30`):**
**(a) Spec/Design/Plan-PR:** zwei neue Spec-/Design-Zeilen am Ende des 2026-12-Blocks (nach
`docs/INDEX.md:326`), `## specs (163)` → `## specs (165)` (`INDEX.md:269`); liegt der Plan im
selben PR, eine neue Plan-Zeile in `## plans (153)` → `(154)` (`INDEX.md:89`); `Stand`-Zeile
(`INDEX.md:5`) per `python3 scripts/doc-index-check.py --fix` neu berechnen. **(b)
Implementierungs-PR:** erst wenn `docs/howto/agent-status.md` in diesem PR existiert,
Howto-Aggregat `| [howto/](howto/) | 8 |` → `9` (`INDEX.md:678`) und `Stand`-Zeile erneut per
`--fix`. Bearbeitung durch den Orchestrator nach dem jeweiligen Doku-Lauf,
`doc-index-check.py` Exit 0.

**Rebaseline-Fallen (aus Handoff-Spec):** `commands/` ist nicht in `CLASS_ALLOWLIST` und
`derive_expected_stems` mappt es nicht → zwei Läufe: Lauf 1 nur Command-Datei im Baum mit
`--expect 'commands/1-generic/status.md'` und `--expect-key` für `*commands/status.*`,
`*prompts/status.*`, `*/commands/.agent-meta-managed`, `*/prompts/.agent-meta-managed`,
`*/prompts/.agent-meta-commands-managed`, `*/.meta-config/generated-file-hashes.json`;
Lauf 2 (Doku/CHANGELOG) danach. `--check-only` ist für die
`generated-file-hashes.json`-Keys blind (#1475) → Beweis zusätzlich über Write-`--json`
(21 Keys). Keine Agent-Renders, keine Golden-Änderungen.

## 12. Risiken

| Risiko | Wirkung | Minderung |
|---|---|---|
| Vokabular-Drift (`in_progress`, `completed`, `timeout`) | falsche Anzeige | Import aus `lib.progress`, Alias-Test, unbekannt → Gap |
| False-positive Liveness | lange Tasks wirken gestallt | `suspect_stalled` statt `stalled`, Schwellen aus worker-liveness, Override, Doku „alive = kürzlich aktiv“ |
| Provider-Parität | 3 Provider ohne Command | CLI-Fallback dokumentiert, `commands`-Flag-Gate, Test |
| Kontextkosten | große Tabellen in Orchestrator-Kontext | `compact`/`summary`, CLI statt Agent |
| Rebaseline-Drift | Rollback/Exit 3, blinder `--check-only` | zwei Läufe, enge Globs, 21-Keys-Beweis |
| Scope Creep #1672 | Aktionen/Interrupts schleichen sich ein | harte Nicht-Ziele, Grep-Guard, kein Daemon |
| Read-only-Verletzung/Setup-Wizard | Writes in `.meta-viz/`, Self-Host-Schema-Writes/Banner aus `_build_context` (`cli_commands.py:908-909`, `:914-918`, `:959`), Setup-Wizard/Prompts ohne Config (`:961-970`, `setup.py:30-46`, `:553-560`) | `agent_status` in `_STDOUT_CLEAN_MODES` (`sync.py:1473-1475`), `allow_setup=False` (M-2), keine Schreib-Imports in `status_view.py`, Baum-Digest-/mtimes-Test inkl. Self-Host-Fixture, Stdout-Purity-Tests |
| Validator-Lücken (M2/m-1) | Early-/Global-/Modifier-Flags umgehen Modus-Exklusivität | vollständige Flag-Liste (inkl. `--json`, `--fail-on-p0`, `--viz`, `--viz-mode`) in `_validate_agent_status_flags` vor `--scan-staged`/`_build_context`, parametrisierte Tests inkl. erlaubter/inerter Flags |
| Zeit-/Klassen-Drift (m-10/M-4) | Epoch- vs. ISO-Vergleich, naive Zeit, fehlende Klasse | zentrale aware-UTC-Normalisierung, naive/unparsebar ungültig, Plan-Frontmatter-Klasse + Q5-Fallback, Unit-Tests |
| Schema-`fill-defaults` | Byte-Identität bricht | kein `default` im Block, Fill-Defaults-Test; `stall_after_minutes.minimum=1` passend zum Resolver (`> 0`, m-5) |

## 13. Offene Entscheidungen

Q1–Q9 stehen mit Optionen, Empfehlung und Trade-offs in
`docs/specs/2026-12-30-status-command-spec.md` (`## Offene Fragen + Risiken`). Sie werden
einzeln vor der Freigabe entschieden; `Status: Entwurf` blockiert Plan und Implementierung.
**Q2 ist bindende Freigabebedingung** (muss vor `Status: APPROVED` entschieden sein); AC-STATUS-25
ist an Q2 gekoppelt.

## 14. Trace-Anker und Quellen

- `spec-id: SPEC-status-command-2026-12-30`
- Spec: `docs/specs/2026-12-30-status-command-spec.md`
- Issue #1720; Abgrenzung: #1672, #1357, #1773, #681.
- Gelesen am 2026-12-30: `commands/1-generic/handoff.md`,
  `docs/specs/2026-12-06-handoff-command-spec.md`, `snippets/orchestrator/status-table.md`,
  `scripts/lib/{progress,progress_view,checkpoint,rehydrate,recovery,viz}.py`,
  `scripts/lib/consistency/spec_plan.py`, `scripts/sync.py` (`:158-188`, `:237-245`,
  `:326-350`, `:626-1102`, `:1425-1475`, `:1513-1531`, `:1567-1579`),
  `scripts/lib/cli_commands.py:837-1048`, `scripts/lib/schema.py:34-121`, `:124-220`,
  `scripts/lib/setup.py:30-46,378-579`,
  `scripts/lib/progress.py:28,37-42,116-190,648-700`,
  `scripts/lib/checkpoint.py:104,251-257,260-307,417-432,569-575,628-680,702`,
  `scripts/lib/viz.py:820,1081-1091,1337-1372,1375-1386`,
  `scripts/viz-report.py:176-229`, `scripts/viz-logger.py:198-200,210-214,223-226`,
  `scripts/lib/recovery.py:49-75,326-329`,
  `config/provider-capabilities.yaml:486-1700`, `config/project-config.schema.json`,
  `rules/1-generic/{worker-liveness,spec-plan-workflow,doc-index-freshness}.md`,
  `docs/INDEX.md:5,89,269,326,678`, `docs/api/slash-commands.md`,
  `docs/guides/features/commands.md`, `README.md`,
  `docs/plans/2026-12-06-handoff-command-plan.md:8`,
  `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9`,
  `tests/{test_handoff_command,test_commands_docs_consistency,test_rebaseline_helper}.py`.
