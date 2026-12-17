"""Memory consolidation checks for ``agent-memory`` directories (#1569).

Read-only guard for one explicitly passed memory directory: line and size
limits of ``MEMORY.md`` plus orphan topic files. No writes, no provider paths,
no role enumeration.

Spec: ``SPEC-memory-consolidation-1569``
(``docs/specs/2026-12-15-memory-consolidation-1569-spec.md``).
"""

from __future__ import annotations

from pathlib import Path

from .consistency.report import Finding, Severity

#: Doku-Guideline (agent-memory.md:53, :192) -- index below 150 lines.
DEFAULT_LINE_WARN = 150
#: Harness load limit (agent-memory.md:40) -- only the first 200 lines load.
DEFAULT_LINE_ERROR = 200
#: "25 KB" from agent-memory.md:40, interpreted as 25 KiB (25 600 bytes).
DEFAULT_SIZE_ERROR_BYTES = 25 * 1024

CHECK_LINE_LIMIT = "memory-consolidation.line-limit"
CHECK_SIZE_LIMIT = "memory-consolidation.size-limit"
CHECK_ORPHAN_TOPIC = "memory-consolidation.orphan-topic"

_MEMORY_INDEX = "MEMORY.md"
_SEVERITY_ORDER = (Severity.ERROR, Severity.WARNING, Severity.INFO)


def _sort_key(finding: Finding) -> tuple:
    return (_SEVERITY_ORDER.index(finding.severity), finding.check, finding.file)


def _count_lines(text: str) -> int:
    return len(text.splitlines())


def _line_findings(lines: int, line_warn: int, line_error: int) -> list[Finding]:
    if lines > line_error:
        return [Finding(
            severity=Severity.ERROR,
            check=CHECK_LINE_LIMIT,
            file=_MEMORY_INDEX,
            message=(
                f"MEMORY.md has {lines} lines; "
                f"the harness loads only the first {line_error}"
            ),
            suggestion=(
                f"Consolidate MEMORY.md below {line_error} lines; "
                "keep details in topic files."
            ),
        )]
    if lines > line_warn:
        return [Finding(
            severity=Severity.WARNING,
            check=CHECK_LINE_LIMIT,
            file=_MEMORY_INDEX,
            message=f"MEMORY.md has {lines} lines (guideline: {line_warn})",
            suggestion="Move details into topic files and leave one-line pointers.",
        )]
    return []


def _size_finding(size: int, size_error_bytes: int) -> Finding | None:
    if size <= size_error_bytes:
        return None
    return Finding(
        severity=Severity.ERROR,
        check=CHECK_SIZE_LIMIT,
        file=_MEMORY_INDEX,
        message=f"MEMORY.md is {size} bytes (limit: {size_error_bytes})",
        suggestion="Move details into topic files.",
    )


def _topic_candidates(memory_dir: Path) -> list[Path]:
    """Direct ``*.md`` children of ``memory_dir`` except ``MEMORY.md``."""
    return sorted(
        path for path in memory_dir.iterdir()
        if path.is_file() and path.suffix == ".md" and path.name != _MEMORY_INDEX
    )


def _orphan_findings(memory_dir: Path, index_text: str) -> list[Finding]:
    return [
        Finding(
            severity=Severity.WARNING,
            check=CHECK_ORPHAN_TOPIC,
            file=candidate.name,
            message="topic file is not referenced in MEMORY.md",
            suggestion="Reference the file by name in MEMORY.md or remove it.",
        )
        for candidate in _topic_candidates(memory_dir)
        if candidate.name not in index_text
    ]


def check_memory_dir(
    memory_dir: Path,
    *,
    line_warn: int = DEFAULT_LINE_WARN,
    line_error: int = DEFAULT_LINE_ERROR,
    size_error_bytes: int = DEFAULT_SIZE_ERROR_BYTES,
) -> list[Finding]:
    """Check one memory directory (read-only) and return sorted findings."""
    if not memory_dir.exists():
        raise FileNotFoundError(f"memory directory not found: {memory_dir}")
    if not memory_dir.is_dir():
        raise NotADirectoryError(f"memory directory is not a directory: {memory_dir}")
    index_path = memory_dir / _MEMORY_INDEX
    if not index_path.exists():
        raise FileNotFoundError(f"{_MEMORY_INDEX} not found in {memory_dir}")
    text = index_path.read_text(encoding="utf-8")
    size = index_path.stat().st_size

    findings: list[Finding] = []
    findings.extend(_line_findings(_count_lines(text), line_warn, line_error))
    size_finding = _size_finding(size, size_error_bytes)
    if size_finding is not None:
        findings.append(size_finding)
    findings.extend(_orphan_findings(memory_dir, text))
    return sorted(findings, key=_sort_key)
