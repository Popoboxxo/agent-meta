"""K2: ``rebaseline.py --check-only`` is a write-free dry run with drift exit 1.

Spec SPEC-rebaseline-helper-2026-11-15 C2/C3 and Datenfluss "Check-only":
steps 1-7 compute in scratch or with ``--dry-run``, no write outside the
scratch sink, exit 1 on drift, otherwise 0; the idempotency pass (8), the
verification (9) and the log (10) are write-mode steps.

The runner is always mocked: no test spawns a real sync.py, pytest detector or
provider-matrix render.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
_MANIFEST = "tests/fixtures/ac01-baseline/hashes.json"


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


def _root(tmp_path: Path) -> Path:
    cfg = tmp_path / ".meta-config" / "project.yaml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text("dummy", encoding="utf-8")
    manifest = tmp_path / _MANIFEST
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("{}", encoding="utf-8")
    return tmp_path


def _patch(rb, pbp, monkeypatch, tmp_path, steps, pre=None):
    """Mock preflight, detectors and steps; keep the real Snapshot."""
    events = []
    scratch = tmp_path / ".tmp" / "rebaseline"
    scratch.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(pbp, "_scratch_dir", lambda root, options: scratch)
    monkeypatch.setattr(
        rb, "preflight",
        lambda root, options, runner: rb.Preflight("origin/main", "", []),
    )
    statuses = pre or [rb.PinStatus("AC", "artifact", "ok", "auto")]

    def impact(root, runner):
        events.append("impact")
        return list(statuses)

    monkeypatch.setattr(rb, "impact_report", impact)
    monkeypatch.setattr(pbp, "verify", lambda root, runner: (events.append("verify"), [])[1])
    monkeypatch.setattr(pbp, "_changed_files", lambda root, pf, runner: [])
    monkeypatch.setattr(pbp, "_changed_sources", lambda root, pf, runner: [])

    def run_steps(root, options, runner):
        events.append("steps")
        return list(steps)

    monkeypatch.setattr(rb, "run_steps", run_steps)
    return events


# --- (a) standalone drift is drift, not a subprocess failure -----------------


def test_step_standalone_check_only_uses_dry_run_and_reports_would_be_files(rb, tmp_path):
    root = _root(tmp_path)
    calls = []

    def runner(argv, cwd=None, **kwargs):
        calls.append((list(argv), kwargs))
        return SimpleNamespace(
            returncode=0,
            stdout=(
                "  would write: standalone/agents/release.md\n"
                "  would remove: standalone/agents/gone.md\n"
                "  unchanged: standalone/README.md\n"
            ),
        )

    result = rb.step_standalone(root, {"check_only": True}, runner)

    assert (result.gate, result.wrote) == ("ok", 2)
    assert result.files == (
        "standalone/agents/gone.md", "standalone/agents/release.md"
    )
    argv, kwargs = calls[0]
    assert "--render-standalone" in argv and "--dry-run" in argv
    assert "--check" not in argv
    assert kwargs.get("stdout") is not None  # stdout captured for the delta


def test_step_standalone_check_only_real_failure_stays_failed(rb, tmp_path):
    root = _root(tmp_path)

    result = rb.step_standalone(
        root, {"check_only": True},
        lambda argv, cwd=None, **kwargs: SimpleNamespace(returncode=1, stdout=""),
    )

    assert (result.gate, result.wrote) == ("failed", 0)


def test_check_only_standalone_drift_exits_one(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    drift = rb.StepResult(
        "standalone", 1, "would write 1 file", "ok",
        files=("standalone/agents/release.md",),
    )
    events = _patch(rb, pbp, monkeypatch, tmp_path, [drift])

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_DRIFT
    assert result.changed_files == ["standalone/agents/release.md"]
    # check-only = steps 1-7: no idempotency pass, no verification
    assert events.count("steps") == 1
    assert "verify" not in events
    assert result.verify == "skipped"
    assert result.post == []  # nothing verified in check-only: no POST lines


def test_check_only_red_pre_detector_exits_one(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    _patch(
        rb, pbp, monkeypatch, tmp_path,
        [rb.StepResult("ac01", 0, "wrote 0 of 3 hashes", "ok")],
        pre=[rb.PinStatus("CG", "compact-golden", "betroffen", "report-only")],
    )

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_DRIFT


def test_check_only_clean_exits_zero(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    _patch(
        rb, pbp, monkeypatch, tmp_path,
        [rb.StepResult("ac01", 0, "wrote 0 of 3 hashes", "ok")],
    )

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_OK
    assert result.changed_files == [] and result.changed_keys == []


# --- (b) no snapshot-restore writes in check-only ----------------------------


def _stamp(path: Path) -> int:
    os.utime(path, ns=(1_000_000_000, 1_000_000_000))
    return path.stat().st_mtime_ns


def test_check_only_failure_does_not_rewrite_artifacts(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    standalone = root / "standalone" / "agents" / "release.md"
    standalone.parent.mkdir(parents=True)
    standalone.write_text("old", encoding="utf-8")
    stamps = {path: _stamp(path) for path in (standalone, root / _MANIFEST)}
    _patch(
        rb, pbp, monkeypatch, tmp_path,
        [rb.StepResult("sync", 0, "sync", "failed")],
    )

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_SUBPROCESS
    for path, stamp in stamps.items():
        assert path.stat().st_mtime_ns == stamp, "rewritten: {}".format(path)


def test_write_mode_failure_still_rolls_back(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    manifest = root / _MANIFEST

    def failing_steps(root_, options, runner):
        manifest.write_text('{"x": "1"}', encoding="utf-8")
        return [rb.StepResult("ac01", 1, "wrote 1", "failed")]

    _patch(rb, pbp, monkeypatch, tmp_path, [])
    monkeypatch.setattr(rb, "run_steps", failing_steps)

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_SUBPROCESS
    assert manifest.read_text(encoding="utf-8") == "{}"


# --- (c) would-be delta without writing --------------------------------------


def test_step_ac01_check_only_reports_would_be_keys(rb, tmp_path, monkeypatch):
    root = _root(tmp_path)
    (root / _MANIFEST).write_text(
        json.dumps({"alpha/a.md": "1", "alpha/b.md": "2"}), encoding="utf-8"
    )
    monkeypatch.setattr(
        rb, "_render_matrix",
        lambda *a, **k: {"alpha/a.md": "1", "alpha/b.md": "3", "alpha/c.md": "4"},
    )

    result = rb.step_ac01(root, {"check_only": True}, lambda *a, **k: None)

    assert result.wrote == 2
    assert result.keys == ("alpha/b.md", "alpha/c.md")
    assert result.files == (_MANIFEST,)
    assert json.loads((root / _MANIFEST).read_text(encoding="utf-8")) == {
        "alpha/a.md": "1", "alpha/b.md": "2",
    }


def test_check_only_reports_would_be_delta(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    _patch(
        rb, pbp, monkeypatch, tmp_path,
        [
            rb.StepResult("ac01", 2, "wrote 2 of 3 hashes", "ok",
                          files=(_MANIFEST,), keys=("alpha/c.md", "alpha/b.md")),
            rb.StepResult("standalone", 1, "would write 1 file", "ok",
                          files=("standalone/agents/release.md",)),
            rb.StepResult("sync", 0, "sync", "ok"),
        ],
    )

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_DRIFT
    assert result.changed_files == ["standalone/agents/release.md", _MANIFEST]
    assert result.changed_keys == ["alpha/b.md", "alpha/c.md"]
    assert result.log is None


def test_step_result_defaults_keep_positional_shape(rb):
    step = rb.StepResult("ac01", 0, "done", "ok")

    assert step.files == () and step.keys == ()
    assert tuple(step)[:4] == ("ac01", 0, "done", "ok")


def test_entry_json_result_lists_delta(tmp_path, monkeypatch, capsys):
    import importlib.util

    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    spec = importlib.util.spec_from_file_location(
        "_rebaseline_entry_k2", _SCRIPTS / "rebaseline.py"
    )
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    pbp = entry.pipeline
    monkeypatch.setattr(
        pbp, "run_pipeline",
        lambda root, options, runner=None: pbp.PipelineResult(
            exit_code=1, changed_files=[_MANIFEST], changed_keys=["alpha/b.md"]),
    )

    assert entry.main(["--check-only", "--json", "--root", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert set(payload) == {"pre", "steps", "post", "result"}
    assert payload["result"]["changed_files"] == [_MANIFEST]
    assert payload["result"]["changed_keys"] == ["alpha/b.md"]


# --- write mode: the idempotency pass now sees standalone drift (F1) ----------


def test_write_mode_residual_standalone_drift_exits_six(rb, pbp, tmp_path, monkeypatch):
    """The check-only second pass reports standalone drift as wrote>0 (dry-run),
    no longer as a swallowed ``--check`` failure: residual drift -> exit 6."""
    root = _root(tmp_path)
    passes = iter([
        [rb.StepResult("standalone", 1, "render-standalone", "ok")],
        [rb.StepResult("standalone", 1, "would write 1 file(s)", "ok",
                       files=("standalone/agents/release.md",))],
    ])
    events = _patch(rb, pbp, monkeypatch, tmp_path, [])
    monkeypatch.setattr(
        rb, "run_steps", lambda root_, options, runner: next(passes)
    )
    monkeypatch.setattr(
        pbp, "_changed_files",
        lambda root_, pf, runner: ["standalone/agents/release.md"],
    )
    monkeypatch.setattr(pbp, "append_log", lambda root_, entry: None)

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_RESIDUAL
    assert result.residual == ["standalone: would write 1 file(s)"]
    assert "verify" in events
