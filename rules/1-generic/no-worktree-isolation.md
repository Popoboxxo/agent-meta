# No Worktree Isolation

**Anti-Pattern:** Niemals `isolation: "worktree"` beim Spawnen verwenden — Agenten schreiben dann in `.claude/worktrees/agent-<id>/` statt ins Projektverzeichnis (Datenverlust).

**Cross-Harness-Checkouts** (ein Checkout pro Harness) sind kein `isolation`-Argument und bleiben erlaubt.

Alle Agenten arbeiten direkt im Projektverzeichnis (Isolation weglassen). `.claude/` u. ä. ist Infrastruktur-Ordner, kein Arbeitsverzeichnis.
