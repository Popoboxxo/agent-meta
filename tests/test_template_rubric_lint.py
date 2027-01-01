"""Template rubric lint (IC-1 / G1, issue #885).

Rubric checks R1/R2/R4/R5/R9/R11 live in
``scripts/lib/consistency/template_rubric.py`` so they run outside pytest.
This module keeps the rule unit tests and enforces the fail-closed gating:
a baseline pair is skipped with reason ``baseline``; any violation outside
the measured baseline fails hard (no expected-failure marks).
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

import pytest

from lib.consistency.report import Severity
from lib.consistency.template_rubric import (
    BASELINE_MISSING_CHECK_ID,
    BASELINE_RELPATH,
    CHECKS,
    CHECK_ID,
    RULES,
    check_r1,
    check_r2,
    check_r4,
    check_r5,
    check_r9,
    check_r11,
    check_template_rubric,
    load_baseline,
    measure_violations,
)
from lib.discovery import iter_role_templates

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_MAPPINGS: Mapping[str, Mapping] = {
    "source": {"agents_dir": "agents/1-generic", "agent_ext": ".md"},
}


def resolve_agents_dir(mappings: Mapping[str, Mapping], root: Path = REPO_ROOT) -> Path:
    """Resolve the template directory from a provider-agnostic mappings dict."""
    for spec in mappings.values():
        agents_dir = spec.get("agents_dir")
        if agents_dir:
            return root / str(agents_dir)
    raise ValueError("no agents_dir configured in mappings")


def agent_paths(mappings: Mapping[str, Mapping], root: Path = REPO_ROOT) -> list[Path]:
    """List source template files using only mapping configuration."""
    ext = ".md"
    for spec in mappings.values():
        if spec.get("agent_ext"):
            ext = str(spec["agent_ext"])
            break
    directory = resolve_agents_dir(mappings, root)
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if p.is_file() and p.name.endswith(ext))


# --- Unit tests (rule bodies moved to lib.consistency.template_rubric) ---


def test_r1_rejects_long_description():
    text = "---\ndescription: \"" + "x" * 161 + "\"\n---\nbody"
    assert check_r1(text)


def test_r1_accepts_short_description():
    assert check_r1("---\ndescription: \"short\"\n---\nbody") == []


def test_r1_missing_description_is_finding_not_crash():
    assert check_r1("---\nname: x\n---\nbody")


def test_r2_accepts_canonical_boundaries():
    assert check_r2("## Boundaries\n- Does not X") == []


def test_r2_rejects_missing_boundaries():
    assert check_r2("## Workflow\nstep")


def test_r2_rejects_legacy_name():
    assert check_r2("## Grenzen\n- X")


def test_r4_accepts_exactly_one_canonical():
    assert check_r4("## Output contract\n`{}`") == []


def test_r4_rejects_two_canonical():
    assert check_r4("## Output contract\na\n## Output contract\nb")


def test_r4_rejects_legacy_name():
    assert check_r4("## Return\n`{}`")


def test_r5_accepts_seven_bullets():
    body = "## Don'ts\n" + "\n".join(f"- item {index}" for index in range(7))
    assert check_r5(body) == []


def test_r5_rejects_eight_bullets():
    body = "## Don'ts\n" + "\n".join(f"- item {index}" for index in range(8))
    assert check_r5(body)


def test_r9_ignores_issue_in_html_comment():
    assert check_r9("Body <!-- Issue #123 -->") == []


def test_r9_rejects_issue_in_body():
    assert check_r9("See Issue #123 for context.")


def test_r11_accepts_english():
    assert check_r11(" ".join(["the quick brown fox jumps over the lazy dog"] * 5)) == []


def test_r11_rejects_german_heavy():
    assert check_r11(" ".join(["der die das und ist nicht mit für wird"] * 10))


def test_baseline_rules_are_known():
    baseline = load_baseline(REPO_ROOT)
    assert {rule for rule, _ in baseline} <= set(RULES)


def test_mappings_resolve_absolute_directory(tmp_path):
    mappings = {"any-key": {"agents_dir": str(tmp_path), "agent_ext": ".md"}}
    assert resolve_agents_dir(mappings) == tmp_path
    assert agent_paths(mappings) == []


# --- Baseline ratchet and fail-capability (IC-1) ---

BASELINE = load_baseline(REPO_ROOT)


def test_baseline_only_shrinks():
    """Ratchet pin: may only shrink; growth requires editing this literal."""
    baseline = load_baseline(REPO_ROOT)
    assert len(baseline) <= 300, (
        f"rubric baseline grew to {len(baseline)} entries (pin 300); "
        "raise only via reviewed change to this pin"
    )


def test_baseline_entries_are_real():
    baseline = load_baseline(REPO_ROOT)
    measured = {(v.rule, v.role) for v in measure_violations(REPO_ROOT)}
    stale = sorted(baseline - measured)
    assert not stale, f"baseline entries without a current violation: {stale}"


def _enforce_rubric(
    rule: str,
    stem: str,
    findings: list,
    baseline: frozenset[tuple[str, str]],
) -> None:
    if (rule, stem) in baseline:
        pytest.skip("baseline")
    assert findings == [], findings


def _fixture_template() -> str:
    """A template that violates only R1 (161-char description)."""
    return (
        "---\n"
        "description: \"" + "x" * 161 + "\"\n"
        "---\n"
        "## Boundaries\n"
        "## Output contract\n"
        "## Don'ts\n"
    )


def _write_baseline(root: Path, entries: list[tuple[str, str]]) -> None:
    path = root / BASELINE_RELPATH
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "schema: 1",
        'measured: "2026-12-16"',
        "templates: 1",
    ]
    if entries:
        lines.append("entries:")
        for rule, role in entries:
            lines.append(f"  - {{rule: {rule}, role: {role}}}")
    else:
        lines.append("entries: []")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_baseline_can_fail(tmp_path):
    template = tmp_path / "agents" / "1-generic" / "fixture-role.md"
    template.parent.mkdir(parents=True)
    template.write_text(_fixture_template(), encoding="utf-8")
    _write_baseline(tmp_path, [])

    # Unbaselined violation: runner reports ERROR and the gate fails hard.
    findings = check_template_rubric(tmp_path)
    rubric_errors = [
        f for f in findings
        if f.check == CHECK_ID and f.severity == Severity.ERROR
    ]
    assert rubric_errors, "unbaselined violation must produce an ERROR finding"
    with pytest.raises(AssertionError):
        _enforce_rubric(
            "R1", "fixture-role", check_r1(_fixture_template(), "fixture-role"),
            frozenset(),
        )

    # Baselined violation: INFO in the runner, skip("baseline") in the lint.
    _write_baseline(tmp_path, [("R1", "fixture-role")])
    findings = check_template_rubric(tmp_path)
    assert not [
        f for f in findings
        if f.check == CHECK_ID and f.severity == Severity.ERROR
    ]
    with pytest.raises(pytest.skip.Exception):
        _enforce_rubric(
            "R1", "fixture-role", check_r1(_fixture_template(), "fixture-role"),
            frozenset({("R1", "fixture-role")}),
        )


def test_missing_baseline_fails_closed(tmp_path):
    template = tmp_path / "agents" / "1-generic" / "fixture-role.md"
    template.parent.mkdir(parents=True)
    template.write_text(_fixture_template(), encoding="utf-8")

    findings = check_template_rubric(tmp_path)
    assert len(findings) == 1
    assert findings[0].check == BASELINE_MISSING_CHECK_ID
    assert findings[0].severity == Severity.ERROR


def test_r2_xml6block_accepts_persona_with_worker_role_block():
    text = "---\ndescription: \"x\"\n---\n<persona>\n{{WORKER_ROLE_BLOCK}}\n</persona>\n<output_contract>\n</output_contract>\n<constraints>\n</constraints>"
    assert check_r2(text) == []


def test_r2_xml6block_accepts_persona_with_boundaries_word():
    text = "---\ndescription: \"x\"\n---\n<persona>\nBoundaries: none\n</persona>\n<output_contract>x</output_contract>"
    assert check_r2(text) == []


def test_r2_xml6block_accepts_orchestrator_style_boundary():
    text = "---\ndescription: \"x\"\n---\n<persona>\nYou are the Orchestrator. Execute nothing directly.\n</persona>\n<output_contract>x</output_contract>"
    assert check_r2(text) == []


def test_r2_xml6block_rejects_persona_without_boundary_marker():
    text = "---\ndescription: \"x\"\n---\n<persona>\nYou are helpful.\n</persona>\n<output_contract>x</output_contract>"
    assert check_r2(text)


def test_r2_xml6block_missing_persona_block():
    text = "---\ndescription: \"x\"\n---\n<output_contract>x</output_contract>\n<persona_missing/>\n"
    # no <persona> tag pair => not xml-6block by Q1? actually has <output_contract> but no <persona> tag
    # falls back to markdown check
    assert check_r2(text)


def test_r4_xml6block_accepts_output_contract_tag():
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract>\nSTATUS: done\n</output_contract>"
    assert check_r4(text) == []


def test_r4_xml6block_rejects_missing_output_contract_tag():
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract_missing/>\n"
    # has no <output_contract> tag => markdown path (Q1 requires both)
    assert check_r4(text)


def test_r4_xml6block_rejects_empty_missing_block_when_signal_present():
    # xml-6block signal present but output_contract block missing (malformed)
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract>open only"
    # signal: has <persona> and <output_contract> substrings? "<output_contract>" is present
    # but extract_tag_block won't find closing tag
    assert check_r4(text)


def test_r5_xml6block_accepts_constraints_block():
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract>x</output_contract>\n<constraints>\n- rule\n</constraints>"
    assert check_r5(text) == []


def test_r5_xml6block_accepts_rules_block():
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract>x</output_contract>\n<rules>\n- rule\n</rules>"
    assert check_r5(text) == []


def test_r5_xml6block_rejects_missing_constraints_and_rules():
    text = "---\ndescription: \"x\"\n---\n<persona>x</persona>\n<output_contract>x</output_contract>\n<workflow>x</workflow>"
    assert check_r5(text)


def test_markdown_r2_r4_r5_unchanged():
    # markdown (no xml-6block signal) still uses heading logic
    md = "## Boundaries\n- x\n## Output contract\nx\n## Don'ts\n- a\n"
    assert check_r2(md) == []
    assert check_r4(md) == []
    assert check_r5(md) == []


def test_r2_r4_r5_accept_real_xml6block_templates():
    for role in ("developer", "orchestrator"):
        text = (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(encoding="utf-8")
        assert check_r2(text, role) == [], role
        assert check_r4(text, role) == [], role
        assert check_r5(text, role) == [], role


# --- Parametrized ratchet over all role templates x rules ---


def _build_params() -> list[pytest.ParameterSet]:
    params: list[pytest.ParameterSet] = []
    for template in iter_role_templates(REPO_ROOT):
        text = template.path.read_text(encoding="utf-8")
        for rule in RULES:
            params.append(
                pytest.param(
                    rule,
                    template.role,
                    template.rel_source,
                    text,
                    id=f"{rule}:{template.role}",
                )
            )
    return params


_RUBRIC_PARAMS = _build_params()


@pytest.mark.parametrize("rule,stem,path,text", _RUBRIC_PARAMS)
def test_rubric_rule(rule, stem, path, text):
    findings = CHECKS[rule](text, path)
    if (rule, stem) in BASELINE:
        pytest.skip("baseline")
    assert findings == [], findings
