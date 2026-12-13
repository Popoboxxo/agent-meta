"""Opt-in Antigravity plugin export (issue #1535).

The documented workspace plugin is a directory under ``.agents/plugins/``
defined by a ``plugin.json`` manifest (https://antigravity.google/docs/plugins,
retrieved 2026-11-30). The exporter is capability-gated
(``antigravity-plugin-export``, default off) and managed like every other
artifact:

* default: no plugin directory is created (byte-identical output);
* opt-in: a managed manifest with only documented keys is written, idempotent;
* rollback: turning the flag off removes the managed files but preserves
  project-owned files in the same directory;
* strict reading: only a real bool ``true`` opts in.

Run: python3 -m pytest tests/test_antigravity_plugin_export.py -v
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.log import SyncLog  # noqa: E402
from lib.plugin_export import (  # noqa: E402
    CAPABILITY_PLUGIN_EXPORT,
    MANAGED_INDEX_NAME,
    MANIFEST_NAME,
    PLUGIN_SCHEMA_URL,
    plugin_name,
    sync_plugin_export,
)

_PC = {"plugin_dir": ".agents/plugins"}
_CONFIG = {
    "project": {"name": "Demo Project"},
    "variables": {"PROJECT_DESCRIPTION": "demo customizations"},
}


def _sync(project_root: Path, caps: dict, config: dict | None = None,
          pc: dict | None = None, log: SyncLog | None = None) -> SyncLog:
    log = log or SyncLog()
    sync_plugin_export(
        project_root, config if config is not None else _CONFIG,
        pc if pc is not None else _PC, caps, log, dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )
    return log


def _plugin_dir(project_root: Path) -> Path:
    return project_root / ".agents" / "plugins" / plugin_name(_CONFIG)


def test_default_writes_nothing(tmp_path):
    """AC-1535-2: without opt-in no plugin directory appears."""
    _sync(tmp_path, caps={})

    assert not (tmp_path / ".agents" / "plugins").exists()


@pytest.mark.parametrize("value", [None, 0, 1, "true", "True", "yes", [], {}])
def test_non_bool_flag_never_enables(tmp_path, value):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: value})

    assert not (tmp_path / ".agents" / "plugins").exists()


def test_opt_in_writes_the_documented_manifest(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    manifest_path = _plugin_dir(tmp_path) / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["$schema"] == PLUGIN_SCHEMA_URL
    assert manifest["name"] == "demo-project"
    assert manifest["displayName"] == "Demo Project"
    assert manifest["description"] == "demo customizations"
    assert manifest["version"] == (
        (_REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    )
    # Only documented manifest keys -- no invented fields.
    assert set(manifest) <= {
        "$schema", "name", "displayName", "version", "description",
        "logo", "suggestedPrompts",
    }
    index = _plugin_dir(tmp_path) / MANAGED_INDEX_NAME
    assert index.read_text(encoding="utf-8").split() == [MANIFEST_NAME]


def test_export_is_idempotent(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    manifest_path = _plugin_dir(tmp_path) / MANIFEST_NAME
    before = manifest_path.read_bytes()

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    assert manifest_path.read_bytes() == before
    assert log.actions == []


def test_rollback_removes_managed_files_and_keeps_project_owned(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    owned = plugin_dir / "my-extra-notes.md"
    owned.write_text("project-owned\n", encoding="utf-8")

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not (plugin_dir / MANIFEST_NAME).exists()
    assert not (plugin_dir / MANAGED_INDEX_NAME).exists()
    assert owned.read_text(encoding="utf-8") == "project-owned\n"


def test_rollback_removes_an_otherwise_empty_directory(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not _plugin_dir(tmp_path).exists()


def test_rollback_never_deletes_outside_the_plugin_dir(tmp_path):
    """Index entries are data: a traversal or absolute path must not delete."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    relative_victim = tmp_path / "relative-victim.txt"
    relative_victim.write_text("keep\n", encoding="utf-8")
    absolute_victim = tmp_path / "absolute-victim.txt"
    absolute_victim.write_text("keep\n", encoding="utf-8")
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"../../../relative-victim.txt\n{absolute_victim}\n", encoding="utf-8",
    )

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert relative_victim.read_text(encoding="utf-8") == "keep\n"
    assert absolute_victim.read_text(encoding="utf-8") == "keep\n"
    assert len(log.warnings) == 2
    assert all("escapes" in warning for warning in log.warnings)


def test_rollback_skips_non_file_index_entries(tmp_path):
    """A directory named by the index is skipped instead of crashing unlink()."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    nested = plugin_dir / "nested-dir"
    nested.mkdir()
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"{MANIFEST_NAME}\nnested-dir\n", encoding="utf-8",
    )

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert nested.is_dir()
    assert not (plugin_dir / MANIFEST_NAME).exists()


def test_project_owned_manifest_is_never_overwritten(tmp_path):
    """A plugin.json without a managed index is hand-authored -- left alone."""
    plugin_dir = _plugin_dir(tmp_path)
    plugin_dir.mkdir(parents=True)
    manifest_path = plugin_dir / MANIFEST_NAME
    manifest_path.write_text('{"name": "hand-made"}\n', encoding="utf-8")

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    assert manifest_path.read_text(encoding="utf-8") == '{"name": "hand-made"}\n'
    assert not (plugin_dir / MANAGED_INDEX_NAME).exists()
    assert len(log.warnings) == 1
    assert "not managed" in log.warnings[0]


def test_unsafe_plugin_dir_is_refused(tmp_path):
    """A plugin_dir escaping the project root writes nothing (safe_path)."""
    project_root = tmp_path / "project"
    project_root.mkdir()

    log = _sync(project_root, caps={CAPABILITY_PLUGIN_EXPORT: True},
                pc={"plugin_dir": "../escape"})

    assert not (tmp_path / "escape").exists()
    assert len(log.warnings) == 1
    assert "unsafe plugin_dir" in log.warnings[0]


def test_rollback_is_idempotent(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert log.actions == []


def test_no_plugin_dir_is_a_no_op(tmp_path):
    """A surface without the documented plugin directory writes nothing."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc={})

    assert not (tmp_path / ".agents" / "plugins").exists()
