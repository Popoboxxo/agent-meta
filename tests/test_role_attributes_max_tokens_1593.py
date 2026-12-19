"""Regression tests for issue #1593-88: ``max_tokens: null`` became ``"None"``.

``resolve_max_tokens`` did ``str(roles[role].get("max_tokens", ""))``, so an
explicit ``max_tokens: null`` in ``role-defaults.yaml`` (or a ``null`` project
override) rendered the literal string ``None`` into the agent frontmatter
instead of omitting the field.
"""

from pathlib import Path

import pytest

from scripts.lib.role_attributes import resolve_max_tokens

ROOT = Path(".")


@pytest.fixture
def roles(monkeypatch):
    """Install a fake role-defaults mapping and return its setter."""

    def install(mapping: dict) -> None:
        monkeypatch.setattr(
            "scripts.lib.role_attributes.roles_config_readonly",
            lambda _root: {"roles": mapping},
        )

    return install


def test_null_meta_default_yields_empty_string(roles):
    roles({"demo": {"max_tokens": None}})
    assert resolve_max_tokens("demo", {}, ROOT) == ""


def test_null_project_override_yields_empty_string(roles):
    roles({"demo": {"max_tokens": 4096}})
    config = {"max-tokens-overrides": {"demo": None}}
    assert resolve_max_tokens("demo", config, ROOT) == ""


def test_absent_key_yields_empty_string(roles):
    roles({"demo": {}})
    assert resolve_max_tokens("demo", {}, ROOT) == ""


def test_numeric_values_are_stringified(roles):
    roles({"demo": {"max_tokens": 8192}})
    assert resolve_max_tokens("demo", {}, ROOT) == "8192"
    assert resolve_max_tokens(
        "demo", {"max-tokens-overrides": {"demo": 1024}}, ROOT
    ) == "1024"


def test_non_none_empty_value_stays_empty(roles):
    roles({"demo": {"max_tokens": ""}})
    assert resolve_max_tokens("demo", {}, ROOT) == ""
