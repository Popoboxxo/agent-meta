---
pipeline_stages:
  implement: 1   # Stage `implement` -> Execution-Map-Schritt 1 (developer); Schritte 1-10 sind Implementierungs-Tasks
status: geplant
date: 2026-12-09
rev: 1
spec-id: SPEC-progress-reporting-2026-12-09
klasse: L (Slice 1: 2 PRs, 13 Dateien)
issue: "#1357"
refs:
  - "#1279"
  - "#1004"
  - "#681"
  - "#1514"
  - "#1256"
  - "#1257"
---

# Provider-agnostic Progress Reporting (#1357) Implementation Plan

> Status: **geplant**, Rev. 1. Spec: **APPROVED** Rev. 3 (2026-12-09), Review Runde 2: APPROVE WITH NITS
> (`.tmp/specs/reviews-2026-12-09/review-1357-r2.md`).
> Kein Worktree (`isolation: "worktree"` verboten). Keine Implementierung, kein Branch und kein Commit durch den Planner.

**Goal:** Ein provider-agnostischer Progress-Vertrag für Tasks und Plan-Umsetzung: ein metadata-only `ProgressEvent`-Record, ein Store mit genau einem Writer je Scope-Datei unter O_EXCL-Lock, eine reine Render-Funktion (Markdown-Tabelle, opt-in Balken, Textzeilen), eine read-only Plan-Projektion aus den bestehenden Checkbox-Parsern und die CLI-Modes `--progress-report` / `--progress-update`.

**Architecture:** Neue Leaf-Bibliothek `scripts/lib/progress.py` (nur Stdlib; nutzt `lib.io.write_atomic`, `lib.progress_paths.resolve_progress_paths`, `lib.plan_identity` und lazy `lib.consistency.spec_plan.parse_task_ledgers`). Persistenz ist ein Snapshot-JSON je Scope: `<progress.dir>/runs/<safe_scope_id>.json` mit `{"schema_version", "scope_id", "updated_at", "events": {<key>: <event>}}`. Ein Writer (`merge_progress`) hält ein O_EXCL-Lockfile über Read-Modify-Write. Die Plan-Datei bleibt beim `plan_ledger`-Writer, `progress/current.md` beim `CheckpointStore`, das Viz-Log bei den Viz-Writern.

**Tech Stack:** Python 3.9-kompatibel (Stdlib + PyYAML nur über bestehende Module), pytest, Markdown/GFM.

**Spec:** .tmp/specs/2026-12-09-progress-reporting-1357-spec.md
> spec-id: `SPEC-progress-reporting-2026-12-09`; Publikationsziel: `docs/specs/2026-12-09-progress-reporting-1357-spec.md`.
> Dieses Plan-Artefakt liegt während der Erstellung unter `.tmp/plans/` (Subagent-Schreibgrenze); Publikationsziel: `docs/plans/2026-12-09-progress-reporting-1357-plan.md`.

**Estimated effort:** Gesamt Slice 1 = L (Spec §4/§11). PR 1 = M, PR 2 = L. Die konkrete Aufwandsschätzung je Task liefert die Rolle `effort-estimator` bei der Ausführung; hier wird nur die Spec-Größe referenziert.

## Global Constraints

- **Provider-agnostisch:** kein `if provider ==`, kein Provider-Name als Literal in `scripts/lib/progress.py` (AC-13). Provider-Unterschiede sind in diesem Feature strukturell nicht nötig; die Renderer-Signatur nimmt keinen Provider-Input.
- **Python 3.9-Kompatibilität:** `from __future__ import annotations` in `progress.py`; nur `typing.Optional/Tuple/List/Mapping/Iterable/Sequence`; **kein** PEP-604 (`X | Y`), kein `datetime.UTC`, kein `zip(strict=)`, kein `Path.is_relative_to` als Pflicht (Containment über `resolve().relative_to()` + `ValueError`, Muster `checkpoint.py:552-561`).
- **Nur Stdlib** in `progress.py` (Plus repo-eigene Module: `lib.io`, `lib.progress_paths`, `lib.plan_identity`, lazy `lib.consistency.spec_plan`).
- **One writer per file:** nur `merge_progress` schreibt `<progress.dir>/runs/*.json`. `progress.py` schreibt **nicht** in `progress/current.md`, `.meta-viz/checkpoints/**` oder `.meta-viz/events.jsonl`; deren Writer bleiben `CheckpointStore` (`checkpoint.py:530-577`) und `viz.py:875-929`. Die Plan-Datei schreibt weiterhin ausschließlich `plan_ledger.update_plan_ledger` (`plan_ledger.py:96-110`, AC-4).
- **O_EXCL-Lock über Read + Modify + Write**, Stale-Expiry 30 s mit Re-Stat vor `unlink`, 10 Versuche à 0,1 s (Muster `viz.py:826-854`). Kein lock-freier Fallback: Timeout = kein Write, Warnung, Rückgabe `0`.
- **Schema-Gate:** `schema_version` fehlt → 1; `int` und `<= SCHEMA_VERSION` → merge; `int` und `> SCHEMA_VERSION` oder kein `int` → kein Write, Warnung, `0`. Unparsebares JSON ist davon getrennt: wie leer behandeln, Warnung, neuen Stand schreiben (n2).
- **Scope-Pflicht:** kein Default-Bucket. `--progress-update` verlangt `--session-id` oder `--plan`/`--plan-id`; die Library warnt und schreibt nichts ohne Scope.
- **Path-Containment vor jedem Write:** `target.resolve().relative_to(root.resolve())`, sonst Warnung, `0`, kein Write.
- **Kein always-on Rule-Text (32-KiB-Cap, #1514):** Progress-Guidance kommt nur in die bereits lazy geladene `plan-ledger`-Rule (`config/rules-presets.yaml:206-208`, Gate `:230-231`) und in die nicht in den Agenten-Kontext geladene `docs/api/cli-reference.md`.
- **Tests:** gezielt je Datei, immer mit externem Basetemp:
  `python3 -m pytest <testdatei> --basetemp=/var/tmp/pytest-agent-meta -q`.
  Die volle Suite und `python3 scripts/sync.py --validate` laufen **nur in CI**, nie lokal als Task-Gate.
- **`VERSION` bleibt unverändert.** Ein Versionsbump erzeugt Rebaseline-Artefakte (gerenderte Versionszeilen in Kontextdateien und `standalone/**`) und würde AC-14 („byte-identisch ohne Progress-Konfiguration") verletzen. `CHANGELOG.md` erhält den `[Unreleased]`-Eintrag; die Version setzt der Release-Pfad.
- **Abweichung zu Spec §11 (Dateizahl):** 13 statt 11 Dateien, weil (a) `config/project-config.schema.json` nach IC-6/n12 zwingend geändert werden muss und (b) zwei bestehende Test-Ratchets (`tests/test_progress_ledger_conventions.py` für AC-13, `tests/test_progress_cli.py` für den Doku-Pin) statt neuer Dateien erweitert werden. `VERSION` ist bewusst nicht enthalten.

## PR Split

| PR | Branch | Titel | Inhalt | Größe | Abhängigkeit |
|---|---|---|---|---|---|
| 1 | `feat/progress-store-1357` | `feat(progress): add progress record store with locked single-writer persistence` | IC-1, IC-2, IC-3: `scripts/lib/progress.py` (Record, Kennzahlen, Store, Lock, Schema-Gate, Containment), `tests/test_progress_records.py`, `tests/test_progress_store.py`, `tests/test_progress_ledger_conventions.py` | M | keine |
| 2 | `feat/progress-render-cli-1357` | `feat(progress): render progress and project plan checkboxes into the CLI` | IC-4, IC-5, IC-6, IC-7: `scripts/lib/progress.py` erweitert, `scripts/sync.py`, `config/project-config.schema.json`, `rules/1-generic/plan-ledger.md`, `docs/api/cli-reference.md`, `CHANGELOG.md`, `tests/test_progress_plan_projection.py`, `tests/test_progress_render.py`, `tests/test_progress_cli.py` | L | **sequentiell nach PR 1** (dieselbe Datei `progress.py`); PR 2 wird nach dem Merge von PR 1 auf `main` rebased |

Beide PRs sind unabhängig reviewbar, aber PR 2 ist nicht unabhängig von PR 1 mergebar. Branch-Guard: Feature-Branches, nie direkt auf `main`.

## File Structure

- Create: `scripts/lib/progress.py` — Progress-Record (IC-1), Kennzahlen (IC-2), Store/Lock/Schema-Gate/Containment (IC-3); in PR 2 erweitert um Plan-Projektion/Merge (IC-4), Rendering (IC-5) und Display-Config (IC-6).
- Create: `tests/test_progress_records.py` — Pins für IC-1/IC-2 (PR 1).
- Create: `tests/test_progress_store.py` — Pins für IC-3 inkl. Lock, Schema-Gate, Aggregation, Containment (PR 1).
- Modify: `tests/test_progress_ledger_conventions.py` — `"progress"` in `_NEW_MODULES` aufnehmen; aktiviert die bestehenden Guards für `from __future__ import annotations`, PEP-604 und Provider-Literal (AC-13).
- Modify: `scripts/lib/progress.py` — PR-2-Erweiterung (dieselbe Datei, sequentiell nach PR 1).
- Modify: `scripts/sync.py` — neue Flags, `_validate_progress_flags`, `_handle_progress_report`, `_handle_progress_update`, `_MODE_HANDLERS`-Einträge (IC-7).
- Modify: `config/project-config.schema.json` — `progress.display`-Block unter `progress` (IC-6, n12).
- Modify: `rules/1-generic/plan-ledger.md` — kurzer Progress-Absatz in der lazy Rule (AC-15; keine always-on Rule).
- Modify: `docs/api/cli-reference.md` — Abschnitt „Progress Reporting" mit Flag-Tabelle und Exit-Codes (wird nicht in den Agenten-Kontext geladen).
- Modify: `CHANGELOG.md` — `[Unreleased]`-Eintrag. `VERSION` bleibt unverändert (Global Constraints).
- Create: `tests/test_progress_plan_projection.py` — Pins für IC-4 (PR 2).
- Create: `tests/test_progress_render.py` — Pins für IC-5/IC-6 (PR 2).
- Create: `tests/test_progress_cli.py` — Pins für IC-7 inkl. Mode-Exklusivität, Exit-Codes, Konsumenten-Simulation und Doku-Pin (PR 2).

## Execution Map

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | ProgressEvent-Record mit Allowlist | developer | — | AC-1, AC-18 (ts-Anteil); `tests/test_progress_records.py` 8 passed |
| 2 | Kennzahlen (percent, units, totals, overall) | developer | 1 | AC-2, AC-7 (Kennzahlen); 15 passed in `test_progress_records.py` |
| 3 | Store-Pfade und Scope-IDs | developer | 1 | AC-17 (Scope/Pfad); `tests/test_progress_store.py` 5 passed |
| 4 | Snapshot Merge/Read, Korrupt-Toleranz, Ownership | senior-developer | 3 | AC-3, AC-4, AC-17 (Library); 10 passed in `test_progress_store.py` |
| 5 | Schema-Gate, ts-Aggregation, Status-Schichtung | senior-developer | 4 | AC-18; 14 passed in `test_progress_store.py` |
| 6 | O_EXCL-Lock, Concurrency, Symlink-Containment | senior-developer | 5 | AC-16, AC-19; 19 passed in `test_progress_store.py` |
| 7 | Plan-Projektion und Quellen-Merge | developer | 6 (PR 1 gemergt) | AC-5, AC-6; `tests/test_progress_plan_projection.py` 7 passed |
| 8 | Renderer (Tabelle, Balken, Text) | developer | 7 | AC-7 (Kopfzeile), AC-8, AC-9; `tests/test_progress_render.py` 11 passed |
| 9 | Display-Config-Resolver und Schema | developer | 8 | AC-10 (Resolver); 17 passed in `test_progress_render.py` |
| 10 | CLI-Flags, Validator, Handler, Registry | senior-developer | 9 | AC-10 (CLI-Gate), AC-11, AC-12, AC-17 (CLI); `tests/test_progress_cli.py` 14 passed |
| 11 | Lazy-Rule-Zeile, CLI-Referenz, CHANGELOG | documenter | 10 | AC-15, Doku-Pin; 15 passed in `tests/test_progress_cli.py` |

## Interfaces & Contracts

Konvention: `from __future__ import annotations`; `typing.Optional/Tuple/List/Mapping/Iterable/Sequence`; nur Stdlib.

### IC-1 — Record-Schema (`scripts/lib/progress.py`)

```python
SCHEMA_VERSION = 1
STATE_SUBDIR = "runs"                    # <progress_dir>/runs/<scope>.json
STATUSES = ("pending", "running", "blocked", "done", "failed")
STATUS_ALIASES = {"in_progress": "running", "completed": "done", "timeout": "failed"}
STYLES = ("auto", "bar", "table", "text", "off")
DEFAULT_COLUMNS = ("task", "agent", "scope", "status", "progress")
COLUMN_LABELS = {
    "task": "Task", "agent": "Agent", "scope": "System scope & impact",
    "status": "Status", "progress": "Progress",
}
MAX_FIELD_CHARS = 500
MAX_CELL_CHARS = 120
MAX_ARTIFACTS = 20

def normalize_status(raw: object) -> str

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
    ts: str = ""

    def key(self) -> str                # make_task_ref(plan_id, task_id) or task_id
    def to_dict(self) -> dict           # exakt die 17 Allowlist-Felder
    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> Optional["ProgressEvent"]
```

Vertrag:
- `to_dict()` emittiert **exakt** diese 17 Felder (Reihenfolge = Deklarationsreihenfolge); `artifacts` als `list[str]` (JSON-nativ).
- `from_dict()` verwirft unbekannte Keys (Allowlist), akzeptiert nur `Mapping`; fehlendes/leeres `task_id` → `None`; Status über `normalize_status`; `percent/step/total` nur für `int` (kein `bool`), `percent` geklemmt 0..100, `step/total` auf `>= 0` geklemmt; String-Felder nur bei `str`, getrimmt? Nein: nur auf `MAX_FIELD_CHARS` gekürzt (Whitespace bleibt Inhalt); `artifacts` auf `MAX_ARTIFACTS` und je Eintrag auf `MAX_FIELD_CHARS`; `source` nur `"explicit"`/`"plan"`, sonst `"explicit"`; `ts` als String übernommen (Parse erst bei Ordnung/Aggregation).
- `normalize_status`: `strip().lower().replace("-", "_")`, dann `STATUS_ALIASES`, unbekannt → `"running"`.
- `key()`: `make_task_ref(plan_id, task_id) or task_id` (`plan_identity.py:76-86`).

### IC-2 — Kennzahlen

```python
def effective_percent(event: ProgressEvent) -> Optional[int]
def event_units(event: ProgressEvent) -> int
def totals(events: Iterable[ProgressEvent]) -> Tuple[int, int]   # (done, units)
def overall_percent(events: Iterable[ProgressEvent]) -> int
def validate_event(event: ProgressEvent) -> List[str]
```

- `effective_percent`: explizites `percent` (geklemmt) gewinnt; sonst `total > 0` → `round(100 * (step or 0) / total)` (geklemmt 0..100); sonst Status-Map `done=100`, `pending|blocked|failed=0`, `running=None`.
- `event_units`: `total` bei `total > 0`; sonst `100`, wenn `effective_percent` nicht `None`; sonst `0`.
- `totals`: `units = Σ event_units`; `done = round(Σ(percent_i * units_i / 100))` mit `percent_i = effective_percent(event) or 0`. Gemischte Einheiten-Basis ist dokumentiert (Spec §6.2/OQ-12): reine Prozent-Events wiegen 100 Einheiten; plan-vergleichbare Gewichte gibt der Aufrufer über `--total`.
- `overall_percent`: `units == 0` → `0`; sonst `round(100 * done / units)`.
- `validate_event` Findings exakt: `"task_id-empty"`, `"status-unknown"`, `"percent-out-of-range"`, `"step-gt-total"`, `"field-too-long"`.

### IC-3 — Store

```python
LOCK_STALE_SECONDS = 30
LOCK_RETRIES = 10
LOCK_DELAY = 0.1

def progress_dir(project_root: Path, config: Optional[dict] = None) -> Path
def safe_scope_id(value: str) -> str
def resolve_scope_id(*, session_id: Optional[str], plan_id: Optional[str]) -> Optional[str]
def scope_file(project_root: Path, scope_id: str, config: Optional[dict] = None,
               progress_root: Optional[Path] = None) -> Path
def merge_progress(project_root: Path, events: Iterable[ProgressEvent], *,
                   scope_id: Optional[str] = None, session_id: Optional[str] = None,
                   plan_id: Optional[str] = None, config: Optional[dict] = None,
                   progress_root: Optional[Path] = None, log: object = None) -> int
def read_progress(project_root: Path, *, scope_id: Optional[str] = None,
                  config: Optional[dict] = None,
                  progress_root: Optional[Path] = None) -> List[ProgressEvent]
```

Dateiformat (Snapshot, Map statt Liste):

```json
{"schema_version": 1, "scope_id": "orch-42", "updated_at": "2026-12-09T12:00:00.123456+00:00",
 "events": {"p#task-1": {"task_id": "task-1", "plan_id": "p", "status": "running"}}}
```

Vertrag:
- `progress_dir` = `resolve_progress_paths(project_root, config).progress_dir` (`progress_paths.py:197-255`) — der einzige Resolver. Bei bekanntem `progress_root` wird er nicht aufgerufen.
- `safe_scope_id`: `re.sub(r"[^A-Za-z0-9._-]+", "_", value)`, dann `..` → `_`, `strip("._")`, `[:64]`; leer → `"unnamed"`. Damit sind Pfadtrenner und `..`-Escape unmöglich.
- `resolve_scope_id`: `session_id` (nicht leer) gewinnt, sonst `plan_id`, sonst `None` (kein Default-Bucket).
- `scope_file`: `(progress_root or progress_dir(project_root, config)) / STATE_SUBDIR / (safe_scope_id(scope_id) + ".json")`.
- `merge_progress`: Scope auflösen (fehlend → Warnung, `0`, kein Write); Events validieren/normalisieren (leeres `task_id` überspringen, `ts` leeren → `datetime.now(timezone.utc).isoformat()`); Verzeichnis anlegen; `<scope_file>.lock` per O_EXCL über Read+Modify+Write halten; Containment prüfen; Envelope lesen (korrupt → leer + Warnung; `schema_version`-Gate); Map mergen (neuer Stand je Key gewinnt); atomar via `write_atomic` schreiben; Lock in `finally` entfernen. Rückgabe: Anzahl geschriebener Events; `0` = kein Write (Grund nur an der Warnung). Nie werfend (`OSError` → Warnung, `0`).
- `read_progress`: fehlende Datei/Verzeichnis oder korruptes JSON → `[]` + Warnung; `schema_version > SCHEMA_VERSION` → best-effort bekannte Events + Warnung; `scope_id=None` aggregiert alle `runs/*.json` (neuester parsebarer `ts` je Key; Tie-Break `scope_id`, dann Dateiname lexikographisch absteigend); deterministische Rückgabe-Reihenfolge über den Natural-Key `(plan_id or "", task_number, task_id)`.
- `ts`-Ordnung: `datetime.fromisoformat`, trailing `Z` → `+00:00`, unparsebar → `datetime.min` mit UTC. Nie String-Vergleich.
- Warn-Präfixe (von Tests gepinnt): `progress: no scope`, `progress: lock timeout`, `progress: target outside progress dir`, `progress: schema_version`, `progress: unreadable store`, `progress: invalid event`, `progress: write failed`.

### IC-4 — Plan-Projektion und Quellen-Merge

```python
def plan_progress(plan_path: Path) -> List[ProgressEvent]
def merge_sources(explicit: Iterable[ProgressEvent],
                  projected: Iterable[ProgressEvent]) -> List[ProgressEvent]
```

- `plan_progress`: read-only. Lazy `from .consistency.spec_plan import parse_task_ledgers` (Muster `plan_closeout.py:36-40`) plus `TASK_HEADER_RE` für den Titel; `plan_id = derive_plan_id(plan_path)`; pro Task `status = "done"` bei `complete`, sonst `"running"` bei `checked > 0`, sonst `"pending"`; `step=checked`, `total=total`, `percent=effective_percent(event)`, `source="plan"`, `ts=""`; Reihenfolge = Header-Reihenfolge. Fehlender Plan oder `OSError` → `[]`.
- `merge_sources`: Key = `event.key()`. Projektionen zuerst in Plan-Reihenfolge; explizite Events überschreiben die Projektion am selben Key **vollständig** (kein Feld-Merge); Nur-Events danach sortiert nach `(plan_id or "", int aus r"(\d+)" in task_id oder inf, task_id)` (Natural-Sort, `task-2` vor `task-10`). Ein explizites Event ohne `plan_id` überschreibt die Projektion `plan#task-N` nicht (dokumentiert; der Aufrufer gibt `--plan`/`--plan-id` mit). Doppelte explizite Keys: letzter gewinnt.

### IC-5 — Rendering

```python
@dataclass(frozen=True)
class ProgressDisplayConfig:
    enabled: bool = True
    style: str = "auto"
    show_percent: bool = True
    update_interval_seconds: int = 15
    columns: Tuple[str, ...] = DEFAULT_COLUMNS
    findings: Tuple[str, ...] = ()

def render_bar(percent: int, width: int = 20) -> str
def render_progress(events: Iterable[ProgressEvent], *, style: str = "auto",
                    columns: Sequence[str] = DEFAULT_COLUMNS,
                    show_percent: bool = True,
                    labels: Optional[Mapping[str, str]] = None) -> str
```

- `render_bar`: nur die Klammer, `width` Zeichen, `round(width * clamp(percent) / 100)` Blockzeichen `█`, Rest `░`; z.B. `render_bar(60)` → `[████████████░░░░░░░░]`. Kein Prozent-Suffix.
- `render_progress`: leere Eventliste → `""`; `style == "off"` → `""`; unbekannter Style → `auto`.
  - `auto`/`table`: bei `show_percent` Kopfzeile `**Progress: <p>% (<done>/<units>)**` (bzw. `**Progress: 0%**` bei `units == 0`), Leerzeile, dann GFM-Tabelle mit den gefilterten `columns`.
  - `bar`: wie `table`, zusätzlich `render_bar(p)` als eigene Zeile direkt nach der Kopfzeile; Prozent-Suffix an der Balkenzeile nur bei `show_percent`.
  - `text`: je Event `- <task> [<status>] <p>% — <scope> (impact: <impact>)` plus Gesamtzeile `- total: <p>% (<done>/<units>)`; ohne `show_percent` entfallen die Prozent-Tokens.
  - `auto` enthält **nie** einen Balken (keine Client-Erkennung).
- Spalten-Filter: idempotent gegen `COLUMN_LABELS`; `db`, `host`, `port`, `path` sind strukturell nicht darstellbar.
- Zellwerte: `\r\n`/`\n`/`\r` → Leerzeichen, `|` → `\|`, `strip`, Kürzung auf `MAX_CELL_CHARS`, leer → `—`; `scope`-Zelle `scope` bzw. `scope (impact: impact)`; `progress`-Zelle `<p>%` wenn `effective_percent` nicht `None`, sonst `<step>/<total> <unit>`, sonst `—`; `task`-Zelle `title or task_id`.
- Kein HTML, keine ANSI-Sequenzen.

### IC-6 — Konfiguration `progress.display`

```yaml
progress:
  dir: .meta-viz/progress          # bestehender Pfad-Key, unverändert
  checkpoint-dir: .meta-viz/checkpoints
  display:
    enabled: true                 # default true
    style: auto                   # auto | bar | table | text | off
    show-percent: true
    update-interval-seconds: 15   # advisory; die Library pollt nie
    table:
      columns: [task, agent, scope, status, progress]
```

```python
def resolve_display_config(config: Optional[dict]) -> ProgressDisplayConfig
```

- Mapping der Issue-Keys: `enabled→display.enabled`, `style→display.style`, `show_percent→display.show-percent`, `table.columns→display.table.columns`, `update_interval_seconds→display.update-interval-seconds`.
- Normalizer, nie werfend: fehlender/nicht-Mapping-Block → Defaults (bei falschem Typ genau ein Finding); `enabled`/`show-percent` nur `bool` (String `"yes"` → Default + Finding); `style` nur aus `STYLES`, sonst `auto` + Finding; `update-interval-seconds` nur `int` (kein `bool`) `>= 0`, sonst `15` + Finding; `columns` nur Liste, unbekannte Spalte wird gefiltert und erzeugt **genau ein** Finding pro Spalte, Duplikate werden dedupliziert, leeres Ergebnis nach Filter → `DEFAULT_COLUMNS` + Finding.
- `findings: Tuple[str, ...]` mit je einer Meldung pro Problem, Format `progress.display.<key>: <problem>; using <default>`.
- Schema: `config/project-config.schema.json` → `progress.properties.display` (`additionalProperties: false`, `table.additionalProperties: false`); **dokumentierter Default**, nicht materialisiert: `fill_defaults` füllt nur Top-Level-Felder und `dod.*` (`config.py:1982-1994`, `:2011`), `--fill-defaults` bleibt byte-identisch (AC-14, OQ-13).
- `enabled` wirkt im CLI, nicht in `render_progress`.

### IC-7 — CLI (`scripts/sync.py`)

```text
python3 scripts/sync.py --progress-report [PLAN] [--session-id ID] [--style STYLE]
python3 scripts/sync.py --progress-update --task ID (--session-id ID | --plan PATH | --plan-id ID)
                        [--status S] [--percent N] [--step N --total N] [--unit U]
                        [--title T] [--phase P] [--agent A] [--system-scope TEXT]
                        [--impact TEXT] [--details TEXT] [--artifact PATH] [--eta TEXT]
                        # --artifact ist wiederholbar (action="append")
```

Neue Parser-Argumente (keine Kollision mit bestehenden Namen geprüft):

```python
parser.add_argument("--progress-report", nargs="?", const="", default=None, metavar="PLAN")
parser.add_argument("--progress-update", action="store_true")
parser.add_argument("--style", metavar="STYLE", default=None)
parser.add_argument("--percent", metavar="N", default=None)
parser.add_argument("--step", metavar="N", default=None)
parser.add_argument("--total", metavar="N", default=None)
parser.add_argument("--unit", metavar="U", default=None)
parser.add_argument("--title", metavar="T", default=None)
parser.add_argument("--phase", metavar="P", default=None)
parser.add_argument("--system-scope", metavar="TEXT", default=None)
parser.add_argument("--impact", metavar="TEXT", default=None)
parser.add_argument("--details", metavar="TEXT", default=None)
parser.add_argument("--artifact", metavar="PATH", action="append", default=None)
parser.add_argument("--eta", metavar="TEXT", default=None)
```

Wiederverwendet: `--session-id` (`sync.py:533-535`), `--agent` (`:536-537`), `--plan` (`:538-541`), `--plan-id` (`:542-544`), `--task` (`:559-562`, `nargs="*"`, erste ID), `--status` (`:566-569`).

Handler (in `sync.py`, wie `_handle_health` `sync.py:183-204`):

```python
def _validate_progress_flags(parser, args) -> None   # parser.error -> Exit 2
def _handle_progress_report(ctx) -> None            # Exit 0; read_only = True
def _handle_progress_update(ctx) -> None            # Exit 0 (Lauf/fail-soft) oder 1 (Input)
```

`_MODE_HANDLERS`-Einträge (Reihenfolge egal, da der Validator Kombinationen vorher ablehnt):

```python
(lambda a: a.progress_report is not None, _handle_progress_report),
(lambda a: a.progress_update, _handle_progress_update),
```

CLI-Vertrag:
- **Mode-Exklusivität (M1):** `_validate_progress_flags` läuft in `main()` neben den bestehenden Validatoren (`sync.py:1107-1109`). Sind Progress-Flags gesetzt und matcht ein weiterer Mode aus `_MODE_HANDLERS` (`sync.py:1022-1059`) oder beide Progress-Modes, `parser.error(...)` → **Exit 2** (Muster `_validate_optimize_flags`, `sync.py:207-233`).
- **Status (M2):** `--progress-update` akzeptiert `STATUSES` und `STATUS_ALIASES`; Rohwert `strip().lower().replace("-", "_")`, dann Alias-Map; unbekannt → Exit 1 vor jedem Write. Persistiert wird der normalisierte Wert; `merge_progress` loggt `status-unknown` und schreibt normalisiert (tolerate-on-read, strict-on-input).
- **Task-ID:** `normalize_task_id` (`plan_identity.py:63-73`), damit `--task 2` denselben Key `#task-2` trifft wie die Projektion.
- **Scope (M4):** `--session-id` gewinnt, sonst `--plan-id`, sonst `--plan` (via `derive_plan_id`), sonst Exit 1. `--plan-id` gewinnt über `--plan`; ein dann gesetztes `--plan` wird nicht gelesen (wie `_resolve_plan_id`, `checkpoint_record.py:108-125`).
- **`--plan`-Containment (n5):** in beiden Progress-Modes muss `--plan` (relativ zum Projektroot aufgelöst) im Projektroot liegen, sonst Exit 1 (Muster `plan_ledger.py:251-263`). Nicht vorhandener Plan → Exit 1.
- **`--progress-report`:** ohne Plan nur Store lesen (`--session-id` filtert die Datei, sonst aggregiert); mit Plan Projektion mergen. Ohne Plan und Store → leere Ausgabe, Exit 0. `style: off` oder `display.enabled: false` → nichts ausgeben, Exit 0. Findings aus `resolve_display_config` und `resolve_progress_paths` werden als Warnungen geloggt.
- **`--progress-update`:** ohne `--task` → Exit 1; ungültiger Status/Prozent (`int`-Parse, 0..100) oder `step > total` → Exit 1 ohne Write; Pfad-Auflösung genau einmal (`resolve_progress_paths`), `progress_root` an `merge_progress` durchgereicht. Erfolgreicher Merge (auch fail-soft) → Exit 0 mit Kurzzeile.
- **Feld-Mapping `--progress-update`:** `--task` (erste ID, normalisiert) → `task_id`; `--system-scope` → `scope`; `--impact` → `impact`; `--artifact` (wiederholbar) → `artifacts`; `--title`/`--phase`/`--unit`/`--details`/`--eta`/`--agent` → gleichnamige Felder; `--percent`/`--step`/`--total` → `percent`/`step`/`total`; `--status` → normalisiertes `status`; `source="explicit"`, `ts` stempelt `merge_progress`.
- **Exit-Code-Schichtung (n4):** 2 = argparse/Validator (Mode-Konflikt), 1 = Handler-Inputvalidierung (fehlende/ungültige Flag-Werte, fehlender Scope, Plan fehlt oder außerhalb des Roots), 0 = Lauf inkl. fail-soft Warnung (bestehende Konvention `sync.py:1067-1069`, Handler-Muster `plan_ledger.py:243-249`).
- Kein Provider-Flag, keine Provider-Erkennung.

## Test Conventions

- Jeder Task testet gezielt seine Datei: `python3 -m pytest <datei> --basetemp=/var/tmp/pytest-agent-meta -q`.
- Immer `--basetemp` außerhalb des Repos (conftest-Guard: `tests/conftest.py:102-121`); niemals die volle Suite lokal.
- Testdateien legen `sys.path` selbst auf `scripts/` (Muster `tests/test_plan_ledger.py:3-13`, `tests/test_checkpoint_cli.py:23-34`).
- Handler-Tests bauen einen `SimpleNamespace`-Ctx (Muster `tests/test_checkpoint_cli.py:54-75`) und prüfen `pytest.raises(SystemExit).value.code`.
- Parser-/Validator-Tests nutzen `from sync import _build_arg_parser` (Muster `tests/test_checkpoint_cli.py:316-333`).

---

## PR 1 — Store, Record, Kennzahlen

### Task 1: ProgressEvent-Record mit Allowlist (IC-1)

**PR:** 1 · **Agent:** developer · **Depends on:** keine
**Files:** Create: `scripts/lib/progress.py`; Create: `tests/test_progress_records.py`; Modify: `tests/test_progress_ledger_conventions.py` (`"progress"` zu `_NEW_MODULES`)
**Interfaces:** Produces `SCHEMA_VERSION`, `STATE_SUBDIR`, `STATUSES`, `STATUS_ALIASES`, `STYLES`, `DEFAULT_COLUMNS`, `COLUMN_LABELS`, `MAX_FIELD_CHARS`, `MAX_CELL_CHARS`, `MAX_ARTIFACTS`, `normalize_status(raw) -> str`, `ProgressEvent` mit `key()`, `to_dict()`, `from_dict(raw)`. Consumes `lib.plan_identity.make_task_ref` (`plan_identity.py:76-86`).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_records.py`: `test_from_dict_drops_unknown_keys` (raw mit `prompt`, `db_name`, `host`, `file_content` → `to_dict()` enthält keinen davon), `test_from_dict_missing_or_empty_task_id_is_none`, `test_to_dict_emits_exactly_the_allowlist` (`set(to_dict())` == die 17 Feldnamen), `test_normalize_status_aliases_and_unknown` (`in_progress`→`running`, `completed`→`done`, `timeout`→`failed`, `in-progress`→`running`, `bogus`→`running`), `test_key_uses_make_task_ref`, `test_from_dict_truncates_strings_and_artifacts`, `test_from_dict_clamps_numeric_fields`, `test_ts_is_kept_as_isoformat_string`. Zusätzlich `"progress"` in `_NEW_MODULES` (`tests/test_progress_ledger_conventions.py:38-46`) aufnehmen. Lauf: `python3 -m pytest tests/test_progress_records.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ModuleNotFoundError: No module named 'lib.progress'` (1 error).
- [ ] Step 2: `ProgressEvent` als frozen Dataclass mit exakt der Feldreihenfolge aus IC-1 implementieren; `from_dict`/`to_dict`/`key`/`normalize_status`; `from __future__ import annotations`; nur `typing`-Altformen.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_records.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 8 passed**. Nachbar-Guard: `python3 -m pytest tests/test_progress_ledger_conventions.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün** (die neuen `progress`-Parametrisierungen für Future-Annotations, PEP-604 und Provider-Literal laufen mit).
- [ ] Step 4: Commit `feat(progress): add metadata-only progress event record (#1357)`.

### Task 2: Kennzahlen (IC-2)

**PR:** 1 · **Agent:** developer · **Depends on:** Task 1
**Files:** Modify: `scripts/lib/progress.py`; Modify: `tests/test_progress_records.py`
**Interfaces:** Produces `effective_percent(event) -> Optional[int]`, `event_units(event) -> int`, `totals(events) -> Tuple[int, int]`, `overall_percent(events) -> int`, `validate_event(event) -> List[str]`. Consumes `ProgressEvent` (Task 1).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_records.py`: `test_effective_percent_explicit_clamped` (`percent=150` → `100`), `test_effective_percent_from_step_total` (`3/4` → `75`), `test_effective_percent_status_fallback` (`done`→`100`, `running`→`None`, `pending`/`blocked`/`failed`→`0`), `test_event_units` (`total=4`→`4`, Prozent ohne total→`100`, running ohne total→`0`), `test_totals_and_overall_percent_checkbox_weighted` (4/4, 2/4, 0/2 → `(6, 10)` und `60`), `test_overall_percent_zero_units`, `test_validate_event_findings` (alle fünf Codes). Lauf: `python3 -m pytest tests/test_progress_records.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'effective_percent' from 'lib.progress'` (1 error).
- [ ] Step 2: Die fünf Funktionen exakt nach IC-2 implementieren (Clamping, Status-Map, `round`-Formeln).
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_records.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 15 passed**.
- [ ] Step 4: Commit `feat(progress): add checkbox-weighted progress metrics (#1357)`.

### Task 3: Store-Pfade und Scope-IDs (IC-3, Teil 1)

**PR:** 1 · **Agent:** developer · **Depends on:** Task 1
**Files:** Modify: `scripts/lib/progress.py`; Create: `tests/test_progress_store.py`
**Interfaces:** Produces `progress_dir(project_root, config=None) -> Path`, `safe_scope_id(value) -> str`, `resolve_scope_id(*, session_id, plan_id) -> Optional[str]`, `scope_file(project_root, scope_id, config=None, progress_root=None) -> Path`. Consumes `lib.progress_paths.resolve_progress_paths` (`progress_paths.py:197-255`).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_store.py`: `test_safe_scope_id_blocks_traversal` (`"../../etc/passwd"`, `".."`, `"a/b"`, `"a\\b"` → keine `/`/`\`/`..`-Segmente im Ergebnis; Ziel bleibt unter `runs/`), `test_safe_scope_id_empty_and_length` (leer → `"unnamed"`, 100 Zeichen → Länge 64), `test_resolve_scope_id_precedence` (session vor plan, beide leer → `None`), `test_scope_file_uses_runs_and_progress_root_bypass` (`progress_root` gesetzt → `progress_dir`-Auflösung wird nicht aufgerufen; Pfad endet auf `runs/<safe>.json`), `test_progress_dir_reads_project_progress_block` (Config `{"progress": {"dir": "state/progress"}}` → `<root>/state/progress`). Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'progress_dir' from 'lib.progress'` (1 error).
- [ ] Step 2: Die vier Funktionen nach IC-3 implementieren; `safe_scope_id` exakt mit der dokumentierten Ersetzungskette.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 5 passed**.
- [ ] Step 4: Commit `feat(progress): resolve scoped progress store paths (#1357)`.

### Task 4: Snapshot Merge/Read, Korrupt-Toleranz, Ownership (IC-3, Teil 2)

**PR:** 1 · **Agent:** senior-developer · **Depends on:** Task 3
**Files:** Modify: `scripts/lib/progress.py`; Modify: `tests/test_progress_store.py`
**Interfaces:** Produces `merge_progress(project_root, events, *, scope_id=None, session_id=None, plan_id=None, config=None, progress_root=None, log=None) -> int` und `read_progress(project_root, *, scope_id=None, config=None, progress_root=None) -> List[ProgressEvent]` (Basispfad ohne Lock/Schema-Gate). Consumes `scope_file` (Task 3), `lib.io.write_atomic` (`io.py:468`), `ProgressEvent.from_dict/to_dict` (Task 1).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_store.py`: `test_merge_roundtrip_last_value_wins` (zweimal dasselbe Event, dann `percent` geändert → genau eine Datei `runs/<scope>.json`, genau ein Map-Eintrag, letzter Wert; AC-3), `test_corrupt_store_is_tolerated_and_overwritten` (ungültiges JSON → `read_progress` liefert `[]` + Warnung; `merge_progress` schreibt neues Event, kein Crash; AC-3/n2), `test_merge_only_writes_runs_files` (`write_atomic` wird per Monkeypatch aufgezeichnet: jeder Pfad unter `runs/`, kein `current.md`, keine `checkpoints/`, keine `events.jsonl`; kein Lockfile übrig; AC-4), `test_merge_returns_written_event_count` (zwei Events → `2`; leere Liste → `0`), `test_merge_without_scope_warns_and_writes_nothing` (kein `runs/`-Verzeichnis; Warnung `progress: no scope`; AC-17 Library). Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'merge_progress' from 'lib.progress'` (1 error).
- [ ] Step 2: Envelope lesen/schreiben (`json`), Map-Merge je `event.key()`, `updated_at`/`ts` stempeln, atomar via `write_atomic`; `read_progress` für eine Scope-Datei; `_warn(log, message)` ruft `log.warning(message)` nur wenn vorhanden; `OSError` → Warnung, `0`; unparsebares JSON → Warnung + wie leer.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 10 passed**. Nachbar-Regression: `python3 -m pytest tests/test_progress_file.py tests/test_progress_file_tier_b_append.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**.
- [ ] Step 4: Commit `feat(progress): persist scoped progress snapshots (#1357)`.

### Task 5: Schema-Gate, ts-Aggregation, Status-Schichtung (IC-3, Teil 3)

**PR:** 1 · **Agent:** senior-developer · **Depends on:** Task 4
**Files:** Modify: `scripts/lib/progress.py`; Modify: `tests/test_progress_store.py`
**Interfaces:** Produces das `schema_version`-Gate in `merge_progress`/`read_progress`, die `datetime`-basierte `ts`-Ordnung und die Aggregation über alle Scope-Dateien. Consumes Task 4.
- [ ] Step 1: **Test zuerst** in `tests/test_progress_store.py`: `test_newer_schema_refuses_write_and_keeps_file` (`schema_version: 2` + unbekanntes Feld → `read_progress` liefert bekannte Events + Warnung; `merge_progress` → `0`; Datei byte-identisch; AC-18), `test_missing_schema_version_is_one` (Envelope ohne Feld → Merge gelingt; `schema_version: "2"` als String → kein Write, Warnung), `test_read_aggregates_by_parsed_ts_and_filename_tiebreak` (`ts="2026-12-09T10:00:00Z"` vs. `11:00:00+00:00` → 11 Uhr gewinnt; gleicher Key + gleicher `ts` in `a.json`/`b.json` → `b.json` gewinnt; AC-18), `test_merge_normalizes_status_and_skips_empty_task_id` (`status="bogus"` → Warnung `status-unknown`, gespeichert `running`; leere `task_id` → übersprungen). Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot: 4 failed**.
- [ ] Step 2: Envelope-Gate (`fehlt`→1, `<=`→merge, sonst Warnung + `0`), `_parse_ts` (`Z`→`+00:00`, `datetime.min` UTC bei Fehler), Aggregations-Tie-Break `(ts, scope_id, filename)` als `max`, Natural-Key-Sortierung, `validate_event`-Warnungen beim Merge.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 14 passed**.
- [ ] Step 4: Commit `feat(progress): gate progress stores by schema version (#1357)`.

### Task 6: O_EXCL-Lock, Concurrency, Symlink-Containment (IC-3, Teil 4)

**PR:** 1 · **Agent:** senior-developer · **Depends on:** Task 5
**Files:** Modify: `scripts/lib/progress.py`; Modify: `tests/test_progress_store.py`
**Interfaces:** Produces das Lockfile-Verhalten um Read-Modify-Write, die Stale-Expiry mit Re-Stat und das Containment vor dem Write. Consumes Task 4/5.
- [ ] Step 1: **Test zuerst** in `tests/test_progress_store.py`: `test_lock_timeout_writes_nothing` (Lockfile dauerhaft gehalten → `merge_progress` → `0`, Warnung `progress: lock timeout`, Store unverändert; AC-16), `test_stale_lock_is_removed_after_restat` (Lockfile mit mtime älter als 30 s → wird entfernt, Write gelingt; AC-16), `test_lock_is_held_during_write_and_removed_after` (`write_atomic`-Monkeypatch prüft `<scope>.json.lock` existiert während des Writes; nach Rückkehr nicht mehr; AC-16), `test_two_processes_do_not_lose_updates` (zwei `multiprocessing`-Prozesse mit Barrier mergen verschiedene Keys in dieselbe Datei; beide Keys danach vorhanden; AC-16), `test_symlink_escape_is_refused` (`runs/<scope>.json` als Symlink auf eine Datei außerhalb → Warnung `progress: target outside progress dir`, `0`, Ziel unverändert; AC-19). Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot: mindestens 4 failed** (Timeout, Stale, Lock-während-Write, Symlink); der Zwei-Prozess-Test ist ohne Lock scheduling-abhängig.
- [ ] Step 2: `_acquire_lock` nach `viz.py:826-854` (O_CREAT|O_EXCL, Re-Stat vor `unlink`, 10×0,1 s), `try/finally`-Freigabe, Containment `target.resolve().relative_to(root.resolve())` vor dem Write (Muster `checkpoint.py:552-561`).
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_store.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 19 passed**. Nachbar-Regression: `python3 -m pytest tests/test_progress_paths.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**.
- [ ] Step 4: Commit `feat(progress): serialize progress writes with an O_EXCL lock (#1357)`.

## PR 2 — Projektion, Renderer, Config, CLI, Doku

> **Precondition:** PR 1 ist gemergt; der Branch wird auf `main` rebased. Dieselbe Datei `progress.py` ist der Grund für die sequentielle Abhängigkeit.

### Task 7: Plan-Projektion und Quellen-Merge (IC-4)

**PR:** 2 · **Agent:** developer · **Depends on:** Task 6 (PR 1 gemergt)
**Files:** Modify: `scripts/lib/progress.py`; Create: `tests/test_progress_plan_projection.py`
**Interfaces:** Produces `plan_progress(plan_path) -> List[ProgressEvent]`, `merge_sources(explicit, projected) -> List[ProgressEvent]`. Consumes `lib.consistency.spec_plan.parse_task_ledgers` (lazy; `spec_plan.py:129-159`), `lib.plan_identity.TASK_HEADER_RE/derive_plan_id/normalize_task_id` (`plan_identity.py:27-30`, `:40-60`, `:63-73`), `effective_percent` (Task 2).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_plan_projection.py`: `test_plan_progress_three_tasks_statuses_and_counts` (Plan mit 4/4, 2/4, 0/2 → `done|running|pending`, `4/4|2/4|0/2`, `source="plan"`; AC-5), `test_plan_progress_title_from_task_header`, `test_plan_progress_missing_plan_is_empty`, `test_plan_progress_does_not_modify_the_plan` (Bytes vor/nach identisch), `test_merge_sources_explicit_overrides_projection` (Projektion `p#task-2` 50 %, explizit 75 % → genau eine Zeile mit 75 %; AC-6), `test_merge_sources_without_plan_id_keeps_second_row` (explizit ohne `plan_id` → zweite Zeile `task-2`; AC-6), `test_merge_sources_natural_sort` (Nur-Events `task-10`, `task-2` → `task-2`, `task-10`; AC-6). Lauf: `python3 -m pytest tests/test_progress_plan_projection.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'plan_progress' from 'lib.progress'` (1 error).
- [ ] Step 2: `plan_progress` mit lazy Import und Header-Titeln; `merge_sources` mit Voll-Override und Natural-Sort `(plan_id or "", task_number, task_id)`.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_plan_projection.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 7 passed**. Nachbar-Regression: `python3 -m pytest tests/test_plan_ledger.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**.
- [ ] Step 4: Commit `feat(progress): project plan checkboxes into progress events (#1357)`.

### Task 8: Renderer (IC-5)

**PR:** 2 · **Agent:** developer · **Depends on:** Task 7
**Files:** Modify: `scripts/lib/progress.py`; Create: `tests/test_progress_render.py`
**Interfaces:** Produces `render_bar(percent, width=20) -> str`, `render_progress(events, *, style="auto", columns=DEFAULT_COLUMNS, show_percent=True, labels=None) -> str`. Consumes `totals`/`overall_percent`/`effective_percent` (Task 2), `COLUMN_LABELS`/`MAX_CELL_CHARS` (Task 1).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_render.py`: `test_render_empty_events_is_empty_for_all_styles`, `test_auto_style_header_and_default_columns` (drei Projektions-Events → Kopfzeile exakt `**Progress: 60% (6/10)**`, Header `Task | Agent | System scope & impact | Status | Progress`; mit explizitem Override `p#task-2 step=3,total=4` → `**Progress: 70% (7/10)**`; AC-7/AC-8), `test_auto_style_never_contains_a_bar`, `test_bar_style_contains_bar_without_suffix` (`render_bar(60)` als Substring; der Balken selbst endet auf `]`), `test_bar_style_without_show_percent_has_no_suffix`, `test_text_style_one_line_per_task_and_total`, `test_off_style_is_empty`, `test_cell_sanitization_pipe_newline_truncate_placeholder` (`a|b`, `a\nb`, 200 Zeichen, leer → `\|`, Leerzeichen, 120 Zeichen, `—`), `test_no_env_identifiers_and_db_host_columns_are_dropped` (kein Treffer für `reqogniloom_`, `localhost`, `:54[0-9][0-9]`, `/home/`, `C:\\`, `https?://`; Spalten `db`/`host`/`port` werden verworfen; AC-8), `test_scope_cell_appends_impact`, `test_render_bar_width_and_block_characters` (`render_bar(0)`, `render_bar(60)`, `render_bar(100)` exakt). Lauf: `python3 -m pytest tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'render_bar' from 'lib.progress'` (1 error).
- [ ] Step 2: Renderer nach IC-5 (Style-Normalisierung, Spaltenfilter, Zell-Sanitization, Kopfzeile, GFM-Tabelle, Balken opt-in, Textzeilen, kein HTML/ANSI).
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 11 passed**.
- [ ] Step 4: Commit `feat(progress): render progress tables, bars and text (#1357)`.

### Task 9: Display-Config-Resolver und Schema (IC-6)

**PR:** 2 · **Agent:** developer · **Depends on:** Task 8
**Files:** Modify: `scripts/lib/progress.py`; Modify: `config/project-config.schema.json`; Modify: `tests/test_progress_render.py`
**Interfaces:** Produces `ProgressDisplayConfig` und `resolve_display_config(config) -> ProgressDisplayConfig`. Consumes `STYLES`/`DEFAULT_COLUMNS`/`COLUMN_LABELS` (Task 1).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_render.py`: `test_display_config_defaults` (`{}` → `enabled=True, style="auto", show_percent=True, update_interval_seconds=15, columns=DEFAULT_COLUMNS, findings=()`; AC-10), `test_display_config_normalizes_bogus_values` (`{"progress": {"display": {"style": "bogus", "enabled": "yes", "table": {"columns": ["task", "db"]}}}}` → `style="auto"`, `enabled=True`, `columns=("task",)`, **genau drei** Findings; AC-10), `test_display_config_filters_unknown_columns_one_finding_each` (zwei unbekannte Spalten → zwei Findings), `test_schema_declares_progress_display_block` (`json.loads` der Schema-Datei: `properties.progress.properties.display` existiert, `additionalProperties is False`, `table.additionalProperties is False`, `style`-Enum == `STYLES`), `test_schema_rejects_unknown_display_key` (strukturell: `display` hat genau die Keys `enabled`, `style`, `show-percent`, `update-interval-seconds`, `table`), `test_schema_defaults_do_not_materialize_progress_display` (`lib.config._load_schema_defaults(agent_meta_root)` enthält keinen Key mit Präfix `progress.display`; n12/OQ-13). Lauf: `python3 -m pytest tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name 'resolve_display_config' from 'lib.progress'` (1 error).
- [ ] Step 2: Resolver als Normalizer nach IC-6; Schema-Block unter `progress.properties` mit `additionalProperties: false` für `display` und `display.table`.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_render.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 17 passed**. Nachbar-Regression: `python3 -m pytest tests/test_config_unknown_keys.py tests/test_progress_paths.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**.
- [ ] Step 4: Commit `feat(progress): resolve and validate progress display config (#1357)`.

### Task 10: CLI-Flags, Validator, Handler, Registry (IC-7)

**PR:** 2 · **Agent:** senior-developer · **Depends on:** Task 9
**Files:** Modify: `scripts/sync.py`; Create: `tests/test_progress_cli.py`
**Interfaces:** Produces `_validate_progress_flags(parser, args)`, `_handle_progress_report(ctx)`, `_handle_progress_update(ctx)` und die `_MODE_HANDLERS`-Einträge. Consumes alle progress.py-APIs (Tasks 1-9), `_MODE_HANDLERS` (`sync.py:1022-1059`), `resolve_progress_paths` (`progress_paths.py:197-255`), `normalize_task_id`/`derive_plan_id` (`plan_identity.py`).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_cli.py` (Ctx-Helper als `SimpleNamespace` mit `args`, `project_root=tmp_path`, `config={}`, `log=SyncLog()`, `agent_meta_root=REPO_ROOT`; Parser via `from sync import _build_arg_parser`): `test_progress_report_without_plan_or_store_is_empty_exit0`, `test_progress_update_writes_and_aliases_status` (`--status in_progress` → Store `status="running"`, Exit 0; derselbe Test monkeypatcht `sync.resolve_progress_paths` und pinnt **genau einen** Aufruf), `test_progress_update_requires_task` (Exit 1), `test_progress_update_requires_scope` (Exit 1, kein Store-File), `test_progress_update_rejects_unknown_status` (Exit 1, kein Write), `test_progress_update_rejects_invalid_percent` (`--percent 150` → Exit 1, kein Write), `test_mode_exclusivity_update_plus_checkpoint_exits_2`, `test_mode_exclusivity_report_plus_update_exits_2`, `test_progress_report_missing_plan_exits_1`, `test_progress_update_plan_outside_root_exits_1` (auch `--progress-report`), `test_progress_update_plan_id_wins_over_plan`, `test_progress_report_merges_plan_and_store` (AC-12 a/b/c: (a) 60 % mit drei Zeilen, (b)/(c) 70 % mit Task-2 = 75 %), `test_progress_report_corrupt_store_falls_back_to_plan_exit0` (AC-12 d: 60 %, kein Traceback), `test_progress_report_style_off_or_enabled_false_prints_nothing_exit0` (AC-10 CLI-Gate). Lauf: `python3 -m pytest tests/test_progress_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → **rot**: Collection-Error `ImportError: cannot import name '_handle_progress_report' from 'sync'` (1 error).
- [ ] Step 2: Parser-Argumente aus IC-7 ergänzen (bei den Checkpoint-/Ledger-Flags); `_validate_progress_flags` implementieren und in `main()` nach `_validate_apply_flags` aufrufen (`sync.py:1107-1109`); beide Handler implementieren; `_MODE_HANDLERS`-Einträge ergänzen.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 14 passed**. Nachbar-Regression: `python3 -m pytest tests/test_checkpoint_cli.py tests/test_artifact_status_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**.
- [ ] Step 4: Commit `feat(progress): wire --progress-report/--progress-update CLI (#1357)`.

### Task 11: Lazy-Rule-Zeile, CLI-Referenz, CHANGELOG (AC-15)

**PR:** 2 · **Agent:** documenter · **Depends on:** Task 10
**Files:** Modify: `rules/1-generic/plan-ledger.md`; Modify: `docs/api/cli-reference.md`; Modify: `CHANGELOG.md`; Modify: `tests/test_progress_cli.py`
**Interfaces:** Produces die Bedienungs-Doku für `--progress-report`/`--progress-update`. Consumes den CLI-Vertrag (Task 10).
- [ ] Step 1: **Test zuerst** in `tests/test_progress_cli.py`: `test_progress_report_documented_in_lazy_rule_and_cli_reference` (beide Dateien enthalten `--progress-report` und `--progress-update`; `plan-ledger.md` enthält den Satz, dass der Store Anzeige/Projektion und **keine** Recovery-Quelle ist; `agents/1-generic/orchestrator.md` enthält weder `--progress-report` noch `--progress-update`). Lauf: `python3 -m pytest tests/test_progress_cli.py -k documented --basetemp=/var/tmp/pytest-agent-meta -q` → **rot: 1 failed**.
- [ ] Step 2: `rules/1-generic/plan-ledger.md` im Abschnitt „## Ledger" um einen kurzen Absatz ergänzen (Store ist Anzeige/Projektion, keine Recovery-Quelle; Flags; Scope-Pflicht). `docs/api/cli-reference.md` um „## Progress Reporting" mit Flag-Tabelle und Exit-Codes (2/1/0) ergänzen. `CHANGELOG.md` unter `[Unreleased]` einen `### Added`-Eintrag schreiben.
- [ ] Step 3: Lauf: `python3 -m pytest tests/test_progress_cli.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün: 15 passed**. Kontext-Guards: `python3 -m pytest tests/test_context_budgets.py tests/test_rules_activation_gate.py --basetemp=/var/tmp/pytest-agent-meta -q` → **grün (0 failed)**; die Entry-Kontext-Größe bleibt gegenüber der gepinnten Baseline unverändert (keine always-on Rule geändert).
- [ ] Step 4: Commit `docs(progress): document progress reporting in the lazy plan-ledger rule (#1357)`.

## Global Verification

Gezielte Läufe nach PR 2 (lokal; die volle Suite bleibt CI):

```bash
python3 -m pytest tests/test_progress_records.py tests/test_progress_store.py \
  tests/test_progress_plan_projection.py tests/test_progress_render.py \
  tests/test_progress_cli.py --basetemp=/var/tmp/pytest-agent-meta -q
# erwartet: 15 + 19 + 7 + 17 + 15 Tests, 0 failed

python3 -m pytest tests/test_progress_ledger_conventions.py tests/test_plan_ledger.py \
  tests/test_progress_file.py tests/test_progress_paths.py \
  tests/test_rules_activation_gate.py tests/test_context_budgets.py \
  --basetemp=/var/tmp/pytest-agent-meta -q
# erwartet: 0 failed
```

CI-Gate (nicht lokal): `python3 scripts/sync.py --validate` plus die volle pytest-Suite.

## Self-Review

Gegen die Spec geprüft (Rev. 3, 19 ACs, 13 OQs mit approvten Defaults):

| AC | Task(s) | Testdatei / Pin |
|---|---|---|
| AC-1357.1 | 1 | `tests/test_progress_records.py` (Allowlist, leeres `task_id` → `None`) |
| AC-1357.2 | 2 | `tests/test_progress_records.py` (effective_percent) |
| AC-1357.3 | 4 | `tests/test_progress_store.py` (Roundtrip, Korrupt-Pfad) |
| AC-1357.4 | 4 | `tests/test_progress_store.py` (write_atomic-Recorder, keine Fremd-Writer) |
| AC-1357.5 | 7 | `tests/test_progress_plan_projection.py` |
| AC-1357.6 | 7 | `tests/test_progress_plan_projection.py` (Override, zweite Zeile, Natural-Sort) |
| AC-1357.7 | 2, 8 | `tests/test_progress_records.py` (totals), `tests/test_progress_render.py` (Kopfzeile `60% (6/10)` und mit Override `70% (7/10)`) |
| AC-1357.8 | 8 | `tests/test_progress_render.py` (Spalten, Env-Identifier, `db`/`host`/`port` verworfen) |
| AC-1357.9 | 8 | `tests/test_progress_render.py` (Styles, Degradation, kein HTML/ANSI) |
| AC-1357.10 | 9, 10 | `tests/test_progress_render.py` (Defaults, Normalizer, drei Findings), `tests/test_progress_cli.py` (off/disabled) |
| AC-1357.11 | 10 | `tests/test_progress_cli.py` (Exit 0/1/2, Alias, Mode-Exklusivität) |
| AC-1357.12 | 10 | `tests/test_progress_cli.py` (Konsumenten-Simulation a-d) |
| AC-1357.13 | 1, 8, 9 | `tests/test_progress_ledger_conventions.py` (`"progress"` in `_NEW_MODULES`), Renderer ohne Provider-Parameter |
| AC-1357.14 | 4, 9, 10, 11 | Nachbar-Regressionen; `--fill-defaults`-Pin (`_load_schema_defaults` ohne `progress.display`); ohne Events leere Ausgabe |
| AC-1357.15 | 11 | `tests/test_context_budgets.py`, `tests/test_rules_activation_gate.py`; nur lazy Rule + CLI-Referenz geändert |
| AC-1357.16 | 6 | `tests/test_progress_store.py` (Multiprozess, Stale-Lock, Timeout) |
| AC-1357.17 | 3, 4, 10 | `tests/test_progress_store.py` (Scope-Präzedenz, kein Default-Bucket), `tests/test_progress_cli.py` (Containment, `--plan-id`-Präzedenz) |
| AC-1357.18 | 1, 5 | `tests/test_progress_records.py` (ts-String), `tests/test_progress_store.py` (Schema-Gate, ts-Parse-Ordnung, Dateiname-Tie-Break) |
| AC-1357.19 | 6 | `tests/test_progress_store.py` (Symlink-Escape) |

Weitere Checks:
- **Jeder Task hat einen Test.** Task 11 testet die Doku; Tasks 1-10 testen Verhalten. Kein Task ohne Lauf-Zeile.
- **Keine Platzhalter:** alle Pfade, Symbole, Signaturen und Commit-Messages sind konkret; `Interfaces:` ist in jedem Task gefüllt.
- **Ownership/Overlap:** Tasks laufen sequentiell (keine Parallelgruppen). Innerhalb von PR 1 sind `progress.py` und die Testdateien je Phase genau einem Task zugeordnet; innerhalb von PR 2 gilt dasselbe (Tasks 8/9 teilen `test_progress_render.py`, Tasks 10/11 teilen `test_progress_cli.py` sequentiell). PR 2 ist über `progress.py` sequentiell von PR 1 abhängig.
- **`pipeline_stages`:** `implement: 1` ist gesetzt und zeigt auf Execution-Map-Schritt 1 (`developer`), einen gültigen Implementer für die Stage.
- **Kein Provider-Code:** `progress.py` enthält keine Provider-Literale und keinen `if provider ==`-Zweig; der bestehende Ratchet erzwingt es (AC-13).
- **Bewusste Defaults statt offener Fragen:** OQ-1 (verschachtelt), OQ-3 (Voll-Override), OQ-4 (Snapshot), OQ-5 (`auto` = Markdown, Balken opt-in), OQ-6 (default-on, Ausgabe nur bei CLI-Nutzung), OQ-7 (Agent nur explizit), OQ-8 (Keep), OQ-9 (advisory Intervall), OQ-10 (eine Rule-Zeile), OQ-11 (Lock dupliziert), OQ-12 (keine Normalisierung), OQ-13 (dokumentierter Default). OQ-2 ist durch M4 entschieden. Keine offene Frage über die dokumentierten Defaults hinaus.
