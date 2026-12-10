"""Consistency check for the orchestrator model routing (IC-9, AC-11).

WARNING/INFO only. Every IC-5 ERROR code stays owned by the load-time
validation (``config._validate_model_routing``); the consistency channel never
repeats one, so the user never sees the same error twice. Severity is never
``ERROR`` here.

Provider-scoped and provider-agnostic: the provider set is the project's active
providers plus every ``orchestrator.provider-overrides`` key, and every decision
reads config/capability data -- no provider name is branched on. The check is
pure config reads (no ``jsonschema``), so it runs in every installation.

Check IDs (spec IC-9)::

    model-routing.degraded            decides without an effective runtime capability
    model-routing.inert               cross-scope decides x main-chat
    model-routing.ignore-static       ignore flag while model-routing is static
    model-routing.ignore-dead         ignore flag while the source is non-empty
    model-routing.security-free-optin opt-in active and a free-only pool
    model-collector.inherit-shadow    inherit active while collectors are configured
    model-collector.free-priced       "free" entry priced > 0 in the pricing overlay
    orchestrator-model.literal-shadow pin set, provider-wide model-literal wins
    model-routing.prompt-budget       pool block over the IC-6 budget
    model-routing.summary            INFO line per provider
"""

from __future__ import annotations

from pathlib import Path

from ..io import load_yaml_file
from ..providers import load_provider_capabilities, resolve_providers
from ..roles import (
    ORCHESTRATOR_ROLE,
    _active_preset_data,
    _preset_defines_tiers,
    _security_critical_roles,
    has_routing_effective_tiers,
    resolve_model_collectors,
    resolve_routing_scope,
)
from ..surface_view import resolve_runtime_model_capability
from ..variables import (
    _active_pool_sources,
    _model_pool_limits,
    _render_pool_entries,
    _resolve_orch_mode,
)
from .report import Finding, Severity

#: Finding location for project-level routing statements.
_PROJECT_CONFIG = ".meta-config/project.yaml"

CHECK_DEGRADED = "model-routing.degraded"
CHECK_INERT = "model-routing.inert"
CHECK_IGNORE_STATIC = "model-routing.ignore-static"
CHECK_IGNORE_DEAD = "model-routing.ignore-dead"
CHECK_SECURITY_FREE_OPTIN = "model-routing.security-free-optin"
CHECK_INHERIT_SHADOW = "model-collector.inherit-shadow"
CHECK_FREE_PRICED = "model-collector.free-priced"
CHECK_LITERAL_SHADOW = "orchestrator-model.literal-shadow"
CHECK_PROMPT_BUDGET = "model-routing.prompt-budget"
CHECK_SUMMARY = "model-routing.summary"

#: Ignore flag -> collector source it disables.
_IGNORE_SOURCES = {
    "ignore-tiers": "tiers",
    "ignore-free": "free",
    "ignore-preferred": "preferred",
}

#: Keys whose presence in the *project* turns on the summary line; registry
#: defaults alone never do (mirrors ``config._ROUTING_PROJECT_KEYS``).
_ROUTING_PROJECT_KEYS = frozenset({
    "model",
    "model-routing",
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "allow-free-for-security",
    "free-models",
    "preferred-models",
    "model-literal-overrides",
})

#: Source order of the rendered prompt pool (also the truncation priority).
_POOL_SOURCES = ("tiers", "free", "preferred")


# ── small config readers ─────────────────────────────────────────────────────

def _orchestrator_block(config: dict) -> dict:
    block = (config or {}).get("orchestrator")
    return block if isinstance(block, dict) else {}


def _provider_scope(config: dict, provider: str) -> dict:
    overrides = _orchestrator_block(config).get("provider-overrides")
    if not isinstance(overrides, dict):
        return {}
    scope = overrides.get(provider)
    return scope if isinstance(scope, dict) else {}


def _routing_project_configured(config: dict, provider: str) -> bool:
    """True when the project (global or provider scope) sets a routing key."""
    if any(key in _orchestrator_block(config) for key in _ROUTING_PROJECT_KEYS):
        return True
    return any(key in _provider_scope(config, provider) for key in _ROUTING_PROJECT_KEYS)


def _targeted_providers(config: dict, provider_config: dict) -> list[str]:
    """Active providers plus every configured provider override, sorted."""
    try:
        active = resolve_providers(config, provider_config, tolerate_unknown=True)
    except ValueError:
        # An unknown provider name is a load-time error; keep the check alive.
        active = []
    targeted = set(active)
    overrides = _orchestrator_block(config).get("provider-overrides")
    if isinstance(overrides, dict):
        targeted.update(name for name in overrides if name in provider_config)
    return sorted(targeted)


def _effective_role_literal(
    provider: str, provider_config: dict, config: dict, role: str = ORCHESTRATOR_ROLE
) -> str:
    """Effective per-role literal (project > registry), ``""`` when unset.

    Mirrors ``config._effective_role_literal`` for the role map only: the
    provider-wide ``model-literal`` is deliberately not part of this value (it
    is the ``literal-shadow`` warning, not a double pin).
    """
    effective: dict = {}
    entry = provider_config.get(provider)
    registry = entry.get("model-literal-overrides") if isinstance(entry, dict) else None
    project = _provider_scope(config, provider).get("model-literal-overrides")
    if isinstance(registry, dict):
        effective.update(registry)
    if isinstance(project, dict):
        effective.update(project)
    literal = effective.get(role)
    return str(literal) if literal else ""


def _tiers_present(provider: str, provider_config: dict, config: dict) -> bool:
    """True when a tier mapping exists (registry or active preset)."""
    entry = provider_config.get(provider)
    registry_tiers = entry.get("model-tiers") if isinstance(entry, dict) else None
    if registry_tiers:
        return True
    return _preset_defines_tiers(_active_preset_data(config))


# ── capability ──────────────────────────────────────────────────────────────

def _runtime_capability(
    provider: str, config: dict, provider_config: dict, capabilities: dict
) -> dict:
    try:
        capability = resolve_runtime_model_capability(
            provider, config, provider_config, capabilities
        )
    except Exception:  # noqa: BLE001 - an unknown surface profile is a load-time error
        return {}
    return capability if isinstance(capability, dict) else {}


def _capability_effective(capability: dict) -> bool:
    """The IC-3 effective predicate: supported AND proven at runtime."""
    return (
        capability.get("supported") is True
        and capability.get("verified_state") == "VERIFIED-RUNTIME"
    )


def _capability_reason(capability: dict) -> str:
    if not capability:
        return "no runtime_model_override declared"
    if capability.get("supported") is not True:
        return "runtime_model_override.supported is not true"
    state = capability.get("verified_state")
    return (
        f"runtime_model_override.verified_state={state!r} "
        "(expected 'VERIFIED-RUNTIME')"
    )


# ── inert (cross-scope) ─────────────────────────────────────────────────────

def _cross_scope_inert(config: dict, provider: str) -> bool:
    """``decides`` in one scope crossing a ``main-chat`` mode from the other.

    The same-scope pair is the load-time ERROR ``model-routing.main-chat-
    conflict`` and is deliberately not repeated here. ``main-chat`` emits no
    orchestrator artifact, so only the cross-scope override is inert (WARNING).
    """
    orchestrator = _orchestrator_block(config)
    provider_scope = _provider_scope(config, provider)
    global_decides = orchestrator.get("model-routing") == "orchestrator-decides"
    provider_decides = provider_scope.get("model-routing") == "orchestrator-decides"
    if not (global_decides or provider_decides):
        return False

    global_mode = _resolve_orch_mode(orchestrator, None, validate=False)
    provider_mode = _resolve_orch_mode(orchestrator, provider_scope, validate=False)
    if provider_mode != "main-chat":
        return False

    provider_mode_value = str(provider_scope.get("mode") or "").strip().lower()
    same_scope = (global_decides and global_mode == "main-chat") or (
        provider_decides and provider_mode_value == "main-chat"
    )
    return not same_scope


# ── prompt budget ──────────────────────────────────────────────────────────

def _pool_budget_violation(provider: str, provider_config: dict, config: dict) -> str:
    """Message when the untruncated pool exceeds the IC-6 profile budget."""
    try:
        sources = _active_pool_sources(provider, provider_config, config)
        max_entries, max_chars = _model_pool_limits(config, provider)
    except Exception:  # noqa: BLE001 - render helpers stay fail-soft
        return ""
    ordered = [
        (source, item)
        for source in _POOL_SOURCES
        for item in sources.get(source, [])
    ]
    if not ordered:
        return ""
    text = _render_pool_entries(ordered, dropped=0)
    if len(ordered) <= max_entries and len(text) <= max_chars:
        return ""
    return (
        f"the model pool has {len(ordered)} entries / {len(text)} characters, "
        f"over the effective profile budget ({max_entries} entries / {max_chars} "
        "characters); the rendered prompt block is truncated."
    )


# ── pricing ────────────────────────────────────────────────────────────────

def _load_prices(agent_meta_root: Path) -> dict:
    data = load_yaml_file(
        agent_meta_root / "config" / "pricing-overlay.yaml",
        on_error="default",
        default={},
    )
    prices = data.get("prices") if isinstance(data, dict) else None
    return prices if isinstance(prices, dict) else {}


def _numeric_price(entry: object) -> float:
    if not isinstance(entry, dict):
        return 0.0
    total = 0.0
    for key in ("input", "output"):
        value = entry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            total += float(value)
    return total


def _model_price(
    model: str, provider: str, provider_config: dict, prices: dict
) -> float:
    """Known price of *model* from the overlay (0.0 when unknown).

    The overlay keys are inconsistent across providers (bare ids vs.
    gateway-prefixed ids, see ``admin-server._apply_pricing_overlay``), so the
    exact id and -- when the provider's ``model-format`` adds a prefix -- the
    bare id are tried. An unknown model counts as 0 (no warning): the check is
    a heuristic against a curated overlay, never a price verification.
    """
    candidates = [model]
    entry = provider_config.get(provider)
    template = str((entry or {}).get("model-format") or "{model}")
    prefix, _, suffix = template.partition("{model}")
    bare = model
    if prefix and bare.startswith(prefix):
        bare = bare[len(prefix):]
    if suffix and bare.endswith(suffix):
        bare = bare[: -len(suffix)]
    if bare and bare != model:
        candidates.append(bare)
    for candidate in candidates:
        for provider_prices in prices.values():
            if isinstance(provider_prices, dict) and candidate in provider_prices:
                return _numeric_price(provider_prices[candidate])
    return 0.0


# ── per-provider check ──────────────────────────────────────────────────────

def check_model_routing(
    project_root: Path,
    config: dict,
    provider_config: dict,
    agent_meta_root: Path,
) -> list[Finding]:
    """Report WARNING/INFO findings for the orchestrator model routing (IC-9).

    ``config`` is the loaded project config, ``provider_config`` the loaded
    provider registry and ``agent_meta_root`` the framework checkout holding
    ``config/provider-capabilities.yaml`` and ``config/pricing-overlay.yaml``.
    ``project_root`` is the consumer project the findings point at
    (``.meta-config/project.yaml``) and is accepted for the runner interface.

    Never returns an ERROR finding and never raises on malformed project data:
    the IC-5 error channel is the load-time validation.
    """
    findings: list[Finding] = []
    config = config if isinstance(config, dict) else {}
    provider_config = provider_config if isinstance(provider_config, dict) else {}
    root = Path(agent_meta_root)

    try:
        capabilities = load_provider_capabilities(root)
    except Exception:  # noqa: BLE001 - optional framework file, never abort a sync
        capabilities = {}
    prices = _load_prices(root)

    for provider in _targeted_providers(config, provider_config):
        findings.extend(
            _check_provider(
                provider, config, provider_config, capabilities, prices
            )
        )
    return findings


def _check_provider(
    provider: str,
    config: dict,
    provider_config: dict,
    capabilities: dict,
    prices: dict,
) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[str] = set()

    def add(
        check: str,
        message: str,
        suggestion: str = "",
        severity: Severity = Severity.WARNING,
    ) -> None:
        """Append at most one finding per check ID and provider."""
        if check in seen:
            return
        seen.add(check)
        findings.append(
            Finding(
                severity=severity,
                check=check,
                file=_PROJECT_CONFIG,
                message=f"{provider}: {message}",
                suggestion=suggestion,
            )
        )

    entry = provider_config.get(provider)
    entry = entry if isinstance(entry, dict) else {}
    scope = resolve_routing_scope(config, provider)
    collectors = resolve_model_collectors(provider, provider_config, config)
    ignore = collectors.get("ignore") or {}
    free_entries = [
        item for item in collectors.get("free") or [] if item.get("model")
    ]
    preferred_entries = [
        item for item in collectors.get("preferred") or [] if item.get("model")
    ]
    active_free = [] if ignore.get("free") else free_entries
    active_preferred = [] if ignore.get("preferred") else preferred_entries
    routing_tiers = has_routing_effective_tiers(provider, provider_config, config)

    mode = scope.get("model-routing")
    decides = mode == "orchestrator-decides"
    capability = _runtime_capability(provider, config, provider_config, capabilities)
    effective = _capability_effective(capability)
    pin = str(scope.get("model") or "")

    # 1. decides without an effective runtime capability -> honest degradation.
    if decides and not effective:
        add(
            CHECK_DEGRADED,
            "model-routing 'orchestrator-decides' has no effective runtime model "
            f"override ({_capability_reason(capability)}); the emitted agent model "
            "stays static and the selection is advisory only.",
            "Keep 'static' until runtime_model_override is VERIFIED-RUNTIME "
            "(probe_ref/token_map declared), or accept the advisory prompt guidance.",
        )

    # 2. Cross-scope decides x main-chat: no orchestrator artifact, no consumer.
    if _cross_scope_inert(config, provider):
        add(
            CHECK_INERT,
            "model-routing 'orchestrator-decides' crosses into 'mode: main-chat'; "
            "the orchestrator role is not emitted there, so the setting is inert.",
            "Align both scopes: set the mode to strict/advisory, or drop the "
            "'orchestrator-decides' override.",
        )

    # 3. Ignore flags while the routing mode is static.
    ignore_flags = [
        flag for flag, source in _IGNORE_SOURCES.items() if ignore.get(source)
    ]
    if mode != "orchestrator-decides" and ignore_flags:
        add(
            CHECK_IGNORE_STATIC,
            f"{', '.join(ignore_flags)} set while model-routing is "
            f"{str(mode or 'static')!r}; the ignore flags are meant for the "
            "'orchestrator-decides' pool.",
            "Remove the ignore flags, or switch model-routing to "
            "'orchestrator-decides'.",
        )

    # 4. Ignore flag hiding a non-empty source.
    dead: list[str] = []
    if ignore.get("tiers") and _tiers_present(provider, provider_config, config):
        dead.append("ignore-tiers (tier mappings exist)")
    if ignore.get("free") and free_entries:
        dead.append(f"ignore-free (free-models: {len(free_entries)} entries)")
    if ignore.get("preferred") and preferred_entries:
        dead.append(
            f"ignore-preferred (preferred-models: {len(preferred_entries)} entries)"
        )
    if dead:
        add(
            CHECK_IGNORE_DEAD,
            f"{'; '.join(dead)} -- the ignored source is not empty.",
            "Drop the flag to use the source, or clear the list if it is obsolete.",
        )

    # 5. Security opt-in with a free-only pool: visible, never silent.
    free_only = not routing_tiers and not active_preferred and bool(active_free)
    if scope.get("allow-free-for-security") and free_only:
        models = ", ".join(item["model"] for item in active_free[:3])
        if len(active_free) > 3:
            models += ", ..."
        security_roles = ", ".join(sorted(_security_critical_roles()))
        add(
            CHECK_SECURITY_FREE_OPTIN,
            "allow-free-for-security is enabled and the effective pool is "
            f"free-only ({models}); security-critical roles ({security_roles}) "
            "may receive a free model.",
            "Review the free models for security work; disable the opt-in to "
            "keep security roles off the free pool.",
        )

    # 6. inherit makes the collector lists statically ineffective.
    inherit = config.get("model-inherit-main-chat")
    if (
        isinstance(inherit, dict)
        and inherit.get(provider)
        and (free_entries or preferred_entries)
    ):
        add(
            CHECK_INHERIT_SHADOW,
            "model-inherit-main-chat is active while the collector lists are "
            "configured; the collectors are statically ineffective (the agent "
            "inherits the main-chat model).",
            "Remove the inherit flag or the collector lists, whichever is intended.",
        )

    # 7. "free" is a user declaration, not a price proof.
    priced: list[str] = []
    for item in free_entries:
        price = _model_price(item["model"], provider, provider_config, prices)
        if price > 0:
            priced.append(f"{item['model']} ({price:g})")
    if priced:
        add(
            CHECK_FREE_PRICED,
            "free-models entries are priced above zero in "
            f"config/pricing-overlay.yaml: {', '.join(priced)}.",
            "Move them to preferred-models or correct the price overlay.",
        )

    # 8. Provider-wide model-literal overrides the pin (no per-role literal).
    provider_literal = str(entry.get("model-literal") or "")
    if (
        pin
        and provider_literal
        and not _effective_role_literal(provider, provider_config, config)
    ):
        add(
            CHECK_LITERAL_SHADOW,
            f"the orchestrator pin {pin!r} is shadowed by the provider-wide "
            f"model-literal {provider_literal!r} "
            "(no model-literal-overrides.orchestrator).",
            f"Set orchestrator.provider-overrides.{provider}."
            "model-literal-overrides.orchestrator, or drop the pin.",
        )

    # 9. Prompt budget of the rendered pool block.
    budget = _pool_budget_violation(provider, provider_config, config)
    if budget:
        add(
            CHECK_PROMPT_BUDGET,
            budget,
            "Shorten the best_for texts or drop pool entries.",
        )

    # 10. INFO summary, only for a project that configures routing.
    if _routing_project_configured(config, provider):
        sources = [
            source
            for source, active in (
                ("tiers", routing_tiers),
                ("free", bool(active_free)),
                ("preferred", bool(active_preferred)),
            )
            if active
        ]
        if not decides:
            runtime = "static"
        else:
            runtime = "effective" if effective else "degraded"
        add(
            CHECK_SUMMARY,
            f"routing={mode or 'static'}, sources={','.join(sources) or 'none'}, "
            f"runtime={runtime}, pin={pin or 'none'}",
            severity=Severity.INFO,
        )

    return findings
