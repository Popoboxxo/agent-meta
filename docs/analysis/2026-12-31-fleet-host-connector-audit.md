# Audit: Fleet Host-Connector (Spec, ADR, Plan, Entscheidungsstand) gegen Code und v15-Entwurf

> Status: ABGESCHLOSSEN

- Datum: 2026-12-31
- Auftrag: Dokumente zum Host-Connector prüfen und bereinigen lassen; Bericht ist Eingabe für Spec-Überarbeitung und Umsetzungsplan
- Scope: vier Host-Connector-Dokumente vom 2026-12-28, Fleet-v15-Entwurf, Fleet-Code (Server, Client, Protokoll, Auth, Admin-Einbettung, Container), Fleet-Doku, Issues
- Codestand: `origin/main` = `9f610243`; lokales HEAD = `81686c68`, zwei Commits dahinter. `scripts/`, `config/`, `deploy/`, `Dockerfile`, Compose-Datei, `docs/api|howto|ui|specs|adr|plans` und die Fleet-Tests sind in beiden Ständen identisch. Alle Zeilenangaben gelten damit für `origin/main`.
- v15-Stand: Branch `docs/fleet-v15-design`, Commit `a2a36503` (2026-11-27), nicht auf `main`

**Lesehilfe**

- *gelesen* ist der Normalfall: Befund folgt direkt aus der zitierten Stelle. *Schluss* = aus Belegen abgeleitet, nicht beobachtet. Es wurde nichts ausgeführt.
- Kurznamen: **Spec** = `docs/specs/2026-12-28-fleet-host-connector-spec.md`, **ADR** = `docs/adr/0023-fleet-host-connector.md`, **Plan** = `docs/plans/2026-12-28-fleet-host-connector-plan.md`, **Entscheidungen** = `docs/plans/2026-12-28-fleet-host-connector-decisions.md`, **Basis-Spec** = `docs/specs/2026-10-23-fleet-server-spec.md` (freigegeben, Rev. 1.8).
- „v15 §X" verweist auf `docs/specs/2026-11-22-fleet-v15-design.md` im Branch `docs/fleet-v15-design`.

## Kontext

Der Host-Connector soll je Host einen Container stellen, der mehrere Repos dieses Hosts ausgehend mit dem zentralen Fleet-Server verbindet. Die Dokumente sind Entwürfe ohne Code. Der Fleet-Server und der Client pro Repo sind auf `main` umgesetzt (Lesen, `trigger-sync`, `put-config`, `refresh-models`, OIDC).

## Ergebnis

**Urteil:** Die Idee trägt, die Dokumente sind so nicht umsetzbar. Vier Gründe:

1. Der **Nutzen ist falsch begründet**. Multi-Host-Inventar, Log-Abruf, Config-Änderung und Sync-Anstoß gibt es schon. Neu wäre nur: ein Prozess statt N Admin-Server und Betrieb ohne laufende Admin-UI.
2. Die **zentrale Sicherheitsannahme stimmt nicht**. Der Connector führt Code aus den Repos aus. Das gilt für `validate`, das ohne Schreibfreigabe erlaubt sein soll, und unter Bedingungen schon für den Heartbeat.
3. **`validate` ohne Freigabe** und „Gate-Kette unverändert" schließen sich im heutigen Protokoll aus.
4. v15 beschreibt mit dem eigenständigen Client-Dienst **denselben Baustein für ein Repo**. Zwei getrennte Umsetzungen wären doppelt.

Der Lesepfad ist dagegen mit wenig Code machbar: `FleetClient` ist pro Repo instanziierbar, ohne Protokolländerung (siehe „Kleinste sinnvolle Lieferung").

| Schwere | Anzahl | Bedeutung |
|---|---|---|
| Kritisch | 2 | Sicherheitsmodell trägt nicht; vor jeder Umsetzung klären |
| Hoch | 16 | Spec oder Plan ist an dieser Stelle falsch oder nicht umsetzbar |
| Mittel | 20 | Lücke oder Ungenauigkeit, die in der Umsetzung Fehler erzeugt |
| Niedrig | 5 | Redaktion, Konvention |
| **gesamt** | **43** | |

### A. Dokumente untereinander

| ID | Schwere | Befund | Beleg | Empfohlene Dokumentänderung |
|---|---|---|---|---|
| F-01 | Hoch | Phasen und Arbeitspakete passen nicht zusammen. `host_id`/`repo_id` sind Abnahmeziel der Phase 0, vergeben werden sie erst in WP1, einen Host-Enrollment gibt es erst in Phase 3. mTLS steht in Phase 1 und in WP4. Windows steht in Phase 1, im Plan als WP5 nach WP0–WP3. `get-logs` steht in WP0 und in WP2. | `docs/plans/2026-12-28-fleet-host-connector-decisions.md:51`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:52`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:46`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:52`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:70`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:94`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:39`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:78` | Nur noch eine Zählung führen. Jede Fähigkeit genau einem Schritt zuordnen; `host_id` erst dort nennen, wo sie entsteht. |
| F-02 | Mittel | Verweise auf nicht vorhandene Dateien: `fleet-host-connector-brainstorm-v0.1/-v0.3.md`, `…-umsetzungsplan-v1.0.md`, `…-spec-v1.0-draft.md`, `…-feature-issue-draft.md`. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:3`, `docs/adr/0023-fleet-host-connector.md:4`, `docs/adr/0023-fleet-host-connector.md:51`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:3`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:115`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:116`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:4`; außerhalb: `docs/plans/2026-12-28-hermes-plugin-hardening-demo-plan.md:6` | Durch die echten Repo-Pfade ersetzen; Verweise auf nie eingecheckte Vorstufen streichen. |
| F-03 | Mittel | Ein Vorname steht an fünf Stellen, einmal als `owner`-Beispiel und einmal als Default-Wert. | Zeilen: Spec 65; Entscheidungen 3, 40, 60; Plan 116 | „Projektinhaber" bzw. neutraler Platzhalter (`owner: team-a`). Default für `owner` streichen oder neutral setzen. |
| F-04 | Mittel | Begriffe ohne Definition oder mit wechselnder Bedeutung: `rep_…` nur in der Spec, sonst `inst_…`; „drift", „health", „PIN", „Agenten", „repo-scoped claims", „Device-Attestation", „Hub" gegen „Fleet-Server". | `docs/specs/2026-12-28-fleet-host-connector-spec.md:26`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:33`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:23`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:70` | Glossar mit Bezug auf vorhandene Felder. `repo_id` = `inst_…`, kein zweites Präfix. |
| F-05 | Niedrig | Entscheidung W steht noch mit „Windows/Mac nativ" im Log, K2 hebt das auf. Der Statusblock sagt, es gebe kein ADR; das ADR liegt vor. Zeile 61 nennt zwei fachfremde Issues. | `docs/plans/2026-12-28-fleet-host-connector-decisions.md:15`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:25`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:3`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:61` | W als „ersetzt durch K2" kennzeichnen, Status aktualisieren, Zeile 61 streichen. |
| F-06 | Mittel | Spec und Plan erfüllen das Repo-Format nicht: kein `spec-id`, keine nummerierten Abnahmekriterien, Pflichtsektionen fehlen, Status nicht freigegeben. Damit greift das Spec/Plan-Gate nicht sauber. | Pflichtsektionen: `scripts/lib/consistency/spec_plan.py:47`; Spec-Gliederung ab `docs/specs/2026-12-28-fleet-host-connector-spec.md:6` | Spec neu nach dem Schema der Basis-Spec aufbauen, Abnahmekriterien als AC-Nummern mit Test je Kriterium. |
| F-07 | Niedrig | Spec und ADR sind englisch; laut Projektregel ist nur `README.md` englisch. | `CLAUDE.md`, Abschnitt „Sprachregeln"; `docs/specs/2026-12-28-fleet-host-connector-spec.md:1` | Bei der Überarbeitung ins Deutsche überführen. |

### B. Dokumente gegen den Code

| ID | Schwere | Befund | Beleg | Empfohlene Dokumentänderung |
|---|---|---|---|---|
| F-08 | Hoch | Das ADR begründet den Bedarf damit, es gebe keinen zentralen Ort für Multi-Host-Inventar, Logs, Config-Änderung und Sync-Anstoß. Genau das leistet der Fleet-Server für beliebige Hosts, ausgehend und je Repo. | `docs/adr/0023-fleet-host-connector.md:8`, `docs/adr/0023-fleet-host-connector.md:42`; Routen `scripts/fleet-server.py:812`, Verben `scripts/lib/fleet_protocol.py:44` | Kontext neu schreiben. Echter Gewinn: weniger Prozesse je Host, kein Admin-Server je Repo nötig, Onboarding an einer Stelle. |
| F-09 | Hoch | `trigger-sync validate` soll ohne Schreibfreigabe laufen (Entscheidung C, Spec §7). Im Code ist `trigger-sync` in beiden Modi ein Schreibkommando: Rolle Admin, `allow_remote_write`, Nonce. „Gate-Kette unverändert" und „validate immer" widersprechen sich. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:73`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:80`, `docs/plans/2026-12-28-fleet-host-connector-decisions.md:17`; `scripts/lib/fleet_protocol.py:45`, `scripts/fleet-server.py:974`, `scripts/fleet-server.py:985`, `scripts/lib/fleet_client.py:563` | Entweder Gates für `validate` akzeptieren oder eine Diagnose-Klasse einführen (v15 `run-check`, siehe E-3). |
| F-10 | Hoch | `validate` ist nicht lesend. Es bucht jeden Lauf in `sync-status.json` und überschreibt damit `last_sync`. Mit gesetztem `test-repo.path` führt es einen vollen Sync in diesen Pfad aus; der Pfad darf absolut sein und kommt aus dem Repo. | `scripts/admin-server.py:2484`, `scripts/admin-server.py:2606`; `scripts/lib/cli_commands.py:158`, `scripts/lib/cli_commands.py:263`, `scripts/lib/cli_commands.py:2807`, `scripts/sync.py:962` | `validate` als „ändert Status, kann schreiben" beschreiben. Für die Diagnose-Klasse Testrepo-Sync ausschließen. |
| F-11 | Hoch | Einen Lock je Repo gibt es nicht. `SyncExecutor` nutzt einen Thread-Lock im Prozess, CLI-Syncs kennen keinen, `put-config` nimmt nicht einmal den vorhandenen Schreib-Lock der Admin-UI. Parallele Syncs sind dort ein bewusst akzeptiertes Risiko (D11, R-16). | `scripts/admin-server.py:2401`, `scripts/admin-server.py:1952`, `scripts/admin-server.py:9597`, `docs/specs/2026-10-23-fleet-server-spec.md:102`, `docs/specs/2026-10-23-fleet-server-spec.md:938` | Lock als Neubau spezifizieren: Lockdatei im Repo, genommen in `sync.py` selbst, plus `flock`-Vorbild `scripts/fleet-server.py:1395`. Offen benennen: ältere gepinnte `sync.py` nehmen den Lock nicht. D11 muss dafür geändert werden. |
| F-12 | Hoch | „Unter bestehenden Guards (`repo-containment`)" schützt den Sync nicht. Repo-Containment greift nur für Tool-Aufrufe von Agenten, nicht für einen Subprozess des Connectors. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:34`, `docs/adr/0023-fleet-host-connector.md:18`; `docs/specs/2026-10-23-fleet-server-spec.md:932` | Satz streichen. Grenze ist allein der Container: Mounts, UID, Netz. |
| F-13 | Hoch | Vertrauensmodell für TLS stimmt nicht. Die Spec zeigt `ca-file` oder System-Trust. Der Client prüft keine CA, nur den Fingerprint des Leaf-Zertifikats, höchstens zwei Pins, bei `https` Pflicht. Jede automatische Zertifikatserneuerung am Proxy trennt alle Repos. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:58`; `scripts/lib/fleet_client.py:165`, `scripts/lib/fleet_client.py:399`, `scripts/lib/fleet_client.py:56`, `docs/howto/fleet-server.md:348` | `cert-fingerprint` ins Config-Beispiel; CA-Prüfung nur nach Entscheidung E-4. |
| F-14 | Hoch | Zwei Hosts mit gleichem Repo-Namen funktionieren heute nicht unverändert. Die Registry verlangt eindeutige Namen. Weicht der Token-Name ab (`host-a/agent-meta`), ist `name_mismatch` dauerhaft wahr und als Warnung wertlos. | `scripts/fleet-server.py:190`, `scripts/fleet-server.py:392`; Ziel `docs/specs/2026-12-28-fleet-host-connector-spec.md:124` | Regel festlegen: Eindeutigkeit über Host-Label plus Name, `name_mismatch` nur gegen den Repo-Teil. |
| F-15 | Mittel | Das Audit enthält weder `host`, `repo` noch `nonce`. Der Akteur von Kommandos ist fest „dashboard"; die OIDC-Identität steht als gekürzter Hash in einer eigenen Zeile ohne Bezug zum Kommando. Ab 2000 Zeilen werden die ältesten verworfen. | `scripts/lib/fleet_protocol.py:319`, `scripts/fleet-server.py:992`, `scripts/fleet-server.py:957`, `scripts/lib/fleet_protocol.py:298` | „Audit vollständig" ersetzen durch Feldliste. Akteur-Hash am Kommando fordern, Aufbewahrung benennen. Nonce nicht im Klartext, höchstens Hash. |
| F-16 | Mittel | Schlägt ein Sync fehl, kommt nur „exited with code N" an. Das Ergebnis mit den letzten Zeilen wird bei `error` verworfen. „Ergebnis/Log zurück" gilt nur im Erfolgsfall. | `scripts/admin-server.py:9567`, `scripts/lib/fleet_client.py:1058` | Als Pflichtkorrektur aufnehmen: Ausgabe auch bei `error` übertragen (v15 IC-19 sieht das vor). |
| F-17 | Mittel | Nach `504` lässt sich der Zustand nicht abfragen, weil die Antwort keine `command_id` enthält. Spec und API-Referenz behaupten das Gegenteil. | `scripts/fleet-server.py:997`, `scripts/fleet-server.py:1097`; `docs/api/fleet-api-reference.md:232`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:81` | Als Fehler im Bestand vermerken; `command_id` additiv in den 504-Body. |
| F-18 | Mittel | „Enroll/Revoke/Rotate" sind keine Kommandos an Instanzen, sondern Offline-CLI bei gestopptem Server. Jedes neue Repo und jeder Widerruf kostet einen Ausfall des Hubs; Queue und Nonces im Speicher gehen verloren. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:79`; `scripts/fleet-server.py:1373`, `scripts/fleet-server.py:1521`, `scripts/fleet-server.py:505`, `docs/specs/2026-10-23-fleet-server-spec.md:933` | Aus der Verbliste nehmen. Als Betriebsgrenze nennen, Entscheidung E-7. |
| F-19 | Mittel | `refresh-models` ist ein Schreibkommando, fehlt aber in der `write:`-Regel der Spec. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:73`; `scripts/lib/fleet_protocol.py:46` | Unter `write: true` einordnen oder für den Connector weglassen. |
| F-20 | Mittel | „Merge" ist ungenau. Tatsächlich gelten 1–20 `set`/`delete`-Operationen gegen `base_sha256`, feste Positivliste, Sperrliste, Abbruch bei Kommentarverlust, höchstens fünf Backups. Werte von `ai-providers` und `model-overrides` werden inhaltlich nicht geprüft. | `scripts/lib/fleet_client.py:98`, `scripts/lib/fleet_client.py:941`, `scripts/admin-server.py:9597`, `docs/howto/fleet-server.md:1175` | Vorhandenen Vertrag (Basis-Spec IC-15) verlinken statt neu beschreiben. |
| F-21 | Mittel | `last_sync` ist nach CLI-Syncs veraltet. Existiert `sync-status.json`, gewinnt sie auch gegen eine jüngere `sync.log`. | `scripts/lib/fleet_client.py:742`, `docs/howto/fleet-server.md:417` | Feld als „letzter vom Dienst ausgelöster Lauf" beschreiben oder den jüngeren Zeitstempel anzeigen. |
| F-22 | Mittel | Telemetrie fehlt für Drift, Commit-PIN, eigenes Validate-Ergebnis, Agenten und Phase. Das Statusschema kennt nur Name, Präfix, Version, letzten Sync, Health, Provider, Schreibflag, Intervall und Modellkatalog. Das Pixel-Büro hat damit keine Agenten-Daten. | `scripts/lib/fleet_protocol.py:224`; `docs/specs/2026-12-28-fleet-host-connector-spec.md:33`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:103` | Auf vorhandene Felder kürzen. Phase 4 aus diesem Vorhaben herauslösen (E-9). |
| F-23 | Niedrig | `cap_drop: ALL` ist nicht Teil der bestehenden Härtung, der Rest schon. | `docker-compose.fleet.yml:12`, `Dockerfile` (Nutzer 10001); `docs/specs/2026-12-28-fleet-host-connector-spec.md:107` | Als Neuerung kennzeichnen, für den Server mitziehen. |

### C. Machbarkeit

| ID | Schwere | Befund | Beleg | Empfohlene Dokumentänderung |
|---|---|---|---|---|
| F-24 | Hoch | Lesen für N Repos in einem Prozess geht, Schreiben nicht. Die drei Schreib-Handler greifen auf Klassenattribute von `AdminRequestHandler` zu, die für genau ein Repo gesetzt sind. | Lesen: `scripts/lib/fleet_client.py:285`; Schreiben: `scripts/admin-server.py:9555`, `scripts/admin-server.py:9598`, `scripts/admin-server.py:9765` | Plan-Schritt „Handler an Repo binden" vor jedes Schreib-Feature setzen. Kein Import des Admin-Servers mit N Wurzeln. |
| F-25 | Hoch | Der Client widerruft sich selbst, wenn im Repo `fleet.enabled: true` fehlt. Eine reine Connector-Config reicht also nicht. Ein Commit, der den Block entfernt, sperrt die Instanz endgültig; danach ist ein neuer Token nötig. | `scripts/lib/fleet_client.py:462`, `scripts/lib/fleet_client.py:513`, `scripts/fleet-server.py:786` | Regel festlegen, wer aktiviert: Connector-Config. Für Connector-Betrieb kein automatisches Deregister. |
| F-26 | Hoch | Dateieigentum: Config-Write und Sync ersetzen Dateien per `os.replace`. Die neue Datei gehört der Container-UID, `project.yaml` erhält 0600. Bei UID 10001 kann der Host-Nutzer sie nicht mehr lesen (*Schluss*). | `scripts/admin-server.py:2238`, `scripts/admin-server.py:2255`, `scripts/lib/io.py:522` | Container mit UID/GID des Repo-Eigentümers. Folge: ein Connector nur für Repos desselben Eigentümers. |
| F-27 | Hoch | Eigenes Beispiel scheitert an eigener Regel: Ohne `.agent-meta` soll der Connector `agent-meta-missing` melden, das erste Beispiel-Repo ist aber agent-meta, das keins hat. Der Code löst beide Layouts bereits auf. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:34`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:63`; `scripts/admin-server.py:365` | Regel: erst `scripts/sync.py`, dann `.agent-meta/scripts/sync.py`; Fehler nur, wenn beides fehlt. |
| F-28 | Mittel | Das Image enthält kein `git` (*Schluss* aus dem Dockerfile, Basis `slim`). Ein echter Sync ruft `git` auf: Ignore-Prüfungen sowie `submodule add`/`clone`/`checkout` für Skills, also Netz und Änderungen am Index. Bei fremder UID verweigert `git` ohne `safe.directory`. | `Dockerfile:8`, `scripts/lib/io.py:775`, `scripts/lib/skills.py:387`, `scripts/lib/skills.py:434`, `scripts/lib/skills.py:506` | Voraussetzungen für `run` auflisten: `git`, `safe.directory` nur für gelistete Pfade, Egress, voller Repo-Mount mit `.git`. |
| F-29 | Mittel | Ein symbolisch verlinktes `.agent-meta` zeigt aus dem Mount heraus. Der Code nennt diesen Aufbau häufig. Bei Git-Worktrees gilt dasselbe für `.git` (*Schluss*). | `scripts/admin-server.py:2046` | Als nicht unterstützt festlegen und beim Start mit eigenem Fehlercode melden. |
| F-30 | Mittel | Prozessweite Zustände: Das Schreib-Gate erlaubt einen Schreibvorgang über alle Repos, ein Sync blockiert die übrigen bis zu 300 s mit `busy`. Der Katalog-Cache kennt nur Provider und Quelle, nicht das Repo: Repo B meldet Werte von Repo A. | `scripts/lib/fleet_client.py:86`, `scripts/admin-server.py:2382`, `scripts/lib/provider_catalog.py:781`, `scripts/lib/provider_catalog.py:830` | Gate je Repo plus Obergrenze je Host. Modellkatalog im Connector abschalten. |
| F-31 | Mittel | Läuft neben dem Connector noch der Client im Admin-Server mit demselben Token, verdrängen sich die Polls; Kommandos landen zufällig bei einem der beiden. | `scripts/fleet-server.py:1181`; Koexistenz gefordert: `docs/specs/2026-12-28-fleet-host-connector-spec.md:35` | „Beide Modi" präzisieren: je Repo genau einer. Sperrdatei oder Startprüfung fordern. |

Ergänzend: PyYAML ist im Fleet-Image vorhanden (`requirements-fleet.txt`), ein gepinntes `sync.py` startet also mit den Abhängigkeiten des Images, nicht mit denen des Repos. Ein `read_only`-Rootfs stört nicht, weil `sync.py` in Repo und Tmp-Sink schreibt; die Repo-Mounts müssen für `run` beschreibbar sein. Der Client braucht auch im Lesebetrieb ein beschreibbares `.meta-viz/` (`scripts/lib/fleet_client.py:309`).

### D. Sicherheit

| ID | Schwere | Befund | Beleg | Vorgeschlagene Minderung und Dokumentänderung |
|---|---|---|---|---|
| F-32 | Kritisch | Der Connector führt Repo-Code aus: Das gepinnte `sync.py` stammt aus dem Repo. Es läuft im selben Container wie alle anderen Repo-Mounts und die Zugangsdaten. Wer ein Repo kontrolliert, kann bei `validate` oder `run` alle Repos dieses Connectors lesen, beschreibbare ändern und sich gegenüber dem Hub als sie ausgeben. K1 benennt nur die Gegenrichtung: Hub schreibt in Kunden-Repos. | `scripts/admin-server.py:2397`, `scripts/admin-server.py:2551`; `docs/plans/2026-12-28-fleet-host-connector-decisions.md:23`, `docs/adr/0023-fleet-host-connector.md:34` | Ein Connector je Vertrauensbereich. Ausführung ist eine eigene Freigabe (`execute`), Default aus. Repos ohne Ausführung nur `ro`. **K1 insoweit wieder öffnen** (E-2). |
| F-33 | Kritisch | Schon der Heartbeat kann Repo-Code starten. Der Client liest für den Modellkatalog zuerst `config/ai-providers.yaml` aus dem Repo; dort lässt sich für den Laufzeit-Adapter ein beliebiger Programmpfad angeben, der als `<Pfad> models` startet. Ein zweiter Adapter ruft eine frei wählbare URL ab (SSRF). Im Admin-Server je Repo ist das unkritisch, im gemeinsamen Connector nicht. (*gelesen, nicht ausgeführt*) | `scripts/lib/fleet_client.py:813`, `scripts/lib/provider_catalog.py:449-461`, `scripts/lib/opencode_model_catalog.py:231-238`, `scripts/lib/provider_catalog.py:535` | Katalog im Connector ganz abschalten; das Statusfeld ist optional. Als Abnahmekriterium: Lesebetrieb startet keinen Subprozess. |
| F-34 | Hoch | `get-logs` und die Config-Leser folgen symbolischen Links. Ein Repo kann `sync.log` auf eine Datei eines Nachbar-Repos oder auf die Token-Datei zeigen lassen; der Inhalt geht nur musterbasiert geschwärzt an den Hub. Auch `.meta-viz` als Link lenkt Schreibzugriffe um. | `scripts/lib/fleet_client.py:765`, `scripts/lib/fleet_client.py:1079`, `scripts/lib/fleet_client.py:290`; Vorbild ohne Links: `scripts/lib/fleet_protocol.py:121` | Pfade vor jedem Zugriff auflösen und gegen die Repo-Wurzel prüfen, Öffnen mit `O_NOFOLLOW`. Test mit Link auf Token-Datei. |
| F-35 | Hoch | Wird der Hub übernommen, sind alle schreibfreigegebenen Repos betroffen. Die Nonce prüft nur der Server, der Connector kann eine echte Bestätigung nicht erkennen. Das Write-Token ist optional. Grenze bleiben die lokale Freigabe, die Positivliste und die Sperrliste. | `scripts/fleet-server.py:1773`, `scripts/lib/fleet_client.py:557`, `scripts/lib/fleet_client.py:934` | Lokales `write:` bleibt maßgeblich und darf nie vom Hub änderbar sein. Write-Token für Connector-Betrieb zur Pflicht machen. |
| F-36 | Mittel | `expected-origin` beweist nichts: Der Wert steht in `.git/config` des Repos. Er schützt gegen Fehlkonfiguration, nicht gegen ein bösartiges Repo. Zudem kann die URL Zugangsdaten tragen; die Schwärzung erkennt nur `user:pass@`, nicht `token@`. | `docs/specs/2026-12-28-fleet-host-connector-spec.md:43`; `scripts/lib/redaction.py`, Muster „URL-embedded basic-auth" | Als Schutz vor Verwechslung beschreiben. Vor dem Melden den Teil vor `@` immer entfernen. |
| F-37 | Mittel | Es gibt keinen Zugriff je Repo oder Owner. OIDC-Rollen gelten global in drei Stufen; `owner`/`org` existiert im Code nicht. „Filter für Tokens und Revoke" ist damit nur Anzeige. | `scripts/lib/fleet_auth.py:66`, `scripts/fleet-server.py:914`; `docs/specs/2026-12-28-fleet-host-connector-spec.md:50` | `owner` in der ersten Lieferung weglassen oder klar als Anzeige-Label führen. Rechte je Owner als eigenes Thema. |
| F-38 | Niedrig | Wiederverwendung einer Nonce ist gelöst: einmalig, 60 s, gebunden an Instanz, Kommandotyp und Args. Weil `inst_…` eindeutig ist, deckt das Host und Repo mit ab. Nicht gebunden ist der bestätigende Nutzer. | `scripts/fleet-server.py:1688`, `scripts/fleet-server.py:1740` | Formulierung „host + repo" durch „`instance_id`" ersetzen; keine Neuentwicklung. |

`get-config` ist durch eine Positivliste begrenzt und schwärzt den Rest (`scripts/lib/redaction.py`, `CONFIG_VIEW_ALLOWLIST`); das Restrisiko liegt bei `get-logs` (Basis-Spec R-3, `docs/specs/2026-10-23-fleet-server-spec.md:925`). Lieferkette: Für ein Connector-Image gibt es noch keinen Release-Weg; Basis-Pin, Hash-Installation und Scan des Fleet-Images (`Dockerfile:5`, `.github/workflows/release-gate.yml:118`) sind übertragbar.

### E. Verhältnis zu v15

| ID | Schwere | Befund | Beleg | Empfohlene Dokumentänderung |
|---|---|---|---|---|
| F-39 | Hoch | v15 D17/IC-16 plant einen eigenständigen Client-Dienst je Repo und streicht den Hook im Admin-Server. Die Connector-Spec verlangt, dass genau dieser Modus unverändert bleibt. Beide bauen denselben Prozess, einmal für ein Repo und einmal für N. Keines der Dokumente erwähnt das andere. | v15 §Entscheidungsregister D17, §IC-16; `docs/specs/2026-12-28-fleet-host-connector-spec.md:35`, `docs/specs/2026-12-28-fleet-host-connector-spec.md:113` | Ein Dienst mit einer Repo-Liste; ein Eintrag = v15-Fall. Entscheidung E-1. |
| F-40 | Hoch | v15 ist in Teilen überholt. Es setzt voraus, dass keine Fleet-Implementierung existiert, will Pflichtfelder in `fleet-status-v1` und schlägt Rev. 1.5 vor. Die Basis-Spec steht bei Rev. 1.8, F1/F2 sind umgesetzt, Env-Tokens (v15 A16) sind abgeschafft. Neue Pflichtfelder würden heute alle älteren Clients abweisen. | v15 Kopf, §A14, §A16, §A18; `docs/specs/2026-10-23-fleet-server-spec.md:5`, `docs/specs/2026-10-23-fleet-server-spec.md:34`, `scripts/lib/fleet_protocol.py:273` | v15 nicht als Grundlage zitieren, sondern einzelne Teile als Delta zu Rev. 1.8 übernehmen (E-8). |

**Umsetzungsstand v15 auf `main`:** Von D13–D18 ist nichts umgesetzt; `fleet-client.py`, `fleet-mcp.py`, `read-depth`, `run-check`, `get-errors` und Pending Actions kommen in `scripts/`, `config/`, `tests/` und `docs/` nicht vor. Umgesetzt ist, was v15 aus Rev. 1.4 unverändert übernimmt: Enrollment, Token, Pinning, Registry, Write-Gates, `put-config`. Der Branch enthält nur diese eine zusätzliche Datei, keinen eigenen v15-Plan und kein ADR. Er liegt einen Commit vor und 1516 Commits hinter `origin/main`; ein PR existiert nicht.

| v15-Teil | Für den Connector |
|---|---|
| D17 / IC-16 Client-Dienst | Voraussetzung. Gemeinsam bauen, nicht doppelt. PID-Verwaltung entfällt im Container (`run` im Vordergrund). |
| A15 / IC-19 `run-check` | Wiederverwenden, löst F-09 und F-16. Nicht nötig für die erste Lieferung. |
| D13 `read-depth` | Später. Erste Lieferung bleibt bei der festen Positivliste. |
| A10 Import von `admin-server.py` | Vermeiden: ein Repo je Prozess (F-24), Datei hat 10217 Zeilen. |
| D15 / IC-17 / IC-18 MCP und Pending Actions | Unabhängig, liegt am Hub. Nicht im Connector nachbauen. |
| D14 gestaffelte Write-Allowlist | Verkleinert den heutigen Default; wäre eine Verhaltensänderung. Getrennt entscheiden. |

**Reihenfolge:** v15-Teile entscheiden, dann Client-Dienst mit Repo-Liste (lesend), dann Lock und repo-gebundene Handler, dann `run-check`, danach Schreiben, zuletzt Host-Scope und Rechte je Owner.

### F. Lücken

| ID | Schwere | Befund | Beleg | Empfohlene Dokumentänderung |
|---|---|---|---|---|
| F-41 | Mittel | Lebenszyklus und Grenzen fehlen: Stopp während eines Syncs (Threads sind Daemons, Wartezeit 1 s, Sync bis 300 s), fehlender Mount, ungültiger Eintrag unter N, Änderung der Repo-Liste, Hub nicht erreichbar. Die Registry fasst 256 Einträge einschließlich widerrufener; aufgeräumt wird nie. Über acht gleichzeitige, noch nicht authentisierte Verbindungen je Quell-IP schließt der Server (Startspitze ab etwa fünf Repos, *Schluss*). | `scripts/lib/fleet_client.py:321`, `scripts/lib/fleet_client.py:332`, `scripts/fleet-server.py:187`, `scripts/fleet-server.py:1295` | Fehlertabelle je Fall. Ein defektes Repo darf die übrigen nicht stoppen. Gestaffelter Start. |
| F-42 | Mittel | Datenmodell, Migration und Kompatibilität fehlen. Der Server lädt nur exakt `fleet-registry-v1`; ein Schemawechsel verhindert die Rückkehr zur alten Version. Unbekannte Felder innerhalb eines Eintrags bleiben dagegen erhalten. Der Client wertet die gemeldete Protokollversion nicht aus. | `scripts/fleet-server.py:366`, `scripts/fleet-server.py:371`, `scripts/fleet-server.py:263`, `scripts/lib/fleet_client.py:469` | Nur additive, optionale Felder. Regel: älterer Client an neuem Server und umgekehrt muss funktionieren, je ein Test. |
| F-43 | Niedrig | Abnahmekriterien sind teils nicht messbar: „Audit complete", „UI zeigt konsistente Zustände", „Timeouts/Fehler sauber gemeldet", „keine offenen P0/P1". | `docs/specs/2026-12-28-fleet-host-connector-spec.md:123`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:59`, `docs/plans/2026-12-28-fleet-host-connector-plan.md:17` | Ersetzen durch prüfbare Aussagen, Vorschläge unten. |

Beispiele für messbare Kriterien:

- Zwei Repos in einer Config erscheinen innerhalb von zwei Heartbeat-Intervallen als `online`; ein nicht gelistetes Repo im selben Verzeichnis erscheint nie.
- `revoke` für Repo A: nächster Request von A liefert 403, Repo B bleibt `online`.
- Im Lesebetrieb startet der Connector keinen Subprozess und ändert außerhalb von `.meta-viz/` keine Datei (Hash-Vergleich vorher/nachher).
- `sync.log` als Link auf die Token-Datei: `get-logs` liefert keine Zeile daraus.
- Ein nicht lesbares Repo erzeugt einen Fehler für dieses Repo; die übrigen senden weiter.

Beobachtbarkeit: Der Connector braucht einen eigenen Zustand (Container-Healthcheck, Log auf stdout). Ein Healthcheck für einen Dienst ohne eingehenden Port ist nicht beschrieben.

### Kleinste sinnvolle Lieferung

**Vorschlag:** lesender Client-Dienst mit expliziter Repo-Liste, ohne Protokoll- und Serveränderung.

- **Vorhanden:** `FleetClient(root, settings)` hält Token, Threads und Audit je Instanz; ohne `write_handlers` startet kein Schreib-Thread (`scripts/lib/fleet_client.py:318`). Jedes Repo behält seine `inst_…` und seinen Token. Einzelwiderruf, Inventar, Health, `get-logs` und `get-config` funktionieren damit am bestehenden Dashboard.
- **Neu nötig:** kleiner Einstiegspunkt, Config-Loader für die Liste, vier Änderungen am Client: Aktivierung aus der Connector-Config statt Selbst-Widerruf (F-25), Modellkatalog abschaltbar (F-33), Pfadprüfung gegen Links (F-34), genau ein Client je Repo (F-31). Dazu Compose-Datei, Tests, Howto.
- **`write: true` in dieser Stufe:** nicht anbieten; Start mit klarem Fehler abbrechen.

| Zurückstellen | Grund |
|---|---|
| `trigger-sync`, `put-config`, `refresh-models` über den Connector | F-10, F-11, F-24, F-26, F-32 |
| `host_id`, Host-Credential, Claims | Kein Bedarf, solange Tokens je Repo bestehen; ein Host-Token vergrößert den Schaden bei Verlust |
| mTLS, Device-Attestation | Kein Code vorhanden; TLS endet im dokumentierten OIDC-Betrieb am Proxy (`deploy/fleet/docker-compose.oidc.yml:4`), Client-Zertifikate erreichten den Server nicht |
| Eigener Log-Ringpuffer | `get-logs` liest bereits die letzten 64 KiB aus `sync.log` (`scripts/lib/fleet_client.py:760`); K3 ist damit erfüllt |
| `owner`/`org`-Filter | F-37 |
| Windows-Pilot | Nach Linux; Dateirechte der Token-Datei werden dort nur gewarnt (`scripts/lib/fleet_protocol.py:142`), `flock` fehlt |
| Pixel-Büro | F-22 |
| Batch-Aktionen, zentrale Logs | Kein belegter Bedarf |

Unabhängig davon lohnen zwei kleine Korrekturen im Bestand: F-16 und F-17.

### Offene Entscheidungen des Nutzers

| Nr. | Frage | Optionen | Empfehlung |
|---|---|---|---|
| E-1 | Connector und v15-Client-Dienst: ein Baustein oder zwei? | **A** Ein Dienst mit Repo-Liste, Hook im Admin-Server bleibt vorerst: kein Doppelbau, aber Übergangszeit mit zwei Startwegen. **B** Wie A, Hook sofort entfernen (v15 D17): sauber, bricht bestehende Nutzer. **C** Getrennt: doppelter Code. | A |
| E-2 | K1 für die **Ausführung** wieder öffnen? | **A** Alle Repos in einem Connector: einfach, F-32 bleibt offen. **B** Ein Connector je Vertrauensbereich: echte Grenze, mehr Container. **C** Fremd-Repos nur lesend: kein Schreibnutzen dort. | B; fremde Repos ohne eigene Instanz wie C. K1 bleibt für Metadaten und Gates bestehen. |
| E-3 | Wie wird „`validate` immer" umgesetzt? | **A** Gates auch für `validate`: kein Code, C wird eingeschränkt. **B** Diagnose-Klasse nach v15 `run-check`, ohne Testrepo-Sync: erfüllt C, braucht Protokolländerung und Ausführungsfreigabe. | B, aber nach der ersten Lieferung; bis dahin A |
| E-4 | Vertrauensanker für TLS? | **A** Pin wie heute: vorhanden, Pflege bei jedem Zertifikatswechsel. **B** CA-Prüfung zusätzlich: passt zu Auto-Renewal, neuer Sicherheitscode. **C** mTLS: stärker, Zertifikatsverwaltung nötig. | A; B nur, wenn der Hub automatisch erneuerte Zertifikate nutzt |
| E-5 | Tokens je Repo oder ein Host-Credential? | **A** Je Repo: granularer Widerruf ohne Serveränderung, mehr Dateien. **B** Host-Credential: einfacheres Onboarding, größerer Schaden, neues Datenmodell. | A |
| E-6 | Wer entscheidet über Aktivierung und Schreibfreigabe? | **A** Repo (`fleet:`-Block): wie heute, jedes Repo muss geändert werden. **B** Connector-Config: zentral je Host. **C** Lesen über B, Schreiben nur, wenn beide zustimmen. | C |
| E-7 | Tokens ausstellen und widerrufen ohne Hub-Stopp? | **A** Offline belassen: kein neuer Angriffsweg, Ausfall je Änderung. **B** Admin-Endpunkte: kein Ausfall, neue Angriffsfläche. Berührt #1718. | A für den Piloten, B vor breitem Rollout |
| E-8 | Was wird aus v15? | **A** Einzelne Teile als Delta zu Rev. 1.8 übernehmen, Entwurf als ersetzt kennzeichnen. **B** Vollständig anheben: viel Aufwand, MCP inklusive. **C** Liegen lassen: Widersprüche bleiben. | A |
| E-9 | Pixel-Büro (K4) in diesem Vorhaben? | **A** Herauslösen in eigene Spec. **B** Behalten, dann Telemetrie für Agenten mitplanen. | A; die Datenquellen-Entscheidung K4 bleibt |

**Getroffene Entscheidungen:** M, L, K3, K4, W in der Fassung K2 und der Git-Weg bleiben unberührt. Wieder zu öffnen ist nur K1, beschränkt auf Codeausführung (F-32, E-2). Entscheidung C bleibt als Ziel, braucht aber eine Umsetzungsentscheidung (E-3).

### Issues

- **#1718 (offen):** Helfer für Token-Ausgabe und Anbindung einer Instanz, keine Kommentare. Überschneidet sich mit dem Onboarding des Connectors. Die dort beschriebenen Schritte fallen je Repo an; der Helfer sollte die Repo-Liste als Ziel kennen.
- **#1720 (offen):** Status laufender Agenten im Hauptchat; mögliche Datenquelle für das Pixel-Büro, sonst unabhängig.
- **Kein Issue zum Host-Connector oder Hub gefunden.** PR #1786 kündigt ein Tracking-Issue an; Plan Zeile 116 nennt es als nächsten Schritt.

## Evidenz

### Behauptungen über den Bestand

| Behauptung | Urteil | Beleg |
|---|---|---|
| Routen enroll, heartbeat, poll, ack, deregister | WAHR | `scripts/fleet-server.py:768` |
| `/api/instances`, `/api/commands` | WAHR (Kommandos über `/api/instances/<id>/commands`) | `scripts/fleet-server.py:812` |
| `get-logs`, `get-config` lesend, ohne Write-Token | WAHR; Rolle Operator nötig | `scripts/lib/fleet_protocol.py:44`, `scripts/fleet-server.py:974` |
| `get-logs` aus Ringpuffer | FEHLT; liest feste Dateien `sync.log` und `.meta-viz/admin-server.log` | `scripts/lib/fleet_client.py:52` |
| `put-config` | WAHR, als Operationen (F-20) | `scripts/admin-server.py:9577` |
| `trigger-sync validate` und `run` | WAHR | `scripts/admin-server.py:9543` |
| `validate` ohne Schreibfreigabe möglich | FALSCH | F-09 |
| `validate` ist lesend | FALSCH | F-10 |
| `refresh-models` | WAHR, Schreibkommando | `scripts/admin-server.py:9634` |
| enroll/revoke/rotate als feste Verben | FALSCH für Kommandos, nur CLI | F-18 |
| Gate-Reihenfolge Write-Token, `allow_remote_write`, Liveness, Nonce | WAHR; Write-Token nur, wenn konfiguriert | `scripts/fleet-server.py:1761` |
| `allow_remote_write` aus letztem Heartbeat | WAHR; der Client prüft zusätzlich frisch aus der Datei | `scripts/lib/fleet_client.py:527` |
| `409 instance_offline` | WAHR; `stale` ist erlaubt | `scripts/fleet-server.py:989`, `scripts/fleet-server.py:1797` |
| Nonce einmalig, 60 s | WAHR | `scripts/fleet-server.py:75`, `scripts/fleet-server.py:1740` |
| Nonce an Host + Repo + Typ + Args gebunden | TEILWEISE: an `instance_id` + Typ + Args | `scripts/fleet-server.py:1688` |
| `504 command_timeout` | WAHR nach 20 s | `scripts/fleet-server.py:74` |
| Abfrage per `command_id` nach 504 | FALSCH für den Aufrufer | F-17 |
| Audit mit host, repo, actor, command, nonce, ts | TEILWEISE: `ts`, Instanz, Kommando; Akteur unspezifisch, Rest fehlt | F-15 |
| Audit ohne Geheimnisse | WAHR für bekannte Muster | `scripts/lib/fleet_protocol.py:322` |
| Widerruf und Rotation je Repo | WAHR, offline | `scripts/fleet-server.py:1501`, `scripts/fleet-server.py:1521` |
| Widerruf und Rotation je Host | FEHLT | kein Host im Datenmodell, `scripts/fleet-server.py:197` |
| `host_id`, `repo_id`, `kind: host-connector` | FEHLT | `scripts/fleet-server.py:195` |
| OIDC fail-closed (Issuer, Audience, JWKS) | WAHR; statischer Admin-Token bleibt per Default zusätzlich gültig | `scripts/lib/fleet_auth.py:219`, `scripts/fleet-server.py:1607` |
| mTLS | FEHLT | `scripts/fleet-server.py:1325` |
| „Env-Tokens werden ignoriert" | WAHR | `scripts/admin-server.py:9502` |
| TLS-Pflicht außerhalb Loopback | WAHR, Server und Client | `scripts/fleet-server.py:1580`, `scripts/lib/fleet_client.py:161` |
| CA-Datei oder System-Trust | FALSCH | F-13 |
| Token-Dateien 0600, State-Verzeichnis 0700 | WAHR | `scripts/lib/fleet_protocol.py:141`, `scripts/fleet-server.py:126` |
| Backup vor Config-Write | WAHR, mit Zeitstempel, 0600 | `scripts/admin-server.py:2271` |
| Schema-Validierung | TEILWEISE: geänderte, freigegebene Abschnitte | `scripts/admin-server.py:8300` |
| Lock je Repo | FEHLT | F-11 |
| `status.last_sync` | WAHR mit Einschränkung | F-21 |
| `owner`/`org` | FEHLT | F-37 |
| `expected-origin` | FEHLT | kein Treffer in `scripts/` |
| `name_mismatch` nur Anzeige | WAHR | `scripts/fleet-server.py:392` |
| Container: non-root, `read_only`, tmpfs, `no-new-privileges` | WAHR | `docker-compose.fleet.yml:12`, `Dockerfile` |
| `cap_drop ALL` | FEHLT | F-23 |
| `repo-containment` schützt den Sync | FALSCH | F-12 |
| Kein zentraler Ort für Inventar, Logs, Config, Sync | FALSCH | F-08 |

### Vorgehen

Gelesen wurden die vier Dokumente vollständig, der Fleet-Server, Client und Protokoll vollständig, vom Admin-Server die Fleet-Einbettung, `ConfigManager`, `SyncExecutor` und die Config-Validierung. `sync.py` und seine Module wurden gezielt für `validate`, Git-Aufrufe, Schreibwege und Wurzelerkennung gelesen. Issues und PRs wurden nur lesend abgefragt.

## Nicht geprüft

- Nichts wurde ausgeführt: keine Tests, kein Server, kein Container, kein Sync. F-26, F-28, F-33 und F-34 sind aus dem Code gelesen und sollten im Pilot mit einem kleinen Test bestätigt werden.
- Verhalten unter Docker Desktop, WSL2, Windows und macOS, einschließlich Dateisperren über Bind-Mounts.
- Ob ältere, in Repos gepinnte `sync.py`-Versionen im Container laufen; betrachtet wurde nur der aktuelle Stand.
- `docs/ui/fleet-ui.html` und die Fleet-Tests nur auszugsweise; keine Aussage zur Testabdeckung.
- `scripts/lib/fleet_auth.py` nur für Ablauf, Rollen und Fehlercodes; keine Prüfung der Kryptografie.
- Plugins und Hooks, die ein Sync zusätzlich starten könnte, wurden nicht einzeln verfolgt.
- v15: Entscheidungen, Interface-Verträge und Plan-Zuschnitt gelesen, die internen Abläufe von IC-17 und IC-18 nur in den Eckpunkten.
- Zahl realer Repos je Host und tatsächliche Netztopologie des geplanten Betriebs; davon hängen E-2, E-4 und E-7 ab.
- Aufwandsangaben in Plan §7; der Plan nennt keine Grundlage dafür.
