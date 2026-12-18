#!/bin/bash
# hook: viz-log
# version: 1.2.0
# event: PreToolUse
# description: Automatically logs all tool calls to .meta-viz/events.jsonl for session visualization
# changelog: 1.2.0: issue #1238c2 -- delegate event construction and append logging to the deployed flat hook_gate_viz_log.py module; preserve the event schema, command preview, fail-open error handling and exit code 0
# enabled_by_default: false
#
# This hook is managed by agent-meta sync.py.
# It is ALWAYS copied (and tracked in .claude/hooks/.agent-meta-managed); only
# its registration in the provider's hook configuration is conditional: sync.py
# registers it only when viz.enabled is true, viz.mode is "dynamic" or "full",
# and viz.event_source is "hook". Otherwise it stays on disk, unregistered.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK_LIB_DIR="$SCRIPT_DIR/lib"

# Not a security boundary (best-effort session-visualization logging only)
# — fails open (exit 0) if python is unavailable, same as before (issue
# #595 only hardens the fail-closed guards, not every hook that uses
# python). The interpreter comes from the shared hook_python_bin helper so
# a python-only PATH works too (issue #1593).
# shellcheck source=lib/hook_common.sh
source "$HOOK_LIB_DIR/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
_PY="$(hook_python_bin)"

"$_PY" "$HOOK_LIB_DIR/hook_gate_viz_log.py" 2>/dev/null
exit 0
