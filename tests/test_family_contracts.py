"""IC-6: family contract data renderer and provenance sidecar (#877).

Covers AC-14 (normalized JSON + sidecar with sha256 over the JSON bytes),
AC-15 (invalid contract => ``family.contract-invalid``, no partial output),
AC-16 (stale managed cleanup, foreign files untouched) and AC-1 (no-op
without contracts).

Run: python3 -m pytest tests/test_family_contracts.py -q --basetemp=/var/tmp/agent-meta-pytest
"""
from __future__ import annotations

import dataclasses
import hashlib
from pathlib import Path

import pytest
import yaml
from lib import io as io_mod
from lib.family import (
    FAMILY_SIDECAR_DIR,
    FamilyError,
    FamilySource,
)
from lib.family_contracts import (
    FAMILY_CONTRACTS_DIR,
    normalize_contract_data,
    render_family_contracts,
)
from lib.log import SyncLog

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
PROVENANCE = f"ha-gauge@{CANON}@{PIN}"
CHECKOUT = "external/ha-gauge-canon"
INDEX_NAME = ".agent-meta-managed"

ENTITIES_YAML = (
    "version: 2\n"
    "entities:\n"
    "  alpha:\n"
    '    unit: "\u00b0C"\n'
)
ENTITIES_JSON = (
    '{\n'
    '  "entities": {\n'
    '    "alpha": {\n'
    '      "unit": "\u00b0C"\n'
    '    }\n'
    '  },\n'
    '  "version": 2\n'
    '}\n'
)


def _project_root(tmp_path: Path) -> Path:
    root = tmp_path / "member"
    root.mkdir()
    return root


def _canon_root(project_root: Path) -> Path:
    root = project_root / CHECKOUT
    root.mkdir(parents=True)
    return root


def _write_contract(canon_root: Path, name: str, text: str) -> Path:
    path = canon_root / "contracts" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _source(canon_root: Path, contracts: list[Path]) -> FamilySource:
    return FamilySource(
        family="ha-gauge",
        canon=CANON,
        member="ha-go-gauge",
        root=canon_root,
        pinned_commit=PIN,
        rules=(),
        snippets=(),
        contracts=tuple(contracts),
        provenance=PROVENANCE,
    )


def _family_dir(project_root: Path) -> Path:
    return project_root / FAMILY_CONTRACTS_DIR


def _index_entries(project_root: Path) -> set[str]:
    index = _family_dir(project_root) / INDEX_NAME
    if not index.exists():
        return set()
    return set(index.read_text(encoding="utf-8").split())


def _content_hashes(directory: Path) -> dict[str, str]:
    """SHA-256 per file -- the identity compared across syncs (never mtime)."""
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.iterdir())
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# Normalization and materialization (AC-14)
# ---------------------------------------------------------------------------

def test_contracts_dir_is_the_family_sidecar_dir():
    assert FAMILY_CONTRACTS_DIR == FAMILY_SIDECAR_DIR == ".meta-config/family"


def test_normalize_yaml_mapping(tmp_path):
    path = tmp_path / "entities.yaml"
    path.write_text(ENTITIES_YAML, encoding="utf-8")

    assert normalize_contract_data(path) == {
        "version": 2,
        "entities": {"alpha": {"unit": "\u00b0C"}},
    }


def test_normalize_json_mapping(tmp_path):
    path = tmp_path / "entities.json"
    path.write_text(ENTITIES_JSON, encoding="utf-8")

    assert normalize_contract_data(path) == {
        "version": 2,
        "entities": {"alpha": {"unit": "\u00b0C"}},
    }


def test_yaml_contract_renders_sorted_two_space_json_with_trailing_newline(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)

    render_family_contracts(
        [_source(canon_root, [entities])], project_root, SyncLog(), dry_run=False,
    )

    target = _family_dir(project_root) / "ha-gauge-entities.json"
    assert target.read_text(encoding="utf-8") == ENTITIES_JSON


def test_json_contract_renders_identically_to_yaml(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.json", ENTITIES_JSON)

    render_family_contracts(
        [_source(canon_root, [entities])], project_root, SyncLog(), dry_run=False,
    )

    target = _family_dir(project_root) / "ha-gauge-entities.json"
    assert target.read_text(encoding="utf-8") == ENTITIES_JSON


def test_sidecar_carries_provenance_and_sha256_of_the_json_bytes(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)

    render_family_contracts(
        [_source(canon_root, [entities])], project_root, SyncLog(), dry_run=False,
    )

    sidecar_path = _family_dir(project_root) / "ha-gauge-entities.meta.yaml"
    sidecar = yaml.safe_load(sidecar_path.read_text(encoding="utf-8"))
    assert sidecar == {
        "family-source": PROVENANCE,
        "family": "ha-gauge",
        "canon": CANON,
        "pin": PIN,
        "source": "contracts/entities.yaml",
        "sha256": hashlib.sha256(ENTITIES_JSON.encode("utf-8")).hexdigest(),
    }


def test_managed_index_lists_json_and_sidecar(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)

    render_family_contracts(
        [_source(canon_root, [entities])], project_root, SyncLog(), dry_run=False,
    )

    assert _index_entries(project_root) == {
        "ha-gauge-entities.json",
        "ha-gauge-entities.meta.yaml",
    }


# ---------------------------------------------------------------------------
# Fail-closed validation (AC-15)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("suffix", "bad_text"),
    [
        ("yaml", "- just\n- a list\n"),        # YAML parses, but not a mapping
        ("yaml", "key: [unclosed\n"),          # YAML parse error
        ("json", '["not", "a", "mapping"]\n'),  # JSON parses, but not a mapping
        ("json", "{not json\n"),              # JSON parse error
    ],
    ids=["yaml-non-mapping", "yaml-parse-error", "json-non-mapping", "json-parse-error"],
)
def test_invalid_contract_raises_contract_invalid_without_partial_output(
    tmp_path, suffix, bad_text,
):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    # The valid contract sorts FIRST -- a naive writer would materialize it
    # before hitting the invalid one.
    good = _write_contract(canon_root, "a-entities.yaml", ENTITIES_YAML)
    bad = _write_contract(canon_root, f"z-broken.{suffix}", bad_text)

    with pytest.raises(FamilyError, match="family.contract-invalid"):
        render_family_contracts(
            [_source(canon_root, [good, bad])],
            project_root,
            SyncLog(),
            dry_run=False,
        )

    assert not _family_dir(project_root).exists(), "no partial output allowed"


def test_non_json_serializable_contract_raises_contract_invalid(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    dates = _write_contract(canon_root, "dates.yaml", "released: 2026-12-17\n")

    with pytest.raises(FamilyError, match="family.contract-invalid"):
        render_family_contracts(
            [_source(canon_root, [dates])], project_root, SyncLog(), dry_run=False,
        )

    assert not _family_dir(project_root).exists()


def test_unsafe_target_name_raises_contract_invalid(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    source = _source(canon_root, [entities])
    unsafe = dataclasses.replace(source, family="../escape")

    with pytest.raises(FamilyError, match="family.contract-invalid"):
        render_family_contracts([unsafe], project_root, SyncLog(), dry_run=False)

    assert not _family_dir(project_root).exists()


# ---------------------------------------------------------------------------
# Idempotence (AC-14/AC-18)
# ---------------------------------------------------------------------------

def test_second_run_writes_nothing(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    sources = [_source(canon_root, [entities])]
    render_family_contracts(sources, project_root, SyncLog(), dry_run=False)
    first = _content_hashes(_family_dir(project_root))

    second_log = SyncLog()
    render_family_contracts(sources, project_root, second_log, dry_run=False)

    assert _content_hashes(_family_dir(project_root)) == first
    assert second_log.actions == [], "second run must not rewrite any artifact"


# ---------------------------------------------------------------------------
# Stale cleanup and foreign files (AC-16)
# ---------------------------------------------------------------------------

def test_stale_managed_artifacts_are_removed(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    keep = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    drop = _write_contract(canon_root, "zones.yaml", "zones: [north]\n")
    render_family_contracts(
        [_source(canon_root, [keep, drop])], project_root, SyncLog(), dry_run=False,
    )
    dropped_json = _family_dir(project_root) / "ha-gauge-zones.json"
    dropped_sidecar = _family_dir(project_root) / "ha-gauge-zones.meta.yaml"
    assert dropped_json.exists() and dropped_sidecar.exists()

    log = SyncLog()
    render_family_contracts(
        [_source(canon_root, [keep])], project_root, log, dry_run=False,
    )

    assert not dropped_json.exists()
    assert not dropped_sidecar.exists()
    assert _index_entries(project_root) == {
        "ha-gauge-entities.json",
        "ha-gauge-entities.meta.yaml",
    }
    assert any(
        "DELETE" in action and "ha-gauge-zones" in action
        for action in log.actions
    ), log.actions


def test_foreign_file_is_untouched_with_warning(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    family_dir = _family_dir(project_root)
    family_dir.mkdir(parents=True)
    foreign = family_dir / "notes.json"
    foreign.write_text('{"mine": true}\n', encoding="utf-8")

    log = SyncLog()
    render_family_contracts(
        [_source(canon_root, [entities])], project_root, log, dry_run=False,
    )

    assert foreign.read_text(encoding="utf-8") == '{"mine": true}\n'
    assert "notes.json" not in _index_entries(project_root)
    assert any("notes.json" in warning for warning in log.warnings), log.warnings


def test_removing_the_key_cleans_managed_files_but_keeps_foreign(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    entities = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    render_family_contracts(
        [_source(canon_root, [entities])], project_root, SyncLog(), dry_run=False,
    )
    foreign = _family_dir(project_root) / "notes.json"
    foreign.write_text("{}\n", encoding="utf-8")

    log = SyncLog()
    render_family_contracts([], project_root, log, dry_run=False)

    assert _index_entries(project_root) == set()
    assert not (_family_dir(project_root) / "ha-gauge-entities.json").exists()
    assert not (_family_dir(project_root) / "ha-gauge-entities.meta.yaml").exists()
    assert foreign.exists()
    assert any("notes.json" in warning for warning in log.warnings), log.warnings


# ---------------------------------------------------------------------------
# Dry run / --check (IC-8 groundwork)
# ---------------------------------------------------------------------------

def test_dry_run_writes_nothing_but_records_pending_and_removals(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)
    keep = _write_contract(canon_root, "entities.yaml", ENTITIES_YAML)
    drop = _write_contract(canon_root, "zones.yaml", "zones: [north]\n")
    render_family_contracts(
        [_source(canon_root, [keep, drop])], project_root, SyncLog(), dry_run=False,
    )
    drop.unlink()
    keep.write_text("version: 3\n", encoding="utf-8")
    family_dir = _family_dir(project_root)
    before = _content_hashes(family_dir)
    expected_json = '{\n  "version": 3\n}\n'

    with io_mod.dry_run_overlay() as pending:
        log = SyncLog()
        render_family_contracts(
            [_source(canon_root, [keep])], project_root, log, dry_run=True,
        )
        writes, removals = io_mod.overlay_snapshot(pending)

    assert _content_hashes(family_dir) == before, "dry run must not write anything"
    assert writes[(family_dir / "ha-gauge-entities.json").resolve()] == expected_json
    sidecar_text = writes[(family_dir / "ha-gauge-entities.meta.yaml").resolve()]
    assert hashlib.sha256(expected_json.encode("utf-8")).hexdigest() in sidecar_text
    assert writes[(family_dir / INDEX_NAME).resolve()] == (
        "ha-gauge-entities.json\nha-gauge-entities.meta.yaml\n"
    )
    assert removals == {
        (family_dir / "ha-gauge-zones.json").resolve(),
        (family_dir / "ha-gauge-zones.meta.yaml").resolve(),
    }
    assert any("WRITE" in action for action in log.actions), log.actions
    assert any("DELETE" in action for action in log.actions), log.actions


# ---------------------------------------------------------------------------
# No-op without contracts (AC-1)
# ---------------------------------------------------------------------------

def test_no_contracts_does_not_create_the_target_dir(tmp_path):
    project_root = _project_root(tmp_path)
    canon_root = _canon_root(project_root)

    render_family_contracts(
        [_source(canon_root, [])], project_root, SyncLog(), dry_run=False,
    )

    assert not _family_dir(project_root).exists()


def test_no_sources_does_not_create_the_target_dir(tmp_path):
    project_root = _project_root(tmp_path)

    render_family_contracts([], project_root, SyncLog(), dry_run=False)

    assert not _family_dir(project_root).exists()
