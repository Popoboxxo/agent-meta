"""Integrity guards for the shard-balance baseline ``.test_durations`` (#1362).

The baseline is a measurement artifact consumed by the CI remainder split
(``--durations-path=.test_durations --splitting-algorithm=least_duration``).
These guards keep it structurally usable: a valid JSON map of finite,
non-negative durations whose file prefixes still exist in the suite, produced
by a full, cleaned CI run. Freshness stays a documented maintenance duty
(tests/README.md), not a gate: a stale entry only mis-weights the split.

Run: python3 -m pytest -q tests/test_test_durations_baseline.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
_DURATIONS_PATH = _REPO_ROOT / ".test_durations"
_WORKFLOW_PATH = _REPO_ROOT / ".github" / "workflows" / "orchestration-test.yml"

if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.io import yaml_safe_load  # noqa: E402


@pytest.fixture(scope="module")
def durations() -> dict[str, float]:
    assert _DURATIONS_PATH.is_file(), (
        ".test_durations is missing -- the CI remainder split silently falls "
        "back to the count split"
    )
    data = json.loads(_DURATIONS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data, "baseline must be a non-empty JSON map"
    return data


def test_entries_are_finite_non_negative_durations(durations: dict[str, float]) -> None:
    for key, seconds in durations.items():
        assert isinstance(key, str) and key.strip(), f"empty duration key: {key!r}"
        assert isinstance(seconds, (int, float)) and not isinstance(seconds, bool), key
        assert math.isfinite(seconds) and seconds >= 0, (key, seconds)


def test_entries_point_into_the_test_tree(durations: dict[str, float]) -> None:
    files = {key.split("::", 1)[0] for key in durations}
    outside = sorted(f for f in files if not f.startswith("tests/"))
    assert not outside, (
        "baseline entries outside tests/ cannot come from the refresh run "
        f"(pytest tests/): {outside}"
    )


def test_no_entry_points_at_a_deleted_test_file(durations: dict[str, float]) -> None:
    files = {key.split("::", 1)[0] for key in durations}
    missing = sorted(f for f in files if not (_REPO_ROOT / f).is_file())
    assert not missing, (
        "stale .test_durations entries (file no longer exists): "
        f"{missing} -- refresh with the refresh-durations workflow dispatch"
    )


def test_refresh_job_stores_a_cleaned_full_baseline() -> None:
    """The producer contract: a full run, cleaned, at the consumed path."""
    workflow = yaml_safe_load(_WORKFLOW_PATH.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["refresh-durations"]["steps"]
    refresh = next(
        (step.get("run", "") for step in steps if "--store-durations" in step.get("run", "")),
        None,
    )
    assert refresh is not None, "refresh-durations no longer stores durations"
    assert "--durations-path=.test_durations" in refresh
    assert "--clean-durations" in refresh, (
        "the refresh must clean stale entries, otherwise the committed "
        "baseline keeps weights for tests that no longer exist"
    )
    assert "--run-slow" in refresh, "the refresh must record slow tests too"
