"""#1418 AC-1418-3 / AC-1418-7: provenance readers survive the Gemini strip.

After #1418 the Gemini render carries ``version`` / ``generated-from`` /
``based-on`` only in the ``<!-- agent-meta-provenance: ... -->`` comment
(OF-11 = A). Every reader of those keys on a *rendered* agent (plan Task 6,
S-G1) must still recognise the file:

- ``agent_sync._agent_has_provenance`` (frontmatter OR HTML comment);
- ``agent_sync._agent_provenance_is_external_skill`` (``0-external/`` origin).

The other ``version`` readers (version-bump enforcement, ``config_audit``,
``consistency/frontmatter``) read the agent-meta *sources*, which keep
``version`` (AC-1418-7).

Run: python -m pytest tests/test_gemini_provenance_readers.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_ac01_render_identity as matrix  # noqa: E402
from lib.agent_sync import (  # noqa: E402
    _agent_has_provenance,
    _agent_provenance_is_external_skill,
)
from lib.frontmatter import parse_frontmatter_text  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import transform_agent_content_for_provider  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_PROVIDER = "Gemini"
_PROVENANCE_RE = re.compile(r"<!--\s*agent-meta-provenance:\s*(.*?)-->", re.DOTALL)
_GENERATED_FROM_RE = re.compile(r"generated-from=(\S+)")


@pytest.fixture(scope="module")
def gemini_agents(tmp_path_factory):
    root = tmp_path_factory.mktemp("t1418prov")
    project = matrix._make_project(root, _PROVIDER)
    agents = sorted((project / ".gemini" / "agents").glob("*.md"))
    assert agents, "Gemini render produced no agent files"
    return agents


def _provenance(text: str) -> str:
    match = _PROVENANCE_RE.search(text)
    assert match, "no agent-meta-provenance comment"
    return match.group(1)


def test_rendered_frontmatter_has_no_version_or_generated_from(gemini_agents):
    for path in gemini_agents:
        fm = parse_frontmatter_text(path.read_text(encoding="utf-8"))
        assert "version" not in fm, path.name
        assert "generated-from" not in fm, path.name


def test_has_provenance_via_comment_for_every_agent(gemini_agents):
    for path in gemini_agents:
        assert _agent_has_provenance(path, path.read_text(encoding="utf-8")), path.name


def test_generated_from_findable_and_resolves_to_source(gemini_agents):
    # AC-1418-3: the source template is recognised for each file (comment path).
    for path in gemini_agents:
        comment = _provenance(path.read_text(encoding="utf-8"))
        match = _GENERATED_FROM_RE.search(comment)
        assert match, f"{path.name}: generated-from missing in provenance comment"
        origin = match.group(1)
        assert "version=" in comment, f"{path.name}: version missing in provenance comment"
        rel = origin.split("@", 1)[0]
        if rel.startswith("0-external/"):
            continue  # external-skill wrapper; covered by the reader test below
        assert (_REPO_ROOT / "agents" / rel).is_file(), f"{path.name}: unknown source {origin}"


def test_external_skill_reader_on_comment_only_render(tmp_path):
    # A stripped external-skill wrapper keeps its origin in the comment only.
    provider_config = load_providers_config(_REPO_ROOT)
    template = "---\nname: some-skill\nversion: \"1.0.0\"\ndescription: d\n---\n\nBody.\n"
    out = transform_agent_content_for_provider(
        template, _PROVIDER, "some-skill", "some-skill", "d",
        "0-external/some-skill@abc123", {}, _REPO_ROOT, tmp_path,
        tmp_path / "some-skill.md", provider_config, SyncLog(),
    )
    fm = parse_frontmatter_text(out)
    assert "generated-from" not in fm and "version" not in fm
    path = tmp_path / "some-skill.md"
    assert _agent_has_provenance(path, out)
    assert _agent_provenance_is_external_skill(path, out)


def test_based_on_preserved_in_comment(tmp_path):
    # Platform overrides (self-host: 7 files) carry `based-on`; it moves to the comment.
    provider_config = load_providers_config(_REPO_ROOT)
    template = (_REPO_ROOT / "agents" / "2-platform" / "agent-meta-developer.md").read_text(encoding="utf-8")
    out = transform_agent_content_for_provider(
        template, _PROVIDER, "developer", "developer", "d",
        "2-platform/agent-meta-developer.md@2.0.5", {}, _REPO_ROOT, tmp_path,
        tmp_path / "developer.md", provider_config, SyncLog(),
    )
    assert "based-on" not in parse_frontmatter_text(out)
    assert "based-on=1-generic/developer.md@" in _provenance(out)


def test_legacy_frontmatter_markers_still_read(tmp_path):
    # Legacy fixture: a pre-#1418 render with frontmatter provenance stays readable.
    path = tmp_path / "legacy.md"
    legacy = "---\nname: x\nversion: 1.0.0\ngenerated-from: 1-generic/developer.md@4.9.1\n---\n\nBody.\n"
    assert _agent_has_provenance(path, legacy)
    assert not _agent_provenance_is_external_skill(path, legacy)
    legacy_ext = "---\nname: x\ngenerated-from: 0-external/some-skill@abc\n---\n\nBody.\n"
    assert _agent_provenance_is_external_skill(path, legacy_ext)
    # A hand-authored file without any marker is never adopted.
    assert not _agent_has_provenance(path, "---\nname: x\ndescription: d\n---\n")


def test_ac1418_7_sources_keep_version():
    # The strip is render-only: every agent-meta source template keeps `version`.
    missing = []
    for layer in ("1-generic", "2-platform"):
        for src in sorted((_REPO_ROOT / "agents" / layer).glob("*.md")):
            if src.name.startswith("_"):
                continue  # docs/workflow fragments, not agent templates
            if "version" not in parse_frontmatter_text(src.read_text(encoding="utf-8")):
                missing.append(f"{layer}/{src.name}")
    assert not missing, missing
