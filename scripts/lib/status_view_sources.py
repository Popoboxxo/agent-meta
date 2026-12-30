"""Read-only artefact adapters for checkpoint, progress and plan ledger (issue #1720).

Shared redaction/time/result helpers plus the checkpoint, progress and ledger
source adapters used by ``collect_status`` (IC-2).
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .checkpoint import (
    CheckpointPathError,
    CheckpointStore,
    iter_valid_checkpoints,
)
from .consistency.spec_plan import parse_task_ledgers
from .plan_identity import TASK_HEADER_RE, derive_plan_id, make_task_ref
from .progress import read_progress
from .status_view_types import (
    _MIN_DT,
    SourceGap,
    _aware_dt,
    normalize_agent_status,
)

_TASK_NUM_RE = re.compile(r"(\d+)")
_ISO_TS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[Tt ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?"
    r"(Z|z|[+-]\d{2}:\d{2})?$"
)
#: Host-path tokens redacted from every emitted gap message: Windows drive,
#: UNC share, home-relative, file:// URI and generic absolute Unix paths.
_PATH_TOKEN_RE = re.compile(
    r"(?:file://[^\s,;()]+"
    r"|(?<![\w])[A-Za-z]:[\\/][^\s,;()]+"
    r"|\\\\[^\s,;()]+"
    r"|(?<![\w])~[\\/][^\s,;()]+"
    r"|(?<![\w./])/(?!/)[^\s,;()]+)"
)


def _normalize_iso_text(text: str) -> str:
    match = _ISO_TS_RE.match(text)
    if match is None:
        return text
    date, clock, fraction, offset = match.groups()
    if fraction is not None:
        clock = "{}.{}".format(clock, (fraction + "000000")[:6])
    if offset in ("Z", "z"):
        offset = "+00:00"
    return "{}T{}{}".format(date, clock, offset or "")


def _parse_time(value: object) -> Optional[datetime]:
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            if not math.isfinite(float(value)):
                return None
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        if isinstance(value, datetime):
            return _aware_dt(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            parsed = datetime.fromisoformat(_normalize_iso_text(text))
            return _aware_dt(parsed)
    except Exception:
        return None
    return None


def _redact(text: object, limit: int = 160) -> str:
    value = " ".join(str(text).split())
    value = _PATH_TOKEN_RE.sub("<path>", value)
    return value[:limit]


def _safe_message(exc: BaseException) -> str:
    return _redact(str(exc), 100)


def _exc_gap(source: str, exc: BaseException) -> SourceGap:
    return SourceGap(
        source=source,
        message="{}: {}".format(type(exc).__name__, _safe_message(exc)),
        kind="unavailable",
    )


def _add_gap(gaps: List[SourceGap], gap: SourceGap) -> None:
    if gap not in gaps:
        gaps.append(gap)


def _task_number(value: object) -> object:
    if not isinstance(value, str) or not value:
        return float("inf")
    text = value.rsplit("#", 1)[-1]
    match = _TASK_NUM_RE.search(text)
    return int(match.group(1)) if match else float("inf")


def _map_status(raw: object) -> Tuple[str, bool, Optional[str]]:
    """Map a raw artifact status to ``(status, dead_label, issue_kind)``."""
    normalized = normalize_agent_status(raw)
    if normalized is not None:
        return normalized, False, None
    if raw is None:
        return "", False, None
    if isinstance(raw, str):
        text = raw.strip().lower().replace("-", "_")
        if not text:
            return "", False, None
        if text == "stalled":
            return "running", False, None
        if text == "dead":
            return "", True, None
        if text == "unknown":
            return "", False, "unknown"
    return "", False, "invalid"


def _result(
    state: str = "empty",
    records: Optional[List[dict]] = None,
    gaps: Optional[List[SourceGap]] = None,
    extra: Optional[dict] = None,
) -> dict:
    return {
        "state": state,
        "records": records or [],
        "gaps": gaps or [],
        "extra": extra or {},
    }


def _plan_id_from_ref(task_ref: object) -> Optional[str]:
    if isinstance(task_ref, str) and "#" in task_ref:
        prefix = task_ref.split("#", 1)[0]
        if prefix:
            return prefix
    return None


def _newest_event_ts(events: object) -> Optional[datetime]:
    newest = None
    for event in events or []:
        if not isinstance(event, dict):
            continue
        ts = _parse_time(event.get("ts"))
        if ts is not None and (newest is None or ts > newest):
            newest = ts
    return newest


def _first_non_blank(*values: object) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _issue_gap(
    source: str, issue_kind: Optional[str], raw_status: object, label: str
) -> Optional[SourceGap]:
    safe_label = _redact(label, 80)
    if issue_kind == "unknown":
        return SourceGap(
            source, "unknown status for {}".format(safe_label), "missing"
        )
    if issue_kind == "invalid":
        return SourceGap(
            source,
            "unknown status {} for {}".format(
                _redact(repr(raw_status), 60), safe_label
            ),
            "deviation",
        )
    return None


def _collect_checkpoints(
    project_root: Path,
    config: Optional[dict],
    sessions: List[Optional[str]],
    store: Optional[CheckpointStore],
) -> dict:
    source = "checkpoint"
    if store is None:
        return _result(
            state="unavailable",
            gaps=[SourceGap(source, "checkpoint store unavailable", "unavailable")],
        )
    aggregates: Dict[object, dict] = {}
    gaps: List[SourceGap] = []
    unavailable = False
    plan_ids = set()

    def add_version(key: object, cp: object, sid: str, idx: int) -> None:
        ts = _parse_time(cp.timestamp)
        status, dead_label, issue_kind = _map_status(cp.status)
        task_ref = cp.task_ref or make_task_ref(cp.plan_id, cp.task_id) or ""
        fields = {
            "agent": cp.agent or "",
            "task": cp.task_description or cp.task_id or "",
            "task_ref": task_ref,
            "status": status,
            "result": cp.result or cp.next_step or "",
        }
        blocked = _first_non_blank(cp.status_summary, cp.next_step, cp.result)
        current = aggregates.get(key)
        compare = (ts is not None, ts or _MIN_DT, idx)
        if current is None or compare >= current["compare"]:
            record = {
                "compare": compare,
                "fields": fields,
                "blocked": blocked,
                "dead_label": dead_label,
                "issue_kind": issue_kind,
                "raw_status": cp.status,
                "agent": cp.agent or "",
                "task_ref": task_ref,
                "task_id": cp.task_id or "",
                "plan_id": cp.plan_id,
            }
            if current is None:
                aggregates[key] = {
                    "record": record,
                    "timestamps": [],
                    "running_times": [],
                    "sessions": {sid},
                }
            else:
                current["record"] = record
                current["sessions"].add(sid)
        entry = aggregates[key]
        if ts is not None:
            entry["timestamps"].append(ts)
            if status == "running":
                entry["running_times"].append(ts)
        if cp.plan_id:
            plan_ids.add(cp.plan_id)

    for sid in sessions or []:
        if not isinstance(sid, str) or not sid:
            continue
        try:
            session = store.load_session(sid)
        except CheckpointPathError as exc:
            _add_gap(gaps, _exc_gap(source, exc))
            unavailable = True
            continue
        except Exception as exc:
            _add_gap(gaps, _exc_gap(source, exc))
            unavailable = True
            continue
        if session is None:
            try:
                exists = (store.checkpoint_dir / "{}.json".format(sid)).exists()
            except Exception:
                exists = False
            if exists:
                _add_gap(
                    gaps,
                    SourceGap(source, "corrupt checkpoint session", "unavailable"),
                )
                unavailable = True
            continue
        if not isinstance(session, dict):
            continue
        raw_checkpoints = session.get("checkpoints")
        valid = iter_valid_checkpoints(raw_checkpoints)
        if isinstance(raw_checkpoints, list) and raw_checkpoints and not valid:
            _add_gap(
                gaps,
                SourceGap(source, "corrupt checkpoint entries", "unavailable"),
            )
            unavailable = True
            continue
        session_id = session.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            session_id = sid
        for idx, cp in enumerate(valid):
            task_ref = cp.task_ref or make_task_ref(cp.plan_id, cp.task_id) or ""
            if task_ref:
                key: object = ("ref", task_ref)
            else:
                key = (
                    "cp",
                    session_id,
                    cp.agent or "",
                    cp.task_id or "",
                    cp.task_description or "",
                )
            add_version(key, cp, session_id, idx)

    records: List[dict] = []
    for key, entry in aggregates.items():
        record = entry["record"]
        task_ref = record["task_ref"]
        label = task_ref or record["agent"] or record["task_id"] or "unknown"
        issue_kind = record["issue_kind"]
        status_issue = bool(record["dead_label"] or issue_kind)
        issue_gap = _issue_gap(source, issue_kind, record["raw_status"], label)
        if issue_gap is not None:
            _add_gap(gaps, issue_gap)
        plan_ids.add(record["plan_id"])
        if record["plan_id"] is None and _plan_id_from_ref(task_ref):
            plan_ids.add(_plan_id_from_ref(task_ref))
        records.append(
            {
                "key": key,
                "fields": record["fields"],
                "blocked": record["blocked"],
                "timestamps": entry["timestamps"],
                "running_times": entry["running_times"],
                "sessions": entry["sessions"],
                "task_number": _task_number(task_ref or record["task_id"]),
                "dead_label": record["dead_label"],
                "dead_label_source": source if record["dead_label"] else "",
                "status_issue": status_issue,
                "plan_ref_prefix": _plan_id_from_ref(task_ref) or "",
            }
        )
    state = "ok" if records else ("unavailable" if unavailable or gaps else "empty")
    return _result(
        state=state,
        records=records,
        gaps=gaps,
        extra={"plan_ids": {p for p in plan_ids if isinstance(p, str) and p}},
    )


def _collect_progress(
    project_root: Path,
    config: Optional[dict],
    sessions: List[Optional[str]],
) -> dict:
    source = "progress"
    events = read_progress(
        project_root, config=config if isinstance(config, dict) else None
    )
    if not events:
        return _result(state="empty")
    records: List[dict] = []
    gaps: List[SourceGap] = []
    plan_ids = set()
    for event in events:
        task_ref = make_task_ref(event.plan_id, event.task_id) or ""
        key: object = ("ref", task_ref) if task_ref else ("task", event.task_id)
        status, dead_label, issue_kind = _map_status(event.status)
        status_issue = bool(dead_label or issue_kind)
        label = task_ref or event.agent or event.task_id or "unknown"
        issue_gap = _issue_gap(source, issue_kind, event.status, label)
        if issue_gap is not None:
            _add_gap(gaps, issue_gap)
        ts = _parse_time(event.ts)
        timestamps = [ts] if ts is not None else []
        running_times = [ts] if ts is not None and status == "running" else []
        blocked = _first_non_blank(event.details, event.impact)
        if event.plan_id:
            plan_ids.add(event.plan_id)
        if _plan_id_from_ref(task_ref):
            plan_ids.add(_plan_id_from_ref(task_ref))
        records.append(
            {
                "key": key,
                "fields": {
                    "agent": event.agent or "",
                    "task": event.title or event.task_id or "",
                    "task_ref": task_ref,
                    "status": status,
                    "result": event.details or event.impact or "",
                },
                "blocked": blocked,
                "timestamps": timestamps,
                "running_times": running_times,
                "sessions": set(),
                "task_number": _task_number(task_ref or event.task_id),
                "dead_label": dead_label,
                "dead_label_source": source if dead_label else "",
                "status_issue": status_issue,
                "plan_ref_prefix": _plan_id_from_ref(task_ref) or "",
            }
        )
    return _result(
        state="ok",
        records=records,
        gaps=gaps,
        extra={"plan_ids": {p for p in plan_ids if isinstance(p, str) and p}},
    )


def _configured_plans_dir(config: Optional[dict]) -> str:
    if isinstance(config, dict):
        workflow = config.get("spec-plan-workflow")
        if isinstance(workflow, dict):
            paths = workflow.get("paths")
            if isinstance(paths, dict):
                plans = paths.get("plans")
                if isinstance(plans, str) and plans.strip():
                    return plans
    return "docs/plans"


def _resolve_plan_file(
    project_root: Path, config: Optional[dict], hint: dict
) -> Optional[Path]:
    root = project_root.resolve()
    for rel in sorted(set(hint.get("plan_paths") or [])):
        if not isinstance(rel, str) or not rel:
            continue
        try:
            candidate = Path(rel)
            if candidate.is_absolute():
                continue
            resolved = (root / candidate).resolve()
            resolved.relative_to(root)
            if resolved.is_file():
                return resolved
        except Exception:
            continue
    plan_ids = sorted(
        {pid for pid in (hint.get("plan_ids") or []) if isinstance(pid, str) and pid}
    )
    if not plan_ids:
        return None
    try:
        plans_dir = Path(_configured_plans_dir(config))
        if plans_dir.is_absolute():
            return None
        base = (root / plans_dir).resolve()
        base.relative_to(root)
        if not base.is_dir():
            return None
    except Exception:
        return None
    for plan_id in plan_ids:
        for path in sorted(base.glob("*.md")):
            try:
                if derive_plan_id(path) == plan_id:
                    return path
            except OSError:
                continue
    return None


def _collect_ledger(
    project_root: Path,
    config: Optional[dict],
    sessions: List[Optional[str]],
    hint: dict,
) -> dict:
    source = "ledger"
    root = Path(project_root)
    path = _resolve_plan_file(root, config, hint)
    if path is None:
        return _result(
            state="empty",
            gaps=[SourceGap(source, "plan ledger not found", "missing")],
        )
    try:
        plan_ref = path.resolve().relative_to(root.resolve()).as_posix()
        text = path.read_text(encoding="utf-8")
    except Exception as exc:
        return _result(
            state="unavailable",
            gaps=[_exc_gap(source, exc)],
        )
    try:
        ledgers = parse_task_ledgers(path, text)
        plan_id = derive_plan_id(path, text)
    except Exception as exc:
        return _result(
            state="unavailable",
            gaps=[_exc_gap(source, exc)],
        )
    if not ledgers:
        return _result(
            state="empty",
            gaps=[SourceGap(source, "plan ledger has no tasks", "missing")],
            extra={"plan_ref": plan_ref, "plan_paths": [plan_ref]},
        )
    seen = []
    records: List[dict] = []
    for header in TASK_HEADER_RE.finditer(text):
        raw_id = header.group(1).strip()
        task_id = raw_id
        if task_id not in ledgers and ("task-" + raw_id) in ledgers:
            task_id = "task-" + raw_id
        ledger = ledgers.get(task_id)
        if ledger is None or task_id in seen:
            continue
        seen.append(task_id)
        title = (header.group(2) or "").strip()
        task_ref = make_task_ref(plan_id, task_id) or ""
        status = (
            "done"
            if ledger.get("complete")
            else ("running" if ledger.get("checked", 0) > 0 else "pending")
        )
        records.append(
            {
                "key": ("ref", task_ref) if task_ref else ("ledger", task_id),
                "fields": {
                    "agent": "",
                    "task": title or task_id,
                    "task_ref": task_ref,
                    "status": status,
                    "result": "",
                },
                "blocked": "",
                "timestamps": [],
                "running_times": [],
                "sessions": set(),
                "task_number": _task_number(task_id),
                "dead_label": False,
                "dead_label_source": "",
                "status_issue": False,
                "plan_ref_prefix": plan_id,
            }
        )
    tasks_done = sum(1 for info in ledgers.values() if info.get("complete"))
    steps_done = sum(int(info.get("checked", 0)) for info in ledgers.values())
    steps_total = sum(int(info.get("total", 0)) for info in ledgers.values())
    next_task = ""
    ordered_ids = seen or list(ledgers)
    for task_id in ordered_ids:
        info = ledgers.get(task_id, {})
        if not info.get("complete"):
            next_task = task_id
            break
    if not next_task:
        for task_id, info in ledgers.items():
            if not info.get("complete"):
                next_task = task_id
                break
    extra = {
        "plan_ref": plan_ref,
        "plan_id": plan_id,
        "plan_paths": [plan_ref],
        "plan_ids": [plan_id] if plan_id else [],
        "tasks_done": tasks_done,
        "tasks_total": len(ledgers),
        "steps_done": steps_done,
        "steps_total": steps_total,
        "next_task": next_task,
    }
    return _result(state="ok", records=records, extra=extra)


