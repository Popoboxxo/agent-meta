"""Repository identity resolution (Issue #1188, T15, AC-16 / D9 / K-12).

``parse_remote_url`` is the pure, offline parser for the four supported remote
shapes; ``resolve_repository`` applies the strict precedence
``issue-conventions.repository.*`` -> ``git.remote-url`` -> CI env and raises
exactly one error only when all three sources are absent or unparsable.

No test here touches the network or a shell: the identity is data (K-4), the
repo containment rule forbids a ``git`` invocation.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    RepositoryIdentity,
    parse_ci_project_path,
    parse_github_repository_env,
    parse_remote_url,
    resolve_repository,
)
from lib.issue_conventions import IssueConfigError  # noqa: E402


def _identity(owner: str, repo: str, project_id: str, host: str) -> RepositoryIdentity:
    return RepositoryIdentity(
        owner=owner, repo=repo, project_id=project_id, host=host
    )


# ---------------------------------------------------------------------------
# Parser: the four remote forms (AC-16)
# ---------------------------------------------------------------------------

def test_https_url():
    identity = parse_remote_url("https://github.com/owner/repo.git")

    assert identity == _identity("owner", "repo", "owner%2Frepo", "github.com")


def test_ssh_url():
    identity = parse_remote_url("git@github.com:owner/repo.git")

    assert identity == _identity("owner", "repo", "owner%2Frepo", "github.com")


def test_suffixless_url():
    identity = parse_remote_url("https://git.example.org/owner/repo")

    assert identity == _identity("owner", "repo", "owner%2Frepo", "git.example.org")


def test_gitlab_subgroup():
    identity = parse_remote_url("https://gitlab.com/group/sub/repo")

    assert identity.project_id == "group%2Fsub%2Frepo"
    assert identity.owner == "group"
    assert identity.repo == "repo"
    assert identity.host == "gitlab.com"


def test_gitea_path_form():
    identity = parse_remote_url("https://codeberg.org/owner/repo.git")

    assert identity == _identity("owner", "repo", "owner%2Frepo", "codeberg.org")


def test_unparsable_raises_with_url_in_message():
    url = "not-a-remote"

    with pytest.raises(IssueConfigError) as excinfo:
        parse_remote_url(url)

    message = str(excinfo.value)
    assert url in message
    assert "owner=''" not in message
    assert 'owner=""' not in message


# ---------------------------------------------------------------------------
# Precedence chain (D9 / K-12)
# ---------------------------------------------------------------------------

def test_repository_override_wins_over_remote():
    config = {
        "issue-conventions": {
            "repository": {"owner": "fork-owner", "repo": "fork-repo"}
        },
        "git": {"remote-url": "https://github.com/upstream/repo.git"},
    }

    identity = resolve_repository(config, None, env={})

    assert identity.owner == "fork-owner"
    assert identity.repo == "fork-repo"
    assert identity.project_id == "fork-owner%2Ffork-repo"


def test_remote_used_when_no_override():
    config = {"git": {"remote-url": "git@github.com:owner/repo.git"}}

    identity = resolve_repository(config, None, env={"GITHUB_REPOSITORY": "env/repo"})

    assert identity.owner == "owner"
    assert identity.repo == "repo"
    assert identity.host == "github.com"


def test_github_repository_env_fallback():
    config = {"git": {"remote-url": ""}}

    identity = resolve_repository(config, None, env={"GITHUB_REPOSITORY": "owner/repo"})

    assert identity.owner == "owner"
    assert identity.repo == "repo"
    assert identity.project_id == "owner%2Frepo"


def test_ci_project_path_fallback_gitlab():
    identity = resolve_repository(None, None, env={"CI_PROJECT_PATH": "group/sub/repo"})

    assert identity.project_id == "group%2Fsub%2Frepo"
    assert identity.owner == "group"
    assert identity.repo == "repo"


def test_env_without_slash_is_skipped_as_unparsable():
    assert parse_github_repository_env("foo") is None

    with pytest.raises(IssueConfigError) as excinfo:
        resolve_repository(None, None, env={"GITHUB_REPOSITORY": "foo"})

    message = str(excinfo.value)
    assert "issue-conventions.repository" in message
    assert "owner=" not in message


def test_all_sources_empty_raises_one_message_naming_three_ways():
    with pytest.raises(IssueConfigError) as excinfo:
        resolve_repository(None, None, env={})

    message = str(excinfo.value)
    assert "issue-conventions.repository" in message
    assert "git.remote-url" in message
    assert "GITHUB_REPOSITORY" in message
    assert "CI_PROJECT_PATH" in message


def test_error_never_emits_empty_owner_or_repo():
    with pytest.raises(IssueConfigError) as excinfo:
        resolve_repository({"git": {"remote-url": "not-a-remote"}}, None, env={})

    message = str(excinfo.value)
    for marker in (
        "owner=''",
        'owner=""',
        "repo=''",
        'repo=""',
        "owner=None",
        "repo=None",
        "owner: ",
        "repo: ",
    ):
        assert marker not in message
    assert "not-a-remote" in message


def test_resolve_repository_never_reads_shell(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("resolve_repository must not spawn a subprocess")

    for name in ("Popen", "run", "call", "check_call", "check_output", "getoutput"):
        monkeypatch.setattr(subprocess, name, _boom)
    monkeypatch.setattr(os, "system", _boom)
    monkeypatch.setattr(os, "popen", _boom)

    config = {"git": {"remote-url": "https://github.com/owner/repo.git"}}

    identity = resolve_repository(config, None, env={})

    assert identity.owner == "owner"
    assert identity.repo == "repo"


def test_single_segment_slug_is_unparsable():
    assert parse_ci_project_path("group") is None
    assert parse_ci_project_path("") is None
    assert parse_github_repository_env("") is None

    identity = parse_ci_project_path("group/repo")
    assert identity is not None
    assert identity.owner == "group"
    assert identity.repo == "repo"
