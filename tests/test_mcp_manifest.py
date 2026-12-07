"""Vendored MCP manifest + tool-domain expansion (SPEC IC-3/IC-6, AC-5–AC-7).

Pins the snapshot of tag ``v1.9.0-beta.10`` (318 tools, 50 prefixes), the
fail-closed manifest loader and the deterministic, sorted expansion. Every
"empty" case is asserted to mean "no tools", never "all tools".

Run: python3 -m pytest tests/test_mcp_manifest.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.lib.mcp_manifest import (
    MANIFEST_DIR,
    ManifestDomainError,
    ManifestIntegrityError,
    ManifestMissingError,
    domains,
    expand,
    load_manifest,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVER = "reqogniloom"
TAG_TOOL_COUNT = 318
TAG_PREFIX_COUNT = 50
TAG_COMMIT = "48153ad5d7a9240e4a6674352d2cedc05f188a7c"


def _write_manifest(
    root: Path,
    tools: list[dict],
    *,
    server: str = "demo",
    tool_count: int | None = None,
    server_version: str = "1.0.0",
    source_commit: str = "deadbeef",
    with_snapshot: bool = True,
) -> Path:
    payload: dict = {
        "generated_from": f"{server}==unknown",
        "tool_count": len(tools),
        "tools": tools,
    }
    if with_snapshot:
        payload = {
            "snapshot": {
                "server": server,
                "server_version": server_version,
                "source": f"{server}/docs/tool-manifest.json",
                "source_commit": source_commit,
                "exported_with": "python manage.py export_tool_manifest",
                "vendored_at": "2026-12-07",
                "tool_count": len(tools) if tool_count is None else tool_count,
                "prefix_count": len({
                    tool["prefix"] for tool in tools if tool.get("prefix")
                }),
                "note": "synthetic fixture",
            },
            **payload,
        }
    path = root / MANIFEST_DIR / f"{server}.tool-manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


_TOOLS = [
    {"name": "alpha.read", "prefix": "alpha", "is_write": False},
    {"name": "alpha.write", "prefix": "alpha", "is_write": True},
    {"name": "beta.read", "prefix": "beta", "is_write": False},
]


# --- the vendored snapshot --------------------------------------------------


def test_snapshot_is_the_pinned_tag_manifest():
    manifest = load_manifest(REPO_ROOT, SERVER)
    snapshot = manifest["snapshot"]
    assert snapshot["server"] == SERVER
    assert snapshot["server_version"] == "1.9.0-beta.10"
    assert snapshot["source_commit"] == TAG_COMMIT
    assert snapshot["tool_count"] == TAG_TOOL_COUNT
    assert snapshot["prefix_count"] == TAG_PREFIX_COUNT
    assert len(manifest["tools"]) == TAG_TOOL_COUNT
    assert len(domains(manifest)) == TAG_PREFIX_COUNT
    # Upstream built the manifest without a version — documented, not hidden.
    assert manifest["generated_from"] == "reqogniloom==unknown"
    assert "2310" in snapshot["note"]


def test_snapshot_prefixes_are_the_manifest_prefix_field():
    manifest = load_manifest(REPO_ROOT, SERVER)
    grouped = domains(manifest)
    for tool in manifest["tools"]:
        assert tool["name"] in grouped[tool["prefix"]]
    for names in grouped.values():
        assert names == sorted(names)


# --- fail-closed loading ----------------------------------------------------


def test_missing_manifest_raises(tmp_path):
    with pytest.raises(ManifestMissingError):
        load_manifest(tmp_path, "nowhere")


def test_integrity_tool_count_mismatch(tmp_path):
    _write_manifest(tmp_path, _TOOLS, tool_count=99)
    with pytest.raises(ManifestIntegrityError, match="tool_count"):
        load_manifest(tmp_path, "demo")


def test_integrity_duplicate_tool_names(tmp_path):
    _write_manifest(tmp_path, _TOOLS + [_TOOLS[0]])
    with pytest.raises(ManifestIntegrityError, match="duplicate"):
        load_manifest(tmp_path, "demo")


def test_integrity_tool_without_prefix(tmp_path):
    _write_manifest(tmp_path, _TOOLS + [{"name": "orphan.read", "is_write": False}])
    with pytest.raises(ManifestIntegrityError, match="prefix"):
        load_manifest(tmp_path, "demo")


@pytest.mark.parametrize("field", ["server_version", "source_commit"])
def test_integrity_empty_snapshot_version_fields(tmp_path, field):
    kwargs = {field: ""}
    _write_manifest(tmp_path, _TOOLS, **kwargs)
    with pytest.raises(ManifestIntegrityError, match=field):
        load_manifest(tmp_path, "demo")


def test_integrity_missing_snapshot_header(tmp_path):
    _write_manifest(tmp_path, _TOOLS, with_snapshot=False)
    with pytest.raises(ManifestIntegrityError, match="snapshot"):
        load_manifest(tmp_path, "demo")


def test_unparseable_manifest_is_an_integrity_error(tmp_path):
    path = tmp_path / MANIFEST_DIR / "demo.tool-manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ManifestIntegrityError):
        load_manifest(tmp_path, "demo")


# --- expansion --------------------------------------------------------------


def test_expand_matches_on_the_prefix_field_not_the_name(tmp_path):
    tools = [{"name": "gamma.read", "prefix": "renamed", "is_write": False}]
    manifest = {"tools": tools, "snapshot": {}}
    assert expand(["renamed"], [], [], True, manifest) == ["gamma.read"]
    with pytest.raises(ManifestDomainError):
        expand(["gamma"], [], [], True, manifest)


def test_expand_is_deterministic_and_sorted(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    first = expand(["beta", "alpha"], [], [], True, manifest)
    second = expand(["alpha", "beta"], [], [], True, manifest)
    assert first == second == ["alpha.read", "alpha.write", "beta.read"]


def test_unknown_domain_fails_closed_with_known_list(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    with pytest.raises(ManifestDomainError) as excinfo:
        expand(["nope"], [], [], True, manifest)
    assert excinfo.value.domain == "nope"
    assert excinfo.value.known_domains == ("alpha", "beta")
    assert "nope" in str(excinfo.value)
    assert "alpha" in str(excinfo.value)


def test_empty_domains_expand_to_nothing_not_everything(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    assert expand([], [], [], True, manifest) == []


def test_blocked_tool_wins_over_an_allowed_domain(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    assert expand(["alpha"], ["alpha.write"], [], True, manifest) == ["alpha.read"]


def test_allowed_tools_is_additive_for_narrow_exceptions(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    assert expand([], [], ["beta.read"], True, manifest) == ["beta.read"]
    assert expand(["alpha"], [], ["beta.read"], True, manifest) == [
        "alpha.read", "alpha.write", "beta.read",
    ]


def test_unknown_allowed_tool_is_ignored_by_expansion(tmp_path):
    """A typo is ``mcp.tool-unknown`` in --validate, never a ghost binding."""
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    assert expand([], [], ["ghost.read"], True, manifest) == []


def test_allow_write_false_yields_only_read_tools(tmp_path):
    _write_manifest(tmp_path, _TOOLS)
    manifest = load_manifest(tmp_path, "demo")
    assert expand(["alpha", "beta"], [], [], False, manifest) == [
        "alpha.read", "beta.read",
    ]


def test_expand_on_the_tag_manifest_counts_per_domain():
    manifest = load_manifest(REPO_ROOT, SERVER)
    grouped = domains(manifest)
    assert len(grouped["requirement"]) == 15
    assert len(grouped["architecture"]) == 9
    assert len(grouped["test"]) == 14
    assert len(grouped["needs"]) == 8
    assert len(grouped["traceability"]) == 7
    assert len(grouped["workspace"]) == 8
