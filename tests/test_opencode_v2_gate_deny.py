"""#1423 — OpenCode runtime-gate deny as data (``effect``/``message``).

Spec: ``docs/specs/2026-12-07-opencode-gate-deny-spec.md``
(``SPEC-opencode-gate-deny-2026-12-07``).

Two layers, deliberately separated:

* **Static** (always runs): the template can render observe and enforce,
  registers the permission hook **only** inside the ``if (MODE === "enforce")``
  branch (brace-balanced, not a line-order guess), and the evaluate callback
  contains no ``throw``/``Promise.reject`` (AC-1423.1/-2/-3/-6). Since P6 is
  green (2026-12-16) production bakes ``MODE=enforce`` and ``STRICT=true``.
* **Executed** (``node``-gated): the rendered enforce artifact is imported as
  ESM, the decider is injected, and a fake ``ctx`` captures the hook. Asserts
  deny + message, permitted no-op, frozen event and throwing decider never
  raise (AC-1423.3/-4/-5).

The decider is a ``setup`` parameter because an ESM named export is
immutable — a test cannot monkeypatch ``decidePermission``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from lib import runtime_gate
from lib.log import SyncLog
from lib.providers import load_provider_capabilities, load_providers_config

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    REPO_ROOT / "templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl"
)

ENFORCE_HEADER = 'if (MODE === "enforce") {'
PERMISSION_HOOK = 'ctx.permission.hook("evaluate"'

NODE = shutil.which("node")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _render(
    mode: str = "observe",
    strict: bool = False,
    allowlist: list[str] | None = None,
) -> str:
    """Render the shipped template (same substitution as sync).

    ``strict`` selects the test variant; production renders ``STRICT=true``
    since the P6 matrix is green (2026-12-16).
    """
    return runtime_gate._render_plugin_template(
        TEMPLATE_PATH.read_text(encoding="utf-8"),
        mode,
        allowlist if allowlist is not None else ["developer"],
        strict="true" if strict else "false",
    )


def _code_only(text: str) -> str:
    """Drop ``//`` comment lines so prose about a construct cannot match."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("//")
    )


def _enforce_block(text: str) -> str:
    """Return the brace-balanced body of ``if (MODE === "enforce") { … }``.

    A plain line-order check would pass a registration that sits inside a
    *nested* brace or a sibling block, so this scans braces (ignoring strings
    is unnecessary here: the template has no brace literals in that block).
    """
    start = text.index(ENFORCE_HEADER) + len(ENFORCE_HEADER)
    depth = 1
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index]
    raise AssertionError("unbalanced `if (MODE === \"enforce\")` block")


def _v2_provider_config() -> dict:
    pc = load_providers_config(
        REPO_ROOT, {"provider-options": {"Opencode": {"surface-version": "v2"}}}
    )["Opencode"]
    assert pc["has_plugins"] is True, "v2 registry entry must carry a plugin"
    return pc


# ---------------------------------------------------------------------------
# static structure (AC-1423.1 / -2 / -3 / -6 / -7)
# ---------------------------------------------------------------------------
def test_observe_render_keeps_baked_mode_observe():
    """AC-1423.1/-6: observe stays the baked mode; the hook block exists but is
    never entered at observe (behavioural equivalence, not byte identity)."""
    content = _render("observe")

    assert 'MODE = "observe"' in content
    assert 'MODE = "enforce"' not in content
    assert ENFORCE_HEADER in content
    assert PERMISSION_HOOK in content  # present, but gated


def test_permission_hook_registered_only_inside_enforce_block():
    """AC-1423.3: exactly one registration, and it lives in the gated block."""
    content = _code_only(_render("observe"))

    assert content.count(f"await {PERMISSION_HOOK}") == 1, (
        "exactly one `await ctx.permission.hook(\"evaluate\"` registration"
    )
    before = content.partition(ENFORCE_HEADER)[0]
    assert PERMISSION_HOOK not in before, (
        "the permission hook must not be registered on the observe path"
    )
    assert PERMISSION_HOOK in _enforce_block(content), (
        "the registration must sit inside the enforce block's braces"
    )
    # ... and nowhere else (neither before nor after the block)
    outside = content.replace(_enforce_block(content), "", 1)
    assert PERMISSION_HOOK not in outside


def test_evaluate_callback_denies_as_data_without_throw():
    """AC-1423.2: no throw/reject in the callback; deny is effect + message."""
    content = _code_only(_render("enforce"))
    block = _enforce_block(content)

    assert "throw " not in block
    assert "Promise.reject" not in block
    # the verdict is applied by the frozen-safe mutator, never as an exception
    assert "applyDecision(event, effect, reason)" in block
    assert "catch" in block, "the decider call must be fail-open (Q7)"

    apply_fn = content[content.index("export function applyDecision") :]
    assert "event.effect = decision" in apply_fn
    assert "event.message = `${MARKER} ${reason}`" in apply_fn
    assert "Object.isFrozen(event)" in apply_fn, "frozen events must not throw"

    deny_fn = content[content.index("export function denyPermission") :]
    deny_body = deny_fn[: deny_fn.index("}")]
    assert 'applyDecision(event, "deny", reason)' in deny_body


def test_decider_is_injectable_setup_parameter():
    """Review minor: an ESM export cannot be monkeypatched — pass the decider."""
    content = _code_only(_render("observe"))

    assert "async setup(ctx, decide = decidePermission)" in content
    assert "verdict = decide(event)" in content
    assert "export function decidePermission(event)" in content
    # #1256 kernel: normalize -> classify is the default policy
    assert "export function normalizeEvent(event, source" in content
    assert "export function classify(norm)" in content
    assert "const decision = classify(norm)" in content


def test_plugin_mode_baked_enforce_and_config_stays_declarative(tmp_path):
    """#1256 (closes AC-1423.6 gap): production bakes enforce + strict true.

    The P6 matrix is green (2026-12-16), so ``_baked_plugin_mode()`` returns
    ``enforce``. The project key ``runtime-gate.plugin-mode`` stays declarative:
    an explicit ``observe`` does not downgrade the generated artifact.
    """
    assert runtime_gate._baked_plugin_mode() == "enforce"

    for configured in ("observe", "enforce"):
        target = tmp_path / configured
        log = SyncLog()
        runtime_gate.sync_runtime_gate_plugins(
            REPO_ROOT,
            target,
            {"runtime-gate": {"plugin-mode": configured}},
            log,
            dry_run=False,
            provider="Opencode",
            provider_config={"Opencode": _v2_provider_config()},
        )
        artifact = target / ".opencode/plugins/agent-meta-runtime-gate.js"

        assert artifact.is_file(), log.warnings
        content = artifact.read_text(encoding="utf-8")
        assert 'MODE = "enforce"' in content
        assert "STRICT = true" in content
        assert 'MODE = "observe"' not in content


def test_permissions_fallback_untouched_by_this_change():
    """AC-1423.7: the plugin never owns the static deny; that stays elsewhere."""
    content = _code_only(_render("observe"))

    assert "permissions[" not in content
    assert "permission_deny" not in content


# ---------------------------------------------------------------------------
# executed behaviour (node-gated)
# ---------------------------------------------------------------------------
_NODE_DRIVER = r"""
import observePlugin, * as observe from "./observe.mjs";
import enforcePlugin from "./enforce.mjs";
import strictPlugin, * as strict from "./strict.mjs";

function freshCtx() {
  const hooks = [];
  const ctx = {
    tool: { hook: async (name, cb) => { hooks.push([name, cb]); } },
    permission: { hook: async (name, cb) => { hooks.push([name, cb]); } },
  };
  return { ctx, hooks };
}

async function hooksFor(plugin, decide) {
  const { ctx, hooks } = freshCtx();
  if (decide === undefined) await plugin.setup(ctx);
  else await plugin.setup(ctx, decide);
  return hooks;
}

function evaluateFrom(hooks) {
  const entry = hooks.find(([name]) => name === "evaluate");
  if (!entry) throw new Error("no evaluate hook registered");
  return entry[1];
}

const out = {};

// observe: only the tool hook, never the permission hook
out.observeHookNames = (await hooksFor(observePlugin)).map(([name]) => name);

// enforce with STRICT false: evaluate is registered but inert
const enforceHooks = await hooksFor(enforcePlugin);
out.enforceHookNames = enforceHooks.map(([name]) => name);
const enforceEvaluate = evaluateFrom(enforceHooks);
const inertEvent = { agent: "orchestrator", action: "edit" };
await enforceEvaluate(inertEvent);
out.inertEffect = inertEvent.effect ?? null;

// enforce + strict, allowlist ["developer"]
const strictHooks = await hooksFor(strictPlugin);
const strictEvaluate = evaluateFrom(strictHooks);

// entry-point (Main Chat) edit -> deny + marker message
const routedEdit = { agent: "orchestrator", action: "edit" };
const routedReturn = await strictEvaluate(routedEdit);
out.routedEditEffect = routedEdit.effect;
out.routedEditMessage = routedEdit.message;
out.routedEditReturnedSame = routedReturn === routedEdit;

// delegated role edit -> unmutated
const delegatedEdit = { agent: "developer", action: "edit" };
await strictEvaluate(delegatedEdit);
out.delegatedEditEffect = delegatedEdit.effect ?? null;
out.delegatedEditKeys = Object.keys(delegatedEdit).sort();

// non-allowlisted child edit -> deny
const rogueEdit = { agent: "rogue", action: "edit" };
await strictEvaluate(rogueEdit);
out.rogueEditEffect = rogueEdit.effect;

// entry-point shell (tool name mapped to action) -> deny
const routedShell = { agent: "orchestrator", tool: "bash" };
await strictEvaluate(routedShell);
out.routedShellEffect = routedShell.effect;

// subagent delegation -> unmutated
const subagent = { agent: "orchestrator", action: "subagent" };
await strictEvaluate(subagent);
out.subagentEffect = subagent.effect ?? null;

// malformed (no agent) -> fail-closed deny, no throw
const malformed = { action: "edit" };
await strictEvaluate(malformed);
out.malformedEffect = malformed.effect;

// null event -> no throw, returned unchanged
out.nullEventReturn = await strictEvaluate(null);

// pre-set static deny -> abstain, never double-block
const staticDeny = {
  agent: "orchestrator",
  action: "edit",
  effect: "deny",
  message: "static deny",
};
await strictEvaluate(staticDeny);
out.staticDenyEffect = staticDeny.effect;
out.staticDenyMessage = staticDeny.message;

// static deny without an action (malformed) -> still abstain, not re-denied
const staticDenyNoAction = {
  agent: "orchestrator",
  effect: "deny",
  message: "static deny",
};
await strictEvaluate(staticDenyNoAction);
out.staticDenyNoActionEffect = staticDenyNoAction.effect;
out.staticDenyNoActionMessage = staticDenyNoAction.message;
out.staticDenyNoActionDecision = strict.decidePermission(staticDenyNoAction);

// frozen permission event -> returned unchanged, no throw (ESM strict mode)
const frozenEvent = Object.freeze({ agent: "orchestrator", action: "edit" });
const frozenReturn = await strictEvaluate(frozenEvent);
out.frozenSameObject = frozenReturn === frozenEvent;
out.frozenEffect = frozenEvent.effect ?? null;

// bare-string decider -> backward-compatible deny
const stringEvent = { agent: "orchestrator", action: "edit" };
await evaluateFrom(await hooksFor(strictPlugin, () => "reason"))(stringEvent);
out.stringVerdictEffect = stringEvent.effect;
out.stringVerdictMessage = stringEvent.message;

// ask decision through the hook -> effect ask + marker message
const askEvent = { agent: "orchestrator", action: "custom" };
await strictEvaluate(askEvent);
out.askEffect = askEvent.effect;
out.askMessage = askEvent.message;

// throwing injected decider -> the hook resolves, never rejects
const throwEvent = { agent: "orchestrator", action: "edit" };
let throwRejected = false;
try {
  const throwingEvaluate = evaluateFrom(
    await hooksFor(strictPlugin, () => { throw new Error("decider exploded"); })
  );
  await throwingEvaluate(throwEvent);
} catch {
  throwRejected = true;
}
out.throwingDeciderRejected = throwRejected;
out.throwingDeciderEffect = throwEvent.effect ?? null;

// kernel helpers
out.normalizedBashAction = strict.normalizeEvent({ agent: "orchestrator", tool: "bash" }).action;
out.normalizedNull = strict.normalizeEvent(null);
out.classifyMalformed = strict.classify(strict.normalizeEvent({}));
out.decideMalformed = strict.decidePermission({});
out.observeDecideAbstains = observe.decidePermission({}) === null;
out.denyPassthroughNull = strict.denyPermission(null, "x") === null;
out.denyPassthroughString = strict.denyPermission("nope", "x") === "nope";

// read-only action family: allow for entry-point and non-allowlisted agents,
// in both explicit-action and tool-only normalize forms, with no mutation.
const readOnlyActions = [
  "read", "glob", "grep", "list", "webfetch",
  "websearch", "question", "todowrite", "skill",
];
out.readOnlyEffects = {};
out.readOnlyToolEffects = {};
out.readOnlyToolNormalized = {};
out.readOnlyUnmutated = {};
out.readOnlyToolUnmutated = {};
out.readOnlyClassify = {};
for (const action of readOnlyActions) {
  out.readOnlyToolNormalized[action] = strict.normalizeEvent({
    agent: "orchestrator",
    tool: action,
  }).action;
  out.readOnlyClassify[action] = strict.classify({
    agent: "orchestrator",
    action,
  });
  for (const agent of ["orchestrator", "rogue"]) {
    out.readOnlyEffects[agent] ??= {};
    out.readOnlyToolEffects[agent] ??= {};
    out.readOnlyUnmutated[agent] ??= {};
    out.readOnlyToolUnmutated[agent] ??= {};
    const byAction = { agent, action };
    await strictEvaluate(byAction);
    out.readOnlyEffects[agent][action] = byAction.effect ?? null;
    out.readOnlyUnmutated[agent][action] =
      byAction.effect === undefined && byAction.message === undefined &&
      Object.keys(byAction).sort().join(",") === "action,agent";
    const byTool = { agent, tool: action };
    await strictEvaluate(byTool);
    out.readOnlyToolEffects[agent][action] = byTool.effect ?? null;
    out.readOnlyToolUnmutated[agent][action] =
      byTool.effect === undefined && byTool.message === undefined &&
      Object.keys(byTool).sort().join(",") === "agent,tool";
  }
}

// explicit deny branches stay unchanged
out.classifyEdit = strict.classify({ agent: "orchestrator", action: "edit" });
out.classifyShell = strict.classify({ agent: "orchestrator", action: "shell" });
out.classifyUnknown = strict.classify({ agent: "orchestrator", action: "custom" });
out.classifyAllowlistedEdit = strict.classify({ agent: "developer", action: "edit" });
out.classifyMalformedNoAgent = strict.classify({ action: "grep" });
out.classifyMalformedNoAction = strict.classify({ agent: "orchestrator" });
out.classifyStaticDeny = strict.classify({
  agent: "orchestrator",
  action: "grep",
  effect: "deny",
});

console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_runtime_deny_contract_executed(tmp_path):
    """AC-1423.3/-4/-5 + #1256 kernel executed against a fake ctx."""
    (tmp_path / "observe.mjs").write_text(_render("observe"), encoding="utf-8")
    (tmp_path / "enforce.mjs").write_text(_render("enforce"), encoding="utf-8")
    (tmp_path / "strict.mjs").write_text(
        _render("enforce", strict=True, allowlist=["developer"]), encoding="utf-8"
    )
    (tmp_path / "driver.mjs").write_text(_NODE_DRIVER, encoding="utf-8")

    completed = subprocess.run(
        [NODE, "driver.mjs"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])

    # registration is mode-gated
    assert result["observeHookNames"] == ["execute.before"]
    assert result["enforceHookNames"] == ["execute.before", "evaluate"]

    # STRICT false keeps the enforce hook inert
    assert result["inertEffect"] is None

    # strict policy: deny + human-readable reason, both forms served
    assert result["routedEditEffect"] == "deny"
    assert result["routedEditMessage"].startswith("[agent-meta runtime-gate] ")
    assert 'agent="orchestrator"' in result["routedEditMessage"]
    assert 'action="edit"' in result["routedEditMessage"]
    assert result["routedEditReturnedSame"] is True

    # delegated role and subagent delegation are untouched
    assert result["delegatedEditEffect"] is None
    assert result["delegatedEditKeys"] == ["action", "agent"]
    assert result["subagentEffect"] is None

    # non-allowlisted child and shell are denied
    assert result["rogueEditEffect"] == "deny"
    assert result["routedShellEffect"] == "deny"

    # malformed is fail-closed; null never throws
    assert result["malformedEffect"] == "deny"
    assert result["nullEventReturn"] is None

    # a static deny is final: no double block, even without an action
    assert result["staticDenyEffect"] == "deny"
    assert result["staticDenyMessage"] == "static deny"
    assert result["staticDenyNoActionEffect"] == "deny"
    assert result["staticDenyNoActionMessage"] == "static deny"
    assert result["staticDenyNoActionDecision"] is None

    # frozen permission event: returned unchanged, no throw
    assert result["frozenSameObject"] is True
    assert result["frozenEffect"] is None

    # bare-string decider stays a deny
    assert result["stringVerdictEffect"] == "deny"
    assert result["stringVerdictMessage"].startswith("[agent-meta runtime-gate] ")

    # ask is expressed as data
    assert result["askEffect"] == "ask"
    assert result["askMessage"].startswith("[agent-meta runtime-gate] ")

    # a throwing decider fails open (Q7): never rejects
    assert result["throwingDeciderRejected"] is False
    assert result["throwingDeciderEffect"] is None

    # kernel helpers
    assert result["normalizedBashAction"] == "shell"
    assert result["normalizedNull"] == {
        "source": "permission",
        "agent": "",
        "action": "",
        "resources": [],
        "effect": "",
        "sessionID": "",
        "tool": "",
    }
    assert result["classifyMalformed"] == "deny"
    assert result["decideMalformed"]["effect"] == "deny"
    assert result["observeDecideAbstains"] is True
    assert result["denyPassthroughNull"] is True
    assert result["denyPassthroughString"] is True

    # read-only family: allow for entry point and non-allowlisted agent in
    # action and tool-only forms, event untouched (no ask).
    read_only_actions = (
        "read", "glob", "grep", "list", "webfetch",
        "websearch", "question", "todowrite", "skill",
    )
    for action in read_only_actions:
        assert result["readOnlyClassify"][action] == "allow"
        assert result["readOnlyToolNormalized"][action] == action
        for agent in ("orchestrator", "rogue"):
            assert result["readOnlyEffects"][agent][action] is None
            assert result["readOnlyToolEffects"][agent][action] is None
            assert result["readOnlyUnmutated"][agent][action] is True
            assert result["readOnlyToolUnmutated"][agent][action] is True

    # edit/shell deny, unknown ask, allowlist unchanged, malformed/static deny.
    assert result["classifyEdit"] == "deny"
    assert result["classifyShell"] == "deny"
    assert result["classifyUnknown"] == "ask"
    assert result["classifyAllowlistedEdit"] == "allow"
    assert result["classifyMalformedNoAgent"] == "deny"
    assert result["classifyMalformedNoAction"] == "deny"
    assert result["classifyStaticDeny"] == "abstain"
