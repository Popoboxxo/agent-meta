"""Tests for the generated platform-defaults snapshot in the managed .gitignore
block (#1073).

`.meta-config/platform-defaults.resolved.yaml` is a pure snapshot without a CI
contract, so the managed block must ignore it unconditionally -- on the
dedicated-context (exact) path and on the additive non-dedicated path alike.
"""
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pytest

from lib.artifact_status import RESOLVED_RELPATH as ARTIFACT_RESOLVED_RELPATH
from lib.context import ensure_gitignore_entries
from lib.generated_file_drift import PLATFORM_DEFAULTS_RESOLVED_REL
from lib.gitignore import (
    FRAMEWORK_GENERATED_ENTRIES,
    GITIGNORE_BLOCK_BEGIN,
    GITIGNORE_BLOCK_END,
    compute_base_gitignore_entries,
    framework_baseline_entries,
)
from lib.log import SyncLog

_PC = {"Claude": {"has_dedicated_context_file": True, "agents_dir": ".claude/agents",
                  "gitignore_entries": [".claude/settings.local.json"]}}


def test_constant_matches_drift_module():
    # Pinned instead of imported from lib.gitignore to avoid a cycle risk; the
    # drift scanner and the gitignore writer must agree on the same path.
    assert FRAMEWORK_GENERATED_ENTRIES == (
        PLATFORM_DEFAULTS_RESOLVED_REL, str(ARTIFACT_RESOLVED_RELPATH))


@pytest.mark.parametrize("cfg", [{}, {"generated": True}, {"ignore-provider-dirs": True},
                                 {"ignore-provider-dirs": True, "generated": True}])
def test_platform_defaults_snapshot_in_base_entries(cfg):
    entries = compute_base_gitignore_entries(["Claude"], _PC, cfg)
    assert PLATFORM_DEFAULTS_RESOLVED_REL in entries


def test_non_dedicated_framework_baseline_contains_snapshot():
    assert framework_baseline_entries() == [
        "sync.log", "*.sync-backup-*", PLATFORM_DEFAULTS_RESOLVED_REL,
        str(ARTIFACT_RESOLVED_RELPATH),
        ".meta-config/project.yaml.local", "agent-meta.config.yaml.local",
        "*.user-backup-*"]


def test_local_overlay_entries_ignored_on_both_paths():
    """#832: the .local overlay is never committed, exact and additive path alike."""
    from lib.gitignore import FRAMEWORK_LOCAL_ENTRIES

    assert FRAMEWORK_LOCAL_ENTRIES == (
        ".meta-config/project.yaml.local", "agent-meta.config.yaml.local",
        "*.user-backup-*")
    exact = compute_base_gitignore_entries(["Claude"], _PC, {})
    for entry in FRAMEWORK_LOCAL_ENTRIES:
        assert entry in exact
        assert entry in framework_baseline_entries()


def test_git_check_ignore_matches_entry(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(
        PLATFORM_DEFAULTS_RESOLVED_REL + "\n", encoding="utf-8")
    r = subprocess.run(
        ["git", "check-ignore", "-q", PLATFORM_DEFAULTS_RESOLVED_REL], cwd=tmp_path)
    assert r.returncode == 0


def test_written_managed_block_contains_and_ignores_snapshot(tmp_path):
    """C1 integration: round-trip compute -> ensure_gitignore_entries -> git.

    The unit assertions above cover the computed entry list and a hand-written
    .gitignore line; neither proves that the entry the syncer actually WRITES
    reaches the managed block (and therefore that git ignores the generated
    snapshot on a real project). This drives the real writer and then asks git.
    """
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    entries = compute_base_gitignore_entries(["Claude"], _PC, {})
    assert PLATFORM_DEFAULTS_RESOLVED_REL in entries

    ensure_gitignore_entries(
        tmp_path, SyncLog(), dry_run=False, exact_entries=entries)

    written = (tmp_path / ".gitignore").read_text(encoding="utf-8")
    begin = written.index(GITIGNORE_BLOCK_BEGIN)
    end = written.index(GITIGNORE_BLOCK_END)
    assert begin < end, written
    block_lines = written[begin:end].splitlines()
    assert PLATFORM_DEFAULTS_RESOLVED_REL in block_lines, written

    r = subprocess.run(
        ["git", "check-ignore", "-q", PLATFORM_DEFAULTS_RESOLVED_REL],
        cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, f"git check-ignore rc={r.returncode} out={r.stdout!r} err={r.stderr!r}\n{written}"


def test_artifact_locations_snapshot_is_ignored(tmp_path):
    """Issue #1186 T15: the Stage 14c data file is a gitignored runtime snapshot."""
    rel = str(ARTIFACT_RESOLVED_RELPATH)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    entries = compute_base_gitignore_entries(["Claude"], _PC, {})
    assert rel in entries
    assert rel in framework_baseline_entries()

    ensure_gitignore_entries(tmp_path, SyncLog(), dry_run=False, exact_entries=entries)
    written = (tmp_path / ".gitignore").read_text(encoding="utf-8")
    begin = written.index(GITIGNORE_BLOCK_BEGIN)
    end = written.index(GITIGNORE_BLOCK_END)
    assert rel in written[begin:end].splitlines(), written

    r = subprocess.run(
        ["git", "check-ignore", "-q", rel], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, f"git check-ignore rc={r.returncode} {r.stderr!r}\n{written}"
