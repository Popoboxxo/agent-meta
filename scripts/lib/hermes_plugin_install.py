"""Install the generated Hermes plugin into the Hermes profile (IC-4, ADR 0020).

This module is the **only** writer into ``$HERMES_HOME/plugins/agent-meta``
(O2 boundary, AC-13). ``sync.py``, ``sync_pipeline.py`` and
``hermes_plugin.py`` must never import it: the project-side export owns the
project ``plugin_dir``, the install command owns the profile copy.

Contract (IC-4):

* Source: ``<project_root>/<plugin_dir>/agent-meta`` with a valid
  ``hermes-plugin-manifest.json`` (format, major version, name,
  ``requires_hermes``, ``files[]`` hashes, ``content-hash``, path
  containment). Nothing is rendered or resolved here.
* Target: ``--hermes-home`` > ``$HERMES_HOME`` > ``$HOME/.hermes``, then
  ``plugins/agent-meta``.
* Copied are exactly the ``files[]`` entries plus the manifest, each verified
  against its ``sha256`` after the copy, plus the ``.agent-meta-install.json``
  marker (``{plugin, format-version, version, content-hash}`` -- no timestamp,
  so two installs are byte-identical).
* Idempotence: same marker hash + every file present and intact ⇒
  ``unchanged`` without a write. A different hash ⇒ ``updated`` and the
  previously installed files that the new manifest no longer lists are
  removed.
* Foreign protection: an existing target without a valid marker for this
  plugin is refused unless ``--force``; a symlink target or a symlink in the
  target path is refused **even with** ``--force``. The same unresolved-path
  symmetry applies to the source tree: a symlink in the project plugin is
  refused (the Hermes loader follows links, so agent-meta must not create
  them -- O19 K3).
* Marker naming (O19 K2): ``.agent-meta-install.json`` is agent-meta's own
  provenance marker. Hermes writes its own ``plugins/.install-metadata.json``
  (source/revision/pinned); that file is never read or used as a staleness
  source here.
* Trust stays with the user: the CLI prints an explicit hint on stderr. The
  command grants no trust and writes no Hermes config.

Runtime behaviour of the Hermes loader against this copy is unmeasured -- the
O19 probe (`[R-O19]`) confirms or corrects it; this module only guarantees the
file-level contract.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from .hermes_plugin import (
    CAPABILITY_EXPORT,
    HERMES_PLUGIN_NAME,
    PLUGIN_MANIFEST_FORMAT_VERSION,
    PLUGIN_MANIFEST_NAME,
    HermesManifestError,
    load_plugin_manifest,
)
from .io import safe_path, write_atomic
from .log import SyncLog

#: Provenance marker of an installed profile copy (deterministic, no timestamp).
MARKER_NAME = ".agent-meta-install.json"

#: Environment variable naming the Hermes home.
HERMES_HOME_ENV = "HERMES_HOME"

#: Profile subdirectory that carries plugins (source-proven layout).
PROFILE_PLUGINS_DIR = "plugins"

#: Terminal states of :func:`install_hermes_plugin`.
STATUS_INSTALLED = "installed"
STATUS_UPDATED = "updated"
STATUS_UNCHANGED = "unchanged"
STATUS_WOULD_INSTALL = "would-install"
STATUS_WOULD_UPDATE = "would-update"

#: Explicit trust hint printed by the CLI (never granted automatically).
TRUST_HINT = (
    "agent-meta: the Hermes plugin was copied into your profile as UNTRUSTED. "
    "Origin is traceable via .agent-meta-managed (source) and the manifest "
    f"content-hash; granting trust/enable/consent stays a Hermes/user step "
    "(e.g. `hermes plugins ...` / profile consent). No Hermes config was "
    "written and nothing was trusted automatically."
)


class HermesInstallError(RuntimeError):
    """A precondition or integrity check failed; the target stays untouched."""


@dataclass(frozen=True)
class HermesInstallRef:
    """Source, profile home, target directory and manifest of one install."""

    project_root: Path
    plugin_root: Path
    hermes_home: Path
    target: Path
    manifest_path: Path


@dataclass(frozen=True)
class InstallResult:
    """Outcome of one install run (``status`` is one of the ``STATUS_*``)."""

    status: str
    content_hash: str
    copied: tuple[str, ...]
    removed: tuple[str, ...]
    message: str


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------


def resolve_hermes_home(
    explicit: str | Path | None = None, environ: dict | None = None,
) -> Path:
    """``--hermes-home`` > ``$HERMES_HOME`` > ``$HOME/.hermes`` (IC-4)."""
    if explicit:
        return Path(explicit).expanduser()
    env = environ if environ is not None else os.environ
    raw = str(env.get(HERMES_HOME_ENV) or "").strip()
    if raw:
        return Path(raw).expanduser()
    home = str(env.get("HOME") or "").strip()
    if not home:
        raise HermesInstallError(
            "cannot resolve the Hermes home: neither "
            f"{HERMES_HOME_ENV} nor HOME is set -- pass --hermes-home"
        )
    return Path(home).expanduser() / ".hermes"


def build_install_ref(
    project_root: Path, plugin_dir: str | Path, hermes_home: Path,
) -> HermesInstallRef:
    """Resolve source and target paths for one install (containment-checked)."""
    project_root = Path(project_root).resolve()
    try:
        plugin_root = safe_path(project_root, str(plugin_dir)) / HERMES_PLUGIN_NAME
    except ValueError as exc:
        raise HermesInstallError(f"plugin_dir escapes the project root: {exc}") from exc
    hermes_home = Path(hermes_home).expanduser()
    target = hermes_home / PROFILE_PLUGINS_DIR / HERMES_PLUGIN_NAME
    return HermesInstallRef(
        project_root=project_root,
        plugin_root=plugin_root,
        hermes_home=hermes_home,
        target=target,
        manifest_path=plugin_root / PLUGIN_MANIFEST_NAME,
    )


def active_plugin_providers(
    config: dict, providers_config: dict, capabilities: dict,
) -> list[tuple[str, dict, dict]]:
    """Active providers that carry the Hermes-plugin capability (data-driven).

    Selection is by capability key, never by provider name: a provider is a
    plugin target iff its capability entry declares
    ``hermes-plugin-export``.
    """
    from .providers import resolve_providers  # noqa: PLC0415 - heavy module

    selected: list[tuple[str, dict, dict]] = []
    for provider in resolve_providers(config, providers_config):
        caps = capabilities.get(provider) or {}
        if CAPABILITY_EXPORT in caps:
            selected.append((provider, providers_config.get(provider) or {}, caps))
    return selected


# ---------------------------------------------------------------------------
# Target checks
# ---------------------------------------------------------------------------


def _assert_no_symlink(ref: HermesInstallRef) -> None:
    """Reject a symlink target or any symlink component (never overridable)."""
    hermes_home = Path(ref.hermes_home).expanduser()
    if not hermes_home.exists():
        raise HermesInstallError(
            f"Hermes home {hermes_home} does not exist -- refusing to create it"
        )
    if not hermes_home.is_dir():
        raise HermesInstallError(f"Hermes home {hermes_home} is not a directory")
    # O19 K3: the Hermes loader follows symlinks although its installer rejects
    # them -- so no component of the destination path may be a link.
    for component in (hermes_home, *hermes_home.parents):
        if component.is_symlink():
            raise HermesInstallError(
                f"target path component {component} is a symlink -- refusing to "
                "install through a link (this is not overridable by --force)"
            )
    current = hermes_home
    for part in (PROFILE_PLUGINS_DIR, HERMES_PLUGIN_NAME):
        current = current / part
        if current.is_symlink():
            raise HermesInstallError(
                f"target path component {current} is a symlink -- refusing to "
                "install through a link (this is not overridable by --force)"
            )


def _contained_install_path(base: Path, relative: str, *, what: str) -> Path:
    """Resolve ``relative`` inside ``base`` without ever following a symlink.

    ``safe_path`` follows links before it checks containment, so a link that
    stays inside ``base`` would pass unnoticed. The unresolved component walk
    below closes that gap for both the source and the target side (O19 K3).
    """
    try:
        resolved = safe_path(base, relative)
    except ValueError as exc:
        raise HermesInstallError(
            f"refusing install: unsafe {what} path {relative!r} ({exc})"
        ) from exc
    current = Path(base).resolve()
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise HermesInstallError(
                f"refusing install: {what} path {relative!r} contains the "
                f"symlink {current} -- links are never followed (not "
                "overridable by --force)"
            )
    return resolved


def _read_marker(target: Path) -> dict | None:
    """The install marker as a dict, or ``None`` when missing/invalid."""
    path = target / MARKER_NAME
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("plugin") != HERMES_PLUGIN_NAME:
        return None
    if not isinstance(payload.get("content-hash"), str):
        return None
    return payload


def _marker_content(manifest: dict) -> str:
    payload = {
        "plugin": HERMES_PLUGIN_NAME,
        "format-version": manifest.get("format-version", PLUGIN_MANIFEST_FORMAT_VERSION),
        "version": manifest.get("version"),
        "content-hash": manifest.get("content-hash"),
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _target_files_intact(target: Path, manifest: dict) -> bool:
    """True when every ``files[]`` entry exists in ``target`` with its hash."""
    for entry in manifest.get("files") or []:
        try:
            path = safe_path(target, str(entry.get("path")))
        except ValueError:
            return False
        if not path.is_file() or path.is_symlink():
            return False
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            return False
    return True


def _previous_manifest(target: Path) -> dict | None:
    """The manifest of the currently installed copy, if readable."""
    path = target / PLUGIN_MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------


def install_hermes_plugin(
    ref: HermesInstallRef,
    *,
    dry_run: bool = False,
    force: bool = False,
    log: SyncLog | None = None,
) -> InstallResult:
    """Install or update the profile copy of the project plugin (IC-4).

    Raises :class:`HermesInstallError` for every precondition/integrity
    failure; the target is left unchanged in that case (or restored from the
    in-memory backup when a write fails mid-run).
    """
    plugin_root = Path(ref.plugin_root)
    target = Path(ref.target)

    try:
        manifest = load_plugin_manifest(plugin_root, verify_files=True)
    except HermesManifestError as exc:
        raise HermesInstallError(
            f"project plugin is not installable: {exc} -- run the sync with "
            f"{CAPABILITY_EXPORT} enabled first"
        ) from exc

    _assert_no_symlink(ref)

    foreign = False
    marker = None
    if target.exists() and not target.is_dir():
        raise HermesInstallError(f"target {target} exists and is not a directory")
    if target.is_dir():
        marker = _read_marker(target)
        if marker is None and any(target.iterdir()):
            foreign = True
            if not force:
                raise HermesInstallError(
                    f"target {target} is a foreign plugin directory (no valid "
                    f"{MARKER_NAME} marker for {HERMES_PLUGIN_NAME}) -- refusing "
                    "to overwrite; pass --force to take it over"
                )
            if log is not None:
                log.warning(
                    f"hermes-plugin-install: taking over foreign directory {target} "
                    "(--force); its previous content is removed"
                )

    content_hash = str(manifest.get("content-hash"))
    unchanged = (
        target.is_dir()
        and marker is not None
        and marker.get("content-hash") == content_hash
        and _target_files_intact(target, manifest)
    )
    integrity_conflict = (
        target.is_dir()
        and marker is not None
        and marker.get("content-hash") == content_hash
        and not unchanged
    )
    if integrity_conflict and not force:
        raise HermesInstallError(
            f"{target} carries modified or missing files although the marker "
            f"hash ({content_hash}) matches -- refusing to overwrite; pass "
            "--force to repair"
        )
    if unchanged:
        return InstallResult(
            status=STATUS_UNCHANGED,
            content_hash=content_hash,
            copied=(),
            removed=(),
            message=f"{target} is up to date ({content_hash})",
        )

    exists = target.is_dir() and any(target.iterdir())
    if dry_run:
        status = STATUS_WOULD_UPDATE if exists else STATUS_WOULD_INSTALL
        return InstallResult(
            status=status,
            content_hash=content_hash,
            copied=tuple(entry["path"] for entry in manifest["files"]),
            removed=(),
            message=f"dry run: would copy {len(manifest['files'])} file(s) to {target}",
        )

    return _apply_install(ref, manifest, marker, foreign, content_hash, log)


def _apply_install(
    ref: HermesInstallRef,
    manifest: dict,
    marker: dict | None,
    foreign: bool,
    content_hash: str,
    log: SyncLog | None,
) -> InstallResult:
    """Copy the manifest's files into the target with rollback on failure."""
    target = Path(ref.target)
    plugin_root = Path(ref.plugin_root)
    previous = None if foreign else _previous_manifest(target)
    new_paths = [entry["path"] for entry in manifest["files"]]
    if foreign:
        # --force takeover: everything that is not part of the new manifest is
        # removed (with a backup, so a failure restores the foreign state).
        stale = sorted(
            path.relative_to(target).as_posix()
            for path in target.rglob("*")
            if path.is_file() and not path.is_symlink()
            and path.relative_to(target).as_posix() not in set(new_paths)
            and path.relative_to(target).as_posix() != MARKER_NAME
        )
    else:
        stale = [
            entry["path"]
            for entry in (previous or {}).get("files") or []
            if entry.get("path") not in set(new_paths)
        ]

    # Snapshot everything this run may modify, so a failure can restore it.
    backup: dict[Path, bytes] = {}
    created: list[Path] = []
    for rel in [*new_paths, PLUGIN_MANIFEST_NAME, MARKER_NAME, *stale]:
        path = _contained_install_path(target, rel, what="target")
        if path.is_file() and not path.is_symlink():
            backup[path] = path.read_bytes()

    copied: list[str] = []
    removed: list[str] = []
    try:
        for rel in stale:
            path = _contained_install_path(target, rel, what="target")
            if path.is_file():
                path.unlink()
                removed.append(rel)

        target.mkdir(parents=True, exist_ok=True)
        for entry in manifest["files"]:
            rel = entry["path"]
            source = _contained_install_path(plugin_root, rel, what="source")
            destination = _contained_install_path(target, rel, what="target")
            content = source.read_bytes()
            existed = destination.exists()
            destination.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(destination, content, mode="wb")
            if not existed:
                created.append(destination)
            written = hashlib.sha256(destination.read_bytes()).hexdigest()
            if written != entry.get("sha256"):
                raise HermesInstallError(
                    f"hash mismatch after copying {rel!r} -- install rolled back"
                )
            copied.append(rel)

        manifest_bytes = (plugin_root / PLUGIN_MANIFEST_NAME).read_bytes()
        marker_destination = _contained_install_path(
            target, PLUGIN_MANIFEST_NAME, what="target",
        )
        write_atomic(marker_destination, manifest_bytes, mode="wb")
        marker_path = _contained_install_path(target, MARKER_NAME, what="target")
        write_atomic(marker_path, _marker_content(manifest))
    except (OSError, HermesInstallError) as exc:
        _rollback(target, backup, created, log)
        if isinstance(exc, HermesInstallError):
            raise
        raise HermesInstallError(f"install failed: {exc} -- target rolled back") from exc

    for rel in removed:
        try:
            path = (target / rel).parent
        except (OSError, ValueError):  # pragma: no cover - defensive
            continue
        while path != target and target in path.parents:
            try:
                path.rmdir()
            except OSError:
                break
            path = path.parent

    status = STATUS_UPDATED if previous is not None or marker is not None else STATUS_INSTALLED
    if log is not None:
        log.note(
            "hermes-plugin-install",
            f"{status} {target} ({content_hash}, {len(copied)} file(s))",
        )
    return InstallResult(
        status=status,
        content_hash=content_hash,
        copied=tuple(copied),
        removed=tuple(removed),
        message=f"{status}: {len(copied)} file(s) copied to {target}",
    )


def _rollback(
    target: Path,
    backup: dict[Path, bytes],
    created: list[Path],
    log: SyncLog | None,
) -> None:
    """Restore the pre-run state of the target after a failed install."""
    for path, content in backup.items():
        try:
            write_atomic(path, content, mode="wb")
        except OSError as exc:  # pragma: no cover - best effort
            if log is not None:
                log.warning(f"hermes-plugin-install: rollback of {path} failed -- {exc}")
    for path in created:
        if path in backup:
            continue
        try:
            path.unlink()
        except OSError:  # pragma: no cover - best effort
            pass
    if backup:
        # The pre-run state was fully restored; never delete the target then.
        return
    if created:
        # Nothing existed before: drop the directory tree we created.
        shutil.rmtree(target, ignore_errors=True)
