#!/bin/bash
# hook: sync-on-config-change
# version: 1.7.0
# event: PostToolUse
# matcher: Write|Edit
# extra_events: PostToolUseFailure=hook-post-tool-use-failure:Write|Edit, FileChanged=hook-file-changed:project.yaml|project.yaml.local
# protocol: tool-hook-v1
# description: Re-run scripts/sync.py when .meta-config/project.yaml changes
# changelog: v1.7.0: #1593 -- the config filter runs on the resolved project root instead of a `*.meta-config/project.yaml` suffix glob checked before any root existed (a foreign or nested checkout's config used to pass the filter and sync the wrong project); relative payload paths are anchored at the payload cwd, symlinked spellings compare canonically. The bash timeout watcher (`timeout` absent) verifies the child's identity (ppid + start time, /proc or ps) before signalling, so a recycled PID can no longer kill an unrelated process; an unknown identity means no signal. v1.6.0: #1529 -- the hook can be registered for PostToolUseFailure and FileChanged behind the provider-capabilities flags `hook-post-tool-use-failure` / `hook-file-changed` (declared via the new `# extra_events:` header; default off, registration unchanged). The failure gate now also reads the documented PostToolUseFailure fields `error` and `is_interrupt` (clean replacement for the dead `tool_result.exit_code` gate, which stays as documented Legacy branch). A FileChanged payload (`file_path`, `event` change|add|unlink, no tool context, no decision control) syncs on change|add of the watched config paths, so an editor write is caught too. v1.5.0: #832 -- also watches the local config overlay `.meta-config/project.yaml.local` (the JSON config has no overlay; the legacy root paths stay unobserved). v1.4.0: #1410 -- the success gate reads the documented PostToolUse field `tool_response` (non-string and interrupted != true = success; a string = failure, no sync); `tool_result.exit_code`/`is_error` survive as the documented Legacy branch and are honoured in addition to `tool_response`; an empty-string tool_response is not distinguishable from an object (fail-open); a payload with neither keeps the fail-open reading. v1.3.0: MB-3 review fix (F1/F9, docs/plans/systemaudit-umsetzungsplan-2026-11-25.md) -- the sync.py lookup also accepts the documented submodule checkout at <project>/external/agent-meta (after <project>/.agent-meta, still cwd-independent), so a project that vendors agent-meta there syncs instead of silently skipping; the deployment-layout root is computed once and shared by the root fallback and the sync.py lookup (behaviour-neutral). v1.2.0: MB-3 -- the hook runs the project's real scripts/sync.py (subprocess with a hard timeout) instead of queueing a lifecycle task, so the hook name and its effect match. sync.py is located cwd-independently: explicit SOC_AGENT_META_ROOT override, else <project>/.agent-meta (submodule deployment), else the hook's deployment layout when that layout IS the project (agent-meta self-hosting). The project root comes from adapter-owned AM_PROJECT_DIR, else a payload-cwd walk-up (nested .agent-meta checkouts skipped, kept only as fallback), else the deployment layout. A successful-tool-result gate (see v1.4.0) and a SOC_SYNC_ON_CONFIG_CHANGE=1 child marker that stops the hook from feeding back into itself. Unchanged: the single-pass payload parse, the Write|Edit-only and config-path-only filtering, and the fail-open policy (always exit 0).
# enabled_by_default: false

set -uo pipefail

# Claude Code passes the tool-event context (PostToolUse/PostToolUseFailure) or
# the FileChanged context as JSON on stdin. This hook is a post-write
# automation, NOT a gate: it always exits 0 and never blocks or fails the
# (already-completed) write call.
#
# Events (#1529): the base registration is PostToolUse (matcher Write|Edit).
# `# extra_events:` opts a provider into further registrations behind its
# config/provider-capabilities.yaml flags (default off):
#   PostToolUseFailure -- the payload carries `error` (string) and
#     `is_interrupt` (bool); the failure gate below reads them.
#   FileChanged -- the payload carries `file_path` and `event`
#     (change|add|unlink; no decision control) and fires whatever wrote the
#     file (editor, Bash, external process). Its matcher builds the literal
#     filename watch list; a `.meta-config/` path is watched only when a
#     SessionStart/CwdChanged hook also returns it as `watchPaths` (sibling
#     mechanic, out of scope here) -- the hook filters any watched path that
#     matches, so it works as soon as the path is watched.
#
# Not a security boundary — fails OPEN (exit 0) if the shared helper lib, a
# python interpreter, a runnable sync.py, or the project config is unavailable
# (issue #595 only hardens the fail-closed guards, not every hook that uses
# python3).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0
declare -F hook_json_get_many >/dev/null 2>&1 || exit 0

# Recursion brake: sync.py is started with this marker exported, so a sync
# that transitively reaches this hook again returns before spawning another
# sync. The hook can only fire on tool calls and a subprocess write is not a
# tool call, so this is defense in depth, not the primary guard.
if [ "${SOC_SYNC_ON_CONFIG_CHANGE:-}" = "1" ]; then
  exit 0
fi

# Failure gate. PostToolUse documents the tool result as `tool_response`: an
# OBJECT on success (Bash: stdout/stderr/interrupted/...; Write/Edit:
# filePath/success/...), a plain STRING on failure. hook_json_get_many reads an
# object as an empty field and a string as its text, so a NON-EMPTY
# `tool_response` is a failure and `tool_response.interrupted == true` is a
# failure. PostToolUseFailure (#1529) documents `error` (string) and
# `is_interrupt` (bool) instead -- the clean replacement for the dead
# exit-code gate. The older `tool_result.exit_code` / `tool_result.is_error`
# payload is ALSO honoured as the documented Legacy branch (a failing legacy
# field blocks even next to a `tool_response`); a payload carrying none of the
# fields keeps the fail-open reading.
# Known limitation (fail-open): an empty-string, absent or object
# `tool_response` cannot be told apart here (all read as an empty field), so
# an empty-string failure response is treated as success.
_post_tool_failed() {
  # args: tool_response interrupted [legacy exit_code] [legacy is_error]
  #       [error] [is_interrupt]
  [ -z "$1" ] || return 0
  case "$2" in true|True|1) return 0 ;; esac
  case "${3:-}" in ""|0) ;; *) return 0 ;; esac
  case "${4:-}" in ""|0|false|False) ;; *) return 0 ;; esac
  [ -z "${5:-}" ] || return 0
  case "${6:-}" in true|True|1) return 0 ;; esac
  return 1
}

INPUT=$(cat)
# ONE interpreter start reads all fields (issue #1161 Pkt5). This hook is
# informational and fails OPEN, so a failed parse (rc 1, no output) simply
# skips the re-sync. bash 3.2: `read -r -d ''`, no eval/mapfile.
_P_FAIL=0
{
  IFS= read -r -d '' _P_TOOL_NAME || _P_FAIL=1
  IFS= read -r -d '' _P_FILE_PATH || _P_FAIL=1
  IFS= read -r -d '' _P_RESPONSE  || _P_FAIL=1
  IFS= read -r -d '' _P_INTERRUPT || _P_FAIL=1
  IFS= read -r -d '' _P_EXIT_CODE || _P_FAIL=1
  IFS= read -r -d '' _P_IS_ERROR  || _P_FAIL=1
  IFS= read -r -d '' _P_ERROR     || _P_FAIL=1
  IFS= read -r -d '' _P_IS_INTERRUPT || _P_FAIL=1
  IFS= read -r -d '' _P_HOOK_EVENT || _P_FAIL=1
  IFS= read -r -d '' _P_FCHANGED_PATH || _P_FAIL=1
  IFS= read -r -d '' _P_FCHANGED_EVENT || _P_FAIL=1
  IFS= read -r -d '' _P_CWD       || _P_FAIL=1
  IFS= read -r -d '' _P_TRAILER   || _P_FAIL=1
} < <(hook_json_get_many "$INPUT" tool_name tool_input.file_path \
      tool_response tool_response.interrupted \
      tool_result.exit_code tool_result.is_error \
      error is_interrupt hook_event_name file_path event cwd)
if [ "$_P_FAIL" -ne 0 ] || [ "${_P_TRAILER:-}" != "ok" ]; then
  exit 0
fi

if [ "$_P_HOOK_EVENT" = "FileChanged" ]; then
  # FileChanged (#1529): no tool context and no decision control. A deleted
  # file (`unlink`) is not synced -- there is no config left to read.
  FILE_PATH="$_P_FCHANGED_PATH"
  case "$_P_FCHANGED_EVENT" in
    change|add|"") ;;
    *) exit 0 ;;
  esac
else
  TOOL_NAME="$_P_TOOL_NAME"
  FILE_PATH="$_P_FILE_PATH"
  # Only intercept file-writing tools
  [ "$TOOL_NAME" = "Write" ] || [ "$TOOL_NAME" = "Edit" ] || exit 0
  # Only intercept SUCCESSFUL writes (#1410, #1529): see _post_tool_failed.
  if _post_tool_failed "$_P_RESPONSE" "$_P_INTERRUPT" "$_P_EXIT_CODE" \
       "$_P_IS_ERROR" "$_P_ERROR" "$_P_IS_INTERRUPT"; then
    exit 0
  fi
fi

# --- Project root ---------------------------------------------------------
# Thin wrapper: a deployed lib older than hook_common 1.12.0 has no
# hook_is_meta_submodule_dir; treat that as "not a meta submodule" instead of
# letting a missing function abort the walk.
_is_meta_submodule() {
  declare -F hook_is_meta_submodule_dir >/dev/null 2>&1 || return 1
  hook_is_meta_submodule_dir "$1"
}

# Root order:
# 1) adapter-owned AM_PROJECT_DIR when it carries .meta-config/,
# 2) else the nearest ancestor of the payload cwd that carries .meta-config/,
#    skipping nested .agent-meta / external/agent-meta checkouts (they carry
#    their own .meta-config/ and would otherwise outrank the session project;
#    a walk that only finds such a checkout keeps it as fallback),
# 3) else the deployment layout: the hook lives at <root>/hooks/1-generic or
#    at <root>/.claude/hooks, both two levels below the project root.
# The deployment root is needed twice (root fallback here, sync.py lookup
# below): one computation keeps the two candidates identical.
_DEPLOY_ROOT="$(dirname "$(dirname "$SCRIPT_DIR")")"
ROOT=""
if [ -n "${AM_PROJECT_DIR:-}" ] && [ -d "$AM_PROJECT_DIR/.meta-config" ]; then
  ROOT="$AM_PROJECT_DIR"
else
  _META_FALLBACK=""
  case "${_P_CWD:-}" in
    /*)
      _DIR="$_P_CWD"
      while [ -n "$_DIR" ] && [ "$_DIR" != "/" ]; do
        if [ -d "$_DIR/.meta-config" ]; then
          if _is_meta_submodule "$_DIR"; then
            [ -n "$_META_FALLBACK" ] || _META_FALLBACK="$_DIR"
          else
            ROOT="$_DIR"
            break
          fi
        fi
        _DIR="$(dirname "$_DIR")"
      done
      ;;
  esac
  [ -n "$ROOT" ] || ROOT="$_META_FALLBACK"
fi
if [ -z "$ROOT" ]; then
  if [ -d "$_DEPLOY_ROOT/.meta-config" ]; then
    ROOT="$_DEPLOY_ROOT"
  fi
fi
[ -n "$ROOT" ] || exit 0
# The hook only makes sense for a project that carries the config it reacts to.
[ -f "$ROOT/.meta-config/project.yaml" ] || exit 0

# --- Only the resolved project's own config --------------------------------
# The watch filter used to be a suffix glob (`*.meta-config/project.yaml`)
# decided BEFORE any root existed (#1593): a write to a foreign or nested
# checkout's config passed the filter, and the hook then synced whichever root
# happened to resolve. It now runs on the resolved root, so only the file the
# sync will actually read can trigger it.
_ROOT_REAL="$ROOT"
if command -v realpath >/dev/null 2>&1; then
  _ROOT_REAL="$(realpath "$ROOT" 2>/dev/null)" || _ROOT_REAL="$ROOT"
fi
_ROOT_REAL="${_ROOT_REAL#/private}"

_is_root_config() {
  local path="$1" real
  [ -n "$path" ] || return 1
  case "$path" in
    /*) ;;
    *)
      # A relative payload path only means something with a known cwd.
      case "${_P_CWD:-}" in
        /*) path="${_P_CWD%/}/$path" ;;
        *) return 1 ;;
      esac
      ;;
  esac
  case "$path" in
    "$ROOT"/.meta-config/project.yaml) return 0 ;;
    "$ROOT"/.meta-config/project.yaml.local) return 0 ;;
  esac
  # A symlinked spelling of the same file (macOS /tmp -> /private/tmp) still
  # belongs to this root: compare canonical paths when realpath exists.
  command -v realpath >/dev/null 2>&1 || return 1
  real="$(realpath "$path" 2>/dev/null)" || return 1
  real="${real#/private}"
  case "$real" in
    "$_ROOT_REAL"/.meta-config/project.yaml) return 0 ;;
    "$_ROOT_REAL"/.meta-config/project.yaml.local) return 0 ;;
  esac
  return 1
}

_is_root_config "$FILE_PATH" || exit 0

# --- Locate sync.py -------------------------------------------------------
# Order: explicit override (tests/CI) → the project's .agent-meta submodule →
# the project's external/agent-meta checkout (the other documented submodule
# location) → the deployment layout, but only when that layout IS the project
# (agent-meta self-hosting). A deployed hook must never borrow a sync.py from
# an unrelated enclosing tree, so both submodule candidates are anchored at the
# resolved project root and stay independent of the hook's process cwd.
_has_sync() { [ -f "$1/scripts/sync.py" ]; }

AM_ROOT=""
if [ -n "${SOC_AGENT_META_ROOT:-}" ] && _has_sync "$SOC_AGENT_META_ROOT"; then
  AM_ROOT="$SOC_AGENT_META_ROOT"
elif _has_sync "$ROOT/.agent-meta"; then
  AM_ROOT="$ROOT/.agent-meta"
elif _has_sync "$ROOT/external/agent-meta"; then
  AM_ROOT="$ROOT/external/agent-meta"
elif _has_sync "$_DEPLOY_ROOT" && [ "$_DEPLOY_ROOT" = "$ROOT" ]; then
  AM_ROOT="$ROOT"
fi
[ -n "$AM_ROOT" ] || exit 0
SYNC_PY="$AM_ROOT/scripts/sync.py"

_PY="$(hook_python_bin)"
[ -n "$_PY" ] || exit 0

# Hard upper bound for the child. `timeout` when available (coreutils), else
# the same bound with a plain bash watcher (macOS ships no `timeout`). Default
# 60 s: the hook runs inside the post-write latency budget of one tool call.
TIMEOUT_SECS="${SOC_SYNC_TIMEOUT:-60}"
case "$TIMEOUT_SECS" in
  ''|*[!0-9]*) TIMEOUT_SECS=60 ;;
esac
[ "$TIMEOUT_SECS" -gt 0 ] || TIMEOUT_SECS=60

# Identity of a live process: parent pid + start time. The watcher below signals
# a PID only while this value is unchanged, because a finished child's PID can
# be recycled by an unrelated process before the (much longer) sleep ends
# (#1593). Unknown identity = "" and therefore no signal at all.
_proc_identity() {
  local pid="$1" out=""
  [ -n "$pid" ] || return 0
  if [ -r "/proc/$pid/stat" ]; then
    # "<pid> (<comm>) <state> <ppid> … <starttime> …"; comm may contain spaces
    # and parens, so strip through the LAST ')' and take ppid + starttime.
    out="$(awk '{ sub(/^.*\) /, ""); print $2 " " $20 }' "/proc/$pid/stat" 2>/dev/null)"
  fi
  if [ -z "$out" ] && command -v ps >/dev/null 2>&1; then
    # macOS/BSD: no /proc; the start time plays the role of the starttime field.
    out="$(ps -o ppid= -o lstart= -p "$pid" 2>/dev/null | tr -s ' ' ' ')"
  fi
  printf '%s' "$out"
}

# Signal a PID only when it still is the process run_with_timeout started.
_timeout_watcher() {
  # args: secs pid identity
  sleep "$1"
  [ -n "$3" ] || return 0                        # identity unknown: never signal
  [ "$(_proc_identity "$2")" = "$3" ] || return 0 # PID recycled: not our child
  kill -TERM "$2" 2>/dev/null
}

run_with_timeout() {
  local secs="$1"
  shift
  if command -v timeout >/dev/null 2>&1; then
    timeout "$secs" "$@"
    return $?
  fi
  "$@" &
  local cmd_pid=$!
  local cmd_id
  cmd_id="$(_proc_identity "$cmd_pid")"
  _timeout_watcher "$secs" "$cmd_pid" "$cmd_id" >/dev/null 2>&1 &
  local watcher_pid=$!
  wait "$cmd_pid"
  local rc=$?
  # The watcher is an unreaped child of this shell here, so its PID cannot have
  # been recycled yet -- this kill needs no identity check.
  kill "$watcher_pid" 2>/dev/null
  wait "$watcher_pid" 2>/dev/null
  return $rc
}

# Subshell: the `cd` must not leak into the hook's own process. sync.py gets
# the config path explicitly (an absolute path also keeps it away from the
# interactive setup wizard, which a bare `sync.py` would start when its cwd has
# no config), while the cwd is still set to the project root so every relative
# path sync.py resolves (config lookup, .agent-meta submodule, tmp-sink)
# points at the same project.
(
  cd "$ROOT" || exit 1
  export AM_PROJECT_DIR="$ROOT"
  export SOC_SYNC_ON_CONFIG_CHANGE=1
  run_with_timeout "$TIMEOUT_SECS" "$_PY" "$SYNC_PY" \
    --config "$ROOT/.meta-config/project.yaml"
) >/dev/null 2>&1 </dev/null
_RC=$?

if [ "$_RC" -ne 0 ]; then
  echo "sync-on-config-change: scripts/sync.py did not finish (rc=$_RC);" \
       ".meta-config/project.yaml is changed but not synced — run 'python3 scripts/sync.py' manually" >&2
fi

exit 0
