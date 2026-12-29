# Doc-Index-Freshness

> Lazy-Regel: `{{SKILLS_DIR}}/doc-index-freshness/SKILL.md`.

Seiten unter `docs/` müssen aus einem Index erreichbar sein. Guard:
`scripts/lib/consistency/doc_index.py`; CLI: `scripts/doc-index-check.py
[--root PATH] [--index PATH] [--json] [--fix] [--write]` (0 = ok, 1 = ERROR,
2 = CLI-Fehler; `--index` erzwingt die Prüfung).

## Politik-Tabelle

| Verzeichnis | Politik |
|---|---|
| adr | indexed |
| analysis | indexed |
| api | indexed |
| architecture | aggregate:overview docs |
| audits | exempt:generated audit snapshots |
| concepts | indexed |
| conclusions | aggregate:one-shot reports |
| guides | indexed |
| howto | aggregate:task recipes |
| issues | aggregate:issue notes |
| plans | indexed |
| providers | aggregate:provider notes |
| reports | exempt:generated reports |
| reviews | indexed |
| runbooks | aggregate:runbooks |
| se-cascade | aggregate:SE artifacts |
| specs | indexed |
| spikes | aggregate:spike results |
| superpowers | aggregate:bulk imported |
| testing | aggregate:test docs |
| traceability | exempt:generated matrices |
| ui | aggregate:UI assets |

`aggregate:<Grund>` = eine Zeile mit Link und Zahl (`## spikes (4)` oder
`| [spikes/](spikes/) | 4 |`); `exempt:<Grund>` = generiert/historisch, kein
Index-Zwang. Unbekanntes Verzeichnis = `doc-index.unlisted-dir`.

Weitere Checks:
- `doc-index.stale-count` — `## <dir> (<n>)`-Überschrift eines `indexed`- oder
  `aggregate`-Verzeichnisses passt nicht zur rekursiven Markdown-Seitenzahl
  bzw. Aggregate-Zeile hat eine falsche Zahl.
- `doc-index.stale-stand` — die ``- Stand: YYYY-MM-DD — N Dateien unter
  `docs/`, davon M Markdown-Dateien.``-Zeile passt nicht zu den tatsächlichen
  Dateien unter `docs/` (inklusive versteckter Dateien wie `.gitkeep`).
- `doc-index.archive-candidate` (WARNING) — ein Plan direkt unter
  `docs/plans/` hat im INDEX einen terminalen Status (z.B. umgesetzt, complete,
  done, erledigt, abgeschlossen, aufgelöst, implemented; `teilweise`/`partial`
  gilt nicht als terminal). Vorschlag: `git mv docs/plans/<file>
  docs/plans/archive/<file>` plus INDEX-Link-Update. Archiv-Moves sind reine
  Vorschläge; der Guard verschiebt oder archiviert nie selbst.

Reparatur: `--fix` ist ein Dry-Run und plant nur fehlende INDEX-Zeilen für
`indexed`-Verzeichnisse und Root-Seiten, veraltete Überschriften-/Aggregate-
Zähler sowie die Stand-Zeile (Datum wird nur bei abweichenden Zahlen gesetzt).
`--fix --write` schreibt atomar. Der Fixer löscht keine Zeilen, repariert keine
dangling Links und verschiebt/archiviert keine Dateien.
