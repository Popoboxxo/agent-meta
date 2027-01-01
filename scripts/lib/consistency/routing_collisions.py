"""Trigger collision pairs of intent routing (IC-9, AC-22, AC-23, AC-25).

Pure comparison of every routed trigger of different owners; the callers decide
which findings to raise, resolve or baseline (stage 4 plan, task 2 onwards).
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

if __package__ in (None, ""):  # pragma: no cover - direct script invocation
    _SCRIPTS_DIR = Path(__file__).resolve().parents[2]
    if str(_SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS_DIR))
    from lib.consistency.report import Finding, Severity
    from lib.consistency.template_rubric import (
        BaselineUnavailableError, load_baseline_entries)
    from lib.pipelines import effective_signal_pipelines, load_quality_pipelines
    from lib.routing_manifest import RoutingModel, framework_routing_model
    from lib.routing_text import _shown, match_triggers
else:
    from .report import Finding, Severity
    from .template_rubric import BaselineUnavailableError, load_baseline_entries
    from ..pipelines import effective_signal_pipelines, load_quality_pipelines
    from ..routing_manifest import RoutingModel, framework_routing_model
    from ..routing_text import _shown, match_triggers

CHECK_COLLISION = "routing.collision"
CHECK_BASELINE = "routing.collision-baseline"
BASELINE_RELPATH = "config/routing/collision-baseline.yaml"
BASELINE_SCHEMA = 1

_RULES = ("exact", "token", "substring")

# Severity of an unbaselined pair per surface and rule (IC-9); None = no finding.
_SEVERITY = {
    "framework": {"exact": "ERROR", "token": "ERROR", "substring": "WARNING"},
    "validate": {"exact": "ERROR", "token": "WARNING", "substring": "INFO"},
    "sync": {"exact": "WARNING", "token": "INFO", "substring": None},
    "admin": {"exact": "ERROR", "token": "WARNING", "substring": "WARNING"},
}

# Severity of an unusable baseline entry (missing/stale/unbacked) per surface.
_BASELINE_SEVERITY = {
    "framework": "ERROR", "validate": "ERROR", "sync": "WARNING", "admin": "ERROR",
}

_RANK = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}

_PROJECT_ENTRIES = "routing-overrides.resolved-collisions"
_PROJECT_FILE = ".meta-config/project.yaml"
_JSON_LINE_BREAKS = re.compile("[\x7f-\x9f\u2028\u2029]")


@dataclass(frozen=True)
class Collision:
    """Two triggers of different owners that overlap (IC-9)."""

    rule: str                       # "exact" | "token" | "substring"
    left: tuple[str, str]           # (owner, trigger); pipeline as "pipeline:<name>"
    right: tuple[str, str]

    @property
    def pair(self) -> str:
        return " ~ ".join(f"{owner}:{trigger}" for owner, trigger in (self.left, self.right))


def _owned_triggers(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> list[tuple[str, str]]:
    """Every routed trigger per owner, casefold duplicates collapsed once."""
    owned: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(owner: str, trigger: str) -> None:
        key = (owner, trigger.casefold())
        if key not in seen:
            seen.add(key)
            owned.append((owner, trigger))

    for role, info in model.roles.items():
        if (info.get("routing") or {}).get("addressability", "keyword") != "keyword":
            continue
        for trigger in (info.get("routing") or {}).get("triggers") or []:
            _add(role, trigger)
    for name, pipeline in pipelines.items():
        for signal in pipeline.get("signal_keywords") or []:
            _add(f"pipeline:{name}", signal)
    return sorted(owned)


def find_collisions(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> list[Collision]:
    """Every overlapping trigger pair of different owners, strongest rule only."""
    found = []
    for left, right in itertools.combinations(_owned_triggers(model, pipelines), 2):
        if left[0] != right[0]:
            rule = match_triggers(left[1], right[1])
            if rule:
                found.append(Collision(rule, left, right))
    return found


def _routing(model: RoutingModel, owner: str) -> Mapping[str, Any]:
    return (model.roles.get(owner) or {}).get("routing") or {}


def is_resolved(collision: Collision, entry: Mapping[str, str], model: RoutingModel) -> bool:
    """Whether the data really back the reason an entry names."""
    (left, _), (right, _) = collision.left, collision.right
    kind = entry.get("resolved_by")
    if kind == "accepted":
        return bool(str(entry.get("reason") or "").strip())
    if kind == "not_for":
        return any(case.get("delegate_to") == other
                   for owner, other in ((left, right), (right, left))
                   for case in _routing(model, owner).get("not_for") or [])
    if kind == "priority" and not any(o.startswith("pipeline:") for o in (left, right)):
        return (_routing(model, left).get("priority") or 50) != (
            _routing(model, right).get("priority") or 50)
    return False


def _stock_key(entry: tuple[str, str]) -> tuple[str, str]:
    owner, trigger = entry
    return owner, trigger.casefold()


def _quoted(value: object) -> str:
    """JSON string, which is a valid YAML double-quoted scalar."""
    dumped = json.dumps(str(value), ensure_ascii=False)
    return _JSON_LINE_BREAKS.sub(lambda match: f"\\u{ord(match[0]):04x}", dumped)


def _entry_text(pair: str) -> str:
    """Ready-to-paste baseline entry for ``pair``."""
    return f"- {{pair: {_quoted(pair)}}}"


@dataclass(frozen=True)
class _Evaluation:
    """Collisions in scope, their findings and the entries seen per pair."""

    collisions: list[Collision]
    items: list[tuple[str, Finding]]
    by_pair: Mapping[str, list[Mapping[str, str]]]
    open_counts: Mapping[str, int]


def _evaluate_collisions(
    model: RoutingModel,
    pipelines: Mapping[str, Mapping],
    entries: Sequence[Mapping[str, str]],
    *,
    surface: str,
    stock: Collection[tuple[str, str]] = (),
) -> _Evaluation:
    """The one place that scopes pairs, filters stock and rates severity (IC-9)."""
    severity = _SEVERITY[surface]
    baseline_severity = Severity(_BASELINE_SEVERITY[surface])
    is_framework = surface == "framework"
    # A stale or duplicate entry is an error in the framework, a warning in a project.
    entry_severity = Severity.ERROR if is_framework else Severity.WARNING
    file = BASELINE_RELPATH if is_framework else _PROJECT_FILE
    target = BASELINE_RELPATH if is_framework else _PROJECT_ENTRIES
    stock_keys = {_stock_key(item) for item in stock}
    all_collisions = find_collisions(model, pipelines)
    collisions = [
        collision for collision in all_collisions
        if any(_stock_key(side) not in stock_keys
               for side in (collision.left, collision.right))]
    stock_pairs = {collision.pair for collision in all_collisions
                   if all(_stock_key(side) in stock_keys
                          for side in (collision.left, collision.right))}
    by_pair: dict[str, list[Mapping[str, str]]] = {}
    for entry in entries:
        by_pair.setdefault(str(entry.get("pair") or ""), []).append(entry)

    items: list[tuple[str, Finding]] = []
    open_counts = {rule: 0 for rule in _RULES}
    for collision in collisions:
        matching = by_pair.get(collision.pair) or []
        if not matching:
            level = severity[collision.rule]
            if level:
                hint = (f"Sharpen one of the triggers or add {_entry_text(collision.pair)}"
                        f" to {target}")
                if is_framework:
                    hint += ("; or measure the baseline with "
                             "'python3 scripts/lib/consistency/routing_collisions.py --write'"
                             " (review decision)")
                items.append((collision.pair, Finding(
                    Severity(level), CHECK_COLLISION, file,
                    f"{collision.rule} collision: {_pair_text(collision)}", hint)))
            continue
        if len(matching) > 1:
            items.append((collision.pair, Finding(
                entry_severity, CHECK_BASELINE, file,
                f"duplicate entry for {_quoted(collision.pair)} ({len(matching)} entries)",
                "Keep exactly one entry per pair")))
        entry = matching[0]
        kind = entry.get("resolved_by")
        if not kind:
            if is_framework:
                open_counts[collision.rule] += 1
            else:
                items.append((collision.pair, Finding(
                    baseline_severity, CHECK_BASELINE, file,
                    f"entry for {_quoted(collision.pair)} needs 'resolved_by'"
                    " (not_for, priority or accepted)",
                    "Name a reason the routing data backs, or remove the entry")))
        elif not is_resolved(collision, entry, model):
            items.append((collision.pair, Finding(
                baseline_severity, CHECK_BASELINE, file,
                f"entry for {_quoted(collision.pair)} says resolved_by"
                f" {_shown(kind)}, but the routing data does not back it",
                "Fix the routing data or switch the entry to a reason it supports")))
    known = {collision.pair for collision in collisions}
    stale_hint = (
        "Regenerate with 'python3 scripts/lib/consistency/routing_collisions.py --write'"
        if is_framework else f"Remove it from {_PROJECT_ENTRIES}")
    for pair, matching in by_pair.items():
        if pair in known:
            continue
        message = (f"entry {_quoted(pair)} names a framework stock pair, which needs"
                   " no project entry; remove it" if pair in stock_pairs else
                   f"entry {_quoted(pair)} matches no collision any more; remove it")
        for _entry in matching:
            items.append((pair, Finding(
                entry_severity, CHECK_BASELINE, file, message, stale_hint)))
    return _Evaluation(collisions, items, by_pair, open_counts)


def check_routing_collisions(
    model: RoutingModel,
    pipelines: Mapping[str, Mapping],
    entries: Sequence[Mapping[str, str]],
    *,
    surface: str,
    stock: Collection[tuple[str, str]] = (),
) -> list[Finding]:
    """Findings of every collision for one surface (IC-9, AC-23).

    ``stock`` is the known framework text in the project scope; a pair whose
    both sides are stock belongs to the framework and stays silent here.
    """
    result = _evaluate_collisions(
        model, pipelines, entries, surface=surface, stock=stock)
    items = list(result.items)
    if surface == "framework" and sum(result.open_counts.values()):
        summary = ", ".join(f"{rule} {result.open_counts[rule]}" for rule in _RULES)
        items.append(("", Finding(
            Severity.INFO, CHECK_COLLISION, BASELINE_RELPATH,
            f"known routing collisions: {summary}",
            "Known pairs show only in this sum line; every new pair is a finding")))
    items.sort(key=lambda item: (_RANK[item[1].severity], item[0], item[1].message))
    return [finding for _pair, finding in items]


def collision_hints(
    model: RoutingModel,
    pipelines: Mapping[str, Mapping],
    entries: Sequence[Mapping[str, str]],
    *,
    stock: Collection[tuple[str, str]] = (),
    surface: str = "admin",
) -> list[dict[str, Any]]:
    """Collision hints of the project scope for model and preview (IC-9, IC-11).

    Uses the same scope, stock filter and severity evaluation as
    :func:`check_routing_collisions`, so lint and hints never drift apart. A
    pair without a finding is ``INFO`` (resolved by an entry, or no finding on
    this surface). Output per hint: ``pair``, ``rule``, ``left``, ``right``,
    ``severity`` and ``resolvable_by``.
    """
    scoped = _scope_to_targets(model)
    result = _evaluate_collisions(
        scoped, pipelines, entries, surface=surface, stock=stock)
    highest: dict[str, Severity] = {}
    for pair, finding in result.items:
        current = highest.get(pair)
        if current is None or _RANK[finding.severity] < _RANK[current]:
            highest[pair] = finding.severity
    severity = _SEVERITY[surface]
    hints = []
    for collision in result.collisions:
        found = highest.get(collision.pair)
        if found is not None:
            level = found.value
        elif result.by_pair.get(collision.pair):
            level = "INFO"
        else:
            level = severity[collision.rule] or "INFO"
        resolvable = next(
            (kind for kind in ("not_for", "priority")
             if is_resolved(collision, {"resolved_by": kind}, scoped)),
            "accepted")
        hints.append({
            "pair": collision.pair,
            "rule": collision.rule,
            "left": list(collision.left),
            "right": list(collision.right),
            "severity": level,
            "resolvable_by": resolvable,
        })
    rank = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    hints.sort(key=lambda hint: (rank.get(hint["severity"], 3), hint["pair"]))
    return hints


def _pair_text(collision: Collision) -> str:
    """Both owners and triggers, each escaped and shortened for messages."""
    left, right = collision.left, collision.right
    return (f"{_shown(left[0])}:{_shown(left[1])}"
            f" ~ {_shown(right[0])}:{_shown(right[1])}")


def _framework_collisions(agent_meta_root: Path) -> list[Collision]:
    root = Path(agent_meta_root)
    return find_collisions(framework_routing_model(root), load_quality_pipelines(str(root)))


def load_collision_baseline(agent_meta_root: Path) -> list[dict[str, str]]:
    """Load the framework baseline entries (fail-closed on a broken file).

    Raises:
        BaselineUnavailableError: file missing, unreadable or malformed.
    """
    path = Path(agent_meta_root) / BASELINE_RELPATH
    return load_baseline_entries(path, BASELINE_RELPATH, required=("pair",))


def open_entry_counts(agent_meta_root: Path) -> dict[str, int]:
    """Number of open (no ``resolved_by``) baseline entries per rule."""
    rules = {collision.pair: collision.rule
             for collision in _framework_collisions(agent_meta_root)}
    counts = {rule: 0 for rule in _RULES}
    for entry in load_collision_baseline(agent_meta_root):
        if entry.get("resolved_by"):
            continue
        rule = rules.get(str(entry.get("pair") or ""))
        if rule:
            counts[rule] += 1
    return counts


def framework_collision_findings(agent_meta_root: Path) -> list[Finding]:
    """Collision findings of the framework repository (surface ``framework``)."""
    root = Path(agent_meta_root)
    try:
        entries = load_collision_baseline(root)
    except BaselineUnavailableError as exc:
        return [Finding(
            Severity.ERROR, CHECK_BASELINE, BASELINE_RELPATH,
            f"routing collision baseline unavailable: {exc}",
            "Generate the baseline with "
            "'python3 scripts/lib/consistency/routing_collisions.py --write'")]
    return check_routing_collisions(
        framework_routing_model(root), load_quality_pipelines(str(root)),
        entries, surface="framework")


def project_collision_entries(config: Mapping[str, Any]) -> list[Mapping[str, str]]:
    """Read ``routing-overrides.resolved-collisions`` tolerantly (IC-9).

    Tolerant reading for the lint paths: a malformed block yields no entries
    instead of crashing. The resolver checks the shape on save
    (``_check_resolved_collisions`` in ``routing_manifest.py``) and reports
    ``routing.invalid-entry`` there.
    """
    if not isinstance(config, Mapping):
        return []
    overrides = config.get("routing-overrides")
    if not isinstance(overrides, Mapping):
        return []
    raw = overrides.get("resolved-collisions")
    if not isinstance(raw, list):
        return []
    return [entry for entry in raw if isinstance(entry, Mapping)]


def framework_stock(agent_meta_root: Path) -> list[tuple[str, str]]:
    """Every trigger text the framework owns: roles, fragments and pipeline signals."""
    root = Path(agent_meta_root)
    framework = framework_routing_model(root)
    stock = [(role, trigger)
             for role, info in framework.roles.items()
             for trigger in ((info.get("routing") or {}).get("triggers") or [])]
    for name, pipeline in load_quality_pipelines(str(root)).items():
        stock += [(f"pipeline:{name}", signal)
                  for signal in (pipeline.get("signal_keywords") or [])]
    return stock


def _scope_to_targets(model: RoutingModel) -> RoutingModel:
    """Restrict the model to the active target roles (framework roles stay out)."""
    targets = set(model.targets)
    if all(name in targets for name in model.roles):
        return model
    return replace(model, roles={
        name: info for name, info in model.roles.items() if name in targets})


def project_collision_findings(
    agent_meta_root: Path,
    config: Mapping[str, Any],
    model: RoutingModel,
    active_set,
    *,
    surface: str,
    stock: Collection[tuple[str, str]] | None = None,
) -> list[Finding]:
    """Collision findings of a project for ``validate``, ``sync`` or ``admin`` (IC-9, AC-26).

    Only active target roles count; pairs whose both triggers are framework
    stock stay silent, so an override repeating framework triggers never
    reports against the project. ``stock`` lets a caller that already built
    the framework text pass it in instead of rebuilding it per call.
    """
    root = Path(agent_meta_root)
    return check_routing_collisions(
        _scope_to_targets(model),
        effective_signal_pipelines(root, config, active_set),
        project_collision_entries(config),
        surface=surface,
        stock=framework_stock(root) if stock is None else stock,
    )


def check_project_collisions(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
    *,
    agent_meta_root: Path,
    config: Mapping[str, Any],
    model: RoutingModel | None,
) -> list[Finding]:
    """Sync-end adapter: project collision findings on the ``sync`` surface."""
    if model is None:
        return []
    return project_collision_findings(
        agent_meta_root, config, model, active_set, surface="sync")


def _render_entry(entry: Mapping[str, str]) -> str:
    fields = [f"pair: {_quoted(entry['pair'])}"]
    for key in ("resolved_by", "reason"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            fields.append(f"{key}: {_quoted(value)}")
    return "  - {" + ", ".join(fields) + "}"


def _render_baseline(entries: Sequence[Mapping[str, str]], counts: Mapping[str, int],
                     measured: str) -> str:
    numbers = ", ".join(f"{rule}: {counts[rule]}" for rule in _RULES)
    lines = [
        "# Gemessen, nicht erfunden: erzeugt von "
        "`python3 scripts/lib/consistency/routing_collisions.py --write`.",
        "# Nur schrumpfen. Jede Vergrößerung ist eine Review-Entscheidung (Pin im Test).",
        f"schema: {BASELINE_SCHEMA}",
        f'measured: "{measured}"',
        f"pairs: {{{numbers}}}",
    ]
    if entries:
        lines.append("entries:")
        lines += [_render_entry(entry) for entry in entries]
    else:
        lines.append("entries: []")
    return "\n".join(lines) + "\n"


def write_collision_baseline(agent_meta_root: Path, *, measured: str | None = None) -> Path:
    """Measure the framework pairs and write the baseline, sorted, one line per pair.

    Existing entries keep their ``resolved_by`` and ``reason``; pairs that no
    longer collide disappear, new pairs join without ``resolved_by``.
    """
    root = Path(agent_meta_root)
    path = root / BASELINE_RELPATH
    collisions = sorted(_framework_collisions(root), key=lambda collision: collision.pair)
    existing: dict[str, Mapping[str, str]] = {}
    if path.exists():
        existing = {str(entry["pair"]): entry for entry in load_collision_baseline(root)}
    entries = [existing.get(collision.pair, {"pair": collision.pair}) for collision in collisions]
    counts = {rule: 0 for rule in _RULES}
    for collision in collisions:
        counts[collision.rule] += 1
    rendered = _render_baseline(
        entries, counts, measured if measured is not None else date.today().isoformat())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    return path


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure and write the routing collision baseline (IC-9).")
    parser.add_argument(
        "--write",
        action="store_true",
        help="measure trigger collisions and write config/routing/collision-baseline.yaml",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[3],
        help="agent-meta repository root",
    )
    parser.add_argument(
        "--measured",
        default=None,
        help="override the measured date (ISO date, default: today)",
    )
    args = parser.parse_args(argv)
    if not args.write:
        parser.print_help()
        return 2
    try:
        print(write_collision_baseline(args.root, measured=args.measured))
    except BaselineUnavailableError as exc:
        print(f"BaselineUnavailableError: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised via CLI
    raise SystemExit(_cli())
