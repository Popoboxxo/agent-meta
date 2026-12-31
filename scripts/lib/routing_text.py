"""Text rules of intent routing: what may reach a routing line (IC-7), trigger overlap (IC-9).

Split out of :mod:`routing_manifest` to keep both modules within the line limit.
"""
from __future__ import annotations

import json
import re
import unicodedata

_FORBIDDEN_CATEGORIES = ("Cc", "Cf", "Zl", "Zp")
_FORBIDDEN_CHARACTERS = "|`<>{}"


def _shown(value: object) -> str:
    """Escaped, shortened form of a value for messages."""
    return f"{value!r:.80}"


def text_problem(text: str, *, allow_semicolon: bool = False) -> str | None:
    """Return why ``text`` must not reach a routing line (IC-7), else ``None``."""
    if not text.strip():
        return "must not be empty"
    if text != text.strip():
        return f"{_shown(text)} has leading or trailing whitespace"
    forbidden = _FORBIDDEN_CHARACTERS + ("" if allow_semicolon else ";")
    for char in text:
        if char in forbidden or unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return f"{_shown(text)} contains the forbidden character {char!r}"
    return None


def _bounded_text_problem(
    value: object, low: int, high: int, *, allow_semicolon: bool = False
) -> str | None:
    if not isinstance(value, str):
        return f"expected text, got {_shown(value)}"
    problem = text_problem(value, allow_semicolon=allow_semicolon)
    if problem is None and not low <= len(value) <= high:
        return f"{_shown(value)} must have {low}-{high} characters"
    return problem


def _yaml_list(values: list) -> str:
    """Flow list that pastes into YAML unchanged."""
    dumped = json.dumps([str(value) for value in values], ensure_ascii=False)
    # JSON leaves these raw, YAML rejects or folds them.
    return re.sub("[\x7f-\x9f\u2028\u2029]", lambda m: f"\\u{ord(m[0]):04x}", dumped)


# ---------------------------------------------------------------------------
# Trigger comparison (IC-9)
# ---------------------------------------------------------------------------

def _words(text: str) -> list[str]:
    words = []
    for word in re.split(r"[\s/-]+", text.casefold()):
        punctuation = "".join(c for c in word if unicodedata.category(c).startswith("P"))
        words.append(word.strip(punctuation) if punctuation else word)
    return [word for word in words if word]


def _contains_run(outer: list[str], inner: list[str]) -> bool:
    return bool(inner) and any(
        outer[start:start + len(inner)] == inner for start in range(len(outer)))


def match_triggers(left: str, right: str) -> str | None:
    """Return the strongest overlap: ``"exact"``, ``"token"``, ``"substring"``, ``None``."""
    if left.casefold() == right.casefold():
        return "exact"
    a, b = _words(left), _words(right)
    if _contains_run(a, b) or _contains_run(b, a):
        return "token"
    if any((len(x) >= 4 and x in y) or (len(y) >= 4 and y in x) for x in a for y in b):
        return "substring"
    return None
