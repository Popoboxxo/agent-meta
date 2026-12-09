# Worker-Liveness

Liveness verification for long-running subagent dispatches (#681): telling a
still-working worker from a silently wedged one. Waiting and hand-back itself
(turn not ending while workers run, collecting open reports,
`HANDOFF_STATE: waiting`) stay with the orchestrator's #1176 guidance — this
rule adds detection, one check-in and recovery only.

## Liveness Verification

Trigger: dispatched worker `status: running` for >= 90 minutes AND no new
report/tool-round notification for >= 60 minutes.

1. Commit/file activity (read-only): `git status --porcelain`,
   `git log --name-only -1 --format=%H`, `ls -t <source dirs>`. No
   working-tree change AND no new commit AND no file mtime change for >= 2 h
   -> step 2. (Uncommitted work is covered by `git status`; mtimes cover only
   the listed dirs.)
2. Expected long-running processes: e.g. `docker ps`,
   `docker ps -a --filter=status=exited`, test/build process list. Expected
   containers absent and none exited within the last 30 min -> step 3. If the
   task type has no expected process, this step is NEUTRAL (neither positive
   nor negative) and the decision rests on steps 1 and 3.
3. One check-in: `SendMessage` "@agent Still here?" with 60 s timeout, one
   retry only. No reply AND no subsequent tool activity -> stall confirmed.

Recovery: `TaskStop` the worker, dispatch fresh, hand over uncommitted changes
as UNVERIFIED context (fresh agent must re-verify/re-test before commit),
update plan state with a recovery note.

Keep waiting: recent file timestamps OR active expected processes OR
successful check-in reply -> continue with confidence.

Probes are read-only. Without the needed tool (Bash, docker, `SendMessage`) a
step is UNKNOWN — not alive — and without worker-control the decision goes to
`main_chat`.

Examples: backend verification (test/build container), frontend E2E
(browser/driver process), bulk refactoring (file mtimes). Related: shell-crash
recovery, long-running-task-coordination.
