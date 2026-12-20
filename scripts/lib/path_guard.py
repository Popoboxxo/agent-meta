"""Strict repo-root containment for configured read targets (security decision 1).

Every resolver that turns a *configured* path (provider config, project
config, doctor rule, registry target) into a filesystem read asks this module
first. The policy is strict fail-closed:

* an absolute, UNC or drive-letter path is rejected;
* a ``..`` segment is rejected;
* a path whose ``realpath`` leaves the project root is rejected (symlink
  escape).

A rejected path is never read; the caller reports it as a finding/error
instead of silently skipping it. Empty input is *not* an escape — callers
distinguish "absent, nothing to do" from "declared but unsafe" by checking the
value themselves first.

Scope is deliberately narrow: the rules apply to the *lexical* form of one
configured value plus the ``realpath`` of that single value. This module does
not tokenize shell command lines, does not police interpreter/``eval``
indirection, does not sandbox writes made by non-tool code paths and does not
re-check protected directories on the resolved target. It answers one
question — "does this declared read target stay inside the checkout?" — and
nothing more.

Like the PreToolUse repo-containment guard this is a convention boundary, not
a security boundary: it stops accident-prone and configured data from reaching
outside the repository, but it cannot defend against an actor that already has
write access to the checkout (the check-to-open window of a TOCTOU race stays
open).

Roots may be relative or reached through a symlink. Callers therefore
canonicalize the root once with :func:`real_root` and compare with
:func:`is_inside`, instead of relativizing resolved paths against an
unresolved root (which raises ``ValueError`` or silently yields no matches).

Leaf module: standard library only, no ``lib`` imports, so every consumer
(including the consistency checks) can use it without an import cycle.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional, Tuple

#: ``C:`` / ``c:`` prefix — relative on Windows, but never repo-relative here.
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _split(rel: str) -> list[str]:
    """Path segments of *rel* on both separators, ignoring ``.``/empty parts."""
    return [
        part
        for part in rel.replace("\\", "/").split("/")
        if part not in ("", ".")
    ]


def lexical_error(rel: object) -> Optional[str]:
    """Return why *rel* is not a repo-relative path, or ``None`` when it is.

    Pure string check (no filesystem access): absolute, UNC, drive-letter,
    ``..`` segment, NUL byte and a lone ``.``/empty value are rejected.
    """
    if not isinstance(rel, str):
        return "is not a string"
    if not rel.strip():
        return "is empty"
    text = rel.replace("\\", "/")
    if "\x00" in text:
        return "contains a NUL byte"
    if text.startswith("/"):
        return "is absolute (or UNC)"
    if _WINDOWS_DRIVE_RE.match(text):
        return "is a drive-letter path"
    if ".." in _split(text):
        return "contains a '..' segment"
    if not _split(text):
        return "does not name a file or directory"
    return None


def _resolved_inside(root_real: str, candidate_real: str) -> bool:
    """True when *candidate_real* equals or lies below *root_real*."""
    try:
        common = os.path.commonpath([root_real, candidate_real])
    except ValueError:  # different drives / mixed absolute-relative
        return False
    return os.path.normcase(common) == os.path.normcase(root_real)


def real_root(root: object) -> Path:
    """Canonical form of a project root: absolute, with symlinks resolved.

    Use it once at the entry point of a scan and compare against that value.
    A relative or symlinked root stays usable: every resolved target path is
    expressed below the same canonical root, so ``relative_to`` and
    ``commonpath`` comparisons cannot fail on form alone.
    """
    return Path(os.path.realpath(os.fspath(root)))


def is_inside(root: object, candidate: object) -> bool:
    """True when *candidate* equals or lies below *root*, symlinks resolved.

    Both sides are canonicalized first, so a relative or symlinked *root*
    compares equal to its resolved targets, and an in-root symlink counts as
    inside (only a link that leaves the root is refused).
    """
    try:
        root_real = os.path.realpath(os.fspath(root))
        candidate_real = os.path.realpath(os.fspath(candidate))
    except (TypeError, ValueError):
        return False
    return _resolved_inside(root_real, candidate_real)


def resolve_contained(root: Path, rel: object) -> Tuple[Optional[Path], Optional[str]]:
    """Resolve *rel* below *root*; return ``(path, None)`` or ``(None, reason)``.

    The returned path is the ``realpath``-resolved target, so a caller never
    acts on a path that can still be redirected by a link. The target does not
    have to exist (a missing file is the caller's "nothing to do" case).

    The lexical check runs first, so the reason for absolute/``..`` input is
    reported without touching the filesystem. Symlink escapes are caught by
    comparing the resolved target against the resolved root.
    """
    error = lexical_error(rel)
    if error is not None:
        return None, error
    root_real = os.path.realpath(os.fspath(root))
    candidate = os.path.join(root_real, *_split(str(rel)))
    candidate_real = os.path.realpath(candidate)
    if not _resolved_inside(root_real, candidate_real):
        return None, "resolves outside the project root (symlink escape)"
    return Path(candidate_real), None


def contained_path(root: Path, rel: object) -> Optional[Path]:
    """The resolved target when *rel* stays inside *root*, else ``None``."""
    path, _error = resolve_contained(root, rel)
    return path
