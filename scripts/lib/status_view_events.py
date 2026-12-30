"""Read-only handoff and viz source adapters and session discovery (issue #1720).

Implements the handoff/recovery and viz-event adapters plus the session
candidate discovery used by ``collect_status`` (IC-2).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import recovery, viz
from .checkpoint import CheckpointPathError, CheckpointStore
from .status_view_sources import (
    _add_gap,
    _exc_gap,
    _newest_event_ts,
    _parse_time,
    _plan_id_from_ref,
    _result,
    _task_number,
)
from .status_view_types import _MIN_DT, SourceGap


def _collect_handoff(
    project_root: Path,
    config: Optional[dict],
    sessions: List[Optional[str]],
    store: Optional[CheckpointStore],
    *,
    include_all: bool = False,
) -> dict:
    source = "handoff"
    try:
        sources = recovery.resolve_recovery_sources(
            project_root, store=store, max_age_seconds=-1
        )
    except CheckpointPathError as exc:
        return _result(state="unavailable", gaps=[_exc_gap(source, exc)])
    except Exception as exc:
        return _result(state="unavailable", gaps=[_exc_gap(source, exc)])
    selected = {sid for sid in (sessions or [])}
    if include_all:
        filtered = list(sources)
    elif selected:
        filtered = [
            s
            for s in sources
            if s.session_id in selected
            or (None in selected and getattr(s, "source_format", "") == "legacy")
        ]
    else:
        filtered = []
    if not filtered:
        return _result(state="empty")
    records: List[dict] = []
    plan_paths: List[str] = []
    plan_ids = set()
    next_task = ""
    for recovery_source in filtered:
        if recovery_source.plan_id:
            plan_ids.add(recovery_source.plan_id)
        context = None
        try:
            context = recovery.build_resume_context(
                project_root, recovery_source.session_id, store=store
            )
        except Exception:
            context = None
        if context is not None:
            if isinstance(context.plan_path, str) and context.plan_path:
                plan_paths.append(context.plan_path)
            if context.plan_id:
                plan_ids.add(context.plan_id)
            if context.next_task_ref and not next_task:
                next_task = context.next_task_ref
        pending = list(recovery_source.pending_task_refs or ())
        if not next_task and pending:
            next_task = pending[0]
        if getattr(recovery_source, "source_format", "") == "legacy":
            for index, ref in enumerate(pending):
                task_ref = ref if "#" in ref else ""
                key: object = (
                    ("ref", ref)
                    if task_ref
                    else ("handoff", recovery_source.session_id, ref)
                )
                records.append(
                    {
                        "key": key,
                        "fields": {
                            "agent": "",
                            "task": ref,
                            "task_ref": task_ref,
                            "status": "",
                            "result": recovery_source.note if index == 0 else "",
                        },
                        "blocked": "",
                        "timestamps": [],
                        "running_times": [],
                        "sessions": {recovery_source.session_id},
                        "task_number": _task_number(ref),
                        "dead_label": False,
                        "dead_label_source": "",
                        "status_issue": True,
                        "plan_ref_prefix": (
                            _plan_id_from_ref(task_ref) if task_ref else ""
                        ),
                    }
                )
    return _result(
        state="ok",
        records=records,
        extra={
            "plan_paths": plan_paths,
            "plan_ids": {p for p in plan_ids if isinstance(p, str) and p},
            "next_task": next_task,
        },
    )


def _collect_viz(
    project_root: Path,
    sessions: List[Optional[str]],
) -> dict:
    source = "viz"
    modules: Dict[object, dict] = {}
    gaps: List[SourceGap] = []
    session_ends: Dict[object, datetime] = {}
    event_count = 0
    unavailable = False
    order = 0

    def ensure_key(key: object, agent: str, task_ref: str, sid: object) -> dict:
        record = modules.get(key)
        if record is None:
            record = {
                "key": key,
                "agent": agent,
                "task_ref": task_ref,
                "status": "",
                "status_key": None,
                "timestamps": [],
                "running_times": [],
                "sessions": {sid},
                "viz_failure_ts": None,
                "viz_recovery_ts": None,
                "viz_normal_end_ts": None,
            }
            modules[key] = record
        else:
            record["sessions"].add(sid)
        return record

    for sid in sessions or []:
        if sid is not None and (not isinstance(sid, str) or not sid):
            continue
        try:
            events = viz.read_events(project_root, sid) if sid is not None else viz.read_events(project_root)
        except Exception as exc:
            _add_gap(gaps, _exc_gap(source, exc))
            unavailable = True
            continue
        if events:
            event_count += len(events)
        for event in events or []:
            if not isinstance(event, dict):
                continue
            etype = event.get("event")
            if not isinstance(etype, str) or not etype:
                etype = "config_change" if event.get("type") else ""
            ts = _parse_time(event.get("ts"))
            if etype == "session_end":
                if ts is not None:
                    previous = session_ends.get(sid)
                    if previous is None or ts > previous:
                        session_ends[sid] = ts
                continue
            if etype in ("session_start", "config_change"):
                continue
            agent = event.get("agent")
            if not isinstance(agent, str) or not agent.strip():
                continue
            agent = agent.strip()
            raw_task_ref = event.get("task_ref")
            task_ref = (
                raw_task_ref.strip()
                if isinstance(raw_task_ref, str) and raw_task_ref.strip()
                else ""
            )
            key: object = ("ref", task_ref) if task_ref else ("agent", agent)
            record = ensure_key(key, agent, task_ref, sid)
            status = ""
            running_event = False
            failure = False
            normal_end = False
            if etype == "agent_start":
                status = "running"
                running_event = True
            elif etype == "agent_end":
                raw_status = event.get("status")
                if raw_status is None or (
                    isinstance(raw_status, str)
                    and raw_status.strip().lower()
                    in ("", "success", "done", "completed")
                ):
                    status = "done"
                    normal_end = True
                else:
                    failure = True
            elif etype in ("tool_call", "delegate_out"):
                status = "running"
                running_event = True
            order += 1
            if status:
                status_key = (ts is not None, ts or _MIN_DT, order)
                if record["status_key"] is None or status_key >= record["status_key"]:
                    record["status"] = status
                    record["status_key"] = status_key
            if ts is not None:
                record["timestamps"].append(ts)
                if running_event:
                    record["running_times"].append(ts)
                if failure:
                    previous = record["viz_failure_ts"]
                    if previous is None or ts > previous:
                        record["viz_failure_ts"] = ts
                if etype == "agent_start" or (etype == "agent_end" and normal_end):
                    previous = record["viz_recovery_ts"]
                    if previous is None or ts > previous:
                        record["viz_recovery_ts"] = ts
                if normal_end:
                    previous = record["viz_normal_end_ts"]
                    if previous is None or ts > previous:
                        record["viz_normal_end_ts"] = ts

    records: List[dict] = []
    for record in modules.values():
        plan_prefix = _plan_id_from_ref(record["task_ref"]) or ""
        records.append(
            {
                "key": record["key"],
                "fields": {
                    "agent": record["agent"],
                    "task": "",
                    "task_ref": record["task_ref"],
                    "status": record["status"],
                    "result": "",
                },
                "blocked": "",
                "timestamps": record["timestamps"],
                "running_times": record["running_times"],
                "sessions": record["sessions"],
                "task_number": _task_number(record["task_ref"]),
                "dead_label": False,
                "dead_label_source": "",
                "status_issue": False,
                "viz_failure_ts": record["viz_failure_ts"],
                "viz_recovery_ts": record["viz_recovery_ts"],
                "viz_normal_end_ts": record["viz_normal_end_ts"],
                "plan_ref_prefix": plan_prefix,
            }
        )
    state = "ok" if event_count else ("unavailable" if unavailable else "empty")
    return _result(
        state=state,
        records=records,
        gaps=gaps,
        extra={"session_ends": session_ends},
    )


def _discover_candidates(
    project_root: Path,
    config: Optional[dict],
    store: Optional[CheckpointStore],
) -> Tuple[List[dict], List[SourceGap]]:
    candidates: List[dict] = []
    gaps: List[SourceGap] = []
    if store is not None:
        try:
            session_ids = store.list_sessions()
        except CheckpointPathError as exc:
            _add_gap(gaps, _exc_gap("checkpoint", exc))
            session_ids = []
        except Exception as exc:
            _add_gap(gaps, _exc_gap("checkpoint", exc))
            session_ids = []
        for sid in sorted(session_ids):
            try:
                session = store.load_session(sid)
            except Exception as exc:
                _add_gap(gaps, _exc_gap("checkpoint", exc))
                continue
            updated = None
            if isinstance(session, dict):
                updated = _parse_time(session.get("updated_at"))
                if updated is None:
                    updated = _parse_time(session.get("created_at"))
            candidates.append(
                {"sid": sid, "ts": updated, "priority": 2}
            )
    try:
        viz_sessions = viz.list_sessions(project_root)
    except Exception as exc:
        _add_gap(gaps, _exc_gap("viz", exc))
        viz_sessions = []
    for sid in sorted(viz_sessions):
        try:
            events = viz.read_events(project_root, sid)
        except Exception as exc:
            _add_gap(gaps, _exc_gap("viz", exc))
            events = []
        candidates.append(
            {"sid": sid, "ts": _newest_event_ts(events), "priority": 1}
        )
    try:
        legacy_path = viz.get_event_log_path(project_root)
        legacy_exists = legacy_path.exists()
    except Exception:
        legacy_exists = False
    if legacy_exists:
        try:
            events = viz.read_events(project_root)
        except Exception as exc:
            _add_gap(gaps, _exc_gap("viz", exc))
            events = []
        candidates.append(
            {"sid": None, "ts": _newest_event_ts(events), "priority": 1}
        )
    return candidates, gaps


def _candidate_key(candidate: dict) -> tuple:
    ts = candidate.get("ts")
    return (
        1 if ts is not None else 0,
        ts if ts is not None else _MIN_DT,
        candidate.get("priority", 0),
        candidate.get("sid") or "",
    )

