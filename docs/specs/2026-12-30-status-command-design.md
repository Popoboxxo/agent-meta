# Agent-Status-Reporter (`/status`, `sync.py --agent-status`) — Design

> Status: Entwurf (2026-12-30)
> Revision: Rev. 7 (2026-12-30) — Review-Runde Rev. 6 eingearbeitet: F1 `--probe-response`/`--probe-state` nur mit `--status-probe-merge` (nicht `--agent-status`); F2 keine Kürzung: `PROBE_TEXT_LIMITS` sind Schema-/Validierungsgrenzen, Überlänge → `invalid`-Record → `SourceGap(probe, invalid)`, Sanitization nur Host-Pfad-/Secret-Redaktion (best-effort); F3 gemergte `blocked`-Zeilen ohne Grund → `SourceGap(probe, missing)`; F4 `progress` nur in `json` (Row-Feld) und `detail="full"` (`progress=<done>/<total>`), `table`/`list`/`compact` behalten IC-2-Spalten in `summary`/`normal`; F5 Handler-Reihenfolge Config → `enabled=false` Exit 0 ohne Probe-Datei-I/O → Probe lesen/validieren → `collect_status` → Config-Gap → Merge → Render; F6 Discovery exakt `--agent-status $ARGUMENTS --format json` (`--format json` zuletzt), finaler Merge-Aufruf mit Nutzer-Format/Detail; F7 gemeinsame Schwelle `status_view.resolve_liveness_thresholds(...)` für `collect_status` und `status_probe.merge_probe_results`; F8 R7 nennt beide Modi in `_STDOUT_CLEAN_MODES` und `allow_setup=False`; F9 Kategorie „Kontroll-/Nicht-Query-Tools" (verifiziert `TaskStop`, `send_input`, `close_agent`, `wait_agent`; `interrupt`/`stop`/`kill` nur generische Guard-Namen); F10 Dateischätzung ~30–34; I1 `PROBE_ERROR_KINDS` in der Komponententabelle; I2 Gap-Text „no probe tool declared"; I4 `--detail` (exakt) vs `--details` (Präfix), mehrdeutige Abkürzung → Exit 2. Q1–Q9 unverändert entschieden (Q1 = C + capability-gated Live-Probe-Schicht; Q2–Q9 = A; Q2 = A finalisiert AC-STATUS-25); Status bleibt `Entwurf`, Nutzer-`APPROVED` steht aus.
> Issue: #1720 — feat: provider-agnostic agent status reporter for the main chat (unified, configurable format + fleet liveness check)
> Verwandt: #1672 (Watchdog: Detect/Interrupt/Rescue — **out of scope**), #1357 (progress events/store), #1773 (keine Micro-Subagent-Spawns), #681 (worker-liveness guidance)
> spec-id: SPEC-status-command-2026-12-30
> Zuordnung: Systemdesign (XL / Architectural). Implementierbare Spec: `docs/specs/2026-12-30-status-command-spec.md`
> Klassifikation: **XL / Architectural** (F7: öffentliche Command-/CLI-/Config-Contracts, Schema-Änderung, mehrere Subsystem-Grenzen; ~30–34 Dateien inkl. Tests/Doku/Rebaseline)
> Freigabe: **Q1–Q9 sind am 2026-12-30 durch den Nutzer entschieden** (Q1 = C + capability-gated Live-Probe-Schicht; Q2–Q9 = A; Protokoll in §13). `Status: Entwurf` bleibt bis zur expliziten Nutzer-Freigabe (`APPROVED` mit Datum); erst danach dürfen Plan oder Code entstehen. Keine offene Q-Bedingung mehr; Q2=A ist entschieden und AC-STATUS-25 finalisiert.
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
   Werte; bleibt strikt artefaktbasiert (fünf Quellen, keine Probe-Symbole/Flags).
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
   nutzen dokumentierten CLI-Fallback; explizite Provider-Matrix (inkl. neuer Capability
   `worker_status_probe_tools`) in `docs/howto/agent-status.md` und `docs/api/cli-reference.md`.
   Kein `if provider == ...`.
7. Collector-Schnittstelle bleibt für #1672 wiederverwendbar, ohne Aktionen in diesem Scope.
8. **Optionale capability-gated Live-Probe (Rev. 6, Q1 = C):** Der prompt-only Command
   `/status` darf über deklarierte read-only Query-Tools (`worker_status_probe_tools`)
   laufende Worker/Sessions abfragen (`status-query-v1` → `status-response-v1`) und die
   Antworten fail-soft per reinem `merge_probe_results` in ein gemergtes Modell mergen
   (Probe höchste Präzedenz, `sources.probe` `ok|empty|unavailable`, Gaps bei
   Timeout/invalid/unavailable). Der Merge lebt im **separaten** read-only Modul
   `scripts/lib/status_probe.py` (einseitiger Import von `status_view`, rein lokale
   Verarbeitung vorgelieferter Antwort-Texte, keine Messaging-/Netz-/Subprocess-/Writes) und
   im **separaten** CLI-Modus `--status-probe-merge` (`--probe-response`/`--probe-state`);
   `status_view.py`/`--agent-status` bleiben strikt read-only Artefakt-Aggregatoren. Die
   Capability darf Provider-Messaging-Tools referenzieren, die auch in
   `worker_control_tools` stehen; der Command-Vertrag beschränkt ihre Nutzung auf genau eine
   Query pro laufendem Worker und verbietet jede Kontroll-Aktion.

## 3. Nicht-Ziele

- **Kein #1672:** keine Stall-Aktion, kein Interrupt/Stop/`TaskStop`/`close_agent`/`send_input`
  als Kontrolle, kein WIP-Rescue, keine Session-Reconciliation, keine Prozessbäume. Die
  Live-Probe ist **ausschließlich Query/Read** (ein `status-query-v1` pro laufender Zeile,
  Antworten lesen); fehlende Query-Capability ist eine dokumentierte Lücke
  (`SourceGap(probe, unavailable)`), kein Fehler.
- Kein neuer Agent, keine neue Rolle, kein `requires_roles`, kein Agent-Dispatch.
- Kein Daemon, kein Poller, kein Scheduler/Timer; `cadence`/`interval_seconds` sind advisory;
  die Probe hat ein fixes 60-s-Gesamtbudget, keinen Retry, keine Schleife.
- Keine Persistenz: `status_view` schreibt nichts, auch nicht in `.meta-viz/`; auch die Probe
  schreibt nichts (keine Heartbeats/Checkpoints).
- **Keine Messaging-/Provider-API-Ausführung aus Bibliothek/CLI:** kein Import/Aufruf von
  Session-/Messaging-Tools/-APIs, kein Netzwerk, kein Subprozess und keine Writes in
  `status_view.py`, `status_probe.py`, `--agent-status` oder `--status-probe-merge`;
  `status_probe.py` importiert `status_view` einseitig (nie umgekehrt) und verarbeitet nur
  vorgelieferte Antwort-Texte; einzige Live-Query-Stelle ist der Prompt-Block in
  `commands/1-generic/status.md` über die Capability `worker_status_probe_tools`; der
  Merge-Modus mergt nur vorgelieferte Antwort-Texte. `git`/`gh` nur optional read-only im
  Command-Prompt.
- **Kein Worker-seitiger Message-Handler:** `response_contract`/Reply-Instruktion sind
  best-effort; Worker ohne Handler → Prosa/invalid → `invalid`-Gap (Follow-up, out of scope).
- Kein Ersatz/geändertes Verhalten von `--progress-report`, `--rehydrate`, `--checkpoint`,
  `/handoff`; keine Änderung an Agent-Templates, an den 26 bestehenden Command-Quellen oder an
  `progress.py`.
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
| Capabilities | `config/provider-capabilities.yaml:486-1790` (`commands: true` an `:510` Claude, `:639` Opencode, `:780` Gemini, `:945` Continue, `:1057` Copilot, `:1177` Mammouth, `:1436` ZCode; `commands: false` an `:1311` Codex, `:1556` KimiCode, `:1700` Hermes; `worker_control_tools` an `:555` Claude `["SendMessage","TaskStop"]`, `:853` Gemini `["send_message"]`, `:1350` Codex `["send_input","close_agent","wait_agent"]`, sonst `[]`; `surface_verified_state.commands: UNVERIFIED` bei allen); `opt_in_capabilities` `:432-483`; `scripts/lib/providers.py:862-905` (`load_provider_capabilities`), `:956-988` (`merge_capability_sources`) | Command-Parität ohne Provider-Namen; Matrix in Howto/CLI-Reference; neue Capability `worker_status_probe_tools` (Dual-Use-Messaging-Tools erlaubt, Command-Vertrag nur Query; Kontroll-/Nicht-Query-Tools verboten; **nicht** in `opt_in_capabilities`, nicht über `provider-options` überschreibbar, von Loadern unverändert geladen) |
| Command-Rendering | `scripts/lib/commands.py:307-483` (`sync_commands_for_provider`; `:348` lädt `capabilities`; `:424-426` `substitute`+`strip_inactive_conditional_blocks` mit globalem `variables`; `:428-434` Format-Transform + `_apply_command_capability_fields`); `scripts/lib/sync_pipeline.py:2270-2274` reicht globales `variables` durch, gebaut in `scripts/lib/cli_commands.py:997-1000` (`ctx.variables`, `:2956-2959`); per-Provider-Capability-Variablen bisher nur für Agenten (`scripts/lib/agent_sync.py:858-965`, Aufruf `:2674`); `scripts/lib/provider_transform.py:1013` grantet `worker_control_tools` nur für Agenten-`tools` | Rev. 6: Command-Overlay `STATUS_PROBE_ENABLED`/`STATUS_PROBE_TOOLS` + capability-getriebene `allowed-tools`-Erweiterung nötig; 26 Bestands-Commands bleiben byte-identisch |
| Command-Frontmatter/Allowed-Tools | `scripts/lib/consistency/commands.py:11-81` (`check_command_frontmatter`: `allowed-tools`-Liste, `argument-hint`, `$ARGUMENTS`, `requires_roles`); `scripts/lib/commands.py:42/65` (`command_required_roles`/`_strip_requires_roles`), `:33-35` Regex; Formate: `markdown` identisch, `continue` injiziert `invokable: true`, `toml` (Gemini) verwirft Frontmatter (`_md_to_toml`) — keine Tool-Validierung für Commands | Generator-Direktive `status_probe: true` (wie `requires_roles` gestrippt) + `_apply_status_probe_allowed_tools` ergänzt deklarierte Probe-Tools nur im gerenderten Frontmatter (Claude); TOML no-op |
| Variablen/Conditional-Infrastruktur | `scripts/lib/variables.py:40-61` (`render_worker_control_tools`), `:134-178` (`_FALSE_DEFAULT_CONDITIONALS`), `:1092-1103` (`_conditional_active`), `:1171-1173` (Conditional-Whitelist), `_conditional_patterns` (if/unless/if-else); `scripts/lib/consistency/placeholders.py:83-87` (`_BUILTIN_VARS`), `:345` scannt `commands/*/*.md`; `scripts/lib/standalone.py:347-351` (Standalone-Fallbacks); `scripts/lib/consistency/hook_known_tool_names.py:38` (`_CAPABILITY_TOOL_KEYS`); `scripts/lib/config.py:5236-5262` (globaler Worker-Control-Builder) | neue Variablen registrieren (Whitelist, false-default, `_BUILTIN_VARS`, Standalone); **nicht** in `build_variables` global (kein Builder-Ratchet) |
| Provider-Tools-Whitelist | `config/provider-tools.yaml:19` (`SendMessage`, Claude), `:51` (`send_message`, Gemini), `:79-85` (Continue/Copilot ohne Tool-Frontmatter), `:102-106` (Codex `send_input`/`close_agent`/`wait_agent`) | Probe-Tools bereits gewhitelistet → keine neuen Whitelist-Einträge für Initialmatrix; Invariantentest prüft Whitelist |
| Schema-Konventionen | `schemas/a2a-handoff.schema.json` (draft-07), `schemas/handoffs/task-spec.schema.json`; Tests nutzen `jsonschema` via `importorskip` (`tests/test_provider_entry_schema.py`) | `schemas/status-query.schema.json`/`status-response.schema.json` als draft-07, Runtime-Validator pur (ohne `jsonschema`-Pflicht) |
| Command-Zählung | `commands/1-generic/*.md` = 26 Quellen (2026-12-30); `README.md:731` „26 commands"; `docs/guides/features/commands.md:183-216` | `/status` = 27. Command; 7 Provider-Renders, 3 Managed-Index-Namen, 21 Rebaseline-Keys |
| Schema-Defaults | `config/project-config.schema.json` `progress.display`; `scripts/lib/config.py:_load_schema_defaults` | kein verschachteltes `default` (AC-1357.14) |
| Read-only CLI-Muster | `scripts/sync.py:326-350` (`_validate_progress_flags`), `:1425-1469` (`_MODE_HANDLERS`), `:1473-1475` (`_STDOUT_CLEAN_MODES`), `:1567-1579` (Dry-Run-/Stdout-Umleitung um `_build_context`, `:1580-1581` `ctx is None` → return), `:1542-1549` (Framework-Checkout-Exit 3); `scripts/lib/cli_commands.py:837-1048` (`_build_context`; `:908-909` Dry-Run-Banner, `:914-918` Enum-Aufrufe mit `dry_run=args.dry_run`, `:959` Auto-Detect-Banner, `:961-970` Setup-Wizard, `:986-995`/`:1001-1005` Config-Exit 1, `:1063-1071` Harness-Guard-Exit 1); `scripts/lib/schema.py:102-113`, `:201-212` (Write nur bei `dry_run=False`); `scripts/lib/setup.py:30-46`, `:378-579` (interaktiver Wizard, Dry-Run-Ausgabe `:553-560`) | Modus-Exklusivität, `ctx.read_only=True`, Exit 0; M1: `agent_status` **und** `status_probe_merge` in `_STDOUT_CLEAN_MODES` halten stdout rein (Banner/Findings → stderr); M-2: `allow_setup=False` für beide Status-Modi verhindert Wizard/Prompts ohne Config |

## 5. Designentscheidung (ADR-Stil)

### ADR-1 — Option C: geteilte read-only Bibliothek + CLI + dünner Command (ENTSCHIEDEN 2026-12-30)

- **Kontext:** #1720 lässt offen zwischen dediziertem Agent (A), Orchestrator-Duty (B) und
  geteilter Quelle mit #1672 (C).
- **Entscheidung (Nutzer, 2026-12-30):** **Option C** — `scripts/lib/status_view.py` als reine
  Read-only-Bibliothek, `sync.py --agent-status` als CLI-Fassade, `commands/1-generic/status.md`
  als prompt-only Wrapper. Kein Agent, keine Rolle, kein Daemon. Rev. 6 ergänzt **separat** die
  capability-gated Live-Probe-Schicht nur im Prompt-Command (Query) plus eigenes read-only
  Modul `status_probe.py` und separaten CLI-Modus `--status-probe-merge` (ADR-7/ADR-8); der
  Artefakt-Kern bleibt unverändert.
- **Konsequenzen:** deterministisch testbar ohne Netz/`gh`; funktioniert überall mit read-only
  Dateizugriff; kein Rekursionsproblem; #1672 kann `collect_status` später nutzen. Grenze:
  proaktives Pushen in die Main Chat ist damit nicht gelöst (Q2=A, Event-Kadenz §9); Live-Probe
  ist optional/best-effort und an das Command-Capability-Gate gebunden.
- **Alternativen (verworfen):** A (dedizierter Agent) bräuchte neues Template/Rebaseline aller
  Provider-Renders, hätte Rekursionsproblem und in der Issue-Session dieselbe Shell-Grenze;
  B (Orchestrator-Duty) scheitert dort an fehlender Shell, kostet Orchestrator-Kontext und ist
  nicht deterministisch reproduzierbar.

### ADR-2 — Kein Daemon, kein Poller, keine Aktionen

- **Entscheidung:** Bibliothek ist zustandslos/einlesend; `cadence`/`interval_seconds` werden
  validiert, aber nie in Timer/Loops übersetzt. Aktionen bleiben bei #1672.
- **Konsequenzen:** kein Flutungsrisiko, kein Hintergrundprozess; Proaktivität braucht einen
  Träger im Harness/Orchestrator (Q2 = A, Event-Kadenz über `status-table`/BARRIER, §9).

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
  Artefakt-Quelle hat ein separates Rollenfeld → `role` ist bei Artefakt-Zeilen regelbasiert
  `""` (m-4); nur der separate Probe-Merge darf `role` aus einer optionalen Probe-Antwort
  setzen (IC-9/IC-10, M3). `started_at` =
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
- **Entscheidung:** `"agent_status"` und `"status_probe_merge"` in `_STDOUT_CLEAN_MODES`
  (`sync.py:1473-1475`) aufnehmen. Der bestehende Zweig in `main()` (`sync.py:1567-1577`) setzt
  vor `_build_context` `args.dry_run=True` und leitet stdout per `redirect_stdout(sys.stderr)`
  um. Zusätzlich erhält `_build_context(args, agent_meta_root, log, *, allow_setup: bool =
  True)` den Schalter `allow_setup`; `main()` übergibt `allow_setup=not (getattr(args,
  "agent_status", False) or getattr(args, "status_probe_merge", False))`. Bei `allow_setup=False` und fehlender Config nach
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
  Kompatibel bleiben `--config`, `--no-local-config` und `--harness` sowie (Rev. 6) die
  Merge-Eingaben `--probe-response`/`--probe-state` **nur mit `--status-probe-merge`**
  (gegenseitig exklusiv, `-` einmal, unlesbare Datei → Exit 1; ohne Merge-Modus → Exit 2);
  `--agent-status` kennt keine Probe-Flags. Die verbleibenden in Spec IC-3 gelisteten
  Begleitflags sind ohne ihren (abgelehnten) Elternmodus inert, kein Fehler. Nicht inert sind
  `--include-semantic`, `--accept`, `--accept-runtime`, `--preview`: `_validate_optimize_flags`
  (`sync.py:281-282`) bzw. `_validate_apply_flags` (`sync.py:310-317`) lehnen sie ohne ihren
  Elternmodus bereits ab (Exit 2).
- **Konsequenzen:** kein Early-Exit oder Seitenpfad kann den Validator umgehen; parametrisierte
  Tests decken die vollständige Liste ab (inkl. erlaubter, inerter und Rev.-6-Probe-Flags nur
  im Merge-Modus).

### ADR-7 — Capability-gated Live-Probe: separates read-only Probe-Modul + Merge-Modus (Rev. 6, Q1 = C)

- **Kontext:** Die Artefakt-Sicht ist ehrlich, aber blind für laufende Worker ohne frische
  Dateischreibvorgänge (Issue #1720). Q8 = A verbietet Provider-API-Aufrufe in Bibliothek/CLI;
  Q1 = C verlangt einen dünnen prompt-only Command. Gleichzeitig muss #1672 (Kontrolle)
  außen vor bleiben. Rev. 5 hatte `merge_probe_results`/`progress` in `status_view.py` und
  Probe-Flags an `--agent-status` gehängt — das verletzte die strikte Artefakt-Trennung (B1).
- **Entscheidung (B1):** `status_view.py` und `--agent-status` bleiben der Rev.-4-Vertrag
  (fünf Artefakt-Quellen, keine `PROBE_*`-Konstanten, kein `merge_probe_results`, kein
  `progress`-Feld, keine Probe-Flags, kein `status_probe`-Import). Die gesamte Probe-Verarbeitung
  lebt in einem **separaten** read-only Modul `scripts/lib/status_probe.py` (importiert
  `status_view` einseitig; keine Messaging-/Netz-/Subprocess-/Schreibzugriffe; rein lokale
  Verarbeitung vorgelieferter Antwort-Texte) und einem **separaten** CLI-Modus
  `scripts/sync.py --status-probe-merge` mit `--probe-response PATH|-` /
  `--probe-state {unavailable,empty}` plus `--session`/`--all`/`--format`/`--detail`. Der
  Command-Flow (Rev. 7 F5/F6): (1) Discovery exakt
  `sync.py --agent-status $ARGUMENTS --format json` (`--format json` als letztes Argument,
  gewinnt gegen Nutzer-Format) als Artefakt-Basis/Discovery/Fallback; im Artefakt-only-Zweig
  `--agent-status $ARGUMENTS`; (2) Capability `false`/fehlende oder leere Tool-Liste →
  `--status-probe-merge $ARGUMENTS --probe-state unavailable` (Artefakt-Sicht +
  Standard-Gap/Hinweis „no probe tool declared; artefact-only view", I2); keine laufenden
  Ziele → `--probe-state empty`; sonst Query/Response im Prompt sammeln; (3) finaler
  `--status-probe-merge $ARGUMENTS --probe-response -` (stdin JSONL; Nutzer-Format/Detail
  wird angewandt) → Reihenfolge: `resolve_agent_status_config` → `enabled=false` Exit 0
  **ohne** Probe-Datei-/stdin-I/O → Probe lesen/validieren (I/O/UTF-8-Fehler → Exit 1) →
  `collect_status` (frisch, deterministisch) → Config-Missing-Gap → `merge_probe_results` →
  `render_merged_status` (merge-Modell `MergedStatusSnapshot`/`ProbeStatusRow`, `progress`
  nur dort; `progress` sichtbar in `json` und `detail="full"` als
  `progress=<done>/<total>`). Live-Query **nur** im Prompt-Block von
  `commands/1-generic/status.md`, gated über `worker_status_probe_tools`.
- **Capability-Dual-Use (M1, bewusst dokumentiert):** `worker_status_probe_tools` darf
  Provider-Messaging-Tools referenzieren, die auch in `worker_control_tools` stehen (Claude
  `SendMessage`, Gemini `send_message`), weil kein getrenntes read-only Query-Tool existiert.
  Der Command-Vertrag beschränkt ihre Nutzung strikt auf genau eine `status-query-v1`-Anfrage
  pro laufendem Worker und verbietet jede Resume-/Stop-/Kontroll-Aktion. **Kontroll-/Nicht-
  Query-Tools** sind per Invariantentest verboten; in `config/provider-tools.yaml` verifiziert
  sind `TaskStop` (`:20`, Claude) sowie `send_input`/`close_agent`/`wait_agent` (`:104-106`,
  Codex); `interrupt`/`stop`/`kill` sind generische Guard-Namen (nicht in der YAML). Es gibt
  kein Ausschließlichkeitsversprechen gegenüber `worker_control_tools`; die Trennung ist
  semantisch über Command-Vertrag + Invariantentest + Command-Body ohne Tool-Literale
  gesichert.
  `worker_status_probe_tools` ist eine Listen-Capability, **nicht** in `opt_in_capabilities`
  (`config/provider-capabilities.yaml:432-483`), nicht über `provider-options` überschreibbar;
  `load_provider_capabilities` (`scripts/lib/providers.py:862-905`) und
  `merge_capability_sources` (`:956-988`) laden sie unverändert (M4-Test).
- **Protokoll/Schemas:** `status-query-v1`/`status-response-v1` in neuen draft-07-Schemas
  (`schemas/status-query.schema.json`, `schemas/status-response.schema.json`); Query enthält
  Pflichtfeld `response_contract: "status-response-v1"` + Reply-Instruktion, best-effort
  (Worker ohne Handler → Prosa/invalid → `invalid`-Gap; Worker-Handler Follow-up, out of
  scope). Ein Query pro laufender Zeile (`status == "running"`), Gesamtbudget 60 s, kein
  Retry/kein Polling/keine Schleife. Merge: Probe höchste Präzedenz
  (`probe > checkpoint > ledger > progress > handoff > viz`), Artefakte füllen Lücken,
  Konflikte → `SourceGap(probe, deviation)`, `status: "unknown"` nie als Wert, `role` optional
  aus Probe (Artefakt-Rows `role=""`, M3), `progress` `(done,total)` nur im
  `MergedStatusSnapshot` (Anzeige: `json` pro Row und `detail="full"` als
  `progress=<done>/<total>`, sonst IC-2-Spalten/-Kernfelder, F4), Liveness neu via
  `classify_liveness` mit Schwellen aus der gemeinsamen
  `status_view.resolve_liveness_thresholds(...)` (F7; gleiche Schwellen, Q5=A: 10/15),
  gemergte `blocked`-Zeilen ohne Grund → `SourceGap(probe, missing)` (F3), `sources` +=
  `probe: ok|empty|unavailable`, Probe-Gaps `timeout|invalid|unavailable`; Überlänge über
  `PROBE_TEXT_LIMITS` → `invalid` (kein Truncate, F2), Sanitization nur generalisierte
  Host-Pfad-/Secret-Muster (Windows-Laufwerk, UNC, `~`, `file://`, absolute Unix-Pfade;
  best-effort; `deviation`). `format: "date-time"` wird in Tests über FormatChecker oder
  expliziten RFC3339/aware-UTC-Validator geprüft; Runtime-Validator unabhängig
  (Paritätstest). Ausschließlich Query/Read: kein Stop/Interrupt/Close/Input-Injection/
  Rescue/Session-Reconciliation, keine Writes; Antworten sind untrusted data.
- **Konsequenzen:** `status_view.py`/`--agent-status` bleiben nachweislich frei von
  Probe-Symbolen/Flags und Messaging/Netz/Subprocess (AST-/Import-Guard, AC-STATUS-27/37);
  `status_probe.py`/Merge-Modus ebenso frei von Messaging/Netz/Subprocess/Writes; fehlende
  Capability ist eine dokumentierte Lücke (`unavailable`-Gap + Hinweis, Exit 0), kein Fehler;
  Initialmatrix nur Claude (`SendMessage`, Dual-Use) und Gemini (`send_message`, Dual-Use)
  nicht-leer; Codex (`commands: false`, Kontroll-Tools `send_input`/`close_agent`/`wait_agent`)
  bewusst `[]` → nur CLI-Artefakt-Fallback; übrige `[]`. Grenzen:
  `surface_verified_state.commands` ist bei allen Providern `UNVERIFIED`, async Antworten
  können zu spät kommen → `timeout`-Gap, Artefakt-Sicht bleibt gültig, best-effort.
- **Alternativen (verworfen):** alle 10 Probe-Listen `[]` (Probe wäre bis zur Verifikation
  eines Read-only-Query-Tools faktisch unbenutzbar; Dual-Use mit engem Query-Vertrag ist
  ehrlicher dokumentiert), Merge in `status_view.py`/`--agent-status` (verletzt B1), Provider-
  API in Bibliothek/CLI (widerspricht Q8=A), Probe direkt im CLI (verletzt „kein Messaging/
  Netz/Subprocess“ und #1672-Grenze), ungeprüfte Wiederverwendung von
  `worker_control_tools`-Grant für Commands (#1672-Kontrolltools, falsche Semantik).

### ADR-8 — Per-Provider-Command-Render-Variablen, capability-getriebenes `allowed-tools`, provider-neutraler Command-Body (Rev. 6)

- **Kontext:** Command-Templates bekommen heute nur globale `variables`
  (`sync_pipeline.py:2270-2274`; `commands.py:424-426`); per-Provider-Capabilities existieren
  nur für Agenten (`agent_sync._build_provider_vars`, `agent_sync.py:858-965`). Statische
  `allowed-tools: ["Bash","Read","Glob"]` würde den Probe-Aufruf (z. B. Claude `SendMessage`)
  blockieren; ein statischer Tool-Name verstösst gegen Provider-Agnostik.
- **Entscheidung:** Reine Helfer in `variables.py`: `render_status_probe_tools` (Muster
  `render_worker_control_tools`, `:40-61`) und `resolve_command_probe_vars(capabilities)` →
  `STATUS_PROBE_ENABLED`/`STATUS_PROBE_TOOLS`; bedingungslos fail-safe, Registrierung in
  `_FALSE_DEFAULT_CONDITIONALS` (`:134-178`), Conditional-Whitelist (`:1173`), `_BUILTIN_VARS`
  (`placeholders.py:83-87`) und Standalone-Fallback (`standalone.py:347-351`). In
  `sync_commands_for_provider` (Signatur unverändert, `commands.py:307-317`) Overlay
  `command_vars = {**variables, **resolve_command_probe_vars(capabilities)}` nur für
  `substitute`/`strip_inactive_conditional_blocks`; neue Generator-Direktive
  `status_probe: true` (analog `requires_roles`, gestrippt) und
  `_apply_status_probe_allowed_tools` ergänzt nach `transform` die deklarierten Probe-Tools in
  `allowed-tools` (JSON-Array; Claude); TOML/Continue/Markdown-Provider ohne Probe-Liste
  unverändert; `build_variables` bleibt unberührt (kein globaler Builder-Wert). **M2:** Der
  Command-Body enthält **keine** Provider-Tool-Namen-Literale (weder `TaskStop`/`close_agent`/
  `send_input`/`wait_agent` noch `SendMessage`/`send_message`); Verbote sind provider-neutral
  (kein Stoppen/Unterbrechen/Schließen/Input-Injektion/Rescue/Session-Reconciliation; nur die
  einmalige `status-query-v1`-Anfrage). Tool-Namen erscheinen nur über `{{STATUS_PROBE_TOOLS}}`;
  ein Grep-/AST-Guard prüft das.
- **Konsequenzen:** 26 Bestands-Commands byte-identisch; `/status` rendert 7 Varianten (2 mit
  Probe-Block: Claude/Gemini, 5 Artefakt-only-Hinweis); Rebaseline bleibt 21 Keys; keine
  Provider-Namen im Code; Conditional-Engine (`{{#if}}/{{else}}`) unverändert. Risiko:
  vergessene Whitelist-Registrierung → Tests (`placeholders.unknown`/Marker-Leak) fangen es.
  `worker_status_probe_tools` bleibt nicht-opt-in (ADR-7/M4); Deklaration/Overlay-Test in
  `test_status_probe_capability.py`.
- **Alternativen (verworfen):** Conditional/Platzhalter direkt in `allowed-tools`-YAML-Flow-
  Liste im Quelltext (ungültiges YAML in `check_command_frontmatter`); statische Tool-Liste
  (blockiert Messaging/provider-spezifisch); `worker_control_tools`-Grant für Commands
  wiederverwenden (#1672-Kontrolltools, falsche Semantik).

## 6. Komponenten

| Komponente | Ort | Aufgabe |
|---|---|---|
| Aggregator/Renderer (Artefakt) | `scripts/lib/status_view.py` (neu) | `resolve_agent_status_config`, `normalize_agent_status`, `classify_liveness` (inkl. `dead_after_minutes`/`terminal_signaled`; autoritative Reihenfolge M-3), `resolve_liveness_thresholds` (Rev. 7 F7: gemeinsame Schwellen-Schnittstelle `(threshold, dead_after)` mit Token-Präzedenz/`stall_after_minutes`-Override, von `collect_status` und `status_probe.merge_probe_results` genutzt), `collect_status`, `render_status` (Kopf mit `Scope`/`Session` in allen Formaten, M-7); Dataclasses `SourceGap`, `AgentStatusRow` (inkl. `blocked_reason`, `role` für Artefakt-Zeilen `""`, **kein** `progress`-Feld), `StatusSnapshot` (`session_id=None` bei Legacy), `AgentStatusConfig`; Imports nur Stdlib + `lib.progress` (`STATUSES`, `STATUS_ALIASES`, `read_progress`), `lib.checkpoint`, `lib.recovery`, `lib.viz`, `lib.consistency.spec_plan`, `lib.plan_identity`; **kein** Messaging/Netz/Subprocess/Probe-Symbol/`status_probe`-Import; kein eigener Progress-Pfad-Resolver; Plan-Frontmatter-Klassen-Token (M-4) |
| Probe-Modul (Rev. 6/7) | `scripts/lib/status_probe.py` (neu) | Read-only, einseitiger Import `status_view`: `PROBE_*`-Konstanten (`PROBE_QUERY_PROTOCOL`, `PROBE_RESPONSE_PROTOCOL`, `PROBE_DEFAULT_REPLY_WITHIN_SECONDS`, `PROBE_MAX_REPLY_WITHIN_SECONDS`, `PROBE_TIME_BUDGET_SECONDS`, `PROBE_FIELDS`, `PROBE_TEXT_LIMITS` [Schema-/Validierungsgrenzen, Überlänge → invalid], `PROBE_GAP_KINDS`, `PROBE_ERROR_KINDS`, `PROBE_SOURCE`), `ProbeStatusRow`, `MergedStatusSnapshot`, `validate_probe_query`, `validate_probe_response`, `sanitize_probe_text`, `parse_probe_response_texts`, `merge_probe_results`, `render_merged_status`; rein lokale Verarbeitung vorgelieferter Antwort-Texte; kein Messaging/Netz/Subprocess/Writes; kein Provider-Name; nutzt `status_view.resolve_liveness_thresholds` (kein privater Helper/Regex-Duplikat) |
| CLI-Modi | `scripts/sync.py`, `scripts/lib/cli_commands.py` (geändert) | **`--agent-status`** Rev. 4 pur: Flags nur `--session`, `--all`, `--format`, `--detail`; kein Probe-Flag, kein `status_probe`-Import; **separater `--status-probe-merge`:** Flags `--probe-response PATH|-`/`--probe-state {unavailable,empty}` plus `--session`/`--all`/`--format`/`--detail` (keine Probe-Ausführung, nur Datei/Stdin + lokaler Merge/Render); beide `ctx.read_only=True`; Exit 0 auch bei fehlenden Quellen/ohne Config/Probe-Fehlern; stdout-Purity (nur Render-Ausgabe bzw. leer/JSON; M-1); M-2: `_build_context(..., *, allow_setup=True)`, Aufruf mit `allow_setup=False` für beide Status-Modi → kein Setup-Wizard, Defaults + `SourceGap(config, missing)`; M1: `agent_status` und `status_probe_merge` in `_STDOUT_CLEAN_MODES` (`:1473-1475`); M2: `_validate_agent_status_flags` prüft beide Modi vor `--scan-staged`/`_build_context` (`:1517-1531`); Handler-Reihenfolge (Rev. 7 F5) `--status-probe-merge`: Config auflösen → `enabled=false` Exit 0 ohne Probe-Datei-I/O → Probe lesen/validieren (Exit 1) → `collect_status` → Config-Gap → Merge → Render; `--detail` (exakt) vs `--details` (Präfix) getrennt, mehrdeutige Abkürzung → Exit 2 (I4); Exit-Codes 0/1/2/3 |
| Command | `commands/1-generic/status.md` (neu) | prompt-only, Quell-Frontmatter `allowed-tools: ["Bash","Read","Glob"]` + Generator-Direktive `status_probe: true`; Discovery exakt `--agent-status $ARGUMENTS --format json` (`--format json` als letztes Argument, F6), finaler Merge/Render `--status-probe-merge $ARGUMENTS ...` (Nutzer-Format/Detail); optionaler Probe-Block `{{#if STATUS_PROBE_ENABLED}}`/`{{else}}` mit `{{STATUS_PROBE_TOOLS}}`, `response_contract`/Reply-Instruktion, 60-s-Budget, kein Retry/Fail-soft, `--probe-response -`/`--probe-state` (unavailable-Text „no probe tool declared"), **provider-neutrale Verbote ohne Tool-Namen-Literale** |
| Capability/Feld | `config/provider-capabilities.yaml` (geändert) | Rev. 6 `worker_status_probe_tools` je Provider (alle 10 explizit; Initialmatrix Claude `["SendMessage"]`, Gemini `["send_message"]`, übrige `[]`); Dual-Use mit `worker_control_tools` für Messaging-Tools erlaubt, Command-Vertrag nur Query, Kontroll-/Nicht-Query-Tools verboten (verifiziert `TaskStop` `config/provider-tools.yaml:20`, `send_input`/`close_agent`/`wait_agent` `:104-106`; `interrupt`/`stop`/`kill` nur generische Guard-Namen); **nicht** in `opt_in_capabilities`, nicht `provider-options`-überschreibbar; Header-Doku; `hook_known_tool_names._CAPABILITY_TOOL_KEYS` erweitert |
| Command-Rendering | `scripts/lib/variables.py`, `scripts/lib/commands.py`, `scripts/lib/consistency/placeholders.py`, `scripts/lib/consistency/commands.py`, `scripts/lib/standalone.py` (geändert) | `render_status_probe_tools`, `resolve_command_probe_vars`; Overlay in `sync_commands_for_provider` (Signatur unverändert); Conditional-Registrierung/-Whitelist; `_BUILTIN_VARS`/Standalone-Fallback; `status_probe`-Direktive + `_apply_status_probe_allowed_tools`; `check_command_frontmatter` prüft Bool; 26 Bestands-Commands byte-identisch; Command-Body-Guard ohne Provider-Tool-Literale |
| Probe-Schemas | `schemas/status-query.schema.json`, `schemas/status-response.schema.json` (neu) | draft-07, `additionalProperties: false`, Protokoll-Konstanten, `response_contract` (`const: "status-response-v1"`) in Query, Felder/Grenzen/Enums, `error`-Zweig; `format: "date-time"` mit FormatChecker/RFC3339-Validator-Tests; Vorbild `schemas/a2a-handoff.schema.json` |
| Schema | `config/project-config.schema.json` | Top-Level `agent_status`, `additionalProperties: false`, Enums, `liveness`-Block (`stall_after_minutes` `minimum: 1`, m-5) |
| Doku | `docs/api/slash-commands.md`, `docs/guides/features/commands.md`, `docs/api/cli-reference.md`, `docs/howto/agent-status.md`, `README.md`, `CHANGELOG.md`, `docs/INDEX.md` | Referenzen, Howto inkl. Live-Probe-Abschnitt (separates Modul/Merge-Modus, Dual-Use, best-effort), Zähler 26→27, Änderungslog, INDEX-Ist-Stand (Spec/Plan-Zeilen bereits vorhanden; nur howto 8→9 + `--fix`, m1) |
| Tests | `tests/test_status_view.py`, `tests/test_agent_status_cli.py`, `tests/test_status_command.py`, `tests/test_status_probe_capability.py`, `tests/test_status_probe_schema.py` (5 Dateien) | Fixture-basiert, ohne `gh`/Netz/Subprocess; Read-only-Beweis + AST/Import-Guard (beide Richtungen); Schema-/Frontmatter-/Doku-Konsistenz; Probe-Merge/Fail-soft/Gating/Render-Matrix; Dual-Use-Invarianten + M4-Overlay-Test; FormatChecker/RFC3339 |
| Rebaseline | `tests/fixtures/ac01-baseline/hashes.json`, `tests/test_opencode_v2_surface.py`, `.meta-config/rebaseline-log.jsonl` | 7 Renders + 7 Managed-Indizes (3 Namensformen) + 7 `generated-file-hashes.json` = 21 Keys (auch mit Rev. 6; Schemas sind keine Projekt-Render-Artefakte) |

## 7. Datenquellen und Präzedenz

Präzedenz pro Feld (erste Quelle gewinnt, niedrigere füllt nur Lücken):

0. **Probe (Rev. 6, nur separater Merge-Modus/`/status`-Command):**
   `status_probe.merge_probe_results` setzt
   `probe > checkpoint > ledger > progress > handoff > viz`; die Probe überschreibt nur
   nicht-leere/nicht-`unknown` Felder, Artefakte füllen Lücken, Konflikte →
   `SourceGap(source="probe", kind="deviation")` (Probe-Wert bleibt); `role` optional aus Probe
   (Artefakt-Rows `role=""`), `progress` `(done,total)` nur im `MergedStatusSnapshot`
   (Anzeige in `json` und `detail="full"` als `progress=<done>/<total>`, F4),
   `last_activity`/`status` fließen ein, Liveness wird nach `classify_liveness` mit
   Schwellen aus `status_view.resolve_liveness_thresholds(...)` (F7; gleiche Schwellen,
   Q5-Default 10/15) neu berechnet; gemergte `blocked`-Zeilen ohne Grund →
   `SourceGap(probe, missing)` (F3); Überlänge über `PROBE_TEXT_LIMITS` → `invalid` (F2);
   `sources` += `probe: ok|empty|unavailable`; Probe-Gaps `timeout|invalid|unavailable`;
   `status_view.py` kennt keine Probe (Rev.-4-Artefakt-Snapshot byte-identisch).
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
Quelle, m-6); ohne Grund → `blocked_reason=""` + `SourceGap(missing)`. `role` ist bei
Artefakt-Zeilen regelbasiert `""` (m-4); nur der Probe-Merge darf `role` setzen; `started_at`
= Minimum gültiger, aware-UTC-normalisierter Zeitstempel der **eigenen**
Zeilen-Records (Checkpoint/Progress/zeilengebundene Viz-Events; keine session-weiten Events;
sonst `None`).
`status_view` schreibt nichts (keine direkten Write-/Lock-/`mkdir`-/Subprocess-APIs;
`progress.py:28` importiert `write_atomic` transitiv, das ist zulässig).
Optionale `git`/`gh`-Anreicherung nur im Command-Prompt; nicht verfügbar → Lücke.

**Rev. 6/7 — getrennte Datenflüsse (B1):**
- **A) Artefakt-CLI-Pfad (Rev. 4 pur):** `sync.py --agent-status` →
  `resolve_agent_status_config` → `collect_status` (fünf Artefakt-Quellen) → `render_status` →
  stdout; kein Messaging/Netz/Subprocess, keine Probe-Flags, kein `status_probe`-Import;
  byte-identisch zu Rev. 4.
- **B) Command-Prompt-Probe-Pfad (nur `/status`) + separater Merge-Modus (F5/F6):**
  (1) immer zuerst Discovery exakt
  `sync.py --agent-status $ARGUMENTS --format json` (`--format json` als letztes Argument,
  gewinnt gegen Nutzer-Format) als Artefakt-Basis/Discovery/Fallback; im Artefakt-only-Zweig
  `sync.py --agent-status $ARGUMENTS`; (2) Capability-Gate `STATUS_PROBE_ENABLED`: bei
  `false`/fehlender oder leerer Tool-Liste final
  `sync.py --status-probe-merge $ARGUMENTS --probe-state unavailable` (Artefakt +
  Standard-Gap/Hinweis „no probe tool declared; artefact-only view", I2); bei `true` Ziele =
  Zeilen mit `status=="running"`; keine Ziele →
  `--status-probe-merge $ARGUMENTS --probe-state empty`; sonst je Ziel genau eine
  `status-query-v1` (inkl. `response_contract: "status-response-v1"` + Reply-Instruktion)
  über ein Tool aus `{{STATUS_PROBE_TOOLS}}` (Gesamtbudget 60 s, kein Retry/Polling;
  terminale Zeilen nie); (3) Antworten/Fehler-Records als JSONL auf stdin an
  `sync.py --status-probe-merge $ARGUMENTS --probe-response -`; Handler-Reihenfolge:
  Config auflösen → `enabled=false` Exit 0 **ohne** Probe-Datei-/stdin-I/O → Probe
  lesen/validieren (I/O/UTF-8-Fehler → Exit 1 vor `collect_status`) → `collect_status`
  (frische Artefakt-Basis) → Config-Missing-Gap → `status_probe.merge_probe_results` →
  `status_probe.render_merged_status` (table/list/compact/json mit Nutzer-Format/Detail,
  `MergedStatusSnapshot`/`ProbeStatusRow`; `progress` in `json` und `detail="full"`);
  Fehler/Timeout/invalid → Probe-Gaps, Exit 0, Artefakt-Sicht bleibt. Keine Control-Aktion,
  keine Writes, Command-Body provider-neutral ohne Tool-Literale, Antworten untrusted data
  (#1672-Grenze); `status_probe.py` importiert `status_view` einseitig und hat kein
  Messaging/Netz/Subprocess/Writes; Schwellen via `status_view.resolve_liveness_thresholds`
  (F7).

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
  (Q5 = A: 10/15). **Rev. 7 F7:** gemeinsame exportierte Funktion
  `status_view.resolve_liveness_thresholds(plan_ref, *, project_root, config, plan_text,
  task_class_token) -> (threshold_minutes, dead_after_minutes)`; `collect_status` und
  `status_probe.merge_probe_results` nutzen exakt diese Schnittstelle (kein privater
  Helper-Import, keine duplizierte Regex in `status_probe.py`). `collect_status` hat keinen
  `task_class`-Parameter; die Klassen-Tabelle ist zusätzlich direkt über
  `classify_liveness(threshold_minutes=…, dead_after_minutes=…)` testbar. Keine Check-ins,
  keine Worker-Control-Tools, kein Interrupt. Rev. 6/7: Probe-Antworten liefern nur Eingaben
  (`status`, `last_activity`, `progress`, `blocked_reason`, `role`, `result`) an dieselbe
  Klassifikation; `status: "unknown"` liefert keinen Statuswert und erzeugt bei leerer Zeile
  eine `missing`-Lücke; `role` optional aus Probe; `progress` (`done,total`) lebt nur im
  `MergedStatusSnapshot`/`ProbeStatusRow` (`to_dict` nur bei gesetztem Wert; Anzeige in `json`
  und `detail="full"` als `progress=<done>/<total>`, F4); gemergte `blocked`-Zeilen ohne Grund
  → `SourceGap(probe, missing)` (F3); überlange Felder → `invalid` (kein Truncate, F2); nie in
  den Artefakt-Rows/Plan-Zählern.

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

Der Issue-AK ist durch die Bibliothek allein nicht vollständig erfüllbar. **Q2 = A ist am
2026-12-30 entschieden:** Event-Kadenz über den bestehenden Orchestrator-Vertrag (Status-Tabelle
bei Batch-Mitglieds-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`) mit demselben
Renderer/kompaktformat; nur die Call-/Renderer-Nutzung (`--agent-status --format compact`) wird
dokumentiert/getestet, **keine** Änderung an `snippets/orchestrator/status-table.md` oder
Orchestrator-Templates (sonst neuer Scope/Rebaseline 21 Keys). AC-STATUS-25 ist damit
finalisiert; die Rev.-5-Live-Probe ist optional/on-demand und kein Event-/Intervall-Push.

## 10. Provider-Parität

- Command-Rendering hängt allein an `commands: true` in
  `config/provider-capabilities.yaml`: 7 Provider erhalten `commands/1-generic/status.md`
  (Claude `:510`, Opencode `:639`, Gemini `:780`, Continue `:945`, Copilot `:1057`, Mammouth
  `:1177`, ZCode `:1436`); Codex (`:1311`), KimiCode (`:1556`), Hermes (`:1700`)
  (`commands: false`) nutzen dokumentiert den CLI-Fallback.
- **Rev. 6 — Probe-Gate** hängt allein an `worker_status_probe_tools` (neu, alle 10 Provider
  explizit): nicht-leer nur Claude `["SendMessage"]` und Gemini `["send_message"]` (**Dual-Use**
  mit `worker_control_tools`, Command-Vertrag nur genau eine Query, keine Kontrolle;
  Kontroll-/Nicht-Query-Tools per Invariantentest verboten — verifiziert `TaskStop`
  `config/provider-tools.yaml:20`, `send_input`/`close_agent`/`wait_agent` `:104-106`,
  `interrupt`/`stop`/`kill` nur generische Guard-Namen); leer bei
  Opencode/Continue/Copilot/Mammouth/ZCode (Command, aber kein Query-Tool → Artefakt-Sicht +
  `--status-probe-merge ... --probe-state unavailable`-Hinweis) sowie Codex/KimiCode/Hermes
  (kein Command; Codex hat zwar `send_input`/`close_agent`/`wait_agent` als Kontroll-Tools,
  aber kein Read-only-Query und kein Command → bewusst `[]`; CLI-Artefakt-Fallback only).
  Tool-Namen sind in `config/provider-tools.yaml` bereits whitelisted (`SendMessage` `:19`,
  `send_message` `:51`); keine Provider-Namen im Code/Command. `worker_status_probe_tools`
  steht nicht in `opt_in_capabilities` (`:432-483`), ist nicht über `provider-options`
  überschreibbar und wird von `load_provider_capabilities` (`scripts/lib/providers.py:862-905`)
  / `merge_capability_sources` (`:956-988`) unverändert geladen.
- Die vollständige Provider-Matrix (10 Provider: `commands`, `worker_control_tools`,
  `worker_status_probe_tools`, `/status`-Verhalten) steht in `docs/howto/agent-status.md` und
  `docs/api/cli-reference.md` (m1); abgeleitet aus `config/provider-capabilities.yaml:486-1790`.
- Keine Provider-Namen im Code, keine Provider-Equality-Zweige.
- Liveness-Aussage ist überall gleich konservativ, weil sie nur lokale Artefakte (+ optional
  Probe-Antworten) liest und keine Provider-API behauptet; `surface_verified_state.commands`
  ist bei allen Providern `UNVERIFIED` → Probe ist ausdrücklich best-effort.

## 11. Change Surface und Rebaseline

Neu: `scripts/lib/status_view.py`, **Rev. 6** `scripts/lib/status_probe.py`,
`commands/1-generic/status.md`,
`docs/howto/agent-status.md`, **Rev. 6** `schemas/status-query.schema.json`,
`schemas/status-response.schema.json`, **5 Testdateien** (`tests/test_status_view.py`,
`tests/test_agent_status_cli.py`, `tests/test_status_command.py`,
`tests/test_status_probe_capability.py`, `tests/test_status_probe_schema.py`).

Geändert: `scripts/sync.py` (Rev. 6: separater Modus `--status-probe-merge`,
`--probe-response`/`--probe-state` nur dort, Validator; `--agent-status` Rev. 4 pur),
`scripts/lib/cli_commands.py` (`_build_context(..., allow_setup=True)`-Hook M-2;
`allow_setup=False` für beide Status-Modi; Stdin-/Datei-Lesen + Merge-Aufruf im
`--status-probe-merge`-Handler), `config/project-config.schema.json`,
**Rev. 6** `config/provider-capabilities.yaml` (`worker_status_probe_tools` + Header-Doku;
Dual-Use, nicht opt-in/overridable),
`scripts/lib/variables.py` (`render_status_probe_tools`, `resolve_command_probe_vars`,
`_FALSE_DEFAULT_CONDITIONALS`, Conditional-Whitelist), `scripts/lib/commands.py`
(`status_probe`-Direktive, Overlay, `_apply_status_probe_allowed_tools`),
`scripts/lib/consistency/placeholders.py` (`_BUILTIN_VARS`),
`scripts/lib/consistency/commands.py` (`status_probe`-Bool-Check),
`scripts/lib/standalone.py` (Standalone-Fallbacks),
`scripts/lib/consistency/hook_known_tool_names.py` (`_CAPABILITY_TOOL_KEYS`),
`docs/api/slash-commands.md`, `docs/guides/features/commands.md`, `docs/api/cli-reference.md`,
`README.md`, `CHANGELOG.md`, `docs/INDEX.md` (Orchestrator),
`tests/fixtures/ac01-baseline/hashes.json`, `tests/test_opencode_v2_surface.py` (Digest),
`.meta-config/rebaseline-log.jsonl`. **Nicht geändert:** `scripts/lib/sync_pipeline.py`
(Command-Aufruf `:2270-2274` reicht weiter globales `variables`), `scripts/lib/config.py`
(kein globaler Builder-Wert), `scripts/lib/progress.py`, Agent-Templates,
`snippets/orchestrator/status-table.md`, 26 bestehende Command-Quellen.
`scripts/lib/status_view.py` bleibt artefakt-only (Rev.-4-Vertrag); der neue Probe-Anteil
liegt ausschließlich in `scripts/lib/status_probe.py` und im separaten Modus
`--status-probe-merge`. Tests: 5 neue Testdateien (Fixture-basiert, ohne Netz/`gh`/echte
Subprozesse); Rebaseline: weiterhin **21** Keys (7 Renders, 7 Managed-Indizes, 7
`generated-file-hashes.json`). Fläche gesamt ~30–34 Dateien (XL bleibt).

**`docs/INDEX.md` — Ist-Stand dieses Branches (m1, verifiziert 2026-12-30; `specs` =
`indexed`, `plans` = `indexed`, `howto` = `aggregate:task recipes`,
`rules/1-generic/doc-index-freshness.md:22,24,30`):** Die Spec-/Design-/Plan-Zeilen sind
**bereits vorhanden** — Spec/Design `docs/INDEX.md:328-329`, Plan `:145`; Zähler
`## specs (165)` (`INDEX.md:270`) und `## plans (154)` (`:89`), `Stand` `INDEX.md:5`
(„720 Dateien … 623 Markdown-Dateien“). **Keine** Duplikat-Zeilen und kein erneuter
Zähler-Bump. **Nur im Implementierungs-PR:** sobald `docs/howto/agent-status.md` existiert,
Howto-Aggregat `| [howto/](howto/) | 8 |` → `9` (`INDEX.md:681`) und `Stand`-Zeile per
`python3 scripts/doc-index-check.py --fix` neu berechnen (nicht per Hand); Bearbeitung durch
den Orchestrator nach dem Doku-Lauf, `doc-index-check.py` Exit 0.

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
| Read-only-Verletzung/Setup-Wizard | Writes in `.meta-viz/`, Self-Host-Schema-Writes/Banner aus `_build_context` (`cli_commands.py:908-909`, `:914-918`, `:959`), Setup-Wizard/Prompts ohne Config (`:961-970`, `setup.py:30-46`, `:553-560`) | `agent_status` **und** `status_probe_merge` in `_STDOUT_CLEAN_MODES` (`sync.py:1473-1475`), `allow_setup=False` für beide Status-Modi (M-2), keine Schreib-/Netz-/Subprocess-Imports in `status_view.py`/`status_probe.py`, Baum-Digest-/mtimes-Test inkl. Self-Host-Fixture, Stdout-Purity-Tests, AST-Guards AC-STATUS-27/37 |
| Validator-Lücken (M2/m-1) | Early-/Global-/Modifier-Flags umgehen Modus-Exklusivität | vollständige Flag-Liste (inkl. `--json`, `--fail-on-p0`, `--viz`, `--viz-mode`) in `_validate_agent_status_flags` vor `--scan-staged`/`_build_context`, parametrisierte Tests inkl. erlaubter/inerter Flags |
| Zeit-/Klassen-Drift (m-10/M-4) | Epoch- vs. ISO-Vergleich, naive Zeit, fehlende Klasse | zentrale aware-UTC-Normalisierung, naive/unparsebar ungültig, Plan-Frontmatter-Klasse + Q5-Fallback, Unit-Tests |
| Schema-`fill-defaults` | Byte-Identität bricht | kein `default` im Block, Fill-Defaults-Test; `stall_after_minutes.minimum=1` passend zum Resolver (`> 0`, m-5) |
| **R12** Capability-False-Positive/Commands-UNVERIFIED/Dual-Use | deklariertes Probe-Tool (auch Messaging-Tool in `worker_control_tools`) zur Laufzeit nicht nutzbar oder Antwort kommt asynchron verspätet; Overclaim bei Dual-Use | Capability-Gate fail-safe, Command-Vertrag nur genau eine `status-query-v1`/keine Kontrolle, Kontroll-/Nicht-Query-Tools per Invariantentest verboten (verifiziert `TaskStop` `config/provider-tools.yaml:20`, `send_input`/`close_agent`/`wait_agent` `:104-106`; `interrupt`/`stop`/`kill` nur generische Guard-Namen), nicht in `opt_in_capabilities`/nicht `provider-options`-überschreibbar, 60-s-Gesamtbudget, kein Retry/Polling, jede fehlende/ungültige Antwort → `SourceGap(probe, timeout|invalid|unavailable)`, Artefakt-Sicht bleibt, Doku „best-effort" |
| **R13** `allowed-tools` blockiert Messaging | statische Liste verhindert `SendMessage`; statischer Tool-Name wäre provider-spezifisch | Generator-Direktive `status_probe: true` + capability-getriebenes `_apply_status_probe_allowed_tools` (nur deklarierte Query-Tools, Dual-Use nur Query); Command-Body ohne Tool-Literale; keine Provider-Namen im Command; 26 Bestands-Commands byte-identisch |
| **R14** Probe-Timeout/Async-Antworten | Prompt-Command erhält Antworten ggf. erst nach Turn-Ende (Background-Report-Provider) | Gesamtbudget 60 s, eine Query, kein Polling/Loop; verspätet = `timeout`-Gap; Artefakt-Sicht gültig; Grenze in Doku |
| **R15** #1672-Scope-Creep über Probe | Kontroll-Tools (`TaskStop`, `close_agent`, `send_input`) schleichen sich ein; Dual-Use-Messaging-Tool wird für Kontrolle missbraucht | `worker_status_probe_tools` verbietet Kontroll-/Nicht-Query-Tools (Invariantentest; verifiziert `TaskStop`, `send_input`, `close_agent`, `wait_agent`; `interrupt`/`stop`/`kill` generische Guard-Namen), Command-Vertrag nur `status-query-v1`, provider-neutrale Verbote ohne Tool-Literale, Grep-/AST-Guards (AC-STATUS-32/37), keine Writes/Reconciliation |
| **R16** Command-Render-/Platzhalter-Drift | neue Variablen ohne Whitelist/`_BUILTIN_VARS`/Standalone → unknown/marker leak oder Bestandsänderung | Registrierung in `_FALSE_DEFAULT_CONDITIONALS`, Conditional-Whitelist, `_BUILTIN_VARS`, Standalone-Fallback; Overlay nur in `sync_commands_for_provider`; Byte-Identitäts-Test; Rebaseline 21 Keys |
| **R17** Schema-/Validator-Drift | Antworten verletzen Felder/Längen/Zeit/Schemas oder tragen Secrets/Host-Pfade; Worker ohne Handler antwortet Prosa | draft-07-Schemas + Fixture-/Paritätstests (FormatChecker oder RFC3339/aware-UTC-Validator), `additionalProperties: false`, `maxLength` = `PROBE_TEXT_LIMITS` mit Überlänge → `invalid`-Gap (kein Truncate, Rev. 7 F2), Merge-Sanitization nur generalisierte Host-Pfad-/Secret-Muster `[A-Za-z]:[\\/]`, `\\`, `~`, `file://`, absolute Unix-Pfade → `deviation` (best-effort), `unknown` nie als Wert, naive Zeit ungültig, `response_contract`/Reply-Instruktion, Antworten untrusted data |

## 13. Entscheidungen (Q1–Q9, alle ENTSCHIEDEN 2026-12-30)

| Frage | Entscheidung | Kurzbegründung / Trade-off |
|---|---|---|
| Q1 Träger | **C** (read-only Bibliothek + CLI + dünner Command) **+ capability-gated Live-Probe-Schicht** (Rev. 6: separates Probe-Modul + Merge-Modus) | deterministisch/provider-agnostisch, kein Rekursionsproblem; Probe nur Prompt-Command; Artefakt-Kern (`status_view.py`/`--agent-status`) bleibt artefaktbasiert, Probe-Merge separat (`status_probe.py`/`--status-probe-merge`) |
| Q2 proaktives Update | **A** — Event-Kadenz über bestehenden Orchestrator-Vertrag (`status-table`/BARRIER) mit `--agent-status --format compact` | nur Call-/Renderer-Nutzung dokumentiert/getestet, **keine** Template-/Snippet-Änderung; setzt read-only Pfad im Orchestrator voraus |
| Q3 Config-Ort | **A** — Top-Level `agent_status` mit `liveness` | eindeutig/erweiterbar; eine weitere Top-Level-Sektion |
| Q4 CLI-Vertrag | **A** — exklusiver Modus `--agent-status` + `--session`/`--all`/`--format`/`--detail`; **Rev. 6** separater Modus `--status-probe-merge` mit `--probe-response`/`--probe-state` (nur dort) | klarer Read-only-Vertrag; neue Parser-Flags/zwei `_MODE_HANDLERS`-Einträge; `--agent-status` ohne Probe-Flags |
| Q5 Liveness-Schwelle unbekannte Klasse | **A** — 10 min weich / 15 min Hard-Deadline | `worker-liveness.md` „when in doubt, smaller deadline"; mehr `suspect_stalled`-Hinweise |
| Q6 unbekannte Status-Rohwerte | **A** — Lücke + leere Zelle | kein Overclaim; Anzeige ggf. lückenhaft |
| Q7 Default-Scope | **A** — `current` (`--session` oder neueste Session) | trifft laufende Arbeit; ältere Sessions nur mit `--all` |
| Q8 Liveness-Signalbasis | **A** — nur lokale Artefakt-Timestamps (Rev. 6: Probe liefert nur Eingaben an dieselbe `classify_liveness`, keine Provider-API in Bibliothek/CLI; Merge rein lokal in `status_probe.py`) | provider-agnostisch/testbar; Präzision begrenzt |
| Q9 Modulschnitt | **A** — neues `scripts/lib/status_view.py` (`collect_status`, `render_status`, Artefakt-only) + Rev. 6 separates `scripts/lib/status_probe.py` (`merge_probe_results`, `render_merged_status`, Validatoren; einseitiger Import) | trennt Verantwortlichkeiten/Artefakt vs. Probe; `progress_view.py` unverändert; zwei neue Module |

**Verbleibend:** kein offener Q-Punkt; einzige Voraussetzung für Plan/Implementierung ist die
explizite Nutzer-Freigabe `Status: APPROVED` (Datum). Bis dahin bleibt die Spec `Entwurf`
(AC-STATUS-26). Detailprotokoll mit Alternativen: Spec `## Offene Fragen`.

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
  `config/provider-capabilities.yaml:486-1790`, `config/project-config.schema.json`,
  `rules/1-generic/{worker-liveness,spec-plan-workflow,doc-index-freshness}.md`,
  `docs/INDEX.md:5,89,145,270,328-329,681`, `docs/api/slash-commands.md`,
  `docs/guides/features/commands.md`, `README.md`,
  `docs/plans/2026-12-06-handoff-command-plan.md:8`,
  `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9`,
  `tests/{test_handoff_command,test_commands_docs_consistency,test_rebaseline_helper}.py`.
- **Rev. 6 (Review-Runde Rev. 5 eingearbeitet; am 2026-12-30 verifiziert):**
  `scripts/lib/providers.py:862-905` (`load_provider_capabilities`), `:956-988`
  (`merge_capability_sources`), `config/provider-capabilities.yaml:432-483`
  (`opt_in_capabilities`), `config/provider-tools.yaml:19-20,51,104-106`
  (Tool-Namen/Whitelist), `scripts/lib/commands.py:307-483` (`:348`
  Capabilities, `:416-426` substitute/strip, `:428-434` transform/capability-fields),
  `:42/65` (`command_required_roles`/`_strip_requires_roles`), `:33-35` Regex,
  `:229-303` `_apply_command_capability_fields`; `scripts/lib/sync_pipeline.py:2270-2274`;
  `scripts/lib/cli_commands.py:997-1000,2956-2959`; `scripts/lib/agent_sync.py:858-965,2674`;
  `scripts/lib/provider_transform.py:1013`; `scripts/lib/variables.py:40-61,134-178,
  1092-1103,1171-1173` (`_conditional_patterns` if/unless/if-else);
  `scripts/lib/consistency/placeholders.py:83-87,345`; `scripts/lib/standalone.py:347-351`;
  `scripts/lib/consistency/commands.py:11-81`; `scripts/lib/consistency/hook_known_tool_names.py:38`;
  `scripts/lib/config.py:5236-5262`; `config/provider-tools.yaml:19,51,79-85,102-106`;
  `config/ai-providers.yaml:44-47,462-465,604-607,855-861,958-961,1053-1056,1255-1258`;
  `schemas/a2a-handoff.schema.json`, `schemas/handoffs/task-spec.schema.json`;
  `tests/{test_provider_agnostic_dispatch,test_topology_capability_invariant,test_commands_format_dispatch}.py`;
  26 Command-Quellen `commands/1-generic/*.md`.
