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

## Dispatch Verification

Verify every dispatch immediately after sending it: the child session must
really exist and run (the returned session ID resolves, and the first report
or tool round arrives). A tool-call block emitted as plain text is NOT a
dispatch — the runtime executes only real tool-call parts, so the block must be
sent again as an actual tool call. Repeated identical call blocks in one
message are a warning sign of exactly this failure.

## Follow-up Policy

Never send a follow-up to a completed child: a finished session does not start
new work, it stays idle. New work always goes to a FRESH session (new dispatch
with full context), never to a finished one. A follow-up is legitimate only
while the child is verifiably still running.

## Waiting

A passive wait needs a heartbeat and a timeout instead of waiting forever:
every wait round checks the child's status (running / idle / gone) and has a
deadline. On timeout, escalate to `main_chat` or start a fresh dispatch
instead of continuing to wait.
