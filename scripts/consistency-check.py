#!/usr/bin/env python3
"""
agent-meta consistency-check.py
================================
Validates agent templates, commands and cross-references for consistency.

Usage:
  # Check all agents + commands in agent-meta:
  py scripts/consistency-check.py

  # Check only git-changed files (fast, for pre-commit / CI):
  py scripts/consistency-check.py --changed

  # Check a specific file:
  py scripts/consistency-check.py --file agents/1-generic/my-agent.md

  # JSON output (for CI pipelines):
  py scripts/consistency-check.py --json

  # Strict mode: warnings also fail (exit 1):
  py scripts/consistency-check.py --strict

  # Also lint report citations (opt-in, WARN-only):
  py scripts/consistency-check.py --check-citations

Exit codes:
  0 = no errors (warnings allowed unless --strict)
  1 = one or more errors found
  2 = script error (file not found, git unavailable, etc.)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

_AGENT_META_ROOT = _SCRIPTS_DIR.parent

from lib.artifact_locations import resolve_artifact_locations
from lib.consistency.artifact_contracts import check_artifact_contracts
from lib.consistency.artifact_locations import check_artifact_locations
from lib.consistency.commands import check_command_frontmatter
from lib.consistency.context_size import check_context_file_size
from lib.consistency.context_soft_cap import check_soft_cap_override
from lib.consistency.context_topology import check_context_topology_consistency
from lib.consistency.crossrefs import (
    check_changelog_mentions_new_files,
    check_orchestrator_table,
    check_role_defaults_coverage,
    check_role_defaults_has_generic_source,
    check_schema_refs,
)
from lib.consistency.depth_coherence import check_depth_coherence
from lib.consistency.discovery import check_discovery
from lib.consistency.doc_index import check_doc_index_for_project
from lib.consistency.family import check_family
from lib.consistency.docs import (
    check_readme_docs_index,
    check_requirements_no_plan_sections,
    check_sync_cli_docs,
    check_ui_help_mappings,
)
from lib.consistency.frontmatter import check_agent_frontmatter, check_based_on_stale
from lib.consistency.fanout_contracts import check_fanout_backend_contract
from lib.consistency.handoff_contracts import check_handoff_contracts
from lib.consistency.issue_labels import check_issue_labels
from lib.consistency.model_contracts import check_model_contracts
from lib.consistency.model_routing import check_model_routing
from lib.consistency.placeholders import (
    check_consumer_only_vars, check_placeholders, check_single_brace_known_vars,
    check_unreferenced_std_vars, check_unreferenced_variables, load_project_vars,
)
from lib.consistency.pr_templates import check_pr_templates
from lib.consistency.project_context_injection import check_project_context_injection
from lib.consistency.project_roles import check_project_roles
from lib.consistency.provider_literals import (
    check_provider_literal,
    check_provider_literal_allow_dead,
)
from lib.consistency.python_compat import check_fstring_backslash_hazard, check_py39_union_syntax
from lib.consistency.reference_standards import check_reference_standards
from lib.consistency.repo_containment import check_repo_containment_templates
from lib.consistency.report import Finding, Severity, print_json_report, print_report
from lib.consistency.report_content import check_report_completeness
from lib.consistency.routing_collisions import framework_collision_findings
from lib.consistency.routing_fragments_check import check_routing_fragments
from lib.consistency.spec_plan import check_spec_plan_locations
from lib.consistency.subagent_permissions import check_subagent_permission_templates
from lib.consistency.temp_literals import check_temp_literals
from lib.consistency.template_audit_evidence import check_template_audit_evidence
from lib.consistency.template_rubric import check_template_rubric
from lib.consistency.template_size import check_template_size
from lib.consistency.topology import check_orchestrator_topology
from lib.discovery import iter_role_templates
from lib.io import load_yaml_file
from lib.providers import load_providers_config

# ── git helpers ───────────────────────────────────────────────────────────────

def _tmp_sink_env(root: Path) -> dict | None:
    """Return a git-subprocess env pinned to the project tmp-sink.

    ``None`` means "inherit the parent environment" and is returned **only**
    for the three defined states: no project config, a *disabled* sink (the
    rollback lever is ``tmp-sink.enabled: false``), or the framework ``lib``
    not being importable (one warning on stderr). Any other failure raises
    ``TmpSinkError("tmp-sink.pin-unavailable", ...)``; ``main`` maps it to
    Exit 2 instead of running git unpinned (#1189, IC-5a/IC-5b).
    """
    config_path = Path(root) / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return None
    try:
        from lib.config import load_config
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


class GitError(RuntimeError):
    """Git failed while discovering changed files (fail-closed, #1592)."""


def _git_run(root: Path, argv: list[str], env: dict | None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            argv, cwd=str(root), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10,
            env=env if env is not None else _tmp_sink_env(root),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"{' '.join(argv)} failed: {exc}") from exc


def get_changed_files(root: Path) -> set[str]:
    """Return set of files changed vs HEAD (staged + unstaged + untracked agents/commands).

    Raises :class:`GitError` on git failure instead of reporting an empty
    change set (fail-closed for ``--changed``, #1592).
    """
    env = _tmp_sink_env(root)
    probe = _git_run(root, ["git", "rev-parse", "--is-inside-work-tree"], env)
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        detail = probe.stderr.strip() or f"exit {probe.returncode}"
        raise GitError(f"cannot determine git work tree: {detail}")

    changed: set[str] = set()
    head = _git_run(root, ["git", "rev-parse", "--verify", "--quiet", "HEAD"], env)
    if head.returncode not in (0, 1):
        detail = head.stderr.strip() or f"exit {head.returncode}"
        raise GitError(f"cannot resolve HEAD: {detail}")

    diff_cmds = [["git", "diff", "--name-only", "--cached"]]
    if head.returncode == 0:
        diff_cmds.insert(0, ["git", "diff", "--name-only", "HEAD"])
    for argv in diff_cmds:
        r = _git_run(root, argv, env)
        if r.returncode != 0:
            detail = r.stderr.strip() or f"exit {r.returncode}"
            raise GitError(f"{' '.join(argv)} failed: {detail}")
        changed.update(l.strip() for l in r.stdout.splitlines() if l.strip())

    # Untracked new files (agents + commands only)
    argv = ["git", "ls-files", "--others", "--exclude-standard", "agents/", "commands/"]
    r = _git_run(root, argv, env)
    if r.returncode != 0:
        detail = r.stderr.strip() or f"exit {r.returncode}"
        raise GitError(f"{' '.join(argv)} failed: {detail}")
    changed.update(l.strip() for l in r.stdout.splitlines() if l.strip())
    return changed


def get_new_files_vs_main(root: Path) -> list[str]:
    """Return files added in this branch vs main/master (for changelog check)."""
    for base in ("main", "master"):
        try:
            r = subprocess.run(  # noqa: PLW1510
                ["git", "diff", "--name-only", "--diff-filter=A", f"{base}...HEAD"],
                cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
                env=_tmp_sink_env(root),
            )
            if r.returncode == 0:
                return [l.strip() for l in r.stdout.splitlines() if l.strip()]
        except (OSError, subprocess.SubprocessError):
            pass
    return []


# ── file collection ───────────────────────────────────────────────────────────

def _platform_agent_files(root: Path, only: set[str] | None) -> list[Path]:
    """Collect non-reserved .md overrides from agents/2-platform."""
    platform_dir = root / "agents" / "2-platform"
    if not platform_dir.exists():
        return []
    files: list[Path] = []
    for md in sorted(platform_dir.glob("*.md")):
        if md.name.startswith("_"):
            continue
        rel = str(md.relative_to(root)).replace("\\", "/")
        if only is None or rel in only:
            files.append(md)
    return files


def collect_agent_files(root: Path, only: set[str] | None = None) -> list[Path]:
    """Collect agent .md files from agents/ (1-generic incl. domains, 2-platform).

    ``agents/1-generic`` goes through :func:`iter_role_templates` (IC-8), so a
    role in exactly one domain folder is collected as well; the ``only``
    filter compares the template's ``rel_source``. ``agents/2-platform`` stays
    a flat glob: platform overrides are not domain-addressable.
    """
    files: list[Path] = []
    for template in iter_role_templates(root):
        if only is None or template.rel_source in only:
            files.append(template.path)
    files.extend(_platform_agent_files(root, only))
    return files


def collect_command_files(root: Path, only: set[str] | None = None) -> list[Path]:
    """Collect command .md files from commands/."""
    files: list[Path] = []
    for layer in ("1-generic", "2-platform", "0-external"):
        d = root / "commands" / layer
        if not d.exists():
            continue
        for md in sorted(d.glob("*.md")):
            rel = str(md.relative_to(root)).replace("\\", "/")
            if only is None or rel in only:
                files.append(md)
    return files


# ── main check runner ─────────────────────────────────────────────────────────

def _per_file_findings(
    agent_files: list[Path],
    cmd_files: list[Path],
    root: Path,
    changed_files: set[str] | None,
    project_vars: dict,
) -> list[Finding]:
    """Per-file frontmatter, reference-standard and placeholder checks."""
    findings: list[Finding] = []
    for path in agent_files:
        content = _read(path)
        if content is None:
            continue
        findings += check_agent_frontmatter(path, content, root, changed_files)
        findings += check_reference_standards(path, content, root, changed_files)
        findings += check_placeholders(path, content, root, project_vars)
    for path in cmd_files:
        content = _read(path)
        if content is None:
            continue
        findings += check_command_frontmatter(path, content, root)
    return findings


def _discovery_contract_checks(root: Path) -> list[Finding]:
    """Role discovery and cross-reference structural checks."""
    # Role discovery contract (spec #820 IC-3): duplicate stems, unknown
    # domain folders, depth > 1, unusable config/domains.yaml, inventory.
    findings: list[Finding] = []
    findings += check_discovery(root)
    findings += check_role_defaults_coverage(root)
    findings += check_role_defaults_has_generic_source(root)
    findings += check_orchestrator_table(root)
    findings += check_schema_refs(root)
    findings += check_handoff_contracts(root)
    findings += check_fanout_backend_contract(root)
    return findings


def _model_and_template_checks(
    root: Path,
    project_root: Path | None,
    config: dict | None,
    project_config: dict,
    include_temp_literals: bool,
) -> list[Finding]:
    """Artifact/model contracts and template hygiene checks."""
    findings: list[Finding] = []
    findings += check_artifact_contracts(root, project_config)
    findings += check_model_contracts(root, project_config)

    # Orchestrator model routing (SPEC-ORCHESTRATOR-MODEL-ROUTING, IC-9/
    # AC-11): WARNING/INFO only. The IC-5 ERROR codes stay owned by the
    # load-time validation in config.py and are never repeated here.
    findings += check_model_routing(
        project_root or root,
        config if config is not None else project_config,
        load_providers_config(root, project_config),
        root,
    )

    findings += check_subagent_permission_templates(root)
    findings += check_py39_union_syntax(root)
    findings += check_fstring_backslash_hazard(root)
    findings += check_repo_containment_templates(_AGENT_META_ROOT)
    findings += check_provider_literal(_AGENT_META_ROOT)
    findings += check_provider_literal_allow_dead(_AGENT_META_ROOT)
    findings += check_template_rubric(_AGENT_META_ROOT)
    findings += check_template_size(_AGENT_META_ROOT)
    findings += check_template_audit_evidence(_AGENT_META_ROOT)
    findings += check_single_brace_known_vars(root)
    # #1476: consumer-only variables stay consumer-less (both directions).
    findings += check_consumer_only_vars(_AGENT_META_ROOT)
    # #1766: unreferenced standard variables are marked, and configured
    # no-op variables surface as WARNING findings (never ERROR).
    findings += check_unreferenced_std_vars(root)
    _effective_config = config if config is not None else project_config
    findings += check_unreferenced_variables(
        root, _effective_config, project_root=project_root)
    findings += check_based_on_stale(root)  # ERROR since IC-15 Nr. 24 (#885 F-09)
    # Project-local roles (#958, IC-11): ten stable finding IDs; empty in the
    # framework repository without `.meta-config/agents/` (no noise, Z6).
    findings += check_project_roles(
        project_root or root, agent_meta_root=root
    )
    # Shipped routing fragments (IC-3, IC-6): every skill/plugin fragment,
    # including inactive ones, plus framework-routing violations.
    findings += check_routing_fragments(_AGENT_META_ROOT)
    # Routing trigger collisions (IC-9, AC-25): known pairs appear only in one
    # INFO sum line; a new pair or a stale baseline entry is a finding.
    findings += framework_collision_findings(_AGENT_META_ROOT)

    # Temp-literal check (SPEC-tmp-sink-injection AC-21/IC-11, WARNING only):
    # shipped text must not point at the machine temp directory.
    if include_temp_literals:
        findings += check_temp_literals(root, root, project_config)
    return findings


def _artifact_and_report_checks(
    root: Path,
    project_root: Path | None,
    config: dict | None,
    project_config: dict,
    changed_files: set[str] | None,
    check_citations: bool,
) -> list[Finding]:
    """Artifact-location matrix, report completeness and spec locations."""
    findings: list[Finding] = []
    # Artifact-location matrix (Issue #1186, AC-08/09/13, Spec §4.6):
    # managed path literals, baseline-based legacy writes, inline promises,
    # missing scoped directories and state-alias divergence. The framework
    # tree holds the role templates; the project tree holds the baseline.
    findings += check_artifact_locations(_AGENT_META_ROOT, root, project_config)

    # Report-completeness contract (#1278): status header, mandatory
    # 'Nicht geprüft' section, pending markers on final reports and the
    # opt-in citation lint. Scans the *project* tree when known (the
    # framework checkout otherwise), scope from the artifact-location
    # matrix. Completeness is ERROR only for changed files (ratchet);
    # every other report.* finding is WARNING and never changes the rc.
    scan_root = project_root if project_root is not None else root
    findings += check_report_completeness(
        scan_root,
        config if config is not None else project_config,
        agent_meta_root=root,
        changed_files=changed_files,
        check_citations=check_citations,
    )

    # Legacy spec locations (Issue #1406): the framework tree holds the
    # seed config, the *project* tree holds the documents. Wiring the
    # framework root in here would scan `<project>/.agent-meta` in a
    # submodule layout and report nothing.
    if project_root is not None:
        findings += check_spec_plan_locations(
            project_root, config, agent_meta_root=root,
        )
    return findings


def _docs_and_ui_checks(
    root: Path, project_root: Path | None, project_config: dict,
    config: dict | None = None,
) -> list[Finding]:
    """Documentation, UI-help, doc-index and context-file checks."""
    findings: list[Finding] = []
    # Phase 5: Documentation & UI Consistency
    findings.extend(check_sync_cli_docs(_AGENT_META_ROOT))
    findings.extend(check_ui_help_mappings(_AGENT_META_ROOT))
    findings.extend(check_readme_docs_index(_AGENT_META_ROOT))
    findings.extend(check_requirements_no_plan_sections(_AGENT_META_ROOT))

    # Doc-index freshness (Issue #1314, Spec IC-1314-5): per-directory
    # index policy from rules/1-generic/doc-index-freshness.md. ERROR mode
    # since the docs/INDEX.md backfill landed (Slice 2) -- a missing entry
    # fails the consistency check. The check self-skips when the configured
    # index mode is `off` or the knowledge engine owns indexing (IC-1314-3);
    # --index in the standalone CLI always wins.
    try:
        _matrix = resolve_artifact_locations(
            project_config or {}, _AGENT_META_ROOT, project_root or root)
        _legacy_patterns = tuple(_matrix.legacy) + tuple(_matrix.unmanaged)
    except Exception as exc:  # noqa: BLE001 - fail-open by decision (#1594/371)
        # Deliberately fail-open: the doc-index check still runs with empty
        # legacy patterns and the suite must not fail here. The degradation is
        # made visible on stderr so it cannot pass unnoticed.
        _legacy_patterns = ()
        print(
            "WARNING: artifact-locations matrix resolution failed "
            f"({type(exc).__name__}: {exc}); continuing fail-open without "
            "legacy/unmanaged patterns for the doc-index check.",
            file=sys.stderr,
        )
    findings += check_doc_index_for_project(
        project_root or root,
        legacy_patterns=_legacy_patterns,
    )

    # Context size guard (issue #540, C2): warn on oversized generated
    # provider context files without acknowledgment (WARNING only).
    findings.extend(check_context_file_size(root))

    # Project soft-cap override/waiver (#1755): surface a valid
    # context_file.soft_cap_override as INFO (or an invalid one as WARNING);
    # absent -> no finding. The consumer config wins when provided.
    findings.extend(check_soft_cap_override(
        config if config is not None else project_config))

    # Context topology consistency (SPEC-CONTEXT-FILE-MODES, AC-19):
    # WARNING-only validation of context_file.topology / adapter keys.
    findings.extend(check_context_topology_consistency(root))
    return findings


def _topology_and_taxonomy_checks(
    root: Path, project_config: dict, project_root: Path | None = None
) -> list[Finding]:
    """Project-context, label-taxonomy, orchestrator-topology, depth checks."""
    findings: list[Finding] = []
    # Project-context injection scope (issue #1187, T11): four check IDs
    # on config consistency and rendered pointer lines. Silent when the
    # project has no project-context-injection section.
    findings.extend(check_project_context_injection(root, project_config))

    # Issue-label taxonomy (issue #1188, T24, spec §4.7): offline rules
    # 4-6 only — ``tracker=None`` keeps this path network-free (K-5/Q6).
    # Rules 1-3 run from ``sync.py --labels`` with a tracker.
    findings.extend(check_issue_labels(root, project_config))

    # Orchestrator topology consistency (SPEC-orchestrator-topology, AC-3/
    # AC-7/AC-14/AC-16/AC-20): WARNING-only, one finding per check ID and
    # provider. A project without orchestrator.topology yields nothing.
    findings.extend(check_orchestrator_topology(
        root, project_config, project_root=project_root))

    # Depth coherence (PR 0.3 / E-05, O10): WARNING-only cross-check of
    # delegation.max_depth / required_depth / emitted subagent depth.
    findings.extend(check_depth_coherence(root, project_config))
    return findings


def _changelog_checks(root: Path) -> list[Finding]:
    """Changelog check: only meaningful when checking changed/new files."""
    new_files = get_new_files_vs_main(root)
    if not new_files:
        return []
    return check_changelog_mentions_new_files(root, new_files)


def run_checks(
    root: Path,
    changed_only: bool = False,
    specific_file: Path | None = None,
    include_temp_literals: bool = True,
    *,
    project_root: Path | None = None,
    config: dict | None = None,
    check_citations: bool = False,
) -> list[Finding]:
    """Run every framework consistency check and return the findings.

    ``include_temp_literals=False`` lets ``sync.py --validate`` skip the
    ``temp-literal.*`` family here because it reports that family from its own
    ``_strict_findings`` block (single report, no duplicate warnings). The
    standalone ``consistency-check.py`` CLI keeps the default and therefore
    always includes it.

    ``root`` stays the **framework** tree — every existing check expects it.
    ``project_root``/``config`` are the *consumer* project and are only used by
    checks that must look at the project's own files (spec locations, #1406).
    Without ``project_root`` (standalone CLI) no consumer project is known, so
    those checks do not run.

    ``check_citations`` enables the opt-in citation lint of the
    report-completeness check (WARN-only, never changes the exit code).
    """
    findings: list[Finding] = []

    changed_files: set[str] | None = None
    if changed_only or specific_file:
        changed_files = get_changed_files(root) if changed_only else None

    project_vars = load_project_vars(root)

    # Determine which files to check
    if specific_file:
        try:
            rel = str(specific_file.relative_to(root)).replace("\\", "/")
        except ValueError:
            # Containment: a --file outside the framework root cannot be
            # addressed as a framework-relative source. Report, never crash.
            return [Finding(
                Severity.ERROR, "path.outside-root", str(specific_file),
                f"--file '{specific_file}' is outside the agent-meta root '{root}'.",
                "Pass a file inside the repository root.",
            )]
        if "commands/" in str(specific_file):
            cmd_files = [specific_file]
            agent_files = []
        else:
            agent_files = [specific_file]
            cmd_files = []
        only_set = {rel}
    else:
        only_set = changed_files if changed_only else None
        agent_files = collect_agent_files(root, only_set)
        cmd_files = collect_command_files(root, only_set)

    findings += _per_file_findings(
        agent_files, cmd_files, root, changed_files, project_vars
    )

    # ── global cross-reference checks (skip in single-file mode) ─────────────
    if not specific_file:
        findings += _discovery_contract_checks(root)
        project_config = load_yaml_file(
            root / ".meta-config" / "project.yaml",
            on_error="default",
            default={},
        )
        findings += _model_and_template_checks(
            root, project_root, config, project_config, include_temp_literals
        )
        findings += _artifact_and_report_checks(
            root, project_root, config, project_config, changed_files,
            check_citations,
        )
        findings += _docs_and_ui_checks(
            root, project_root, project_config, config=config)
        findings += _topology_and_taxonomy_checks(root, project_config, project_root)
        # PR template family (issue #957, IC-09): silent unless the project
        # config enables ``pr-templates``. The framework root scans the
        # framework sources; the consumer project_root supplies config,
        # overrides, targets and the sidecar index (submodule layout).
        findings += check_pr_templates(
            root, project_root=project_root, config=config)
        # Family content channel (issue #877, IC-7): consumer-project checks
        # only. Without project_root/config the channel stays off and no
        # framework-only scan touches family files.
        if project_root is not None and config is not None:
            findings += check_family(
                root, project_root=project_root, config=config)
        # Changelog (framework self-check only; consumers cannot fix framework changelog)
        if project_root is None or Path(project_root).resolve() == Path(root).resolve():
            findings += _changelog_checks(root)

    return findings


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as e:
        print(f"  ⚠️  Cannot read {path}: {e}", file=sys.stderr)
        return None


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate agent-meta agents, commands and cross-references.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--changed", action="store_true",
        help="Only check files changed vs HEAD (staged, unstaged, untracked in agents/ + commands/).",
    )
    parser.add_argument(
        "--file", metavar="PATH",
        help="Check a single file only.",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output findings as JSON (machine-readable, for CI pipelines).",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Exit 1 on warnings too (not just errors).",
    )
    parser.add_argument(
        "--check-citations", action="store_true",
        help="Also lint report citations (path:line / path:start-end): path "
             "exists below the project root and the range is plausible. "
             "WARN-only, never changes the exit code.",
    )
    parser.add_argument(
        "--root", metavar="DIR", default=None,
        help="agent-meta root directory (default: parent of scripts/).",
    )
    parser.add_argument(
        "--only", action="append", metavar="PREFIX", default=None,
        help="Only report findings whose check id starts with PREFIX "
             "(e.g. docs or pr-templates). Repeatable.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve() if args.root else _AGENT_META_ROOT

    specific_file: Path | None = None
    if args.file:
        specific_file = Path(args.file).resolve()
        if not specific_file.exists():
            print(f"ERROR: File not found: {specific_file}", file=sys.stderr)
            return 2
        try:
            specific_file.relative_to(root)
        except ValueError:
            print(
                f"ERROR: File is outside the root: {specific_file} "
                f"(root: {root})",
                file=sys.stderr,
            )
            return 2

    from lib.repo_containment import TmpSinkError

    try:
        findings = run_checks(root, changed_only=args.changed, specific_file=specific_file,
                              check_citations=args.check_citations)
    except TmpSinkError as exc:
        # Exit 2 is shared with "File not found" (script error, K-8).
        if args.json:
            print(json.dumps({"error": "tmp-sink.pin-unavailable", "detail": exc.message}))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2
    except GitError as exc:
        if args.json:
            print(json.dumps({"error": "git.failed", "detail": str(exc)}))
        else:
            print(f"error: git.failed: {exc}", file=sys.stderr)
        return 2

    if args.only:
        prefixes = tuple(
            str(value).strip().rstrip(".")
            for value in args.only if str(value).strip()
        )
        if prefixes:
            findings = [
                f for f in findings
                if any(
                    f.check == prefix or f.check.startswith(prefix + ".")
                    for prefix in prefixes
                )
            ]

    if args.json:
        exit_code = print_json_report(findings)
    else:
        exit_code = print_report(findings, root, args.changed)

    if args.strict and any(f.severity == Severity.WARNING for f in findings):
        exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
