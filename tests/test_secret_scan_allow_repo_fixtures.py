"""Repo-local allowlist for the synthetic ``sk-live-...`` fixtures.

Three test modules carry synthetic ``sk-live-...`` values for the #1594 masking
and redaction tests. A commit that merely touched such a fixture was blocked by
``python3 scripts/sync.py --scan-staged``. The ``security.secret-scan-allow``
block in the repository's own ``.meta-config/project.yaml`` exempts exactly
those values in exactly those files -- no ``tests/**`` or ``docs/**`` glob, and
no ``paths`` entry either, so only the declared value/path pairs are covered.

These tests pin that contract against the real config:

* the fixture is suppressed and counted as ``pattern=`` (never blocking),
* the same value outside a declared path still blocks,
* a real secret outside a declared path still blocks,
* ``--validate`` still rejects a malformed block.

Fixture values are assembled at runtime (as in
``tests/test_scan_staged_allowlist.py``) so this module never carries a literal
credential pattern.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import secret_scan_allow as allow  # noqa: E402

_CONFIG_REL = ".meta-config/project.yaml"
_SECRET_FIXTURE = "tests/test_security_1593_1594_sec_lib.py"
_BEARER_FIXTURES = (
    "tests/test_mcp_stale_servers_key.py",
    "tests/test_hook_mod_guards.py",
)


def _secret_value() -> str:
    return "sk-" + "live-" + "0123456789abcdef"


def _bearer_value() -> str:
    return "sk-" + "live-" + "abc123XYZ789secret"


def _secret_line() -> str:
    return 'secret = "' + _secret_value() + '"\n'


def _bearer_line() -> str:
    return '"Authorization": "Bearer ' + _bearer_value() + '"\n'


def _repo_config() -> dict:
    return allow.load_allow_config(_REPO_ROOT)


def _repo_security_block() -> str:
    """The ``security:`` block of the real repo config, verbatim.

    Staging the *real* block (instead of a copy in this test) keeps the fixture
    test honest: a config edit that drops the exemption fails here as well.
    """
    lines = (_REPO_ROOT / _CONFIG_REL).read_text(encoding="utf-8").splitlines(keepends=True)
    start = lines.index("security:\n")
    block = [lines[start]]
    for line in lines[start + 1:]:
        stripped = line.strip()
        if stripped and not line.startswith((" ", "\t")) and not stripped.startswith("#"):
            break
        block.append(line)
    return "".join(block)


# --------------------------------------------------------------------------- #
# The declared block is valid and value/path bound                            #
# --------------------------------------------------------------------------- #

def test_repo_allowlist_block_is_valid():
    assert allow.allow_config_violations(_repo_config()) == []


def test_repo_allowlist_is_bound_to_value_and_exact_path():
    rules = allow.normalize_allow_config(_repo_config())
    assert rules

    hit = 'secret = "' + _secret_value()
    bearer = "Bearer " + _bearer_value()
    assert allow.value_allowed(_SECRET_FIXTURE, hit, rules) == "pattern"
    for fixture in _BEARER_FIXTURES:
        assert allow.value_allowed(fixture, bearer, rules) == "pattern"

    # Wrong path, same value -> not exempt (binding wins).
    assert allow.value_allowed("docs/example.md", hit, rules) is None
    assert allow.value_allowed("src/app.py", bearer, rules) is None
    # Wrong value shape, declared path -> not exempt (the regex is not a wildcard).
    assert allow.value_allowed(
        _SECRET_FIXTURE, 'secret = "' + "sk-" + "live-" + "G" * 16, rules) is None


# --------------------------------------------------------------------------- #
# End-to-end: suppressed as INFO, real secrets keep blocking                  #
# --------------------------------------------------------------------------- #

def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)


def _stage(project: Path, rel_path: str, content: str) -> None:
    target = project / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", rel_path], cwd=project, check=True)


def _scan(project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--scan-staged"],
        cwd=project, capture_output=True, text=True)


def test_fixtures_suppressed_and_real_secret_still_blocks(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, _CONFIG_REL, _repo_security_block())
    _stage(tmp_path, _SECRET_FIXTURE, _secret_line())
    _stage(tmp_path, _BEARER_FIXTURES[0], _bearer_line())
    # A real-looking credential outside every declared path must still block.
    _stage(tmp_path, "scripts/leak.py", 'AWS_KEY = "AKIA' + 'ABCDEFGHIJKLMNOP"\n')

    result = _scan(tmp_path)

    assert result.returncode == 1, result.stdout
    assert "scripts/leak.py:1: AWS access key ID" in result.stdout
    assert _secret_value() not in result.stdout
    counter = [line for line in result.stdout.splitlines() if "suppressed by" in line]
    assert len(counter) == 1, result.stdout
    assert "2 finding(s) suppressed" in counter[0]
    assert "path=0, pattern=2, pragma=0" in counter[0]


def test_same_fixture_value_outside_declared_path_blocks(tmp_path):
    _init_repo(tmp_path)
    _stage(tmp_path, _CONFIG_REL, _repo_security_block())
    _stage(tmp_path, "tests/test_new_redaction.py", _bearer_line())

    result = _scan(tmp_path)

    assert result.returncode == 1, result.stdout
    assert "tests/test_new_redaction.py:1: Literal Bearer token" in result.stdout
    assert "suppressed" not in result.stdout


# --------------------------------------------------------------------------- #
# --validate keeps rejecting a malformed block                                #
# --------------------------------------------------------------------------- #

def _project(tmp_path: Path, security_block: str) -> Path:
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "REQUIREMENTS.md").write_text("# Requirements\n", encoding="utf-8")
    (tmp_path / "docs" / "INDEX.md").write_text(
        "# Documentation Index\n\n- [Requirements](REQUIREMENTS.md)\n", encoding="utf-8")
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "project:\n  name: t\n  prefix: t\nai-providers: [Claude]\n"
        "roles: [orchestrator, developer, git]\n" + security_block, encoding="utf-8")
    return tmp_path


def test_validate_rejects_malformed_repo_style_block(tmp_path):
    # Same shape as the repo block, but without the mandatory `reason`.
    malformed = "".join(
        line for line in _repo_security_block().splitlines(keepends=True)
        if "reason:" not in line)
    project = _project(tmp_path, malformed)

    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--validate"],
        cwd=project, capture_output=True, text=True)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "security.secret-scan-allow.patterns[0].reason" in result.stdout + result.stderr


def test_validate_accepts_the_repo_block(tmp_path):
    project = _project(tmp_path, _repo_security_block())

    result = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--validate"],
        cwd=project, capture_output=True, text=True)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "security.secret-scan-allow" not in result.stdout + result.stderr
