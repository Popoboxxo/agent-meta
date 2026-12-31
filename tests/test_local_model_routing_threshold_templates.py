"""Threshold placeholders, A2A rule local block and D11 spawn-limit note (task-10).

Covers IC-5/IC-6 (D9/D10/D11) of SPEC-local-model-routing:

* threshold placeholders in the four templates render byte-identical defaults
  (``≤2``, ``3–8``, ``9–20``, ``>20``; ASCII hyphen in ``concept-specifier``)
  and propagate custom thresholds consistently (AC 29, AC 30, AC 33, AC 41,
  AC 47);
* frontmatter versions bumped: ``ideation 1.16.0``,
  ``concept-specifier 1.7.0``, ``concept-architect 1.5.0``;
* ``rules/1-generic/a2a-delegation-gates.md`` is byte-identical with
  ``ORCH_LOCAL_DELEGATION_CONFIGURED`` and ``ORCH_SPAWN_LIMITS_CONFIGURED``
  both false;
* the local block renders only under ``ORCH_LOCAL_DELEGATION_CONFIGURED``,
  carries no resolved ``on-zero-write`` value, points to
  ``orchestrator.md`` §10, and contains the D10 alignment only inside that
  block (no ``{{ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}`` /
  ``{{ORCH_LOCAL_ON_ZERO_WRITE}}`` in rules; AC 75);
* the D11 advisory note renders only inside
  ``{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}`` and contains no placeholder other
  than the gate (AC 90).
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from scripts.lib.config import build_variables
from scripts.lib.log import SyncLog
from scripts.lib.variables import (
    strip_inactive_conditional_blocks,
    substitute,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_RULES_DIR = _REPO_ROOT / "rules" / "1-generic"
_A2A_RULE = _RULES_DIR / "a2a-delegation-gates.md"
_SPEC_PLAN = _RULES_DIR / "spec-plan-workflow.md"
_IDEATION = _REPO_ROOT / "agents" / "1-generic" / "ideation.md"
_CONCEPT_SPECIFIER = _REPO_ROOT / "agents" / "1-generic" / "concept-specifier.md"
_CONCEPT_ARCHITECT = _REPO_ROOT / "agents" / "1-generic" / "concept-architect.md"

#: SHA-256 of the rendered A2A rule before D9/D10/D11 rule additions (no local
#: key, no spawn-limits key). The new blocks must vanish byte-identically when
#: both gates are false.
_A2A_RULE_BASELINE_SHA256 = (
    "bfdbc1461331ab2c64a6ef40d8a6a7a4466b164682902405dfc0cd77e376fd82"
)

_EN_DASH = "\u2013"
_ASCII_HYPHEN = "-"

# Pre-feature table rows / lines, pinned verbatim (default thresholds render
# byte-identically; AC 29/AC 47).
_SPEC_PLAN_DEFAULT_ROWS = (
    "| **S** (≤2 Dateien) | *(Workflow übersprungen)* | — (bestehende Pipeline, Tier via `plan-driven.allowed_agents`) | keines |",
    "| **M** (3–8 Dateien) | **Bounded** | specify → review → approve → plan | Spec + Review-Report + Plan |",
    "| **L** (9–20 Dateien) | **Bounded** (mit Review-Loop) | specify → review (Loop) → approve → plan | Spec + Review-Report + Plan |",
    "| **XL** (>20 Dateien) | **Architectural** | specify (vorgelagertes Systemdesign) → review → approve → plan | Design + Spec + Review-Report + Plan |",
)

_IDEATION_DEFAULT_ROWS = (
    "| **S** (≤2 Dateien) | *(Workflow übersprungen)* | keines |",
    "| **M** (3–8 Dateien) | **Bounded** | Spec + Plan |",
    "| **L** (9–20 Dateien) | **Bounded** (mit Review-Loop) | Spec + Plan |",
    "| **XL** (>20 Dateien) | **Architectural** | Design + Spec + Plan |",
)

_CONCEPT_SPECIFIER_DEFAULT_LINE = (
    "| Task size | M (3-8 files), L detail work | XL (>20 files) | S/M/L/XL |"
)

_CONCEPT_ARCHITECT_XL_DEFAULT = (
    "XL (>20 files) or cross-cutting: component boundaries, interface "
    "contracts, trade-off analysis."
)
_CONCEPT_ARCHITECT_M_DEFAULT = (
    "if it fits M (3–8 files), do not over-architect"
)


def _config(*, orchestrator: dict | None = None) -> dict:
    config: dict = {
        "project": {"name": "smoke-test", "prefix": "sm"},
        "ai-providers": ["Claude"],
        "roles": ["developer"],
        "variables": {
            "ENFORCEMENT_TIER": "advisory",
            "EXTENSION_DIR": ".claude/3-project",
        },
    }
    if orchestrator:
        config["orchestrator"] = orchestrator
    return config


def _variables(config: dict) -> dict:
    variables, _ = build_variables(config, _REPO_ROOT)
    return variables


def _render_template(path: Path, config: dict) -> str:
    variables = _variables(config)
    rendered = substitute(
        path.read_text(encoding="utf-8"),
        variables,
        str(path.relative_to(_REPO_ROOT)),
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, variables)


def _render_a2a_rule(config: dict) -> str:
    return _render_template(_A2A_RULE, config)


def _source_block(text: str, gate: str) -> tuple[str, str]:
    """Return (whole block incl. gate markers, inner body) for a simple block."""
    open_marker = "{{#if " + gate + "}}"
    assert text.count(open_marker) == 1, f"expected one {open_marker}"
    start = text.index(open_marker)
    end = text.index("{{/if}}", start) + len("{{/if}}")
    body_start = start + len(open_marker)
    body_end = end - len("{{/if}}")
    return text[start:end], text[body_start:body_end]


def _frontmatter_version(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(r'^version:\s*"([^"]+)"\s*$', text, re.MULTILINE)
    assert match, f"no quoted version in frontmatter of {path.name}"
    return match.group(1)


# ---------------------------------------------------------------------------
# Step 1 -- threshold template tests
# ---------------------------------------------------------------------------


def test_task_10_thresholds():
    # --- placeholders exist in the source (replacement contract) -----------
    spec_src = _SPEC_PLAN.read_text(encoding="utf-8")
    ideation_src = _IDEATION.read_text(encoding="utf-8")
    specifier_src = _CONCEPT_SPECIFIER.read_text(encoding="utf-8")
    architect_src = _CONCEPT_ARCHITECT.read_text(encoding="utf-8")

    for src in (spec_src, ideation_src):
        assert "≤{{TASK_SIZE_S_MAX}} Dateien" in src
        assert f"{{{{TASK_SIZE_M_MIN}}}}{_EN_DASH}{{{{TASK_SIZE_M_MAX}}}} Dateien" in src
        assert f"{{{{TASK_SIZE_L_MIN}}}}{_EN_DASH}{{{{TASK_SIZE_L_MAX}}}} Dateien" in src
        assert "({{TASK_SIZE_XL_RANGE}} Dateien)" in src

    # concept-specifier keeps its ASCII hyphen, concept-architect its en dash.
    specifier_line = next(
        line for line in specifier_src.splitlines() if line.startswith("| Task size |")
    )
    assert (
        f"M ({{{{TASK_SIZE_M_MIN}}}}{_ASCII_HYPHEN}{{{{TASK_SIZE_M_MAX}}}} files)"
        in specifier_line
    )
    assert f"{{{{TASK_SIZE_M_MIN}}}}{_EN_DASH}{{{{TASK_SIZE_M_MAX}}}}" not in specifier_src
    assert f"XL ({{{{TASK_SIZE_XL_RANGE}}}} files)" in architect_src
    assert f"M ({{{{TASK_SIZE_M_MIN}}}}{_EN_DASH}{{{{TASK_SIZE_M_MAX}}}} files)" in architect_src

    # --- default thresholds render byte-identical -------------------------
    default_config = _config()
    rendered_spec = _render_template(_SPEC_PLAN, default_config)
    for row in _SPEC_PLAN_DEFAULT_ROWS:
        assert row in rendered_spec, row

    rendered_ideation = _render_template(_IDEATION, default_config)
    for row in _IDEATION_DEFAULT_ROWS:
        assert row in rendered_ideation, row

    rendered_specifier = _render_template(_CONCEPT_SPECIFIER, default_config)
    assert _CONCEPT_SPECIFIER_DEFAULT_LINE in rendered_specifier
    # ASCII hyphen preserved in the rendered default.
    assert "| Task size | M (3-8 files), L detail work |" in rendered_specifier

    rendered_architect = _render_template(_CONCEPT_ARCHITECT, default_config)
    assert _CONCEPT_ARCHITECT_XL_DEFAULT in rendered_architect
    assert _CONCEPT_ARCHITECT_M_DEFAULT in rendered_architect

    # --- custom thresholds propagate consistently (AC 30) -----------------
    custom = _config(
        orchestrator={
            "delegation": {
                "task-sizes": {"S": 1, "M": 4, "L": 10, "XL": 30},
            }
        }
    )
    custom_spec = _render_template(_SPEC_PLAN, custom)
    custom_ideation = _render_template(_IDEATION, custom)
    for rendered in (custom_spec, custom_ideation):
        assert "| **S** (≤1 Dateien) |" in rendered
        assert f"| **M** (2{_EN_DASH}4 Dateien) |" in rendered
        assert f"| **L** (5{_EN_DASH}10 Dateien) |" in rendered
        assert f"| **XL** (11{_EN_DASH}30 Dateien) |" in rendered

    custom_specifier = _render_template(_CONCEPT_SPECIFIER, custom)
    assert "| Task size | M (2-4 files), L detail work | XL (>20 files) | S/M/L/XL |" in custom_specifier

    custom_architect = _render_template(_CONCEPT_ARCHITECT, custom)
    assert f"XL (11{_EN_DASH}30 files) or cross-cutting" in custom_architect
    assert f"if it fits M (2{_EN_DASH}4 files), do not over-architect" in custom_architect

    # XL unbounded: custom L renders the ``>L`` form (default is >20).
    open_xl = _config(
        orchestrator={
            "delegation": {
                "task-sizes": {"S": 2, "M": 8, "L": 25, "XL": None},
            }
        }
    )
    open_spec = _render_template(_SPEC_PLAN, open_xl)
    assert "| **XL** (>25 Dateien) |" in open_spec
    open_architect = _render_template(_CONCEPT_ARCHITECT, open_xl)
    assert "XL (>25 files) or cross-cutting" in open_architect

    # Punctuation/dashes preserved: en dash where the original had one.
    assert f"| **M** (3{_EN_DASH}8 Dateien) |" in rendered_spec
    assert f"| **L** (9{_EN_DASH}20 Dateien) |" in rendered_spec
    assert f"M (3{_EN_DASH}8 files)" in rendered_architect

    # --- versions bumped per conventions (Minor) --------------------------
    assert _frontmatter_version(_IDEATION) == "1.17.0"
    assert _frontmatter_version(_CONCEPT_SPECIFIER) == "1.7.0"
    assert _frontmatter_version(_CONCEPT_ARCHITECT) == "1.5.0"


# ---------------------------------------------------------------------------
# Step 1 -- A2A rule gating, D10 alignment and D11 note
# ---------------------------------------------------------------------------


def test_task_10_a2a_d10_d11_gating():
    source = _A2A_RULE.read_text(encoding="utf-8")

    # --- baseline: flags false => byte-identical to pre-feature output ----
    rendered_default = _render_a2a_rule(_config())
    assert hashlib.sha256(rendered_default.encode("utf-8")).hexdigest() == (
        _A2A_RULE_BASELINE_SHA256
    )
    for marker in (
        "Lokale Modelle: Pool, Policy und Guardrails",
        "D10-Ausrichtung",
        "Spawn-Limits pro Modellklasse",
        "§4b/§10",
        "§6/§10",
        "delegation.spawn-limits",
    ):
        assert marker not in rendered_default, marker
    assert "{{" not in rendered_default and "}}" not in rendered_default

    # --- source blocks exist and are simple, placeholder-free -------------
    local_block, local_body = _source_block(
        source, "ORCH_LOCAL_DELEGATION_CONFIGURED"
    )
    spawn_block, spawn_body = _source_block(source, "ORCH_SPAWN_LIMITS_CONFIGURED")
    assert "{{" not in local_body and "}}" not in local_body
    assert "{{" not in spawn_body and "}}" not in spawn_body

    # No D10/D9 value placeholders anywhere in rules; no new rule placeholder.
    for rule_file in _RULES_DIR.rglob("*.md"):
        rule_text = rule_file.read_text(encoding="utf-8")
        assert "{{ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}" not in rule_text, rule_file
        assert "{{ORCH_LOCAL_ON_ZERO_WRITE}}" not in rule_text, rule_file
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in source
    assert "ORCH_LOCAL_ON_ZERO_WRITE" not in source

    # --- local block present with flag true -------------------------------
    local_config = _config(
        orchestrator={"local-delegation": {"mode": "allowlist"}}
    )
    rendered_local = _render_a2a_rule(local_config)
    assert "Lokale Modelle: Pool, Policy und Guardrails" in rendered_local
    assert "ORCH_LOCAL_DELEGATION_CONFIGURED" not in rendered_local
    assert "delegation.spawn-limits" not in rendered_local
    assert "Spawn-Limits pro Modellklasse" not in rendered_local

    # Local pool/source, default-deny policy, security opt-in and audit.
    for phrase in (
        "payload.model_override",
        "local-models",
        "ignore-local",
        "local-delegation.mode: off",
        "mode: allowlist",
        "all-workers",
        "allow-local-for-security: true",
        "model-routing.security-local-blocked",
        "tier_override: local",
        "source=local",
    ):
        assert phrase in local_block, phrase

    # D9 local guardrails point to orchestrator.md §10, no resolved value.
    for phrase in (
        "D9-Lokal-Guardrails",
        "Write-Proof",
        "Mini-Task-Hülle",
        "local-delegation.on-zero-write: block|escalate",
        "`orchestrator.md` §10",
    ):
        assert phrase in local_block, phrase
    assert "{{ORCH_LOCAL_ON_ZERO_WRITE}}" not in local_block
    assert "on-zero-write: escalate" not in rendered_local
    # The rule never resolves the project-wide on-zero-write value: changing
    # the global value leaves the rendered rule byte-identical.
    escalated = _render_a2a_rule(
        _config(
            orchestrator={
                "local-delegation": {
                    "mode": "allowlist",
                    "on-zero-write": "escalate",
                }
            }
        )
    )
    assert escalated == rendered_local

    # --- D10 alignment only inside ORCH_LOCAL_DELEGATION_CONFIGURED -------
    outside_local = source.replace(local_block, "")
    for marker in (
        "D10-Ausrichtung",
        "Runtime-Nutzerinstruktion",
        "Session-Override",
        "§4b",
        "runtime-instructions",
    ):
        assert marker in local_block, marker
        assert marker not in outside_local, marker
    for phrase in (
        "local-delegation.runtime-instructions",
        "Default true",
        "fail-closed",
        "D9-Caps/Write-Proof sind unverändert",
        "resolve_model_override",
        "zustandslos",
        "A2A-Envelope",
        "`orchestrator.md` §4b/§10",
    ):
        assert phrase in local_block, phrase
    assert "ORCH_LOCAL_RUNTIME_INSTRUCTIONS" not in local_block

    # --- D11 note only inside ORCH_SPAWN_LIMITS_CONFIGURED ----------------
    outside_spawn = source.replace(spawn_block, "")
    for marker in (
        "Spawn-Limits pro Modellklasse",
        "delegation.spawn-limits",
        "max-parallel",
        "max-total",
        "§6/§10",
    ):
        assert marker in spawn_block, marker
        assert marker not in outside_spawn, marker
    for phrase in (
        "min(max-parallel-agents, class cap)",
        "stop + tell user",
        "D3",
        "D8",
        "D10",
        "`local`",
        "A2A-Envelope",
        "payload",
        "`orchestrator.md` §6/§10",
    ):
        assert phrase in spawn_block, phrase

    spawn_config = _config(
        orchestrator={
            "delegation": {"spawn-limits": {"local": {"max-total": 2}}},
        }
    )
    rendered_spawn = _render_a2a_rule(spawn_config)
    assert "Spawn-Limits pro Modellklasse" in rendered_spawn
    assert "delegation.spawn-limits" in rendered_spawn
    assert "Lokale Modelle: Pool, Policy und Guardrails" not in rendered_spawn
    assert "ORCH_SPAWN_LIMITS_CONFIGURED" not in rendered_spawn

    # Both gates true render both blocks.
    both = _config(
        orchestrator={
            "local-delegation": {"mode": "allowlist"},
            "delegation": {"spawn-limits": {"local": {"max-total": 2}}},
        }
    )
    rendered_both = _render_a2a_rule(both)
    assert "Lokale Modelle: Pool, Policy und Guardrails" in rendered_both
    assert "Spawn-Limits pro Modellklasse" in rendered_both
