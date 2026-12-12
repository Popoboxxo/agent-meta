"""Roles config loading, activation resolution and model/memory/permissionMode.

Canonical role-activation resolver (SPEC ``dynamic-routing-template-slimming``,
AC A2): ``resolve_activation_gates`` reads the single default table from
``config/role-defaults.yaml::activation_groups``; ``is_role_enabled`` maps a
role to its activation group(s) via ``role_patterns``; ``resolve_active_roles``
produces Layer 1 (gates + project whitelist) and Layer 2 (∩ generatable
templates) deterministically. Provider-agnostic by construction.
"""
from __future__ import annotations

import fnmatch
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .errors import SyncError
from .io import _load_yaml_or_json
from .providers import provider_has_capability

if TYPE_CHECKING:
    from .log import SyncLog

ROLES_CONFIG = "config/role-defaults.yaml"
_ROLES_CONFIG_LEGACY = "roles.config.yaml"
_ROLES_CONFIG_JSON = "roles.config.json"  # legacy fallback

# Abstract tier names defined in role-defaults.yaml
_KNOWN_TIERS = {"nano", "fast", "balanced", "powerful", "max", "ultra"}
_TIER_SEQUENCE = ["nano", "fast", "balanced", "powerful", "max", "ultra"]

# Source tokens (SPEC-ORCHESTRATOR-MODEL-ROUTING, IC-4): they select a model
# collector, they are deliberately NOT tiers.
_SOURCE_TOKENS = frozenset({"free", "preferred"})

# The only role a model pin applies to and the only role excluded from the
# collector fallback while a pin is set (IC-4).
ORCHESTRATOR_ROLE = "orchestrator"

# Mirrors delegation_syntax._DEFAULT_SECURITY_CRITICAL_ROLES when
# config/role-defaults.yaml carries no tier-override-policy block (issue #346).
_DEFAULT_SECURITY_CRITICAL_ROLES = frozenset({"security-auditor", "code-reviewer"})

# Fallback root for framework config reads in helpers whose public signature
# carries no agent_meta_root (same pattern as config.py/providers.py).
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[2]

# Legacy Claude aliases — resolved only when no provider context is available
_CLAUDE_ALIASES = {"haiku", "sonnet", "opus"}

@lru_cache(maxsize=None)
def load_tier_presets(agent_meta_root: Path) -> dict:
    # ponytail: process-lifetime cache — file is framework config, never
    # rewritten mid-run, and every caller only reads the result (never
    # mutates it in place). Cuts ~316 redundant yaml.safe_load() calls per
    # full multi-provider render down to one per unique root (issue #553).
    presets_path = agent_meta_root / "config" / "tier-presets.yaml"
    data, _ = _load_yaml_or_json(presets_path)
    return data or {}

def _upgrade_tier(tier: str, steps: int) -> str:
    if tier not in _TIER_SEQUENCE:
        return tier
    idx = _TIER_SEQUENCE.index(tier)
    new_idx = min(len(_TIER_SEQUENCE) - 1, idx + steps)
    return _TIER_SEQUENCE[new_idx]


@lru_cache(maxsize=None)
def load_roles_config(agent_meta_root: Path) -> dict:
    """Load config/role-defaults.yaml with fallback to legacy paths.

    Cached per ``agent_meta_root`` (process lifetime): the file is read-only
    framework config within a sync run and every caller only reads the
    returned dict (this loader was re-parsed dozens of times per render,
    dominating wall time in multi-provider integration tests).

    Returns a dict with the keys ``roles`` (unchanged, back-compatible),
    ``activation_groups`` (the SPEC Block A single default table, empty when
    absent), ``anti_recursion`` (IC-18 no. 6 reference roles, empty when
    absent) and ``tier-override-policy`` (issue #346 guardrails, empty when
    absent). Existing readers of ``["roles"]`` are unaffected.
    """
    data, _ = _load_yaml_or_json(
        agent_meta_root / ROLES_CONFIG,
        agent_meta_root / _ROLES_CONFIG_LEGACY,
        agent_meta_root / _ROLES_CONFIG_JSON,
    )
    if not data:
        return {
            "roles": {},
            "activation_groups": {},
            "anti_recursion": {},
            "tier-override-policy": {},
        }
    return {
        "roles": {k: v for k, v in data.get("roles", {}).items() if not k.startswith("_")},
        "activation_groups": data.get("activation_groups", {}) or {},
        "anti_recursion": data.get("anti_recursion", {}) or {},
        "tier-override-policy": data.get("tier-override-policy", {}) or {},
    }


def _security_critical_roles() -> frozenset[str]:
    """Security-critical roles from ``tier-override-policy`` (framework config).

    Project-agnostic read of the same table ``delegation_syntax`` uses; the
    built-in default applies only when the block/list is absent.
    """
    policy = load_roles_config(_FRAMEWORK_ROOT).get("tier-override-policy") or {}
    configured = policy.get("security-critical-roles")
    if isinstance(configured, list):
        return frozenset(str(role) for role in configured)
    return _DEFAULT_SECURITY_CRITICAL_ROLES


def build_role_map(agent_meta_root: Path) -> dict[str, str]:
    """Build ROLE_MAP dynamically from roles.config.yaml.

    Returns a dict mapping role name → role name (identity mapping).
    All roles listed in roles.config.yaml are included.
    """
    roles_cfg = load_roles_config(agent_meta_root)
    return {role: role for role in roles_cfg["roles"]}


# ---------------------------------------------------------------------------
# Canonical activation resolver (SPEC dynamic-routing-template-slimming, A2)
# ---------------------------------------------------------------------------

def resolve_dotted(config: dict, path: str) -> object:
    """Resolve a dotted ``a.b.c`` path inside ``config``.

    Returns ``None`` when any segment is missing or an intermediate value is
    not a mapping — callers treat that as "not configured" and fall back to
    the group ``default``.
    """
    node: object = config
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _evaluate_config_predicate(predicate: dict, config: dict, default: bool) -> bool:
    """Evaluate a group ``config_predicate`` against the project config.

    ``kind: config_flag``      → ``bool(resolve_dotted(config, path))``;
                                 missing path → ``default``.
    ``kind: roles_membership`` → ``any``/``all`` over
                                 ``config.get("roles", [])``.
    Unknown/missing kind       → ``default``.
    """
    kind = predicate.get("kind")
    if kind == "config_flag":
        value = resolve_dotted(config, str(predicate.get("path", "")))
        return default if value is None else bool(value)
    if kind == "roles_membership":
        members = set(config.get("roles") or [])
        roles = list(predicate.get("roles") or [])
        if predicate.get("mode", "any") == "all":
            return bool(roles) and all(role in members for role in roles)
        return any(role in members for role in roles)
    return default


def resolve_activation_gates(agent_meta_root: Path, config: dict) -> dict:
    """Resolve every activation group to its effective enable state.

    Single default table: ``role-defaults.yaml::activation_groups.<group>.default``.
    The project ``config`` beats the default (explicitly set value wins).
    Deterministic (groups sorted by name), provider-agnostic — no provider
    branch anywhere.

    Returns ``{group_name: {"enabled": bool, "role_patterns": [str, ...]}}``.
    ``role_patterns`` is carried alongside ``enabled`` so the root-less
    ``is_role_enabled(role, config, gates)`` can map a role to its group
    without reloading the config file.
    """
    groups_cfg = load_roles_config(agent_meta_root).get("activation_groups", {}) or {}
    gates: dict[str, dict] = {}
    for name in sorted(groups_cfg):
        spec = groups_cfg[name] or {}
        predicate = spec.get("config_predicate") or {}
        gates[name] = {
            "enabled": _evaluate_config_predicate(
                predicate, config, bool(spec.get("default", False))
            ),
            "role_patterns": [str(p) for p in (spec.get("role_patterns") or [])],
        }
    return gates


def _role_matches_patterns(role: str, patterns: list[str]) -> bool:
    """Exact-name or glob match (``se-*``) — case-sensitive, OS-independent."""
    return any(fnmatch.fnmatchcase(role, pattern) for pattern in patterns)


def is_role_enabled(role: str, config: dict, gates: dict) -> bool:
    """Return whether ``role`` passes its activation group gate(s).

    ``True`` when ``role`` belongs to no group (via ``role_patterns``) or when
    at least one of its groups is enabled; ``False`` when the role belongs to
    group(s) and all of them are disabled. ``config`` is accepted for
    signature stability — the effective state already lives in ``gates``
    (``config_predicate`` beats ``default``).
    """
    memberships = [
        group
        for group in gates.values()
        if _role_matches_patterns(role, group.get("role_patterns") or [])
    ]
    if not memberships:
        return True
    return any(group.get("enabled", False) for group in memberships)


@lru_cache(maxsize=None)
def _cached_template_roles(agent_meta_root: str, platforms: tuple[str, ...]) -> frozenset[str]:
    """Cached generatable role set for a (root, platforms) pair."""
    from .frontmatter import collect_sources, target_filename

    root = Path(agent_meta_root)
    overrides, _ = collect_sources(root, list(platforms))
    role_map = build_role_map(root)
    return frozenset(role for role in overrides if target_filename(role, role_map))


def resolve_template_roles(agent_meta_root: Path, config: dict) -> set[str]:
    """Return the generatable role set ("Layer 2 universe").

    ``collect_sources(agent_meta_root, platforms)`` minus ``WRAPPER_TEMPLATES``
    (already excluded by ``collect_sources``) minus roles without a ROLE_MAP
    entry — matching the ``target_filename(role, role_map)`` filter of
    ``agents.build_agent_hints``/``build_agent_table``, so routing targets and
    hints/table stay congruent (RVW-27). ``frontmatter`` is imported lazily to
    keep the import graph acyclic; cached per ``(agent_meta_root, platforms)``.
    """
    platforms = tuple(str(p) for p in (config.get("platforms") or []))
    return set(_cached_template_roles(str(agent_meta_root), platforms))


def _emit_warnings(warnings: set[str], warn_sink: list[str] | None) -> None:
    """Emit deterministic (sorted, deduplicated) warnings.

    With a ``warn_sink`` the list is extended in place (deduplicated against
    already-present entries). Without one, the existing ``SyncLog`` fallback
    writes to stderr — no warning is ever swallowed.
    """
    if not warnings:
        return
    ordered = sorted(warnings)
    if warn_sink is not None:
        existing = set(warn_sink)
        warn_sink.extend(w for w in ordered if w not in existing)
        return
    from .log import SyncLog

    log = SyncLog()
    for message in ordered:
        log.warn(message)


def resolve_active_roles(
    agent_meta_root: Path,
    config: dict,
    *,
    require_template: bool = False,
    template_roles: set[str] | None = None,
    warn_sink: list[str] | None = None,
) -> list[str]:
    """Return the sorted active role set.

    Layer 1: activation gates (``resolve_activation_gates``) + optional project
    ``config["roles"]`` whitelist (AND filter). ``variables`` is deliberately
    *not* a gate source — ``config`` is the only one (RVW-14).

    ``require_template=True`` intersects with the generatable role set
    (Layer 2). ``template_roles=None`` is resolved lazily via
    ``resolve_template_roles`` (no ``ValueError`` in the default path, RVW-18);
    ``agent_meta_root`` is a mandatory parameter and there is no ValueError
    branch (RVW-28).

    ``warn_sink``: optional list sink receiving deterministically sorted,
    deduplicated warning strings:
    - ``"active role without template: <role>"``
    - ``"template without role-defaults entry: <role>"``
      (``WRAPPER_TEMPLATES`` excepted)

    Without a sink, the same messages go through ``SyncLog`` (stderr).
    """
    roles_cfg = load_roles_config(agent_meta_root)
    all_roles = roles_cfg.get("roles", {}) or {}
    gates = resolve_activation_gates(agent_meta_root, config)

    whitelist = config.get("roles")
    whitelist_set = set(whitelist) if whitelist is not None else None

    layer1 = [
        role
        for role in sorted(all_roles)
        if is_role_enabled(role, config, gates)
        and (whitelist_set is None or role in whitelist_set)
    ]

    if not require_template:
        return layer1

    if template_roles is None:
        universe = resolve_template_roles(agent_meta_root, config)
    else:
        universe = set(template_roles)

    from .frontmatter import WRAPPER_TEMPLATES

    warnings: set[str] = set()
    for role in layer1:
        if role not in universe:
            warnings.add(f"active role without template: {role}")
    for role in universe:
        if role not in all_roles and role not in WRAPPER_TEMPLATES:
            warnings.add(f"template without role-defaults entry: {role}")

    _emit_warnings(warnings, warn_sink)

    return [role for role in layer1 if role in universe]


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
) -> str:
    """Map an abstract tier name (or legacy alias/source token) to a model ID.

    Resolution order:
    0. Source token (``free``/``preferred``, IC-4) → first active collector
       entry; ``free`` prefers the free list, ``preferred`` the preferred list,
       each falling back to the other one (free before preferred, Q2).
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
        collectors = resolve_model_collectors(provider, provider_config, project_config or {})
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
    "allow-free-for-security": False,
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
    provider: str, provider_config: dict, project_config: dict
) -> dict:
    """Resolve the model collectors and ignore flags for ``provider``.

    Returns ``{free: [ModelEntry], preferred: [ModelEntry], ignore: {tiers,
    free, preferred}}``. ``provider_config`` is the loaded provider registry
    (provider name -> entry), ``project_config`` the loaded project config.
    """
    scope = resolve_routing_scope(project_config, provider)
    return {
        "free": _collector_entries(provider, provider_config, project_config, "free-models"),
        "preferred": _collector_entries(
            provider, provider_config, project_config, "preferred-models"
        ),
        "ignore": {
            "tiers": bool(scope["ignore-tiers"]),
            "free": bool(scope["ignore-free"]),
            "preferred": bool(scope["ignore-preferred"]),
        },
    }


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
    preset_name = (project_config or {}).get("tier-preset", "Normal") or "Normal"
    # Backward compat: old configs may carry the " (SE)" suffix.
    if preset_name.endswith(" (SE)"):
        preset_name = preset_name.replace(" (SE)", "")
    project_presets = (project_config or {}).get("tier-presets") or {}
    if isinstance(project_presets, dict) and preset_name in project_presets:
        return project_presets[preset_name] or {}
    return load_tier_presets(_FRAMEWORK_ROOT).get(preset_name, {}) or {}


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


def has_routing_effective_tiers(
    provider: str, provider_config: dict, project_config: dict
) -> bool:
    """Routing-effective tiers: ``not ignore-tiers`` AND (provider model-tiers
    OR tiers of the active preset, project-local included)."""
    if bool(resolve_routing_scope(project_config, provider)["ignore-tiers"]):
        return False
    registry_tiers = ((provider_config or {}).get(provider) or {}).get("model-tiers") or {}
    if registry_tiers:
        return True
    return _preset_defines_tiers(_active_preset_data(project_config))


def _emit_warning(log: Optional["SyncLog"], message: str) -> None:
    """Emit a resolver warning through ``log`` (or the SyncLog stderr sink)."""
    if log is not None:
        log.warn(message)
    else:
        _emit_warnings({message}, None)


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


def _collector_fallback(
    provider: str, provider_config: dict, project_config: dict, role: str
) -> str:
    """Cost-safe collector fallback when no routing-effective tier exists (IC-4).

    Only called when ``has_routing_effective_tiers()`` is false. The first
    active free entry wins over preferred (Q2); an ignored or empty list is
    skipped. Never returns a model for a pinned orchestrator. A
    security-critical role without ``allow-free-for-security`` stays empty and
    emits ``model-routing.security-free-blocked``.
    """
    project_config = project_config or {}
    scope = resolve_routing_scope(project_config, provider)
    if role == ORCHESTRATOR_ROLE and scope["model"]:
        return ""

    collectors = resolve_model_collectors(provider, provider_config or {}, project_config)
    candidates = _active_collector_models(collectors, "free") + _active_collector_models(
        collectors, "preferred"
    )
    if not candidates:
        return ""
    chosen = candidates[0]

    if role in _security_critical_roles() and not scope["allow-free-for-security"]:
        _emit_warnings(
            {
                "model-routing.security-free-blocked: security-critical role "
                f"'{role}' has no collector fallback without allow-free-for-security"
            },
            None,
        )
        return ""
    return chosen


def _resolve_orchestrator_pin(
    role: str,
    project_config: dict,
    provider: str,
    provider_config: dict,
    log: Optional["SyncLog"] = None,
) -> str | None:
    """Stage 0 of the model resolution (IC-4): the orchestrator model pin.

    Returns ``None`` when no pin applies (any worker role, or an empty pin) so
    the caller continues with the normal stages. The effective pin
    (``provider-overrides.<P>.model`` > ``orchestrator.model``) is resolved as a
    tier, legacy alias or concrete model ID, independently of ``ignore-tiers``
    and of the collector fallback, and bypasses ``model-override-all`` /
    ``model-inherit-main-chat``.

    Raises :class:`SyncError` when the pin resolves to ``""``
    (``orchestrator-model.unresolved``) or selects an ignored collector
    (``orchestrator-model.ignored-source``). This is defense-in-depth for
    callers outside ``load_config`` (unit tests, admin server); the load-time
    owner of the error codes stays the IC-5 validation.
    """
    if role != ORCHESTRATOR_ROLE:
        return None
    project_config = project_config or {}
    pin = str(resolve_routing_scope(project_config, provider).get("model") or "")
    if not pin:
        return None
    provider_config = provider_config or {}

    if pin in _SOURCE_TOKENS:
        collectors = resolve_model_collectors(provider, provider_config, project_config)
        if (collectors.get("ignore") or {}).get(pin):
            raise SyncError(
                f"orchestrator-model.ignored-source: orchestrator pin '{pin}' "
                f"selects an ignored collector for provider '{provider}'"
            )
        # Collector entries already carry the provider model-format (IC-4), so
        # no second application is needed on this path.
        resolved = _resolve_tier_to_model(pin, provider, provider_config, project_config)
        if not resolved:
            raise SyncError(
                f"orchestrator-model.unresolved: orchestrator pin '{pin}' "
                f"resolves to no model for provider '{provider}'"
            )
        if log:
            log.debug(f"{provider}/{role}", f"Orchestrator pin '{pin}' resolved to: {resolved}")
        return resolved

    resolved = _resolve_tier_to_model(pin, provider, provider_config, project_config)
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
    """
    pin_resolved = _resolve_orchestrator_pin(
        role, project_config, provider, provider_config or {}, log
    )
    if pin_resolved is not None:
        return pin_resolved
    resolved = _resolve_model_raw(
        role, project_config, agent_meta_root,
        provider=provider, provider_config=provider_config, log=log,
    )
    # Under ignore-tiers the raw resolver owes a final value (concrete ID,
    # collector model or "") and the tier re-resolution is skipped (IC-4).
    ignore_tiers = bool(resolve_routing_scope(project_config or {}, provider)["ignore-tiers"])
    if resolved in _KNOWN_TIERS and not ignore_tiers:
        tier_token = resolved
        resolved = _resolve_tier_to_model(
            resolved, provider, provider_config or {}, project_config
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
       tier presets. ``ai-providers.yaml`` ``model-tiers`` is authoritative over
       a preset's *global* ``tiers`` fallback; the active preset's own
       provider-specific ``providers.<P>.tiers`` entry (and any project-local
       preset) still wins as an explicit mapping.
    """

    tier_or_id = ""
    explicit_override = False
    # True only when a project config key is present with an empty value
    # (e.g. ``tier-overrides: {role: ""}``) — distinct from "nothing
    # configured", which must stay silent (debug level) for project-added roles.
    explicit_empty = False

    provider_config = provider_config or {}
    ignore_tiers = bool(
        resolve_routing_scope(project_config or {}, provider)["ignore-tiers"]
    )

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
            resolved_all = _resolve_tier_to_model(
                token, provider, provider_config, project_config
            )
            if not resolved_all:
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
    provider_specific = provider_overrides.get(provider, {})
    if isinstance(provider_specific, dict) and role in provider_specific:
        tier_or_id = str(provider_specific[role])
        explicit_override = True
        explicit_empty = not tier_or_id
        if log:
            log.debug(f"{provider}/{role}", f"Model explicitly overriden for provider '{provider}': {tier_or_id}")
    elif isinstance(provider_overrides, dict) and role in provider_overrides:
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
            if log:
                log.debug(f"{provider}/{role}", f"Tier explicitly overridden: {tier_or_id}")

    # If it's not a known tier (concrete model ID, legacy alias or source
    # token), resolve it directly. Legacy aliases keep the model-aliases path
    # independent of ignore-tiers (IC-4 step 3).
    if tier_or_id and tier_or_id not in _KNOWN_TIERS:
        resolved = _resolve_tier_to_model(
            tier_or_id, provider, provider_config, project_config
        )
        if not resolved:
            # Never a silent "": an empty result here means no model: field is
            # injected and the agent inherits the main-chat model (cost risk).
            if tier_or_id in _SOURCE_TOKENS:
                _emit_warning(
                    log,
                    f"model-source.unmapped: source token '{tier_or_id}' selects "
                    f"no active collector for provider '{provider}' (role '{role}')",
                )
            else:
                _warn_unmapped_tier(log, tier_or_id, provider, role)
        if log:
            log.debug(f"{provider}/{role}", f"Tier '{tier_or_id}' resolved directly to: {resolved}")
        return resolved

    base_tier = tier_or_id

    # 4. ignore-tiers: preset resolution, provider tier overrides and the
    # se-focus upgrade are dropped; the tier token is not resolved (IC-4).
    if ignore_tiers:
        return _collector_fallback(provider, provider_config, project_config, role)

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
        provider_preset_tiers = (preset_data.get("providers") or {}).get(provider, {}).get("tiers") or {}
        registry_tiers = (provider_config or {}).get(provider, {}).get("model-tiers") or {}
        preset_fallback_tier = preset_data["tiers"].get(base_tier, "")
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
        mapped_tier, provider, provider_config, project_config
    )
    if resolved:
        if log:
            log.debug(f"{provider}/{role}", f"Tier '{mapped_tier}' resolved to: {resolved}")
        return resolved

    # Nothing mapped. Without routing-effective tiers the collectors take over
    # (never a silent ""); with tiers effective a single unmapped tier stays ""
    # and is reported instead of silently downgrading to the free pool (IC-4).
    if not has_routing_effective_tiers(provider, provider_config, project_config):
        return _collector_fallback(provider, provider_config, project_config, role)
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


def resolve_permission_mode(role: str, project_config: dict, agent_meta_root: Path) -> str:
    """Resolve the permissionMode for a role.

    Precedence (highest to lowest):
    1. Project override: project_config["permission-mode-overrides"][role]
    2. Meta default:     roles.config.yaml roles[role].permission_mode
    3. Empty string:     no permissionMode: field injected
    """
    project_overrides = project_config.get("permission-mode-overrides", {})
    if role in project_overrides:
        return str(project_overrides[role])
    roles_cfg = load_roles_config(agent_meta_root)
    return roles_cfg["roles"].get(role, {}).get("permission_mode", "")


def resolve_memory(role: str, project_config: dict, agent_meta_root: Path) -> str:
    """Resolve the memory scope for a role.

    Precedence (highest to lowest):
    0. memory.enabled == False → always return "" (master kill-switch, overrides all)
    1. Project override: project_config["memory-overrides"][role]
    2. Meta default:     roles.config.yaml roles[role].memory
    3. memory.default_scope if set (global fallback for roles with no memory config)
    4. Empty string:     no memory: field injected

    Backward compatible: if "memory" block is absent, enabled defaults to True.
    """
    # 0. Master kill-switch
    memory_cfg = project_config.get("memory", {})
    if not memory_cfg.get("enabled", True):
        return ""

    # 1. Project override (role-specific)
    project_overrides = project_config.get("memory-overrides", {})
    if role in project_overrides:
        return str(project_overrides[role])

    # 2. Meta default from role-defaults.yaml
    roles_cfg = load_roles_config(agent_meta_root)
    meta_default = roles_cfg["roles"].get(role, {}).get("memory", "")
    if meta_default:
        return meta_default

    # 3. Global default_scope
    default_scope = memory_cfg.get("default_scope", "")
    if default_scope:
        return str(default_scope)

    return ""


def resolve_temperature(role: str, project_config: dict, agent_meta_root: Path) -> str:
    """Resolve the temperature for a role.

    Precedence (highest to lowest):
    1. Project override: project_config["temperature-overrides"][role]
    2. Meta default:     role-defaults.yaml roles[role].temperature
    3. Empty string:     no temperature: field injected
    """
    project_overrides = project_config.get("temperature-overrides", {})
    if role in project_overrides:
        return str(project_overrides[role])
    roles_cfg = load_roles_config(agent_meta_root)
    return roles_cfg["roles"].get(role, {}).get("temperature", "")


def resolve_max_tokens(role: str, project_config: dict, agent_meta_root: Path) -> str:
    """Resolve the max_tokens for a role.

    Precedence (highest to lowest):
    1. Project override: project_config["max-tokens-overrides"][role]
    2. Meta default:     role-defaults.yaml roles[role].max_tokens
    3. Empty string:     no max_tokens: field injected
    """
    project_overrides = project_config.get("max-tokens-overrides", {})
    if role in project_overrides:
        return str(project_overrides[role])
    roles_cfg = load_roles_config(agent_meta_root)
    return str(roles_cfg["roles"].get(role, {}).get("max_tokens", "")) or ""


def resolve_steps(role: str, project_config: dict, agent_meta_root: Path) -> str:
    """Resolve the steps limit for a role.

    Precedence (highest to lowest):
    1. Project override: project_config["steps-overrides"][role]
    2. Meta default:     roles.config.yaml roles[role].steps
    3. Empty string:     no steps: field injected
    """
    project_overrides = project_config.get("steps-overrides", {})
    if role in project_overrides:
        return str(project_overrides[role])
    roles_cfg = load_roles_config(agent_meta_root)
    return roles_cfg["roles"].get(role, {}).get("steps", "")
