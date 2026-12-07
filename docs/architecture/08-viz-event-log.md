# Viz Event Log

> [Back to Architecture Overview](../../ARCHITECTURE.md)

Das Viz-Event-Log ist privater Laufzeit-Zustand unter `.meta-viz/` (gitignored,
siehe `get_gitignore_entries` in `scripts/lib/viz.py`). Es speist das Dashboard
(`scripts/viz-report.py`) und wird nicht versioniert. Diese Seite beschreibt den
Writer, das Lock, das Archiv und den Lesepfad.

## One writer

`viz.append_event(project_root, event, *, session_id=None, log=None)` in
`scripts/lib/viz.py` ist die einzige Append-Stelle auf dem Event-Log. Alle
Erzeuger laufen durch dieses Primitive:

- `scripts/viz-logger.py` (`write_event_safe`) für MCP- und CLI-Aufrufe.
- `hooks/1-generic/lib/hook_gate_viz_log.py` schreibt selbst nichts mehr: der
  Hook baut das Event und delegiert per CLI an
  `scripts/viz-logger.py --append-event --root <projektwurzel>`. Fehlt das
  Skript im Deployment, bleibt der Hook fail-open (`exit 0`, kein Event).
- `ConfigWatcher._emit` in `scripts/admin-server.py` schreibt
  `config_change`-Events (`agent: admin-server`, `payload: {type, path}`) über
  dasselbe Primitive.
- `viz.write_event` bleibt als Fassade und delegiert.

`tests/test_viz_event_source.py::test_t7_no_fifth_event_log_writer` hält die
Liste der Append-Stellen als exakten Snapshot fest (AC-1267.1).

## Lock

Jeder Append serialisiert prozessübergreifend über das Lockfile
`.meta-viz/events.lock` (`O_CREAT | O_EXCL`), mit 10 Versuchen à 0,1 s:

- **Verfall:** Eine Lockdatei, deren mtime älter als `LOCK_STALE_SECONDS = 30`
  ist, gilt als von einem abgestürzten Writer zurückgelassen. Sie wird erst
  nach einem Re-Stat entfernt (zwei Halter dürfen nie gleichzeitig löschen).
- **Fallback:** Bleibt das Lock belegt, wird das Event per `O_APPEND` ohne Lock
  geschrieben (eine Zeile, eine Warnung auf stderr, kein stiller Verlust).
  `O_APPEND`-Einzelwrites sind unter POSIX für Zeilen unter `PIPE_BUF` atomar.
- **Windows-Grenze:** Diese Atomarität ist auf Windows nicht garantiert; der
  Mehrprozess-Test (`test_b2_multiprocess_appends`) ist deshalb POSIX-only.
- Das Lockfile wird nach dem Write entfernt; es bleibt nur im Fallback-Fall
  (fremder Halter) liegen.

## Archive

Die Legacy-Datei `events.jsonl` wuchs früher unbegrenzt. Jetzt gilt:

- **Rotation:** `rotate_legacy_event_log` verschiebt die Datei oberhalb von
  `LEGACY_MAX_BYTES = 10 MiB` per `os.replace` (atomar) nach
  `.meta-viz/archive/events.jsonl.<UTC-Stempel>` (`%Y%m%dT%H%M%S%fZ`, z. B.
  `events.jsonl.20261207T120000000000Z`) und beginnt eine neue Datei.
  `append_event` rotiert vor dem Append unter dem Lock; `cleanup_old_sessions`
  rotiert zu Beginn des Sync-Cleanup.
- **Bounded retry:** Schlägt `os.replace` fehl (z. B. offener Leser-Handle auf
  Windows), wird genau einmal wiederholt; danach bleibt die Datei unverändert
  und es gibt keine Exception (Warnung im Log, kein Datenverlust).
- **Retention:** `cleanup_old_sessions(retention_days=7)` entfernt
  Archivdateien `archive/events.jsonl.*` älter als `retention_days` und erfasst
  `events-*.jsonl` unverändert. `dry_run` rotiert und löscht nichts, sondern
  meldet nur die geplanten Aktionen.
- **Namensschema:** Archivdateien liegen im Unterverzeichnis `archive/`, nie
  als `events-*.jsonl` im Hauptverzeichnis. `list_sessions` globbt nur direkt
  unter `.meta-viz/` und bleibt dadurch unberührt.

## Reader

- `viz.read_events(project_root, session_id=None, since=None)` liest die
  Legacy-Datei (oder die Session-Datei, wenn eine `session_id` gegeben ist),
  toleriert abgeschnittene/ungültige Zeilen und OSError an der Datei und
  nutzt bei `since`-Filter und großen Dateien einen Tail-Read.
- `viz.normalize_event(raw)` mappt persistierte Zeilen auf das dokumentierte
  Schema: konforme Zeilen bleiben unverändert, `ConfigWatcher`-Altzeilen
  (`{ts, type, path}`) werden zu `config_change`, unbekannte Formen behalten
  ihre Keys und bekommen `event=""`.
- `scripts/viz-report.py::build_session_state` normalisiert jedes Event und
  wertet das Session-Fenster (`session_start`/`session_end`/`duration_sec`)
  nur aus Agent-/Session-Events (`agent_start`, `agent_end`, `session_start`,
  `session_end`). `config_change` bekommt eine Timeline-Zeile (⚙), verschiebt
  das Fenster aber nicht. Legacy-Zeilen ohne `event` bleiben inert.

## Trace

Spec: `docs/specs/2026-12-07-viz-event-writers-spec.md`
(`SPEC-viz-event-writers-2026-12-07`, Issue #1267, Entscheidungen D1-D5).
