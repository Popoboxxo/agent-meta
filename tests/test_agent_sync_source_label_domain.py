"""Provenance label of a generated agent: the layer, not the parent folder.

Sibling of the ``agents.py`` layer-column bug (#820 D12, ADR 0009). The label
that a rendered artifact carries as ``generated-from:`` is
``<layer>/<path below the layer>/<role>.md@<version>`` — the layer being the
first path component below ``agents/``. A domain role lives in
``agents/1-generic/<domain>/<role>.md`` and is still a **1-generic** role; the
domain folder is not a fourth layer.

Red (before the fix): ``_finalize_agent_content`` derived the layer from
``source_path.parts[-2]``, so a domain role rendered
``knowledge/knowledge-analyst.md@1.2.3`` instead of
``1-generic/knowledge/knowledge-analyst.md@1.2.3``. Flat and platform roles
were already correct and must stay byte-identical.

The label is pinned through the single shared derivation
(``agents._source_layer``): the last test asserts the emitter uses that helper
rather than a second, divergent copy.

Run: python3 -m pytest tests/test_agent_sync_source_label_domain.py -q
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib.agent_sync import _finalize_agent_content
from scripts.lib.agents import _source_layer
from scripts.lib.log import SyncLog
from scripts.lib.providers import load_providers_config

_REPO_ROOT = Path(__file__).resolve().parents[1]
_VERSION = "1.2.3"
_BODY = "---\nname: probe\ndescription: probe\nversion: 1.2.3\n---\n\nBody.\n"

_DOMAIN_SOURCE = "agents/1-generic/knowledge/knowledge-analyst.md"
_FLAT_SOURCE = "agents/1-generic/developer.md"
_PLATFORM_SOURCE = "agents/2-platform/claude-backend-reviewer.md"


def _render(
    source_path: Path,
    provider: str,
    *,
    agent_meta_root: Path = _REPO_ROOT,
    project_root: Path | None = None,
) -> str:
    """Finalize one agent artifact in the scratch ``project_root`` tree.

    The finalizer never reads ``source_path`` (the label is pure path logic), so
    a domain template path works without the file existing on disk yet.
    """
    target_root = project_root or Path("/tmp/agent-meta-label-probe")
    return _finalize_agent_content(
        _BODY,
        "probe",
        source_path.name,
        source_path,
        provider,
        load_providers_config(_REPO_ROOT),
        _VERSION,
        "probe",
        False,
        {},
        agent_meta_root,
        target_root,
        target_root / source_path.name,
        {},
        False,
        SyncLog(),
    )


def _generated_from_lines(rendered: str) -> list[str]:
    return [
        line.strip() for line in rendered.splitlines() if "generated-from" in line
    ]


def test_domain_role_labels_layer_and_domain():
    """Claude frontmatter carries ``generated-from: 1-generic/<domain>/<role>.md@<v>``."""
    lines = _generated_from_lines(_render(_REPO_ROOT / _DOMAIN_SOURCE, "Claude"))

    assert lines == [f"generated-from: 1-generic/knowledge/knowledge-analyst.md@{_VERSION}"], lines


def test_domain_role_label_in_toml_body_comment():
    """Codex repeats the label as a body comment — same value, same layer."""
    rendered = _render(_REPO_ROOT / _DOMAIN_SOURCE, "Codex")

    assert (
        f"# generated-from: 1-generic/knowledge/knowledge-analyst.md@{_VERSION}"
        in rendered
    ), _generated_from_lines(rendered)


@pytest.mark.parametrize("source", [_FLAT_SOURCE, _PLATFORM_SOURCE])
def test_flat_and_platform_label_is_byte_identical(source: str):
    """The historic two-level label is unchanged for the shipped layer folders."""
    rendered = _render(_REPO_ROOT / source, "Claude")
    historic_label = "/".join(Path(source).parts[1:])

    assert (
        _generated_from_lines(rendered)
        == [f"generated-from: {historic_label}@{_VERSION}"]
    ), rendered.splitlines()[:12]


def test_every_shipped_template_keeps_its_historic_label():
    """Data-driven byte-identity pin over every template on disk.

    120 templates ship today (101 ``1-generic`` incl. the reserved ``_``
    resources, 18 ``2-platform``, 1 ``0-external``), all at the historic
    two-level depth. For those, the parent folder *is* the layer, so the new
    derivation must reproduce the old label exactly.
    """
    templates = sorted(
        path
        for path in (_REPO_ROOT / "agents").rglob("*.md")
        if "__pycache__" not in path.parts
    )

    assert len(templates) > 100, f"suspiciously small template tree: {len(templates)}"

    drifted = {}
    for source_path in templates:
        rel = source_path.relative_to(_REPO_ROOT)
        # No domain role ships yet; a future one moves to
        # ``agents/1-generic/<domain>/<role>.md`` and this pin then has to pick
        # the domain form explicitly instead of failing.
        assert len(rel.parts) == 3 and rel.parts[0] == "agents", rel
        historic = f"{rel.parts[1]}/{source_path.name}"
        lines = _generated_from_lines(_render(source_path, "Claude"))
        if lines != [f"generated-from: {historic}@{_VERSION}"]:
            drifted[rel.as_posix()] = lines

    assert drifted == {}, drifted


def test_path_outside_agent_meta_root_keeps_parent_folder_fallback(tmp_path: Path):
    """An external template keeps the safety fallback of the shared helper."""
    outside = tmp_path / "external-layer" / "probe.md"
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text(_BODY, encoding="utf-8")

    assert (
        _generated_from_lines(_render(outside, "Claude"))
        == [f"generated-from: external-layer/probe.md@{_VERSION}"]
    )


@pytest.mark.parametrize(
    "source",
    [_DOMAIN_SOURCE, _FLAT_SOURCE, _PLATFORM_SOURCE],
)
def test_label_uses_the_shared_source_layer_helper(source: str):
    """One derivation: the layer half equals ``agents._source_layer``."""
    source_path = _REPO_ROOT / source
    rel = source_path.relative_to(_REPO_ROOT)
    expected = f"{_source_layer(source_path, _REPO_ROOT)}/{'/'.join(rel.parts[2:])}"

    assert (
        _generated_from_lines(_render(source_path, "Claude"))
        == [f"generated-from: {expected}@{_VERSION}"]
    )
