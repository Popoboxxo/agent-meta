"""Specialist selections and path groups: validation, evaluation, rendering (IC-12).

Pure module: it never reads files and never raises on malformed input. It
validates selections, evaluates them by changed file paths and renders the
``_selections.md`` usage file for the orchestrator.
"""
from __future__ import annotations

import difflib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .path_glob import glob_error, matches_glob
from .routing_complexity import is_raised
from .routing_text import _bounded_text_problem, _join, _message, _shown
from .tier_mapping import clamp_tier_to_range, resolve_bracket, tier_rank

_INVALID = "routing.invalid-entry"
_NOT_ALLOWED = "routing.field-not-allowed"
_UNKNOWN_ROLE = "routing.unknown-role"

_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
IMPLEMENT = "implement"
_SELECTION_FIELDS = ("pick", "rules", "matrix", "fallback")
_RULE_FIELDS = ("id", "paths", "path-groups", "sizes", "complexity", "when", "roles")
_CONDITIONS = ("paths", "path-groups", "sizes", "when")
_SINGLE_CONDITIONS = ("paths", "path-groups", "when")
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


def _has_literal(pattern: str) -> bool:
    return any(char.isalnum() for char in re.sub(r"\[[^\]]*\]", "", pattern))


def _role_name_problem(role: object, known_roles: Collection[str]) -> str | None:
    if not isinstance(role, str):
        return f"expected a role name, got {_shown(role)}"
    if role == "orchestrator":
        return "the orchestrator is never a selection role"
    if role not in known_roles:
        nearest = difflib.get_close_matches(role, sorted(str(r) for r in known_roles),
                                            n=1, cutoff=0.6)
        hint = f", did you mean '{nearest[0]}'?" if nearest else ""
        return f"unknown role {_shown(role)}{hint}"
    return None


def _role_finding(problem: str, source: str, path: str) -> str:
    code = _INVALID if problem.startswith("expected") else _UNKNOWN_ROLE
    return _message(code, source, path, problem)


def _matrix_findings(matrix: object, sel_path: str, known_roles: Collection[str],
                     levels: Collection[str], source: str) -> list[str]:
    path = _join(sel_path, "matrix")
    if not isinstance(matrix, Mapping):
        return [_message(_INVALID, source, path,
                         f"expected a mapping of sizes to classes, got {_shown(matrix)}")]
    findings = []
    if set(matrix) != set(_SIZES) or len(matrix) != len(_SIZES):
        findings.append(_message(
            _INVALID, source, path,
            f"expected exactly the sizes {', '.join(_SIZES)}, got {_shown(sorted(matrix, key=str))}"))
    expected = set(levels)
    for size in sorted(matrix, key=str):
        row_path = _join(path, str(size))
        row = matrix[size]
        if not isinstance(row, Mapping):
            findings.append(_message(_INVALID, source, row_path,
                                     f"expected a mapping of classes to roles, got {_shown(row)}"))
            continue
        if set(row) != expected or len(row) != len(expected):
            findings.append(_message(
                _INVALID, source, row_path,
                f"expected exactly the classes {', '.join(map(str, levels))}, "
                f"got {_shown(sorted(row, key=str))}"))
        for level in sorted(row, key=str):
            problem = _role_name_problem(row[level], known_roles)
            if problem:
                findings.append(_role_finding(problem, source, _join(row_path, str(level))))
    return findings


def _fallback_findings(fallback: object, sel_path: str, known_roles: Collection[str],
                       source: str) -> list[str]:
    path = _join(sel_path, "fallback")
    if not isinstance(fallback, Mapping):
        return [_message(_INVALID, source, path,
                         f"expected a mapping of roles, got {_shown(fallback)}")]
    findings = []
    for role in sorted(fallback, key=str):
        role_path = _join(path, str(role))
        for value in (role, fallback[role]):
            problem = _role_name_problem(value, known_roles)
            if problem:
                findings.append(_role_finding(problem, source, role_path))
    return findings


def _rule_findings(rule: object, rule_path: str, pick: object, known_roles: Collection[str],
                   groups: Mapping, seen: set, source: str,
                   levels: Collection[str] = ()) -> list[str]:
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

    skill_single = pick == "one" and source.startswith("skill:")
    if skill_single:
        if "paths" not in rule:
            findings.append(_message(
                _INVALID, source, _join(rule_path, "paths"),
                "a skill rule with pick: one needs paths"))
        for field in ("path-groups", "when"):
            if field in rule:
                findings.append(_message(
                    _NOT_ALLOWED, source, _join(rule_path, field),
                    "a skill rule with pick: one may only use paths as condition"))
    if pick == "one" and source.startswith("plugin"):
        findings.append(_message(
            _NOT_ALLOWED, source, rule_path,
            "a plugin may only add rules to a selection with pick: all"))
    if "paths" in rule:
        problem = _paths_problem(rule["paths"])
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "paths"), problem))
        elif skill_single:
            for pattern in rule["paths"]:
                if isinstance(pattern, str) and not _has_literal(pattern):
                    findings.append(_message(
                        _INVALID, source, _join(rule_path, "paths"),
                        f"pattern {_shown(pattern)} needs a letter or digit outside *?[]"))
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
            else:
                unknown = [item for item in classes if item not in levels]
                if unknown:
                    findings.append(_message(
                        _INVALID, source, _join(rule_path, "complexity"),
                        f"unknown complexity class(es) {_shown(unknown)}; "
                        f"known: {', '.join(map(str, levels))}"))
    if "when" in rule:
        problem = _bounded_text_problem(rule["when"], 2, 60)
        if problem:
            findings.append(_message(_INVALID, source, _join(rule_path, "when"), problem))
    if "roles" in rule:
        findings.extend(_roles_findings(rule["roles"], rule_path, known_roles, source))
    else:
        findings.append(_message(_INVALID, source, _join(rule_path, "roles"),
                                 "is required, expected 1-5 roles"))
    conditions = _SINGLE_CONDITIONS if pick == "one" else _CONDITIONS
    if not any(key in rule for key in conditions):
        findings.append(_message(
            _INVALID, source, rule_path,
            f"needs at least one condition: {', '.join(conditions[:-1])} or {conditions[-1]}"))
    return findings


def _selection_findings(entry: object, sel_path: str, known_roles: Collection[str],
                        groups: Mapping, source: str, levels: Collection[str] = (),
                        pick_hint: str | None = None) -> list[str]:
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
        pick = pick_hint
    if pick is None:
        findings.append(_message(_INVALID, source, _join(sel_path, "pick"),
                                 "is required, expected 'all' or 'one'"))
    elif pick not in ("all", "one"):
        findings.append(_message(_INVALID, source, _join(sel_path, "pick"),
                                 f"expected 'all' or 'one', got {_shown(pick)}"))
    disallowed = set()
    for key in ("matrix", "fallback"):
        if key not in entry:
            continue
        if source != "framework":
            disallowed.add(key)
            findings.append(_message(
                _NOT_ALLOWED, source, _join(sel_path, key),
                "only allowed in the framework manifest"))
        elif pick != "one":
            disallowed.add(key)
            findings.append(_message(
                _INVALID, source, _join(sel_path, key),
                "only allowed with pick: one"))
    if pick == "one" and source == "framework":
        if "matrix" in entry and "matrix" not in disallowed:
            findings.extend(_matrix_findings(entry["matrix"], sel_path, known_roles,
                                             levels, source))
        if "fallback" in entry and "fallback" not in disallowed:
            findings.extend(_fallback_findings(entry["fallback"], sel_path, known_roles, source))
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
        findings.extend(_rule_findings(rule, rule_path, pick, known_roles, groups, seen, source,
                                       levels))
    return findings


def selection_findings(selections: object, path_groups: object, *, known_roles: Collection[str],
                       source: str, path: str, levels: Collection[str] = (),
                       picks: Mapping[str, str] | None = None) -> list[str]:
    """Validate selections and path groups (IC-12) for one source.

    Returns formatted findings (empty list = valid). ``levels`` names the
    classes of the scale; ``picks`` supplies the existing selection kind for
    fragments that do not repeat ``pick``.
    """
    findings = _path_group_findings(path_groups, source)
    groups = path_groups if isinstance(path_groups, Mapping) else {}
    if not isinstance(selections, Mapping):
        findings.append(_message(_INVALID, source, path,
                                 f"expected a mapping, got {_shown(selections)}"))
        return findings
    hints = picks if isinstance(picks, Mapping) else {}
    for name in sorted(selections, key=str):
        sel_path = _join(path, str(name))
        if not _valid_id(name):
            findings.append(_message(
                _INVALID, source, sel_path,
                f"name must use lowercase letters, digits and '-', got {_shown(name)}"))
            continue
        findings.extend(_selection_findings(
            selections[name], sel_path, known_roles, groups, source, levels, hints.get(name)))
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


# ---------------------------------------------------------------------------
# Evaluation (IC-12)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SelectionResult:
    """Roles chosen for one selection evaluation (IC-12)."""

    roles: tuple[str, ...]            # active roles, security roles first, no duplicates
    inactive: tuple[str, ...]         # matched but inactive roles
    undecided: tuple[str, ...]        # rule IDs with "when"; the LLM decides
    reasons: Mapping[str, str]        # role -> rule ID
    complexity: str | None            # effective class, only for pick: one


def _matches(model: Any, rule: Mapping[str, Any], files: Sequence[str], *,
             every: bool) -> bool:
    patterns = [*rule.get("paths", ()), *(p for group in rule.get("path-groups", ())
                                          for p in model.path_groups.get(group, ()))]
    if not patterns:
        return True
    hits = [any(matches_glob(p, path, groups=True) for p in patterns) for path in files]
    return bool(hits) and (all(hits) if every else any(hits))


_RULE_ORDER = {"extension": 0, "framework": 1}          # skills last (IC-12)


def _touches(model: Any, groups: Sequence[str], files: Sequence[str]) -> bool:
    return _matches(model, {"path-groups": groups}, files, every=False)


def effective_level(model: Any, complexity: str | None, files: Sequence[str]) -> str:
    """The given class or the default, raised to the floor by sensitive paths."""
    scale = model.complexity
    order, level = scale["order"], complexity or scale["default"]
    if level not in order:
        raise ValueError(f"unknown complexity class '{level}'")
    if order.index(level) < order.index(scale["floor"]) and _touches(
            model, scale["floor-for"], files):
        return scale["floor"]
    return level


def _rule_fits(model: Any, rule: Mapping[str, Any], size: str, level: str) -> bool:
    """Size and class conditions of a rule; a class also counts as its base."""
    levels = rule.get("complexity")
    if size not in rule.get("sizes", (size,)):
        return False
    if is_raised(model.complexity, level) and str(
            rule.get("source", "")).startswith("skill:"):
        return False
    return levels is None or level in levels or (
        model.complexity["levels"][level].get("base") in levels)


def cell_chain(entry: Mapping[str, Any], size: str, level: str) -> tuple[str, ...]:
    """Role of a cell followed by its fallbacks; stops before the first repeat."""
    role, chain = entry["matrix"][size][level], []
    fallback = entry.get("fallback") if isinstance(entry.get("fallback"), Mapping) else {}
    while role is not None and role not in chain:
        chain.append(role)
        role = fallback.get(role)
    return tuple(chain)


def cell_role(model: Any, entry: Mapping[str, Any], size: str, level: str) -> str | None:
    return next((role for role in cell_chain(entry, size, level) if role in model.targets), None)


def _pick_one(model: Any, entry: Mapping[str, Any], files: Sequence[str], size: str,
              complexity: str | None) -> SelectionResult:
    level, active = effective_level(model, complexity, files), set(model.targets)
    undecided, inactive, reason = [], [], f"matrix:{size}/{level}"
    chosen = None
    for rule in sorted(entry["rules"],
                       key=lambda r: _RULE_ORDER.get(r.get("source", "framework"), 2)):
        if not _rule_fits(model, rule, size, level) or not _matches(model, rule, files, every=True):
            continue
        if rule.get("when"):
            undecided.append(rule["id"])
            continue
        chosen = next((role for role in rule["roles"] if role in active), None)
        inactive += [role for role in rule["roles"] if role not in active]
        if chosen:
            reason = rule["id"]
            break
    if chosen is None and entry.get("matrix"):
        chain = cell_chain(entry, size, level)
        chosen = next((role for role in chain if role in active), None)
        inactive += chain[:chain.index(chosen)] if chosen else chain
    roles = (chosen,) if chosen else ()
    return SelectionResult(roles, tuple(dict.fromkeys(inactive)), tuple(undecided),
                           {role: reason for role in roles}, level)


def select_specialists(model: Any, selection: str, *, files: Sequence[str],
                       size: str | None = None,
                       complexity: str | None = None) -> SelectionResult:
    """Specialists for *files* (IC-12); never looks at a request text."""
    entry = model.selections.get(selection)
    if entry is None:
        raise ValueError(f"unknown selection '{selection}'")
    if entry.get("pick") == "one":
        return _pick_one(model, entry, files, size or "M", complexity)
    if entry.get("pick") != "all":
        raise ValueError(f"unsupported pick '{entry.get('pick')}' in selection '{selection}'")
    active, size = set(model.targets), size or "M"
    found: dict[str, str] = {}
    undecided: list[str] = []
    for rule in entry["rules"]:
        if size not in rule.get("sizes", (size,)):
            continue
        if not _matches(model, rule, files, every=False):
            continue
        if rule.get("when"):
            undecided.append(rule["id"])
            continue
        for role in rule.get("roles", ()):
            found.setdefault(role, rule["id"])
    ordered = sorted(found, key=lambda role: role not in model.security_roles)   # stable
    roles = tuple(role for role in ordered if role in active)
    return SelectionResult(
        roles=roles,
        inactive=tuple(role for role in ordered if role not in active),
        undecided=tuple(undecided),
        reasons={role: found[role] for role in roles},
        complexity=None,
    )


def matrix_clamp_warnings(model: Any, config: Mapping[str, Any]) -> list[str]:
    """Matrix roles whose tier ``model_range`` lowers below the role's own tier."""
    entry = model.selections.get(IMPLEMENT) or {}
    matrix = entry.get("matrix") if isinstance(entry, Mapping) else None
    if not isinstance(matrix, Mapping):
        return []
    pinned = (config.get("tier-overrides") or {}) if isinstance(config, Mapping) else {}
    roles = {role for row in matrix.values() if isinstance(row, Mapping)
             for role in row.values() if isinstance(role, str)}
    found = []
    for role in sorted(roles & set(model.targets)):
        info = model.roles.get(role, {})
        routing = info.get("routing") if isinstance(info, Mapping) else None
        size_class = ((routing.get("size_class") if isinstance(routing, Mapping) else None)
                      or (info.get("size_class") if isinstance(info, Mapping) else None))
        bracket = resolve_bracket(dict(config) if isinstance(config, Mapping) else {}, size_class)
        tier = info.get("model") if isinstance(info, Mapping) else None
        if bracket is None or role in pinned or tier_rank(tier) is None:
            continue
        clamped = clamp_tier_to_range(tier, *bracket)
        if tier_rank(clamped) < tier_rank(tier):
            found.append(f"routing.matrix-clamped: project: model_range.{size_class}: "
                         f"lowers {role} from {tier} to {clamped}")
    return found


# ---------------------------------------------------------------------------
# Rating line and matrix (IC-13, IC-17)
# ---------------------------------------------------------------------------

_RATING = re.compile(
    r'rating: size=(S|M|L|XL)/([1-9]\d*|\?) complexity=(\S+) criterion=([a-z][a-z0-9-]*) '
    r'evidence="([^"]{1,120})" via=(\S+) role=([a-z0-9-]+)')


def size_for(limits, count) -> str:
    return next((size for size in ("S", "M", "L") if count <= limits[size]), "XL")


def check_rating(model, line, *, files=()) -> list[str]:
    """Formal violations of a rating line (IC-17); never judges the criterion itself."""
    match = _RATING.fullmatch(line.strip())
    if match is None:
        return ["rating line is incomplete or malformed"]
    size, count, level, criterion, _evidence, via, role = match.groups()
    scale = model.complexity
    if level not in scale["order"]:
        return [f"unknown complexity class '{level}'"]
    found = []
    if count != "?" and size_for(model.size_limits, int(count)) != size:
        found.append(f"size {size} does not fit {count} files")
    if effective_level(model, level, files) != level:
        found.append(f"complexity {level} is below the path floor {scale['floor']}")
    if not _criterion_fits(model, level, criterion, files):
        found.append(f"criterion '{criterion}' does not belong to {level}")
    problem = _via_problem(model, size, level, via, role, files)
    return [*found, problem] if problem else found


def _criterion_fits(model, level, criterion, files) -> bool:
    scale = model.complexity
    if criterion in ("none", "unknown"):
        return level == scale["default"]
    if criterion == "path-floor":
        return level == scale["floor"] and (not files or _touches(model, scale["floor-for"], files))
    return criterion in {c["id"] for c in scale["levels"][level]["criteria"]}


def _via_problem(model, size, level, via, role, files) -> str | None:
    if role not in model.roles:
        return f"unknown role '{role}'"
    if via == "stage":                                   # fixed by pipeline, rework or user
        return None
    entry = model.selections[IMPLEMENT]
    chain, kind, rule_id = cell_chain(entry, size, level), *via.partition(":")[::2]
    if kind == "rule" and rule_id:
        rule = next((r for r in entry["rules"] if r["id"] == rule_id), None)
        if rule is None:
            return f"unknown rule '{rule_id}'"
        fits = _rule_fits(model, rule, size, level) and (
            not files or _matches(model, rule, files, every=True))
        return None if fits and role in rule["roles"] else f"rule '{rule_id}' does not select {role} here"
    if via == "matrix":
        expected = cell_role(model, entry, size, level)
        return None if role == expected else f"matrix {size}/{level} selects {expected}, not {role}"
    if via == "fallback":
        return None if role in chain[1:] else f"{role} is not in the fallback chain of {size}/{level}"
    if via == "plan":
        return _plan_problem(model, entry, chain, level, role)
    return f"unknown via '{via}'"


def _plan_problem(model, entry, chain, level, role) -> str | None:
    """A plan may raise the developer tier, never lower it (IC-13)."""
    if role not in model.targets:
        return f"{role} is not active"
    matrix = entry.get("matrix") if isinstance(entry.get("matrix"), Mapping) else {}
    fallback = entry.get("fallback") if isinstance(entry.get("fallback"), Mapping) else {}
    tiers = {r for row in matrix.values() if isinstance(row, Mapping)
             for r in row.values()} | {r for pair in fallback.items() for r in pair}
    if role in tiers:
        # The gate of an escalation-only role is a judgement (OE-18): compare with the next one.
        floor = next((r for r in chain if r in model.targets
                      and not (model.roles[r].get("routing") or {}).get("orchestrator_only")), role)
        rank = {r: tier_rank(model.roles[r].get("model")) or 0 for r in (role, floor)}
        return f"{role} is below {floor}" if rank[role] < rank[floor] else None
    if role not in {r for rule in entry["rules"] for r in rule["roles"]}:
        return f"{role} is not part of the selection"
    return f"specialist {role} is not allowed at {level}" if is_raised(model.complexity, level) else None


def _stronger_levels(model) -> list[str]:
    """Classes, high to low, whose S cell names a stronger tier than the lowest class."""
    row, order = model.selections[IMPLEMENT]["matrix"]["S"], model.complexity["order"]

    def rank(level: str) -> int:
        return tier_rank((model.roles.get(row[level]) or {}).get("model")) or 0
    return [level for level in reversed(order) if rank(level) > rank(order[0])]


def developer_variables(model) -> dict[str, str]:
    """Template texts of the developer tiers; empty without a valid scale or matrix."""
    names = ("DEVELOPER_MATRIX", "COMPLEXITY_DEFAULT", "COMPLEXITY_FLOOR", "COMPLEXITY_SHORT",
             "STRONGER_CRITERIA")
    if not model.complexity or "matrix" not in model.selections.get(IMPLEMENT, {}):
        return dict.fromkeys(names, "")
    scale, stronger = model.complexity, _stronger_levels(model)
    levels = scale["levels"]
    return dict(zip(names, (
        render_matrix(model), scale["default"], scale["floor"],
        "; ".join(f"{name}: {levels[name]['short']}" for name in stronger),
        "\n".join(f"- {name} `{c['id']}`: {c['ask']}" for name in stronger for c in levels[name]["criteria"]))))


def render_matrix(model) -> str:
    """Effective cells in one line; neighbours with the same role are merged."""
    entry, rows = model.selections[IMPLEMENT], []
    for size in ("S", "M", "L", "XL"):
        runs: list[list] = []
        for level in model.complexity["order"]:
            role = cell_role(model, entry, size, level) or "Stage-Rolle"
            if runs and runs[-1][0] == role:
                runs[-1][2] = level
            else:
                runs.append([role, level, level])
        rows.append(f"{size}: " + ", ".join(
            f"{first}{'' if first == last else f'–{last}'} `{role}`" for role, first, last in runs))
    return "; ".join(rows)


# ---------------------------------------------------------------------------
# Rendering (_selections.md, IC-12 and IC-13)
# ---------------------------------------------------------------------------

_USAGE_LINES = (
    "Spezialisten zuerst, danach die Stage-Rolle (bei `loop` der Critic) "
    "mit Gesamturteil.",
    "Wellen: höchstens `max-parallel-agents` gleichzeitig, Sicherheitsrollen "
    "zuerst, dann Regelreihenfolge.",
    "Ab Runde 2: offene Befunde, neu getroffene Regeln, betroffene "
    "Sicherheitsrollen und Stage-Rolle.",
    "Dateien kommen aus `ARTIFACTS`; die Pfade gehen an die Spezialisten.",
    "`MISSING_SPECIALISTS`: Urteil vorläufig, fehlende Rollen laufen höchstens "
    "einmal nach, danach abschließend `code-reviewer`.",
    "Fehlt danach noch eine aktive Sicherheitsrolle: `BLOCKED`.",
    "`rework_from`: Nachbesserung an die Rolle, die die Datei geändert hat, "
    "sonst an den Generator.",
    "Review-Auftrag ohne Pfade: zuerst `code-reviewer`, dann fehlende "
    "Spezialisten, dann abschließend `code-reviewer`.",
    "Inaktive Rollen und ungeprüfte Gebiete im Bericht nennen.",
)
# Framework default of ``ARTIFACT_REVIEWS_DIR`` (artifact-locations preset).
_DEFAULT_REVIEWS_DIR = "docs/reviews"
_PICK_TEXT = {"all": "alle passenden, dann Stage-Rolle", "one": "erste passende Rolle"}


def _rule_condition(rule: Mapping[str, Any]) -> str:
    parts = []
    paths = rule.get("paths")
    if isinstance(paths, list) and paths:
        parts.append(", ".join(str(path) for path in paths))
    groups = rule.get("path-groups")
    if isinstance(groups, list) and groups:
        parts.append("Gruppen: " + ", ".join(str(group) for group in groups))
    sizes = rule.get("sizes")
    if isinstance(sizes, list) and sizes:
        parts.append("Größen: " + ", ".join(str(item) for item in sizes))
    classes = rule.get("complexity")
    if isinstance(classes, list) and classes:
        parts.append("Klassen: " + ", ".join(str(item) for item in classes))
    if rule.get("when"):
        parts.append(f'wenn: "{rule["when"]}"')
    return "; ".join(parts) or "immer"


def _stage_users(name: str, pipelines: Mapping[str, Mapping]) -> list[str]:
    users: set[str] = set()
    if not isinstance(pipelines, Mapping):
        return []
    for pipeline_name in sorted(pipelines, key=str):
        pipeline = pipelines[pipeline_name]
        stages = pipeline.get("stages") if isinstance(pipeline, Mapping) else None
        if not isinstance(stages, list):
            continue
        for stage in stages:
            if isinstance(stage, Mapping) and stage.get("select") == name:
                users.add(f"{pipeline_name}.{stage.get('id', '?')}")
    return sorted(users)


def _pipeline_select_users(pipelines: object, prefix: str, name: str) -> list[str]:
    """Paths ``<prefix>.<pipeline>.stages.<stage-id>`` of stages selecting *name*."""
    users: set[str] = set()
    if not isinstance(pipelines, Mapping):
        return []
    for pipeline_name, pipeline in pipelines.items():
        stages = pipeline.get("stages") if isinstance(pipeline, Mapping) else None
        if isinstance(stages, Mapping):
            staged = list(stages.items())
        elif isinstance(stages, list):
            staged = [((stage.get("id") or index) if isinstance(stage, Mapping) else index, stage)
                      for index, stage in enumerate(stages)]
        else:
            continue
        for stage_id, stage in staged:
            if isinstance(stage, Mapping) and stage.get("select") == name:
                users.add(f"{prefix}.{pipeline_name}.stages.{stage_id}")
    return sorted(users)


def selection_users(name: str, framework_pipelines: Mapping, project: Mapping) -> list[str]:
    """Stages that select *name* in the framework and the project (IC-16, AC-61/62).

    ``framework_pipelines`` maps pipeline names to the framework definitions;
    ``project`` is the project document. Covers framework pipelines plus the
    project's ``overrides`` and ``custom-pipelines``, stages as list or
    keyed by id.
    """
    own = project.get("quality-pipelines") if isinstance(project, Mapping) else None
    own = own if isinstance(own, Mapping) else {}
    return sorted({
        *_pipeline_select_users(framework_pipelines, "quality_pipelines", name),
        *_pipeline_select_users(own.get("overrides"), "quality-pipelines.overrides", name),
        *_pipeline_select_users(own.get("custom-pipelines"),
                                "quality-pipelines.custom-pipelines", name),
    })


def path_group_users(name: str, selections: Mapping) -> list[str]:
    """Selection rule paths that reference path group *name* (IC-16)."""
    users: set[str] = set()
    if not isinstance(selections, Mapping):
        return []
    for selection_name, entry in selections.items():
        rules = entry.get("rules") if isinstance(entry, Mapping) else None
        if not isinstance(rules, list):
            continue
        for index, rule in enumerate(rules):
            if not isinstance(rule, Mapping):
                continue
            groups = rule.get("path-groups")
            if not isinstance(groups, list) or name not in groups:
                continue
            rule_id = rule.get("id")
            suffix = str(rule_id) if isinstance(rule_id, (str, int)) and rule_id != "" \
                else f"[{index}]"
            users.add(f"selections.{selection_name}.rules.{suffix}")
    return sorted(users)


def _inactive_in(rules: Sequence[Any], active: Collection[str]) -> list[str]:
    seen: list[str] = []
    for rule in rules:
        if not isinstance(rule, Mapping):
            continue
        for role in rule.get("roles") or ():
            if isinstance(role, str) and role not in active and role not in seen:
                seen.append(role)
    return seen


def render_selections(model: Any, pipelines: Mapping[str, Mapping], *,
                      reviews_dir: str = _DEFAULT_REVIEWS_DIR) -> str:
    """Render the usage rules, path groups and one table per selection.

    ``reviews_dir`` is the resolved ``ARTIFACT_REVIEWS_DIR`` value; the generated
    file must not carry an unresolved ``{{ARTIFACT_REVIEWS_DIR}}`` placeholder.
    """
    reviews_dir = str(reviews_dir).rstrip("/")
    lines = ["# Spezialisten-Auswahlen", "", "## Nutzung", ""]
    usage = (*_USAGE_LINES,
             f"Lange Reports nach `{reviews_dir}/`, kurze Antwort zurück.")
    lines.extend(f"- {line}" for line in usage)
    active = set(model.targets)
    for name, entry in model.selections.items():
        if not isinstance(entry, Mapping):
            continue
        pick = _PICK_TEXT.get(entry.get("pick"), str(entry.get("pick")))
        if name == IMPLEMENT:
            pick = "erste passende Regel, sonst Matrix"
        rules = [rule for rule in entry.get("rules") or () if isinstance(rule, Mapping)]
        lines += ["", f"## {name}: {pick}", ""]
        users = _stage_users(name, pipelines)
        lines.append("Genutzt von: " + (", ".join(users) if users else "—"))
        lines += ["", "| Regel | Quelle | Dateien / Größe / Fall | Rollen |",
                  "|---|---|---|---|"]
        for rule in rules:
            roles = ", ".join(str(role) for role in rule.get("roles") or ())
            lines.append(f"| `{rule.get('id', '')}` | {rule.get('source', 'framework')} "
                         f"| {_rule_condition(rule)} | {roles} |")
        if name == IMPLEMENT and isinstance(entry.get("matrix"), Mapping):
            lines += ["", "Matrix (Größe × Klasse): " + render_matrix(model)]
            fallback = entry.get("fallback")
            if isinstance(fallback, Mapping) and fallback:
                lines += ["", "### Rückfall", ""]
                for role in sorted(fallback, key=str):
                    lines.append(f"- `{role}` → `{fallback[role]}`")
        inactive = _inactive_in(rules, active)
        if inactive:
            lines.append("")
            lines.append("Hier nicht aktiv: " + ", ".join(inactive)
                         + " (Stage-Rolle übernimmt)")
    if model.path_groups:
        lines += ["", "## Pfadgruppen"]
        for group in sorted(model.path_groups, key=str):
            lines += ["", f"### {group}"]
            lines.extend(f"- `{pattern}`" for pattern in model.path_groups[group])
    return "\n".join(lines) + "\n"
