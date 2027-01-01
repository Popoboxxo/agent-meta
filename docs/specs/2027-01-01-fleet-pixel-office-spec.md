# Fleet Live-Ansicht („Pixel-Büro“) — Spec

> Status: Entwurf (DRAFT)
> Datum: 2027-01-01
> Trace-Anker: `spec-id: SPEC-fleet-pixel-office`
> Herkunft: E-9 und K4 in `docs/plans/2026-12-28-fleet-host-connector-decisions.md`
> Baut auf: `docs/specs/2026-12-28-fleet-host-connector-spec.md` (Identität, Gruppierung)
> Grob angedacht, „irgendwann“. Kein Umsetzungsplan, kein Termin.

## Problem

Der Fleet-Server zeigt Instanzen als Tabelle. Gewünscht ist eine live Darstellung aller Repos, wartbar und erweiterbar.

## Ziel

Eine reine Lese-Ansicht im Fleet-Server, die alle Repos als Szene darstellt und Zustandswechsel sichtbar macht.

## Nicht-Ziele

- Steuern aus der Ansicht (keine Kommandos, kein Schreiben).
- Inhalte: keine Logs, Config, Prompts, Diagnose-Details, Dateinamen.
- QA-, Langfuse-, Influx- und Host-Last-Quellen (K4).
- Fremde Spielgrafiken, Sprites, Schriften oder Sounds. Nur eigene Assets mit dokumentierter Herkunft.
- Verlauf und Statistik über die Zeit.
- Noch nicht freigegebene (`pending`) Repos: Sie stehen nur in `GET /api/hosts`, nicht in `/api/instances`, und fehlen deshalb in der Ansicht.

## Bestand (im Code geprüft)

| Vorhanden | Beleg |
|---|---|
| `GET /api/instances`: je Instanz Name, `instance_id`, Zustand, Liveness, letzter Heartbeat, letzter Status | `scripts/fleet-server.py`, `Registry.instances_view` |
| Status: Version, `last_sync`, `health`, Provider, Schreibflag, Intervall, Modellkatalog | `scripts/lib/fleet_protocol.py`, `fleet-status-v1` |
| Live-Aktualisierung: Polling alle 5 s | `docs/ui/fleet-ui.html`, `POLL_MS` |
| Serverseitiges Audit | `<state-dir>/audit.log`, über `/api` nicht abrufbar |

| Fehlt | Folge |
|---|---|
| Ereignis-Feed (SSE wurde abgelehnt, Basis-Spec D9) | Ereignisse aus Schnappschüssen ableiten |
| Agenten-Telemetrie (F-22) | „Agenten“ aus K4 sind nicht darstellbar |
| Verlauf; die Registry hält nur den letzten Status | keine Rückschau; Wechsel zwischen zwei Polls gehen verloren |
| Kommando-Liste (nur Abfrage je `command_id`) | laufende Kommandos fremder Nutzer sind unsichtbar |
| `host`, `repo`, `owner`, `org` | kommen mit Stufe 1 des Connectors |

## Interface Contracts

Drei Schichten, jede nur von der darunterliegenden abhängig:

```text
Telemetrie (/api/instances) → Adapter → Zustandsmodell → Renderer
```

### IC-1 Adapter: Schnappschuss → Ereignisse

Vergleicht zwei Schnappschüsse. Einzige Stelle, die das Fleet-Format kennt. Ein späterer Server-Feed ersetzt nur den Adapter.

```json
{"v": 1, "ts": "<server_time>", "type": "liveness_changed",
 "instance_id": "inst_…", "data": {"from": "online", "to": "stale"}}
```

Typen in v1: `instance_added`, `instance_removed`, `state_changed` (Registry-Zustand), `liveness_changed`, `health_changed`, `sync_finished` (neuer `last_sync.timestamp`), `version_changed`. Unbekannte Typen und Felder werden ignoriert. `v` steigt nur bei inkompatiblen Änderungen.

### IC-2 Zustandsmodell

Reine Funktion `apply(model, event) -> model`, ohne DOM und Netz. Struktur:

```text
owner → [org] → server (host.id) → repo (instance_id)
repo = {label, state, liveness, health, last_sync_exit, version, activity}
```

Einträge mit `state` `revoked` oder `expired` werden nicht gezeichnet. Sie bleiben in `/api/instances` und stünden sonst dauerhaft als „offline“ da.

Identität ist `instance_id`, wie in der Connector-Spec IC-11: Dasselbe Repo auf zwei Servern sind zwei Einträge. `owner` ist der oberste Namensraum (Person oder Firma/Organisation), `org` eine optionale Untergruppe: Ohne `org` entfällt die Ebene (owner → server → repo), auch neben Repos desselben `owner` mit `org`. Fehlender `owner` oder Server: „ohne Angabe“. `activity` ist reserviert und bleibt leer, bis es Agenten-Telemetrie gibt.

### IC-3 Renderer

```text
render(model, mapping, target) -> void
```

Renderer sind austauschbar (Pixel-Szene, Kachelraster, die vorhandene Tabelle als Rückfall). Sie lesen nur das Modell und kennen weder API noch Ereignisformat.

### IC-4 Zuordnung Zustand → Sprite als Daten

```json
{"version": 1,
 "rules": [{"when": {"liveness": "offline"}, "sprite": "desk_empty"},
           {"when": {"health": "error"}, "sprite": "desk_alarm"}],
 "default": "desk_idle"}
```

Erste passende Regel gewinnt. Neue Zustände oder Themes brauchen Daten, keinen Code. Fehlendes Sprite → `default`.

### IC-5 Sicherheit

- Nur die Metadaten aus `/api/instances`; Rolle und Token wie beim Dashboard.
- Namen, `owner`, `org` sind Selbstauskunft: nur als Text ausgeben (`textContent`, Canvas-Text).
- Keine externen Ressourcen. Die CSP erlaubt heute nur Inline-Skripte und `data:`-Bilder (`scripts/fleet-server.py`, `CSP`).

## Datenfluss

`/api/instances` (Polling) → Adapter → Ereignisse → Modell → Renderer. Nichts wird persistiert; nach einem Reload entsteht das Modell aus dem ersten Schnappschuss.

## Skalierung

Auslegung: 256 Instanzen, die weder widerrufen noch abgelaufen sind (Registry-Grenze), also etwa 20 Hosts mit mehr als 10 Repos. Gruppen sind einklappbar und zeigen eingeklappt den schlechtesten Zustand. Nur geänderte Einträge werden neu gezeichnet. Ein Poll je Browser, kein Zusatzverkehr je Instanz.

## Stufen (grob)

| Stufe | Inhalt | Serveränderung |
|---|---|---|
| P1 | Adapter, Modell, Kachel-Renderer | Auslieferung nach P-1; bei A Route `/office`, CSP `script-src 'self'`, Image |
| P2 | Pixel-Renderer, eigene Sprites, Zuordnung als Daten | Auslieferung der Assets |
| P3 | Ereignis-Feed statt Schnappschuss-Vergleich | ja |
| P4 | Agenten-Aktivität | Protokoll und Telemetrie; mögliche Quelle laut Audit: #1720 |

## Was Connector-Stufe 1 liefern muss

Damit nichts umgebaut wird, genügt, was dort ohnehin vorgesehen ist:

- stabile `instance_id` je (Host, Repo-Eintrag),
- `host.id`, `host.name`, `repo` in `fleet-instances-v1`,
- `owner`, `org` im Status,
- nur additive Felder, unbekannte werden ignoriert.

Nichts davon erweitert Stufe 1, und keine Nutzerentscheidung ist dafür nötig. Für P1 ist zu beachten: `script-src` erlaubt keine eigenen Skriptdateien, und das Image kopiert aus `docs/ui` nur `fleet-ui.html` (`Dockerfile`).

## Acceptance Criteria

1. Zwei Schnappschüsse mit geänderter Liveness ergeben genau ein `liveness_changed`; ein unbekanntes Feld ändert nichts.
2. Gleiches Repo auf zwei Hosts erscheint zweimal, unter dem jeweiligen Server; ohne `org` entsteht keine Organisationsebene.
3. Eine neue Regel in der Zuordnung ändert die Darstellung ohne Codeänderung.
4. Ein Renderer lässt sich tauschen, ohne Adapter oder Modell zu ändern.
5. Die Ansicht fordert nur `/api/instances` an und zeigt keine Log- oder Config-Inhalte.
6. 256 Instanzen werden innerhalb eines Poll-Intervalls aktualisiert.
7. Jedes Asset hat eine dokumentierte eigene Herkunft.

## Offene Fragen + Risiken

Vor Beginn zu entscheiden, blockieren den Connector nicht.

| Nr. | Frage | Optionen | Empfehlung |
|---|---|---|---|
| P-1 | Auslieferung | **A** eigene Seite `/office` mit mehreren Dateien (CSP `script-src 'self'`). **B** alles in `fleet-ui.html`: CSP bleibt, Datei wird unwartbar. | A |
| P-2 | Darstellung | **A** DOM/CSS-Sprites: zugänglich, wenig Code. **B** Canvas: flüssiger, eigene Textalternative nötig. | A, Canvas als späterer Renderer |
| P-3 | Agenten-Aktivität | **A** ohne, bis Telemetrie existiert. **B** Telemetrie zuerst bauen. | A |

Risiko: Kurze Zustandswechsel zwischen zwei Polls sind bis P3 unsichtbar.

## Trace-Anker

`spec-id: SPEC-fleet-pixel-office`
