---
description: Check and repair docs/INDEX.md freshness and audit terminal plans for archiving
allowed-tools: ["Bash", "Read", "Glob"]
argument-hint: "[--json | path or plan filter]"
---

Prüfe und repariere `docs/INDEX.md` mit dem Doc-Index-Guard. $ARGUMENTS

1. **Script erkennen:** In Konsumentenprojekten `.agent-meta/scripts/doc-index-check.py`, im Framework-Repo `scripts/doc-index-check.py`.
2. **Guard ausführen:** `python3 <script> --index docs/INDEX.md` (bzw. mit `--json` aus `$ARGUMENTS`) und alle Findings zeigen. Exitcodes: 0 ok, 1 ERROR, 2 CLI-Fehler.
3. **Reparatur (nur mit Bestätigung):** Zuerst `python3 <script> --index docs/INDEX.md --fix` als Dry-Run laufen lassen und die vorgeschlagenen `[FIX]`-Änderungen zeigen. Erst nach ausdrücklicher Nutzer-Bestätigung `--fix --write` ausführen (schreibt atomar) und den Guard erneut laufen lassen, bis Exitcode 0 erreicht ist. Repariert werden nur fehlende INDEX-Zeilen, veraltete Zähler und die Stand-Zeile; keine Löschungen, keine Link-Reparaturen, keine Archiv-Moves.
4. **Archiv-Audit:** Der Guard meldet `doc-index.archive-candidate` für Pläne direkt unter `docs/plans/` mit terminalem Status (z.B. umgesetzt/complete/done) sowie Archivdateien ohne INDEX-Eintrag. Für jeden Kandidaten `git mv docs/plans/<file> docs/plans/archive/<file>` plus INDEX-Link-Anpassung vorschlagen. Archiv-Moves sind reine Vorschläge und werden nie ohne explizite Freigabe ausgeführt.
5. **PR-/Merge-Beleg (optional):** Wenn ein Plan eine PR referenziert und `gh` verfügbar ist, `gh pr view <n> --json state,mergedAt` zur Status-Prüfung nutzen.
6. **Commit:** Nur gemäß Commit-Authority und Conventional Commits committen. `/doc-index` überschneidet sich nicht mit `/doc-now` — `/doc-now` bleibt ausschließlich für `CODEBASE_OVERVIEW.md`.
