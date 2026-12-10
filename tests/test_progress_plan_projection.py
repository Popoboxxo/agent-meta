"""IC-4: plan projection and source merge for progress events.

``plan_progress`` projects a plan's per-task checkbox ledger into progress
events (read-only, AC-1357.5); ``merge_sources`` combines explicit store events
with that projection (override by key, natural sort, AC-1357.6).
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.plan_identity import derive_plan_id  # noqa: E402
from lib.progress import ProgressEvent, effective_percent, plan_progress  # noqa: E402
from lib.progress import merge_sources  # noqa: E402

_PLAN_TEXT = """# Demo Implementation Plan

### Task 1: Alpha
- [x] a
- [x] b
- [x] c
- [x] d

### Task 2: Beta
- [x] a
- [x] b
- [ ] c
- [ ] d

### Task 3: Gamma
- [ ] a
- [ ] b
"""


def _plan(tmp_path: Path, text: str = _PLAN_TEXT) -> Path:
    path = tmp_path / "2026-12-09-demo-plan.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_plan_progress_three_tasks_statuses_and_counts(tmp_path):
    path = _plan(tmp_path)
    events = plan_progress(path)
    assert [
        (event.task_id, event.status, event.step, event.total) for event in events
    ] == [
        ("task-1", "done", 4, 4),
        ("task-2", "running", 2, 4),
        ("task-3", "pending", 0, 2),
    ]
    assert all(event.source == "plan" for event in events)
    assert all(event.ts == "" for event in events)
    assert all(event.plan_id == derive_plan_id(path) for event in events)


def test_plan_progress_title_from_task_header(tmp_path):
    events = plan_progress(_plan(tmp_path))
    assert [event.title for event in events] == ["Alpha", "Beta", "Gamma"]


def test_plan_progress_missing_plan_is_empty(tmp_path):
    assert plan_progress(tmp_path / "does-not-exist.md") == []


def test_plan_progress_does_not_modify_the_plan(tmp_path):
    path = _plan(tmp_path)
    before = path.read_bytes()
    plan_progress(path)
    assert path.read_bytes() == before


def test_merge_sources_explicit_overrides_projection():
    projected = [
        ProgressEvent(
            task_id="task-2", plan_id="p", step=1, total=2,
            status="running", source="plan",
        )
    ]
    explicit = [
        ProgressEvent(task_id="task-2", plan_id="p", percent=75, status="running")
    ]
    merged = merge_sources(explicit, projected)
    assert len(merged) == 1
    assert merged[0].key() == "p#task-2"
    assert effective_percent(merged[0]) == 75


def test_merge_sources_without_plan_id_keeps_second_row():
    projected = [
        ProgressEvent(
            task_id="task-2", plan_id="p", step=1, total=2,
            status="running", source="plan",
        )
    ]
    explicit = [ProgressEvent(task_id="task-2", percent=75)]
    merged = merge_sources(explicit, projected)
    assert [event.key() for event in merged] == ["p#task-2", "task-2"]


def test_merge_sources_natural_sort():
    explicit = [
        ProgressEvent(task_id="task-10"),
        ProgressEvent(task_id="task-2"),
    ]
    merged = merge_sources(explicit, [])
    assert [event.task_id for event in merged] == ["task-2", "task-10"]
