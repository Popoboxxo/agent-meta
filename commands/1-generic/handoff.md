---
description: Serialize the current working state into one resumable handoff prompt
allowed-tools: ["Bash", "Read", "Glob", "Grep", "Write"]
argument-hint: "[focus area or empty for full state]"
---

Write one copy-pasteable handoff prompt that a fresh agent can resume from. $ARGUMENTS

An empty argument captures the full state. A focus area narrows the work-state and
next-steps sections only; it never removes a section and never invents data for one.

Collect the state with `git status`, `git log`, `git branch --show-current`,
`gh pr list`, `gh issue list` and file reads. The command is read-only: never run
`git commit`, `git push`, `git branch <name>`, `git checkout -b` or `gh pr create`.
Its only write effect is `{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md`; print the
same block to the chat so the user can copy it. Never write to `.meta-viz/` — that tree
holds orchestrator checkpoint state, not handoffs. When `{{ARTIFACT_SCRATCH_DIR}}` has no
path in this project (docs-only preset), print only and record that in the gaps section.

Reference the framework instead of restating it: name `AGENTS.md`, the applicable files
under `rules/` and the skills to load. Take plan and spec paths from
`{{ARTIFACT_PLANS_DIR}}` and `{{ARTIFACT_SPECS_DIR}}`. No secrets, no absolute host
paths, no foreign repository slugs.

The block uses exactly these six headings, in this order:

## Repo state

- current branch and HEAD (short hash plus subject)
- commits ahead of / behind the default branch
- changed, untracked and ignored-directory counts; the file list grouped by area
- what the next agent must leave alone: generated provider trees, submodules, worktrees

## Work state

- open pull requests for this branch or repository: number, title, CI status
- open issues this session is driving, by number and title
- the latest merges and the state they left behind

## Plan state

- the active plan under `{{ARTIFACT_PLANS_DIR}}`: filename, revision, status
- the governing spec under `{{ARTIFACT_SPECS_DIR}}`: filename, revision, status
- remaining open tasks, quoted by their plan headings
- no plan or no spec: state that here and repeat it under the gaps heading

## Framework obligations

- read `AGENTS.md` and the `rules/` files that apply to the touched area before the
  first edit; list them as paths, one line each
- the `commit.trailers` from the project config belong **verbatim** in the commit
  footer: one line each, exactly once
- branch policy from `rules/`: work on a `feat/`, `fix/` or `chore/` branch, never on the
  default branch
- the lazy-loaded skills the next agent must open for this task, by name
- one line per obligation; do not paraphrase rule prose

## Next steps

- three to five concrete steps in execution order
- every step names its stop condition or required approval (green CI, user confirmation,
  review verdict)

## Gaps

- every datum that could not be collected, with the reason: no `gh`, no network, no open
  pull request, no plan ledger, `{{ARTIFACT_SCRATCH_DIR}}` unset
- write `unknown` plus the reason instead of estimating a value

Finally, name the file you wrote (or say that only the printed block exists) and stop.
The block is the deliverable: do not start implementing any step from `## Next steps`.
