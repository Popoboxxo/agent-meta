"""Plan ledger writer behind ``sync.py --update-plan-ledger``.

The human-readable plan ledger is the leading ``- [ ]`` / ``- [x]`` checkbox
list inside the task blocks of a plan document plus the first ``Status:``
header line. This module writes exactly the format that
:func:`lib.consistency.spec_plan.parse_plan_ledger` reads, so every document
produced here round-trips through the parser: after marking all task
checkboxes done, ``parse_plan_ledger(path)["complete"]`` is ``True``.

Scope: G-04 (writable, drift-checked ledger) of the progress/ledger system
design (``SPEC-PROGRESS-LEDGER-2026-09-13``, IC-05). No new persistence and no
provider-specific behaviour: task discovery and task-id normalization are
shared with the parser via :mod:`lib.plan_identity`, and the whole new
document is written atomically through :func:`lib.io.write_atomic`.
"""
from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .approval import (
    DEFAULT_MODE,
    PROVENANCE_LINE_RE,
    is_approved_status,
    provenance_line_numbers,
    resolve_approval_mode,
    status_date,
)
from .io import write_atomic
from .plan_blocks import CHECKBOX_RE, iter_task_blocks, sub_unfenced
from .plan_identity import normalize_task_id

MODE = "update-plan-ledger"

# First lowercase-sensitive ``Status:`` header line, mirroring
# ``parse_plan_ledger``'s single ``re.search``. Group 1 is the prefix so the
# value is replaced without losing the ``>`` marker or indentation.
_STATUS_LINE_RE = re.compile(r"(?m)^([ \t]*>?[ \t]*Status:)[ \t]*.*$")


@dataclass(frozen=True)
class LedgerWriteResult:
    """Outcome of one ledger write.

    ``tasks_updated`` lists the normalized task ids whose checkboxes actually
    changed; ``checkboxes_toggled`` is the number of markers rewritten to a
    different state; ``unmatched`` lists requested task ids that no task block
    matched. ``status`` is the value written (``None`` when only checkboxes
    were touched).
    """

    plan_path: str
    ok: bool
    reason: Optional[str]
    tasks_updated: tuple[str, ...]
    checkboxes_toggled: int
    unmatched: tuple[str, ...]
    status: Optional[str]
    dry_run: bool


def _task_blocks(text: str):
    """Yield ``(task_id, start, end)`` for every task block in ``text``.

    Geometry comes from the single shared section-bounded splitter
    (:func:`lib.plan_blocks.iter_task_blocks`), the same one
    :func:`~lib.consistency.spec_plan.parse_task_ledgers` reads (review R1/R6).

    A block spans its ``:data:`TASK_HEADER_RE` header up to the next task
    header, the next ``##`` section heading or the end of the document —
    whichever comes first, with headings inside fenced code blocks ignored
    (review R4). Without the section bound the last task ran to EOF, so the
    writer toggled the checkboxes of trailing sections such as
    ``## Self-Review`` and the document-level postcondition whitelisted it as
    "inside a targeted task".
    """
    return [
        (block.task_id, block.header_start, block.end)
        for block in iter_task_blocks(text)
    ]


def _result(path: Path, *, ok: bool, reason: Optional[str], dry_run: bool,
            tasks_updated=(), checkboxes_toggled: int = 0,
            unmatched=(), status: Optional[str] = None) -> LedgerWriteResult:
    """Build a :class:`LedgerWriteResult` with deterministic tuple ordering."""
    return LedgerWriteResult(
        plan_path=str(path),
        ok=ok,
        reason=reason,
        tasks_updated=tuple(sorted(tasks_updated)),
        checkboxes_toggled=checkboxes_toggled,
        unmatched=tuple(sorted(unmatched)),
        status=status,
        dry_run=dry_run,
    )


def _approval_refusal(
    status: Optional[str], approved_by: Optional[str], approval_mode: str,
) -> tuple[Optional[str], Optional[str]]:
    """Decide the approval guard BEFORE any mutation (IC-5, issue #1337).

    Returns ``(reason, provenance_line)``: a non-None ``reason`` refuses the
    whole write (file untouched); ``provenance_line`` is the exact line to
    insert directly below the status line (only for a delegated APPROVED
    write). Evaluation order is fixed: single-line check -> APPROVED
    detection (validator view) -> mode/provenance.
    """
    if status is not None and status.splitlines() != [status]:
        return "approval-refused: status must be a single line", None
    if status is None:
        if approved_by is not None:
            return ("approval-refused: approved-by requires an APPROVED status",
                    None)
        return None, None
    if not is_approved_status(status):
        if approved_by is not None:
            return ("approval-refused: approved-by requires an APPROVED status",
                    None)
        return None, None
    if approval_mode != "delegated":
        return (
            "approval-refused: refusing to set an APPROVED status: approval "
            "is user-only (spec-plan-workflow.approval.mode)",
            None,
        )
    if approved_by is None:
        return (
            "approval-refused: delegated approval requires --approved-by "
            "user-instruction",
            None,
        )
    if approved_by != "user-instruction":
        return ("approval-refused: approved-by must be exactly 'user-instruction'",
                None)
    documented = status_date(status)
    if documented is None:
        return (
            "approval-refused: delegated approval requires a dated status "
            "'APPROVED (<YYYY-MM-DD>)'",
            None,
        )
    return None, f"> approved-by: user-instruction {documented}"


def _rewrite_status(
    text: str, status: str, provenance_line: Optional[str],
) -> str:
    """Write the first ``Status:`` line and maintain the provenance trail.

    Every provenance line outside fenced code blocks is removed first, so a
    non-APPROVED status cleans the trail up and a second run with the same
    arguments is idempotent. For an APPROVED delegated write exactly one
    provenance line is re-inserted directly below the status line.
    """
    drop = set(provenance_line_numbers(text))
    lines = [
        line for index, line in enumerate(text.splitlines(keepends=True))
        if index not in drop
    ]
    status_index = next(
        (index for index, line in enumerate(lines) if _STATUS_LINE_RE.match(line)),
        None,
    )
    if status_index is not None:
        line = lines[status_index]
        match = _STATUS_LINE_RE.match(line)
        ending = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith("\n") else ""
        lines[status_index] = match.group(1) + " " + status + ending
    else:
        title_index = next(
            (index for index, line in enumerate(lines) if line.startswith("# ")),
            None,
        )
        if title_index is None:
            status_index = 0
            lines.insert(0, "> Status: " + status + "\n")
        else:
            if not lines[title_index].endswith(("\n", "\r")):
                lines[title_index] += "\n"
            status_index = title_index + 1
            lines.insert(status_index, "> Status: " + status + "\n")
    if provenance_line is not None:
        if not lines[status_index].endswith(("\n", "\r")):
            lines[status_index] += "\n"
        lines.insert(status_index + 1, provenance_line + "\n")
    return "".join(lines)


def _rewrite_changes_content(
    original: str, updated: str, targeted: set[str],
) -> bool:
    """Postcondition (IC-4): only markers and the status header may change.

    Compares the assembled document with its input. Inside a *targeted* task
    block the checkbox state may change and nothing else; every other block
    stays byte-identical; outside the blocks only the first ``Status:`` line and
    its ``approved-by:`` provenance line may differ. Running the check on the
    final document also covers the ``--status`` path, which the former per-body
    comparison never saw (review F5). The former in-loop comparison was
    tautological: both sides were produced by the same substitution.
    """
    if original == updated:
        return False
    before = {
        task_id: original[start:end]
        for task_id, start, end in _task_blocks(original)
    }
    after = {
        task_id: updated[start:end]
        for task_id, start, end in _task_blocks(updated)
    }
    if set(before) != set(after):
        return True
    for task_id, block in before.items():
        old = _normalize_header_lines(block)
        new = _normalize_header_lines(after[task_id])
        if task_id in targeted:
            old = sub_unfenced(old, CHECKBOX_RE, lambda _match: "")[0]
            new = sub_unfenced(new, CHECKBOX_RE, lambda _match: "")[0]
        if new != old:
            return True
    return _normalize_header_lines(_outside_blocks(original)) != (
        _normalize_header_lines(_outside_blocks(updated))
    )


def _normalize_header_lines(text: str) -> str:
    """Drop the status and provenance lines the writer is allowed to rewrite."""
    return "".join(
        line
        for line in text.splitlines(keepends=True)
        if not _STATUS_LINE_RE.match(line) and not PROVENANCE_LINE_RE.match(line)
    )


def _outside_blocks(text: str) -> str:
    """The document without its task blocks (header, separators, trailing text)."""
    parts: list[str] = []
    cursor = 0
    for _task_id, start, end in _task_blocks(text):
        parts.append(text[cursor:start])
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def update_plan_ledger(plan_path: Path, updates: Mapping[str, bool], *,
                       status: Optional[str] = None,
                       dry_run: bool = False,
                       approved_by: Optional[str] = None,
                       approval_mode: str = DEFAULT_MODE) -> LedgerWriteResult:
    """Rewrite task checkboxes and/or the first ``Status:`` line of a plan.

    ``updates["task-3"] = True`` rewrites every leading ``- [ ]`` / ``- [x]``
    inside the ``task-3`` block to ``- [x]``; ``False`` resets it to ``- [ ]``.
    A checkbox inside a fenced code block is an *example*, not a task step, and
    is left untouched (review F4): the writer rewrites only markers the fence
    scan reports as unfenced, so the parsers' count and the writer's toggle stay
    the same set.
    ``status``, when given, replaces the first ``Status:`` header line (or
    inserts ``> Status: <value>`` directly after the H1 title). The full new
    document is built in memory and written atomically; when nothing changes no
    write happens. Content problems never raise: a missing plan yields
    ``ok=False`` with ``reason="plan-not-found"``, an ``OSError`` yields
    ``reason="io-error:<ClassName>"`` and an unknown task id is reported in
    ``unmatched`` while the other updates are still applied. A rewrite that
    would change anything besides the checkbox markers and the Status/provenance
    header is refused (``reason="ledger-rewrite-changed-content"``) — the
    ``Review-Findings:`` block must survive byte-identical (IC-4).

    Approval guard (issue #1337, IC-5): before ANY mutation an ``APPROVED``
    status is checked against ``approval_mode`` (``spec-plan-workflow.approval``)
    and ``approved_by``. A refusal writes nothing and returns
    ``ok=False`` with ``reason="approval-refused: <detail>"``. In
    ``delegated`` mode an APPROVED write requires
    ``approved_by="user-instruction"`` plus a dated status; the writer then
    maintains exactly one ``> approved-by: user-instruction <date>`` line
    directly below the status. Writing a non-APPROVED status removes every
    provenance line outside fenced code blocks.
    """
    path = Path(plan_path)
    normalized = {
        normalize_task_id(str(raw_id)): bool(flag)
        for raw_id, flag in (updates or {}).items()
    }

    if not path.exists():
        return _result(path, ok=False, reason="plan-not-found", dry_run=dry_run)

    try:
        original = path.read_text(encoding="utf-8")
    except OSError as exc:
        return _result(path, ok=False, reason=f"io-error:{type(exc).__name__}",
                       dry_run=dry_run)

    refusal, provenance_line = _approval_refusal(status, approved_by, approval_mode)
    if refusal is not None:
        return _result(path, ok=False, reason=refusal, dry_run=dry_run)

    updated = original
    toggled = 0
    changed_ids = set()
    matched_ids = set()

    # Back to front: edits at higher offsets never invalidate the offsets of
    # the blocks still to be processed.
    for task_id, start, end in reversed(_task_blocks(original)):
        if task_id not in normalized:
            continue
        matched_ids.add(task_id)
        body = original[start:end]
        target = "x" if normalized[task_id] else " "
        changed = 0

        def _replace(match, _target=target):
            nonlocal changed
            if match.group(1).lower() != _target:
                changed += 1
            return "- [" + _target + "]"

        # Only markers outside a fenced example are rewritten (review F4). A
        # block always starts at an unfenced ``### Task`` header, so the fence
        # state of the slice is the state of the document at that point.
        new_body = sub_unfenced(body, CHECKBOX_RE, _replace)[0]
        if new_body != body:
            updated = updated[:start] + new_body + updated[end:]
        if changed:
            toggled += changed
            changed_ids.add(task_id)

    status_value = None
    if status is not None:
        updated = _rewrite_status(updated, status, provenance_line)
        status_value = status

    # IC-4 invariant, document-level (review F5): the rewrite may change the
    # leading checkbox markers and the Status/provenance header and nothing
    # else. A violation refuses the whole write instead of silently dropping
    # plan content such as the ``Review-Findings:`` block.
    if _rewrite_changes_content(original, updated, matched_ids & set(normalized)):
        return _result(path, ok=False, dry_run=dry_run,
                       reason="ledger-rewrite-changed-content")

    if updated == original:
        return _result(path, ok=True, reason=None, dry_run=dry_run,
                       tasks_updated=changed_ids, checkboxes_toggled=toggled,
                       unmatched=set(normalized) - matched_ids, status=status_value)

    if not dry_run:
        try:
            write_atomic(path, updated)
        except OSError as exc:
            return _result(path, ok=False,
                           reason=f"io-error:{type(exc).__name__}",
                           dry_run=dry_run, tasks_updated=changed_ids,
                           checkboxes_toggled=toggled,
                           unmatched=set(normalized) - matched_ids,
                           status=status_value)

    return _result(path, ok=True, reason=None, dry_run=dry_run,
                   tasks_updated=changed_ids, checkboxes_toggled=toggled,
                   unmatched=set(normalized) - matched_ids, status=status_value)


def set_plan_status(plan_path: Path, status: str, *,
                    dry_run: bool = False,
                    approved_by: Optional[str] = None,
                    approval_mode: str = DEFAULT_MODE) -> LedgerWriteResult:
    """Set the first ``Status:`` header line of a plan document.

    Thin wrapper over :func:`update_plan_ledger` with no checkbox updates. The
    value is written verbatim and read back by ``parse_plan_ledger``; the
    approval guard and provenance handling are the ones documented there
    (issue #1337).
    """
    return update_plan_ledger(
        plan_path, {}, status=status, dry_run=dry_run,
        approved_by=approved_by, approval_mode=approval_mode,
    )


def _print_result(result: LedgerWriteResult) -> None:
    """Print the human-readable result of a ledger write.

    CLI output is a documented exception to the "no ``print`` in ``lib``"
    convention (same as ``spec_plan_validate``): the mode is terminal-facing.
    """
    print(f"  i  plan-ledger: {result.plan_path}")
    if not result.ok:
        print(f"  !  not written ({result.reason})", file=sys.stderr)
        return
    if result.dry_run:
        print("     dry-run — no file written")
    verb = "would toggle" if result.dry_run else "toggled"
    print(f"     tasks updated: {', '.join(result.tasks_updated) or '(none)'}")
    print(f"     checkboxes {verb}: {result.checkboxes_toggled}")
    if result.status is not None:
        print(f"     status: {result.status}")
    if result.unmatched:
        print(f"     unmatched task ids: {', '.join(result.unmatched)}",
              file=sys.stderr)


def handle_update_plan_ledger(ctx) -> None:
    """CLI handler for ``sync.py --update-plan-ledger`` (IC-05).

    Required input is the plan path plus at least one action (``--task`` and/or
    ``--status``). Validation is manual (``sys.exit(1)``), so a missing
    argument reports exit code 1 rather than argparse's default 2. The write is
    restricted to the project root and exits 0 only when the plan was written
    and no task id was unmatched.
    """
    args = ctx.args
    ctx.mode = MODE
    log = getattr(ctx, "log", None)

    raw_plan = getattr(args, "update_plan_ledger", None)
    task_ids = [str(task) for task in (getattr(args, "task", None) or [])]
    status = getattr(args, "status", None)
    approved_by = getattr(args, "approved_by", None)
    reopen = bool(getattr(args, "open", False))
    dry_run = bool(getattr(args, "dry_run", False))
    approval_mode = resolve_approval_mode(
        (getattr(ctx, "config", None) or {}).get("spec-plan-workflow")
    )

    # M3: required-argument validation belongs to the handler, so the exit
    # code is 1 (usage error) instead of argparse's 2.
    if not raw_plan:
        print("  !  --update-plan-ledger requires a plan path", file=sys.stderr)
        sys.exit(1)
    if not task_ids and status is None:
        print("  !  --update-plan-ledger requires --task and/or --status",
              file=sys.stderr)
        sys.exit(1)

    project_root = Path(ctx.project_root).resolve()
    plan_path = Path(raw_plan)
    if not plan_path.is_absolute():
        plan_path = project_root / plan_path

    # Mutations are confined to the project root.
    try:
        plan_path.resolve().relative_to(project_root)
    except ValueError:
        print(f"  !  plan path outside the project root: {plan_path}",
              file=sys.stderr)
        sys.exit(1)
    plan_path = plan_path.resolve()

    updates: dict[str, bool] = {}
    for task in task_ids:
        task_id = normalize_task_id(task)
        if task_id in updates:
            print(f"  !  duplicate task id after normalization: {task_id}",
                  file=sys.stderr)
            sys.exit(1)
        updates[task_id] = not reopen
    if log is not None:
        log.note(MODE, f"{plan_path} tasks={sorted(updates)} status={status} "
                       f"approved_by={approved_by} approval_mode={approval_mode}")

    result = update_plan_ledger(
        plan_path, updates, status=status, dry_run=dry_run,
        approved_by=approved_by, approval_mode=approval_mode,
    )
    _print_result(result)

    code = 0 if (result.ok and not result.unmatched) else 1
    if log is not None:
        log.note(MODE, f"exit {code} ok={result.ok} unmatched={list(result.unmatched)}")
    sys.exit(code)
