#!/bin/bash
# Scenario assert for 120-local-model-routing-delegation.
# (SPEC-local-model-routing, IC-1/IC-3/IC-5 end-to-end; D3/D5/D9/D10/D11.)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness has already run dry-run + real sync +
# `--validate` on this project (rc 0 is a precondition for this assert).
#
# Fixture: `model-routing: orchestrator-decides`, global `local-delegation`
# allowlist (`developer`, `max-task-size: S`, `on-zero-write: escalate`),
# Claude provider override `mode: all-workers`, D10 provider
# `runtime-instructions: true`, custom delegation thresholds/caps
# (`S:3/M:9/L:25/XL:40`, `max-files-per-dispatch: 3`, `local-max-files: 2`)
# and D11 `spawn-limits` (`local.max-total: 2`, `powerful.max-parallel: 5`,
# `ultra` explicit nulls).
#
# Asserts:
#   1. Local delegation prompt rules render per provider (global allowlist for
#      Opencode, provider all-workers for Claude) plus the degraded notice.
#   2. The chunking block owns the configured cap numbers; the mini-task
#      envelope carries no duplicated numeric caps.
#   3. Task-size thresholds render from the configured task-sizes.
#   4. D10 default-ON §4b renders; D10 alignment sits only inside the A2A rule
#      local block.
#   5. D11 spawn-limit block shows the configured/clamped/explicit-null values
#      and the A2A rule carries the spawn-limit note (spawn-limits key set).
#   6. D9/§4b zero-write reaction renders the provider-effective `escalate`
#      value (`on-zero-write=escalate`, never `on-zero-write=block`).
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (120-local-model-routing-delegation): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (120-local-model-routing-delegation): $*"
    exit 1
}

CLAUDE_ORCH=".claude/agents/orchestrator.md"
OPENCODE_ORCH=".opencode/agents/orchestrator.md"
RULE=".claude/rules/a2a-delegation-gates.md"
for f in "$CLAUDE_ORCH" "$OPENCODE_ORCH" "$RULE"; do
    [ -f "$f" ] || fail "missing generated file: $f"
done

# --- 1. Local delegation prompt rules + degraded notice --------------------
grep -qF '**Local delegation policy:** Lokale Delegation aktiv: mode=all-workers; roles=all; max-task-size=-;' "$CLAUDE_ORCH" \
    || fail "$CLAUDE_ORCH: provider all-workers local delegation policy missing"
grep -qF '**Local delegation policy:** Lokale Delegation aktiv: mode=allowlist; roles=developer; max-task-size=S;' "$OPENCODE_ORCH" \
    || fail "$OPENCODE_ORCH: global allowlist local delegation policy missing"
grep -qF '**Local selection (dynamic local policy):**' "$CLAUDE_ORCH" \
    || fail "$CLAUDE_ORCH: dynamic local selection rule missing"
grep -qF '**Local selection (dynamic local policy):**' "$OPENCODE_ORCH" \
    || fail "$OPENCODE_ORCH: dynamic local selection rule missing"

for ORCH in "$CLAUDE_ORCH" "$OPENCODE_ORCH"; do
    grep -qF '> **Degradiert:**' "$ORCH" \
        || fail "$ORCH: model-routing degraded notice missing"
    grep -qF '> **Degradiert (lokal):**' "$ORCH" \
        || fail "$ORCH: local-delegation degraded notice missing"

    # --- 2./3. Chunking caps, no numeric duplication, thresholds -----------
    grep -qF 'Chunking rule (owns cap numbers and ownership)' "$ORCH" \
        || fail "$ORCH: chunking block missing"
    grep -qF 'each dispatch handles at most `3` files; local-model dispatches handle at most `2` files each' "$ORCH" \
        || fail "$ORCH: configured max-files-per-dispatch=3 / local-max-files=2 caps not rendered"
    cap_count="$(grep -cF 'each dispatch handles at most `3` files' "$ORCH")"
    [ "$cap_count" = "1" ] \
        || fail "$ORCH: max-files-per-dispatch cap statement duplicated ($cap_count occurrences)"

    for row in 'S (≤3 files)' 'M (4–9 files)' 'L (10–25 files)' 'XL (26–40 files)'; do
        grep -qF "$row" "$ORCH" \
            || fail "$ORCH: configured threshold row missing: $row"
    done
    if grep -qF 'S (≤2 files)' "$ORCH"; then
        fail "$ORCH: default threshold S (≤2 files) still rendered despite task-sizes S:3"
    fi
    if grep -qF 'M (3–8 files)' "$ORCH"; then
        fail "$ORCH: default threshold M (3–8 files) still rendered despite task-sizes M:9"
    fi

    # --- 4. D10 default-ON §4b (provider runtime-instructions true) --------
    grep -qF '## 4b. Runtime local-delegation instructions' "$ORCH" \
        || fail "$ORCH: D10 §4b heading missing"
    grep -qF 'Recognize German/English triggers' "$ORCH" \
        || fail "$ORCH: D10 default-ON branch missing"
    grep -qF 'delegiere X lokal' "$ORCH" \
        || fail "$ORCH: D10 trigger example missing"
    grep -qF 'reason=user-instruction' "$ORCH" \
        || fail "$ORCH: D10 audit reason missing"
    if grep -qF 'runtime-instructions-disabled' "$ORCH"; then
        fail "$ORCH: D10 disabled else branch rendered despite runtime-instructions: true"
    fi

    # --- 5. D11 spawn-limit block shows configured values -----------------
    spawn_count="$(grep -cF 'Spawn-Limits (per model class;' "$ORCH")"
    [ "$spawn_count" -ge 2 ] \
        || fail "$ORCH: D11 spawn-limit block rendered $spawn_count time(s), expected >= 2"
    grep -qF -- '- local: max-parallel=1 (default), max-total=2 (configured)' "$ORCH" \
        || fail "$ORCH: configured local.max-total=2 not rendered"
    grep -qF -- '- powerful: max-parallel=2 (configured cap 5, clamped to global ceiling 2), max-total=2 (default)' "$ORCH" \
        || fail "$ORCH: clamped powerful.max-parallel=5 not rendered"
    grep -qF -- '- ultra: max-parallel=2 (explicit null = no class cap; uses global ceiling 2), max-total=unlimited (explicit null = unlimited)' "$ORCH" \
        || fail "$ORCH: explicit null ultra spawn limits not rendered"
    grep -qF 'SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>' "$ORCH" \
        || fail "$ORCH: D11 tracker counter contract missing"

    # --- 6. D9/§4b zero-write reaction renders provider-effective escalate --
    zero_count="$(grep -oF 'on-zero-write=escalate' "$ORCH" | wc -l | tr -d ' ')"
    [ "$zero_count" = "2" ] \
        || fail "$ORCH: expected 2 on-zero-write=escalate occurrences (zero-write rule), got $zero_count"
    effective_count="$(grep -cF 'provider-effective `on-zero-write` = `escalate`' "$ORCH")"
    [ "$effective_count" = "1" ] \
        || fail "$ORCH: expected 1 §4b provider-effective on-zero-write=escalate line, got $effective_count"
    grep -qF "at most one dispatch on the role's non-local external/role-default model" "$ORCH" \
        || fail "$ORCH: §4b escalate reaction prose missing"
    grep -qF 'Lokale Zero-Write-Regel (on-zero-write=escalate)' "$ORCH" \
        || fail "$ORCH: D9 escalate zero-write rule missing"
    if grep -qF 'on-zero-write=block' "$ORCH"; then
        fail "$ORCH: default on-zero-write=block rendered despite configured escalate"
    fi
done

# --- 2. No numeric duplication in the mini-task envelope -------------------
python3 - "$CLAUDE_ORCH" "$OPENCODE_ORCH" <<'PY' || fail "mini-task envelope duplicates chunking cap numbers"
import sys

for path in sys.argv[1:]:
    text = open(path, encoding="utf-8").read()
    start = text.index("**Lokale Mini-Task-Hülle (D9):**")
    end = text.index("\n\n", start)
    block = text[start:end]
    assert "at most `" not in block, f"{path}: numeric cap duplicated in mini-task block"
    assert "Chunking-Regel oben besitzt die Zahlen" in block, f"{path}: chunking ownership pointer missing"
PY

# --- 4. D10 alignment only inside the A2A rule local block -----------------
python3 - "$RULE" <<'PY' || fail "A2A rule local block gating broken"
import sys

text = open(sys.argv[1], encoding="utf-8").read()
assert "{{" not in text and "}}" not in text, "unresolved placeholder residue in A2A rule"
local_heading = "## Lokale Modelle: Pool, Policy und Guardrails"
spawn_heading = "## Spawn-Limits pro Modellklasse (advisory)"
assert text.count(local_heading) == 1, "local block heading missing/duplicated"
assert text.count(spawn_heading) == 1, "spawn-limit note heading missing/duplicated"
local_start = text.index(local_heading)
spawn_start = text.index(spawn_heading)
assert local_start < spawn_start, "local block must precede the spawn-limit note"
local_block = text[local_start:spawn_start]
outside = text[:local_start] + text[spawn_start:]
assert text.count("D10-Ausrichtung") == 1, "D10 alignment must render exactly once"
assert "D10-Ausrichtung" in local_block, "D10 alignment missing from local block"
for marker in ("Runtime-Nutzerinstruktion", "§4b/§10", "local-delegation.runtime-instructions"):
    assert marker in local_block, f"missing D10 alignment marker: {marker}"
    assert marker not in outside, f"D10 marker outside local block: {marker}"
for marker in (
    "orchestrator.delegation.spawn-limits",
    "min(max-parallel-agents, class cap)",
    "stop + tell user",
    "§6/§10",
):
    assert marker in text[spawn_start:], f"spawn-limit note missing: {marker}"
PY

echo "ASSERT OK (120-local-model-routing-delegation): local delegation rules, degraded notice, chunking caps, thresholds, A2A local/D11 blocks, spawn-limit values and escalate zero-write reaction verified"
