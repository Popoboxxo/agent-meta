"""Report-contract docs and template stay pinned to the implementation (#1278).

Two drift guards:

* the shipped skeleton ``templates/reports/analysis-report.template.md`` must
  itself satisfy the contract it documents (AC-1278.12), and
* the lazy rule ``rules/1-generic/report-contract.md`` must stay registered in
  both channels (rules-presets ``lazy:`` block + the hand-maintained pointer
  table) and must name the check ids it promises.

Run: python3 -m pytest tests/test_report_contract_docs.py -q
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

from lib.consistency.report_content import check_report_completeness

REPO_ROOT = Path(__file__).resolve().parents[1]
RULE = REPO_ROOT / "rules" / "1-generic" / "report-contract.md"
TEMPLATE = REPO_ROOT / "templates" / "reports" / "analysis-report.template.md"
RULES_PRESETS = REPO_ROOT / "config" / "rules-presets.yaml"
USE_LAZY_RULES = REPO_ROOT / "rules" / "1-generic" / "use-lazy-rules.md"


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
