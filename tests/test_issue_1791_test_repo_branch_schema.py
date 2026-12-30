"""Regression: ``test-repo.branch`` is accepted by the project-config schema (#1791).

A real project config carries ``test-repo.branch`` (legacy/optional branch name
of the test repository). The closed ``test-repo`` object in
``config/project-config.schema.json`` rejected it as an additional property,
so every admin-server invocation printed a config validation warning.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"

jsonschema = pytest.importorskip("jsonschema")


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _base_config(test_repo: dict) -> dict:
    return {
        "project": {"name": "p", "prefix": "p", "short": "p"},
        "ai-providers": ["Claude"],
        "test-repo": test_repo,
    }


def test_test_repo_branch_is_accepted():
    jsonschema.validate(
        _base_config({"enabled": False, "path": "", "branch": ""}),
        _schema(),
    )


def test_test_repo_branch_must_be_string():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"enabled": True, "path": "../test-repo", "branch": True}),
            _schema(),
        )


def test_test_repo_still_rejects_unknown_keys():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            _base_config({"enabled": True, "path": "../test-repo", "unexpected": "x"}),
            _schema(),
        )
