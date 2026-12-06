---
pipeline_stages:
  implement: 3   # Stage `implement` (plan-driven) -> Step 3 (handler guard); Tasks 3/4/6 sind Implementierungs-Tasks
status: geplant
date: 2026-12-06
rev: 1
spec-id: SPEC-viz-origin-guard-2026-12-06
klasse: M (8 Dateien)
base-commit: 2c595183
branches:
  - fix/viz-origin-guard-2026-12-06
closes:
  - "#1272"
refs:
  - "#588"
  - "#897"
  - "#577"
  - "#896"
---

# Viz-Logger Origin/Host-Guard (2026-12-06) — Implementation Plan

> Status: **geplant**, Rev. 1. Spec `APPROVED` Rev. 1.2.
> **Ein PR**: `fix/viz-origin-guard-2026-12-06`. Kein Rebaseline. Kein
> `isolation: "worktree"`.

**Goal:** `scripts/viz-logger.py` lehnt fremde `Origin`/`Host` mit 403 ab
(`GET /sse`, `POST /message`, `OPTIONS`), setzt CORS nur noch für erlaubte
Origins, und die Entscheidung existiert **einmal** in
`scripts/lib/http_origin.py`, geteilt mit `scripts/admin-server.py`.

**Architecture:** Eine reine Funktion `check_origin_host(...)` (keine I/O,
keine Header-Zugriffe, eine Exception `OriginRejected(reason, detail)`) ersetzt
die Allowlist-Arithmetik in `AuthService.check_origin`
(`scripts/admin-server.py:1330-1354`) und wird vom SSE-Handler als erste
Anweisung von `do_GET`/`do_POST`/`do_OPTIONS` aufgerufen. Der Viz-Logger
übergibt seine Loopback-Allowlist und den harten Bind-Host; der Admin-Server
übergibt `WILDCARD_HOSTS`.

**Tech Stack:** Python 3.9-kompatibel (`from __future__ import annotations`)
mit PyYAML-Ausnahme; stdlib `http.server`; pytest (bestehende
`unittest.TestCase`-Muster für Handler-Tests).

**Spec:** docs/specs/2026-12-06-viz-origin-guard-spec.md

## Global Constraints

- `scripts/lib/http_origin.py` beginnt mit `from __future__ import annotations`
  (py3.9-Matrixjob; `scripts/lib/consistency/python_compat.py:55-84`).
- `wildcard_hosts` ist **Keyword-Pflicht** ohne Default im Helper.
- Kein neuer Config-Key. `config/project-config.schema.json:2824-2836`
  (`viz.mcp`) bleibt `additionalProperties: false`.
- Bind bleibt hart `127.0.0.1`; keine `--host`-Option (Entscheidung 31 / #896).
- `rules/2-platform/agent-meta-admin-ui.md` wird **nicht** angefasst (der
  Zeilenanker `:75`/`:99` driftet bewusst; im PR-Body vermerken).
- Admin-Fehlertexte bleiben **wörtlich**, inklusive `{origin!r}` / `{host!r}`
  (`tests/test_admin_server.py:860-863`, `:2965`).
- Kein Rebaseline: die berührten Pfade stehen nicht in
  `tests/fixtures/ac01-baseline/hashes.json`.
- Kein `isolation: "worktree"`.

## File Structure

- **Create:** `scripts/lib/http_origin.py` — reine Origin/Host-Entscheidung;
  `OriginRejected(reason, detail)`, `check_origin_host(...)`.
- **Create:** `tests/test_http_origin.py` — Helper-Vertrag (AC-1272.1/2/6/7).
- **Create:** `tests/test_viz_logger_http_guard.py` — Handler-Verhalten
  (AC-1272.3/4/5/8/9).
- **Modify:** `scripts/viz-logger.py` — `_BIND_HOST`, `_ALLOWED_ORIGIN_HOSTS`,
  `_WILDCARD_HOSTS`, `_origin_guard()`, `_cors_origin()`, Guard-Aufrufe in
  `do_GET`/`do_POST`/`do_OPTIONS`, `run_http_server`-Bind + Startmeldung.
- **Modify:** `scripts/admin-server.py` — `AuthService.check_origin` delegiert;
  `WILDCARD_HOSTS` (`:212`) wird durchgereicht.
- **Modify:** `docs/api/admin-ui-reference.md` — Guard-Absatz + Zeilenanker
  `:268` auf die neue Bind-Zeile.
- **Modify:** `docs/howto/admin-ui-remote-access.md` — Guard-Absatz +
  Zeilenanker `:94`.

---

### Task 1: Helper-Vertrag als Test (fail)

**Files:** Create: `tests/test_http_origin.py`
**Interfaces:** Consumes: nichts (Modul existiert noch nicht).
Produces: `check_origin_host`, `OriginRejected` — Testfälle, die den Vertrag
festnageln: sechs Fälle für `origin`/`host` × Allowlist/Bind.

- [ ] Step 1: Testdatei schreiben mit `sys.path`-Setup `scripts/` und
  `from lib.http_origin import OriginRejected, check_origin_host`.
- [ ] Step 2: Sechs Fälle, die den Soll-Vertrag festlegen:
  (a) `origin="http://127.0.0.1:9090"`, `host="127.0.0.1:9090"` ⇒ kein Raise;
  (b) `origin="http://evil.example"` ⇒ `OriginRejected` mit
  `reason == "origin-not-allowed"` und `detail == "http://evil.example"`;
  (c) `origin=None` + `host="attacker.example"` ⇒ `reason == "host-not-allowed"`;
  (d) `origin=None` + `host="127.0.0.1:9090"` ⇒ kein Raise;
  (e) `origin=""` (leer, aber vorhanden) ⇒ Raise;
  (f) `origin="http://localhost:9090"` bei `allowed_hosts=("127.0.0.1","localhost")`
  ⇒ kein Raise.
- [ ] Step 3: Zusätzlich prüfen, dass `wildcard_hosts` ein Pflicht-Keyword ist:
  `with pytest.raises(TypeError): check_origin_host(origin=None, host="x:1",
  allowed_hosts=(), bind_host="127.0.0.1", bind_port=1)`.
- [ ] Step 4: `python3 -m pytest tests/test_http_origin.py -q` — muss
  `ModuleNotFoundError` liefern (fail).
- [ ] Step 5: Commit `test: pin origin/host decision contract (#1272)`.

### Task 2: Helper implementieren (pass)

**Files:** Create: `scripts/lib/http_origin.py`
**Interfaces:** Produces: `check_origin_host(*, origin, host, allowed_hosts,
bind_host, bind_port, wildcard_hosts) -> None`;
`OriginRejected(reason: str, detail: str)` mit `.reason`/`.detail`.
Consumes: stdlib `collections.abc.Sequence`; nichts aus `lib/`.

- [ ] Step 1: Modul-Docstring; `from __future__ import annotations` als
  **erste** Zeile nach dem Docstring.
- [ ] Step 2: `class OriginRejected(Exception)` mit explizitem
  `__init__(self, reason, detail)`, `super().__init__(f"{reason}: {detail}")`,
  `self.reason`, `self.detail`.
- [ ] Step 3: `check_origin_host` — Origin-Hosts = `allowed_hosts` +
  `[bind_host]` wenn `bind_host not in wildcard_hosts`; bei vorhandenem
  `origin` exakter Vergleich gegen `{f"http://{h}:{bind_port}"}`; danach
  immer `host` gegen `allowed_hosts` ∪ `{bind_host}`.
- [ ] Step 4: `python3 -m pytest tests/test_http_origin.py -q` — grün.
- [ ] Step 5: `python3 scripts/consistency-check.py --file scripts/lib/http_origin.py`
  bzw. `python3 -m pytest tests/test_yaml_loader_parity.py -q` (py3.9-Guard).
- [ ] Step 6: Commit `feat: extract origin/host decision into lib (#1272)`.

### Task 3: Admin-Server delegiert (Refactor, Parität beweisen)

**Files:** Modify: `scripts/admin-server.py`
**Interfaces:** Consumes: `check_origin_host`, `OriginRejected` (Task 2).
Produces: `AuthService.check_origin` — gleiche Signatur, gleicher
`SecurityError`-Vertrag, cryptography-frei.

- [ ] Step 1: `python3 -m pytest tests/test_admin_server.py -q` als Baseline
  — grün, Ausgabe notieren.
- [ ] Step 2: `AuthService.check_origin` (`:1305-1354`) ruft
  `check_origin_host(...)` mit `wildcard_hosts=WILDCARD_HOSTS`; `except
  OriginRejected as exc:` wählt anhand `exc.reason` den **wörtlichen**
  bestehenden Text und setzt `{exc.detail!r}` ein.
- [ ] Step 3: Die lokale `allowed_origins = {...}`-Arithmetik (`:1337`) und
  `allowed_host_values` (`:1345-1347`) entfallen.
- [ ] Step 4: `python3 -m pytest tests/test_admin_server.py -q` — identisch
  grün.
- [ ] Step 5: `grep -n "allowed_origins = {" scripts/admin-server.py` ⇒ 0 Treffer.
- [ ] Step 6: Commit `refactor: delegate admin origin check to lib (#1272)`.

### Task 4: Handler-Guard als Test (fail)

**Files:** Create: `tests/test_viz_logger_http_guard.py`
**Interfaces:** Consumes: `_MCPSSERequestHandler` (Modul-Import via
`importlib` auf `scripts/viz-logger.py`, weil der Dateiname einen Bindestrich
hat). Produces: neun Handler-Fälle.

- [ ] Step 1: Helper `_handler(headers: dict, port: int = 9090)` baut einen
  Handler über `object.__new__(_MCPSSERequestHandler)` mit gestubbten
  `headers`, `wfile = io.BytesIO()`, `server.server_port`, `path`, `rfile`.
- [ ] Step 2: Fälle für AC-1272.3/4/5/6/7/8: SSE-403 bei fremdem Origin,
  POST-403, erlaubter Origin ⇒ 200 + CORS = Origin, ohne Origin + guter Host
  ⇒ 200, ohne Origin + fremder Host ⇒ 403, `Origin: null` ⇒ 403,
  OPTIONS erlaubt ⇒ 200, OPTIONS fremd ⇒ 403.
- [ ] Step 3: AC-1272.3 präzise: nach 403 enthält `wfile.getvalue()` **kein**
  `b"text/event-stream"` und **kein** `b"event: endpoint"`; `_sse_sessions`
  ist leer.
- [ ] Step 4: `python3 -m pytest tests/test_viz_logger_http_guard.py -q` — rot
  (`AttributeError`/falscher Status).
- [ ] Step 5: Commit `test: pin viz-logger SSE origin guard (#1272)`.

### Task 5: Guard im Viz-Logger implementieren (pass)

**Files:** Modify: `scripts/viz-logger.py`
**Interfaces:** Consumes: `check_origin_host`, `OriginRejected` (Task 2).
Produces: `_BIND_HOST`, `_ALLOWED_ORIGIN_HOSTS`, `_WILDCARD_HOSTS`,
`_origin_guard()`, `_cors_origin()`.

- [ ] Step 1: Konstanten `_BIND_HOST = "127.0.0.1"`,
  `_ALLOWED_ORIGIN_HOSTS = ("127.0.0.1", "localhost")`,
  `_WILDCARD_HOSTS = ("0.0.0.0", "::", "")` mit Kommentar „mirror of
  `admin-server.WILDCARD_HOSTS` (#588)".
- [ ] Step 2: `_origin_guard(self) -> bool` ruft `check_origin_host` mit
  `self.server.server_port`; bei `OriginRejected` `send_response(403)` +
  `Content-Type: text/plain` + `end_headers()` + kurzer Body, **ohne**
  CORS-Header, dann `return False`.
- [ ] Step 3: `_cors_origin(self) -> str | None` — gibt den Origin zurück, wenn
  `check_origin_host` ihn akzeptiert, sonst `None`.
- [ ] Step 4: `do_GET` (`:468`), `do_POST` (`:474`), `do_OPTIONS` (`:480`)
  rufen den Guard als erste Anweisung; die drei `"*"`-Setzungen (`:482`,
  `:500`, `:546`) werden zu `_cors_origin()`, und der Header wird nur gesetzt,
  wenn der Wert nicht `None` ist.
- [ ] Step 5: `run_http_server` (`:578`) bindet auf `_BIND_HOST`; die
  Startmeldung (`:581`) nutzt `_BIND_HOST`.
- [ ] Step 6: `python3 -m pytest tests/test_viz_logger_http_guard.py
  tests/test_viz_logger_mcp_stdio.py -q` — grün.
- [ ] Step 7: Commit `fix: reject foreign origin/host on viz-logger SSE (#1272)`.

### Task 6: Bind/Guard-Kopplung pinnen

**Files:** Modify: `tests/test_viz_logger_http_guard.py`
**Interfaces:** Consumes: `_BIND_HOST`, `_ALLOWED_ORIGIN_HOSTS` (Task 5).
Produces: AC-1272.9-Beweis.

- [ ] Step 1: Test setzt `viz_logger._BIND_HOST = "10.0.0.5"` per
  `monkeypatch.setattr` und prüft, dass `Origin: http://10.0.0.5:9090`
  akzeptiert wird, **ohne** dass `_ALLOWED_ORIGIN_HOSTS` wächst.
- [ ] Step 2: Test prüft, dass `run_http_server` dieselbe Konstante nutzt
  (Quelltext-Assertion `"_BIND_HOST" in socket-Argument` bzw. Aufruf mit
  gestubbtem `ThreadingHTTPServer`).
- [ ] Step 3: `python3 -m pytest tests/test_viz_logger_http_guard.py -q` — grün.
- [ ] Step 4: Commit `test: pin bind/host coupling for viz-logger (#1272)`.

### Task 7: Doku und PR-Abschluss

**Files:** Modify: `docs/api/admin-ui-reference.md`,
`docs/howto/admin-ui-remote-access.md`.
**Interfaces:** Consumes: nichts. Produces: dokumentierter Guard + korrekte
Zeilenanker.

- [ ] Step 1: `docs/api/admin-ui-reference.md:264-269` — Absatz „the MCP SSE
  endpoint rejects foreign `Origin`/`Host` with 403; CORS is echoed only for
  loopback origins"; Zeilenanker `:268` auf die neue Bind-Zeile in
  `scripts/viz-logger.py` ziehen.
- [ ] Step 2: `docs/howto/admin-ui-remote-access.md:82-95` — gleicher Absatz;
  Anker `:94` nachziehen.
- [ ] Step 3: `python3 scripts/sync.py --check` ⇒ Exit 0;
  `python3 scripts/sync.py --validate` ⇒ Exit 0.
- [ ] Step 4: `python3 -m pytest tests/test_admin_server.py
  tests/test_viz_logger_http_guard.py tests/test_http_origin.py
  tests/test_viz_logger_mcp_stdio.py tests/test_ac01_render_identity.py -q`
  ⇒ grün (letzteres beweist: kein Rebaseline nötig).
- [ ] Step 5: Commit `docs: document viz-logger origin guard (#1272)`; PR-Body
  mit `Closes #1272`, Deviation-Hinweis auf den verbleibenden
  `rules/2-platform/agent-meta-admin-ui.md`-Zeilenanker.

## Self-Review

- **AC-Abdeckung:** AC-1272.1 → Task 1+2; .2 → Task 3; .3/.4/.5/.6/.7/.8 →
  Task 4+5; .9 → Task 6; .10 → Task 3 (keine Pin-Datei berührt; Task 7 Step 4
  beweist es); .11 → Task 7; .12 → Task 5 Step 6.
- **Jeder Task hat einen Test** (Task 2/3/5/6/7 messen gegen die in Task 1/4
  geschriebenen Tests bzw. die Bestandssuite).
- **Traceability:** `SPEC-viz-origin-guard-2026-12-06` ↔ Tasks 1-7 ↔ ACs oben.
- **Kein Placeholder:** alle Pfade, Symbole und Commit-Messages benannt.

## Trace-Anker

spec-id: SPEC-viz-origin-guard-2026-12-06
