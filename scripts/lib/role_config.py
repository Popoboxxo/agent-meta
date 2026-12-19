"""Role registry loading from ``config/role-defaults.yaml``.

Role-loading responsibility split out of ``roles.py`` (issue #1556): the
cached registry loader (with its legacy ``roles.config.yaml`` /
``roles.config.json`` fallbacks), the identity role map and the
security-critical role lookup. Provider-agnostic by construction. ``roles.py``
re-exports every name for backward compatibility.
"""
from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from .io import _load_yaml_or_json

ROLES_CONFIG = "config/role-defaults.yaml"
_ROLES_CONFIG_LEGACY = "roles.config.yaml"
_ROLES_CONFIG_JSON = "roles.config.json"  # legacy fallback

# Mirrors delegation_syntax._DEFAULT_SECURITY_CRITICAL_ROLES when
# config/role-defaults.yaml carries no tier-override-policy block (issue #346).
_DEFAULT_SECURITY_CRITICAL_ROLES = frozenset({"security-auditor", "code-reviewer"})

# Fallback root for framework config reads in helpers whose public signature
# carries no agent_meta_root (same pattern as config.py/providers.py).
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=None)
def _load_roles_config_cached(agent_meta_root: Path) -> dict:
    """Parse ``config/role-defaults.yaml`` once per ``agent_meta_root``.

    Internal: the returned structure is the cache **object itself** and must
    never leave this module directly (issue #1593-C14). Callers use
    :func:`load_roles_config` (fresh copy) or, on provably read-only hot paths,
    :func:`roles_config_readonly` (the shared object).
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
            "subagent_controls": {},
        }
    return {
        "roles": {k: v for k, v in data.get("roles", {}).items() if not k.startswith("_")},
        "activation_groups": data.get("activation_groups", {}) or {},
        "anti_recursion": data.get("anti_recursion", {}) or {},
        "tier-override-policy": data.get("tier-override-policy", {}) or {},
        "subagent_controls": data.get("subagent_controls", {}) or {},
    }


def _copy_config_value(value):
    """Recursively copy mappings/lists; scalars are immutable and shared."""
    if isinstance(value, dict):
        return {key: _copy_config_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copy_config_value(item) for item in value]
    return value


def roles_config_readonly(agent_meta_root: Path) -> dict:
    """The **shared** cached registry — strictly read-only (issue #1593-C14).

    Hot read-only paths (per-role attribute resolution inside a render loop)
    use this to keep the loader free: it hands out the cache object itself, so
    a full deep copy (~700 us for the 100+ role table) is not paid per lookup.
    Callers MUST NOT mutate the result — that poisons every later reader, the
    exact bug :func:`load_roles_config` now guards against. Anything that might
    change the structure uses :func:`load_roles_config` (a fresh copy).
    """
    return _load_roles_config_cached(agent_meta_root)


def load_roles_config(agent_meta_root: Path) -> dict:
    """Load config/role-defaults.yaml with fallback to legacy paths.

    Cached per ``agent_meta_root`` (process lifetime): the file is read-only
    framework config within a sync run (this loader was re-parsed dozens of
    times per render, dominating wall time in multi-provider integration
    tests). Every call returns a **fresh copy** of the cached structure, so a
    caller that mutates the result (or a nested role entry) can no longer
    corrupt the cache for every later caller (issue #1593-C14). Read-only hot
    loops use :func:`roles_config_readonly` instead.

    Returns a dict with the keys ``roles`` (unchanged, back-compatible),
    ``activation_groups`` (the SPEC Block A single default table, empty when
    absent), ``anti_recursion`` (IC-18 no. 6 reference roles, empty when
    absent), ``tier-override-policy`` (issue #346 guardrails, empty when
    absent) and ``subagent_controls`` (issue #1531 dispatcher metadata, empty
    when absent). Existing readers of ``["roles"]`` are unaffected.
    """
    return _copy_config_value(_load_roles_config_cached(agent_meta_root))


# The public name used to be the ``lru_cache`` wrapper itself, so callers and
# tests invalidate through ``load_roles_config.cache_clear()``. Keep that
# surface (and ``cache_info``) pointing at the real cache.
load_roles_config.cache_clear = _load_roles_config_cached.cache_clear  # type: ignore[attr-defined]
load_roles_config.cache_info = _load_roles_config_cached.cache_info  # type: ignore[attr-defined]


def _security_critical_roles() -> frozenset[str]:
    """Security-critical roles from ``tier-override-policy`` (framework config).

    Project-agnostic read of the same table ``delegation_syntax`` uses; the
    built-in default applies only when the block/list is absent.
    """
    policy = roles_config_readonly(_FRAMEWORK_ROOT).get("tier-override-policy") or {}
    configured = policy.get("security-critical-roles")
    if isinstance(configured, list):
        return frozenset(str(role) for role in configured)
    return _DEFAULT_SECURITY_CRITICAL_ROLES


class ProjectRoleCollision(RuntimeError):
    """A project role key already exists in ``role-defaults`` (D3).

    Project roles are a second source, never an override stage: a shared stem
    is an ERROR, and this exception is the loud path (fail-closed).
    """


def merge_project_role_defaults(
    framework: Mapping[str, Mapping[str, Any]],
    project: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict]:
    """Merge project role metadata into the framework role definitions (IC-4).

    Pure function: copies the top-level mapping (and each entry) so neither
    input is mutated. A project key that already exists in ``framework``
    raises :class:`ProjectRoleCollision` before any insert — it never
    overwrites (D3/B2-a). ``enabled: false`` is kept as metadata here; the
    activation consequence belongs to the active set (IC-5), not to the merge.

    Args:
        framework: ``load_roles_config(...)["roles"]`` of the framework.
        project: ``load_project_roles(...)`` declaration mapping.

    Returns:
        Merged ``{role: entry}`` mapping.

    Raises:
        ProjectRoleCollision: the same role stem exists in both sources.
    """
    merged: dict[str, dict] = {role: dict(entry) for role, entry in framework.items()}
    for role, entry in project.items():
        if role in merged:
            raise ProjectRoleCollision(
                f"project role '{role}' collides with the framework role of the same "
                "stem in config/role-defaults.yaml (project-roles entries cannot "
                "override framework roles, D3/B2-a)"
            )
        merged[role] = dict(entry)
    return merged


def build_role_map(
    agent_meta_root: Path,
    *,
    project_roles: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Build ROLE_MAP dynamically from config/role-defaults.yaml.

    Returns a dict mapping role name → role name (identity mapping).
    All roles listed in config/role-defaults.yaml are included (the legacy
    roles.config.yaml/json fallback is honored by the loader).
    ``project_roles`` (IC-4, #958) adds the project role keys as identity
    entries; a colliding key never overwrites the framework mapping (the
    collision is dropped and reported at the central gate, IC-2).
    ``project_roles=None`` yields exactly the historic return value.
    """
    roles_cfg = roles_config_readonly(agent_meta_root)
    role_map = {role: role for role in roles_cfg["roles"]}
    if project_roles:
        for role in project_roles:
            role_map.setdefault(str(role), str(role))
    return role_map
