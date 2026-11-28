"""C4: impact_report runs each distinct detector once, results unchanged (AC 13).

The runner is always a fake (call counter); no test spawns a real detector.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

_PIN_PATHS = (
    "tests/fixtures/ac01-baseline/hashes.json",
    "tests/fixtures/slimming-golden/role.md",
    "tests/fixtures/compact-golden/agents-managed.md",
    "tests/fixtures/topology-golden/a2a-delegation-gates.role-active.md",
    "tests/fixtures/topology-golden/schema-property-paths.json",
    ".meta-config/generated-file-hashes.json",
    ".meta-config/context-hashes.json",
    "standalone/agents/role.md",
    "tests/test_context_budgets.py",
    "tests/test_opencode_v2_surface.py",
)

_TG_DETECTOR = "tests/test_orchestrator_topology_docs.py"


@pytest.fixture()
def rb(monkeypatch):
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from lib import rebaseline

    # AC-T4 is evaluated in-process (no runner); keep it out of the picture.
    monkeypatch.setattr(
        rebaseline,
        "_load_fixture_digester",
        lambda root: (lambda path: "digest", {"ac01-baseline": "digest"}),
    )
    return rebaseline


def _make_root(root: Path, paths=_PIN_PATHS) -> None:
    for rel in paths:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("fixture", encoding="utf-8")


class _CountingRunner:
    """Fake runner: records argv per call, fails argv for which ``red`` is true."""

    def __init__(self, red=lambda cmd: False):
        self.cmds = []
        self._red = red

    def __call__(self, cmd, cwd=None):
        self.cmds.append(list(cmd))
        return SimpleNamespace(returncode=1 if self._red(cmd) else 0)


def _reference_impact_report(rb, root, runner):
    """Pre-C4 semantics: one runner call per (pin, detector), no memo."""
    statuses = []
    for pin in rb.PINS:
        if pin.klass == "AC-T4":
            status = rb._ac_t4_status(root)
        elif not any(rb._path_present(root, path) for path in pin.paths):
            status = "n/a"
        else:
            failed = False
            for detector in pin.detector:
                if rb._is_failure(runner(rb._detector_cmd(root, detector), cwd=str(root))):
                    failed = True
            status = "betroffen" if failed else "ok"
        statuses.append(rb.PinStatus(pin.klass, ", ".join(pin.paths), status, pin.action))
    return statuses


def _detector_invocations(rb):
    return [d for pin in rb.PINS if pin.klass != "AC-T4" for d in pin.detector]


def test_runner_calls_equal_unique_detectors(rb, tmp_path):
    _make_root(tmp_path)
    runner = _CountingRunner()

    rb.impact_report(tmp_path, runner=runner)

    invocations = _detector_invocations(rb)
    unique = set(invocations)
    assert len(runner.cmds) == len(unique) == 8
    assert len(invocations) - len(runner.cmds) >= 2  # TG and H1/H2 duplicates
    # every distinct argv exactly once
    assert len({tuple(cmd) for cmd in runner.cmds}) == len(runner.cmds)


def test_shared_detectors_run_once_each(rb, tmp_path):
    _make_root(tmp_path)
    runner = _CountingRunner()

    rb.impact_report(tmp_path, runner=runner)

    tg = [c for c in runner.cmds if c[-1] == _TG_DETECTOR]
    dry = [c for c in runner.cmds if "--dry-run" in c]
    assert len(tg) == 1
    assert len(dry) == 1  # shared by H1 and H2


@pytest.mark.parametrize(
    "red_marker",
    [None, _TG_DETECTOR, "--dry-run", "tests/test_ac01_render_identity.py", "--check", ""],
)
def test_pin_status_identical_to_unmemoized_reference(rb, tmp_path, red_marker):
    _make_root(tmp_path)

    def red(cmd):
        if red_marker is None:
            return False
        if red_marker == "":
            return True  # everything red
        return red_marker in cmd or cmd[-1] == red_marker

    memo = rb.impact_report(tmp_path, runner=_CountingRunner(red))
    ref = _reference_impact_report(rb, tmp_path, _CountingRunner(red))

    assert memo == ref
    assert [s.klass for s in memo] == [p.klass for p in rb.PINS]


def test_red_shared_detector_marks_all_its_pins_betroffen(rb, tmp_path):
    _make_root(tmp_path)
    runner = _CountingRunner(lambda cmd: "--dry-run" in cmd)

    statuses = rb.impact_report(tmp_path, runner=runner)

    by_class = {}
    for s in statuses:
        by_class.setdefault(s.klass, []).append(s.status)
    assert by_class["H1"] == ["betroffen"]
    assert by_class["H2"] == ["betroffen"]
    assert all(st == "ok" for k in ("AC", "SG", "CG", "SA", "CE") for st in by_class[k])
    assert len([c for c in runner.cmds if "--dry-run" in c]) == 1


def test_red_tg_detector_marks_both_tg_pins(rb, tmp_path):
    _make_root(tmp_path)
    runner = _CountingRunner(lambda cmd: cmd[-1] == _TG_DETECTOR)

    statuses = rb.impact_report(tmp_path, runner=runner)

    tg = [s.status for s in statuses if s.klass == "TG"]
    assert tg == ["betroffen", "betroffen"]


def test_na_pin_does_not_run_or_memoize_its_detector(rb, tmp_path):
    # Only the report-only TG schema pin and H2 exist; the first TG pin is n/a.
    _make_root(
        tmp_path,
        ("tests/fixtures/topology-golden/schema-property-paths.json",
         ".meta-config/context-hashes.json"),
    )
    runner = _CountingRunner()

    statuses = rb.impact_report(tmp_path, runner=runner)

    assert [s.status for s in statuses if s.klass == "TG"] == ["n/a", "ok"]
    assert len([c for c in runner.cmds if c[-1] == _TG_DETECTOR]) == 1
    assert len(runner.cmds) == 2  # TG detector + sync dry-run, nothing else


def test_memo_is_per_call_not_global(rb, tmp_path):
    _make_root(tmp_path)
    first = _CountingRunner()
    second = _CountingRunner()

    rb.impact_report(tmp_path, runner=first)
    rb.impact_report(tmp_path, runner=second)

    assert len(first.cmds) == len(second.cmds) == 8
