"""Golden byte-identity for disabled-mode role text (Issue #1188, T10).

The four generated templates are not modified in P2 (T11-T14), so byte
identity is evidenced by three facts asserted here:

1. every frozen fragment in ``LEGACY_ROLE_BLOCKS`` is a verbatim substring of
   the current template,
2. the git fragments equal ``conventions._render_git_issue_naming`` for the
   default issues preset,
3. ``.meta-config`` baseline hashes are untouched (no rebaseline) — asserted
   only by the absence of an edit, not by a digest here.

Run: python -m pytest tests/test_issue_conventions_golden.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import agent_sync  # noqa: E402
from lib.conventions import _render_git_issue_naming, load_conventions_presets  # noqa: E402
from lib.issue_conventions import (  # noqa: E402
    LEGACY_ROLE_BLOCKS,
    ResolvedTaxonomy,
    render_issue_variables,
    resolve_issue_conventions,
)

CONSUMER_ROLES = ("feedback", "meta-feedback", "bug-feature-analyzer", "git")
ISSUE_VARS = (
    "ISSUE_TAXONOMY_TABLE",
    "ISSUE_LABEL_MAP",
    "ISSUE_TITLE_FORMAT",
    "ISSUE_CLOSING_KEYWORDS",
    "ISSUE_TRIAGE_LABELS",
    "ISSUE_TAXONOMY_ENABLED",
)


def _template(role: str) -> str:
    return (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(
        encoding="utf-8")


def _disabled_resolved() -> ResolvedTaxonomy:
    return ResolvedTaxonomy(enabled=False)


def _enabled_resolved() -> ResolvedTaxonomy:
    return resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        REPO_ROOT)


# ---------------------------------------------------------------------------
# Golden fragments are verbatim template substrings
# ---------------------------------------------------------------------------

def test_feedback_block_byte_identical_when_disabled():
    assert LEGACY_ROLE_BLOCKS["feedback"]["ISSUE_TAXONOMY_TABLE"] in _template("feedback")


def test_meta_feedback_block_byte_identical_when_disabled():
    assert LEGACY_ROLE_BLOCKS["meta-feedback"]["ISSUE_LABEL_MAP"] in (
        _template("meta-feedback"))


def test_bug_feature_analyzer_block_byte_identical_when_disabled():
    template = _template("bug-feature-analyzer")
    assert LEGACY_ROLE_BLOCKS["bug-feature-analyzer"]["ISSUE_TAXONOMY_TABLE"] in template
    assert LEGACY_ROLE_BLOCKS["bug-feature-analyzer"]["ISSUE_TRIAGE_LABELS"] in template


def test_git_issue_block_byte_identical_when_disabled():
    issues = load_conventions_presets(REPO_ROOT)["default"]["issues"]
    expected = _render_git_issue_naming(issues)
    git = LEGACY_ROLE_BLOCKS["git"]
    assert git["ISSUE_TAXONOMY_TABLE"] == ""
    joined = "\n".join((
        git["ISSUE_TITLE_FORMAT"],
        git["ISSUE_LABEL_MAP"],
        git["ISSUE_CLOSING_KEYWORDS"],
    ))
    assert joined == expected


# ---------------------------------------------------------------------------
# Overlay behaviour
# ---------------------------------------------------------------------------

def test_disabled_overlay_sets_exactly_the_role_legacy_fields():
    for role in CONSUMER_ROLES:
        merged = {name: "sentinel" for name in ISSUE_VARS}
        agent_sync._apply_role_issue_convention_overrides(
            merged, role, _disabled_resolved())
        assert merged == LEGACY_ROLE_BLOCKS[role], role


def test_disabled_overlay_leaves_other_roles_untouched():
    merged = {name: "sentinel" for name in ISSUE_VARS}
    agent_sync._apply_role_issue_convention_overrides(
        merged, "developer", _disabled_resolved())
    assert merged == {name: "sentinel" for name in ISSUE_VARS}


def test_enabled_overlay_leaves_taxonomy_variables_untouched():
    values = render_issue_variables(_enabled_resolved())
    for role in CONSUMER_ROLES:
        merged = dict(values)
        agent_sync._apply_role_issue_convention_overrides(
            merged, role, _enabled_resolved())
        assert merged == values, role


def test_enabled_blocks_are_role_independent():
    resolved = _enabled_resolved()
    tables = set()
    for role in CONSUMER_ROLES:
        merged = render_issue_variables(resolved)
        agent_sync._apply_role_issue_convention_overrides(merged, role, resolved)
        tables.add(merged["ISSUE_TAXONOMY_TABLE"])
    assert len(tables) == 1
    assert "| type |" in tables.pop()


# ---------------------------------------------------------------------------
# Call-site contract
# ---------------------------------------------------------------------------

def test_overlay_runs_after_auto_commit_overlay():
    source = Path(agent_sync.__file__).read_text(encoding="utf-8")
    assert "def _apply_role_issue_convention_overrides(" in source
    auto_call = source.index("render_bash = _apply_role_auto_commit_overrides(")
    overlay_call = source.index(
        "_apply_role_issue_convention_overrides(\n            merged_vars, role,")
    assert auto_call < overlay_call
