"""CLI command layer for sync.py (issue #481 extraction).

Holds the symbols sync.py dispatches to: the ``--validate`` helpers, the
early-return CLI modes and shared-context builder (:func:`_build_context`),
the mutable dispatch state (:class:`_SyncContext`), the ``_handle_*`` mode
handlers and the common post-dispatch tail. Every symbol is moved verbatim
from scripts/sync.py (byte-identical behavior):

- ``log.*`` call order == stdout/sync.log order,
- ``sys.exit`` paths stay inside the handlers/tail (no return-code
  refactorings),
- the ``_SyncContext`` contract is unchanged: each handler reads the fields
  it needs and writes back ``mode`` (always) and ``config`` (only when it
  reloads the config).

Import direction is ``sync.py -> lib.cli_commands`` and must never be
reversed (guard: ``tests/test_import_acyclicity.py``). Import style mirrors
``lib/sync_pipeline.py`` (absolute ``from lib.x import ...`` at top level,
lazy imports inside function bodies preserved as-is).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from lib.active_set import compute_active_set
from lib.backup import (
    create_backup,
    delete_backup,
    list_backups,
    prune_backups,
    restore_backup,
)
from lib.commands import create_command
from lib.config import (
    build_variables,
    fill_defaults,
    load_config,
    load_effective_config,
    read_git_version,
    read_version,
)
from lib.config_audit import apply_audit, audit_config, format_report
from lib.managed_block import MANAGED_BEGIN, MANAGED_END  # noqa: F401  (re-export)
from lib.context import only_variables
from lib.deactivation import (
    UnknownProviderName,
    activate_providers,
    deactivate_providers,
    get_deactivation_status,
    update_deactivation_config,
)
from lib.dod import resolve_dod
from lib.extensions import create_extension, update_extensions
from lib.harnesses import ensure_write_isolation, resolve_active_harness
from lib.hooks import create_hook
from lib.io import SyncError
from lib.log import SyncLog
from lib.opencode_v2_config import (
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
from lib.plugin_test import run_plugin_test
from lib.plugins import load_plugin_catalog
from lib.providers import load_providers_config, resolve_providers
from lib.roles import build_role_map
from lib.routing_manifest import ROUTING_MODEL_KEY
from lib.rules import create_rule
from lib.schema import update_providers_enum, update_roles_enum
from lib.skill_admin import add_skill
from lib.sync_pipeline import (
    _sync_stage_artifact_locations_resolved,
    _sync_stage_auto_commit_allowlist,
    _sync_stage_claude_base,
    _sync_stage_config_and_presets,
    _sync_stage_config_audit,
    _sync_stage_contexts,
    _sync_stage_drift_and_plugins,
    _sync_stage_external_skills_check,
    _sync_stage_context_checks,
    _sync_stage_generated_file_drift_scan,
    _prune_managed_sync_backups,
    _sync_stage_generated_file_drift_resolve,
    _sync_stage_generated_file_hash_capture,
    _sync_stage_gitignore,
    _sync_stage_knowledge_and_isolation,
    _sync_stage_legacy_cleanup,
    _sync_stage_model_library,
    _sync_stage_per_provider,
    _sync_stage_platform_defaults_snapshot,
    _sync_stage_secret_scan_hook,
    _sync_stage_tmp_sink,
    _track_writer_targets,
)
from lib.variables import _resolve_orch_mode
from lib.viz import cleanup_old_sessions, generate_viz, write_event_source

# ---------------------------------------------------------------------------
# Entrypoint constants (moved from sync.py, #481)
# ---------------------------------------------------------------------------

EXT_SUFFIX = "-ext"
LOGFILE = "sync.log"
EXTERNAL_SKILLS_CONFIG = "config/skills-registry.yaml"

# Config auto-detect order when --config is omitted
_CONFIG_CANDIDATES = [
    ".meta-config/project.yaml",   # standard: Zielprojekt + Meta-Repo self-hosting
    "agent-meta.config.yaml",      # legacy flat-root
    "agent-meta.config.json",      # legacy JSON
]


# ---------------------------------------------------------------------------
# Test-Repository Validation
# ---------------------------------------------------------------------------

def resolve_test_repo_path(config: dict, project_root: Path, log: SyncLog) -> Path | None:
    """Resolve the test repository path with precedence:
    1. AGENT_META_TEST_REPO environment variable
    2. test-repo.path from project.yaml (relative or absolute)
    3. None if not configured

    Returns the resolved absolute path, or None if not available.
    """
    # 1. Environment variable override
    test_cfg = config.get("test-repo")
    test_cfg = test_cfg if isinstance(test_cfg, dict) else {}
    env_var_name = test_cfg.get("env-var", "AGENT_META_TEST_REPO")
    env_path = os.environ.get(env_var_name)
    if env_path:
        resolved = Path(env_path).resolve()
        log.note("test-repo", f"resolved from env var {env_var_name}: {resolved}")
        return resolved

    # 2. Config path (relative or absolute)
    if not test_cfg:
        log.note("test-repo", "not configured in project.yaml")
        return None

    raw_path = test_cfg.get("path")
    if not raw_path:
        log.warning("test-repo.path is not set in project.yaml")
        return None

    path_obj = Path(raw_path)
    if path_obj.is_absolute():
        resolved = path_obj.resolve()
    else:
        # Relative to project_root (workspace)
        resolved = (project_root / path_obj).resolve()

    log.note("test-repo", f"resolved from config: {resolved}")
    return resolved


def _run_consistency_checks(
    agent_meta_root: Path,
    *,
    project_root: Path | None = None,
    config: dict | None = None,
) -> int:
    """Run the full agent-meta consistency-check suite over the sources.

    Reuses the runner in scripts/consistency-check.py (loaded via importlib
    because the filename contains a hyphen). Prints the human-readable report
    and returns the number of ERROR-severity findings (0 = no errors).

    ``agent_meta_root`` is the framework checkout; ``project_root``/``config``
    are the consumer project (identical in a self-hosted checkout, different
    under a submodule). Checks that read project files need both roots — see
    #1406.
    """
    import importlib.util

    runner_path = agent_meta_root / "scripts" / "consistency-check.py"
    if not runner_path.exists():
        print(
            f"[ERROR] consistency runner not found: {runner_path}",
            file=sys.stderr,
        )
        return 1
    spec = importlib.util.spec_from_file_location("_consistency_check_runner",
                                                  runner_path)
    if spec is None or spec.loader is None:
        print(
            f"[ERROR] cannot load consistency runner: {runner_path}",
            file=sys.stderr,
        )
        return 1
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    from lib.consistency.report import Severity, print_report

    findings = module.run_checks(agent_meta_root, changed_only=False,
                                 specific_file=None, include_temp_literals=False,
                                 project_root=project_root, config=config)
    print_report(findings, agent_meta_root, changed_only=False)
    return sum(1 for f in findings if f.severity == Severity.ERROR)


def _admin_tmp_env(root: Path) -> dict | None:
    """Return a tmp-sink-pinned env for the admin-server child, else ``None``.

    The pin comes from :func:`lib.tmp_paths.tmp_env` (IC-18/ADR-12): TMPDIR,
    TEMP and TMP point at the absolute sink while PATH/HOME are inherited.
    ``None`` means "inherit the parent environment" and is returned **only**
    for the three defined states: no project config, a *disabled* sink, or the
    framework ``lib`` not being importable (one warning on stderr). Any other
    failure raises ``TmpSinkError("tmp-sink.pin-unavailable", ...)``; callers
    use :func:`_admin_tmp_env_or_exit` (Exit 2) instead of spawning an
    unpinned child (#1189, IC-5a/IC-5b).
    """
    config_path = Path(root) / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return None
    try:
        from lib.repo_containment import TmpSinkError
        from lib.tmp_paths import resolve_tmp_paths, tmp_env
    except ImportError:
        print(
            "  !  tmp-sink pin unavailable: framework lib not importable; "
            "inheriting environment",
            file=sys.stderr,
        )
        return None
    try:
        paths = resolve_tmp_paths(Path(root), load_config(config_path))
        if not paths.enabled:
            return None
        return tmp_env(paths)
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - load_config may exit
        raise TmpSinkError(
            "tmp-sink.pin-unavailable",
            f"{exc}; repair: python scripts/sync.py --validate",
        ) from exc


def _admin_tmp_env_or_exit(root: Path) -> dict | None:
    """Like :func:`_admin_tmp_env`, but map ``TmpSinkError`` to Exit 2."""
    from lib.repo_containment import TmpSinkError

    try:
        return _admin_tmp_env(root)
    except TmpSinkError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)


def validate_test_repo(test_repo_path: Path, agent_meta_root: Path, config: dict,
                       log: SyncLog, dry_run: bool, *,
                       project_root: Path | None = None) -> bool:
    """Validate by performing a sync into the test repository and checking results.

    ``project_root`` is the REAL project root (the directory owning the
    ``.meta-config/project.yaml`` this *config* was read from). The test
    repository is only the WRITE target: project-rule declarations with
    ``source:``/``path:`` are relative to the real project, so they are
    resolved there and inlined for the test-repo sync (m4). Without a real
    root (direct callers/tests) the test repository stands in for it.

    Returns True if validation passed, False otherwise.
    """
    if not test_repo_path.exists():
        log.warning(
            f"Test repository not found at: {test_repo_path}\n"
            f"  Set AGENT_META_TEST_REPO environment variable or\n"
            f"  configure test-repo.path in .meta-config/project.yaml")
        return False

    if not test_repo_path.is_dir():
        log.warning(f"Path exists but is not a directory: {test_repo_path}")
        return False

    log.note("test-repo", f"validating against: {test_repo_path}")

    # m4: project rules belong to the REAL project. The test repo only
    # receives the writes, so resolve the declarations against the real root
    # once and hand every sync below self-contained `text:` declarations --
    # otherwise a `source:` rule raises FileNotFoundError (the path is not
    # below the test repo). Without a real root the test repo is the best
    # available root. Runs before build_variables, which also resolves rules.
    from lib.rules import inline_project_rule_declarations

    source_project_root = (
        Path(project_root) if project_root is not None else test_repo_path
    )
    try:
        sync_config = inline_project_rule_declarations(config, source_project_root)
    except SyncError as exc:
        log.warning(f"test-repo: project rules could not be resolved: {exc}")
        return False

    # Perform a sync into the test repository
    from lib.agent_sync import sync_agents_for_provider
    from lib.commands import sync_commands_for_provider
    from lib.config import build_variables
    from lib.context import sync_context_for_provider, sync_snippets_for_provider
    from lib.dod import resolve_release_gates
    from lib.hook_plugins import sync_hook_lib, sync_release_gates
    from lib.hooks import sync_hooks
    from lib.isolation import (
        sync_runtime_gate,
        gate_state_present,
        owns_gate_surface,
        reconcile_surface_gate,
        rollback_runtime_gate,
    )
    from lib.providers import (
        effective_runtime_gate_tier,
        load_provider_capabilities,
        load_providers_config,
        provider_runtime_gate_tier,
        resolve_providers,
        runtime_gate_vars,
    )
    from lib.rules import sync_rules, sync_speech_mode
    from lib.runtime_gate import sync_runtime_gate_plugins
    from lib.plugin_export import sync_plugin_export
    from lib.hermes_plugin import sync_hermes_plugin
    from lib.skills import sync_external_skills_for_provider

    # IC-17/IC-18: one ActiveSet for the test-repo sync, shared by every consumer.
    active_set = compute_active_set(sync_config, agent_meta_root, test_repo_path, warn_sink=[])
    test_variables, _pre_warnings = build_variables(
        sync_config, agent_meta_root, test_repo_path, active_set=active_set)
    # Name the test project in the generated context (the comment used to
    # claim an AGENT_META_REPO override; the code only sets PROJECT_NAME).
    test_variables["PROJECT_NAME"] = test_variables.get("PROJECT_NAME", "agent-meta-test")

    provider_config = load_providers_config(agent_meta_root, config)
    providers = resolve_providers(config, provider_config)
    capabilities = load_provider_capabilities(agent_meta_root)

    validation_errors = 0
    errors_before = len(log.errors)
    # N-M2 (3) / AC-B20: run-scoped ownership registry mirroring the production
    # per-provider stage — exactly one owner acts per managed opencode file.
    test_repo_claimed_files: set[str] = set()
    for provider in providers:
        pc = provider_config[provider]
        caps = capabilities.get(provider, {}) if isinstance(capabilities, dict) else {}
        # IC-1428-3: mirror the production seam — the effective surface tier,
        # not the provider-wide flag tier (``capabilities`` is the full registry).
        tier = effective_runtime_gate_tier(
            provider, config, provider_config, capabilities
        )
        log.note("test-repo", f"syncing agents for provider: {provider}")

        # IC-04: mirror the production seam so the test repo renders the same
        # tier bundle as a normal sync.
        test_variables.update(runtime_gate_vars(pc, caps, config, tier=tier))

        pipeline_details_dir = resolve_pipeline_details_dir(pc, provider)
        test_variables["PIPELINE_DETAILS_DIR"] = pipeline_details_dir
        pipelines_for_details = test_variables.get(PIPELINES_EFFECTIVE_KEY)
        if not isinstance(pipelines_for_details, dict):
            pipelines_for_details = apply_overrides(
                load_quality_pipelines(str(agent_meta_root)), config.get("quality-pipelines", {}),
                reflection_pairs=_safe_load_reflection_pairs(agent_meta_root, config=config),
            )
        selection_files = {}
        routing_model = test_variables.get(ROUTING_MODEL_KEY)
        if routing_model is not None:
            from lib.routing_complexity import render_rating
            from lib.routing_selection import _DEFAULT_REVIEWS_DIR, render_selections

            selection_files["_selections.md"] = render_selections(
                routing_model, pipelines_for_details,
                reviews_dir=test_variables.get("ARTIFACT_REVIEWS_DIR", _DEFAULT_REVIEWS_DIR))
            selection_files["_rating.md"] = render_rating(routing_model)
        if pipelines_for_details or PIPELINES_EFFECTIVE_KEY in test_variables:
            sync_pipeline_detail_files(
                pipelines_for_details, provider, test_repo_path / pipeline_details_dir,
                test_repo_path, resolve_dod(config, agent_meta_root), log, dry_run,
                extra_files=selection_files,
            )

        sync_agents_for_provider(agent_meta_root, test_repo_path, sync_config, test_variables,
                                 log, dry_run, provider, provider_config,
                                 active_set=active_set)
        sync_context_for_provider(agent_meta_root, test_repo_path, sync_config, test_variables,
                                  log, dry_run, provider, provider_config,
                                  active_set=active_set)
        if pc["has_rules"]:
            # n4: the return value is the provider-rule ownership error count
            # (#1349 AC-20) -- a skipped declared rule must fail validation.
            validation_errors += sync_rules(
                agent_meta_root, test_repo_path, sync_config, log, dry_run,
                variables=test_variables, rules_dir=pc.get("rules_dir"),
                provider=provider, provider_config=provider_config,
                active_set=active_set)
        sync_speech_mode(agent_meta_root, test_repo_path, config, log, dry_run,
                         rules_dir=pc.get("rules_dir"), provider_config=pc)
        if pc["has_hooks"]:
            sync_hooks(agent_meta_root, test_repo_path, config, log, dry_run,
                       provider=provider, provider_config=provider_config)
            sync_hook_lib(agent_meta_root, test_repo_path, config, log, dry_run,
                          provider=provider, provider_config=provider_config)
            sync_release_gates(agent_meta_root, test_repo_path, config, log, dry_run,
                                provider=provider, provider_config=provider_config,
                                release_gates_resolved=resolve_release_gates(config, agent_meta_root))
        # IC-13: mirror the production per-provider dispatch in the test-repo
        # path so a --test-generated repo matches a normal sync. The plugin
        # writer is capability-gated (has_plugins); the A2 writer keys off the
        # IC-03 resolver — never a provider literal.
        if pc.get("has_plugins", False):
            sync_runtime_gate_plugins(
                agent_meta_root, test_repo_path, config, log, dry_run,
                provider, provider_config, active_set=active_set,
            )
        if provider_runtime_gate_tier(pc, caps) == "permission":
            sync_runtime_gate(
                test_repo_path, config, provider, provider_config,
                agent_meta_root, log, dry_run,
                active_set=active_set,
            )
        elif (
            owns_gate_surface(provider_config, provider)
            and not v2_active(provider_config, provider)
            and gate_state_present(test_repo_path)
        ):
            # #1020 (a): same decoupled rollback as the production stage — the
            # test repo must match a normal sync after a tier change away from
            # ``permission`` (v2 documents roll back via the surface reconcile).
            rollback_runtime_gate(
                test_repo_path, provider, provider_config, log, dry_run,
                config=config,
            )
        # C1.2 / AC-C3/C4/C14/C15/B7/B21/B22: same tier-independent surface
        # reconcile as the production per-provider stage (mirrored so a
        # --test-generated repo matches), before the managed-key merge.
        # G7/AC-22: the topology is resolved once here and passed through — the
        # reconcile never resolves it itself.
        from lib.topology import resolve_topology, topology_explicit

        _orch_config = config.get("orchestrator", {})
        _orch_config = _orch_config if isinstance(_orch_config, dict) else {}
        _overrides = _orch_config.get("provider-overrides")
        _provider_override = (
            _overrides.get(provider) if isinstance(_overrides, dict) else None
        )
        topology = resolve_topology(
            config,
            provider,
            provider_config=provider_config,
            capabilities=caps,
            mode=_resolve_orch_mode(
                _orch_config,
                _provider_override if isinstance(_provider_override, dict) else None,
            ),
            active_set=active_set,
        )
        if not topology_explicit(config, provider) and active_set is None:
            # Mirrors the production stage and the Spec-A writer: no active-set
            # information ⇒ keep the historic emission (AC-6 byte identity).
            topology = None
        reconcile_surface_gate(
            test_repo_path, config, provider, provider_config,
            agent_meta_root, log, dry_run,
            active_set=active_set, topology=topology,
        )
        # B.7 / AC-B13/B18/B20: same tier-independent call as the production
        # per-provider stage (mirrored so a --test-generated repo matches).
        sync_opencode_v2_managed_keys(
            test_repo_path, config, provider, provider_config,
            agent_meta_root, log, dry_run,
            claimed_files=test_repo_claimed_files,
        )
        # D2 / AC-D7: same dedicated ``cli_file`` writer as the production
        # per-provider stage (mirrored so a --test-generated repo matches).
        sync_opencode_cli_file(
            test_repo_path, config, provider, provider_config,
            log, dry_run,
        )
        if pc.get("has_commands", False):
            sync_commands_for_provider(agent_meta_root, test_repo_path, config, log,
                                       dry_run, provider, provider_config=provider_config,
                                       variables=test_variables, active_set=active_set)
        sync_snippets_for_provider(agent_meta_root, test_repo_path, config, log, dry_run,
                                   provider, provider_config)
        sync_external_skills_for_provider(agent_meta_root, test_repo_path, config, test_variables,
                                          log, dry_run, provider, provider_config,
                                          active_set=active_set)
        # Issue #1535: same capability-gated plugin export as the production
        # stage, in the same order -- after every skills_dir writer of this
        # provider (default off -> no output change).
        sync_plugin_export(
            test_repo_path, config, pc, caps, log, dry_run,
            agent_meta_root=agent_meta_root,
        )
        # #800: same capability-gated Hermes plugin writer as the production
        # stage (master flag off -> no output change), mirrored here so a
        # --test-generated repo matches the production run.
        sync_hermes_plugin(
            test_repo_path, config, pc, caps, log, dry_run,
            agent_meta_root=agent_meta_root, active_set=active_set,
            provider=provider,
        )

    # Errors recorded by THIS run (SR-A-24). The test repo's sync.log is a
    # leftover of an earlier run: reading it made a fixed problem fail
    # validation and, worse, a fresh error pass because nothing wrote it yet.
    run_errors = log.errors[errors_before:]
    if run_errors:
        log.warning(f"test-repo: {len(run_errors)} error(s) during this validation run:")
        for line in run_errors:
            log.warning(f"test-repo:   {line.strip()}")
        validation_errors += len(run_errors)
    else:
        log.note("test-repo", "no errors recorded during this validation run")

    return validation_errors == 0


class _SyncContext:
    """Mutable state shared across the CLI dispatch chain.

    Built once by :func:`_build_context` after the config is loaded. Each mode
    handler reads the fields it needs and writes back the two fields the common
    tail depends on: ``mode`` (always) and ``config`` (only handlers that reload
    it). Threading state through one object -- instead of a long local-variable
    tail -- is what makes the individual handlers independently unit-testable.

    ``harness`` is the optional active HarnessConfig (issue #547, None when no
    harness is active) — read-only for handlers that need extra write-isolation
    checks (e.g. the --validate test repo).
    """

    def __init__(self, *, args, log, agent_meta_root: Path, project_root: Path,
                 config: dict, config_path: Path, variables: dict,
                 platforms: list, source_version: str, viz_cfg: dict,
                 harness=None) -> None:
        self.args = args
        self.log = log
        self.agent_meta_root = agent_meta_root
        self.project_root = project_root
        self.config = config
        self.config_path = config_path
        self.variables = variables
        self.platforms = platforms
        self.source_version = source_version
        self.viz_cfg = viz_cfg
        self.harness = harness
        self.mode: str | None = None
        # IC-17: computed once per sync by _build_context; no consumer reads
        # it yet (consumer migration is IC-18, later phase).
        self.active_set = None
        # #1349 AC-20: summed provider-rule ownership errors from stage 6; the
        # common tail turns a non-zero value into exit code 1.
        self.provider_rule_errors = 0
        # #958 IC-2/IC-11: project-role collisions the central source gate
        # recorded as log.error("project-role", ...). The common tail fails the
        # normal sync on a non-zero value -- --check already exits via
        # log.errors, and other [ERROR] lines stay report-only (#1155, D6).
        self.project_role_errors = 0
        # Report-only modes (e.g. --audit-config) set this so main() skips the
        # common tail, which writes env.* scripts and sync.log (issue #738).
        self.read_only = False



def _run_test_plugin(agent_meta_root: Path, project_root: Path, plugin_id: str) -> int:
    """Run the health check for one plugin from the catalog. Returns an exit code."""
    from lib.io import _load_yaml_or_json
    try:
        catalog = load_plugin_catalog(agent_meta_root=agent_meta_root, project_root=project_root)
        plugin_def = catalog.get(plugin_id)
        if not plugin_def:
            print(f"  !  '{plugin_id}' not in catalog ({', '.join(sorted(catalog)) or 'empty'})")
            return 1
        secrets, _ = _load_yaml_or_json(project_root / ".meta-config" / "secrets.local.yaml")
    except SyncError as exc:
        print(f"  FAIL  {plugin_id}: {exc}")
        return 1
    res = run_plugin_test(plugin_id, plugin_def, secrets=secrets or {})
    print(f"  {res['status']}  {plugin_id}: {res['message']} ({res['latency_ms']}ms)")
    return 0 if res["status"] == "PASS" else 1


_HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def _iter_added_lines(diff_text: str):
    """Yield ``(path, new_lineno, line)`` for every added line in a diff.

    Parses ``git diff -U0`` output. ``new_lineno`` is the 1-based line number
    in the new file and is reseeded from every ``@@ ... +c ... @@`` hunk header
    (issue #831: the counter previously leaked across hunks, so findings in the
    2nd+ hunk were reported with a stale line number).
    """
    current_path: str | None = None
    new_lineno = 0
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            current_path = None
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target in ("", "/dev/null"):
                current_path = None
            else:
                current_path = target.removeprefix("b/")
            continue
        if raw.startswith("@@"):
            match = _HUNK_HEADER_RE.match(raw)
            if match:
                new_lineno = int(match.group(1))
            else:
                # Never attribute added lines to line 0: an unparsable header
                # means the hunk cannot be located, so report it and skip it.
                print(
                    f"  !  secret-scan: unparsable hunk header {raw!r} — skipping hunk",
                    file=sys.stderr,
                )
                new_lineno = None
            continue
        if raw.startswith("+") and current_path is not None:
            if new_lineno is None:
                continue
            yield current_path, new_lineno, raw[1:]
            new_lineno += 1


def _scan_repo_root() -> Path | None:
    """Repository root of the current working directory, else ``None``."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    raw = result.stdout.strip()
    if result.returncode != 0 or not raw:
        return None
    return Path(raw)


def handle_scan_staged() -> int:
    """issue #694: scan the ADDED lines of the staged diff for secrets.

    issue #831: scanning the whole index blob flagged pre-existing lines that
    a commit merely carried along. Only lines introduced by the staged diff
    (``+`` lines) can block a commit. Returns 0 if clean, 1 if any finding --
    printed to stdout as ``path:line: finding``.

    ``security.secret-scan-allow`` (SPEC-secret-scan-allowlist) may suppress a
    hit: a matching ``paths`` glob, a path-bound ``patterns`` regex or an inline
    pragma. A pragma only acts inside a path that a ``paths`` glob already
    covers (F-01: it can never widen the declared scope) and the file pragma is
    read from the staged blob (F-02: a working-tree-only pragma suppresses
    nothing). Suppressed hits never block and are reported as one INFO counter
    line (counts and rule kinds only, never values). An invalid allowlist block
    suppresses nothing (fail-closed).

    Non-UTF8/binary diff output is decoded with ``errors="replace"`` so a
    non-UTF8 text file can never crash the scan (fail-open, issue #831).
    """
    from .secret_scan_allow import (
        file_pragma_allows,
        line_pragma_allows,
        load_allow_config,
        normalize_allow_config,
        path_allowed,
        pragmas_in_scope,
        value_allowed,
    )
    from .secrets import find_secret_matches

    try:
        result = subprocess.run(
            ["git", "diff", "--cached", "-U0", "--no-color", "--no-ext-diff",
             "--diff-filter=ACMR"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"Secret scan skipped -- not a git repository or git unavailable ({exc}).")
        return 0

    project_root = _scan_repo_root()
    rules = normalize_allow_config(load_allow_config(project_root))
    suppressed = {"path": 0, "pattern": 0, "pragma": 0}
    file_pragmas: dict[str, bool] = {}

    def _file_allows(rel_path: str) -> bool:
        if rel_path not in file_pragmas:
            file_pragmas[rel_path] = file_pragma_allows(project_root, rel_path)
        return file_pragmas[rel_path]

    any_findings = False
    for rel_path, new_lineno, added in _iter_added_lines(result.stdout):
        matches = find_secret_matches(added)
        if not matches:
            continue
        # F-01: pragmas are self-service text, so they only act inside the
        # declared scope -- never as an undeclared global exemption.
        pragma_scope = pragmas_in_scope(rel_path, rules)
        blocking_labels: list[str] = []
        for match in matches:
            # Suppression order (first hit wins, for counting only):
            # file-pragma -> line-pragma -> path -> pattern. The pragma forms
            # are checked first so a declared-path hit that is additionally
            # documented by a pragma is counted as a pragma, not as a path.
            reason = None
            if pragma_scope and _file_allows(rel_path):
                reason = "pragma"
            elif pragma_scope and line_pragma_allows(added, match.end):
                reason = "pragma"
            elif path_allowed(rel_path, rules):
                reason = "path"
            elif value_allowed(rel_path, match.value, rules):
                reason = "pattern"
            if reason is None:
                blocking_labels.append(match.label)
            else:
                suppressed[reason] += 1
        if blocking_labels:
            any_findings = True
            labels = ", ".join(dict.fromkeys(blocking_labels))
            print(f"{rel_path}:{new_lineno}: {labels}")

    if sum(suppressed.values()):
        print(
            f"secret-scan: {sum(suppressed.values())} finding(s) suppressed by "
            f"security.secret-scan-allow (path={suppressed['path']}, "
            f"pattern={suppressed['pattern']}, pragma={suppressed['pragma']})"
        )

    if any_findings:
        print("Secret scan FAILED -- see findings above. Do not commit.")
        print("Hint: to allow a false positive, add a scoped exception under "
              "security.secret-scan-allow in .meta-config/project.yaml "
              "(requires user approval).")
        return 1
    print("Secret scan passed -- no findings in staged files.")
    return 0


def _project_root_of(config_path: Path) -> Path:
    """Return the project root of a resolved config path."""
    # .meta-config/project.yaml → project root is two levels up
    if config_path.parent.name == ".meta-config":
        return config_path.parent.parent
    return config_path.parent


def _is_submodule_checkout(root: Path) -> bool:
    """True when *root* is a git submodule (``.git`` file into ``modules/``)."""
    try:
        return "/modules/" in (root / ".git").read_text(encoding="utf-8")
    except OSError:  # directory (plain clone), missing, unreadable
        return False


def _update_models(args, agent_meta_root: Path, log: SyncLog) -> None:
    """Handle ``--update-models`` (optionally ``--adopt-upstream``).

    The master refreshes the framework registry; a consumer only ever writes
    its own library below ``.meta-config/``. Exits 1 without writing when the
    project cannot be determined or the target would hit the framework.
    """
    from lib.model_discovery import discover_models
    from lib.model_library import (
        adopt_upstream,
        is_master,
        library_source,
        resolve_library_target,
        seed_local_library,
        tier_models_missing,
    )

    cwd = Path.cwd()
    config_name = args.config or next(
        (name for name in _CONFIG_CANDIDATES if (cwd / name).exists()), None)
    if config_name:
        config_path = Path(config_name).resolve()
        project_root = _project_root_of(config_path)
    elif cwd.resolve() == agent_meta_root.resolve():
        config_path, project_root = None, agent_meta_root
    else:
        print("  !  --update-models: no project config found; run it from the "
              "project root or pass --config", file=sys.stderr)
        sys.exit(1)

    as_json = getattr(args, "json", False)
    try:
        _resolve_and_guard_harness(args, agent_meta_root, project_root, log)
        config = load_effective_config(
            config_path, local=not getattr(args, "no_local_config", False), log=log,
        ) if config_path else {}
        master = is_master(agent_meta_root, project_root)
        if master and _is_submodule_checkout(agent_meta_root):
            raise SyncError(
                "this framework checkout is a submodule and is never written; "
                "run --update-models from the consumer project root")
        target, _ = resolve_library_target(agent_meta_root, project_root)
        if args.adopt_upstream:
            if master or library_source(config) == "global":
                raise SyncError(
                    "--adopt-upstream needs a consumer project with "
                    "model-library.source: local (a global library follows "
                    "the framework already)")
            for path in adopt_upstream(agent_meta_root, project_root):
                if not as_json:
                    print(f"  imported: {path}")
            models = json.loads(target.read_text(encoding="utf-8"))["models"]
        else:
            if not as_json:
                print("  i  Updating model registry...")
            if not master and library_source(config) == "local":
                # The local blacklist must exist before it can filter the fetch.
                seed_local_library(agent_meta_root, project_root)
            models = discover_models(
                str(agent_meta_root), project_root=project_root,
                project_config=config)["models"]
    except SyncError as exc:
        print(f"  !  --update-models failed: {exc}", file=sys.stderr)
        sys.exit(1)

    # Informational only (Q1): tier files are never rewritten by discovery.
    missing = tier_models_missing(agent_meta_root, models, None if master else config)
    if as_json:
        print(json.dumps({
            "registry": str(target), "models": len(models),
            "tier-models-not-in-registry": missing,
        }, indent=2))
        return
    print(f"  OK  {target}: {len(models)} model(s)")
    if missing:
        print("  !  tier-models-not-in-registry (tier files are not changed):")
        for row in missing:
            print(f"     {row['provider']}: {row['model']} ({', '.join(row['used-by'])})")


def _build_context(args, agent_meta_root: Path, log: "SyncLog", *,
                   allow_setup: bool = True):
    """Run the pre-config CLI modes and build the shared sync context.

    Returns ``None`` when an early-return mode handled the invocation (the
    caller should then simply return), otherwise a populated
    :class:`_SyncContext`. Preserves the original linear order of the
    early-return modes, --setup fall-through and config auto-detection.

    ``allow_setup=False`` (used by the read-only status CLI modes) skips the
    interactive setup wizard when no config can be resolved and returns a
    minimal context instead (no prompts, no writes, no TTY dependency).
    """
    if args.clear_cache:
        from lib.cache import CACHE_FILE, invalidate
        invalidate(CACHE_FILE)
        print("Outcome cache cleared.")
        return None

    if args.test_plugin:
        sys.exit(_run_test_plugin(agent_meta_root, Path.cwd(), args.test_plugin))

    if args.update_models:
        _update_models(args, agent_meta_root, log)
        return None

    if args.render_standalone:
        from lib.standalone import write_standalone_files

        result = write_standalone_files(agent_meta_root, dry_run=args.dry_run)
        if args.check:
            drift = result["written"] + result["removed"]
            if drift:
                print("STANDALONE DRIFT — the following files are out of date:")
                for path in drift:
                    print(f"  {path}")
                sys.exit(1)
            print(f"  OK  standalone/ is up to date ({len(result['unchanged'])} file(s))")
            return None
        verb = "would write" if args.dry_run else "wrote"
        remove_verb = "would remove" if args.dry_run else "removed"
        for path in result["written"]:
            print(f"  {verb}: {path}")
        for path in result["removed"]:
            print(f"  {remove_verb}: {path}")
        for path in result["unchanged"]:
            print(f"  unchanged: {path}")
        print(f"\nSUMMARY\n-------\n{len(result['written'])} written  |  "
              f"{len(result['removed'])} removed  |  "
              f"{len(result['unchanged'])} unchanged  |  {len(result['roles'])} role(s)")
        return None

    if args.admin_only:
        admin_script = agent_meta_root / "scripts" / "admin-server.py"
        if not admin_script.exists():
            print(f"  !  admin-server.py not found at {admin_script}", file=sys.stderr)
            sys.exit(1)
        print(f"  i  Starting Admin UI server (admin-only mode) on port {args.admin_port}…")
        try:
            completed = subprocess.run(
                [sys.executable, str(admin_script),
                 "--port", str(args.admin_port),
                 "--root", str(agent_meta_root)],
                check=False,
                env=_admin_tmp_env_or_exit(agent_meta_root),
            )
        except OSError as exc:
            print(f"  !  Admin UI server could not be started: {exc}", file=sys.stderr)
            sys.exit(1)
        if completed.returncode != 0:
            print(
                f"  !  Admin UI server exited with code {completed.returncode}",
                file=sys.stderr,
            )
        return None

    if args.dry_run:
        print("DRY-RUN — no files will be written\n")

    # Regenerate derived schema fields (roles enum) from role-defaults.yaml.
    # Runs early so even short-circuit modes (--create-rule, --validate, …)
    # pick up the latest enum. Honors --dry-run.
    if agent_meta_root.resolve() == Path.cwd().resolve():
        schema_dry_run = args.dry_run or not allow_setup
        update_roles_enum(agent_meta_root, log, dry_run=schema_dry_run)
        update_providers_enum(agent_meta_root, log, dry_run=schema_dry_run)
    else:
        log.skip("schema", "skipped enum update (running as submodule)")

    if args.add_skill:
        mode = "add-skill"
        for required, flag in [(args.skill_name, "--skill-name"),
                               (args.source, "--source"),
                               (args.role, "--role")]:
            if not required:
                print(f"  !  --add-skill requires {flag}", file=sys.stderr)
                sys.exit(1)
        try:
            add_skill(agent_meta_root, args.add_skill, args.skill_name,
                      args.source, args.role, args.entry, log, args.dry_run)
        except SyncError as exc:
            print(f"  !  --add-skill failed: {exc}", file=sys.stderr)
            sys.exit(1)
        log.write(agent_meta_root / LOGFILE, EXTERNAL_SKILLS_CONFIG,
                  read_version(agent_meta_root), mode, [], args.dry_run)
        return None

    if args.setup:
        from lib.setup import run_setup_wizard
        cwd = Path.cwd()
        target_config = Path(args.config).resolve() if args.config else (
            cwd / ".meta-config" / "project.yaml"
        )
        run_setup_wizard(agent_meta_root, cwd, target_config, args.dry_run)
        if not args.dry_run:
            # Run --init sync with the freshly created config
            args.config = str(target_config)
            args.init = True
            print("\n  Starte --init Sync mit der neuen Konfiguration...\n")
        else:
            return None

    # All other modes require --config (or auto-detect)
    if not args.config:
        cwd = Path.cwd()
        for candidate in _CONFIG_CANDIDATES:
            if (cwd / candidate).exists():
                args.config = candidate
                print(f"  i  auto-detected config: {candidate}")
                break
        if not args.config:
            if not allow_setup:
                # Read-only status modes: never start the interactive wizard
                # (no prompts, no writes, no TTY dependency). Return the
                # documented minimal context; the handler resolves defaults.
                minimal_project_root = Path.cwd()
                harness = _resolve_and_guard_harness(
                    args, agent_meta_root, minimal_project_root, log)
                return _SyncContext(
                    args=args, log=log, agent_meta_root=agent_meta_root,
                    project_root=minimal_project_root, config={},
                    config_path=minimal_project_root / ".meta-config" / "project.yaml",
                    variables={}, platforms=[],
                    source_version=read_version(agent_meta_root),
                    viz_cfg={}, harness=harness,
                )
            print("  i  Keine Konfiguration gefunden. Starte Setup-Wizard...\n")
            from lib.setup import run_setup_wizard
            target_config = cwd / ".meta-config" / "project.yaml"
            run_setup_wizard(agent_meta_root, cwd, target_config, args.dry_run)
            if not args.dry_run:
                args.config = str(target_config)
                args.init = True
            else:
                return None

    config_path = Path(args.config).resolve()
    project_root = _project_root_of(config_path)

    # Harness write-isolation guard (issue #547): when a harness is active
    # (--harness flag or AGENT_META_HARNESS env), sync may only write inside
    # that harness's declared checkout-root. project_root is the single
    # choke point every sync write flows through, so guarding it here covers
    # all write-capable modes. No-op (and 100% backwards compatible) when no
    # harness is active.
    harness = _resolve_and_guard_harness(args, agent_meta_root, project_root, log)

    try:
        config = load_effective_config(
            config_path, local=not getattr(args, "no_local_config", False), log=log)
    except SyncError as exc:
        # Load-time config validation (e.g. max-parallel-agents.invalid) raises
        # a catchable SyncError instead of a deep library SystemExit; surface
        # the same ERROR line + rc 1 at the CLI boundary (PR #1774 cluster D).
        print(f"ERROR: {config_path}: {exc}", file=sys.stderr)
        sys.exit(1)
    # IC-17: single ActiveSet per sync, shared with the variable builder (IC-18
    # no. 18) and every other consumer via ctx.active_set. Unknown-role /
    # gate-dropped diagnostics go to the sync log below.
    active_warnings: list = []
    active_set = compute_active_set(
        config, agent_meta_root, project_root, warn_sink=active_warnings)
    try:
        variables, pre_warnings = build_variables(
            config, agent_meta_root, project_root, active_set=active_set)
    except SyncError as exc:
        # Fail-loud config errors (e.g. AC-11 pipeline notation) surface as a
        # clean rc 1 for --validate/--check/sync instead of an uncaught traceback.
        print(f"  !  {exc}", file=sys.stderr)
        sys.exit(1)
    platforms = config.get("platforms", [])
    # The checkout's VERSION is the single source of truth for the deployed
    # version (issue #1390): it is what the generated artifacts carry and what
    # sync_version_bookkeeping() compares the optional pin against. Reading the
    # pin here would make one sync run warn "the checkout is authoritative"
    # while recording the pin as the source in sync.log and every backup
    # manifest.
    source_version = read_version(agent_meta_root)

    # Merge CLI viz-mode into config
    if args.viz_mode is not None:
        if "viz" not in config:
            config["viz"] = {}
        config["viz"]["mode"] = args.viz_mode
    viz_cfg = config.get("viz", {})

    # Warn if actual git tag of agent-meta submodule doesn't match configured version
    read_git_version(agent_meta_root)

    # Resolver diagnostics that the generators used to emit themselves (missing
    # template / template without role-defaults entry) now come from the single
    # ActiveSet computation above; keep them in the pre-warnings.
    for w in active_warnings:
        if not w.startswith("active-set.") and w not in pre_warnings:
            pre_warnings.append(w)

    for w in pre_warnings:
        log.warn(w)
    routing_model = variables[ROUTING_MODEL_KEY]
    for n in routing_model.notes:
        log.note("routing", n)
    overridden = sorted(key for key, source in routing_model.sources.items() if source == "override")
    if overridden:
        log.note("routing-overrides", f"in effect: {', '.join(overridden)}")

    ctx = _SyncContext(
        args=args, log=log, agent_meta_root=agent_meta_root,
        project_root=project_root, config=config, config_path=config_path,
        variables=variables, platforms=platforms,
        source_version=source_version, viz_cfg=viz_cfg,
        harness=harness,
    )
    ctx.active_set = active_set
    # Only active-set.* diagnostics are logged here: the resolver's other
    # warnings (missing templates) are already reported by existing paths.
    for w in active_warnings:
        if w.startswith("active-set."):
            log.warn(w)
    return ctx


def _resolve_and_guard_harness(args, agent_meta_root: Path, project_root: Path,
                               log: "SyncLog"):
    """Resolve the active harness and enforce its write isolation (issue #547).

    Activation: ``--harness`` CLI flag overrides the ``AGENT_META_HARNESS``
    environment variable (there is deliberately no project.yaml key — the
    config travels with the repo across checkouts, so a project-scoped
    activation would activate the same harness everywhere and defeat the
    isolation). Returns None when no harness is active; exits with a clean
    error message when an activated harness is unknown/invalid or when
    project_root lies outside its declared checkout-root (fail-closed).
    """
    try:
        harness = resolve_active_harness(
            agent_meta_root, cli_value=getattr(args, "harness", None)
        )
        if harness is not None:
            ensure_write_isolation(harness, project_root, log)
    except SyncError as exc:
        print(f"  !  {exc}", file=sys.stderr)
        sys.exit(1)
    if harness is None:
        return None
    log.note("harness", f"active: {harness.summary()}")
    if harness.branch:
        log.note("harness", f"branch convention: {harness.branch}")
    return harness


# ---------------------------------------------------------------------------
# Mode handlers (#481 move from sync.py)
# ---------------------------------------------------------------------------

def _handle_fill_defaults(ctx: _SyncContext) -> None:
    """Handle --fill-defaults."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    config_path = ctx.config_path

    mode = "fill-defaults"
    fill_defaults(config_path, agent_meta_root, log, args.dry_run)

    ctx.mode = mode


def _handle_audit_config(ctx: _SyncContext) -> None:
    """Handle --audit-config (with optional --apply)."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    config = ctx.config
    config_path = ctx.config_path

    mode = "audit-config"
    # --audit-config is documented as report-only: it must not write env.*
    # scripts or sync.log via the common tail, even with --apply (the apply
    # path only comments out deprecated role lines) (issue #738).
    ctx.read_only = True
    report = audit_config(agent_meta_root, config_path)
    print(format_report(report))
    # Issue #1141: unknown top-level keys are WARN-ONLY and surface on the
    # shared audit path too. print_report returns 0 for warning-only findings;
    # the return value is deliberately ignored so --audit-config stays rc 0.
    from lib.consistency.config_unknown_keys import check_unknown_config_keys
    from lib.consistency.report import print_report as _print_unknown_key_report
    _unknown_key_findings = check_unknown_config_keys(agent_meta_root, config_path)
    if _unknown_key_findings:
        _print_unknown_key_report(_unknown_key_findings, ctx.project_root, changed_only=False)
    # Issue #783 (IC-6): merge-policy.* consistency findings on the audit path.
    from lib.consistency.merge_policy import check_merge_policy
    from lib.consistency.report import print_report as _print_merge_policy_report
    _merge_policy_findings = check_merge_policy(agent_meta_root, config_path)
    if _merge_policy_findings:
        _print_merge_policy_report(_merge_policy_findings, ctx.project_root, changed_only=False)
    if args.apply:
        if args.dry_run:
            log.note("audit-config",
                     f"--apply skipped (dry-run): would disable "
                     f"{len(report.deprecated_roles)} deprecated role(s)")
        else:
            changed = apply_audit(report, config_path)
            if changed:
                log.note("audit-config",
                         f"commented out {changed} deprecated role line(s) in "
                         f"{config_path}")
            else:
                log.note("audit-config",
                         "no changes applied (nothing to disable)")

    ctx.config = config
    ctx.mode = mode


def _label_transport():
    """Production transport for ``--labels`` (tests monkeypatch this factory)."""
    from lib.issue_adapters import UrllibTransport

    return UrllibTransport()


def _label_repo_key(identity) -> str:
    """Manifest key of one repository: ``<owner>/<repo>`` (IC-8)."""
    return f"{identity.owner}/{identity.repo}"


class _LabelTrackerView:
    """Duck-typed tracker over the already-fetched ``list`` payload.

    Implements only the protocol ``check_issue_labels`` reads (``labels()`` and
    an optional ``source``) — no transport, no extra request (issue #1188, T24).
    """

    def __init__(self, labels, source: str = ""):
        self._labels = [dict(entry) for entry in (labels or [])
                        if isinstance(entry, dict)]
        self.source = source

    def labels(self) -> list:
        return self._labels


def _print_label_findings(findings) -> None:
    """Print consistency findings as diagnostic output (exit codes untouched)."""
    if not findings:
        return
    print("issue-label consistency:", file=sys.stderr)
    for finding in findings:
        print(str(finding), file=sys.stderr)


def _display_path(path: Path, project_root: Path) -> str:
    """Project-relative POSIX path for the result table (K-16)."""
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return path.as_posix()


def _render_diff_lines(diff) -> list:
    """One ``<op> <label>`` line per diff entry, plus its ``info:`` notes.

    A global info entry (empty name, e.g. ``prune-needs-manifest``) has no label
    to name: it is rendered as its ``info:`` line only, never as a trailing-space
    ``no-op `` row.
    """
    lines = []
    for entry in diff:
        if entry.name:
            lines.append(f"{entry.op} {entry.name}")
        for info in entry.info or ():
            lines.append(f"info: {info}")
    return lines


def _diff_summary(diff) -> str:
    """Deterministic summary row of a dry-run diff."""
    counts = {"create": 0, "update": 0, "delete": 0, "no-op": 0}
    for entry in diff:
        counts[entry.op] = counts.get(entry.op, 0) + 1
    parts = [
        f"{counts['create']} create",
        f"{counts['update']} update",
        f"{counts['no-op']} no-op",
    ]
    if counts["delete"]:
        parts.append(f"{counts['delete']} delete")
    return "summary: " + ", ".join(parts)


def _handle_labels(ctx: _SyncContext) -> None:
    """Handle ``--labels [--apply|--check] [--explain]`` (issue #1188, T21, IC-4).

    Resolves first (no transport, no token, no network):

    * ``issue-conventions.enabled`` false -> one note line, exit 0 (K-4);
    * every ``IssueConfigError`` of the resolve phase -> stderr, exit 2, no call.

    Then the diff against the tracker's ``list``: dry-run prints ``create`` /
    ``update`` / ``no-op`` rows (exit 0, ``--check`` exits 1 on actionable drift),
    ``--apply`` executes the diff, prints ``render_apply_table`` and writes
    ``.meta-config/issue-labels-state.json`` whose path is the last table row
    (exit 1 on a partial failure or abort). Nothing here invokes ``git`` or
    commits (D13/K-16); ``--check`` never emits a ``delete`` (prune=False).
    """
    args = ctx.args
    apply = bool(getattr(args, "apply", False))
    check = bool(getattr(args, "check", False))
    explain = bool(getattr(args, "explain", False))

    # Report-only by construction: main() then skips env.* scripts and sync.log.
    ctx.read_only = True
    ctx.mode = "labels"

    if apply and check:
        print(
            "error: --labels --apply and --labels --check are mutually exclusive",
            file=sys.stderr,
        )
        sys.exit(2)

    from lib.issue_adapters import (
        TrackerRequestError,
        TransportError,
        active_prefixes,
        apply_labels,
        build_desired_labels,
        inactive_prefixes,
        iter_pages,
        label_diff,
        load_issue_adapters,
        load_state,
        render_apply_table,
        resolve_id_map,
        resolve_repository,
        save_state,
        select_adapter,
    )
    from lib.consistency.issue_labels import check_issue_labels
    from lib.issue_conventions import (
        IssueConfigError,
        render_explain,
        resolve_issue_conventions,
    )

    config = ctx.config or {}
    section = config.get("issue-conventions")
    section = section if isinstance(section, dict) else {}

    try:
        resolved = resolve_issue_conventions(config, ctx.agent_meta_root)
    except IssueConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
    if not resolved.enabled:
        print("issue-conventions disabled: nothing to do")
        sys.exit(0)

    try:
        adapters = load_issue_adapters(ctx.agent_meta_root, config)
        adapter = select_adapter(
            adapters, str(section.get("adapter") or "inherit"), config)
        identity = resolve_repository(config, resolved)
    except IssueConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)

    if explain:
        for line in render_explain(resolved):
            print(line)
        if not (check or apply):
            sys.exit(0)

    transport = _label_transport()
    desired = build_desired_labels(resolved)
    try:
        actual = iter_pages(
            adapter, identity, transport, project_root=ctx.project_root)
    except (TrackerRequestError, TransportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)

    # T24: the six-rule consistency check on the already-fetched payload — the
    # three online rules read ``actual`` (no extra request); findings are
    # informational output and never change the exit code.
    _print_label_findings(check_issue_labels(
        ctx.project_root,
        config,
        tracker=_LabelTrackerView(actual, source=str(adapter.id)),
    ))

    repo_key = _label_repo_key(identity)
    state = load_state(ctx.project_root)
    manifest = state.labels_for(adapter.id, repo_key)
    # ``sync`` nests under ``issue-conventions`` (schema: issue-conventions.sync);
    # a top-level ``sync`` key is not part of the schema.
    sync_cfg = section.get("sync")
    sync_cfg = sync_cfg if isinstance(sync_cfg, dict) else {}
    # --check is read-only: no delete is ever projected or performed (IC-5).
    prune = bool(apply and sync_cfg.get("prune"))
    diff = label_diff(
        desired,
        actual,
        resolved.projection,
        prune=prune,
        manifest=manifest,
        prune_allow=tuple(sync_cfg.get("prune-allow") or ()),
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
    )

    if not apply:
        for line in _render_diff_lines(diff):
            print(line)
        print(_diff_summary(diff))
        if check and any(
                entry.op in ("create", "update", "delete") for entry in diff):
            sys.exit(1)
        sys.exit(0)

    id_map = None
    if adapter.ids:
        # Adapters addressing labels numerically (gitea: /labels/{id}) need the
        # name→id map; resolve it once before the first write. Adapters without
        # ``ids`` issue no extra ``list`` call (empty map, no request).
        try:
            id_map = resolve_id_map(
                adapter, identity, transport, project_root=ctx.project_root)
        except (TrackerRequestError, TransportError, IssueConfigError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            sys.exit(2)
    result = apply_labels(
        adapter, identity, diff, transport=transport, id_map=id_map)
    print(f"apply {repo_key}")
    for row in render_apply_table(result):
        print(row)
    print(
        f"summary: {len(result.entries)} row(s), {result.failed} failed"
        + (", aborted" if result.aborted else "")
    )
    succeeded = {
        entry.name for entry in result.entries
        if entry.status in ("created", "updated")
    }
    applied = [
        entry.desired for entry in diff
        if entry.desired is not None and entry.name in succeeded
    ]
    # D13/K-16: write and print the manifest, never commit and never call git.
    path = save_state(
        ctx.project_root,
        state,
        applied_names=applied,
        adapter_id=adapter.id,
        repo_key=repo_key,
    )
    print(f"wrote {_display_path(path, ctx.project_root)}")
    sys.exit(result.exit_code)


def _handle_only_variables(ctx: _SyncContext) -> None:
    """Handle --only-variables."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    variables = ctx.variables

    mode = "only-variables"
    provider_config = load_providers_config(agent_meta_root)
    providers = resolve_providers(config, provider_config)
    found = only_variables(project_root, variables, log, args.dry_run,
                           providers=providers, provider_config=provider_config,
                           config=config, agent_meta_root=agent_meta_root)
    if not found:
        # The library returns the status (issue #1593); the CLI owns the
        # message and the exit code.
        print("  !  No provider context file found — use --init to create one")
        sys.exit(1)

    # Minimal mode: refresh context variables without running the unrelated
    # common-tail side effects (env scripts, viz, restart banner, sync.log).
    ctx.read_only = True
    ctx.config = config
    ctx.mode = mode


def _handle_regenerate_managed_blocks(ctx: _SyncContext) -> None:
    """Handle --regenerate-managed-blocks (issue #1695 narrow refresh).

    Rewrites ONLY the agent-meta managed block inside existing generated
    context files from current config/templates/variables. No arbitrary path or
    content input exists; targets come from the active provider registry.
    """
    from lib.managed_block_regen import regenerate_managed_blocks

    args = ctx.args
    ctx.read_only = True
    ctx.mode = "regenerate-managed-blocks"
    provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
    results = regenerate_managed_blocks(
        ctx.agent_meta_root, ctx.project_root, ctx.config, ctx.variables, ctx.log,
        active_set=ctx.active_set, dry_run=args.dry_run,
        provider_config=provider_config,
    )
    errors = 0
    for result in results:
        if result.status == "update":
            verb = "would update" if args.dry_run else "updated"
            print(f"  ~  {verb} managed block: {result.rel_path}")
        elif result.status == "unchanged":
            print(f"  =  managed block up to date: {result.rel_path}")
        elif result.status == "error":
            errors += 1
        elif result.status == "skipped":
            print(f"  i  skipped {result.rel_path}: {result.detail}")
    if errors:
        sys.exit(1)


def _handle_check_managed_blocks(ctx: _SyncContext) -> None:
    """Handle --check-managed-blocks (issue #1695 read-only drift gate)."""
    from lib.managed_block_regen import check_managed_blocks

    ctx.read_only = True
    ctx.mode = "check-managed-blocks"
    provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
    results = check_managed_blocks(
        ctx.agent_meta_root, ctx.project_root, ctx.config, ctx.variables, ctx.log,
        active_set=ctx.active_set, provider_config=provider_config,
    )
    drift = [entry for entry in results if entry.status == "update"]
    errors = [entry for entry in results if entry.status == "error"]
    for entry in drift:
        print(
            f"  X  managed block drift: {entry.rel_path} — run "
            "--regenerate-managed-blocks to refresh from source",
            file=sys.stderr,
        )
    for entry in errors:
        print(f"  X  {entry.rel_path}: {entry.detail}", file=sys.stderr)
    if drift or errors:
        print(
            f"  X  {len(drift) + len(errors)} managed-block file(s) out of sync.",
            file=sys.stderr,
        )
        sys.exit(1)
    print("  i  Managed blocks are up to date.")
    sys.exit(0)


def _handle_create_ext(ctx: _SyncContext) -> None:
    """Handle --create-ext ROLE."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    variables = ctx.variables

    mode = f"create-ext:{args.create_ext}"
    role_map = build_role_map(agent_meta_root)
    roles = list(role_map.keys()) if args.create_ext == "all" else [args.create_ext]
    for role in roles:
        create_extension(project_root, config, variables, role, log, args.dry_run,
                         agent_meta_root=agent_meta_root)

    ctx.config = config
    ctx.mode = mode


def _handle_update_ext(ctx: _SyncContext) -> None:
    """Handle --update-ext."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    variables = ctx.variables

    mode = "update-ext"
    # --check forces dry_run (see _normalize_check_dry_run): drift is shown, nothing written.
    drifted = update_extensions(project_root, variables, log, args.dry_run,
                                agent_meta_root=agent_meta_root,
                                force=args.force, role=args.role)

    ctx.mode = mode
    if args.check and drifted:
        # --check exits 1 via the common tail when log.errors is non-empty.
        log.error("extensions", f"drift in {len(drifted)} file(s): {', '.join(drifted)}")


def _handle_create_rule(ctx: _SyncContext) -> None:
    """Handle --create-rule NAME."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root

    mode = f"create-rule:{args.create_rule}"
    create_rule(project_root, args.create_rule, log, args.dry_run)

    ctx.mode = mode


def _handle_create_hook(ctx: _SyncContext) -> None:
    """Handle --create-hook NAME."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root

    mode = f"create-hook:{args.create_hook}"
    create_hook(project_root, args.create_hook, log, args.dry_run)

    ctx.mode = mode


def _handle_create_command(ctx: _SyncContext) -> None:
    """Handle --create-command NAME."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root

    mode = f"create-command:{args.create_command}"
    create_command(project_root, args.create_command, log, args.dry_run)

    ctx.mode = mode


def _run_create_pr_template(
    agent_meta_root: Path, project_root: Path, config: dict, platforms,
    name: str, log: SyncLog, dry_run: bool,
) -> None:
    """Copy the effective PR template as a project override (IC-05, AC-07).

    Writes ``.meta-config/pr-templates/<name>.md`` and NEVER overwrites an
    existing override -- a second call is a skip with hint (exit 0). An
    unknown name raises :class:`SyncError` listing the available names.
    ``dry_run`` (also forced by ``--check``) writes nothing.
    """
    from lib.errors import SyncError
    from lib.frontmatter import split_frontmatter
    from lib.issue_conventions import (
        PR_TEMPLATE_OVERRIDE_MARKER, resolve_pr_templates,
    )
    from lib.io import safe_path, write_checked

    name = str(name or "").strip()
    if not name:
        raise SyncError(
            "pr-templates: --create-pr-template needs a template name.")
    rel_path = f".meta-config/pr-templates/{name}.md"
    try:
        target = safe_path(Path(project_root), rel_path)
    except ValueError as exc:
        raise SyncError(
            f"pr-templates: invalid template name '{name}': {exc}") from exc
    if target.exists():
        log.skip(
            rel_path,
            "project override already exists — --create-pr-template never "
            "overwrites",
        )
        return

    effective = dict(config or {})
    section = effective.get("pr-templates")
    section = dict(section) if isinstance(section, dict) else {}
    section["enabled"] = True
    section["default"] = name
    section["templates"] = []
    effective["pr-templates"] = section
    resolved_map = resolve_pr_templates(
        Path(agent_meta_root), Path(project_root), effective,
        platforms=list(platforms or []), log=log)
    resolved = resolved_map.get(name)
    if resolved is None:
        raise SyncError(
            f"pr-templates: cannot resolve template '{name}'.")
    try:
        source_text = Path(resolved.source).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SyncError(
            f"pr-templates: cannot read template source '{resolved.source}' "
            f"({type(exc).__name__})."
        ) from exc
    fm_block, body = split_frontmatter(source_text)
    if fm_block:
        content = (
            f"{fm_block}\n\n{PR_TEMPLATE_OVERRIDE_MARKER}\n"
            f"{body.lstrip(chr(10))}"
        )
    else:
        content = f"{PR_TEMPLATE_OVERRIDE_MARKER}\n{source_text}"
    content = content.rstrip("\n") + "\n"
    if dry_run:
        log.action(
            "CREATE", rel_path, f"--create-pr-template {name} (dry-run)")
        return
    try:
        write_checked(
            target,
            content,
            log,
            rel_path,
            allow_secrets=bool(
                (config or {}).get("allow-committed-secrets", False)),
            config=config,
            dry_run=False,
        )
    except OSError as exc:
        log.warn(
            f"pr-templates: cannot write '{rel_path}' "
            f"({type(exc).__name__}); the sync continues."
        )
        return
    log.action("CREATE", rel_path, f"--create-pr-template {name}")


def _handle_create_pr_template(ctx: _SyncContext) -> None:
    """Handle --create-pr-template NAME (IC-05)."""
    args = ctx.args
    mode = f"create-pr-template:{args.create_pr_template}"
    _run_create_pr_template(
        ctx.agent_meta_root, ctx.project_root, ctx.config, ctx.platforms,
        args.create_pr_template, ctx.log, args.dry_run)
    ctx.mode = mode


def _run_pr_template_status(
    agent_meta_root: Path, project_root: Path, config: dict, log: SyncLog,
    platforms=None,
) -> int:
    """Print the read-only PR template status table (IC-05, AC-15)."""
    from lib.issue_conventions import pr_template_status

    rows = pr_template_status(
        Path(agent_meta_root), Path(project_root), config or {})
    header = f"{'Name':<14} {'Layer':<10} {'Version':<10} {'Index':<10} Source"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{row.name:<14} {row.layer:<10} {row.version:<10} "
            f"{row.index_status:<10} {row.source}"
        )
    return 0


def _handle_pr_template_status(ctx: _SyncContext) -> None:
    """Handle --pr-template-status (read-only, IC-05)."""
    ctx.read_only = True
    ctx.mode = "pr-template-status"
    _run_pr_template_status(
        ctx.agent_meta_root, ctx.project_root, ctx.config, ctx.log,
        platforms=ctx.platforms)


def _run_pr_template_diff(
    name: str, agent_meta_root: Path, project_root: Path, config: dict,
    log: SyncLog, platforms=None, variables=None,
) -> int:
    """Print a read-only unified diff project override vs framework (AC-15).

    Renders both sides through :func:`render_pr_template` (one substitution
    truth for marker and fill hint). The effective template wins per the
    normal resolution; when it is a project override, the baseline is the
    framework variant (platform if present, else generic). Identical content
    prints nothing and returns 0; an unknown name raises :class:`SyncError`
    listing the available names. Never writes a target or the sidecar index.
    """
    import difflib
    import sys

    from lib.errors import SyncError
    from lib.issue_conventions import (
        render_pr_template, resolve_pr_templates,
    )

    name = str(name or "").strip()
    effective = dict(config or {})
    section = effective.get("pr-templates")
    section = dict(section) if isinstance(section, dict) else {}
    section["enabled"] = True
    section["default"] = name
    section["templates"] = []
    effective["pr-templates"] = section
    if platforms is None:
        platforms = config.get("platforms") if isinstance(config, dict) else []
    platforms = [str(p).strip() for p in (platforms or []) if str(p).strip()]

    resolved_eff = resolve_pr_templates(
        Path(agent_meta_root), Path(project_root), effective,
        platforms=platforms, log=log)
    eff = resolved_eff.get(name)
    if eff is None:
        raise SyncError(f"pr-templates: cannot resolve template '{name}'.")
    base = eff
    if eff.layer == "project":
        framework_only_root = (
            Path(project_root) / ".meta-config" / "pr-templates"
            / "__framework_only__"
        )
        resolved_base = resolve_pr_templates(
            Path(agent_meta_root), framework_only_root, effective,
            platforms=platforms, log=log)
        base = resolved_base.get(name)
        if base is None:
            log.warn(
                f"pr-templates: no framework template for '{name}' to diff "
                "against."
            )
            return 0

    render_vars = variables if isinstance(variables, dict) else {}
    rendered_eff = render_pr_template(eff, render_vars, log)
    rendered_base = render_pr_template(base, render_vars, log)

    def _label(path) -> str:
        source = Path(path)
        for base_root in (Path(project_root), Path(agent_meta_root)):
            try:
                return source.relative_to(base_root).as_posix()
            except ValueError:
                continue
        return source.as_posix()

    diff_text = "".join(difflib.unified_diff(
        rendered_eff.splitlines(keepends=True),
        rendered_base.splitlines(keepends=True),
        fromfile=_label(eff.source),
        tofile=_label(base.source),
    ))
    if diff_text:
        sys.stdout.write(diff_text)
    return 0


def _handle_pr_template_diff(ctx: _SyncContext) -> None:
    """Handle --pr-template-diff NAME (read-only, IC-05)."""
    ctx.read_only = True
    ctx.mode = f"pr-template-diff:{ctx.args.pr_template_diff}"
    _run_pr_template_diff(
        ctx.args.pr_template_diff, ctx.agent_meta_root, ctx.project_root,
        ctx.config, ctx.log, platforms=ctx.platforms,
        variables=ctx.variables)


def _handle_viz_only(ctx: _SyncContext) -> None:
    """Handle --viz-only."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config

    mode = "viz-only"
    # Override viz config
    if "viz" not in config:
        config["viz"] = {}
    config["viz"]["enabled"] = True
    generate_viz(agent_meta_root, project_root, config, log, args.dry_run)

    ctx.config = config
    ctx.mode = mode


def _handle_viz_cleanup(ctx: _SyncContext) -> None:
    """Handle --viz-cleanup."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root
    config = ctx.config
    viz_cfg = ctx.viz_cfg

    mode = "viz-cleanup"
    viz_cfg = config.get("viz", {})
    viz_cfg = viz_cfg if isinstance(viz_cfg, dict) else {}
    report_cfg = viz_cfg.get("report", {})
    report_cfg = report_cfg if isinstance(report_cfg, dict) else {}
    retention = report_cfg.get("retention_days", 7)
    cleanup_old_sessions(project_root, retention_days=retention,
                         log=log, dry_run=args.dry_run)

    ctx.config = config
    ctx.mode = mode


def _handle_deactivation_status(ctx: _SyncContext) -> None:
    """Handle --deactivation-status (read-only, AC-85 / IC-15 Nr. 25).

    ``--deactivation-status`` only reports; it must not write ``sync.log`` or
    the env scripts (``sync.log`` is a doctor input -- writing it would corrupt
    the measurement). Like ``--cleanup-preview``, the mode forces dry-run and
    redirects ``_build_context``'s stdout in ``sync.py`` (``_STDOUT_CLEAN_MODES``);
    setting ``ctx.read_only`` here skips the common tail that would write those
    files.
    """
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config

    mode = "deactivation-status"
    ctx.read_only = True
    provider_config = load_providers_config(agent_meta_root)
    status = get_deactivation_status(project_root, config, provider_config)
    print(json.dumps(status, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode


def _regenerate_active_providers(ctx: _SyncContext) -> None:
    """Regenerate every active provider end-to-end after a de-/reactivation.

    The deactivation/reactivation handlers used to regenerate only the
    provider *context* files (``sync_context_for_provider``), which left the
    generated agent, command, skill and settings artifacts missing after a
    restore (issue #805). Running the normal sync pipeline regenerates every
    active provider, so the resulting artifact set converges to a fresh
    ``sync.py`` run. Deactivated providers are filtered out inside the
    pipeline (``resolve_providers``), so they stay removed.
    """
    if ctx.args.dry_run:
        return
    from lib.config import build_variables

    config = load_effective_config(
        ctx.config_path, local=not getattr(ctx.args, "no_local_config", False),
        log=ctx.log)
    ctx.config = config
    # Config was reloaded from disk: recompute so ctx.active_set matches it.
    ctx.active_set = compute_active_set(
        config, ctx.agent_meta_root, ctx.project_root, warn_sink=[])
    ctx.variables, _ = build_variables(
        config, ctx.agent_meta_root, ctx.project_root, active_set=ctx.active_set)
    _handle_sync(ctx)


def _handle_deactivate_providers(ctx: _SyncContext) -> None:
    """Handle --deactivate-providers."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    config_path = ctx.config_path

    mode = "deactivate-providers"
    provider_config = load_providers_config(agent_meta_root, config)
    targets = args.deactivate_providers if args.deactivate_providers else ["all"]
    try:
        results = deactivate_providers(
            project_root, targets, provider_config, config, log, args.dry_run
        )
        # Update project.yaml so resolve_providers() reflects the change. The
        # result keys are exactly the validated targets (deactivate_providers
        # validates before its loop and records every target), so re-running
        # the resolver would only repeat the validation pass.
        deactivated_list = list(results)
    except UnknownProviderName as exc:
        # S27: reject before any backup, removal or config write. A wrong-case
        # or misspelled name used to be dropped, which then wrote
        # `provider-deactivation: {enabled: false}` — a typo looked like success.
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
    update_deactivation_config(config_path, provider_config, deactivated_list,
                                log, dry_run=args.dry_run)
    # Full regeneration so every active provider's artifact set converges to a
    # fresh sync result; the deactivated provider stays removed (issue #805).
    _regenerate_active_providers(ctx)
    print(json.dumps(results, indent=2, ensure_ascii=False))

    ctx.mode = mode


def _handle_activate_providers(ctx: _SyncContext) -> None:
    """Handle --activate-providers."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    config_path = ctx.config_path

    mode = "activate-providers"
    provider_config = load_providers_config(agent_meta_root, config)
    targets = args.activate_providers if args.activate_providers else []
    try:
        results = activate_providers(
            project_root, targets, provider_config, config, log, args.dry_run
        )
        # Update project.yaml: remove activated providers from deactivation list.
        dc = config.get("provider-deactivation", {})
        current = set(dc.get("providers", []) if isinstance(dc.get("providers"), list) else [])
        if not targets:
            remaining = []  # activate all → clear deactivation
        else:
            # Same reasoning as in _handle_deactivate_providers: the result keys
            # are the validated targets, one entry per requested provider.
            remaining = sorted(current - set(results))
    except UnknownProviderName as exc:
        # S27: reject before any restore or config write (see
        # _handle_deactivate_providers).
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
    update_deactivation_config(config_path, provider_config, remaining,
                                log, dry_run=args.dry_run, replace=True)
    # Full regeneration after the restore so generated artifacts cannot
    # silently diverge from a fresh sync result (issue #805).
    _regenerate_active_providers(ctx)
    print(json.dumps(results, indent=2, ensure_ascii=False))

    ctx.mode = mode


def _handle_backup(ctx: _SyncContext) -> None:
    """Handle --backup."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    source_version = ctx.source_version

    mode = "backup"
    provider_config = load_providers_config(agent_meta_root)
    targets = args.backup if args.backup else None
    result = create_backup(
        project_root, targets, provider_config, config, log,
        label=args.label,
        dry_run=args.dry_run,
        source_version=source_version,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode


def _handle_restore(ctx: _SyncContext) -> None:
    """Handle --restore."""
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config

    mode = "restore"
    provider_config = load_providers_config(agent_meta_root)
    result = restore_backup(
        project_root, args.restore, provider_config, config, log,
        providers=args.restore_providers,
        force=args.force,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode

    if not result.get("success", False):
        # A restore that did not actually restore anything must not exit 0:
        # surface it as a hard error (issue #804).
        message = result.get("error") or "; ".join(result.get("errors", [])) or "restore failed"
        print(f"  !  restore failed: {message}", file=sys.stderr)
        sys.exit(1)


def _handle_list_backups(ctx: _SyncContext) -> None:
    """Handle --list-backups."""
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config

    mode = "list-backups"
    provider_config = load_providers_config(agent_meta_root)
    result = list_backups(project_root, config, provider_config)
    print(json.dumps(result, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode


def _handle_delete_backup(ctx: _SyncContext) -> None:
    """Handle --delete-backup."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root
    config = ctx.config

    mode = "delete-backup"
    result = delete_backup(project_root, args.delete_backup, config, log, args.dry_run)
    print(json.dumps(result, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode


def _handle_prune_backups(ctx: _SyncContext) -> None:
    """Handle --prune-backups."""
    args = ctx.args
    log = ctx.log
    project_root = ctx.project_root
    config = ctx.config

    mode = "prune-backups"
    result = prune_backups(project_root, config, log, args.dry_run)
    print(json.dumps(result, indent=2, ensure_ascii=False))

    ctx.config = config
    ctx.mode = mode


def _handle_status_artifacts(ctx: _SyncContext) -> None:
    """Handle ``--status-artifacts`` (Issue #1186, AC-14): report and exit.

    Read-only: builds the report from the single resolver, never writes. With
    ``--json`` exactly one JSON object (``schema_version: "1"``) goes to stdout;
    otherwise a 23-row human table is printed. Exit 0 when all classes resolve;
    exit 2 when any class is unresolvable — then stderr carries ``key: reason``
    and stdout stays empty in JSON mode (no partial/default report).
    """

    from lib.artifact_locations import ArtifactLocationsError
    from lib.artifact_status import build_report, render_table

    def _exit(code: int) -> None:
        ctx.read_only = True
        ctx.mode = "status_artifacts"
        sys.exit(code)

    try:
        report = build_report(ctx.config, ctx.agent_meta_root, ctx.project_root)
    except ArtifactLocationsError as exc:
        print(f"{exc.code}: {exc.message}", file=sys.stderr)
        _exit(2)

    unresolved = [
        finding
        for entry in report["classes"].values()
        for finding in entry.get("violations", [])
    ]
    if unresolved:
        for finding in unresolved:
            print(
                f"{finding['path']}: {finding['code']}: expected {finding['expected']}",
                file=sys.stderr,
            )
        _exit(2)

    if ctx.args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_table(report))
    _exit(0)


def _handle_migrate_artifact_aliases(ctx: _SyncContext) -> None:
    """Handle ``--migrate-artifact-aliases [--write]`` (Issue #1186, T23/D1).

    Prints the ready ``artifact-locations`` snippet as a dry-run preview. Only
    with ``--write`` does it apply the plan to ``project.yaml`` — atomically and
    comment-preservingly via ``lib.artifact_migration``. Divergence and a
    disabled matrix are refused (exit 1) before any disk write.
    """
    from lib.artifact_migration import (
        MigrationError,
        apply_migration,
        build_migration_plan,
        render_snippets,
    )

    ctx.read_only = True
    ctx.mode = "migrate_artifact_aliases"

    def _fail(exc: MigrationError) -> None:
        print(f"{exc.code}: {exc.message}", file=sys.stderr)
        sys.exit(1)

    try:
        plan = build_migration_plan(ctx.config)
    except MigrationError as exc:
        _fail(exc)

    # The preview is always on stdout (dry-run contract).
    print(render_snippets(plan))

    if ctx.args.write:
        try:
            report = apply_migration(ctx.config_path, plan)
        except MigrationError as exc:
            _fail(exc)
        print(report.message)
    sys.exit(0)


def _handle_context_report(ctx: _SyncContext) -> None:
    """Handle ``--context-report`` (IC-11): render into the tmp-sink, measure, exit.

    ``--profile full|compact|both`` selects what is measured: ``full`` keeps the
    Phase-1 render, ``compact`` renders the opt-in profile (the ``context-profile``
    key is injected into the work-dir config copy only, never the project config)
    and ``both`` reports the ``full`` vs ``compact`` delta. ``compact`` is opt-in
    and unverified (IC-36); the AC-26 size targets are estimates (Spec section 11).

    Exit 0 on success, 1 only on ``context.over-hard-cap``, 2 when the tmp-sink
    is disabled or unsafe (``tmp-sink.disabled``) or the render fails
    (``context-report.render-failed``).
    """
    from lib.context_report import merge_provider_mappings, run_context_report
    from lib.providers import (
        load_provider_capabilities,
        load_providers_config,
        resolve_providers,
    )

    provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
    providers = resolve_providers(ctx.config, provider_config)
    mappings = merge_provider_mappings(
        provider_config, load_provider_capabilities(ctx.agent_meta_root))
    code = run_context_report(
        project_root=ctx.project_root, agent_meta_root=ctx.agent_meta_root,
        config_path=ctx.config_path, config=ctx.config, providers=providers,
        mappings=mappings, as_json=ctx.args.json, profile=ctx.args.profile)
    ctx.read_only = True
    ctx.mode = "context-report"
    sys.exit(code)


def _handle_optimize_config(ctx: _SyncContext) -> None:
    """Handle ``--optimize-config`` (IC-24): read-only proposal, exit.

    ``main()`` has already forced dry-run and moved stdout to stderr around
    ``_build_context``. This handler writes only below
    ``<tmp-sink>/meta-optimizer/<run_id>/`` (``proposal.json``, ``proposal.diff``,
    ``proof.json``) and never touches the project or the framework root.

    Exit 0 (also with candidates), 1 on ``meta-optimizer.proof-failed``
    (nothing but ``proof.json`` written), 2 on tmp-sink/render errors
    (``tmp-sink.disabled``, ``meta-optimizer.render-failed``).
    """
    from lib.context_report import merge_provider_mappings
    from lib.meta_optimizer import run_optimize_config
    from lib.providers import (
        load_provider_capabilities,
        load_providers_config,
        resolve_providers,
    )

    ctx.read_only = True
    ctx.mode = "optimize_config"
    args = ctx.args
    provider_config = load_providers_config(ctx.agent_meta_root, ctx.config)
    providers = resolve_providers(ctx.config, provider_config)
    mappings = merge_provider_mappings(
        provider_config, load_provider_capabilities(ctx.agent_meta_root))
    code = run_optimize_config(
        project_root=ctx.project_root, agent_meta_root=ctx.agent_meta_root,
        config_path=ctx.config_path, config=ctx.config, active=ctx.active_set,
        providers=providers, mappings=mappings, as_json=args.json,
        include_semantic=getattr(args, "include_semantic", False),
        out=getattr(args, "out", None),
        local=not getattr(args, "no_local_config", False))
    sys.exit(code)


_DOCTOR_SUBDIR = "doctor"


def _handle_apply_config_patch(ctx: _SyncContext) -> None:
    """Handle ``--apply-config-patch`` (IC-24 "Applier", AC-55/80/90/91).

    The only write-capable optimizer mode: it recomputes the candidates, checks
    the remove-only property and the L0 proof and then replaces
    ``.meta-config/project.yaml`` atomically (temp file below
    ``<tmp-sink>/meta-optimizer/<run_id>/``) -- all-or-nothing. The sink keeps the
    redacted ``project.yaml.bak`` and the protocol ``applied.json`` (0600);
    ``--dry-run`` writes only ``preview.json`` and never touches the config.

    Exit 0 when every accepted candidate was applied (or the preview was
    written), 1 when anything was rejected or a global check failed (nothing
    written), 2 on usage/sink/render errors.
    """
    from dataclasses import asdict

    from lib.meta_optimizer import apply_config_patch, apply_summary

    args = ctx.args
    ctx.read_only = True
    ctx.mode = "apply_config_patch"
    report = apply_config_patch(
        ctx.project_root, ctx.agent_meta_root, Path(args.apply_config_patch),
        args.accept or (),
        accept_runtime_ids=args.accept_runtime or (),
        preview_path=Path(args.preview) if args.preview else None,
        dry_run=bool(args.dry_run),
        local=not getattr(args, "no_local_config", False))
    if getattr(args, "json", False):
        print(json.dumps(asdict(report), indent=2, ensure_ascii=False, default=list))
    else:
        print(apply_summary(report))
    if report.exit_code != 0:
        detail = "; ".join(report.errors) or ", ".join(
            "{}: {}".format(pid, reason) for pid, reason in report.rejected)
        print("error: {}: {}".format(report.code or "meta-optimizer.rejected", detail),
              file=sys.stderr)
    sys.exit(report.exit_code)


def _resolve_doctor_out(ctx: _SyncContext, out: str):
    """Validate ``--doctor --out`` against ``<tmp-sink>/doctor/`` (IC-22, IC-34).

    Sink resolution and the ``realpath`` comparison stay in ``repo_containment``
    (``resolve_out_path`` / ``resolve_output_dir``); the doctor write boundary is
    the ``doctor/`` subdirectory of the resolved sink. Raises ``TmpSinkError``
    with ``doctor.tmp-sink.disabled`` (takes precedence) or
    ``doctor.out-outside-tmp-sink``.
    """
    from lib.repo_containment import (
        TmpSinkError, resolve_out_path, resolve_output_dir,
    )

    target = resolve_out_path(ctx.project_root, ctx.config, out, tool="doctor")
    base = os.path.normcase(os.fspath(
        resolve_output_dir(ctx.project_root, ctx.config, _DOCTOR_SUBDIR, tool="doctor")))
    real = os.path.normcase(os.fspath(target))
    try:
        inside = os.path.commonpath([base, real]) == base and real != base
    except ValueError:  # different drives (Windows)
        inside = False
    if not inside:
        raise TmpSinkError(
            "doctor.out-outside-tmp-sink",
            f"--out {out!r} must lie inside <tmp-sink>/{_DOCTOR_SUBDIR}/")
    return target


def _write_doctor_out(ctx: _SyncContext, out: str, payload: str) -> None:
    """Write the JSON report to the validated ``--out`` file (the only doctor write)."""
    target = _resolve_doctor_out(ctx, out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target = _resolve_doctor_out(ctx, out)  # re-check after mkdir (symlink swap)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)


def _doctor_exit_code(report, strict: bool) -> int:
    """Exit-code matrix (IC-22): 2 strict registry-invalid, 1 ERROR (or strict WARNING), else 0."""
    from lib.consistency.report import Severity
    from lib.doctor import CHECK_REGISTRY_INVALID

    if strict and any(f.check == CHECK_REGISTRY_INVALID for f in report.findings):
        return 2
    if any(f.severity is Severity.ERROR for f in report.findings):
        return 1
    if strict and any(f.severity is Severity.WARNING for f in report.findings):
        return 1
    return 0


def _doctor_apply_strict(report):
    """--strict: ``doctor.registry-invalid`` is an ERROR (its registry severity)."""
    from dataclasses import replace
    from lib.consistency.report import Severity
    from lib.doctor import CHECK_REGISTRY_INVALID

    findings = tuple(
        replace(f, severity=Severity.ERROR) if f.check == CHECK_REGISTRY_INVALID else f
        for f in report.findings)
    return replace(report, findings=findings)


def _doctor_apply_strict_skips(report):
    """``--strict-skips``: raise runtime skips INFO -> WARNING (IC-A2/Q6, opt-in).

    Only ``doctor.detector-unavailable`` findings are raised -- the sole skip
    kind whose severity the runner synthesises; every other field (including
    ``severity_registry``) is left untouched. Raising the effective severity lets
    the *existing* ``--strict`` WARNING rule apply; ``_doctor_exit_code`` itself
    is untouched (Q1/ADR-3).
    """
    from dataclasses import replace
    from lib.consistency.report import Severity
    from lib.doctor import CHECK_DETECTOR_UNAVAILABLE

    findings = tuple(
        replace(f, severity=Severity.WARNING)
        if f.check == CHECK_DETECTOR_UNAVAILABLE and f.severity is Severity.INFO else f
        for f in report.findings)
    return replace(report, findings=findings)


def _print_doctor_text(report) -> None:
    """Human-readable doctor report on stdout."""
    from lib.doctor_formats import (
        skip_detail_lines, skipped_severity_counts, skipped_summary_segment,
    )

    counts: dict = {}
    for finding in report.findings:
        counts[finding.severity.value] = counts.get(finding.severity.value, 0) + 1
    detail = tuple(getattr(report, "skipped_detail", ()) or ())
    # Issue #1461 (IC-A4): a run that skipped an ERROR-severity check may not read
    # as unqualified clean -- the mix is always printed, also at zero. Skips carry
    # no exit semantics (Q1) and therefore no "strict" annotation.
    print("Doctor: {} finding(s) | errors {} | warnings {} | infos {} | "
          "registry v{} | agent-meta {} | {}".format(
              len(report.findings), counts.get("ERROR", 0), counts.get("WARNING", 0),
              counts.get("INFO", 0), report.registry_version, report.agent_meta_version,
              skipped_summary_segment(
                  len(report.skipped), skipped_severity_counts(detail))))
    for f in report.findings:
        scope = f" [{f.provider}]" if f.provider else ""
        where = f" {f.file}" if f.file else ""
        print(f"  {f.severity.value:<7} {f.check}{scope}{where}")
        print(f"          {f.message}")
        if f.suggestion:
            print(f"          fix: {f.suggestion}")
    for line in skip_detail_lines(detail):
        print(line)


def _handle_doctor(ctx: _SyncContext) -> None:
    """Handle ``--doctor`` (IC-22): diagnose, print, optionally write one report, exit.

    ``main()`` has already forced dry-run and moved stdout to stderr around
    ``_build_context``; this handler sets ``read_only`` so the common tail writes
    neither ``sync.log`` nor env scripts. The only write is ``--out`` inside
    ``<tmp-sink>/doctor/``. Exit 0/1 per findings, 2 on runtime error, rejected
    ``--out`` or (``--strict``) ``doctor.registry-invalid``.

    ``--strict-skips`` (issue #1461, Q6) is an opt-in transition flag: it raises
    ``doctor.detector-unavailable`` findings from INFO to WARNING so the existing
    ``--strict`` rule can fail on a runtime skip. Without ``--strict`` it never
    changes the exit code, and the exit matrix itself is unchanged (Q1).
    """

    from lib.doctor import print_doctor_json, report_to_dict, run_doctor
    from lib.repo_containment import TmpSinkError

    ctx.read_only = True
    ctx.mode = "doctor"
    args = ctx.args
    out = getattr(args, "out", None)
    strict = bool(getattr(args, "strict", False))
    try:
        if out:  # fail before the (slow) run when the target is not allowed
            _resolve_doctor_out(ctx, out)
        report = run_doctor(ctx.project_root, ctx.agent_meta_root, ctx.config,
                            providers=getattr(args, "provider", None))
        if bool(getattr(args, "strict_skips", False)):
            report = _doctor_apply_strict_skips(report)
        if strict:
            report = _doctor_apply_strict(report)
    except TmpSinkError as exc:
        print(f"error: {exc.code}: {exc.message}", file=sys.stderr)
        sys.exit(2)
    except Exception as exc:  # noqa: BLE001 -- any internal failure -> exit 2 (IC-22)
        print(f"error: doctor.internal-error: {type(exc).__name__}", file=sys.stderr)
        sys.exit(2)
    write_failed = False
    if out:  # a failed write must not hide the report: print it, then exit 2
        payload = json.dumps(report_to_dict(report), indent=2,
                             ensure_ascii=False, sort_keys=True) + "\n"
        try:
            _write_doctor_out(ctx, out, payload)
        except (TmpSinkError, OSError) as exc:
            code = getattr(exc, "code", "doctor.out-write-failed")
            print(f"error: {code}: {type(exc).__name__}", file=sys.stderr)
            write_failed = True
    if getattr(args, "json", False):
        print_doctor_json(report)
    else:
        _print_doctor_text(report)
    sys.exit(2 if write_failed else _doctor_exit_code(report, strict))


def _collect_extension_drift_findings(project_root: Path, strict: bool, log: SyncLog) -> list:
    """Find hand-edited extension managed blocks; unreadable files are skipped."""
    from lib.consistency.report import Finding, Severity
    from lib.extensions import CLAUDE_EXT_DIR, EXT_SUFFIX
    from lib.managed_block import ManagedBlockError, has_block, has_drift

    findings = []
    for _ext in sorted((project_root / CLAUDE_EXT_DIR).glob(f"*{EXT_SUFFIX}.md")):
        try:
            _text = _ext.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            log.warning(
                f"extension drift check skipped for '{_ext.name}': "
                f"{type(exc).__name__}: {exc}"
            )
            continue
        try:
            _drift = has_block(_text) and has_drift(_text)
            _why = "managed block edited manually (hash drift); update-ext skips it unless --force"
        except ManagedBlockError as _exc:
            _drift, _why = True, f"broken managed block markers: {_exc}"
        if _drift:
            findings.append(Finding(
                Severity.ERROR if strict else Severity.WARNING,
                "extension.drift", _ext.name, _why,
            ))
    return findings


def _handle_validate(ctx: _SyncContext, *, source_checks: bool = True) -> None:
    """Handle --validate (may sys.exit; falls through on full success).

    ``source_checks=False`` implements ``--validate-config-only``: the
    repository-wide consistency scan is identical for every project config and
    is therefore run once per checkout by the caller instead of once per
    scenario. All config-dependent checks below remain unchanged.
    """
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    config_path = ctx.config_path

    mode = "validate"
    if args.dry_run:
        print("DRY-RUN — validation will not write files\n")

    if source_checks:
        # Consistency checks always run (no test repo required). These validate
        # agent templates, cross-references, dual-tree parity and handoff
        # contracts against the agent-meta sources themselves.
        consistency_errors = _run_consistency_checks(
            agent_meta_root, project_root=project_root, config=config,
        )
    else:
        consistency_errors = 0
        print("[INFO] source consistency checks skipped (--validate-config-only); "
              "run 'python3 scripts/consistency-check.py' once per checkout")

    # Config-audit staleness check (issue #560): full-replacement
    # 2-platform overrides pin their generic base via `based-on:
    # "1-generic/<role>.md@<version>"` but do not automatically inherit
    # later changes to that base -- including security-relevant workflow
    # steps. Warn loudly when the pin has fallen 1+ major versions behind
    # the current generic template so drift can't silently accumulate.
    _validate_audit_report = audit_config(agent_meta_root, config_path)
    _stale_overrides = _validate_audit_report.by_category("stale_platform_overrides")
    for _stale in _stale_overrides:
        log.warning(f"config-audit [P1] stale-override: {_stale.message}")

    # Invalid context-profile values (IC-01): the sync path aborts active
    # providers as `context-profile.invalid` before this handler runs, so this
    # surfacing covers the remaining case -- out-of-enum values in
    # provider-overrides for providers the sync never resolves. Hard error,
    # like the other consistency checks.
    from lib.consistency.report import Finding, Severity

    # Issue #1142: config-audit errors become Finding(ERROR) so the
    # print_report summary says "[FAIL] N error(s)" instead of "[WARN]".
    _config_rel = Path(config_path).name
    _config_audit_findings = []

    def _audit_error(kind, message):
        _config_audit_findings.append(Finding(
            Severity.ERROR, f"config-audit.{kind}", _config_rel, message))

    _invalid_profiles = _validate_audit_report.by_category("context-profile.invalid")
    for _invalid_profile in _invalid_profiles:
        _audit_error("context-profile.invalid", _invalid_profile.message)
    if _invalid_profiles:
        consistency_errors += len(_invalid_profiles)

    # Unpaired closing tags (issue #567): a copy-paste artifact like a
    # trailing `</output>` with no `<output>` anywhere in the file ships
    # broken structural markup into every synced project. Treated as a hard
    # validation error, same as the other consistency checks.
    _unpaired_tags = _validate_audit_report.by_category("unpaired_closing_tags")
    for _unpaired in _unpaired_tags:
        _audit_error("unpaired-closing-tag", _unpaired.message)
    if _unpaired_tags:
        consistency_errors += len(_unpaired_tags)

    # Schema-invalid auto_commit block (issue #1091): sync stays rc=0 and
    # disables commit authority fail-safe, but `--validate` must surface the
    # misconfiguration as a hard error so CI catches it before it rots.
    from lib.auto_commit import auto_commit_violations

    for _ac_violation in auto_commit_violations(config):
        _audit_error("auto_commit", str(_ac_violation))
        consistency_errors += 1

    # Secret-scan modes (issue #1482): an invalid mode value or a 'commit'
    # mode whose scanner cannot be reached is a hard error; legacy-key usage
    # and an unwired commit gate only warn (a fresh clone has no Git hook).
    from lib.secret_scan import secret_scan_violations, secret_scan_warnings

    for _ss_violation in secret_scan_violations(config, agent_meta_root):
        _audit_error("auto_commit", str(_ss_violation))
        consistency_errors += 1
    for _ss_warning in secret_scan_warnings(
        config, project_root, agent_meta_root=agent_meta_root,
    ):
        log.warning(f"config-audit [WARN] auto_commit: {_ss_warning}")

    # Secret-scan allowlist (SPEC-secret-scan-allowlist): the exception channel
    # is only as safe as its configuration -- an invalid block is a hard error
    # (fail-closed: the scan path then suppresses nothing), an ineffective one
    # only warns. Projects without the block produce no output at all.
    from lib.secret_scan_allow import allow_config_violations, allow_config_warnings

    for _sa_violation in allow_config_violations(config):
        _audit_error("security", str(_sa_violation))
        consistency_errors += 1
    for _sa_warning in allow_config_warnings(config):
        log.warning(f"config-audit [WARN] security: {_sa_warning}")

    # commit.trailers (E-19): format violations are errors, a Co-Authored-By
    # without email is only a warning.
    from lib.commit_trailers import commit_violations, commit_warnings

    for _ct_violation in commit_violations(config):
        _audit_error("commit", str(_ct_violation))
        consistency_errors += 1
    for _ct_warning in commit_warnings(config):
        log.warning(f"config-audit [WARN] commit: {_ct_warning}")

    # Tool-privilege / role-name mismatch (issue #575): warns only, does not
    # block validation -- a role claiming "read-only" in its persona but
    # carrying Write/Edit is a smell worth a human look, not a hard failure.
    _tool_mismatches = _validate_audit_report.by_category("tool_privilege_mismatch")
    for _mismatch in _tool_mismatches:
        log.warning(f"config-audit [WARN] tool-privilege-mismatch: {_mismatch.message}")

    # Provider-registry completeness (issue #625): warns only when a
    # registered provider is missing from a known provider-keyed Python
    # enumeration in scripts/ -- a provider can legitimately be excluded from
    # a given touchpoint, so this never blocks validation.
    _provider_gaps = _validate_audit_report.by_category("provider_registry_completeness")
    for _gap in _provider_gaps:
        log.warning(f"config-audit [WARN] provider-registry-gap: {_gap.message}")

    from lib.consistency.hook_drift import check_stale_deployed_hooks
    from lib.consistency.orchestrator_strict import check_orchestrator_strict_hook_support
    from lib.consistency.repo_containment import check_repo_containment_support
    from lib.consistency.report import print_report
    from lib.providers import load_providers_config as _load_pc

    _provider_config = _load_pc(agent_meta_root)

    # Issue #1181 (T2): semantic commit-authority grants. Structural
    # auto_commit violations are reported above and stay unchanged; grants are
    # validated here so the already-loaded provider registry can be reused.
    # No early exit — the existing consistency_errors mechanism decides rc.
    from lib.auto_commit import (
        authority_override_notices,
        authority_override_violations,
    )

    for _grant_violation in authority_override_violations(
            config, agent_meta_root, _provider_config):
        log.warning(f"config-audit [ERROR] auto_commit: {_grant_violation}")
        consistency_errors += 1

    # D22: a grant on an inactive role is INFO only — no counter increment.
    # Use the EFFECTIVE active set (raw_roles ∩ active_set.has) so a
    # gate-dropped role still receives its notice (K-15/RVW2-1181-05).
    for _grant_notice in authority_override_notices(
            config,
            {r for r in (ctx.active_set.raw_roles or ()) if ctx.active_set.has(r)}):
        log.note("config-audit [INFO] auto_commit", _grant_notice)
        print(f"config-audit [INFO] auto_commit: {_grant_notice}")

    _strict_findings = list(_config_audit_findings)
    _strict_findings += check_orchestrator_strict_hook_support(
        project_root, config, _provider_config, agent_meta_root)
    _strict_findings += check_repo_containment_support(project_root, config, _provider_config)
    # #1412: one honest enforcement line per active provider (informational only).
    from lib.consistency.runtime_gate_status import runtime_gate_status_lines
    for _gate_line in runtime_gate_status_lines(config, _provider_config, agent_meta_root):
        print(f"enforcement: {_gate_line}")
    # #1395 (spec rev 3.6): informational hint for a selected surface profile
    # without a dispatch tool; reads the profile selection from `config` (the
    # registry above is loaded without it). Never a finding, rc unchanged.
    from lib.consistency.dispatch_tool_contract import dispatch_hint_lines
    for _hint_line in dispatch_hint_lines(config, _provider_config):
        log.note("config-audit [INFO] dispatch", _hint_line)
        print(f"config-audit [INFO] dispatch: {_hint_line}")
    # #1418: rendered agent keys outside a provider's validate-allowed-keys (ERROR).
    from lib.consistency.foreign_frontmatter_keys import check_foreign_frontmatter_keys
    _strict_findings += check_foreign_frontmatter_keys(
        project_root, config, agent_meta_root, Path(config_path).name)
    # #1411: per-profile surface-profiles consistency (ERROR).
    from lib.consistency.surface_profiles import check_surface_profiles
    _strict_findings += check_surface_profiles(
        config, _provider_config, Path(config_path).name)
    # #1430/#1416/#1427: one PROFILE-APPLIED registry for every check that
    # reads the effective surface -- the profile-less `_provider_config` above
    # would hide the very mismatches these checks exist for (R16: the variable
    # name is the contract, not the load count). A registry/profile error is
    # already reported above.
    from lib.providers import load_providers_config as _load_profile_registry
    try:
        _profile_provider_config = _load_profile_registry(agent_meta_root, config)
    except Exception:  # noqa: BLE001 - registry/profile errors are reported above
        _profile_provider_config = {}
    # #1430: hook registration artifact vs. the product that reads it
    # (WARNING by default, ERROR when a surface profile is explicitly selected).
    from lib.consistency.hook_target import check_hook_targets
    _strict_findings += check_hook_targets(
        config, _profile_provider_config, Path(config_path).name)
    # #1430 IC-4: hook_event_map schema against the canonical agent-meta
    # runtime events (WARNING). Profile-scoped maps are validated (e.g. the
    # shipped Gemini gemini-cli profile map); its `Stop` key currently yields
    # the expected WARNING until a hook source declares `# event: Stop`.
    from lib.consistency.hook_target import check_hook_event_maps
    _strict_findings += check_hook_event_maps(
        config, _profile_provider_config, agent_meta_root, Path(config_path).name)
    # #1416 9e: rendered/mapped tools outside a surface tool-allowlist (ERROR).
    from lib.consistency.surface_tool_names import check_surface_tool_names
    _strict_findings += check_surface_tool_names(
        project_root, config, _provider_config, _profile_provider_config)
    # #1427 §C1.7: divergent rule-channel bodies on one shared skills_dir (ERROR).
    from lib.consistency.shared_skills import check_shared_skills_conflict
    _strict_findings += check_shared_skills_conflict(
        agent_meta_root, _profile_provider_config, config, ctx.variables,
        ctx.active_set, project_root=project_root)
    # Deployed-hook version drift (issue #630): warns when a project's
    # .claude/hooks/*.sh (or another provider's hooks_dir) has fallen behind
    # the current hooks/1-generic/ source -- sibling check to
    # stale_platform_overrides above, for hooks instead of agent templates.
    _strict_findings += check_stale_deployed_hooks(project_root, agent_meta_root, config, _provider_config)
    # Enabled-but-unguarded hooks (issues #712, #714): a hook that should be
    # active per its own header / project.yaml override but is missing from
    # disk or unregistered in settings.json fails OPEN otherwise.
    from lib.consistency.hook_drift import check_hook_enablement_consistency
    _strict_findings += check_hook_enablement_consistency(project_root, agent_meta_root, config, _provider_config)
    # Issue #1323 (INFO, non-destructive): config-derived tool names vs. the
    # hand-maintained hook_known_tool_name allow-list. Never increments
    # consistency_errors -- print_report() derives rc from ERROR only, so
    # --validate / --audit-config stay at rc 0 even under --strict.
    from lib.consistency.hook_known_tool_names import check_unknown_tool_names
    _strict_findings += check_unknown_tool_names(project_root, agent_meta_root, config, _provider_config)
    # Temp-literal family (SPEC-tmp-sink-injection AC-21/IC-11/IC-18): WARNING
    # only, never an exit-code change (ADR-06). Reported here -- and skipped by
    # `_run_consistency_checks` -- so --validate prints the family exactly once.
    from lib.consistency.temp_literals import check_temp_literals
    _strict_findings += check_temp_literals(agent_meta_root, project_root, config)
    # Issue #1141 (WARN-ONLY): unknown top-level config keys. These are
    # Severity.WARNING findings, so print_report() below returns 0 and neither
    # consistency_errors nor the final exit code changes (AC-01/02/07).
    from lib.consistency.config_unknown_keys import check_unknown_config_keys
    _strict_findings += check_unknown_config_keys(agent_meta_root, config_path)
    # Issue #783 (IC-6): merge-policy.* findings; ERROR fails --validate,
    # WARNING (no-hook-support) leaves rc unchanged.
    from lib.consistency.merge_policy import check_merge_policy
    _strict_findings += check_merge_policy(agent_meta_root, config_path)
    # Issue #1532: malformed `rule-paths` data (rules-presets.yaml) or a
    # per-rule `paths` override would silently emit no `paths:` frontmatter.
    from lib.rules import rule_paths_violations
    for _rp_message in rule_paths_violations(agent_meta_root, config):
        _strict_findings.append(Finding(
            Severity.ERROR, "rule-paths.invalid", Path(config_path).name,
            _rp_message,
        ))
    # Issue #1167 (Task 20): canonical REQ-ID format in docs/REQUIREMENTS.md.
    # Silent with req-traceability off; Severity.ERROR findings fail --validate.
    from lib.consistency.req_format import check_req_ids
    _strict_findings += check_req_ids(agent_meta_root, project_root, config)
    # Gitignored checkpoint/progress dirs (#1000): WARNING only, exit code unchanged.
    from lib.consistency.checkpoint_tracking import check_checkpoint_dir_ignored
    _strict_findings += check_checkpoint_dir_ignored(project_root, config)
    # #1263: every blocked tool of an active MCP server must have a native
    # permission deny rule where the provider declares the capability.
    # WARNING only: prompt convention remains the documented fallback.
    from lib.mcp import load_mcp_registry, resolve_active_mcp_servers
    from lib.mcp_deny import validate_mcp_deny
    from lib.deactivation import is_provider_active
    _mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
    _mcp_active = resolve_active_mcp_servers(
        config, agent_meta_root, project_root, registry=_mcp_registry)
    for _provider in _provider_config:
        if not is_provider_active(config, _provider):
            continue
        for _message in validate_mcp_deny(
            project_root, _provider, _provider_config, _mcp_registry, _mcp_active,
            agent_meta_root=agent_meta_root,
        ):
            _strict_findings.append(Finding(
                Severity.WARNING, "mcp-deny.missing-rule", Path(config_path).name,
                _message,
                "Run a sync to regenerate the managed provider permissions, or add "
                "the deny entry for that MCP server/tool.",
            ))
    # #1698: every managed Claude provider-isolation deny entry must match
    # Tool/Tool(specifier); bare globs match tool names and nothing else.
    from lib.isolation import validate_managed_claude_deny
    for _provider in _provider_config:
        if not is_provider_active(config, _provider):
            continue
        for _message in validate_managed_claude_deny(
            project_root, _provider, _provider_config,
        ):
            _strict_findings.append(Finding(
                Severity.ERROR, "provider-isolation.invalid-deny",
                Path(config_path).name, _message,
            ))
    # #1262 (C1): syntactic MCP URL/secret-reference checks — no network.
    # ERROR findings fail --validate via print_report()'s rc-from-ERROR rule;
    # WARNING findings (unset env refs) leave the exit code unchanged.
    from lib.mcp_health import validate_mcp_health
    for _mcp_server, _mcp_severity, _mcp_message in validate_mcp_health(
        agent_meta_root, project_root, config,
        registry=_mcp_registry, active=_mcp_active,
    ):
        _strict_findings.append(Finding(
            # IC-7/IC-8: ``INFO`` (plugin preferred, entry deliberately not
            # emitted) must never be promoted to a WARNING.
            Severity.__members__.get(_mcp_severity, Severity.WARNING),
            "mcp-health.invalid", Path(config_path).name, _mcp_message,
        ))
    # #1269: hand-edited extension managed blocks; error only with --strict (Q5).
    _strict_findings += _collect_extension_drift_findings(
        project_root, bool(args.strict), log,
    )
    # Stage 4 (IC-9, AC-26): project trigger collisions. An own exact collision
    # is an ERROR unless routing-overrides.resolved-collisions resolves it.
    _routing_model = (ctx.variables or {}).get(ROUTING_MODEL_KEY)
    if _routing_model is not None and ctx.active_set is not None:
        from lib.consistency.routing_collisions import project_collision_findings

        _collision_findings = project_collision_findings(
            agent_meta_root, config, _routing_model, ctx.active_set,
            surface="validate")
        _strict_findings += _collision_findings
        consistency_errors += sum(
            1 for finding in _collision_findings
            if finding.severity == Severity.ERROR)
    _strict_exit_code = 0
    if _strict_findings:
        _strict_exit_code = print_report(_strict_findings, project_root, changed_only=False)

    test_repo_path = resolve_test_repo_path(config, project_root, log)

    # Harness write-isolation, warn-only variant (issue #547): the test repo
    # is a deliberate scratch write outside the normal project root, so a
    # harness violation here warns instead of refusing — a hard fail would
    # break CI validation setups that keep the test repo outside all
    # harness checkouts.
    if ctx.harness is not None and test_repo_path is not None:
        ensure_write_isolation(ctx.harness, test_repo_path, log,
                               label="test-repo", strict=False)

    if test_repo_path is None or not test_repo_path.exists():
        reason = (f"configured path {test_repo_path} does not exist"
                  if test_repo_path else
                  "not configured (set test-repo.path in .meta-config/project.yaml "
                  "or AGENT_META_TEST_REPO)")
        log.note("test-repo",
                 f"Skipping test-repo sync validation — {reason}. "
                 "Consistency checks still ran.")
        sys.exit(1 if (consistency_errors or _strict_exit_code) else 0)
    success = validate_test_repo(test_repo_path, agent_meta_root, config, log,
                                 args.dry_run, project_root=project_root)
    if not success or consistency_errors or _strict_exit_code:
        sys.exit(1)

    ctx.config = config
    ctx.mode = mode


def _handle_validate_config_only(ctx: _SyncContext) -> None:
    """--validate-config-only: same checks minus the repo-wide source scan."""
    _handle_validate(ctx, source_checks=False)


def _resolve_issue_conventions_or_skip(
    config: dict, agent_meta_root: Path, log: SyncLog, warning: str,
):
    """Resolved issue conventions for a stage, or None when disabled/unusable.

    Shared gate of stage 12a and 12a2 (enabled check + fail-soft resolve).
    """
    section = config.get("issue-conventions")
    section = section if isinstance(section, dict) else {}
    if section.get("enabled", True) is False:
        return None
    from lib.issue_conventions import IssueConfigError, resolve_issue_conventions
    try:
        return resolve_issue_conventions(config, agent_meta_root)
    except IssueConfigError as exc:
        log.warn(f"{warning}: {exc}")
        return None


def _sync_issue_labels_doc(
    agent_meta_root: Path, project_root: Path, config: dict, dry_run: bool,
    log: SyncLog,
) -> None:
    """Stage 12a: write the generated ``docs/issue-labels.md`` (AC-22, D11).

    Only when ``issue-conventions.enabled`` is true (the default, #1211); the
    CLI never passes ``force`` (an unmarked handwritten file is preserved,
    IC-7). The drift baseline entry is produced by stage 13's capture, which
    runs after this writer in the same sync. Fail-soft: a resolve error is a
    warning, never an aborted sync.
    """
    resolved = _resolve_issue_conventions_or_skip(
        config, agent_meta_root, log, "issue-labels: skipped the generated doc")
    if resolved is None:
        return
    from lib.issue_conventions import write_issue_labels_doc
    project_section = config.get("project")
    project_name = (
        str(project_section.get("name") or "")
        if isinstance(project_section, dict) else ""
    )
    write_issue_labels_doc(
        project_root, resolved, dry_run=dry_run, force=False, log=log,
        project_name=project_name)


def _sync_issue_templates(
    agent_meta_root: Path, project_root: Path, config: dict, dry_run: bool,
    log: SyncLog,
) -> None:
    """Stage 12a2: optional tracker templates (T30, D12/K-15).

    Runs directly after the generated doc and before stage 13's hash capture,
    so a template written here enters the drift baseline in the same sync
    (D11). ``templates.mode: off`` is the default, so no file is written until
    a project opts in; ``issue-conventions.enabled: false`` disables the stage
    completely. ``force`` comes from the resolved ``templates`` config.
    Fail-soft: a resolve error is a warning, never an aborted sync.
    """
    resolved = _resolve_issue_conventions_or_skip(
        config, agent_meta_root, log,
        "issue-templates: skipped the tracker templates")
    if resolved is None:
        return
    from lib.issue_conventions import write_issue_templates
    write_issue_templates(
        project_root, resolved,
        agent_meta_root=agent_meta_root, config=config, dry_run=dry_run,
        force=bool((resolved.templates or {}).get("force", False)), log=log)


def _sync_pr_templates(
    agent_meta_root: Path, project_root: Path, config: dict, variables: dict,
    dry_run: bool, log: SyncLog,
) -> None:
    """Stage 12a3: optional PR templates and their sidecar index (IC-02/IC-12).

    Runs directly after stage 12a2 (``_sync_issue_templates``) and before the
    hash capture, so the serial ``.github/`` order (issue family, then PR
    family) holds and the PR sidecar index is written in the same run.
    ``enabled: false`` (default) and ``mode: off`` short-circuit without any
    file or index access (one ``log.skip`` line, AC-01). Unlike the issue
    family, an unresolvable host warns ``pr-templates.unknown-host`` and the
    sync still exits 0 (IC-03/AC-14). Config errors (unknown template name,
    bad frontmatter) raise :class:`SyncError` -- hard, never swallowed.
    """
    section = config.get("pr-templates") if isinstance(config, dict) else None
    section = section if isinstance(section, dict) else {}
    if not section.get("enabled", False):
        log.skip("pr-templates", "disabled (pr-templates.enabled is false)")
        return
    mode = section.get("mode", "off")
    if not isinstance(mode, str) or mode == "off":
        log.skip("pr-templates", "mode 'off' (pr-templates.mode)")
        return
    from lib.issue_conventions import sync_pr_templates

    sync_pr_templates(
        agent_meta_root, project_root, config, variables or {}, log,
        dry_run=dry_run)


def _handle_sync(ctx: _SyncContext) -> None:
    """Default handler: full sync / --init.

    Thin orchestrator over the ``_sync_stage_*`` helpers in
    ``lib/sync_pipeline.py`` (issue #481). The call order matches the
    original monolithic implementation 1:1, so the ``log.*`` call sequence
    (and therefore stdout) is unchanged. ``ctx.config``/``ctx.mode`` are
    written back at the end, exactly like before the split.
    """
    # Stages 1+2: config auto-fill + reload, provider/DoD/rules-preset
    # resolution + platform vars. The reloaded config flows back to
    # ctx.config via the final write-back below (same as the original
    # local rebind after auto-fill).
    config, provider_config, providers, mode, platform_vars = \
        _sync_stage_config_and_presets(
            ctx.agent_meta_root, ctx.project_root, ctx.config_path, ctx.config,
            ctx.platforms, ctx.args, ctx.log)

    # Stage 2b: repo-containment tmp-sink provisioning + cleanup.
    _sync_stage_tmp_sink(ctx.project_root, ctx.config_path, config,
                         ctx.args, ctx.log)

    # Stage 2c: consumer model library (one-time seed, drift hints).
    _sync_stage_model_library(ctx.agent_meta_root, ctx.project_root, config,
                              ctx.args, ctx.log)

    # Stage 3: Claude-gated base syncs + gitignore/env baselines.
    is_claude, gitignore_cfg, base_gitignore_entries, env_gitignore = \
        _sync_stage_claude_base(ctx.agent_meta_root, ctx.project_root, config,
                                provider_config, providers, ctx.variables,
                                ctx.args, ctx.log)
    # Stage 4: per-provider context sync; also seeds the accumulators
    # consumed by stages 6 and 11.
    debug_mode, allow_committed_secrets, mcp_gitignore_extras = \
        _sync_stage_contexts(ctx.agent_meta_root, ctx.project_root, config,
                             provider_config, providers, ctx.variables,
                             ctx.args, ctx.log, platform_vars=platform_vars,
                             active_set=ctx.active_set)
    # Stage 5: legacy-provider cleanup.
    _sync_stage_legacy_cleanup(ctx.project_root, config, provider_config,
                               providers, ctx.args, ctx.log)
    # Stage 5b: generated-file drift scan -- MUST run before stage 6
    # overwrites anything (see docs/superpowers/specs/2026-09-07-generated-file-drift-detection-design.md).
    drift_findings = _sync_stage_generated_file_drift_scan(
        ctx.agent_meta_root, ctx.project_root, config, provider_config,
        ctx.args, ctx.log)
    # Stages 5c-12 run under the writer-target tracker: every path a writer
    # handles (including a write_checked skip because the generated content is
    # already on disk) is recorded, so the drift resolve below can tell a stale
    # baseline from an edit no writer regenerated.
    written_paths: set[str] = set()
    all_stages_completed = False
    try:
        with _track_writer_targets(ctx.project_root, written_paths):
            # Stage 5c: write the resolved platform-preset snapshot -- AFTER the drift
            # scan (it is a hash-tracked generated file) and before the hash capture.
            _sync_stage_platform_defaults_snapshot(ctx.agent_meta_root, ctx.project_root,
                                                   ctx.platforms, ctx.args, ctx.log)
            # Stage 6: per-provider main loop; mcp_gitignore_extras crosses the
            # stage boundary by reference. The returned ownership-error count
            # (#1349 AC-20) is kept on ctx for the common tail's exit code.
            ctx.provider_rule_errors = _sync_stage_per_provider(
                ctx.agent_meta_root, ctx.project_root, config,
                provider_config, providers, ctx.variables,
                platform_vars, debug_mode, allow_committed_secrets,
                mcp_gitignore_extras, ctx.args, ctx.log,
                ctx.active_set)
            # #958 IC-2/IC-11: the central source gate records a project-role
            # collision as log.error("project-role", ...) and drops the role
            # (D3). Counted here (log lifetime == one sync run) so the common
            # tail can fail the normal sync -- --check exits via log.errors.
            ctx.project_role_errors = sum(
                1 for line in ctx.log.errors
                if line.startswith("[ERROR]  project-role ")
            )
            # Stage 7: injection-drift governance + plugin probe.
            _sync_stage_drift_and_plugins(ctx.agent_meta_root, ctx.project_root, config,
                                          provider_config, ctx.args, ctx.log)
            # Stages 8+9: knowledge engine + provider isolation.
            _sync_stage_knowledge_and_isolation(ctx.agent_meta_root, ctx.project_root,
                                                config, providers, provider_config,
                                                ctx.variables, ctx.args, ctx.log)
            # Stage 10: pinned-commit check + unknown/unapproved-skill warnings;
            # ext_config feeds the gitignore stage.
            ext_config = _sync_stage_external_skills_check(ctx.agent_meta_root, config, ctx.log)
            # Stage 11: .gitignore managed-block assembly; the accumulators built
            # above cross the stage boundary by reference.
            _sync_stage_gitignore(ctx.project_root, config, provider_config, providers,
                                  ext_config, is_claude, gitignore_cfg,
                                  base_gitignore_entries, mcp_gitignore_extras,
                                  env_gitignore, ctx.args, ctx.viz_cfg, ctx.log)
            # Stage 11b: resolved viz event source (#1479), AFTER stage 11 so a
            # first sync of a viz-active project judges the file against an
            # existing .meta-viz/ ignore rule. Never under --check: the
            # read-only output must stay byte-identical (IC-11/AC-19).
            if not getattr(ctx.args, "check", False):
                write_event_source(
                    ctx.project_root, ctx.agent_meta_root, config,
                    log=ctx.log, dry_run=ctx.args.dry_run,
                    provider_config=provider_config,
                    active_providers=providers)
            # Stage 12: lightweight config-audit summary.
            _sync_stage_config_audit(ctx.agent_meta_root, ctx.config_path, ctx.log)
            # Stage 12a (#1188 T25): generated docs/issue-labels.md -- AFTER the
            # drift scan (it is a hash-tracked generated file) and BEFORE stage
            # 13's capture, so the baseline registers it in the same run (D11).
            _sync_issue_labels_doc(ctx.agent_meta_root, ctx.project_root, config,
                                   ctx.args.dry_run, ctx.log)
            # Stage 12a2 (#1188 T30): optional tracker templates -- same
            # position rule as 12a: after the drift scan, before stage 13's
            # capture, so the baseline registers them in the same run (D11).
            _sync_issue_templates(ctx.agent_meta_root, ctx.project_root, config,
                                  ctx.args.dry_run, ctx.log)
            # Stage 12a3 (#957): optional PR templates + sidecar index -- same
            # position rule as 12a/12a2 (after drift scan, before stage 13's
            # capture) and serial after 12a2 so one marker contract owns
            # .github/ generation.
            _sync_pr_templates(ctx.agent_meta_root, ctx.project_root, config,
                               ctx.variables, ctx.args.dry_run, ctx.log)
        all_stages_completed = True
    finally:
        # Stage 12b: generated-file drift decision -- the writers have run, so
        # only findings whose file actually changed (or that no writer handled)
        # are real manual edits (issues #1081/#1123); backup + WARN happen here,
        # before the hash capture. Running it from ``finally`` keeps the backup
        # safety net alive when a stage above raises, calls sys.exit or is
        # interrupted after stage 6 has already overwritten edited files.
        try:
            _sync_stage_generated_file_drift_resolve(
                ctx.project_root, drift_findings, ctx.args, ctx.log, written_paths)
            # #1270 (d): resolve just wrote drift backups after the stage-0
            # prune; prune again so the per-source keep limit holds per run.
            if drift_findings:
                _prune_managed_sync_backups(
                    ctx.project_root, config, provider_config, ctx.args, ctx.log)
        except Exception as exc:  # noqa: BLE001 - never mask the original abort
            if all_stages_completed:
                raise
            ctx.log.debug(
                "generated-file-drift",
                f"backup resolve on abort failed: {type(exc).__name__}: {exc}",
            )
    # Stage 13: generated-file hash-baseline capture -- MUST run last, after
    # every writer above, so it captures fully post-write state.
    _sync_stage_generated_file_hash_capture(ctx.agent_meta_root, ctx.project_root,
                                            config, provider_config, ctx.args, ctx.log)
    # Stage 14: auto-commit allowlist (#694) -- must run after stage 13 so
    # this file's own write isn't captured into that hash baseline.
    _sync_stage_auto_commit_allowlist(ctx.agent_meta_root, ctx.project_root,
                                      config, ctx.args, ctx.log, ctx.active_set)
    # Stage 14a (issue #1482): secret-scan commit mode -- install, refresh or
    # remove the managed Git pre-commit hook. Untracked file inside the Git
    # dir, so no generated-file hash baseline is affected.
    _sync_stage_secret_scan_hook(ctx.agent_meta_root, ctx.project_root,
                                 config, ctx.args, ctx.log)
    # Stage 14b: context/active-set checks (IC-10/19/29) -- report-only (WARN/INFO,
    # ERROR for active-set.dangling-dispatch, in sync.log), fail-soft, no exit-code
    # or render effect.
    _sync_stage_context_checks(
        ctx.agent_meta_root, ctx.project_root, config, ctx.active_set, ctx.log,
        info_messages=(ctx.variables or {}).get("_ROUTING_INFO"),
        profile_info_messages=(ctx.variables or {}).get("_CONTEXT_PROFILE_INFO"),
        model=(None if ctx.args.dry_run
               else (ctx.variables or {})[ROUTING_MODEL_KEY]))
    # Stage 14c (Issue #1186, T15): resolved artifact-locations matrix -- the
    # shared data file for the path-guard hook and the legacy-write baseline.
    # Kept isolated directly after Stage 14b so a later #1181 rebase on Stage
    # 14 only has to touch the adjacent allowlist call, not this block.
    _sync_stage_artifact_locations_resolved(
        ctx.agent_meta_root, ctx.project_root, config, ctx.args, ctx.log)
    # Stage 15: version bookkeeping (#1390) -- compare the optional
    # `agent-meta-version` pin against the checkout's VERSION and warn on a
    # divergence. Never writes project.yaml (reversed #720 A).
    from lib.sync_pipeline import sync_version_bookkeeping
    sync_version_bookkeeping(ctx.agent_meta_root, ctx.project_root, ctx.config_path,
                             config, ctx.log, ctx.args.dry_run)

    ctx.config = config
    ctx.mode = mode


def _handle_check_commit_msg(ctx: _SyncContext) -> None:
    """Handle --check-commit-msg FILE: standalone, read-only trailer gate.

    Reads a commit-message file (``-`` = stdin), checks it against the
    configured ``commit.trailers`` and exits directly with the gate contract:
    0 ok / nothing configured / warnings only, 1 a configured trailer is
    missing or duplicated (or the message has a BOM), 2 the message could not
    be read or the ``commit.trailers`` configuration is invalid. Findings go
    through ``log.warning`` with the severity encoded in the text
    (``commit-msg [ERROR]/[WARN] …``); a config error fails closed via
    ``log.error`` with a ``sync.py --validate`` hint. The mode writes no files
    and never reaches the common sync tail (issue #1247, C2; #1593).
    """
    from lib.commit_trailers import check_commit_message, commit_violations

    log = ctx.log
    ctx.mode = "check-commit-msg"
    ctx.read_only = True

    source = ctx.args.check_commit_msg
    try:
        if source == "-":
            message = sys.stdin.read()
        else:
            message = Path(source).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        log.error("check-commit-msg", f"cannot read commit message from {source}: {exc}")
        sys.exit(2)

    cfg = ctx.config
    if commit_violations(cfg):
        log.error(
            "check-commit-msg",
            "invalid commit.trailers configuration; "
            "use sync.py --validate to inspect",
        )
        sys.exit(2)

    errors, warnings = check_commit_message(message, cfg)
    for error in errors:
        log.warning("commit-msg [ERROR] " + error)
    for warning in warnings:
        log.warning("commit-msg [WARN] " + warning)
    sys.exit(1 if errors else 0)


# ---------------------------------------------------------------------------
# Common tail (#481 move from sync.py)
# ---------------------------------------------------------------------------

def _run_common_tail(ctx: _SyncContext) -> None:
    """Shared post-dispatch tail: env scripts, viz, AST, log write,
    --check exit code, --admin server and the restart notice.

    Every dispatch branch that does not exit early falls through here.
    """
    args = ctx.args
    log = ctx.log
    agent_meta_root = ctx.agent_meta_root
    project_root = ctx.project_root
    config = ctx.config
    viz_cfg = ctx.viz_cfg
    platforms = ctx.platforms
    source_version = ctx.source_version
    mode = ctx.mode

    # Environment script generation: produce platform-specific setup scripts
    # (.ps1 / .sh) from the environments: section in project.yaml.
    from lib.env import generate_env_scripts
    env_results = generate_env_scripts(config, project_root, dry_run=args.dry_run)
    for rel, status in sorted(env_results.items()):
        if status == "skipped":
            log.note_unchanged(rel)
        elif status != "dry-run":
            log.action("WRITE", rel, f"env script ({status})")

    # Visualization: generate static mindmap if requested (static or full mode)
    viz_mode = args.viz_mode or viz_cfg.get("mode", "off")
    if args.viz or viz_cfg.get("enabled", False) is True or viz_mode in ("static", "full"):
        generate_viz(agent_meta_root, project_root, config, log, args.dry_run)

    # AST dependency analysis summary (analysis.ast: true)
    _analysis_cfg = config.get("analysis", {}) if config else {}
    if isinstance(_analysis_cfg, dict) and _analysis_cfg.get("ast", False):
        try:
            from lib.analysis import analyze_file_dependencies, is_available
            if is_available():
                _deps = analyze_file_dependencies(agent_meta_root)
                _dep_count = sum(len(v) for v in _deps.values())
                _files_with_deps = sum(1 for v in _deps.values() if v)
                print(
                    f"\n  i  AST analysis: {len(_deps)} files scanned, "
                    f"{_files_with_deps} with dependencies, "
                    f"{_dep_count} total import edges in scripts/lib/"
                )
        except (ImportError, OSError) as e:
            # Cosmetic summary print only — analyze_file_dependencies() already
            # catches per-file SyntaxError/OSError/UnicodeDecodeError internally
            # (lib/analysis.py). This guards the module import itself and any
            # directory-traversal failure; neither should abort the sync for an
            # optional, informational-only print statement.
            log.debug("ast-analysis", f"skipped: {type(e).__name__}: {e}")  # noqa: PLE1205

    log_path = project_root / LOGFILE
    _providers = resolve_providers(config, load_providers_config(agent_meta_root)) if config else []
    _speech = config.get("speech-mode", "full") if config else "full"
    # --validate[-config-only] must not destroy the log of the last real sync
    # (--check is already covered by its forced dry run).
    read_only = (getattr(args, "validate", False)
                 or getattr(args, "validate_config_only", False))
    log.write(log_path, args.config, source_version, mode, platforms, args.dry_run,
              providers=_providers, speech_mode=_speech, persist=not read_only)

    # CI check mode: signal pending changes or recorded errors via exit code.
    # Plain sync stays report-only for [ERROR] lines (#1155, decision D6).
    if getattr(args, "check", False):
        pending = len(log.actions)
        if pending > 0:
            print(
                f"  X  {pending} file(s) out of sync — run "
                f"`python scripts/sync.py` to regenerate.",
                file=sys.stderr,
            )
            sys.exit(1)
        if log.errors:
            print(
                f"  X  {len(log.errors)} error(s) recorded in {LOGFILE} — "
                f"fix them before the check can pass.",
                file=sys.stderr,
            )
            sys.exit(1)
        print("  i  Provider context files are up to date.")
        sys.exit(0)

    # #1349 AC-20: provider-rule ownership errors (a declared rule skipped
    # because a foreign target file blocks it) must fail a normal sync too --
    # not only --check (which exits above via log.errors). Other [ERROR]
    # lines stay report-only (#1155, D6); this counter is the explicit
    # exception the spec requires.
    if getattr(ctx, "provider_rule_errors", 0):
        print(
            f"  X  {ctx.provider_rule_errors} provider rule error(s) recorded in "
            f"{LOGFILE} — a declared rule was not delivered.",
            file=sys.stderr,
        )
        sys.exit(1)

    # #958 IC-2/IC-11: a project-role collision drops the role from the render
    # (D3), so a normal sync must fail on it -- not only --check (which exits
    # above via log.errors). Other [ERROR] lines stay report-only (#1155, D6);
    # the counter is filled in _handle_sync from the gate's log entries.
    if getattr(ctx, "project_role_errors", 0):
        print(
            f"  X  {ctx.project_role_errors} project role error(s) recorded in "
            f"{LOGFILE} — a declared project role was not rendered.",
            file=sys.stderr,
        )
        sys.exit(1)

    # #877 AC-10/IC-8: family rule name collisions (a family rule skipped
    # because its qualified output name is taken) must fail a normal sync too
    # -- not only --check (which exits above via log.errors). Other [ERROR]
    # lines stay report-only (#1155, D6); this is the explicit spec exception.
    _family_collision_errors = [
        entry for entry in log.errors
        if "family.rule-collision" in entry
    ]
    if _family_collision_errors:
        print(
            f"  X  {len(_family_collision_errors)} family rule collision(s) "
            f"recorded in {LOGFILE} — a family rule was skipped.",
            file=sys.stderr,
        )
        sys.exit(1)

    if getattr(args, "fail_on_p0", False) and (log.p0 or log.errors):
        print(f"  X  {len(log.p0)} P0 finding(s), {len(log.errors)} error(s) "
              f"- failing (--fail-on-p0).", file=sys.stderr)
        sys.exit(1)

    if getattr(args, "admin", False):
        admin_script = agent_meta_root / "scripts" / "admin-server.py"
        if not admin_script.exists():
            print(f"  !  admin-server.py not found at {admin_script}", file=sys.stderr)
        else:
            print(f"  i  Starting Admin UI server on port {args.admin_port}…")
            subprocess.run(
                [sys.executable, str(admin_script),
                 "--port", str(args.admin_port),
                 "--root", str(agent_meta_root)],
                check=False,
                env=_admin_tmp_env_or_exit(agent_meta_root),
            )

    if not getattr(args, "check", False) and not getattr(args, "admin", False) and not args.dry_run:
        print("\n" + "=" * 80)
        print("[WICHTIG] KI-PROVIDER / IDE RESTART ERFORDERLICH")
        print("Bitte starte deine KI-Session (IDE / CLI) JETZT neu, damit die neu generierten")
        print("Default-Agenten in die Laufzeitumgebung geladen werden!")
        print("Danach kann der agent-meta-manager unterstützen.")
        print("=" * 80 + "\n")


