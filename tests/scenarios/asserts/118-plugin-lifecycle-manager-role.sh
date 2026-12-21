#!/bin/bash
# Scenario assert for 118-plugin-lifecycle-manager-role
# (issue #1523 P0a: lifecycle role registration with model tier `fast`).
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. This scenario proves the generated
# `plugin-lifecycle-manager`:
#   1. is generated for every active provider,
#   2. resolves the `fast` role tier to a concrete model and keeps Bash access,
#   3. has no `model:` in its SOURCE template (tier comes from role-defaults),
#   4. leaves no unresolved placeholder,
#   5. is name_only addressable (no keyword rule, but present in target_agents),
#   6. carries its output-contract markers.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (118-plugin-lifecycle-manager-role): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (118-plugin-lifecycle-manager-role): $*"
    exit 1
}

for prov in .claude .opencode; do
    [ -f "$prov/agents/plugin-lifecycle-manager.md" ] || fail "plugin-lifecycle-manager.md missing for $prov"
done

grep -qE '^model:' .claude/agents/plugin-lifecycle-manager.md \
    || fail "Claude output carries no resolved model for the fast tier"
grep -qE 'Bash' .claude/agents/plugin-lifecycle-manager.md \
    || fail "Claude output lost the Bash tool (provisioning needs it)"

SOURCE="$REPO_ROOT/agents/1-generic/plugin-lifecycle-manager.md"
[ -f "$SOURCE" ] || fail "source template missing: $SOURCE"
if sed -n '/^---$/,/^---$/p' "$SOURCE" | grep -qE '^model:'; then
    fail "source template declares a model: field"
fi

for prov in .claude .opencode; do
    leftover="$(grep -oE '\{\{[A-Za-z][A-Za-z0-9_]*\}\}' "$prov/agents/plugin-lifecycle-manager.md" | sort -u || true)"
    if [ -n "$leftover" ]; then
        fail "$prov output has unresolved placeholders: $leftover"
    fi
done

REPO_ROOT="$REPO_ROOT" python3 - <<'PY' || fail "plugin-lifecycle-manager routing/tier is wrong"
import os, sys
sys.path.insert(0, os.environ["REPO_ROOT"])
from pathlib import Path
from scripts.lib.delegation_table import get_routing_rules
from scripts.lib.roles import load_roles_config

root = Path(os.environ["REPO_ROOT"])
role = load_roles_config(root)["roles"]["plugin-lifecycle-manager"]
if role.get("model") != "fast":
    sys.exit(1)
rules = get_routing_rules(root, {}, {})
if any(r.get("agent") == "plugin-lifecycle-manager" for r in rules["rules"]):
    sys.exit(1)
if "plugin-lifecycle-manager" not in rules["target_agents"]:
    sys.exit(1)
entry = [n for n in rules["name_index"] if n.get("agent") == "plugin-lifecycle-manager"]
sys.exit(0 if entry and entry[0].get("addressability") == "name_only" else 1)
PY

for marker in 'STATUS:' 'RESULT:' 'PLUGINS:' 'HEALTH:' 'scripts/plugin_manager.py'; do
    grep -q "$marker" .claude/agents/plugin-lifecycle-manager.md || fail "contract marker '$marker' missing"
done

echo "ASSERT OK (118-plugin-lifecycle-manager-role): generated for both providers, fast tier resolved, no model in source, placeholders resolved, name_only routing, contract markers present"
