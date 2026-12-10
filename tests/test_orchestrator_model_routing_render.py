"""Render variables and prompt-pool budget for orchestrator model routing.

SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-6 / AC-1 / AC-14.

``variables._model_routing_flags`` derives the ``ORCH_MODEL_*`` /
``ORCH_DYNAMIC_*`` render state; ``variables._model_pool_block`` renders the
prompt pool (only active sources, tier names carry their resolved model ID) and
enforces ``MODEL_POOL_LIMITS`` for the compact and full profile.

Every new conditional is registered in ``_FALSE_DEFAULT_CONDITIONALS`` AND in
the strip whitelist, so an absent variable reads as inactive (the historic
branch survives) instead of keeping both ``{{#if}}`` branches. The two value
variables (``ORCH_MODEL_FIXED``, ``ORCH_MODEL_POOL_BLOCK``) are never used as
conditionals.

Run: python3 -m pytest tests/test_orchestrator_model_routing_render.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.variables import (  # noqa: E402
    MODEL_POOL_LIMITS,
    _FALSE_DEFAULT_CONDITIONALS,
    _model_pool_block,
    _model_routing_flags,
    strip_inactive_conditional_blocks,
)

_PROVIDER = "Alpha"

#: Boolean gates of the model-routing render state (IC-6). Exactly these are
#: ``{{#if}}``-safe; the two value variables below never are.
_BOOLEAN_FLAGS = (
    "ORCH_MODEL_ROUTING_DECIDES",
    "ORCH_MODEL_ROUTING_EFFECTIVE",
    "ORCH_MODEL_ROUTING_DEGRADED",
    "ORCH_MODEL_FIXED_SET",
    "ORCH_DYNAMIC_TIERS",
    "ORCH_DYNAMIC_FREE",
    "ORCH_DYNAMIC_PREFERRED",
)

#: Values, never gates (RVW-OMR-08): a non-empty model ID is not "true".
_VALUE_FLAGS = ("ORCH_MODEL_FIXED", "ORCH_MODEL_POOL_BLOCK")


def _provider_entry() -> dict:
    return {
        _PROVIDER: {
            "model-tiers": {"nano": "alpha-nano", "balanced": "alpha-balanced"},
            "free-models": [
                {"model": "alpha-free-1", "best_for": "Routine"},
                "alpha-free-2",
            ],
            "preferred-models": ["alpha-preferred-1"],
        }
    }


def _many_free(count: int, *, best_for: str = "") -> dict:
    entries: list = []
    for index in range(count):
        entry: dict = {"model": f"alpha-free-{index:02d}"}
        if best_for:
            entry["best_for"] = best_for
        entries.append(entry)
    return {_PROVIDER: {"free-models": entries}}


def _truncation_count(pool: str) -> int:
    match = re.search(r"… \((\d+) weitere gekürzt\)$", pool)
    assert match, f"missing truncation marker: {pool[-80:]!r}"
    return int(match.group(1))


def test_flags_default_inactive():
    flags = _model_routing_flags({}, _PROVIDER, {})

    assert {name: flags[name] for name in _BOOLEAN_FLAGS} == {
        name: "false" for name in _BOOLEAN_FLAGS
    }
    assert flags["ORCH_MODEL_FIXED"] == ""
    assert flags["ORCH_MODEL_POOL_BLOCK"] == ""

    # Absent => inactive: every boolean is a registered false-default gate ...
    for name in _BOOLEAN_FLAGS:
        assert name in _FALSE_DEFAULT_CONDITIONALS
    # ... and the values are never registered as conditionals.
    for name in _VALUE_FLAGS:
        assert name not in _FALSE_DEFAULT_CONDITIONALS

    # The historic (else) branch survives an unwired render.
    template = "{{#if ORCH_MODEL_ROUTING_DECIDES}}new{{else}}historic{{/if}}"
    assert strip_inactive_conditional_blocks(template, {}) == "historic"

    # No sources, no pool.
    assert _model_pool_block(_PROVIDER, {}, {}) == ""


def test_pool_contains_only_active_sources():
    provider_config = _provider_entry()

    full = _model_pool_block(_PROVIDER, provider_config, {})
    assert "- tiers: nano → alpha-nano; balanced → alpha-balanced" in full
    assert "- free: alpha-free-1 (Routine); alpha-free-2" in full
    assert "- preferred: alpha-preferred-1" in full

    no_free = _model_pool_block(
        _PROVIDER, provider_config, {"orchestrator": {"ignore-free": True}}
    )
    assert "- free:" not in no_free
    assert "- tiers:" in no_free
    assert "- preferred:" in no_free

    no_tiers = _model_pool_block(
        _PROVIDER, provider_config, {"orchestrator": {"ignore-tiers": True}}
    )
    assert "- tiers:" not in no_tiers
    assert "- free:" in no_tiers

    no_preferred = _model_pool_block(
        _PROVIDER, provider_config, {"orchestrator": {"ignore-preferred": True}}
    )
    assert "- preferred:" not in no_preferred
    assert "- free:" in no_preferred

    # An empty source is never rendered as an empty line.
    assert _model_pool_block(_PROVIDER, {_PROVIDER: {"model-tiers": {}}}, {}) == ""


def test_tier_line_carries_resolved_model_id():
    provider_config = {
        _PROVIDER: {
            "model-tiers": {"fast": "alpha-fast-model", "nano": "alpha-nano-model"}
        }
    }

    pool = _model_pool_block(_PROVIDER, provider_config, {})

    # _TIER_SEQUENCE order, each tier mapped to its resolved model ID.
    assert pool == "- tiers: nano → alpha-nano-model; fast → alpha-fast-model"


def test_pool_truncates_compact_budget():
    assert MODEL_POOL_LIMITS["compact"] == (20, 1600)
    config = {"context-profile": "compact"}

    # Entry budget: 30 entries -> 20 kept, 10 announced as dropped.
    pool = _model_pool_block(_PROVIDER, _many_free(30), config)
    assert len(pool) <= 1600
    assert pool.count("alpha-free-") == 20
    assert pool.endswith("… (10 weitere gekürzt)")

    # Character budget: 20 entries with a 120-char best_for each overflow the
    # 1600-char limit even though the entry count alone would fit.
    long_best_for = "x" * 120
    pool = _model_pool_block(_PROVIDER, _many_free(20, best_for=long_best_for), config)
    assert len(pool) <= 1600
    kept = pool.count("alpha-free-")
    assert kept < 20
    assert _truncation_count(pool) == 20 - kept


def test_pool_truncates_full_budget():
    assert MODEL_POOL_LIMITS["full"] == (40, 4000)

    # Default profile is full.
    pool = _model_pool_block(_PROVIDER, _many_free(50), {})
    assert len(pool) <= 4000
    assert pool.count("alpha-free-") == 40
    assert pool.endswith("… (10 weitere gekürzt)")

    long_best_for = "y" * 120
    pool = _model_pool_block(_PROVIDER, _many_free(40, best_for=long_best_for), {})
    assert len(pool) <= 4000
    kept = pool.count("alpha-free-")
    assert kept < 40
    assert _truncation_count(pool) == 40 - kept
