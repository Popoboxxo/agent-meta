"""Tests for scripts/check_plan_scope.py (plan-scope lock, issue #1568)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_plan_scope.py"
_spec = importlib.util.spec_from_file_location("check_plan_scope", _SCRIPT)
cps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cps)

_GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(_GIT + ["-C", str(repo)] + list(args), check=True, capture_output=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "scripts" / "lib").mkdir(parents=True)
    (r / "docs").mkdir()
    (r / "scripts" / "lib" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (r / "docs" / "a.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "init")
    _git(r, "checkout", "-q", "-b", "feature")
    return r


def _run(tmp_path: Path, repo: Path, plan_text: str, extra=(), capsys=None) -> int:
    plan = tmp_path / "plan.md"
    plan.write_text(plan_text, encoding="utf-8")
    return cps.main(["--plan", str(plan), "--repo", str(repo),
                    "--base", "main", *extra])


def test_declared_paths_parses_plan_declarations():
    text = "\n".join([
        "## Task 1",
        "- **Files:**",
        "  - Create: `scripts/new.py`",
        "  - Modify: `scripts/lib/mod.py:12-20`",
        "  - Test: tests/test_new.py",
        "  - `docs/guide.md` (prose, not a declaration line)",
        "Files: `.tmp/ignored.py`, `scripts/again.py`",
    ])
    assert cps.declared_paths(text) == [
        "scripts/again.py", "scripts/lib/mod.py", "scripts/new.py",
        "tests/test_new.py",
    ]


def test_declared_paths_keeps_bare_path_next_to_backtick_token():
    assert "scripts/foo.py" in cps.declared_paths(
        "Files: `see notes` scripts/foo.py")


def test_entry_matches_exact_directory_and_glob():
    assert cps.entry_matches("scripts/new.py", "scripts/new.py")
    assert cps.entry_matches("scripts/lib/", "scripts/lib/rules.py")
    assert cps.entry_matches("scripts/lib", "scripts/lib/rules.py")
    assert cps.entry_matches("tests/*.py", "tests/test_x.py")
    assert not cps.entry_matches("scripts/lib", "scripts/libx/rules.py")
    assert not cps.entry_matches("scripts/new.py", "scripts/other.py")


def test_declared_only_change_is_in_scope(tmp_path, repo, capsys):
    (repo / "scripts" / "lib" / "mod.py").write_text("x = 2\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "change mod")
    rc = _run(tmp_path, repo, "Files:\n- Modify: `scripts/lib/mod.py`\n")
    assert rc == 0
    assert "0 undeclared" in capsys.readouterr().out


def test_undeclared_change_is_scope_creep(tmp_path, repo, capsys):
    (repo / "scripts" / "lib" / "mod.py").write_text("x = 2\n", encoding="utf-8")
    (repo / "docs" / "a.md").write_text("sneaky\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "change both")
    rc = _run(tmp_path, repo, "Files:\n- Modify: `scripts/lib/mod.py`\n")
    captured = capsys.readouterr()
    assert rc == 1
    assert "docs/a.md" in captured.err


def test_plan_without_declarations_is_a_usage_error(tmp_path, repo, capsys):
    rc = _run(tmp_path, repo, "## Plan ohne Dateideklaration\n")
    assert rc == 2
    assert "declares no files" in capsys.readouterr().err


def test_working_tree_mode_counts_untracked_files(tmp_path, repo, capsys):
    (repo / "docs" / "new.md").write_text("new\n", encoding="utf-8")
    assert _run(tmp_path, repo, "Files:\n- Create: `docs/new.md`\n",
                extra=["--working-tree"]) == 0
    rc = _run(tmp_path, repo, "Files:\n- Modify: `scripts/lib/mod.py`\n",
              extra=["--working-tree"])
    assert rc == 1
    assert "docs/new.md" in capsys.readouterr().err


def test_working_tree_flag_compares_uncommitted_changes(tmp_path, repo, capsys):
    (repo / "scripts" / "lib" / "mod.py").write_text("x = 3\n", encoding="utf-8")
    rc = _run(tmp_path, repo, "Files:\n- Modify: `scripts/lib/mod.py`\n",
              extra=["--working-tree"])
    assert rc == 0


def test_json_report_shape(tmp_path, repo, capsys):
    (repo / "docs" / "a.md").write_text("changed\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "docs")
    rc = _run(tmp_path, repo, "Files:\n- Modify: `scripts/lib/mod.py`\n",
              extra=["--json"])
    report = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert report["changed"] == ["docs/a.md"]
    assert report["undeclared"] == ["docs/a.md"]
    assert report["untouched"] == ["scripts/lib/mod.py"]


def test_unreadable_base_is_a_usage_error(tmp_path, repo, capsys):
    plan = tmp_path / "plan.md"
    plan.write_text("Files:\n- Modify: `scripts/lib/mod.py`\n", encoding="utf-8")
    rc = cps.main(["--plan", str(plan), "--repo", str(repo), "--base", "nope"])
    assert rc == 2
    assert "check_plan_scope:" in capsys.readouterr().err
