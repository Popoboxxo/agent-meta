"""#1742 / IC-16: a skill repo that may hold local work is never removed."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from test_skills import _write_skill_fixture

import scripts.lib.skills as skills_mod
from scripts.lib.log import SyncLog
from scripts.lib.skills import deinit_skill_repo, ensure_skill_repo

_LOCAL = "external/r"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()


@pytest.fixture
def upstream(tmp_path, monkeypatch) -> Path:
    # ``git submodule`` refuses file:// remotes by default.
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "protocol.file.allow")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "always")
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "uploadpack.allowAnySHA1InWant", "true")
    (repo / "SKILL.md").write_text("skill\n", encoding="utf-8")
    (repo / ".gitignore").write_text("*.cache\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "one")
    return repo


@pytest.fixture(params=["submodule", "clone"])
def project(request, tmp_path, upstream) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    _git(root, "init", "-q")
    if request.param == "submodule":
        _git(root, "submodule", "add", "-q", upstream.as_uri(), _LOCAL)
        _git(root, "commit", "-q", "-m", "add skill")
    else:
        _git(root, "clone", "-q", upstream.as_uri(), _LOCAL)
    return root


def _modules(root: Path) -> Path:
    return root / ".git" / "modules" / _LOCAL


def _deinit(root: Path, pin: str = "") -> SyncLog:
    log = SyncLog()
    deinit_skill_repo(root / "meta", root, _LOCAL, log, False,
                      is_submodule=_modules(root).exists(), pinned_commit=pin)
    return log


def _assert_kept(root: Path, log: SyncLog, had_modules: bool) -> None:
    assert (root / _LOCAL).exists()
    assert _modules(root).exists() is had_modules
    assert any("was kept" in w and _LOCAL in w for w in log.warnings), log.warnings


def test_clean_checkout_is_removed(project):
    log = _deinit(project)
    assert not (project / _LOCAL).exists()
    assert not _modules(project).exists()
    assert not any("was kept" in w for w in log.warnings)


def _edit(repo: Path) -> None:
    (repo / "SKILL.md").write_text("changed\n", encoding="utf-8")


def _untracked(repo: Path) -> None:
    (repo / "new.md").write_text("new\n", encoding="utf-8")


def _ignored(repo: Path) -> None:
    (repo / "x.cache").write_text("x\n", encoding="utf-8")


def _stash(repo: Path) -> None:
    _edit(repo)
    _git(repo, "stash")


def _commit(repo: Path) -> None:
    _git(repo, "commit", "-q", "--allow-empty", "-m", "local")


def _commit_on_other_branch(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "wip")
    _commit(repo)
    _git(repo, "checkout", "-q", head)


def _commit_only_in_reflog(repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "--detach")
    _commit(repo)
    _git(repo, "checkout", "-q", head)


def _commit_only_on_tag(repo: Path) -> None:
    _commit_only_in_reflog(repo)
    _git(repo, "tag", "wip", "HEAD@{1}")
    _git(repo, "reflog", "expire", "--expire=now", "--all")


def _skip_worktree(repo: Path) -> None:
    _git(repo, "update-index", "--skip-worktree", "SKILL.md")
    _edit(repo)


def _assume_unchanged(repo: Path) -> None:
    _git(repo, "update-index", "--assume-unchanged", "SKILL.md")
    _edit(repo)


@pytest.mark.parametrize("work", [
    _edit, _untracked, _ignored, _stash, _commit, _commit_on_other_branch,
    _commit_only_in_reflog, _commit_only_on_tag, _skip_worktree, _assume_unchanged])
def test_local_work_is_kept(project, work):
    """AC-31, AC-53 (ignored file)."""
    had_modules = _modules(project).exists()
    work(project / _LOCAL)
    _assert_kept(project, _deinit(project), had_modules)


def _detached_unreferenced_pin(upstream: Path, repo: Path) -> str:
    """Check *repo* out on a commit no remote ref contains, like a fetched pin."""
    branch = _git(upstream, "symbolic-ref", "--short", "HEAD")
    _git(upstream, "checkout", "-q", "-b", "temp")
    _git(upstream, "commit", "-q", "--allow-empty", "-m", "pinned")
    pin = _git(upstream, "rev-parse", "HEAD")
    _git(upstream, "checkout", "-q", branch)
    _git(upstream, "branch", "-D", "temp")
    _git(repo, "fetch", "-q", "origin", pin)
    _git(repo, "checkout", "-q", pin)
    return pin


def test_detached_pin_is_not_local_work(project, upstream):
    """AC-40."""
    pin = _detached_unreferenced_pin(upstream, project / _LOCAL)
    _deinit(project, pin)
    assert not (project / _LOCAL).exists()


@pytest.mark.parametrize("pin", ["", "--all", "0" * 40])
def test_unusable_pin_never_unlocks_the_delete(project, upstream, pin):
    had_modules = _modules(project).exists()
    _detached_unreferenced_pin(upstream, project / _LOCAL)
    _assert_kept(project, _deinit(project, pin), had_modules)


def test_foreign_git_dir_in_the_environment_is_ignored(project, tmp_path, monkeypatch):
    """Inside a hook GIT_DIR points elsewhere; the answer must be the checkout's."""
    had_modules = _modules(project).exists()
    _edit(project / _LOCAL)
    clean = tmp_path / "clean"
    clean.mkdir()
    _git(clean, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(clean / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(clean))
    _assert_kept(project, _deinit(project), had_modules)


def test_git_failure_keeps_the_repo(project, monkeypatch):
    had_modules = _modules(project).exists()

    def _timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(skills_mod, "_git", _timeout)
    _assert_kept(project, _deinit(project), had_modules)


@pytest.mark.parametrize("project", ["submodule"], indirect=True)
@pytest.mark.parametrize("deinit", [False, True])
def test_module_directory_without_checkout_is_kept(project, deinit):
    """AC-53: commits and stashes may live on in ``.git/modules``."""
    if deinit:
        _git(project, "submodule", "deinit", "-f", _LOCAL)
    else:
        for child in (project / _LOCAL).iterdir():
            child.unlink()
    log = _deinit(project)
    _assert_kept(project, log, True)
    assert str(Path(".git") / "modules" / _LOCAL) in " ".join(log.warnings)


def test_directory_without_git_is_kept(tmp_path):
    (tmp_path / _LOCAL).mkdir(parents=True)
    (tmp_path / _LOCAL / "mine.md").write_text("mine\n", encoding="utf-8")
    _assert_kept(tmp_path, _deinit(tmp_path), False)


@pytest.mark.parametrize("project", ["submodule"], indirect=True)
def test_ensure_does_not_clean_up_local_work(project, upstream, monkeypatch):
    """AC-54: "already exists" with a leftover module directory -> hands off."""
    _commit(project / _LOCAL)
    _git(project, "submodule", "deinit", "-f", _LOCAL)
    (project / _LOCAL).rmdir()
    before = (project / ".git" / "config").read_bytes()
    calls: list = []

    def _conflict(cmd, _cwd):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: 'external/r' already exists")

    monkeypatch.setattr(skills_mod, "_run_git_network", _conflict)
    log = SyncLog()
    ensure_skill_repo(project / "meta", project, "r",
                      {"repo": upstream.as_uri(), "local_path": _LOCAL}, "", log)

    assert len(calls) == 1
    assert _modules(project).exists()
    assert (project / ".git" / "config").read_bytes() == before
    assert len(log.warnings) == 1
    assert "rm -rf" not in log.warnings[0]


def test_ensure_still_retries_without_leftovers(tmp_path, monkeypatch):
    calls: list = []

    def _conflict(cmd, _cwd):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, b"", b"already exists in the index")

    monkeypatch.setattr(skills_mod, "_run_git_network", _conflict)
    _git(tmp_path, "init", "-q")
    ensure_skill_repo(tmp_path / "meta", tmp_path, "r",
                      {"repo": "https://example.invalid/r", "local_path": _LOCAL}, "", SyncLog())
    assert len(calls) == 2


@pytest.mark.parametrize("override", [None, "b" * 40])
def test_sync_passes_the_effective_pin(tmp_path, monkeypatch, override):
    """AC-42: a project override wins over the registry pin."""
    meta, project = _write_skill_fixture(tmp_path, monkeypatch)
    registry = meta / "config" / "skills-registry.yaml"
    registry.write_text(registry.read_text(encoding="utf-8").replace(
        "    local_path: external/fake-repo\n",
        f"    local_path: external/fake-repo\n    pinned_commit: {'a' * 40}\n"),
        encoding="utf-8")
    pins: list = []
    monkeypatch.setattr(
        skills_mod, "deinit_skill_repo", lambda *a, **k: pins.append(k["pinned_commit"]))
    skill = {"enabled": False, **({"pinned_commit": override} if override else {})}
    skills_mod.sync_external_skills_for_provider(
        meta, project, {"external-skills": {"fake-skill": skill}}, {}, SyncLog(),
        dry_run=False, provider="Claude", provider_config={
            "Claude": {"agents_dir": ".claude/agents", "skills_dir": ".claude/skills"}})
    assert pins == [override or "a" * 40]
