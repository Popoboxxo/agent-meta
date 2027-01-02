"""Project-relative glob matching, optionally with ``{a,b}`` groups.

Extracted from :mod:`lib.secret_scan_allow` so the secret-scan allowlist and
the routing selections (SPEC-intent-routing-manifest, IC-12) share one glob
implementation. The secret scan matches braces literally (``groups=False``
stays the default); routing patterns opt into ``groups=True`` and inherit the
strict validation of :func:`glob_error`.
"""
from __future__ import annotations

import fnmatch
import re
from functools import lru_cache
from typing import Any, Optional

_GLOB_SPECIAL = frozenset("*?[]")

#: Allowed character classes in a group pattern, longest first so that
#: ``[A-Z.]`` is stripped before ``[A-Z]``.
_ALLOWED_CLASSES = ("[A-Z.]", "[A-Z]")
_ALLOWED_EXTRA = frozenset("_-./,*?{}")

_GROUP = re.compile(r"\{([^{}/]*)\}")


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


@lru_cache(maxsize=512)
def expand_groups(pattern: str) -> tuple[str, ...]:
    """Every pattern a ``{a,b}`` pattern stands for, in reading order."""
    match = _GROUP.search(pattern)
    if match is None:
        return (pattern,)
    head, tail = pattern[:match.start()], expand_groups(pattern[match.end():])
    return tuple(head + option + rest for option in match.group(1).split(",") for rest in tail)


def _charset_error(pattern: str) -> Optional[str]:
    """Reject every character outside the IC-12 pattern alphabet."""
    stripped = pattern
    for allowed_class in _ALLOWED_CLASSES:
        stripped = stripped.replace(allowed_class, "")
    for char in stripped:
        if char.isascii() and (char.isalnum() or char in _ALLOWED_EXTRA):
            continue
        return (
            f"contains '{char}'; allowed are letters, digits, '_', '-', '.', "
            "'/', ',', '*', '?', groups {a,b} and the classes [A-Z] and [A-Z.]"
        )
    return None


def _group_error(pattern: str) -> Optional[str]:
    """Brace pairing, nesting, count (<=3) and non-empty options."""
    if "{{" in pattern:
        return "must not contain '{{'"
    bodies: list[str] = []
    opened = -1
    for index, char in enumerate(pattern):
        if char == "{":
            if opened >= 0:
                return "groups must not be nested"
            opened = index
        elif char == "}":
            if opened < 0:
                return "unbalanced '{' and '}'"
            bodies.append(pattern[opened + 1:index])
            opened = -1
    if opened >= 0:
        return "unbalanced '{' and '}'"
    if len(bodies) > 3:
        return "must use at most three groups"
    for body in bodies:
        if "/" in body:
            return "a group must not contain '/'"
        if any(part == "" for part in body.split(",")):
            return "a group must not have an empty option"
    return None


def glob_error(pattern: Any, *, groups: bool = False) -> Optional[str]:
    """Return a human-readable reason when ``pattern`` is not an allowed glob.

    With ``groups=True`` the pattern must additionally use only the IC-12
    alphabet, keep braces balanced and non-nested (at most three groups, no
    empty options), and every expanded pattern must pass the base check. The
    first reason found wins.
    """
    if not groups:
        return _glob_error(pattern)
    if not isinstance(pattern, str) or not pattern:
        return "must be a non-empty glob string"
    problem = _charset_error(pattern)
    if problem is not None:
        return problem
    problem = _group_error(pattern)
    if problem is not None:
        return problem
    for expanded in expand_groups(pattern):
        problem = _glob_error(expanded)
        if problem is not None:
            return problem
    return None


def matches_glob(pattern: str, rel_path: str, *, groups: bool = False) -> bool:
    """True when ``rel_path`` matches ``pattern``.

    ``groups=True`` expands ``{a,b}`` groups first; the default matches braces
    literally, which is what the secret-scan allowlist requires.
    """
    patterns = expand_groups(pattern) if groups else (pattern,)
    return any(_matches_glob(single, rel_path) for single in patterns)
