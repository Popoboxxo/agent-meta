"""#1004 Task 2 (IC-1, IC-3, IC-6): planner plan-document contract.

Pins the ten mandatory task fields and the three mandatory plan sections in
both the persisted planner template (``agents/1-generic/planner.md`` §3) and
the normative rule (``rules/1-generic/writing-plans.md``):

- field order with ``**Files:**`` before ``**Interfaces:**`` (the parser ends
  the ``Files:`` block at the next field header, IC-1),
- ``## Parallelisierungs-Matrix`` with a mermaid block (AC-6),
- ``## Phasen- und PR-Grenzen`` with the ``| Phase | PR | Tasks | Gate |``
  table (IC-3),
- ``## Live-Verifikation`` and a ``**Verification:**`` value carrying the
  ``<befehl> → <erwartung>`` form (IC-5),
- precedence ``conflicts`` > ``depends`` > ``parallel`` > file disjointness
  (IC-2),
- no empty mandatory field, and the template staying under the documented
  soft caps (R5).
"""
from __future__ import annotations

import re
from pathlib import Path

from scripts.lib.consistency.template_size import (
    MAX_TEMPLATE_BYTES,
    MAX_TEMPLATE_LINES,
)
from scripts.lib.frontmatter import parse_frontmatter_file

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "agents" / "1-generic" / "planner.md"
RULE = REPO_ROOT / "rules" / "1-generic" / "writing-plans.md"

#: IC-1: ten mandatory task fields, in binding order.
FIELDS = (
    "Agent",
    "Files",
    "Interfaces",
    "Depends on",
    "Parallel with",
    "Conflicts with",
    "Phase",
    "PR",
    "Review-Findings",
    "Verification",
)

#: Task-1 plan names the sections verbatim.
SECTION_MATRIX = "## Parallelisierungs-Matrix"
SECTION_PHASES = "## Phasen- und PR-Grenzen"
SECTION_VERIFICATION = "## Live-Verifikation"
PHASE_TABLE_HEADER = "| Phase | PR | Tasks | Gate |"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _task_block(text: str) -> str:
    """Return the task template from ``### Task`` up to the next top section."""
    start = text.index("### Task")
    rest = text[start:]
    end = rest.find("\n## ", 1)
    return rest if end == -1 else rest[:end]


def _section(text: str, heading: str) -> str:
    """Return the body of the ``heading`` line up to the next ``## `` line.

    Matches only a heading at line start, so inline mentions in prose (e.g.
    a backticked ``## Parallelisierungs-Matrix`` in the intro) are ignored.
    """
    m = re.search(rf"^{re.escape(heading)}\s*$", text, re.MULTILINE)
    assert m, f"section {heading!r} missing"
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    return rest if nxt is None else rest[: nxt.start()]


def test_contract_fields_present():
    for path in (TEMPLATE, RULE):
        text = _text(path)
        block = _task_block(text)
        missing = [f for f in FIELDS if f"**{f}:**" not in block]
        assert not missing, f"{path.name}: missing mandatory fields {missing}"


def test_files_before_interfaces():
    for path in (TEMPLATE, RULE):
        block = _task_block(_text(path))
        files_at = block.index("**Files:**")
        interfaces_at = block.index("**Interfaces:**")
        assert files_at < interfaces_at, (
            f"{path.name}: **Files:** must precede **Interfaces:** "
            "(the Files block ends at the next field header)"
        )


def test_mermaid_matrix_required():
    for path in (TEMPLATE, RULE):
        body = _section(_text(path), SECTION_MATRIX)
        assert "```mermaid" in body, f"{path.name}: {SECTION_MATRIX} lacks a mermaid block"


def test_phase_table_present():
    for path in (TEMPLATE, RULE):
        body = _section(_text(path), SECTION_PHASES)
        assert PHASE_TABLE_HEADER in body, (
            f"{path.name}: {SECTION_PHASES} lacks the '{PHASE_TABLE_HEADER}' table"
        )


def test_verification_required():
    for path in (TEMPLATE, RULE):
        text = _text(path)
        assert SECTION_VERIFICATION in text, f"{path.name}: missing {SECTION_VERIFICATION}"
        block = _task_block(text)
        line = next(ln for ln in block.splitlines() if ln.startswith("**Verification:**"))
        assert "→" in line, (
            f"{path.name}: **Verification:** must use '<befehl> → <erwartung>'"
        )


def test_precedence_documented():
    expected = ("conflicts_with", "depends_on", "parallel_with")
    for path in (TEMPLATE, RULE):
        lines = _text(path).splitlines()
        index = next(
            (i for i, ln in enumerate(lines)
             if "Präzedenz" in ln or "precedence" in ln.lower()),
            None,
        )
        assert index is not None, f"{path.name}: precedence rule not documented"
        # The statement may wrap; inspect the whole paragraph.
        paragraph = [lines[index]]
        for ln in lines[index + 1:]:
            if not ln.strip() or ln.startswith(("- ", "## ", "### ")):
                break
            paragraph.append(ln)
        statement = " ".join(paragraph)
        positions = [statement.find(token) for token in expected]
        assert all(pos != -1 for pos in positions), (
            f"{path.name}: precedence must name {expected}: {statement!r}"
        )
        assert positions == sorted(positions), (
            f"{path.name}: precedence must read conflicts > depends > parallel: {statement!r}"
        )


def test_planner_version_bumped():
    fm = parse_frontmatter_file(TEMPLATE)
    # Part F (#1004) adds ``Bash`` + the allowlist section on top of the
    # contract (1.8.0 -> 1.9.0); #1713 adds the orchestrator-routing
    # requirement to the plan template (1.9.0 -> 1.10.0); #1794 adds the
    # APPROVED-only plus materialization/write-denial contract (1.10.0 -> 1.11.0).
    # The pin is an EQUALITY: a released template version is a contract value,
    # and a floor would let an unnoticed bump ship a permission expansion
    # without a reviewed pin change.
    assert str(fm["version"]) == "1.11.0"


def test_no_placeholder_fields():
    for path in (TEMPLATE, RULE):
        block = _task_block(_text(path))
        # ``Files:`` is a block header: it must be followed by file bullets,
        # never stand empty.
        files_block = block.split("**Files:**", 1)[1]
        assert re.search(r"^- (Modify|Create):", files_block, re.MULTILINE), (
            f"{path.name}: **Files:** block has no Modify/Create entry"
        )
        for field in FIELDS:
            if field == "Files":
                continue
            assert not re.search(
                rf"^\*\*{re.escape(field)}:\*\*\s*$", block, re.MULTILINE
            ), f"{path.name}: mandatory field {field!r} is empty"
        for placeholder in ("TODO", "TBD"):
            assert placeholder not in block, f"{path.name}: placeholder {placeholder} in task block"


def test_template_size_under_soft_cap():
    text = _text(TEMPLATE)
    assert len(text.splitlines()) <= MAX_TEMPLATE_LINES, (
        f"planner.md exceeds {MAX_TEMPLATE_LINES} lines — Progressive-Disclosure-Kandidat"
    )
    assert len(text.encode("utf-8")) <= MAX_TEMPLATE_BYTES, (
        f"planner.md exceeds {MAX_TEMPLATE_BYTES} bytes — Progressive-Disclosure-Kandidat"
    )
