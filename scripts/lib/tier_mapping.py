"""Abstract tier vocabulary and tier-preset loading.

Tier-mapping responsibility split out of ``roles.py`` (issue #1556): the
ordered abstract tier sequence, the SE-focus upgrade helper and the cached
``config/tier-presets.yaml`` loader. Pure data + helpers, provider-agnostic by
construction. ``roles.py`` re-exports every name for backward compatibility.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .io import _load_yaml_or_json

# Abstract tier names defined in role-defaults.yaml
_KNOWN_TIERS = {"nano", "fast", "balanced", "powerful", "max", "ultra"}
_TIER_SEQUENCE = ["nano", "fast", "balanced", "powerful", "max", "ultra"]


@lru_cache(maxsize=None)
def load_tier_presets(agent_meta_root: Path) -> dict:
    # ponytail: process-lifetime cache — file is framework config, never
    # rewritten mid-run, and every caller only reads the result (never
    # mutates it in place). Cuts ~316 redundant yaml.safe_load() calls per
    # full multi-provider render down to one per unique root (issue #553).
    presets_path = agent_meta_root / "config" / "tier-presets.yaml"
    data, _ = _load_yaml_or_json(presets_path)
    return data or {}


def _upgrade_tier(tier: str, steps: int) -> str:
    if tier not in _TIER_SEQUENCE:
        return tier
    idx = _TIER_SEQUENCE.index(tier)
    new_idx = min(len(_TIER_SEQUENCE) - 1, idx + steps)
    return _TIER_SEQUENCE[new_idx]
