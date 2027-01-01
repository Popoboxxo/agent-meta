"""Trigger collision pairs of intent routing (IC-9, AC-22).

Pure comparison of every routed trigger of different owners; the callers decide
which findings to raise, resolve or baseline (stage 4 plan, task 2 onwards).
"""
from __future__ import annotations

import itertools
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..routing_text import match_triggers

if TYPE_CHECKING:
    from ..routing_manifest import RoutingModel

CHECK_COLLISION = "routing.collision"
CHECK_BASELINE = "routing.collision-baseline"
BASELINE_RELPATH = "config/routing/collision-baseline.yaml"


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
    owned = [(role, trigger) for role, info in model.roles.items()
             if (info.get("routing") or {}).get("addressability", "keyword") == "keyword"
             for trigger in (info.get("routing") or {}).get("triggers") or []]
    return sorted(owned + [(f"pipeline:{name}", signal) for name, pipeline in pipelines.items()
                           for signal in pipeline.get("signal_keywords") or []])


def find_collisions(model: RoutingModel, pipelines: Mapping[str, Mapping]) -> list[Collision]:
    """Every overlapping trigger pair of different owners, strongest rule only."""
    found = []
    for left, right in itertools.combinations(_owned_triggers(model, pipelines), 2):
        if left[0] != right[0]:
            rule = match_triggers(left[1], right[1])
            if rule:
                found.append(Collision(rule, left, right))
    return found
