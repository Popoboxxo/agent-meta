"""F7: the rebaseline scratch sink never deletes or creates through a link.

``scripts/lib/rebaseline.py`` and ``scripts/lib/rebaseline_pipeline.py`` wiped
``<tmp-sink>/rebaseline`` with ``shutil.rmtree(..., ignore_errors=True)``. That
is not a guard: a Windows junction is reported as a real directory by
``DirEntry.is_dir(follow_symlinks=False)`` and never by ``os.path.islink``, so a
junction planted at (or inside) the scratch made the helper delete and
re-create *through* it, i.e. in the link's target (D9 review follow-up F7).

Covered here:

* a symlink at the scratch path is refused -- nothing is deleted, the target
  keeps its contents, and ``reset_scratch`` reports why
* junction/reparse detection is exercised on POSIX too (the platform branch is
  simulated, the refusal path is the same)
* a link nested inside the scratch tree is refused with the offending path
* a link discovered at delete time (pre-check raced) is reported, not fatal
* the sink swapped for a link after resolution is refused before ``mkdir``
* the sink swapped *while* provisioning is refused too: creation is one level
  at a time, so nothing appears in the link's target (D9 review F2)
* a relative or non-canonical sink path is normalised instead of being refused
  as "changed after resolution" (D9 review F3)
* a plain scratch directory is still wiped and re-created (no behaviour change)
* check-only and write mode both surface a refusal, and the CLI prints it as
  ``WARNING`` with exit code 2 (D9 review F5)

Run: python3 -m pytest tests/test_rebaseline_scratch_link_guard.py -q
"""

from __future__ import annotations

import errno
import os
import shutil
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import lib.repo_containment as rc  # noqa: E402
import rebaseline as cli  # noqa: E402
from lib import rebaseline as rb  # noqa: E402
from lib import rebaseline_pipeline as pbp  # noqa: E402
from lib import rebaseline_scratch_guard as guard  # noqa: E402

_POSIX_ONLY = pytest.mark.skipif(
    os.name == "nt", reason="needs POSIX symlink semantics"
)


def _sink(tmp_path: Path) -> Path:
    sink = tmp_path / ".tmp"
    sink.mkdir()
    return sink


def _precious(target: Path) -> Path:
    target.mkdir()
    (target / "keep.txt").write_text("precious", encoding="utf-8")
    return target


# ---------------------------------------------------------------------------
# refusal at the scratch path
# ---------------------------------------------------------------------------


@_POSIX_ONLY
def test_symlink_scratch_is_refused_and_target_survives(tmp_path):
    """F7: rmtree must not walk into the link's target and delete it."""
    sink = _sink(tmp_path)
    target = _precious(tmp_path / "precious")
    scratch = sink / guard.SCRATCH_DIRNAME
    scratch.symlink_to(target, target_is_directory=True)

    reason = rb.reset_scratch(scratch)

    assert reason is not None
    assert "symlink or junction" in reason
    assert scratch.is_symlink()
    assert (target / "keep.txt").read_text(encoding="utf-8") == "precious"


@_POSIX_ONLY
def test_junction_like_entry_is_refused_on_posix(tmp_path, monkeypatch):
    """The junction/reparse branch is the one ``islink`` cannot see (D9)."""
    sink = _sink(tmp_path)
    target = _precious(tmp_path / "precious")
    scratch = sink / guard.SCRATCH_DIRNAME
    scratch.mkdir()
    (scratch / "render.md").write_text("x", encoding="utf-8")
    fake_junction = {os.path.normcase(os.fspath(scratch))}
    real_isjunction = getattr(os.path, "isjunction", None)

    def isjunction(path):
        if real_isjunction is not None and real_isjunction(path):
            return True
        return os.path.normcase(os.fspath(path)) in fake_junction

    monkeypatch.setattr(os.path, "isjunction", isjunction, raising=False)

    reason = rb.reset_scratch(scratch)

    assert reason is not None
    assert "symlink or junction" in reason
    assert (scratch / "render.md").is_file()
    assert (target / "keep.txt").is_file()
    assert target.is_dir()


@_POSIX_ONLY
def test_nested_link_in_scratch_tree_is_refused_with_offending_path(tmp_path):
    sink = _sink(tmp_path)
    outside = _precious(tmp_path / "precious")
    scratch = sink / guard.SCRATCH_DIRNAME
    (scratch / "Alpha").mkdir(parents=True)
    (scratch / "Alpha" / "render.md").write_text("x", encoding="utf-8")
    link = scratch / "Alpha" / "link"
    link.symlink_to(outside, target_is_directory=True)

    reason = rb.reset_scratch(scratch)

    assert reason is not None
    assert "symlink or junction" in reason
    assert os.fspath(link) in reason  # names the entry, not only the tree root
    assert (outside / "keep.txt").is_file()
    assert scratch.is_dir()


def test_link_appearing_at_delete_time_is_refused_not_raised(tmp_path, monkeypatch):
    """Race model (D9 F4): the pre-check saw a plain entry, the delete a link."""
    sink = _sink(tmp_path)
    scratch = sink / guard.SCRATCH_DIRNAME
    scratch.mkdir()

    def refusing_remove(path):
        raise rc.LinkRefusalError(
            "refusing to delete a link or junction: {}".format(path)
        )

    monkeypatch.setattr(rc, "_remove_entry", refusing_remove)

    reason = guard.reset_scratch(scratch)

    assert reason is not None
    assert "refusing to delete" in reason
    assert scratch.is_dir()


def test_undeletable_leftover_stays_best_effort(tmp_path, monkeypatch):
    """Cleanup resilience is unchanged: only links become a refusal."""
    sink = _sink(tmp_path)
    scratch = sink / guard.SCRATCH_DIRNAME
    scratch.mkdir()

    def failing_remove(path):
        raise OSError(errno.EBUSY, "Device or resource busy")

    monkeypatch.setattr(rc, "_remove_entry", failing_remove)

    assert guard.reset_scratch(scratch) is None


# ---------------------------------------------------------------------------
# provisioning: ensure_scratch_dir must never mkdir through a link
# ---------------------------------------------------------------------------


def test_regular_scratch_is_wiped_and_recreated(tmp_path):
    """No behaviour change for a plain directory (F7 is link-only)."""
    sink = _sink(tmp_path)
    scratch = sink / guard.SCRATCH_DIRNAME
    (scratch / "Alpha").mkdir(parents=True)
    (scratch / "Alpha" / "render.md").write_text("x", encoding="utf-8")

    provisioned = rb.ensure_scratch_dir(sink)

    assert provisioned == scratch
    assert scratch.is_dir()
    assert list(scratch.iterdir()) == []  # stale render tree is gone
    assert rb.reset_scratch(scratch) is None
    assert not scratch.exists()


@_POSIX_ONLY
def test_ensure_scratch_dir_refuses_linked_scratch(tmp_path):
    sink = _sink(tmp_path)
    target = _precious(tmp_path / "precious")
    scratch = sink / guard.SCRATCH_DIRNAME
    scratch.symlink_to(target, target_is_directory=True)

    with pytest.raises(rb.RebaselineError) as excinfo:
        rb.ensure_scratch_dir(sink)

    assert "symlink or junction" in str(excinfo.value)
    assert scratch.is_symlink()  # not replaced, not followed
    assert (target / "keep.txt").read_text(encoding="utf-8") == "precious"


@_POSIX_ONLY
def test_ensure_scratch_dir_refuses_swapped_sink(tmp_path):
    """A sink swapped for a link after resolution is refused (D9 F1)."""
    real_sink = tmp_path / ".tmp"
    elsewhere = _precious(tmp_path / "elsewhere")
    real_sink.symlink_to(elsewhere, target_is_directory=True)

    with pytest.raises(rb.RebaselineError) as excinfo:
        rb.ensure_scratch_dir(real_sink)

    assert "tmp-sink changed after resolution" in str(excinfo.value)
    assert list(elsewhere.iterdir()) == [elsewhere / "keep.txt"]  # nothing added


@_POSIX_ONLY
def test_sink_swapped_while_provisioning_writes_nothing_into_target(
    tmp_path, monkeypatch
):
    """F2 race model: the sink is swapped after the check, before the mkdir.

    ``mkdir(parents=True)`` would resolve the swapped sink itself and create the
    render sink in the link's target. Provisioning one level at a time with a
    re-check per level refuses instead, and the target stays empty.
    """
    sink = _sink(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    real_reset = guard.reset_scratch

    def swapping_reset(path):
        if not sink.is_symlink():  # the pre-check passed: swap now
            shutil.rmtree(sink)
            sink.symlink_to(elsewhere, target_is_directory=True)
        return real_reset(path)

    monkeypatch.setattr(guard, "reset_scratch", swapping_reset)

    with pytest.raises(rb.RebaselineError) as excinfo:
        rb.ensure_scratch_dir(sink)

    assert "changed after resolution" in str(excinfo.value)
    assert sink.is_symlink()  # not replaced by a directory
    assert list(elsewhere.iterdir()) == []  # nothing provisioned through it


@_POSIX_ONLY
def test_reset_scratch_refuses_swapped_parent(tmp_path):
    """F5: ``reset_scratch`` re-checks the parent, not only the entry.

    The sink is swapped for a link whose target *does* hold a ``rebaseline``
    directory -- exactly the case where a path-only check would delete the
    target's contents.
    """
    sink = _sink(tmp_path)
    elsewhere = _precious(tmp_path / "elsewhere")
    (elsewhere / guard.SCRATCH_DIRNAME).mkdir()
    (elsewhere / guard.SCRATCH_DIRNAME / "keep.txt").write_text("precious", "utf-8")
    scratch = sink / guard.SCRATCH_DIRNAME
    (scratch / "Alpha").mkdir(parents=True)
    shutil.rmtree(sink)
    sink.symlink_to(elsewhere, target_is_directory=True)

    reason = rb.reset_scratch(scratch)

    assert reason is not None
    assert "parent changed after resolution" in reason
    kept = elsewhere / guard.SCRATCH_DIRNAME / "keep.txt"
    assert kept.read_text(encoding="utf-8") == "precious"  # target untouched


def test_relative_sink_path_is_normalised_not_refused(tmp_path, monkeypatch):
    """F3: ``abspath`` at the guard entry, so a relative sink is not a "link"."""
    sink = _sink(tmp_path)
    monkeypatch.chdir(tmp_path)

    provisioned = guard.ensure_scratch_dir(Path(".tmp") / ".." / ".tmp")

    assert provisioned == sink.resolve() / guard.SCRATCH_DIRNAME
    assert provisioned.is_dir()


@_POSIX_ONLY
def test_create_layer_refuses_linked_parent_even_with_a_fooled_precheck(
    tmp_path, monkeypatch
):
    """F2: the POSIX create cannot follow a link even if the re-check is fooled.

    The parent check is a use-time re-check, not a lock. With the re-check
    disabled, ``O_NOFOLLOW`` on the parent handle is what still refuses -- i.e.
    no path component is resolved between the check and the create.
    """
    sink = tmp_path / ".tmp"
    outside = tmp_path / "outside"
    outside.mkdir()
    sink.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(rc, "_sink_still_resolved", lambda path: True)

    with pytest.raises(RuntimeError) as excinfo:
        guard.ensure_scratch_dir(sink)

    assert "cannot create scratch sink" in str(excinfo.value)
    assert list(outside.iterdir()) == []


def test_nested_sink_levels_are_provisioned_one_by_one(tmp_path):
    """Non-recursive provisioning must not break a nested configured sink."""
    sink = tmp_path / "build" / "cache" / ".tmp"

    provisioned = guard.ensure_scratch_dir(sink)

    assert provisioned == sink / guard.SCRATCH_DIRNAME
    assert provisioned.is_dir()
    assert guard.ensure_scratch_dir(sink) == provisioned  # idempotent


@_POSIX_ONLY
def test_linked_intermediate_sink_level_is_refused(tmp_path):
    """A linked ancestor of the sink is refused, never provisioned through."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "build").symlink_to(outside, target_is_directory=True)

    with pytest.raises(RuntimeError) as excinfo:
        guard.ensure_scratch_dir(tmp_path / "build" / ".tmp")

    assert "changed after resolution" in str(excinfo.value)
    assert list(outside.iterdir()) == []


# ---------------------------------------------------------------------------
# pipeline wiring: _scratch_dir and the reset call sites
# ---------------------------------------------------------------------------


def test_scratch_dir_provisions_inside_the_repo_tmp_sink(tmp_path):
    root = tmp_path / "checkout"
    root.mkdir()

    scratch = pbp._scratch_dir(root, {})

    assert scratch == root / ".tmp" / guard.SCRATCH_DIRNAME
    assert scratch.is_dir()


@_POSIX_ONLY
def test_scratch_dir_refuses_linked_scratch(tmp_path):
    root = tmp_path / "checkout"
    sink = root / ".tmp"
    sink.mkdir(parents=True)
    target = _precious(tmp_path / "precious")
    (sink / guard.SCRATCH_DIRNAME).symlink_to(target, target_is_directory=True)

    with pytest.raises(rb.RebaselineError) as excinfo:
        pbp._scratch_dir(root, {})

    assert "symlink or junction" in str(excinfo.value)
    assert (target / "keep.txt").is_file()


@_POSIX_ONLY
def test_pipeline_maps_scratch_link_refusal_to_usage_exit(tmp_path):
    root = tmp_path / "checkout"
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("dummy", encoding="utf-8")
    sink = root / ".tmp"
    sink.mkdir(parents=True)
    target = _precious(tmp_path / "precious")
    (sink / guard.SCRATCH_DIRNAME).symlink_to(target, target_is_directory=True)

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_USAGE
    assert any("symlink or junction" in warning for warning in result.warnings)
    assert (target / "keep.txt").read_text(encoding="utf-8") == "precious"


def _stubbed_run(tmp_path, monkeypatch, refusal):
    """Stub a pipeline run up to the reset call sites; returns the checkout."""
    root = tmp_path / "checkout"
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("dummy", encoding="utf-8")
    scratch = root / ".tmp" / guard.SCRATCH_DIRNAME
    scratch.mkdir(parents=True)
    monkeypatch.setattr(pbp, "_scratch_dir", lambda root_, options: scratch)
    monkeypatch.setattr(
        rb, "preflight", lambda root_, options, runner: rb.Preflight("origin/main", "", [])
    )
    monkeypatch.setattr(rb, "impact_report", lambda root_, runner: [])
    monkeypatch.setattr(rb, "run_steps", lambda root_, options, runner: [])
    monkeypatch.setattr(pbp, "_changed_files", lambda root_, pf, runner: [])
    monkeypatch.setattr(pbp, "_changed_keys", lambda root_, files, before: [])
    monkeypatch.setattr(pbp, "_changed_sources", lambda root_, pf, runner: [])
    refusals = iter([refusal])
    monkeypatch.setattr(rb, "reset_scratch", lambda path: next(refusals, None))
    return root


def test_pipeline_stops_when_scratch_cannot_be_cleared(tmp_path, monkeypatch):
    """A refusing reset before the idempotency pass stops the run explicitly."""
    root = _stubbed_run(
        tmp_path, monkeypatch, "scratch tree contains a symlink or junction: nested"
    )

    result = pbp.run_pipeline(root, {"reason": "intentional rebaseline"})

    assert result.exit_code == rb.EXIT_USAGE
    assert any("symlink or junction" in warning for warning in result.warnings)


def test_check_only_reports_scratch_refusal_as_warning(tmp_path, monkeypatch):
    """F5: check-only keeps its exit code and reports the refusal as WARNING."""
    root = _stubbed_run(
        tmp_path, monkeypatch, "scratch path is a symlink or junction: scratch"
    )

    result = pbp.run_pipeline(
        root, {"reason": "intentional rebaseline", "check_only": True}
    )

    assert result.exit_code in (rb.EXIT_OK, rb.EXIT_DRIFT)  # not a usage error
    assert any("symlink or junction" in warning for warning in result.warnings)


def test_cli_prints_scratch_refusal_as_warning_with_exit_2(
    tmp_path, monkeypatch, capsys
):
    """F5: the CLI owns reporting -- refusal as WARNING, exit code 2."""
    root = _stubbed_run(
        tmp_path, monkeypatch, "scratch path is a symlink or junction: scratch"
    )

    exit_code = cli.main(["--root", str(root), "--reason", "intentional rebaseline"])

    out = capsys.readouterr().out
    assert exit_code == 2
    assert "WARNING  scratch path is a symlink or junction" in out
    assert "RESULT" in out  # the report is still printed


def test_absent_scratch_is_not_a_refusal(tmp_path):
    """D16: a provably absent entry is not a link, otherwise nothing could run."""
    absent = tmp_path / "gone" / guard.SCRATCH_DIRNAME
    assert guard.scratch_refusal(absent) is None
    assert rb.reset_scratch(absent) is None
