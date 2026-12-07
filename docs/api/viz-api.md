# Viz-Report API-Dokumentation

Dieses Dokument beschreibt die HTTP-API-Endpunkte des `viz-report.py` WSGI-Servers.

## Basis-URL

```
http://localhost:8765
```

## Endpunkte

### GET /

Liefert das Live-Dashboard (`docs/ui/live-dashboard.html`).

**Response:** `text/html`

---

### GET /api/state

Aktueller Session-State (Agenten, Edges, Timeline) für das gewählte Zeitfenster.

**Query-Parameter:**

| Parameter | Typ    | Beschreibung                                           |
|-----------|--------|--------------------------------------------------------|
| `window`  | string | Optional. Zeitfenster-Filter (siehe Window-Formate).   |

**Window-Formate:**
- `15m`, `30m`, `60m` — Letzte N Minuten
- `1h`, `3h`, `6h`, `24h` — Letzte N Stunden
- `today` — Seit Mitternacht UTC
- `all` — Kein Filter (alle Events)

**Response:** `application/json`

```json
{
  "agents": {
    "orchestrator": {
      "status": "running",
      "started_at": "2026-05-11T14:32:00+00:00",
      "ended_at": null,
      "duration_sec": 120.5,
      "last_error": null,
      "tool_calls": 3,
      "tools_used": {"bash": 2, "read": 1},
      "provider": "anthropic",
      "model": "claude-sonnet-4-20250514"
    }
  },
  "edges": [
    {"from": "orchestrator", "to": "developer", "count": 2, "tasks": ["fix bug"], "ts": "2026-05-11T14:32:00+00:00"}
  ],
  "timeline": [
    {"ts": "2026-05-11T14:32:00+00:00", "icon": "▶", "msg": "orchestrator gestartet"}
  ],
  "duration_sec": 120.5,
  "session_start": "2026-05-11T14:32:00+00:00",
  "session_end": "2026-05-11T14:34:00+00:00",
  "session_name": "Dashboard-Verbesserungen",
  "source": {
    "configured": "hook",
    "effective": "mcp",
    "degraded": true,
    "reason": "provider-without-hook-protocol",
    "best_effort": true,
    "resolved": true
  }
}
```

#### `source`-Objekt

`source` steht als zusätzlicher Top-Level-Key neben der unveränderten Session-Form. Es beschreibt, woher die Viz-Events kommen sollen:

| Feld | Typ | Bedeutung |
|------|-----|-----------|
| `configured` | string \| null | Wert aus `viz.event_source` — die Absicht aus der Config: `hook`, `mcp` oder `none`. |
| `effective` | string \| null | Capability: was tatsächlich schreiben kann (`hook`, `mcp`, `none`). Das Dashboard nutzt `effective` (Fallback `configured`) für den Badge-Text. |
| `degraded` | boolean \| null | `true` nur, wenn `hook` konfiguriert ist, der Viz-Modus aktiv ist (`viz.enabled: true` und `viz.mode` in `dynamic`/`full`) und kein aktiver Provider ein verifiziertes `hook_protocol` hat. |
| `reason` | string \| null | `null` oder einer von `viz-disabled`, `viz-mode-inactive`, `provider-without-hook-protocol`, `mcp-server-inactive`. |
| `best_effort` | boolean \| null | `true` genau dann, wenn `effective` gleich `mcp` ist: Events entstehen nur, wenn der Agent `log_viz_event` aufruft. |
| `resolved` | boolean | `false`, wenn noch kein Sync-Artefakt vorliegt oder es unlesbar ist; dann sind alle übrigen Felder `null` (HTTP bleibt 200). |

Das Artefakt `.meta-viz/viz-source.json` schreibt `sync.py` in Stage 11b als **Sync-Artefakt** — kein Event, kein Render-Output: der Inhalt ist deterministisch (kein Timestamp), die Datei entsteht nur bei `viz.enabled: true` oder wenn sie bereits existiert, und `--check` schreibt sie nicht. `resolved: false` bedeutet damit „noch kein Artefakt vorhanden bzw. Viz nicht aktiv“ — nicht „Events fehlen“. Weil die Datei nur beim Sync entsteht, zeigt das Dashboard nach einer Config-Änderung ohne Sync den vorherigen Stand.

Ohne Events (fehlendes oder leeres `events.jsonl`) antwortet `GET /api/state` mit **HTTP 200** und `agents: {}`, `edges: []`, `timeline: []`, `duration_sec: 0.0`. Der leere Graph ist kein Fehlerzustand; die Ursache nennt das Dashboard über `source`.

---

### GET /api/events

Rohdaten aller Events im gewählten Zeitfenster.

**Query-Parameter:**

| Parameter | Typ    | Beschreibung                                         |
|-----------|--------|------------------------------------------------------|
| `window`  | string | Optional. Zeitfenster-Filter (siehe Window-Formate). |

**Response:** `application/json` — Array von Event-Objekten

---

### POST /api/clear-log

Leert das Event-Log atomar.

**Response:** `application/json`

```json
{"ok": true, "cleared": 142}
```

---

### GET /api/sessions

Liste aller bekannten Session-IDs.

**Response:** `application/json`

```json
["2026-05-11-abcd", "2026-05-10-efgh"]
```

---

### GET /api/session/<id>

Rohdaten aller Events einer bestimmten Session.

**Response:** `application/json` — Array von Event-Objekten

---

### GET /api/debug

Server-Debug-Informationen (Event-Count, Typ-Verteilung, etc.).

**Response:** `application/json`

```json
{
  "event_log": ".meta-viz/events.jsonl",
  "event_log_exists": true,
  "event_count": 142,
  "event_types": {"agent_start": 5, "agent_end": 5, "delegate": 3},
  "event_agents": {"orchestrator": 50, "developer": 30},
  "sessions": ["2026-05-11-abcd"],
  "debug_mode": false,
  "docs_dir": "docs"
}
```

## Fehler-Codes

| Status | Bedeutung                              |
|--------|----------------------------------------|
| 404    | Endpunkt oder Datei nicht gefunden.    |
| 500    | Interner Server-Fehler.                |

## Thread-Safety

Alle Lese-/Schreibzugriffe auf `events.jsonl` werden durch einen `threading.RLock` serialisiert. Der Server verwendet `ThreadingMixIn`, um parallele HTTP-Requests zu verarbeiten.
