"""K6: the rebaseline pipeline removes its own scratch sink after a clean run.

``.tmp/rebaseline`` holds the per-provider render projects of the run. It is
wiped at the start of every run anyway (``_scratch_dir``); after a run without
error (write mode exit 0, check-only exit 0/1) it is removed as well, so no
render tree stays behind. Error exits (2-6) keep it for diagnosis.

All collaborators are mocked: no sync.py, detector or matrix render runs.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture()
def rb():
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from lib import rebaseline

    return rebaseline


@pytest.fixture()
def pbp():
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from lib import rebaseline_pipeline

    return rebaseline_pipeline


def _setup(rb, pbp, monkeypatch, tmp_path, steps, changed_files=()):
    cfg = tmp_path / ".meta-config" / "project.yaml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("dummy", encoding="utf-8")
    scratch = tmp_path / ".tmp" / "rebaseline"
    (scratch / "Alpha").mkdir(parents=True)
    (scratch / "Alpha" / "render.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr(pbp, "_scratch_dir", lambda root, options: scratch)
    monkeypatch.setattr(
        rb, "preflight",
        lambda root, options, runner: rb.Preflight("origin/main", "", []),
    )
    monkeypatch.setattr(rb, "impact_report", lambda root, runner: [])
    monkeypatch.setattr(pbp, "verify", lambda root, runner: [])
    monkeypatch.setattr(pbp, "_changed_files", lambda root, pf, runner: list(changed_files))
    monkeypatch.setattr(pbp, "_changed_keys", lambda root, files, before: [])
    monkeypatch.setattr(pbp, "_changed_sources", lambda root, pf, runner: [])
    monkeypatch.setattr(pbp, "append_log", lambda root, entry: None)

    def run_steps(root, options, runner):
        # the idempotency pass re-renders into the (reset) scratch
        (scratch / "Alpha").mkdir(parents=True, exist_ok=True)
        return list(steps)

    monkeypatch.setattr(rb, "run_steps", run_steps)
    return tmp_path, scratch


def test_successful_write_run_removes_scratch(rb, pbp, tmp_path, monkeypatch):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("ac01", 0, "done", "ok")]
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_OK
    assert not scratch.exists()


@pytest.mark.parametrize("wrote, exit_name", [(0, "EXIT_OK"), (1, "EXIT_DRIFT")])
def test_check_only_run_removes_scratch(rb, pbp, tmp_path, monkeypatch, wrote, exit_name):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("ac01", wrote, "x", "ok")]
    )

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == getattr(rb, exit_name)
    assert not scratch.exists()


def test_gate_violation_keeps_scratch_for_diagnosis(rb, pbp, tmp_path, monkeypatch):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("ac01", 1, "x", "ok")],
        changed_files=["src/unexpected.txt"],
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_GATE
    assert scratch.is_dir()


def test_residual_drift_keeps_scratch_for_diagnosis(rb, pbp, tmp_path, monkeypatch):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("ac01", 1, "x", "ok")],
        changed_files=["tests/fixtures/ac01-baseline/hashes.json"],
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_RESIDUAL
    assert scratch.is_dir()


def test_subprocess_failure_keeps_scratch_for_diagnosis(rb, pbp, tmp_path, monkeypatch):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("sync", 0, "sync", "failed")]
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_SUBPROCESS
    assert scratch.is_dir()


def test_red_verify_keeps_scratch_for_diagnosis(rb, pbp, tmp_path, monkeypatch):
    root, scratch = _setup(
        rb, pbp, monkeypatch, tmp_path, [rb.StepResult("ac01", 0, "done", "ok")],
        changed_files=["tests/fixtures/ac01-baseline/hashes.json"],
    )
    monkeypatch.setattr(
        pbp, "verify",
        lambda root_, runner: [rb.PinStatus("AC", "artifact", "betroffen", "auto")],
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_VERIFY
    assert scratch.is_dir()
