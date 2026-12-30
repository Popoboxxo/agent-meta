"""Read-only artefact status view (issue #1720).

Public facade for the artifact-only status view. Aggregates the checkpoint,
progress, plan-ledger, handoff/recovery and viz artifacts into a
:class:`StatusSnapshot` and renders it. Strictly artefact based and read-only:
no provider names, no probe symbols, no writes.

The implementation is split into cohesive internal modules:
``status_view_types``, ``status_view_sources``, ``status_view_events``,
``status_view_collect`` and ``status_view_render``. This module re-exports the
complete IC-1/IC-2 public API.
"""
from __future__ import annotations

from .checkpoint import CheckpointStore  # noqa: F401  (test/API compatibility)
from .status_view_collect import (
    _PRECEDENCE,
    _RowAccumulator,
    _collect_status_impl,
    _iso,
    _merge_record,
    collect_status,
)
from .status_view_events import (
    _candidate_key,
    _collect_handoff,
    _collect_viz,
    _discover_candidates,
)
from .status_view_render import (
    _clean,
    _compact_header_lines,
    _display,
    _full_detail_line,
    _header_lines,
    _render_compact,
    _render_gaps,
    _render_list,
    _render_sources,
    _render_table,
    _result_cell,
    _table_cell,
    render_status,
)
from .status_view_sources import (
    _PATH_TOKEN_RE,
    _TASK_NUM_RE,
    _add_gap,
    _collect_checkpoints,
    _collect_ledger,
    _collect_progress,
    _exc_gap,
    _first_non_blank,
    _map_status,
    _newest_event_ts,
    _parse_time,
    _plan_id_from_ref,
    _redact,
    _result,
    _safe_message,
    _task_number,
)
from .status_view_types import (
    CADENCES,
    CONFIG_FORMATS,
    DETAILS,
    FORMATS,
    GAP_KINDS,
    LIVENESS_STATES,
    SOURCES,
    AgentStatusConfig,
    AgentStatusRow,
    SourceGap,
    StatusSnapshot,
    _MIN_DT,
    _aware_dt,
    classify_liveness,
    normalize_agent_status,
    resolve_agent_status_config,
    resolve_liveness_thresholds,
)

__all__ = [
    "FORMATS",
    "CONFIG_FORMATS",
    "DETAILS",
    "CADENCES",
    "LIVENESS_STATES",
    "SOURCES",
    "GAP_KINDS",
    "SourceGap",
    "AgentStatusRow",
    "StatusSnapshot",
    "AgentStatusConfig",
    "resolve_agent_status_config",
    "normalize_agent_status",
    "classify_liveness",
    "resolve_liveness_thresholds",
    "collect_status",
    "render_status",
]
