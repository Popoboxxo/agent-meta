# Intent-Routing Etappen 2 bis 9: Fortsetzungsnotiz

> Status: DRAFT. Nur für die Pause. Vor dem PR löschen, sobald alles übertragen ist.

## Stand

| Teil | Stand |
|---|---|
| Übersicht | Teil 1 fertig, alle Zeilen „Teil 2“ offen |
| Etappen 2, 3, 4, 5 | geschrieben, nicht reviewt |
| Etappe 6a | geschrieben, nicht reviewt |
| V1 bis V3 (Vorab-PRs) | 14 Tasks in Kurzform, Testcode nicht ausformuliert |
| Etappen 6b, 6c, 7, 8a, 8b, 9 | nicht begonnen |

## Offene Arbeit, in dieser Reihenfolge

1. Pläne 6b, 6c, 7, 8a, 8b, 9 schreiben, Muster und Interfaces wie in den vorhandenen Plänen.
2. V1 bis V3: Testcode ausformulieren, Task-Übersicht ergänzen.
3. Übersicht füllen: Zeilen „Teil 2“, AC-Zuordnung 6a bis 9, Nutzeranforderungen, Wellen, OE-13 ff., VE-1 bis VE-5, Link auf den Plan für V1 bis V3.
4. Korrekturen:
   - Übersicht, Zeile 103: „bricht erst unter 1280 px um“ wird „bricht erst ab 900 px Breite und darunter um“.
   - Etappe 5, Zeilen 54 und 286: `promptfooconfig.yaml` wird `promptfooconfig.generated.yaml`.
   - Etappe 5, Zeile 545: Halbsatz ab „; ob `promptfooconfig.yaml`“ streichen.
5. Unabhängiges Review durch `concept-reviewer`, Blocker und Major beheben.
6. `docs/INDEX.md` nachziehen, diese Datei löschen, Commit, Push, PR gegen `main` ohne Merge, CI prüfen.

## Vorgemerkte Punkte für die fehlenden Pläne

- **6b:** „C3/C4“ ohne Klassennamen im Code als „über dem Framework-Standard“ definieren. Zu OE-10: `refactoring-specialist` ist dann über `refactor/implement` nur bei L und XL mit C2 erreichbar.
- **7:** AC-27 verlangt alle `not_for` der Tabelle, IC-10 lässt sie bei knappem Budget weichen. Empfehlung: erst Texte kürzen, sonst den Nutzer fragen. Rund 70 Rollen fehlt ein englisches Beispiel (Schätzung).
- **8a und 8b:** AC-45 gegen den Stand vor 8a messen. Für den Kommentarschutz `_finish_checked_save` wiederverwenden.
- **9:** `run_role_routing_eval.py --approval yes` startet heute ohne Hash. `provider-opencode.sh` beendet per PID-Vergleich auch fremde, neu gestartete `opencode`-Prozesse.

## Entscheidungen, die noch in die Übersicht müssen

| Nr. | Thema | Empfehlung |
|---|---|---|
| OE-13 | `RoutingModel` braucht `security_roles` für die Reihenfolge | ergänzen |
| OE-15 | AC-61 auf 6a und 8b aufteilen | ja |
| OE-16 | Alle fünf Review-Spezialisten sind in diesem Repo inaktiv, ab 6a warnt jeder Sync | hinnehmen, `security-auditor` als eigener Auftrag |
| VE-1 | #1878: linke Spalte scrollt oder Umbruch | scrollt |
| VE-2 | #1857: Kommentarverlust | Kommentar geht mit, 409 lossy |
| VE-3 | R-07: Umfang der Meldung | nur Tippfehler mit ähnlichem Namen |
| VE-4 | #1880: gültige Rundenzahl | Ganzzahl ab 1, keine Obergrenze |
| VE-5 | #1876: Speichern mit Nicht-Text-Schlüssel | 200 statt 400 |

OE-14 ist nicht vergeben. Die Begründungen zu OE-13, OE-15 und OE-16 stehen im Plan 6a.
