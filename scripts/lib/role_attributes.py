"""Per-role frontmatter attributes resolved from project config + defaults.

Attribute-resolution responsibility split out of ``roles.py`` (issue #1556):
``permissionMode``, memory scope, temperature, max tokens and steps. Each
resolver follows the same precedence: project override > role-defaults entry >
global default (memory only) > empty string (no field injected).
``roles.py`` re-exports every name for backward compatibility.
"""
from __future__ import annotations

from pathlib import Path

from .role_config import roles_config_readonly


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
    roles_cfg = roles_config_readonly(agent_meta_root)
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
    roles_cfg = roles_config_readonly(agent_meta_root)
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
    roles_cfg = roles_config_readonly(agent_meta_root)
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
        raw = project_overrides[role]
    else:
        roles_cfg = roles_config_readonly(agent_meta_root)
        raw = roles_cfg["roles"].get(role, {}).get("max_tokens")
    # An explicit ``max_tokens: null`` in YAML is None, not "": ``str(None)``
    # would inject the literal ``None`` into the frontmatter (#1593-88).
    return "" if raw is None else str(raw)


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
    roles_cfg = roles_config_readonly(agent_meta_root)
    return roles_cfg["roles"].get(role, {}).get("steps", "")
