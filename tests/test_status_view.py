"""Issue #1720: artifact-only agent status view core (IC-1/IC-2)."""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import re
import sys
from dataclasses import FrozenInstanceError, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import config as config_module  # noqa: E402
from lib import status_view  # noqa: E402
from lib.status_view import (  # noqa: E402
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
    classify_liveness,
    collect_status,
    normalize_agent_status,
    render_status,
    resolve_agent_status_config,
    resolve_liveness_thresholds,
)

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)


def _config(config: object = None) -> AgentStatusConfig:
    return resolve_agent_status_config(config)


# --- constants / dataclasses (IC-1) -------------------------------------------


def test_constants_exact_and_artifact_only():
    assert FORMATS == ("table", "list", "compact", "json")
    assert CONFIG_FORMATS == ("table", "list", "compact")
    assert DETAILS == ("summary", "normal", "full")
    assert CADENCES == ("on_demand", "event", "interval")
    assert LIVENESS_STATES == (
        "alive",
        "suspect_stalled",
        "dead",
        "unknown",
        "not_applicable",
    )
    assert SOURCES == ("checkpoint", "progress", "ledger", "handoff", "viz")
    assert len(SOURCES) == 5
    assert GAP_KINDS == ("missing", "unavailable", "deviation")
    assert not hasattr(status_view, "MergedStatusSnapshot")
    assert not hasattr(status_view, "merge_probe_results")
    for name in dir(status_view):
        assert not name.startswith("PROBE_"), name
    for module_name, source in _status_view_sources():
        assert "status_probe" not in source, module_name
        assert "PROBE_" not in source, module_name


def test_dataclasses_frozen_and_field_allowlists():
    gap = SourceGap(source="checkpoint", message="missing cp")
    assert gap.kind == "missing"
    assert gap.to_dict() == {
        "source": "checkpoint",
        "message": "missing cp",
        "kind": "missing",
    }
    with pytest.raises(FrozenInstanceError):
        gap.source = "x"  # type: ignore[misc]

    row = AgentStatusRow(agent="developer", task="Do it", status="running")
    assert row.role == ""
    assert row.liveness == "unknown"
    assert row.source == ""
    assert [f.name for f in fields(AgentStatusRow)] == [
        "agent",
        "role",
        "task",
        "task_ref",
        "status",
        "liveness",
        "blocked_reason",
        "started_at",
        "last_activity",
        "result",
        "source",
    ]
    assert "progress" not in row.to_dict()
    assert row.to_dict() == {
        "agent": "developer",
        "role": "",
        "task": "Do it",
        "task_ref": "",
        "status": "running",
        "liveness": "unknown",
        "blocked_reason": "",
        "started_at": None,
        "last_activity": None,
        "result": "",
        "source": "",
    }
    with pytest.raises(FrozenInstanceError):
        row.agent = "x"  # type: ignore[misc]

    snap = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        session_id=None,
        plan_ref="docs/plans/p.md",
        next_task="task-4",
        tasks_done=3,
        tasks_total=5,
        steps_done=7,
        steps_total=10,
        rows=(row,),
        sources=(("checkpoint", "ok"), ("progress", "empty")),
        gaps=(gap,),
    )
    data = snap.to_dict()
    assert set(data) == {
        "generated_at",
        "scope",
        "session_id",
        "plan_ref",
        "next_task",
        "tasks",
        "steps",
        "rows",
        "sources",
        "gaps",
    }
    assert data["tasks"] == {"done": 3, "total": 5}
    assert data["steps"] == {"done": 7, "total": 10}
    assert data["sources"] == {"checkpoint": "ok", "progress": "empty"}
    assert data["rows"] == [row.to_dict()]
    assert data["gaps"] == [gap.to_dict()]
    for flat in ("tasks_done", "tasks_total", "steps_done", "steps_total", "rows_count"):
        assert flat not in data


# --- resolve_agent_status_config (IC-2, AC-12) --------------------------------


def test_config_defaults_without_block_or_none():
    expected = AgentStatusConfig(
        enabled=True,
        cadence="on_demand",
        interval_seconds=60,
        format="table",
        detail="normal",
        liveness_enabled=True,
        stall_after_minutes=None,
        findings=(),
    )
    assert resolve_agent_status_config() == expected
    assert resolve_agent_status_config(None) == expected
    assert resolve_agent_status_config({}) == expected
    assert resolve_agent_status_config({"other": 1}) == expected


def test_config_valid_values_no_findings():
    cfg = resolve_agent_status_config(
        {
            "agent_status": {
                "enabled": False,
                "cadence": "interval",
                "interval_seconds": 0,
                "format": "compact",
                "detail": "full",
                "liveness": {"enabled": False, "stall_after_minutes": 25},
            }
        }
    )
    assert cfg == AgentStatusConfig(
        enabled=False,
        cadence="interval",
        interval_seconds=0,
        format="compact",
        detail="full",
        liveness_enabled=False,
        stall_after_minutes=25,
        findings=(),
    )


def test_config_non_mapping_block_adds_exactly_one_finding():
    cfg = resolve_agent_status_config({"agent_status": ["bad"]})
    assert cfg.enabled is True
    assert cfg.cadence == "on_demand"
    assert len(cfg.findings) == 1
    assert cfg.findings[0].startswith("agent_status:")


@pytest.mark.parametrize(
    "block, key, default_text",
    [
        ({"enabled": "yes"}, "enabled", "true"),
        ({"cadence": "hourly"}, "cadence", "on_demand"),
        ({"interval_seconds": -1}, "interval_seconds", "60"),
        ({"interval_seconds": True}, "interval_seconds", "60"),
        ({"format": "json"}, "format", "table"),
        ({"detail": "verbose"}, "detail", "normal"),
        ({"liveness": {"enabled": 1}}, "liveness.enabled", "true"),
        ({"liveness": {"stall_after_minutes": 0}}, "liveness.stall_after_minutes", "null"),
        ({"liveness": {"stall_after_minutes": False}}, "liveness.stall_after_minutes", "null"),
    ],
)
def test_config_invalid_values_fall_back_with_finding(block, key, default_text):
    cfg = resolve_agent_status_config({"agent_status": block})
    assert len(cfg.findings) == 1
    finding = cfg.findings[0]
    assert finding.startswith(f"agent_status.{key}: ")
    assert "; using " in finding
    assert finding.endswith(f"; using {default_text}")


def test_config_non_mapping_liveness_adds_one_finding():
    cfg = resolve_agent_status_config({"agent_status": {"liveness": "no"}})
    assert len(cfg.findings) == 1
    assert cfg.findings[0].startswith("agent_status.liveness:")
    assert cfg.liveness_enabled is True
    assert cfg.stall_after_minutes is None


def test_config_never_raises():
    for raw in (123, "x", [], {"agent_status": None}, {"agent_status": {"liveness": []}}):
        cfg = resolve_agent_status_config(raw)
        assert isinstance(cfg, AgentStatusConfig)


# --- normalize_agent_status (AC-6) --------------------------------------------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("pending", "pending"),
        ("running", "running"),
        ("blocked", "blocked"),
        ("done", "done"),
        ("failed", "failed"),
        ("in_progress", "running"),
        ("completed", "done"),
        ("timeout", "failed"),
        (" IN-PROGRESS ", "running"),
        ("Completed", "done"),
        ("running-", None),
        ("stalled", None),
        ("dead", None),
        ("unknown", None),
        ("", None),
        ("   ", None),
        (None, None),
        (123, None),
        (True, None),
    ],
)
def test_normalize_agent_status(raw, expected):
    assert normalize_agent_status(raw) == expected


# --- classify_liveness (IC-2, AC-7) -------------------------------------------


@pytest.mark.parametrize("status", ["pending", "blocked", "done", "failed", "completed"])
def test_liveness_terminal_statuses_not_applicable(status):
    assert classify_liveness(
        status, NOW, now=NOW, threshold_minutes=10, dead_after_minutes=15
    ) == "not_applicable"


def test_liveness_disabled_not_applicable():
    assert classify_liveness(
        "running", NOW, now=NOW, threshold_minutes=10, liveness_enabled=False
    ) == "not_applicable"


@pytest.mark.parametrize("status", [None, "", "unknown", "stalled", 123])
def test_liveness_empty_or_unknown_status_unknown(status):
    assert classify_liveness(
        status, NOW, now=NOW, threshold_minutes=10, dead_after_minutes=15
    ) == "unknown"


def test_liveness_running_priority_order():
    assert classify_liveness(
        "running",
        NOW - timedelta(minutes=1),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=15,
        terminal_signaled=True,
    ) == "dead"
    assert classify_liveness(
        "running", None, now=NOW, threshold_minutes=10, dead_after_minutes=15
    ) == "unknown"
    naive = datetime(2026, 12, 30, 11, 59)
    assert classify_liveness(
        "running", naive, now=NOW, threshold_minutes=10, dead_after_minutes=15
    ) == "unknown"
    assert classify_liveness(
        "running", "2026-12-30T11:59:00+00:00", now=NOW, threshold_minutes=10
    ) == "unknown"
    for bad_threshold in (0, -5, True, None, "10"):
        assert classify_liveness(
            "running", NOW, now=NOW, threshold_minutes=bad_threshold
        ) == "unknown"
    assert classify_liveness(
        "running",
        NOW - timedelta(minutes=16),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=15,
    ) == "dead"
    assert classify_liveness(
        "running",
        NOW - timedelta(minutes=16),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=None,
    ) == "suspect_stalled"
    assert classify_liveness(
        "running",
        NOW - timedelta(minutes=11),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=15,
    ) == "suspect_stalled"
    assert classify_liveness(
        "running",
        NOW - timedelta(minutes=10),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=15,
    ) == "alive"
    assert classify_liveness(
        "running",
        NOW + timedelta(minutes=5),
        now=NOW,
        threshold_minutes=10,
        dead_after_minutes=15,
    ) == "alive"


@pytest.mark.parametrize(
    "threshold, dead_after, age_minutes, expected",
    [
        (10, 15, 10, "alive"),
        (10, 15, 11, "suspect_stalled"),
        (10, 15, 16, "dead"),
        (20, 30, 21, "suspect_stalled"),
        (20, 30, 31, "dead"),
        (60, 90, 61, "suspect_stalled"),
        (60, 90, 91, "dead"),
    ],
)
def test_class_table_direct(threshold, dead_after, age_minutes, expected):
    result = classify_liveness(
        "running",
        NOW - timedelta(minutes=age_minutes),
        now=NOW,
        threshold_minutes=threshold,
        dead_after_minutes=dead_after,
    )
    assert result in LIVENESS_STATES
    assert result == expected


def test_classify_liveness_never_raises_on_garbage():
    result = classify_liveness(
        object(), object(), now=object(), threshold_minutes=object()  # type: ignore[arg-type]
    )
    assert result in LIVENESS_STATES
    assert result == "unknown"


# --- resolve_liveness_thresholds (AC-8 / F7) ----------------------------------


def test_thresholds_token_precedence_and_override():
    plan_text = "---\nklasse: XL (big)\n---\n"
    assert resolve_liveness_thresholds() == (10, 15)
    assert resolve_liveness_thresholds(task_class_token="s") == (10, 15)
    assert resolve_liveness_thresholds(task_class_token="M") == (20, 30)
    assert resolve_liveness_thresholds(task_class_token="L") == (60, 90)
    assert resolve_liveness_thresholds(task_class_token="XL") == (60, 90)
    assert resolve_liveness_thresholds(task_class_token="M", plan_text=plan_text) == (20, 30)
    assert resolve_liveness_thresholds(plan_text=plan_text) == (60, 90)
    assert resolve_liveness_thresholds(task_class_token="ZZZ") == (10, 15)
    assert resolve_liveness_thresholds(
        task_class_token="M",
        config={"agent_status": {"liveness": {"stall_after_minutes": 7}}},
    ) == (7, 30)
    assert resolve_liveness_thresholds(
        config={"agent_status": {"liveness": {"stall_after_minutes": 0}}}
    ) == (10, 15)
    assert resolve_liveness_thresholds(
        config={"agent_status": {"liveness": {"stall_after_minutes": True}}}
    ) == (10, 15)


def test_thresholds_plan_text_class_tokens():
    assert resolve_liveness_thresholds(plan_text="KlassE: 'm' (medium)") == (20, 30)
    assert resolve_liveness_thresholds(plan_text='class: "S"') == (10, 15)
    assert resolve_liveness_thresholds(plan_text="klasse: foo") == (10, 15)


def test_thresholds_read_plan_ref_inside_root(tmp_path):
    plan = tmp_path / "docs" / "plans" / "p.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("---\nklasse: M (bounded)\n---\n", encoding="utf-8")
    assert resolve_liveness_thresholds(
        "docs/plans/p.md", project_root=tmp_path
    ) == (20, 30)
    # plan_text beats the file
    assert resolve_liveness_thresholds(
        "docs/plans/p.md",
        project_root=tmp_path,
        plan_text="---\nclass: L\n---\n",
    ) == (60, 90)


def test_thresholds_reject_outside_or_unreadable_plan(tmp_path):
    outside = tmp_path.parent / "outside-plan.md"
    outside.write_text("klasse: M\n", encoding="utf-8")
    assert resolve_liveness_thresholds(
        "../outside-plan.md", project_root=tmp_path
    ) == (10, 15)
    assert resolve_liveness_thresholds(
        str(outside), project_root=tmp_path
    ) == (10, 15)
    assert resolve_liveness_thresholds(
        "missing.md", project_root=tmp_path
    ) == (10, 15)
    assert resolve_liveness_thresholds(
        "docs", project_root=tmp_path
    ) == (10, 15)
    # garbage input never raises
    assert resolve_liveness_thresholds(
        None, project_root="not-a-path", config="bad", plan_text=123, task_class_token=1  # type: ignore[arg-type]
    ) == (10, 15)


def test_exported_signatures():
    assert list(inspect.signature(resolve_liveness_thresholds).parameters) == [
        "plan_ref",
        "project_root",
        "config",
        "plan_text",
        "task_class_token",
    ]
    params = inspect.signature(classify_liveness).parameters
    assert list(params)[:5] == [
        "status",
        "last_activity",
        "now",
        "threshold_minutes",
        "dead_after_minutes",
    ]
    assert params["terminal_signaled"].kind == inspect.Parameter.KEYWORD_ONLY
    assert params["liveness_enabled"].default is True


# --- task-2 fixture helpers ---------------------------------------------------


def _epoch(minutes_ago: float = 0.0) -> float:
    return (NOW - timedelta(minutes=minutes_ago)).timestamp()


def _cp(
    task_id: str,
    agent: str,
    status: str,
    *,
    timestamp: float,
    description: str = "",
    plan_id: Optional[str] = None,
    task_ref: Optional[str] = None,
    result: Optional[str] = None,
    next_step: Optional[str] = None,
    status_summary: Optional[str] = None,
) -> dict:
    from lib.checkpoint import Checkpoint

    cp = Checkpoint(
        task_id=task_id,
        agent=agent,
        task_description=description or "Task " + task_id,
        status=status,
        result=result,
        next_step=next_step,
        status_summary=status_summary,
        timestamp=timestamp,
        plan_id=plan_id,
        task_ref=task_ref,
    )
    return cp.to_dict()


def _write_session(
    root: Path,
    sid: str,
    checkpoints: list,
    *,
    updated_at: object = "auto",
    created_at: object = "auto",
) -> None:
    directory = root / ".meta-viz" / "checkpoints"
    directory.mkdir(parents=True, exist_ok=True)
    data = {
        "session_id": sid,
        "checkpoints": checkpoints,
    }
    if updated_at == "auto":
        data["updated_at"] = _epoch(5)
    elif updated_at is not None:
        data["updated_at"] = updated_at
    if created_at == "auto":
        data["created_at"] = _epoch(30)
    elif created_at is not None:
        data["created_at"] = created_at
    (directory / f"{sid}.json").write_text(
        json.dumps(data), encoding="utf-8"
    )


def _write_progress(root: Path, events: list, scope_id: str = "scope") -> None:
    runs = root / ".meta-viz" / "progress" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    stored = {}
    for event in events:
        key = event.get("task_id", "task")
        if event.get("plan_id"):
            key = f"{event['plan_id']}#{key}"
        stored[key] = event
    envelope = {
        "schema_version": 1,
        "scope_id": scope_id,
        "updated_at": "2026-12-30T10:00:00+00:00",
        "events": stored,
    }
    (runs / f"{scope_id}.json").write_text(
        json.dumps(envelope), encoding="utf-8"
    )


def _progress_event(
    task_id: str,
    *,
    agent: str,
    status: str,
    ts: str,
    title: str = "",
    plan_id: Optional[str] = None,
    details: str = "",
    impact: str = "",
) -> dict:
    return {
        "task_id": task_id,
        "agent": agent,
        "status": status,
        "ts": ts,
        "title": title or "Task " + task_id,
        "plan_id": plan_id,
        "details": details,
        "impact": impact,
    }


def _write_events(root: Path, events: list, session_id: Optional[str] = None) -> None:
    viz_dir = root / ".meta-viz"
    viz_dir.mkdir(parents=True, exist_ok=True)
    name = "events.jsonl" if session_id is None else f"events-{session_id}.jsonl"
    lines = [json.dumps(event) for event in events]
    (viz_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_plan(root: Path, name: str, text: str) -> Path:
    path = root / "docs" / "plans" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


_PLAN_TEXT = """---
klasse: M (bounded task)
---
# Demo plan

### Task task-1: First task
- [x] Step one

### Task task-2: Second task
- [x] Step one
- [ ] Step two
"""


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _by_agent(snapshot, agent: str):
    matches = [row for row in snapshot.rows if row.agent == agent]
    assert len(matches) == 1, (agent, [row.agent for row in snapshot.rows])
    return matches[0]


def _source_state(snapshot, source: str) -> str:
    return dict(snapshot.sources)[source]


# --- task-2: five-source aggregation (AC-2/3) ---------------------------------


def test_collect_all_five_sources_with_nested_agents(tmp_path):
    _write_plan(
        tmp_path,
        "mine-plan.md",
        _PLAN_TEXT + "\n### Task task-6: Ledger only\n- [ ] Todo\n",
    )
    _write_session(
        tmp_path,
        "s1",
        [
            _cp(
                "task-1",
                "developer",
                "completed",
                timestamp=_epoch(30),
                plan_id="mine-plan",
                result="done",
            ),
            _cp(
                "task-2",
                "reviewer",
                "in_progress",
                timestamp=_epoch(5),
                plan_id="mine-plan",
            ),
            _cp(
                "task-3",
                "sub-worker",
                "running",
                timestamp=_epoch(4),
                plan_id="mine-plan",
            ),
        ],
        updated_at=_epoch(2),
    )
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-4",
                agent="qa-agent",
                status="running",
                ts=_iso(NOW - timedelta(minutes=3)),
                plan_id="mine-plan",
                title="QA task",
            )
        ],
    )
    legacy = tmp_path / ".meta-viz" / "checkpoint-legacy.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps(
            {
                "session_id": "handoff-session",
                "task_summary": "resume here",
                "pending_steps": [{"task_ref": "mine-plan#task-5"}],
                "completed_steps": [],
            }
        ),
        encoding="utf-8",
    )
    _write_events(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=1)),
                "event": "tool_call",
                "agent": "viz-agent",
            }
        ],
        session_id="viz-session",
    )

    snapshot = collect_status(tmp_path, scope="all", now=NOW)

    assert isinstance(snapshot, StatusSnapshot)
    assert [source for source, _ in snapshot.sources] == list(SOURCES)
    assert all(state in ("ok", "empty", "unavailable") for _, state in snapshot.sources)
    assert _source_state(snapshot, "checkpoint") == "ok"
    assert _source_state(snapshot, "progress") == "ok"
    assert _source_state(snapshot, "ledger") == "ok"
    assert _source_state(snapshot, "handoff") == "ok"
    assert _source_state(snapshot, "viz") == "ok"
    assert {row.source for row in snapshot.rows} >= {
        "checkpoint",
        "progress",
        "ledger",
        "handoff",
        "viz",
    }
    assert snapshot.plan_ref == "docs/plans/mine-plan.md"
    assert snapshot.tasks_done == 1
    assert snapshot.tasks_total == 3
    assert snapshot.steps_done == 2
    assert snapshot.steps_total == 4
    assert snapshot.next_task.startswith("task-2")
    assert all(row.role == "" for row in snapshot.rows)
    assert _by_agent(snapshot, "developer").status == "done"
    assert _by_agent(snapshot, "reviewer").status == "running"
    assert _by_agent(snapshot, "sub-worker").status == "running"
    assert _by_agent(snapshot, "qa-agent").status == "running"
    assert _by_agent(snapshot, "viz-agent").source == "viz"


def test_collect_empty_project_is_fail_soft_with_missing_gaps(tmp_path):
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.rows == ()
    assert len(snapshot.sources) == 5
    assert all(state == "empty" for _, state in snapshot.sources)
    gap_sources = {gap.source for gap in snapshot.gaps}
    assert gap_sources == set(SOURCES)
    assert all(gap.kind == "missing" for gap in snapshot.gaps)
    assert snapshot.session_id is None


def test_collect_ledger_missing_gap_when_no_plan(tmp_path):
    _write_session(tmp_path, "s1", [_cp("task-1", "dev", "running", timestamp=_epoch(1))])
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.tasks_total == 0
    assert snapshot.plan_ref == ""
    ledger_gaps = [g for g in snapshot.gaps if g.source == "ledger"]
    assert ledger_gaps and ledger_gaps[0].kind == "missing"
    assert _source_state(snapshot, "ledger") == "empty"


# --- precedence and deviation (AC-5) ------------------------------------------


def test_precedence_checkpoint_beats_progress_with_deviation_gap(tmp_path):
    _write_plan(tmp_path, "mine-plan.md", _PLAN_TEXT)
    _write_session(
        tmp_path,
        "s1",
        [
            _cp(
                "task-1",
                "developer",
                "completed",
                timestamp=_epoch(5),
                plan_id="mine-plan",
                result="checkpoint result",
            )
        ],
    )
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-1",
                agent="developer",
                status="running",
                ts=_iso(NOW - timedelta(minutes=2)),
                plan_id="mine-plan",
                details="progress result",
            )
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "developer")
    assert row.status == "done"
    assert row.source == "checkpoint"
    assert row.result == "checkpoint result"
    deviations = [g for g in snapshot.gaps if g.kind == "deviation"]
    assert deviations
    assert any(g.source == "progress" and "status" in g.message for g in deviations)


def test_precedence_lower_source_fills_empty_fields(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp(
                "task-1",
                "developer",
                "running",
                timestamp=_epoch(5),
                plan_id="mine-plan",
            )
        ],
    )
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-1",
                agent="developer",
                status="running",
                ts=_iso(NOW - timedelta(minutes=2)),
                plan_id="mine-plan",
                details="filled result",
            )
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "developer")
    assert row.status == "running"
    assert row.source == "checkpoint"
    assert row.result == "filled result"


# --- status vocabulary and issue mapping (AC-6) -------------------------------


def test_issue_vocabulary_mapping(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "a-running", "running", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-1"),
            _cp("task-2", "b-stalled", "stalled", timestamp=_epoch(11),
                plan_id="p", task_ref="p#task-2"),
            _cp("task-3", "c-blocked", "blocked", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-3", status_summary="waiting for review"),
            _cp("task-4", "d-done", "completed", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-4"),
            _cp("task-5", "e-unknown", "unknown", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-5"),
            _cp("task-6", "f-dead", "dead", timestamp=_epoch(20),
                plan_id="p", task_ref="p#task-6"),
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "a-running").status == "running"
    assert _by_agent(snapshot, "a-running").liveness == "alive"
    stalled = _by_agent(snapshot, "b-stalled")
    assert stalled.status == "running"
    assert stalled.liveness == "suspect_stalled"
    blocked = _by_agent(snapshot, "c-blocked")
    assert blocked.status == "blocked"
    assert blocked.liveness == "not_applicable"
    assert blocked.blocked_reason == "waiting for review"
    done = _by_agent(snapshot, "d-done")
    assert done.status == "done"
    assert done.liveness == "not_applicable"
    unknown = _by_agent(snapshot, "e-unknown")
    assert unknown.status == ""
    assert unknown.liveness == "unknown"
    assert any(g.source == "checkpoint" and "unknown" in g.message for g in snapshot.gaps)
    dead = _by_agent(snapshot, "f-dead")
    assert dead.status == ""
    assert dead.liveness == "dead"


def test_unproven_dead_label_adds_deviation_gap(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "dead", timestamp=_epoch(2),
                plan_id="p", task_ref="p#task-1")
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.liveness != "dead"
    assert row.status == ""
    assert any(
        g.source == "checkpoint" and g.kind == "deviation" and "dead" in g.message
        for g in snapshot.gaps
    )


def test_blocked_without_reason_has_exactly_one_missing_gap(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "blocked", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-1")
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.status == "blocked"
    assert row.blocked_reason == ""
    blocked_gaps = [
        g for g in snapshot.gaps if g.kind == "missing" and "blocked without reason" in g.message
    ]
    assert len(blocked_gaps) == 1
    assert blocked_gaps[0].source == "checkpoint"
    assert blocked_gaps[0].message == "blocked without reason: p#task-1"


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({"status_summary": "summary", "next_step": "next", "result": "res"},
         "summary"),
        ({"status_summary": None, "next_step": "next", "result": "res"}, "next"),
        ({"status_summary": None, "next_step": None, "result": "res"}, "res"),
        ({"status_summary": "   ", "next_step": "next", "result": "res"},
         "next"),
        ({"status_summary": None, "next_step": " \t ", "result": "res"},
         "res"),
        ({"status_summary": "  ", "next_step": None, "result": " res "},
         "res"),
    ],
)
def test_blocked_reason_checkpoint_source_priority(tmp_path, fields, expected):
    _write_session(
        tmp_path,
        "s1",
        [_cp("task-1", "dev", "blocked", timestamp=_epoch(5), plan_id="p",
             task_ref="p#task-1", **fields)],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").blocked_reason == expected


@pytest.mark.parametrize(
    "details, impact, expected",
    [
        ("details text", "impact text", "details text"),
        ("", "impact text", "impact text"),
        ("   ", "impact text", "impact text"),
        (" \t ", None, ""),
    ],
)
def test_blocked_reason_progress_source_priority(tmp_path, details, impact, expected):
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-1",
                agent="dev",
                status="blocked",
                ts=_iso(NOW - timedelta(minutes=5)),
                plan_id="p",
                details=details,
                impact=impact,
            )
        ],
    )
    snapshot = collect_status(tmp_path, now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.status == "blocked"
    assert row.blocked_reason == expected


def test_blocked_progress_without_reason_gets_one_missing_gap(tmp_path):
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-1",
                agent="dev",
                status="blocked",
                ts=_iso(NOW - timedelta(minutes=5)),
                plan_id="p",
            )
        ],
    )
    snapshot = collect_status(tmp_path, now=NOW)
    blocked_gaps = [
        g for g in snapshot.gaps if g.kind == "missing" and "blocked without reason" in g.message
    ]
    assert len(blocked_gaps) == 1
    assert blocked_gaps[0].source == "progress"


def test_blocked_whitespace_only_reason_is_missing_gap(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [_cp("task-1", "dev", "blocked", timestamp=_epoch(5), plan_id="p",
             task_ref="p#task-1", status_summary="   ", next_step=" \t ",
             result="  ")],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.status == "blocked"
    assert row.blocked_reason == ""
    blocked_gaps = [
        g for g in snapshot.gaps
        if g.kind == "missing" and "blocked without reason" in g.message
    ]
    assert len(blocked_gaps) == 1


def test_blocked_reason_deviation_between_checkpoint_and_progress(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [_cp("task-1", "dev", "blocked", timestamp=_epoch(5), plan_id="p",
             task_ref="p#task-1", status_summary="waiting checkpoint")],
    )
    _write_progress(
        tmp_path,
        [
            _progress_event(
                "task-1",
                agent="dev",
                status="blocked",
                ts=_iso(NOW - timedelta(minutes=1)),
                plan_id="p",
                details="waiting progress",
            )
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.blocked_reason == "waiting checkpoint"
    deviations = [
        g for g in snapshot.gaps
        if g.kind == "deviation" and "blocked_reason differs" in g.message
    ]
    assert len(deviations) == 1
    assert deviations[0].source == "progress"
    assert "waiting progress" in deviations[0].message
    assert "waiting checkpoint" in deviations[0].message


# --- terminal signals (AC-7 / M-5) --------------------------------------------


def _viz_terminal_fixture(tmp_path, events, checkpoint_status="running", cp_age=5):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", checkpoint_status, timestamp=_epoch(cp_age),
                plan_id="p", task_ref="p#task-1")
        ],
    )
    _write_events(tmp_path, events, session_id="s1")


def test_agent_end_error_newer_than_running_is_dead(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=2)),
                "event": "agent_end",
                "agent": "dev",
                "status": "error",
            }
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "dead"


def test_agent_end_success_is_not_dead_but_deviation(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=2)),
                "event": "agent_end",
                "agent": "dev",
                "status": "success",
            }
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    row = _by_agent(snapshot, "dev")
    assert row.status == "running"
    assert row.liveness != "dead"
    assert any(g.source == "viz" and g.kind == "deviation" for g in snapshot.gaps)


def test_older_agent_end_error_before_newer_running_is_not_dead(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=20)),
                "event": "agent_end",
                "agent": "dev",
                "status": "error",
            }
        ],
        cp_age=5,
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness != "dead"


def test_agent_start_after_error_supersedes_terminal_signal(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=2)),
                "event": "agent_end",
                "agent": "dev",
                "status": "error",
            },
            {
                "ts": _iso(NOW - timedelta(minutes=1)),
                "event": "agent_start",
                "agent": "dev",
            },
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness != "dead"


def test_session_end_newer_than_running_is_dead(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=2)),
                "event": "session_end",
            }
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "dead"


def test_older_session_end_is_not_dead(tmp_path):
    _viz_terminal_fixture(
        tmp_path,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=9)),
                "event": "session_end",
            }
        ],
        cp_age=5,
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness != "dead"


# --- thresholds via resolve_liveness_thresholds (AC-8 / F7) -------------------


def test_collect_uses_plan_class_thresholds_and_config_override(tmp_path, monkeypatch):
    _write_plan(tmp_path, "mine-plan.md", _PLAN_TEXT)  # klasse: M -> 20/30
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "running", timestamp=_epoch(12),
                plan_id="mine-plan", task_ref="mine-plan#task-1")
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "alive"

    cfg = {"agent_status": {"liveness": {"stall_after_minutes": 7}}}
    snapshot = collect_status(tmp_path, cfg, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "suspect_stalled"

    # no plan -> Q5 default 10/15 -> 12 minutes is suspect_stalled
    _write_session(
        tmp_path,
        "s2",
        [
            _cp("task-1", "dev", "running", timestamp=_epoch(12))
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s2", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "suspect_stalled"


def test_collect_calls_exported_threshold_resolver(tmp_path, monkeypatch):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "running", timestamp=_epoch(50),
                plan_id="p", task_ref="p#task-1")
        ],
    )
    called = []

    def fake_resolver(plan_ref="", **kwargs):
        called.append((plan_ref, kwargs))
        return (1000, 2000)

    monkeypatch.setattr(status_view, "resolve_liveness_thresholds", fake_resolver)
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _by_agent(snapshot, "dev").liveness == "alive"
    assert called
    assert called[0][1].get("project_root") == tmp_path


@pytest.mark.parametrize(
    "raw",
    [
        "/home/secret/file.txt",
        "C:\\Users\\me\\secret.txt",
        "~/.ssh/id_rsa",
        "\\\\host\\share\\secret.txt",
        "file:///etc/passwd",
        "/opt/private/x",
    ],
)
def test_redact_redacts_host_path_patterns(raw):
    redacted = status_view._redact("msg " + raw + " tail")
    assert raw not in redacted
    assert "<path>" in redacted


@pytest.mark.parametrize(
    "agent",
    [
        "/home/secret/dev",
        "\\\\host\\share\\dev",
        "file:///tmp/dev",
    ],
)
def test_gap_message_redacts_host_path_label(tmp_path, agent):
    _write_session(
        tmp_path,
        "s1",
        [_cp("task-1", agent, "unknown", timestamp=_epoch(5))],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    gap = next(
        g for g in snapshot.gaps
        if g.source == "checkpoint" and "unknown status for" in g.message
    )
    assert agent not in gap.message
    assert "<path>" in gap.message


# --- session candidates and time normalisation (AC-10/16) --------------------


def test_session_candidate_newest_viz_beats_old_checkpoint(tmp_path):
    _write_session(
        tmp_path,
        "cp-old",
        [_cp("task-1", "dev", "running", timestamp=_epoch(30))],
        updated_at=_epoch(30),
        created_at=_epoch(40),
    )
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=1)), "event": "agent_start", "agent": "vizdev"}],
        session_id="viz-new",
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id == "viz-new"
    assert _by_agent(snapshot, "vizdev").source == "viz"


def test_session_candidate_tie_checkpoint_beats_viz(tmp_path):
    ts = _epoch(5)
    _write_session(
        tmp_path,
        "cp-a",
        [_cp("task-1", "dev", "running", timestamp=ts)],
        updated_at=ts,
    )
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=5)), "event": "agent_start", "agent": "vizdev"}],
        session_id="viz-z",
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id == "cp-a"


def test_session_candidate_tie_viz_larger_session_id_wins(tmp_path):
    same = _iso(NOW - timedelta(minutes=5))
    _write_events(
        tmp_path,
        [{"ts": same, "event": "agent_start", "agent": "a"}],
        session_id="aaa",
    )
    _write_events(
        tmp_path,
        [{"ts": same, "event": "agent_start", "agent": "b"}],
        session_id="zzz",
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id == "zzz"


def test_session_candidate_updated_at_falls_back_to_created_at(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [_cp("task-1", "dev", "running", timestamp=_epoch(30))],
        updated_at="not-a-timestamp",
        created_at=_epoch(5),
    )
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=10)), "event": "agent_start", "agent": "x"}],
        session_id="viz-older",
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id == "s1"


def test_legacy_events_candidate_has_session_id_none(tmp_path):
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=1)), "event": "agent_start", "agent": "legacy-dev"}],
        session_id=None,
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id is None
    assert _by_agent(snapshot, "legacy-dev").source == "viz"


def test_legacy_loses_to_newer_named_session(tmp_path):
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=10)), "event": "agent_start", "agent": "legacy"}],
        session_id=None,
    )
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=2)), "event": "agent_start", "agent": "named"}],
        session_id="named-session",
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id == "named-session"
    assert _by_agent(snapshot, "named").source == "viz"


def test_checkpoint_path_error_becomes_unavailable_gap(tmp_path, monkeypatch):
    from lib.checkpoint import CheckpointPathError

    def boom(self):
        raise CheckpointPathError("refusing /home/secret: escape")

    monkeypatch.setattr(status_view.CheckpointStore, "list_sessions", boom)
    _write_progress(
        tmp_path,
        [_progress_event("task-1", agent="dev", status="running",
                         ts=_iso(NOW - timedelta(minutes=1)))],
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert _source_state(snapshot, "checkpoint") == "unavailable"
    cp_gaps = [g for g in snapshot.gaps if g.source == "checkpoint" and g.kind == "unavailable"]
    assert cp_gaps
    assert "/home/secret" not in cp_gaps[0].message
    assert _by_agent(snapshot, "dev").source == "progress"


def test_invalid_session_id_not_passed_to_store(tmp_path, monkeypatch):
    called = []

    def boom(self, sid):
        called.append(sid)
        raise AssertionError("store must not be called")

    monkeypatch.setattr(status_view.CheckpointStore, "load_session", boom)
    snapshot = collect_status(tmp_path, session_id="../evil", now=NOW)
    assert called == []
    gap = next(g for g in snapshot.gaps if g.source == "checkpoint")
    assert gap.kind == "unavailable"
    assert gap.message == "invalid session id"


def test_corrupt_checkpoint_session_is_gap_not_exception(tmp_path):
    directory = tmp_path / ".meta-viz" / "checkpoints"
    directory.mkdir(parents=True)
    (directory / "broken.json").write_text("{not json", encoding="utf-8")
    snapshot = collect_status(tmp_path, session_id="broken", now=NOW)
    assert _source_state(snapshot, "checkpoint") == "unavailable"
    assert any(
        g.source == "checkpoint" and g.kind == "unavailable" for g in snapshot.gaps
    )


def test_unexpected_adapter_exception_is_isolated(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(status_view, "_collect_progress", boom)
    _write_session(tmp_path, "s1", [_cp("task-1", "dev", "running", timestamp=_epoch(1))])
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    assert _source_state(snapshot, "progress") == "unavailable"
    assert any(
        g.source == "progress" and g.kind == "unavailable" and "RuntimeError" in g.message
        for g in snapshot.gaps
    )
    assert _by_agent(snapshot, "dev").source == "checkpoint"


def test_time_normalization_epoch_and_offset_and_naive_invalid(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "epoch-dev", "running", timestamp=_epoch(3),
                plan_id="p", task_ref="p#task-1"),
        ],
    )
    offset_ts = "2026-12-30T13:58:00+02:00"  # 11:58 UTC
    _write_progress(
        tmp_path,
        [
            _progress_event("task-2", agent="offset-dev", status="running",
                            ts=offset_ts, plan_id="p"),
            _progress_event("task-3", agent="naive-dev", status="running",
                            ts="2026-12-30T11:59:00", plan_id="p"),
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    epoch_row = _by_agent(snapshot, "epoch-dev")
    assert epoch_row.last_activity == _iso(NOW - timedelta(minutes=3))
    assert epoch_row.liveness == "alive"
    offset_row = _by_agent(snapshot, "offset-dev")
    assert offset_row.last_activity == _iso(NOW - timedelta(minutes=2))
    assert offset_row.started_at == _iso(NOW - timedelta(minutes=2))
    naive_row = _by_agent(snapshot, "naive-dev")
    assert naive_row.last_activity is None
    assert naive_row.liveness == "unknown"


def test_started_at_is_min_of_own_row_records_only(tmp_path):
    cp_ts = _epoch(5)
    viz_old = _iso(NOW - timedelta(minutes=20))
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "running", timestamp=cp_ts,
                plan_id="p", task_ref="p#task-1")
        ],
    )
    _write_events(
        tmp_path,
        [
            {"ts": _iso(NOW - timedelta(minutes=60)), "event": "session_start"},
            {"ts": viz_old, "event": "agent_start", "agent": "dev"},
            {"ts": _iso(NOW - timedelta(minutes=40)), "event": "agent_start", "agent": "other"},
        ],
        session_id="s1",
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    dev = _by_agent(snapshot, "dev")
    assert dev.started_at == viz_old
    assert dev.last_activity == _iso(NOW - timedelta(minutes=5))
    other = _by_agent(snapshot, "other")
    assert other.last_activity == _iso(NOW - timedelta(minutes=40))


def test_scope_current_only_newest_session_scope_all_aggregates(tmp_path):
    _write_session(tmp_path, "old", [_cp("task-1", "old-dev", "done", timestamp=_epoch(30))],
                   updated_at=_epoch(30))
    _write_session(tmp_path, "new", [_cp("task-2", "new-dev", "running", timestamp=_epoch(5))],
                   updated_at=_epoch(5))
    current = collect_status(tmp_path, now=NOW)
    assert current.scope == "current"
    assert current.session_id == "new"
    assert {row.agent for row in current.rows} >= {"new-dev"}
    assert "old-dev" not in {row.agent for row in current.rows}

    all_snap = collect_status(tmp_path, scope="all", now=NOW)
    assert all_snap.scope == "all"
    assert all_snap.session_id is None
    agents = {row.agent for row in all_snap.rows}
    assert {"new-dev", "old-dev"} <= agents


def test_collect_liveness_disabled_marks_all_not_applicable(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-1", "dev", "running", timestamp=_epoch(50),
                plan_id="p", task_ref="p#task-1"),
            _cp("task-2", "qa", "blocked", timestamp=_epoch(50),
                plan_id="p", task_ref="p#task-2", status_summary="waiting"),
        ],
    )
    cfg = {"agent_status": {"liveness": {"enabled": False}}}
    snapshot = collect_status(tmp_path, cfg, session_id="s1", now=NOW)
    assert snapshot.rows
    assert {row.liveness for row in snapshot.rows} == {"not_applicable"}


def test_explicit_session_with_scope_all_honors_session(tmp_path):
    _write_session(
        tmp_path, "old",
        [_cp("task-1", "old-dev", "done", timestamp=_epoch(30))],
        updated_at=_epoch(30),
    )
    _write_session(
        tmp_path, "new",
        [_cp("task-2", "new-dev", "running", timestamp=_epoch(5))],
        updated_at=_epoch(5),
    )
    snapshot = collect_status(tmp_path, session_id="old", scope="all", now=NOW)
    assert snapshot.scope == "all"
    assert snapshot.session_id == "old"
    assert {row.agent for row in snapshot.rows} == {"old-dev"}


def test_rows_are_deterministically_sorted(tmp_path):
    _write_session(
        tmp_path,
        "s1",
        [
            _cp("task-10", "z-dev", "running", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-10"),
            _cp("task-2", "b-dev", "running", timestamp=_epoch(5),
                plan_id="p", task_ref="p#task-2"),
            _cp("task-1", "z-dev", "running", timestamp=_epoch(5),
                description="same id z"),
            _cp("task-1", "a-dev", "running", timestamp=_epoch(5),
                description="same id a"),
        ],
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    refs = [(row.agent, row.task_ref) for row in snapshot.rows
            if row.source == "checkpoint"]
    assert refs == [
        ("a-dev", ""),
        ("z-dev", ""),
        ("b-dev", "p#task-2"),
        ("z-dev", "p#task-10"),
    ]
    # natural task number ordering: task-1 rows first, task-10 after task-2
    numbers = [row.task_ref or row.task for row in snapshot.rows]
    assert numbers.index("same id a") < numbers.index("p#task-2") < numbers.index("p#task-10")


def test_no_own_progress_path_resolver():
    for module_name, source in _status_view_sources():
        assert "resolve_progress_paths" not in source, module_name
        assert "progress_dir" not in source, module_name


# --- task-3: render_status ----------------------------------------------------


def _render_snapshot(*, session_id="s1", scope="current", gaps=(), rows=None):
    if rows is None:
        rows = (
            AgentStatusRow(
                agent="developer",
                role="",
                task="Do it",
                task_ref="p#task-1",
                status="running",
                liveness="alive",
                blocked_reason="",
                started_at="2026-12-30T11:50:00+00:00",
                last_activity="2026-12-30T11:59:00+00:00",
                result="result text",
                source="checkpoint",
            ),
            AgentStatusRow(
                agent="reviewer",
                role="",
                task="Review it",
                task_ref="p#task-2",
                status="blocked",
                liveness="not_applicable",
                blocked_reason="waiting for review",
                started_at="2026-12-30T11:40:00+00:00",
                last_activity="2026-12-30T11:45:00+00:00",
                result="blocked result",
                source="progress",
            ),
        )
    return StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope=scope,
        session_id=session_id,
        plan_ref="docs/plans/p.md",
        next_task="task-3",
        tasks_done=2,
        tasks_total=4,
        steps_done=5,
        steps_total=9,
        rows=tuple(rows),
        sources=(
            ("checkpoint", "ok"),
            ("progress", "ok"),
            ("ledger", "ok"),
            ("handoff", "empty"),
            ("viz", "unavailable"),
        ),
        gaps=tuple(gaps),
    )


@pytest.mark.parametrize("fmt", ["table", "list", "compact", "json"])
def test_render_all_formats_have_header_fields(fmt):
    snapshot = _render_snapshot()
    output = render_status(snapshot, format=fmt)
    if fmt == "json":
        data = json.loads(output)
        assert data["scope"] == "current"
        assert data["session_id"] == "s1"
        assert data["generated_at"] == "2026-12-30T12:00:00+00:00"
        return
    assert "Scope" in output
    assert "current" in output
    assert "Session" in output
    assert "s1" in output
    assert "2026-12-30T12:00:00+00:00" in output


def test_render_session_none_for_legacy(tmp_path):
    _write_events(
        tmp_path,
        [{"ts": _iso(NOW - timedelta(minutes=1)), "event": "agent_start", "agent": "dev"}],
        session_id=None,
    )
    snapshot = collect_status(tmp_path, now=NOW)
    assert snapshot.session_id is None
    for fmt in ("table", "list", "compact"):
        output = render_status(snapshot, format=fmt)
        assert "Session: none" in output or "Session: none" in output.replace("**", "")
    data = json.loads(render_status(snapshot, format="json"))
    assert data["session_id"] is None


def test_render_table_columns_and_result_cell():
    output = render_status(_render_snapshot(), format="table", detail="normal")
    assert "| Agent | Task | Status | Liveness | Last activity | Result |" in output
    dev_line = next(line for line in output.splitlines() if "developer" in line and "|" in line)
    assert "running" in dev_line and "alive" in dev_line
    assert "result text" in dev_line
    reviewer_line = next(line for line in output.splitlines() if "reviewer" in line and "|" in line)
    assert "waiting for review" in reviewer_line
    assert "blocked result" not in reviewer_line


def test_render_list_and_compact_core_fields():
    snapshot = _render_snapshot()
    listed = render_status(snapshot, format="list")
    assert "Agent: developer" in listed
    assert "Task: Do it" in listed
    assert "Status: running" in listed
    assert "Liveness: alive" in listed
    assert "Last activity: 2026-12-30T11:59:00+00:00" in listed
    assert "Result: result text" in listed
    assert "Result: waiting for review" in listed
    assert "Plan" in listed and "docs/plans/p.md" in listed
    assert "next" in listed.lower() and "task-3" in listed
    assert "tasks" in listed.lower() and "2/4" in listed
    assert "5/9" in listed

    compact = render_status(snapshot, format="compact")
    assert "developer [running|alive] Do it (2026-12-30T11:59:00+00:00)" in compact
    assert "Blocked reason: waiting for review" in compact or "waiting for review" in compact


def test_render_json_contract_and_purity():
    gaps = (SourceGap("ledger", "plan ledger not found", "missing"),)
    snapshot = _render_snapshot(gaps=gaps)
    output = render_status(snapshot, format="json", detail="summary")
    assert output == json.dumps(snapshot.to_dict(), ensure_ascii=False)
    data = json.loads(output)
    assert data["tasks"] == {"done": 2, "total": 4}
    assert data["steps"] == {"done": 5, "total": 9}
    assert isinstance(data["tasks"], dict)
    assert isinstance(data["steps"], dict)
    assert isinstance(data["sources"], dict)
    assert set(data["sources"]) == set(SOURCES)
    assert "probe" not in data["sources"]
    assert isinstance(data["gaps"], list)
    assert data["gaps"][0]["kind"] == "missing"
    for row in data["rows"]:
        assert "blocked_reason" in row
        assert "progress" not in row
        assert "role" in row
    assert "waiting for review" in data["rows"][1]["blocked_reason"]


def test_render_sources_and_gaps_sections():
    snapshot = _render_snapshot(
        gaps=(SourceGap("viz", "viz unavailable", "unavailable"),)
    )
    for fmt in ("table", "list", "compact"):
        output = render_status(snapshot, format=fmt)
        assert "Sources" in output
        assert "checkpoint" in output and "ok" in output
        assert "handoff" in output and "empty" in output
        assert "viz" in output and "unavailable" in output
        assert "Gaps" in output
        assert "viz unavailable" in output
        assert "unavailable" in output

    no_gaps = render_status(_render_snapshot(), format="table")
    assert "## Gaps" in no_gaps
    gaps_section = no_gaps.split("## Gaps", 1)[1]
    assert "none" in gaps_section


@pytest.mark.parametrize("fmt", ["table", "list", "compact"])
def test_detail_summary_omits_result_and_counts_gaps(fmt):
    snapshot = _render_snapshot(
        gaps=(SourceGap("ledger", "plan ledger not found", "missing"),)
    )
    output = render_status(snapshot, format=fmt, detail="summary")
    assert "result text" not in output
    assert "2026-12-30T11:50:00+00:00" not in output
    assert "plan ledger not found" not in output
    assert "Sources" in output
    assert "Gaps" in output


@pytest.mark.parametrize("fmt", ["table", "list", "compact"])
def test_detail_full_adds_row_fields_and_deviation_values(fmt):
    gaps = (
        SourceGap(
            "progress",
            "status differs from checkpoint: running vs done",
            "deviation",
        ),
    )
    snapshot = _render_snapshot(gaps=gaps)
    output = render_status(snapshot, format=fmt, detail="full")
    assert "role=" in output
    assert "p#task-1" in output
    assert "2026-12-30T11:50:00+00:00" in output
    assert "source=checkpoint" in output
    assert "blocked_reason=waiting for review" in output
    assert "status differs from checkpoint: running vs done" in output


def test_detail_normal_default_and_unknown_values_degrade():
    snapshot = _render_snapshot()
    assert render_status(snapshot) == render_status(snapshot, format="table", detail="normal")
    assert render_status(snapshot, format="bogus") == render_status(snapshot, format="table")
    assert render_status(snapshot, detail="bogus") == render_status(snapshot, detail="normal")
    assert render_status(snapshot, format=None, detail=None) == render_status(snapshot)  # type: ignore[arg-type]


def test_render_sanitizes_cells_removes_ansi_and_escapes_pipes():
    rows = (
        AgentStatusRow(
            agent="dev\x1b[31m",
            task="task | pipe\nline two",
            task_ref="p#task-1",
            status="running",
            liveness="alive",
            blocked_reason="",
            last_activity="2026-12-30T11:59:00+00:00",
            result="line1\nline2 | pipe \x1b[31mred\x1b[0m",
            source="checkpoint",
        ),
    )
    snapshot = _render_snapshot(rows=rows)
    for fmt in ("table", "list", "compact", "full"):
        actual_fmt = "table" if fmt == "full" else fmt
        detail = "full" if fmt == "full" else "normal"
        output = render_status(snapshot, format=actual_fmt, detail=detail)
        assert "\x1b" not in output
    table_out = render_status(snapshot, format="table", detail="normal")
    row_lines = [line for line in table_out.splitlines() if "dev" in line]
    assert len(row_lines) == 1
    assert "\\|" in row_lines[0]
    assert "pipe" in row_lines[0]
    assert "line1 line2 \\| pipe red" in row_lines[0]
    assert "task \\| pipe line two" in row_lines[0]


def test_render_is_pure_and_empty_snapshot_works():
    snapshot = StatusSnapshot(generated_at="2026-12-30T12:00:00+00:00")
    first = render_status(snapshot)
    second = render_status(snapshot)
    assert first == second
    for fmt in ("table", "list", "compact", "json"):
        output = render_status(snapshot, format=fmt)
        assert isinstance(output, str)
        assert "Scope" in output or fmt == "json"
    assert json.loads(render_status(snapshot, format="json"))["rows"] == []


# --- task-4: read-only, provider-agnostic and separation guards (AC-11/23/24/25/27/37)


_STATUS_VIEW_DIR = _REPO_ROOT / "scripts" / "lib"
_STATUS_VIEW_PATH = _STATUS_VIEW_DIR / "status_view.py"
_STATUS_VIEW_PATHS = tuple(sorted(_STATUS_VIEW_DIR.glob("status_view*.py")))

_FORBIDDEN_IMPORT_ROOTS = frozenset({
    "subprocess",
    "threading",
    "socket",
    "urllib",
    "http",
    "asyncio",
    "multiprocessing",
    "concurrent",
    "fcntl",
    "msvcrt",
    "portalocker",
    "filelock",
    "signal",
    "time",
    "sched",
    "shutil",
    "tempfile",
})

_FORBIDDEN_SYMBOL_NAMES = frozenset({
    "write_atomic",
    "write_text",
    "write_bytes",
    "mkdir",
    "makedirs",
    "remove",
    "unlink",
    "rename",
    "rmdir",
    "touch",
    "chmod",
    "chown",
    "truncate",
    "symlink_to",
    "hardlink_to",
    "open",
    "resolve_progress_paths",
    "progress_dir",
})

_FORBIDDEN_ACTION_RAW_TOKENS = (
    "sendmessage",
    "taskstop",
    "send_input",
    "close_agent",
    "interrupt",
    "rescue",
)

_FORBIDDEN_ACTION_PART_TOKENS = frozenset({
    "interrupt",
    "rescue",
    "daemon",
    "poller",
    "poll",
    "timer",
    "thread",
    "sleep",
    "scheduler",
    "schedule",
    "loop",
})

_FORBIDDEN_ACTION_IMPORT_ROOTS = frozenset({
    "threading",
    "time",
    "sched",
    "asyncio",
    "signal",
    "multiprocessing",
    "concurrent",
})


def _status_view_sources() -> list:
    """Return ``(module_name, source)`` for the facade and every internal module."""
    return [
        (path.name, path.read_text(encoding="utf-8"))
        for path in _STATUS_VIEW_PATHS
    ]


def _status_view_source() -> str:
    return _STATUS_VIEW_PATH.read_text(encoding="utf-8")


def _status_view_tree() -> ast.AST:
    return ast.parse(_status_view_source())


def _tree_state(root: Path) -> tuple:
    entries = []
    for path in sorted(
        root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()
    ):
        rel = path.relative_to(root).as_posix()
        stat = path.stat()
        if path.is_file():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            entries.append((rel, "file", stat.st_mtime_ns, digest))
        elif path.is_dir():
            entries.append((rel, "dir", stat.st_mtime_ns, ""))
    root_stat = root.stat()
    entries.append((".", "dir", root_stat.st_mtime_ns, ""))
    return tuple(entries)


def _identifier_parts(name: str) -> tuple:
    lowered = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name).lower()
    return tuple(part for part in re.split(r"[^a-z0-9]+", lowered) if part)


def _is_write_or_lock_symbol(name: str) -> bool:
    lowered = name.lower()
    if lowered in _FORBIDDEN_SYMBOL_NAMES:
        return True
    parts = set(_identifier_parts(name))
    return bool(parts & {"lock", "locks", "locking", "flock", "unlock"})


def _write_lock_offenders(source: str) -> list:
    tree = ast.parse(source)
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_IMPORT_ROOTS:
                    offenders.append(
                        "line {}: forbidden import {}".format(node.lineno, alias.name)
                    )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root in _FORBIDDEN_IMPORT_ROOTS:
                offenders.append(
                    "line {}: forbidden import from {}".format(node.lineno, module)
                )
            for alias in node.names:
                if _is_write_or_lock_symbol(alias.name):
                    offenders.append(
                        "line {}: forbidden imported symbol {}.{}".format(
                            node.lineno, module, alias.name
                        )
                    )
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            else:
                continue
            if _is_write_or_lock_symbol(name):
                offenders.append(
                    "line {}: forbidden call {}".format(node.lineno, name)
                )
        elif isinstance(node, ast.Attribute):
            if _is_write_or_lock_symbol(node.attr):
                offenders.append(
                    "line {}: forbidden attribute {}".format(node.lineno, node.attr)
                )
        elif isinstance(node, ast.Name):
            if _is_write_or_lock_symbol(node.id):
                offenders.append(
                    "line {}: forbidden name {}".format(node.lineno, node.id)
                )
    return offenders


def _action_daemon_offenders(source: str) -> list:
    lowered = source.lower()
    offenders = []
    for token in _FORBIDDEN_ACTION_RAW_TOKENS:
        if token in lowered:
            offenders.append("source contains forbidden action token {}".format(token))
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.While):
            offenders.append("line {}: while loop".format(node.lineno))
        elif isinstance(node, ast.Await):
            offenders.append("line {}: await/async loop".format(node.lineno))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_ACTION_IMPORT_ROOTS:
                    offenders.append(
                        "line {}: forbidden daemon import {}".format(
                            node.lineno, alias.name
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root in _FORBIDDEN_ACTION_IMPORT_ROOTS:
                offenders.append(
                    "line {}: forbidden daemon import {}".format(node.lineno, module)
                )
        else:
            names = []
            if isinstance(node, ast.Name):
                names.append((node.lineno, node.id))
            elif isinstance(node, ast.Attribute):
                names.append((node.lineno, node.attr))
            elif isinstance(node, ast.arg):
                names.append((node.lineno, node.arg))
            elif isinstance(node, ast.keyword) and node.arg:
                names.append((node.lineno, node.arg))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append((node.lineno, node.name))
            for lineno, name in names:
                parts = set(_identifier_parts(name))
                if parts & _FORBIDDEN_ACTION_PART_TOKENS:
                    offenders.append(
                        "line {}: forbidden action/timer identifier {}".format(
                            lineno, name
                        )
                    )
    return offenders


def _artefact_separation_offenders(source: str) -> list:
    offenders = []
    for token in (
        "PROBE_",
        "merge_probe_results",
        "MergedStatusSnapshot",
        "status_probe",
    ):
        if token in source:
            offenders.append("source contains forbidden probe token {}".format(token))
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.alias):
            alias_name = node.asname or node.name.split(".")[-1]
            if (
                alias_name.startswith("PROBE_")
                or "probe" in alias_name.lower()
                or alias_name in ("merge_probe_results", "MergedStatusSnapshot")
            ):
                offenders.append(
                    "line {}: forbidden probe import alias {}".format(
                        getattr(node, "lineno", 0), alias_name
                    )
                )
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            else:
                modules = [node.module or ""]
            for module in modules:
                if "status_probe" in module:
                    offenders.append(
                        "line {}: forbidden status_probe import".format(node.lineno)
                    )
        elif isinstance(node, ast.ClassDef) and node.name == "AgentStatusRow":
            for stmt in node.body:
                targets = []
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    targets.append(stmt.target.id)
                elif isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        if isinstance(target, ast.Name):
                            targets.append(target.id)
                if "progress" in targets:
                    offenders.append(
                        "line {}: AgentStatusRow declares progress field".format(
                            stmt.lineno
                        )
                    )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if (
                node.value == "probe"
                or node.value.startswith("PROBE_")
                or node.value in ("merge_probe_results", "MergedStatusSnapshot", "status_probe")
            ):
                offenders.append(
                    "line {}: forbidden probe literal {!r}".format(
                        getattr(node, "lineno", 0), node.value
                    )
                )
        else:
            names = []
            if isinstance(node, ast.Name):
                names.append((node.lineno, node.id))
            elif isinstance(node, ast.Attribute):
                names.append((node.lineno, node.attr))
            elif isinstance(node, ast.arg):
                names.append((node.lineno, node.arg))
            elif isinstance(node, ast.keyword) and node.arg:
                names.append((node.lineno, node.arg))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append((node.lineno, node.name))
            for lineno, name in names:
                if "probe" in name.lower() or name.startswith("PROBE_"):
                    offenders.append(
                        "line {}: forbidden probe identifier {}".format(lineno, name)
                    )
    return offenders


def _registered_provider_names() -> frozenset:
    data = yaml.safe_load(
        (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )
    return frozenset((data.get("providers") or {}).keys())


def _provider_agnostic_offenders(source: str, provider_names: frozenset) -> list:
    lowered_names = {name.casefold() for name in provider_names}
    tree = ast.parse(source)
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in provider_names or node.value.casefold() in lowered_names:
                offenders.append(
                    "line {}: provider-name literal {!r}".format(
                        getattr(node, "lineno", 0), node.value
                    )
                )
        elif isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            left_is_provider = isinstance(node.left, ast.Name) and node.left.id == "provider"
            if left_is_provider and any(
                isinstance(op, (ast.Eq, ast.NotEq, ast.In, ast.NotIn))
                for op in node.ops
            ):
                offenders.append(
                    "line {}: provider comparison dispatch".format(node.lineno)
                )
        else:
            names = []
            if isinstance(node, ast.Name):
                names.append((node.lineno, node.id))
            elif isinstance(node, ast.Attribute):
                names.append((node.lineno, node.attr))
            elif isinstance(node, ast.arg):
                names.append((node.lineno, node.arg))
            elif isinstance(node, ast.keyword) and node.arg:
                names.append((node.lineno, node.arg))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.append((node.lineno, node.name))
            for lineno, name in names:
                if name in provider_names:
                    offenders.append(
                        "line {}: provider-name identifier {}".format(lineno, name)
                    )
    return offenders


def _populate_all_sources(root: Path) -> None:
    _write_plan(root, "mine-plan.md", _PLAN_TEXT)
    _write_session(
        root,
        "s1",
        [
            _cp(
                "task-1",
                "developer",
                "in_progress",
                timestamp=_epoch(5),
                plan_id="mine-plan",
            ),
            _cp(
                "task-2",
                "reviewer",
                "running",
                timestamp=_epoch(4),
                plan_id="mine-plan",
            ),
        ],
        updated_at=_epoch(2),
    )
    _write_progress(
        root,
        [
            _progress_event(
                "task-3",
                agent="qa-agent",
                status="running",
                ts=_iso(NOW - timedelta(minutes=3)),
                plan_id="mine-plan",
            )
        ],
    )
    handoff = root / ".meta-viz" / "checkpoint-legacy.json"
    handoff.write_text(
        json.dumps(
            {
                "session_id": "handoff-session",
                "task_summary": "resume here",
                "pending_steps": [{"task_ref": "mine-plan#task-4"}],
                "completed_steps": [],
            }
        ),
        encoding="utf-8",
    )
    _write_events(
        root,
        [
            {
                "ts": _iso(NOW - timedelta(minutes=1)),
                "event": "tool_call",
                "agent": "viz-agent",
            }
        ],
        session_id="s1",
    )


def test_read_only_digest_file_list_and_mtimes_unchanged(tmp_path):
    _populate_all_sources(tmp_path)
    before = _tree_state(tmp_path)
    assert any(entry[0].startswith(".meta-viz/") for entry in before)
    assert any(entry[1] == "dir" and entry[0] == ".meta-viz" for entry in before)

    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    for fmt in FORMATS:
        for detail in DETAILS:
            render_status(snapshot, format=fmt, detail=detail)

    after = _tree_state(tmp_path)
    assert after == before


def test_status_view_guard_covers_all_internal_modules():
    names = [path.name for path in _STATUS_VIEW_PATHS]
    assert names == sorted(names)
    assert "status_view.py" in names
    assert len(names) >= 2, names
    for required in (
        "status_view_types.py",
        "status_view_sources.py",
        "status_view_events.py",
        "status_view_collect.py",
        "status_view_render.py",
    ):
        assert required in names, required


def test_status_view_has_no_direct_write_lock_or_subprocess_apis():
    for module_name, source in _status_view_sources():
        offenders = _write_lock_offenders(source)
        assert not offenders, "{}: {}".format(module_name, "\n".join(offenders))


def test_status_view_imports_only_read_progress_api_without_own_resolver():
    all_progress_imports = set()
    for module_name, source in _status_view_sources():
        tree = ast.parse(source)
        progress_imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("progress"):
                for alias in node.names:
                    progress_imports.add(alias.name)
        assert progress_imports <= {"read_progress", "STATUSES", "STATUS_ALIASES"}, (
            module_name, progress_imports
        )
        all_progress_imports |= progress_imports
    assert "read_progress" in all_progress_imports
    assert "STATUSES" in all_progress_imports
    assert "STATUS_ALIASES" in all_progress_imports


def test_status_view_provider_agnostic_guard():
    names = _registered_provider_names()
    assert names, "provider registry must be non-empty"
    for module_name, source in _status_view_sources():
        offenders = _provider_agnostic_offenders(source, names)
        assert not offenders, "{}: {}".format(module_name, "\n".join(offenders))


def test_status_view_has_no_action_daemon_timer_or_loop():
    for module_name, source in _status_view_sources():
        offenders = _action_daemon_offenders(source)
        assert not offenders, "{}: {}".format(module_name, "\n".join(offenders))


def test_status_view_is_free_of_probe_symbols_and_progress_field():
    for module_name, source in _status_view_sources():
        offenders = _artefact_separation_offenders(source)
        assert not offenders, "{}: {}".format(module_name, "\n".join(offenders))


def test_artefact_outputs_have_no_progress_field_or_probe_source(tmp_path):
    _populate_all_sources(tmp_path)
    snapshot = collect_status(tmp_path, session_id="s1", now=NOW)
    for fmt in FORMATS:
        output = render_status(snapshot, format=fmt, detail="full")
        assert "probe" not in output.lower()
    data = json.loads(render_status(snapshot, format="json", detail="full"))
    assert "probe" not in {key.lower() for key in data["sources"]}
    assert "probe" not in data
    for row in data["rows"]:
        assert "progress" not in row
        assert all("probe" not in key.lower() for key in row)


def test_guard_helpers_detect_synthetic_violations():
    synthetic_write = "from lib.io import write_atomic\nimport subprocess\n"
    assert _write_lock_offenders(synthetic_write)
    assert _write_lock_offenders("from pathlib import Path\nPath('x').unlink()\n")
    assert _write_lock_offenders("import os\nos.remove('x')\n")
    assert _write_lock_offenders("import threading\n")
    assert _action_daemon_offenders("while True:\n    pass\n")
    assert _action_daemon_offenders("def f():\n    return sleep(1)\n")
    assert _action_daemon_offenders("x = 'SendMessage'\n")
    assert _artefact_separation_offenders("PROBE_FOO = 1\n")
    assert _artefact_separation_offenders("from lib import status_probe\n")
    names = frozenset({"Claude", "Gemini"})
    assert _provider_agnostic_offenders('def f(provider):\n    return provider == "Claude"\n', names)
    assert _provider_agnostic_offenders('x = "Gemini"\n', names)


# --- task-5: schema block agent_status (IC-5, AC-STATUS-13) -------------------

_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _schema():
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def _agent_status_schema():
    return _schema()["properties"]["agent_status"]


def _validate_agent_status(instance):
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(instance, _agent_status_schema())


def test_schema_loads_and_declares_agent_status_block():
    block = _agent_status_schema()
    assert block["type"] == "object"
    assert block["additionalProperties"] is False
    assert set(block["properties"]) == {
        "enabled",
        "cadence",
        "interval_seconds",
        "format",
        "detail",
        "liveness",
    }
    props = block["properties"]
    assert props["enabled"]["type"] == "boolean"
    assert props["cadence"]["type"] == "string"
    assert tuple(props["cadence"]["enum"]) == CADENCES
    assert props["interval_seconds"]["type"] == "integer"
    assert props["interval_seconds"]["minimum"] == 0
    assert props["format"]["type"] == "string"
    assert tuple(props["format"]["enum"]) == CONFIG_FORMATS
    assert props["detail"]["type"] == "string"
    assert tuple(props["detail"]["enum"]) == DETAILS

    liveness = props["liveness"]
    assert liveness["type"] == "object"
    assert liveness["additionalProperties"] is False
    assert set(liveness["properties"]) == {"enabled", "stall_after_minutes"}
    assert liveness["properties"]["enabled"]["type"] == "boolean"
    stall = liveness["properties"]["stall_after_minutes"]
    assert stall["type"] == ["integer", "null"]
    assert stall["minimum"] == 1


def test_schema_agent_status_has_no_nested_default_keyword():
    def walk(node, path="agent_status"):
        if isinstance(node, dict):
            assert "default" not in node, path
            for key, value in node.items():
                walk(value, "{}.{}".format(path, key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, "{}[{}]".format(path, index))

    block = _agent_status_schema()
    walk(block)
    description = block["description"]
    assert "resolve_agent_status_config" in description
    assert "status_view.py" in description
    assert "default" in description


@pytest.mark.parametrize(
    "instance",
    [
        {},
        {"enabled": True},
        {"enabled": False},
        {"cadence": "on_demand"},
        {"cadence": "event"},
        {"cadence": "interval", "interval_seconds": 0},
        {"format": "table"},
        {"format": "list"},
        {"format": "compact"},
        {"detail": "summary"},
        {"detail": "normal"},
        {"detail": "full"},
        {"liveness": {}},
        {"liveness": {"enabled": False, "stall_after_minutes": None}},
        {"liveness": {"stall_after_minutes": 1}},
        {
            "enabled": True,
            "cadence": "interval",
            "interval_seconds": 60,
            "format": "table",
            "detail": "normal",
            "liveness": {"enabled": True, "stall_after_minutes": 25},
        },
    ],
)
def test_schema_accepts_valid_agent_status_configs(instance):
    _validate_agent_status(instance)


@pytest.mark.parametrize(
    "instance",
    [
        {"unknown": True},
        {"enabled": "yes"},
        {"cadence": "hourly"},
        {"interval_seconds": -1},
        {"interval_seconds": True},
        {"format": "json"},
        {"detail": "verbose"},
        {"liveness": {"unknown": True}},
        {"liveness": {"enabled": 1}},
        {"liveness": {"stall_after_minutes": 0}},
        {"liveness": {"stall_after_minutes": -5}},
        {"liveness": {"stall_after_minutes": "10"}},
        {"liveness": {"stall_after_minutes": False}},
    ],
)
def test_schema_rejects_invalid_agent_status_configs(instance):
    jsonschema = pytest.importorskip("jsonschema")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance, _agent_status_schema())


def test_schema_defaults_do_not_materialize_agent_status():
    defaults = config_module._load_schema_defaults(_REPO_ROOT)
    assert [key for key in defaults if key.startswith("agent_status")] == []


def test_resolver_finding_for_stall_after_minutes_zero():
    cfg = resolve_agent_status_config(
        {"agent_status": {"liveness": {"stall_after_minutes": 0}}}
    )
    assert cfg.stall_after_minutes is None
    assert len(cfg.findings) == 1
    assert cfg.findings[0].startswith("agent_status.liveness.stall_after_minutes: ")
    assert cfg.findings[0].endswith("; using null")
