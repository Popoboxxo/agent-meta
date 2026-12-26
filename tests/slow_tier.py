"""Slow-tier registry and pytest wiring for measured slow tests (issue #1362).

Purpose: keep the default local pytest run fast. Tests whose MEASURED
duration exceeds 60 s are skipped unless ``--run-slow`` is passed; CI always
passes ``--run-slow``, so no CI job loses slow tests.

Selection rule: only tests with a MEASURED duration > 60 s are slow, never
guessed. Heavy-fixture cost is module-scoped setup (40-260 s per module,
attributed to a module's first test), so the registry lists measured
per-test durations from ``pytest --durations=0`` on a bounded selection --
not fixture-setup entries, whose skip would save nothing because the
remaining tests of the module still build the fixture. ``.test_durations`` is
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

#: Opt-in registry of slow tests, measured 2026-12-26 with ``--durations=0``
#: (serial, CPython 3.13; see ``SLOW_TIER_INVENTORY``). Entries are test ids
#: without parameter suffix, so every parameterization of that test counts.
#: Never add an entry without a measurement; fixture-setup-only slow nodes
#: stay out (see the module docstring).
SLOW_TEST_NODEIDS: tuple[str, ...] = (
    "tests/test_gemini_dispatch_tool.py::test_validate_prints_hint_for_materialized_gemini_cli",
    "tests/test_cli_smoke_multi_provider.py::test_deactivate_and_reactivate_provider",
    "tests/test_cli_smoke_multi_provider.py::test_repeat_sync_is_idempotent",
    "tests/test_cli_smoke_multi_provider.py::test_validate_extension_drift_warns_and_strict_fails",
)

#: Inventory for the registry: ``(test id, measured seconds, run reference)``.
#: Must stay 1:1 with ``SLOW_TEST_NODEIDS`` (same order). Only modules that sit
#: in an explicit CI slice belong here (``tests/test_slow_tier.py`` guards it);
#: ``tests/test_foreign_frontmatter_key_check.py::test_validate_cli_end_to_end``
#: (78.72 s) is still in the remainder split and stays unregistered until that
#: module moves into a slice.
SLOW_TIER_INVENTORY: tuple[tuple[str, float, str], ...] = (
    (
        "tests/test_gemini_dispatch_tool.py::test_validate_prints_hint_for_materialized_gemini_cli",
        85.87,
        "QA 2026-12-26: pytest --durations=0, seriell, CPython 3.13 (70 Tests, 1228 s)",
    ),
    (
        "tests/test_cli_smoke_multi_provider.py::test_deactivate_and_reactivate_provider",
        84.64,
        "QA 2026-12-26: pytest --durations=0, seriell, CPython 3.13 (70 Tests, 1228 s)",
    ),
    (
        "tests/test_cli_smoke_multi_provider.py::test_repeat_sync_is_idempotent",
        81.35,
        "QA 2026-12-26: pytest --durations=0, seriell, CPython 3.13 (70 Tests, 1228 s)",
    ),
    (
        "tests/test_cli_smoke_multi_provider.py::test_validate_extension_drift_warns_and_strict_fails",
        77.22,
        "QA 2026-12-26: pytest --durations=0, seriell, CPython 3.13 (70 Tests, 1228 s; max of 77.22/72.71)",
    ),
)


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
