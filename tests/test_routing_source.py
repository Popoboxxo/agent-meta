# tests/test_routing_source.py
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib import routing_source as rs  # noqa: E402
from lib.io import SyncError  # noqa: E402
from lib.role_config import load_roles_config  # noqa: E402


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
    allowed = {"project_roles.py", "delegation_table.py", "routing_source.py",
               "routing_fragments.py"}
    hits = {path.name for path in (_ROOT / "scripts").rglob("*.py")
            if "routing_patterns" in path.read_text(encoding="utf-8")}
    assert hits <= allowed


def test_framework_manifest_is_complete_and_in_the_right_place():
    roles = load_roles_config(_ROOT)["roles"]
    assert rs.manifest_location_findings(roles, rs.load_routing_manifest(_ROOT)) == []


@pytest.mark.parametrize("info,entry,path,code", [
    ({"routing": {"addressability": "keyword", "triggers": ["X1"]}}, {"triggers": ["X1"]},
     "roles.a.routing.triggers", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}, "routing_patterns": {}}, {"triggers": ["X1"]},
     "roles.a.routing_patterns", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}}, {"triggers": ["X1"], "size_class": "L"},
     "roles.a.size_class", "routing.field-not-allowed"),
    ({"routing": {"addressability": "keyword"}}, None, "roles.a", "routing.missing-entry"),
    ({"routing": {}}, {"triggers": ["X1"]}, "roles.a", "routing.missing-entry"),
])
def test_field_in_the_wrong_file_is_an_error(info, entry, path, code):
    found = rs.manifest_location_findings({"a": info}, {"roles": {"a": entry} if entry else {}})
    assert [(p, c) for p, c, _text in found] == [(path, code)]


def test_manifest_entry_without_a_role_is_unknown():
    found = rs.manifest_location_findings({}, {"roles": {"ghost": {"triggers": ["X1"]}}})
    assert [c for _p, c, _t in found] == ["routing.unknown-role"]


def test_non_mapping_role_entry_is_a_finding_not_a_crash():
    found = rs.manifest_location_findings({"a": "junk"}, {"roles": {}})
    assert [(p, c) for p, c, _t in found] == [("roles.a", "routing.invalid-entry")]


def test_non_mapping_manifest_role_entry_is_an_error():
    found = rs.manifest_location_findings(
        {"a": {"routing": {"addressability": "name_only"}}}, {"roles": {"a": "junk"}})
    assert [(p, c) for p, c, _t in found] == [("roles.a", "routing.invalid-entry")]


def test_intents_moved_completely():
    assert not (_ROOT / "config" / "routing" / "intents.yaml").exists()
    assert sorted(rs.load_routing_manifest(_ROOT)["intents"]) == [
        "data", "design", "docs", "estimate", "fix", "git", "implement", "knowledge",
        "meta", "ops", "plan", "review", "security", "spec", "test", "triage"]
