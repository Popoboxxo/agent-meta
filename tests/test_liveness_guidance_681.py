"""Liveness-verification guidance for long-running subagent dispatches (#681).

Covers the I-N7 decision artifact in the approved spec (AC-681.1) and the
content contract of the lazy rule ``rules/1-generic/worker-liveness.md``
(AC-681.2 .. AC-681.8) plus its lazy registration in the repository's own
configuration (AC-681.10). The PR-level diff criterion AC-681.9 (no golden
change) is covered here only for the orchestrator template, which must not
carry the guidance.

Run: python3 -m pytest -q tests/test_liveness_guidance_681.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.rules import collect_rule_sources, resolve_rules  # noqa: E402

SPEC = REPO_ROOT / "docs" / "specs" / "2026-12-08-worker-liveness-681-spec.md"
RULE = REPO_ROOT / "rules" / "1-generic" / "worker-liveness.md"
PRESETS = REPO_ROOT / "config" / "rules-presets.yaml"
PROJECT_CONFIG = REPO_ROOT / ".meta-config" / "project.yaml"
ORCHESTRATOR = REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"

#: IC-681-1: every value is OFFEN or one of the documented choices.
DECISION_VALUES = {
    "I-N7-Status": {"OFFEN", "APPROVED"},
    "I-N7-Ablageort": {
        "OFFEN",
        "subagent-driven-development",
        "gemeinsame Cross-Skill-Referenz",
        "agents/1-generic/orchestrator.md",
    },
    "I-N7-Schwellwert": {"OFFEN", "fest 90 min", "konfigurierbar"},
}

_DECISION_LINE = re.compile(r"^(I-N7-(?:Status|Ablageort|Schwellwert)):\s*(.*?)\s*$")


def _rule_text() -> str:
    assert RULE.is_file(), f"missing rule: {RULE.relative_to(REPO_ROOT)}"
    return RULE.read_text(encoding="utf-8")


def _decision_section() -> dict:
    """Parse the ``## I-N7-Entscheidung`` section of the spec (AC-681.1).

    The spec shows the field format once inside IC-681-1 and once as the
    canonical decision artifact; later sections win.
    """
    text = SPEC.read_text(encoding="utf-8")
    sections = re.findall(r"^## I-N7-Entscheidung\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert sections, "spec is missing the '## I-N7-Entscheidung' section"
    values = {}
    for section in sections:
        for line in section.splitlines():
            found = _DECISION_LINE.match(line.strip())
            if found:
                values[found.group(1)] = found.group(2)
    return values


def _steps_region() -> str:
    """Numbered probe steps 1-3 (between 'Trigger:' and 'Recovery:')."""
    text = _rule_text()
    start = text.index("Trigger:")
    end = text.index("Recovery:")
    return text[start:end]


# ---------------------------------------------------------------------------
# AC-681.1 -- I-N7 decision artifact
# ---------------------------------------------------------------------------

def test_spec_decision_fields_present_and_valid():
    values = _decision_section()
    assert set(values) == set(DECISION_VALUES), values
    for key, allowed in DECISION_VALUES.items():
        assert values[key] in allowed, f"{key}: {values[key]!r} not in {sorted(allowed)}"


def test_spec_decision_matches_implemented_scope():
    """This branch implements the approved Cross-Skill-Referenz decision."""
    values = _decision_section()
    assert values["I-N7-Status"] == "APPROVED"
    assert values["I-N7-Ablageort"] == "gemeinsame Cross-Skill-Referenz"
    assert values["I-N7-Schwellwert"] == "fest 90 min"


# ---------------------------------------------------------------------------
# AC-681.2 .. AC-681.8 -- content contract of the rule
# ---------------------------------------------------------------------------

def test_ac681_2_exact_heading():
    assert "## Liveness Verification" in _rule_text()


def test_ac681_3_trigger_names_status_silence_and_thresholds():
    trigger = _steps_region().splitlines()[0:3]
    trigger = " ".join(trigger)
    assert "status: running" in trigger
    assert "no new" in trigger and "notification" in trigger
    assert "90" in trigger  # I-N7 'fest 90 min' -> concrete number
    assert "60" in trigger


def test_ac681_4_steps_are_numbered_and_name_the_probe_commands():
    region = _steps_region()
    for step in ("1.", "2.", "3."):
        assert re.search(rf"^{re.escape(step)} ", region, re.M), step
    for token in (
        "git status --porcelain",
        "git log --name-only -1 --format=%H",
        "ls -t",
        "docker ps",
        "docker ps -a --filter=status=exited",
        "60 s",
        "one",
        "retry only",
    ):
        assert token in region, token


def test_ac681_5_recovery_paragraph_tokens():
    text = _rule_text()
    recovery = text[text.index("Recovery:"):text.index("Keep waiting:")]
    for token in ("TaskStop", "dispatch fresh", "UNVERIFIED", "re-verify", "plan state"):
        assert token in recovery, token


def test_ac681_6_keep_waiting_branch_names_all_three_signals():
    text = _rule_text()
    assert "Keep waiting:" in text
    branch = text[text.index("Keep waiting:"):].split("\n\n", 1)[0].lower()
    assert "timestamp" in branch
    assert "process" in branch
    assert "reply" in branch


def test_ac681_7_task_types_and_related_skills_named():
    text = " ".join(_rule_text().lower().split())
    for token in (
        "backend verification",
        "frontend e2e",
        "bulk refactoring",
        "shell-crash recovery",
        "long-running-task-coordination",
    ):
        assert token in text, token


def test_ac681_8_references_1176_without_duplicating_turn_end_rules():
    text = _rule_text()
    assert "#1176" in text
    assert "never end your turn with one pending" not in text.lower()


# ---------------------------------------------------------------------------
# AC-681.10 -- lazy skill registration, threshold as a number
# ---------------------------------------------------------------------------

def _project_config() -> dict:
    return yaml.safe_load(PROJECT_CONFIG.read_text(encoding="utf-8")) or {}


def _rule_names(config: dict) -> set:
    return {
        source.output_name
        for source in collect_rule_sources(
            REPO_ROOT, [], config=config, project_root=REPO_ROOT,
        )
    }


def test_ac681_10_registered_as_lazy_skill_in_active_preset():
    config = _project_config()
    assert config.get("rules-preset") == "lazy"
    assert "worker-liveness.md" in _rule_names(config)
    options = resolve_rules(config, REPO_ROOT).get("worker-liveness") or {}
    assert options.get("channel") == "skill"


def test_ac681_10_rule_follows_the_spec_plan_workflow_gate():
    config = dict(_project_config())
    config["spec-plan-workflow"] = {**(config.get("spec-plan-workflow") or {}), "enabled": False}
    assert "worker-liveness.md" not in _rule_names(config)
    presets = yaml.safe_load(PRESETS.read_text(encoding="utf-8")) or {}
    gate = (presets.get("rule-gates") or {}).get("worker-liveness") or {}
    assert gate.get("requires") == "spec-plan-workflow.enabled"


def test_ac681_10_threshold_is_concrete_never_a_symbol():
    text = _rule_text()
    assert "90 minutes" in text
    assert "{{" not in text  # no unresolved template symbol


# ---------------------------------------------------------------------------
# AC-681.9 -- the guidance lives in the rule, not in the orchestrator
# ---------------------------------------------------------------------------

def test_ac681_9_orchestrator_does_not_carry_the_liveness_section():
    text = ORCHESTRATOR.read_text(encoding="utf-8")
    assert "## Liveness Verification" not in text
