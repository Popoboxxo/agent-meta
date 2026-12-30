#!/bin/bash
# Scenario assert for 114-provider-isolation-exceptions.
#
# Three active providers + `provider-isolation-exceptions: {opencode-expert:
# [.opencode/]}`. The exception must produce READ-ONLY isolation forms (Claude
# Edit/Write, Gemini write-only TOML rule) while `.opencode/agent-meta-state.json`
# (a private provider path below the exempt dir) keeps the FULL read+write deny.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (114-provider-isolation-exceptions): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (114-provider-isolation-exceptions): $*"
    exit 1
}

python3 - <<'PY' || fail "generated isolation artifacts miss the read-only/private forms"
import json
from pathlib import Path

# --- Claude: exception -> Edit only, never bare or Write forms ---------------
settings = json.loads(Path(".claude/settings.json").read_text(encoding="utf-8"))
deny = settings["permissions"]["deny"]
assert "Edit(.opencode/**)" in deny, deny
assert "Write(.opencode/**)" not in deny, deny
assert ".opencode/**" not in deny, "exception must not keep the full hard deny"
# Private path below the exempt dir: read AND write denied (Edit covers writes).
for form in ("Read", "Edit"):
    assert f"{form}(**/.opencode/agent-meta-state.json)" in deny, (form, deny)
assert "Write(**/.opencode/agent-meta-state.json)" not in deny, deny

# --- Gemini: analysis rule write-only, private rule at the high priority ----
toml = Path(".gemini/policies/provider-isolation.toml").read_text(encoding="utf-8")
assert 'toolName = ["write_file", "replace"]' in toml, toml
assert "priority = 990" in toml, "private-path rule must outrank the analysis rule"
assert "agent-meta-state.json" in toml, toml

# --- Opencode: a non-exempt foreign dir keeps the full deny ------------------
doc = json.loads(Path("opencode.json").read_text(encoding="utf-8"))
permission = doc.get("permission")
if isinstance(permission, dict):
    assert permission["read"][".claude/**"] == "deny", permission
    assert permission["edit"][".claude/**"] == "deny", permission
else:
    triples = {
        (entry.get("action"), entry.get("resource"), entry.get("effect"))
        for entry in doc.get("permissions") or []
        if isinstance(entry, dict)
    }
    assert ("read", ".claude/**", "deny") in triples, triples
    assert ("edit", ".claude/**", "deny") in triples, triples
PY

echo "ASSERT OK (114-provider-isolation-exceptions): read-only exception + private deny generated"
