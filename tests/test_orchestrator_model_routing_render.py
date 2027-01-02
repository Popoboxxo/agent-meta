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

The second half renders ``agents/1-generic/orchestrator.md`` itself: the
``## 4a. Model routing (orchestrator-decides)`` section sits directly after §4
and before §5, appears only under ``model-routing: orchestrator-decides`` and
degrades loudly when the provider has no verified runtime model parameter.

Rebaseline (intent-routing stage 3, IC-5/AC-18, 2027-01-01): the plugin
fragments add ``Playwright`` (e2e-tester) and ``Graphify`` (explorer); the
slimming ``orchestrator.md`` golden was re-rendered and moves by exactly those
two routing lines, no template or version pin change.

Run: python3 -m pytest tests/test_orchestrator_model_routing_render.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.config import build_variables, load_config
from scripts.lib.log import SyncLog
from scripts.lib.providers import load_providers_config
from scripts.lib.variables import (  # noqa: E402
    MODEL_POOL_LIMITS,
    _FALSE_DEFAULT_CONDITIONALS,
    _model_pool_block,
    _model_routing_flags,
    strip_inactive_conditional_blocks,
    substitute,
)

_PROVIDER = "Alpha"

_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
_SLIMMING_GOLDEN = (
    _REPO_ROOT / "tests" / "fixtures" / "slimming-golden" / "orchestrator.md"
)

#: Release pin of the template before this task's documented bump (Minor: a new
#: optional section). Move it only together with a documented golden rebaseline.
_PREVIOUS_ORCHESTRATOR_VERSION = "8.15.0"

_SECTION_START = "## 4a. Model routing (orchestrator-decides)"
_SECTION_END = "## 5. Pre-delegation self-validation gate"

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


# ---------------------------------------------------------------------------
# Template render (IC-6): §4a between §4 and §5, gated, degrading loudly
# ---------------------------------------------------------------------------


def _routing_config(**orchestrator: object) -> dict:
    """Repo config with explicit ``orchestrator`` routing overrides."""
    config = load_config(_REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml")
    merged = dict(config)
    merged["orchestrator"] = {**(config.get("orchestrator") or {}), **orchestrator}
    return merged


def _render_template(
    config: dict,
    project_root: Path,
    *,
    provider: str = "Opencode",
    provider_config: dict | None = None,
) -> str:
    """Substitute + strip the real orchestrator template for one provider."""
    registry = (
        provider_config
        if provider_config is not None
        else load_providers_config(_REPO_ROOT)
    )
    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    variables.update(_model_routing_flags(config, provider, registry))
    rendered = substitute(
        _TEMPLATE.read_text(encoding="utf-8"),
        variables,
        "orchestrator.md",
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, variables)


def _section(text: str) -> str:
    start = text.index(_SECTION_START)
    end = text.index(_SECTION_END, start)
    return text[start:end]


def _template_version() -> str:
    frontmatter = _TEMPLATE.read_text(encoding="utf-8").split("\n---", 1)[0]
    match = re.search(r'^version:\s*"?([^"\n]+)"?', frontmatter, re.MULTILINE)
    assert match, "orchestrator template has no frontmatter version"
    return match.group(1)


def _semver(version: str) -> tuple[int, int, int]:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def _pin_lines(text: str) -> str:
    """Mask the two release pins so a golden diff shows body changes only."""
    return re.sub(
        r"^(version|generated-from):.*$", r"\1: <PIN>", text, flags=re.MULTILINE
    )


def test_section_absent_without_decides(tmp_path):
    """Default routing (``static``) keeps the historic bytes: no §4a."""
    rendered = _render_template(_routing_config(), tmp_path)

    assert _SECTION_START not in rendered
    assert "{{#if ORCH_MODEL_ROUTING_DECIDES}}" not in rendered
    # The insertion point survives: §4 and §5 are both present and in order.
    assert rendered.index("## 4. Developer tier selection") < rendered.index(
        _SECTION_END
    )


def test_section_renders_pool_and_rules(tmp_path):
    """``decides`` renders §4a between §4 and §5 with the real pool + rules."""
    rendered = _render_template(
        _routing_config(**{"model-routing": "orchestrator-decides"}), tmp_path
    )

    assert (
        rendered.index("## 4. Developer tier selection")
        < rendered.index(_SECTION_START)
        < rendered.index(_SECTION_END)
    )
    section = _section(rendered)
    assert "**Aktive Auswahlquellen:**" in section
    # Opencode seeds every source in config/ai-providers.yaml.
    assert "- tiers: " in section
    assert "- free: " in section
    assert "- preferred: " in section
    for rule in (
        "Wähle pro Delegation anhand von Komplexität, Rolle und Aufgabe aus dem Pool.",
        "`best_for` ist Entscheidungshilfe, kein Contract.",
        "`tier-override-policy.security-critical-roles`",
        "Ohne Runtime-Modell-Parameter ist dies **advisory**",
        "`model=<id> (source=<tier|free|preferred>, reason=<kurz>)`",
    ):
        assert rule in section
    # No pin configured -> no fixed-model line.
    assert "**Eigenes Modell (fixiert):**" not in section


def test_section_renders_degraded_note(tmp_path, monkeypatch):
    """A provider without a verified runtime model parameter degrades loudly."""
    config = _routing_config(**{"model-routing": "orchestrator-decides"})
    rendered = _render_template(config, tmp_path / "degraded", provider="Claude")

    section = _section(rendered)
    assert "> **Degradiert:**" in section
    assert "`runtime_model_override`" in section
    assert "Agent-Modell bleibt statisch" in section

    from scripts.lib import surface_view

    monkeypatch.setattr(
        surface_view,
        "resolve_runtime_model_capability",
        lambda *args, **kwargs: {
            "supported": True,
            "verified_state": "VERIFIED-RUNTIME",
        },
    )
    effective = _render_template(config, tmp_path / "effective", provider="Claude")
    assert "> **Degradiert:**" not in _section(effective)


def test_section_renders_fixed_model(tmp_path):
    """A pin renders the resolved model ID in the fixed-model line."""
    rendered = _render_template(
        _routing_config(
            **{"model-routing": "orchestrator-decides", "model": "balanced"}
        ),
        tmp_path,
    )

    section = _section(rendered)
    assert "**Eigenes Modell (fixiert):** opencode-go/deepseek-v4.1-flash." in section


# ---------------------------------------------------------------------------
# Integration (OMR-16): the production seam wires the render state
# ---------------------------------------------------------------------------


def _render_via_provider_vars(
    config: dict,
    project_root: Path,
    *,
    provider: str = "Opencode",
) -> tuple[str, dict]:
    """Render the real template through ``_build_provider_vars`` only.

    Unlike :func:`_render_template` this merges no model-routing flags by
    hand: the production seam must supply them from the project config.
    """
    from scripts.lib.agent_sync import _build_provider_vars

    registry = load_providers_config(_REPO_ROOT)
    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    merged = _build_provider_vars(
        registry.get(provider) or {},
        provider,
        variables,
        _REPO_ROOT,
        config=config,
        active_set=frozenset(),
    )
    rendered = substitute(
        _TEMPLATE.read_text(encoding="utf-8"),
        merged,
        "orchestrator.md",
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, merged), merged


def test_provider_vars_seam_renders_section_and_pool(tmp_path):
    """``orchestrator-decides`` reaches §4a through the production seam."""
    config = _routing_config(**{"model-routing": "orchestrator-decides"})

    rendered, merged = _render_via_provider_vars(config, tmp_path)

    assert merged["ORCH_MODEL_ROUTING_DECIDES"] == "true"
    # Booleans are gates only as the literal strings "true"/"false".
    for name in _BOOLEAN_FLAGS:
        assert merged[name] in ("true", "false"), name
    assert _SECTION_START in rendered
    section = _section(rendered)
    assert "- tiers: " in section
    assert "- free: " in section
    assert "- preferred: " in section


def test_provider_vars_seam_keeps_historic_render_without_routing(tmp_path):
    """AC-1: a config that drives no routing/collector merges no flags."""
    config = _routing_config()

    rendered, merged = _render_via_provider_vars(config, tmp_path)

    for name in _BOOLEAN_FLAGS + _VALUE_FLAGS:
        assert name not in merged, name
    assert _SECTION_START not in rendered


def test_orchestrator_version_bumped(tmp_path):
    """The template version is bumped and the golden tracks it exactly.

    The golden comparison masks the ``version:`` / ``generated-from:`` pins, so
    it proves the rebaseline moved nothing but those two release pins; the pin
    assertions prove the golden is in lockstep with the template.
    """
    import tests.test_orchestrator_compact_sections as compact

    version = _template_version()
    assert _semver(version) > _semver(_PREVIOUS_ORCHESTRATOR_VERSION), (
        "a template content change requires a version bump (conventions skill)"
    )

    golden = _SLIMMING_GOLDEN.read_text(encoding="utf-8")
    assert f"version: {version}\n" in golden
    assert f"generated-from: 1-generic/orchestrator.md@{version}\n" in golden

    rendered, variables = compact._render_orchestrator(None, tmp_path / "orchestrator")
    current = compact._normalize(rendered, variables)
    assert _pin_lines(golden) == _pin_lines(current)
