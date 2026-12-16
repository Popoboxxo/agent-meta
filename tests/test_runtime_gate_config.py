"""Runtime-gate tier resolver + rendering-bundle contract.

Covers the Phase-0 resolver seam (SPEC-OPENCODE-RUNTIME-GATE-2026-09-13,
IC-01/IC-03):

- AC-01: every registered provider declares an explicit tier (the
  parametrized provider sweep lives in ``test_provider_agnostic_dispatch.py``).
- AC-02: the declared tier agrees with the machine flags in
  ``config/ai-providers.yaml`` (hook iff hooks supported; plugin iff plugin
  supported and not hook-supported).
- AC-03: resolver semantics + fail-safe (never raises, never silently
  stronger than ``advisory``).
- AC-22: the plugin tier is unreachable without verified plugin flags.
- IC-03/IC-04: ``runtime_gate_vars`` produces the five string keys the
  rules/context renderers consume, with an ``enforce`` plugin mode default
  (P6 green 2026-12-16; ``observe`` remains an explicit enum value).

Run: python -m pytest tests/test_runtime_gate_config.py -v
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.providers import (  # noqa: E402
    SUPPORTED_PLUGIN_PROTOCOLS,
    provider_hooks_supported,
    provider_runtime_gate_supported,
    provider_runtime_gate_tier,
    runtime_gate_vars,
    shared_runtime_gate_vars,
)
from lib.runtime_gate import RUNTIME_GATE_TIER_RANK, RUNTIME_GATE_TIERS  # noqa: E402


def _ai_providers() -> dict:
    data = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return data.get("providers") or {}


def _capabilities() -> dict:
    data = yaml.safe_load(
        (_REPO_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8")
    )
    return data.get("capabilities") or {}


def _registered_providers() -> list:
    return sorted(_ai_providers().keys())


def test_runtime_gate_tiers_vocabulary_is_canonical():
    """The canonical vocabulary is the single contract consumers import."""
    assert RUNTIME_GATE_TIERS == ("hook", "plugin", "permission", "advisory")


def test_runtime_gate_tier_rank_covers_every_canonical_tier():
    """CR-03: ``RUNTIME_GATE_TIER_RANK`` keys must match ``RUNTIME_GATE_TIERS``.

    ``weakest_runtime_gate_tier`` ignores any tier missing from the rank map,
    so a future vocabulary entry without a matching rank would silently resolve
    to ``advisory`` (fail-open). The keys must therefore equal the canonical
    vocabulary, and the values must be a dense weak→strong ordering.
    """
    assert set(RUNTIME_GATE_TIER_RANK) == set(RUNTIME_GATE_TIERS), (
        "every RUNTIME_GATE_TIERS entry needs a RUNTIME_GATE_TIER_RANK entry, "
        "otherwise it silently degrades to 'advisory'"
    )
    assert sorted(RUNTIME_GATE_TIER_RANK.values()) == list(
        range(len(RUNTIME_GATE_TIERS))
    ), "RUNTIME_GATE_TIER_RANK must be a dense strict ordering"


@pytest.mark.parametrize("provider", _registered_providers())
def test_declared_tier_matches_machine_flags(provider):
    """AC-02: the declared ``runtime_gate`` must agree with the machine flags.

    ``hook`` iff ``provider_hooks_supported(pc)``; ``plugin`` iff
    ``provider_runtime_gate_supported(pc)`` **and not**
    ``provider_hooks_supported(pc)`` (hook precedence wins, F-06); every other
    provider is ``permission`` or ``advisory``. The resolved tier must equal
    the declaration for the live registry.
    """
    pc = _ai_providers().get(provider, {})
    declared = _capabilities().get(provider, {}).get("runtime_gate")

    hooks = provider_hooks_supported(pc)
    plugin = provider_runtime_gate_supported(pc)

    assert (declared == "hook") == hooks, (
        f"Provider '{provider}': runtime_gate={declared!r} but "
        f"provider_hooks_supported={hooks} — the declaration must match the flags"
    )
    assert (declared == "plugin") == (plugin and not hooks), (
        f"Provider '{provider}': runtime_gate={declared!r} but "
        f"provider_runtime_gate_supported={plugin}, hooks={hooks} — hook "
        "precedence wins, so plugin requires plugin support and no hook support"
    )
    if declared not in ("hook", "plugin"):
        assert declared in ("permission", "advisory"), (
            f"Provider '{provider}': runtime_gate={declared!r} must be one of "
            f"{RUNTIME_GATE_TIERS}"
        )

    assert provider_runtime_gate_tier(pc, _capabilities().get(provider, {})) == declared, (
        f"Provider '{provider}': resolver tier disagrees with the declared "
        f"contract {declared!r}"
    )


def test_resolver_precedence():
    """AC-03: first match wins — hook > plugin > permission > advisory."""
    hook_pc = {"has_hooks": True, "hook_protocol": "claude-code-json"}
    plugin_pc = {"has_plugins": True, "plugin_protocol": "opencode-plugin-js"}

    assert provider_runtime_gate_tier(hook_pc) == "hook"
    assert provider_runtime_gate_tier(plugin_pc) == "plugin"
    assert provider_runtime_gate_tier({}, {"runtime_gate": "permission"}) == "permission"
    assert provider_runtime_gate_tier({}, {"runtime_gate": "advisory"}) == "advisory"
    assert provider_runtime_gate_tier({}) == "advisory"

    # hook precedence wins when a provider supports both mechanisms.
    both = dict(hook_pc, has_plugins=True, plugin_protocol="opencode-plugin-js")
    assert provider_runtime_gate_tier(both) == "hook"

    # plugin precedence wins over a declared `permission` capability.
    assert (
        provider_runtime_gate_tier(plugin_pc, {"runtime_gate": "permission"})
        == "plugin"
    )


@pytest.mark.parametrize(
    "pc, capabilities",
    [
        (None, None),
        (None, {}),
        ({}, None),
        ({}, {}),
        ([], []),
        ("Claude", None),
        ({}, {"runtime_gate": None}),
        ({"has_hooks": "yes"}, None),
    ],
)
def test_resolver_failsafe_never_raises(pc, capabilities):
    """AC-03: non-mapping/None inputs resolve to ``advisory``, never raise.

    Notably ``provider_runtime_gate_tier(None)`` and ``({}, None)`` are the
    spec's pinned fail-safe cases.
    """
    tier = provider_runtime_gate_tier(pc, capabilities)
    assert tier == "advisory", f"fail-safe must be advisory, got {tier!r}"
    assert tier in RUNTIME_GATE_TIERS


def test_resolver_ignores_non_permission_declarations_without_flags():
    """AC-03/AC-22: only a ``permission`` declaration is read beyond the flags.

    A provider that declares ``hook``/``plugin``/an unknown value without the
    matching machine flags must not be upgraded at runtime.
    """
    assert provider_runtime_gate_tier({}, {"runtime_gate": "hook"}) == "advisory"
    assert provider_runtime_gate_tier({}, {"runtime_gate": "plugin"}) == "advisory"
    assert provider_runtime_gate_tier({}, {"runtime_gate": "bogus"}) == "advisory"


def test_plugin_tier_unreachable_without_has_plugins():
    """AC-22: no ``has_plugins`` (or an unverified protocol) means no plugin tier.

    A declared ``runtime_gate: plugin`` alone can never produce the plugin tier
    — a stronger tier is only reachable through verified machine flags.
    """
    assert provider_runtime_gate_supported({}) is False
    assert provider_runtime_gate_supported({"has_plugins": True}) is False
    assert (
        provider_runtime_gate_supported(
            {"has_plugins": True, "plugin_protocol": "unknown-plugin-js"}
        )
        is False
    )
    assert (
        provider_runtime_gate_supported(
            {"has_plugins": True, "plugin_protocol": "opencode-plugin-js"}
        )
        is True
    )
    assert "opencode-plugin-js" in SUPPORTED_PLUGIN_PROTOCOLS
    assert provider_runtime_gate_tier({"has_plugins": False}) == "advisory"
    # has_plugins true but no verified protocol -> still not plugin.
    assert provider_runtime_gate_tier({"has_plugins": True}) == "advisory"


def test_runtime_gate_vars_bundle_is_strings():
    """IC-03/IC-04: the five keys are strings and truth-consistent per tier."""
    keys = {
        "ENFORCEMENT_TIER",
        "GATE_ENFORCED",
        "GATE_PARTIAL",
        "GATE_ADVISORY",
        "RUNTIME_GATE_PLUGIN_MODE",
    }

    hook_vars = runtime_gate_vars(
        {"has_hooks": True, "hook_protocol": "claude-code-json"}, {}, {}
    )
    assert set(hook_vars) == keys
    assert all(isinstance(v, str) for v in hook_vars.values())
    assert hook_vars["ENFORCEMENT_TIER"] == "hook"
    assert hook_vars["GATE_ENFORCED"] == "true"
    assert hook_vars["GATE_PARTIAL"] == "false"
    assert hook_vars["GATE_ADVISORY"] == "false"

    partial_vars = runtime_gate_vars({}, {"runtime_gate": "permission"}, {})
    assert all(isinstance(v, str) for v in partial_vars.values())
    assert partial_vars["ENFORCEMENT_TIER"] == "permission"
    assert partial_vars["GATE_ENFORCED"] == "false"
    assert partial_vars["GATE_PARTIAL"] == "true"
    assert partial_vars["GATE_ADVISORY"] == "false"

    advisory_vars = runtime_gate_vars({}, {}, {})
    assert all(isinstance(v, str) for v in advisory_vars.values())
    assert advisory_vars["ENFORCEMENT_TIER"] == "advisory"
    assert advisory_vars["GATE_ENFORCED"] == "false"
    assert advisory_vars["GATE_PARTIAL"] == "false"
    assert advisory_vars["GATE_ADVISORY"] == "true"

    # Plugin tier counts as enforced (Phase 1; unreachable without flags).
    plugin_vars = runtime_gate_vars(
        {"has_plugins": True, "plugin_protocol": "opencode-plugin-js"}, {}, {}
    )
    assert plugin_vars["ENFORCEMENT_TIER"] == "plugin"
    assert plugin_vars["GATE_ENFORCED"] == "true"


def test_runtime_gate_vars_plugin_mode_failsafe():
    """AC-24 (resolver side): ``plugin-mode`` is enum-validated, default enforce.

    The schema key itself is covered by the Task-5 schema tests; here the
    rendering bundle must never emit an out-of-enum mode. Since P6 is green
    (#1256, 2026-12-16) the default is ``enforce``; ``observe`` stays a valid
    explicit value.
    """
    assert (
        runtime_gate_vars({}, {}, {"runtime-gate": {"plugin-mode": "enforce"}})[
            "RUNTIME_GATE_PLUGIN_MODE"
        ]
        == "enforce"
    )
    assert (
        runtime_gate_vars({}, {}, {"runtime-gate": {"plugin-mode": "observe"}})[
            "RUNTIME_GATE_PLUGIN_MODE"
        ]
        == "observe"
    )
    assert (
        runtime_gate_vars({}, {}, {"runtime-gate": {}})["RUNTIME_GATE_PLUGIN_MODE"]
        == "enforce"
    )
    assert runtime_gate_vars({}, {}, {})["RUNTIME_GATE_PLUGIN_MODE"] == "enforce"
    assert (
        runtime_gate_vars({}, {}, {"runtime-gate": {"plugin-mode": "bogus"}})[
            "RUNTIME_GATE_PLUGIN_MODE"
        ]
        == "enforce"
    )
    assert (
        runtime_gate_vars({}, {}, {"runtime-gate": "not-a-mapping"})[
            "RUNTIME_GATE_PLUGIN_MODE"
        ]
        == "enforce"
    )
    assert runtime_gate_vars({}, {}, None)["RUNTIME_GATE_PLUGIN_MODE"] == "enforce"


# --- IC-1428-2: bundle kwargs (tier=, declared_by_user=) ------------------

_HOOK_PC = {"has_hooks": True, "hook_protocol": "claude-code-json"}
_PLUGIN_PC = {"has_plugins": True, "plugin_protocol": "opencode-plugin-js"}


@pytest.mark.parametrize(
    "pc, capabilities, expected_tier, expected_flags",
    [
        (_HOOK_PC, {}, "hook", ("true", "false", "false")),
        (_PLUGIN_PC, {}, "plugin", ("true", "false", "false")),
        ({}, {"runtime_gate": "permission"}, "permission", ("false", "true", "false")),
        ({}, {}, "advisory", ("false", "false", "true")),
    ],
)
def test_runtime_gate_vars_without_tier_matches_historical_bundle(
    pc, capabilities, expected_tier, expected_flags
):
    """AC-1428.4: without ``tier`` the bundle is dict-identical to the historic one.

    The pre-kwarg body was ``_runtime_gate_bundle(provider_runtime_gate_tier(...),
    config)``; every tier must still produce exactly that five-key mapping.
    """
    enforced, partial, advisory = expected_flags
    expected = {
        "ENFORCEMENT_TIER": expected_tier,
        "GATE_ENFORCED": enforced,
        "GATE_PARTIAL": partial,
        "GATE_ADVISORY": advisory,
        "RUNTIME_GATE_PLUGIN_MODE": "enforce",
    }
    assert runtime_gate_vars(pc, capabilities, {}) == expected
    assert set(runtime_gate_vars(pc, capabilities, {})) == set(expected)


def test_runtime_gate_vars_bundles_explicit_tier():
    """IC-1428-2: an explicit ``tier`` overrides the machine-flag resolution."""
    bundle = runtime_gate_vars(_HOOK_PC, {}, {}, tier="advisory")
    assert bundle["ENFORCEMENT_TIER"] == "advisory"
    assert bundle["GATE_ADVISORY"] == "true"
    assert bundle["GATE_ENFORCED"] == "false"
    assert bundle["GATE_PARTIAL"] == "false"
    # Without the kwarg the hook flags stay authoritative.
    assert runtime_gate_vars(_HOOK_PC, {}, {})["ENFORCEMENT_TIER"] == "hook"


def _shared_hook_registry():
    provider_config = {
        "A": {"has_hooks": True, "hook_protocol": "claude-code-json"},
        "B": {"has_hooks": True, "hook_protocol": "claude-code-json"},
    }
    capabilities = {"A": {"runtime_gate": "hook"}, "B": {"runtime_gate": "hook"}}
    return provider_config, capabilities


def test_shared_runtime_gate_vars_caps_declared_advisory():
    """IC-1428-2: a surface's ``advisory`` declaration caps the folded tier."""
    provider_config, capabilities = _shared_hook_registry()
    bundle = shared_runtime_gate_vars(
        ["A", "B"],
        provider_config,
        capabilities,
        {},
        declared_by_user={"B": "advisory"},
    )
    assert bundle["ENFORCEMENT_TIER"] == "advisory"
    assert bundle["GATE_ADVISORY"] == "true"
    assert bundle["GATE_ENFORCED"] == "false"


def test_shared_runtime_gate_vars_default_fold_unchanged():
    """AC-1428.4: without ``declared_by_user`` the fold is the historic flag fold."""
    provider_config, capabilities = _shared_hook_registry()
    expected = shared_runtime_gate_vars(["A", "B"], provider_config, capabilities, {})
    assert expected == shared_runtime_gate_vars(
        ["A", "B"], provider_config, capabilities, {}
    )
    assert shared_runtime_gate_vars(
        ["A", "B"], provider_config, capabilities, {}, declared_by_user={}
    ) == expected
    assert expected["ENFORCEMENT_TIER"] == "hook"

    partial_config = {
        "A": {"has_hooks": False},
        "B": {"has_hooks": True, "hook_protocol": "claude-code-json"},
    }
    partial_caps = {
        "A": {"runtime_gate": "permission"},
        "B": {"runtime_gate": "hook"},
    }
    assert shared_runtime_gate_vars(
        ["A", "B"], partial_config, partial_caps, {}
    ) == shared_runtime_gate_vars(
        ["A", "B"], partial_config, partial_caps, {}, declared_by_user=None
    )


def test_shared_runtime_gate_vars_ignores_non_mapping_declared_by_user():
    """IC-1428-2: a non-mapping ``declared_by_user`` degrades to no cap, no raise."""
    provider_config, capabilities = _shared_hook_registry()
    baseline = shared_runtime_gate_vars(["A", "B"], provider_config, capabilities, {})

    assert (
        shared_runtime_gate_vars(
            ["A", "B"], provider_config, capabilities, {}, declared_by_user=["B"]
        )
        == baseline
    )
    # A declaration for a provider that is not a sharer caps nothing.
    assert (
        shared_runtime_gate_vars(
            ["A", "B"],
            provider_config,
            capabilities,
            {},
            declared_by_user={"Z": "advisory"},
        )
        == baseline
    )
    # Non-advisory declarations never strengthen or weaken the fold either.
    assert (
        shared_runtime_gate_vars(
            ["A", "B"],
            provider_config,
            capabilities,
            {},
            declared_by_user={"A": "permission"},
        )
        == baseline
    )


# --- IC-1428-3: seam guard (all render/decision seams resolve the surface) ---

_LIB_DIR = _REPO_ROOT / "scripts" / "lib"

# The call shape every helper seam must contain. A regex so a wrapped call
# still matches; the module-level import (no paren) cannot satisfy it.
_EFFECTIVE_CALL_PATTERN = re.compile(
    r"effective_runtime_gate_tier\(\s*provider,\s*config,\s*provider_config"
)


def _call_arguments(text: str, callee: str) -> list[str]:
    """Return the raw argument text of every ``callee(...)`` call.

    Balanced-paren scan, so a wrapped call is captured as one unit and
    ``callee`` is matched as a call (``callee(``) rather than as a bare name.
    """
    arguments = []
    needle = callee + "("
    cursor = 0
    while True:
        start = text.find(needle, cursor)
        if start == -1:
            return arguments
        depth = 0
        for position in range(start + len(needle) - 1, len(text)):
            char = text[position]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    arguments.append(text[start + len(needle):position])
                    cursor = position + 1
                    break
        else:  # unbalanced source — no complete call to record
            return arguments


# AC-1428.9: the only files allowed to call the machine-flag resolver
# ``provider_runtime_gate_tier`` directly. Every other seam must go through
# ``effective_runtime_gate_tier`` (or the ``declared_by_user`` fold).
_DIRECT_TIER_CALL_ALLOWLIST = {
    "providers.py",
    "consistency/runtime_gate_status.py",
    "isolation.py",
    "consistency/topology.py",
    "sync_pipeline.py",
    "cli_commands.py",
}


def test_gate_seams_call_effective_tier_helper():
    """AC-1428.9: every seam *calls* the effective-tier resolution.

    Asserting the bare symbol would be satisfied by the module-level import
    alone, so this pins the call sites themselves: the two ``sync_pipeline``
    bundles (Stage 4 + Stage 6), the test-repo mirror, the strict-mode decision
    and the shared-context ``declared_by_user`` fold. A seam that keeps reading
    the provider-wide flag tier silently ignores
    ``provider-options.<P>.surface-profile`` — the advisory cap would only exist
    in the helper, never in the rendered output or the strict decision.
    """
    sync_pipeline = (_LIB_DIR / "sync_pipeline.py").read_text(encoding="utf-8")
    sync_calls = _EFFECTIVE_CALL_PATTERN.findall(sync_pipeline)
    assert len(sync_calls) == 2, (
        "sync_pipeline.py must resolve the effective tier twice (Stage 4 + "
        f"Stage 6), got {len(sync_calls)} — the module-level import alone does "
        "not satisfy this guard"
    )

    cli_commands = (_LIB_DIR / "cli_commands.py").read_text(encoding="utf-8")
    cli_calls = _EFFECTIVE_CALL_PATTERN.findall(cli_commands)
    assert len(cli_calls) == 1, (
        "cli_commands.py must resolve the effective tier once for the test-repo "
        f"mirror, got {len(cli_calls)}"
    )

    strict = (_LIB_DIR / "consistency" / "orchestrator_strict.py").read_text(
        encoding="utf-8"
    )
    assert re.search(
        r"tier\s*=\s*providers_lib\.effective_runtime_gate_tier\(\s*provider,",
        strict,
    ), (
        "orchestrator_strict.py: the tier used for the severity decision must "
        "come from providers_lib.effective_runtime_gate_tier(provider, ...)"
    )
    assert strict.count("effective_runtime_gate_tier(") == 1, (
        "orchestrator_strict.py must call the effective-tier helper exactly "
        f"once, got {strict.count('effective_runtime_gate_tier(')}"
    )
    assert "provider_runtime_gate_tier(" not in strict, (
        "orchestrator_strict.py must decide on the effective tier, not the "
        "provider-wide machine flags — it would render a strict-mode ERROR for "
        "a surface that declares advisory (or miss one that declares hook)"
    )

    context = (_LIB_DIR / "context.py").read_text(encoding="utf-8")
    shared_calls = _call_arguments(context, "shared_runtime_gate_vars")
    assert len(shared_calls) == 1, (
        "context.py must fold the shared-context gate tier exactly once, got "
        f"{len(shared_calls)} call(s)"
    )
    assert "declared_by_user=" in shared_calls[0], (
        "context.py: the shared-context fold must receive "
        "declared_by_user=<surface declarations> so an advisory sharer caps "
        f"the fold, got args {shared_calls[0]!r}"
    )


def test_provider_tier_direct_call_allowlist():
    """AC-1428.9: direct flag-tier calls stay on the allowlisted permission seams.

    The permission-branch call sites (``sync_pipeline.py:1766``,
    ``cli_commands.py:351``) drive the Spec-A writer and must not be replaced;
    every *other* direct call would bypass the surface resolution. The set of
    files containing a direct call must therefore be a subset of the allowlist,
    and the two permission seams must keep the ``== "permission"`` condition.
    """
    callers = set()
    for path in sorted(_LIB_DIR.rglob("*.py")):
        relative = path.relative_to(_LIB_DIR).as_posix()
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if "provider_runtime_gate_tier(" not in line:
                continue
            callers.add(relative)
            if relative in ("sync_pipeline.py", "cli_commands.py"):
                assert '== "permission"' in line, (
                    f"{relative}:{lineno}: the only allowlisted direct call is the "
                    f"permission branch, got {line.strip()!r}"
                )

    unexpected = callers - _DIRECT_TIER_CALL_ALLOWLIST
    assert not unexpected, (
        "direct provider_runtime_gate_tier calls outside the allowlist: "
        f"{sorted(unexpected)} — use effective_runtime_gate_tier instead"
    )
