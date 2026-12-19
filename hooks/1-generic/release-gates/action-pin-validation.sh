#!/bin/bash
# hook: action-pin-validation
# version: 1.2.0
# event: Manual
# description: Pre-release gate — validates that every pinned GitHub Action ref (tag or full SHA) in .github/workflows/*.yml still exists upstream
# changelog: v1.2.0: #1594 -- every ref is percent-encoded before it enters the api path (a tag such as `v1.2.3+meta` used to query a different, wrongly split ref), and a gh failure is classified instead of reported as a blanket "not found": HTTP 404 / "Not Found" means the pin is gone, any other failure (auth, rate limit, network) is reported as unverified so a transient error is never mistaken for a deleted action. Both block the release; only the pinned ref is ever claimed missing.
# enabled_by_default: false

# --- Gate contract (see docs/RELEASE_GATES.md in the agent-meta checkout, or .agent-meta/docs/RELEASE_GATES.md as a submodule) ---
# Run standalone (`bash release-gates/action-pin-validation.sh`) or via the
# release-gates/ dispatcher (pre-release-check.sh). Exit 0 = pass or
# self-skip (disabled, or prerequisites missing). Exit non-zero = fail,
# blocks the release. A missing/broken shared hook lib fails closed (exit 1).

set -uo pipefail

PROJECT_ROOT="${PROJECT_ROOT:-$PWD}"
cd "$PROJECT_ROOT" || exit 1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK_LIB_DIR="$SCRIPT_DIR/../lib"
# Fail closed (issue #1594 B11): a missing/broken shared lib is a broken
# deployment, not a reason to pass a release gate silently.
if ! source "$HOOK_LIB_DIR/hook_common.sh" 2>/dev/null; then
  echo "[FAIL] action-pin-validation: shared hook lib not found or unreadable at $HOOK_LIB_DIR/hook_common.sh — release blocked (fail-closed)"
  exit 1
fi

GATE_NAME="action-pin-validation"

# --- Enabled/disabled ---
# Baked at sync-time by scripts/lib/hooks.py::sync_release_gates() from
# dod.resolve_release_gates() (project.yaml `release-gates.action-pin-validation.enabled`
# > dod-preset default > this header's `enabled_by_default`). The `:=` form
# only assigns when the var is still unset, so an explicit
# `PRE_RELEASE_GATE_ENABLED=false bash release-gates/action-pin-validation.sh`
# always wins for a one-off, single-gate override. Shared skip/message logic
# lives in hook_gate_check_enabled() (lib/hook_common.sh).
: "${PRE_RELEASE_GATE_ENABLED:={{RELEASE_GATE_ENABLED_DEFAULT}}}"
hook_gate_check_enabled "$GATE_NAME" || exit 0

if ! compgen -G ".github/workflows/*.yml" >/dev/null 2>&1 && ! compgen -G ".github/workflows/*.yaml" >/dev/null 2>&1; then
  echo "[SKIP] $GATE_NAME: no .github/workflows/*.yml found"
  exit 0
fi

if ! command -v gh &>/dev/null; then
  echo "[SKIP] $GATE_NAME: gh CLI not installed — install/authenticate it to enable this gate"
  exit 0
fi

if ! gh auth status &>/dev/null; then
  echo "[SKIP] $GATE_NAME: gh CLI not authenticated — run 'gh auth login' to enable this gate"
  exit 0
fi

# Pin extraction (#1594): the ref is any non-space run and may be quoted, so a
# tag like `v1.2.3+meta` or a branch ref like `feat/x` is verified as a whole
# instead of being truncated to the first character outside [A-Za-z0-9_.-] (that
# truncation queried a different ref and then blamed the action).
pins=$(grep -hoE 'uses:[[:space:]]*["'\'']?[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[^[:space:]"'\'']+' \
    .github/workflows/*.yml .github/workflows/*.yaml 2>/dev/null \
  | sed -E 's/^uses:[[:space:]]*["'\'']?//' | sort -u)

# Percent-encode one path segment (#1594). The api path is built by string
# concatenation, so an unencoded ref ('v1.2.3+meta', 'a#b') silently addresses a
# different resource. LC_ALL=C keeps the loop byte-wise; every ref byte outside
# the unreserved set becomes %XX.
_urlencode_segment() {
  local LC_ALL=C
  local input="$1" out="" i ch hex
  for ((i = 0; i < ${#input}; i++)); do
    ch="${input:i:1}"
    case "$ch" in
      [A-Za-z0-9._~-]) out+="$ch" ;;
      *)
        printf -v hex '%%%02X' "'$ch"
        out+="$hex"
        ;;
    esac
  done
  printf '%s' "$out"
}

# One api lookup. Returns 0 = exists, 1 = upstream says it does not exist,
# 2 = the lookup failed for another reason (auth, rate limit, network). The
# caller must not report case 2 as a missing pin: distinguishing it is the
# point of the classification (#1594).
_gh_api_exists() {
  local path="$1" detail status
  if detail=$(gh api "$path" 2>&1 >/dev/null); then
    return 0
  fi
  if printf '%s' "$detail" | grep -qiE 'HTTP 404|not found'; then
    return 1
  fi
  # gh always prefixes its own errors with 'gh: '; a real diagnostic without an
  # HTTP status is a transport/auth problem. With no diagnostic at all the
  # failure is indistinguishable from a missing ref, so it stays "missing".
  status="$(printf '%s' "$detail" | grep -oE 'HTTP [0-9]{3}' | head -n 1)"
  if [ -n "$status" ] \
     || printf '%s' "$detail" | grep -qiE 'rate limit|bad credentials|authentication|not logged|dial tcp|could not resolve|timeout|connection (refused|reset|timed out)|no such host'; then
    _GH_DETAIL="$(printf '%s' "$detail" | tail -n 1)"
    return 2
  fi
  return 1
}

HAD_FAILURE=false
while IFS= read -r pin; do
  [ -z "$pin" ] && continue
  repo_part="${pin%@*}"
  ref="${pin##*@}"
  owner="${repo_part%%/*}"
  repo="${repo_part#*/}"
  # actions/checkout-style repos can have subpaths (owner/repo/subdir) —
  # keep only owner/repo for the API call.
  repo="$(printf '%s' "$repo" | cut -d/ -f1)"
  encoded_ref="$(_urlencode_segment "$ref")"

  if [[ "$ref" =~ ^[0-9a-fA-F]{40}$ ]]; then
    # Full SHA pin — verify the commit still exists upstream.
    endpoint="repos/$owner/$repo/commits/$encoded_ref"
    kind="commit"
  else
    # Assume tag pin — verify the tag ref still exists.
    endpoint="repos/$owner/$repo/git/ref/tags/$encoded_ref"
    kind="tag"
  fi

  _GH_DETAIL=""
  _gh_api_exists "$endpoint"
  case "$?" in
    0) ;;
    1)
      echo "[FAIL] $GATE_NAME: $owner/$repo@$ref — $kind not found upstream (moved/deleted?)"
      HAD_FAILURE=true
      ;;
    *)
      echo "[FAIL] $GATE_NAME: $owner/$repo@$ref — could not verify the $kind (gh: ${_GH_DETAIL:-unknown error});" \
           "this is NOT a missing pin — retry after fixing auth/network/rate limits"
      HAD_FAILURE=true
      ;;
  esac
done <<< "$pins"

if [ "$HAD_FAILURE" = "true" ]; then
  exit 1
fi
echo "[INFO] $GATE_NAME: all action pins verified"
exit 0
