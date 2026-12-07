---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task 1 (Agent developer)
status: geplant
date: 2026-12-07
rev: 1
spec-id: SPEC-viz-event-writers-2026-12-07
klasse: M / Bounded (PR-B of 3)
pr: B
pr-boundary: lock only (mtime expiry + lock-free O_APPEND fallback; no rotation)
depends-on: [A]
base-commit: 2f8035e9
branch: feat/1267-viz-event-writers-b
refs:
  - "#1267"
  - "#1479"
---

# Viz Event Writers PR-B Implementation Plan

> Status: geplant, Rev. 1. Spec `APPROVED` (2026-12-07).
> **PR-B von 3** (Split bindend): Lock-Verfall und Lock-freier Fallback im
> gemeinsamen Primitive. **Voraussetzung: PR-A ist gemerged** (`append_event`
> und die übernommene `O_EXCL`-Schleife existieren in `scripts/lib/viz.py`).
> **PR-C** (Rotation) startet erst nach dem Merge von PR-B.
> Arbeit ausschließlich im Worktree `/tmp/opencode/agent-meta-1267-b` auf
> Branch `feat/1267-viz-event-writers-b`, Basis `main` (Stand nach PR-A-Merge).

**Goal:** Ein abgestürzter Writer hinterlässt kein dauerhaft blockierendes Lockfile mehr: Locks älter als `LOCK_STALE_SECONDS` (30 s) werden nach Re-Stat entfernt; nach erschöpften Retries wird die Zeile lock-frei per `O_APPEND` geschrieben (Rückgabe `True`, genau eine laute Warnung statt Event-Verlust).

**Architecture:** Beide Änderungen leben ausschließlich in `scripts/lib/viz.py` (`append_event` und private Helfer). Die `open(..., "a")`-Append-Zeile bleibt genau einmal vorhanden; der Fallback nutzt `os.open`/`os.write`/`os.close` und erscheint damit nicht im Append-Scan aus `tests/test_viz_event_source.py:485-502`.

**Tech Stack:** Python 3.9+ Stdlib (`os`, `time`, `pathlib`, `multiprocessing`), pytest; POSIX-Semantik für `O_APPEND`-Atomarität, Windows-Grenze dokumentiert.

**Spec:** docs/specs/2026-12-07-viz-event-writers-spec.md
(Arbeitskopie bis zur Publikation: `.tmp/2026-12-07-viz-event-writers-spec.md`)

## Trace-Anker

- `spec-id: SPEC-viz-event-writers-2026-12-07` (Spec `APPROVED` 2026-12-07).
- Issue **#1267**; Entscheidung **D4** (mtime-Verfall 30 s + atomarer `O_APPEND`-Fallback), Risiken **R2** (Doppel-Halter-Fenster) und **R4** (MCP-Pfad bleibt Fassade).
- Acceptance Criteria dieses PRs: AC-1267.5, AC-1267.6, AC-1267.10.

## Global Constraints

- **Nur zwei Dateien:** `scripts/lib/viz.py` und `tests/test_viz_event_writers.py`. Keine Änderung an `get_event_log_path`, `read_events`, `cleanup_old_sessions`, am Hook oder am Konsumenten.
- **Konstante statt Config (R1):** `LOCK_STALE_SECONDS = 30` als Modulkonstante; kein neuer `viz.*`-Key.
- **Genau eine regex-treffende Append-Zeile:** Der Fallback verwendet `os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY)`, niemals `open(path, "a")`.
- **Re-Stat vor Unlink (R2):** mtime wird unmittelbar vor dem Entfernen erneut gelesen; hat sie sich geändert, wird nicht entfernt.
- **Warnung genau einmal:** Ein Fallback erzeugt genau eine stderr-Zeile; kein zusätzlicher Retry-Log.
- **Windows-Grenze dokumentiert:** Der `append_event`-Docstring hält fest, dass die Atomarität von `O_APPEND` für Zeilen unter `PIPE_BUF` unter POSIX gilt und der Mehrprozess-Test deshalb auf POSIX läuft (AC-1267.6).
- **Tests:** Keine volle Suite lokal (CI ist das Gate). Gezielte Aufrufe mit `--basetemp=/tmp/opencode/pytest-viz-writers-b` (System-Temp-Sink, nie der Working Tree).

## File Structure

- Modify: `scripts/lib/viz.py` — `LOCK_STALE_SECONDS`, `_acquire_lock`, `_append_without_lock`, `append_event`-Ablauf.
- Modify: `tests/test_viz_event_writers.py` — Stale-Lock-, Fallback- und Mehrprozess-Tests.

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | mtime-Verfall für Lockfiles | developer | — | Altes Lock (> 30 s) wird entfernt, Append gelingt, Lock ist danach weg (AC-1267.5) |
| 2 | Lock-freier `O_APPEND`-Fallback + Mehrprozess-Test | senior-developer | 1 | Frisches Lock: Rückgabe `True`, genau eine Warnung, kein Verlust; 4 × 25 Zeilen gültiges JSON (AC-1267.5, AC-1267.6) |

---

### Task 1: mtime-Verfall für Lockfiles

**Files:**
- Modify: `scripts/lib/viz.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `scripts/lib/viz.py:LOCK_STALE_SECONDS: int = 30`; `scripts/lib/viz.py:_acquire_lock(lockfile: Path) -> bool` (privat). Consumes: die aus PR-A übernommene `O_EXCL`-Schleife in `append_event`.

**Depends on:** — (Startpunkt des PRs; PR-A gemerged)

- [ ] Step 1: Test `test_b1_stale_lock_is_expired` ergänzen: `root = tmp_path`; `.meta-viz` anlegen; `lock = root / ".meta-viz" / "events.lock"` schreiben; `os.utime(lock, (time.time() - 60, time.time() - 60))`; `append_event(root, {"event": "agent_start", "agent": "a"})`; Assertions: Rückgabe `True`, `events.jsonl` hat genau eine Zeile, `lock.exists()` ist `False`.
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "b1_stale" --basetemp=/tmp/opencode/pytest-viz-writers-b` — erwartet: 1 failed (Rückgabe `False`, keine Zeile: das alte Lock blockiert alle 10 Versuche).
- [ ] Step 3: In `scripts/lib/viz.py` `LOCK_STALE_SECONDS = 30` bei den Konstanten (`:511-512`-Umfeld) definieren und die Lock-Schleife durch `_acquire_lock(lockfile)` ersetzen: pro Versuch `os.open(str(lockfile), os.O_CREAT | os.O_EXCL | os.O_RDWR)` + `os.close`; bei `FileExistsError` mtime lesen, bei `time.time() - mtime > LOCK_STALE_SECONDS` erneut staten und nur bei unveränderter mtime `lockfile.unlink()` (OSError ignorieren) und sofort weiter versuchen; sonst `time.sleep(0.1)`; nach 10 Versuchen `False`. `append_event` schreibt bei `True` wie bisher über die eine `open(..., "a")`-Zeile und entfernt das Lock im `finally`.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a1_ or b1_" --basetemp=/tmp/opencode/pytest-viz-writers-b` — erwartet: alle passed.
- [ ] Step 5: Commit `fix: expire stale viz event lockfiles (#1267)`.

### Task 2: Lock-freier `O_APPEND`-Fallback und Mehrprozess-Test

**Files:**
- Modify: `scripts/lib/viz.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `scripts/lib/viz.py:_append_without_lock(path: Path, line: str) -> bool` (privat); `append_event` liefert bei erschöpftem Lock nach erfolgreichem Fallback `True`; Test `test_b2_multiprocess_appends` (POSIX) mit Modul-Worker `_mp_append_worker(root: str, worker_id: int, count: int) -> None`. Consumes: `LOCK_STALE_SECONDS`/`_acquire_lock` (Task 1).

**Depends on:** Task 1

- [ ] Step 1: Tests ergänzen: `test_b2_fresh_lock_falls_back_to_append` (frisches `events.lock` mit mtime jetzt; `monkeypatch.setattr(viz.time, "sleep", lambda seconds: None)`; `append_event(root, {"event": "tool_call", "agent": "a"})`: Rückgabe `True`, genau eine Zeile, `lock.exists()` ist `True`, `capsys`-stderr enthält genau eine Zeile mit `O_APPEND`) und `test_b2_multiprocess_appends` (`pytest.mark.skipif(sys.platform == "win32", reason="POSIX O_APPEND atomicity; Windows boundary documented in append_event")`; `monkeypatch.setattr(viz, "_acquire_lock", lambda lockfile: False)`; `ctx = multiprocessing.get_context("fork")`; 4 Prozesse × 25 Events über `_mp_append_worker(str(tmp_path), worker_id, 25)` starten und joinen; Assertions: 100 Zeilen, jede `json.loads` erfolgreich, `{(ev["agent"], ev["payload"]["i"])}` == erwartete 100 Paare, kein `events.lock` übrig).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "b2_" --basetemp=/tmp/opencode/pytest-viz-writers-b` — erwartet: 2 failed (keine Zeile und keine Warnung, weil der Fallback fehlt).
- [ ] Step 3: In `scripts/lib/viz.py` `_append_without_lock(path, line)` implementieren: `fd = os.open(str(path), os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)`; `try: os.write(fd, line.encode("utf-8")) finally: os.close(fd)`; Rückgabe `True`, bei `OSError` `False`. In `append_event`: nach `_acquire_lock(...) == False` `_append_without_lock` aufrufen; bei Erfolg genau `print("Warnung: Lock blockiert, Event ohne Lock geschrieben (O_APPEND).", file=sys.stderr)` und `True` zurückgeben; bei Fehlschlag die bestehende Warnung plus `False`. Den `append_event`-Docstring um die Windows-/POSIX-Grenze ergänzen (AC-1267.6).
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "b1_stale or b2_" --basetemp=/tmp/opencode/pytest-viz-writers-b` und `python3 -m pytest tests/test_viz_event_writers.py -q --basetemp=/tmp/opencode/pytest-viz-writers-b` — erwartet: alle passed.
- [ ] Step 5: Commit `fix: fall back to lock-free O_APPEND appends (#1267)`.

---

## Self-Review

- **AC-1267.5** → Task 1 (Stale-Lock wird entfernt, kein Event fehlt) und Task 2 (frisches Lock: `True`, genau eine Warnung, kein Verlust); **AC-1267.6** → Task 2 (4 × 25, gültiges JSON, keine verschmolzenen Zeilen, POSIX-Skip auf Windows); **AC-1267.10** → keine Provider-Verzweigung in `scripts/lib/viz.py`.
- Jeder Task hat einen Test mit beobachtetem Rot-Lauf (Task 1: blockiertes Lock; Task 2: fehlender Fallback) und einen grünen Abschlusslauf.
- `Files:`-Ownership: beide Tasks schreiben nacheinander in dieselben zwei Dateien; keine Parallel-Gruppe behauptet eine Überschneidung.
- `pipeline_stages.implement: 1` verweist auf Task 1 (Agent `developer`, zulässig in der Stage `implement`).
- Nicht in diesem PR: Rotation/Archiv (PR-C), Doku (PR-C), Änderungen am Hook oder am Konsumenten.
