"""#1742 / IC-15: the inactive-provider cleanup deletes only what agent-meta owns."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import lib.generated_file_drift as drift_mod  # noqa: E402
import lib.sync_pipeline as sync_pipeline  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_GENERATED = "---\nname: role\ngenerated-from: 1-generic/role.md@1.0.0\n---\nbody\n"
_OLD = {"agents_dir": ".old/agents", "context_file": "AGENTS.md", "isolation-dirs": [".old/"]}
_ACTIVE = {"agents_dir": ".act/agents", "context_file": "ACTIVE.md", "isolation-dirs": [".act/"]}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / ".old" / "agents").mkdir(parents=True)
    return project


def _run(root: Path, pc: dict | None = None, *, providers=(), dry_run=False,
         force=False) -> SyncLog:
    log = SyncLog()
    log.force_user_files = force
    sync_pipeline._sync_stage_legacy_cleanup(
        root, {}, pc or {"Old": dict(_OLD)}, list(providers),
        argparse.Namespace(dry_run=dry_run), log)
    return log


def _tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.is_symlink() or (p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*")}


def _deletes(log: SyncLog) -> list:
    return [target for tag, target in log.action_targets if tag == "DELETE"]


def _ask(monkeypatch, *answers) -> list:
    """Terminal session answering the questions in order; returns the questions."""
    asked: list = []
    replies = iter(answers)
    monkeypatch.setattr(drift_mod, "_is_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *_a: asked.append(1) or next(replies))
    return asked


def _fail_backups(monkeypatch) -> None:
    def _raise(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(drift_mod, "_write_new_file", _raise)


def test_never_configured_provider_keeps_user_files(root):
    """AC-26, AC-28: nothing is deleted, no DELETE action, one warning."""
    (root / ".old" / "agents" / "mine.md").write_text("mine\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    before = _tree(root)

    log = _run(root)

    assert _tree(root) == before
    assert _deletes(log) == []
    kept = [w for w in log.warnings if "AGENTS.md" in w]
    assert len(kept) == 1
    assert drift_mod.FORCE_USER_FILES_NOTICE in kept[0]


def test_removed_provider_loses_only_generated_agents(root):
    """AC-27: marked files go backup-first, the rest stays; second run is a no-op."""
    agents = root / ".old" / "agents"
    (agents / "role.md").write_text(_GENERATED, encoding="utf-8")
    (agents / "mine.md").write_text("mine\n", encoding="utf-8")
    (agents / "latin.md").write_bytes(b"\xff\xfe")
    (agents / "role.md.sync-backup-20260101-000000").write_text(_GENERATED, encoding="utf-8")
    (agents / "sub").mkdir()
    (agents / "sub" / "role.md").write_text(_GENERATED, encoding="utf-8")
    (agents / ".agent-meta-managed").write_text("role.md\n", encoding="utf-8")

    log = _run(root)

    assert not (agents / "role.md").exists()
    new = [p for p in agents.glob("role.md.sync-backup-*") if "20260101" not in p.name]
    assert [p.read_text(encoding="utf-8") for p in new] == [_GENERATED]
    assert (agents / "mine.md").read_bytes() == b"mine\n"
    assert (agents / "latin.md").read_bytes() == b"\xff\xfe"
    assert (agents / "role.md.sync-backup-20260101-000000").exists()
    assert (agents / "sub" / "role.md").exists()
    assert not (agents / ".agent-meta-managed").exists()
    assert ".old/agents/role.md" in _deletes(log)

    after = _tree(root)
    assert _deletes(_run(root)) == []
    assert _tree(root) == after


def test_removed_provider_keeps_user_renamed_generated_copy(root):
    """#1753: a renamed provenance-marked copy not in the managed index survives."""
    agents = root / ".old" / "agents"
    (agents / "role.md").write_text(_GENERATED, encoding="utf-8")
    (agents / "role-renamed.md").write_text(_GENERATED, encoding="utf-8")
    (agents / ".agent-meta-managed").write_text("role.md\n", encoding="utf-8")

    log = _run(root)

    assert not (agents / "role.md").exists()
    new = [p for p in agents.glob("role.md.sync-backup-*") if "20260101" not in p.name]
    assert [p.read_text(encoding="utf-8") for p in new] == [_GENERATED]
    # Renamed copy: same provenance, but not index-listed -> must survive.
    assert (agents / "role-renamed.md").read_text(encoding="utf-8") == _GENERATED
    assert ".old/agents/role-renamed.md" not in _deletes(log)
    assert not (agents / ".agent-meta-managed").exists()


def test_failed_agent_backup_keeps_file_and_index(root, monkeypatch):
    agents = root / ".old" / "agents"
    (agents / "role.md").write_text(_GENERATED, encoding="utf-8")
    (agents / ".agent-meta-managed").write_text("role.md\n", encoding="utf-8")
    before = _tree(root)
    real = Path.write_bytes

    def _write(self, data):
        if ".sync-backup-" in self.name:
            raise OSError("disk full")
        return real(self, data)

    monkeypatch.setattr(Path, "write_bytes", _write)
    _run(root, force=True)  # the flag does not cover agent files
    assert _tree(root) == before


@pytest.mark.parametrize("index", [False, True])
def test_empty_provider_directory_is_removed(root, index):
    if index:
        (root / ".old" / "agents" / ".agent-meta-managed").write_text("gone.md\n", encoding="utf-8")
    log = _run(root)
    assert not (root / ".old").exists()
    assert ".old/agents" in _deletes(log)
    assert ".old" in _deletes(log)


def test_agents_dir_of_an_active_provider_is_skipped(root):
    (root / ".old" / "agents" / "role.md").write_text(_GENERATED, encoding="utf-8")
    before = _tree(root)
    _run(root, {"Old": dict(_OLD), "Act": dict(_ACTIVE, agents_dir=".old/agents")},
         providers=["Act"])
    assert _tree(root) == before


@pytest.mark.parametrize("link", [".old", ".old/agents"])
def test_symlinked_directory_is_untouched(root, link):
    """AC-29: neither the link nor its in-project target is touched."""
    (root / ".old" / "agents").rmdir()
    (root / ".old").rmdir()
    target = root / "shared"
    generated = target / "role.md" if link.endswith("agents") else target / "agents" / "role.md"
    generated.parent.mkdir(parents=True)
    generated.write_text(_GENERATED, encoding="utf-8")
    (root / link).parent.mkdir(exist_ok=True)
    (root / link).symlink_to(target, target_is_directory=True)
    before = _tree(root)

    log = _run(root)

    assert _tree(root) == before
    assert any("symlink" in w for w in log.warnings)
    assert _deletes(log) == []


@pytest.mark.parametrize("inside", [True, False])
def test_symlinked_agent_file_is_untouched(root, tmp_path, inside):
    target = (root if inside else tmp_path) / "shared-role.md"
    target.write_text(_GENERATED, encoding="utf-8")
    link = root / ".old" / "agents" / "role.md"
    link.symlink_to(target)

    _run(root)

    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == _GENERATED


def test_dry_run_reports_the_same_and_changes_nothing(root):
    """AC-30."""
    agents = root / ".old" / "agents"
    (agents / "role.md").write_text(_GENERATED, encoding="utf-8")
    (agents / ".agent-meta-managed").write_text("role.md\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    before = _tree(root)

    dry = _run(root, dry_run=True)
    assert _tree(root) == before
    real = _run(root)
    assert _deletes(dry) == _deletes(real)
    assert [w for w in dry.warnings if "would ask" not in w] == real.warnings


# --- context files (IC-17) ------------------------------------------------


@pytest.mark.parametrize("force", [False, True])
def test_context_file_deleted_with_consent_and_backup(root, monkeypatch, force):
    """AC-48."""
    (root / "AGENTS.md").write_bytes(b"my text\r\n")
    asked = _ask(monkeypatch, "j")

    log = _run(root, force=force)

    assert not (root / "AGENTS.md").exists()
    assert [p.read_bytes() for p in root.glob("AGENTS.md.user-backup-*")] == [b"my text\r\n"]
    assert "AGENTS.md" in _deletes(log)
    assert len(asked) == (0 if force else 1)


def test_context_file_kept_when_declined(root, monkeypatch):
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    asked = _ask(monkeypatch, "")
    log = _run(root)
    assert [p.name for p in root.glob("AGENTS.md*")] == ["AGENTS.md"]
    assert "AGENTS.md" not in _deletes(log)
    assert len(asked) == 1


@pytest.mark.parametrize("answers, force, kept, questions", [
    (("j", "n"), False, True, 2),
    (("j", "j"), False, False, 2),
    ((), True, True, 0),
])
def test_context_file_without_backup(root, monkeypatch, answers, force, kept, questions):
    """AC-49: the flag never deletes a context file without a backup."""
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    _fail_backups(monkeypatch)
    asked = _ask(monkeypatch, *answers)

    log = _run(root, force=force)

    assert (root / "AGENTS.md").exists() is kept
    assert ("AGENTS.md" in _deletes(log)) is not kept
    assert len(asked) == questions
    if kept:
        assert any("AGENTS.md" in w and "kept" in w for w in log.warnings)


@pytest.mark.parametrize("force", [False, True])
def test_dry_run_never_asks_about_context_files(root, monkeypatch, force):
    """AC-50."""
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    asked = _ask(monkeypatch, "j")
    before = _tree(root)
    log = _run(root, dry_run=True, force=force)
    assert asked == []
    assert _tree(root) == before
    assert ("AGENTS.md" in _deletes(log)) is force


def test_shared_context_file_is_asked_once(root, monkeypatch):
    """AC-51."""
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    asked = _ask(monkeypatch, "n", "n")
    other = dict(_OLD, agents_dir=".other/agents", **{"isolation-dirs": [".other/"]})
    _run(root, {"Old": dict(_OLD), "Other": other})
    assert len(asked) == 1


def test_context_file_of_an_active_provider_is_never_asked(root, monkeypatch):
    (root / "AGENTS.md").write_text("my text\n", encoding="utf-8")
    asked = _ask(monkeypatch, "j")
    _run(root, {"Old": dict(_OLD), "Act": dict(_ACTIVE, context_file="AGENTS.md")},
         providers=["Act"], force=True)
    assert asked == []
    assert (root / "AGENTS.md").read_text(encoding="utf-8") == "my text\n"


@pytest.mark.parametrize("force", [False, True])
def test_symlinked_context_file_is_untouched(root, monkeypatch, force):
    (root / "CLAUDE.md").write_text("target\n", encoding="utf-8")
    (root / "AGENTS.md").symlink_to("CLAUDE.md")
    asked = _ask(monkeypatch, "j")
    log = _run(root, force=force)
    assert asked == []
    assert (root / "AGENTS.md").is_symlink()
    assert (root / "CLAUDE.md").read_text(encoding="utf-8") == "target\n"
    assert any("AGENTS.md" in w and "symlink" in w for w in log.warnings)
