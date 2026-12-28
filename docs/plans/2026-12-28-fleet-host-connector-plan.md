# Umsetzungsplan — Fleet Host-Connector / Multi-Host Hub (v1.0)

Datum: 2026-12-28 · Basis: Entscheidungsstand `fleet-host-connector-brainstorm-v0.3.md` (v0.1/v0.2 = Historie).
Status: Arbeits-/Umsetzungsplan zur gemeinsamen Review; noch kein gemergter Code, kein öffentliches Issue gepostet.
Öffentlich-tauglich: keine internen Hosts/Domains/IPs; `<QS-HOST>` (Linux-Pilot), `<WIN-HOST>` (Windows-Pilot).

## 0. Ziel & Definition of Done

**Ziel:** Ein zentraler **Fleet Hub** (Fleet Server + Konsole/API) verwaltet über **Host-Connectoren** (ein outbound Container je Host) viele Repos über mehrere Hosts hinweg: Inventar/Status/Health, On-demand-Logs, repo-scoped Config-Write/Merge und lokale Sync-Anstöße — **ohne** zentralen `sync.py`-Ersatz und ohne die PIN-/Submodul-Garantie zu brechen.

**DoD (Mindestumfang Phase 0–2):**
- Linux-Connector (Container) auf `<QS-HOST>` registriert sich outbound beim Hub; explizite Repo-Liste; `host_id`/`repo_id`, `owner`/`org`, `write`-Flag im Inventar.
- Hub zeigt Hosts/Repos/Status/Health; Logs/Config on-demand per `get-logs`/`get-config` (lesend, lokal gepuffert).
- Config-Write/Merge ins Zielrepo mit Backup/Schema/Lock über die bestehende Write-Gate-/Nonce-/Audit-/Revoke-Kette; lokaler `trigger-sync` `validate`/`run`; Ergebnis/Log zurück.
- Ausführung nutzt das **gepinnte** `.agent-meta/scripts/sync.py` des Zielrepos; keine zentrale Framework-Version für alle Repos.
- Einzelrepo-/Sidecar-Modus unverändert lauffähig; bestehende Fleet-/OIDC-/Container-Härtung erhalten.
- Tests: Unit (isoliert, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`), Live-Smoke (Loopback), Multi-Provider-/Pipeline-Matrix, QA-Harness; keine offenen P0/P1.

## 1. Annahmen & Leitentscheidungen (aus v0.3)

- **Topologie:** Hub-and-Spoke, multi-host; Connector **outbound** (keine eingehenden Host-Ports); zentraler Hub hinter TLS/Reverse-Proxy, Menschen per OIDC, Connectoren per Token/mTLS.
- **Packaging:** ein Connector-Image/Compose überall (Linux nativ, Windows/Mac Docker Desktop/WSL2); Pilot `<QS-HOST>` zuerst, danach `<WIN-HOST>`.
- **IDs:** server-vergeben `host_id` (`hst_…`) + `repo_id`/logische `inst_…`; Metadaten git-remote, Repo-Root, PIN/VERSION, `project.name`, `owner`/`org`.
- **Isolation (K1):** Fremd-/Kunden-Repos wie eigene, nur `owner`/`org`-Flag (Filter für Audit/Logs/Commands/Tokens/Revoke); starke Grenze optional später.
- **Config-Weg (Git):** direkter gesicherter Write/Merge mit Backup über Fleet-Gates; kein autonomer git-Push auf default.
- **Schreibfreigabe (C):** `validate` immer; Config-Push + Sync `run` über Write-Token + `allow_remote_write` + Liveness + einmaliger repo+args-gebundener Nonce + Audit + granulare Revoke/Rotation.
- **Logs (K3):** on-demand/Tail + lokaler Ringpuffer; keine Pflicht-Zentralspeicherung.
- **Pixel-Büro (K4):** Phase 4, nur Fleet-/Agent-meta-Telemetrie (Hosts, Repos, Agenten, Health), rein lesend.
- **Pinning:** Connector ist Orchestrator/Dispatcher; Ausführung lokal mit Repo-Pin.

## 2. Architekturbausteine (Ziel)

1. **Hub (Fleet Server, erweitert):** bestehende Instanz-Routen + Admin-API; neu/erweitert: Host-Connector-Registrierung/Heartbeat (multi-repo), repo-scoped Commands/Logs/Config, `owner`/`org`-Filter, UI (Fleet-UI erweitert).
2. **Host-Connector (neu):** kleines, gehärtetes Container-Image; Config: Hub-URL/TLS, Host-Credential (Token-Datei 0600 / mTLS), explizite `repos:`-Liste; Aufgaben: outbound Enroll/Heartbeat/Poll/Ack, repo-lokales Locking, Log-Ringpuffer, `get-logs`/`get-config`, `put-config` (Backup/Merge/Schema), `trigger-sync` (validate/run) mit gepinntem `sync.py`, Ergebnis-/Log-Rückgabe.
3. **Repo-Kontext-Ausführung:** Connector ruft im Zielrepo `.agent-meta/scripts/sync.py` (Submodul-Pin) mit bestehenden Guards (`repo-containment`, Provider-Isolation, tmp-sink-Regeln) und Repo-Lock auf; nie eine zentrale sync.py-Version über fremde Pins.
4. **Konsole/UI:** Fleet-UI als operative Konsole (Hosts/Repos/Status/Health, Log-Tail on-demand, Config-/Sync-Aktionen mit Gate-Feedback, Audit); später Pixel-Büro (Phase 4).
5. **Identität/Sicherheit:** `host_id`/`repo_id`, Host-Token/mTLS, repo-scoped Claims, Audit (`host, repo, actor, command, nonce`), Revoke/Rotation; Container gehärtet (read_only, tmpfs, no-new-privileges, cap_drop, non-root, kein `docker.sock`, explizite Bind-Mounts).

## 3. Arbeitspakete

> Dateipfade sind Vorschläge (final im Spec/ADR zu fixieren); bestehende Fleet-Dateien sind bekannt: `scripts/fleet-server.py`, `scripts/lib/fleet_client.py`, `fleet_protocol.py`, `fleet_auth.py`, `docker-compose.fleet.yml`, `deploy/fleet/fleet.yaml.example`, `docs/api/fleet-api-reference.md`, `docs/howto/fleet-server.md`, `docs/ui/fleet-ui.html`, `tests/test_fleet_*.py`.

### WP0 — Connector-Skeleton + Mux (Phase 0, Linux-Pilot)
- **Ziel:** ein Host-Connector-Container registriert sich outbound beim Hub und bündelt bestehende pro Repo Fleet-Clients/Credentials + explizite Repo-Liste.
- **Dateien:** neu `scripts/fleet-connector.py` (+ `scripts/lib/fleet_connector/…`), `docker-compose.connector.yml`, `deploy/connector/connector.yaml.example`, Tests `tests/test_fleet_connector.py`, Doku `docs/howto/fleet-connector.md`.
- **Aufgaben:** Config-Schema/Loader (Token 0600, hub-URL/TLS, `repos[]`), Outbound-Enroll/Heartbeat/Poll/Ack, Mux der logischen Repo-Instanzen, Telemetrie-Sammeln (PIN/VERSION, `last_sync`, validate-rc, Health), `host_id`/`repo_id`/`owner`-Inventar, bestehende lesende Kommandos (`get-config`, `get-logs`).
- **Akzeptanz:** Container startet non-root/read_only; registriert nur explizit gelistete Repos; Enroll/Heartbeat sichtbar im Hub; Einzelrepo-Modus unberührt; Live-Smoke Loopback grün.

### WP1 — Hub-Erweiterung: Multi-Host-Inventar, IDs, Auth (Phase 1)
- **Ziel:** Hub kann Host-Connectoren + mehrere Repos je Host führen, eindeutig identifizieren und sicher authentifizieren.
- **Dateien:** `scripts/fleet-server.py`, `scripts/lib/fleet_protocol.py`, `fleet_auth.py`, `docs/api/fleet-api-reference.md`, Tests `tests/test_fleet_host_connector*.py`, `tests/test_fleet_oidc_*.py`.
- **Aufgaben:** `kind: host-connector` (oder Mux-Instanzen) im Datenmodell; `host_id`/`repo_id` server-vergeben; Host-Heartbeat mit `repos[]`-Status; TLS/OIDC (Mensch) + Host-Token/mTLS (Connector) getrennt; `owner`/`org`-Filter in API/Audit; Revoke/Rotation je Repo und je Host; `name_mismatch` als Flag.
- **Akzeptanz:** zwei Hosts mit gleichnamigen Repos (`agent-meta` auf `<QS-HOST>` und `<WIN-HOST>`) kollidieren nicht; Revoke eines Repos sperrt nur dieses; OIDC-Fail-Closed + Nicht-Loopback-TLS erzwungen; Audit bindet `host_id`+`repo_id`+Nonce.

### WP2 — On-demand-Logs & Config-Abruf + Fleet-UI (Phase 1)
- **Ziel:** Hub-UI/API ruft Logs/Config beim Connector ab (pull), lokaler Ringpuffer, keine zentrale Speicherpflicht.
- **Dateien:** `docs/ui/fleet-ui.html`, `scripts/fleet-server.py` (API), Connector-Log-Puffer, Tests.
- **Aufgaben:** `get-logs`/`get-config` über Poll/Ack (lesend, kein Write-Token), Ringpuffer-Größe konfigurierbar, UI-Ansicht Host→Repo→Status/Health/Log-Tail; Optional: zentrale Ablage später (nicht Phase-1-DoD).
- **Akzeptanz:** Log-Abruf funktioniert für mehrere Repos/Hosts ohne Write-Token; UI zeigt konsistente Zustände; kein zentraler Log-Speicherzwang; Timeouts/Fehler sauber gemeldet.

### WP3 — Repo-scoped Aktionen: Config-Write/Merge + Sync-Anstoß (Phase 2)
- **Ziel:** zentrale Config-Änderungen ins eindeutig identifizierte Zielrepo schreiben (gesichert) und lokalen Sync anstoßen.
- **Dateien:** Connector-Aktionshandler, `scripts/lib/fleet_protocol.py` (Command-Args/Nonce-Bindung), Tests `tests/test_fleet_write*.py`, `tests/test_fleet_connector_actions.py`.
- **Aufgaben:** `put-config` mit Backup (.bak), Merge statt Blind-Overwrite, Schema-Validierung, Repo-Lock; Write-Kette unverändert (Write-Token, `allow_remote_write`, Liveness, Nonce gebunden an Host+Repo+Typ+Args, Audit, Revoke); `trigger-sync` `validate`/`run` mit **gepinntem** `.agent-meta/scripts/sync.py`, Ergebnis/Log zurück; `owner`/`org`-Filter; kein autonomer git-Commit/Push auf default.
- **Akzeptanz:** Config-Änderung erzeugt Backup + validierte Datei im Zielrepo; Nonce einmalig/args-gebunden (Replay scheitert); `validate` immer, `run` nur mit Gates; paralleler Sync wird per Lock verhindert; falsches Repo/Args → `invalid_args`/Ack-Rejection; Audit vollständig.

### WP4 — Nativer Host-Connector-Scope & Betrieb (Phase 3)
- **Ziel:** Protokoll-/Server-Erweiterung für einen echten Host-Connector (ein Host-Credential, repo-scoped Claims), mTLS, Batch, Robustheit.
- **Dateien:** `scripts/lib/fleet_protocol.py`, `fleet_auth.py`, `fleet-server.py`, Spec/ADR-Update, Tests.
- **Aufgaben:** repo-scoped Claims/Tokens, Multi-Repo-Heartbeat/-Commands, Batch-Management, mTLS/Device-Attestation-Option, Connector-Update/Rollout-Konzept, zentrale Log-Ablage optional, Windows-Container-Pilot-Checkliste.
- **Akzeptanz:** ein Host-Token mit minimalen repo-scoped Rechten; Batch-Aktionen mit Einzel-Audit; mTLS-Enrollment; Upgrade/Rollback des Connectors ohne Repo-Eingriff.

### WP5 — Windows-/Mac-Pilot (Docker Desktop)
- **Ziel:** gleiche Codebasis auf `<WIN-HOST>` via Docker Desktop/WSL2.
- **Aufgaben:** Bind-Mount-Pfade/`repos[]` unter Windows, UID/GID/Dateieigentum, Git-Locks, CRLF/Path-Handling, Token-Datei-Berechtigungen (0600-Äquivalent), Pilot-Report.
- **Akzeptanz:** Connector erreicht Hub outbound; Inventar/Log-Pull/`validate` funktionieren; Config-Write mit Backup unter Windows getestet; bekannte Windows-Grenzen dokumentiert.

### WP6 — Pixel-Büro-Live-Visualisierung (Phase 4)
- **Ziel:** Live-UI „Agenten als Pixel-Figuren" aus Fleet-Telemetrie (nur Fleet-/Agent-meta-Instanzen: Hosts, Repos, Agenten, Health).
- **Aufgaben:** Lese-API/Live-Feed (SSE/Events) vom Hub, Avatar↔Host/Repo/Instanz-Mapping, Zustände (Heartbeat, Phase/Command, Health, `last_sync`), rein lesend; Klick-Aktionen später über bestehende gesicherte Gates.
- **Akzeptanz:** UI rein lesend, keine neuen Schreibrechte; Live-Zustand spiegelt Fleet-Telemetrie; keine QA-/Langfuse-/Systemquellen (K4).

## 4. Test- & Qualitätsstrategie

- **Unit/Integration:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` gegen die pytest-socket-Falle; bestehende Fleet-Suiten (`tests/test_fleet_*.py`) + neue Connector-/Host-Scope-Tests; Contract-Tests für Nonce-/Args-Bindung, Revoke/Rotation, OIDC-Fail-Closed.
- **Live-Smoke:** Loopback-Server mit Token-Dateien (0600), Enroll→Heartbeat→Poll→Ack, Write-Gate/428-Nonce, Revoke; auf Hub + Connector.
- **Matrix/QA:** Multi-Provider-/Pipeline-Matrix (bestehende QA-Probes) gegen den Connector-Pfad; Host-/Repo-Mischbetrieb; zwei Hosts mit gleichen Repo-Namen.
- **Regression:** Einzelrepo-Modus bleibt grün; bestehende Fleet-/Plugin-/Admin-Tests; Container-Härtung/Image-Reproduzierbarkeit.
- **Review-Gates pro WP:** Spec/ADR-Update, Sicherheitscheck (kein Global-Token, kein `docker.sock`, read_only, cap_drop), Doku (API-Referenz, Howto), CHANGELOG-Eintrag.

## 5. Rollout

1. **Pilot Linux `<QS-HOST>`:** WP0–WP3 auf einem expliziten Repo-Set (erst read-only Telemetrie, dann ein Repo mit `write: true` für Config-Push/`validate`, dann `run`). Vergleich gegen bestehenden Einzel-Sidecar-Betrieb.
2. **Windows `<WIN-HOST>` (Docker Desktop):** WP5 nach Linux-Pilot; Mounts/UID/Locks prüfen; erst read-only, dann opt-in Schreib-Repo.
3. **Breite:** weitere Hosts/Repos nur über explizite `repos[]`-Liste; kein Wurzel-Scan; `owner`/`org` pflegen; schrittweise `write`-Freigaben.

## 6. Risiken & Minderungen

| Risiko | Minderung |
|---|---|
| Versionsdrift durch zentralen Sync | Connector führt **gepinntes** Repo-`.agent-meta/scripts/sync.py` aus; kein zentraler Framework-Stand; Sync-Ergebnis zeigt Version/PIN. |
| Blast Radius / Token-Missbrauch | kein Global-Token; repo-/host-gebundene Credentials/Nonce/Audit; read-only-Default im Rollout; granularer Revoke; Container-Härtung; explizite Repo-Mounts. |
| Kunden-Repos ohne harte Isolation (K1) | bewusst dokumentiert; `owner`/`org`-Filter + Audit; starke Grenze (eigener Connector/Hub-Bereich) als Option offenhalten. |
| Direkt-Write ohne PR-Gate | Backup/Merge/Schema/Lock + Nonce/Write-Token/Audit/Revoke; kein autonomer git-Push auf default; optional PR-Modus später. |
| Windows-Bind-Mounts/UID/Locks | eigener Pilot (WP5) mit Checkliste; ggf. Pfad-/Ownership-Mapping. |
| Parallele syncs (Connector + lokaler Cron + Admin) | repo-lokale Locks; klare Ownership/Zeitfenster; Commands idempotent. |

## 7. Grobe Reihenfolge/Aufwand (indikativ, Einzelentwickler)

- WP0 2–4 T · WP1 3–5 T · WP2 2–3 T · WP3 4–6 T · WP4 4–6 T · WP5 2–3 T · WP6 3–5 T (Phase 4, optional).
- Empfohlene Lieferung: **Phase 0–1** (read-only Multi-Host-Inventar/Logs) zuerst produktiv testen; **Phase 2** (Config/Sync) danach mit explizitem `write`-Opt-in; Phase 3/4 nach Bedarf.

## 8. Nächste konkrete Schritte

1. Diesen Plan + Spezifikation (`fleet-host-connector-spec-v1.0-draft.md`) + ADR-Entwurf gemeinsam reviewen; offene Detailpunkte (z. B. Enrollment-/mTLS-Policy) festzurren.
2. Feature-Issue-Entwurf (`fleet-host-connector-feature-issue-draft.md`) nach Daniels Freigabe öffentlich posten.
3. WP0 im Framework-Repo als Feature-Branch + PR umsetzen (nie direkt auf default), beginnend mit Connector-Skeleton + Loopback-Smoke.
