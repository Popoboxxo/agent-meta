# GitHub Issue Lifecycle

Issues referenzieren und am Ende mit passendem Keyword (`Fixes #123`, `Closes #123`) im PR oder Commit schließen. Kommentiere das Issue nach Fertigstellung.

## Checkbox-Sync beim Merge

- **Vollfix:** Wird ein Issue per Closing-Keyword geschlossen, hake alle Checkboxen ab oder schließe das Issue mit einem Kommentar, der jede nicht erledigte Checkbox begründet.
- **Teilfix:** Hake erledigte Checkboxen ab und kommentiere die verbleibenden Punkte als „Rest offen: …"; das Issue bleibt offen.
- **Nach dem Merge:** Kommentiere PR/Commit und den aktuellen Stand; ein geschlossenes Issue darf keine offenen Checkboxen behalten.

Mechanischer Check: `python3 scripts/issue_hygiene_check.py --pr-body <file> [--check-citations]` meldet Issues mit offenen Checkboxen, die per Closing-Keyword referenziert oder bereits geschlossen sind (CI-Job `issue-hygiene`).

## Pfad-Referenzen

`path:line`-Referenzen in Issue-Bodies sind repo-relativ (ab Projektwurzel) und vor dem Bearbeiten zu verifizieren; Shorthand (`datei.py:3` ohne Pfad) ist zu vermeiden.
