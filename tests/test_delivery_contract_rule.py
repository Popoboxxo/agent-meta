"""#1400: the delivery-contract rule and its references.

Spec: ``docs/specs/2026-12-09-delivery-contract-spec.md`` IC-4.
Pure template/file assertions -- no sync run, no network.

Run: python3 -m pytest tests/test_delivery_contract_rule.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.rules import (  # noqa: E402
    load_rule_gates,
    load_rules_presets,
    rule_opts_lazy_channel,
)
from lib.skill_channel import (  # noqa: E402
    build_skill_frontmatter,
    resolve_skill_description,
)

RULE_PATH = REPO_ROOT / "rules" / "1-generic" / "delivery-contract.md"
RULE_TEXT = RULE_PATH.read_text(encoding="utf-8")

#: IC-1: H2 sections, order binding.
REQUIRED_SECTIONS = [
    "Sequence and commit boundary",
    "Issue reference and trailer",
    "Hook integrity",
    "Proof rule: red-before",
    "Local is not CI",
    "Push and pull request",
    "Merge preconditions",
    "After the merge",
    "On red",
]

#: AC-1400-4: each neighbour rule is named 1-2 times (pointer, never copy).
NEIGHBOUR_RULES = [
    "branch-guard",
    "dod-criteria",
    "commit-conventions",
    "issue-lifecycle",
    "root-cause-gate",
    "use-orchestrator",
]


def test_rule_exists_with_required_sections() -> None:
    assert RULE_PATH.is_file()
    headings = [
        line[3:].strip()
        for line in RULE_TEXT.splitlines()
        if line.startswith("## ")
    ]
    assert headings == REQUIRED_SECTIONS


def test_normative_anchors_present() -> None:
    for number in range(1, 11):
        assert f"**DC-{number} (" in RULE_TEXT, f"missing anchor DC-{number}"


def test_dc1_one_issue_per_commit() -> None:
    lower = RULE_TEXT.lower()
    assert "one issue per commit" in lower
    # Focused multiple commits for one issue stay allowed (ADR-B).
    assert "multiple focused commits for one issue are allowed" in lower


def test_rule_gate_requires_spec_plan_workflow() -> None:
    # #1400 follow-up (measured 2026-12-09): the shared Codex/Gemini AGENTS.md
    # is 32,611 B -- 157 B below Codex's 32 KiB hard cap -- so the 327 B lazy
    # pointer section does not fit. The rule rides with the spec/plan workflow
    # like worker-liveness (#681) and doc-index-freshness (#1314). DC-5 stays
    # independent of the root-cause gate (ADR-C): this is not dod.root-cause-required.
    gates = load_rule_gates(REPO_ROOT)
    assert gates["delivery-contract"]["requires"] == "spec-plan-workflow.enabled"


def test_templates_reference_rule() -> None:
    for rel in (
        "agents/1-generic/orchestrator.md",
        "agents/1-generic/git.md",
        "commands/1-generic/merge.md",
    ):
        assert "delivery-contract" in (REPO_ROOT / rel).read_text(encoding="utf-8"), rel
    merge_text = (REPO_ROOT / "commands/1-generic/merge.md").read_text(encoding="utf-8")
    assert "squash" not in merge_text.lower()  # AC-1400-13


def test_lazy_preset_entry_renders_skill_md() -> None:
    presets = load_rules_presets(REPO_ROOT)
    # IC-2 deviation (#1400): every non-lazy preset also keeps the body out of
    # the entry file. Measured 2026-12-09 on the shared Codex/Gemini AGENTS.md:
    # 32,611 B with the compact bootstrap block (157 B below Codex's 32 KiB
    # cap) -- the 4,092 B body or the fixed 327 B lazy pointer both do not fit.
    for preset in ("default", "minimal", "silent"):
        assert presets[preset]["delivery-contract"].get("embed") is False, preset
    opts = presets["lazy"]["delivery-contract"]
    assert rule_opts_lazy_channel(opts)
    description = resolve_skill_description(opts, RULE_TEXT)
    assert description
    skill_md = build_skill_frontmatter("delivery-contract", description, RULE_TEXT)
    assert "name: delivery-contract" in skill_md
    assert description in skill_md


def test_neighbour_rules_pointer_not_copy() -> None:
    for stem in NEIGHBOUR_RULES:
        count = RULE_TEXT.count(stem)
        assert 1 <= count <= 2, f"{stem}: {count} mentions (allowed: 1-2)"


def test_no_provider_names_in_rule() -> None:
    # pathlib read, no shell: a missing file fails loudly instead of a silent pass.
    text = RULE_PATH.read_text(encoding="utf-8")
    assert "provider ==" not in text

