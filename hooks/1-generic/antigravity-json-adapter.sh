#!/bin/bash
# antigravity-json-adapter — Antigravity <-> Claude Code hook-contract adapter
# version: 1.4.1
# hook_protocol: antigravity-hooks-json
# changelog: 1.4.1: issue #1579 -- move all inline Python out of double-quoted -c strings into single-quoted heredocs (payload via fd 3) so backticks in embedded comments can never run as shell command substitution; behaviour unchanged. 1.4.0: issue #1535 -- Stop and SessionStart verdict translation (Stop: exit 2 / {"decision": "block"} -> {"decision": "continue", "reason"}; SessionStart: additionalContext / plain stdout -> injectSteps systemMessage) and Stop payload mapping continuationActive -> stop_hook_active; every other event keeps the empty-stdout contract. 1.3.1: issue #1416 (9f) -- header lists the current Antigravity decision values with date; comment-only, behaviour unchanged. 1.3.0: issue #1251 -- discard inherited AM_PROJECT_DIR and derive the provider-neutral project anchor solely from the deployed adapter path (bounded 64-level walk to .meta-config/); payload cwd/workspacePaths never select the root
# description: Translates Google Antigravity's verified hook contract (hooks.json) to the Claude Code contract hooks/1-generic/*.sh are written against (issue #674 Phase 3.1)
#
# NOT a hook itself — no `# hook:`/`# event:` header, so scripts/lib/hooks.py
# never registers it as its own hook entry. It is referenced as the `command`
# of EVERY hook registered in .agents/hooks.json (hook_protocol:
# antigravity-hooks-json) and bridges the two contracts:
#
#   Antigravity (verified, antigravity.google/docs/hooks, state 2026-09):
#     stdin : {"hookEventName", "toolCall": {"name", "args"}, "stepIdx",
#              "conversationId", "workspacePaths", "transcriptPath", ...}
#     stdout: {"decision": "allow"|"deny", "reason": ...}   (PreToolUse gate)
#   Decision list (docs state 2026-12-01; the adapter emits ONLY `deny`):
#     allow, auto_approve, deny, ask, force_ask, deny_unless_prior_grant
#     `allow`/`auto_approve` would bypass Antigravity's own permission prompts
#     and are never emitted; `ask`/`force_ask`/`deny_unless_prior_grant` are not
#     produced by the exit-code contract either.
#   Claude Code (what every hooks/1-generic script expects):
#     stdin : {"hook_event_name", "tool_name", "tool_input": {...}, "cwd", ...}
#     block : exit code 2, reason on stderr
#
# Usage (as written by scripts/lib/hooks.py into hooks.json):
#   "command": "bash ./hooks/antigravity-json-adapter.sh orchestrator-guard.sh"
# The target script is resolved relative to THIS adapter's own directory
# (cwd-independent). The target's stdout is always suppressed — Antigravity
# parses stdout as the decision JSON, so a target that echoes to stdout must
# never reach it.
#
# Failure semantics:
#   * Missing/unreadable $1  -> stderr warning, exit 0 (fail-OPEN). A broken
#     registration is a deployment bug; blocking EVERY tool call on it would
#     be the self-lockout class of failure the hook layer deliberately avoids
#     (see orchestrator-guard.sh's self-health rationale). hooks.py's
#     post-write verification already warns about missing deployed files.
#   * Unparseable payload or no python interpreter on a PreToolUse event
#     -> {"decision": "deny"} on stdout (fail-CLOSED, issue #595 posture:
#     this adapter fronts the security hooks — a guard that cannot run must
#     not silently allow). Non-PreToolUse events pass (they cannot block).
#   * Target exit 2 on PreToolUse -> {"decision": "deny", "reason": <stderr>}
#     (verified Antigravity deny contract). Any other exit -> no output
#     (empty stdout = no hook opinion; it deliberately does NOT emit
#     {"decision": "allow"} — that would auto-allow and bypass Antigravity's
#     own permission prompts).
#   * Stop (issue #1535): a target block verdict (exit 2 with stderr, or the
#     Claude-contract JSON {"decision": "block", "reason": ...} on stdout) is
#     translated to Antigravity's {"decision": "continue", "reason": ...},
#     which re-enters the execution loop. The payload field
#     `continuationActive` is mapped to the Claude-contract `stop_hook_active`
#     so the target's own loop guard keeps working; no verdict -> no output.
#   * SessionStart (issue #1535): the target's context output
#     (hookSpecificOutput.additionalContext JSON, or plain stdout, both added
#     to the session context in the Claude contract) is translated to
#     Antigravity's {"injectSteps": [{"systemMessage": {"systemMessage": ...}}]}.
#   * PreInvocation/PostInvocation (issue #1535): no output is emitted. Their
#     Antigravity contract carries injectSteps/terminationBehavior, which the
#     Claude-contract targets never produce; a target's stdout stays
#     suppressed like on every non-translated event.
#
# Known limitation (P6 real-repo test, issue #674): the AGY runtime's exact
# command-execution semantics (argv-split vs. literal path) are documented
# only by third-party empirical reports and contradict each other across AGY
# flavours; the registered `bash ./hooks/<adapter> <target>` form follows the
# official docs' relative-path examples and the empirically working
# interpreter+args pattern. Re-verify in a real AGY IDE session.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_NAME="${1:-}"
INPUT=$(cat)

# --- Provider-neutral project anchor (issue #1251) -------------------------
# The deployed adapter path is the only trusted location signal. Discard any
# inherited value, then walk at most 64 parents upward looking for .meta-config/.
# Payload cwd, tool arguments and workspacePaths remain payload data and must
# never retarget the hook's project root. No match leaves AM_PROJECT_DIR unset.
unset AM_PROJECT_DIR
_ROOT_CANDIDATE="$SCRIPT_DIR"
_ROOT_DEPTH=0
while [ "$_ROOT_DEPTH" -le 64 ]; do
  if [ -d "$_ROOT_CANDIDATE/.meta-config" ]; then
    AM_PROJECT_DIR="$_ROOT_CANDIDATE"
    export AM_PROJECT_DIR
    break
  fi
  _ROOT_PARENT="$(dirname -- "$_ROOT_CANDIDATE")"
  [ "$_ROOT_PARENT" = "$_ROOT_CANDIDATE" ] && break
  _ROOT_CANDIDATE="$_ROOT_PARENT"
  _ROOT_DEPTH=$((_ROOT_DEPTH + 1))
done
unset _ROOT_CANDIDATE _ROOT_DEPTH _ROOT_PARENT

if [ -z "$TARGET_NAME" ]; then
  echo "ANTIGRAVITY_ADAPTER: no target hook script argument — registration bug, skipping hook (fail-open)." >&2
  exit 0
fi
TARGET="$SCRIPT_DIR/$TARGET_NAME"
if [ ! -f "$TARGET" ]; then
  echo "ANTIGRAVITY_ADAPTER: target hook script not found: $TARGET (re-run sync.py) — skipping hook (fail-open)." >&2
  exit 0
fi

# --- Python resolution (stdlib-only, mirrors lib/hook_common.sh) ---------
PY=""
if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
fi

if [ -z "$PY" ]; then
  echo "ANTIGRAVITY_ADAPTER: no python interpreter on PATH (issue #595 posture) — failing closed." >&2
  printf '%s\n' '{"decision": "deny", "reason": "ANTIGRAVITY_ADAPTER: no python interpreter on PATH — agent-meta hooks cannot be evaluated."}'
  exit 0
fi

# --- Payload translation: Antigravity -> Claude Code shape ---------------
# Adds the Claude-contract keys the generic hook scripts parse
# (hook_event_name, tool_name, tool_input, cwd) while keeping the original
# AGY fields for forward compatibility.
TRANSLATED=$(printf '%s' "$INPUT" | "$PY" - 3<&0 <<'PY'
import json, sys

try:
    with open(3, encoding="utf-8", errors="replace") as _fh:
        d = json.load(_fh)
except Exception:
    sys.exit(3)
if not isinstance(d, dict):
    sys.exit(3)

# Verified AGY built-ins -> Claude Code canonical names the generic hooks
# gate on (orchestrator-guard-impl.sh intercepts Write|Edit|Bash). Names are
# from the official docs' matcher examples + observed AGY tool-call logs
# (run_command, write_to_file, replace_file_content, read_file, view_file,
# list_dir, manage_task); unknown names pass through unchanged. The
# fail-closed guards (orchestrator-guard-impl.sh, repo-containment-impl.sh)
# BLOCK a tool_name outside their shared hook_known_tool_name() list instead
# of treating it as non-mutating (review finding M2), so a native AGY tool
# that can write must be mapped above rather than rely on pass-through.
TOOL_MAP = {
    'run_command': 'Bash',
    'write_to_file': 'Write',
    'replace_file_content': 'Edit',
    'multi_replace_file_content': 'Edit',
    'read_file': 'Read',
    'view_file': 'Read',
    'list_dir': 'LS',
    'manage_task': 'Task',
}
# Documented AGY run_command arguments (PascalCase) -> Claude tool_input keys.
ARG_KEY_MAP = {'CommandLine': 'command', 'Cwd': 'cwd', 'FilePath': 'file_path'}

event = str(d.get('hookEventName') or d.get('hook_event_name') or '')
tool_call = d.get('toolCall') if isinstance(d.get('toolCall'), dict) else {}
raw_name = str(tool_call.get('name') or d.get('tool_name') or '')
args = tool_call.get('args') if isinstance(tool_call.get('args'), dict) else {}

tool_input = dict(d.get('tool_input')) if isinstance(d.get('tool_input'), dict) else {}
for k, v in args.items():
    tool_input[ARG_KEY_MAP.get(k, k)] = v

workspace_paths = d.get('workspacePaths')
cwd = d.get('cwd')
if not cwd and isinstance(workspace_paths, list) and workspace_paths:
    cwd = workspace_paths[0]
if not cwd:
    cwd = args.get('Cwd') or ''

out = dict(d)
out['hook_event_name'] = event or 'PreToolUse'
out['hookEventName'] = event
out['tool_name'] = TOOL_MAP.get(raw_name, raw_name)
out['tool_input'] = tool_input
out['cwd'] = cwd
# Stop (issue #1535): Antigravity names the loop guard `continuationActive`,
# the Claude contract the target hooks are written against names it
# `stop_hook_active`. Map it (boolean, tolerant of the string forms) so a
# target's own guard keeps working.
if 'continuationActive' in d and 'stop_hook_active' not in out:
    _cont = d.get('continuationActive')
    if isinstance(_cont, str):
        _cont = _cont.strip().lower() in ('1', 'true', 'yes')
    else:
        _cont = bool(_cont)
    out['stop_hook_active'] = _cont
json.dump(out, sys.stdout)
PY
)
_TRANSLATE_RC=$?

if [ "$_TRANSLATE_RC" -ne 0 ]; then
  # Unparseable payload (exit 3): cannot tell what the call would have been.
  # PreToolUse is the blocking event -> deny (fail-closed); other events
  # cannot block anything, so pass.
  if [ "$_TRANSLATE_RC" = "3" ]; then
    echo "ANTIGRAVITY_ADAPTER: hook payload is not valid JSON — failing closed (issue #595 posture)." >&2
    printf '%s\n' '{"decision": "deny", "reason": "ANTIGRAVITY_ADAPTER: hook payload was not parseable JSON — agent-meta hooks cannot evaluate this call."}'
    exit 0
  fi
  echo "ANTIGRAVITY_ADAPTER: payload translation failed (exit $_TRANSLATE_RC) — skipping hook (fail-open)." >&2
  exit 0
fi

# The event name is already inside the translated payload — read it back
# once. Translation succeeded above, so this parse cannot fail; an empty
# result falls back to PreToolUse (the fail-closed direction for the
# exit-2 verdict below).
EVENT=$(printf '%s' "$TRANSLATED" | "$PY" - 3<&0 <<'PY' 2>/dev/null
import json, sys
try:
    with open(3, encoding="utf-8", errors="replace") as _fh:
        print(json.load(_fh).get('hook_event_name') or 'PreToolUse')
except Exception:
    print('PreToolUse')
PY
)

# --- Run the real hook with the translated payload ------------------------
# Target stdout is captured (never passed through unfiltered: Antigravity
# would parse it as the decision JSON). Only the translated verdicts below
# reach Antigravity's stdout; on every other event the capture is discarded.
# A failed mktemp would leave an empty filename behind and the redirections
# below would silently drop the target's streams: skip the hook instead
# (fail-open, the same posture as a broken registration).
_ERR_FILE=$(mktemp) || {
  echo "ANTIGRAVITY_ADAPTER: mktemp failed for the stderr capture file — skipping hook (fail-open)." >&2
  exit 0
}
_OUT_FILE=$(mktemp) || {
  rm -f "$_ERR_FILE"
  echo "ANTIGRAVITY_ADAPTER: mktemp failed for the stdout capture file — skipping hook (fail-open)." >&2
  exit 0
}
trap 'rm -f "$_ERR_FILE" "$_OUT_FILE"' EXIT
printf '%s' "$TRANSLATED" | bash "$TARGET" >"$_OUT_FILE" 2>"$_ERR_FILE"
_TARGET_EXIT=$?

# --- Translate the target's verdict back to the AGY contract --------------
if [ "$_TARGET_EXIT" = "2" ]; then
  # PreToolUse is the only blocking tool event — for Stop/PreInvocation/
  # PostInvocation an exit 2 carries no AGY meaning (they cannot block);
  # emit nothing there.
  if [ "$EVENT" = "PreToolUse" ]; then
    "$PY" - 3<"$_ERR_FILE" <<'PY'
import json, sys
with open(3, encoding="utf-8", errors="replace") as _fh:
    reason = _fh.read().strip() or 'blocked by agent-meta hook'
print(json.dumps({'decision': 'deny', 'reason': reason}))
PY
    exit 0
  fi
fi

# --- Stop: block verdict -> continue decision (issue #1535) ---------------
# Antigravity's Stop hook re-enters the loop with {"decision": "continue",
# "reason": ...}; the Claude contract expresses the same intent as exit 2 +
# stderr or {"decision": "block", "reason": ...} on stdout. Only a real block
# verdict is translated -- otherwise nothing is emitted (no decision key
# means "allow the stop").
if [ "$EVENT" = "Stop" ]; then
  "$PY" - "$_OUT_FILE" "$_ERR_FILE" "$_TARGET_EXIT" <<'PY'
import json, sys
out_path, err_path, exit_code = sys.argv[1], sys.argv[2], sys.argv[3]
reason = None
if exit_code == "2":
    try:
        with open(err_path, encoding="utf-8", errors="replace") as fh:
            reason = fh.read().strip()
    except OSError:
        reason = ""
    reason = reason or "blocked by agent-meta hook"
else:
    try:
        with open(out_path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict) and data.get("decision") == "block":
        reason = str(data.get("reason") or "blocked by agent-meta hook")
if reason is not None:
    print(json.dumps({"decision": "continue", "reason": reason}))
PY
  exit 0
fi

# --- SessionStart: context output -> injectSteps (issue #1535) -----------
# Antigravity injects `injectSteps` at session start; the Claude contract adds
# hookSpecificOutput.additionalContext (or plain stdout) to the context. Both
# forms are translated into the documented systemMessage step.
if [ "$EVENT" = "SessionStart" ]; then
  "$PY" - "$_OUT_FILE" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8", errors="replace") as fh:
        raw = fh.read().strip()
except OSError:
    raw = ""
if not raw:
    sys.exit(0)
try:
    data = json.loads(raw)
except ValueError:
    data = None
text = ""
if isinstance(data, dict):
    specific = data.get("hookSpecificOutput")
    if isinstance(specific, dict):
        text = str(specific.get("additionalContext") or "")
    if not text:
        text = str(data.get("additionalContext") or "")
elif data is None:
    text = raw  # plain stdout is context in the Claude contract
if text:
    print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}))
PY
  exit 0
fi

exit 0
