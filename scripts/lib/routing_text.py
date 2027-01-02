"""Text rules of intent routing: what may reach a routing line (IC-7), trigger overlap (IC-9).

Split out of :mod:`routing_manifest` to keep both modules within the line limit.
"""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any

_FORBIDDEN_CATEGORIES = ("Cc", "Cf", "Zl", "Zp")
_FORBIDDEN_CHARACTERS = "|`<>{}"


def _escape_control(text: str) -> str:
    """Escape control/format characters so a message stays printable."""
    return "".join(
        f"\\u{ord(char):04x}" if unicodedata.category(char) in _FORBIDDEN_CATEGORIES else char
        for char in text)


def _clean_key(value: object) -> str:
    """A role/field key for message paths, control characters escaped."""
    return _escape_control(str(value))


def _shown(value: object) -> str:
    """Escaped, shortened form of a value for messages."""
    return f"{value!r:.80}"


def _message(code: str, source: str, path: str, text: str) -> str:
    line = f"{code}: {_clean_key(source)}: {_clean_key(path)}: {text}"
    # one line per finding; control characters never reach the log raw
    return "\\n".join(_escape_control(part) for part in line.splitlines())


def _join(path: str, field: str) -> str:
    return f"{path}.{field}" if field else path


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


def _not_for_problem(value: object) -> str | None:
    if not isinstance(value, list) or len(value) > 3:
        return f"expected a list of at most 3 cases, got {_shown(value)}"
    for case in value:
        if not isinstance(case, Mapping) or not {"when"} <= set(case) <= {"when", "delegate_to"}:
            return f"every case needs 'when' and may have 'delegate_to', got {_shown(case)}"
        problem = _bounded_text_problem(case["when"], 2, 60)
        if problem is None and "delegate_to" in case and not isinstance(case["delegate_to"], str):
            problem = f"delegate_to: expected a role or pipeline:<name>, got {_shown(case['delegate_to'])}"
        if problem:
            return problem
    return None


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


def trigger_hits(text: str, triggers: Iterable[str]) -> list[str]:
    """Triggers that occur in *text* as a whole word run, in the given order."""
    words = _words(text)
    return [trigger for trigger in triggers if _contains_run(words, _words(trigger))]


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


def find_not_for_cycles(
    entries: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[tuple[str, ...]]:
    """Role chains that hand the same case back to their start (IC-6)."""
    cycles: set[tuple[str, ...]] = set()

    def walk(role: str, case: str | None, trail: tuple[str, ...]) -> None:
        for item in entries.get(role, ()):
            when = item.get("when") if isinstance(item, Mapping) else None
            target = item.get("delegate_to") if isinstance(item, Mapping) else None
            if not isinstance(when, str) or not isinstance(target, str) or not target:
                continue
            if case is not None and match_triggers(case, when) not in ("exact", "token"):
                continue
            if target == trail[0]:
                pivot = trail.index(min(trail))
                cycles.add(trail[pivot:] + trail[:pivot])
            elif target not in trail:
                walk(target, when, (*trail, target))

    for role in sorted(entries):
        walk(role, None, (role,))
    return sorted(cycles)


def not_for_delegate_findings(
    cases: Sequence[Mapping[str, Any]], known_targets: Collection[str]
) -> list[tuple[str, str, str]]:
    """Findings for ``delegate_to`` targets outside ``known_targets`` (IC-6)."""
    findings = []
    for case in cases:
        target = case.get("delegate_to")
        if target is not None and target not in known_targets:
            nearest = difflib.get_close_matches(
                str(target), sorted(known_targets), n=1, cutoff=0.6)
            hint = f", did you mean '{nearest[0]}'?" if nearest else ""
            findings.append(("not_for", "routing.unknown-delegate",
                             f"unknown delegate {_shown(target)}{hint}"))
    return findings


def _not_for_location(label: str) -> tuple[str, str]:
    """``(source, collection path)`` of one ``role.not_for`` source label."""
    if label == "project":
        return "project", "project-roles"
    if label == "override":
        return "override", "routing-overrides.roles"
    if label.startswith("skill:"):
        return label, f"skills.{_clean_key(label.split(':', 1)[1])}.routing.roles"
    return label, "roles"


def not_for_path(source: str, role: str) -> str:
    """Path of a role's ``not_for`` field for one source label."""
    if source == "project":
        return f"project-roles.{role}.routing.not_for"
    if source.startswith("skill:"):
        return f"skills.{source.split(':', 1)[1]}.routing.roles.{role}.not_for"
    if source == "framework" or source.startswith("framework,"):
        return f"roles.{role}.not_for"
    return f"routing-overrides.roles.{role}.not_for"


def not_for_cycle_messages(
    entries: Mapping[str, Sequence[Mapping[str, Any]]], sources: Mapping[str, str]
) -> list[str]:
    """Messages for ``not_for`` cycles on the final state (IC-6).

    Source and path come from the actual ``sources`` entries of the roles in
    the cycle, so a cycle over a project role or skill names that source.
    """
    messages = []
    for cycle in find_not_for_cycles(entries):
        labels = sorted({
            label for label in (sources.get(f"{role}.not_for", "framework")
                                for role in cycle) if label})
        locations = []
        for label in labels:
            for part in label.split(", "):
                if part not in [item[0] for item in locations]:
                    locations.append(_not_for_location(part))
        source = ", ".join(label for label, _path in locations)
        path = ", ".join(sorted({path for _label, path in locations}))
        roles = " -> ".join(_clean_key(role) for role in cycle)
        text = f"not_for chain returns to its start for the same case: {roles}"
        messages.append(_message("routing.not-for-cycle", source, path, text))
    return messages


def deprecated_config_keys(
    config: Mapping[str, Any], grace_hint: str = ""
) -> list[tuple[str, str]]:
    """Legacy config keys and the text to show for each (never aborts a save).

    ``routing.roles.<role>.size_class`` is the old location of the size class;
    ``routing-overrides.roles.<role>.size_class`` wins over it.
    """
    keys: list[tuple[str, str]] = []
    admin = config.get("admin-ui")
    if isinstance(admin, Mapping) and "auto-sync-on-save" in admin:
        keys.append(("admin-ui.auto-sync-on-save", f"has no effect, remove it{grace_hint}"))
    routing = config.get("routing")
    roles = routing.get("roles") if isinstance(routing, Mapping) else None
    for role, entry in (roles if isinstance(roles, Mapping) else {}).items():
        if isinstance(role, str) and isinstance(entry, Mapping) \
                and entry.get("size_class") is not None:
            keys.append((f"routing.roles.{role}.size_class",
                         f"deprecated, use routing-overrides.roles.{role}.size_class"))
    return keys
