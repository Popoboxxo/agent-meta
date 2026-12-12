"""Relay/prose formats and native result classification (#1113, IC-4/IC-6).

Covers ``render_relay_block``, ``render_prose`` and ``parse_relay_block``
of SPEC-ask-user-tool-2026-12-11: the fenced relay format (D5), the
LAST-RESORT prose format, and the parser contract (one block, required
header/question, 2-5 options, 1-based recommendation, masked content).
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import ask_user


def _question(**overrides):
    question = {
        "header": "Deploy",
        "question": "Which environment should the deployment target?",
        "options": [
            {"label": "Staging", "description": "Deploy to staging first"},
            {"label": "Production", "description": "Deploy to production"},
        ],
        "recommended": 1,
        "abort": True,
    }
    question.update(overrides)
    return question


# --- render ------------------------------------------------------------------

def test_render_relay_block_is_fenced_and_complete():
    block = ask_user.render_relay_block(_question())

    assert block == (
        "```ask-user\n"
        "header: Deploy\n"
        "question: Which environment should the deployment target?\n"
        "option 1: Staging :: Deploy to staging first\n"
        "option 2: Production :: Deploy to production\n"
        "recommended: 1\n"
        "multi_select: false\n"
        "allow_free_text: false\n"
        "abort: true\n"
        "```\n"
    )
    assert "HANDOFF_STATE" not in block
    assert "recommended:" not in ask_user.render_relay_block(
        _question(recommended=None))


def test_render_relay_block_masks_content():
    block = ask_user.render_relay_block(_question(
        question="Use `prod`\nnow",
        options=[
            {"label": "A `x`", "description": "first\nline"},
            {"label": "B", "description": ""},
        ],
        recommended=None,
    ))

    assert "question: Use 'prod' now\n" in block
    assert "option 1: A 'x' :: first line\n" in block


def test_render_prose_has_last_resort_label():
    prose = ask_user.render_prose(_question())
    lines = prose.splitlines()

    assert lines[0] == "[ASK-USER — LAST RESORT: kein Antwortkanal verfügbar]"
    assert "Kurzthema: Deploy" in lines
    assert "Frage: Which environment should the deployment target?" in lines
    assert "1. Staging — Deploy to staging first" in lines
    assert "2. Production — Deploy to production" in lines
    assert "Empfohlen: 1" in lines
    assert lines[-1] == 'Antworte mit der Nummer oder "abbrechen".'
    assert "Empfohlen:" not in ask_user.render_prose(
        _question(recommended=None))


# --- parse -------------------------------------------------------------------

def test_parse_relay_block_valid_block():
    question = _question()

    assert ask_user.parse_relay_block(
        ask_user.render_relay_block(question)) == ask_user.normalize(question)
    assert ask_user.parse_relay_block(
        "Intro\n" + ask_user.render_relay_block(question) + "\nOutro"
    ) == ask_user.normalize(question)


def test_parse_relay_block_rejects_missing_header():
    block = ask_user.render_relay_block(_question())
    without_header = "\n".join(
        line for line in block.splitlines() if not line.startswith("header:")
    )

    assert ask_user.parse_relay_block(without_header + "\n```") is None
    assert ask_user.parse_relay_block(
        ask_user.render_relay_block(_question()).replace(
            "header: Deploy", "header: ")) is None


def test_parse_relay_block_rejects_option_count():
    one_option = ask_user.render_relay_block(_question(
        options=[{"label": "A", "description": ""}], recommended=None))

    assert ask_user.parse_relay_block(one_option) is None


def test_parse_relay_block_rejects_bad_recommended():
    block = ask_user.render_relay_block(_question())

    assert ask_user.parse_relay_block(
        block.replace("recommended: 1", "recommended: 3")) is None
    assert ask_user.parse_relay_block(
        block.replace("recommended: 1", "recommended: 0")) is None
    assert ask_user.parse_relay_block(
        block.replace("recommended: 1", "recommended: first")) is None


def test_parse_relay_block_rejects_second_block():
    block = ask_user.render_relay_block(_question())

    assert ask_user.parse_relay_block(block + block) is None


def test_parse_relay_block_masks_content():
    block = (
        "```ask-user\n"
        "header: Deploy\n"
        "question: Use `prod`\n"
        "  now\n"
        "option 1: A `x` :: first\n"
        "option 2: B :: second\n"
        "abort: true\n"
        "```\n"
    )
    parsed = ask_user.parse_relay_block(block)

    assert parsed is not None
    assert parsed["question"] == "Use 'prod' now"
    assert parsed["options"][0]["label"] == "A 'x'"
