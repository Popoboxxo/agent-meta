"""Configurable secret-scan allowlists (SPEC-secret-scan-allowlist).

The scanner itself (``lib/secrets.py``) is deliberately conservative and
uncorrectable: its only mitigation is the framework constant
``_SAFE_PATTERNS``. A project with legitimate synthetic values (fixtures, demo
configs, documentation examples) could only disable the scan or bypass the
hook. This module adds the narrow, declared, counted exception channel:

    security:
      secret-scan-allow:
        paths:                       # project-relative POSIX globs
          - "tests/fixtures/**/*.yaml"
        patterns:                    # value allowlist, always path-bound
          - regex: "^sk-test-[0-9a-f]{8}$"
            paths: ["tests/fixtures/**"]
            reason: "synthetic fixture token"

Per-hit inline pragmas exist as well: ``# secret-scan: allow`` as a *trailing*
comment on the finding line, and ``# secret-scan: allow-file`` in line 1 (or
line 2 below a shebang). Both only act inside the declared ``paths``
(:func:`pragmas_in_scope`): a pragma is self-service text that whoever writes
the line can add, so honoring it in an undeclared production path would
reintroduce a global exemption channel.

Design constraints (see the spec for the full rationale):

* **Fail-closed** -- an unreadable or invalid ``secret-scan-allow`` block
  suppresses nothing; no function here raises. The file pragma is read from the
  *staged* blob (``git show :<path>``), so a pragma that is not committed
  cannot suppress a committed secret.
* **No default exemptions** -- no built-in tests/docs bypass, ``**`` is only
  valid as a whole segment, every ``patterns`` entry needs its own ``paths``
  and a ``reason``.
* **Self-protection** -- a glob matching the scanner sources or the project
  config itself is a validation error (``PROTECTED_PATHS``).
* **Base config only** -- ``project.yaml.local`` is never read; an overlay can
  neither widen nor narrow the allowlist.
* **Visibility** -- the caller counts every suppressed hit and logs it; this
  module never suppresses silently and never prints values.

The whole mechanism is a *Convention* boundary, not a Security boundary: it is
exactly as bypassable as the Git hook it serves.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, NamedTuple, Optional

from .io import load_yaml_file
from .secret_scan import normalized_mode, resolve_secret_scan_mode

ALLOW_KEY: tuple[str, str] = ("security", "secret-scan-allow")
PRAGMA_LINE = "secret-scan: allow"
PRAGMA_FILE = "secret-scan: allow-file"

#: Files a path glob may never match: the allowlist config itself and every
#: module of the scanner. Otherwise the exception channel could hide a real
#: credential in its own sources.
PROTECTED_PATHS: tuple[str, ...] = (
    ".meta-config/project.yaml",
    ".meta-config/project.yaml.local",
    "scripts/lib/secrets.py",
    "scripts/lib/secret_scan.py",
    "scripts/lib/secret_scan_allow.py",
)

#: Relative path of the single config file this module reads (no overlay).
CONFIG_REL_PATH = Path(".meta-config") / "project.yaml"

#: Seconds the staged-blob read may take before it counts as "no pragma".
#: A repository with a slow index must not hang the pre-commit hook.
_STAGED_READ_TIMEOUT = 15

_BLOCK_KEYS = ("paths", "patterns", "pragma-paths")
_PATTERN_KEYS = ("regex", "paths", "reason")
_PREFIX = ".".join(ALLOW_KEY) + "."

_GLOB_SPECIAL = frozenset("*?[]")
_REGEX_SPECIAL = frozenset("\\^$.|?*+()[]{}")


def _pragma_pattern(token: str) -> "re.Pattern[str]":
    """Compile the textual matcher for one pragma token (F-06).

    A comment leader (``#``, ``//`` or ``/*``) at line start (whitespace only
    before it) or after whitespace, then the exact case-sensitive token; a
    single whitespace run inside the token is flexible and free text after it
    is ignored. The negative lookahead keeps ``allow`` from being read out of
    ``allow-file``. The tokens live in :data:`PRAGMA_LINE`/:data:`PRAGMA_FILE`
    -- one source of truth, no second copy of the strings inside the pattern.
    """
    body = r"\s*".join(re.escape(part) for part in token.split())
    leader = r"(?:#|//|/\*)"
    return re.compile(r"(?:^|(?<=\s))" + leader + r"\s*" + body + r"(?![\w-])")


_LINE_PRAGMA_RE = _pragma_pattern(PRAGMA_LINE)
_FILE_PRAGMA_RE = _pragma_pattern(PRAGMA_FILE)


class AllowPattern(NamedTuple):
    """One validated ``patterns`` entry (value allowlist bound to paths)."""

    regex: "re.Pattern[str]"
    paths: tuple[str, ...]
    reason: str


class AllowRules(NamedTuple):
    """Validated allowlist rules; empty means "suppress nothing"."""

    paths: tuple[str, ...] = ()
    patterns: tuple[AllowPattern, ...] = ()
    pragma_paths: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.paths or self.patterns or self.pragma_paths)


# --------------------------------------------------------------------------- #
# Glob helpers                                                                #
# --------------------------------------------------------------------------- #

def _has_literal(text: str, special: frozenset) -> bool:
    """True when ``text`` contains at least one non-wildcard character."""
    return any(char not in special for char in text)


def _glob_error(pattern: Any) -> Optional[str]:
    """Return a human-readable reason when ``pattern`` is not an allowed glob."""
    if not isinstance(pattern, str) or not pattern:
        return "must be a non-empty glob string"
    if pattern != pattern.strip():
        return "must not start or end with whitespace"
    if any(char.isspace() for char in pattern):
        return "must not contain whitespace"
    if pattern.startswith("/"):
        return "must be project-relative (no leading '/')"
    if "\\" in pattern:
        return "must use POSIX separators (no backslash)"
    if ":" in pattern:
        return "must not contain ':'"
    segments = pattern.split("/")
    if any(segment == "" for segment in segments):
        return "must not contain empty path segments"
    if ".." in segments:
        return "must not contain a '..' segment"
    for segment in segments:
        if "**" in segment and segment != "**":
            return f"segment '{segment}' must use '**' only as a whole segment"
        if segment != "**" and not _has_literal(segment, _GLOB_SPECIAL):
            return f"segment '{segment}' needs at least one literal character"
    if not any(segment != "**" for segment in segments):
        return "matches every path; declare a concrete path instead"
    return None


@lru_cache(maxsize=1024)
def _match_segments(pattern: tuple[str, ...], parts: tuple[str, ...]) -> bool:
    """Segment-wise match; ``**`` is a whole segment matching zero+ segments.

    Implemented as iterative dynamic programming over the reachable
    ``(pattern_index, parts_index)`` states (F-03): the recursive definition
    below is the same language, but its naive form backtracks exponentially on
    repeated ``**`` and recurses once per segment. Here every state is visited
    at most once -- ``O(len(pattern) * len(parts))`` time, no recursion limit --
    and consecutive ``**`` segments collapse first (``**/**`` is ``**``), so a
    hostile pattern cannot hang the pre-commit hook. The ``lru_cache`` keeps
    repeated pattern/path pairs (many files, few globs) off the DP entirely.

        match([], []) = True
        match("**" + rest, parts) = any(match(rest, parts[i:]) for i in range(len(parts)+1))
        match(seg + rest, [head] + tail) = fnmatch(head, seg) and match(rest, tail)
    """
    collapsed: list[str] = []
    for segment in pattern:
        if segment == "**" and collapsed and collapsed[-1] == "**":
            continue
        collapsed.append(segment)

    total = len(parts)
    reachable = [False] * (total + 1)
    reachable[0] = True
    for segment in collapsed:
        following = [False] * (total + 1)
        if segment == "**":
            # Consuming zero or more parts: every index at or after a reachable
            # one stays reachable.
            carry = False
            for index in range(total + 1):
                carry = carry or reachable[index]
                following[index] = carry
        else:
            for index in range(total):
                if reachable[index] and fnmatch.fnmatchcase(parts[index], segment):
                    following[index + 1] = True
        reachable = following
        if not any(reachable):
            return False
    return reachable[total]


def _matches_glob(pattern: str, rel_path: str) -> bool:
    return _match_segments(
        tuple(pattern.split("/")),
        tuple(_normalize_rel_path(rel_path).split("/")),
    )


def _normalize_rel_path(rel_path: str) -> str:
    path = str(rel_path).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")


# --------------------------------------------------------------------------- #
# Validation (V1-V7)                                                          #
# --------------------------------------------------------------------------- #

def _error(location: str, message: str) -> str:
    return f"{_PREFIX}{location}: {message}"


def _path_list_errors(patterns: Any, location: str) -> list[str]:
    """Validate one glob list; ``location`` names it in every message."""
    if not isinstance(patterns, list):
        return [_error(location, "must be a list of glob strings")]
    errors: list[str] = []
    for index, pattern in enumerate(patterns):
        problem = _glob_error(pattern)
        if problem is not None:
            errors.append(_error(f"{location}[{index}]", problem))
            continue
        for protected in PROTECTED_PATHS:
            if _matches_glob(pattern, protected):
                errors.append(_error(
                    f"{location}[{index}]",
                    f"matches protected path '{protected}'; the scanner sources "
                    "and the project config cannot be allowlisted",
                ))
                break
    return errors


def _pattern_entry_errors(entry: Any, index: int) -> list[str]:
    location = f"patterns[{index}]"
    if not isinstance(entry, Mapping):
        return [_error(location, "must be a mapping with regex, paths and reason")]
    errors: list[str] = []
    for key in entry:
        if key not in _PATTERN_KEYS:
            errors.append(_error(
                f"{location}.{key}",
                f"unknown key (allowed: {', '.join(_PATTERN_KEYS)})",
            ))

    regex = entry.get("regex")
    if regex is None:
        errors.append(_error(f"{location}.regex", "is required"))
    elif not isinstance(regex, str) or not regex:
        errors.append(_error(f"{location}.regex", "must be a non-empty string"))
    else:
        try:
            compiled = re.compile(regex)
        except re.error as exc:
            errors.append(_error(f"{location}.regex", f"does not compile: {exc}"))
        else:
            if compiled.fullmatch("") is not None:
                errors.append(_error(
                    f"{location}.regex", "matches the empty string; anchor the value"))
            if not _has_literal(regex, _REGEX_SPECIAL):
                errors.append(_error(
                    f"{location}.regex",
                    "needs at least one literal character (a regex of pure "
                    "wildcards/repeats is a catch-all)"))

    entry_paths = entry.get("paths")
    if entry_paths is None:
        errors.append(_error(
            f"{location}.paths", "is required; a regex exemption is always path-bound"))
    elif isinstance(entry_paths, list) and not entry_paths:
        errors.append(_error(f"{location}.paths", "must not be empty"))
    else:
        errors.extend(_path_list_errors(entry_paths, f"{location}.paths"))

    reason = entry.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        errors.append(_error(
            f"{location}.reason", "is required (audit trail for the exemption)"))
    return errors


def _resolve(config: Any) -> tuple[list[str], AllowRules]:
    """Return ``(violations, rules)``; rules are empty whenever violations exist."""
    if not isinstance(config, Mapping):
        return [], AllowRules()
    if "security" not in config:
        return [], AllowRules()
    security = config.get("security")
    if not isinstance(security, Mapping):
        return [_error("security", "must be a mapping block")], AllowRules()
    if ALLOW_KEY[1] not in security:
        return [], AllowRules()
    block = security.get(ALLOW_KEY[1])
    if not isinstance(block, Mapping):
        return [_error("block", "must be a mapping with paths/patterns")], AllowRules()

    errors: list[str] = []
    for key in block:
        if key not in _BLOCK_KEYS:
            errors.append(_error(
                f"block.{key}",
                f"unknown key (allowed: {', '.join(_BLOCK_KEYS)})",
            ))

    raw_paths = block.get("paths", [])
    if raw_paths is None:
        raw_paths = []
    errors.extend(_path_list_errors(raw_paths, "paths"))

    raw_pragma_paths = block.get("pragma-paths", [])
    if raw_pragma_paths is None:
        raw_pragma_paths = []
    errors.extend(_path_list_errors(raw_pragma_paths, "pragma-paths"))

    raw_patterns = block.get("patterns", [])
    if raw_patterns is None:
        raw_patterns = []
    if not isinstance(raw_patterns, list):
        errors.append(_error("patterns", "must be a list of regex entries"))
        raw_patterns = []
    for index, entry in enumerate(raw_patterns):
        errors.extend(_pattern_entry_errors(entry, index))

    if errors:
        # V5: no partial success -- one bad entry invalidates the whole block.
        return errors, AllowRules()

    rules = AllowRules(
        paths=tuple(raw_paths),
        patterns=tuple(
            AllowPattern(
                regex=re.compile(entry["regex"]),
                paths=tuple(entry["paths"]),
                reason=entry["reason"].strip(),
            )
            for entry in raw_patterns
        ),
        pragma_paths=tuple(raw_pragma_paths),
    )
    return [], rules


def normalize_allow_config(config: Any) -> AllowRules:
    """Validated allowlist rules; empty (suppress nothing) on any violation."""
    return _resolve(config)[1]


def allow_config_violations(config: Any) -> list[str]:
    """Hard (ERROR) violations of ``security.secret-scan-allow`` (V1-V5)."""
    return _resolve(config)[0]


def allow_config_warnings(config: Any) -> list[str]:
    """Soft (WARNING) findings: an ineffective block, or mode ``off`` (V6/V7)."""
    if not isinstance(config, Mapping):
        return []
    security = config.get("security")
    if not isinstance(security, Mapping) or ALLOW_KEY[1] not in security:
        return []
    warnings: list[str] = []
    rules = normalize_allow_config(config)
    if not rules:
        warnings.append(_error(
            "block", "declares no effective entries; nothing is suppressed"))
        return warnings
    mode = normalized_mode(resolve_secret_scan_mode(config)[0])
    if mode == "off":
        warnings.append(_error(
            "block",
            "is configured but auto_commit.secret_scan_mode is 'off', so the "
            "allowlist has no effect on the automatic commit path"))
    return warnings


# --------------------------------------------------------------------------- #
# Config loading                                                              #
# --------------------------------------------------------------------------- #

def load_allow_config(project_root: Optional[Path]) -> dict:
    """Load the base ``.meta-config/project.yaml`` mapping (never the overlay).

    Fail-closed: a missing, unreadable or malformed file yields ``{}`` so the
    scan behaves exactly as without an allowlist. No logging, no ``sys.exit``.
    """
    if project_root is None:
        return {}
    data = load_yaml_file(
        Path(project_root) / CONFIG_REL_PATH, on_error="default", default={})
    return data if isinstance(data, dict) else {}


# --------------------------------------------------------------------------- #
# Matching                                                                    #
# --------------------------------------------------------------------------- #

def path_allowed(rel_path: str, rules: AllowRules) -> Optional[str]:
    """Return ``"path"`` when a ``paths`` glob covers ``rel_path``, else ``None``."""
    if not rules or not rules.paths:
        return None
    normalized = _normalize_rel_path(rel_path)
    for pattern in rules.paths:
        if _matches_glob(pattern, normalized):
            return "path"
    return None


def value_allowed(rel_path: str, value: str, rules: AllowRules) -> Optional[str]:
    """Return ``"pattern"`` when an entry fullmatches ``value`` within its paths."""
    if not rules or not rules.patterns:
        return None
    normalized = _normalize_rel_path(rel_path)
    for entry in rules.patterns:
        if not any(_matches_glob(pattern, normalized) for pattern in entry.paths):
            continue
        if entry.regex.fullmatch(value):
            return "pattern"
    return None


def line_pragma_allows(added_line: str, match_end: int) -> bool:
    """True when a trailing ``# secret-scan: allow`` follows the hit.

    Only a pragma that starts *behind* the hit end counts: a standalone pragma
    line (or one before the hit) suppresses nothing. ``# secret-scan:
    allow-file`` never acts as a line pragma. Scope is checked by the caller
    (:func:`pragmas_in_scope`).
    """
    return any(
        marker.start() > match_end for marker in _LINE_PRAGMA_RE.finditer(added_line)
    )


def pragmas_in_scope(rel_path: str, rules: AllowRules) -> bool:
    """True when inline pragmas may act on ``rel_path`` (F-01).

    A pragma is self-service text: whoever writes the line can add it. Honoring
    it in an undeclared path would reopen exactly the global exemption channel
    this module exists to avoid, so a pragma only counts inside a path that a
    declared ``paths`` or ``pragma-paths`` glob already covers -- the "only
    declared paths" rule stays binding, pragmas can never widen it.
    """
    if path_allowed(rel_path, rules) is not None:
        return True
    if not rules or not rules.pragma_paths:
        return False
    normalized = _normalize_rel_path(rel_path)
    return any(_matches_glob(pattern, normalized) for pattern in rules.pragma_paths)


def file_pragma_in_head(text: str) -> bool:
    """True when line 1 (or line 2 below a shebang) carries ``allow-file``."""
    first, _, rest = text.partition("\n")
    if _FILE_PRAGMA_RE.search(first):
        return True
    if not first.startswith("#!"):
        return False
    second = rest.partition("\n")[0]
    return bool(second) and _FILE_PRAGMA_RE.search(second) is not None


def _staged_blob_text(project_root: Optional[Path], rel_path: str) -> Optional[str]:
    """Content of the STAGED blob for ``rel_path``, or ``None`` (fail-closed).

    ``git show :<path>`` reads the index entry, not the working tree. Every
    failure mode (no checkout, path not staged, unreadable/binary blob, git
    missing, timeout) yields ``None`` so the caller treats it as "no pragma".
    """
    if project_root is None:
        return None
    rel = _normalize_rel_path(rel_path)
    if not rel:
        return None
    try:
        result = subprocess.run(
            ["git", "show", f":{rel}"],
            cwd=str(project_root), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=_STAGED_READ_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def file_pragma_allows(project_root: Optional[Path], rel_path: str) -> bool:
    """True when the *staged* version of ``rel_path`` carries ``allow-file``.

    F-02: the scan judges the index, so the file pragma is read from the staged
    blob -- a pragma that only exists in the working tree (unstaged edit,
    unrelated local change) cannot suppress a staged secret. Without a checkout
    or on any read error it returns ``False`` (fail-closed). The caller caches
    per path, and :func:`pragmas_in_scope` decides whether the pragma may act at
    all.
    """
    text = _staged_blob_text(project_root, rel_path)
    return text is not None and file_pragma_in_head(text)

