"""Regression tests for issue #1594-T1: unvalidated ``git:`` scalars.

``build_variables`` used to copy ``git.platform`` / ``git.remote-url`` /
``git.main-branch`` straight from project.yaml into the template variables.
That section is read from raw (not necessarily schema-validated) config, so a
``main-branch: 2``, a ``remote-url: [a, b]`` or an empty ``platform:`` inlined a
Python ``str()``/repr — ``2``, ``['a', 'b']``, ``None`` — into every template
that interpolates ``{{GIT_MAIN_BRANCH}}`` / ``{{GIT_REMOTE_URL}}``.

The section now shares one normalizer with the ``variables:`` coercion:
booleans become the ``true``/``false`` spelling the ``{{#if}}`` blocks compare
against, numbers their decimal form, and unrenderable values (null, list, dict)
fall back to the documented default.
"""

from pathlib import Path

import pytest

from scripts.lib.config import build_variables

REPO_ROOT = Path(__file__).resolve().parents[1]


def _git_variables(git_section: dict) -> dict:
    variables, _ = build_variables({"git": git_section}, REPO_ROOT)
    return variables


def test_integer_main_branch_is_a_string_not_an_int():
    variables = _git_variables({"main-branch": 2})
    assert variables["GIT_MAIN_BRANCH"] == "2"
    assert isinstance(variables["GIT_MAIN_BRANCH"], str)


def test_boolean_values_use_the_conditional_block_spelling():
    variables = _git_variables({"main-branch": True, "platform": False})
    # "true"/"false" is what {{#if VAR}} compares against -- never "True".
    assert variables["GIT_MAIN_BRANCH"] == "true"
    assert variables["GIT_PLATFORM"] == "false"


def test_null_values_fall_back_to_the_documented_defaults():
    variables = _git_variables(
        {"platform": None, "main-branch": None, "remote-url": None}
    )
    assert variables["GIT_PLATFORM"] == "GitHub"
    assert variables["GIT_MAIN_BRANCH"] == "main"
    assert variables["GIT_REMOTE_URL"] == ""
    assert variables["GIT_REMOTE_URL_SET"] == "false"


def test_container_values_never_leak_a_python_repr():
    variables = _git_variables({"remote-url": ["https://a.invalid", "https://b.invalid"]})
    assert variables["GIT_REMOTE_URL"] == ""
    assert variables["GIT_REMOTE_URL_SET"] == "false"
    assert "[" not in variables["GIT_REMOTE_URL"]


def test_valid_values_pass_through_verbatim_including_special_characters():
    url = "https://user@host.invalid:8443/owner/repo?x=1&y=2#frag"
    variables = _git_variables(
        {"platform": "GitLab", "main-branch": "release/2026-01", "remote-url": url}
    )
    assert variables["GIT_PLATFORM"] == "GitLab"
    assert variables["GIT_MAIN_BRANCH"] == "release/2026-01"
    # No quoting/escaping is added: templates interpolate the value as-is.
    assert variables["GIT_REMOTE_URL"] == url
    assert variables["GIT_REMOTE_URL_SET"] == "true"


def test_user_variables_entry_wins_over_the_git_section():
    variables, _ = build_variables(
        {"variables": {"GIT_MAIN_BRANCH": "develop"}, "git": {"main-branch": "trunk"}},
        REPO_ROOT,
    )
    assert variables["GIT_MAIN_BRANCH"] == "develop"


def test_null_user_variable_is_empty_not_the_string_none():
    variables, _ = build_variables({"variables": {"PROJECT_GOAL": None}}, REPO_ROOT)
    assert variables["PROJECT_GOAL"] != "None"
    assert variables["PROJECT_GOAL"] == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [(3, "3"), (2.5, "2.5"), (False, "false"), ("text", "text"), (None, "")],
)
def test_scalar_normalization_matches_the_variables_coercion(value, expected):
    from scripts.lib.config import _normalize_variable_scalar

    assert _normalize_variable_scalar(value) == expected
    assert _normalize_variable_scalar(value, default="main") in {expected, "main"}
