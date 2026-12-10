"""IC-3 (part 1): store paths and scope identifiers.

Pins AC-1357.17 on the library side: a scope id can never escape ``runs/``,
``progress_root`` bypasses path resolution, and the progress directory honours
the project's ``progress.dir`` block. There is no default bucket: an empty
scope stays ``None``.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lib.progress as progress  # noqa: E402
from lib.progress import (  # noqa: E402
    resolve_scope_id,
    safe_scope_id,
    scope_file,
)


def test_safe_scope_id_blocks_traversal(tmp_path):
    for raw in ("../../etc/passwd", "..", "a/b", "a\\b"):
        scope = safe_scope_id(raw)
        assert "/" not in scope
        assert "\\" not in scope
        assert ".." not in scope
        target = scope_file(tmp_path, raw, progress_root=tmp_path)
        assert target.parent == tmp_path / "runs"
        assert target.suffix == ".json"


def test_safe_scope_id_empty_and_length():
    assert safe_scope_id("") == "unnamed"
    assert safe_scope_id("a" * 100) == "a" * 64


def test_resolve_scope_id_precedence():
    assert resolve_scope_id(session_id="s1", plan_id="p1") == "s1"
    assert resolve_scope_id(session_id="", plan_id="p1") == "p1"
    assert resolve_scope_id(session_id=None, plan_id=None) is None
    assert resolve_scope_id(session_id="", plan_id="") is None


def test_scope_file_uses_runs_and_progress_root_bypass(tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("progress_dir must not be called with progress_root")

    monkeypatch.setattr(progress, "progress_dir", _boom)
    target = scope_file(tmp_path, "../escape", progress_root=tmp_path)
    assert target == tmp_path / "runs" / "escape.json"


def test_progress_dir_reads_project_progress_block(tmp_path):
    config = {"progress": {"dir": "state/progress"}}
    assert progress.progress_dir(tmp_path, config) == tmp_path / "state" / "progress"
    assert progress.progress_dir(tmp_path, {}) == tmp_path / ".meta-viz" / "progress"
