"""Metadata-only progress events for the progress/ledger system.

The record is deliberately an allowlist: only the fields declared on
:class:`ProgressEvent` ever reach the store or the renderer. Unknown keys are
dropped on read, strings and artifact lists are truncated, numeric fields are
clamped and statuses are normalized to the canonical vocabulary. That keeps the
store free of prompts, environment identifiers and file contents (AC-1357.1).

Leaf-ish module: standard library plus the shared identity helper
``lib.plan_identity``, the progress path resolver ``lib.progress_paths`` and
the atomic writer ``lib.io``. No provider-specific code lives here.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from lib.io import write_atomic
from lib.plan_identity import make_task_ref
from lib.progress_paths import progress_dir_use_error, resolve_progress_paths

_logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
STATE_SUBDIR = "runs"  # <progress_dir>/runs/<scope>.json

STATUSES = ("pending", "running", "blocked", "done", "failed")
STATUS_ALIASES = {  # existing vocabularies, mapped one-way
    "in_progress": "running",  # status-table.md
    "completed": "done",  # checkpoint_record.py
    "timeout": "failed",  # checkpoint_record.py
}

STYLES = ("auto", "bar", "table", "text", "off")
DEFAULT_COLUMNS = ("task", "agent", "scope", "status", "progress")
COLUMN_LABELS = {
    "task": "Task",
    "agent": "Agent",
    "scope": "System scope & impact",
    "status": "Status",
    "progress": "Progress",
}

MAX_FIELD_CHARS = 500
MAX_CELL_CHARS = 120
MAX_ARTIFACTS = 20


def normalize_status(raw: object) -> str:
    """Map ``raw`` onto :data:`STATUSES`; unknown or empty values become ``running``."""
    if isinstance(raw, str):
        value = raw
    elif raw is None:
        value = ""
    else:
        value = str(raw)
    value = value.strip().lower().replace("-", "_")
    value = STATUS_ALIASES.get(value, value)
    if value in STATUSES:
        return value
    return "running"


def _as_text(value: object) -> str:
    """Coerce ``value`` to a truncated string (``None`` -> ``""``)."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    return text[:MAX_FIELD_CHARS]


def _as_optional_text(value: object) -> Optional[str]:
    text = _as_text(value)
    return text or None


def _as_optional_int(
    value: object,
    minimum: Optional[int] = None,
    maximum: Optional[int] = None,
) -> Optional[int]:
    """Accept only ``int`` (never ``bool``/strings) and clamp; else ``None``."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    number = value
    if minimum is not None and number < minimum:
        number = minimum
    if maximum is not None and number > maximum:
        number = maximum
    return number


def _as_artifacts(value: object) -> Tuple[str, ...]:
    """Normalize artifacts to a capped tuple of truncated strings."""
    if value is None:
        return ()
    if isinstance(value, str):
        items: List[object] = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        return ()
    return tuple(_as_text(item) for item in items[:MAX_ARTIFACTS])


@dataclass(frozen=True)
class ProgressEvent:
    """One metadata-only progress event (see IC-1 of the #1357 spec)."""

    task_id: str
    plan_id: Optional[str] = None
    title: str = ""
    phase: str = ""
    step: Optional[int] = None
    total: Optional[int] = None
    unit: str = ""
    status: str = "running"
    percent: Optional[int] = None
    scope: str = ""
    impact: str = ""
    details: str = ""
    artifacts: Tuple[str, ...] = ()
    eta: str = ""
    agent: str = ""
    source: str = "explicit"  # "explicit" | "plan"
    ts: str = ""  # datetime.now(timezone.utc).isoformat()

    def key(self) -> str:
        """Stable identity: ``<plan_id>#<task_id>`` when scoped, else the task id."""
        return make_task_ref(self.plan_id, self.task_id) or self.task_id

    def to_dict(self) -> dict:
        """Emit exactly the allowlist fields (artifacts as a JSON-friendly list)."""
        return {
            "task_id": self.task_id,
            "plan_id": self.plan_id,
            "title": self.title,
            "phase": self.phase,
            "step": self.step,
            "total": self.total,
            "unit": self.unit,
            "status": self.status,
            "percent": self.percent,
            "scope": self.scope,
            "impact": self.impact,
            "details": self.details,
            "artifacts": list(self.artifacts),
            "eta": self.eta,
            "agent": self.agent,
            "source": self.source,
            "ts": self.ts,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> Optional["ProgressEvent"]:
        """Build a tolerant, allowlisted event from ``raw``; no task id -> ``None``."""
        if not isinstance(raw, Mapping):
            return None
        task_id = _as_text(raw.get("task_id")).strip()
        if not task_id:
            return None
        return cls(
            task_id=task_id,
            plan_id=_as_optional_text(raw.get("plan_id")),
            title=_as_text(raw.get("title")),
            phase=_as_text(raw.get("phase")),
            step=_as_optional_int(raw.get("step"), minimum=0),
            total=_as_optional_int(raw.get("total"), minimum=0),
            unit=_as_text(raw.get("unit")),
            status=normalize_status(raw.get("status", "running")),
            percent=_as_optional_int(raw.get("percent"), minimum=0, maximum=100),
            scope=_as_text(raw.get("scope")),
            impact=_as_text(raw.get("impact")),
            details=_as_text(raw.get("details")),
            artifacts=_as_artifacts(raw.get("artifacts")),
            eta=_as_text(raw.get("eta")),
            agent=_as_text(raw.get("agent")),
            source=_normalize_source(raw.get("source")),
            ts=_as_text(raw.get("ts")),
        )


def _normalize_source(value: object) -> str:
    """Only ``explicit`` and ``plan`` are valid sources; anything else -> ``explicit``."""
    text = _as_text(value)
    return text if text in ("explicit", "plan") else "explicit"


# --------------------------------------------------------------------------
# Metrics (IC-2): checkbox-weighted progress, tolerant of partial events.
# --------------------------------------------------------------------------

_STATUS_PERCENT = {"done": 100, "pending": 0, "blocked": 0, "failed": 0}
_TEXT_FIELDS = (
    "plan_id",
    "title",
    "phase",
    "unit",
    "scope",
    "impact",
    "details",
    "eta",
    "agent",
    "source",
    "ts",
)


def _clamp_percent(value: int) -> int:
    return max(0, min(100, value))


def effective_percent(event: ProgressEvent) -> Optional[int]:
    """Best available percent: explicit, then step/total, then status.

    ``running`` without numbers is not measurable and returns ``None``.
    """
    if event.percent is not None:
        return _clamp_percent(event.percent)
    if event.total is not None and event.total > 0:
        step = event.step or 0
        return _clamp_percent(round(100 * step / event.total))
    return _STATUS_PERCENT.get(event.status)


def event_units(event: ProgressEvent) -> int:
    """Weight of an event in the overall average: total, else 100, else 0."""
    if event.total is not None and event.total > 0:
        return event.total
    if effective_percent(event) is not None:
        return 100
    return 0


def totals(events: Iterable[ProgressEvent]) -> Tuple[int, int]:
    """Return ``(done, units)`` as a checkbox-weighted sum over ``events``.

    Pure percent events weigh 100 units, plan tasks weigh their checkbox count.
    The caller can pass ``--total`` for plan-comparable weights (spec OQ-12).
    """
    units = 0
    weighted = 0.0
    for event in events:
        unit = event_units(event)
        units += unit
        weighted += (effective_percent(event) or 0) * unit / 100
    return round(weighted), units


def overall_percent(events: Iterable[ProgressEvent]) -> int:
    """Percent over all weighted events; ``0`` when nothing is measurable."""
    done, units = totals(events)
    if units == 0:
        return 0
    return round(100 * done / units)


# --------------------------------------------------------------------------
# Store paths and scope ids (IC-3, part 1).
# --------------------------------------------------------------------------

_SCOPE_ID_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
MAX_SCOPE_ID_CHARS = 64
DEFAULT_SCOPE_ID = "unnamed"


def progress_dir(project_root: Path, config: Optional[dict] = None) -> Path:
    """Return the configured progress directory via the single path resolver."""
    return resolve_progress_paths(project_root, config).progress_dir


def safe_scope_id(value: str) -> str:
    """Reduce ``value`` to one path-safe filename component.

    Path separators and ``..`` escapes are impossible after this, so a scope
    can only ever name a file directly under ``runs/``.
    """
    text = value if isinstance(value, str) else str(value)
    text = _SCOPE_ID_UNSAFE_RE.sub("_", text)
    text = text.replace("..", "_").strip("._")
    if len(text) > MAX_SCOPE_ID_CHARS:
        suffix = "-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        text = text[: MAX_SCOPE_ID_CHARS - len(suffix)] + suffix
    return text or DEFAULT_SCOPE_ID


def resolve_scope_id(
    *, session_id: Optional[str], plan_id: Optional[str]
) -> Optional[str]:
    """Pick the scope: non-empty session id wins, then plan id, else ``None``.

    There is deliberately no default bucket, so two runs without an id can
    never mix in the same store file.
    """
    if session_id and session_id.strip():
        return session_id
    if plan_id and plan_id.strip():
        return plan_id
    return None


def scope_file(
    project_root: Path,
    scope_id: str,
    config: Optional[dict] = None,
    progress_root: Optional[Path] = None,
) -> Path:
    """Return ``<progress_root|progress_dir>/runs/<safe_scope_id>.json``.

    A given ``progress_root`` bypasses path resolution entirely.
    """
    if progress_root is not None:
        root = Path(progress_root)
    else:
        root = progress_dir(project_root, config)
    return root / STATE_SUBDIR / (safe_scope_id(scope_id) + ".json")


def _has_oversized_field(event: ProgressEvent) -> bool:
    for name in _TEXT_FIELDS:
        value = getattr(event, name)
        if isinstance(value, str) and len(value) > MAX_FIELD_CHARS:
            return True
    if len(event.artifacts) > MAX_ARTIFACTS:
        return True
    return any(len(item) > MAX_FIELD_CHARS for item in event.artifacts)


def validate_event(event: ProgressEvent) -> List[str]:
    """Return findings for one event; never guesses or repairs anything."""
    findings: List[str] = []
    if not event.task_id.strip():
        findings.append("task_id-empty")
    if event.status not in STATUSES:
        findings.append("status-unknown")
    if event.percent is not None and not 0 <= event.percent <= 100:
        findings.append("percent-out-of-range")
    if event.step is not None and event.total is not None and event.step > event.total:
        findings.append("step-gt-total")
    if _has_oversized_field(event):
        findings.append("field-too-long")
    return findings


# --------------------------------------------------------------------------
# Snapshot store (IC-3, part 2): map envelope, tolerant read, atomic merge.
# --------------------------------------------------------------------------

EVENTS_KEY = "events"

# Cross-process lock around the read-modify-write (IC-3, part 4). A crashed
# writer leaves the lockfile behind, so a lock older than LOCK_STALE_SECONDS
# is expired after a re-stat; the retry budget bounds how long a live lock
# holder can block us before we refuse the write.
LOCK_STALE_SECONDS = 30
LOCK_RETRIES = 10
LOCK_DELAY = 0.1


def _warn(log: object, message: str) -> None:
    """Emit ``message`` through ``log.warning`` when ``log`` provides it.

    ``log=None`` falls back to the module logger so a warning is never
    swallowed; a minimal log object without ``warning`` is ignored. Never
    raises. The message text is the stable, greppable contract.
    """
    warning = getattr(log, "warning", None)
    if callable(warning):
        warning(message)
    elif log is None:
        _logger.warning(message)


def _now_iso() -> str:
    """Current UTC timestamp in ISO-8601 (the store's ``updated_at``/``ts``)."""
    return datetime.now(timezone.utc).isoformat()


_MIN_TS = datetime.min.replace(tzinfo=timezone.utc)


def _parse_ts(value: object) -> datetime:
    """Parse an event timestamp for ordering; never raises.

    ``Z`` is normalized to ``+00:00`` for ``datetime.fromisoformat`` (which
    does not accept ``Z`` on Python 3.9), a naive value is assumed UTC and an
    unparseable one sorts first as ``datetime.min`` UTC. Ordering is always
    parse-based, never a string comparison.
    """
    text = value if isinstance(value, str) else ""
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return _MIN_TS
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _schema_ok(version: object) -> bool:
    """A store is readable when its version is an ``int`` and not newer."""
    return (
        isinstance(version, int)
        and not isinstance(version, bool)
        and version <= SCHEMA_VERSION
    )


def _read_envelope(path: Path, log: object = None) -> Tuple[object, dict]:
    """Return ``(schema_version, events)`` from ``path``; never raises.

    A missing file is silently empty. An unreadable or unparseable store
    warns ``progress: unreadable store`` and is treated as empty, so the next
    merge can overwrite the damage. A missing ``schema_version`` is reported
    as :data:`SCHEMA_VERSION`; any present value is surfaced verbatim so the
    caller's gate can refuse non-int and newer versions.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return SCHEMA_VERSION, {}
    except (OSError, UnicodeDecodeError):
        _warn(log, "progress: unreadable store")
        return SCHEMA_VERSION, {}
    try:
        data = json.loads(text)
    except ValueError:
        _warn(log, "progress: unreadable store")
        return SCHEMA_VERSION, {}
    if not isinstance(data, dict):
        _warn(log, "progress: unreadable store")
        return SCHEMA_VERSION, {}
    stored = data.get(EVENTS_KEY)
    if stored is None:
        stored = {}
    if not isinstance(stored, dict):
        _warn(log, "progress: unreadable store")
        stored = {}
    version = data.get("schema_version", SCHEMA_VERSION)
    return version, stored


def _write_envelope(
    path: Path, scope_id: str, schema_version: int, events: dict
) -> None:
    """Serialize the map envelope and write it atomically (LF, sorted keys)."""
    envelope = {
        "schema_version": schema_version,
        "scope_id": scope_id,
        "updated_at": _now_iso(),
        "events": events,
    }
    write_atomic(
        path,
        json.dumps(envelope, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )


def _lock_file(path: Path) -> Path:
    """The lockfile guarding one store file: ``<scope_file>.lock``."""
    return path.with_name(path.name + ".lock")


def _acquire_lock(lockfile: Path) -> Optional[str]:
    """Acquire ``lockfile`` via ``O_CREAT|O_EXCL``; expire stale locks.

    Returns the ownership token when the lock is held, ``None`` after
    :data:`LOCK_RETRIES` attempts. The token is stored in the lockfile so a
    stale expiry or release can detect that another owner replaced the lock
    (ABA race). A lock older than :data:`LOCK_STALE_SECONDS` is removed only
    after re-stat and content check confirmed neither mtime nor token changed.
    """
    for _attempt in range(LOCK_RETRIES):
        try:
            fd = os.open(str(lockfile), os.O_CREAT | os.O_EXCL | os.O_RDWR)
        except FileExistsError:
            try:
                stat_before = lockfile.stat()
                mtime = stat_before.st_mtime
                content = lockfile.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue  # lock vanished between open and stat: retry at once
            if time.time() - mtime > LOCK_STALE_SECONDS:
                try:
                    stat_after = lockfile.stat()
                    content_after = lockfile.read_text(
                        encoding="utf-8", errors="replace"
                    )
                    if (
                        stat_after.st_mtime == mtime
                        and content_after == content
                    ):
                        lockfile.unlink()
                        continue  # expired: retry at once
                except OSError:
                    pass
            time.sleep(LOCK_DELAY)
            continue
        except OSError:
            # Never raises: permission errors, a missing parent or a directory
            # at the lock path all surface as "lock not held" so the caller can
            # warn and return 0.
            return None
        token = f"{os.getpid()}-{uuid.uuid4().hex}"
        try:
            os.write(fd, token.encode("utf-8"))
        except OSError:
            try:
                lockfile.unlink()
            except OSError:
                pass
            return None
        finally:
            os.close(fd)
        return token
    return None


def _release_lock(lockfile: Path, token: Optional[str] = None) -> None:
    """Best-effort unlink of a lock this process acquired.

    With an ownership token, the lock is only removed when its content still
    matches that token -- a lock replaced by another owner is never unlinked.
    """
    if token is not None:
        try:
            current = lockfile.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if current != token:
            return
    try:
        lockfile.unlink()
    except OSError:
        pass


def merge_progress(
    project_root: Path,
    events: Iterable[ProgressEvent],
    *,
    scope_id: Optional[str] = None,
    session_id: Optional[str] = None,
    plan_id: Optional[str] = None,
    config: Optional[dict] = None,
    progress_root: Optional[Path] = None,
    log: object = None,
) -> int:
    """Merge ``events`` into the scoped snapshot; return how many were written.

    Never raises and never invents a scope: without ``scope_id``/``session_id``
    /``plan_id`` it warns ``progress: no scope``, writes nothing and returns
    ``0``. Events without a task id are skipped, an empty ``ts`` is stamped,
    and the map key is :meth:`ProgressEvent.key` (last value wins). A store
    whose ``schema_version`` is newer than :data:`SCHEMA_VERSION` (or not an
    int) is never overwritten: it warns ``progress: schema_version`` and
    returns ``0`` with the file untouched. Invalid events warn
    ``progress: invalid event: <finding>`` and only normalized values are
    persisted. A corrupt store is read as empty and overwritten; an
    ``OSError`` on write warns ``progress: write failed`` and returns ``0``.

    The whole read-modify-write runs under the ``<scope_file>.lock`` O_EXCL
    lock (IC-3, part 4): a timeout warns ``progress: lock timeout`` and returns
    ``0`` without writing (never a lock-free fallback), and a target that
    resolves outside the progress root is refused with ``progress: target
    outside progress dir`` before anything is written (symlink containment).
    """
    resolved = scope_id or resolve_scope_id(session_id=session_id, plan_id=plan_id)
    if not resolved:
        _warn(log, "progress: no scope")
        return 0

    pending: List[ProgressEvent] = []
    for event in events or ():
        if not event.task_id.strip():
            continue
        pending.append(event if event.ts else replace(event, ts=_now_iso()))
    if not pending:
        return 0

    root = (
        Path(progress_root)
        if progress_root is not None
        else progress_dir(project_root, config)
    )
    # Use-time guard (TOCTOU): a directory swapped for a symlink after
    # resolution must never receive a write. Re-checked here, fail closed.
    unsafe = progress_dir_use_error(root, Path(project_root))
    if unsafe is not None:
        _warn(log, "progress: unsafe progress dir")
        return 0
    path = scope_file(project_root, resolved, progress_root=root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        _warn(log, "progress: write failed")
        return 0
    # Defense-in-depth: a symlinked store must never write outside the root.
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        _warn(log, "progress: target outside progress dir")
        return 0

    lockfile = _lock_file(path)
    token = _acquire_lock(lockfile)
    if not token:
        _warn(log, "progress: lock timeout")
        return 0
    try:
        schema_version, stored = _read_envelope(path, log)
        if not _schema_ok(schema_version):
            _warn(log, "progress: schema_version")
            return 0
        merged = dict(stored)
        for event in pending:
            for finding in validate_event(event):
                _warn(log, "progress: invalid event: " + finding)
            normalized = ProgressEvent.from_dict(event.to_dict())
            if normalized is None:
                continue
            merged[normalized.key()] = normalized.to_dict()
        _write_envelope(path, resolved, schema_version, merged)
    except OSError:
        _warn(log, "progress: write failed")
        return 0
    finally:
        _release_lock(lockfile, token)
    return len(pending)


def _natural_key(event: ProgressEvent) -> Tuple[str, float, str]:
    """Deterministic display order: plan id, task number, task id."""
    match = re.search(r"(\d+)", event.task_id)
    number = int(match.group(1)) if match else float("inf")
    return (event.plan_id or "", number, event.task_id)


def read_progress(
    project_root: Path,
    *,
    scope_id: Optional[str] = None,
    config: Optional[dict] = None,
    progress_root: Optional[Path] = None,
) -> List[ProgressEvent]:
    """Read the scoped snapshot, or aggregate every snapshot under the root.

    With ``scope_id`` only ``runs/<scope>.json`` is read. Without one, all
    ``runs/*.json`` files are aggregated: per key the event with the largest
    ``(parsed ts, scope id, filename)`` wins, so a newer timestamp beats an
    older one and ties resolve deterministically to the lexicographically
    larger scope id/file. A store with an unknown ``schema_version`` is read
    best-effort: known fields survive, unknown ones are dropped, and
    ``progress: schema_version`` is warned. Corrupt entries are dropped by
    :meth:`ProgressEvent.from_dict`, which never raises. The result is sorted
    by :func:`_natural_key`.
    """
    root = (
        Path(progress_root)
        if progress_root is not None
        else progress_dir(project_root, config)
    )
    # Reading through a swapped-in symlinked directory would leak files from
    # outside the checkout: fail closed instead (TOCTOU, use-time guard).
    if progress_dir_use_error(root, Path(project_root)) is not None:
        _warn(_logger, "progress: unsafe progress dir")
        return []
    if scope_id:
        paths = [
            scope_file(
                project_root, scope_id, config=config, progress_root=progress_root
            )
        ]
    else:
        runs = root / STATE_SUBDIR
        paths = sorted(runs.glob("*.json")) if runs.is_dir() else []

    winners: dict = {}
    for path in paths:
        version, stored = _read_envelope(path, _logger)
        if not _schema_ok(version):
            _warn(_logger, "progress: schema_version")
        for raw in stored.values():
            event = ProgressEvent.from_dict(raw)
            if event is None:
                continue
            rank = (_parse_ts(event.ts), path.stem, path.name)
            current = winners.get(event.key())
            if current is None or rank > current[0]:
                winners[event.key()] = (rank, event)
    return sorted((entry[1] for entry in winners.values()), key=_natural_key)


# --------------------------------------------------------------------------
# Plan projection and source merge (IC-4).
# --------------------------------------------------------------------------


def plan_progress(plan_path: Path) -> List[ProgressEvent]:
    """Project a plan's per-task checkbox ledger into progress events.

    Read-only: the plan file is only ever read. Uses the shared plan parser
    (lazy import, same pattern as ``plan_closeout``) and iterates the task
    headers in document order. Per task: ``done`` when complete, ``running``
    when at least one box is checked, else ``pending``; ``step``/``total`` are
    the checkbox counts, ``percent`` the :func:`effective_percent`, the title
    comes from the header and the source is ``plan``. A missing or unreadable
    plan yields ``[]``.
    """
    from .consistency.spec_plan import parse_task_ledgers
    from .plan_identity import TASK_HEADER_RE, derive_plan_id, normalize_task_id

    path = Path(plan_path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    ledgers = parse_task_ledgers(path)
    plan_id = derive_plan_id(path, text)
    events: List[ProgressEvent] = []
    for header in TASK_HEADER_RE.finditer(text):
        task_id = normalize_task_id(header.group(1).strip())
        ledger = ledgers.get(task_id)
        if ledger is None:
            continue
        checked = ledger["checked"]
        if ledger["complete"]:
            status = "done"
        elif checked > 0:
            status = "running"
        else:
            status = "pending"
        event = ProgressEvent(
            task_id=task_id,
            plan_id=plan_id,
            title=header.group(2).strip(),
            step=checked,
            total=ledger["total"],
            status=status,
            source="plan",
        )
        events.append(replace(event, percent=effective_percent(event)))
    return events


def merge_sources(
    explicit: Iterable[ProgressEvent],
    projected: Iterable[ProgressEvent],
) -> List[ProgressEvent]:
    """Combine explicit store events with plan projections.

    Keyed by :meth:`ProgressEvent.key`. Projections come first in plan order;
    an explicit event at the same key replaces the projection completely (no
    field merge). An explicit event without a plan id has a different key and
    therefore appears as a second row next to the projection. Explicit-only
    events follow, sorted by
    :func:`_natural_key`; for duplicate explicit keys the last one wins.
    """
    explicit_by_key: dict = {}
    for event in explicit or ():
        explicit_by_key[event.key()] = event
    merged: List[ProgressEvent] = []
    projected_keys = set()
    for event in projected or ():
        key = event.key()
        if key in projected_keys:
            continue
        projected_keys.add(key)
        merged.append(explicit_by_key.get(key, event))
    extras = [
        event for key, event in explicit_by_key.items() if key not in projected_keys
    ]
    extras.sort(key=_natural_key)
    return merged + extras


# --------------------------------------------------------------------------
# Rendering (IC-5): pure Markdown table, opt-in bar and text lines.
# --------------------------------------------------------------------------

_BAR_FULL = "█"
_BAR_EMPTY = "░"
EMPTY_CELL = "—"
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _normalize_style(style: object) -> str:
    """Map ``style`` onto :data:`STYLES`; unknown values degrade to ``auto``."""
    text = style.strip().lower() if isinstance(style, str) else ""
    return text if text in STYLES else "auto"


def _filter_columns(columns: Iterable[str]) -> Tuple[str, ...]:
    """Idempotently keep only renderable columns, in order, without duplicates.

    ``db``/``host``/``port``/``path`` are structurally not representable: they
    are not keys of :data:`COLUMN_LABELS` and therefore always dropped.
    """
    filtered: List[str] = []
    for column in columns or ():
        if column in COLUMN_LABELS and column not in filtered:
            filtered.append(column)
    return tuple(filtered)


DEFAULT_UPDATE_INTERVAL_SECONDS = 15

_MISSING = object()


@dataclass(frozen=True)
class ProgressDisplayConfig:
    """Normalized ``progress.display`` settings plus normalization findings.

    ``findings`` is empty when the configured block was already valid; every
    entry has the form ``progress.display.<key>: <problem>; using <default>``
    so a caller can log it verbatim (IC-6).
    """

    enabled: bool = True
    style: str = "auto"
    show_percent: bool = True
    update_interval_seconds: int = DEFAULT_UPDATE_INTERVAL_SECONDS
    columns: Tuple[str, ...] = DEFAULT_COLUMNS
    findings: Tuple[str, ...] = ()


def _display_finding(key: str, problem: str, default: object) -> str:
    """Format one finding: ``progress.display[.<key>]: <problem>; using <default>``."""
    path = "progress.display" + ("." + key if key else "")
    return "%s: %s; using %s" % (path, problem, default)


def _display_bool(
    block: Mapping,
    key: str,
    findings: List[str],
) -> bool:
    """Read a boolean display key; anything but ``bool`` yields ``True`` + finding."""
    value = block.get(key, _MISSING)
    if value is _MISSING:
        return True
    if isinstance(value, bool):
        return value
    findings.append(_display_finding(key, "expected a boolean", "true"))
    return True


def _display_style(block: Mapping, findings: List[str]) -> str:
    """Read ``style``; only :data:`STYLES` values pass, else ``auto`` + finding."""
    value = block.get("style", _MISSING)
    if value is _MISSING:
        return "auto"
    text = value.strip().lower() if isinstance(value, str) else ""
    if text in STYLES:
        return text
    findings.append(
        _display_finding("style", "unknown style %r" % (value,), "auto")
    )
    return "auto"


def _display_interval(block: Mapping, findings: List[str]) -> int:
    """Read ``update-interval-seconds``: ``int`` (no bool) ``>= 0``, else 15."""
    value = block.get("update-interval-seconds", _MISSING)
    if value is _MISSING:
        return DEFAULT_UPDATE_INTERVAL_SECONDS
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    findings.append(
        _display_finding(
            "update-interval-seconds",
            "expected a non-negative integer",
            DEFAULT_UPDATE_INTERVAL_SECONDS,
        )
    )
    return DEFAULT_UPDATE_INTERVAL_SECONDS


def _display_columns(block: Mapping, findings: List[str]) -> Tuple[str, ...]:
    """Read ``table.columns``: a list of renderable names, deduplicated in order.

    Non-list values and an empty result after filtering fall back to
    :data:`DEFAULT_COLUMNS` with one finding; each unknown column is dropped
    with exactly one finding of its own (IC-6).
    """
    table = block.get("table", _MISSING)
    if table is _MISSING:
        return DEFAULT_COLUMNS
    if not isinstance(table, Mapping):
        findings.append(
            _display_finding("table", "expected a mapping", "default columns")
        )
        return DEFAULT_COLUMNS
    value = table.get("columns", _MISSING)
    if value is _MISSING:
        return DEFAULT_COLUMNS
    if not isinstance(value, list):
        findings.append(
            _display_finding("table.columns", "expected a list", "default columns")
        )
        return DEFAULT_COLUMNS
    filtered: List[str] = []
    for column in value:
        if not isinstance(column, str) or column not in COLUMN_LABELS:
            findings.append(
                _display_finding(
                    "table.columns",
                    "unknown column %r" % (column,),
                    "the column is dropped",
                )
            )
            continue
        if column not in filtered:
            filtered.append(column)
    if not filtered:
        findings.append(
            _display_finding("table.columns", "no known column", "default columns")
        )
        return DEFAULT_COLUMNS
    return tuple(filtered)


def resolve_display_config(config: object = None) -> ProgressDisplayConfig:
    """Normalize ``progress.display`` from ``config``; never raises (IC-6).

    A missing block yields the documented defaults without findings. A
    non-mapping block yields the defaults with exactly one finding. Each
    invalid scalar key falls back to its default with one finding, and every
    unknown table column is dropped with one finding. This is the only place
    that filters columns; :func:`render_progress` filters idempotently again.
    """
    block: object = _MISSING
    if isinstance(config, Mapping):
        progress = config.get("progress")
        if isinstance(progress, Mapping):
            block = progress.get("display")
    if block is _MISSING:
        return ProgressDisplayConfig()
    if not isinstance(block, Mapping):
        return ProgressDisplayConfig(
            findings=(_display_finding("", "expected a mapping", "defaults"),)
        )
    findings: List[str] = []
    return ProgressDisplayConfig(
        enabled=_display_bool(block, "enabled", findings),
        style=_display_style(block, findings),
        show_percent=_display_bool(block, "show-percent", findings),
        update_interval_seconds=_display_interval(block, findings),
        columns=_display_columns(block, findings),
        findings=tuple(findings),
    )


def _clean_cell(value: object) -> str:
    """Flatten one cell value: newlines to spaces, no ANSI, escaped ``|``.

    Returns the stripped, :data:`MAX_CELL_CHARS`-truncated text; an empty
    string stays empty (the ``—`` placeholder is added by :func:`_cell`).
    """
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    else:
        text = str(value)
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    text = _ANSI_RE.sub("", text)
    text = _CONTROL_RE.sub(" ", text)
    text = text.replace("|", "\\|")
    return text.strip()[:MAX_CELL_CHARS]


def _progress_token(event: ProgressEvent) -> str:
    """The progress cell: ``<p>%``, else ``<step>/<total> <unit>``, else ``""``."""
    percent = effective_percent(event)
    if percent is not None:
        return "%d%%" % percent
    if event.step is not None and event.total is not None:
        token = "%d/%d" % (event.step, event.total)
        return (token + " " + event.unit).strip() if event.unit else token
    return ""


def _scope_with_impact(event: ProgressEvent) -> str:
    """Shared ``scope (impact: …)`` text for the text and table styles.

    The impact annotation is only appended when an impact exists, so both
    renderers agree on when it appears and what it looks like.
    """
    scope = _clean_cell(event.scope) or EMPTY_CELL
    if not event.impact:
        return scope
    return "%s (impact: %s)" % (scope, _clean_cell(event.impact) or EMPTY_CELL)


def _cell(event: ProgressEvent, column: str) -> str:
    """Render one table cell for ``column`` and sanitize it (``—`` if empty)."""
    if column == "task":
        value: object = event.title or event.task_id
    elif column == "agent":
        value = event.agent
    elif column == "scope":
        return _scope_with_impact(event)
    elif column == "status":
        value = event.status
    elif column == "progress":
        value = _progress_token(event)
    else:
        value = ""
    return _clean_cell(value) or EMPTY_CELL


def render_bar(percent: int, width: int = 20) -> str:
    """Return only the bracket bar, exactly ``width`` characters inside.

    ``round(width * clamp(percent) / 100)`` cells are ``█``, the rest ``░``;
    e.g. ``render_bar(60) == "[████████████░░░░░░░░]"``. There is no percent
    suffix: :func:`render_progress` appends it for ``style="bar"`` when
    ``show_percent`` is set.
    """
    try:
        value = int(percent)
    except (TypeError, ValueError):
        value = 0
    try:
        size = max(0, int(width))
    except (TypeError, ValueError):
        size = 0
    filled = round(size * _clamp_percent(value) / 100)
    return "[" + _BAR_FULL * filled + _BAR_EMPTY * (size - filled) + "]"


def _render_table(
    events: List[ProgressEvent],
    columns: Iterable[str],
    labels: Optional[Mapping[str, str]],
) -> str:
    """GFM table over the filtered ``columns``; ``labels`` override headers."""
    filtered = _filter_columns(columns)
    if not filtered:
        return ""
    names = dict(COLUMN_LABELS)
    if labels:
        names.update({key: value for key, value in labels.items() if key in names})
    header = "| " + " | ".join(names[column] for column in filtered) + " |"
    divider = "| " + " | ".join("---" for _ in filtered) + " |"
    rows = [
        "| " + " | ".join(_cell(event, column) for column in filtered) + " |"
        for event in events
    ]
    return "\n".join([header, divider] + rows)


def _render_text(events: List[ProgressEvent], show_percent: bool) -> str:
    """One ``- <task> [<status>] ...`` line per event plus a total line."""
    lines: List[str] = []
    for event in events:
        line = "- %s [%s]" % (
            _clean_cell(event.title or event.task_id) or EMPTY_CELL,
            _clean_cell(event.status) or EMPTY_CELL,
        )
        token = _progress_token(event)
        if show_percent and token:
            line += " " + token
        if event.scope or event.impact:
            line += " — " + _scope_with_impact(event)
        lines.append(line)
    done, units = totals(events)
    total = "- total:"
    if show_percent:
        total += " %d%%" % overall_percent(events)
    total += " (%d/%d)" % (done, units)
    lines.append(total)
    return "\n".join(lines)


def render_progress(
    events: Iterable[ProgressEvent],
    *,
    style: str = "auto",
    columns: Iterable[str] = DEFAULT_COLUMNS,
    show_percent: bool = True,
    labels: Optional[Mapping[str, str]] = None,
) -> str:
    """Render ``events`` as provider-agnostic Markdown; never a bar in ``auto``.

    An empty event list and ``style="off"`` both yield ``""``; an unknown
    style is treated as ``auto``. ``auto``/``table`` print the
    ``**Progress: <p>% (<done>/<units>)**`` header (``**Progress: 0%**`` when
    nothing is measurable) followed by a blank line and a GFM table over the
    :data:`COLUMN_LABELS`-filtered ``columns``. ``bar`` adds
    :func:`render_bar` as its own line right after the header (percent suffix
    only with ``show_percent``). ``text`` prints one line per event plus the
    total. Output is plain text: no HTML and no ANSI sequences.
    """
    items = [event for event in (events or ()) if isinstance(event, ProgressEvent)]
    if not items:
        return ""
    chosen = _normalize_style(style)
    if chosen == "off":
        return ""
    if chosen == "text":
        return _render_text(items, show_percent)

    percent = overall_percent(items)
    done, units = totals(items)
    lines: List[str] = []
    if show_percent:
        if units:
            lines.append("**Progress: %d%% (%d/%d)**" % (percent, done, units))
        else:
            lines.append("**Progress: 0%**")
    if chosen == "bar":
        bar = render_bar(percent)
        lines.append(bar + (" %d%%" % percent if show_percent else ""))
    table = _render_table(items, columns, labels)
    if lines and table:
        lines.append("")
    if table:
        lines.append(table)
    return "\n".join(lines)
