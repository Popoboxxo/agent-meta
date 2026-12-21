"""Plan-document task-block geometry: the single section- and fence-aware splitter.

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

The reason this module owns the fence scan and not its callers (review F2/F4):
a fenced example is documentation. A checkbox inside one is no task step, so
the writer must not toggle it and the parsers must not count it — and a
``mermaid`` block inside one is no diagram, so the matrix check must not accept
it. Every such question goes through :func:`scan_lines`,
:func:`section_lines`, :func:`checkbox_states` or :func:`iter_unfenced_matches`
here, so "is this line code?" has exactly one answer.

Leaf module (standard library plus :mod:`lib.plan_identity`): no dependency on
the consistency layer, so the writer and the validator can both use it.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .plan_identity import TASK_HEADER_RE, normalize_task_id

#: Start of a level-2 section heading. ``###`` does not match (the third ``#``
#: is not a blank), so task headers and section headings stay distinguishable.
SECTION_BREAK_RE = re.compile(r"(?m)^##[ \t]+")

#: The single canonical checkbox marker: ``- [ ]``, ``- [x]``, ``- [X]``. Only
#: line-leading markers count, indentation is ignored. The ledger writer and
#: both ledger parsers import this one pattern (review F4/R6), so a marker one
#: of them reads is exactly the marker the other rewrites.
CHECKBOX_RE = re.compile(r"^- \[( |x|X)\]", re.MULTILINE)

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


@dataclass(frozen=True)
class ScanLine:
    """One line of a document with its code-fence state.

    ``fenced`` is true for the delimiter lines themselves as well as for their
    content, so "inside a code block" is one flag. ``opens_fence`` carries the
    opening delimiter's info string (``"mermaid"`` for ```` ```mermaid ````)
    and is ``None`` for every other line — a content line inside a block is
    ``fenced`` but opens nothing.
    """

    offset: int
    line: str
    fenced: bool
    opens_fence: str | None = None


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


def scan_lines(text: str) -> tuple[ScanLine, ...]:
    """Every line of *text* with its offset and code-fence state.

    The single fence pass (review F2/F4): :func:`without_fenced_blocks`,
    :func:`iter_task_blocks`, :func:`section_lines`,
    :func:`iter_unfenced_matches` and :func:`unclosed_fence_line` all read the
    document through this function, so no reader can disagree about which
    lines are code.
    """
    lines: list[ScanLine] = []
    fence: tuple[str, int] | None = None
    offset = 0
    for line in text.splitlines(keepends=True):
        marker = _fence_marker(line)
        if fence is None:
            if marker is not None:
                fence = (marker[0], marker[1])
                lines.append(ScanLine(offset, line, True, marker[2]))
            else:
                lines.append(ScanLine(offset, line, False))
        else:
            if marker is not None and _closes_fence(fence, marker):
                fence = None
            lines.append(ScanLine(offset, line, True))
        offset += len(line)
    return tuple(lines)


def without_fenced_blocks(text: str) -> str:
    """*text* without its fenced code blocks and their delimiters.

    A fenced block is an *example*, never plan content: an ``RVW`` id, a
    ``Review-Findings:`` line, a ``##`` heading or a table inside it must not
    declare a finding, open a section or shape a task block (review R2/R3/R4).
    """
    return "".join(
        scan_line.line for scan_line in scan_lines(text) if not scan_line.fenced
    )


def iter_task_blocks(text: str) -> tuple[TaskBlock, ...]:
    """Every task block of *text*, in document order.

    The section- and fence-aware single source for the ledger writer, the
    ledger parser and the task-contract reader.
    """
    blocks: list[TaskBlock] = []
    open_block: TaskBlock | None = None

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

    for scan_line in scan_lines(text):
        if scan_line.fenced:
            continue
        header = TASK_HEADER_RE.match(scan_line.line)
        if header is not None:
            _close(scan_line.offset)
            open_block = TaskBlock(
                normalize_task_id(header.group(1).strip()),
                (header.group(2) or "").strip(),
                scan_line.offset,
                scan_line.offset + header.end(),
                scan_line.offset + len(scan_line.line),
            )
        elif SECTION_BREAK_RE.match(scan_line.line):
            _close(scan_line.offset)
    _close(len(text))
    return tuple(blocks)


def section_lines(
    text: str, heading: re.Pattern[str],
) -> tuple[ScanLine, ...] | None:
    """Body lines of the section opened by the first **unfenced** *heading*.

    *heading* is matched against one line at a time (the callers' patterns are
    line-anchored ``^## …$`` patterns). The body ends at the next ``##``
    heading outside a code fence or at the end of the document; the heading
    line itself is not part of the body.

    ``None`` when no line outside a fence matches: a fenced example heading
    opens no section (review R3/F2) — the caller reports "no section" instead of
    auditing an example. Returning the lines (not a text slice) is the point:
    the caller can ask each of them whether it opens a fence.
    """
    lines = scan_lines(text)
    start: int | None = None
    for index, scan_line in enumerate(lines):
        if scan_line.fenced:
            continue
        if heading.search(scan_line.line) is not None:
            start = index + 1
            break
    if start is None:
        return None
    body: list[ScanLine] = []
    for scan_line in lines[start:]:
        if not scan_line.fenced and SECTION_BREAK_RE.match(scan_line.line):
            break
        body.append(scan_line)
    return tuple(body)


def iter_unfenced_matches(
    text: str, pattern: re.Pattern[str],
) -> Iterator[re.Match[str]]:
    """Matches of *pattern* that do **not** start inside a fenced code block.

    The pattern runs over the whole of *text* (so ``^``-anchored patterns keep
    their line semantics) and a match is dropped when it starts on a fenced
    line, delimiter lines included.
    """
    fenced = [
        (scan_line.offset, scan_line.offset + len(scan_line.line))
        for scan_line in scan_lines(text)
        if scan_line.fenced
    ]
    for match in pattern.finditer(text):
        position = match.start()
        if any(fence_start <= position < fence_end
               for fence_start, fence_end in fenced):
            continue
        yield match


def sub_unfenced(
    text: str, pattern: re.Pattern[str], repl: Callable[[re.Match[str]], str],
) -> tuple[str, int]:
    """Rewrite *pattern* matches outside fenced blocks; return ``(text, count)``.

    The replacement side of :func:`iter_unfenced_matches`, so the ledger writer
    can never toggle a checkbox that lives in an example block (review F4).
    """
    matches = list(iter_unfenced_matches(text, pattern))
    if not matches:
        return text, 0
    parts: list[str] = []
    cursor = 0
    for match in matches:
        parts.append(text[cursor:match.start()])
        parts.append(repl(match))
        cursor = match.end()
    parts.append(text[cursor:])
    return "".join(parts), len(matches)


def checkbox_states(
    text: str, *, start: int | None = None, end: int | None = None,
) -> tuple[str, ...]:
    """States (``" "``, ``"x"``, ``"X"``) of the checkboxes outside fences.

    ``start``/``end`` restrict the *selection* to a character range of *text*;
    the fence state is always derived from the whole document, so a caller that
    passes a task block's offsets gets the same answer as the writer that
    rewrites it (review F4).
    """
    lower = 0 if start is None else start
    upper = len(text) if end is None else end
    return tuple(
        match.group(1)
        for match in iter_unfenced_matches(text, CHECKBOX_RE)
        if lower <= match.start() < upper
    )


def unclosed_fence_line(text: str) -> int | None:
    """1-based line number of a fence that is never closed, else ``None``.

    Everything behind an unclosed fence counts as example text, so the task
    blocks behind it disappear from every reader. The validator reports the
    line instead of silently auditing a truncated document (review F6).
    """
    fence: tuple[str, int] | None = None
    opened: int | None = None
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        marker = _fence_marker(line)
        if fence is None:
            if marker is not None:
                fence = (marker[0], marker[1])
                opened = number
            continue
        if marker is not None and _closes_fence(fence, marker):
            fence = None
            opened = None
    return opened
