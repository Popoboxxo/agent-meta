"""Issue #1482: configurable secret-scan modes (`commit` | `manual` | `off`).

Covers mode resolution (including the legacy `secret_scan` boolean), the
managed Git pre-commit hook that actually wires the scanner into the commit
path, the `--validate` error/warning matrix and the rendered agent prose.

All secret-looking content is synthetic and assembled at runtime so this test
file never carries a literal credential pattern (which would trip the very
hook it exercises).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_FIX = Path(__file__).resolve().parent / "fixtures" / "active-set" / "p10"

sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import secret_scan  # noqa: E402
from lib.auto_commit import render_auto_commit_block  # noqa: E402


def _synthetic_aws_key() -> str:
    # Splitting the literal keeps the regex pattern out of this file's diff.
    return "AKIA" + "ABCDEFGHIJKLMNOP"


# --------------------------------------------------------------------------- #
# Mode resolution                                                             #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("mode", ["commit", "manual", "off"])
def test_explicit_mode_resolves(mode):
    resolved, source = secret_scan.resolve_secret_scan_mode(
        {"auto_commit": {"secret_scan_mode": mode}})
    assert resolved == mode
    assert source == "explicit"


@pytest.mark.parametrize(("legacy", "expected"), [(True, "commit"), (False, "off")])
def test_legacy_boolean_maps_to_mode(legacy, expected):
    resolved, source = secret_scan.resolve_secret_scan_mode(
        {"auto_commit": {"secret_scan": legacy}})
    assert resolved == expected
    assert source == "legacy"


def test_absent_keys_default_to_manual():
    assert secret_scan.resolve_secret_scan_mode({}) == ("manual", "default")
    assert secret_scan.resolve_secret_scan_mode({"auto_commit": {}}) == ("manual", "default")


def test_explicit_mode_wins_over_legacy_boolean():
    resolved, source = secret_scan.resolve_secret_scan_mode(
        {"auto_commit": {"secret_scan_mode": "off", "secret_scan": True}})
    assert (resolved, source) == ("off", "explicit")


def test_resolved_dict_mode_matches_legacy_boolean():
    assert secret_scan.resolve_resolved_mode({"secret_scan": True}) == "commit"
    assert secret_scan.resolve_resolved_mode({"secret_scan": False}) == "off"
    assert secret_scan.resolve_resolved_mode({"secret_scan_mode": "manual"}) == "manual"
    assert secret_scan.resolve_resolved_mode({}) == "manual"


# --------------------------------------------------------------------------- #
# Validation matrix                                                           #
# --------------------------------------------------------------------------- #

def test_invalid_mode_is_a_violation():
    violations = secret_scan.secret_scan_violations(
        {"auto_commit": {"secret_scan_mode": "sometimes"}}, _REPO_ROOT)
    assert len(violations) == 1
    assert "not one of commit|manual|off" in violations[0]


def test_commit_mode_errors_when_scanner_unreachable(tmp_path):
    violations = secret_scan.secret_scan_violations(
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path)
    assert len(violations) == 1
    assert "cannot reach the secret scanner" in violations[0]


def test_commit_mode_is_clean_with_reachable_scanner():
    assert secret_scan.secret_scan_violations(
        {"auto_commit": {"secret_scan_mode": "commit"}}, _REPO_ROOT) == []


def test_legacy_key_without_explicit_mode_warns():
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan": True}})
    assert any("deprecated" in w and "maps to 'commit'" in w for w in warnings)


def test_both_keys_warn_that_legacy_is_ignored():
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "manual", "secret_scan": True}})
    assert any("ignored" in w and "remove the legacy key" in w for w in warnings)


def test_no_warning_with_explicit_mode_only(tmp_path):
    assert secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "manual"}}, tmp_path) == []


def _init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)


def test_commit_mode_without_hook_warns(tmp_path):
    _init_repo(tmp_path)
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path)
    assert any("no managed pre-commit hook" in w for w in warnings)


def test_commit_mode_with_installed_hook_does_not_warn(tmp_path):
    _init_repo(tmp_path)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path)
    assert not any("pre-commit hook" in w for w in warnings)


# --------------------------------------------------------------------------- #
# Hook installation / removal                                                 #
# --------------------------------------------------------------------------- #

def _git(path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=path, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False,
    )


def test_hook_install_writes_marker_and_is_executable(tmp_path):
    _init_repo(tmp_path)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    target = secret_scan.hook_target(tmp_path)
    assert target is not None and target.exists()
    assert secret_scan.HOOK_MARKER in target.read_text(encoding="utf-8")
    assert target.stat().st_mode & 0o111


def test_second_install_is_unchanged(tmp_path):
    _init_repo(tmp_path)
    secret_scan.install_commit_hook(tmp_path, _REPO_ROOT, "commit", sys.executable)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "unchanged"


@pytest.mark.parametrize("mode", ["manual", "off"])
def test_manual_and_off_remove_a_managed_hook(tmp_path, mode):
    _init_repo(tmp_path)
    secret_scan.install_commit_hook(tmp_path, _REPO_ROOT, "commit", sys.executable)
    target = secret_scan.hook_target(tmp_path)
    assert target is not None and target.exists()
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, mode, sys.executable) == "removed"
    assert not target.exists()


def test_foreign_hook_is_never_overwritten(tmp_path):
    _init_repo(tmp_path)
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("#!/bin/sh\necho foreign\n", encoding="utf-8")
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "foreign-kept"
    assert "foreign" in target.read_text(encoding="utf-8")
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path)
    assert any("foreign pre-commit hook" in w for w in warnings)


# --------------------------------------------------------------------------- #
# Real commit behaviour (synthetic key only)                                  #
# --------------------------------------------------------------------------- #

def test_commit_mode_aborts_on_a_staged_finding(tmp_path):
    _init_repo(tmp_path)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"

    target = tmp_path / "config.py"
    target.write_text(f'AWS_KEY = "{_synthetic_aws_key()}"\n', encoding="utf-8")
    assert _git(tmp_path, "add", "config.py").returncode == 0

    blocked = _git(tmp_path, "commit", "-m", "chore: probe")
    assert blocked.returncode != 0
    assert "AWS access key ID" in blocked.stdout + blocked.stderr
    log = _git(tmp_path, "log", "--oneline")
    assert log.stdout.strip() == "", "no commit may exist after a finding"

    target.write_text("print('clean')\n", encoding="utf-8")
    assert _git(tmp_path, "add", "config.py").returncode == 0
    allowed = _git(tmp_path, "commit", "-m", "chore: clean")
    assert allowed.returncode == 0, allowed.stderr
    assert _git(tmp_path, "log", "--oneline").stdout.strip() != ""


@pytest.mark.parametrize("mode", ["manual", "off"])
def test_manual_and_off_do_not_wire_the_scanner(tmp_path, mode):
    _init_repo(tmp_path)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, mode, sys.executable) == "skipped"
    target = secret_scan.hook_target(tmp_path)
    assert target is not None and not target.exists()

    (tmp_path / "config.py").write_text(
        f'AWS_KEY = "{_synthetic_aws_key()}"\n', encoding="utf-8")
    assert _git(tmp_path, "add", "config.py").returncode == 0
    committed = _git(tmp_path, "commit", "-m", "chore: probe")
    assert committed.returncode == 0, committed.stderr


# --------------------------------------------------------------------------- #
# Rendered prose matches the configured mode                                  #
# --------------------------------------------------------------------------- #

def _block(mode: str, authority: str = "direct") -> str:
    return render_auto_commit_block(
        {"mode": "auto", "triggers": ["task-boundary"], "secret_scan_mode": mode},
        authority,
    )


def test_commit_mode_prose_names_the_hook_not_a_manual_step():
    for authority in ("direct", "delegate", "notify"):
        block = _block("commit", authority)
        assert "pre-commit" in block
        assert "python3 scripts/sync.py --scan-staged" in block
        assert "Before committing, run" not in block


def test_manual_mode_prose_names_the_command_and_no_automatic_gate():
    for authority in ("direct", "delegate", "notify"):
        block = _block("manual", authority)
        assert "python3 scripts/sync.py --scan-staged" in block
        assert "enforced on the commit path" not in block


def test_off_mode_prose_claims_no_scan():
    direct = _block("off", "direct")
    assert "no scan runs" in direct
    assert "enforced" not in direct
    for authority in ("delegate", "notify"):
        assert "secret scan" not in _block("off", authority).lower()


def test_legacy_boolean_renders_commit_prose():
    legacy = render_auto_commit_block(
        {"mode": "auto", "triggers": ["task-boundary"], "secret_scan": True}, "direct")
    assert "pre-commit" in legacy


# --------------------------------------------------------------------------- #
# --validate integration (subprocess)                                         #
# --------------------------------------------------------------------------- #

def _project(tmp_path: Path, block: str) -> Path:
    project = tmp_path / "proj"
    (project / ".meta-config").mkdir(parents=True)
    shutil.copy(_FIX / ".meta-config" / "project.yaml",
                project / ".meta-config" / "project.yaml")
    with open(project / ".meta-config" / "project.yaml", "a", encoding="utf-8") as fh:
        fh.write(block)
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return project


def _sync(project: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"),
         "--config", str(project / ".meta-config" / "project.yaml"), *flags],
        cwd=project, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=300,
    )


def test_validate_reports_invalid_secret_scan_mode(tmp_path):
    project = _project(
        tmp_path,
        "auto_commit:\n  mode: auto\n  triggers: [task-boundary]\n"
        "  secret_scan_mode: sometimes\n",
    )
    assert _sync(project, "--init").returncode == 0
    result = _sync(project, "--validate-config-only")
    out = result.stdout + result.stderr
    assert result.returncode == 1, out
    assert "config-audit.auto_commit" in out
    assert "secret_scan_mode" in out
