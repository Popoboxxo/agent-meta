"""MCP framework: server registry, rule generation, gitignore management,
provider config generation and secrets template initialisation.

Public interface:
    load_mcp_registry(agent_meta_root)              → dict of server definitions
    resolve_active_mcp_servers(config, root)        → list of active server names
    generate_mcp_artifacts(...)                     → writes rule + provider config files,
                                                      returns gitignore entries
    sync_secrets_template(...)                       → creates/updates .meta-config/secrets.local.yaml
"""
from __future__ import annotations

import re
import threading
from pathlib import Path

from .io import (
    _load_yaml_or_json,
    is_absent_gitignored_target,
    safe_path,
    write_atomic,
    write_checked,
)
from .log import SyncLog
from .registry_query import (  # noqa: F401 (re-exported for callers/tests; issue #613 ABI, sourced from registry_query since #478)
    SECRETS_LOCAL_FILE,
    blocked_tools_of,
    build_mcp_guardrails_list,
    load_mcp_registry,
    resolve_active_mcp_servers,
)
from .rule_index import (
    bootstrap_previously_managed,
    cleanup_stale_managed_files,
    write_managed_index,
)
from .rules import provider_opts_skip, resolve_rules
from .skill_channel import (
    cleanup_stale_skill_channel_rules,
    provider_supports_skill_channel,
    skill_discovery_fields,
    write_skill_channel_managed_index,
    write_skill_channel_rule,
)

MCP_RULE_PREFIX = "mcp-"
# Fallback rules directory for providers without an explicit rules_dir (Claude).
# Mirrors rules.CLAUDE_RULES_DIR to keep MCP rule output aligned with sync_rules().
DEFAULT_RULES_DIR = ".claude/rules"
# Own managed-index filename for mcp-*.md rule files — deliberately separate
# from rules.py's ".agent-meta-managed" (which tracks the rules/ layer sources)
# so the two independent write loops never fight over the same index file.
MCP_MANAGED_INDEX_FILENAME = ".agent-meta-managed-mcp"

# C10 / #1592: secrets.local.yaml is updated via read-modify-write; serialize
# concurrent sync runs in this process so appended keys are not lost.
_SECRETS_TEMPLATE_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Rule content generation
# ---------------------------------------------------------------------------

def _generate_rule_content(
    server_name: str,
    server_def: dict,
    compact: bool = False,
    *,
    agent_meta_root: Path | str | None = None,
    project_root: Path | str | None = None,
) -> str:
    """Build Markdown rule content for one MCP server from registry definition.

    compact=True renders the listen-only variant for embedded context files
    (issue #540 B3): title + one-line purpose + tool allow/block lists +
    connection type as a single pointer line. The Agent-Hinweise prose and the
    generator footer are dropped — both are OVERVIEW/METADATEN per
    docs/guides/context-block-inventory.md. The block lists themselves are
    INSTRUKTION and are NEVER dropped in either mode. Native rule artifacts
    (.claude/rules/mcp-*.md etc., the lazy channel) keep the full variant.
    """
    desc = server_def.get("description", server_name)
    lines: list[str] = [f"# MCP: {server_name}", "", f"> {desc}", "", "---", ""]

    tools = server_def.get("tools", {})
    allowed = tools.get("allowed_tools", [])
    # Legacy ``tools.blocked`` still blocks (consumer catalogs, IC-1): the
    # rendered skill body must never lose a block because of the key rename.
    blocked = blocked_tools_of(server_def)

    if allowed:
        lines += ["## Erlaubte Tools", ""]
        lines += [f"- `{t}`" for t in allowed]
        lines.append("")

    if blocked:
        lines += ["## Verbotene Tools (ABSOLUT — keine Ausnahmen)", ""]
        lines += [f"- `{t}`" for t in blocked]
        lines.append("")

    hint = (server_def.get("agent-hint") or "").strip()
    if hint and not compact:
        lines += ["## Agent-Hinweise", "", hint, ""]

    conn = server_def.get("connection", {})
    if conn:
        conn = resolve_internal_connection_placeholders(
            conn,
            agent_meta_root=agent_meta_root,
            project_root=project_root,
        )
        conn_type = conn.get("type", "")
        if compact:
            # Single METADATA line instead of a URL/command block; details stay
            # discoverable in the registry.
            lines.append(f"**Verbindungstyp:** `{conn_type}` — Details: `config/plugin-catalog.yaml`.")
            lines.append("")
        else:
            lines += ["## Verbindungstyp", ""]
            lines.append(f"- Typ: `{conn_type}`")
            if conn_type == "sse":
                lines.append(f"- URL: `{conn.get('url', '')}` — Wert aus `secrets.local.yaml`")
            elif conn_type == "stdio":
                cmd = conn.get("command", "")
                args = " ".join(str(a) for a in conn.get("args", []))
                lines.append(f"- Kommando: `{cmd} {args}`")
            lines.append("")

    if not compact:
        lines += [
            "---",
            "",
            "*Generiert von agent-meta aus `config/plugin-catalog.yaml` — nicht manuell bearbeiten.*",
        ]
    content = "\n".join(lines) + "\n"
    # Never ship a raw {{VAR}} literal from the registry (issue #810): the
    # connection URL/command/args are catalog placeholders, not resolved
    # values, so normalise them to committed ${ENV_VAR} references.
    return _render_env_references(content)


# ---------------------------------------------------------------------------
# Provider config generation — see scripts/lib/mcp_provider_config.py
# (split out to keep this module under the <=600-line convention). That
# module imports load_mcp_registry/resolve_active_mcp_servers/
# SECRETS_LOCAL_FILE from lib.registry_query directly (issue #478), not from
# here, so this top-level import in the other direction cannot form a cycle
# (issue #613).
# ---------------------------------------------------------------------------

from .mcp_provider_config import (  # noqa: E402, F401 (re-exported for callers/tests)
    INTERNAL_CONNECTION_VARS,
    _update_json_config,
    generate_provider_configs,
    resolve_internal_connection_placeholders,
)

# {{VAR}} placeholders as used by the plugin catalog's `connection` blocks.
_CONNECTION_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def _render_env_references(value: str) -> str:
    """Render registry ``{{VAR}}`` placeholders as committed ``${VAR}`` refs.

    Generated MCP rule/context content must never ship the raw registry
    placeholder (issue #810): the value is intentionally not committed, so the
    shell/vendor-neutral ``${VAR}`` env reference is the correct rendering.
    Provider-agnostic by construction — it only rewrites syntax and never
    resolves a value or branches on a provider name.

    Built-in internal placeholders (e.g. ``{{AGENT_META_ROOT}}``) are resolved
    separately and must not be rewritten as env-var references.
    """
    return _CONNECTION_PLACEHOLDER_RE.sub(
        lambda m: (
            m.group(0)
            if m.group(1) in INTERNAL_CONNECTION_VARS
            else "${" + m.group(1) + "}"
        ),
        value,
    )


def _connection_placeholder_vars(server_def: dict) -> set[str]:
    """Collect every ``{{VAR}}`` name referenced by a server's connection block."""
    found: set[str] = set()

    def collect(value) -> None:
        if isinstance(value, str):
            found.update(_CONNECTION_PLACEHOLDER_RE.findall(value))
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                collect(item)

    collect(server_def.get("connection", {}))
    return found


def _warn_undefined_connection_vars(server_name: str, server_def: dict, log: SyncLog) -> None:
    """Warn about connection placeholders missing from the server's `secrets:`.

    A ``{{VAR}}`` in a connection block is expected to be declared in the
    server's ``secrets:`` list (that is what makes it appear in
    ``secrets.local.yaml`` and become resolvable at runtime). A referenced but
    undeclared variable is exactly the "undefined MCP variable" class from
    issue #810: it would otherwise silently ship as an env reference nobody
    ever gets prompted to set. Detection-only — the value is never invented;
    the placeholder is rendered as ``${VAR}`` by
    :func:`_render_env_references`.
    """
    declared = set(server_def.get("secrets", []) or [])
    undefined = sorted(
        (_connection_placeholder_vars(server_def) - declared) - INTERNAL_CONNECTION_VARS
    )
    for var_name in undefined:
        log.warn(
            f"mcp: server '{server_name}' references {{{{{var_name}}}}} in its "
            f"connection but does not declare it under 'secrets:' — it will be "
            f"rendered as ${{{var_name}}} but never prompted in secrets.local.yaml"
        )


# ---------------------------------------------------------------------------
# Secrets template sync (runs on every sync.py invocation)
# ---------------------------------------------------------------------------

def _required_secrets_by_server(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
) -> dict[str, list[str]]:
    """Map active MCP server → its declared `secrets:` list, skipping servers without any."""
    registry = load_mcp_registry(agent_meta_root, config, project_root)
    if not registry:
        return {}

    active_servers = resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=registry)
    if not active_servers:
        return {}

    required: dict[str, list[str]] = {}
    for server_name in active_servers:
        server_def = registry.get(server_name)
        if not server_def:
            continue
        secrets = server_def.get("secrets", [])
        if secrets:
            required[server_name] = secrets
    return required


def _render_secrets_template(required: dict[str, list[str]]) -> str:
    """Build full secrets.local.yaml content (header + one block per server)."""
    lines: list[str] = [
        "# MCP Secrets — lokale Konfiguration",
        "# ====================================",
        "# NIEMALS committen. Diese Datei ist gitignored.",
        "# Nur Einträge befüllen die im Projekt aktiv genutzt werden.",
        "# Danach: python .agent-meta/scripts/sync.py",
        "",
    ]
    for server_name, secrets in required.items():
        lines.append(f"# ── {server_name} ──")
        for secret in secrets:
            lines.append(f'{secret}: ""')
        lines.append("")
    return "\n".join(lines)


def sync_secrets_template(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Keep .meta-config/secrets.local.yaml prepared for every active MCP server.

    Runs on every sync.py invocation (not just --init), so activating a new MCP
    server (e.g. via /add-mcp-server) immediately preps its required env vars as
    empty placeholders — the "Env Dialog" doesn't need to be filled out by hand
    from config/plugin-catalog.yaml.

    - File missing: write the full template.
    - File exists: append only the secret keys of newly-active servers that
      aren't declared yet. Existing keys/values/comments are never touched or
      reordered, so filled-in secrets survive re-syncs untouched.
    """
    required = _required_secrets_by_server(agent_meta_root, project_root, config)
    if not required:
        return

    target_path = project_root / SECRETS_LOCAL_FILE

    with _SECRETS_TEMPLATE_LOCK:
        if not target_path.exists():
            if is_absent_gitignored_target(target_path, dry_run):
                log.skip(SECRETS_LOCAL_FILE, "absent (target root gitignored)")
                return
            content = _render_secrets_template(required)
            log.action("INIT", SECRETS_LOCAL_FILE, "MCP secrets template (gitignored)")
            if not dry_run:
                write_atomic(target_path, content, private=True)
            return

        existing_data, _ = _load_yaml_or_json(target_path)
        existing_keys = set((existing_data or {}).keys())

        added_lines: list[str] = []
        added_count = 0
        for server_name, secrets in required.items():
            missing = [s for s in secrets if s not in existing_keys]
            if not missing:
                continue
            added_lines.append(f"# ── {server_name} (neu aktiviert) ──")
            for secret in missing:
                added_lines.append(f'{secret}: ""')
                added_count += 1
            added_lines.append("")

        if not added_lines:
            log.skip(SECRETS_LOCAL_FILE, "all required secrets already present")
            return

        log.action(
            "UPDATE", SECRETS_LOCAL_FILE,
            f"appended {added_count} new secret key(s) for newly active MCP server(s)",
        )
        if dry_run:
            return

        existing_text = target_path.read_text(encoding="utf-8")
        if not existing_text.endswith("\n"):
            existing_text += "\n"
        # C10 / #1592: atomic replace with private permissions instead of an
        # in-place write_text() that can truncate the secrets file on crash.
        write_atomic(
            target_path,
            existing_text + "\n" + "\n".join(added_lines).rstrip() + "\n",
            private=True,
        )


# ---------------------------------------------------------------------------
# Artifact generation — main entrypoint called by sync.py
# ---------------------------------------------------------------------------

def generate_mcp_artifacts(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    rules_dir: str | None = None,
    allow_committed_secrets: bool = False,
    registry: dict | None = None,
) -> list[str]:
    """Generate MCP rule files + provider configs for all active servers.

    For each active server (from project.yaml + platform bundles):
      - Rule files by provider channel (config-key selected, no provider-name
        branches): has_rules providers get mcp-<server>.md in their rules_dir
        (or <skills_dir>/mcp-<server>/SKILL.md via the native Skill channel,
        scripts/lib/skill_channel.py PROVIDERS); has_rules:false providers
        WITH a skills_dir (#192 Phase 2 embedded-rules channel) get
        <skills_dir>/mcp-<server>/SKILL.md for every section the shared
        managed block no longer embeds (opts embed: false / channel: skill).
      - Writes/updates committed provider config with ${ENV_VAR} references
      - Writes/updates local provider config with actual values (if secrets.local.yaml exists)

    Returns a list of paths to add to the .gitignore managed block:
      - Provider-specific secrets-file (from ai-providers.yaml mcp-config)
      - .meta-config/secrets.local.yaml (central secret store)

    resolve_rules and the skill-channel helpers are imported at module top
    level (Issue #478): rules depends on registry_query, not on this module,
    so the former deferred import is no longer needed.

    registry: pass an already-loaded load_mcp_registry() result to skip
    re-reading/re-parsing the plugin catalog when the caller has one on hand
    (e.g. sync.py's per-provider loop, which would otherwise reload the same
    on-disk catalog once per active provider).
    """
    if registry is None:
        registry = load_mcp_registry(agent_meta_root, config, project_root)
    if not registry:
        return []

    # No early return on an empty active_servers list here (unlike
    # load_mcp_registry's empty-registry check above): the loops below still
    # need to run with zero entries so cleanup_stale_managed_files() sees an
    # empty now_managed set and removes every previously-generated mcp-*.md
    # rule file — deactivating the last server must not orphan its rule file.
    active_servers = resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=registry)

    # Resolve each active server once: the two rule-generation loops below must
    # not repeat the same "not in registry" warning for the same server.
    active_server_defs: list[tuple[str, dict]] = []
    for server_name in active_servers:
        server_def = registry.get(server_name)
        if not server_def:
            log.warning(f"mcp: server '{server_name}' not in registry — skipping rule generation")
            continue
        active_server_defs.append((server_name, server_def))

    for server_name, server_def in active_server_defs:
        _warn_undefined_connection_vars(server_name, server_def, log)

    pc = provider_config.get(provider, {})
    rule_options = resolve_rules(config, agent_meta_root)
    # Issue #1534: capability-gated SKILL.md discovery fields, resolved once.
    skill_metadata, skill_disable_model_invocation = skill_discovery_fields(
        agent_meta_root, config, provider, log,
    )
    supports_skill_channel = provider_supports_skill_channel(pc)
    skills_dir_rel = pc.get("skills_dir")
    skills_target_dir = (
        (project_root / skills_dir_rel) if (skills_dir_rel and supports_skill_channel) else None
    )
    all_mcp_rule_stems = {f"{MCP_RULE_PREFIX}{s}" for s in registry}
    now_managed_skill_rules: set[str] = set()

    # Issue #192 Phase 2 (selective rule embedding): providers WITHOUT a
    # native rules_dir but with a skills_dir receive the per-server sections
    # the shared managed block no longer embeds (embed: false / channel:
    # skill in rules-presets.yaml) as separate SKILL.md files — the same
    # progressive-disclosure channel sync_embedded_rule_files() uses for
    # rules/ sources. Gated on the read-channel data (IC-15 Nr. 2:
    # lib/rule_channels.lazy_skill_channel -- no native rules channel, but a
    # skills channel), no provider-name branches.
    from .providers import load_provider_capabilities
    from .rule_channels import lazy_skill_channel, merged_caps

    embedded_rules_channel_dir: Path | None = None
    _caps = merged_caps(provider, provider_config, load_provider_capabilities(agent_meta_root))
    if lazy_skill_channel(_caps) and skills_dir_rel:
        embedded_rules_channel_dir = project_root / skills_dir_rel
        if not dry_run:
            embedded_rules_channel_dir.mkdir(parents=True, exist_ok=True)

    # --- Rule file generation ---
    # Providers without an explicit rules_dir (e.g. Claude) fall back to the
    # default .claude/rules directory — mirrors sync_rules() in rules.py.
    effective_rules_dir = rules_dir or DEFAULT_RULES_DIR
    if pc.get("has_rules"):
        target_dir = project_root / effective_rules_dir
        if not dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)

        managed_index_path = target_dir / MCP_MANAGED_INDEX_FILENAME
        previously_managed = bootstrap_previously_managed(
            target_dir, managed_index_path, f"{MCP_RULE_PREFIX}*.md",
            # "mcp-*.md" isn't an exclusive namespace — a manually-authored
            # rule like "mcp-guardrails.md" also matches it. Only files
            # actually generated by _generate_rule_content() carry this
            # footer; without the marker check, bootstrap would wrongly
            # sweep unrelated same-prefixed rules on their very first sync.
            content_marker="config/plugin-catalog.yaml` — nicht manuell bearbeiten",
        )
        now_managed: set[str] = set()

        for server_name, server_def in active_server_defs:
            rule_stem = f"{MCP_RULE_PREFIX}{server_name}"
            opts = rule_options.get(rule_stem, {})
            content = _generate_rule_content(
                server_name,
                server_def,
                agent_meta_root=agent_meta_root,
                project_root=project_root,
            )
            src_label = f"mcp-registry/{server_name}"

            if opts.get("channel") == "skill" and skills_target_dir is not None:
                now_managed_skill_rules.add(rule_stem)
                write_skill_channel_rule(
                    rule_stem, content, opts, skills_target_dir, project_root,
                    log, dry_run, src_label,
                    metadata=skill_metadata,
                    disable_model_invocation=skill_disable_model_invocation,
                )
                continue

            filename = f"{rule_stem}.md"
            target_path = safe_path(target_dir, filename)
            rel_out = str(target_path.relative_to(project_root))
            now_managed.add(filename)

            if write_checked(target_path, content, log, src_label, config=config, dry_run=dry_run):
                log.action("WRITE", rel_out, src_label)
            else:
                log.note_unchanged(rel_out)

        # Remove stale mcp-*.md rule files no longer covered by the current
        # active-server list (server deactivated in project.yaml or removed
        # from config/plugin-catalog.yaml).
        cleanup_stale_managed_files(
            target_dir, project_root, previously_managed, now_managed, log, dry_run,
            "mcp server no longer active/registered",
        )
        write_managed_index(managed_index_path, now_managed, dry_run)

    # #192 Phase 2: write the non-embedded per-server sections for
    # has_rules:false providers into their skills_dir (FULL variant — the
    # files are lazy-loaded, compaction is an embed-only concern).
    if embedded_rules_channel_dir is not None:
        for server_name, server_def in active_server_defs:
            rule_stem = f"{MCP_RULE_PREFIX}{server_name}"
            opts = rule_options.get(rule_stem, {})
            if provider_opts_skip(opts, provider):
                continue
            if not (opts.get("embed") is False or opts.get("channel") == "skill"):
                # Preset says embed (no file-channel flag): the managed block
                # embeds the section — nothing to write here.
                continue
            now_managed_skill_rules.add(rule_stem)
            write_skill_channel_rule(
                rule_stem,
                _generate_rule_content(
                    server_name,
                    server_def,
                    agent_meta_root=agent_meta_root,
                    project_root=project_root,
                ),
                opts,
                embedded_rules_channel_dir,
                project_root,
                log,
                dry_run,
                f"mcp-registry/{server_name}",
                metadata=skill_metadata,
                disable_model_invocation=skill_disable_model_invocation,
            )

    # Skill-channel stale-cleanup + managed-index merge — covers BOTH the
    # native skill channel (has_rules + PROVIDERS, e.g. Claude) and the #192
    # embedded-rules channel (has_rules:false + skills_dir, e.g. Opencode).
    # Universe-scoped to the mcp-* stems so entries owned by other writers of
    # the same shared skills_dir index (rules.py, skills.py) are never touched.
    effective_skill_dir = skills_target_dir or embedded_rules_channel_dir
    if effective_skill_dir is not None:
        cleanup_stale_skill_channel_rules(
            effective_skill_dir, project_root, all_mcp_rule_stems, now_managed_skill_rules,
            log, dry_run, "mcp server rule no longer routed to channel: skill",
        )
        write_skill_channel_managed_index(
            effective_skill_dir, now_managed_skill_rules, dry_run, universe=all_mcp_rule_stems
        )

    # --- Provider config generation ---
    generate_provider_configs(
        agent_meta_root=agent_meta_root,
        project_root=project_root,
        config=config,
        provider_config=provider_config,
        log=log,
        dry_run=dry_run,
        provider=provider,
        allow_committed_secrets=allow_committed_secrets,
    )

    # --- Gitignore entries ---
    gitignore_extras: list[str] = []
    secrets_file = pc.get("mcp-config", {}).get("secrets-file")
    if secrets_file:
        gitignore_extras.append(secrets_file)

    gitignore_extras.append(SECRETS_LOCAL_FILE)

    return gitignore_extras
