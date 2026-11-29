---
description: Upgrade agent-meta submodule to latest version and re-sync all agents
allowed-tools: ["Agent"]
argument-hint: "[target version or empty for latest]"
requires_roles: [agent-meta-manager]
---

Delegate to the `agent-meta-manager` agent with this task:

Upgrade agent-meta to the latest version and re-sync all agents for this project. $ARGUMENTS

Steps:
1. Check the current agent-meta version (`cat .agent-meta/VERSION`)
2. Fetch latest changes (`git -C .agent-meta fetch origin`)
3. Check what the latest tag/version is (`git -C .agent-meta tag --sort=-v:refname | head -5`)
4. If a newer version exists: update the submodule to it (`git -C .agent-meta checkout <latest-tag>`)
5. Run sync: `py .agent-meta/scripts/sync.py` (or `python` depending on the system)
6. Review sync.log for warnings or errors
7. Post-upgrade cleanup (mandatory, do not skip):
   - List leftover `*.sync-backup-*` files (`git status --porcelain`, `ls *.sync-backup-*`), diff each against the freshly generated file and flag project-specific lines that the template replaced.
   - Diff the project-specific values from `.meta-config/project.yaml` (`variables.*`) against `CLAUDE.md` / `AGENTS.md`; report every value whose line the template overwrote.
   - Prune stale backups — dry-run first: `py .agent-meta/scripts/sync.py --prune-sync-backups --dry-run`, then rerun without `--dry-run` (removes only gitignored `*.sync-backup-*` files).
   - Drift gate: `py .agent-meta/scripts/sync.py --check` (read-only, exit 1 on drift) — confirm the tree is fully in sync.
   - List every newly created or modified artifact with a recommendation: commit / add to `.gitignore` / delete.
8. Stage and commit: `git add .agent-meta .claude/ CLAUDE.md` with message `chore: upgrade agent-meta to v<version>`
9. Report what changed (new agents, removed agents, updated rules/hooks) and end with the structured result block (STATUS + artifact list) — never finish without a report. Tests must not assert against generated files.
