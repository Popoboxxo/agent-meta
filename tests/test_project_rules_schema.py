"""Schema tests for the ``rules:`` property (#1349, PRJ-10, AC-3).

SPEC-project-owned-rules-2026-12-11 §6.2 (IC-2):

- ``rules`` is an explicit root property with a permissive ``propertyNames``
  pattern: the schema cannot distinguish a declaration from an options
  override, so the strict name rule lives in the semantic validator only.
- Every value is ``null``, a legacy options object or a project-rule
  declaration (``projectRule``).
- ``projectRule`` is closed (``additionalProperties: false``), accepts
  ``text``/``source``/``path`` plus ``description``/``channel``/``embed``/
  ``alwaysApply`` and requires exactly one of the three content keys.
- ``source``/``path`` are relative ``.md`` paths: no leading ``/``, no ``//``,
  no backslash, no ``.``/``..`` segment.

Run: python -m pytest tests/test_project_rules_schema.py -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "config" / "project-config.schema.json"


def _schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _validate_rules(rules: dict) -> None:
    jsonschema.validate(_config(rules=rules), _schema())


# ── Declaration form (IC-1/IC-2) ──────────────────────────────────────────

def test_schema_accepts_inline_source_path_and_options():
    _validate_rules({
        "house-style": {"text": "Every public function gets a docstring.\n"},
        "api-conventions": {"source": "docs/team/api-conventions.md"},
        "legacy-note": {"path": "docs/team/legacy-note.md", "embed": False},
        "lazy-rule": {
            "text": "# Lazy\n",
            "channel": "skill",
            "description": "Lazy project rule.",
            "alwaysApply": True,
        },
    })


def test_schema_rejects_unknown_project_rule_key():
    with pytest.raises(jsonschema.ValidationError):
        _validate_rules({"house-style": {"text": "x\n", "foo": "bar"}})


def test_schema_rejects_text_and_source_together():
    with pytest.raises(jsonschema.ValidationError):
        _validate_rules({"x": {"text": "a\n", "source": "docs/a.md"}})


def test_schema_accepts_null_rule():
    # F-25: null stays a valid legacy options entry and behaves like {}.
    _validate_rules({"x": None})


def test_schema_path_pattern_rejects_absolute_and_parent_segments():
    for bad in ("/etc/x.md", "../x.md", "docs/../x.md", "docs\\x.md", "docs//x.md",
                "docs/x.txt"):
        with pytest.raises(jsonschema.ValidationError):
            _validate_rules({"x": {"source": bad}})
    _validate_rules({"x": {"source": "docs/team/x.md"}})


# ── propertyNames stays permissive for existing stems (F-18) ──────────────

def test_property_names_accepts_existing_stems():
    _validate_rules({
        "mcp-playwright": {"channel": "skill"},
        "speech-mode": {"alwaysApply": True},
        "threat-model-4-questions": {"channel": "rule"},
        "tool-foo": {"channel": "skill"},
        "a.b_c": {"embed": False},
    })
