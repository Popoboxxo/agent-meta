# No Worktree Isolation

**Anti-Pattern:** Niemals das Argument `isolation: "worktree"` beim Spawnen von Subagenten verwenden.
**Grund:** Agenten schreiben dann in `.claude/worktrees/agent-<id>/` statt ins Projektverzeichnis (fehlgeleitete Dateien, Datenverlust).

**Cross-Harness-Checkouts** (ein Checkout pro Harness) sind kein `isolation`-Argument und bleiben erlaubt.

Alle Agenten müssen direkt im Projektverzeichnis arbeiten (Isolation deaktivieren oder weglassen). `.claude/` (wie `.gemini/`, `.continue/`, `.mammouth/` etc.) ist Infrastruktur-Ordner, kein Arbeitsverzeichnis.
