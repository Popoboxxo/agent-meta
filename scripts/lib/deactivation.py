"""Provider deactivation: backup provider directories as zip and remove them.

Supports per-provider or all-provider deactivation controlled via project.yaml:

    provider-deactivation:
      enabled: true
      mode: selective          # "all" | "selective"
      providers: [Gemini]      # which providers to deactivate (ignored when mode=all)
      backup-dir: .backup/provider-deactivation

Zip/restore operations delegate to backup.py for unified backup handling.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from .backup import backup_provider_dir as _backup_single
from .backup import restore_provider_dir as _restore_single
from .io import _write_yaml, safe_delete_path
from .log import SyncLog
from .providers import (  # noqa: F401 - re-exported for callers
    ALL_PROVIDERS_KEYWORD,
    UnknownProviderName,
    validate_provider_names,
)

DEFAULT_BACKUP_DIR = ".backup/provider-deactivation"


def _get_provider_root_dir(provider: str, provider_config: dict) -> str | None:
    """Derive the provider's root directory from its agents_dir.

    Claude:    .claude/agents          -> .claude/
    Gemini:    .gemini/agents          -> .gemini/
    Opencode:  .opencode/agents        -> .opencode/
    Continue:  .continue/agents        -> .continue/
    Copilot:   .github/copilot/agents  -> .github/copilot/
    """
    pc = provider_config.get(provider, {})
    agents_dir = pc.get("agents_dir", "")
    if not agents_dir:
        return None
    path = Path(agents_dir)
    parent = str(path.parent) if path.parent != Path(".") else str(path)
    if not parent or parent == ".":
        return None
    return parent.replace("\\", "/") + "/"


def _get_deactivation_config(config: dict) -> dict:
    """Return the deactivation config block with defaults."""
    return config.get("provider-deactivation", {})


def _is_provider_deactivated(config: dict, provider: str) -> bool:
    """Check if a specific provider is deactivated."""
    dc = _get_deactivation_config(config)
    if not dc.get("enabled", False):
        return False
    mode = dc.get("mode", "all")
    if mode == "all":
        return True
    deactivated = dc.get("providers", [])
    if isinstance(deactivated, list):
        return provider in deactivated
    return False


def is_provider_active(config: dict, provider: str) -> bool:
    """Return True if the provider is not deactivated."""
    return not _is_provider_deactivated(config, provider)


def get_deactivated_providers(config: dict, provider_config: dict) -> list[str]:
    """Return list of currently deactivated provider names."""
    dc = _get_deactivation_config(config)
    if not dc.get("enabled", False):
        return []
    mode = dc.get("mode", "all")
    if mode == "all":
        return list(provider_config.keys())
    deactivated = dc.get("providers", [])
    if isinstance(deactivated, list):
        return [p for p in deactivated if p in provider_config]
    return []


def get_active_providers(config: dict, provider_config: dict) -> list[str]:
    """Return list of providers that are NOT deactivated."""
    from .providers import resolve_providers
    configured = resolve_providers(config, provider_config)
    dc = _get_deactivation_config(config)
    if not dc.get("enabled", False):
        return configured
    mode = dc.get("mode", "all")
    if mode == "all":
        return []
    deactivated = set(dc.get("providers", []) if isinstance(dc.get("providers"), list) else [])
    return [p for p in configured if p not in deactivated]


def get_deactivation_status(
    project_root: Path,
    config: dict,
    provider_config: dict,
) -> dict:
    """Return deactivation status for all providers.

    Returns a dict with per-provider status indicating whether the provider
    is deactivated, whether a backup exists, and file counts.
    """
    dc = _get_deactivation_config(config)
    backup_dir_name = dc.get("backup-dir", DEFAULT_BACKUP_DIR)
    backup_dir = project_root / backup_dir_name

    result: dict = {
        "enabled": dc.get("enabled", False),
        "mode": dc.get("mode", "all"),
        "deactivated_providers": dc.get("providers", []) if dc.get("mode") == "selective" else [],
        "backup_dir": backup_dir_name,
        "providers": {},
    }

    all_providers = list(provider_config.keys())
    for provider in all_providers:
        provider_root = _get_provider_root_dir(provider, provider_config)
        provider_dir = project_root / provider_root if provider_root else None
        dir_exists = provider_dir.exists() if provider_dir else False

        deactivated = _is_provider_deactivated(config, provider)

        backup_files = []
        backup_timestamps = []
        if backup_dir.exists():
            for f in sorted(backup_dir.glob(f"{provider}_*.zip")):
                backup_files.append(str(f.relative_to(project_root)))
                try:
                    backup_timestamps.append(
                        datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc).isoformat()
                    )
                except OSError:
                    backup_timestamps.append("unknown")

        result["providers"][provider] = {
            "deactivated": deactivated,
            "directory": str(provider_dir.relative_to(project_root)) if provider_dir and dir_exists else (provider_root or ""),
            "directory_exists": dir_exists,
            "backups": backup_files,
            "backup_timestamps": backup_timestamps,
        }

    return result


def resolve_deactivation_targets(
    providers: list[str],
    provider_config: dict,
) -> list[str]:
    """Resolve provider names: "all" or empty → all configured providers.

    Strict since S27: an unknown or malformed name raises
    :class:`UnknownProviderName` instead of being dropped. Valid input returns
    exactly the same list as before, so callers that pass registry names are
    unaffected.
    """
    return validate_provider_names(providers, provider_config)


def update_deactivation_config(
    config_path: Path,
    provider_config: dict,
    deactivated_providers: list[str],
    log: SyncLog,
    *,
    dry_run: bool = False,
    replace: bool = False,
) -> None:
    """Write (or update) the provider-deactivation block in project.yaml.

    Sets mode to 'selective'. By default (``replace=False``) the given
    providers are *added* to the existing deactivation list; with
    ``replace=True`` the list is replaced by exactly ``deactivated_providers``
    (used by reactivation, which must be able to *clear* entries — issue #805).
    When the resulting list is empty, sets enabled: false so all providers are
    active again.

    Always reads the BASE config (``load_config``) itself: this is a write-back
    path, so a local overlay value must never be persisted into the shared
    project.yaml (issue #832, AC-12b).
    """
    from .config import load_config

    config = load_config(config_path)
    dc = config.get("provider-deactivation", {})
    current = set(dc.get("providers", []) if isinstance(dc.get("providers"), list) else [])
    updated = set(deactivated_providers) if replace else current | set(deactivated_providers)

    if not updated:
        # No deactivated providers → disable deactivation
        config["provider-deactivation"] = {
            "enabled": False,
            "mode": "selective",
            "providers": [],
            "backup-dir": dc.get("backup-dir", DEFAULT_BACKUP_DIR),
        }
    else:
        config["provider-deactivation"] = {
            "enabled": True,
            "mode": "selective",
            "providers": sorted(updated),
            "backup-dir": dc.get("backup-dir", DEFAULT_BACKUP_DIR),
        }

    if dry_run:
        log.note("deactivation-config", f"DRY-RUN: would write provider-deactivation config to {config_path.name}")
        return

    _write_yaml(config_path, config, private=True)  # project.yaml may hold the admin token
    log.note("deactivation-config", f"updated provider-deactivation in {config_path.name}: "
             f"{', '.join(sorted(updated)) if updated else 'none (all active)'}")


def zip_provider_dir(
    project_root: Path,
    provider: str,
    provider_config: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
) -> Path | None:
    """Zip a provider's root directory into a timestamped backup archive.

    Delegates to backup.backup_provider_dir for unified archive creation.
    The archive is written into the deactivation backup directory (not the
    generic ``backup.dir``) and prefixed with the provider name, so
    ``activate_providers`` finds it again on reactivation (issue #805).
    """
    dc = _get_deactivation_config(config)
    backup_dir_name = dc.get("backup-dir", DEFAULT_BACKUP_DIR)
    return _backup_single(project_root, provider, provider_config, config, log,
                          dry_run, backup_dir_name=backup_dir_name)


def remove_provider_dir(
    project_root: Path,
    provider: str,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool = False,
    config: dict | None = None,
) -> bool | None:
    """Remove a provider's root directory.

    Returns True on success, False on an error (unsafe path, removal failed,
    unknown provider root) and None when the directory did not exist -- so a
    caller can tell "already gone" from "could not remove".

    #1020: before the root directory (and with it the agent-meta state file
    that records the managed keys) disappears, the runtime-gate keys this
    provider wrote into a SHARED document are rolled back — otherwise
    ``opencode.json`` keeps an unowned ``permission.edit/bash`` deny and
    ``default_agent`` after deactivation. The rollback is ownership- and
    state-guarded (``isolation.rollback_runtime_gate``): a foreign
    provider, or one without managed state, is a no-op. ``config`` is optional
    for positional compatibility; the rollback itself needs no project config.
    """
    provider_root = _get_provider_root_dir(provider, provider_config)
    if not provider_root:
        log.warning(f"deactivation: cannot determine root directory for provider '{provider}'")
        return False

    try:
        target_dir = safe_delete_path(project_root, provider_root)
    except ValueError as exc:
        log.error(
            str(provider_root),
            f"deactivation: refusing unsafe provider directory: {exc}",
        )
        return False

    from .isolation import rollback_runtime_gate

    rollback_runtime_gate(
        project_root, provider, provider_config, log, dry_run, config=config,
        include_isolation_deny=True,
    )

    if not target_dir.exists():
        log.note("deactivation", f"provider directory already removed: {provider_root}")
        return None

    if dry_run:
        log.note("deactivation", f"DRY-RUN: would remove '{provider_root}'")
        return True

    try:
        shutil.rmtree(target_dir)
        log.note("deactivation", f"removed provider directory: {provider_root}")
        return True
    except Exception as exc:  # noqa: BLE001
        log.error(str(provider_root), f"deactivation: failed to remove: {exc}")
        return False


def deactivate_providers(
    project_root: Path,
    providers: list[str],
    provider_config: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
) -> dict:
    """Deactivate one or more providers: zip their directories and remove them.

    Args:
        project_root: Project root directory.
        providers: List of provider names to deactivate, or empty/["all"] for all.
        provider_config: Loaded provider configuration.
        config: Project configuration dict.
        log: Sync log instance.
        dry_run: If True, only report what would be done.

    Returns:
        A dict with status per provider.

    Raises:
        UnknownProviderName: before the first backup or removal when any
            requested name is unknown/malformed (S27: no partial write for a
            typo in the list).
    """
    targets = resolve_deactivation_targets(providers, provider_config)

    results: dict = {}
    for provider in targets:
        provider_result: dict = {"provider": provider, "backed_up": False, "removed": False}

        zip_path = zip_provider_dir(project_root, provider, provider_config, config, log, dry_run)
        if zip_path:
            provider_result["backed_up"] = True
            provider_result["backup_file"] = str(zip_path.relative_to(project_root))

        removed = remove_provider_dir(project_root, provider, provider_config, log,
                                      dry_run, config=config)
        provider_result["removed"] = removed

        results[provider] = provider_result

    return results


def activate_providers(
    project_root: Path,
    providers: list[str],
    provider_config: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool = False,
) -> dict:
    """Activate (restore) one or more providers from backup zips.

    Delegates to backup.restore_backup for each provider, using the most
    recent backup archive found in the deactivation backup directory.

    Args:
        project_root: Project root directory.
        providers: List of provider names to activate, or empty for all.
        provider_config: Loaded provider configuration.
        config: Project configuration dict.
        log: Sync log instance.
        dry_run: If True, only report what would be done.

    Returns:
        A dict with status per provider.

    Raises:
        UnknownProviderName: before the first restore when any requested name is
            unknown/malformed. Unknown names used to be filtered out silently,
            so ``["Claude", "nope"]`` restored Claude and reported nothing
            about ``nope`` (S27).
    """
    targets = validate_provider_names(providers, provider_config)

    dc = _get_deactivation_config(config)
    backup_dir_name = dc.get("backup-dir", DEFAULT_BACKUP_DIR)
    backup_dir = project_root / backup_dir_name

    results: dict = {}
    for provider in targets:
        provider_result: dict = {"provider": provider, "restored": False, "backup_used": None}

        if not backup_dir.exists():
            provider_result["error"] = f"backup directory not found: {backup_dir_name}"
            results[provider] = provider_result
            continue

        def _mtime(path: Path) -> float:
            # An unreadable archive must not abort activation for every other
            # provider: sort it last instead of raising from the sort key.
            try:
                return path.stat().st_mtime
            except OSError:
                return float("-inf")

        backups = sorted(
            backup_dir.glob(f"{provider}_*.zip"),
            key=_mtime,
            reverse=True,
        )

        if not backups:
            provider_result["error"] = f"no backup found for provider '{provider}'"
            results[provider] = provider_result
            continue

        latest_backup = backups[0]
        provider_result["backup_used"] = str(latest_backup.relative_to(project_root))
        provider_result["restored"] = _restore_single(
            project_root, provider, latest_backup.name,
            provider_config, config, log, dry_run,
            backup_dir_name=backup_dir_name,
        )

        results[provider] = provider_result

    return results
