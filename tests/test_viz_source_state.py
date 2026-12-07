"""T10 (#1479): the resolved viz event source on ``/api/state``.

AC-1479.9: a WSGI call returns a top-level ``source`` block; without
``.meta-viz/viz-source.json`` it is ``resolved: false`` with every other field
``null`` (HTTP 200, ``agents == {}``); with the artefact the resolved values
are passed through and ``best_effort`` is derived from ``effective``.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _viz_report_server import (  # noqa: E402
    http_json,
    viz_report_server,
    write_source_artefact,
)

pytestmark = pytest.mark.enable_socket

_SOURCE_FIELDS = (
    "configured",
    "effective",
    "degraded",
    "reason",
    "best_effort",
    "resolved",
)


def test_t10_api_state_source_block(tmp_path):
    """AC-1479.9: no artefact -> resolved false, all other fields null, 200."""
    with viz_report_server(tmp_path) as base:
        status, state = http_json(f"{base}/api/state")
    assert status == 200
    assert state["agents"] == {}
    assert set(state["source"]) == set(_SOURCE_FIELDS)
    assert state["source"] == {
        "configured": None,
        "effective": None,
        "degraded": None,
        "reason": None,
        "best_effort": None,
        "resolved": False,
    }


def test_t10_api_state_source_degraded_is_best_effort(tmp_path):
    """AC-1479.9: degraded hook artefact surfaces as mcp + best_effort."""
    with viz_report_server(tmp_path) as base:
        write_source_artefact(
            tmp_path,
            configured="hook",
            effective="mcp",
            degraded=True,
            reason="provider-without-hook-protocol",
        )
        status, state = http_json(f"{base}/api/state")
    assert status == 200
    assert state["source"] == {
        "configured": "hook",
        "effective": "mcp",
        "degraded": True,
        "reason": "provider-without-hook-protocol",
        "best_effort": True,
        "resolved": True,
    }


def test_t10_api_state_source_hook_is_not_best_effort(tmp_path):
    """AC-1479.9 / D2: a deployed hook is not best-effort."""
    with viz_report_server(tmp_path) as base:
        write_source_artefact(
            tmp_path, configured="hook", effective="hook", degraded=False,
        )
        _status, state = http_json(f"{base}/api/state")
    assert state["source"]["resolved"] is True
    assert state["source"]["degraded"] is False
    assert state["source"]["best_effort"] is False


def test_t10_api_state_source_corrupt_artefact(tmp_path):
    """AC-1479.9: unreadable artefact degrades to resolved false, never a 500."""
    with viz_report_server(tmp_path) as base:
        target = tmp_path / ".meta-viz" / "viz-source.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text('{"schema_version": 1, "configured": ', encoding="utf-8")
        status, state = http_json(f"{base}/api/state")
    assert status == 200
    assert state["source"]["resolved"] is False
    assert all(state["source"][field] is None for field in _SOURCE_FIELDS if field != "resolved")
