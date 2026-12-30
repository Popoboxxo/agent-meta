"""Read-only merged status renderer (issue #1720, IC-9/IC-10, F4).

Renders a ``MergedStatusSnapshot`` as table, list, compact or JSON. Pure and
fail-soft, ANSI-free; imports ``status_view`` one-way and contains no provider
names, writes, network or process execution.
"""
from __future__ import annotations

import json
from typing import List

from . import status_view as _view


def _full_detail_line(row) -> str:
    line = (
        "role={} | task_ref={} | started_at={} | source={} | "
        "blocked_reason={}"
    ).format(
        _view._clean(getattr(row, "role", "")),
        _view._display(getattr(row, "task_ref", ""), ""),
        _view._display(getattr(row, "started_at", ""), ""),
        _view._display(getattr(row, "source", ""), ""),
        _view._clean(getattr(row, "blocked_reason", "")),
    )
    progress = getattr(row, "progress", None)
    if isinstance(progress, tuple) and len(progress) == 2:
        line += " | progress={}/{}".format(progress[0], progress[1])
    return line


def _render_table(merged, detail: str) -> List[str]:
    lines = _view._header_lines(merged)
    lines.extend(
        [
            "",
            "| Agent | Task | Status | Liveness | Last activity | Result |",
            "|-------|------|--------|----------|---------------|--------|",
        ]
    )
    full_details: List[str] = []
    for row in merged.rows:
        result = (
            "—" if detail == "summary" else _view._display(_view._result_cell(row))
        )
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                _view._table_cell(row.agent),
                _view._table_cell(row.task),
                _view._table_cell(row.status),
                _view._table_cell(row.liveness),
                _view._table_cell(row.last_activity),
                _view._table_cell(result),
            )
        )
        if detail == "full":
            full_details.append(
                "- {}: {}".format(_view._display(row.agent), _full_detail_line(row))
            )
    if full_details:
        lines.extend(["", "### Row details"])
        lines.extend(full_details)
    return lines


def _render_list(merged, detail: str) -> List[str]:
    lines = _view._header_lines(merged)
    if merged.rows:
        lines.append("")
    for row in merged.rows:
        parts = [
            "Agent: {}".format(_view._display(row.agent)),
            "Task: {}".format(_view._display(row.task)),
            "Status: {}".format(_view._display(row.status)),
            "Liveness: {}".format(_view._display(row.liveness)),
            "Last activity: {}".format(_view._display(row.last_activity)),
        ]
        if detail != "summary":
            parts.append(
                "Result: {}".format(_view._display(_view._result_cell(row)))
            )
        lines.append("- " + " | ".join(parts))
        if detail == "full":
            lines.append("  - " + _full_detail_line(row))
    return lines


def _render_compact(merged, detail: str) -> List[str]:
    lines = _view._compact_header_lines(merged)
    for row in merged.rows:
        line = "{} [{}|{}] {} ({})".format(
            _view._display(row.agent),
            _view._display(row.status),
            _view._display(row.liveness),
            _view._display(row.task),
            _view._display(row.last_activity),
        )
        if detail != "summary" and row.blocked_reason:
            line += " [blocked: {}]".format(_view._clean(row.blocked_reason))
        lines.append(line)
        if detail == "full":
            lines.append("  " + _full_detail_line(row))
    return lines


def render_merged_status(
    merged,
    *,
    format: str = "table",
    detail: str = "normal",
) -> str:
    """Render *merged* in table/list/compact/json (IC-9 output, F4)."""
    try:
        fmt = format if format in _view.FORMATS else "table"
        lvl = detail if detail in _view.DETAILS else "normal"
        if fmt == "json":
            return json.dumps(merged.to_dict(), ensure_ascii=False)
        if fmt == "compact":
            lines = _render_compact(merged, lvl)
            lines.extend(_view._render_sources(merged, compact=True))
            lines.extend(_view._render_gaps(merged, lvl, compact=True))
            return "\n".join(lines)
        if fmt == "list":
            lines = _render_list(merged, lvl)
            lines.append("")
            lines.extend(_view._render_sources(merged, compact=False))
            lines.extend(_view._render_gaps(merged, lvl, compact=False))
            return "\n".join(lines)
        lines = _render_table(merged, lvl)
        lines.append("")
        lines.extend(_view._render_sources(merged, compact=False))
        lines.extend(_view._render_gaps(merged, lvl, compact=False))
        return "\n".join(lines)
    except Exception:
        return ""
