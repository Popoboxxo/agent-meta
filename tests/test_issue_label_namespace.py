"""Unit tests for the neutral issue-label line (#1201).

The framework must never emit a ``<axis>: <value>`` label literal through any
renderer path: label names come from the platform-projected taxonomy
(``ISSUE_TAXONOMY_TABLE`` / ``project_label``), not from a conventions
namespace. This module pins the three surfaces that used to carry the literal:

* ``conventions._render_git_issue_naming`` (default and custom namespace),
* ``conventions._NEUTRAL_GIT_LABEL_LINE`` (the neutral labels line),
* ``issue_conventions`` (no legacy git label constant remains, #1211),
* ``config/conventions-presets.yaml`` (the three presets).

Mirrors the style of test_issue_language.py: plain dicts plus this repo's own
agent_meta_root, no mocking.
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import issue_conventions
from lib.config import build_variables
from lib.conventions import (
    _NEUTRAL_GIT_LABEL_LINE,
    _render_git_issue_naming,
    load_conventions_presets,
)

NEUTRAL_LABELS_LINE = (
    "**Labels:** exactly one label per issue type from the project's label "
    "taxonomy."
)
LEGACY_LABELS_LINE = (
    "**Labels:** `type: <type>` (Namespace-Label je Issue-Type)."
)

#: Any rendered ``<axis>: <value>`` backtick token, e.g. ``type: <type>``.
_AXIS_VALUE_TOKEN = re.compile(r"\x60[a-z-]+: <[a-z-]+>\x60")


def _labels_line(variables) -> str:
    block = variables["GIT_ISSUE_NAMING_BLOCK"]
    return block.split("\n")[1]


# ---------------------------------------------------------------------------
# Default render: neutral line (AC-1201.1)
# ---------------------------------------------------------------------------

def test_default_git_block_uses_neutral_label_line():
    variables, _ = build_variables({}, REPO_ROOT)
    block = variables["GIT_ISSUE_NAMING_BLOCK"]
    labels = block.split("\n")[1]
    assert labels == NEUTRAL_LABELS_LINE
    assert "type: " not in labels
    assert _AXIS_VALUE_TOKEN.search(labels) is None
    assert LEGACY_LABELS_LINE not in block


def test_default_git_block_lines_stay_three_line_shape():
    variables, _ = build_variables({}, REPO_ROOT)
    block = variables["GIT_ISSUE_NAMING_BLOCK"]
    lines = block.split("\n")
    assert len(lines) == 3
    assert lines[0].startswith("**Issue-Titel-Format:** ")
    assert lines[1].startswith("**Labels:** ")
    assert lines[2].startswith("**Closing-Keywords:** ")
    # The title line keeps its angle-bracket type placeholder, untouched.
    assert "`<type>: <description>`" in lines[0]


# ---------------------------------------------------------------------------
# Custom namespace without ": " stays rendered (AC-1201.3, ADR-4)
# ---------------------------------------------------------------------------

def test_custom_namespace_without_colon_space_is_rendered():
    config = {"conventions": {"issues": {"labels": {"namespace": "kind/{type}"}}}}
    variables, _ = build_variables(config, REPO_ROOT)
    assert _labels_line(variables) == (
        "**Labels:** `kind/<type>` (Namespace-Label je Issue-Type)."
    )


# ---------------------------------------------------------------------------
# Single-source pin (IC-1201-2)
# ---------------------------------------------------------------------------

def test_neutral_git_label_line_is_single_source():
    assert _NEUTRAL_GIT_LABEL_LINE == NEUTRAL_LABELS_LINE
    assert _labels_line({"GIT_ISSUE_NAMING_BLOCK": _render_git_issue_naming({
        "title_format": "{type}: {description}",
        "types": ["feat"],
        "labels": None,
        "closing_keywords": ["Fixes"],
    })}) == NEUTRAL_LABELS_LINE
    assert not hasattr(
        issue_conventions, "_" + "LEGACY_GIT_LABEL_MAP")


# ---------------------------------------------------------------------------
# Presets declare no label namespace (AC-1201.4)
# ---------------------------------------------------------------------------

def test_presets_declare_no_issue_label_namespace():
    presets = load_conventions_presets(REPO_ROOT)
    for name in ("default", "calver", "conventional-strict"):
        issues = presets[name]["issues"]
        assert not (issues.get("labels") or {}).get("namespace"), name


# ---------------------------------------------------------------------------
# Legacy project override: neutral render plus exactly one warning (AC-1201.2)
# ---------------------------------------------------------------------------

def test_legacy_override_renders_neutral_line_and_warns_once(capsys):
    config = {"conventions": {"issues": {"labels": {"namespace": "type: {type}"}}}}
    variables, _ = build_variables(config, REPO_ROOT)
    assert _labels_line(variables) == NEUTRAL_LABELS_LINE
    assert LEGACY_LABELS_LINE not in variables["GIT_ISSUE_NAMING_BLOCK"]
    err = capsys.readouterr().err
    lines = [line for line in err.splitlines() if "#1201" in line]
    assert len(lines) == 1
    assert "issue-conventions" in lines[0]


def test_null_labels_render_neutral_without_crash():
    block = _render_git_issue_naming(
        {
            "title_format": "{type}: {description}",
            "types": ["feat"],
            "labels": None,
            "closing_keywords": ["Fixes"],
        }
    )
    lines = block.split("\n")
    assert len(lines) == 3
    assert lines[1] == NEUTRAL_LABELS_LINE


def test_default_build_emits_no_label_warning(capsys):
    build_variables({}, REPO_ROOT)
    assert "#1201" not in capsys.readouterr().err
