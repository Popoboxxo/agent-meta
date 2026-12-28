{{#if CHECKPOINTING_ENABLED}}
**Checkpoints (automatic, hook-written):** orchestration checkpoints are written
automatically by the `subagent-checkpoint` hook
(`hooks/1-generic/subagent-checkpoint.sh`). It records one heavily compressed
checkpoint entry per delegation step and per agent return:

- `PostToolUse` on a dispatch tool (`Agent`/`Task`/`subagent`) writes an
  `in_progress` entry (task/agent/description).
- `SubagentStop` writes a `completed` (or `failed`) entry with a truncated
  report summary. Both events share the same `task_id` via a best-effort
  dispatch map.

The hook calls the existing `record_checkpoint()` writer
(`scripts/lib/checkpoint_record.py`, same store/format as `sync.py --checkpoint`).
No orchestrator tokens are spent on this path, and it also covers main-chat
direct dispatches. **The orchestrator does not write checkpoints manually** and
does not invoke `--checkpoint` as a prompt step.

**`sync.py --checkpoint` (standing production path):** the CLI remains available
for any caller with shell access (harness, CI, worker role, human) and is the
supported manual/automation writer. It appends to
`.meta-viz/checkpoints/<session>.json` (framework default of
`progress.checkpoint-dir`) and writes the progress file through:

```bash
python3 scripts/sync.py --checkpoint \
  --session-id "<session-id>" --task task-3 --agent developer \
  --status in_progress --plan docs/plans/<plan>.md \
  --description "<task title>"

python3 scripts/sync.py --checkpoint \
  --session-id "<session-id>" --task task-3 --agent developer \
  --status completed   # or failed | timeout
```

`--status` is one of `completed|failed|timeout|in_progress`; `--task` is
normalized (`1` and `task-1` resolve to the same ref); `--plan`/`--plan-id` are
optional explicit identity (never random).

{{#if PAL_PROGRESS_REPORT}}
**When to read:** on session start — before any new plan work — run the read-only
rehydrate path `python3 scripts/sync.py --rehydrate` (`scripts/lib/rehydrate.py`).
It resolves the newest unfinished session from the authoritative machine recovery
source, the `CheckpointStore` session files under
`.meta-viz/checkpoints/<session>.json` (`scripts/lib/checkpoint.py`) — the framework
default of the configurable `progress.checkpoint-dir` (override via the top-level
`progress` block in `.meta-config/project.yaml`) — and prints the
resume context. It writes nothing. A legacy manual `.meta-viz/checkpoint-<ts>.json`
format remains readable for backward compatibility, but the runtime does not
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
`scripts/lib/checkpoint.py`, distinct from any manually-written checkpoint format),
which writes `.meta-viz/progress/current.md` — the framework default of the configurable
`progress.dir` (override via the top-level `progress` block in
`.meta-config/project.yaml`) — overwritten (non-historized) on Tier-A providers (verified `hook_protocol`, e.g. Claude/Gemini —
see the chat-push instruction in §7), appended with session-start rotation on every Tier-B provider,
since the file is their only live channel. The automatic in-harness path (`execute_plan`) is
harness responsibility (G-08 dispatcher, not shipped here). Resume logic still reads the JSON
checkpoints; `current.md` is for a human glancing at the repo, not parsed by any code path.
{{/if}}
{{#if PAL_PROGRESS_REPORT_BASELINE}}
**When to read:** on session start — before any new plan work — run the read-only
rehydrate path `python3 scripts/sync.py --rehydrate` (`scripts/lib/rehydrate.py`).
It resolves the newest unfinished session from the authoritative machine recovery
source, the `CheckpointStore` session files under
`.meta-viz/checkpoints/<session>.json` (`scripts/lib/checkpoint.py`) — the framework
default of the configurable `progress.checkpoint-dir` (override via the top-level
`progress` block in `.meta-config/project.yaml`) — and prints the
resume context. It writes nothing. A legacy manual `.meta-viz/checkpoint-<ts>.json`
format remains readable for backward compatibility, but the runtime does not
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
distinct from any manually-written checkpoint format), it writes `.meta-viz/progress/current.md`
— the framework default of the configurable `progress.dir` (override via the top-level `progress` block in
`.meta-config/project.yaml`) — overwritten (non-historized) on Tier-A providers (verified `hook_protocol`, e.g. Claude/Gemini —
see the chat-push instruction in §7), appended with session-start rotation on every Tier-B provider,
since the file is their only live channel. Resume logic still reads the JSON checkpoints; `current.md`
is for a human glancing at the repo, not parsed by any code path.
{{/if}}
{{/if}}
