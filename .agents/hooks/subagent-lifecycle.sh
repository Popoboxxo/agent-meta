#!/bin/bash
# hook: subagent-lifecycle
# version: 1.0.1
# event: SessionStart
# matcher: ""
# event_capability: hook-session-start
# extra_events: SubagentStart=hook-subagent-start, SubagentStop=hook-subagent-stop
# protocol: tool-hook-v1
# description: Injects pending lifecycle tasks at session start and the role extension into spawned subagents; gates a subagent hand-back on the report contract (opt-in per provider capability)
# enabled_by_default: false
# changelog: v1.0.1: review finding -- project-root resolution moved to the shared hook_project_root (hook_common.sh 1.16.0, dirname fixed-point break for a relative cwd); the context emitter's interpreter variable is named _PY so the inline-Python gate sees it. v1.0.0: #1530 -- new hook covering the three subagent lifecycle events behind one capability flag each (config/provider-capabilities.yaml, default off): SessionStart (`hook-session-start`) injects the provider's pending-tasks file (only when it holds open `- [ ]` items, capped) as additionalContext; SubagentStart (`hook-subagent-start`) injects `<extension_dir>/<agent_type>-ext.md` (or the unique `<prefix>-<agent_type>-ext.md`) as additionalContext; SubagentStop (`hook-subagent-stop`) blocks a hand-back once (`decision: block` + reason) when the final report carries no `STATUS:` line, and never blocks twice (`stop_hook_active`). Payloads are parsed defensively: a missing field or event allows (exit 0). The base event is gated via the new `# event_capability:` header, the other two via `# extra_events:`.

set -uo pipefail

# Claude Code passes the hook context as JSON on stdin (common fields plus
# event-specific ones). This hook is registered for three events and never
# blocks in any other direction than the documented SubagentStop decision:
#   SessionStart  -- stdout is added to the session context, no decision control
#   SubagentStart -- can't block subagent creation, `additionalContext` only
#   SubagentStop  -- `decision: "block"` + `reason` keeps the subagent running
# Fail-open by design: it is an automation/context helper, not a security
# guard, so a missing lib, interpreter or field lets the event through
# (issue #595 only hardens the fail-closed guards).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
declare -F hook_json_get >/dev/null 2>&1 || exit 0
# A deployed lib older than hook_common 1.16.0 has no hook_project_root; exit
# quietly instead of letting "command not found" leak onto stderr (fail-open).
declare -F hook_project_root >/dev/null 2>&1 || exit 0

INPUT=$(cat)
EVENT=$(hook_json_get "$INPUT" "hook_event_name")

# Project root resolution is shared (hooks/1-generic/lib/hook_common.sh
# hook_project_root): adapter-owned AM_PROJECT_DIR first, else a walk-up from
# the payload cwd for .meta-config/ (a nested .agent-meta checkout is skipped,
# kept only as fallback), else the deployment layout
# <project>/<provider root>/hooks -> <project>.
PROJECT_ROOT=$(hook_project_root "$INPUT" "$SCRIPT_DIR")
[ -n "$PROJECT_ROOT" ] || exit 0

# Emit one additionalContext JSON object for <event> from stdin.
#   SessionStart and SubagentStart both accept
#   hookSpecificOutput.additionalContext (SessionStart also accepts plain-text
#   stdout, SubagentStart does not -- one JSON form for both).
# The payload text is capped: a huge extension or pending list must not eat the
# whole context, and the note makes the cut visible to the agent.
_emit_context() {
  local event="$1" _PY
  _PY="$(hook_python_bin)"
  [ -n "$_PY" ] || return 0
  "$_PY" -c '
import json, sys
event = sys.argv[1]
text = sys.stdin.buffer.read().decode("utf-8", "replace")
limit = 20000
if len(text) > limit:
    text = text[:limit] + "\n\n[... truncated by the subagent-lifecycle hook ...]"
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": event, "additionalContext": text}}))
' "$event"
}

# Print a SubagentStop block decision and exit 0 (the documented JSON form;
# exit 2 would also work but the reason then only reaches the parent stderr).
# The reason is static text, so no JSON escaping is needed.
_block() {
  printf '{"decision": "block", "reason": "%s"}\n' "$1"
  exit 0
}

# --- SessionStart: inject pending lifecycle tasks ---------------------------
# The provider's pending-tasks file is written by lifecycle-check (and the
# agent-meta-manager) and deleted once every task is done. Only a file with at
# least one OPEN item (`- [ ]`) is injected -- a stale empty file adds noise.
_on_session_start() {
  local pending="$PROJECT_ROOT/.gemini/pending-tasks.md"
  [ -f "$pending" ] && [ -r "$pending" ] || exit 0
  grep -q '^- \[ \]' "$pending" 2>/dev/null || exit 0
  {
    printf '## Pending lifecycle tasks (%s)\n\n' ".gemini/pending-tasks.md"
    printf 'Resolve them, or hand each to the matching agent before starting new work.\n\n'
    cat "$pending"
  } | _emit_context "SessionStart"
}

# --- SubagentStart: inject the role extension -------------------------------
# The extension filename is <prefix>-<role>-ext.md while the agent name is
# <role> (prefix projects), so the prefixed form is tried after the bare one;
# an ambiguous match (more than one candidate) injects nothing instead of
# guessing. Plugin-scoped agent types ("my-plugin:reviewer") and built-ins
# ("general-purpose", "Explore") never resolve to a file.
_extension_file() {
  local agent_type="$1" dir="$PROJECT_ROOT/.gemini/3-project" candidate
  local matches=()
  candidate="$dir/$agent_type-ext.md"
  if [ -r "$candidate" ]; then
    printf '%s' "$candidate"
    return 0
  fi
  for candidate in "$dir"/*-"$agent_type-ext.md"; do
    [ -r "$candidate" ] && matches+=("$candidate")
  done
  if [ "${#matches[@]}" -eq 1 ]; then
    printf '%s' "${matches[0]}"
  fi
  return 0
}

_on_subagent_start() {
  local agent_type ext_file
  agent_type=$(hook_json_get "$INPUT" "agent_type")
  case "$agent_type" in
    ''|*[!A-Za-z0-9._-]*) exit 0 ;;  # missing, or not a plain role name
  esac
  ext_file=$(_extension_file "$agent_type")
  [ -n "$ext_file" ] || exit 0
  {
    printf '## Project extension for role %s (from %s)\n\n' \
      "$agent_type" ".gemini/3-project"
    cat "$ext_file"
  } | _emit_context "SubagentStart"
}

# --- SubagentStop: DoD gate before hand-back --------------------------------
# Enforces the agent output contract, the part of the DoD a stop hook can
# actually see: the final report must carry a STATUS line. An explicit
# non-success status (failed/blocked/escalate) always hands back -- the gate
# must never trap a worker that reports failure honestly. `stop_hook_active`
# is set on the run caused by this gate, so it blocks at most once per
# hand-back (the documented loop guard).
_on_subagent_stop() {
  local active last status
  active=$(hook_json_get "$INPUT" "stop_hook_active")
  case "$active" in true|True|1) exit 0 ;; esac
  last=$(hook_json_get "$INPUT" "last_assistant_message")
  # Missing/empty field: a harness we do not understand -- allow (defensive
  # default, same as a missing event name). Only an explicit report text is
  # gated.
  if [ -z "${last//[[:space:]]/}" ]; then
    exit 0
  fi
  status=$(printf '%s\n' "$last" \
    | grep -Eio 'STATUS[^A-Za-z0-9]{0,5}(done|partial|failed|blocked|escalate)' \
    | tail -n 1)
  if [ -z "$status" ]; then
    _block "subagent-lifecycle DoD gate: the hand-back report has no STATUS line. End it with STATUS: done|partial|failed|blocked|escalate (agent output contract); use failed, blocked or escalate when the task did not finish. If work remains, continue instead of stopping."
  fi
  # An explicit non-success status always hands back: the gate must never trap
  # a worker that reports failure honestly. done/partial hand back too -- the
  # full DoD (tests, regressions) is not verifiable from a stop payload.
  exit 0
}

case "$EVENT" in
  SessionStart) _on_session_start ;;
  SubagentStart) _on_subagent_start ;;
  SubagentStop) _on_subagent_stop ;;
  *) exit 0 ;;  # unknown/missing event: fail open, never guess
esac
exit 0
