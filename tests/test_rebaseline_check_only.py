"""K2: ``rebaseline.py --check-only`` is a write-free dry run with drift exit 1.

Spec SPEC-rebaseline-helper-2026-11-15 C2/C3 and Datenfluss "Check-only":
steps 1-7 compute in scratch or with ``--dry-run``, no write outside the
scratch sink, exit 1 on drift, otherwise 0; the idempotency pass (8), the
verification (9) and the log (10) are write-mode steps.

Most tests here mock the runner. The ``#1475`` measurement tests at the bottom
of the file do NOT: they spawn a real ``sync.py`` subprocess in a throwaway
checkout, because the bug they pin survived exactly behind the mocked
``StepResult`` the earlier tests use. ``tests/test_rebaseline_measure_overlay.py``
drives real subprocesses throughout.
"""
from __future__ import annotations

import json
import os
import subprocess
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


def test_check_only_consumes_iterator_run_steps(rb, pbp, tmp_path, monkeypatch):
    root = _root(tmp_path)
    _patch(rb, pbp, monkeypatch, tmp_path, [])

    def iterator_steps(root_, options, runner):
        yield rb.StepResult(
            "standalone", 1, "would write 1 file", "ok",
            files=("standalone/agents/release.md",), keys=("alpha/a.md",),
        )

    monkeypatch.setattr(rb, "run_steps", iterator_steps)

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_DRIFT
    assert result.changed_files == ["standalone/agents/release.md"]
    assert result.changed_keys == ["alpha/a.md"]
    assert len(result.steps) == 1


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
# Check-only keeps a snapshot (#1434) but restore only rewrites files whose
# bytes actually changed, so untouched artifacts keep their mtime.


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


def test_check_only_rolls_back_an_accidental_write(rb, pbp, tmp_path, monkeypatch):
    """#1434 F5: check-only keeps its snapshot, so a stray write is undone.

    The step reports an ok gate but writes allowlisted artifacts anyway -- the
    run must still leave the checkout exactly as it found it, while drifting
    (exit 1) because ``wrote`` is non-zero.
    """
    root = _root(tmp_path)
    manifest = root / _MANIFEST
    standalone = root / "standalone" / "agents" / "release.md"
    standalone.parent.mkdir(parents=True)
    standalone.write_text("old", encoding="utf-8")
    untouched = root / "AGENTS.md"
    untouched.write_text("untouched\n", encoding="utf-8")
    stamp = _stamp(untouched)
    _patch(rb, pbp, monkeypatch, tmp_path, [])

    def steps_that_write(root_, options, runner):
        manifest.write_text('{"x": "1"}', encoding="utf-8")
        standalone.write_text("clobbered", encoding="utf-8")
        return [rb.StepResult("ac01", 1, "wrote 1 hash", "ok")]

    monkeypatch.setattr(rb, "run_steps", steps_that_write)

    result = pbp.run_pipeline(root, {"check_only": True})

    assert result.exit_code == rb.EXIT_DRIFT
    assert manifest.read_text(encoding="utf-8") == "{}"
    assert standalone.read_text(encoding="utf-8") == "old"
    # The untouched artifact is in the snapshot but was never rewritten.
    assert untouched.stat().st_mtime_ns == stamp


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


# --- #1475: check-only must measure the two hash sinks -----------------------
#
# The bug's signature: the same hash-affecting edit reported
# ``changed_keys: []`` in check-only and three keys in write mode, because
# ``step_sync`` ran ``sync.py --dry-run`` (whose hash-capture stages no-op) and
# returned no ``keys`` at all, while ``would_be_delta`` only unions
# ``step.files``/``step.keys``. These tests drive a REAL sync subprocess in a
# throwaway project -- no mocked ``StepResult`` -- so the regression cannot
# survive behind the mocks the original test used.


#: Top-level entries of the framework checkout the sync needs to render.
_CHECKOUT_ENTRIES = (
    "scripts", "agents", "rules", "snippets", "commands", "templates",
    "config", "platform-configs", "speech", "standalone", "hooks",
    "VERSION", "CHANGELOG.md",
)


def _sync_project(tmp_path: Path) -> Path:
    """A real framework checkout (copy) driven by the fixture project config.

    ``step_sync`` runs ``<root>/scripts/sync.py``, so the root has to be a
    checkout -- not a bare project directory. The copy carries the fixture
    ``project.yaml`` and no generated provider output, so the first write sync
    has to render the full surface and the sidecars start out real.
    """
    import shutil

    repo = Path(__file__).resolve().parents[1]
    project = tmp_path / "checkout"
    project.mkdir()
    for entry in _CHECKOUT_ENTRIES:
        source = repo / entry
        target = project / entry
        if source.is_dir():
            shutil.copytree(
                source, target, symlinks=True,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", "*.sync-backup-*"))
        elif source.is_file():
            shutil.copy2(source, target)
    fixture = Path(__file__).resolve().parent / "fixtures" / "active-set" / "p10"
    (project / ".meta-config").mkdir()
    shutil.copy(fixture / ".meta-config" / "project.yaml",
                project / ".meta-config" / "project.yaml")
    # The sync subprocess writes byte-code into the copy; never let that reach
    # the diff gate (it is not a generated artifact of the measured step).
    (project / ".gitignore").write_text("__pycache__/\n*.pyc\n.tmp/\nsync.log\n",
                                        encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    git_commit(project, "baseline")
    return project


def git_commit(root: Path, message: str) -> None:
    """Stage everything and commit (``preflight`` blocks on dirty artifacts)."""
    _git(root, "add", "-A")
    _git(root, "-c", "user.email=test@example.com", "-c", "user.name=test",
         "commit", "-q", "-m", message)


def _primed_project(tmp_path: Path) -> Path:
    """A checkout with a real, committed baseline (both hash sidecars on disk)."""
    project = _sync_project(tmp_path)
    assert subprocess.run(
        [sys.executable, str(project / "scripts" / "sync.py"), "--config",
         str(project / ".meta-config" / "project.yaml"), "--init"],
        cwd=project, capture_output=True, timeout=600,
    ).returncode == 0
    git_commit(project, "generated baseline")
    return project


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _non_default_sink_project(tmp_path: Path) -> Path:
    """A primed checkout whose ``repo_containment.tmp-sink.path`` is NOT ``.tmp``.

    Every existing rebaseline test (and the ``p10`` fixture) uses the default
    sink, which is exactly why the hardcoded report path survived review: the
    sync's own containment check accepts ``.tmp/...`` there. A project that
    reconfigures the sink rejects that literal with exit 2.
    """
    project = _sync_project(tmp_path)
    cfg = project / ".meta-config" / "project.yaml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8")
        + "repo_containment:\n  tmp-sink:\n    path: .work\n",
        encoding="utf-8",
    )
    gitignore = project / ".gitignore"
    gitignore.write_text(
        gitignore.read_text(encoding="utf-8") + ".work/\n", encoding="utf-8")
    git_commit(project, "reconfigure the tmp sink")
    assert subprocess.run(
        [sys.executable, str(project / "scripts" / "sync.py"), "--config",
         str(cfg), "--init"],
        cwd=project, capture_output=True, timeout=600,
    ).returncode == 0
    git_commit(project, "generated baseline on the .work sink")
    return project


def test_step_sync_check_only_derives_the_report_from_the_configured_sink(rb, tmp_path):
    """#1475 regression: the report path must follow ``tmp-sink.path``.

    The step hardcoded ``.tmp/rebaseline/...`` while ``sync.py`` validates the
    ``--hash-report`` argument against the *configured* sink, so a project with
    ``tmp-sink.path: .work`` got exit 2 (``sync.hash-report.out-outside-tmp-sink``)
    and check-only reported a failed gate for an unchanged tree.
    """
    project = _non_default_sink_project(tmp_path)

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok", measured
    assert measured.files == () and measured.keys == ()


def test_pipeline_check_only_on_a_non_default_sink_exits_ok(rb, pbp, tmp_path):
    """Same regression through ``run_pipeline`` (the real CLI options shape)."""
    project = _non_default_sink_project(tmp_path)

    result = pbp.run_pipeline(project, {"steps": ["sync"], "check_only": True})

    assert result.exit_code == rb.EXIT_OK, result.warnings
    assert [step.gate for step in result.steps] == ["ok"]
    assert result.changed_files == [] and result.changed_keys == []


def test_step_sync_check_only_refuses_a_disabled_sink(rb, tmp_path):
    """A disabled sink cannot host the report: fail loudly, write nowhere."""
    root = _root(tmp_path)
    config = {"repo_containment": {"tmp-sink": {"enabled": False}}}

    with pytest.raises(rb.RebaselineError, match="tmp sink disabled"):
        rb.step_sync(root, {"check_only": True, "config": config}, lambda *a, **k: None)


def _hash_affecting_edit(project: Path) -> None:
    """Change a variable that every rendered agent body interpolates."""
    cfg = project / ".meta-config" / "project.yaml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8")
        + 'variables:\n  PROJECT_GOAL: "Deliver the verification contract."\n',
        encoding="utf-8",
    )


def _sidecar_keys(project: Path, name: str) -> dict:
    path = project / ".meta-config" / name
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("hashes", {})
    except (OSError, ValueError):
        return {}


def test_step_sync_check_only_measures_the_same_keys_as_write_mode(rb, tmp_path):
    """#1475: identical edit -> identical non-empty ``changed_keys`` in both modes."""
    project = _sync_project(tmp_path)
    # Prime the baseline sidecars with a real writing sync.
    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"

    _hash_affecting_edit(project)
    before = {
        name: _sidecar_keys(project, name)
        for name in ("generated-file-hashes.json", "context-hashes.json")
    }

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    # Check-only writes nothing: the sidecars still hold the pre-edit baseline.
    after = {
        name: _sidecar_keys(project, name)
        for name in ("generated-file-hashes.json", "context-hashes.json")
    }
    assert after == before
    assert measured.keys, "check-only measured no hash keys at all (bug signature)"
    assert ".meta-config/generated-file-hashes.json" in measured.files

    written = rb.step_sync(project, {"check_only": False}, subprocess.run)
    assert written.gate == "ok"

    # Ground truth: the keys the write step actually re-valued on disk. The
    # write step names the files it touched, not the keys, so the observed
    # sidecar delta is what both modes have to agree with.
    observed = set()
    for name, old in before.items():
        new = _sidecar_keys(project, name)
        observed |= {key for key in set(old) | set(new) if old.get(key) != new.get(key)}
    assert observed, "the edit changed no hash key -- the fixture edit is inert"
    assert set(measured.keys) == observed


def test_step_sync_check_only_keeps_the_project_untouched(rb, tmp_path):
    """#1475 companion: the measurement must not write to the project tree."""
    project = _sync_project(tmp_path)
    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"
    _hash_affecting_edit(project)
    before = _porcelain(project)

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok"
    assert _porcelain(project) == before


#: Byte-code caches are rewritten by any import, not by the measured step.
_PORCELAIN_NOISE = ("__pycache__/", ".pyc", ".pytest_cache/")


def _porcelain(root: Path) -> list:
    result = subprocess.run(["git", "status", "--porcelain", "-uall"],
                            cwd=root, capture_output=True, text=True, encoding="utf-8")
    return sorted(
        line for line in result.stdout.splitlines()
        if line.strip() and not any(n in line for n in _PORCELAIN_NOISE)
    )


def test_pipeline_check_only_and_write_mode_report_the_same_changed_keys(rb, pbp, tmp_path):
    """#1475 end-to-end through ``run_pipeline``: the reported delta must agree.

    The original bug surfaced here -- ``changed_keys: []`` in check-only next to
    three keys in write mode -- so the assertion is on the pipeline result, not
    on a step. Both runs see the same edit; only the mode differs.
    """
    project = _primed_project(tmp_path)
    _hash_affecting_edit(project)

    # The edit is a project *variable*, which fans out into the provider agent
    # bodies -- so the diff gate has to be told that surface is expected. The
    # point of the test is the reported delta, not the gate's default posture.
    options = {
        "steps": ["sync"],
        "scratch": project / ".tmp" / "rebaseline",
        "expect": [".claude/**", "docs/**", ".gitignore", "CLAUDE.md", "sync.log*"],
        "expect_key": ["*"],
    }
    measured = pbp.run_pipeline(project, dict(options, check_only=True))
    measured_keys = list(measured.changed_keys)

    written = pbp.run_pipeline(project, dict(
        options,
        reason="intentional rebaseline for the #1475 parity check",
        skip_verify=True,
    ))

    assert measured_keys, "check-only reported an empty changed_keys (bug signature)"
    assert measured.exit_code in (rb.EXIT_OK, rb.EXIT_DRIFT)
    assert written.exit_code == rb.EXIT_OK, written.warnings
    assert set(measured_keys) == set(written.changed_keys)
