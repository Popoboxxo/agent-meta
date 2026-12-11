#!/bin/bash
# Scenario assert for 109-orchestrator-model-routing.
# (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-11, AC-15/AC-20.)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness has already run dry-run + real sync +
# `--validate` on this project (rc 0 is a precondition for this assert).
#
# The fixture configures `model-routing: orchestrator-decides` globally with:
#   - Opencode: pin `opencode-go/kimi-k3`, ignore-tiers + ignore-preferred,
#     free collector active, `model-inherit-main-chat.Opencode: false`;
#   - Claude:   no ignore override, so tiers/free/preferred all stay active.
#
# Parts, precisely per file:
#   1. `.opencode/agents/orchestrator.md`: §4a present, `free:` line present,
#      NO `tiers:` line, NO `preferred:` line, degradation note present and the
#      frontmatter `model:` equal to the resolved pin.
#   2. `.claude/agents/orchestrator.md`: `tiers:` line with a model ID,
#      `preferred:` line present, free line present.
#   3. Exactly one orchestrator artifact per provider (no `orchestrator--*`).
# Exit 0 = all assertions hold.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (109-orchestrator-model-routing): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (109-orchestrator-model-routing): $*"
    exit 1
}

OPENCODE=".opencode/agents/orchestrator.md"
CLAUDE=".claude/agents/orchestrator.md"

[ -f "$OPENCODE" ] || fail "missing generated agent: $OPENCODE"
[ -f "$CLAUDE" ] || fail "missing generated agent: $CLAUDE"

# --- 1. Opencode: decides section, free-only pool, degraded, pinned model. ---
grep -qF "## 4a. Model routing (orchestrator-decides)" "$OPENCODE" \
    || fail "§4a missing in $OPENCODE (model-routing: orchestrator-decides)"
grep -qE "^- free: " "$OPENCODE" \
    || fail "free pool line missing in $OPENCODE (ignore-free is false)"
if grep -qE "^- tiers: " "$OPENCODE"; then
    fail "tiers pool line must be absent in $OPENCODE (ignore-tiers: true)"
fi
if grep -qE "^- preferred: " "$OPENCODE"; then
    fail "preferred pool line must be absent in $OPENCODE (ignore-preferred: true)"
fi
grep -qF "> **Degradiert:**" "$OPENCODE" \
    || fail "degradation note missing in $OPENCODE (unverified runtime model parameter)"

python3 - "$OPENCODE" <<'PY' || fail "frontmatter model of $OPENCODE is not the resolved pin"
import re
import sys
text = open(sys.argv[1], encoding="utf-8").read()
parts = text.split("---", 2)
if len(parts) < 3:
    raise SystemExit("no YAML frontmatter")
fields = {}
for line in parts[1].splitlines():
    match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
    if match:
        fields[match.group(1)] = match.group(2).strip().strip("\"'")
pin = fields.get("model")
assert pin == "opencode-go/kimi-k3", f"expected pin 'opencode-go/kimi-k3', got {pin!r}"
PY

# --- 2. Claude: no ignore override -> all three sources render. -------------
grep -qE "^- tiers: .*→ .*[A-Za-z0-9]" "$CLAUDE" \
    || fail "tiers pool line with a resolved model ID missing in $CLAUDE"
grep -qE "^- preferred: " "$CLAUDE" \
    || fail "preferred pool line missing in $CLAUDE (no ignore override for Claude)"
grep -qE "^- free: " "$CLAUDE" \
    || fail "free pool line missing in $CLAUDE"

# --- 3. Exactly one orchestrator artifact per provider, no variants. --------
for provider_dir in ".opencode/agents" ".claude/agents"; do
    [ -d "$provider_dir" ] || fail "missing agent directory: $provider_dir"
    count="$(find "$provider_dir" -maxdepth 1 -type f -name 'orchestrator*.md' | wc -l)"
    [ "$count" = "1" ] \
        || fail "expected exactly one orchestrator artifact in $provider_dir, got $count"
    if find "$provider_dir" -maxdepth 1 -type f -name 'orchestrator--*' | grep -q .; then
        fail "multi-file orchestrator variant (orchestrator--*) emitted in $provider_dir"
    fi
done

echo "ASSERT OK (109-orchestrator-model-routing): Opencode free-only pool + pin + degradation note, Claude full pool, one orchestrator artifact per provider"
