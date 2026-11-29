#!/bin/bash
# Scenario assert for 108-fleet-config-opt-in (SPEC-FLEET-SERVER-2026-10-23, AC-31)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. Exit 0 = all assertions hold.
#
# The fleet block is opt-in declaration only: sync.py does not consume fleet.*,
# so the block must survive in .meta-config/project.yaml, produce no fleet
# artifact in the generated tree, and be accepted by the JSON schema.
set -eu

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (108-fleet-config-opt-in): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (108-fleet-config-opt-in): $*"
    exit 1
}

# (a) The opt-in block reached the written project config unchanged.
[ -f .meta-config/project.yaml ] || fail ".meta-config/project.yaml missing"
grep -q '^fleet:' .meta-config/project.yaml || fail "fleet block missing in .meta-config/project.yaml"

# (b) sync.py does not consume fleet.*: no fleet-named file in the generated tree.
if find . -path ./.meta-config -prune -o -iname '*fleet*' -print | grep -q .; then
    fail "generated tree contains a fleet file: $(find . -path ./.meta-config -prune -o -iname '*fleet*' -print | head -5)"
fi

# (c) The schema declares the fleet property with all keys and no extras.
python3 -c "import json,sys; s=json.load(open(sys.argv[1]+'/config/project-config.schema.json')); p=s['properties']['fleet']; assert p['additionalProperties'] is False and set(p['properties'])=={'enabled','url','token-file','cert-fingerprint','allow-remote-write','heartbeat-interval'}" "$1" \
    || fail "schema property fleet missing or has wrong keys/additionalProperties"

echo "ASSERT OK (108-fleet-config-opt-in): fleet block accepted, no fleet artifact, schema keys complete"
