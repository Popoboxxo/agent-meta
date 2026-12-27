# Fleet-Server API-Referenz (F1, F2 Phase 3 und 4)

Technische Referenz der Fleet-Wire-API aus `SPEC-FLEET-SERVER-2026-10-23` (IC-7, IC-8, IC-9,
IC-11, IC-14, IC-15) für **Phase 1** (Read-Pfad), **F2 Phase 3** (Schreibpfad `trigger-sync`)
und **F2 Phase 4** (`put-config`).
Adressaten sind Implementierer von Instanz-Client, Dashboard und Reverse-Proxy.

- **Gegenstand:** HTTP(S)-Endpunkte, Authentisierung, Wire-Schemas, Kommandozustand, Fehlercodes,
  Ressourcenlimits, Registry- und Audit-Format sowie die Gates des Schreibpfads
  (Write-Token, `allow_remote_write`, Bestätigungs-Nonce).
- **Umsetzung:** `scripts/fleet-server.py` (Handler `FleetHandler`, `FleetHTTPServer`, `Registry`,
  `CommandBroker`, `NonceStore`, `check_write_gates`) und `scripts/lib/fleet_protocol.py`
  (`SCHEMAS`, `AuditLog`).
- **Datenquelle:** die genannten Dateien im Repo-Stand vom 2026-11-30; die Schema-Blöcke sind
  wörtlich aus `fleet_protocol.SCHEMAS` übernommen (nur eingerückt), damit Doku und Code nicht
  auseinanderlaufen.
- **Nicht Gegenstand:** CLI (`issue-token`, `rotate-token`, `revoke`, `list`, `serve`) — Flags und
  Abläufe stehen in `--help`, in der Howto `docs/howto/fleet-server.md` und in der Spec (IC-6).

---

## 1. Grundlagen

| Aspekt | Wert |
|---|---|
| Transport | HTTP/1.0, `ThreadingHTTPServer`; TLS 1.2+ bei Nicht-Loopback-Bind (fail closed) |
| Default-Port | `7430` (`fleet_protocol.DEFAULT_PORT`) |
| Protokollversion | `v1` (`fleet_protocol.PROTOCOL_VERSION`) |
| Content-Type | `application/json; charset=utf-8` (Ausnahme: `GET /` → `text/html; charset=utf-8`) |
| Antwort-Header | `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, `Connection: close` |
| Zeitstempel | ISO-8601 UTC mit `Z`, Format `YYYY-MM-DDTHH:MM:SSZ` (`utc_now_iso`) |
| Fehlerform | `{"error": {"code": "<code>", "message": "<text>"}}` |
| 401-Zusatzheader | `WWW-Authenticate: Bearer` |

Ein `Accept`-Header wird nicht ausgewertet; jede Antwort hat einen `Content-Length` und schließt die
Verbindung (kein Keep-Alive, kein Chunked-Encoding).

---

## 2. Authentisierungsmodell

Beide Tokenarten gehen ausschließlich im Header `Authorization: Bearer <token>` über die Leitung.
Ein Token in der Query (wie bei Admin-UI-SSE) wird **nicht** akzeptiert.

| Token | Gültig für | Vergleich | Quelle |
|---|---|---|---|
| Instanz-Token (`amf_…`) | ausschließlich `/v1/*` | `token_matches` (SHA-256-Hash, `hmac.compare_digest`) über alle Registry-Einträge | Registry `<state-dir>/registry.json` |
| Fleet-Admin-Token | ausschließlich `/api/*` | `hmac.compare_digest` gegen den In-Memory-Wert | `<state-dir>/admin.token` (0600) oder `--admin-token-file`; nie Env, nie URL |
| OIDC-Bearer-JWT (nur mit `auth.oidc.enabled: true`) | ausschließlich `/api/*` | Signatur (RS256, JWKS), `iss`, `aud`, `exp`/`iat`/`nbf`, dann `role_map` → Stufe 1–3 | IdP über JWKS; Konfiguration und Provider-Matrix: Howto Abschnitt 12 |

- `GET /` und `GET /healthz` sind **öffentlich**: das Dashboard-HTML enthält keine Instanzdaten, die
  Health-Antwort ist ein fester `{"status": "ok"}` ohne Registry-Zugriff (Abschnitt 3).
- Fehlender, unbekannter oder falscher Token → `401 invalid_token` + `WWW-Authenticate: Bearer`.
- Ein Instanz-Token auf `/api/*` und ein Admin-Token auf `/v1/*` sind gleichermaßen ungültig (401).
- Ein widerrufener/genommener Eintrag, dessen Hash noch passt, liefert `403 instance_revoked`; eine
  überschrittene Enroll-Deadline `403 enroll_expired` (nicht 401).
- Reihenfolge der Prüfungen: `/healthz` wird vor jeder Authentisierung bedient; `/v1/*` prüft zuerst
  den **Pfad** (unbekannter Pfad → 404 ohne Authentisierung), dann den Token; `/api/*` prüft zuerst
  den **Token** (unbekannter `/api`-Pfad ohne gültigen Token → 401, nicht 404).
- Fehlgeschlagene Authentisierungen werden aggregiert auditiert (`auth_failed`, höchstens eine Zeile
  pro Minute und Ereignistyp, IC-9).
- Mit OIDC: ein ungültiges JWT ergibt `401` mit `jwt_expired`, `jwt_issuer_mismatch`,
  `jwt_audience_mismatch` oder `invalid_token`; ein gültiges JWT ohne gemappte Rolle ergibt
  `403 insufficient_role`. Das Admin-Token bleibt nur bei `break_glass_token: true` gültig.
  Der Server wertet keine `X-Forwarded-*`- oder `X-Auth-*`-Header aus.
- **CSRF-Schutz (`POST /api/*`):** `403 cross_origin`, wenn `Sec-Fetch-Site` vorhanden und nicht
  `same-origin` oder `none` ist, oder wenn `Origin` vorhanden und sein Host ungleich `Host` ist.
  Clients ohne diese Header (CLI, curl) sind nicht betroffen.

**Write-Token (nur Schreibkommandos, ab Phase 3):** Startet der Server mit
`--write-token-file PATH`, verlangt jedes Schreibkommando zusätzlich den Header
`X-Fleet-Write-Token: <wert>` (konstantzeitiger Vergleich, leere Eingaben matchen nie). Der Wert
wird nie auf stdout ausgegeben und nie geloggt; die Datei muss existieren (sonst Exit `1`) und die
Berechtigungsprüfung bestehen (Group-/Other-Bits → Exit `2`). Fehlt/abweicht der Header →
`401 write_reauth_required`. Lese-Kommandos (`get-logs`, `get-config`) sind **nicht** betroffen.
Prüfreihenfolge je Schreibkommando: Write-Token → `allow_remote_write` → Liveness → `confirm_nonce`.

---

## 3. Endpunktübersicht

Zehn IC-7-Routen plus die Katalog-Route aus #1609 (`GET /api/model-catalog`) und eine
Health-Extension, so wie sie `FleetHandler._route` dispatcht. `<id>` ist
eine `instance_id` (`inst_` + 16 Hex-Zeichen), `<command_id>` eine Kommando-ID (`cmd_` + 16
Hex-Zeichen).

| # | Methode | Pfad | Auth | Request | Response |
|---|---|---|---|---|---|
| 1 | `POST` | `/v1/enroll` | Instanz | `fleet-enroll-v1` | `200` `{"instance_id", "server_time", "heartbeat_interval", "protocol": "v1"}` |
| 2 | `POST` | `/v1/heartbeat` | Instanz | `fleet-status-v1` | `200` `{"server_time", "liveness"}` |
| 3 | `GET` | `/v1/poll?wait=N` | Instanz | — (`N` 0–25 s, Default 25) | `200` `{"commands": [fleet-command-v1, …]}` (max. 4) oder `204` ohne Body |
| 4 | `POST` | `/v1/ack` | Instanz | `fleet-ack-v1` | `200` `{"ok": true}` |
| 5 | `POST` | `/v1/deregister` | Instanz | `{"reason": "<string ≤ 200>"}` | `200` `{"state": "revoked"}` |
| 6 | `GET` | `/` | öffentlich | — | `200` Dashboard-HTML (`docs/ui/fleet-ui.html`) + CSP |
| 7 | `GET` | `/api/instances` | Admin | — | `200` `fleet-instances-v1` |
| 8 | `GET` | `/api/instances/<id>` | Admin | — | `200` ein Eintrag aus `fleet-instances-v1` |
| 9 | `POST` | `/api/instances/<id>/commands` | Admin (+ Write-Token bei Schreibkommandos) | `{"type", "args", "confirm_nonce"?}` | `200` Kommandozustand (terminal), `202` (`state: accepted`), sonst Fehler (Abschnitt 5.5) |
| 10 | `GET` | `/api/commands/<command_id>` | Admin | — | `200` Kommandozustand |
| 11 | `GET` | `/api/model-catalog[?instance=<id>]` | Admin/Viewer (Level 2) | — | `200` `{"catalog": [...], "instances": [{"instance_id", "model_catalog"}], "generated_at"}` (Katalog-Heartbeats, #1609) |
| 12 | `GET` | `/api/model-sources` | Admin/Viewer (Level 2) | — | `200` effektive Model-Catalog-Source-Konfiguration (Framework-Defaults + Projekt-Override, read-only) |
| 13 | `POST` | `/api/model-sources` | Admin/Viewer (Level 2, authentisiert) | beliebig (ignoriert) | `501` `{"error": "...", "code": "read_only"}` (fleet-server persistiert keine Projekt-Config) |
| E1 | `GET` | `/healthz` | öffentlich | — | `200` `{"status": "ok"}` (**Health-Extension**, nicht Teil der IC-7-Routen) |
| E2 | `GET` | `/logout` | Proxy-Sitzung (nur mit OIDC) | — | `302` auf `/oauth2/sign_out?rd=…` (Ziel: `end_session_endpoint` des IdP oder Hinweisseite); ohne OIDC `404` |
| E3 | `GET` | `/logged-out` | öffentlich (nur mit OIDC) | — | `200` `text/html` (Abmeldehinweis mit Link auf `/`); ohne OIDC `404` |

Falsche Methode auf einem bekannten Pfad (z. B. `GET /v1/enroll`, `POST /healthz`) und jeder
unbekannte Pfad → `404 unknown_route`.

### Health-Extension `GET /healthz`

Bewusste Ergänzung außerhalb der IC-7-Routentabelle (dokumentiert im Modul-Docstring von
`scripts/fleet-server.py`) für Container-Healthchecks, z. B. als Docker-`HEALTHCHECK`. Sie liest
keinen Registry-Zustand, braucht keinen Token und funktioniert, bevor eine Instanz enrollt; die
Antwort trägt dieselben Standardheader wie alle anderen Antworten (`X-Content-Type-Options: nosniff`,
`Cache-Control: no-store`). Jede andere Methode auf `/healthz` → `404 unknown_route`. Sie ist keine
Teilmenge der zehn IC-7-Routen und ändert deren Vertrag nicht.

---

## 4. Instanz-Endpunkte (`/v1/*`)

### 4.1 `POST /v1/enroll`

Aktiviert eine per `issue-token` ausgestellte Instanz; im Zustand `active` idempotent (200, gleiche
`instance_id`). Beim Re-Enroll werden nur `prefix` und `agent_meta_version` aus dem Body übernommen,
**nie** `name` — der Registry-Name bleibt serverautoritativ.

```json
{
  "name": "ha-go-gauge",
  "prefix": "hg",
  "agent_meta_version": "2.0.0"
}
```

```json
{
  "instance_id": "inst_3f9a1c2b4d5e6f70",
  "server_time": "2026-10-23T12:05:00Z",
  "heartbeat_interval": 30,
  "protocol": "v1"
}
```

Fehler: `401 invalid_token`, `403 enroll_expired`, `403 instance_revoked`, `400 schema_invalid`,
`413 payload_too_large`.

### 4.2 `POST /v1/heartbeat`

Body ist ein vollständiges `fleet-status-v1`-Dokument. Der Server speichert es als letzten Status und
setzt die Empfangszeit; die Liveness wird daraus abgeleitet (Abschnitt 8). Vor dem Enroll →
`409 not_enrolled`.

```json
{"server_time": "2026-10-23T12:30:00Z", "liveness": "online"}
```

### 4.3 `GET /v1/poll?wait=N`

Long-Poll. `N` wird auf `0…25` geklemmt (Default 25, ungültige Werte → 25). Der Server liefert
höchstens vier Kommandos je Antwort; ein Kommando wird beim Ausliefern `delivered` und nie erneut
zugestellt (at-most-once).

```json
{"commands": [{"command_id": "cmd_1a2b3c4d5e6f7081", "instance_id": "inst_3f9a1c2b4d5e6f70",
               "type": "get-logs", "state": "delivered", "result": null, "error": null,
               "created_at": "2026-10-23T12:31:00Z", "updated_at": "2026-10-23T12:31:02Z"}]}
```

Ohne Kommando im Zeitfenster: `204` ohne Body. Nur eine offener Poll je Instanz — ein neuer Poll
beendet den alten sofort mit `204` und übernimmt dessen Poll-Slot. Kein freier Poll-Slot →
`503 busy`.

### 4.4 `POST /v1/ack`

```json
{"command_id": "cmd_1a2b3c4d5e6f7081", "status": "ok",
 "result": {"source": "sync", "lines": ["…"]}, "error": null}
```

Antwort `{"ok": true}`. Ein nicht erlaubter Übergang, ein unbekanntes `command_id` oder ein
`command_id` einer anderen Instanz → `400 schema_invalid`; der Kommandozustand bleibt unverändert.

### 4.5 `POST /v1/deregister`

Beendet die Teilnahme instanzseitig (`fleet.enabled: false`). Der Eintrag wird `revoked` mit
`revoked_by: "instance"`, das Audit erhält zusätzlich `deregister`. Nur im Zustand `active` möglich
(sonst `409 not_enrolled`); der Body ist optional.

```json
{"reason": "fleet disabled in project.yaml"}
```

```json
{"state": "revoked"}
```

### 4.6 `GET /`

Liefert das Dashboard-HTML (`text/html`). Fehlt `docs/ui/fleet-ui.html`, antwortet der Server
`404 unknown_route` („dashboard is not installed"). Header: `Content-Security-Policy` und
`Referrer-Policy: no-referrer`.

---

## 5. Dashboard-Endpunkte (`/api/*`)

### 5.1 `GET /api/instances`

`fleet-instances-v1`: alle Registry-Einträge, nach `name`, dann `instance_id` sortiert.

### 5.2 `GET /api/instances/<id>`

Ein einzelner Eintrag in der Form eines `instances`-Elements. Unbekannte `<id>` → `404` (Code
`unknown_route`, siehe Abschnitt 12).

### 5.3 `POST /api/instances/<id>/commands`

```json
{"type": "get-config", "args": {"key": "project"}}
```

Ablauf im Handler: Body lesen (Limit 64 KiB) → Typ prüfen → `args` muss ein Objekt sein →
Liveness der Zielinstanz prüfen → einreihen → bis zu 20 s auf ein Ergebnis warten.

- `200` mit dem Kommandozustand, sobald ein Terminalzustand erreicht ist.
- `202` mit dem Kommandozustand `accepted` (Phase 3; in F1 sind nur Lese-Kommandos erlaubt,
  die direkt terminal werden).
- `400 unknown_command` für einen unbekannten Typ (`put-config` ist ab Phase 4 bekannt).
- `409 instance_offline`, wenn die Instanz `offline` oder `never` ist.
- `503 queue_full`, wenn die Queue der Instanz 16 Einträge hält.
- `504 command_timeout`, wenn nach 20 s weder `accepted` noch ein Terminalzustand vorliegt; das
  Kommando läuft weiter und bleibt über `GET /api/commands/<command_id>` abfragbar.

### 5.4 `GET /api/commands/<command_id>`

Kommandozustand aus dem In-Memory-Broker; `404` (Code `unknown_route`) für unbekannte oder bereits
aufgeräumte IDs.

### 5.5 Schreibkommandos (`trigger-sync`, ab Phase 3; `refresh-models` ab #1609)

Der Endpunkt ist derselbe wie für Lese-Kommandos; Schreibkommandos (`fleet_protocol.WRITE_COMMANDS`)
durchlaufen davor die Gate-Kette `check_write_gates` (IC-14):

| # | Prüfung | Ablehnung |
|---|---|---|
| 1 | `X-Fleet-Write-Token` (nur wenn `--write-token-file` gesetzt) | `401 write_reauth_required` |
| 2 | letzter Heartbeat-Status der Instanz: `allow_remote_write is True` | `403 write_disabled` |
| 3 | Liveness nicht `offline`/`never` | `409 instance_offline` |
| 4 | `confirm_nonce` vorhanden, unverbraucht, ≤ 60 s alt, an Instanz + Typ + `args` gebunden | `428 confirmation_required` |

Zu 4: Ein unbekannter oder verbrauchter Nonce wird **verbrannt** (kein Retry mit anderen `args`).
Die `428`-Antwort enthält neben dem Fehlerobjekt einen frischen Nonce:

```json
{
  "error": {"code": "confirmation_required", "message": "confirm the write command with confirm_nonce"},
  "confirm_nonce": "<einmalig>",
  "expires_in": 60
}
```

Nonces liegen nur im Speicher (`NonceStore`, max. 1024 Einträge, älteste werden verworfen) und
erscheinen nie im Audit — dort stehen `confirm_issued` und `confirm_used`.

Ablauf und Status-Mapping:

```json
{"type": "trigger-sync", "args": {"mode": "validate"}, "confirm_nonce": "<nonce>"}
```

- `args` ist `{"mode": "validate" | "run"}`; jeder andere Wert oder zusätzliche Keys →
  `rejected`/`invalid_args` von der Instanz. `validate` ruft `SyncExecutor.dry_run()`, alles andere
  `SyncExecutor.run()` — beide unverändert (D11).
- `202` = Kommando `accepted` (Instanz hat angenommen, führt aus). `200` = Terminalzustand,
  **auch** `rejected`. Ein `rejected` ist damit kein Transportfehler: der Server hat zugestellt, die
  Instanz hat fachlich abgelehnt.
- Ack-Result `{"exit_code": <int>, "tail": [<≤ 50 Zeilen, redigiert, je ≤ 2000 Zeichen>]}`.
  `exit_code != 0` liefert `status: "error"` mit `error.code = "internal_error"`, nicht `rejected`.
- `refresh-models` (#1609) nutzt dieselben Gates; `args` hat genau `{"provider":
  "<FrameworkProvider>"|null}`, das Ack-Result ist `{provider, source, count, error?}` — Details in
  Abschnitt 5.7.
- Instanzseitige Ack-Codes vor `accepted`: `remote_write_disabled`, `duplicate_command`,
  `invalid_args`; nach `accepted`: `busy` nur aus dem Fleet-Gate, sowie `internal_error`. Das
  Busy-Gate (`FLEET_WRITE_GATE`) ist modulweit und auf einen Platz begrenzt; ein zweites
  Schreibkommando wird `rejected`/`busy`, bis der Terminal-Ack des ersten versendet ist.
- `duplicate_command` beantwortet jede erneute Zustellung derselben `command_id` (LRU im Client).
- Unbekannte `<id>` → `404 unknown_route` (Abschnitt 12, Punkt 2).
- **Keine Nebenwirkung auf Read-Pfad oder Admin-UI:** `get-logs`/`get-config` und laufende
  Polls werden während eines Schreibkommandos weiter bedient; `SyncExecutor`, die Admin-Routen und
  ein paralleler Admin-UI-Sync bleiben unverändert und werden vom Fleet-Gate weder erkannt noch
  blockiert (R-16/PA-8, D11).

### 5.6 `put-config` (ab Phase 4)

Gleiche Gate-Kette wie 5.5 (Write-Token, `allow_remote_write`, Liveness, `confirm_nonce`; der Nonce
ist an Instanz, Typ und `args` gebunden). Eine unbekannte `<id>` → `404 unknown_route`.

```json
{"type": "put-config",
 "args": {"key": "project", "base_sha256": "<64 Hex, klein>",
          "ops": [{"op": "set", "path": "dod-preset", "value": "rapid-prototyping"},
                  {"op": "delete", "path": "model-overrides.developer"}]},
 "confirm_nonce": "<nonce>"}
```

- `args` hat genau die Schlüssel `key` (nur `"project"`), `base_sha256` (Hash aus `get-config`,
  Feld `sha256`) und `ops` (1 bis 20 Einträge). `set` hat genau `op`, `path`, `value`; `delete`
  genau `op`, `path`. Pfade: punktgetrennte Schlüssel aus `[A-Za-z0-9_-]`.
- Ok-Result **ausschließlich** `{"backup": "<basename>"|null}` (Basename, kein Pfad; liegt neben
  `.meta-config/project.yaml`). Kein Feld `comments_lost`.
- Prüfreihenfolge instanzseitig: Form (`invalid_args`), Pfade (`path_not_writable`), Werte
  (`redacted_value`) — jeweils `rejected` **vor** `accepted`. Danach `error` nach `accepted`:
  `base_hash_mismatch`, `invalid_args` (auch Fehler aus `apply_config_ops`: ein `delete` auf einen
  fehlenden Pfad oder durch einen `null`-Abschnitt, ein Pfad über einen Nicht-Mapping-Knoten; ein
  `set` legt fehlende **und** leere (`null`) Abschnitte an), `invalid_config` (Validierung des zusammengeführten
  Dokuments, dieselben sechs Prüfungen wie die Admin-UI), `comments_lost` (Schreiben würde Kommentare
  verlieren oder die Schlüsselreihenfolge ändern: Datei nicht patchbar UND enthält Kommentare
  (oder die Reihenfolge ändert sich), Kommentar innerhalb eines
  geänderten Top-Level-Abschnitts, Löschen eines kommentierten Abschnitts; Datei unverändert,
  kein Backup, kein Remote-Opt-in; feste Meldung: "Write refused: it would drop comments or change key order (file with comments not patchable, comment in a changed section, or commented section deleted). Edit locally."), `internal_error`. Backups werden mit Modus `0600` angelegt (R-20).
- Allowlist, Sperrliste und Kommentar-Semantik: Howto, Abschnitt „Schreibpfad (Phase 4:
  Remote-Config-Edit)". Ein Restfenster zwischen Hash-Prüfung und Schreiben bleibt (keine
  Dateisperre; Admin-UI-Writes nicht über `base_sha256` gesichert) — the follow-up issue
  recommended in SPEC-fleet-f2-followups-2026-12-06 D-2 (ein Schreib-Lock für Admin-UI und Fleet).
- `error.message` ist nur bei `error`-Acks nach `accepted` redigiert und auf 200 Zeichen gekürzt;
  `rejected`-Acks sind weder gekürzt noch redigiert.
- Redaktionsmarker: `[REDACTED]` oder jede Folge `***` im Wert. Ein `set` auf den aktuellen Wert
  ist ein No-op mit `ok` und Backup.

### 5.7 `GET /api/model-catalog` (Issue #1609)

Aggregiert die `model_catalog`-Zusammenfassungen aus den Heartbeats der Instanzen. Der Fleet-Server
holt **selbst keine** Provider-Kataloge (Entscheidung D4); er zeigt nur, was die Instanzen per
`fleet-status-v1.model_catalog` melden. Auth wie alle `/api/*`-Routen (Dashboard-Token oder OIDC,
Viewer-Level 2).

```
GET /api/model-catalog[?instance=<id>]
```

- `200` `{"catalog": [...], "instances": [{"instance_id", "model_catalog": [...]}], "generated_at"}`.
  `catalog` ist die Vereinigung über alle Instanzen (je Provider gewinnt der neueste `fetched_at`,
  gekappt auf 64 Provider).
- Je Eintrag `{provider, source, count, fetched_at, catalog_version}` — genau die Felder, die
  `fleet-status-v1.model_catalog` zulässt (feldweise Limits: `provider` ≤ 64, `source` ≤ 64,
  `count` Integer ≥ 0, `fetched_at` ≤ 200, `catalog_version` ≤ 16; `maxItems` 64).
- `?instance=<id>` filtert auf eine Instanz; eine unbekannte oder leere `<id>` → `404
  unknown_instance`.
- Unzureichende Rolle → `403 insufficient_role`.
- Ein Katalogfehler auf der Instanz bricht den Heartbeat nie: `build_status` fängt ihn ab und lässt
  das Feld weg bzw. liefert eine leere Liste.

**Kommando `refresh-models`.** Derselbe `POST /api/instances/<id>/commands`-Endpunkt wie in 5.5,
mit `{"type": "refresh-models", "args": {"provider": "<FrameworkProvider>" | null},
"confirm_nonce": "<nonce>"}`. `args` hat genau den Key `provider` (`string` ≤ 64 oder `null`; alles
andere → `invalid_args`). Gate-Reihenfolge unverändert: `403 insufficient_role` →
`401 write_reauth_required` → `403 instance_revoked` → `403 write_disabled` → `409 instance_offline`
→ `428 confirmation_required`. Ack-Result `{provider, source, count, error?}`; `provider: null`
refresht alle Provider. Ein Hot-Write in `opencode.json(c)` läuft nur bei Projekt-Opt-in
`model-catalog-hotload: true` (Default `false`).

**Config-Keys, die das Kommando auswertet** (`config/ai-providers.yaml`, Projekt-Opt-in in
`.meta-config/project.yaml`):

| Key | Bedeutung |
|---|---|
| `model-catalog` | Root-Block (Geschwister von `providers`): `adapters`, `http-timeout`, `total-budget` |
| `catalog-sources` | Quellen je Provider, Prioritätsreihenfolge (leer → `static`) |
| `catalog-namespaces` | Namespace-Slugs je Provider (ID-Präfix und Registry-Filter) |
| `catalog-write-target` | Schreibziel des OpenCode-Hot-Writes (`providers-models` / `providers-models:<ns>`) |
| `model-catalog-hotload` | Projekt-Opt-in (boolean, Default `false`) für den Hot-Write |

`put-config` akzeptiert den Abschnitt `model-catalog-hotload` nur bei Allowlist-Treffer
(`REMOTE_WRITE_ALLOWLIST`). Alle Katalogfelder sind auf dem Wire snake_case
(`catalog_version`, nie `catalogVersion`). Fehlertexte folgen überall dem Format
`"<code>: <message>"` (bzw. nur `"<code>"`, wenn es keine Meldung gibt).

### 5.8 `GET/POST /api/model-sources` (Model-Catalog-Quellen, read-only im Fleet-Server)

Liefert die effektive Model-Catalog-Source-Konfiguration (Framework-Defaults + Projekt-Override).
Der Fleet-Server liest nur; er persistiert keine Projekt-Config. Auth wie alle `/api/*`-Routen
(Dashboard-Token oder OIDC, Viewer-Level 2 für GET).

```
GET  /api/model-sources
POST /api/model-sources   -> 501 read_only
```

- `200` (GET) `{"include_deprecated": <bool>, "enabled_sources": [<name>, ...], "sources": {<name>: <source-def>, ...}, "unknown_sources": [<name>, ...], "warnings": [<string>, ...], "defaults": {<framework-defaults>}, "framework_sources": {<name>: <source-def>, ...}}`.
  - `include_deprecated`: effektiver Bool (Projekt-Override gewinnt über Framework-Default).
  - `enabled_sources`: Namen der Quellen mit `enabled: true` in der effektiven Konfiguration (Reihenfolge der effektiven Quelle).
  - `sources`: effektive Quellen-Map (Framework-Defaults + `source_overrides` pro Quelle, shallow merge; Projekt gewinnt).
  - `unknown_sources`: unbekannte Quellnamen aus der Projekt-Config (`enabled_sources`/`source_overrides`), ignoriert statt Crash.
  - `warnings`: Warnungen aus der Auflösung (z. B. unbekannte Quelle ignoriert, falscher Typ für `include_deprecated`).
  - `defaults` / `framework_sources`: Framework-Defaults aus `config/model-sources.yaml` (`agent-meta`-Root).
- Projekt-Config-Quelle: `--project-config <path>` (serve), sonst Auto-Detect `<agent-meta-root>/.meta-config/project.yaml` falls vorhanden; fehlt beides, wird mit `{}` aufgelöst (reine Framework-Defaults).
- `model-catalog`-Block (Projekt): `include_deprecated` (bool), `enabled_sources` (Allowlist bekannter Namen; unbekannte ignoriert+gewarnt), `source_overrides` (Objekt pro Quellname, shallow merge in bekannte Quelle).
- `501` (POST) `{"error": "model-sources persistence is not supported by fleet-server (read-only); use admin-server /api/model-sources", "code": "read_only"}`. Persistenz nur über Admin-Server `POST /api/model-sources`.
- Unzureichende Rolle bei GET → `403 insufficient_role`. Keine Kollision mit `/api/model-catalog`.

---

## 6. Wire-Schemas

Normativ ist `fleet_protocol.SCHEMAS`; `validate_payload(name, obj)` prüft die JSON-Schema-Teilmenge
(`type`, `required`, `enum`, `maxLength`, `maxItems`, `pattern`, `minimum`, `maximum`, `items`,
`properties`) und liefert eine Liste von Feldfehlern (leer = gültig). Die folgenden Blöcke sind
wörtlich aus dem Code übernommen.

### 6.1 `fleet-enroll-v1`

```json
{
  "$id": "fleet-enroll-v1",
  "type": "object",
  "required": ["name", "prefix", "agent_meta_version"],
  "properties": {
    "name": {"type": "string", "maxLength": 100},
    "prefix": {"type": "string", "maxLength": 20},
    "agent_meta_version": {"type": "string", "maxLength": 40}
  }
}
```

### 6.2 `fleet-status-v1`

```json
{
  "$id": "fleet-status-v1",
  "type": "object",
  "required": ["schema", "name", "prefix", "agent_meta_version", "last_sync", "health",
               "providers", "allow_remote_write", "heartbeat_interval"],
  "properties": {
    "schema": {"enum": ["fleet-status-v1"]},
    "name": {"type": "string", "maxLength": 100},
    "prefix": {"type": "string", "maxLength": 20},
    "agent_meta_version": {"type": "string", "maxLength": 40},
    "last_sync": {
      "type": ["object", "null"],
      "required": ["timestamp", "exit_code", "summary", "source"],
      "properties": {
        "timestamp": {"type": "string"},
        "exit_code": {"type": ["integer", "null"]},
        "summary": {"type": "string", "maxLength": 200},
        "source": {"enum": ["sync-status", "sync-log-mtime"]}
      }
    },
    "health": {
      "type": "object",
      "required": ["state", "reasons"],
      "properties": {
        "state": {"enum": ["ok", "degraded", "error"]},
        "reasons": {"type": "array", "maxItems": 10,
                    "items": {"type": "string", "maxLength": 200}}
      }
    },
    "providers": {"type": "array", "maxItems": 32,
                  "items": {"type": "string", "maxLength": 64}},
    "allow_remote_write": {"type": "boolean"},
    "heartbeat_interval": {"type": "integer", "minimum": 10, "maximum": 300},
    "model_catalog": {
      "type": "array", "maxItems": 64,
      "items": {
        "type": "object",
        "required": ["provider", "source", "count", "fetched_at", "catalog_version"],
        "properties": {
          "provider": {"type": "string", "maxLength": 64},
          "source": {"type": "string", "maxLength": 64},
          "count": {"type": "integer", "minimum": 0},
          "fetched_at": {"type": "string", "maxLength": 200},
          "catalog_version": {"type": "string", "maxLength": 16}
        }
      }
    }
  }
}
```

`model_catalog` ist optional (rein additiv, R-5) und trägt die Katalogzusammenfassung je Provider
(#1609); ein Katalogfehler auf der Instanz lässt das Feld weg, ohne den Heartbeat zu brechen.

Health-Regel (instanzseitig gebildet, serverseitig nur gespeichert): `error`, wenn
`.meta-config/project.yaml` nicht ladbar ist oder `last_sync.exit_code` weder `0` noch `null` ist;
`degraded`, wenn `last_sync` `null` ist oder `exit_code` `null`; sonst `ok`.

### 6.3 `fleet-command-v1`

```json
{
  "$id": "fleet-command-v1",
  "type": "object",
  "required": ["command_id", "type", "args", "issued_at", "expires_at"],
  "properties": {
    "command_id": {"type": "string", "pattern": "^cmd_[0-9a-f]{16}$"},
    "type": {"enum": ["get-logs", "get-config", "trigger-sync", "put-config", "refresh-models"]},
    "args": {"type": "object"},
    "issued_at": {"type": "string"},
    "expires_at": {"type": "string"}
  }
}
```

Kommando-Args: `get-logs` `{"source": "sync"|"admin-server", "lines": 1..200}`;
`get-config` `{"key": "project"}`; `trigger-sync` `{"mode": "validate"|"run"}` (ab Phase 3);
`put-config` `{"key": "project", "base_sha256": <64 Hex>, "ops": [≤ 20]}` (ab Phase 4, Abschnitt 5.6);
`refresh-models` `{"provider": "<FrameworkProvider>"|null}` (#1609, Abschnitt 5.7).

Ack-Results: `get-logs` `{"source", "lines": [string]}` (≤ 64 KiB);
`get-config` `{"key": "project", "config": <redigiertes Mapping>, "sha256": "<sha256 hex>"}`
(≤ 512 KiB); `trigger-sync` `{"exit_code", "tail": [≤ 50 Zeilen]}` (ab Phase 3, `tail` je Zeile
redigiert und auf 2000 Zeichen gekürzt);
`put-config` ausschließlich `{"backup": string|null}` (Basename, ab Phase 4);
`refresh-models` `{"provider", "source", "count", "error"?}` (#1609). Results werden weder in die Registry noch ins Audit
geschrieben.

### 6.4 `fleet-ack-v1`

```json
{
  "$id": "fleet-ack-v1",
  "type": "object",
  "required": ["command_id", "status"],
  "properties": {
    "command_id": {"type": "string"},
    "status": {"enum": ["accepted", "ok", "error", "rejected"]},
    "result": {"type": ["object", "null"]},
    "error": {"type": ["object", "null"], "required": ["code", "message"]}
  }
}
```

### 6.5 `fleet-instances-v1`

```json
{
  "$id": "fleet-instances-v1",
  "type": "object",
  "required": ["schema", "server_time", "instances"],
  "properties": {
    "schema": {"enum": ["fleet-instances-v1"]},
    "server_time": {"type": "string"},
    "instances": {
      "type": "array",
      "maxItems": 256,
      "items": {
        "type": "object",
        "required": ["instance_id", "name", "name_mismatch", "state", "liveness",
                     "last_heartbeat", "status"],
        "properties": {
          "instance_id": {"type": "string"},
          "name": {"type": "string"},
          "name_mismatch": {"type": "boolean"},
          "state": {"enum": ["issued", "active", "revoked", "expired"]},
          "liveness": {"enum": ["online", "stale", "offline", "never"]},
          "last_heartbeat": {"type": ["string", "null"]},
          "status": {"type": ["object", "null"]}
        }
      }
    }
  }
}
```

`name` ist immer der Registry-Name aus `issue-token`. `name_mismatch` wird beim Ausliefern aus
`name` ≠ `status.name` abgeleitet und nicht gespeichert; vor dem ersten Heartbeat (`status: null`)
ist es immer `false`.

---

## 7. Kommandozustand und Übergänge

Kommandozustand (nur im Speicher, `CommandBroker`) — nach außen sichtbare Felder:

```json
{
  "command_id": "cmd_1a2b3c4d5e6f7081",
  "instance_id": "inst_3f9a1c2b4d5e6f70",
  "type": "get-logs",
  "state": "ok",
  "result": {"source": "sync", "lines": ["…"]},
  "error": null,
  "created_at": "2026-10-23T12:31:00Z",
  "updated_at": "2026-10-23T12:31:03Z"
}
```

Zustände: `queued`, `delivered`, `accepted`, `ok`, `error`, `rejected`, `expired`.
Terminalzustände: `ok`, `error`, `rejected`, `expired`.

```
              enqueue                poll (Auslieferung)
   (kein) ─────────────▶ queued ──────────────────────▶ delivered
                            │                              │
                            │ 60 s ohne Poll               │ ack accepted
                            ▼                              ▼
                         expired                        accepted
                                                           │
                                     ack ok/error ─────────┤
                                                           │ 330 s ohne Terminal-Ack
                                                           ▼
                                                   error / command_timeout
```

Erlaubte Ack-Übergänge (`ACK_TRANSITIONS` im Code):

| Ausgangszustand | erlaubte `status`-Werte im Ack |
|---|---|
| `delivered` | `accepted`, `ok`, `error`, `rejected` |
| `accepted` | `ok`, `error` |
| terminal (`ok`, `error`, `rejected`, `expired`) | keiner |

Jedes andere Ack (`rejected` auf ein `accepted`-Kommando, Ack auf einen Terminalzustand) →
`400 schema_invalid`, Zustand unverändert.

Zeit- und Aufräumregeln (`CommandBroker._sweep_locked`):

| Regel | Wert | Ergebnis |
|---|---|---|
| `queued` ohne Auslieferung | 60 s nach Einreihung | `expired` |
| `delivered` ohne Ack | 60 s nach Zustellung | `expired` |
| `accepted` ohne Terminal-Ack | 330 s nach `accepted` | `error`, `error.code = "command_timeout"` |
| Aufbewahrung nach Terminalzustand | 600 s | Eintrag wird verworfen (danach `404`) |
| Obergrenze gespeicherter Kommandos | 1000 | älteste zuerst verworfen, laufende gelten als „jetzt" |
| Queue je Instanz | 16 | weitere Einreihung → `503 queue_full` |

Zustellsemantik ist **at-most-once**: keine Redelivery. Geht eine Poll-Antwort oder ein Ack
verloren, erreicht das Kommando trotzdem über die Ablaufregeln einen Terminalzustand.

---

## 8. Fehlercodes

Codes, die der Server im HTTP-Fehlerobjekt liefert (`ERROR_STATUS` in `fleet-server.py`); die
Statusspalte ist die tatsächlich gesendete. Die letzte Spalte nennt die Phase, in der der Code
erstmals auftritt.

| Code | HTTP | Bedeutung | Phase |
|---|---|---|---|
| `invalid_token` | 401 | Token fehlt, unbekannt oder falsch (Instanz- wie Admin-Token) | 1 |
| `write_reauth_required` | 401 | Write-Token fehlt oder ist falsch (Server läuft mit `--write-token-file`) | 3 |
| `instance_revoked` | 403 | Instanz wurde widerrufen (Tombstone) | 1 |
| `enroll_expired` | 403 | Enroll-Deadline überschritten | 1 |
| `write_disabled` | 403 | Instanz meldet `allow_remote_write: false` (Default; fail closed) | 3 |
| `insufficient_role` | 403 | Token/OIDC-Rolle unter dem geforderten Level (Katalog-Route Level 2, Schreibkommandos Level 3) | 4 |
| `cross_origin` | 403 | `POST /api/*` mit fremdem `Sec-Fetch-Site` oder `Origin`-Host ungleich `Host` (Abschnitt 2) | SPEC-fleet-oidc-generic |
| `jwt_expired` | 401 | OIDC: `exp` überschritten (außerhalb des Leeway) | OIDC (#1518) |
| `jwt_issuer_mismatch` | 401 | OIDC: `iss` ungleich der konfigurierten `issuer` | OIDC (#1518) |
| `jwt_audience_mismatch` | 401 | OIDC: keine konfigurierte Audience im `aud` | OIDC (#1518) |
| `unknown_instance` | 404 | unbekannte oder leere `instance`-Auswahl in `GET /api/model-catalog?instance=` | 4 |
| `unknown_route` | 404 | Pfad/Methode unbekannt; ebenso unbekannte `<id>` bzw. `<command_id>` — auch im Schreibpfad | 1 |
| `not_enrolled` | 409 | Heartbeat/Poll/Ack/Deregister vor dem Enroll | 1 |
| `instance_offline` | 409 | Kommando an eine `offline`- oder `never`-Instanz | 1 |
| `payload_too_large` | 413 | `Content-Length` fehlt oder über dem Body-Limit (Abschnitt 9) | 1 |
| `schema_invalid` | 400 | `validate_payload` meldet Fehler, `args` kein Objekt, Body kein JSON-Objekt, abgeschnittener Body, unerlaubter Ack-Übergang | 1 |
| `unknown_command` | 400 | Typ nicht in `READ_COMMANDS ∪ WRITE_COMMANDS`; `put-config` ist ab Phase 4 bekannt | 1 |
| `confirmation_required` | 428 | **Phase 3**: `confirm_nonce` fehlt/ungültig/verbraucht; der Body enthält einen neuen Nonce und `expires_in` | 3 |
| `busy` | 503 | Verbindungslimit (288) erreicht — Antwort nur unter Plain-HTTP; unter TLS wird ohne Antwort geschlossen | 1 |
| `busy` | 503 | kein freier Poll-Slot (256 belegt), aus dem Worker nach erfolgreicher Authentisierung | 1 |
| `queue_full` | 503 | Kommando-Queue der Instanz ist voll (16) — auch für Schreibkommandos | 1 |
| `command_timeout` | 504 | nach 20 s weder Terminal- noch `accepted`-Zustand; derselbe Code steht als `error.code` im Zustand `error`, wenn ein `accepted`-Kommando 330 s ohne Terminal-Ack bleibt | 1 |
| `internal_error` | 500 | unerwarteter Fehler im Handler (kein Traceback an den Client) | 1 |

Instanzseitige Ack-Fehlercodes (`error.code` in `fleet-ack-v1`, nicht HTTP-Codes des Servers):
`unknown_command`, `invalid_args`, `remote_write_disabled`, `busy`, `duplicate_command`,
`path_not_writable`, `base_hash_mismatch`, `redacted_value`, `internal_error`; Phase 4 zusätzlich
`invalid_config` und `comments_lost`. `rejected` gilt vor, `error` nach `accepted`.
`remote_write_disabled`, `busy`, `duplicate_command` und `invalid_args` sind die Phase-3-Ablehnungen
des Schreibpfads (Abschnitt 5.5).

Liveness (nur aus der Server-Empfangszeit, nie aus Client-Zeitstempeln):

| Wert | Bedingung |
|---|---|
| `online` | Alter ≤ 2,5 × `heartbeat_interval` (bei 30 s: 75 s) |
| `stale` | Alter ≤ 10 × `heartbeat_interval` (bei 30 s: 300 s) |
| `offline` | Alter darüber |
| `never` | noch kein Heartbeat empfangen |

---

## 9. Ressourcen- und Transportlimits

Werte aus `fleet-server.py` (IC-11); Änderungen an Instanz-Obergrenze, Verbindungs- und Poll-Limit
gehören zusammen.

| Parameter | Wert | Konstante / Umsetzung |
|---|---|---|
| Max. gleichzeitige Verbindungen | 288 | `MAX_INSTANCES + RESERVED_SLOTS` = 256 + 32, `BoundedSemaphore` |
| Reserve für `/api/*`, Heartbeat, Ack, Enroll | 32 Slots | Polls belegen höchstens 256 der 288 Slots |
| Poll-Slots | 256 | `poll_slots = BoundedSemaphore(MAX_INSTANCES)`, ein Poll je Instanz |
| Pre-Auth-Verbindungen je Quell-IP | 8 | `PREAUTH_LIMIT`; die 9. wird geschlossen (TLS ohne Antwort, Plain 503); Loopback ausgenommen |
| Deadline Request-Zeile + Header + Body | 10 s absolut ab `accept()` | `REQUEST_DEADLINE` |
| Socket-Timeout des Handlers | 35 s | `HANDLER_TIMEOUT`, gilt nur für das Schreiben der Antwort |
| Poll-Haltezeit | ≤ 25 s | `POLL_MAX_WAIT` |
| Kommandos je Poll-Antwort | 4 | `POLL_BATCH` |
| Kommando-Queue je Instanz | 16 | `QUEUE_LIMIT` → `queue_full` |
| Kommando-Ablauf | 60 s `queued`, 60 s `delivered`, 330 s `accepted` | `QUEUE_TTL`, `DELIVERED_TTL`, `ACCEPTED_TTL` |
| Aufbewahrung Terminalzustand | 600 s | `RETENTION` |
| Gespeicherte Kommandos | 1000 | `MAX_COMMANDS` |
| Dashboard-Wartezeit auf Ergebnis | 20 s | `DASHBOARD_WAIT` → `504 command_timeout` |
| Body-Limit Instanz-POST | 1 MiB | `INSTANCE_BODY_LIMIT` |
| Body-Limit Dashboard-POST | 64 KiB | `DASHBOARD_BODY_LIMIT` |
| Instanzen in der Registry | 256 | `MAX_INSTANCES` |
| Heartbeat-Intervall | 30 s (Bereich 10–300) | Client-angemeldet, Server klemmt auf Default bei ungültigem Wert |
| Registry-Flush (Heartbeat-Batching) | 60 s | `FLUSH_INTERVAL` |
| Listen-Backlog | 32 | `request_queue_size` |
| Threads | `daemon_threads = True` | 288 Handler + Hauptthread |
| TLS | 1.2+ | `ssl.PROTOCOL_TLS_SERVER`, `minimum_version = TLSv1_2` |

Über dem Verbindungslimit: Plain-HTTP erhält einen festen `503 busy`-Body, TLS wird ohne Antwort
geschlossen (der Hauptthread schreibt nie auf einen TLS-Socket). Verhalten bei Überschreitung der
10-s-Deadline: Verbindung wird ohne Antwort geschlossen.

---

## 10. Registry-Format (`<state-dir>/registry.json`)

```json
{
  "schema": "fleet-registry-v1",
  "instances": {
    "inst_3f9a1c2b4d5e6f70": {
      "name": "agent-meta",
      "state": "active",
      "token_hash": "sha256:<64 hex>",
      "pending_token_hash": null,
      "pending_until": null,
      "issued_at": "2026-10-23T12:00:00Z",
      "enroll_deadline": "2026-10-24T12:00:00Z",
      "enrolled_at": "2026-10-23T12:05:00Z",
      "revoked_at": null,
      "revoked_by": null,
      "last_heartbeat": "2026-10-23T12:30:00Z",
      "heartbeat_interval": 30,
      "status": {
        "schema": "fleet-status-v1", "name": "agent-meta", "prefix": "am",
        "agent_meta_version": "2.0.0", "last_sync": null,
        "health": {"state": "degraded", "reasons": ["no sync record"]},
        "providers": ["Claude", "Opencode", "Gemini"],
        "allow_remote_write": false, "heartbeat_interval": 30
      }
    }
  }
}
```

| Feld | Bedeutung |
|---|---|
| `schema` | fest `fleet-registry-v1`; ein fremdes Schema ist ein State-Fehler (Exit 1) |
| `instance_id` (Schlüssel) | `inst_` + `secrets.token_hex(8)` |
| `name` | serverautoritativ, nur von `issue-token` gesetzt, eindeutig unter nicht-terminalen Einträgen |
| `state` | `issued` → `active` → `revoked`/`expired` (Abschnitt „Zustandsmaschine") |
| `token_hash` | `sha256:<hex>` des Instanz-Tokens, nie Klartext |
| `pending_token_hash` / `pending_until` | Rotationsfenster; erster Request mit dem neuen Token promoviert ihn |
| `issued_at` / `enroll_deadline` / `enrolled_at` | Zeitstempel des Enroll-Lebenszyklus |
| `revoked_at` / `revoked_by` | `server` oder `instance` |
| `last_heartbeat` | Server-Empfangszeit des letzten Heartbeats (nicht die Client-Zeit) |
| `heartbeat_interval` | zuletzt gemeldetes Intervall (Default 30) |
| `status` | letzter `fleet-status-v1`-Payload, unverändert gespeichert |

Eigenschaften:

- Nur Metadaten, Hashes, Zeitstempel und der letzte Status-Payload — nie Klartext-Token, nie
  Config- oder Log-Inhalt.
- Datei 0600, Verzeichnis 0700; existiert das Verzeichnis mit Group-/Other-Bits, verweigern `serve`
  und CLI den Start (Exit 2).
- Schreiben atomar: Temp-Datei `.registry.json.<16 hex>.tmp` per `create_private_file`
  (`O_CREAT|O_EXCL|O_WRONLY`, 0600 ab Erzeugung), `fsync`, `os.replace`. Beim Start werden
  liegengebliebene Temp-Dateien entfernt.
- Persistenz sofort bei Zustandsübergängen (issue/enroll/rotate/revoke/expire), Heartbeat-Updates
  gesammelt höchstens alle 60 s (plus periodischer Force-Flush durch `serve`).
- Obergrenze 256 Einträge; `revoked`/`expired` bleiben als Tombstone erhalten, Löschen ist Nicht-Ziel.
- `serve` und mutierende CLI-Kommandos schließen sich aus (`<state-dir>/serve.pid` + Prozess-Check).

Zustandsmaschine je Instanz:

```
            issue-token
   (none) ─────────────▶ issued ──enroll (Token gültig, vor Deadline)──▶ active
                           │                                              │  ▲
                           │ Deadline überschritten                       │  │ erster Request mit neuem Token
                           ▼                                              │  │ bzw. Grace-Ablauf
                        expired              rotate-token ──▶ active+pending
                                                                          │
              revoke (CLI) │ deregister (Instanz) │ revoke während pending
                           ▼
                        revoked  (terminal, Tombstone)
```

---

## 11. Audit-Format

Zwei provider-neutrale JSONL-Dateien, je eine Zeile pro Ereignis:

| Seite | Pfad |
|---|---|
| Server | `<state-dir>/audit.log` |
| Instanz | `<root>/.meta-viz/fleet-audit.log` |

Feldmenge (`AuditLog.append`):

```json
{
  "ts": "2026-10-23T12:31:00Z",
  "side": "server",
  "event": "command_ack",
  "outcome": "ok",
  "instance_id": "inst_3f9a1c2b4d5e6f70",
  "command_id": "cmd_1a2b3c4d5e6f7081",
  "command": "get-logs",
  "actor": "instance",
  "detail": "ok"
}
```

| Feld | Werte |
|---|---|
| `ts` | ISO-8601 UTC mit `Z` |
| `side` | `server` \| `instance` |
| `event` | siehe Ereignisliste unten |
| `outcome` | `ok` \| `error` \| `rejected` \| `denied` |
| `instance_id`, `command_id`, `command` | String oder `null` |
| `actor` | `dashboard` \| `cli` \| `instance` \| `server` |
| `detail` | ≤ 200 Zeichen, durch `redact_text` redigiert |

Ereignisse (`AUDIT_EVENTS`): `issue`, `enroll`, `rotate_start`, `rotate_complete`, `revoke`,
`deregister`, `expire`, `auth_failed`, `pin_mismatch`, `tls_refused`, `config_invalid`,
`command_enqueued`, `command_delivered`, `command_ack`, `command_rejected`, `write_gate_denied`,
`confirm_issued`, `confirm_used`.

Regeln:

- Datei 0600 ab Erzeugung (`O_CREAT|O_APPEND|O_WRONLY, 0o600`, danach `fchmod` auf demselben fd).
- Rotation: über 2000 Zeilen → auf die neuesten 1000 kürzen, atomar über Temp-Datei + `os.replace`.
- Heartbeats und Polls erzeugen **keine** Zeile.
- Pre-Auth-Ereignisse (`auth_failed`, `tls_refused`) werden aggregiert: höchstens eine Zeile pro
  Ereignistyp und Minute mit `outcome: "denied"` und `detail = "count=<N> ips=<bis zu 5 IPs>"`.
  Ein nicht authentisierter Angreifer erzeugt damit höchstens zwei Zeilen pro Minute.
- Schreibfehler führen zu genau einer Warnung auf stderr und niemals zu einer Ausnahme im Request.

---

## 12. Bekannte Abweichungen zwischen Doku und Code

Diese Punkte sind bei der Erstellung gegen den realen Code geprüft worden und bleiben hier
dokumentiert, damit Leser nicht über sie stolpern. Sie sind **nicht** durch diese Referenz behoben.

1. `fleet-command-v1` fordert `issued_at` und `expires_at`, der ausgelieferte Kommandozustand
   (`_public_command`, `COMMAND_KEYS`) enthält jedoch `instance_id`, `created_at` und `updated_at`
   statt dieser beiden Felder. Ein `validate_payload("fleet-command-v1", …)` auf die tatsächliche
   Poll-Antwort würde daher fehlschlagen; die Poll-Antwort selbst wird nicht validiert.
2. Unbekannte `<id>` in `GET /api/instances/<id>` und unbekannte `<command_id>` in
   `GET /api/commands/<id>` antworten mit `404 unknown_route`, nicht mit `unknown_instance` bzw.
   `unknown_command`. Das gilt auch im
   Schreibpfad: `POST /api/instances/<id>/commands` mit unbekannter `<id>` → `404 unknown_route`.
   Ausnahme ist die #1609-Katalog-Route `GET /api/model-catalog?instance=<id>`: sie antwortet bei
   unbekannter Instanz bewusst mit `404 unknown_instance` (Abschnitt 5.7).
3. `revoke` behält den `token_hash` des Tombstones (bewusste Abweichung von der IC-8-Klammer, im
   Code dokumentiert). Nur so kann der nächste Request `403 instance_revoked` statt `401` erhalten.

---

## Querverweise

- Spec: `docs/specs/2026-10-23-fleet-server-spec.md` (IC-7, IC-8, IC-9, IC-11, IC-14, IC-15)
- Betrieb, Enrollment, TLS/Pinning, Rotation, Write-Token, Reverse-Proxy-Logging und Rollback:
  `docs/howto/fleet-server.md` (Schreibpfad: Abschnitte „Schreibpfad (Phase 3: Remote-Sync)" und „Schreibpfad (Phase 4:
  Remote-Config-Edit)")
- Dashboard: `docs/ui/fleet-ui.html` (CSP und Rendering-Regeln in Spec IC-13)

## 6.x Hermes als Provider-Eintrag (Issue #800, ADR 0018)

`fleet-status-v1.providers` ist eine **String-Liste** der im enrolled Projekt-Checkout aktiven
Provider-Namen (`ai-providers` aus `.meta-config/project.yaml`). Wird `Hermes` dort aktiviert,
erscheint `"Hermes"` in dieser Liste — der Eintrag belegt **ausschließlich die Provider-Auswahl**,
nicht eine Hermes-Installation, eine Version oder einen installierten Plugin-Stand (R17). Ohne
`Hermes` in `ai-providers` fehlt der Eintrag.

Never-writable bleibt unverändert: `put-config` kann `plugins` nicht schreiben (`REMOTE_NEVER_WRITABLE`)
und `hermes`/`hermes-plugin` nicht schreiben (nicht in der Allowlist) — der Versuch endet mit
`path_not_writable`. Das Hermes-Plugin selbst hat **keinen** Netzwerk-Client und keinen
Fleet-Schreibpfad; der Admin-Server-Client bleibt der einzige Fleet-Sprecher. `trigger-sync` stößt
den bestehenden Sync an, der ausschließlich den Projekt-`plugin_dir` reconciled — es installiert
nichts ins Hermes-Profil (das ist der separate Install-Befehl, ADR 0020).

