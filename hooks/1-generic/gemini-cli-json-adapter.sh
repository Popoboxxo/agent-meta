#!/bin/bash
# gemini-cli-json-adapter — Gemini CLI <-> Claude Code hook-contract adapter
# version: 1.0.1
# hook_protocol: gemini-cli-settings-json
# description: Normalizes Gemini CLI hook payloads (tool/event vocabulary) to the Claude Code contract hooks/1-generic/*.sh are written against (issue #1430 PR C)
# changelog: v1.0.1: #1594 -- the target hook's exit code is read from `${PIPESTATUS[1]}` instead of `$?`: under `set -o pipefail` a target that exits 0 without draining stdin (an early `exit 0` before its `cat`, e.g. a missing shared lib) gave `printf` EPIPE/SIGPIPE, and the pipeline -- not the target -- decided the verdict (141). The documented pass-through contract is now the target's own status.
#
# NOT a hook itself — no `# hook:`/`# event:` header, so scripts/lib/hooks.py
# never registers it as its own hook entry. It is referenced as the `command`
# of EVERY hook registered in .gemini/settings.json (hook_protocol:
# gemini-cli-settings-json) and bridges the two vocabularies:
#
#   Gemini CLI (pinned: v0.72.1 = dd310c7b, packages/core/src/hooks/types.ts):
#     stdin : {"session_id", "transcript_path", "cwd", "hook_event_name",
#              "timestamp", ["tool_name", "tool_input"], ...}
#     tools : run_shell_command, write_file, replace, read_file, ... (the
#             profile's agent-transform.tool-name-map vocabulary)
#     event names: BeforeTool, AfterTool, AfterAgent, ...
#   Claude Code (what every hooks/1-generic script expects):
#     stdin : {"hook_event_name", "tool_name", "tool_input": {...}, "cwd", ...}
#     tools : Bash, Write, Edit, Read, ... (the guards' hook_known_tool_name set)
#     event names: PreToolUse, PostToolUse, Stop
#
# Usage (as written by scripts/lib/hooks.py into settings.json):
#   "command": "AM_PROJECT_DIR=\"${GEMINI_PROJECT_DIR}\" bash \"...\"/gemini-cli-json-adapter.sh orchestrator-guard.sh"
# The target script is resolved relative to THIS adapter's own directory
# (cwd-independent).
#
# Failure semantics:
#   * Missing/invalid $1 -> stderr warning, exit 0 (fail-OPEN). A broken
#     registration is a deployment bug; blocking EVERY tool call on it would
#     be the self-lockout class of failure the hook layer deliberately avoids.
#   * No python interpreter, unparseable payload or a non-object payload ->
#     the RAW payload is forwarded unchanged; the target decides the fail
#     direction (the fail-closed guards block what they cannot classify).
#   * Target exit code, stdout and stderr are passed through unchanged.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_NAME="${1:-}"
INPUT=$(cat)

# --- Provider-neutral project anchor -------------------------------------
# $GEMINI_PROJECT_DIR is the CLI working directory (getWorkingDir()), not a
# detected project root (pinned hookRunner.ts:345-352). No upward search and
# no repo-root assumption: the CLI env var wins, then an inherited
# AM_PROJECT_DIR, then the inherited cwd.
if [ -n "${GEMINI_PROJECT_DIR:-}" ]; then
  AM_PROJECT_DIR="$GEMINI_PROJECT_DIR"
elif [ -z "${AM_PROJECT_DIR:-}" ]; then
  AM_PROJECT_DIR="$PWD"
fi
export AM_PROJECT_DIR

# --- Target resolution ----------------------------------------------------
if [ -z "$TARGET_NAME" ]; then
  echo "GEMINI_CLI_ADAPTER: no target hook script argument — registration bug, skipping hook (fail-open)." >&2
  exit 0
fi
case "$TARGET_NAME" in
  */*|*..*)
    echo "GEMINI_CLI_ADAPTER: invalid target hook script name: $TARGET_NAME — registration bug, skipping hook (fail-open)." >&2
    exit 0 ;;
esac
TARGET="$SCRIPT_DIR/$TARGET_NAME"
if [ ! -f "$TARGET" ]; then
  echo "GEMINI_CLI_ADAPTER: target hook script not found: $TARGET (re-run sync.py) — skipping hook (fail-open)." >&2
  exit 0
fi

# --- Python resolution (stdlib-only, mirrors lib/hook_common.sh) ---------
PY=""
if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
fi

# --- Payload normalization: Gemini CLI -> Claude Code vocabulary ---------
# Only the two vocabulary fields are rewritten; every other key (session_id,
# transcript_path, cwd, timestamp, tool_input, mcp_context, ...) is dumped
# unchanged. Unknown tool/event names pass through unchanged. A payload that
# cannot be parsed (or is not a JSON object) is forwarded RAW: the target
# decides the fail direction.
TRANSLATED="$INPUT"
if [ -n "$PY" ]; then
  _NORMALIZED=$(printf '%s' "$INPUT" | "$PY" -c "
import json, sys

TOOL_MAP = {
    'read_file': 'Read',
    'read_many_files': 'Read',
    'write_file': 'Write',
    'replace': 'Edit',
    'glob': 'Glob',
    'grep_search': 'Grep',
    'list_directory': 'LS',
    'run_shell_command': 'Bash',
    'web_fetch': 'WebFetch',
    'google_web_search': 'WebSearch',
    'write_todos': 'TodoWrite',
    'ask_user': 'AskUserQuestion',
    'activate_skill': 'Skill',
}
EVENT_MAP = {
    'BeforeTool': 'PreToolUse',
    'AfterTool': 'PostToolUse',
    'AfterAgent': 'Stop',
}

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(3)
if not isinstance(d, dict):
    sys.exit(3)

tool = d.get('tool_name')
if isinstance(tool, str):
    d['tool_name'] = TOOL_MAP.get(tool, tool)
event = d.get('hook_event_name')
if isinstance(event, str):
    d['hook_event_name'] = EVENT_MAP.get(event, event)
json.dump(d, sys.stdout)
")
  if [ "$?" -eq 0 ]; then
    TRANSLATED="$_NORMALIZED"
  fi
fi

# --- Run the real hook and pass its verdict through unchanged -------------
# The TARGET's status is the verdict (#1594), read from `${PIPESTATUS[1]}`:
# `set -o pipefail` made `$?` the rightmost non-zero stage, so a target that
# exits 0 without draining stdin (the fail-open early `exit 0` arms above
# never read stdin) let `printf` hit EPIPE/SIGPIPE and turned the verdict into
# 141. Index 0 is the feeder; the array is read on the next statement.
printf '%s' "$TRANSLATED" | bash "$TARGET"
_TARGET_RC=${PIPESTATUS[1]}
[ -n "$_TARGET_RC" ] || _TARGET_RC=0
exit "$_TARGET_RC"
