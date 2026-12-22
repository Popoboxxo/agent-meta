"""Structure contract for the ``/handoff`` slash command (AC-1405.1-1405.9).

The command is a prompt, not code, so the only deterministic contract is the
file itself: frontmatter shape, the six section headings in fixed order, the
artifact-class variables instead of path literals, the read-only guarantees and
the documentation rows that advertise it. A runtime snapshot is deliberately
out of scope -- a real handoff block needs ``gh``, network and a repository
layout, none of which is CI-deterministic (spec Q3).

Spec: ``docs/specs/2026-12-06-handoff-command-spec.md``
(spec-id ``SPEC-handoff-command-2026-12-06``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.lib.frontmatter import split_frontmatter
from tests.changelog_sections import release_section

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMAND = REPO_ROOT / "commands" / "1-generic" / "handoff.md"

#: The release that shipped ``/handoff``; pinning it keeps the guardrail stable
#: after future ``[Unreleased]`` rotations.
_HANDOFF_RELEASE = "2.0.0-beta.18"

SECTIONS = (
    "## Repo state",
    "## Work state",
    "## Plan state",
    "## Framework obligations",
    "## Next steps",
    "## Gaps",
)


@pytest.fixture(scope="module")
def text() -> str:
    assert COMMAND.exists(), f"missing command file: {COMMAND}"
    return COMMAND.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def frontmatter(text: str) -> dict:
    block, _body = split_frontmatter(text)
    assert block, "command has no YAML frontmatter"
    data = yaml.safe_load(block.strip().strip("-").strip())
    assert isinstance(data, dict), "frontmatter is not a mapping"
    return data


def test_frontmatter_is_valid(frontmatter: dict) -> None:                    # AC-1405.1
    assert frontmatter.get("description", "").strip(), "description is empty"

    allowed = frontmatter.get("allowed-tools")
    assert isinstance(allowed, list), "allowed-tools must be a list"
    assert allowed, "allowed-tools is empty"
    assert "Agent" not in allowed, "handoff is prompt-only, it must not dispatch agents"

    assert "requires_roles" not in frontmatter, "handoff must not require a role"
    assert frontmatter.get("argument-hint"), "argument-hint is missing"


def test_body_uses_arguments(text: str) -> None:                            # AC-1405.3
    _block, body = split_frontmatter(text)
    assert "$ARGUMENTS" in body


def test_sections_in_fixed_order(text: str) -> None:                        # AC-1405.3
    positions = []
    for heading in SECTIONS:
        index = text.find(heading)
        assert index >= 0, f"missing section heading: {heading}"
        positions.append(index)
    assert positions == sorted(positions), f"sections out of order: {SECTIONS}"
    assert len(set(positions)) == len(SECTIONS), "a section heading appears twice"


def test_uses_artifact_variables_and_no_path_literals(text: str) -> None:   # AC-1405.4/.5
    assert "{{ARTIFACT_SCRATCH_DIR}}" in text
    assert "{{ARTIFACT_PLANS_DIR}}" in text
    assert "{{ARTIFACT_SPECS_DIR}}" in text
    for literal in (".tmp/", "docs/plans/", "docs/specs/"):
        assert literal not in text, f"path literal in body: {literal}"


def test_framework_obligations_reference_instead_of_duplicate(text: str) -> None:  # AC-1405.4
    _block, body = split_frontmatter(text)
    obligations = body.split("## Framework obligations", 1)[1].split("\n## ", 1)[0]
    assert "AGENTS.md" in obligations
    assert "rules/" in obligations
    assert "commit.trailers" in obligations


def test_read_only_and_one_write_effect(text: str) -> None:                 # AC-1405.2
    _block, body = split_frontmatter(text)
    lowered = body.lower()
    for forbidden in ("git commit", "git push", "git branch"):
        assert forbidden in lowered, f"forbidden operation not named: {forbidden}"
    assert "do not" in lowered or "never" in lowered
    assert "{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md" in body
    assert ".meta-viz/" in body


def test_no_host_paths_or_markers(text: str) -> None:                      # AC-1405.5
    for marker in ("/home/", "C:\\", "/Users/", "***", "Popoboxxo"):
        assert marker not in text, f"unexpected marker: {marker}"


def test_documented_in_slash_command_reference(text: str) -> None:          # AC-1405.6
    reference = (REPO_ROOT / "docs" / "api" / "slash-commands.md").read_text(encoding="utf-8")
    rows = [line for line in reference.splitlines() if line.startswith("| `/")]
    names = [line.split("`")[1] for line in rows]
    assert "/handoff" in names
    assert names == sorted(names, key=str.lower), "slash-command table is not alphabetical"
    assert "/handoff" in text  # the command names itself in usage prose


def test_documented_in_feature_guide() -> None:                            # AC-1405.6/.7
    guide = (REPO_ROOT / "docs" / "guides" / "features" / "commands.md").read_text(encoding="utf-8")
    section = guide.split("## Verfügbare Framework-Commands", 1)[1]
    section = section.split("\n---\n", 1)[0]
    assert "`/project:handoff`" in section


def test_documented_in_readme_and_changelog() -> None:                     # AC-1405.6/.8
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    commands_dir = REPO_ROOT / "commands" / "1-generic"
    count = len(list(commands_dir.glob("*.md")))
    assert f"{count} commands in `commands/1-generic/`" in readme
    assert "`/handoff`" in readme
    assert "[docs/howto/handoff.md](docs/howto/handoff.md)" in readme

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = release_section(changelog, _HANDOFF_RELEASE)
    assert section, (
        f"CHANGELOG.md must carry a ## [{_HANDOFF_RELEASE}] release section"
    )
    assert "handoff" in section.lower()


def test_howto_exists() -> None:                                           # AC-1405.8
    howto = REPO_ROOT / "docs" / "howto" / "handoff.md"
    assert howto.exists(), "docs/howto/handoff.md is missing"
    body = howto.read_text(encoding="utf-8")
    assert "checkpoint" in body.lower(), "howto must delimit against /checkpoint"
