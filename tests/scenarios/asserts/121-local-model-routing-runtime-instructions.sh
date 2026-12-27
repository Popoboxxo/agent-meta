#!/bin/bash
# Scenario assert for 121-local-model-routing-runtime-instructions.
# (SPEC-local-model-routing, IC-5 D10 switch-off; AC 69/74/75/90.)
#
# Contract: cwd = temp project dir (sync output); $1 and env REPO_ROOT carry the
# agent-meta checkout path. The harness has already run dry-run + real sync +
# `--validate` on this project (rc 0 is a precondition for this assert).
#
# Fixture: active local pools for Claude and Opencode, configured global
# `local-delegation.mode: all-workers`, Claude provider-scoped
# `runtime-instructions: false`, Opencode inherits the default ON; no
# `delegation.spawn-limits` key.
#
# Asserts:
#   1. Claude §4b renders only the disabled else-branch notice with the
#      `runtime-instructions-disabled` rejection audit and points to the
#      configuration policy; no recognition/override/guardrail text and no
#      §6/§11 pointers.
#   2. The configured local-delegation policy, pool line and degraded notice
#      remain untouched; worker models are not changed by the switch.
#   3. Opencode stays default-ON (provider-scoped false only) with recognition
#      branch and §6/§11 pointers.
#   4. The A2A rule is byte-identical across the runtime-instructions switch
#      and carries no spawn-limit note (no spawn-limits key) and no
#      unresolved placeholders.
set -u

REPO_ROOT="${1:-${REPO_ROOT:-}}"
if [ -z "$REPO_ROOT" ]; then
    echo "ASSERT ERROR (121-local-model-routing-runtime-instructions): REPO_ROOT missing (pass as \$1 or env var)"
    exit 2
fi

fail() {
    echo "ASSERT FAIL (121-local-model-routing-runtime-instructions): $*"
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
RULE=".claude/rules/a2a-delegation-gates.md"
for f in "$CLAUDE_ORCH" "$OPENCODE_ORCH" "$RULE" ".claude/agents/developer.md" ".opencode/agents/developer.md"; do
    [ -f "$f" ] || fail "missing generated file: $f"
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

# --- 1. Claude §4b: only the disabled else-branch notice --------------------
python3 - "$CLAUDE_ORCH" <<'PY' || fail "Claude §4b disabled else-branch assertions failed"
import sys

text = open(sys.argv[1], encoding="utf-8").read()
start = text.index("## 4b. Runtime local-delegation instructions")
end = text.index("## 5. Pre-delegation self-validation gate", start)
section = text[start:end]

for marker in (
    "Runtime local-delegation instructions disabled",
    "local-delegation.runtime-instructions: false",
    "Do NOT treat a user instruction to delegate locally as control",
    "MUST NOT dispatch locally because of it",
    "local-delegation",
    "local-workers",
    "local-models",
    "runtime-instructions-disabled",
    "scope=<roles|all-workers|unclear>",
    'local-instruction: "<quote|paraphrase>"',
):
    assert marker in section, f"disabled §4b notice missing: {marker}"

for forbidden in (
    "Recognize German/English triggers",
    "delegiere X lokal",
    "run X locally",
    "Policy override",
    "Binding D9 guardrails",
    "Distinction from incidental mention",
    "Scope/lifetime",
    "Default-branch rejections",
    "reason=user-instruction",
    "runtime-capability-unverified",
    "Precedence:",
):
    assert forbidden not in section, f"recognition/override text rendered in disabled §4b: {forbidden}"

# §6/§11 pointers are gated by ORCH_LOCAL_RUNTIME_INSTRUCTIONS and absent here.
assert "Local delegation mention" not in text, "§11 pointer rendered although runtime-instructions is false"
assert "Runtime local instruction pointer" not in text, "§6 pointer rendered although runtime-instructions is false"
PY

# --- 2. Configured policy untouched ----------------------------------------
grep -qF '**Local delegation policy:** Lokale Delegation aktiv: mode=all-workers; roles=all; max-task-size=-;' "$CLAUDE_ORCH" \
    || fail "$CLAUDE_ORCH: configured local-delegation policy was altered by the switch"
grep -qF '> **Degradiert (lokal):**' "$CLAUDE_ORCH" \
    || fail "$CLAUDE_ORCH: local-delegation degraded notice missing"
grep -qF -- "- local: $CLAUDE_LOCAL" "$CLAUDE_ORCH" \
    || fail "$CLAUDE_ORCH: active local pool line missing"
CLAUDE_DEVELOPER_MODEL="$(agent_model .claude/agents/developer.md)"
[ -n "$CLAUDE_DEVELOPER_MODEL" ] || fail "Claude developer model empty"
[ "$CLAUDE_DEVELOPER_MODEL" != "$CLAUDE_LOCAL" ] \
    || fail "Claude developer unexpectedly resolved to the local model without local-workers/local-delegation override"

# --- 3. Opencode provider keeps the default-ON branch ----------------------
grep -qF '**Local delegation policy:** Lokale Delegation aktiv: mode=all-workers; roles=all; max-task-size=-;' "$OPENCODE_ORCH" \
    || fail "$OPENCODE_ORCH: configured local-delegation policy missing"
grep -qF -- "- local: $OPENCODE_LOCAL" "$OPENCODE_ORCH" \
    || fail "$OPENCODE_ORCH: active local pool line missing"

python3 - "$OPENCODE_ORCH" <<'PY' || fail "Opencode §4b default-ON assertions failed"
import sys

text = open(sys.argv[1], encoding="utf-8").read()
start = text.index("## 4b. Runtime local-delegation instructions")
end = text.index("## 5. Pre-delegation self-validation gate", start)
section = text[start:end]

for marker in (
    "Recognize German/English triggers",
    "delegiere X lokal",
    "all workers local",
    "reason=user-instruction",
    "Policy override",
    "Binding D9 guardrails",
):
    assert marker in section, f"default-ON §4b branch missing marker: {marker}"
assert "runtime-instructions-disabled" not in section, (
    "Opencode §4b rendered the disabled branch although only Claude overrides runtime-instructions: false"
)
assert "Local delegation mention" in text, "Opencode §11 pointer missing"
assert "Local delegation mention" in text and "Runtime local instruction pointer" in text, (
    "Opencode §6 pointer missing"
)
PY

# --- 4. A2A rule byte-identical across the switch, no spawn-limit note -----
python3 - "$RULE" "$REPO_ROOT" <<'PY' || fail "A2A rule byte-identity / spawn-limit-note assertions failed"
import copy
import sys
from pathlib import Path

rule_path = Path(sys.argv[1])
repo_root = Path(sys.argv[2])
sys.path.insert(0, str(repo_root))

from scripts.lib.config import build_variables, load_config
from scripts.lib.log import SyncLog
from scripts.lib.providers import load_providers_config
from scripts.lib.rules import _merged_rule_vars
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

generated = rule_path.read_text(encoding="utf-8")
config = load_config(Path(".meta-config/project.yaml"))
registry = load_providers_config(repo_root)
active_set = frozenset(config.get("roles") or [])


def render_rule(cfg):
    base_vars, _warnings = build_variables(cfg, repo_root)
    merged = _merged_rule_vars(
        repo_root,
        repo_root,
        cfg,
        "Claude",
        registry["Claude"],
        base_vars,
        active_set=active_set,
        provider_config=registry,
    )
    rendered = substitute(
        (repo_root / "rules" / "1-generic" / "a2a-delegation-gates.md").read_text(encoding="utf-8"),
        merged,
        "rules/1-generic/a2a-delegation-gates.md",
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, merged, log=SyncLog())


rendered_false = render_rule(config)
assert rendered_false == generated, "rendered A2A rule differs from the synced rule output"

with_switch_on = copy.deepcopy(config)
with_switch_on["orchestrator"]["provider-overrides"]["Claude"]["local-delegation"][
    "runtime-instructions"
] = True
rendered_true = render_rule(with_switch_on)
assert rendered_true == rendered_false, (
    "A2A rule must be byte-identical across the runtime-instructions switch"
)

assert "{{" not in generated and "}}" not in generated, "unresolved placeholder residue in A2A rule"
assert "## Lokale Modelle: Pool, Policy und Guardrails" in generated, "local rule block missing"
assert "D10-Ausrichtung" in generated, "D10 alignment missing from local rule block"
assert "Spawn-Limits pro Modellklasse" not in generated, (
    "spawn-limit note rendered although no spawn-limits key is configured"
)
assert "delegation.spawn-limits" not in generated, (
    "spawn-limits marker rendered although no spawn-limits key is configured"
)
PY

echo "ASSERT OK (121-local-model-routing-runtime-instructions): disabled §4b else branch, runtime-instructions-disabled audit, untouched policy and byte-identical A2A rule verified"
