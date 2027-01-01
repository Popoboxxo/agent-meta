# Fleet Host-Connector / Multi-Host Bridge — Entscheidungsstand

Datum: 2026-12-28 · Fortgeschrieben: 2027-01-01
Status: Runde 1, Detailrunde (Abschnitt 1), E-1 bis E-14 (Abschnitt 3), N-1 bis N-7, D-1 bis D-4, O-3 und O-4 (Abschnitt 4) entschieden. Spec und Plan freigegeben (2027-01-01); Etappe 1A erst auf ausdrückliches Go.
Vorhanden: Spec `docs/specs/2026-12-28-fleet-host-connector-spec.md` (APPROVED), Plan `docs/plans/2026-12-28-fleet-host-connector-plan.md` (APPROVED), Live-Ansicht `docs/specs/2027-01-01-fleet-pixel-office-spec.md` (Entwurf), ADR `docs/adr/0023-fleet-host-connector.md` (Accepted), Audit `docs/analysis/2026-12-31-fleet-host-connector-audit.md`.
Öffentlich-tauglich: keine internen Hosts, Domains oder IPs; `<QS-HOST>` (Linux-QA-Server), `<WIN-HOST>` (Windows-Arbeitsplatz).

---

## 1. Entscheidungslog Runde 1 und Detailrunde

„Phase“ in den Texten unten ist die alte Zählung vom 2026-12-28. Die Stufenfolge der Spec ersetzt sie (E-13). Die früheren Abschnitte 2 bis 6 (Zielbild, Isolationsmodell, Logs, Phasenplan, Status) stehen nur noch in der Git-Historie (Stand `81686c68`). Wirkung der neuen Entscheidungen: Abschnitt 2.

### Runde 1 (M/W/Pilot/C/L)

| Thema | Entscheidung | Konsequenz |
|---|---|---|
| **M — Eigentum** | **Gemischt:** meist eigene Repos, einzelne fremde/Kunden-Projekte | `owner`/`org`-Feld im Datenmodell/Audit/Logs/Commands; Abweichung von reinem Single-Owner eingeplant. Detail K1 siehe unten. |
| **W — Connector-Form** (**ersetzt durch K2**) | **Eine Codebasis; Linux Container, Windows/Mac nativ** (Runde 1) → **Detail K2: überall Container** | Ein Connector-Image + Compose-Muster für alle Hosts. |
| **Pilot** | **Erst Linux-QA-Host `<QS-HOST>`, dann Windows `<WIN-HOST>`** | Pilot Linux-Container, danach Windows-Docker-Desktop-Connector. |
| **C — Schreib-/Sync-Freigabe** | **`validate` immer; Config-Push + Sync `run` über Token+Nonce+Audit** | Bestehende automatisierte Kette; keine zusätzliche manuelle Einzelfreigabe. „`validate` immer“ ist durch E-3 geändert. |
| **L — Logs/Visualisierung** | **Fleet-Hub-UI ruft lokale Logs bei Bedarf ab; später Pixel-Büro-Liveansicht** | On-demand-Log-Pull, keine Pflicht-Zentralspeicherung; Live-Ansicht als spätere Lese-UI. |

### Detailrunde

| Thema | Entscheidung | Konsequenz |
|---|---|---|
| **K1 — Fremd-/Kunden-Repos** | **Wie eigene Repos, nur `owner`/`org`-Flag anders** | Keine Sonder-Read-only-Regel, keine harte Mandanten-Isolation; `owner`/`org` ist Metadatum + Filter für Audit, Logs, Commands, Tokens, Revoke. **Risikonotiz:** `owner`-Flag ist kein Sicherheits-Schott; Kunden-Repos sind über die gleichen Gates schreibbar. |
| **Git-Weg für Config-Änderungen** | **Direkter gesicherter Write/Merge mit Backup (Fleet-Gates)** | Kein PR-Zwang: Merge mit Backup, Schema-Validierung, Repo-Lock, volle Gate-Kette. Kein autonomer git-Commit/Push durch diesen Pfad. |
| **K2 — Windows/Mac-Connector** | **Docker Desktop/Container wie auf Linux** | Einheitlich Container. Im Windows-Pilot Bind-Mounts, UID/GID und Git-Locks verifizieren. |
| **K3 — Log-Aufbewahrung** | **On-demand/Tail + lokaler Puffer, keine zentrale Pflicht** | Hub ruft `get-logs`/`get-config` on-demand. Zentrale Ablage bleibt spätere Option. Form des Puffers: E-11. |
| **K4 — Pixel-Büro-Daten** | **Nur Fleet-/Agent-meta-Instanzen: Hosts, Repos, Agenten, Health** | Keine QA-/Langfuse-/Influx-/Host-Last-Quellen; reiner Lese-Client der Fleet-Telemetrie. |

### Praktische Randbedingungen (2027-01-01)

- Mehr als 10 Repos je Server, Heimnetz.
- Pilot-Host, Test-Fleet-Server und zwei Test-Repos stellt der Nutzer.
- Dokumente gehen als eigener PR nach `main`, danach beginnt Etappe 1A.
- Audit F-16 und F-17 werden erst vor Stufe 3/4 behoben (Spec und Plan: vor Stufe 3).

---

## 2. Stand gegen die Spec

| Stufe | Inhalt |
|---|---|
| 1 | Linux: lesender Dienst, Host-Credential, Admin-Endpunkte, Gruppierung, Diagnose |
| 2 | Windows/macOS mit Docker Desktop, lesend |
| 3 | `validate` mit Schreibfreigabe |
| 4 | `put-config`, `trigger-sync run`, `refresh-models` |
| 5 | Rechte je Besitzer/Organisation am Hub |

| Frühere Entscheidung | Stand nach E-1 bis E-14 |
|---|---|
| M | berührt und für Anzeige erfüllt: `owner`/`org` ab Stufe 1 (E-10, N-2). Rechte je Owner: Stufe 5. |
| W | ersetzt durch K2. |
| Pilot | gilt: Stufe 1 auf Linux, Stufe 2 auf Windows. |
| C | **geändert** durch E-3/E-13: Stufe 1 hat eine lesende Diagnose, `validate` kommt in Stufe 3 und nur mit Schreibfreigabe. Token+Nonce+Audit gilt; Write-Token Pflicht (E-14). |
| L | gilt. Live-Ansicht in eigener Spec (E-9). |
| K1 | gilt, nicht wieder geöffnet (E-2). Das Risiko bei Codeausführung ist vom Nutzer akzeptiert. |
| Git-Weg | gilt, Stufe 4. Lock je Repo existiert noch nicht. |
| K2 | gilt. |
| K3 | **geändert** durch E-11: kein eigener lokaler Puffer, `get-logs` liest die vorhandenen Dateien. |
| K4 | gilt, Datenumfang in der Live-Ansicht-Spec. „Agenten“ hat heute keine Datenquelle. |

---

## 3. Entschiedene Entscheidungen E-1 bis E-14

Alle entschieden am 2027-01-01.

| Nr. | Frage | Wahl | Konsequenz |
|---|---|---|---|
| E-1 | Connector und v15-Client-Dienst: ein Baustein oder zwei? | **A** Ein Dienst mit Repo-Liste; der Client im Admin-Server bleibt vorerst | Zwei Startwege. Bei `fleet.enabled: true` startet der Connector für dieses Repo nicht. |
| E-2 | Codeausführung trennen? | **A** Ein Connector für alle Repos | Akzeptiertes Risiko: Ab Stufe 3 erreicht ein bösartiges Repo alle anderen Repos und das Host-Credential. Härtung nur als Vorschlag in der Spec. |
| E-3 | `validate` zusätzlich anbieten? | **Ja, mit Schreibfreigabe**, Stufe 3 | `trigger-sync validate` mit allen Schreib-Gates, keine neue Kommandoklasse. |
| E-4 | Vertrauensanker TLS | **A** Zertifikats-Pin wie heute | Pflege bei jedem Zertifikatswechsel. |
| E-5 | Tokens je Repo oder Host-Credential? | **B** Ein Host-Credential | Neues Datenmodell, neue Route, Server- und Client-Änderung in Stufe 1; Verlust trifft den ganzen Host. |
| E-6 | Wer entscheidet Aktivierung und Schreiben? | **C** Lesen: Connector-Config. Schreiben: Connector-Config **und** Zustimmung im Repo | Schreiben ab Stufe 3: `write: true` plus `fleet.allow-remote-write: true`. |
| E-7 | Ausstellen/Widerrufen ohne Hub-Stopp? | **B sofort** Admin-Endpunkte | Stufe 1; neue Angriffsfläche, Schutz in Spec IC-10. Berührt #1718. |
| E-8 | v15-Entwurf | **A** Brauchbare Teile übernehmen, Entwurf als ersetzt kennzeichnen | Siehe Tabelle unten; Kennzeichnung ist ein Plan-Schritt. |
| E-9 | Pixel-Büro | **A** Eigene Spec | `docs/specs/2027-01-01-fleet-pixel-office-spec.md`: grob angedachte Live-Ansicht, ohne Umsetzungsplan. |
| E-10 | `owner`/`org` | Gruppierung nach **Besitzer, Organisation und Server** schon in Stufe 1; dasselbe Repo auf zwei Servern sind zwei Einträge | Neue Status-Felder, Server- und UI-Änderung. |
| E-11 | Eigener Log-Puffer? | **A** Nein | K3 angepasst. |
| E-12 | Gleiche Repo-Namen auf zwei Servern | **B** Connector meldet Server- und Eintragsnamen; kein Konflikt | Identität (Host, Eintrag); `name_mismatch` vergleicht diese, nicht `project.name`. |
| E-13 | Umfang Stufe 1 | **C** Nur lesend **plus** lesendes Diagnose-Kommando ohne Repo-Code und ohne Schreiben | Protokoll-Erweiterung in Stufe 1. Die Stufenfolge ersetzt den früheren Phasenplan. |
| E-14 | Write-Token in der Schreibstufe | **A** Pflicht | Gilt ab dem ersten Schreibkommando (Stufe 3; D-1, Abschnitt 4). |

Aus v15 (E-8), nach Audit Abschnitt E:

| v15-Teil | Umgang |
|---|---|
| D17 / IC-16 Client-Dienst | übernommen als Host-Connector; ohne PID-Verwaltung |
| A15 / IC-19 `run-check` | nicht als eigene Klasse (E-3); die Fehlerausgabe daraus ist F-16 |
| D13 `read-depth` | später; Stufe 1 bleibt bei der Positivliste |
| A10 Import von `admin-server.py` | nicht übernommen |
| D15 / IC-17 / IC-18 MCP, Pending Actions | unabhängig, liegt am Hub |
| D14 gestaffelte Write-Allowlist | getrennt zu entscheiden |

---

## 4. Entscheidungen N-1 bis N-7, D-1 bis D-4, O-3 und O-4

N-1 bis N-7, D-1 bis D-4, O-3 und O-4 entschieden am 2027-01-01. N-1 bis N-3 sind durch E-5, E-7 und E-10 entstanden, N-4 durch die 256er-Grenze, N-5 und N-6 durch die Umsetzung von N-2, N-7 durch die Anwendung von N-6 auf die Host-Vorgabe.

| Nr. | Frage | Wahl | Konsequenz |
|---|---|---|---|
| N-1 | Wie kommt ein Repo zu einem Host-Credential? | **A** Host meldet, Admin gibt frei (gesammelt möglich) | Ein Klick je Änderung; ein gestohlener Zugang erzeugt keine Instanzen. |
| N-2 | Woher kommen Besitzer und Organisation? | **C** Git-Remote, Connector-Config gewinnt | Der Remote ist vom Repo steuerbar und kann Zugangsdaten enthalten (F-36): geprüfte Anzeige-Labels, nie Identität oder Rechte (Spec IC-15). Beide Aufwände: Leser und Config. |
| N-3 | Wie sind die Admin-Endpunkte geschützt? | **A** Admin-Rolle plus Write-Token | Ohne Write-Token am Server sind sie aus, der Connector ist dann nicht nutzbar (keine CLI für Hosts). Mit gesetztem Write-Token brauchen auch alle heutigen Schreibkommandos den Header. |
| N-4 | Widerrufene und abgelaufene Einträge? | **A** Zählen nicht; ab 1024 Einträgen löscht der Server die ältesten davon | Errata zur Basis-Spec; weicht von deren Nicht-Ziel „Löschen“ ab. |
| N-5 | Bedeutung von `owner`/`org`? | **A** Besitzer oben: `owner` = oberster Namensraum (Person oder Firma/Organisation), `org` = optionale Untergruppe | Gilt für Config und Remote. Leere `org`-Ebene wird ausgeblendet, fehlender `owner` zeigt „ohne Angabe“. Nur Remote `origin`; eine Host-Vorgabe (`host.owner`/`host.org`) verdeckt den Remote aller Repos (Umfang je Feld: N-6; Eintrag gegen Host-Vorgabe: N-7). |
| N-6 | Verdrängt ein in der Config gesetzter `owner` auch die `org` aus dem Remote? | **Ja**, verdrängen | Sonst erscheint eine fremde Untergruppe unter dem gesetzten Besitzer (z. B. `firma-a / team`). Gilt für Eintrags-Wert und Host-Vorgabe; `org` kommt dann nur aus der Config oder bleibt leer. Ohne Config-`owner` unverändert (Spec IC-15, AC-45). |
| N-7 | Verdrängt ein `owner` am einzelnen Repo-Eintrag auch die `org` aus der Host-Vorgabe (`host.org`)? | **Ja**, verdrängen | Nie `firma-b / team-a`, wenn `firma-b` am Eintrag und `team-a` am Host steht. Setzt der Eintrag `org` selbst, gilt diese. Ein Eintrag nur mit `org` verhält sich wie bisher (Spec IC-15, AC-45). |
| O-3 | Ein Host hat schon 64 Repos und meldet einen weiteren Namen (z. B. nach Umbenennung). Was passiert? | **Nur das neue ablehnen** | Nur der neue Eintrag wird mit `repo_limit` abgelehnt; die anderen Repos laufen normal weiter (Spec IC-8, IC-9, AC-47). |
| O-4 | Abgelaufene und widerrufene Hosts: Zählweise, Name, Löschen? | **Nicht zählen, auto löschen** | Abgelaufene Hosts zählen wie widerrufene nicht gegen die 64 Hosts und geben ihren Namen frei. Ab 256 Host-Einträgen löscht der Server die ältesten abgelaufenen oder widerrufenen. Ändert D-3 (Spec IC-8, AC-48). |

Vom Autor vorgeschlagene Ableitungen, vom Nutzer bestätigt:

| Nr. | Bestätigt | Grundlage |
|---|---|---|
| D-1 | Das Write-Token ist schon ab Stufe 3 Pflicht. | E-14 wurde zu Stufe 4 gefragt; `validate` ist ein Schreibkommando. |
| D-2 | Für Schreiben über den Connector genügt `fleet.allow-remote-write` im Repo, ohne `enabled`. | E-6; `enabled` würde den Admin-Client starten. |
| D-3 | Höchstens 64 Repos je Host und 64 nicht widerrufene Hosts. **Geändert durch O-4:** 64 Hosts, die weder widerrufen noch abgelaufen sind. | Werte unter der 256er-Grenze. |
| D-4 | Widerrufene Host-Instanzen zählen nicht gegen die 256er-Grenze. | Spec IC-8 (Zählregel; der Widerruf steht auch in `hosts.json`). |

---

## 5. Nächste Schritte

- Spec und Plan sind freigegeben (2027-01-01).
- Dokumente als eigenen Doku-PR nach `main` (noch keine Umsetzung).
- Etappe 1A erst auf ausdrückliches Go des Nutzers.
- Ein öffentliches Issue erst nach Freigabe.
