#!/usr/bin/env python3
"""
agent-meta sync.py
==================
Generates .claude/agents/*.md for a project from agent-meta sources.
Manages .claude/3-project/<prefix>-<role>-ext.md extension files.
Syncs snippets, rules, hooks and external skill agents.

Usage:
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --init
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --only-variables
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-ext <role>
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --update-ext
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-rule <name>
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --create-hook <name>
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --dry-run
  python .agent-meta/scripts/sync.py --config .meta-config/project.yaml --validate
  python .agent-meta/scripts/sync.py --setup
  python .agent-meta/scripts/sync.py --add-skill <repo-url> --skill-name <name>
                                      --source <path> --role <role> [--entry <file>]

Config lookup order (when --config is omitted):
  1. .meta-config/project.yaml    (standard location — Zielprojekt + Meta-Repo self-hosting)
  2. agent-meta.config.yaml       (legacy flat-root)
  3. agent-meta.config.json       (legacy JSON fallback)

External skills (config/skills-registry.yaml in agent-meta):
  - Managed centrally in agent-meta (Modell A)
  - Each enabled skill generates a wrapper agent in .claude/agents/<role>.md
  - Skill files are copied to .claude/skills/<skill-name>/
  - Use --add-skill to register a new submodule + skill entry
  - Activate per-project via .meta-config/skills.yaml or project.yaml external-skills block
"""
from __future__ import annotations

import argparse
import contextlib
import sys
from dataclasses import replace
from pathlib import Path

# Windows consoles often default to cp1252 — the sync report contains UTF-8
# characters (— → ✓), so force UTF-8 output to avoid UnicodeEncodeError.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# --doctor must not touch the installation, not even with bytecode caches
# (IC-22 write boundary): decide before the first lib import.
if "--doctor" in sys.argv[1:] or "--health" in sys.argv[1:] \
        or "--optimize-config" in sys.argv[1:] \
        or "--apply-config-patch" in sys.argv[1:]:
    sys.dont_write_bytecode = True

# Add scripts/ directory to sys.path so lib/ is importable regardless of cwd
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

# Moved symbols (#481): validate helpers, pre-config CLI modes, the shared
# _SyncContext, the _handle_* mode handlers and the common tail live in
# lib/cli_commands.py; sync.py keeps only the CLI shell (parser, dispatch
# registry, main) and imports the handlers back for _MODE_HANDLERS.
from lib.checkpoint import validate_session_id
from lib.checkpoint_record import _handle_checkpoint
from lib.cli_commands import (
    _CONFIG_CANDIDATES,
    _build_context,
    _doctor_exit_code,
    _handle_activate_providers,
    _handle_apply_config_patch,
    _handle_audit_config,
    _handle_backup,
    _handle_check_commit_msg,
    _handle_check_managed_blocks,
    _handle_context_report,
    _handle_create_command,
    _handle_create_ext,
    _handle_create_hook,
    _handle_create_pr_template,
    _handle_create_rule,
    _handle_deactivate_providers,
    _handle_deactivation_status,
    _handle_delete_backup,
    _handle_doctor,
    _handle_fill_defaults,
    _handle_labels,
    _handle_list_backups,
    _handle_migrate_artifact_aliases,
    _handle_only_variables,
    _handle_optimize_config,
    _handle_pr_template_diff,
    _handle_pr_template_status,
    _handle_prune_backups,
    _handle_regenerate_managed_blocks,
    _handle_restore,
    _handle_status_artifacts,
    _handle_sync,
    _handle_update_ext,
    _handle_validate,
    _handle_validate_config_only,
    _handle_viz_cleanup,
    _handle_viz_only,
    _run_common_tail,
    _SyncContext,
    handle_scan_staged,
)
from lib.config import find_agent_meta_root, framework_checkout_problem
from lib.generated_file_drift import FORCE_USER_FILES_NOTICE
from lib.io import clear_gitignore_cache

# Re-exported for tests: tests/test_knowledge_sync_integration.py reads
# sync_module.sync_knowledge_engine (kept stable during the #481 split).
from lib.knowledge import sync_knowledge_engine  # noqa: F401  (deliberate re-export)
from lib.log import SyncLog
from lib.plan_ledger import handle_update_plan_ledger
from lib.status_view import (
    SourceGap,
    collect_status,
    render_status,
    resolve_agent_status_config,
)
from lib.progress_paths import resolve_progress_paths
from lib.rehydrate import _handle_rehydrate
from lib.se_validate import _handle_validate_se
from lib.spec_plan_validate import _handle_validate_spec_plan
from lib.sync_pipeline import (
    SYNC_BACKUP_MAX_AGE_DAYS as _PREVIEW_PRUNE_MAX_AGE_DAYS,
    SYNC_BACKUP_MAX_PER_SOURCE as _PREVIEW_PRUNE_MAX_PER_SOURCE,
    SYNC_BACKUP_MAX_TOTAL_PER_DIR as _PREVIEW_PRUNE_MAX_TOTAL,
    _managed_dirs_for_prune,
    resolve_backup_retention,
)

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

class _BackupLabelAction(argparse.Action):
    """Store the label; hint on stderr when the deprecated --label spelling is used."""

    def __call__(self, parser, namespace, values, option_string=None):
        if option_string == "--label":
            print("[DEPRECATED] --label is deprecated, use --backup-label",
                  file=sys.stderr)
        setattr(namespace, self.dest, values)


def _normalize_check_dry_run(args) -> None:
    """--check is a read-only CI gate: it must never allow real writes.

    If the caller forgot --dry-run, force it rather than silently writing files.

    ``--hash-report`` is a measurement channel for a *dry run* (#1475): it makes
    the run write exactly one JSON file inside the tmp sink, so it forces
    dry-run for the same reason (the report must describe what a write WOULD
    do, not what this run did).
    """
    if getattr(args, "hash_report", None) and not getattr(args, "dry_run", False):
        args.dry_run = True
    if getattr(args, "check", False) and not getattr(args, "dry_run", False):
        args.dry_run = True


def _validate_doctor_flags(parser, args) -> None:
    """--strict / --provider / --out belong to --doctor; reject them elsewhere."""
    if getattr(args, "doctor", False) and getattr(args, "health", False):
        parser.error("--doctor and --health are separate modes; pick one")
    if getattr(args, "doctor", False):
        return
    if getattr(args, "health", False):
        if args.out is not None:
            parser.error("--out can only be used together with --doctor")
        if getattr(args, "strict_skips", False):
            parser.error("--strict-skips can only be used together with --doctor")
        return
    out_allowed = getattr(args, "optimize_config", False)
    stray = [flag for flag, used in (
        ("--strict", args.strict and not getattr(args, "validate", False)),
        ("--strict-skips", getattr(args, "strict_skips", False)),
        ("--provider", args.provider is not None),
        ("--out", args.out is not None and not out_allowed)) if used]
    if stray:
        parser.error(f"{', '.join(stray)} can only be used together with --doctor")


def _handler_flag_name(handler) -> str:
    """CLI spelling of a mode handler (used for conflict diagnostics)."""
    name = handler.__name__
    if name == "handle_update_plan_ledger":
        return "--update-plan-ledger"
    stem = name[len("_handle_"):] if name.startswith("_handle_") else name
    return "--" + stem.replace("_", "-")


def _validate_update_models_flags(parser, args) -> None:
    """``--adopt-upstream`` is a variant of ``--update-models``, which always writes."""
    if not args.update_models:
        if args.adopt_upstream:
            parser.error("--adopt-upstream can only be used together with --update-models")
        return
    if args.dry_run or args.check:
        parser.error("--update-models always writes; it cannot be combined with "
                     "--dry-run/--check")


def _validate_agent_status_flags(parser, args) -> None:
    """``--agent-status``/``--status-probe-merge`` are exclusive read-only modes.

    Rejects every other mode, early/global/modifier flag, stray scope flag and
    probe flags outside the merge mode (Exit 2). ``--config``/
    ``--no-local-config``/``--harness`` and the inert companion flags stay
    allowed.
    """
    agent_active = bool(getattr(args, "agent_status", False))
    merge_active = bool(getattr(args, "status_probe_merge", False))
    probe_response = getattr(args, "probe_response", None)
    probe_state = getattr(args, "probe_state", None)
    if not (agent_active or merge_active):
        stray = [
            flag for flag, used in (
                ("--session", getattr(args, "session", None) is not None),
                ("--all", getattr(args, "status_all", False)),
                ("--format", getattr(args, "format", None) is not None),
                ("--detail", getattr(args, "detail", None) is not None),
                ("--probe-response", probe_response is not None),
                ("--probe-state", probe_state is not None),
            ) if used
        ]
        if stray:
            parser.error(
                f"{', '.join(stray)} can only be used together with "
                "--agent-status or --status-probe-merge")
        return

    if agent_active and merge_active:
        parser.error(
            "--agent-status and --status-probe-merge are separate modes; pick one")

    mode_flag = "--status-probe-merge" if merge_active else "--agent-status"
    own_handlers = (
        {_handle_status_probe_merge} if merge_active else {_handle_agent_status}
    )
    conflicts = [
        _handler_flag_name(handler)
        for predicate, handler in _MODE_HANDLERS
        if handler not in own_handlers and predicate(args)
    ]
    for flag, used in (
        ("--clear-cache", getattr(args, "clear_cache", False)),
        ("--test-plugin", getattr(args, "test_plugin", None) is not None),
        ("--update-models", getattr(args, "update_models", False)),
        ("--adopt-upstream", getattr(args, "adopt_upstream", False)),
        ("--render-standalone", getattr(args, "render_standalone", False)),
        ("--admin-only", getattr(args, "admin_only", False)),
        ("--admin", getattr(args, "admin", False)),
        ("--add-skill", getattr(args, "add_skill", None) is not None),
        ("--setup", getattr(args, "setup", False)),
        ("--scan-staged", getattr(args, "scan_staged", False)),
        ("--hash-report", getattr(args, "hash_report", None) is not None),
        ("--init", getattr(args, "init", False)),
        ("--check", getattr(args, "check", False)),
        ("--dry-run", getattr(args, "dry_run", False)),
        ("--json", getattr(args, "json", False)),
        ("--fail-on-p0", getattr(args, "fail_on_p0", False)),
        ("--viz", getattr(args, "viz", False)),
        ("--viz-mode", getattr(args, "viz_mode", None) is not None),
        ("--include-semantic", getattr(args, "include_semantic", False)),
        ("--accept", getattr(args, "accept", None) is not None),
        ("--accept-runtime", getattr(args, "accept_runtime", None) is not None),
        ("--preview", getattr(args, "preview", None) is not None),
        ("--strict", getattr(args, "strict", False)),
        ("--strict-skips", getattr(args, "strict_skips", False)),
        ("--provider", getattr(args, "provider", None) is not None),
        ("--out", getattr(args, "out", None) is not None),
    ):
        if used and flag not in conflicts:
            conflicts.append(flag)
    if not merge_active:
        for flag, used in (
            ("--probe-response", probe_response is not None),
            ("--probe-state", probe_state is not None),
        ):
            if used and flag not in conflicts:
                conflicts.append(flag)
    if conflicts:
        parser.error(
            f"{', '.join(conflicts)} cannot be combined with {mode_flag}")
    if getattr(args, "session", None) is not None and getattr(args, "status_all", False):
        parser.error("--session and --all are mutually exclusive")
    if merge_active:
        if probe_response is not None and probe_state is not None:
            parser.error(
                "--probe-response and --probe-state are mutually exclusive")
        if probe_response and probe_response.count("-") > 1:
            parser.error("--probe-response - can only be used once")


def _validate_managed_block_flags(parser, args) -> None:
    """``--regenerate-managed-blocks`` / ``--check-managed-blocks`` are exclusive modes."""
    regen = getattr(args, "regenerate_managed_blocks", False)
    check = getattr(args, "check_managed_blocks", False)
    if regen and check:
        parser.error(
            "--regenerate-managed-blocks and --check-managed-blocks are separate "
            "modes; pick one")
    if not (regen or check):
        return
    own_handlers = {_handle_regenerate_managed_blocks, _handle_check_managed_blocks}
    conflicts = [
        _handler_flag_name(handler)
        for predicate, handler in _MODE_HANDLERS
        if handler not in own_handlers and predicate(args)
    ]
    for flag, used in (
        ("--check", getattr(args, "check", False)),
        ("--init", getattr(args, "init", False)),
        ("--setup", getattr(args, "setup", False)),
        ("--add-skill", getattr(args, "add_skill", None) is not None),
        ("--render-standalone", getattr(args, "render_standalone", False)),
        ("--clear-cache", getattr(args, "clear_cache", False)),
        ("--admin-only", getattr(args, "admin_only", False)),
        ("--admin", getattr(args, "admin", False)),
        ("--update-models", getattr(args, "update_models", False)),
        ("--test-plugin", getattr(args, "test_plugin", None) is not None),
        ("--scan-staged", getattr(args, "scan_staged", False)),
    ):
        if used and flag not in conflicts:
            conflicts.append(flag)
    if conflicts:
        parser.error(
            f"{', '.join(conflicts)} cannot be combined with "
            "--regenerate-managed-blocks/--check-managed-blocks")


def _validate_hash_report_flags(parser, args) -> None:
    """``--hash-report`` measures a dry run; reject combinations it cannot serve."""
    out = getattr(args, "hash_report", None)
    if not out:
        return
    if any(getattr(args, flag, False) for flag in _STDOUT_CLEAN_MODES):
        parser.error(
            "--hash-report cannot be combined with a stdout-clean report mode "
            "(the JSON contract would collide)")


def _handle_health(ctx: _SyncContext) -> None:
    """Handle ``--health`` (issue #1389): additive read-only health report.

    The four checks live in :func:`lib.doctor.run_health`; this handler only
    prints them and maps severities to the existing doctor exit-code matrix
    (ERROR -> 1, WARNING -> 1 only with ``--strict``, else 0).
    """
    from lib.doctor import print_doctor_json, print_health_text, run_health

    ctx.read_only = True
    ctx.mode = "health"
    try:
        report = run_health(ctx.project_root, ctx.agent_meta_root, ctx.config,
                            providers=getattr(ctx.args, "provider", None))
    except Exception as exc:  # noqa: BLE001 -- any internal failure -> exit 2
        print(f"error: health.internal-error: {type(exc).__name__}", file=sys.stderr)
        sys.exit(2)
    if getattr(ctx.args, "json", False):
        print_doctor_json(report)
    else:
        print_health_text(report)
    sys.exit(_doctor_exit_code(report, bool(getattr(ctx.args, "strict", False))))


def _validate_optimize_flags(parser, args) -> None:
    """--include-semantic needs --optimize-config; --fill-defaults is a lossy conflict.

    ``--fill-defaults`` materialises defaults into the config, so the L0 proof
    baseline would change; the optimizer aborts with ``meta-optimizer.lossy-flag``
    (Exit 2, IC-24). The same applies to the applier: the config it was bound to
    (hash + preview) must not be rewritten by a second mode in the same
    invocation, and ``--fill-defaults`` would dispatch first.
    """
    if getattr(args, "include_semantic", False) and not getattr(args, "optimize_config", False):
        parser.error("--include-semantic can only be used together with --optimize-config")
    lossy_modes = [
        flag for flag, used in (
            ("--optimize-config", getattr(args, "optimize_config", False)),
            ("--apply-config-patch", getattr(args, "apply_config_patch", None) is not None),
        ) if used and getattr(args, "fill_defaults", False)
    ]
    if lossy_modes:
        from lib.meta_optimizer import LOSSY_FLAG_CODE

        print(
            f"error: {LOSSY_FLAG_CODE}: {lossy_modes[0]} cannot be combined with "
            "--fill-defaults (defaults would be materialised, changing the proof "
            "baseline)",
            file=sys.stderr,
        )
        sys.exit(2)


def _validate_apply_flags(parser, args) -> None:
    """``--apply-config-patch`` needs ``--accept`` and a preview/dry-run (IC-24).

    ``--accept`` is mandatory because the application is an explicit user
    approval; without ``--preview`` *and* without ``--dry-run`` the invocation
    would silently write on the strength of a mere agent message, so it is
    rejected as a usage error (Exit 2).
    """
    applying = getattr(args, "apply_config_patch", None) is not None
    if not applying:
        stray = [flag for flag, used in (
            ("--accept", args.accept is not None),
            ("--accept-runtime", args.accept_runtime is not None),
            ("--preview", args.preview is not None)) if used]
        if stray:
            parser.error(
                f"{', '.join(stray)} can only be used together with --apply-config-patch")
        return
    if not args.accept:
        parser.error("--apply-config-patch requires at least one --accept <id>")
    if args.preview is None and not getattr(args, "dry_run", False):
        parser.error(
            "--apply-config-patch requires --preview <preview.json> or --dry-run")


def _validate_progress_flags(parser, args) -> None:
    """Progress modes are exclusive with each other and every other mode (M1).

    ``_dispatch`` is first-match-wins, so a combination would silently run only
    one mode. Like ``_validate_optimize_flags`` this turns the ambiguity into a
    usage error (Exit 2) instead.
    """
    report = getattr(args, "progress_report", None) is not None
    update = getattr(args, "progress_update", False)
    if not report and not update:
        return
    if report and update:
        parser.error(
            "--progress-report and --progress-update are separate modes; pick one")
    matching = [handler for predicate, handler in _MODE_HANDLERS if predicate(args)]
    if len(matching) > 1:
        names = [
            "--" + handler.__name__[len("_handle_"):].replace("_", "-")
            for handler in matching
            if handler not in (_handle_progress_report, _handle_progress_update)
        ]
        parser.error(
            "--progress-report/--progress-update cannot be combined with "
            + ", ".join(names))


def _warn_progress(log, message) -> None:
    """Emit a progress finding through ``log.warning`` when available."""
    warning = getattr(log, "warning", None)
    if callable(warning):
        warning(str(message))


def _progress_error(message: str) -> None:
    """Report an invalid progress CLI input and exit 1 (handler layer, n4)."""
    print(f"  !  progress: {message}", file=sys.stderr)
    sys.exit(1)


def _progress_plan_arg(args):
    """The plan path of a progress mode: ``--progress-report PLAN`` or ``--plan``."""
    value = getattr(args, "progress_report", None)
    if isinstance(value, str) and value.strip():
        return value
    return getattr(args, "plan", None)


def _resolve_progress_plan(ctx) -> Path | None:
    """Resolve the plan inside the project root; exit 1 when missing/outside (n5).

    A relative path is resolved against the project root (never the process
    cwd); containment is checked on the resolved path so a ``..`` segment or a
    symlink escape is rejected.
    """
    raw = _progress_plan_arg(ctx.args)
    if not raw:
        return None
    root = Path(ctx.project_root).resolve()
    plan_path = Path(raw)
    if not plan_path.is_absolute():
        plan_path = root / plan_path
    try:
        resolved = plan_path.resolve()
        resolved.relative_to(root)
    except (OSError, ValueError):
        _progress_error("--plan must be inside the project root")
    if not resolved.is_file():
        _progress_error(f"plan not found: {raw}")
    return resolved


def _handle_progress_report(ctx: _SyncContext) -> None:
    """Read-only ``--progress-report`` (IC-7, AC-1357.12).

    Aggregates the store without ``--session-id`` (that session only with it),
    merges the plan projection when a plan is given and renders with the
    resolved display config. Since issue #1279 the read side also renders the
    CheckpointStore session state (or ``current.md`` as a fallback) so progress
    is visible during a running operation, not only post-hoc. ``--style``
    overrides ``progress.display.style``; ``style: off`` or ``enabled: false``
    print nothing (Exit 0). An empty result is empty output (Exit 0); a corrupt
    store degrades to the projection.
    """
    from lib.progress import (
        merge_sources,
        plan_progress,
        read_progress,
        render_progress,
        resolve_display_config,
    )
    from lib.progress_view import render_checkpoint_progress

    ctx.read_only = True
    ctx.mode = "progress-report"
    args = ctx.args
    config = getattr(ctx, "config", None)
    log = getattr(ctx, "log", None)

    display = resolve_display_config(config)
    for finding in display.findings:
        _warn_progress(log, finding)
    paths = resolve_progress_paths(ctx.project_root, config)
    for finding in paths.findings:
        _warn_progress(log, getattr(finding, "message", finding))

    plan_path = _resolve_progress_plan(ctx)
    session_id = getattr(args, "session_id", None)
    stored = read_progress(
        ctx.project_root,
        scope_id=session_id or None,
        config=config,
        progress_root=paths.progress_dir,
    )
    projected = plan_progress(plan_path) if plan_path is not None else []
    events = merge_sources(stored, projected)

    style = getattr(args, "style", None) or display.style
    if not display.enabled or style == "off":
        sys.exit(0)
    # Only read the checkpoint store when something can be printed (N2).
    checkpoint_view = render_checkpoint_progress(
        ctx.project_root,
        session_id=session_id or None,
        config=config,
        agent_meta_root=getattr(ctx, "agent_meta_root", None),
    )
    if not events and not checkpoint_view:
        sys.exit(0)
    sections = []
    if events:
        sections.append(render_progress(
            events,
            style=style,
            columns=display.columns,
            show_percent=display.show_percent,
        ))
    if checkpoint_view:
        sections.append(checkpoint_view)
    output = "\n\n".join(section for section in sections if section)
    if output:
        print(output)
    sys.exit(0)


def _progress_status(raw) -> str | None:
    """Validate ``--status`` against STATUSES + STATUS_ALIASES; exit 1 when unknown."""
    from lib.progress import STATUS_ALIASES, STATUSES

    if raw is None:
        return None
    value = str(raw).strip().lower().replace("-", "_")
    value = STATUS_ALIASES.get(value, value)
    if value not in STATUSES:
        _progress_error(
            "--status must be one of: "
            + ", ".join(STATUSES + tuple(STATUS_ALIASES)))
    return value


def _progress_int(args, name: str) -> int | None:
    """Parse an optional integer flag; exit 1 instead of a traceback."""
    raw = getattr(args, name, None)
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        _progress_error(f"--{name} must be an integer")
    return None


def _handle_progress_update(ctx: _SyncContext) -> None:
    """Write mode ``--progress-update`` (IC-7, AC-1357.11/17).

    Requires ``--task`` (first id, normalized) and a scope: ``--session-id``
    wins over ``--plan-id``, which wins over the plan id derived from
    ``--plan``. Status/percent/step validation runs before any write. The
    progress paths are resolved exactly once and handed to ``merge_progress``;
    a successful merge -- including a fail-soft warning -- exits 0.
    """
    from lib.plan_identity import derive_plan_id, normalize_task_id
    from lib.progress import ProgressEvent, merge_progress

    ctx.mode = "progress-update"
    args = ctx.args
    config = getattr(ctx, "config", None)
    log = getattr(ctx, "log", None)

    raw_tasks = [str(task) for task in (getattr(args, "task", None) or [])]
    if not raw_tasks:
        _progress_error("--progress-update requires --task")
    task_id = normalize_task_id(raw_tasks[0])

    plan_path = _resolve_progress_plan(ctx)
    session_id = getattr(args, "session_id", None) or None
    plan_id = getattr(args, "plan_id", None) or None
    if not plan_id and plan_path is not None:
        plan_id = derive_plan_id(plan_path)
    if not session_id and not plan_id:
        _progress_error(
            "--progress-update requires --session-id, --plan or --plan-id")

    status = _progress_status(getattr(args, "status", None))
    percent = _progress_int(args, "percent")
    step = _progress_int(args, "step")
    total = _progress_int(args, "total")
    if percent is not None and not 0 <= percent <= 100:
        _progress_error("--percent must be an integer between 0 and 100")
    if (step is not None and step < 0) or (total is not None and total < 0):
        _progress_error("--step/--total must not be negative")
    if step is not None and total is not None and step > total:
        _progress_error("--step must not exceed --total")

    paths = resolve_progress_paths(ctx.project_root, config)
    for finding in paths.findings:
        _warn_progress(log, getattr(finding, "message", finding))

    event = ProgressEvent(
        task_id=task_id,
        plan_id=plan_id,
        title=getattr(args, "title", None) or "",
        phase=getattr(args, "phase", None) or "",
        step=step,
        total=total,
        unit=getattr(args, "unit", None) or "",
        status=status or "running",
        percent=percent,
        scope=getattr(args, "system_scope", None) or "",
        impact=getattr(args, "impact", None) or "",
        details=getattr(args, "details", None) or "",
        artifacts=tuple(getattr(args, "artifact", None) or ()),
        eta=getattr(args, "eta", None) or "",
        agent=getattr(args, "agent", None) or "",
        source="explicit",
    )
    written = merge_progress(
        ctx.project_root,
        [event],
        session_id=session_id,
        plan_id=plan_id,
        config=config,
        progress_root=paths.progress_dir,
        log=log,
    )
    print(f"  i  progress: {task_id} -> {session_id or plan_id} ({written} event(s))")
    sys.exit(0)


def _run_artifact_gate(ctx) -> None:
    """Read-only artifact-contract gate for ``--check`` / ``--validate``.

    Validates the generated artifacts already present in the project against
    each active provider's declared format contract (spec §5, plan Task 3).
    ERROR findings fail loud with rc 1; a normal sync never calls this gate and
    only emits ``[WARN] artifact-contract:`` lines. Dispatch is registry-driven
    (``frontmatter-mechanism`` / ``surface-version`` / ``allowed-fields``
    values), never a provider-name branch.
    """
    args = ctx.args
    if not (getattr(args, "check", False) or getattr(args, "validate", False)):
        return
    from lib.agent_sync import collect_artifact_findings

    findings = collect_artifact_findings(
        ctx.agent_meta_root, ctx.project_root, ctx.config, log=ctx.log
    )
    if not findings:
        return
    print(
        f"  X  artifact-contract: {len(findings)} finding(s) in generated artifacts",
        file=sys.stderr,
    )
    for rel, finding in findings:
        print(f"       {rel}: {finding.message}", file=sys.stderr)
    sys.exit(1)


def _run_viz_source_gate(ctx) -> None:
    """Hard gate for ``viz.event_source``: unknown value -> ERROR, exit 1.

    Mirrors ``_run_artifact_gate`` (spec #1479, AC-1479.12): applies to
    ``--check``, ``--validate`` and ``--validate-config-only`` only. The check
    deliberately lives outside ``load_config``/``_validate_config`` — a
    ``sys.exit`` there would hit every runtime reader (e.g. the admin server's
    viz config loader). ``none`` while viz is active is a WARNING (exit 0).
    """
    if not any((getattr(ctx.args, "check", False),
                getattr(ctx.args, "validate", False),
                getattr(ctx.args, "validate_config_only", False))):
        return
    from lib.viz import validate_event_source

    errors = 0
    for severity, message in validate_event_source(ctx.config):
        print(f"  {'X' if severity == 'ERROR' else '!'}  {message}", file=sys.stderr)
        errors += severity == "ERROR"
    if errors:
        sys.exit(1)


def _build_arg_parser() -> argparse.ArgumentParser:
    """Construct the sync.py CLI argument parser (flag-based interface)."""
    # allow_abbrev=False: the bytecode guard above and the --doctor flag
    # validation match the exact flag spelling, so `--doc` must not resolve to it.
    parser = argparse.ArgumentParser(
        description="Sync agent-meta agents into a project.",
        allow_abbrev=False,
    )
    parser.add_argument("--config", required=False, default=None,
                        help="Path to project.yaml (default: auto-detect .meta-config/project.yaml "
                             "or legacy agent-meta.config.yaml). Not required for --add-skill.")
    parser.add_argument("--no-local-config", action="store_true",
                        help="Ignore the local config overlay (<config>.local) for this run "
                             "(CI determinism).")
    parser.add_argument("--init", action="store_true",
                        help="Also generate CLAUDE.md from template (only if not present)")
    parser.add_argument("--only-variables", action="store_true",
                        help="Only substitute {{VARIABLE}} in existing CLAUDE.md")
    parser.add_argument("--regenerate-managed-blocks", action="store_true",
                        help="Narrow sanctioned refresh (issue #1695): rewrite ONLY "
                             "the agent-meta managed block inside existing generated "
                             "context files (CLAUDE.md, AGENTS.md, …) from the current "
                             "config/templates/variables. Preserves all bytes outside "
                             "the markers and leaves unrelated files untouched; never "
                             "creates files or inserts missing markers. Takes no path "
                             "or content arguments; honours --dry-run.")
    parser.add_argument("--check-managed-blocks", action="store_true",
                        help="Read-only drift gate (issue #1695): exit 1 and report "
                             "findings when a managed block in an existing generated "
                             "context file differs from the freshly rendered "
                             "source-derived block. Writes nothing; fix with "
                             "--regenerate-managed-blocks.")
    parser.add_argument("--cleanup-preview", action="store_true",
                        help="Planning-only, side-effect-free JSON preview of the stale "
                             "agent files a sync would remove. Emits exactly "
                             "one JSON object on stdout; writes nothing (no index write, "
                             "no unlink, no backup, no clone/submodule). Exit code 0 even "
                             "for a non-empty stale set, 1 only on internal failure.")
    parser.add_argument("--status-artifacts", action="store_true",
                        help="Report the resolved artifact-locations matrix (Issue #1186). "
                             "With --json emit one JSON object (schema_version '1') with every "
                             "class (path/files, mode, source, exists); otherwise print a "
                             "23-row table. Read-only; exit 2 when a class is unresolvable.")
    parser.add_argument("--agent-status", action="store_true",
                        dest="agent_status",
                        help="Print the read-only artefact-only agent status snapshot "
                             "(checkpoint, progress, plan ledger, handoff, viz). "
                             "Exclusive with all other modes; no writes, exit 0 even "
                             "without sources/config.")
    parser.add_argument("--session", metavar="ID", default=None,
                        help="With --agent-status: read only this session id.")
    parser.add_argument("--all", action="store_true", dest="status_all",
                        help="With --agent-status: aggregate all sessions.")
    parser.add_argument("--format", choices=("table", "list", "compact", "json"),
                        default=None,
                        help="With --agent-status: output format (overrides "
                             "agent_status.format).")
    parser.add_argument("--detail", choices=("summary", "normal", "full"),
                        default=None,
                        help="With --agent-status/--status-probe-merge: detail "
                             "level (overrides agent_status.detail). Distinct "
                             "from --details.")
    parser.add_argument("--status-probe-merge", action="store_true",
                        dest="status_probe_merge",
                        help="Print the read-only merged agent status snapshot "
                             "(artefact snapshot merged with pre-delivered probe "
                             "responses or probe state). Exclusive with all other "
                             "modes; no probe execution, no writes.")
    parser.add_argument("--probe-response", action="append", metavar="PATH|-",
                        default=None,
                        help="With --status-probe-merge: read pre-delivered probe "
                             "response texts (UTF-8) from PATH or '-' (stdin, at "
                             "most once). Repeatable.")
    parser.add_argument("--probe-state", choices=("unavailable", "empty"),
                        default=None,
                        help="With --status-probe-merge: record the probe source "
                             "without response texts (unavailable = no probe tool "
                             "declared + gap; empty = no running rows, no gap).")
    parser.add_argument("--migrate-artifact-aliases", action="store_true",
                        help="Preview a migration of legacy artifact-location aliases "
                             "(Issue #1186, D1) into the artifact-locations matrix. Prints a "
                             "ready-to-paste snippet; writes nothing unless --write is given. "
                             "With --write the project.yaml is updated atomically and "
                             "comment-preservingly; idempotent. Exit 1 on alias/matrix "
                             "divergence or when the matrix is disabled.")
    parser.add_argument("--write", action="store_true",
                        help="With --migrate-artifact-aliases: apply the planned alias "
                             "migration to project.yaml (atomic, comment-preserving, "
                             "idempotent). Without that flag this is a no-op.")
    parser.add_argument("--context-report", action="store_true",
                        help="Measure the rendered context artifacts (entry file, rules, "
                             "orchestrator, harness roster) per active provider. Renders into "
                             "a work dir under <tmp-sink>/context-report/ and writes only "
                             "there. Exit 1 on context.over-hard-cap, 2 when the tmp-sink "
                             "is disabled (tmp-sink.disabled).")
    parser.add_argument("--optimize-config", action="store_true",
                        help="Read-only config optimizer (IC-24): propose removal "
                             "candidates for .meta-config/project.yaml and prove (L0) "
                             "that removing every deterministic candidate keeps all "
                             "generated artifacts byte-identical. Writes proposal.json, "
                             "proposal.diff and proof.json below "
                             "<tmp-sink>/meta-optimizer/<ts>/ and nothing else. Exit 0 "
                             "(also with candidates), 1 on meta-optimizer.proof-failed, "
                             "2 on tmp-sink.disabled, meta-optimizer.render-failed or "
                             "--fill-defaults (meta-optimizer.lossy-flag).")
    parser.add_argument("--include-semantic", action="store_true",
                        help="With --optimize-config: also report semantic hints "
                             "(duplicate-value, relocate-*, semantic-merge). Hints are "
                             "never applicable (no hunk, no proof level).")
    parser.add_argument("--apply-config-patch", metavar="FILE", default=None,
                        help="Apply a remove-only config patch (IC-24 applier): read "
                             "proposal.json, recompute the candidates, reconcile the "
                             "redacted hunks and replace .meta-config/project.yaml "
                             "atomically -- all-or-nothing. Requires --accept and either "
                             "--dry-run (write only preview.json) or --preview FILE "
                             "(bind the application to a previously written preview). "
                             "Writes the protocol applied.json and the redacted "
                             "project.yaml.bak below <tmp-sink>/meta-optimizer/<ts>/. "
                             "Exit 0 all applied, 1 any rejection/proof/stale/version/"
                             "preview mismatch (nothing written), 2 usage or sink error.")
    parser.add_argument("--accept", nargs="+", action="extend", default=None, metavar="ID",
                        help="With --apply-config-patch: the candidate IDs the user "
                             "approved (mandatory; there is no implicit application). "
                             "IDs of hints are rejected with 'not-applicable'.")
    parser.add_argument("--accept-runtime", nargs="+", action="extend", default=None,
                        metavar="ID",
                        help="With --apply-config-patch: additionally confirm the "
                             "candidates whose approval_level is 'confirm-runtime' "
                             "(runtime readers); without it they are rejected with "
                             "'needs-runtime-confirmation'.")
    parser.add_argument("--preview", metavar="FILE", default=None,
                        help="With --apply-config-patch: the preview.json the user was "
                             "shown. The application is bound to it (identical ID sets, "
                             "hash, version and recomputed hunks); a mismatch aborts "
                             "with meta-optimizer.preview-mismatch (exit 1).")
    parser.add_argument("--doctor", action="store_true",
                        help="Diagnose the installation against the known-issues registry "
                             "(config/known-issues.yaml). Writes nothing into the project or "
                             "agent-meta; only --out writes one JSON report into "
                             "<tmp-sink>/doctor/. Exit 0 without ERROR, 1 with ERROR (or "
                             "WARNING with --strict), 2 on runtime error, with --strict on "
                             "doctor.registry-invalid, or when --out is rejected "
                             "(doctor.out-outside-tmp-sink, doctor.tmp-sink.disabled). "
                             "The sync-pending check runs 'sync.py --check --dry-run' "
                             "(about 25 s).")
    parser.add_argument("--health", action="store_true",
                        help="Read-only installation health report (issue #1389): "
                             "framework checkout, generated roles per active provider, "
                             "version drift and *.sync-backup-* hygiene. Writes nothing. "
                             "Exit 0 without ERROR (WARNING with --strict), 1 with ERROR, "
                             "2 on runtime error. Use --json for doctor-findings-v1 JSON.")
    parser.add_argument("--strict", action="store_true",
                        help="With --validate: extension managed-block drift exits 1. "
                             "With --doctor: WARNING findings exit 1, an invalid registry "
                             "entry (doctor.registry-invalid) is an ERROR and exits 2")
    parser.add_argument("--strict-skips", action="store_true",
                        help="With --doctor: opt-in transition flag (issue #1461, deprecated "
                             "in the next minor). Raises runtime skips (doctor.detector-"
                             "unavailable) from INFO to WARNING so --strict can fail on them. "
                             "Default off: skips never change the exit code.")
    parser.add_argument("--provider", nargs="+", action="extend", metavar="P", default=None,
                        help="With --doctor: only check these active providers")
    parser.add_argument("--out", metavar="FILE", default=None,
                        help="With --doctor: also write the JSON report to FILE, which must "
                             "lie inside <tmp-sink>/doctor/ (e.g. .tmp/doctor/<ts>.json). "
                             "With --optimize-config: run directory inside "
                             "<tmp-sink>/meta-optimizer/ (default: a fresh timestamped "
                             "subdirectory).")
    parser.add_argument("--hash-report", metavar="FILE", default=None,
                        help="Measurement side channel for --check-only rebaselines "
                             "(issue #1475): implies --dry-run and writes ONE JSON object "
                             "to FILE (must lie inside the tmp sink, e.g. "
                             ".tmp/rebaseline/hash-report.json) with the two hash sidecars "
                             "the dry run WOULD have written "
                             "(generated-file-hashes.json, context-hashes.json) plus the "
                             "coverage facts of the run (dirs, singles, actions, "
                             "captured_writes, captured_removals, complete). Nothing "
                             "is written into the project; the dry run stays write-free. "
                             "Exit 2 on a sink/containment violation "
                             "(sync.tmp-sink.disabled, "
                             "sync.hash-report.out-outside-tmp-sink).")
    parser.add_argument("--json", action="store_true",
                        help="With --status-artifacts, --context-report, --optimize-config "
                             "or --doctor: emit the report as JSON")
    parser.add_argument("--profile", choices=("full", "compact", "both"), default="full",
                        help="With --context-report: context profile to report "
                             "(compact is reserved for Phase 2)")
    parser.add_argument("--create-ext", metavar="ROLE",
                        help="Create extension file for ROLE (or 'all'). "
                             "Does not overwrite existing files.")
    parser.add_argument("--update-ext", action="store_true",
                        help="Update managed block in all existing extension files. Hand-edited "
                             "blocks are skipped (warning) unless --force; --role ROLE limits "
                             "the run; --check lists drift without writing (exit 1)")
    parser.add_argument("--create-rule", metavar="NAME",
                        help="Create .claude/rules/<NAME>.md template (never overwrites)")
    parser.add_argument("--create-hook", metavar="NAME",
                        help="Create .claude/hooks/<NAME>.sh template (never overwrites). "
                             "Enable via .meta-config/project.yaml: "
                             "hooks: <NAME>: enabled: true")
    parser.add_argument("--create-command", metavar="NAME",
                        help="Create .claude/commands/<NAME>.md template (never overwrites)")
    parser.add_argument("--create-pr-template", metavar="NAME",
                        help="Create .meta-config/pr-templates/<NAME>.md as a "
                             "project override from the effective PR template "
                             "(never overwrites; respects --dry-run/--check).")
    parser.add_argument("--pr-template-status", action="store_true",
                        help="Print the PR template status table (read-only; "
                             "Phase 2). Respects --dry-run/--check.")
    parser.add_argument("--pr-template-diff", metavar="NAME",
                        help="Print a unified diff of the project PR template "
                             "override against the framework template "
                             "(read-only; Phase 2). Respects --dry-run/--check.")
    parser.add_argument("--fill-defaults", action="store_true",
                        help="Write missing config fields with their default values into "
                             ".meta-config/project.yaml (or .json). Structural fields (dod-preset, "
                             "max-parallel-agents, speech-mode, dod.*) are written when absent. "
                             "Missing variable keys are reported as warnings only.")
    parser.add_argument("--setup", action="store_true",
                        help="Interactive setup wizard: guided creation of .meta-config/project.yaml "
                             "followed by --init sync. Use before the first sync on a new project.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be done without writing files")
    parser.add_argument("--check", action="store_true",
                        help="CI mode (forces dry-run): exit 1 if any file would be "
                             "written/changed or an [ERROR] was recorded, exit 0 "
                             "if everything is up to date. "
                             "Use to fail CI when provider context files are out of sync.")
    parser.add_argument("--fail-on-p0", action="store_true",
                        help="Opt-in EXIT CODE only: exit 1 after a plain sync if any "
                             "[P0] finding or [ERROR] was recorded (default: exit 0). "
                             "The run itself is an ordinary WRITING sync: it rewrites "
                             "the provider outputs (CLAUDE.md/AGENTS.md, .claude/, "
                             ".gemini/, .opencode/, ...), the .meta-config sidecars "
                             "(hash baselines, allowlist, resolved matrix) and "
                             "sync.log exactly like a plain sync. CI sets this itself.")
    parser.add_argument("--validate", action="store_true",
                        help="Validate sync output against the configured test repository. "
                             "Resolves test-repo.path from project.yaml (relative or absolute), "
                             "optionally overridden by AGENT_META_TEST_REPO env var. "
                             "Performs a full sync into the test repo and fails on errors recorded "
                             "during that run. Leaves sync.log untouched.")
    parser.add_argument("--validate-config-only", action="store_true",
                        help="Like --validate, but skips the repository-wide "
                             "consistency scan of the agent-meta sources. Use "
                             "only after running scripts/consistency-check.py "
                             "once for the checkout (scenario harness dev "
                             "profile): project config, active-set and "
                             "generated-output checks still run in full.")
    parser.add_argument("--validate-se", action="store_true",
                        help="Standalone SE-cascade validation (issue #338): read-only "
                             "checks over the project's docs/se artifacts against the "
                             "#339 conventions (B1-B5): REQ frontmatter enums, taxonomy "
                             "naming incl. version-suffix ban, ADR lifecycle + open_adrs "
                             "integrity, L2 separation, review IDs. Exit 0 when clean or "
                             "when no SE artifacts exist; exit 1 with a findings list "
                             "otherwise.")
    parser.add_argument("--validate-spec-plan", action="store_true",
                        help="Standalone spec/plan-workflow validation (F12): checks the "
                             "project's docs/specs and docs/plans artifacts for required "
                             "sections, placeholders, traceability, approval markers, ledger "
                             "format and the plan task graph. Exit 0 when clean, when no "
                             "artifacts exist, or when the workflow is disabled; exit 1 with "
                             "a findings list otherwise.")
    parser.add_argument("--check-commit-msg", metavar="FILE", default=None,
                        help="Standalone commit-trailer gate (issue #1247): check a commit "
                             "message file against the configured commit.trailers ('-' reads "
                             "stdin). Exit 0 when ok/nothing configured/warnings only, 1 when "
                             "a trailer is missing, duplicated or the message has a BOM, 2 "
                             "when the file cannot be read. Read-only; writes no files.")
    parser.add_argument("--rehydrate", action="store_true",
                        help="Read-only resume path: print the resume context of the "
                             "newest unfinished session (plan/task/checkpoint identity, "
                             "next open task, drift). Writes nothing, runs no sync, and "
                             "exits 0 even when there is nothing to resume.")
    parser.add_argument("--checkpoint", action="store_true",
                        help="Write mode: append one checkpoint to the session "
                             "store (.meta-viz/checkpoints/ and its progress "
                             "write-through). Requires --session-id, --task, "
                             "--agent and --status "
                             "(completed|failed|timeout|in_progress). Plan "
                             "identity is explicit only: --plan-id, or --plan "
                             "<path> to derive it. Exit 1 on missing arguments "
                             "or a store error, 0 after a successful write.")
    parser.add_argument("--session-id", metavar="ID", default=None,
                        help="Session id for --checkpoint (one file per session "
                             "under .meta-viz/checkpoints/).")
    parser.add_argument("--agent", metavar="NAME", default=None,
                        help="Agent name for --checkpoint.")
    parser.add_argument("--plan", metavar="PATH", default=None,
                        help="Plan path for --checkpoint; its plan id is derived "
                             "from the document (or its file-stem slug). Never "
                             "random. Ignored when --plan-id is given.")
    parser.add_argument("--plan-id", metavar="ID", default=None,
                        help="Explicit plan id for --checkpoint. Takes precedence "
                             "over --plan.")
    parser.add_argument("--description", metavar="TEXT", default=None,
                        help="Task description for --checkpoint.")
    parser.add_argument("--summary", metavar="TEXT", default=None,
                        help="Status summary for --checkpoint.")
    parser.add_argument("--next-step", metavar="TEXT", default=None,
                        help="Next step for --checkpoint.")
    parser.add_argument("--update-plan-ledger", metavar="PLAN", nargs="?",
                        default=None, const="",
                        help="Write mode: rewrite the leading task checkboxes and/or the "
                             "first 'Status:' header of PLAN (path inside the project root). "
                             "Mark tasks done with --task <id>..., reset them with --open, "
                             "set the status via --status <s>. Combine with --dry-run for a "
                             "preview; exit 1 on missing arguments, a missing plan or an "
                             "unmatched task id.")
    parser.add_argument("--task", nargs="*", default=None, metavar="ID",
                        help="Task id(s) for --update-plan-ledger (normalized, "
                             "e.g. '1' or 'task-1'); for --checkpoint the first "
                             "id is normalized and recorded.")
    parser.add_argument("--open", action="store_true",
                        help="With --update-plan-ledger --task: reset the task checkboxes "
                             "to '- [ ]' instead of marking them done.")
    parser.add_argument("--status", metavar="STATUS", default=None,
                        help="With --update-plan-ledger: value for the first 'Status:' "
                             "header line of the plan. With --checkpoint: one of "
                             "completed|failed|timeout|in_progress.")
    parser.add_argument("--progress-report", nargs="?", const="", default=None,
                        metavar="PLAN",
                        help="Read-only progress report: render the progress store "
                             "(aggregated without --session-id, else that session) and, "
                             "when PLAN is given, merge the plan's checkbox projection. "
                             "Also renders the CheckpointStore session state (or the "
                             "current.md progress file as a fallback), so a running "
                             "operation is visible. --style overrides "
                             "progress.display.style. Exit 1 for a missing plan or one "
                             "outside the project root.")
    parser.add_argument("--progress-update", action="store_true",
                        help="Write mode: merge one progress event into the scoped "
                             "store. Requires --task and a scope (--session-id, "
                             "--plan-id or --plan). Exit 1 on invalid input.")
    parser.add_argument("--style", metavar="STYLE", default=None,
                        help="With --progress-report: auto|bar|table|text|off "
                             "(overrides progress.display.style).")
    parser.add_argument("--percent", metavar="N", default=None,
                        help="With --progress-update: explicit progress percent (0-100).")
    parser.add_argument("--step", metavar="N", default=None,
                        help="With --progress-update: completed units of --total.")
    parser.add_argument("--total", metavar="N", default=None,
                        help="With --progress-update: total units.")
    parser.add_argument("--unit", metavar="U", default=None,
                        help="With --progress-update: unit label for --step/--total.")
    parser.add_argument("--title", metavar="T", default=None,
                        help="With --progress-update: task title.")
    parser.add_argument("--phase", metavar="P", default=None,
                        help="With --progress-update: phase label.")
    parser.add_argument("--system-scope", metavar="TEXT", default=None,
                        dest="system_scope",
                        help="With --progress-update: affected system scope.")
    parser.add_argument("--impact", metavar="TEXT", default=None,
                        help="With --progress-update: impact description.")
    parser.add_argument("--details", metavar="TEXT", default=None,
                        help="With --progress-update: free-form details.")
    parser.add_argument("--artifact", action="append", metavar="PATH", default=None,
                        help="With --progress-update: artifact path (repeatable).")
    parser.add_argument("--eta", metavar="TEXT", default=None,
                        help="With --progress-update: ETA text.")
    parser.add_argument("--approved-by", metavar="ACTOR", default=None,
                        choices=["user-instruction"],
                        help="With --update-plan-ledger: provenance actor for an "
                             "APPROVED status. Requires spec-plan-workflow."
                             "approval.mode='delegated' and a dated status "
                             "'APPROVED (<YYYY-MM-DD>)'; writes "
                             "'> approved-by: user-instruction <date>' directly "
                             "below the status.")
    parser.add_argument("--test-plugin", metavar="ID", default=None,
                        help="Run the health check for one plugin from the catalog and exit.")
    parser.add_argument("--render-standalone", action="store_true",
                        help="Render fully self-contained, English-only copies of every "
                             "1-generic agent template into standalone/agents/ — no Python/"
                             "project.yaml required to use them, no {{PLACEHOLDER}} left over. "
                             "Combine with --check for a read-only CI drift check.")
    parser.add_argument("--viz", action="store_true",
                        help="Generate static agent visualization (mindmap + interactive HTML)")
    parser.add_argument("--viz-mode", choices=["off", "static", "dynamic", "full"], default=None,
                        help="Visualization mode: off (default), static (mindmap only), "
                             "dynamic (agent event logging + reports), full (both)")
    parser.add_argument("--viz-only", action="store_true",
                        help="Only generate visualization, skip sync")
    parser.add_argument("--viz-cleanup", action="store_true",
                        help="Clean up old visualization sessions")
    parser.add_argument("--clear-cache", action="store_true",
                        help="Clear the outcome cache")

    # Cross-harness dev isolation (issue #547)
    parser.add_argument("--harness", metavar="NAME", default=None,
                        help="Activate a harness from config/harnesses/<NAME>.yaml and "
                             "enforce its write isolation: sync refuses to run when the "
                             "project root lies outside the harness's declared checkout-"
                             "root. Overrides the AGENT_META_HARNESS environment variable. "
                             "No harness active by default (fully backwards compatible).")

    # Provider deactivation
    parser.add_argument("--deactivate-providers", nargs="*", metavar="PROVIDER",
                        default=None,
                        help="Deactivate providers: zip and remove their directories. "
                             "Pass provider names or omit for all. "
                             "Use --activate-providers to restore.")
    parser.add_argument("--activate-providers", nargs="*", metavar="PROVIDER",
                        default=None,
                        help="Activate (restore) providers from backup zips. "
                             "Pass provider names or omit for all backed-up providers.")
    parser.add_argument("--deactivation-status", action="store_true",
                        help="Show provider deactivation status")

    # Backup & Restore
    parser.add_argument("--backup", nargs="*", metavar="PROVIDER",
                         default=None,
                         help="Create a timestamped backup of provider directories "
                              "and project config. Pass provider names or omit for all. "
                              "Use --backup-label to add a description.")
    # #1203: `--labels` is reserved for the issue-taxonomy CLI (#1188).
    # `allow_abbrev=False` above already keeps `--labels` from silently
    # binding to `--label`; `--backup-label` is the canonical, unambiguous
    # spelling while `--label` stays as a deprecated alias (same dest).
    parser.add_argument("--backup-label", "--label", metavar="TEXT", default=None,
                        dest="label", action=_BackupLabelAction,
                        help="Optional label/description for --backup. "
                             "--label is a deprecated alias of --backup-label.")
    parser.add_argument("--restore", metavar="ARCHIVE",
                        help="Restore provider directories from a backup archive. "
                             "Use --restore-providers to select specific providers.")
    parser.add_argument("--restore-providers", nargs="*", metavar="PROVIDER",
                        default=None,
                        help="Which providers to restore from --restore (default: all)")
    parser.add_argument("--force", action="store_true",
                        help="With --update-ext: overwrite hand-edited managed blocks. "
                             "With --restore: clean restore, remove the existing provider "
                             "directory before restoring it (--restore). Without "
                             "it, backup files are merged over the existing tree.")
    parser.add_argument("--force-user-files", action="store_true",
                        help="Overwrite user-authored agent and command files even when no "
                             "backup can be written, and delete context files of inactive "
                             "providers (backup first) without asking. "
                             + FORCE_USER_FILES_NOTICE)
    parser.add_argument("--list-backups", action="store_true",
                        help="List all available backup archives with metadata")
    parser.add_argument("--delete-backup", metavar="ARCHIVE",
                        help="Delete a specific backup archive")
    parser.add_argument("--prune-backups", action="store_true",
                        help="Delete old backups according to retention policy")
    parser.add_argument("--prune-sync-backups", action="store_true",
                        help="Prune *.sync-backup-* files in managed dirs (per-source + "
                             "per-dir cap, gitignored only); with --dry-run only list them")

    # Issue-label taxonomy (issue #1188, T21/IC-4). Distinct from --label /
    # --backup-label, which carry a backup description (F-3).
    parser.add_argument("--labels", action="store_true",
                        help="Issue-label taxonomy against the tracker (not the backup "
                             "description of --label/--backup-label): print the dry-run "
                             "diff (create/update/no-op) and exit 0. Combine with --apply "
                             "to write the labels and .meta-config/issue-labels-state.json, "
                             "with --check for a read-only CI drift gate (exit 1 on drift), "
                             "or with --explain to print the resolved value and its source. "
                             "Never commits.")
    parser.add_argument("--explain", action="store_true",
                        help="With --labels: print the resolved value and its source per "
                             "axis/value (<key> <- <source>); without --check/--apply no "
                             "tracker request is made.")

    # Config audit
    parser.add_argument("--audit-config", action="store_true",
                        help="Audit project config against templates + role-defaults. "
                             "Reports roles_without_template (error), templates_without_default "
                             "(info), deprecated_roles (warning), orphaned_pipelines (warning). "
                             "Use --apply to additionally comment out deprecated roles in "
                             ".meta-config/project.yaml (idempotent, comment-preserving).")
    parser.add_argument("--apply", action="store_true",
                        help="When combined with --audit-config: rewrite project.yaml to comment "
                             "out deprecated roles. No-op without --audit-config.")

    # Admin UI server (zero-dependency stdlib HTTP server)
    parser.add_argument("--admin", action="store_true",
                        help="Start Admin UI server after running sync (port: --admin-port)")
    parser.add_argument("--admin-only", action="store_true",
                        help="Start Admin UI server without running sync first")
    parser.add_argument("--admin-port", type=int, default=7420,
                        help="Admin UI server port (default: 7420)")

    # Model discovery
    parser.add_argument("--update-models", action="store_true",
                        help="Update the model library from provider APIs. In the framework "
                             "checkout: config/generated/model-registry.json; in a consumer "
                             "project: only .meta-config/generated/model-registry.json. Also "
                             "reports tier models missing from the result (--json for JSON).")
    parser.add_argument("--adopt-upstream", action="store_true",
                        help="With --update-models in a consumer with model-library.source: "
                             "local: import the framework's models, prices and curation into "
                             "the local library once (no network). Own entries and prices "
                             "changed by you are kept; the project stays local.")

    # Secret scanning for auto-commits (issue #694)
    parser.add_argument("--scan-staged", action="store_true",
                        help="Scan git-staged file contents for secrets (issue #694 pre-commit gate) and exit.")

    # External skill management
    parser.add_argument("--add-skill", metavar="REPO_URL",
                        help="Register a new external skill: git submodule add + config entry")
    parser.add_argument("--skill-name", metavar="NAME",
                        help="Skill identifier (used in config/skills-registry.yaml)")
    parser.add_argument("--source", metavar="PATH",
                        help="Path to skill directory within the submodule repo")
    parser.add_argument("--role", metavar="ROLE",
                        help="Agent role name (--add-skill: wrapper agent; --update-ext: "
                             "only that role's extension)")
    parser.add_argument("--entry", metavar="FILE", default="SKILL.md",
                        help="Entry file within the skill directory (default: SKILL.md)")
    return parser


# ---------------------------------------------------------------------------
# --cleanup-preview (IC-06): planning-only, side-effect-free JSON preview
# ---------------------------------------------------------------------------

_PREVIEW_VERSION = 1
# The OQ-2 default policy is owned by the sync pipeline; the preview imports
# the same constants instead of mirroring them (parity, advisory #1123).


class CleanupPreviewLog(SyncLog):
    """Collecting ``SyncLog`` variant for ``--cleanup-preview`` (IC-06).

    Records exactly like :class:`SyncLog` but never writes to stderr: the
    preview's stdout is a machine-consumed JSON contract, so diagnostic noise
    must not bleed into the process output. The retained lists keep the
    planning traversal inspectable in tests.
    """

    def warn(self, message: str) -> None:
        if message in self._seen_warnings:
            return
        self._seen_warnings.add(message)
        self.warnings.append(f"[WARN]   {message}")

    def error(self, target: str, message: str) -> None:
        self.errors.append(f"[ERROR]  {target:<50}  {message}")


def _preview_expected_filenames(
    config: dict,
    variables: dict,
    provider: str,
    pc: dict,
    role_map: dict,
    overrides: dict,
    target_dir: Path,
    project_root: Path,
    agent_meta_root: Path,
    log: SyncLog,
    active_set,
) -> set:
    """Filenames the provider's agent sync would (re)write this run.

    IC-18 no. 16: the role filter is ``ActiveSet.roles`` (single source), not
    the raw ``config["roles"]`` allowlist.

    Mirrors the planning half of ``sync_agents_for_provider`` without composing
    or writing any content: the skip-gates decide membership, the IC-03
    collector adds the active external-skill wrappers (unconditional, no
    capability gate).
    """
    from lib.agent_sync import (
        _collect_active_skill_wrapper_filenames,
        _should_skip_role,
    )
    from lib.roles import resolve_activation_gates

    gates = resolve_activation_gates(agent_meta_root, config)
    allowed_roles = set(active_set.roles)
    expected: set = set()
    for role, source_path in overrides.items():
        skip, filename = _should_skip_role(
            role, source_path, provider, pc, role_map, allowed_roles,
            config, variables, project_root, target_dir, log, gates=gates)
        if skip:
            continue
        expected.add(filename)
    expected |= _collect_active_skill_wrapper_filenames(agent_meta_root, config)
    return expected


def _preview_foreign_entries(
    target_dir: Path,
    pc: dict,
    expected: set,
    stale_names: set,
    project_root: Path,
) -> list:
    """Enumerate the candidate files that would survive (IC-06 ``foreign``).

    ``plan_agent_cleanup`` returns only the removable set, so the foreign set is
    derived here as the complement over the provider's candidate globs:
    candidates that are neither expected (managed) nor stale (removable).
    ``legacy_unmarked`` is the OQ-3 flag: True when the file carries no
    recognised primary agent-meta provenance marker (marker-less legacy file
    awaiting user-approved manual removal).
    """
    from lib.agent_sync import (
        _agent_has_provenance,
        _iter_agent_candidates,
        _read_text_or_none,
    )
    from lib.rule_index import _relative_posix

    foreign: list = []
    for candidate in _iter_agent_candidates(target_dir, pc):
        if candidate.name in expected or candidate.name in stale_names:
            continue
        text = _read_text_or_none(candidate)
        foreign.append({
            "path": _relative_posix(candidate, project_root),
            "legacy_unmarked": text is None or not _agent_has_provenance(candidate, text),
        })
    return foreign


def _preview_backup_selection(
    target_dir: Path,
    project_root: Path,
    max_age_days: int = _PREVIEW_PRUNE_MAX_AGE_DAYS,
    max_per_source: int = _PREVIEW_PRUNE_MAX_PER_SOURCE,
    max_total: int = _PREVIEW_PRUNE_MAX_TOTAL,
) -> list:
    """``(project-relative path, reason)`` pairs for ``target_dir`` (issue #1391).

    *reason* is one of ``age`` / ``count`` / ``total`` as reported by
    ``generated_file_drift.select_prunable_sync_backups_with_reasons``.
    """
    from lib.generated_file_drift import select_prunable_sync_backups_with_reasons
    from lib.rule_index import _relative_posix

    if not target_dir.is_dir():
        return []
    return sorted(
        (
            (_relative_posix(path, project_root), reason)
            for path, reason in select_prunable_sync_backups_with_reasons(
                target_dir, max_per_source, max_total=max_total,
                project_root=project_root, max_age_days=max_age_days)
        ),
        key=lambda item: item[0],
    )


def _preview_backups_to_prune(
    target_dir: Path,
    project_root: Path,
    max_age_days: int = _PREVIEW_PRUNE_MAX_AGE_DAYS,
    max_per_source: int = _PREVIEW_PRUNE_MAX_PER_SOURCE,
    max_total: int = _PREVIEW_PRUNE_MAX_TOTAL,
) -> list:
    """Pure would-be-prune list for ``target_dir`` (IC-06 ``backups_to_prune``).

    Delegates the candidate selection to
    ``generated_file_drift.select_prunable_sync_backups_with_reasons`` -- the
    same pure helper ``prune_sync_backups`` deletes from -- so the read-only
    preview can never silently diverge from the real retention decision
    (advisory #1123). The policy values are the ones resolved from
    ``sync.backup-retention`` by the caller (issue #1391); the defaults are the
    historical 3 / 30 / 30.
    """
    return [path for path, _reason in _preview_backup_selection(
        target_dir, project_root, max_age_days, max_per_source, max_total)]


def _handle_prune_sync_backups(ctx: _SyncContext) -> None:
    """Handle ``--prune-sync-backups`` (#1195): prune or (--dry-run) list candidates.

    Retention comes from ``sync.backup-retention`` (issue #1391); the output
    carries the effective ``policy`` plus a per-file ``selection`` reason
    (``age`` / ``count`` / ``total``).
    """
    import json

    from lib.generated_file_drift import prune_sync_backups
    from lib.providers import load_providers_config

    keep, max_age_days, max_total = resolve_backup_retention(ctx.config)
    provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
    candidates: list = []
    selection: list = []
    for managed_dir in _managed_dirs_for_prune(ctx.project_root, ctx.config, provider_config):
        picked = _preview_backup_selection(
            managed_dir, ctx.project_root, max_age_days, keep, max_total)
        if ctx.args.dry_run:
            candidates += [path for path, _reason in picked]
            selection += [
                {"path": path, "reason": reason} for path, reason in picked]
        else:
            deleted = prune_sync_backups(
                managed_dir, ctx.project_root, ctx.log, False,
                max_age_days=max_age_days, max_per_source=keep, max_total=max_total)
            candidates += deleted
            reason_of = dict(picked)
            selection += [
                {"path": path, "reason": reason_of[path]}
                for path in deleted if path in reason_of]
    print(json.dumps(
        {
            "dry_run": bool(ctx.args.dry_run),
            "policy": {
                "keep": keep,
                "max-age-days": max_age_days,
                "max-total": max_total,
            },
            "candidates": sorted(candidates),
            "selection": sorted(selection, key=lambda item: item["path"]),
        },
        indent=2, ensure_ascii=False))
    ctx.read_only = True  # skip the common tail (summary/index writes)
    ctx.mode = "prune-sync-backups"


def _cleanup_fingerprint(stale_entries: list) -> str:
    """Stable ``sha256:…`` hash over the canonicalized stale set (IC-06).

    Canonicalization sorts by ``(provider, path, reason, tracked, adopted)`` so
    the fingerprint is order-independent and changes whenever the apply handler
    would see a different stale set (TOCTOU detection, IC-07).
    """
    import hashlib
    import json

    canonical = sorted(
        (
            {
                "provider": entry.provider,
                "path": entry.path,
                "reason": entry.reason,
                "tracked": entry.tracked,
                "adopted": entry.adopted,
            }
            for entry in stale_entries
        ),
        key=lambda item: (
            item["provider"], item["path"], item["reason"],
            item["tracked"], item["adopted"],
        ),
    )
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def _handle_cleanup_preview(ctx: _SyncContext) -> None:
    """Handle ``--cleanup-preview`` (IC-06).

    Runs a planning-only traversal over every active provider, reusing the pure
    computation (``_resolve_sync_targets``, ``_should_skip_role``, IC-03
    collectors, ``plan_agent_cleanup``) and calling no writer stage. Emits
    exactly one JSON object on stdout; rc 0 even for a non-empty stale set, rc 1
    only on internal failure. ``backups_to_prune`` is computed with the project's
    ``sync.backup-retention`` policy (issue #1391), i.e. the same values the real
    pruner and ``--prune-sync-backups`` use.
    """
    import json
    from datetime import datetime, timezone

    from lib.agent_sync import (
        _collect_all_registry_wrapper_filenames,
        _resolve_sync_targets,
        plan_agent_cleanup,
    )
    from lib.providers import load_providers_config, resolve_providers

    log = CleanupPreviewLog()
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    variables = ctx.variables
    # Issue #1391: the preview must use the same retention policy as the real
    # pruner (``sync.backup-retention``), not the constant defaults.
    keep, max_age_days, max_total = resolve_backup_retention(config)

    try:
        provider_config = load_providers_config(agent_meta_root, config)
        providers = resolve_providers(config, provider_config)
        wrapper_filenames = _collect_all_registry_wrapper_filenames(agent_meta_root)

        provider_payload: list = []
        stale_entries: list = []
        for provider in providers:
            pc, role_map, overrides, target_dir = _resolve_sync_targets(
                provider, provider_config, agent_meta_root, project_root,
                config, True, log)
            if pc is None:
                continue
            expected = _preview_expected_filenames(
                config, variables, provider, pc, role_map, overrides,
                target_dir, project_root, agent_meta_root, log, ctx.active_set)
            stale = plan_agent_cleanup(
                target_dir, expected, provider, wrapper_filenames, pc, project_root)
            stale_entries.extend(stale)
            stale_names = {Path(entry.path).name for entry in stale}
            provider_payload.append({
                "provider": provider,
                "stale": [
                    {
                        "path": entry.path,
                        "reason": entry.reason,
                        "tracked": entry.tracked,
                        "adopted": entry.adopted,
                    }
                    for entry in stale
                ],
                "foreign": _preview_foreign_entries(
                    target_dir, pc, expected, stale_names, project_root),
                "backups_to_prune": _preview_backups_to_prune(
                    target_dir, project_root, max_age_days, keep, max_total),
            })

        payload = {
            "version": _PREVIEW_VERSION,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "providers": provider_payload,
            "fingerprint": _cleanup_fingerprint(stale_entries),
        }
    except Exception as exc:  # noqa: BLE001 — any internal failure → rc 1
        print(json.dumps(
            {"version": _PREVIEW_VERSION, "error": f"{type(exc).__name__}: {exc}"},
            ensure_ascii=False))
        sys.exit(1)

    print(json.dumps(payload, indent=2, ensure_ascii=False))
    ctx.read_only = True
    ctx.mode = "cleanup-preview"


def _handle_agent_status(ctx) -> None:
    """Handle ``--agent-status``: read-only artefact snapshot, Rev. 4 pur."""
    ctx.read_only = True
    ctx.mode = "agent-status"
    args = ctx.args
    log = getattr(ctx, "log", None)
    config = getattr(ctx, "config", {})

    cfg = resolve_agent_status_config(config)
    for finding in cfg.findings:
        if log is not None:
            log.warning(finding)
    if cfg.enabled is False:
        sys.exit(0)

    session_id = getattr(args, "session", None)
    if session_id is not None:
        try:
            validate_session_id(session_id)
        except ValueError as exc:
            print(f"  !  agent-status: {exc}", file=sys.stderr)
            sys.exit(1)

    scope = "all" if getattr(args, "status_all", False) else "current"
    snapshot = collect_status(
        ctx.project_root, config, session_id=session_id, scope=scope)
    config_path = getattr(ctx, "config_path", None)
    if config == {} and (
        config_path is None or not Path(config_path).exists()
    ):
        gap = SourceGap(
            source="config",
            message="no project config; using documented defaults",
            kind="missing",
        )
        snapshot = replace(snapshot, gaps=snapshot.gaps + (gap,))

    format_name = getattr(args, "format", None) or cfg.format
    detail = getattr(args, "detail", None) or cfg.detail
    print(render_status(snapshot, format=format_name, detail=detail))
    sys.exit(0)


def _handle_status_probe_merge(ctx) -> None:
    """Handle ``--status-probe-merge``: local read-only probe merge (IC-3/F5).

    Order (F5): resolve config (``enabled: false`` -> exit 0 without any probe
    file/stdin I/O) -> read/validate probe input (I/O or UTF-8 error -> exit 1
    before ``collect_status``) -> fresh ``collect_status`` -> config-missing
    gap -> merge -> render. No probe execution, messaging, network, process
    launch or writes.
    """
    ctx.read_only = True
    ctx.mode = "status-probe-merge"
    args = ctx.args
    log = getattr(ctx, "log", None)
    config = getattr(ctx, "config", {})

    cfg = resolve_agent_status_config(config)
    for finding in cfg.findings:
        if log is not None:
            log.warning(finding)
    if cfg.enabled is False:
        sys.exit(0)

    session_id = getattr(args, "session", None)
    if session_id is not None:
        try:
            validate_session_id(session_id)
        except ValueError as exc:
            print(f"  !  status-probe-merge: {exc}", file=sys.stderr)
            sys.exit(1)

    response_texts = []
    probe_response = getattr(args, "probe_response", None)
    probe_state = getattr(args, "probe_state", None)
    if probe_response:
        for source in probe_response:
            try:
                if source == "-":
                    buffer = getattr(sys.stdin, "buffer", None)
                    raw = buffer.read() if buffer is not None else sys.stdin.read()
                    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                else:
                    text = Path(source).read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                print(
                    f"  !  status-probe-merge: cannot read probe response "
                    f"{source!r}: {exc}",
                    file=sys.stderr,
                )
                sys.exit(1)
            if isinstance(text, str) and text.strip():
                response_texts.append(text)

    scope = "all" if getattr(args, "status_all", False) else "current"
    snapshot = collect_status(
        ctx.project_root, config, session_id=session_id, scope=scope)
    config_path = getattr(ctx, "config_path", None)
    if config == {} and (
        config_path is None or not Path(config_path).exists()
    ):
        gap = SourceGap(
            source="config",
            message="no project config; using documented defaults",
            kind="missing",
        )
        snapshot = replace(snapshot, gaps=snapshot.gaps + (gap,))

    from lib import status_probe

    merged = status_probe.merge_probe_results(
        snapshot,
        response_texts,
        project_root=ctx.project_root,
        config=config,
        probe_state=probe_state,
        now=None,
    )
    format_name = getattr(args, "format", None) or cfg.format
    detail = getattr(args, "detail", None) or cfg.detail
    print(status_probe.render_merged_status(
        merged, format=format_name, detail=detail))
    sys.exit(0)


# Ordered (predicate, handler) table. Order mirrors the original if/elif
# chain exactly -- the first matching predicate wins, so flag precedence is
# preserved. The default (no predicate matches) is _handle_sync.
_MODE_HANDLERS = [
    (lambda a: a.fill_defaults, _handle_fill_defaults),
    (lambda a: a.audit_config, _handle_audit_config),
    (lambda a: a.labels, _handle_labels),
    (lambda a: a.only_variables, _handle_only_variables),
    (lambda a: a.regenerate_managed_blocks, _handle_regenerate_managed_blocks),
    (lambda a: a.check_managed_blocks, _handle_check_managed_blocks),
    (lambda a: a.cleanup_preview, _handle_cleanup_preview),
    (lambda a: a.status_artifacts, _handle_status_artifacts),
    (lambda a: a.migrate_artifact_aliases, _handle_migrate_artifact_aliases),
    (lambda a: a.context_report, _handle_context_report),
    (lambda a: a.optimize_config, _handle_optimize_config),
    (lambda a: a.apply_config_patch is not None, _handle_apply_config_patch),
    (lambda a: a.health, _handle_health),
    (lambda a: a.doctor, _handle_doctor),
    (lambda a: a.create_ext, _handle_create_ext),
    (lambda a: a.update_ext, _handle_update_ext),
    (lambda a: a.create_rule, _handle_create_rule),
    (lambda a: a.create_hook, _handle_create_hook),
    (lambda a: a.create_command, _handle_create_command),
    (lambda a: a.create_pr_template is not None, _handle_create_pr_template),
    (lambda a: a.pr_template_status, _handle_pr_template_status),
    (lambda a: a.pr_template_diff is not None, _handle_pr_template_diff),
    (lambda a: a.viz_only, _handle_viz_only),
    (lambda a: a.viz_cleanup, _handle_viz_cleanup),
    (lambda a: a.deactivation_status, _handle_deactivation_status),
    (lambda a: a.deactivate_providers is not None, _handle_deactivate_providers),
    (lambda a: a.activate_providers is not None, _handle_activate_providers),
    (lambda a: a.backup is not None, _handle_backup),
    (lambda a: a.restore, _handle_restore),
    (lambda a: a.list_backups, _handle_list_backups),
    (lambda a: a.delete_backup, _handle_delete_backup),
    (lambda a: a.prune_backups, _handle_prune_backups),
    (lambda a: a.prune_sync_backups, _handle_prune_sync_backups),
    (lambda a: a.validate, _handle_validate),
    (lambda a: a.validate_config_only, _handle_validate_config_only),
    (lambda a: a.validate_se, _handle_validate_se),
    (lambda a: a.validate_spec_plan, _handle_validate_spec_plan),
    (lambda a: a.check_commit_msg is not None, _handle_check_commit_msg),
    (lambda a: a.rehydrate, _handle_rehydrate),
    (lambda a: a.checkpoint, _handle_checkpoint),
    (lambda a: a.progress_report is not None, _handle_progress_report),
    (lambda a: a.progress_update, _handle_progress_update),
    (lambda a: a.update_plan_ledger is not None, handle_update_plan_ledger),
    (lambda a: getattr(a, "agent_status", False), _handle_agent_status),
    (lambda a: getattr(a, "status_probe_merge", False), _handle_status_probe_merge),
]


# Modes that run _build_context with dry_run forced on and stdout on stderr.
_STDOUT_CLEAN_MODES = ("cleanup_preview", "prune_sync_backups", "context_report", "deactivation_status",
                       "doctor", "health", "optimize_config", "apply_config_patch", "status_artifacts",
                       "migrate_artifact_aliases", "agent_status", "status_probe_merge")

# Exit-code convention: 1 generic sync failure, 2 usage/doctor runtime,
# 3 framework checkout missing (issue #1388).
EXIT_FRAMEWORK_CHECKOUT_MISSING = 3


def _early_project_root(args) -> Path | None:
    """Best-effort project root for the pre-render guard (issues #1388/#1397).

    Mirrors the derivation in ``_build_context``: an explicit ``--config`` wins
    (``<root>/.meta-config/project.yaml`` → two levels up, any other location →
    its parent directory), otherwise an auto-detect candidate below the cwd
    makes the cwd the project root. Returns ``None`` when neither exists yet
    (e.g. before the setup wizard), which keeps the guard's strict legacy
    default: a missing checkout is then still reported.
    """
    explicit = getattr(args, "config", None)
    if explicit:
        config_resolved = Path(explicit).resolve()
        if config_resolved.parent.name == ".meta-config":
            return config_resolved.parent.parent
        return config_resolved.parent
    cwd = Path.cwd()
    if any((cwd / candidate).exists() for candidate in _CONFIG_CANDIDATES):
        return cwd
    return None


def _dispatch(ctx: _SyncContext) -> None:
    """Select and run the mode handler matching the parsed CLI flags."""
    for predicate, handler in _MODE_HANDLERS:
        if predicate(ctx.args):
            handler(ctx)
            return
    _handle_sync(ctx)


def main() -> None:
    """Parse CLI args and drive the sync: early modes, dispatch, common tail."""
    parser = _build_arg_parser()
    args = parser.parse_args()
    _validate_doctor_flags(parser, args)
    _validate_optimize_flags(parser, args)
    _validate_apply_flags(parser, args)
    _validate_managed_block_flags(parser, args)
    _validate_progress_flags(parser, args)
    _validate_update_models_flags(parser, args)
    _validate_agent_status_flags(parser, args)
    _normalize_check_dry_run(args)
    _validate_hash_report_flags(parser, args)
    # Start every run with a fresh gitignore probe cache (#752): a long-lived
    # process must not reuse an ignore decision from a previous run.
    clear_gitignore_cache()

    # Early-exit mode: scan staged files for secrets (issue #694)
    if args.scan_staged:
        sys.exit(handle_scan_staged())

    script_path = Path(__file__).resolve()
    agent_meta_root = find_agent_meta_root(script_path)

    # Fail fast on a missing/uninitialised framework checkout (issue #1388),
    # but only when this project actually expects one (submodule layout or
    # self-hosting, see _framework_root_expected): scratch/temp copies of the
    # framework legitimately carry no .git (issue #1397). Strictly before
    # _build_context, so nothing is written or rendered. A message-only exit
    # keeps stderr to exactly one actionable line.
    problem = framework_checkout_problem(agent_meta_root, _early_project_root(args))
    if problem is not None:
        print(
            f"error: {problem}. Run: "
            "git submodule update --init .agent-meta",
            file=sys.stderr,
        )
        sys.exit(EXIT_FRAMEWORK_CHECKOUT_MISSING)

    log = SyncLog()
    log.force_user_files = args.force_user_files

    # #1475: --hash-report turns this run into a measuring dry run -- collect
    # the content the two hash-capture stages would have written, then hand it
    # to the report file after the sync tail.
    ctx = None
    with contextlib.ExitStack() as stack:
        # The overlay state (a ``lib.io._DryRunState``), not a plain dict: it
        # carries ``writes`` (path -> would-be content) and ``removals``.
        pending = None
        if getattr(args, "hash_report", None):
            from lib import io as _io

            pending = stack.enter_context(_io.dry_run_overlay())
        try:
            # Read-only status modes never run the interactive setup wizard.
            allow_setup = not (
                getattr(args, "agent_status", False)
                or getattr(args, "status_probe_merge", False)
            )
            build_kwargs = {} if allow_setup else {"allow_setup": False}
            if any(getattr(args, flag, False) for flag in _STDOUT_CLEAN_MODES):
                # IC-06 / IC-22: the preview/report must emit exactly one JSON object
                # on stdout and write nothing outside its own sink. Context building
                # is shared CLI plumbing that can print (auto-detect banner) and, when
                # self-hosting, touch the schema enum — so run it with dry_run forced
                # on and stdout redirected to stderr.
                saved_dry_run = args.dry_run
                args.dry_run = True
                with contextlib.redirect_stdout(sys.stderr):
                    ctx = _build_context(
                        args, agent_meta_root, log, **build_kwargs)
                args.dry_run = saved_dry_run
            else:
                ctx = _build_context(
                    args, agent_meta_root, log, **build_kwargs)
            if ctx is None:
                return

            # Fail-loud artifact gate for the read-only CI modes (spec §5). A normal
            # sync never reaches this branch and stays fail-soft (rc 0).
            _run_artifact_gate(ctx)
            # Fail-loud gate for an invalid viz.event_source (#1479).
            _run_viz_source_gate(ctx)

            _dispatch(ctx)
            if not getattr(ctx, "read_only", False):
                _run_common_tail(ctx)
        finally:
            # #1475: the report is written from ``finally`` (after every
            # writer/compute stage ran) so the --check drift exit and this
            # write do not race. It must not change the code path's exit
            # semantics on success; a containment or write failure is the one
            # exception and exits 2 (``_write_hash_report``).
            if ctx is not None and getattr(args, "hash_report", None):
                _write_hash_report(args, ctx, pending, log)


def _coverage_facts(ctx, log, pending) -> dict:
    """Producer-side coverage facts of this measuring run (#1475).

    Collected here, after every writer ran, because only now are the log's
    actions and the overlay's captured paths both complete. Fail-soft: a
    resolution problem yields ``{"complete": False}`` so the consumer refuses
    to claim completeness instead of trusting a partial fact set.
    """
    from lib.deactivation import get_active_providers
    from lib.measure_coverage import coverage
    from lib.providers import load_providers_config

    try:
        provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
        active = get_active_providers(ctx.config, provider_config)
        return coverage(
            pending=pending,
            log=log,
            agent_meta_root=ctx.agent_meta_root,
            project_root=ctx.project_root,
            config=ctx.config,
            provider_config=provider_config,
            active_providers=active,
        )
    except Exception as exc:  # noqa: BLE001 - never break the measuring run
        print(
            f"warning: hash-report coverage unavailable ({type(exc).__name__}: {exc})",
            file=sys.stderr,
        )
        return {"complete": False}


def _write_hash_report(args, ctx, pending: dict, log=None) -> None:
    """Write the ``--hash-report`` JSON (the only write of that mode, #1475)."""
    from lib import hash_report

    try:
        target = hash_report.resolve_report_path(
            ctx.project_root, ctx.config, args.hash_report)
    except hash_report.HashReportError as exc:
        print(f"error: {exc.code}: {exc.message}", file=sys.stderr)
        sys.exit(2)
    facts = _coverage_facts(ctx, log, pending) if log is not None else None
    try:
        hash_report.write_report(
            target, hash_report.build_report(ctx.project_root, pending, facts))
    except OSError as exc:
        print(f"error: {hash_report.CHECK_ID_WRITE_FAILED}: {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
