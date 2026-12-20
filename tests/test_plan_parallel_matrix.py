"""#1004 Tasks 3-4 (IC-2, IC-8): parallel matrix parser and validator.

Pins the mechanical side of the plan contract:

- the parser ends the ``**Files:**`` ownership block at the new task field
  headers (``Parallel with``, ``Conflicts with``, ``Phase``, ``PR``,
  ``Review-Findings``, ``Verification``) and reads those fields into a side
  object (no ``FanoutTask`` change),
- ``parallel_groups_from_tasks`` builds the groups by transitive closure over
  ``Parallel with`` (a task without a statement is its own group),
- ``validate_parallel_matrix`` reports the five IC-2 checks (a)-(e): pairwise
  file disjointness, no ``Depends on`` inside a group, no ``Conflicts with``
  inside a group, group size against ``max_parallel`` and unknown task ids,
- the wiring into ``check_spec_plan_workflow`` produces the ERROR check
  ``spec_plan_parallel_matrix`` (AC-2..AC-5),
- sequential/legacy plans and the approved #1004 plan stay silent (R3).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.report import Severity
from lib.consistency.spec_plan import (
    _parse_plan_tasks,
    check_spec_plan_workflow,
    parse_plan_task_contracts,
)
from lib.orchestration import parallel_groups_from_tasks, validate_parallel_matrix

_ENABLED = {"spec-plan-workflow": {"enabled": True}, "max-parallel-agents": 4}

_GOOD_SPEC = (
    "# Demo — Spec\n> Status: APPROVED (2026-12-20)\n"
    "## Problem\nDemo-Problem\n"
    "## Ziel\nDemo-Ziel\n"
    "## Nicht-Ziele\nDemo-Nicht-Ziel\n"
    "## Interface Contracts\n"
    "## Datenfluss\n"
    "## Acceptance Criteria\n1. AC-1\n"
    "## Offene Fragen + Risiken\n"
    "## Trace-Anker: spec-id: SPEC-demo\n"
)

_PLAN_HEADER = (
    "# Demo Implementation Plan\n> Status: geplant\n"
    "**Goal:** demo\n**Architecture:** demo\n**Tech Stack:** demo\n"
    "**Spec:** docs/specs/2026-12-20-demo-design.md\n"
    "## Global Constraints\n- stdlib only\n"
    "## File Structure\n- Create: docs/specs/x.md\n"
    "## Trace-Anker: spec-id: SPEC-demo\n"
    "---\npipeline_stages:\n  implement: 1\n---\n"
)


def _task_block(
    task_id: str,
    *,
    files: tuple[str, ...] = (),
    depends: tuple[str, ...] = (),
    parallel: tuple[str, ...] = (),
    conflicts: tuple[str, ...] = (),
    phase: str = "P1 · **PR:** PR-1",
) -> str:
    """One contract-conforming ``### Task`` block (IC-1 field order)."""
    lines = [
        f"### Task {task_id}: task {task_id}",
        "**Agent:** developer",
        "**Files:**",
        *[f"- Modify: {path}" for path in files],
        "**Interfaces:** IC-2",
        "**Depends on:** " + (", ".join(depends) or "—"),
        "**Parallel with:** " + (", ".join(parallel) or "—"),
        "**Conflicts with:** " + (", ".join(conflicts) or "—"),
        f"**Phase:** {phase}",
        "**Review-Findings:** —",
        "**Verification:** python3 -m pytest tests/test_x.py -q → 1 passed",
    ]
    return "\n".join(lines) + "\n"


def _plan_doc(*blocks: str) -> str:
    return _PLAN_HEADER + "\n".join(blocks)


def _run(tmp_path: Path, plan: str):
    (tmp_path / "docs" / "specs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "plans").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "specs" / "2026-12-20-demo-design.md").write_text(
        _GOOD_SPEC, encoding="utf-8",
    )
    (tmp_path / "docs" / "plans" / "2026-12-20-demo.md").write_text(
        plan, encoding="utf-8",
    )
    return check_spec_plan_workflow(tmp_path, _ENABLED, agent_meta_root=REPO_ROOT)


def _matrix_findings(findings) -> list:
    return [f for f in findings if f.check == "spec_plan_parallel_matrix"]


def test_parser_stops_files_block_at_new_fields():
    """IC-8: the new field headers terminate the ownership block."""
    text = (
        "### Task 1: alpha\n"
        "**Agent:** developer\n"
        "**Files:**\n"
        "- Modify: scripts/lib/consistency/spec_plan.py\n"
        "- Create: tests/test_plan_parallel_matrix.py\n"
        "**Interfaces:** IC-2, IC-8\n"
        "**Depends on:** —\n"
        "**Parallel with:** task-2, task-3\n"
        "**Conflicts with:** task-9\n"
        "**Phase:** P1 · **PR:** PR-1\n"
        "**Review-Findings:** RVW-2026-12-20-001-1 fixed → task-2\n"
        "**Verification:** python3 -m pytest tests/x.py -q → 8 passed\n"
        "### Task 2: beta\n"
        "**Files:**\n"
        "- Modify: a.py\n"
        "**Parallel with:** task-1\n"
        "**Conflicts with:** —\n"
        "Prose mentioning Modify: leaked.py must not count.\n"
        "**Depends on:** —\n"
    )
    contracts = parse_plan_task_contracts(text)
    assert [contract.task_id for contract in contracts] == ["task-1", "task-2"]

    first = contracts[0]
    assert first.files_touched == (
        "scripts/lib/consistency/spec_plan.py",
        "tests/test_plan_parallel_matrix.py",
    )
    assert first.parallel_with == ("task-2", "task-3")
    assert first.conflicts_with == ("task-9",)
    assert first.dependencies == ()
    # ``**Phase:** P1 · **PR:** PR-1`` is one line — both fields must parse.
    assert first.phase == "P1"
    assert first.pr == "PR-1"
    assert "RVW-2026-12-20-001-1" in first.review_findings
    assert first.verification.startswith("python3 -m pytest")
    assert "→" in first.verification

    # ``**Parallel with:**`` ends the block: the prose ``Modify:`` after it is
    # not ownership (the old boundary was ``**Depends on:**`` only).
    assert contracts[1].files_touched == ("a.py",)


def test_overlap_in_group_is_error(tmp_path):
    """AC-2: overlapping ``Files:`` inside one group is exactly one ERROR."""
    plan = _plan_doc(
        _task_block("1", files=("scripts/shared.py",), parallel=("task-2",)),
        _task_block(
            "2", files=("scripts/other.py", "scripts/shared.py"), parallel=("task-1",),
        ),
    )
    contracts = parse_plan_task_contracts(plan)
    assert parallel_groups_from_tasks(contracts) == (("task-1", "task-2"),)

    errors = validate_parallel_matrix(contracts, max_parallel=4)
    assert len(errors) == 1, errors
    assert "task-1" in errors[0] and "task-2" in errors[0]
    assert "scripts/shared.py" in errors[0]

    matrix = _matrix_findings(_run(tmp_path, plan))
    assert len(matrix) == 1, matrix
    assert matrix[0].severity == Severity.ERROR
    assert "task-1" in matrix[0].message and "task-2" in matrix[0].message


def test_conflicts_in_group_is_error(tmp_path):
    """AC-3: ``Conflicts with`` inside one group is an ERROR (conflict wins)."""
    plan = _plan_doc(
        _task_block(
            "1", files=("a.py",), parallel=("task-2",), conflicts=("task-2",),
        ),
        _task_block("2", files=("b.py",), parallel=("task-1",)),
    )
    contracts = parse_plan_task_contracts(plan)
    errors = validate_parallel_matrix(contracts, max_parallel=4)
    assert len(errors) == 1, errors
    assert "conflict" in errors[0].lower()

    matrix = _matrix_findings(_run(tmp_path, plan))
    assert len(matrix) == 1, matrix
    assert matrix[0].severity == Severity.ERROR


def test_group_larger_than_max_parallel_is_error(tmp_path):
    """AC-4: five tasks in one group with ``max_parallel = 4`` is an ERROR."""
    ids = ("1", "2", "3", "4", "5")
    blocks = []
    for task_id in ids:
        others = tuple(f"task-{other}" for other in ids if other != task_id)
        blocks.append(
            _task_block(task_id, files=(f"f{task_id}.py",), parallel=others),
        )
    plan = _plan_doc(*blocks)
    contracts = parse_plan_task_contracts(plan)
    assert len(parallel_groups_from_tasks(contracts)[0]) == 5

    errors = validate_parallel_matrix(contracts, max_parallel=4)
    assert len(errors) == 1, errors
    assert "5" in errors[0] and "4" in errors[0]

    matrix = _matrix_findings(_run(tmp_path, plan))
    assert len(matrix) == 1, matrix
    assert matrix[0].severity == Severity.ERROR


def test_depends_inside_group_is_error(tmp_path):
    """AC-5: a ``Depends on`` edge inside the group is an ERROR."""
    plan = _plan_doc(
        _task_block("1", files=("a.py",), parallel=("task-2",)),
        _task_block("2", files=("b.py",), parallel=("task-1",), depends=("task-1",)),
    )
    contracts = parse_plan_task_contracts(plan)
    errors = validate_parallel_matrix(contracts, max_parallel=4)
    assert len(errors) == 1, errors
    assert "depends" in errors[0].lower()
    assert "task-1" in errors[0] and "task-2" in errors[0]

    matrix = _matrix_findings(_run(tmp_path, plan))
    assert len(matrix) == 1, matrix
    assert matrix[0].severity == Severity.ERROR


def test_unknown_task_id_is_error(tmp_path):
    """IC-2 (e): a statement naming a task outside the plan is an ERROR."""
    plan = _plan_doc(
        _task_block("1", files=("a.py",), parallel=("task-99",)),
    )
    contracts = parse_plan_task_contracts(plan)
    # The unknown id cannot join a group; it is reported, never silently kept.
    assert parallel_groups_from_tasks(contracts) == (("task-1",),)
    errors = validate_parallel_matrix(contracts, max_parallel=4)
    assert len(errors) == 1, errors
    assert "task-99" in errors[0]

    matrix = _matrix_findings(_run(tmp_path, plan))
    assert len(matrix) == 1, matrix
    assert matrix[0].severity == Severity.ERROR


def test_parallel_groups_transitive_closure():
    """IC-2: groups are the transitive closure; a silent task is a singleton."""
    text = (
        _task_block("1", files=("a.py",), parallel=("task-2",))
        + _task_block("2", files=("b.py",), parallel=("task-3",))
        + _task_block("3", files=("c.py",))
        + _task_block("4", files=("d.py",))
    )
    contracts = parse_plan_task_contracts(text)
    assert parallel_groups_from_tasks(contracts) == (
        ("task-1", "task-2", "task-3"),
        ("task-4",),
    )
    # A transitive group is still capacity-checked as one batch.
    assert validate_parallel_matrix(contracts, max_parallel=3) == []
    assert validate_parallel_matrix(contracts, max_parallel=2)


def test_no_false_positive_on_sequential_plan(tmp_path):
    """R3: sequential plans and plans without matrix statements stay silent.

    Two tasks sharing ``scripts/shared.py`` on a ``Depends on`` chain are a
    normal sequential plan — file-overlap errors belong to a parallel group
    (issue #848), and a plan without ``Parallel with``/``Conflicts with`` has
    no matrix statement to validate.
    """
    plan = _plan_doc(
        _task_block("1", files=("scripts/shared.py",)),
        _task_block("2", files=("scripts/shared.py",), depends=("task-1",)),
    )
    assert [t.task_id for t in _parse_plan_tasks(plan)] == ["task-1", "task-2"]
    contracts = parse_plan_task_contracts(plan)
    assert parallel_groups_from_tasks(contracts) == (("task-1",), ("task-2",))
    assert validate_parallel_matrix(contracts, max_parallel=2) == []

    findings = _run(tmp_path, plan)
    assert _matrix_findings(findings) == []
    assert not [f for f in findings if f.severity == Severity.ERROR]


def test_approved_plan_has_no_matrix_errors():
    """AC-2..AC-5 regression: the approved #1004 plan's matrix is valid.

    The plan declares three two-plus groups (4, 4, 2, 1, 1) and three conflict
    edges across groups; at ``max-parallel-agents: 4`` none of the five checks
    may fire. This is the guard against a check that flags its own contract.
    """
    plan_path = (
        REPO_ROOT / "docs" / "plans"
        / "2026-12-20-planner-parallel-plan-contract-plan.md"
    )
    contracts = parse_plan_task_contracts(plan_path.read_text(encoding="utf-8"))
    assert len(contracts) == 12
    assert parallel_groups_from_tasks(contracts) == (
        ("task-1", "task-3", "task-5", "task-7"),
        ("task-2", "task-4", "task-8", "task-9"),
        ("task-6", "task-10"),
        ("task-11",),
        ("task-12",),
    )
    assert validate_parallel_matrix(contracts, max_parallel=4) == []
