"""Issue #1713: main-chat orchestrator-bypass guard.

The bug: on OpenCode the main chat spawned worker agents (``senior-developer``,
``backend-reviewer``, ``git``) directly via ``subagent`` and never invoked
``orchestrator``. This module pins the four acceptance criteria:

* (a) a runtime guard denies direct worker spawns from a non-dispatcher caller
  in strict mode (the OpenCode v2 permission event exposes the caller in
  ``agent`` and the target in ``resources`` — spike Q3), while allowing the
  required ``main chat -> orchestrator`` route and the documented ``git``
  exceptions (#1172 merge, single explicit git request);
* (b) the plan/handover templates require routing all implementation/review/
  commit loops through the orchestrator;
* (c) the ``1-Step`` / user-override exceptions are explicit and testable
  (strict has no user override);
* (d) the generated main-chat context carries the rule and the runtime guard
  enforces it.

Run: python3 -m pytest tests/test_orchestrator_dispatch_guard_1713.py -v
"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import runtime_gate  # noqa: E402
from lib.config import build_variables, load_config  # noqa: E402
from lib.context import sync_context_for_provider  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config, runtime_gate_vars  # noqa: E402
from lib.variables import (  # noqa: E402
    _orch_mode_flags,
    strip_inactive_conditional_blocks,
    substitute,
)

_TEMPLATE = (
    _REPO_ROOT / "templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl"
).read_text(encoding="utf-8")
_USE_ORCHESTRATOR = _REPO_ROOT / "rules" / "1-generic" / "use-orchestrator.md"

_PC = {
    "Opencode": {
        "has_plugins": True,
        "plugin_dir": ".opencode/plugins",
        "plugin_ext": ".js",
        "plugin_protocol": "opencode-plugin-v2-js",
    },
}

_WORKER_ROLES = ["developer", "senior-developer", "backend-reviewer", "git"]
_DISPATCHERS = ["orchestrator"]


def _render(
    *,
    enforce: bool = True,
    allowlist: list[str] | None = None,
    dispatchers: list[str] | None = None,
    direct_targets: list[str] | None = None,
) -> str:
    return runtime_gate._render_plugin_template(
        _TEMPLATE,
        "enforce",
        allowlist if allowlist is not None else _WORKER_ROLES,
        strict="true",
        dispatcher_roles=dispatchers if dispatchers is not None else _DISPATCHERS,
        enforce_orchestrator_routing="true" if enforce else "false",
        direct_dispatch_targets=(
            direct_targets
            if direct_targets is not None
            else list(runtime_gate.MAIN_CHAT_DIRECT_DISPATCH_TARGETS)
        ),
    )


# ---------------------------------------------------------------------------
# Python seam: baked constants from data (no provider-name branch)
# ---------------------------------------------------------------------------


def test_dispatcher_roles_come_from_role_registry_excluded_addressability():
    roles = runtime_gate._plugin_dispatcher_roles(_REPO_ROOT)
    assert roles == ["orchestrator"]
    assert "orchestrator" not in runtime_gate._plugin_agent_allowlist(_REPO_ROOT)
    for worker in _WORKER_ROLES:
        assert worker in runtime_gate._plugin_agent_allowlist(_REPO_ROOT)


def test_dispatcher_roles_fail_safe_on_broken_registry(tmp_path):
    root = tmp_path / "fw"
    (root / "config").mkdir(parents=True)
    (root / "config" / "role-defaults.yaml").write_text(
        "roles:\n"
        "  orchestrator:\n"
        "    routing:\n"
        "      addressability: excluded\n"
        "  broken: not-a-mapping\n"
        "  no-routing:\n"
        "    model: fast\n",
        encoding="utf-8",
    )
    assert runtime_gate._plugin_dispatcher_roles(root) == ["orchestrator"]
    assert runtime_gate._plugin_agent_allowlist(root) == []


def test_enforce_flag_is_strict_only_and_honours_provider_override():
    assert runtime_gate._plugin_enforce_orchestrator_routing({}, "Opencode") == "true"
    assert runtime_gate._plugin_enforce_orchestrator_routing(
        {"orchestrator": {"mode": "strict"}}, "Opencode"
    ) == "true"
    assert runtime_gate._plugin_enforce_orchestrator_routing(
        {"orchestrator": {"mode": "advisory"}}, "Opencode"
    ) == "false"
    assert runtime_gate._plugin_enforce_orchestrator_routing(
        {"orchestrator": {"mode": "main-chat"}}, "Opencode"
    ) == "false"
    override = {
        "orchestrator": {
            "mode": "strict",
            "provider-overrides": {"Opencode": {"mode": "advisory"}},
        }
    }
    assert runtime_gate._plugin_enforce_orchestrator_routing(
        override, "Opencode"
    ) == "false"


def test_enforce_flag_fails_safe_to_true_for_unknown_or_invalid_mode():
    """m1: only ``advisory``/``main-chat`` disable the guard; unknown is strict."""
    for bad in ("bogus", "", "disabled"):
        config = {"orchestrator": {"mode": bad}}
        assert runtime_gate._plugin_enforce_orchestrator_routing(
            config, "Opencode"
        ) == "true", bad
        override = {
            "orchestrator": {
                "mode": "advisory",
                "provider-overrides": {"Opencode": {"mode": bad}},
            }
        }
        assert runtime_gate._plugin_enforce_orchestrator_routing(
            override, "Opencode"
        ) == "true", bad


@pytest.mark.parametrize(
    "config,expected",
    [
        ({}, "true"),
        ({"orchestrator": {"mode": "strict"}}, "true"),
        ({"orchestrator": {"mode": "advisory"}}, "false"),
        ({"orchestrator": {"mode": "main-chat"}}, "false"),
    ],
)
def test_writer_bakes_guard_flag_and_dispatcher_roles(tmp_path, config, expected):
    log = SyncLog()
    runtime_gate.sync_runtime_gate_plugins(
        _REPO_ROOT, tmp_path, config, log, dry_run=False, provider="Opencode",
        provider_config=_PC,
    )
    artifact = tmp_path / ".opencode" / "plugins" / "agent-meta-runtime-gate.js"
    content = artifact.read_text(encoding="utf-8")
    assert "{{" not in content
    assert 'DISPATCHER_ROLES = ["orchestrator"]' in content
    assert f"ENFORCE_ORCHESTRATOR_ROUTING = {expected}" in content
    assert 'DIRECT_DISPATCH_TARGETS = ["git"]' in content


# ---------------------------------------------------------------------------
# Executed guard matrix (node-gated): real classify/decidePermission
# ---------------------------------------------------------------------------

NODE = shutil.which("node")

_DRIVER = r"""
import strictPlugin, * as strict from "./strict.mjs";
import advisoryPlugin from "./advisory.mjs";

function freshCtx() {
  const hooks = [];
  const ctx = {
    tool: { hook: async (name, cb) => { hooks.push([name, cb]); } },
    permission: { hook: async (name, cb) => { hooks.push([name, cb]); } },
  };
  return { ctx, hooks };
}
async function evaluateFor(plugin) {
  const { ctx, hooks } = freshCtx();
  await plugin.setup(ctx);
  const entry = hooks.find(([name]) => name === "evaluate");
  if (!entry) throw new Error("no evaluate hook registered");
  return entry[1];
}

const evaluate = await evaluateFor(strictPlugin);
const advisoryEvaluate = await evaluateFor(advisoryPlugin);

const out = { strict: {}, advisory: {} };
async function probe(bucket, evaluateFn, label, event) {
  const copy = { ...event };
  await evaluateFn(copy);
  bucket[label] = {
    effect: copy.effect ?? null,
    message: copy.message ?? null,
    unmutated: copy.effect === undefined && copy.message === undefined,
  };
}

const strictCases = {
  mainToOrchestrator: { agent: "build", action: "subagent", resources: ["orchestrator"] },
  mainToDeveloper: { agent: "build", action: "subagent", resources: ["developer"] },
  mainToSenior: { agent: "build", action: "subagent", resources: ["senior-developer"] },
  mainToReviewer: { agent: "build", action: "subagent", resources: ["backend-reviewer"] },
  mainToGit: { agent: "build", action: "subagent", resources: ["git"] },
  mainToUnknown: { agent: "build", action: "subagent", resources: ["custom-worker"] },
  mainMultiMixed: { agent: "build", action: "subagent", resources: ["orchestrator", "developer"] },
  orchestratorToDeveloper: { agent: "orchestrator", action: "subagent", resources: ["developer"] },
  orchestratorToReviewer: { agent: "orchestrator", action: "subagent", resources: ["backend-reviewer"] },
  orchestratorToGit: { agent: "orchestrator", action: "subagent", resources: ["git"] },
  orchestratorToOrchestrator: { agent: "orchestrator", action: "subagent", resources: ["orchestrator"] },
  workerToOrchestrator: { agent: "developer", action: "subagent", resources: ["orchestrator"] },
  noResources: { agent: "build", action: "subagent" },
  taskAlias: { agent: "build", action: "task", resources: ["developer"] },
  toolForm: { agent: "build", tool: "subagent", resources: ["developer"] },
};
for (const [label, event] of Object.entries(strictCases)) {
  await probe(out.strict, evaluate, label, event);
}
await probe(out.advisory, advisoryEvaluate, "mainToDeveloper", strictCases.mainToDeveloper);

// classify is exported and consistent with the hook verdict
out.classify = {
  mainToDeveloper: strict.classify(strict.normalizeEvent(strictCases.mainToDeveloper)),
  mainToOrchestrator: strict.classify(strict.normalizeEvent(strictCases.mainToOrchestrator)),
  mainToGit: strict.classify(strict.normalizeEvent(strictCases.mainToGit)),
  orchestratorToDeveloper: strict.classify(strict.normalizeEvent(strictCases.orchestratorToDeveloper)),
};
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_runtime_guard_denies_main_chat_worker_spawns_and_allows_routes(tmp_path):
    (tmp_path / "strict.mjs").write_text(_render(enforce=True), encoding="utf-8")
    (tmp_path / "advisory.mjs").write_text(_render(enforce=False), encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(_DRIVER, encoding="utf-8")
    completed = subprocess.run(
        [NODE, "driver.mjs"], cwd=tmp_path, capture_output=True, text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    strict = result["strict"]

    # Main chat direct worker spawns are denied with a clear reason.
    for label in ("mainToDeveloper", "mainToSenior", "mainToReviewer",
                  "mainToUnknown", "mainMultiMixed"):
        assert strict[label]["effect"] == "deny", label
        assert "orchestrator bypass" in strict[label]["message"], label
        assert 'agent="build"' in strict[label]["message"], label

    # Required route and documented git exceptions are allowed (unmutated).
    for label in ("mainToOrchestrator", "mainToGit"):
        assert strict[label]["effect"] is None, label
        assert strict[label]["unmutated"] is True, label

    # Orchestrator dispatches workers, but never itself (singleton).
    for label in ("orchestratorToDeveloper", "orchestratorToReviewer", "orchestratorToGit"):
        assert strict[label]["effect"] is None, label
        assert strict[label]["unmutated"] is True, label
    assert strict["orchestratorToOrchestrator"]["effect"] == "deny"

    # Worker -> orchestrator is anti-recursion denied.
    assert strict["workerToOrchestrator"]["effect"] == "deny"

    # Review finding 1: the deny reason names the actual cause per branch, not
    # one generic "bypass" label for every subagent deny.
    bypass_msg = strict["mainToDeveloper"]["message"]
    singleton_msg = strict["orchestratorToOrchestrator"]["message"]
    recursion_msg = strict["workerToOrchestrator"]["message"]
    assert "orchestrator bypass" in bypass_msg
    assert "orchestrator singleton" in singleton_msg
    assert "orchestrator bypass" not in singleton_msg
    assert 'agent="orchestrator"' in singleton_msg
    assert "anti-recursion" in recursion_msg
    assert "orchestrator bypass" not in recursion_msg
    assert 'agent="developer"' in recursion_msg
    assert len({bypass_msg, singleton_msg, recursion_msg}) == 3

    # Backward compatibility: no target evidence / action alias / tool form.
    assert strict["noResources"]["effect"] is None
    assert strict["taskAlias"]["effect"] == "deny"
    assert strict["toolForm"]["effect"] == "deny"

    # Advisory mode explicitly allows direct dispatch / user override.
    assert result["advisory"]["mainToDeveloper"]["effect"] is None

    # Exported classify matches the hook verdict.
    assert result["classify"] == {
        "mainToDeveloper": "deny",
        "mainToOrchestrator": "allow",
        "mainToGit": "allow",
        "orchestratorToDeveloper": "allow",
    }


_EMPTY_WARN_DRIVER = r"""
import plugin from "./empty.mjs";

const warnings = [];
const originalWarn = console.warn;
console.warn = (...args) => { warnings.push(args.join(" ")); };
const hooks = [];
const ctx = {
  tool: { hook: async (name, cb) => { hooks.push([name, cb]); } },
  permission: { hook: async (name, cb) => { hooks.push([name, cb]); } },
};
await plugin.setup(ctx);
console.warn = originalWarn;
const evaluate = hooks.find(([name]) => name === "evaluate")[1];
const event = { agent: "build", action: "subagent", resources: ["developer"] };
await evaluate(event);
console.log(JSON.stringify({
  warnings,
  effect: event.effect ?? null,
  message: event.message ?? null,
  unmutated: event.effect === undefined && event.message === undefined,
}));
"""


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_empty_dispatcher_roles_warns_at_setup_and_fails_open(tmp_path):
    """Review finding 2: empty DISPATCHER_ROLES must not fail open silently."""
    (tmp_path / "empty.mjs").write_text(
        _render(enforce=True, dispatchers=[]), encoding="utf-8"
    )
    (tmp_path / "driver.mjs").write_text(_EMPTY_WARN_DRIVER, encoding="utf-8")
    completed = subprocess.run(
        [NODE, "driver.mjs"], cwd=tmp_path, capture_output=True, text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    # Runtime warning fires exactly once at setup and names the condition.
    assert len(result["warnings"]) == 1, result["warnings"]
    assert "DISPATCHER_ROLES is empty" in result["warnings"][0]
    assert "fails open" in result["warnings"][0]
    # Behaviour is unchanged: the guard fails open (allows) without mutating.
    assert result["effect"] is None
    assert result["unmutated"] is True


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_non_empty_dispatcher_roles_emits_no_warning(tmp_path):
    (tmp_path / "strict.mjs").write_text(_render(enforce=True), encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(
        _EMPTY_WARN_DRIVER.replace('./empty.mjs', './strict.mjs'),
        encoding="utf-8",
    )
    completed = subprocess.run(
        [NODE, "driver.mjs"], cwd=tmp_path, capture_output=True, text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    assert result["warnings"] == []
    # Normal strict behavior: Main Chat -> worker is denied.
    assert result["effect"] == "deny"
    assert "orchestrator bypass" in result["message"]


def test_writer_warns_when_dispatcher_roles_are_empty(tmp_path, monkeypatch):
    """Review finding 2, sync-time counterpart: the generator warns loudly."""
    monkeypatch.setattr(runtime_gate, "_plugin_dispatcher_roles", lambda _root: [])
    log = SyncLog()
    runtime_gate.sync_runtime_gate_plugins(
        _REPO_ROOT, tmp_path, {"orchestrator": {"mode": "strict"}}, log,
        dry_run=False, provider="Opencode", provider_config=_PC,
    )
    assert any(
        "no dispatcher roles" in w and "fails open" in w for w in log.warnings
    ), log.warnings
    artifact = tmp_path / ".opencode" / "plugins" / "agent-meta-runtime-gate.js"
    assert "DISPATCHER_ROLES = []" in artifact.read_text(encoding="utf-8")


def test_writer_does_not_warn_when_dispatcher_roles_present(tmp_path):
    log = SyncLog()
    runtime_gate.sync_runtime_gate_plugins(
        _REPO_ROOT, tmp_path, {"orchestrator": {"mode": "strict"}}, log,
        dry_run=False, provider="Opencode", provider_config=_PC,
    )
    assert not any("no dispatcher roles" in w for w in log.warnings), log.warnings


# ---------------------------------------------------------------------------
# Rule text: explicit, testable exceptions (AC a/c/d)
# ---------------------------------------------------------------------------


_TIER_PC = {
    "hook": {"has_hooks": True, "hook_protocol": "claude-code-json"},
    "plugin": {"has_plugins": True, "plugin_protocol": "opencode-plugin-js"},
    "permission": {},
    "advisory": {},
}

_TIER_CAPS = {
    "hook": {},
    "plugin": {},
    "permission": {"runtime_gate": "permission"},
    "advisory": {"runtime_gate": "advisory"},
}


def _render_rule(mode: str, tier: str = "hook") -> str:
    flags = _orch_mode_flags(mode)
    flags.update(runtime_gate_vars(_TIER_PC[tier], _TIER_CAPS[tier], {}))
    flags.update({
        "GATE_NEUTRAL": "false",
        "SPEC_PLAN_WORKFLOW_ENABLED": "false",
        "AUTO_COMMIT_ENABLED": "false",
        "ROLE_GIT_ACTIVE": "true",
        "NATIVE_EXTENSIONS_ENABLED": "true",
        "NATIVE_EXTENSIONS_WHITELIST_ACTIVE": "false",
        "NATIVE_EXTENSIONS_WHITELIST_TABLE": "",
        "DIRECT_DISPATCH_ENABLED": "false",
        "DIRECT_DISPATCH_SECTION": "",
        "INTENT_ROUTING_TABLE": "",
        "A2A_HANDOFF_BLOCK": "",
        "STATUS_TABLE_BLOCK": "",
        "PIPELINE_DETAILS_DIR": ".opencode/pipeline-details",
        "ROUTING_DETAILS_ENABLED": "false",
        "ROUTING_DETAILS_PATH": ".opencode/routing-details.md",
    })
    text = substitute(
        _USE_ORCHESTRATOR.read_text(encoding="utf-8"), flags,
        "use-orchestrator.md", SyncLog(),
    )
    return strip_inactive_conditional_blocks(text, flags)


def test_strict_rule_names_mandatory_dispatcher_and_precise_exceptions():
    rendered = _render_rule("strict")
    assert "**Direct-Dispatch-Ausnahmen:**" in rendered
    assert "einziger Dispatcher für Dev/Review/Commit-Loops" in rendered
    assert "`orchestrator` (Pflichtroute)" in rendered
    assert "`git` (Merge-Muster oder Einzelbefehl)" in rendered
    assert "**1-Step** = ein lesender Tool-Call" in rendered
    assert "`Read`/`Glob`/`Grep`" in rendered
    assert "**User-Override** nur `advisory`/`main-chat`, nie `strict`" in rendered
    assert "Verboten: direkter Dispatch an Worker-Rollen" in rendered
    assert "(Dev-Tiers, Reviewer, Test-Rollen) statt an `orchestrator`/`git`" in rendered
    assert "Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben)." in rendered
    # The strict gate sentence itself stays intact (byte-stable prefix).
    assert rendered.startswith(
        "# CRITICAL GATE\n"
        "MAIN CHAT darf nicht selbst editieren. ALLES -> `orchestrator`. Keine Ausnahmen.\n"
    )


@pytest.mark.parametrize("tier", ["hook", "plugin", "permission", "advisory"])
def test_strict_rule_renders_direct_dispatch_exceptions_for_every_tier(tier):
    """B1: the exception block is mode-gated, not tier-gated (GATE_PARTIAL etc.)."""
    rendered = _render_rule("strict", tier)
    assert "**Direct-Dispatch-Ausnahmen:**" in rendered
    assert "`orchestrator` (Pflichtroute)" in rendered
    assert "`git` (Merge-Muster oder Einzelbefehl)" in rendered
    assert "**1-Step** = ein lesender Tool-Call (`Read`/`Glob`/`Grep`)" in rendered
    assert "**User-Override** nur `advisory`/`main-chat`, nie `strict`" in rendered
    assert "Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben)." in rendered


def test_advisory_rule_allows_user_override_and_1step_definition():
    rendered = _render_rule("advisory", "advisory")
    assert "Ausnahme: User Override oder 1-Step (siehe Direct-Dispatch-Ausnahmen)" in rendered
    assert "**User-Override** nur `advisory`/`main-chat`, nie `strict`" in rendered
    assert "**Direct-Dispatch-Ausnahmen:**" in rendered
    assert "Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben)." in rendered


@pytest.mark.parametrize("tier", ["hook", "plugin", "permission", "advisory"])
def test_advisory_rule_renders_the_referenced_exception_block_for_every_tier(tier):
    """B1: advisory mode's ``(siehe Direct-Dispatch-Ausnahmen)`` is never dangling."""
    rendered = _render_rule("advisory", tier)
    assert "(siehe Direct-Dispatch-Ausnahmen)" in rendered
    assert "**Direct-Dispatch-Ausnahmen:**" in rendered


def test_main_chat_mode_has_no_orchestrator_route_section():
    rendered = _render_rule("main-chat")
    assert "Main Chat ist Router + Worker" in rendered
    assert "Direct-Dispatch-Ausnahmen" not in rendered


def test_generated_main_chat_context_carries_the_routing_rule(tmp_path):
    """AC d: the rendered AGENTS.md managed block embeds the new rule text."""
    config = load_config(_REPO_ROOT / ".meta-config" / "project.yaml")
    variables, _ = build_variables(config, _REPO_ROOT, tmp_path)
    provider_config = load_providers_config(_REPO_ROOT, config)
    log = SyncLog()
    sync_context_for_provider(
        _REPO_ROOT, tmp_path, config, variables, log, dry_run=False,
        provider="Opencode", provider_config=provider_config,
        active_set=frozenset(),
    )
    block = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "**Direct-Dispatch-Ausnahmen:**" in block
    assert "`orchestrator` ist einziger Dispatcher" in block
    assert "`orchestrator` (Pflichtroute)" in block


def test_generated_permission_tier_context_carries_direct_dispatch_exceptions(tmp_path):
    """B1: strict + permission tier (Opencode v1) renders the full exception block."""
    config = load_config(_REPO_ROOT / ".meta-config" / "project.yaml")
    # Force the v1 surface on a copy: the repo project opts into Opencode v2
    # (plugin tier); v1 resolves to the permission tier (GATE_PARTIAL).
    config = copy.deepcopy(config)
    provider_options = config.get("provider-options")
    if isinstance(provider_options, dict):
        opencode_options = provider_options.get("Opencode")
        if isinstance(opencode_options, dict):
            opencode_options.pop("surface-version", None)
    variables, _ = build_variables(config, _REPO_ROOT, tmp_path)
    provider_config = load_providers_config(_REPO_ROOT, config)
    log = SyncLog()
    sync_context_for_provider(
        _REPO_ROOT, tmp_path, config, variables, log, dry_run=False,
        provider="Opencode", provider_config=provider_config,
        active_set=frozenset(),
    )
    block = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "# CRITICAL GATE (runtime-partially enforced)" in block
    assert "NICHT erzwungen" in block
    assert "**Direct-Dispatch-Ausnahmen:**" in block
    assert "`orchestrator` (Pflichtroute)" in block
    assert "`git` (Merge-Muster oder Einzelbefehl)" in block
    assert "**1-Step** = ein lesender Tool-Call (`Read`/`Glob`/`Grep`)" in block
    assert "Einzige Ausnahmen: Direct-Dispatch-Ausnahmen (oben)." in block
    assert "Einzige Ausnahmen bleiben User-Override.\n" not in block


# ---------------------------------------------------------------------------
# Plan / handover templates require routing through the orchestrator (AC b)
# ---------------------------------------------------------------------------


def test_planner_plan_template_requires_orchestrator_routing():
    planner = (_REPO_ROOT / "agents" / "1-generic" / "planner.md").read_text(
        encoding="utf-8"
    )
    assert "**Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`" in planner
    assert "der Main Chat reicht nur den Brief ein" in planner
    assert "the main chat only hands the brief to the `orchestrator`" in planner
    assert "Execution, review and commit loops are owned by the `orchestrator`" in planner


def test_writing_plans_rule_requires_orchestrator_routing():
    rule = (_REPO_ROOT / "rules" / "1-generic" / "writing-plans.md").read_text(
        encoding="utf-8"
    )
    assert "**Routing:** Alle Implementierungs-/Review-/Commit-Loops laufen über den `orchestrator`" in rule
    assert "## Routing und Ausführung" in rule
    assert "keine Worker direkt" in rule


def test_plan_ledger_handoff_requires_orchestrator_owned_loop():
    rule = (_REPO_ROOT / "rules" / "1-generic" / "plan-ledger.md").read_text(
        encoding="utf-8"
    )
    assert "**Routing:** Der Task-Loop (Implementer, Reviewer, Fix-Runden) gehört dem" in rule
    assert "keine Worker direkt" in rule
    assert "`subagent-driven-development` läuft nur innerhalb eines vom `orchestrator`" in rule


def test_recommended_sdd_skill_tip_requires_orchestrator_owned_loop():
    data = yaml.safe_load(
        (_REPO_ROOT / "config" / "recommended-skills.yaml").read_text(encoding="utf-8")
    )
    entry = next(
        item for item in data["recommended-skills"]
        if item["name"] == "subagent-driven-development"
    )
    assert "orchestrator-started loop" in entry["tips"]
    assert "main chat only hands the brief to the orchestrator" in entry["tips"]
