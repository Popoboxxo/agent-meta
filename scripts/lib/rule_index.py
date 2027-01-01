"""Shared managed-index helpers for provider rule-file write loops.

Multiple independent registries (``mcp.py``, ``external_tools.py``) each write
their own ``<prefix>*.md`` rule files into a provider's rules_dir and need to
detect and delete stale files once a server/tool becomes inactive or is
removed from its registry. This module centralizes that read/diff/cleanup/
write pattern so each registry module only supplies its own index filename,
glob prefix and the set of filenames it actually wrote this run — mirrors the
pattern already used by ``rules.py::sync_rules()`` for the ``rules/`` layer,
kept as a separate, independent index per caller so the write loops never
clash over the same index file.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .io import safe_path
from .log import SyncLog

ContentPredicate = Callable[[Path, str], bool]
# (path, file_text) -> True iff the file carries agent-meta provenance.

#: Default managed-index filename inside a generated directory. A writer may
#: declare a different name for its surface (``commands_managed_index``, e.g.
#: Continue's ``.agent-meta-commands-managed``, issue #1486); the drift
#: baseline always unions the base index on top so a shared directory keeps
#: the other writer's entries.
MANAGED_INDEX_FILENAME = ".agent-meta-managed"


def _relative_posix(path: Path, project_root: Path) -> str:
    """Project-relative posix form of *path*; falls back to str() if outside."""
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return str(path)


def read_managed_index(index_path: Path) -> set[str]:
    """Read a newline-delimited managed-index file. Empty set if missing.

    Deliberately disk-only, even while a dry-run overlay is open: the index a
    writer *would* replace is not the index it *reads* (every caller bootstraps
    before it writes), and keeping the read on disk leaves ``sync.py --check``
    byte-identical to the pre-#1475 behaviour.
    """
    if not index_path.exists():
        return set()
    return {
        line.strip()
        for line in index_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def bootstrap_previously_managed(
    target_dir: Path,
    index_path: Path,
    glob_pattern: str,
    content_marker: Optional[str] = None,
    content_predicate: Optional[ContentPredicate] = None,
) -> set[str]:
    """Determine the 'previously managed' set for a stale-cleanup diff.

    Index-first: if the index exists and is readable, its contents win — even
    when empty (an empty index is a deliberate "nothing is managed" state and
    must never be widened by a predicate). If the index is absent or
    unreadable, falls back to globbing ``glob_pattern`` in ``target_dir`` and
    adopts only matches that carry provenance.

    content_marker: when the glob prefix isn't exclusive to this caller (e.g.
    ``mcp-*.md`` also matches an unrelated, manually-authored rule like
    ``mcp-guardrails.md``), pass a string that's only ever present in content
    this caller itself generates (its footer/attribution line) — glob matches
    without it are left alone instead of being swept as false-positive stale
    files.

    content_predicate: ``(path, file_text) -> bool`` provenance check. When
    supplied, only matches for which it returns True are adopted (in addition
    to ``content_marker`` matches). With neither a predicate nor a marker, an
    absent index adopts **nothing** (fail-closed) — a missing index must never
    degrade into a "delete everything unexpected" fallback.

    ``OSError`` / ``UnicodeDecodeError`` while reading a candidate file is
    treated as "no provenance" (never adopted). An unreadable index is also
    handled here (fail-closed predicate bootstrap); the caller may emit its
    own warning via ``read_managed_index``.
    """
    if index_path.exists():
        try:
            return read_managed_index(index_path)
        except (OSError, UnicodeDecodeError):
            # Corrupt/unreadable index: fall through to the fail-closed
            # predicate/marker bootstrap instead of propagating or deleting all.
            pass
    if not target_dir.is_dir():
        return set()
    candidates = target_dir.glob(glob_pattern)
    if content_marker is None and content_predicate is None:
        return set()
    result: set[str] = set()
    for p in candidates:
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if content_predicate is not None:
            try:
                if content_predicate(p, text):
                    result.add(p.name)
                    continue
            except (OSError, UnicodeDecodeError):
                continue
        if content_marker is not None and content_marker in text:
            result.add(p.name)
    return result


def cleanup_stale_managed_files(
    target_dir: Path,
    project_root: Path,
    previously_managed: set[str],
    now_managed: set[str],
    log: SyncLog,
    dry_run: bool,
    reason: str,
    backup: bool = False,
) -> list[str]:
    """Delete files present in ``previously_managed`` but not in ``now_managed``.

    With ``backup=True`` a ``<name>.sync-backup-<YYYYmmdd-HHMMSS>`` sibling is
    written (one timestamp per invocation) *before* the unlink, containing the
    pre-delete content **byte-exactly** (``read_bytes``/``write_bytes``, so
    CRLF/BOM/encoding are preserved). If the backup cannot be read/written, the
    file's unlink is skipped and a warning is logged, so one bad file cannot
    abort the sync.

    Fail-soft per file (IC-01): an ``OSError`` on the unlink itself is logged
    as a warning and iteration continues — the remaining stale files are still
    processed, one undeletable file never aborts the sync.

    Returns the project-relative posix paths of the backups (written backups,
    or the would-be paths in ``dry_run``). Empty when ``backup=False``. The
    change from ``None`` to ``list[str]`` is backward compatible: existing
    callers ignore the result.
    """
    backups: list[str] = []
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    for stale_name in sorted(previously_managed - now_managed):
        stale_path = safe_path(target_dir, stale_name)
        if not stale_path.exists():
            continue
        rel = _relative_posix(stale_path, project_root)
        # Basename: with_name() rejects an entry like ``a/b.md``.
        backup_path = stale_path.with_name(f"{Path(stale_name).name}.sync-backup-{ts}")
        if dry_run:
            # #1475: a dry run must model the removal, not only the writes --
            # otherwise the would-be state still contains a file the run would
            # delete, and a measuring caller cannot report the deletion.
            from .io import record_pending_removal  # noqa: PLC0415 - cycle

            record_pending_removal(stale_path)
            log.action("DELETE", rel, reason)
            if backup:
                backups.append(_relative_posix(backup_path, project_root))
            continue
        if backup:
            try:
                existing_bytes = stale_path.read_bytes()
            except OSError as exc:
                log.warning(
                    f"managed-index: could not read '{rel}' for backup: "
                    f"{type(exc).__name__}: {exc} — unlink skipped"
                )
                continue
            try:
                backup_path.write_bytes(existing_bytes)
            except OSError as exc:
                log.warning(
                    f"managed-index: could not write backup for '{rel}': "
                    f"{type(exc).__name__}: {exc} — unlink skipped"
                )
                continue
            backups.append(_relative_posix(backup_path, project_root))
        try:
            stale_path.unlink()
        except OSError as exc:
            log.warning(
                f"managed-index: could not delete '{rel}': "
                f"{type(exc).__name__}: {exc} — file left in place"
            )
            continue
        log.action("DELETE", rel, reason)
    return backups


def write_managed_index(index_path: Path, now_managed: set[str], dry_run: bool) -> None:
    """Write the managed-index file, including when ``now_managed`` is empty.

    An empty set is a legitimate state (every server/tool got deactivated) —
    it must still be written so the index doesn't keep listing stale entries
    that cleanup_stale_managed_files() already deleted from disk.

    In ``dry_run`` nothing is written to disk, but the content the run *would*
    have written is recorded in the :func:`lib.io.dry_run_overlay` (#1475). A
    file the run would CREATE therefore becomes visible to a measuring caller:
    the drift baseline enumerates managed indexes, and without this record a
    newly added rule/agent/command could never enter the would-be baseline.
    """
    content = "\n".join(sorted(now_managed))
    text = f"{content}\n" if content else ""
    if dry_run:
        from .io import record_pending  # noqa: PLC0415 - avoids an import cycle

        record_pending(index_path, text)
        return
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(text, encoding="utf-8")


def cleanup_retired_managed_dir(
    project_root: Path,
    retired_rel: str,
    index_names: tuple,
    log: SyncLog,
    dry_run: bool,
    reason: str,
) -> None:
    """Remove a directory agent-meta no longer writes (IC-15 Nr. 9).

    Only files listed in one of the directory's managed indexes
    (``index_names``) are deleted, then the indexes themselves. Files the
    project put there on its own are never touched; the directory is removed
    only once it is empty. Fail-soft: an unreadable index or an undeletable
    file is logged as a warning and never aborts the sync.
    """
    target_dir = safe_path(project_root, retired_rel)
    if not target_dir.is_dir():
        return
    for index_name in index_names:
        index_path = target_dir / index_name
        if not index_path.is_file():
            continue
        try:
            managed = read_managed_index(index_path)
        except (OSError, UnicodeDecodeError) as exc:
            log.warning(
                f"retired dir '{retired_rel}': index '{index_name}' unreadable "
                f"({type(exc).__name__}: {exc}) — directory left in place"
            )
            continue
        cleanup_stale_managed_files(target_dir, project_root, managed, set(), log, dry_run, reason)
        log.action("DELETE", _relative_posix(index_path, project_root), reason)
        if dry_run:
            # #1475: model the index removal for a measuring caller, like
            # cleanup_stale_managed_files does for the managed rule files.
            from .io import record_pending_removal  # cycle: io imports this module

            record_pending_removal(index_path)
        else:
            try:
                index_path.unlink()
            except OSError as exc:
                log.warning(f"retired dir '{retired_rel}': could not delete '{index_name}': {exc}")
    if dry_run:
        return
    try:
        if not any(target_dir.iterdir()):
            target_dir.rmdir()
            log.action("DELETE", _relative_posix(target_dir, project_root), reason)
    except OSError as exc:
        log.warning(f"retired dir '{retired_rel}': could not remove directory: {exc}")
