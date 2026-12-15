# Delivery Contract

Delivery sequence: implement → commit → push/PR → merge → post-merge.
This rule owns the SEQUENCE and the PROOF at each boundary. It never replaces: branch-guard.md (branch/destructive), dod-criteria.md (DoD), commit-conventions.md (format), issue-lifecycle.md (closing keyword), root-cause-gate.md (cause evidence), use-orchestrator.md (commit authority).

## Sequence and commit boundary

- **DC-1 (commit boundary):** A worker's task ends with changed files, not with a commit, unless its role holds commit authority (`use-orchestrator.md:86-95`). **One issue per commit**; multiple focused commits for one issue are allowed when the concerns are separable (fix / test / rebaseline) — `git.md:171` ("Prefer multiple focused commits over one mixed commit"). Stage an explicit file allow-list; never `git add -A`/`git commit -a` for a tree holding more than one issue.
- **DC-2 (sequence):** implement → commit → push → PR → merge → post-merge verification; no step may be skipped silently, and a pull request precedes a merge.

## Issue reference and trailer

- **DC-3 (trailer):** Put `Fixes #<n>` in the commit body of every commit that closes an issue. `Closes #<n>` in the PR body is the fallback **only** for a commit without a trailer. One issue per commit; never mention an issue in prose only.

## Hook integrity

- **DC-4 (hook integrity):** Never override `core.hooksPath` (`-c core.hooksPath=…` or config). `git commit --no-verify` is allowed **only with explicit user approval** (general agent prohibition: `_reference-agent.md:167`), never to hide a leaked secret (`git.md:91`) and never to force a gate green. A legitimately blocked commit is fixed at its cause or escalated to `main_chat`; the `#agent-meta:agent=git` sentinel declares a role and bypasses nothing (`git.md:35-44`).

## Proof rule: red-before

- **DC-5 (red-before):** A fix is accepted only if its regression test ran and **failed before** the change; this is **test evidence, not cause evidence**, and is independent of `root-cause-gate.md` (it never inherits that rule's activation gate). Evidence lives in the PR body: test command, failing assertion with non-zero exit status before the change, green run after; a full log longer than ~50 lines is attached as a PR comment and linked from the body.

## Local is not CI

- **DC-6 (local ≠ CI):** A test that reads a git-ignored or untracked file is not green proof for a fresh clone. Never execute a CI job step literally in a real checkout.

## Push and pull request

- **DC-7 (push/PR):** Push the feature branch; open the PR as draft while work is in progress and mark it ready only when CI is green. Force-push only `--force-with-lease` on your own feature branch, never on the default branch.

## Merge preconditions

- **DC-8 (merge):** Merge only when every check passes and the PR state is mergeable (`CLEAN`). Use a **real merge commit** (`gh pr merge --merge` or the REST API merge); no squash, no rebase, no force while commit trailers carry issue references. Keep the source branch until the post-merge checks are done. `gh pr merge` checks out the base branch locally regardless of `--delete-branch` (`docs/adr/0008-opencode-v2-frontmatter-provenance.md:84-86`): never run it from a checkout standing on the PR head; prefer the REST API merge (`gh api -X PUT repos/<owner>/<repo>/pulls/<N>/merge -f merge_method=merge`), or pass `--delete-branch=false`, then `git fetch origin` and re-verify HEAD against `origin/main` immediately after. Merge authority is gated by the project merge policy (default `manual`/`off`; `agent-allowed` extends only the authority to run the merge, DC-8 remains unchanged): the gate addresses attributed agent merge calls (`agent:git`, `agent:other`); `human` is excluded from the merge gate — see `SPEC-merge-policy-783`.

## After the merge

- **DC-9 (after the merge):** `git fetch origin` and verify `git rev-parse HEAD origin/main`; verify the issue state; watch the post-merge CI. Collect CI status as a **dispatched worker report** (e.g. `git` runs `gh pr checks --watch` and reports), never poll in the orchestrator turn (`orchestrator.md:288`; merge dispatch pattern `orchestrator.md:283`). Branch cleanup follows `git.md:109-144` only after these checks.

## On red

- **DC-10 (on red):** Fix the cause. No skipped tests, no allow-list entries, no retries to mute a gate.
