"""Repo-containment ("prison mode") resolution and tmp-sink provisioning.

This module is a *library*: it never calls ``sys.exit`` and never writes to a
hard error channel (stderr). Structural problems that the sync-time validator
(``scripts/lib/config.py::_validate_repo_containment``) hard-rejects are
reported here as non-fatal :class:`ContainmentFinding` entries, so runtime
consumers (hook-support check, variable building, gitignore logic) can degrade
safe-side instead of aborting.

Resolution precedence (spec
``docs/concepts/repo-containment-prison-mode.md`` §2.3)::

    provider-override > project repo_containment.enabled > framework default true

Provider selection is data-driven through
``config["repo_containment"]["provider-overrides"]`` keyed by the registered
provider name. There is intentionally no ``if provider == "Name"`` branch
anywhere in this module (provider-agnostic policy).

Protected write paths are project-scoped: a present
``repo_containment.protected_paths`` list replaces the framework defaults,
then valid paths from an existing ``.gitmodules`` are appended. The optional
``project_root`` argument to :func:`resolve_effective_repo_containment` enables
that filesystem contribution; the deployed hook mirrors the same contract.
"""
from __future__ import annotations

import errno
import ntpath
import os
import posixpath
import re
import shlex
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

# ---------------------------------------------------------------------------
# Framework defaults (spec §2.1) — single source of truth shared by the
# non-exiting resolver and the Q1 materialization block.
# ---------------------------------------------------------------------------
DEFAULT_REPO_CONTAINMENT_ENABLED = True
DEFAULT_PROTECTED_PATHS = ("external/", ".agent-meta/")
DEFAULT_TMP_SINK_ENABLED = True
DEFAULT_TMP_SINK_PATH = ".tmp"
DEFAULT_TMP_SINK_GITIGNORE = True
DEFAULT_TMP_SINK_CLEANUP = "manual"
TMP_SINK_CLEANUP_MODES = ("manual", "on-sync")

# Self-ignoring fallback written as ``<sink>/.gitignore`` (spec §5.3). Works
# provider-agnostically, independent of the Claude-gated managed block.
TMP_SINK_GITIGNORE_FILENAME = ".gitignore"
TMP_SINK_GITIGNORE_CONTENT = "*\n!.gitignore\n"

# A leading ``<letter>:`` marks an absolute path on Windows. ``os.path.isabs``
# does not catch it on POSIX, so reject it explicitly here to keep the rule
# identical across platforms (mirrors the Admin-UI client-side validation).
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_GITMODULES_PATH_RE = re.compile(r"^\s*path\s*=\s*(.*?)\s*$", re.IGNORECASE)

# Windows-only path hazards, rejected on every host so a sink path means the
# same directory everywhere (IC-15 Nr. 27 a, F-45).
_WINDOWS_RESERVED_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"COM{i}" for i in range(1, 10)]
    + [f"LPT{i}" for i in range(1, 10)]
)
_FORBIDDEN_SEGMENT_CHARS = frozenset('<>"|?*')

# Protected top-level names (compared case-insensitively) as sink or sink
# prefix. Provider directories come from ``provider_root_dirs`` in
# ``config/ai-providers.yaml`` (data-driven, no provider literals here); the
# static entries are the framework-owned directories plus a fallback.
_PROTECTED_STATIC = (".git", ".claude", ".meta-config")
_PROVIDERS_YAML = Path(__file__).resolve().parents[2] / "config" / "ai-providers.yaml"
_protected_cache: Optional[tuple] = None

# Test seam: called between resolving the sink dir and creating it
# (ensure_tmp_sink TOCTOU test, AC-93). Always ``None`` in production.
_TOCTOU_TEST_HOOK: Optional[Callable[[], None]] = None

#: Which precedence level produced the effective master switch.
SOURCE_PROVIDER_OVERRIDE = "provider-override"
SOURCE_PROJECT = "project"
SOURCE_DEFAULT = "default"
SOURCE_SAFE_FALLBACK = "safe-fallback"

_UNSET = object()


def normalize_protected_path(path: Any) -> Optional[str]:
    """Return a canonical root-relative protected path, or ``None``.

    Protected paths are compared as directory prefixes by the deployed hook.
    They therefore accept spaces and quotes (JSON transports them safely), but
    reject empty/control-character values, absolute/drive/UNC paths, ``..``
    segments and the project root itself. Backslashes are normalized before
    POSIX ``normpath`` so every provider resolves the same spelling.
    """
    if not isinstance(path, str) or not path:
        return None
    if any(ord(ch) < 32 for ch in path):
        return None
    canonical = path.replace("\\", "/")
    if canonical.startswith("/") or _WINDOWS_DRIVE_RE.match(canonical):
        return None
    if ".." in canonical.split("/"):
        return None
    normalized = posixpath.normpath(canonical)
    if normalized in ("", ".", "..") or normalized.startswith("../"):
        return None
    return normalized


def _dedupe_protected_paths(paths: list[str]) -> list[str]:
    """De-duplicate canonical paths case-insensitively, preserving order."""
    seen = set()
    result = []
    for path in paths:
        key = path.casefold()
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def gitmodules_protected_paths(project_root: "str | os.PathLike[str]") -> list[str]:
    """Read valid ``path =`` entries from an existing root ``.gitmodules``.

    Missing, unreadable or malformed values contribute no extra paths. Git
    quoting/comments use the stdlib lexer; unsafe paths are discarded by
    :func:`normalize_protected_path`.
    """
    try:
        root = Path(project_root)
        with (root / ".gitmodules").open(encoding="utf-8") as handle:
            lines = handle.readlines()
    except (OSError, TypeError, ValueError, UnicodeError):
        return []

    paths = []
    for line in lines:
        match = _GITMODULES_PATH_RE.match(line)
        if match is None:
            continue
        lexer = shlex.shlex(match.group(1), posix=True)
        lexer.whitespace = "\t\r\n"
        lexer.whitespace_split = True
        lexer.commenters = "#;"
        try:
            values = list(lexer)
        except ValueError:
            continue
        if len(values) != 1:
            continue
        normalized = normalize_protected_path(values[0])
        if normalized is not None:
            paths.append(normalized)
    return _dedupe_protected_paths(paths)


def resolve_protected_paths(
    config: dict | None,
    project_root: "str | os.PathLike[str] | None" = None,
    *,
    findings: Optional[list[ContainmentFinding]] = None,
) -> list[str]:
    """Resolve configured/default protected paths plus ``.gitmodules``.

    Merge contract: an absent key uses the framework defaults; a present list
    REPLACES those defaults (including an explicit empty list); valid paths
    from an existing ``.gitmodules`` are then appended. Values are
    canonicalized and de-duplicated case-insensitively in first-seen order.
    A malformed list or any invalid entry fails safe to the defaults plus
    ``.gitmodules`` and emits a finding -- never to an empty protection set.
    """
    if findings is None:
        findings = []
    raw = config.get("repo_containment") if isinstance(config, dict) else None
    rc = raw if isinstance(raw, dict) else {}
    configured = rc.get("protected_paths", _UNSET)

    if configured is _UNSET:
        base = list(DEFAULT_PROTECTED_PATHS)
    elif not isinstance(configured, list):
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.protected-paths",
            "'repo_containment.protected_paths' must be a list of strings, got "
            f"{type(configured).__name__}; using defaults "
            f"{list(DEFAULT_PROTECTED_PATHS)!r}.",
        ))
        base = list(DEFAULT_PROTECTED_PATHS)
    else:
        normalized = [normalize_protected_path(value) for value in configured]
        if any(value is None for value in normalized):
            findings.append(ContainmentFinding(
                "warning",
                "repo-containment.protected-paths",
                "'repo_containment.protected_paths' contains an invalid path; "
                f"using defaults {list(DEFAULT_PROTECTED_PATHS)!r}.",
            ))
            base = list(DEFAULT_PROTECTED_PATHS)
        else:
            base = normalized

    canonical_base = [normalize_protected_path(value) for value in base]
    paths = [value for value in canonical_base if value is not None]
    if project_root is not None:
        paths.extend(gitmodules_protected_paths(project_root))
    return _dedupe_protected_paths(paths)


@dataclass
class ContainmentFinding:
    """One non-fatal resolution finding (never raises, never exits)."""

    level: str  # "warning" (reserved for future severity levels)
    code: str  # stable machine-readable id, e.g. "repo-containment.enabled-type"
    message: str


@dataclass
class ResolvedRepoContainment:
    """Effective repo-containment state for one config/provider pair.

    Attributes:
        enabled: effective master switch (provider override > project >
            framework default) with safe-side fallback to ``True`` for a
            non-boolean/unresolvable value.
        source: which precedence level produced ``enabled`` — one of
            :data:`SOURCE_PROVIDER_OVERRIDE`, :data:`SOURCE_PROJECT`,
            :data:`SOURCE_DEFAULT`, :data:`SOURCE_SAFE_FALLBACK`.
        provider: provider name the resolution was requested for (or ``None``).
        protected_paths: canonical root-relative write-protected paths,
            including valid entries from an existing ``.gitmodules`` when a
            project root was supplied.
        tmp_sink_enabled: whether the scratch sink is sanctioned/provisioned.
        tmp_sink_path: validated project-relative scratch path.
        tmp_sink_gitignore: whether the framework should gitignore the sink.
        cleanup: ``"manual"`` or ``"on-sync"``.
        findings: non-fatal problems seen while resolving (safe-side
            fallbacks, wrong types, invalid tmp-sink path).
    """

    enabled: bool
    source: str
    provider: str | None = None
    protected_paths: list[str] = field(
        default_factory=lambda: [
            normalized
            for path in DEFAULT_PROTECTED_PATHS
            if (normalized := normalize_protected_path(path)) is not None
        ]
    )
    tmp_sink_enabled: bool = DEFAULT_TMP_SINK_ENABLED
    tmp_sink_path: str = DEFAULT_TMP_SINK_PATH
    tmp_sink_gitignore: bool = DEFAULT_TMP_SINK_GITIGNORE
    cleanup: str = DEFAULT_TMP_SINK_CLEANUP
    findings: list[ContainmentFinding] = field(default_factory=list)

    @property
    def has_findings(self) -> bool:
        """True when at least one non-fatal finding was collected."""
        return bool(self.findings)


@dataclass
class TmpSinkCleanupOutcome:
    """Result of applying the resolved tmp-sink cleanup policy (spec §5.4).

    Attributes:
        sink_path: resolved scratch directory the policy applied to.
        cleanup: the effective cleanup mode (always ``"on-sync"`` when this
            outcome is returned — ``"manual"`` never yields an outcome).
        removed: top-level entry names that were deleted (or, in dry-run,
            would be deleted).
        skipped: top-level entry names cleanup never deletes: symlinks,
            junctions/reparse points (D9 -- deleting one would delete its
            target) and directories that hold such a link at any depth, plus
            entry types :func:`_remove_entry` does not handle (FIFO, socket,
            device node). Reported by both passes so dry-run never advertises
            a deletion the real run refuses; never contains an entry that was
            deleted.
        skipped_links: for every entry in ``skipped`` that was refused because
            of a link/junction, ``"<entry>"`` or ``"<entry>/<offending path>"``
            naming the first offending path (D9 review F2) -- a nested link is
            otherwise invisible behind its top-level directory. Entries skipped
            for their type (FIFO, socket, device node) are not listed here.
        refused_reason: ``None`` when cleanup ran (or would run in dry-run).
            Otherwise cleanup refused to act on the resolved sink and deleted
            nothing: the use-time re-check found the directory changed after
            resolution -- a swapped sink link/junction (D9 review F1).
        performed: True only when deletions actually happened; always False
            in dry-run.
        dry_run: whether this was a report-only pass.
    """

    sink_path: Path
    cleanup: str
    removed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    skipped_links: list[str] = field(default_factory=list)
    refused_reason: str | None = None
    performed: bool = False
    dry_run: bool = False


@dataclass
class TmpSinkGitignoreOutcome:
    """Result of ensuring the self-ignoring ``<sink>/.gitignore`` fallback.

    Attributes:
        path: target file, or ``None`` when the fallback does not apply (sink
            or ``tmp-sink.gitignore`` disabled, invalid input, ...) or when the
            write was refused (see ``refused_reason``).
        changed: True when the file was (or, in dry-run, would be) written;
            False when it already had the expected content (idempotent).
        refused_reason: ``None`` when the fallback was written (or, in dry-run,
            would be written). Otherwise nothing was written because the
            use-time re-check refused the target: a link/junction planted in
            the scratch directory (or a sink swapped after resolution) must
            never be written through (#1593).
        dry_run: whether this was a report-only pass.
    """

    path: Path | None = None
    changed: bool = False
    refused_reason: str | None = None
    dry_run: bool = False


def _protected_prefixes() -> tuple:
    """Lower-cased segment tuples that must not be a sink or sink prefix."""
    global _protected_cache
    if _protected_cache is not None:
        return _protected_cache
    entries = set(_PROTECTED_STATIC)
    try:
        from .io import yaml_safe_load  # lazy: keep import graph unchanged

        data = yaml_safe_load(_PROVIDERS_YAML.read_text(encoding="utf-8")) or {}
        providers = data.get("providers", data) if isinstance(data, dict) else {}
        for cfg in providers.values() if isinstance(providers, dict) else ():
            dirs = cfg.get("provider_root_dirs") if isinstance(cfg, dict) else None
            for entry in dirs or ():
                if isinstance(entry, str):
                    entries.add(entry)
    except Exception:  # noqa: BLE001 - registry unreadable => static list only
        pass
    prefixes = set()
    for entry in entries:
        segs = tuple(
            seg.lower() for seg in entry.replace("\\", "/").split("/") if seg not in ("", ".")
        )
        if segs:
            prefixes.add(segs)
    _protected_cache = tuple(sorted(prefixes))
    return _protected_cache


def canonical_tmp_sink_path(path: str) -> str:
    """Return the host-independent canonical form of a sink path.

    A backslash becomes ``/`` *before* ``normpath`` (IC-15 Nr. 27 b) and the
    normalization is always POSIX-style, so ``scratch\\out`` is the same
    directory on Linux and Windows.
    """
    return posixpath.normpath(path.replace("\\", "/"))


_ABSENT_ERRNOS = (errno.ENOENT, errno.ENOTDIR)


def _stat_error_means_absent(exc: BaseException) -> bool:
    """True when *exc* proves that the entry does not exist.

    ``ENOENT`` and ``ENOTDIR`` are the only errors that make "this component is
    a link" objectively false: there is no directory entry at all, so nothing
    can be followed and the caller's own in-root ``makedirs`` is what creates
    the sink afterwards. Every other error (``EACCES``, ``ELOOP``, ``EIO``, an
    errno-less ``OSError``/``ValueError``) leaves the entry type unknown.
    """
    return getattr(exc, "errno", None) in _ABSENT_ERRNOS


def _is_link_or_junction(path: str, pathmod: Any = os.path) -> bool:
    """True for a symlink, a junction or (Windows) any reparse point.

    **Fail-closed (D16):** an error that leaves the entry type unknown is
    reported as a link, so callers refuse the path instead of writing through
    an entry they could not inspect. Only a provably absent entry
    (:func:`_stat_error_means_absent`) counts as "not a link".
    """
    try:
        if pathmod.islink(path):
            return True
    except (OSError, ValueError) as exc:
        if not _stat_error_means_absent(exc):
            return True
    isjunction = getattr(pathmod, "isjunction", None)  # absent before Python 3.12
    if isjunction is not None:
        try:
            return bool(isjunction(path))
        except (OSError, ValueError) as exc:
            return not _stat_error_means_absent(exc)
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    try:
        attrs = getattr(os.stat(path, follow_symlinks=False), "st_file_attributes", None)
    except (OSError, ValueError) as exc:
        # D16: an unreadable entry could be a junction/reparse point -- refuse
        # it. A missing entry is exempt, otherwise the sink could never be
        # created (the check runs before makedirs).
        return not _stat_error_means_absent(exc)
    return bool(attrs is not None and attrs & reparse)


def _lexical_error(path: str) -> Optional[str]:
    """Host-independent rules; returns an error string or None.

    Documented limits (no code fix): Windows 8.3 short names (e.g. ``GIT~1``
    for ``.git``) are not expanded lexically and therefore not matched against
    the protected prefixes.
    """
    if _WINDOWS_DRIVE_RE.match(path):
        return "must be relative to the project root (drive-letter paths are not allowed)"
    if path[:1] in ("/", "\\"):
        return "must be relative to the project root (absolute and UNC paths are not allowed)"
    if any(ord(ch) < 32 for ch in path):
        return "must not contain control characters"
    if path in (".", ".."):
        return f"must not be {path!r}"
    segments = path.replace("\\", "/").split("/")
    if any(segment == ".." for segment in segments):
        return "must not contain '..' segments"
    for segment in segments:
        if segment in ("", "."):
            continue
        if ":" in segment:
            return "must not contain ':' (NTFS data streams, drive prefixes)"
        if any(ch in _FORBIDDEN_SEGMENT_CHARS for ch in segment):
            return "must not contain any of the characters <>\"|?*"
        if segment[-1] in (".", " "):
            return "segments must not end with a dot or a space"
        if segment.split(".", 1)[0].rstrip(" ").upper() in _WINDOWS_RESERVED_NAMES:
            return "must not use a reserved Windows device name"
    normalized = canonical_tmp_sink_path(path)
    if normalized in ("", ".", "..") or normalized.startswith("../"):
        return "must not escape the project root"
    lowered = tuple(seg.lower() for seg in normalized.split("/"))
    for prefix in _protected_prefixes():
        if lowered[: len(prefix)] == prefix:
            return "must not be a protected directory (.git, .claude, .meta-config, provider directories)"
    return None


def _resolution_error(
    normalized: str, project_root: "str | os.PathLike[str]", pathmod: Any
) -> Optional[str]:
    """Realpath/link checks of *normalized* below *project_root*.

    Documented limits (no code fix): a link *inside* the project root that
    points at another in-root location such as ``.git`` is accepted, because
    the resolved target still lies within the root and this check does not
    re-apply the protected-prefix list to the resolved target.
    """
    root = pathmod.abspath(os.fspath(project_root))
    root_real = pathmod.realpath(root)
    key = pathmod.normcase

    def inside(candidate: str) -> bool:
        try:
            return key(pathmod.commonpath([root_real, candidate])) == key(root_real)
        except ValueError:  # e.g. different drives
            return False

    parts = normalized.split("/")
    current = root
    for index, part in enumerate(parts):
        current = pathmod.join(current, part)
        if not _is_link_or_junction(current, pathmod):
            continue
        if index == len(parts) - 1:
            return "must not be a symlink, junction or reparse point"
        if not inside(pathmod.realpath(current)):
            return "must not escape the project root (link in path)"

    target_real = pathmod.realpath(pathmod.join(root, *parts))
    if key(target_real) == key(root_real):
        return "must not resolve to the project root"
    if not inside(target_real):
        return "must not escape the project root"
    return None


def _resolve_sink_dir(
    project_root: "str | os.PathLike[str]",
    effective: ResolvedRepoContainment,
    *,
    pathmod: Any = os.path,
) -> Optional[Path]:
    """Resolve (and defensively re-validate) the sink directory, else None.

    Shared by :func:`ensure_tmp_sink`, :func:`cleanup_tmp_sink` and
    :func:`ensure_tmp_sink_gitignore`. Returns ``None`` when the sink is
    disabled, when the path breaks any :func:`tmp_sink_path_error` rule
    (lexical, link/junction on the way, realpath escape) and otherwise the
    **realpath-resolved** directory, so callers never act on a path that can be
    swapped for a link afterwards (spec §5.4, IC-15 Nr. 27 b/d).
    """
    if not isinstance(effective, ResolvedRepoContainment):
        return None
    if not effective.tmp_sink_enabled:
        return None
    if tmp_sink_path_error(effective.tmp_sink_path, project_root, pathmod=pathmod):
        return None
    root = pathmod.abspath(os.fspath(project_root))
    parts = canonical_tmp_sink_path(effective.tmp_sink_path).split("/")
    return Path(pathmod.realpath(pathmod.join(root, *parts)))


def resolve_sink_absolute(
    project_root: "str | os.PathLike[str]", config: Optional[dict]
) -> Optional[Path]:
    """Return the realpath-resolved sink dir, or ``None`` (IC-2, #1189).

    ``None`` when the sink is disabled or its configured path is invalid.
    :func:`resolve_effective_repo_containment` silently falls back to the
    ``.tmp`` default for an invalid path (emitting a
    ``repo-containment.tmp-sink-path`` finding); this wrapper must not adopt
    that fallback, so the finding is checked explicitly. Never exits, never
    logs.
    """
    effective = resolve_effective_repo_containment(config)
    if not effective.tmp_sink_enabled:
        return None
    if any(f.code == "repo-containment.tmp-sink-path" for f in effective.findings):
        return None
    return _resolve_sink_dir(project_root, effective)


def tmp_sink_path_error(
    path: Any,
    project_root: "str | os.PathLike[str] | None" = None,
    *,
    pathmod: Any = os.path,
) -> Optional[str]:
    """Return an error string when *path* is not a safe scratch path, else None.

    Rules (spec §4.3, IC-34, IC-15 Nr. 27): non-empty string, relative (no
    ``/x``, backslash-leading, UNC, ``\\\\?\\``, drive letters), no ``..``
    segment, no reserved Windows device names, trailing dot/space, ``:``,
    ``<>"|?*`` or control characters, no protected directory (``.git``,
    ``.claude``, ``.meta-config``, provider directories; case-insensitive).
    When *project_root* is given the path is additionally resolved with
    ``pathmod.realpath``: no link/junction/reparse point on the way that
    escapes the root, no link as last component, no escape, not the root.
    ``pathmod`` (default ``os.path``) lets tests simulate ``ntpath``.
    """
    if not isinstance(path, str):
        return f"expected a string, got {type(path).__name__}"
    if not path.strip():
        return "must not be empty"
    error = _lexical_error(path)
    if error:
        return error
    if project_root is not None:
        return _resolution_error(canonical_tmp_sink_path(path), project_root, pathmod)
    return None


def tmp_sink_location_error(path: str, project_root: Path) -> Optional[str]:
    """Return an error when the sink resolves outside the repo or in system temp.

    One of two places that consult :func:`tempfile.gettempdir` in the sink
    context (the other is :func:`system_temp_root`, #1189).
    A sink inside the project root is always valid, even when the platform
    temp dir points into it (TMPDIR=<root>/.tmp, #1136). Otherwise a sink under
    the system temp dir is reported only when the project root itself is *not*
    under it (otherwise every temp-based checkout would fail).
    """
    root_real = os.path.realpath(os.fspath(project_root))
    target_real = os.path.realpath(os.path.join(root_real, path))

    def under(base: str, candidate: str) -> bool:
        # normcase like _resolution_error: only folds case on Windows, no-op
        # elsewhere.
        try:
            return (os.path.normcase(os.path.commonpath([base, candidate]))
                    == os.path.normcase(base))
        except ValueError:
            return False

    if under(root_real, target_real):
        return None
    temp_real = os.path.realpath(tempfile.gettempdir())
    if under(temp_real, target_real) and not under(temp_real, root_real):
        return "resolves into the system temp directory"
    return "resolves outside the project root"


def default_repo_containment_block() -> dict:
    """Return a fresh default ``repo_containment`` block for Q1 materialization.

    A new dict per call so callers can mutate it without aliasing the module
    constants (spec §2.1 defaults: ``enabled: true`` plus tmp-sink defaults).
    """
    return {
        "enabled": DEFAULT_REPO_CONTAINMENT_ENABLED,
        "protected_paths": list(DEFAULT_PROTECTED_PATHS),
        "tmp-sink": {
            "enabled": DEFAULT_TMP_SINK_ENABLED,
            # no "path": deprecated alias of artifact-locations scratch (#1692)
            "gitignore": DEFAULT_TMP_SINK_GITIGNORE,
            "cleanup": DEFAULT_TMP_SINK_CLEANUP,
        },
    }


def _resolve_enabled(
    rc: dict,
    provider: str | None,
    findings: list[ContainmentFinding],
) -> tuple[bool, str]:
    """Resolve the master switch with precedence and safe-side fallback."""
    overrides = rc.get("provider-overrides")
    if overrides is not None and not isinstance(overrides, dict):
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.provider-overrides-type",
            "'repo_containment.provider-overrides' should be a mapping, got "
            f"{type(overrides).__name__}; provider overrides ignored.",
        ))
        overrides = None

    if isinstance(overrides, dict) and isinstance(provider, str):
        entry = overrides.get(provider)
        if entry is not None and not isinstance(entry, dict):
            findings.append(ContainmentFinding(
                "warning",
                "repo-containment.provider-override-entry-type",
                f"'repo_containment.provider-overrides.{provider}' should be a "
                f"mapping, got {type(entry).__name__}; falling back to the project value.",
            ))
        elif isinstance(entry, dict) and "enabled" in entry:
            value = entry["enabled"]
            if isinstance(value, bool):
                return value, SOURCE_PROVIDER_OVERRIDE
            findings.append(ContainmentFinding(
                "warning",
                "repo-containment.enabled-type",
                f"'repo_containment.provider-overrides.{provider}.enabled' must be "
                f"a boolean, got {type(value).__name__}; defaulting safe-side to enabled.",
            ))
            return True, SOURCE_SAFE_FALLBACK

    if "enabled" in rc:
        value = rc["enabled"]
        if isinstance(value, bool):
            return value, SOURCE_PROJECT
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.enabled-type",
            "'repo_containment.enabled' must be a boolean, got "
            f"{type(value).__name__}; defaulting safe-side to enabled.",
        ))
        return True, SOURCE_SAFE_FALLBACK

    return DEFAULT_REPO_CONTAINMENT_ENABLED, SOURCE_DEFAULT


def _resolve_bool(
    value: Any,
    default: bool,
    label: str,
    findings: list[ContainmentFinding],
) -> bool:
    """Return *value* when it is a bool, else *default* plus a WARNING finding."""
    if value is _UNSET:
        return default
    if isinstance(value, bool):
        return value
    findings.append(ContainmentFinding(
        "warning",
        # One code per key: "tmp-sink.enabled" -> "tmp-sink-enabled-type".
        "repo-containment.{}-type".format(label.replace(".", "-")),
        f"'repo_containment.{label}' must be a boolean, got "
        f"{type(value).__name__}; using default {default!r}.",
    ))
    return default


def resolve_effective_repo_containment(
    config: dict | None,
    provider: str | None = None,
    *,
    project_root: "str | os.PathLike[str] | None" = None,
) -> ResolvedRepoContainment:
    """Resolve the effective repo-containment state — never exits, never raises.

    Precedence per spec §2.3: provider override > project value > framework
    default ``True``. Every nesting access is defended with
    ``isinstance(..., dict)`` guards. A present-but-non-boolean ``enabled``
    falls back safe-side to ``True`` and emits a WARNING finding (F4).

    The tmp-sink settings are resolved independently of the master switch,
    each falling back to its framework default. Protected paths use the
    explicit merge contract documented on :func:`resolve_protected_paths`;
    ``project_root`` enables the optional ``.gitmodules`` contribution.
    """
    findings: list[ContainmentFinding] = []

    raw = config.get("repo_containment") if isinstance(config, dict) else None
    if raw is not None and not isinstance(raw, dict):
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.not-mapping",
            "'repo_containment' should be a mapping, got "
            f"{type(raw).__name__}; using framework defaults.",
        ))
        raw = None
    rc: dict = raw if isinstance(raw, dict) else {}

    enabled, source = _resolve_enabled(rc, provider, findings)

    sink_raw = rc.get("tmp-sink")
    if sink_raw is not None and not isinstance(sink_raw, dict):
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.tmp-sink-not-mapping",
            "'repo_containment.tmp-sink' should be a mapping, got "
            f"{type(sink_raw).__name__}; using framework defaults.",
        ))
        sink_raw = None
    sink: dict = sink_raw if isinstance(sink_raw, dict) else {}

    sink_enabled = _resolve_bool(
        sink.get("enabled", _UNSET), DEFAULT_TMP_SINK_ENABLED,
        "tmp-sink.enabled", findings,
    )
    sink_gitignore = _resolve_bool(
        sink.get("gitignore", _UNSET), DEFAULT_TMP_SINK_GITIGNORE,
        "tmp-sink.gitignore", findings,
    )

    cleanup = sink.get("cleanup", _UNSET)
    if cleanup is _UNSET or cleanup is None:
        cleanup = DEFAULT_TMP_SINK_CLEANUP
    elif cleanup not in TMP_SINK_CLEANUP_MODES:
        findings.append(ContainmentFinding(
            "warning",
            "repo-containment.tmp-sink-cleanup",
            "'repo_containment.tmp-sink.cleanup' must be one of "
            f"{', '.join(TMP_SINK_CLEANUP_MODES)}, got {cleanup!r}; "
            f"using {DEFAULT_TMP_SINK_CLEANUP!r}.",
        ))
        cleanup = DEFAULT_TMP_SINK_CLEANUP

    path = sink.get("path", _UNSET)
    if path is _UNSET or path is None:
        path = DEFAULT_TMP_SINK_PATH
    else:
        error = tmp_sink_path_error(path)
        if error:
            findings.append(ContainmentFinding(
                "warning",
                "repo-containment.tmp-sink-path",
                f"'repo_containment.tmp-sink.path' is invalid ({error}); "
                f"using {DEFAULT_TMP_SINK_PATH!r}.",
            ))
            path = DEFAULT_TMP_SINK_PATH

    protected_paths = resolve_protected_paths(config, project_root, findings=findings)

    return ResolvedRepoContainment(
        enabled=enabled,
        source=source,
        provider=provider,
        protected_paths=protected_paths,
        tmp_sink_enabled=sink_enabled,
        tmp_sink_path=path,
        tmp_sink_gitignore=sink_gitignore,
        cleanup=cleanup,
        findings=findings,
    )


class TmpSinkError(Exception):
    """Output-path resolution failure carrying a stable error code (IC-34).

    ``code`` is ``tmp-sink.disabled``, ``tmp-sink.invalid-path``,
    ``tmp-sink.invalid-segment``, ``out-outside-tmp-sink``,
    ``tmp-sink.pin-unavailable`` (framework pin cannot be built, #1189) or
    ``tmp-sink.system-temp-exception`` (no un-pinned temp root outside the
    project); when a *tool* is given every code is prefixed
    ``<tool>.<code>``. Callers map it to Exit 2; the ``admin-server.py``
    lifecycle (``start``) maps it to Exit 1 instead.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _candidate_temp_dirs() -> list:
    """Stdlib temp-dir candidate order, without side effects.

    shortcut: prefers the private stdlib helper when present, else a documented
    re-implementation; upgrade if CPython changes the candidate order.
    """
    helper = getattr(tempfile, "_candidate_tempdir_list", None)
    if helper is not None:
        return list(helper())
    names = [os.environ.get(k) for k in ("TMPDIR", "TEMP", "TMP")]
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        names += [os.path.join(local, "Temp")] if local else []
    else:
        names += ["/tmp", "/var/tmp", "/usr/tmp"]
    names.append(os.getcwd())
    return [n for n in names if n]


#: Env-free Linux temp-root candidates (#1246): the first absolute, existing
#: directory outside the sink and the project wins. ``TMPDIR``/``TEMP``/``TMP``
#: are deliberately not read there. Module constant so tests can replace it.
_LINUX_TEMP_ROOTS = ("/tmp", "/var/tmp", "/usr/tmp")

_TEMP_ROOT_CODE = "tmp-sink.system-temp-exception"


def temp_root_error(
    value: Any, project_root: "str | os.PathLike[str]",
    sink_dir: Optional[Path] = None,
) -> Optional[str]:
    """Lexical validation of an explicit ``temp-root`` (no filesystem access).

    Absolute means POSIX-absolute or a Windows drive/UNC path (never the
    host-dependent ``os.path.isabs``); a UNC root without sub-path is invalid.
    Returns the problem text or ``None``.
    """
    if not isinstance(value, str) or not value.strip():
        return "expected a non-empty string"
    if '"' in value or "\n" in value or "\r" in value:
        return "must not contain a double quote or line break"
    drive, tail = ntpath.splitdrive(value)
    if not (posixpath.isabs(value) or (ntpath.isabs(value) and drive != "")):
        return f"{value!r} is not an absolute path"
    if drive[:2] in ("\\\\", "//") and not tail.strip("\\/"):
        return f"{value!r} is a UNC root without a sub-path"
    norm = os.path.normcase(os.path.normpath(value))
    if sink_dir is not None and norm == os.path.normcase(
        os.path.normpath(os.fspath(sink_dir))
    ):
        return f"{value!r} is the tmp-sink"
    root = os.fspath(project_root)
    for base in (root, os.path.realpath(root)):
        base = os.path.normcase(os.path.normpath(os.path.abspath(base)))
        try:
            if os.path.commonpath([base, norm]) == base:
                return f"{value!r} is inside the project root"
        except ValueError:
            pass
    return None


def system_temp_root(
    project_root: "str | os.PathLike[str]", sink_dir: Optional[Path],
    explicit_root: Optional[str] = None,
) -> str:
    """Return the system temp root *without* the framework pin (IC-2, #1246).

    Precedence: (1) ``explicit_root`` (``temp-root`` key), validated lexically,
    no existence check; (2) Linux: first of ``_LINUX_TEMP_ROOTS`` that is an
    existing dir outside sink and project (env is not read); (3) macOS/Windows:
    :func:`tempfile.gettempdir` verbatim (env-dependent), with a stdlib
    candidate fallback if it resolves to the sink (#1189 pin). Read-only.
    Raises ``TmpSinkError`` when none qualifies.
    """
    if explicit_root is not None:
        problem = temp_root_error(explicit_root, project_root, sink_dir)
        if problem:
            raise TmpSinkError(
                _TEMP_ROOT_CODE,
                f"invalid 'system-temp-exception.temp-root': {problem}.",
            )
        return explicit_root

    def real(path: str) -> str:
        return os.path.normcase(os.path.realpath(path))

    if sys.platform.startswith("linux"):
        candidates = list(_LINUX_TEMP_ROOTS)
    else:
        try:
            observed = tempfile.gettempdir()
        except OSError as exc:
            raise TmpSinkError(
                _TEMP_ROOT_CODE, f"cannot determine the system temp root: {exc}"
            )
        if sink_dir is None or real(observed) != real(os.fspath(sink_dir)):
            return observed
        candidates = _candidate_temp_dirs()
    root_real = real(os.fspath(project_root))
    sink_real = real(os.fspath(sink_dir)) if sink_dir is not None else None
    for cand in candidates:
        if not cand or not os.path.isabs(cand) or not os.path.isdir(cand):
            continue
        cand_real = real(cand)
        if cand_real == sink_real:
            continue
        try:
            if os.path.commonpath([root_real, cand_real]) == root_real:
                continue
        except ValueError:
            pass
        return cand
    raise TmpSinkError(
        _TEMP_ROOT_CODE,
        "the platform temp root is unusable (it is the tmp-sink or inside the "
        "project root) and no alternative exists; set "
        "system-temp-exception.temp-root to a directory outside the project.",
    )


def _sink_error_code(code: str, tool: str) -> str:
    return f"{tool}.{code}" if tool else code


def _active_sink_dir(project_root: Path, config: Optional[dict], tool: str) -> Path:
    """Return the realpath-resolved sink dir or raise :class:`TmpSinkError`."""
    effective = resolve_effective_repo_containment(config)
    if not effective.tmp_sink_enabled:
        raise TmpSinkError(
            _sink_error_code("tmp-sink.disabled", tool),
            "tmp-sink is disabled; no output location available "
            "(opt in with repo_containment.tmp-sink.enabled: true)",
        )
    bad = [f for f in effective.findings if f.code == "repo-containment.tmp-sink-path"]
    if bad:  # resolver fell back to the default; never silently redirect output
        raise TmpSinkError(
            _sink_error_code("tmp-sink.invalid-path", tool), bad[0].message
        )
    error = tmp_sink_path_error(effective.tmp_sink_path, project_root)
    sink = _resolve_sink_dir(project_root, effective) if error is None else None
    if sink is None:
        raise TmpSinkError(
            _sink_error_code("tmp-sink.invalid-path", tool),
            f"repo_containment.tmp-sink.path {effective.tmp_sink_path!r}: "
            f"{error or 'not resolvable'}",
        )
    return sink


def _checked_segment(value: str, what: str, tool: str = "") -> str:
    """Validate a relative sub-path (*subdir*) or single segment (*run_id*)."""
    error = tmp_sink_path_error(value)
    if error is None and what == "run_id" and ("/" in value or "\\" in value):
        error = "must be a single path segment"
    if error is not None:
        raise TmpSinkError(
            _sink_error_code("tmp-sink.invalid-segment", tool),
            f"{what} {value!r}: {error}",
        )
    return canonical_tmp_sink_path(value)


def _ensure_inside_sink(sink: Path, joined: Path, what: str, tool: str) -> None:
    """Reject *joined* if its longest existing prefix resolves outside *sink*.

    Catches a symlink/junction planted inside the sink (a subdir that points
    to a location outside it) before the caller creates or writes anything
    below it. Non-existing tail segments cannot escape yet.
    """
    probe = joined
    while probe != sink and not os.path.lexists(probe) and probe != probe.parent:
        probe = probe.parent
    real = os.path.normcase(os.path.realpath(probe))
    base = os.path.normcase(os.fspath(sink))
    try:
        inside = os.path.commonpath([base, real]) == base
    except ValueError:  # different drives (Windows) or mixed absolute/relative
        inside = False
    if not inside:
        raise TmpSinkError(
            _sink_error_code("tmp-sink.invalid-segment", tool),
            f"{what} resolves outside the tmp-sink {os.fspath(sink)!r} "
            "(symlink or junction escape)",
        )


def _output_dir_and_sink(
    project_root: Path, config: Optional[dict], subdir: str, tool: str = ""
) -> tuple[Path, Path]:
    """Resolve the sink once and validate *subdir* below it.

    Returns ``(<tmp-sink>/<subdir>, <tmp-sink>)`` so callers that need the sink
    again (``resolve_work_dir``) do not resolve it twice.
    """
    sink = _active_sink_dir(Path(project_root), config, tool)
    joined = sink.joinpath(*_checked_segment(subdir, "subdir", tool).split("/"))
    _ensure_inside_sink(sink, joined, "subdir", tool)
    return joined, sink


def resolve_output_dir(
    project_root: Path, config: Optional[dict], subdir: str, *, tool: str = ""
) -> Path:
    """Return ``<tmp-sink>/<subdir>`` (not created) for tool output (IC-34).

    Raises :class:`TmpSinkError` when the sink is disabled or unsafe; there is
    no fallback location (Q35). Never consults the system temp directory.
    """
    joined, _sink = _output_dir_and_sink(project_root, config, subdir, tool)
    return joined


def resolve_work_dir(
    project_root: Path,
    config: Optional[dict],
    subdir: str,
    run_id: str,
    *,
    tool: str = "",
) -> Path:
    """Return ``<tmp-sink>/<subdir>/<run_id>/work`` (not created), IC-34."""
    base, sink = _output_dir_and_sink(project_root, config, subdir, tool)
    work = base / _checked_segment(run_id, "run_id", tool) / "work"
    _ensure_inside_sink(sink, work, "run_id", tool)
    return work


def resolve_out_path(
    project_root: Path, config: Optional[dict], out: str, *, tool: str = ""
) -> Path:
    """Validate an explicit ``--out`` against the sink via ``realpath`` (IC-34).

    Relative paths are taken relative to *project_root*. Anything resolving
    outside the sink (``..``, symlinks, absolute paths) raises
    ``<tool>.out-outside-tmp-sink``.

    Caveats: the check is a point-in-time ``realpath`` test (TOCTOU) -- a
    symlink swapped in afterwards defeats it, so callers should open the file
    with ``O_NOFOLLOW``/``O_EXCL`` or re-check immediately before writing.
    Comparison uses ``os.path.normcase``, which only folds case on Windows;
    on case-insensitive filesystems elsewhere (macOS default) differently
    cased spellings of the sink are not folded. Windows junction/drive cases
    are only simulated in tests (UNVERIFIED).
    """
    sink = _active_sink_dir(Path(project_root), config, tool)
    root = os.path.abspath(os.fspath(project_root))
    target = os.path.realpath(os.path.join(root, os.fspath(out)))
    base = os.path.normcase(os.fspath(sink))
    try:
        inside = os.path.commonpath([base, os.path.normcase(target)]) == base
    except ValueError:
        inside = False
    if not inside or os.path.normcase(target) == base:
        raise TmpSinkError(
            _sink_error_code("out-outside-tmp-sink", tool),
            f"--out {os.fspath(out)!r} must lie inside the tmp-sink {os.fspath(sink)!r}",
        )
    return Path(target)


def ensure_tmp_sink(
    project_root: str | os.PathLike[str],
    effective: ResolvedRepoContainment,
    dry_run: bool = False,
) -> Path | None:
    """Provision ``<project_root>/<tmp-sink.path>`` when the sink is enabled.

    Idempotent (``os.makedirs(..., exist_ok=True)``) and **never deletes**
    anything. In ``dry_run`` the target path is only computed, never created.
    Returns the resolved sink :class:`Path` when the sink is enabled (also in
    dry-run, so callers can log it), else ``None``.

    The path is re-validated defensively: a manually constructed
    :class:`ResolvedRepoContainment` with an escaping path provisions nothing.

    The re-validation after ``makedirs`` is *detecting only*: the directory
    has already been created at that point and nothing is removed or rolled
    back; the caller merely receives ``None`` instead of the path.
    """
    sink_dir = _resolve_sink_dir(project_root, effective)
    if sink_dir is None:
        return None
    if _TOCTOU_TEST_HOOK is not None:
        _TOCTOU_TEST_HOOK()
    # Re-validate right before creating: the path may have turned into a link.
    if _resolve_sink_dir(project_root, effective) != sink_dir:
        return None
    if not dry_run:
        os.makedirs(sink_dir, exist_ok=True)
        # ... and once more afterwards (a swap during makedirs).
        if _resolve_sink_dir(project_root, effective) != sink_dir:
            return None
    return sink_dir


def work_dir_env(work_dir: Path, base: Optional[dict] = None) -> dict:
    """Return an environment whose temp-dir variables point at *work_dir*.

    Subprocesses started with it create temporary files below the tmp-sink
    work directory instead of the system temp directory (IC-34).

    **Reached only through** :func:`lib.tmp_paths.tmp_env` (IC-18): that wrapper
    owns the ``tmp-sink.disabled`` decision and the provisioning, so this helper
    stays a pure env construction with no config knowledge.
    """
    env = dict(os.environ if base is None else base)
    for key in ("TMPDIR", "TEMP", "TMP"):
        env[key] = str(work_dir)
    return env


def _is_removable(path: Path) -> bool:
    """Return whether :func:`_remove_entry` may delete this entry.

    ``False`` for a symlink/junction (D9: cleanup never deletes a link and
    therefore never deletes *through* one) and for entry types the helper does
    not handle (FIFO, socket, device node). Both the dry-run report and the real
    deletion consult this predicate, so ``--dry-run`` never advertises a
    deletion the real run refuses (#1594 review F2).
    """
    if _is_link_or_junction(os.fspath(path)):
        return False
    return path.is_file() or path.is_dir()


def _tree_contains_link_or_junction(path: Path) -> Path | None:
    """Return the first link/junction below *path*, or ``None`` (D9).

    Callers refuse the whole top-level entry instead of deleting anything
    inside it. ``shutil.rmtree`` is not a guard here: it classifies entries with
    ``DirEntry.is_dir(follow_symlinks=False)``, which reports a Windows junction
    as a real directory, and ``os.path.islink`` never identifies a junction --
    only ``os.path.isjunction`` (3.12+) or the reparse attribute does. Removal
    can therefore walk into the target and delete its contents. Instead of
    trusting a CPython/platform version to behave, this helper refuses such
    trees itself.

    The returned path is the offending entry (D9 review F2), so the report can
    name the nested link rather than only the directory that holds it.

    Error handling mirrors :func:`_is_link_or_junction` (D16): a provably
    absent entry (``ENOENT``/``ENOTDIR``, D9 review F3) is skipped -- it cannot
    be a link and there is nothing left to traverse -- while any other error
    leaves the entry type unknown and therefore counts as "may contain a link"
    (fail-closed, D9 review F6).

    Costs one extra traversal per top-level directory. ``cleanup: on-sync`` is
    an opt-in destructive path, so exactness is worth the second pass.
    """
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if _is_link_or_junction(entry.path):
                        return Path(entry.path)
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError as exc:
                        if _stat_error_means_absent(exc):
                            continue
                        return Path(entry.path)
                    if is_dir:
                        stack.append(Path(entry.path))
        except OSError as exc:
            if _stat_error_means_absent(exc):
                continue  # vanished mid-walk: nothing to traverse, not a link
            return current
    return None


class LinkRefusalError(OSError):
    """Raised by :func:`_remove_entry` for a link/junction (D9).

    Carries the *class* of refusal so :func:`cleanup_tmp_sink` can report the
    entry as ``skipped`` instead of letting the sync abort (D9 review F4): a link
    that appeared between the pre-check and the delete is a reportable
    condition, not a failed filesystem operation. Unsupported entry types keep
    raising a plain ``OSError`` and stay fatal (#1594 U7).
    """


def _remove_entry(path: Path) -> None:
    """Delete one filesystem entry (regular file or directory tree).

    Raises :class:`LinkRefusalError` for a link/junction (D9: the target of a
    junction would lose data, so this helper never unlinks a link either) and
    ``OSError`` for an entry type it does not handle (FIFO, socket, device
    node). Silently skipping it would let :func:`cleanup_tmp_sink` report an
    entry as removed that is still on disk (#1594 U7); the caller skips links
    explicitly *before* calling this helper, so this guard is the last line of
    defence.
    """
    if _is_link_or_junction(os.fspath(path)):
        raise LinkRefusalError(f"refusing to delete a link or junction: {path}")
    if not _is_removable(path):
        raise OSError(f"unsupported tmp-sink entry: {path}")
    if path.is_file():
        path.unlink()
    else:
        shutil.rmtree(path)


def _sink_still_resolved(sink_dir: Path) -> bool:
    """True when *sink_dir* is still the real directory it resolved to (D9 F1).

    :func:`_resolve_sink_dir` returns a ``realpath``-resolved path, and
    ``realpath`` is idempotent -- for an unchanged directory the path equals its
    own ``realpath``. A mismatch or a link/junction at the path therefore proves
    that the entry changed after resolution: cleanup would iterate and delete
    the *target's* contents. This is a use-time re-check, not a lock; the gap to
    the delete stays as small as the platform allows.
    """
    if _is_link_or_junction(os.fspath(sink_dir)):
        return False
    try:
        real = os.path.realpath(os.fspath(sink_dir))
    except (OSError, ValueError):
        return False
    return os.path.normcase(real) == os.path.normcase(os.fspath(sink_dir))


def _skipped_link_label(entry: Path, offending: Path) -> str:
    """Render a skipped link entry with its first offending path (D9 F2)."""
    if offending == entry:
        return entry.name
    try:
        rel = offending.relative_to(entry)
    except ValueError:  # not below the entry (should not happen)
        return os.fspath(offending)
    return f"{entry.name}/{rel.as_posix()}"


def cleanup_tmp_sink(
    project_root: str | os.PathLike[str],
    effective: ResolvedRepoContainment,
    dry_run: bool = False,
) -> TmpSinkCleanupOutcome | None:
    """Apply the resolved tmp-sink cleanup policy (spec §5.4).

    Returns ``None`` when nothing applies: the sink is disabled/invalid, or the
    policy is the safe default ``"manual"``. ``"manual"`` NEVER touches the
    filesystem — the directory may hold scratch artifacts whose loss would
    destroy a run, so the default is non-destructive.

    Only the explicit opt-in ``"on-sync"`` produces an outcome and empties the
    directory **contents**; the directory itself is never removed. ``dry_run``
    reports the entries that would be deleted without deleting them.

    Two classes of entries are never deleted and show up in ``skipped``
    instead, in both passes:

    * symlinks, junctions and reparse points (D9). Deleting a junction deletes
      its target's contents, so cleanup refuses links outright -- and it also
      refuses a directory that contains such a link at any depth, rather than
      letting ``shutil.rmtree`` unlink it. ``skipped_links`` names the offending
      path (D9 review F2).
    * entry types :func:`_remove_entry` does not handle (FIFO, socket, device
      node). The real run raises ``OSError`` for them instead of pretending
      success, so a policy that promised removal never silently leaves state
      behind (#1594 U7).

    A link/junction is never fatal: one that appears between the pre-check and
    the delete (``LinkRefusalError``) is reported as skipped too (D9 review F4).
    Unsupported entry types keep aborting the real run.

    The resolved directory is re-checked immediately before use (D9 review F1): if
    it was swapped for a link/junction after resolution, cleanup deletes nothing
    and reports ``refused_reason`` instead of deleting through the link.

    Dry-run must not advertise a deletion the real run refuses, therefore a
    link is reported as skipped in dry-run too.
    """
    sink_dir = _resolve_sink_dir(project_root, effective)
    if sink_dir is None or effective.cleanup != "on-sync":
        return None
    if not _sink_still_resolved(sink_dir):
        # D9 review F1: TOCTOU -- the resolved path no longer names the same
        # directory (a sink link/junction was planted after resolution).
        # Iterating it would delete entries outside the sink, so refuse.
        return TmpSinkCleanupOutcome(
            sink_path=sink_dir,
            cleanup=effective.cleanup,
            refused_reason=(
                "sink directory changed after resolution "
                "(link/junction or realpath mismatch); nothing was deleted"
            ),
            dry_run=dry_run,
        )

    removed: list[str] = []
    skipped: list[str] = []
    skipped_links: list[str] = []
    if sink_dir.is_dir():
        for child in sorted(sink_dir.iterdir(), key=lambda p: p.name):
            # D9: a link/junction -- or a tree that holds one -- is reported as
            # skipped and never touched: no unlink of the link, no rmtree that
            # would walk through it into its target.
            offending = (
                child if _is_link_or_junction(os.fspath(child)) else None
            )
            if offending is None and child.is_dir():
                offending = _tree_contains_link_or_junction(child)
            if offending is not None:
                skipped.append(child.name)
                skipped_links.append(_skipped_link_label(child, offending))
                continue
            # #1594 U7 + review F2: one predicate decides for both passes.
            # The real run delegates the type check to _remove_entry (which
            # raises for an unsupported entry and never records it); the
            # dry-run consults the same predicate and reports "skipped"
            # instead of advertising a deletion the real run refuses. An
            # entry is recorded only after its removal succeeded.
            if not dry_run:
                try:
                    _remove_entry(child)
                except LinkRefusalError:
                    # D9 review F4: the entry became a link after the pre-check
                    # -- skip
                    # and report instead of aborting the sync. Unsupported
                    # types still propagate.
                    skipped.append(child.name)
                    skipped_links.append(child.name)
                    continue
            elif not _is_removable(child):
                skipped.append(child.name)
                continue
            removed.append(child.name)

    return TmpSinkCleanupOutcome(
        sink_path=sink_dir,
        cleanup=effective.cleanup,
        removed=removed,
        skipped=skipped,
        skipped_links=skipped_links,
        performed=bool(removed) and not dry_run,
        dry_run=dry_run,
    )


def _write_text_no_follow(path: Path, content: str) -> None:
    """Write *content* to *path* and refuse a symlink as final component.

    ``O_NOFOLLOW`` closes the gap between :func:`_is_link_or_junction` and the
    write: an entry swapped for a link after the check fails with ``ELOOP``
    instead of writing through it. The ``OSError`` propagates so the sync stage
    fails closed (exit 2) rather than writing outside the sink. Platforms
    without ``O_NOFOLLOW`` keep the checked path (the junction check covers
    the Windows case).
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(os.fspath(path), flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)


def _gitignore_refusal(sink_dir: Path, path: Path) -> str | None:
    """Why the self-ignoring fallback must not be written, else ``None``.

    Both checks are use-time re-checks (fail closed): the sink was
    ``realpath``-resolved earlier, and the fallback file itself may be a link
    planted in the scratch directory that points out of the repository (#1593).
    An entry that cannot be inspected counts as a link (D16).
    """
    if not _sink_still_resolved(sink_dir):
        return (
            "repo-containment: refused to write the self-ignoring fallback: "
            "the scratch directory changed after resolution "
            "(link/junction or realpath mismatch)"
        )
    if _is_link_or_junction(os.fspath(path)):
        return (
            "repo-containment: refused to write the self-ignoring fallback: "
            f"'{TMP_SINK_GITIGNORE_FILENAME}' in the scratch directory is a "
            "link or junction"
        )
    return None


def ensure_tmp_sink_gitignore(
    project_root: str | os.PathLike[str],
    effective: ResolvedRepoContainment,
    dry_run: bool = False,
) -> TmpSinkGitignoreOutcome:
    """Ensure the self-ignoring ``<sink>/.gitignore`` fallback (spec §5.3).

    Applies only when the sink is enabled **and** ``tmp-sink.gitignore`` is
    true. The file contains ``*`` plus a negation for itself, so the scratch
    directory stays untracked even on providers where the agent-meta managed
    block is Claude-gated. Idempotent: identical existing content is left
    untouched (``changed=False``); ``dry_run`` never writes.

    Link-safe and fail closed (#1593): the resolved sink and the fallback entry
    are re-checked immediately before the write, and the write itself never
    follows a symlink. A refusal writes nothing and is reported through
    ``refused_reason``; the caller surfaces it as a warning.
    """
    if not isinstance(effective, ResolvedRepoContainment):
        return TmpSinkGitignoreOutcome()
    if not (effective.tmp_sink_enabled and effective.tmp_sink_gitignore):
        return TmpSinkGitignoreOutcome()

    sink_dir = _resolve_sink_dir(project_root, effective)
    if sink_dir is None:
        return TmpSinkGitignoreOutcome()

    path = sink_dir / TMP_SINK_GITIGNORE_FILENAME
    refusal = _gitignore_refusal(sink_dir, path)
    if refusal is not None:
        return TmpSinkGitignoreOutcome(refused_reason=refusal, dry_run=dry_run)

    existing: str | None = None
    if path.is_file():
        try:
            existing = path.read_text(encoding="utf-8")
        except OSError:
            existing = None
    if existing == TMP_SINK_GITIGNORE_CONTENT:
        return TmpSinkGitignoreOutcome(path=path, changed=False, dry_run=dry_run)

    if not dry_run:
        os.makedirs(sink_dir, exist_ok=True)
        # ... and once more right before writing: ``makedirs`` may have raced
        # with a swap of the sink or of the fallback entry.
        refusal = _gitignore_refusal(sink_dir, path)
        if refusal is not None:
            return TmpSinkGitignoreOutcome(refused_reason=refusal, dry_run=dry_run)
        _write_text_no_follow(path, TMP_SINK_GITIGNORE_CONTENT)
    return TmpSinkGitignoreOutcome(path=path, changed=True, dry_run=dry_run)
