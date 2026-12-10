"""IC-1: the metadata-only ProgressEvent record and its allowlist.

The record is the only thing that ever reaches the progress store, so these
tests pin the two safety properties from AC-1357.1: unknown keys are dropped on
read, and ``to_dict`` emits exactly the declared allowlist. Tolerant parsing
(missing/empty task id, truncation, numeric clamping, status aliases) is pinned
per field so a regression fails locally instead of silently widening the store.
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lib.progress as progress  # noqa: E402
from lib.progress import (  # noqa: E402
    MAX_ARTIFACTS,
    MAX_FIELD_CHARS,
    ProgressEvent,
    effective_percent,
    event_units,
    normalize_status,
    overall_percent,
    totals,
    validate_event,
)

_ALLOWLIST_FIELDS = {
    "task_id",
    "plan_id",
    "title",
    "phase",
    "step",
    "total",
    "unit",
    "status",
    "percent",
    "scope",
    "impact",
    "details",
    "artifacts",
    "eta",
    "agent",
    "source",
    "ts",
}


def test_from_dict_drops_unknown_keys():
    raw = {
        "task_id": "task-1",
        "status": "running",
        "prompt": "secret prompt",
        "db_name": "reqogniloom_db",
        "host": "localhost",
        "file_content": "top secret",
    }
    event = ProgressEvent.from_dict(raw)
    assert event is not None
    emitted = event.to_dict()
    for forbidden in ("prompt", "db_name", "host", "file_content"):
        assert forbidden not in emitted


def test_from_dict_missing_or_empty_task_id_is_none():
    for raw in ({}, {"task_id": ""}, {"task_id": "   "}, {"task_id": None}):
        assert ProgressEvent.from_dict(raw) is None


def test_to_dict_emits_exactly_the_allowlist():
    event = ProgressEvent.from_dict({"task_id": "task-1"})
    assert event is not None
    assert set(event.to_dict()) == _ALLOWLIST_FIELDS


def test_normalize_status_aliases_and_unknown():
    assert normalize_status("in_progress") == "running"
    assert normalize_status("completed") == "done"
    assert normalize_status("timeout") == "failed"
    assert normalize_status("in-progress") == "running"
    assert normalize_status("bogus") == "running"
    assert normalize_status("DONE") == "done"
    assert normalize_status(" pending ") == "pending"


def test_key_uses_make_task_ref(monkeypatch):
    seen = []
    real = progress.make_task_ref

    def spy(plan_id, task_id):
        seen.append((plan_id, task_id))
        return real(plan_id, task_id)

    monkeypatch.setattr(progress, "make_task_ref", spy)
    assert ProgressEvent(task_id="task-2", plan_id="plan-x").key() == "plan-x#task-2"
    assert ProgressEvent(task_id="task-2").key() == "task-2"
    assert seen == [("plan-x", "task-2"), (None, "task-2")]


def test_from_dict_truncates_strings_and_artifacts():
    raw = {
        "task_id": "task-1",
        "title": "t" * (MAX_FIELD_CHARS + 100),
        "scope": "s" * (MAX_FIELD_CHARS + 1),
        "artifacts": ["a{0}".format(i) for i in range(MAX_ARTIFACTS + 5)],
    }
    event = ProgressEvent.from_dict(raw)
    assert event is not None
    assert len(event.title) == MAX_FIELD_CHARS
    assert len(event.scope) == MAX_FIELD_CHARS
    assert len(event.artifacts) == MAX_ARTIFACTS
    assert all(len(item) <= MAX_FIELD_CHARS for item in event.artifacts)


def test_from_dict_clamps_numeric_fields():
    event = ProgressEvent.from_dict(
        {"task_id": "task-1", "percent": 150, "step": -3, "total": 4}
    )
    assert event is not None
    assert event.percent == 100
    assert event.step == 0
    assert event.total == 4

    low = ProgressEvent.from_dict({"task_id": "task-1", "percent": -20})
    assert low is not None and low.percent == 0

    invalid = ProgressEvent.from_dict({"task_id": "task-1", "percent": "nan"})
    assert invalid is not None and invalid.percent is None


def test_ts_is_kept_as_isoformat_string():
    stamp = "2026-12-09T12:00:00.123456+00:00"
    event = ProgressEvent.from_dict({"task_id": "task-1", "ts": stamp})
    assert event is not None
    assert event.ts == stamp
    assert event.to_dict()["ts"] == stamp
    assert ProgressEvent(task_id="task-1").ts == ""


# --- IC-2: metrics -----------------------------------------------------------


def test_effective_percent_explicit_clamped():
    assert effective_percent(ProgressEvent(task_id="t", percent=150)) == 100
    assert effective_percent(ProgressEvent(task_id="t", percent=-5)) == 0
    assert effective_percent(ProgressEvent(task_id="t", percent=0)) == 0
    # an explicit percent wins over step/total
    assert effective_percent(ProgressEvent(task_id="t", percent=10, step=3, total=4)) == 10


def test_effective_percent_from_step_total():
    assert effective_percent(ProgressEvent(task_id="t", step=3, total=4)) == 75
    assert effective_percent(ProgressEvent(task_id="t", total=4)) == 0  # step defaults to 0
    assert effective_percent(ProgressEvent(task_id="t", step=3, total=0)) is None  # running
    assert effective_percent(
        ProgressEvent(task_id="t", step=3, total=0, status="pending")
    ) == 0


def test_effective_percent_status_fallback():
    assert effective_percent(ProgressEvent(task_id="t", status="done")) == 100
    assert effective_percent(ProgressEvent(task_id="t", status="running")) is None
    for status in ("pending", "blocked", "failed"):
        assert effective_percent(ProgressEvent(task_id="t", status=status)) == 0


def test_event_units():
    assert event_units(ProgressEvent(task_id="t", total=4)) == 4
    assert event_units(ProgressEvent(task_id="t", percent=50)) == 100
    assert event_units(ProgressEvent(task_id="t", status="running")) == 0
    assert event_units(ProgressEvent(task_id="t", status="done")) == 100


def test_totals_and_overall_percent_checkbox_weighted():
    events = [
        ProgressEvent(task_id="task-1", step=4, total=4),
        ProgressEvent(task_id="task-2", step=2, total=4),
        ProgressEvent(task_id="task-3", step=0, total=2),
    ]
    assert totals(events) == (6, 10)
    assert overall_percent(events) == 60


def test_overall_percent_zero_units():
    assert overall_percent([]) == 0
    assert overall_percent([ProgressEvent(task_id="t", status="running")]) == 0


def test_validate_event_findings():
    assert validate_event(ProgressEvent(task_id="", status="running")) == ["task_id-empty"]
    assert validate_event(ProgressEvent(task_id="t", status="bogus")) == ["status-unknown"]
    assert validate_event(ProgressEvent(task_id="t", percent=150)) == ["percent-out-of-range"]
    assert validate_event(ProgressEvent(task_id="t", step=5, total=2)) == ["step-gt-total"]
    assert validate_event(
        ProgressEvent(task_id="t", title="x" * (MAX_FIELD_CHARS + 1))
    ) == ["field-too-long"]
    assert validate_event(ProgressEvent(task_id="t", step=1, total=2, percent=50)) == []
