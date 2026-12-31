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
    model-routing.security-local-optin allow-local-for-security and local pool
    model-routing.mixed-security-pool free+local pool without both opt-ins
    model-routing.local-degraded     local-delegation mode without capability
    model-routing.local-delegation-inert   local-delegation on static routing
    model-routing.local-delegation-empty-allowlist allowlist without roles
    model-collector.inherit-shadow    inherit active while collectors are configured
    model-collector.free-priced       "free" entry priced > 0 in the pricing overlay
    orchestrator-model.literal-shadow pin set, provider-wide model-literal wins
    local-delegation.security-excluded all-workers excludes security roles
    local-workers.security-optin      local-workers + allow-local-for-security
    local-delegation.zero-write-escalate escalate with an active local path
    delegation.summary               INFO line: effective delegation limits
    delegation.spawn-limits.clamped  explicit class cap above the global ceiling
    model-routing.prompt-budget       pool block over the IC-6 budget
    model-routing.summary            INFO line per provider
    model-source-allowlist.inherit-shadow allowlist present while inherit active
    model-source-allowlist.unclassified-override override-all literal unclassified
    model-source-allowlist.literal-override per-role literal in excluded source
    model-range.preset-gap           bracket bound missing from active preset
    model-range.inert                model_range set, no active role has size_class
    model-range.summary              INFO line: clamped roles and used brackets
"""

from __future__ import annotations

from pathlib import Path

from ..io import load_yaml_file
from ..model_resolution import (
    _classify_model_source,
    _model_range_preset_tiers,
    _role_size_class,
)
from ..providers import load_provider_capabilities, resolve_providers
from ..roles import (
    ORCHESTRATOR_ROLE,
    _FRAMEWORK_ROOT,
    _active_preset_data,
    _security_critical_roles,
    _tiers_defined,
    has_routing_effective_tiers,
    load_roles_config,
    resolve_active_roles,
    resolve_local_delegation,
    resolve_local_workers,
    resolve_model_collectors,
    resolve_routing_scope,
)
from ..tier_mapping import (
    MODEL_RANGE_SIZES,
    _KNOWN_TIERS,
    clamp_tier_to_range,
    normalize_bracket_to_preset,
    resolve_bracket,
)
from ..surface_view import resolve_runtime_model_capability
from ..variables import (
    _active_pool_sources,
    _has_static_local_assignment,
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
CHECK_SECURITY_LOCAL_OPTIN = "model-routing.security-local-optin"
CHECK_MIXED_SECURITY_POOL = "model-routing.mixed-security-pool"
CHECK_LOCAL_DEGRADED = "model-routing.local-degraded"
CHECK_LOCAL_DELEGATION_INERT = "model-routing.local-delegation-inert"
CHECK_LOCAL_DELEGATION_EMPTY_ALLOWLIST = (
    "model-routing.local-delegation-empty-allowlist"
)
CHECK_INHERIT_SHADOW = "model-collector.inherit-shadow"
CHECK_FREE_PRICED = "model-collector.free-priced"
CHECK_LITERAL_SHADOW = "orchestrator-model.literal-shadow"
CHECK_LOCAL_DELEGATION_SECURITY_EXCLUDED = "local-delegation.security-excluded"
CHECK_LOCAL_WORKERS_SECURITY_OPTIN = "local-workers.security-optin"
CHECK_LOCAL_ZERO_WRITE_ESCALATE = "local-delegation.zero-write-escalate"
CHECK_DELEGATION_SUMMARY = "delegation.summary"
CHECK_SPAWN_LIMITS_CLAMPED = "delegation.spawn-limits.clamped"
CHECK_PROMPT_BUDGET = "model-routing.prompt-budget"
CHECK_SUMMARY = "model-routing.summary"
CHECK_SOURCE_ALLOWLIST_INHERIT_SHADOW = "model-source-allowlist.inherit-shadow"
CHECK_SOURCE_ALLOWLIST_UNCLASSIFIED_OVERRIDE = (
    "model-source-allowlist.unclassified-override"
)
CHECK_SOURCE_ALLOWLIST_LITERAL_OVERRIDE = "model-source-allowlist.literal-override"
CHECK_MODEL_RANGE_PRESET_GAP = "model-range.preset-gap"
CHECK_MODEL_RANGE_INERT = "model-range.inert"
CHECK_MODEL_RANGE_SUMMARY = "model-range.summary"

#: Ignore flag -> collector source it disables.
_IGNORE_SOURCES = {
    "ignore-tiers": "tiers",
    "ignore-free": "free",
    "ignore-preferred": "preferred",
    "ignore-local": "local",
}

#: Keys whose presence in the *project* turns on the summary line; registry
#: defaults alone never do (mirrors ``config._ROUTING_PROJECT_KEYS``).
_ROUTING_PROJECT_KEYS = frozenset({
    "model",
    "model-routing",
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "ignore-local",
    "allowed-sources",
    "apply-to-orchestrator",
    "allow-free-for-security",
    "allow-local-for-security",
    "free-models",
    "preferred-models",
    "local-models",
    "local-workers",
    "local-delegation",
    "model-literal-overrides",
})

#: Source order of the rendered prompt pool (also the truncation priority).
_POOL_SOURCES = ("tiers", "free", "preferred", "local")

#: ``orchestrator.delegation`` keys that turn on the delegation summary INFO.
_DELEGATION_SUMMARY_KEYS = (
    "task-sizes",
    "max-files-per-dispatch",
    "local-max-files",
    "spawn-limits",
)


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
    bare id are tried. The provider's own price table is consulted first (its
    key matched case-insensitively): two providers may list the same model id at
    different prices, and a lookup that ignored the provider returned whichever
    table happened to come first (B23). A provider without a table still falls
    back to the other tables, which keeps the heuristic useful for overlay
    entries filed under a model-id family (``opencode-go/...``). An
    unknown model counts as 0 (no warning): the check is a heuristic against a
    curated overlay, never a price verification.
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
    own = _provider_price_table(prices, provider)
    for candidate in candidates:
        if candidate in own:
            return _numeric_price(own[candidate])
    for candidate in candidates:
        for other_provider, provider_prices in prices.items():
            if other_provider == provider:
                continue
            if isinstance(provider_prices, dict) and candidate in provider_prices:
                return _numeric_price(provider_prices[candidate])
    return 0.0


def _provider_price_table(prices: dict, provider: str) -> dict:
    """The overlay price table of *provider* (case-insensitive), else ``{}``.

    The overlay keys are model-id families (``anthropic``, ``opencode-go`` ...)
    while the registry spells providers ``Claude``, ``Opencode``: an exact
    match is tried case-insensitively and a missing table stays empty. Only a
    table that exists takes precedence over the family-prefix fallback (B23).
    """
    lowered = provider.lower()
    for key, table in prices.items():
        if isinstance(key, str) and key.lower() == lowered and isinstance(table, dict):
            return table
    return {}


# ── model_range (project-level, provider-agnostic) ─────────────────────────

def _active_preset_name(config: dict) -> str:
    """Effective preset name (legacy `` (SE)`` suffix stripped)."""
    preset_name = str((config or {}).get("tier-preset") or "Normal")
    if preset_name.endswith(" (SE)"):
        preset_name = preset_name.replace(" (SE)", "")
    return preset_name


def _preset_data_tier_names(preset_data: dict) -> set[str]:
    """Tier names carried by a preset document (global, legacy, providers)."""
    if not isinstance(preset_data, dict):
        return set()
    tiers: set[str] = set()
    for key in ("tiers", "mapping"):
        mapping = preset_data.get(key)
        if isinstance(mapping, dict):
            tiers.update(mapping)
    providers = preset_data.get("providers")
    if isinstance(providers, dict):
        for entry in providers.values():
            if isinstance(entry, dict) and isinstance(entry.get("tiers"), dict):
                tiers.update(entry["tiers"])
    return tiers


def _preset_tiers_for(provider: str, config: dict, root: Path) -> set[str]:
    """Preset tiers available for ``provider`` (project-local wins)."""
    if provider:
        return _model_range_preset_tiers(config, root, provider)
    return _preset_data_tier_names(_active_preset_data(config))


def _has_role_model_override(role: str, provider: str, config: dict) -> bool:
    """True when ``model-overrides`` pins ``role`` (provider or flat map)."""
    model_overrides = config.get("model-overrides")
    if not isinstance(model_overrides, dict):
        return False
    provider_specific = model_overrides.get(provider)
    if isinstance(provider_specific, dict) and role in provider_specific:
        return True
    return role in model_overrides and not isinstance(
        model_overrides.get(role), dict
    )


def _role_clamp_disabled(role: str, provider: str, config: dict) -> bool:
    """True when an explicit override or ``ignore-tiers`` skips the clamp."""
    if bool(resolve_routing_scope(config, provider).get("ignore-tiers")):
        return True
    tier_overrides = config.get("tier-overrides")
    if isinstance(tier_overrides, dict) and role in tier_overrides:
        return True
    for key in ("model-override-all", "model-inherit-main-chat"):
        section = config.get(key)
        if isinstance(section, dict) and section.get(provider):
            return True
    return _has_role_model_override(role, provider, config)


def _model_range_preset_gap_findings(
    config: dict, providers: list[str], root: Path, preset_name: str
) -> list[Finding]:
    """WARNING per bracket bound missing from the active preset."""
    findings: list[Finding] = []
    for size in MODEL_RANGE_SIZES:
        bracket = resolve_bracket(config, size)
        if bracket is None:
            continue
        for bound, tier in (("min", bracket[0]), ("max", bracket[1])):
            missing = sorted(
                provider
                for provider in (providers or [""])
                if tier not in _preset_tiers_for(provider, config, root)
            )
            if not missing:
                continue
            provider_suffix = ""
            if providers and len(missing) < len(providers):
                provider_suffix = f" (Provider: {', '.join(missing)})"
            findings.append(
                Finding(
                    severity=Severity.WARNING,
                    check=CHECK_MODEL_RANGE_PRESET_GAP,
                    file=_PROJECT_CONFIG,
                    message=(
                        f"model_range.{size}: Grenze '{bound}' ({tier}) existiert "
                        f"nicht im aktiven Preset '{preset_name}'"
                        f"{provider_suffix}."
                    ),
                    suggestion=(
                        "Klammer-Grenze auf einen Tier im aktiven Preset setzen; "
                        "die Auflösung normalisiert sie sonst still nach innen."
                    ),
                )
            )
    return findings


def _model_range_active_roles(root: Path, config: dict) -> list[str]:
    """Active roles, fail-soft on malformed project config."""
    try:
        return resolve_active_roles(root, config, require_template=False)
    except Exception:  # noqa: BLE001 - malformed config stays fail-soft
        return []


def _model_range_inert_finding() -> Finding:
    """WARNING when model_range is set but no active role has size_class."""
    return Finding(
        severity=Severity.WARNING,
        check=CHECK_MODEL_RANGE_INERT,
        file=_PROJECT_CONFIG,
        message=(
            "model_range ist gesetzt, aber keine aktive Rolle deklariert "
            "size_class; die Klammer ist wirkungslos."
        ),
        suggestion=(
            "routing.roles.<rolle>.size_class in der Projekt-Config "
            "setzen oder model_range entfernen."
        ),
    )


def _role_transitions_for(
    role: str,
    bracket: tuple[str, str],
    base_tier: str,
    providers: list[str],
    config: dict,
    root: Path,
) -> set[tuple[str, str]]:
    """Provider transitions ``(base, clamped)`` for one role and bracket."""
    transitions: set[tuple[str, str]] = set()
    for provider in (providers or [""]):
        if provider and _role_clamp_disabled(role, provider, config):
            continue
        normalized = normalize_bracket_to_preset(
            bracket[0],
            bracket[1],
            _preset_tiers_for(provider, config, root),
        )
        if normalized is None:
            continue
        clamped = clamp_tier_to_range(base_tier, normalized[0], normalized[1])
        if clamped != base_tier:
            transitions.add((base_tier, clamped))
    return transitions


def _model_range_role_transitions(
    config: dict,
    providers: list[str],
    root: Path,
    active_roles: list[str],
) -> dict[str, set[tuple[str, str]]]:
    """Map role -> set of ``(base, clamped)`` tier transitions."""
    roles_cfg = load_roles_config(root)
    roles_map = roles_cfg.get("roles") if isinstance(roles_cfg, dict) else {}
    roles_map = roles_map if isinstance(roles_map, dict) else {}
    role_transitions: dict[str, set[tuple[str, str]]] = {}
    for role in active_roles:
        size_class = _role_size_class(role, config, root)
        bracket = resolve_bracket(config, size_class)
        if bracket is None:
            continue
        entry = roles_map.get(role)
        base_tier = entry.get("model") if isinstance(entry, dict) else None
        base_tier = str(base_tier) if base_tier is not None else ""
        if base_tier not in _KNOWN_TIERS:
            continue
        transitions = _role_transitions_for(
            role, bracket, base_tier, providers, config, root
        )
        if transitions:
            role_transitions.setdefault(role, set()).update(transitions)
    return role_transitions


def _model_range_summary_finding(
    config: dict,
    providers: list[str],
    root: Path,
    preset_name: str,
    active_roles: list[str],
    sized_roles: list[str],
) -> Finding:
    """INFO summary: clamped roles and brackets used."""
    used_sizes = [
        size for size in MODEL_RANGE_SIZES
        if any(_role_size_class(role, config, root) == size for role in sized_roles)
    ]
    bracket_parts: list[str] = []
    for size in used_sizes:
        bracket = resolve_bracket(config, size)
        if bracket is not None:
            bracket_parts.append(f"{size}=[{bracket[0]}, {bracket[1]}]")
    role_transitions = _model_range_role_transitions(
        config, providers, root, active_roles
    )
    clamped_parts = [
        f"{role} ("
        + "/".join(f"{old}->{new}" for old, new in sorted(transitions))
        + ")"
        for role, transitions in sorted(role_transitions.items())
    ]
    clamped_text = ", ".join(clamped_parts) if clamped_parts else "keine"
    brackets_text = ", ".join(bracket_parts) if bracket_parts else "keine"
    return Finding(
        severity=Severity.INFO,
        check=CHECK_MODEL_RANGE_SUMMARY,
        file=_PROJECT_CONFIG,
        message=(
            f"model_range aktiv (Preset '{preset_name}'): "
            f"geklemmte Rollen: {clamped_text}; "
            f"genutzte Klammern: {brackets_text}"
        ),
    )


def _model_range_findings(
    config: dict, providers: list[str], root: Path
) -> list[Finding]:
    """WARNING/INFO findings for the optional top-level ``model_range`` block.

    Returns ``[]`` when the project sets no ``model_range`` mapping (opt-in,
    byte-identical baseline). Never emits ``Severity.ERROR``.
    """
    block = (config or {}).get("model_range")
    if not isinstance(block, dict):
        return []

    findings: list[Finding] = []
    preset_name = _active_preset_name(config)

    # 1. Bracket bound missing from the active preset (WARNING per gap).
    findings.extend(
        _model_range_preset_gap_findings(config, providers, root, preset_name)
    )

    # 2. model_range set, but no active role declares a size_class (WARNING).
    active_roles = _model_range_active_roles(root, config)
    sized_roles = [
        role for role in active_roles if _role_size_class(role, config, root)
    ]
    if not sized_roles:
        findings.append(_model_range_inert_finding())

    # 3. INFO summary: clamped roles and the brackets used (one line).
    findings.append(
        _model_range_summary_finding(
            config, providers, root, preset_name, active_roles, sized_roles
        )
    )
    return findings


# ── delegation (global, provider-agnostic) ──────────────────────────────────

def _delegation_summary_finding(config: dict) -> Finding | None:
    """INFO line: effective delegation limits (once per run).

    Emitted only when the project's ``orchestrator.delegation`` mapping sets at
    least one limit key. D11 extends the trigger to ``spawn-limits`` and lists
    the effective per-class spawn limits from ``resolve_effective_spawn_limits``
    (``<class> max-parallel=<effective>/<configured-or-unlimited>
    max-total=<n|unlimited>``). Malformed values fall back defensively.
    """
    from ..config import resolve_delegation_limits

    delegation = _orchestrator_block(config).get("delegation")
    if not isinstance(delegation, dict):
        return None
    if not any(key in delegation for key in _DELEGATION_SUMMARY_KEYS):
        return None

    limits = resolve_delegation_limits(config)
    sizes = limits.get("task-sizes") or {}
    size_parts = []
    for task_class in ("S", "M", "L", "XL"):
        value = sizes.get(task_class)
        size_parts.append(
            f"{task_class}={'unlimited' if value is None else value}"
        )
    max_files = limits.get("max-files-per-dispatch")
    parts = [
        "task-sizes " + ", ".join(size_parts),
        "max-files-per-dispatch=" + ("unlimited" if max_files is None else str(max_files)),
        f"local-max-files={limits.get('local-max-files')}",
    ]

    from ..config import _declared_spawn_limits
    if _declared_spawn_limits(config) is not None:
        from ..config import resolve_effective_spawn_limits, resolve_spawn_limits

        effective = resolve_effective_spawn_limits(config)
        resolved = resolve_spawn_limits(config)
        class_parts = []
        for class_name, effective_cfg in effective.items():
            resolved_cfg = resolved.get(class_name) or {}
            effective_parallel = effective_cfg.get("max-parallel")
            configured_cap = resolved_cfg.get("max-parallel")
            cap_text = "unlimited" if configured_cap is None else str(configured_cap)
            total = effective_cfg.get("max-total")
            total_text = "unlimited" if total is None else str(total)
            class_parts.append(
                f"{class_name} max-parallel={effective_parallel}/{cap_text} "
                f"max-total={total_text}"
            )
        parts.append("spawn-limits: " + "; ".join(class_parts))

    return Finding(
        severity=Severity.INFO,
        check=CHECK_DELEGATION_SUMMARY,
        file=_PROJECT_CONFIG,
        message="delegation: " + "; ".join(parts),
    )


def _spawn_limits_clamped_finding(config: dict) -> Finding | None:
    """WARNING when an explicit class cap exceeds the global ceiling (D11).

    Only classes whose declared ``orchestrator.delegation.spawn-limits`` entry
    carries an explicit integer ``max-parallel`` above the effective global
    ``max-parallel-agents`` are clamped; no ``spawn-limits`` key emits nothing
    (the built-in default matrix is never warned for BC).
    """
    from ..config import (
        _declared_spawn_limits,
        resolve_effective_spawn_limits,
        resolve_max_parallel_agents,
    )

    declared = _declared_spawn_limits(config)
    if declared is None:
        return None
    ceiling = resolve_max_parallel_agents(config)
    effective = resolve_effective_spawn_limits(config)
    clamped: list[str] = []
    for class_name, class_cfg in declared.items():
        if class_name not in effective or not isinstance(class_cfg, dict):
            continue
        cap = class_cfg.get("max-parallel")
        if (
            not isinstance(cap, int)
            or isinstance(cap, bool)
            or cap < 1
            or cap <= ceiling
        ):
            continue
        effective_value = effective[class_name].get("max-parallel")
        clamped.append(
            f"{class_name} configured max-parallel={cap} exceeds global "
            f"max-parallel-agents={ceiling} "
            f"(effective max-parallel={effective_value})"
        )
    if not clamped:
        return None
    return Finding(
        severity=Severity.WARNING,
        check=CHECK_SPAWN_LIMITS_CLAMPED,
        file=_PROJECT_CONFIG,
        message="spawn-limits clamped: " + "; ".join(clamped),
        suggestion=(
            "Raise max-parallel-agents (ceiling 5) or lower the class "
            "max-parallel caps; effective limits stay min(global, class cap)."
        ),
    )


def _delegation_findings(config: dict) -> list[Finding]:
    """Global delegation findings; each builder stays fail-soft."""
    findings: list[Finding] = []
    for builder in (_delegation_summary_finding, _spawn_limits_clamped_finding):
        try:
            finding = builder(config)
        except Exception:  # noqa: BLE001 - malformed config stays fail-soft
            finding = None
        if finding is not None:
            findings.append(finding)
    return findings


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

    try:
        active_roles = frozenset(
            resolve_active_roles(root, config, require_template=False)
        )
    except Exception:  # noqa: BLE001 - consistency must never abort a sync
        active_roles = frozenset()

    targeted = _targeted_providers(config, provider_config)
    for provider in targeted:
        findings.extend(
            _check_provider(
                provider,
                config,
                provider_config,
                capabilities,
                prices,
                active_roles=active_roles,
            )
        )
    try:
        findings.extend(_model_range_findings(config, targeted, root))
    except Exception:  # noqa: BLE001 - intentional fail-soft
        # The consistency channel must never abort a sync or crash the CLI on
        # malformed project data; the load-time validation in config.py is the
        # single owner of the model-range.* ERROR channel.
        pass
    findings.extend(_delegation_findings(config))
    return findings


def _check_provider(
    provider: str,
    config: dict,
    provider_config: dict,
    capabilities: dict,
    prices: dict,
    *,
    active_roles: frozenset[str] = frozenset(),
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
    explicit_ignore = {
        "tiers": bool(scope.get("ignore-tiers")),
        "free": bool(scope.get("ignore-free")),
        "preferred": bool(scope.get("ignore-preferred")),
        "local": bool(scope.get("ignore-local")),
    }
    collectors = resolve_model_collectors(provider, provider_config, config)
    ignore = collectors.get("ignore") or {}
    allowlist_meta = collectors.get("allowlist") or {}
    allowed = allowlist_meta.get("allowed")
    allowlist_excluded = set(allowlist_meta.get("excluded") or [])
    free_entries = [
        item for item in collectors.get("free") or [] if item.get("model")
    ]
    preferred_entries = [
        item for item in collectors.get("preferred") or [] if item.get("model")
    ]
    local_entries = [
        item for item in collectors.get("local") or [] if item.get("model")
    ]
    active_free = [] if ignore.get("free") else free_entries
    active_preferred = [] if ignore.get("preferred") else preferred_entries
    active_local = [] if ignore.get("local") else local_entries
    routing_tiers = has_routing_effective_tiers(provider, provider_config, config)

    mode = scope.get("model-routing")
    decides = mode == "orchestrator-decides"
    capability = _runtime_capability(provider, config, provider_config, capabilities)
    effective = _capability_effective(capability)
    pin = str(scope.get("model") or "")
    security_roles = _security_critical_roles() & active_roles
    security_roles_text = ", ".join(sorted(security_roles))
    all_security_roles = ", ".join(sorted(_security_critical_roles()))
    allow_free_security = bool(scope.get("allow-free-for-security"))
    allow_local_security = bool(scope.get("allow-local-for-security"))
    local_policy = resolve_local_delegation(config, provider)
    local_mode = local_policy.get("mode", "off")
    local_workers = resolve_local_workers(config, provider)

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

    # 3. Ignore flags while the routing mode is static. Provenance: only the
    # EXPLICIT scope flags count; allowlist-derived exclusion is reported via
    # model-routing.summary instead of as an ignore flag.
    ignore_flags = [
        flag
        for flag, source in _IGNORE_SOURCES.items()
        if explicit_ignore.get(source)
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

    # 4. Ignore flag hiding a non-empty source (explicit flags only).
    dead: list[str] = []
    if explicit_ignore.get("tiers") and _tiers_defined(
        provider, provider_config, config
    ):
        dead.append("ignore-tiers (tier mappings exist)")
    if explicit_ignore.get("free") and free_entries:
        dead.append(f"ignore-free (free-models: {len(free_entries)} entries)")
    if explicit_ignore.get("preferred") and preferred_entries:
        dead.append(
            f"ignore-preferred (preferred-models: {len(preferred_entries)} entries)"
        )
    if explicit_ignore.get("local") and local_entries:
        dead.append(f"ignore-local (local-models: {len(local_entries)} entries)")
    if dead:
        add(
            CHECK_IGNORE_DEAD,
            f"{'; '.join(dead)} -- the ignored source is not empty.",
            "Drop the flag to use the source, or clear the list if it is obsolete.",
        )

    # 5. Security opt-in with a free-only pool: visible, never silent.
    free_only = not routing_tiers and not active_preferred and bool(active_free)
    if allow_free_security and free_only:
        models = ", ".join(item["model"] for item in active_free[:3])
        if len(active_free) > 3:
            models += ", ..."
        add(
            CHECK_SECURITY_FREE_OPTIN,
            "allow-free-for-security is enabled and the effective pool is "
            f"free-only ({models}); security-critical roles ({all_security_roles}) "
            "may receive a free model.",
            "Review the free models for security work; disable the opt-in to "
            "keep security roles off the free pool.",
        )

    # 5a. Security opt-in with an active local pool (analog to free-only).
    if allow_local_security and active_local:
        models = ", ".join(item["model"] for item in active_local[:3])
        if len(active_local) > 3:
            models += ", ..."
        add(
            CHECK_SECURITY_LOCAL_OPTIN,
            "allow-local-for-security is enabled and the effective pool contains "
            f"local models ({models}); security-critical roles "
            f"({all_security_roles}) may receive a local model.",
            "Review the local models for security work; disable the opt-in to "
            "keep security roles off the local pool.",
        )

    # 5b. Mixed free+local pool without both security opt-ins.
    if (
        not routing_tiers
        and active_free
        and active_local
        and security_roles
        and not (allow_free_security and allow_local_security)
    ):
        missing = []
        if not allow_free_security:
            missing.append("allow-free-for-security")
        if not allow_local_security:
            missing.append("allow-local-for-security")
        add(
            CHECK_MIXED_SECURITY_POOL,
            "the effective pool mixes free and local entries without "
            "routing-effective tiers; security-critical roles "
            f"({security_roles_text}) are covered only when both opt-ins are set "
            f"(missing: {', '.join(missing)}).",
            "Set both allow-free-for-security and allow-local-for-security, or "
            "remove one pool source.",
        )

    # 5c. Local delegation configured without an effective runtime capability.
    if local_mode != "off" and not effective:
        add(
            CHECK_LOCAL_DEGRADED,
            f"local-delegation mode={local_mode!r} has no effective runtime model "
            f"override ({_capability_reason(capability)}); local dispatches "
            "degrade to the static/role-default model.",
            "Verify runtime_model_override with a D4 probe (VERIFIED-RUNTIME) or "
            "switch local-delegation mode to 'off'.",
        )

    # 5d. Local delegation configured while routing is not decides (inert).
    if local_mode != "off" and not decides:
        add(
            CHECK_LOCAL_DELEGATION_INERT,
            f"local-delegation mode={local_mode!r} is configured while "
            f"model-routing is {str(mode or 'static')!r}; dynamic local "
            "delegation is inert.",
            "Set model-routing to 'orchestrator-decides' or switch "
            "local-delegation mode to 'off'.",
        )

    # 5e. Allowlist mode with no allowed roles.
    if local_mode == "allowlist" and not local_policy.get("allowed-roles"):
        add(
            CHECK_LOCAL_DELEGATION_EMPTY_ALLOWLIST,
            "local-delegation mode='allowlist' has an empty allowed-roles list; "
            "no role can be selected for local delegation.",
            "List the allowed roles or switch to mode 'all-workers'/'off'.",
        )

    # 5f. all-workers excludes active security roles without the opt-in.
    if local_mode == "all-workers" and security_roles and not allow_local_security:
        add(
            CHECK_LOCAL_DELEGATION_SECURITY_EXCLUDED,
            "local-delegation mode='all-workers' excludes security-critical roles "
            f"({security_roles_text}) from local dispatch because "
            "allow-local-for-security is false.",
            "Enable allow-local-for-security if security-critical roles should "
            "be eligible for local models.",
        )

    # 5g. local-workers with the security opt-in enabled.
    if local_workers and allow_local_security:
        add(
            CHECK_LOCAL_WORKERS_SECURITY_OPTIN,
            "local-workers: true and allow-local-for-security: true are both "
            "enabled; security-critical roles "
            f"({all_security_roles}) receive local models.",
            "Review the local models used for security work; disable the opt-in "
            "to keep security roles off local models.",
        )

    # 5h. Zero-write escalation with a triggerable local dispatch (D9/D10).
    if local_policy.get("on-zero-write") == "escalate":
        dynamic_local = bool(
            active_local
            and decides
            and (
                local_mode == "all-workers"
                or (
                    local_mode == "allowlist"
                    and bool(local_policy.get("allowed-roles"))
                )
            )
        )
        active_local_worker_path = bool(
            local_workers
            or dynamic_local
            or _has_static_local_assignment(provider, provider_config, config)
        )
        runtime_instruction_path = bool(
            local_policy.get("runtime-instructions", True) is True and active_local
        )
        if active_local_worker_path or runtime_instruction_path:
            add(
                CHECK_LOCAL_ZERO_WRITE_ESCALATE,
                "on-zero-write is 'escalate' and the provider can trigger a local "
                "dispatch; a zero-write local dispatch falls back to the role's "
                "external/role-default model and crosses the locality boundary "
                "(opt-in warning, non-blocking).",
                "Keep on-zero-write 'block' if local dispatches must never fall "
                "back to an external model.",
            )

    # 6. inherit makes the collector lists statically ineffective.
    inherit = config.get("model-inherit-main-chat")
    if (
        isinstance(inherit, dict)
        and inherit.get(provider)
        and (free_entries or preferred_entries or local_entries)
    ):
        add(
            CHECK_INHERIT_SHADOW,
            "model-inherit-main-chat is active while the collector lists are "
            "configured; the collectors are statically ineffective (the agent "
            "inherits the main-chat model).",
            "Remove the inherit flag or the collector lists, whichever is intended.",
        )

    # 6b. Model source allowlist checks (skip entirely when not configured).
    if allowed is not None:
        inherit_block = config.get("model-inherit-main-chat")
        if isinstance(inherit_block, dict) and inherit_block.get(provider):
            add(
                CHECK_SOURCE_ALLOWLIST_INHERIT_SHADOW,
                "model-inherit-main-chat is active while the source allowlist is "
                "configured; the model is inherited at runtime and is not "
                "governed by the allowlist.",
                "Remove the inherit flag or accept that the runtime-inherited "
                "model bypasses the allowlist.",
            )

        override_all = config.get("model-override-all")
        override_token = (
            override_all.get(provider) if isinstance(override_all, dict) else None
        )
        if override_token and (
            _classify_model_source(
                provider, provider_config, config, override_token
            )
            is None
        ):
            add(
                CHECK_SOURCE_ALLOWLIST_UNCLASSIFIED_OVERRIDE,
                f"model-override-all.{provider} literal {override_token!r} "
                "cannot be classified into a routing source; the allowlist "
                "cannot govern it.",
                "Use a source token, tier alias or known pool model, or review "
                "the literal against the allowlist manually.",
            )

        literal_roles: set[str] = set()

        def _collect_literal(role: object, token: object) -> None:
            if _classify_model_source(
                provider, provider_config, config, token
            ) in allowlist_excluded:
                literal_roles.add(str(role))

        model_overrides = config.get("model-overrides")
        if isinstance(model_overrides, dict):
            provider_model_overrides = model_overrides.get(provider)
            if isinstance(provider_model_overrides, dict):
                for role, token in provider_model_overrides.items():
                    _collect_literal(role, token)
            for role, token in model_overrides.items():
                if isinstance(token, str):
                    _collect_literal(role, token)
        tier_overrides = config.get("tier-overrides")
        if isinstance(tier_overrides, dict):
            for role, token in tier_overrides.items():
                _collect_literal(role, token)
        loader = globals().get("load_roles_config")
        if callable(loader):
            try:
                roles_cfg = loader(_FRAMEWORK_ROOT)
            except Exception:  # noqa: BLE001 - consistency stays fail-soft
                roles_cfg = {}
            roles_map = (
                roles_cfg.get("roles") if isinstance(roles_cfg, dict) else None
            )
            if isinstance(roles_map, dict):
                for role, entry in roles_map.items():
                    if isinstance(entry, dict):
                        _collect_literal(role, entry.get("model"))
        if literal_roles:
            add(
                CHECK_SOURCE_ALLOWLIST_LITERAL_OVERRIDE,
                "explicit static per-role assignment(s) resolve into "
                "allowlist-excluded source(s): "
                f"roles: {', '.join(sorted(literal_roles))}",
                "Review the per-role literals; the allowlist only compiles "
                "source exclusions and does not block explicit role literals.",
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
                ("local", bool(active_local)),
            )
            if active
        ]
        if not decides:
            runtime = "static"
        else:
            runtime = "effective" if effective else "degraded"
        summary_message = (
            f"routing={mode or 'static'}, sources={','.join(sources) or 'none'}, "
            f"runtime={runtime}, pin={pin or 'none'}"
        )
        if allowed is not None:
            summary_message += f" allowlist={','.join(allowed)}"
        add(
            CHECK_SUMMARY,
            summary_message,
            severity=Severity.INFO,
        )

    return findings
