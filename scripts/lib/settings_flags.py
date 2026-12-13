"""Additive permission-flag writer for provider settings (issue #1533).

Opt-in, capability-gated merge of boolean ``permissions.*`` keys into the
provider's committed settings file. The value is a second layer beside the
repo-containment hook, never a replacement:

``permissions.blockWritesOutsideWorkingDirectories`` (Claude Code v2.1.314+)
makes the ``Write``, ``Edit`` and ``NotebookEdit`` tools refuse writes outside
the working directories. It does NOT limit shell commands, MCP tools or the
programs hooks run -- repo-containment stays the guard for those.
Doc: https://code.claude.com/docs/en/permissions (retrieved 2026-11-30).

Additive means "never remove or overwrite": an existing key (whatever its
value, even ``false``) is left untouched, a non-object container warns instead
of being replaced, and the file is only rewritten when the key was added.
"""
from __future__ import annotations

import json
from pathlib import Path

from .io import is_absent_gitignored_target, read_json_lenient, safe_path, write_atomic
from .log import SyncLog
from .providers import provider_capability_flag_enabled

#: Return values (mirror of settings_dirs.py).
STATUS_WRITTEN = "written"
STATUS_SKIPPED = "skipped"
STATUS_WARNED = "warned"

#: Capability flag (config/provider-capabilities.yaml) that opts this writer in.
CAPABILITY_BLOCK_WRITES = "permissions-block-writes-outside-working-directories"

#: Dotted settings key written by :func:`sync_permission_flags`.
BLOCK_WRITES_KEY = "permissions.blockWritesOutsideWorkingDirectories"


def sync_permission_flags(
    project_root: Path,
    pc: dict,
    capabilities: dict | None,
    log: SyncLog,
    dry_run: bool,
) -> str:
    """Merge the opt-in permission flags into the provider settings file.

    ``capabilities`` is the provider's entry from
    config/provider-capabilities.yaml; only a strict bool ``true`` on
    :data:`CAPABILITY_BLOCK_WRITES` opts the write in, so the default output
    stays byte-identical. Returns one of ``written``/``skipped``/``warned``.
    """
    if not provider_capability_flag_enabled(capabilities, CAPABILITY_BLOCK_WRITES):
        return STATUS_SKIPPED
    settings_rel = pc.get("settings_file")
    if not settings_rel:
        return STATUS_SKIPPED
    try:
        path = safe_path(Path(project_root), settings_rel)
    except ValueError:
        log.warn(f"settings-flags: refusing to write {settings_rel} — "
                 "resolves outside the project root")
        return STATUS_WARNED
    if is_absent_gitignored_target(path, dry_run):
        # Fresh clone / CI: the gitignored target does not exist yet. Not
        # drift -- ``--check``/``--dry-run`` must stay rc 0 (#752).
        log.skip(settings_rel, "absent (target root gitignored)")
        return STATUS_SKIPPED

    document: dict = {}
    if path.exists():
        loaded = read_json_lenient(path)
        if not isinstance(loaded, dict):
            log.warn(f"settings-flags: {settings_rel} is not a JSON object — "
                     f"{BLOCK_WRITES_KEY} not updated")
            return STATUS_WARNED
        document = loaded

    parts = BLOCK_WRITES_KEY.split(".")
    node = document
    for part in parts[:-1]:
        if part not in node:
            child: dict = {}
            node[part] = child
        else:
            child = node[part]
            if not isinstance(child, dict):
                # Never replace a user value: additive means "do not remove".
                log.warn(f"settings-flags: {settings_rel} key {BLOCK_WRITES_KEY!r} — "
                         f"{part!r} is not an object, not updated")
                return STATUS_WARNED
        node = child

    if parts[-1] in node:
        log.skip(settings_rel, f"{BLOCK_WRITES_KEY} already set (user value preserved)")
        return STATUS_SKIPPED

    node[parts[-1]] = True
    log.action("UPDATE", settings_rel, f"{BLOCK_WRITES_KEY}: true")
    if dry_run:
        return STATUS_WRITTEN
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    return STATUS_WRITTEN
