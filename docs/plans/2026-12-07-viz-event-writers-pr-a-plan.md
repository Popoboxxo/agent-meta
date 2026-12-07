---
pipeline_stages:
  implement: 1   # Stage `implement` (plan-driven) -> Task 1 (Agent developer)
status: geplant
date: 2026-12-07
rev: 1
spec-id: SPEC-viz-event-writers-2026-12-07
klasse: M / Bounded (PR-A of 3)
pr: A
pr-boundary: writer + schema + consumer (no lock expiry, no rotation)
depends-on: []
base-commit: bbc62ff8
branch: feat/viz-event-writers-pr-a
refs:
  - "#1267"
  - "#1479"
---

# Viz Event Writers PR-A Implementation Plan

> Status: geplant, Rev. 1. Spec `APPROVED` (2026-12-07).
> **PR-A von 3** (Split bindend): gemeinsamer Writer, Schema-Vereinheitlichung
> und Konsument. **PR-B** (Lock-Verfall/Fallback) und **PR-C** (Rotation)
> starten erst nach dem Merge von PR-A.
> Arbeit ausschließlich im Worktree `/tmp/opencode/agent-meta-1267-a` auf
> Branch `feat/1267-viz-event-writers-a`, Basis `main @ bbc62ff8`.

**Goal:** Alle vier Writer (W1 `viz-logger`, W2 Hook, W3 `viz.write_event`, W4 `ConfigWatcher`) schreiben über genau ein Primitive `viz.append_event(...)`; `ConfigWatcher` schreibt das dokumentierte `event`-Schema (`config_change`), der Konsument `viz-report.build_session_state` normalisiert alte Zeilen und zeigt `config_change` als Timeline-Eintrag, ohne das Session-Fenster zu verschieben.

**Architecture:** `scripts/lib/viz.py` erhält `append_event` und `normalize_event`; `scripts/viz-logger.py` bleibt als Fassade (`write_event_safe`) plus CLI-`--append-event`-Modus; der Hook `hooks/1-generic/lib/hook_gate_viz_log.py` startet nur noch den CLI-Append mit expliziter Wurzel; `scripts/admin-server.py` (`ConfigWatcher._emit`) ruft `append_event(self.root, entry)`; `scripts/viz-report.py` normalisiert jedes Event vor der Branch-Kette.

**Tech Stack:** Python 3.9+ (`from __future__ import annotations`), Stdlib, pytest; POSIX-sh Hook; JSONL; keine neuen Dependencies.

**Spec:** docs/specs/2026-12-07-viz-event-writers-spec.md
(Arbeitskopie bis zur Publikation: `.tmp/2026-12-07-viz-event-writers-spec.md`)

## Trace-Anker

- `spec-id: SPEC-viz-event-writers-2026-12-07` (Spec `APPROVED` 2026-12-07).
- Issue **#1267**; Baseline **#1479** (`docs/specs/2026-12-07-viz-event-source-spec.md:98-104`, AC-1479.14 `:616-624`).
- Entscheidungen: **D1 = O1** (dünner CLI-Aufruf), **D2 = A + B** (ConfigWatcher migrieren + Lese-Toleranz), **D3** (Session-Datei-Adoption deferred), **D4/D5** sind PR-B/PR-C.
- Acceptance Criteria dieses PRs: AC-1267.1, AC-1267.2, AC-1267.3, AC-1267.4, AC-1267.8, AC-1267.9, AC-1267.10.

## Global Constraints

- **Ein Append-Ort:** Nach PR-A liefert `_event_append_sites()` (`tests/test_viz_event_source.py:485-502`) exakt einen Eintrag `("scripts/lib/viz.py", N)` mit genau einer Zeilennummer N. Hook, `admin-server.py` und `viz-logger.py` dürfen den Event-Log nicht mehr öffnen. Der Scan-Test wird auf die exakte neue Liste aktualisiert, nie auf eine „mindestens ein"-Assertion abgeschwächt (AC-1267.1).
- **Genau eine regex-treffende Append-Zeile:** `open(..., "a")` steht ausschließlich im gemeinsamen Primitive. Das Lockfile wird per `os.open(...)` geöffnet und zählt daher nicht als Append-Stelle.
- **Lock bleibt in PR-A unverändert:** Die bestehende `O_EXCL`-Lockfile-Schleife aus `scripts/viz-logger.py:91-113` wird byte-nah in `viz.py` übernommen. mtime-Verfall und `O_APPEND`-Fallback sind **PR-B** und werden hier nicht implementiert.
- **Kein Zielpfad-Wechsel (D3):** `get_event_log_path` (`scripts/lib/viz.py:753-762`) bleibt unverändert; Session-Dateien werden nicht Default.
- **Kein Provider-Vergleich:** In berührten Dateien entsteht kein `if provider == ...` (AC-1267.10).
- **Tests:** Keine volle Suite lokal (CI ist das Gate). Nur gezielte pytest-Aufrufe, immer mit `--basetemp=/tmp/opencode/pytest-viz-writers-a` (System-Temp-Sink, nie der Working Tree).
- **Rebaseline nur wo Hashes wandern:** ausschließlich die zwei `hook_gate_viz_log.py`-Keys (AC-1267.9). Unerwartete Keys sind ein Befund und stoppen den Task; Globs werden nicht erweitert.

## File Structure

- Modify: `scripts/lib/viz.py` — `append_event`, `normalize_event`; `write_event` delegiert.
- Modify: `scripts/viz-logger.py` — `write_event_safe` delegiert; CLI `--append-event`, `--tool`.
- Modify: `hooks/1-generic/lib/hook_gate_viz_log.py` — Wurzel-/Skript-Auflösung + CLI-Aufruf statt eigenem Append.
- Modify: `scripts/admin-server.py` — `ConfigWatcher._emit` schreibt über `append_event`.
- Modify: `scripts/viz-report.py` — `normalize_event` im Loop, `config_change`-Zweig, Fenster nur aus Agent-/Session-Events.
- Create: `tests/test_viz_event_writers.py` — neue Writer-, Hook-, CLI- und Konsument-Tests (A1-A3, A5).
- Modify: `tests/test_admin_server.py` — `ConfigWatcher._emit`-Schema-Test (A4).
- Modify: `tests/test_viz_event_source.py` — Append-Scan auf exakt eine Stelle (A6).
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — zwei Hook-Hashes (A7).
- Modify: `.meta-config/rebaseline-log.jsonl` — eine JSON-Zeile aus dem Rebaseline-Lauf (A7).

---

## Task-Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | Gemeinsamer Writer `append_event` + `normalize_event` | developer | — | Append schreibt genau eine JSONL-Zeile mit `ts`; Normalisierung bildet ConfigWatcher-Zeilen exakt ab (AC-1267.2 Basis) |
| 2 | `viz-logger`-Fassade + CLI `--append-event`/`--tool` | developer | 1 | `write_event_safe` ruft `append_event`; CLI schreibt eine Zeile, Exit 0 auch im Fehlerfall |
| 3 | Hook delegiert an die CLI | senior-developer | 2 | `--root`-Fall startet genau einen Aufruf; ohne Skript Exit 0 und keine Datei (AC-1267.4) |
| 4 | `ConfigWatcher` auf `event`-Schema | developer | 1 | Zeile hat `event=config_change`, `agent=admin-server`, `payload.type/path`, `ts` (AC-1267.2) |
| 5 | Konsument toleriert Altzeilen + zeigt `config_change` | developer | 1 | Fenster kommt nur aus Agent-/Session-Events; Config-Zeile hat Timeline-Eintrag (AC-1267.3) |
| 6 | Append-Scan auf exakt eine Stelle | tester | 3, 4 | `len(sites) == 1` und `files == ["scripts/lib/viz.py"]` (AC-1267.1) |
| 7 | Rebaseline der zwei Hook-Hashes | developer | 3 | Nur `hashes.json:118` und `:607` bewegt, `viz-log.sh` byte-gleich (AC-1267.9) |

---

### Task 1: Gemeinsamer Writer und Normalisierer

**Files:**
- Modify: `scripts/lib/viz.py`
- Create: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `scripts/lib/viz.py:append_event(project_root: Path, event: dict, *, session_id: str | None = None, log: SyncLog | None = None) -> bool`; `scripts/lib/viz.py:normalize_event(raw: dict) -> dict`; `scripts/lib/viz.py:write_event(project_root: Path, event: dict, session_id: str | None = None, log: SyncLog | None = None) -> None` (delegiert). Consumes: `get_event_log_path` (`scripts/lib/viz.py:753-762`), `viz_lock` (`:57`), `SyncLog.warning` (`scripts/lib/log.py:65`).

**Depends on:** — (Startpunkt des PRs)

- [ ] Step 1: `tests/test_viz_event_writers.py` anlegen (Docstring: Spec-Pfad + `Run: python3 -m pytest tests/test_viz_event_writers.py -q`) mit den Tests `test_a1_append_event_writes_one_line` (tmp_path-Root: Rückgabe `True`, genau eine Zeile, `json.loads` liefert `ts`/`event`/`agent`), `test_a1_append_event_keeps_given_ts` (gegebenes `ts` bleibt unverändert), `test_a1_append_event_failure_returns_false` (`.meta-viz` als reguläre Datei: Rückgabe `False`, keine Exception, `capsys`-stderr enthält `Warnung: Konnte Event nicht schreiben`), `test_a1_normalize_event_config_watcher_line` (`{"ts": T, "type": "config-modified", "path": ".meta-config/project.yaml"}` wird exakt zu `{"ts": T, "event": "config_change", "agent": "admin-server", "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"}}`), `test_a1_normalize_event_conforming_passthrough` (Dict mit `event` bleibt gleich), `test_a1_normalize_event_unknown_keeps_keys` (`{"ts": T, "foo": "bar"}` behält `foo` und erhält `event: ""`) und `test_a1_write_event_delegates` (`write_event(root, {"event": "x"}, session_id="s1")` ruft `append_event` einmal mit `session_id="s1"`).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a1_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 7 failed (`ImportError` für `append_event`/`normalize_event`).
- [ ] Step 3: In `scripts/lib/viz.py` `os`, `sys`, `time` importieren und direkt nach `get_event_log_path` implementieren: `append_event` setzt `ts` per `setdefault`, öffnet den Zielpfad über `get_event_log_path(...)`, legt das Elternverzeichnis an, serialisiert mit `json.dumps(event, ensure_ascii=False) + "\n"` und schreibt unter `viz_lock` plus der bestehenden `O_EXCL`-Lockfile-Schleife (`lockfile = path.with_suffix(".lock")`, 10 Versuche, 0,1 s Pause, `finally`-Remove, gleiche Semantik wie `scripts/viz-logger.py:91-113`). Fehlerpfad: `log.warning(f"viz-event: konnte nicht schreiben: {exc}")` falls `log` gesetzt, `print(f"Warnung: Konnte Event nicht schreiben: {exc}", file=sys.stderr)` und `return False`. `normalize_event`: bereits konforme Dicts unverändert zurück; Zeilen mit `type` und ohne `event` werden zu `{ts, event: "config_change", agent: "admin-server", payload: {type, path}}`; alle anderen Dicts behalten ihre Keys und bekommen `event: ""`, falls es fehlt. `write_event` wird zum Wrapper `append_event(project_root, event, session_id=session_id, log=log)` (Signatur und `None`-Rückgabe bleiben).
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a1_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 7 passed.
- [ ] Step 5: Commit `feat: add shared viz event writer and normalizer (#1267)`.

### Task 2: `viz-logger`-Fassade und Append-CLI

**Files:**
- Modify: `scripts/viz-logger.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `scripts/viz-logger.py:write_event_safe(event: dict) -> None` (delegiert an `append_event`, kein eigener Lockfile-Code mehr); CLI-Flags `--append-event` (`store_true`) und `--tool` (optional). Consumes: `lib.viz.append_event` (Task 1).

**Depends on:** Task 1

- [ ] Step 1: Tests ergänzen: `test_a2_write_event_safe_delegates` (monkeypatch `viz_logger.append_event` mit Recorder; `write_event_safe({"event": "agent_start"})` ruft ihn einmal mit `viz_logger.PROJECT_ROOT`), `test_a2_append_event_cli_writes_one_line` (Subprozess `[sys.executable, scripts/viz-logger.py, --append-event, --root, tmp_path, --event, tool_call, --agent, tester, --provider, Claude, --tool, Bash]`: Returncode 0, genau eine Zeile, `tool == "Bash"`, `event == "tool_call"`), `test_a2_append_event_cli_fail_open` (`--root` zeigt auf eine reguläre Datei: Returncode 0, stderr enthält `Warnung:`, kein `Traceback`).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a2_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: failed (`append_event` fehlt in `viz_logger`, `--append-event` unbekannt).
- [ ] Step 3: In `scripts/viz-logger.py` `from lib.viz import append_event` neben dem `lib.http_origin`-Import ergänzen, den Rumpf von `write_event_safe` durch `append_event(PROJECT_ROOT, event)` ersetzen (retry-Schleife und Lockfile-Code entfernen), in `main()` die Flags `--append-event` und `--tool` registrieren, in `_build_event_from_args` `if args.tool: event["tool"] = args.tool` ergänzen und nach `args = parser.parse_args()` bei gesetztem `args.append_event` `append_event(PROJECT_ROOT, _build_event_from_args(args)); return` ausführen (sonst unveränderter Pfad über `write_event_safe`). Das Modul bleibt standalone lauffähig (`sys.path`-Einschub für `lib` bleibt).
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a2_" --basetemp=/tmp/opencode/pytest-viz-writers-a` und `python3 -m pytest tests/test_viz_instance_fields.py tests/test_viz_logger_mcp_stdio.py tests/test_viz_logger_http_guard.py -q --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: alle passed.
- [ ] Step 5: Commit `refactor: delegate viz-logger writes to the shared event writer (#1267)`.

### Task 3: Hook delegiert an die Append-CLI

**Files:**
- Modify: `hooks/1-generic/lib/hook_gate_viz_log.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `hook_gate_viz_log.main(argv: list[str], stdin: str) -> int` (unverändert 0), `hook_gate_viz_log._find_append_script() -> Path | None`, `hook_gate_viz_log._project_root(data: dict) -> Path`. Consumes: `scripts/viz-logger.py --append-event` (Task 2), Env `SOC_AGENT_META_ROOT`, `AM_PROJECT_DIR`, `AGENT_NAME`, `AGENT_PROVIDER` (Konvention aus `hooks/1-generic/sync-on-config-change.sh:8`).

**Depends on:** Task 2

- [ ] Step 1: Tests ergänzen (Hook-Modul per `importlib.util.spec_from_file_location` aus `hooks/1-generic/lib/hook_gate_viz_log.py` laden): `test_a3_hook_delegates_with_explicit_root` (`tmp_path/scripts/viz-logger.py` als leere Datei anlegen, `monkeypatch.setenv("SOC_AGENT_META_ROOT", str(tmp_path))`, `monkeypatch.setenv("AM_PROJECT_DIR", str(tmp_path))`, `monkeypatch.setenv("AGENT_NAME", "tester")`, `monkeypatch.setenv("AGENT_PROVIDER", "Claude")`, `subprocess.run` durch einen Recorder ersetzen, der `subprocess.CompletedProcess(args, 0)` liefert; stdin `{"tool_name": "Bash", "tool_input": {"command": "ls"}}`): Rückgabe 0, genau ein Aufruf, `argv[0] == sys.executable`, `--root` gefolgt von `str(tmp_path)`, `--event` gefolgt von `tool_call`, `--tool` gefolgt von `Bash`, `--payload` gefolgt von `{"command_preview": "ls"}`, `timeout=5`; `test_a3_hook_fail_open_without_script` (`monkeypatch.chdir(tmp_path)`, Env-Variablen löschen, `_find_append_script` per monkeypatch auf `None`): Rückgabe 0, Recorder nicht aufgerufen, kein `.meta-viz`-Verzeichnis entstanden.
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a3_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 2 failed (`_find_append_script` fehlt; Hook schreibt noch selbst).
- [ ] Step 3: `hooks/1-generic/lib/hook_gate_viz_log.py` umbauen: Event-Bau (`:28-40`) bleibt; `viz_dir = ".meta-viz"` (`:42-46`) entfällt. `_project_root(data)` liefert in dieser Reihenfolge `data.get("project_root")` (falls nicht leer), `AM_PROJECT_DIR`, sonst `Path.cwd()`. `_find_append_script()` prüft in dieser Reihenfolge auf `viz-logger.py`: `SOC_AGENT_META_ROOT/scripts`, `Path(__file__).resolve().parents[3]/scripts` (Deployment-Layout: bei `.claude/hooks/lib/hook_gate_viz_log.py` ist `parents[3]` das Projekt-Root, Muster `lifecycle-check.sh:73-77`), `Path.cwd()/.agent-meta/scripts`, `Path.cwd()/scripts`. Aufruf: `subprocess.run([sys.executable, str(script), "--append-event", "--root", str(root), "--event", "tool_call", "--agent", agent_name, "--provider", provider, "--tool", tool_name] + payload_args, timeout=5, capture_output=True, check=False)`; Payload `--payload` nur bei nicht-leerem `command_preview`. Gesamter Rumpf bleibt in `try/except Exception: pass` mit `return 0` (fail-open, `:47-48`).
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a3_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 2 passed.
- [ ] Step 5: Commit `feat: delegate the viz-log hook to the shared append CLI (#1267)`.

### Task 4: `ConfigWatcher` schreibt das `event`-Schema

**Files:**
- Modify: `scripts/admin-server.py`
- Modify: `tests/test_admin_server.py`

**Interfaces:** Produces: `ConfigWatcher._emit(event_type: str, path: Path) -> None` schreibt `{ts, event: "config_change", agent: "admin-server", payload: {type, path}}` über `append_event`; SSE-Fanout bleibt mit demselben `entry`. Consumes: `lib.viz.append_event` (Task 1), `self.root` (`scripts/admin-server.py:2085`), `self._events_path` (`:2089`).

**Depends on:** Task 1

- [ ] Step 1: In `tests/test_admin_server.py` die Klasse `TestConfigWatcher` mit `test_config_watcher_emit_uses_event_schema(tmp_path)` ergänzen: `watcher = admin_server.ConfigWatcher(tmp_path)`; `watcher._emit("config-modified", tmp_path / ".meta-config" / "project.yaml")`; `.meta-viz/events.jsonl` lesen, genau eine Zeile, `json.loads`; Assertions: `entry["event"] == "config_change"`, `entry["agent"] == "admin-server"`, `entry["payload"] == {"type": "config-modified", "path": ".meta-config/project.yaml"}`, `datetime.fromisoformat(entry["ts"])` erfolgreich.
- [ ] Step 2: `python3 -m pytest tests/test_admin_server.py -q -k "config_watcher" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 1 failed (`KeyError: 'event'`).
- [ ] Step 3: In `scripts/admin-server.py` `from lib.viz import append_event` ergänzen; `_emit` (`:2146-2159`) baut `entry = {"ts": datetime.now(timezone.utc).isoformat(), "event": "config_change", "agent": "admin-server", "payload": {"type": event_type, "path": rel_path}}` und ruft `append_event(self.root, entry)` statt `self._events_path.open("a")`. `self._events_path` bleibt für den Log-Hinweis (`:7412`) erhalten; der Fanout (`:2162-2169`) bleibt unverändert und läuft auch bei `False`-Rückgabe.
- [ ] Step 4: `python3 -m pytest tests/test_admin_server.py -q -k "config_watcher" --basetemp=/tmp/opencode/pytest-viz-writers-a` und `python3 -m pytest tests/test_admin_server.py -q --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: alle passed.
- [ ] Step 5: Commit `feat: emit config changes through the shared viz writer (#1267)`.

### Task 5: Konsument normalisiert und zeigt `config_change`

**Files:**
- Modify: `scripts/viz-report.py`
- Modify: `tests/test_viz_event_writers.py`

**Interfaces:** Produces: `build_session_state(events: list[dict], user_window: bool = False) -> dict` mit normalisierten Events, `config_change`-Timeline-Zweig und Fenster ausschließlich aus `_SESSION_WINDOW_EVENTS = frozenset({"session_start", "session_end", "agent_start", "agent_end"})`. Consumes: `lib.viz.normalize_event` (Task 1).

**Depends on:** Task 1

- [ ] Step 1: Tests ergänzen (viz-report per `importlib.util.spec_from_file_location` laden, Muster `tests/test_viz_report_html_escape.py:7-13`; Zeitstempel `2026-01-01T00:00:00+00:00`, `+00:01:00`, `+00:02:00`; immer `user_window=True`, um den 60-Minuten-Fallback aus `_extract_latest_session` (`:96-101`) zu umgehen): `test_a5_config_change_is_not_in_session_window` (Events `{"ts": t1, "event": "agent_start", "agent": "a"}`, `{"ts": t2, "event": "config_change", "agent": "admin-server", "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"}}`, `{"ts": t3, "event": "agent_end", "agent": "a", "status": "success"}`: `session_start == datetime.fromisoformat(t1)`, `session_end == datetime.fromisoformat(t3)`, `duration_sec == 120.0`, `agents["a"]["ended_at"] == datetime.fromisoformat(t3)`), `test_a5_legacy_config_line_does_not_move_window` (dieselbe Liste, aber die mittlere Zeile ist `{"ts": t2, "type": "config-modified", "path": ".meta-config/project.yaml"}`: Fenster unverändert), `test_a5_config_change_has_timeline_entry` (Timeline enthält einen Eintrag mit `icon == "⚙"` und `msg` mit `config-modified` und `.meta-config/project.yaml`).
- [ ] Step 2: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a5_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 3 failed (`session_end` ist t2 bzw. kein `⚙`-Eintrag).
- [ ] Step 3: In `scripts/viz-report.py` `normalize_event` in den `lib.viz`-Importblock (`:50-58`) aufnehmen, `_SESSION_WINDOW_EVENTS` bei den Konstanten (`:40-42`) definieren, im Loop (`:140-150`) `ev = normalize_event(ev)` als erste Zeile setzen, die Fenster-Zuweisung in `if event_type in _SESSION_WINDOW_EVENTS:` kapseln (`session_start` beim ersten Treffer, `session_end` bei jedem Treffer) und einen `elif event_type == "config_change":`-Zweig mit `timeline.append({"ts": ts, "icon": "⚙", "msg": f"Config {ev.get('payload', {}).get('type', '?')}: {ev.get('payload', {}).get('path', '?')}"})` ergänzen. Unbekannte Events (`event == ""`) treffen keinen Branch und ändern das Fenster nicht.
- [ ] Step 4: `python3 -m pytest tests/test_viz_event_writers.py -q -k "a5_" --basetemp=/tmp/opencode/pytest-viz-writers-a` und `python3 -m pytest tests/test_viz_report_html_escape.py tests/test_exception_specificity.py -q --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: alle passed.
- [ ] Step 5: Commit `feat: show config_change events in the viz timeline (#1267)`.

### Task 6: Append-Scan auf exakt eine Stelle

**Files:**
- Modify: `tests/test_viz_event_source.py`

**Interfaces:** Consumes: `_event_append_sites()` (`tests/test_viz_event_source.py:485-502`), vereinheitlichter Writer (Tasks 1-4). Produces: `test_t7_no_fifth_event_log_writer` mit exakter Ein-Stellen-Assertion.

**Depends on:** Task 3, Task 4

- [ ] Step 1: Vor der Änderung `python3 -m pytest tests/test_viz_event_source.py -q -k "t7_" --basetemp=/tmp/opencode/pytest-viz-writers-a` ausführen — erwartet: 1 failed (`assert len(sites) == 4` scheitert, `sites` enthält nur noch `("scripts/lib/viz.py", N)`); das ist der Rot-Beleg des Snapshots.
- [ ] Step 2: `test_t7_no_fifth_event_log_writer` (`:505-515`) aktualisieren: Docstring `AC-1267.1: exactly one append site on the event log (the shared primitive).`; `assert len(sites) == 1, sites`; `assert files == ["scripts/lib/viz.py"], sites`. Keine `>=`- oder „mindestens"-Form, kein Entfernen der Listen-Assertion.
- [ ] Step 3: `python3 -m pytest tests/test_viz_event_source.py -q -k "t7_" --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: 1 passed.
- [ ] Step 4: Commit `test: pin the single viz event append site (#1267)`.

### Task 7: Rebaseline der zwei Hook-Hashes

**Files:**
- Modify: `tests/fixtures/ac01-baseline/hashes.json`
- Modify: `.meta-config/rebaseline-log.jsonl`

**Interfaces:** Consumes: geänderte `hooks/1-generic/lib/hook_gate_viz_log.py` (Task 3), AC-01-Manifest (`tests/fixtures/ac01-baseline/hashes.json:118`, `:607`). Produces: zwei neue sha256-Werte plus eine Log-Zeile.

**Depends on:** Task 3

- [ ] Step 1: `python3 scripts/rebaseline.py --check-only --expect-key 'Claude/.claude/hooks/lib/hook_gate_viz_log.py' --expect-key 'Gemini/.agents/hooks/lib/hook_gate_viz_log.py' --json` — erwartet: Exit 1 (Drift vorhanden), Delta listet genau diese zwei Keys. Weitere Keys oder Dateien sind ein Befund: Task stoppen, nicht die Globs erweitern.
- [ ] Step 2: Write-Lauf: `python3 scripts/rebaseline.py --reason "viz-log hook delegates to the shared append CLI (#1267)" --expect-key 'Claude/.claude/hooks/lib/hook_gate_viz_log.py' --expect-key 'Gemini/.agents/hooks/lib/hook_gate_viz_log.py' --json` — erwartet: Exit 0; die `--json`-Zeile ist die Evidenz für den PR-Body (AC-05) und wird wörtlich übernommen.
- [ ] Step 3: Verifikation: `git diff --numstat main -- tests/fixtures/ac01-baseline/hashes.json` zeigt genau zwei geänderte Zeilen (`1 1` je Zeile) und `git diff main -- hooks/1-generic/viz-log.sh` ist leer; `python3 -m pytest tests/test_ac01_render_identity.py -q --basetemp=/tmp/opencode/pytest-viz-writers-a` — erwartet: passed.
- [ ] Step 4: Commit `chore: rebaseline the viz-log hook render (#1267)` (enthält `hashes.json` und die Log-Zeile).

---

## Self-Review

- **AC-1267.1** → Task 6 (exakte Ein-Stellen-Liste); **AC-1267.2** → Task 4 (Schema-Assertions `event`, `payload.type`, `payload.path`, `ts`, gültiges JSONL); **AC-1267.3** → Task 5 (Fenster nur aus Agent-Events, Timeline-Zeile, Legacy-Gegenprobe); **AC-1267.4** → Task 3 (`--root`-Fall + Fail-open); **AC-1267.8** → Task 5 (Regressionslauf `test_exception_specificity.py` deckt `read_events`-OSError-Toleranz ab, `/api/clear-log` bleibt unberührt); **AC-1267.9** → Task 7 (nur die zwei Hook-Keys); **AC-1267.10** → Global Constraint, kein Provider-Vergleich in Tasks 1-6.
- Jeder Task hat mindestens einen Test (Task 7: AC-01-Pin-Test plus Diff-Gate als messbare Prüfung), ein `Files:`-Block mit exakter Ownership und nicht-leere `Interfaces:` (Produces/Consumes).
- Keine Dateiüberlappung zwischen parallel laufenden Tasks: Tasks 1-7 sind sequenziell (`Depends on`-Kette); die geteilte Testdatei `tests/test_viz_event_writers.py` wird nur nacheinander beschrieben.
- `pipeline_stages.implement: 1` verweist auf Task 1 (Agent `developer`, in `allowed_agents` der Stage `implement`).
- Nicht in diesem PR: Lock-Verfall/Fallback (PR-B), Rotation/Archiv (PR-C), Doku (PR-C), Session-Datei-Adoption (D3, eigenes Issue).
