# credential-key:admin-ui.token
"""Owner-only file permissions for secret-bearing project config (issue #864).

``.meta-config/project.yaml`` can hold a plaintext admin token
(``admin-ui.token``) or other credential keys. The Admin-UI save path has
always chmodded it to ``0600`` (issue #589), but the CLI writers
(``--init``, ``--fill-defaults`` and the ``--setup`` wizard) did not — so a
config created or rewritten by the CLI stayed group/world-readable under a
typical ``022`` umask.

Hardening contract (Issues #1593/#1594 — "hardening fails silently, callers
learn nothing; only the file mode, the directory stays open; chmod follows
symlinks"):

* **Files** end at ``0600``, **directories** at ``0700`` — a ``0600`` file in a
  ``0755`` directory still reveals which config files exist and lets anyone with
  directory write access replace them.
* **Symlinks are never followed.** ``os.chmod`` resolves a symlink and changes
  the mode of its *target*, which can be an arbitrary file outside the repo. A
  symlinked path is refused and reported instead (fail closed).
* **An unreadable secret is still hardened.** A file with world read but no
  owner read (``0044``/``0004``) cannot be opened by its own owner, so the
  ``fchmod`` descriptor below is unreachable; :func:`_chmod_denied_no_follow`
  applies the mode to a *pinned* inode instead, without ever following a link
  (review finding N-1).
* **A failure is reported, never silent.** :func:`restrict_owner_only` returns
  whether the mode was applied, and :func:`harden_admin_config_files` returns
  the paths that could not be hardened, so a caller can log or surface it. The
  helpers still never raise: a failed chmod must not abort a sync.

They are provider-agnostic and cross-platform-safe: on platforms without POSIX
mode bits (Windows) they report "not applied" instead of pretending success.
"""
from __future__ import annotations

import errno
import logging
import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids an import cycle
    from .log import SyncLog

_logger = logging.getLogger(__name__)

OWNER_ONLY_MODE = 0o600
#: Mode for secret-bearing directories (Issue #1594): owner-only traversal.
OWNER_ONLY_DIR_MODE = 0o700

#: Why a hardening attempt did not apply the owner-only mode.
SKIP_WINDOWS = "windows"     # no POSIX mode bits on this platform
SKIP_MISSING = "missing"     # the requested path does not exist
#: An *optional* sibling (``plugin-catalog.yaml``/``secrets.local.yaml``) is
#: simply not there; not a finding (review finding F-8).
SKIP_MISSING_SIBLING = "missing-sibling"
SKIP_SYMLINK = "symlink"     # refused: zero-follow open would hit the link
SKIP_ERROR = "chmod-failed"  # the open/fchmod itself raised OSError

#: Internal signal: every zero-follow open was denied by the permission check
#: (owner without read/write bit), so the ``fchmod`` descriptor is unreachable.
#: Never reported — it selects the pinned-inode fallback instead.
_OPEN_DENIED = "open-denied"
#: Internal signal: a fallback mechanism is missing on this platform.
_UNAVAILABLE = "unavailable"

#: ``os.open`` base modes tried for the ``fchmod`` descriptor, in order: a
#: ``0600``-style file opens for reading, a write-only oddity (``0200``) for
#: writing. Both keep ``O_NOFOLLOW``, so the descriptor stays race-free.
_OPEN_BASE_FLAGS = (os.O_RDONLY, os.O_WRONLY)

#: Sibling files under ``.meta-config/`` that the Admin-UI save path also
#: restricts (``admin-server.py`` PROJECT_FILES) plus the central secret store.
#: Hardened only when present — never created here.
_ADMIN_CONFIG_SIBLINGS = ("plugin-catalog.yaml", "secrets.local.yaml")


def _classify(path: Path, *, optional: bool) -> str:
    """``""`` when *path* is a regular file/directory that may be chmodded.

    ``lstat`` on purpose: ``Path.exists()`` follows symlinks, so a dangling link
    looked "missing" and a valid link looked like a real file. The path itself
    is never created here (that is :func:`ensure_private_dir`). This probe is
    *advisory* only — the mutation below is race-free (review finding F-5).
    """
    if os.name == "nt":
        return SKIP_WINDOWS
    try:
        st = path.lstat()
    except FileNotFoundError:
        return SKIP_MISSING_SIBLING if optional else SKIP_MISSING
    except OSError:
        return SKIP_ERROR
    if stat.S_ISLNK(st.st_mode):
        return SKIP_SYMLINK
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        return SKIP_ERROR
    return ""


def _open_no_follow(
    path: Path, base_flags: int = os.O_RDONLY
) -> tuple[int | None, str]:
    """Open *path* for an ``fchmod`` without following a final symlink.

    ``O_NOFOLLOW`` makes the refuse-symlink step atomic: a link swapped in
    between the advisory ``lstat`` and this open fails with ``ELOOP`` instead of
    being followed, and ``fchmod`` then changes exactly the inode that was
    opened — a path replaced afterwards cannot retarget the mode change (review
    finding F-5, replacing the former ``lstat``→``chmod`` window).
    ``O_NONBLOCK`` keeps a FIFO swapped in after the probe from blocking the
    open; the ``fstat`` re-check below refuses it.

    *base_flags* is the requested access mode (``O_RDONLY``/``O_WRONLY``): a
    file carrying only the write bit cannot be opened for reading, and vice
    versa. An ``EACCES``/``EPERM`` is reported as the internal
    :data:`_OPEN_DENIED` so :func:`_apply_mode` can try the other access mode
    and then the pinned-inode fallback.

    Returns ``(fd, "")`` on success or ``(None, reason)``.
    """
    flags = base_flags
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None, SKIP_MISSING
    except OSError as exc:
        if exc.errno == getattr(errno, "ELOOP", None):
            return None, SKIP_SYMLINK
        if exc.errno in (errno.EACCES, errno.EPERM):
            return None, _OPEN_DENIED
        return None, SKIP_ERROR
    try:
        st = os.fstat(fd)
    except OSError:  # pragma: no cover - exotic FS
        os.close(fd)
        return None, SKIP_ERROR
    if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        os.close(fd)
        return None, SKIP_ERROR
    return fd, ""


def _chmod_via_pinned_inode(
    path: Path, mode: int, expected: os.stat_result
) -> tuple[bool, str]:
    """Apply *mode* to the inode pinned by ``O_PATH``; ``_UNAVAILABLE`` if absent.

    ``O_PATH`` opens a path **without** needing any permission bit on the file,
    which is exactly the ``0044`` case: the owner may chmod but not open. The
    descriptor pins one inode, and ``/proc/self/fd/<fd>`` resolves straight to
    it, so the ``chmod`` cannot be retargeted by a path swapped in afterwards.

    ``O_PATH`` does *not* refuse a link (``O_NOFOLLOW`` returns the link itself),
    so the pinned inode is ``fstat``-checked for ``S_ISLNK`` and for the identity
    seen by the caller's ``lstat`` **before** any mode is applied.
    """
    if not getattr(os, "O_PATH", 0) or not os.path.isdir("/proc/self/fd"):
        return False, _UNAVAILABLE
    flags = os.O_PATH | getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return False, SKIP_MISSING
    except OSError:
        return False, SKIP_ERROR
    try:
        st = os.fstat(fd)
        if stat.S_ISLNK(st.st_mode):
            return False, SKIP_SYMLINK
        if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
            return False, SKIP_ERROR
        if (st.st_dev, st.st_ino) != (expected.st_dev, expected.st_ino):
            return False, SKIP_ERROR
        os.chmod(f"/proc/self/fd/{fd}", mode)
    except OSError:
        return False, SKIP_ERROR
    finally:
        os.close(fd)
    return True, ""


def _chmod_unfollowed(path: Path, mode: int) -> tuple[bool, str]:
    """``chmod`` without resolving a final symlink; ``_UNAVAILABLE`` if unsupported.

    ``follow_symlinks=False`` maps to ``fchmodat`` with ``AT_SYMLINK_NOFOLLOW``,
    which touches the link instead of its target. Platforms that cannot express
    that flag raise ``NotImplementedError``/``ENOTSUP`` — reported as
    :data:`_UNAVAILABLE` here, never downgraded to a followed ``chmod``.
    """
    try:
        os.chmod(path, mode, follow_symlinks=False)
    except NotImplementedError:
        return False, _UNAVAILABLE
    except FileNotFoundError:
        return False, SKIP_MISSING
    except OSError as exc:
        if exc.errno == getattr(errno, "ELOOP", None):
            return False, SKIP_SYMLINK
        if exc.errno in (
            getattr(errno, "ENOTSUP", None),
            getattr(errno, "ENOTSUPP", None),
        ):
            return False, _UNAVAILABLE
        return False, SKIP_ERROR
    return True, ""


def _chmod_denied_no_follow(path: Path, mode: int) -> tuple[bool, str]:
    """Apply *mode* to a file its own owner may not open — never following a link.

    Mode ``0044``/``0004`` grants world read but no owner read or write bit, so
    POSIX permission checks deny the owner a descriptor of its own and the
    ``fchmod`` route above is unreachable; the file stayed world-readable while
    the hardening only reported a failure (review finding N-1). ``chmod`` itself
    is ownership-based and needs no descriptor, but ``os.chmod(path)`` follows a
    final symlink — the exact escape the ``fchmod`` route avoids. So the path is
    never chmodded blindly:

    1. :func:`_chmod_via_pinned_inode` (Linux) changes the pinned inode;
    2. otherwise :func:`_chmod_unfollowed` refuses a link instead of resolving it.

    If neither mechanism exists the mode is **not** applied (:data:`SKIP_ERROR`,
    fail closed). Every success is re-verified with ``lstat``: the path must
    still be the same non-symlink inode, now carrying exactly *mode*.
    """
    try:
        before = path.lstat()
    except FileNotFoundError:
        return False, SKIP_MISSING
    except OSError:
        return False, SKIP_ERROR
    if stat.S_ISLNK(before.st_mode):
        return False, SKIP_SYMLINK
    if not (stat.S_ISREG(before.st_mode) or stat.S_ISDIR(before.st_mode)):
        return False, SKIP_ERROR

    applied, reason = _chmod_via_pinned_inode(path, mode, before)
    if not applied and reason == _UNAVAILABLE:
        applied, reason = _chmod_unfollowed(path, mode)
    if not applied:
        return False, SKIP_ERROR if reason == _UNAVAILABLE else reason

    try:
        after = path.lstat()
    except OSError:
        return False, SKIP_ERROR
    if stat.S_ISLNK(after.st_mode):
        return False, SKIP_SYMLINK
    if (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
        return False, SKIP_ERROR
    if stat.S_IMODE(after.st_mode) != mode:
        return False, SKIP_ERROR
    return True, ""


def _apply_mode(path: Path, mode: int, *, optional: bool = False) -> tuple[bool, str]:
    """chmod *path* to *mode* unless refused; returns ``(applied, reason)``.

    The mode is applied through ``os.fchmod`` on a zero-follow descriptor, never
    through ``os.chmod(path)`` (review finding F-5). ``optional`` marks a path
    that is expected to be absent (a ``.meta-config`` sibling), which reports
    :data:`SKIP_MISSING_SIBLING` instead of :data:`SKIP_MISSING`.

    Two read/write attempts are made (:data:`_OPEN_BASE_FLAGS`); when the owner
    may open the file neither way — world-readable ``0044``/``0004`` — the
    pinned-inode fallback :func:`_chmod_denied_no_follow` still applies the mode,
    again without following a link (review finding N-1).
    """
    reason = _classify(path, optional=optional)
    if reason:
        return False, reason
    denied = False
    for base_flags in _OPEN_BASE_FLAGS:
        fd, reason = _open_no_follow(path, base_flags)
        if fd is None and reason == _OPEN_DENIED:
            denied = True
            continue
        if fd is None:
            if not denied:
                if reason == SKIP_MISSING and optional:
                    return False, SKIP_MISSING_SIBLING
                return False, reason
            # One access mode was denied and the other failed differently (a
            # directory rejects O_WRONLY with EISDIR): the pinned fallback is
            # still the answer, it needs no permission bit at all.
            break
        try:
            os.fchmod(fd, mode)
        except (OSError, ValueError, NotImplementedError):  # pragma: no cover - exotic FS
            return False, SKIP_ERROR
        finally:
            os.close(fd)
        return True, ""
    if denied:
        applied, reason = _chmod_denied_no_follow(path, mode)
        if not applied and reason == SKIP_MISSING and optional:
            return False, SKIP_MISSING_SIBLING
        return applied, reason
    return False, SKIP_ERROR


def _warn(log: SyncLog | None, message: str) -> None:
    """Report a hardening failure without ever raising."""
    if log is not None:
        try:
            log.warning(message)
            return
        except Exception:  # noqa: BLE001 - reporting must not break hardening
            _logger.warning("%s", message)
            return
    _logger.warning("%s", message)


def restrict_owner_only(path: Path, *, log: SyncLog | None = None) -> bool:
    """chmod a secret-bearing **file** to ``0600``; ``False`` = "not applied".

    Returns ``True`` when the mode was applied. ``False`` is the fail-closed
    answer for every reason in :data:`SKIP_WINDOWS` … :data:`SKIP_ERROR`; any
    reason except "Windows" and "missing" is logged as a warning (through *log*
    when a ``SyncLog`` is at hand, otherwise through this module's logger) so
    the failure is not silent (Issue #1593). Symlinks are refused, never
    followed (Issue #1594).

    Never raises — a failed chmod must not break a sync.
    """
    path = Path(path)
    applied, reason = _apply_mode(path, OWNER_ONLY_MODE)
    if not applied and reason not in (SKIP_WINDOWS, SKIP_MISSING):
        _warn(log, f"owner-only chmod not applied to {path}: {reason}")
    return applied


def ensure_private_dir(path: Path, *, log: SyncLog | None = None) -> bool:
    """Create ``path`` with mode ``0700`` if missing, otherwise restrict it.

    Issues #1594: the file mode alone left the containing directory at ``0755``,
    and a directory created by a plain ``mkdir``/``write_atomic`` inherits the
    umask. Returns ``False`` (and warns) when the mode could not be applied,
    including a symlinked directory — refused, never followed.
    """
    path = Path(path)
    if os.name == "nt":
        return False
    if path.is_symlink():
        _warn(log, f"owner-only dir mode not applied to {path}: {SKIP_SYMLINK}")
        return False
    if path.exists() and not path.is_dir():
        _warn(log, f"owner-only dir mode not applied to {path}: not a directory")
        return False
    try:
        if not path.exists():
            # ``mode=`` is masked by the umask, so the explicit chmod below is
            # what actually guarantees 0700 (same reasoning as write_atomic).
            path.mkdir(parents=True, mode=OWNER_ONLY_DIR_MODE, exist_ok=True)
    except OSError:
        _warn(log, f"private dir not created: {path}: {SKIP_ERROR}")
        return False
    applied, reason = _apply_mode(path, OWNER_ONLY_DIR_MODE)
    if not applied:
        _warn(log, f"owner-only dir mode not applied to {path}: {reason}")
    return applied


def harden_admin_config_files(
    config_path: Path,
    *,
    log: SyncLog | None = None,
) -> list[str]:
    """Restrict owner-only permissions on a project's ``.meta-config`` files.

    Mirrors the Admin-UI save path (``admin-server.py`` PROJECT_FILES, issues
    #589 / #864): ``config_path`` itself is always hardened, a sibling
    ``plugin-catalog.yaml`` / ``secrets.local.yaml`` is hardened only when it
    already exists, and the ``.meta-config`` **directory** is restricted to
    ``0700`` (Issue #1594). No file is created and a permission failure never
    propagates.

    The mode is applied through ``os.open(O_NOFOLLOW)`` + ``os.fchmod`` (review
    finding F-5), so a symlink swapped in after the advisory probe is refused
    instead of followed. A file the owner cannot open at all (``0044``/``0004``)
    goes through :func:`_chmod_denied_no_follow`, which still refuses links
    (review finding N-1).

    Returns one human-readable finding per path that could not be hardened
    (empty list = fully hardened), so callers can surface the failure instead of
    assuming success (Issue #1593). A **missing optional sibling** is not a
    finding, but a **missing target** (``config_path`` itself or the
    ``.meta-config`` directory) is — a caller asked to harden something that is
    not there (review finding F-8).
    """
    config_path = Path(config_path)
    targets: list[tuple[Path, int, bool]] = [(config_path, OWNER_ONLY_MODE, False)]
    if config_path.parent.name == ".meta-config":
        targets.append((config_path.parent, OWNER_ONLY_DIR_MODE, False))
        targets.extend(
            (config_path.parent / name, OWNER_ONLY_MODE, True)
            for name in _ADMIN_CONFIG_SIBLINGS
            if config_path.parent / name != config_path
        )

    findings: list[str] = []
    for target, mode, optional in targets:
        applied, reason = _apply_mode(target, mode, optional=optional)
        # A missing sibling is expected ("hardened only when present"); every
        # other refusal — including a missing required target — is a finding.
        if not applied and reason not in (SKIP_WINDOWS, SKIP_MISSING_SIBLING):
            findings.append(f"{target}: {reason}")

    for finding in findings:
        _warn(log, f"owner-only hardening incomplete — {finding}")
    return findings
