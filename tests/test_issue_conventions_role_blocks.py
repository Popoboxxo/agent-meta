"""Role-block legacy constants, registration and renderers (Issue #1188, T9).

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
from lib.issue_conventions import (  # noqa: E402
    LEGACY_ROLE_BLOCKS,
    TRIAGE_LABELS,
    ResolvedTaxonomy,
    project_label,
    render_issue_variables,
    resolve_issue_conventions,
)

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


def test_disabled_block_is_role_legacy():
    blobs = {role: tuple(sorted(LEGACY_ROLE_BLOCKS[role].items()))
             for role in ("feedback", "meta-feedback", "bug-feature-analyzer", "git")}
    assert len(set(blobs.values())) == 4
    assert "| Type | Title prefix" in LEGACY_ROLE_BLOCKS["feedback"]["ISSUE_TAXONOMY_TABLE"]
    assert "design" in LEGACY_ROLE_BLOCKS["meta-feedback"]["ISSUE_LABEL_MAP"]
    assert "**Priority rating:**" in (
        LEGACY_ROLE_BLOCKS["bug-feature-analyzer"]["ISSUE_TAXONOMY_TABLE"])
    assert "Issue-Titel-Format" in LEGACY_ROLE_BLOCKS["git"]["ISSUE_TITLE_FORMAT"]
    for value in LEGACY_ROLE_BLOCKS["__default__"].values():
        assert value == "" or value == "false"


def test_new_vars_registered():
    for name in NEW_VARS:
        assert name in _BUILTIN_VARS, name
        assert name not in _UNREGISTERED_BUILDER_RATCHET, name


def test_build_variables_with_empty_config_does_not_raise():
    variables, _warnings = build_variables({}, REPO_ROOT)
    for name in NEW_VARS:
        assert name in variables, name
    assert variables["ISSUE_TAXONOMY_ENABLED"] == "false"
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
    assert render_issue_variables(ResolvedTaxonomy()) == (
        LEGACY_ROLE_BLOCKS["__default__"])


def test_label_map_renderer_contains_mapping():
    label_map = render_issue_variables(_enabled())["ISSUE_LABEL_MAP"]
    assert "`fix` \u2192 `bug`" in label_map
    assert "single-cardinality" in label_map
