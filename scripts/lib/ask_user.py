"""Provider-neutral ask-user question contract (#1113, IC-6).

Pure functions only: no I/O, no provider names, stdlib only.

The character limits are DESIGN DECISIONS (context budget), not native
tool limits: ``HEADER_MAX = 12`` mirrors the most conservative verified
native header limit (Claude 12, Gemini 16), while ``QUESTION_MAX``,
``LABEL_MAX`` and ``DESCRIPTION_MAX`` bound the context cost of a single
question. Native option limits are handled separately through
``ASK_USER_MAX_OPTIONS`` (``min(MAX_OPTIONS, provider max_options)``).
"""
from __future__ import annotations

from typing import Any

HEADER_MAX = 12
QUESTION_MAX = 500
LABEL_MAX = 80
DESCRIPTION_MAX = 200
MIN_OPTIONS = 2
MAX_OPTIONS = 5


def _trim(value: Any) -> str:
    """Trimmed text for string values; empty string for anything else."""
    return value.strip() if isinstance(value, str) else ""


def normalize(question: dict) -> dict:
    """Return the canonical question object with defaults filled in.

    Defaults: ``abort=True``, ``multi_select=False``,
    ``allow_free_text=False``, ``recommended=None``. Strings are trimmed.

    Raises:
        ValueError: when the core is invalid (``header`` or ``question``
            missing/empty).
    """
    if not isinstance(question, dict):
        raise ValueError("question must be an object")
    header = _trim(question.get("header"))
    text = _trim(question.get("question"))
    if not header or not text:
        raise ValueError("header and question are required")

    options = []
    for option in question.get("options") or []:
        if isinstance(option, str):
            option = {"label": option}
        if not isinstance(option, dict):
            continue
        options.append({
            "label": _trim(option.get("label")),
            "description": _trim(option.get("description")),
        })

    return {
        "header": header,
        "question": text,
        "options": options,
        "recommended": question.get("recommended"),
        "abort": question.get("abort", True),
        "multi_select": question.get("multi_select", False),
        "allow_free_text": question.get("allow_free_text", False),
    }


def validate(question: dict) -> list[str]:
    """Return the contract violations of ``question``.

    An empty list means the object is valid. Limits: ``header`` required
    and 1..``HEADER_MAX``; ``question`` 1..``QUESTION_MAX``;
    ``MIN_OPTIONS``..``MAX_OPTIONS`` options with ``label``
    1..``LABEL_MAX`` and ``description`` 0..``DESCRIPTION_MAX``;
    ``recommended`` is a 1-based index into the options or ``None``;
    ``abort``, ``multi_select`` and ``allow_free_text`` are booleans; and
    exactly one question per gate is allowed.
    """
    if not isinstance(question, dict):
        return ["question must be an object"]
    errors: list[str] = []

    header = _trim(question.get("header"))
    if not header:
        errors.append("header is required")
    elif len(header) > HEADER_MAX:
        errors.append(f"header must be at most {HEADER_MAX} characters")

    text = question.get("question")
    if not isinstance(text, str) or not text.strip():
        errors.append("question is required")
    elif len(text.strip()) > QUESTION_MAX:
        errors.append(f"question must be at most {QUESTION_MAX} characters")

    options = question.get("options")
    if not isinstance(options, list) or not (
        MIN_OPTIONS <= len(options) <= MAX_OPTIONS
    ):
        errors.append(
            f"options must contain {MIN_OPTIONS} to {MAX_OPTIONS} entries"
        )
    else:
        for index, option in enumerate(options, start=1):
            if not isinstance(option, dict):
                errors.append(f"option {index}: must be an object")
                continue
            label = _trim(option.get("label"))
            if not label:
                errors.append(f"option {index}: label is required")
            elif len(label) > LABEL_MAX:
                errors.append(
                    f"option {index}: label must be at most "
                    f"{LABEL_MAX} characters"
                )
            description = option.get("description", "")
            if not isinstance(description, str):
                errors.append(f"option {index}: description must be a string")
            elif len(description.strip()) > DESCRIPTION_MAX:
                errors.append(
                    f"option {index}: description must be at most "
                    f"{DESCRIPTION_MAX} characters"
                )

    recommended = question.get("recommended")
    if recommended is not None:
        if isinstance(recommended, bool) or not isinstance(recommended, int):
            errors.append("recommended must be a 1-based index or null")
        elif isinstance(options, list) and not (
            1 <= recommended <= len(options)
        ):
            errors.append("recommended must be a 1-based index into options")

    if not isinstance(question.get("abort", True), bool):
        errors.append("abort must be a boolean")
    for key in ("multi_select", "allow_free_text"):
        if not isinstance(question.get(key, False), bool):
            errors.append(f"{key} must be a boolean")

    questions = question.get("questions")
    if questions is not None and (
        not isinstance(questions, list) or len(questions) != 1
    ):
        errors.append("exactly one question per gate is allowed")

    return errors
