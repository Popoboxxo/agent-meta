# Spike: Request-lose Validierung für den Fleet-Write-Pfad (F2-S1)

- **Datum:** 2026-11-30
- **Plan:** `docs/plans/2026-10-23-fleet-server-f2-plan.md`, Task 1 (F2-S1)
- **Branch:** `feat/fleet-server-f2` (F1 gemergt)
- **Zweck:** Entscheiden, ob die Admin-Server-Validierung (F2-B4/B6) ohne Request-Zustand
  (`headers`, `rfile`, `path`, `client_address`) aufrufbar ist, und die F1-Einhängepunkte
  für F2-A2, F2-B2 und F2-C1 mit Zeilennummern inventarisieren.

## Experiment

Vorbedingung (Step 1) erfüllt: `scripts/fleet-server.py`, `scripts/lib/fleet_client.py`,
`scripts/lib/fleet_protocol.py`, `scripts/lib/redaction.py`, `docs/ui/fleet-ui.html`
sind vorhanden.

Wegwerf-Skript `.tmp/f2-spike/requestless_validate.py` (gitignored, nicht committet),
unverändert aus Plan Step 2, ausgeführt aus dem Repo-Root:

```python
import importlib.util, sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "scripts"))
spec = importlib.util.spec_from_file_location("admin_server", root / "scripts" / "admin-server.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["admin_server"] = mod
spec.loader.exec_module(mod)
H = mod.AdminRequestHandler
H.root = root
H.config_manager = mod.ConfigManager(root, mod.detect_mode(root))
h = H.__new__(H)
assert not hasattr(h, "headers") and not hasattr(h, "rfile")
existing = H.config_manager.read("project")
h._assert_project_update_writable(dict(existing), existing)
print("OK assert_project_update_writable")
try:
    h._validate_project_provider_options({"NoSuchProvider": {"surface-version": "v1"}})
except ValueError as exc:
    print("OK provider_options (ValueError is request-less):", exc)
else:
    print("OK provider_options")
for section in ("context-profile", "provider-overrides"):
    h._guard_context_profile_write(section, existing.get(section))
print("OK guard_context_profile_write (existing values)")
try:
    h._guard_context_profile_write("context-profile", "huge")
except ValueError as exc:
    assert "context-profile.invalid" in str(exc)
    print("OK invalid context-profile rejected")
else:
    raise SystemExit("FAIL: no ValueError for context-profile=huge")
try:
    h._assert_project_sections_writable({"max-parallel-agents"})
except ValueError as exc:
    assert "section not allowed: max-parallel-agents" in str(exc)
    print("OK deletion check rejects max-parallel-agents")
else:
    raise SystemExit("FAIL: max-parallel-agents unexpectedly writable")
print("agent_meta_root:", h._agent_meta_root())
print("VERDICT REQUESTLESS_OK")
```

Reale Ausgabe (`python3 .tmp/f2-spike/requestless_validate.py`, Repo-Root, Exit 0):

```
OK assert_project_update_writable
OK provider_options
OK guard_context_profile_write (existing values)
OK invalid context-profile rejected
OK deletion check rejects max-parallel-agents
agent_meta_root: /home/hermes/repos/agent-meta
VERDICT REQUESTLESS_OK
```

Das Objekt wurde per `H.__new__(H)` ohne `BaseHTTPRequestHandler.__init__` erzeugt; die
Assertion `not hasattr(h, "headers") and not hasattr(h, "rfile")` griff, d. h. es gab
während des gesamten Laufs keinen Request-Zustand. Kein `AttributeError`/`KeyError` auf
`headers`, `rfile`, `path` oder `client_address`; `_agent_meta_root()` liefert den
Repo-Root, die Validatoren werfen ausschließlich `ValueError` mit den erwarteten Codes.

## Ergebnis

Verdikt: REQUESTLESS_OK

## F1-Symbole

| Datei | Symbol | Zeile | Zweck in F2 |
|---|---|---|---|
| `scripts/fleet-server.py` | `_command` — Write-Rejection `if command_type not in fleet_protocol.READ_COMMANDS` | 697–703 (Gate: 700–703) | Einhängepunkt F2-A2: Write-Gate-Kette (Token, Nonce, Allowlist) vor `enqueue` |
| `scripts/fleet-server.py` | `_api` — Dispatch `POST /api/instances/<id>/commands` | 687–689 (Handler `_command`: 697) | Route bleibt; gesamte Gate-Logik liegt im Handler |
| `scripts/fleet-server.py` | `_command` — Instanzzeile + Liveness-Check | 707–709 | Liveness-Gate (`offline`/`never` → 409 `instance_offline`) vor dem Write |
| `scripts/fleet-server.py` | `_await` — 20 s Warten; `DASHBOARD_WAIT = 20.0` | 719–730; Konstante 60 | F2-A2 nutzt dieselbe Warte-/Antwortlogik für Write-Kommandos |
| `scripts/fleet-server.py` | Statusabbildung: `TERMINAL_STATES`, `ACK_TRANSITIONS`, `ERROR_STATUS`, Antwort `202`/`200` | 63, 64, 71–75, 716–717 | Status-Mapping der Kommandozustände; `202` nur bei `accepted` |
| `scripts/fleet-server.py` | `CommandBroker.enqueue` / `ack` / `state` | 442 / 487 / 516 | Write-Kommando einreihen, Ack verbuchen, Zustand für die Warteschleife lesen |
| `scripts/fleet-server.py` | `AuditLog.append`-Muster: `command_enqueued` | 711–713 | Vorbild für `confirm_issued`/`write_gate_denied` (gleiche Kwargs: `outcome`, `instance_id`, `command_id`, `command`, `actor`, `detail`) |
| `scripts/fleet-server.py` | `AuditLog.append`-Muster: `command_ack` / `command_rejected` | 510–513 | Ack-Pfad serverseitig; Write-Acks laufen durch dieselbe Stelle |
| `scripts/fleet-server.py` | `Registry.liveness` / `Registry.instances_view` | 346–355 / 357–374 | Liveness-Ableitung (`online`/`stale`/`offline`/`never`) aus `last_heartbeat` |
| `scripts/fleet-server.py` | `_instance_row` | 757–761 | Zeilenzugriff über `instances_view()`; unbekannte Instanz → `unknown_route`/404 |
| `scripts/fleet-server.py` | `_HttpError` | 563–568 | Trägt `code` + beliebigen `status` — 401/403/428 ohne Whitelist möglich |
| `scripts/fleet-server.py` | `_reply` / `_error` | 782–804 / 806–808 | `WWW-Authenticate: Bearer` wird **nur** bei Status 401 gesetzt |
| `scripts/fleet-server.py` | `--write-token-file` in `build_parser()` | 1219 | Existiert bereits (`default=None`, **ohne** `type=Path`); `cmd_serve` liest `args.write_token_file` nicht |
| `scripts/fleet-server.py` | Kein Nonce-/Header-Zugriff für Writes | — (0 Treffer für `X-Fleet`, `nonce`, `Nonce`, `write_token` außer CLI/Datei-Helfer) | F2-A1/A2 müssen `X-Fleet-Write-Token`, `X-Fleet-Nonce` und `X-Fleet-Confirm` neu einführen |
| `scripts/lib/fleet_client.py` | `WriteHandler` (Typalias) | 55 | Signatur `Callable[[Mapping[str, Any]], Mapping[str, Any]]` — Injektionsvertrag F2-B3 |
| `scripts/lib/fleet_client.py` | `FleetClient.__init__` — `write_handlers` | 217–230 (Param 219, Feld 223) | Aufnahme der Handler; Feld ist in F1 ungenutzt |
| `scripts/lib/fleet_client.py` | `start` / `stop` | 231–247 / 248–256 | Thread-Lebenszyklus; F2-B2 hängt den Write-Worker hier ein |
| `scripts/lib/fleet_client.py` | `_poll_loop` | 375–394 | Poll-Schleife; Ack-Versand in Zeile 385 |
| `scripts/lib/fleet_client.py` | `_post_ack(self, command_id: str, body: Mapping[str, Any]) -> None` | 395–399 | Ack-Hook; ruft `POST /v1/ack` mit `dict(body, command_id=command_id)`, schluckt `_Halt`/`_Retry` |
| `scripts/lib/fleet_client.py` | `handle_command` | 440–454 | Read-Dispatch; liefert `fleet-ack-v1`-Body, wirft nie |
| `scripts/lib/fleet_client.py` | `_ack(command_id, status, *, result=None, error=None)` | 552–558 | Ack-Body-Builder; `error` gewinnt über `result` |
| `scripts/lib/fleet_client.py` | `_handle_get_config` | 471–483 | Berechnet `sha256` (Zeile 476) und redigierte Config |
| `scripts/lib/fleet_client.py` | `config_file_sha256` | 485–487 | `hashlib.sha256(Path(path).read_bytes()).hexdigest()` — Basis für `precondition_failed` in F2-B6 |
| `scripts/lib/fleet_client.py` | `_config` | 569–573 | Frischer `project.yaml`-Load pro Aufruf (`load_config`); Helper für `allow-remote-write`-Re-Check |
| `scripts/lib/fleet_client.py` | `_allow_remote_write` (Feld) | 230 / 413 / 437 | Wird bei jedem Heartbeat aus der Config neu gelesen |
| `scripts/lib/fleet_client.py` | `FLEET_WRITE_GATE` | fehlt (0 Treffer) | Muss in F2-B1 neu angelegt werden |
| `scripts/lib/fleet_protocol.py` | `READ_COMMANDS` / `WRITE_COMMANDS` | 35 / 36 | `{"get-logs","get-config"}` / `{"trigger-sync","put-config"}` |
| `scripts/lib/fleet_protocol.py` | `resolve_secret(env_var: str, token_file: Path | None) -> str | None` | 96–133 | Akzeptiert `env_var=""`; fd-basierte Modusprüfung (`os.fstat`, `insecure_token_file`) |
| `scripts/lib/fleet_protocol.py` | `AUDIT_EVENTS` | 264–269 | Enthält `write_gate_denied`, `confirm_issued`, `confirm_used`, `command_rejected`, `command_ack` |
| `scripts/lib/fleet_protocol.py` | `AuditLog.append` | 286–298 | Validiert Ereignisnamen **nicht**; schreibt beliebige Strings, nie werfend |
| `scripts/admin-server.py` | `ConfigManager.write(key, data, *, allow_lossy=False)` | 1535 | Persistenz für `put-config`; `allow_lossy` steuert den Roundtrip-Guard |
| `scripts/admin-server.py` | `AdminRequestHandler._service_context` | 4113–4116 | `ServiceContext(self.__class__, self)` — nur Klassenattribute |
| `scripts/admin-server.py` | `_route_put_config` | 4690–4760 | Vorbild für den `put-config`-Handler: Body, `ALLOW_LOSSY_KEY`, Merge, Guards |
| `scripts/admin-server.py` | `_assert_project_update_writable(updates, existing)` | 6234 | Request-los bestätigt |
| `scripts/admin-server.py` | `_assert_project_sections_writable(sections)` | 6218 | Request-los bestätigt (Löschsperre) |
| `scripts/admin-server.py` | `_validate_project_provider_options(provider_options)` | 5813 | Request-los bestätigt |
| `scripts/admin-server.py` | `_guard_context_profile_write(section, data)` | 6619 | Request-los bestätigt, inkl. `context-profile.invalid` |
| `scripts/admin-server.py` | `_guard_commit_write` / `_guard_test_environments_config` | 6296 / 6655 | Weitere PUT-Guards, im Spike nicht separat ausgeführt |
| `scripts/admin-server.py` | `_guard_model_block_write` | 6570 | Guard für `role-defaults`-Pfad, für F2 nicht benötigt |
| `scripts/admin-server.py` | `_agent_meta_root` / `_ensure_lib_on_path` / `_load_providers_registry` | 6072 / 6727 / 5798 | Alle request-los nutzbar |
| `scripts/admin-server.py` | `_maybe_create_fleet_client(root)` | 7133–7149 | Injektionspunkt F2-B3: `FleetClient(root, settings, env_token=..., write_handlers=...)` |
| `scripts/admin-server.py` | `AdminServer.start` — `self.fleet_client.start()` | 7230 / 7279–7281 | Aktivierungsstelle des Clients beim Serverstart |
| `docs/ui/fleet-ui.html` | `displaySafe(value, allowNewline)` | 280–292 | Einziger Escaping-Pfad für Text im DOM; neue Felder müssen hier durch |
| `docs/ui/fleet-ui.html` | `make` / `document.createElement` | 294–303 / 463–465 | DOM-Aufbau für neuen Sync-Button / Config-Dialog |
| `docs/ui/fleet-ui.html` | `fetch(path, init)` in `apiRequest` | 348–367 (fetch: 354) | Einziger HTTP-Pfad; Write-Header (`X-Fleet-*`) hier ergänzen |
| `docs/ui/fleet-ui.html` | `sessionStorage` (`TOKEN_KEY`) | 242, 322, 330, 338 | Ablage des Admin-Tokens; Write-Token/Nonce-State gehört daneben |
| `docs/ui/fleet-ui.html` | `postCommand` / `waitForCommand` / `renderCommandResult` | 634 / 611 / 643 | Kommando senden, 20-s-Polling, Ergebnisdarstellung — Basis für `trigger-sync` |
| `docs/ui/fleet-ui.html` | `loadLogs` / `loadConfig` / `saveToken` | 663 / 704 / 743 | Muster für neue Panels (Config-Edit-Dialog F2-C2) |
| `docs/ui/fleet-ui.html` | `nodes` (Element-Referenzen) | 250–278 | Anker für neue Inputs/Buttons |

### Notizen (Fakten für Folgetasks)

1. **Client-Ack-Hook:** Signatur exakt
   `def _post_ack(self, command_id: str, body: Mapping[str, Any]) -> None`
   (`scripts/lib/fleet_client.py:395`). Der Poll-Thread sendet das Ack von
   `handle_command` in **Zeile 385**:
   `self._post_ack(str(command.get("command_id", "")), self.handle_command(command))`.
   Der Rückgabewert von `handle_command` ist damit das einzige Ack-Objekt; ein
   `_ack_posted`-Hook (F2-B2) muss entweder den Rückgabewert vor dem Aufruf abfangen
   oder `_post_ack` selbst erweitern.
2. **401-Header / Status-Codes:** `_error()` setzt `WWW-Authenticate: Bearer`
   ausschließlich bei Status 401 (`scripts/fleet-server.py:806–808`); 403/428 erhalten
   keinen Challenge-Header. `_HttpError(code, message, status)` (`563–568`) prüft den
   Status nicht, und `_reply` reicht ihn direkt an `send_response` weiter — 401, 403 und
   428 sind ohne Änderung an der Fehlerklasse möglich. `ERROR_STATUS` wird nur im
   generischen Handler-Pfad (Zeile 610) benutzt; neue Codes brauchen dort keinen Eintrag,
   solange sie explizit mit Status geworfen werden.
3. **`resolve_secret("")`:** akzeptiert den leeren `env_var`-Namen. `os.environ.get("")`
   liefert immer `""` (ein leerer Name ist per `os.environ[""] = ...` nicht setzbar,
   `OSError: [Errno 22]`), daher greift direkt der Datei-Pfad. Dynamisch geprüft:
   `resolve_secret("", <0600-Datei>)` → Inhalt, `resolve_secret("", None)` → `None`.
   Die in Plan F2-A1 Step 3 vorgesehene lokale fd-Kapselung ist **nicht nötig**.
4. **`AuditLog.append` validiert Ereignisnamen nicht** (Zeile 286–298: reines
   JSONL-Schreiben, `redact_text(detail)[:200]`, nie werfend). `AUDIT_EVENTS` (Zeile 264)
   existiert, wird aber nirgends in `scripts/` oder `tests/` referenziert. Alle fünf
   IC-9-Namen (`write_gate_denied`, `confirm_issued`, `confirm_used`, `command_rejected`,
   `command_ack`) sind in `AUDIT_EVENTS` enthalten **und** lassen sich schreiben;
   zusätzlich wurde ein unbekannter Name (`totally_unknown_event`) ohne Fehler persistiert.

### Abweichungen von Planannahmen

- `serve --write-token-file` ist in `build_parser()` nur mit `default=None` deklariert
  (Zeile 1219), nicht mit `type=Path` wie in F2-A1 Step 3 gefordert.
- `_instance_row` wirft bei unbekannter Instanz `unknown_route` (404), nicht
  `unknown_instance`; `ERROR_STATUS` mappt `unknown_instance` ebenfalls auf 404, der
  Wire-Code unterscheidet sich aber.
- `_maybe_create_fleet_client` ruft `FleetClient(root, settings, env_token=...)` ohne
  `write_handlers`; der Parameter existiert bereits (Zeile 219), die Injektion fehlt (F2-B3).
- F2-A1 Step 3 sieht eine lokale fd-Leselogik als Fallback vor, falls `resolve_secret("")`
  scheitert — dieser Fallback ist nach Befund 3 nicht erforderlich.
