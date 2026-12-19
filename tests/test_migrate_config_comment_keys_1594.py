"""Regression tests for issue #1594-T4: duplicated comment-key cleanup.

``migrate-config.py`` dropped ``_``-prefixed comment keys twice: once in
``_to_yaml_value`` (per mapping, at every nesting level) and once more in the
top-level pre-pass of ``migrate_json_to_yaml``. Two implementations of one rule
drift apart. Both now go through ``_strip_comment_keys``, and the cleanup is
idempotent: migrating an already-clean document changes nothing.
"""

import importlib.util
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_migrate_module():
    path = _REPO_ROOT / "scripts" / "migrate-config.py"
    spec = importlib.util.spec_from_file_location("migrate_config_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


migrate = _load_migrate_module()


def test_comment_keys_are_dropped_at_every_nesting_level():
    raw = {
        "_comment": "top",
        "project": {"_comment": "nested", "name": "demo"},
        "roles": [{"_comment": "in list", "name": "developer"}],
    }
    cleaned = migrate._to_yaml_value(raw)
    assert cleaned == {
        "project": {"name": "demo"},
        "roles": [{"name": "developer"}],
    }


def test_cleanup_is_idempotent():
    raw = {"_comment": "x", "a": {"_comment": "y", "b": 1}}
    once = migrate._to_yaml_value(raw)
    twice = migrate._to_yaml_value(once)
    assert once == twice


def test_strip_comment_keys_is_idempotent():
    stripped = migrate._strip_comment_keys({"_a": 1, "b": 2})
    assert stripped == {"b": 2}
    assert migrate._strip_comment_keys(stripped) == stripped


def test_multiline_strings_survive_the_conversion():
    value = migrate._to_yaml_value({"block": "line1\nline2"})
    assert value["block"] == "line1\nline2"
    assert isinstance(value["block"], migrate._BlockStr)


def test_migration_run_is_idempotent_on_disk(tmp_path, monkeypatch):
    src = tmp_path / "agent-meta.config.json"
    src.write_text(
        json.dumps({"_comment": "hi", "project": {"name": "demo"}}), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    migrate.migrate_json_to_yaml(src, dry_run=False, keep_json=True)
    dest = tmp_path / "agent-meta.config.yaml"
    first = dest.read_text(encoding="utf-8")

    # Second run aborts instead of rewriting (documented overwrite guard).
    try:
        migrate.migrate_json_to_yaml(src, dry_run=False, keep_json=True)
    except SystemExit as exc:
        assert exc.code == 1
    else:  # pragma: no cover - the guard must trigger
        raise AssertionError("second migration must abort")
    assert dest.read_text(encoding="utf-8") == first
    assert "_comment" not in first


def test_non_dict_root_document_is_migrated(tmp_path, monkeypatch):
    """A JSON array root used to raise AttributeError in the pre-pass."""
    src = tmp_path / "agent-meta.config.json"
    src.write_text(json.dumps([{"_comment": "x", "a": 1}]), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    migrate.migrate_json_to_yaml(src, dry_run=False, keep_json=True)
    written = (tmp_path / "agent-meta.config.yaml").read_text(encoding="utf-8")
    assert "a: 1" in written
    assert "_comment" not in written
