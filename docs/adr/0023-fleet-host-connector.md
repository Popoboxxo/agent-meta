# ADR-0023: Fleet Host-Connector — ein Client-Dienst je Host für mehrere Repos

Status: **Accepted** (2027-01-01) · Datum: 2026-12-28 · Überarbeitet: 2027-01-01

## Kontext

Der Fleet-Server leistet bereits Inventar, Health, Log-Abruf, Config-Änderung und Sync-Anstoß für beliebige Hosts, ausgehend und je Repo (`scripts/lib/fleet_protocol.py:44`, Basis-Spec `docs/specs/2026-10-23-fleet-server-spec.md`).

Der Client läuft aber nur im Admin-Server eines Repos (`scripts/admin-server.py:9494`). Typisch sind mehr als 10 Repos je Server im Heimnetz. Jeder Token wird bei gestopptem Server ausgestellt und widerrufen.

## Entscheidung

Die Punkte folgen den Nutzerentscheidungen E-1 bis E-14, N-1 bis N-7, D-1 bis D-4, O-3 und O-4 vom 2027-01-01 (`docs/plans/2026-12-28-fleet-host-connector-decisions.md`).

1. Ein Client-Dienst je Host mit ausdrücklicher Repo-Liste, als Container, ausgehend verbunden. Der Client im Admin-Server bleibt vorerst (E-1).
2. Ein Host-Credential je Host. Jedes Repo bleibt eine eigene Instanz, identifiziert durch (Host, Eintragsname), gebunden durch Admin-Freigabe (E-5, E-12, N-1).
3. Zugänge werden im laufenden Server über Admin-Endpunkte ausgestellt, rotiert und widerrufen (E-7, N-3).
4. Die erste Lieferung liest nur und bietet eine lesende Diagnose ohne Repo-Code. `validate` folgt später mit Schreibfreigabe (E-3, E-13).
5. Lesen aktiviert die Connector-Config. Schreiben braucht zusätzlich die Zustimmung im Repo und den Write-Token (E-6, E-14). Der Write-Token ist schon ab `validate` (Stufe 3) Pflicht (D-1); als Zustimmung genügt `fleet.allow-remote-write`, ohne `fleet.enabled` (D-2).
6. Ansicht nach Besitzer, Organisation und Server (E-10). Besitzer und Organisation kommen aus dem Git-Remote `origin`, die Connector-Config gewinnt. Sie sind geprüfte Anzeige-Labels, nie Grundlage für Identität, Rechte, Freigabe oder Pfade; gelesen wird ohne `git`-Aufruf (N-2). Besitzer (`owner`) ist der oberste Namensraum, Organisation (`org`) eine optionale Untergruppe, deren leere Ebene ausgeblendet wird; eine Host-Vorgabe der Config verdeckt je Feld den Remote aller Repos (N-5). Ein in der Config gesetzter `owner` (je Repo oder als Host-Vorgabe) verdrängt auch die Organisation aus dem Remote (N-6). Ein `owner` am Repo-Eintrag verdrängt auch die Organisation aus der Host-Vorgabe (N-7).
7. Ein Connector für alle Repos eines Hosts (E-2).
8. Vertrauensanker ist der Zertifikats-Pin (E-4). Ausführung bleibt lokal mit dem gepinnten `sync.py` des Repos.
9. Kein eigener Log-Puffer (E-11). Die Live-Ansicht ist eine eigene Spec (E-9). v15 wird als ersetzt gekennzeichnet (E-8).
10. Grenzen: 64 Repos je Host; darüber wird nur der neue Eintrag abgelehnt (`repo_limit`, O-3). 64 Hosts; widerrufene und abgelaufene zählen nicht und geben ihren Namen frei, ab 256 Host-Einträgen werden die ältesten davon gelöscht (D-3, O-4).

Stufen und Verträge: `docs/specs/2026-12-28-fleet-host-connector-spec.md`.

## Konsequenzen

Positiv:

- Ein Prozess und ein Zugang je Server statt N Admin-Servern und N Tokens.
- Zugangsverwaltung ohne Ausfall des Hubs.
- Dasselbe Repo auf zwei Servern ist eindeutig.
- Bestehende Clients und Tokens laufen unverändert; Serveränderungen sind additiv und zurücknehmbar.

Negativ und Risiken:

- **Akzeptiertes Risiko:** Sobald Repo-Code läuft (ab `validate`), erreicht ein bösartiges Repo alle anderen Repos und das Host-Credential.
- Ein verlorenes Host-Credential betrifft alle Repos des Hosts.
- Neue Angriffsfläche am Server: Admin-Endpunkte und Token-Speicher im laufenden Betrieb.
- Stufe 1 ändert Server, Protokoll, UI und Client.
- Zwei Startwege während der Übergangszeit; Umstellung je Repo nötig.
- `owner`/`org` aus dem Remote sind vom Repo steuerbar, und die URL kann Zugangsdaten enthalten; Rechte je Besitzer (Stufe 5) brauchen eine eigene Zuordnung am Server.
- Schreiben ist mit dem heutigen Code nicht möglich (Handler an ein Repo gebunden, kein Lock je Repo).

## Betrachtete Alternativen

| Alternative | Ergebnis |
|---|---|
| Status quo: Admin-Server je Repo | Am stärksten getrennt. Bleibt unterstützt. |
| Token je Repo im Connector | Nicht gewählt (E-5): ohne Serveränderung, aber viele Dateien. |
| Ein Connector je Vertrauensbereich; Fremd-Repos nur lesend | Nicht gewählt (E-2, K1). |
| Token-Verwaltung nur offline | Nicht gewählt (E-7). |
| `owner`/`org` nur aus der Connector-Config oder nur aus dem Remote | Nicht gewählt (N-2). |
| Client-Dienst je Repo (v15 D17/IC-16) | Derselbe Baustein für ein Repo; ein Listeneintrag deckt ihn ab (E-1). |
| Zentraler `sync.py`-Runner mit einer Version | Abgelehnt. Bricht das Pinning je Repo. |
| Eingehende Tunnel je Host | Abgelehnt. Mehr Angriffsfläche und Betrieb. |
| Native Agenten unter Windows/macOS | Nicht gewählt: K2, überall Container. |

## Referenzen

- Spec: `docs/specs/2026-12-28-fleet-host-connector-spec.md`
- Entscheidungsstand: `docs/plans/2026-12-28-fleet-host-connector-decisions.md`
- Umsetzungsplan: `docs/plans/2026-12-28-fleet-host-connector-plan.md` (APPROVED, Stufe 1)
- Live-Ansicht: `docs/specs/2027-01-01-fleet-pixel-office-spec.md`
- Audit: `docs/analysis/2026-12-31-fleet-host-connector-audit.md`
- Basis-Spec: `docs/specs/2026-10-23-fleet-server-spec.md`
- v15-Entwurf: nur im Branch `docs/fleet-v15-design` (Commit `a2a36503`), nicht auf `main`
