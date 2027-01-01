"""#1086h: optional ``routing.priority`` is only emitted, never resolved (Spec S9)."""
from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace

from scripts.lib import delegation_table
from scripts.lib.consistency import routing_collisions as rc
from scripts.lib.routing_source import load_routed_roles

_ROOT = Path(".")
_REAL = load_routed_roles(_ROOT)


def _roles_with(priorities: dict) -> dict:
    roles = copy.deepcopy(_REAL)
    for name, prio in priorities.items():
        roles[name].setdefault("routing", {})["priority"] = prio
        roles[name]["routing"].setdefault("triggers", []).append("zz-shared")
    return roles


def _rule(rules: dict, agent: str) -> dict:
    return next(r for r in rules["rules"] if r["agent"] == agent)


def test_rule_dict_carries_int_priority(monkeypatch):
    cfg = _roles_with({"developer": 10, "tester": 0})
    monkeypatch.setattr(delegation_table, "load_routed_roles", lambda _root: cfg)
    rules = delegation_table.get_routing_rules(_ROOT, {}, {})
    assert _rule(rules, "developer")["priority"] == 10
    assert _rule(rules, "tester")["priority"] == 0


def test_rule_dict_without_priority_has_no_key(monkeypatch):
    rules = delegation_table.get_routing_rules(_ROOT, {}, {})
    assert all("priority" not in r for r in rules["rules"])


def test_non_int_priority_ignored(monkeypatch):
    cfg = _roles_with({"developer": "x", "tester": True})
    monkeypatch.setattr(delegation_table, "load_routed_roles", lambda _root: cfg)
    rules = delegation_table.get_routing_rules(_ROOT, {}, {})
    assert "priority" not in _rule(rules, "developer")
    assert "priority" not in _rule(rules, "tester")


def _overlap(cfg, entries=()):
    model = SimpleNamespace(roles=cfg, targets=tuple(sorted(cfg)))
    return [f for f in rc.check_routing_collisions(
        model, {}, list(entries), surface="validate")
        if "zz-shared" in f.message]


def test_priority_alone_does_not_change_the_overlap_finding():
    base = _overlap(_roles_with({"developer": None, "tester": None}))
    with_prio = _overlap(_roles_with({"developer": 10, "tester": 0}))
    assert len(base) == len(with_prio) == 1
    assert with_prio[0].severity == base[0].severity


def test_priority_entry_resolves_only_with_different_priorities():
    entry = {"pair": "developer:zz-shared ~ tester:zz-shared", "resolved_by": "priority"}
    assert _overlap(_roles_with({"developer": 10, "tester": 0}), [entry]) == []
    assert _overlap(_roles_with({"developer": None, "tester": None}), [entry])
