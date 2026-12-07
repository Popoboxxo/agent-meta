"""viz event writers (#1267) — shared writer, normalizer, hook, CLI and consumer.

Spec: docs/specs/2026-12-07-viz-event-writers-spec.md (APPROVED 2026-12-07)
Plan: docs/plans/2026-12-07-viz-event-writers-pr-a-plan.md (PR-A, Tasks 1-5)

Run: python3 -m pytest tests/test_viz_event_writers.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

from lib import viz
from lib.viz import append_event, normalize_event, write_event


def _read_events(root: Path) -> list[dict]:
    lines = (root / ".meta-viz" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


# ---------------------------------------------------------------------------
# A1 — shared writer and normalizer (Task 1)
# ---------------------------------------------------------------------------


def test_a1_append_event_writes_one_line(tmp_path):
    assert append_event(tmp_path, {"event": "agent_start", "agent": "tester"}) is True

    events = _read_events(tmp_path)
    assert len(events) == 1
    assert events[0]["event"] == "agent_start"
    assert events[0]["agent"] == "tester"
    assert events[0]["ts"]


def test_a1_append_event_keeps_given_ts(tmp_path):
    ts = "2026-01-01T00:00:00+00:00"
    assert append_event(tmp_path, {"ts": ts, "event": "agent_start", "agent": "tester"}) is True

    assert _read_events(tmp_path)[0]["ts"] == ts


def test_a1_append_event_failure_returns_false(tmp_path, capsys):
    (tmp_path / ".meta-viz").write_text("not a directory", encoding="utf-8")

    assert append_event(tmp_path, {"event": "agent_start", "agent": "tester"}) is False
    assert "Warnung: Konnte Event nicht schreiben" in capsys.readouterr().err


def test_a1_normalize_event_config_watcher_line():
    ts = "2026-01-01T00:00:00+00:00"

    assert normalize_event({
        "ts": ts,
        "type": "config-modified",
        "path": ".meta-config/project.yaml",
    }) == {
        "ts": ts,
        "event": "config_change",
        "agent": "admin-server",
        "payload": {"type": "config-modified", "path": ".meta-config/project.yaml"},
    }


def test_a1_normalize_event_conforming_passthrough():
    event = {"ts": "2026-01-01T00:00:00+00:00", "event": "agent_start", "agent": "tester"}

    assert normalize_event(event) == event


def test_a1_normalize_event_unknown_keeps_keys():
    normalized = normalize_event({"ts": "2026-01-01T00:00:00+00:00", "foo": "bar"})

    assert normalized["foo"] == "bar"
    assert normalized["event"] == ""


def test_a1_write_event_delegates(tmp_path, monkeypatch):
    calls = []

    def recorder(project_root, event, *, session_id=None, log=None):
        calls.append((project_root, event, session_id, log))
        return True

    monkeypatch.setattr(viz, "append_event", recorder)

    write_event(tmp_path, {"event": "x"}, session_id="s1")

    assert calls == [(tmp_path, {"event": "x"}, "s1", None)]
