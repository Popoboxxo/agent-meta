"""#1742 / IC-4: an inactive external skill loses only files agent-meta wrote."""
from __future__ import annotations

from pathlib import Path

import pytest
from test_skills import _write_skill_fixture

import scripts.lib.generated_file_drift as drift_mod
import scripts.lib.skills as skills_mod
from scripts.lib.io import content_hash, dry_run_overlay
from scripts.lib.log import SyncLog
from scripts.lib.skills import sync_external_skills_for_provider

_PC = {"Claude": {"agents_dir": ".claude/agents", "skills_dir": ".claude/skills"}}
_WRAPPER = ".claude/agents/fake-role.md"
_SKILL = ".claude/skills/fake-skill"
_FILES = (f"{_SKILL}/SKILL.md", f"{_SKILL}/reference.md")
_INDEX = ".claude/skills/.agent-meta-managed"


@pytest.fixture
def roots(tmp_path, monkeypatch):
    monkeypatch.setattr(skills_mod, "deinit_skill_repo", lambda *a, **k: None)
    return _write_skill_fixture(tmp_path, monkeypatch)


def _run(roots, *, active: bool, dry_run: bool = False) -> SyncLog:
    log = SyncLog()
    sync_external_skills_for_provider(
        *roots, {"external-skills": {"fake-skill": {"enabled": active}}}, {}, log,
        dry_run=dry_run, provider="Claude", provider_config=_PC)
    return log


def _store_hashes(project: Path) -> None:
    """The hash state the end of a real sync would have captured."""
    drift_mod._save_hashes(project, {
        p.relative_to(project).as_posix(): content_hash(p.read_text(encoding="utf-8"))
        for p in (project / _SKILL).rglob("*") if p.is_file()}, dry_run=False)


@pytest.fixture
def synced(roots):
    """Skill was active in the previous sync; returns ``(roots, project)``."""
    _run(roots, active=True)
    _store_hashes(roots[1])
    return roots, roots[1]


def _put(project: Path, rel: str, text: str) -> Path:
    path = project / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _claude_tree(project: Path) -> dict:
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in (project / ".claude").rglob("*") if p.is_file()}


def _deletes(log: SyncLog) -> set:
    return {target for tag, target in log.action_targets if tag == "DELETE"}


def test_unmanaged_artifacts_stay(roots):
    """AC-6: own wrapper and own folder survive with one warning each."""
    project = roots[1]
    _put(project, _WRAPPER, "my agent\n")
    _put(project, f"{_SKILL}/SKILL.md", "my skill\n")
    _put(project, f"{_SKILL}/notes/a.md", "a\n")
    before = _claude_tree(project)

    log = _run(roots, active=False)

    assert _claude_tree(project) == before
    assert _deletes(log) == set()
    assert len([w for w in log.warnings if _WRAPPER in w]) == 1
    assert len([w for w in log.warnings if _SKILL in w]) == 1


def test_missing_artifacts_do_not_warn(roots):
    log = _run(roots, active=False)
    assert log.warnings == []


def test_generated_artifacts_are_removed_with_backups(synced):
    """AC-7."""
    roots, project = synced
    wrapper = (project / _WRAPPER).read_bytes()
    contents = {rel: (project / rel).read_bytes() for rel in _FILES}
    (project / _SKILL / "empty").mkdir()

    log = _run(roots, active=False)

    assert _deletes(log) == {_WRAPPER, *_FILES}
    assert not (project / _WRAPPER).exists()
    assert [p.read_bytes() for p in (project / _WRAPPER).parent.glob(
        "fake-role.md.sync-backup-*")] == [wrapper]
    for rel, content in contents.items():
        path = project / rel
        assert not path.exists()
        assert [p.read_bytes() for p in path.parent.glob(
            f"{path.name}.user-backup-*")] == [content]
    assert not (project / _SKILL / "empty").exists()
    assert not (project / _INDEX).exists()

    # Only backups are left: the next sync neither acts nor warns.
    before = _claude_tree(project)
    again = _run(roots, active=False)
    assert _claude_tree(project) == before
    assert again.warnings == []
    assert again.actions == []


def test_own_extra_file_stays(synced):
    """AC-23."""
    roots, project = synced
    own = _put(project, f"{_SKILL}/mine.md", "mine\n")
    log = _run(roots, active=False)
    assert own.read_text(encoding="utf-8") == "mine\n"
    assert not (project / _FILES[0]).exists()
    assert any(f"'{_SKILL}'" in w for w in log.warnings)


def test_hand_edited_entry_stays(synced):
    """AC-24."""
    roots, project = synced
    entry = _put(project, _FILES[0], "edited\n")
    log = _run(roots, active=False)
    assert entry.read_text(encoding="utf-8") == "edited\n"
    assert _FILES[0] not in _deletes(log)
    assert any(f"'{_SKILL}'" in w for w in log.warnings)


def test_entry_without_hash_stays(synced):
    roots, project = synced
    drift_mod._save_hashes(project, {}, dry_run=False)
    before = {rel: (project / rel).read_bytes() for rel in _FILES}
    _run(roots, active=False)
    assert {rel: (project / rel).read_bytes() for rel in _FILES} == before


@pytest.mark.parametrize("backup_fails", [False, True])
def test_adopted_user_file_is_backed_up_or_kept(roots, monkeypatch, backup_fails):
    """AC-39: index plus hash of an old state do not prove ownership."""
    project = roots[1]
    entry = _put(project, _FILES[0], "my own skill\n")
    _put(project, _INDEX, "fake-skill\n")
    _store_hashes(project)
    if backup_fails:
        def _raise(*_args):
            raise OSError("disk full")
        monkeypatch.setattr(drift_mod, "_write_new_file", _raise)

    log = _run(roots, active=False)

    if backup_fails:
        assert entry.read_bytes() == b"my own skill\n"
        assert any(f"'{_SKILL}'" in w for w in log.warnings)
    else:
        assert not entry.exists()
        assert [p.read_bytes() for p in entry.parent.glob("SKILL.md.user-backup-*")] == [
            b"my own skill\n"]


def test_active_skill_without_repo_never_adopts_user_files(roots):
    """AC-25, AC-43: not written, hence not indexed and not deleted later."""
    project = roots[1]
    (project / "external" / "fake-repo").rename(project / "gone")
    wrapper = _put(project, _WRAPPER, "my agent\n")
    entry = _put(project, _FILES[0], "my skill\n")
    _put(project, _INDEX, "other-writer\n")

    _run(roots, active=True)
    assert (project / _INDEX).read_text(encoding="utf-8") == "other-writer\n"
    _store_hashes(project)
    _run(roots, active=False)

    assert wrapper.read_text(encoding="utf-8") == "my agent\n"
    assert entry.read_text(encoding="utf-8") == "my skill\n"


def test_skipped_active_skill_keeps_its_index_entry(synced):
    """AC-43."""
    roots, project = synced
    (project / "external" / "fake-repo").rename(project / "gone")
    _run(roots, active=True)
    assert (project / _INDEX).read_text(encoding="utf-8") == "fake-skill\n"


def test_generated_agent_of_an_active_role_is_ignored(roots):
    """AC-6: the skill role equals an active role -> no delete, no warning."""
    project = roots[1]
    generated = "---\ngenerated-from: 1-generic/fake-role.md@1.0.0\n---\n"
    wrapper = _put(project, _WRAPPER, generated)
    log = _run(roots, active=False)
    assert wrapper.read_text(encoding="utf-8") == generated
    assert log.warnings == []


@pytest.mark.parametrize("dry_run", [False, True])
def test_symlinks_stay(synced, dry_run):
    """AC-44: checked on the unresolved path; targets lie outside the dirs."""
    roots, project = synced
    wrapper_target = project / "shared-role.md"
    (project / _WRAPPER).rename(wrapper_target)
    (project / _WRAPPER).symlink_to(wrapper_target)
    folder_target = project / "shared-skill"
    (project / _SKILL).rename(folder_target)
    (project / _SKILL).symlink_to(folder_target, target_is_directory=True)
    before = {p.name: p.read_bytes() for p in folder_target.iterdir()}
    wrapper = wrapper_target.read_bytes()

    log = _run(roots, active=False, dry_run=dry_run)

    assert (project / _WRAPPER).is_symlink()
    assert (project / _SKILL).is_symlink()
    assert wrapper_target.read_bytes() == wrapper
    assert {p.name: p.read_bytes() for p in folder_target.iterdir()} == before
    assert any(_WRAPPER in w and "symlink" in w for w in log.warnings)
    assert any(_SKILL in w and "symlink" in w for w in log.warnings)


def test_symlinked_entry_stays(synced):
    roots, project = synced
    target = project / "shared.md"
    (project / _FILES[0]).rename(target)
    (project / _FILES[0]).symlink_to(target)
    log = _run(roots, active=False)
    assert (project / _FILES[0]).is_symlink()
    assert target.exists()
    assert any(f"'{_SKILL}'" in w for w in log.warnings)


def test_dry_run_takes_the_same_decisions(synced):
    """AC-8: pending removals equal the real deletes; nothing is written."""
    roots, project = synced
    _put(project, f"{_SKILL}/mine.md", "mine\n")
    before = _claude_tree(project)

    with dry_run_overlay() as pending:
        dry = _run(roots, active=False, dry_run=True)
        removed = {p.relative_to(project).as_posix() for p in pending.removals}
    assert _claude_tree(project) == before

    real = _run(roots, active=False)
    assert _deletes(dry) == _deletes(real) == removed - {_INDEX} == {_WRAPPER, *_FILES}
    assert [w for w in dry.warnings if "backup" not in w] == [
        w for w in real.warnings if "backup" not in w]


def test_dry_run_records_no_removal_for_user_artifacts(roots):
    """AC-8."""
    _put(roots[1], _WRAPPER, "my agent\n")
    _put(roots[1], _FILES[0], "my skill\n")
    with dry_run_overlay() as pending:
        _run(roots, active=False, dry_run=True)
        assert not {p.name for p in pending.removals} & {"fake-role.md", "SKILL.md"}
