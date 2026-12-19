#!/bin/bash
# hook: pre-compact-checkpoint
# version: 1.0.2
# event: PreCompact
# matcher: ""
# event_capability: hook-pre-compact
# protocol: tool-hook-v1
# description: Writes a resume checkpoint before context compaction and can block compaction (exit 2) when the checkpoint cannot be written and blocking was requested (opt-in per provider capability)
# enabled_by_default: false
# changelog: v1.0.2: #1594 -- the writer's exit status is read from `${PIPESTATUS[1]}` instead of `$?`: under `set -o pipefail` `$?` is the rightmost NON-ZERO stage, so a `printf` that hit EPIPE/SIGPIPE (141, which happens when the writer exits 0 without draining stdin) replaced the writer's 0 with 141 and the hook reported a checkpoint failure that never happened -- with AM_PRECOMPACT_BLOCK_ON_FAILURE=1 that wrongly blocked compaction. The writer's own status is the contract; the feeder's is not. v1.0.1: review findings -- the checkpoint writer lives in `hooks/1-generic/lib/hook_precompact_checkpoint.py` (importable, unit-tested) instead of an inline heredoc; the checkpoint is written below the non-recursive `pre-compact/` subdirectory of the checkpoint dir (`.meta-viz/checkpoints/pre-compact/<session>.json`), so the CheckpointStore's `list_sessions()`/`cleanup_old_sessions()` globs never mistake it for a session or delete it; `custom_instructions` is capped like the file reads; project-root resolution moved to the shared hook_project_root (hook_common.sh 1.16.0, dirname fixed-point break for a relative cwd). v1.0.0: #1533 -- new hook for the documented PreCompact event (https://code.claude.com/docs/en/hooks, retrieved 2026-11-30). Before compaction it snapshots the session identity (session_id, trigger manual|auto, cwd, transcript_path, custom_instructions), the provider pending-tasks file and the current progress file into `.meta-viz/checkpoints/pre-compact-<session>.json` (the default checkpoint directory of scripts/lib/progress_paths.py; the `progress.checkpoint-dir` project override is not read here). Compaction is NOT blocked by default: exit 0 lets it proceed, and a failed checkpoint write only warns. With AM_PRECOMPACT_BLOCK_ON_FAILURE=1 a failed write exits 2 (the documented "exit with code 2 to block compaction" contract) so the user can fix the checkpoint path first. Defensive: missing lib, interpreter or payload fields always allow (exit 0).

set -uo pipefail

# Claude Code passes the hook context as JSON on stdin. PreCompact has no
# tool context: the payload carries `trigger` (manual|auto),
# `custom_instructions` (manual only) plus the common session fields.
# Exit 0 lets compaction run; its stdout would become compaction-summary
# instructions (kept empty here). Exit 2 blocks compaction.
# Not a security control: fails OPEN (exit 0) when the shared lib, a python
# interpreter or the payload is unavailable.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
declare -F hook_json_get >/dev/null 2>&1 || exit 0

INPUT=$(cat)
EVENT=$(hook_json_get "$INPUT" "hook_event_name")
case "$EVENT" in
  PreCompact|"") ;;   # missing event name: fail open, still allow
  *) exit 0 ;;        # never act on an event this hook was not written for
esac

# Project root resolution is shared (hooks/1-generic/lib/hook_common.sh
# hook_project_root): AM_PROJECT_DIR first, else a walk-up from the payload
# cwd for .meta-config/, else the deployment layout.
PROJECT_ROOT=$(hook_project_root "$INPUT" "$SCRIPT_DIR")
[ -n "$PROJECT_ROOT" ] || exit 0

# One checkpoint file per session, overwritten by each compaction: it is the
# latest pre-compaction state, which is what a resume needs. It lives in the
# non-recursive `pre-compact/` subdirectory of the checkpoint dir: the
# CheckpointStore globs `<checkpoint-dir>/*.json` for sessions, so a flat
# `pre-compact-<session>.json` would be listed as a session and could be
# deleted by cleanup_old_sessions() (review finding). The env override keeps
# tests and unusual layouts working.
SESSION=$(hook_json_get "$INPUT" "session_id")
SESSION=$(printf '%s' "$SESSION" | tr -c 'A-Za-z0-9._-' '_')
[ -n "$SESSION" ] || SESSION=unknown
CHECKPOINT_DIR="${AM_PRECOMPACT_CHECKPOINT_DIR:-$PROJECT_ROOT/.meta-viz/checkpoints/pre-compact}"
CHECKPOINT_FILE="$CHECKPOINT_DIR/$SESSION.json"

_fail() {
  # The reason goes to stderr: on exit 2 the harness shows it (manual /compact)
  # or only logs it. Blocking is opt-in so a broken checkpoint path cannot trap
  # a session that never asked for a checkpoint guarantee.
  echo "pre-compact-checkpoint: $1" >&2
  if [ "${AM_PRECOMPACT_BLOCK_ON_FAILURE:-}" = "1" ]; then
    echo "pre-compact-checkpoint: blocking compaction (AM_PRECOMPACT_BLOCK_ON_FAILURE=1)" >&2
    exit 2
  fi
  exit 0
}

mkdir -p "$CHECKPOINT_DIR" 2>/dev/null \
  || _fail "checkpoint directory $CHECKPOINT_DIR could not be created."

_PY="$(hook_python_bin)"
[ -n "$_PY" ] || exit 0

# The writer's OWN status is what matters (#1594): `set -o pipefail` makes
# `$?` the rightmost non-zero stage, so a `printf` that got EPIPE because the
# writer exited 0 without draining stdin reported 141 and faked a failed
# checkpoint. `${PIPESTATUS[1]}` is the writer (index 0 is the feeder), read on
# the very next statement -- any command in between would reset the array.
printf '%s' "$INPUT" | "$_PY" "$SCRIPT_DIR/lib/hook_precompact_checkpoint.py" \
  "$CHECKPOINT_FILE" "$PROJECT_ROOT" ".gemini/pending-tasks.md"
_RC=${PIPESTATUS[1]}
[ "$_RC" -eq 0 ] || _fail "checkpoint $CHECKPOINT_FILE could not be written (rc=$_RC)."

exit 0
