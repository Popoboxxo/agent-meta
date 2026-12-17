"""Active-set contract (IC-17): the single, per-sync computed role set.

Delegates to the canonical resolvers in ``roles.py`` (``resolve_activation_gates``,
``is_role_enabled``, ``resolve_active_roles``) -- there is deliberately no second
gate logic here. Additionally detects allowlist entries that a gate silently
dropped (``gate_dropped``) and unknown allowlist entries.

``"project"`` is a reserved ``sources`` value only (project-specific roles are
deferred, Q16); ``known_roles`` equals the ``role-defaults`` roles for now.
All collections are sorted/frozen so serialization is byte-stable.

``raw_roles`` (IC-17 addendum, decision D1) is the sanctioned read model for the
ungated ``config["roles"]`` allowlist: ``None`` when no ``roles:`` key was
supplied or the key holds ``null`` (``roles: null``), else the normalised
``frozenset`` mirror of the allowlist (same input hardening as the activation
path: a non-list/invalid value normalises to the empty set, exactly like
``_detect_gate_drops``/``resolve_active_roles`` see it).
The distinction ``None`` vs. ``frozenset()`` is behaviour-relevant and must be
kept: ``None`` means "no allowlist at all" (default render keeps every
gate-enabled role), an empty set means "the listed allowlist is empty". The
field is the documented source and upper bound for intersection consumers; they
must not read ``config["roles"]`` themselves (QG-13
``active-set.raw-roles-access``).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from .variables import _resolve_orch_mode
from .roles import (
    _emit_warnings,
    is_role_enabled,
    load_roles_config,
    resolve_activation_gates,
    resolve_active_roles,
    _role_matches_patterns,
)


@dataclass(frozen=True)
class GateDrop:
    role: str
    group: str    # activation_groups key, e.g. "developer_tiers"
    reason: str   # e.g. "requires all of [junior-developer, senior-developer]"


@dataclass(frozen=True)
class ActiveSet:
    roles: frozenset
    routable: frozenset
    known_roles: frozenset
    sources: Mapping[str, str]            # role -> framework | platform | project
    gates: Mapping[str, bool]             # activation group -> enabled
    gate_dropped: tuple                   # tuple[GateDrop, ...], sorted
    missing_template: tuple               # tuple[str, ...], sorted
    producers: Mapping[str, frozenset]    # output_contract id -> active roles
    # Sanctioned view of the raw, ungated ``config["roles"]`` allowlist
    # (IC-17 addendum/D1; QG-13 source for intersection consumers). ``None`` =
    # no ``roles:`` key was supplied; ``frozenset()`` = key present but the
    # normalised allowlist is empty. ``None`` and the empty set are NOT
    # interchangeable (see the module docstring).
    raw_roles: Optional[frozenset]

    def has(self, role: str) -> bool:
        return role in self.roles

    def all_active(self, roles: Iterable[str]) -> bool:
        return all(role in self.roles for role in roles)


def _gate_reason(spec: dict) -> str:
    predicate = (spec or {}).get("config_predicate") or {}
    kind = predicate.get("kind")
    if kind == "roles_membership":
        mode = "all" if predicate.get("mode", "any") == "all" else "any"
        members = ", ".join(str(r) for r in predicate.get("roles") or [])
        return f"requires {mode} of [{members}]"
    if kind == "config_flag":
        return f"requires {predicate.get('path', '')} to be enabled"
    return "group disabled by default"


def _detect_gate_drops(roles_cfg: dict, config: dict, gates: dict,
                       known: frozenset) -> list:
    allowlist = config.get("roles")
    if not allowlist:
        return []
    groups_cfg = roles_cfg.get("activation_groups", {}) or {}
    drops = []
    for role in sorted(set(allowlist) & known):
        if is_role_enabled(role, config, gates):
            continue
        for name in sorted(gates):
            if (not gates[name].get("enabled")
                    and _role_matches_patterns(role, gates[name].get("role_patterns") or [])):
                drops.append(GateDrop(role, name, _gate_reason(groups_cfg.get(name) or {})))
                break
    return sorted(drops, key=lambda d: (d.role, d.group))


def compute_active_set(
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
    *,
    warn_sink: Optional[list] = None,
    project_roles: Optional[Mapping[str, Any]] = None,
) -> ActiveSet:
    """Compute the ActiveSet once per sync.

    Project-local roles (#958, IC-5): ``project_root`` is the consumer project
    root, the second role source. ``project_roles`` is the pre-loaded
    ``project-roles:`` declaration (loaded from ``project_root`` when
    ``None``). Declared project roles are ``known`` (no bogus
    ``active-set.unknown-role``), get ``sources[role] == "project"``,
    contribute ``producers`` from ``handoff.output_contract`` and join the
    active set unless ``enabled: false``. A project role dropped at the
    central gate (stem collision, deprecation) is not active — no doubled
    report. The framework template cache (``roles.resolve_template_roles``)
    stays project-free, so consecutive runs with different project configs
    cannot observe a stale active set (R10).
    """
    from .discovery import PROJECT_ROLE_KEY_RE, iter_project_role_templates
    from .frontmatter import PLATFORM_DIR, collect_sources, is_deprecated_template
    from .project_roles import load_project_roles

    # Input hardening: the allowlist is only honoured as a list of str; the
    # orchestrator block only as a dict. Work on a shallow copy so the
    # caller's config is never mutated.
    config = dict(config)
    if config.get("roles") is not None:
        raw = config["roles"]
        config["roles"] = (
            list(raw) if isinstance(raw, list) and all(isinstance(r, str) for r in raw) else []
        )
    raw_roles = frozenset(config["roles"]) if config.get("roles") is not None else None
    if not isinstance(config.get("orchestrator"), dict):
        config["orchestrator"] = {}

    roles_cfg = load_roles_config(agent_meta_root)
    role_defs = roles_cfg.get("roles", {}) or {}
    gates = resolve_activation_gates(agent_meta_root, config)
    platforms = list(config.get("platforms") or [])
    overrides, known_ext_roles = collect_sources(agent_meta_root, platforms)

    # --- Project-local roles: second source, never an override (IC-5) -----
    declared_raw = (
        load_project_roles(project_root)
        if project_roles is None
        else {str(k): v for k, v in dict(project_roles).items()}
    )
    declared: dict[str, Mapping[str, Any]] = {
        role: (entry if isinstance(entry, Mapping) else {})
        for role, entry in declared_raw.items()
        if isinstance(role, str) and PROJECT_ROLE_KEY_RE.fullmatch(role)
    }
    project_templates = []
    if declared or (project_root / ".meta-config" / "agents").exists():
        project_templates, _issues = iter_project_role_templates(
            project_root, declared=declared
        )
    project_names = set(declared) | {tpl.role for tpl in project_templates}
    framework_stems = set(role_defs) | set(overrides) | set(known_ext_roles)
    collided = project_names & framework_stems

    active_project: set[str] = set()
    for tpl in project_templates:
        if tpl.role in collided:
            continue  # dropped at the central gate (D3) — not active
        if declared.get(tpl.role, {}).get("enabled") is False:
            continue  # O8: enabled:false is the only opt-out
        try:
            template_text = tpl.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue  # unreadable template is reported by discovery/consistency
        if is_deprecated_template(template_text):
            continue
        active_project.add(tpl.role)
    project_universe = frozenset(active_project)

    known = frozenset(set(role_defs) | project_names)
    project_defs: dict[str, Mapping[str, Any]] = {
        role: declared.get(role, {}) for role in project_names
    }
    defs: dict[str, Mapping[str, Any]] = {**project_defs, **role_defs}

    layer1 = resolve_active_roles(
        agent_meta_root, config, require_template=False,
        project_universe=project_universe,
    )
    active = resolve_active_roles(
        agent_meta_root, config, require_template=True, warn_sink=warn_sink,
        project_universe=project_universe,
    )
    missing_template = tuple(sorted(set(layer1) - set(active)))

    drops = _detect_gate_drops(roles_cfg, config, gates, known)
    unknown = sorted(set(config.get("roles") or []) - known)
    warnings = {f"active-set.unknown-role: '{r}' is not defined in role-defaults" for r in unknown}
    warnings |= {
        f"active-set.gate-dropped: '{d.role}' dropped by group '{d.group}' ({d.reason})"
        for d in drops
    }
    _emit_warnings(warnings, warn_sink)

    # "project" wins over the platform test: a project role is never a
    # 2-platform file. A colliding stem keeps its framework classification.
    sources = {}
    for role in sorted(known):
        if role in project_names and role not in collided:
            sources[role] = "project"
        elif role in overrides and overrides[role].parent.name == PLATFORM_DIR:
            sources[role] = "platform"
        else:
            sources[role] = "framework"

    # Main-chat skip: in orchestrator.mode "main-chat" the orchestrator is not
    # a dispatch target (same rule as config.py strict-permission scan).
    main_chat = _resolve_orch_mode(config["orchestrator"]) == "main-chat"
    routable = frozenset(
        role for role in active
        if ((defs.get(role) or {}).get("routing") or {}).get("addressability") != "excluded"
        and not (main_chat and role == "orchestrator")
    )

    producers: dict = {}
    for role in active:
        contract = ((defs.get(role) or {}).get("handoff") or {}).get("output_contract")
        if contract:
            producers.setdefault(str(contract), set()).add(role)

    return ActiveSet(
        roles=frozenset(active),
        routable=routable,
        known_roles=known,
        sources=sources,
        gates={name: bool(gates[name]["enabled"]) for name in sorted(gates)},
        gate_dropped=tuple(drops),
        missing_template=missing_template,
        producers={k: frozenset(v) for k, v in sorted(producers.items())},
        raw_roles=raw_roles,
    )


def role_emitted_for_provider(
    role: str,
    active_set: Optional[ActiveSet],
    config: Optional[Mapping],
    provider: str,
) -> bool:
    """Whether *role* is emitted for *provider* by this sync (#1090/D16).

    Single source for the entry-point invariant: a provider-scoped
    ``default_agent`` must name a role the sync actually generates. Two
    independent reasons can make a role absent:

    * the active set does not contain it (``active_set is None`` keeps the
      historical fail-open: no information ⇒ assume emitted), or
    * it is the orchestrator and the effective mode for *provider* is
      ``main-chat`` — the orchestrator agent is deliberately not emitted then.
      The mode precedence is the one resolver
      (``variables._resolve_orch_mode``): provider override first, then the
      global ``orchestrator.mode``/legacy booleans.

    Deliberately provider-agnostic: the only provider input is the data key
    ``orchestrator.provider-overrides.<provider>``, never a name comparison.
    """
    if active_set is not None and role not in active_set.roles:
        return False
    if role != "orchestrator":
        return True
    orch_cfg = (config or {}).get("orchestrator") if isinstance(config, Mapping) else None
    if not isinstance(orch_cfg, Mapping):
        orch_cfg = {}
    overrides = orch_cfg.get("provider-overrides") or {}
    override = overrides.get(provider) if isinstance(overrides, Mapping) else None
    if not isinstance(override, dict):
        override = None
    return _resolve_orch_mode(dict(orch_cfg), override, validate=False) != "main-chat"


def active_set_variables(active: ActiveSet) -> dict:
    """Template variables derived from the ActiveSet (all values are strings)."""
    # PROJECT_SPECIFIC_AGENTS stays owned by config.build_variables.
    variables = {"ACTIVE_ROLES": ",".join(sorted(active.roles))}
    for role in sorted(active.known_roles):
        key = "ROLE_%s_ACTIVE" % role.upper().replace("-", "_")
        variables[key] = "true" if role in active.roles else "false"
    return variables
