"""Containment / write-path findings from issue #1593 (S2, S4, S5, S6, S11, S13)
and #1594 (U7).

One test block per finding; each one fails against the pre-fix behaviour and
pins the legitimate path that the guard must NOT break:

* S2  ``scripts/lib/backup.py`` -- ``delete_backup`` accepted a full path and
  deleted any existing file outside the backup root.
* S4  ``scripts/lib/meta_optimizer.py`` -- an unparseable local overlay was
  treated as "no overlay", silently disabling the overlay-shadow filter.
* S5  ``scripts/lib/meta_optimizer.py`` -- an invalid credential ``name_pattern``
  was skipped, silently removing a credential class from the AC-89 exclusion.
* S6  ``scripts/lib/meta_optimizer.py`` -- the render scratch (unredacted
  ``project.yaml``) was created with default (0755/0644) permissions.
* S11 ``scripts/lib/sync_pipeline.py`` -- the routing detail file was written
  with a non-atomic ``write_text`` (partial file on an interrupted sync).
* S13 ``scripts/lib/sync_pipeline.py`` -- ``verify_migrated_artifact`` swallowed
  every exception around the frontmatter YAML parse.
* U7  ``scripts/lib/repo_containment.py`` -- ``cleanup_tmp_sink`` recorded an
  entry as removed before the deletion happened.

Review follow-ups on the same batch (security review, medium findings):

* F1  ``scripts/lib/sync_pipeline.py`` -- an unsupported tmp-sink entry (FIFO,
  socket) raised an uncaught ``OSError``; the stage now fails closed with
  ``log.error`` + exit 2, and its docstring no longer claims "Never exits".
* F2  ``scripts/lib/repo_containment.py`` -- dry-run advertised the deletion of
  an entry the real run refuses (the type check was bypassed when
  ``dry_run``); both passes now consult ``_is_removable``.
* F3  ``scripts/lib/backup.py`` -- regression coverage for symlink escapes in
  ``delete_backup`` (link itself and nested symlink parent).
* F5  ``scripts/lib/meta_optimizer.py`` -- apply-side ``OverlayError`` branch
  (``meta-optimizer.overlay-invalid``) and byte-identical ``project.yaml``.

Run: python3 -m pytest tests/test_containment_write_paths_1593_1594.py -q
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import stat
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import lib.io as lib_io  # noqa: E402
import lib.meta_optimizer as mo  # noqa: E402
import lib.repo_containment as rc  # noqa: E402
import lib.sync_pipeline as sp  # noqa: E402
from lib.backup import delete_backup  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits required")


# ---------------------------------------------------------------------------
# S2 -- delete_backup must stay inside the backup root
# ---------------------------------------------------------------------------

def _backup_project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    return root, root / ".backup" / "agent-meta"


def _backup_config() -> dict:
    return {"backup": {"dir": ".backup/agent-meta"}}


def test_1593_s2_absolute_outside_path_is_rejected(tmp_path):
    root, _backup_dir = _backup_project(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("precious\n", encoding="utf-8")

    result = delete_backup(root, str(outside), _backup_config(), SyncLog())

    assert result["success"] is False
    assert "outside backup directory" in result["error"] or \
        "absolute path not allowed" in result["error"]
    assert outside.exists(), "a path outside the backup root must never be deleted"


def test_1593_s2_traversal_out_of_the_backup_root_is_rejected(tmp_path):
    root, backup_dir = _backup_project(tmp_path)
    # Inside the project, but above the backup directory.
    escaped = backup_dir.parent / "outside.zip"
    escaped.parent.mkdir(parents=True)
    escaped.write_text("not a backup\n", encoding="utf-8")

    result = delete_backup(root, "../outside.zip", _backup_config(), SyncLog())

    assert result["success"] is False
    assert "outside backup directory" in result["error"]
    assert escaped.exists()


def test_1593_s2_bare_name_and_legacy_relative_path_still_work(tmp_path):
    root, backup_dir = _backup_project(tmp_path)
    backup_dir.mkdir(parents=True)
    bare = backup_dir / "bare.zip"
    bare.write_text("x", encoding="utf-8")
    legacy_target = backup_dir / "legacy.zip"
    legacy_target.write_text("x", encoding="utf-8")

    by_name = delete_backup(root, "bare.zip", _backup_config(), SyncLog())
    by_relative = delete_backup(
        root, ".backup/agent-meta/legacy.zip", _backup_config(), SyncLog())

    assert by_name["success"] is True and not bare.exists()
    assert by_relative["success"] is True and not legacy_target.exists()


def test_1593_s2_dry_run_reports_without_deleting(tmp_path):
    root, backup_dir = _backup_project(tmp_path)
    backup_dir.mkdir(parents=True)
    archive = backup_dir / "keep.zip"
    archive.write_text("x", encoding="utf-8")

    result = delete_backup(root, "keep.zip", _backup_config(), SyncLog(), dry_run=True)

    assert result["success"] is True and result["dry_run"] is True
    assert archive.exists()


@_POSIX_ONLY
def test_1593_s2_symlink_to_outside_is_rejected_target_survives(tmp_path):
    """F3: a link inside the backup root must not delete its outside target."""
    root, backup_dir = _backup_project(tmp_path)
    backup_dir.mkdir(parents=True)
    victim = tmp_path / "victim.txt"
    victim.write_text("precious\n", encoding="utf-8")
    os.symlink(victim, backup_dir / "evil.zip")

    result = delete_backup(root, "evil.zip", _backup_config(), SyncLog())

    assert result["success"] is False
    assert "outside backup directory" in result["error"]
    assert victim.exists(), "resolve() follows the link; the target must survive"
    assert (backup_dir / "evil.zip").is_symlink()


@_POSIX_ONLY
def test_1593_s2_nested_symlink_parent_escape_is_rejected(tmp_path):
    """F3: intermediate symlink component escaping the backup root is rejected."""
    root, backup_dir = _backup_project(tmp_path)
    backup_dir.mkdir(parents=True)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    victim = outside_dir / "keep.zip"
    victim.write_text("precious\n", encoding="utf-8")
    os.symlink(outside_dir, backup_dir / "sub")

    result = delete_backup(root, "sub/keep.zip", _backup_config(), SyncLog())

    assert result["success"] is False
    assert "outside backup directory" in result["error"]
    assert victim.exists()
    assert (backup_dir / "sub").is_symlink()


# ---------------------------------------------------------------------------
# S4 -- malformed local overlay must not degrade to "no overlay"
# ---------------------------------------------------------------------------

def _overlay_project(tmp_path: Path, overlay_text: str) -> tuple[Path, Path]:
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("variables:\n  PROJECT_NAME: demo\n", encoding="utf-8")
    Path(str(config_path) + ".local").write_text(overlay_text, encoding="utf-8")
    return root, config_path


def test_1593_s4_malformed_overlay_raises_instead_of_returning_none(tmp_path):
    _root, config_path = _overlay_project(tmp_path, "variables: [unclosed\n")

    with pytest.raises(mo.OverlayError) as excinfo:
        mo._load_overlay_mapping(config_path)

    assert "cannot parse local overlay" in str(excinfo.value)
    assert excinfo.value.code == "meta-optimizer.overlay-invalid"


def test_1593_s4_non_mapping_overlay_raises(tmp_path):
    _root, config_path = _overlay_project(tmp_path, "- just\n- a list\n")

    with pytest.raises(mo.OverlayError):
        mo._load_overlay_mapping(config_path)


def test_1593_s4_absent_and_empty_overlay_stay_valid(tmp_path):
    config_path = tmp_path / "project.yaml"
    config_path.write_text("variables: {}\n", encoding="utf-8")
    assert mo._load_overlay_mapping(config_path) is None  # absent

    Path(str(config_path) + ".local").write_text("", encoding="utf-8")
    assert mo._load_overlay_mapping(config_path) is None  # empty == no overlay

    Path(str(config_path) + ".local").write_text("variables:\n  X: local\n",
                                                 encoding="utf-8")
    assert mo._load_overlay_mapping(config_path) == {"variables": {"X": "local"}}


def test_1593_s4_run_optimize_config_exits_2_on_malformed_overlay(tmp_path, capsys):
    root, config_path = _overlay_project(tmp_path, "variables: {unclosed\n")

    code = mo.run_optimize_config(
        project_root=root, agent_meta_root=_REPO_ROOT, config_path=config_path,
        config={"repo_containment": {"tmp-sink": {"enabled": True,
                                                  "path": "scratch/out"}}},
        active=None, providers=[], mappings={}, candidates=[])

    assert code == 2
    err = capsys.readouterr().err
    assert "meta-optimizer.overlay-invalid" in err
    assert "cannot parse local overlay" in err


def test_1593_s4_apply_refuses_malformed_overlay(tmp_path):
    """F5: the apply side returns overlay-invalid and never writes project.yaml."""
    root, config_path = _overlay_project(tmp_path, "variables: [unclosed\n")
    before_bytes = config_path.read_bytes()
    proposal = {
        "agent_meta_version": mo.read_version(_REPO_ROOT),
        "project_yaml_sha256": hashlib.sha256(before_bytes).hexdigest(),
        "local_overlay_sha256": mo.local_overlay_sha256(config_path),
        "generator_options": {},
        "candidates": [],
    }
    proposal_path = tmp_path / "proposal.json"
    proposal_path.write_text(json.dumps(proposal), encoding="utf-8")

    report = mo.apply_config_patch(
        root, _REPO_ROOT, proposal_path, ["variables:PROJECT_NAME"], dry_run=True)

    assert report.exit_code == 2
    assert report.code == "meta-optimizer.overlay-invalid"
    assert report.errors and "cannot parse local overlay" in report.errors[0]
    assert report.project_yaml_sha256_before == report.project_yaml_sha256_after
    assert config_path.read_bytes() == before_bytes, (
        "a malformed overlay must never lead to a project.yaml write")


# ---------------------------------------------------------------------------
# S5 -- invalid credential pattern fails closed
# ---------------------------------------------------------------------------

def _registry_root(tmp_path: Path, pattern: str) -> Path:
    root = tmp_path / "agent-meta-root"
    (root / "config").mkdir(parents=True)
    (root / "config" / "runtime-config-readers.yaml").write_text(
        "registry-version: 1\n"
        "readers: []\n"
        "credentials:\n"
        "  name_patterns:\n"
        "    - '" + pattern + "'\n"
        "  keys: []\n"
        "  value_scan: off\n",
        encoding="utf-8")
    return root


def test_1593_s5_invalid_credential_pattern_raises_registry_error(tmp_path):
    root = _registry_root(tmp_path, "([unclosed")

    with pytest.raises(mo.RegistryError) as excinfo:
        mo.credential_paths({"variables": {"API_TOKEN": "x"}}, root)

    assert "invalid credential name pattern" in str(excinfo.value)


def test_1593_s5_valid_registry_still_classifies_credentials(tmp_path):
    root = _registry_root(tmp_path, "(^|[-_])(token|secret)$")

    found = mo.credential_paths({"variables": {"API_TOKEN": "x"}}, root)

    assert "variables.API_TOKEN" in found


# ---------------------------------------------------------------------------
# S6 -- the render scratch is owner-only (0700 / 0600)
# ---------------------------------------------------------------------------

@_POSIX_ONLY
def test_1593_s6_render_scratch_is_owner_only(tmp_path, monkeypatch):
    agent_meta_root = tmp_path / "agent-meta-root"
    (agent_meta_root / "scripts").mkdir(parents=True)
    # Stand-in for sync.py: the scratch permissions are created before the
    # subprocess starts, so the render itself needs no real pipeline.
    (agent_meta_root / "scripts" / "sync.py").write_text(
        "import sys\nsys.exit(0)\n", encoding="utf-8")
    monkeypatch.setattr(mo, "tmp_env", lambda paths: dict(os.environ))
    work_dir = tmp_path / "scratch" / "out" / "meta-optimizer" / "run" / "work"

    previous_umask = os.umask(0o022)
    try:
        mo._render_into(agent_meta_root, "variables:\n  X: y\n", work_dir, paths=None)
    finally:
        os.umask(previous_umask)

    config_path = work_dir / ".meta-config" / "project.yaml"
    assert config_path.read_text(encoding="utf-8") == "variables:\n  X: y\n"
    assert stat.S_IMODE(work_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(config_path.stat().st_mode) == 0o600


# ---------------------------------------------------------------------------
# S11 -- generated files are written atomically
# ---------------------------------------------------------------------------

def test_1593_s11_interrupted_write_keeps_the_old_file(tmp_path, monkeypatch):
    target = tmp_path / "docs" / "routing-details.md"
    target.parent.mkdir(parents=True)
    target.write_text("old content\n", encoding="utf-8")
    real_replace = os.replace

    def failing_replace(src, dst):
        if Path(dst) == target:
            raise OSError("simulated interruption")
        return real_replace(src, dst)

    monkeypatch.setattr(lib_io.os, "replace", failing_replace)

    with pytest.raises(OSError):
        lib_io.write_checked(target, "new content\n", SyncLog(), "docs/routing-details.md")

    assert target.read_text(encoding="utf-8") == "old content\n"
    assert sorted(p.name for p in target.parent.iterdir()) == [target.name], (
        "the temp file must be cleaned up on failure")


@_POSIX_ONLY
def test_1593_s11_atomic_write_replaces_content_and_keeps_mode(tmp_path):
    target = tmp_path / "routing-details.md"
    target.write_text("old\n", encoding="utf-8")
    os.chmod(target, 0o755)

    assert lib_io.write_checked(target, "new\n", SyncLog(), "routing-details.md") is True

    assert target.read_text(encoding="utf-8") == "new\n"
    assert stat.S_IMODE(target.stat().st_mode) == 0o755


# ---------------------------------------------------------------------------
# S13 -- only parse/OS errors mean "artifact invalid"
# ---------------------------------------------------------------------------

def test_1593_s13_malformed_frontmatter_is_invalid(tmp_path):
    artifact = tmp_path / "artifact.md"
    artifact.write_text("---\nname: [unclosed\n---\nbody\n", encoding="utf-8")

    assert sp.verify_migrated_artifact(artifact) is False


def test_1593_s13_unexpected_parse_error_propagates(tmp_path, monkeypatch):
    artifact = tmp_path / "artifact.md"
    artifact.write_text("---\nname: x\n---\nbody\n", encoding="utf-8")

    assert sp.verify_migrated_artifact(artifact) is True  # legitimate document

    def exploding_loader(_stream):
        raise RuntimeError("unexpected loader failure")

    monkeypatch.setattr(sp, "yaml_safe_load", exploding_loader)

    with pytest.raises(RuntimeError):
        sp.verify_migrated_artifact(artifact)


# ---------------------------------------------------------------------------
# U7 -- cleanup reports an entry only after its removal succeeded
# ---------------------------------------------------------------------------

def _seed_sink(tmp_path: Path) -> Path:
    sink = tmp_path / ".tmp"
    (sink / "sub").mkdir(parents=True)
    (sink / "artifact.txt").write_text("x", encoding="utf-8")
    (sink / "sub" / "nested.txt").write_text("x", encoding="utf-8")
    return sink


def _on_sync(tmp_path: Path):
    return rc.resolve_effective_repo_containment(
        {"repo_containment": {"enabled": True, "tmp-sink": {"cleanup": "on-sync"}}})


def test_1594_u7_failed_delete_is_never_reported_as_removed(tmp_path, monkeypatch):
    sink = _seed_sink(tmp_path)
    real_remove = rc._remove_entry

    def failing_remove(path: Path) -> None:
        if path.name == "sub":
            raise OSError("simulated delete failure")
        real_remove(path)

    monkeypatch.setattr(rc, "_remove_entry", failing_remove)

    with pytest.raises(OSError):
        rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path))

    # The failed entry survives, and no outcome was produced that could claim
    # it was removed (the pre-fix code appended it before deleting).
    assert (sink / "sub").is_dir()
    assert (sink / "sub" / "nested.txt").exists()


@_POSIX_ONLY
def test_1594_u7_unsupported_entry_is_not_silently_reported(tmp_path, monkeypatch):
    sink = tmp_path / ".tmp"
    sink.mkdir()
    fifo = sink / "pipe"
    os.mkfifo(fifo)

    with pytest.raises(OSError):
        rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path))

    assert fifo.exists()


def test_1594_u7_successful_cleanup_reports_the_deleted_entries(tmp_path):
    sink = _seed_sink(tmp_path)

    outcome = rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path))

    assert outcome is not None
    assert outcome.removed == ["artifact.txt", "sub"]
    assert outcome.performed is True
    assert list(sink.iterdir()) == []


# ---------------------------------------------------------------------------
# F1 / F2 -- unsupported entries: fail closed, and dry-run tells the truth
# ---------------------------------------------------------------------------

@_POSIX_ONLY
def test_f2_dry_run_does_not_advertise_unsupported_entries(tmp_path):
    sink = _seed_sink(tmp_path)
    os.mkfifo(sink / "pipe")

    dry = rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path), dry_run=True)

    assert dry is not None
    assert dry.removed == ["artifact.txt", "sub"]
    assert dry.skipped == ["pipe"], "dry-run must not promise to delete a FIFO"
    assert dry.performed is False
    assert (sink / "pipe").exists()

    # Consistency: the real run refuses the same entry (F1 turns this OSError
    # into a clean exit 2 instead of a traceback).
    with pytest.raises(OSError):
        rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path))
    assert (sink / "pipe").exists()


@_POSIX_ONLY
def test_f2_socket_is_skipped_in_dry_run(tmp_path):
    sink = tmp_path / ".tmp"
    sink.mkdir()
    sock_path = sink / "s"
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        try:
            sock.bind(os.fspath(sock_path))
        except OSError as exc:  # AF_UNIX path limit (108 bytes) or no socket support
            pytest.skip(f"cannot bind a unix socket here: {exc}")

        dry = rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path), dry_run=True)

        assert dry is not None
        assert dry.removed == []
        assert dry.skipped == ["s"]
        with pytest.raises(OSError):
            rc.cleanup_tmp_sink(tmp_path, _on_sync(tmp_path))
        assert sock_path.exists()
    finally:
        sock.close()


@_POSIX_ONLY
def test_f1_sync_stage_fails_closed_on_unsupported_entry(tmp_path):
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("repo_containment: {}\n", encoding="utf-8")
    sink = root / ".tmp"
    sink.mkdir()
    os.mkfifo(sink / "pipe")
    config = {"repo_containment": {"enabled": True,
                                   "tmp-sink": {"cleanup": "on-sync"}}}
    log = SyncLog()

    with pytest.raises(SystemExit) as excinfo:
        sp._sync_stage_tmp_sink(
            root, config_path, config, argparse.Namespace(dry_run=False), log)

    assert excinfo.value.code == 2
    assert any("tmp-sink setup failed" in line for line in log.errors)
    assert (sink / "pipe").exists(), "the unremovable entry must not be reported gone"


@_POSIX_ONLY
def test_f1_sync_stage_dry_run_warns_without_exiting(tmp_path):
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text("repo_containment: {}\n", encoding="utf-8")
    sink = root / ".tmp"
    sink.mkdir()
    os.mkfifo(sink / "pipe")
    config = {"repo_containment": {"enabled": True,
                                   "tmp-sink": {"cleanup": "on-sync"}}}
    log = SyncLog()

    sp._sync_stage_tmp_sink(
        root, config_path, config, argparse.Namespace(dry_run=True), log)

    assert not log.errors
    assert any("skipped" in line and "pipe" in line for line in log.warnings)
    assert (sink / "pipe").exists()
    assert not (sink / ".gitignore").exists(), "dry-run still writes nothing"
