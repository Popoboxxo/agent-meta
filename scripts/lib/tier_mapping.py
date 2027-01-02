"""Abstract tier vocabulary and tier-preset loading.

Tier-mapping responsibility split out of ``roles.py`` (issue #1556): the
ordered abstract tier sequence, the SE-focus upgrade helper and the cached
``config/tier-presets.yaml`` loader. Also owns the ``model_range`` tier
vocabulary (issue #960): rank lookups over the single ``_TIER_SEQUENCE``
ladder, tier clamping into a ``[min, max]`` bracket, inward preset
normalization of bracket bounds, bracket lookup from a project config and the
recommended ``MODEL_RANGE_DEFAULT`` table. Pure data + helpers, provider-agnostic
by construction, no I/O in the model-range helpers and no import from
``config.py`` (cycle-free). ``roles.py`` re-exports every name for backward
compatibility.
"""
from __future__ import annotations

from collections.abc import Container
from functools import lru_cache
from pathlib import Path

from .io import _load_yaml_or_json

# Abstract tier names defined in role-defaults.yaml
_TIER_SEQUENCE = ["nano", "fast", "balanced", "powerful", "max", "ultra"]
# Derived from the single ladder above -- never a second tier list.
_KNOWN_TIERS = set(_TIER_SEQUENCE)

# Task size classes of the model_range policy (S/M/L/XL, canonical schema enum).
MODEL_RANGE_SIZES: tuple[str, ...] = ("S", "M", "L", "XL")

# Rank table derived from the single tier ladder above (never a second table).
TIER_RANK = {tier: i for i, tier in enumerate(_TIER_SEQUENCE)}

# Default file limits per task size (XL ``None`` = unlimited); config.py
# re-exports both names.
DEFAULT_TASK_SIZE_LIMITS: dict = {"S": 2, "M": 8, "L": 20, "XL": None}


def task_size_limits(config: object) -> dict:
    """File limits per task size; a malformed value keeps its default. Never raises."""
    block = config
    for key in ("orchestrator", "delegation", "task-sizes"):
        block = block.get(key) if isinstance(block, dict) else None
    raw, sizes = block if isinstance(block, dict) else {}, dict(DEFAULT_TASK_SIZE_LIMITS)
    for name in sizes:
        value = raw.get(name, sizes[name])
        if (value is None and name == "XL") or (type(value) is int and value >= 1):
            sizes[name] = value
    return sizes

# Recommended S/M/L/XL -> tier bracket (plan decision P2). Calibrated so the
# four developer roles are fixed points of their own size; portable across all
# presets (nano..max, no ultra).
MODEL_RANGE_DEFAULT: dict[str, dict[str, str]] = {
    "S": {"min": "nano", "max": "balanced"},
    "M": {"min": "fast", "max": "powerful"},
    "L": {"min": "balanced", "max": "max"},
    "XL": {"min": "powerful", "max": "max"},
}


def tier_rank(tier: str) -> int | None:
    """Rank of an abstract tier, or ``None`` for an unknown token."""
    return TIER_RANK.get(tier)


def clamp_tier_to_range(tier: str, lo: str, hi: str) -> str:
    """Clamp ``tier`` into the rank bracket ``[lo, hi]``.

    Unknown tiers (or unknown bracket bounds) pass through unchanged, matching
    the pass-through contract of the tier resolver. ``lo == hi`` acts as a pin.
    An inverted bracket (``lo`` ranked above ``hi``) also passes ``tier``
    through unchanged: clamping would return a tier outside the requested
    range (issue #1593).
    """
    rank = tier_rank(tier)
    lo_rank = tier_rank(lo)
    hi_rank = tier_rank(hi)
    if rank is None or lo_rank is None or hi_rank is None or lo_rank > hi_rank:
        return tier
    clamped = min(max(rank, lo_rank), hi_rank)
    return _TIER_SEQUENCE[clamped]


def normalize_bracket_to_preset(
    lo: str, hi: str, preset_tiers: Container[str]
) -> tuple[str, str] | None:
    """Normalize bracket bounds inward against the active preset tiers.

    A missing ``lo`` moves up to the next tier present in the preset, a missing
    ``hi`` moves down to the closest one below. Returns ``None`` when the
    bracket is invalid (unknown tier, ``lo > hi``) or empty after normalization,
    so callers skip clamping instead of forcing a tier.
    """
    lo_rank = tier_rank(lo)
    hi_rank = tier_rank(hi)
    if lo_rank is None or hi_rank is None or lo_rank > hi_rank:
        return None
    preset_scope = preset_tiers or ()
    available = [
        tier
        for tier in _TIER_SEQUENCE
        if tier in preset_scope and lo_rank <= TIER_RANK[tier] <= hi_rank
    ]
    if not available:
        return None
    return (available[0], available[-1])


def _bracket_entry(block: dict, size_class: str) -> tuple[str, str] | None:
    """Extract a well-formed ``(min, max)`` pair from one model_range entry."""
    bracket = block.get(size_class)
    if not isinstance(bracket, dict):
        return None
    lo = bracket.get("min")
    hi = bracket.get("max")
    if not isinstance(lo, str) or not isinstance(hi, str) or not lo or not hi:
        return None
    return (lo, hi)


def resolve_bracket(
    project_config: dict, size_class: str | None
) -> tuple[str, str] | None:
    """Return the configured ``(min, max)`` bracket for ``size_class``.

    Reads the top-level ``model_range`` block of the project config. Missing
    block, size or malformed entry yields ``None``. Unknown size keys are not
    evaluated here (validator concern).
    """
    if not size_class or not isinstance(project_config, dict):
        return None
    block = project_config.get("model_range")
    if not isinstance(block, dict):
        return None
    return _bracket_entry(block, size_class)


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
