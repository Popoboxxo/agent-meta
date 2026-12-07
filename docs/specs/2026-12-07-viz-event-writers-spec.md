# Viz Event Writers: Unification, Lock Robustness, Legacy Rotation — Spec

> Status: APPROVED (2026-12-07)
> **Entscheidung 2026-12-07:** D1–D5 wie empfohlen bestätigt (Nutzer).
> **Issue:** #1267 (`improvement(viz): unify three event writers, stale lockfile expiry, rotate legacy events.jsonl`) — Titel nennt drei Writer, verifiziert sind **vier** (Nachtrag im Issue, 2026-12-07).
> **spec-id:** `SPEC-viz-event-writers-2026-12-07`
> **Basis:** `main` @ `bbc62ff8` (Zeilenangaben in diesem Checkout re-verifiziert am 2026-12-07).
> **Ablage (Publikationsziel):** `docs/specs/2026-12-07-viz-event-writers-spec.md` (matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:60`).
> **Klassifikation:** L / **Bounded** (Begründung unten; ~10–12 Dateien über drei PRs, jeder PR einzeln M).
> **Verwandt:** #1479 (gemerged, vier Writer als Baseline in `docs/specs/2026-12-07-viz-event-source-spec.md:98-104` und AC-1479.14), #1257/#1256 (Hook-Kernel; der Hook-Writer sollte dort mitgedacht werden), #120 (geschlossen, Cross-Provider-Hook-System für viz-log), #1272 (Viz-Provider-Agnostik), #1186 (`artifact-locations`, State-Ort `.meta-viz/`).

## Problem

Vier Writer schreiben dieselbe Eventdatei, mit drei unterschiedlichen Schemata, drei
Wurzel-Auflösungen und zwei Lock-Varianten (eine davon ohne Altersprüfung). Dazu wächst die
Legacy-Datei unbegrenzt, und der einzige Writer, der Session-Dateien erzeugen könnte, ist
toter Code.

| # | Writer | Stelle (verifiziert @ `bbc62ff8`) | Ziel | Schema | Lock |
|---|---|---|---|---|---|
| W1 | `viz_logger.write_event_safe` | `scripts/viz-logger.py:82-118`, Append `:103`; Aufrufer `:378` (MCP), `:712` (CLI) | `.meta-viz/events.jsonl` (`EVENT_LOG` `:51`, `:64`) | `event`,`agent`,`provider`, … (`_build_event_from_args` `:121-153`) | Lockfile `:91`, `O_EXCL` `:96`, `finally`-Remove `:109-113`; **keine** Altersprüfung |
| W2 | `hook_gate_viz_log.main` | `hooks/1-generic/lib/hook_gate_viz_log.py:15-49`, Append `:45-46` | `".meta-viz"` **cwd-relativ** `:42-43` | `ts`,`event=tool_call`,`agent`,`tool`,`provider` `:28-34` | keiner |
| W3 | `viz.write_event` | `scripts/lib/viz.py:765-780`, Append `:776` | `get_event_log_path` `:753-762`: Session-Datei nur mit `session_id`, sonst Legacy | beliebiges `dict` | nur prozessinternes `RLock` `:57`, `:776` |
| W4 | `ConfigWatcher._emit` | `scripts/admin-server.py:2146-2159`, Append `:2158-2159`; Pfad `:2089`; Instanz `:7348` | `.meta-viz/events.jsonl` | `ts`,`type`,`path` `:2151-2155` — **kein `event`-Key** | keiner |

**Konsument:** `scripts/viz-report.py` `build_session_state` `:104-213`; Schleife `:140`,
`ts`-Skip `:141-144`, `event_type = ev.get("event", "")` `:145`, Agent `:146`,
Session-Fenster `:148-150`; `tool_call`-Zweig `:189-194`. `/api/state` `:783-790`,
`/api/events` `:819`, `/api/clear-log` `:825-844` (Truncate `:834`).

### Befunde

- **P1 — Zwei Schemata auf einer Datei.** `ConfigWatcher`-Zeilen haben kein `event`.
  Der Konsument verzweigt auf `event` (`:145`) und trifft für sie **keinen** Branch (kein
  Timeline-Eintrag, kein Agent-Update) — aber `:148-150` setzt `session_start`/`session_end`
  für **jedes** Event mit `ts`. Config-Änderungen verschieben damit Fenster und
  `duration_sec`, ohne sichtbar zu sein.
- **P2 — Stale Lockfile blockiert dauerhaft.** Crash zwischen `O_EXCL`-Create (`:96`) und
  Remove (`:111`) ⇒ alle Folge-Writes scheitern nach 10 × 0,1 s mit einer stderr-Warnung
  (`:118`); Events gehen still verloren.
- **P3 — Legacy-Log wächst unbegrenzt.** `cleanup_old_sessions` globbt nur
  `events-*.jsonl` (`:896`); `events.jsonl` wird nie erfasst, es gibt keinen Size-Cap.
- **P4 — Drei Wurzeln.** Hook cwd-relativ (`hook_gate_viz_log.py:42`), `viz-logger.py`
  über Modul-Konstante `PROJECT_ROOT` (`:49-51`, `--root`-Override `:54-64`), `viz.py`
  über expliziten Parameter (`:765`), Admin über `self.root` (`:2089`). Im
  Submodul-Checkout driften die Pfade.
- **P5 — Kein prozessübergreifender Lock für W2/W4, und W3 deckt nur den eigenen Prozess
  ab.** `RLock` (`:57`) serialisiert Threads, nicht Prozesse.
- **P6 — W3 ist toter Code.** `grep -rn "write_event\b"` findet außer der Definition
  keinen Aufrufer (der System-Review 2026-10-07, `docs/reviews/2026-10-07-system-review.md:118`,
  führte ihn als tote Funktion). Konsequenz: Es wird heute **keine** Session-Datei
  geschrieben; `cleanup_old_sessions` (`:884-910`) und `list_sessions` (`:870-881`)
  pflegen ein Namensschema, das nichts erzeugt. Die Legacy-Datei ist der einzige reale
  Zielpfad, und `read_events()` (`:807-867`) liest standardmäßig genau sie (`:813-815`).

### Zeilendrift gegenüber dem #1267-Kommentar

Der Kommentar vom 2026-12-07 nennt `viz.py:520-529`, `:543`, `:663` und
`viz-report.py:144`, `:147-149`. Diese Anker sind nach dem Merge von #1479 (neue
`parse_event_source`/`viz_log_required`-Funktionen in `scripts/lib/viz.py:521-587`)
verschoben. Gültig sind heute: `viz.py:765-780` (`write_event`), `:776` (Append),
`:884-910` (Cleanup, Glob `:896`); `viz-report.py:145` (`event_type`), `:148-150`
(Session-Fenster). Die Angaben zu `admin-server.py` (`:2089`, `:2146-2159`,
`:2151-2155`, `:2158-2159`, `:7348`), `hook_gate_viz_log.py:28-34`, `:45` und
`viz-logger.py:82-118`, `:103` sind unverändert gültig.

## Ziel

1. **Ein Append-Primitive** als Single Source of Truth für alle vier Writer
   (W1–W4), mit einem gemeinsamen Lock- und Fehlerpfad.
2. **Ein on-disk-Schema für maschinelle Events** (Entscheidung D2): `ConfigWatcher`
   schreibt konform zum dokumentierten `event`-Schema oder wird am Lese-Pfad adaptiert.
3. **Lock ohne Dauerblockade:** Nach einem Crash ist der nächste Write möglich, ohne
   dass das Event still verloren geht.
4. **Legacy `events.jsonl`:** Retention + Size-Cap mit Rotation in ein Archiv, das die
   bestehende Cleanup-Logik erfassen kann.
5. **Tests für die zwei ungetesteten Lücken** (Lock-Staleness, Log-Wachstum) plus
   Mehrprozess-Schreibtest.

## Nicht-Ziele

- **Kein Wechsel des Default-Ziels auf Session-Dateien** in dieser Spec (Entscheidung D3).
  `read_events()` und das Dashboard bleiben auf der Legacy-Datei; die Session-Datei-Adoption
  ist ein eigener Folge-Schritt.
- Keine Änderung an `viz.event_source`/`viz_log_required`/`viz-source.json` (#1479).
- Keine Änderung der `/api/state`-Rückgabeform außer der in D2 begründeten Toleranz.
- Kein Umbau des Admin-SSE-Fanouts (`admin-server.py:2162-2169`).
- Keine neue Event-Klasse im Timeline-Vokabular außer der dokumentierten Config-Zeile (D2).
- Kein Rebaseline außer dem durch eine echte Änderung an `hooks/1-generic/**` erzwungenen
  (AC-1267.9).

## Entscheidungen (Vorschlag, im Approval zu bestätigen)

| ID | Frage | Empfehlung | Begründung |
|---|---|---|---|
| **D1** | Wie wird W2 (Hook) an den gemeinsamen Writer angebunden? | **O1: dünner CLI-Aufruf** an ein Append-Kommando (`scripts/viz-logger.py --append-event …` oder ein schlankes `scripts/viz-append.py`), Pfad-Auflösung wie `hooks/1-generic/lifecycle-check.sh:73-77` (Deployment-Layout → `$PWD/.agent-meta/scripts`), fehlt das Skript: fail-open `exit 0`. Alternativen: **O2** geteiltes stdlib-Modul, byte-gleich in `hooks/1-generic/lib/` gespiegelt und per Test erzwungen; **O3** Hook-Writer bleibt separat, nur Schema/Lock-Semantik angeglichen. | Das Issue fordert ausdrücklich den dünnen CLI-Aufruf. O1 ist der einzige Weg zu buchstäblich einem Writer; O2 vermeidet den Prozess-Overhead, kostet aber eine zweite deployte Kopie; O3 löst P5 für W2 nicht. Preis von O1: **zwei** Python-Prozesse pro Tool-Call statt heute einem (`viz-log.sh:26` startet bereits `hook_gate_viz_log.py`; der Hook startet zusätzlich das Append-Kommando), daher Fast-Path ohne schwere Imports und Latenz als Q1-Risiko. |
| **D2** | Schema-Vereinheitlichung für W4 (`ConfigWatcher`) | **A: migrate** auf `event`-Schema, `event: "config_change"`, `payload: {type, path}`, Agent `admin-server`; **plus B** als Lese-Toleranz für historische Zeilen (`normalize_event`). Option **C (leave + document)** wird verworfen. | A macht den Writer konform und den Eintrag sichtbar; B ist ein billiger Schutz für alte Dateien in Bestandsprojekten (Datei ist gitignored und ephemer, aber oft langlebig). C lässt P1 bestehen. Der Konsument bekommt einen expliziten `config_change`-Zweig (Timeline-Zeile, **nicht** im Session-Fenster `:148-150`). |
| **D3** | Session-Datei `events-<session>.jsonl` als Default-Ziel? | **Nein, defer.** Erst wenn ein Erzeuger existiert und `read_events`/Dashboard folgen; eigenes Issue. | Sonst müsste `read_events()` das Fenster wechseln, das Dashboard liest die Legacy-Datei (`:813-815`), und `list_sessions`/`cleanup` blieben ohne Erzeuger. Diese Spec hält den Lesepfad stabil. |
| **D4** | Lock-Mechanismus für P2/P5 | **mtime-Verfall (30 s, konfigurierbar) + Lock-freier `O_APPEND`-Fallback** nach erschöpften Retries (eine Zeile < 4 KB, auf POSIX atomar) mit lauter Warnung. Alternative: `fcntl.flock`/`msvcrt.locking` (OS gibt den Lock beim Prozessende frei, kein Stale-Begriff), aber plattformspezifisch und größerer Eingriff. | Der Verfall ist die minimale portable Korrektur des gemeldeten Fehlers; der Fallback stellt sicher, dass ein Event nie mehr still verloren geht. `flock` bleibt als Option dokumentiert. |
| **D5** | Rotation von `events.jsonl` | Bei `size > 10 MiB` unter demselben Lock atomar nach `.meta-viz/archive/events.jsonl.<UTC-Stamp>` verschieben (`os.replace`, Muster `scripts/lib/fleet_protocol.py:328-345`), dann neu beginnen. Cleanup erfasst `archive/` mit `retention_days`; `list_sessions` bleibt unberührt. | Ein `events-legacy-<ts>.jsonl` im Hauptverzeichnis würde von `list_sessions` (`:877-881`) als Session-ID fehlinterpretiert. Das Archiv-Verzeichnis trennt das sauber. |

## Interface Contracts

### `scripts/lib/viz.py` (erweitert)

```python
# Constants (defaults; config override via viz.* is an open question, R1)
LOCK_STALE_SECONDS = 30
LEGACY_MAX_BYTES = 10 * 1024 * 1024
ARCHIVE_DIRNAME = "archive"


def append_event(
    project_root: Path,
    event: dict,
    *,
    session_id: str | None = None,
    log: SyncLog | None = None,
) -> bool:
    """Append one event through the single writer. Never raises.

    Sets ``ts`` if missing, normalises the target path via
    get_event_log_path(), takes the cross-process lock (mtime expiry +
    lock-free O_APPEND fallback, D4) and rotates the legacy file first when
    it exceeds LEGACY_MAX_BYTES (D5). Returns True iff the line was written.
    Error path: one warning through ``log`` (and one stderr warning, like
    viz-logger.py:118) and False -- mirrors today's fail-open behaviour.
    """


def normalize_event(raw: dict) -> dict:
    """Map a persisted line to the documented event schema (D2/B).

    Already-conforming lines pass through unchanged. A ConfigWatcher line
    ({ts, type, path}) becomes {ts, event: "config_change", agent:
    "admin-server", payload: {type, path}}. Unknown shapes keep their keys and
    get event="" so the consumer's existing branches stay inert.
    """


def rotate_legacy_event_log(
    project_root: Path,
    *,
    max_bytes: int = LEGACY_MAX_BYTES,
    log: SyncLog | None = None,
    dry_run: bool = False,
) -> Path | None:
    """Move an oversized events.jsonl into archive/; return the archive path.

    No-op (None) below the cap or when the file is absent. ``dry_run`` reports
    the action without writing. Called by append_event() under the lock and by
    the sync cleanup stage.
    """
```

### `scripts/viz-logger.py` (delegiert)

- `write_event_safe(event)` (`:82-118`) bleibt als Name für die bestehenden Aufrufer
  (`:378`, `:712`) erhalten und delegiert an `viz.append_event(PROJECT_ROOT, event)`.
- Der Lockfile-Code (`:91-113`) und die stille Retry-Schleife entfallen; die Warnung bei
  Fehlschlag (`:118`) bleibt (Text unverändert, damit bestehende Tests nicht brechen).
- Das Modul bleibt standalone lauffähig (eigener `sys.path`-Einschub für `lib`).

### `hooks/1-generic/lib/hook_gate_viz_log.py` (D1 = O1)

- Baut das Event weiter selbst (`:28-40`), schreibt aber nicht mehr selbst: es ruft das
  Append-Kommando mit expliziter Wurzel (`--root`) auf und bleibt fail-open (`:47-48`).
- `viz_dir = ".meta-viz"` (`:42`) entfällt als cwd-Abhängigkeit.
- Fehlt das Ziel-Skript (Deployment ohne `scripts/`), verhält sich der Hook wie heute:
  `exit 0` ohne Event. Das ist die dokumentierte Best-Effort-Grenze.

### Append-Kommando (neu; Ziel von D1/O1)

```text
python3 scripts/viz-logger.py --append-event --root <project-root> \
    --event tool_call --agent <name> --provider <name> [--tool <tool>] [--payload <json>]
```

- Ein eigener, schlanker Einstiegspunkt (`scripts/viz-append.py`) mit identischen Flags ist
  gleichwertig; Default ist der eigene Einstiegspunkt, weil `viz-logger.py` heute für alle
  Modi `argparse` + `http.server` lädt. Die Wahl ist Implementierungsdetail.
- Exit-Code immer `0` (fail-open); ein Write-Fehler erzeugt eine stderr-Zeile, aber keinen
  Exit != 0.
- `--root`-Auflösungsreihenfolge im Hook (Python): (1) explizites `--root` aus dem
  Hook-Payload/Adapter, falls vorhanden → (2) `SOC_AGENT_META_ROOT`/`AM_PROJECT_DIR`
  (bestehende Konvention, `hooks/1-generic/sync-on-config-change.sh:8`) → (3)
  Deployment-Layout `<hook-dir>/../../scripts` (Muster `lifecycle-check.sh:73-77`) →
  (4) `$PWD/.agent-meta/scripts` → (5) fail-open ohne Event.

### `scripts/admin-server.py` (`ConfigWatcher`)

- `_emit` (`:2146-2159`) schreibt über `viz.append_event(self.root, event)` statt über
  `self._events_path.open("a")` (`:2158`); das Event wird mit `event: "config_change"`,
  `agent: "admin-server"`, `payload: {type, path}` gebaut (D2/A).
- Der SSE-Fanout (`:2162-2169`) bleibt unverändert und läuft auch bei Write-Fehler.
- `self._events_path` (`:2089`) bleibt für den Log-Hinweis (`:7412`) und als Lock-Ziel.

### `scripts/viz-report.py` (Lese-Toleranz + sichtbarer Config-Eintrag)

- Die Event-Schleife (`:140-150`) normalisiert zuerst (`normalize_event`), führt dann die
  bestehende Branch-Kette.
- `config_change` erhält einen eigenen Zweig (Timeline-Marker, z. B. `⚙`), wird aber
  **nicht** für `session_start`/`session_end` gewertet (Session-Fenster nur aus
  Agent-/Session-Events).
- Unbekannte Events ohne `event`-Key bleiben inert; sie dürfen das Fenster nicht mehr
  verschieben.

## Datenfluss

```
W2 Hook (viz-log.sh:26) ------+
W1 viz-logger (MCP/CLI) ------+
W3 viz.write_event -----------+  (delegiert in PR-A; Session-Ziel bleibt D3-deferred)
W4 ConfigWatcher -------------+
                          |
                          v
              viz.append_event(project_root, event)      <- ein Writer
                    |            |             |
            mtime-Lock (D4)   rotation (D5)   normalize (D2)
                    |            |             |
                    v            v             v
        .meta-viz/events.jsonl  archive/events.jsonl.<ts>
                    |
        viz-report.read_events() --> build_session_state()
                    |                    |
                    v                    v
              /api/state            Timeline (config_change sichtbar,
                                    nicht im Session-Fenster)
```

## Acceptance Criteria

1. **AC-1267.1 (ein Append-Ort):** Ein Quelltext-Scan über `scripts/` und `hooks/*.py`
   findet auf dem Event-Log-Pfad genau **eine** Append-Stelle (das gemeinsame Primitive).
   Der bestehende Scan `tests/test_viz_event_source.py:480-515` (`test_t7_no_fifth_event_log_writer`,
   AC-1479.14) wird bewusst auf die neue, kürzere Liste aktualisiert; er darf nicht
   abgeschwächt werden (weiterhin exakte Liste + exakte Anzahl, keine „mindestens ein"-Assertion).
2. **AC-1267.2 (ConfigWatcher-Schema):** Ein Test ruft `ConfigWatcher._emit` (oder
   `append_event` mit dem Config-Event) gegen `tmp_path` und prüft: die Zeile hat einen
   `event`-Key (`config_change`), `payload.type ∈ {config-created, config-modified}`,
   `payload.path` und `ts`; die Zeile ist gültiges JSONL.
3. **AC-1267.3 (Konsument):** `build_session_state` über eine Liste aus einem
   `agent_start`-, einem `config_change`- und einem `agent_end`-Event liefert
   `session_start`/`session_end` ausschließlich aus den Agent-Events und eine
   Timeline-Zeile für `config_change`. Gegenprobe: Eine Legacy-Zeile ohne `event`
   (`{ts, type, path}`) verändert das Fenster nicht.
4. **AC-1267.4 (Hook delegiert):** Ein Lauf von `hook_gate_viz_log.main` mit einem
   Tool-Payload schreibt genau eine Zeile über `append_event` (gemockt oder über ein
   Fake-Projekt-Layout, `--root` gesetzt); ohne auffindbares Append-Skript ist der
   Rückgabewert `0` und es entsteht keine Datei (fail-open). Mindestens der `--root`-Fall
   und der Fail-open-Fall sind getestet; die Auflösungskette ist im Contract dokumentiert.
5. **AC-1267.5 (Lock-Verfall):** Liegt ein Lockfile mit mtime in der Vergangenheit
   (> `LOCK_STALE_SECONDS`), gelingt der nächste Append, das Lock ist danach entfernt
   und kein Event fehlt. Ein frisches Lock führt nach den Retries zu einem erfolgreichen
   Lock-freien Append (Rückgabe `True`) und genau einer Warnung, nicht zu Event-Verlust.
6. **AC-1267.6 (Mehrprozess):** N Prozesse × M Events (z. B. 4 × 25) erzeugen
   N × M Zeilen, jede gültiges JSON, ohne verschmolzene oder abgeschnittene Zeile
   (Test mit `multiprocessing`, POSIX-Pfad; Windows-Verhalten dokumentiert).
7. **AC-1267.7 (Rotation):** Eine `events.jsonl` über dem Cap wird nach
   `.meta-viz/archive/events.jsonl.<UTC-Stamp>` verschoben, eine neue Datei beginnt; die
   Archivdatei wird nach `retention_days` entfernt; `events-*.jsonl` bleibt unverändert
   erfasst. `--dry-run` schreibt nichts und meldet die geplante Aktion. Schlägt `os.replace`
   fehl (Windows: offener Leser-Handle), wird genau einmal wiederholt und danach die Grenze
   dokumentiert — kein Throw, kein Datenverlust (die Datei bleibt unverändert).
8. **AC-1267.8 (kein Regression am Lesepfad):** `read_events` liefert über einer Datei
   mit gemischten Schemata und einer abgeschnittenen Zeile weiterhin alle gültigen Events
   (bestehende OSError-Toleranz `:860-866` bleibt); `/api/clear-log` (`:825-844`) bleibt
   funktionsgleich.
9. **AC-1267.9 (Baseline-Kontrolle):** Bewegt eine Änderung an
   `hooks/1-generic/lib/hook_gate_viz_log.py` oder `hooks/1-generic/viz-log.sh` die
   AC-01-Baseline, sind **nur** die betroffenen Einträge
   (`tests/fixtures/ac01-baseline/hashes.json:118`, `:607` bzw. `:140`, `:629`) über
   `scripts/rebaseline.py` mit Begründung im PR-Body bewegt; alle anderen Einträge
   bleiben byte-gleich.
10. **AC-1267.10 (provider-agnostisch):** In den berührten Dateien entsteht kein
    Vergleich auf einen Provider-Namen als Verzweigung (Muster aus dem
    `provider-agnostic`-Skill).
11. **AC-1267.11 (Doku):** `docs/architecture/` beschreibt den einen Writer, das Archiv
    und den Lock-Verfall; `docs/INDEX.md` erhält eine Zeile für diese Spec
    (Muster `:302-306`).

## Offene Fragen + Risiken

**Q1 (D1) — Hook-Anbindung.** Default O1 (CLI). Kostenpunkt: ein Prozessstart pro
Tool-Call. Wenn die Latenz im Test messbar stört, ist O2 (gespiegeltes Modul) die
Alternative, nicht O3.

**Q2 (D2) — ConfigWatcher-Zielpfad.** Default: weiterhin Legacy-Datei (`:2089`), da
Session-Dateien heute nicht existieren (D3). Nach D3-Adoption muss die Zuordnung
erneut geprüft werden.

**Q3 (D3) — Session-Datei-Adoption.** Default: eigenes Issue nach dieser Änderung.
Kriterium: `read_events`/Dashboard lesen das aktuelle Session-Fenster und
`cleanup_old_sessions` hat einen Erzeuger.

**Q4 (D4) — Lock-Mechanismus.** Default mtime-Verfall + atomarer Fallback. Wenn ein
Reviewer Plattform-Parität (Windows) höher gewichtet, ist `msvcrt`-Fallback nötig;
sonst bleibt die Windows-Grenze dokumentiert.

**Q5 (D5) — Cap und Retention.** Default 10 MiB / 7 Tage (bestehender
`retention_days`-Parameter `:884`). Werte werden nicht zusätzlich konfigurierbar
gemacht, solange es keine Nutzeranfrage gibt.

**Q6 (F7) — Ist Schema-Änderung architektonisch?** Die Event-Datei ist privater,
gitignored Laufzeit-Zustand (`.meta-viz/`, `get_gitignore_entries` `:913-919`), kein
öffentlicher Contract; der Konsument wird tolerant. Empfehlung: **Bounded**. Falls der
Reviewer F7 anders liest, ist die kleinste Auflösung ein Design-Abschnitt in dieser
Spec, kein separates Design-Dokument (Formulierung wie
`docs/specs/2026-12-07-viz-event-source-spec.md:190-197`).

**R1.** Ein konfigurierbarer Cap/Lock-Wert wäre ein neuer Schema-Key; #1479 hat gezeigt,
dass ein optionaler Key mit Default Baseline-Nebenwirkungen haben kann. Deshalb
Konstanten statt Config (Default), bis ein echter Bedarf belegt ist.

**R2.** Lock-Verfall hat ein Doppel-Halter-Fenster (zwei Prozesse entfernen gleichzeitig).
Minderung: Re-Stat vor dem Unlink und `O_APPEND`-Einzelwrite (atomar unter POSIX für
Zeilen < `PIPE_BUF`).

**R3.** Der Hook-Delegationspfad ist zur Laufzeit von der Deployment-Struktur abhängig
(Submodule vs. Standalone). Minderung: derselbe Suchpfad wie
`lifecycle-check.sh:73-77`, fail-open ohne Event.

**R4.** Ein Umbau von `viz-logger.py` berührt den MCP-/HTTP-Server (`:378`); ein Fehler
dort würde den Dashboard-Live-Pfad treffen. Minderung: `write_event_safe` bleibt als
Fassade, nur der innere Pfad wechselt, bestehende MCP-Tests bleiben grün.

**R5.** #1479's Baseline-Test (`test_t7_no_fifth_event_log_writer`) ist ein bewusster
Snapshot. Er muss im selben PR wie der Writer-Umbau angepasst werden, sonst ist die
Suite rot; die Anpassung darf die Assertion nicht lockern.

## PR-Split

| PR | Inhalt | Dateien (ca.) | Abhängig von |
|---|---|---|---|
| **PR-A** (Writer + Schema) | `viz.append_event`/`normalize_event`, `viz-logger.py`-Delegation, Hook-Delegation (D1), `ConfigWatcher` (D2/A), `viz-report`-Toleranz + `config_change`-Zweig, Test-Datei, AC-1479.14-Scan-Update, ggf. Baseline (AC-1267.9) | ~7–8 | — |
| **PR-B** (Lock) | mtime-Verfall + atomarer Fallback im gemeinsamen Primitive, Mehrprozess-/Stale-Tests | ~2–3 | PR-A |
| **PR-C** (Rotation) | `rotate_legacy_event_log`, Archiv-Verzeichnis, Cleanup-Erweiterung, Dry-Run-Test, Doku | ~3 | PR-A |

Reihenfolge bindend: B und C bauen auf der Writer-API aus A. Jeder PR ist einzeln M und
testbar; die Summe ist L. Kein PR ändert den Default-Zielpfad (D3).

## Trace-Anker

- `spec-id: SPEC-viz-event-writers-2026-12-07`
- Issue **#1267**; Baseline **#1479**
  (`docs/specs/2026-12-07-viz-event-source-spec.md:98-104`, AC-1479.14 `:616-624`) —
  diese Spec widerspricht der dortigen Aussage „vier Writer" nicht: sie bestätigt sie und
  ändert sie erst nach Umsetzung von PR-A kontrolliert (AC-1267.1). Anker-Hinweis:
  AC-1479.14 zitiert `scripts/lib/viz.py:543`; die Append-Stelle liegt heute bei `:776`.
- **#1267-Nachtrag** (Issue-Kommentar 2026-12-07, `ConfigWatcher` als vierter Writer) ist
  die Scope-Entscheidung: `ConfigWatcher` gehört in den Scope (PR-A), weil Schema und
  Zielpfad ohne ihn nicht vereinheitlichbar sind.
- **#1257/#1256** Hook-Kernel: die Hook-Anbindung (D1) muss dort später aufgehen; diese
  Spec zeigt keine fünfte Schreibstelle.
- **#120** (geschlossen), **#1272**, **#1186** (`artifact-locations`, State-Ort).
- Der Plan MUSS `**Spec:** docs/specs/2026-12-07-viz-event-writers-spec.md` und diesen
  `spec-id` referenzieren.
