"""IC-5: pure rendering of progress events (table, bar, text).

The renderer is provider-agnostic and side-effect free: it never detects the
client, never emits HTML or ANSI and only ever shows the allowlisted event
fields. ``render_bar`` is the opt-in bracket bar; ``render_progress`` degrades
to ``""`` for an empty event list or ``style="off"`` (AC-1357.7/8/9).
"""
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import config as config_module  # noqa: E402
from lib.progress import DEFAULT_COLUMNS, STYLES, ProgressEvent  # noqa: E402
from lib.progress import merge_sources, render_bar, render_progress  # noqa: E402
from lib.progress import resolve_display_config  # noqa: E402

_STYLES = ("auto", "bar", "table", "text", "off")
_SCHEMA_PATH = REPO_ROOT / "config" / "project-config.schema.json"


def _projection():
    """The three AC-5 plan projections: 4/4, 2/4 and 0/2 checkboxes."""
    return [
        ProgressEvent(
            task_id="task-1", plan_id="p", title="Alpha",
            step=4, total=4, status="done", source="plan",
        ),
        ProgressEvent(
            task_id="task-2", plan_id="p", title="Beta",
            step=2, total=4, status="running", source="plan",
        ),
        ProgressEvent(
            task_id="task-3", plan_id="p", title="Gamma",
            step=0, total=2, status="pending", source="plan",
        ),
    ]


def test_render_empty_events_is_empty_for_all_styles():
    for style in _STYLES:
        assert render_progress([], style=style) == ""
    assert render_progress([], style="does-not-exist") == ""


def test_auto_style_header_and_default_columns():
    output = render_progress(_projection(), style="auto")
    assert output.splitlines()[0] == "**Progress: 60% (6/10)**"
    assert "Task | Agent | System scope & impact | Status | Progress" in output

    explicit = [
        ProgressEvent(task_id="task-2", plan_id="p", step=3, total=4,
                      status="running")
    ]
    merged = merge_sources(explicit, _projection())
    overridden = render_progress(merged, style="auto")
    assert overridden.splitlines()[0] == "**Progress: 70% (7/10)**"


def test_auto_style_never_contains_a_bar():
    for style in ("auto", "table", "text"):
        output = render_progress(_projection(), style=style)
        assert "█" not in output
        assert "░" not in output


def test_bar_style_contains_bar_without_suffix():
    output = render_progress(_projection(), style="bar")
    assert render_bar(60) in output
    assert render_bar(60).endswith("]")
    assert "%" not in render_bar(60)


def test_bar_style_without_show_percent_has_no_suffix():
    output = render_progress(_projection(), style="bar", show_percent=False)
    bar_lines = [line for line in output.splitlines() if line.startswith("[")]
    assert bar_lines == [render_bar(60)]
    assert "**Progress:" not in output


def test_text_style_one_line_per_task_and_total():
    events = [
        ProgressEvent(
            task_id="task-1", title="Alpha", status="done", step=4, total=4,
            scope="Auth subsystem", impact="login flow",
        ),
        ProgressEvent(
            task_id="task-2", title="Beta", status="running", step=2, total=4,
        ),
    ]
    lines = render_progress(events, style="text").splitlines()
    assert lines == [
        "- Alpha [done] 100% — Auth subsystem (impact: login flow)",
        "- Beta [running] 50%",
        "- total: 75% (6/8)",
    ]


def test_off_style_is_empty():
    assert render_progress(_projection(), style="off") == ""


def test_cell_sanitization_pipe_newline_truncate_placeholder():
    events = [
        ProgressEvent(task_id="task-1", scope="a|b", impact="a\nb"),
        ProgressEvent(task_id="task-2", scope="x" * 200),
        ProgressEvent(task_id="task-3"),
    ]
    output = render_progress(events, style="auto")
    assert "a\\|b (impact: a b)" in output
    assert "x" * 120 in output
    assert "x" * 121 not in output
    assert "| task-3 | — | — | running | — |" in output


def test_no_env_identifiers_and_db_host_columns_are_dropped():
    events = [
        ProgressEvent(
            task_id="task-1", agent="developer", scope="Auth subsystem",
            impact="login flow", step=1, total=2,
        )
    ]
    output = render_progress(
        events,
        style="auto",
        columns=("task", "agent", "scope", "status", "progress",
                 "db", "host", "port", "path"),
    )
    for pattern in (r"reqogniloom_", r"localhost", r":54[0-9][0-9]",
                    r"/home/", r"C:\\", r"https?://"):
        assert re.search(pattern, output) is None, pattern
    assert "| Task | Agent | System scope & impact | Status | Progress |" in output


def test_scope_cell_appends_impact():
    events = [
        ProgressEvent(task_id="task-1", scope="Auth subsystem",
                      impact="login flow"),
        ProgressEvent(task_id="task-2", scope="Auth subsystem"),
    ]
    output = render_progress(events, style="auto")
    assert "Auth subsystem (impact: login flow)" in output
    assert "| Auth subsystem |" in output


def test_render_bar_width_and_block_characters():
    assert render_bar(0) == "[" + "░" * 20 + "]"
    assert render_bar(60) == "[████████████░░░░░░░░]"
    assert render_bar(100) == "[" + "█" * 20 + "]"
    assert render_bar(0, width=5) == "[░░░░░]"
    assert render_bar(150) == render_bar(100)


# ---------------------------------------------------------------------------
# IC-6: display-config resolver and schema
# ---------------------------------------------------------------------------


def _schema_display():
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema["properties"]["progress"]["properties"]["display"]


def test_display_config_defaults():
    resolved = resolve_display_config({})
    assert resolved.enabled is True
    assert resolved.style == "auto"
    assert resolved.show_percent is True
    assert resolved.update_interval_seconds == 15
    assert resolved.columns == DEFAULT_COLUMNS
    assert resolved.findings == ()


def test_display_config_normalizes_bogus_values():
    resolved = resolve_display_config(
        {"progress": {"display": {
            "style": "bogus",
            "enabled": "yes",
            "table": {"columns": ["task", "db"]},
        }}}
    )
    assert resolved.style == "auto"
    assert resolved.enabled is True
    assert resolved.columns == ("task",)
    assert len(resolved.findings) == 3
    assert all(finding.startswith("progress.display.") for finding in resolved.findings)


def test_display_config_filters_unknown_columns_one_finding_each():
    resolved = resolve_display_config(
        {"progress": {"display": {
            "table": {"columns": ["task", "db", "host", "task"]},
        }}}
    )
    assert resolved.columns == ("task",)
    column_findings = [f for f in resolved.findings if "table.columns" in f]
    assert len(column_findings) == 2


def test_schema_declares_progress_display_block():
    display = _schema_display()
    assert display["additionalProperties"] is False
    assert display["properties"]["table"]["additionalProperties"] is False
    assert tuple(display["properties"]["style"]["enum"]) == STYLES


def test_schema_rejects_unknown_display_key():
    display = _schema_display()
    assert set(display["properties"]) == {
        "enabled",
        "style",
        "show-percent",
        "update-interval-seconds",
        "table",
    }


def test_schema_defaults_do_not_materialize_progress_display():
    defaults = config_module._load_schema_defaults(REPO_ROOT)
    assert [key for key in defaults if key.startswith("progress.display")] == []
