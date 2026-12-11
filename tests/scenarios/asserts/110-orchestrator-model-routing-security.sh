#!/bin/bash
# Scenario assert for 110-orchestrator-model-routing-security.
# (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-11, AC-10/AC-20.)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness has already run dry-run + real sync +
# `--validate`/`--validate-config-only` on this project (rc 0 is a precondition
# for this assert).
#
# The fixture is an Opencode free-only pool (ignore-tiers + ignore-preferred,
# free collector populated) with the security-critical role `code-reviewer`
# active and `allow-free-for-security: true`. The negative case (no opt-in ->
# exit 1, `model-routing.security-free-only`) is covered by
# tests/test_orchestrator_model_routing_config.py::test_security_free_only and
# is deliberately NOT duplicated here.
#
# Profile split (registry.md: the `dev` profile runs only
# `--validate-config-only`, which skips the source consistency scan):
#   always   validate rc 0, and the code-reviewer model is the first free-pool
#            entry (the opt-in lets a security role take a free model).
#   release  additionally the consistency WARNING
#            `model-routing.security-free-optin` in the validate log.
# Exit 0 = all assertions hold.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (110-orchestrator-model-routing-security): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (110-orchestrator-model-routing-security): $*"
    exit 1
}

LOG_DIR=".scenario-logs"
[ -d "$LOG_DIR" ] || fail "harness log dir missing: $LOG_DIR"

SECURITY_AGENT=".opencode/agents/code-reviewer.md"
[ -f "$SECURITY_AGENT" ] || fail "missing generated security role: $SECURITY_AGENT"

# --- 1. Validate rc 0 (both profiles; the harness already gates on it). ------
validate_rc="$(cat "$LOG_DIR/validate.rc" 2>/dev/null || echo missing)"
[ "$validate_rc" = "0" ] || fail "validation must exit 0 (recorded rc: $validate_rc)"

# --- 2. The security role's model comes from the FREE pool. -----------------
# The expected value is read from the fixture (first free-models entry), so the
# assert proves the pool source instead of hardcoding a model ID.
python3 - "$SECURITY_AGENT" <<'PY' || fail "code-reviewer model is not the first free-pool entry"
import re
import sys

import yaml

project = yaml.safe_load(open(".meta-config/project.yaml", encoding="utf-8")) or {}
scope = (
    ((project.get("orchestrator") or {}).get("provider-overrides") or {}).get("Opencode")
    or {}
)
free = [entry["model"] if isinstance(entry, dict) else entry for entry in scope.get("free-models") or []]
assert free, "fixture has no free-models entries"
expected = free[0]

text = open(sys.argv[1], encoding="utf-8").read()
parts = text.split("---", 2)
assert len(parts) >= 3, "no YAML frontmatter"
fields = {}
for line in parts[1].splitlines():
    match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
    if match:
        fields[match.group(1)] = match.group(2).strip().strip("\"'")
model = fields.get("model")
assert model == expected, f"expected free-pool model {expected!r}, got {model!r}"
assert model in free, f"{model!r} is not in the free-models pool {free!r}"
PY

# --- 3. release only: the opt-in is visible as a consistency WARNING. -------
# `dev` runs `--validate-config-only`, which skips the source consistency scan
# (registry.md), so the WARNING can only be asserted in the release profile.
if [ "${SCENARIO_PROFILE:-release}" = "release" ]; then
    grep -qF "model-routing.security-free-optin" "$LOG_DIR/validate.log" \
        || fail "consistency WARNING model-routing.security-free-optin missing in $LOG_DIR/validate.log"
    grep -qF "[WRN]" "$LOG_DIR/validate.log" \
        || fail "expected a WRN severity line for model-routing.security-free-optin"
fi

echo "ASSERT OK (110-orchestrator-model-routing-security): security role on the free pool under the opt-in, validate rc 0${SCENARIO_PROFILE:+ (profile: $SCENARIO_PROFILE)}"
