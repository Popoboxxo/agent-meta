"""Link/junction guard for the rebaseline render scratch (F7, D9).

The rebaseline helper wipes ``<tmp-sink>/rebaseline`` at the start of every run
and again between render passes. ``shutil.rmtree`` is not a guard there: it
classifies entries with ``DirEntry.is_dir(follow_symlinks=False)``, which
reports a Windows junction as a real directory, and ``os.path.islink`` never
identifies a junction -- only ``os.path.isjunction`` (3.12+) or the reparse
attribute does. A link/junction planted at (or inside) the scratch therefore
made the helper delete and re-create *through* it, i.e. in the link's target.

This module closes that bypass by reusing the D9 detection of
:mod:`lib.repo_containment` (no second implementation of the platform rules)
instead of ``rmtree``/``mkdir(parents=True)``:

* **deletion** pre-checks the entry and its whole tree, then deletes through
  ``_remove_entry``, which re-checks the **top-level entry** at delete time;
* **creation** provisions one explicit level at a time (parent re-checked,
  ``mkdir`` without recursion, directory re-checked) and prefers
  ``os.mkdir(..., dir_fd=)`` on POSIX, so no path component is resolved a
  second time that a racer could have swapped.

D9 limits (documented in ``docs/concepts/repo-containment-prison-mode.md``
§6.2): the delete-time re-check covers the top-level entry only -- a link
planted *inside* the tree after the pre-check walk and before ``rmtree`` reaches
it is not caught, because ``_remove_entry`` delegates the traversal itself to
``shutil.rmtree``. The window is one tree walk and both ends of it are inside
the write-scoped ``.tmp`` sink.

Kept separate from :mod:`lib.rebaseline` so that module stays under the
610-line ceiling of ``tests/test_rebaseline_helper.py``. No console output:
refusals are returned as strings (or raised through the caller's error type) so
the CLI keeps ownership of reporting. Python 3.9 compatible, stdlib only.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lib import repo_containment as containment

#: Directory name of the rebaseline render sink below the tmp-sink.
SCRATCH_DIRNAME = "rebaseline"


def _absolute(path: Any) -> Path:
    """Return *path* as an absolute, lexically normalised path (D9 review F3).

    ``abspath`` (not ``realpath``) is what the D9 checks need: they compare a
    path with its own ``realpath``, and that comparison only means "unchanged"
    for an absolute path. A relative or ``a/../b`` sink would otherwise look
    like a sink that changed after resolution and be refused with a message
    about a link.
    """
    return Path(os.path.abspath(os.fspath(path)))


def scratch_refusal(scratch: Path) -> str | None:
    """Return why *scratch* must not be touched, or ``None`` when it is safe.

    Refused, in this order:

    * the scratch entry itself is a symlink/junction/reparse point,
    * the existing scratch tree holds one below it (**as of this walk only**:
      a link planted after the walk is the D9 limit named in the module
      docstring),
    * the parent (the tmp-sink) no longer resolves to the directory that was
      validated (D9 review F1: a sink swapped after resolution),
    * the scratch does not resolve to ``<realpath(parent)>/<name>``.

    All four checks fail closed: an entry whose type cannot be determined
    counts as a link (D16), because only :func:`lib.repo_containment._is_link_or_junction`
    can tell them apart and it already treats an unreadable entry that way.
    """
    scratch = _absolute(scratch)
    if containment._is_link_or_junction(os.fspath(scratch)):
        return "scratch path is a symlink or junction: {}".format(scratch)
    offending = containment._tree_contains_link_or_junction(scratch)
    if offending is not None:
        return "scratch tree contains a symlink or junction: {}".format(offending)
    parent = scratch.parent
    if parent != scratch and not containment._sink_still_resolved(parent):
        return (
            "scratch parent changed after resolution (link/junction or "
            "realpath mismatch): {}".format(parent)
        )
    try:
        expected = os.path.join(os.path.realpath(os.fspath(parent)), scratch.name)
        real = os.path.realpath(os.fspath(scratch))
    except (OSError, ValueError):
        return "scratch path is not resolvable: {}".format(scratch)
    if os.path.normcase(real) != os.path.normcase(expected):
        return (
            "scratch path resolves elsewhere (link/junction in the path): "
            "{} -> {}".format(scratch, real)
        )
    return None


def reset_scratch(scratch: Path | None) -> str | None:
    """Clear the scratch sink; never delete through a link or junction.

    Returns a refusal reason instead of deleting when :func:`scratch_refusal`
    objects, so callers can surface it explicitly. Deletion goes through the D9
    primitive ``_remove_entry``: a link discovered *at the top-level entry* when
    deleting comes back as ``LinkRefusalError`` and is reported as a refusal too
    (D9 review F4); a link planted deeper inside the tree after the pre-check
    walk is the documented D9 limit (module docstring).

    Two failure classes, deliberately asymmetric: a link/junction is a
    *refusal* and returns a reason the caller reports (``None`` keeps meaning
    "wiped, or nothing to wipe"); any other ``OSError`` stays a silent
    best-effort skip, because an undeletable leftover is the pre-F7 behaviour
    and must not abort a run that has just rendered into it. Pinned by
    ``test_link_appearing_at_delete_time_is_refused_not_raised`` and
    ``test_undeletable_leftover_stays_best_effort``.
    """
    if scratch is None:
        return None
    scratch = _absolute(scratch)
    if not os.path.lexists(os.fspath(scratch)):
        return None
    reason = scratch_refusal(scratch)
    if reason is not None:
        return reason
    try:
        containment._remove_entry(scratch)
    except containment.LinkRefusalError as exc:
        return str(exc)
    except OSError:  # best effort (unchanged): undeletable leftovers stay
        return None
    return None


def _mkdir_one_level(parent: Path, name: str) -> None:
    """Create *name* below *parent* without re-resolving the parent path.

    POSIX: ``os.mkdir(name, dir_fd=<parent handle>)`` with ``O_NOFOLLOW`` on
    that handle -- the kernel resolves nothing between the check and the create
    that a racer could swap. Elsewhere (Windows supports no ``dir_fd``) the
    caller's post-check is the guard: ``exist_ok`` accepts a pre-existing
    directory that can only be a link if the swap happened in this window, and
    the post-check then refuses it.
    """
    if getattr(os, "O_NOFOLLOW", 0) and os.mkdir in os.supports_dir_fd:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
        handle = os.open(os.fspath(parent), flags)
        try:
            try:
                os.mkdir(name, dir_fd=handle)
            except FileExistsError:
                pass
        finally:
            os.close(handle)
        return
    try:
        os.mkdir(os.fspath(parent / name))
    except FileExistsError:
        pass


def _provision_dir(directory: Path, error_type: Any) -> None:
    """Create exactly one directory level and re-check it (D9 review F2).

    ``Path.mkdir(parents=True)`` lets the OS resolve every component itself: a
    sink swapped for a link after the caller's check would be *followed*, and
    the scratch would be provisioned in the link's target. Provisioning is
    therefore one explicit level: the parent is re-checked, the directory is
    created non-recursively, and the result must be the resolved directory --
    an entry that is a link or resolves elsewhere is refused, never accepted as
    "already exists".
    """
    parent = directory.parent
    if not containment._sink_still_resolved(parent):
        raise error_type(
            "directory parent changed after resolution (link/junction or "
            "realpath mismatch): {}".format(parent)
        )
    try:
        _mkdir_one_level(parent, directory.name)
    except OSError as exc:
        raise error_type(
            "cannot create scratch sink {}: {}".format(directory, exc)
        )
    if not os.path.isdir(os.fspath(directory)):
        raise error_type(
            "cannot create scratch sink {}: not a directory".format(directory)
        )
    if not containment._sink_still_resolved(directory):
        raise error_type(
            "created scratch sink is not the resolved directory (link/junction "
            "or realpath mismatch): {}".format(directory)
        )


def _missing_levels(path: Path) -> list[Path]:
    """Return the levels of *path* that do not exist yet, outermost first.

    Bounded by the deepest existing ancestor: that one is never created and is
    re-checked as the parent of the first missing level. Used to provision a
    configured sink that has intermediate components (``build/.tmp``) without
    handing the whole chain to ``mkdir(parents=True)``.
    """
    levels: list[Path] = []
    current = path
    while current.parent != current and not os.path.lexists(os.fspath(current)):
        levels.append(current)
        current = current.parent
    return list(reversed(levels))


def ensure_scratch_dir(sink: Path, error_type: Any = RuntimeError) -> Path:
    """Provision ``<sink>/rebaseline`` and never create it through a link.

    Fail-closed: a sink that changed after resolution, a scratch entry that is
    a link/junction, or a scratch tree that holds one is refused *before*
    anything is deleted or created. Provisioning is non-recursive and
    re-checked per level (D9 review F2): every missing sink level is created on
    its own, the sink is verified, the scratch is created or verified, and the
    scratch is checked again afterwards -- so no ``mkdir`` can follow a link that
    was swapped in after the preceding check.

    *error_type* is the caller's invocation error class (``RebaselineError`` in
    :mod:`lib.rebaseline`); this module stays free of that dependency so both
    modules can be imported in either order.
    """
    sink = _absolute(sink)
    if not containment._sink_still_resolved(sink):
        raise error_type(
            "tmp-sink changed after resolution (link/junction or realpath "
            "mismatch): {}".format(sink)
        )
    for level in _missing_levels(sink):
        _provision_dir(level, error_type)
    _provision_dir(sink, error_type)
    if not containment._sink_still_resolved(sink):
        raise error_type(
            "tmp-sink changed after resolution (link/junction or realpath "
            "mismatch): {}".format(sink)
        )
    scratch = sink / SCRATCH_DIRNAME
    reason = reset_scratch(scratch)
    if reason is not None:
        raise error_type(reason)
    _provision_dir(scratch, error_type)
    reason = scratch_refusal(scratch)
    if reason is not None:
        raise error_type(reason)
    return scratch
