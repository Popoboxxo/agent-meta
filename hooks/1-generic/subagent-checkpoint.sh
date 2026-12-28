#!/bin/bash
# hook: subagent-checkpoint
# version: 1.0.0
# event: PostToolUse
# matcher: Agent|Task|subagent
# extra_events: SubagentStop=hook-subagent-stop
# protocol: tool-hook-v1
# description: Auto-writes orchestration checkpoints on subagent dispatch (in_progress) and hand-back (completed) via scripts/lib/checkpoint_record.py (no prompt/manual write; no tokens)
# enabled_by_default: true
# changelog: v1.0.0: #1743 -- new hook: PostToolUse(Agent|Task|subagent) records an in_progress checkpoint and SubagentStop (gated by hook-subagent-stop, opt-in) records a completed/failed checkpoint with a truncated report. Both share the same task_id via a best-effort dispatch map under .meta-viz/progress/. The hook never blocks (exit 0), fails open on missing fields/imports, and spends no orchestrator tokens.

set -uo pipefail

# Claude Code passes hook context as JSON on stdin. This hook is a
# post-observation automation only: it never blocks and never emits context.
# It writes a checkpoint through the existing scripts/lib/checkpoint_record.py
# writer (same store/format as `sync.py --checkpoint`).
# Not a security boundary -- fails OPEN (exit 0) on any missing dependency,
# malformed payload, unknown event, or write error.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
declare -F hook_json_get >/dev/null 2>&1 || exit 0
declare -F hook_project_root >/dev/null 2>&1 || exit 0

INPUT=$(cat)
EVENT=$(hook_json_get "$INPUT" "hook_event_name")

case "$EVENT" in
  PostToolUse)
    # Defensive: only act on dispatch tools. Matcher should already limit
    # this, but keep the hook cheap/no-op when it sees anything else.
    TOOL_NAME=$(hook_json_get "$INPUT" "tool_name")
    case "$(printf '%s' "$TOOL_NAME" | tr '[:upper:]' '[:lower:]')" in
      agent|task|subagent) ;;
      *) exit 0 ;;
    esac
    ;;
  SubagentStop)
    ;;
  *)
    exit 0 ;;  # unknown/missing event: fail open, never guess
esac

PROJECT_ROOT=$(hook_project_root "$INPUT" "$SCRIPT_DIR")
[ -n "$PROJECT_ROOT" ] || exit 0

_PY="$(hook_python_bin)"
[ -n "$_PY" ] || exit 0

# The helper owns all parsing/writing and fails open on its own. We still
# discard stdout/stderr and force exit 0 so the hook never blocks.
printf '%s' "$INPUT" | "$_PY" "$SCRIPT_DIR/lib/hook_subagent_checkpoint.py" \
  "$PROJECT_ROOT" >/dev/null 2>&1 || true

exit 0
