# GitHub Issue Lifecycle

Issues per Closing-Keyword (`Fixes #123`, `Closes #123`) in PR/Commit schließen; nach Fertigstellung kommentieren.

## Checkbox-Sync beim Merge

- **Vollfix:** Issue geschlossen → alle Checkboxen abhaken oder offene per Kommentar begründen.
- **Teilfix:** Erledigte abhaken, Rest als „Rest offen: …" kommentieren; Issue bleibt offen.
- **Nach dem Merge:** PR/Commit + Stand kommentieren; geschlossenes Issue ohne offene Checkboxen.

Mechanischer Check: `python3 scripts/issue_hygiene_check.py --pr-body <file> [--check-citations]` (CI-Job `issue-hygiene`).

## Pfad-Referenzen

`path:line` in Issue-Bodies ist repo-relativ und vor Bearbeitung zu verifizieren; Shorthand (`datei.py:3`) vermeiden.
