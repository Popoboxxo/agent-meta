"""Regression tests for issue #1593-95: the schema enum writer truncated in place.

``update_roles_enum`` / ``update_providers_enum`` opened the schema with
``open("w")``, which truncates the target before the new JSON is written: a
crash or a full disk mid-write leaves a corrupt (or empty) schema, and every
later sync fails on it. Both now write through ``lib.io.write_atomic``
(same-directory temp file + ``os.replace``).
"""

import json
import os
from pathlib import Path

from scripts.lib.schema import update_roles_enum

REPO_ROOT = Path(__file__).resolve().parents[1]


def _meta_root(tmp_path: Path) -> Path:
    """Minimal agent-meta root with a schema whose roles enum is stale."""
    import shutil

    meta = tmp_path / "meta"
    (meta / "config").mkdir(parents=True)
    shutil.copy(
        REPO_ROOT / "config" / "project-config.schema.json",
        meta / "config" / "project-config.schema.json",
    )
    shutil.copy(
        REPO_ROOT / "config" / "role-defaults.yaml",
        meta / "config" / "role-defaults.yaml",
    )
    schema_path = meta / "config" / "project-config.schema.json"
    data = json.loads(schema_path.read_text(encoding="utf-8"))
    data["properties"]["roles"]["items"]["enum"] = ["stale-role"]
    schema_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return meta


def test_failed_replace_leaves_the_original_schema_intact(tmp_path, monkeypatch):
    meta = _meta_root(tmp_path)
    schema_path = meta / "config" / "project-config.schema.json"
    original = schema_path.read_text(encoding="utf-8")

    def _fail_replace(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", _fail_replace)

    assert update_roles_enum(meta) == 0
    # Byte-exact survival: the truncating write would have left "" or a
    # half-written document here.
    assert schema_path.read_text(encoding="utf-8") == original
    # The temp file is cleaned up, never left as a stray sibling.
    leftovers = [p.name for p in schema_path.parent.iterdir() if p.name.startswith(".")]
    assert leftovers == []


def test_successful_write_replaces_the_enum(tmp_path):
    meta = _meta_root(tmp_path)
    schema_path = meta / "config" / "project-config.schema.json"

    count = update_roles_enum(meta)

    text = schema_path.read_text(encoding="utf-8")
    enum = json.loads(text)["properties"]["roles"]["items"]["enum"]
    assert count == len(enum) > 1
    assert "stale-role" not in enum
    assert text.endswith("\n")
