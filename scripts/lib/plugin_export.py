"""Managed plugin export for the documented plugin surface (#1535).

Antigravity plugins are self-contained directories under a workspace
``.agents/plugins/`` (or ``~/.gemini/config/plugins/``) defined by a
``plugin.json`` manifest and bundling skills, MCP servers, custom agents,
rules and lifecycle hooks
(https://antigravity.google/docs/plugins and
https://antigravity.google/docs/build-plugins, retrieved 2026-11-30).

The manifest is written when the provider sets ``antigravity-plugin-export``.
Skills and MCP servers can additionally be bundled behind their own opt-in
flags (``antigravity-plugin-skills`` / ``antigravity-plugin-mcp``): both are
additive and namespaced by the plugin (skills as ``<plugin>:<skill>``, MCP
server keys as ``<plugin-name>_<server-key>``). Rules, hooks and agents stay
deliberately unbundled: the harness loads every rule it finds and runs plugin
hooks in addition to workspace hooks (double injection/execution), and agent
name conflict priority is undocumented.

Every flag defaults to off, so the default output stays byte-identical.
Everything is managed like every other artifact: a ``.agent-meta-managed``
index records the files this writer owns, stale managed files are removed,
and project-owned files inside the plugin directory are never touched.
"""
from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path

from .io import is_unchanged, safe_path, write_atomic
from .log import SyncLog
from .providers import provider_capability_flag_enabled

#: Capability flag (config/provider-capabilities.yaml) that opts the export in.
CAPABILITY_PLUGIN_EXPORT = "antigravity-plugin-export"

#: Opt-in bundling of the workspace skills tree into the plugin directory.
CAPABILITY_PLUGIN_SKILLS = "antigravity-plugin-skills"

#: Opt-in bundling of the workspace MCP servers into the plugin directory.
CAPABILITY_PLUGIN_MCP = "antigravity-plugin-mcp"

#: Component capability flags. Each is inert without
#: :data:`CAPABILITY_PLUGIN_EXPORT`; the export flag wins and rolls back.
COMPONENT_CAPABILITIES: tuple[str, ...] = (
    CAPABILITY_PLUGIN_SKILLS,
    CAPABILITY_PLUGIN_MCP,
)

#: Provenance index of the files this writer owns inside the plugin directory.
MANAGED_INDEX_NAME = ".agent-meta-managed"

#: Manifest filename of a plugin directory (documented).
MANIFEST_NAME = "plugin.json"

#: Plugin-relative directory that carries the bundled skills tree.
PLUGIN_SKILLS_DIR = "skills"

#: Plugin-relative MCP config filename (documented: top-level ``mcpServers``).
PLUGIN_MCP_NAME = "mcp_config.json"

#: Documented manifest schema URL.
PLUGIN_SCHEMA_URL = "https://antigravity.google/schemas/v1/plugin.json"


class _PluginFile(bytes):
    """Plugin file content that carries its source permission bits.

    :func:`_desired_plugin_files` returns content only (``dict[str, bytes]``),
    so a bundled skill file's source mode travels as an attribute on the value;
    the reconcile applies it after ``write_atomic`` (a newly created file only
    gets ``0o666 & ~umask`` and would lose the exec bit of a script).
    """

    mode: int | None = None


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


def _read_index(path: Path, log: SyncLog | None = None) -> set[str]:
    if not path.exists():
        return set()
    try:
        return {
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    except (OSError, UnicodeDecodeError) as exc:
        if log is not None:
            log.warning(
                f"plugin-export: cannot read managed index {path} -- "
                f"{type(exc).__name__}: {exc}; treating as empty"
            )
        return set()


def _project_relative(path: Path, project_root: Path) -> str:
    """Project-relative label for logging, falling back to the full path."""
    try:
        return str(path.relative_to(Path(project_root).resolve()))
    except ValueError:
        return str(path)


def _log_pruned(paths: list[Path], project_root: Path, log: SyncLog) -> None:
    """Log the directories a prune walk removed (or would remove in a dry run)."""
    for pruned in paths:
        log.action("DELETE", _project_relative(pruned, project_root),
                   "empty plugin directory pruned")


def _unchanged_bytes(path: Path, content: bytes) -> bool:
    """Byte-exact comparison for binary-capable plugin content."""
    return path.is_file() and path.read_bytes() == content


def _prune_empty_parents(
    path: Path,
    stop: Path,
    dry_run: bool,
    planned_removals: "set[Path] | frozenset[Path]" = frozenset(),
) -> list[Path]:
    """Remove empty directories from ``path`` up to (excluding) ``stop``.

    Only directories that became empty by removing managed files are pruned:
    a directory still holding project-owned files (or anything else) stops the
    walk. ``stop`` is the containment boundary -- the plugin directory itself
    for component sub-trees.

    A dry run removes nothing: it returns the same directories a real run
    would prune, by treating ``planned_removals`` (the paths this run would
    delete) as already gone. The caller logs the returned paths.
    """
    pruned: list[Path] = []
    path, stop = Path(path), Path(stop)
    planned = set(planned_removals)
    originals = set(planned)
    while path != stop and stop in path.parents:
        # Only prune directories that are (or are an ancestor of) something
        # this run removes -- a pre-existing empty project-owned directory is
        # never swept just because it happens to be empty.
        if not any(path == item or path in item.parents for item in originals):
            return pruned
        if dry_run:
            try:
                remaining = set(path.iterdir()) - planned
            except OSError:
                return pruned  # absent or unreadable -- nothing to prune
            if remaining:
                return pruned  # still holds project-owned entries
        else:
            try:
                path.rmdir()
            except OSError:
                return pruned  # not empty (or gone) -- nothing to prune
        pruned.append(path)
        planned.add(path)
        path = path.parent
    return pruned


def _resolve_plugin_path(
    plugin_dir: Path, name: str, log: SyncLog, label: str,
) -> Path | None:
    """Resolve a plugin-relative path, warning instead of raising on escape.

    Index entries and desired names are data: a traversal, absolute path or a
    project-owned symlink pointing outside ``plugin_dir`` must skip that one
    entry, never abort the whole sync.
    """
    try:
        return safe_path(plugin_dir, name)
    except ValueError:
        log.warning(
            f"plugin-export: {label} {name!r} escapes {plugin_dir} -- skipped"
        )
        return None


def _mode_differs(path: Path, mode: int) -> bool:
    """True when ``path``'s permission bits differ from ``mode`` (OSError: no)."""
    try:
        return stat.S_IMODE(path.stat().st_mode) != mode
    except OSError:
        return False


def _skill_component(
    project_root: Path,
    provider_config: dict,
    log: SyncLog | None = None,
) -> dict[str, bytes]:
    """The workspace skills tree as plugin-relative files (``skills/<...>``).

    ``provider_config["skills_dir"]`` is the workspace skills root written
    earlier in this sync run. Missing/empty option or a missing directory is a
    silent no-op; each direct subdirectory is one skill and is copied
    recursively. Only regular files are bundled: symlinks are skipped with a
    warning and the writer's own provenance index is never payload. The source
    permission bits ride along on :class:`_PluginFile` so an exec bit survives.
    """
    skills_dir_rel = provider_config.get("skills_dir")
    if not skills_dir_rel:
        return {}
    project_root = Path(project_root)
    try:
        skills_root = safe_path(project_root, str(skills_dir_rel))
    except ValueError as exc:
        if log is not None:
            log.warning(
                f"plugin-export: unsafe skills_dir {skills_dir_rel!r} -- {exc}"
            )
        return {}
    if not skills_root.is_dir():
        if skills_root.exists() and log is not None:
            log.warning(
                f"plugin-export: skills_dir {skills_dir_rel!r} is not a "
                "directory -- no skills bundled"
            )
        return {}

    files: dict[str, bytes] = {}
    for skill_dir in sorted(skills_root.iterdir()):
        if skill_dir.is_symlink() or not skill_dir.is_dir():
            continue
        for source in sorted(skill_dir.rglob("*")):
            rel = f"{PLUGIN_SKILLS_DIR}/{source.relative_to(skills_root).as_posix()}"
            if source.is_symlink():
                if log is not None:
                    log.warning(
                        f"plugin-export: skipping symlink {rel} -- only "
                        "regular skill files are bundled"
                    )
                continue
            if not source.is_file() or source.name == MANAGED_INDEX_NAME:
                continue
            if (
                "\n" in rel or "\r" in rel
                or any(part != part.strip() for part in rel.split("/"))
            ):
                if log is not None:
                    log.warning(
                        f"plugin-export: skipping skill file {rel!r} -- its "
                        "name cannot round-trip through the line-based index"
                    )
                continue
            try:
                content = _PluginFile(source.read_bytes())
                content.mode = stat.S_IMODE(source.stat().st_mode)
            except OSError as exc:
                if log is not None:
                    log.warning(
                        f"plugin-export: cannot read skill file {rel} -- {exc}"
                    )
                continue
            files[rel] = content
    return files


def _mcp_component(
    project_root: Path,
    provider_config: dict,
    log: SyncLog | None = None,
) -> dict[str, bytes]:
    """The workspace MCP servers as the plugin's ``mcp_config.json``.

    ``provider_config["mcp-config"]["committed-file"]`` is the MCP config file
    written earlier in this sync run. Only its top-level ``mcpServers`` dict is
    exported (no other settings keys) and it is serialized deterministically
    (sorted keys, UTF-8, two-space indent). A missing option is a silent no-op;
    a configured but missing/unreadable file, invalid JSON, a missing or
    non-object ``mcpServers`` and an empty ``mcpServers`` warn instead of
    crashing and bundle nothing.
    """
    mcp_config = provider_config.get("mcp-config")
    committed_rel = (
        mcp_config.get("committed-file") if isinstance(mcp_config, dict) else None
    )
    if not committed_rel:
        return {}
    project_root = Path(project_root)
    try:
        source = safe_path(project_root, str(committed_rel))
    except ValueError as exc:
        if log is not None:
            log.warning(
                f"plugin-export: unsafe mcp-config committed-file "
                f"{committed_rel!r} -- {exc}"
            )
        return {}
    if not source.is_file():
        if log is not None:
            log.warning(
                f"plugin-export: MCP config {committed_rel!r} not found -- no "
                "MCP servers bundled"
            )
        return {}
    try:
        parsed = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        if log is not None:
            log.warning(
                f"plugin-export: cannot read MCP config {committed_rel!r} -- "
                f"{exc}"
            )
        return {}
    servers = parsed.get("mcpServers") if isinstance(parsed, dict) else None
    if not isinstance(servers, dict):
        if log is not None:
            log.warning(
                f"plugin-export: MCP config {committed_rel!r} has no "
                "'mcpServers' object -- no MCP servers bundled"
            )
        return {}
    if not servers:
        if log is not None:
            log.warning(
                f"plugin-export: MCP config {committed_rel!r} has an empty "
                "'mcpServers' -- no MCP servers bundled"
            )
        return {}
    content = json.dumps(
        {"mcpServers": servers}, indent=2, ensure_ascii=False, sort_keys=True,
    ) + "\n"
    return {PLUGIN_MCP_NAME: content.encode("utf-8")}


def _desired_plugin_files(
    config: dict,
    agent_meta_root: Path | None,
    provider_config: dict,
    capabilities: dict | None,
    *,
    project_root: Path | None = None,
    log: SyncLog | None = None,
) -> dict[str, bytes]:
    """The files the plugin directory should contain, keyed plugin-relative.

    Export flag off means an empty set, so the reconcile is a full rollback of
    everything this writer managed. Components (skills, MCP servers) are merged
    in behind their own flags, each inert without the export flag.

    Requires ``agent_meta_root`` (the manifest version is read from it);
    ``sync_plugin_export`` guards this before calling when the export flag is
    on.
    """
    if not provider_capability_flag_enabled(capabilities, CAPABILITY_PLUGIN_EXPORT):
        return {}
    manifest = build_plugin_manifest(config, Path(agent_meta_root))
    content = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    desired: dict[str, bytes] = {MANIFEST_NAME: content.encode("utf-8")}
    if project_root is not None:
        if provider_capability_flag_enabled(
            capabilities, CAPABILITY_PLUGIN_SKILLS,
        ):
            desired.update(_skill_component(project_root, provider_config, log))
        if provider_capability_flag_enabled(capabilities, CAPABILITY_PLUGIN_MCP):
            desired.update(_mcp_component(project_root, provider_config, log))
    return desired


def _warn_inert_component_flags(
    capabilities: dict | None, export_enabled: bool, log: SyncLog,
) -> None:
    """Warn when a component flag is set without the export it depends on."""
    if export_enabled:
        return
    for flag in COMPONENT_CAPABILITIES:
        if provider_capability_flag_enabled(capabilities, flag):
            log.warning(
                f"plugin-export: {flag} is set but {CAPABILITY_PLUGIN_EXPORT} "
                "is off -- bundled component is not exported"
            )


def _reconcile_plugin_dir(
    plugin_dir: Path,
    index_path: Path,
    desired: dict[str, bytes],
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Make ``plugin_dir`` match ``desired`` and rewrite the managed index.

    1. Every indexed file no longer desired is deleted (``DELETE``) and its
       parent chain pruned; index entries are data: an entry that escapes
       ``plugin_dir`` is skipped with a warning, a non-file entry is skipped.
    2. Every desired file is written (``CREATE``/``UPDATE``) unless unchanged,
       unless it exists without being indexed -- then it is project-owned and
       is left untouched with a warning.
    3. The index is rewritten to the sorted set of files actually managed;
       an empty set removes the index and prunes the plugin directory.
    """
    managed = _read_index(index_path, log)

    stale: list[Path] = []
    for name in sorted(managed - set(desired)):
        target = _resolve_plugin_path(
            plugin_dir, name, log, "managed index entry",
        )
        if target is not None and target.is_file():
            stale.append(target)
    for target in stale:
        log.action("DELETE", _project_relative(target, project_root),
                   "managed plugin export removed")
        if not dry_run:
            target.unlink()
        _log_pruned(
            _prune_empty_parents(
                target.parent, plugin_dir, dry_run, set(stale),
            ),
            project_root, log,
        )

    to_manage = dict(desired)
    for name in sorted(desired):
        content = desired[name]
        target = _resolve_plugin_path(plugin_dir, name, log, "desired file")
        if target is None:
            # Cannot be written or indexed safely: skip this one entry.
            del to_manage[name]
            continue
        rel = _project_relative(target, project_root)
        if target.exists() and name not in managed:
            # Project-owned file (no managed index entry): never overwrite it.
            log.warning(
                f"plugin-export: {rel} exists but is not managed by agent-meta "
                "-- left untouched; remove it or delete the file to let the "
                "export manage it"
            )
            del to_manage[name]
            continue
        if _unchanged_bytes(target, content):
            mode = getattr(content, "mode", None)
            if mode is not None and _mode_differs(target, mode):
                # Bytes match but the source permission bits changed (e.g. a
                # script lost its exec bit): propagate the mode only.
                log.action("UPDATE", rel, "plugin export (mode)")
                if not dry_run:
                    try:
                        os.chmod(target, mode)
                    except OSError as exc:
                        log.warning(
                            f"plugin-export: cannot chmod {rel} -- {exc}"
                        )
                continue
            log.note_unchanged(rel)
            continue
        log.action("UPDATE" if target.exists() else "CREATE", rel,
                   f"plugin export ({CAPABILITY_PLUGIN_EXPORT})")
        if dry_run:
            continue
        try:
            write_atomic(target, content, mode="wb")
            mode = getattr(content, "mode", None)
            if mode is not None:
                # write_atomic keeps an existing mode and gives a new file
                # 0o666 & ~umask -- restore the source bits (exec bit).
                os.chmod(target, mode)
        except OSError as exc:
            # A non-writable target (a directory at the path, a file where a
            # parent directory belongs, ...) must never abort the whole sync.
            log.warning(
                f"plugin-export: cannot write {rel} -- {exc} -- skipped"
            )

    keys = sorted(to_manage)
    if keys:
        index_content = "".join(f"{key}\n" for key in keys)
        if not dry_run and not is_unchanged(index_path, index_content):
            write_atomic(index_path, index_content)
    elif index_path.exists():
        log.action("DELETE", _project_relative(index_path, project_root),
                   "managed plugin index removed")
        planned = {index_path, *stale}
        if not dry_run:
            index_path.unlink()
        # Containment boundary: stop at plugin_dir.parent (the shared
        # `.agents/plugins` root) -- never prune that root or `.agents` above
        # it; project-owned siblings may still live there.
        _log_pruned(
            _prune_empty_parents(
                plugin_dir, plugin_dir.parent, dry_run, planned,
            ),
            project_root, log,
        )


def sync_plugin_export(
    project_root: Path,
    config: dict,
    provider_config: dict,
    capabilities: dict | None,
    log: SyncLog,
    dry_run: bool,
    agent_meta_root: Path | None = None,
) -> None:
    """Reconcile the opt-in managed plugin directory.

    ``capabilities`` is the provider's entry from
    config/provider-capabilities.yaml: only a strict bool ``true`` on
    :data:`CAPABILITY_PLUGIN_EXPORT` opts the export in. With the flag off the
    writer only removes a previously managed export, so turning the opt-in off
    is a clean rollback and the default output stays byte-identical.
    Without agent_meta_root no reconcile happens, so previously exported
    managed files are not removed (see F-10/R-3).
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

    export_enabled = provider_capability_flag_enabled(
        capabilities, CAPABILITY_PLUGIN_EXPORT,
    )
    _warn_inert_component_flags(capabilities, export_enabled, log)
    if export_enabled and agent_meta_root is None:
        log.warning("plugin-export: no agent-meta root -- plugin manifest not written")
        return

    desired = _desired_plugin_files(
        config,
        Path(agent_meta_root) if agent_meta_root is not None else None,
        provider_config,
        capabilities,
        project_root=project_root,
        log=log,
    )
    _reconcile_plugin_dir(plugin_dir, index_path, desired, project_root, log, dry_run)
