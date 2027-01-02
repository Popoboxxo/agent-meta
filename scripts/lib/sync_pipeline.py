"""Sync execution pipeline for the default sync/--init mode (issue #481).

The ``_sync_stage_*`` helpers extracted from ``sync.py::_handle_sync`` live
here; ``_handle_sync`` (now in ``lib/cli_commands.py``, itself moved from
sync.py) keeps the thin orchestrator that calls the stages in the
original order. Extraction is purely mechanical (byte-identical behavior):

- ``log.*`` call order == output order (each stage owns exactly the block
  it was cut from),
- ``sys.exit(1)`` paths stay inside the stages,
- mutable accumulators (``mcp_gitignore_extras``, ``base_gitignore_entries``,
  ``env_gitignore``) cross stage boundaries by reference, exactly like the
  original local variables,
- ``provider_variables`` reference-sharing semantics (shallow copy only for
  ``orchestrator.provider-overrides.<Provider>.mode``; the shared
  ``variables`` dict is otherwise mutated only by the per-provider
  ``PIPELINE_DETAILS_DIR`` write and the per-provider runtime-gate tier
  bundle, both overwritten before each provider renders) are preserved.

Moved helpers found domain homes elsewhere: ``sync_knowledge_engine`` in
``lib/knowledge.py``, ``_probe_inactive_plugins`` in ``lib/plugins.py``,
``_collect_skill_gitignore_entries`` in ``lib/gitignore.py`` (this module
imports them back for the stage bodies).

Only stdlib + lib imports at top level (guard:
``tests/test_import_acyclicity.py``); the import direction is
``sync.py -> lib.sync_pipeline`` and must never be reversed.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

from lib.agent_sync import _agent_has_provenance, sync_agents_for_provider
from lib.artifact_scaffold import scaffold_artifact_dirs
from lib.auto_commit import (
    auto_commit_violations,
    resolve_auto_commit_config,
)
from lib.commands import sync_commands_for_provider
from lib.config import (
    _orch_mode_flags,
    _resolve_orch_mode,
    fill_defaults,
    load_effective_config,
    read_version,
)
from lib.config_audit import audit_config
from lib.context import (
    ensure_gitignore_entries,
    init_claude_personal,
    init_settings_json,
    init_settings_local_json,
    omit_unresolved_placeholder_lines,
    rollback_context_adapters,
    sync_claude_md_static,
    sync_context_for_provider,
    sync_prompts_for_continue,
    sync_snippets_for_provider,
)
from lib.deactivation import is_provider_active
from lib.dod import resolve_dod, resolve_dod_preset_name, resolve_release_gates
from lib.external_tools import (
    generate_external_tool_artifacts,
    render_injection_drift_artifacts,
    scan_injection_drift,
)
from lib.generated_file_drift import (
    FORCE_USER_FILES_NOTICE,
    backup_drifted_files,
    backup_user_original,
    capture_generated_file_hashes,
    confirm_destructive,
    final_content_diff,
    is_backup_name,
    is_drift_detection_enabled,
    load_provider_migrations,
    migrate_managed_artifact,
    prune_sync_backups,
    remove_managed_artifact,
    resolve_drift_findings,
    scan_generated_file_drift,
)
from lib.gitignore import (
    _collect_skill_gitignore_entries,
    collect_provider_roots,
    compute_base_gitignore_entries,
    filter_redundant_provider_entries,
    framework_baseline_entries,
    project_memory_in_use,
    with_agent_memory_keep,
    with_project_rules_keep,
)
from lib.hook_plugins import sync_hook_lib, sync_release_gates
from lib.hooks import sync_hooks
from lib.io import (
    SyncError,
    _write_yaml,
    has_symlink_component,
    record_pending_removal,
    safe_delete_path,
    safe_path,
    write_atomic,
    yaml_document_text,
    yaml_safe_load,
)
from lib.isolation import (
    gate_state_present,
    isolation_exceptions,
    owns_gate_surface,
    reconcile_surface_gate,
    rollback_runtime_gate,
    sync_provider_isolation,
    sync_runtime_gate,
)
from lib.knowledge import sync_knowledge_engine
from lib.log import SyncLog
from lib.mcp import generate_mcp_artifacts, sync_secrets_template
from lib.mcp_deny import sync_mcp_deny
from lib.mcp_health import check_mcp_health
from lib.opencode_v2_config import (
    opencode_writers_reachable,
    sync_opencode_cli_file,
    sync_opencode_v2_managed_keys,
    v2_active,
)
from lib.pipelines import (
    PIPELINES_EFFECTIVE_KEY,
    _safe_load_reflection_pairs,
    apply_overrides,
    load_quality_pipelines,
    resolve_pipeline_details_dir,
    sync_pipeline_detail_files,
)
from lib.platform import (
    PLATFORM_CONFIGS_DIR,
    load_platform_config,
    resolve_platform_defaults,
)
from lib.plugin_export import sync_plugin_export
from lib.hermes_plugin import sync_hermes_plugin
from lib.plugins import _probe_inactive_plugins
from lib.providers import (
    effective_runtime_gate_tier,
    load_provider_capabilities,
    load_providers_config,
    provider_runtime_gate_tier,
    resolve_context_filename,
    resolve_providers,
    runtime_gate_vars,
)
from lib.release_scaffold import scaffold_release_process
from lib.routing_manifest import ROUTING_MODEL_KEY
from lib.repo_containment import (
    TmpSinkError,
    cleanup_tmp_sink,
    ensure_tmp_sink,
    ensure_tmp_sink_gitignore,
    resolve_effective_repo_containment,
)
from lib.rules import (
    collect_rule_sources,
    provider_detail_path_vars,
    resolve_project_rules,
    resolve_rules,
    sync_embedded_rule_files,
    sync_rules,
    sync_speech_mode,
)
from lib.runtime_gate import sync_runtime_gate_plugins
from lib.settings_dirs import (
    STATUS_WRITTEN,
    basetemp_dirs,
    sync_allowed_directories,
)
from lib.settings_flags import (
    STATUS_WRITTEN as FLAG_STATUS_WRITTEN,
    sync_permission_flags,
)
from lib.skill_channel import sweep_orphan_skill_channel_rules
from lib.skills import (
    check_pinned_commits,
    load_external_skills_config,
    sync_external_skills_for_provider,
)
from lib.spec_plan_scaffold import scaffold_spec_plan_dirs
from lib.subagent_permissions import resolve_subagent_permission_provider_vars
from lib.tmp_paths import resolve_tmp_paths
from lib.variables import _provider_topology_flags
from lib.viz import (
    get_gitignore_entries as viz_gitignore_entries,
)

#: Legacy top-level key in ``ai-providers.yaml`` that is not a provider name.
_NON_PROVIDER_KEY = "providers"

# ---------------------------------------------------------------------------
# Sync pipeline stages (execution order)
# ---------------------------------------------------------------------------


def _exit_on_sync_error(label: str, exc: SyncError) -> None:
    """Shared abort handler for the repeated ``except SyncError`` pattern.

    Keeps the historic behaviour (message on stderr, exit 1) while giving every
    stage arm one implementation.
    """
    print(f"\n  !!  {label} aborted: {exc}", file=sys.stderr)
    sys.exit(1)


def _orchestrator_config(config: dict) -> dict:
    """Return the ``orchestrator`` mapping, or ``{}`` for a missing/wrong type."""
    orch = config.get("orchestrator")
    return orch if isinstance(orch, dict) else {}


def _resolve_provider_override(config: dict, provider: str) -> dict | None:
    """Return ``orchestrator.provider-overrides.<provider>`` as a mapping or None.

    Defensive on every level: the section, the overrides mapping and the entry
    itself may be absent, null or a scalar (``provider-overrides:`` with no
    value) -- then there is simply no override to apply.
    """
    overrides = _orchestrator_config(config).get("provider-overrides")
    override = overrides.get(provider) if isinstance(overrides, dict) else None
    return override if isinstance(override, dict) else None


def _sync_stage_config_and_presets(
    agent_meta_root: Path, project_root: Path, config_path: Path,
    config: dict, platforms: list, args: argparse.Namespace, log: SyncLog,
) -> tuple[dict, dict, list, str, dict | None]:
    """Stages 1+2: config auto-fill + reload, provider/DoD/rules-preset
    resolution + logging, platform-config variables.

    Returns ``(config, provider_config, providers, mode, platform_vars)`` —
    the reloaded config must flow back to ``ctx.config`` via the
    orchestrator's final write-back (the original rebind of the local
    ``config`` variable, sync.py L1276).
    """
    # Auto-fill missing config fields with defaults (silent mode — only logs additions).
    # A plain sync leaves the preset/flag defaults virtual (runtime fallbacks +
    # platforms cascade); only --init / --fill-defaults persist them (#1074).
    fill_defaults(config_path, agent_meta_root, log, args.dry_run, silent=True,
                  materialize_presets=bool(getattr(args, "init", False)))
    # Reload config after auto-fill to pick up newly written defaults
    config = load_effective_config(
        config_path, local=not getattr(args, "no_local_config", False), log=log)

    provider_config = load_providers_config(agent_meta_root, config)
    providers = resolve_providers(config, provider_config)
    mode = "init" if args.init else "sync"
    log.note("providers", "active: " + ", ".join(providers))
    # Log resolved DoD
    preset_name = resolve_dod_preset_name(config, agent_meta_root)
    dod_resolved = resolve_dod(config, agent_meta_root)
    dod_summary = ", ".join(f"{k}: {v}" for k, v in dod_resolved.items())
    log.note("DoD", f"preset '{preset_name}' -> {dod_summary}")
    # Log resolved rules-preset
    rules_preset_name = config.get("rules-preset", "default")
    rules_resolved = resolve_rules(config, agent_meta_root)
    if rules_resolved:
        rules_summary = ", ".join(
            f"{r}: {'+'.join(k for k, v in opts.items() if v is not False and v != 'skip') or 'alwaysApply=false'}"
            # Sorted: resolve_rules builds its dict from a set, so the raw order
            # differs between processes (string hash randomisation) and the log
            # line would not be reproducible.
            for r, opts in sorted(rules_resolved.items())
        )
        log.note("rules", f"preset '{rules_preset_name}' -> {rules_summary}")
    else:
        log.note("rules", f"preset '{rules_preset_name}' -> all alwaysApply (default)")
    # Load platform-config variables ({{platform.*}} placeholders)
    platform_vars = load_platform_config(agent_meta_root, project_root, platforms, log)
    if platform_vars is not None:
        log.note("platform-config", f"loaded {len(platform_vars)} platform variable(s) for: {', '.join(platforms)}")
    # The resolved platform-preset snapshot (.meta-config/
    # platform-defaults.resolved.yaml) is a hash-tracked generated file, so it
    # is written LATER -- see _sync_stage_platform_defaults_snapshot(), which
    # runs after the generated-file drift scan.
    return config, provider_config, providers, mode, platform_vars


def _tmp_sink_project_root(config_path: Path, project_root: Path) -> Path:
    """Return the project root = directory containing ``.meta-config/`` (§5.2).

    Mirrors config discovery in ``lib/cli_commands.py``: a config at
    ``<root>/.meta-config/project.yaml`` yields its grandparent; any other
    config path falls back to the caller-provided project root.
    """
    resolved = config_path.resolve()
    if resolved.parent.name == ".meta-config":
        return resolved.parent.parent
    return project_root


def _rel_display(path: Path, root: Path) -> str:
    """Best-effort project-relative display path (absolute path as fallback)."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _sync_stage_tmp_sink(
    project_root: Path, config_path: Path, config: dict,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Stage 2b: provision the repo-containment tmp sink (spec §5.1–5.4).

    Exits with code 2 (via :func:`sys.exit` after a ``log.error``) when a
    tmp-sink filesystem operation fails, e.g. an entry ``cleanup: on-sync``
    cannot remove (FIFO, socket, device node). Continuing would leave the run
    with scratch state its policy promised to have removed, so this stage
    fails closed instead of raising an uncaught traceback. Symlinks and
    junctions are *not* an error: cleanup skips them (and any tree holding one)
    and reports that as a warning in both passes (D9), naming the offending
    path (D9 review F2). A ``--dry-run`` never exits: it reports entries it will
    not delete as *skipped* without claiming they would be deleted.

    Order is significant: an explicit ``cleanup: on-sync`` runs
    BEFORE provisioning, so the self-ignoring fallback file is always
    (re)created after the destructive pruning. The sink directory itself is
    never removed and the default ``cleanup: manual`` never deletes anything.
    All filesystem mutations are suppressed in dry-run (report only).

    The tmp-sink settings are not provider-scoped (only the master switch is
    provider-overridable), so resolution runs once with ``provider=None``.
    """
    dry_run = bool(getattr(args, "dry_run", False))
    root = _tmp_sink_project_root(config_path, project_root)
    effective = resolve_effective_repo_containment(config)
    for finding in effective.findings:
        log.warning(f"repo-containment: {finding.message}")

    try:
        # ADR-01: the central resolver owns the tmp-sink path decision. It is
        # read-only, so dry-run still creates nothing; provisioning and cleanup
        # keep using the repo_containment helpers, which need the effective
        # flags. D9 review F8: resolution runs INSIDE the guarded block,
        # otherwise its TmpSinkError escapes as a traceback instead of Exit 2.
        paths = resolve_tmp_paths(root, config)

        if not paths.enabled:
            log.skip(
                "repo-containment", "tmp-sink disabled — no scratch sink provisioned"
            )
            return

        cleanup = cleanup_tmp_sink(root, effective, dry_run=dry_run)
        if cleanup is not None:
            rel = _rel_display(cleanup.sink_path, root)
            if cleanup.refused_reason:
                # D9 review F1: use-time re-check found the sink swapped after
                # resolution -- nothing was deleted, and the operator must see
                # that the policy did not apply.
                log.warning(
                    "repo-containment: cleanup 'on-sync' refused for "
                    f"{rel}: {cleanup.refused_reason}"
                )
            if cleanup.skipped:
                # D9/F2: dry-run must not stay silent about entries the real
                # run will not delete -- it tells the operator what survives a
                # sync (links/junctions, or entry types cleanup refuses).
                log.warning(
                    "repo-containment: cleanup 'on-sync' "
                    f"skipped {len(cleanup.skipped)} entr(ies) it never deletes "
                    f"(link/junction or unsupported type) in {rel} "
                    f"({', '.join(cleanup.skipped)})"
                )
            if cleanup.skipped_links:
                # D9 review F2: name the offending path, a nested link is otherwise
                # invisible behind its top-level directory.
                log.warning(
                    "repo-containment: cleanup 'on-sync' refused link(s) in "
                    f"{rel}: {', '.join(cleanup.skipped_links)}"
                )
            if not cleanup.refused_reason:
                verb = "would remove" if dry_run else "removed"
                log.warning(
                    "repo-containment: cleanup 'on-sync' is DESTRUCTIVE — "
                    f"{verb} {len(cleanup.removed)} top-level entr(ies) from {rel}"
                )

        sink_dir = ensure_tmp_sink(root, effective, dry_run=dry_run)
        if sink_dir is not None:
            rel = _rel_display(sink_dir, root) + "/"
            if dry_run:
                log.note("repo-containment", f"DRY-RUN: would provision tmp-sink {rel}")
            else:
                log.action("MKDIR", rel, "repo-containment tmp-sink")

        gitignore = ensure_tmp_sink_gitignore(root, effective, dry_run=dry_run)
        if gitignore.refused_reason is not None:
            # #1593: link-safe write refused the fallback -- nothing was
            # written, and the reason names the offending entry.
            log.warning(gitignore.refused_reason)
        elif gitignore.path is not None:
            rel = _rel_display(gitignore.path, root)
            if not gitignore.changed:
                log.note_unchanged(rel)
            elif dry_run:
                log.note("repo-containment", f"DRY-RUN: would write self-ignoring {rel}")
            else:
                log.action("WRITE", rel, "self-ignoring tmp-sink fallback")
    except TmpSinkError as exc:
        # D9 review F8: resolution failures belong to this stage's error
        # contract -> Exit 2.
        log.error("repo-containment", f"tmp-sink resolution failed: {exc}")
        sys.exit(2)
    except OSError as exc:
        # #1594 review F1: fail closed with a clean error instead of an
        # uncaught traceback.
        log.error("repo-containment", f"tmp-sink setup failed: {exc}")
        sys.exit(2)


def _context_auto_generate(config: dict) -> bool:
    """Read context_file.auto_generate from project.yaml (issue #540 Fix 3).

    Default **True** for backward compatibility: every existing project keeps
    its generated context files fresh on sync. ``false`` opts a project into
    the dev-written mode the arXiv:2602.11988 evidence prefers (dev-written
    context files outperform generated ones): sync.py then leaves the static
    header AND the managed block of every context file completely untouched —
    agents/rules/rules-file generation are unaffected. agent-meta never
    generates context content with an LLM (Fix 5: template-based rendering
    only, by architecture), so no separate LLM toggle exists.
    """
    cfg = config.get("context_file", {})
    if not isinstance(cfg, dict):
        return True
    return cfg.get("auto_generate", True) is not False


def _sync_stage_claude_base(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, providers: list, variables: dict,
    args: argparse.Namespace, log: SyncLog,
) -> tuple[bool, dict, list, list]:
    """Stage 3: dedicated-context base syncs + gitignore/env baselines.

    Returns ``(is_claude, gitignore_cfg, base_gitignore_entries,
    env_gitignore)``; the two lists are later mutated by the gitignore
    stage (stage 11) through the same object references.
    """
    # Capability-driven gate (issue #735): the dedicated CLAUDE.md/personal-file
    # and exact-managed-.gitignore path runs when any active provider declares
    # `has_dedicated_context_file` (today: Claude only) — no provider-name
    # branch. The returned flag keeps its historical name for its downstream
    # consumers but no longer literal-matches "Claude".
    # Topology rollback (SPEC-CONTEXT-FILE-MODES-2026-09-13, AC-18): a switch
    # back to `unified` (or a config that never opted in) tears down the adapter
    # artifacts the previous run indexed *before* the unified context writes
    # below, so the shared render is the final state of this run and a following
    # `--check` reports pending == 0. Only index-tracked adapter paths are ever
    # removed (foreign/user files are never touched); a still-needed context
    # file is re-created by the unified render in the same run.
    if _context_auto_generate(config):
        active_providers = [p for p in providers if is_provider_active(config, p)]
        rollback_context_adapters(
            project_root, config, provider_config, active_providers, log, args.dry_run
        )

    is_claude = any(
        provider_config.get(p, {}).get("has_dedicated_context_file", False)
        for p in providers
    )
    # `memory: project` agents keep `.claude/agent-memory/` versionable (#1420).
    gitignore_cfg = with_agent_memory_keep(
        config.get("gitignore", {}), project_memory_in_use(agent_meta_root, config)
    )
    # #1349 (D4): a declared project-owned rule keeps its managed directory
    # versionable under an ignored provider root -- in-memory only, the config
    # file is never mutated (AC-11).
    gitignore_cfg = with_project_rules_keep(
        gitignore_cfg, bool(resolve_project_rules(config, project_root))
    )
    # Base entries of the managed .gitignore block (local/generated/settings
    # categories, custom entries and — when gitignore.ignore-provider-dirs is
    # enabled — whole provider-root directories). Extracted to lib/gitignore.py
    # for unit-testability (issue #557); Claude-gated exactly as before: without
    # Claude only the additive per-provider path further below runs.
    base_gitignore_entries: list[str] = (
        compute_base_gitignore_entries(providers, provider_config, gitignore_cfg,
                                       config.get("repo_containment"))
        if is_claude
        else []
    )
    if is_claude:
        if _context_auto_generate(config):
            sync_claude_md_static(agent_meta_root, project_root, config, variables, log, args.dry_run,
                                  provider_config=provider_config)
        else:
            log.note("CLAUDE.md", "context_file.auto_generate: false — static header left untouched")
            log.warning(
                "context_file.auto_generate: false (S1) — static context "
                "header left untouched; managed block not refreshed"
            )
        init_claude_personal(agent_meta_root, project_root, log, args.dry_run)
    init_settings_json(agent_meta_root, project_root, log, args.dry_run,
                       providers=providers, provider_config=provider_config,
                       variables=variables)
    init_settings_local_json(agent_meta_root, project_root, log, args.dry_run,
                             providers=providers, provider_config=provider_config,
                             variables=variables)
    # Auto-generated env scripts — always gitignored (may contain defaults/secrets).
    env_gitignore = [".meta-config/env.ps1", ".meta-config/env.sh",
                     ".meta-config/env.unset.ps1", ".meta-config/env.unset.sh"]
    sync_secrets_template(agent_meta_root, project_root, config, log, args.dry_run)
    # #1080/D17: advisory MCP health — one WARN per unstartable active server.
    active_cfgs = {p: provider_config[p] for p in providers
                   if p in provider_config and is_provider_active(config, p)}
    check_mcp_health(agent_meta_root, project_root, config, log,
                     provider_cfgs=active_cfgs)
    return is_claude, gitignore_cfg, base_gitignore_entries, env_gitignore


_DISCOVERY_PATH_KEYS = ("agents_dir", "rules_dir", "skills_dir")


def verify_migrated_artifact(path: Path) -> bool:
    """Generic "the new artifact parses/validates" predicate (design §6.2 step 2).

    Provider-agnostic and format-driven: a JSON document must parse as JSON; a
    Markdown document must parse its frontmatter when it carries one (a file
    without frontmatter is valid). Used as the ``verify`` gate before an old
    artifact is removed, so a failed verification keeps the old path alive.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if not text.strip():
        return False
    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            json.loads(text)
        except ValueError:
            return False
        return True
    if suffix in (".md", ".markdown"):
        from .consistency.frontmatter import split_frontmatter

        block, _body = split_frontmatter(text)
        if not block:
            return True
        try:
            yaml_safe_load(re.sub(r"^---\n?|\n?---\s*$", "", block))
        except (yaml.YAMLError, OSError, UnicodeDecodeError, ValueError):
            # #1593 S13: only an unparseable document is a failed verification.
            # An unexpected error (e.g. a missing PyYAML -> SyncError) must
            # surface instead of being reported as "artifact invalid", which
            # would silently keep the old path alive for the wrong reason.
            return False
    return True


def resolve_discovery_paths(provider_cfg: dict) -> dict:
    """Overlay the provider-neutral ``discovery`` path surface onto a provider.

    Path resolution selects ``discovery.<key>`` iff the provider-neutral
    ``agent-discovery`` boolean is exactly ``True`` AND a ``discovery`` mapping
    is present; otherwise the top-level keys win byte-for-byte. Dispatch is on
    the bool + presence of the map — never on a provider name — so a future
    provider that opts in converges automatically.

    Returns the input mapping unchanged when the provider does not opt in
    (identical object, no copy); otherwise a shallow copy with the overlay
    applied. The input mapping is never mutated in either case, but callers
    must not assume a fresh copy when the provider is not opted in.
    """
    if not isinstance(provider_cfg, dict) or provider_cfg.get("agent-discovery") is not True:
        return provider_cfg
    discovery = provider_cfg.get("discovery")
    if not isinstance(discovery, dict):
        return provider_cfg
    resolved = dict(provider_cfg)
    for key in _DISCOVERY_PATH_KEYS:
        value = discovery.get(key)
        if isinstance(value, str) and value:
            resolved[key] = value
    discovery_mcp = discovery.get("mcp-config")
    if isinstance(discovery_mcp, dict):
        merged = dict(provider_cfg.get("mcp-config") or {})
        merged.update(discovery_mcp)
        resolved["mcp-config"] = merged
    return resolved


def _legacy_path_exists(paths: list[Path], log: SyncLog, stage: str) -> bool:
    """Gate predicate for one-time migration stages (#1242).

    True when at least one legacy path exists. Fail-open: an unreadable check
    logs a warning and returns True so the stage runs as before.
    """
    try:
        return any(p.exists() for p in paths)
    except (OSError, ValueError) as exc:
        log.warning(f"{stage}: legacy-path check failed ({exc}); running migration")
        return True


def migrate_discovery_artifacts(
    project_root: Path,
    provider_cfg: dict,
    log: SyncLog,
    dry_run: bool = False,
    ts: str | None = None,
) -> list[dict]:
    """Ordered migration of managed artifacts onto the discovery surface.

    Config-driven (design §6.2.1 / §11.1): only a provider whose
    provider-neutral ``agent-discovery`` bool is ``True`` with a ``discovery``
    map is migrated. The top-level ``agents_dir``/``rules_dir``/``skills_dir``
    are the OLD paths, the ``discovery.*`` values the NEW ones. Each managed
    artifact is migrated through the ordered write-new -> verify -> backup-old
    -> remove-old sequence (backup-first, byte-exact sibling); user-authored
    files are left in place and reported. Empty old dirs are pruned afterwards.
    Returns the per-artifact result dicts.
    """
    if not isinstance(provider_cfg, dict) or provider_cfg.get("agent-discovery") is not True:
        return []
    discovery = provider_cfg.get("discovery")
    if not isinstance(discovery, dict):
        return []
    results: list[dict] = []
    for key in _DISCOVERY_PATH_KEYS:
        old_rel = provider_cfg.get(key)
        new_rel = discovery.get(key)
        if not (
            isinstance(old_rel, str) and old_rel
            and isinstance(new_rel, str) and new_rel
            and old_rel != new_rel
        ):
            continue
        old_dir = project_root / old_rel
        if not old_dir.is_dir():
            continue
        for old_file in sorted(old_dir.rglob("*")):
            if not old_file.is_file() or is_backup_name(old_file.name):
                continue
            relative = old_file.relative_to(old_dir)
            results.append(
                migrate_managed_artifact(
                    old_file,
                    project_root / new_rel / relative,
                    project_root,
                    log,
                    dry_run=dry_run,
                    verify=verify_migrated_artifact,
                    ts=ts,
                )
            )
        if not dry_run:
            _prune_empty_migration_dirs({old_dir})
    return results


def apply_discovery_migration(
    project_root: Path,
    provider_cfg: dict,
    log: SyncLog,
    dry_run: bool = False,
    ts: str | None = None,
) -> tuple[dict, list[dict]]:
    """Resolve the discovery surface and migrate the old managed artifacts.

    Owns the ordering (Task 11): path resolution reads the UNRESOLVED config so
    the migration driver still sees the top-level (old) paths, while the
    returned provider config carries the resolved (new) paths for the writers.
    Returns ``(resolved_provider_cfg, migration_results)``; both are no-ops
    unless the provider-neutral ``agent-discovery`` bool is ``True``.
    """
    resolved = resolve_discovery_paths(provider_cfg)
    if not (isinstance(provider_cfg, dict) and provider_cfg.get("agent-discovery") is True):
        return resolved, []
    discovery = provider_cfg.get("discovery")
    if isinstance(discovery, dict):
        legacy = [
            project_root / provider_cfg[k]
            for k in _DISCOVERY_PATH_KEYS
            if isinstance(provider_cfg.get(k), str) and provider_cfg[k]
            and isinstance(discovery.get(k), str) and discovery[k] != provider_cfg[k]
        ]
        if not _legacy_path_exists(legacy, log, "discovery-migration"):
            return resolved, []
    results = migrate_discovery_artifacts(project_root, provider_cfg, log, dry_run=dry_run, ts=ts)
    return resolved, results


def converge_managed_block_context(
    project_root: Path,
    context_file: str | None,
    variables: dict,
    log: SyncLog,
    dry_run: bool = False,
    agent_meta_root: Path | None = None,
    platform_vars: dict | None = None,
) -> tuple[bool, str | None]:
    """Make the FIRST sync of a config-comment context file the run2 fixpoint.

    ``_sync_continue_context`` scaffolds its context file from a rich project
    template on run 1 and only swaps in the steady-state managed block from run
    2 on, so run1 != run2. This pass applies the steady-state block (the exact
    block every later sync renders) immediately, so ``sha256(run1) ==
    sha256(run2)`` (AC-4). Only the managed block is rewritten; user content
    outside it is preserved byte-for-byte.

    Returns ``(changed, final_content)``: ``changed`` is ``True`` when the file
    changed (or would change in ``dry_run``); ``final_content`` is the computed
    post-cleanup content (``None`` when the file cannot be read). The caller
    feeds ``final_content`` to ``_drop_net_zero_actions`` so the ``--check``
    pending set reflects the final state (design §6.3, F2).
    """
    if not context_file:
        return False, None
    target = safe_path(project_root, context_file)
    if not target.is_file():
        return False, None
    from .context_templates.builder import substitute_managed_block
    from .extensions import render_managed_block

    root = agent_meta_root if agent_meta_root is not None else project_root
    steady = render_managed_block(variables, context_file, log, root)
    if platform_vars is not None:
        from .platform import substitute_platform, warn_unresolved_platform_vars

        steady = substitute_platform(steady, platform_vars, context_file, log)
        warn_unresolved_platform_vars(
            steady, platform_vars, context_file, log, report_missing=False
        )
    # IC-15 Nr. 10 (F-14): the steady block feeds the Continue context file;
    # omit lines whose project variable is unset (study 3.8) so run1 == run2.
    steady = omit_unresolved_placeholder_lines(steady, log, context_file)
    try:
        existing = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(f"{context_file}: cannot read managed-block context: {exc}")
        return False, None
    updated = substitute_managed_block(existing, steady)
    if updated == existing:
        return False, updated
    if not dry_run:
        try:
            write_atomic(target, updated)
        except OSError as exc:
            log.warning(f"{context_file}: cannot write managed-block context: {exc}")
            return False, None
    return True, updated


def _drop_net_zero_actions(
    log: SyncLog, project_root: Path, final_contents: dict,
) -> None:
    """Remove net-zero pending-write actions from ``log.actions`` (design §6.3).

    ``--check`` counts ``log.actions`` as "would write". A file whose computed
    FINAL (post-cleanup) content already equals its on-disk bytes is clean even
    when an intermediate writer recorded a would-be write (net-zero == clean).
    ``final_content_diff`` reports the genuinely changed paths; every other
    entry is net-zero, so its action entries are dropped before the check exit
    code is computed in ``cli_commands._run_common_tail``.
    """
    changed = set(final_content_diff(project_root, final_contents))
    net_zero = [rel for rel in final_contents if rel not in changed]
    if not net_zero:
        return
    markers = [
        f"]  {rel:<50}" if len(rel) <= 50 else f"]  {rel}"
        for rel in net_zero
    ]
    log.actions = [
        action for action in log.actions
        if not any(marker in action for marker in markers)
    ]


def _prune_empty_migration_dirs(dirs: set[Path]) -> None:
    """Remove emptied old-path directories (deepest first, fail-soft)."""
    for directory in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
        try:
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
        except OSError:
            pass


def migrate_provider_paths(
    project_root: Path,
    provider: str,
    provider_cfg: dict,
    log: SyncLog,
    dry_run: bool = False,
    ts: str | None = None,
    migrations: dict | None = None,
    agent_meta_root: Path | None = None,
) -> list[dict]:
    """Map-driven old-path removal (config/provider-migrations.yaml, Task 11).

    AC-22 / design §6.2.1 / spec §11.1: iterate the migration map and run a
    provider's entry only when it has no ``requires-flag`` (default-on, e.g.
    Copilot) OR the named provider-neutral bool is exactly ``True`` (e.g. Gemini
    + ``agent-discovery``). Every ``remove`` target is a managed artifact
    deleted backup-first through :func:`remove_managed_artifact` (managed-marker
    guard + byte-exact ``.sync-backup-<ts>`` sibling); user-authored files are
    preserved untouched, rollback is a rename of the backup back onto the
    original name, and an emptied old directory is pruned.

    Dispatch is on the map + flag name, never on a provider name. The
    ``verify`` step of the ordered sequence (write-new -> verify -> backup-old
    -> remove-old) is covered by :func:`migrate_discovery_artifacts`
    (``verify_migrated_artifact``), which owns the write-new half; this
    delete-only pass relies on the post-write ordering below plus the
    managed-marker guard, because the map carries no new-path column to
    validate against (explicit deferral, review F3).

    Call it AFTER the per-provider writers have written the new paths (stage 6),
    so an old path is only removed once its replacement exists.
    """
    if migrations is None:
        migrations = load_provider_migrations(
            (agent_meta_root if agent_meta_root is not None else project_root) / "config"
        )
    spec = migrations.get(provider)
    if not spec:
        return []
    requires_flag = spec.get("requires-flag")
    if requires_flag and provider_cfg.get(requires_flag) is not True:
        return []
    try:
        legacy = [safe_path(project_root, e["remove"]) for e in spec.get("removals", [])]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning(f"provider-migration[{provider}]: legacy-path check failed ({exc}); running migration")
    else:
        if not _legacy_path_exists(legacy, log, f"provider-migration[{provider}]"):
            return []

    removal_ts = ts or datetime.now().strftime("%Y%m%d-%H%M%S")
    results: list[dict] = []
    emptied_dirs: set[Path] = set()
    for entry in spec.get("removals", []):
        target = safe_path(project_root, entry["remove"])
        if entry.get("kind") == "dir":
            if not target.is_dir():
                continue
            for child in sorted(target.rglob("*")):
                if not child.is_file() or is_backup_name(child.name):
                    continue
                results.append(
                    remove_managed_artifact(
                        child, project_root, log, dry_run=dry_run, ts=removal_ts,
                    )
                )
            emptied_dirs.add(target)
        else:
            if not target.is_file():
                continue
            results.append(
                remove_managed_artifact(
                    target, project_root, log, dry_run=dry_run, ts=removal_ts,
                )
            )
    if not dry_run:
        _prune_empty_migration_dirs(emptied_dirs)
    return results


def apply_provider_migrations(
    project_root: Path,
    agent_meta_root: Path,
    provider_config: dict,
    active_providers,
    log: SyncLog,
    dry_run: bool = False,
    ts: str | None = None,
    migrations: dict | None = None,
) -> dict[str, list[dict]]:
    """Iterate the migration map and run every applicable provider entry.

    The map is the driver (not the provider loop): only ``migrations`` keys are
    visited, providers absent from the config or inactive in this project are
    skipped, and each entry's ``requires-flag`` gate is evaluated inside
    :func:`migrate_provider_paths`. Returns ``{provider: results}``.
    """
    if migrations is None:
        migrations = load_provider_migrations(agent_meta_root / "config")
    active = set(active_providers)
    outcome: dict[str, list[dict]] = {}
    for provider in migrations:
        if provider not in active:
            continue
        pc = provider_config.get(provider)
        if not isinstance(pc, dict):
            continue
        outcome[provider] = migrate_provider_paths(
            project_root, provider, pc, log, dry_run=dry_run, ts=ts, migrations=migrations,
        )
    return outcome


def _sync_stage_contexts(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, providers: list, variables: dict,
    args: argparse.Namespace, log: SyncLog,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> tuple[bool, bool, list]:
    """Stage 4: per-provider context sync loop.

    Returns ``(debug_mode, allow_committed_secrets, mcp_gitignore_extras)`` —
    the flags feed stage 6, the accumulator list is appended to by stage 6
    (by reference) and read by stage 11.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required
    keyword-only (no default: a ``None`` default would let the derive step fall
    back to the empty set and silently render ``subagent`` everywhere). This
    stage is the ONE resolution point of the provider-scoped effective
    topology: ``_provider_topology_flags`` runs exactly once per provider and
    its result is mixed into that provider's ``provider_variables`` — the
    provider-less basis from ``config._build_orch_variables`` is never read by a
    render seam (AC-30 ratchet).
    """
    # Per-provider sync
    debug_mode = config.get("debug-mode", False)
    if debug_mode:
        log.note("debug-mode", "active — injecting debug block into all agents")
    allow_committed_secrets = config.get("allow-committed-secrets", False)
    mcp_gitignore_extras: list[str] = []
    for provider in providers:
        pc = provider_config[provider]
        log.provider_header(provider)
        if not is_provider_active(config, provider):
            log.note("deactivation", f"provider '{provider}' is deactivated — skipping all output")
            log.warning(_deactivated_provider_warning(provider))
            continue
        # Per-provider orchestrator.mode override: orchestrator.provider-overrides.<Provider>.mode
        # takes precedence over the global orchestrator.mode for this provider's
        # generated agents/rules only. Build a shallow copy of `variables` with the
        # recomputed ORCH_MODE_* flags — the shared `variables` dict is never mutated.
        _orch_config = _orchestrator_config(config)
        _provider_override = _resolve_provider_override(config, provider)
        # ONE mode resolution for this provider: it feeds the ORCH_MODE_* flags,
        # the effective-topology helper below and (via variables) the render.
        _provider_mode = _resolve_orch_mode(_orch_config, _provider_override)
        if _provider_override and _provider_override.get("mode") is not None:
            provider_variables = dict(variables)
            provider_variables.update(_orch_mode_flags(_provider_mode))
        else:
            provider_variables = variables
        if not _context_auto_generate(config):
            log.note("context_file", "auto_generate: false — context files left untouched "
                                     "(dev-written mode, issue #540 Fix 3)")
            log.warning(
                f"context_file.auto_generate: false (S1) — provider '{provider}': "
                "context files left untouched; managed block not refreshed"
            )
            continue
        # IC-1428-3: the surface decides the gate tier, not the provider-wide
        # machine flags. ``registry`` is the full capabilities map (the helper
        # extracts the per-provider entry itself). Without a profile the
        # declaration can only cap via ``advisory``, so the default output is
        # unchanged.
        registry = load_provider_capabilities(agent_meta_root)
        caps = registry.get(provider, {})
        tier = effective_runtime_gate_tier(provider, config, provider_config, registry)
        provider_variables = dict(provider_variables)
        provider_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))
        # Effective-topology axis (G2/G3, issue #1190): the provider-less basis
        # from config.py is NOT authoritative. Resolve the position for THIS
        # provider once (same helper/set as emission and rules) and overwrite the
        # basis before any context renderer consumes the dict (AC-20/AC-30).
        provider_variables.update(_provider_topology_flags(
            config,
            provider,
            agent_meta_root=agent_meta_root,
            mode=_provider_mode,
            active_set=active_set,
        ))
        # Path migration (Task 11): resolve the discovery surface for every
        # writer/renderer below and move the managed artifacts off the old paths
        # (backup-first, user files untouched). Config-driven no-op unless
        # `agent-discovery: true`; the helper owns the resolve-before-migrate
        # ordering so the old top-level paths are still visible to the driver.
        pc, _migration = apply_discovery_migration(project_root, pc, log, dry_run=args.dry_run)
        provider_config[provider] = pc
        # #1682: context files embed rules (AGENTS.md group), so the same
        # provider-scoped lazy-detail paths must reach the Stage-4 render.
        provider_variables.update(
            provider_detail_path_vars(pc, provider, provider_variables)
        )
        sync_context_for_provider(agent_meta_root, project_root, config, provider_variables,
                                  log, args.dry_run, provider, provider_config,
                                  platform_vars=platform_vars, active_set=active_set)
        # Continue run1 fixpoint (AC-4): a scaffolded config-comment context file
        # gets the steady-state managed block immediately, capability-gated —
        # never by provider name.
        if "context-config-comment" in (pc.get("capabilities") or []):
            _changed, final_content = converge_managed_block_context(
                project_root, pc.get("context_file"), provider_variables, log,
                dry_run=args.dry_run, agent_meta_root=agent_meta_root,
                platform_vars=platform_vars,
            )
            if final_content is not None:
                # Design §6.3 (F2): reconcile the pending set against the
                # FINAL post-cleanup content so a net-zero context write does
                # not make `--check` report a phantom change.
                _drop_net_zero_actions(
                    log, project_root, {str(pc.get("context_file")): final_content},
                )
    return debug_mode, allow_committed_secrets, mcp_gitignore_extras


def sync_version_bookkeeping(
    agent_meta_root: Path,
    project_root: Path,
    config_path: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Report a divergence between the deployed agent-meta version and the
    `project.yaml: agent-meta-version` key (issue #1390).

    Deliberate reversal of issue #720 part A, which silently rewrote the key
    after every sync. The checkout's ``VERSION`` is the single source of truth
    for what is deployed; ``project.yaml: agent-meta-version`` is only an
    optional expectation/pin. Silently correcting the pin hid two real
    situations: a deliberately pinned (older) version, and a project whose
    config file is not ours to edit. So a divergence is now a visible WARNING
    naming both values and the file to look at -- never a write.

    Dry-run must warn as well (a warning is not a write), and ``log.warn``
    deduplicates by message, so the warning appears once per sync run.
    ``dry_run`` is kept in the signature for existing callers (the behaviour no
    longer differs between modes).

    The warning deliberately offers only the *reachable* remedy ("move the pin
    to the checkout version"). Deleting the key is not a durable state: the
    same sync auto-fills it from ``config_field_defaults()``
    (``config.py``, called from the config stage right before this one), so a
    keyless config gets the key re-materialised on every run.
    """
    actual_version = read_version(agent_meta_root)
    if actual_version == "unknown":
        return  # no VERSION file to trust -- nothing to compare against
    current = config.get("agent-meta-version")
    if current is None or current == actual_version:
        return  # no pin, or the pin matches the deployed version

    rel = (str(config_path.relative_to(project_root))
           if project_root in config_path.parents else config_path.name)
    log.warning(
        f"agent-meta-version mismatch in {rel}: pinned {current!r}, "
        f"checkout VERSION is {actual_version!r}. The checkout is authoritative; "
        f"update the pin to {actual_version!r} in {rel} (sync never rewrites it)."
    )


def _cleanup_inactive_agents(
    agents_dir: Path, project_root: Path, log: SyncLog, dry_run: bool, reason: str,
) -> set[Path]:
    """Delete the generated agent files of an inactive provider, backup-first.

    The managed index is authoritative (#1753): only index-listed names that
    still carry the provenance marker are deleted. A user-renamed copy (same
    provenance, different name, not in the index) is left alone. When the index
    is missing or unreadable, fall back to the legacy provenance scan to avoid
    leaking generated files. Symlinks, backups and everything else stay.
    Returns the files that are gone without leaving a backup sibling, i.e. the
    managed index.
    """
    from lib.rule_index import (
        MANAGED_INDEX_FILENAME,
        cleanup_stale_managed_files,
        read_managed_index,
    )

    index = agents_dir / MANAGED_INDEX_FILENAME
    index_entries: set[str] | None = None
    if not index.is_symlink() and index.is_file():
        try:
            index_entries = read_managed_index(index)
        except (OSError, UnicodeDecodeError):
            index_entries = None  # unreadable: fall back to legacy scan

    generated: set[str] = set()
    if index_entries is not None:
        # Authoritative: only index-listed names that still have provenance.
        for name in index_entries:
            path = agents_dir / name
            if path.is_symlink() or not path.is_file() or is_backup_name(path.name):
                continue
            try:
                if _agent_has_provenance(path, path.read_text(encoding="utf-8")):
                    generated.add(name)
            except (OSError, UnicodeDecodeError):
                continue  # unreadable: ownership is not proven
    else:
        # Legacy fallback (no readable index): scan to avoid leaks.
        for path in agents_dir.iterdir():
            if path.is_symlink() or not path.is_file() or is_backup_name(path.name):
                continue
            try:
                if _agent_has_provenance(path, path.read_text(encoding="utf-8")):
                    generated.add(path.name)
            except (OSError, UnicodeDecodeError):
                continue  # unreadable: ownership is not proven

    cleanup_stale_managed_files(
        agents_dir, project_root, generated, set(), log, dry_run, reason, backup=True)

    if index_entries is None or index.is_symlink() or not index.is_file():
        return set()
    try:
        still_owned = not dry_run and any(
            (agents_dir / name).is_file() for name in index_entries & generated)
        if still_owned:
            return set()  # a backup or delete failed; the next sync retries
        if dry_run:
            record_pending_removal(index)
        else:
            index.unlink()
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(f"provider-cleanup: managed index '{index}' was kept: {exc}")
        return set()
    log.action("DELETE", index.relative_to(project_root).as_posix(), reason)
    return {index}


def _cleanup_inactive_context_file(
    context_file: Path, rel: str, project_root: Path, prov: str,
    log: SyncLog, dry_run: bool, reason: str,
) -> None:
    """Delete the context file of an inactive provider, only with consent (#1742)."""
    if has_symlink_component(project_root, rel):
        log.warning(f"provider-cleanup: '{rel}' was kept: it is reached through a symlink")
        return
    kept = f"provider-cleanup: '{rel}' was kept although provider '{prov}' is not active"
    if not confirm_destructive(f"{rel} (Provider nicht aktiv) löschen?", log, dry_run):
        log.warning(f"{kept}. {FORCE_USER_FILES_NOTICE}")
        return
    if not backup_user_original(context_file, rel, log, dry_run, label="context") and (
        # The flag never covers a delete without a backup.
        log.force_user_files
        or not confirm_destructive(f"{rel} ohne Sicherung löschen?", log, dry_run)
    ):
        log.warning(f"{kept}: it could not be backed up. {FORCE_USER_FILES_NOTICE}")
        return
    if dry_run:
        record_pending_removal(context_file)
    else:
        try:
            context_file.unlink()
        except OSError as exc:
            log.warning(f"{kept}: {type(exc).__name__}: {exc}")
            return
    log.action("DELETE", rel, reason)


def _prune_empty_tree(top: Path, gone: set[Path], log: SyncLog, dry_run: bool) -> bool:
    """``rmdir`` *top* and its subdirectories when they hold no file or symlink.

    *gone* lists files that are already removed (dry run: would be removed).
    Returns True when the tree is (dry run: would be) removed.
    """
    if not top.is_dir():
        return False
    directories: list[Path] = []
    try:
        for base, subdirs, files in os.walk(top, topdown=False, followlinks=False):
            here = Path(base)
            if any(here / f not in gone for f in files) or any(
                (here / d).is_symlink() for d in subdirs
            ):
                return False
            directories.append(here)
        if not dry_run:
            for directory in directories:
                directory.rmdir()
    except OSError as e:
        # Best-effort cleanup only: a leftover provider directory has no
        # correctness impact and must not abort the rest of the sync.
        # Suppression rationale: SyncLog.debug(target, msg) isn't
        # logging.debug(msg, *args) — same linter false positive class as
        # pre-#574 SyncLog.info.
        log.debug("provider-cleanup", f"could not prune '{top}': {type(e).__name__}: {e}")  # noqa: PLE1205
        return False
    return True


def _sync_stage_legacy_cleanup(
    project_root: Path, config: dict, provider_config: dict,
    providers: list, args: argparse.Namespace, log: SyncLog,
) -> None:
    """Stage 5: cleanup legacy files for removed providers.

    Runs for every provider that is not active, including ones the project never
    configured, so nothing is deleted without proof of ownership (generated
    agents) or explicit consent (context files), and never through a symlink.
    """
    all_known_providers = provider_config.keys()
    active_context_files = set()
    active_agents_dirs = set()
    for prov in providers:
        if prov == _NON_PROVIDER_KEY: continue
        if is_provider_active(config, prov):
            pc = provider_config.get(prov, {})
            active_agents_dirs.add(
                (project_root / (pc.get("agents_dir") or f".{prov.lower()}/agents")).resolve())
            # `context_file: null` is the declared "this provider has no
            # repo-level context file" state (e.g. a profile/plugin-based
            # provider, #800). Such a provider contributes nothing here.
            if pc.get("context_file"):
                c_file = resolve_context_filename(pc["context_file"], prov, pc)
                active_context_files.add(c_file)

    handled_context_files: set[str] = set()
    for prov in all_known_providers:
        if prov == _NON_PROVIDER_KEY: continue  # not a provider
        if prov not in providers or not is_provider_active(config, prov):
            pc = provider_config.get(prov, {})

            # Default paths if missing from config
            a_dir = pc.get("agents_dir", f".{prov.lower()}/agents")
            # No context filename declared => nothing to clean up for it.
            c_file = (
                resolve_context_filename(pc["context_file"], prov, pc)
                if pc.get("context_file") else None
            )
            _isolation_dirs = pc.get("isolation-dirs") or [f".{prov.lower()}/"]
            prov_dir_name = _isolation_dirs[0].rstrip("/")

            # Containment: every destructive target derived from provider
            # config must stay strictly inside the project root. Validate all
            # three before any mutation (rollback or delete) so an escaping
            # config entry blocks the provider cleanup fail-closed (#1592).
            project_root_resolved = project_root.resolve()
            agents_dir = safe_delete_path(project_root, a_dir)
            context_file = (
                safe_delete_path(project_root, c_file) if c_file else None
            )
            prov_dir = safe_delete_path(project_root, prov_dir_name)

            # #1020 (b): the per-provider stage never runs for a removed /
            # deactivated provider, so its managed gate record would survive
            # while the state file (inside the provider directory) is deleted —
            # an unowned deny in the shared document. Roll the managed keys
            # back BEFORE the provider directory is pruned. Ownership-guarded
            # and state-guarded: a foreign provider and a provider without gate
            # state are no-ops.
            rollback_runtime_gate(
                project_root, prov, provider_config, log, args.dry_run,
                config=config, include_isolation_deny=True,
            )

            reason = f"provider {prov} removed"
            linked = [d for d in (a_dir, prov_dir_name) if has_symlink_component(project_root, d)]
            gone: set[Path] = set()
            if linked:
                log.warning(
                    f"provider-cleanup: '{linked[0]}' was kept: it is reached through a symlink")
            elif agents_dir.is_dir() and agents_dir not in active_agents_dirs:
                gone = _cleanup_inactive_agents(
                    agents_dir, project_root_resolved, log, args.dry_run, reason)
                if _prune_empty_tree(agents_dir, gone, log, args.dry_run):
                    log.action(
                        "DELETE", agents_dir.relative_to(project_root_resolved).as_posix(), reason)

            if (
                context_file is not None
                and context_file.is_file()
                and c_file not in active_context_files
                and c_file not in handled_context_files
            ):
                handled_context_files.add(c_file)
                _cleanup_inactive_context_file(
                    context_file, c_file, project_root, prov, log, args.dry_run, reason)

            # Cleanup parent provider directory if empty. Resolved from this
            # provider's own isolation-dirs (config/ai-providers.yaml) instead
            # of a hardcoded per-provider string exception (issue #631) — e.g.
            # Copilot's ".github/copilot/" doesn't follow the ".<name>/"
            # convention every other provider uses.
            if not linked and _prune_empty_tree(prov_dir, gone, log, args.dry_run):
                rel_prov = prov_dir.relative_to(project_root_resolved).as_posix()
                if args.dry_run:
                    # Not an action: other stages recreate empty directories of
                    # inactive providers, so `--check` would report endless drift.
                    log.note(rel_prov, f"empty provider directory {prov} would be pruned")
                else:
                    log.action("DELETE", rel_prov, f"empty provider directory {prov} pruned")


# OQ-2 (#1081, #1270): bounded backup retention. A backup is pruned when
# `SYNC_BACKUP_MAX_PER_SOURCE` newer ones of its source exist OR when it is
# older than `SYNC_BACKUP_MAX_AGE_DAYS` (count OR age).
#
# These three constants are THE documented defaults for the config keys
# `sync.backup-retention.{keep,max-age-days,max-total}` (issue #1391), resolved
# by `resolve_backup_retention()`. Do not read them directly at call sites that
# have a project config at hand.
SYNC_BACKUP_MAX_AGE_DAYS = 30
SYNC_BACKUP_MAX_PER_SOURCE = 3
# #1195: per-directory cap; the newest backup of every source is never pruned.
SYNC_BACKUP_MAX_TOTAL_PER_DIR = 30

# Documented minimums of the `sync.backup-retention` keys (schema-enforced).
_BACKUP_RETENTION_MINIMUMS = {"keep": 1, "max-age-days": 0, "max-total": 1}


def _retention_int(section: dict, key: str, default: int) -> int:
    """*section[key]* as int, else *default* (bools and short values rejected)."""
    raw = section.get(key)
    if isinstance(raw, bool):
        return default
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, str):
        try:
            value = int(raw.strip())
        except ValueError:
            return default
    else:
        return default
    return value if value >= _BACKUP_RETENTION_MINIMUMS[key] else default


def resolve_backup_retention(config: dict) -> tuple[int, int, int]:
    """Resolve ``(keep, max_age_days, max_total)`` from *config* (issue #1391).

    Reads ``sync.backup-retention`` with keys ``keep``, ``max-age-days`` and
    ``max-total``. Missing, non-mapping or invalid values (non-integers,
    booleans, values below the documented minimum) fall back per key to
    ``SYNC_BACKUP_MAX_PER_SOURCE`` / ``SYNC_BACKUP_MAX_AGE_DAYS`` /
    ``SYNC_BACKUP_MAX_TOTAL_PER_DIR``; unknown keys are ignored. A config
    without the section therefore yields the historical 3 / 30 / 30 policy.
    """
    section: dict = {}
    if isinstance(config, dict):
        sync_cfg = config.get("sync")
        if isinstance(sync_cfg, dict):
            retention = sync_cfg.get("backup-retention")
            if isinstance(retention, dict):
                section = retention
    return (
        _retention_int(section, "keep", SYNC_BACKUP_MAX_PER_SOURCE),
        _retention_int(section, "max-age-days", SYNC_BACKUP_MAX_AGE_DAYS),
        _retention_int(section, "max-total", SYNC_BACKUP_MAX_TOTAL_PER_DIR),
    )


def _deactivated_provider_warning(provider: str) -> str:
    """Shared S2 message; identical text dedupes across pipeline stages."""
    return (
        f"provider '{provider}' is deactivated (S2) — output skipped; "
        "managed context/index not refreshed"
    )


def _managed_dirs_for_prune(
    project_root: Path, config: dict, provider_config: dict,
) -> list[Path]:
    """Managed directories per active provider, for backup pruning.

    Mirrors the ``dir_specs`` of ``generated_file_drift._iter_managed_files``
    (the single source of truth for which directories carry a managed index)
    so the prune wiring needs no second public API on the drift module. A
    directory that was fully emptied by cleanup (all roles removed) is still
    enumerated, which a managed-file-derived listing would miss.
    """
    # The project root itself carries root-level backups (e.g. CLAUDE.md); only
    # direct children named `*.sync-backup-<ts>` are ever candidates (#1270).
    dirs: list[Path] = [project_root]
    seen: set[Path] = {project_root}
    for provider, pc in provider_config.items():
        if not is_provider_active(config, provider):
            continue
        specs: list[str] = [
            pc.get("skills_dir", ".claude/skills"),
            pc.get("agents_dir", ".claude/agents"),
        ]
        if pc.get("has_hooks", False):
            specs.append(pc.get("hooks_dir", ".claude/hooks"))
        if pc.get("has_rules", False):
            specs.append(pc.get("rules_dir", ".claude/rules"))
        if pc.get("has_commands", False):
            specs.append(pc.get("commands_dir", ".claude/commands"))
        # #1161 Pkt 4: backups written next to the context file live in its
        # parent directory, which may not be any of the managed dirs above
        # (e.g. a context file under docs/ or a provider-specific subdir).
        if pc.get("context_file"):
            specs.append(str(Path(pc["context_file"]).parent))
        specs.append(resolve_pipeline_details_dir(pc, provider))
        for rel in specs:
            if not rel:
                continue
            base = project_root / rel
            if not base.is_dir():
                continue
            candidates = [base]
            try:
                candidates += [
                    child for child in sorted(base.iterdir())
                    if child.is_dir() and (child / ".agent-meta-managed").exists()
                ]
            except OSError:
                pass
            for candidate in candidates:
                if candidate not in seen:
                    seen.add(candidate)
                    dirs.append(candidate)
    return dirs


def _prune_managed_sync_backups(
    project_root: Path, config: dict, provider_config: dict,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Bound ``*.sync-backup-*`` growth after the drift stage (AC-09/OQ-2)."""
    keep, max_age_days, max_total = resolve_backup_retention(config)
    for managed_dir in _managed_dirs_for_prune(project_root, config, provider_config):
        prune_sync_backups(
            managed_dir, project_root, log, args.dry_run,
            max_age_days=max_age_days,
            max_per_source=keep,
            max_total=max_total,
        )


def _project_relative(path, project_root: Path) -> str:
    """Best-effort project-relative posix string for a writer target."""
    try:
        return Path(path).relative_to(project_root).as_posix()
    except ValueError:
        return Path(path).as_posix()


@contextlib.contextmanager
def _track_writer_targets(project_root: Path, sink: set[str]):
    """Record every path a writer handles while the context is active.

    The drift decision (``resolve_drift_findings``) must distinguish a stale
    hash baseline from a manual edit no writer regenerated. The only reliable
    signal is whether a writer handled the path in this run. Writers funnel
    through ``lib.io.write_checked`` / ``lib.io.write_atomic``; wrapping both
    here records the path even when ``write_checked`` skips the write because
    the generated content is already on disk (the stale-baseline case).

    The wrapper is installed on ``lib.io`` and on every already-imported
    module that bound the function directly (``from lib.io import ...``), so
    existing writer modules are covered. Modules imported lazily during the
    stage pick up the wrapper from ``lib.io``. Always restored in ``finally``.
    """
    from lib import io as io_mod

    originals = {
        "write_atomic": io_mod.write_atomic,
        "write_checked": io_mod.write_checked,
    }

    def _make_wrapper(name: str, original):
        def tracked(path, *args, **kwargs):
            sink.add(_project_relative(path, project_root))
            return original(path, *args, **kwargs)

        tracked.__name__ = f"tracked_{name}"
        tracked.__doc__ = f"Tracking wrapper around lib.io.{name}."
        return tracked

    wrapped = {name: _make_wrapper(name, orig) for name, orig in originals.items()}

    for name, wrapper in wrapped.items():
        setattr(io_mod, name, wrapper)
    # Patch direct `from lib.io import ...` bindings already in module globals.
    for module in list(sys.modules.values()):
        if module is None:
            continue
        for name, original in originals.items():
            if getattr(module, name, None) is original:
                setattr(module, name, wrapped[name])
    try:
        yield sink
    finally:
        for module in list(sys.modules.values()):
            if module is None:
                continue
            for name, wrapper in wrapped.items():
                if getattr(module, name, None) is wrapper:
                    setattr(module, name, originals[name])
        for name, original in originals.items():
            setattr(io_mod, name, original)


def _sync_stage_generated_file_drift_scan(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, args: argparse.Namespace, log: SyncLog,
) -> list[dict]:
    """Early drift scan -- runs BEFORE _sync_stage_per_provider overwrites
    anything, so it can still capture the pre-overwrite content of a
    manually edited file.

    The scan itself only collects findings (each carrying ``pre_text``); the
    real-vs-stale decision, the backup and the warning happen in
    _sync_stage_generated_file_drift_resolve() AFTER the writers ran
    (issue #1081: a stale hash baseline is not a manual edit)."""
    findings: list[dict] = []
    if not is_drift_detection_enabled(config):
        log.skip("generated-file-drift-scan", "disabled (drift-detection.enabled: false)")
    else:
        findings = scan_generated_file_drift(agent_meta_root, project_root, config, provider_config)

    # AC-09/OQ-2 (R-02): the backup pruner runs **unconditionally** -- also when
    # drift detection is disabled -- because cleanup backups (IC-05) are written
    # outside this stage. Gating it behind the drift-enabled guard left the
    # `.sync-backup-*` growth unbounded with `drift-detection.enabled: false`.
    _prune_managed_sync_backups(project_root, config, provider_config, args, log)
    return findings


def _sync_stage_generated_file_drift_resolve(
    project_root: Path, findings: list[dict], args: argparse.Namespace, log: SyncLog,
    written_paths: set[str] | None = None,
) -> None:
    """Post-writer drift decision: back up and warn only for real edits.

    Runs after _sync_stage_per_provider, so it can compare the now-written
    file against the ``pre_text`` captured by the scan. Equal content *and* a
    writer that handled the path means the baseline was stale, not that the
    user edited the file -- no backup, no warning (issue #1081). Equal content
    on a path no writer handled is a real edit the sync did not overwrite;
    it is warned about and backed up all the same (advisory: written-paths).

    This stage is also called from the abort path (``_handle_sync`` finally),
    so the backup safety net is written even when a later stage raises or
    exits before the normal stage-12b position.
    """
    if not findings:
        return
    real = resolve_drift_findings(
        findings, project_root, log, args.dry_run, written_paths=written_paths)
    backups = backup_drifted_files(real, project_root, log, args.dry_run)
    backup_name_by_source = {
        backup.rsplit(".sync-backup-", 1)[0]: Path(backup).name for backup in backups
    }
    for finding in real:
        backup_name = backup_name_by_source.get(finding["path"])
        backup_note = f" Backup written to {backup_name}." if backup_name else ""
        if finding.get("overwritten", True):
            outcome = "this sync overwrote it"
        else:
            outcome = "no writer rewrote it in this run, so the edit is still on disk"
        log.warning(
            f"generated-file-drift: '{finding['path']}' was manually edited "
            f"since the last sync (provider '{finding['provider']}') -- {outcome}."
            f"{backup_note} Add it to "
            ".meta-config/drift-allowlist.yaml if this edit should be "
            "preserved going forward."
        )


def _sync_stage_platform_defaults_snapshot(
    agent_meta_root: Path, project_root: Path, platforms: list,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Materialize .meta-config/platform-defaults.resolved.yaml -- the
    human-visible resolved platform-preset snapshot (design spec Architektur
    §4). Informational only, NOT part of the resolution path itself
    (apply_platform_variable_cascade()/resolve_dod_preset_name()/
    resolve_conventions() all call resolve_platform_defaults() directly).

    MUST run AFTER _sync_stage_generated_file_drift_scan: this file is a
    hash-tracked generated file (generated_file_drift.
    PLATFORM_DEFAULTS_RESOLVED_REL), so writing it before the scan would
    overwrite a manual edit before the scan could flag it -- the exact
    invariant the drift scan documents.
    """
    resolved = resolve_platform_defaults(
        platforms, agent_meta_root / PLATFORM_CONFIGS_DIR, log=log)
    if args.dry_run:
        # #1475/B2: a direct writer has to record its would-be content itself,
        # or a measured run cannot see this generated file at all.
        from .io import record_pending  # noqa: PLC0415 - avoids a cycle

        record_pending(
            project_root / ".meta-config" / "platform-defaults.resolved.yaml",
            yaml_document_text(resolved),
        )
        return
    _write_yaml(
        project_root / ".meta-config" / "platform-defaults.resolved.yaml",
        resolved,
    )


def _skill_channel_universe(
    agent_meta_root: Path, config: dict, project_root: Path,
    mcp_registry: dict | None = None, external_tools_registry: dict | None = None,
) -> set[str]:
    """Union of every writer's possible stems for a shared skills_dir.

    Writers of ``<skills_dir>/.agent-meta-managed`` (merge-mode shared index):
      - rules/ sources via channel: skill / embed: false (rules.py)
      - mcp-<server> sections (mcp.py)
      - tool-<name> sections (external_tools.py)
      - external-skill sync (skills.py, universe = skills-registry keys)
    A stem missing from this union is owned by nobody and safe to sweep (see
    skill_channel.sweep_orphan_skill_channel_rules). All four writers clean
    only within their own current universe, so a stem that disappears from
    ALL sources (e.g. a deleted rule file) would otherwise be orphaned
    forever.

    mcp_registry/external_tools_registry: pass already-loaded registries to
    skip re-reading/re-parsing the plugin catalog when the caller has one on
    hand (e.g. sync.py's per-provider loop).
    """
    platforms = config.get("platforms", [])
    universe = {
        Path(source.output_name).stem
        for source in collect_rule_sources(
            agent_meta_root, platforms, config=config, project_root=project_root,
        )
    }
    # Project layer (#1349, AC-16): a project rule routed to the skill channel
    # owns its SKILL.md. collect_rule_sources already yields it today; the
    # explicit union keeps the sweep protection from silently depending on that
    # collection's filtering -- a missing stem here deletes the rule as orphan.
    universe |= {rule.name for rule in resolve_project_rules(config, project_root)}
    from lib.external_tools import load_external_tools_registry
    from lib.mcp import load_mcp_registry
    from lib.skills import load_external_skills_config

    if mcp_registry is None:
        mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
    if external_tools_registry is None:
        external_tools_registry = load_external_tools_registry(agent_meta_root, config, project_root)
    universe |= {f"mcp-{s}" for s in mcp_registry}
    universe |= {f"tool-{t}" for t in external_tools_registry}
    universe |= set((load_external_skills_config(agent_meta_root).get("skills") or {}).keys())
    return universe


def _cleanup_retired_rules_dirs(
    project_root: Path, config: dict, provider_config: dict, providers: list,
    pc: dict, log: SyncLog, dry_run: bool,
) -> None:
    """Remove rules directories a provider no longer writes (IC-15 Nr. 9, F-07).

    Data-driven via ``retired_rules_dirs`` in config/ai-providers.yaml. Only
    managed-index entries are deleted (rules, MCP and tool indexes); a path an
    active provider still uses as its ``rules_dir`` is never touched.
    """
    from lib.external_tools import TOOLS_MANAGED_INDEX_FILENAME
    from lib.mcp import MCP_MANAGED_INDEX_FILENAME
    from lib.rule_index import cleanup_retired_managed_dir

    retired = [d for d in (pc.get("retired_rules_dirs") or []) if isinstance(d, str) and d]
    if not retired:
        return
    in_use = {
        provider_config[p].get("rules_dir") for p in providers
        if p in provider_config and provider_config[p].get("has_rules")
        and is_provider_active(config, p)
    }
    for rel in retired:
        if rel in in_use:
            continue
        cleanup_retired_managed_dir(
            project_root, rel,
            (".agent-meta-managed", MCP_MANAGED_INDEX_FILENAME, TOOLS_MANAGED_INDEX_FILENAME),
            log, dry_run, "rules dir is not read by the provider (IC-15 Nr. 9)",
        )


def emit_topology_summary(
    config: dict,
    provider_config: dict,
    providers,
    log: SyncLog,
    *,
    mode: str,
    capabilities: dict | None = None,
    active_set=None,
) -> None:
    """Emit the derived orchestrator topology as ONE INFO line per provider.

    SPEC-orchestrator-topology-2026-11-03, IC-11 / AC-19.

    The derivation is the only invisible part of the topology axis (an unset
    key renders byte-identically to the historic output). This function is its
    single producer:

        topology: <effective> (derived from providers.<P>.primary-role)
        topology: subagent (derived: active-set default)

    Contract: ``mode == "sync"`` only — ``--check``/``--validate`` never call
    it (the caller gates too), so their output stays byte-identical. A provider
    whose resolution source is explicit (project key or provider override)
    produces no line. At most one line per provider and run. Writes nothing,
    changes no rendered bytes and never affects the exit code.
    """
    if mode != "sync":
        return

    from lib.providers import explicit_primary_role
    from lib.topology import resolve_topology

    if capabilities is None:
        try:
            capabilities = load_provider_capabilities(
                Path(__file__).resolve().parents[2]
            )
        except Exception:  # noqa: BLE001 — the summary must never break a sync
            capabilities = {}
    if not isinstance(capabilities, dict):
        capabilities = {}

    orch = config.get("orchestrator") if isinstance(config, dict) else None
    orch = orch if isinstance(orch, dict) else {}

    # Fail-open role view when the caller has no ActiveSet: the declared
    # primary roles count as active (the same convention
    # ``role_emitted_for_provider`` uses for ``active_set is None``).
    active_view = active_set
    if active_view is None:
        roles = set()
        for provider in providers:
            role = explicit_primary_role(provider_config, provider)
            if role:
                roles.add(role)
        active_view = frozenset(roles)

    seen: set = set()
    for provider in providers:
        if provider in seen:
            continue
        seen.add(provider)
        pc = provider_config.get(provider) if isinstance(provider_config, dict) else None
        pc = pc if isinstance(pc, dict) else {}
        caps = capabilities.get(provider)
        caps = caps if isinstance(caps, dict) else {}
        overrides = orch.get("provider-overrides")
        override = overrides.get(provider) if isinstance(overrides, dict) else None
        override = override if isinstance(override, dict) else None
        provider_mode = _resolve_orch_mode(orch, override, validate=False)
        resolution = resolve_topology(
            config,
            provider,
            provider_config=provider_config,
            capabilities=caps,
            mode=provider_mode,
            active_set=active_view,
        )
        if resolution.source != "derived":
            continue
        if resolution.derived_from and resolution.derived_from.startswith(
            "providers."
        ):
            line = (
                f"topology: {resolution.effective} "
                f"(derived from {resolution.derived_from})"
            )
        else:
            line = f"topology: {resolution.effective} (derived: active-set default)"
        log.note("topology", line)


def _provider_override_vars(
    config: dict, provider: str, agent_meta_root: Path, *, active_set,
) -> dict:
    """Return the per-provider orchestrator flags for the override branch (T6).

    ``orchestrator.provider-overrides.<Provider>.mode`` narrows the mode for
    THIS provider only, so the branch needs both axes — ``ORCH_MODE_*`` and the
    provider-scoped ``ORCH_TOPOLOGY_EFFECTIVE_*`` — resolved from the same
    per-sync ``active_set`` the emission side used (G3, AC-18/AC-30). Before
    T6 the branch wrote only ``ORCH_MODE_*``, so an overridden provider fell
    back to the provider-less (non-authoritative) topology basis.
    """
    orch_config = config.get("orchestrator", {})
    orch_config = orch_config if isinstance(orch_config, dict) else {}
    overrides = orch_config.get("provider-overrides", {})
    override = overrides.get(provider) if isinstance(overrides, dict) else None
    override = override if isinstance(override, dict) else None

    provider_mode = _resolve_orch_mode(orch_config, override)
    flags = _orch_mode_flags(provider_mode)
    flags.update(
        _provider_topology_flags(
            config,
            provider,
            agent_meta_root=agent_meta_root,
            mode=provider_mode,
            active_set=active_set,
        )
    )
    return flags


def _surface_unverified_notice(
    providers, capabilities,
) -> list:
    """One deterministic warning line per active provider with unverified target surfaces.

    Config-only: reads ``provider-capabilities.yaml`` data, never touches the
    render/hash pipeline. A missing/malformed registry (``{}``) yields no lines.
    """
    from lib.consistency.surface_verification import unverified_surfaces

    if not isinstance(capabilities, dict):
        return []
    lines = []
    for provider in providers:
        caps = capabilities.get(provider)
        surfaces = unverified_surfaces(caps) if isinstance(caps, dict) else []
        if not surfaces:
            continue
        lines.append(
            "surface-unverified: {} {} (generated artifacts may be ignored; "
            "verify the surface at runtime or accept the documented gap; "
            "rationale: provider-capabilities.yaml surface_rationale)".format(
                provider, ", ".join(surfaces)
            )
        )
    return lines


def _sync_stage_per_provider(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, providers: list, variables: dict,
    platform_vars: dict | None, debug_mode: bool, allow_committed_secrets: bool,
    mcp_gitignore_extras: list, args: argparse.Namespace, log: SyncLog,
    active_set,
) -> int:
    """Stage 6: per-provider main loop (pipeline details, agents, Continue
    prompts, rules, MCP, external tools, hooks, commands, snippets,
    external skills).

    ``provider_variables`` reference-sharing semantics are preserved verbatim:
    a shallow copy of ``variables`` is made only for
    ``orchestrator.provider-overrides.<Provider>.mode``; otherwise the shared
    dict is used as-is, so the ``PIPELINE_DETAILS_DIR`` write below mutates
    the shared ``variables`` exactly as the original monolithic handler did.

    The plugin catalog (config/plugin-catalog.yaml) is loaded once here and
    reused across every active provider's MCP/external-tools/skill-channel
    steps below, instead of each step re-reading and re-parsing it per
    provider.

    Returns the summed provider-rule ownership errors (``sync_rules`` return
    values, #1349 AC-20): the caller turns a non-zero sum into exit code 1
    after every provider has had its turn.
    """
    from lib.external_tools import load_external_tools_registry
    from lib.mcp import load_mcp_registry

    # G7/AC-22: the surface reconcile consumes the topology resolved once per
    # provider below — imported here, not at module level, keeping the import
    # surface of this stage small.
    from lib.topology import resolve_topology, topology_explicit

    mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
    external_tools_registry = load_external_tools_registry(agent_meta_root, config, project_root)
    skill_channel_universe: set[str] | None = None
    # N-M2 (3) / AC-B20: run-scoped ownership registry — exactly one owner may
    # act on a managed opencode file per sync run. Created here (never at module
    # level) so no claim leaks into the next run.
    opencode_claimed_files: set[str] = set()
    # #1349 AC-20: summed provider-rule ownership errors (foreign target file
    # in a provider rules dir). Returned to the caller, which exits 1 after
    # every provider had its turn -- the failure must never stay silently green.
    provider_rule_errors = 0

    # D2b grace (data-driven, provider-agnostic): projects that only inherit the
    # strict default get ONE run-level warning while the default flip is inside
    # its announced minor-release window. No provider branch: the decision and
    # the version window live in the shared resolver.
    from lib.consistency.orchestrator_strict import strict_default_notice

    _strict_notice = strict_default_notice(
        config.get("orchestrator", {}), agent_meta_root,
    )
    if _strict_notice:
        log.warning(_strict_notice)

    _active_provider_names = [p for p in providers if is_provider_active(config, p)]
    for _line in _surface_unverified_notice(
        _active_provider_names, load_provider_capabilities(agent_meta_root)
    ):
        log.warning(_line)

    # Project-owned rules (#1349, IC-4): materialize the resolved declarations
    # as managed artifacts BEFORE the first channel write -- every provider
    # below distributes from the declaration list, and --check sees a
    # missing/divergent materialization as drift through the dry-run actions.
    # Ordering nuance (m2): this runs at the top of stage 6, i.e. before this
    # stage's per-provider rule writes. Earlier stages (3-5) do not write rule
    # channels; the stage-4 context render reads the declarations directly,
    # not this materialized directory, so it does not depend on the order.
    from lib.rules import sync_project_rules

    sync_project_rules(
        project_root, resolve_project_rules(config, project_root), log, args.dry_run,
    )

    # Family content channel (#877, IC-6/IC-8): materialize the pinned canon's
    # contract data right next to the project-owned rules. Without a
    # `family:` key the resolver is a no-op (empty list, no filesystem/git
    # access) and the renderer touches nothing; a broken declaration or
    # contract aborts the sync instead of leaving partial output (fail-closed).
    # `--check` runs the same code with args.dry_run=True, so a missing,
    # divergent or stale materialization is recorded as drift (exit 1).
    from lib.family import FamilyError, resolve_family_sources
    from lib.family_contracts import render_family_contracts

    try:
        _family_sources = resolve_family_sources(config, project_root, log)
        render_family_contracts(_family_sources, project_root, log, args.dry_run)
    except FamilyError as exc:
        log.error("family", str(exc))
        raise SyncError(str(exc)) from exc

    for provider in providers:
        pc = provider_config[provider]
        if not is_provider_active(config, provider):
            log.warning(_deactivated_provider_warning(provider))
            continue

        _orch_config = _orchestrator_config(config)
        _provider_override = _resolve_provider_override(config, provider)
        _orch_override_active = bool(
            _provider_override and _provider_override.get("mode") is not None
        )

        # Feature A: subagent-permission provider override. Defensive .get()
        # chain (M1) — a missing/None/non-dict entry simply means "inherit".
        _sub_cfg = config.get("subagent_permissions")
        _sub_overrides = (
            _sub_cfg.get("provider-overrides") if isinstance(_sub_cfg, dict) else None
        )
        _sub_override = (
            _sub_overrides.get(provider) if isinstance(_sub_overrides, dict) else None
        )
        _sub_override_active = bool(
            isinstance(_sub_override, dict) and _sub_override.get("mode") is not None
        )

        if _orch_override_active or _sub_override_active:
            # Shared shallow-copy point (M-5): when either override is active,
            # `provider_variables` is a per-provider copy, so the
            # PIPELINE_DETAILS_DIR write below mutates the copy, not the shared
            # `variables`. That is the historic behavior for the orchestrator
            # override; the subagent override reuses the same single copy point
            # instead of introducing a second one. Providers without any
            # override keep sharing `variables`.
            provider_variables = dict(variables)
            if _orch_override_active:
                provider_variables.update(
                    _provider_override_vars(
                        config, provider, agent_meta_root, active_set=active_set,
                    )
                )
            if _sub_override_active:
                # Flags AND SUBAGENT_PERMISSIONS_BLOCK from one resolver (M2).
                provider_variables.update(
                    resolve_subagent_permission_provider_vars(config, provider)
                )
        else:
            provider_variables = variables

        # IC-04: inject the resolved tier bundle before any renderer consumes
        # ``provider_variables`` (agents/rules/context). In the no-override case
        # this is the shared dict, so every key is overwritten per provider
        # before it renders — no provider sees another provider's gate tier.
        # IC-1428-3: the bundle carries the effective surface tier.
        registry = load_provider_capabilities(agent_meta_root)
        caps = registry.get(provider, {})
        tier = effective_runtime_gate_tier(provider, config, provider_config, registry)
        provider_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))

        # PIPELINE_DETAILS_DIR + on-demand pipeline stage-detail files —
        # the lean, always-on-token-saving counterpart to
        # PIPELINE_DETAIL_BLOCKS (which inlines every pipeline's full
        # stage detail directly into orchestrator.md; fine for the
        # ORCH_MODE_STRICT/ADVISORY subagent, too expensive for
        # main-chat mode's always-loaded use-orchestrator.md / embedded
        # context file). One file per active pipeline; main_chat Read()s
        # the relevant one only once it actually routes there. Computed
        # centrally here (not inside sync_rules()) so it also reaches
        # providers without a native rules_dir (e.g. Opencode), whose
        # rules content is embedded into the context file instead
        # (sync_context_for_provider / _build_managed_block).
        _detail_paths = provider_detail_path_vars(
            pc, provider, provider_variables,
        )
        provider_variables.update(_detail_paths)
        pipeline_details_dir = _detail_paths["PIPELINE_DETAILS_DIR"]
        # IC-18 no. 2: the variable builder's filtered `effective` (dropped
        # pipelines get no detail file; stale ones are removed by the managed-file
        # cleanup, which must also run when nothing is left).
        pipelines_for_details = variables.get(PIPELINES_EFFECTIVE_KEY)
        if not isinstance(pipelines_for_details, dict):
            pipelines_for_details = apply_overrides(
                load_quality_pipelines(str(agent_meta_root)), config.get("quality-pipelines", {}),
                reflection_pairs=_safe_load_reflection_pairs(agent_meta_root, config=config),
            )
        selection_files = {}
        routing_model = variables.get(ROUTING_MODEL_KEY)
        if routing_model is not None:
            from .routing_complexity import render_rating
            from .routing_selection import _DEFAULT_REVIEWS_DIR, render_selections

            selection_files["_selections.md"] = render_selections(
                routing_model, pipelines_for_details,
                reviews_dir=variables.get("ARTIFACT_REVIEWS_DIR", _DEFAULT_REVIEWS_DIR))
            selection_files["_rating.md"] = render_rating(routing_model)
        if pipelines_for_details or PIPELINES_EFFECTIVE_KEY in variables:
            sync_pipeline_detail_files(
                pipelines_for_details, provider, project_root / pipeline_details_dir,
                project_root, resolve_dod(config, agent_meta_root), log, args.dry_run,
                extra_files=selection_files,
            )

        # PR 4.1 / P26 (E-23): lazy routing detail file. One provider-agnostic
        # companion holding every deferred routing field (intents, all examples,
        # priority, size_class, contracts). The orchestrator prompt references
        # it with exactly one pointer line (ROUTING_DETAILS_PATH). --check detects
        # drift only through log.action (it counts nothing else).
        if str(variables.get("ROUTING_DETAILS_ENABLED", "true")).lower() == "true":
            from .intent_routing import (
                render_routing_detail,
                resolve_routing_detail_path,
            )
            routing_rules = variables.get("_ROUTING_MODEL_RULES") or []
            detail_doc = render_routing_detail(
                routing_rules, root=agent_meta_root, model=variables[ROUTING_MODEL_KEY])
            detail_rel = resolve_routing_detail_path(pc, provider)
            from .io import write_checked  # noqa: PLC0415 - tracked writer

            if write_checked(project_root / detail_rel, detail_doc, log, detail_rel,
                             config=config, allow_secrets=allow_committed_secrets,
                             dry_run=args.dry_run):
                log.action("WRITE", detail_rel, "routing-detail")
            else:
                log.note_unchanged(detail_rel)

        sync_agents_for_provider(agent_meta_root, project_root, config, provider_variables,
                                 log, args.dry_run, provider, provider_config,
                                 platform_vars=platform_vars,
                                 debug_mode=debug_mode, active_set=active_set)
        if pc.get("has_prompt_commands", False):
            sync_prompts_for_continue(agent_meta_root, project_root, config,
                                      provider_variables, log, args.dry_run,
                                      provider_config=provider_config,
                                      provider=provider, active_set=active_set)
        if pc.get("has_rules", False):
            provider_rule_errors += sync_rules(
                agent_meta_root, project_root, config, log, args.dry_run,
                platform_vars=platform_vars, variables=provider_variables,
                rules_dir=pc.get("rules_dir"), provider=provider,
                provider_config=provider_config, active_set=active_set)
        # Independent of has_rules: sync_speech_mode skips has_rules:false itself (#1300).
        sync_speech_mode(agent_meta_root, project_root, config, log, args.dry_run,
                         rules_dir=pc.get("rules_dir"), provider_config=pc)
        _cleanup_retired_rules_dirs(project_root, config, provider_config, providers,
                                    pc, log, args.dry_run)
        if pc.get("skills_dir") and pc.get("context_file"):
            # Issue #192 Phase 2 (selective rule embedding): providers that
            # read no native rules directory but read skills receive the rules
            # the managed block does NOT embed (embed: false / channel: skill)
            # as separate <skills_dir>/<rule>/SKILL.md files, so the shared
            # context file can point at them instead of embedding the bodies
            # (progressive disclosure). IC-15 Nr. 2: also for providers that
            # write an unread rules_dir (has_rules) -- the function gates on
            # rules_read_channels itself. No provider names.
            sync_embedded_rule_files(agent_meta_root, project_root, config, log,
                                     args.dry_run, variables=provider_variables,
                                     provider=provider, provider_config=provider_config,
                                     active_set=active_set)
        # MCP: generate rule files + provider configs + collect gitignore entries
        try:
            mcp_extras = generate_mcp_artifacts(
                agent_meta_root, project_root, config, provider_config,
                log, args.dry_run, provider, rules_dir=pc.get("rules_dir"),
                allow_committed_secrets=allow_committed_secrets,
                registry=mcp_registry,
            )
        except SyncError as exc:
            _exit_on_sync_error("MCP sync", exc)
        for entry in mcp_extras:
            if entry not in mcp_gitignore_extras:
                mcp_gitignore_extras.append(entry)
        # #1263: project each active server's blocked tools into the provider's
        # native permission deny surface. Capability-gated inside the helper —
        # providers without it keep the prompt convention and are logged.
        from lib.mcp import resolve_active_mcp_servers
        sync_mcp_deny(
            project_root, provider, provider_config, mcp_registry,
            resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=mcp_registry),
            log, args.dry_run, agent_meta_root=agent_meta_root,
        )
        # External tools: generate rule files for active locally-installed CLI tools
        try:
            generate_external_tool_artifacts(
                agent_meta_root, project_root, config, provider_config,
                log, args.dry_run, provider, rules_dir=pc.get("rules_dir"),
                registry=external_tools_registry,
            )
        except SyncError as exc:
            _exit_on_sync_error("External-tools sync", exc)
        # Skill-channel orphan sweep (issue #437 follow-up): all rule-channel
        # writers for this provider have run — remove skills_dir index entries
        # no writer claims anymore (e.g. a rule deleted from rules/ whose
        # channel: skill copy would otherwise survive forever). Runs for every
        # provider with a skills_dir; the union protects all live writers.
        if pc.get("skills_dir") and pc.get("context_file"):
            if skill_channel_universe is None:
                skill_channel_universe = _skill_channel_universe(
                    agent_meta_root, config, project_root,
                    mcp_registry=mcp_registry, external_tools_registry=external_tools_registry,
                )
            sweep_orphan_skill_channel_rules(
                project_root, project_root / pc["skills_dir"],
                skill_channel_universe,
                log, args.dry_run,
            )
        if pc.get("has_hooks", False):
            # sync_hooks()/sync_hook_lib()/sync_release_gates() each check
            # provider_hooks_supported(pc) internally (issue #630): with
            # has_hooks: true but no verified hook_protocol, they deploy
            # nothing new but still clean up any previously-deployed hooks.
            sync_hooks(agent_meta_root, project_root, config, log, args.dry_run,
                       provider=provider, provider_config=provider_config,
                       emit_viz_source_warning=not getattr(args, "check", False),
                       provider_capabilities=caps)
            sync_hook_lib(agent_meta_root, project_root, config, log, args.dry_run,
                          provider=provider, provider_config=provider_config)
            sync_release_gates(agent_meta_root, project_root, config, log, args.dry_run,
                                provider=provider, provider_config=provider_config,
                                release_gates_resolved=resolve_release_gates(config, agent_meta_root))
        else:
            log.note("hooks", f"skipped for {provider} — not supported")

        if pc.get("settings-allow-dirs-key"):
            # Issue #1079 / D20: grant the external pytest basetemp to the
            # provider's gitignored local settings — additively, never into the
            # committed settings.json. Providers without the key are a no-op.
            allowed_dirs = basetemp_dirs(project_root, config)
            if allowed_dirs:
                status = sync_allowed_directories(
                    project_root, pc, allowed_dirs, log, args.dry_run,
                )
                if status == STATUS_WRITTEN:
                    for directory in allowed_dirs:
                        log.note(
                            "settings-dirs",
                            f"pytest basetemp {directory} allowed via "
                            f"{pc.get('settings_local_file')}",
                        )

        if pc.get("settings_file"):
            # Issue #1533: opt-in permission flags in the committed settings
            # file -- capability-gated inside the helper (strict bool true),
            # additive merge that never overwrites a user value, so the
            # default output stays byte-identical.
            flag_status = sync_permission_flags(
                project_root, pc, caps, log, args.dry_run,
            )
            if flag_status == FLAG_STATUS_WRITTEN:
                log.note(
                    "settings-flags",
                    f"permission flags merged into {pc.get('settings_file')}",
                )

        # IC-13: dispatch the two runtime-gate writers independent of the hook
        # branch and of the provider-isolation >=2 guard. Both key off config
        # capability (has_plugins) / the IC-03 resolver, never a provider literal
        # and never ``isolation-mechanism`` (F-07).
        if pc.get("has_plugins", False):
            sync_runtime_gate_plugins(
                agent_meta_root, project_root, config, log, args.dry_run,
                provider, provider_config, provider_capabilities=caps,
                active_set=active_set,
            )
        if provider_runtime_gate_tier(pc, caps) == "permission":
            sync_runtime_gate(
                project_root, config, provider, provider_config,
                agent_meta_root, log, args.dry_run,
                active_set=active_set,
            )
        elif (
            owns_gate_surface(provider_config, provider)
            and not v2_active(provider_config, provider)
            and gate_state_present(project_root)
        ):
            # #1020 (a): the ROLLBACK used to be coupled to the ``permission``
            # tier, so a tier change away from it skipped the writer and left
            # the recorded deny + ``default_agent`` behind. A v1 document with a
            # pending gate record is rolled back here; v2 documents keep their
            # tier-independent ``reconcile_surface_gate`` path (below)
            # and are excluded so their entry point is never taken back.
            rollback_runtime_gate(
                project_root, provider, provider_config, log, args.dry_run,
                config=config,
            )
        # C1.2 / AC-C3/C4/C14/C15/B7/B21/B22: tier-INDEPENDENT surface
        # reconcile. The single actor for the v2 ``permissions[]`` triples and
        # the surface-switch rollback. Deliberately outside the ``== "permission"``
        # block above (Spec-A freeze) and BEFORE the managed-key merge (spec
        # §3.4 data flow); a no-op for non-owners.
        #
        # G7/AC-22: the reconcile does NOT resolve the topology itself (that
        # would be a third resolution point per provider and run) — it receives
        # the one resolved here, from the same inputs the render seams use.
        topology = resolve_topology(
            config,
            provider,
            provider_config=provider_config,
            capabilities=caps,
            mode=_resolve_orch_mode(_orch_config, _provider_override),
            active_set=active_set,
        )
        if not topology_explicit(config, provider) and active_set is None:
            # Same guard as the Spec-A writer (``sync_runtime_gate``):
            # without active-set information the derivation can only fall back
            # to ``subagent``, which would silently withhold an entry point the
            # caller had no information about (AC-6 byte identity).
            topology = None
        reconcile_surface_gate(
            project_root, config, provider, provider_config,
            agent_meta_root, log, args.dry_run,
            active_set=active_set, topology=topology,
        )
        # B.7 / AC-B13/B18/B20: tier-INDEPENDENT v2 managed-key merge/rollback.
        # Deliberately outside the ``== "permission"`` block above (Spec-A
        # freeze): the writer is a no-op for non-owners and without v2/state,
        # and the run-scoped registry makes it order-independent.
        _opencode_v2_reachable = opencode_writers_reachable(
            project_root, provider_config, provider
        )
        if _opencode_v2_reachable:
            sync_opencode_v2_managed_keys(
                project_root, config, provider, provider_config,
                agent_meta_root, log, args.dry_run,
                claimed_files=opencode_claimed_files,
            )
        # D2 / AC-D7: the dedicated ``cli_file`` of the same surface, directly
        # after the managed-key merge and outside the ``== "permission"`` block.
        # A no-op for non-owners, without ``cli_file`` (v1) or without a
        # configured ``cli`` object (except a recorded rollback).
        if _opencode_v2_reachable:
            sync_opencode_cli_file(
                project_root, config, provider, provider_config,
                log, args.dry_run,
            )
        if pc.get("has_commands", False):
            sync_commands_for_provider(agent_meta_root, project_root, config, log,
                                       args.dry_run, provider,
                                       provider_config=provider_config,
                                       variables=variables, active_set=active_set)
        # Sync snippets and external skills per provider
        sync_snippets_for_provider(agent_meta_root, project_root, config, log, args.dry_run,
                                   provider, provider_config)
        sync_external_skills_for_provider(agent_meta_root, project_root, config, variables,
                                          log, args.dry_run, provider, provider_config,
                                          active_set=active_set)
        # Issue #1535: the documented Antigravity plugin export -- a managed
        # plugin.json manifest plus opt-in bundled components, capability-gated
        # inside the writer (default off, so no directory is created and the
        # output stays byte-identical). Runs last so bundled skills see every
        # skills_dir writer of this run.
        sync_plugin_export(
            project_root, config, pc, caps, log, args.dry_run,
            agent_meta_root=agent_meta_root,
        )
        # #800: the opt-in managed Hermes plugin (plugin.yaml + JSON manifest +
        # role skills) in the project plugin_dir. Capability-gated INSIDE the
        # writer (master flag off -> rollback only, no directory), so a default
        # sync stays byte-identical. It never writes to $HERMES_HOME -- the
        # profile copy is the separate install command's job (AC-13).
        sync_hermes_plugin(
            project_root, config, pc, caps, log, args.dry_run,
            agent_meta_root=agent_meta_root, active_set=active_set,
            provider=provider,
        )

    # Task 11 / AC-22: old-path migration runs AFTER every provider's writers
    # have written the new paths. The migration MAP drives dispatch and each
    # entry's named bool flag gates it; no provider-name branch is involved.
    _migration_map = load_provider_migrations(agent_meta_root / "config")
    if _migration_map:
        apply_provider_migrations(
            project_root, agent_meta_root, provider_config,
            [p for p in providers if is_provider_active(config, p)],
            log, dry_run=args.dry_run, migrations=_migration_map,
        )

    # IC-11 / AC-19: one factual INFO line per derived provider, after the
    # provider loop. NEVER in --check/--validate: their output must stay
    # byte-identical (the function itself also early-returns on mode != sync).
    if not getattr(args, "check", False):
        try:
            emit_topology_summary(
                config, provider_config, providers, log,
                mode="sync",
                capabilities=load_provider_capabilities(agent_meta_root),
                active_set=active_set,
            )
        except Exception as exc:  # noqa: BLE001 — a summary must not break sync
            log.debug("topology-summary", f"skipped: {type(exc).__name__}: {exc}")

    return provider_rule_errors


def _sync_stage_drift_and_plugins(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, args: argparse.Namespace, log: SyncLog,
) -> None:
    """Stage 7: injection-drift scan + plugin availability probe."""
    # External-tool injection governance: once per sync run (not per
    # provider) — diffs each active provider's managed dirs against
    # permitted-injections, warns on anything undeclared.
    try:
        drift = scan_injection_drift(agent_meta_root, project_root, config, provider_config)
        render_injection_drift_artifacts(drift, project_root, provider_config, log, args.dry_run)
    except SyncError as exc:
        _exit_on_sync_error("External-tool injection drift scan", exc)
    # Sync-time plugin availability probe (Layer 3 hint): informational-only
    # nudge for catalog plugins that are locally available but not activated.
    # Skipped in --check (CI) mode to keep drift-check output stable. Read-only
    # (probe_plugin_availability only does shutil.which/HTTP HEAD) but wrapped
    # like the other optional summary blocks -- must never break a sync.
    if not args.check:
        try:
            for _hint in _probe_inactive_plugins(agent_meta_root, project_root, config):
                print(_hint)
        except Exception as exc:  # noqa: BLE001
            log.debug("plugin-probe", f"skipped: {type(exc).__name__}: {exc}")  # noqa: PLE1205


def _report_spec_plan_locations(
    agent_meta_root: Path, project_root: Path, config: dict, log: SyncLog,
) -> None:
    """Name the canonical spec/plan dirs always; report once per legacy candidate.

    The canonical line is resolved from the ``artifact-locations`` matrix --
    the same source as :func:`check_spec_plan_locations` -- never from the
    deprecated ``spec-plan-workflow.paths`` alias (#1510, IC-4). ``log.note``
    is unconditional because the scaffold below is seed-gated (#1406,
    AC-1406.3). The findings reuse :func:`check_spec_plan_locations`, so the
    sync and ``--validate`` cannot drift apart; WARNING goes through
    ``log.warn``, INFO through ``log.note``. Never raises: a sync must not
    fail on a reporting line.
    """
    from lib.consistency.report import Severity

    try:
        from lib.artifact_locations import resolve_artifact_locations

        matrix = resolve_artifact_locations(config, agent_meta_root, project_root)
        canonical_specs = matrix.classes["specs"].path
        canonical_plans = matrix.classes["plans"].path
    except Exception as exc:  # noqa: BLE001 — reporting must not break sync
        log.debug("spec-plan-workflow", f"canonical location unresolved: {exc}")
    else:
        log.note("spec-plan-workflow", f"canonical specs dir is {canonical_specs}")
        log.note("spec-plan-workflow", f"canonical plans dir is {canonical_plans}")

    try:
        from lib.consistency.spec_plan import check_spec_plan_locations

        findings = check_spec_plan_locations(
            project_root, config, agent_meta_root=agent_meta_root,
        )
    except Exception as exc:  # noqa: BLE001 — reporting must not break sync
        log.debug("spec-plan-workflow", f"location check skipped: {exc}")
        return
    for finding in findings:
        message = f"{finding.file}: {finding.message} — {finding.suggestion}"
        if finding.severity == Severity.WARNING:
            log.warning(message)
        else:
            log.note("spec-plan-workflow", message)


def _sync_stage_knowledge_and_isolation(
    agent_meta_root: Path, project_root: Path, config: dict,
    providers: list, provider_config: dict, variables: dict,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Stages 8+9: knowledge-engine scaffolding + provider isolation."""
    # Knowledge Engine — Phase A scaffolding (no-op unless knowledge-engine.enabled)
    try:
        sync_knowledge_engine(agent_meta_root, project_root, config, log, args.dry_run)
    except SyncError as exc:
        _exit_on_sync_error("Knowledge Engine sync", exc)

    try:
        scaffold_spec_plan_dirs(agent_meta_root, project_root, config, log, args.dry_run)
    except SyncError as exc:
        _exit_on_sync_error("Spec/plan scaffolding", exc)

    # Canonical spec/plan locations (Issue #1406): name the canonical specs
    # directory on EVERY sync, independent of the seed — with the workflow off
    # the scaffold above only reports [SKIP], so the path would otherwise be
    # invisible. Legacy documents additionally get one WARN per candidate;
    # check_spec_plan_locations is the single counter (no second scan here).
    _report_spec_plan_locations(agent_meta_root, project_root, config, log)

    # Generalized artifact scaffolding (Issue #1186, T8): runs in addition to
    # the backward-compatible spec/plan wrapper.
    try:
        scaffold_artifact_dirs(agent_meta_root, project_root, config, log, args.dry_run)
    except SyncError as exc:
        _exit_on_sync_error("Artifact scaffolding", exc)

    try:
        scaffold_release_process(agent_meta_root, project_root, config, variables,
                                 log, args.dry_run)
    except SyncError as exc:
        _exit_on_sync_error("Release-process scaffolding", exc)

    # Provider isolation: hard-block cross-provider directory access.
    # Default ON; `provider-isolation: disabled` is the explicit opt-out.
    # Role-declared exceptions (provider-isolation-exceptions) keep a foreign
    # dir READABLE for analysis while writes stay denied; private paths keep the
    # full deny.
    isolation_mode = config.get("provider-isolation")
    if isolation_mode != "disabled":
        sync_provider_isolation(
            project_root, providers, provider_config, log, args.dry_run,
            agent_meta_root=agent_meta_root,
            exceptions=isolation_exceptions(config),
        )
    else:
        log.skip("provider-isolation", "disabled in project.yaml")


def _sync_stage_external_skills_check(
    agent_meta_root: Path, config: dict, log: SyncLog,
) -> dict:
    """Stage 10: pinned-commit check + unknown/unapproved-skill warnings.

    Returns the loaded external-skills config; the gitignore stage reuses it
    for skill entries (same single load as the original monolithic handler).
    """
    # Check pinned commits + warn for unknown/unapproved skills in project config
    ext_config = load_external_skills_config(agent_meta_root)
    check_pinned_commits(ext_config, agent_meta_root, log)
    if "external-skills" in config:
        known_skills = set(ext_config.get("skills", {}).keys())
        known_repos = set(ext_config.get("repos", {}).keys())
        for skill_name in config["external-skills"]:
            if skill_name in known_repos:
                # It's a repo (e.g. awesome-claude-code) — implicit dependency, not a skill entry
                log.note("external-skills", f"'{skill_name}' is a framework repo (not a skill) — OK")
            elif skill_name not in known_skills:
                log.warning(f"external-skills: '{skill_name}' not found in skills-registry.yaml (neither skills nor repos) -- skipping")
            elif not ext_config["skills"][skill_name].get("approved", False):
                log.warning(f"external-skills: '{skill_name}' is not approved by meta-maintainer -- skipping")
    return ext_config


def _sync_stage_gitignore(
    project_root: Path, config: dict, provider_config: dict, providers: list,
    ext_config: dict, is_claude: bool, gitignore_cfg: dict,
    base_gitignore_entries: list, mcp_gitignore_extras: list,
    env_gitignore: list, args: argparse.Namespace, viz_cfg: dict, log: SyncLog,
) -> None:
    """Stage 11: .gitignore managed-block assembly.

    Receives the accumulators built by the earlier stages
    (``base_gitignore_entries`` from stage 2/3, ``mcp_gitignore_extras`` from
    stage 6, ``env_gitignore`` from stage 3) by reference — the viz-entry
    ``extend`` mutates the same list object the orchestrator passed in,
    exactly like the original local-variable flow.
    """
    # Update .gitignore managed block: base entries + per-provider entries + skill entries
    # Collect gitignore_entries from all active providers whose base entries are
    # NOT already handled by the dedicated-context path above (issue #735:
    # capability-driven, no provider-name branch).
    extra_provider_entries: list[str] = []
    for _p in providers:
        _pc = provider_config.get(_p, {})
        if _pc.get("has_dedicated_context_file", False):
            continue  # already in base_gitignore_entries
        if _pc.get("has_settings") and not _pc.get("gitignore_entries"):
            log.warning(f"provider '{_p}' has has_settings=true but no gitignore_entries — local settings may be accidentally committed")
        extra_provider_entries.extend(_pc.get("gitignore_entries", []))
    # Toggle mode (issue #557): provider-internal entries are redundant once the
    # whole provider root is ignored — drop them from the per-provider allowlist
    # too. Repo-root entries (e.g. AGENTS.personal.md) pass through unchanged.
    if gitignore_cfg.get("ignore-provider-dirs", False):
        extra_provider_entries = filter_redundant_provider_entries(
            extra_provider_entries,
            collect_provider_roots(providers, provider_config),
        )
    # Viz: add gitignore entries if viz mode is dynamic/full or viz is enabled
    viz_mode = args.viz_mode or viz_cfg.get("mode", "off")
    if viz_mode in ("dynamic", "full") or viz_cfg.get("enabled", False) is True or args.viz:
        viz_gitignore = viz_gitignore_entries()
        base_gitignore_entries.extend(viz_gitignore)

    if is_claude:
        skill_gitignore_entries = _collect_skill_gitignore_entries(config, ext_config, provider_config)
        all_gitignore_entries = (
            base_gitignore_entries + extra_provider_entries
            + skill_gitignore_entries + mcp_gitignore_extras
            + env_gitignore
        )
        ensure_gitignore_entries(project_root, log, args.dry_run,
                                 exact_entries=all_gitignore_entries)
    else:
        # No provider with a dedicated context file is active: additive path.
        # Besides the per-provider entries, the framework-wide baseline must
        # still be ignored (generated env scripts may hold secret defaults,
        # sync.log / backups are machine-local, viz + skill entries) -- these
        # used to be emitted only on the dedicated-context path.
        framework_baseline = framework_baseline_entries()
        skill_gitignore_entries = _collect_skill_gitignore_entries(
            config, ext_config, provider_config)
        ensure_gitignore_entries(
            project_root, log, args.dry_run,
            gitignore_entries=_dedupe_preserving_order(
                extra_provider_entries + framework_baseline + base_gitignore_entries
                + skill_gitignore_entries + mcp_gitignore_extras + env_gitignore))

    from .gitignore import detect_invisible_keep_paths, detect_shadowed_provider_roots
    for shadow_warning in detect_shadowed_provider_roots(
        project_root, providers, provider_config,
        ignore_provider_dirs=gitignore_cfg.get("ignore-provider-dirs", False),
    ):
        log.warning(f"[P0] {shadow_warning}", p0=True)
    for keep_warning in detect_invisible_keep_paths(project_root, gitignore_cfg):
        log.warning(f"[P0] {keep_warning}", p0=True)


def _dedupe_preserving_order(entries: list[str]) -> list[str]:
    """Drop duplicate gitignore entries, keeping the first occurrence."""
    return list(dict.fromkeys(entries))


def _sync_stage_config_audit(agent_meta_root: Path, config_path: Path, log: SyncLog) -> None:
    """Stage 12: lightweight config-audit summary at the end of a sync."""
    # Lightweight config-audit summary at the end of a normal sync. Full
    # reporting stays opt-in via --audit-config; here we emit one log line
    # per non-empty category so projects do not silently keep stale or
    # broken config. Severity mapping mirrors --audit-config:
    #   roles_without_template    → ERROR
    #   templates_without_default → INFO
    #   deprecated_roles          → WARN (auto-fixable via --apply)
    #   orphaned_pipelines        → WARN
    # The audit itself must never break a sync — wrapped in try/except.
    try:
        _audit_report = audit_config(agent_meta_root, config_path)

        _missing = _audit_report.by_category("roles_without_template")
        if _missing:
            _names = ", ".join(sorted({i.role for i in _missing if i.role}))
            # SyncLog has no .error() level — emit as WARN with explicit
            # [ERROR] severity tag to keep parity with --audit-config output.
            log.warning(
                "config-audit [ERROR]: "
                f"{len(_missing)} role(s) without generic template: {_names}. "
                "Run: python scripts/sync.py --audit-config"
            )

        _templ_noref = _audit_report.by_category("templates_without_default")
        if _templ_noref:
            _names = ", ".join(sorted({i.role for i in _templ_noref if i.role}))
            log.note(
                "config-audit",
                f"{len(_templ_noref)} template(s) without role-defaults entry: {_names}."
            )

        _depr = _audit_report.deprecated_roles
        if _depr:
            log.warning(
                "config-audit: "
                f"{len(_depr)} deprecated role(s) still in project.yaml: "
                f"{', '.join(_depr)}. "
                "Run: python scripts/sync.py --audit-config --apply"
            )

        _orphans = _audit_report.by_category("orphaned_pipelines")
        if _orphans:
            _names = ", ".join(sorted({i.role for i in _orphans if i.role}))
            log.warning(
                "config-audit: "
                f"{len(_orphans)} orphaned pipeline reference(s): {_names}. "
                "Run: python scripts/sync.py --audit-config"
            )
    except Exception as exc:  # noqa: BLE001
        # Audit must never break a sync — degrade gracefully.
        log.note("config-audit", f"skipped (error: {exc})")


def _sync_stage_generated_file_hash_capture(
    agent_meta_root: Path, project_root: Path, config: dict,
    provider_config: dict, args: argparse.Namespace, log: SyncLog,
) -> None:
    """Late hash-baseline capture -- runs after every writer has run, so
    it captures the fully post-write on-disk state for the NEXT sync's
    drift scan to compare against."""
    if not is_drift_detection_enabled(config):
        return
    capture_generated_file_hashes(agent_meta_root, project_root, config, provider_config, args.dry_run)


def _previous_allowlist(project_root: Path) -> dict | None:
    """Read the previous allowlist for the read-only shrink comparison.

    ``None`` means the file is absent (first sync / upgrade from before the
    allowlist existed). A malformed, unreadable or non-object JSON file raises
    ``json.JSONDecodeError`` / ``OSError`` so the caller emits the byte-stable
    WARN instead of silently treating it as "no previous file" (D19: WARN-only,
    never an abort). A JSON ``null`` is NOT the same as a missing file.
    """
    path = project_root / ".meta-config" / "auto-commit-allowlist.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(data, dict):
        raise json.JSONDecodeError(
            "auto-commit-allowlist: root must be a JSON object", "", 0)
    return data


def _shrink_reasons(previous: dict, resolved: dict, roles_cfg,
                    active_set) -> list[tuple[str, str]]:
    """Return ``(role, reason)`` for every role that left ``eligible_roles``.

    The four reasons are DISJOINT and checked in this exact order (spec §3.5,
    RVW-1181-04): ``grant withdrawn`` → ``role removed`` → ``gate-dropped`` →
    ``no Bash``. ``no Bash`` applies only to roles still listed in ``roles:``;
    a role removed from ``roles:`` never gets that label. The literal keeps its
    spec §4.6 bytes and means "no *direct* Bash": a role whose ``Bash`` is a
    read-only allowlist (``read_only_bash: true``, #1004 part F) is non-direct
    too and is therefore reported under the same label.
    """
    previous_roles = set(previous.get("eligible_roles") or ())
    current_roles = set(resolved.get("eligible_roles") or ())
    dropped = sorted(previous_roles - current_roles)

    previous_overrides = previous.get("authority_overrides")
    if not isinstance(previous_overrides, dict):
        previous_overrides = {}
    roles_in_config = set(roles_cfg or ())

    reasons: list[tuple[str, str]] = []
    for role in dropped:
        if (previous_overrides.get(role) == "direct"
                and role not in roles_in_config):
            # D17: the ONLY place this literal is used -- the role left
            # `roles:` while previously holding a grant.
            reason = "grant withdrawn"
        elif role not in roles_in_config:
            reason = "role removed"
        elif not active_set.has(role):
            reason = "gate-dropped"
        else:
            # Listed + active yet absent from eligible_roles: the same
            # effective derivation resolve() used is non-direct and no
            # current grant exists (D17: only key removal; no third reason).
            reason = "no Bash"
        reasons.append((role, reason))
    return reasons


def _sync_stage_secret_scan_hook(agent_meta_root, project_root, config, args, log) -> None:
    """Issue #1482: install, refresh or remove the managed secret-scan hook.

    Mode ``commit`` writes ``<git-path hooks>/pre-commit`` (an untracked file
    inside the Git dir, so no hash baseline is affected); ``manual``/``off``
    remove a hook that carries the agent-meta marker. A foreign or symlinked
    hook is never touched -- it is reported as a warning instead. Dry runs only
    report.
    """
    from .secret_scan import (
        SCAN_COMMAND,
        hook_target,
        install_commit_hook,
        normalized_mode,
        repo_scope,
        resolve_secret_scan_mode,
        scan_command,
    )

    mode = normalized_mode(resolve_secret_scan_mode(config)[0])
    command = scan_command(agent_meta_root, project_root)
    action = install_commit_hook(
        project_root,
        agent_meta_root,
        mode,
        sys.executable,
        dry_run=bool(getattr(args, "dry_run", False)),
    )
    suffix = " (dry-run)" if getattr(args, "dry_run", False) else ""
    if action == "installed":
        log.note("secret-scan", f"managed pre-commit hook installed (mode: {mode}){suffix}")
    elif action == "unchanged":
        log.note_unchanged("secret-scan pre-commit hook")
    elif action == "removed":
        log.note("secret-scan", f"managed pre-commit hook removed (mode is not commit){suffix}")
    elif action == "foreign-kept":
        log.warning(
            "secret-scan: a foreign pre-commit hook exists and is not overwritten; "
            f"integrate '{command}' into it or set auto_commit.secret_scan_mode: off"
        )
    elif action == "skipped-symlink":
        target = hook_target(project_root)
        link = None
        if target is not None:
            try:
                link = os.readlink(target)
            except OSError:
                link = "?"
        log.warning(
            f"secret-scan: pre-commit hook is a symlink ({target} -> {link}) and was "
            f"not modified; integrate '{command}' into the target hook manually or "
            "set auto_commit.secret_scan_mode: off"
        )
    elif action == "skipped-shared-worktree":
        target = hook_target(project_root)
        log.warning(
            "secret-scan: linked worktree shares the pre-commit hook "
            f"({target}) with the main checkout; the hook was not removed. "
            "Run sync in the main checkout to change the shared hook."
        )
    elif action == "skipped" and mode == "commit":
        scope = repo_scope(project_root)
        if scope == "nested":
            log.warning(
                "secret-scan: no pre-commit hook installed: project root is not the "
                f"root of a Git repository; run `{command}` manually or configure "
                "the scan in the parent repository")
        elif scope == "shared-hooks":
            log.warning(
                "secret-scan: no pre-commit hook installed: core.hooksPath points "
                f"outside this repository; add `{command}` to that hook manually")


def _sync_stage_auto_commit_allowlist(agent_meta_root, project_root, config, args, log, active_set) -> None:
    """Issue #694: write .meta-config/auto-commit-allowlist.json reflecting
    the resolved auto_commit config for this sync. Runs on every sync,
    overwriting the previous allowlist in full (not merged) -- stale
    entries from a role that's no longer active must not linger. Must run
    after _sync_stage_generated_file_hash_capture (which the conventions
    skill's Change Checklist and this repo's own stage-13 comment both
    call the true last stage) so this file's own write doesn't get
    captured into that hash baseline a step too early.

    IC-18 no. 14 / IC-17 addendum (D1): the explicit project allowlist stays the
    upper bound (no ``roles:`` key keeps the empty list, default render
    unchanged) and the ActiveSet intersects it, so a gate-dropped role loses
    commit authority. The allowlist comes from the sanctioned
    ``ActiveSet.raw_roles`` (``None`` == no ``roles:`` key -> empty list).

    Issue #1181 (T9): before writing, the stage performs a READ-ONLY forward
    comparison against the existing allowlist. It therefore also runs in a
    dry-run (before the early ``return``): a preview reports an impending
    shrink without changing any bytes. The reasons are the disjoint set of
    spec §3.5 (``grant withdrawn`` / ``role removed`` / ``gate-dropped`` /
    ``no Bash``); D17 binds ``grant withdrawn`` to the `roles:`-removal path
    only, while removing just the override key for a still-listed role is
    ``no Bash``. ``no Bash`` is shorthand for "derived authority is not
    ``direct``" and covers ``read_only_bash`` roles as well (#1004 part F); the
    literal stays byte-stable. ``version: 2`` is additive -- readers tolerate ``version: 1``
    and the hook reads ``mode`` / ``eligible_roles`` / ``authority_overrides``
    (missing field == no grant). D19: the comparison is WARN-only and has NO
    exit-code effect (not a ``--check`` / ``--validate`` gate)."""
    active_roles = sorted(active_set.raw_roles) if active_set.raw_roles is not None else []
    # Issue #1091: an invalid block must not break sync (existing projects
    # keep syncing, rc=0), but commit authority is disabled fail-safe and the
    # user is told loudly. No time-based grace.
    _violations = auto_commit_violations(config)
    for _violation in _violations:
        log.warning(
            f"auto_commit is invalid ({_violation}); "
            "allowlist not rewritten (an existing one stays as-is)")
    if _violations:
        return
    resolved = resolve_auto_commit_config(config, active_roles, agent_meta_root)
    resolved["eligible_roles"] = [
        role for role in resolved["eligible_roles"] if active_set.has(role)
    ]

    allowlist_path = project_root / ".meta-config" / "auto-commit-allowlist.json"
    # Issue #1181 (T9): read-only comparison, deliberately before the dry-run
    # return so a preview reports the shrink. Never writes, never affects rc
    # (D19). The four log strings below are byte-stable (spec §4.6).
    try:
        previous = _previous_allowlist(project_root)
    except (json.JSONDecodeError, OSError):
        log.warning(
            "auto-commit-allowlist: previous allowlist unreadable at "
            f"{allowlist_path} — shrink check skipped")
    else:
        if previous is None:
            log.note(
                "auto-commit-allowlist: no previous allowlist — shrink check skipped",
                "",
            )
        else:
            previous_mode = previous.get("mode")
            if (previous_mode not in (None, "off")
                    and resolved.get("mode") == "off"):
                log.warning(
                    f"auto-commit-allowlist: mode changed {previous_mode} -> off; "
                    f"all {len(previous.get('eligible_roles') or ())} "
                    "eligible role(s) dropped")
            reasons = _shrink_reasons(
                previous, resolved, active_set.raw_roles, active_set)
            if reasons:
                old_n = len(previous.get("eligible_roles") or ())
                new_n = len(resolved.get("eligible_roles") or ())
                shown = [f"{role} ({reason})" for role, reason in reasons[:20]]
                warn_line = (
                    f"auto-commit-allowlist: eligible_roles shrank {old_n} -> {new_n} "
                    f"(-{len(reasons)}): " + ", ".join(shown)
                )
                if len(reasons) > 20:
                    warn_line += f", … (+{len(reasons) - 20} more)"
                log.warning(warn_line)

    if getattr(args, "dry_run", False):
        return
    write_atomic(allowlist_path, json.dumps(resolved, indent=2, sort_keys=True) + "\n")


def _sync_stage_model_library(
    agent_meta_root: Path, project_root: Path, config: dict,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Seed a consumer's ``local`` model library once and report its drift.

    No-op in the master and with ``model-library.source: global``. A dry run
    (also ``--check``) writes nothing. Findings never fail the sync.
    """
    from lib import model_library

    if (model_library.is_master(agent_meta_root, project_root)
            or model_library.library_source(config) != "local"):
        return
    if not getattr(args, "dry_run", False):
        try:
            seeded = model_library.seed_local_library(agent_meta_root, project_root)
        except SyncError as exc:
            log.warning(f"model-library: not seeded: {exc}")
            return
        for path in seeded:
            log.action("SEED", path.relative_to(project_root).as_posix(),
                       "model library copy of the framework, frozen from now on")
        if seeded:
            log.note("model-library",
                     "this project now uses its own frozen model library "
                     "(model-library.source: local); set source: global to follow the framework")
    registry = model_library.load_effective_registry(agent_meta_root, project_root, config)
    if not registry:
        log.warning("model-library: the local library is empty; run a sync or "
                    "sync.py --update-models")
        return
    pending = model_library.upstream_not_adopted(agent_meta_root, project_root, config)
    if pending:
        log.note("model-library",
                 f"{len(pending)} upstream model(s) not adopted (model-library.source: local); "
                 "import once with --update-models --adopt-upstream")
    missing = model_library.tier_models_missing(agent_meta_root, registry, config)
    if missing:
        names = ", ".join(f"{row['provider']}: {row['model']}" for row in missing)
        log.warning(f"model-library: tier model(s) not in the local library: {names}. Run "
                    "--update-models (or --update-models --adopt-upstream), or add them to "
                    "model-library.entries")


def _sync_stage_artifact_locations_resolved(
    agent_meta_root: Path, project_root: Path, config: dict,
    args: argparse.Namespace, log: SyncLog,
) -> None:
    """Stage 14c (Issue #1186, T15): write the resolved matrix data file.

    ``.meta-config/artifact-locations.resolved.json`` is the single data file
    consumed by the path-guard hook, the containment hook (D1) and the T14
    legacy-write baseline. It runs after hash-capture (13), the auto-commit
    allowlist (14) and the context checks (14b), so its own write is never
    captured into the drift hash baseline. A dry-run never writes it — a
    preview must not capture a baseline from a non-applied sync.
    """
    if getattr(args, "dry_run", False):
        log.skip("artifact-locations.resolved", "dry-run - data file not written")
        return
    from lib.artifact_status import RESOLVED_RELPATH, build_resolved_payload

    payload = build_resolved_payload(config, agent_meta_root, project_root)
    target = project_root / RESOLVED_RELPATH
    # Keep the previous wall-clock stamp when nothing else changed, so a repeat
    # sync is byte-identical (idempotency).
    try:
        previous = json.loads(target.read_text(encoding="utf-8"))
        old_stamp = previous["baseline"]["generated_at"]
        new_stamp = payload["baseline"]["generated_at"]
        payload["baseline"]["generated_at"] = old_stamp
        if payload != previous:
            payload["baseline"]["generated_at"] = new_stamp
    except (OSError, ValueError, KeyError, TypeError):
        pass
    write_atomic(target, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    log.action("WRITE", RESOLVED_RELPATH.as_posix(), "resolved artifact-locations matrix")


def _log_context_finding(log: SyncLog, finding) -> None:
    """Route one consistency Finding into sync.log: INFO -> note, ERROR -> error, else WARN.

    ERROR (e.g. ``active-set.dangling-dispatch`` from phase 1) lands in the
    sync.log error list and summary. Plain sync keeps its exit code (0);
    ``--check`` exits 1 when any ERROR was recorded (#1155, policy D6).

    A Finding's suggestion is appended in every channel (#1692): the sync log
    is the user-facing surface of these checks, so a warning without its
    remediation would not be actionable.
    """
    suffix = f" — {finding.suggestion}" if getattr(finding, "suggestion", "") else ""
    text = f"{finding.check}: {finding.file}: {finding.message}{suffix}"
    level = getattr(finding.severity, "value", finding.severity)
    if level == "INFO":
        log.note(finding.check, f"{finding.file}: {finding.message}{suffix}")
    elif level == "ERROR":
        log.error(finding.file, f"{finding.check}: {finding.message}{suffix}")
    else:
        log.warning(text)


def _sync_stage_context_checks(
    agent_meta_root: Path, project_root: Path, config: dict, active_set,
    log: SyncLog, *, info_messages: list[str] | None = None,
    profile_info_messages: list[str] | None = None, model=None,
) -> None:
    """Sync-end context/active-set checks (IC-10, IC-19, IC-29; AC-08, AC-43).

    Report-only: findings go to sync.log as WARN (INFO for info-level checks,
    ERROR for error-level checks such as ``active-set.dangling-dispatch``),
    never change the exit code or any render. Read-only on the project, so it
    is safe in dry-run. Every check is fail-soft -- an exception is logged as
    a WARN and the sync continues. ``info_messages`` are INFO lines collected
    during variable building (``routing.examples-language-fallback``);
    ``profile_info_messages`` are the per-provider ``context-profile:`` summary
    lines (IC-02/AC-29, ``variables["_CONTEXT_PROFILE_INFO"]``).
    ``model`` is the routing model; when ``None`` (dry run, where wrappers may
    still be missing) the routing-target check is skipped.
    """
    for message in info_messages or ():
        head, sep, _rest = message.partition(": ")
        code = head if sep and head.startswith("routing.") else "routing.examples-language-fallback"
        log.note(code, message)
    for message in profile_info_messages or ():
        log.note("context-profile", message)
    try:
        from lib.consistency import (
            active_set_refs, context_budget, doc_pointers, routing_collisions,
            routing_fragments_check,
        )
        from lib.context_report import measure_artifacts, merge_provider_mappings

        provider_config = load_providers_config(agent_meta_root, config)
        providers = resolve_providers(config, provider_config)
        capabilities = merge_provider_mappings(
            provider_config, load_provider_capabilities(agent_meta_root))
        # IC-36/AC-86: INFO context-profile.unverified per compact provider while
        # the compact eval has no passing result (rides the _ROUTING_INFO drain).
        from lib.context_profile import resolve_context_profile
        from lib.context_profile_gate import context_profile_info_lines

        resolved_profiles = [
            resolve_context_profile(config, provider) for provider in providers
        ]
        for line in context_profile_info_lines(resolved_profiles, agent_meta_root):
            log.note("context-profile.unverified", line)
        from lib.context_profile import context_profile_override_warnings
        from lib.providers import resolve_context_filename

        for line in context_profile_override_warnings(
            config, providers,
            {
                p: resolve_context_filename(
                    (provider_config.get(p) or {}).get("context_file", "CLAUDE.md"),
                    p, provider_config.get(p) or {},
                )
                for p in providers
            },
        ):
            log.warning(line)
        report = None
        try:  # measure once, shared by hard/soft cap checks
            report = measure_artifacts(project_root, providers, capabilities)
        except Exception as exc:  # noqa: BLE001 - fail-soft
            log.warning(f"context.checks: measure_artifacts failed: {exc}")
        checks = [
            (context_budget, "check_over_hard_cap", {"report": report}),
            (context_budget, "check_over_soft_cap", {"report": report, "config": config}),
            (context_budget, "check_near_hard_cap", {"report": report}),
            (context_budget, "check_dangling_pointer", {}),
            (context_budget, "check_rule_unreachable", {}),
            (context_budget, "check_unread_channel", {}),
            (context_budget, "check_marker_in_rule", {}),
            (context_budget, "check_declared_surface_empty", {}),
            (context_budget, "check_legacy_artifact_present", {}),
            (context_budget, "check_agent_description_budget", {}),
            (doc_pointers, "check_dangling_doc_pointer", {}),
            (active_set_refs, "check_dangling_dispatch", {}),
            (active_set_refs, "check_dangling_mention", {}),
            (active_set_refs, "check_unresolved_placeholder", {}),
            (routing_collisions, "check_project_collisions", {
                "agent_meta_root": agent_meta_root, "config": config, "model": model}),
        ]
        if model is not None:
            checks.append(
                (routing_fragments_check, "check_routing_targets", {"model": model}))
    except Exception as exc:  # noqa: BLE001 - fail-soft
        log.warning(f"context.checks: setup failed: {exc}")
        return
    for module, name, extra in checks:
        if report is None and "report" in extra:
            continue
        try:
            check = getattr(module, name)
            for finding in check(project_root, providers, capabilities, active_set, **extra):
                _log_context_finding(log, finding)
        except Exception as exc:  # noqa: BLE001 - fail-soft, never abort the sync
            log.warning(f"{name}: check failed: {exc}")
