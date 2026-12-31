"""Orchestration plan, barrier contract, and dispatch seam (issue #265).

agent-meta owns PLAN + CONTRACT + VALIDATION. Live sub-agent dispatch stays a
harness concern, injected via the ``Dispatcher`` protocol — the framework
never calls a provider API itself, and no code here halts an LLM generation
loop (see docs/spikes/2026-09-06-issue-265-async-fanout-spike.md §1.1/§7 and
the harness-dependency section of the #265 report: a synchronous tool call IS
the hard interrupt; this module defines what that tool receives and returns).

Usage:
    from scripts.lib.orchestration import FanoutPlan, validate_plan, execute_plan

    plan = FanoutPlan(kind="fanout", tasks=(...))
    errors = validate_plan(plan, max_parallel=4, file_overlap=check_file_overlap)
    if errors:
        ...                       # fail fast before any dispatch
    result = execute_plan(plan, dispatcher=my_harness_dispatcher)
    print(render_barrier_result(result))

Boundary (deliberate, spike §3): no HTTP/API client, no subprocess of a
provider CLI, no provider-name branch. Provider differences live in
``config/provider-capabilities.yaml`` (``fanout_mechanism`` /
``barrier_collect``) and are read via
``scripts.lib.delegation_syntax.DelegationSyntaxEngine``.
"""
from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal, Protocol

from .checkpoint import Checkpoint, CheckpointStore
from .file_affinity import check_file_overlap
from .handback import (
    HANDOFF_STATE_FINAL,
    HANDOFF_STATE_WAITING,
    HandbackVerdict,
    classify_handback,
    parse_handback_state,
)
from .plan_closeout import close_out_plan_ledger
from .plan_identity import make_task_ref, normalize_task_id
from .roles import _TIER_SEQUENCE

_logger = logging.getLogger(__name__)

__all__ = [
    "BARRIER_ENTRY_MARKER",
    "HANDOFF_STATE_FINAL",
    "HANDOFF_STATE_WAITING",
    "BarrierEntry",
    "BarrierResult",
    "Dispatcher",
    "FanoutPlan",
    "FanoutTask",
    "HandbackVerdict",
    "check_plan_file_overlap",
    "checkpoint_from_barrier_entry",
    "classify_handback",
    "execute_plan",
    "find_dependency_errors",
    "parallel_groups_from_tasks",
    "parse_handback_state",
    "render_barrier_result",
    "summarize_result",
    "validate_parallel_matrix",
    "validate_plan",
]

# ---------------------------------------------------------------------------
# Shared contract constants (single source of truth — see
# scripts/lib/consistency/fanout_contracts.py for the drift check)
# ---------------------------------------------------------------------------

# §7 result wrapper marker emitted by render_barrier_result and referenced by
# agents/1-generic/orchestrator.md (backward-compatible format).
BARRIER_ENTRY_MARKER = "||| agent="

# Structured exit-summary marker in worker output (#267 Summarization-as-a-
# Contract): "SUMMARY: ..." line preferred over prose extraction.
_SUMMARY_MARKER_RE = re.compile(r"^[ \t]*SUMMARY:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE)

# A following "KEY: value" style marker ends a multi-line SUMMARY block.
_SECTION_MARKER_RE = re.compile(r"^[ \t]*[A-Z][A-Z_]{2,}:")

_FALLBACK_SUMMARY_MAX_CHARS = 400


# ---------------------------------------------------------------------------
# Plan structures (generation-time contract — what the orchestrator issues)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FanoutTask:
    """One sub-agent dispatch inside a fanout/parallel-group plan.

    ``files_touched`` feeds the #266 static overlap check (projected to the
    ``file_affinity.check_file_overlap`` dict-input shape). ``handoff``
    carries the A2A envelope fragment (schemas/a2a-handoff.schema.json —
    with ``batch: true`` the same fields live in each payload-array entry).
    ``dependencies`` lists task_ids inside the SAME plan that must complete
    first (A2A batch dependency edges; cycle/deadlock detection input).
    """

    task_id: str                    # local to the plan (A2A batch task_id)
    target_agent: str
    prompt: str
    files_touched: tuple[str, ...] = ()      # #266 input
    tier_override: str | None = None         # issue #346 semantics, pre-validated
    handoff: dict | None = None              # full A2A envelope (optional)
    dependencies: tuple[str, ...] = ()       # in-plan prerequisite task_ids


@dataclass(frozen=True)
class FanoutPlan:
    """A validated-in-advance dispatch plan for FANOUT or PARALLEL_GROUP.

    One plan models ONE barrier group. Batching across several barriers
    (more tasks than ``max_parallel``) is the caller's concern — the dry-run
    engine emits one plan per FANOUT batch.
    """

    kind: Literal["fanout", "parallel_group", "sequential"]
    tasks: tuple[FanoutTask, ...]
    # barrier == logical join over results; independent of the provider's
    # `barrier_collect` capability, which only says whether results arrive as
    # tool data or as later reports.
    barrier: bool = True                    # False = fire-and-forget (explicitly discouraged)
    max_parallel: int = 2                   # mirrors project.yaml max-parallel-agents


# ---------------------------------------------------------------------------
# Barrier result structures (#267-compatible contract)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BarrierEntry:
    """One task's outcome at the barrier — the ONLY orchestrator-facing data.

    ``summary`` carries the bounded 2-3 sentence exit summary (#267
    Summarization-as-a-Contract); ``checkpoint_ref`` points at the full raw
    output inside ``.meta-viz/checkpoints/<session>/``. ``raw_output`` is a
    transient transport field for the dispatcher→checkpoint hand-off: it is
    consumed (and cleared) by :func:`execute_plan` when BOTH a
    ``CheckpointStore`` and a ``session_id`` are given, and never rendered
    by :func:`render_barrier_result`.
    """

    task_id: str
    agent: str
    status: Literal["success", "failed", "timeout"]
    summary: str
    checkpoint_ref: str | None = None       # e.g. ".meta-viz/checkpoints/<session>/<file>.txt"
    overlap_warnings: tuple[str, ...] = ()  # #266 conflicts observed during execution
    duration_s: float = 0.0
    raw_output: str | None = None           # transient; see class docstring


@dataclass(frozen=True)
class BarrierResult:
    """Aggregated barrier outcome — injected to the orchestrator as ONE tool-response."""

    plan_id: str
    status: Literal["success", "partial", "failed", "timeout"]
    entries: tuple[BarrierEntry, ...]
    total_duration_s: float = 0.0


# ---------------------------------------------------------------------------
# Dispatch seam — the ONLY place the harness plugs in
# ---------------------------------------------------------------------------

class Dispatcher(Protocol):
    """Harness-side async dispatch adapter (spike §7 bridge variants).

    Implementations: stub (tests / dry-run), SubagentBarrierRuntime-based
    subprocess bridge (future MCP barrier tool), in-harness native batch.
    Must return one :class:`BarrierEntry` per task in task order — barrier
    semantics are deterministic. Raw worker output may ride in
    ``BarrierEntry.raw_output`` for #267 archiving.
    """

    def dispatch(self, tasks: Sequence[FanoutTask]) -> Sequence[BarrierEntry]: ...


# ---------------------------------------------------------------------------
# Static plan validation — no agents, no I/O (file_overlap aside)
# ---------------------------------------------------------------------------

def find_dependency_errors(tasks: Sequence[FanoutTask]) -> list[str]:
    """Graph-level plan checks: empty plan, duplicate ids, deadlocks, cycles.

    Public because the dry-run engine validates the whole task graph BEFORE
    generating any dispatch plan (fail-closed: cycle → sequential fallback).

    Checks (in order):
    1. Empty plan.
    2. Duplicate task_ids.
    3. Dangling dependency (references a task_id outside the plan) —
       reported as an unresolvable wait, i.e. a deadlock by construction.
    4. Cycles over ``FanoutTask.dependencies`` (Kahn topological sort) —
       remaining nodes after peeling form the cycle set.
    """
    errors: list[str] = []
    if not tasks:
        return ["plan contains no tasks"]

    seen: dict[str, int] = {}
    for position, task in enumerate(tasks):
        if task.task_id in seen:
            errors.append(
                f"duplicate task_id '{task.task_id}' "
                f"(first defined at position {seen[task.task_id] + 1}, "
                f"duplicate at position {position + 1})"
            )
        else:
            seen[task.task_id] = position

    known = set(seen)
    for task in tasks:
        for dep in task.dependencies:
            if dep == task.task_id:
                errors.append(f"task '{task.task_id}' depends on itself (cycle of length 1)")
            elif dep not in known:
                errors.append(
                    f"deadlock: task '{task.task_id}' depends on unknown "
                    f"task_id '{dep}' (not part of this plan) — unresolvable wait"
                )

    # Kahn's algorithm: peel nodes whose dependencies are all satisfied.
    # Pure self-dependencies are filtered out here — they are already
    # reported above via the dedicated "depends on itself" message and
    # would never be peeled anyway.
    remaining_deps = {
        task.task_id: {d for d in task.dependencies if d in known and d != task.task_id}
        for task in tasks
    }
    satisfied = [tid for tid, deps in remaining_deps.items() if not deps]
    while satisfied:
        current = satisfied.pop()
        for tid, deps in remaining_deps.items():
            if current in deps:
                deps.remove(current)
                if not deps:
                    satisfied.append(tid)
    cyclic = sorted(tid for tid, deps in remaining_deps.items() if deps)
    if cyclic:
        errors.append(
            "cycle detected over task dependencies among: " + ", ".join(cyclic) +
            " — FANOUT members must be mutually independent"
        )
    return errors


def validate_plan(
    plan: FanoutPlan,
    *,
    max_parallel: int | None = None,
    file_overlap: Callable[[list[dict[str, Any]]], Any] | dict[str, Any] | None = None,
) -> list[str]:
    """Static plan validation — no agents, no I/O. Returns error strings.

    Args:
        plan: The dispatch plan to validate.
        max_parallel: Parallel-dispatch ceiling (mirrors project.yaml
            ``max-parallel-agents``). ``None`` (default) takes the ceiling
            from the plan itself (``FanoutPlan.max_parallel``) — the plan is
            the single source of truth, so this function layers no
            conflicting default on top of it. An explicit value overrides
            the plan's ceiling (e.g. a harness re-validating under a
            stricter limit). Exceeding the effective ceiling is rejected
            here — batching into several barrier groups happens upstream
            (HITL rule: FANOUT > N requires confirmation).
        file_overlap: Either a PRECOMPUTED ``#266`` result dict
            (``{"safe": [...], "conflict": [(task_a, task_b, [files]), ...]}``,
            e.g. from :func:`check_plan_file_overlap`) or a callable that
            receives the plan's tasks projected to ``file_affinity`` dict
            inputs and returns such a dict (or a flat ``list[str]`` of
            conflict descriptions). ``None`` skips the check — it NEVER
            silently claims file-safety. The check is also skipped when
            ``plan.kind == "sequential"``: its tasks run one after another, so
            shared files are not a conflict (see check 3 below).

    Checks (in order):
    1. Empty plan / duplicate task_ids / deadlocks / cycles (via
       :func:`find_dependency_errors`).
    2. Over-commitment: ``len(tasks) > effective max_parallel`` (plan's own
       ceiling unless overridden) — split into several barrier groups
       before dispatch.
    3. File overlap via the injected #266 seam; conflicts mean the plan must
       be rejected or the affected tasks sequentialized BEFORE dispatch —
       static analysis, not an LLM guess. Only parallel plans (``fanout`` /
       ``parallel_group``) are checked: a ``sequential`` plan runs its tasks
       one after another, so shared files are not a conflict and the injected
       check is skipped (design contract: file-overlap errors belong to
       ``parallel_group`` fanout, issue #848).
    4. ``tier_override`` present without a valid abstract tier name (coarse
       check; full guardrails live in
       ``DelegationSyntaxEngine.resolve_tier_override`` — no duplicated
       policy).

    Returns:
        Human-readable error strings; an empty list means the plan is valid.
    """
    errors = find_dependency_errors(plan.tasks)
    if errors:
        return errors  # graph is broken — later checks would produce noise

    effective_max_parallel = plan.max_parallel if max_parallel is None else max_parallel
    if len(plan.tasks) > effective_max_parallel:
        errors.append(
            f"over-commitment: plan has {len(plan.tasks)} tasks but "
            f"max_parallel is {effective_max_parallel} — batch into multiple barrier "
            "groups (FANOUT > max_parallel requires confirmation)"
        )

    if file_overlap is not None and plan.kind != "sequential":
        if callable(file_overlap):
            overlap = file_overlap(_project_tasks_for_overlap(plan.tasks))
        else:
            overlap = file_overlap
        errors.extend(_overlap_errors(overlap))

    for task in plan.tasks:
        if task.tier_override is not None and task.tier_override not in _TIER_SEQUENCE:
            errors.append(
                f"task '{task.task_id}': invalid tier_override "
                f"'{task.tier_override}' — must be one of {', '.join(_TIER_SEQUENCE)}"
            )
    return errors


def check_plan_file_overlap(
    plan: FanoutPlan,
    project_root: Path | str | None = None,
) -> dict[str, Any]:
    """Run the #266 static file-affinity analysis over a plan's tasks.

    Single seam between plans and ``file_affinity.check_file_overlap``:
    tasks are projected to the module's dict-input shape
    (``{"id", "task", "files"}``). A non-empty ``files_touched`` is
    authoritative: ``FanoutTask.prompt`` / prompt-referenced files are NOT
    scanned then. Only with an empty ``files_touched`` does the prompt/title
    text participate exactly like the duck-typed SubTask fallback inputs.
    Returns the ``#266`` result dict ``{"safe": [...], "conflict": [...]}``
    verbatim. Callers typically feed the result back into
    :func:`validate_plan`.
    """
    return check_file_overlap(_project_tasks_for_overlap(plan.tasks), project_root)


def _project_tasks_for_overlap(tasks: Sequence[FanoutTask]) -> list[dict[str, Any]]:
    """Project plan tasks to the #266 dict-input shape."""
    return [
        {
            "id": task.task_id,
            "task": task.prompt,
            "files": list(task.files_touched),
        }
        for task in tasks
    ]


def _overlap_errors(overlap: Any) -> list[str]:
    """Convert a #266 overlap result (dict or flat list) into error strings.

    Fail-closed: an unsupported result shape (non-dict, non-list, or a dict
    without the ``conflict`` key) is an error, never a silent pass.
    """
    if isinstance(overlap, dict) and "conflict" in overlap:
        conflicts = overlap.get("conflict") or []
        errors: list[str] = []
        for entry in conflicts:
            try:
                task_a, task_b, files = entry
            except (TypeError, ValueError):
                errors.append(
                    f"file-overlap check returned malformed conflict entry: {entry!r}"
                )
                continue
            errors.append(
                f"file overlap between '{task_a}' and '{task_b}': "
                f"{', '.join(str(f) for f in files)} — sequentialize or merge "
                "the affected tasks before dispatch"
            )
        return errors
    if isinstance(overlap, list):
        return [str(item) for item in overlap]
    return [
        f"file-overlap check returned unsupported result type "
        f"{type(overlap).__name__} — treating plan as unvalidated"
    ]


# ---------------------------------------------------------------------------
# Plan parallel matrix (IC-2, issue #1004) — groups + group validation
# ---------------------------------------------------------------------------

def parallel_groups_from_tasks(
    tasks: Sequence[Any],
) -> tuple[tuple[str, ...], ...]:
    """Derive the parallel groups of a plan from its ``Parallel with`` edges.

    Every task joins the group of each task it names (and vice versa): the
    groups are the **transitive closure** of the declared statements, so
    ``T1 || T2`` and ``T2 || T3`` put all three into one barrier batch. A task
    that declares no statement and is named by none becomes a singleton group
    — a sequential task never disappears from the schedule.

    Duck-typed on purpose (no ``FanoutTask`` change, IC-2): only
    ``task_id`` and an optional ``parallel_with`` iterable are read. Unknown
    ids are *ignored* here and reported by
    :func:`validate_parallel_matrix` — a group is a scheduling projection, not
    the place for plan errors.

    Returns:
        Groups in first-appearance order of their earliest member; members in
        input order. Deterministic — no set iteration leaks into the result.
    """
    order: list[str] = []
    for task in tasks:
        task_id = str(getattr(task, "task_id", ""))
        if task_id and task_id not in order:
            order.append(task_id)

    parent: dict[str, str] = {task_id: task_id for task_id in order}

    def _find(task_id: str) -> str:
        while parent[task_id] != task_id:
            parent[task_id] = parent[parent[task_id]]
            task_id = parent[task_id]
        return task_id

    known = set(order)
    for task in tasks:
        task_id = str(getattr(task, "task_id", ""))
        if task_id not in known:
            continue
        for partner in getattr(task, "parallel_with", ()) or ():
            partner = str(partner)
            if partner not in known:
                continue
            root_a, root_b = _find(task_id), _find(partner)
            if root_a != root_b:
                parent[root_b] = root_a

    grouped: dict[str, list[str]] = {}
    for task_id in order:
        grouped.setdefault(_find(task_id), []).append(task_id)
    return tuple(tuple(members) for members in grouped.values())


def validate_parallel_matrix(
    tasks: Sequence[Any],
    *,
    max_parallel: int,
) -> list[str]:
    """Validate the plan's parallel matrix (IC-2 checks (a)-(e)).

    Duck-typed like :func:`parallel_groups_from_tasks`: ``task_id``,
    ``files_touched``, ``dependencies``, ``parallel_with`` and
    ``conflicts_with`` are read via ``getattr``, so both ``FanoutTask`` and the
    plan-document side object (``PlanTaskContract``) validate without a schema
    change.

    Checks, per group:
        (a) pairwise file disjointness of the declared ``Files:`` ownership,
        (b) no ``Depends on`` edge inside the group,
        (c) no ``Conflicts with`` edge inside the group (precedence:
            ``conflicts > depends > parallel > file disjointness``),
        (d) ``len(group) <= max_parallel``,
        (e) every referenced task id exists exactly once in the plan.

    (a) is deliberately **declared-file** overlap, not the coupling-aware
    :func:`check_plan_file_overlap`: that check also reports import and
    doc-reference links (a doc task and a code task that merely mention each
    other are "coupled"), which describes edit coupling, not file ownership.
    Treating those as parallel conflicts invalidates plans whose groups are
    declared disjoint — e.g. the approved #1004 plan (task-4 edits
    ``scripts/lib/orchestration.py``, task-8 edits ``orchestrator.md``, which
    references it). Ownership disjointness is therefore checked on the exact
    projected ``files_touched`` sets.

    Returns:
        Human-readable error strings in group order; an empty list means the
        matrix is valid. Never raises for duck-typed input.
    """
    errors: list[str] = []
    ids = [str(getattr(task, "task_id", "")) for task in tasks]
    known = set(ids)
    by_id: dict[str, Any] = {}
    for task_id, task in zip(ids, tasks):
        if task_id in by_id:
            errors.append(
                f"duplicate task_id '{task_id}' in the plan — a parallel "
                "group needs unique task ids"
            )
            continue
        by_id[task_id] = task

    for task_id in ids:
        task = by_id.get(task_id)
        if task is None:
            continue
        for label, attribute in (
            ("Parallel with", "parallel_with"),
            ("Conflicts with", "conflicts_with"),
        ):
            for partner in getattr(task, attribute, ()) or ():
                partner = str(partner)
                if partner not in known:
                    errors.append(
                        f"unknown task_id '{partner}' in '{label}' of "
                        f"'{task_id}' — not part of this plan"
                    )

    for group in parallel_groups_from_tasks(tasks):
        if len(group) > max_parallel:
            errors.append(
                f"parallel group exceeds max_parallel: {len(group)} tasks "
                f"({', '.join(group)}) but max_parallel is {max_parallel} — "
                "split the wave into several barrier batches"
            )
        members = [by_id[task_id] for task_id in group if task_id in by_id]
        for position, task_a in enumerate(members):
            files_a = set(getattr(task_a, "files_touched", ()) or ())
            for task_b in members[position + 1:]:
                files_b = set(getattr(task_b, "files_touched", ()) or ())
                shared = sorted(files_a & files_b)
                if shared:
                    errors.append(
                        f"file overlap in parallel group: '{task_a.task_id}' "
                        f"and '{task_b.task_id}' both own "
                        f"{', '.join(shared)} — a parallel group requires "
                        "disjoint Files blocks"
                    )

        depends_pairs: set[tuple[str, str]] = set()
        conflict_pairs: set[tuple[str, str]] = set()
        for task in members:
            task_id = str(getattr(task, "task_id", ""))
            for dependency in getattr(task, "dependencies", ()) or ():
                if str(dependency) in group and str(dependency) != task_id:
                    depends_pairs.add(tuple(sorted((task_id, str(dependency)))))
            for partner in getattr(task, "conflicts_with", ()) or ():
                if str(partner) in group and str(partner) != task_id:
                    conflict_pairs.add(tuple(sorted((task_id, str(partner)))))
        for task_a, task_b in sorted(depends_pairs):
            errors.append(
                f"'{task_a}' depends on '{task_b}' inside one parallel group "
                "— precedence is conflicts > depends > parallel; drop the "
                "'Parallel with' statement or reorder the group"
            )
        for task_a, task_b in sorted(conflict_pairs):
            errors.append(
                f"'{task_a}' conflicts with '{task_b}' inside one parallel "
                "group — a 'Conflicts with' edge wins over 'Parallel with'"
            )
    return errors


# ---------------------------------------------------------------------------
# Execution — barrier aggregation over the injected dispatcher
# ---------------------------------------------------------------------------

_CHECKPOINT_STATUS_MAP = {
    "success": "completed",
    "failed": "failed",
    "timeout": "timeout",
}


def checkpoint_from_barrier_entry(
    entry: BarrierEntry,
    *,
    plan_id: str | None = None,
    task_description: str = "",
) -> Checkpoint:
    """Build a durable :class:`Checkpoint` from one barrier entry (IC-06).

    Identity rule (F1): ``plan_id``/``task_ref`` derive **only** from the
    explicit ``plan_id`` argument. A falsy ``plan_id`` yields ``None`` for
    both fields — the random ``KIND-<uuid>`` fallback carried on
    ``BarrierResult.plan_id`` is deliberately never copied here, because a
    per-run display id is not a durable cross-session key. When no
    ``task_description`` is supplied the ``entry.task_id`` is used as the
    fallback; the task id is normalized before the ref is built (M1).
    """
    resolved_plan_id = plan_id if plan_id else None
    normalized_task_id = normalize_task_id(str(entry.task_id))
    return Checkpoint(
        task_id=normalized_task_id,
        agent=entry.agent,
        task_description=task_description or entry.task_id,
        status=_CHECKPOINT_STATUS_MAP.get(entry.status, entry.status),
        status_summary=entry.summary,
        plan_id=resolved_plan_id,
        task_ref=make_task_ref(resolved_plan_id, normalized_task_id),
    )


def execute_plan(
    plan: FanoutPlan,
    dispatcher: Dispatcher,
    *,
    store: CheckpointStore | None = None,
    session_id: str | None = None,
    plan_id: str | None = None,
    write_checkpoints: bool = True,
    ledger_path: Path | None = None,
) -> BarrierResult:
    """Execute a plan through the injected dispatcher with BARRIER semantics.

    The dispatcher owns the real async dispatch (harness-side). This function
    guarantees the barrier contract around it:

    - deterministic entry order = plan task order (dispatcher returns may be
      re-ordered defensively; extras are appended after the known tasks),
    - status aggregation (see below),
    - #267 archiving: when ``store`` AND ``session_id`` are given, per-entry
      ``raw_output`` is persisted via ``CheckpointStore.save_raw_output``
      and the entry rides on with only ``checkpoint_ref`` set. ``raw_output``
      is consumed (persisted + cleared) ONLY when both are passed — if
      either is missing, it is neither persisted nor cleared and stays on
      the entry (transient; never rendered by ``render_barrier_result``).

    Status aggregation (deterministic, mirrors the tested semantics of
    ``runtime.SubagentBarrierRuntime``):
    - any entry ``timeout`` → ``"timeout"``
    - all entries ``failed`` (including plan tasks the dispatcher did not
      return) → ``"failed"``
    - some ``failed`` (with successes present) → ``"partial"``
    - otherwise → ``"success"``

    Missing plan tasks (dispatcher returned no entry for a ``plan.tasks``
    entry) are logged and counted as ``failed`` for status aggregation —
    fail-closed, never a silent ``"success"``.

    When ``store`` and ``session_id`` are given and ``write_checkpoints`` is
    true, one checkpoint is appended per resolved entry via
    ``store.save_checkpoint`` (IC-06). Checkpoint identity derives only from
    the explicit ``plan_id`` argument; the random ``BarrierResult.plan_id``
    fallback is never copied into a checkpoint (F1). A checkpoint write
    ``OSError`` is logged and never changes the aggregated status
    (fail-soft).
    """
    resolved_plan_id = plan_id or f"{plan.kind.upper()}-{uuid.uuid4().hex[:8]}"
    started = time.perf_counter()

    seen_task_ids: set[str] = set()
    for task in plan.tasks:
        if task.task_id in seen_task_ids:
            raise ValueError(
                f"execute_plan: duplicate task_id '{task.task_id}' in plan.tasks — "
                "call validate_plan() before execute_plan() to catch this earlier"
            )
        seen_task_ids.add(task.task_id)

    returned = list(dispatcher.dispatch(plan.tasks))
    by_task_id: dict[str, BarrierEntry] = {}
    extras: list[BarrierEntry] = []
    for entry in returned:
        if entry.task_id in by_task_id:
            extras.append(entry)  # defensive: unexpected duplicate dispatch id
        else:
            by_task_id[entry.task_id] = entry
    ordered: list[BarrierEntry] = []
    missing_task_ids: list[str] = []
    for task in plan.tasks:
        entry = by_task_id.pop(task.task_id, None)
        if entry is None:
            missing_task_ids.append(task.task_id)
        else:
            ordered.append(entry)
    ordered.extend(by_task_id.values())   # missing-from-plan entries keep arrival order
    ordered.extend(extras)
    if missing_task_ids:
        _logger.warning(
            "execute_plan: dispatcher returned no entry for task(s) %s — "
            "counting them as failed (fail-closed)",
            ", ".join(missing_task_ids),
        )

    resolved_entries: list[BarrierEntry] = []
    for entry in ordered:
        if store is not None and session_id and entry.raw_output:
            try:
                archive_path = store.save_raw_output(
                    session_id, entry.task_id, entry.agent, entry.raw_output
                )
            except OSError as exc:
                # One unwritable archive must never abort the whole barrier:
                # the entry keeps its inline raw output.
                _logger.warning(
                    "execute_plan: could not archive raw output for task %s: %s: %s",
                    entry.task_id,
                    type(exc).__name__,
                    exc,
                )
            else:
                try:
                    ref = archive_path.relative_to(store.project_root).as_posix()
                except ValueError:
                    ref = str(archive_path)
                entry = replace(entry, checkpoint_ref=ref, raw_output=None)
        resolved_entries.append(entry)

    if store is not None and session_id and write_checkpoints:
        prompts = {task.task_id: task.prompt for task in plan.tasks}
        for entry in resolved_entries:
            checkpoint = checkpoint_from_barrier_entry(
                entry,
                plan_id=plan_id,
                task_description=prompts.get(entry.task_id, ""),
            )
            try:
                store.save_checkpoint(session_id, checkpoint)
            except OSError as exc:
                _logger.warning(
                    "execute_plan: could not persist checkpoint for task %s: %s: %s",
                    entry.task_id,
                    type(exc).__name__,
                    exc,
                )

    statuses = [entry.status for entry in resolved_entries]
    statuses.extend("failed" for _ in missing_task_ids)
    if "timeout" in statuses:
        status: Literal["success", "partial", "failed", "timeout"] = "timeout"
    elif statuses and all(s == "failed" for s in statuses):
        status = "failed"
    elif "failed" in statuses:
        status = "partial"
    else:
        status = "success"

    close_out_plan_ledger(ledger_path, resolved_entries)
    return BarrierResult(
        plan_id=resolved_plan_id,
        status=status,
        entries=tuple(resolved_entries),
        total_duration_s=time.perf_counter() - started,
    )


# ---------------------------------------------------------------------------
# #267 synergy — bounded summary extraction
# ---------------------------------------------------------------------------

def summarize_result(raw_output: str, *, max_sentences: int = 3) -> str:
    """Extract the worker exit summary (#267 Summarization-as-a-Contract).

    Strategy:
    1. Structured marker first: the ``SUMMARY:`` line of the worker's
       standard output contract. A multi-line SUMMARY block is collected
       until a blank line or the next ``KEY:``-style section marker.
    2. Fallback: the first ``max_sentences`` sentences of the output.
       Both paths are bounded to ``max_sentences`` sentences and a soft
       400-char cap so a marker-less or oversized SUMMARY block cannot
       flood the orchestrator context.

    Pure string processing — never touches a checkpoint file.
    """
    if not raw_output:
        return ""

    def _bound(text: str) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
        summary = " ".join(sentences[:max_sentences]).strip()
        if len(summary) > _FALLBACK_SUMMARY_MAX_CHARS:
            summary = summary[:_FALLBACK_SUMMARY_MAX_CHARS].rstrip() + "…"
        return summary

    match = _SUMMARY_MARKER_RE.search(raw_output)
    if match:
        lines: list[str] = []
        inline = match.group(1).strip()
        if inline:
            lines.append(inline)
        # match always ends at the SUMMARY line's end, so the first
        # splitlines() element is that line's terminator, not a separate
        # blank line — drop it before scanning the block.
        following = raw_output[match.end():].splitlines()
        if following and following[0] == "":
            following = following[1:]
        for line in following:
            stripped = line.strip()
            if not stripped or _SECTION_MARKER_RE.match(line):
                break
            lines.append(stripped)
        return _bound(" ".join(lines))
    # Fallback: first N sentences, bounded.
    return _bound(raw_output)


# ---------------------------------------------------------------------------
# Rendering — the single orchestrator-facing tool-response block
# ---------------------------------------------------------------------------

def render_barrier_result(result: BarrierResult) -> str:
    """Render the barrier outcome as ONE orchestrator-facing text block.

    Backward-compatible with orchestrator.md §7 (issue #265): the
    ``||| agent=<name> result_key=<key> |||`` wrapper is preserved, the
    ``status=`` field is added, and the closing "[N] agents completed" line
    is emitted. ``raw_output`` is never rendered — bulk output lives behind
    ``checkpoint_ref`` (#267). Pure formatting — no I/O.
    """
    lines = [f"BARRIER {result.plan_id}: {result.status}"]
    for entry in result.entries:
        lines.append(
            f"{BARRIER_ENTRY_MARKER}{entry.agent} result_key={entry.task_id} "
            f"status={entry.status} |||"
        )
        if entry.summary:
            lines.append(entry.summary)
        if entry.checkpoint_ref:
            lines.append(f"Full output: {entry.checkpoint_ref}")
        for warning in entry.overlap_warnings:
            lines.append(f"Overlap warning: {warning}")
    lines.append(f"[{len(result.entries)}] agents completed")
    return "\n".join(lines)
