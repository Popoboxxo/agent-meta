"""#1388: a missing/uninitialised framework checkout fails fast with exit 3.

Pins the pre-render guard: ``framework_checkout_problem`` classifies the root
(missing dir, empty dir, ``.git`` file, ``.git`` dir) and ``main()`` aborts with
exit code 3 and exactly one actionable stderr line *before* ``_build_context``.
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
_FIX_HINT = "git submodule update --init .agent-meta"


class _StopAfterBuildContext(Exception):
    """Sentinel: proves main() reached _build_context, then aborts the test."""


def _empty_root(tmp_path: Path) -> Path:
    root = tmp_path / ".agent-meta"
    root.mkdir()
    return root


def test_empty_checkout_dir_is_not_a_git_checkout(tmp_path: Path) -> None:
    root = _empty_root(tmp_path)
    before = sorted(p.name for p in root.iterdir())

    problem = framework_checkout_problem(root)

    assert problem == "framework root '.agent-meta' is not a git checkout"
    assert str(tmp_path) not in problem  # never an absolute path
    assert "\n" not in problem  # single line
    # A pure probe: the guard must not create anything in the broken checkout.
    assert sorted(p.name for p in root.iterdir()) == before == []


def test_git_file_marks_a_submodule_checkout(tmp_path: Path) -> None:
    root = _empty_root(tmp_path)
    (root / ".git").write_text(_SUBMODULE_GITDIR, encoding="utf-8")

    assert framework_checkout_problem(root) is None


def test_git_directory_marks_a_plain_clone(tmp_path: Path) -> None:
    root = _empty_root(tmp_path)
    (root / ".git").mkdir()

    assert framework_checkout_problem(root) is None


def test_missing_root_is_reported_without_exception(tmp_path: Path) -> None:
    root = tmp_path / ".agent-meta"

    problem = framework_checkout_problem(root)

    assert problem == "framework root '.agent-meta' does not exist"
    assert str(tmp_path) not in problem


def _patch_cli(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    monkeypatch.setattr(sync, "find_agent_meta_root", lambda _script: root)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--dry-run"])


def test_main_exits_3_before_building_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _empty_root(tmp_path)
    _patch_cli(monkeypatch, root)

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
    root = tmp_path / ".agent-meta"
    _patch_cli(monkeypatch, root)

    with pytest.raises(SystemExit) as excinfo:
        sync.main()

    assert excinfo.value.code == sync.EXIT_FRAMEWORK_CHECKOUT_MISSING
    err = capsys.readouterr().err.strip()
    assert err == f"error: framework root '.agent-meta' does not exist. Run: {_FIX_HINT}"


def test_valid_checkout_continues_into_build_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: a usable checkout is not blocked by the guard."""
    root = _empty_root(tmp_path)
    (root / ".git").write_text(_SUBMODULE_GITDIR, encoding="utf-8")
    _patch_cli(monkeypatch, root)
    calls: list[Path] = []

    def _sentinel(_args, agent_meta_root, _log):
        calls.append(agent_meta_root)
        raise _StopAfterBuildContext

    monkeypatch.setattr(sync, "_build_context", _sentinel)

    with pytest.raises(_StopAfterBuildContext):
        sync.main()

    assert calls == [root]
