"""Model resolution: tier-to-model mapping, routing scope and collectors.

Model-resolution responsibility split out of ``roles.py`` (issue #1556):
abstract tier / legacy alias / source token → model ID, provider
``model-format`` application, the orchestrator routing scope and collector
lists, the orchestrator model pin and the full per-role resolver
(``resolve_model`` / ``_resolve_model_raw``). Provider-agnostic by
construction: every provider difference is read from config data
(``ai-providers.yaml``, ``project.yaml``), never from a provider-name branch.
``roles.py`` re-exports every name for backward compatibility.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .errors import SyncError
from .providers import provider_has_capability
from .role_config import _FRAMEWORK_ROOT, _security_critical_roles, load_roles_config
from .tier_mapping import (
    _KNOWN_TIERS,
    _upgrade_tier,
    clamp_tier_to_range,
    load_tier_presets,
    normalize_bracket_to_preset,
    resolve_bracket,
)

if TYPE_CHECKING:
    from .log import SyncLog

# Source tokens (SPEC-ORCHESTRATOR-MODEL-ROUTING, IC-4; SPEC-local-model-routing,
# IC-1): they select a model collector, they are deliberately NOT tiers.
_SOURCE_TOKENS = frozenset({"free", "preferred", "local"})

# Positive model-source allowlist vocabulary and the ignore key each token
# compiles to (SPEC-model-source-allowlist, IC-1/D1/D2).
_SOURCE_ALLOWLIST_TOKENS: tuple[str, ...] = ("tiers", "free", "preferred", "local")
_ALLOWLIST_SOURCE_IGNORE_KEYS: dict[str, str] = {
    "tiers": "ignore-tiers",
    "free": "ignore-free",
    "preferred": "ignore-preferred",
    "local": "ignore-local",
}

# The only role a model pin applies to and the only role excluded from the
# collector fallback while a pin is set (IC-4).
ORCHESTRATOR_ROLE = "orchestrator"

# Legacy Claude aliases — resolved only when no provider context is available
_CLAUDE_ALIASES = {"haiku", "sonnet", "opus"}


def _mapping_value(mapping: dict, key: str) -> str:
    """Normalize a YAML mapping value to ``str`` (missing/``null``/``false`` → ``""``).

    A provider mapping key may be present with an empty, ``null`` or boolean
    ``false`` value; all of them mean "no model" and must behave exactly like a
    missing key. Without the ``False`` guard a YAML boolean would become the
    truthy string ``"False"`` and be injected as a model ID.
    """
    value = mapping.get(key)
    return "" if value is None or value is False else str(value)


def _resolve_tier_to_model(
    tier_or_alias: str,
    provider: str,
    provider_config: dict,
    project_config: dict | None = None,
    *,
    apply_allowlist: bool = True,
) -> str:
    """Map an abstract tier name (or legacy alias/source token) to a model ID.

    Resolution order:
    0. Source token (``free``/``preferred``/``local``, IC-4/IC-1) → first
       active collector entry; ``free`` prefers the free list, ``preferred``
       the preferred list, each falling back to the other one (free before
       preferred, Q2). ``local`` resolves only from the active local collector
       and never falls back to free/preferred.
    1. Tier name (nano/fast/balanced/powerful/max) → provider model-tiers table
    2. Legacy alias (haiku/sonnet/opus) → provider model-aliases table
    3. Full model ID (e.g. claude-sonnet-5-5) → returned as-is
    4. Empty string → returned as-is (no model field injected)

    Mapping values are normalized to ``str``: a present-but-empty (``""`` or
    YAML ``null``) entry resolves exactly like a missing one. Callers that can
    leak the resulting ``""`` are responsible for warning
    (``model-tier.unmapped`` / ``model-source.unmapped``) so an unmapped tier
    is never silent.
    """
    if not tier_or_alias:
        return ""

    provider_config = provider_config or {}
    pc = provider_config.get(provider, {}) or {}
    model_tiers = pc.get("model-tiers", {}) or {}
    model_aliases = pc.get("model-aliases", {}) or {}

    # 0. Source token: selects a collector, never a tier.
    if tier_or_alias in _SOURCE_TOKENS:
        collectors = resolve_model_collectors(
            provider,
            provider_config,
            project_config or {},
            apply_allowlist=apply_allowlist,
        )
        if tier_or_alias == "local":
            local = _active_collector_models(collectors, "local")
            return local[0] if local else ""
        free = _active_collector_models(collectors, "free")
        preferred = _active_collector_models(collectors, "preferred")
        chain = free + preferred if tier_or_alias == "free" else preferred + free
        return chain[0] if chain else ""

    # 1. Abstract tier
    if tier_or_alias in _KNOWN_TIERS:
        return _mapping_value(model_tiers, tier_or_alias)

    # 2. Legacy alias
    if tier_or_alias in _CLAUDE_ALIASES:
        resolved = _mapping_value(model_aliases, tier_or_alias)
        if resolved:
            return resolved
        # If provider has no alias table (non-Claude), try treating as fast/balanced/powerful
        legacy_tier_map = {"haiku": "fast", "sonnet": "balanced", "opus": "powerful"}
        fallback_tier = legacy_tier_map.get(tier_or_alias, "balanced")
        return _mapping_value(model_tiers, fallback_tier)

    # 3. Full model ID or unknown string — pass through
    return tier_or_alias


def apply_model_format(model: str, provider_config: dict | None, provider: str) -> str:
    """Apply the provider's ``model-format`` template to a resolved model ID once.

    Generic and provider-agnostic: the template is read from config data
    (``provider_config[provider]["model-format"]``, default ``"{model}"``) and
    is never selected by a provider-name branch. Application is **idempotent**:
    when ``model`` already carries the template's literal prefix/suffix it is
    returned unchanged, so the template can never be applied twice and a doubled
    prefix (``kimi-code/kimi-code/*``) cannot leak. An empty model stays empty so
    no ``model:`` field is injected.
    """
    if not model:
        return model
    entry = (provider_config or {}).get(provider) or {}
    template = str(entry.get("model-format") or "{model}")
    if "{model}" not in template:
        return model
    prefix, _, suffix = template.partition("{model}")
    if model.startswith(prefix) and model.endswith(suffix):
        return model
    return f"{prefix}{model}{suffix}"


# ---------------------------------------------------------------------------
# Orchestrator model routing sources (SPEC-ORCHESTRATOR-MODEL-ROUTING, IC-4)
# ---------------------------------------------------------------------------

# Shared scalar routing keys and their defaults (IC-1). Collector lists live in
# the provider scope only and are resolved by resolve_model_collectors().
_ROUTING_SCOPE_DEFAULTS: dict[str, object] = {
    "model": "",
    "model-routing": "static",
    "ignore-tiers": False,
    "ignore-free": False,
    "ignore-preferred": False,
    "ignore-local": False,
    "allow-free-for-security": False,
    "allow-local-for-security": False,
}


def _orchestrator_block(project_config: dict) -> dict:
    block = (project_config or {}).get("orchestrator") or {}
    return block if isinstance(block, dict) else {}


def _provider_orchestrator_scope(project_config: dict, provider: str) -> dict:
    overrides = _orchestrator_block(project_config).get("provider-overrides") or {}
    if not isinstance(overrides, dict):
        return {}
    scope = overrides.get(provider)
    return scope if isinstance(scope, dict) else {}


def resolve_routing_scope(project_config: dict, provider: str) -> dict:
    """Effective routing values for ``provider``.

    Precedence per key (highest to lowest): ``orchestrator.provider-overrides.
    <provider>`` > global ``orchestrator`` > default (``static``, every ignore
    flag ``false``, ``allow-free-for-security`` ``false``, empty pin). A
    provider entry that sets a key explicitly wins, including a ``false`` that
    overrides a global ``true``.
    """
    global_scope = _orchestrator_block(project_config)
    provider_scope = _provider_orchestrator_scope(project_config, provider)
    scope: dict[str, object] = {}
    for key, default in _ROUTING_SCOPE_DEFAULTS.items():
        if key in provider_scope:
            scope[key] = provider_scope[key]
        elif key in global_scope:
            scope[key] = global_scope[key]
        else:
            scope[key] = default
    return scope


def _allowlist_scopes(project_config: object, provider: str) -> tuple[dict, dict]:
    """Return ``(provider_scope, global_scope)`` for the allowlist keys.

    Non-mapping configs/blocks are treated as absent (never raises).
    """
    if not isinstance(project_config, dict):
        return {}, {}
    return (
        _provider_orchestrator_scope(project_config, provider),
        _orchestrator_block(project_config),
    )


def resolve_source_allowlist(project_config: dict, provider: str) -> dict:
    """Return ``{"allowed-sources": list[str] | None, "apply-to-orchestrator": bool}``.

    Per-key precedence: ``orchestrator.provider-overrides.<P>`` >
    ``orchestrator`` > default (SPEC-model-source-allowlist, IC-1).
    ``allowed-sources``: absent/null in both scopes -> ``None`` (unrestricted);
    a provider list REPLACES the global list wholly (no merge). Defensive
    normalization (never raises): non-list value -> ``None``; non-string entries
    dropped; unknown tokens are removed from the effective list (load validation
    owns the error). ``apply-to-orchestrator``: the first scope in which the key
    is present decides; literal boolean keeps its value, any present
    non-boolean -> ``False`` (fail-closed); absent in both scopes -> ``False``.
    """
    provider_scope, global_scope = _allowlist_scopes(project_config, provider)

    if "allowed-sources" in provider_scope:
        raw_allowed = provider_scope.get("allowed-sources")
    elif "allowed-sources" in global_scope:
        raw_allowed = global_scope.get("allowed-sources")
    else:
        raw_allowed = None
    allowed: list[str] | None = None
    if isinstance(raw_allowed, list):
        normalized: list[str] = []
        for entry in raw_allowed:
            if not isinstance(entry, str):
                continue
            if entry not in _SOURCE_ALLOWLIST_TOKENS or entry in normalized:
                continue
            normalized.append(entry)
        allowed = normalized

    if "apply-to-orchestrator" in provider_scope:
        raw_apply = provider_scope.get("apply-to-orchestrator")
        apply_present = True
    elif "apply-to-orchestrator" in global_scope:
        raw_apply = global_scope.get("apply-to-orchestrator")
        apply_present = True
    else:
        raw_apply = None
        apply_present = False
    if apply_present and isinstance(raw_apply, bool):
        apply_to_orchestrator = raw_apply
    else:
        apply_to_orchestrator = False

    return {
        "allowed-sources": allowed,
        "apply-to-orchestrator": apply_to_orchestrator,
    }


def resolve_effective_routing_scope(
    project_config: dict, provider: str, *, apply_allowlist: bool = True
) -> dict:
    """``resolve_routing_scope(...)`` plus compiled allowlist ignore flags.

    With ``apply_allowlist=True`` and ``allowed-sources`` not ``None``, every
    source token not in the list sets its ignore key ``True`` in the returned
    mapping (compile-to-ignore, IC-1/D2). Explicit scope flags stay unchanged;
    :func:`resolve_routing_scope` itself stays untouched (explicit flags only).
    """
    scope = resolve_routing_scope(project_config, provider)
    if not apply_allowlist:
        return scope
    allowed = resolve_source_allowlist(project_config, provider)["allowed-sources"]
    if allowed is None:
        return scope
    effective = dict(scope)
    for token in _SOURCE_ALLOWLIST_TOKENS:
        if token not in allowed:
            effective[_ALLOWLIST_SOURCE_IGNORE_KEYS[token]] = True
    return effective


def _role_apply_allowlist(role: str, project_config: object, provider: str) -> bool:
    """Effective allowlist application for ``role`` (IC-1).

    Worker roles and pool views always apply the allowlist (``True``); the
    orchestrator role applies it only when ``apply-to-orchestrator`` is literal
    ``True`` for ``provider`` (default ``False``, D4).
    """
    if role == ORCHESTRATOR_ROLE:
        return resolve_source_allowlist(project_config or {}, provider)[
            "apply-to-orchestrator"
        ]
    return True


# Local delegation policy defaults (SPEC-local-model-routing, IC-1; D3/D9/D10).
_LOCAL_DELEGATION_MODES = frozenset({"off", "allowlist", "all-workers"})
_LOCAL_DELEGATION_MAX_TASK_SIZES = frozenset({"S", "M"})
_LOCAL_DELEGATION_ON_ZERO_WRITE = frozenset({"block", "escalate"})


def _local_delegation_scopes(
    project_config: object, provider: str
) -> tuple[dict, dict]:
    """Return ``(provider_block, global_block)`` normalized to mappings.

    Non-mapping configs/blocks are treated as absent so the per-key
    precedence falls through to the next scope/default (never raises).
    """
    if not isinstance(project_config, dict):
        return {}, {}
    provider_scope = _provider_orchestrator_scope(project_config, provider)
    global_scope = _orchestrator_block(project_config)
    provider_block = provider_scope.get("local-delegation")
    global_block = global_scope.get("local-delegation")
    return (
        provider_block if isinstance(provider_block, dict) else {},
        global_block if isinstance(global_block, dict) else {},
    )


def resolve_local_delegation(project_config: dict, provider: str) -> dict:
    """Effective ``local-delegation`` policy for ``provider`` (IC-1).

    Per-key precedence: ``orchestrator.provider-overrides.<P>.
    local-delegation`` > global ``orchestrator.local-delegation`` > default
    (``mode=off``, ``allowed-roles=[]``, ``max-task-size=None``,
    ``on-zero-write=block``, ``runtime-instructions=True``). Defensive
    normalization only: malformed/non-mapping blocks or values never raise.

    D10 ``runtime-instructions``: the first scope in which the key is
    present decides; a literal boolean keeps its value, any present
    non-boolean (``"false"``, ``"true"``, 0, 1, null, list, mapping) is
    fail-closed ``False`` without fall-through; absent in both scopes -> True.
    """
    provider_block, global_block = _local_delegation_scopes(
        project_config, provider
    )

    def pick(key: str) -> tuple[bool, object]:
        if key in provider_block:
            return True, provider_block[key]
        if key in global_block:
            return True, global_block[key]
        return False, None

    _, raw_mode = pick("mode")
    mode = (
        raw_mode
        if isinstance(raw_mode, str) and raw_mode in _LOCAL_DELEGATION_MODES
        else "off"
    )

    _, raw_roles = pick("allowed-roles")
    allowed_roles = (
        [role for role in raw_roles if isinstance(role, str)]
        if isinstance(raw_roles, list)
        else []
    )

    _, raw_max_task_size = pick("max-task-size")
    max_task_size = (
        raw_max_task_size
        if isinstance(raw_max_task_size, str)
        and raw_max_task_size in _LOCAL_DELEGATION_MAX_TASK_SIZES
        else None
    )

    _, raw_on_zero_write = pick("on-zero-write")
    on_zero_write = (
        raw_on_zero_write
        if isinstance(raw_on_zero_write, str)
        and raw_on_zero_write in _LOCAL_DELEGATION_ON_ZERO_WRITE
        else "block"
    )

    runtime_present, raw_runtime = pick("runtime-instructions")
    if runtime_present:
        runtime_instructions = (
            raw_runtime if isinstance(raw_runtime, bool) else False
        )
    else:
        runtime_instructions = True

    return {
        "mode": mode,
        "allowed-roles": allowed_roles,
        "max-task-size": max_task_size,
        "on-zero-write": on_zero_write,
        "runtime-instructions": runtime_instructions,
    }


def resolve_local_workers(project_config: dict, provider: str) -> bool:
    """True only when provider-scope ``local-workers`` is literal boolean True.

    Reads only ``orchestrator.provider-overrides.<P>.local-workers`` (global
    placement is a load-time error, IC-3). Defensive normalization: malformed
    or non-mapping blocks and non-boolean values (``"false"``, ``"true"``,
    1, 0, null, list, mapping) yield ``False`` and never raise.
    """
    if not isinstance(project_config, dict):
        return False
    provider_scope = _provider_orchestrator_scope(project_config, provider)
    return provider_scope.get("local-workers") is True


# ---------------------------------------------------------------------------
# D11 spawn-class classification (SPEC-local-model-routing, IC-1 D11)
# ---------------------------------------------------------------------------

# Single-class precedence vocabulary (D11). These constants only name the nine
# spawn classes; limit defaults live in config.py (DEFAULT_SPAWN_LIMITS, IC-2).
_SPAWN_SOURCE_CLASSES: tuple[str, ...] = ("free", "preferred", "local")
_SPAWN_TIER_CLASSES: tuple[str, ...] = (
    "nano",
    "fast",
    "balanced",
    "powerful",
    "max",
    "ultra",
)
_SPAWN_TIER_ALIASES: dict[str, str] = {
    "haiku": "fast",
    "sonnet": "balanced",
    "opus": "powerful",
}
# Documented fallback (never exempt from spawn limits; OQ-A28).
UNCLASSIFIED_SPAWN_CLASS: str = "balanced"


def _spawn_token(value: object) -> str:
    """Normalize a classification token defensively (non-strings -> ``""``)."""
    return value.strip() if isinstance(value, str) else ""


def _spawn_tier_class(token: object) -> str | None:
    """Return the canonical spawn tier class for a tier token/alias, else None."""
    token_str = _spawn_token(token)
    if not token_str:
        return None
    lowered = token_str.lower()
    alias = _SPAWN_TIER_ALIASES.get(lowered)
    if alias:
        return alias
    if lowered in _SPAWN_TIER_CLASSES or lowered in _KNOWN_TIERS:
        return lowered
    return None


def _spawn_static_local_path(
    provider: str, project_config: dict, role: object
) -> bool:
    """True when a static worker path resolves ``role`` to the ``local`` token.

    Mirrors the resolver precedence (``model-override-all.<P>`` > provider/flat
    ``model-overrides`` > ``tier-overrides`` > ``local-workers`` >
    ``role-defaults.<role>.model``) so a non-local explicit override wins over
    ``local-workers`` while a local override token always yields ``local``.
    The orchestrator is never a static worker path (informational only).
    """
    if role == ORCHESTRATOR_ROLE:
        return False
    role_name = _spawn_token(role) or None
    if role_name == ORCHESTRATOR_ROLE:
        return False

    override_all = project_config.get("model-override-all")
    if isinstance(override_all, dict):
        raw_all = override_all.get(provider)
        if raw_all:
            return _spawn_token(raw_all) == "local"

    explicit_override = False
    if role_name:
        model_overrides = project_config.get("model-overrides")
        if isinstance(model_overrides, dict):
            provider_specific = model_overrides.get(provider)
            if isinstance(provider_specific, dict) and role_name in provider_specific:
                token = _spawn_token(provider_specific[role_name])
                if token:
                    return token == "local"
                explicit_override = True
            elif role_name in model_overrides:
                flat_value = model_overrides[role_name]
                if not isinstance(flat_value, dict):
                    token = _spawn_token(flat_value)
                    if token:
                        return token == "local"
                    explicit_override = True

    if role_name and not explicit_override:
        tier_overrides = project_config.get("tier-overrides")
        if isinstance(tier_overrides, dict) and role_name in tier_overrides:
            return _spawn_token(tier_overrides[role_name]) == "local"

    if resolve_local_workers(project_config, provider):
        return True

    if role_name:
        try:
            roles_cfg = load_roles_config(_FRAMEWORK_ROOT)
            entry = (roles_cfg.get("roles") or {}).get(role_name)
            model = entry.get("model") if isinstance(entry, dict) else None
            return _spawn_token(model) == "local"
        except Exception:
            return False
    return False


def _spawn_policy_allows_role(
    provider: str, project_config: dict, role: object
) -> bool:
    """True when the dynamic ``local-delegation`` policy allows ``role``.

    Only used as an explicit-local-path predicate together with a local model
    or source; the configured policy alone never yields ``local``.
    """
    role_name = _spawn_token(role)
    if not role_name or role_name == ORCHESTRATOR_ROLE:
        return False
    try:
        policy = resolve_local_delegation(project_config, provider)
    except Exception:
        return False
    mode = policy.get("mode")
    if mode == "allowlist":
        if role_name not in (policy.get("allowed-roles") or []):
            return False
    elif mode != "all-workers":
        return False
    try:
        if role_name in _security_critical_roles():
            scope = resolve_routing_scope(project_config, provider)
            if not scope.get("allow-local-for-security"):
                return False
    except Exception:
        return False
    return True


def _spawn_active_models(
    provider: str, provider_config: dict, project_config: dict
) -> dict[str, list[str]]:
    """Active collector model IDs per source pool (defensive, empty on errors)."""
    try:
        collectors = resolve_model_collectors(provider, provider_config, project_config)
    except Exception:
        return {pool: [] for pool in _SPAWN_SOURCE_CLASSES}
    active: dict[str, list[str]] = {}
    for pool in _SPAWN_SOURCE_CLASSES:
        try:
            active[pool] = _active_collector_models(collectors, pool)
        except Exception:
            active[pool] = []
    return active


def _spawn_tier_from_model_tiers(
    provider: str, provider_config: dict, model: str
) -> str | None:
    """Highest-cost tier class whose ``model-tiers`` mapping contains ``model``."""
    entry = (provider_config or {}).get(provider)
    if not isinstance(entry, dict):
        return None
    model_tiers = entry.get("model-tiers")
    if not isinstance(model_tiers, dict):
        return None
    candidates = {model}
    try:
        candidates.add(apply_model_format(model, provider_config, provider))
    except Exception:
        pass
    matched: list[str] = []
    for raw_tier in model_tiers:
        if not isinstance(raw_tier, str):
            continue
        tier_class = _spawn_tier_class(raw_tier)
        if tier_class is None:
            continue
        mapped_value = _mapping_value(model_tiers, raw_tier)
        if not mapped_value:
            continue
        mapped_candidates = {mapped_value}
        try:
            mapped_candidates.add(
                apply_model_format(mapped_value, provider_config, provider)
            )
        except Exception:
            pass
        if candidates.intersection(mapped_candidates):
            matched.append(tier_class)
    if not matched:
        return None
    return max(matched, key=_SPAWN_TIER_CLASSES.index)


def classify_spawn_class(
    provider: str,
    provider_config: dict,
    project_config: dict,
    *,
    role: str | None = None,
    model: str | None = None,
    source: str | None = None,
    tier: str | None = None,
) -> str:
    """Classify a worker spawn into one of the nine D11 spawn classes.

    Always returns one of ``local``, ``free``, ``preferred``, ``nano``,
    ``fast``, ``balanced``, ``powerful``, ``max``, ``ultra``; defensive and
    provider-agnostic (no config mutation, no provider-name branch, never
    raises on malformed config/registry/provider args).

    Scope: worker dispatches only. The orchestrator spawn
    (``main_chat -> orchestrator``) is never counted/limited; a result for
    ``role="orchestrator"`` or the provider orchestrator pin is informational
    only, and the orchestrator role is never resolved through static worker
    paths.

    Single-class precedence (first match wins, IC-1 D11):

    1. Explicit local path -> ``local``: ``source == "local"``, a ``local``
       token in ``model``/``tier``, or a static worker path resolving the role
       to ``local`` (``local-workers: true``, ``model-override-all.<P>``,
       ``model-overrides.<P>.<role>``, flat ``model-overrides.<role>``,
       ``tier-overrides.<role>``, ``role-defaults.<role>.model``), or an
       allowed dynamic ``local-delegation`` pick of a local model/source.
       A configured dynamic policy alone never yields ``local``.
    2. Source pool membership -> ``free`` -> ``preferred`` -> ``local``
       (conservative order; source wins over tier).
    3. Tier token / legacy alias (``haiku``/``sonnet``/``opus`` ->
       ``fast``/``balanced``/``powerful``) or ``model-tiers`` mapping (a
       multi-tier model ID resolves to the highest-cost tier
       ``ultra`` > ``max`` > ``powerful`` > ``balanced`` > ``fast`` > ``nano``).
    4. Unclassified -> ``UNCLASSIFIED_SPAWN_CLASS`` (``"balanced"``, never
       exempt).
    """
    try:
        provider_name = provider if isinstance(provider, str) else ""
        providers = provider_config if isinstance(provider_config, dict) else {}
        project = project_config if isinstance(project_config, dict) else {}

        source_token = _spawn_token(source).lower()
        model_token = _spawn_token(model)
        tier_token = _spawn_token(tier)

        # Rule 1: explicit local tokens/gates first (even when the model ID
        # also belongs to another active collector pool).
        if (
            source_token == "local"
            or model_token == "local"
            or tier_token.lower() == "local"
        ):
            return "local"

        if _spawn_static_local_path(provider_name, project, role):
            return "local"

        active_models = _spawn_active_models(provider_name, providers, project)

        if (
            model_token
            and _spawn_policy_allows_role(provider_name, project, role)
            and model_token in (active_models.get("local") or [])
        ):
            return "local"

        # Rule 2: source pool membership, conservative order.
        if model_token:
            formatted = model_token
            try:
                formatted = apply_model_format(model_token, providers, provider_name)
            except Exception:
                formatted = model_token
            candidates = {model_token, formatted}
            for pool in _SPAWN_SOURCE_CLASSES:
                if candidates.intersection(active_models.get(pool) or []):
                    return pool
        if source_token in ("free", "preferred"):
            return source_token
        if model_token.lower() in ("free", "preferred"):
            return model_token.lower()

        # Rule 3: tier token / legacy alias / model-tiers mapping.
        tier_class = _spawn_tier_class(tier_token)
        if tier_class:
            return tier_class
        tier_class = _spawn_tier_class(model_token)
        if tier_class:
            return tier_class
        if model_token:
            mapped = _spawn_tier_from_model_tiers(
                provider_name, providers, model_token
            )
            if mapped:
                return mapped

        # Rule 4: documented unclassified default (never exempt).
        return UNCLASSIFIED_SPAWN_CLASS
    except Exception:
        return UNCLASSIFIED_SPAWN_CLASS


def _normalize_model_choice(entry: object) -> tuple[str, str]:
    """Normalize a ``modelChoice`` (string | ``{model, best_for}``) to a pair."""
    if isinstance(entry, dict):
        model = entry.get("model")
        best_for = entry.get("best_for")
    else:
        model, best_for = entry, None
    return (
        "" if model is None else str(model),
        "" if best_for is None else str(best_for),
    )


def _collector_entries(
    provider: str, provider_config: dict, project_config: dict, key: str
) -> list[dict]:
    """Effective, normalized collector list for ``key`` (``free-models``/...).

    A project list replaces the registry list wholly (explicit wins wholly,
    no append/merge). Every entry is normalized to ``{"model", "best_for"}``
    and passes through :func:`apply_model_format` exactly once.
    """
    provider_scope = _provider_orchestrator_scope(project_config, provider)
    if key in provider_scope:
        raw_entries = provider_scope.get(key)
    else:
        raw_entries = ((provider_config or {}).get(provider) or {}).get(key)
    if not isinstance(raw_entries, list):
        # Wrong types are a load-time validation error (IC-5); the resolver
        # treats them as "no entries" instead of iterating a string/dict.
        raw_entries = []
    entries: list[dict] = []
    for raw_entry in raw_entries:
        model, best_for = _normalize_model_choice(raw_entry)
        entries.append(
            {
                "model": apply_model_format(model, provider_config, provider),
                "best_for": best_for,
            }
        )
    return entries


def resolve_model_collectors(
    provider: str,
    provider_config: dict,
    project_config: dict,
    *,
    apply_allowlist: bool = True,
) -> dict:
    """Resolve the model collectors and ignore flags for ``provider``.

    Returns ``{free: [ModelEntry], preferred: [ModelEntry], local:
    [ModelEntry], ignore: {tiers, free, preferred, local}, allowlist:
    {"allowed": list[str] | None, "excluded": list[str]}}``.
    ``provider_config`` is the loaded provider registry (provider name ->
    entry), ``project_config`` the loaded project config.

    With ``apply_allowlist=True`` the ``ignore`` map holds the effective
    booleans (explicit scope flags OR compiled allowlist exclusions, IC-1/D2)
    and ``allowlist.excluded`` lists the allowlist-excluded tokens in canonical
    order ``tiers, free, preferred, local``. With ``apply_allowlist=False``
    ``ignore`` holds the explicit flags only and ``excluded`` is empty.
    """
    allowed = resolve_source_allowlist(project_config, provider)["allowed-sources"]
    if apply_allowlist:
        scope = resolve_effective_routing_scope(
            project_config, provider, apply_allowlist=True
        )
        excluded = (
            [token for token in _SOURCE_ALLOWLIST_TOKENS if token not in allowed]
            if allowed is not None
            else []
        )
    else:
        scope = resolve_routing_scope(project_config, provider)
        excluded = []
    return {
        "free": _collector_entries(provider, provider_config, project_config, "free-models"),
        "preferred": _collector_entries(
            provider, provider_config, project_config, "preferred-models"
        ),
        "local": _collector_entries(
            provider, provider_config, project_config, "local-models"
        ),
        "ignore": {
            "tiers": bool(scope["ignore-tiers"]),
            "free": bool(scope["ignore-free"]),
            "preferred": bool(scope["ignore-preferred"]),
            "local": bool(scope["ignore-local"]),
        },
        "allowlist": {
            "allowed": allowed,
            "excluded": excluded,
        },
    }


def _mapping_values(block: object) -> set[str]:
    """String values of a mapping block (defensive, empty for non-mappings)."""
    if not isinstance(block, dict):
        return set()
    return {value for value in block.values() if isinstance(value, str) and value}


def _classify_model_source(
    provider: str,
    provider_config: dict,
    project_config: dict,
    model_or_token: object,
) -> str | None:
    """Classify a model ID or token into its routing source class (IC-1).

    * source token (``free``/``preferred``/``local``) -> itself;
    * tier name or legacy alias (``haiku``/``sonnet``/``opus``) -> ``"tiers"``;
    * concrete ID -> membership in the provider pools in conservative order
      ``free`` -> ``preferred`` -> ``local``;
    * else a mapping target in ``model-tiers`` / the active preset /
      ``provider-tier-overrides`` -> ``"tiers"``;
    * else ``None`` (unclassified).

    Defensive and provider-agnostic: never raises, raw pool membership ignores
    ignore flags (the class is a property of the model ID, not of the current
    allowlist/ignore state).
    """
    try:
        if not isinstance(model_or_token, str) or not model_or_token:
            return None
        token = model_or_token
        if token in _SOURCE_TOKENS:
            return token
        if token in _KNOWN_TIERS or token in _CLAUDE_ALIASES:
            return "tiers"

        providers = provider_config if isinstance(provider_config, dict) else {}
        project = project_config if isinstance(project_config, dict) else {}
        candidates = {token}
        try:
            candidates.add(apply_model_format(token, providers, provider))
        except Exception:  # noqa: BLE001 - classification never raises
            pass

        collectors = resolve_model_collectors(
            provider, providers, project, apply_allowlist=False
        )
        for pool in ("free", "preferred", "local"):
            pool_models = {
                entry.get("model")
                for entry in collectors.get(pool) or []
                if isinstance(entry, dict) and entry.get("model")
            }
            if candidates.intersection(pool_models):
                return pool

        registry_entry = providers.get(provider)
        registry_tiers = (
            registry_entry.get("model-tiers")
            if isinstance(registry_entry, dict)
            else None
        )
        pto = project.get("provider-tier-overrides")
        project_tiers = pto.get(provider) if isinstance(pto, dict) else None
        mapping_values: set[str] = set()
        mapping_values |= _mapping_values(registry_tiers)
        mapping_values |= _mapping_values(project_tiers)
        preset_data = _active_preset_data_for(project, _FRAMEWORK_ROOT)
        if isinstance(preset_data, dict):
            mapping_values |= _mapping_values(preset_data.get("tiers"))
            mapping_values |= _mapping_values(preset_data.get("mapping"))
            preset_providers = preset_data.get("providers")
            if isinstance(preset_providers, dict):
                preset_entry = preset_providers.get(provider)
                if isinstance(preset_entry, dict):
                    mapping_values |= _mapping_values(preset_entry.get("tiers"))

        mapped_candidates = set(mapping_values)
        for value in mapping_values:
            try:
                mapped_candidates.add(apply_model_format(value, providers, provider))
            except Exception:  # noqa: BLE001 - classification never raises
                pass
        if candidates.intersection(mapped_candidates):
            return "tiers"
        return None
    except Exception:  # noqa: BLE001 - classification never raises
        return None


def _active_collector_models(collectors: dict, source: str) -> list[str]:
    """Model IDs of an active (not ignored, non-empty) collector list."""
    if (collectors.get("ignore") or {}).get(source):
        return []
    return [
        entry["model"]
        for entry in collectors.get(source) or []
        if entry.get("model")
    ]


def _active_preset_data(project_config: dict) -> dict:
    """Data of the active tier preset (project-local beats the global file)."""
    return _active_preset_data_for(project_config, _FRAMEWORK_ROOT)


def _preset_defines_tiers(preset_data: dict) -> bool:
    """True when a preset carries any tier mapping (new or legacy format)."""
    if not isinstance(preset_data, dict):
        return False
    if preset_data.get("tiers") or preset_data.get("mapping"):
        return True
    provider_entries = preset_data.get("providers")
    if not isinstance(provider_entries, dict):
        return False
    return any(
        isinstance(entry, dict) and bool(entry.get("tiers"))
        for entry in provider_entries.values()
    )


def _framework_preset_fallback_blocked(
    provider: str, provider_config: dict, project_config: dict
) -> bool:
    """True when the active preset's global ``tiers`` must not serve ``provider``.

    An explicitly empty ``model-tiers`` map means "no model IDs" (#1703), so a
    framework preset's Claude-centric global tiers do not apply. A missing key
    and a project-local preset (explicit project choice) keep the fallback.
    """
    entry = (provider_config or {}).get(provider)
    if not isinstance(entry, dict) or "model-tiers" not in entry or entry["model-tiers"]:
        return False
    preset_name = str(project_config.get("tier-preset", "Normal") or "Normal")
    project_presets = project_config.get("tier-presets") or {}
    return not (
        isinstance(project_presets, dict)
        and preset_name.removesuffix(" (SE)") in project_presets
    )


def _tiers_defined(provider: str, provider_config: dict, project_config: dict) -> bool:
    """True when any tier mapping applies to ``provider``, ignoring ``ignore-tiers``."""
    registry_tiers = ((provider_config or {}).get(provider) or {}).get("model-tiers") or {}
    if registry_tiers:
        return True
    preset_data = _active_preset_data(project_config)
    if not _framework_preset_fallback_blocked(provider, provider_config, project_config):
        return _preset_defines_tiers(preset_data)
    preset_entry = (preset_data.get("providers") or {}).get(provider) or {}
    project_tiers = (project_config.get("provider-tier-overrides") or {}).get(provider)
    return bool(preset_entry.get("tiers") or project_tiers)


def has_routing_effective_tiers(
    provider: str,
    provider_config: dict,
    project_config: dict,
    *,
    apply_allowlist: bool = True,
) -> bool:
    """Routing-effective tiers: ``not ignore-tiers`` AND (provider model-tiers
    OR tiers of the active preset, project-local included).

    ``ignore-tiers`` is read from the effective scope (explicit flag OR a
    compiled allowlist exclusion); defaults to the worker view
    (``apply_allowlist=True``). With an explicitly empty ``model-tiers`` map
    only provider-specific preset tiers, a project-local preset or
    ``provider-tier-overrides`` count (#1703).
    """
    scope = resolve_effective_routing_scope(
        project_config, provider, apply_allowlist=apply_allowlist
    )
    if bool(scope["ignore-tiers"]):
        return False
    return _tiers_defined(provider, provider_config, project_config)


def _emit_warning(log: Optional["SyncLog"], message: str) -> None:
    """Emit a resolver warning through ``log`` (or the SyncLog stderr sink)."""
    if log is not None:
        log.warn(message)
        return
    from .log import SyncLog

    SyncLog().warn(message)


def _warn_unmapped_tier(
    log: SyncLog | None, token: str, provider: str, role: str
) -> None:
    """Emit the shared ``model-tier.unmapped`` warning for a tier with no model.

    A tier token that resolves to nothing means no ``model:`` field is
    injected and the agent silently inherits the main-chat model (cost risk),
    so every caller that can leak that empty result reports it here instead.
    """
    _emit_warning(
        log,
        f"model-tier.unmapped: tier '{token}' has no mapping for "
        f"provider '{provider}' (role '{role}')",
    )


def _warn_security_local_blocked(
    log: Optional["SyncLog"], provider: str, role: str
) -> None:
    """Emit the shared ``model-routing.security-local-blocked`` warning."""
    _emit_warning(
        log,
        "model-routing.security-local-blocked: security-critical role "
        f"'{role}' has no local model without allow-local-for-security "
        f"(provider '{provider}')",
    )


def _warn_source_unmapped(
    log: Optional["SyncLog"], token: str, provider: str, role: str
) -> None:
    """Emit the shared ``model-source.unmapped`` warning for a source token."""
    _emit_warning(
        log,
        f"model-source.unmapped: source token '{token}' selects "
        f"no active collector for provider '{provider}' (role '{role}')",
    )


def _collector_fallback(
    provider: str, provider_config: dict, project_config: dict, role: str,
    log: Optional["SyncLog"] = None,
    *, apply_allowlist: bool | None = None,
) -> str:
    """Cost-safe collector fallback when no routing-effective tier exists (IC-4).

    Only called when ``has_routing_effective_tiers()`` is false. The first
    active free entry wins over preferred (Q2); an ignored or empty list is
    skipped (allowlist-excluded sources yield no candidates, no new fallback is
    added). Never returns a model for a pinned orchestrator. A
    security-critical role without ``allow-free-for-security`` stays empty and
    emits ``model-routing.security-free-blocked``. When ``apply_allowlist`` is
    ``None`` the role-aware default applies (workers apply the allowlist, the
    orchestrator depending on ``apply-to-orchestrator``).
    """
    project_config = project_config or {}
    if apply_allowlist is None:
        apply_allowlist = _role_apply_allowlist(role, project_config, provider)
    scope = resolve_effective_routing_scope(
        project_config, provider, apply_allowlist=apply_allowlist
    )
    if role == ORCHESTRATOR_ROLE and scope["model"]:
        return ""

    collectors = resolve_model_collectors(
        provider, provider_config or {}, project_config, apply_allowlist=apply_allowlist
    )
    candidates = _active_collector_models(collectors, "free") + _active_collector_models(
        collectors, "preferred"
    )
    if not candidates:
        return ""
    chosen = candidates[0]

    if role in _security_critical_roles() and not scope["allow-free-for-security"]:
        _emit_warning(
            log,
            "model-routing.security-free-blocked: security-critical role "
            f"'{role}' has no collector fallback without allow-free-for-security",
        )
        return ""
    return chosen


def _resolve_orchestrator_pin(
    role: str,
    project_config: dict,
    provider: str,
    provider_config: dict,
    log: Optional["SyncLog"] = None,
    *,
    apply_allowlist: bool | None = None,
) -> str | None:
    """Stage 0 of the model resolution (IC-4): the orchestrator model pin.

    Returns ``None`` when no pin applies (any worker role, or an empty pin) so
    the caller continues with the normal stages. The effective pin
    (``provider-overrides.<P>.model`` > ``orchestrator.model``) is resolved as a
    tier, legacy alias or concrete model ID, independently of ``ignore-tiers``
    and of the collector fallback, and bypasses ``model-override-all`` /
    ``model-inherit-main-chat``. When the allowlist is applied to the
    orchestrator (``apply-to-orchestrator: true``), a pin into an
    allowlist-excluded source or tier path is rejected.

    Raises :class:`SyncError` when the pin resolves to ``""``
    (``orchestrator-model.unresolved``) or selects an ignored collector or
    allowlist-excluded tier path (``orchestrator-model.ignored-source``). This
    is defense-in-depth for callers outside ``load_config`` (unit tests, admin
    server); the load-time owner of the error codes stays the IC-5 validation.
    """
    if role != ORCHESTRATOR_ROLE:
        return None
    project_config = project_config or {}
    if apply_allowlist is None:
        apply_allowlist = _role_apply_allowlist(role, project_config, provider)
    scope = resolve_effective_routing_scope(
        project_config, provider, apply_allowlist=apply_allowlist
    )
    pin = str(scope.get("model") or "")
    if not pin:
        return None
    provider_config = provider_config or {}

    if pin in _SOURCE_TOKENS:
        collectors = resolve_model_collectors(
            provider, provider_config, project_config,
            apply_allowlist=apply_allowlist,
        )
        if (collectors.get("ignore") or {}).get(pin):
            raise SyncError(
                f"orchestrator-model.ignored-source: orchestrator pin '{pin}' "
                f"selects an ignored collector for provider '{provider}'"
            )
        # Collector entries already carry the provider model-format (IC-4), so
        # no second application is needed on this path.
        resolved = _resolve_tier_to_model(
            pin, provider, provider_config, project_config,
            apply_allowlist=apply_allowlist,
        )
        if not resolved:
            raise SyncError(
                f"orchestrator-model.unresolved: orchestrator pin '{pin}' "
                f"resolves to no model for provider '{provider}'"
            )
        if log:
            log.debug(f"{provider}/{role}", f"Orchestrator pin '{pin}' resolved to: {resolved}")
        return resolved

    # A tier/legacy-alias pin is rejected when the applied allowlist excludes
    # the tier path (explicit ignore-tiers keeps its existing pin behavior).
    if (pin in _KNOWN_TIERS or pin in _CLAUDE_ALIASES) and apply_allowlist:
        allowed = resolve_source_allowlist(project_config, provider)["allowed-sources"]
        if allowed is not None and "tiers" not in allowed:
            raise SyncError(
                f"orchestrator-model.ignored-source: orchestrator pin '{pin}' "
                f"selects an ignored tier source for provider '{provider}'"
            )

    resolved = _resolve_tier_to_model(
        pin, provider, provider_config, project_config,
        apply_allowlist=apply_allowlist,
    )
    if not resolved:
        raise SyncError(
            f"orchestrator-model.unresolved: orchestrator pin '{pin}' resolves "
            f"to no model for provider '{provider}'"
        )
    resolved = apply_model_format(resolved, provider_config, provider)
    if log:
        log.debug(f"{provider}/{role}", f"Orchestrator pin '{pin}' resolved to: {resolved}")
    return resolved


def resolve_model(
    role: str,
    project_config: dict,
    agent_meta_root: Path,
    provider: str = "Claude",
    provider_config: dict | None = None,
    log: Optional["SyncLog"] = None,
) -> str:
    """Resolve the model ID for a role and provider, then apply ``model-format``.

    Thin wrapper around :func:`_resolve_model_raw` that enforces the emission
    contract shared by every provider (config-driven, no provider-name branch):

    * stage 0: the orchestrator model pin (:func:`_resolve_orchestrator_pin`)
      short-circuits every other stage for the orchestrator role;
    * a raw tier token never leaves the resolver — it is routed through the tier
      resolver once (`_resolve_tier_to_model`); a still-unresolvable tier yields
      ``""`` so no ``model:`` field is injected;
    * the provider's ``model-format`` is applied exactly once via
      :func:`apply_model_format`.

    Model-source allowlist application is role-aware: worker roles apply the
    allowlist, the orchestrator role only when ``apply-to-orchestrator`` is true.
    """
    apply_allowlist = _role_apply_allowlist(role, project_config, provider)
    pin_resolved = _resolve_orchestrator_pin(
        role, project_config, provider, provider_config or {}, log,
        apply_allowlist=apply_allowlist,
    )
    if pin_resolved is not None:
        return pin_resolved
    resolved = _resolve_model_raw(
        role, project_config, agent_meta_root,
        provider=provider, provider_config=provider_config, log=log,
    )
    # Under ignore-tiers the raw resolver owes a final value (concrete ID,
    # collector model or "") and the tier re-resolution is skipped (IC-4).
    scope = resolve_effective_routing_scope(
        project_config or {}, provider, apply_allowlist=apply_allowlist
    )
    ignore_tiers = bool(scope["ignore-tiers"])
    if resolved in _KNOWN_TIERS and not ignore_tiers:
        tier_token = resolved
        resolved = _resolve_tier_to_model(
            resolved, provider, provider_config or {}, project_config,
            apply_allowlist=apply_allowlist,
        )
        if resolved in _KNOWN_TIERS:
            _emit_warning(
                log,
                f"model-tier.unmapped: tier '{tier_token}' still resolves to tier "
                f"token '{resolved}' for provider '{provider}' (role '{role}')",
            )
            resolved = ""
        elif not resolved:
            _warn_unmapped_tier(log, tier_token, provider, role)
    return apply_model_format(resolved, provider_config, provider)


def _size_class_of(entry: object) -> str | None:
    """Return a valid ``size_class`` (S, M, L, XL) from a mapping, else None."""
    if not isinstance(entry, dict):
        return None
    size_class = entry.get("size_class")
    if size_class in ("S", "M", "L", "XL"):
        return size_class
    return None


def _size_class_from_routing(routing: object, role: str) -> str | None:
    """Return ``<routing>.roles.<role>.size_class`` or None."""
    if not isinstance(routing, dict):
        return None
    roles = routing.get("roles")
    if not isinstance(roles, dict):
        return None
    return _size_class_of(roles.get(role))


def _role_size_class(
    role: str, project_config: dict, agent_meta_root: Path
) -> str | None:
    """Return the role's task size class from project config or role defaults.

    Precedence: ``routing-overrides.roles.<role>.size_class`` (framework,
    project and skill roles), the deprecated ``routing.roles.<role>.size_class``,
    then ``project-roles.<role>.routing.size_class``, then the framework
    ``config/role-defaults.yaml`` -> ``roles.<role>.routing.size_class``.
    """
    if not isinstance(project_config, dict):
        project_config = {}
    for section in ("routing-overrides", "routing"):
        size_class = _size_class_from_routing(project_config.get(section), role)
        if size_class:
            return size_class
    project_roles = project_config.get("project-roles")
    if isinstance(project_roles, dict):
        info = project_roles.get(role)
        if isinstance(info, dict):
            size_class = _size_class_of(info.get("routing"))
            if size_class:
                return size_class
    entry = (load_roles_config(agent_meta_root).get("roles") or {}).get(role)
    routing = entry.get("routing") if isinstance(entry, dict) else None
    return _size_class_of(routing)


def _model_range_bracket(
    role: str, project_config: dict, agent_meta_root: Path
) -> tuple[str, str] | None:
    """Return the configured ``(min, max)`` tier bracket for ``role`` (IC-3).

    Reads the top-level ``model_range`` block from the project config and the
    role's task size class (see :func:`_role_size_class`). Returns ``None``
    when the policy is absent, the role declares no size class, or the bracket
    for that size is missing or malformed.
    """
    if not isinstance(project_config, dict):
        return None
    if not isinstance(project_config.get("model_range"), dict):
        return None
    size_class = _role_size_class(role, project_config, agent_meta_root)
    return resolve_bracket(project_config, size_class)


def _active_preset_data_for(
    project_config: dict, agent_meta_root: Path
) -> object:
    """Return the preset document for the active preset (project-first)."""
    preset_name = project_config.get("tier-preset", "Normal") or "Normal"
    if preset_name.endswith(" (SE)"):
        preset_name = preset_name.replace(" (SE)", "")
    project_presets = project_config.get("tier-presets") or {}
    if isinstance(project_presets, dict) and preset_name in project_presets:
        return project_presets[preset_name] or {}
    return load_tier_presets(agent_meta_root).get(preset_name, {}) or {}


def _preset_tiers_for_provider(preset_data: dict, provider: str) -> set[str]:
    """Tier names from ``tiers``, ``mapping`` and ``providers.<P>.tiers``."""
    tiers: set[str] = set()
    tiers_map = preset_data.get("tiers")
    if isinstance(tiers_map, dict):
        tiers.update(tiers_map)
    mapping = preset_data.get("mapping")
    if isinstance(mapping, dict):
        tiers.update(mapping)
    provider_entries = preset_data.get("providers")
    if isinstance(provider_entries, dict):
        provider_entry = provider_entries.get(provider)
        if isinstance(provider_entry, dict):
            provider_tiers = provider_entry.get("tiers")
            if isinstance(provider_tiers, dict):
                tiers.update(provider_tiers)
    return tiers


def _model_range_preset_tiers(
    project_config: dict, agent_meta_root: Path, provider: str
) -> set[str]:
    """Tier names available in the active preset for ``provider``.

    Mirrors the active-preset lookup of :func:`_resolve_model_raw` (a
    project-local preset shadows the global file) and includes the
    provider-specific preset entry, so bracket normalization never clamps onto
    a tier the active preset/provider combination cannot resolve.
    """
    project_config = project_config if isinstance(project_config, dict) else {}
    preset_data = _active_preset_data_for(project_config, agent_meta_root)
    if not isinstance(preset_data, dict):
        return set()
    return _preset_tiers_for_provider(preset_data, provider)


def _model_range_clamp_applies(
    role: str,
    tier_or_id: str,
    project_config: dict,
    explicit_override: bool,
    ignore_tiers: bool,
) -> bool:
    """True when the resolved tier is subject to the model_range clamp."""
    if explicit_override or ignore_tiers or tier_or_id not in _KNOWN_TIERS:
        return False
    return role not in (project_config.get("tier-overrides") or {})


def _clamp_tier_by_model_range(
    tier_or_id: str,
    role: str,
    provider: str,
    project_config: dict,
    agent_meta_root: Path,
    log: Optional["SyncLog"],
) -> str:
    """Clamp ``tier_or_id`` into the role's normalized model_range bracket."""
    bracket = _model_range_bracket(role, project_config, agent_meta_root)
    if bracket is None:
        return tier_or_id
    normalized = normalize_bracket_to_preset(
        bracket[0],
        bracket[1],
        _model_range_preset_tiers(project_config, agent_meta_root, provider),
    )
    if normalized is None:
        return tier_or_id
    clamped = clamp_tier_to_range(tier_or_id, normalized[0], normalized[1])
    if log and clamped != tier_or_id:
        log.debug(
            f"{provider}/{role}",
            f"Tier '{tier_or_id}' clamped to '{clamped}' by "
            f"model_range [{normalized[0]}, {normalized[1]}]",
        )
    return clamped


def _resolve_model_raw(
    role: str,
    project_config: dict,
    agent_meta_root: Path,
    provider: str = "Claude",
    provider_config: dict | None = None,
    log: Optional["SyncLog"] = None,
) -> str:
    """Resolve the raw (pre-``model-format``) model ID for a role and provider.

    Resolution order (highest to lowest):
    1. Global override: project_config["model-override-all"][provider] —
       tier/alias/model ID applied to every role of this provider.
    2. Main-chat inheritance: project_config["model-inherit-main-chat"][provider]
       truthy → return "" so inject_model_field() omits the model: field and
       the agent inherits the main-chat model at runtime.
    Stages 1 and 2 are mutually exclusive per provider; validation of that
    constraint happens in scripts/lib/config.py::_validate_config(), not here.
    3. Everything else: per-role overrides, role-defaults, tier-overrides and
       tier presets. Provider-scope ``local-workers: true`` (worker roles only)
       resolves the ``local`` token after model-overrides and before
       role-defaults; explicit per-role model-overrides/tier-overrides still
       win and presets/model_range/SE focus/ignore-tiers are bypassed for that
       path. ``ai-providers.yaml`` ``model-tiers`` is authoritative over
       a preset's *global* ``tiers`` fallback; the active preset's own
       provider-specific ``providers.<P>.tiers`` entry (and any project-local
       preset) still wins as an explicit mapping. An explicitly empty
       ``model-tiers: {}`` disables the framework preset's global fallback
       (#1703): no model ID, unless the project maps one explicitly.
    After the explicit ``tier-overrides`` and before the preset/SE-focus chain
    the resolved tier is clamped into the configured ``model_range`` bracket of
    the role's task size class (:func:`_model_range_bracket`). Bracket bounds
    are normalized inward against the active preset first (P3). The clamp is
    skipped when an explicit override applies, when ``ignore-tiers`` disables
    the tier path, when the tier is a concrete model ID, or when the role has
    no size class/bracket.

    Model-source allowlist application is role-aware: worker roles apply the
    allowlist, the orchestrator role only when ``apply-to-orchestrator`` is true.
    """

    tier_or_id = ""
    explicit_override = False
    # True only when a project config key is present with an empty value
    # (e.g. ``tier-overrides: {role: ""}``) — distinct from "nothing
    # configured", which must stay silent (debug level) for project-added roles.
    explicit_empty = False

    provider_config = provider_config or {}
    project_config = project_config or {}
    apply_allowlist = _role_apply_allowlist(role, project_config, provider)
    scope = resolve_effective_routing_scope(
        project_config, provider, apply_allowlist=apply_allowlist
    )
    ignore_tiers = bool(scope["ignore-tiers"])
    allow_local_for_security = bool(scope.get("allow-local-for-security"))

    # --- Global per-provider "override all" (highest precedence, reversible) ---
    # If ``model-override-all[provider]`` is set (non-empty), EVERY role of that
    # provider is blasted onto this single model. Removing the key (or the whole
    # block) from project.yaml makes sync fall back to the normal per-agent
    # resolution automatically — no per-role cleanup required.
    override_all = project_config.get("model-override-all", {})
    if isinstance(override_all, dict):
        raw_all = override_all.get(provider)
        if raw_all:
            token = str(raw_all)
            if (
                token == "local"
                and role in _security_critical_roles()
                and not allow_local_for_security
            ):
                _warn_security_local_blocked(log, provider, role)
                return ""
            resolved_all = _resolve_tier_to_model(
                token, provider, provider_config, project_config,
                apply_allowlist=apply_allowlist,
            )
            if not resolved_all:
                if token == "local":
                    _warn_source_unmapped(log, token, provider, role)
                else:
                    _warn_unmapped_tier(log, token, provider, role)
            if log:
                log.debug(f"{provider}/{role}", f"GLOBAL override-all for provider '{provider}' (reversible): {resolved_all}")
            return resolved_all

    # model-inherit-main-chat: the agent deliberately gets NO model: field and
    # inherits the main-chat model at runtime. Returning "" is the established
    # mechanism — inject_model_field() omits the model: field for an empty
    # resolved value. Mutually exclusive with model-override-all per provider;
    # that constraint is validated in config.py::_validate_config().
    inherit_main_chat = project_config.get("model-inherit-main-chat", {})
    if isinstance(inherit_main_chat, dict) and inherit_main_chat.get(provider):
        if log:
            log.debug(
                f"{provider}/{role}",
                f"model-inherit-main-chat active for provider '{provider}': omitting model field (inherits main-chat model)",
            )
        return ""

    provider_overrides = project_config.get("model-overrides", {})
    if not isinstance(provider_overrides, dict):
        provider_overrides = {}
    provider_specific = provider_overrides.get(provider, {})
    if isinstance(provider_specific, dict) and role in provider_specific:
        tier_or_id = str(provider_specific[role])
        explicit_override = True
        explicit_empty = not tier_or_id
        if log:
            log.debug(f"{provider}/{role}", f"Model explicitly overriden for provider '{provider}': {tier_or_id}")
    elif role in provider_overrides:
        flat_value = provider_overrides[role]
        if not isinstance(flat_value, dict):  # noqa: SIM102
            if provider_has_capability(
                (provider_config or {}).get(provider), "model-overrides-flat"
            ):
                tier_or_id = str(flat_value)
                explicit_override = True
                explicit_empty = not tier_or_id
                if log:
                    log.debug(f"{provider}/{role}", f"Model explicitly overriden via flat map: {tier_or_id}")

    # 1b. Provider-scope local-workers (D8a, IC-1): every worker role except the
    # orchestrator resolves the active local collector. Inserted after
    # model-overrides and before role-defaults; tier-overrides below still wins
    # and the direct token path bypasses role-defaults, presets, SE focus,
    # ignore-tiers and the model_range clamp. Literal provider-scope boolean
    # True only (global placement is a load-time error, not a resolver input).
    local_workers_path = False
    if (
        not tier_or_id
        and role != ORCHESTRATOR_ROLE
        and resolve_local_workers(project_config, provider)
    ):
        tier_or_id = "local"
        local_workers_path = True

    # 2. Meta default from role-defaults.yaml
    if not tier_or_id:
        roles_cfg = load_roles_config(agent_meta_root)
        tier_or_id = roles_cfg["roles"].get(role, {}).get("model", "")
        if tier_or_id and log:
            log.debug(f"{provider}/{role}", f"Model/Tier from role-defaults: {tier_or_id}")

    # Check if role has an explicit tier override (skip when user already set explicit model-override)
    if not explicit_override:
        tier_overrides = project_config.get("tier-overrides", {})
        if role in tier_overrides:
            tier_or_id = tier_overrides[role]
            explicit_empty = not tier_or_id
            local_workers_path = False
            if log:
                log.debug(f"{provider}/{role}", f"Tier explicitly overridden: {tier_or_id}")

    # If it's not a known tier (concrete model ID, legacy alias or source
    # token), resolve it directly. Legacy aliases keep the model-aliases path
    # independent of ignore-tiers (IC-4 step 3).
    if tier_or_id and tier_or_id not in _KNOWN_TIERS:
        if (
            tier_or_id == "local"
            and role in _security_critical_roles()
            and not allow_local_for_security
        ):
            _warn_security_local_blocked(log, provider, role)
            return ""
        resolved = _resolve_tier_to_model(
            tier_or_id, provider, provider_config, project_config,
            apply_allowlist=apply_allowlist,
        )
        if not resolved:
            # Never a silent "": an empty result here means no model: field is
            # injected and the agent inherits the main-chat model (cost risk).
            if local_workers_path:
                _emit_warning(
                    log,
                    f"local-workers.unresolved: local-workers is enabled for "
                    f"provider '{provider}' but no active local model resolves "
                    f"(role '{role}')",
                )
            elif tier_or_id in _SOURCE_TOKENS:
                _warn_source_unmapped(log, tier_or_id, provider, role)
            else:
                _warn_unmapped_tier(log, tier_or_id, provider, role)
        if log:
            log.debug(f"{provider}/{role}", f"Tier '{tier_or_id}' resolved directly to: {resolved}")
        return resolved

    # 3. model_range clamp (SPEC-model-range-960, IC-3): clamp the resolved
    # tier into the configured bracket of the role's size class. Explicit
    # overrides (model-overrides, tier-overrides) and ignore-tiers always win
    # over the policy; the bracket is normalized inward against the active
    # preset before clamping so the result always exists in the preset (P3).
    if _model_range_clamp_applies(
        role, tier_or_id, project_config, explicit_override, ignore_tiers
    ):
        tier_or_id = _clamp_tier_by_model_range(
            tier_or_id, role, provider, project_config, agent_meta_root, log
        )

    base_tier = tier_or_id

    # 4. ignore-tiers: preset resolution, provider tier overrides and the
    # se-focus upgrade are dropped; the tier token is not resolved (IC-4).
    if ignore_tiers:
        return _collector_fallback(
            provider, provider_config, project_config, role, log,
            apply_allowlist=apply_allowlist,
        )

    # 3. Apply SE Focus and Presets
    preset_name = project_config.get("tier-preset", "Normal") or "Normal"
    se_focus = bool(project_config.get("se-focus", False))
    # Backward compat: old configs may have " (SE)" suffix in tier-preset value
    if preset_name.endswith(" (SE)"):
        se_focus = True
        preset_name = preset_name.replace(" (SE)", "")
    if se_focus and role.startswith("se-"):
        base_tier = _upgrade_tier(base_tier, 1)
        if log:
            log.debug(f"{provider}/{role}", f"SE Focus applied, tier upgraded to: {base_tier}")

    # C1 fix: presets are top-level keys in tier-presets.yaml, not nested under "presets:"
    # Merge: project-local presets (project_config["tier-presets"]) override global ones.
    global_presets = load_tier_presets(agent_meta_root)
    project_presets = project_config.get("tier-presets", {}) or {}

    is_project_local_preset = isinstance(project_presets, dict) and preset_name in project_presets
    if is_project_local_preset:
        preset_data = project_presets[preset_name] or {}
        if log:
            log.debug(f"{provider}/{role}", f"Preset '{preset_name}' resolved from project-local tier-presets")
    else:
        preset_data = global_presets.get(preset_name, {}) or {}

    # --- New format: tiers: {tier → model_id} direct ---
    if "tiers" in preset_data:
        providers_block = preset_data.get("providers")
        provider_entry = (
            providers_block.get(provider) if isinstance(providers_block, dict) else None
        )
        provider_preset_tiers = (
            provider_entry.get("tiers") if isinstance(provider_entry, dict) else None
        ) or {}
        registry_entry = (provider_config or {}).get(provider)
        registry_tiers = (
            registry_entry.get("model-tiers") if isinstance(registry_entry, dict) else None
        ) or {}
        tiers_map = preset_data.get("tiers")
        preset_fallback_tier = (
            tiers_map.get(base_tier, "") if isinstance(tiers_map, dict) else ""
        )
        if _framework_preset_fallback_blocked(provider, provider_config, project_config):
            preset_fallback_tier = ""
        # ai-providers.yaml model-tiers is authoritative over a preset's global
        # tiers fallback (a global preset must not shadow the provider registry).
        # An explicit active mapping still wins: the preset's own provider entry,
        # or the preset's tiers when the preset is project-local. Config-driven —
        # no provider-name branch.
        if is_project_local_preset:
            direct_model = (
                provider_preset_tiers.get(base_tier)
                or preset_fallback_tier
                or registry_tiers.get(base_tier, "")
            )
        else:
            direct_model = (
                provider_preset_tiers.get(base_tier)
                or registry_tiers.get(base_tier, "")
                or preset_fallback_tier
            )
        if direct_model:
            # provider-tier-overrides take priority over preset tiers
            pto = project_config.get("provider-tier-overrides", {})
            if provider in pto and base_tier in pto[provider]:
                resolved = str(pto[provider][base_tier])
                if log:
                    log.debug(f"{provider}/{role}", f"Tier '{base_tier}' explicitly overriden for provider '{provider}': {resolved}")
                return resolved
            if provider_preset_tiers.get(base_tier):
                source = f"provider '{provider}' preset entry"
            elif registry_tiers.get(base_tier) == direct_model:
                source = "ai-providers model-tiers"
            else:
                source = "preset global fallback"
            if log:
                log.debug(f"{provider}/{role}", f"Tier '{base_tier}' resolved from '{source}' ({preset_name}): {direct_model}")
            return direct_model

    # --- Old format: mapping: {tier → tier} + provider model-tiers ---
    preset_matrix = preset_data.get("mapping", {}) or {}

    mapped_tier = preset_matrix.get(base_tier, base_tier)
    if log and mapped_tier != base_tier:
        log.debug(f"{provider}/{role}", f"Tier '{base_tier}' mapped to '{mapped_tier}' via preset '{preset_name}'")

    pto = project_config.get("provider-tier-overrides", {})
    if provider in pto and mapped_tier in pto[provider]:
        resolved = str(pto[provider][mapped_tier])
        if log:
            log.debug(f"{provider}/{role}", f"Tier '{mapped_tier}' explicitly overriden for provider '{provider}': {resolved}")
        return resolved

    # Resolve tier to provider-specific model ID
    resolved = _resolve_tier_to_model(
        mapped_tier, provider, provider_config, project_config,
        apply_allowlist=apply_allowlist,
    )
    if resolved:
        if log:
            log.debug(f"{provider}/{role}", f"Tier '{mapped_tier}' resolved to: {resolved}")
        return resolved

    # Nothing mapped. Without routing-effective tiers the collectors take over
    # (never a silent ""); with tiers effective a single unmapped tier stays ""
    # and is reported instead of silently downgrading to the free pool (IC-4).
    if not has_routing_effective_tiers(
        provider, provider_config, project_config,
        apply_allowlist=apply_allowlist,
    ):
        fallback = _collector_fallback(
            provider, provider_config, project_config, role, log,
            apply_allowlist=apply_allowlist,
        )
        if explicit_override and base_tier and not fallback:
            # An explicit per-role tier that maps to nothing is never silent.
            _warn_unmapped_tier(log, base_tier, provider, role)
        return fallback
    if base_tier:
        _warn_unmapped_tier(log, base_tier, provider, role)
    elif explicit_empty:
        # An explicitly empty tier/model value must not silently mean
        # "inherit the main-chat model".
        _emit_warning(
            log,
            f"model-tier.unmapped: no tier or model configured for provider "
            f"'{provider}' (role '{role}')",
        )
    elif log:
        # Nothing configured at all (e.g. a project-added role without a
        # role-defaults entry): not an unmapped tier, just no routing input.
        log.debug(
            f"{provider}/{role}",
            f"No tier or model configured for provider '{provider}' (role '{role}')",
        )
    return ""
