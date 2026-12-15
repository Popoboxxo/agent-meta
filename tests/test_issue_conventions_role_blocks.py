"""Issue-block renderers, variable registration and placeholder-only templates
(Issue #1188 T9; default flip and legacy removal #1211).

Run: python -m pytest tests/test_issue_conventions_role_blocks.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.config import build_variables  # noqa: E402
from lib.consistency.placeholders import (  # noqa: E402
    _BUILTIN_VARS,
    _UNREGISTERED_BUILDER_RATCHET,
)
from lib import issue_conventions as issue_conventions_module  # noqa: E402
from lib.issue_conventions import (  # noqa: E402
    TRIAGE_LABELS,
    ResolvedTaxonomy,
    project_label,
    render_issue_variables,
    resolve_issue_conventions,
)
from lib.log import SyncLog  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402

NEW_VARS = (
    "ISSUE_TAXONOMY_TABLE",
    "ISSUE_LABEL_MAP",
    "ISSUE_TITLE_FORMAT",
    "ISSUE_CLOSING_KEYWORDS",
    "ISSUE_TRIAGE_LABELS",
    "ISSUE_TAXONOMY_ENABLED",
)


def _enabled():
    return resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        REPO_ROOT)


def test_enabled_table_has_all_axes_and_values():
    resolved = _enabled()
    table = render_issue_variables(resolved)["ISSUE_TAXONOMY_TABLE"]
    for axis in ("type", "priority"):
        assert f"| {axis} |" in table
    assert "`bug`" in table
    assert "`P2`" in table
    assert "`type::bug`" in table


def test_disabled_block_is_neutral_empty():
    """#1211: disabled mode renders neutral empty variables, no legacy tables."""
    neutral = render_issue_variables(ResolvedTaxonomy())
    assert neutral == {
        "ISSUE_TAXONOMY_TABLE": "",
        "ISSUE_LABEL_MAP": "",
        "ISSUE_TITLE_FORMAT": "",
        "ISSUE_CLOSING_KEYWORDS": "",
        "ISSUE_TRIAGE_LABELS": "",
        "ISSUE_TAXONOMY_ENABLED": "false",
    }


def test_legacy_role_blocks_constant_removed():
    """#1211 AC-2: the legacy constants no longer exist in the module."""
    assert not hasattr(
        issue_conventions_module, "LEGACY_" + "ROLE_BLOCKS")
    assert not hasattr(issue_conventions_module, "_legacy")
    prefix = "_" + "LEGACY_"
    assert not [
        name for name in vars(issue_conventions_module)
        if name.startswith(prefix) or name == "_ISSUE_VARIABLES"
    ]


def test_new_vars_registered():
    for name in NEW_VARS:
        assert name in _BUILTIN_VARS, name
        assert name not in _UNREGISTERED_BUILDER_RATCHET, name


def test_build_variables_with_empty_config_uses_default_enabled():
    variables, _warnings = build_variables({}, REPO_ROOT)
    for name in NEW_VARS:
        assert name in variables, name
    assert variables["ISSUE_TAXONOMY_ENABLED"] == "true"
    assert "| type |" in variables["ISSUE_TAXONOMY_TABLE"]
    assert variables["ISSUE_LANGUAGE"] == "english"


def test_build_variables_with_explicit_disabled_is_neutral():
    variables, _warnings = build_variables(
        {"issue-conventions": {"enabled": False}}, REPO_ROOT)
    for name in NEW_VARS:
        assert name in variables, name
    assert variables["ISSUE_TAXONOMY_ENABLED"] == "false"
    for name in NEW_VARS:
        if name != "ISSUE_TAXONOMY_ENABLED":
            assert variables[name] == "", name
    assert variables["ISSUE_LANGUAGE"] == "english"


def test_triage_labels_are_a_framework_constant():
    assert TRIAGE_LABELS == ("triage", "needs-info")


def test_triage_labels_are_not_in_desired_set():
    resolved = _enabled()
    value_names = {
        name for axis in resolved.axes.values() for name in axis.values
    }
    projected = {
        project_label(axis, name, resolved.projection)
        for axis in resolved.active_axes() for name in axis.values
    }
    for label in TRIAGE_LABELS:
        assert label not in value_names
        assert label not in projected


def test_render_issue_variables_disabled_is_neutral():
    assert render_issue_variables(ResolvedTaxonomy()) == {
        "ISSUE_TAXONOMY_TABLE": "",
        "ISSUE_LABEL_MAP": "",
        "ISSUE_TITLE_FORMAT": "",
        "ISSUE_CLOSING_KEYWORDS": "",
        "ISSUE_TRIAGE_LABELS": "",
        "ISSUE_TAXONOMY_ENABLED": "false",
    }


def test_label_map_renderer_contains_mapping():
    label_map = render_issue_variables(_enabled())["ISSUE_LABEL_MAP"]
    assert "`fix` \u2192 `bug`" in label_map
    assert "single-cardinality" in label_map


# ---------------------------------------------------------------------------
# T11-T14: templates carry placeholders, no hardcoded label literals (AC-6)
# ---------------------------------------------------------------------------

def _template(role: str) -> str:
    return (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(
        encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    stop = text.index(end, begin)
    return text[begin:stop]


def _context_block(text: str) -> str:
    begin = text.index("<context>")
    stop = text.index("</context>", begin)
    return text[begin:stop]


def test_feedback_has_no_label_literal():
    template = _template("feedback")
    for literal in ("bug", "enhancement", "improvement", "documentation",
                    "security", "question"):
        assert f"`{literal}`" not in template, literal


def test_feedback_uses_taxonomy_table():
    assert "{{ISSUE_TAXONOMY_TABLE}}" in _template("feedback")


def test_meta_feedback_has_no_label_literal():
    """Scope is the §4 label block only (decision): §7 legitimately keeps `design`."""
    block = _between(_template("meta-feedback"),
                     "## 4. Issue labels", "## 5. Create issue")
    for literal in ("bug", "enhancement", "improvement", "documentation",
                    "security", "question", "design", "feature-request"):
        assert f"`{literal}`" not in block, literal


def test_meta_feedback_uses_label_map():
    block = _between(_template("meta-feedback"),
                     "## 4. Issue labels", "## 5. Create issue")
    assert "{{ISSUE_TAXONOMY_TABLE}}" in block
    assert "{{ISSUE_LABEL_MAP}}" in block
    assert block.index("{{ISSUE_TAXONOMY_TABLE}}") < block.index("{{ISSUE_LABEL_MAP}}")


def test_bfa_has_no_taxonomy_label_literal():
    block = _context_block(_template("bug-feature-analyzer"))
    for literal in ("bug", "feature", "P0", "P1", "P2", "P3"):
        assert f"`{literal}`" not in block, literal


def test_bfa_keeps_category_words():
    template = _template("bug-feature-analyzer")
    for word in ("**BUG**", "**USER-ERROR**", "**FEATURE**"):
        assert word in template, word


def test_bfa_uses_triage_labels():
    assert "{{ISSUE_TRIAGE_LABELS}}" in _template("bug-feature-analyzer")


def test_bfa_has_no_triage_literal():
    """Scope is the <context> block: line 26's `needs-info` workflow prose stays.

    Decision: that prose line is out of scope because rewriting it would change
    the rendered context block; the label guidance itself comes from the placeholder.
    """
    block = _context_block(_template("bug-feature-analyzer"))
    assert "`triage`" not in block
    assert "`needs-info`" not in block


def test_git_template_has_no_label_literal():
    template = _template("git")
    for placeholder in ("{{ISSUE_TAXONOMY_TABLE}}", "{{ISSUE_TITLE_FORMAT}}",
                        "{{ISSUE_LABEL_MAP}}", "{{ISSUE_CLOSING_KEYWORDS}}"):
        assert placeholder in template, placeholder
    assert "{{GIT_ISSUE_NAMING_BLOCK}}" not in template
    assert "`type: <type>`" not in template


def test_git_block_uses_projected_names_when_enabled():
    variables, _warnings = build_variables(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        REPO_ROOT)
    text = substitute(_template("git"), variables, "git.md", SyncLog())
    rendered = strip_inactive_conditional_blocks(text, variables)
    assert "type::bug" in rendered
    assert "{{ISSUE_" not in rendered
