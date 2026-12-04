"""Golden byte-identity for disabled-mode role text (Issue #1188, T10).

Since T11-T14 the four templates only carry ``{{ISSUE_*}}`` placeholders, so
byte identity is no longer provable by template substrings. Instead the real
production path is rendered (``build_variables`` → per-role overlay →
``substitute`` → ``strip_inactive_conditional_blocks``) and each role's frozen
pre-change fragment must appear exactly once, byte-for-byte.

Run: python -m pytest tests/test_issue_conventions_golden.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import agent_sync  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.issue_conventions import (  # noqa: E402
    LEGACY_ROLE_BLOCKS,
    ResolvedTaxonomy,
    render_issue_variables,
    resolve_issue_conventions,
)
from lib.log import SyncLog  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402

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
# Frozen pre-change fragments (literal copies, NOT imported from LEGACY_ROLE_BLOCKS)
# ---------------------------------------------------------------------------

FEEDBACK_FRAGMENT = (
    "## 3. Type matrix\n"
    "\n"
    "| Type | Title prefix | Label(s) | When |\n"
    "|------|--------------|----------|------|\n"
    "| `bug` | `fix:` | `bug` | Reproducible misbehavior |\n"
    "| `feat` | `feat:` | `enhancement` | New capability / feature |\n"
    "| `improvement` | `improvement:` | `improvement` | Improve existing function |\n"
    "| `docs` | `docs:` | `documentation` | Doc gap or outdated |\n"
    "| `security` | `security:` | `security` | Security-relevant problem |\n"
    "| `question` | `question:` | `question` | Need for clarification |\n"
)

META_FEEDBACK_FRAGMENT = (
    "## 4. Issue labels (per agent-meta conventions)\n"
    "\n"
    "- `bug`, `enhancement`, `improvement`, `documentation`, `design`, `feature-request`\n"
    "- Platform label if platform-specific\n"
    "- Severity: P0-P3 (as in the `bug-feature-analyzer` matrix)\n"
)

BFA_FRAGMENT = (
    "**Label schema:** apply triage labels consistently: `triage` (awaiting triage), "
    "`needs-info` (follow-up outstanding), `bug` / `feature` (confirmed classification).\n"
    "\n"
    "**Priority rating:**\n"
    "\n"
    "| Criterion | P0 | P1 | P2 | P3 |\n"
    "|-----------|----|----|----|----|\n"
    "| BUG | Data-loss, security | Feature broken | Cosmetic | Typos |\n"
    "| FEATURE | \u2014 | Blocks others | Important | Nice-to-have |\n"
    "| USER-ERROR | \u2014 | Frequent | Occasional | One-off |\n"
)

GIT_FRAGMENT = (
    "**Issue conventions:**\n"
    "\n"
    "**Issue-Titel-Format:** `<type>: <description>` \u2014 Types: `feat`, `fix`, "
    "`docs`, `chore`, `refactor`, `test`, `perf` (identisch zum "
    "Commit-Type-Vokabular, siehe `commit-conventions.md`).\n"
    "**Labels:** exactly one label per issue type from the project's label "
    "taxonomy.\n"
    "**Closing-Keywords:** `Fixes #123`, `Closes #123`, `Resolves #123` im PR/Commit.\n"
)


def _render_disabled(role: str) -> str:
    """Render one role through the production path with ``issue-conventions`` off."""
    variables, _warnings = build_variables({}, REPO_ROOT)
    agent_sync._apply_role_issue_convention_overrides(
        variables, role, variables.get("_ISSUE_CONVENTIONS_RESOLVED"))
    text = substitute(_template(role), variables, f"{role}.md", SyncLog())
    return strip_inactive_conditional_blocks(text, variables)


# ---------------------------------------------------------------------------
# Golden fragments appear byte-identically exactly once when disabled
# ---------------------------------------------------------------------------

def test_feedback_block_byte_identical_when_disabled():
    rendered = _render_disabled("feedback")
    assert rendered.count(FEEDBACK_FRAGMENT) == 1


def test_meta_feedback_block_byte_identical_when_disabled():
    rendered = _render_disabled("meta-feedback")
    assert rendered.count(META_FEEDBACK_FRAGMENT) == 1


def test_bug_feature_analyzer_block_byte_identical_when_disabled():
    rendered = _render_disabled("bug-feature-analyzer")
    assert rendered.count(BFA_FRAGMENT) == 1


def test_git_issue_block_byte_identical_when_disabled():
    rendered = _render_disabled("git")
    assert rendered.count(GIT_FRAGMENT) == 1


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


def test_git_overlay_keeps_custom_conventions_override():
    custom = (
        "**Issue-Titel-Format:** `[<type>] <description>` — Types: `feat` (custom).\n"
        "**Labels:** `type: <type>` (Namespace-Label je Issue-Type).\n"
        "**Closing-Keywords:** `Fixes #123` im PR/Commit."
    )
    merged = {name: "sentinel" for name in ISSUE_VARS}
    merged["GIT_ISSUE_NAMING_BLOCK"] = custom
    agent_sync._apply_role_issue_convention_overrides(
        merged, "git", _disabled_resolved())
    title, labels, closing = custom.split("\n")
    assert merged["ISSUE_TITLE_FORMAT"] == title
    assert merged["ISSUE_LABEL_MAP"] == labels
    assert merged["ISSUE_CLOSING_KEYWORDS"] == closing
    assert merged["ISSUE_TAXONOMY_TABLE"] == ""


def test_git_overlay_falls_back_when_block_is_not_splittable():
    merged = {name: "sentinel" for name in ISSUE_VARS}
    merged["GIT_ISSUE_NAMING_BLOCK"] = "garbage"
    agent_sync._apply_role_issue_convention_overrides(
        merged, "git", _disabled_resolved())
    for name, value in LEGACY_ROLE_BLOCKS["git"].items():
        assert merged[name] == value, name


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
