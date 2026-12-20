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


def _open_no_follow(path: Path) -> tuple[int | None, str]:
    """Open *path* for an ``fchmod`` without following a final symlink.

    ``O_NOFOLLOW`` makes the refuse-symlink step atomic: a link swapped in
    between the advisory ``lstat`` and this open fails with ``ELOOP`` instead of
    being followed, and ``fchmod`` then changes exactly the inode that was
    opened — a path replaced afterwards cannot retarget the mode change (review
    finding F-5, replacing the former ``lstat``→``chmod`` window).
    ``O_NONBLOCK`` keeps a FIFO swapped in after the probe from blocking the
    open; the ``fstat`` re-check below refuses it.

    Returns ``(fd, "")`` on success or ``(None, reason)``.
    """
    flags = os.O_RDONLY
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


def _apply_mode(path: Path, mode: int, *, optional: bool = False) -> tuple[bool, str]:
    """chmod *path* to *mode* unless refused; returns ``(applied, reason)``.

    The mode is applied through ``os.fchmod`` on a zero-follow descriptor, never
    through ``os.chmod(path)`` (review finding F-5). ``optional`` marks a path
    that is expected to be absent (a ``.meta-config`` sibling), which reports
    :data:`SKIP_MISSING_SIBLING` instead of :data:`SKIP_MISSING`.
    """
    reason = _classify(path, optional=optional)
    if reason:
        return False, reason
    fd, reason = _open_no_follow(path)
    if fd is None:
        if reason == SKIP_MISSING and optional:
            return False, SKIP_MISSING_SIBLING
        return False, reason
    try:
        os.fchmod(fd, mode)
    except (OSError, ValueError, NotImplementedError):  # pragma: no cover - exotic FS
        return False, SKIP_ERROR
    finally:
        os.close(fd)
    return True, ""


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
    instead of followed.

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
