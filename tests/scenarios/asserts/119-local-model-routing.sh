#!/bin/bash
# Scenario assert for 119-local-model-routing.
# (SPEC-local-model-routing, IC-1/IC-3/IC-5 end-to-end; D8/D9/D10/D11.)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness has already run dry-run + real sync +
# `--validate` on this project (rc 0 is a precondition for this assert).
#
# Fixture: static `local-workers: true` for Claude and Opencode with active
# `local-models`, `allow-local-for-security: true` and an Opencode orchestrator
# pin (`opencode-go/kimi-k3`), combined with `model-routing:
# orchestrator-decides` so the §4a pool line `- local:` renders.
#
# Asserts:
#   1. Worker agents resolve their provider's first local-models entry
#      (including the security-critical role code-reviewer via the opt-in).
#   2. The orchestrator is unaffected: Opencode keeps its pin, Claude keeps its
#      normal resolved model (never the local worker model).
#   3. §4a pool block contains the `- local: <model>` line.
#   4. No unresolved placeholders in generated agents or the A2A rule.
#   5. D9 unconditional write-verification prose, mini-task envelope, chunking
#      rule and local zero-write rule render.
#   6. D10 default-ON §4b renders the recognition/override branch with the
#      §6/§11 pointers (not the disabled else branch).
#   7. D11 unconditional spawn-limit block (§6/§10) and tracker counters
#      (SPAWN_COUNTS/SPAWN_INFLIGHT) render with the default matrix.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (119-local-model-routing): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (119-local-model-routing): $*"
    exit 1
}

agent_model() {
    python3 - "$1" <<'PY'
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
print(fields.get("model", ""))
PY
}

CLAUDE_ORCH=".claude/agents/orchestrator.md"
OPENCODE_ORCH=".opencode/agents/orchestrator.md"
for f in \
    "$CLAUDE_ORCH" "$OPENCODE_ORCH" \
    ".claude/agents/developer.md" ".claude/agents/code-reviewer.md" \
    ".opencode/agents/developer.md" ".opencode/agents/code-reviewer.md"; do
    [ -f "$f" ] || fail "missing generated agent: $f"
done

CLAUDE_LOCAL="$(python3 - <<'PY'
import yaml
cfg = yaml.safe_load(open(".meta-config/project.yaml", encoding="utf-8")) or {}
print(cfg["orchestrator"]["provider-overrides"]["Claude"]["local-models"][0]["model"])
PY
)"
OPENCODE_LOCAL="$(python3 - <<'PY'
import yaml
cfg = yaml.safe_load(open(".meta-config/project.yaml", encoding="utf-8")) or {}
print(cfg["orchestrator"]["provider-overrides"]["Opencode"]["local-models"][0]["model"])
PY
)"
OPENCODE_PIN="$(python3 - <<'PY'
import yaml
cfg = yaml.safe_load(open(".meta-config/project.yaml", encoding="utf-8")) or {}
print(cfg["orchestrator"]["provider-overrides"]["Opencode"]["model"])
PY
)"

# --- 1. Worker agents resolve the provider's local model --------------------
[ "$(agent_model .claude/agents/developer.md)" = "$CLAUDE_LOCAL" ] \
    || fail "Claude developer model is not the active local model $CLAUDE_LOCAL"
[ "$(agent_model .claude/agents/code-reviewer.md)" = "$CLAUDE_LOCAL" ] \
    || fail "Claude code-reviewer did not receive the local model despite allow-local-for-security: true"
[ "$(agent_model .opencode/agents/developer.md)" = "$OPENCODE_LOCAL" ] \
    || fail "Opencode developer model is not the active local model $OPENCODE_LOCAL"
[ "$(agent_model .opencode/agents/code-reviewer.md)" = "$OPENCODE_LOCAL" ] \
    || fail "Opencode code-reviewer did not receive the local model despite allow-local-for-security: true"

# --- 2. Orchestrator unaffected --------------------------------------------
OPENCODE_ORCH_MODEL="$(agent_model "$OPENCODE_ORCH")"
[ "$OPENCODE_ORCH_MODEL" = "$OPENCODE_PIN" ] \
    || fail "Opencode orchestrator pin changed: expected $OPENCODE_PIN, got $OPENCODE_ORCH_MODEL"
[ "$OPENCODE_ORCH_MODEL" != "$OPENCODE_LOCAL" ] \
    || fail "Opencode orchestrator was overwritten with the local worker model"
CLAUDE_ORCH_MODEL="$(agent_model "$CLAUDE_ORCH")"
[ -n "$CLAUDE_ORCH_MODEL" ] || fail "Claude orchestrator model is empty"
[ "$CLAUDE_ORCH_MODEL" != "$CLAUDE_LOCAL" ] \
    || fail "Claude orchestrator was overwritten with the local worker model"

# --- 3. §4a pool line `- local:` -------------------------------------------
grep -qF -- "- local: $CLAUDE_LOCAL" "$CLAUDE_ORCH" \
    || fail "Claude orchestrator §4a pool line missing local model $CLAUDE_LOCAL"
grep -qF -- "- local: $OPENCODE_LOCAL" "$OPENCODE_ORCH" \
    || fail "Opencode orchestrator §4a pool line missing local model $OPENCODE_LOCAL"

# --- 4. No unresolved placeholders -----------------------------------------
while IFS= read -r md; do
    if grep -qF '{{' "$md"; then
        fail "unresolved placeholder residue in $md"
    fi
done < <(find .claude/agents .opencode/agents -maxdepth 1 -type f -name '*.md')
if grep -qF '{{' .claude/rules/a2a-delegation-gates.md; then
    fail "unresolved placeholder residue in .claude/rules/a2a-delegation-gates.md"
fi

# --- per-orchestrator prompt contracts (D9/D10/D11) ------------------------
for ORCH in "$CLAUDE_ORCH" "$OPENCODE_ORCH"; do
    # D9: write verification, mini-task envelope, chunking and zero-write rule.
    grep -qF 'Write verification (D9, unconditional' "$ORCH" \
        || fail "$ORCH: D9 write-verification prose missing"
    grep -qF 'Failed write verification (D9' "$ORCH" \
        || fail "$ORCH: D9 §10 failed-write-verification line missing"
    grep -qF 'Lokale Mini-Task-Hülle (D9):' "$ORCH" \
        || fail "$ORCH: D9 mini-task envelope block missing"
    grep -qF 'genau ein Deliverable/Finding' "$ORCH" \
        || fail "$ORCH: D9 mini-task single-deliverable rule missing"
    grep -qF 'Pflichtsequenz: gezielt lesen' "$ORCH" \
        || fail "$ORCH: D9 mandatory sequence missing"
    grep -qF 'Chunking rule (owns cap numbers and ownership)' "$ORCH" \
        || fail "$ORCH: chunking block missing"
    grep -qF 'local-model dispatches handle at most `1` files each' "$ORCH" \
        || fail "$ORCH: default local-max-files cap 1 not rendered"
    grep -qF 'Local zero-write rule (D9' "$ORCH" \
        || fail "$ORCH: D9 local zero-write rule missing"
    grep -qF 'on-zero-write=block' "$ORCH" \
        || fail "$ORCH: default on-zero-write=block not rendered"

    # D10: default-ON §4b branch and its §6/§11 pointers.
    grep -qF '## 4b. Runtime local-delegation instructions' "$ORCH" \
        || fail "$ORCH: D10 §4b heading missing"
    grep -qF 'Recognize German/English triggers' "$ORCH" \
        || fail "$ORCH: D10 default-ON §4b branch missing"
    grep -qF 'delegiere X lokal' "$ORCH" \
        || fail "$ORCH: D10 German trigger example missing"
    grep -qF 'all workers local' "$ORCH" \
        || fail "$ORCH: D10 English trigger example missing"
    grep -qF 'reason=user-instruction' "$ORCH" \
        || fail "$ORCH: D10 audit reason missing"
    grep -qF 'Local delegation mention' "$ORCH" \
        || fail "$ORCH: D10 §11 pointer missing"
    grep -qF 'Runtime local instruction pointer' "$ORCH" \
        || fail "$ORCH: D10 §6 pointer missing"
    if grep -qF 'runtime-instructions-disabled' "$ORCH"; then
        fail "$ORCH: D10 disabled else branch rendered although default ON"
    fi

    # D11: unconditional spawn-limit block in §6/§10 and tracker counters.
    spawn_count="$(grep -cF 'Spawn-Limits (per model class;' "$ORCH")"
    [ "$spawn_count" -ge 2 ] \
        || fail "$ORCH: D11 spawn-limit block rendered $spawn_count time(s), expected >= 2 (§6/§10)"
    grep -qF -- '- local: max-parallel=1 (default), max-total=1 (default)' "$ORCH" \
        || fail "$ORCH: D11 default local spawn limit missing"
    grep -qF -- '- ultra: max-parallel=1 (default), max-total=1 (default)' "$ORCH" \
        || fail "$ORCH: D11 default ultra spawn limit missing"
    grep -qF 'SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>' "$ORCH" \
        || fail "$ORCH: D11 SPAWN_COUNTS tracker contract missing"
    grep -qF 'SPAWN_INFLIGHT: <class>=<n>' "$ORCH" \
        || fail "$ORCH: D11 SPAWN_INFLIGHT tracker contract missing"
    grep -qF 'orchestrator spawn' "$ORCH" \
        || fail "$ORCH: D11 worker-only/orchestrator-spawn exclusion missing"
done

echo "ASSERT OK (119-local-model-routing): worker local models, orchestrator pin unaffected, pool line, D9/D10/D11 blocks present"
