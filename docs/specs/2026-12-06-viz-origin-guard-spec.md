# Viz-Logger Origin/Host-Guard — Spec

> Status: APPROVED (2026-12-06)
> **Rev. 1.2 (2026-12-06):** Runde 2 — APPROVED; R5 (zwei
> Wildcard-Literale bleiben bewusst) explizit dokumentiert.
> **Rev. 1.1 (2026-12-06):** Review-Runde 1 eingearbeitet — 0 Blocker, 7 Major
> (Python-3.9-Annotation, `OriginRejected`-Konstruktor, unmögliche AC-Formulierung,
> duplizierte Wildcard-Konstante, untestbare AC, spec-id-Marker, Doku-Zeilenanker),
> 6 Minor, 4 Info.
> **Issue:** #1272 — Teil 1 von 2 (SSE-Origin/Host-Guard). Teil 2
> (provider-agnostische Event-Quelle, `viz_event_source: hook|mcp|none`) ist
> **nicht** Gegenstand dieser Spec.
> **Batch:** 2026-12-06, PR-1 von 4.
> **spec-id:** `SPEC-viz-origin-guard-2026-12-06`
> **Basis:** `main` @ `2c595183d0675e47ad09d8c0e88be3207a055163`.
> **Ablage:** dieser Entwurf liegt vorerst unter `.tmp/specs/` (Schreibrecht in
> `docs/specs/` liegt beim `documenter`); vor der Plan-Erstellung wandert er
> unverändert nach `docs/specs/2026-12-06-viz-origin-guard-spec.md` (der
> Dateiname matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:51`).

## Problem

Der MCP-SSE-HTTP-Server in `scripts/viz-logger.py` liefert an **jeden** Aufrufer
`Access-Control-Allow-Origin: *` und prüft weder `Origin` noch `Host`.

| Stelle | Befund |
|---|---|
| `scripts/viz-logger.py:480-485` | `do_OPTIONS` antwortet 200 mit `Access-Control-Allow-Origin: *` |
| `scripts/viz-logger.py:500` | `_handle_sse` setzt `Access-Control-Allow-Origin: *` auf dem Event-Stream |
| `scripts/viz-logger.py:546` | `_handle_message` setzt `Access-Control-Allow-Origin: *` auf dem POST-Ack |
| `scripts/viz-logger.py:536` | einziger `self.headers`-Zugriff der Klasse ist `Content-Length` |

Der Server bindet hart auf Loopback (`scripts/viz-logger.py:580`:
`ThreadingHTTPServer(("127.0.0.1", port), _MCPSSERequestHandler)`). Loopback
schützt nicht gegen DNS-Rebinding: eine beliebige Webseite im selben Browser
erreicht `http://127.0.0.1:9090/...`, CORS `*` gibt den Lesezugriff frei, und
`POST /message` führt ohne Origin-Prüfung schreibende MCP-Tools
(`log_viz_event`) aus.

Der Admin-Server macht es seit #588/#897 korrekt und ist die
Referenzimplementierung:

- `scripts/admin-server.py:212` — `WILDCARD_HOSTS = ("0.0.0.0", "::", "")`
- `scripts/admin-server.py:1305-1354` — `AuthService.check_origin`: `origin`
  vorhanden (auch `""`) ⇒ muss exakt `http://<allowed-host>:<bind-port>` sein;
  `origin` fehlt ⇒ nur `Host`-Prüfung (curl/CLI bleibt nutzbar); `host` muss
  `<allowed-host>:<port>` **oder** `<bind-host>:<port>` sein.
- `scripts/admin-server.py:4194-4210` — Handler reicht Header und
  Serverkonfiguration an den statischen Helper.
- Tests: `tests/test_admin_server.py:766-863` (Klasse `TestCheckOrigin`) und
  `:2948-2970` (`TestCheckOriginBindHost`).

Die Logik existiert also, aber nur im 7740-Zeilen-Admin-Server und nicht
wiederverwendbar.

## Ziel

1. `scripts/viz-logger.py` lehnt fremde `Origin`/`Host` mit **403** ab — auf
   `GET /sse`, `POST /message` und `OPTIONS`.
2. CORS-Header nur noch für erlaubte Origins, nie `*`.
3. Die Entscheidung existiert **einmal** in `scripts/lib/` und wird von
   Admin-Server und Viz-Logger geteilt — inklusive **einer** Definition der
   Wildcard-Host-Menge (kein Duplikat, kein `if provider == ...`).
4. Kein neuer Config-Key.
5. Kein Pin dieses Batches bewegt sich.

## Nicht-Ziele

- Kein Token/Auth am SSE-Endpunkt (bricht die MCP-Client-Konfiguration; in
  #1272 ausdrücklich „optional, später"). Der Transport ist laut
  `config/plugin-catalog.yaml:99-104` `stdio`, nicht HTTP.
- Kein Netzwerk-Bind (`--host`, Entscheidung 31 / #896); der Server bleibt hart
  auf `127.0.0.1`.
- Kein Umbau des stdio-MCP-Pfads (`run_mcp_server`,
  `tests/test_viz_logger_mcp_stdio.py`).
- Kein Umbau von `AuthService` zu einem Paket; keine Änderung der Fehlertexte,
  die `tests/test_admin_server.py:2948-2970` prüft.
- **Kein Anfassen von `rules/2-platform/agent-meta-admin-ui.md`** (Batch-
  Constraint für PR-1). Der dort stehende Zeilenanker auf
  `viz-logger.py:580` (`:75`, `:99`) driftet damit; das ist bewusst deferred und
  in AC-1272.11 als offener Punkt dokumentiert.
- Teil 2 von #1272 (Capability-Flag je Provider) — eigene Spec.

## Interface Contracts

### Neu: `scripts/lib/http_origin.py` (stdlib only, keine I/O)

```python
from __future__ import annotations          # PFLICHT (Python-3.9-Matrixjob)

class OriginRejected(Exception):
    """Origin/Host nicht erlaubt."""
    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason    # "origin-not-allowed" | "host-not-allowed"
        self.detail = detail    # der abgelehnte Wert, unformatiert

def check_origin_host(
    *,
    origin: str | None,
    host: str,
    allowed_hosts: Sequence[str],
    bind_host: str,
    bind_port: int,
    wildcard_hosts: Sequence[str],
) -> None: ...
```

- **`from __future__ import annotations` ist Pflicht:** ohne ihn wertet
  Python 3.9 die `str | None`-Annotation bei der Definition aus
  (`TypeError`) und `scripts/lib/consistency/python_compat.py:55-84` meldet
  zusätzlich ERROR `python.py39-union-syntax`. Der 3.9-Matrixjob bricht sonst.
- **`OriginRejected` hat einen echten Konstruktor.** Eine reine
  Attribut-Annotation würde `AttributeError` werfen, sobald der
  Admin-`check_origin` `exc.reason` liest. `str(exc)` ist informativ, aber der
  Vertrag sind die Attribute.
- **`wildcard_hosts` ist Keyword-Pflicht, kein Default.** Ein Default würde
  `("0.0.0.0", "::", "")` ein zweites Mal definieren — genau die von Ziel 3
  verbotene Doppelquelle. Die einzige Definition bleibt
  `scripts/admin-server.py:212`; das neue Modul importiert sie nicht (Zyklus:
  `admin-server.py` importiert `lib`, nicht umgekehrt), der Viz-Logger übergibt
  das Literal ebenfalls nicht — er bindet hart auf Loopback und übergibt
  `wildcard_hosts=("0.0.0.0", "::", "")` als **eine** benannte Konstante
  `_WILDCARD_HOSTS` in `viz-logger.py`, mit Kommentar „mirror of
  `admin-server.WILDCARD_HOSTS` (#588)". Zwei Dateien, zwei Server, eine
  Semantik — nicht zwei Kopien derselben Allowlist-Logik.

Vertrag (identisch zu `scripts/admin-server.py:1314-1354`):

- `origin is not None` (auch `""`, `"null"`): muss in
  `{f"http://{h}:{bind_port}" for h in allowed_hosts + ([bind_host] wenn
  bind_host nicht in wildcard_hosts)}` liegen, sonst
  `OriginRejected("origin-not-allowed", origin)`.
- `origin is None`: nur `host` prüfen.
- `host` muss `f"{h}:{bind_port}"` für ein `h` aus `allowed_hosts` **oder**
  `f"{bind_host}:{bind_port}"` sein, sonst
  `OriginRejected("host-not-allowed", host)`.
- Rein: keine Header-Zugriffe, kein Socket, kein Logging, keine Exceptions
  außer `OriginRejected`.

### Geändert: `scripts/admin-server.py`

- `AuthService.check_origin` (`:1305`) behält Signatur und `SecurityError`-
  Vertrag und delegiert die Entscheidung. Die Fehlertexte bleiben **wörtlich**
  (`:1339-1343`, `:1349-1354`), inklusive `{origin!r}` / `{host!r}` — der
  Admin-Server wendet `!r` auf `OriginRejected.detail` an, nicht der Helper.
  Grund: Tests prüfen Substrings (`tests/test_admin_server.py:860-863`, `:2965`),
  künftige Volltext-Asserts dürfen nicht brechen.
- `WILDCARD_HOSTS` (`:212`) wird unverändert als `wildcard_hosts=` übergeben;
  keine zweite Definition.

### Geändert: `scripts/viz-logger.py`

- Neue Konstanten `_ALLOWED_ORIGIN_HOSTS = ("127.0.0.1", "localhost")`,
  `_BIND_HOST = "127.0.0.1"` und `_WILDCARD_HOSTS = ("0.0.0.0", "::", "")`.
  `run_http_server` (`:578`) bindet auf `_BIND_HOST` **und** die Startmeldung
  (`:581`) nutzt `_BIND_HOST`, damit Bind, Ausgabe und Guard nicht driften.
- **`::1` ist bewusst nicht in `_ALLOWED_ORIGIN_HOSTS`:** `f"http://{h}:{port}"`
  ergäbe `http://::1:9090`, ein Browser sendet aber `http://[::1]:9090`; der
  Server bindet ohnehin nur IPv4-Loopback. Der Bestandsfehler aus
  `scripts/admin-server.py:1337,1345` wird hier nicht kopiert, sondern als Q3
  offen benannt. Der Admin-Server behält sein Verhalten unverändert.
- `_MCPSSERequestHandler._origin_guard(self) -> bool`: ruft
  `check_origin_host(origin=self.headers.get("Origin"),
  host=self.headers.get("Host", ""), allowed_hosts=_ALLOWED_ORIGIN_HOSTS,
  bind_host=_BIND_HOST, bind_port=self.server.server_port,
  wildcard_hosts=_WILDCARD_HOSTS)`; bei `OriginRejected` antwortet sie `403`
  mit `Content-Type: text/plain` und **ohne** CORS-Header, dann `False`.
- `_cors_origin(self) -> str | None`: gibt den anfragenden Origin zurück, wenn
  er erlaubt ist, sonst `None`; ersetzt die drei `"*"`-Setzungen.
- `do_GET` (`:468`), `do_POST` (`:474`), `do_OPTIONS` (`:480`) rufen den Guard
  als **erste** Anweisung auf. Bei Ablehnung werden `_handle_sse` /
  `_handle_message` nie erreicht und kein Eintrag in `_sse_sessions`
  (`:461-462`, `:494`) angelegt.
- Import: `from lib.http_origin import OriginRejected, check_origin_host`.
  Beim **Skriptstart** (`python scripts/viz-logger.py`) liegt `scripts/` als
  `sys.path[0]` bereit — dieselbe Annahme wie `scripts/admin-server.py:74`
  (`from lib.io import yaml_safe_load`). Für importlib-Konsumenten ohne
  `tests/conftest.py:35-37` gilt das **nicht**; die neuen Tests importieren das
  Modul deshalb über den Conftest-Mechanismus, nicht über einen nackten
  `importlib`-Load.

### Neu: Testdateien (Review m2 — bisher unbenannt)

- `tests/test_http_origin.py` — Helper-Vertrag (AC-1272.1, -2, -6, -7).
- `tests/test_viz_logger_http_guard.py` — Handler-Verhalten (AC-1272.3-5, -8-10).
  Das Repo hat heute **null** Tests für `_MCPSSERequestHandler` (Grep über
  `tests/` ohne Treffer); der Handler-Test stubbt `self.headers`,
  `self.wfile` (`io.BytesIO`) und `self.server.server_port` — das Muster der
  bestehenden `AdminRequestHandler`-Tests.

## Datenfluss

```
HTTP-Request
  └─ do_GET / do_POST / do_OPTIONS
       └─ _origin_guard()
            ├─ check_origin_host(Origin, Host, Allowlist, Bind, Wildcards)  [rein]
            ├─ OriginRejected ──> 403 text/plain, KEIN CORS/SSE-Body, return False
            └─ ok ──> _cors_origin() ──> Access-Control-Allow-Origin: <origin|nichts>
                        ├─ GET  /sse      → _handle_sse()      → Session in _sse_sessions
                        ├─ POST /message  → _handle_message()  → 202 + Ack
                        └─ OPTIONS        → 200 + Methoden/Header
```

Der Guard läuft **vor** Body-Read: ein abgelehnter POST konsumiert keinen Body
und legt keine Session an.

## Acceptance Criteria

1. **AC-1272.1 (Helper existiert, 3.9-fest):** `scripts/lib/http_origin.py`
   existiert, importiert nur die Stdlib, beginnt mit
   `from __future__ import annotations`, exportiert `check_origin_host` und
   `OriginRejected`; `OriginRejected("origin-not-allowed", "x")` setzt
   `.reason`/`.detail`; `wildcard_hosts` ist ein Pflicht-Keyword (kein Default).
   Verortet in `tests/test_http_origin.py`.
2. **AC-1272.2 (Admin-Parität):** `pytest tests/test_admin_server.py` bleibt
   vollständig grün, insbesondere `:766-863` und `:2948-2970` ohne Änderung;
   der String `allowed_origins = {` kommt in `scripts/admin-server.py` nicht
   mehr vor (die Allowlist-Arithmetik lebt nur noch im Helper).
3. **AC-1272.3 (SSE-Ablehnung):** `GET /sse` mit `Origin: http://evil.example`
   ⇒ 403, kein `Access-Control-Allow-Origin`-Header, und auf `self.wfile`
   wurde **kein `text/event-stream`-Body und kein `event: endpoint`-Frame**
   geschrieben (die 403-Statuszeile selbst geht technisch über `wfile` — das
   ist kein SSE-Body), kein Eintrag in `_sse_sessions`.
4. **AC-1272.4 (POST-Ablehnung):** `POST /message?sessionId=<gültig>` mit
   `Origin: http://evil.example` ⇒ 403 und `.meta-viz/events.jsonl` bleibt
   byte-identisch.
5. **AC-1272.5 (Allowlist positiv):** `Origin: http://127.0.0.1:<port>` und
   `Origin: http://localhost:<port>` ⇒ 200 auf `GET /sse`; der CORS-Header
   enthält genau diesen Origin.
6. **AC-1272.6 (Nicht-Browser):** ohne `Origin` und mit
   `Host: 127.0.0.1:<port>` ⇒ 200; ohne `Origin` und mit
   `Host: attacker.example` ⇒ 403.
7. **AC-1272.7 (`Origin: null`):** ⇒ 403 (Sandboxed-iframe/`file://`).
8. **AC-1272.8 (kein Wildcard, OPTIONS):** Preflight von erlaubtem Origin ⇒ 200
   mit `Access-Control-Allow-Origin: <origin>`; von fremdem ⇒ 403. In **keinem**
   Pfad ist das zweite Argument des Headers das Literal `*` — geprüft als
   Quelltext-Assertion auf `send_header("Access-Control-Allow-Origin", …)`
   (die drei Aufrufe bleiben bestehen, ihr Argument ändert sich) **und** als
   Laufzeit-Assertion über die drei Handler-Pfade. Ersetzt die frühere,
   nicht prüfbare AC-1272.9 (Review m1).
9. **AC-1272.9 (Bind/Guard/Ausgabe gekoppelt):** `run_http_server` bindet auf
   `_BIND_HOST`, die Startmeldung nutzt `_BIND_HOST`, und nach Umsetzen von
   `_BIND_HOST` per `monkeypatch` akzeptiert der Guard
   `Origin: http://<neuer Bind>:<port>` **ohne** dass `_ALLOWED_ORIGIN_HOSTS`
   wächst (der `bind_host`-Zweig greift, `scripts/admin-server.py:1335,1347`).
   Das ist das testbare Observable — nicht „die Allowlist folgt" (Review M5).
10. **AC-1272.10 (kein Pin bewegt):** `pytest tests/test_ac01_render_identity.py
    tests/test_opencode_v2_surface.py` bleibt grün ohne Rebaseline; die
    berührten Pfade (`scripts/lib/http_origin.py`, `scripts/admin-server.py`,
    `scripts/viz-logger.py`, `tests/*`, `docs/api/*`, `docs/howto/*`) kommen in
    `tests/fixtures/ac01-baseline/hashes.json` nicht vor (verifiziert: 0
    Treffer für `scripts/`, `docs/api/`, `docs/howto/`).
11. **AC-1272.11 (Doku + Anker):** `docs/api/admin-ui-reference.md:264-269` und
    `docs/howto/admin-ui-remote-access.md:82-95` nennen den Origin/Host-Guard
    des SSE-Endpunkts; die Zeilenanker auf `scripts/viz-logger.py:580` werden
    in **beiden** Dateien auf die neue Bind-Zeile gezogen (heute
    `admin-ui-reference.md:268`, `admin-ui-remote-access.md:94`). Die
    Skill-Quelle `rules/2-platform/agent-meta-admin-ui.md:75,99` bleibt
    bewusst unverändert (Nicht-Ziel) — der verbleibende Anker-Drift wird als
    Folge-Issue-Kandidat im PR-Body vermerkt.
12. **AC-1272.12 (Stdio unberührt):** `pytest tests/test_viz_logger_mcp_stdio.py`
    grün; der stdio-Pfad importiert `lib.http_origin` nicht.

## Offene Fragen + Risiken

**Q1 — Erlaubte Origins ohne Config-Key?**
Default: ja, abgeleitet aus dem harten Loopback-Bind (`127.0.0.1`, `localhost`
+ `bind_port`). Der Server kann nicht netzweit binden, die Allowlist kann also
nicht mehr können als der Bind. Alternative `viz.mcp.allowed-hosts` verworfen:
`config/project-config.schema.json:2824-2836` ist `additionalProperties: false`,
der Key zöge Schema-Change plus Admin-UI-Editor nach sich.

**Q2 — Bricht der Guard einen legitimen Browser-MCP-Client?**
Ein Client im Browser auf einem **anderen** Loopback-Port bekäme 403. Default:
akzeptiert und dokumentiert, weil genau dieser Fall die Lücke ist. Der
produktive Transport ist `stdio` (`config/plugin-catalog.yaml:99-104`).

**Q3 — Soll der Admin-Server `::1` behalten?**
Ja. Sein `check_origin` ist bestehendes, getestetes Verhalten (#588); eine
Angleichung an die Bracket-Form ist ein eigener Fix. Der Viz-Logger erbt den
Fehler nicht. **Frage an den Reviewer:** soll daraus ein Folge-Issue werden
(`::1` erzeugt `http://::1:<port>`, nie `http://[::1]:<port>`)?

**R1 — Verhaltensänderung an einem laufenden Endpunkt.** Browser-basierte
Dev-Clients, die `Origin` senden, brechen. Minderung: AC-1272.6 hält den
header-losen Pfad offen, AC-1272.11 dokumentiert die Änderung, der stdio-Pfad
ist unberührt.

**R2 — Fehlertext-Drift beim Admin-Refactor.** Minderung: Texte wörtlich,
`!r` bleibt im Admin-Server, Helper liefert Rohwerte.

**R3 — `self.server.server_port` in Handler-Unit-Tests.** Im echten Serverlauf
gesetzt, in direkt instanziierten Tests zu stubben.

**R4 — `Host` wird immer geprüft.** Ein HTTP/1.0-Request ohne `Host` wird 403 —
gewollt (fail closed), deckungsgleich mit #588.

**R5 — Zwei Wildcard-Konstanten (Admin + Viz-Logger).** Bewusst: ein Import
`scripts/lib/http_origin.py` → `admin-server.py` wäre verkehrt herum und würde
den 7740-Zeilen-Server in jeden Import ziehen. Minderung: Kommentar auf beiden
Seiten plus AC-1272.1 (Helper hat keinen Default).

**R5 — Zwei Wildcard-Literale (bleibt bewusst).** Ziel 3 verlangt „eine
Definition" der Wildcard-Host-Menge; tatsächlich stehen zwei Literale:
`scripts/admin-server.py:212` (`WILDCARD_HOSTS`) und `scripts/viz-logger.py`
(`_WILDCARD_HOSTS`). Der Helper darf den 7740-Zeilen-Server nicht importieren
(Zyklus und Ladezeit), also ist die **Semantik** einmal definiert, das
**Literal** zweimal. Bewusst; im PR-Body als verbleibende Abweichung nennen.

## Trace-Anker

- `spec-id: SPEC-viz-origin-guard-2026-12-06`
- Issue #1272 (Teil 1). Verwandt: #588, #897 (Admin-Origin-Guard), #577
  (Token-Query für SSE), Entscheidung 31 / #896 (Bindeverhalten).
- Plan muss `**Spec:** docs/specs/2026-12-06-viz-origin-guard-spec.md` und
  diesen `spec-id` referenzieren.

## Quellen (am HEAD `2c595183` gelesen)

- `scripts/viz-logger.py:461-462`, `:465`, `:468-478`, `:480-485`, `:487-523`,
  `:500`, `:525-572`, `:536`, `:546`, `:574-575`, `:578-581`.
- `scripts/admin-server.py:74`, `:212`, `:1202`, `:1259-1269`, `:1305-1354`
  (`:1335`, `:1337`, `:1340`, `:1345`, `:1347`, `:1350`), `:4194-4210`.
  Dateilänge 7740 Zeilen.
- `tests/test_admin_server.py:766-863` (`TestCheckOrigin`),
  `:2948-2970` (`TestCheckOriginBindHost`), `:860-863`, `:2965`.
- `tests/test_viz_logger_mcp_stdio.py:11`, `:29-42`.
- `tests/conftest.py:35-37` (`sys.path`-Setup).
- `docs/api/admin-ui-reference.md:264-269` (`:268` Anker),
  `docs/howto/admin-ui-remote-access.md:82-95` (`:94` Anker),
  `config/project-config.schema.json:2824-2836`,
  `config/plugin-catalog.yaml:99-104`.
- `scripts/lib/consistency/python_compat.py:36-37`, `:55-84`.
- `scripts/lib/consistency/spec_plan.py:51` (`_SPEC_RE`), `:88` (`_SPEC_ID_RE`).
- `rules/2-platform/agent-meta-admin-ui.md:75`, `:99` (deferred, nicht angefasst).
