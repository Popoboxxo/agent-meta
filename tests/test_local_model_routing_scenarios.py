"""Consumer scenarios 119, 120 and 121 for local model routing (task-17).

Covers IC-1/IC-3/IC-5 end-to-end and AC 67-80 / AC 81-96 at the scenario
config level:

* 119-local-model-routing: static ``local-workers`` with ``local-models``,
  ``allow-local-for-security: true`` and an explicit orchestrator pin;
  workers resolve the local model, the orchestrator stays unaffected, the
  pool line, D9 write/mini-task prose, D10 default-ON §4b and D11 spawn-limit
  block/tracker contract render.
* 120-local-model-routing-delegation: ``orchestrator-decides`` with global
  ``local-delegation`` allowlist, provider ``all-workers`` override, D10
  ``runtime-instructions: true``, custom delegation thresholds/caps and D11
  ``spawn-limits``; prompt rules, degraded note, chunking caps without numeric
  duplication, configured thresholds, A2A rule blocks and configured spawn
  limits render.
* 121-local-model-routing-runtime-instructions: active local pool with a
  provider-scoped ``runtime-instructions: false`` switch-off and no
  ``spawn-limits``; §4b renders only the disabled notice with
  ``runtime-instructions-disabled``, the configured policy stays untouched,
  the other provider keeps the default-ON branch and the A2A rule stays
  byte-identical across the switch with no spawn-limit note.

The test runs in-process against the real sync render helpers; the executable
shell asserts under tests/scenarios/asserts/ verify the full CLI sync output.
"""
from __future__ import annotations

import copy
import contextlib
import io
import os
import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.agent_sync import _build_provider_vars  # noqa: E402
from scripts.lib.config import (  # noqa: E402
    _validate_config,
    build_variables,
    load_config,
)
from scripts.lib.log import SyncLog  # noqa: E402
from scripts.lib.model_resolution import resolve_model  # noqa: E402
from scripts.lib.providers import load_providers_config  # noqa: E402
from scripts.lib.rules import _merged_rule_vars  # noqa: E402
from scripts.lib.variables import (  # noqa: E402
    _model_routing_flags,
    strip_inactive_conditional_blocks,
    substitute,
)

_SCENARIOS = (
    "119-local-model-routing",
    "120-local-model-routing-delegation",
    "121-local-model-routing-runtime-instructions",
)
_CONFIGS = _REPO_ROOT / "tests" / "scenarios" / "configs"
_ASSERTS = _REPO_ROOT / "tests" / "scenarios" / "asserts"
_REGISTRY = _REPO_ROOT / "tests" / "scenarios" / "registry.md"
_ORCHESTRATOR_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
_A2A_RULE = _REPO_ROOT / "rules" / "1-generic" / "a2a-delegation-gates.md"

_SECTION_4B = "## 4b. Runtime local-delegation instructions"
_SECTION_5 = "## 5. Pre-delegation self-validation gate"
_PAL_RE = re.compile(r"\{\{PAL_[A-Z0-9_]+\}\}")

_LOCAL_PLACEHOLDER_MARKERS = (
    "{{ORCH_LOCAL",
    "{{LOCAL_MAX_FILES",
    "{{TASK_SIZE_",
    "{{ORCH_SPAWN_LIMITS",
    "{{MAX_FILES_PER_DISPATCH",
)


def _load_scenario(name: str) -> dict:
    return load_config(_CONFIGS / f"{name}.project.yaml")


def _assert_sync_validation_clean(name: str) -> None:
    """Run the sync config validator in-process and assert zero errors."""
    config_path = _CONFIGS / f"{name}.project.yaml"
    config = load_config(config_path)
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(stderr):
            _validate_config(config, config_path)
    except SystemExit as exc:
        raise AssertionError(
            f"{name}: sync validation failed (exit {exc.code}): "
            f"{stderr.getvalue().strip()}"
        ) from exc
    error_lines = [
        line
        for line in stderr.getvalue().splitlines()
        if line.lstrip().startswith("ERROR:")
    ]
    assert error_lines == [], f"{name}: sync validation reported errors: {error_lines}"


def _active_set(config: dict) -> frozenset[str]:
    return frozenset(config.get("roles") or [])


def _render_orchestrator(
    config: dict, provider: str, registry: dict
) -> tuple[str, dict]:
    variables, _warnings = build_variables(config, _REPO_ROOT)
    variables = dict(variables)
    pvars = _build_provider_vars(
        registry[provider],
        provider,
        variables,
        _REPO_ROOT,
        config=config,
        active_set=_active_set(config),
    )
    variables.update(pvars)
    rule_vars = _merged_rule_vars(
        _REPO_ROOT,
        _REPO_ROOT,
        config,
        provider,
        registry[provider],
        variables,
        active_set=_active_set(config),
        provider_config=registry,
    )
    variables.update(rule_vars)
    variables.update(_model_routing_flags(config, provider, registry))
    rendered = substitute(
        _ORCHESTRATOR_TEMPLATE.read_text(encoding="utf-8"),
        variables,
        "agents/1-generic/orchestrator.md",
        SyncLog(),
    )
    rendered = strip_inactive_conditional_blocks(rendered, variables, log=SyncLog())
    return rendered, variables


def _render_a2a_rule(config: dict, provider: str, registry: dict) -> str:
    base_vars, _warnings = build_variables(config, _REPO_ROOT)
    merged = _merged_rule_vars(
        _REPO_ROOT,
        _REPO_ROOT,
        config,
        provider,
        registry[provider],
        base_vars,
        active_set=_active_set(config),
        provider_config=registry,
    )
    rendered = substitute(
        _A2A_RULE.read_text(encoding="utf-8"),
        merged,
        "rules/1-generic/a2a-delegation-gates.md",
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, merged, log=SyncLog())


def _section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    finish = text.index(end, begin)
    return text[begin:finish]


def _assert_no_local_placeholder_residue(rendered: str, label: str) -> None:
    for token in _LOCAL_PLACEHOLDER_MARKERS:
        assert token not in rendered, f"{label}: unresolved placeholder {token}"
    cleaned = _PAL_RE.sub("", rendered)
    assert "{{" not in cleaned, f"{label}: unresolved placeholder residue"
    assert "}}" not in cleaned, f"{label}: unresolved placeholder residue"


def test_task_17_scenarios():
    # --- scenario files, executable asserts and registry rows exist --------
    for name in _SCENARIOS:
        config_path = _CONFIGS / f"{name}.project.yaml"
        assert config_path.is_file(), f"missing scenario config: {config_path}"
        assert_script = _ASSERTS / f"{name}.sh"
        assert assert_script.is_file(), f"missing assert script: {assert_script}"
        assert os.access(assert_script, os.X_OK), (
            f"assert script not executable: {assert_script}"
        )
    registry_text = _REGISTRY.read_text(encoding="utf-8")
    for name in _SCENARIOS:
        assert f"`{name}`" in registry_text, f"registry row missing: {name}"

    # Every scenario config must pass sync validation with zero errors.
    for name in _SCENARIOS:
        _assert_sync_validation_clean(name)

    registry = load_providers_config(_REPO_ROOT)

    # =====================================================================
    # 119 - static local-workers
    # =====================================================================
    cfg119 = _load_scenario("119-local-model-routing")
    overrides119 = cfg119["orchestrator"]["provider-overrides"]
    claude_local = overrides119["Claude"]["local-models"][0]["model"]
    opencode_local = overrides119["Opencode"]["local-models"][0]["model"]
    assert overrides119["Claude"]["local-workers"] is True
    assert overrides119["Claude"]["allow-local-for-security"] is True
    assert overrides119["Opencode"]["local-workers"] is True
    assert overrides119["Opencode"]["allow-local-for-security"] is True

    # Worker roles resolve the provider's active local model; security role
    # code-reviewer is included through allow-local-for-security: true.
    for provider, expected in (
        ("Claude", claude_local),
        ("Opencode", opencode_local),
    ):
        for role in ("developer", "code-reviewer"):
            model = resolve_model(
                role,
                cfg119,
                _REPO_ROOT,
                provider=provider,
                provider_config=registry,
                log=SyncLog(),
            )
            assert model == expected, (provider, role, model, expected)

    # Orchestrator is unaffected: Opencode keeps the explicit pin, Claude
    # resolves its normal default (never the local worker model).
    pin = overrides119["Opencode"]["model"]
    assert pin == "opencode-go/kimi-k3"
    assert (
        resolve_model(
            "orchestrator",
            cfg119,
            _REPO_ROOT,
            provider="Opencode",
            provider_config=registry,
            log=SyncLog(),
        )
        == pin
    )
    claude_orchestrator = resolve_model(
        "orchestrator",
        cfg119,
        _REPO_ROOT,
        provider="Claude",
        provider_config=registry,
        log=SyncLog(),
    )
    assert claude_orchestrator
    assert claude_orchestrator != claude_local

    for provider, local_model in (
        ("Claude", claude_local),
        ("Opencode", opencode_local),
    ):
        rendered, variables = _render_orchestrator(cfg119, provider, registry)
        label = f"119/{provider}"
        assert variables["ORCH_LOCAL_WORKERS"] == "true"
        assert variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
        assert variables["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
        assert "## 4a. Model routing (orchestrator-decides)" in rendered
        assert f"- local: {local_model}" in rendered, f"{label}: pool line"
        # D9 write verification + mini-task block + zero-write rule.
        assert "Write verification (D9, unconditional" in rendered
        assert "Lokale Mini-Task-Hülle (D9):" in rendered
        assert "genau ein Deliverable/Finding" in rendered
        assert "Local zero-write rule (D9" in rendered
        # D10 default-ON §4b with triggers, audit and pointers.
        section_4b = _section(rendered, _SECTION_4B, _SECTION_5)
        assert "delegiere X lokal" in section_4b
        assert "all workers local" in section_4b
        assert "reason=user-instruction" in section_4b
        assert "runtime-instructions-disabled" not in rendered
        assert "Local delegation mention" in rendered
        assert "Runtime local instruction pointer" in rendered
        # D11 unconditional spawn-limit block in §6/§10 and tracker counters.
        assert rendered.count("Spawn-Limits (per model class;") >= 2
        assert "- local: max-parallel=1 (default), max-total=1 (default)" in rendered
        assert "SPAWN_COUNTS: <class>=<n>/<max-total|unlimited>" in rendered
        assert "SPAWN_INFLIGHT: <class>=<n>" in rendered
        assert "orchestrator spawn" in rendered
        _assert_no_local_placeholder_residue(rendered, label)

    # =====================================================================
    # 120 - local delegation policy, caps, D10 and D11 spawn limits
    # =====================================================================
    cfg120 = _load_scenario("120-local-model-routing-delegation")
    orch120 = cfg120["orchestrator"]
    assert orch120["model-routing"] == "orchestrator-decides"
    assert orch120["local-delegation"]["mode"] == "allowlist"
    assert orch120["local-delegation"]["allowed-roles"] == ["developer"]
    assert orch120["local-delegation"]["max-task-size"] == "S"
    assert orch120["local-delegation"]["on-zero-write"] == "escalate"
    assert orch120["delegation"]["task-sizes"] == {
        "S": 3,
        "M": 9,
        "L": 25,
        "XL": 40,
    }
    assert orch120["delegation"]["max-files-per-dispatch"] == 3
    assert orch120["delegation"]["local-max-files"] == 2
    assert (
        orch120["provider-overrides"]["Claude"]["local-delegation"][
            "runtime-instructions"
        ]
        is True
    )
    assert (
        orch120["provider-overrides"]["Opencode"]["local-delegation"][
            "runtime-instructions"
        ]
        is True
    )

    expected_policy = {
        "Claude": "mode=all-workers; roles=all; max-task-size=-",
        "Opencode": "mode=allowlist; roles=developer; max-task-size=S",
    }
    for provider in ("Claude", "Opencode"):
        rendered, variables = _render_orchestrator(cfg120, provider, registry)
        label = f"120/{provider}"
        assert variables["ORCH_DYNAMIC_LOCAL"] == "true"
        assert variables["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
        assert "**Local delegation policy:**" in rendered
        assert expected_policy[provider] in rendered
        assert "> **Degradiert (lokal):**" in rendered
        # Chunking block owns the cap numbers; no numeric duplication in the
        # mini-task envelope.
        assert "**Chunking rule (owns cap numbers and ownership):**" in rendered
        assert (
            "each dispatch handles at most `3` files; local-model dispatches "
            "handle at most `2` files each"
        ) in rendered
        assert rendered.count("each dispatch handles at most `3` files") == 1
        mini_start = rendered.index("**Lokale Mini-Task-Hülle (D9):**")
        mini_block = rendered[mini_start : rendered.index("\n\n", mini_start)]
        assert "at most" not in mini_block
        assert "Chunking-Regel oben besitzt die Zahlen" in mini_block
        # Thresholds rendered from config (custom task-sizes).
        for row in (
            "S (≤3 files)",
            "M (4–9 files)",
            "L (10–25 files)",
            "XL (26–40 files)",
        ):
            assert row in rendered, (label, row)
        assert "S (≤2 files)" not in rendered
        # D10 default branch renders (provider runtime-instructions true).
        assert "delegiere X lokal" in rendered
        assert "runtime-instructions-disabled" not in rendered
        # D9/§4b zero-write reaction renders configured escalate (not block).
        assert variables["ORCH_LOCAL_ON_ZERO_WRITE"] == "escalate"
        section_4b = _section(rendered, _SECTION_4B, _SECTION_5)
        assert "provider-effective `on-zero-write` = `escalate`" in section_4b
        assert (
            "`escalate` = at most one dispatch on the role's non-local "
            "external/role-default model"
        ) in section_4b
        assert rendered.count("on-zero-write=escalate") == 2, label
        assert (
            rendered.count("provider-effective `on-zero-write` = `escalate`") == 1
        ), label
        assert "Lokale Zero-Write-Regel (on-zero-write=escalate)" in rendered
        assert (
            "höchstens ein Dispatch auf das rollen-externe/Rollen-Default-Modell"
            in rendered
        )
        assert "on-zero-write=block" not in rendered, label
        # D11 spawn-limit block shows the configured values.
        assert (
            "- local: max-parallel=1 (default), max-total=2 (configured)" in rendered
        )
        assert (
            "- powerful: max-parallel=2 (configured cap 5, clamped to global "
            "ceiling 2), max-total=2 (default)"
        ) in rendered
        assert (
            "- ultra: max-parallel=2 (explicit null = no class cap; uses global "
            "ceiling 2), max-total=unlimited (explicit null = unlimited)"
        ) in rendered
        _assert_no_local_placeholder_residue(rendered, label)

    rule120 = _render_a2a_rule(cfg120, "Claude", registry)
    assert "## Lokale Modelle: Pool, Policy und Guardrails" in rule120
    assert "D10-Ausrichtung" in rule120
    assert "## Spawn-Limits pro Modellklasse (advisory)" in rule120
    assert "delegation.spawn-limits" in rule120
    local_idx = rule120.index("## Lokale Modelle")
    d10_idx = rule120.index("D10-Ausrichtung")
    spawn_idx = rule120.index("## Spawn-Limits pro Modellklasse")
    assert local_idx < d10_idx < spawn_idx
    assert rule120.count("D10-Ausrichtung") == 1
    assert "{{" not in rule120 and "}}" not in rule120

    # =====================================================================
    # 121 - D10 switch-off with provider-scoped runtime-instructions: false
    # =====================================================================
    cfg121 = _load_scenario(
        "121-local-model-routing-runtime-instructions"
    )
    orch121 = cfg121["orchestrator"]
    assert "spawn-limits" not in (orch121.get("delegation") or {})
    assert (
        orch121["provider-overrides"]["Claude"]["local-delegation"][
            "runtime-instructions"
        ]
        is False
    )
    claude_local121 = orch121["provider-overrides"]["Claude"]["local-models"][0][
        "model"
    ]
    opencode_local121 = orch121["provider-overrides"]["Opencode"]["local-models"][
        0
    ]["model"]

    claude121, claude_vars = _render_orchestrator(cfg121, "Claude", registry)
    opencode121, opencode_vars = _render_orchestrator(cfg121, "Opencode", registry)
    assert claude_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    assert opencode_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"

    claude_4b = _section(claude121, _SECTION_4B, _SECTION_5)
    assert "Runtime local-delegation instructions disabled" in claude_4b
    assert "local-delegation.runtime-instructions: false" in claude_4b
    assert "runtime-instructions-disabled" in claude_4b
    for forbidden in (
        "Recognize German/English triggers",
        "delegiere X lokal",
        "Policy override",
        "Binding D9 guardrails",
        "reason=user-instruction",
        "Default-branch rejections",
        "runtime-capability-unverified",
    ):
        assert forbidden not in claude_4b, forbidden
    assert "Local delegation mention" not in claude121
    assert "Runtime local instruction pointer" not in claude121

    # Configured policy and local pool remain valid and untouched.
    assert "**Local delegation policy:**" in claude121
    assert "mode=all-workers; roles=all; max-task-size=-" in claude121
    assert "> **Degradiert (lokal):**" in claude121
    assert f"- local: {claude_local121}" in claude121
    claude_developer = resolve_model(
        "developer",
        cfg121,
        _REPO_ROOT,
        provider="Claude",
        provider_config=registry,
        log=SyncLog(),
    )
    assert claude_developer and claude_developer != claude_local121

    # Provider-scoped false only affects Claude; Opencode stays default ON.
    opencode_4b = _section(opencode121, _SECTION_4B, _SECTION_5)
    assert "Recognize German/English triggers" in opencode_4b
    assert "delegiere X lokal" in opencode_4b
    assert "runtime-instructions-disabled" not in opencode_4b
    assert "Local delegation mention" in opencode121
    assert f"- local: {opencode_local121}" in opencode121

    for rendered, label in (
        (claude121, "121/Claude"),
        (opencode121, "121/Opencode"),
    ):
        _assert_no_local_placeholder_residue(rendered, label)

    # A2A rule is byte-identical across the runtime-instructions switch and
    # carries no spawn-limit note without a spawn-limits key.
    rule121_false = _render_a2a_rule(cfg121, "Claude", registry)
    cfg121_on = copy.deepcopy(cfg121)
    cfg121_on["orchestrator"]["provider-overrides"]["Claude"]["local-delegation"][
        "runtime-instructions"
    ] = True
    rule121_true = _render_a2a_rule(cfg121_on, "Claude", registry)
    assert rule121_false == rule121_true
    assert "## Lokale Modelle: Pool, Policy und Guardrails" in rule121_false
    assert "D10-Ausrichtung" in rule121_false
    assert "Spawn-Limits pro Modellklasse" not in rule121_false
    assert "delegation.spawn-limits" not in rule121_false
    assert "{{" not in rule121_false and "}}" not in rule121_false
