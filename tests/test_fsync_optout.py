"""C5: test-only fsync opt-out in ``io.write_atomic`` (AC 9, 10 + guard).

Only the exact value ``AGENT_META_FSYNC=0`` skips ``os.fsync``; the variable
is read per call; one ``[perf]`` stderr line per process is the visible
trace. No wall-clock assertions.
"""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from lib import io as lib_io

REPO_ROOT = Path(__file__).resolve().parents[1]
WARN_LINE = "[perf] fsync disabled via AGENT_META_FSYNC=0"


@pytest.fixture
def fsync_calls(monkeypatch):
    calls = []
    real = os.fsync

    def counting_fsync(fd):
        calls.append(fd)
        return real(fd)

    monkeypatch.setattr(lib_io.os, "fsync", counting_fsync)
    return calls


@pytest.mark.parametrize("value", [None, "1", "", "false", "00", " 0", "0 "])
def test_fsync_stays_on_unless_exact_zero(tmp_path, monkeypatch, fsync_calls, capsys, value):
    if value is None:
        monkeypatch.delenv("AGENT_META_FSYNC", raising=False)
    else:
        monkeypatch.setenv("AGENT_META_FSYNC", value)
    target = tmp_path / "a.txt"
    lib_io.write_atomic(target, "one\n")
    lib_io.write_atomic(target, "two\n")
    assert len(fsync_calls) == 2
    assert target.read_text(encoding="utf-8") == "two\n"
    assert "[perf]" not in capsys.readouterr().err


def test_fsync_skipped_for_zero_but_replace_stays_atomic(tmp_path, monkeypatch, fsync_calls):
    monkeypatch.setenv("AGENT_META_FSYNC", "0")
    replaced = []
    real_replace = os.replace
    monkeypatch.setattr(
        lib_io.os, "replace", lambda a, b: (replaced.append((a, b)), real_replace(a, b))[1]
    )
    target = tmp_path / "a.txt"
    lib_io.write_atomic(target, "x\n")
    assert fsync_calls == []
    assert len(replaced) == 1 and Path(replaced[0][1]) == target
    assert target.read_text(encoding="utf-8") == "x\n"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_env_is_read_at_call_time(tmp_path, monkeypatch, fsync_calls):
    target = tmp_path / "a.txt"
    monkeypatch.setenv("AGENT_META_FSYNC", "0")
    lib_io.write_atomic(target, "a")
    assert fsync_calls == []
    monkeypatch.setenv("AGENT_META_FSYNC", "1")
    lib_io.write_atomic(target, "b")
    assert len(fsync_calls) == 1


def test_warns_exactly_once_per_process_for_many_writes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGENT_META_FSYNC", "0")
    for i in range(3):
        lib_io.write_atomic(tmp_path / f"f{i}.txt", "x")
    err = capsys.readouterr().err
    assert err.count(WARN_LINE) == 1
    assert err.strip() == WARN_LINE


def test_warn_flag_is_reset_between_tests_first_write_warns(tmp_path, monkeypatch, capsys):
    # The autouse conftest fixture re-arms _FSYNC_WARNED, so even after other
    # tests warned, the first write of THIS test warns again.
    monkeypatch.setenv("AGENT_META_FSYNC", "0")
    assert lib_io._FSYNC_WARNED is False
    lib_io.write_atomic(tmp_path / "f.txt", "x")
    assert lib_io._FSYNC_WARNED is True
    assert capsys.readouterr().err.count(WARN_LINE) == 1


def test_warn_once_holds_across_threads(tmp_path, monkeypatch, capsys):
    import threading

    monkeypatch.setenv("AGENT_META_FSYNC", "0")
    barrier = threading.Barrier(8)

    def work(i):
        barrier.wait()
        lib_io.write_atomic(tmp_path / f"t{i}.txt", "x")

    threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert capsys.readouterr().err.count(WARN_LINE) == 1


def _run_child(env_value):
    env = {k: v for k, v in os.environ.items() if k != "AGENT_META_FSYNC"}
    if env_value is not None:
        env["AGENT_META_FSYNC"] = env_value
    code = (
        "import sys, tempfile, pathlib; sys.path.insert(0, %r);"
        "from lib import io; d = pathlib.Path(tempfile.mkdtemp());"
        "[io.write_atomic(d / ('f%%d' %% i), 'x') for i in range(3)]"
    ) % str(REPO_ROOT / "scripts")
    return subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
    )


@pytest.mark.parametrize("value, expected", [(None, 0), ("1", 0), ("0", 1)])
def test_child_process_warning_count(value, expected):
    proc = _run_child(value)
    assert proc.stderr.count(WARN_LINE) == expected
    if expected == 0:
        assert "[perf]" not in proc.stderr


@pytest.mark.parametrize("exported, expected", [(None, "0"), ("1", "1"), ("0", "0")])
def test_run_sh_default_keeps_explicit_value(exported, expected):
    run_sh = (REPO_ROOT / "tests/scenarios/run.sh").read_text(encoding="utf-8")
    line = ': "${AGENT_META_FSYNC:=0}"'
    assert line in run_sh
    env = {k: v for k, v in os.environ.items() if k != "AGENT_META_FSYNC"}
    if exported is not None:
        env["AGENT_META_FSYNC"] = exported
    out = subprocess.run(
        ["bash", "-c", line + '; printf %s "$AGENT_META_FSYNC"'],
        env=env, capture_output=True, text=True, check=True,
    ).stdout
    assert out == expected


# --------------------------------------------------------------------------
# Allowlist guard (B5): the opt-out variable lives in exactly one script.
# --------------------------------------------------------------------------

_TEXT_ALLOW_PREFIXES = ("tests/", ".github/workflows/", "docs/")


def _tracked_files():
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def _python_string_literals(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def _scan_python_offenders(root, files):
    offenders = []
    for rel in files:
        if not (rel.startswith("scripts/") and rel.endswith(".py")):
            continue
        if any("AGENT_META_FSYNC" in lit for lit in _python_string_literals(root / rel)):
            offenders.append(rel)
    return offenders


def test_guard_python_literal_only_in_io_py():
    assert _scan_python_offenders(REPO_ROOT, _tracked_files()) == ["scripts/lib/io.py"]


def test_guard_text_allowlist_over_tracked_files():
    offenders = []
    for rel in _tracked_files():
        if rel == "scripts/lib/io.py" or rel.startswith(_TEXT_ALLOW_PREFIXES):
            continue
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if "AGENT_META_FSYNC" in text:
            offenders.append(rel)
    assert offenders == [], "AGENT_META_FSYNC outside the allowlist: %s" % offenders


def test_guard_detects_a_planted_offender(tmp_path):
    # Mutation check of the guard itself: the scan loop reports a literal in
    # a non-io.py module under scripts/.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "x.py").write_text('V = "AGENT_META_FSYNC"\n', encoding="utf-8")
    (tmp_path / "scripts" / "clean.py").write_text('V = "other"\n', encoding="utf-8")
    assert _scan_python_offenders(tmp_path, ["scripts/x.py", "scripts/clean.py"]) == ["scripts/x.py"]


def test_ci_workflow_exports_fsync_and_has_timing_step():
    import yaml

    wf = yaml.safe_load((REPO_ROOT / ".github/workflows/orchestration-test.yml").read_text("utf-8"))
    assert wf["env"]["AGENT_META_FSYNC"] == "1"
    names = [s.get("name", "") for s in wf["jobs"]["test"]["steps"]]
    assert any("fsync latency" in n for n in names)
    step = next(s for s in wf["jobs"]["test"]["steps"] if "fsync latency" in s.get("name", ""))
    assert step.get("continue-on-error") is True


def test_validate_workflow_scenarios_job_keeps_fsync_on():
    import yaml

    wf = yaml.safe_load((REPO_ROOT / ".github/workflows/validate.yml").read_text("utf-8"))
    assert wf["jobs"]["scenarios"]["env"]["AGENT_META_FSYNC"] == "1"


# --------------------------------------------------------------------------
# #1377 / AC-1377.1: the `test` job must leave diagnosis behind on abort.
# --------------------------------------------------------------------------

_ORCHESTRATION_WORKFLOW = REPO_ROOT / ".github/workflows/orchestration-test.yml"
_PYTEST_RE = re.compile(r"\bpython3? -m pytest\b")


def _orchestration_yaml():
    import yaml

    return yaml.safe_load(_ORCHESTRATION_WORKFLOW.read_text("utf-8"))


def _logical_lines(run):
    """Join backslash continuations so one command is one line."""
    return [
        line.strip()
        for line in run.replace("\\\n", " ").splitlines()
        if line.strip()
    ]


# AC-1377.1(c): an always-on artifact upload whose path lives in runner.temp.
def test_ci_test_job_uploads_pytest_logs_always():
    steps = _orchestration_yaml()["jobs"]["test"]["steps"]
    uploads = [
        s for s in steps
        if str(s.get("uses", "")).startswith("actions/upload-artifact")
    ]
    assert uploads, "job `test` uploads no log artifact"
    assert any(
        s.get("if") == "always()"
        and "runner.temp" in str(s.get("with", {}).get("path", ""))
        for s in uploads
    ), "no upload-artifact step with `if: always()` and a runner.temp path"


# AC-1377.2: every pytest call tees into $RUNNER_TEMP under `shell: bash`.
def test_ci_test_job_pipes_pytest_output_to_runner_temp():
    steps = _orchestration_yaml()["jobs"]["test"]["steps"]
    seen = 0
    for step in steps:
        run = str(step.get("run", ""))
        if not _PYTEST_RE.search(run):
            continue
        assert step.get("shell") == "bash", (
            "pytest step %r needs `shell: bash` for pipefail" % step.get("name")
        )
        for line in _logical_lines(run):
            if not _PYTEST_RE.search(line):
                continue
            seen += 1
            assert "2>&1 | tee" in line, line
            assert "$RUNNER_TEMP" in line, line
    assert seen == 2, "expected the heavy slice and the remainder to tee (%d)" % seen


# AC-1377.1(b): the two step backstops plus buffer stay under the job timeout.
def test_ci_test_job_timeout_budget():
    job = _orchestration_yaml()["jobs"]["test"]
    assert job["timeout-minutes"] == 65
    step_timeouts = [
        s["timeout-minutes"]
        for s in job["steps"]
        if _PYTEST_RE.search(str(s.get("run", "")))
    ]
    assert sorted(step_timeouts) == [15, 35], step_timeouts
    assert sum(step_timeouts) + 10 < job["timeout-minutes"]


# AC-1377.1(d): the header comment documents the asymmetric budget.
def test_ci_workflow_comment_states_timeout_budget():
    header = _ORCHESTRATION_WORKFLOW.read_text("utf-8").split("\nenv:", 1)[0]
    assert "`test`: 65" in header
    assert "`subprocess-shard`: 45" in header
