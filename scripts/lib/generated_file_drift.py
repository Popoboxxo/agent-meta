"""Generated-file drift detection: warn when a sync.py-owned file
(anything tracked via .agent-meta-managed) was manually edited since the
last sync, and write a timestamped `.sync-backup-<...>` sibling holding the
pre-overwrite text (issue #734). The edit is still overwritten in place --
the backup is a safety net, not preservation.

Split into four parts, mirroring context.py's context-hashes.json pattern:
- scan_generated_file_drift(): pure, compares current file content hashes
  against the stored baseline, called BEFORE the per-provider write stage
  so it captures the pre-overwrite text (``pre_text``).
- resolve_drift_findings(): called AFTER the writers ran; decides whether a
  finding was a real manual edit (the writers replaced it, or no writer
  handled the path at all) or a merely stale hash baseline (a writer ran
  and confirmed the file already holds the generated content).
- backup_drifted_files(): writes one timestamped backup per *real* finding
  from the scan-captured pre-overwrite text. It runs in the resolve stage,
  after the writers, and is also invoked from the pipeline's abort path so
  the safety net survives an exception between the scan and the writers.
- capture_generated_file_hashes(): writes a fresh baseline from the
  now-written files, called AFTER every writer has run.

Spec: docs/superpowers/specs/2026-09-07-generated-file-drift-detection-design.md
(see its "Post-implementation update (2026-09-11, #734)" note).
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .deactivation import get_active_providers
from .io import (
    content_hash,
    dry_run_pending_json,
    dry_run_pending_removal,
    dry_run_pending_text,
    dry_run_pending_writes,
    load_json_file,
    load_yaml_file,
    run_git_check_ignore,
    safe_path,
    write_atomic,
)
from .issue_conventions import (
    ISSUE_LABELS_DOC_REL,
    IssueConfigError,
    carries_generated_marker,
    issue_template_targets,
)
from .log import SyncLog
from .rule_index import MANAGED_INDEX_FILENAME, read_managed_index

GENERATED_FILE_HASHES_DIR = ".meta-config"
GENERATED_FILE_HASHES_FILE = "generated-file-hashes.json"
DRIFT_ALLOWLIST_FILE = "drift-allowlist.yaml"
# Task 6 (platform-project-defaults feature): the resolved platform-preset
# snapshot is a generated file too but lives outside every provider's
# managed-index tree (_iter_managed_files only walks agents_dir/rules_dir/
# hooks_dir/commands_dir/skills_dir/pipeline_details_dir) -- registered
# explicitly here rather than teaching _iter_managed_files a project-root-
# level, non-per-provider file shape for a single caller.
PLATFORM_DEFAULTS_RESOLVED_REL = ".meta-config/platform-defaults.resolved.yaml"


def issue_template_rel_paths(agent_meta_root: Path, config: dict) -> list[str]:
    """Project-relative paths of the candidate tracker templates (T30, D11).

    Derived from :func:`lib.issue_conventions.issue_template_targets` so the
    file names live in one place -- nothing here is hardcoded. Fail-soft: an
    unresolvable configuration yields no candidates instead of aborting the
    sync's drift stages.

    Q1/F-2 (#957): PR templates are intentionally absent -- they are tracked
    in their own sidecar index (``.meta-config/pr-template-index.json``),
    never in this family's baseline.
    """
    try:
        targets = issue_template_targets(agent_meta_root, config or {})
    except (IssueConfigError, OSError):
        return []
    return [target["rel_path"] for target in targets]


def _hashes_path(project_root: Path) -> Path:
    return project_root / GENERATED_FILE_HASHES_DIR / GENERATED_FILE_HASHES_FILE


def _load_hashes(project_root: Path) -> dict[str, str]:
    """Read the hash-store sidecar; {} if absent or malformed (fail-soft,
    same contract as context.py's _load_context_hashes).

    Overlay-aware (#1475): while a dry-run overlay is open, the payload the run
    *would* have stored wins, so a repeated capture chains like a real write
    instead of rebuilding from the unchanged on-disk baseline.
    """
    data = dry_run_pending_json(_hashes_path(project_root))
    if data is None:
        data = load_json_file(_hashes_path(project_root), on_error="default", default={})
    hashes = data.get("hashes") if isinstance(data, dict) else None
    return hashes if isinstance(hashes, dict) else {}


def _save_hashes(project_root: Path, hashes: dict[str, str], dry_run: bool) -> None:
    """Write the hash-store sidecar (no-op in dry_run).

    In ``dry_run`` the payload that *would* be written is recorded in the
    :func:`lib.io.dry_run_overlay` instead of being discarded (#1475), so a
    measuring caller can diff the would-be baseline against the stored one.
    """
    path = _hashes_path(project_root)
    payload = {"version": 1, "hashes": hashes}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if dry_run:
        from .io import record_pending  # noqa: PLC0415 - avoids an import cycle
        record_pending(path, text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, text)


def _allowlist_path(project_root: Path) -> Path:
    return project_root / GENERATED_FILE_HASHES_DIR / DRIFT_ALLOWLIST_FILE


def _load_allowlist_patterns(project_root: Path) -> list[str]:
    """Read .meta-config/drift-allowlist.yaml's `allow-edits` list; []
    if absent or malformed (fail-soft, matching every other optional
    config file in this repo)."""
    data = load_yaml_file(_allowlist_path(project_root), on_error="default", default={})
    patterns = data.get("allow-edits") if isinstance(data, dict) else None
    return [p for p in patterns if isinstance(p, str)] if isinstance(patterns, list) else []


def is_allowlisted(rel_path: str, patterns: list[str]) -> bool:
    """True when rel_path matches any glob pattern in patterns (fnmatch semantics)."""
    return any(fnmatch.fnmatch(rel_path, pattern) for pattern in patterns)


def is_drift_detection_enabled(config: dict) -> bool:
    """True unless project.yaml explicitly sets drift-detection.enabled: false."""
    return bool(config.get("drift-detection", {}).get("enabled", True))


#: Default managed-index filename in a generated directory lives in
#: :mod:`lib.rule_index` and is re-exported here (imported at module top) so the
#: drift reader and the coverage invariant cannot disagree. A provider may
#: declare a different name for one surface (``commands_managed_index``, e.g.
#: Continue's ``.agent-meta-commands-managed``) because that directory is
#: shared with another writer's index (issue #1486: role prompts live in
#: ``.continue/prompts`` under ``.agent-meta-managed``, command renders under
#: ``.agent-meta-commands-managed``).


def _managed_names(
    dir_path: Path,
    extra_index_names: tuple[str, ...] = (),
    index_name: str = MANAGED_INDEX_FILENAME,
) -> set[str]:
    """Union of every managed-index file's entries for dir_path.

    A directory can carry more than one index: the base
    ``.agent-meta-managed`` (rules.py/agents.py), a per-writer sidecar
    (``-mcp``/``-tools``, named by *extra_index_names*), and -- when the
    provider declares one -- a differently named index for the same surface
    (*index_name*, e.g. ``commands_managed_index``). The base index is always
    read: a shared directory may list files in it that a specific writer
    (role prompts, issue #1486) owns.
    """
    names = read_managed_index(dir_path / MANAGED_INDEX_FILENAME)
    if index_name != MANAGED_INDEX_FILENAME:
        names |= read_managed_index(dir_path / index_name)
    for suffix in extra_index_names:
        names |= read_managed_index(dir_path / f"{MANAGED_INDEX_FILENAME}-{suffix}")
    return names


# `<file>.sync-backup-<YYYYmmdd-HHMMSS>` siblings are written by
# backup_drifted_files(), `<file>.user-backup-<...>` ones by
# backup_user_original(). They are ephemeral safety copies, never generated
# artifacts, so they must never enter the tracked hash baseline -- doing so
# would pin them forever (and scan_generated_file_drift would then flag their
# removal as drift).

def is_backup_name(name: str) -> bool:
    """True for a ``.sync-backup-<ts>`` or ``.user-backup-<ts>`` sibling (never managed).

    ``.user-backup-*`` holds an original the user authored (#1742). It never
    parses as a ``.sync-backup`` stamp, so no prune rule ever selects it.
    """
    return ".sync-backup-" in name or ".user-backup-" in name


# The trailing ``.sync-backup-<YYYYmmdd-HHMMSS>`` suffix written by
# backup_drifted_files() above (and its rule-index sibling). Anchored at the
# end of the name so a nested backup-of-a-backup still strips exactly one.
_SYNC_BACKUP_SUFFIX_RE = re.compile(r"\.sync-backup-(\d{8}-\d{6})$")


def _sync_backup_timestamp(name: str) -> Optional[datetime]:
    """Parse the ``YYYYmmdd-HHMMSS`` suffix of a backup *name*; None if absent
    or unparsable (such a name is never a prune candidate -- fail-safe)."""
    match = _SYNC_BACKUP_SUFFIX_RE.search(name)
    if match is None:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d-%H%M%S")
    except ValueError:
        return None


def _sync_backup_source(name: str) -> str:
    """Source identity of a backup *name* (the name with its backup suffix removed)."""
    return _SYNC_BACKUP_SUFFIX_RE.sub("", name)


def select_prunable_sync_backups_with_reasons(
    target_dir: Path,
    max_per_source: int,
    log: Optional[SyncLog] = None,
    max_total: Optional[int] = None,
    project_root: Optional[Path] = None,
    max_age_days: Optional[int] = None,
) -> list[tuple[Path, str]]:
    """Pure selection of the ``*.sync-backup-*`` siblings a prune would delete.

    Returns ``(path, reason)`` pairs where *reason* is one of:

    * ``"count"`` -- at least *max_per_source* newer backups of the same source
      exist (issue #1081),
    * ``"age"`` -- older than *max_age_days* (issue #1270; only checked when
      *max_age_days* is given), the stronger staleness signal wins over a
      simultaneous count match,
    * ``"total"`` -- selected by the per-directory cap *max_total* (#1195).

    This is the single selection implementation; ``select_prunable_sync_backups``
    is a thin path-only wrapper over it (issue #1391).

    Only direct children of *target_dir* are considered, and only names that
    match ``is_backup_name`` with a parsable ``YYYYmmdd-HHMMSS`` suffix.
    A backup is selected when at least *max_per_source* newer backups of the
    same source exist, or (issue #1270, only when *max_age_days* is given) when
    it is older than *max_age_days* -- so a lone stale backup is pruned too,
    while a younger newest backup of every source always survives.

    Shared by :func:`prune_sync_backups` (which deletes the result) and the
    CLI ``--cleanup-preview`` (which only reports it) so the two can never
    silently diverge (advisory parity). Fail-soft: a missing/unlistable dir
    yields ``[]``; a listing error is debug-logged when *log* is given.

    *max_total* (#1195, default None = off) adds a per-directory cap: when more
    than *max_total* backups remain after the per-source pass, the oldest
    non-protected ones are selected too (the newest backup of each source is
    protected, so the remainder may stay above the cap). Only backups that
    ``git check-ignore`` (run in *project_root*) confirms as ignored are added
    by this pass; no git / no *project_root* / not ignored -> left alone.
    """
    if not target_dir.is_dir():
        return []
    try:
        entries = sorted(target_dir.iterdir())
    except OSError as exc:
        if log is not None:
            log.debug(
                "sync-backup-prune",
                f"could not list '{target_dir}': {type(exc).__name__}: {exc}",
            )
        return []

    backups: list[tuple[Path, str, datetime]] = []
    for path in entries:
        if not path.is_file() or not is_backup_name(path.name):
            continue
        stamp = _sync_backup_timestamp(path.name)
        if stamp is None:
            continue
        backups.append((path, _sync_backup_source(path.name), stamp))

    # A zero/negative cap must never delete the newest backup of a source.
    keep = max(max_per_source, 1)
    cutoff = (datetime.now() - timedelta(days=max_age_days)
              if max_age_days is not None else None)
    prunable: list[tuple[Path, str]] = []
    for path, source, stamp in backups:
        newer = sum(
            1 for _other, other_source, other_stamp in backups
            if other_source == source and other_stamp > stamp
        )
        if cutoff is not None and stamp < cutoff:
            prunable.append((path, "age"))
        elif newer >= keep:
            prunable.append((path, "count"))

    if max_total is None or project_root is None:
        return prunable
    chosen = {path for path, _reason in prunable}
    remaining = len(backups) - len(chosen)
    if remaining <= max_total:
        return prunable
    newest: dict[str, tuple[datetime, str]] = {}
    for path, source, stamp in backups:
        newest[source] = max(newest.get(source, (stamp, path.name)), (stamp, path.name))
    for path, source, stamp in sorted(backups, key=lambda b: (b[2], b[0].name)):
        if remaining <= max_total:
            break
        if path in chosen or newest[source] == (stamp, path.name):
            continue
        try:
            rel = path.relative_to(project_root).as_posix()
        except ValueError:
            continue
        result = run_git_check_ignore(rel, str(project_root), "-q")
        if result is None or result.returncode != 0:
            continue
        prunable.append((path, "total"))
        remaining -= 1
    return prunable


def select_prunable_sync_backups(
    target_dir: Path,
    max_per_source: int,
    log: Optional[SyncLog] = None,
    max_total: Optional[int] = None,
    project_root: Optional[Path] = None,
    max_age_days: Optional[int] = None,
) -> list[Path]:
    """Path-only view of :func:`select_prunable_sync_backups_with_reasons`.

    Signature and behaviour are unchanged (issue #1391): existing callers keep
    getting the plain candidate list, in the same order.
    """
    return [
        path for path, _reason in select_prunable_sync_backups_with_reasons(
            target_dir, max_per_source, log, max_total=max_total,
            project_root=project_root, max_age_days=max_age_days,
        )
    ]


def prune_sync_backups(
    target_dir: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    max_age_days: int,
    max_per_source: int,
    max_total: Optional[int] = None,
) -> list[str]:
    """Delete ``*.sync-backup-*`` siblings in *target_dir* per retention policy.

    Only direct children of *target_dir* are considered, and only names that
    match ``is_backup_name`` with a parsable ``YYYYmmdd-HHMMSS`` suffix
    (per the ``backup_drifted_files`` convention). A backup is pruned when at
    least *max_per_source* newer backups of the same source exist (issue #1081,
    count rule) OR when it is older than *max_age_days* (issue #1270, E-09 --
    the OR keeps the dual-threshold accumulation of #1081 from returning while
    still removing stale lone backups). Non-backup names and
    unparsable-timestamp names survive. Recommended default policy (OQ-2):
    ``max_per_source=3``, ``max_age_days=30``; callers pass the values explicitly.

    No-op in ``dry_run`` (returns ``[]``, no filesystem mutation). Fail-soft: a
    per-file ``OSError`` is logged at debug level and iteration continues.
    Returns the pruned project-relative posix paths.
    """
    if dry_run or not target_dir.is_dir():
        return []

    pruned: list[str] = []
    for path in select_prunable_sync_backups(
        target_dir, max_per_source, log, max_total=max_total, project_root=project_root,
        max_age_days=max_age_days,
    ):
        try:
            path.unlink()
        except OSError as exc:
            log.debug(
                "sync-backup-prune",
                f"could not delete '{path.name}': {type(exc).__name__}: {exc}",
            )
            continue
        try:
            pruned.append(path.relative_to(project_root).as_posix())
        except ValueError:
            pruned.append(str(path))
    return pruned


def _adapter_file_for_provider(
    config: dict, provider: str, pc: dict
) -> Optional[str]:
    """Project-relative adapter path when ``per-provider`` topology is active.

    An adapter file is a provider's native context file (e.g. Claude's
    ``CLAUDE.md`` at the project root) — outside the per-provider
    managed-index dirs walked below — so it is opted into the drift baseline
    explicitly. Only ``per-provider`` mode opts in, keeping the default
    ``unified`` baseline byte-identical. Purely key-driven (no provider name).
    """
    if not isinstance(config, dict):
        return None
    adapter_file = pc.get("context_adapter_file")
    if not (isinstance(adapter_file, str) and adapter_file.strip()):
        return None
    from .providers import context_topology

    if context_topology(config, provider) != "per-provider":
        return None
    return adapter_file


def _index_paths(
    dir_path: Path,
    extra_index_names: tuple[str, ...] = (),
    index_name: str = MANAGED_INDEX_FILENAME,
) -> list[Path]:
    """Every index file a managed directory may carry, base index first.

    The base ``.agent-meta-managed`` is always included (a shared directory's
    other writer may own entries there), the provider-declared *index_name*
    only when it differs, and the ``-mcp``/``-tools`` sidecars from
    *extra_index_names*.
    """
    paths = [dir_path / MANAGED_INDEX_FILENAME]
    if index_name != MANAGED_INDEX_FILENAME:
        paths.append(dir_path / index_name)
    paths.extend(
        dir_path / f"{MANAGED_INDEX_FILENAME}-{suffix}" for suffix in extra_index_names
    )
    return paths


def _pending_index_names(
    dir_path: Path,
    extra_index_names: tuple[str, ...] = (),
    index_name: str = MANAGED_INDEX_FILENAME,
) -> set[str]:
    """Index entries the dry run *would* have registered for *dir_path* (#1475).

    Empty when no overlay is open, so the real run's enumeration is untouched.
    Mirrors :func:`_managed_names`' file layout (the base index, a
    provider-declared ``index_name`` and the ``-mcp``/``-tools`` sidecars), but
    reads the overlay instead of disk.
    """
    if not dry_run_pending_writes():
        return set()
    names: set[str] = set()
    for index_path in _index_paths(dir_path, extra_index_names, index_name):
        text = dry_run_pending_text(index_path)
        if isinstance(text, str):
            names |= {line.strip() for line in text.splitlines() if line.strip()}
    return names


def _pending_managed_files(
    dir_path: Path, extra_index_names: tuple[str, ...] = (),
    index_name: str = MANAGED_INDEX_FILENAME,
) -> list[Path]:
    """Files a dry run would create below a *not yet existing* managed dir.

    Only used when the directory itself is absent (#1475/B2): a run that
    creates the whole ``agents_dir``/``rules_dir`` has no on-disk index to
    enumerate, so the overlay is the only source. Managed-index files are
    bookkeeping and never part of the baseline.

    The overlay is *not* taken as a path prefix (#1475 review round 5, N-2):
    a writer may drop an unlisted file beside the managed ones -- the hook
    fallback manifest ``hooks/lib/mcp-deny.json`` is written by ``mcp_deny``
    into a directory whose index never names it, and the write-mode baseline
    therefore never stores it. Taking every pending write below the absent tree
    made check-only over-report exactly that file on a first run. The
    enumeration therefore mirrors the on-disk branch: an entry is a managed file
    only when a (pending) managed index names it, or when it lies below such a
    named directory entry (the created-skill case, #1475/C2).
    """
    pending = dry_run_pending_writes()
    if not pending:
        return []
    try:
        base = dir_path.resolve()
    except OSError:  # pragma: no cover - defensive
        return []
    pending_keys = [
        path for path in pending
        if base in path.parents and not dry_run_pending_removal(path)
    ]
    if not pending_keys:
        return []

    def _resolve(path: Path) -> Optional[Path]:
        try:
            return path.resolve()
        except OSError:  # pragma: no cover - defensive
            return None

    def _collect(
        index_dir: Path, extras: tuple[str, ...], index: str = MANAGED_INDEX_FILENAME,
    ) -> list[Path]:
        out: list[Path] = []
        for name in sorted(_pending_index_names(index_dir, extras, index)):
            if is_backup_name(name):
                continue
            candidate = safe_path(index_dir, name)
            if dry_run_pending_removal(candidate):
                continue
            if dry_run_pending_text(candidate) is not None:
                out.append(candidate)
                continue
            resolved = _resolve(candidate)
            if resolved is None:  # pragma: no cover - defensive
                continue
            # A named DIRECTORY entry whose files the run would create (C2).
            out.extend(path for path in pending_keys if resolved in path.parents)
        return out

    files = _collect(dir_path, tuple(extra_index_names), index_name)
    # One level of nested self-managed subdirectories (hooks/lib/,
    # hooks/release-gates/): same rule as the on-disk branch below, but the
    # index is a pending write instead of a file on disk.
    nested = {
        path.parent for path in pending_keys
        if path.name.startswith(".agent-meta-managed") and path.parent != dir_path
    }
    for child in sorted(nested):
        files.extend(_collect(child, ()))
    return list(dict.fromkeys(files))


def _pending_files_below(path: Path) -> list[Path]:
    """Pending writes strictly below *path* (a would-be created directory).

    A created skill is a DIRECTORY whose only pending write is
    ``<dir>/SKILL.md`` (#1475/C2): the managed index lists the directory name,
    the overlay never holds an entry *at* the directory path, and in a
    tree-less checkout the directory itself does not exist either -- so
    ``is_file()``/``is_dir()`` are both false and the skill would silently stay
    out of the would-be baseline. Unioning the pending writes below the
    candidate models exactly the files the run would create there.
    """
    pending = dry_run_pending_writes()
    if not pending:
        return []
    try:
        base = path.resolve()
    except OSError:  # pragma: no cover - defensive
        return []
    return sorted(
        candidate for candidate in pending
        if base in candidate.parents and not dry_run_pending_removal(candidate)
    )


def _iter_managed_files(
    agent_meta_root: Path, project_root: Path, provider: str, pc: dict,
    config: Optional[dict] = None,
) -> list[Path]:
    """Absolute paths of every file this provider's writers track via a
    .agent-meta-managed index (or its -mcp/-tools sidecars), across
    agents/rules/hooks(+lib+release-gates)/commands/skills/pipeline-details.

    Default literal fallbacks (".claude/hooks" etc.) mirror the same
    established pattern in scan_injection_drift()
    (scripts/lib/external_tools_drift.py) -- correct today because only
    Claude omits these keys from ai-providers.yaml while having the
    capability; any provider without the capability flag never reaches
    the fallback at all.

    Overlay-aware (#1475): while a dry run is being measured the enumeration
    is the *would-be* file set -- the index names the run would register are
    unioned with the on-disk ones (a file the run would CREATE is otherwise
    invisible: the on-disk index is the pre-run one), a would-be content wins
    over the on-disk one, and paths the run would DELETE are dropped. Real
    runs are unaffected (the overlay is empty outside a measuring caller).
    """
    files: list[Path] = []

    from .measure_coverage import managed_dir_specs

    dir_specs: list[tuple[str, list[str], str]] = [
        (dir_rel, list(extra), index_name)
        for dir_rel, extra, index_name in managed_dir_specs(provider, pc)
    ]

    for dir_rel, extra_index_names, index_name in dir_specs:
        dir_path = project_root / dir_rel
        if not dir_path.is_dir():
            # #1475/B2: a dry run may *create* the whole managed directory. The
            # overlay then holds the files, even though there is no directory to
            # enumerate yet.
            files.extend(
                _pending_managed_files(dir_path, tuple(extra_index_names), index_name)
            )
            continue
        names = _managed_names(dir_path, tuple(extra_index_names), index_name)
        # #1475/B2: entries the run would add to the index, so a file it would
        # CREATE enters the would-be baseline. Empty outside an overlay.
        names |= _pending_index_names(dir_path, tuple(extra_index_names), index_name)
        for name in sorted(names):
            if is_backup_name(name):
                continue
            candidate = safe_path(dir_path, name)
            if dry_run_pending_removal(candidate):
                # The run would delete it: it must not enter the would-be set.
                continue
            pending_below = _pending_files_below(candidate)
            if dry_run_pending_text(candidate) is not None:
                # Would-be content for a file the run creates or rewrites.
                files.append(candidate)
            elif candidate.is_file():
                files.append(candidate)
            elif pending_below:
                # #1475/C2: a created skill is a DIRECTORY whose only pending
                # write is <dir>/SKILL.md -- no pending entry exists at the
                # directory path itself, so the is_dir() branch never fires in
                # a tree-less checkout.
                files.extend(pending_below)
            elif candidate.is_dir():
                # Skill-style index entries name a whole subdirectory (e.g.
                # .claude/skills/.agent-meta-managed lists "a2a-delegation-gates",
                # a directory containing SKILL.md and possibly further
                # reference files) rather than a single file -- collect
                # everything inside recursively so drift is caught for all
                # of it, today and as skills grow extra files.
                files.extend(sorted(
                    p for p in candidate.rglob("*")
                    if p.is_file() and not is_backup_name(p.name)
                    and not dry_run_pending_removal(p)
                ))
        # Nested self-managed subdirectories (hooks/lib/, hooks/release-gates/,
        # issue #558) carry their OWN .agent-meta-managed index -- recurse
        # one level to pick those up too (mirrors scan_injection_drift's
        # "child.is_dir() and (child / '.agent-meta-managed').exists()" check).
        for child in sorted(dir_path.iterdir()):
            if child.is_dir() and (child / ".agent-meta-managed").exists():
                nested_names = _managed_names(child) | _pending_index_names(child, ())
                for name in sorted(nested_names):
                    if is_backup_name(name):
                        continue
                    nested_candidate = safe_path(child, name)
                    if dry_run_pending_removal(nested_candidate):
                        continue
                    if (dry_run_pending_text(nested_candidate) is not None
                            or nested_candidate.is_file()):
                        files.append(nested_candidate)

    # PR 4.1 / P26 (E-23): the lazy routing detail file is a generated artifact
    # (sibling of agents_dir). Register it so --check detects drift.
    from .intent_routing import resolve_routing_detail_path
    detail_path = project_root / resolve_routing_detail_path(pc, provider)
    if dry_run_pending_text(detail_path) is not None or detail_path.is_file():
        files.append(detail_path)

    adapter_file = _adapter_file_for_provider(config, provider, pc)
    if adapter_file:
        adapter_path = project_root / adapter_file
        if dry_run_pending_text(adapter_path) is not None or adapter_path.is_file():
            files.append(adapter_path)

    return files


def scan_generated_file_drift(
    agent_meta_root: Path, project_root: Path, config: dict, provider_config: dict,
) -> list[dict]:
    """Compare every active provider's managed files against the stored
    hash baseline. Pure -- no writes, no warnings emitted (the caller,
    the sync_pipeline stage, turns findings into log.warning() calls).

    A file with no stored hash yet (first sync, or newly added to a
    managed index) is never a finding -- there is nothing to compare
    against yet.

    Each finding carries ``pre_text`` -- the pre-overwrite content read
    here. The writers run between this scan and ``resolve_drift_findings``,
    so this snapshot is the only evidence of the user's edit (issue #1081).
    """
    stored_hashes = _load_hashes(project_root)
    allowlist = _load_allowlist_patterns(project_root)
    active_providers = set(get_active_providers(config, provider_config))

    findings: list[dict] = []
    for provider, pc in provider_config.items():
        if provider not in active_providers:
            continue
        for abs_path in _iter_managed_files(agent_meta_root, project_root, provider, pc, config):
            rel_path = abs_path.relative_to(project_root).as_posix()
            stored = stored_hashes.get(rel_path)
            if stored is None:
                continue
            try:
                text = abs_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if content_hash(text) == stored:
                continue
            if is_allowlisted(rel_path, allowlist):
                continue
            findings.append({"path": rel_path, "provider": provider, "pre_text": text})

    resolved_path = project_root / PLATFORM_DEFAULTS_RESOLVED_REL
    stored_resolved = stored_hashes.get(PLATFORM_DEFAULTS_RESOLVED_REL)
    if stored_resolved is not None and resolved_path.is_file():
        try:
            text = resolved_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = None
        if text is not None and content_hash(text) != stored_resolved \
                and not is_allowlisted(PLATFORM_DEFAULTS_RESOLVED_REL, allowlist):
            findings.append({
                "path": PLATFORM_DEFAULTS_RESOLVED_REL,
                "provider": "platform-defaults",
                "pre_text": text,
            })

    # #1188 T25 (D11/K-14): the generated issue-label documentation is written
    # at the project root, outside every managed-index tree -- registered
    # explicitly like the platform-defaults snapshot above.
    labels_doc_path = project_root / ISSUE_LABELS_DOC_REL
    stored_labels_doc = stored_hashes.get(ISSUE_LABELS_DOC_REL)
    if stored_labels_doc is not None and labels_doc_path.is_file():
        try:
            text = labels_doc_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = None
        if text is not None and content_hash(text) != stored_labels_doc \
                and not is_allowlisted(ISSUE_LABELS_DOC_REL, allowlist):
            findings.append({
                "path": ISSUE_LABELS_DOC_REL,
                "provider": "issue-labels",
                "pre_text": text,
            })

    # #1188 T30 (D11/K-15): the optional tracker templates are root-level
    # generated files too -- registered explicitly like the doc above. Only a
    # path that already has a stored hash is compared, so a handwritten
    # template the sync never owned is not reported.
    # Q1/F-2 (#957): PR templates are deliberately NOT listed here. They have
    # their own sidecar index (.meta-config/pr-template-index.json, IC-12);
    # generated-file-hashes.json stays reserved for the issue family.
    for rel_path in issue_template_rel_paths(agent_meta_root, config):
        stored = stored_hashes.get(rel_path)
        if stored is None:
            continue
        candidate = project_root / rel_path
        if not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if content_hash(text) == stored:
            continue
        if is_allowlisted(rel_path, allowlist):
            continue
        findings.append({
            "path": rel_path,
            "provider": "issue-templates",
            "pre_text": text,
        })

    return findings


def resolve_drift_findings(
    findings: list[dict], project_root: Path, log: SyncLog, dry_run: bool,
    written_paths: Optional[set[str]] = None,
) -> list[dict]:
    """Decide which scan findings are real manual edits, AFTER the writers ran.

    A finding is real when either

    * the on-disk content no longer equals the ``pre_text`` the scan captured
      (the writers overwrote the user's edit), or
    * the content is unchanged but no writer handled the path in this run
      (``written_paths`` does not contain it) -- the file is a managed-index
      entry no writer regenerates, so the manual edit is still on disk and
      must be backed up/warned about instead of being silently blessed into
      the hash baseline.

    When disk still equals ``pre_text`` *and* the path was handled by a writer,
    the writer confirmed the file already holds the generated content: the
    hash baseline was merely stale -- no backup, no warning, just a note
    (issue #1081). ``written_paths=None`` preserves the pre-advisory behaviour
    (treat every unchanged finding as stale) for direct callers/tests; the
    pipeline always passes the tracked set. Each returned finding carries
    ``overwritten`` so the caller can word its warning accurately.

    ``dry_run`` cannot observe the post-write state (nothing is written), so
    every finding is returned unchanged and the caller still reports it.
    An unreadable file stays a finding (fail-safe: it cannot prove that no
    edit was overwritten).
    """
    if dry_run:
        return list(findings)
    real: list[dict] = []
    for finding in findings:
        rel_path = finding.get("path")
        if not rel_path:
            continue
        try:
            current = (project_root / rel_path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            finding["overwritten"] = True
            real.append(finding)
            continue
        if current != finding.get("pre_text"):
            finding["overwritten"] = True
            real.append(finding)
            continue
        handled = written_paths is None or rel_path in written_paths
        finding["overwritten"] = False
        if handled:
            log.note(
                "generated-file-drift",
                f"{rel_path}: stale hash baseline (disk equals generated) - baseline refreshed",
            )
            continue
        # Changed since the stored baseline, yet no writer touched it: a real
        # manual edit the sync did not overwrite. Warn + back it up.
        real.append(finding)
    return real



def _latest_backup_with_content(target: Path, content: str) -> Optional[Path]:
    """Newest ``<target>.sync-backup-*`` sibling iff its text equals *content*.

    Fail-safe: any read/list problem -> None (the caller then writes a backup).
    """
    try:
        stamped = [
            (stamp, p) for p in target.parent.glob(f"{glob.escape(target.name)}.sync-backup-*")
            if (stamp := _sync_backup_timestamp(p.name)) is not None
            and _sync_backup_source(p.name) == target.name
        ]
        if not stamped:
            return None
        latest = max(stamped, key=lambda item: (item[0], item[1].name))[1]
        return latest if latest.read_text(encoding="utf-8") == content else None
    except (OSError, UnicodeDecodeError):
        return None


def backup_drifted_files(
    findings: list[dict], project_root: Path, log: SyncLog, dry_run: bool = False,
) -> list[str]:
    """Write a `<file>.sync-backup-<YYYYmmdd-HHMMSS>` sibling for every
    finding, containing exactly the drifted (pre-overwrite) content. The
    scan-captured ``pre_text`` wins over the on-disk content, because the
    writers have already overwritten the user's edit when this runs
    (issue #1081); findings without ``pre_text`` fall back to reading the
    file. One timestamp per invocation, so every backup written by the
    same sync shares the same suffix (mirrors context.py's
    _backup_context_file).

    Fail-soft: a file that cannot be read, or whose backup cannot be
    written, is logged at debug level and skipped -- matching this
    module's optional-config/optional-sidecar style. In dry_run nothing is
    written, but the would-be backup paths are still returned so the
    caller can surface them in its warnings. Returns the project-relative
    posix paths of the backups.
    """
    if not findings:
        return []

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backups: list[str] = []
    for finding in findings:
        rel_path = finding.get("path")
        if not rel_path:
            continue
        target = project_root / rel_path
        existing_content = finding.get("pre_text")
        if existing_content is None:
            try:
                existing_content = target.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                log.debug(
                    "generated-file-drift",
                    f"could not read '{rel_path}' for backup: {type(exc).__name__}: {exc}",
                )
                continue
        latest = _latest_backup_with_content(target, existing_content)
        if latest is not None:
            # Same content as the newest backup of this source: reuse it (#1195).
            try:
                backups.append(latest.relative_to(project_root).as_posix())
            except ValueError:
                backups.append(str(latest))
            continue
        backup = target.with_name(f"{target.name}.sync-backup-{ts}")
        if not dry_run:
            try:
                backup.write_text(existing_content, encoding="utf-8")
            except OSError as exc:
                log.debug(
                    "generated-file-drift",
                    f"could not write backup for '{rel_path}': {type(exc).__name__}: {exc}",
                )
                continue
        try:
            backups.append(backup.relative_to(project_root).as_posix())
        except ValueError:
            backups.append(str(backup))
    return backups


def capture_generated_file_hashes(
    agent_meta_root: Path, project_root: Path, config: dict, provider_config: dict, dry_run: bool,
) -> dict[str, str]:
    """Recompute and persist the complete hash baseline from the CURRENT
    on-disk state of every active provider's managed files. Called once,
    at the very end of the sync pipeline, after every writer has run --
    the on-disk content at this point is exactly what the next sync's
    scan_generated_file_drift() call should compare against.

    Returns the computed ``{rel_path: hash}`` mapping (#1475): the value is
    what *would* be stored, so a measuring caller can compare it against the
    persisted baseline without writing. Existing callers rely on the write
    side effect and may ignore the return value; a ``dry_run`` call persists
    nothing and returns the same mapping, which is how the rebaseline
    check-only sync measures the would-be generated state.
    """
    active_providers = set(get_active_providers(config, provider_config))
    previous_hashes = _load_hashes(project_root)
    hashes: dict[str, str] = {}
    for provider, pc in provider_config.items():
        if provider not in active_providers:
            continue
        for abs_path in _iter_managed_files(agent_meta_root, project_root, provider, pc, config):
            if dry_run and dry_run_pending_removal(abs_path):
                # The run would delete it: it must leave the baseline (#1475).
                continue
            rel_path = abs_path.relative_to(project_root).as_posix()
            # #1475: in a dry run the content on disk is still the pre-sync
            # state; the pending text is what the write would have produced.
            text = dry_run_pending_text(abs_path) if dry_run else None
            if text is None:
                try:
                    text = abs_path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    if rel_path in previous_hashes:
                        hashes[rel_path] = previous_hashes[rel_path]
                    continue
            hashes[rel_path] = content_hash(text)
    resolved_path = project_root / PLATFORM_DEFAULTS_RESOLVED_REL
    resolved_text = (dry_run_pending_text(resolved_path) if dry_run else None)
    if resolved_text is not None:
        hashes[PLATFORM_DEFAULTS_RESOLVED_REL] = content_hash(resolved_text)
    elif resolved_path.is_file() and not (dry_run and dry_run_pending_removal(resolved_path)):
        try:
            resolved_text = resolved_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            if PLATFORM_DEFAULTS_RESOLVED_REL in previous_hashes:
                hashes[PLATFORM_DEFAULTS_RESOLVED_REL] = previous_hashes[PLATFORM_DEFAULTS_RESOLVED_REL]
        else:
            hashes[PLATFORM_DEFAULTS_RESOLVED_REL] = content_hash(resolved_text)
    labels_doc_path = project_root / ISSUE_LABELS_DOC_REL
    labels_text = dry_run_pending_text(labels_doc_path) if dry_run else None
    if labels_text is not None:
        hashes[ISSUE_LABELS_DOC_REL] = content_hash(labels_text)
    elif labels_doc_path.is_file() and not (dry_run and dry_run_pending_removal(labels_doc_path)):
        try:
            labels_text = labels_doc_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            if ISSUE_LABELS_DOC_REL in previous_hashes:
                hashes[ISSUE_LABELS_DOC_REL] = previous_hashes[ISSUE_LABELS_DOC_REL]
        else:
            hashes[ISSUE_LABELS_DOC_REL] = content_hash(labels_text)
    # #1188 T30 (D11/K-15): every existing candidate tracker template enters
    # the baseline -- ownership-gated, so an unmarked handwritten template is
    # never blessed as generated. Ownership is IC-7: the marker decides, plus
    # an already-stored entry (a template that lost its marker must stay
    # detectable as drift instead of silently dropping out of the baseline).
    # Q1/F-2 (#957): PR templates are deliberately NOT captured here; their
    # drift baseline is the dedicated sidecar index (IC-12, PR writer stage).
    for rel_path in issue_template_rel_paths(agent_meta_root, config):
        candidate = project_root / rel_path
        if dry_run and dry_run_pending_removal(candidate):
            # The run would delete the template: it must leave the baseline.
            continue
        pending = dry_run_pending_text(candidate) if dry_run else None
        if pending is not None:
            # The only writer that records a pending value for a *template*
            # candidate is this pipeline's own ``write_issue_templates``
            # (#1475/C4), which renders exactly the marked content -- so
            # ownership is settled the same way the marker decides it, without
            # re-reading a file that does not exist yet.
            hashes[rel_path] = content_hash(pending)
            continue
        if not candidate.is_file():
            continue
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if carries_generated_marker(text) or rel_path in previous_hashes:
            hashes[rel_path] = content_hash(text)
    _save_hashes(project_root, hashes, dry_run)
    return hashes


# ---------------------------------------------------------------------------
# Path migration (SPEC-PROVIDER-AUDIT-OPENCODE-V2-2026-09-30, Task 11; H-2,
# ADR-9). Backup-first managed delete + ordered
# write-new -> verify -> backup-old -> remove-old, plus the net-zero-aware
# final-content diff. Every helper is provider-agnostic: it reads managed
# markers / index entries and config path values, never a provider name.
# ---------------------------------------------------------------------------

_MANAGED_MARKERS = (
    "agent-meta:managed-begin",
    "agent-meta:bootstrap-begin",
    # Canonical simple-annotation sentinel emitted by writers that don't use the
    # block markers: isolation.py's Gemini TOML policy / Continue soft rule
    # (`# agent-meta managed — do not edit manually` / HTML-comment variant),
    # isolation state files and hooks.py's `_agent-meta` provenance key.
    # Deliberately the FULL sentence, not the bare prefix "agent-meta managed":
    # is_managed_artifact() also gates the destructive backup+delete / migrate
    # path (remove_managed_artifact / migrate_managed_artifact), so a loose
    # substring would let any user file merely *mentioning* the phrase be
    # deleted. A narrow marker keeps the destructive guard narrow (issue #802).
    "agent-meta managed — do not edit manually",
)

#: A managed marker only counts in its real position: at the start of a line
#: (after optional comment syntax). A user file that merely *mentions* the
#: marker in prose is not agent-meta's product -- and this predicate gates the
#: destructive delete/migrate path (issue #1593).
_MANAGED_MARKER_LINE = re.compile(
    r"^\s*(?:<!--|#|//|;)\s*(?:"
    + "|".join(re.escape(marker) for marker in _MANAGED_MARKERS[:2])
    + r")"
)
#: The provenance sentence is also written as a structured value (JSON/TOML
#: state files: ``"_agent-meta": "agent-meta managed — do not edit manually"``),
#: so a quoted value under a key is an accepted position too.
_MANAGED_PROVENANCE_VALUE = re.compile(
    r"\"[\w-]+\"\s*:\s*\"" + re.escape(_MANAGED_MARKERS[2]) + r"\""
)
#: TOML/INI comment form of the provenance sentence.
_MANAGED_PROVENANCE_COMMENT = re.compile(
    r"^\s*(?:#|//|;|<!--)\s*" + re.escape(_MANAGED_MARKERS[2])
)


def _carries_managed_marker(content: str) -> bool:
    """True when *content* carries a managed marker in a real marker position."""
    for line in content.splitlines():
        if (_MANAGED_MARKER_LINE.match(line)
                or _MANAGED_PROVENANCE_COMMENT.match(line)
                or _MANAGED_PROVENANCE_VALUE.search(line)):
            return True
    return False


def is_managed_artifact(path: Path) -> bool:
    """True when *path* is an agent-meta-managed artifact.

    Two signals, either sufficient:

    A. the file content carries an agent-meta managed marker (the HTML comment
       form or the ``# agent-meta:managed-begin`` YAML-comment form);
    B. the file's basename is listed in a sibling ``.agent-meta-managed``
       (or ``-mcp``/``-tools``) index.

    A missing, foreign or unreadable file returns ``False`` — user content is
    never assumed managed.
    """
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    if _carries_managed_marker(content):
        return True
    if not path.parent.is_dir():
        return False
    return path.name in _managed_names(path.parent, ("mcp", "tools"))


def write_sync_backup(target: Path, ts: Optional[str] = None) -> Optional[Path]:
    """Write a byte-exact ``<name>.sync-backup-<ts>`` sibling of *target*.

    One timestamp per call (pass *ts* to share it across a whole migration
    batch). Returns the backup path, or ``None`` when the target cannot be
    read or the backup cannot be written (fail-soft, mirrors
    ``backup_drifted_files``).
    """
    stamp = ts or datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        payload = target.read_bytes()
    except OSError:
        return None
    backup = target.with_name(f"{target.name}.sync-backup-{stamp}")
    try:
        backup.write_bytes(payload)
    except OSError:
        return None
    return backup


# Upper bound for the collision scan in backup_user_original. Every existing
# ``.user-backup-<stamp>`` sibling of the same file advances the stamp by one
# second; 3600 attempts cannot realistically be exhausted.
_BACKUP_COLLISION_ATTEMPTS = 3600


def _write_new_file(path: Path, payload: bytes) -> None:
    """Create *path* exclusively; a failed write leaves no partial file."""
    with path.open("xb") as handle:
        try:
            handle.write(payload)
            handle.flush()
        except BaseException:
            path.unlink(missing_ok=True)
            raise


def backup_user_original(
    target_path: Path, rel_out: str, log: SyncLog, dry_run: bool, *, label: str
) -> bool:
    """Back up a possibly user-authored file before the sync replaces or deletes it.

    Writes a byte-exact ``<file>.user-backup-<YYYYmmdd-HHMMSS>`` sibling, which
    is never pruned (#1742). *label* is the log prefix.

    The stamp advances second by second until a name is free; a sibling that
    already holds the same bytes is accepted as the backup. An existing sibling
    is never overwritten.

    Returns ``True`` when the content is backed up (``dry_run``: announced),
    ``False`` when it is not -- the caller must then keep the file. Never raises.
    """
    try:
        payload = target_path.read_bytes()
    except OSError as exc:
        log.warning(
            f"{label}: could not write backup of '{rel_out}': file is unreadable "
            f"({type(exc).__name__}: {exc})"
        )
        return False

    base = datetime.now()  # noqa: DTZ005
    for offset in range(_BACKUP_COLLISION_ATTEMPTS):
        stamp = (base + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S")
        backup = target_path.with_name(f"{target_path.name}.user-backup-{stamp}")
        try:
            if backup.read_bytes() != payload:
                continue
        except FileNotFoundError:
            if not dry_run:
                try:
                    _write_new_file(backup, payload)
                except FileExistsError:
                    continue  # dangling symlink or concurrent sync: name is taken
                except OSError as exc:
                    log.warning(
                        f"{label}: could not write backup '{backup.name}' of "
                        f"'{rel_out}' ({type(exc).__name__}: {exc})"
                    )
                    return False
        except OSError:
            continue  # unreadable sibling: taken, never overwritten
        break
    else:
        log.warning(f"{label}: could not write backup of '{rel_out}': no free backup name")
        return False

    note = f"{label}: '{rel_out}' is not proven to be generated by agent-meta (may be project-owned)."
    if dry_run:
        log.warning(
            f"{note} It would be backed up to {backup.name} before the sync "
            f"changes it — review and merge any wanted changes."
        )
    else:
        log.warning(
            f"{note} Backup written to {backup.name} before the sync changes "
            f"it — review and merge any wanted changes."
        )
    return True


#: One wording for ``--help`` and every "file was kept" warning (#1742).
FORCE_USER_FILES_NOTICE: str = (
    "--force-user-files is only for explicit user approval; agents must ask the "
    "user first. Prefer running sync in a terminal and answering the prompt."
)


def _is_interactive() -> bool:
    """True when a question can be shown on stderr and answered on stdin."""
    try:
        return all(s is not None and s.isatty() for s in (sys.stdin, sys.stderr))
    except ValueError:  # closed stream
        return False


def confirm_destructive(question: str, log: SyncLog, dry_run: bool) -> bool:
    """Ask before a user file is destroyed; anything but a clear yes keeps it.

    ``--force-user-files`` answers yes. A dry run and a run without a terminal
    never ask and keep the file. Never raises; Ctrl-C only means no.
    """
    if log.force_user_files:
        return True
    if dry_run:
        log.warning(f"would ask: {question}")
        return False
    if not _is_interactive():
        return False
    try:
        print(f"{question} [j/N] ", end="", file=sys.stderr, flush=True)
        answer = input()
    except (EOFError, KeyboardInterrupt, OSError, ValueError):
        return False
    return answer.strip().lower() in ("j", "ja", "y", "yes")


#: :func:`may_overwrite_user_file`: approved although no backup exists.
UNSAVED: str = "unsaved"


def may_overwrite_user_file(
    target_path: Path, rel_out: str, log: SyncLog, dry_run: bool, *, label: str
) -> "str | None":
    """Back up a user file; without a backup only explicit approval overwrites it.

    Returns ``None`` when the file must be kept, ``UNSAVED`` when it may be
    overwritten without a backup (the caller reports that after the write),
    else ``"backed-up"``.
    """
    if backup_user_original(target_path, rel_out, log, dry_run, label=label):
        return "backed-up"
    if confirm_destructive(f"{rel_out} ohne Sicherung überschreiben?", log, dry_run):
        return UNSAVED
    log.warning(
        f"{label}: '{rel_out}' was kept because it could not be backed up. "
        f"{FORCE_USER_FILES_NOTICE}"
    )
    return None


def log_unsaved_overwrite(rel_out: str, log: SyncLog, dry_run: bool, *, label: str) -> None:
    """Report an overwrite without backup; call only after the write succeeded."""
    verb = "würde ohne Sicherung überschrieben" if dry_run else "ohne Sicherung überschrieben"
    log.warning(f"{label}: '{rel_out}' {verb}")


def _project_rel(path: Path, project_root: Path) -> str:
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return str(path)


def remove_managed_artifact(
    target: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool = False,
    ts: Optional[str] = None,
    verify=None,
) -> dict:
    """Backup-first managed delete (H-2 / ADR-9).

    A user-authored file (no managed marker / index entry) is NEVER deleted —
    it is left in place and a WARNING is logged. A managed file is backed up
    byte-exactly *before* it is removed, so the backup restores the exact
    pre-delete bytes. In ``dry_run`` nothing is written: ``removed`` stays
    ``False`` while ``would_remove`` records the intent.

    ``verify`` is an optional predicate ``verify(target) -> bool``: the delete
    is deferred when it does not return exactly ``True`` (design §6.2 step 2,
    "verify new before removing old"). The default ``None`` keeps the historical
    managed-marker guard as the only gate.
    """
    rel = _project_rel(target, project_root)
    result = {
        "path": rel,
        "removed": False,
        "would_remove": False,
        "backup": None,
        "reason": "absent",
    }
    if not target.is_file():
        return result
    if not is_managed_artifact(target):
        log.warning(f"{rel}: not agent-meta managed — user-authored file left in place")
        result["reason"] = "user-authored"
        return result
    if verify is not None:
        try:
            verdict = verify(target)
        except Exception as exc:  # noqa: BLE001 - a verifier error defers the removal, never propagates
            verdict = f"{type(exc).__name__}: {exc}"
        if verdict is not True:
            log.warning(f"{rel}: verify deferred removal ({verdict!r}) — file left in place")
            result["reason"] = "verify-deferred"
            return result
    result["would_remove"] = True
    if dry_run:
        result["reason"] = "managed"
        return result
    backup = write_sync_backup(target, ts=ts)
    if backup is None:
        log.warning(f"{rel}: could not write .sync-backup sibling — file left in place")
        result["would_remove"] = False
        result["reason"] = "backup-failed"
        return result
    try:
        target.unlink()
    except OSError as exc:
        log.warning(f"{rel}: could not remove managed artifact: {type(exc).__name__}: {exc}")
        result["reason"] = "remove-failed"
        return result
    result["removed"] = True
    result["backup"] = _project_rel(backup, project_root)
    result["reason"] = "managed"
    return result


def _verify_planned(verify, path: Path, payload: Optional[bytes], dry_run: bool):
    """Run *verify* against what the run would leave at *path*.

    In a dry run the new artifact is never written, so verifying *path*
    directly would always fail on a fresh migration. The planned payload is
    materialised in a throw-away temp file (same suffix, so suffix-driven
    verifiers dispatch identically) and removed again -- nothing is written
    inside the project tree.
    """
    if not dry_run or path.exists() or payload is None:
        return verify(path)
    fd, tmp_name = tempfile.mkstemp(suffix=path.suffix)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        return verify(Path(tmp_name))
    finally:
        try:
            Path(tmp_name).unlink()
        except OSError:
            pass


def migrate_managed_artifact(
    old_path: Path,
    new_path: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool = False,
    verify=None,
    ts: Optional[str] = None,
) -> dict:
    """Ordered path migration: write-new -> verify -> backup-old -> remove-old.

    Config-independent primitive used by the discovery migration driver. The
    new artifact is written first (bytes copied from the managed old artifact
    when the new path is still empty), then verified — ``verify(new_path)`` is
    an optional predicate whose verdict must be exactly ``True`` to continue.
    Only after verification succeeds is the old artifact backed up
    byte-exactly and removed. A user-authored old artifact is left untouched
    (data-loss guard).

    Returns a result dict; ``status`` is one of ``no-old``,
    ``user-authored``, ``read-failed``, ``write-failed``, ``verify-failed``,
    ``backup-failed``, ``remove-failed``, ``migrated`` or ``would-migrate``.
    """
    old_rel = _project_rel(old_path, project_root)
    new_rel = _project_rel(new_path, project_root)
    result = {"old": old_rel, "new": new_rel, "status": "no-old", "backup": None}
    if not old_path.is_file():
        return result
    if not is_managed_artifact(old_path):
        log.warning(
            f"{old_rel}: not agent-meta managed — user-authored file left in place "
            f"(no migration to {new_rel})"
        )
        result["status"] = "user-authored"
        return result

    # 1. write new.
    payload: Optional[bytes] = None
    if not new_path.exists():
        try:
            payload = old_path.read_bytes()
        except OSError as exc:
            log.warning(f"{old_rel}: could not read for migration: {type(exc).__name__}: {exc}")
            result["status"] = "read-failed"
            return result
        if not dry_run:
            new_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                new_path.write_bytes(payload)
            except OSError as exc:
                log.warning(f"{new_rel}: could not write migrated artifact: {type(exc).__name__}: {exc}")
                result["status"] = "write-failed"
                return result

    # 2. verify new before anything is removed.
    if verify is not None:
        try:
            verdict = _verify_planned(verify, new_path, payload, dry_run)
        except Exception as exc:  # noqa: BLE001 - any verifier error aborts the removal
            verdict = f"{type(exc).__name__}: {exc}"
        if verdict is not True:
            log.warning(f"{new_rel}: verification failed ({verdict!r}) — old artifact kept")
            result["status"] = "verify-failed"
            return result

    # 3. backup old + 4. remove old (backup-first).
    if dry_run:
        result["status"] = "would-migrate"
        return result
    backup = write_sync_backup(old_path, ts=ts)
    if backup is None:
        log.warning(f"{old_rel}: could not write .sync-backup sibling — old artifact left in place")
        result["status"] = "backup-failed"
        return result
    try:
        old_path.unlink()
    except OSError as exc:
        log.warning(f"{old_rel}: could not remove migrated artifact: {type(exc).__name__}: {exc}")
        result["status"] = "remove-failed"
        result["backup"] = _project_rel(backup, project_root)
        return result
    result["backup"] = _project_rel(backup, project_root)
    result["status"] = "migrated"
    return result


def final_content_diff(project_root: Path, final_contents: dict) -> list[str]:
    """Project-relative paths whose FINAL content differs from the on-disk bytes.

    "Final-content diff" (design §6.3): a pending-write computation must
    reflect the end state of a sync, not its intermediate writes. A file whose
    final content equals its current content is clean even when an intermediate
    step would have changed it (net-zero == clean). *final_contents* maps
    project-relative posix paths to ``str`` (utf-8) or ``bytes``.
    """
    changed: list[str] = []
    for rel_path, content in final_contents.items():
        desired = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        try:
            current = (project_root / rel_path).read_bytes()
        except OSError:
            current = None
        if current != desired:
            changed.append(rel_path)
    return changed


# Optional `kind` values a migration entry may carry; anything else degrades to
# the conservative single-file behaviour.
_MIGRATION_KINDS = ("dir", "file")


def _normalize_migration_entry(raw) -> Optional[dict]:
    """One normalized ``{"remove": <rel>, "kind": <dir|file>}`` entry or None."""
    if not isinstance(raw, dict):
        return None
    remove = raw.get("remove")
    if not (isinstance(remove, str) and remove.strip()):
        return None
    kind = raw.get("kind", "file")
    if kind not in _MIGRATION_KINDS:
        kind = "file"
    return {"remove": remove.strip(), "kind": kind}


def _normalize_migration_spec(raw) -> Optional[dict]:
    """Normalize one provider's map value to ``{"requires-flag", "removals"}``.

    Accepts both documented shapes (data contract, config/provider-migrations.yaml):
    a bare sequence of entries (default-on, no flag) and a mapping with an
    optional ``requires-flag`` string plus a ``removals`` sequence. Anything
    malformed degrades to ``None`` (fail-soft, like every optional sidecar here).
    """
    if isinstance(raw, list):
        entries = [_normalize_migration_entry(item) for item in raw]
        removals = [entry for entry in entries if entry is not None]
        return {"requires-flag": None, "removals": removals} if removals else None
    if not isinstance(raw, dict):
        return None
    flag = raw.get("requires-flag")
    flag = flag.strip() if isinstance(flag, str) and flag.strip() else None
    raw_removals = raw.get("removals")
    if not isinstance(raw_removals, list):
        return None
    entries = [_normalize_migration_entry(item) for item in raw_removals]
    removals = [entry for entry in entries if entry is not None]
    if not removals:
        return None
    return {"requires-flag": flag, "removals": removals}


def load_provider_migrations(config_dir: Path) -> dict[str, dict]:
    """Read ``config/provider-migrations.yaml`` into a normalized dict.

    Returns ``{provider: {"requires-flag": str|None, "removals": [...]}}``; ``{}``
    when the file is absent or malformed (fail-soft — a project without the map
    simply migrates nothing). Purely data-driven: the provider key is a lookup
    key, never a branch condition.
    """
    data = load_yaml_file(config_dir / "provider-migrations.yaml", on_error="default", default={})
    migrations = data.get("migrations") if isinstance(data, dict) else None
    if not isinstance(migrations, dict):
        return {}
    normalized: dict[str, dict] = {}
    for provider, raw in migrations.items():
        if not isinstance(provider, str):
            continue
        spec = _normalize_migration_spec(raw)
        if spec is not None:
            normalized[provider] = spec
    return normalized

