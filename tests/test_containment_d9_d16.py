"""Containment decisions D9 (link/junction cleanup) and D16 (fail-closed links).

* **D9** -- ``cleanup: on-sync`` must never delete a junction or symlink, and
  must never delete *through* one: a Windows junction removal deletes the
  target's contents, and unlinking a link is still an unrequested mutation of
  an entry the operator created deliberately. Such entries (and directories
  that hold one at any depth) are reported in ``TmpSinkCleanupOutcome.skipped``
  instead, in both the real and the dry-run pass. ``removed`` must stay exact:
  only entries that are really gone.

* **D16** -- ``_is_link_or_junction`` is fail-closed: an ``lstat``/``stat``
  error that leaves the entry type unknown counts as "link/junction", so the
  caller refuses the path instead of writing through it. Only a provably
  absent entry (``ENOENT``/``ENOTDIR``) counts as "not a link" -- otherwise the
  sink could never be created, because the check runs before ``makedirs``.

Review follow-ups on the same batch (F1-F8):

* F1  use-time re-check of the resolved sink -- a sink swapped for a
  link/junction after resolution makes cleanup refuse and warn instead of
  deleting the target's contents.
* F2  a tree skipped for a nested link reports the offending path
  (``skipped_links``), not only the top-level directory.
* F3  the tree walk treats ``ENOENT``/``ENOTDIR`` as "vanished", not as
  link-bearing.
* F4  a link discovered at delete time is skipped and reported, not fatal;
  unsupported entry types keep aborting.
* F5  the rmtree/reparse docstring claim is stated as what is actually known.
* F6  the fail-closed tree walk is covered by a test.
* F8  ``TmpSinkError`` from ``resolve_tmp_paths`` is mapped to ``log.error`` +
  Exit 2 by the sync stage instead of escaping as a traceback.
* F7  ``rebaseline`` rmtree bypass -- closed by
  ``lib/rebaseline_scratch_guard.py`` (scratch sink is never deleted or
  created through a link/junction, provisioned one level at a time); tests in
  ``tests/test_rebaseline_scratch_link_guard.py``. Remaining limit: a link
  planted *inside* the tree after the pre-check walk is not caught (delete-time
  re-check covers the top-level entry only) -- documented in
  ``docs/concepts/repo-containment-prison-mode.md`` §6.2 point 11.

Run: python3 -m pytest tests/test_containment_d9_d16.py -q
"""

from __future__ import annotations

import argparse
import errno
import os
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import lib.repo_containment as rc  # noqa: E402
import lib.sync_pipeline as sp  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_POSIX_ONLY = pytest.mark.skipif(
    os.name == "nt", reason="needs POSIX symlink semantics"
)


def _on_sync():
    return rc.resolve_effective_repo_containment(
        {"repo_containment": {"enabled": True, "tmp-sink": {"cleanup": "on-sync"}}}
    )


def _sink(tmp_path: Path) -> Path:
    sink = tmp_path / ".tmp"
    sink.mkdir()
    return sink


# ---------------------------------------------------------------------------
# D16 -- _is_link_or_junction fails closed on stat errors
# ---------------------------------------------------------------------------


class _RaisingPathmod:
    """Minimal ``os.path`` stand-in whose ``islink`` always fails."""

    def __init__(self, exc: BaseException) -> None:
        self._exc = exc

    def islink(self, path: str) -> bool:  # noqa: ARG002 - signature parity
        raise self._exc


def test_d16_enoent_is_not_a_link(tmp_path):
    """A provably absent entry has nothing to follow -- the sink must be creatable."""
    missing = os.fspath(tmp_path / "does-not-exist")
    assert rc._is_link_or_junction(missing) is False


def test_d16_enoent_from_islink_is_not_a_link(tmp_path):
    exc = FileNotFoundError(errno.ENOENT, "No such file or directory")
    pathmod = _RaisingPathmod(exc)
    assert rc._is_link_or_junction(os.fspath(tmp_path / "absent"), pathmod) is False


def test_d16_enotdir_is_not_a_link(tmp_path):
    exc = NotADirectoryError(errno.ENOTDIR, "Not a directory")
    pathmod = _RaisingPathmod(exc)
    assert rc._is_link_or_junction(os.fspath(tmp_path / "a" / "b"), pathmod) is False


def test_d16_eacces_from_islink_fails_closed(tmp_path):
    exc = PermissionError(errno.EACCES, "Permission denied")
    pathmod = _RaisingPathmod(exc)
    assert rc._is_link_or_junction(os.fspath(tmp_path / "x"), pathmod) is True


def test_d16_errno_less_error_fails_closed(tmp_path):
    """``ValueError`` (embedded NUL) has no errno -> unknown type -> link."""
    pathmod = _RaisingPathmod(ValueError("embedded null byte"))
    assert rc._is_link_or_junction(os.fspath(tmp_path / "x"), pathmod) is True


def test_d16_stat_failure_in_reparse_fallback_fails_closed(tmp_path, monkeypatch):
    """Without ``isjunction`` (Python < 3.12) the stat fallback decides."""
    monkeypatch.delattr(os.path, "isjunction", raising=False)
    real_stat = os.stat

    def failing_stat(path, *args, **kwargs):
        if str(path).endswith("scratch"):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", failing_stat)
    assert rc._is_link_or_junction(os.fspath(tmp_path / "scratch")) is True


def test_d16_stat_enoent_in_reparse_fallback_is_not_a_link(tmp_path, monkeypatch):
    monkeypatch.delattr(os.path, "isjunction", raising=False)
    assert rc._is_link_or_junction(os.fspath(tmp_path / "scratch")) is False


def test_d16_path_error_rejects_entry_whose_stat_fails(tmp_path, monkeypatch):
    """Fail-closed reaches the public check: the path is refused, not accepted."""
    root = tmp_path / "root"
    root.mkdir()
    real_stat = os.stat

    def failing_stat(path, *args, **kwargs):
        if str(path).endswith("scratch"):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_stat(path, *args, **kwargs)

    monkeypatch.delattr(os.path, "isjunction", raising=False)
    monkeypatch.setattr(os, "stat", failing_stat)
    error = rc.tmp_sink_path_error("scratch", root)
    assert error is not None
    assert "symlink" in error


def test_d16_real_sink_still_provisioned(tmp_path):
    """ENOENT exemption keeps the normal create path working (no regression)."""
    root = tmp_path / "root"
    root.mkdir()
    sink = rc.ensure_tmp_sink(root, _on_sync())
    assert sink is not None and sink.is_dir()


# ---------------------------------------------------------------------------
# D9 -- cleanup skips links/junctions instead of deleting them
# ---------------------------------------------------------------------------


@_POSIX_ONLY
def test_d9_symlinks_are_skipped_and_targets_survive(tmp_path):
    sink = _sink(tmp_path)
    (sink / "artifact.txt").write_text("data", encoding="utf-8")

    outside = tmp_path / "outside"
    outside.mkdir()
    victim = outside / "keep.txt"
    victim.write_text("precious", encoding="utf-8")
    (sink / "link_file").symlink_to(victim)
    (sink / "link_dir").symlink_to(outside)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == ["artifact.txt"]
    assert outcome.skipped == ["link_dir", "link_file"]
    assert outcome.performed is True
    # Nothing outside the sink was touched, and the links themselves survive.
    assert victim.read_text(encoding="utf-8") == "precious"
    assert outside.is_dir()
    assert (sink / "link_file").is_symlink()
    assert (sink / "link_dir").is_symlink()


@_POSIX_ONLY
def test_d9_dry_run_reports_the_same_skip_set(tmp_path):
    sink = _sink(tmp_path)
    (sink / "artifact.txt").write_text("data", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (sink / "link_dir").symlink_to(outside)

    dry = rc.cleanup_tmp_sink(tmp_path, _on_sync(), dry_run=True)

    assert dry is not None
    assert dry.removed == ["artifact.txt"]
    assert dry.skipped == ["link_dir"]
    assert dry.performed is False
    assert (sink / "artifact.txt").exists()
    assert (sink / "link_dir").is_symlink()


@_POSIX_ONLY
def test_d9_dangling_symlink_is_skipped_not_deleted(tmp_path):
    sink = _sink(tmp_path)
    (sink / "dangling").symlink_to(tmp_path / "missing-target")
    (sink / "artifact.txt").write_text("data", encoding="utf-8")

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == ["artifact.txt"]
    assert outcome.skipped == ["dangling"]
    assert (sink / "dangling").is_symlink()


@_POSIX_ONLY
def test_d9_directory_holding_a_nested_link_is_skipped(tmp_path):
    """``rmtree`` would unlink the nested link -- cleanup refuses the whole tree."""
    sink = _sink(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    victim = outside / "keep.txt"
    victim.write_text("precious", encoding="utf-8")
    tree = sink / "tree"
    (tree / "deep").mkdir(parents=True)
    (tree / "deep" / "plain.txt").write_text("data", encoding="utf-8")
    (tree / "deep" / "nested_link").symlink_to(victim)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == []
    assert outcome.skipped == ["tree"]
    assert outcome.performed is False
    assert victim.read_text(encoding="utf-8") == "precious"
    assert (tree / "deep" / "plain.txt").exists()
    assert (tree / "deep" / "nested_link").is_symlink()


def test_d9_plain_directory_tree_is_still_removed(tmp_path):
    """The ordinary cleanup path is unchanged (no broad behavior change)."""
    sink = _sink(tmp_path)
    tree = sink / "tree"
    (tree / "deep").mkdir(parents=True)
    (tree / "deep" / "plain.txt").write_text("data", encoding="utf-8")

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == ["tree"]
    assert outcome.skipped == []
    assert list(sink.iterdir()) == []


def test_d9_junction_like_entry_is_skipped(tmp_path, monkeypatch):
    """Junction detected through the reparse attribute (Windows modelling)."""
    sink = _sink(tmp_path)
    junction = sink / "junction"
    junction.mkdir()
    (junction / "target.txt").write_text("target data", encoding="utf-8")

    real_stat = os.stat

    class _Reparse:
        st_file_attributes = getattr(__import__("stat"), "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

    def fake_stat(path, *args, **kwargs):
        if str(path).endswith("junction"):
            return _Reparse()
        return real_stat(path, *args, **kwargs)

    monkeypatch.delattr(os.path, "isjunction", raising=False)
    monkeypatch.setattr(os, "stat", fake_stat)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == []
    assert outcome.skipped == ["junction"]
    assert (junction / "target.txt").exists()


@_POSIX_ONLY
def test_d9_remove_entry_refuses_a_link(tmp_path):
    """Defence in depth: the low-level helper never unlinks a link either."""
    outside = tmp_path / "outside.txt"
    outside.write_text("precious", encoding="utf-8")
    link = tmp_path / "link"
    link.symlink_to(outside)

    with pytest.raises(OSError):
        rc._remove_entry(link)

    assert link.is_symlink()
    assert outside.read_text(encoding="utf-8") == "precious"


@_POSIX_ONLY
def test_d9_cleanup_survives_when_only_links_exist(tmp_path):
    sink = _sink(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (sink / "link").symlink_to(outside)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == []
    assert outcome.skipped == ["link"]
    assert outcome.performed is False
    assert sink.is_dir()


# ---------------------------------------------------------------------------
# F1 -- use-time re-check of the resolved sink (TOCTOU)
# ---------------------------------------------------------------------------

@_POSIX_ONLY
@pytest.mark.parametrize("dry_run", [False, True])
def test_f1_swapped_sink_is_refused_at_use_time(tmp_path, monkeypatch, dry_run):
    """A link planted after resolution must not redirect the deletion."""
    root = tmp_path / "root"
    root.mkdir()
    sink = root / ".tmp"
    sink.mkdir()
    (sink / "artifact.txt").write_text("data", encoding="utf-8")

    outside = tmp_path / "outside"
    outside.mkdir()
    victim = outside / "keep.txt"
    victim.write_text("precious", encoding="utf-8")

    resolved_sink = Path(os.path.realpath(sink))
    real_resolve = rc._resolve_sink_dir
    swapped: list[bool] = []

    def swap_after_resolve(*args, **kwargs):
        resolved = real_resolve(*args, **kwargs)
        if not swapped and resolved == resolved_sink:
            swapped.append(True)
            sink.rename(root / ".tmp-moved")  # the real directory leaves ...
            sink.symlink_to(outside)          # ... and a link takes its place
        return resolved

    monkeypatch.setattr(rc, "_resolve_sink_dir", swap_after_resolve)

    outcome = rc.cleanup_tmp_sink(root, _on_sync(), dry_run=dry_run)

    assert swapped, "the test setup must actually have swapped the sink"
    assert outcome is not None
    assert outcome.refused_reason is not None
    assert "changed after resolution" in outcome.refused_reason
    assert outcome.removed == []
    assert outcome.skipped == []
    assert outcome.performed is False
    # Nothing outside the sink was deleted and the link was not touched.
    assert victim.read_text(encoding="utf-8") == "precious"
    assert (root / ".tmp-moved" / "artifact.txt").exists()
    assert sink.is_symlink()


def test_f1_unchanged_sink_is_not_refused(tmp_path):
    """The re-check must not break the ordinary path (non-regression)."""
    sink = _sink(tmp_path)
    (sink / "artifact.txt").write_text("data", encoding="utf-8")

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.refused_reason is None
    assert outcome.removed == ["artifact.txt"]
    assert list(sink.iterdir()) == []


def test_f1_stage_warns_instead_of_exiting_when_cleanup_refuses(tmp_path, monkeypatch):
    """The stage reports the refusal; it neither deletes nor aborts."""
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("repo_containment: {}\n", encoding="utf-8")
    (root / ".tmp").mkdir()
    config = {
        "repo_containment": {"enabled": True, "tmp-sink": {"cleanup": "on-sync"}}
    }

    def refusing_cleanup(project_root, effective, dry_run=False):
        return rc.TmpSinkCleanupOutcome(
            sink_path=Path(project_root) / ".tmp",
            cleanup=effective.cleanup,
            refused_reason="sink directory changed after resolution",
            dry_run=dry_run,
        )

    monkeypatch.setattr(sp, "cleanup_tmp_sink", refusing_cleanup)
    log = SyncLog()

    sp._sync_stage_tmp_sink(
        root, config_path, config, argparse.Namespace(dry_run=False), log
    )

    assert not log.errors, "a refused cleanup is a warning, not a failed stage"
    assert any("refused" in line and ".tmp" in line for line in log.warnings)


# ---------------------------------------------------------------------------
# F2 -- the skipped report names the offending nested path
# ---------------------------------------------------------------------------

@_POSIX_ONLY
def test_f2_nested_link_report_names_the_offending_path(tmp_path):
    sink = _sink(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("precious", encoding="utf-8")
    tree = sink / "tree" / "deep"
    tree.mkdir(parents=True)
    (tree / "nested_link").symlink_to(outside)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.skipped == ["tree"]
    assert outcome.skipped_links == ["tree/deep/nested_link"]
    assert outside.read_text(encoding="utf-8") == "precious"


@_POSIX_ONLY
def test_f2_direct_link_is_reported_as_the_entry_itself(tmp_path):
    sink = _sink(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (sink / "link_dir").symlink_to(outside)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.skipped == ["link_dir"]
    assert outcome.skipped_links == ["link_dir"]


@_POSIX_ONLY
def test_f2_unsupported_type_is_not_reported_as_a_link(tmp_path):
    sink = _sink(tmp_path)
    os.mkfifo(sink / "pipe")

    dry = rc.cleanup_tmp_sink(tmp_path, _on_sync(), dry_run=True)

    assert dry is not None
    assert dry.skipped == ["pipe"]
    assert dry.skipped_links == [], "a FIFO is not a link refusal"


@_POSIX_ONLY
def test_f2_stage_warning_names_the_nested_link(tmp_path):
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("repo_containment: {}\n", encoding="utf-8")
    tree = root / ".tmp" / "tree" / "deep"
    tree.mkdir(parents=True)
    outside = tmp_path / "outside.txt"
    outside.write_text("precious", encoding="utf-8")
    (tree / "nested_link").symlink_to(outside)
    config = {
        "repo_containment": {"enabled": True, "tmp-sink": {"cleanup": "on-sync"}}
    }
    log = SyncLog()

    sp._sync_stage_tmp_sink(
        root, config_path, config, argparse.Namespace(dry_run=False), log
    )

    assert not log.errors
    assert any("tree/deep/nested_link" in line for line in log.warnings)
    assert outside.read_text(encoding="utf-8") == "precious"
    assert (tree / "nested_link").is_symlink()


# ---------------------------------------------------------------------------
# F3 -- an entry that vanished mid-walk is not link-bearing
# ---------------------------------------------------------------------------

def test_f3_vanished_directory_during_walk_is_not_link_bearing(tmp_path, monkeypatch):
    tree = tmp_path / "tree"
    (tree / "deep").mkdir(parents=True)
    (tree / "plain.txt").write_text("data", encoding="utf-8")
    real_scandir = os.scandir

    def vanishing_scandir(path):
        if Path(path).name == "deep":
            raise FileNotFoundError(errno.ENOENT, "No such file or directory")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", vanishing_scandir)

    assert rc._tree_contains_link_or_junction(tree) is None


# ---------------------------------------------------------------------------
# F4 -- a link found at delete time is skipped, unsupported types still abort
# ---------------------------------------------------------------------------

@_POSIX_ONLY
def test_f4_link_appearing_at_delete_time_is_skipped_not_fatal(tmp_path, monkeypatch):
    """Race model: the pre-check saw a plain entry, the delete sees a link."""
    sink = _sink(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("precious", encoding="utf-8")
    late_link = sink / "late_link"
    late_link.symlink_to(outside)
    (sink / "artifact.txt").write_text("data", encoding="utf-8")

    real_is_link = rc._is_link_or_junction
    blinded = {os.fspath(late_link)}

    def racy_is_link(path, pathmod=os.path):
        key = os.fspath(path)
        if key in blinded:  # the pre-check raced and classified it as plain
            blinded.discard(key)
            return False
        return real_is_link(path, pathmod)

    monkeypatch.setattr(rc, "_is_link_or_junction", racy_is_link)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == ["artifact.txt"]
    assert outcome.skipped == ["late_link"]
    assert outcome.skipped_links == ["late_link"]
    assert late_link.is_symlink()
    assert outside.read_text(encoding="utf-8") == "precious"


@_POSIX_ONLY
def test_f4_unsupported_entry_still_aborts_the_run(tmp_path):
    sink = _sink(tmp_path)
    os.mkfifo(sink / "pipe")

    with pytest.raises(OSError) as excinfo:
        rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert not isinstance(excinfo.value, rc.LinkRefusalError)
    assert (sink / "pipe").exists()


# ---------------------------------------------------------------------------
# F6 -- the fail-closed tree walk is covered
# ---------------------------------------------------------------------------

def test_f6_unreadable_directory_fails_closed_and_is_reported(tmp_path, monkeypatch):
    sink = _sink(tmp_path)
    (sink / "tree" / "locked").mkdir(parents=True)
    real_scandir = os.scandir

    def denied_scandir(path):
        if Path(path).name == "locked":
            raise PermissionError(errno.EACCES, "Permission denied")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", denied_scandir)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync())

    assert outcome is not None
    assert outcome.removed == []
    assert outcome.skipped == ["tree"]
    assert outcome.skipped_links == ["tree/locked"]
    assert (sink / "tree" / "locked").is_dir()


# ---------------------------------------------------------------------------
# F8 -- resolution errors honour the stage's Exit-2 contract
# ---------------------------------------------------------------------------

def test_f8_resolution_error_exits_2_without_traceback(tmp_path):
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("repo_containment: {}\n", encoding="utf-8")
    config = {
        "repo_containment": {"enabled": True, "tmp-sink": {"path": "../escape"}}
    }
    log = SyncLog()

    with pytest.raises(SystemExit) as excinfo:
        sp._sync_stage_tmp_sink(
            root, config_path, config, argparse.Namespace(dry_run=False), log
        )

    assert excinfo.value.code == 2
    assert any("tmp-sink resolution failed" in line for line in log.errors)
