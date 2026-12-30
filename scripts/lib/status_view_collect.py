"""Read-only artefact status collection and row merging (issue #1720).

Row accumulator, precedence merge, candidate selection and ``collect_status``
(IC-2). Adapters live in the sibling ``status_view_*`` modules.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .checkpoint import CheckpointStore, validate_session_id
from .status_view_events import (
    _candidate_key,
    _collect_handoff,
    _collect_viz,
    _discover_candidates,
)
from .status_view_sources import (
    _add_gap,
    _collect_checkpoints,
    _collect_ledger,
    _collect_progress,
    _exc_gap,
    _redact,
    _result,
)
from .status_view_types import (
    SOURCES,
    AgentStatusRow,
    SourceGap,
    StatusSnapshot,
    _aware_dt,
    classify_liveness,
    resolve_agent_status_config,
    resolve_liveness_thresholds,
)

_PRECEDENCE = ("checkpoint", "ledger", "progress", "handoff", "viz")


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


class _RowAccumulator:
    __slots__ = (
        "key",
        "source",
        "fields",
        "field_sources",
        "blocked",
        "times",
        "running_times",
        "sessions",
        "dead_label",
        "dead_label_source",
        "status_issue",
        "viz_failure_ts",
        "viz_recovery_ts",
        "viz_normal_end_ts",
        "task_number",
        "plan_prefix",
    )

    def __init__(self, key: object, source: str, task_number: object, plan_prefix: str) -> None:
        self.key = key
        self.source = source
        self.fields: Dict[str, str] = {}
        self.field_sources: Dict[str, str] = {}
        self.blocked: List[Tuple[str, str]] = []
        self.times: List[datetime] = []
        self.running_times: List[datetime] = []
        self.sessions = set()
        self.dead_label = False
        self.dead_label_source = ""
        self.status_issue = False
        self.viz_failure_ts: Optional[datetime] = None
        self.viz_recovery_ts: Optional[datetime] = None
        self.viz_normal_end_ts: Optional[datetime] = None
        self.task_number = task_number
        self.plan_prefix = plan_prefix


def _merge_record(
    acc_map: Dict[object, _RowAccumulator],
    record: dict,
    source: str,
    gaps: List[SourceGap],
) -> None:
    key = record["key"]
    acc = None
    if source == "viz" and isinstance(key, tuple) and key[0] == "agent":
        agent = record["fields"].get("agent", "")
        matches = [
            candidate
            for candidate in acc_map.values()
            if agent and candidate.fields.get("agent") == agent
        ]
        if len(matches) == 1:
            acc = matches[0]
    if acc is None:
        acc = acc_map.get(key)
    if acc is None:
        acc = _RowAccumulator(
            key,
            source,
            record.get("task_number", float("inf")),
            record.get("plan_ref_prefix", ""),
        )
        acc_map[key] = acc
    else:
        number = record.get("task_number")
        if number is not None and number < acc.task_number:
            acc.task_number = number
        if record.get("plan_ref_prefix") and not acc.plan_prefix:
            acc.plan_prefix = record.get("plan_ref_prefix", "")
    for field in ("agent", "task", "task_ref", "status", "result"):
        value = record["fields"].get(field, "")
        if not value:
            continue
        existing = acc.fields.get(field, "")
        if not existing:
            acc.fields[field] = value
            acc.field_sources[field] = source
        elif existing != value:
            existing_source = acc.field_sources.get(field, source)
            if existing_source == source:
                acc.fields[field] = value
            else:
                _add_gap(
                    gaps,
                    SourceGap(
                        source,
                        "{} differs from {}: {} vs {}".format(
                            field,
                            existing_source,
                            _redact(value, 60),
                            _redact(existing, 60),
                        ),
                        "deviation",
                    ),
                )
    blocked = record.get("blocked", "")
    if blocked:
        acc.blocked.append((source, blocked))
    acc.times.extend(record.get("timestamps") or [])
    acc.running_times.extend(record.get("running_times") or [])
    acc.sessions.update(record.get("sessions") or set())
    if record.get("dead_label"):
        acc.dead_label = True
        if not acc.dead_label_source:
            acc.dead_label_source = record.get("dead_label_source") or source
    if record.get("status_issue"):
        acc.status_issue = True
    for attr in ("viz_failure_ts", "viz_recovery_ts", "viz_normal_end_ts"):
        incoming = record.get(attr)
        if incoming is not None:
            current = getattr(acc, attr)
            if current is None or incoming > current:
                setattr(acc, attr, incoming)



def _collect_status_impl(
    project_root: Path,
    config: Optional[dict],
    session_id: Optional[str],
    scope: str,
    now: Optional[datetime],
) -> StatusSnapshot:
    root = Path(project_root)
    current = _aware_dt(now)
    if current is None:
        current = datetime.now(timezone.utc)
    scope_norm = "all" if scope == "all" else "current"
    cfg = resolve_agent_status_config(config)
    config_dict = config if isinstance(config, dict) else None
    store: Optional[CheckpointStore] = None
    discovery_gaps: List[SourceGap] = []
    try:
        store = CheckpointStore.from_config(root, config_dict)
    except Exception as exc:
        _add_gap(discovery_gaps, _exc_gap("checkpoint", exc))
        store = None

    selected: List[Optional[str]] = []
    snapshot_session: Optional[str] = None
    explicit = session_id is not None
    if explicit:
        valid = False
        try:
            if isinstance(session_id, str):
                validate_session_id(session_id)
                valid = True
        except Exception:
            valid = False
        if valid:
            selected = [session_id]
            snapshot_session = session_id
        else:
            _add_gap(
                discovery_gaps,
                SourceGap("checkpoint", "invalid session id", "unavailable"),
            )
    else:
        candidates, candidate_gaps = _discover_candidates(
            root, config_dict, store
        )
        for gap in candidate_gaps:
            _add_gap(discovery_gaps, gap)
        if scope_norm == "all":
            seen = set()
            for candidate in candidates:
                sid = candidate.get("sid")
                if sid not in seen:
                    seen.add(sid)
                    selected.append(sid)
            snapshot_session = None
        elif candidates:
            winner = max(candidates, key=_candidate_key)
            selected = [winner.get("sid")]
            snapshot_session = winner.get("sid")

    # Resolve the public facade lazily so callers/tests that monkeypatch a
    # symbol on ``lib.status_view`` (e.g. an adapter or the threshold resolver)
    # keep observing their replacement after the internal module split.
    from . import status_view as facade

    results: Dict[str, dict] = {}

    def run(source: str, callback) -> None:
        try:
            results[source] = callback()
        except Exception as exc:
            results[source] = _result(
                state="unavailable", gaps=[_exc_gap(source, exc)]
            )

    run(
        "checkpoint",
        lambda: facade._collect_checkpoints(root, config_dict, selected, store),
    )
    run(
        "progress",
        lambda: facade._collect_progress(root, config_dict, selected),
    )
    run(
        "handoff",
        lambda: facade._collect_handoff(
            root,
            config_dict,
            selected,
            store,
            include_all=(scope_norm == "all" and not explicit),
        ),
    )
    plan_paths: List[str] = []
    plan_ids = set()
    for source in ("checkpoint", "progress", "handoff"):
        extra = results.get(source, {}).get("extra", {})
        plan_paths.extend(
            p for p in (extra.get("plan_paths") or []) if isinstance(p, str)
        )
        plan_ids.update(
            p for p in (extra.get("plan_ids") or []) if isinstance(p, str) and p
        )
    for source in ("checkpoint", "progress"):
        for record in results.get(source, {}).get("records", []):
            prefix = record.get("plan_ref_prefix")
            if prefix:
                plan_ids.add(prefix)
    run(
        "ledger",
        lambda: facade._collect_ledger(
            root, config_dict, selected, {"plan_paths": plan_paths, "plan_ids": plan_ids}
        ),
    )
    run("viz", lambda: facade._collect_viz(root, selected))

    gaps: List[SourceGap] = []
    for gap in discovery_gaps:
        _add_gap(gaps, gap)
    acc_map: Dict[object, _RowAccumulator] = {}
    source_states: Dict[str, str] = {}
    for source in _PRECEDENCE:
        result = results.get(source) or _result()
        state = result.get("state", "empty")
        source_states[source] = state
        for gap in result.get("gaps") or []:
            _add_gap(gaps, gap)
        for record in result.get("records") or []:
            _merge_record(acc_map, record, source, gaps)
        if state == "empty" and not any(
            gap.source == source for gap in gaps
        ):
            _add_gap(
                gaps,
                SourceGap(source, "no {} data".format(source), "missing"),
            )
        elif state == "unavailable" and not any(
            gap.source == source and gap.kind == "unavailable" for gap in gaps
        ):
            _add_gap(
                gaps,
                SourceGap(source, "{} unavailable".format(source), "unavailable"),
            )
    for source in SOURCES:
        if source_states.get(source) != "ok" and any(
            gap.source == source and gap.kind == "unavailable" for gap in gaps
        ):
            source_states[source] = "unavailable"
        else:
            source_states.setdefault(source, "empty")

    ledger_extra = results.get("ledger", {}).get("extra", {})
    handoff_extra = results.get("handoff", {}).get("extra", {})
    plan_ref = ledger_extra.get("plan_ref", "") or ""
    if not plan_ref:
        handoff_paths = [
            p for p in (handoff_extra.get("plan_paths") or []) if isinstance(p, str)
        ]
        plan_ref = sorted(handoff_paths)[0] if handoff_paths else ""
    next_task = ledger_extra.get("next_task", "") or handoff_extra.get("next_task", "") or ""
    session_ends = results.get("viz", {}).get("extra", {}).get("session_ends", {}) or {}
    default_session_set = set(selected) if len(selected) == 1 else set()

    final_rows: List[Tuple[tuple, AgentStatusRow]] = []
    terminal_evidence: List[Tuple[str, str]] = []
    for acc in acc_map.values():
        fields = acc.fields
        status = fields.get("status", "")
        label = (
            fields.get("task_ref")
            or fields.get("agent")
            or fields.get("task")
            or "unknown"
        )
        started_dt = min(acc.times) if acc.times else None
        last_dt = max(acc.times) if acc.times else None
        running_latest = max(acc.running_times) if acc.running_times else None
        row_sessions = set(acc.sessions)
        if not row_sessions:
            row_sessions = set(default_session_set)
        session_end_latest = None
        for sid in row_sessions:
            if sid in session_ends:
                end_ts = session_ends[sid]
                if session_end_latest is None or end_ts > session_end_latest:
                    session_end_latest = end_ts
        terminal_session = session_end_latest is not None and (
            running_latest is None or session_end_latest > running_latest
        )
        terminal_agent = (
            acc.viz_failure_ts is not None
            and (running_latest is None or acc.viz_failure_ts > running_latest)
            and (
                acc.viz_recovery_ts is None
                or acc.viz_failure_ts > acc.viz_recovery_ts
            )
        )
        terminal = bool(terminal_session or terminal_agent)
        threshold, dead_after = facade.resolve_liveness_thresholds(
            plan_ref, project_root=root, config=config
        )
        if acc.dead_label:
            effective_status = status if status else "running"
            candidate_liveness = classify_liveness(
                effective_status,
                last_dt,
                now=current,
                threshold_minutes=threshold,
                dead_after_minutes=dead_after,
                terminal_signaled=terminal,
                liveness_enabled=cfg.liveness_enabled,
            )
            if candidate_liveness == "dead":
                liveness = "dead"
            else:
                liveness = classify_liveness(
                    status or None,
                    last_dt,
                    now=current,
                    threshold_minutes=threshold,
                    dead_after_minutes=dead_after,
                    terminal_signaled=terminal,
                    liveness_enabled=cfg.liveness_enabled,
                )
                _add_gap(
                    gaps,
                    SourceGap(
                        acc.dead_label_source or acc.source,
                        "dead label without terminal signal or hard deadline: {}".format(
                            _redact(label, 80)
                        ),
                        "deviation",
                    ),
                )
        else:
            liveness = classify_liveness(
                status or None,
                last_dt,
                now=current,
                threshold_minutes=threshold,
                dead_after_minutes=dead_after,
                terminal_signaled=terminal,
                liveness_enabled=cfg.liveness_enabled,
            )
        if not status and not acc.status_issue:
            _add_gap(
                gaps,
                SourceGap(
                    acc.source,
                    "status missing: {}".format(_redact(label, 80)),
                    "missing",
                ),
            )
        blocked_reason = ""
        if status == "blocked":
            candidates = [
                (src, value) for src, value in acc.blocked if value.strip()
            ]
            if candidates:
                chosen_source, chosen_value = candidates[0]
                blocked_reason = chosen_value
                for src, value in candidates[1:]:
                    if src != chosen_source and value != chosen_value:
                        _add_gap(
                            gaps,
                            SourceGap(
                                src,
                                "blocked_reason differs from {}: {} vs {}".format(
                                    chosen_source,
                                    _redact(value, 60),
                                    _redact(chosen_value, 60),
                                ),
                                "deviation",
                            ),
                        )
            else:
                _add_gap(
                    gaps,
                    SourceGap(
                        acc.source,
                        "blocked without reason: {}".format(_redact(label, 80)),
                        "missing",
                    ),
                )
        row = AgentStatusRow(
            agent=fields.get("agent", ""),
            role="",
            task=fields.get("task", ""),
            task_ref=fields.get("task_ref", ""),
            status=status,
            liveness=liveness,
            blocked_reason=blocked_reason,
            started_at=_iso(started_dt) if started_dt is not None else None,
            last_activity=_iso(last_dt) if last_dt is not None else None,
            result=fields.get("result", ""),
            source=acc.source,
        )
        if terminal:
            terminal_evidence.append((row.task_ref, row.agent))
        sort_key = (
            acc.plan_prefix or "",
            acc.task_number,
            row.task_ref,
            row.agent,
            row.task,
        )
        final_rows.append((sort_key, row))
    final_rows.sort(key=lambda item: item[0])
    sources = tuple(
        (source, source_states.get(source, "empty")) for source in SOURCES
    )
    return StatusSnapshot(
        generated_at=_iso(current),
        scope=scope_norm,
        session_id=snapshot_session,
        plan_ref=plan_ref,
        next_task=next_task,
        tasks_done=int(ledger_extra.get("tasks_done", 0) or 0),
        tasks_total=int(ledger_extra.get("tasks_total", 0) or 0),
        steps_done=int(ledger_extra.get("steps_done", 0) or 0),
        steps_total=int(ledger_extra.get("steps_total", 0) or 0),
        rows=tuple(row for _, row in final_rows),
        sources=sources,
        gaps=tuple(gaps),
        _terminal_evidence=tuple(terminal_evidence),
    )


def collect_status(
    project_root: Path,
    config: Optional[dict] = None,
    *,
    session_id: Optional[str] = None,
    scope: str = "current",
    now: Optional[datetime] = None,
) -> StatusSnapshot:
    """Collect the fail-soft artefact status snapshot (never raises)."""
    try:
        return _collect_status_impl(
            Path(project_root), config, session_id, scope, now
        )
    except Exception:
        current = _aware_dt(now) or datetime.now(timezone.utc)
        return StatusSnapshot(
            generated_at=_iso(current),
            scope="all" if scope == "all" else "current",
            session_id=session_id if isinstance(session_id, str) else None,
            sources=tuple((source, "unavailable") for source in SOURCES),
            gaps=tuple(
                SourceGap(source, "status collection failed", "unavailable")
                for source in SOURCES
            ),
        )


