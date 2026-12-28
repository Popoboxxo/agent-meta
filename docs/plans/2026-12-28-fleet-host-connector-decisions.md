# Fleet Host-Connector / Multi-Host Bridge — Entscheidungsstand v0.3

Datum: 2026-12-28 · Status: **Detail-Entscheidungen komplett** (Runde 1 + Detailrunde). Gemeinsames Brainstorm; Daniel kann weiter ergänzen. **Noch kein öffentliches Issue/ADR gepostet** — Englische Spec + ADR + Issue-Entwurf folgen auf Daniels finales „fertig", Posten erst nach Freigabe.
Herleitung/Analyse: v0.1 (`fleet-host-connector-brainstorm-v0.1.md`). Runde-1-Entscheidungen: v0.2. Dieses Dokument = konsolidierter Endstand.
Öffentlich-tauglich: keine internen Hosts/Domains/IPs; `<QS-HOST>` (Linux-QA-Server), `<WIN-HOST>` (Windows-Arbeitsplatz).

---

## 1. Decision Log (komplett)

### Runde 1 (M/W/Pilot/C/L)
| Thema | Entscheidung | Konsequenz |
|---|---|---|
| **M — Eigentum** | **Gemischt:** meist eigene Repos, einzelne fremde/Kunden-Projekte | `owner`/`org`-Feld im Datenmodell/Audit/Logs/Commands; Abweichung von reinem Single-Owner eingeplant. Detail K1 siehe unten. |
| **W — Connector-Form** | **Eine Codebasis; Linux Container, Windows/Mac nativ** (Runde 1) → **Detail K2: überall Container** (Linux nativ, Windows/Mac Docker Desktop) | Ein Connector-Image + Compose-Muster für alle Hosts. |
| **Pilot** | **Erst Linux-QA-Host `<QS-HOST>`, dann Windows `<WIN-HOST>`** | Phase 0/1-Pilot Linux-Container, danach Windows-Docker-Desktop-Connector. |
| **C — Schreib-/Sync-Freigabe** | **`validate` immer; Config-Push + Sync `run` über Token+Nonce+Audit** | Bestehende automatisierte Kette; keine zusätzliche manuelle Einzelfreigabe. |
| **L — Logs/Visualisierung** | **Fleet-Hub-UI ruft lokale Logs bei Bedarf ab; später Pixel-Büro-Liveansicht** | On-demand-Log-Pull, keine Pflicht-Zentralspeicherung; Pixel-Office als spätere Lese-UI. |

### Detailrunde (einzeln beantwortet)
| Thema | Entscheidung | Konsequenz |
|---|---|---|
| **K1 — Fremd-/Kunden-Repos** | **Wie eigene Repos, nur `owner`/`org`-Flag anders** | Keine Sonder-Read-only-Regel, keine harte Mandanten-Isolation: gleiche Credentials/Write-Gates gelten auch für Fremd-Repos; `owner`/`org` ist Metadatum + Filter für Audit, Logs, Commands, Tokens, Revoke (granular je Repo/Owner). Starke Vertrauensgrenze (eigener Connector/Hub-Bereich) bleibt bei Bedarf optionale Zukunft. **Risikonotiz:** `owner`-Flag ist kein Sicherheits-Schott; Kunden-Repos sind über die gleichen Gates schreibbar; echtes Kundenvertrauen bräuchte eine eigene Grenze. |
| **Git-Weg für Config-Änderungen** | **Direkter gesicherter Write/Merge mit Backup (Fleet-Gates)** | Kein PR-Zwang: Hub/Connector schreibt/merged die Ziel-`project.yaml` lokal gesichert (Backup .bak, Merge statt Blind-Overwrite, Schema-Validierung, Repo-Lock) und nur über die volle Gate-Kette (Write-Token, `allow_remote_write`, Liveness, einmaliger repo+args-gebundener Nonce, Audit, Revoke). **Kein autonomer git-Commit/Push auf default** durch diesen Pfad — reiner Config-Datei-Write; separates Committen/PR bleibt bewusst dem Repo-Workflow vorbehalten. |
| **K2 — Windows/Mac-Connector** | **Docker Desktop/Container wie auf Linux** | Einheitlich Container überall (Linux nativ, Windows/Mac Docker Desktop/WSL2). **Pilot-Hinweis:** Bind-Mount-Pfade, Dateieigentum UID/GID und Git-Locks unter Docker Desktop/WSL2 im Windows-Pilot verifizieren. |
| **K3 — Log-Aufbewahrung** | **On-demand/Tail + lokaler Puffer, keine zentrale Pflicht** | Hub-UI/API ruft `get-logs`/`get-config` (lesend, kein Write-Token) on-demand; Connector hält lokalen Ringpuffer. Zentrale Ablage/Aufbewahrung/Loki/Grafana bleiben spätere Optionen. |
| **K4 — Pixel-Büro-Daten** | **Nur Fleet-/Agent-meta-Instanzen: Hosts, Repos, Agenten, Health** | Keine QA-/Langfuse-/Influx-/Host-Last-Quellen in der Pixel-UI (Phase 4); reiner Lese-Client der Fleet-Telemetrie (Instances/Heartbeat/Commands/`status.last_sync`/Health, Live-Feed). |

---

## 2. Zielbild (unverändert gültig, jetzt entscheidungsfest)

- **Fleet Hub & Spoke, multi-host:** ein zentraler Fleet Hub (Server + UI + API, TLS/Reverse-Proxy, OIDC für Menschen, Token/mTLS für Connectoren); pro Host ein outbound **Host-Connector** (Container), der nur explizit gelistete lokale Repos kennt und multiplext. Einzelrepo-/Sidecar-Modus bleibt opt-in.
- **Orchestrator, kein zentraler `sync.py`-Ersatz:** Ausführung bleibt lokal im Zielrepo mit dessen gepinntem `.agent-meta/scripts/sync.py` (Repo-Lock, Containment, Provider-Isolation, Guards). Config-Write/Merge im Repo (gesichert/schema-validiert) + zentraler `validate`/`run`-Anstoß; Ergebnis/Log zurück.
- **Eindeutige IDs:** server-vergeben `host_id` (`hst_…`) + `repo_id`/logische `inst_…`, gebunden an git-remote, Repo-Root, PIN/VERSION, `project.name`, `owner`/`org`; nicht Pfad/Ordnername. Commands/Nonce/Audit/Logs/Tokens/Revoke an Host+Repo gebunden; `name_mismatch` als Flag.
- **Sicherheit:** outbound-Connectoren (keine eingehenden Host-Ports); Hub TLS/OIDC + Token/mTLS; kein Global-Token ohne Repo-Scope; Write-Gate-/Nonce-/Audit-/Revoke-Kette unverändert; Connector-Container gehärtet (read_only, tmpfs, no-new-privileges, cap_drop, non-root, kein `docker.sock`, explizite Repo-Bind-Mounts).

## 3. Isolationsmodell (nach K1: leicht, `owner`/`org`-basiert)

- Alle Repos nutzen dasselbe Credential-/Write-Gate-Modell; `owner`/`org` (Default `daniel`) ist Pflicht-Metadatum und Filter-/Scope-Dimension für Audit, Logs, Commands, Tokens, Revoke.
- Granulare Revoke/Rotation je Repo bleibt; `host_id`/`repo_id`-Bindung verhindert Cross-Repo-/Global-Zugriff.
- Fremd-/Kunden-Repos sind nicht per Default read-only (bewusste Entscheidung K1). Für echte Vertraulichkeit bleibt eine starke Grenze (eigener Connector/Hub-Bereich) als spätere Option; Dokumentation sollte diese Grenze klar benennen.

## 4. Logs & Pixel-Büro (nach K3/K4)

- **Logs:** on-demand/Tail über `get-logs`/`get-config` (lesend), Connector lokaler Ringpuffer; zentrale Speicherung/Aufbewahrung/Loki/Grafana optional später.
- **Pixel-Büro (Phase 4):** Live-UI, Agenten als Pixel-Figuren/Avatare nach Host, Repo, Rolle, Heartbeat, aktueller Phase/Kommando, Health, `last_sync`; **nur Fleet-/Agent-meta-Daten**; reiner Lese-Client der Hub-API, keine neuen Schreibrechte; spätere Klick-Aktionen (Logs, `validate`, Sync-Anstoß) über die bestehenden gesicherten Gates.

## 5. Phasenplan (entscheidungsfest)

- **Phase 0 — Host-Connector Mux, Linux-Pilot `<QS-HOST>`:** gehärteter Container, explizite Repo-Liste, outbound, read-only Telemetrie/Heartbeat, bestehende Kommandos; `host_id`/`repo_id`/`owner`-Inventar; Einzelrepo-Modus bleibt.
- **Phase 1 — Hub-Konsole, Multi-Host, Log-Pull:** zentrale Host-/Repo-/Status-/Log-Ansicht (Fleet-UI), on-demand `get-logs`/`get-config`, TLS + OIDC (Mensch) / Token-mTLS (Connector), Audit/Revoke/Rotation; danach Windows-/Mac-Container-Connector (Docker Desktop) + Pilot-Checks (Mounts/UID/Locks).
- **Phase 2 — repo-opt-in Aktionen:** Config-Write/Merge mit Backup (Fleet-Gates, Nonce, Audit), lokaler Sync-Anstoß `validate`/`run`, Repo-Lock, Ergebnis-/Log-Rückmeldung; `owner`/`org`-Filter.
- **Phase 3 — nativer Host-Connector-Scope & Betrieb:** `kind: host-connector`, Host-Credential + repo-scoped Claims/Audit/Revoke, Multi-Repo-Heartbeat/-Commands, mTLS/Device-Attestation, Batch-Management, optionale zentrale Log-Ablage.
- **Phase 4 — Pixel-Büro-Live-Visualisierung:** wie §4, nur Fleet-Telemetrie.

## 6. Status / nächste Schritte

- **Detailrunde abgeschlossen.** Weitere optionale Vertiefungen später: Enrollment-/mTLS-Policy, Connector-Update/Rollout, Windows-Pilot-Checkliste, Log-Aufbewahrungsdauer (falls zentral).
- **Auf Daniels „fertig"/Go:** englisches **Spec-Doc** (`docs/specs/...fleet-host-connector...`) + **ADR** (Hub-and-Spoke, IDs/Scopes, `owner`-Leichtmodell + Grenz-Option, direkter Config-Write/Backup, Log-Pull, Pinning-Grenze, Alternativen) + **öffentlicher GitHub-Issue-Entwurf** (ohne interne Hosts/Domains, `<QS-HOST>`/`<WIN-HOST>`). Posten erst nach finaler Freigabe.
- Bereits offen (QA): #1784 Gemini TodoWrite/Whitelist-Drift, #1785 spec-plan Typo-Guard CLI vs. closed schema.
