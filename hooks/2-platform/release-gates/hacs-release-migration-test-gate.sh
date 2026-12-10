#!/bin/bash
# hook: release-migration-test-gate
# version: 1.0.0
# event: Manual
# description: Pre-release gate (HACS) — blocks a release when manifest.VERSION differs from the last git tag and a config-entry migration exists without a matching migration test
# enabled_by_default: false

# --- Gate contract (see docs/RELEASE_GATES.md in the agent-meta checkout, or .agent-meta/docs/RELEASE_GATES.md as a submodule) ---
# Run standalone (`bash release-gates/release-migration-test-gate.sh`) or via
# the release-gates/ dispatcher (pre-release-check.sh). Exit 0 = pass or
# self-skip (disabled, or prerequisites missing). Exit non-zero = fail,
# blocks the release.

set -u

PROJECT_ROOT="${PROJECT_ROOT:-$PWD}"
cd "$PROJECT_ROOT" || exit 1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/../lib/hook_common.sh" 2>/dev/null || exit 0

GATE_NAME="release-migration-test-gate"

# --- Enabled/disabled ---
# Baked at sync-time by scripts/lib/hooks.py::sync_release_gates() from
# dod.resolve_release_gates() (project.yaml `release-gates.release-migration-test-gate.enabled`
# > dod-preset default > this header's `enabled_by_default`). The `:=` form
# only assigns when the var is still unset, so an explicit
# `PRE_RELEASE_GATE_ENABLED=false bash release-gates/release-migration-test-gate.sh`
# always wins for a one-off, single-gate override. Shared skip/message logic
# lives in hook_gate_check_enabled() (lib/hook_common.sh).
: "${PRE_RELEASE_GATE_ENABLED:={{RELEASE_GATE_ENABLED_DEFAULT}}}"
hook_gate_check_enabled "$GATE_NAME" || exit 0

# --- Integration manifest ---
MANIFEST=""
for candidate in custom_components/*/manifest.json; do
  [ -f "$candidate" ] || continue
  MANIFEST="$candidate"
  break
done
if [ -z "$MANIFEST" ]; then
  echo "[SKIP] $GATE_NAME: no custom_components/*/manifest.json found"
  exit 0
fi

VERSION=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$MANIFEST" | head -n1)
if [ -z "$VERSION" ]; then
  echo "[SKIP] $GATE_NAME: no version in $MANIFEST"
  exit 0
fi

# Last released version = latest git tag (v-prefix stripped). Without a tag
# there is no provable bump, so there is nothing to enforce.
if ! command -v git &>/dev/null || ! git rev-parse --is-inside-work-tree &>/dev/null; then
  echo "[SKIP] $GATE_NAME: not a git checkout"
  exit 0
fi
TAG=$(git describe --tags --abbrev=0 2>/dev/null || true)
if [ -z "$TAG" ]; then
  echo "[SKIP] $GATE_NAME: no git tag to compare against"
  exit 0
fi
TAG_VERSION="${TAG#v}"
if [ "$VERSION" = "$TAG_VERSION" ]; then
  echo "[PASS] $GATE_NAME: manifest version $VERSION matches the last tag"
  exit 0
fi

# Release in progress (manifest differs from the last tag). Enforce only when a
# config-entry migration exists: the registered handler is the integration's own
# code, not a guess.
COMPONENT_DIR=$(dirname "$MANIFEST")
if ! grep -rqE "async_migrate_entry" "$COMPONENT_DIR" --include='*.py'; then
  echo "[PASS] $GATE_NAME: version $VERSION != tag $TAG, but no async_migrate_entry handler"
  exit 0
fi

# A migration needs a test that exercises it, not a checklist item: the project's
# test trees must reference the migration entry points.
if grep -rqE "async_migrate_entries?|migrate_entry" tests "$COMPONENT_DIR/tests" 2>/dev/null; then
  echo "[PASS] $GATE_NAME: migration test found for $VERSION (last tag $TAG)"
  exit 0
fi

echo "[FAIL] $GATE_NAME: $MANIFEST is at $VERSION (last tag $TAG) and defines async_migrate_entry,"
echo "       but no test references async_migrate_entries/async_migrate_entry."
echo "       Add the migration test matrix (see the hacs-tester agent) for the entry-version change before releasing."
exit 1
