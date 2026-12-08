"""Meta-test: the doc-index rule table mirrors ``INDEX_POLICY`` (#1314, AC-1314.1).

One source, two representations: the guard module owns the policy, the lazy
rule documents it, and the two must not drift. Also pins the two channel
registrations (rules-presets ``lazy:`` block + the hand-maintained pointer
table in ``use-lazy-rules.md``).

Run: python3 -m pytest tests/test_doc_index_policy_doc.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.doc_index import INDEX_POLICY  # noqa: E402

RULE = REPO_ROOT / "rules" / "1-generic" / "doc-index-freshness.md"
RULES_PRESETS = REPO_ROOT / "config" / "rules-presets.yaml"
USE_LAZY_RULES = REPO_ROOT / "rules" / "1-generic" / "use-lazy-rules.md"


def _policy_table() -> dict[str, str]:
    """Parse the two-column policy table from the rule's Politik-Tabelle section."""
    text = RULE.read_text(encoding="utf-8")
    section = re.search(
        r"^## Politik-Tabelle\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL,
    )
    assert section, "rules/1-generic/doc-index-freshness.md has no '## Politik-Tabelle' section"
    rows: dict[str, str] = {}
    for line in section.group(1).splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        name, policy = cells[0], cells[1]
        if not name or name.lower() == "verzeichnis":
            continue
        if set(name) <= set("-: "):
            continue
        rows[name] = policy
    return rows


def test_rule_table_matches_index_policy():
    assert _policy_table() == INDEX_POLICY


def test_aggregate_and_exempt_rows_carry_a_reason():
    table = _policy_table()
    for name, value in table.items():
        kind, _, reason = value.partition(":")
        assert kind in {"indexed", "aggregate", "exempt"}, f"{name}: {value}"
        if kind in {"aggregate", "exempt"}:
            assert reason.strip(), f"{name}: {kind} needs a non-empty reason"


def test_rule_is_registered_in_lazy_preset():
    data = yaml.safe_load(RULES_PRESETS.read_text(encoding="utf-8"))
    entry = data["presets"]["lazy"].get("doc-index-freshness")
    assert entry is not None, "lazy preset has no doc-index-freshness entry"
    assert entry["channel"] == "skill"
    assert entry["skill-description"].strip()


def test_rule_is_in_the_lazy_pointer_table():
    text = USE_LAZY_RULES.read_text(encoding="utf-8")
    assert re.search(r"^\|\s*doc-index-freshness\s*\|", text, re.MULTILINE), (
        "rules/1-generic/use-lazy-rules.md is missing the doc-index-freshness row"
    )
