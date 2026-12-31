"""Issue #1482: configurable secret-scan modes (`commit` | `manual` | `off`).

Covers mode resolution (including the legacy `secret_scan` boolean), the
managed Git pre-commit hook that actually wires the scanner into the commit
path, the `--validate` error/warning matrix and the rendered agent prose.

All secret-looking content is synthetic and assembled at runtime so this test
file never carries a literal credential pattern (which would trip the very
hook it exercises).
"""
from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_FIX = Path(__file__).resolve().parent / "fixtures" / "active-set" / "p10"

sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import secret_scan  # noqa: E402
from lib.auto_commit import render_auto_commit_block  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.sync_pipeline import _sync_stage_secret_scan_hook  # noqa: E402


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
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path,
        agent_meta_root=tmp_path)  # self-host layout: project == framework root
    assert any("no managed pre-commit hook" in w for w in warnings)
    # #1692: the warning names the concrete fix (install command or manual hook).
    text = "\n".join(warnings)
    assert "fix: run `python3 scripts/sync.py`" in text
    assert "python3 scripts/sync.py --scan-staged" in text


def test_commit_mode_without_hook_names_consumer_paths(tmp_path):
    """A consumer project gets its checkout-relative commands, not the framework roots."""
    project = tmp_path / "project"
    project.mkdir()
    _init_repo(project)
    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "commit"}}, project,
        agent_meta_root=project / ".agent-meta")
    text = "\n".join(warnings)
    assert "fix: run `python3 .agent-meta/scripts/sync.py`" in text
    assert "python3 .agent-meta/scripts/sync.py --scan-staged" in text
    assert "`python3 scripts/sync.py`" not in text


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


def test_unreadable_hook_is_not_called_foreign_and_is_kept(tmp_path):
    _init_repo(tmp_path)
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.mkdir(parents=True, exist_ok=True)  # read_text raises OSError

    assert secret_scan.hook_state(tmp_path) == "unreadable"
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "foreign-kept"
    assert target.is_dir()

    warnings = secret_scan.secret_scan_warnings(
        {"auto_commit": {"secret_scan_mode": "commit"}}, tmp_path)
    assert any("pre-commit hook cannot be read" in w for w in warnings)
    assert not any("foreign pre-commit hook" in w for w in warnings)


def test_symlink_hook_is_not_written_through(tmp_path):
    _init_repo(tmp_path)
    external = tmp_path / "external-pre-commit"
    external.write_text(
        f"#!/bin/sh\n{secret_scan.HOOK_MARKER}\n# external\n", encoding="utf-8")
    before = external.read_bytes()
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(external)

    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "skipped-symlink"

    assert external.read_bytes() == before
    assert target.is_symlink()
    assert target.resolve() == external.resolve()


def test_hook_state_treats_symlink_as_foreign_even_with_marker(tmp_path):
    _init_repo(tmp_path)
    external = tmp_path / "external-pre-commit"
    external.write_text(
        f"#!/bin/sh\n{secret_scan.HOOK_MARKER}\n", encoding="utf-8")
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(external)

    assert secret_scan.hook_state(tmp_path) == "foreign"


def test_hook_state_marker_fragment_in_foreign_hook_is_foreign(tmp_path):
    _init_repo(tmp_path)
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '#!/bin/sh\n'
        f'echo "{secret_scan.HOOK_MARKER}"\n'
        f"{secret_scan.HOOK_MARKER}-not-managed\n",
        encoding="utf-8",
    )
    assert secret_scan.hook_state(tmp_path) == "foreign"


@pytest.mark.parametrize("mode", ["manual", "off"])
def test_manual_and_off_do_not_write_through_symlink(tmp_path, mode):
    _init_repo(tmp_path)
    external = tmp_path / "external-pre-commit"
    external.write_text(
        f"#!/bin/sh\n{secret_scan.HOOK_MARKER}\n# external\n", encoding="utf-8")
    before = external.read_bytes()
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(external)

    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, mode, sys.executable) == "skipped-symlink"
    assert external.read_bytes() == before
    assert target.is_symlink()


# --------------------------------------------------------------------------- #
# Only the repository root owns the hook (#1741)                              #
# --------------------------------------------------------------------------- #

_COMMIT_CONFIG = {"auto_commit": {"mode": "auto", "secret_scan_mode": "commit"}}


def _parent_with_hook_and_subproject(tmp_path: Path) -> tuple[Path, Path]:
    _init_repo(tmp_path)
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    sub = tmp_path / "sub"
    sub.mkdir()
    return secret_scan.hook_target(tmp_path), sub


@pytest.mark.parametrize("mode", ["commit", "manual", "off"])
def test_nested_project_never_touches_the_parent_hook(tmp_path, mode):
    hook, sub = _parent_with_hook_and_subproject(tmp_path)
    before = hook.read_bytes()
    assert secret_scan.repo_scope(sub) == "nested"
    assert secret_scan.install_commit_hook(
        sub, _REPO_ROOT, mode, sys.executable) == "skipped"
    assert hook.read_bytes() == before


def test_inherited_git_dir_does_not_change_the_scope(tmp_path, monkeypatch):
    _, sub = _parent_with_hook_and_subproject(tmp_path)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(sub))
    assert secret_scan.repo_scope(sub) == "nested"


@pytest.mark.parametrize("mode", ["commit", "manual", "off"])
def test_external_hooks_path_is_left_alone(tmp_path, mode):
    repo, shared = tmp_path / "repo", tmp_path / "shared"
    repo.mkdir()
    shared.mkdir()
    _init_repo(repo)
    (shared / "pre-commit").write_text(
        f"#!/bin/sh\n{secret_scan.HOOK_MARKER}\n", encoding="utf-8")
    before = (shared / "pre-commit").read_bytes()
    assert _git(repo, "config", "core.hooksPath", str(shared)).returncode == 0
    assert secret_scan.repo_scope(repo) == "shared-hooks"
    assert secret_scan.install_commit_hook(
        repo, _REPO_ROOT, mode, sys.executable) == "skipped"
    assert [p.name for p in shared.iterdir()] == ["pre-commit"]
    assert (shared / "pre-commit").read_bytes() == before


def test_hooks_path_inside_the_repo_is_managed(tmp_path):
    _init_repo(tmp_path)
    assert _git(tmp_path, "config", "core.hooksPath", ".husky").returncode == 0
    assert secret_scan.repo_scope(tmp_path) == "root"
    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    assert (tmp_path / ".husky" / "pre-commit").is_file()


@pytest.mark.parametrize("mode,expected", [("commit", 1), ("manual", 0)])
def test_nested_project_sync_stage_warns_once(tmp_path, mode, expected):
    _, sub = _parent_with_hook_and_subproject(tmp_path)
    config = {"auto_commit": {"secret_scan_mode": mode}}
    log = SyncLog()
    _sync_stage_secret_scan_hook(_REPO_ROOT, sub, config, SimpleNamespace(), log)
    assert len([w for w in log.warnings if "secret-scan" in w]) == expected


def test_nested_project_validate_warns_once(tmp_path):
    _, sub = _parent_with_hook_and_subproject(tmp_path)
    warnings = secret_scan.secret_scan_warnings(_COMMIT_CONFIG, sub)
    assert len(warnings) == 1
    assert "not the root" in warnings[0]


def test_nested_project_prose_names_the_manual_scan(tmp_path):
    _, sub = _parent_with_hook_and_subproject(tmp_path)
    variables, _ = build_variables(dict(_COMMIT_CONFIG), _REPO_ROOT, sub)
    block = variables["AUTO_COMMIT_BLOCK"]
    assert "python3 .agent-meta/scripts/sync.py --scan-staged" in block
    assert "hook runs" not in block


def test_scan_command_framework_vs_consumer(tmp_path):
    root = tmp_path / "proj"
    assert secret_scan.scan_command(root, root) == "python3 scripts/sync.py --scan-staged"
    assert secret_scan.scan_command(root / ".agent-meta", root) == "python3 .agent-meta/scripts/sync.py --scan-staged"
    # external/unknown layout falls back to stable consumer default
    assert secret_scan.scan_command(tmp_path / "elsewhere" / "agent-meta", root) == "python3 .agent-meta/scripts/sync.py --scan-staged"


# --------------------------------------------------------------------------- #
# Hook candidate ordering (issue #1482 follow-up)                             #
#                                                                             #
# Linked worktrees share ``.git/hooks``, so an absolute path embedded in the  #
# generated hook makes every checkout run one worktree's ``scripts/sync.py``. #
# The checkout-relative candidates must come first and an absolute path       #
# inside the repo root must not be emitted at all.                            #
# --------------------------------------------------------------------------- #

def _hook_candidates(body: str) -> list[str]:
    marker = "for SYNC in "
    for line in body.splitlines():
        if line.startswith(marker):
            inner = line[len(marker):].split("; do", 1)[0]
            return shlex.split(inner)
    raise AssertionError("generated hook has no SYNC candidate list")


def test_hook_relative_candidates_come_first():
    body = secret_scan._hook_body(_REPO_ROOT, sys.executable, _REPO_ROOT)
    candidates = _hook_candidates(body)
    assert candidates[:3] == [
        "$ROOT/scripts/sync.py",
        "$ROOT/.agent-meta/scripts/sync.py",
        "$ROOT/external/agent-meta/scripts/sync.py",
    ]
    assert candidates == candidates[:3], "no absolute path when inside the repo"
    assert str(_REPO_ROOT) not in body


def test_absolute_path_inside_repo_root_is_not_emitted(tmp_path):
    root = tmp_path / "proj"
    (root / ".agent-meta" / "scripts").mkdir(parents=True)
    body = secret_scan._hook_body(root / ".agent-meta", sys.executable, root)
    assert str(root) not in body
    assert all(not candidate.startswith("/") for candidate in _hook_candidates(body))


def test_external_absolute_path_is_emitted_last(tmp_path):
    root = tmp_path / "proj"
    external = tmp_path / "framework"
    (root / "scripts").mkdir(parents=True)
    (root / ".agent-meta" / "scripts").mkdir(parents=True)
    (root / "external" / "agent-meta" / "scripts").mkdir(parents=True)
    (external / "scripts").mkdir(parents=True)

    body = secret_scan._hook_body(external, sys.executable, root)
    candidates = _hook_candidates(body)
    assert candidates == [
        "$ROOT/scripts/sync.py",
        "$ROOT/.agent-meta/scripts/sync.py",
        "$ROOT/external/agent-meta/scripts/sync.py",
        str(external / "scripts" / "sync.py"),
    ]
    relative_indexes = [body.index(f'"$ROOT/scripts/sync.py"')]
    assert body.index(f"'{external / 'scripts' / 'sync.py'}'") > max(relative_indexes)


def test_hook_installed_from_a_linked_worktree_has_no_absolute_path(tmp_path):
    _init_repo(tmp_path)
    (tmp_path / "a.txt").write_text("x\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _git(tmp_path, "commit", "-m", "init").returncode == 0

    worktree = tmp_path / "wt"
    added = _git(tmp_path, "worktree", "add", str(worktree), "-b", "wt-branch")
    assert added.returncode == 0, added.stderr

    assert secret_scan.install_commit_hook(
        worktree, worktree, "commit", sys.executable) == "installed"
    target = secret_scan.hook_target(worktree)
    assert target is not None
    assert target == secret_scan.hook_target(tmp_path), "worktrees share the hook"
    body = target.read_text(encoding="utf-8")
    assert '"$ROOT/scripts/sync.py"' in body
    assert str(worktree) not in body


@pytest.mark.parametrize("mode", ["manual", "off"])
def test_linked_worktree_does_not_remove_shared_ours_hook(tmp_path, mode):
    _init_repo(tmp_path)
    (tmp_path / "a.txt").write_text("x\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _git(tmp_path, "commit", "-m", "init").returncode == 0

    worktree = tmp_path / "wt"
    added = _git(tmp_path, "worktree", "add", str(worktree), "-b", "wt-branch")
    assert added.returncode == 0, added.stderr

    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    target = secret_scan.hook_target(tmp_path)
    assert target is not None
    before = target.read_bytes()

    assert secret_scan.install_commit_hook(
        worktree, _REPO_ROOT, mode, sys.executable) == "skipped-shared-worktree"
    assert target.exists()
    assert target.read_bytes() == before


@pytest.mark.parametrize("mode", ["manual", "off"])
def test_linked_worktree_sync_stage_warns_and_keeps_shared_hook(tmp_path, mode):
    _init_repo(tmp_path)
    (tmp_path / "a.txt").write_text("x\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    assert _git(tmp_path, "commit", "-m", "init").returncode == 0
    worktree = tmp_path / "wt"
    assert _git(tmp_path, "worktree", "add", str(worktree), "-b", "wt-branch").returncode == 0

    assert secret_scan.install_commit_hook(
        tmp_path, _REPO_ROOT, "commit", sys.executable) == "installed"
    target = secret_scan.hook_target(tmp_path)
    before = target.read_bytes()

    config = {"auto_commit": {"secret_scan_mode": mode}}
    log = SyncLog()
    _sync_stage_secret_scan_hook(_REPO_ROOT, worktree, config, SimpleNamespace(), log)

    assert target.read_bytes() == before
    warnings = [w for w in log.warnings if "secret-scan" in w]
    assert len(warnings) == 1
    assert "linked worktree" in warnings[0]
    assert "main checkout" in warnings[0]
    assert str(target) in warnings[0]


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
