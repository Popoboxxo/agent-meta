"""Tests for the measured slow tier (#1362 Slice B; AC-1362.6-AC-1362.10).

Covers the registry contract of ``tests/slow_tier.py``, the real
``tests/conftest.py`` hooks, an end-to-end subprocess run of the skip/run
switch, and two CI guards: every slow-marked test file must sit in an explicit
workflow slice, and every workflow pytest call must pass ``--run-slow``.

Run: python3 -m pytest -q tests/test_slow_tier.py --basetemp=/var/tmp/pytest-1362c
"""
from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
_CONFTEST_PATH = _TESTS_DIR / "conftest.py"
_WORKFLOWS_DIR = _REPO_ROOT / ".github" / "workflows"
_WORKFLOW = _WORKFLOWS_DIR / "orchestration-test.yml"

if str(_TESTS_DIR) not in sys.path:
    sys.path.append(str(_TESTS_DIR))
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import slow_tier  # noqa: E402
from lib.io import yaml_safe_load  # noqa: E402
from tests.timeouts import SCRIPT_TIMEOUT  # noqa: E402

#: The slow decorator for the demo project below. A literal inside a string is
#: invisible to the AST-based AC-1362.9 guard, so it cannot flag this module.
_SLOW_DECORATOR = "@pytest.mark.slow"


# ---------------------------------------------------------------------------
# Registry hygiene
# ---------------------------------------------------------------------------

def test_registry_entries_are_unique_and_point_at_existing_files():
    entries = slow_tier.SLOW_TEST_NODEIDS
    assert len(entries) == len(set(entries)), "duplicate registry entries: %s" % (entries,)
    for entry in entries:
        assert entry.startswith("tests/"), entry
        path = _REPO_ROOT / entry.split("::", 1)[0]
        assert path.is_file(), "registry entry points at a missing file: %s" % entry


def test_inventory_is_one_to_one_with_registry():
    inventory = slow_tier.SLOW_TIER_INVENTORY
    assert [row[0] for row in inventory] == list(slow_tier.SLOW_TEST_NODEIDS), (
        "SLOW_TIER_INVENTORY must stay 1:1 with SLOW_TEST_NODEIDS (same order)"
    )
    for test_id, seconds, reference in inventory:
        assert seconds > 60.0, "slow entry %s measured %ss, not > 60 s" % (test_id, seconds)
        assert reference.strip(), "slow entry %s has no run reference" % (test_id,)


def test_every_registry_entry_is_collected():
    """Registry drift guard: each entry must match a collected nodeid."""
    entries = slow_tier.SLOW_TEST_NODEIDS
    if not entries:
        pytest.skip("registry is empty")
    collected = {}
    for entry in entries:
        module = entry.split("::", 1)[0]
        if module not in collected:  # one collection run per unique file
            result = subprocess.run(  # noqa: PLW1510
                [
                    sys.executable, "-m", "pytest", "--collect-only", "-q", module,
                    "-p", "no:cacheprovider",
                ],
                cwd=str(_REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=SCRIPT_TIMEOUT,
            )
            assert result.returncode == 0, result.stdout + result.stderr
            collected[module] = [
                line.strip() for line in result.stdout.splitlines() if "::" in line
            ]
        assert any(
            slow_tier.matches_entry(nodeid, entry) for nodeid in collected[module]
        ), "registry entry matches no collected nodeid: %s" % entry


class _FakeItem:
    """Minimal stand-in for a collected pytest item."""

    def __init__(self, nodeid, keywords=()):
        self.nodeid = nodeid
        self.keywords = dict.fromkeys(keywords, 1)
        self.markers = []

    def add_marker(self, marker):
        self.markers.append(marker)


def _fake_run_config(run_slow):
    """Minimal stand-in for the pytest config the collection hook reads."""
    return SimpleNamespace(
        getoption=lambda name: run_slow if name == "run_slow" else None,
    )


# ---------------------------------------------------------------------------
# matches_entry: exact, bounded prefixes, no over-match
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("nodeid", "entry", "expected"),
    [
        ("tests/test_x.py", "tests/test_x.py", True),
        ("tests/test_x.py::test_a", "tests/test_x.py", True),
        ("tests/test_x.py::test_a", "tests/test_x.py::test_a", True),
        ("tests/test_x.py::test_a[case-1]", "tests/test_x.py::test_a", True),
        ("tests/test_x.py::test_a[case-1]", "tests/test_x.py::test_a[case-1]", True),
        ("tests/test_x.py::test_a[case-1]", "tests/test_x.py::test_a[case", False),
        ("tests/test_x.py::test_ab", "tests/test_x.py::test_a", False),
        ("tests/test_x.py::test_b", "tests/test_x.py::test_a", False),
        ("tests/test_xy.py::test_a", "tests/test_x.py", False),
        ("tests/test_x.py::test_a", "tests/test_x.py::test_a[case", False),
    ],
)
def test_matches_entry_boundaries(nodeid, entry, expected):
    assert slow_tier.matches_entry(nodeid, entry) is expected


def test_is_slow_reads_the_registry_at_call_time(monkeypatch):
    item = _FakeItem("tests/test_x.py::test_a")
    assert slow_tier.is_slow(item) is False
    monkeypatch.setattr(slow_tier, "SLOW_TEST_NODEIDS", ("tests/test_x.py::test_a",))
    assert slow_tier.is_slow(item) is True


# ---------------------------------------------------------------------------
# Real-run wiring
# ---------------------------------------------------------------------------

def test_marker_is_registered_in_this_run(pytestconfig):
    markers = pytestconfig.getini("markers")
    assert any(
        marker.split(":", 1)[0].strip() == slow_tier.SLOW_MARKER_NAME
        for marker in markers
    ), markers


def test_run_slow_is_off_unless_passed(pytestconfig):
    # --run-slow can arrive on argv or via PYTEST_ADDOPTS; CI passes it, so a
    # hard `is False` would fail there. Anything else must leave it off.
    expected = (
        slow_tier.RUN_SLOW_OPTION in pytestconfig.invocation_params.args
        or slow_tier.RUN_SLOW_OPTION in os.environ.get("PYTEST_ADDOPTS", "")
    )
    assert pytestconfig.getoption("run_slow") == expected


# ---------------------------------------------------------------------------
# tests/conftest.py hooks, loaded by path (same pattern as test_basetemp_guard)
# ---------------------------------------------------------------------------

def _load_conftest():
    spec = importlib.util.spec_from_file_location("am_tests_conftest_slow", _CONFTEST_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_conftest_configure_registers_the_marker():
    conftest = _load_conftest()
    lines = []
    config = SimpleNamespace(
        addinivalue_line=lambda name, line: lines.append((name, line)),
        issue_config_time_warning=lambda *args, **kwargs: None,
        option=SimpleNamespace(basetemp=None),
    )
    conftest.pytest_configure(config)
    assert [name for name, _line in lines] == ["markers"]
    assert lines[0][1].startswith(slow_tier.SLOW_MARKER_NAME + ":"), lines


def test_conftest_skips_slow_item_without_run_slow(monkeypatch):
    conftest = _load_conftest()
    monkeypatch.setattr(
        slow_tier, "SLOW_TEST_NODEIDS", ("tests/test_slow_tier.py::test_registered",)
    )
    slow_item = _FakeItem("tests/test_slow_tier.py::test_registered")
    fast_item = _FakeItem("tests/test_slow_tier.py::test_fast")
    conftest.pytest_collection_modifyitems(_fake_run_config(False), [slow_item, fast_item])
    assert [marker.name for marker in slow_item.markers] == ["slow", "skip"]
    skip = slow_item.markers[-1]
    assert skip.kwargs["reason"] == slow_tier.SLOW_SKIP_REASON
    assert fast_item.markers == []


def test_conftest_keeps_slow_item_with_run_slow():
    conftest = _load_conftest()
    item = _FakeItem("tests/test_slow_tier.py::test_marked", keywords=("slow",))
    conftest.pytest_collection_modifyitems(_fake_run_config(True), [item])
    assert [marker.name for marker in item.markers] == ["slow"]


# ---------------------------------------------------------------------------
# End-to-end subprocess run (AC-1362.6 / AC-1362.7)
# ---------------------------------------------------------------------------

_MINI_PLUGIN = """
import slow_tier


def pytest_addoption(parser):
    parser.addoption("--run-slow", action="store_true", default=False)


def pytest_configure(config):
    slow_tier.register_slow_marker(config)


def pytest_collection_modifyitems(config, items):
    slow_tier.apply_slow_tier(items, run_slow=config.getoption("run_slow"))
"""

_DEMO_TEST = """
import pytest


{slow}
def test_slow_demo():
    assert True


def test_fast_demo():
    assert True
""".format(slow=_SLOW_DECORATOR)


def _pytest_env():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(_TESTS_DIR), env.get("PYTHONPATH", "")) if part
    )
    env.pop("PYTEST_ADDOPTS", None)
    return env


def _demo_project(tmp_path):
    project = tmp_path / "slow-demo"
    project.mkdir()
    (project / "conftest.py").write_text(_MINI_PLUGIN, encoding="utf-8")
    (project / "test_demo.py").write_text(_DEMO_TEST, encoding="utf-8")
    return project


def _run_pytest(project, *args):
    return subprocess.run(  # noqa: PLW1510
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *args],
        cwd=str(project),
        env=_pytest_env(),
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT,
    )


def test_end_to_end_default_run_skips_slow(tmp_path):
    """AC-1362.6: skipped (not deselected) with the exact reason."""
    project = _demo_project(tmp_path)
    result = _run_pytest(project)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "1 passed" in output and "1 skipped" in output, output
    assert "deselected" not in output, output
    assert slow_tier.SLOW_SKIP_REASON in output, output


def test_end_to_end_run_slow_runs_everything(tmp_path):
    """AC-1362.7: --run-slow runs the slow test and it passes."""
    project = _demo_project(tmp_path)
    result = _run_pytest(project, slow_tier.RUN_SLOW_OPTION)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "2 passed" in output, output


def test_end_to_end_marker_expression_alone_does_not_lift_the_skip(tmp_path):
    """`-m slow` selects the item; only --run-slow also runs it (documented)."""
    project = _demo_project(tmp_path)
    result = _run_pytest(project, "-m", slow_tier.SLOW_MARKER_NAME)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "1 skipped" in output and "1 deselected" in output, output


# ---------------------------------------------------------------------------
# CI guards (AC-1362.9 / AC-1362.9b)
# ---------------------------------------------------------------------------

_SHARD_PREFIXES = ("SUBPROCESS_SHARD_", "HEAVY_FIXTURE_SHARD_")
_PYTEST_INVOCATION_RE = re.compile(
    r"^(?:pytest|python[\d.]* -m pytest|uv run pytest|poetry run pytest)(?:\s|$)"
)
_WORKFLOW_FILES = tuple(
    sorted(
        path
        for path in _WORKFLOWS_DIR.iterdir()
        if path.name.endswith((".yml", ".yaml"))
    )
)


def _workflow(path=None):
    return yaml_safe_load((path or _WORKFLOW).read_text(encoding="utf-8"))


def _workflow_shard_files():
    files = set()
    for key, value in (_workflow().get("env") or {}).items():
        if str(key).startswith(_SHARD_PREFIXES):
            files.update(str(value).split())
    return files


def _is_slow_marker(node):
    """True for a real slow-marker expression (attribute or call form)."""
    if isinstance(node, ast.Call):
        node = node.func
    if not isinstance(node, ast.Attribute) or node.attr != slow_tier.SLOW_MARKER_NAME:
        return False
    owner = node.value
    if isinstance(owner, ast.Attribute):
        return owner.attr == "mark"
    return isinstance(owner, ast.Name) and owner.id == "mark"


def _contains_slow_marker(node):
    if _is_slow_marker(node):
        return True
    if isinstance(node, (ast.List, ast.Tuple)):
        return any(_contains_slow_marker(element) for element in node.elts)
    return False


def _uses_slow_marker(path):
    """AST scan: decorator lists and ``pytestmark`` assignments only.

    Strings and comments never count -- a demo source embedded as a string
    must not look like a marked test.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if any(_is_slow_marker(decorator) for decorator in node.decorator_list):
                return True
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            if node.value is None:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(target, ast.Name) and target.id == "pytestmark"
                for target in targets
            ):
                if _contains_slow_marker(node.value):
                    return True
    return False


def _slow_marked_files():
    files = {entry.split("::", 1)[0] for entry in slow_tier.SLOW_TEST_NODEIDS}
    for path in sorted(_TESTS_DIR.rglob("*.py")):
        if _uses_slow_marker(path):
            files.add(path.relative_to(_REPO_ROOT).as_posix())
    return files


def test_slow_marked_files_sit_in_an_explicit_ci_slice():
    """AC-1362.9: no slow mark outside SUBPROCESS_SHARD_*/HEAVY_FIXTURE_SHARD_*."""
    shard_files = _workflow_shard_files()
    assert shard_files, "no explicit shard lists parsed from the workflow"
    missing = sorted(_slow_marked_files() - shard_files)
    assert not missing, "slow-marked outside the explicit CI slices: %s" % (missing,)


def _logical_lines(run):
    """Join backslash continuations so one command is one line.

    Same technique as ``tests/test_fsync_optout.py::_logical_lines``.
    """
    return [
        line.strip()
        for line in run.replace("\\\n", " ").splitlines()
        if line.strip()
    ]


def _pytest_calls():
    """Every pytest invocation across ``.github/workflows/*.y*ml``."""
    calls = []
    for path in _WORKFLOW_FILES:
        workflow = _workflow(path)
        for job_name, job in (workflow.get("jobs") or {}).items():
            for step in job.get("steps") or []:
                for line in _logical_lines(str(step.get("run", ""))):
                    if _PYTEST_INVOCATION_RE.match(line):
                        calls.append((path.name, job_name, line))
    return calls


def test_every_ci_pytest_call_passes_run_slow():
    """AC-1362.9b: no CI job loses slow tests."""
    calls = _pytest_calls()
    parsed = "\n".join("%s (%s): %s" % call for call in calls)
    # Exact count: a parser regression must not silently pass by finding none.
    # Update this number deliberately when CI gains or loses a pytest call.
    assert len(calls) == 6, (
        "expected exactly 6 pytest invocations across .github/workflows/, got %d:\n%s"
        % (len(calls), parsed)
    )
    missing = [
        "%s (%s): %s" % (workflow, job, line)
        for workflow, job, line in calls
        if slow_tier.RUN_SLOW_OPTION not in line.split()
    ]
    assert not missing, "pytest calls without %s:\n%s" % (
        slow_tier.RUN_SLOW_OPTION,
        "\n".join(missing),
    )
