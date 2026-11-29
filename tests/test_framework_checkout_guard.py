"""#1388/#1397: the framework-checkout guard only fires when a checkout is expected.

Pins the pre-render guard: ``framework_checkout_problem`` classifies the root
(missing dir, empty dir, ``.git`` file, ``.git`` dir) **only for an expected
checkout** — self-hosting or a project whose ``.gitmodules`` declares the root
as its submodule. Scratch/temp copies of the framework carry no ``.git`` and
must not be blocked. ``main()`` aborts with exit code 3 and exactly one
actionable stderr line *before* ``_build_context``.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import sync  # noqa: E402
from lib.config import framework_checkout_problem  # noqa: E402

_SUBMODULE_GITDIR = "gitdir: ../.git/modules/.agent-meta\n"
_GITMODULES = (
    '[submodule ".agent-meta"]\n'
    "\tpath = .agent-meta\n"
    "\turl = https://github.com/acme/agent-meta.git\n"
)
_FIX_HINT = "git submodule update --init .agent-meta"


class _StopAfterBuildContext(Exception):
    """Sentinel: proves main() reached _build_context, then aborts the test."""


def _consumer_project(tmp_path: Path) -> Path:
    """A consumer project that declares ``.agent-meta`` as a submodule."""
    project = tmp_path / "consumer"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "project: {name: consumer, prefix: co}\nroles: [developer]\n", encoding="utf-8")
    (project / ".git").mkdir()
    (project / ".gitmodules").write_text(_GITMODULES, encoding="utf-8")
    return project


def test_empty_checkout_dir_is_not_a_git_checkout(tmp_path: Path) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    root.mkdir()
    before = sorted(p.name for p in root.iterdir())

    problem = framework_checkout_problem(root, project)

    assert problem == "framework root '.agent-meta' is not a git checkout"
    assert str(tmp_path) not in problem  # never an absolute path
    assert "\n" not in problem  # single line
    # A pure probe: the guard must not create anything in the broken checkout.
    assert sorted(p.name for p in root.iterdir()) == before == []


def test_git_file_marks_a_submodule_checkout(tmp_path: Path) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    root.mkdir()
    (root / ".git").write_text(_SUBMODULE_GITDIR, encoding="utf-8")

    assert framework_checkout_problem(root, project) is None


def test_git_directory_marks_a_plain_clone(tmp_path: Path) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    root.mkdir()
    (root / ".git").mkdir()

    assert framework_checkout_problem(root, project) is None


def test_missing_root_is_reported_without_exception(tmp_path: Path) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"

    problem = framework_checkout_problem(root, project)

    assert problem == "framework root '.agent-meta' does not exist"
    assert str(tmp_path) not in problem


def test_scratch_copy_without_git_is_not_blocked(tmp_path: Path) -> None:
    """#1397: a copied framework in a temp tree has no .git and is not a consumer."""
    project = _consumer_project(tmp_path)
    scratch = tmp_path / "meta-copy"
    (scratch / "scripts").mkdir(parents=True)  # no .git at all

    assert framework_checkout_problem(scratch, project) is None
    assert framework_checkout_problem(scratch, tmp_path) is None


def test_self_hosting_root_is_not_checked(tmp_path: Path) -> None:
    """Self-hosting: project root == framework root, so no checkout is expected."""
    root = tmp_path / "self-hosting"
    root.mkdir()

    assert framework_checkout_problem(root, root) is None
    # Even a missing root is fine when nothing expects it.
    assert framework_checkout_problem(tmp_path / "gone", tmp_path) is None


def test_undeclared_personal_agent_meta_name_is_not_blocked(tmp_path: Path) -> None:
    """A ``.agent-meta`` sibling without superproject ``.git`` is not an expected root."""
    root = tmp_path / ".agent-meta"
    root.mkdir()

    assert framework_checkout_problem(root, tmp_path / "elsewhere") is None


def _patch_cli(monkeypatch: pytest.MonkeyPatch, root: Path, project: Path) -> None:
    monkeypatch.setattr(sync, "find_agent_meta_root", lambda _script: root)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--dry-run"])
    monkeypatch.chdir(project)


def test_main_exits_3_before_building_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    root.mkdir()
    _patch_cli(monkeypatch, root, project)

    def _must_not_run(*_args, **_kwargs):
        raise AssertionError("_build_context ran before the checkout guard")

    monkeypatch.setattr(sync, "_build_context", _must_not_run)

    with pytest.raises(SystemExit) as excinfo:
        sync.main()

    assert excinfo.value.code == sync.EXIT_FRAMEWORK_CHECKOUT_MISSING == 3
    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.strip().splitlines()
    assert len(lines) == 1, f"expected exactly one stderr line, got {lines!r}"
    assert lines[0].startswith("error: framework root '.agent-meta' is not a git checkout")
    assert _FIX_HINT in lines[0]
    assert str(tmp_path) not in captured.err
    assert "Traceback" not in captured.err
    # "no partial render": the guard aborted before any write target existed.
    assert list(root.iterdir()) == []


def test_main_reports_a_missing_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    _patch_cli(monkeypatch, root, project)

    with pytest.raises(SystemExit) as excinfo:
        sync.main()

    assert excinfo.value.code == sync.EXIT_FRAMEWORK_CHECKOUT_MISSING
    err = capsys.readouterr().err.strip()
    assert err == f"error: framework root '.agent-meta' does not exist. Run: {_FIX_HINT}"


def test_main_passes_an_unexpected_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#1397: a scratch copy without .git is not blocked by the guard."""
    project = _consumer_project(tmp_path)
    (project / ".gitmodules").unlink()
    root = tmp_path / "meta-copy"
    root.mkdir()
    _patch_cli(monkeypatch, root, project)
    calls: list[Path] = []

    def _sentinel(_args, agent_meta_root, _log):
        calls.append(agent_meta_root)
        raise _StopAfterBuildContext

    monkeypatch.setattr(sync, "_build_context", _sentinel)

    with pytest.raises(_StopAfterBuildContext):
        sync.main()

    assert calls == [root]


def test_valid_checkout_continues_into_build_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: a usable checkout is not blocked by the guard."""
    project = _consumer_project(tmp_path)
    root = project / ".agent-meta"
    root.mkdir()
    (root / ".git").write_text(_SUBMODULE_GITDIR, encoding="utf-8")
    _patch_cli(monkeypatch, root, project)
    calls: list[Path] = []

    def _sentinel(_args, agent_meta_root, _log):
        calls.append(agent_meta_root)
        raise _StopAfterBuildContext

    monkeypatch.setattr(sync, "_build_context", _sentinel)

    with pytest.raises(_StopAfterBuildContext):
        sync.main()

    assert calls == [root]
