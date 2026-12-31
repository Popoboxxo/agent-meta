"""Single source for approval-mode resolution and approval markers (issue #1337).

Three consumers share this module so they can never drift:

* the ledger writer (:mod:`lib.plan_ledger`) -- refuses to write an
  ``APPROVED`` status it is not allowed to write and maintains the
  provenance line,
* the spec/plan consistency check (:mod:`lib.consistency.spec_plan`) --
  audits the provenance trail,
* the template variable builder (:mod:`lib.config`) -- renders the
  ``delegated`` convention text.

``spec-plan-workflow.approval.mode`` is the only switch: ``user-only``
(default) keeps today's behaviour, ``delegated`` lets an agent set
``Status: APPROVED`` on an explicit user instruction. Every read path is
fail-closed: anything except the exact string ``delegated`` resolves to
``user-only``. The one hard-exit place for the config value is
``config._validate_spec_plan_approval``.
"""
from __future__ import annotations

import re
from datetime import date

VALID_MODES = frozenset({"user-only", "delegated"})
DEFAULT_MODE = "user-only"

#: The validator's approval marker (formerly ``spec_plan._APPROVED_RE``).
#: Bold ``**Status:** APPROVED`` and a leading ``>`` both count; ``\b`` after
#: APPROVED keeps ``APPROVED_WITH_NOTES`` from matching.
APPROVED_STATUS_RE = re.compile(
    r"(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*\**APPROVED\b"
)

#: Any line that starts a provenance entry (loose on purpose: this is the
#: cleanup/audit matcher, the strict format check uses :data:`PROVENANCE_RE`).
#: ``(?m)`` makes ``^`` line-anchored; consumers always evaluate ONE line at a
#: time (``text.splitlines()``), never the whole text via ``search``/``findall``.
PROVENANCE_LINE_RE = re.compile(r"(?im)^[ \t]*>?[ \t]*\**approved-by:")

#: Strict provenance format, applied exclusively via ``fullmatch`` on ONE line.
PROVENANCE_RE = re.compile(
    r"(?i)^[ \t]*>?[ \t]*\**approved-by:\**[ \t]*user-instruction[ \t]+"
    r"(\d{4}-\d{2}-\d{2})[ \t]*$"
)

#: The only accepted date shape — used to *find* a date in a status line and
#: to gate :func:`is_valid_iso_date`. ``date.fromisoformat`` also accepts the
#: compact ``YYYYMMDD`` form (Python 3.11+), which the provenance grammar
#: (``approved-by: user-instruction YYYY-MM-DD``) never allows (#1593-18).
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def resolve_approval_mode(block: dict | None) -> str:
    """Resolve the approval mode from the ``spec-plan-workflow`` mapping.

    Non-exiting read path (the hard exit lives in
    ``config._validate_spec_plan_approval``): returns ``'delegated'`` only for
    exactly that value, otherwise ``'user-only'`` -- fail-closed against
    typos, ``None`` and wrong types.
    """
    if not isinstance(block, dict):
        return DEFAULT_MODE
    approval = block.get("approval")
    if not isinstance(approval, dict):
        return DEFAULT_MODE
    return "delegated" if approval.get("mode") == "delegated" else DEFAULT_MODE


def is_approved_status(status: str) -> bool:
    """True iff the line the writer would produce matches the validator view.

    The ledger writer replaces the status value of an existing ``Status:``
    line (keeping its ``>``/bold prefix) or inserts ``> Status: <status>``.
    Probing the canonical ``> Status: <status>`` form makes the writer's
    notion of ``APPROVED`` identical to the validator's by construction.
    """
    return bool(APPROVED_STATUS_RE.search("> Status: " + status))


def is_valid_iso_date(value: str) -> bool:
    """True for a real calendar day in strict ``YYYY-MM-DD`` form.

    The shape is checked *before* parsing: ``date.fromisoformat`` also accepts
    the compact ``YYYYMMDD`` form (Python 3.11+), which the provenance grammar
    (``approved-by: user-instruction YYYY-MM-DD``) never allows (#1593-18).
    """
    if not isinstance(value, str) or not _ISO_DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return True


def status_date(status_line: str) -> str | None:
    """First valid ISO date of a status line, else ``None``.

    The writer never invents a date and never reads the clock: the date of
    the provenance line is always the date documented in the status itself.
    """
    for match in _ISO_DATE_RE.finditer(status_line or ""):
        if is_valid_iso_date(match.group(0)):
            return match.group(0)
    return None


def provenance_line_numbers(text: str) -> list[int]:
    """0-based line indices of provenance lines outside fenced code blocks.

    Single source for the writer cleanup (:mod:`lib.plan_ledger`) and the
    consistency check (:mod:`lib.consistency.spec_plan`). Lines are evaluated
    one by one via ``text.splitlines()``; a fence line's stripped form starts
    with ```` ``` ```` or ``~~~`` and opens the fence with that marker, which
    only the same marker closes again, so quoted examples inside fenced blocks
    stay untouched and a nested-looking marker of the other kind is ignored.
    """
    result: list[int] = []
    fence_marker: str | None = None
    for index, line in enumerate(text.splitlines()):
        stripped = line.strip()
        marker = next(
            (m for m in ("```", "~~~") if stripped.startswith(m)), None
        )
        if marker is not None:
            if fence_marker is None:
                fence_marker = marker
            elif fence_marker == marker:
                fence_marker = None
            continue
        if fence_marker is not None:
            continue
        if PROVENANCE_LINE_RE.match(line):
            result.append(index)
    return result
