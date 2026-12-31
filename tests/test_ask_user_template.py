"""Orchestrator template contract for the ask-user guide (#1113, IC-3).

Covers SPEC-ask-user-tool-2026-12-11 on the source template: the §11
policy block stays byte-identical with exactly two branches, the native
and relay/prose guides are separately gated, the channel order is
native -> relay -> prose with a LAST-RESORT label, no provider literal
appears in the guide, and the ``**Erfinde keinen Tool-Aufruf.**``
invariant stays verbatim.
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.variables import strip_inactive_conditional_blocks

TEMPLATE = REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
SOURCE = TEMPLATE.read_text(encoding="utf-8")

_POLICY_BASELINE = """1. Max 1 clarifying question
{{#if ROLE_META_FEEDBACK_ACTIVE}}
2. Fallback: ask-user via `main_chat` → meta-feedback → main-chat
{{else}}
2. Fallback: ASK — Rückfrage an den Nutzer via `main_chat` → main-chat
{{/if}}
3. Never execute, guess, or abort on your own."""

_POLICY_END = "3. Never execute, guess, or abort on your own."
_NATIVE_MARKER = "**Frage-Tool:**"
_RELAY_MARKER = "**Frage-Guide (Relay/Prosa)"
_LAST_RESORT = "LAST RESORT"
_PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "Codex", "ZCode", "KimiCode",
)


def _section_11():
    start = SOURCE.index("## 11. Unknown intent protocol")
    end = SOURCE.index("{{#if PAL_FAIL_CLOSED_DISPATCH}}", start)
    return SOURCE[start:end]


def _policy_list():
    section = _section_11()
    start = section.index("1. Max 1 clarifying question")
    end = section.index(_POLICY_END) + len(_POLICY_END)
    return section[start:end]


def _guide():
    section = _section_11()
    return section[section.index(_POLICY_END) + len(_POLICY_END):]


def _render_guide(tool="false", relay="true", background="true", **extra):
    variables = {
        "ASK_USER_TOOL_ENABLED": tool,
        "ASK_USER_RELAY_ENABLED": relay,
        # Always set in a real provider render; needed so the nested
        # hand-back gate inside the relay paragraph resolves.
        "SUBAGENT_BACKGROUND_ALWAYS": background,
        **extra,
    }
    return strip_inactive_conditional_blocks(_guide(), variables)


def test_policy_block_is_byte_identical():
    policy = _policy_list()

    assert policy == _POLICY_BASELINE
    # Exactly one if/else with two branches, no third branch.
    assert policy.count("{{#if ROLE_META_FEEDBACK_ACTIVE}}") == 1
    assert policy.count("{{else}}") == 1
    assert policy.count("{{/if}}") == 1
    assert policy.count("{{#if") == 1


def test_two_independent_gates():
    native_only = _render_guide(tool="true", relay="false")
    relay_only = _render_guide(tool="false", relay="true")
    both = _render_guide(tool="true", relay="true")

    assert _NATIVE_MARKER in native_only
    assert _RELAY_MARKER not in native_only

    assert _NATIVE_MARKER not in relay_only
    assert _RELAY_MARKER in relay_only

    assert _NATIVE_MARKER in both
    assert _RELAY_MARKER in both


def test_frontmatter_declares_ask_user_token():
    frontmatter = SOURCE.split("---", 2)[1]

    assert "  - AskUserQuestion\n" in frontmatter


def test_channel_order_and_last_resort_label():
    guide = _render_guide(tool="true", relay="true")

    native = guide.index(_NATIVE_MARKER)
    relay = guide.index(_RELAY_MARKER)
    prose = guide.index(_LAST_RESORT)

    assert native < relay < prose


def test_no_provider_literal_in_guide():
    guide = _guide()

    for provider in _PROVIDERS:
        assert provider not in guide
    assert "if provider ==" not in SOURCE


def test_policy_and_capability_are_independent():
    policy = strip_inactive_conditional_blocks(
        _policy_list(),
        {"UNKNOWN_FALLBACK_ASK_USER": "true", "ROLE_META_FEEDBACK_ACTIVE": "true"},
    )
    policy_off = strip_inactive_conditional_blocks(
        _policy_list(),
        {"UNKNOWN_FALLBACK_ASK_USER": "false", "ROLE_META_FEEDBACK_ACTIVE": "true"},
    )
    assert policy == policy_off

    guide_on = _render_guide(tool="true", relay="true",
                             UNKNOWN_FALLBACK_ASK_USER="true")
    guide_off = _render_guide(
        tool="true", relay="true", UNKNOWN_FALLBACK_ASK_USER="false")
    assert guide_on == guide_off

    relay_only = _render_guide(tool="false", relay="true")
    assert _NATIVE_MARKER not in relay_only
    assert _RELAY_MARKER in relay_only


def test_relay_block_requires_waiting_handoff():
    # Background-dispatch providers stream reports as later turns, so the
    # relay block ends the turn with a waiting handback (AC-1176-2).
    relay = _render_guide(tool="false", relay="true", background="true")

    assert "HANDOFF_STATE: waiting" in relay
    assert "Nie im selben Turn auf eine Antwort warten" in relay
    assert "kein Polling" in relay

    # Synchronous providers have no report stream: the relay block is the
    # final answer and must NOT claim a waiting handback (issue #506).
    sync_relay = _render_guide(tool="false", relay="true", background="false")

    assert "HANDOFF_STATE: waiting" not in sync_relay
    assert "Der Relay-Block beendet den Turn" in sync_relay
    assert "Nie im selben Turn auf eine Antwort warten" in sync_relay


def test_envelope_invariant_preserved():
    assert "**Erfinde keinen Tool-Aufruf.**" in SOURCE


def test_native_guide_is_generalized_to_every_question():
    guide = _render_guide(tool="true", relay="true")
    assert "Für **jede** Rückfrage an den Nutzer" in guide
    assert "Plain-Text-/Relay-Fallback" in guide


def test_ask_user_default_rule_is_referenced_by_guide():
    assert "ask-user-default" in SOURCE
