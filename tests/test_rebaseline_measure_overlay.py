"""#1475: the check-only measurement must model *would-be file state*.

The dry-run overlay originally modelled **writes only**. That one design flaw
produced five distinct defects, and every test here pins one of them:

* ``B1`` -- a sequential read-modify-write loop (one context-file hash per
  provider) rebuilt its payload from the unchanged on-disk baseline on every
  call, so only the *last* provider's hash survived: ``context-hashes.json``
  gain was last-write-wins per path.
* ``B2`` -- ``_iter_managed_files`` enumerated the on-disk managed index, so a
  file the run would *create* never entered the would-be baseline;
  ``write_managed_index`` returned early under ``dry_run`` and recorded nothing.
* ``B3`` -- the delta compared a partial would-be set against a full stored
  baseline, so on a checkout without the gitignored generated trees (fresh
  ``git archive`` clone, CI runner, submodule checkout -- the documented #752
  situation) every stored key looked *removed*.
* ``B4`` -- removals were not modelled at all, so a deleted rendered source
  left its file in the would-be state.
* ``B6`` -- a leftover report file from an earlier run was read back verbatim
  as this run's result when the run wrote no report.

Every test drives a REAL ``sync.py`` subprocess in a throwaway checkout; the
only mocked piece is the subprocess runner where the test is about the report
contract itself (``B6``).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_rebaseline_check_only import (
    _porcelain,
    _sidecar_keys,
    _sync_project,
    git_commit,
)

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

#: Provider output roots the fixture project generates; both are gitignored in a
#: real consumer project (hence ``_GITIGNORE_EXTRA`` below).
_PROVIDER_TREES = (".claude/", ".gemini/")

_GITIGNORE_EXTRA = ".claude/\n.gemini/\n"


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


def _run_sync(project: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(project / "scripts" / "sync.py"),
         "--config", str(project / ".meta-config" / "project.yaml"), *extra],
        cwd=project, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=900,
    )


def _ignore_provider_trees(project: Path) -> None:
    """Mark the generated provider trees gitignored, as consumers do (#752)."""
    path = project / ".gitignore"
    path.write_text(
        path.read_text(encoding="utf-8") + _GITIGNORE_EXTRA, encoding="utf-8")
    git_commit(project, "gitignore the provider trees")


def _two_provider_project(tmp_path: Path) -> Path:
    """A primed checkout with TWO providers -> ``CLAUDE.md`` + ``AGENTS.md``.

    The repo's own shape (Claude + Opencode/Gemini) is what exposed the B1 bug:
    one context file per provider, each recording its own static-header hash.
    """
    project = _sync_project(tmp_path)
    cfg = project / ".meta-config" / "project.yaml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8").replace("- Claude\n", "- Claude\n- Gemini\n", 1),
        encoding="utf-8",
    )
    git_commit(project, "second provider")
    _ignore_provider_trees(project)
    result = _run_sync(project, "--init")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    git_commit(project, "generated baseline")
    return project


def _one_provider_project(tmp_path: Path) -> Path:
    """A primed single-provider checkout (the B2/B4 surface)."""
    project = _sync_project(tmp_path)
    _ignore_provider_trees(project)
    result = _run_sync(project, "--init")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    git_commit(project, "generated baseline")
    return project


def _context_edit(project: Path) -> None:
    """A project variable rendered into the *static header* of both context files."""
    cfg = project / ".meta-config" / "project.yaml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8")
        + 'variables:\n  PROJECT_NAME: "Verification Contract Probe"\n',
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# B1 -- multi-context-file projects under-report
# ---------------------------------------------------------------------------

def test_b1_all_context_files_reported_in_check_only(rb, tmp_path):
    """#1475/B1: BOTH context-file keys must survive the measurement.

    The hash sidecar is a read-modify-write loop per provider. In a dry run the
    write never reaches disk, so the second call used to rebuild the payload
    from the unchanged baseline plus its own key -- and the overlay's
    last-write-wins semantics then dropped the first provider's entry.
    """
    project = _two_provider_project(tmp_path)
    assert set(_sidecar_keys(project, "context-hashes.json")) == {"CLAUDE.md", "AGENTS.md"}

    _context_edit(project)
    sidecars = ("generated-file-hashes.json", "context-hashes.json")
    before = {name: _sidecar_keys(project, name) for name in sidecars}

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok", measured
    context_keys = {key for key in measured.keys if key in {"CLAUDE.md", "AGENTS.md"}}
    assert context_keys == {"CLAUDE.md", "AGENTS.md"}, (
        "the check-only measurement lost a context file (B1 bug signature): "
        f"{sorted(measured.keys)}"
    )

    written = rb.step_sync(project, {"check_only": False}, subprocess.run)
    assert written.gate == "ok"
    observed = set()
    for name, old in before.items():
        new = _sidecar_keys(project, name)
        observed |= {key for key in set(old) | set(new) if old.get(key) != new.get(key)}
    assert {"CLAUDE.md", "AGENTS.md"} <= observed, observed
    assert set(measured.keys) == observed, (
        "check-only and write mode disagree about the changed key set"
    )


# ---------------------------------------------------------------------------
# B2 -- created generated files are invisible
# ---------------------------------------------------------------------------

def test_b2_created_rule_file_is_measured(rb, tmp_path):
    """#1475/B2: a file the run would CREATE must reach the would-be baseline.

    ``_iter_managed_files`` enumerates the on-disk ``.agent-meta-managed``
    index and ``write_managed_index`` recorded nothing under ``dry_run``, so a
    newly added rule source produced ``keys: []`` in check-only and one key in
    write mode.
    """
    project = _one_provider_project(tmp_path)
    (project / "rules" / "1-generic" / "zz-new.md").write_text(
        "---\nversion: 1.0.0\ndescription: A brand new rule\n---\n"
        "# Brand New Rule\n\nText.\n",
        encoding="utf-8",
    )

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok", measured
    assert ".claude/rules/zz-new.md" in measured.keys, (
        f"the created rule file is invisible to the measurement (B2): {measured.keys}"
    )
    assert ".meta-config/generated-file-hashes.json" in measured.files

    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"
    stored = _sidecar_keys(project, "generated-file-hashes.json")
    assert ".claude/rules/zz-new.md" in stored
    assert set(measured.keys) == {key for key in stored if key not in _baseline_before(project)}

def _baseline_before(project: Path) -> set:
    """The baseline as committed by the priming sync (git HEAD blob)."""
    result = subprocess.run(
        ["git", "show", "HEAD:.meta-config/generated-file-hashes.json"],
        cwd=project, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        return set()
    return set(json.loads(result.stdout).get("hashes", {}))


def _agent_source_edit(project: Path) -> str:
    """Change a rendered agent's *source* so its output can only differ.

    Returns the source path (for the failure message). The rendered file is not
    touched, so a check-only run that reports the key proves it derived the
    would-be content from the overlay rather than from anything on disk.
    """
    source = project / "agents" / "1-generic" / "developer.md"
    source.write_text(
        source.read_text(encoding="utf-8") + "\n<!-- zz verification probe -->\n",
        encoding="utf-8",
    )
    return str(source.relative_to(project))


def test_b2_created_managed_directory_is_measured(rb, tmp_path):
    """#1475/B2: a whole managed dir the run would re-create is not a deletion.

    This is the branch ``_pending_managed_files`` exists for: with the directory
    gone there is no on-disk index to enumerate, so only the overlay can name
    the files the run would produce.

    The assertions are deliberately POSITIVE: a changed agent source must be
    reported for a file that does not exist on disk (only the overlay can name
    it), and no *other* agent key may appear. A test that only asserts "key X is
    not reported" also passes when the measurement reports nothing at all --
    which is exactly the pre-fix behaviour.
    """
    project = _one_provider_project(tmp_path)
    agents_tree = project / ".claude" / "agents"
    assert agents_tree.is_dir()
    shutil.rmtree(agents_tree)
    assert not agents_tree.exists()
    edited = _agent_source_edit(project)

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok", measured
    assert ".claude/agents/developer.md" in measured.keys, (
        "the re-created agent file is invisible to the measurement (B2): the "
        f"would-be baseline did not include it (edited {edited}); "
        f"keys={sorted(measured.keys)}"
    )
    phantom = [
        key for key in measured.keys
        if key.startswith(".claude/agents/") and key != ".claude/agents/developer.md"
    ]
    assert phantom == [], f"a directory the run would recreate was reported as deleted: {phantom}"

    # Write mode must list the file in its stored baseline and must agree about
    # the changed key set -- otherwise "measured" means something else.
    before = _sidecar_keys(project, "generated-file-hashes.json")
    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"
    after = _sidecar_keys(project, "generated-file-hashes.json")
    assert ".claude/agents/developer.md" in after, (
        "write mode did not store the re-created agent file"
    )
    observed = {key for key in set(before) | set(after) if before.get(key) != after.get(key)}
    assert set(measured.keys) == observed, (
        "check-only and write mode disagree about the changed key set: "
        f"check-only={sorted(measured.keys)} write={sorted(observed)}"
    )


# ---------------------------------------------------------------------------
# B3 -- absent provider trees read as mass deletion (regression)
# ---------------------------------------------------------------------------

def test_b3_absent_gitignored_trees_report_zero_changes(rb, pbp, tmp_path):
    """#1475/B3: a checkout without the generated trees is UNKNOWN, not removed.

    Modelled the way the reviewer reproduced it: copy the project, delete the
    gitignored generated trees, run check-only. Before the fix a clean tree
    reported hundreds of "removed" keys and exited 3.

    Two runs, because "reports nothing" is also what a *broken* measurement
    reports: the first run is clean and must report zero changes, the second
    one carries a real hash-affecting edit and must report exactly that key.
    Without the second assertion the test passes under a sabotage that restores
    the pre-fix ``step_sync`` (dry run, keys discarded).
    """
    project = _two_provider_project(tmp_path)
    stored = _sidecar_keys(project, "generated-file-hashes.json")
    assert len(stored) > 10

    for tree in _PROVIDER_TREES:
        shutil.rmtree(project / tree)
    # The provider trees are gitignored, so deleting them leaves git clean --
    # which is exactly the fresh ``git archive`` / CI checkout situation.
    assert _porcelain(project) == []

    # Positive discriminator #1: a stored key whose target is absent AND
    # gitignored and which this run does NOT produce is UNKNOWN -- a phantom
    # deletion must not be reported. This is the load-bearing half of the B3
    # rule: without it the key is reported as removed.
    stale_key = ".claude/agents/zz-ghost-role.md"
    assert not (project / stale_key).exists()
    hashes_file = project / ".meta-config" / "generated-file-hashes.json"
    original = hashes_file.read_text(encoding="utf-8")
    stored_doc = json.loads(original)
    stored_doc["hashes"][stale_key] = "deadbeefdeadbeef"
    hashes_file.write_text(json.dumps(stored_doc, indent=2) + "\n", encoding="utf-8")
    git_commit(project, "baseline with a key this checkout cannot have")

    result = pbp.run_pipeline(project, {"steps": ["sync"], "check_only": True})

    assert result.exit_code == rb.EXIT_OK, (result.exit_code, result.changed_keys[:10])
    assert result.changed_keys == [], result.changed_keys[:10]
    assert [step.gate for step in result.steps] == ["ok"]

    # Restore the committed baseline before the positive part.
    hashes_file.write_text(original, encoding="utf-8")
    git_commit(project, "drop the ghost key again")

    # Positive discriminator: a real edit in the same tree-less checkout must
    # be reported. This is what separates "correctly measured nothing" from
    # "measured nothing at all".
    before = {name: _sidecar_keys(project, name)
              for name in ("generated-file-hashes.json", "context-hashes.json")}
    edited = _agent_source_edit(project)
    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)
    assert measured.gate == "ok", measured
    assert ".claude/agents/developer.md" in measured.keys, (
        "a real edit in a tree-less checkout was not measured at all -- the "
        f"B3 unknown rule is swallowing it too (edited {edited}): "
        f"keys={sorted(measured.keys)}"
    )
    assert ".gemini/agents/developer.md" in measured.keys, (
        "the second provider's copy of the edited agent is missing (B1 in a "
        f"tree-less checkout): keys={sorted(measured.keys)}"
    )
    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"
    after = {name: _sidecar_keys(project, name) for name in before}
    observed = set()
    for name, old in before.items():
        observed |= {key for key in set(old) | set(after[name]) if old.get(key) != after[name].get(key)}
    assert set(measured.keys) == observed, (
        "check-only and write mode disagree in a tree-less checkout: "
        f"check-only={sorted(measured.keys)} write={sorted(observed)}"
    )


# ---------------------------------------------------------------------------
# B4 -- deletions are not measured
# ---------------------------------------------------------------------------

def test_b4_deleted_rule_source_is_measured(rb, tmp_path):
    """#1475/B4: a rule source the run removes must leave the would-be baseline."""
    project = _one_provider_project(tmp_path)
    rendered = project / ".claude" / "rules" / "branch-guard.md"
    assert rendered.is_file()
    (project / "rules" / "1-generic" / "branch-guard.md").unlink()

    measured = rb.step_sync(project, {"check_only": True}, subprocess.run)

    assert measured.gate == "ok", measured
    assert ".claude/rules/branch-guard.md" in measured.keys, (
        f"the deletion is invisible to the measurement (B4): {measured.keys}"
    )

    assert rb.step_sync(project, {"check_only": False}, subprocess.run).gate == "ok"
    assert not rendered.exists()
    assert ".claude/rules/branch-guard.md" not in _sidecar_keys(
        project, "generated-file-hashes.json")


# ---------------------------------------------------------------------------
# B6 -- a stale report file is read as this run's result
# ---------------------------------------------------------------------------

def test_b6_stale_report_is_never_read(rb, tmp_path):
    """#1475/B6: a leftover report must not become this run's delta.

    ``sync.py`` writes no report at all when ``_build_context`` returns
    ``None``. The runner here does nothing (rc 0, no report), which is exactly
    that situation: only the *pre-run* unlink can keep the stale file from
    being read back.
    """
    from lib import rebaseline_sync_measure as measure

    project = _sync_project(tmp_path)
    raw = measure.report_relpath(
        measure._sink_relative(project, {"config": {"repo_containment": {
            "tmp-sink": {"enabled": True, "path": ".tmp"}}}}))
    stale = project / raw
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text(json.dumps({"schema_version": 1, "sidecars": {
        ".meta-config/context-hashes.json": {"hashes": {"STALE/key.md": "deadbeef"}},
    }}), encoding="utf-8")

    def runner(*_args, **_kwargs):
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    measured = rb.step_sync(
        project,
        {"check_only": True, "config": {"repo_containment": {
            "tmp-sink": {"enabled": True, "path": ".tmp"}}}},
        runner,
    )

    assert measured.keys == (), f"a stale report was read as this run's result: {measured.keys}"
    assert measured.gate == "failed", measured
    assert not stale.exists()
