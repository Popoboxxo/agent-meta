# Test-Suite Slow Tier (#1362) — Spec

> Status: APPROVED (2026-12-09)
> Issue: [#1362](https://github.com/Popoboxxo/agent-meta/issues/1362) (Epic) · Parent spec: Test-Suite-Speedups (#1362), Slice B (`IC-1362-2`, `AC-1362.6`–`AC-1362.10`)
> Klassifikation: **M / Bounded** (9 Dateien: `tests/slow_tier.py`, `tests/conftest.py`, `tests/test_slow_tier.py`, `.github/workflows/orchestration-test.yml`, `tests/README.md`, dieser Spec + `docs/INDEX.md`, plus 2 incidentelle Test-Anpassungen: `tests/test_basetemp_guard.py` (Fake-Config-Surface) und `tests/test_shared_skills_wiring.py` (Docstring))
> Nicht in diesem Dokument: Implementierung, Testcode, Plan, Commits, Branch.

## Problem / Goal / Non-Goals

### Problem

The pytest suite has no slow tier: a test that takes minutes cannot be marked
without either deselecting it (the collected count disappears) or inventing an
unregistered marker. CI must keep running every test; only the default local
run should stay fast.

### Goal

An opt-in slow tier for pytest:

- a `slow` marker plus `--run-slow` switch, registered in `tests/conftest.py`;
- without `--run-slow`, slow items are **skipped** with the exact reason
  `slow test: run with --run-slow` (not deselected, so the collected count
  stays visible);
- with `--run-slow`, slow items run normally;
- every pytest call in `.github/workflows/orchestration-test.yml` passes
  `--run-slow`, so no CI job loses slow tests.

### Non-Goals

- No test is deselected from CI; coverage stays complete.
- No new dependency.
- No change to `.test_durations` (Slice A, merged): it stays the shard-balance
  baseline for the remainder split and is not regenerated here.
- No change to the scenario harness or the nightly runs.

## Slice Naming

The epic spec calls this **Slice B**. This branch's delegation calls it
**Slice C** (the epic's Slice C is the consistency cache work). Both names mean
the same slow-tier slice; the epic spec's letter is canonical.

## Interface Contract

`tests/slow_tier.py` (new, Python 3.9-compatible):

```python
SLOW_MARKER_NAME = "slow"
RUN_SLOW_OPTION = "--run-slow"
SLOW_SKIP_REASON = "slow test: run with --run-slow"

SLOW_TEST_NODEIDS: tuple[str, ...] = ()          # opt-in registry
SLOW_TIER_INVENTORY: tuple[tuple[str, float, str], ...] = ()

def matches_entry(nodeid: str, entry: str) -> bool   # exact or bounded prefix
def is_slow(item) -> bool                            # marker keyword or registry
def apply_slow_tier(items, *, run_slow: bool) -> None
def register_slow_marker(config) -> None
```

- A registry entry may be a module path (`tests/test_x.py`), a test id
  (`tests/test_x.py::test_y`, matching every parameterization of that test) or
  a full exact nodeid (`tests/test_x.py::test_y[case-1]`). A partial parameter
  prefix (`tests/test_x.py::test_y[case`) is not supported. A prefix only
  matches on a test-id boundary (`:` or `[`), so `tests/test_x.py::test_a`
  never matches `tests/test_x.py::test_ab`.
- `SLOW_TIER_INVENTORY` is `(test id, measured seconds, run reference)` and
  must stay 1:1 with `SLOW_TEST_NODEIDS`.

`tests/conftest.py` (existing file):

```python
def pytest_addoption(parser): ...                      # --run-slow, store_true, default False
def pytest_configure(config): ...                      # existing hook, extended with register_slow_marker
def pytest_collection_modifyitems(config, items): ...  # apply_slow_tier(items, run_slow=...)
```

Error paths: an unknown marker stays a pytest error as today (no silent
ignore); a registry entry without a measurement is rejected by the hygiene
test, not by runtime code.

## Selection Rule

Only tests with a **measured** duration > 60 s are slow, never guessed; no
per-test measurement is recorded yet. Heavy-fixture cost is module-scoped
setup (40-260 s per module, attributed to a module's first test), so a per-test
measurement on a bounded selection decides; populating the registry from such
a measurement is a follow-up. `.test_durations` is **not** the source: it
covers only the remainder split (the heavy-fixture and subprocess-shard modules
are excluded), and its largest entry on the 2026-12-08 baseline is 32.75 s.

To extend: measure a bounded selection with `--durations=0`, then add one
registry entry plus one inventory line in the same change, and report the
measurement in the PR.

## Acceptance Criteria

| AC | Maps to | Statement |
|---|---|---|
| AC-SLOW-1 | AC-1362.6 | Without `--run-slow`, a slow-marked test is skipped with reason `slow test: run with --run-slow`; the collected count is unchanged (skip, not deselect). |
| AC-SLOW-2 | AC-1362.7 | With `--run-slow`, the same test runs and passes. |
| AC-SLOW-3 | AC-1362.8 | `pytest --markers` lists `slow` (no unknown-marker warning). |
| AC-SLOW-4 | AC-1362.9, AC-1362.9b | Every slow-marked test file is in `SUBPROCESS_SHARD_*`/`HEAVY_FIXTURE_SHARD_*` and has an inventory line; every pytest call in the workflow passes `--run-slow`. |
| AC-SLOW-5 | AC-1362.10 | `tests/README.md` documents the tier (default off, `--run-slow`, CI runs everything) and keeps `.test_durations` separate. |

## Risks

- **Marker drift** (epic R2): a `slow` mark outlives its duration and hides
  work. Mitigation: no mark without a measured inventory value, checked by
  `tests/test_slow_tier.py`.
- **Silent CI coverage loss**: a new pytest invocation without `--run-slow`
  would skip slow tests in CI without failing. Mitigation: the workflow guard
  test parses every `python -m pytest` call.
- **Host-dependent threshold**: a test at 55 s locally can exceed 60 s in CI.
  Mitigation: the threshold is a selection rule, not an assertion; entries are
  opt-in with a run reference.
