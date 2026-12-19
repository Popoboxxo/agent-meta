"""Tool-domain / manifest consistency checks for ``--validate`` (IC-8).

SPEC ``SPEC-REQOGNILOOM-ACTIVATION-2026-12-07``: the catalog hosts a
``tools.blocked_tools``/``allowed_tools`` surface (no ``tools.allowed``/
``tools.blocked`` any more), roles opt into *tool domains*, and every server
that declares domains must ship a vendored manifest snapshot. These checks make
that contract structural, network-free and secret-free:

==============================  ========  ==============================================
check                           severity  condition
==============================  ========  ==============================================
``mcp.manifest-missing``        ERROR     snapshot absent/unreadable and the server is
                                          referenced by a domain declaration
``mcp.manifest-integrity``      ERROR     snapshot structurally broken (count mismatch,
                                          duplicates, missing prefix, empty version)
``mcp.domain-unknown``          ERROR     declared domain has no manifest tool
``mcp.tool-unknown``            ERROR     ``blocked_tools``/``allowed_tools`` entry not in
                                          the manifest
``mcp.role-domains-missing``    ERROR     role opts into a manifest server but declares
                                          no domains
``mcp.legacy-tool-keys``        WARNING/  catalog entry uses the legacy ``tools.allowed``/
                                ERROR     ``tools.blocked`` (WARNING: legacy-only, a
                                          consumer catalog keeps working; ERROR: both
                                          key forms on one entry are ambiguous)
==============================  ========  ==============================================

Servers without a manifest and without a domain declaration (playwright,
honcho) stay green: the missing-snapshot rule is scoped to domain servers.
"""
from __future__ import annotations

from pathlib import Path

from ..mcp_manifest import (
    ManifestIntegrityError,
    ManifestMissingError,
    domains,
    load_manifest,
    manifest_path,
)
from ..registry_query import load_mcp_registry
from ..roles import load_roles_config
from .report import Finding, Severity

CATALOG_FILE = "config/plugin-catalog.yaml"
ROLES_FILE = "config/role-defaults.yaml"

CHECK_MANIFEST_MISSING = "mcp.manifest-missing"
CHECK_MANIFEST_INTEGRITY = "mcp.manifest-integrity"
CHECK_DOMAIN_UNKNOWN = "mcp.domain-unknown"
CHECK_TOOL_UNKNOWN = "mcp.tool-unknown"
CHECK_ROLE_DOMAINS_MISSING = "mcp.role-domains-missing"
CHECK_LEGACY_TOOL_KEYS = "mcp.legacy-tool-keys"

_LEGACY_TOOL_KEYS = ("allowed", "blocked")


def _as_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value]


def _normalize_role_key(role: object) -> str:
    """Canonical role key for every role lookup in this module (#1593).

    ``role-defaults.yaml`` and the project override maps are hand-written
    config: ``Planner``/``planner`` and ``code_reviewer``/``code-reviewer``
    name the same role. An unnormalized lookup silently drops the override and
    then reports a spurious ``mcp.role-domains-missing`` ERROR.
    """
    return str(role).strip().lower().replace("_", "-")


def _tool_overrides(project_config: dict) -> dict:
    """``mcp-role-tool-overrides`` as a mapping (malformed value -> ``{}``)."""
    overrides = project_config.get("mcp-role-tool-overrides")
    return overrides if isinstance(overrides, dict) else {}


def _tool_overrides_by_role(project_config: dict) -> dict:
    """``mcp-role-tool-overrides`` keyed by canonical role key."""
    return {
        _normalize_role_key(role): servers
        for role, servers in _tool_overrides(project_config).items()
    }


def _role_servers(roles: dict, project_config: dict) -> dict[str, list[str]]:
    """Effective ``mcp-servers`` per role (project override > role default)."""
    raw_overrides = project_config.get("mcp-role-overrides")
    raw_overrides = raw_overrides if isinstance(raw_overrides, dict) else {}
    overrides = {
        _normalize_role_key(role): servers
        for role, servers in raw_overrides.items()
    }
    effective: dict[str, list[str]] = {}
    for role, cfg in roles.items():
        key = _normalize_role_key(role)
        cfg = cfg if isinstance(cfg, dict) else {}
        if key in overrides:
            effective[key] = _as_list(overrides[key])
        else:
            effective[key] = _as_list(cfg.get("mcp-servers"))
    for role, servers in overrides.items():
        effective.setdefault(role, _as_list(servers))
    return effective


def _role_domains(role: str, cfg: dict, project_config: dict) -> dict[str, list[str]]:
    """Effective domain declaration for one role (project override replaces)."""
    declared: dict[str, list[str]] = {}
    cfg = cfg if isinstance(cfg, dict) else {}
    role_domains_cfg = cfg.get("mcp-tool-domains")
    for server, value in (
        role_domains_cfg if isinstance(role_domains_cfg, dict) else {}
    ).items():
        declared[str(server)] = _as_list(value)
    project_overrides = _tool_overrides_by_role(project_config).get(
        _normalize_role_key(role)
    )
    if isinstance(project_overrides, dict):
        for server, value in project_overrides.items():
            declared[str(server)] = _as_list(value)
    return declared


def _all_domain_declarations(
    roles: dict, project_config: dict,
) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Return ``server -> domains`` and ``domain -> role`` (first declarer)."""
    by_server: dict[str, list[str]] = {}
    owner: dict[str, str] = {}
    for role, cfg in roles.items():
        for server, names in _role_domains(role, cfg, project_config).items():
            bucket = by_server.setdefault(server, [])
            for name in names:
                if name not in bucket:
                    bucket.append(name)
                owner.setdefault(name, role)
    for role, servers in _tool_overrides(project_config).items():
        if not isinstance(servers, dict):
            continue
        for server, names in servers.items():
            bucket = by_server.setdefault(str(server), [])
            for name in _as_list(names):
                if name not in bucket:
                    bucket.append(name)
                owner.setdefault(name, str(role))
    return by_server, owner


def check_mcp_tool_domains(
    agent_meta_root: Path, project_config: dict | None = None
) -> list[Finding]:
    """Return the IC-8 manifest/domain findings for the merged catalog + roles."""
    agent_meta_root = Path(agent_meta_root)
    project_config = project_config if isinstance(project_config, dict) else {}
    findings: list[Finding] = []

    registry = load_mcp_registry(
        agent_meta_root, project_config, project_root=agent_meta_root
    )
    if not isinstance(registry, dict):
        registry = {}
    roles_cfg = load_roles_config(agent_meta_root).get("roles", {}) or {}
    roles = roles_cfg if isinstance(roles_cfg, dict) else {}
    roles_by_key = {_normalize_role_key(role): cfg for role, cfg in roles.items()}
    declared_by_server, domain_owner = _all_domain_declarations(roles, project_config)

    # IC-8 ``mcp.legacy-tool-keys`` — the key rename has no silent precedence,
    # but it must not break consumer catalogs either. A legacy-only entry keeps
    # working (WARNING): the three block consumers fall back to ``tools.blocked``
    # and never drop a block. An entry that carries both key forms is ambiguous
    # (union semantics would be surprising), so that is an ERROR.
    for server in sorted(registry):
        entry = registry[server]
        tools = (entry or {}).get("tools") if isinstance(entry, dict) else None
        if not isinstance(tools, dict):
            continue
        legacy = [key for key in _LEGACY_TOOL_KEYS if key in tools]
        if not legacy:
            continue
        ambiguous = [key for key in legacy if f"{key}_tools" in tools]
        if ambiguous:
            old_keys = "/tools.".join(ambiguous)
            new_keys = "/tools.".join(f"{key}_tools" for key in ambiguous)
            findings.append(Finding(
                Severity.ERROR, CHECK_LEGACY_TOOL_KEYS, CATALOG_FILE,
                f"{CHECK_LEGACY_TOOL_KEYS}: server '{server}' mixes "
                f"tools.{old_keys} with tools.{new_keys} — keep only the "
                "suffixed form",
            ))
        else:
            findings.append(Finding(
                Severity.WARNING, CHECK_LEGACY_TOOL_KEYS, CATALOG_FILE,
                f"{CHECK_LEGACY_TOOL_KEYS}: server '{server}' uses the legacy "
                f"tools.{'/tools.'.join(legacy)} — migrate to "
                "tools.allowed_tools/tools.blocked_tools (legacy form still "
                "blocks until 2.1.0)",
            ))

    # Domain servers: declared somewhere, or a snapshot exists on disk.
    domain_servers = sorted(
        set(declared_by_server)
        | {str(server) for server in registry
           if manifest_path(agent_meta_root, str(server)).is_file()}
    )

    manifests: dict[str, dict] = {}
    for server in domain_servers:
        try:
            manifests[server] = load_manifest(agent_meta_root, server)
        except ManifestMissingError as exc:
            findings.append(Finding(
                Severity.ERROR, CHECK_MANIFEST_MISSING, CATALOG_FILE,
                f"{CHECK_MANIFEST_MISSING}: {exc}",
            ))
        except ManifestIntegrityError as exc:
            findings.append(Finding(
                Severity.ERROR, CHECK_MANIFEST_INTEGRITY, CATALOG_FILE,
                f"{CHECK_MANIFEST_INTEGRITY}: {exc}",
            ))

    # IC-8 ``mcp.domain-unknown`` — validated against the live manifest.
    for server, manifest in sorted(manifests.items()):
        known = domains(manifest)
        for domain in declared_by_server.get(server, []):
            if domain in known:
                continue
            role = domain_owner.get(domain, "?")
            findings.append(Finding(
                Severity.ERROR, CHECK_DOMAIN_UNKNOWN, ROLES_FILE,
                f"{CHECK_DOMAIN_UNKNOWN}: role '{role}' declares domain "
                f"'{domain}' for '{server}' — it has no tool in the manifest "
                f"(known: {', '.join(sorted(known))})",
            ))

    # IC-8 ``mcp.tool-unknown`` — the server block may not name ghost tools.
    for server, manifest in sorted(manifests.items()):
        entry = registry.get(server) if isinstance(registry, dict) else None
        tools = (entry or {}).get("tools") if isinstance(entry, dict) else None
        if not isinstance(tools, dict):
            continue
        names = {str(tool["name"]) for tool in manifest.get("tools") or []}
        for key in ("blocked_tools", "allowed_tools"):
            for tool in _as_list(tools.get(key)):
                if tool in names:
                    continue
                findings.append(Finding(
                    Severity.ERROR, CHECK_TOOL_UNKNOWN, CATALOG_FILE,
                    f"{CHECK_TOOL_UNKNOWN}: server '{server}' lists "
                    f"tools.{key} entry '{tool}' — it has no tool with that "
                    "name in the manifest",
                ))

    # IC-8 ``mcp.role-domains-missing`` — no silent full-server fallback.
    for role, servers in sorted(_role_servers(roles, project_config).items()):
        # ``_role_servers`` keys are canonical; resolve the role block the same way.
        declared = _role_domains(role, roles_by_key.get(role) or {}, project_config)
        for server in servers:
            if server in declared:
                continue
            if server not in manifests and server not in declared_by_server:
                continue
            findings.append(Finding(
                Severity.ERROR, CHECK_ROLE_DOMAINS_MISSING, ROLES_FILE,
                f"{CHECK_ROLE_DOMAINS_MISSING}: role '{role}' opts into "
                f"'{server}' but declares no mcp-tool-domains — declare the "
                "domains or drop the server (there is no all-tools fallback)",
            ))

    return findings
