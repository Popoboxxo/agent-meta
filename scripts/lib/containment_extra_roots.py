"""Sync-time validation of the repo-containment extra-root keys (issue #1415).

``repo_containment.allow-harness-scratchpad`` (bool, default ``true``) and
``repo_containment.extra-roots-sources`` (list of settings files that may
contribute ``permissions.additionalDirectories``). Security contract IC-1415
(amended 2026-12-18, audit #1593): a source must not be agent-writable through
contained writes. Agent-writable paths under containment are the project root
(including the tmp-sink), the harness scratchpad and accepted
``additionalDirectories`` extra roots -- the latter two only strictly below
system temp (``/tmp``, ``/var/tmp``, ``$TMPDIR``). A relative path, a path
inside the project root, a path resolving into system temp (scratchpad/extra
root range) or into an ``additionalDirectories`` root granted by a listed
source (self-extension) is a hard error here; the deployed hook
(``hooks/1-generic/lib/hook_containment_config.py`` /
``hook_containment_path.py``) ignores the same entries at runtime. Convention
boundary, not a security boundary.

Kept out of ``config.py`` (legacy size) so the rule set stays small and
testable; ``config._validate_repo_containment`` is the only caller and owns the
hard exit.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ALLOW_HARNESS_SCRATCHPAD_KEY = "allow-harness-scratchpad"
EXTRA_ROOTS_SOURCES_KEY = "extra-roots-sources"
DEFAULT_ALLOW_HARNESS_SCRATCHPAD = True


def _within(base: str, target: str) -> bool:
    """Return whether *target* is *base* or one of its descendants."""
    try:
        normalized_base = os.path.normcase(base)
        return os.path.commonpath(
            [normalized_base, os.path.normcase(target)]
        ) == normalized_base
    except ValueError:
        return False


def _is_inside(root: Path, candidate: str) -> bool:
    return _within(
        os.path.realpath(os.fspath(root)), os.path.realpath(candidate)
    )


def _home_real(environ: dict) -> str:
    home = environ.get("HOME") or ""
    return os.path.realpath(home) if os.path.isabs(home) else ""


def system_temp_roots(environ: dict | None = None) -> set[str]:
    """Return the realpath set of system temp roots (mirrors the hook).

    System temp = {/tmp, /var/tmp, $TMPDIR}. A ``$TMPDIR`` that is relative,
    ``/``, ``$HOME`` or an ancestor of ``$HOME`` is ignored so an odd
    environment can never turn the whole home or filesystem into "temp".
    """
    environ = os.environ if environ is None else environ
    home = _home_real(environ)
    roots = set()
    for candidate in ("/tmp", "/var/tmp", environ.get("TMPDIR") or ""):
        if not candidate or not os.path.isabs(candidate):
            continue
        real = os.path.realpath(candidate)
        if real == os.path.realpath(os.sep):
            continue
        if home and _within(real, home):
            continue
        roots.add(real)
    return roots


def _expand_user(raw: str, environ: dict) -> str:
    if raw == "~" or raw.startswith("~/"):
        home = environ.get("HOME") or ""
        if os.path.isabs(home):
            return home + raw[1:]
    return os.path.expanduser(raw)


def _additional_directories(source_real: str, environ: dict) -> list[str]:
    """Return absolute ``additionalDirectories`` roots from an existing source.

    Missing, unreadable or malformed files contribute nothing (mirrors the
    runtime reader): validation never fails on an absent managed-settings file.
    """
    try:
        with open(source_real, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, UnicodeError, ValueError):
        return []
    permissions = data.get("permissions") if isinstance(data, dict) else None
    dirs = (
        permissions.get("additionalDirectories")
        if isinstance(permissions, dict) else None
    )
    if not isinstance(dirs, list):
        return []
    roots: list[str] = []
    for entry in dirs:
        if not isinstance(entry, str) or not entry:
            continue
        expanded = _expand_user(entry, environ)
        if os.path.isabs(expanded):
            roots.append(os.path.realpath(expanded))
    return roots


def extra_roots_config_error(
    rc: dict, project_root: Path, environ: dict | None = None
) -> str | None:
    """Return the first violation for the #1415 keys in *rc*, else ``None``.

    *environ* defaults to ``os.environ``; tests may pass a synthetic mapping
    with its own ``HOME``/``TMPDIR`` (no writes to real system temp).
    """
    environ = os.environ if environ is None else environ
    if ALLOW_HARNESS_SCRATCHPAD_KEY in rc and not isinstance(
        rc[ALLOW_HARNESS_SCRATCHPAD_KEY], bool
    ):
        value = rc[ALLOW_HARNESS_SCRATCHPAD_KEY]
        return (
            f"invalid 'repo_containment.{ALLOW_HARNESS_SCRATCHPAD_KEY}': expected "
            f"true/false (bool), got {value!r} ({type(value).__name__})."
        )
    if EXTRA_ROOTS_SOURCES_KEY not in rc:
        return None
    sources = rc[EXTRA_ROOTS_SOURCES_KEY]
    if not isinstance(sources, list):
        return (
            f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}': expected a "
            f"list of settings-file paths, got {type(sources).__name__}."
        )

    resolved_sources: list[tuple[str, str]] = []
    for raw in sources:
        if not isinstance(raw, str) or not raw.strip():
            return (
                f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                f"{raw!r}: expected a non-empty path string."
            )
        expanded = _expand_user(raw, environ)
        if not os.path.isabs(expanded) or _is_inside(project_root, expanded):
            return (
                f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                f"{raw!r}: repo-local settings (relative or inside the project "
                "root, including the tmp-sink, e.g. .claude/settings.local.json) "
                "are never a source -- the agent can write them. Use user-level "
                "or managed settings outside the project, system temp and extra "
                "roots (e.g. ~/<provider-dir>/settings.json)."
            )
        resolved_sources.append((raw, os.path.realpath(expanded)))

    # Self-extension guard: a listed source must not live inside an
    # additionalDirectories root granted by any listed source. The runtime
    # reader/hook applies the same rule (and also checks the payload scratchpad).
    candidate_roots: list[tuple[str, str, str]] = []
    for raw, source_real in resolved_sources:
        for root_real in _additional_directories(source_real, environ):
            candidate_roots.append((root_real, raw, source_real))
    for raw, source_real in resolved_sources:
        for root_real, granting_raw, _granting_source in candidate_roots:
            if _within(root_real, source_real):
                return (
                    f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                    f"{raw!r}: resolves inside an additionalDirectories extra "
                    f"root {root_real!r} granted by {granting_raw!r} -- a "
                    "settings file the agent can write through an extra root "
                    "must never widen the containment jail (self-extension guard)."
                )

    # Scratchpad location is runtime payload and every accepted extra root
    # must lie strictly below system temp; rejecting system temp sources at
    # sync time therefore covers both agent-writable ranges conservatively
    # (also while allow-harness-scratchpad is false -- extra roots remain
    # valid below temp and the payload value is not known at sync time).
    temp_roots = sorted(system_temp_roots(environ))
    for raw, source_real in resolved_sources:
        matching = [root for root in temp_roots if _within(root, source_real)]
        if matching:
            return (
                f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                f"{raw!r}: resolves inside system temp ({matching[0]!r}), which "
                "is agent-writable under containment (the harness scratchpad "
                "and additionalDirectories extra roots live strictly below "
                "system temp). Use user-level or managed settings outside the "
                "project, system temp and extra roots "
                "(e.g. ~/<provider-dir>/settings.json)."
            )
    return None
