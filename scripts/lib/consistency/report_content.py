"""Report-completeness contract for delivered analysis/audit reports (#1278).

An analysis/audit report is a deliverable, but a filled-in skeleton looks
exactly like a finished report: same location, same headings, same file name.
This check makes the difference machine-readable:

* a status header in the first 20 lines (``> Status: WIP`` /
  ``> Status: ABGESCHLOSSEN``, ``DRAFT`` and ``FINAL`` accepted as documented
  aliases),
* the mandatory ``## Nicht geprüft`` / ``## Not verified`` section,
* no leftover pending markers (``_(pending)_``, ``TODO``, ``TBD``,
  ``_(wird nach Abschluss befüllt)_``) in a report that claims to be final,
* optionally (``check_citations=True``) a plausibility lint for inline
  ``path:line`` / ``path:start-end`` citations.

Scope comes from the artifact-location matrix (classes ``analysis`` and
``audits``), not from a second path list; a project without a resolvable matrix
falls back to ``docs/analysis`` + ``docs/audits`` with one stderr notice.

Severity ratchet: ``report.completeness`` is ERROR only for files in
``changed_files`` and WARNING for the existing stock, so ~26 legacy reports do
not force a mass backfill. Everything else is WARNING by design and never
changes the exit code.

The citation lint checks range plausibility only -- the file exists below the
project root and the cited range exists in the file. It never judges whether
the cited line supports the claim.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Optional

from ..artifact_locations import resolve_artifact_locations
from .artifact_locations import matches_any
from .report import Finding, Severity

# ---------------------------------------------------------------------------
# Public contract (Spec IC-1278-1 / IC-1278-2)
# ---------------------------------------------------------------------------
REPORT_STATUS_RE = re.compile(
    r"(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*\**?(WIP|ABGESCHLOSSEN|FINAL|DRAFT)\b"
)

PENDING_MARKERS: tuple[re.Pattern, ...] = (
    re.compile(r"_\(pending\)_"),
    re.compile(r"\bTODO\b"),
    re.compile(r"\bTBD\b"),
    re.compile(r"_\(wird nach Abschluss befüllt\)_"),
)

CHECK_COMPLETENESS = "report.completeness"
CHECK_INCOMPLETE_FINAL = "report.incomplete-final"
CHECK_DUPLICATE_STATUS = "report.duplicate-status"
CHECK_CITATION_UNRESOLVED = "report.citation-unresolved"
CHECK_CITATION_RANGE = "report.citation-range"
CHECK_CITATION_SHORTHAND = "report.citation-shorthand"
CHECK_CITATION_OUTSIDE_ROOT = "report.citation-outside-root"

#: Scope classes of the artifact-location matrix (Issue #1278 statement).
_SCOPE_CLASSES = ("analysis", "audits")

#: Documented fallback when the matrix is disabled or cannot be resolved.
_FALLBACK_PATHS = ("docs/analysis", "docs/audits")

#: Index/readme pages are navigation, never reports.
_SKIP_NAMES = frozenset({"index.md", "readme.md"})

#: A status header only counts inside this window (Spec IC-1278-1).
_STATUS_WINDOW = 20

#: ``DRAFT`` is the documented alias of ``WIP``, ``FINAL`` of ``ABGESCHLOSSEN``.
_FINAL_STATUSES = frozenset({"ABGESCHLOSSEN", "FINAL"})

#: Any ``Status:`` line (also an invalid value) -- only used to name the value
#: when no enum value was found.
_STATUS_ANY_RE = re.compile(
    r"(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*(.*?)[ \t]*$"
)

_REQUIRED_SECTION_RE = re.compile(r"(?m)^##[ \t]+(?:Nicht geprüft|Not verified)\b")

#: End of a ``##`` section: the next level-1/2 heading.
_NEXT_SECTION_RE = re.compile(r"(?m)^#{1,2}[ \t]")

# ---------------------------------------------------------------------------
# Citation form (Spec IC-1278-2)
# ---------------------------------------------------------------------------
_CITATION_SUFFIXES = (
    "py", "md", "yaml", "yml", "json", "jsonc", "sh", "bash", "toml", "txt",
    "cfg", "ini", "html", "js", "ts", "tsx", "css",
)
_CITATION_RE = re.compile(
    r"(?P<path>[^\s:`<>\"'()\[\]{}]+?\.(?:"
    + "|".join(_CITATION_SUFFIXES)
    + r")):(?P<start>\d+)(?:-(?P<end>\d+))?"
)
_FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def check_report_completeness(
    project_root: Path,
    project_config: Optional[Mapping] = None,
    *,
    agent_meta_root: Optional[Path] = None,
    changed_files: Optional[set[str]] = None,
    check_citations: bool = False,
) -> list[Finding]:
    """Return every ``report.*`` finding for the project's analysis/audit reports.

    *project_root* is the tree that holds the reports; *agent_meta_root* only
    supplies the artifact-location presets. ``changed_files`` is the
    repo-relative ratchet input (ERROR for changed reports, WARNING for the
    existing stock). ``check_citations`` enables the opt-in citation lint.
    Never raises: an unreadable report becomes one ``report.completeness``
    finding, an unresolvable matrix falls back to the documented paths.
    """
    project_root = Path(project_root)
    scope_paths, excluded = _resolve_scope(
        project_root, project_config, agent_meta_root,
    )

    findings: list[Finding] = []
    # One content cache per run: many reports cite the same handful of files,
    # and every range check needs the target's content anyway (#1593).
    citation_cache: dict[Path, Optional[str]] = {}
    for path, relpath in _iter_reports(project_root, scope_paths, excluded):
        findings.extend(
            _check_report(
                project_root, path, relpath, changed_files, check_citations,
                citation_cache,
            )
        )
    return findings


# ---------------------------------------------------------------------------
# Scope resolution
# ---------------------------------------------------------------------------
def _resolve_scope(
    project_root: Path,
    project_config: Optional[Mapping],
    agent_meta_root: Optional[Path],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``(class_paths, legacy_and_unmanaged_patterns)``.

    Any resolution failure and ``artifact-locations.enabled: false`` both
    fall back to ``docs/analysis`` + ``docs/audits`` with exactly one stderr
    notice (fail-open, never a crash).
    """
    try:
        matrix = resolve_artifact_locations(
            dict(project_config or {}),
            agent_meta_root=agent_meta_root,
            project_root=project_root,
        )
    except Exception:  # noqa: BLE001 - a read-only check must not crash
        _notice_scope_fallback()
        return _FALLBACK_PATHS, ()
    if not matrix.enabled:
        _notice_scope_fallback()
        return _FALLBACK_PATHS, ()

    paths: list[str] = []
    for name in _SCOPE_CLASSES:
        resolved = matrix.classes.get(name)
        if resolved is not None and resolved.path:
            paths.append(resolved.path)
    return tuple(paths), tuple(matrix.legacy) + tuple(matrix.unmanaged)


def _notice_scope_fallback() -> None:
    """One stderr notice per call -- deliberately not a Finding."""
    print(  # noqa: T201 - spec-mandated notice, see docstring of _resolve_scope
        "  !  report-completeness: artifact locations unavailable; "
        "falling back to docs/analysis, docs/audits",
        file=sys.stderr,
    )


def _iter_reports(
    project_root: Path,
    scope_paths: Iterable[str],
    excluded: tuple[str, ...],
) -> Iterator[tuple[Path, str]]:
    """Yield ``(path, repo-relative posix path)`` for every report in scope."""
    seen: set[Path] = set()
    for rel_dir in scope_paths:
        directory = project_root / rel_dir
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.md")):
            if not path.is_file():
                continue
            if path.name.lower() in _SKIP_NAMES:
                continue
            relpath = _relpath(path, project_root)
            if matches_any(relpath, excluded):
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            yield path, relpath


def _relpath(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


# ---------------------------------------------------------------------------
# One report
# ---------------------------------------------------------------------------
def _check_report(
    project_root: Path,
    path: Path,
    relpath: str,
    changed_files: Optional[set[str]],
    check_citations: bool,
    citation_cache: dict[Path, Optional[str]],
) -> list[Finding]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [Finding(
            _completeness_severity(relpath, changed_files),
            CHECK_COMPLETENESS,
            relpath,
            f"unreadable report: {exc}",
            "Fix the file encoding/permissions; the report cannot be checked.",
        )]

    findings = _completeness_findings(text, relpath, changed_files)
    if check_citations:
        findings.extend(
            _citation_findings(project_root, text, relpath, citation_cache)
        )
    return findings


def _completeness_severity(
    relpath: str, changed_files: Optional[set[str]],
) -> Severity:
    """The ratchet: ERROR for changed reports, WARNING for the existing stock."""
    if changed_files and (
        relpath in changed_files
        or relpath.replace("\\", "/") in changed_files
    ):
        return Severity.ERROR
    return Severity.WARNING


def _completeness_findings(
    text: str, relpath: str, changed_files: Optional[set[str]],
) -> list[Finding]:
    findings: list[Finding] = []
    severity = _completeness_severity(relpath, changed_files)

    head = "\n".join(text.splitlines()[:_STATUS_WINDOW])
    status_matches = list(REPORT_STATUS_RE.finditer(head))
    values = [match.group(1).upper() for match in status_matches]
    status = values[0] if values else None

    problems: list[str] = []
    if status is None:
        any_status = _STATUS_ANY_RE.search(head)
        if any_status is not None:
            problems.append(f"invalid status '{any_status.group(1).strip()}'")
        else:
            problems.append("missing status header")
    section = _REQUIRED_SECTION_RE.search(text)
    if section is None:
        problems.append("missing 'Nicht geprüft'/'Not verified' section")
    if problems:
        findings.append(Finding(
            severity,
            CHECK_COMPLETENESS,
            relpath,
            "; ".join(problems),
            "Add a '> Status: WIP|ABGESCHLOSSEN' header in the first 20 lines "
            "and a '## Nicht geprüft' section; see rules/1-generic/"
            "report-contract.md. Existing legacy reports stay WARNING-only "
            "(ratchet); a changed report fails as ERROR until fixed.",
        ))

    if len(set(values)) > 1:
        findings.append(Finding(
            Severity.WARNING,
            CHECK_DUPLICATE_STATUS,
            relpath,
            f"conflicting status values {sorted(set(values))}; "
            f"the first one ('{status}') wins",
            "Keep exactly one status header.",
        ))

    if status in _FINAL_STATUSES:
        pending = any(marker.search(text) for marker in PENDING_MARKERS)
        body_incomplete = (
            section is not None
            and not _has_substantive_line(_section_body(text, section))
        )
        if pending or body_incomplete:
            reasons: list[str] = []
            if pending:
                reasons.append("pending markers remain")
            if body_incomplete:
                reasons.append(
                    "'Nicht geprüft' section has no substantive content",
                )
            findings.append(Finding(
                Severity.WARNING,
                CHECK_INCOMPLETE_FINAL,
                relpath,
                f"status '{status}' but " + " and ".join(reasons),
                "Fill the remaining sections or mark the report as WIP.",
            ))
    return findings


def _section_body(text: str, match: re.Match) -> str:
    rest = text[match.end():]
    next_section = _NEXT_SECTION_RE.search(rest)
    return rest[: next_section.start()] if next_section else rest


def _has_substantive_line(body: str) -> bool:
    """True when one line is more than pending markers / punctuation."""
    for line in body.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        for marker in PENDING_MARKERS:
            candidate = marker.sub("", candidate)
        if re.search(r"[A-Za-z0-9]", candidate):
            return True
    return False


# ---------------------------------------------------------------------------
# Citation lint (opt-in, WARN-only)
# ---------------------------------------------------------------------------
def _citation_findings(
    project_root: Path, text: str, relpath: str,
    cache: dict[Path, Optional[str]],
) -> list[Finding]:
    root = project_root.resolve()
    occurrences: dict[str, list[str]] = {}
    for path, start, end in _iter_citation_tokens(text):
        check_id, detail = _check_citation(
            root, project_root, path, start, end, cache,
        )
        if check_id is not None:
            occurrences.setdefault(check_id, []).append(detail)

    suggestions = {
        CHECK_CITATION_SHORTHAND: "Write the path repo-relative from the "
                                   "project root (e.g. '.meta-config/project.yaml:10').",
        CHECK_CITATION_OUTSIDE_ROOT: "Cite a path inside the project root.",
        CHECK_CITATION_UNRESOLVED: "Fix the citation path.",
        CHECK_CITATION_RANGE: "Fix the cited line range.",
    }
    return [
        Finding(
            Severity.WARNING,
            check_id,
            relpath,
            f"{len(details)} citation(s): " + "; ".join(details),
            suggestions.get(check_id, ""),
        )
        for check_id, details in occurrences.items()
    ]


def _iter_citation_tokens(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield ``(path, start, end)`` from inline code spans outside fences."""
    for span in _inline_code_spans(text):
        for match in _CITATION_RE.finditer(span):
            start = int(match.group("start"))
            end = int(match.group("end")) if match.group("end") else start
            yield match.group("path"), start, end


def _inline_code_spans(text: str) -> Iterator[str]:
    fence: Optional[str] = None
    for line in text.splitlines():
        marker = _FENCE_RE.match(line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is not None:
            continue
        yield from _INLINE_CODE_RE.findall(line)


def _check_citation(
    root: Path, project_root: Path, path: str, start: int, end: int,
    cache: dict[Path, Optional[str]],
) -> tuple[Optional[str], str]:
    """Classify one citation token; first matching check wins (Spec IC-1278-2)."""
    location = f"{path}:{start}" if start == end else f"{path}:{start}-{end}"

    if "/" not in path and "\\" not in path:
        return CHECK_CITATION_SHORTHAND, f"{location} (shorthand, no base directory)"

    candidate = (project_root / path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return CHECK_CITATION_OUTSIDE_ROOT, f"{location} (outside project root)"

    if not candidate.is_file():
        return CHECK_CITATION_UNRESOLVED, f"{location} (file not found)"
    content = _cached_read(candidate, cache)
    if content is None:
        return CHECK_CITATION_UNRESOLVED, f"{location} (file unreadable)"

    line_count = len(content.splitlines())
    if start < 1 or start > end or end > line_count:
        return CHECK_CITATION_RANGE, f"{location} (outside 1..{line_count})"
    return None, ""


def _cached_read(path: Path, cache: dict[Path, Optional[str]]) -> Optional[str]:
    """Content of one citation target, read at most once per run (#1593).

    ``None`` is cached too: an unreadable target stays reported as unreadable
    instead of being re-read for every citation token pointing at it.
    """
    if path not in cache:
        try:
            cache[path] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            cache[path] = None
    return cache[path]


__all__ = [
    "CHECK_CITATION_OUTSIDE_ROOT",
    "CHECK_CITATION_RANGE",
    "CHECK_CITATION_SHORTHAND",
    "CHECK_CITATION_UNRESOLVED",
    "CHECK_COMPLETENESS",
    "CHECK_DUPLICATE_STATUS",
    "CHECK_INCOMPLETE_FINAL",
    "PENDING_MARKERS",
    "REPORT_STATUS_RE",
    "check_report_completeness",
]
