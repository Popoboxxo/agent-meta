"""Managed plugin-manifest export for the documented plugin surface (#1535).

Antigravity plugins are self-contained directories under a workspace
``.agents/plugins/`` (or ``~/.gemini/config/plugins/``) defined by a
``plugin.json`` manifest and bundling skills, MCP servers, custom agents,
rules and lifecycle hooks
(https://antigravity.google/docs/plugins and
https://antigravity.google/docs/build-plugins, retrieved 2026-11-30).

This writer exports a MANIFEST-ONLY plugin on purpose: the project's
customization artifacts are already active at workspace level, so bundling
copies of them into a plugin would load skills/agents/rules twice and run
registered hooks twice. Component bundling stays open until the harness
documents an activation/priority rule that makes it safe.

Opt-in per provider capability flag (default off, so the default output stays
byte-identical): the manifest is written only when the provider sets
``antigravity-plugin-export``. Everything is managed like every other
artifact: a ``.agent-meta-managed`` index records the files this writer owns,
stale managed files are removed, and project-owned files inside the plugin
directory are never touched.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .io import is_unchanged, safe_path, write_atomic
from .log import SyncLog
from .providers import provider_capability_flag_enabled

#: Capability flag (config/provider-capabilities.yaml) that opts the export in.
CAPABILITY_PLUGIN_EXPORT = "antigravity-plugin-export"

#: Provenance index of the files this writer owns inside the plugin directory.
MANAGED_INDEX_NAME = ".agent-meta-managed"

#: Manifest filename of a plugin directory (documented).
MANIFEST_NAME = "plugin.json"

#: Documented manifest schema URL.
PLUGIN_SCHEMA_URL = "https://antigravity.google/schemas/v1/plugin.json"


def plugin_name(config: dict) -> str:
    """Workspace plugin name: the project name as a kebab-case slug.

    ``project.name`` wins over the ``PROJECT_NAME`` variable; a name without
    any alphanumeric character falls back to ``agent-meta``.
    """
    project = config.get("project") if isinstance(config, dict) else None
    name = project.get("name") if isinstance(project, dict) else None
    if not name:
        variables = config.get("variables") if isinstance(config, dict) else None
        name = variables.get("PROJECT_NAME") if isinstance(variables, dict) else None
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "agent-meta").lower()).strip("-")
    return slug or "agent-meta"


def build_plugin_manifest(config: dict, agent_meta_root: Path) -> dict:
    """The documented ``plugin.json`` manifest for this project.

    Only documented keys: ``$schema``, ``name``, ``displayName``, ``version``
    and ``description`` (the schema also allows ``logo`` and
    ``suggestedPrompts``, which this writer has no source for). ``version`` is
    the agent-meta version that produced the export (deferred import: the
    config module is a heavy dependency of the sync pipeline).
    """
    from .config import read_version  # noqa: PLC0415 - avoids an import cycle

    name = plugin_name(config)
    variables = config.get("variables") if isinstance(config, dict) else None
    variables = variables if isinstance(variables, dict) else {}
    project = config.get("project") if isinstance(config, dict) else None
    display_name = project.get("name") if isinstance(project, dict) else None
    description = str(variables.get("PROJECT_DESCRIPTION") or "").strip()
    return {
        "$schema": PLUGIN_SCHEMA_URL,
        "name": name,
        "displayName": str(display_name or name),
        "version": read_version(agent_meta_root),
        "description": description or f"agent-meta customizations for {name}",
    }


def _read_index(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def _project_relative(path: Path, project_root: Path) -> str:
    """Project-relative label for logging, falling back to the full path."""
    try:
        return str(path.relative_to(Path(project_root).resolve()))
    except ValueError:
        return str(path)


def _remove_managed(
    plugin_dir: Path, index_path: Path, project_root: Path,
    log: SyncLog, dry_run: bool,
) -> None:
    """Delete every indexed managed file, then the index if nothing is left.

    Project-owned files in the directory are preserved; the directory itself is
    only removed when it is empty afterwards. An index entry that would resolve
    outside ``plugin_dir`` (path traversal, absolute path) is skipped with a
    warning: the index is data on disk and must never become a delete primitive
    for arbitrary paths.
    """
    managed = _read_index(index_path)
    if not managed and not index_path.exists():
        return
    for name in sorted(managed):
        try:
            target = safe_path(plugin_dir, name)
        except ValueError:
            log.warning(
                f"plugin-export: managed index entry {name!r} escapes "
                f"{plugin_dir} -- skipped"
            )
            continue
        if not target.is_file():
            continue
        log.action("DELETE", _project_relative(target, project_root),
                   "managed plugin export removed")
        if not dry_run:
            target.unlink()
    if index_path.exists():
        if not dry_run:
            index_path.unlink()
            try:
                plugin_dir.rmdir()
            except OSError:
                pass  # project-owned files remain -- keep the directory


def sync_plugin_export(
    project_root: Path,
    config: dict,
    provider_config: dict,
    capabilities: dict | None,
    log: SyncLog,
    dry_run: bool,
    agent_meta_root: Path | None = None,
) -> None:
    """Write (or clean up) the opt-in managed plugin manifest.

    ``capabilities`` is the provider's entry from
    config/provider-capabilities.yaml: only a strict bool ``true`` on
    :data:`CAPABILITY_PLUGIN_EXPORT` opts the export in. With the flag off the
    writer only removes a previously managed export, so turning the opt-in off
    is a clean rollback and the default output stays byte-identical.
    """
    plugin_dir_rel = provider_config.get("plugin_dir")
    if not plugin_dir_rel:
        return
    project_root = Path(project_root)
    try:
        plugin_dir = safe_path(project_root, str(plugin_dir_rel))
    except ValueError as exc:
        log.warning(f"plugin-export: unsafe plugin_dir {plugin_dir_rel!r} -- {exc}")
        return
    plugin_dir = plugin_dir / plugin_name(config)
    index_path = plugin_dir / MANAGED_INDEX_NAME

    if not provider_capability_flag_enabled(capabilities, CAPABILITY_PLUGIN_EXPORT):
        _remove_managed(plugin_dir, index_path, project_root, log, dry_run)
        return

    if agent_meta_root is None:
        log.warning("plugin-export: no agent-meta root -- plugin manifest not written")
        return

    manifest = build_plugin_manifest(config, Path(agent_meta_root))
    content = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    manifest_path = plugin_dir / MANIFEST_NAME
    rel = _project_relative(manifest_path, project_root)

    if manifest_path.exists() and not index_path.exists():
        # A project-owned manifest (no managed index) is never overwritten: the
        # writer's contract is "managed files only", and silently replacing a
        # hand-authored plugin.json would destroy unmanaged content.
        log.warning(
            f"plugin-export: {rel} exists but is not managed by agent-meta "
            "(no managed index) -- left untouched; remove it or delete the "
            "file to let the export manage it"
        )
        return

    if is_unchanged(manifest_path, content) and index_path.exists():
        log.note_unchanged(rel)
        return

    log.action("UPDATE" if manifest_path.exists() else "CREATE", rel,
               f"plugin manifest ({CAPABILITY_PLUGIN_EXPORT})")
    if dry_run:
        return
    plugin_dir.mkdir(parents=True, exist_ok=True)
    write_atomic(manifest_path, content)
    write_atomic(index_path, MANIFEST_NAME + "\n")
