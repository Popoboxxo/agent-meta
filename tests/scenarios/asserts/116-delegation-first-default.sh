#!/bin/bash
# Scenario assert for 116-delegation-first-default (SPEC-delegation-first-orchestrator, AC-14).
#
# Contract: cwd = the scenario's temp project dir (the sync output); $1 and env
# REPO_ROOT both carry the agent-meta checkout path. Exit 0 = all assertions
# hold; non-zero = first violated assertion, printed to stdout/stderr.
#
# Asserts (orchestrator.delegation-first unset = default true):
#   1. orchestrator.md renders the Delegation-first Direct-Read Policy section
#      with the mandatory heuristic sentence and the Research Brief;
#   2. orchestrator.md keeps the Read and Write tools (AC-1/AC-7);
#   3. explorer.md renders the briefing intake with the Research Brief fields
#      and STOP_CONDITIONS.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (116-delegation-first-default): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (116-delegation-first-default): $*"
    exit 1
}

# Print the `tools:` list entries of a generated agent's YAML frontmatter.
tools_block() {
    awk '/^---$/{c++; next} c==1' "$1" \
        | awk '/^tools:/{in_tools=1; next} in_tools && /^- /{print; next} in_tools{exit}'
}

ORCH=".claude/agents/orchestrator.md"
EXPLORER=".claude/agents/explorer.md"

[ -f "$ORCH" ] || fail "generated file missing: $ORCH"
[ -f "$EXPLORER" ] || fail "generated file missing: $EXPLORER"

# --- 1. orchestrator: delegation-first markers (default on, key unset) ------
grep -qF '### 1a. Delegation-first — Direct-Read Policy' "$ORCH" \
    || fail "orchestrator misses the '### 1a. Delegation-first — Direct-Read Policy' section"
grep -qF 'When in doubt, delegate.' "$ORCH" \
    || fail "orchestrator misses the 'When in doubt, delegate.' heuristic"
grep -qF 'Research Brief' "$ORCH" \
    || fail "orchestrator misses the mandatory Research Brief"

# --- 2. orchestrator tools stay in both branches ----------------------------
ORCH_TOOLS="$(tools_block "$ORCH")"
for tool in Read Write; do
    printf '%s\n' "$ORCH_TOOLS" | grep -qx -- "- $tool" \
        || fail "orchestrator lost the tool '$tool' in the default branch"
done

# --- 3. explorer: briefing intake renders by default ------------------------
grep -qF '## 1. Briefing intake' "$EXPLORER" \
    || fail "explorer misses the '## 1. Briefing intake' section"
grep -qF 'Research Brief' "$EXPLORER" \
    || fail "explorer briefing intake misses the Research Brief fields"
grep -qF 'STOP_CONDITIONS' "$EXPLORER" \
    || fail "explorer briefing intake misses STOP_CONDITIONS"

echo "ASSERT OK (116-delegation-first-default): key unset renders Delegation-first policy + Research Brief, Read/Write kept, explorer briefing intake present"
