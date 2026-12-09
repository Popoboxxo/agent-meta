---
description: Create a PR for the current branch and merge it into main
allowed-tools: ["Bash"]
argument-hint: "[PR title or empty to auto-generate]"
---

Create a pull request for the current branch and merge it. $ARGUMENTS

Workflow: check current branch (abort if on main), ensure clean working tree, push HEAD, create PR if none exists, merge with a real merge commit (`gh pr merge --merge` or REST API merge), keep the branch until the post-merge checks pass, then delete it.

Merge preconditions and post-merge checks: Rule `delivery-contract` (DC-8/DC-9). `gh pr merge` checks out the base branch locally regardless of `--delete-branch` (ADR 0008, `docs/adr/0008-opencode-v2-frontmatter-provenance.md:84-86`) — never run it from a checkout standing on the PR head. Prefer the REST API merge (`gh api -X PUT repos/<owner>/<repo>/pulls/<N>/merge -f merge_method=merge`), or pass `--delete-branch=false`, then `git fetch origin` and re-verify HEAD against `origin/main`.

Use $ARGUMENTS as PR title if provided; otherwise derive from commits.

Report PR URL and merge confirmation.
