"""End-to-end ``--scan-staged`` with ``security.secret-scan-allow`` (task 4).

Runs the real CLI against temp Git repositories: without an allowlist the
output and exit code are unchanged, with one the hit is suppressed and counted,
and an invalid block fails closed. All secret-looking values are assembled at
runtime so this file never carries a literal credential pattern.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _aws_key() -> str:
    return "AKIA" + "ABCDEFGHIJKLMNOP"


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)


def _scan(project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--scan-staged"],
        cwd=project, capture_output=True, text=True)


def _stage(project: Path, rel_path: str, content: str) -> None:
    target = project / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", rel_path], cwd=project, check=True)


def _stage_allowlist(project: Path, body: str) -> None:
    _stage(project, ".meta-config/project.yaml",
          "security:\n  secret-scan-allow:\n" + body)


def _suppressed_line(stdout: str) -> str:
    lines = [line for line in stdout.splitlines() if "suppressed by" in line]
    assert len(lines) == 1, stdout
    return lines[0]


# --------------------------------------------------------------------------- #
# AC-1 -- unchanged without an allowlist                                      #
# --------------------------------------------------------------------------- #

def test_task_4_clean_repo_output_unchanged(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, "file.py", "print('hello')\n")
    result = _scan(tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "Secret scan passed -- no findings in staged files."


def test_task_4_secret_without_allowlist_still_blocks(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, "config.py", f'AWS_KEY = "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1
    assert "config.py:1: AWS access key ID" in result.stdout
    assert "suppressed" not in result.stdout


# --------------------------------------------------------------------------- #
# AC-2/AC-3 -- path allowlist                                                 #
# --------------------------------------------------------------------------- #

def test_task_4_path_allowlist_unblocks(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**/*.yaml\"\n")
    _stage(tmp_path, "tests/fixtures/demo.yaml", f'key: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "path=1, pattern=0, pragma=0" in _suppressed_line(result.stdout)


def test_task_4_outside_path_still_blocks(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**/*.yaml\"\n")
    _stage(tmp_path, "docs/other.md", f'key: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1
    assert "docs/other.md:1: AWS access key ID" in result.stdout


def test_task_4_pattern_is_path_bound(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(
        tmp_path,
        "    patterns:\n"
        "      - regex: \"^AKIA[A-Z]{16}$\"\n"
        "        paths: [\"tests/fixtures/**\"]\n"
        "        reason: \"synthetic fixture value\"\n",
    )
    _stage(tmp_path, "docs/other.md", f'key: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1  # same value, wrong path -> binding wins
    assert "suppressed" not in result.stdout


# --------------------------------------------------------------------------- #
# AC-7/AC-8 -- hit-based counter, no values                                   #
# --------------------------------------------------------------------------- #

def test_task_4_suppressed_counter_counts_hits(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**\"\n")
    # Two hits of the SAME pattern on ONE line: counting is hit-based, not
    # line-based (AC-7), so the counter must say 2.
    _stage(tmp_path, "tests/fixtures/demo.yaml",
           f'a: "{_aws_key()}" b: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "2 finding(s) suppressed" in _suppressed_line(result.stdout)


def test_task_4_counter_line_has_no_values(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**\"\n")
    _stage(tmp_path, "tests/fixtures/demo.yaml", f'key: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert _aws_key() not in result.stdout
    assert _aws_key()[4:] not in result.stdout


# --------------------------------------------------------------------------- #
# Pragmas                                                                     #
# --------------------------------------------------------------------------- #

def test_task_4_trailing_line_pragma_unblocks_in_declared_path(tmp_path):
    _init_repo(tmp_path)
    # F-01: a pragma only acts inside a declared path.
    _stage_allowlist(tmp_path, "    paths:\n      - \"fixture.py\"\n")
    _stage(tmp_path, "fixture.py", f'KEY = "{_aws_key()}"  # secret-scan: allow\n')
    result = _scan(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "pragma=1" in _suppressed_line(result.stdout)


def test_task_4_standalone_line_pragma_does_not_unblock(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, "fixture.py", f'# secret-scan: allow\nKEY = "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1


def test_task_4_line_pragma_outside_declared_paths_does_not_unblock(tmp_path):
    """F-01: a pragma in an undeclared production path is not an exemption."""
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**\"\n")
    _stage(tmp_path, "src/app.py", f'KEY = "{_aws_key()}"  # secret-scan: allow\n')
    result = _scan(tmp_path)
    assert result.returncode == 1, result.stdout
    assert "src/app.py:1: AWS access key ID" in result.stdout
    assert "suppressed" not in result.stdout


def test_task_4_file_pragma_unblocks_whole_file(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"fixture.py\"\n")
    _stage(tmp_path, "fixture.py", f'# secret-scan: allow-file\nKEY = "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "pragma=1" in _suppressed_line(result.stdout)


def test_task_4_file_pragma_outside_declared_paths_does_not_unblock(tmp_path):
    """F-01 for the file-wide form as well."""
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"tests/fixtures/**\"\n")
    _stage(tmp_path, "src/app.py", f'# secret-scan: allow-file\nKEY = "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1, result.stdout
    assert "suppressed" not in result.stdout


def test_task_4_uncommitted_file_pragma_does_not_unblock(tmp_path):
    """A pragma that is not part of the commit never unblocks.

    The staged read itself is pinned by
    ``test_task_2_file_pragma_reads_the_staged_blob``; end-to-end this case is
    additionally covered by the F-01 scope rule, which is why it stays green
    even if the reader regresses.
    """
    _init_repo(tmp_path)
    staged = f'KEY = "{_aws_key()}"\n'
    _stage(tmp_path, "fixture.py", staged)
    # Unstaged edit only: the pragma is not part of the commit.
    (tmp_path / "fixture.py").write_text(
        "# secret-scan: allow-file\n" + staged, encoding="utf-8")
    result = _scan(tmp_path)
    assert result.returncode == 1, result.stdout
    assert "fixture.py:1: AWS access key ID" in result.stdout
    assert "suppressed" not in result.stdout


# --------------------------------------------------------------------------- #
# AC-9/AC-13 -- fail-closed                                                   #
# --------------------------------------------------------------------------- #

def test_task_4_invalid_config_fails_closed(tmp_path):
    _init_repo(tmp_path)
    _stage_allowlist(tmp_path, "    paths:\n      - \"**\"\n")
    _stage(tmp_path, "tests/fixtures/demo.yaml", f'key: "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1
    assert "tests/fixtures/demo.yaml:1" in result.stdout


def test_task_4_unreadable_config_fails_closed(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, ".meta-config/project.yaml", "security: [unclosed\n")
    _stage(tmp_path, "config.py", f'AWS_KEY = "{_aws_key()}"\n')
    result = _scan(tmp_path)
    assert result.returncode == 1
    assert "Traceback" not in result.stdout + result.stderr
