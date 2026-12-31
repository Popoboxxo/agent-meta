"""Ask-user template flags, standalone values and placeholder registration.

Covers the provider-scoped render values of SPEC-ask-user-tool-2026-12-11
(IC-2): ``ASK_USER_TOOL_ENABLED`` / ``ASK_USER_TOOL_NAME`` /
``ASK_USER_MAX_OPTIONS`` / ``ASK_USER_RELAY_ENABLED``, their registration as
false-default conditionals and the fully inert standalone render.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

_PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "Codex", "ZCode", "KimiCode",
)
_CAPABLE = ("Claude", "Opencode", "Gemini")
_ASK_USER_KEYS = (
    "ASK_USER_TOOL_ENABLED",
    "ASK_USER_TOOL_NAME",
    "ASK_USER_MAX_OPTIONS",
    "ASK_USER_RELAY_ENABLED",
    "ASK_USER_DEFAULT_BLOCK",
)


def _provider_vars(provider):
    from lib.agent_sync import _build_provider_vars

    return _build_provider_vars({}, provider, {}, REPO_ROOT, active_set=frozenset())


# --- provider-scoped render values ------------------------------------------

def test_provider_vars_for_ask_user_capable_provider():
    merged = _provider_vars("Claude")

    assert merged["ASK_USER_TOOL_ENABLED"] == "true"
    assert merged["ASK_USER_TOOL_NAME"] == "AskUserQuestion"
    assert merged["ASK_USER_MAX_OPTIONS"] == "4"
    assert merged["ASK_USER_RELAY_ENABLED"] == "true"
    block = merged["ASK_USER_DEFAULT_BLOCK"]
    assert "native ask-user tool `AskUserQuestion`" in block
    assert "Plain text is fallback only." in block
    assert "Fallback (one-shot)" in block
    assert "no retry" in block


def test_provider_vars_for_incapable_provider():
    merged = _provider_vars("KimiCode")

    assert merged["ASK_USER_TOOL_ENABLED"] == "false"
    assert merged["ASK_USER_TOOL_NAME"] == ""
    assert merged["ASK_USER_MAX_OPTIONS"] == "4"
    assert merged["ASK_USER_RELAY_ENABLED"] == "true"
    block = merged["ASK_USER_DEFAULT_BLOCK"]
    assert "plain-text fallback" in block
    assert "native ask-user tool `" not in block
    assert "AskUserQuestion" not in block


def test_provider_vars_for_unknown_provider_are_fail_safe():
    merged = _provider_vars("NotAProvider")

    assert merged["ASK_USER_TOOL_ENABLED"] == "false"
    assert merged["ASK_USER_TOOL_NAME"] == ""
    assert merged["ASK_USER_MAX_OPTIONS"] == "4"
    assert merged["ASK_USER_RELAY_ENABLED"] == "true"


@pytest.mark.parametrize("provider", _PROVIDERS)
def test_relay_flag_independent_of_tool_flag(provider):
    """The relay is always available; only the native tool is capability-gated."""
    merged = _provider_vars(provider)

    assert merged["ASK_USER_RELAY_ENABLED"] == "true"
    assert merged["ASK_USER_TOOL_ENABLED"] == (
        "true" if provider in _CAPABLE else "false"
    )


# --- conditional registration ----------------------------------------------

def test_ask_user_flags_registered_as_false_default():
    from lib.variables import _FALSE_DEFAULT_CONDITIONALS

    assert {"ASK_USER_TOOL_ENABLED", "ASK_USER_RELAY_ENABLED"} <= set(
        _FALSE_DEFAULT_CONDITIONALS
    )
    # An absent flag must read as inactive, not keep both template branches.
    from lib.variables import _conditional_active

    assert _conditional_active({}, "ASK_USER_TOOL_ENABLED") is False
    assert _conditional_active({}, "ASK_USER_RELAY_ENABLED") is False
    assert _conditional_active({"ASK_USER_TOOL_ENABLED": "true"},
                               "ASK_USER_TOOL_ENABLED") is True


# --- standalone --------------------------------------------------------------

def test_standalone_ask_user_flags_all_inactive():
    from lib.standalone import render_standalone_agent, _standalone_variables

    variables = _standalone_variables(REPO_ROOT)
    assert variables["ASK_USER_TOOL_ENABLED"] == "false"
    assert variables["ASK_USER_TOOL_NAME"] == ""
    assert variables["ASK_USER_MAX_OPTIONS"] == "4"
    assert variables["ASK_USER_RELAY_ENABLED"] == "false"
    assert variables["ASK_USER_DEFAULT_BLOCK"] == ""

    rendered = render_standalone_agent("orchestrator", REPO_ROOT)
    assert "```ask-user" not in rendered
    assert "AskUserQuestion" not in rendered
    for key in _ASK_USER_KEYS:
        assert "{{" + key + "}}" not in rendered


@pytest.mark.parametrize("provider", _PROVIDERS)
def test_default_block_matches_capability(provider):
    """Capable providers get the native directive, others fallback-only."""
    merged = _provider_vars(provider)
    block = merged["ASK_USER_DEFAULT_BLOCK"]
    if provider in _CAPABLE:
        assert "native ask-user tool" in block
        assert merged["ASK_USER_TOOL_NAME"] in block
        assert "plain-text fallback" not in block
    else:
        assert "plain-text fallback" in block
        assert "native ask-user tool `" not in block
