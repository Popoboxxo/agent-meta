import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=tmp_path, check=True, capture_output=True)
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "ai-providers: [Claude]\nroles: [orchestrator, code-reviewer, security-auditor]\n",
        encoding="utf-8")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "base")
    return tmp_path


def _run(repo, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "select_specialists.py"), *args],
                          cwd=repo, capture_output=True, text=True)


def test_reports_untracked_files_too(repo):
    (repo / "src").mkdir()
    (repo / "src" / "login.py").write_text("x\n", encoding="utf-8")
    result = _run(repo, "--base", "HEAD")
    assert result.returncode == 0, result.stderr
    assert "security-auditor" in result.stdout and "src/login.py" in result.stdout


@pytest.mark.parametrize("args", [
    (), ("--base", "--output=x"), ("--base", "nope"), ("--base", "HEAD", "--task", "x")])
def test_takes_nothing_but_a_git_base(repo, args):
    assert _run(repo, *args).returncode == 2


def test_broken_project_config_is_reported_as_input_error(repo):
    (repo / ".meta-config" / "project.yaml").write_text("ai-providers: [\n", encoding="utf-8")
    result = _run(repo, "--base", "HEAD")
    assert result.returncode == 2
