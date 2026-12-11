"""Report-contract docs and template stay pinned to the implementation (#1278).

Three drift guards:

* the shipped skeleton ``templates/reports/analysis-report.template.md`` must
  itself satisfy the contract it documents (AC-1278.12),
* the lazy rule ``rules/1-generic/report-contract.md`` must stay registered in
  both channels (rules-presets ``lazy:`` block + the hand-maintained pointer
  table) and must name the check ids it promises, and
* every report-producing audit role (derived from ``config/role-defaults.yaml``
  by output contract, AC-1278.15) must reference the rule in its template.

Run: python3 -m pytest tests/test_report_contract_docs.py -q
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

from lib.consistency.report_content import check_report_completeness
from lib.standalone import resolve_block_snippets

REPO_ROOT = Path(__file__).resolve().parents[1]
RULE = REPO_ROOT / "rules" / "1-generic" / "report-contract.md"
TEMPLATE = REPO_ROOT / "templates" / "reports" / "analysis-report.template.md"
ROLE_DEFAULTS = REPO_ROOT / "config" / "role-defaults.yaml"
GENERIC_AGENTS = REPO_ROOT / "agents" / "1-generic"
RULES_PRESETS = REPO_ROOT / "config" / "rules-presets.yaml"
USE_LAZY_RULES = REPO_ROOT / "rules" / "1-generic" / "use-lazy-rules.md"

#: Output contracts whose producing role delivers a long-form analysis/audit
#: report (Spec AC-1278.15). The contract ids are the taxonomy; the *roles*
#: are always derived from role-defaults.yaml, never hardcoded.
AUDIT_OUTPUT_CONTRACTS = frozenset({
    "audit-findings-v1",
    "audit-plan-v1",
    "ai-security-audit-v1",
    "dependency-audit-v1",
    "lifecycle-audit-v1",
    "log-analysis-v1",
})


def _audit_report_roles() -> set[str]:
    """Roles whose declared output contract is an audit report."""
    defaults = yaml.safe_load(ROLE_DEFAULTS.read_text(encoding="utf-8"))
    roles = defaults.get("roles") or {}
    return {
        name
        for name, role in roles.items()
        if (
            ((role or {}).get("handoff") or {}).get("output_contract")
            in AUDIT_OUTPUT_CONTRACTS
        )
    }


def test_template_exists_and_is_wip_skeleton():
    """AC-1278.12: the skeleton is visibly WIP and carries the contract fields."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert re.search(r"(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*\**?WIP\b", text)
    assert re.search(r"(?m)^##[ \t]+Nicht geprüft\b", text)
    assert "_(pending)_" in text


def test_template_passes_the_check_it_documents(tmp_path):
    """AC-1278.12: copied into a scan scope, the skeleton yields no finding."""
    target = tmp_path / "project" / "docs" / "analysis" / "example.md"
    target.parent.mkdir(parents=True)
    target.write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")

    assert check_report_completeness(
        tmp_path / "project", {}, agent_meta_root=REPO_ROOT,
    ) == []


def test_rule_exists_and_names_the_contract():
    text = RULE.read_text(encoding="utf-8")
    for token in (
        "report.completeness",
        "report.incomplete-final",
        "report.duplicate-status",
        # citation findings are named as a family; the four ids are defined in
        # scripts/lib/consistency/report_content.py and covered by
        # tests/test_report_content.py.
        "report.citation-",
        "_(pending)_",
        "DRAFT",
        "templates/reports/analysis-report.template.md",
        "scripts/lib/consistency/report_content.py",
    ):
        assert token in text, f"report-contract rule does not mention {token!r}"


def test_rule_is_registered_in_lazy_preset():
    data = yaml.safe_load(RULES_PRESETS.read_text(encoding="utf-8"))
    entry = data["presets"]["lazy"].get("report-contract")
    assert entry is not None, "lazy preset has no report-contract entry"
    assert entry["channel"] == "skill"
    assert entry["skill-description"].strip()


def test_rule_is_in_the_lazy_pointer_table():
    text = USE_LAZY_RULES.read_text(encoding="utf-8")
    assert re.search(r"^\|\s*report-contract\s*\|", text, re.MULTILINE)


def test_standalone_cli_exposes_the_citation_flag():
    """AC-1278.11: the lint is opt-in via its own flag."""
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "consistency-check.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "--check-citations" in result.stdout


def test_audit_report_roles_reference_the_rule():
    """AC-1278.15: the role set comes from config, each template names the rule."""
    roles = _audit_report_roles()
    assert roles, "role-defaults.yaml declares no audit output contract"

    missing = sorted(
        role for role in roles
        if "report-contract" not in resolve_block_snippets(
            (GENERIC_AGENTS / f"{role}.md").read_text(encoding="utf-8"),
            REPO_ROOT,
        )
    )
    assert not missing, (
        "audit-report roles do not reference the report-contract rule: "
        f"{missing}"
    )
