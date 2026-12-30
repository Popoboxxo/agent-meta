"""Read-only probe merge for status snapshots (issue #1720, IC-9/IC-10).

Pure functions over pre-delivered probe answer texts and an existing artifact
snapshot. Imports ``status_view`` one-way; never raises for user data, never
writes, never touches network, process execution or messaging tools and
contains no provider names.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from . import status_view as _view
from .status_view import SourceGap

_TEXT_FIELDS = ("agent", "role", "task_ref", "task", "blocked_reason", "result")


def _probe_api():
    from . import status_probe as probe

    return probe


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


class _GapCollector:
    __slots__ = ("items", "seq")

    def __init__(self) -> None:
        self.items: List[Tuple[Tuple[str, str], int, SourceGap]] = []
        self.seq = 0

    def add(self, agent: object, task_ref: object, gap: SourceGap) -> None:
        key = (
            agent if isinstance(agent, str) else "",
            task_ref if isinstance(task_ref, str) else "",
        )
        self.items.append((key, self.seq, gap))
        self.seq += 1

    def sorted_gaps(self) -> List[SourceGap]:
        ordered = sorted(self.items, key=lambda item: (item[0], item[1]))
        return [gap for _key, _seq, gap in ordered]


def _empty_row() -> dict:
    return {
        "agent": "",
        "role": "",
        "task": "",
        "task_ref": "",
        "status": "",
        "liveness": "unknown",
        "blocked_reason": "",
        "started_at": None,
        "last_activity": None,
        "result": "",
        "source": "",
        "progress": None,
        "probed": False,
        "probe_status": False,
        "probe_activity": False,
        "terminal_signaled": False,
    }


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _safe_label(sp, value: object) -> str:
    text = _text(value)
    if not text.strip():
        return "unknown"
    redacted = _view._redact(text, 160)
    safe, gaps = sp.sanitize_probe_text(redacted, "label")
    if gaps or not safe:
        return "<redacted>"
    return safe


def _artifact_row(row: object) -> dict:
    data = _empty_row()
    for field in (
        "agent",
        "role",
        "task",
        "task_ref",
        "status",
        "liveness",
        "blocked_reason",
        "result",
        "source",
    ):
        data[field] = _text(getattr(row, field, ""))
    data["started_at"] = _text(getattr(row, "started_at", "")) or None
    data["last_activity"] = _text(getattr(row, "last_activity", "")) or None
    return data


def _infer_terminal(
    row: dict,
    threshold: int,
    dead_after: int,
    now_dt: datetime,
    liveness_enabled: bool,
) -> bool:
    try:
        if row.get("liveness") != "dead":
            return False
        last_dt = _view._parse_time(row.get("last_activity"))
        computed = _view.classify_liveness(
            row.get("status") or None,
            last_dt,
            now=now_dt,
            threshold_minutes=threshold,
            dead_after_minutes=dead_after,
            terminal_signaled=False,
            liveness_enabled=liveness_enabled,
        )
        return computed != "dead"
    except Exception:
        return False


def _sanitize_fields(sp, record: dict):
    clean = {}
    pending: List[SourceGap] = []
    for field in _TEXT_FIELDS:
        raw = record.get(field, "")
        if not isinstance(raw, str):
            raw = ""
        value, field_gaps = sp.sanitize_probe_text(raw, field)
        clean[field] = value
        pending.extend(field_gaps)
    return clean, pending


def _find_row(rows: List[dict], new_rows: List[dict], task_ref: str, agent: str):
    candidates = rows + new_rows
    if task_ref:
        for candidate in candidates:
            if candidate.get("task_ref") == task_ref:
                return candidate
        if agent:
            matches = [
                c
                for c in candidates
                if c.get("agent") == agent and not c.get("task_ref")
            ]
            if len(matches) == 1:
                return matches[0]
        return None
    if agent:
        matches = [c for c in candidates if c.get("agent") == agent]
        if len(matches) == 1:
            return matches[0]
    return None


def _same_instant(left: str, right: str) -> bool:
    left_dt = _view._parse_time(left)
    right_dt = _view._parse_time(right)
    if left_dt is not None and right_dt is not None:
        return left_dt == right_dt
    return left == right


def _apply_text_fields(
    row: dict,
    clean: dict,
    old_source: str,
    label: str,
    gap_agent: str,
    gap_task: str,
    gaps: _GapCollector,
    source_name: str,
) -> bool:
    had_value = False
    for field in ("agent", "role", "task_ref", "task", "blocked_reason", "result"):
        value = clean.get(field, "")
        if not _nonempty(value):
            continue
        if field == "blocked_reason" and not value.strip():
            continue
        had_value = True
        old = row.get(field, "")
        if old and old != value:
            gaps.add(
                gap_agent,
                gap_task,
                SourceGap(
                    source_name,
                    "{} differs from {} ({}); probe value kept".format(
                        field, old_source, label
                    ),
                    "deviation",
                ),
            )
        row[field] = value
    return had_value


def _finalize_gaps(
    snapshot,
    rows: List[dict],
    gaps: _GapCollector,
    source_name: str,
) -> Tuple[SourceGap, ...]:
    final = list(getattr(snapshot, "gaps", ()) or ())
    final.extend(gaps.sorted_gaps())
    return tuple(final)


def _to_probe_row(sp, row: dict):
    progress = row.get("progress")
    if not (
        isinstance(progress, tuple)
        and len(progress) == 2
        and all(isinstance(item, int) for item in progress)
    ):
        progress = None
    return sp.ProbeStatusRow(
        agent=_text(row.get("agent")),
        role=_text(row.get("role")),
        task=_text(row.get("task")),
        task_ref=_text(row.get("task_ref")),
        status=_text(row.get("status")),
        liveness=_text(row.get("liveness")) or "unknown",
        blocked_reason=_text(row.get("blocked_reason")),
        started_at=row.get("started_at"),
        last_activity=row.get("last_activity"),
        result=_text(row.get("result")),
        source=_text(row.get("source")),
        progress=progress,
    )


def _merge_impl(
    snapshot,
    response_texts,
    project_root,
    config,
    probe_state,
    now,
):
    sp = _probe_api()
    source_name = sp.PROBE_SOURCE
    records, parse_gaps = sp.parse_probe_response_texts(response_texts)
    parse_gaps = tuple(parse_gaps or ())

    now_dt = _view._aware_dt(now) or datetime.now(timezone.utc)
    cfg = _view.resolve_agent_status_config(config)
    try:
        threshold, dead_after = _view.resolve_liveness_thresholds(
            getattr(snapshot, "plan_ref", "") or "",
            project_root=project_root,
            config=config,
        )
    except Exception:
        threshold, dead_after = 10, 15

    terminal_evidence = {
        (_text(item[0]), _text(item[1]))
        for item in (getattr(snapshot, "_terminal_evidence", ()) or ())
        if isinstance(item, tuple) and len(item) == 2
    }
    existing_rows: List[dict] = []
    for raw_row in list(getattr(snapshot, "rows", ()) or ()):
        row = _artifact_row(raw_row)
        key = (row.get("task_ref", ""), row.get("agent", ""))
        row["terminal_signaled"] = key in terminal_evidence or _infer_terminal(
            row, threshold, dead_after, now_dt, cfg.liveness_enabled
        )
        existing_rows.append(row)
    new_rows: List[dict] = []

    gaps = _GapCollector()
    for gap in parse_gaps:
        gaps.add("", "", gap)

    merged_any = False
    for record in records:
        if not isinstance(record, dict):
            continue
        if "error" in record:
            error_kind = record.get("error")
            if error_kind not in sp.PROBE_ERROR_KINDS:
                error_kind = "invalid"
            safe_agent, agent_gaps = sp.sanitize_probe_text(
                record.get("agent", ""), "agent"
            )
            for gap in agent_gaps:
                gaps.add(safe_agent, "", gap)
            who = safe_agent if _nonempty(safe_agent) else "unknown"
            gaps.add(
                safe_agent,
                "",
                SourceGap(
                    source_name,
                    "probe {} for {}".format(error_kind, who),
                    error_kind,
                ),
            )
            continue

        clean, pending_gaps = _sanitize_fields(sp, record)
        gap_agent = clean.get("agent", "") or _text(record.get("agent"))
        gap_task = clean.get("task_ref", "") or _text(record.get("task_ref"))
        for gap in pending_gaps:
            gaps.add(clean.get("agent", ""), clean.get("task_ref", ""), gap)

        agent_val = clean.get("agent", "") if _nonempty(clean.get("agent")) else ""
        task_ref_val = (
            clean.get("task_ref", "") if _nonempty(clean.get("task_ref")) else ""
        )
        match = _find_row(existing_rows, new_rows, task_ref_val, agent_val)
        if match is not None and match.get("probed"):
            gaps.add(
                gap_agent,
                gap_task,
                SourceGap(
                    source_name, "duplicate probe response ignored", "deviation"
                ),
            )
            continue
        if match is None:
            row = _empty_row()
            new_rows.append(row)
            is_new = True
        else:
            row = match
            is_new = False
        row["probed"] = True
        merged_any = True

        old_source = row.get("source") or "artifact"
        label = _safe_label(
            sp,
            row.get("task_ref")
            or clean.get("task_ref")
            or row.get("agent")
            or clean.get("agent")
            or "unknown",
        )
        had_value = _apply_text_fields(
            row,
            clean,
            old_source,
            label,
            gap_agent,
            gap_task,
            gaps,
            source_name,
        )

        status_raw = record.get("status", "")
        unknown_status = status_raw == "unknown"
        if unknown_status:
            pass
        elif isinstance(status_raw, str) and status_raw and status_raw != "unknown":
            had_value = True
            old_status = row.get("status", "")
            if old_status and old_status != status_raw:
                gaps.add(
                    gap_agent,
                    gap_task,
                    SourceGap(
                        source_name,
                        "status differs from {} ({}); probe value kept".format(
                            old_source, label
                        ),
                        "deviation",
                    ),
                )
            row["status"] = status_raw
            row["probe_status"] = True

        raw_progress = record.get("progress")
        if isinstance(raw_progress, dict):
            done = raw_progress.get("done")
            total = raw_progress.get("total")
            if isinstance(done, int) and isinstance(total, int):
                had_value = True
                progress = (done, total)
                old_progress = row.get("progress")
                if old_progress is not None and old_progress != progress:
                    gaps.add(
                        gap_agent,
                        gap_task,
                        SourceGap(
                            source_name,
                            "progress differs from {} ({}); probe value kept".format(
                                old_source, label
                            ),
                            "deviation",
                        ),
                    )
                row["progress"] = progress

        last_activity = record.get("last_activity")
        if isinstance(last_activity, str) and last_activity.strip():
            had_value = True
            old_activity = row.get("last_activity")
            if old_activity and not _same_instant(old_activity, last_activity):
                gaps.add(
                    gap_agent,
                    gap_task,
                    SourceGap(
                        source_name,
                        "last_activity differs from {} ({}); probe value kept".format(
                            old_source, label
                        ),
                        "deviation",
                    ),
                )
            row["last_activity"] = last_activity
            row["probe_activity"] = True

        if unknown_status and not row.get("status"):
            ulabel = _safe_label(
                sp,
                row.get("task_ref")
                or clean.get("task_ref")
                or row.get("agent")
                or clean.get("agent")
                or "unknown",
            )
            gaps.add(
                row.get("agent", ""),
                row.get("task_ref", ""),
                SourceGap(
                    source_name,
                    "probe returned unknown status for {}".format(ulabel),
                    "missing",
                ),
            )
        if had_value or is_new:
            row["source"] = "probe"

    for row in list(existing_rows) + list(new_rows):
        if not row.get("probed"):
            continue
        if row.get("status") == "blocked" and not row.get("blocked_reason", "").strip():
            row["blocked_reason"] = ""
            blabel = _safe_label(
                sp, row.get("task_ref") or row.get("agent") or "unknown"
            )
            gaps.add(
                row.get("agent", ""),
                row.get("task_ref", ""),
                SourceGap(
                    source_name,
                    "blocked without reason: {}".format(blabel),
                    "missing",
                ),
            )

    for row in list(existing_rows) + list(new_rows):
        if not row.get("probed"):
            continue
        if not (row.get("probe_status") or row.get("probe_activity")):
            continue
        last_dt = _view._parse_time(row.get("last_activity"))
        row["liveness"] = _view.classify_liveness(
            row.get("status") or None,
            last_dt,
            now=now_dt,
            threshold_minutes=threshold,
            dead_after_minutes=dead_after,
            terminal_signaled=bool(row.get("terminal_signaled")),
            liveness_enabled=cfg.liveness_enabled,
        )

    ordered = existing_rows + sorted(
        new_rows, key=lambda item: (item.get("agent", ""), item.get("task_ref", ""))
    )

    probe_gap_exists = any(
        gap.source == source_name for _key, _seq, gap in gaps.items
    )
    if not probe_gap_exists:
        probe_gap_exists = any(
            gap.source == source_name
            for gap in (getattr(snapshot, "gaps", ()) or ())
        )

    if probe_state == "unavailable":
        if not probe_gap_exists:
            gaps.add(
                "",
                "",
                SourceGap(
                    source_name,
                    "live probe unavailable: no probe tool declared; "
                    "artefact-only view",
                    "unavailable",
                ),
            )
        state = "unavailable"
    elif probe_state == "empty":
        if not records and not parse_gaps:
            state = "empty"
        else:
            state = "ok" if merged_any else "unavailable"
    else:
        if not records and not parse_gaps:
            gaps.add(
                "",
                "",
                SourceGap(
                    source_name, "no probe response records", "unavailable"
                ),
            )
        state = "ok" if merged_any else "unavailable"

    final_gaps = _finalize_gaps(snapshot, ordered, gaps, source_name)
    sources = list(getattr(snapshot, "sources", ()) or ())
    sources.append((source_name, state))

    now_iso = now_dt.astimezone(timezone.utc).isoformat()
    generated_at = _text(getattr(snapshot, "generated_at", "")) or now_iso
    return sp.MergedStatusSnapshot(
        generated_at=generated_at,
        scope=_text(getattr(snapshot, "scope", "")) or "current",
        session_id=getattr(snapshot, "session_id", None),
        plan_ref=_text(getattr(snapshot, "plan_ref", "")),
        next_task=_text(getattr(snapshot, "next_task", "")),
        tasks_done=int(getattr(snapshot, "tasks_done", 0) or 0),
        tasks_total=int(getattr(snapshot, "tasks_total", 0) or 0),
        steps_done=int(getattr(snapshot, "steps_done", 0) or 0),
        steps_total=int(getattr(snapshot, "steps_total", 0) or 0),
        rows=tuple(_to_probe_row(sp, row) for row in ordered),
        sources=tuple(sources),
        gaps=final_gaps,
    )


def _fallback_merge(snapshot, probe_state, now):
    sp = _probe_api()
    now_dt = _view._aware_dt(now) or datetime.now(timezone.utc)
    rows = ()
    try:
        rows = tuple(_to_probe_row(sp, _artifact_row(row)) for row in (getattr(snapshot, "rows", ()) or ()))
    except Exception:
        rows = ()
    gaps = list(getattr(snapshot, "gaps", ()) or ())
    gaps.append(
        SourceGap(
            sp.PROBE_SOURCE, "probe merge failed", "unavailable"
        )
    )
    sources = list(getattr(snapshot, "sources", ()) or ())
    sources.append((sp.PROBE_SOURCE, "unavailable"))
    try:
        return sp.MergedStatusSnapshot(
            generated_at=_text(getattr(snapshot, "generated_at", ""))
            or now_dt.astimezone(timezone.utc).isoformat(),
            scope=_text(getattr(snapshot, "scope", "")) or "current",
            session_id=getattr(snapshot, "session_id", None),
            plan_ref=_text(getattr(snapshot, "plan_ref", "")),
            next_task=_text(getattr(snapshot, "next_task", "")),
            tasks_done=int(getattr(snapshot, "tasks_done", 0) or 0),
            tasks_total=int(getattr(snapshot, "tasks_total", 0) or 0),
            steps_done=int(getattr(snapshot, "steps_done", 0) or 0),
            steps_total=int(getattr(snapshot, "steps_total", 0) or 0),
            rows=rows,
            sources=tuple(sources),
            gaps=tuple(gaps),
        )
    except Exception:
        return sp.MergedStatusSnapshot(generated_at=now_dt.isoformat())


def merge_probe_results(
    snapshot,
    response_texts: Sequence[str],
    *,
    project_root: Path,
    config: Optional[dict] = None,
    probe_state: Optional[str] = None,
    now: Optional[datetime] = None,
):
    """Merge pre-delivered probe answers into *snapshot* (IC-9/IC-10, F7)."""
    try:
        return _merge_impl(
            snapshot, response_texts, project_root, config, probe_state, now
        )
    except Exception:
        return _fallback_merge(snapshot, probe_state, now)



