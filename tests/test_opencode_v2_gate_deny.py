"""#1423 — OpenCode runtime-gate deny as data (``effect``/``message``).

Spec: ``docs/specs/2026-12-07-opencode-gate-deny-spec.md``
(``SPEC-opencode-gate-deny-2026-12-07``).

Two layers, deliberately separated:

* **Static** (always runs): the template keeps the observe mode, registers the
  permission hook **only** inside the ``if (MODE === "enforce")`` branch
  (brace-balanced, not a line-order guess), and the evaluate callback contains
  no ``throw``/``Promise.reject`` (AC-1423.1/-2/-3/-6).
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
def _render(mode: str = "observe") -> str:
    """Render the shipped template with *mode* (same substitution as sync)."""
    return runtime_gate._render_plugin_template(
        TEMPLATE_PATH.read_text(encoding="utf-8"), mode, ["orchestrator"]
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
    # deny is delegated to the frozen-safe mutator, not inlined as an exception
    assert "denyPermission(event, verdict)" in block
    assert "catch" in block, "the decider call must be fail-open (Q7)"

    deny_fn = content[content.index("export function denyPermission") :]
    assert 'event.effect = "deny"' in deny_fn
    assert "event.message = `${MARKER} ${reason}`" in deny_fn
    assert "Object.isFrozen(event)" in deny_fn, "frozen events must not throw"


def test_decider_is_injectable_setup_parameter():
    """Review minor: an ESM export cannot be monkeypatched — pass the decider."""
    content = _code_only(_render("observe"))

    assert "async setup(ctx, decide = decidePermission)" in content
    assert "verdict = decide(event)" in content
    assert "export function decidePermission(event)" in content


def test_gap_plugin_mode_enforce_does_not_reach_artifact(tmp_path):
    """AC-1423.6 (gap pin, owned by #1256): config `enforce` still bakes observe."""
    assert runtime_gate._baked_plugin_mode() == "observe"

    log = SyncLog()
    runtime_gate.sync_runtime_gate_plugins(
        REPO_ROOT,
        tmp_path,
        {"runtime-gate": {"plugin-mode": "enforce"}},
        log,
        dry_run=False,
        provider="Opencode",
        provider_config={"Opencode": _v2_provider_config()},
    )
    artifact = tmp_path / ".opencode/plugins/agent-meta-runtime-gate.js"

    assert artifact.is_file(), log.warnings
    assert 'MODE = "observe"' in artifact.read_text(encoding="utf-8")


def test_permissions_fallback_untouched_by_this_change():
    """AC-1423.7: the plugin never owns the static deny; that stays elsewhere."""
    content = _code_only(_render("observe"))

    assert "permissions[" not in content
    assert "permission_deny" not in content


# ---------------------------------------------------------------------------
# executed behaviour (node-gated)
# ---------------------------------------------------------------------------
_NODE_DRIVER = r"""
import plugin, { decidePermission, denyPermission } from "./plugin.mjs";

function freshCtx() {
  const hooks = [];
  const ctx = {
    tool: { hook: async (name, cb) => { hooks.push([name, cb]); } },
    permission: { hook: async (name, cb) => { hooks.push([name, cb]); } },
  };
  return { ctx, hooks };
}

async function evaluateWith(decide) {
  const { ctx, hooks } = freshCtx();
  await plugin.setup(ctx, decide);
  const entry = hooks.find(([name]) => name === "evaluate");
  if (!entry) throw new Error("no evaluate hook registered");
  return entry[1];
}

const out = {};

// blocking verdict -> deny as data
const blockedEvent = { agent: "main-chat", action: "tool", resources: [] };
const returned = await (await evaluateWith(() => "blocked: rule R1"))(blockedEvent);
out.blockedEffect = blockedEvent.effect;
out.blockedMessage = blockedEvent.message;
out.blockedReturnedSameObject = returned === blockedEvent;
out.seamAbstains = decidePermission({}) === null;

// permitted verdict -> no mutation, no throw, undefined return
const allowedEvent = { agent: "main-chat", effect: "allow", message: "keep" };
const allowedReturn = await (await evaluateWith(() => null))(allowedEvent);
out.allowedEffect = allowedEvent.effect;
out.allowedMessage = allowedEvent.message;
out.allowedOwnKeys = Object.keys(allowedEvent).sort();
out.allowedReturnType = typeof allowedReturn;

// throwing decider -> fail-open (Q7), never rejects
const openEvent = { agent: "main-chat" };
const openReturn = await (await evaluateWith(() => {
  throw new Error("decider exploded");
}))(openEvent);
out.failOpenEffect = openEvent.effect ?? null;
out.failOpenReturnType = typeof openReturn;

// frozen event -> returned unchanged, no TypeError (ESM is strict mode)
const frozen = Object.freeze({ agent: "main-chat" });
const frozenReturn = await (await evaluateWith(() => "blocked"))(frozen);
out.frozenSameObject = frozenReturn === frozen;
out.frozenEffect = frozen.effect ?? null;

// non-object event -> passthrough, no throw
out.nullPassthrough = denyPermission(null, "x") === null;
out.stringPassthrough = denyPermission("nope", "x") === "nope";

console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_runtime_deny_contract_executed(tmp_path):
    """AC-1423.3/-4/-5 executed: deny + message, permitted no-op, fail-open."""
    (tmp_path / "plugin.mjs").write_text(_render("enforce"), encoding="utf-8")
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

    # AC-1423.2/-3: deny + human-readable reason, both forms served
    assert result["blockedEffect"] == "deny"
    assert result["blockedMessage"].startswith("[agent-meta runtime-gate] ")
    assert "blocked: rule R1" in result["blockedMessage"]
    assert result["blockedReturnedSameObject"] is True

    # AC-1423.4: permitted call is untouched
    assert result["allowedEffect"] == "allow"
    assert result["allowedMessage"] == "keep"
    assert result["allowedOwnKeys"] == ["agent", "effect", "message"]
    assert result["allowedReturnType"] == "undefined"

    # AC-1423.5: neither a throwing decider nor a frozen event raises
    assert result["failOpenEffect"] is None
    assert result["failOpenReturnType"] == "undefined"
    assert result["frozenSameObject"] is True
    assert result["frozenEffect"] is None
    assert result["nullPassthrough"] is True
    assert result["stringPassthrough"] is True

    # seam is inert until #1256 supplies a verdict
    assert result["seamAbstains"] is True
