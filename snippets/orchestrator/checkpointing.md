{{#if CHECKPOINTING_ENABLED}}
**Checkpoint after >5 steps** — `.meta-viz/checkpoint-<timestamp>.json`:
```json
{
  "session_id": "<YYYYMMDD-HHMMSS>",
  "created_at": "<ISO-8601>",
  "task_summary": "<one-sentence description of the overall task>",
  "completed_steps": [
    { "step": 1, "agent": "<agent>", "result_key": "<key>", "status": "done" }
  ],
  "pending_steps": [
    { "step": 2, "agent": "<agent>", "task": "<task-summary>" }
  ],
  "context": "<summary of relevant intermediate results, max 3 sentences>"
}
```

{{#if PAL_PROGRESS_REPORT}}
**When to write (BARRIER trigger):** at every BARRIER point (§7) — after all
parallel sub-tasks were started, before their results are awaited. The persistent
checkpoint of a barrier is written by a **runtime/harness step, not by the
orchestrator prompt itself**: the orchestrator template has no shell tool, so it
cannot invoke the writer. Exactly two writers exist:

| Writer | Who runs it | Status |
|---|---|---|
| `execute_plan(...)` in `scripts/lib/orchestration.py` | the harness driving the orchestration | no production dispatcher shipped in this repository (G-08) |
| `sync.py --checkpoint` CLI | any caller with shell access: harness, CI, a worker role, a human | standing production path |

Exact CLI invocation (one stable session id per orchestration; reuse the id from
`--rehydrate` on a resume):

```bash
# once per orchestration
SESSION_ID="orch-$(date +%Y%m%d-%H%M%S)"

# BARRIER, before awaiting results -- one call per dispatched task:
python3 scripts/sync.py --checkpoint \
  --session-id "$SESSION_ID" --task task-3 --agent developer \
  --status in_progress --plan docs/plans/<plan>.md \
  --description "<task title>"

# after the result is merged -- same session/task id:
python3 scripts/sync.py --checkpoint \
  --session-id "$SESSION_ID" --task task-3 --agent developer \
  --status completed   # or failed | timeout
```

`--status` is one of `completed|failed|timeout|in_progress`; `--task` is normalized
(`1` and `task-1` resolve to the same ref); `--plan`/`--plan-id` are optional
explicit identity (never random); the mode exits 0 only after a successful write.
It appends to `.meta-viz/checkpoints/<session>.json` (framework default of
`progress.checkpoint-dir`) and writes the progress file through. The manual JSON
format above stays documented for backward compatibility and is read by
`--rehydrate`, but the runtime does not write it.

**When to read:** on session start — before any new plan work — run the read-only
rehydrate path `python3 scripts/sync.py --rehydrate` (`scripts/lib/rehydrate.py`).
It resolves the newest unfinished session from the authoritative machine recovery
source, the `CheckpointStore` session files under
`.meta-viz/checkpoints/<session>.json` (`scripts/lib/checkpoint.py`) — the framework
default of the configurable `progress.checkpoint-dir` (override via the top-level
`progress` block in `.meta-config/project.yaml`) — and prints the
resume context. It writes nothing. The manual `.meta-viz/checkpoint-<ts>.json` format
documented above remains readable for backward compatibility, but the runtime does not
write it. During a running operation,
`python3 scripts/sync.py --progress-report [--session-id <id>]` renders the
checkpoint sessions read-only (newest first, completed/total per task) and falls back
to the `current.md` progress file when no session file exists. On a hit, inform the user:
> "There is an unfinished checkpoint from `<created_at>`: `<task_summary>`.
> Resume from step `<next pending_step>`?"
On confirmation, work through `pending_steps` sequentially, skip `completed_steps`, and
resume exactly at `next_task_ref` — never silently skip or reorder.

**Cleanup:** max checkpoint size: 50 KB — truncate large `context` fields. Checkpoints
are never deleted automatically (neither by age nor on session start).

**Persistence scope:** `.meta-viz/**` is ephemeral and gitignored; plans must not cite resume state there (dangles in fresh clones) — cite a tracked path or set `progress.checkpoint-dir` to one. Commit the plan "Umsetzungsstand" in the same PR as its phase. See `progress.checkpoint-dir-ignored` (`--validate`).

**Progress file (issue #682 §6, Tier model — live-progress-channel design, 2026-09-10):** every
`--checkpoint` invocation calls `CheckpointStore.save_checkpoint()` (the Python API in
`scripts/lib/checkpoint.py`, distinct from the manually-written checkpoint format above),
which writes `.meta-viz/progress/current.md` — the framework default of the configurable
`progress.dir` (override via the top-level `progress` block in
`.meta-config/project.yaml`) — overwritten (non-historized) on Tier-A providers (verified `hook_protocol`, e.g. Claude/Gemini —
see the chat-push instruction in §7), appended with session-start rotation on every Tier-B provider,
since the file is their only live channel. The automatic in-harness path (`execute_plan`) is
harness responsibility (G-08 dispatcher, not shipped here). Resume logic still reads the JSON
checkpoints; `current.md` is for a human glancing at the repo, not parsed by any code path — no
replacement for the manually written checkpoint format above.
{{/if}}
{{#if PAL_PROGRESS_REPORT_BASELINE}}
**When to write:** before every BARRIER point — after all parallel sub-tasks were
started but before their results are awaited. Protects progress against a context
reset during ongoing delegation. The machine-readable store is written by the
`--checkpoint` production mode; the manual JSON format above stays documented for
backward compatibility.

**When to read:** on session start — before any new plan work — run the read-only
rehydrate path `python3 scripts/sync.py --rehydrate` (`scripts/lib/rehydrate.py`).
It resolves the newest unfinished session from the authoritative machine recovery
source, the `CheckpointStore` session files under
`.meta-viz/checkpoints/<session>.json` (`scripts/lib/checkpoint.py`) — the framework
default of the configurable `progress.checkpoint-dir` (override via the top-level
`progress` block in `.meta-config/project.yaml`) — and prints the
resume context. It writes nothing. The manual `.meta-viz/checkpoint-<ts>.json` format
documented above remains readable for backward compatibility, but the runtime does not
write it. On a hit, inform the user:
> "There is an unfinished checkpoint from `<created_at>`: `<task_summary>`.
> Resume from step `<next pending_step>`?"
On confirmation, work through `pending_steps` sequentially, skip `completed_steps`, and
resume exactly at `next_task_ref` — never silently skip or reorder.

**Cleanup:** max checkpoint size: 50 KB — truncate large `context` fields. Checkpoints
are never deleted automatically (neither by age nor on session start).

**Persistence scope:** `.meta-viz/**` is ephemeral and gitignored; plans must not cite resume state there (dangles in fresh clones) — cite a tracked path or set `progress.checkpoint-dir` to one. Commit the plan "Umsetzungsstand" in the same PR as its phase. See `progress.checkpoint-dir-ignored` (`--validate`).

**Progress file (issue #682 §6, Tier model — live-progress-channel design, 2026-09-10):** if the
runtime calls `CheckpointStore.save_checkpoint()` (the Python API in `scripts/lib/checkpoint.py`,
distinct from the manually-written checkpoint format above), it writes `.meta-viz/progress/current.md`
— the framework default of the configurable `progress.dir` (override via the top-level `progress` block in
`.meta-config/project.yaml`) — overwritten (non-historized) on Tier-A providers (verified `hook_protocol`, e.g. Claude/Gemini —
see the chat-push instruction in §7), appended with session-start rotation on every Tier-B provider,
since the file is their only live channel. Resume logic still reads the JSON checkpoints; `current.md`
is for a human glancing at the repo, not parsed by any code path — no replacement for the manually
written checkpoint format above.
{{/if}}
{{/if}}
