"""Sync-time validation of the repo-containment extra-root keys (issue #1415).

``repo_containment.allow-harness-scratchpad`` (bool, default ``true``) and
``repo_containment.extra-roots-sources`` (list of settings files that may
contribute ``permissions.additionalDirectories``). Security contract IC-1415:
a source must not be agent-writable through contained writes, so a relative
or repo-local path (at or below the project root) is a hard error here; the
deployed hook (``hooks/1-generic/lib/hook_containment_config.py``) ignores the
same entries at runtime. Convention boundary, not a security boundary.

Kept out of ``config.py`` (legacy size) so the rule set stays small and
testable; ``config._validate_repo_containment`` is the only caller and owns the
hard exit.
"""
from __future__ import annotations

import os
from pathlib import Path

ALLOW_HARNESS_SCRATCHPAD_KEY = "allow-harness-scratchpad"
EXTRA_ROOTS_SOURCES_KEY = "extra-roots-sources"
DEFAULT_ALLOW_HARNESS_SCRATCHPAD = True


def _is_inside(root: Path, candidate: str) -> bool:
    base = os.path.realpath(os.fspath(root))
    try:
        return os.path.commonpath([base, os.path.realpath(candidate)]) == base
    except ValueError:
        return False


def extra_roots_config_error(rc: dict, project_root: Path) -> str | None:
    """Return the first violation for the #1415 keys in *rc*, else ``None``."""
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
    for raw in sources:
        if not isinstance(raw, str) or not raw.strip():
            return (
                f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                f"{raw!r}: expected a non-empty path string."
            )
        expanded = os.path.expanduser(raw)
        if not os.path.isabs(expanded) or _is_inside(project_root, expanded):
            return (
                f"invalid 'repo_containment.{EXTRA_ROOTS_SOURCES_KEY}' entry "
                f"{raw!r}: repo-local settings (relative or inside the project "
                "root, e.g. .claude/settings.local.json) are never a source -- "
                "the agent can write them. Use user-level or managed settings "
                "outside the project (e.g. ~/<provider-dir>/settings.json)."
            )
    return None
