"""Agent-meta Backup & Restore System.

Creates timestamped, labelled zip archives of all generated provider directories
plus the project configuration. Supports listing, restoring, deleting and
pruning backups with configurable retention policies.

Config in project.yaml:

    backup:
      enabled: true
      dir: .backup/agent-meta
      retention:
        max_backups: 10
        max_age_days: 30
      auto-backup-before-sync: false

CLI:
    python scripts/sync.py --backup [--backup-label "My label"] [Provider...]
    python scripts/sync.py --restore <archive.zip>
    python scripts/sync.py --list-backups
    python scripts/sync.py --delete-backup <archive.zip>
    python scripts/sync.py --prune-backups

The deactivation module delegates zip/restore to this module for consistency.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

from .io import invalidate_yaml_cache
from .log import SyncLog
from .repo_containment import TmpSinkError, resolve_output_dir
from .tmp_paths import resolve_tmp_paths

DEFAULT_BACKUP_DIR = ".backup/agent-meta"
DEFAULT_MAX_BACKUPS = 10
DEFAULT_MAX_AGE_DAYS = 30
MANIFEST_FILENAME = "manifest.json"


def _get_backup_config(config: dict) -> dict:
    """Return the backup config block with defaults applied.

    Works on a copy: the caller's ``config`` (and its nested ``retention``
    mapping) is never mutated.
    """
    raw = config.get("backup", {})
    bc = dict(raw) if isinstance(raw, dict) else {}
    bc.setdefault("enabled", True)
    bc.setdefault("dir", DEFAULT_BACKUP_DIR)
    raw_retention = bc.get("retention")
    retention = dict(raw_retention) if isinstance(raw_retention, dict) else {}
    bc["retention"] = retention
    retention.setdefault("max_backups", DEFAULT_MAX_BACKUPS)
    retention.setdefault("max_age_days", DEFAULT_MAX_AGE_DAYS)
    return bc


def _get_provider_root_dir(provider: str, provider_config: dict) -> str | None:
    """Derive the provider's root directory from its agents_dir."""
    pc = provider_config.get(provider, {})
    agents_dir = pc.get("agents_dir", "")
    if not agents_dir:
        return None
    path = Path(agents_dir)
    parent = str(path.parent) if path.parent != Path(".") else str(path)
    if not parent or parent == ".":
        return None
    return parent.replace("\\", "/") + "/"


def _relative_path(path: Path, root: Path) -> str:
    """Return a forward-slash relative path string."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


class BackupPathError(ValueError):
    """Raised when a manifest-supplied or archive-member path is unsafe (#1591)."""


def _validate_relative_variant(raw: str, *, field: str, original: str) -> list[str]:
    """Validate one variant of a project-relative path and return its parts."""
    normalized = raw.replace("\\", "/")
    if normalized.startswith("/"):
        raise BackupPathError(f"{field}: absolute path not allowed: {original!r}")
    # Drive-qualified paths (``C:/x``, ``C:x``) never belong in a
    # project-relative manifest reference.
    if len(normalized) >= 2 and normalized[1] == ":" and normalized[0].isalpha():
        raise BackupPathError(f"{field}: drive-qualified path not allowed: {original!r}")
    parts = normalized.split("/")
    if any(part == ".." for part in parts):
        raise BackupPathError(f"{field}: '..' path component not allowed: {original!r}")
    cleaned = [part for part in parts if part not in ("", ".")]
    if not cleaned:
        raise BackupPathError(f"{field}: path resolves to the project root: {original!r}")
    return cleaned


def _normalize_relative_path(value: object, *, field: str) -> str:
    """Return a cleaned project-relative POSIX path or raise BackupPathError.

    The manifest and zip member list are untrusted archive content: reject
    empty paths, NUL bytes, absolute/drive paths, ``..`` components (also in
    percent-encoded or mixed-separator form) and paths that collapse to the
    project root itself.
    """
    if not isinstance(value, str):
        raise BackupPathError(
            f"{field}: expected a string path, got {type(value).__name__}"
        )
    if not value or not value.strip():
        raise BackupPathError(f"{field}: path must not be empty")
    if "\x00" in value:
        raise BackupPathError(f"{field}: path contains a NUL byte: {value!r}")

    cleaned = _validate_relative_variant(value, field=field, original=value)
    # Inspect the percent-decoded variant too so ``%2e%2e`` or ``%2f`` cannot
    # slip past the component checks.
    decoded = unquote(value)
    if decoded != value:
        _validate_relative_variant(decoded, field=field, original=value)
    return "/".join(cleaned)


def _resolve_contained_path(
    project_root: Path,
    value: object,
    *,
    field: str,
    allow_root: bool = False,
) -> tuple[str, Path]:
    """Validate *value* and resolve it strictly inside *project_root*.

    ``resolve()`` follows symlinks, so an intermediate symlink escaping the
    project root is rejected as well. Returns ``(cleaned_relative, resolved)``.
    """
    cleaned = _normalize_relative_path(value, field=field)
    root_resolved = project_root.resolve()
    candidate = (root_resolved / cleaned).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        raise BackupPathError(
            f"{field}: path escapes project root: {value!r} -> {candidate}"
        ) from None
    if not allow_root and candidate == root_resolved:
        raise BackupPathError(f"{field}: path resolves to the project root: {value!r}")
    return cleaned, candidate


def _guard_rmtree_target(project_root: Path, target_dir: Path) -> None:
    """Defense in depth: never delete project_root or anything outside it."""
    root_resolved = project_root.resolve()
    resolved = target_dir.resolve()
    if resolved == root_resolved:
        raise BackupPathError(
            f"refusing to delete project root: {resolved}"
        )
    try:
        resolved.relative_to(root_resolved)
    except ValueError:
        raise BackupPathError(
            f"refusing to delete path outside project root: {resolved}"
        ) from None


def _member_under_directory(member: str, directory: str) -> bool:
    """True if a zip member path lies inside *directory* (project-relative).

    Archive members are stored relative to the project root (e.g.
    ``.claude/agents/developer.md``), while the manifest records a provider's
    *root directory* (e.g. ``.claude/``) -- never its provider key. Matching
    members against the provider key (issue #804) found nothing and silently
    restored an empty set.
    """
    member_norm = member.replace("\\", "/").lstrip("/")
    dir_norm = directory.replace("\\", "/").strip("/")
    if not dir_norm:
        return False
    return member_norm == dir_norm or member_norm.startswith(dir_norm + "/")


def _provider_skippable_in_manifest(manifest: dict, target: str) -> bool:
    """Return True when a missing archive directory is expected for ``target``.

    A provider is skippable in a default restore only if the manifest
    explicitly records it as not backed up (``backed_up: false``), as a legacy
    manifest with ``exists: false``, or as a legacy entry that carries neither
    flag at all. A provider marked ``backed_up: true`` / ``exists: true`` must
    have archive members; otherwise the archive is damaged and restore fails.
    """
    providers = manifest.get("providers", {}) if isinstance(manifest, dict) else {}
    pinfo = providers.get(target) if isinstance(providers, dict) else None
    if not isinstance(pinfo, dict):
        # No manifest metadata for this provider (legacy/inferred archive):
        # keep the historical skip behavior.
        return True
    backed_up = pinfo.get("backed_up")
    exists = pinfo.get("exists")
    if backed_up is not None:
        return backed_up is False
    if exists is not None:
        return exists is False
    return True


def _build_manifest(
    backup_name: str,
    label: str | None,
    providers: list[str],
    project_root: Path,
    provider_config: dict,
    source_version: str,
    extra_files: dict[str, str],
) -> dict:
    """Build the metadata manifest for a backup archive."""
    manifest: dict = {
        "name": backup_name,
        "created": datetime.now(timezone.utc).isoformat(),
        "agent_meta_version": source_version,
        "label": label or "",
        "providers": {},
        "config_file": None,
        "extra_files": [],
    }

    for provider in providers:
        root_dir = _get_provider_root_dir(provider, provider_config)
        if root_dir:
            provider_dir = project_root / root_dir
            manifest["providers"][provider] = {
                "directory": root_dir,
                "exists": provider_dir.exists(),
            }

    for filename, _rel in extra_files.items():
        manifest["extra_files"].append({"file": filename, "relative": _rel})
        if filename == ".meta-config/project.yaml":
            manifest["config_file"] = ".meta-config/project.yaml"

    return manifest


def _archive_name(prefix: str = "agent-meta-backup") -> str:
    """Generate a timestamped archive name with microsecond precision (#582).

    Second-only precision collided when multiple backups were created
    within the same second (e.g. deactivating several providers back to
    back), silently overwriting the earlier archive.
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")  # noqa: DTZ005
    return f"{prefix}_{ts}"


def _unique_archive_name(backup_dir: Path, prefix: str = "agent-meta-backup") -> str:
    """Return an archive name guaranteed not to already exist in backup_dir.

    Microsecond precision alone makes collisions exceedingly rare, but a
    defensive counter suffix still guards against coarse filesystem/clock
    resolution instead of silently overwriting an existing backup (#582).
    """
    name = _archive_name(prefix)
    if not (backup_dir / f"{name}.zip").exists():
        return name
    counter = 2
    while (backup_dir / f"{name}_{counter}.zip").exists():
        counter += 1
    return f"{name}_{counter}"


#: ``<prefix>_<YYYYmmdd>_<HHMMSS>_<microseconds>[_<counter>]`` -- the shape
#: :func:`_archive_name`/:func:`_unique_archive_name` produce.
_ARCHIVE_NAME_RE = re.compile(
    r"^(?P<prefix>.*?)_(?P<timestamp>\d{8}_\d{6}_\d{6})(?:_(?P<counter>\d+))?$"
)


def _parse_archive_metadata(name: str) -> dict:
    """Extract prefix/timestamp info from an archive filename.

    The timestamp carries microseconds (#582), so a naive ``rsplit("_", 2)``
    read the microsecond field as a provider name. The provider is part of
    the prefix -- deactivation passes it as ``archive_prefix`` -- so
    ``provider`` is kept as an (always empty) compatibility key.
    """
    result = {"name": name, "prefix": "", "timestamp": "", "provider": ""}
    match = _ARCHIVE_NAME_RE.match(Path(name).stem)
    if match:
        result["prefix"] = match.group("prefix")
        result["timestamp"] = match.group("timestamp")
    return result


def _zip_directory(source_dir: Path, zip_path: Path) -> Path:
    """Zip source_dir's contents into zip_path using only absolute paths.

    ``shutil.make_archive(root_dir=...)`` internally does a transient
    ``os.chdir(root_dir)`` for the duration of the call — a process-wide
    side effect. Harmless for today's single-run CLI, but not safe if
    backups ever run concurrently on separate threads (#586). Building the
    zip directly with ``zipfile`` avoids touching the process CWD at all.
    """
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(source_dir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(source_dir).as_posix())
    return zip_path


def list_backups(
    project_root: Path,
    config: dict,
    provider_config: dict,
) -> dict:
    """Return all available backups with metadata.

    Returns a dict with:
        - backup_dir: relative path to backup directory
        - count: total number of backup archives
        - archives: list of archive metadata dicts
    """
    bc = _get_backup_config(config)
    backup_dir_name = bc["dir"]
    backup_dir = project_root / backup_dir_name

    result: dict = {
        "backup_dir": backup_dir_name,
        "exists": backup_dir.exists(),
        "count": 0,
        "archives": [],
        "retention": {
            "max_backups": bc["retention"]["max_backups"],
            "max_age_days": bc["retention"]["max_age_days"],
        },
    }

    if not backup_dir.exists():
        return result

    archives: list[dict] = []
    for f in sorted(backup_dir.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            stat = f.stat()
            size_mb = stat.st_size / (1024 * 1024)
            info: dict = {
                "name": f.name,
                "path": _relative_path(f, project_root),
                "size_bytes": stat.st_size,
                "size_mb": round(size_mb, 2),
                "created": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            }
            meta = _parse_archive_metadata(f.name)
            info.update(meta)

            # Try to read manifest from inside the zip for richer info
            try:
                with zipfile.ZipFile(f, "r") as zf:
                    if MANIFEST_FILENAME in zf.namelist():
                        manifest_data = json.loads(zf.read(MANIFEST_FILENAME).decode("utf-8"))
                        info["label"] = manifest_data.get("label", "")
                        info["providers"] = list(manifest_data.get("providers", {}).keys())
                        info["agent_meta_version"] = manifest_data.get("agent_meta_version", "")
            except Exception:  # noqa: BLE001
                info["label"] = ""
                info["providers"] = []

            archives.append(info)
        except OSError:
            continue

    result["count"] = len(archives)
    result["archives"] = archives
    return result


def _backup_staging(
    project_root: Path,
    config: dict,
    log: SyncLog,
) -> tempfile.TemporaryDirectory:
    """Return the staging context for a backup archive (AC-09/AC-10).

    With an enabled tmp-sink the staging directory lives under
    ``<absolute>/backup-staging`` (resolved through
    :func:`lib.repo_containment.resolve_output_dir`, never the system temp).
    A *disabled* sink is the only sanctioned fallback: the staging area then
    moves to the system temp directory and a ``backup.staging-system-temp``
    WARNING makes that explicit (a backup never blocks on a disabled sink).

    Every other resolver error aborts the backup with
    ``backup.tmp-sink.invalid-path`` instead of silently using the system
    temp; the caller maps the raised :class:`TmpSinkError` to a non-zero exit.
    """
    try:
        # Resolve first so an invalid *path* aborts even while the sink is
        # disabled (IC-03), before resolve_output_dir would report
        # ``tmp-sink.disabled``.
        resolve_tmp_paths(project_root, config)
        staging_parent = resolve_output_dir(project_root, config, "backup-staging")
    except TmpSinkError as exc:
        if exc.code == "tmp-sink.disabled":
            log.warning(
                "backup.staging-system-temp: tmp-sink is disabled; staging "
                "the backup in the system temp directory"
            )
            return tempfile.TemporaryDirectory()
        raise TmpSinkError(
            "backup.tmp-sink.invalid-path",
            f"cannot stage the backup inside the tmp-sink: {exc.message}",
        ) from exc

    staging_parent.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=str(staging_parent))


def create_backup(
    project_root: Path,
    providers: list[str] | None,
    provider_config: dict,
    config: dict,
    log: SyncLog,
    label: str | None = None,
    dry_run: bool = False,
    source_version: str = "",
    backup_dir_name: str | None = None,
    archive_prefix: str = "agent-meta-backup",
) -> dict:
    """Create a timestamped backup zip of provider directories and project config.

    The archive contains:
        - manifest.json (metadata)
        - .meta-config/project.yaml (project configuration)
        - Each provider's root directory (if it exists)

    Args:
        project_root: Root of the project being backed up.
        providers: Provider names to include, None or empty for all known.
        provider_config: Loaded provider configuration.
        config: Project configuration dict.
        log: Sync log instance.
        label: Optional human-readable label for the backup.
        dry_run: If True, only report what would happen.
        source_version: Agent-meta version string for the manifest.
        backup_dir_name: Optional override of the backup directory (relative to
            the project root). Defaults to ``backup.dir`` from project.yaml.
            Deactivation passes its own ``provider-deactivation.backup-dir`` so
            backup and restore agree on one location (issue #805).
        archive_prefix: Filename prefix for the archive. Defaults to
            ``agent-meta-backup``; single-provider backups use the provider name
            so the matching restore lookup can find them (issue #805).

    Returns:
        Dict with backup result including archive path and included providers.
    """
    bc = _get_backup_config(config)
    backup_dir_name = backup_dir_name or bc["dir"]
    backup_dir = project_root / backup_dir_name

    if providers is None or not providers:
        targets = list(provider_config.keys())
    else:
        targets = [p for p in providers if p in provider_config]

    archive_name = _unique_archive_name(backup_dir, archive_prefix)
    zip_path = backup_dir / (archive_name + ".zip")

    # Build manifest
    extra_files: dict[str, str] = {}
    # Local meta-config that is part of a usable environment: the project
    # config and, when present, the gitignored local secrets file. The
    # secrets file lives inside the (gitignored) backup archive, and only
    # its relative path is ever logged -- never its contents.
    for rel_name in (".meta-config/project.yaml", ".meta-config/secrets.local.yaml"):
        candidate = project_root / rel_name
        if candidate.exists():
            extra_files[rel_name] = _relative_path(candidate, project_root)

    manifest = _build_manifest(
        archive_name, label, targets, project_root, provider_config,
        source_version, extra_files,
    )

    if dry_run:
        log.note("backup", f"DRY-RUN: would create backup '{archive_name}.zip'")
        log.note("backup", f"  providers: {', '.join(targets)}")
        log.note("backup", f"  config: {'yes' if extra_files else 'no'}")
        if label:
            log.note("backup", f"  label: {label}")
        return {
            "success": True,
            "archive": _relative_path(zip_path, project_root),
            "providers": targets,
            "config_included": bool(extra_files),
            "label": label,
            "manifest": manifest,
            "dry_run": True,
        }

    backup_dir.mkdir(parents=True, exist_ok=True)

    with _backup_staging(project_root, config, log) as tmpdir:
        tmp = Path(tmpdir)

        # Write manifest
        manifest_path = tmp / MANIFEST_FILENAME
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        # Copy project.yaml
        for filename, rel_path in extra_files.items():
            src = project_root / rel_path
            if src.exists():
                dst = tmp / filename
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

        # Copy provider directories
        included: list[str] = []
        for provider in targets:
            root_dir = _get_provider_root_dir(provider, provider_config)
            if not root_dir:
                log.warning(f"backup: cannot determine root directory for '{provider}'")
                continue
            src_dir = project_root / root_dir
            if not src_dir.exists():
                log.note("backup", f"provider directory not found, skipping: {root_dir}")
                manifest["providers"][provider]["backed_up"] = False
                continue

            dst_dir = tmp / root_dir
            dst_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src_dir, dst_dir, symlinks=False, dirs_exist_ok=True)
            manifest["providers"][provider]["backed_up"] = True
            included.append(provider)

        # Update manifest with final state and write again
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        # Create zip archive
        created = _zip_directory(tmp, zip_path)

    zip_file = Path(created)
    size_mb = zip_file.stat().st_size / (1024 * 1024)
    log.note("backup", f"created '{_relative_path(zip_file, project_root)}' "
             f"({round(size_mb, 2)} MB, {len(included)} providers)")

    # Apply retention
    pruned = _prune_backups(backup_dir, bc["retention"]["max_backups"], log)

    return {
        "success": True,
        "archive": _relative_path(zip_file, project_root),
        "size_mb": round(size_mb, 2),
        "providers": included,
        "config_included": bool(extra_files),
        "label": label,
        "manifest": manifest,
        "pruned": pruned,
    }


def restore_backup(
    project_root: Path,
    archive_name: str,
    provider_config: dict,
    config: dict,
    log: SyncLog,
    providers: list[str] | None = None,
    force: bool = False,
    dry_run: bool = False,
    backup_dir_name: str | None = None,
) -> dict:
    """Restore provider directories and optionally project config from a backup.

    Args:
        project_root: Root of the project.
        archive_name: Name of the zip file to restore (without path, or relative).
        provider_config: Loaded provider configuration.
        config: Project configuration dict.
        log: Sync log instance.
        providers: Which providers to restore (None = all in archive).
        force: If True, overwrite existing directories.
        dry_run: If True, only report what would happen.
        backup_dir_name: Optional backup directory override (relative to the
            project root); defaults to ``backup.dir``. Deactivation passes its
            own backup dir so deactivate/activate agree (issue #805).

    Returns:
        Dict with restore results per provider and config.
    """
    bc = _get_backup_config(config)
    backup_dir_name = backup_dir_name or bc["dir"]
    backup_dir = project_root / backup_dir_name

    # Resolve archive path
    archive_path = backup_dir / archive_name
    if not archive_path.exists():
        # Try as full path
        archive_path = Path(archive_name)
        if not archive_path.exists():
            return {"success": False, "error": f"archive not found: {archive_name}"}

    result: dict = {
        "success": True,
        "archive": _relative_path(archive_path, project_root),
        "provider_results": {},
        "config_restored": False,
    }

    # Read manifest
    manifest: dict = {}
    archive_names: list[str] = []
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            names = zf.namelist()
            archive_names = names
            if MANIFEST_FILENAME in names:
                manifest = json.loads(zf.read(MANIFEST_FILENAME).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "error": f"failed to read archive: {exc}"}

    archive_providers = list(manifest.get("providers", {}).keys()) if manifest else []
    if not archive_providers:
        # Fallback: infer from directory structure in zip
        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                names = zf.namelist()
                archive_providers = []
                for n in names:
                    parts = n.split("/")
                    if parts[0].startswith(".") and len(parts) > 1:
                        candidate = parts[0] + "/"
                        if candidate not in archive_providers:
                            archive_providers.append(candidate)
                log.note("backup", f"inferred providers from archive: {archive_providers}")
        except (OSError, zipfile.BadZipFile) as e:
            # Best-effort inference only — this only narrows down which
            # provider directories to restore when the manifest itself has
            # no `providers` key (older/hand-crafted archives). A corrupt or
            # unreadable zip surfaces later anyway when the actual restore
            # step below tries to open the same archive_path.
            log.debug("backup", f"could not infer providers from archive: {type(e).__name__}: {e}")  # noqa: PLE1205

    def _abort_unsafe(message: str) -> dict:
        """Fail closed before any filesystem mutation (#1591)."""
        log.error("backup", message)
        result["success"] = False
        result["error"] = message
        return result

    # Validate every path coming from the untrusted archive *before* the first
    # mutation (rmtree/write/extract). Any escape aborts the whole restore.
    validated_members: dict[str, str] = {}
    try:
        for member in archive_names:
            stripped = member[:-1] if member.endswith("/") else member
            cleaned, _resolved = _resolve_contained_path(
                project_root, stripped, field=f"archive member {member!r}"
            )
            validated_members[member] = cleaned
    except BackupPathError as exc:
        return _abort_unsafe(f"unsafe archive path: {exc}")

    # Provider key -> archived root directory (e.g. "Claude" -> ".claude").
    manifest_dirs: dict[str, str] = {}
    try:
        for pname, pinfo in (manifest.get("providers", {}) or {}).items():
            if isinstance(pinfo, dict) and pinfo.get("directory"):
                cleaned, _resolved = _resolve_contained_path(
                    project_root,
                    pinfo["directory"],
                    field=f"manifest providers.{pname}.directory",
                )
                manifest_dirs[pname] = cleaned
    except BackupPathError as exc:
        return _abort_unsafe(f"unsafe manifest path: {exc}")

    # Restore extra meta-config files (project config + local secrets).
    extra_entries = list(manifest.get("extra_files") or []) if manifest else []
    if not extra_entries and manifest and ".meta-config/project.yaml" in archive_names:
        extra_entries = [{"file": ".meta-config/project.yaml",
                          "relative": ".meta-config/project.yaml"}]

    validated_extra: list[tuple[str, str, Path]] = []
    try:
        for idx, entry in enumerate(extra_entries):
            if not isinstance(entry, dict):
                raise BackupPathError(
                    f"manifest extra_files[{idx}]: expected an object, got "
                    f"{type(entry).__name__}"
                )
            member = entry.get("file")
            if not isinstance(member, str) or not member:
                raise BackupPathError(
                    f"manifest extra_files[{idx}].file: missing path"
                )
            _resolve_contained_path(
                project_root, member, field=f"manifest extra_files[{idx}].file"
            )
            rel_target = entry.get("relative") or member
            cleaned_rel, resolved_target = _resolve_contained_path(
                project_root,
                rel_target,
                field=f"manifest extra_files[{idx}].relative",
            )
            if member not in archive_names:
                continue
            validated_extra.append((member, cleaned_rel, resolved_target))
    except BackupPathError as exc:
        return _abort_unsafe(f"unsafe manifest path: {exc}")

    explicit_selection = bool(providers)
    restore_targets = providers if providers else archive_providers
    if isinstance(restore_targets, list):
        restore_targets = [p for p in restore_targets if isinstance(p, str)]
        # Normalize: strip trailing slash
        restore_targets = [p.rstrip("/") for p in restore_targets]

    # Build a validated restore plan before mutating anything (#1591).
    restore_plans: list[dict] = []
    try:
        for target in restore_targets:
            # Resolve the archived directory that belongs to this provider. The
            # manifest records it (e.g. ".claude/"); fall back to the provider
            # config, then to the target name itself for legacy archives whose
            # provider keys were directory names.
            raw_candidates: list[str] = []
            manifest_dir = manifest_dirs.get(target)
            if manifest_dir:
                raw_candidates.append(manifest_dir)
            provider_root_dir = _get_provider_root_dir(target, provider_config)
            if provider_root_dir:
                raw_candidates.append(provider_root_dir.rstrip("/"))
            raw_candidates.append(target)

            candidates: list[str] = []
            for cand in raw_candidates:
                if not cand:
                    continue
                cleaned, _resolved = _resolve_contained_path(
                    project_root,
                    cand,
                    field=f"restore candidate for provider '{target}'",
                )
                candidates.append(cleaned)

            match_dir = next(
                (d for d in candidates
                 if any(_member_under_directory(m, d) for m in archive_names)),
                candidates[0] if candidates else "",
            )
            members = [m for m in archive_names if _member_under_directory(m, match_dir)]

            if not members:
                if not explicit_selection and _provider_skippable_in_manifest(
                    manifest, target
                ):
                    # The manifest lists every known provider, including
                    # providers that were not present when the backup was
                    # created (``backed_up: false`` / legacy ``exists: false``)
                    # and have no files in the archive. A default restore must
                    # not report those as failures (#1675). Providers the
                    # manifest marks as backed up/existing (or legacy manifests
                    # without flags) still fail when the archive has no files
                    # for them -- a damaged archive must not be masked.
                    continue
                restore_plans.append({
                    "target": target,
                    "error": (
                        f"no files for provider '{target}' "
                        f"(directory '{match_dir}') in archive"
                    ),
                })
                continue

            _cleaned_match, target_dir = _resolve_contained_path(
                project_root,
                match_dir,
                field=f"manifest directory for provider '{target}'",
            )
            restore_plans.append({
                "target": target,
                "match_dir": match_dir,
                "members": members,
                "target_dir": target_dir,
            })
    except BackupPathError as exc:
        return _abort_unsafe(f"unsafe manifest path: {exc}")

    for plan in restore_plans:
        target = plan["target"]
        prov_result: dict = {"provider": target, "restored": False}
        if plan.get("error"):
            prov_result["error"] = plan["error"]
            result["provider_results"][target] = prov_result
            continue

        match_dir = plan["match_dir"]
        members = plan["members"]
        target_dir = plan["target_dir"]

        if dry_run:
            log.note("backup", f"DRY-RUN: would restore '{match_dir}' from archive")
            prov_result["restored"] = True
            prov_result["files_restored"] = len(members)
            result["provider_results"][target] = prov_result
            continue

        try:
            # Without --force, extract over the existing tree (merge). With
            # --force, replace it first for a clean restore.
            if force and target_dir.exists():
                _guard_rmtree_target(project_root, target_dir)
                shutil.rmtree(target_dir)
            with zipfile.ZipFile(archive_path, "r") as zf:
                for member in members:
                    zf.extract(member, str(project_root))
                    # In-place rewrite (admin-server restores in-process).
                    invalidate_yaml_cache(project_root / validated_members[member])
            log.note(
                "backup",
                f"restored '{match_dir}' for provider '{target}' ({len(members)} files)",
            )
            prov_result["restored"] = True
            prov_result["files_restored"] = len(members)
        except Exception as exc:  # noqa: BLE001 -- extraction can fail in many ways (zip/OS/path)
            error = f"{type(exc).__name__}: {exc}"
            log.warning(f"backup: failed to restore '{match_dir}' for provider '{target}': {error}")
            prov_result["error"] = error
        result["provider_results"][target] = prov_result

    if validated_extra and not dry_run:
        restored_extra: list[str] = []
        for member, rel_target, target_file in validated_extra:
            display = rel_target.rsplit("/", 1)[-1]
            try:
                target_file.parent.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(archive_path, "r") as zf, zf.open(member) as src:
                    target_file.write_bytes(src.read())
                invalidate_yaml_cache(target_file)
                restored_extra.append(rel_target)
                if rel_target == ".meta-config/project.yaml":
                    result["config_restored"] = True
                log.note("backup", f"restored {display} from backup")
            except (OSError, zipfile.BadZipFile, KeyError) as e:
                # An extra-file restore failure must not undo the provider
                # restore that already succeeded; it is surfaced via
                # result["config_restore_error"] (#583) and a non-zero exit.
                error = f"{type(e).__name__}: {e}"
                log.error("backup", f"could not restore {display}: {error}")  # noqa: PLE1205
                result["config_restore_error"] = error
        if restored_extra:
            result["extra_files_restored"] = restored_extra

    failures = [
        f"{name}: {info.get('error', 'not restored')}"
        for name, info in result["provider_results"].items()
        if not info.get("restored")
    ]
    if failures:
        result["success"] = False
        result["errors"] = failures
    if result.get("config_restore_error"):
        result["success"] = False

    return result


def _resolve_delete_target(
    project_root: Path,
    backup_dir: Path,
    archive_name: object,
) -> Path:
    """Resolve *archive_name* to a deletable path strictly inside *backup_dir*.

    ``archive_name`` reaches this function from the CLI and the Admin-UI, i.e.
    from outside the module. The pre-#1593 fallback accepted any existing path
    (``Path(archive_name)``), so ``--delete-backup /etc/passwd`` (or any
    relative path that happened to exist) deleted an arbitrary file. Both the
    primary lookup and the legacy fallback are now validated: absolute paths,
    drive-qualified paths and anything whose ``resolve()`` (symlinks included)
    leaves the backup root are rejected with :class:`BackupPathError`.
    """
    if not isinstance(archive_name, str) or not archive_name.strip():
        raise BackupPathError("empty archive name")
    if "\x00" in archive_name:
        raise BackupPathError(f"archive name contains NUL: {archive_name!r}")
    normalized = archive_name.replace("\\", "/")
    if normalized.startswith("/"):
        raise BackupPathError(f"absolute path not allowed: {archive_name!r}")
    if len(normalized) >= 2 and normalized[1] == ":" and normalized[0].isalpha():
        raise BackupPathError(f"drive-qualified path not allowed: {archive_name!r}")

    root_resolved = backup_dir.resolve()
    candidates = [backup_dir / normalized]
    if not (candidates[0].exists() or candidates[0].is_symlink()):
        # Legacy fallback: a project-root-relative path (e.g.
        # ".backup/agent-meta/<name>.zip") is still accepted, but only when it
        # stays inside the backup root.
        candidates.append(Path(project_root) / normalized)

    for candidate in candidates:
        # Containment is checked on the *resolved* path (symlinks included), so
        # a link escaping the backup root is rejected. The unresolved candidate
        # is returned: unlinking never follows the final symlink, so a link
        # inside the root is removed as a link, not as its target.
        resolved = candidate.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            raise BackupPathError(
                f"archive outside backup directory: {archive_name!r}"
            ) from None
        if candidate.exists() or candidate.is_symlink():
            return candidate
    raise BackupPathError(f"archive not found: {archive_name!r}")


def delete_backup(
    project_root: Path,
    archive_name: str,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
) -> dict:
    """Delete a specific backup archive.

    Only archives inside the configured backup directory can be deleted; a
    name that resolves outside it is rejected (#1593 S2).

    Args:
        project_root: Project root directory.
        archive_name: Name or relative path of the archive to delete.
        config: Project configuration dict.
        log: Sync log instance.
        dry_run: If True, only report what would happen.

    Returns:
        Dict with success status.
    """
    bc = _get_backup_config(config)
    backup_dir_name = bc["dir"]
    backup_dir = project_root / backup_dir_name

    try:
        archive_path = _resolve_delete_target(project_root, backup_dir, archive_name)
    except BackupPathError as exc:
        return {"success": False, "error": str(exc)}

    if dry_run:
        log.note("backup", f"DRY-RUN: would delete '{_relative_path(archive_path, project_root)}'")
        return {"success": True, "deleted": _relative_path(archive_path, project_root), "dry_run": True}

    try:
        size_mb = archive_path.stat().st_size / (1024 * 1024)
        archive_path.unlink()
        log.note("backup", f"deleted '{_relative_path(archive_path, project_root)}' "
                 f"({round(size_mb, 2)} MB)")
        return {"success": True, "deleted": _relative_path(archive_path, project_root),
                "size_mb": round(size_mb, 2)}
    except Exception as exc:  # noqa: BLE001
        return {"success": False, "error": str(exc)}


def prune_backups(
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
) -> dict:
    """Delete old backups according to retention policy.

    Keeps at most max_backups archives (most recent) and deletes anything
    older than max_age_days.

    Returns:
        Dict with pruning results.
    """
    bc = _get_backup_config(config)
    backup_dir_name = bc["dir"]
    backup_dir = project_root / backup_dir_name
    max_backups = bc["retention"]["max_backups"]
    max_age_days = bc["retention"]["max_age_days"]

    if not backup_dir.exists():
        return {"success": True, "pruned": 0, "message": "no backup directory"}

    archives = sorted(
        backup_dir.glob("*.zip"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    to_delete: list[Path] = []
    cutoff = datetime.now() - timedelta(days=max_age_days)  # noqa: DTZ005

    for i, archive in enumerate(archives):
        try:
            mtime = datetime.fromtimestamp(archive.stat().st_mtime)  # noqa: DTZ006
        except OSError:
            continue
        if i >= max_backups or mtime < cutoff:
            to_delete.append(archive)

    if dry_run:
        log.note("backup", f"DRY-RUN: would prune {len(to_delete)} backup(s)")
        for a in to_delete:
            log.note("backup", f"  would delete: {a.name}")
        return {"success": True, "pruned": len(to_delete), "dry_run": True,
                "files": [a.name for a in to_delete]}

    # One retention decision, one deletion pass: reuse the ``to_delete``
    # snapshot the dry-run already reports instead of re-globbing and
    # re-sorting the directory for count and age pruning separately.
    deleted = 0
    for archive in to_delete:
        try:
            archive.unlink()
            deleted += 1
            log.note("backup", f"pruned: {archive.name}")
        except OSError:
            continue

    return {"success": True, "pruned": deleted}


def _prune_backups(backup_dir: Path, max_backups: int, log: SyncLog) -> int:
    """Internal: delete excess backups beyond max_backups (most recent kept)."""
    archives = sorted(
        backup_dir.glob("*.zip"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    deleted = 0
    for old in archives[max_backups:]:
        try:
            old.unlink()
            deleted += 1
            log.note("backup", f"pruned (count): {old.name}")
        except OSError:
            continue
    return deleted


# ---------------------------------------------------------------------------
# Compatibility with deactivation module
# These delegate to the backup module so all zip/restore uses the same code.
# ---------------------------------------------------------------------------


def backup_provider_dir(
    project_root: Path,
    provider: str,
    provider_config: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
    source_version: str = "",
    backup_dir_name: str | None = None,
) -> Path | None:
    """Backup a single provider directory (used by deactivation).

    Delegates to create_backup for a single provider. Returns the archive path.
    The archive is written into ``backup_dir_name`` (defaults to ``backup.dir``)
    and prefixed with the provider name so ``restore_provider_dir`` can find it
    again (issue #805).
    """
    result = create_backup(
        project_root, [provider], provider_config, config, log,
        label=f"deactivation:{provider}",
        dry_run=dry_run,
        source_version=source_version,
        backup_dir_name=backup_dir_name,
        archive_prefix=provider,
    )
    if result.get("success") and not dry_run:
        archive_path = project_root / result["archive"]
        return archive_path
    if dry_run:
        return project_root / result["archive"]
    return None


def restore_provider_dir(
    project_root: Path,
    provider: str,
    archive_name: str,
    provider_config: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
    backup_dir_name: str | None = None,
) -> bool:
    """Restore a single provider from a backup archive (used by deactivation).

    Args:
        archive_name: The zip file name to restore from.
        backup_dir_name: Optional backup directory override; defaults to
            ``backup.dir``. Deactivation passes its own backup dir (issue #805).

    Returns:
        True if restored successfully.
    """
    result = restore_backup(
        project_root, archive_name, provider_config, config, log,
        providers=[provider],
        dry_run=dry_run,
        backup_dir_name=backup_dir_name,
    )
    prov_result = result.get("provider_results", {}).get(provider, {})
    return prov_result.get("restored", False)
