"""Family contract data channel: normalized JSON artifacts and provenance sidecars (#877).

Implements IC-6 of ``SPEC-family-layer-877``: every contract file of a pinned
family canon (``contracts/*.json|*.yaml|*.yml``) is materialized as a managed
artifact pair under ``.meta-config/family/`` -- the normalized data file
``<family>-<stem>.json`` (sorted, 2-space JSON, trailing newline) and its
provenance sidecar ``<family>-<stem>.meta.yaml`` (``family-source``, ``family``,
``canon``, ``pin``, ``source``, ``sha256`` over the normalized JSON bytes).
All sources are validated before the first write (fail-closed: an invalid
contract raises :class:`FamilyError` without any partial output).

Materialization is content-addressed (SHA-256, never mtimes) and tracked in
``.meta-config/family/.agent-meta-managed``: stale entries are cleaned up,
foreign files are never touched (only warned about), and a dry run writes
nothing while recording the would-be state via ``record_pending`` /
``record_pending_removal`` so ``sync.py --check`` sees drift. Without any
contract source no directory is created (invariant 1 / AC-1).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from .family import FAMILY_SIDECAR_DIR, FamilyError, FamilySource
from .io import SyncError, load_yaml_file, record_pending, safe_path
from .log import SyncLog
from .rule_index import (
    MANAGED_INDEX_FILENAME,
    cleanup_stale_managed_files,
    read_managed_index,
    write_managed_index,
)

FAMILY_CONTRACTS_DIR = FAMILY_SIDECAR_DIR
_JSON_SUFFIX = ".json"
_SIDECAR_SUFFIX = ".meta.yaml"
#: Deterministic YAML emitter settings: never wrap a long provenance value.
_YAML_WIDTH = 4096


def normalize_contract_data(path: Path) -> dict:
    """Parse a JSON/YAML contract file into a mapping (IC-6).

    Dispatches on the suffix (``.json`` via :mod:`json`, everything else via
    the cached YAML loader). Raises :class:`FamilyError`
    (``family.contract-invalid``) when the file is unreadable, malformed or
    does not yield a mapping -- never a raw parse/OS error.
    """
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = load_yaml_file(path, on_error="raise")
    except (OSError, UnicodeDecodeError, ValueError, SyncError) as exc:
        raise FamilyError(
            f"family.contract-invalid: cannot parse {path}: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise FamilyError(
            f"family.contract-invalid: {path} must contain a mapping "
            f"(got {type(data).__name__})"
        )
    return data


def _relative_posix(path: Path, base: Path) -> str:
    """Project-relative posix form of *path*; falls back to str() if outside."""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


def _contract_source_label(source: FamilySource, path: Path) -> str:
    """Canon-relative source label of a contract (``contracts/<file>``)."""
    return _relative_posix(path, source.root)


def _normalized_json(data: dict) -> str:
    """Deterministic JSON text: sorted, 2-space indent, trailing newline."""
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _collect_entries(
    sources: list[FamilySource],
) -> list[tuple[FamilySource, Path, str, str, str]]:
    """Validate every contract source before the first write (fail-closed).

    Returns ``(source, path, name, json_text, sha256)`` tuples sorted by
    target name. Raises :class:`FamilyError` for an invalid contract or a
    duplicate target name -- no file is written in that case.
    """
    entries: list[tuple[FamilySource, Path, str, str, str]] = []
    seen: dict[str, Path] = {}
    for source in sources:
        for path in source.contracts:
            name = f"{source.family}-{path.stem}"
            if name in seen:
                raise FamilyError(
                    f"family.contract-invalid: contract name {name!r} is "
                    f"produced by both {seen[name]} and {path}"
                )
            seen[name] = path
            if Path(name).name != name or name in ("", ".", ".."):
                raise FamilyError(
                    f"family.contract-invalid: unsafe target name {name!r} "
                    f"for {path}"
                )
            try:
                json_text = _normalized_json(normalize_contract_data(path))
            except (TypeError, ValueError) as exc:
                raise FamilyError(
                    f"family.contract-invalid: {path} cannot be rendered as "
                    f"JSON: {exc}"
                ) from exc
            digest = hashlib.sha256(json_text.encode("utf-8")).hexdigest()
            entries.append((source, path, name, json_text, digest))
    entries.sort(key=lambda entry: entry[2])
    return entries


def _sidecar_text(
    source: FamilySource, path: Path, digest: str,
) -> str:
    """Deterministic provenance sidecar (sorted keys, trailing newline)."""
    payload = {
        "family-source": source.provenance,
        "family": source.family,
        "canon": source.canon,
        "pin": source.pinned_commit,
        "source": _contract_source_label(source, path),
        "sha256": digest,
    }
    return yaml.safe_dump(
        payload,
        sort_keys=True,
        allow_unicode=True,
        default_flow_style=False,
        width=_YAML_WIDTH,
    )


def _materialized_sha256(path: Path) -> str | None:
    """SHA-256 of a materialized file, or ``None`` when it is missing/unreadable."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _materialized_text(path: Path) -> str | None:
    """Text of a materialized file, or ``None`` when it is missing/unreadable."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _write_artifact(
    path: Path,
    content: str,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    label: str,
    expected_sha256: str | None = None,
) -> None:
    """Write *content* unless the materialized state already matches.

    The drift decision is content-addressed: ``expected_sha256`` compares the
    file bytes against the normalized JSON digest (data artifact), otherwise
    the text is compared directly (sidecar). A dry run writes nothing but
    records the would-be content via ``record_pending`` and logs the action.
    """
    rel_out = _relative_posix(path, project_root)
    if expected_sha256 is not None:
        unchanged = _materialized_sha256(path) == expected_sha256
    else:
        unchanged = _materialized_text(path) == content
    if unchanged:
        log.note_unchanged(rel_out)
        return
    if dry_run:
        record_pending(path, content)
        log.action("WRITE", rel_out, label)
        return
    path.write_text(content, encoding="utf-8")
    log.action("WRITE", rel_out, label)


def _read_managed_index(index_path: Path, log: SyncLog) -> set[str]:
    """Read the family managed index, failing closed with a warning."""
    try:
        return read_managed_index(index_path)
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(
            f"family: managed index '{index_path}' is unreadable "
            f"({type(exc).__name__}: {exc}) -- treating as empty (fail-closed)"
        )
        return set()


def _warn_foreign_files(
    target_dir: Path,
    index_name: str,
    now_managed: set[str],
    previously_managed: set[str],
    log: SyncLog,
) -> None:
    """Warn about unmanaged files in the target directory (never touch them)."""
    if not target_dir.is_dir():
        return
    foreign = sorted(
        path.name
        for path in target_dir.iterdir()
        if path.is_file()
        and path.name != index_name
        and path.name not in now_managed
        and path.name not in previously_managed
    )
    if foreign:
        log.warning(
            f"family: foreign file(s) in '{FAMILY_CONTRACTS_DIR}' are not "
            f"managed and are never distributed: {', '.join(foreign)}"
        )


def render_family_contracts(
    sources: list[FamilySource],
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Materialize contract data + provenance sidecars for every family source.

    Writes ``.meta-config/family/<family>-<stem>.json`` and its
    ``.meta.yaml`` sidecar for every entry in ``source.contracts`` and tracks
    them in the directory's ``.agent-meta-managed`` index. All sources are
    validated before the first write: an invalid contract raises
    :class:`FamilyError` and leaves no partial output. Idempotent by content
    (SHA-256); stale managed artifacts are removed, foreign files stay
    untouched (WARN). A dry run writes nothing but records the would-be state
    for ``--check``. No directory is created when no source has contracts.
    """
    target_dir = project_root / FAMILY_CONTRACTS_DIR
    index_path = target_dir / MANAGED_INDEX_FILENAME

    # Validate everything up front -- a bad contract must not leave a
    # half-written directory behind (AC-15).
    entries = _collect_entries(sources)

    # No contracts and no materialization yet: leave the tree untouched
    # (AC-1, mirrors sync_project_rules).
    if not entries and not target_dir.exists():
        return

    previously_managed = _read_managed_index(index_path, log)
    now_managed: set[str] = set()
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    for source, path, name, json_text, digest in entries:
        json_name = f"{name}{_JSON_SUFFIX}"
        sidecar_name = f"{name}{_SIDECAR_SUFFIX}"
        now_managed.update({json_name, sidecar_name})
        label = f"family contract '{name}' ({source.provenance})"
        _write_artifact(
            safe_path(target_dir, json_name),
            json_text,
            project_root,
            log,
            dry_run,
            label,
            expected_sha256=digest,
        )
        _write_artifact(
            safe_path(target_dir, sidecar_name),
            _sidecar_text(source, path, digest),
            project_root,
            log,
            dry_run,
            label,
        )

    cleanup_stale_managed_files(
        target_dir,
        project_root,
        previously_managed,
        now_managed,
        log,
        dry_run,
        "family contract no longer provided",
    )
    _warn_foreign_files(
        target_dir, index_path.name, now_managed, previously_managed, log,
    )
    write_managed_index(index_path, now_managed, dry_run)
