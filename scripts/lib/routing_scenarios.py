"""Routing scenarios: load, check and trigger situation (IC-15, stage 5).

Pure logic behind ``run_role_routing_eval.py --check``: cases are loaded from
YAML, validated against the catalog rules (AC-51) and checked against the
effective routing model without a model call.
"""
from __future__ import annotations

import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

if __package__ in (None, ""):  # pragma: no cover - direct script invocation
    _SCRIPTS_DIR = Path(__file__).resolve().parents[1]
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from lib.consistency.routing_collisions import Collision, _owned_triggers, is_resolved
    from lib.io import yaml_safe_load
    from lib.routing_selection import cell_role, effective_level, select_specialists
    from lib.routing_text import match_triggers, text_problem, trigger_hits
else:
    from .consistency.routing_collisions import Collision, _owned_triggers, is_resolved
    from .io import yaml_safe_load
    from .routing_selection import cell_role, effective_level, select_specialists
    from .routing_text import match_triggers, text_problem, trigger_hits

SCENARIO_SCHEMA = 1
PROJECT_FILE = ".meta-config/routing-scenarios.yaml"
SITUATIONS = ("eindeutig", "mehrdeutig", "irreführend", "kein Treffer")

_ASK = "ASK"
_SELECTION_CATEGORY = "selection"
_RATING_CATEGORY = "rating"
_SELECTION_SIZES = ("S", "M", "L", "XL")
_RATING_KEYS = {"size", "complexity", "criterion", "accept_complexity"}


@dataclass(frozen=True)
class CheckReport:
    """Outcome of the rule-level check of one scenario list."""

    errors: tuple[str, ...]
    skipped: tuple[str, ...]            # target inactive in the project
    counts: Mapping[str, int]           # situation -> number, without heldout and ASK
    heldout: Mapping[str, int]
    clarify: Mapping[str, int]          # cases with target ASK, own line
    resolved: int                       # resolved "mehrdeutig"
    cases: Mapping[str, str]            # case id -> situation


def _target_list(value: object) -> list[str] | None:
    """A list of non-empty target strings, or ``None`` when malformed."""
    if not isinstance(value, list):
        return None
    if any(not isinstance(item, str) or not item for item in value):
        return None
    return value


def _expected_problems(cid: str, expected: object) -> list[str]:
    if not isinstance(expected, Mapping):
        return [f"{cid}: expected.target: expected a mapping with a target"]
    target = expected.get("target")
    if not isinstance(target, str) or not target:
        return [f"{cid}: expected.target: expected a non-empty target"]
    problems = []
    if "accept" in expected and _target_list(expected["accept"]) is None:
        problems.append(f"{cid}: expected.accept: expected a list of targets")
    if "not" in expected:
        forbidden = _target_list(expected["not"])
        if forbidden is None:
            problems.append(f"{cid}: expected.not: expected a list of targets")
        elif target in forbidden:
            problems.append(f"{cid}: expected.not: names the expected target {target!r}")
    return problems


def is_selection_case(case: object) -> bool:
    """Whether *case* stays on the rule level (IC-15, category selection)."""
    return isinstance(case, Mapping) and case.get("category") == _SELECTION_CATEGORY


def is_rating_case(case: object) -> bool:
    """Whether *case* stays on the rule level (IC-15, category rating)."""
    return isinstance(case, Mapping) and case.get("category") == _RATING_CATEGORY


def _rating_form(case) -> str | None:
    """Form of a ``rating`` case; class names are checked against the model."""
    expected = case.get("expected")
    group = case.get("group")
    if not isinstance(group, str) or not group:
        return "group is required and must be a non-empty string"
    if not isinstance(expected, Mapping):
        return "expected must be a mapping"
    if "action" in expected:
        return None if dict(expected) == {"action": "look"} else "action must be 'look' and stand alone"
    if set(expected) != _RATING_KEYS:
        return f"expected needs exactly {', '.join(sorted(_RATING_KEYS))}"
    if not isinstance(expected["complexity"], str) or not expected["complexity"]:
        return "complexity must be a class name"
    if expected["size"] not in _SELECTION_SIZES:
        return "size must be S, M, L or XL"
    criterion = expected["criterion"]
    if _target_list(criterion) is None or not criterion:
        return "criterion must be a non-empty list of criterion ids"
    if _target_list(expected["accept_complexity"]) is None:
        return "accept_complexity must be a list of class names"
    return None


def _rating_problem(case, model) -> str | None:
    """Data check of a ``rating`` case; says nothing about what an LLM would answer."""
    scale, expected = model.complexity, case.get("expected")
    if not isinstance(expected, Mapping):
        return "expected must be a mapping"
    task = case.get("task")
    task_text = task.casefold() if isinstance(task, str) else ""
    examples = [text for level in scale["levels"].values() for c in level["criteria"]
                for text in (c["yes"], (c.get("no") or {}).get("task")) if text]
    copied = next((text for text in examples if text.casefold() in task_text), None)
    if copied:
        return f"copies an example of the grid: {copied}"
    if "action" in expected:
        return None
    level = expected.get("complexity")
    accepted = expected.get("accept_complexity", [])
    if not isinstance(level, str) or not level:
        return "complexity must be a class name"
    if _target_list(accepted) is None:
        return "accept_complexity must be a list of class names"
    condition = expected.get("criterion")
    if _target_list(condition) is None or not condition:
        return "criterion must be a non-empty list of criterion ids"
    unknown = {level, *accepted} - set(scale["order"])
    if unknown:
        return f"unknown class {', '.join(sorted(unknown))}"
    files = case.get("files", ())
    if effective_level(model, level, files) != level:
        return f"class {level} is below the path floor of its files"
    allowed = {c["id"] for c in scale["levels"][level]["criteria"]}
    allowed |= {"path-floor"} if level == scale["floor"] else set()
    allowed |= {"none", "unknown"} if level == scale["default"] else set()
    foreign = sorted(set(condition) - allowed)
    if foreign:
        return f"criterion {', '.join(foreign)} does not belong to {level}"
    size = expected.get("size")
    if not isinstance(size, str) or size not in _SELECTION_SIZES:
        return "size must be S, M, L or XL"
    if cell_role(model, model.selections["implement"], size, level) is None:
        return f"cell {size}/{level} has no active role"
    return None


def rating_coverage_gaps(cases, model) -> list[str]:
    """Grid criteria no ``rating`` case expects; malformed cases are skipped."""
    expected: set[str] = set()
    for case in cases:
        if not isinstance(case, Mapping) or case.get("category") != _RATING_CATEGORY:
            continue
        entry = case.get("expected")
        if not isinstance(entry, Mapping):
            continue
        criterion = entry.get("criterion")
        if _target_list(criterion):
            expected.update(criterion)
    return sorted({c["id"] for level in model.complexity["levels"].values()
                   for c in level["criteria"]} - expected)


def _selection_problems(cid: str, case: Mapping) -> list[str]:
    """Validation of one rule-level selection case (IC-15)."""
    problems: list[str] = []
    if not isinstance(case.get("selection"), str) or not case.get("selection"):
        problems.append(f"{cid}: selection: expected a non-empty selection name")
    if not _target_list(case.get("files")):
        problems.append(f"{cid}: files: expected a non-empty list of paths")
    expected = case.get("expected")
    specialists = (expected.get("specialists")
                   if isinstance(expected, Mapping) else None)
    if _target_list(specialists) is None:
        problems.append(f"{cid}: expected.specialists: expected a list of roles")
    if "active_roles" in case and _target_list(case["active_roles"]) is None:
        problems.append(f"{cid}: active_roles: expected a list of roles")
    if "size" in case and case["size"] not in _SELECTION_SIZES:
        problems.append(
            f"{cid}: size: expected one of {', '.join(_SELECTION_SIZES)},"
            f" got {case['size']!r}")
    if "complexity" in case and (
            not isinstance(case["complexity"], str) or not case["complexity"]):
        problems.append(f"{cid}: complexity: expected a class name")
    return problems


def _case_problems(case: object, project: bool) -> list[str]:
    if not isinstance(case, Mapping):
        return ["expected a mapping with id, task and expected"]
    cid = case.get("id")
    problems: list[str] = []
    if not isinstance(cid, str) or not cid:
        return ["id: case needs a non-empty id"]
    if project and not cid.startswith("x-"):
        problems.append(f"{cid}: id: project case ids must start with 'x-'")
    if is_selection_case(case):
        problems.extend(_selection_problems(cid, case))
        return problems
    if is_rating_case(case):
        problem = _rating_form(case)
        if problem:
            problems.append(f"{cid}: {problem}")
        task = case.get("task")
        if not isinstance(task, str):
            problems.append(f"{cid}: task: expected text")
        elif task.lstrip().startswith("-"):
            problems.append(f"{cid}: task: must not start with '-'")
        else:
            text = text_problem(task, allow_semicolon=True)
            if text is not None:
                problems.append(f"{cid}: task: {text}")
        if "files" in case and _target_list(case["files"]) is None:
            problems.append(f"{cid}: files: expected a list of paths")
        return problems
    task = case.get("task")
    if not isinstance(task, str):
        problems.append(f"{cid}: task: expected text")
    elif task.lstrip().startswith("-"):
        problems.append(f"{cid}: task: must not start with '-'")
    else:
        problem = text_problem(task, allow_semicolon=True)
        if problem is not None:
            problems.append(f"{cid}: task: {problem}")
    problems.extend(_expected_problems(cid, case.get("expected")))
    return problems


def scenario_problems(cases: Sequence[Mapping], *, project: bool = False) -> list[str]:
    """Every rule one scenario list breaks (AC-51); empty list when valid."""
    problems: list[str] = []
    seen: set[str] = set()
    for case in cases:
        cid = case.get("id") if isinstance(case, Mapping) else None
        if isinstance(cid, str) and cid:
            if cid in seen:
                problems.append(f"duplicate case id: {cid}")
                continue
            seen.add(cid)
        problems.extend(_case_problems(case, project))
    return problems


def load_scenarios(path: Path, *, project: bool = False) -> list[dict]:
    """Read and validate one scenario file; raises ``ValueError`` naming it."""
    path = Path(path)
    name = path.name
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"{name}: cannot read: {exc}") from exc
    try:
        data = yaml_safe_load(raw)
    except yaml.YAMLError as exc:
        raise ValueError(f"{name}: invalid YAML: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ValueError(f"{name}: expected a mapping with schema and cases")
    schema = data.get("schema", SCENARIO_SCHEMA)
    if isinstance(schema, bool) or schema != SCENARIO_SCHEMA:
        raise ValueError(
            f"{name}: unsupported schema {schema!r}, expected {SCENARIO_SCHEMA}")
    cases = data.get("cases")
    if not isinstance(cases, list):
        raise ValueError(f"{name}: cases: expected a list")
    problems = scenario_problems(cases, project=project)
    if problems:
        raise ValueError(f"{name}: " + "; ".join(problems))
    return [dict(case) for case in cases]


def owned_triggers(model, pipelines) -> dict[str, list[str]]:
    """Every routed trigger grouped by owner (role or ``pipeline:<name>``)."""
    grouped: dict[str, list[str]] = {}
    for owner, trigger in _owned_triggers(model, pipelines):
        grouped.setdefault(owner, []).append(trigger)
    return grouped


def trigger_situation(task: str, allowed: Collection[str],
                      triggers: Mapping[str, Sequence[str]]) -> tuple[str, tuple[str, ...]]:
    """How the triggers alone point for *task*: ``(situation, other owners hit)``."""
    hit = {owner for owner, own in triggers.items() if trigger_hits(task, own)}
    others = tuple(sorted(hit - set(allowed)))
    if hit & set(allowed):
        return ("mehrdeutig" if others else "eindeutig"), others
    return ("irreführend" if others else "kein Treffer"), others


def _entry_resolves(entry: Mapping[str, Any], right_hits: list[tuple[str, str]],
                    other: str, other_triggers: Sequence[str], model) -> bool:
    """Whether *entry* pairs a hit of the correct target with *other*."""
    if not isinstance(entry, Mapping):
        return False
    pair = entry.get("pair")
    for owner, trigger in right_hits:
        for other_trigger in other_triggers:
            rule = match_triggers(trigger, other_trigger)
            if rule is None:
                continue
            for left, right in (
                ((owner, trigger), (other, other_trigger)),
                ((other, other_trigger), (owner, trigger)),
            ):
                collision = Collision(rule, left, right)
                if collision.pair == pair and is_resolved(collision, entry, model):
                    return True
    return False


def _all_resolved(task: str, allowed: Collection[str], others: tuple[str, ...],
                  triggers: Mapping[str, Sequence[str]],
                  entries: Sequence[Mapping], model) -> bool:
    """Whether every other owner is covered by a checked collision entry."""
    if not others or not entries:
        return False
    right_hits = [
        (owner, trigger)
        for owner in sorted(allowed)
        if owner != _ASK
        for trigger in trigger_hits(task, triggers.get(owner, ()))
    ]
    if not right_hits:
        return False
    for other in others:
        other_triggers = triggers.get(other, ())
        if not any(_entry_resolves(entry, right_hits, other, other_triggers, model)
                   for entry in entries):
            return False
    return True


def _check_selection_case(cid: str, case: Mapping, model,
                          known_targets: Collection[str]) -> list[str]:
    """Compare one selection case exactly against ``select_specialists`` (IC-15)."""
    if _selection_problems(cid, case):
        return []                                    # already reported by scenario_problems
    expected = case["expected"]
    specialists = list(expected["specialists"])
    active_roles = case.get("active_roles")
    candidates = [*specialists, *(active_roles or ())]
    for role in candidates:
        if role not in known_targets:
            return [f"{cid}: unknown target {role!r}"]
    active_model = (replace(model, targets=tuple(active_roles))
                    if active_roles is not None else model)
    try:
        result = select_specialists(
            active_model, case["selection"], files=list(case["files"]),
            size=case.get("size"), complexity=case.get("complexity"))
    except ValueError as exc:
        return [f"{cid}: selection: {exc}"]
    if tuple(specialists) != result.roles:
        return [
            f"{cid}: expected specialists {specialists}, got {list(result.roles)}"]
    return []


def _is_active_target(target: str, model, pipelines: Mapping[str, Mapping]) -> bool:
    if target == _ASK:
        return True
    if target.startswith("pipeline:"):
        name = target.split(":", 1)[1]
        pipeline = pipelines.get(name)
        return isinstance(pipeline, Mapping) and bool(pipeline.get("signal_keywords"))
    return target in model.targets


def check_scenarios(cases, model, pipelines, *, known: Collection[str],
                    entries: Sequence[Mapping] = (), baseline: Mapping | None = None
                    ) -> CheckReport:
    """Rule-level check of *cases* against *model* and effective *pipelines*."""
    errors: list[str] = list(scenario_problems(cases))
    known_targets = set(known) | {_ASK}
    triggers = owned_triggers(model, pipelines)
    counts = {situation: 0 for situation in SITUATIONS}
    heldout = {situation: 0 for situation in SITUATIONS}
    clarify = {situation: 0 for situation in SITUATIONS}
    seen_cases: dict[str, str] = {}
    skipped: list[str] = []
    resolved = 0
    misleading: list[tuple[str, tuple[str, ...]]] = []

    for case in cases:
        if not isinstance(case, Mapping):
            continue
        cid = case.get("id")
        if not isinstance(cid, str) or not cid:
            continue
        if is_selection_case(case):
            errors.extend(_check_selection_case(cid, case, model, known_targets))
            continue
        if is_rating_case(case):
            if _rating_form(case) is None:
                problem = _rating_problem(case, model)
                if problem:
                    errors.append(f"{cid}: {problem}")
            continue
        task = case.get("task")
        expected = case.get("expected")
        if not isinstance(task, str) or not isinstance(expected, Mapping):
            continue
        target = expected.get("target")
        if not isinstance(target, str) or not target:
            continue
        accept = _target_list(expected.get("accept", [])) or []
        forbidden = _target_list(expected.get("not", [])) or []
        targets = [target, *accept, *forbidden]
        unknown = [name for name in targets if name not in known_targets]
        if unknown:
            errors.append(f"{cid}: unknown target {unknown[0]!r}")
            continue
        if not _is_active_target(target, model, pipelines):
            skipped.append(cid)
            continue
        allowed = {target, *accept}
        situation, others = trigger_situation(task, allowed, triggers)
        seen_cases[cid] = situation
        if situation == "mehrdeutig" and _all_resolved(
                task, allowed, others, triggers, entries, model):
            resolved += 1
        if target == _ASK:
            clarify[situation] += 1
        elif case.get("heldout") is True:
            heldout[situation] += 1
        else:
            counts[situation] += 1
            if situation == "irreführend":
                misleading.append((cid, others))

    allowed_misleading = 0
    if baseline is not None:
        raw = baseline.get("irreführend", 0)
        allowed_misleading = raw if isinstance(raw, int) and not isinstance(raw, bool) else 0
    if counts["irreführend"] > allowed_misleading:
        ids = ", ".join(cid for cid, _ in misleading)
        owners = sorted({owner for _, others in misleading for owner in others})
        wrong = f", wrong owners: {', '.join(owners)}" if owners else ""
        errors.append(
            f"irreführend: {counts['irreführend']} cases exceed the baseline of"
            f" {allowed_misleading}: {ids}{wrong}")
    return CheckReport(
        errors=tuple(errors),
        skipped=tuple(skipped),
        counts=counts,
        heldout=heldout,
        clarify=clarify,
        resolved=resolved,
        cases=seen_cases,
    )
