# Report-Contract (Analyse-/Audit-Berichte)

> Lazy-Regel (Skill-Kanal): Body nur bei Bedarf per `Read` laden.

Verbindlicher Mindestvertrag für **abgelieferte** Analyse- und Audit-Berichte
(Issue #1278). Ein Bericht ist ein Deliverable: ein leeres Skelett darf nicht
wie ein fertiger Bericht aussehen. Der Vertrag prüft **Form, nicht Wahrheit** —
er bewertet keine Aussage eines Berichts.

Normative Umsetzung: `scripts/lib/consistency/report_content.py`
(`check_report_completeness`). Skelett:
`templates/reports/analysis-report.template.md`.

## Geltungsbereich

Die Prüfung scannt rekursiv `*.md` unter den von der artifact-locations-Matrix
aufgelösten Pfaden der Klassen `analysis` und `audits`
(`docs/analysis`, `docs/audits` als eingebaute Defaults). Übersprungen werden
`index.md`/`INDEX.md`, `README.md`, Pfade auf `legacy[]`/`unmanaged[]` und
Nicht-`.md`-Dateien. Ist die Matrix deaktiviert oder nicht auflösbar, wird auf
`docs/analysis` + `docs/audits` zurückgefallen (eine stderr-Notice, kein
Abbruch).

## Status-Kopf

Innerhalb der **ersten 20 Zeilen** muss stehen:

```markdown
> Status: WIP
```

oder

```markdown
> Status: ABGESCHLOSSEN (2026-12-08)
```

- Werte: `WIP` | `ABGESCHLOSSEN`; `FINAL` wird als Alias für `ABGESCHLOSSEN`
  akzeptiert (bestehende Berichte müssen nicht umgeschrieben werden).
- Das Datum ist optional. Bold ist erlaubt: `> Status: **ABGESCHLOSSEN** (2026-11-15)`.
- Mehrere `Status:`-Zeilen: die **erste** mit gültigem Wert gewinnt; zwei
  **verschiedene** Werte ergeben `report.duplicate-status`.
- Eine `Status:`-Zeile ohne gültigen Wert ergibt `report.completeness` mit dem
  genannten Wert („invalid status").

## Pflichtsektion „Nicht geprüft"

Jeder Bericht trägt eine Überschrift, die mit `## Nicht geprüft` oder
`## Not verified` beginnt. Sie macht den Scope sichtbar: was wurde bewusst
nicht angesehen? Für einen **finalen** Bericht muss der Body mindestens eine
inhaltliche Zeile enthalten, die nicht nur aus Pending-Markern besteht.

## Pending-Marker

Kanonisch ist `_(pending)_`. Zusätzlich erkannt werden `TODO`, `TBD`
(Wortgrenze) und `_(wird nach Abschluss befüllt)_`. Ungefüllte Sektionen im
Skelett beginnen mit `_(pending)_` — kein freier Prosa-Platzhalter.

## Findings

| ID | Severity | Bedingung |
|---|---|---|
| `report.completeness` | ERROR (geänderte Datei) / WARNING (Bestand) | Status-Kopf fehlt/ungültig oder Pflichtsektion fehlt |
| `report.incomplete-final` | WARNING | Status `ABGESCHLOSSEN`/`FINAL` und noch Pending-Marker bzw. leere Pflichtsektion |
| `report.duplicate-status` | WARNING | zwei verschiedene Statuswerte in den ersten 20 Zeilen |
| `report.citation-unresolved` | WARNING | Zitat-Pfad existiert nicht (nur mit Zitat-Lint) |
| `report.citation-range` | WARNING | Start < 1, Ende > Zeilenzahl oder Start > Ende (nur mit Zitat-Lint) |
| `report.citation-shorthand` | WARNING | Zitat ohne `/` im Pfad (nur mit Zitat-Lint) |
| `report.citation-outside-root` | WARNING | Zitat löst außerhalb der Projektwurzel auf (nur mit Zitat-Lint) |

Pro Datei und Check-ID gibt es **genau ein** Finding; die Meldung fasst
mehrere Verstöße zusammen. `WIP` ist still (ein Entwurf am richtigen Ort ist
kein Defekt), Pending-Marker sind nur bei finalem Status ein Finding.

**Ratchet statt Massen-Backfill:** `report.completeness` ist ERROR nur für
Dateien im `changed_files`-Set (Standalone-Lauf `consistency-check.py
--changed`); der Bestand bleibt WARNING. Alle anderen `report.*`-Findings sind
immer WARNING und ändern nie den Exit-Code.

## Zitat-Form

Zitate stehen in Inline-Code außerhalb von Fenced Code Blocks:

- Pfad **repo-relativ ab Projektwurzel**, z. B. `.meta-config/project.yaml:10`
  oder `scripts/sync.py:40-55`.
- Form: `path:line` oder `path:start-end`; der Pfad trägt ein bekanntes
  Dateisuffix (`.py`, `.md`, `.yaml`, `.json`, `.sh`, `.toml`, `.txt`, …).
- Shorthand ohne Basisverzeichnis (`project.yaml:10`) ist nicht auflösbar und
  wird als `report.citation-shorthand` gemeldet.
- Der Zitat-Lint ist **opt-in** (`consistency-check.py --check-citations`,
  Default aus). Er prüft nur Plausibilität: Datei existiert unterhalb der
  Projektwurzel und die Zeilen-Range liegt im File. Er prüft **nicht**, ob die
  zitierte Zeile die Behauptung stützt. Pfade außerhalb der Projektwurzel
  werden nie gelesen.
