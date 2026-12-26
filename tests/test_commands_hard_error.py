"""REQ-10 hard error: commands support without ``commands_dir`` always fails.

AC-5.1 empty sources, AC-5.2 non-empty sources -> ``SyncError`` ("commands_dir");
AC-5.3 ``commands: false`` -> exactly one INFO "not supported", nothing written.
Provider-agnostic: a synthetic provider name and a synthetic capability config.

Issue #1351: a project-owned same-named command (not in the commands managed
index) is backed up to ``<file>.user-backup-<YYYYmmdd-HHMMSS>`` (#1742, never
pruned) and warned about before the sync overwrites it; managed commands keep
the plain overwrite.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

import scripts.lib.generated_file_drift as drift_mod
from scripts.lib.commands import sync_commands_for_provider
from scripts.lib.io import SyncError
from scripts.lib.log import SyncLog

_PROVIDER = "synthetic-provider"
#: commands_dir + a dedicated managed index (#1351 ownership signal).
_PC = {_PROVIDER: {"commands_dir": "out", "commands_managed_index": ".cmds-managed"}}


def _fake_root(
    tmp_path: Path, commands: bool, with_source: bool, body: str = "# Demo\n"
) -> Path:
    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    flag = "true" if commands else "false"
    (root / "config" / "provider-capabilities.yaml").write_text(
        f"capabilities:\n  {_PROVIDER}:\n    commands: {flag}\n", encoding="utf-8"
    )
    generic = root / "commands" / "1-generic"
    generic.mkdir(parents=True)
    if with_source:
        (generic / "demo.md").write_text(body, encoding="utf-8")
    return root


def _run(
    root: Path,
    project: Path,
    log: SyncLog,
    provider_config: dict,
    dry_run: bool = False,
) -> None:
    sync_commands_for_provider(
        root, project, {}, log, dry_run, _PROVIDER,
        provider_config=provider_config, variables={},
    )


@pytest.mark.parametrize("with_source", [False, True], ids=["empty-sources", "with-sources"])
@pytest.mark.parametrize("provider_config", [{}, {_PROVIDER: {}}], ids=["no-entry", "no-dir"])
def test_support_without_commands_dir_raises(tmp_path, with_source, provider_config):
    root = _fake_root(tmp_path, commands=True, with_source=with_source)
    project = tmp_path / "project"
    project.mkdir()
    with pytest.raises(SyncError, match="commands_dir"):
        _run(root, project, SyncLog(), provider_config)


def test_unsupported_provider_logs_single_info_and_writes_nothing(tmp_path):
    root = _fake_root(tmp_path, commands=False, with_source=True)
    project = tmp_path / "project"
    project.mkdir()
    log = SyncLog()
    _run(root, project, log, {_PROVIDER: {"commands_dir": "out"}})
    assert len([i for i in log.infos if "not supported" in i]) == 1
    assert len(log.infos) == 1
    assert list(project.iterdir()) == []


# ---------------------------------------------------------------------------
# Issue #1593: one unreadable source must not abort the whole sync
# ---------------------------------------------------------------------------

def test_unreadable_command_source_is_skipped_with_warning(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    # Invalid UTF-8 -> UnicodeDecodeError on read_text.
    (root / "commands" / "1-generic" / "bad.md").write_bytes(b"\xff\xfe\x00")
    project = tmp_path / "project"
    project.mkdir()
    log = SyncLog()

    _run(root, project, log, _PC)

    assert any(
        "cannot read source" in w and "bad.md" in w for w in log.warnings
    )
    # The readable command still syncs; the unreadable one is not written.
    assert (project / "out" / "demo.md").read_text(encoding="utf-8") == "# Demo\n"
    assert not (project / "out" / "bad.md").exists()


# ---------------------------------------------------------------------------
# Issue #1351: project-owned command collision
# ---------------------------------------------------------------------------

def _project(tmp_path: Path, existing: bytes | None = None) -> Path:
    """Project root with a pre-existing ``out/demo.md`` (project-owned)."""
    project = tmp_path / "project"
    (project / "out").mkdir(parents=True)
    if existing is not None:
        (project / "out" / "demo.md").write_bytes(existing)
    return project


def _backups(project: Path) -> list[Path]:
    return sorted((project / "out").glob("demo.md.user-backup-*"))


def test_project_owned_command_is_backed_up_and_warned(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"my own command\n")
    log = SyncLog()

    _run(root, project, log, _PC)

    # The generated command still wins (unchanged sync behaviour) ...
    assert (project / "out" / "demo.md").read_bytes() == b"# Demo\n"
    # ... but the project's file survives as a timestamped backup.
    backups = _backups(project)
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"my own command\n"
    assert any("project-owned" in w and "Backup written" in w for w in log.warnings)


def test_dry_run_backup_reports_would_be_backed_up_only(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"my own command\n")
    log = SyncLog()

    _run(root, project, log, _PC, dry_run=True)

    # Nothing is written in a dry run: no backup, no overwrite ...
    assert (project / "out" / "demo.md").read_bytes() == b"my own command\n"
    assert _backups(project) == []
    # ... and the message must be future tense, never "Backup written".
    assert any(
        "would be backed up to demo.md.user-backup-" in w for w in log.warnings
    )
    assert not any("Backup written" in w for w in log.warnings)


def _fail_backups(monkeypatch) -> None:
    def _raise(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(drift_mod, "_write_new_file", _raise)


def test_failed_backup_keeps_the_command_over_two_runs(tmp_path, monkeypatch):
    """AC-4 (#1742): without a backup the project's command is never replaced."""
    _fail_backups(monkeypatch)
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"my own command\n")

    for _ in range(2):
        log = SyncLog()
        _run(root, project, log, _PC)

        assert (project / "out" / "demo.md").read_bytes() == b"my own command\n"
        assert (project / "out" / ".cmds-managed").read_text(encoding="utf-8").strip() == ""
        assert any("could not write backup" in w for w in log.warnings)
        assert any(drift_mod.FORCE_USER_FILES_NOTICE in w for w in log.warnings)
        assert not any("Backup written" in w for w in log.warnings)
        assert not any("demo.md" in a for a in log.actions)


@pytest.mark.parametrize("consent", ["prompt", "flag"])
def test_failed_backup_overwrites_only_with_consent(tmp_path, monkeypatch, consent):
    """AC-46/AC-47: explicit approval overwrites and indexes the command."""
    _fail_backups(monkeypatch)
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"my own command\n")
    log = SyncLog()
    questions: list = []
    if consent == "flag":
        log.force_user_files = True
    else:
        monkeypatch.setattr(drift_mod, "_is_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *a: questions.append(a) or "j")

    _run(root, project, log, _PC)

    assert (project / "out" / "demo.md").read_bytes() == b"# Demo\n"
    assert "demo.md" in (project / "out" / ".cmds-managed").read_text(encoding="utf-8")
    assert any("ohne Sicherung" in w for w in log.warnings)
    assert len(questions) == (0 if consent == "flag" else 1)


@pytest.mark.parametrize("dry_run", [False, True])
def test_directory_command_target_is_kept_without_asking(tmp_path, monkeypatch, dry_run):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path)
    (project / "out" / "demo.md").mkdir()
    (project / "out" / ".cmds-managed").write_text("demo.md\n", encoding="utf-8")
    monkeypatch.setattr(drift_mod, "_is_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("asked"))
    log = SyncLog()

    _run(root, project, log, _PC, dry_run=dry_run)

    assert (project / "out" / "demo.md").is_dir()
    assert not any("demo.md" in a for a in log.actions)
    assert any("is a directory" in w for w in log.warnings)


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
@pytest.mark.parametrize("indexed", [False, True])
def test_unreadable_command_does_not_raise(tmp_path, indexed):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"mine\n")
    if indexed:
        (project / "out" / ".cmds-managed").write_text("demo.md\n", encoding="utf-8")
    target = project / "out" / "demo.md"
    target.chmod(0)

    for _ in range(2):
        log = SyncLog()
        _run(root, project, log, _PC)
        assert target.exists()
        assert any(drift_mod.FORCE_USER_FILES_NOTICE in w for w in log.warnings)

    target.chmod(0o600)
    assert target.read_bytes() == b"mine\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_forced_unreadable_indexed_command_is_replaced(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"mine\n")
    (project / "out" / ".cmds-managed").write_text("demo.md\n", encoding="utf-8")
    target = project / "out" / "demo.md"
    target.chmod(0)
    log = SyncLog()
    log.force_user_files = True

    _run(root, project, log, _PC)

    target.chmod(0o600)
    assert target.read_bytes() == b"# Demo\n"


def test_non_utf8_indexed_command_is_backed_up_before_replace(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"mine \xff\n")
    (project / "out" / ".cmds-managed").write_text("demo.md\n", encoding="utf-8")

    _run(root, project, SyncLog(), _PC)

    assert (project / "out" / "demo.md").read_bytes() == b"# Demo\n"
    [backup] = (project / "out").glob("demo.md.user-backup-*")
    assert backup.read_bytes() == b"mine \xff\n"


def test_failed_command_write_is_not_reported_as_overwritten(tmp_path, monkeypatch):
    _fail_backups(monkeypatch)

    def _raise(*_args, **_kwargs):
        raise OSError("read-only")

    monkeypatch.setattr("scripts.lib.io.write_atomic", _raise)
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"mine\n")
    log = SyncLog()
    log.force_user_files = True

    with pytest.raises(OSError):
        _run(root, project, log, _PC)

    assert not any("ohne Sicherung" in w for w in log.warnings)


def test_backup_is_still_written_with_the_flag(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"my own command\n")
    log = SyncLog()
    log.force_user_files = True
    _run(root, project, log, _PC)
    assert [b.read_bytes() for b in _backups(project)] == [b"my own command\n"]


def test_unreadable_backup_sibling_is_never_overwritten(tmp_path, monkeypatch):
    class _FixedDatetime:
        @classmethod
        def now(cls):
            return datetime(2026, 1, 2, 3, 4, 5)  # noqa: DTZ001

    monkeypatch.setattr(drift_mod, "datetime", _FixedDatetime)
    target = tmp_path / "demo.md"
    target.write_bytes(b"mine\n")
    (tmp_path / "demo.md.user-backup-20260102-030405").mkdir()  # read_bytes fails

    assert drift_mod.backup_user_original(
        target, "demo.md", SyncLog(), False, label="commands")

    assert (tmp_path / "demo.md.user-backup-20260102-030406").read_bytes() == b"mine\n"


def test_failed_write_leaves_no_partial_sibling(tmp_path):
    with pytest.raises(TypeError):
        drift_mod._write_new_file(tmp_path / "x", "not bytes")
    assert list(tmp_path.iterdir()) == []


def test_managed_command_is_overwritten_without_backup_or_warning(tmp_path):
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path)
    _run(root, project, SyncLog(), _PC)  # first sync: creates file + managed index

    (root / "commands" / "1-generic" / "demo.md").write_text(
        "# Demo v2\n", encoding="utf-8")
    log = SyncLog()
    _run(root, project, log, _PC)

    assert (project / "out" / "demo.md").read_text(encoding="utf-8") == "# Demo v2\n"
    assert _backups(project) == []
    assert not any("project-owned" in w for w in log.warnings)


def test_backup_content_equals_previous_file_bytes(tmp_path):
    # BOM + CRLF + non-ASCII: the backup must be byte-exact, not re-encoded.
    original = "\ufeffUser command\r\nline two — em dash\n".encode("utf-8")
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, original)

    _run(root, project, SyncLog(), _PC)

    backups = _backups(project)
    assert len(backups) == 1
    assert backups[0].read_bytes() == original


def test_backup_name_collision_advances_the_timestamp(tmp_path, monkeypatch):
    fixed = datetime(2026, 1, 2, 3, 4, 5)  # noqa: DTZ001 — naive like the code

    class _FixedDatetime:
        @classmethod
        def now(cls):
            return fixed

    monkeypatch.setattr(drift_mod, "datetime", _FixedDatetime)
    root = _fake_root(tmp_path, commands=True, with_source=True)
    project = _project(tmp_path, b"mine\n")
    first = project / "out" / "demo.md.user-backup-20260102-030405"
    second = project / "out" / "demo.md.user-backup-20260102-030406"
    first.write_bytes(b"older\n")
    second.write_bytes(b"other\n")

    _run(root, project, SyncLog(), _PC)

    # Same-second siblings are never overwritten: the stamp advances.
    new = project / "out" / "demo.md.user-backup-20260102-030407"
    assert new.read_bytes() == b"mine\n"
    assert first.read_bytes() == b"older\n"
    assert second.read_bytes() == b"other\n"
