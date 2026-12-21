#!/bin/bash
# hook: config-change-guard
# version: 1.0.2
# event: ConfigChange
# matcher: project_settings
# event_capability: hook-config-change
# protocol: tool-hook-v1
# description: Blocks the settings reload when a project settings edit removes all managed guard-hook registrations (repo-containment/orchestrator-guard) while their scripts stay deployed (opt-in per provider capability)
# enabled_by_default: false
# changelog: v1.0.2: #1594 -- containment of the changed path is decided on realpath-normalized paths inside the inspector and the file is opened with O_NOFOLLOW, so '..' segments or a symlinked directory/file can no longer pass the string-prefix test (fail open for anything foreign, unresolvable or linked). v1.0.1: review finding -- project-root resolution moved to the shared hook_project_root (hook_common.sh 1.16.0, dirname fixed-point break for a relative cwd). v1.0.0: #1533 -- new hook for the documented ConfigChange decision event (https://code.claude.com/docs/en/hooks, retrieved 2026-11-30). On a project-settings change it re-reads the changed settings file and refuses the reload (exit 2, documented block form; the reason is accepted but only written to the debug log) when the file still has a hooks section but registers NONE of the managed guard hooks (repo-containment, orchestrator-guard) that `.agent-meta-managed` lists as deployed. This protects settings.json from edits that silently disable the guards. Deliberately narrow: policy/user/local/skills sources, a missing or unparsable file, a non-object document, a missing hooks section or any unreadable index let the change through (fail open -- false positives are worse than a miss). The hook only blocks the RELOAD; the file edit itself is not undone.

set -uo pipefail

# Claude Code passes the ConfigChange context as JSON on stdin:
#   {"hook_event_name": "ConfigChange", "source": "project_settings"|
#    "user_settings"|"local_settings"|"policy_settings"|"skills",
#    "file_path": "<changed file>", "cwd": ..., "session_id": ...}
# Decision control (documented): exit 2 or {"decision": "block"} skips the
# reload; policy_settings can never be blocked. This hook uses exit 2.
# Not a security boundary: every unknown shape fails OPEN (exit 0).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
declare -F hook_json_get >/dev/null 2>&1 || exit 0

INPUT=$(cat)
EVENT=$(hook_json_get "$INPUT" "hook_event_name")
[ "$EVENT" = "ConfigChange" ] || exit 0   # missing/foreign event: never guess

# Only the project settings file is guarded: user settings are not this
# project's guards, local settings legitimately carry no hook entries, and a
# policy change can never be blocked anyway. One matcher in the registration
# (`project_settings`) plus this in-script filter keep the narrow scope even
# when the hook is invoked directly.
SOURCE=$(hook_json_get "$INPUT" "source")
[ "$SOURCE" = "project_settings" ] || exit 0

CHANGED_FILE=$(hook_json_get "$INPUT" "file_path")
[ -n "$CHANGED_FILE" ] || exit 0

# Project root resolution is shared (hooks/1-generic/lib/hook_common.sh
# hook_project_root): AM_PROJECT_DIR first, else a walk-up from the payload
# cwd for .meta-config/, else the deployment layout.
PROJECT_ROOT=$(hook_project_root "$INPUT" "$SCRIPT_DIR")
[ -n "$PROJECT_ROOT" ] || exit 0
PROJECT_ROOT="${PROJECT_ROOT%/}"

# The changed file must be inside this project (a foreign path is not ours).
# Decided on realpath-normalized paths inside the inspector below: a pure
# string-prefix test here let '..' segments and a symlinked directory (or a
# symlinked settings file) through and read a file outside the project (#1594).
# Anything foreign, unresolvable, missing or linked allows the reload (exit 0).

# Managed guard hooks currently deployed next to this script. No index or no
# guard entry: nothing to protect. A plain string keeps the hook bash-3.2-safe
# (an empty array under `set -u` is "unbound" in bash 3.2).
INDEX="$SCRIPT_DIR/.agent-meta-managed"
[ -r "$INDEX" ] || exit 0
GUARDS=""
for guard in repo-containment orchestrator-guard; do
  if grep -qx "$guard.sh" "$INDEX" 2>/dev/null; then
    GUARDS="$GUARDS $guard"
  fi
done
[ -n "$GUARDS" ] || exit 0

_PY="$(hook_python_bin)"
[ -n "$_PY" ] || exit 0

# Inspect the changed file: a hooks section that lost EVERY guard registration
# is the self-disable case. Exit 2 = block the reload, 0 = allow (or foreign).
# shellcheck disable=SC2086  # deliberate word splitting: one argv per guard
"$_PY" - "$CHANGED_FILE" "$PROJECT_ROOT" $GUARDS <<'PY'
import json
import os
import sys

path, root = sys.argv[1], sys.argv[2]
guards = sys.argv[3:]


def contained(raw, root_raw):
    """True when *raw* resolves inside *root_raw* (realpath, not a prefix)."""
    try:
        root_real = os.path.normcase(os.path.realpath(root_raw))
        real = os.path.normcase(os.path.realpath(raw))
    except (OSError, ValueError):
        return False
    if real == root_real:
        return False
    try:
        return os.path.commonpath([root_real, real]) == root_real
    except ValueError:  # different drives / mixed absolute-relative
        return False


if not contained(path, root):
    sys.exit(0)  # foreign path, or one that escapes via '..' / a link
try:
    # O_NOFOLLOW: a settings file swapped for a link is never read through.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
except OSError:
    sys.exit(0)  # missing, unreadable or a symlink: fail open
with os.fdopen(fd, encoding="utf-8") as fh:
    try:
        document = json.load(fh)
    except (OSError, ValueError):
        sys.exit(0)  # unreadable / not JSON: fail open
if not isinstance(document, dict):
    sys.exit(0)
hooks = document.get("hooks")
if not isinstance(hooks, dict):
    # No hooks section at all: could be a fresh file or a full rewrite we
    # cannot attribute -- miss instead of a false positive.
    sys.exit(0)
def commands(node):
    # Only actual command strings register a guard: a matcher, a key or any
    # other text mentioning the filename must not count (issue #1593).
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "command" and isinstance(value, str):
                yield value
            else:
                yield from commands(value)
    elif isinstance(node, list):
        for item in node:
            yield from commands(item)


registered = "\n".join(commands(hooks))
if any(guard in registered for guard in guards):
    sys.exit(0)  # at least one guard still registered
sys.exit(2)
PY
_RC=$?

if [ "$_RC" -eq 2 ]; then
  echo "config-change-guard: project settings reload blocked -- the changed" \
       "settings file no longer registers any managed guard hook" \
       "(${GUARDS# }). Restore the hook entries or remove them from" \
       "$INDEX by disabling the hooks in .meta-config/project.yaml and re-running sync." >&2
  exit 2
fi
exit 0
