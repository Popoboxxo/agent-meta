# Agent-Status-Reporter (`/status` + `sync.py --agent-status`) — Spec

> Status: Entwurf (2026-12-30)
> **Revision:** Rev. 4 (2026-12-30) — Review-Runde 3 eingearbeitet (MAJOR-1, MINOR 1–7, INFO-2); Status bleibt `Entwurf`.
> **Issue:** #1720 — feat: provider-agnostic agent status reporter for the main chat (unified, configurable format + fleet liveness check)
> **Verwandt:** #1672 (Watchdog: Detect/Interrupt/Rescue — **out of scope**), #1357 (progress reporting / Event-Store), #1773 (keine Micro-Subagent-Spawns), #681 (worker-liveness guidance)
> **spec-id:** `SPEC-status-command-2026-12-30`
> **Design:** `docs/specs/2026-12-30-status-command-design.md`
> **Klassifikation:** XL / Architectural (F7: öffentliche Command-/CLI-/Config-Contracts, Schema-Änderung, mehrere Subsystem-Grenzen; ~24–30 Dateien inkl. Tests/Doku/Rebaseline)
> **Basis:** Arbeitsbaum `main`, Stand 2026-12-30; vor Plan-Erstellung gegen den PR-Basis-Commit verifizieren.
> **Freigabe:** Dieser Entwurf ist **nicht** freigegeben. Plan und Implementierung starten erst nach expliziter Nutzer-Freigabe (Dokument-Status auf `APPROVED` mit Datum) und Entscheidung von Q1–Q9. **Q2 ist eine bindende Freigabebedingung:** sie muss vor `Status: APPROVED` entschieden werden; AC-STATUS-25 ist an die Q2-Entscheidung gekoppelt (ohne Q2 keine Freigabe).
> **Sprache:** Deutsch (interne Doku), Code/Symbole/Commands Englisch.

## Problem

Die Main Chat hat keine einheitliche, provider-agnostische Sicht darauf, welche Agenten
(Orchestrator, Worker, verschachtelte Subagenten) in der aktuellen Session laufen, welchen Task
sie bearbeiten, ob sie noch aktiv sind und wo Daten fehlen. Vorhandene Flächen sind getrennt:

- `snippets/orchestrator/status-table.md` verlangt nur eine Batch-Tabelle
  (`Agent | Task | Status`) mit eigenem Vokabular `in_progress`, ohne Liveness, ohne
  Plan-Zähler, ohne Gaps.
- `scripts/lib/checkpoint.py` (autoritativer Store), `scripts/lib/progress.py` (#1357),
  `scripts/lib/progress_view.py` (#1279), `scripts/lib/rehydrate.py`/`recovery.py` und
  `scripts/lib/viz.py` liefern je eigene Teilansichten und Formate.
- In der im Issue #1720 beobachteten Session waren Hintergrund-Worker unsichtbar; die Main Chat
  musste manuell nachfragen. Der Orchestrator konnte ohne Shell die Worker nicht selbst
  inspizieren.

## Ziel

1. **Ein** read-only Aggregator (`scripts/lib/status_view.py`) führt Checkpoint-Store,
   Progress-Store, Plan-Ledger, Handoff/Rehydrate-Sicht und Viz-Events zu einem `StatusSnapshot`
   zusammen — mit expliziten Quellen-Status und `SourceGap`-Liste statt geratener Werte.
2. **Ein** CLI-Modus (`scripts/sync.py --agent-status`) und **ein** dünner prompt-only Command
   (`commands/1-generic/status.md`) rendern denselben Snapshot in `table`, `list`, `compact`
   oder `json` sowie `summary`, `normal`, `full`.
3. **Ein** provider-neutraler Config-Block `agent_status` (enabled, cadence, interval_seconds,
   format, detail, liveness) mit fail-soft-Normalisierung und Findings.
4. **Ehrliche Liveness:** `alive | suspect_stalled | dead | unknown | not_applicable` mit
   Task-Klassen-Schwellwerten (No-activity- und Hard-Deadline-Fenster) aus
   `rules/1-generic/worker-liveness.md`; ohne Signal `unknown`, nie `alive`.
5. **Ein** Task-Status-Vokabular: `pending | running | blocked | done | failed` aus
   `lib.progress.STATUSES`, Legacy-Aliase akzeptiert, unbekannte Werte als Lücke ausgewiesen;
   das Issue-Vokabular `running|stalled|blocked|done|dead|unknown` wird explizit auf
   `(status, liveness)` abgebildet (IC-2) und `blocked_reason` belegt; `dead` bekommt eine
   belegbare Regel, ohne Aktionen (#1672 bleibt außen vor).
6. **Provider-Parität über Capabilities:** Command-Rendering nur über `commands: true` (7
   Provider); Provider ohne Command-Oberfläche (Codex, KimiCode, Hermes) nutzen den
   dokumentierten CLI-Fallback. Kein `if provider == ...`.
7. **Wiederverwendbare Collector-Schnittstelle** für eine spätere Nutzung durch #1672 — ohne
   Aktionen in diesem Scope.

## Nicht-Ziele

- **Kein #1672:** keine Stall-Aktion, kein Interrupt/`SendMessage`/`TaskStop`/`send_input`/
  `close_agent`, kein WIP-Rescue, keine Session-Reconciliation, keine Prozessbäume.
- Kein neuer Agent, keine neue Rolle, kein `requires_roles`, kein Agent-Dispatch.
- Kein Daemon, kein Poller, kein Scheduler/Timer; `cadence`/`interval_seconds` sind advisory.
- Keine Persistenz: `status_view` schreibt keine Dateien und nichts in `.meta-viz/`.
- Keine Provider-API-Abfrage aus Bibliothek/CLI; optionale `git`/`gh`-Anreicherung nur im
  Command-Prompt und nur read-only.
- Kein Ersatz/ändertes Verhalten von `--progress-report`, `--rehydrate`, `--checkpoint` oder
  `/handoff`; keine Änderung an bestehenden Agent-Templates.
- Keine Änderung von `scripts/lib/progress.py` (Vokabular wird importiert, nicht dupliziert).
- **Keine Usage-Skill-Änderung** (`.opencode/skills/`, `.gemini/skills/`): Das Issue nennt
  Usage-Skills als berührte Fläche. In diesem Scope wird bewusst **keine** Skill-Datei
  angelegt/geändert — Begründung: Skills werden pro Provider generiert und ein neuer/geänderter
  Skill erweitert die Provider-Renderfläche und Rebaseline ohne Funktionsgewinn; der
  Command-Prompt (`commands/1-generic/status.md`) plus CLI-Fallback plus `docs/howto/agent-status.md`
  decken die Nutzung. **Follow-up:** eigene Issue für eine Skill-Verweisung auf `/status` und den
  CLI-Fallback, falls die Auffindbarkeit über Skills später gewünscht ist (nicht Teil dieser Spec).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1 — `scripts/lib/status_view.py` (neu): Konstanten und Dataclasses

Modul importiert nur Stdlib + `lib.progress` (`STATUSES`, `STATUS_ALIASES`,
`read_progress`), `lib.checkpoint`, `lib.recovery`, `lib.viz`,
`lib.consistency.spec_plan` (`parse_task_ledgers`), `lib.plan_identity` (`TASK_HEADER_RE`,
`derive_plan_id`, `make_task_ref`). Der Progress-Pfad wird **nicht** separat resolviert:
`read_progress` löst den Progress-Root intern über `progress_dir` auf
(`scripts/lib/progress.py:648-700`); ein eigener Resolver gehört nicht in `status_view.py`.
Keine Provider-Namen, keine Provider-Equality-Zweige, keine Schreib-Imports (`write_atomic`,
Lock-APIs), kein `subprocess`. Hinweis zur Import-Prüfung (AC-STATUS-11): `lib.progress`
importiert `write_atomic` transitiv (`scripts/lib/progress.py:28`); das ist **kein** Verstoß,
geprüft werden nur direkte Imports/Aufrufe in `status_view.py`.

```python
FORMATS = ("table", "list", "compact", "json")
CONFIG_FORMATS = ("table", "list", "compact")
DETAILS = ("summary", "normal", "full")
CADENCES = ("on_demand", "event", "interval")
LIVENESS_STATES = ("alive", "suspect_stalled", "dead", "unknown", "not_applicable")
SOURCES = ("checkpoint", "progress", "ledger", "handoff", "viz")
GAP_KINDS = ("missing", "unavailable", "deviation")

@dataclass(frozen=True)
class SourceGap:
    source: str                       # one of SOURCES (or "config")
    message: str                      # human-readable, no secrets/absolute host paths
    kind: str = "missing"             # one of GAP_KINDS
    def to_dict(self) -> dict: ...

@dataclass(frozen=True)
class AgentStatusRow:
    agent: str                        # agent/role name from source, "" if unknown
    role: str = ""                    # rule-based "" only: no source has a separate role field (no fabrication)
    task: str = ""                    # task title or description
    task_ref: str = ""                # <plan_id>#<task_id> via make_task_ref, else ""
    status: str = ""                  # one of lib.progress.STATUSES, "" when gap
    liveness: str = "unknown"         # one of LIVENESS_STATES
    blocked_reason: str = ""          # reason when status == "blocked"; "" + gap if no reason
    started_at: Optional[str] = None  # ISO-8601 UTC: min(timestamp) across the row's records; None if none valid
    last_activity: Optional[str] = None  # ISO-8601 UTC from newest known timestamp
    result: str = ""                  # short result/next_step text
    source: str = ""                  # winning source name (one of SOURCES)
    def to_dict(self) -> dict: ...

@dataclass(frozen=True)
class StatusSnapshot:
    generated_at: str                 # ISO-8601 UTC (from now, injected in tests)
    scope: str = "current"            # "current" | "all"
    session_id: Optional[str] = None  # None when no session resolves or legacy events.jsonl (no session id) wins
    plan_ref: str = ""                # repo-relative plan path or ""
    next_task: str = ""               # next open task id/title or ""
    tasks_done: int = 0
    tasks_total: int = 0
    steps_done: int = 0
    steps_total: int = 0
    rows: Tuple[AgentStatusRow, ...] = ()
    sources: Tuple[Tuple[str, str], ...] = ()  # (source, "ok"|"empty"|"unavailable")
    gaps: Tuple[SourceGap, ...] = ()
    def to_dict(self) -> dict: ...

@dataclass(frozen=True)
class AgentStatusConfig:
    enabled: bool = True
    cadence: str = "on_demand"
    interval_seconds: int = 60
    format: str = "table"
    detail: str = "normal"
    liveness_enabled: bool = True
    stall_after_minutes: Optional[int] = None
    findings: Tuple[str, ...] = ()
```

Fehlerpfade: `to_dict()` serialisiert nur die deklarierten Allowlist-Felder, keine Pfade außer
`plan_ref` (repo-relativ), keine Prompts/Dateiinhalte/Secrets. Alle Dataclasses sind frozen.
`to_dict()`-Form (verbindlich, deckungsgleich mit Datenfluss und AC-STATUS-9):
`StatusSnapshot.to_dict()` liefert `generated_at`, `scope`, `session_id`, `plan_ref`, `next_task`,
`tasks: {"done": tasks_done, "total": tasks_total}`,
`steps: {"done": steps_done, "total": steps_total}`, `rows: [row.to_dict(), ...]`,
`sources: {<source>: <status>, ...}` (Objekt/Dict aus den `(source, status)`-Tupeln) und
`gaps: [gap.to_dict(), ...]`. `AgentStatusRow.to_dict()` liefert die deklarierten Felder der Row
(inkl. `blocked_reason`), `SourceGap.to_dict()` `source`, `message`, `kind`. Es gibt keine
flachen Ersatzschlüssel (`tasks_done`/`steps_done` etc.) im JSON.

**Feldherkunft `role` und `started_at` (M4/m3/m-10, verifiziert):** `Checkpoint`
(`scripts/lib/checkpoint.py:260-307`) hat weder `started_at` noch `role`; sein Fallback-Identitätsset
ist `(session_id, agent, task_id, task_description)` — die Checkpoint-Felder liegen in
`checkpoint.py:292-307` (`to_dict()`), `session_id` trägt der Session-Datensatz
(`checkpoint.py:569-575`) und steht nicht in `to_dict()`. Deshalb:
- `started_at` = Minimalwert (frühester gültiger Zeitstempel, ISO-8601 UTC) ausschließlich über
  die **eigenen** Records der Zeile: Checkpoints mit gleicher Zeilen-Identität (`task_ref`,
  ersatzweise `(session_id, agent, task_id, task_description)` aus `checkpoint.py:292-307` plus
  `session_id` aus `checkpoint.py:569-575`),
  Progress-Events mit passender Identität (`ts`, `progress.py:136`) und Viz-Events, die der Zeile
  zugeordnet sind (`agent` = Zeilen-`agent`; trägt das Event `task_id`/`task_ref`, muss es passen).
  Session-weite Events (`session_start`, `session_end`, `config_change`, `log` ohne `agent`/
  `task_id`) zählen **nie** als per-Row-`started_at`; `session_end` ist nur Terminal-Signal (M-5).
  Kein gültiger Zeitstempel → `None` (keine Schätzung, kein Erfinden aus `updated_at`/`created_at`
  der Session-Datei).
- **Zeitnormalisierung (m-10):** Alle Zeitstempel werden als aware UTC `datetime` normalisiert:
  Epoch-`int`/`float` aus Checkpoints (`timestamp = time.time()`, `checkpoint.py:288`) →
  `datetime.fromtimestamp(v, tz=timezone.utc)` (`bool` und nicht-finite/out-of-range Werte
  ungültig); ISO-8601-Strings (viz/progress `ts`) mit `Z` oder Offset → in UTC konvertiert;
  **naive** ISO-Strings und unparsebare Werte gelten als ungültig und werden **nicht** als UTC
  „repariert“ (sie zählen weder für Liveness noch für `started_at`/`last_activity`/Session-Auswahl).
- `role` = regelbasiert immer `""`: keine der Quellen (Checkpoint, Progress, Viz, Ledger, Recovery)
  hat ein separates Rollenfeld (`checkpoint.py:292-307`, `progress.py:116-136`). Keine Ableitung
  aus `agent`, Template-Namen oder Provider; leere Rolle ist kein Fehler und erzeugt keine eigene
  Lücke (nur in `detail="full"`/JSON sichtbar).

### IC-2 — `scripts/lib/status_view.py` (neu): Funktionen

```python
def resolve_agent_status_config(config: object = None) -> AgentStatusConfig: ...
def normalize_agent_status(raw: object) -> Optional[str]: ...
def classify_liveness(
    status: Optional[str],
    last_activity: Optional[datetime],
    *,
    now: datetime,
    threshold_minutes: int,
    dead_after_minutes: Optional[int] = None,
    terminal_signaled: bool = False,
    liveness_enabled: bool = True,
) -> str: ...
def collect_status(
    project_root: Path,
    config: Optional[dict] = None,
    *,
    session_id: Optional[str] = None,
    scope: str = "current",
    now: Optional[datetime] = None,
) -> StatusSnapshot: ...
def render_status(
    snapshot: StatusSnapshot,
    *,
    format: str = "table",
    detail: str = "normal",
) -> str: ...
```

Vertrag und Fehlerpfade:

- **`resolve_agent_status_config`**: nie `raise`. Fehlender Block → dokumentierte Defaults ohne
  Findings. Nicht-Mapping-Block → Defaults + genau ein Finding. Jeder ungültige Skalar/Wert
  fällt auf seinen Default zurück mit Finding im Format
  `agent_status.<key>: <problem>; using <default>` (geschachtelt:
  `agent_status.liveness.<key>: ...`). `format`-Whitelist ist `CONFIG_FORMATS` (kein `json`);
  `cadence` `CADENCES`; `detail` `DETAILS`; `interval_seconds` Integer ≥ 0 (kein `bool`);
  `stall_after_minutes` `None` oder Integer > 0 (kein `bool`; Schema `minimum: 1`, m-5);
  `enabled`/`liveness.enabled` Boolean.
- **`normalize_agent_status`**: Lowercase, `-`→`_`, dann `STATUS_ALIASES` aus `lib.progress`;
  Rückgabe nur für Werte in `STATUSES`, sonst `None`. Nicht `progress.normalize_status`
  verwenden (dessen Fallback auf `running` ist für eine Statusanzeige unehrlich).
- **`classify_liveness` (M-3, autoritative Auswertungsreihenfolge):** gibt immer einen Wert aus
  `LIVENESS_STATES` zurück; wirft nie. Die Reihenfolge unten ist die einzige Wahrheit; die
  Mapping-Tabelle weiter unten ist reine Darstellung und muss ihr folgen:
  1. `liveness_enabled is False` → `not_applicable`.
  2. `status` (normalisiert) ∈ `pending|blocked|done|failed` → `not_applicable` (Status selbst
     bleibt in der Status-Zelle sichtbar).
  3. `status` ist leer/`None`/unbekannt → `unknown` (**nicht** `not_applicable`; kein
     Terminal-Status liegt vor, da Schritt 2 bereits terminale Status abgefangen hat).
  4. `status == "running"`:
     a. `terminal_signaled is True` (belegtes Terminal-Signal gemäß M-5, siehe unten) → `dead`.
     b. `last_activity is None`/ungültig/naiv oder `threshold_minutes` ≤ 0/kein `int` (kein
        `bool`) → `unknown` (nie `alive`).
     c. Alter > `dead_after_minutes` (nur wenn `dead_after_minutes` ein `int` > 0 ist) →
        `dead` (Hard Deadline überschritten, `worker-liveness.md:18-22`). `dead_after_minutes`
        `None`/≤ 0/unbrauchbar → Zweig entfällt (kein `dead` ohne belegte Deadline).
     d. Alter > `threshold_minutes` → `suspect_stalled`; sonst (Alter ≤ `threshold_minutes`) →
        `alive`.
  Zeitvergleich in aware UTC; **nur** gültige, zeitzonenbehaftete Zeitstempel zählen als aktuell
  (Normalisierung siehe IC-1; naive/unparsebare Zeit → `unknown`, nicht als UTC „reparieren“).
  Ein Zeitstempel in der Zukunft ergibt negatives Alter (≤ Schwelle) und damit `alive` nur,
  wenn ein gültiger Timestamp vorliegt.
  **`terminal_signaled` (M-5, verifizierte Event-Namen):** Belegte Viz-Event-Typen sind
  `session_start`, `session_end`, `agent_start`, `agent_end` (mit `status`), `delegate_out`,
  `tool_call`, `log`, `config_change` (`scripts/viz-report.py:176-229`;
  `scripts/viz-logger.py:198-200`; Status-Enum für `agent_end`: `success|error`,
  `viz-logger.py:210-214`; fehlender Status wird im Report als `done` gelesen,
  `viz-report.py:192`). Ein Terminal-Signal für eine Zeile liegt genau dann vor, wenn:
  - ein `agent_end`-Event mit `status not in (None, "", "success", "done", "completed")` (also
    z. B. `error`; alle anderen nicht-leeren Nicht-Erfolgswerte gelten ebenfalls als terminal)
    **für dieselbe Identität** (`task_id`/`task_ref` des Events = Zeile, sonst `agent` = Zeile)
    existiert **und** strikt neuer (größerer `ts`) als der jüngste `running`-Record der Zeile ist
    **und** kein jüngeres `agent_start` oder erfolgreiches `agent_end` derselben Identität folgt
    (nur der jüngste Record pro `task_ref`/Identität zählt); **oder**
  - ein `session_end`-Event derselben Session existiert und strikt neuer als der jüngste
    `running`-Record der Zeile ist (session-weites Ende, für alle laufenden Zeilen der Session).
  Explizit **kein** Terminal-Signal: `agent_end` mit `status` ∈ `(None, "", "success", "done",
  "completed")` (normale Fertigmeldung). Widerspricht eine normale Fertigmeldung einem noch
  `running` geführten Status, entsteht `SourceGap(kind="deviation")` — **nicht** `dead`.
  Checkpoint-Status `failed`/`timeout` ist ein Statuswert (→ Schritt 2 `not_applicable`), kein
  Terminal-Signal für eine `running`-Zeile. `dead` löst keine Aktion aus (#1672 out of scope).
  - Hard-Deadline-Defaults aus `rules/1-generic/worker-liveness.md:18-22`: S 15 min, M 30 min,
    L/XL 90 min; unbekannte Task-Klasse folgt Q5 (Empfehlung: 10 min soft / 15 min hard).
- **Issue-#1720-Vokabular → `(status, liveness)` (M3/M-3, Mapping-Tabelle nur Darstellung):**
  Die Issue-Begriffe werden nie roh in `status` gespeichert; sie liefern ausschließlich Eingaben
  für `classify_liveness` (und `blocked_reason`). Die Tabelle ist für alle Zeilen durch die
  autoritative Auswertungsreihenfolge oben gebunden und darf ihr nie widersprechen:

  | Issue-Begriff | `status` (normalisiert) | `liveness` (immer `classify_liveness(...)`) |
  |---|---|---|
  | `running` | `running` | `alive|suspect_stalled|dead|unknown` gemäß Reihenfolge 4 |
  | `stalled` | `running` | `classify_liveness(...)`; `suspect_stalled` nur wenn Schritt 4d es ergibt (Hard Deadline/Terminal-Signal/fehlender Timestamp gewinnen) |
  | `blocked` | `blocked` | `not_applicable` (Schritt 2, plus `blocked_reason`) |
  | `done` | `done` | `not_applicable` (Schritt 2) |
  | `dead` | Quellstatus normalisiert; für die `dead`-Zuordnung gilt die Zeilen-Einstufung `running` (bei leerem Quellstatus wird dafür `running` angenommen; `classify_liveness` selbst erhält `running` — leerer Status bleibt dort `unknown`, Schritt 3) | nur `dead`, wenn `classify_liveness` mit Status `running` und **belegtem** Terminal-Signal (M-5) oder Alter > `dead_after_minutes` `dead` ergibt; sonst Ergebnis von `classify_liveness` und bei unbelegtem `dead`-Label `SourceGap(kind="deviation")` |
  | `unknown` | `""` (Lücke) oder Quellstatus | `unknown` bei leerem/unbekanntem Status (Schritt 3), bei Quellstatus gemäß Reihenfolge (terminal → `not_applicable`) |

  Mapping nur auf die in `SOURCES`/`lib.progress.STATUSES` bekannten Quellwerte; unbekannte
  Rohwerte bleiben `None`/Gap (AC-STATUS-6), nie stiller Fallback auf `running`. `dead` löst
  keine Aktion aus (kein Interrupt/Rescue; #1672 out of scope).
- **`blocked_reason` (M3/m-6):** Nur gesetzt, wenn der effektive `status == "blocked"`. Quelle in
  Präzedenzreihenfolge: (1) Checkpoint `status_summary`, dann `next_step`, dann `result`
  (`scripts/lib/checkpoint.py:269-285`); (2) Progress-Event `details`, dann `impact`
  (`scripts/lib/progress.py:130-133`). Es gibt **keine** dritte Quelle: `lib.recovery`
  (`ResumeContext`/`RecoverySource`, `scripts/lib/recovery.py:49-75`) führt kein
  Blocked-Reason-Feld; `RecoverySource.note` (`:60`) ist bereits aus Checkpoint
  `status_summary`/`task_description` abgeleitet (`recovery.py:326-329`) und wird nicht
  dupliziert. Höhere Präzedenz gewinnt; abweichender niedrigerer Wert →
  `SourceGap(kind="deviation")`. Ist der Status `blocked` und keine Quelle liefert einen
  nicht-leeren Grund, bleibt `blocked_reason=""` und es entsteht
  `SourceGap(source=<Gewinnerquelle>, kind="missing",
  message="blocked without reason: <task_ref|agent>")`. Nicht-blockierte Zeilen tragen immer
  `blocked_reason=""` ohne Lücke.
- **`collect_status`**: nie `raise` für fehlende/corrupte/unlesbare Quellen. `scope` ∈
  `{"current", "all"}`; `scope == "current"` mit `session_id` liest genau diese Session,
  ohne `session_id` die neueste Session; `scope == "all"` aggregiert alle Sessions. Ein
  ungültiger `session_id`-Wert wird **nicht** an `CheckpointStore` gereicht, sondern als
  `SourceGap(source="checkpoint", kind="unavailable", message="invalid session id")` erfasst.
  Jeder Quell-Adapter läuft isoliert: eine unerwartete Exception einer Quelle wird zu
  `SourceGap(source=<name>, kind="unavailable", message=<type>: <kurz>)`; die übrigen Quellen
  laufen weiter. `now` default = `datetime.now(timezone.utc)`. **Task-Klasse/Schwellen (M-4):**
  `collect_status` hat keinen `task_class`-Parameter; die Schwellen werden pro Zeile aus dem
  Plan-Frontmatter der Zeile aufgelöst (`_PLAN_CLASS_RE =
  r"(?im)^[ \t]*(?:klasse|class)[ \t]*:[ \t]*[\"']?[ \t]*([SMLX]+)\b"` auf dem Plan-Text; Präzedenz
  belegt in `docs/plans/2026-12-06-handoff-command-plan.md:8` `klasse: M (…)` und
  `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9` `class: XL`). Granularität ist
  **pro Plan** (alle Rows desselben Plans teilen die Klasse; Checkpoint/Progress tragen kein
  Klassenfeld). Gesucht wird nur der
  führende Klassen-Token der Zeile; Plan-Pfad ist der über Ledger/`plan_ref` repo-relativ
  aufgelöste Plan innerhalb von `project_root` (read-only gelesen). Abbildung S→(10,15),
  M→(20,30), L/XL→(60,90) (No-activity, Hard-Deadline, `worker-liveness.md:18-22`); fehlt eine
  Klasse, ist sie unbekannt/unlesbar oder keine bekannte Klasse, gilt der Q5-Default (Empfehlung
  10/15). Ein gesetztes `stall_after_minutes` überschreibt das weiche Fenster global, die
  Hard-Deadline bleibt Klassen-Default bzw. `dead_after_minutes`-Argument. Die Klassen-Tabelle
  ist zusätzlich direkt über `classify_liveness(..., threshold_minutes=..., dead_after_minutes=...)`
  unit-testbar (AC-STATUS-8).
- **Session-Kandidaten und Auswahl (m3/m-11, verifiziert):** Kandidaten für `current`/`all` sind
  die Vereinigung aus:
  1. Checkpoint-Store-Sessions: `CheckpointStore.from_config(...).list_sessions()`
     (`scripts/lib/checkpoint.py:673-680`) — Dateinamen-Stems unter `.meta-viz/checkpoints/`,
     Zeitstempel = `session["updated_at"]` der Session-Datei (`checkpoint.py:569-575`, gelesen
     über `load_session`, `checkpoint.py:628-630`), als Epoch-`float` (UTC); fehlt/ungültig →
     `created_at` (Epoch-`float`), sonst `None`;
  2. Viz-Sessions: `viz.list_sessions(project_root)` (`scripts/lib/viz.py:1375-1386`, Glob
     `events-*.jsonl`) mit dem jüngsten gültigen Event-Zeitstempel (`ts`) der Datei;
  3. Legacy-Viz-Log `.meta-viz/events.jsonl` (`viz.py:820` `EVENT_LOG`,
     `viz.py:1081-1091` `get_event_log_path(project_root, session_id=None)`) als eigener
     Kandidat mit **`session_id = None`** (das Legacy-Log trägt keine Session-ID), gelesen über
     `viz.read_events(project_root)` (`viz.py:1337-1372`), Zeitstempel = jüngstes gültiges `ts`.
  Alle Kandidaten-Zeitstempel werden gemäß IC-1 (m-10) als aware UTC normalisiert und verglichen;
  Kandidaten ohne gültigen Zeitstempel sortieren **konsequent als älteste** (Ranking nach
  gültigem Zeitstempel, dann `None`), Tie-Break deterministisch: Checkpoint vor Viz, dann
  lexikographisch größere Session-ID (Legacy mit `session_id=None` verliert gegen jeden gültigen
  Zeitstempel; bei komplett fehlenden Zeitstempeln entscheidet die feste Quellen-/Namensordnung).
  `scope == "current"` ohne `session_id` wählt den so bestimmten Kandidaten; gewinnt der
  Legacy-Kandidat, ist `Snapshot.session_id = None` (die Ausgabe kennzeichnet das als
  Legacy-Event-Log, kein Fehler). Wirft `list_sessions()`/`load_session()` `CheckpointPathError`
  (`checkpoint.py:251-257`, ausgelöst von `_guard_dir`, `checkpoint.py:417-432`, z. B.
  Symlink-Escape), wird das zu `SourceGap(source="checkpoint", kind="unavailable",
  message=<gekürzte Fehlermeldung ohne Host-Pfad>)` und die übrigen Quellen laufen weiter.
  Existiert kein Kandidat, ist die Ausgabe leer (0 Rows) mit `SourceGap`-Einträgen für die
  fehlenden Quellen (`missing`), Exit 0. `scope == "all"` vereinigt alle Kandidaten aus 1–3.
- **`render_status`**: rein, nie schreibend. Unbekanntes `format` → `table`, unbekanntes
  `detail` → `normal` (fail-soft). `format == "json"` liefert gültiges JSON
  (`json.dumps(snapshot.to_dict(), ensure_ascii=False)`); die übrigen Formate liefern
  Markdown/Text ohne ANSI-Sequenzen. Der **Kopf jeder Ausgabe** (m-7; auch `table`, `list`,
  `compact`, nicht nur JSON) enthält `Scope` (`current|all`), `Session` (die effektive
  `session_id` oder `none` bei Legacy/ohne Session) und `generated_at`; JSON trägt dieselben
  Werte in den Schlüsseln `scope`, `session_id`, `generated_at` (plus `plan_ref`, `next_task`,
  `tasks`, `steps`, `rows`, `sources`, `gaps`). Ausgabe enthält immer:
  - Kopf mit `Scope` + `Session` + `generated_at` und Task-Zustand (Status-Zusammenfassung),
  - Plan-Referenz + `next_task`, Zähler `tasks_done/tasks_total` und `steps_done/steps_total`,
  - bei `table`: GFM-Tabelle mit Spalten `Agent | Task | Status | Liveness | Last activity | Result`
    (`blocked_reason` erscheint in der `Result`-Zelle, wenn gesetzt, sonst `result`/`next_step`),
  - bei `list`: eine Zeile/Bullet-Gruppe pro Agent mit denselben Feldern,
  - bei `compact`: eine Zeile pro Agent im Format
    `<agent> [<status>|<liveness>] <task> (<last_activity>)` plus Kurz-Kopf,
  - `Sources`-Abschnitt mit jeder Quelle und ihrem Status (`ok|empty|unavailable`),
  - `Gaps`-Abschnitt; ohne Lücken explizit `none`; jede Lücke mit Quelle, Art und Text.
  Detailgrade: `summary` = Kopf + Zähler + Rows ohne `result`/`started_at` + Gaps nur als
  Anzahl; `normal` = Standard inkl. Rows, Sources und Gaps (inkl. `blocked_reason`-Anzeige);
  `full` = zusätzlich `role`, `task_ref`, `started_at`, `source` und `blocked_reason` pro Row
  sowie Abweichungen mit Quellwerten. `json` enthält `blocked_reason` in jeder Row über
  `to_dict()`.

**Quell-Adapter (intern, IC-2):** `_collect_checkpoints`, `_collect_ledger`,
`_collect_progress`, `_collect_handoff`, `_collect_viz`. Präzedenz pro Zeile/Feld:
Checkpoint-Store > Plan-Ledger > Progress-Store > Handoff/Rehydrate > Viz-Events. Die erste
Quelle mit einem Wert gewinnt; niedrigere Quellen füllen nur leere Felder. Weicht ein
niedrigerer Wert von einem bereits gesetzten ab, bleibt der höhere Wert stehen und es entsteht
ein `SourceGap(kind="deviation", source=<niedrigere Quelle>, ...)`. Zeilen-Identität ist
`task_ref` (`make_task_ref(plan_id, task_id)`), ersatzweise
`(session_id, agent, task_id, task_description)` (die tatsächlichen `Checkpoint`-Felder,
`checkpoint.py:292-307`; `session_id` aus `checkpoint.py:569-575`, da `to_dict()` es nicht
enthält); Sortierung deterministisch (Plan/Task-Nummer natürlich, dann Agent). Viz-`task_id` ist
eine Korrelations-UUID (`scripts/viz-logger.py:223-226`), also praktisch nie identisch mit einem
Checkpoint-/Task-`task_id`; die Viz-Zeilen-Identität fällt daher faktisch auf `agent` zurück
(erwartetes Verhalten, kein Widerspruch zu `task_ref`).
Plan-Ledger nutzt `parse_task_ledgers` und `TASK_HEADER_RE` (Tasks/Steps done/total, offener
nächster Task) und liest zusätzlich den Plan-Frontmatter-Klassen-Token (M-4); Viz nutzt
`viz.read_events` und `viz.list_sessions` (inkl. Legacy-`events.jsonl`, Session-Auswahl siehe
oben) und ordnet Events per Zeile zu (`agent`/`task_id`; session-weite Events nur als
`session_end`-Terminal-Signal, nie als per-Row-Zeitstempel); Handoff/Rehydrate nutzt die
read-only Resolver aus `lib.recovery` (kein Schreiben in Scratch; liefert keine
`blocked_reason`-Quelle, m-6).
Progress-Daten kommen ausschließlich aus `lib.progress.read_progress` (löst den Pfad selbst).
Optionales `git`/`gh` ist **nicht** Teil der Bibliothek.

### IC-3 — `scripts/sync.py` (geändert): CLI-Modus `--agent-status`

- Neue Parser-Argumente (keine Kollision mit bestehenden Flags):
  - `--agent-status` (`action="store_true"`, `dest="agent_status"` implizit): read-only Snapshot
    ausgeben. Der Dest-Name `agent_status` ist exakt der Schlüssel, den `_STDOUT_CLEAN_MODES`
    prüft (M1).
  - `--session ID` (`metavar="ID"`, default `None`): nur diese Session (nur mit `--agent-status`).
  - `--all` (`dest="status_all"`, `action="store_true"`): alle Sessions (nur mit `--agent-status`).
  - `--format {table,list,compact,json}` (default `None`): überschreibt `agent_status.format`.
  - `--detail {summary,normal,full}` (default `None`): überschreibt `agent_status.detail`.
- **M1 — Read-only-/Stdout-Zusicherung gegen `_build_context` (verifiziert, M-1):**
  `_build_context` (`scripts/lib/cli_commands.py:837-1048`) berührt im Self-Host-Repo das Schema
  und druckt Banner:
  - `cli_commands.py:914-918`: wenn `agent_meta_root.resolve() == Path.cwd().resolve()`, werden
    `update_roles_enum(agent_meta_root, log, dry_run=args.dry_run)` und
    `update_providers_enum(agent_meta_root, log, dry_run=args.dry_run)` **immer** aufgerufen; sie
    lesen das Schema und **schreiben nur, wenn `dry_run=False`** (`scripts/lib/schema.py:102-113`
    Early-Return im `dry_run`-Zweig, Write an `:113` nur dahinter; `:201-212` analog mit Write an
    `:212`). Bei `dry_run=True` loggen sie nur „would update …“.
  - `cli_commands.py:959`: `print(f"  i  auto-detected config: {candidate}")` auf **stdout**;
    `cli_commands.py:908-909`: `DRY-RUN — no files will be written`-Banner.
  - Fix: `"agent_status"` in `_STDOUT_CLEAN_MODES` (`scripts/sync.py:1473-1475`) aufnehmen. Der
    bestehende Zweig in `main()` (`scripts/sync.py:1567-1577`) setzt dann vor `_build_context`
    `args.dry_run = True` und leitet stdout per `contextlib.redirect_stdout(sys.stderr)` um;
    danach wird `args.dry_run` restauriert (`:1577`) und der Handler gibt sauber auf stdout aus.
    Damit ist jeder Schema-Write ausgeschlossen und Auto-Detect-/Dry-Run-Banner landen auf
    **stderr**.
  - **Stdout-/stderr-Vertrag `--agent-status` (M-1):** stdout enthält **ausschließlich** die
    gerenderte Ausgabe (`table`/`list`/`compact`) oder ist leer, wenn `agent_status.enabled`
    `false` ist; bei `--format json` enthält stdout ein einziges gültiges JSON-Objekt (pure JSON,
    keine Banner). stderr **darf** Dry-Run-/Auto-Detect-Banner (`cli_commands.py:908-909`, `:959`)
    und Config-Findings/Warnungen tragen; stderr-Inhalt ist nie ein Fehlerindikator (Fehler
    werden über Exit-Codes signalisiert).
- **M-2 — Kein Setup-Wizard im `--agent-status`-Pfad (verifiziert):** Ohne auflösbare Config
  (weder `--config` noch Auto-Detect) ruft `_build_context` heute den interaktiven
  Setup-Wizard auf (`cli_commands.py:961-970` → `scripts/lib/setup.py:378-579`; Prompts drucken
  und lesen in `setup.py:30-46`, `:65-92`, `:558-560`; auch mit `dry_run=True` wird der Wizard
  ausgeführt und gibt Preview/`DRY-RUN — no files will be written.` aus, `setup.py:553-560`,
  `cli_commands.py:970` liefert `None`). **Fix (minimaler Hook):**
  `_build_context(args, agent_meta_root: Path, log: "SyncLog", *, allow_setup: bool = True)` in
  `scripts/lib/cli_commands.py:837`; `main()` (`scripts/sync.py:1567-1579`) ruft beide Zweige mit
  `allow_setup=not getattr(args, "agent_status", False)`. Bei `allow_setup=False` und fehlender
  Config nach Auto-Detect: **kein** `run_setup_wizard`-Aufruf (keine Prompts, keine
  Wizard-Ausgabe auf stderr, keine Writes, keine TTY-Abhängigkeit); `_build_context` liefert
  stattdessen einen `_SyncContext` mit den Pflicht-Basiswerten `args`, `log`,
  `agent_meta_root` (`cli_commands.py:530-533`) sowie `config={}`, `project_root=Path.cwd()`,
  `config_path=Path.cwd()/".meta-config"/"project.yaml"`, `variables={}`, `platforms=[]`,
  `source_version=read_version(agent_meta_root)`, `viz_cfg={}` und
  `harness=<Ergebnis von _resolve_and_guard_harness(args, agent_meta_root, Path.cwd(), log)>`
  (nicht hart `None`; die übrigen Pfade bis zum Context-Aufbau werden übersprungen). Der
  Handler nutzt die dokumentierten
  Defaults aus `resolve_agent_status_config({})` und ergänzt, wenn `ctx.config == {}` und
  `not Path(ctx.config_path).exists()`, genau einen
  `SourceGap(source="config", kind="missing", message="no project config; using documented
  defaults")`; Exit 0. Der Harness-Guard (`_resolve_and_guard_harness`, `cli_commands.py:
  1051-1077`) läuft auch auf diesem Minimalpfad gegen `Path.cwd()` (ungültiger Harness/Außerhalb
  des checkout-root → Exit 1 wie sonst); sein Rückgabewert füllt `ctx.harness`. `--config <path>`
  bleibt erlaubt und wird normal geladen (Config-Ladefehler → Exit 1, siehe unten).
- **M2 — Modus-Validator vollständig (verifiziert, m-1):** Neue Funktion
  `_validate_agent_status_flags(parser, args)` analog `_validate_progress_flags`
  (`scripts/sync.py:326-350`), registriert in `main()` im Block `scripts/sync.py:1517-1524`
  (nach `_validate_update_models_flags`, vor `_normalize_check_dry_run`/
  `_validate_hash_report_flags`), also **vor** dem Early-Exit `--scan-staged`
  (`sync.py:1530-1531`) und vor `_build_context` (`sync.py:1567-1579`).
  Regeln (jeweils `parser.error`, Exit 2):
  1. `--agent-status` zusammen mit **irgendeinem** Prädikat aus `_MODE_HANDLERS`
     (`scripts/sync.py:1425-1469`) **außer dem eigenen Prädikat/Handler `agent_status`**
     (`_handle_agent_status`; analog `_validate_progress_flags`, `sync.py:340-345`) → Fehler;
     Diagnose nennt das Flag über `_handler_flag_name` (`sync.py:180-188`). Vollständige Menge:
     `--fill-defaults`, `--audit-config`, `--labels`, `--only-variables`,
     `--regenerate-managed-blocks`, `--check-managed-blocks`, `--cleanup-preview`,
     `--status-artifacts`, `--migrate-artifact-aliases`, `--context-report`,
     `--optimize-config`, `--apply-config-patch`, `--health`, `--doctor`, `--create-ext`,
     `--update-ext`, `--create-rule`, `--create-hook`, `--create-command`,
     `--create-pr-template`, `--pr-template-status`, `--pr-template-diff`, `--viz-only`,
     `--viz-cleanup`, `--deactivation-status`, `--deactivate-providers`,
     `--activate-providers`, `--backup`, `--restore`, `--list-backups`, `--delete-backup`,
     `--prune-backups`, `--prune-sync-backups`, `--validate`, `--validate-config-only`,
     `--validate-se`, `--validate-spec-plan`, `--check-commit-msg`, `--rehydrate`,
     `--checkpoint`, `--progress-report`, `--progress-update`, `--update-plan-ledger`.
  2. `--agent-status` zusammen mit einem **Early-/Global-Flag** oder Sync-/Ausgabe-Modifier,
     der nicht in `_MODE_HANDLERS` steht (Quellen: `_build_context` `cli_commands.py:845-951`,
     `main()` `sync.py:1530`, Parser `sync.py:634-1102`, Konfliktliste `sync.py:216-228`):
     `--clear-cache` (`cli_commands.py:845`, Parser `:976`), `--test-plugin` (`:851`, `:960`),
     `--update-models` (`:854`, `:1075`), `--adopt-upstream` (`:1080`, Variante von
     `--update-models`), `--render-standalone` (`:858`, `:962`), `--admin-only` (`:884`,
     `:1069`), `--admin` (`:1067`), `--add-skill` (`:920`, `:1091`), `--setup` (`:938`, `:809`),
     `--scan-staged` (`sync.py:1530`, `:1087`), `--hash-report` (`sync.py:759`), `--init`
     (`:640`), `--check` (`:814`), `--dry-run` (`:812`), `--json` (`:772`, eindeutige
     JSON-Ausgabe nur über `--format json`), `--fail-on-p0` (`:819`, Exit-Semantik gehört dem
     Sync), `--viz` (`:967`) und `--viz-mode` (`:969`, Sync-/Viz-Modifier). `--hash-report` wird
     zusätzlich durch `_validate_hash_report_flags` (`sync.py:237-245`) abgefangen, sobald
     `agent_status` in `_STDOUT_CLEAN_MODES` steht; `--strict`/`--strict-skips`/`--provider`/
     `--out` lehnt bereits `_validate_doctor_flags` (`sync.py:158-180`) ohne
     `--doctor`/`--validate` ab (Exit 2).
     **Kompatible Flags (erlaubt):** `--config`, `--no-local-config` (`cli_commands.py:984-985`,
     toggles nur den `.local`-Overlay-Read, weiterhin read-only), `--harness`
     (`cli_commands.py:1063-1071`, Write-Isolation-Guard bleibt aktiv; ungültiger Harness →
     Exit 1).
     **Inert ohne ihren Elternmodus (kein Fehler, wirkungslos):** `--write`, `--apply`,
     `--task`, `--open`, `--status`, `--plan`, `--plan-id`, `--session-id`, `--style`,
     `--percent`, `--step`, `--total`, `--unit`, `--title`, `--phase`, `--system-scope`,
     `--impact`, `--details`, `--artifact`, `--eta`, `--approved-by`, `--summary`,
     `--next-step`, `--description`, `--agent`, `--profile`, `--skill-name`, `--source`,
     `--role`, `--entry`, `--label`, `--backup-label`, `--restore-providers`, `--force`,
     `--force-user-files`, `--explain`, `--admin-port`; der jeweilige Elternmodus wird nach
     1./2. abgelehnt.
     - **Bereits durch bestehende Validatoren abgelehnt (Exit 2) — nicht inert:**
       `--include-semantic` ohne `--optimize-config` lehnt `_validate_optimize_flags`
       (`scripts/sync.py:281-282`) ab; `--accept`, `--accept-runtime` und `--preview` ohne
       `--apply-config-patch` lehnt `_validate_apply_flags` (`scripts/sync.py:310-317`) ab.
       Mit ihrem Elternmodus fallen sie zusätzlich unter Regel 1/2.
  3. Stray `--session`/`--all`/`--format`/`--detail` ohne `--agent-status` → Exit 2.
  4. `--session` + `--all` gemeinsam → Exit 2.
- Neuer Handler `_handle_agent_status(ctx) -> None`: setzt `ctx.read_only = True` und
  `ctx.mode = "agent-status"`, ruft `resolve_agent_status_config(ctx.config)` (Findings via
  `log.warning` auf stderr), gibt bei `enabled is False` nichts auf stdout aus und beendet mit
  `sys.exit(0)`, sonst
  `collect_status(ctx.project_root, ctx.config, session_id=..., scope="all" if --all else
  "current")`; fehlt die Config (`ctx.config == {}` und `ctx.config_path` existiert nicht),
  wird genau `SourceGap(source="config", kind="missing", message="no project config; using
  documented defaults")` an `snapshot.gaps` angehängt (M-2);
  `render_status(snapshot, format=flag or cfg.format, detail=flag or cfg.detail)` und
  `print(...)`. Kein Sync-Tail, kein Schreiben, keine Provider-Verzweigung.
- Registrierung in `_MODE_HANDLERS` (Lambda auf `args.agent_status`, Handler
  `_handle_agent_status`) und im Modus-Dispatch, sodass der Handler direkt `sys.exit(...)` setzt.
- **Exit-Codes (m-8):** `0` bei Erfolg **auch wenn Quellen fehlen oder leer sind**; `2` für
  argparse-/Modus-/Kombinations-/Validatorfehler (`parser.error`); `1` für einen unsicheren
  `--session`-Wert (`validate_session_id`-Verstoß wie `..`, `/`, `\`, absolut), für
  Config-Ladefehler (`load_effective_config`/`build_variables`, `cli_commands.py:986-995`,
  `:1001-1005`) und für Harness-Guard-Fehler (`cli_commands.py:1069-1071`) — jeweils mit
  Fehlermeldung auf stderr und ohne Traceback; `3` für fehlenden/uninitialisierten
  Framework-Checkout (`EXIT_FRAMEWORK_CHECKOUT_MISSING`, `scripts/sync.py:1542-1549`).
  `enabled: false` → keine Ausgabe (stdout leer), Exit 0; stderr darf Banner/Findings tragen.

### IC-4 — `commands/1-generic/status.md` (neu)

Frontmatter, konform zu `scripts/lib/consistency/commands.py:11-81`:

```yaml
---
description: Show the aggregated agent and task status snapshot (read-only)
allowed-tools: ["Bash", "Read", "Glob"]
argument-hint: "[--all | --session <id>] [--format table|list|compact|json] [--detail summary|normal|full]"
---
```

Body-Vertrag:

1. Enthält `$ARGUMENTS` (Pflicht, weil `argument-hint` `[` enthält) und reicht es an
   `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS` durch.
2. Prompt-only: kein `Agent` in `allowed-tools`, kein `requires_roles`, kein `Write`/`Edit`;
   keine Agent-Dispatch-Anweisung.
3. Read-only: verbietet ausdrücklich `git commit`, `git push`, `git branch`, Schreiben nach
   `.meta-viz/` und jede Dateiänderung; die einzige Wirkung ist die Ausgabe auf stdout.
4. Keine Pfad-Literale (`.agent-meta/`, `docs/specs/`, `docs/plans/`, `.tmp/`), keine
   Host-Pfade (`/home/`, `C:\`, `/Users/`), kein `***`, keine fremden Repo-Slugs, keine
   Provider-Namen.
5. Optionale Anreicherung nur read-only: `git status --porcelain`, `git log -1`, `gh pr list`
   (nur wenn vorhanden) — nicht verfügbar → als Lücke melden, nie schätzen. Der Command startet
   keine Aktion aus der Ausgabe.
6. Ist `agent_status.enabled: false` (keine Ausgabe), meldet der Command genau das und keine
   erfundenen Daten.

### IC-5 — `config/project-config.schema.json` (geändert): Block `agent_status`

Top-Level-Property `agent_status`, Objekt mit `additionalProperties: false`; **keine**
`default`-Keywords in verschachtelten Properties (Lektion aus `progress.display`,
`_load_schema_defaults` in `scripts/lib/config.py`, `--fill-defaults`-Byte-Identität).

```json
"agent_status": {
  "type": "object",
  "description": "Read-only agent status snapshot configuration (Issue #1720). Documented defaults are resolved fail-soft by scripts/lib/status_view.py resolve_agent_status_config(); no nested 'default' keyword so _load_schema_defaults() does not materialize the block into project.yaml (same rule as progress.display).",
  "properties": {
    "enabled": {"type": "boolean", "description": "Whether the status view renders (default true). Honoured by CLI and command, not by collect_status."},
    "cadence": {"type": "string", "enum": ["on_demand", "event", "interval"], "description": "Advisory update cadence (default on_demand). The library never polls or schedules."},
    "interval_seconds": {"type": "integer", "minimum": 0, "description": "Advisory interval in seconds for a caller (default 60); no timer exists in the framework."},
    "format": {"type": "string", "enum": ["table", "list", "compact"], "description": "Default output format (default table); CLI --format additionally accepts json."},
    "detail": {"type": "string", "enum": ["summary", "normal", "full"], "description": "Default detail level (default normal)."},
    "liveness": {
      "type": "object",
      "properties": {
        "enabled": {"type": "boolean", "description": "Whether liveness classification is shown (default true)."},
        "stall_after_minutes": {"type": ["integer", "null"], "minimum": 1, "description": "Optional global positive no-activity window override in minutes (default null: plan frontmatter task class / worker-liveness defaults; 0 is invalid, matching the resolver rule > 0)."}
      },
      "additionalProperties": false
    }
  },
  "additionalProperties": false
}
```

### IC-6 — Dokumentation und Doku-Konsistenz

| Datei | Änderung | Gate/Prüfung |
|---|---|---|
| `docs/api/slash-commands.md` | Zeile `/status` alphabetisch zwischen `/set-release-checklist` und `/test-orchestration` | Struktur-Test + alphabetische Liste |
| `docs/guides/features/commands.md` | Zeile `/project:status` im Block `## Verfügbare Framework-Commands` vor `---` | `tests/test_commands_docs_consistency.py` (Mengengleichheit) |
| `README.md` | Command-Zähler 26→27, `/status` in Aufzählung, Doku-Index-Link `docs/howto/agent-status.md` | Struktur-Test |
| `docs/api/cli-reference.md` | Abschnitt für `--agent-status` inkl. Flags, Exit-Codes, Read-only-Zusage, kompletter Provider-×-`commands`-Capability-Matrix (7× `true` / 3× `false`) und CLI-Fallback | Doku-Review |
| `docs/howto/agent-status.md` (neu) | Kurzanleitung: Aufruf `/status` und CLI-Fallback, Formate, Detailgrade, Config, Liveness-Grenzen (inkl. `dead`-Regel), `blocked_reason`, `unknown`-Bedeutung, explizite Provider-×-`commands`-Matrix (7× `true` / 3× `false`, Daten aus `config/provider-capabilities.yaml:485-1700`) | README-Link; `howto` ist `aggregate:task recipes` (`rules/1-generic/doc-index-freshness.md:22`); INDEX-Pflege **nur in der Implementierungs-Stage** (siehe unten) |
| `CHANGELOG.md` | Eintrag unter `[Unreleased]` | `crossrefs.changelog-missing-entry` (`scripts/consistency-check.py`) |
| `docs/INDEX.md` | **Zweistufig (m-2), nie gemischt:** **(a) Spec/Design/Plan-PR:** `specs` ist `indexed` (`doc-index-freshness.md:30`) — zwei neue Zeilen (Design + Spec) am Ende des 2026-12-Blocks nach `docs/INDEX.md:326`, Zähler `## specs (163)` → `(165)` (`INDEX.md:269`); `plans` ist ebenfalls `indexed` (`doc-index-freshness.md:24`) — landet der Plan im selben PR, eine neue Plan-Zeile in `## plans (153)` → `(154)` (`INDEX.md:89`), sonst erst im Plan-PR; `Stand`-Zeile (`INDEX.md:5`) per `python3 scripts/doc-index-check.py --fix` auf den tatsächlichen Baumstand. **(b) Implementierungs-PR:** erst wenn `docs/howto/agent-status.md` in diesem PR existiert, Howto-Aggregat `\| [howto/](howto/) \| 8 \|` → `9` (`INDEX.md:678`) und `Stand`-Zeile neu (`--fix`). Bearbeitung durch den Orchestrator nach dem jeweiligen Doku-Lauf (nicht durch Developer), danach `doc-index-check.py` Exit 0 | `python3 scripts/doc-index-check.py` Exit 0 |

### IC-7 — Tests und Rebaseline

Neue Tests (Fixture-basiert, kein `gh`/Netz, keine echten Subprozesse):

- `tests/test_status_view.py`: Aggregation aller Quellen, verschachtelte Worker, Plan-Ledger
  + offene Steps, Präzedenz + Deviation-Gap, Status-Normalisierung/Aliase/unbekannt, Mapping
  der Issue-Begriffe (`running|stalled|blocked|done|dead|unknown`) auf `(status, liveness)`
  gemäß autoritativer `classify_liveness`-Reihenfolge (inkl. `unknown` ≠ `not_applicable`,
  `dead` nur mit belegtem Signal/Deadline, abweichende Mapping-Tabelle geprüft),
  `blocked_reason`-Quellen (`status_summary`/`next_step`/`result`, `details`/`impact`) und
  `SourceGap(missing)` bei blockiertem Task ohne Grund, `role` regelbasiert `""`,
  `started_at` = Minimum der gültigen Zeitstempel der **eigenen** Zeilen-Records (keine
  session-weiten Events; sonst `None`), Zeitnormalisierung (Epoch-Float ↔ aware UTC,
  naive/unparsebare Zeiten ungültig), Liveness-Klassifikation inkl. `dead` über Hard-Deadline
  und `terminal_signaled` mit Fixture-Fällen für M-5 (`session_end` nach `running`;
  `agent_end` mit `error` nach `running`; `agent_end` mit `success`/leer → kein `dead` sondern
  Deviation-Gap; älteres Terminal-Signal vor neuerem `running`/`agent_start` → kein `dead`),
  Task-Klassen-Schwellen aus Plan-Frontmatter `klasse:`/`class:` (S/M/L/XL) plus Q5-Fallback
  und direkter `classify_liveness(threshold_minutes=..., dead_after_minutes=...)`-Unit-Test,
  Config-Resolver (Defaults, ungültige Werte, Findings), Formate/Detailgrade (Kopf enthält
  `Scope`/`Session` in allen Formaten), JSON-Schema der Ausgabe (inkl. `blocked_reason`),
  Read-only-Beweis (Baum-Digest und mtimes unverändert; kein direkter
  `write_atomic`/`mkdir`/`subprocess`-Import oder -Aufruf in `status_view.py`),
  fehlende/corrupte Quellen → Gaps statt Exception, keine Provider-Namen/Provider-Branches in
  `status_view.py`, Session-Kandidaten (Checkpoint-`updated_at`, `viz.list_sessions`, Legacy-
  `events.jsonl` → `session_id=None`; normalisierte UTC-Zeitvergleiche; fehlende/ungültige
  Zeitstempel deterministisch), `CheckpointPathError` → `SourceGap(unavailable)`, kein Kandidat
  → leere Ausgabe + Gaps, `config`-Missing-Gap.
- `tests/test_agent_status_cli.py`: Aufruf über `sync.py --agent-status` in `tmp_path`-Projekt
  mit Fixture-Stores; Exit 0 bei leeren/fehlenden Quellen; `--format`/`--detail`-Override;
  **Stdout-Purity (M-1):** stdout enthält nur die gerenderte Ausgabe; Config-Disable → stdout
  leer, Exit 0 (stderr darf Banner/Findings tragen); `--format json` → stdout ist ein einziges
  parsebares JSON-Objekt ohne Banner; **M-2:** ohne auflösbare Config kein Setup-Wizard
  (keine Prompt-/Wizard-Ausgabe, auch mit Pipe/nicht-TTY; keine Writes), Defaults + `SourceGap
  (source="config", kind="missing")`, Exit 0, deterministisch; `--session`/`--all`/Default-
  Scope; Exit 2 für **jede** Modus-Kombination aus IC-3 (parametrisiert über die vollständige
  Liste) und alle Early-/Global-/Modifier-Flags (`--clear-cache`, `--test-plugin`,
  `--update-models`, `--adopt-upstream`, `--render-standalone`, `--admin-only`, `--admin`,
  `--add-skill`, `--setup`, `--scan-staged`, `--hash-report`, `--init`, `--check`, `--dry-run`,
  `--json`, `--fail-on-p0`, `--viz`, `--viz-mode`, `--doctor`/`--health`), sowie ungültige
  Choices; `--config`/`--no-local-config`/`--harness` erlaubt (`--harness`-Guard-Fehler → Exit 1),
  die verbleibenden inerten Begleitflags (IC-3-Liste ohne `--include-semantic`, `--accept`,
  `--accept-runtime`, `--preview`) ohne Fehler, und die vier bestehend-validierten Flags
  (`--include-semantic`, `--accept`, `--accept-runtime`, `--preview`) ohne Elternmodus → Exit 2;
  Validator läuft vor `--scan-staged`/`_build_context`; Exit 1
  für unsicheren Session-Wert und Config-Ladefehler; Exit 3 bei fehlendem Framework-Checkout;
  **M1-Read-only-Beweis in einem Self-Host-Fixture (`agent_meta_root == cwd`) mit abweichendem
  Schema-Enum**: keine Schema-Datei geschrieben, kein Auto-Detect-Banner auf stdout (nur ggf.
  stderr), `--format json` liefert ein einziges parsebares JSON-Objekt auf stdout; keine
  Provider-Namen im Handler.
- `tests/test_status_command.py`: Frontmatter/Struktur analog `tests/test_handoff_command.py`
  (Beschreibung, `allowed-tools`-Liste, `argument-hint`, `$ARGUMENTS`, kein `Agent`, kein
  `requires_roles`, Read-only-Verbot, keine Pfad-Literale/Host-Pfade/Marker, CLI-Aufruf mit
  `{{AGENT_META_REL_PATH}}`), Doku-Zeilen in `slash-commands.md` und `commands.md`, README-
  Zähler/Aufzählung, CHANGELOG-Eintrag, Howto-Link, Provider-Parität (7 Command-Renders,
  Codex/KimiCode/Hermes ohne Command; Capability-Flag statt Name) und explizite Provider-×-
  `commands`-Matrix in Howto + `docs/api/cli-reference.md`.
- Bestehende Tests bleiben grün: `test_commands_docs_consistency.py`,
  `test_template_line_duplication.py`, `test_commands_check.py`-Familie (falls vorhanden),
  `test_ac01_render_identity.py`, `test_opencode_v2_surface.py`,
  `test_rebaseline_helper.py`, Schema-/Config-Tests.

Rebaseline (neuer Command rendert in 7 Provider-Ablagen; 3 Managed-Index-Namen; 7
`generated-file-hashes.json`-Keys; `commands/` ist nicht in `CLASS_ALLOWLIST` und
`derive_expected_stems` mappt es nicht):

```
# Lauf 1: NUR commands/1-generic/status.md im Baum (keine Doku, kein CHANGELOG)
python3 scripts/rebaseline.py --dry-run \
  --expect 'commands/1-generic/status.md' \
  --expect-key '*commands/status.*' \
  --expect-key '*prompts/status.*' \
  --expect-key '*/commands/.agent-meta-managed' \
  --expect-key '*/prompts/.agent-meta-managed' \
  --expect-key '*/prompts/.agent-meta-commands-managed' \
  --expect-key '*/.meta-config/generated-file-hashes.json'
# danach derselbe Aufruf ohne --dry-run, plus --reason "#1720 add /status command"
# Lauf 2: Doku + CHANGELOG danach (nicht über --expect freischalten)
```

Erwartete Wirkung: 21 geänderte Keys (7 neue Renders, 7 Managed-Indizes in drei Namensformen,
7 `generated-file-hashes.json`); `tests/fixtures/ac01-baseline/hashes.json` und der
`ac01-baseline`-Digest in `tests/test_opencode_v2_surface.py` ändern sich; **keine**
Agent-Renders, keine Golden-Änderungen. Weil `--check-only` für die
`generated-file-hashes.json`-Keys blind ist (#1475), ist der Beweis zusätzlich die
`--json`-Ausgabe des Write-Laufs. Genau eine neue Zeile in `.meta-config/rebaseline-log.jsonl`
mit `"reason"` = `#1720 …`.

## Datenfluss

```
Aufruf:  /status [args]  ──►  python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS
         oder   sync.py --agent-status [--session ID | --all] [--format …] [--detail …]
                              │
                              ▼
        resolve_agent_status_config(config)  ── Findings ──► SyncLog.warning (nie fatal)
                              │  (Defaults: enabled=true, on_demand, 60s, table, normal)
                              ▼
        Session-Kandidaten: CheckpointStore.list_sessions (updated_at) ∪
          viz.list_sessions (events-*.jsonl) ∪ Legacy-events.jsonl (session_id=None)
          → normalisiert aware UTC, max ts (current; ungültige ts ranken zuletzt)
          CheckpointPathError → SourceGap(unavailable); kein Kandidat → leer + Gaps
          M-2: allow_setup=False → kein Setup-Wizard; Config fehlt → Defaults + config-Gap
                              ▼
        collect_status(project_root, config, session_id, scope, now)   [read-only, fail-soft]
          ├─ checkpoint  (.meta-viz/checkpoints via CheckpointStore.from_config)   [Präzedenz 1]
          ├─ ledger      (Plan-Ledger via parse_task_ledgers + TASK_HEADER_RE        [Präzedenz 2]
          │               + Plan-Frontmatter klasse/class für Schwellen)
          ├─ progress    (.meta-viz/progress/runs/*.json via progress.read_progress)[Präzedenz 3]
          ├─ handoff     (lib.recovery read-only Resume-Kontext)                   [Präzedenz 4]
          └─ viz         (.meta-viz/events*.jsonl inkl. events.jsonl via viz.read_events) [Präzedenz 5]
                              │
                              ├─ Merge: höchste Präzedenz gewinnt pro Feld
                              │    Widerspruch niedrigerer Quelle → SourceGap(deviation)
                              │    Issue-Begriffe → Eingaben für classify_liveness (Tabelle)
                              ├─ Fehlende/corrupte Quelle → SourceGap(missing|unavailable)
                              ├─ blocked + kein Grund → blocked_reason="" + SourceGap(missing)
                              ├─ role regelbasiert ""; started_at = min(eigene Row-Records, UTC)
                              ├─ Liveness: classify_liveness(status, last_activity, now,
                              │             threshold/dead_after_minutes aus Plan-Klasse
                              │             oder stall_after_minutes, terminal_signaled)
                              │    unknown-Status → unknown; kein Signal → unknown;
                              │    nie alive ohne Aktivitäts-Timestamp;
                              │    Hard-Deadline überschritten oder belegtes Terminal-Signal → dead
                              └─ Zähler: tasks_done/total, steps_done/total, plan_ref, next_task
                              ▼
        StatusSnapshot(rows, sources, gaps, counters, generated_at)
                              │
                              ▼
        render_status(snapshot, format, detail)  ── pure, keine Seiteneffekte
          ├─ table   → Kopf + Plan/Zähler + Agent|Task|Status|Liveness|Last activity|Result + Sources + Gaps
          ├─ list    → Kopf + Plan/Zähler + Bullet-Gruppen + Sources + Gaps
          ├─ compact → Kurz-Kopf + Zeile pro Agent + Sources + Gaps (kurz)
          └─ json    → {"generated_at", "scope", "session_id", "plan_ref", "next_task",
                        "tasks": {"done","total"}, "steps": {"done","total"},
                        "rows": [..., "blocked_reason", ...], "sources": {...}, "gaps": [...]}
                              │
                              ▼
        stdout (nur Render-Ausgabe bzw. leer bei disabled; JSON pure; nichts geschrieben)
          stderr (darf Dry-Run-/Auto-Detect-Banner und Config-Findings tragen)
          Exit 0 auch bei fehlenden Quellen / fehlender Config (Defaults + config-Gap)

Optionaler Command-Zusatz (nur Prompt, read-only): git status/log, gh pr/issue list
  → nicht verfügbar = Gap; keine Aktion aus der Ausgabe; kein .meta-viz-Write.
```

Hinweis proaktive Aktualisierung: Die Bibliothek/CLI rendert nur; sie sendet nichts. Der
Event-Pfad (`cadence: event`) kann denselben Renderer am bestehenden Orchestrator-Vertrag
(Batch-Mitglieds-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`) nutzen, siehe Q2.

## Acceptance Criteria (nummeriert, testbar)

1. **AC-STATUS-1 (IC-1/IC-2):** `scripts/lib/status_view.py` existiert, exportiert
   `FORMATS`, `CONFIG_FORMATS`, `DETAILS`, `CADENCES`, `LIVENESS_STATES`, `SOURCES`, `GAP_KINDS`,
   `SourceGap`, `AgentStatusRow`, `StatusSnapshot`, `AgentStatusConfig`,
   `resolve_agent_status_config`, `normalize_agent_status`, `classify_liveness`,
   `collect_status`, `render_status` mit den Signaturen aus IC-1/IC-2 und importiert ohne
   optionale Dependencies.
2. **AC-STATUS-2 (IC-2):** Ein Fixture-Projekt mit Checkpoint-, Progress-, Plan-Ledger-,
   Handoff- und Viz-Daten liefert in `collect_status` Zeilen aus **allen** Quellen; `sources`
   enthält alle fünf Quellen mit `ok|empty|unavailable`; der Aufruf wirft nicht.
3. **AC-STATUS-3 (IC-2):** Mehrere Agenten/Worker derselben Session (inkl. verschachtelter
   Subagenten aus Checkpoints/Progress-Events) erscheinen als getrennte `AgentStatusRow`s mit
   `agent`, `task`, `status`, `liveness`, `last_activity`, `result`; fehlt jeglicher Agent-
   Eintrag, entsteht eine Lücke statt einer erfundenen Zeile. `role` ist regelbasiert immer
   `""` (keine Quelle führt ein Rollenfeld; keine Erfindung aus Agent/Template/Provider);
   Zeilen-Identität ist `task_ref`, ersatzweise `(session_id, agent, task_id,
   task_description)` (`checkpoint.py:292-307`); `started_at` ist das Minimum der gültigen
   (normalisierten aware-UTC) Zeitstempel der **eigenen** Zeilen-Records (Checkpoint/Progress/
   zeilengebundene Viz-Events; keine session-weiten Events) als ISO-8601 UTC oder `None`, wenn
   keiner existiert (nicht aus Session-`updated_at`/`created_at` abgeleitet); naive/unparsebare
   Zeitstempel zählen nicht; `blocked_reason` ist bei `status="blocked"` gesetzt und sonst `""`.
4. **AC-STATUS-4 (IC-2):** Bei vorhandenem Plan-Ledger werden `plan_ref`, `next_task`,
   `tasks_done/tasks_total` und `steps_done/steps_total` aus `parse_task_ledgers` +
   `TASK_HEADER_RE` befüllt; offene Tasks/Steps sind korrekt gezählt; fehlt der Plan, entsteht
   `SourceGap(source="ledger", kind="missing")` und die Zähler bleiben `0`.
5. **AC-STATUS-5 (IC-2):** Präzedenz Checkpoint > Ledger > Progress > Handoff > Viz gilt pro
   Feld: ein niedrigerer Wert überschreibt nie einen höheren; eine Abweichung erzeugt einen
   `SourceGap(kind="deviation")` und ist bei `detail="full"` mit Quellwerten sichtbar.
6. **AC-STATUS-6 (IC-2):** `normalize_agent_status` akzeptiert genau
   `pending|running|blocked|done|failed`, mappt `in_progress→running`, `completed→done`,
   `timeout→failed` (aus `lib.progress.STATUS_ALIASES`) und liefert für jeden anderen Wert
   `None`; eine solche Zeile zeigt einen leeren Status und einen Gap-Eintrag, nie still
   `running`. Das Issue-Vokabular `running|stalled|blocked|done|dead|unknown` wird gemäß der
   autoritativen `classify_liveness`-Reihenfolge (IC-2) und der Darstellungs-Tabelle abgebildet
   (`stalled` → `status="running"`, `liveness` nur `suspect_stalled`, wenn die Regeln es
   ergeben; `dead` → `liveness="dead"` nur mit belegtem Terminal-Signal oder Hard-Deadline,
   sonst Regel-Ergebnis + `SourceGap(deviation)`; `blocked` → `status="blocked"` plus
   `blocked_reason`; `unknown` → `liveness="unknown"` bei leerem/unbekanntem Status, bei
   terminalem Quellstatus `not_applicable`); ein blockierter Task ohne Grund hat
   `blocked_reason=""` und genau einen `SourceGap(kind="missing")`; das Issue-Wort `dead`
   erzeugt nie eine Aktion.
7. **AC-STATUS-7 (IC-2):** `classify_liveness` liefert nur Werte aus `LIVENESS_STATES`
   (`alive|suspect_stalled|dead|unknown|not_applicable`) in der Reihenfolge aus IC-2:
   `liveness_enabled=False` oder `pending|blocked|done|failed` → `not_applicable`; leerer/
   unbekannter Status → `unknown` (nicht `not_applicable`); `running` mit `terminal_signaled
   =True` → `dead`; `running` ohne gültigen `last_activity` oder mit ungültiger Schwelle →
   `unknown`; `running` jenseits `dead_after_minutes` → `dead`; `running` darüber →
   `suspect_stalled`; innerhalb → `alive`; unparsebare/naive (nicht TZ-aware) Zeiten werden
   nicht als aktuell gewertet (`unknown`); `alive` nie ohne Aktivitäts-Timestamp; `dead` löst
   keine Aktion aus. Terminal-Signal-Fixtures (M-5): `agent_end` mit `status="error"` neuer als
   der `running`-Record → `dead`; `agent_end` mit `status="success"`/leer/`done`/`completed` →
   **kein** `dead` (bei Statuskonflikt `SourceGap(deviation)`); älteres `agent_end` vor neuerem
   `agent_start`/`running` → kein `dead`; `session_end` neuer als `running` → `dead` für
   laufende Zeilen derselben Session.
8. **AC-STATUS-8 (IC-2, M-4):** Liveness-Schwellen nutzen die Task-Klassen-Defaults aus
   `rules/1-generic/worker-liveness.md:18-22` (S 10/15, M 20/30, L/XL 60/90 min für
   No-activity/Hard-Deadline), aufgelöst aus dem Plan-Frontmatter der Zeile
   (`_PLAN_CLASS_RE` über `klasse:`/`class:`, Präzedenz
   `docs/plans/2026-12-06-handoff-command-plan.md:8`, `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9`);
   `collect_status` nimmt keinen `task_class`-Parameter; fehlt die Klasse/der Plan oder ist sie
   unbekannt, gilt der Q5-Default (Empfehlung 10/15). Ein gesetztes
   `agent_status.liveness.stall_after_minutes` überschreibt das weiche No-activity-Fenster
   global (Hard-Deadline bleibt Klassen-Default, sofern nicht `dead_after_minutes` übergeben
   wird). Die Klassen-Tabelle (S/M/L/XL) ist direkt über
   `classify_liveness(threshold_minutes=…, dead_after_minutes=…)` unit-testbar; zusätzlich
   testet ein Fixture-Plan mit `klasse: M` die Auflösung in `collect_status`.
9. **AC-STATUS-9 (IC-2):** `render_status` unterstützt `table`, `list`, `compact`, `json`
   und `summary`, `normal`, `full`: der Kopf **jedes** Formats enthält `Scope`,
   `Session`/`session_id` (`none` bei Legacy/ohne Session) und `generated_at`; `table` enthält
   die Spalten `Agent|Task|Status|Liveness|Last activity|Result` (mit `blocked_reason` in
   `Result`, wenn gesetzt); `list`/`compact` enthalten dieselben Kernfelder kompakt; `json` ist
   gültiges JSON mit den Schlüsseln aus dem Datenfluss inkl. `blocked_reason` je Row; alle
   Formate enthalten Task-Zustand, Plan-Ref/`next_task`, Zähler, `Sources` und `Gaps`;
   `summary`/`normal`/`full` unterscheiden sich wie in IC-2 beschrieben (full zusätzlich
   `role`, `task_ref`, `started_at`, `source`, `blocked_reason`); unbekanntes
   `format`/`detail` degradiert ohne Exception.
10. **AC-STATUS-10 (IC-2):** Fehlende, leere oder corrupte Quellen (kaputte JSON-Datei,
    unlesbares Verzeichnis, fehlender Plan, fehlende Viz-Events) erzeugen `SourceGap`s mit
    Quelle, Art und Text; `collect_status` und `render_status` werfen nicht; nirgends wird
    ein fehlender Wert geschätzt oder mit `alive`/erfundenen Zahlen gefüllt.
11. **AC-STATUS-11 (IC-2):** Read-only-Beweis: nach `collect_status` und `render_status` sind
    Dateibaum-Digest, Dateiliste und mtimes unter `project_root` (inkl. `.meta-viz/`)
    unverändert; ein Test stellt sicher, dass `status_view.py` **direkt** weder Schreib- noch
    Lock-/Subprocess-APIs importiert oder aufruft (AST-/Import-Prüfung nur für
    `status_view.py`; der transitive `write_atomic`-Import in `lib.progress`,
    `scripts/lib/progress.py:28`, ist zulässig und kein Verstoß; `read_progress` wird als
    Read-API importiert, ein eigener Progress-Pfad-Resolver existiert nicht im Modul).
12. **AC-STATUS-12 (IC-2):** `resolve_agent_status_config` liefert ohne Config die Defaults
    `enabled=True`, `cadence="on_demand"`, `interval_seconds=60`, `format="table"`,
    `detail="normal"`, `liveness_enabled=True`, `stall_after_minutes=None`, `findings=()`;
    ungültige Werte (falscher Typ, unbekanntes Enum, negativ, `bool` statt `int`, Nicht-
    Mapping-Block, `format="json"` in der Config) fallen auf Defaults zurück und erzeugen
    Findings im Format `agent_status.<key>: …; using <default>`; der Resolver wirft nie.
13. **AC-STATUS-13 (IC-5):** `config/project-config.schema.json` enthält den Top-Level-Block
    `agent_status` mit `additionalProperties: false` auf oberster Ebene und im
    `liveness`-Unterblock, den Enums `cadence`/`format`/`detail`, `interval_seconds.minimum=0`,
    `stall_after_minutes` nullable mit `minimum: 1` (m-5; `0` ist ungültig und wird im
    Schema-Test als ungültige Config geprüft); Tests prüfen Schema-Validierung gültiger/
    ungültiger Beispiel-Configs (inkl. `stall_after_minutes: 0` → Schema-Fehler und
    Resolver-Finding) und dass `_load_schema_defaults` den Block nicht materialisiert
    (`--fill-defaults`-Byte-Identität bleibt grün, keine `default`-Keywords im Block).
14. **AC-STATUS-14 (IC-3, M-1/M-2):** `sync.py --agent-status` ist read-only: `ctx.read_only=
    True`, kein Sync-Tail, keine Dateiänderung; Exit 0 auch bei fehlenden/leeren Quellen;
    Ausgabe entspricht `render_status` mit CLI-Override `--format`/`--detail` vor Config;
    `agent_status.enabled: false` → stdout leer, Exit 0 (stderr darf Banner/Findings tragen);
    Findings der Config-Normalisierung erscheinen als Warnungen auf stderr. **Stdout-Purity:**
    stdout enthält nur die gerenderte Ausgabe (`table`/`list`/`compact`) oder ist leer; bei
    `--format json` ist stdout ein einziges gültiges JSON-Objekt ohne Banner; stderr darf
    Dry-Run-/Auto-Detect-Banner (`cli_commands.py:908-909`, `:959`) und Findings tragen und ist
    kein Fehlerindikator. **M1:** `agent_status` steht in `_STDOUT_CLEAN_MODES`
    (`sync.py:1473-1475`), sodass `_build_context` mit `dry_run=True` + `redirect_stdout(stderr)`
    läuft (`sync.py:1567-1577`): `update_roles_enum`/`update_providers_enum` werden zwar
    aufgerufen, schreiben aber nur bei `dry_run=False` (`schema.py:102-113`, `:201-212`) — im
    Self-Host-Repo (`agent_meta_root == cwd`) bleiben `config/project-config.schema.json` und
    deren Enums unverändert, das Auto-Detect-Banner (`cli_commands.py:959`) erscheint nicht auf
    stdout. **M-2:** ohne auflösbare Config läuft **kein** Setup-Wizard (keine Prompts, keine
    Wizard-Ausgabe, keine Writes, keine TTY-Abhängigkeit); stattdessen dokumentierte Defaults +
    `SourceGap(source="config", kind="missing")`, Exit 0.
15. **AC-STATUS-15 (IC-3, m-1):** Modus-Exklusivität und Fehlerpfade:
    `_validate_agent_status_flags` wird in `main()` (`sync.py:1517-1524`) vor `--scan-staged`
    und vor `_build_context` registriert. `--agent-status` mit **irgendeinem**
    `_MODE_HANDLERS`-Prädikat (vollständige Liste in IC-3: `--fill-defaults`, `--audit-config`,
    `--labels`, `--only-variables`, `--regenerate-managed-blocks`, `--check-managed-blocks`,
    `--cleanup-preview`, `--status-artifacts`, `--migrate-artifact-aliases`, `--context-report`,
    `--optimize-config`, `--apply-config-patch`, `--health`, `--doctor`, `--create-ext`,
    `--update-ext`, `--create-rule`, `--create-hook`, `--create-command`,
    `--create-pr-template`, `--pr-template-status`, `--pr-template-diff`, `--viz-only`,
    `--viz-cleanup`, `--deactivation-status`, `--deactivate-providers`,
    `--activate-providers`, `--backup`, `--restore`, `--list-backups`, `--delete-backup`,
    `--prune-backups`, `--prune-sync-backups`, `--validate`, `--validate-config-only`,
    `--validate-se`, `--validate-spec-plan`, `--check-commit-msg`, `--rehydrate`,
    `--checkpoint`, `--progress-report`, `--progress-update`, `--update-plan-ledger`) oder mit
    einem Early-/Global-/Modifier-Flag (`--clear-cache`, `--test-plugin`, `--update-models`,
    `--adopt-upstream`, `--render-standalone`, `--admin-only`, `--admin`, `--add-skill`,
    `--setup`, `--scan-staged`, `--hash-report`, `--init`, `--check`, `--dry-run`, `--json`,
    `--fail-on-p0`, `--viz`, `--viz-mode`) → Exit 2; die vier Begleitflags `--include-semantic`,
    `--accept`, `--accept-runtime`, `--preview` lehnen bereits `_validate_optimize_flags`
    (`sync.py:281-282`) bzw. `_validate_apply_flags` (`sync.py:310-317`) ohne ihren Elternmodus
    ab (Exit 2); `--config`, `--no-local-config` und
    `--harness` sind erlaubt (`--harness`-Guard-Fehler → Exit 1), die verbleibenden in IC-3
    gelisteten Begleitflags sind ohne Elternmodus inert (kein Fehler); stray
    `--session`/`--all`/`--format`/`--detail` ohne `--agent-status` → Exit 2; `--session` +
    `--all` → Exit 2; ungültige `--format`/`--detail`-Choice → Exit 2; unsicherer
    `--session`-Wert (`..`, `/`, `\`, absolut) → Exit 1 mit Meldung auf stderr, ohne Traceback
    und ohne Dateizugriff außerhalb der Stores; Config-Ladefehler (`cli_commands.py:986-995`,
    `:1001-1005`) und Harness-Guard-Fehler (`:1069-1071`) → Exit 1; fehlender
    Framework-Checkout (`sync.py:1542-1549`) → Exit 3; parametrisierte Tests decken die
    komplette Flag-Liste ab und prüfen, dass der Validator vor dem `--scan-staged`-Early-Exit
    greift.
16. **AC-STATUS-16 (IC-3, m-7/m-11):** Session-Scoping nach der m3/m-11-Regel: Kandidaten sind
    Checkpoint-Session-Dateien (`CheckpointStore.list_sessions`, Zeitstempel `updated_at`
    bzw. `created_at`), `viz.list_sessions` (`events-*.jsonl`, jüngstes gültiges `ts`) und das
    Legacy-Log `.meta-viz/events.jsonl` (Kandidat mit `session_id=None`); alle Zeitstempel
    werden als aware UTC normalisiert und verglichen, fehlende/ungültige Zeitstempel ranken
    deterministisch zuletzt; ohne Flags (`scope="current"`) wird der Kandidat mit dem größten
    Zeitstempel gelesen (Tie-Break Checkpoint vor Viz, dann lexikographisch größere Session-ID),
    gewinnt das Legacy-Log, ist `Snapshot.session_id=None`; `--session ID` liest nur diese,
    `--all` aggregiert alle; `CheckpointPathError` wird zu `SourceGap(source="checkpoint",
    kind="unavailable")` ohne Abbruch; existiert kein Kandidat, ist die Ausgabe leer mit
    `SourceGap`-Einträgen und Exit 0; alle Formate nennen `Scope` und `Session` im Kopf
    (`none` ohne Session).
17. **AC-STATUS-17 (IC-4):** `commands/1-generic/status.md` existiert und besteht
    `check_command_frontmatter` ohne Finding: `description` ist nicht leer,
    `allowed-tools` ist die Liste `["Bash","Read","Glob"]` (kein `Write`, kein `Agent`),
    `argument-hint` vorhanden, Body enthält `$ARGUMENTS`, kein `requires_roles`.
18. **AC-STATUS-18 (IC-4):** Der Command-Body ist prompt-only und read-only: ruft
    `python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status $ARGUMENTS` auf; verbietet
    `git commit`, `git push`, `git branch`, Schreiben nach `.meta-viz/` und jede Dateiänderung;
    enthält keine Pfad-Literale (`.agent-meta/`, `docs/specs/`, `docs/plans/`, `.tmp/`), keine
    Host-Pfade (`/home/`, `C:\`, `/Users/`), keinen `***`-Marker, keinen fremden Repo-Slug und
    keinen Provider-Namen; startet keine Aktion aus der Ausgabe.
19. **AC-STATUS-19 (IC-4/IC-6):** Provider-Parität und Capability-Matrix: das Command rendert
    über das `commands`-Capability-Flag für genau die sieben Provider mit `commands: true`
    (Claude `config/provider-capabilities.yaml:510`, Opencode `:639`, Gemini `:780`, Continue
    `:945`, Copilot `:1057`, Mammouth `:1177`, ZCode `:1436`); Codex (`:1311`), KimiCode
    (`:1556`) und Hermes (`:1700`) mit `commands: false` erhalten keinen Command;
    `docs/howto/agent-status.md` und `docs/api/cli-reference.md` enthalten die **explizite
    Provider-×-`commands`-Matrix** (alle 10 Provider, Flag-Wert, Command vs. CLI-Fallback) und
    dokumentieren den CLI-Fallback `python3 {{AGENT_META_REL_PATH}}scripts/sync.py
    --agent-status` für Provider ohne Command; die Matrix ist aus der YAML-Datei abgeleitet
    (kein Provider-Name im Code/Command).
20. **AC-STATUS-20 (IC-6, m-2):** Doku-Konsistenz, **zweistufig**: **(a) Spec/Design/Plan-PR:**
    `/status` steht alphabetisch in `docs/api/slash-commands.md`; die Guide-Tabelle in
    `docs/guides/features/commands.md` enthält `/project:status` und
    `tests/test_commands_docs_consistency.py` ist grün; `README.md` nennt 27 Commands, listet
    `/status` und verlinkt das Howto; `CHANGELOG.md` hat einen `[Unreleased]`-Eintrag;
    `docs/INDEX.md` enthält die zwei neuen Spec-Zeilen unter `specs` (nach
    `docs/INDEX.md:326`) mit `## specs (163)` → `(165)` (`INDEX.md:269`), ggf. die Plan-Zeile
    unter `plans` (`## plans (153)` → `(154)`, `INDEX.md:89`, nur wenn der Plan im selben PR
    liegt) und die per `doc-index-check.py --fix` neu berechnete `Stand`-Zeile (`INDEX.md:5`).
    **(b) Implementierungs-PR:** erst wenn `docs/howto/agent-status.md` in diesem PR existiert,
    Howto-Aggregat `| [howto/](howto/) | 8 |` → `9` (`INDEX.md:678`, `howto` =
    `aggregate:task recipes`) und `Stand`-Zeile neu; die Stufen werden nicht gemischt.
    `python3 scripts/doc-index-check.py` endet je PR mit Exit 0; die INDEX-Bearbeitung erfolgt
    durch den Orchestrator nach dem jeweiligen Doku-Lauf (IC-6).
21. **AC-STATUS-21 (IC-7):** Die neuen Tests `tests/test_status_view.py`,
    `tests/test_agent_status_cli.py`, `tests/test_status_command.py` laufen ohne `gh`, ohne
    Netz und ohne echte Provider-/Subprozess-Aufrufe (Fixture-basiert); sie decken
    AC-STATUS-1 bis AC-STATUS-20 ab und enthalten zusätzlich den AC-STATUS-25-Timer-/No-Loop-
    Test. AC-STATUS-22 wird über die Rebaseline-Läufe/Artefakte belegt, AC-STATUS-23/24 über
    Grep-/AST-Guards in den Tests, AC-STATUS-25 zusätzlich über die Q2-Doku/Test-Pflicht, und
    AC-STATUS-26 ist das Prozess-Gate (kein Test); bestehende Tests bleiben grün.
22. **AC-STATUS-22 (IC-7):** Rebaseline ist in der Reihenfolge aus IC-7 durchgeführt und
    belegt: Lauf 1 mit engem `--expect` (nur `commands/1-generic/status.md`) und den
    `--expect-key`-Globs für 3 Index-Namensformen + `generated-file-hashes.json`, Lauf 2
    (Doku/CHANGELOG) danach; `rebaseline.py --check-only` → Exit 0 **und** der Write-Lauf
    (`--json`) weist genau 21 geänderte Keys aus (7 Renders, 7 Indizes, 7
    `generated-file-hashes.json`); `tests/fixtures/ac01-baseline/hashes.json` und der
    `ac01-baseline`-Digest ändern sich nur wie beschrieben; keine Agent-Renders/Goldens;
    genau eine neue Zeile in `.meta-config/rebaseline-log.jsonl` mit `"reason"` = `#1720 …`.
23. **AC-STATUS-23 (Provider-Agnostik):** In `scripts/lib/status_view.py`, im
    `--agent-status`-Handler von `scripts/sync.py` und in `commands/1-generic/status.md`
    kommen keine Provider-Namen und keine `if provider == …`-Verzweigungen vor; Command-
    Rendering hängt ausschließlich am Capability-Flag `commands`.
24. **AC-STATUS-24 (Scope-Grenze):** Kein #1672-Verhalten: kein `SendMessage`/`TaskStop`/
    `send_input`/`close_agent`, kein Interrupt, kein Rescue, kein Daemon/Poller/Timer, kein
    neuer Agent/noch keine Rolle, kein `requires_roles`; `collect_status` ist als
    wiederverwendbare Collector-Schnittstelle ohne Aktionsmethoden nutzbar; ein Test/Grep-Guard
    sichert das Fehlen dieser Aktionen in `status_view.py`.
25. **AC-STATUS-25 (Proaktivität ehrlich, bedingt durch Q2, m-12):** `cadence`/`interval_seconds`
    werden nur normalisiert/konsumiert; die Bibliothek pollt/schedelt nicht (Test: kein
    Timer-Thread/Loop, keine Writes). Diese AC ist **an die Q2-Entscheidung gekoppelt** und
    darf vor Q2 nicht als erfüllt/abgenommen gelten: bei Option A ist nur die Aufruf-/
    Renderer-Nutzung (`--agent-status --format compact` am BARRIER) dokumentiert und getestet,
    **ohne** Änderung an `snippets/orchestrator/status-table.md` oder Orchestrator-Templates;
    eine Template-Änderung wäre ein neuer Scope und müsste Scope/Rebaseline (21 Keys) explizit
    revidieren; bei Option B/C die Abweichung in Doku/Spec festgehalten und an #1672 verwiesen;
    ohne Q2-Entscheidung keine Freigabe.
26. **AC-STATUS-26 (Gate):** Diese Spec bleibt bis zur Nutzer-Freigabe im Status
    `Entwurf (2026-12-30)`; kein Plan und keine Implementierung entstehen vor
    `Status: APPROVED`, Entscheidung von **Q1–Q9** und explizit von **Q2** (Q2 ist
    Freigabebedingung gemäß Kopf/Freigabe-Abschnitt; AC-STATUS-25 hängt an Q2). Die Spec
    enthält alle Pflichtsektionen, einen gültigen `spec-id`-Anker und keine unaufgelösten
    Platzhalter.

## Offene Fragen

**Entscheidungsfragen (einzeln vor der Freigabe zu entscheiden; der Entwurf setzt
Empfehlungen, keine bindenden Beschlüsse):**

**Q1 — Träger der Funktion: dedizierter Agent, Orchestrator-Duty oder geteilte Bibliothek +
CLI + Command?**
- Option A — eigener Status-Agent: eigene Tool-Rechte, isolierter Kontext; **Trade-off:**
  neues Agent-Template (Rebaseline aller Provider-Renders), Rekursionsproblem (wer beobachtet
  den Beobachter), in der Issue-Session hätte er dieselbe Shell-/Permission-Grenze.
- Option B — Orchestrator-Pflicht: kennt Dispatchs; **Trade-off:** Orchestrator hatte im
  Issue-Fall keine Shell, Kontextkosten, nicht deterministisch testbar, kein Command für andere
  Provider/Phasen.
- Option C — geteilte read-only Bibliothek + CLI + dünner Command: **Empfohlen** —
  deterministisch, provider-agnostisch, kein Rekursionsproblem, für #1672 wiederverwendbar;
  **Trade-off:** proaktiver Push bleibt separat zu entscheiden (Q2).

**Q2 — Wie wird die Issue-AK „mindestens ein proaktives Update erreicht die Main Chat ohne
Nachfrage“ ehrlich erfüllt?** *(Bindende Freigabebedingung: muss vor `Status: APPROVED`
entschieden sein; AC-STATUS-25 ist an diese Entscheidung gekoppelt.)*
- Option A — Event-Kadenz über den bestehenden Orchestrator-Vertrag
  (Status-Tabelle bei Batch-Mitglieds-Abschluss/BARRIER, `snippets/orchestrator/status-table.md`)
  mit demselben Renderer/kompaktformat; **Empfohlen (m-12):** es wird **nur** die Call-/
  Renderer-Nutzung (`--agent-status --format compact`) dokumentiert und getestet; **keine**
  Änderung an `snippets/orchestrator/status-table.md` oder Orchestrator-Templates (eine
  Template-Änderung wäre neuer Scope und müsste Scope/Rebaseline mit 21 Keys explizit
  revidieren); kein Daemon, kein neues Agent-Rendering; **Trade-off:** setzt beim Orchestrator
  einen read-only Pfad voraus; wo er fehlt, bleibt der manuelle Aufruf/Fallback.
- Option B — nur On-demand (`/status`, CLI), proaktive AK als offen an #1672 (dortige
  Session-/Worker-Kontrolle) verweisen; **Trade-off:** Issue-AK formal nicht erfüllt, dafür
  null Risiko für Prompt-/Rebaseline-Drift.
- Option C — Provider-Hook/Timer/Capability-Pfad für echten Push; **Trade-off:** größter
  Scope, Provider-Parität schwer, Nahe an Daemon/Poller, nicht Teil dieses Entwurfs.

**Q3 — Config-Ort und Form des Blocks?**
- Option A — Top-Level `agent_status` (wie im Issue-Sketch) mit verschachteltem `liveness`:
  **Empfohlen** — eindeutig, erweiterbar, keine Vermischung mit `progress`;
  **Trade-off:** eine weitere Top-Level-Sektion im Schema.
- Option B — `progress.agent-status` unter dem bestehenden `progress`-Block: **Trade-off:**
  koppelt Lifecycle an Progress-Store und vergrößert die `progress`-Schemafläche.
- Option C — eigene Config-Datei: **Trade-off:** neuer Dateityp/Loader, mehr Moving Parts.

**Q4 — CLI-Vertrag und Session-Flags?**
- Option A — neuer exklusiver Modus `--agent-status` mit `--session`/`--all`/`--format`/
  `--detail`: **Empfohlen** — klarer Read-only-Vertrag, keine Semantik-Überladung;
  **Trade-off:** fünf neue Parser-Flags und ein weiterer `_MODE_HANDLERS`-Eintrag.
- Option B — Erweiterung von `--progress-report` (z. B. `--style list`): **Trade-off:**
  vermischt Task-Progress und Agent-Fleet-Sicht, `--style`-Vokabular passt nicht.
- Option C — `--session-id` statt neuem `--session` wiederverwenden: **Trade-off:** teilt
  Flag mit `--checkpoint`/`--progress-update`; `--session-id` ist dort Write-relevant, die
  Trennung ist klarer (Empfehlung bleibt A).

**Q5 — Liveness-Schwelle bei unbekannter Task-Klasse?**
- Option A — 10 min (kleinste Klasse, gemäß `worker-liveness.md` „when in doubt, choose the
  smaller deadline“): **Empfohlen** — regelkonform, `suspect_stalled` ist nur Hinweis, kein
  Eingriff; **Trade-off:** mehr `suspect_stalled`-Meldungen für lange Tasks ohne Klassenangabe.
- Option B — 60 min (L/XL-Obergrenze): **Trade-off:** weniger Fehlalarme, aber kleine Tasks
  wirken zu lange „alive“/nicht gemeldet.
- Option C — ohne Task-Klasse kein Schwellwert (`unknown`): **Trade-off:** maximal ehrlich,
  aber liveness-Anzeige für viele Quellen ohne Klassenfeld nutzlos.

**Q6 — Umgang mit unbekannten Task-Status-Rohwerten?**
- Option A — Lücke (`SourceGap`) + leere Statuszelle: **Empfohlen** — kein Overclaim, keine
  zweite Vokabular-Variante; **Trade-off:** Anzeige wirkt bei Fremdformaten lückenhaft.
- Option B — `progress.normalize_status` direkt nutzen (unbekannt → `running`): **Trade-off:**
  täuscht Aktivität vor, widerspricht der „honest degradation“-Forderung.
- Option C — `unknown` als sechsten Status in `STATUSES` aufnehmen: **Trade-off:** Änderung
  am kanonischen Vokabular in `progress.py` (#1357) und an allen Renderern.

**Q7 — Default-Session-Scope ohne Flags?**
- Option A — `current`: `--session` falls gesetzt, sonst die neueste Session: **Empfohlen** —
  trifft die laufende Arbeit, deckt die Main-Chat-Frage direkt; **Trade-off:** ältere Sessions
  bleiben unsichtbar bis `--all`.
- Option B — immer alle Sessions: **Trade-off:** größere Ausgabe, vermischt alte und laufende
  Zustände, mehr Rauschen.
- Option C — `current` nur bei eindeutiger Session, sonst leer + Gap: **Trade-off:** sehr
  streng, aber im Alltag oft unbrauchbar.

**Q8 — Liveness-Signalbasis und Aussagekraft des Labels `alive`?**
- Option A — nur lokale Artefakt-Timestamps (Checkpoint/Progress/Ledger/Handoff/Viz), `alive`
  dokumentiert als „Aktivität innerhalb des Fensters beobachtet“, keine Provider-API:
  **Empfohlen** — provider-agnostisch, testbar, keine Overclaims; **Trade-off:** auf Providern
  mit Prozess-API bleibt Präzision ungenutzt.
- Option B — zusätzlich Provider-APIs über Capability-Flags (z. B. `worker_control_tools`):
  **Trade-off:** Providerabhängigkeit, Live-Abfragen/Session-Kontrolle, Scope-Nähe zu #1672.
- Option C — Label in `recently_active` umbenennen: **Trade-off:** noch ehrlicher, weicht aber
  vom Issue-Wortlaut `alive` ab und müsste überall synchronisiert werden.

**Q9 — Modulzuschnitt und Wiederverwendung für #1672?**
- Option A — neues Modul `scripts/lib/status_view.py`, das `progress`, `checkpoint`, `recovery`
  und `viz` nutzt; `collect_status` als stabile Collector-Schnittstelle ohne Aktionen:
  **Empfohlen** — trennt Verantwortlichkeiten, hält `progress_view.py` unverändert;
  **Trade-off:** ein weiteres Modul in `scripts/lib`.
- Option B — `progress_view.py` erweitern: **Trade-off:** mischt Checkpoint-Tabellen-View mit
  Fleet-Aggregation, erschwert unabhängige Tests und spätere #1672-Nutzung.
- Option C — Collector-Interface jetzt noch nicht festzurren, nur CLI: **Trade-off:** weniger
  Zusage, aber #1672 müsste die Sammellogik später neu schneiden.

## Risiken

- **R1 — Vokabular-Drift:** Checkpoints/Status-Tabelle/Progress nutzen historisch
  `in_progress`/`completed`/`timeout`. Minderung: Import aus `lib.progress`, Alias-Test,
  unbekannt → Gap.
- **R2 — False-positive Liveness:** legitime lange Tool-Läufe ohne neuen Timestamp wirken
  `suspect_stalled`. Minderung: Schwellen aus `worker-liveness.md`, Label `suspect_stalled`,
  Task-Klassen/Override, Doku der Bedeutung von `alive`.
- **R3 — Provider-Parität:** 3 Provider ohne Command-Oberfläche; Orchestrator ohne Shell kann
  den Event-Pfad nicht fahren. Minderung: dokumentierter CLI-Fallback, Q2-Entscheidung,
  ehrliche Grenzen in Doku/Design.
- **R4 — Kontextkosten:** große Tabellen im Orchestrator-Kontext. Minderung: `compact`/
  `summary`, CLI statt Agent, `--detail full` nur auf Anfrage.
- **R5 — Rebaseline-Drift:** falsche `--expect`/`--expect-key`-Globs → Exit 3/Rollback;
  `--check-only`-Blindheit für `generated-file-hashes.json` (#1475). Minderung: zwei Läufe,
  enge Globs, 21-Keys-Beweis via Write-`--json`, keine Doku im ersten Lauf.
- **R6 — Scope Creep zu #1672:** Aktionen/Interrupts/Heartbeat-Schreiben schleichen sich ein.
  Minderung: Nicht-Ziele, Grep-Guard, explizite Abgrenzung in Doku/Spec.
- **R7 — Read-only-Verletzung/Setup-Wizard:** versteckte Writes (mkdir/locks) in `.meta-viz/`,
  — im Self-Host-Repo — Schema-Enum-Writes (`cli_commands.py:914-918`, schreiben nur bei
  `dry_run=False`, `schema.py:102-113`, `:201-212`), Auto-Detect-/Dry-Run-Banner auf stdout
  (`cli_commands.py:908-909`, `:959`) oder Setup-Wizard/Prompts ohne Config
  (`cli_commands.py:961-970`, `setup.py:30-46`, `:553-560`). Minderung: `agent_status` in
  `_STDOUT_CLEAN_MODES` (M1), `allow_setup=False` für `--agent-status` (M-2), keine
  Schreib-Imports in `status_view.py`, Baum-Digest-/mtimes-Test inkl. Self-Host-Schema-Fixture,
  Stdout-Purity-Tests, Code-Review-Fokus.
- **R8 — Doku-Index/Validator:** Beide neuen Dokumente unter `docs/specs/` matchen
  `_DESIGN_RE`/`_SPEC_RE` und werden von `scripts/lib/consistency/spec_plan.py` als Rolle
  `spec` gelesen; die Design-Note erfüllt nicht das Spec-Pflichtsektionen-Schema (erwartete
  WARNUNG, falls `--validate-spec-plan` auf ihr läuft; kein CI-Gate). Die `spec-id` erzeugt bis
  zum Plan eine erwartete `spec_plan_traceability`-WARNUNG (Präzedenz Handoff-Spec R3).
  `docs/INDEX.md` muss zweistufig nachgezogen werden (m-2): Spec/Design/Plan-PR (`specs`
  `(163)`→`(165)`, `plans` `(153)`→`(154)` nur bei Plan im selben PR), Implementierungs-PR
  (`howto` 8→9 erst mit `docs/howto/agent-status.md`); `doc-index-check` sonst Exit 1.
- **R9 — Config-/`fill-defaults`-Regression:** verschachtelte `default`-Keywords oder falsche
  Enums brechen Byte-Identität bzw. Validierung. Minderung: kein `default` im Block,
  Schema-/Fill-Defaults-Test.
- **R10 — Approval-Gate:** Dieser Entwurf ist nicht freigegeben; ein vorschneller Plan/Code
  würde die Konvention (`spec-plan-workflow.md:54-66`) verletzen. Minderung: Statuszeile
  `Entwurf (2026-12-30)` unverändert lassen, bis der Nutzer Q1–Q9 entscheidet und freigibt;
  Q2 ist ausdrückliche Freigabebedingung (AC-STATUS-26), AC-STATUS-25 bleibt bis dahin
  bedingt.
- **R11 — Modus-Validator-Lücken:** neue Early-/Global-Flags oder Modifier (`--json`,
  `--fail-on-p0`, `--viz`, `--viz-mode`) umgehen einen Validator, der nur `_MODE_HANDLERS`
  prüft. Minderung: explizite, vollständige Flag-Liste inkl. erlaubter/inerter Flags in IC-3
  (M2/m-1), parametrisierte Tests über die komplette Liste, Registrierung vor
  `--scan-staged`/`_build_context`.

## Trace-Anker

- `spec-id: SPEC-status-command-2026-12-30`
- Design: `docs/specs/2026-12-30-status-command-design.md`
- Issue #1720; Abgrenzung: #1672 (out of scope), #1357, #1773, #681.
- Plan muss diese Spec als `**Spec:** docs/specs/2026-12-30-status-command-spec.md` und
  `SPEC-status-command-2026-12-30` referenzieren.
- Ablage: `docs/specs/` (matcht `_SPEC_RE` in `scripts/lib/consistency/spec_plan.py:83`).
- Freigabe: erst `Status: APPROVED (<Datum>)` nach Nutzer-Entscheidung; bis dahin
  `Status: Entwurf (2026-12-30)`.

## Quellen (am Stand 2026-12-30 gelesen)

- `rules/1-generic/spec-plan-workflow.md:68-89` (Pflicht-Template, Approval-Gate),
  `rules/1-generic/worker-liveness.md:11-27` (Task-Klassen-Schwellen),
  `rules/1-generic/doc-index-freshness.md:10-59` (Policy `specs: indexed`, `howto: aggregate`).
- `commands/1-generic/handoff.md:1-71`, `docs/specs/2026-12-06-handoff-command-spec.md:1-398`
  (Prompt-only-Command, 7 Provider, 3 Index-Namen, Rebaseline-Reihenfolge, R3/R6).
- `snippets/orchestrator/status-table.md:1-14`.
- `scripts/lib/progress.py:37-42` (`STATUSES`, `STATUS_ALIASES`), `:59-71`,
  `:648-700` (`read_progress`), `:708-752` (`plan_progress`);
  `scripts/lib/progress_view.py:164-189`; `scripts/lib/checkpoint.py:260-460`, `:542-652`;
  `scripts/lib/rehydrate.py:30-104`; `scripts/lib/recovery.py:49-110`;
  `scripts/lib/consistency/spec_plan.py:47-51`, `:81-84`, `:603-608`;
  `scripts/lib/viz.py:1337-1386`; `scripts/lib/plan_identity.py:27-88`.
- `scripts/sync.py:158-180` (`_validate_doctor_flags`), `:180-188` (`_handler_flag_name`),
  `:200-234` (Managed-Block-Konfliktliste), `:237-245` (`_validate_hash_report_flags`),
  `:326-350` (`_validate_progress_flags`), `:397-468`, `:626-1101` (Parser-Flags),
  `:1425-1469` (`_MODE_HANDLERS`), `:1473-1475` (`_STDOUT_CLEAN_MODES`),
  `:1513-1531` (`main()`-Validatoren, `--scan-staged`-Early-Exit),
  `:1567-1579` (Dry-Run-/Stdout-Umleitung um `_build_context`);
  `scripts/lib/cli_commands.py:837-1048` (`_build_context`; `:845-951` Early-Modes,
  `:908-909` Dry-Run-Banner, `:914-918` Schema-Enum-Aufrufe mit `dry_run=args.dry_run`,
  `:959` Auto-Detect-Banner, `:961-970` Setup-Wizard bei fehlender Config, `:986-995`/
  `:1001-1005` Config-Ladefehler Exit 1, `:1063-1071` Harness-Guard Exit 1),
  `scripts/lib/schema.py:34-121`, `:124-220` (`update_roles_enum`/`update_providers_enum`;
  Write nur nach dem `dry_run`-Zweig an `:102-113` bzw. `:201-212`, `write_atomic` an
  `:113`/`:212`); `scripts/lib/setup.py:30-46`, `:378-579` (`_ask`, `run_setup_wizard`,
  Dry-Run-Ausgabe `:553-560`);
  `scripts/lib/commands.py:42`, `:324-373`;
  `scripts/lib/consistency/commands.py:11-81`;
  `scripts/lib/config.py:4140-4172` (`_load_schema_defaults`), `:4643-4651`
  (`AGENT_META_REL_PATH`).
- `scripts/lib/checkpoint.py:104` (`validate_session_id`), `:251-257` (`CheckpointPathError`),
  `:260-307` (`Checkpoint`: kein `role`/`started_at`, Felder `status_summary`/`next_step`/
  `result`/`timestamp`), `:417-432` (`_guard_dir`), `:569-575` (`updated_at`),
  `:628-680` (`load_session`/`list_sessions`, `:673-680` mit `_guard_dir`);
  `scripts/lib/viz.py:820` (`EVENT_LOG = "events.jsonl"`), `:1081-1091`
  (`get_event_log_path`), `:1337-1372` (`read_events`), `:1375-1386` (`list_sessions`);
  `scripts/lib/progress.py:28` (transitiver `write_atomic`-Import), `:37-42` (`STATUSES`/
  `STATUS_ALIASES`), `:116-190` (`ProgressEvent` inkl. `details`/`impact`/`ts`), `:648-700`
  (`read_progress` löst den Pfad selbst auf); `scripts/viz-report.py:176-229`
  (Event-Namen `session_start`/`session_end`/`agent_start`/`agent_end`/`delegate_out`/
  `tool_call`/`log`/`config_change`, `agent_end`-Default `done` an `:192`);
  `scripts/viz-logger.py:198-200` (Event-Enum), `:210-214` (Status-Enum `success`/`error`),
  `:223-226` (Viz-`task_id` = Korrelations-UUID);
  `scripts/lib/recovery.py:49-75` (`ResumeContext`/`RecoverySource`, kein Blocked-Reason-Feld),
  `:326-329` (`note` aus Checkpoint-Feldern); `rules/1-generic/worker-liveness.md:18-22`
  (S 10/15, M 20/30, L/XL 60/90 min); `rules/1-generic/doc-index-freshness.md:22,24,30`
  (`howto: aggregate:task recipes`, `plans: indexed`, `specs: indexed`);
  `docs/INDEX.md:5` (`Stand`), `:89` (`## plans (153)`), `:269` (`## specs (163)`),
  `:326` (letzte 2026-12-Zeile), `:678` (`howto` 8);
  `docs/plans/2026-12-06-handoff-command-plan.md:8` (`klasse: M`),
  `docs/plans/2026-11-09-artifact-locations-matrix-plan.md:9` (`class: XL`).
- `config/provider-capabilities.yaml:486-1700` (`commands: true` an `:510` Claude, `:639`
  Opencode, `:780` Gemini, `:945` Continue, `:1057` Copilot, `:1177` Mammouth, `:1436`
  ZCode; `commands: false` an `:1311` Codex, `:1556` KimiCode, `:1700` Hermes;
  `worker_control_tools`);
  `config/project-config.schema.json:4648-4709` (`progress`, `progress.display`-Lektion).
- `commands/1-generic/update-meta.md:30` (`{{AGENT_META_REL_PATH}}`-Aufrufmuster);
  `docs/api/slash-commands.md:1-32`; `docs/guides/features/commands.md:183-216`;
  `README.md:729-753`; `docs/INDEX.md:1-9,269-...`;
  `tests/test_handoff_command.py`; `tests/test_commands_docs_consistency.py:55-66`;
  `tests/test_rebaseline_helper.py`.
