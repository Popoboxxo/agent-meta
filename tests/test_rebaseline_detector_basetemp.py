"""K3: pytest detectors of the rebaseline helper carry an explicit ``--basetemp``.

Without ``--basetemp`` pytest falls back to ``<TMPDIR or /tmp>/pytest-of-<user>``.
The detector argv must instead derive from the project's resolved pytest
basetemp (``repo_containment.tmp-sink.system-temp-exception`` via
``lib.tmp_paths.resolve_tmp_paths``) as a sibling ``<basetemp>-rebaseline``:
pytest wipes a given ``--basetemp`` before each run, so a subdirectory of a
suite basetemp would vanish mid-run.

The runner is always a fake: no test spawns a real detector.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
_CONFIG_REL = Path(".meta-config") / "project.yaml"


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


def _write_root(root: Path, temp_root: Path) -> None:
    """Minimal tree: a project config with an explicit temp-root plus pin paths."""
    config = root / _CONFIG_REL
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        "repo_containment:\n"
        "  tmp-sink:\n"
        "    enabled: true\n"
        "    path: .tmp\n"
        "    system-temp-exception:\n"
        "      enabled: true\n"
        "      reason: pytest basetemp must stay outside the repo\n"
        "      pytest-basetemp: true\n"
        "      temp-root: {}\n".format(temp_root.as_posix()),
        encoding="utf-8",
    )
    for rel in (
        "tests/fixtures/ac01-baseline/hashes.json",
        "tests/fixtures/topology-golden/schema-property-paths.json",
        "tests/test_context_budgets.py",
        ".meta-config/generated-file-hashes.json",
    ):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("fixture", encoding="utf-8")


def _pytest_cmds(cmds):
    return [cmd for cmd in cmds if "pytest" in cmd]


def _basetemp_of(cmd):
    for index, part in enumerate(cmd):
        if part == "--basetemp":
            return cmd[index + 1]
        if part.startswith("--basetemp="):
            return part.split("=", 1)[1]
    return None


def test_pytest_detectors_carry_project_basetemp(rb, tmp_path):
    root = tmp_path / "repo"
    temp_root = tmp_path / "systemp"
    _write_root(root, temp_root)
    cmds = []

    def runner(cmd, cwd=None):
        cmds.append(list(cmd))
        return SimpleNamespace(returncode=0)

    rb.impact_report(root, runner=runner)

    pytest_cmds = _pytest_cmds(cmds)
    assert pytest_cmds, "expected at least one pytest detector"
    for cmd in pytest_cmds:
        basetemp = _basetemp_of(cmd)
        assert basetemp is not None, "detector without --basetemp: {}".format(cmd)
        path = Path(basetemp)
        assert path.is_absolute()
        assert temp_root in path.parents, basetemp
        assert path.name == "pytest-agent-meta-rebaseline"
        # Only the part below the configured temp-root is ours: in CI the
        # suite's own tmp_path already contains `pytest-of-<user>`.
        assert "pytest-of-" not in path.relative_to(temp_root).as_posix()
        # the detector node id stays the last argv element (dedup tests rely on it)
        assert cmd[-1].startswith("tests/")


def test_pytest_detectors_do_not_write_cache_into_repo(rb, tmp_path):
    root = tmp_path / "repo"
    _write_root(root, tmp_path / "systemp")
    cmds = []

    def runner(cmd, cwd=None):
        cmds.append(list(cmd))
        return SimpleNamespace(returncode=0)

    rb.impact_report(root, runner=runner)

    for cmd in _pytest_cmds(cmds):
        joined = " ".join(cmd)
        assert "-p no:cacheprovider" in joined, cmd


def test_sync_detectors_are_unchanged(rb, tmp_path):
    root = tmp_path / "repo"
    _write_root(root, tmp_path / "systemp")
    cmds = []

    def runner(cmd, cwd=None):
        cmds.append(list(cmd))
        return SimpleNamespace(returncode=0)

    rb.impact_report(root, runner=runner)

    sync_cmds = [cmd for cmd in cmds if any(p.endswith("sync.py") for p in cmd)]
    assert sync_cmds
    for cmd in sync_cmds:
        assert _basetemp_of(cmd) is None


def test_detector_basetemp_honours_repo_convention(rb):
    """For this repository: sibling of the resolver's pytest basetemp."""
    from lib.config import load_config
    from lib.tmp_paths import resolve_tmp_paths

    expected = resolve_tmp_paths(
        _REPO_ROOT, load_config(_REPO_ROOT / _CONFIG_REL)
    ).pytest_basetemp
    value = rb.detector_basetemp(_REPO_ROOT)

    assert value == os.path.normpath(expected) + "-rebaseline"
    # never below the suite basetemp (pytest would wipe it mid-run)
    assert not Path(value).is_relative_to(Path(expected))
    assert not Path(value).resolve().is_relative_to(_REPO_ROOT.resolve())


def test_detector_basetemp_without_config_is_none(rb, tmp_path):
    """No loadable config: no invented location (pytest default stays)."""
    assert rb.detector_basetemp(tmp_path / "missing") is None


def test_detector_basetemp_invalid_config_is_none(rb, tmp_path):
    """load_config exits (SystemExit) on an invalid config: no --basetemp."""
    root = tmp_path / "repo"
    config = root / _CONFIG_REL
    config.parent.mkdir(parents=True)
    config.write_text("repo_containment: [unclosed\n", encoding="utf-8")
    cmds = []

    def runner(cmd, cwd=None):
        cmds.append(list(cmd))
        return SimpleNamespace(returncode=0)

    (root / "tests").mkdir()
    (root / "tests" / "test_context_budgets.py").write_text("x", encoding="utf-8")

    assert rb.detector_basetemp(root) is None
    rb.impact_report(root, runner=runner)
    assert _pytest_cmds(cmds)
    assert all(_basetemp_of(cmd) is None for cmd in _pytest_cmds(cmds))


def test_pipeline_warns_when_basetemp_falls_back(rb, tmp_path, monkeypatch):
    from lib import rebaseline_pipeline as pbp

    root = tmp_path / "repo"
    config = root / _CONFIG_REL
    config.parent.mkdir(parents=True)
    config.write_text("repo_containment: [unclosed\n", encoding="utf-8")
    monkeypatch.setattr(pbp, "_scratch_dir", lambda r, o: tmp_path / "scratch")
    monkeypatch.setattr(
        rb, "preflight", lambda r, o, run: rb.Preflight("origin/main", "", [])
    )
    monkeypatch.setattr(rb, "impact_report", lambda r, run: [])
    monkeypatch.setattr(rb, "run_steps", lambda r, o, run: [])
    monkeypatch.setattr(pbp, "_changed_files", lambda r, pf, run: [])
    monkeypatch.setattr(pbp, "_changed_sources", lambda r, pf, run: [])

    result = pbp.run_pipeline(root, {"check_only": True})

    assert any("basetemp" in warning for warning in result.warnings)


def test_pipeline_no_basetemp_warning_with_valid_config(rb, tmp_path, monkeypatch):
    from lib import rebaseline_pipeline as pbp

    root = tmp_path / "repo"
    _write_root(root, tmp_path / "systemp")
    monkeypatch.setattr(pbp, "_scratch_dir", lambda r, o: tmp_path / "scratch")
    monkeypatch.setattr(
        rb, "preflight", lambda r, o, run: rb.Preflight("origin/main", "", [])
    )
    monkeypatch.setattr(rb, "impact_report", lambda r, run: [])
    monkeypatch.setattr(rb, "run_steps", lambda r, o, run: [])
    monkeypatch.setattr(pbp, "_changed_files", lambda r, pf, run: [])
    monkeypatch.setattr(pbp, "_changed_sources", lambda r, pf, run: [])

    result = pbp.run_pipeline(root, {"check_only": True})

    assert not any("basetemp" in warning for warning in result.warnings)
