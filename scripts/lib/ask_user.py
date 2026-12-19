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

import re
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
        TypeError: when ``question`` is not an object.
        ValueError: when the core is invalid (``header`` or ``question``
            missing/empty).
    """
    if not isinstance(question, dict):
        raise TypeError("question must be an object")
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


# --- relay and prose formats (IC-4) -----------------------------------------

_RELAY_FENCE = re.compile(r"```ask-user\s*\n(.*?)\n?```", re.DOTALL)
_OPTION_LINE = re.compile(r"^option\s+(\d+)\s*:\s*(.*)$")
_KEY_LINE = re.compile(r"^[a-z_]+$")
_BOOLEAN_FIELDS = ("multi_select", "allow_free_text", "abort")
_BLOCK_FIELDS = {"header", "question", "recommended", *_BOOLEAN_FIELDS}


def _mask_content(value: Any) -> str:
    """Collapse to one line and mask backticks so the fence cannot end early."""
    return " ".join(str(value).split()).replace("`", "'")


def _bool_text(value: Any) -> str:
    return "true" if value else "false"


def render_relay_block(question: dict) -> str:
    """Render the fenced ``ask-user`` relay block (exact IC-4 format).

    The block is text, not a tool call, and carries no ``HANDOFF_STATE``
    line: the report around it ends the turn with ``HANDOFF_STATE:
    waiting``. ``recommended:`` is omitted when no recommendation exists.
    """
    normalized = normalize(question)
    lines = [
        "```ask-user",
        f"header: {_mask_content(normalized['header'])}",
        f"question: {_mask_content(normalized['question'])}",
    ]
    for index, option in enumerate(normalized["options"], start=1):
        lines.append(
            f"option {index}: {_mask_content(option['label'])} :: "
            f"{_mask_content(option['description'])}"
        )
    if normalized["recommended"] is not None:
        lines.append(f"recommended: {normalized['recommended']}")
    for key in _BOOLEAN_FIELDS:
        lines.append(f"{key}: {_bool_text(normalized[key])}")
    lines.append("```")
    return "\n".join(lines) + "\n"


def render_prose(question: dict) -> str:
    """Render the LAST-RESORT prose question (exact IC-4 format)."""
    normalized = normalize(question)
    lines = [
        "[ASK-USER — LAST RESORT: kein Antwortkanal verfügbar]",
        f"Kurzthema: {_mask_content(normalized['header'])}",
        f"Frage: {_mask_content(normalized['question'])}",
    ]
    for index, option in enumerate(normalized["options"], start=1):
        line = f"{index}. {_mask_content(option['label'])}"
        description = _mask_content(option["description"])
        if description:
            line += f" — {description}"
        lines.append(line)
    if normalized["recommended"] is not None:
        lines.append(f"Empfohlen: {normalized['recommended']}")
    lines.append('Antworte mit der Nummer oder "abbrechen".')
    return "\n".join(lines) + "\n"


def parse_relay_block(text: str) -> dict | None:
    """Parse exactly one fenced ``ask-user`` block into a normalized object.

    Returns ``None`` when the text is invalid or ambiguous: no block or a
    second block, a missing/empty header or question, 1 or 6 options, a
    non-1-based ``recommended`` index, duplicate/unknown keys, non-boolean
    flags, or any other contract violation. Content lines are folded to
    one line and backticks are masked.
    """
    if not isinstance(text, str):
        return None
    blocks = _RELAY_FENCE.findall(text)
    if len(blocks) != 1:
        return None

    fields: dict[str, str] = {}
    options: list[dict[str, str]] = []
    last_key: str | None = None
    for raw_line in blocks[0].splitlines():
        line = raw_line.strip()
        if not line:
            continue
        option_match = _OPTION_LINE.match(line)
        if option_match:
            if int(option_match.group(1)) != len(options) + 1:
                return None
            label, _, description = option_match.group(2).partition("::")
            options.append({
                "label": _mask_content(label),
                "description": _mask_content(description),
            })
            last_key = None
            continue
        key, separator, value = line.partition(":")
        key = key.strip()
        if separator and _KEY_LINE.match(key):
            if key in fields:
                return None
            fields[key] = value.strip()
            last_key = key
        elif last_key is not None:
            fields[last_key] = f"{fields[last_key]} {line}".strip()
        else:
            return None

    if set(fields) - _BLOCK_FIELDS:
        return None
    question: dict[str, Any] = {
        "header": _mask_content(fields.get("header", "")),
        "question": _mask_content(fields.get("question", "")),
        "options": options,
        "recommended": None,
    }
    if "recommended" in fields:
        try:
            question["recommended"] = int(fields["recommended"])
        except ValueError:
            return None
    for key in _BOOLEAN_FIELDS:
        if key not in fields:
            continue
        value = fields[key].lower()
        if value not in ("true", "false"):
            return None
        question[key] = value == "true"
    try:
        normalized = normalize(question)
    except ValueError:
        return None
    return normalized if not validate(normalized) else None


# --- native result classification ------------------------------------------

_DENIED_VALUES = frozenset({
    "denied", "deny", "permission", "permission_denied",
    "refused", "refusal", "rejected",
})


def classify_native_result(result: dict | None) -> str:
    """Classify a native ask-tool result as ``ok``/``denied``/``auto-dismissed``/``empty``.

    - ``ok``: at least one non-empty answer.
    - ``denied``: permission or refusal (``status``/``behavior``/
      ``decision`` names denial, or ``denied: True``).
    - ``auto-dismissed``: the tool returned without any answer (no
      ``answer(s)`` key, or ``answers: None``).
    - ``empty``: answered without content (empty answer list/string) and
      ``None``.

    Only ``ok`` counts as an answer; every other value leads to exactly
    one degradation (no retry, no wait, no invented answer).
    """
    if not isinstance(result, dict):
        return "empty"
    for key in ("status", "behavior", "decision"):
        value = result.get(key)
        if isinstance(value, str) and value.strip().lower() in _DENIED_VALUES:
            return "denied"
    if result.get("denied") is True:
        return "denied"
    if "answers" in result:
        answers = result["answers"]
    elif "answer" in result:
        answers = result["answer"]
    else:
        return "auto-dismissed"
    if answers is None:
        return "auto-dismissed"
    if isinstance(answers, str):
        answers = [answers]
    elif isinstance(answers, dict):
        # A mapping carries the answers in its values; iterating the mapping
        # itself would classify its keys as answers.
        answers = list(answers.values())
    elif not isinstance(answers, (list, tuple)):
        # Non-iterable payload (number/bool/object): nothing to inspect.
        return "empty"
    for answer in answers:
        if isinstance(answer, str) and answer.strip():
            return "ok"
        if isinstance(answer, dict) and any(
            isinstance(value, str) and value.strip()
            for value in answer.values()
        ):
            return "ok"
    return "empty"
