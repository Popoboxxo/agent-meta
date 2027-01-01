# tests/test_routing_source.py
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_source as rs  # noqa: E402
from lib.io import SyncError  # noqa: E402


def _root(tmp_path, manifest, roles=None):
    (tmp_path / "config" / "routing").mkdir(parents=True)
    (tmp_path / "config" / "role-defaults.yaml").write_text(
        yaml.safe_dump({"roles": roles or {"a": {"routing": {"addressability": "keyword"}}}}),
        encoding="utf-8")
    if manifest is not None:
        (tmp_path / rs.MANIFEST_FILE).write_text(manifest, encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("text,code", [
    ("roles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: 2\nroles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: true\nroles: {}\nintents: {}\n", "routing.unsupported-schema"),
    ("schema: 1\nroles: []\nintents: {}\n", "routing.invalid-entry"),
    ("schema: 1\nroles: {}\nintents: {fix: 3}\n", "routing.invalid-entry"),
    ("schema: [\n", "routing.missing-entry"),
])
def test_unusable_manifest_is_an_error(tmp_path, text, code):
    with pytest.raises(SyncError, match=code):
        rs.load_routing_manifest(_root(tmp_path, text))


def test_manifest_fields_land_in_the_routing_block(tmp_path):
    root = _root(tmp_path, "schema: 1\nintents: {fix: Bugfix}\n"
                           "roles:\n  a: {triggers: [X1], priority: 60}\n")
    assert rs.load_routed_roles(root)["a"]["routing"] == {
        "addressability": "keyword", "triggers": ["X1"], "priority": 60}


def test_result_is_a_copy(tmp_path):
    root = _root(tmp_path, "schema: 1\nintents: {}\nroles:\n  a: {triggers: [X1]}\n")
    rs.load_routed_roles(root)["a"]["routing"]["triggers"].append("X2")
    assert rs.load_routed_roles(root)["a"]["routing"]["triggers"] == ["X1"]


def test_no_reader_of_the_old_form():
    """AC-13: only the legacy form of project roles may still be read."""
    allowed = {"project_roles.py", "delegation_table.py", "routing_source.py"}
    hits = {path.name for path in (_ROOT / "scripts").rglob("*.py")
            if "routing_patterns" in path.read_text(encoding="utf-8")}
    assert hits <= allowed
