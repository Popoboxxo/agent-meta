"""Narrow, sanctioned managed-block regeneration for generated context files.

Issue #1695: with provider isolation active, a provider's own tooling may be
denied write access to another provider's context file (e.g. ``**/AGENTS.md``
in Claude's ``permissions.deny``). The generated context files nevertheless
carry derived values from ``.meta-config/project.yaml`` and builtins inside
their ``agent-meta:managed-begin .. managed-end`` block. This module provides
the narrow path that refreshes ONLY that block in existing generated context
files, reusing the exact render helpers of the full sync:

* only existing files at provider-configured context paths are touched;
* a file without a complete managed block is skipped (never created, never
  inserted, never overwritten);
* every byte outside the markers is preserved verbatim;
* the freshly rendered block comes from the current config/templates/variables
  via :func:`lib.context.render_managed_block_for_provider`;
* there are no CLI arguments for target path or block content — the target
  set is derived exclusively from the active provider registry/config.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .context import (
    _write_reader_context,
    render_managed_block_for_provider,
    resolve_context_target,
)
from .io import SyncError, safe_path
from .log import SyncLog
from .managed_block import MANAGED_BLOCK_RE, ManagedBlockError, replace_block
from .platform import load_platform_config
from .providers import (
    effective_runtime_gate_tier,
    load_provider_capabilities,
    load_providers_config,
    resolve_providers,
    runtime_gate_vars,
)
from .rules import provider_detail_path_vars
from .variables import (
    _orch_mode_flags,
    _provider_topology_flags,
    _resolve_orch_mode,
)


@dataclass
class ManagedBlockPlan:
    """Planned/observed state of one managed-block context file."""

    rel_path: str
    target_path: Path | None
    status: str  # "update" | "unchanged" | "skipped" | "error"
    detail: str = ""
    expected_block: str | None = None
    updated_content: str | None = field(default=None, repr=False)


def _orchestrator_override(config: dict, provider: str) -> dict | None:
    orch = config.get("orchestrator") if isinstance(config, dict) else None
    if not isinstance(orch, dict):
        return None
    overrides = orch.get("provider-overrides")
    if not isinstance(overrides, dict):
        return None
    entry = overrides.get(provider)
    return entry if isinstance(entry, dict) else None


def _provider_variables(
    agent_meta_root: Path,
    config: dict,
    provider: str,
    pc: dict,
    provider_config: dict,
    variables: dict,
    capabilities: dict,
    *,
    active_set,
) -> dict:
    """Build the provider-scoped render variables (Stage-4 parity).

    Mirrors the per-provider variable composition of
    ``sync_pipeline._sync_stage_contexts`` so the narrow renderer sees the same
    source-derived inputs as a full sync.
    """
    orch_config = config.get("orchestrator") if isinstance(config, dict) else {}
    orch_config = orch_config if isinstance(orch_config, dict) else {}
    provider_override = _orchestrator_override(config, provider)
    provider_mode = _resolve_orch_mode(orch_config, provider_override)
    provider_variables = dict(variables)
    if provider_override and provider_override.get("mode") is not None:
        provider_variables.update(_orch_mode_flags(provider_mode))
    caps = capabilities.get(provider, {})
    tier = effective_runtime_gate_tier(
        provider, config, provider_config, capabilities
    )
    provider_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))
    provider_variables.update(
        _provider_topology_flags(
            config,
            provider,
            agent_meta_root=agent_meta_root,
            mode=provider_mode,
            active_set=active_set,
        )
    )
    provider_variables.update(
        provider_detail_path_vars(pc, provider, provider_variables)
    )
    return provider_variables


def _with_discovery_overlay(provider_config: dict) -> dict:
    """Apply the ``agent-discovery`` path overlay to every provider entry.

    Mirrors the resolved provider config the full-sync Stage-4 loop renders
    with (:func:`lib.sync_pipeline.resolve_discovery_paths`). The overlay is
    applied to a copy so callers' registries are never mutated; the narrow path
    deliberately skips the artifact migration side effect and only re-derives
    the paths for rendering.
    """
    from .sync_pipeline import resolve_discovery_paths

    return {
        name: resolve_discovery_paths(entry)
        for name, entry in provider_config.items()
    }


def _resolve_provider_targets(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    provider_config: dict,
    providers: list,
    platform_vars: dict | None,
    *,
    active_set,
) -> list[ManagedBlockPlan]:
    """Plan one result per unique existing provider context target."""
    from .sync_pipeline import _context_auto_generate

    if not _context_auto_generate(config):
        log.note(
            "context_file",
            "auto_generate: false — managed-block regeneration skipped",
        )
        return [ManagedBlockPlan(
            rel_path="context_file", target_path=None, status="skipped",
            detail="context_file.auto_generate: false",
        )]

    capabilities = load_provider_capabilities(agent_meta_root)
    results: list[ManagedBlockPlan] = []
    seen_targets: set[str] = set()

    for provider in providers:
        pc = provider_config.get(provider) or {}
        resolved = resolve_context_target(config, provider, provider_config)
        if resolved is None:
            continue
        context_rel, adapter_line = resolved
        if context_rel in seen_targets:
            continue
        seen_targets.add(context_rel)

        try:
            target_path = safe_path(project_root, context_rel)
        except SyncError as exc:
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=None, status="error",
                detail=f"unsafe context path: {exc}",
            ))
            continue
        if not target_path.is_file():
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="skipped",
                detail="file does not exist (never created)",
            ))
            continue
        try:
            existing = target_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="error",
                detail=f"cannot read file: {type(exc).__name__}: {exc}",
            ))
            continue
        if not MANAGED_BLOCK_RE.search(existing):
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="skipped",
                detail="no complete agent-meta managed block marker",
            ))
            continue

        provider_variables = _provider_variables(
            agent_meta_root, config, provider, pc, provider_config, variables,
            capabilities, active_set=active_set,
        )
        try:
            expected = render_managed_block_for_provider(
                agent_meta_root, project_root, config, provider_variables, log,
                provider=provider, provider_config=provider_config,
                target_name=context_rel, adapter_line=adapter_line,
                platform_vars=platform_vars, active_set=active_set,
            )
        except (SyncError, ValueError, KeyError) as exc:
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="error",
                detail=f"managed block render failed: {type(exc).__name__}: {exc}",
            ))
            continue
        if expected is None:
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="skipped",
                detail="provider has no managed-block context strategy",
            ))
            continue
        expected = expected.rstrip("\n")
        try:
            updated = replace_block(existing, expected)
        except ManagedBlockError as exc:
            results.append(ManagedBlockPlan(
                rel_path=context_rel, target_path=target_path, status="error",
                detail=f"malformed managed block markers: {exc}",
                expected_block=expected,
            ))
            continue
        status = "unchanged" if updated == existing else "update"
        results.append(ManagedBlockPlan(
            rel_path=context_rel, target_path=target_path, status=status,
            expected_block=expected,
            updated_content=updated if status == "update" else None,
        ))
    return results


def _initialize_common(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    provider_config: dict | None,
    providers: list | None,
    platform_vars: dict | None,
) -> tuple[dict, list, dict | None]:
    if provider_config is None:
        provider_config = load_providers_config(agent_meta_root, config)
    provider_config = _with_discovery_overlay(provider_config)
    if providers is None:
        providers = resolve_providers(config, provider_config)
    if platform_vars is None:
        platforms = config.get("platforms", []) if isinstance(config, dict) else []
        platform_vars = load_platform_config(
            agent_meta_root, project_root, platforms or [], log
        )
    return provider_config, list(providers), platform_vars


def plan_managed_block_regeneration(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    *,
    active_set,
    provider_config: dict | None = None,
    providers: list | None = None,
    platform_vars: dict | None = None,
) -> list[ManagedBlockPlan]:
    """Read-only plan for the narrow managed-block refresh.

    Returns one :class:`ManagedBlockPlan` per unique physical context target.
    The function never writes a file.
    """
    provider_config, providers, platform_vars = _initialize_common(
        agent_meta_root, project_root, config, log, provider_config,
        providers, platform_vars,
    )
    return _resolve_provider_targets(
        agent_meta_root, project_root, config, variables, log,
        provider_config, providers, platform_vars, active_set=active_set,
    )


def check_managed_blocks(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    *,
    active_set,
    provider_config: dict | None = None,
    providers: list | None = None,
    platform_vars: dict | None = None,
) -> list[ManagedBlockPlan]:
    """Read-only drift gate: report managed blocks that differ from source."""
    return plan_managed_block_regeneration(
        agent_meta_root, project_root, config, variables, log,
        active_set=active_set, provider_config=provider_config,
        providers=providers, platform_vars=platform_vars,
    )


def regenerate_managed_blocks(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    *,
    active_set,
    dry_run: bool = False,
    provider_config: dict | None = None,
    providers: list | None = None,
    platform_vars: dict | None = None,
) -> list[ManagedBlockPlan]:
    """Rewrite ONLY differing managed blocks in existing context files.

    Returns the planning results; status ``"update"`` entries were written (or
    would be written under ``dry_run``). Bytes outside the managed markers and
    all unrelated files are left untouched.
    """
    provider_config, providers, platform_vars = _initialize_common(
        agent_meta_root, project_root, config, log, provider_config,
        providers, platform_vars,
    )
    results = _resolve_provider_targets(
        agent_meta_root, project_root, config, variables, log,
        provider_config, providers, platform_vars, active_set=active_set,
    )
    for result in results:
        if result.status == "update" and result.target_path is not None:
            log.action("UPDATE", result.rel_path, "managed block (narrow regeneration)")
            _write_reader_context(
                result.target_path,
                result.updated_content or "",
                agent_meta_root=agent_meta_root,
                project_root=project_root,
                config=config,
                provider_config=provider_config,
                dry_run=dry_run,
            )
        elif result.status == "unchanged":
            log.note_unchanged(result.rel_path)
        elif result.status == "error":
            log.error(result.rel_path, result.detail)
    return results
