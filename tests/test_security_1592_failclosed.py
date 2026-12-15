"""Issue #1592 work package 5: fail-open in hooks and checks.

Covers:
* repo-containment shell detector: unresolved ``$VAR`` write targets and
  ``mv -t/--target-directory`` destinations fail closed;
* kernel git_gate: chained/explicit commands classify every command;
* secret-scan pre-commit hook: git root resolution failure blocks;
* consistency-check ``--changed``: git failures raise/exit instead of
  silently scanning zero files.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_HOOKS_DIR = _REPO_ROOT / "hooks" / "1-generic"
_LIB_DIR = _HOOKS_DIR / "lib"
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
if str(_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_DIR))

from lib import secret_scan  # noqa: E402
from kernel import git_gate  # noqa: E402
from kernel import model as kernel_model  # noqa: E402
import kernel  # noqa: E402

_BASH = shutil.which("bash") or "bash"


def _load_containment_shell():
    path = _LIB_DIR / "hook_containment_shell.py"
    spec = importlib.util.spec_from_file_location("hook_containment_shell", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _call(module, argv, stdin: str = ""):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = module.main(argv, stdin)
    return rc, stdout.getvalue(), stderr.getvalue()


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    meta = root / ".meta-config"
    meta.mkdir(parents=True)
    (meta / "project.yaml").write_text(
        "repo_containment:\n  enabled: true\n", encoding="utf-8"
    )
    return root


def _clean_env() -> dict:
    env = dict(os.environ)
    env.pop("AM_PROJECT_DIR", None)
    env.pop("CLAUDE_PROJECT_DIR", None)
    return env


def _run_hook(payload: dict, process_cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_BASH, str(_HOOKS_DIR / "repo-containment.sh")],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(process_cwd),
        env=_clean_env(),
        timeout=SCRIPT_TIMEOUT,
    )


def _load_consistency_check():
    path = _SCRIPTS_DIR / "consistency-check.py"
    spec = importlib.util.spec_from_file_location(
        "security_1592_consistency_check", path
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# 1. repo-containment: unresolved $VAR targets + mv target-directory
# ---------------------------------------------------------------------------


def test_shell_detector_unresolved_var_is_not_skipped(tmp_path):
    root = _project(tmp_path)
    module = _load_containment_shell()
    rc, stdout, stderr = _call(module, [str(root)], "touch $OUTSIDE/x\n")
    assert rc == 0, stderr
    assert stdout.strip(), "unresolved variable target must not be skipped"
    assert "OUTSIDE" in stdout


def test_shell_detector_mv_target_directory_is_reported(tmp_path):
    root = _project(tmp_path)
    source = root / "source"
    source.write_text("x", encoding="utf-8")
    module = _load_containment_shell()
    rc, stdout, stderr = _call(
        module, [str(root)], "mv -t /etc/outside source\n"
    )
    assert rc == 0, stderr
    assert "/etc/outside" in stdout.splitlines()


@pytest.mark.parametrize(
    "command",
    [
        "touch $OUTSIDE/x",
        "mv -t /etc/outside source",
    ],
)
def test_hook_blocks_unresolved_var_and_mv_target_dir(tmp_path, command):
    root = _project(tmp_path)
    (root / "source").write_text("x", encoding="utf-8")
    result = _run_hook(
        {"tool_name": "Bash", "tool_input": {"command": command},
         "cwd": str(root)},
        root,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "REPO_CONTAINMENT" in result.stderr


# ---------------------------------------------------------------------------
# 2. kernel git_gate: classify every command in a shell chain
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "command,category,scope",
    [
        ("git status && git push origin main", "mutation", "broad"),
        ("git status; git reset --hard", "destructive", "broad"),
        ("echo ok || git merge feature", "mutation", "broad"),
        ("git status | git commit -m x", "mutation", "narrow"),
        ("git log --oneline\n git push", "mutation", "broad"),
        ("git status && git status", "none", "narrow"),
        ('echo "a; git push"', "none", "narrow"),
    ],
)
def test_classify_git_handles_command_chains(command, category, scope):
    result = git_gate.classify_git(command)
    assert (result.category, result.scope) == (category, scope)


def test_kernel_decide_denies_chained_git_mutation():
    decision = kernel.decide(
        kernel_model.NormEvent(
            tool_kind="shell", command="git status && git push origin main"
        )
    )
    assert decision.outcome == "deny"
    assert decision.reason == "git.mutation"


# ---------------------------------------------------------------------------
# 3. secret-scan pre-commit hook: git root failure blocks
# ---------------------------------------------------------------------------


def test_secret_scan_hook_fails_closed_on_git_root_error(tmp_path):
    body = secret_scan._hook_body(_REPO_ROOT, sys.executable, tmp_path)
    hook = tmp_path / "pre-commit"
    hook.write_text(body, encoding="utf-8")
    hook.chmod(0o755)
    non_repo = tmp_path / "not-a-repo"
    non_repo.mkdir()
    result = subprocess.run(
        ["/bin/sh", str(hook)],
        cwd=str(non_repo),
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT,
    )
    assert result.returncode != 0, result.stdout + result.stderr
    assert "secret-scan" in (result.stdout + result.stderr)


# ---------------------------------------------------------------------------
# 4. consistency-check --changed: git failure is not an empty change set
# ---------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True,
                   capture_output=True, text=True)


def test_get_changed_files_raises_on_non_git_root(tmp_path):
    cc = _load_consistency_check()
    git_error = getattr(cc, "GitError", RuntimeError)
    with pytest.raises(git_error):
        cc.get_changed_files(tmp_path)


def test_get_changed_files_raises_on_git_command_failure(tmp_path, monkeypatch):
    cc = _load_consistency_check()
    git_error = getattr(cc, "GitError", RuntimeError)

    def fake_run(argv, **_kwargs):
        if argv[:2] == ["git", "rev-parse"] and "--is-inside-work-tree" in argv:
            return subprocess.CompletedProcess(argv, 0, "true\n", "")
        if argv[:2] == ["git", "rev-parse"] and "--verify" in argv:
            return subprocess.CompletedProcess(argv, 0, "deadbeef\n", "")
        if argv[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(
                argv, 128, "", "fatal: simulated diff failure"
            )
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(cc.subprocess, "run", fake_run)
    with pytest.raises(git_error):
        cc.get_changed_files(tmp_path)


def test_consistency_cli_changed_fails_on_non_git_root(tmp_path):
    result = subprocess.run(
        [sys.executable, str(_SCRIPTS_DIR / "consistency-check.py"),
         "--root", str(tmp_path), "--changed"],
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "git" in (result.stdout + result.stderr).lower()


def test_get_changed_files_fresh_repo_without_head(tmp_path):
    cc = _load_consistency_check()
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    target = repo / "agents" / "1-generic" / "x.md"
    target.parent.mkdir(parents=True)
    target.write_text("# x\n", encoding="utf-8")
    _git(repo, "add", ".")
    changed = cc.get_changed_files(repo)
    assert "agents/1-generic/x.md" in changed


def test_get_changed_files_reports_tracked_worktree_change(tmp_path):
    cc = _load_consistency_check()
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "probe@example.com")
    _git(repo, "config", "user.name", "Probe")
    target = repo / "agents" / "1-generic" / "x.md"
    target.parent.mkdir(parents=True)
    target.write_text("# x\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")
    target.write_text("# changed\n", encoding="utf-8")
    changed = cc.get_changed_files(repo)
    assert "agents/1-generic/x.md" in changed
