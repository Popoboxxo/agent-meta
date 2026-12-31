"""Handback-state contract for orchestrator reports (issue #1176, IC-2).

Pure, I/O-free helpers that classify a subagent report as a non-terminal
``waiting`` handback, a terminal ``final`` handback, or ``legacy`` (no state
marker — today's semantics, treated as final by the parent).

The marker is the report contract documented in the orchestrator template:

    HANDOFF_STATE: waiting | final
    PENDING_REPORTS: <n>

Tolerant by design (whitespace, case): a malformed marker never raises, it
degrades to ``legacy`` so the parent keeps the pre-#1176 behaviour instead of
losing a report.

Re-exported from :mod:`scripts.lib.orchestration` (the documented import
path). It lives in its own module as a small, self-contained unit instead of
growing ``orchestration.py`` further (that module is already at its size
limit).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "HANDOFF_STATE_FINAL",
    "HANDOFF_STATE_WAITING",
    "HandbackVerdict",
    "classify_handback",
    "parse_handback_state",
]

HANDOFF_STATE_WAITING = "waiting"
HANDOFF_STATE_FINAL = "final"

# State values the parent understands (the template's IC-1 contract).
_KNOWN_STATES = (HANDOFF_STATE_WAITING, HANDOFF_STATE_FINAL)

# Line-anchored, case-insensitive, leading whitespace tolerated. MULTILINE so
# the marker may appear anywhere in the report; every occurrence is collected
# (the first known value is the effective state, further differing values feed
# the ambiguous-state check in classify_handback).
_STATE_LINE_RE = re.compile(
    r"^[ \t]*HANDOFF_STATE[ \t]*:[ \t]*(\S+)", re.IGNORECASE | re.MULTILINE
)
_PENDING_LINE_RE = re.compile(
    r"^[ \t]*PENDING_REPORTS[ \t]*:[ \t]*(-?\d+)", re.IGNORECASE | re.MULTILINE
)


@dataclass(frozen=True)
class HandbackVerdict:
    """Classification of one orchestrator/subagent report.

    ``state``: ``waiting`` (non-terminal, the track stays open), ``final``
    (terminal handback) or ``legacy`` (no ``HANDOFF_STATE`` marker — treated
    exactly like a final report, IC-6 backward compatibility).
    ``pending_reports``: declared open worker reports (0 when absent).
    ``violation``: contract breach detected in the report, or ``None``:
    ``final-with-pending`` (final claimed with open reports),
    ``final-with-open-ledger`` (final claimed with open ledger checkboxes),
    ``orphan-pending`` (``PENDING_REPORTS`` without any ``HANDOFF_STATE``) or
    ``ambiguous-state`` (conflicting state lines).
    """

    state: Literal["waiting", "final", "legacy"]
    pending_reports: int
    violation: str | None


def _state_values(report: str) -> list[str]:
    """Every normalized HANDOFF_STATE value, in document order."""
    return [m.group(1).strip().lower() for m in _STATE_LINE_RE.finditer(report or "")]


def parse_handback_state(report: str) -> tuple[str | None, int]:
    """Read the first HANDOFF_STATE / PENDING_REPORTS lines of a report.

    Returns ``(state, pending_reports)``: ``state`` is the first normalized
    state value when it is a known one (``waiting``/``final``), else ``None``;
    ``pending_reports`` is the first count, clamped to >= 0, ``0`` when absent.
    Never raises (tolerant parser, IC-2): malformed values degrade to absent.
    """
    values = _state_values(report)
    state = values[0] if values and values[0] in _KNOWN_STATES else None
    pending = 0
    match = _PENDING_LINE_RE.search(report or "")
    if match:
        pending = max(int(match.group(1)), 0)
    return state, pending


def classify_handback(
    report: str, ledger_open_tasks: int | None = None
) -> HandbackVerdict:
    """Classify a report against the IC-1 handback contract.

    ``ledger_open_tasks`` is the caller-counted number of open checkboxes of
    the plan ledger the report references (no file I/O here): a final report
    with more than 0 open tasks is a ``final-with-open-ledger`` violation.

    Precedence of the single ``violation`` field: ``final-with-pending`` >
    ``final-with-open-ledger`` > ``orphan-pending`` > ``ambiguous-state``.
    ``PLAN_STATUS: blocked`` is a terminal escalation, not a violation by
    itself; it never masks open worker reports or ledger tasks.
    """
    values = _state_values(report)
    state, pending = parse_handback_state(report)
    ambiguous = len(set(values)) > 1

    if state == HANDOFF_STATE_WAITING:
        # Accepted with PENDING_REPORTS absent or 0 on purpose (OQ-6): the
        # classifier only reads the declared marker, it does not judge
        # progress (whether anything is really still running) — that is the
        # parent's job.
        return HandbackVerdict(state, pending, "ambiguous-state" if ambiguous else None)
    if state == HANDOFF_STATE_FINAL:
        if pending > 0:
            violation = "final-with-pending"
        elif ledger_open_tasks is not None and ledger_open_tasks > 0:
            violation = "final-with-open-ledger"
        elif ambiguous:
            violation = "ambiguous-state"
        else:
            violation = None
        return HandbackVerdict(state, pending, violation)
    # No usable marker: legacy semantics (IC-6) plus the orphan signal when a
    # PENDING_REPORTS line exists without HANDOFF_STATE. A single present but
    # unrecognized HANDOFF_STATE value degrades here on purpose (OQ-9
    # tolerant parser): it is treated like an absent marker, never raised on.
    # Contradictory HANDOFF_STATE values are still reported as ambiguous.
    if pending > 0:
        violation = "orphan-pending"
    elif ambiguous:
        violation = "ambiguous-state"
    else:
        violation = None
    return HandbackVerdict("legacy", pending, violation)
