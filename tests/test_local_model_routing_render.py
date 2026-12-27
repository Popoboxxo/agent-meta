"""Render state, pool, flags and conditional registration (task-6).

Covers IC-5 (D9/D10/D11) of SPEC-local-model-routing:

* local pool source, render order tiers -> free -> preferred -> local and
  tail-drop priority (local dropped first), byte-identical output with empty
  local source;
* ``_model_routing_flags`` new keys and exact formulas (inert policy,
  orchestrator-only pin, static local worker assignment, mini-task gate,
  delegation cap, zero-write rule, mini-task block);
* D10 ``ORCH_LOCAL_RUNTIME_INSTRUCTIONS`` default-ON flag, registration
  (deliberately NOT false-default), global-vs-provider scope and standalone
  ``"true"``;
* D11 ``ORCH_SPAWN_LIMITS_CONFIGURED`` false-default/strip/standalone and
  ``ORCH_SPAWN_LIMITS_BLOCK`` neutral fallback; no `_model_routing_flags` key;
* conditional strip/orphan behaviour, standalone placeholders and
  ``_BUILTIN_VARS`` registration.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

import pytest  # noqa: E402

from scripts.lib import variables as variables_mod  # noqa: E402
from scripts.lib.config import _build_orch_variables  # noqa: E402
from scripts.lib.consistency import placeholders as placeholders_mod  # noqa: E402
from scripts.lib.standalone import (  # noqa: E402
    _CONDITIONAL_FALSE_FLAGS,
    _NEUTRAL_PROJECT_FALLBACKS,
    _standalone_variables,
)
from scripts.lib.variables import (  # noqa: E402
    _FALSE_DEFAULT_CONDITIONALS,
    _MODEL_ROUTING_CONDITIONAL_FLAGS,
    _active_pool_sources,
    _model_pool_block,
    _model_routing_flags,
    _render_pool_entries,
    strip_inactive_conditional_blocks,
)

_PROVIDER = "Alpha"
_OTHER = "Beta"

_NEW_BOOLEAN_FLAGS = (
    "ORCH_DYNAMIC_LOCAL",
    "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE",
    "ORCH_LOCAL_DELEGATION_DEGRADED",
    "ORCH_LOCAL_RUNTIME_INSTRUCTIONS",
    "ORCH_LOCAL_MINI_TASK_ACTIVE",
    "ORCH_DELEGATION_CAP_ACTIVE",
)

_NEW_VALUE_FLAGS = (
    "ORCH_LOCAL_DELEGATION_MODE",
    "ORCH_LOCAL_DELEGATION_ROLES",
    "ORCH_LOCAL_DELEGATION_MAX_SIZE",
    "ORCH_LOCAL_DELEGATION_BLOCK",
    "ORCH_LOCAL_MINI_TASK_BLOCK",
    "ORCH_LOCAL_ON_ZERO_WRITE",
    "ORCH_LOCAL_ZERO_WRITE_RULE",
)

_FALSE_DEFAULT_NEW_GATES = (
    "ORCH_DYNAMIC_LOCAL",
    "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE",
    "ORCH_LOCAL_DELEGATION_DEGRADED",
    "ORCH_LOCAL_MINI_TASK_ACTIVE",
    "ORCH_DELEGATION_CAP_ACTIVE",
    "ORCH_LOCAL_DELEGATION_CONFIGURED",
    "MAX_FILES_PER_DISPATCH_SET",
    "ORCH_SPAWN_LIMITS_CONFIGURED",
)

_NEW_PLACEHOLDERS = (
    "ORCH_DYNAMIC_LOCAL",
    "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE",
    "ORCH_LOCAL_DELEGATION_DEGRADED",
    "ORCH_LOCAL_DELEGATION_MODE",
    "ORCH_LOCAL_DELEGATION_ROLES",
    "ORCH_LOCAL_DELEGATION_MAX_SIZE",
    "ORCH_LOCAL_DELEGATION_BLOCK",
    "ORCH_LOCAL_DELEGATION_CONFIGURED",
    "ORCH_LOCAL_MINI_TASK_ACTIVE",
    "ORCH_LOCAL_MINI_TASK_BLOCK",
    "ORCH_LOCAL_ON_ZERO_WRITE",
    "ORCH_LOCAL_ZERO_WRITE_RULE",
    "ORCH_DELEGATION_CAP_ACTIVE",
    "ORCH_LOCAL_RUNTIME_INSTRUCTIONS",
    "ORCH_SPAWN_LIMITS_BLOCK",
    "ORCH_SPAWN_LIMITS_CONFIGURED",
    "TASK_SIZE_S_MAX",
    "TASK_SIZE_M_MIN",
    "TASK_SIZE_M_MAX",
    "TASK_SIZE_L_MIN",
    "TASK_SIZE_L_MAX",
    "TASK_SIZE_XL_RANGE",
    "MAX_FILES_PER_DISPATCH",
    "MAX_FILES_PER_DISPATCH_SET",
    "LOCAL_MAX_FILES",
)


def _provider_entry(
    provider: str = _PROVIDER,
    *,
    local_markers: tuple = ("alpha-local-1", {"model": "alpha-local-2", "best_for": "offline"}),
) -> dict:
    return {
        provider: {
            "model-format": "{model}",
            "model-tiers": {
                "nano": f"{provider.lower()}-nano",
                "fast": f"{provider.lower()}-fast",
                "balanced": f"{provider.lower()}-balanced",
                "powerful": f"{provider.lower()}-powerful",
                "max": f"{provider.lower()}-max",
                "ultra": f"{provider.lower()}-ultra",
            },
            "free-models": [{"model": f"{provider.lower()}-free-1", "best_for": "Routine"}],
            "preferred-models": [f"{provider.lower()}-preferred-1"],
            "local-models": list(local_markers),
            "capabilities": ["model-overrides-flat"],
        }
    }


def _providers() -> dict:
    data = _provider_entry(_PROVIDER, local_markers=("alpha-local-1",))
    data.update(
        _provider_entry(_OTHER, local_markers=("beta-local-1",))
    )
    return data


def _config(orchestrator: dict | None = None, **extra) -> dict:
    config: dict = {
        "ai-providers": [_PROVIDER, _OTHER],
        "orchestrator": orchestrator or {},
    }
    config.update(extra)
    return config


def _flags(config: dict, provider: str = _PROVIDER, providers: dict | None = None) -> dict:
    return _model_routing_flags(
        config, provider, _providers() if providers is None else providers
    )


# ---------------------------------------------------------------------------
# Named red-before anchor tests
# ---------------------------------------------------------------------------


def test_task_6_render_flags():
    providers = _provider_entry()
    config = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer", "tester"],
                "max-task-size": "M",
                "on-zero-write": "escalate",
            },
            "provider-overrides": {_PROVIDER: {"local-workers": True}},
            "delegation": {"max-files-per-dispatch": 4, "local-max-files": 2},
        }
    )

    flags = _flags(config, _PROVIDER, providers)

    # Existing keys stay present and unchanged.
    assert flags["ORCH_MODEL_ROUTING_DECIDES"] == "true"
    assert flags["ORCH_MODEL_ROUTING_EFFECTIVE"] == "false"
    assert flags["ORCH_MODEL_ROUTING_DEGRADED"] == "true"
    assert flags["ORCH_MODEL_FIXED_SET"] == "false"
    assert flags["ORCH_DYNAMIC_TIERS"] == "true"
    assert flags["ORCH_DYNAMIC_FREE"] == "true"
    assert flags["ORCH_DYNAMIC_PREFERRED"] == "true"
    assert flags["ORCH_MODEL_FIXED"] == ""
    assert "- local: alpha-local-1; alpha-local-2 (offline)" in flags["ORCH_MODEL_POOL_BLOCK"]

    # Every documented new key with its exact value.
    assert {name: flags[name] for name in _NEW_BOOLEAN_FLAGS} == {
        "ORCH_DYNAMIC_LOCAL": "true",
        "ORCH_LOCAL_WORKERS": "true",
        "ORCH_LOCAL_DELEGATION_ACTIVE": "true",
        "ORCH_LOCAL_DELEGATION_DEGRADED": "true",
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS": "true",
        "ORCH_LOCAL_MINI_TASK_ACTIVE": "true",
        "ORCH_DELEGATION_CAP_ACTIVE": "true",
    }
    assert flags["ORCH_LOCAL_DELEGATION_MODE"] == "allowlist"
    assert flags["ORCH_LOCAL_DELEGATION_ROLES"] == "developer,tester"
    assert flags["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == "M"
    assert flags["ORCH_LOCAL_ON_ZERO_WRITE"] == "escalate"
    block = flags["ORCH_LOCAL_DELEGATION_BLOCK"]
    for token in (
        "allowlist",
        "developer,tester",
        "max-task-size=M",
        "allow-local-for-security",
    ):
        assert token in block, token

    mini = flags["ORCH_LOCAL_MINI_TASK_BLOCK"]
    assert isinstance(mini, str) and mini
    for token in (
        "genau ein Deliverable/Finding",
        "Dateipfad",
        "Zeile/Symbol",
        "Minimal-Fix",
        "erwartete Dateimenge",
        "gezielt lesen",
        "editieren",
        "py_compile/zielgerichteter Test",
        "Commit",
        "Report",
        "Chunking-Regel",
        "Minimum",
        "max-files-per-dispatch",
        "local-max-files",
        "resolve_delegation_limits",
        "§10",
    ):
        assert token in mini, token

    rule = flags["ORCH_LOCAL_ZERO_WRITE_RULE"]
    for token in (
        "escalate",
        "kein weiterer lokaler Retry",
        "main_chat",
        "nicht lokal",
        "nie Schleife",
    ):
        assert token in rule, token

    # Boolean gates are only the literal strings "true"/"false"; value keys
    # must never be boolean gates.
    for name in _NEW_BOOLEAN_FLAGS:
        assert flags[name] in ("true", "false"), name
        assert name not in _NEW_VALUE_FLAGS
    for name in _NEW_VALUE_FLAGS:
        assert isinstance(flags[name], str), name

    # D11 adds no `_model_routing_flags` key and no provider merge.
    assert "ORCH_SPAWN_LIMITS_CONFIGURED" not in flags
    assert "ORCH_SPAWN_LIMITS_BLOCK" not in flags

    # D9 block/escalate verified with a no-mini-task static config as well.
    static = _flags(
        _config(
            {
                "local-delegation": {
                    "mode": "off",
                    "max-task-size": "S",
                    "on-zero-write": "block",
                }
            }
        ),
        _PROVIDER,
        providers,
    )
    assert static["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert static["ORCH_LOCAL_MINI_TASK_BLOCK"] == ""
    assert static["ORCH_LOCAL_ZERO_WRITE_RULE"] == ""
    assert static["ORCH_LOCAL_ON_ZERO_WRITE"] == "block"
    assert static["ORCH_LOCAL_DELEGATION_MODE"] == "off"
    assert static["ORCH_LOCAL_DELEGATION_ROLES"] == ""
    assert static["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == ""
    assert static["ORCH_LOCAL_DELEGATION_BLOCK"] == ""
    assert static["ORCH_LOCAL_DELEGATION_ACTIVE"] == "false"
    assert static["ORCH_LOCAL_DELEGATION_DEGRADED"] == "false"
    assert static["ORCH_DYNAMIC_LOCAL"] == "false"
    assert static["ORCH_DELEGATION_CAP_ACTIVE"] == "false"


def test_task_6_runtime_instructions_registration():
    # D10 flag formula: default-ON, explicit false, provider override granular.
    default_flags = _flags(_config())
    assert default_flags["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"

    global_false = _flags(
        _config({"local-delegation": {"runtime-instructions": False}})
    )
    assert global_false["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"

    provider_false = _flags(
        _config(
            {
                "provider-overrides": {
                    _PROVIDER: {
                        "local-delegation": {"runtime-instructions": False}
                    }
                }
            }
        )
    )
    assert provider_false["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false"
    # Explicit provider false only affects that provider; the other provider
    # stays default-ON.
    assert (
        _flags(
            _config(
                {
                    "provider-overrides": {
                        _PROVIDER: {
                            "local-delegation": {"runtime-instructions": False}
                        }
                    }
                }
            ),
            _OTHER,
        )["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"]
        == "true"
    )

    # Global false applies to every provider unless the provider scope sets
    # the key explicitly (provider wins per key).
    global_false_config = _config(
        {
            "local-delegation": {"runtime-instructions": False},
            "provider-overrides": {
                _OTHER: {"local-delegation": {"runtime-instructions": True}}
            },
        }
    )
    assert (
        _flags(global_false_config, _PROVIDER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"]
        == "false"
    )
    assert (
        _flags(global_false_config, _OTHER)["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"]
        == "true"
    )

    # Present non-boolean is fail-closed false (resolver normalization).
    for raw in ("false", "true", 0, 1, None, [], {}):
        flags = _flags(
            _config({"local-delegation": {"runtime-instructions": raw}})
        )
        assert flags["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "false", repr(raw)

    # Registration contract: statically whitelisted, deliberately NOT
    # false-default / model-routing / delegation conditional.
    runtime_set = getattr(
        variables_mod, "_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS", None
    )
    assert runtime_set == frozenset({"ORCH_LOCAL_RUNTIME_INSTRUCTIONS"})
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" in runtime_set
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in _FALSE_DEFAULT_CONDITIONALS
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in _MODEL_ROUTING_CONDITIONAL_FLAGS
    delegation_flags = getattr(
        variables_mod, "_DELEGATION_CONDITIONAL_FLAGS", frozenset()
    )
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in delegation_flags

    # Missing flag resolves active (default ON) and is not stripped; explicit
    # "false" renders the else branch.
    template = "{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}default{{else}}disabled{{/if}}"
    assert strip_inactive_conditional_blocks(template, {}) == "default"
    assert (
        strip_inactive_conditional_blocks(
            template, {"ORCH_LOCAL_RUNTIME_INSTRUCTIONS": "false"}
        )
        == "disabled"
    )

    # D11 registration: false-default, in delegation set + false-defaults,
    # stripped when absent, true only when explicitly "true".
    assert (
        "ORCH_SPAWN_LIMITS_CONFIGURED" in delegation_flags
    ), "_DELEGATION_CONDITIONAL_FLAGS missing D11 gate"
    assert "ORCH_SPAWN_LIMITS_CONFIGURED" in _FALSE_DEFAULT_CONDITIONALS
    spawn_template = "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}note{{else}}base{{/if}}"
    assert strip_inactive_conditional_blocks(spawn_template, {}) == "base"
    assert (
        strip_inactive_conditional_blocks(
            spawn_template, {"ORCH_SPAWN_LIMITS_CONFIGURED": "true"}
        )
        == "note"
    )

    # Standalone: D10 exception "true", D11 false, D11 block neutral fallback.
    assert _CONDITIONAL_FALSE_FLAGS["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert _CONDITIONAL_FALSE_FLAGS["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    assert (
        _NEUTRAL_PROJECT_FALLBACKS["ORCH_SPAWN_LIMITS_BLOCK"]
        == "(not specified — ask the user)"
    )
    standalone_vars = _standalone_variables(_REPO_ROOT)
    assert standalone_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert standalone_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    assert (
        standalone_vars["ORCH_SPAWN_LIMITS_BLOCK"]
        == "(not specified — ask the user)"
    )
    assert (
        strip_inactive_conditional_blocks(template, standalone_vars) == "default"
    )
    assert (
        strip_inactive_conditional_blocks(spawn_template, standalone_vars)
        == "base"
    )

    # Base `_build_orch_variables` values (task-4/21) remain registered.
    base: dict = {}
    _build_orch_variables(
        base,
        [],
        {
            "project": {"prefix": "tp", "short": "Test", "name": "Test Project"},
            "roles": ["developer"],
        },
        _REPO_ROOT,
    )
    assert base["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert base["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    assert isinstance(base["ORCH_SPAWN_LIMITS_BLOCK"], str)
    assert base["ORCH_SPAWN_LIMITS_BLOCK"]

    # Every new builder placeholder incl. D10/D11 is registered in _BUILTIN_VARS.
    for name in _NEW_PLACEHOLDERS:
        assert name in placeholders_mod._BUILTIN_VARS, name


# ---------------------------------------------------------------------------
# Pool rendering (IC-5)
# ---------------------------------------------------------------------------


def test_task_6_pool_local_and_tail_drop():
    providers = _providers()
    provider_config = providers

    # Empty local source -> byte-identical historic pool.
    empty_local = {
        _PROVIDER: {
            "model-format": "{model}",
            "model-tiers": {"nano": "alpha-nano", "balanced": "alpha-balanced"},
            "free-models": [
                {"model": "alpha-free-1", "best_for": "Routine"},
                "alpha-free-2",
            ],
            "preferred-models": ["alpha-preferred-1"],
        }
    }
    expected = (
        "- tiers: nano → alpha-nano; balanced → alpha-balanced\n"
        "- free: alpha-free-1 (Routine); alpha-free-2\n"
        "- preferred: alpha-preferred-1"
    )
    assert _model_pool_block(_PROVIDER, empty_local, {}) == expected
    sources = _active_pool_sources(_PROVIDER, empty_local, {})
    assert list(sources.keys()) == ["tiers", "free", "preferred", "local"]
    assert sources["local"] == []

    # Active local source renders last, in configured order; adding local
    # leaves the other source lines byte-identical.
    with_local = dict(empty_local)
    with_local[_PROVIDER] = {
        **empty_local[_PROVIDER],
        "local-models": [
            "alpha-local-1",
            {"model": "alpha-local-2", "best_for": "offline"},
        ],
    }
    block = _model_pool_block(_PROVIDER, with_local, {})
    assert block == (
        expected + "\n- local: alpha-local-1; alpha-local-2 (offline)"
    )

    # ignore-local removes the local line (source stays empty).
    ignored = _model_pool_block(
        _PROVIDER, provider_config, {"orchestrator": {"ignore-local": True}}
    )
    assert "- local:" not in ignored
    assert (
        _active_pool_sources(
            _PROVIDER, provider_config, {"orchestrator": {"ignore-local": True}}
        )["local"]
        == []
    )

    # Explicit group ordering regardless of input order.
    ordered = _render_pool_entries(
        [("local", "l"), ("preferred", "p"), ("free", "f"), ("tiers", "t")],
        dropped=0,
    )
    assert ordered == "- tiers: t\n- free: f\n- preferred: p\n- local: l"

    # Tail-drop priority: local is dropped first under MODEL_POOL_LIMITS.
    many = {
        _PROVIDER: {
            "model-format": "{model}",
            "model-tiers": {},
            "free-models": [f"f-{i:02d}" for i in range(20)],
            "preferred-models": [f"p-{i:02d}" for i in range(5)],
            "local-models": [f"l-{i:02d}" for i in range(25)],
        }
    }
    pool = _model_pool_block(_PROVIDER, many, {})
    assert pool.endswith("… (10 weitere gekürzt)")
    assert pool.count("f-") == 20
    assert pool.count("p-") == 5
    assert pool.count("l-") == 15
    assert "- preferred:" in pool
    assert "- local:" in pool


# ---------------------------------------------------------------------------
# Flag formulas (D3/D8/D9/D10)
# ---------------------------------------------------------------------------


def test_task_6_dynamic_local_and_mini_task_gate():
    providers = _provider_entry()
    provider_config = providers

    # Inert policy: mode != off but model-routing is not orchestrator-decides.
    inert = _config(
        {
            "local-delegation": {
                "mode": "all-workers",
                "max-task-size": "M",
                "on-zero-write": "block",
            }
        }
    )
    flags = _flags(inert, _PROVIDER, provider_config)
    assert flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_ACTIVE"] == "true"
    assert flags["ORCH_LOCAL_DELEGATION_DEGRADED"] == "true"
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"
    assert flags["ORCH_LOCAL_DELEGATION_ROLES"] == "all"
    assert flags["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == ""
    assert "max-task-size=-" in flags["ORCH_LOCAL_DELEGATION_BLOCK"]

    # Eligible dynamic policy: decides + all-workers + active local source.
    dynamic = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "all-workers"},
        }
    )
    flags = _flags(dynamic, _PROVIDER, provider_config)
    assert flags["ORCH_DYNAMIC_LOCAL"] == "true"
    assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    assert flags["ORCH_LOCAL_DELEGATION_ROLES"] == "all"
    assert flags["ORCH_LOCAL_DELEGATION_MAX_SIZE"] == ""

    # allowlist non-empty permits dynamic local; empty does not.
    allow = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "allowlist", "allowed-roles": ["developer"]},
        }
    )
    assert _flags(allow, _PROVIDER, provider_config)["ORCH_DYNAMIC_LOCAL"] == "true"
    empty_allow = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "allowlist", "allowed-roles": []},
        }
    )
    empty_flags = _flags(empty_allow, _PROVIDER, provider_config)
    assert empty_flags["ORCH_DYNAMIC_LOCAL"] == "false"
    assert empty_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false"
    assert empty_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false"

    # Ignored local pool or empty local pool disables dynamic local.
    ignored = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {_PROVIDER: {"ignore-local": True}},
        }
    )
    assert _flags(ignored, _PROVIDER, provider_config)["ORCH_DYNAMIC_LOCAL"] == "false"
    no_local = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "all-workers"},
        }
    )
    assert (
        _flags(
            no_local,
            _PROVIDER,
            _provider_entry(_PROVIDER, local_markers=()),
        )["ORCH_DYNAMIC_LOCAL"]
        == "false"
    )

    # local-workers: effective provider-scope literal boolean true only.
    workers = _config(
        {"provider-overrides": {_PROVIDER: {"local-workers": True}}}
    )
    workers_flags = _flags(workers, _PROVIDER, provider_config)
    assert workers_flags["ORCH_LOCAL_WORKERS"] == "true"
    assert workers_flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
    assert workers_flags["ORCH_DELEGATION_CAP_ACTIVE"] == "true"
    assert workers_flags["ORCH_DYNAMIC_LOCAL"] == "false"

    # Global placement is not provider-effective; non-boolean ignored.
    global_workers = _config({"local-workers": True})
    assert _flags(global_workers, _PROVIDER, provider_config)["ORCH_LOCAL_WORKERS"] == "false"
    string_workers = _config(
        {"provider-overrides": {_PROVIDER: {"local-workers": "true"}}}
    )
    assert (
        _flags(string_workers, _PROVIDER, provider_config)["ORCH_LOCAL_WORKERS"]
        == "false"
    )

    # Degraded: mode != off AND runtime capability not effective; false when
    # capability supported + VERIFIED-RUNTIME.
    import scripts.lib.surface_view as surface_view

    monkeypatched = pytest.MonkeyPatch()
    try:
        monkeypatched.setattr(
            surface_view,
            "resolve_runtime_model_capability",
            lambda *args, **kwargs: {
                "supported": True,
                "verified_state": "VERIFIED-RUNTIME",
            },
        )
        capable = _flags(
            _config(
                {
                    "model-routing": "orchestrator-decides",
                    "local-delegation": {"mode": "all-workers"},
                }
            ),
            _PROVIDER,
            provider_config,
        )
        assert capable["ORCH_LOCAL_DELEGATION_ACTIVE"] == "true"
        assert capable["ORCH_LOCAL_DELEGATION_DEGRADED"] == "false"
        assert capable["ORCH_MODEL_ROUTING_EFFECTIVE"] == "true"
    finally:
        monkeypatched.undo()


def test_task_6_static_local_assignment_and_cap_formula():
    has_static = getattr(variables_mod, "_has_static_local_assignment", None)
    assert callable(has_static), "_has_static_local_assignment missing"

    providers = _provider_entry()
    provider_config = providers

    # Worker-only static local paths.
    for project in (
        {"model-override-all": {_PROVIDER: "local"}},
        {"model-overrides": {_PROVIDER: {"developer": "local"}}},
        {"model-overrides": {"developer": "local"}},
        {"tier-overrides": {"developer": "local"}},
    ):
        assert has_static(_PROVIDER, provider_config, project) is True, project
        flags = _flags(project, _PROVIDER, provider_config)
        assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
        assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "true"

    # role-defaults.<role>.model local path (monkeypatched framework defaults).
    import scripts.lib.role_config as role_config

    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(
            role_config,
            "load_roles_config",
            lambda *_args, **_kwargs: {
                "roles": {"developer": {"model": "local"}}
            },
        )
        assert has_static(_PROVIDER, provider_config, {}) is True
    finally:
        mp.undo()

    # Orchestrator pin and orchestrator role overrides are NOT worker paths.
    for project in (
        {"orchestrator": {"provider-overrides": {_PROVIDER: {"model": "local"}}}},
        {"model-overrides": {_PROVIDER: {"orchestrator": "local"}}},
        {"tier-overrides": {"orchestrator": "local"}},
        {"model-overrides": {_PROVIDER: {"developer": "alpha-balanced"}}},
        {"model-overrides": {_PROVIDER: {"developer": "local-worker-x"}}},
    ):
        assert has_static(_PROVIDER, provider_config, project) is False, project
        flags = _flags(project, _PROVIDER, provider_config)
        assert flags["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "false", project
        assert flags["ORCH_DELEGATION_CAP_ACTIVE"] == "false", project

    # Defensive: malformed configs never raise.
    for bad in (None, [], "x", 1):
        assert has_static(_PROVIDER, provider_config, bad) in (True, False)

    # Cap active formula: max-files-per-dispatch not None OR mini-task true.
    cap_only = _config({"delegation": {"max-files-per-dispatch": 3}})
    assert (
        _flags(cap_only, _PROVIDER, provider_config)["ORCH_DELEGATION_CAP_ACTIVE"]
        == "true"
    )
    assert (
        _flags(cap_only, _PROVIDER, provider_config)["ORCH_LOCAL_MINI_TASK_ACTIVE"]
        == "false"
    )
    # Inert policy alone does not activate cap; mini-task does.
    inert = _config({"local-delegation": {"mode": "all-workers"}})
    assert (
        _flags(inert, _PROVIDER, provider_config)["ORCH_DELEGATION_CAP_ACTIVE"]
        == "false"
    )

    # Chunking/mini-task cap minimum: the block carries the min formula and
    # source, no hardcoded/duplicated numeric cap claim.
    mini_config = _config(
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "all-workers"},
            "delegation": {"max-files-per-dispatch": 4, "local-max-files": 2},
        }
    )
    block = _flags(mini_config, _PROVIDER, provider_config)["ORCH_LOCAL_MINI_TASK_BLOCK"]
    assert "Minimum" in block
    assert "max-files-per-dispatch" in block
    assert "local-max-files" in block
    assert "resolve_delegation_limits" in block
    assert "max. 2" not in block
    assert "max. 4" not in block

    # Zero-write rule content follows effective on-zero-write (block/escalate).
    block_flags = _flags(
        _config(
            {
                "provider-overrides": {
                    _PROVIDER: {"local-workers": True}
                },
                "local-delegation": {"on-zero-write": "block"},
            }
        ),
        _PROVIDER,
        provider_config,
    )
    assert block_flags["ORCH_LOCAL_ON_ZERO_WRITE"] == "block"
    rule = block_flags["ORCH_LOCAL_ZERO_WRITE_RULE"]
    assert "block" in rule
    assert "kein weiterer lokaler Retry" in rule
    assert "main_chat" in rule
    assert "nie Schleife" in rule

    escalate_flags = _flags(
        _config(
            {
                "provider-overrides": {
                    _PROVIDER: {
                        "local-workers": True,
                        "local-delegation": {"on-zero-write": "escalate"},
                    }
                }
            }
        ),
        _PROVIDER,
        provider_config,
    )
    assert escalate_flags["ORCH_LOCAL_ON_ZERO_WRITE"] == "escalate"
    escal_rule = escalate_flags["ORCH_LOCAL_ZERO_WRITE_RULE"]
    for token in (
        "escalate",
        "höchstens ein Dispatch",
        "nicht lokal",
        "main_chat",
        "nie Schleife",
    ):
        assert token in escal_rule, token


# ---------------------------------------------------------------------------
# Conditional registration, strip/orphan and standalone placeholders
# ---------------------------------------------------------------------------


def test_task_6_conditionals_and_strip():
    delegation_flags = getattr(
        variables_mod, "_DELEGATION_CONDITIONAL_FLAGS", frozenset()
    )
    assert delegation_flags == frozenset({
        "ORCH_DELEGATION_CAP_ACTIVE",
        "MAX_FILES_PER_DISPATCH_SET",
        "ORCH_LOCAL_DELEGATION_CONFIGURED",
        "ORCH_LOCAL_MINI_TASK_ACTIVE",
        "ORCH_SPAWN_LIMITS_CONFIGURED",
    })
    assert _MODEL_ROUTING_CONDITIONAL_FLAGS >= frozenset({
        "ORCH_DYNAMIC_LOCAL",
        "ORCH_LOCAL_WORKERS",
        "ORCH_LOCAL_DELEGATION_ACTIVE",
        "ORCH_LOCAL_DELEGATION_DEGRADED",
    })
    for name in _FALSE_DEFAULT_NEW_GATES:
        assert name in _FALSE_DEFAULT_CONDITIONALS, name

    assert _FALSE_DEFAULT_CONDITIONALS >= delegation_flags | {
        "ORCH_DYNAMIC_LOCAL",
        "ORCH_LOCAL_WORKERS",
        "ORCH_LOCAL_DELEGATION_ACTIVE",
        "ORCH_LOCAL_DELEGATION_DEGRADED",
    }
    # D10 default-ON gate stays out of every false-default set.
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in _FALSE_DEFAULT_CONDITIONALS
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in delegation_flags
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in _MODEL_ROUTING_CONDITIONAL_FLAGS

    # Value keys are never registered as boolean conditionals.
    for name in _NEW_VALUE_FLAGS:
        assert name not in _FALSE_DEFAULT_CONDITIONALS, name
        assert name not in delegation_flags, name
        assert name not in _MODEL_ROUTING_CONDITIONAL_FLAGS, name

    # Absent false-default gates strip both simple and if/else templates
    # without orphan markers.
    for name in _FALSE_DEFAULT_NEW_GATES:
        simple = f"x{{{{#if {name}}}}}hidden{{{{/if}}}}y"
        assert strip_inactive_conditional_blocks(simple, {}) == "xy", name
        assert strip_inactive_conditional_blocks(simple, {name: "true"}) == "xhiddeny", name
        branch = f"{{{{#if {name}}}}}new{{{{else}}}}old{{{{/if}}}}"
        assert strip_inactive_conditional_blocks(branch, {}) == "old", name
        assert strip_inactive_conditional_blocks(branch, {name: "true"}) == "new", name

    # D10 absent flag resolves active (default ON), not stripped, no orphans.
    template = "{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}default{{else}}disabled{{/if}}"
    rendered = strip_inactive_conditional_blocks(template, {})
    assert rendered == "default"
    assert "{{" not in rendered
    assert (
        strip_inactive_conditional_blocks(
            template, {"ORCH_LOCAL_RUNTIME_INSTRUCTIONS": "false"}
        )
        == "disabled"
    )

    # Combined template: every new gate absent -> no orphan markers remain and
    # only the default-ON D10 branch survives.
    combined = "\n".join([
        "{{#if ORCH_DYNAMIC_LOCAL}}dyn{{/if}}",
        "{{#if ORCH_LOCAL_WORKERS}}workers{{/if}}",
        "{{#if ORCH_LOCAL_DELEGATION_ACTIVE}}active{{/if}}",
        "{{#if ORCH_LOCAL_DELEGATION_DEGRADED}}degraded{{/if}}",
        "{{#if ORCH_LOCAL_MINI_TASK_ACTIVE}}mini{{/if}}",
        "{{#if ORCH_DELEGATION_CAP_ACTIVE}}cap{{/if}}",
        "{{#if ORCH_LOCAL_DELEGATION_CONFIGURED}}configured{{/if}}",
        "{{#if MAX_FILES_PER_DISPATCH_SET}}cap-set{{/if}}",
        "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}spawn{{/if}}",
        "{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}on{{else}}off{{/if}}",
    ])
    result = strip_inactive_conditional_blocks(combined, {})
    assert result.splitlines() == ["on"]
    for marker in ("{{#if", "{{/if}}", "{{else}}", "{{#unless"):
        assert marker not in result


def test_task_6_standalone_placeholders():
    standalone_vars = _standalone_variables(_REPO_ROOT)
    for name in _FALSE_DEFAULT_NEW_GATES:
        assert standalone_vars.get(name) == "false", name
    assert standalone_vars.get("ORCH_LOCAL_RUNTIME_INSTRUCTIONS") == "true"
    assert (
        standalone_vars.get("ORCH_SPAWN_LIMITS_BLOCK")
        == "(not specified — ask the user)"
    )

    # All new placeholders resolve to concrete defaults in standalone mode.
    template = "\n".join(f"{{{{{name}}}}}" for name in _NEW_PLACEHOLDERS)
    rendered = strip_inactive_conditional_blocks(template, standalone_vars)
    from scripts.lib.variables import substitute

    rendered = substitute(rendered, standalone_vars, "render-test", None)
    assert "{{" not in rendered
    assert "not available outside" not in rendered
    assert "[ORCH_" not in rendered

    # Standalone renders the default-ON D10 branch and strips D11 gate.
    d10 = "{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}default{{else}}disabled{{/if}}"
    d11 = "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}note{{/if}}"
    assert strip_inactive_conditional_blocks(d10, standalone_vars) == "default"
    assert strip_inactive_conditional_blocks(d11, standalone_vars) == ""
