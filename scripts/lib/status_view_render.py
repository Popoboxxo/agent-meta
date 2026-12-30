"""Read-only status snapshot renderers (issue #1720).

Renders :class:`StatusSnapshot` as table, list, compact or JSON with the
documented detail levels (IC-2). Pure and fail-soft, ANSI-free.
"""
from __future__ import annotations

import json
import re
from typing import List

from .status_view_types import DETAILS, FORMATS, AgentStatusRow, StatusSnapshot

_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(value: object) -> str:
    if value is None:
        return ""
    text = _ANSI_RE.sub("", str(value))
    text = _CONTROL_RE.sub("", text)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.strip()


def _display(value: object, empty: str = "—") -> str:
    text = _clean(value)
    return text if text else empty


def _table_cell(value: object) -> str:
    return _display(value).replace("|", "\\|")


def _header_lines(snapshot: StatusSnapshot) -> List[str]:
    session = _clean(snapshot.session_id) if snapshot.session_id else "none"
    scope = _clean(snapshot.scope) or "current"
    return [
        "## Agent Status",
        "- Scope: {}".format(scope),
        "- Session: {}".format(session),
        "- generated_at: {}".format(_display(snapshot.generated_at)),
        "- Plan ref: {}".format(_display(snapshot.plan_ref, "none")),
        "- Next task: {}".format(_display(snapshot.next_task, "none")),
        "- Tasks: {}/{}".format(snapshot.tasks_done, snapshot.tasks_total),
        "- Steps: {}/{}".format(snapshot.steps_done, snapshot.steps_total),
    ]


def _compact_header_lines(snapshot: StatusSnapshot) -> List[str]:
    session = _clean(snapshot.session_id) if snapshot.session_id else "none"
    scope = _clean(snapshot.scope) or "current"
    return [
        "Scope: {} | Session: {} | generated_at: {}".format(
            scope, session, _display(snapshot.generated_at)
        ),
        "Plan ref: {} | Next task: {} | Tasks: {}/{} | Steps: {}/{}".format(
            _display(snapshot.plan_ref, "none"),
            _display(snapshot.next_task, "none"),
            snapshot.tasks_done,
            snapshot.tasks_total,
            snapshot.steps_done,
            snapshot.steps_total,
        ),
    ]


def _result_cell(row: AgentStatusRow) -> str:
    if row.blocked_reason:
        return row.blocked_reason
    return row.result


def _full_detail_line(row: AgentStatusRow) -> str:
    return (
        "role={} | task_ref={} | started_at={} | source={} | "
        "blocked_reason={}"
    ).format(
        _clean(row.role),
        _display(row.task_ref, ""),
        _display(row.started_at, ""),
        _display(row.source, ""),
        _clean(row.blocked_reason),
    )


def _render_table(
    snapshot: StatusSnapshot, detail: str
) -> List[str]:
    lines = _header_lines(snapshot)
    lines.extend(
        [
            "",
            "| Agent | Task | Status | Liveness | Last activity | Result |",
            "|-------|------|--------|----------|---------------|--------|",
        ]
    )
    full_details: List[str] = []
    for row in snapshot.rows:
        result = "—" if detail == "summary" else _display(_result_cell(row))
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                _table_cell(row.agent),
                _table_cell(row.task),
                _table_cell(row.status),
                _table_cell(row.liveness),
                _table_cell(row.last_activity),
                _table_cell(result),
            )
        )
        if detail == "full":
            full_details.append(
                "- {}: {}".format(
                    _display(row.agent), _full_detail_line(row)
                )
            )
    if full_details:
        lines.extend(["", "### Row details"])
        lines.extend(full_details)
    return lines


def _render_list(snapshot: StatusSnapshot, detail: str) -> List[str]:
    lines = _header_lines(snapshot)
    if snapshot.rows:
        lines.append("")
    for row in snapshot.rows:
        parts = [
            "Agent: {}".format(_display(row.agent)),
            "Task: {}".format(_display(row.task)),
            "Status: {}".format(_display(row.status)),
            "Liveness: {}".format(_display(row.liveness)),
            "Last activity: {}".format(_display(row.last_activity)),
        ]
        if detail != "summary":
            parts.append("Result: {}".format(_display(_result_cell(row))))
        lines.append("- " + " | ".join(parts))
        if detail == "full":
            lines.append("  - " + _full_detail_line(row))
    return lines


def _render_compact(snapshot: StatusSnapshot, detail: str) -> List[str]:
    lines = _compact_header_lines(snapshot)
    for row in snapshot.rows:
        agent = _display(row.agent)
        status = _display(row.status)
        liveness = _display(row.liveness)
        task = _display(row.task)
        activity = _display(row.last_activity)
        line = "{} [{}|{}] {} ({})".format(
            agent, status, liveness, task, activity
        )
        if detail != "summary" and row.blocked_reason:
            line += " [blocked: {}]".format(_clean(row.blocked_reason))
        lines.append(line)
        if detail == "full":
            lines.append("  " + _full_detail_line(row))
    return lines


def _render_sources(snapshot: StatusSnapshot, compact: bool) -> List[str]:
    entries = [
        "{}={}".format(_clean(source), _clean(state))
        for source, state in snapshot.sources
    ]
    if compact:
        return ["Sources: " + (", ".join(entries) if entries else "none")]
    lines = ["## Sources"]
    if entries:
        lines.extend(
            "- {}: {}".format(_clean(source), _clean(state))
            for source, state in snapshot.sources
        )
    else:
        lines.append("none")
    return lines


def _render_gaps(snapshot: StatusSnapshot, detail: str, compact: bool) -> List[str]:
    if detail == "summary":
        text = "Gaps: {}".format(len(snapshot.gaps))
        if compact:
            return [text]
        return ["## Gaps", "- count: {}".format(len(snapshot.gaps))]
    if not snapshot.gaps:
        if compact:
            return ["Gaps: none"]
        return ["## Gaps", "none"]
    entries = [
        "[{}] {}: {}".format(
            _clean(gap.kind), _clean(gap.source), _clean(gap.message)
        )
        for gap in snapshot.gaps
    ]
    if compact:
        return ["Gaps: " + "; ".join(entries)]
    return ["## Gaps"] + ["- " + entry for entry in entries]


def render_status(
    snapshot: StatusSnapshot,
    *,
    format: str = "table",
    detail: str = "normal",
) -> str:
    """Render a status snapshot; pure, fail-soft and ANSI-free (IC-2)."""
    try:
        fmt = format if format in FORMATS else "table"
        lvl = detail if detail in DETAILS else "normal"
        if fmt == "json":
            return json.dumps(snapshot.to_dict(), ensure_ascii=False)
        if fmt == "compact":
            lines = _render_compact(snapshot, lvl)
            lines.extend(_render_sources(snapshot, compact=True))
            lines.extend(_render_gaps(snapshot, lvl, compact=True))
            return "\n".join(lines)
        if fmt == "list":
            lines = _render_list(snapshot, lvl)
            lines.append("")
            lines.extend(_render_sources(snapshot, compact=False))
            lines.extend(_render_gaps(snapshot, lvl, compact=False))
            return "\n".join(lines)
        lines = _render_table(snapshot, lvl)
        lines.append("")
        lines.extend(_render_sources(snapshot, compact=False))
        lines.extend(_render_gaps(snapshot, lvl, compact=False))
        return "\n".join(lines)
    except Exception:
        # Fail-soft contract (IC-2): never raise from a renderer call; an
        # unexpected snapshot shape degrades to an empty string.
        return ""
