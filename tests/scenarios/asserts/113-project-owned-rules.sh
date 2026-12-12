#!/bin/bash
# Scenario assert for 113-project-owned-rules (#1349, plan PRJ-09).
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness already ran dry-run + real sync +
# --validate, so the tree is the first sync's output. This assert proves:
#   1. inline declarations materialize as managed artifacts with a managed index;
#   2. the same rule reaches Claude's native rules dir AND Opencode's managed block;
#   3. `gitignore.keep` re-includes the project rule directory (REAL git check-ignore);
#   4. `--check` is clean after ONE sync and a second sync is byte-identical;
#   5. a `source:` declaration materializes byte-identically to its source file.
#
# Exit 0 = all assertions hold.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (113-project-owned-rules): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (113-project-owned-rules): $*"
    exit 1
}

RULE_DIR=".claude/3-project/rules"

# --- 1. materialization + managed index -------------------------------------
[ -f "$RULE_DIR/house-style.md" ] || fail "inline project rule not materialized"
[ -f "$RULE_DIR/api-conventions.md" ] || fail "second project rule not materialized"
grep -q "docstring" "$RULE_DIR/house-style.md" || fail "inline content lost in materialization"
grep -qx "house-style.md" "$RULE_DIR/.agent-meta-managed" || fail "managed index misses house-style.md"
grep -qx "api-conventions.md" "$RULE_DIR/.agent-meta-managed" || fail "managed index misses api-conventions.md"

# --- 2. Claude native channel + Opencode embedded channel -------------------
[ -f ".claude/rules/house-style.md" ] || fail "Claude native rule missing: .claude/rules/house-style.md"
grep -q "docstring" ".claude/rules/house-style.md" || fail "Claude native rule lost the content"
grep -q "docstring" AGENTS.md || fail "Opencode managed block misses the project rule"

# --- 3. gitignore keep chain ------------------------------------------------
grep -q "^/.claude/\*$" .gitignore || fail "missing content-exclude /.claude/*"
grep -q "^!/.claude/3-project/$" .gitignore || fail "missing re-include !/.claude/3-project/"
grep -q "^/.claude/3-project/\*$" .gitignore || fail "missing exclude /.claude/3-project/*"
grep -q "^!/.claude/3-project/rules/$" .gitignore || fail "missing re-include !/.claude/3-project/rules/"

git init -q . || fail "git init failed"
mkdir -p .claude/3-project
: > .claude/3-project/foreign.md

is_ignored() { git check-ignore -q "$1"; }

is_ignored "$RULE_DIR/house-style.md" && fail "kept project rule is wrongly ignored"
is_ignored ".claude/3-project/foreign.md" || fail "sibling of the kept dir should stay ignored"
is_ignored ".claude/rules/house-style.md" || fail "native rules dir should stay ignored"

# --- 4. --check clean after one sync + byte-identical second sync -----------
python3 "$REPO_ROOT/scripts/sync.py" --check > check.log 2>&1 || {
    cat check.log
    fail "sync.py --check not clean after ONE sync"
}

tree_hash() {
    find . -type f \
        -not -path './.git/*' \
        -not -path './.scenario-logs/*' \
        -not -name '*.log' \
        -not -name '*.sync-backup-*' \
        -print0 | sort -z | xargs -0 -r sha256sum | sha256sum | cut -d' ' -f1
}

run1_hash="$(tree_hash)"
[ -n "$run1_hash" ] || fail "could not hash the generated tree"
python3 "$REPO_ROOT/scripts/sync.py" > run2.log 2>&1 || { cat run2.log; fail "second sync failed"; }
run2_hash="$(tree_hash)"
[ "$run1_hash" = "$run2_hash" ] || fail "tree changed between syncs ($run1_hash != $run2_hash)"
if grep -q "DELETE.*house-style" run2.log; then
    fail "stale cleanup deleted the project rule"
fi

# --- 5. source declaration materializes byte-identically --------------------
mkdir -p docs/team
printf '# API Conventions\n\nUse kebab-case paths.\n' > docs/team/api-conventions.md
python3 - <<'PY' || fail "could not switch api-conventions to a source declaration"
import yaml
from pathlib import Path

path = Path(".meta-config/project.yaml")
config = yaml.safe_load(path.read_text(encoding="utf-8"))
config["rules"]["api-conventions"] = {"source": "docs/team/api-conventions.md"}
path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
PY
python3 "$REPO_ROOT/scripts/sync.py" > run3.log 2>&1 || { cat run3.log; fail "source-rule sync failed"; }
cmp -s docs/team/api-conventions.md "$RULE_DIR/api-conventions.md" \
    || fail "source rule content differs from its source file"
run3_hash="$(tree_hash)"
python3 "$REPO_ROOT/scripts/sync.py" > run4.log 2>&1 || { cat run4.log; fail "fourth sync failed"; }
run4_hash="$(tree_hash)"
[ "$run3_hash" = "$run4_hash" ] || fail "tree changed after the source switch ($run3_hash != $run4_hash)"
python3 "$REPO_ROOT/scripts/sync.py" --check > check2.log 2>&1 || {
    cat check2.log
    fail "sync.py --check not clean after the source declaration"
}

echo "ASSERT OK (113-project-owned-rules): managed artifacts, both channels, keep chain, idempotency and source rule verified"
