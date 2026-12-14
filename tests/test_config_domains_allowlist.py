"""Tests for the domain allowlist ``config/domains.yaml`` (IC-9, S1-T2, #820).

Covers:
- the shipped file: declared domains and the IC-9 comment contract
  („a declaration without a folder is allowed, a folder without a declaration
  is an ERROR").
- ``load_domains`` error paths: missing file, top level not a mapping,
  ``domains`` not a list of strings, invalid YAML — all ``DiscoveryError``
  (never a silent fallback to „everything allowed").
- fail-closed: an empty list means *no* domain folder is allowed.
- ``config/domains.yaml`` stays a framework file (D3): it is deliberately not
  registered in ``config/project-config.schema.json``.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from scripts.lib.discovery import DOMAINS_RELPATH, DiscoveryError, load_domains

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _write_allowlist(root: Path, content: str) -> Path:
    path = root / DOMAINS_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Shipped file (OQ-1: [se, knowledge])
# ---------------------------------------------------------------------------

def test_shipped_allowlist_declares_se_and_knowledge():
    assert load_domains(_REPO_ROOT) == frozenset({"se", "knowledge"})


def test_shipped_allowlist_documents_the_asymmetric_rule():
    text = (_REPO_ROOT / DOMAINS_RELPATH).read_text(encoding="utf-8")
    assert "domains:" in text
    # „Eine Deklaration ohne Ordner ist erlaubt, ein Ordner ohne Deklaration ist
    # ein ERROR" -- the rule must be documented where it is enforced.
    assert "erlaubt" in text
    assert "ERROR" in text


def test_shipped_allowlist_is_not_project_config():
    """D3: framework file, so no schema registration."""
    schema_path = _REPO_ROOT / "config" / "project-config.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert "domains.yaml" not in json.dumps(schema)
    assert '"domains"' not in json.dumps(schema.get("properties", {}))


# ---------------------------------------------------------------------------
# load_domains contract on fixtures
# ---------------------------------------------------------------------------

def test_valid_allowlist_returns_frozenset(tmp_path):
    _write_allowlist(tmp_path, "domains:\n  - se\n  - knowledge\n")
    result = load_domains(tmp_path)
    assert result == frozenset({"se", "knowledge"})
    assert isinstance(result, frozenset)


def test_duplicates_collapse(tmp_path):
    _write_allowlist(tmp_path, "domains:\n  - se\n  - se\n")
    assert load_domains(tmp_path) == frozenset({"se"})


def test_missing_file_is_a_discovery_error(tmp_path):
    with pytest.raises(DiscoveryError) as excinfo:
        load_domains(tmp_path)
    assert DOMAINS_RELPATH in str(excinfo.value)


def test_top_level_must_be_a_mapping(tmp_path):
    _write_allowlist(tmp_path, "- se\n- knowledge\n")
    with pytest.raises(DiscoveryError):
        load_domains(tmp_path)


def test_empty_file_must_be_a_mapping(tmp_path):
    _write_allowlist(tmp_path, "")
    with pytest.raises(DiscoveryError):
        load_domains(tmp_path)


def test_domains_key_must_exist_and_be_a_list(tmp_path):
    _write_allowlist(tmp_path, "other:\n  - se\n")
    with pytest.raises(DiscoveryError):
        load_domains(tmp_path)

    _write_allowlist(tmp_path, "domains:\n  se: true\n")
    with pytest.raises(DiscoveryError):
        load_domains(tmp_path)


def test_domains_entries_must_be_strings(tmp_path):
    _write_allowlist(tmp_path, "domains:\n  - se\n  - 42\n")
    with pytest.raises(DiscoveryError):
        load_domains(tmp_path)


def test_invalid_yaml_reports_the_cause(tmp_path):
    _write_allowlist(tmp_path, "domains: [se\n")
    with pytest.raises(DiscoveryError) as excinfo:
        load_domains(tmp_path)
    assert isinstance(excinfo.value.__cause__, yaml.YAMLError)


def test_empty_list_is_fail_closed(tmp_path):
    """A declaration without a folder is allowed; nothing else is then allowed."""
    _write_allowlist(tmp_path, "domains: []\n")
    domains = load_domains(tmp_path)
    assert domains == frozenset()
    assert "se" not in domains  # gate 2 = empty list would forbid every folder
