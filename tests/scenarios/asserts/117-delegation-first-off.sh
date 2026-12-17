#!/bin/bash
# Scenario assert for 117-delegation-first-off (SPEC-delegation-first-orchestrator, AC-14).
#
# Contract: cwd = the scenario's temp project dir (the sync output); $1 and env
# REPO_ROOT both carry the agent-meta checkout path. Exit 0 = all assertions
# hold; non-zero = first violated assertion, printed to stdout/stderr.
#
# Asserts (orchestrator.delegation-first: false = legacy prompt behavior):
#   1. orchestrator.md renders NO delegation-first marker (section, heuristic,
#      Research Brief, briefing fields);
#   2. orchestrator.md renders the legacy mandatory context format;
#   3. orchestrator.md keeps the Read and Write tools (AC-7/AC-13);
#   4. explorer.md renders no briefing intake.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (117-delegation-first-off): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (117-delegation-first-off): $*"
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

# --- 1. orchestrator: no delegation-first marker in the legacy branch ------
for marker in \
    '### 1a. Delegation-first — Direct-Read Policy' \
    'Direct-Read Policy' \
    'When in doubt, delegate.' \
    'Research Brief' \
    'SCOPE:' \
    'QUESTIONS:' \
    'STOP_CONDITIONS:' \
    'FOLLOW_UP:'
do
    if grep -qF -- "$marker" "$ORCH"; then
        fail "orchestrator still renders delegation-first marker '$marker' with delegation-first: false"
    fi
done

# --- 2. orchestrator: legacy context format is rendered --------------------
grep -qF '**Context format (mandatory):**' "$ORCH" \
    || fail "orchestrator misses the legacy '**Context format (mandatory):**' block"

# --- 3. orchestrator tools stay in both branches ---------------------------
ORCH_TOOLS="$(tools_block "$ORCH")"
for tool in Read Write; do
    printf '%s\n' "$ORCH_TOOLS" | grep -qx -- "- $tool" \
        || fail "orchestrator lost the tool '$tool' in the legacy branch"
done

# --- 4. explorer: no briefing intake in the legacy branch ------------------
if grep -qF '## 1. Briefing intake' "$EXPLORER"; then
    fail "explorer still renders '## 1. Briefing intake' with delegation-first: false"
fi

echo "ASSERT OK (117-delegation-first-off): legacy prompt behavior (no delegation-first markers), Read/Write kept, explorer without briefing intake"
