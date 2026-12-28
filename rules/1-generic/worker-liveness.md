# Worker-Liveness

Liveness verification for long-running subagent dispatches (#681): telling a
still-working worker from a silently wedged one. Waiting and hand-back itself
(turn not ending while workers run, collecting open reports,
`HANDOFF_STATE: waiting`) stay with the orchestrator's #1176 guidance — this
rule adds detection, one check-in and recovery only.

## Liveness Verification

Trigger: a dispatched worker is `status: running` past its per-dispatch
deadline with no new report/tool-round notification for at least the
task-class no-activity window (default 60 min silence / 90 minutes hard
deadline upper bound for long tasks; small tasks default to 10/15 min).
The orchestrator sets the deadline at dispatch (recorded in the
tracker/checkpoint); if none is set, use the default for the task class.

| Task class | No activity (no report/tool round) | Hard deadline (running) |
|---|---:|---:|
| S / small (≤2 files, obvious, quick probe) | 10 min | 15 min |
| M / medium (3-7 files, bounded) | 20 min | 30 min |
| L/XL or expected long-running (verification, build, E2E, bulk refactor) | 60 min | 90 minutes (90 min, upper bound) |

The 60/90 min values are upper bounds for genuinely long-running tasks, not
defaults for small work. Pick the class at dispatch from the same S/M/L/XL
signal used for routing; when in doubt, choose the smaller deadline and extend
explicitly with a note in the tracker/checkpoint.

1. Commit/file activity (read-only): `git status --porcelain`,
   `git log --name-only -1 --format=%H`, `ls -t <source dirs>`. No
   working-tree change AND no new commit AND no file mtime change for >= the
   task-class no-activity window (or >= 2 h for long tasks) -> step 2.
   (Uncommitted work is covered by `git status`; mtimes cover only the listed
   dirs.)
2. Expected long-running processes: e.g. `docker ps`,
   `docker ps -a --filter=status=exited`, test/build process list. Expected
   containers absent and none exited within the last 30 min -> step 3. If the
   task type has no expected process, this step is NEUTRAL (neither positive
   nor negative) and the decision rests on steps 1 and 3.
3. One check-in: `SendMessage` "@agent Still here?" with 60 s timeout, one
   retry only. No reply AND no subsequent tool activity -> stall confirmed.

Recovery: (documented path) `TaskStop` the worker. Treat its verdict/output as
**unverified** (never use it as proof or as a completion signal). Then either
(a) dispatch fresh as a **fresh completion session** with full context, or (b) do a
**controlled continuation** in a fresh session that carries a recovery note in
the plan ledger/checkpoint. In both cases hand over uncommitted changes as
UNVERIFIED context (the fresh agent must re-verify/re-test before commit) and update plan state /
record the recovery note (what was stopped, why, what remains unverified).

Keep waiting: recent file timestamps OR active expected processes OR
successful check-in reply -> continue with confidence, but re-check at the
next heartbeat/deadline.

Probes are read-only. Without the needed tool (Bash, docker, `SendMessage`) a
step is UNKNOWN — not alive — and without worker-control the decision goes to
`main_chat`.

Harness/shell timeouts (external counterpart): the in-prompt deadlines above
are the agent-side contract; the harness's own command/dispatch timeout is the
external enforcement layer. Set/keep harness timeouts so a hung shell probe
fails fast outside the prompt, and do not rely on prompt guidance alone.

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

A passive wait needs a heartbeat and a per-dispatch timeout instead of waiting
forever: every wait round checks the child's status (running / idle / gone)
and has a deadline (the task-class deadline from Liveness Verification, or an
explicit per-dispatch deadline). On timeout or missed heartbeat, escalate to
`main_chat` or start a fresh dispatch instead of continuing to wait. The
harness/shell timeout is the external counterpart that bounds the wait when
the agent-side check does not fire.
