"""Integrity guards for the shard-balance baselines (#1362).

Two measurement artifacts feed the CI splits:

- ``.test_durations`` -- the full 3.12 suite; consumed by the ``test`` job's
  remainder split (``--durations-path=.test_durations``).
- ``.test_durations-3.9`` -- pool-scoped 3.9 run over the 26 modules of the
  ``subprocess-shard`` pool; consumed only by the 3.9 least-duration split.
  Optional: without it the 3.9 leg falls back to the static module groups.

These guards keep both structurally usable: valid JSON maps of finite,
non-negative durations whose file prefixes still exist in the suite, produced
by a CI run with ``--store-durations --clean-durations``. Freshness stays a
documented maintenance duty (tests/README.md), not a gate: a stale entry only
mis-weights the split.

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
_FULL_DURATIONS = _REPO_ROOT / ".test_durations"
_POOL_DURATIONS = _REPO_ROOT / ".test_durations-3.9"
_WORKFLOW_PATH = _REPO_ROOT / ".github" / "workflows" / "orchestration-test.yml"

if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.io import yaml_safe_load  # noqa: E402


def _workflow() -> dict:
    return yaml_safe_load(_WORKFLOW_PATH.read_text(encoding="utf-8"))


def _load(path: Path) -> dict[str, float]:
    assert path.is_file(), (
        f"{path.name} is missing -- its CI split silently falls back"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and data, f"{path.name} must be a non-empty JSON map"
    return data


def _pool_modules() -> set[str]:
    """The 26 modules of the 3.9 subprocess pool (19 subprocess + 9 TOML)."""
    env = _workflow()["env"]
    modules: list[str] = []
    for key in (
        "SUBPROCESS_SHARD_1",
        "SUBPROCESS_SHARD_2",
        "SUBPROCESS_SHARD_3",
        "TOML_BOUNDARY_MODULES",
    ):
        modules.extend(env[key].split())
    return set(modules)


@pytest.fixture(
    scope="module",
    params=[_FULL_DURATIONS, _POOL_DURATIONS],
    ids=["full-3.12", "pool-3.9"],
)
def durations(request: pytest.FixtureRequest) -> tuple[Path, dict[str, float]]:
    path: Path = request.param
    if path == _POOL_DURATIONS and not path.is_file():
        pytest.skip(
            ".test_durations-3.9 not committed yet -- refresh with the "
            "refresh-durations dispatch, scope=subprocess-39"
        )
    return path, _load(path)


def test_entries_are_finite_non_negative_durations(
    durations: tuple[Path, dict[str, float]],
) -> None:
    _path, data = durations
    for key, seconds in data.items():
        assert isinstance(key, str) and key.strip(), f"empty duration key: {key!r}"
        assert isinstance(seconds, (int, float)) and not isinstance(seconds, bool), key
        assert math.isfinite(seconds) and seconds >= 0, (key, seconds)


def test_entries_point_into_the_test_tree(
    durations: tuple[Path, dict[str, float]],
) -> None:
    _path, data = durations
    files = {key.split("::", 1)[0] for key in data}
    outside = sorted(f for f in files if not f.startswith("tests/"))
    assert not outside, (
        f"{_path.name} entries outside tests/ cannot come from the refresh run "
        f"(pytest tests/): {outside}"
    )


def test_no_entry_points_at_a_deleted_test_file(
    durations: tuple[Path, dict[str, float]],
) -> None:
    _path, data = durations
    files = {key.split("::", 1)[0] for key in data}
    missing = sorted(f for f in files if not (_REPO_ROOT / f).is_file())
    assert not missing, (
        f"stale {_path.name} entries (file no longer exists): {missing} -- "
        "refresh with the refresh-durations workflow dispatch"
    )


def test_pool_baseline_stays_inside_the_subprocess_pool() -> None:
    """Pool-scoped means pool-scoped: no foreign files, no unweighted module."""
    if not _POOL_DURATIONS.is_file():
        pytest.skip(".test_durations-3.9 not committed yet")
    files = {key.split("::", 1)[0] for key in _load(_POOL_DURATIONS)}
    pool = _pool_modules()
    outside = sorted(files - pool)
    assert not outside, (
        ".test_durations-3.9 is pool-scoped and must only contain the "
        f"subprocess-shard pool modules; found: {outside}"
    )
    missing = sorted(pool - files)
    assert not missing, (
        "pool modules without a 3.9 duration entry get the average duration in "
        f"the 3.9 split: {missing}"
    )


def test_refresh_jobs_store_cleaned_baselines() -> None:
    """The producer contract: cleaned, slow-inclusive, at the consumed paths."""
    steps = _workflow()["jobs"]["refresh-durations"]["steps"]
    runs = [step.get("run", "") for step in steps]

    def find(flag: str) -> str:
        match = next((run for run in runs if flag in run.split()), None)
        assert match is not None, f"refresh-durations no longer stores {flag}"
        return match

    full = find("--durations-path=.test_durations")
    assert "--clean-durations" in full, (
        "the refresh must clean stale entries, otherwise the committed "
        "baseline keeps weights for tests that no longer exist"
    )
    assert "--run-slow" in full, "the refresh must record slow tests too"

    pool = find("--durations-path=.test_durations-3.9")
    assert "--clean-durations" in pool, (
        "the 3.9 refresh must clean stale entries, otherwise the pool "
        "baseline keeps weights for tests that no longer exist"
    )
    assert "--run-slow" in pool, "the 3.9 refresh must record slow tests too"
