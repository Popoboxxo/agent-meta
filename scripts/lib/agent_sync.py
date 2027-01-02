"""Agent sync orchestration: compose, patch, path-rules and provider write-out.

Top I/O-orchestration layer of the agent pipeline (Issue #561 split of
agents.py). sync_agents_for_provider drives generation of every provider's
agent files; composition/patch helpers and MCP-tool resolution live here too.
Imports the neutral frontmatter layer and the provider_transform formatting
layer; heavier peers (mcp, rules, skills, viz, pipelines, roles, ...) are
imported lazily inside functions to avoid load-time import cycles.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .artifact_validate import (
    CHECK,
    resolve_artifact_contract,
    validate_artifact,
    validate_mcp_document,
)
from .consistency.report import Finding, Severity
from .frontmatter import (
    AGENTS_DIR,
    _YAML_AVAILABLE,
    _merge_frontmatter,
    _parse_frontmatter_yaml,
    _strip_frontmatter,
    append_frontmatter_tools,
    collect_sources,
    extract_frontmatter_field,
    target_filename,
)
from .generated_file_drift import (
    UNSAVED,
    log_unsaved_overwrite,
    may_overwrite_user_file,
)
from .io import SyncError, is_absent_gitignored_target, safe_path, write_checked
from .log import SyncLog
from .mcp_manifest import ManifestError
from .registry_query import blocked_tools_of
from .providers import (
    _surface_version_warnings,
    load_provider_capabilities,
    load_providers_config,
    provider_has_capability,
    resolve_providers,
)
from .provider_transform import (
    inject_debug_block,
    transform_agent_content_for_provider,
    wrap_sections_in_xml,
)
from .rule_index import (
    _relative_posix,
    bootstrap_previously_managed,
    cleanup_stale_managed_files,
    read_managed_index,
    write_managed_index,
)
from .variables import (
    render_worker_control_tools,
    strip_inactive_conditional_blocks,
    substitute,
)

if TYPE_CHECKING:
    from .active_set import ActiveSet

# Repository root of this checked-out framework — the activation-gate fallback
# for direct `_should_skip_role()` calls that cannot pass a resolved gate map.
# Every in-tree production caller (`sync_agents_for_provider` and the
# cleanup/preview planner in `sync.py`) now resolves the gate map itself against
# its own `agent_meta_root` and passes it in, so this fallback only serves
# out-of-tree/test callers of the private helper.
_AGENT_META_ROOT_FALLBACK = Path(__file__).resolve().parents[2]

def _tools_can_spawn(tools) -> bool:
    """Return True if a frontmatter `tools` value grants sub-agent spawning.

    Spawning requires the `Agent` or `Task` tool (or a `*` wildcard granting all
    tools). Accepts the value in its raw frontmatter forms: a YAML list, a
    comma/space-separated string, or `*`. Anything else → cannot spawn.
    """
    if tools is None:
        return False
    if isinstance(tools, str):
        if tools.strip() == "*":
            return True
        items = re.split(r"[,\s]+", tools)
    elif isinstance(tools, (list, tuple)):
        if "*" in tools:
            return True
        items = tools
    else:
        return False
    names = {str(i).strip() for i in items if str(i).strip()}
    return "Agent" in names or "Task" in names

def _apply_role_auto_commit_overrides(
    merged_vars: dict, role: str, agent_meta_root: Path, variables: dict,
    *, config: dict | None = None, provider: str | None = None,
    provider_capabilities: dict | None = None, log: SyncLog | None = None,
    guard_off_logged: set[str] | None = None,
) -> bool:
    """Issue #767: narrow AUTO_COMMIT_BLOCK/ENABLED to this role's authority.

    The global values built in ``config._build_core_variables`` default to the
    "direct" authority; each role's merged vars get prose matching its real
    tool capability (direct/delegate/notify/none) instead. Mode "off" always
    wins: AUTO_COMMIT_ENABLED is forced to "false" and the block emptied, so
    the output stays byte-identical to a sync without an auto_commit key.

    Issue #1181 (T8): a normalized direct grant is gated per provider and per
    guard-hook state via ``resolve_commit_grant``. The return value is the
    ``render_bash`` decision; the caller uses it to inject ``Bash`` into the
    frontmatter BEFORE the provider transform (K-12/K-4). Logs are emitted only
    for a grant in an enforcing mode (``auto``/``custom``); under ``suggest``
    both lines stay silent (D20). ``guard_off_logged`` deduplicates the global
    guard-off WARN once per role across all providers (D21).
    """
    from .auto_commit import (
        INVALID_CONFIG_MARKER,
        normalize_authority_overrides,
        render_auto_commit_block,
        resolve_commit_grant,
        role_commit_authority,
    )
    from .hook_state import guard_hook_enabled
    from .providers import provider_hooks_supported

    resolved = variables.get("_AUTO_COMMIT_RESOLVED") or {"mode": "off"}
    invalid = bool(resolved.get(INVALID_CONFIG_MARKER))
    raw_ac = (config or {}).get("auto_commit")
    raw_ac = raw_ac if isinstance(raw_ac, dict) else {}
    guard_on, _guard_invalid = guard_hook_enabled(config or {})

    overrides = resolved.get("authority_overrides")
    granted = overrides.get(role) == "direct" if isinstance(overrides, dict) else False
    if invalid and not granted:
        # config.py's K-13 fail-safe empties the resolved grant map on a
        # semantic violation (guard off / no hooked provider). Recover the
        # normalized grant from the raw project config so the §4.6 WARN stays
        # visible on the very sync that disables the block.
        granted = normalize_authority_overrides(
            raw_ac.get("authority_overrides")).get(role) == "direct"

    if invalid:
        # Issue #1091 fail-safe: the invalid block resolves to "off", but the
        # explicit disabled notice must still render -- on hookless providers
        # it is the only enforcement path. No Bash extension is rendered.
        merged_vars["AUTO_COMMIT_ENABLED"] = "true"
        merged_vars["AUTO_COMMIT_BLOCK"] = render_auto_commit_block(resolved)
        render_bash = False
        authority = role_commit_authority(role, agent_meta_root)
    elif resolved.get("mode", "off") == "off":
        merged_vars["AUTO_COMMIT_ENABLED"] = "false"
        merged_vars["AUTO_COMMIT_BLOCK"] = ""
        render_bash = False
        authority = role_commit_authority(role, agent_meta_root)
    else:
        authority, render_bash = resolve_commit_grant(
            role, resolved, provider_capabilities, agent_meta_root,
            guard_enabled=guard_on,
        )
        merged_vars["AUTO_COMMIT_ENABLED"] = "true"
        merged_vars["AUTO_COMMIT_BLOCK"] = render_auto_commit_block(
            resolved, authority, role=role)

    # D20: under `suggest` (and `off`) the grant is never rendered, so both log
    # lines stay silent. In the fail-safe case the resolved mode is "off"; the
    # raw config mode is the authoritative intent for the enforcement WARN.
    effective_mode = (
        raw_ac.get("mode", "off") if invalid else resolved.get("mode", "off")
    )
    if log is not None and granted and effective_mode in ("auto", "custom"):
        if render_bash:
            log.note(
                f"auto-commit-grant: {role}=direct "
                "(source: auto_commit.authority_overrides; hook-enforced: yes)",
                "",
            )
        elif not guard_on:
            if guard_off_logged is None:
                guard_off_logged = set()
            if role not in guard_off_logged:
                guard_off_logged.add(role)
                log.warn(
                    f"auto-commit-grant: {role}=direct not enforced "
                    "(guard hook disabled: hooks.orchestrator-guard.enabled "
                    "is not true); "
                    f"rendered as {authority} (issue #1181)"
                )
        elif not provider_hooks_supported(provider_capabilities or {}):
            # Spec §4.6: this WARN is for hook-LESS providers only. In the
            # fail-safe branch render_bash is False for EVERY provider, so a
            # verified-hook provider whose fail-safe has another cause (a
            # structural auto_commit violation, or a non-enforcement grant
            # violation such as a bad role name / derived 'none') must not
            # receive a false `has_hooks=false` WARN (review F2).
            log.warn(
                f"auto-commit-grant: {role}=direct not enforced on provider "
                f"'{provider}' (has_hooks=false); "
                f"rendered as {authority} (issue #1181)"
            )
    return render_bash


def resolve_mcp_tools_for_role(
    role: str,
    config: dict,
    agent_meta_root: Path,
    project_root: Path | None = None,
) -> list[str]:
    """Return the namespaced MCP tool names a role may use, e.g. ``mcp__playwright__browser_click``.

    A role opts in via ``mcp-servers:`` in ``config/role-defaults.yaml`` (or
    ``mcp-role-overrides.<role>`` in project.yaml, which wins). Only servers
    that are actually active for the project contribute tools.

    Two server shapes are supported (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07):

    * A server with a vendored manifest expands the role's ``mcp-tool-domains``
      through :func:`mcp_manifest.expand`; the catalog's ``tools.blocked_tools``
      always wins over a domain, and ``mcp-allow-write: false`` keeps the set
      read-only. ``mcp-role-tool-overrides.<role>.<server>`` in project.yaml
      replaces the role's domains.
    * A server without domains (e.g. playwright for e2e-tester) contributes its
      explicit ``tools.allowed_tools`` entries.

    ``tools.blocked_tools`` never leaks into either shape, and the legacy
    ``tools.blocked`` is subtracted the same way (union, SPEC IC-1), so a
    consumer catalog cannot re-open a blocked tool through a domain. A manifest
    problem (missing/inconsistent manifest, unknown domain) raises
    :class:`mcp_manifest.ManifestError` instead of returning a wrong set; the
    sync caller degrades the role to no tools and warns.

    Without this the generated frontmatter lists just the base tools, so a role
    documented as MCP-capable (e2e-tester + playwright) starts a session with
    none of those tools bound (issue #467).
    """
    from .mcp import load_mcp_registry, resolve_active_mcp_servers
    from .mcp_manifest import expand, load_manifest
    from .roles import load_roles_config

    role_cfg = load_roles_config(agent_meta_root)["roles"].get(role, {}) or {}
    overrides = config.get("mcp-role-overrides", {}) or {}
    if role in overrides:
        wanted = overrides.get(role) or []
    else:
        wanted = role_cfg.get("mcp-servers", []) or []
    if isinstance(wanted, str):
        wanted = [wanted]
    if not wanted:
        return []

    project_domains = (config.get("mcp-role-tool-overrides", {}) or {}).get(role) or {}
    role_domains = role_cfg.get("mcp-tool-domains", {}) or {}
    role_allow_write = role_cfg.get("mcp-allow-write", {}) or {}
    role_blocked = role_cfg.get("mcp-blocked-tools", {}) or {}

    registry = load_mcp_registry(agent_meta_root, config, project_root)
    active = set(resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=registry))

    tools: list[str] = []
    for server in wanted:
        if server not in active:
            continue
        server_tools = (registry.get(server, {}) or {}).get("tools", {}) or {}
        # Legacy ``tools.blocked`` still blocks (IC-1): a domain expansion must
        # never bind a tool that a consumer catalog lists under the old key.
        blocked = blocked_tools_of({"tools": server_tools})
        blocked += list(role_blocked.get(server) or [])
        allowed_tools = list(server_tools.get("allowed_tools") or [])
        allow_write = role_allow_write.get(server, True) is not False

        if server in project_domains:
            domains = list(project_domains[server] or [])
        elif server in role_domains:
            domains = list(role_domains[server] or [])
        else:
            domains = None

        if domains is None:
            # No domain declaration: the explicit allow-list is the surface.
            blocked_set = set(blocked)
            allowed_names = [
                tool for tool in allowed_tools if tool not in blocked_set
            ]
        else:
            allowed_names = expand(
                domains, blocked, allowed_tools, allow_write,
                load_manifest(agent_meta_root, server),
            )

        for tool in allowed_names:
            name = f"mcp__{server}__{tool}"
            if name not in tools:
                tools.append(name)
    return tools

_CRITICAL_RULES = [
    "branch-guard",
    "commit-conventions",
    "dod-criteria",
]

def _extract_and_append_critical_footer(
    content: str,
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    provider: str = "Claude",
    *,
    project_root: Path,
) -> str:
    """Append critical rules as a footer to generated agent content.

    Reads critical rule files, substitutes variables, strips frontmatter,
    and appends them as a '## Critical Rules' section at the end.

    Only rules that exist and are active (per rules-preset) are included.

    ``project_root`` is required keyword-only (m1): this is a direct
    ``collect_rule_sources`` seam, so a silent ``agent_meta_root`` fallback
    would resolve project-owned rule sources against the wrong tree. The
    caller always holds the real root.
    """
    from .rules import RuleSource, collect_rule_sources, resolve_rules

    rule_options = resolve_rules(config, agent_meta_root)
    platforms = config.get("platforms", [])
    sources = collect_rule_sources(
        agent_meta_root, platforms, config=config, project_root=project_root,
    )

    # Build a lookup: rule_stem -> rule source
    source_map: dict[str, RuleSource] = {
        Path(source.output_name).stem: source
        for source in sources
        if Path(source.output_name).stem in _CRITICAL_RULES
    }
    footer_sections = _critical_rule_footer_sections(
        source_map, rule_options, variables, log,
    )
    if not footer_sections:
        return content

    footer = "\n\n---\n\n## Critical Rules\n\n" + "\n\n---\n\n".join(footer_sections)
    return content.rstrip() + footer


def _critical_rule_footer_sections(
    source_map: dict,
    rule_options: dict,
    variables: dict,
    log: SyncLog,
) -> list[str]:
    """Render the body sections of the active critical rules in order."""
    footer_sections: list[str] = []
    for rule_name in _CRITICAL_RULES:
        source = source_map.get(rule_name)
        if source is None:
            continue
        body = _critical_rule_body(
            rule_name, source, rule_options.get(rule_name, {}), variables, log,
        )
        if body:
            footer_sections.append(body)
    return footer_sections


def _critical_rule_body(
    rule_name: str,
    source,
    opts: dict,
    variables: dict,
    log: SyncLog,
) -> str:
    """Read, substitute and strip one critical rule body ('' if disabled)."""
    # Skip if rule is disabled via rules-preset
    if opts.get("alwaysApply") is False and opts.get("embed") is False:
        return ""
    try:
        rule_content = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    rel_source = f"rules/{source.layer}/{source.output_name}"
    rule_content = substitute(rule_content, variables, rel_source, log)
    # Strip frontmatter if present
    return _strip_frontmatter(rule_content).strip()

def apply_path_rules(
    content: str,
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    role: str,
    *,
    project_root: Path,
) -> str:
    """Apply path-based contextual rules to agent content.

    Reads `pathRules` from config. Each rule has:
      - path: glob pattern (e.g. "*.py", "scripts/**", "agents/**/*.md")
      - rule: rule file name (stem) to include (e.g. "dod-criteria")
      - agents: optional list of agent roles this rule applies to (default: all)

    Matching rules are read, variables substituted, and appended as
    "## Contextual Rules" section.

    ``project_root`` is required keyword-only (m1), same reason as
    ``_extract_and_append_critical_footer``: a silent fallback here would
    resolve project-owned rule sources against the framework checkout.
    """
    from .rules import RuleSource, collect_rule_sources, resolve_rules

    path_rules = config.get("pathRules", [])
    if not path_rules:
        return content

    # Build rule lookup: stem -> rule source
    platforms = config.get("platforms", [])
    sources = collect_rule_sources(
        agent_meta_root, platforms, config=config, project_root=project_root,
    )
    rule_options = resolve_rules(config, agent_meta_root)
    source_map: dict[str, RuleSource] = {}
    for source in sources:
        rule_stem = Path(source.output_name).stem
        source_map[rule_stem] = source

    matched_sections: list[str] = []
    for rule_def in path_rules:
        section = _path_rule_section(
            rule_def, role, source_map, rule_options, variables, log,
        )
        if section is not None:
            matched_sections.append(section)
    if not matched_sections:
        return content

    footer = "\n\n---\n\n## Contextual Rules\n\n" + "\n\n---\n\n".join(matched_sections)
    return content.rstrip() + footer


def _path_rule_section(
    rule_def: dict,
    role: str,
    source_map: dict,
    rule_options: dict,
    variables: dict,
    log: SyncLog,
) -> str | None:
    """Render one matched path rule section, or None when it does not apply."""
    path_pattern = rule_def.get("path", "")
    rule_name = rule_def.get("rule", "")
    agents = rule_def.get("agents")  # None = all agents

    # Check if rule applies to this agent
    if agents is not None and role not in agents:
        return None

    source = source_map.get(rule_name)
    if source is None:
        log.warning(f"pathRules: rule file '{rule_name}' not found (pattern: '{path_pattern}')")
        return None

    opts = rule_options.get(rule_name, {})
    if opts.get("alwaysApply") is False and opts.get("embed") is False:
        return None

    try:
        rule_content = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        log.warning(f"pathRules: rule file '{rule_name}' unreadable (pattern: '{path_pattern}')")
        return None
    rel_source = f"rules/{source.layer}/{source.output_name}"
    rule_content = substitute(rule_content, variables, rel_source, log)
    body = _strip_frontmatter(rule_content).strip()

    if body:
        return f"### Rule for `{path_pattern}`\n\n{body}"
    return None

def _find_section_bounds(lines: list[str], anchor: str) -> tuple[int, int] | None:
    """Find (start, end) line indices for a section.

    Supports two anchor modes:
    - XML-tag anchor (e.g. '<workflow>'): start = line with opening tag,
      end = line after the matching closing '</tag>' (inclusive of close line).
    - Markdown heading anchor (e.g. '## Don\\'ts'): start = heading line,
      end = first line of next section at same or higher level (exclusive).
    """
    anchor_stripped = anchor.strip()

    # XML-anchor mode: anchor starts with '<' (e.g. '<workflow>')
    if anchor_stripped.startswith("<") and not anchor_stripped.startswith("</"):
        tag = anchor_stripped.strip("<>").strip()
        open_tag = f"<{tag}>"
        close_tag = f"</{tag}>"
        start_idx = None
        # Match only standalone tag lines (tag alone on its line), so inline
        # mentions like "(see `<context>`)" in prose never anchor a section.
        # Mirrors config_audit._STANDALONE_TAG_RE semantics.
        for i, line in enumerate(lines):
            stripped = line.strip()
            if start_idx is None and stripped == open_tag:
                start_idx = i
            elif start_idx is not None and stripped == close_tag:
                return (start_idx, i + 1)
        return None  # tag not found or unclosed

    anchor_level = len(anchor_stripped) - len(anchor_stripped.lstrip("#"))

    start_idx = None
    for i, line in enumerate(lines):
        if line.rstrip() == anchor_stripped:
            start_idx = i
            break

    if start_idx is None:
        return None

    in_fence = False
    for i in range(start_idx + 1, len(lines)):
        line = lines[i]
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            if level <= anchor_level:
                return (start_idx, i)

    return (start_idx, len(lines))

def _dominant_newline(lines: list[str]) -> str:
    """Return the majority line-ending style ('\\r\\n' or '\\n') of a splitlines(keepends=True) list."""
    crlf_count = sum(1 for line in lines if line.endswith("\r\n"))
    lf_count = sum(1 for line in lines if line.endswith("\n") and not line.endswith("\r\n"))
    return "\r\n" if crlf_count > lf_count else "\n"

def _patch_append_after(content: str, anchor: str, patch_content: str,
                        log: SyncLog, source_label: str) -> str:
    """Insert patch_content after the section identified by anchor."""
    lines = content.splitlines(keepends=True)
    bounds = _find_section_bounds(lines, anchor)
    if bounds is None:
        log.warning(f"Composition patch 'append-after': anchor '{anchor}' not found in {source_label}")
        return content
    _, end_idx = bounds
    nl = _dominant_newline(lines)
    normalized_patch = patch_content.replace("\r\n", "\n").rstrip("\n").replace("\n", nl)
    patch_lines = (nl + nl + normalized_patch + nl + nl).splitlines(keepends=True)
    result_lines = lines[:end_idx] + patch_lines + lines[end_idx:]
    return "".join(result_lines)

def _patch_replace(content: str, anchor: str, patch_content: str,
                   log: SyncLog, source_label: str) -> str:
    """Replace the entire section identified by anchor with patch_content."""
    lines = content.splitlines(keepends=True)
    bounds = _find_section_bounds(lines, anchor)
    if bounds is None:
        log.warning(f"Composition patch 'replace': anchor '{anchor}' not found in {source_label}")
        return content
    start_idx, end_idx = bounds
    nl = _dominant_newline(lines)
    normalized_patch = patch_content.replace("\r\n", "\n").rstrip("\n").replace("\n", nl)
    patch_lines = (normalized_patch + nl).splitlines(keepends=True)
    result_lines = lines[:start_idx] + patch_lines + lines[end_idx:]
    return "".join(result_lines)

def _patch_delete(content: str, anchor: str, log: SyncLog, source_label: str) -> str:
    """Delete the entire section identified by anchor."""
    lines = content.splitlines(keepends=True)
    bounds = _find_section_bounds(lines, anchor)
    if bounds is None:
        log.warning(f"Composition patch 'delete': anchor '{anchor}' not found in {source_label}")
        return content
    start_idx, end_idx = bounds
    # Also remove leading blank line before section if present
    trim_start = start_idx
    if trim_start > 0 and lines[trim_start - 1].strip() == "":
        trim_start -= 1
    result_lines = lines[:trim_start] + lines[end_idx:]
    return "".join(result_lines)

def apply_patch(content: str, patch: dict, log: SyncLog, source_label: str) -> str:
    """Apply a single composition patch to content."""
    op = patch.get("op", "")
    anchor = patch.get("anchor", "")
    patch_content = patch.get("content", "")

    if op == "append":
        lines = content.splitlines(keepends=True)
        nl = _dominant_newline(lines)
        normalized_patch = patch_content.replace("\r\n", "\n").rstrip("\n").replace("\n", nl)
        return content.rstrip("\n").rstrip("\r") + nl + nl + normalized_patch + nl
    elif op == "append-after":
        return _patch_append_after(content, anchor, patch_content, log, source_label)
    elif op == "replace":
        return _patch_replace(content, anchor, patch_content, log, source_label)
    elif op == "delete":
        return _patch_delete(content, anchor, log, source_label)
    else:
        log.warning(f"Composition: unknown patch op '{op}' in {source_label}")
        return content

def compose_agent(
    base_path: Path,
    override_content: str,
    log: SyncLog,
) -> str:
    """Load base template, apply patches from override frontmatter, merge frontmatter.

    Returns the composed document ready for variable substitution.
    """
    if not _YAML_AVAILABLE:
        raise SyncError(
            "PyYAML is required to compose agents (extends/patches). "
            "Install it with: pip install pyyaml"
        )

    if not base_path.exists():
        log.warning(f"Composition: base template not found: {base_path}")
        return override_content

    base_content = base_path.read_text(encoding="utf-8")
    override_fm = _parse_frontmatter_yaml(override_content)
    patches = override_fm.get("patches") or []

    # Start from base, apply each patch
    result = base_content
    source_label = base_path.name
    for patch in patches:
        result = apply_patch(result, patch, log, source_label)

    # Merge frontmatter: override fields win over base fields
    result = _merge_frontmatter(result, override_fm)

    return result

def _resolve_sync_targets(
    provider: str,
    provider_config: dict,
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    dry_run: bool,
    log: SyncLog,
) -> tuple[dict | None, dict, dict, Path]:
    """Resolve provider entry, role map, source overrides and target dir.

    ``pc`` is ``None`` when the provider is unknown (the caller aborts this
    provider's agent sync). Creating the target dir is part of resolution
    and skipped in dry-run.

    This is the single call site of the agent pipeline that carries the
    project context (#958, IC-2/IC-4/IC-7): the loaded ``project-roles``
    declaration and ``project_root`` are handed to the central source gate
    and to the role map, so a project role flows through the same rendering
    chain as a framework role. Framework callers without project roles keep
    the byte-identical result (Z6/AC-1).
    """
    from .project_roles import load_project_roles
    from .roles import build_role_map

    pc = provider_config.get(provider)
    if not pc:
        log.warning(f"Unknown provider '{provider}' — skipping agent sync")
        return None, None, None, None

    project_roles = load_project_roles(project_root)
    role_map = build_role_map(agent_meta_root, project_roles=project_roles)
    platforms = config.get('platforms', [])
    overrides, _ = collect_sources(
        agent_meta_root, platforms, log=log,
        project_root=project_root, project_roles=project_roles,
    )
    target_dir = project_root / pc['agents_dir']

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
    return pc, role_map, overrides, target_dir


# Git-sentinel scope (issue #1307, Task 1). On providers with the
# ``hook-agent-id`` capability the guard discards a leading sentinel on the
# main thread, so a pure ``gh`` call does not need one — the extra comment line
# breaks user allow rules such as ``Bash(gh issue *)``. Providers WITHOUT that
# capability keep today's text verbatim (Strict-Mode needs the sentinel on
# every Bash call). These are module constants so the two render paths cannot
# drift apart; the leading space on the scope value is intentional (inline
# after a sentence, so the empty case stays byte-identical).
_GIT_SENTINEL_SCOPE_WITH_HOOK_AGENT_ID = (
    " Exception: for Bash calls that run only `gh` (no `git` in the call), "
    "do NOT add the sentinel line — it is not needed for `gh`, and the extra "
    "line makes allow rules such as `Bash(gh issue *)` not match. Run such "
    "`gh` calls as their own Bash call; never mix `gh` and `git` in one call. "
    "Every call that runs `git` keeps the sentinel as its first line."
)
_GIT_SENTINEL_SCOPE_WITHOUT_HOOK_AGENT_ID = ""
_GIT_SENTINEL_BASH_RULE_WITH_HOOK_AGENT_ID = (
    "`git` calls always prefixed with `#agent-meta:agent=git` as the first "
    "line, `gh`-only calls without it (see workflow step 0)"
)
_GIT_SENTINEL_BASH_RULE_WITHOUT_HOOK_AGENT_ID = (
    "always prefixed with `#agent-meta:agent=git` as the first line "
    "(see workflow step 0)"
)
# #1335 (Task 1, IC-5): with BOTH payload capabilities the harness is the
# authoritative role source, so the rendered git agent needs no sentinel at
# all (variant C). Exact spec literals — do not reword. Capability-derived
# only: no provider name, no new attribution mechanism.
_GIT_SENTINEL_SCOPE_WITH_BOTH_CAPS = (
    " On providers whose hook payload carries a harness-set agent identity, the `git` role "
    "is taken from that payload — do NOT add a sentinel comment to any Bash call: a "
    "comment-only first line is a separate sub-command and can prevent narrow allow rules "
    "such as `Bash(git status *)` from matching. Destructive-operation, branch and "
    "auto-commit-scope checks still apply."
)
_GIT_SENTINEL_BASH_RULE_WITH_BOTH_CAPS = (
    "`git` and `gh` calls without a sentinel line "
    "(role comes from the hook payload; see workflow step 0)"
)


# Merge gate hook claim (SPEC-merge-policy-783, IC-10). Exact spec literals —
# do not reword. Capability-derived only: no provider name, no I/O.
_MERGE_GATE_CLAIM_ENFORCED = (
    "enforced by the orchestrator guard for attributed agent calls"
)
_MERGE_GATE_CLAIM_CONVENTION_ONLY = (
    "prompt-level convention only, no verified hook wiring"
)


def _merge_gate_claim_vars(pc: dict) -> dict[str, str]:
    """Resolve the merge-gate claim text for one provider.

    Pure function driven only by the ``merge-gate-hook`` capability — no
    provider names, no I/O. Absent capability is an explicit ``False``
    (fail-safe), yielding the convention-only claim. Consumed by
    :func:`_build_provider_vars`.
    """
    if provider_has_capability(pc, "merge-gate-hook"):
        return {"MERGE_GATE_CLAIM": _MERGE_GATE_CLAIM_ENFORCED}
    return {"MERGE_GATE_CLAIM": _MERGE_GATE_CLAIM_CONVENTION_ONLY}


def _git_sentinel_scope_vars(pc: dict) -> dict:
    """Resolve the two inline git-sentinel texts for one provider.

    Pure function driven only by the two ``hook-*`` capabilities — no provider
    names, no I/O. Three variants (SPEC-1335 IC-5): A (neither capability)
    keeps today's text verbatim, B (``hook-agent-id`` only) keeps the #1307
    gh-exception verbatim, C (both capabilities) uses the exact C literals.
    Consumed by :func:`_build_provider_vars`; asserted verbatim by the
    A/B/C regression tests.
    """
    if (provider_has_capability(pc, "hook-agent-id")
            and provider_has_capability(pc, "hook-role-field")):
        return {
            "GIT_SENTINEL_SCOPE_BLOCK": _GIT_SENTINEL_SCOPE_WITH_BOTH_CAPS,
            "GIT_SENTINEL_BASH_RULE": _GIT_SENTINEL_BASH_RULE_WITH_BOTH_CAPS,
        }
    if provider_has_capability(pc, "hook-agent-id"):
        return {
            "GIT_SENTINEL_SCOPE_BLOCK": _GIT_SENTINEL_SCOPE_WITH_HOOK_AGENT_ID,
            "GIT_SENTINEL_BASH_RULE": _GIT_SENTINEL_BASH_RULE_WITH_HOOK_AGENT_ID,
        }
    return {
        "GIT_SENTINEL_SCOPE_BLOCK": _GIT_SENTINEL_SCOPE_WITHOUT_HOOK_AGENT_ID,
        "GIT_SENTINEL_BASH_RULE": _GIT_SENTINEL_BASH_RULE_WITHOUT_HOOK_AGENT_ID,
    }


#: Orchestrator keys that actually drive the model-routing render state
#: (SPEC-ORCHESTRATOR-MODEL-ROUTING, IC-6). A config without any of them keeps
#: the historic render byte-identical (AC-1), so the seam merges nothing.
_MODEL_ROUTING_DRIVER_KEYS = frozenset({
    "model-routing",
    "model",
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "free-models",
    "preferred-models",
    "ignore-local",
    "allow-local-for-security",
    "local-models",
    "local-workers",
    "local-delegation",
    "allowed-sources",
    "apply-to-orchestrator",
})

#: Local-routing subset (D1/D3/D8/D10). Any of these in ANY declared scope
#: drives the provider-effective merge for every provider; D10 adds no key
#: (``local-delegation`` already covers ``runtime-instructions``) and D11
#: spawn limits are global base variables (no provider routing flags).
_LOCAL_ROUTING_DRIVER_KEYS = frozenset({
    "ignore-local",
    "allow-local-for-security",
    "local-models",
    "local-workers",
    "local-delegation",
})


def _model_routing_driven(config: dict, provider: str) -> bool:
    """Whether ``config`` drives routing/collectors for ``provider``.

    Provider-agnostic and data-only. The legacy seam stays unchanged: the
    global ``orchestrator`` block or the provider's ``provider-overrides``
    entry names at least one routing key. Local routing additionally drives
    the merge when ANY scope declares a local signal (one of the five local
    driver keys in ``orchestrator`` or in any ``provider-overrides.<P>``
    block) or when the provider has a static local worker assignment (the
    orchestrator-only pin is excluded). Every provider then receives its own
    provider-effective ``_model_routing_flags``; a provider without local
    configuration gets false/empty values, never a project-wide leak. D11
    spawn limits are global base variables and deliberately do not drive this
    seam. Absent keys (the historic default) stay unmerged so an unwired
    project renders exactly the old bytes.
    """
    from .variables import _has_static_local_assignment

    project_config = config if isinstance(config, dict) else {}
    orchestrator = project_config.get("orchestrator")
    if not isinstance(orchestrator, dict):
        return _has_static_local_assignment(provider, {}, project_config)
    overrides = orchestrator.get("provider-overrides")
    provider_scope = overrides.get(provider) if isinstance(overrides, dict) else None
    if any(
        isinstance(block, dict) and _MODEL_ROUTING_DRIVER_KEYS.intersection(block)
        for block in (orchestrator, provider_scope)
    ):
        return True
    if isinstance(overrides, dict):
        for scope in overrides.values():
            if (
                isinstance(scope, dict)
                and _LOCAL_ROUTING_DRIVER_KEYS.intersection(scope)
            ):
                return True
    return bool(_has_static_local_assignment(provider, {}, project_config))


def _build_provider_vars(
    pc: dict,
    provider: str,
    variables: dict,
    agent_meta_root: Path,
    config: dict | None = None,
    *,
    active_set,
) -> dict:
    """Merge provider-specific variables (extension paths, snippets dir,
    parallel patterns, etc.) over the global variables dict.

    ``config`` (optional, Feature A) is the loaded project.yaml dict — when
    given, the per-provider subagent-permission bundle (flags AND
    ``SUBAGENT_PERMISSIONS_BLOCK``, M2) is resolved here so agent generation
    sees the provider-correct policy even when called directly without the
    sync-pipeline pre-merge. Omitting ``config`` keeps the historic behavior
    (the bundle, if any, is inherited from ``variables``).

    ``active_set`` is the per-sync ActiveSet (IC-17), required keyword: the
    effective-topology seam must see exactly the same set the emission side
    used (AC-30), so it is never resolved or defaulted here.
    """
    from .delegation_syntax import DelegationSyntaxEngine
    from .intent_routing import resolve_routing_detail_path
    from .pipelines import resolve_rating_path, resolve_selections_path
    from .provider_transform import _shell_grant_active

    _ds_engine = DelegationSyntaxEngine(config_dir=agent_meta_root / "config")
    file_based = _ds_engine.has_file_based_agents(provider)
    _provider_caps = load_provider_capabilities(agent_meta_root).get(provider) or {}
    # SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19 (IC-2 / O4): per-provider
    # messaging/worker-control capability, read once from the data registry.
    # Missing/empty key -> empty list -> both gates fail-safe false. No
    # provider-name branch, no hook coupling.
    _declared_wc = _provider_caps.get("worker_control_tools")
    _provider_worker_tools = (
        [t for t in _declared_wc if isinstance(t, str) and t]
        if isinstance(_declared_wc, list) else []
    )
    # Ask-user surface (issue #1113, IC-1/IC-2; #1767 shared default): the
    # native tool name/limit and the directive block come from the shared
    # provider-data seam -- never a provider literal. A missing entry keeps
    # the fail-safe fallback-only defaults.
    from .ask_user_render import ask_user_render_vars

    _ask_user_vars = ask_user_render_vars(agent_meta_root, provider)
    _selections_path = resolve_selections_path(pc, provider)
    _rating_path = resolve_rating_path(pc, provider)
    provider_vars = {
        'EXTENSION_DIR': pc.get('extension_dir', f".{provider.lower()}/3-project"),
        'SNIPPETS_DIR': pc.get('snippets_dir', f".{provider.lower()}/snippets"),
        'PENDING_TASKS_FILE': pc.get('pending_tasks_file', f".{provider.lower()}/pending-tasks.md"),
        'SKILLS_DIR': pc.get('skills_dir', f".{provider.lower()}/skills"),
        # ``context_file: null`` is the declared "this provider has no repo
        # context file" state (e.g. Hermes, profile-based). ``dict.get`` with a
        # default would return the present-but-None value and render the
        # literal ``None`` into every ``{{CONTEXT_FILE}}`` site (review W0b F3),
        # so the falsy case falls back to the provider-neutral default name.
        'CONTEXT_FILE': pc.get('context_file') or f"{provider.upper()}.md",
        'FILE_BASED_AGENTS': 'true' if file_based else 'false',
        # Per-provider worker-control gate (IC-2, #1176): derived from THIS
        # provider's declared worker-control/messaging tools, not from hook
        # support (O4). A tool-less provider gets a closed gate; a tool-bearing
        # provider keeps its block regardless of hook_protocol.
        'WORKER_CONTROL_ENABLED': 'true' if _provider_worker_tools else 'false',
        # IC-3: the exact tool names this provider declares, rendered as a
        # backtick list for the gated prose. Derived from the same capability
        # list as the gate — no provider-name branch, no foreign literal.
        'WORKER_CONTROL_TOOLS': render_worker_control_tools(_provider_worker_tools),
        'PROGRESS_CHAT_PUSH_ENABLED': 'true' if _provider_worker_tools else 'false',
        # ROUTE_INTENT_CALLABLE (issue #264 runtime follow-up): gates the §3
        # route_intent mandate vs. its routing-rules fallback. Fail-safe false
        # unless the harness registers route_intent as a callable tool
        # (provider-capabilities.yaml route_intent_tool, live-proof only).
        'ROUTE_INTENT_CALLABLE': 'true' if _ds_engine.has_route_intent_tool(provider) else 'false',
        # Ask-user surface (issue #1113, IC-2; #1767): capability gates ONLY
        # the native tool; the relay channel stays enabled for every provider
        # (degradation path). Values and the shared directive block come from
        # ask_user_render (provider-tools.yaml + capability).
        **_ask_user_vars,
        # SUBAGENT_BACKGROUND_ALWAYS (issue #1414): capability flag
        # ``subagent-background: always`` -> dispatch never blocks, reports
        # arrive later as their own turn. Fail-safe false (absent/other = never).
        # SUBAGENT_BACKGROUND_DISPATCH (issue #1723): background dispatch with
        # no synchronous barrier (always OR default). SINGLE_SHOT (default) means
        # reports arrive as later wake-ups and the handoff is one final handback.
        'SUBAGENT_BACKGROUND_ALWAYS': (
            'true' if _ds_engine.get_capabilities(provider).get('subagent-background') == 'always'
            else 'false'
        ),
        'SUBAGENT_BACKGROUND_DISPATCH': (
            'true' if _ds_engine.get_capabilities(provider).get('subagent-background') in ('always', 'default')
            else 'false'
        ),
        'SUBAGENT_BACKGROUND_SINGLE_SHOT': (
            'true' if _ds_engine.get_capabilities(provider).get('subagent-background') == 'default'
            else 'false'
        ),
        # INTENT_ROUTING_TOOLS (issue #264): resolve the provider-mapped
        # routing-tool prerender from build_variables for THIS provider.
        # "" when the provider has no handoff_format capability or is absent
        # from the prerender (fail-soft, PAL missing-definition semantics) —
        # missing placeholder wiring surfaces via the consistency checks,
        # never as a crashed sync.
        'INTENT_ROUTING_TOOLS': (variables.get('_INTENT_ROUTING_TOOL_DEFS') or {}).get(provider, ''),
        # PR 4.1 / P26 (E-23): provider-agnostic pointer to the lazy routing
        # detail file. The path is derived from the provider's agents_dir (data
        # from ai-providers.yaml), never a hardcoded provider name in a template
        # (provider-agnostic policy). One pointer line in the orchestrator.
        'ROUTING_DETAILS_PATH': resolve_routing_detail_path(pc, provider)
        if str(variables.get('ROUTING_DETAILS_ENABLED', 'true')).lower() == 'true' else '',
        # Intent-routing stage 6a: the provider-relative `_selections.md`
        # pointer and its availability gate, plus the subagent-shell grant
        # (same capability gate as provider_transform's bash permission).
        'SELECTIONS_PATH': _selections_path,
        'SELECTIONS_ENABLED': 'true' if _selections_path else 'false',
        'RATING_PATH': _rating_path,
        'SUBAGENT_SHELL_ENABLED': (
            'true' if _shell_grant_active(
                _provider_caps.get('subagent-shell'),
                _provider_caps.get('subagent-shell-verified-state'),
            ) else 'false'
        ),
    }
    # issue #1307 / #1335: inline git-sentinel scope texts, capability-driven
    # so gh-only calls may omit the sentinel on hook-agent-id providers, both
    # capabilities drop it entirely (variant C), and every other provider keeps
    # the byte-identical legacy text.
    provider_vars.update(_git_sentinel_scope_vars(pc))
    # SPEC-merge-policy-783 (IC-10): capability-gated merge-gate claim text.
    provider_vars.update(_merge_gate_claim_vars(pc))
    # #1335 IC-6: pure render derivation from the SAME capabilities — "true"
    # only when the harness payload carries both a reliable agent_id and role
    # field. Not an attribution source, not a new grant, no provider-name check.
    provider_vars['GIT_PAYLOAD_ATTRIBUTION'] = 'true' if (
        provider_has_capability(pc, "hook-agent-id")
        and provider_has_capability(pc, "hook-role-field")
    ) else 'false'
    # IC-02/IC-03 (AC-30): per-provider context-profile values resolved in
    # build_variables; the core CONTEXT_PROFILE/CONTEXT_PROFILE_COMPACT values
    # are only the full/false fallback.
    provider_vars.update(
        (variables.get('_PROVIDER_CONTEXT_PROFILE_VARS') or {}).get(provider, {})
    )
    # IC-09 / C2: the per-provider ``roster_in_harness`` capability travels the
    # same seam; it gates the compact agent table in the orchestrator template.
    provider_vars.update(
        (variables.get('_PROVIDER_ROSTER_VARS') or {}).get(provider, {})
    )
    if config is not None:
        # Feature A (M2): flags and SUBAGENT_PERMISSIONS_BLOCK travel together
        # from one resolver, so the orchestrator block can never diverge from
        # the boolean flags for this provider.
        from .subagent_permissions import resolve_subagent_permission_provider_vars

        provider_vars.update(resolve_subagent_permission_provider_vars(config, provider))

    # G3/AC-18/AC-30: the effective-topology axis is ALWAYS provider-scoped,
    # with or without ``config``. The provider-less basis from
    # ``config._build_orch_variables`` is not authoritative — it cannot know the
    # ActiveSet of this sync run — so reading it here would reopen the AC-30
    # hole for the agent templates. Same seam as the rules (T4) and context
    # (T5) renderers; imports stay lazy to avoid a module-level cycle.
    from .variables import (
        _model_routing_flags,
        _provider_topology_flags,
        _resolve_orch_mode,
    )

    _config = config if isinstance(config, dict) else {}
    _orch_config = _config.get("orchestrator", {})
    _orch_config = _orch_config if isinstance(_orch_config, dict) else {}
    _provider_overrides = _orch_config.get("provider-overrides", {})
    _provider_override = (
        _provider_overrides.get(provider)
        if isinstance(_provider_overrides, dict)
        else None
    )
    _provider_mode = _resolve_orch_mode(
        _orch_config,
        _provider_override if isinstance(_provider_override, dict) else None,
    )
    provider_vars.update(
        _provider_topology_flags(
            _config,
            provider,
            agent_meta_root=agent_meta_root,
            mode=_provider_mode,
            active_set=active_set,
        )
    )
    # SPEC-ORCHESTRATOR-MODEL-ROUTING (IC-6): the §4a render state travels the
    # same per-provider seam as the topology flags. Only a config that actually
    # drives routing/collectors merges it, so absent keys keep the historic
    # render byte-identical (AC-1); booleans are emitted as "true"/"false" only.
    if _model_routing_driven(_config, provider):
        provider_vars.update(
            _model_routing_flags(
                _config, provider, load_providers_config(agent_meta_root)
            )
        )
    # #1187 (T4): project-context provider defaults. Imported lazily because
    # config.py must not be imported at module load time (load-time cycle);
    # same seam as resolve_subagent_permission_provider_vars above.
    from .config import (
        _PROJECT_CONTEXT_POINTER_TEXTS,
        format_project_context_pointer,
    )

    _pc_scope = variables.get("_PROJECT_CONTEXT_SCOPE") or {}
    provider_vars["PROJECT_CONTEXT_MODE"] = _pc_scope.get("mode", "all")
    # Conservative default: today's behavior embeds the context for everyone.
    # The per-role value is applied later in the role loop (T5).
    provider_vars["PROJECT_CONTEXT_INJECTED"] = "true"
    provider_vars["_PROJECT_CONTEXT_POINTER"] = format_project_context_pointer(
        _pc_scope.get("pointer_text") or _PROJECT_CONTEXT_POINTER_TEXTS["en"],
        provider_vars["CONTEXT_FILE"],
    )
    return {**variables, **provider_vars}


def apply_project_context_scope(merged_vars: dict, role: str, scope: dict) -> bool:
    """Apply the per-role injection decision to one role's merged variables.

    Sets ``PROJECT_CONTEXT_INJECTED`` to ``'true'``/``'false'`` and blanks
    ``merged_vars['PROJECT_CONTEXT']`` for excluded roles (spec §5.3 step 3).
    ``merged_vars`` is a per-role shallow copy from ``_build_provider_vars``,
    so mutating it never leaks into the caller's shared ``variables`` dict.
    The decision itself is pure and lives in :mod:`lib.config` (imported lazily
    to avoid the module-level load-time cycle); consistency checks reuse it
    without depending on ``agent_sync``. Returns the injected flag.
    """
    from .config import project_context_injected_for_role

    injected = project_context_injected_for_role(scope or {}, role)
    merged_vars["PROJECT_CONTEXT_INJECTED"] = "true" if injected else "false"
    if not injected:
        merged_vars["PROJECT_CONTEXT"] = ""
    return injected


def insert_project_context_pointer(content: str, pointer: str, role: str,
                                   source_name: str, log) -> str:
    """Insert exactly one project-context pointer line into a rendered role.

    1. Drop an empty ``**Project context:**`` label line (only when the line
    contains nothing besides the label); blanking ``PROJECT_CONTEXT`` leaves
    such a line behind. 2. Insert ``pointer`` as a single line before the last
    ``</context>``, else before the last ``</workflow>``, else append at EOF and
    emit a note (spec §3.2, D-2). ``pointer`` always comes from the resolved
    provider variable ``_PROJECT_CONTEXT_POINTER`` — config.py is the single
    source of the sentence (D8), so no text literal lives in this module.
    ``role`` is part of the interface for callers/logging symmetry.
    """
    # Step 1: remove label lines that became empty after PROJECT_CONTEXT = "".
    content = re.sub(
        r"^[ \t]*\*\*Project context:\*\*[ \t]*\r?\n", "", content,
        flags=re.MULTILINE)

    # Step 2: 3-stage fallback — last </context>, else last </workflow>, else
    # EOF + note. ``rfind`` keeps the pointer in the last matching section.
    for closing_tag in ("</context>", "</workflow>"):
        idx = content.rfind(closing_tag)
        if idx != -1:
            line_start = content.rfind("\n", 0, idx) + 1
            return content[:line_start] + pointer + "\n" + content[line_start:]

    log.note(
        "project-context-injection",
        f"no <context>/</workflow> in {source_name} — pointer appended at EOF")
    return content.rstrip("\n") + "\n\n" + pointer + "\n"


def _should_skip_role(
    role: str,
    source_path: Path,
    provider: str,
    pc: dict,
    role_map: dict,
    allowed_roles: set | None,
    config: dict,
    variables: dict,
    project_root: Path,
    target_dir: Path,
    log: SyncLog,
    gates: dict | None = None,
    active_set: ActiveSet | None = None,
) -> tuple[bool, str | None]:
    """Skip-gates for one role in the per-provider agent loop.

    ``active_set`` (IC-17/IC-18 no. 1) is the per-sync ActiveSet shared with
    every other generator: when given it replaces the ``allowed_roles``
    allowlist test (the gate check then runs first so the gate skip messages
    stay intact, followed by the ActiveSet membership check).

    Returns ``(skip, filename)``; ``filename`` is the provider-specific
    target filename (``None`` for roles outside ROLE_MAP). The verbose
    ``log.skip`` messages are emitted for providers declaring the
    ``verbose-sync-log`` capability (issue #735 — capability-driven, no
    provider-name branch), kept byte-identical to the historical Claude-only
    output. ``gates`` is the pre-resolved activation map
    (``roles.resolve_activation_gates``) of the caller; when omitted (direct
    out-of-tree helper calls) it is resolved against
    ``_AGENT_META_ROOT_FALLBACK`` — the framework checkout this module was
    loaded from, not necessarily the caller's ``agent_meta_root``.
    """
    filename = target_filename(role, role_map, ext=pc.get('agent_ext', '.md'))
    log_verbose = provider_has_capability(pc, "verbose-sync-log")
    if not filename:
        if log_verbose:
            log.skip(str(source_path.name), 'role not in ROLE_MAP')
        return True, filename

    def _rel_label() -> str:
        return (str(target_dir / filename)
                .replace(str(project_root) + '/', '')
                .replace(str(project_root) + chr(92), ""))

    def _skip_not_in_roles() -> tuple[bool, str | None]:
        if log_verbose:
            log.skip(_rel_label(), f"role '{role}' not in config['roles']")
        return True, filename

    if active_set is None and allowed_roles is not None and role not in allowed_roles:
        return _skip_not_in_roles()

    from .roles import is_role_enabled, resolve_activation_gates

    if gates is None:
        gates = resolve_activation_gates(_AGENT_META_ROOT_FALLBACK, config)
    if not is_role_enabled(role, config, gates):
        if log_verbose:
            rel = _rel_label()
            if role.startswith("knowledge-"):
                log.skip(rel, "knowledge-engine is disabled")
            else:
                log.skip(rel, "systems-engineering is disabled")
        return True, filename

    if active_set is not None and not active_set.has(role):
        return _skip_not_in_roles()

    # Single emission predicate (R1): the orchestrator file is skipped in
    # main-chat mode — no orchestrator subagent is spawned; the main chat acts
    # as router + worker. ``role_emitted_for_provider`` owns that decision and
    # also knows the provider-scoped mode override; reading ORCH_MODE_MAIN_CHAT
    # here would be a second, independent decision point. Not added to
    # expected_filenames so any stale orchestrator.md gets pruned.
    from .active_set import role_emitted_for_provider

    if role == "orchestrator" and not role_emitted_for_provider(
        role, active_set, config, provider
    ):
        if log_verbose:
            log.skip(_rel_label(), "orchestrator skipped — orchestrator mode is main-chat")
        return True, filename

    return False, filename

def _project_role_composition_blocked(
    role: str,
    source_path: Path,
    agent_meta_root: Path,
    project_root: Path,
    log: SyncLog,
) -> bool:
    """Enforce the IC-10 composition contract for a project role template.

    Returns ``True`` when the role must not be composed/rendered. Framework
    templates are never affected (the 18 ``based-on`` platform pins keep
    working, N4). For a project-local template (source outside
    ``agent_meta_root``, #958):

    - ``based-on:`` is unsupported (it is the platform-pin mechanism and
      presupposes a ``1-generic`` anchor, B2).
    - ``extends:`` must resolve to an existing FRAMEWORK role below
      ``agents/``; a project-local base (``.meta-config/...``), a traversal or
      an absolute value is unsupported (D8) -- no half-composed agent.

    A violation is logged as a skip and the file is left out of
    ``expected_filenames`` (so a previously generated one is cleaned up). The
    ERROR finding itself is reported by the consistency check (IC-11).
    """
    try:
        source_path.relative_to(agent_meta_root)
    except ValueError:
        pass  # project-local template -- apply the contract
    else:
        return False  # framework template -- unchanged

    from .discovery import resolve_extends_path

    try:
        content = source_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False  # unreadable templates are handled by the existing path

    if extract_frontmatter_field(content, "based-on"):
        log.skip(
            source_path.name,
            f"project role '{role}' declares 'based-on' (unsupported, IC-10) "
            "— not rendered",
        )
        return True

    extends_base = extract_frontmatter_field(content, "extends")
    if not extends_base:
        return False
    try:
        base_path = resolve_extends_path(agent_meta_root, extends_base)
    except ValueError:
        base_path = None
    if base_path is not None and base_path.is_file():
        return False  # framework base -- compose as usual (tools/patches inherited)
    log.skip(
        source_path.name,
        f"project role '{role}' extends '{extends_base}', which is not a framework "
        "role (project-local bases are unsupported, IC-10) — not rendered",
    )
    return True


def _compose_role_content(
    source_path: Path,
    provider: str,
    project_name: str,
    agent_meta_root: Path,
    project_root: Path,
    target_path: Path,
    log: SyncLog,
    pc: dict | None = None,
) -> tuple[str, bool, str, str | None, str]:
    """Load the source template, compose it with its ``extends`` base (if any)
    and derive per-role metadata: spawn capability, relative source label,
    source version and description.
    """
    content = source_path.read_text(encoding='utf-8')

    # Composition mode
    extends_base = extract_frontmatter_field(content, 'extends')
    if extends_base:
        base_path = agent_meta_root / AGENTS_DIR / extends_base
        content = compose_agent(base_path, content, log)
        if provider_has_capability(pc, "verbose-sync-log"):
            log.note(
                str(target_path.relative_to(project_root)),
                f'composed from {extends_base} + {source_path.name}',
            )

    # Capture spawn capability from the (composed) source frontmatter before
    # any provider-specific tool transformation mangles the tools field.
    _can_spawn = _tools_can_spawn(_parse_frontmatter_yaml(content).get('tools'))

    # Source label: framework paths keep the historic agent-meta-relative
    # form byte-identically. A project-local template (#958, second source
    # outside agent_meta_root) is labelled project-relative instead --
    # ``relative_to(agent_meta_root)`` would raise and abort the sync.
    try:
        rel_source = str(source_path.relative_to(agent_meta_root))
    except ValueError:
        try:
            rel_source = str(source_path.relative_to(project_root))
        except ValueError:
            rel_source = str(source_path)
    source_version = extract_frontmatter_field(content, 'version')
    template_description = extract_frontmatter_field(content, 'description')
    description = (template_description or f'Agent for {project_name}.')
    description = description.replace('{{PROJECT_NAME}}', project_name)
    return content, _can_spawn, rel_source, source_version, description

def _model_slot_for_role(
    role: str, merged_vars: dict, provider_config: dict
) -> str:
    """The delegation model slot for *role*, or ``""`` when it does not apply.

    OMR-11 (IC-7): the slot is built exclusively for the orchestrator role and
    an effective runtime model override (``ORCH_MODEL_ROUTING_EFFECTIVE``, set
    per provider by the variable builder) — never for other agents of the same
    provider. The return value is the runtime ``<model>`` marker, never a
    concrete model: the orchestrator chooses from the pool at dispatch time,
    and the orchestrator pin fills the agent frontmatter, not this slot.

    ``provider_config`` is the loaded provider registry. The effective gate is
    already resolved into ``merged_vars`` by the variable builder; the
    provider-scoped runtime-token part is :func:`_model_token_hint`.
    """
    from .roles import ORCHESTRATOR_ROLE

    if role != ORCHESTRATOR_ROLE:
        return ""
    effective = str(merged_vars.get("ORCH_MODEL_ROUTING_EFFECTIVE", ""))
    if effective.strip().lower() != "true":
        return ""
    return "<model>"


def _model_token_hint(
    provider: str,
    provider_config: dict,
    merged_vars: dict,
    config: dict | None = None,
) -> str:
    """Runtime-token hint for the delegation model slot (OMR-11, IC-7).

    Reads the provider's ``runtime_model_override`` declaration from
    ``config/provider-capabilities.yaml``. ``config`` is the project config:
    it carries ``provider-options.<P>.surface-profile``, so the selected
    surface's ``by-surface`` overlay is merged onto the base declaration
    (IC-3). ``token_map`` is the only source of runtime tokens for
    ``enum-token`` surfaces: an empty map returns ``""`` so the engine warns
    ``model-slot.unmapped`` and emits an empty slot instead of guessing a
    token (Q1). For ``model-id`` surfaces the runtime value is the model id
    itself, so ``<model>`` is the hint. The hint is advisory: it never fills
    the slot at sync time.
    """
    from .providers import load_provider_capabilities
    from .surface_view import resolve_runtime_model_capability
    from .variables import framework_root

    effective = str(merged_vars.get("ORCH_MODEL_ROUTING_EFFECTIVE", ""))
    if effective.strip().lower() != "true":
        return ""
    capability = resolve_runtime_model_capability(
        provider,
        config or {},
        provider_config or {},
        load_provider_capabilities(framework_root()),
    )
    token_map = capability.get("token_map")
    if isinstance(token_map, dict) and token_map:
        return ", ".join(f"{key} → {token}" for key, token in token_map.items())
    if capability.get("value_kind") == "model-id":
        return "<model>"
    return ""


def _apply_content_pipeline(
    content: str,
    config: dict,
    provider: str,
    merged_vars: dict,
    rel_source: str,
    platform_vars: dict | None,
    agent_meta_root: Path,
    log: SyncLog,
    *,
    role: str | None = None,
    provider_config: dict | None = None,
) -> str:
    """Apply the per-role content pipeline: pipeline-block injection →
    variable substitution → PAL → strip-inactive → platform substitution.

    Order invariant: the PAL delegation engine runs BEFORE
    strip_inactive_conditional_blocks — the strip's final cleanup removes ALL
    ``{{#if}}`` markers, which would strip ``{{#if PAL_*}}`` blocks before the
    engine can evaluate them per provider (Issue #277).

    The pipeline/DoD resolution intentionally stays per-role (V1 semantics,
    byte-identical even on the error path): an unknown dod-preset emits its
    stderr warning once per role. ``load_quality_pipelines()`` is lru_cached,
    so the per-role load is a cache hit.

    ``role``/``provider_config`` (keyword-only, OMR-11) feed the delegation
    model slot: only the orchestrator role with an effective runtime model
    override receives one (see :func:`_model_slot_for_role`). Omitting them
    keeps the historic byte-identical render (no slot).
    """
    from .pipelines import (
        PIPELINES_EFFECTIVE_KEY, _safe_load_reflection_pairs, apply_overrides,
        inject_pipeline_blocks, load_quality_pipelines,
    )
    from .platform import substitute_platform
    from .delegation_syntax import DelegationSyntaxEngine

    # Inject provider-specific pipeline blocks before standard substitution.
    # IC-18 no. 12: consume the single `effective` dict that config.py resolved
    # (se-focus filtered, validated); only standalone callers without the
    # variable builder fall back to deriving it here.
    effective = merged_vars.get(PIPELINES_EFFECTIVE_KEY)
    if not isinstance(effective, dict):
        pipelines = load_quality_pipelines(str(agent_meta_root))
        pipeline_overrides = config.get("quality-pipelines", {})
        effective = apply_overrides(
            pipelines, pipeline_overrides,
            reflection_pairs=_safe_load_reflection_pairs(agent_meta_root, config=config))
    if effective:
        from .dod import resolve_dod

        dod_resolved = resolve_dod(config, agent_meta_root)
        content = inject_pipeline_blocks(
            content, effective, provider, dod_resolved, agent_meta_root=agent_meta_root,
            reflection_pairs=_safe_load_reflection_pairs(agent_meta_root, config=config),
        )

    content = substitute(content, merged_vars, rel_source, log)
    pal_engine = DelegationSyntaxEngine(config_dir=agent_meta_root / "config")
    # OMR-11 (IC-7): the model slot is caller-computed (role + effective gate)
    # and only ever passed for the orchestrator; the engine keeps the
    # provider-specific slot shape and never fills <model> at sync time.
    slot = _model_slot_for_role(role or "", merged_vars, provider_config or {})
    model_slot = (
        _model_token_hint(provider, provider_config or {}, merged_vars, config)
        if slot else None
    )
    content = pal_engine.apply(content, provider, log=log, model_slot=model_slot)
    # Evaluate {{#if}} gates against the provider-merged variables, so
    # per-provider overrides (e.g. WORKER_CONTROL_ENABLED / PROGRESS_CHAT_PUSH_ENABLED,
    # SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19) take effect in the rendered agent.
    # merged_vars is a superset of
    # `variables`, so non-overridden gates behave identically.
    content = strip_inactive_conditional_blocks(content, merged_vars, log=log)
    # Apply platform-config substitution ({{platform.*}} placeholders)
    if platform_vars is not None:
        content = substitute_platform(content, platform_vars, rel_source, log)
    return content

def _load_artifact_capabilities(agent_meta_root: Path) -> dict:
    """Load ``config/provider-capabilities.yaml`` once per validation pass.

    Fail-soft: an unreadable registry yields ``{}`` so every provider counts as
    validation-enabled (only an explicit ``false`` disables it, spec §2.2).
    Callers that loop over providers or artifacts hoist this call so the file is
    read once per sync provider / gate invocation, never once per artifact.
    """
    try:
        return load_provider_capabilities(agent_meta_root) or {}
    except Exception:  # noqa: BLE001 — optional-file semantics: default enabled
        return {}


def _artifact_validation_enabled(provider: str, capabilities: dict) -> bool:
    """Whether artifact validation is enabled for *provider*.

    Reads the optional ``artifact-validation`` capability flag (Task 5) from the
    preloaded *capabilities* mapping. An absent flag or an absent provider is
    treated as enabled; only an explicit ``false`` disables validation
    (spec §2.2). Pure — the registry is loaded once by
    :func:`_load_artifact_capabilities`.
    """
    entry = (capabilities or {}).get(provider)
    if not isinstance(entry, dict):
        return True
    return entry.get("artifact-validation", True) is not False


def _artifact_findings(content: str, pc: dict, rel_path: str) -> list:
    """Validate one artifact's *content* against its declared contract.

    Pure: the contract is resolved from *pc* and the artifact **format** is the
    only dispatch key, through the shared ``artifact_validate`` helpers
    (:func:`resolve_artifact_contract` / :func:`validate_artifact`) that the
    consistency check uses too, so the sync-time warning and the check cannot
    diverge (single source of truth).
    """
    return list(validate_artifact(content, resolve_artifact_contract(pc), rel_path))


def collect_artifact_findings(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    *,
    log: SyncLog | None = None,
) -> list:
    """Validate the generated artifacts already present in *project_root*.

    Read-only, registry-driven ``--check``/``--validate`` gate (spec §5): every
    active provider's ``agents_dir`` is scanned for its declared ``agent_ext``
    and each file is validated with :func:`_artifact_findings`; the committed MCP
    document declared by ``mcp-config`` is validated with the shared
    :func:`artifact_validate.validate_mcp_document` (issue #849). Returns a list
    of ``(relative_path, Finding)`` pairs. Absent directories, absent MCP
    documents and providers with validation disabled yield no findings.

    A registry that cannot be loaded is **not** silently ignored: it yields one
    ``Severity.ERROR`` finding — so the fail-loud gate exits 1 instead of
    passing with validation disabled — and, when *log* is given, a warning.
    """
    findings: list = []
    try:
        provider_config = load_providers_config(agent_meta_root, config)
        providers = resolve_providers(config, provider_config) if config else []
    except Exception as exc:  # noqa: BLE001 — report, never silently pass
        detail = (
            f"provider registry could not be loaded ({exc}); "
            "artifact validation skipped"
        )
        if log is not None:
            log.warn(f"artifact-contract: {agent_meta_root}: {detail}")
        findings.append((
            _relative_posix(agent_meta_root, project_root),
            Finding(
                Severity.ERROR,
                CHECK,
                str(agent_meta_root),
                detail,
                "Fix config/ai-providers.yaml so the gate can run.",
            ),
        ))
        return findings

    capabilities = _load_artifact_capabilities(agent_meta_root)
    for provider in providers:
        if not _artifact_validation_enabled(provider, capabilities):
            continue
        pc = provider_config.get(provider) or {}
        for finding in validate_mcp_document(pc.get("mcp-config"), project_root):
            findings.append((finding.file, finding))
        agents_dir = pc.get("agents_dir")
        if not agents_dir:
            continue
        ext = str(pc.get("agent_ext", ".md"))
        directory = project_root / str(agents_dir)
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if not path.is_file() or not path.name.endswith(ext):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            rel = _relative_posix(path, project_root)
            for finding in _artifact_findings(text, pc, rel):
                findings.append((rel, finding))
    for message in _surface_version_warnings(provider_config):
        findings.append((
            _relative_posix(agent_meta_root, project_root),
            Finding(
                Severity.WARNING,
                CHECK,
                str(agent_meta_root),
                message,
                "Declare mcp-config.surface-formats or use the default v2.",
            ),
        ))
    return findings


def _apply_agent_body_injections(
    content: str,
    *,
    role: str,
    name: str,
    provider: str,
    config: dict,
    variables: dict,
    log: SyncLog,
    agent_meta_root: Path,
    debug_mode: bool,
    project_root: Path | None = None,
) -> str:
    """Apply the body-level injections to an agent body, in fixed order:

    viz block, debug block, critical-rules footer, path rules, XML wrap.

    ``project_root`` stays optional (m1): this wrapper is reached from many
    single-repository and test paths where ``agent_meta_root`` *is* the
    project, so a required parameter would be broad breakage. The two leaf
    collectors (``_extract_and_append_critical_footer``/``apply_path_rules``)
    are required keyword-only instead: when this wrapper has no root and one
    of them would actually read rule sources, it raises ``SyncError`` rather
    than silently resolving against the framework checkout.

    These blocks are part of the Markdown body. Providers whose serialization
    emits the whole body as a single trailing field (``codex-toml`` →
    ``developer_instructions = \"\"\"...\"\"\"``) must run this BEFORE the
    transform, otherwise the blocks land outside the serialized string and
    the document no longer parses (issue #862). For every other provider the
    historic order (transform first, then these injections) is preserved.
    """
    content = _inject_viz_block_if_enabled(
        content, role, provider, config, agent_meta_root,
    )
    if debug_mode:
        content = inject_debug_block(content, name)
    content = _inject_critical_footer_if_enabled(
        content, agent_meta_root, config, variables, log, provider, project_root,
    )
    content = _inject_path_rules_if_configured(
        content, agent_meta_root, config, variables, log, role, project_root,
    )
    return _inject_xml_wrapper_if_enabled(content, config)


def _inject_viz_block_if_enabled(
    content: str,
    role: str,
    provider: str,
    config: dict,
    agent_meta_root: Path,
) -> str:
    """Inject the viz prompt block when viz is enabled and mode permits."""
    viz_cfg = config.get('viz', {})
    if viz_cfg.get('enabled', False) is True and viz_cfg.get('mode') in ('dynamic', 'full'):
        from .viz import inject_viz_prompt_block, parse_event_source
        # `none` disables event capture entirely: no prompt block either
        # (spec #1479, AC-1479.5). Invalid values parse to the default `hook`.
        if parse_event_source(viz_cfg.get('event_source')) != 'none':
            return inject_viz_prompt_block(content, role, provider, viz_enabled=viz_cfg.get('enabled', False), agent_meta_root=agent_meta_root,
                                           viz_debug=viz_cfg.get("debug", False), config=config)
    return content


def _inject_critical_footer_if_enabled(
    content: str,
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    provider: str,
    project_root: Path | None,
) -> str:
    """Append the critical-rules footer when configured."""
    footer_cfg = config.get('critical-rules-footer', {})
    if not footer_cfg.get('enabled', False):
        return content
    if project_root is None:
        raise SyncError(
            "agent_sync: project_root is required to render the "
            "critical-rules footer"
        )
    return _extract_and_append_critical_footer(
        content, agent_meta_root, config, variables, log, provider,
        project_root=project_root,
    )


def _inject_path_rules_if_configured(
    content: str,
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    role: str,
    project_root: Path | None,
) -> str:
    """Apply configured path rules when any are declared."""
    path_rules_cfg = config.get('pathRules', [])
    if not path_rules_cfg:
        return content
    if project_root is None:
        raise SyncError(
            "agent_sync: project_root is required to render path rules"
        )
    return apply_path_rules(
        content, agent_meta_root, config, variables, log, role,
        project_root=project_root,
    )


def _inject_xml_wrapper_if_enabled(content: str, config: dict) -> str:
    """Wrap sections in XML when configured."""
    xml_cfg = config.get('xml-section-wrapping', {})
    if xml_cfg.get('enabled', False):
        return wrap_sections_in_xml(content)
    return content


def _agent_name_from_filename(filename: str, provider_config: dict | None,
                              provider: str) -> str:
    """The agent's logical name: *filename* with the provider's ``agent_ext``
    stripped.

    ``Path(filename).stem`` only removes the last suffix, so a two-part
    extension would leak the extension into the frontmatter ``name:``
    (Copilot ``orchestrator.agent.md`` -> ``orchestrator.agent`` instead of
    ``orchestrator``; F-13, IC-15 Nr. 3 / AC-14). Read from ``agent_ext`` — no
    provider-name branch. Falls back to ``Path.stem`` when the filename does
    not carry the declared extension.
    """
    agent_ext = ((provider_config or {}).get(provider) or {}).get("agent_ext") or ".md"
    if filename.endswith(agent_ext):
        return filename[: -len(agent_ext)]
    return Path(filename).stem


def _singleton_constraint_block(effective: str, *, inert: bool) -> str:
    """Render the auto-generated singleton guard block for the effective position.

    Topology-aware (issue #1190, G4/AC-19): the historic wording assumed the
    orchestrator is always a spawn of ``main_chat``. That is only true for the
    ``subagent`` (and, unchanged, ``hybrid``) position:

    * ``inert=True`` (``ORCH_TOPOLOGY_INERT``, i.e. ``mode: main-chat``) takes
      precedence — there is no orchestrator sub-agent instance at all, so the
      first bullet becomes a neutral statement without any spawner/entry claim.
    * ``effective == "primary"`` — the orchestrator *is* the session entry; a
      self-spawn is always a hard reject.
    * otherwise the historic bullet, byte-identical (AC-16).

    The remaining bullets and the footer are shared by all three variants; the
    "Gate #5" reference is *consciously conserved* even though the rule no
    longer carries that gate (spec §5-G4 — not a new defect, do not "fix" it
    here).
    """
    if inert:
        first_bullet = (
            "- In diesem Modus ist der Main Chat Router + Worker; es existiert "
            "keine aktive Orchestrator-Subagent-Instanz.\n"
        )
    elif effective == "primary":
        first_bullet = (
            "- Es existiert genau **EIN Orchestrator** pro Session — er **ist** der "
            "Session-Einstieg. Ein `task(subagent_type=\"orchestrator\")`-Aufruf ist "
            "immer ein HARD REJECT (G1/G3).\n"
        )
    else:
        first_bullet = (
            "- Es existiert genau **EIN Orchestrator** pro Session — "
            "der vom `main_chat` gespawnte.\n"
        )
    return (
        "\n\n## Singleton-Regel: Orchestrator-Spawn (auto-generated)\n\n"
        "**NIEMALS** `task(subagent_type=\"orchestrator\", ...)` oder "
        "`Agent(subagent_type=\"orchestrator\", ...)` aufrufen.\n\n"
        + first_bullet
        + "- Mehrere Orchestrator-Instanzen verursachen Routing-Konflikte "
        "und Session-State-Korruption.\n"
        "- Bei unklarem Routing: Ergebnis an den Aufrufer zurückgeben, "
        "nicht weiter delegieren.\n\n"
        "> Durchgesetzt via `rules/1-generic/a2a-delegation-gates.md` Gate #5.\n"
    )


def _singleton_applies(role: str, can_spawn: bool) -> bool:
    """Whether *role* gets the singleton guard block.

    Only agents that can actually spawn sub-agents (Agent/Task tool) need it —
    injecting it into non-spawning agents is wasted context. The orchestrator
    itself never receives it (it carries its own singleton section), and
    ``*-iteration`` variants are excluded.
    """
    return bool(
        role != "orchestrator" and not role.endswith("-iteration") and can_spawn
    )


def _source_label(source_path: Path, agent_meta_root: Path) -> str:
    """Provenance label of a template: ``<layer>/<path below the layer>``.

    Folder depth is not a layer priority (spec D12, #820; sibling of the
    ``agents.py`` layer column): a domain role lives in
    ``agents/1-generic/<domain>/<role>.md`` and stays a ``1-generic`` role, so
    its label is ``1-generic/<domain>/<role>.md`` — the parent folder
    (``<domain>/<role>.md``) is not the layer.

    The layer itself comes from the shared derivation ``agents._source_layer``
    (one implementation for every emitter, imported lazily like this module's
    other heavier peers). Flat and platform templates keep their historic
    two-level label byte-identically; a template outside *agent_meta_root*
    keeps that helper's parent-folder fallback.
    """
    from .agents import _source_layer

    layer = _source_layer(source_path, agent_meta_root)
    try:
        rel = source_path.relative_to(agent_meta_root)
    except ValueError:
        return f"{layer}/{source_path.name}"
    if len(rel.parts) >= 3 and rel.parts[0] == AGENTS_DIR:
        # parts[0] = "agents", parts[1] = the layer, the rest is the sub-path
        # (domain folder included) plus the file name.
        return f"{layer}/{'/'.join(rel.parts[2:])}"
    return f"{layer}/{source_path.name}"


def _finalize_agent_content(
    content: str,
    role: str,
    filename: str,
    source_path: Path,
    provider: str,
    provider_config: dict,
    source_version: str | None,
    description: str,
    can_spawn: bool,
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
    target_path: Path,
    variables: dict,
    debug_mode: bool,
    log: SyncLog,
    *,
    provider_capabilities: dict | None = None,
    active_set=None,
    extra_tools: list[str] | None = None,
) -> str:
    """Post-pipeline finalization of one agent's content: provider transform,
    MCP tools, viz block, debug block, critical footer, path rules, XML wrap
    and the singleton constraint.

    *provider_capabilities* is the preloaded ``provider-capabilities.yaml``
    mapping. ``sync_agents_for_provider`` hoists the load once per provider and
    passes it in; a direct caller may omit it and it is loaded once here.
    """
    name = _agent_name_from_filename(filename, provider_config, provider)
    source_label = _source_label(source_path, agent_meta_root)
    generated_from = f'{source_label}@{source_version}' if source_version else source_label

    content, serialize_body_last = _prepare_content_before_transform(
        content, role=role, name=name, can_spawn=can_spawn, config=config,
        provider=provider, provider_config=provider_config,
        variables=variables, log=log, agent_meta_root=agent_meta_root,
        debug_mode=debug_mode, project_root=project_root,
        active_set=active_set, extra_tools=extra_tools,
    )

    content = _transform_final_agent_content(
        content=content, role=role, name=name, description=description,
        generated_from=generated_from, provider=provider,
        provider_config=provider_config, config=config,
        agent_meta_root=agent_meta_root, project_root=project_root,
        target_path=target_path, log=log, active_set=active_set,
        provider_capabilities=provider_capabilities,
    )

    if not serialize_body_last:
        # MCP toolset: bind the servers this role opted into (issue #467).
        # Capability-gated — `mcp__<server>__<tool>` frontmatter binding is only
        # meaningful for providers declaring `mcp-agent-frontmatter-tools` (issue
        # #735); other providers surface MCP tools through their own config.
        content = _inject_mcp_frontmatter_tools(
            content, role=role, provider=provider,
            provider_config=provider_config, config=config,
            agent_meta_root=agent_meta_root, project_root=project_root,
            target_path=target_path, log=log,
        )

        # Body-level injections run AFTER the transform for every other
        # mechanism, preserving the historic byte order.
        content = _run_agent_body_injections(
            content, role=role, name=name, provider=provider, config=config,
            variables=variables, log=log, agent_meta_root=agent_meta_root,
            debug_mode=debug_mode, project_root=project_root,
        )

    _warn_artifact_contract_findings(
        content, provider=provider, provider_config=provider_config,
        provider_capabilities=provider_capabilities,
        agent_meta_root=agent_meta_root, target_path=target_path,
        project_root=project_root, log=log,
    )
    return content


def _prepare_content_before_transform(
    content: str,
    *,
    role: str,
    name: str,
    can_spawn: bool,
    config: dict,
    provider: str,
    provider_config: dict,
    variables: dict,
    log: SyncLog,
    agent_meta_root: Path,
    debug_mode: bool,
    project_root: Path,
    active_set,
    extra_tools: list[str] | None,
) -> tuple[str, bool]:
    """Apply pre-transform body steps; return (content, serialize_body_last)."""
    # Singleton-Constraint: inject the guard block into the body BEFORE the
    # provider serialization step. Injecting it afterwards (the pre-Task-3
    # order) appended it outside the Codex TOML ``developer_instructions``
    # string and produced the two invalid `.codex/agents/*.toml` files
    # (plan Task 3 / finding D1/N1).
    content = _maybe_inject_singleton_constraint(
        content, role=role, can_spawn=can_spawn, config=config, provider=provider,
        agent_meta_root=agent_meta_root, active_set=active_set,
    )

    # Serialization mechanism (keyed on the provider spec, never on the
    # provider name): providers that emit the Markdown body as one trailing
    # field (``codex-toml`` → ``developer_instructions = """..."""``) require
    # the body-level injections BEFORE the transform. Appending them after the
    # transform would land them outside the string and produce an unparseable
    # document (issue #862).
    serialize_body_last = _serializes_body_last(provider, provider_config)

    if serialize_body_last:
        content = _run_agent_body_injections(
            content, role=role, name=name, provider=provider, config=config,
            variables=variables, log=log, agent_meta_root=agent_meta_root,
            debug_mode=debug_mode, project_root=project_root,
        )

    # Issue #1181 (T8, K-12/K-4): a granted role's `Bash` must enter the
    # frontmatter BEFORE the provider transform so provider tool-name maps
    # (e.g. Gemini Bash->run_command) and permission maps see it. Injecting at
    # the MCP site below would be too late -- that runs AFTER the transform.
    # Issue #1329: the opencode-native permission mappers gate that `Bash` on
    # the declared `subagent-shell` capability (plus verified state); there is
    # deliberately no separate subagent render path here.
    if extra_tools:
        content = append_frontmatter_tools(content, extra_tools)
    return content, serialize_body_last


def _run_agent_body_injections(
    content: str,
    *,
    role: str,
    name: str,
    provider: str,
    config: dict,
    variables: dict,
    log: SyncLog,
    agent_meta_root: Path,
    debug_mode: bool,
    project_root: Path | None,
) -> str:
    """Call the body-injection stage with the agent's full context."""
    return _apply_agent_body_injections(
        content,
        role=role,
        name=name,
        provider=provider,
        config=config,
        variables=variables,
        log=log,
        agent_meta_root=agent_meta_root,
        debug_mode=debug_mode,
        project_root=project_root,
    )


def _transform_final_agent_content(
    content: str,
    *,
    role: str,
    name: str,
    description: str,
    generated_from: str,
    provider: str,
    provider_config: dict,
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
    target_path: Path,
    log: SyncLog,
    active_set,
    provider_capabilities: dict | None,
) -> str:
    """Run the provider-specific content transform on the agent content."""
    return transform_agent_content_for_provider(
        content=content,
        provider=provider,
        role=role,
        name=name,
        description=description,
        generated_from=generated_from,
        config=config,
        agent_meta_root=agent_meta_root,
        project_root=project_root,
        target_path=target_path,
        provider_config=provider_config,
        log=log,
        active_set=active_set,
        provider_capabilities=provider_capabilities,
    )


def _maybe_inject_singleton_constraint(
    content: str,
    *,
    role: str,
    can_spawn: bool,
    config: dict,
    provider: str,
    agent_meta_root: Path,
    active_set,
) -> str:
    """Inject the singleton guard block when the role can spawn sub-agents.

    Only agents that can actually spawn sub-agents (Agent/Task tool) need
    the singleton guard — injecting it into non-spawning agents is wasted context.
    """
    if not _singleton_applies(role, can_spawn):
        return content
    # G4/AC-19: the block follows the provider-scoped effective topology.
    # The global basis from ``variables`` is not authoritative (it cannot
    # know this sync run's ActiveSet), so it is never read here; imports
    # stay lazy to avoid a module-level cycle. No provider-name branch.
    from .variables import _provider_topology_flags, _resolve_orch_mode

    _orch_config = (config or {}).get("orchestrator", {}) or {}
    _provider_override = (
        (_orch_config.get("provider-overrides", {}) or {}).get(provider) or {}
    )
    _provider_mode = _resolve_orch_mode(_orch_config, _provider_override)
    _topology = _provider_topology_flags(
        config or {},
        provider,
        agent_meta_root=agent_meta_root,
        mode=_provider_mode,
        active_set=active_set if active_set is not None else frozenset(),
    )
    return content.rstrip() + _singleton_constraint_block(
        _topology["ORCH_TOPOLOGY_EFFECTIVE"],
        inert=_topology["ORCH_TOPOLOGY_INERT"] == "true",
    )


def _serializes_body_last(provider: str, provider_config: dict) -> bool:
    """True when the provider spec emits the body as a trailing field."""
    transform_spec = ((provider_config or {}).get(provider) or {}).get("agent-transform") or {}
    return transform_spec.get("frontmatter-mechanism") == "codex-toml"


def _inject_mcp_frontmatter_tools(
    content: str,
    *,
    role: str,
    provider: str,
    provider_config: dict,
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
    target_path: Path,
    log: SyncLog,
) -> str:
    """Bind the active MCP tools into the agent frontmatter."""
    if not provider_has_capability((provider_config or {}).get(provider), "mcp-agent-frontmatter-tools"):
        return content
    # A manifest problem must never reach the render path with a wrong
    # tool set (IC-5): degrade this role to no MCP tools and warn.
    try:
        mcp_tools = resolve_mcp_tools_for_role(role, config, agent_meta_root, project_root)
    except ManifestError as exc:
        log.warn(f"mcp.manifest-domain: role '{role}' bound no MCP tools: {exc}")
        mcp_tools = []
    if not mcp_tools:
        return content
    before = content
    content = append_frontmatter_tools(content, mcp_tools)
    if content != before:
        servers = ', '.join(sorted({t.split('__')[1] for t in mcp_tools}))
        log.note(str(target_path.relative_to(project_root)),
                 f'mcp tools: +{len(mcp_tools)} from {servers}')
    return content


def _warn_artifact_contract_findings(
    content: str,
    *,
    provider: str,
    provider_config: dict,
    provider_capabilities: dict | None,
    agent_meta_root: Path,
    target_path: Path,
    project_root: Path,
    log: SyncLog,
) -> None:
    """Validate the finalized artifact against the provider format contract."""
    # Artifact validation (spec §5, plan Task 3): validate the finalized
    # artifact against the provider's declared format contract before it is
    # written. A violation is fail-soft in a normal sync (a `[WARN]
    # artifact-contract:` line, rc 0) and fail-loud under `--check`/
    # `--validate` via the read-only gate in sync.py. The provider's
    # `artifact-validation: false` flag (Task 5) disables the check for that
    # provider only; an absent flag is treated as enabled. Capabilities are
    # preloaded once per provider by the caller; load lazily for direct callers.
    if provider_capabilities is None:
        provider_capabilities = _load_artifact_capabilities(agent_meta_root)
    if not _artifact_validation_enabled(provider, provider_capabilities):
        return
    _pc = (provider_config or {}).get(provider)
    _rel_out = _relative_posix(target_path, project_root)
    for _finding in _artifact_findings(content, _pc, _rel_out):
        log.warn(f"artifact-contract: {_rel_out}: {_finding.message}")

def _is_user_agent_file(target_path: Path, content: str) -> bool:
    """True when overwriting *target_path* with *content* loses a user's file.

    Only the provenance marker proves ownership (#1742). The managed index does
    not: it still lists a file the user has replaced. An unreadable or non-UTF-8
    file counts as the user's.
    """
    try:
        existing = target_path.read_bytes()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if existing == content.encode("utf-8"):
        return False
    try:
        text = existing.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return True
    return not _agent_has_provenance(target_path, text)


def _write_agent_file(
    target_path: Path,
    content: str,
    source_path: Path,
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    dry_run: bool,
    log: SyncLog,
) -> None:
    """Write the generated agent file and log the WRITE action / skip.

    A user's file is backed up first; it is kept when that fails and the user
    does not approve the overwrite (#1742).
    """
    # A project-local template (#958) is not below ``agents/``: fall back to
    # its project-relative path instead of raising. Framework labels are
    # unchanged byte-for-byte.
    try:
        rel_label = str(source_path.relative_to(agent_meta_root / AGENTS_DIR))
    except ValueError:
        try:
            rel_label = str(source_path.relative_to(project_root))
        except ValueError:
            rel_label = str(source_path)
    rel_out = str(target_path.relative_to(project_root))
    if target_path.is_dir():
        log.warning(f"agents: '{rel_out}' is a directory -- kept, agent not written")
        return
    approval = None
    if _is_user_agent_file(target_path, content):
        approval = may_overwrite_user_file(target_path, rel_out, log, dry_run,
                                           label="agents")
        if approval is None:
            return
    allow_secrets = config.get("allow-committed-secrets", False) if config else False
    if write_checked(target_path, content, log, rel_label, config=config, dry_run=dry_run, allow_secrets=allow_secrets,
                     tolerate_unreadable=True):
        log.action('WRITE', rel_out, rel_label)
        if approval == UNSAVED:
            log_unsaved_overwrite(rel_out, log, dry_run, label="agents")
    elif is_absent_gitignored_target(target_path, dry_run):
        # Absent on a fresh checkout because the provider root is gitignored —
        # not drift (#752). write_checked already returned False for this case.
        log.skip(rel_out, 'absent (target root gitignored)')
    else:
        log.note_unchanged(rel_out)

_MANAGED_INDEX_FILENAME = '.agent-meta-managed'

_EXTERNAL_SKILL_ORIGIN_PREFIX = '0-external/'


def _agent_has_provenance(path: Path, text: str) -> bool:
    """True iff *text* carries a **primary** agent-meta generation marker.
    Recognises, in order of preference:
      - YAML frontmatter ``generated-from:`` (frontmatter.py:244, 278-294)
      - HTML comment ``<!-- agent-meta-provenance: ... -->``
        (provider_transform.py:554-561; frontmatter.py:230-238)
      - TOML comment ``# generated-from:`` (agent_toml.py:75)
    Never True for a user-authored file. Pure, no writes.

    The secondary ``based-on:`` marker is deliberately **not** accepted here
    (R-03, AC-21): this predicate is the no-index bootstrap fallback, and a
    hand-authored file carrying only ``based-on:`` must never be adopted and
    deleted. ``based-on:`` may only ever matter when a readable index already
    tracks the file — and then the index (not this predicate) decides.

    Fail-soft: an invalid/unparseable frontmatter block simply contributes no
    marker (the HTML/TOML checks still run on the raw text)."""
    frontmatter = _parse_frontmatter_yaml(text)
    if frontmatter.get('generated-from'):
        return True
    if '<!-- agent-meta-provenance:' in text:
        return True
    if path.suffix == '.toml' and '# generated-from:' in text:
        return True
    return False


def _agent_provenance_is_external_skill(path: Path, text: str) -> bool:
    """True iff *text* carries a **primary** provenance marker whose generation
    origin identifies an external-skill wrapper (origin prefix ``0-external/``,
    skills.py:500 ``generated_from=f"0-external/{skill_name}@{commit}"``).

    This is the bounded reconciliation predicate (F-01): only primary markers
    (frontmatter ``generated-from:``, HTML ``<!-- agent-meta-provenance: ... -->``,
    TOML ``# generated-from:``) qualify; the secondary ``based-on:`` marker does
    NOT. Pure, no writes; a file with no recognisable external-skill origin
    returns False."""
    generated_from = _parse_frontmatter_yaml(text).get('generated-from')
    if isinstance(generated_from, str) and generated_from.startswith(_EXTERNAL_SKILL_ORIGIN_PREFIX):
        return True
    if path.suffix == '.toml':
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith('# generated-from:'):
                origin = stripped[len('# generated-from:'):].strip()
                if origin.startswith(_EXTERNAL_SKILL_ORIGIN_PREFIX):
                    return True
    for match in re.finditer(r'<!--\s*agent-meta-provenance:\s*(.*?)-->', text, flags=re.DOTALL):
        if f'generated-from={_EXTERNAL_SKILL_ORIGIN_PREFIX}' in match.group(1):
            return True
    return False


def _iter_registry_skill_wrappers(agent_meta_root: Path):
    """Yield ``(skill_name, skill_cfg, wrapper_filename)`` per registry skill."""
    from .skills import load_external_skills_config

    ext_config = load_external_skills_config(agent_meta_root)
    for skill_name, skill_cfg in ext_config.get('skills', {}).items():
        yield skill_name, skill_cfg, f"{skill_cfg.get('role', skill_name)}.md"


def _collect_active_skill_wrapper_filenames(agent_meta_root: Path, config: dict) -> set:
    """Filenames of ``<role>.md`` wrappers skills.py will write this run.

    Derived from the SAME source of truth as ``skills.py``: the registry in
    ``config/skills-registry.yaml`` filtered by ``_skill_is_active`` (role
    defaults to the skill name). Provider-independent — the wrapper filename is
    always ``.md`` regardless of the provider's ``agent_ext`` — so no
    capability gate applies. Replaces the capability-gated
    ``_collect_claude_external_skill_filenames`` (issue #735).
    """
    from .io import _normalize_enabled_config
    from .skills import _skill_is_active

    project_skills = _normalize_enabled_config(config.get('external-skills', {}))
    return {
        filename
        for skill_name, skill_cfg, filename in _iter_registry_skill_wrappers(agent_meta_root)
        if _skill_is_active(skill_name, skill_cfg, project_skills)
    }


def _collect_all_registry_wrapper_filenames(agent_meta_root: Path) -> set:
    """Filenames of ``<role>.md`` wrappers for every skill in the registry,
    active AND inactive (role defaults to the skill name), independent of
    capability. Used only to classify a stale entry's ``reason`` (IC-04): a
    tracked stale file whose name is in this set is a deactivated skill, not a
    removed role.
    """
    return {
        filename
        for _skill_name, _skill_cfg, filename in _iter_registry_skill_wrappers(agent_meta_root)
    }


@dataclass(frozen=True)
class StaleAgentEntry:
    """One removable stale agent file, as planned by :func:`plan_agent_cleanup`."""

    provider: str
    path: str        # project-relative posix path
    reason: str      # "role removed from config" | "skill deactivated"
    tracked: bool    # True = index entry, False = provenance-adopted/reconciled
    adopted: bool    # True = admitted by the reconciliation branch (F-01), not the index


def _agent_glob_patterns(pc: dict) -> list:
    """Candidate glob patterns for a provider's agent dir (IC-04).

    ``*.md`` always, plus ``*<agent_ext>`` when the provider uses a non-markdown
    extension (e.g. ``.toml``), so leftover outputs of an agent_ext switch are
    still seen. Both globs feed the same filename/predicate check, which is
    ext-agnostic (it compares full filenames including the suffix).
    """
    agent_ext = pc.get('agent_ext', '.md')
    patterns = ['*.md']
    if agent_ext != '.md':
        patterns.append(f'*{agent_ext}')
    return patterns


def _iter_agent_candidates(target_dir: Path, pc: dict) -> list:
    """Sorted, de-duplicated files in *target_dir* matching the candidate globs."""
    seen: dict = {}
    for pattern in _agent_glob_patterns(pc):
        for path in target_dir.glob(pattern):
            if path.is_file():
                seen[path.name] = path
    return [seen[name] for name in sorted(seen)]


def _read_text_or_none(path: Path) -> str | None:
    """Fail-soft UTF-8 read: ``None`` when the file cannot be read."""
    try:
        return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None


def _file_has_provenance(path: Path) -> bool:
    """:func:`_agent_has_provenance` on disk; an unreadable file has none."""
    text = _read_text_or_none(path)
    return text is not None and _agent_has_provenance(path, text)


def plan_agent_cleanup(
    target_dir: Path,
    expected_filenames: set,
    provider: str,
    wrapper_filenames: set,
    pc: dict,
    project_root: Path,
) -> list:
    """PURE. Return the ``StaleAgentEntry`` list of agent files that would be
    deleted. Reads the managed index + candidate files only; never writes.

    Single source of truth for the cleanup preview and for
    :func:`_cleanup_stale_agents`. ``provider`` is forwarded verbatim into the
    entries and ``wrapper_filenames`` is used only for reason precedence — no
    provider literal is inspected, so the contract stays provider-agnostic.

    ``previously_managed`` is index-first: a readable index wins even when
    empty; only an absent or unreadable index falls back to the fail-closed
    provenance bootstrap (``_agent_has_provenance``). Foreign files are not
    returned at all; an indexed file without the marker is foreign too, because
    the index still lists a file the user has replaced (#1742).
    """
    if not target_dir.is_dir():
        return []

    index_path = target_dir / _MANAGED_INDEX_FILENAME
    index_readable = False
    previously_managed: set = set()
    if index_path.exists():
        try:
            previously_managed = read_managed_index(index_path)
            index_readable = True
        except (OSError, UnicodeDecodeError):
            index_readable = False

    if not index_readable:
        previously_managed = set()
        for pattern in _agent_glob_patterns(pc):
            previously_managed |= bootstrap_previously_managed(
                target_dir, index_path, pattern,
                content_predicate=_agent_has_provenance,
            )

    entries: list = []
    for candidate in _iter_agent_candidates(target_dir, pc):
        if candidate.name in expected_filenames:
            continue
        if candidate.name in previously_managed:
            if not _file_has_provenance(candidate):
                continue
            # Reason precedence 2/3 (IC-04): a tracked wrapper name means the
            # skill was deactivated; otherwise the role was removed. Step 2
            # keeps tracked=True, step 3 mirrors the admission source (index vs
            # no-index provenance bootstrap).
            if candidate.name in wrapper_filenames:
                reason = 'skill deactivated'
                tracked = True
            else:
                reason = 'role removed from config'
                tracked = index_readable
            entries.append(StaleAgentEntry(
                provider=provider,
                path=_relative_posix(candidate, project_root),
                reason=reason,
                tracked=tracked,
                adopted=False,
            ))
            continue
        if index_readable:
            # Reason precedence 1 (IC-04, F-01): reconciliation branch — an
            # index-unlisted file is adopted only when a *primary* provenance
            # marker names an 0-external/ origin; based-on/marker-less files
            # stay foreign.
            text = _read_text_or_none(candidate)
            if text is not None and _agent_provenance_is_external_skill(candidate, text):
                entries.append(StaleAgentEntry(
                    provider=provider,
                    path=_relative_posix(candidate, project_root),
                    reason='skill deactivated',
                    tracked=False,
                    adopted=True,
                ))
    return entries


def _cleanup_stale_agents(
    target_dir: Path,
    expected_filenames: set,
    provider: str,
    wrapper_filenames: set,
    pc: dict,
    project_root: Path,
    dry_run: bool,
    log: SyncLog,
) -> None:
    """Remove stale agent files and refresh the managed index.

    Uses the pure :func:`plan_agent_cleanup` planner (single source of truth),
    deletes backup-first via ``cleanup_stale_managed_files(backup=True)`` and
    writes the managed index unconditionally (including the empty set). The
    DELETE log reason and sorted order stay byte-identical to the previous
    implementation, so existing log assertions keep holding.
    """
    if not target_dir.exists():
        # #1475 B2/B3: record the would-be managed index even though the tree is
        # absent. The (pending) index is the only source that names the agent
        # files this run would create, so without it a tree-less checkout (fresh
        # ``git archive``/CI, gitignored provider trees) reports every agent key
        # as unmeasured -- and check-only aborts instead of reporting zero
        # changes. Dry-run only: the overlay is a no-op outside a measuring
        # caller, and a write run still creates the tree before this point.
        if dry_run:
            write_managed_index(
                target_dir / _MANAGED_INDEX_FILENAME, expected_filenames, dry_run)
        return

    managed_index = target_dir / _MANAGED_INDEX_FILENAME
    indexed: set = set()
    if managed_index.exists():
        try:
            indexed = read_managed_index(managed_index)
        except (OSError, UnicodeDecodeError) as exc:
            log.warning(
                f"agent_sync: managed index '{managed_index}' is unreadable "
                f"({type(exc).__name__}: {exc}) — falling back to provenance "
                f"bootstrap; non-provenance files are left untouched"
            )

    # The planner is pure, so the files it leaves alone are named here. The index
    # is rewritten without them below, hence one warning per file.
    for candidate in _iter_agent_candidates(target_dir, pc):
        if (candidate.name in indexed - expected_filenames
                and not _file_has_provenance(candidate)):
            log.warning(
                f"agent_sync: '{_relative_posix(candidate, project_root)}' is no longer "
                f"generated and was kept: it carries no agent-meta marker"
            )

    entries = plan_agent_cleanup(
        target_dir, expected_filenames, provider, wrapper_filenames, pc, project_root)
    removable = {Path(entry.path).name for entry in entries}
    cleanup_stale_managed_files(
        target_dir, project_root, removable, set(), log, dry_run,
        'role removed from config', backup=True,
    )

    write_managed_index(managed_index, expected_filenames, dry_run)

def _bootstrap_compact_enabled(
    provider: str,
    variables: dict,
    config: dict | None,
    provider_config: dict | None,
) -> bool:
    """Whether this provider's bootstrap block uses the compact form (#1760).

    The compact bootstrap is part of the ``context-profile: compact`` bundle,
    not only of the explicit ``context_file.mode: compact`` (``COMPACT_MODE``):
    a project that opts into the compact profile while keeping an explicit
    ``context_file.mode: full`` still gets the short registration instruction.
    Shared context files follow the same safe-side downgrade as the context
    renderer (one ``full`` sharer -> full form). Without a config (unit
    callers) the pre-resolved variables are authoritative; no opt-in keeps the
    full form byte-identical.
    """
    if config is not None:
        from .context_profile import (
            resolve_context_profile,
            resolve_shared_file_profile,
        )

        resolved = resolve_context_profile(config, provider)
        if (
            resolved.sources["context_file_mode"] == "explicit"
            and resolved.context_file_mode == "compact"
        ):
            return True
        if provider_config:
            from .context import _shared_context_users

            try:
                shared_users = _shared_context_users(
                    provider, provider_config, config)
            except ValueError:
                shared_users = [provider]
            profiles = [
                resolve_context_profile(config, user) for user in shared_users
            ]
            return resolve_shared_file_profile(profiles) == "compact"
        return resolved.profile == "compact"

    provider_profile = (
        variables.get("_PROVIDER_CONTEXT_PROFILE_VARS") or {}
    ).get(provider)
    if provider_profile is not None:
        if provider_profile.get("CONTEXT_PROFILE_COMPACT") == "true":
            return True
    elif variables.get("CONTEXT_PROFILE_COMPACT") == "true":
        return True
    return variables.get("COMPACT_MODE") == "true"


def _run_provider_bootstrap(
    provider: str,
    pc: dict,
    target_dir: Path,
    project_root: Path,
    variables: dict,
    agent_meta_root: Path,
    dry_run: bool,
    log: SyncLog,
    config: dict | None = None,
    provider_config: dict | None = None,
) -> None:
    """Provider Bootstrap: session-start agent registration for providers whose
    config/provider-bootstrap.yaml entry demands it (Gemini: inject generated
    instructions; ZCode: inject static instructions; Continue: update
    .continue/config.yaml) — Issue #277, unified call site per #628: the
    mechanism/action dispatch lives entirely in BootstrapEngine. The gate is
    registry-driven, not a provider-name literal (provider-agnostic policy:
    dispatch on config keys, never on `if provider == "Name"`).
    """
    from .bootstrap import BootstrapEngine

    if config is not None and provider_config is not None:
        def guard(target_path: Path, content: str) -> None:
            from .context import enforce_context_hard_cap
            enforce_context_hard_cap(
                agent_meta_root, project_root, config, provider_config,
                target_path, content,
            )
    else:
        guard = None

    bootstrap_engine = BootstrapEngine(config_dir=agent_meta_root / "config")
    bootstrap_cfg = bootstrap_engine.get_bootstrap_config(provider)
    if bootstrap_cfg and bootstrap_cfg.get("action") != "none":
        result = bootstrap_engine.run_bootstrap(
            provider, target_dir, project_root,
            dry_run=dry_run, log=log,
            context_file=pc.get("context_file"),
            compact=_bootstrap_compact_enabled(
                provider, variables, config, provider_config
            ),
            agents_label=pc.get("agents_dir", f".{provider.lower()}/agents"),
            hard_cap_guard=guard,
        )
        if bootstrap_cfg.get("action") == "update-config" and result.get("status") == "success":
            rel_target = str(target_dir.relative_to(project_root))
            log.note(rel_target, f"{provider} config updated: {result.get('agent_count', 0)} agents")

def sync_agents_for_provider(agent_meta_root: Path, project_root: Path, config: dict,
                             variables: dict, log: SyncLog, dry_run: bool, provider: str,
                             provider_config: dict, platform_vars: dict | None = None,
                             debug_mode: bool = False,
                             active_set: ActiveSet | None = None):
    """Generate agent files for a specific provider.

    ``active_set`` is the per-sync ActiveSet (IC-17) shared with all other
    generators; standalone callers that pass none get one computed locally.

    Claude:    .claude/agents/<role>.md   — full frontmatter, all fields
    Gemini:    .gemini/agents/<role>.md   — frontmatter without permissionMode/memory
    Continue:  .continue/agents/<role>.md — minimal frontmatter (name, description, alwaysApply: false)
    """
    pc, role_map, overrides, target_dir = _resolve_sync_targets(
        provider, provider_config, agent_meta_root, project_root, config, dry_run, log)
    if pc is None:
        return
    if active_set is None:
        from .active_set import compute_active_set

        active_set = compute_active_set(config, agent_meta_root, project_root, warn_sink=[])

    from .roles import resolve_activation_gates

    gates = resolve_activation_gates(agent_meta_root, config)

    # Hoist the provider-capabilities load out of the per-role loop (quality
    # review finding 2): the artifact-validation flag is read once per provider
    # instead of once per generated artifact.
    artifact_capabilities = _load_artifact_capabilities(agent_meta_root)

    expected_filenames: set = set()
    project_name = config.get('project', {}).get('name', 'unknown')

    # #1187 (T7): per-provider delta counters for AC6, reported once after the
    # role loop. ``chars_removed`` measures paragraph text actually blanked
    # (only for roles whose template carries the placeholder); ``chars_added``
    # measures the pointer text inserted in its place. Both stay zero for
    # ``mode: all`` because no role is excluded and no pointer is inserted.
    roles_seen = 0
    roles_injected = 0
    pointer_lines = 0
    chars_removed = 0
    chars_added = 0
    pc_mode = (variables.get("_PROJECT_CONTEXT_SCOPE") or {}).get("mode", "all")

    # Issue #1181 (T8, D21): deduplicate the global guard-off grant WARN once
    # per role. ``SyncLog.warn`` additionally deduplicates byte-identical
    # messages across providers (the text has no provider name).
    guard_off_logged: set[str] = set()

    for role, source_path in overrides.items():
        skip, filename = _should_skip_role(
            role, source_path, provider, pc, role_map, None,
            config, variables, project_root, target_dir, log, gates=gates,
            active_set=active_set)
        if skip:
            continue
        # IC-10: a project template may extend a framework role only --
        # based-on / project-local bases stop the render before the filename
        # becomes expected (a stale file is then cleaned up, never orphaned).
        if _project_role_composition_blocked(
            role, source_path, agent_meta_root, project_root, log
        ):
            continue

        roles_seen += 1
        expected_filenames.add(filename)
        target_path = safe_path(target_dir, filename)
        content, _can_spawn, rel_source, source_version, description = _compose_role_content(
            source_path, provider, project_name, agent_meta_root, project_root, target_path, log, pc=pc)

        # Merge provider-specific variables (extension paths, snippets dir, parallel patterns, etc.)
        merged_vars = _build_provider_vars(pc, provider, variables, agent_meta_root, config=config,
                                           active_set=active_set)
        # #1187 (T7): measure the paragraph length before T5 blanks it, but
        # only for roles whose composed template actually carries the
        # placeholder — a role without a block occurrence saves no paragraph
        # chars (spec §3.5 / risk table) and contributes only -len(pointer).
        paragraph_chars = (
            len(merged_vars.get("PROJECT_CONTEXT") or "")
            if "{{PROJECT_CONTEXT}}" in content else 0
        )
        # #1187 (T5): decide per role whether the project-context paragraph is
        # embedded. Must run before _apply_content_pipeline (substitute +
        # strip_inactive_conditional_blocks read these values, spec §5.3).
        injected = apply_project_context_scope(
            merged_vars, role, variables.get("_PROJECT_CONTEXT_SCOPE") or {})
        if injected:
            roles_injected += 1
        render_bash = _apply_role_auto_commit_overrides(
            merged_vars, role, agent_meta_root, variables,
            config=config, provider=provider, provider_capabilities=pc,
            log=log, guard_off_logged=guard_off_logged,
        )
        content = _apply_content_pipeline(
            content, config, provider, merged_vars, rel_source,
            platform_vars, agent_meta_root, log,
            role=role, provider_config=provider_config)
        # #1187 (T6): excluded roles lose the paragraph and get exactly one
        # pointer line instead. Runs after substitution/strip so the emptied
        # label can be cleaned up (spec §5.3 step 6, D-2). Injected roles keep
        # byte-identical content (AC2).
        if not injected:
            content = insert_project_context_pointer(
                content, merged_vars["_PROJECT_CONTEXT_POINTER"], role,
                filename, log)
            # #1187 (T7): account for the inserted pointer line and the
            # paragraph text removed from this role's content.
            pointer_lines += 1
            chars_added += len(merged_vars["_PROJECT_CONTEXT_POINTER"])
            chars_removed += paragraph_chars
        content = _finalize_agent_content(
            content, role, filename, source_path, provider, provider_config,
            source_version, description, _can_spawn, config, agent_meta_root,
            project_root, target_path, variables, debug_mode, log,
            provider_capabilities=artifact_capabilities,
            active_set=active_set,
            extra_tools=["Bash"] if render_bash else None)
        _write_agent_file(target_path, content, source_path, agent_meta_root,
                          project_root, config, dry_run, log)

    # External-skill wrappers are provider-independent (skills.py writes
    # ``.claude/agents``-style ``<role>.md`` files for every provider), so the
    # union is unconditional — no ``external-skill-agent-files`` capability
    # gate. The all-registry set feeds reason precedence only (issue #735).
    expected_filenames |= _collect_active_skill_wrapper_filenames(agent_meta_root, config)
    wrapper_filenames = _collect_all_registry_wrapper_filenames(agent_meta_root)

    _cleanup_stale_agents(target_dir, expected_filenames, provider, wrapper_filenames,
                          pc, project_root, dry_run, log)

    # #1187 (T7 / AC6): one delta line per active provider, emitted regardless
    # of dry_run so --check shows the decision before any write. Uses the
    # existing SyncLog API (log.note) like the other project-context notes.
    log.note(
        "project-context-injection",
        f"mode={pc_mode} injected={roles_injected}/{roles_seen} roles, "
        f"pointer={pointer_lines}, chars saved={chars_removed - chars_added} "
        f"(vs mode=all)")

    _run_provider_bootstrap(
        provider, pc, target_dir, project_root, variables, agent_meta_root,
        dry_run, log, config=config, provider_config=provider_config,
    )
