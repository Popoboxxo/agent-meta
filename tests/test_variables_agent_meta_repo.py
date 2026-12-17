from pathlib import Path

from scripts.lib.variables import derive_agent_meta_repo, _git_remote_url, parse_repo_slug


def test_parse_repo_slug_https():
    assert parse_repo_slug("https://github.com/Popoboxxo/agent-meta.git") == "Popoboxxo/agent-meta"


def test_derive_agent_meta_repo_from_worktree_commondir(tmp_path):
    """Worktree .git is a file pointing at gitdir; remotes live in commondir config."""
    project = tmp_path / "project"
    project.mkdir()
    # Simulate worktree gitdir layout: gitdir/config absent, commondir points to common dir.
    common = tmp_path / "common"
    common.mkdir()
    (common / "config").write_text(
        '[core]\n\trepositoryformatversion = 0\n'
        '[remote "origin"]\n\turl = https://github.com/Popoboxxo/agent-meta.git\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n',
        encoding="utf-8",
    )
    gitdir = tmp_path / "gitdir"
    gitdir.mkdir()
    (gitdir / "commondir").write_text("../common\n", encoding="utf-8")
    (project / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")

    assert _git_remote_url(project) == "https://github.com/Popoboxxo/agent-meta.git"
    assert derive_agent_meta_repo(project, project, "") == "Popoboxxo/agent-meta"


def test_derive_agent_meta_repo_prefers_explicit_path_in_gitmodules(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / ".gitmodules").write_text(
        '[submodule ".agent-meta"]\n\tpath = .agent-meta\n\turl = https://github.com/Popoboxxo/agent-meta.git\n',
        encoding="utf-8",
    )
    agent_meta_root = project / ".agent-meta"
    agent_meta_root.mkdir()
    assert derive_agent_meta_repo(agent_meta_root, project, ".agent-meta") == "Popoboxxo/agent-meta"
