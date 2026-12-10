# Provider-agnostisches Progress-Reporting für Tasks und Plan-Umsetzung (#1357) — Spec

> Status: APPROVED (2026-12-09) - Rev. 3, re-review APPROVED (review-1357-r2.md), 13 OQs with defaults approved by user.
> Rev.: 3 (2026-12-09) — Runde-2-Review n1–n12 eingearbeitet: AC-4-Wortlaut, Korrupt-JSON-Merge,
>   `progress_root` durchgereicht, Exit-Code-Schichtung, Plan-Containment auch im Update-Mode,
>   `--plan-id`-Präzedenz, deterministischer Tie-Break, PR-2-Größe L, Status-Schichtung,
>   Merge-Rückgabe, Lock-Fenster (R8), `progress.display` als dokumentierter Default (Detail §14).
> Issue: #1357 (offen; Labels `P2`, `framework`, `provider-abstraction`, `feature-request`, `config`, `enhancement`)
> spec-id: SPEC-progress-reporting-2026-12-09
> Basis: Checkout `feat/orchestrator-model-routing` @ `f124ccdd` (2026-12-09); alle Zeilenangaben in diesem Checkout verifiziert.
> Klassifikation: Issue gesamt **XL / Architectural**; Umsetzungsschnitt Slice 1 **L / Bounded** (Begründung unten).
> Verwandt: #1279, #1004, #681, #1176, #1464, #1256, #1257, #1514, #682 (closed via #689), PR #721 (merged);
>   `docs/specs/2026-09-13-progress-ledger-system-design.md` (`SPEC-PROGRESS-LEDGER-2026-09-13`).
> Ablage (Publikationsziel): `docs/specs/2026-12-09-progress-reporting-1357-spec.md` (matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:60`).

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

Lang laufende Agent-Tasks und Plan-Umsetzungen haben heute mehrere getrennte, aber
keine gemeinsame provider-agnostische Fortschritts-Sicht:

- Die Pflicht-Status-Tabelle kennt nur `Agent | Task | Status` (`snippets/orchestrator/status-table.md:7-9`,
  eingebunden in `agents/1-generic/orchestrator.md:274`) — kein Prozentwert, kein Balken,
  keine generischen Felder für Systemumfang/Wirkstelle.
- Der Chat-Push ist capability-gesteuert über `PROGRESS_CHAT_PUSH_ENABLED`
  (`agents/1-generic/orchestrator.md:277-280`, `scripts/lib/config.py:2860-2864`).
- Plan-Fortschritt existiert als Checkbox-Ledger mit Reader
  (`scripts/lib/consistency/spec_plan.py::parse_plan_ledger:115-126`,
  `::parse_task_ledgers:129-159`) und Writer (`scripts/lib/plan_ledger.py:96-110`,
  CLI `scripts/sync.py:1058`) — aber ohne Aggregation/Prozent-Rendering.
- Checkpoints und `progress/current.md` existieren als Recovery- und Menschen-Kanal
  (`scripts/lib/checkpoint.py:501-528`, `:530-577`) — `current.md` ist laut eigener Doku
  kein maschineller Input (`snippets/orchestrator/checkpointing.md:44-52`).
- Es gibt keine API und kein CLI-Kommando `progress.update`, und keine der im Issue
  vorgeschlagenen Anzeige-Konfigurationskeys wird gelesen.

Damit ist die Fortschrittsdarstellung über Provider und Projekte hinweg nicht
standardisiert; Tabellen entstehen ad hoc und können projektspezifische Spalten
(z. B. Test-DB-Namen) enthalten.

### 1.2 Ziel

Ein provider-agnostischer Progress-Vertrag mit genau einem Writer pro Datei:

1. **Ein Record-Schema** `ProgressEvent` (Allowlist, metadata-only) mit Feldern wie
   `task_id`, `plan_id`, `title`, `phase`, `step`, `total`, `unit`, `status`, `percent`,
   `scope`, `impact`, `details`, `artifacts`, `eta`, `agent`.
2. **Ein Store** unter dem bestehenden progress-Verzeichnis (artefakt-lokations-konform),
   ein Snapshot je Scope-Datei, geschrieben **nur** von einem Writer.
3. **Eine reine Render-Funktion**, die daraus eine generische Markdown-Tabelle, einen
   Text-Balken (opt-in) oder Textzeilen macht — ohne Provider- oder Client-Erkennung.
4. **Eine read-only Plan-Projektion** aus den vorhandenen Checkbox-Parsern
   (kein zweiter Writer am Plan).
5. **CLI** `--progress-report [PLAN]` (read-only) und `--progress-update` (Write) über die
   bestehende `sync.py`-Mode-Registry.
6. **Konfiguration** `progress.display.*` mit Defaults, die das Feature ohne
   Provider-Code an- und abschaltbar machen.

Die Anzeige ist bewusst **runtime-lokal**: der Store liegt unter dem ephemeren,
gitignored State-Verzeichnis (`.meta-viz/progress/runs`, `config/artifact-locations-presets.yaml:90-98`)
und ist nicht über Clones portierbar. Das ist für eine Live-Anzeige akzeptabel, aber
kein Ersatz für den versionierten Plan-Ledger.

### 1.3 Nicht-Ziele

- Kein neues Ledger-Format und kein zweiter Writer der Plan-Datei (die bleibt
  `plan_ledger.py`).
- Keine Änderung am Checkpoint-Store, an `--checkpoint`/`--rehydrate` oder an
  `progress/current.md` (das ist #1279).
- Keine Admin-UI-Progress-Ansicht (das ist #1279, Slice 2).
- Kein Hook-Adapter, kein Hook-Kernel und keine Provider-Tool-Definition (das ist
  #1256/#1257). `progress.update` als natives Tool ist ein späterer Konsument des hier
  definierten Library-/CLI-Vertrags.
- Keine Plan-Format-Änderung (Parallelisierungs-Matrix, Phasen, PR-Grenzen = #1004).
- Keine Liveness-, Stall- oder Timeout-Erkennung (das ist #681).
- Keine Änderung am Viz-Event-Log oder an dessen Writern.
- Keine echte Rich-UI (HTML, Collapsible, Progress-Bar-Widget): ein provider-agnostisches
  Agenten-Template kann Client-Fähigkeiten nicht zuverlässig erkennen; „auto" degradiert
  daher immer auf Markdown/Text.
- Kein globales Board über Pläne/Sessions (G-01, `docs/process-capability-gaps.md:98`).

## 2. Ist-Stand-Verifikation des Issues (#1357)

Jede Behauptung des Issue-Bodys gegen den aktuellen Code geprüft:

| # | Issue-Behauptung | Verdikt | Beleg (file:line) |
|---|---|---|---|
| C1 | Fortschritt wird nur als Prosa/ad-hoc-Tabellen berichtet | **teilweise** | Pflicht-Tabelle existiert: `snippets/orchestrator/status-table.md:7-9`, eingebunden `agents/1-generic/orchestrator.md:274`; Chat-Push gated: `orchestrator.md:277-280`, `scripts/lib/config.py:2860-2864`; Ledger: `scripts/lib/consistency/spec_plan.py:115-126`, `:129-159`, `scripts/lib/plan_ledger.py:96-110`; Checkpoint-Progress: `scripts/lib/checkpoint.py:501-528`, `:530-577`. Fehlend: Prozent/Balken, generischer Record, `scope`/`impact`, Aggregation. |
| C2 | Die Tabelle im Main Chat kann umgebungsspezifische Spalten (z. B. `reqogniloom_s3b`) enthalten | **nicht im Template reproduzierbar / teilweise** | Das Template hat nur generische Spalten (`status-table.md:7-9`). Frei-Text in `Task` ist ungefiltert; es gibt keine Sanitization/Spalten-Allowlist. Der konkrete DB-Name ist eine Ad-hoc-Tabelle außerhalb des Repos und nicht belegbar. |
| C3 | Kein provider-agnostischer Weg für Progress-Bar, Prozent oder generische Status-Tabelle | **teilweise** | Generische Tabelle: `status-table.md:7-9`. Prozent/Balken: nein. Der einzige Balken ist ein Dauer-Balken im Viz-Report (`scripts/viz-report.py:297-298`) und Viz ist hier aus (`.meta-config/project.yaml:317-320`). |
| C4 | `progress.update`-API/Tool existiert nicht | **reproduziert** | Kein Modul/Symbol/Kommando mit diesem Namen; `grep -rn "progress.update"` ohne Treffer. |
| C5 | `progress.enabled/style/show_percent/table.columns/update_interval_seconds` aus der Projekt-Config wirken | **reproduziert (nicht implementiert)** | Der bestehende `progress`-Block kennt nur `dir`/`checkpoint-dir` (`scripts/lib/progress_paths.py:41-43`, `:232-241`); diese Pfad-Keys sind zudem deprecated Aliasse (`scripts/lib/artifact_migration.py:139-152`). Für die Anzeige-Keys gibt es keinen Leser (grep ohne Treffer). |
| C6 | Plan-Fortschritt aus Checkboxen ableiten | **teilweise** | Parser-Primitive existieren (`spec_plan.py::parse_plan_ledger:115-126`, `::parse_task_ledgers:129-159`), aber ohne Aggregation, Prozent oder Renderer. |
| C7 | Progress-Events sind metadata-only (keine Secrets/Prompts/Dateiinhalte/DB-Namen/PII) | **heute nicht anwendbar** | Es gibt kein Progress-Event-Schema. Checkpoint-JSON speichert Freitext (`task_description`, `summary`) und Raw-Output-Archive (`checkpoint.py:1-16`, `:501-528`) — das ist ein anderer Kanal und bleibt unverändert. |
| C8 | Backward-kompatibel: ohne Progress-Events unverändertes Verhalten | **heute trivial wahr** | Muss als Akzeptanzkriterium erhalten bleiben (AC-1357.14). |

## 3. Dedupe gegen verwandte Issues

| Issue | Stand | Bereits abgedeckt | Was diese Spec NICHT duplizieren darf |
|---|---|---|---|
| **#1279** Checkpoint-Store ohne Trigger/Read-Side | offen | Read-Side-CLI `--rehydrate` ist registriert (`scripts/sync.py:519-523`, `:1056`) und im Snippet dokumentiert (`checkpointing.md:24-37`); Write-CLI `--checkpoint` ist registriert (`sync.py:524-532`, `:1057`). Offen bleibt u. a. die Admin-UI-Sicht (in `scripts/admin-server.py` gibt es nur `sync_in_progress`, z. B. `:1758`, `:1773`, `:1793`). | Checkpoint-Store-Design, Rehydrate/Resume, Admin-UI-Progress-View, `current.md`-Format. |
| **#1004** Planner-Parallelisierungs-Matrix | offen | Plan-Format, Phasen, PR-Grenzen, Agent-Rollen pro Task. | Jede Änderung am Plan-Format oder Task-Header-Schema. Diese Spec konsumiert `parse_task_ledgers` read-only. |
| **#681** Worker-Liveness | offen, Guidance gemergt (Issue-Seite nennt #1512) | Liveness-Checks, Stall-Erkennung, Recovery „dispatch fresh". | Stall-/Timeout-/Liveness-Logik. Fortschritt ≠ Lebendigkeit. |
| **#1176** Premature Handback | geschlossen (#1504) | Wait-Strategie, Worker-Control, Handback-Zustand. | Nichts — kein Progress-Bezug. |
| **#1464** OpenCode-v2-Frontmatter | geschlossen (#1472) | Frontmatter-Shape, Provenance. | Nichts. |
| **#1256 / #1257** Hook-Enforce / Hook-Kernel | offen | Kernel-Extraktion, Opencode-Adapter, Enforce-Mode. | Hook-Adapter, Kernel-Module, Permission-Hook-Verhalten. Slice 1 ist Library + CLI ohne Hook. |
| **#1514** Codex-32-KiB-Cap | offen | Immer-an-Regeln treffen den Cap; Gating/Slimming nötig. | Diese Spec fügt **keine** always-on Rule hinzu (siehe §8, AC-1357.15). |
| **#682** Governance-/Fleet-Plan (Progress-System §6) | geschlossen (#689) | Ursprung von Status-Tabelle und `progress/current.md`; Code-Referenz `checkpoint.py:508`. | Kein neues Format für `current.md` und keine Änderung der Status-Tabelle als Datei; nur ein separater, strukturierter Store. |
| **PR #721** Provider-neutraler Live-Progress-Kanal | gemergt | Tier-A/B-Modell, `progress/current.md`, Chat-Push; F2-Lock des Progress-Files (`checkpoint.py:571-577`, Referenz `providers.py:77`). | Kein Umbau von Tier-Modell oder `current.md`. Das O_EXCL-Lock-Muster wird übernommen, nicht die Datei geteilt. |

## 4. Klassifikation und Umsetzungsschnitt

- **Issue gesamt: XL / Architectural.** Es umfasst API, Store, Renderer, Config,
  Templates, Tests, Doku und mehrere Provider-Clients.
- **Slice 1 (diese Spec): L / Bounded.** Der Schnitt nutzt ausschließlich bestehende
  Muster (Checkpoint-Store-Layout, Plan-Ledger-Parser, `write_atomic`, O_EXCL-Lock,
  Capability-freie Markdown-Ausgabe) und führt kein neues Architekturmodell ein.
  Zwei PRs (M + L), zusammen 11 Dateien (§11).

Slice 1 liefert bewusst den vollständigen **Emissions- und Render-Vertrag** (Library +
CLI + Plan-Projektion), aber noch keine Template-Integration über eine kurze Zeile in der
lazy `plan-ledger`-Rule hinaus, keine Admin-UI und kein natives Tool.

## 5. Design-Optionen

| Option | Kern | Vorteile | Nachteile | Größe |
|---|---|---|---|---|
| **A: Nur Plan-Ledger-Projektion** | Progress = reine Ableitung aus Checkboxen; kein neuer Store | Kleinster Eingriff; kein neuer Writer; Drift konstruktiv ausgeschlossen; nutzt `parse_task_ledgers:129-159` | Deckt nur Plan-Umsetzungen; keine API für beliebige Tasks; keine `scope`/`impact`/`eta`; kein Prozent für Worker-Zwischenstände | S/M |
| **B: Eigener Progress-Snapshot je Scope (empfohlen)** | `ProgressEvent`-Record + `<progress.dir>/runs/<scope>.json`, ein Writer mit O_EXCL-Lock; Plan-Projektion als Fallback | Provider-agnostisch; deckt beliebige Tasks; Allowlist verhindert Env-/PII-Leak; begrenzte Dateigröße (letzter Stand je Task); unabhängig von Viz; default-on möglich | Neue Persistenz, Writer, Reader, Lock, Tests; mögliche Drift zum Plan-Ledger (durch Quellen-Präzedenz und `source`-Feld gemildert); braucht einen Aufrufer in der Rule | M/L |
| **C: Viz-Event-Stream wiederverwenden** | Progress-Events über `scripts/lib/viz.py::append_event:875-929` | Bestehender Single-Writer mit Lock/Rotation (Spec `SPEC-viz-event-writers-2026-12-07`) | Viz ist hier per Default aus (`.meta-config/project.yaml:317-320`), Progress wäre also aus; Event-Log ist Telemetrie mit Rotation/Retention; Viz-Konsument ist tool-call-orientiert (`viz-report.py::build_session_state:107`); zwei Event-Vokabulare auf einer Datei | M, falsche Ownership |

**Empfehlung: B, mit A als eingebetteter Plan-Projektion** (kein konkurrierender Store).

Begründung gegen die Randbedingungen:

- **Codex-32-KiB-Cap (#1514):** Slice 1 fügt keine always-on Rule hinzu. Die
  Bedienungsanleitung kommt in die bereits lazy geladene `plan-ledger`-Rule
  (`config/rules-presets.yaml:206-208`, Gate `:230-231`) und in
  `docs/api/cli-reference.md` (wird nicht in den Agenten-Kontext geladen). Option C
  ändert daran nichts, Option A wäre minimal kleiner, erfüllt aber den API-Kern nicht.
- **„One writer per file":** B hat genau einen Writer für `runs/<scope>.json`
  (`merge_progress`); die Plan-Datei behält genau einen Writer (`plan_ledger.py:96-110`);
  das Viz-Log wird nicht angefasst. Das Read-Modify-Write des einen Writers wird durch
  ein O_EXCL-Lock serialisiert (Muster `viz.py:826-854`, Präzedenz `checkpoint.py:571-577`).
  Option C würde eine zweite Event-Semantik auf die Viz-Datei legen; Option A hätte gar
  keinen Progress-Store, müsste aber für `progress.update` später einen zweiten einführen.
- **Default-on:** B funktioniert bei `viz.enabled: false`; C nicht.

## 6. Interface Contracts

Konvention wie im Progress-Ledger-Design (`docs/specs/2026-09-13-progress-ledger-system-design.md:104-106`):
`from __future__ import annotations` oder `typing.Optional`/`Tuple`; kein PEP 604 in
neuen Modulen (Python-3.9-Kompatibilität); nur Stdlib.

### 6.1 IC-1 — `scripts/lib/progress.py` (neu): Record-Schema

```python
SCHEMA_VERSION = 1
STATE_SUBDIR = "runs"                    # <progress_dir>/runs/<scope>.json
STATUSES = ("pending", "running", "blocked", "done", "failed")
STATUS_ALIASES = {                       # bestehende Vokabulare, einbahnig gemappt
    "in_progress": "running",           # status-table.md:9
    "completed": "done",                # checkpoint_record.py:35
    "timeout": "failed",                # checkpoint_record.py:35
}
STYLES = ("auto", "bar", "table", "text", "off")
DEFAULT_COLUMNS = ("task", "agent", "scope", "status", "progress")
COLUMN_LABELS = {
    "task": "Task",
    "agent": "Agent",
    "scope": "System scope & impact",
    "status": "Status",
    "progress": "Progress",
}
MAX_FIELD_CHARS = 500
MAX_CELL_CHARS = 120
MAX_ARTIFACTS = 20

def normalize_status(raw: object) -> str
    # strip().lower().replace("-", "_"), Alias-Map, unbekannt -> "running"

@dataclass(frozen=True)
class ProgressEvent:
    task_id: str
    plan_id: Optional[str] = None
    title: str = ""
    phase: str = ""
    step: Optional[int] = None
    total: Optional[int] = None
    unit: str = ""
    status: str = "running"
    percent: Optional[int] = None
    scope: str = ""
    impact: str = ""
    details: str = ""
    artifacts: Tuple[str, ...] = ()
    eta: str = ""
    agent: str = ""
    source: str = "explicit"             # "explicit" | "plan"
    ts: str = ""                        # datetime.now(timezone.utc).isoformat()

    def key(self) -> str:                # make_task_ref(plan_id, task_id) or task_id
    def to_dict(self) -> dict:           # NUR Allowlist-Felder (keine Zusatz-Keys)
    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> Optional["ProgressEvent"]
```

- **Allowlist:** `to_dict()` emittiert ausschließlich die oben deklarierten Felder.
  Unbekannte Keys (z. B. `prompt`, `env`, `db_name`, `file_content`) werden von
  `from_dict()` verworfen und können weder in die Datei noch in die Ausgabe gelangen.
- `from_dict()` ist tolerant: fehlendes oder leeres `task_id` → `None`; Status über
  `normalize_status`; `percent`/`step`/`total` werden als `int` geklemmt oder `None`;
  Strings auf `MAX_FIELD_CHARS` gekürzt; `artifacts` auf `MAX_ARTIFACTS`.
- `ts` wird exakt als `datetime.now(timezone.utc).isoformat()` geschrieben (z. B.
  `2026-12-09T12:00:00.123456+00:00`, wie `viz.py:894`) und beim Lesen mit
  `datetime.fromisoformat` geparst (tolerante Normalisierung: trailing `Z` →
  `+00:00`; unparsebar → `datetime.min` UTC). Nie String-Vergleich.
- `key()` nutzt `scripts/lib/plan_identity.py::make_task_ref:76` (bestehende stabile
  Identität, G-03) — bei gesetztem `plan_id` ist der Key `<plan_id>#task-<n>`.

### 6.2 IC-2 — `scripts/lib/progress.py`: Kennzahlen

```python
def effective_percent(event: ProgressEvent) -> Optional[int]
def event_units(event: ProgressEvent) -> int
def totals(events: Iterable[ProgressEvent]) -> Tuple[int, int]   # (done, units)
def overall_percent(events: Iterable[ProgressEvent]) -> int
def validate_event(event: ProgressEvent) -> List[str]
```

- `effective_percent`: explizites `percent` (geklemmt 0..100) gewinnt; sonst bei
  `total > 0`: `round(100 * step / total)` (`step` default 0); sonst Status-Map
  `done=100`, `pending|blocked|failed=0`, `running=None` (nicht messbar).
- `event_units`: `total` bei `total > 0`; sonst `100` wenn `effective_percent` nicht
  `None`; sonst `0` (nicht messbar, wird übersprungen).
- `totals`: `units = Σ event_units`, `done = round(Σ(percent_i * units_i / 100))`.
- `overall_percent`: `round(100 * done / units)`; `units == 0` → `0`.
  Damit ist die Plan-Projektion exakt checkbox-gewichtet (4/4, 2/4, 0/2 → 6/10 = 60 %),
  nicht task-gleichgewichtet.
- **Gemischte Einheiten-Basis (bewusst dokumentiert):** Ein explizites Prozent-Event ohne
  `total` wiegt 100 Einheiten, ein Plan-Task wiegt seine Checkbox-Zahl. Ein einzelnes
  Prozent-Event kann die Gewichtung daher dominieren. Wer plan-vergleichbare Gewichte
  will, übergibt `--total`. Keine Normalisierung: jede feste Alternative (z. B. 1 statt
  100 Einheiten) würde die dokumentierte Semantik still ändern; plan-vergleichbare
  Gewichte bräuchten Feld-Merge/Carry-over und widersprächen OQ-3 (siehe OQ-12).
- `validate_event`: Liste von Findings (`"task_id-empty"`, `"status-unknown"`,
  `"percent-out-of-range"`, `"step-gt-total"`, `"field-too-long"`); rät nichts.

### 6.3 IC-3 — `scripts/lib/progress.py`: Store (Single Writer + Lock)

```python
LOCK_STALE_SECONDS = 30
LOCK_RETRIES = 10
LOCK_DELAY = 0.1

def progress_dir(project_root: Path, config: Optional[dict] = None) -> Path
    # resolve_progress_paths(project_root, config).progress_dir
def safe_scope_id(value: str) -> str
    # [A-Za-z0-9._-], Läufe -> "_", trim, max 64, leer -> "unnamed";
    # ".."/Pfadtrenner unmöglich (Path-Traversal-Test)
def resolve_scope_id(*, session_id: Optional[str], plan_id: Optional[str]) -> Optional[str]
    # session_id gewinnt, sonst plan_id, sonst None (kein "default"-Bucket)
def scope_file(project_root: Path, scope_id: str,
               config: Optional[dict] = None,
               progress_root: Optional[Path] = None) -> Path
    # <progress_dir>/runs/<safe_scope_id>.json; progress_root bypassed die Auflösung
def merge_progress(project_root: Path, events: Iterable[ProgressEvent], *,
                   scope_id: Optional[str] = None, session_id: Optional[str] = None,
                   plan_id: Optional[str] = None,
                   config: Optional[dict] = None,
                   progress_root: Optional[Path] = None,
                   log: object = None) -> int
def read_progress(project_root: Path, *,
                  scope_id: Optional[str] = None,
                  config: Optional[dict] = None,
                  progress_root: Optional[Path] = None) -> List[ProgressEvent]
```

- Dateiformat:
  ```json
  {"schema_version": 1, "scope_id": "orch-42", "updated_at": "…",
   "events": {"<plan_id>#task-1": {"task_id": "task-1", "…": "…"}}}
  ```
  Map statt Liste: letzter Stand je Key, Dateigröße durch die Task-Anzahl begrenzt.
- **Scope (M4):** Es gibt keinen `DEFAULT_SCOPE` mehr. `--progress-update` verlangt
  `--session-id` **oder** `--plan`/`--plan-id`; `resolve_scope_id` leitet daraus den
  Dateinamen ab. CLI: fehlender Scope → Exit 1. Library (`merge_progress`): fehlender
  Scope → Warnung, `0`, kein Write (nie werfend). Zwei Läufe ohne ID können sich nicht
  mehr mischen.
- **Lock (M3):** `merge_progress` legt das Verzeichnis an und hält dann ein
  O_EXCL-Lockfile `<scope_file>.lock` über **Read + Modify + Write**
  (Stale-Expiry 30 s mit Re-Stat vor `unlink`, 10 Versuche à
  0,1 s; Muster `viz.py:826-854`, Präzedenz `checkpoint.py:571-577`). Timeout →
  **kein Write**, Warnung, Rückgabe `0` (bewusst kein lock-freier Fallback: ein
  RMW ohne Lock wäre ein Lost Update). Das Lock ist Slice-1-intern; eine Vereinheitlichung
  mit Viz/Checkpoint ist OQ-11.
- **Schema-Evolution (M5):** `merge_progress` liest zuerst das Envelope:
  `schema_version` fehlt → 1; `int` und `<= SCHEMA_VERSION` → merge;
  `int` und `> SCHEMA_VERSION` oder kein `int` → **kein Write**, Warnung, `0`.
  `read_progress` liefert für solche Dateien best-effort die bekannten Felder plus
  Warnung. Ein älterer Checkout kann neuere Daten damit nicht mehr überschreiben.
  **Unparsebares JSON ist davon getrennt (n2):** `read_progress` → `[]` + Warnung;
  `merge_progress` behandelt die Datei wie leer und schreibt den neuen Stand
  (Warnung, kein Crash) — der tolerante Korruptionspfad aus AC-3/AC-12.
- **Containment (m7):** Vor dem Write wird `target.resolve().relative_to(root.resolve())`
  geprüft, wobei `root` das aufgelöste Progress-Verzeichnis ist (Symlink-Escape →
  Warnung, `0`, kein Write; Muster `checkpoint.py:552-561`).
- **Validierung (m9):** `merge_progress` ruft `validate_event` je Event auf, loggt
  Findings und schreibt nur normalisierte Werte; `task_id` leer → Event wird
  übersprungen. Nie werfend.
- **Einmal-Auflösung (m8/n3):** `progress_root` erlaubt dem CLI, `resolve_progress_paths`
  genau einmal aufzurufen und durchzureichen; `scope_file` nimmt es ebenfalls an,
  `progress_dir` bleibt der einzige Resolver und wird bei bekanntem `progress_root`
  einfach nicht aufgerufen. Library-Aufrufer ohne `progress_root` zahlen eine Auflösung
  pro Aufruf (inkl. `git check-ignore`, `progress_paths.py:180-194`).
- **Status-Schichtung (n9):** tolerate-on-read (`from_dict` normalisiert unbekannten
  Status auf `running`), strict-on-input (CLI lehnt unbekannten Status vor jedem Write
  mit Exit 1 ab); `merge_progress` loggt `status-unknown` und schreibt normalisiert.
- **Rückgabe (n10):** `merge_progress -> int` ist die Anzahl geschriebener Events.
  `0` heißt „kein Write" (keine Events, Lock-Timeout, Containment, Schema-Gate,
  fehlender Scope); der Grund ist nur an der Warnung erkennbar (bewusst kein negativer
  Code). Tests pinnen die Warnung je Grund.
- `read_progress` ist tolerant: fehlende/korrupte Datei → `[]`; `scope_id=None`
  aggregiert alle `runs/*.json` (neuester parsebarer `ts` je Key gewinnt; Tie-Break
  `scope_id`, dann Dateiname lexikographisch absteigend).
- **Ownership:** `runs/<scope>.json` wird nur von `merge_progress` geschrieben.
  `progress/current.md` bleibt beim `CheckpointStore` (`checkpoint.py:530-577`),
  die Plan-Datei beim `plan_ledger`, das Viz-Log bei den Viz-Writern.

### 6.4 IC-4 — `scripts/lib/progress.py`: Plan-Projektion und Merge

```python
def plan_progress(plan_path: Path) -> List[ProgressEvent]
def merge_sources(explicit: Iterable[ProgressEvent],
                  projected: Iterable[ProgressEvent]) -> List[ProgressEvent]
```

- `plan_progress` ist read-only und nutzt
  `scripts/lib/consistency/spec_plan.py::parse_task_ledgers:129-159` (lazy import,
  Muster `scripts/lib/plan_closeout.py:36-40`) plus `TASK_HEADER_RE` für den Titel.
  `plan_id = derive_plan_id(plan_path)` (`plan_identity.py:40`). Pro Task:
  `status = done` bei `complete`, sonst `running` bei `checked > 0`, sonst `pending`;
  `step=checked`, `total=total`, `percent=effective_percent(...)`, `source="plan"`.
  Fehlender Plan oder `OSError` → `[]`.
- `merge_sources`: Key = `event.key()`; explizite Events überschreiben die Projektion
  **vollständig** (kein Feld-Merge). Reihenfolge: Projektionsreihenfolge (Plan-Reihenfolge)
  zuerst, danach explizite Nur-Events sortiert nach
  `(plan_id or "", int aus r"(\d+)" in task_id oder inf, task_id)` (Natural-Sort,
  `task-2` vor `task-10`). Ein explizites Event ohne `plan_id` überschreibt daher
  **nicht** die Projektion `plan#task-N` desselben Tasks (dokumentiert; Aufrufer soll
  `--plan`/`--plan-id` mitgeben).

### 6.5 IC-5 — `scripts/lib/progress.py`: Rendering

```python
@dataclass(frozen=True)
class ProgressDisplayConfig:
    enabled: bool = True
    style: str = "auto"
    show_percent: bool = True
    update_interval_seconds: int = 15
    columns: Tuple[str, ...] = DEFAULT_COLUMNS
    findings: Tuple[str, ...] = ()

def resolve_display_config(config: Optional[dict]) -> ProgressDisplayConfig
def render_bar(percent: int, width: int = 20) -> str
def render_progress(events: Iterable[ProgressEvent], *,
                    style: str = "auto",
                    columns: Sequence[str] = DEFAULT_COLUMNS,
                    show_percent: bool = True,
                    labels: Optional[Mapping[str, str]] = None) -> str
```

- `resolve_display_config` liest `progress.display` (siehe §6.6), nie werfend; es ist
  der **Normalizer**: ungültige Werte → Defaults, unbekannte Spalten werden gefiltert,
  jedes Problem landet genau einmal als Finding in `findings`.
- `render_progress` filtert Spalten idempotent gegen `COLUMN_LABELS` (kein zweites
  Finding); `enabled` kennt die reine Render-Funktion nicht, diese Wirkung liegt im CLI.
- `render_bar` liefert **nur** die Klammer, z. B. `"[████████░░░░░░░░░░░░]"` (Breite 20,
  nur Blockzeichen); den Prozent-Suffix hängt `render_progress` an, abhängig von
  `show_percent`.
- `render_progress`:
  - `style == "off"` → `""`.
  - `auto`/`table`: bei `show_percent` Kopfzeile
    `**Progress: <p>% (<done>/<units>)**` mit `(done, units)` aus `totals` (§6.2);
    `units == 0` → `**Progress: 0%**`. Danach GFM-Tabelle mit `columns`.
  - `bar`: wie `table`, zusätzlich `render_bar(p)` als eigene Zeile (Prozent nur bei
    `show_percent`).
  - `text`: eine Zeile je Event `- <task> [<status>] <p>% — <scope> (impact: <impact>)`
    plus Gesamtzeile.
  - Leere Eventliste → `""` (backward-kompatibel).
  - `auto` enthält **nie** einen Balken: Client-Fähigkeiten sind provider-agnostisch
    nicht erkennbar; ein Balken ist opt-in (`bar`).
- Zellwerte: Zeilenumbrüche → Leerzeichen, `|` → `\|`, Kürzung auf `MAX_CELL_CHARS`;
  leere Werte → `—`. Die `scope`-Zelle ist `scope` bzw. `scope (impact: impact)`.
  Die `progress`-Zelle ist `<p>%` oder `<step>/<total> <unit>`.
- Spalten-Allowlist: nur `COLUMN_LABELS`-Keys sind erlaubt; `db`, `host`, `port`, `path`
  sind strukturell nicht darstellbar.

### 6.6 IC-6 — Konfiguration `progress.display.*`

```yaml
progress:
  # Pfad-Keys (dir, checkpoint-dir) bleiben unverändert; sie sind deprecated
  # Aliasse der artifact-locations-Matrix (artifact_migration.py:139-152).
  display:
    enabled: true                 # default true
    style: auto                   # auto | bar | table | text | off
    show-percent: true
    update-interval-seconds: 15   # advisory für den Aufrufer; die Library pollt nie
    table:
      columns: [task, agent, scope, status, progress]
```

- Mapping der Issue-Vorschlagskeys: `enabled→display.enabled`, `style→display.style`,
  `show_percent→display.show-percent`, `table.columns→display.table.columns`,
  `update_interval_seconds→display.update-interval-seconds`.
- Warum verschachtelt statt flach: der Top-Level-`progress`-Block ist heute Eigentum des
  Pfad-Resolvers (`progress_paths.py:41-43`) und seine Pfad-Keys sind deprecated
  (`artifact_migration.py:139-152`). Ein `display`-Subblock macht Eigentum und
  Migrationspfad eindeutig; flache Keys würden zwei Module denselben Block lesen lassen.
  (Offene Frage OQ-1, Default: verschachtelt.)
- **Schema (n12):** `progress.display` wird in `config/project-config.schema.json` unter
  `progress` ergänzt (der Block hat `additionalProperties: false`, `:3327-3342`). Es ist
  ein dokumentierter Default, kein materialisierter: `fill_defaults` füllt nur Top-Level-
  Felder und `dod.*` (`scripts/lib/config.py:1984-1985`, `:2019-2023`), daher bleibt
  `--fill-defaults` byte-identisch (AC-14, OQ-13).

### 6.7 IC-7 — CLI `scripts/sync.py`

```text
python3 scripts/sync.py --progress-report [PLAN] [--session-id ID] [--style STYLE]
python3 scripts/sync.py --progress-update --task ID (--session-id ID | --plan PATH | --plan-id ID)
                        [--status S] [--percent N] [--step N --total N] [--unit U]
                        [--title T] [--phase P] [--agent A]
                        [--system-scope TEXT] [--impact TEXT] [--details TEXT]
                        [--artifact PATH ...] [--eta TEXT]
```

- Registrierung in `_MODE_HANDLERS` (`scripts/sync.py:1056-1058`); `--session-id`
  (`:533-535`), `--plan`/`--plan-id` (`:538-544`), `--task` (`:559-562`), `--agent`
  (`:536-537`) existieren bereits und werden wiederverwendet. `--task` ist
  `nargs="*"`: `--progress-update` nutzt die erste ID (wie `--checkpoint`,
  `cli-reference.md:317`).
- **Mode-Exklusivität (M1):** neue `_validate_progress_flags(parser, args)`, aufgerufen
  in `main()` neben den bestehenden Validatoren (`sync.py:1107-1109`). Sie prüft gegen
  `_MODE_HANDLERS` (`sync.py:1019-1021`): sind Progress-Flags gesetzt und matcht ein
  weiterer Mode (oder beide Progress-Modes), ruft sie `parser.error(...)` →
  **Exit 2** (Usage), konsistent mit `_validate_optimize_flags` (`sync.py:207-233`).
  `_dispatch` bleibt first-match-wins (`sync.py:1094-1100`), wird aber für Progress-
  Kombinationen nie mehr stillschweigend ausgeführt.
- **Status-Vokabular (M2):** `--progress-update` akzeptiert `STATUSES` **und**
  `STATUS_ALIASES` (`in_progress`→`running`, `completed`→`done`, `timeout`→`failed`,
  Bindestrich wird zu `_` normalisiert). Unbekannt → Exit 1. Die Checkpoint-Menge
  (`checkpoint_record.py:35`) und die Status-Tabelle (`status-table.md:9`) bleiben
  unverändert; das Mapping ist einbahnig an der Progress-Grenze.
- **Scope (M4):** `--progress-update` ohne `--session-id` und ohne `--plan`/`--plan-id`
  → Exit 1. Mit `--plan` wird `derive_plan_id` genutzt (`plan_identity.py:40`).
- **`--plan`-Containment (n5) und Präzedenz (n6):** `--plan` muss in beiden
  Progress-Modes im Projektroot liegen (Muster `plan_ledger.py:251-263`), sonst Exit 1.
  `--plan-id` hat Vorrang vor `--plan` (wie `--checkpoint`, `cli-reference.md:306`,
  `sync.py:538-544`).
- `--progress-report` ohne Plan liest nur den Store (ohne `--session-id` aggregiert
  über alle `runs/*.json`, mit `--session-id` nur diese Datei); mit Plan merged es die
  Projektion. Ohne Plan und ohne Store → leere Ausgabe, Exit 0. Nicht vorhandener Plan
  → Exit 1 (Containment siehe oben).
- `--progress-update` ohne `--task` → Exit 1. Ungültiger Status/Prozent → Exit 1
  (Validierung vor jedem Write). Erfolgreicher Merge → Exit 0, Ausgabe der Kurzzeile.
  Lock-Timeout/Containment/Schema-Verweigerung → Warnung, Exit 0 (fail-soft, kein Write).
- **Exit-Code-Schichtung (n4):** 2 = argparse/Validator (Mode-Konflikt), 1 = Handler-
  Inputvalidierung (fehlende/ungültige Flag-Werte, fehlender Scope, Plan nicht vorhanden
  oder außerhalb des Roots), 0 = Lauf inkl. fail-soft Warnung. Bestehende Konvention:
  `sync.py:1067-1069`; Handler-Muster `plan_ledger.py:243-249`.
- Kein Provider-Flag, keine Provider-Erkennung: dieselben Argumente funktionieren für
  alle Provider.

## 7. Datenfluss

```
Orchestrator / Agent
  └─(1) progress-Event erzeugen
        → CLI --progress-update  oder  Lib merge_progress(...)
        → ProgressEvent (Allowlist)
        → Lock (<scope>.json.lock, O_EXCL)
        → <progress.dir>/runs/<scope>.json        [ein Writer, atomar, begrenzt]

Plan (Markdown, Checkboxen)
  └─(2) parse_task_ledgers (read-only)            [kein Write in die Plan-Datei]
        → ProgressEvent(source="plan")

(1) + (2) → merge_sources (explizit gewinnt je key)
          → totals/overall_percent → render_progress
          → stdout / Chat-Tabelle                [auto = Markdown, bar opt-in]
```

Persistenz: nur `runs/<scope>.json` ist neu. Die Plan-Datei bleibt human ledger +
`plan_ledger`-Writer; `.meta-viz/checkpoints/**` und `progress/current.md` bleiben
Recovery-/Menschen-Kanal; `.meta-viz/events.jsonl` bleibt Viz-Telemetrie.

## 8. Acceptance Criteria

Alle Kriterien sind provider-agnostisch (kein `if provider ==`), über die CLI oder die
Library beobachtbar und ohne echte Harness-UI testbar.

**AC-1357.1 (Record-Allowlist / metadata-only)** — Given ein Roh-Dict mit gültigen Feldern
plus `prompt`, `db_name`, `host`, `file_content`; When `ProgressEvent.from_dict(raw)` und
danach `to_dict()` läuft; Then enthält das Ergebnis exakt die Allowlist-Felder und keinen
der Zusatz-Keys; ein **fehlendes oder leeres** `task_id` → `None`. (IC-1)

**AC-1357.2 (effective_percent)** — Given Events mit `(percent=150)`, `(step=3,total=4)`,
`(status="done")`, `(status="running")`; When `effective_percent` läuft; Then `100`,
`75`, `100`, `None`. (IC-2)

**AC-1357.3 (Store-Roundtrip, atomar, tolerant)** — Given ein temporäres Projekt und eine
Scope-ID; When `merge_progress` zweimal mit demselben Event und einmal mit geändertem
`percent` läuft; Then existiert genau eine Datei `runs/<scope>.json` mit genau einem
Map-Eintrag und dem letzten Wert; When die Datei mit ungültigem JSON überschrieben wird;
Then liefert `read_progress` `[]` (plus Warnung) statt einer Exception, und
`merge_progress` behandelt sie wie leer und schreibt ein neues Event (Warnung, kein
Crash). (IC-3)

**AC-1357.4 (Single-Writer-Ownership)** — Given der Slice-1-Code; When ein Test alle
Schreibpfade prüft; Then schreibt nur `merge_progress` nach
`<progress.dir>/runs/*.json`; `scripts/lib/progress.py` schreibt **nicht** in
`progress/current.md`, `checkpoints/**` oder `.meta-viz/events.jsonl` (deren bestehende
Writer bleiben `CheckpointStore` `checkpoint.py:530-577` bzw.
`viz.py:875-929`); und die Plan-Datei wird ausschließlich von
`plan_ledger.update_plan_ledger` geschrieben. (IC-3/IC-4)

**AC-1357.5 (Plan-Projektion)** — Given ein Plan mit drei Tasks (4/4, 2/4, 0/2 Checkboxen);
When `plan_progress` läuft; Then drei Events mit `status=done|running|pending`,
`step/total=4/4|2/4|0/2`, `source="plan"` und dem aus dem Task-Header gelesenen Titel. (IC-4)

**AC-1357.6 (Merge-Präzedenz und Natural-Sort)** — Given Projektion `p#task-2` (50 %) und
explizites Event `p#task-2` (75 %); When `merge_sources` läuft; Then genau ein `task-2`
mit 75 %; ein explizites Event ohne `plan_id` erzeugt dagegen eine zweite Zeile
`task-2` (dokumentiertes Verhalten); Nur-Events `task-10`, `task-2` erscheinen in der
Reihenfolge `task-2`, `task-10`. (IC-4)

**AC-1357.7 (overall_percent und Kopfzeile)** — Given die drei Projektions-Events aus
AC-5; Then `overall_percent` = 60 % (6/10 checkbox-gewichtet) und die Kopfzeile lautet
`**Progress: 60% (6/10)**`; Given zusätzlich das explizite `p#task-2` mit
`step=3,total=4`; Then 70 % ((4+3+0)/10) und Kopfzeile `**Progress: 70% (7/10)**`. (IC-2/IC-5)

**AC-1357.8 (Generische Tabelle, keine Env-Identifikatoren)** — Given Events mit
`agent="developer"`, `scope="Auth subsystem"`, `impact="login flow"`; When
`render_progress(..., style="auto")` läuft; Then enthält die Ausgabe die Default-Spalten
`Task | Agent | System scope & impact | Status | Progress`, einen Prozent-Kopf und
keinen Treffer für `reqogniloom_`, `localhost`, `:54[0-9][0-9]`, `/home/`, `C:\\`,
`https?://`; `db`/`host`/`port` als konfigurierte Spalten werden verworfen. (IC-5)

**AC-1357.9 (Styles und Degradation)** — Given dieselben Events; Then
`style="auto"` enthält keinen Balken, `style="bar"` enthält `render_bar(...)`
(ohne Prozent-Suffix im Balken selbst), `style="text"` eine Zeile je Task,
`style="off"` den leeren String; mit `show_percent=False` fehlt der Prozent-Suffix auch
bei `bar`; leere Eventliste → `""` in allen Styles; ein Client, der nur Text rendert,
kann jede Ausgabe unverändert anzeigen (kein HTML, keine ANSI-Sequenzen). (IC-5)

**AC-1357.10 (Config-Defaults, Normalizer und CLI-Gate)** — Given `{}`; Then
`ProgressDisplayConfig(enabled=True, style="auto", show_percent=True,
update_interval_seconds=15, columns=DEFAULT_COLUMNS)`; Given `{"progress": {"display":
{"style": "bogus", "enabled": "yes", "table": {"columns": ["task", "db"]}}}}`; Then liefert
`resolve_display_config` `style="auto"`, `enabled=True`, `columns=("task",)` und genau
drei Findings (der Spaltenfilter läuft dort, `render_progress` filtert nur idempotent
nach); Given `style: off` bzw. `enabled: false`; Then gibt das CLI nichts aus (Exit 0) —
`enabled` wirkt auf CLI-Ebene, nicht in `render_progress`. (IC-5/IC-6)

**AC-1357.11 (CLI-Verträge, Mode-Exklusivität, Status-Aliase)** — Given ein temporäres
Projekt; When `--progress-report` ohne Plan/Store läuft; Then Exit 0, leere Ausgabe.
When `--progress-update --task task-1 --session-id s1 --status in_progress --percent 40
--system-scope "Auth"` läuft; Then Exit 0 und `status="running"` im Store. When
`--progress-update` ohne `--task`, ohne Scope (`--session-id`/`--plan`/`--plan-id`) oder
mit `--status bogus` läuft; Then Exit 1 ohne Write. When `--progress-update --checkpoint`
oder `--progress-report --progress-update` läuft; Then Exit 2 (Usage) ohne Write. When
`--progress-report missing.md` läuft; Then Exit 1. (IC-7)

**AC-1357.12 (Konsumenten-Simulation Orchestrator)** — Given ein Plan (4/4, 2/4, 0/2) und
eine Session `s1`; When der simulierte Orchestrator-Loop (a) den Plan reportet, (b) nach
Task 2 ein explizites Event `p#task-2` mit `step=3,total=4,scope="Auth subsystem",
agent="developer"` merged, (c) erneut reportet, (d) den Store mit ungültigem JSON
korrumpiert und erneut reportet; Then zeigt (a) 60 % mit drei Zeilen, (b)/(c) 70 % mit
Task-2 = 75 %, (d) fällt ohne Traceback auf die Plan-Projektion zurück (60 %) mit Exit 0.
(IC-2/3/4/5)

**AC-1357.13 (Provider-Agnostik, Quelltext-Guard)** — Given der Modul-Quelltext; Then
enthält `scripts/lib/progress.py` keinen Provider-Namen und kein `if provider ==`; When
dieselben Events unter jedem aktiven Provider-Namen in der Projekt-Config gerendert
werden; Then ist die Ausgabe byte-identisch (kein Provider-Input in die
Renderer-Signatur). Das ist ausdrücklich ein Guard, kein Verhaltenstest; das Verhalten
belegen AC-8/AC-9. (alle ICs)

**AC-1357.14 (Backward-Compatibility)** — Given ein Projekt ohne `progress.display` und
ohne Store; When der bestehende Sync/Validate/Checkpoints/`--fill-defaults` läuft; Then
sind alle Outputs und Dateien byte-identisch zu vorher; bestehende Tests
(`tests/test_plan_ledger.py`, `tests/test_progress_file*.py`) bleiben grün; ohne
Progress-Events ist die neue Ausgabe leer. (IC-3/IC-5)

**AC-1357.15 (Kontext-Budget / 32-KiB-Cap)** — Given die Default-Konfiguration; When der
always-on Entry-Kontext gerendert wird; Then enthält er keine Progress-Guidance
(Progress-Guidance liegt nur in der lazy `plan-ledger`-Rule,
`config/rules-presets.yaml:206-208`, Gate `:230-231`, und in der nicht geladenen
CLI-Referenz) und seine Byte-Größe ist unverändert gegenüber der gepinnten Baseline.
Bewusst ein Größen-Guard statt eines Hashes: der Cap (#1514) ist eine Größen- und keine
Inhaltsgrenze; ein Hash würde bei jeder unrelated Kontextänderung einen Rebaseline
erzwingen, ohne mehr zu schützen. (IC-6)

**AC-1357.16 (Concurrency, Lock, kein Lost Update)** — Given zwei Prozesse, die
gleichzeitig verschiedene Task-Keys in dieselbe `<scope>.json` mergen; When beide
`merge_progress` aufrufen; Then enthält die Datei beide Keys (Lock serialisiert das
Read-Modify-Write; Muster `checkpoint.py:571-577`); Given ein zurückgebliebenes Lockfile
mit mtime älter als 30 s; Then wird es nach Re-Stat entfernt und der Write gelingt;
Given ein dauerhaft gehaltenes Lock; Then schreibt der zweite Aufruf nichts, warnt und
gibt `0` zurück. (IC-3)

**AC-1357.17 (Scope-Pflicht statt Default-Bucket)** — Given `--progress-update` ohne
`--session-id` und ohne `--plan`/`--plan-id`; Then Exit 1 und kein Store-File; Given zwei
Updates mit `--session-id s1` bzw. `--session-id s2`; Then entstehen zwei getrennte
`runs/s1.json`/`runs/s2.json`; Given `--plan <path>`; Then ist der Scope der abgeleitete
`plan_id`; Given `--plan` außerhalb des Projektroots; Then Exit 1; Given `--plan` und
`--plan-id` gemeinsam; Then gewinnt `--plan-id`. (IC-3/IC-7)

**AC-1357.18 (Schema-Evolution und ts-Ordnung)** — Given eine Datei mit
`schema_version: 2` und einem unbekannten Feld; When ein Reader mit `SCHEMA_VERSION=1`
liest und merged; Then liefert `read_progress` die bekannten Events mit Warnung,
`merge_progress` gibt `0` zurück und die Datei bleibt byte-identisch (kein
Datenverlust); Given Events mit `ts="2026-12-09T10:00:00Z"` und
`ts="2026-12-09T11:00:00+00:00"`; Then gewinnt bei der Aggregation das 11-Uhr-Event
(parse-basierte, keine String-Ordnung); Given zwei Scope-Dateien mit gleichem Key und
gleichem `ts`; Then gewinnt deterministisch die lexikographisch größere Datei.
(IC-1/IC-3)

**AC-1357.19 (Path-Containment)** — Given ein symlinktes `runs/<scope>.json`, das aus dem
Progress-Verzeichnis herauszeigt; When `merge_progress` läuft; Then warnt es, gibt `0`
zurück und das Ziel außerhalb bleibt unverändert (Muster `checkpoint.py:552-561`). (IC-3)

## 9. Offene Fragen + Risiken

| ID | Frage | Default (bis Entscheidung) |
|---|---|---|
| OQ-1 | Flache Issue-Keys `progress.enabled/...` oder verschachtelt `progress.display.*`? | Verschachtelt (§6.6); Mapping dokumentiert. |
| OQ-2 | Ein `state.json` oder eine Datei je Session? | **Entschieden (M4):** eine Datei je Scope (`runs/<scope>.json`), Scope aus `--session-id` oder Plan; kein `default`-Bucket. |
| OQ-3 | Explizites Event überschreibt Projektion oder merged Felder? | Voll-Override je Key; kein Feld-Merge. |
| OQ-4 | Snapshot-JSON oder append-only JSONL? | Snapshot (begrenzt, kein Compaction-Rotation nötig). |
| OQ-5 | Rich UI / Progress-Bar automatisch erkennen? | Nein; `auto` = Markdown, `bar` opt-in. |
| OQ-6 | Default-on? | `progress.display.enabled: true`; Ausgabe erscheint nur, wenn der Aufrufer das CLI nutzt. |
| OQ-7 | Agent-Spalte aus dem Plan lesen? | Nein in Slice 1 (kein Zugriff auf privaten Plan-Parser); explizites Event kann sie setzen. |
| OQ-8 | Retention/Cleanup der `runs/`-Dateien? | Keep (ephemeral, gitignored); Cleanup ist #1279/Store-Policy. |
| OQ-9 | Hat `update-interval-seconds` eine technische Wirkung? | Nur advisory für den Aufrufer; die Library pollt/schläft nie. |
| OQ-10 | Soll die `plan-ledger`-Rule den Report an jedem BARRIER verlangen? | Ja, eine kurze Pflichtzeile in Slice 1; keine always-on Rule. Die Zeile stellt klar: der Store ist reine Anzeige/Projektion, **keine** Recovery-Quelle (`rules/1-generic/plan-ledger.md:42-44`). |
| OQ-11 | Lock-Implementierung mit Viz/Checkpoint vereinheitlichen? | Slice 1 dupliziert das kleine O_EXCL-Muster in `progress.py`; Vereinheitlichung (shared `file_lock`) als Folge-Issue, um keinen Rebaseline in `viz.py`/`checkpoint.py` auszulösen. |
| OQ-12 | Gemischte Einheiten-Basis normalisieren (m5)? | Nein, dokumentiert; `--total` macht Gewichte plan-vergleichbar. |
| OQ-13 | Wird `progress.display` von `--fill-defaults` materialisiert (n12)? | Nein: dokumentierter Default; `fill_defaults` füllt nur Top-Level und `dod.*` (`scripts/lib/config.py:1984-1985`, `:2019-2023`). |

Risiken:

- **Env-spezifische Freitexte sind nicht vollständig verhinderbar** (R1): Die Spalten-
  Allowlist verhindert DB/Host/Port-Spalten, aber `scope`/`details` bleiben Freitext.
  Das ist eine Konvention, keine Security Boundary; Default-Spalten schließen `details`
  aus, und Zellwerte werden gekürzt.
- **Scope-Kollision** (R2, verschärft): Ohne ID wäre der Default-Bucket für alle Läufe
  derselben Datei gleich. Deshalb ist die ID jetzt Pflicht (§6.3); ein gleicher
  `--session-id` in zwei Orchestrator-Instanzen bleibt möglich und wird durch das Lock
  nur serialisiert, nicht getrennt. Caller muss eindeutige IDs verwenden.
- **Drift Plan ↔ explizite Events** (R3): durch Quellen-Präzedenz, `source`-Feld und
  AC-6/AC-12 gepinnt; die Plan-Datei bleibt führend für Plan-Tasks.
- **CLI-Flag-Überladung** (`--status`, `--task`, `--plan`, `--session-id`) (R4):
  Mode-Exklusivität (M1) + Alias-Mapping (M2) + Tests pinnen jede Kombination.
- **Plan-Format-Drift** durch #1004 (R5): Die Projektion hängt nur an
  `TASK_HEADER_RE` und führenden Checkboxen (`spec_plan.py:129-159`), nicht an Phasen/PR-
  Feldern; ein Formatwechsel dort ist ein bewusster Follow-up.
- **Kontext-Budget** (R6): Slice 1 fügt keine always-on Rule hinzu; Verifikation AC-15.
- **Schema-Evolution** (R7): durch den `schema_version`-Gate (M5) abgefangen; jede
  Schemaänderung muss `SCHEMA_VERSION` erhöhen.
- **Lock-Fenster** (R8, n11): bewusst fail-soft ohne Write; kein Lost Update, aber ein
  verschobener Update. Stale-Schwelle 30 s vs. Retry-Fenster 10×0,1 s = 1 s: Nach einem
  Crash bleibt das Lockfile bis zu 30 s liegen, jeder Aufrufer gibt nach ~1 s auf. Das
  ist akzeptiert (Default bleibt); der Aufrufer wiederholt den Report.

### ADR-Kurzfassung (signifikante Entscheidungen)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| ADR-1 | Progress braucht begrenzten, metadata-only Zustand; Viz ist default aus | Snapshot-JSON je Scope unter `progress/runs/` statt JSONL/Viz-Log | Keine Historie; begrenzte Größe; atomar; ein Writer |
| ADR-2 | Die Plan-Datei hat bereits einen Writer | Plan-Checkboxen sind nur read-only Projektion | Konstruktiv kein Drift; granulär nur auf Checkbox-Ebene |
| ADR-3 | `progress`-Block ist vom Pfad-Resolver belegt und deprecated | Anzeige unter `progress.display.*` | Eindeutiges Eigentum; Issue-Keys gemappt |
| ADR-4 | Keine provider-agnostische Rich-UI-Erkennung | `auto` = Markdown + Prozent; Balken opt-in | Graceful Degradation per Default |
| ADR-5 | „One writer per file" und parallele Prozesse | Ein Writer je Datei, aber Read-Modify-Write unter O_EXCL-Lock (Muster `viz.py:826-854`, Präzedenz `checkpoint.py:571-577`); kein lock-freier Fallback | Kein Lost Update; Lock-Timeout verschiebt statt verliert; Worker emittieren weiterhin nur über den Orchestrator (Konvention) |
| ADR-6 | Ein älterer Checkout darf neuere Daten nicht zerstören | `schema_version`-Gate: neuer/unbekannt → kein Write | Kein Downgrade-Datenverlust; jede Schemaänderung bumpt die Version |
| ADR-7 | Task-Keys sind nur pro Plan eindeutig | Scope aus Session/Plan, Key `plan_id#task-N` via `make_task_ref` | Zwei Läufe mischen nicht mehr; Identität ist G-03-kompatibel |

## 10. Traceability: AC → IC

| AC | IC |
|---|---|
| 1, 2 | IC-1, IC-2 |
| 3, 4, 16, 17, 19 | IC-3 |
| 5, 6 | IC-4 |
| 7, 8, 9 | IC-2, IC-5 |
| 10 | IC-5, IC-6 |
| 11, 12 | IC-1–IC-7 |
| 13 | IC-1–IC-7 |
| 14 | IC-3, IC-5 |
| 15 | IC-6 (Rule-Kanal) |
| 18 | IC-1, IC-3 |

## 11. Vorgeschlagener PR-Split

| PR | Titel (Conventional Commit) | Inhalt | Größe |
|---|---|---|---|
| 1 | `feat(progress): add progress record store with locked single-writer persistence` | `scripts/lib/progress.py` (Record, Kennzahlen, Store, Lock, Schema-Gate, Containment), `tests/test_progress_records.py`, `tests/test_progress_store.py` | M |
| 2 | `feat(progress): render progress and project plan checkboxes into the CLI` | Plan-Projektion/Merge, Renderer, Config-Resolver, `scripts/sync.py` (Args, Validatoren, Handler), `rules/1-generic/plan-ledger.md` (kurzer Progress-Absatz), `docs/api/cli-reference.md`, `CHANGELOG.md`/`VERSION`, `tests/test_progress_plan_projection.py`, `tests/test_progress_render.py`, `tests/test_progress_cli.py` | L |

Gesamt Slice 1: L, 11 Dateien (3 + 8), PR 1 M und PR 2 L. PR 2 hängt sequentiell von
PR 1 ab (dieselbe Datei `progress.py`) — unabhängig reviewbar, nicht unabhängig
mergebar. Deferred: Template-/Chat-Push-Integration über Provider-Capabilities,
Admin-UI-Sicht, `progress.update` als natives Tool (Hook-Kernel), globales Board,
Lock-Vereinheitlichung (OQ-11).

## 12. Trace-Anker

spec-id: SPEC-progress-reporting-2026-12-09

## 13. Review-Einarbeitung Runde 1 (Rev. 2)

Review-Quelle: `.tmp/specs/reviews-2026-12-09/review-1357.md` (Verdict NEEDS REVISION,
6 major, 12 minor, 3 info, 0 blocker). Das Review bestätigte 40/40 file:line-Referenzen
und verlangte eine Pfad-Korrektur (`.meta-config/project.yaml:317-320`), die übernommen
ist. Alle majors sind eingearbeitet:

| Finding | Schwere | Einarbeitung | Ort / Begründung |
|---|---|---|---|
| **M1** Mode-Exklusivität | major | **eingearbeitet** | §6.7: `_validate_progress_flags` gegen `_MODE_HANDLERS` (`sync.py:1019-1021`, `:1094-1100`), Aufruf in `main()` (`:1107-1109`), Exit 2 via `parser.error` (Muster `_validate_optimize_flags`, `:207-233`). AC-11. |
| **M2** Status-Vokabular | major | **eingearbeitet** | §6.1 `STATUS_ALIASES` + `normalize_status`; §6.7 Mapping-Erklärung; AC-11 (`in_progress`→`running`). Checkpoint- und Status-Tabellen-Vokabular bleiben unverändert. |
| **M3** Lost Update ohne Lock | major | **eingearbeitet** | §6.3 O_EXCL-Lock um Read-Modify-Write (Muster `viz.py:826-854`, Präzedenz `checkpoint.py:571-577`), kein lock-freier Fallback; ADR-5; AC-16 (Multi-Prozess, Stale-Lock, Timeout). |
| **M4** Default-Scope kollidiert | major | **eingearbeitet** | §6.3 `resolve_scope_id` ohne `default`-Bucket; §6.7 Scope-Pflicht für Writes; AC-17; R2 verschärft; OQ-2 entschieden. |
| **M5** Schema-Evolution überschreibt neuere Daten | major | **eingearbeitet** | §6.3 `schema_version`-Gate (kein Write bei neuer/unbekannt); ADR-6; AC-18 inkl. `ts`-Parse-Ordnung (m6). |
| **M6** AC-1-Wortlaut | major | **eingearbeitet** | §8 AC-1357.1: „fehlendes oder leeres `task_id` → `None``, deckungsgleich mit IC-1. |
| m1 Spaltenfilter/`enabled` | minor | **eingearbeitet** | §6.5: Resolver ist Normalizer, Renderer filtert idempotent; AC-10 trennt Resolver- und CLI-Ebene. |
| m2 Balken-Prozent | minor | **eingearbeitet** | §6.5 `render_bar` ohne Prozent; AC-9 prüft `show_percent=False` für `bar`. |
| m3 `<done>` undefiniert | minor | **eingearbeitet** | §6.2 `totals()` und §6.5 Kopfzeilen-Formel; AC-7 pinnt `(6/10)`/`(7/10)`. |
| m4 Natural-Sort | minor | **eingearbeitet** | §6.4 exakte Sortierformel; AC-6 pinnt `task-2` vor `task-10`. |
| m5 Gemischte Einheiten | minor | **teilweise** | Dokumentiert in §6.2 + OQ-12, keine Normalisierung: sie bräuchte Feld-Merge/Gewichts-Carry-over und würde OQ-3 (Voll-Override) verletzen. `--total` ist der explizite Ausweg. |
| m6 `ts`-Format | minor | **eingearbeitet** | §6.1 exakt `datetime.now(timezone.utc).isoformat()` (`+00:00`, wie `viz.py:894`), Parse statt String-Vergleich; AC-18. |
| m7 Symlink-Containment | minor | **eingearbeitet** | §6.3 `resolve().relative_to()` vor dem Write (Muster `checkpoint.py:552-561`); AC-19. |
| m8 mehrfache Pfad-Auflösung | minor | **eingearbeitet** | §6.3 optionaler `progress_root`; CLI löst einmal auf; Library-Aufruf zahlt eine Auflösung. |
| m9 Validierung im Merge | minor | **eingearbeitet** | §6.3 `merge_progress` ruft `validate_event`, loggt, normalisiert; nie werfend. |
| m10 #682/#721 fehlen | minor | **eingearbeitet** | Header „Verwandt" + §3: #682 (closed #689), PR #721 (merged); Referenzen `checkpoint.py:508`, `:571-577`, `providers.py:77`. |
| m11 dritter Store in der Rule einordnen | minor | **eingearbeitet** | OQ-10: Rule-Zeile stellt klar „Anzeige/Projektion, keine Recovery-Quelle" (Abgrenzung zu `plan-ledger.md:42-44`). |
| m12 Dateizahl/PR-Balance | minor | **eingearbeitet** | §4/§11: 11 Dateien; PR 1 = IC-1–3 + 2 Tests, PR 2 = IC-4–7 + 3 Tests + Docs. |
| i1 tautologischer Provider-Test | info | **eingearbeitet** | AC-13 heißt jetzt „Quelltext-Guard"; Verhalten belegen AC-8/9. |
| i2 Store ist clone-lokal | info | **eingearbeitet** | §1.2: „runtime-lokal, nicht über Clones portierbar". |
| i3 Hash statt collect_rule_sources | info | **teilweise** | AC-15 pinnt die gerenderte Entry-Größe als Größen-Guard, aber bewusst ohne Hash: der Cap ist eine Größen-, keine Inhaltsgrenze; ein Hash würde jeden unrelated Rebaseline erzwingen. |

## 14. Review-Einarbeitung Runde 2 (Rev. 3)

Review-Quelle: `.tmp/specs/reviews-2026-12-09/review-1357-r2.md` (APPROVE WITH NITS:
0 blocker, 0 major, 12 minor, 4 info). Alle n-Findings sind Klarstellungen; keine
Architekturentscheidung wurde geändert. Zusätzlich aus Review §4: die m5-Begründung
in §6.2 ist abgeschwächt; i3 bleibt als Größen-Guard (dort akzeptiert).

| Finding | Einarbeitung | Ort / Begründung |
|---|---|---|
| n1 AC-4 falsch gegen Ist-Code | **eingearbeitet** | AC-4: „`progress.py` schreibt nicht …"; bestehende Writer `checkpoint.py:530-577` und `viz.py:875-929` sind explizit ausgenommen. |
| n2 unparsebares Store-JSON | **eingearbeitet** | §6.3: unparsebar → wie leer + Warnung + Überschreiben; nur ein parsebares `schema_version > SCHEMA_VERSION` verweigert den Write. AC-3/AC-18. |
| n3 `progress_root` nicht durchgängig | **eingearbeitet** | §6.3: `scope_file` nimmt `progress_root`; `progress_dir` bleibt der einzige Resolver und wird bei bekanntem Root nicht aufgerufen. |
| n4 Exit-Codes 1 vs. 2 | **dokumentiert (Default bleibt)** | §6.7: 2 = argparse/Validator, 1 = Handler-Input, 0 = Lauf. Bestehende Konvention `sync.py:1067-1069`, `plan_ledger.py:243-249`; eine Vereinheitlichung auf 2 wiche von der Handler-Konvention ab. |
| n5 Containment nur Report | **eingearbeitet** | §6.7: `--plan` in beiden Progress-Modes im Projektroot (Muster `plan_ledger.py:251-263`); AC-17. |
| n6 `--plan` vs. `--plan-id` | **eingearbeitet** | §6.7: `--plan-id` gewinnt (wie `--checkpoint`, `cli-reference.md:306`, `sync.py:538-544`); AC-17. |
| n7 Tie-Break `key()` wirkungslos | **eingearbeitet** | §6.3: Tie-Break `scope_id`, dann Dateiname lexikographisch absteigend; AC-18. |
| n8 PR 2 realistisch L | **eingearbeitet** | §4/§11: PR 1 M, PR 2 L; Slice 1 bleibt gesamt L. |
| n9 Status-Schichtung | **eingearbeitet** | §6.3: tolerate-on-read, strict-on-input, `merge_progress` loggt und schreibt normalisiert. |
| n10 `merge_progress -> int` ambig | **dokumentiert (Default bleibt)** | §6.3: `int` = Anzahl geschriebener Events; `0` = kein Write, Grund nur an der Warnung; bewusst kein negativer Code. |
| n11 Lock-Fenster 30 s vs. 1 s | **dokumentiert (Default bleibt)** | R8: nach Crash bis 30 s blockiert, Aufrufer gibt nach ~1 s auf und wiederholt; kein Lost Update. |
| n12 `--fill-defaults` | **eingearbeitet** | §6.6: Schema-Eintrag, aber kein materialisierter Default (`config.py:1984-1985`, `:2019-2023`); AC-14 um `--fill-defaults` erweitert, OQ-13. |
