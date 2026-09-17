"""Regression test: --check must force --dry-run so CI never gets real writes.

Run: python -m pytest tests/test_sync_check_flag.py -v
"""

import json
import shutil
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from sync import _normalize_check_dry_run


def test_check_without_dry_run_forces_dry_run():
    args = Namespace(check=True, dry_run=False)
    _normalize_check_dry_run(args)
    assert args.dry_run is True


def test_check_with_dry_run_stays_dry_run():
    args = Namespace(check=True, dry_run=True)
    _normalize_check_dry_run(args)
    assert args.dry_run is True


def test_no_check_leaves_dry_run_untouched():
    args = Namespace(check=False, dry_run=False)
    _normalize_check_dry_run(args)
    assert args.dry_run is False


def _git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True,
    )


def _sync(root, *args):
    return subprocess.run(
        [sys.executable, str(_SCRIPTS_DIR / "sync.py"), *args],
        cwd=root, capture_output=True, text=True, timeout=120,
    )


@pytest.fixture
def synced_project(tmp_path):
    """Generate a real project, then index only its shared outputs."""
    _git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text(".claude/\n", encoding="utf-8")
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    shutil.copyfile(
        _REPO_ROOT / "tests/scenarios/configs/01-minimal-claude.project.yaml",
        config_dir / "project.yaml",
    )
    result = _sync(tmp_path, "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    result = _sync(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    _git(tmp_path, "add", ".")
    return tmp_path


def test_check_fresh_clone_ignores_missing_local_outputs(synced_project):
    root = synced_project
    baseline = root / ".meta-config/generated-file-hashes.json"
    before = baseline.read_bytes()
    assert any(path.startswith(".claude/") for path in json.loads(before)["hashes"])
    shutil.rmtree(root / ".claude")

    result = _sync(root, "--check")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not (root / ".claude").exists()
    assert baseline.read_bytes() == before
    assert not _git(root, "diff", "--name-only").stdout


def test_check_stale_local_output_is_informational(synced_project):
    root = synced_project
    target = next((root / ".claude/agents").glob("*.md"))
    target.write_text("stale local content\n", encoding="utf-8")
    baseline = root / ".meta-config/generated-file-hashes.json"
    before = baseline.read_bytes()

    result = _sync(root, "--check")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "not synced (local only)" in result.stdout
    assert "generated-file-drift:" not in result.stderr
    assert target.read_text(encoding="utf-8") == "stale local content\n"
    assert baseline.read_bytes() == before
    assert not list(target.parent.glob("*.sync-backup-*"))

    # Normal sync still protects ignored edits and refreshes the full baseline.
    result = _sync(root)
    assert result.returncode == 0, result.stdout + result.stderr
    backups = list(target.parent.glob(f"{target.name}.sync-backup-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "stale local content\n"
    assert target.relative_to(root).as_posix() in json.loads(
        baseline.read_bytes()
    )["hashes"]


@pytest.mark.parametrize("missing", [False, True], ids=["stale", "deleted"])
@pytest.mark.parametrize("ignored", [False, True], ids=["context", "force-added"])
def test_check_tracked_drift_fails(synced_project, missing, ignored):
    root = synced_project
    target = (next((root / ".claude/agents").glob("*.md"))
              if ignored else root / "CLAUDE.md")
    _git(root, "add", "-f", str(target))
    if missing:
        target.unlink()
    else:
        target.write_text("stale tracked content\n", encoding="utf-8")

    result = _sync(root, "--check")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "out of sync" in result.stderr
    assert target.exists() is not missing
    if not missing:
        assert target.read_text(encoding="utf-8") == "stale tracked content\n"


def test_tracked_check_filters_early_actions_and_untracked_files(tmp_path):
    from lib.log import SyncLog

    _git(tmp_path, "init", "-q")
    tracked = tmp_path / "generated/file.md"
    tracked.parent.mkdir()
    tracked.write_text("tracked", encoding="utf-8")
    _git(tmp_path, "add", ".")
    log = SyncLog()
    log.action("UPDATE", "generated/file.md", "early schema action")
    log.action("INIT", "untracked.md", "early local action")
    log.enable_tracked_check(tmp_path)

    assert len(log.actions) == 1
    assert "generated/file.md" in log.actions[0]
    assert "not synced (local only)" in log.infos[0]
    assert log.checks_target(str(tracked))
    assert log.checks_target("generated")
    assert not log.checks_target("generated/local.md")
    assert not log.checks_target("untracked.md")
    tracked.unlink()
    assert log.checks_target("generated/file.md")


@pytest.mark.parametrize("failure", ["not-repo", "missing-git", "timeout"])
def test_tracked_check_git_failure_is_closed(tmp_path, monkeypatch, failure):
    from lib.io import SyncError
    from lib.log import SyncLog

    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    if failure != "not-repo":
        def fail(*args, **kwargs):
            if failure == "missing-git":
                raise FileNotFoundError("git")
            raise subprocess.TimeoutExpired("git", 10)
        monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(SyncError, match="cannot determine git-tracked files"):
        SyncLog().enable_tracked_check(tmp_path)
