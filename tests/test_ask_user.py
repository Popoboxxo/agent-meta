"""Unit tests for the pure ask-user question module (#1113, IC-6).

Covers ``normalize`` and ``validate`` of SPEC-ask-user-tool-2026-12-11:
the canonical MVP contract (header required and <= 12, question <= 500,
2-5 options with label/description limits, 1-based ``recommended`` or
null, boolean ``abort``) and exactly one question per gate.
"""
import sys
from pathlib import Path

import pytest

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


# --- normalize ---------------------------------------------------------------

def test_normalize_fills_defaults():
    normalized = ask_user.normalize({
        "header": "Deploy",
        "question": "Pick one",
        "options": [{"label": "A"}],
    })

    assert normalized["abort"] is True
    assert normalized["multi_select"] is False
    assert normalized["allow_free_text"] is False
    assert normalized["recommended"] is None
    assert normalized["options"] == [{"label": "A", "description": ""}]


def test_normalize_trims_strings():
    normalized = ask_user.normalize(_question(
        header="  Deploy  ",
        question="  Which environment?  ",
        options=[
            {"label": " Staging ", "description": " first "},
            {"label": " Prod ", "description": " second "},
        ],
    ))

    assert normalized["header"] == "Deploy"
    assert normalized["question"] == "Which environment?"
    assert normalized["options"] == [
        {"label": "Staging", "description": "first"},
        {"label": "Prod", "description": "second"},
    ]


def test_normalize_rejects_invalid_core():
    with pytest.raises(ValueError):
        ask_user.normalize({"question": "no header", "options": []})
    with pytest.raises(ValueError):
        ask_user.normalize({"header": "No question", "options": []})
    with pytest.raises(ValueError):
        ask_user.normalize({"header": "   ", "question": "   ", "options": []})


# --- validate ------------------------------------------------------------------

def test_validate_header_required_and_max_12():
    assert ask_user.validate(_question(header="123456789012")) == []
    assert ask_user.validate(_question(header="1234567890123")) != []
    assert any("header" in error for error in
               ask_user.validate(_question(header="")))
    assert any("header" in error for error in
               ask_user.validate(_question(header="   ")))


def test_validate_question_range():
    assert ask_user.validate(_question(question="x" * 500)) == []
    assert ask_user.validate(_question(question="x" * 501)) != []
    assert any("question" in error for error in
               ask_user.validate(_question(question="")))


def test_validate_options_2_to_5():
    one = [{"label": "A", "description": ""}]
    six = [{"label": f"Option {index}", "description": ""}
           for index in range(6)]

    assert ask_user.validate(_question(options=one, recommended=None)) != []
    assert ask_user.validate(_question(options=six, recommended=None)) != []
    assert ask_user.validate(_question(options=six[:2], recommended=None)) == []
    assert ask_user.validate(_question(options=six[:5], recommended=None)) == []


def test_validate_label_and_description_limits():
    label_80 = [{"label": "x" * 80, "description": ""},
                {"label": "B", "description": ""}]
    label_81 = [{"label": "x" * 81, "description": ""},
                {"label": "B", "description": ""}]
    description_200 = [{"label": "A", "description": "x" * 200},
                       {"label": "B", "description": ""}]
    description_201 = [{"label": "A", "description": "x" * 201},
                       {"label": "B", "description": ""}]

    assert ask_user.validate(_question(options=label_80, recommended=None)) == []
    assert ask_user.validate(_question(options=label_81, recommended=None)) != []
    assert ask_user.validate(
        _question(options=description_200, recommended=None)) == []
    assert ask_user.validate(
        _question(options=description_201, recommended=None)) != []


def test_validate_recommended_one_based_or_null():
    assert ask_user.validate(_question(recommended=None)) == []
    assert ask_user.validate(_question(recommended=1)) == []
    assert ask_user.validate(_question(recommended=2)) == []
    assert ask_user.validate(_question(recommended=0)) != []
    assert ask_user.validate(_question(recommended=3)) != []
    assert ask_user.validate(_question(recommended="1")) != []


def test_validate_abort_is_boolean():
    assert ask_user.validate(_question(abort=True)) == []
    assert ask_user.validate(_question(abort=False)) == []
    assert ask_user.validate(_question(abort="allowed")) != []


def test_validate_single_question_only():
    second = _question(header="Second")

    assert ask_user.validate(_question(questions=[_question(), second])) != []
    assert ask_user.validate(_question(question=["first", "second"])) != []


# --- classify_native_result ---------------------------------------------------

def test_classify_native_result_values():
    classify = ask_user.classify_native_result

    # ok = at least one non-empty answer
    assert classify({"answers": ["Staging"]}) == "ok"
    assert classify({"answer": "Staging"}) == "ok"
    # denied = permission/refusal
    assert classify({"status": "denied"}) == "denied"
    assert classify({"status": "refusal"}) == "denied"
    assert classify({"denied": True}) == "denied"
    # auto-dismissed = tool returned without an answer
    assert classify({}) == "auto-dismissed"
    assert classify({"answers": None}) == "auto-dismissed"
    # empty = answered without content, and None
    assert classify({"answers": []}) == "empty"
    assert classify({"answer": ""}) == "empty"
    assert classify(None) == "empty"
