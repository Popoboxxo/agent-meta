"""Specialist selections and path groups: validation (IC-12).

Pure module: it never reads files and never raises on malformed input. Stage 6a
only validates and exposes the data through the routing model; selection
evaluation and rendering follow in the next task.
"""
from __future__ import annotations

import difflib
import re
from collections.abc import Collection, Mapping
from typing import Any

from .path_glob import glob_error
from .routing_text import _bounded_text_problem, _join, _message, _shown

_INVALID = "routing.invalid-entry"
_NOT_ALLOWED = "routing.field-not-allowed"
_UNKNOWN_ROLE = "routing.unknown-role"

_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
_SELECTION_FIELDS = ("pick", "rules", "matrix", "fallback")
_RULE_FIELDS = ("id", "paths", "path-groups", "sizes", "complexity", "when", "roles")
_CONDITIONS = ("paths", "path-groups", "sizes", "when")
_SIZES = ("S", "M", "L", "XL")
_MAX_RULES = 20
_MAX_PATTERNS = 10
_MAX_GROUP_PATTERNS = 25
_MAX_ROLES = 5


def _valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(_ID_RE.fullmatch(value))


def _path_group_findings(path_groups: object, source: str) -> list[str]:
    if not isinstance(path_groups, Mapping):
        return [_message(_INVALID, source, "path-groups",
                         f"expected a mapping, got {_shown(path_groups)}")]
    findings = []
    for name in sorted(path_groups, key=str):
        base = f"path-groups.{name}"
        if not _valid_id(name):
            findings.append(_message(
                _INVALID, source, base,
                f"name must use lowercase letters, digits and '-', got {_shown(name)}"))
            continue
        patterns = path_groups[name]
        if not isinstance(patterns, list) or not 1 <= len(patterns) <= _MAX_GROUP_PATTERNS:
            findings.append(_message(
                _INVALID, source, base,
                f"expected 1-{_MAX_GROUP_PATTERNS} patterns, got {_shown(patterns)}"))
            continue
        for index, pattern in enumerate(patterns):
            problem = glob_error(pattern, groups=True)
            if problem:
                findings.append(_message(
                    _INVALID, source, f"{base}[{index}]", problem))
    return findings


def _paths_problem(value: object) -> str | None:
    if not isinstance(value, list) or not 1 <= len(value) <= _MAX_PATTERNS:
        return f"expected 1-{_MAX_PATTERNS} patterns, got {_shown(value)}"
    for pattern in value:
        problem = glob_error(pattern, groups=True)
        if problem:
            return f"{_shown(pattern)}: {problem}"
    return None


def _path_groups_problem(value: object, groups: Mapping) -> str | None:
    if not isinstance(value, list) or not value:
        return f"expected a list of path group names, got {_shown(value)}"
    for name in value:
        if not isinstance(name, str) or name not in groups:
            return f"unknown path group {_shown(name)}"
    return None


def _sizes_problem(value: object) -> str | None:
    if (not isinstance(value, list) or not value
            or not all(isinstance(size, str) and size in _SIZES for size in value)):
        return f"expected a list of {', '.join(_SIZES)}, got {_shown(value)}"
    return None


def _roles_findings(value: object, rule_path: str, known_roles: Collection[str],
                    source: str) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= _MAX_ROLES:
        return [_message(_INVALID, source, _join(rule_path, "roles"),
                         f"expected 1-{_MAX_ROLES} roles, got {_shown(value)}")]
    known = sorted(str(role) for role in known_roles)
    findings = []
    for role in value:
        if not isinstance(role, str):
            findings.append(_message(_INVALID, source, _join(rule_path, "roles"),
                                     f"expected a role name, got {_shown(role)}"))
        elif role == "orchestrator":
            findings.append(_message(_INVALID, source, _join(rule_path, "roles"),
                                     "the orchestrator is never a selection role"))
        elif role not in known_roles:
            nearest = difflib.get_close_matches(role, known, n=1, cutoff=0.6)
            hint = f", did you mean '{nearest[0]}'?" if nearest else ""
            findings.append(_message(_UNKNOWN_ROLE, source, _join(rule_path, "roles"),
                                     f"unknown role {_shown(role)}{hint}"))
    return findings


def _rule_findings(rule: object, rule_path: str, pick: object, known_roles: Collection[str],
                   groups: Mapping, seen: set, source: str) -> list[str]:
    if not isinstance(rule, Mapping):
        return [_message(_INVALID, source, rule_path,
                         f"expected a mapping, got {_shown(rule)}")]
    findings = []
    for key in sorted(rule, key=str):
        if key not in _RULE_FIELDS:
            findings.append(_message(
                _NOT_ALLOWED, source, _join(rule_path, str(key)),
                f"field is unknown or not allowed here; allowed: {', '.join(_RULE_FIELDS)}"))
    rule_id = rule.get("id")
    if not _valid_id(rule_id):
        findings.append(_message(
            _INVALID, source, _join(rule_path, "id"),
            f"id is required and must use lowercase letters, digits and '-', got {_shown(rule_id)}"))
    elif rule_id in seen:
        findings.append(_message(
            _INVALID, source, _join(rule_path, "id"),
            f"duplicate id {_shown(rule_id)} in selection"))
    else:
        seen.add(rule_id)

    if "paths" in rule:
        problem = _paths_problem(rule["paths"])
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "paths"), problem))
    if "path-groups" in rule:
        problem = _path_groups_problem(rule["path-groups"], groups)
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "path-groups"), problem))
    if "sizes" in rule:
        problem = _sizes_problem(rule["sizes"])
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "sizes"), problem))
    if "complexity" in rule:
        if pick != "one":
            findings.append(_message(
                _INVALID, source, _join(rule_path, "complexity"),
                "only allowed with pick: one"))
        else:
            classes = rule["complexity"]
            if (not isinstance(classes, list) or not classes
                    or not all(isinstance(item, str) and item for item in classes)):
                findings.append(_message(
                    _INVALID, source, _join(rule_path, "complexity"),
                    f"expected a list of complexity classes, got {_shown(classes)}"))
    if "when" in rule:
        problem = _bounded_text_problem(rule["when"], 2, 60)
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "when"), problem))
    if "roles" in rule:
        findings.extend(_roles_findings(rule["roles"], rule_path, known_roles, source))
    else:
        findings.append(_message(_INVALID, source, _join(rule_path, "roles"),
                                 "is required, expected 1-5 roles"))
    if not any(key in rule for key in _CONDITIONS):
        findings.append(_message(
            _INVALID, source, rule_path,
            "needs at least one condition: paths, path-groups, sizes or when"))
    return findings


def _selection_findings(entry: object, sel_path: str, known_roles: Collection[str],
                        groups: Mapping, source: str) -> list[str]:
    if not isinstance(entry, Mapping):
        return [_message(_INVALID, source, sel_path, f"expected a mapping, got {_shown(entry)}")]
    findings = []
    for key in sorted(entry, key=str):
        if key not in _SELECTION_FIELDS:
            findings.append(_message(
                _NOT_ALLOWED, source, _join(sel_path, str(key)),
                f"field is unknown or not allowed here; allowed: {', '.join(_SELECTION_FIELDS)}"))
    pick = entry.get("pick")
    if pick is None:
        findings.append(_message(_INVALID, source, _join(sel_path, "pick"),
                                 "is required, expected 'all' or 'one'"))
    elif pick == "one":
        findings.append(_message(_INVALID, source, _join(sel_path, "pick"),
                                 "pick: one is not supported until stage 6b"))
    elif pick != "all":
        findings.append(_message(_INVALID, source, _join(sel_path, "pick"),
                                 f"expected 'all' or 'one', got {_shown(pick)}"))
    for key in ("matrix", "fallback"):
        if key not in entry:
            continue
        if source != "framework":
            findings.append(_message(
                _NOT_ALLOWED, source, _join(sel_path, key),
                "only allowed in the framework manifest"))
        elif pick != "one":
            findings.append(_message(
                _INVALID, source, _join(sel_path, key),
                "only allowed with pick: one"))
    rules = entry.get("rules")
    if not isinstance(rules, list):
        findings.append(_message(_INVALID, source, _join(sel_path, "rules"),
                                 f"expected a list, got {_shown(rules)}"))
        return findings
    if len(rules) > _MAX_RULES:
        findings.append(_message(
            _INVALID, source, _join(sel_path, "rules"),
            f"at most {_MAX_RULES} rules per selection and source, got {len(rules)}"))
    seen: set = set()
    for index, rule in enumerate(rules):
        rule_path = f"{_join(sel_path, 'rules')}[{index}]"
        findings.extend(_rule_findings(rule, rule_path, pick, known_roles, groups, seen, source))
    return findings


def selection_findings(selections: object, path_groups: object, *, known_roles: Collection[str],
                       source: str, path: str) -> list[str]:
    """Validate selections and path groups (IC-12) for one source.

    Returns formatted findings (empty list = valid).
    """
    findings = _path_group_findings(path_groups, source)
    groups = path_groups if isinstance(path_groups, Mapping) else {}
    if not isinstance(selections, Mapping):
        findings.append(_message(_INVALID, source, path,
                                 f"expected a mapping, got {_shown(selections)}"))
        return findings
    for name in sorted(selections, key=str):
        sel_path = _join(path, str(name))
        if not _valid_id(name):
            findings.append(_message(
                _INVALID, source, sel_path,
                f"name must use lowercase letters, digits and '-', got {_shown(name)}"))
            continue
        findings.extend(_selection_findings(
            selections[name], sel_path, known_roles, groups, source))
    return findings


def model_selections(raw: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Normalized copy of the framework selections; every rule carries ``source``."""
    normalized: dict[str, dict[str, Any]] = {}
    for name, entry in raw.items():
        if not isinstance(name, str) or not isinstance(entry, Mapping):
            continue
        rules = entry.get("rules")
        if not isinstance(rules, list):
            continue
        copied = {
            key: value for key, value in entry.items()
            if isinstance(key, str) and key != "rules"
        }
        copied["rules"] = [
            {**dict(rule), "source": "framework"} if isinstance(rule, Mapping) else rule
            for rule in rules
        ]
        normalized[name] = copied
    return normalized


def model_path_groups(raw: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
    """Normalized copy of the framework path groups (tuples of patterns)."""
    groups: dict[str, tuple[str, ...]] = {}
    for name, patterns in raw.items():
        if isinstance(name, str) and isinstance(patterns, list):
            groups[name] = tuple(pattern for pattern in patterns if isinstance(pattern, str))
    return groups
