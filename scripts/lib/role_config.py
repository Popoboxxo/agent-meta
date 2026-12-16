"""Role registry loading from ``config/role-defaults.yaml``.

Role-loading responsibility split out of ``roles.py`` (issue #1556): the
cached registry loader (with its legacy ``roles.config.yaml`` /
``roles.config.json`` fallbacks), the identity role map and the
security-critical role lookup. Provider-agnostic by construction. ``roles.py``
re-exports every name for backward compatibility.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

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
def load_roles_config(agent_meta_root: Path) -> dict:
    """Load config/role-defaults.yaml with fallback to legacy paths.

    Cached per ``agent_meta_root`` (process lifetime): the file is read-only
    framework config within a sync run and every caller only reads the
    returned dict (this loader was re-parsed dozens of times per render,
    dominating wall time in multi-provider integration tests).

    Returns a dict with the keys ``roles`` (unchanged, back-compatible),
    ``activation_groups`` (the SPEC Block A single default table, empty when
    absent), ``anti_recursion`` (IC-18 no. 6 reference roles, empty when
    absent), ``tier-override-policy`` (issue #346 guardrails, empty when
    absent) and ``subagent_controls`` (issue #1531 dispatcher metadata, empty
    when absent). Existing readers of ``["roles"]`` are unaffected.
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
    """Build ROLE_MAP dynamically from config/role-defaults.yaml.

    Returns a dict mapping role name → role name (identity mapping).
    All roles listed in config/role-defaults.yaml are included (the legacy
    roles.config.yaml/json fallback is honored by the loader).
    """
    roles_cfg = load_roles_config(agent_meta_root)
    return {role: role for role in roles_cfg["roles"]}
