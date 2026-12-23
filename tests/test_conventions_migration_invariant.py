"""Migration-invariant test for the Convention Profiles feature.

The rendered 'default' conventions-preset is pinned byte-for-byte: no project
without its own conventions config may get a different release.md/git.md by
accident. Deliberately re-pinned on 2026-12-23 (ADR 0021): six Keep a Changelog
categories, one heading format, prefix only with REQ traceability, and the
scheme rule as part of the versioning block.
"""

import copy
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# --- Pinned baselines --------------------------------------------------------

EXPECTED_VERSIONING_BLOCK = (
    "| Change | Bump | Example |\n"
    "|--------|------|---------|\n"
    "| Breaking change | MAJOR | Removed commands, incompatible config |\n"
    "| New feature | MINOR | New commands, new settings |\n"
    "| Bugfix / docs | PATCH | Bugfixes, performance, doc fixes |\n"
    "| Alpha/Beta | Suffix | see section Beta series |\n"
    "\n"
    "**SemVer (mandatory):** `MAJOR` = backward-incompatible, `MINOR` = new "
    "backward-compatible feature, `PATCH` = backward-compatible fix; `0.y.z` = "
    "unstable, anything may change. Mark an API `Deprecated` in a MINOR release; "
    "remove it only in the next MAJOR. Build metadata (`+metadata`) never affects "
    "precedence."
)

EXPECTED_CHANGELOG_BLOCK = (
    "```markdown\n"
    "## [x.y.z] - YYYY-MM-DD\n"
    "\n"
    "### Added\n"
    "- [feature description]\n"
    "\n"
    "### Changed\n"
    "- [change]\n"
    "\n"
    "### Deprecated\n"
    "- [what will be removed, and its replacement]\n"
    "\n"
    "### Removed\n"
    "- [what was removed]\n"
    "\n"
    "### Fixed\n"
    "- [bugfix description]\n"
    "\n"
    "### Security\n"
    "- [vulnerability fix]\n"
    "```"
)


@pytest.fixture
def base_config():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib.config import load_config

    return load_config(REPO_ROOT / ".meta-config" / "project.yaml")


def _build(config):
    from lib.config import build_variables

    variables, _ = build_variables(config, REPO_ROOT)
    return variables


def test_default_versioning_block_is_byte_identical(base_config):
    # agent-meta's own config sets no conventions-preset -> falls back to 'default'.
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    variables = _build(config)
    assert variables["RELEASE_VERSIONING_BLOCK"] == EXPECTED_VERSIONING_BLOCK


def test_default_changelog_block_is_byte_identical(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    variables = _build(config)
    assert variables["RELEASE_CHANGELOG_BLOCK"] == EXPECTED_CHANGELOG_BLOCK


def test_req_prefix_follows_req_traceability(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    config["dod"] = {**(config.get("dod") or {}), "req-traceability": True}
    block = _build(config)["RELEASE_CHANGELOG_BLOCK"]
    assert "- REQ-xxx: [feature description]" in block
    assert "- [what was removed]" in block

    # An explicit value from the project wins over the derived prefix.
    config["conventions"] = {"release": {"changelog": {"entry_prefix": ""}}}
    assert "REQ-xxx" not in _build(config)["RELEASE_CHANGELOG_BLOCK"]


def test_project_sections_replace_the_preset_list(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    config["conventions"] = {
        "release": {"changelog": {"sections": ["Added", "Fixed"], "entry_prefix": "ABC: "}}
    }
    assert _build(config)["RELEASE_CHANGELOG_BLOCK"] == (
        "```markdown\n## [x.y.z] - YYYY-MM-DD\n\n### Added\n- ABC: [feature description]\n"
        "\n### Fixed\n- ABC: [bugfix description]\n```"
    )


def test_issue_naming_block_absent_when_git_role_inactive(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    # roles set and git NOT included -> block must not be computed at all.
    config["roles"] = ["release", "documenter"]
    variables = _build(config)
    assert "GIT_ISSUE_NAMING_BLOCK" not in variables
    # release still active -> its blocks are present.
    assert "RELEASE_VERSIONING_BLOCK" in variables


def test_calver_versioning_block_differs_from_default(base_config):
    config = copy.deepcopy(base_config)
    config["conventions-preset"] = "calver"
    variables = _build(config)
    assert variables["RELEASE_VERSIONING_BLOCK"] != EXPECTED_VERSIONING_BLOCK
    assert "SemVer (mandatory)" not in variables["RELEASE_VERSIONING_BLOCK"]
    assert "Scheme `calver` (mandatory)" in variables["RELEASE_VERSIONING_BLOCK"]


def test_default_custom_checklist_block_is_empty(base_config):
    # No custom_checklist configured -> the block must render to "" so the
    # generated release.md stays byte-identical (issue #518 follow-up).
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    variables = _build(config)
    assert variables["RELEASE_CUSTOM_CHECKLIST_BLOCK"] == ""


def test_default_cutoff_block_uses_exact_timestamp(base_config):
    # Issue #726: default cutoff method must be the duplicate-safe exact
    # timestamp recipe, not the calendar-day filter that causes duplicate
    # CHANGELOG entries on multi-release days.
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    variables = _build(config)
    assert "merged:>YYYY-MM-DDTHH:MM:SSZ" in variables["RELEASE_CUTOFF_BLOCK"]
    assert "deprecated" not in variables["RELEASE_CUTOFF_BLOCK"]


def test_calendar_day_cutoff_renders_deprecation_warning(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    config.setdefault("conventions", {}).setdefault("release", {})["changelog"] = {
        "cutoff_method": "calendar-day",
    }
    variables = _build(config)
    assert "deprecated" in variables["RELEASE_CUTOFF_BLOCK"]
    assert "merged:>=YYYY-MM-DD" in variables["RELEASE_CUTOFF_BLOCK"]


def test_custom_checklist_block_renders_rows(base_config):
    config = copy.deepcopy(base_config)
    config.pop("conventions-preset", None)
    config.setdefault("conventions", {}).setdefault("release", {})["custom_checklist"] = [
        {"task": "Docker image tag updated", "verification": "`docker images | grep`"},
        {"task": "Slack notified", "verification": "#releases channel"},
    ]
    variables = _build(config)
    assert variables["RELEASE_CUSTOM_CHECKLIST_BLOCK"] == (
        "| Docker image tag updated | `docker images | grep` |\n"
        "| Slack notified | #releases channel |"
    )
