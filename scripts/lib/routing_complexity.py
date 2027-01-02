"""Complexity scale of the routing manifest: check, normalize, render (IC-17).

Class names are data. Code only knows their order, the default and the floor.
"""
from __future__ import annotations

import re
from typing import Any, Collection, Mapping

from .routing_text import _bounded_text_problem

RESERVED_IDS = frozenset({"path-floor", "none", "unknown"})
FLOOR_GROUPS = ("sensitive", "contract")
_LEVEL_NAME = re.compile(r"[A-Z][A-Za-z0-9]{0,7}")
_ID = re.compile(r"[a-z][a-z0-9-]*")
_MAX_CRITERIA = 8


def plain_keys(value: Any) -> Any:
    """YAML 1.1 reads an unquoted ``yes:``/``no:`` key as a boolean; restore the name."""
    if isinstance(value, Mapping):
        return {("yes" if key else "no") if isinstance(key, bool) else key: plain_keys(item)
                for key, item in value.items()}
    return [plain_keys(item) for item in value] if isinstance(value, list) else value


def _keys_problem(value: object, required: Collection[str], optional: Collection[str] = ()) -> str | None:
    if not isinstance(value, Mapping):
        return "expected a mapping"
    missing = sorted(set(required) - set(value))
    extra = sorted(str(key) for key in value if key not in {*required, *optional})
    if missing:
        return f"missing {', '.join(missing)}"
    return f"unknown key {', '.join(extra)}" if extra else None


def criterion_findings(criterion: object, *, level: str, levels: Collection[str],
                       need_no: bool, seen: set[str]) -> list[str]:
    """Problems of one criterion; adds its id to *seen*."""
    problem = _keys_problem(criterion, ("id", "ask", "yes"), ("no",))
    if problem:
        return [problem]
    found, name = [], criterion["id"]
    if not isinstance(name, str) or not _ID.fullmatch(name.removeprefix("x-") if name else ""):
        return [f"id {name!r:.40} must be lowercase letters, digits and '-'"]
    if name in RESERVED_IDS:
        found.append(f"id '{name}' is reserved")
    if name in seen:
        found.append(f"duplicate id '{name}'")
    seen.add(name)
    for field, high in (("ask", 160), ("yes", 100)):
        text_problem = _bounded_text_problem(criterion[field], 2, high)
        if text_problem:
            found.append(f"{name}.{field}: {text_problem}")
    if isinstance(criterion["ask"], str) and not criterion["ask"].endswith("?"):
        found.append(f"{name}.ask: must end with '?'")
    counter = criterion.get("no")
    if counter is None:
        return found + ([f"{name}.no: a counter example is required above the default class"]
                        if need_no else [])
    problem = _keys_problem(counter, ("task", "level", "why"))
    if problem:
        return [*found, f"{name}.no: {problem}"]
    for field in ("task", "why"):
        text_problem = _bounded_text_problem(counter[field], 2, 100)
        if text_problem:
            found.append(f"{name}.no.{field}: {text_problem}")
    if counter["level"] == level or counter["level"] not in levels:
        found.append(f"{name}.no.level: must name another class of the scale")
    return found


def complexity_findings(section: object, *, path: str = "complexity") -> list[str]:
    """Problems of the framework scale as ``routing.invalid-scale`` messages."""
    found: list[str] = []

    def bad(where: str, text: str) -> None:
        found.append(f"routing.invalid-scale: framework: {path}{where}: {text}")

    problem = _keys_problem(section, ("default", "order", "levels"))
    if problem is None and not isinstance(section["levels"], Mapping):
        problem = "levels must be a mapping"
    if problem is None and not isinstance(section["order"], list):
        problem = "order must be a list"
    if problem:
        bad("", problem)
        return found
    order, levels = [str(name) for name in section["order"]], section["levels"]
    if sorted(order) != sorted(str(name) for name in levels):
        bad(".order", "must name every class exactly once")
    if section["default"] not in order:
        bad(".default", f"unknown class {section['default']!r:.40}")
    if found:
        return found
    default, seen, floors = order.index(section["default"]), set(), []
    for position, name in enumerate(order):
        level, where = levels[name], f".levels.{name}"
        problem = _keys_problem(level, ("short", "criteria"), ("floor-for", "base"))
        if not _LEVEL_NAME.fullmatch(name):
            problem = "a class name is an uppercase letter and up to seven letters or digits"
        if problem:
            bad(where, problem)
            continue
        short_problem = _bounded_text_problem(level["short"], 2, 80)
        if short_problem:
            bad(f"{where}.short", short_problem)
        if "base" in level and (level["base"] == name or level["base"] not in order):
            bad(f"{where}.base", "must name another class of the scale")
        if "floor-for" in level:
            floors.append(name)
            if sorted(map(str, level["floor-for"] or ())) != sorted(FLOOR_GROUPS):
                bad(f"{where}.floor-for", f"must be {', '.join(FLOOR_GROUPS)}")
        criteria = level["criteria"]
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= _MAX_CRITERIA:
            bad(f"{where}.criteria", f"expected 1-{_MAX_CRITERIA} criteria")
            continue
        for criterion in criteria:
            for text in criterion_findings(criterion, level=name, levels=order,
                                           need_no=position > default, seen=seen):
                bad(f"{where}.criteria", text)
    if len(floors) != 1:
        bad(".levels", "exactly one class must carry floor-for")
    return found


def build_scale(section: Mapping) -> dict:
    """Normalized scale of a valid section."""
    levels = {name: {"short": level["short"], "criteria": tuple(level["criteria"]),
                     **({"base": level["base"]} if "base" in level else {})}
              for name, level in section["levels"].items()}
    floor = next(name for name, level in section["levels"].items() if "floor-for" in level)
    return {"default": section["default"], "framework-default": section["default"],
            "order": tuple(section["order"]), "floor": floor,
            "floor-for": tuple(section["levels"][floor]["floor-for"]), "levels": levels}


def is_raised(scale: Mapping, level: str) -> bool:
    """Whether a class (or its base) lies above the framework default (OE-17)."""
    order = scale["order"]
    base = scale["levels"][level].get("base", level)
    return order.index(base) > order.index(scale["framework-default"])
