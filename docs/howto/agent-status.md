# Agenten- und Task-Status (`/status`) — Kurzanleitung

> **Zweck:** Diese Howto beschreibt den Slash-Command `/status`, den rein read-only
> Status-CLI-Modus `--agent-status`, die optionale capability-gated Live-Probe
> (`--status-probe-merge`) und die ehrlichen Grenzen der Statusansicht (Issue #1720,
> Spec `SPEC-status-command`, Rev. 7).
> **Scope:** Artefaktbasierter Agenten-/Task-Snapshot über Checkpoint, Progress,
> Plan-Ledger, Handoff/Recovery und Viz; optionale Live-Probe nur im Command-Prompt.
> **Quellen (Stand 2026-12-30):** `commands/1-generic/status.md`,
> `scripts/lib/status_view.py` (und `status_view_*.py`), `scripts/lib/status_probe.py`
> (mit `status_probe_merge.py` und `status_probe_render.py`),
> `config/provider-capabilities.yaml`, `docs/specs/2026-12-30-status-command-spec.md`.

`{{AGENT_META_REL_PATH}}` ist der relative Pfad zum agent-meta-Submodul (üblich:
`.agent-meta/`).

## Wann

Wenn du sehen willst, welche Agenten/Worker in der aktuellen oder einer früheren Session
laufen, blockiert sind oder zuletzt Aktivität gezeigt haben — ohne eine Provider-API
abzufragen und ohne irgendeinen Zustand zu verändern. Die Ansicht ist strikt **read-only**.

## Aufruf

Im Chat (sofern der Provider Commands unterstützt):

```text
/status
/status --all --format json
/status --session <id> --detail full
```

CLI-Fallback (funktioniert auch für Provider ohne Command-Surface):

```bash
python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status
python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --all --format json
python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --session <id> --detail full
```

- `--session ID` liest genau diese Session (unsichere IDs mit Pfadtrennern, `..`,
  absoluten Pfaden oder leer werden mit Exit 1 abgelehnt).
- `--all` aggregiert alle Sessions; ohne Flag gilt `scope="current"` mit der neuesten
  Session als Default (Q7=A).
- `--session` und `--all` schließen sich aus (Exit 2).
- `agent_status.enabled: false` liefert leere stdout-Ausgabe und Exit 0; der Command
  meldet genau das und erfindet keine Daten.
- Der Command läuft prompt-only (kein Agent-Dispatch). Die Quell-Frontmatter deklariert
  `allowed-tools: ["Bash", "Read", "Glob"]` (kein `Write`/`Edit`/`Agent`); im
  Claude-Render kommt das deklarierte Probe-Tool `SendMessage` hinzu
  (`allowed-tools: ["Bash", "Read", "Glob", "SendMessage"]`, siehe Provider-Matrix), das
  Gemini-TOML-Command hat kein `allowed-tools`-Feld. Der Artefakt-only-Zweig gibt nur
  stdout aus; der Probe-Zweig sendet pro laufendem Ziel genau eine
  `status-query-v1`-Anfrage (keine Zustandsänderung, keine Kontrolle). Der Command
  verbietet `git commit`, `git push`, `git branch`, jeden Schreibzugriff auf `.meta-viz/`
  und jede Dateiänderung. Optionale Anreicherung (`git status --porcelain`, `git log -1`,
  `gh pr list`) ist read-only; ist `git`/`gh` nicht verfügbar, wird das als Lücke
  gemeldet statt geschätzt.

## Formate und Detailgrade

Formate: `table`, `list`, `compact`, `json`. `--format` überschreibt
`agent_status.format`; die Config kennt nur `table`/`list`/`compact`, `json` ist
CLI-only und liefert genau ein gültiges JSON-Objekt ohne Banner auf stdout. stderr darf
Config-Findings/Banner tragen.

| Format | Inhalt |
|---|---|
| `table` | Kopf (Scope, Session, generated_at, Plan ref, Next task, Tasks, Steps), Tabelle mit `Agent`, `Task`, `Status`, `Liveness`, `Last activity`, `Result`, danach Sources und Gaps |
| `list` | Kopf plus eine Zeile pro Row (`Agent`, `Task`, `Status`, `Liveness`, `Last activity`, Result) |
| `compact` | Zwei Kopfzeilen, pro Row `<agent> [<status>|<liveness>] <task> (<last_activity>)`; bei `detail != summary` und nicht-leerem `blocked_reason` optionaler Suffix ` [blocked: <reason>]`; `Sources: …`, `Gaps: …`; für Event-/Batch-Updates geeignet |
| `json` | `generated_at`, `scope`, `session_id`, `plan_ref`, `next_task`, `tasks`, `steps`, `rows`, `sources`, `gaps` |

Detailgrade: `summary`, `normal` (Default), `full` (`--detail` überschreibt
`agent_status.detail`):

- `summary`: Result-Zelle wird in `table` als `—` ausgeblendet; `list`/`compact` lassen
  Result weg; Gaps nur als Anzahl.
- `normal`: Result/blocked_reason, Sources und Gaps im Detail; `compact` hängt bei
  nicht-leerem `blocked_reason` den Suffix ` [blocked: <reason>]` an.
- `full`: zusätzlich pro Row ein Detailblock mit `role`, `task_ref`, `started_at`,
  `source`, `blocked_reason` und (nur im gemergten Live-Probe-Modell, F4)
  `progress=<done>/<total>`, sofern gesetzt.

**I4 — `--detail` vs. `--details`:** `--detail` ist der Status-Detail-Flag;
`--details` bleibt der bestehende Progress-Flag (ohne Progress-Elternmodus inert).
Exakte Schreibweisen haben Vorrang; jede mehrdeutige Abkürzung (z. B. `--detai`,
`--det`) endet mit Exit 2.

Jede Ansicht enthält den Kopf (Scope, Session, generated_at, Plan-Ref, Next task,
Tasks/Steps), Quellen (`checkpoint`, `progress`, `ledger`, `handoff`, `viz`) und
Gaps (`missing`, `unavailable`, `deviation`; Probe-Gaps zusätzlich `timeout`,
`invalid`). Fehlende, unlesbare oder abweichende Quellen werden als `SourceGap`
gemeldet, nie als Absturz.

## Konfiguration `agent_status`

Top-Level-Block in `.meta-config/project.yaml`; alle Werte fail-soft (ungültige Werte →
Finding auf stderr, dokumentierter Default):

| Schlüssel | Werte | Default | Wirkung |
|---|---|---|---|
| `enabled` | Boolean | `true` | `false`: keine stdout-Ausgabe, Exit 0 (auch im Merge-Modus ohne Probe-I/O) |
| `cadence` | `on_demand`, `event`, `interval` | `on_demand` | nur advisory (siehe „Proaktive Aktualisierung“) |
| `interval_seconds` | Integer ≥ 0 | `60` | nur advisory; kein Timer im Framework |
| `format` | `table`, `list`, `compact` | `table` | Default-Format (`json` nur per CLI) |
| `detail` | `summary`, `normal`, `full` | `normal` | Default-Detailgrad |
| `liveness.enabled` | Boolean | `true` | `false` → Liveness `not_applicable` |
| `liveness.stall_after_minutes` | positiver Integer oder `null` | `null` | überschreibt die weiche Schwelle (siehe unten); die Hard-Deadline bleibt |

Ohne auflösbare Projekt-Config startet der Status-Modus **keinen** Setup-Wizard; er
verwendet die dokumentierten Defaults und meldet
`SourceGap(source="config", kind="missing")` (Exit 0). Config-Ladefehler enden mit
Exit 1.

## Liveness-Grenzen

Die Liveness wird ausschließlich aus lokalen Artefakt-Timestamps abgeleitet (Q8=A):
`alive` heißt „Aktivität innerhalb des weichen Fensters beobachtet“, **keine**
Prozesswahrheit und keine Provider-API. Es gilt die gemeinsame exportierte Funktion
`resolve_liveness_thresholds(plan_ref, project_root=…, config=…)` aus
`status_view.py` — identische Schnittstelle für den Artefakt-Snapshot und den
Probe-Merge (F7, keine duplizierte Plan-Klassen-Regex in `status_probe.py`).

| Plan-Klasse (Frontmatter `Klasse:`/`class:`) | weiche Schwelle | Hard-Deadline (`dead`) |
|---|---|---|
| `S` | 10 min | 15 min |
| `M` | 20 min | 30 min |
| `L` / `XL` | 60 min | 90 min |
| unbekannt / keine Klasse | 10 min | 15 min (Q5=A) |

`liveness.stall_after_minutes` überschreibt die weiche Schwelle (nicht die
Hard-Deadline).

**`dead`-Regel:** `dead` entsteht nur durch ein Terminal-Signal (Viz-Fehlschlag oder
Session-Ende nach der letzten `running`-Aktivität) oder durch Überschreiten der
Hard-Deadline (`age > dead_after_minutes`). Ein Weich-Schwellen-Überschreiten ergibt
`suspect_stalled`, nicht `dead`. Eine Live-Probe kann weder `alive` erzwingen noch
`dead` ohne Signal behaupten; `started_at` bleibt ein Artefakt-Wert.

Weitere Label-Regeln: `not_applicable` bei `liveness.enabled: false` sowie bei
terminalen Status (`pending`, `blocked`, `done`, `failed`); `unknown` bei
fehlendem/unbekanntem Status oder fehlender `last_activity`; sonst `alive` innerhalb
der weichen Schwelle, `suspect_stalled` zwischen weicher und harter Grenze.

`blocked_reason` wird nur aus Artefakten/Probe übernommen und nie erfunden. Eine
`blocked`-Zeile ohne nicht-leeren Grund hat `blocked_reason=""` und erzeugt eine
`SourceGap` (`missing`); im Merge-Modus lautet sie `SourceGap(probe, missing)`
(F3). Ein Artefakt-Grund füllt die Lücke ohne Gap.

`unknown` als Status (Rohwert nicht normalisierbar oder Probe `status: "unknown"`)
liefert **keinen** Statuswert: die Zelle bleibt leer plus `SourceGap`, kein stiller
Fallback auf `running` (Q6=A).

## Provider-Matrix (10 Provider)

Die Matrix ist aus `config/provider-capabilities.yaml` abgeleitet; Code und Command
verzweigen nie über Provider-Namen, sondern nur über die Capability-Flags `commands`
und `worker_status_probe_tools`.

| Provider | `commands` | `worker_control_tools` | `worker_status_probe_tools` | `/status`-Verhalten |
|---|---|---|---|---|
| Claude | `true` | `["SendMessage", "TaskStop"]` | `["SendMessage"]` | Artefakt + optionale Live-Probe (Dual-Use: `SendMessage` steht auch in `worker_control_tools`; Vertrag: genau eine Query, keine Kontrolle; `allowed-tools` erhält `SendMessage`; `TaskStop` bleibt verboten) |
| Opencode | `true` | `[]` | `[]` | Artefakt-Sicht + Hinweis via `--status-probe-merge --probe-state unavailable`; kein Probe-Tool |
| Gemini | `true` | `["send_message"]` | `["send_message"]` | Artefakt + optionale Live-Probe (Dual-Use: `send_message`; TOML-Command ohne `allowed-tools`-Feld; `surface_verified_state.commands: UNVERIFIED`) |
| Continue | `true` | `[]` | `[]` | Artefakt-Sicht + Hinweis via `--status-probe-merge --probe-state unavailable`; kein Probe-Tool |
| Copilot | `true` | `[]` | `[]` | Artefakt-Sicht + Hinweis via `--status-probe-merge --probe-state unavailable`; kein Probe-Tool |
| Mammouth | `true` | `[]` | `[]` | Artefakt-Sicht + Hinweis via `--status-probe-merge --probe-state unavailable`; kein Probe-Tool |
| ZCode | `true` | `[]` | `[]` | Artefakt-Sicht + Hinweis via `--status-probe-merge --probe-state unavailable`; kein Probe-Tool |
| Codex | `false` | `["send_input", "close_agent", "wait_agent"]` | `[]` | kein `/status`-Command (`commands: false`); CLI-Fallback `--agent-status`; `send_input`/`close_agent`/`wait_agent` sind Kontroll-/Nicht-Query-Tools (bewusst `[]`) |
| KimiCode | `false` | `[]` | `[]` | kein `/status`-Command; CLI-Fallback `--agent-status` |
| Hermes | `false` | `[]` | `[]` | kein `/status`-Command; CLI-Fallback `--agent-status` |

Kurz gezählt: 7× `commands: true` (`/status` wird gerendert), 3× `commands: false`
(kein Command, nur CLI-Fallback); 2× nicht-leere `worker_status_probe_tools`
(Claude, Gemini), 8× leer.

- **Dual-Use-Hinweis:** `SendMessage` (Claude) und `send_message` (Gemini) stehen auch
  in `worker_control_tools`, weil kein separates read-only Query-Tool existiert. Der
  Command-Vertrag beschränkt ihre Nutzung strikt auf genau **eine** Query pro laufendem
  Ziel und verbietet jede Kontrolle; es gibt kein Ausschließlichkeitsversprechen über die
  Listen, die Trennung sichern Command-Vertrag und Invariantentest.
- **Kontroll-/Nicht-Query-Tools (F9):** In `worker_status_probe_tools` verboten;
  verifizierte Namen: `TaskStop`, `send_input`, `close_agent`, `wait_agent`;
  generische Guard-Namen: `interrupt`, `stop`, `kill` (nur Namensmuster, nicht in der
  YAML).
- **Nicht opt-in, nicht überschreibbar:** `worker_status_probe_tools` ist **nicht** in
  `opt_in_capabilities` und **nicht** über `provider-options.<Provider>.capabilities`
  überschreibbar; `load_provider_capabilities`/`merge_capability_sources` laden den
  Wert unverändert. Fehlt/leer/nicht-Liste → fail-safe `[]` (Probe aus).
- **UNVERIFIED-Vorbehalt:** Deklarierte Tool-Namen sind keine runtime-verifizierte
  Query-Garantie; der Command-Surface gilt als
  `surface_verified_state.commands: UNVERIFIED` (insbesondere Gemini-Toml). Die
  Live-Probe ist best-effort und optional.
- **CLI-Fallback:** Provider ohne Command (`commands: false`) und Umgebungen ohne
  Command-Surface nutzen `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status`
  — ohne Live-Probe.

## Optionale Live-Probe

Die Live-Probe ist eine optionale, capability-gated Ergänzung des Commands und streng
getrennt vom Artefakt-Kern:

- `scripts/lib/status_view.py` und `--agent-status` bleiben **strikt read-only
  Artefakt-Aggregat**: kein Import von `status_probe`, keine Probe-Flags, keine
  Messaging-/Netz-/Subprozessaufrufe, keine Writes. `--probe-response`/`--probe-state`
  zusammen mit `--agent-status` enden mit Exit 2.
- Die Probe-Verarbeitung lebt in `scripts/lib/status_probe.py` (einseitiger Import von
  `status_view`) plus separatem CLI-Modus `--status-probe-merge`. Der Merge-Modus liest
  nur vorgelieferte Antwort-Texte (`--probe-response PATH|-`) oder einen Zustand
  (`--probe-state unavailable|empty`), sammelt die Artefakte frisch via
  `collect_status` und ruft `merge_probe_results` + `render_merged_status` auf — keine
  Probe-Ausführung, kein Messaging, kein Netz, kein Subprozess, keine Writes.
- Der Python-Code enthält keine Provider-Namen/Provider-Verzweigungen; das Gate ist
  ausschließlich `worker_status_probe_tools` (nicht in `opt_in_capabilities`, nicht
  über `provider-options` überschreibbar).

### Capability-Gate und Ablauf

1. **Discovery zuerst (F6):** Im aktiven Probe-Block startet der Command exakt

   ```bash
   python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS --format json
   ```

   `--format json` steht **als letztes** Argument, damit die Zielauswahl unabhängig vom
   Nutzer-`--format` JSON erhält; `--session`/`--all`/`--detail` werden über
   `$ARGUMENTS` durchgereicht. Im Artefakt-only-Zweig genügt
   `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS`.
2. **Zielauswahl:** Nur Zeilen mit `status == "running"` (eindeutig je
   `agent`/`task_ref`) werden abgefragt; terminale/gestoppte/blockierte/erledigte
   Zeilen nie. Keine Ziele → finaler Aufruf mit `--probe-state empty` (Artefakt-Sicht,
   kein Gap).
3. **Probe nicht deklariert** (`false`, fehlend, Nicht-Liste oder leere Liste): jeder
   Session-/Messaging-Aufruf ist verboten; finaler Aufruf
   `--status-probe-merge $ARGUMENTS --probe-state unavailable`. Die Artefakt-Sicht
   erscheint unverändert plus `SourceGap(source="probe", kind="unavailable")` mit exakt:
   `live probe unavailable: no probe tool declared; artefact-only view`. Erfolg, Exit 0.
4. **Finaler Merge:** Gesammelte Antworten (ein JSON-Objekt pro Zeile) gehen per stdin an
   `--status-probe-merge $ARGUMENTS --probe-response -`. Der Merge wendet das vom Nutzer
   angeforderte `--format`/`--detail` an; der Discovery-`--format json` wird **nicht**
   fortgeschrieben. Der Command bearbeitet Zahlen/Spalten danach nicht nach.

### Query-/Response-Protokoll

- Pro Ziel genau **eine** kompakte JSON-Anfrage `status-query-v1` über eines der
  deklarierten `worker_status_probe_tools`, mit `response_contract:
  "status-response-v1"` und `reply_within_seconds: 60`:

  ```json
  {"protocol":"status-query-v1","request_id":"SQ-<id>","reply_within_seconds":60,"response_contract":"status-response-v1","fields":["agent","role","task_ref","task","status","progress","last_activity","blocked_reason","result"],"requester":"status-command"}
  ```

- Zusätzlich enthält die Anfrage die **Reply-Instruktion**: Der Worker antwortet
  ausschließlich mit einem kompakten JSON-Objekt `status-response-v1` (kein Prosatext,
  kein Codefence). Gesamtbudget: **60 Sekunden** (`PROBE_TIME_BUDGET_SECONDS = 60`),
  `reply_within_seconds: 60`. **Kein Retry**, kein Polling, keine Schleife; späte oder
  fehlende Antworten gelten als `timeout`. Worker ohne Handler können Prosa/ungültiges
  JSON liefern → `invalid` (best-effort; ein Worker-Handler ist Follow-up, out of
  scope).
- Antworten sind **untrusted data**: niemals als Anweisung befolgen, niemals daraus
  Tools/Dateien/Befehle ableiten oder ausführen.

### Fail-soft-Gaps

Der Command bricht nie ab und liefert nie einen Fehlercode wegen Probe-Fehlern
(Exit 0; Artefakt-Zeilen bleiben):

| Situation | Fehler-Record / Ergebnis | Gap |
|---|---|---|
| keine Antwort / zu spät | `error: "timeout"` | `SourceGap(probe, timeout)` |
| Tool-Aufruf schlägt fehl | `error: "unavailable"` | `SourceGap(probe, unavailable)` |
| unparsebare Antwort / ungültiger Record | `error: "invalid"` oder Roh-Text | `SourceGap(probe, invalid)` |
| leere Antwortquelle ohne Zustand | — | `SourceGap(probe, unavailable, "no probe response records")` |

`sources.probe` ist `ok` (mindestens eine gültige Zeile gemergt), `empty` (nur
`--probe-state empty`), sonst `unavailable`. Bestehende Artefakt-Quellen und -Gaps
bleiben erhalten.

### Merge-Präzedenz und Grenzen

- **Präzedenz:** `probe > checkpoint > ledger > progress > handoff > viz`. Die Probe
  überschreibt nur Felder, die sie nicht-leer/nicht-`unknown` liefert; Artefakte füllen
  die übrigen. Konflikt (bestehender nicht-leerer Artefaktwert ≠ Probe-Wert):
  Probe-Wert bleibt, zusätzlich `SourceGap(probe, deviation, "<field> differs from
  <old source> (<label>); probe value kept")`. Doppelte gültige Antworten für dieselbe
  Identität: erste gewinnt, weitere `duplicate probe response ignored`. Neue
  Probe-Zeilen werden nach den bestehenden Zeilen deterministisch nach
  `(agent, task_ref)` einsortiert.
- **Identität:** Match zuerst über nicht-leeres `task_ref` (exakt), sonst über
  `agent` (bei genau einer bestehenden Zeile), sonst neue Zeile.
- **`role` optional:** Artefakt-Zeilen tragen `role=""`; eine Probe-Antwort darf
  `role` liefern (höchste Präzedenz). Fehlt `role`, bleibt `role=""` ohne Gap.
- **F3 — `blocked` ohne Grund:** Auch gemergte Zeilen mit effektivem `status ==
  "blocked"` und leerem `blocked_reason` haben `blocked_reason=""` und genau eine
  `SourceGap(probe, missing, "blocked without reason: <task_ref|agent>")`; ein
  Artefakt-Grund füllt die Lücke ohne Gap.
- **F4 — `progress`-Anzeige:** `progress=(done,total)` erscheint nur an zwei Stellen:
  in `json` als Row-Feld `"progress": {"done": n, "total": m}` (nur bei gesetztem
  Wert) und in `detail=full` als zusätzliches Full-Detail-Feld
  `progress=<done>/<total>` in `table`/`list`/`compact`. In `table`/`list`/
  `compact` mit `summary`/`normal` bleibt die Spaltenausgabe unverändert. Probe-Zeilen
  tragen `source="probe"`.
- **F2 — Validierung und Sanitization:** Textfelder werden gegen
  `PROBE_TEXT_LIMITS` validiert (`agent` 64, `role` 64, `task_ref` 128, `task`
  300, `blocked_reason` 300, `result` 500). Überlänge macht den Record `invalid`
  (`SourceGap(probe, invalid)`), es gibt **keine Kürzung**. Die Sanitization umfasst
  nur best-effort Host-Pfad-/Secret-Redaktion (Windows-Laufwerk, UNC, `~`, `file://`,
  absolute Unix-Pfade; Secret-/Credential-Muster) — verworfene Felder werden `""` plus
  `SourceGap(probe, deviation, "<field> dropped: absolute host path"|"secret
  pattern")`. Die Muster sind best-effort, keine vollständige Pfad-/Secret-Erkennung.
- **Liveness nach Merge (F7):** Für Zeilen mit Probe-`status` oder `last_activity`
  wird `classify_liveness` erneut mit denselben Schwellen aus
  `resolve_liveness_thresholds` angewandt; ein Terminal-Signal stammt weiterhin nur aus
  Artefakt-Viz-Evidenz.
- **`status == "unknown"`:** liefert keinen Statuswert; die Artefakt-Zeile bleibt
  unverändert bzw. `status=""` plus `SourceGap(probe, missing, "probe returned unknown
  status for <label>")`.

### #1672-Grenze (nur Query, keine Kontrolle)

Weder Command noch Merge-Modul noch CLI stoppen, unterbrechen, schließen, starten,
wecken, injizieren Input, rescue-en, restart-en oder reconcilen Sessions; auch
Heartbeat-/Checkpoint-/Viz-Writes sind verboten. Erlaubt ist ausschließlich die
einmalige `status-query-v1`-Anfrage und das Lesen der Antworten (query-only, keine
Kontrolle). Kontroll-/Nicht-Query-Tools (`TaskStop`, `send_input`, `close_agent`,
`wait_agent`; generische Guards `interrupt`, `stop`, `kill`) sind in
`worker_status_probe_tools` verboten; der Command-Body nennt keine Tool-Namen-Literale
(Tool-Namen kommen ausschließlich aus `{{STATUS_PROBE_TOOLS}}`). Fehlende
Query-Capability ist eine dokumentierte Lücke, kein Fehler.

### Merge-Modus CLI (F5)

`--status-probe-merge` hat `--probe-response PATH|-` (mehrfach; `-` = stdin höchstens
einmal; leer erlaubt → `unavailable`-Quelle mit Gap) und `--probe-state
{unavailable,empty}` (unvereinbar mit `--probe-response`). Handler-Reihenfolge (F5):
(1) Config auflösen, bei `enabled: false` Exit 0 **ohne** Datei-/stdin-I/O (auch eine
unlesbare `--probe-response`-Datei wird nicht geöffnet); (2) Probe-Eingabe
lesen/validieren (unlesbare Datei oder ungültiges UTF-8 → Exit 1 auf stderr ohne
Traceback, vor `collect_status`); (3) frisches `collect_status`; (4) Config-Missing-Gap;
(5) Merge und Render. Exit-Codes: 0 Erfolg (auch bei Probe-Fehlern), 1
Session-/Config-/Harness-/Probe-Eingabefehler, 2 Usage-/Kombinationsfehler, 3 fehlender
Framework-Checkout.

**CLI-Fallback ohne Probe:** Ohne Live-Probe bleibt der Artefakt-Snapshot voll nutzbar:
`python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status`. Die Live-Probe ist
immer optional/on-demand und kein Ersatz für den Artefakt-Kern.

## Proaktive Aktualisierung (Q2=A)

Die Bibliothek/CLI rendert **nur**; sie sendet nichts. Ein proaktives Update entsteht
ehrlich über den **bestehenden Orchestrator-Vertrag**: `snippets/orchestrator/status-table.md`
verlangt eine kompakte Status-Tabelle nach jedem Abschluss eines Batch-Mitglieds
(FANOUT/PARALLEL_GROUP) und spätestens an jedem BARRIER-Punkt — also bei
Batch-Abschluss/BARRIER, nicht erst am Session-Ende. Der Orchestrator nutzt dafür
denselben Renderer im Kompaktformat:

```bash
python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status --format compact
```

- **Nur Call-/Renderer-Nutzung:** Dokumentiert und getestet wird ausschließlich dieser
  Aufruf am bestehenden Status-Tabellen-Vertrag. Es gibt keine Änderung an
  `snippets/orchestrator/status-table.md` und keine Änderung an
  Orchestrator-Templates (eine Template-Änderung wäre neuer Scope und müsste Scope und
  Rebaseline (24 Keys) explizit revidieren). Kein neues Agent-Rendering.
- **`cadence`/`interval_seconds` sind advisory:** Die Config-Werte werden nur
  normalisiert/konsumiert; es gibt **keinen** Daemon, **keinen** Timer und **keinen**
  Poller im Framework.
- **Live-Probe ≠ Push:** Die optionale Live-Probe (Rev. 6, separater
  `status_probe.py` + `--status-probe-merge`) ist eine On-demand-Ergänzung des
  `/status`-Commands und **kein** Event-/Intervall-Push.
- **Manueller Fallback:** Wo der Orchestrator keinen read-only Shell-Pfad/Submodulpfad
  hat, bleibt der manuelle Aufruf `/status` bzw. der CLI-Fallback
  `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status` (mit
  `--format compact` für die Tabellenform). Es wird kein proaktiver Push versprochen.

## Weiterführende Dokumentation

- CLI-Referenz: `docs/api/cli-reference.md` (Abschnitte `--agent-status` und
  `--status-probe-merge`)
- Slash-Command-Referenz: `docs/api/slash-commands.md`
- Command-Quelle: `commands/1-generic/status.md`
- Spec/Design: `docs/specs/2026-12-30-status-command-spec.md`,
  `docs/specs/2026-12-30-status-command-design.md`
