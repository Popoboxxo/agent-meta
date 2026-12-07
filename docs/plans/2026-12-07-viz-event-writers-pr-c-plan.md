---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task 1 (Agent developer)
status: geplant
date: 2026-12-07
rev: 1
spec-id: SPEC-viz-event-writers-2026-12-07
klasse: M / Bounded (PR-C of 3)
pr: C
pr-boundary: rotation + archive retention + documentation
depends-on: [A]
base-commit: baba4d11
branch: feat/1267-viz-event-writers-c
refs:
  - "#1267"
  - "#1479"
---

# Viz Event Writers PR-C Implementation Plan

> Status: geplant, Rev. 1. Spec `APPROVED` (2026-12-07).
> **PR-C von 3** (Split bindend): Rotation des Legacy-Logs, Archiv-Retention und
> Doku. **Voraussetzung: PR-A ist gemerged** (`append_event` existiert);
> unabhängig von PR-B, aber der Merge von PR-B ist Voraussetzung für den Start
> dieses PRs (Split-Reihenfolge A → B → C).
> Arbeit ausschließlich im Worktree `/tmp/opencode/agent-meta-1267-c` auf
> Branch `feat/1267-viz-event-writers-c`, Basis `main` (Stand nach PR-B-Merge).

**Goal:** `events.jsonl` wächst nicht mehr unbegrenzt: über 10 MiB wird die Datei unter dem Writer-Lock atomar nach `.meta-viz/archive/events.jsonl.` plus UTC-Stempel (`%Y%m%dT%H%M%S%fZ`, z. B. `events.jsonl.20261207T120000000000Z`) verschoben und neu begonnen; die bestehende Cleanup-Logik entfernt Archivdateien nach `retention_days` (7 Tage Default) und erfasst `events-*.jsonl` unverändert.

**Architecture:** `scripts/lib/viz.py` erhält `rotate_legacy_event_log` plus `LEGACY_MAX_BYTES`/`ARCHIVE_DIRNAME`; `append_event` rotiert vor dem Append unter dem Lock, `cleanup_old_sessions` rotiert zu Beginn und prunt das Archiv. Das Archiv-Verzeichnis hält `list_sessions` (`:870-881`) aus dem Spiel, weil dessen Glob nur direkt unter `.meta-viz/` greift.

**Tech Stack:** Python 3.9+ Stdlib (`os.replace`, `pathlib`, `datetime`), pytest; `os.replace`-Muster wie `scripts/lib/fleet_protocol.py:328-345`.

**Spec:** docs/specs/2026-12-07-viz-event-writers-spec.md
(Arbeitskopie bis zur Publikation: `.tmp/2026-12-07-viz-event-writers-spec.md`)

## Trace-Anker

- `spec-id: SPEC-viz-event-writers-2026-12-07` (Spec `APPROVED` 2026-12-07).
- Issue **#1267**; Entscheidung **D5** (10 MiB Cap, Archiv unter `.meta-viz/archive/`, 7 Tage Retention), offene Frage **Q5**, Risiko **R1** (Konstanten statt Config).
- Acceptance Criteria dieses PRs: AC-1267.7, AC-1267.11, AC-1267.10; AC-1267.8 als Regression am Lesepfad.

## Global Constraints

- **Kein Namensschema-Bruch:** Archivdateien heißen `events.jsonl.` plus UTC-Stempel (`%Y%m%dT%H%M%S%fZ`) unter `.meta-viz/archive/`; niemals `events-*.jsonl` im Hauptverzeichnis (würde von `list_sessions` als Session-ID gelesen).
- **Konstanten statt Config (R1/Q5):** `LEGACY_MAX_BYTES = 10 * 1024 * 1024`, `ARCHIVE_DIRNAME = "archive"`; kein neuer `viz.*`-Key.
- **Kein Throw, kein Datenverlust:** Schlägt `os.replace` fehl, wird genau einmal wiederholt; danach bleibt die Datei unverändert und die Funktion liefert `None` (AC-1267.7).
- **`dry_run` schreibt nichts:** weder Rotation noch Retention-Löschung.
- **Genau eine regex-treffende Append-Zeile:** Rotation verwendet `os.replace`, keine zusätzliche `open(..., "a")`-Stelle.
- **Providers-agnostisch:** kein `if provider == ...` in den berührten Dateien (AC-1267.10).
- **Tests:** Keine volle Suite lokal (CI ist das Gate). Gezielte Aufrufe mit `--basetemp=/tmp/opencode/pytest-viz-writers-c` (System-Temp-Sink, nie der Working Tree).

## File Structure

- Modify: `scripts/lib/viz.py` — `LEGACY_MAX_BYTES`, `ARCHIVE_DIRNAME`, `rotate_legacy_event_log`, Rotation in `append_event` und `cleanup_old_sessions`, Archiv-Retention.
- Modify: `tests/test_viz_event_writers.py` — Rotations-, Dry-Run-, Fehler- und Retention-Tests.
- Create: `docs/architecture/08-viz-event-log.md` — ein Writer, Lock-Verfall, Archiv.
- Modify: `docs/INDEX.md` — eine Spec-Zeile im `specs`-Tabellenblock (Muster `:302-307`).

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | `rotate_legacy_event_log` + Rotation in `append_event` | developer | — | Über dem Cap verschoben nach `archive/events.jsonl.` plus UTC-Stempel, neue Datei beginnt; Dry-Run schreibt nichts (AC-1267.7) |
| 2 | Archiv-Retention in `cleanup_old_sessions` | developer | 1 | Archivdateien älter als `retention_days` entfernt, `events-*.jsonl` unverändert erfasst, Dry-Run löscht nichts (AC-1267.7) |
| 3 | Architektur-Doku + INDEX-Zeile | technical-writer | 1, 2 | Doku nennt Writer, 30-s-Lock-Verfall, 10-MiB-Archiv; INDEX verlinkt die Spec (AC-1267.11) |

---

### Task 1: Rotation des Legacy-Logs

**Files:**
- Modify: `scripts/lib/viz.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `scripts/lib/viz.py:LEGACY_MAX_BYTES: int = 10 * 1024 * 1024`; `scripts/lib/viz.py:ARCHIVE_DIRNAME: str = "archive"`; `scripts/lib/viz.py:rotate_legacy_event_log(project_root: Path, *, max_bytes: int = LEGACY_MAX_BYTES, log: SyncLog | None = None, dry_run: bool = False) -> Path | None`. Consumes: `get_event_log_path` (`:753-762`), `get_viz_dir` (`:748-750`), `SyncLog.note`/`warning` (`scripts/lib/log.py:93`, `:65`), Writer-Lock aus PR-A/PR-B.

**Depends on:** — (Startpunkt des PRs; PR-A/PR-B gemerged)

- [ ] Step 1: Tests ergänzen: `test_c1_rotate_moves_oversized_log` (`events.jsonl` mit 100 Bytes, `rotate_legacy_event_log(root, max_bytes=10)`: Rückgabe ist ein Pfad unter `.meta-viz/archive/` mit Präfix `events.jsonl.`, Original existiert nicht mehr, Archivinhalt byte-gleich), `test_c1_rotate_noop_below_cap` (kleine Datei: `None`, Datei unverändert), `test_c1_rotate_dry_run_writes_nothing` (`dry_run=True`: Rückgabe ist der geplante Archivpfad, Original unverändert, `archive/` enthält keine Datei), `test_c1_append_event_rotates_first` (`monkeypatch.setattr(viz, "LEGACY_MAX_BYTES", 10)`; `events.jsonl` mit 100 Bytes; `append_event(root, {...})`: genau eine Archivdatei mit dem alten Inhalt, `events.jsonl` enthält genau die neue Zeile), `test_c1_rotate_replace_failure_is_bounded` (Zähler-Recorder für `os.replace`, der zweimal `OSError` wirft: Rückgabe `None`, Aufrufe == 2, Original unverändert, keine Exception).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "c1_" --basetemp=/tmp/opencode/pytest-viz-writers-c` — erwartet: 5 failed (`AttributeError: module 'lib.viz' has no attribute 'rotate_legacy_event_log'`).
- [ ] Step 3: In `scripts/lib/viz.py` die Konstanten definieren und `rotate_legacy_event_log` nach `get_event_log_path` implementieren: `path = get_event_log_path(project_root)`; fehlt die Datei oder ist `path.stat().st_size <= max_bytes`, `None`. Zielname `path.name + "." + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")`, Zielverzeichnis `get_viz_dir(project_root) / ARCHIVE_DIRNAME` (mkdir parents). `dry_run`: `log.note("viz-rotate", f"geplant: {target.name}")` und `target` zurückgeben, ohne zu schreiben. Sonst `os.replace(path, target)` in einem Versuch plus genau einer Wiederholung bei `OSError`; nach dem zweiten Fehlschlag `log.warning(...)` und `None` (Original bleibt unverändert). Erfolg: `log.note("viz-rotate", f"archiviert: {target.name}")`, `target` zurückgeben. In `append_event` nach erfolgreichem Lock und vor dem Schreiben `rotate_legacy_event_log(project_root, max_bytes=LEGACY_MAX_BYTES, log=log)` aufrufen (explizite Übergabe der Modulkonstante, damit ein monkeypatch wirkt); im Lock-freien Fallback-Pfad nicht rotieren.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "c1_" --basetemp=/tmp/opencode/pytest-viz-writers-c` und `python3 -m pytest tests/test_viz_event_source.py -q -k "t7_" --basetemp=/tmp/opencode/pytest-viz-writers-c` — erwartet: alle passed (Append-Scan unverändert bei genau einer Stelle).
- [ ] Step 5: Commit `feat: rotate the legacy viz event log into an archive (#1267)`.

### Task 2: Archiv-Retention im Cleanup

**Files:**
- Modify: `scripts/lib/viz.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: erweitertes `cleanup_old_sessions(project_root: Path, retention_days: int = 7, log: SyncLog | None = None, dry_run: bool = False)` (rotiert zu Beginn, prunt `archive/events.jsonl.*`, bestehende Session-Bereinigung unverändert). Consumes: `rotate_legacy_event_log` (Task 1), bestehender `cutoff` (`:893`) und `events-*.jsonl`-Loop (`:896-907`).

**Depends on:** Task 1

- [ ] Step 1: Tests ergänzen: `test_c2_cleanup_prunes_archive_by_retention` (Archivdatei `archive/events.jsonl.20260101T000000000000Z` anlegen, `os.utime` auf älter als 7 Tage; `cleanup_old_sessions(root, retention_days=7)`: Archivdatei weg, `events-*.jsonl`-Altdatei ebenfalls weg wie bisher), `test_c2_cleanup_dry_run_keeps_archive` (gleiche Lage, `dry_run=True`: beide Dateien bleiben), `test_c2_cleanup_rotates_oversized_legacy` (`monkeypatch.setattr(viz, "LEGACY_MAX_BYTES", 10)`, `events.jsonl` mit 100 Bytes; `cleanup_old_sessions(root)`: neue Archivdatei vorhanden, `events.jsonl` nicht mehr vorhanden oder leer).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "c2_" --basetemp=/tmp/opencode/pytest-viz-writers-c` — erwartet: 2 failed, `test_c2_cleanup_rotates_oversized_legacy` ggf. grün durch Task 1 (dann im Ledger als bereits abgedeckt vermerken; kein künstliches Rot erzwingen).
- [ ] Step 3: `cleanup_old_sessions` erweitern: zu Beginn `rotate_legacy_event_log(project_root, max_bytes=LEGACY_MAX_BYTES, log=log, dry_run=dry_run)`; nach dem bestehenden Session-Loop `archive_dir = get_viz_dir(project_root) / ARCHIVE_DIRNAME` und für jede Datei aus `archive_dir.glob("events.jsonl.*")` bei `mtime < cutoff` (gleiches `cutoff`) `unlink`, außer bei `dry_run`, mit `log.note("viz-cleanup", f"gelöscht: {ARCHIVE_DIRNAME}/{f.name}")`. `events-*.jsonl`-Glob und `list_sessions` bleiben unverändert.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "c2_" --basetemp=/tmp/opencode/pytest-viz-writers-c` und `python3 -m pytest tests/test_exception_specificity.py -q -k "read_events" --basetemp=/tmp/opencode/pytest-viz-writers-c` — erwartet: alle passed.
- [ ] Step 5: Commit `feat: prune archived viz event logs by retention (#1267)`.

### Task 3: Architektur-Doku und INDEX

**Files:**
- Create: `docs/architecture/08-viz-event-log.md`
- Modify: `docs/INDEX.md`

**Interfaces:** Consumes: Writer-/Lock-/Archiv-Verhalten aus PR-A/B/C. Produces: Doku-Seite `08-viz-event-log.md` und eine Tabellenzeile im `specs`-Block von `docs/INDEX.md`.

**Depends on:** Task 1, Task 2

- [ ] Step 1: `docs/architecture/08-viz-event-log.md` schreiben mit den Abschnitten `# Viz Event Log`, `## One writer` (`viz.append_event` als einzige Append-Stelle; Hook delegiert per CLI, `ConfigWatcher` schreibt `config_change`), `## Lock` (`events.lock`, 10 Versuche, mtime-Verfall `LOCK_STALE_SECONDS = 30`, `O_APPEND`-Fallback für Zeilen unter `PIPE_BUF`, POSIX-Atomarität, Windows-Grenze), `## Archive` (Rotation ab `LEGACY_MAX_BYTES = 10 MiB` nach `.meta-viz/archive/events.jsonl.` plus UTC-Stempel per `os.replace`, Retention über `cleanup_old_sessions`, `list_sessions` bleibt unberührt) und `## Reader` (`read_events` + `normalize_event`, Session-Fenster nur aus Agent-/Session-Events).
- [ ] Step 2: In `docs/INDEX.md` im `specs`-Tabellenblock (nach der Zeile für `2026-12-07-viz-event-source-spec.md`, `:307`) ergänzen: `| [specs/2026-12-07-viz-event-writers-spec.md](specs/2026-12-07-viz-event-writers-spec.md) | Viz Event Writers: ein Writer, Lock-Verfall, Legacy-Rotation (#1267) | APPROVED (2026-12-07) | 2026-12-07 |`.
- [ ] Step 3: Verifikation: `test -f docs/architecture/08-viz-event-log.md && grep -q "append_event" docs/architecture/08-viz-event-log.md && grep -q "LOCK_STALE_SECONDS" docs/architecture/08-viz-event-log.md && grep -q "archive/" docs/architecture/08-viz-event-log.md && grep -q "2026-12-07-viz-event-writers-spec.md" docs/INDEX.md` (Exit 0) und `python3 scripts/sync.py --validate` (Exit 0).
- [ ] Step 4: Commit `docs: document the viz event writer, lock and archive (#1267)`.

---

## Self-Review

- **AC-1267.7** → Task 1 (Verschieben, neue Datei, Dry-Run, `os.replace`-Fehler mit genau einer Wiederholung) und Task 2 (Archiv-Retention, `events-*.jsonl` unverändert); **AC-1267.11** → Task 3 (Doku plus INDEX-Zeile); **AC-1267.8** → Task 2 Regressionslauf `read_events`-Toleranz, `/api/clear-log` unberührt; **AC-1267.10** → Global Constraint.
- Jeder Task hat eine beobachtbare Prüfung: Tasks 1-2 pytest, Task 3 Datei-/Inhalts-Grep plus `sync.py --validate`.
- `Files:`-Ownership: `scripts/lib/viz.py` nur in Tasks 1-2, Doku nur in Task 3; Tasks laufen sequenziell.
- `pipeline_stages.implement: 1` verweist auf Task 1 (Agent `developer`, zulässig in der Stage `implement`).
- Nicht in diesem PR: Lock-Verfall/Fallback (PR-B), Schema-/Konsumentenänderungen (PR-A), Session-Datei-Adoption (D3, eigenes Issue).
