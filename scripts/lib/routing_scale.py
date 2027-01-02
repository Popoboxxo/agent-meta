"""Merges the project's classes, cells and default into the framework scale (IC-17).

Two outcomes for a bad reference: an ``x-`` name that does not exist is a typo of the project
(error). Anything else may stem from a framework update, so the sync goes on with a fixed
fallback and ``routing.scale-drift``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Collection, Mapping, Sequence

from .routing_complexity import criterion_findings, plain_keys
from .routing_text import _bounded_text_problem, _shown

OWN_PREFIX = "x-"
MAX_OWN_CLASSES = 4
_OWN_NAME = re.compile(r"x-[A-Z][A-Za-z0-9]{0,7}")
_LEVELS = "routing-extensions.complexity.levels"
_DEFAULT = "routing-overrides.complexity.default"
_CELLS = "routing-overrides.selections.implement.cells"
_CELL_KEYS = ("size", "level", "role", "replaces")


@dataclass(frozen=True)
class ScaleResult:
    """Effective scale and matrix; with errors both are those of the framework."""

    scale: dict
    matrix: dict
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    effective: tuple[str, ...] = ()


class _Merger:
    def __init__(self, scale: Mapping, matrix: Mapping, known_roles: Collection[str]) -> None:
        self.scale, self.matrix, self.known_roles = scale, matrix, known_roles
        self.framework: tuple[str, ...] = tuple(scale["order"])
        self.levels = {name: dict(level) for name, level in scale["levels"].items()}
        self.owner = {c["id"]: name for name, level in self.levels.items() for c in level["criteria"]}
        self.declared: Mapping = {}
        self.own: dict[str, Mapping] = {}
        self.places: dict[str, str] = {}
        self.seen = set(self.owner)
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.effective: list[str] = []

    def bad(self, path: str, text: str) -> None:
        self.errors.append(f"routing.invalid-scale: project: {path}: {text}")

    def warn(self, code: str, path: str, text: str) -> None:
        self.warnings.append(f"routing.{code}: project: {path}: {text}")

    def missing(self, path: str, name: object, text: str) -> None:
        """A reference to something unknown: typo for ``x-`` names, else drift."""
        if isinstance(name, str) and not (name.startswith(OWN_PREFIX) and name not in self.own):
            self.warn("scale-drift", path, f"{_shown(name)} is not in the scale (any more), {text}")
        else:
            self.bad(path, f"unknown class {_shown(name)}")

    # -- classes -----------------------------------------------------------

    def read(self, extension: object) -> None:
        if extension is None:
            return
        section = plain_keys(extension)
        if not isinstance(section, Mapping) or not isinstance(section.get("levels"), Mapping):
            self.bad("routing-extensions.complexity", "expected a mapping with 'levels'")
            return
        extra = sorted(str(key) for key in section if key != "levels")
        if extra:
            self.bad("routing-extensions.complexity", f"unknown key {', '.join(extra)}")
        self.declared = section["levels"]
        self.own = {name: entry for name, entry in self.declared.items()
                    if isinstance(entry, Mapping) and {"after", "base"} & set(entry)}
        if len(self.own) > MAX_OWN_CLASSES:
            self.bad(_LEVELS, f"at most {MAX_OWN_CLASSES} extra classes, got {len(self.own)}")
        takes = [name for entry in self.own.values() for name in _names(entry.get("takes"))]
        for name in sorted({name for name in takes if takes.count(name) > 1}):
            self.bad(_LEVELS, f"criterion '{name}' is taken twice")

    def _own_problem(self, name: object, entry: Mapping) -> str | None:
        allowed = {"after", "base", "short", "takes", "criteria"}
        extra = sorted(str(key) for key in entry if key not in allowed)
        if extra:
            return f"{', '.join(extra)} is not allowed for a project class"
        if not isinstance(name, str) or not _OWN_NAME.fullmatch(name):
            return "the name of a project class is x-, an uppercase letter and up to seven letters or digits"
        gone = [key for key in ("after", "base", "short") if key not in entry]
        if gone:
            return f"missing {', '.join(gone)}"
        if "takes" in entry:
            takes = entry["takes"]
            if not isinstance(takes, list) or not all(isinstance(name, str) for name in takes):
                return "takes must be a list of criterion names"
        if not entry.get("takes") and not entry.get("criteria"):
            return "needs takes or criteria"
        return _bounded_text_problem(entry["short"], 2, 80)

    def _refers_to_own(self, entry: Mapping) -> bool:
        return any(isinstance(entry.get(key), str) and entry.get(key) in self.own
                   for key in ("after", "base"))

    def _own_refs(self, entry: Mapping) -> list[str]:
        return [ref for key in ("after", "base")
                if isinstance((ref := entry.get(key)), str) and ref in self.own]

    def _cyclic(self) -> set[str]:
        """Project classes whose ``after``/``base`` chain returns to themselves."""
        cyclic = set()
        for name in self.own:
            pending = self._own_refs(self.own[name])
            seen = set()
            while pending:
                current = pending.pop()
                if current == name:
                    cyclic.add(name)
                    break
                if current in seen:
                    continue
                seen.add(current)
                pending += [ref for ref in self._own_refs(self.own[current])
                            if ref not in seen]
        return cyclic

    def add_classes(self) -> None:
        ordered = sorted(self.own.items(), key=lambda item: self._refers_to_own(item[1]))
        cyclic = self._cyclic()
        for name, entry in ordered:
            path = f"{_LEVELS}.{name}"
            if name in cyclic:
                reference = self._own_refs(entry)[0]
                self.bad(path, f"after/base refers to the project class "
                               f"{_shown(reference)} in a cycle")
                continue
            problem = self._own_problem(name, entry)
            if problem:
                self.bad(path, problem)
                continue
            unknown = [key for key in ("after", "base") if entry[key] not in self.framework]
            for key in unknown:
                reference = entry[key]
                if isinstance(reference, str) and reference in self.places:
                    self.bad(path, f"{key} must name a framework class, not the project "
                                   f"class {_shown(reference)}")
                else:
                    self.missing(path, reference,
                                 "the project class rests and its criteria go back")
            if unknown or not self._base_fits(path, entry):
                continue
            if entry["after"] in self.places.values():
                self.bad(path, f"another class has the same place after {entry['after']}")
                continue
            criteria = self._taken(path, entry) + self._criteria(path, name, entry.get("criteria"))
            if not criteria:
                self.warn("scale-drift", path, "no criterion is left, the project class rests")
                continue
            self.places[name] = entry["after"]
            self.levels[name] = {"short": entry["short"], "base": entry["base"],
                                 "criteria": tuple(criteria)}
            self.effective.append(f"complexity.{name}")

    def _base_fits(self, path: str, entry: Mapping) -> bool:
        """``base`` is the class right below or above the place (OE-23)."""
        distance = self.framework.index(entry["base"]) - self.framework.index(entry["after"])
        if distance < 0:
            self.bad(path, "base must be the class directly below or above the place")
        elif distance > 1:
            self.warn("scale-drift", path, "another class lies between after and base, both are kept")
        return distance >= 0

    def _taken(self, path: str, entry: Mapping) -> list:
        taken = []
        for name in _names(entry.get("takes")):
            source = self.owner.get(name)
            if source is None or source == self.scale["floor"]:
                self.warn("scale-drift", path, f"takes '{name}' does not count: " + (
                    "unknown criterion" if source is None else "it belongs to the floor class"))
                continue
            level = self.levels[source]
            taken += [c for c in level["criteria"] if c["id"] == name]
            level["criteria"] = tuple(c for c in level["criteria"] if c["id"] != name)
        return taken

    def _criteria(self, path: str, level: str, criteria: object) -> list:
        if criteria is None:
            return []
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= 8:
            self.bad(path, "expected 1-8 criteria")
            return []
        known, accepted = {*self.framework, *self.own}, []
        for criterion in criteria:
            counter = criterion.get("no") if isinstance(criterion, Mapping) else None
            if isinstance(counter, Mapping) and "level" in counter and (
                    not isinstance(counter["level"], str) or counter["level"] not in known):
                self.missing(path, counter["level"], "the counter example does not count")
                criterion = {key: value for key, value in criterion.items() if key != "no"}
            found = criterion_findings(criterion, level=level, levels=known, need_no=False, seen=self.seen)
            if not found and not criterion["id"].startswith(OWN_PREFIX):
                found = [f"id '{criterion['id']}' must start with {OWN_PREFIX}"]
            for text in found:
                self.bad(path, text)
            accepted += [] if found else [criterion]
        return accepted

    def refine_classes(self) -> None:
        for name, entry in self.declared.items():
            if name in self.own:
                continue
            path = f"{_LEVELS}.{name}"
            if not isinstance(entry, Mapping) or set(entry) != {"criteria"}:
                extra = sorted(str(key) for key in entry if key != "criteria") if isinstance(
                    entry, Mapping) else []
                self.bad(path, f"only criteria may be added to a class, got {', '.join(extra) or 'none'}")
            elif name not in self.framework:
                self.missing(path, name, "its criteria do not count")
            else:
                criteria = entry["criteria"]
                if not isinstance(criteria, list):
                    self.bad(path, f"criteria: expected 1-8 criteria, got {_shown(criteria)}")
                    continue
                added = self._criteria(path, name, criteria)
                if added:
                    self.levels[name]["criteria"] += tuple(added)
                    self.effective.append(f"complexity.{name}")

    def drop_resting_counters(self) -> None:
        """A counter example to a resting project class does not count (like a lost class)."""
        resting = set(self.own) - set(self.places)
        if not resting:
            return
        for level, entry in self.levels.items():
            criteria, changed = [], False
            for criterion in entry["criteria"]:
                counter = criterion.get("no") if isinstance(criterion, Mapping) else None
                target = counter.get("level") if isinstance(counter, Mapping) else None
                if isinstance(target, str) and target in resting:
                    self.warn("scale-drift", f"{_LEVELS}.{level}",
                              f"{_shown(target)} is not in the scale (any more), "
                              "the counter example does not count")
                    criterion = {key: value for key, value in criterion.items() if key != "no"}
                    changed = True
                criteria.append(criterion)
            if changed:
                entry["criteria"] = tuple(criteria)

    # -- default and cells -------------------------------------------------

    def order(self) -> tuple[str, ...]:
        by_place = {after: name for name, after in self.places.items()}
        return tuple(name for level in self.framework for name in (level, by_place.get(level)) if name)

    def default(self, value: object) -> str:
        if value is None:
            return self.scale["default"]
        if isinstance(value, str) and value in self.levels:
            self.effective.append("complexity.default")
            return value
        self.missing(_DEFAULT, value, "the framework default applies")
        return self.scale["default"]

    def cells(self, cells: object, order: Sequence[str]) -> dict:
        matrix = {size: {level: row[self._column(level)] for level in order}
                  for size, row in self.matrix.items()}
        if cells is None:
            return matrix
        if not isinstance(cells, list):
            self.bad(_CELLS, "expected a list")
            return matrix
        seen: set[tuple] = set()
        for cell in cells:
            problem = self._cell_problem(cell, seen)
            if problem:
                self.bad(_CELLS, problem)
                continue
            size, level, role, replaces = (cell[key] for key in _CELL_KEYS)
            if level not in order:
                if level not in self.own:                  # a resting class already has its warning
                    self.missing(_CELLS, level, f"the cell {size} does not count")
                continue
            inherited = matrix[size][level]
            if replaces != inherited:
                self.warn("cell-outdated", _CELLS, f"{size}/{level}: replaces names {replaces}, the "
                          f"framework now uses {inherited}; {role} stays, confirm with replaces: {inherited}")
            if role != inherited and order.index(level) >= order.index(self.scale["floor"]):
                self.warn("floor-role-changed", _CELLS,
                          f"{size}/{level}: {role} instead of {inherited} for sensitive changes")
            matrix[size][level] = role
            self.effective.append(f"implement.{size}/{level}")
        return matrix

    def _column(self, level: str) -> str:
        """Framework column of a class; project classes inherit the one of their base (OE-24)."""
        return self.levels[level]["base"] if level in self.places else level

    def _cell_problem(self, cell: object, seen: set) -> str | None:
        if not isinstance(cell, Mapping) or set(cell) != set(_CELL_KEYS):
            return f"a cell needs exactly {', '.join(_CELL_KEYS)}"
        if not all(isinstance(value, str) for value in cell.values()):
            return "all values of a cell are text"
        if cell["size"] not in self.matrix:
            return f"unknown size {_shown(cell['size'])}"
        if cell["role"] not in self.known_roles or cell["role"] == "orchestrator":
            return f"{_shown(cell['role'])} is not a role that can implement"
        place = (cell["size"], cell["level"])
        if place in seen:
            return f"duplicate cell {'/'.join(place)}"
        seen.add(place)
        return None


def _names(value: object) -> list[str]:
    return [name for name in value if isinstance(name, str)] if isinstance(value, list) else []


def merge_scale(scale, matrix, *, extension=None, default=None, cells=None, known_roles=()) -> ScaleResult:
    """Effective scale and matrix of a project; never raises for project data."""
    merger = _Merger(scale, matrix, known_roles)
    merger.read(extension)
    merger.add_classes()
    merger.refine_classes()
    merger.drop_resting_counters()
    order = merger.order()
    effective_default = merger.default(default)
    effective_matrix = merger.cells(cells, order)
    if merger.errors:
        return ScaleResult(dict(scale), {size: dict(row) for size, row in matrix.items()},
                           tuple(merger.errors), tuple(merger.warnings))
    merged = {**scale, "default": effective_default, "order": order, "levels": merger.levels}
    return ScaleResult(merged, effective_matrix, (), tuple(merger.warnings),
                       tuple(sorted(merger.effective)))


def known_rule_levels(rule: Mapping, order: Sequence[str]) -> tuple[dict | None, list[str]]:
    """The rule without classes the framework dropped; ``None`` when no class is left (OE-25)."""
    levels = rule.get("complexity")
    if not isinstance(levels, list):
        return dict(rule), []
    lost = [name for name in levels if name not in order and not str(name).startswith(OWN_PREFIX)]
    kept = [name for name in levels if name not in lost]
    return ({**rule, "complexity": kept} if kept else None), lost
