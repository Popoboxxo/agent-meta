"""Slow-tier registry and pytest wiring for measured slow tests (issue #1362).

Purpose: keep the default local pytest run fast. Tests whose MEASURED
duration exceeds 60 s are skipped unless ``--run-slow`` is passed; CI always
passes ``--run-slow``, so no CI job loses slow tests.

Selection rule: only tests with a MEASURED duration > 60 s are slow, never
guessed; no per-test measurement is recorded yet. Heavy-fixture cost is
module-scoped setup (40-260 s per module, attributed to a module's first
test), so a per-test measurement on a bounded selection decides -- populating
the registry from such a measurement is a follow-up. ``.test_durations`` is
NOT the source: it covers only the remainder split (the heavy-fixture and
subprocess-shard modules are excluded from it), so it cannot see the slowest
tests -- its largest entry on the 2026-12-08 baseline is 32.75 s
(``tests/test_tmp_sink_pin_integration.py::
test_dry_run_validate_under_pin_exits_zero``).

How to extend: measure a bounded selection with
``python3 -m pytest <selection> --durations=0``, then add one entry to
``SLOW_TEST_NODEIDS`` plus one matching line to ``SLOW_TIER_INVENTORY``
(test id, measured seconds, run reference) and document the measurement in
the PR (AC-1362.9).

An entry may be a module path (``tests/test_x.py``), a test id
(``tests/test_x.py::test_y``, which matches every parameterization of that
test) or a full exact nodeid (``tests/test_x.py::test_y[case-1]``). A partial
parameter prefix (``tests/test_x.py::test_y[case``) is not supported.
"""
from __future__ import annotations

from typing import Iterable

import pytest

#: Marker name registered in ``tests/conftest.py``.
SLOW_MARKER_NAME = "slow"

#: CLI switch that lifts the skip; the only switch that does (``-m slow``
#: alone does not).
RUN_SLOW_OPTION = "--run-slow"

#: Exact skip reason; asserted by the tests and documented in tests/README.md.
SLOW_SKIP_REASON = "slow test: run with --run-slow"

#: Opt-in registry of slow tests. Empty today because no per-test measurement
#: is recorded yet (see the module docstring for the heavy-fixture caveat).
#: Never add an entry without a measurement.
SLOW_TEST_NODEIDS: tuple[str, ...] = ()

#: Inventory for the registry: ``(test id, measured seconds, run reference)``.
#: Must stay 1:1 with ``SLOW_TEST_NODEIDS`` (same order).
SLOW_TIER_INVENTORY: tuple[tuple[str, float, str], ...] = ()


def matches_entry(nodeid: str, entry: str) -> bool:
    """True when ``entry`` matches ``nodeid`` exactly or as a bounded prefix.

    A prefix only matches when the next character is a test-id boundary
    (``:`` for a test under a module, ``[`` for a parameter under a test):
    ``tests/test_x.py`` matches ``tests/test_x.py::test_a`` but
    ``tests/test_x.py::test_a`` must not match ``tests/test_x.py::test_ab``.
    """
    if nodeid == entry:
        return True
    if not nodeid.startswith(entry):
        return False
    boundary = nodeid[len(entry):len(entry) + 1]
    return boundary in (":", "[")


def is_slow(item) -> bool:
    """True when ``item`` carries the slow marker or matches the registry.

    ``SLOW_TEST_NODEIDS`` is read at call time, so tests can monkeypatch it.
    """
    if SLOW_MARKER_NAME in item.keywords:
        return True
    return any(matches_entry(item.nodeid, entry) for entry in SLOW_TEST_NODEIDS)


def apply_slow_tier(items: Iterable, *, run_slow: bool) -> None:
    """Mark slow items and skip them unless ``run_slow`` is set.

    Skipping (not deselecting) keeps the collected count visible in the
    summary, which is the AC-1362.6 contract.
    """
    for item in items:
        if not is_slow(item):
            continue
        item.add_marker(pytest.mark.slow)
        if not run_slow:
            item.add_marker(pytest.mark.skip(reason=SLOW_SKIP_REASON))


def register_slow_marker(config) -> None:
    """Register the ``slow`` marker so it never warns as unknown."""
    config.addinivalue_line(
        "markers",
        "slow: measured duration > 60 s; skipped unless --run-slow (issue #1362)",
    )
