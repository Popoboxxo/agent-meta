"""Structure test for the hook latency benchmark (#1169, Task 6).

The benchmark must report spawn counts without any wall-clock assertion in the
test suite (trap #1116); timing numbers are documentation only.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_BENCH = _REPO_ROOT / "scripts" / "bench_hooks.py"


def test_bench_reports_spawn_count_for_fixed_payloads():
    r = subprocess.run(
        [sys.executable, str(_BENCH), "--runs", "1", "--json"],
        capture_output=True,
        text=True,
        cwd=str(_REPO_ROOT),
        timeout=120,
    )
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    for payload in ("bash-simple", "read-simple"):
        assert payload in data
        assert data[payload]["python_spawns"] >= 1
        assert data[payload]["median_ms"] >= 0
        assert data[payload]["p95_ms"] >= 0


def test_bench_source_has_no_wall_clock_assertion():
    """#1116: the benchmark is diagnostic, never a CI timing gate."""
    tree = ast.parse(_BENCH.read_text(encoding="utf-8"))
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]


# --------------------------------------------------------------------------
# Failure surface (#1593-1 / #1593-2): a missing guard, a hung run and a
# non-zero exit must be reported, not silently averaged into the timings.
# --------------------------------------------------------------------------

def _load_bench_module():
    """Import the script as a module (``scripts/`` is on ``sys.path``)."""
    import bench_hooks  # noqa: PLC0415 - deliberately lazy

    return bench_hooks


def test_missing_guard_exits_with_error(tmp_path, monkeypatch, capsys):
    bench = _load_bench_module()
    monkeypatch.setattr(bench, "GUARD", tmp_path / "does-not-exist.sh")
    monkeypatch.setattr(sys, "argv", ["bench_hooks.py", "--runs", "1", "--json"])

    assert bench.main() == 2
    err = capsys.readouterr().err
    assert "hook guard not found" in err


def test_timeout_is_recorded_as_failed_run(tmp_path, monkeypatch):
    bench = _load_bench_module()

    def _timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="bash", timeout=30)

    monkeypatch.setattr(bench.subprocess, "run", _timeout)
    report = bench._benchmark(tmp_path, bench.PAYLOADS["bash-simple"], 2)

    assert report["failed_runs"] == 2
    assert report["runs"] == 2
    assert [f["reason"] for f in report["failures"]] == ["timeout", "timeout"]
    assert report["python_spawns"] == 0


def test_non_zero_returncode_is_recorded_and_surfaced(tmp_path, monkeypatch, capsys):
    bench = _load_bench_module()

    class _Failed:
        returncode = 3
        stdout = ""
        stderr = "hook exploded\n"

    monkeypatch.setattr(bench.subprocess, "run", lambda *a, **k: _Failed())
    report = bench._benchmark(tmp_path, bench.PAYLOADS["bash-simple"], 1)

    assert report["failed_runs"] == 1
    assert report["failures"][0]["rc"] == 3
    assert "hook exploded" in report["failures"][0]["reason"]

    # The summary states the failure count per payload and warns on stderr.
    monkeypatch.setattr(bench, "PAYLOADS", {"bash-simple": bench.PAYLOADS["bash-simple"]})
    monkeypatch.setattr(sys, "argv", ["bench_hooks.py", "--runs", "1"])
    assert bench.main() == 0
    captured = capsys.readouterr()
    assert "failed=1/1" in captured.out
    assert "did not complete cleanly" in captured.err

