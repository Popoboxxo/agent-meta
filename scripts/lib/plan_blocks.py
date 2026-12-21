"""Plan-document task-block geometry: the single section-bounded splitter.

Three readers need the same answer to "which text belongs to task X": the plan
ledger writer (``sync.py --update-plan-ledger``), the plan parser
(``parse_task_ledgers`` / ``parse_plan_ledger``) and the validator's task
contract (``parse_plan_task_contracts``). A second implementation drifts: the
writer toggles a checkbox the parser attributes to nobody, or the parser counts
a checkbox the writer never touches (review R1/R6).

A block starts at its ``### Task`` header and ends at the earlier of:

- the next task header,
- the next ``##`` section heading (``SECTION_BREAK_RE``),
- the end of the document.

Without the ``##`` bound the last task runs to EOF and swallows the trailing
plan sections (``## Deviations``, ``## Self-Review``, ...): their prose is read
as task fields and their checkboxes as task steps (review R1).

Both boundaries ignore headings inside fenced code blocks: a fenced ``##`` or
``###`` is an *example*, never plan structure (review R3/R4). A fenced example
must not truncate the surrounding task block, and it must not open a section
that opts a legacy plan into the contract.

Leaf module (standard library plus :mod:`lib.plan_identity`): no dependency on
the consistency layer, so the writer and the validator can both use it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from .plan_identity import TASK_HEADER_RE, normalize_task_id

#: Start of a level-2 section heading. ``###`` does not match (the third ``#``
#: is not a blank), so task headers and section headings stay distinguishable.
SECTION_BREAK_RE = re.compile(r"(?m)^##[ \t]+")

#: A fenced code block delimiter: three or more backticks or tildes plus an
#: optional info string. Leading blanks are tolerated on purpose: a code block
#: nested in a list item is indented, and plan examples are routinely indented
#: further. The marker is anchored at the line start, so an inline backtick run
#: in prose never starts a fence.
_FENCE_LINE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class TaskBlock:
    """Geometry of one ``### Task`` block.

    ``header_start`` is the offset of the ``### Task`` header, ``body_start``
    the offset just behind the header text (before its line break) and ``end``
    the first offset after the block. ``text[header_start:end]`` is the whole
    block, ``text[body_start:end]`` its body.
    """

    task_id: str
    title: str
    header_start: int
    body_start: int
    end: int


def _fence_marker(line: str) -> tuple[str, int, str] | None:
    """``(char, length, info)`` for a fence delimiter line, else ``None``."""
    match = _FENCE_LINE_RE.match(line)
    if match is None:
        return None
    marker = match.group(1)
    return marker[0], len(marker), match.group(2)


def _closes_fence(open_fence: tuple[str, int], marker: tuple[str, int, str]) -> bool:
    """True when *marker* closes *open_fence*.

    A closing fence uses the same character, is **at least as long** as the
    opening fence (a three-backtick line cannot close a four-backtick block —
    it is example content) and carries no info string.
    """
    char, length, info = marker
    return char == open_fence[0] and length >= open_fence[1] and not info.strip()


def _scan(text: str) -> Iterator[tuple[str, bool]]:
    """Yield ``(line, fenced)`` for every line; delimiters count as fenced."""
    fence: tuple[str, int] | None = None
    for line in text.splitlines(keepends=True):
        marker = _fence_marker(line)
        if fence is None:
            if marker is not None:
                fence = (marker[0], marker[1])
                yield line, True
                continue
            yield line, False
            continue
        if marker is not None and _closes_fence(fence, marker):
            fence = None
        yield line, True


def without_fenced_blocks(text: str) -> str:
    """*text* without its fenced code blocks and their delimiters.

    A fenced block is an *example*, never plan content: an ``RVW`` id, a
    ``Review-Findings:`` line, a ``##`` heading or a table inside it must not
    declare a finding, open a section or shape a task block (review R2/R3/R4).
    """
    return "".join(line for line, fenced in _scan(text) if not fenced)


def iter_task_blocks(text: str) -> tuple[TaskBlock, ...]:
    """Every task block of *text*, in document order.

    The section- and fence-aware single source for the ledger writer, the
    ledger parser and the task-contract reader.
    """
    blocks: list[TaskBlock] = []
    open_block: TaskBlock | None = None
    offset = 0

    def _close(end: int) -> None:
        nonlocal open_block
        if open_block is not None:
            blocks.append(
                TaskBlock(
                    open_block.task_id,
                    open_block.title,
                    open_block.header_start,
                    open_block.body_start,
                    end,
                )
            )
            open_block = None

    for line, fenced in _scan(text):
        if not fenced:
            header = TASK_HEADER_RE.match(line)
            if header is not None:
                _close(offset)
                open_block = TaskBlock(
                    normalize_task_id(header.group(1).strip()),
                    (header.group(2) or "").strip(),
                    offset,
                    offset + header.end(),
                    offset + len(line),
                )
            elif SECTION_BREAK_RE.match(line):
                _close(offset)
        offset += len(line)
    _close(len(text))
    return tuple(blocks)
