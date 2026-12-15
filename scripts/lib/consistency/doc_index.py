"""Doc-index freshness: every page under ``docs/`` must be reachable from an index.

The convention lives in ``rules/1-generic/doc-index-freshness.md``; this module
is its mechanical implementation (Issue #1314). One policy per top-level
``docs/<dir>``, one root-file policy, one reusable check:

* ``indexed``          -- every page must be linked from an index.
* ``aggregate:<why>``  -- the directory is listed once with a correct page count.
* ``exempt:<why>``     -- the directory is generated/historical; no index needed.

Index resolution per directory: ``<dir>/index.md`` wins locally, otherwise the
central index (``index_path``, e.g. ``docs/INDEX.md``). For ``aggregate`` only
the central index counts. Link detection is Markdown-link based and normalised
against the index file's directory -- never a substring match on page names
(AC-1314.10).

The check is read-only and never raises: an unreadable index becomes one
``doc-index.unreadable-index`` finding, a missing ``docs/`` yields no findings.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Mapping, Sequence

from ..io import load_yaml_file
from .artifact_locations import _matches_any
from .report import Finding, Severity

# ---------------------------------------------------------------------------
# Public check IDs (Spec IC-1314-1)
# ---------------------------------------------------------------------------
CHECK_MISSING_ENTRY = "doc-index.missing-entry"
CHECK_UNLISTED_DIR = "doc-index.unlisted-dir"
CHECK_MISSING_INDEX = "doc-index.missing-index"
CHECK_DANGLING_ENTRY = "doc-index.dangling-entry"
CHECK_STALE_COUNT = "doc-index.stale-count"
CHECK_UNREADABLE_INDEX = "doc-index.unreadable-index"
CHECK_SKIPPED = "doc-index.skipped"

# ---------------------------------------------------------------------------
# Policy (single source; the rule table mirrors it -- tests/test_doc_index_policy_doc.py)
# ---------------------------------------------------------------------------
#: Per top-level ``docs/<dir>`` policy. ``indexed`` = every page linked;
#: ``aggregate:<reason>`` = one row with link + count; ``exempt:<reason>`` = no
#: index requirement. A directory with markdown pages and no entry is an error.
INDEX_POLICY: dict[str, str] = {
    "adr": "indexed",
    "analysis": "indexed",
    "api": "indexed",
    "architecture": "aggregate:overview docs",
    "audits": "exempt:generated audit snapshots",
    "concepts": "indexed",
    "conclusions": "aggregate:one-shot reports",
    "guides": "indexed",
    "howto": "aggregate:task recipes",
    "issues": "aggregate:issue notes",
    "plans": "indexed",
    "providers": "aggregate:provider notes",
    "reports": "exempt:generated reports",
    "reviews": "indexed",
    "runbooks": "aggregate:runbooks",
    "se-cascade": "aggregate:SE artifacts",
    "specs": "indexed",
    "spikes": "aggregate:spike results",
    "superpowers": "aggregate:bulk imported",
    "testing": "aggregate:test docs",
    "traceability": "exempt:generated matrices",
    "ui": "aggregate:UI assets",
}

#: Policy for the pages directly under ``docs/`` (``docs/*.md``).
ROOT_FILES_POLICY = "indexed"

#: Default central index when the project config names none (schema default).
DEFAULT_INDEX = "docs/INDEX.md"

_INDEX_NAMES = ("index.md", "INDEX.md")
_KINDS = ("indexed", "aggregate", "exempt")
_LINK_RE = re.compile(r"\]\(([^)\n]+)\)")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_HEADING_RE = re.compile(r"^##\s+(.+)$", re.MULTILINE)


# ---------------------------------------------------------------------------
# Config self-skip (existing surface: spec-plan-workflow.index.*, okf.auto-index)
# ---------------------------------------------------------------------------
def resolve_index_target(
    project_root: Path,
    *,
    explicit_index: Path | None = None,
) -> tuple[Path | None, str | None]:
    """Resolve the index file to check, or a skip reason.

    ``explicit_index`` always wins (explicit user intent overrides every
    config). Otherwise ``.meta-config/project.yaml`` decides:

    * ``spec-plan-workflow.index.mode: off`` -> skip (``index mode off``)
    * ``mode: knowledge-engine`` and ``knowledge-engine.okf.auto-index``
      truthy -> skip (``knowledge engine owns indexing``)
    * anything else (``file-index``, ``knowledge-engine`` with
      ``auto-index: false``, unset mode, missing/unreadable config)
      -> check ``spec-plan-workflow.index.fallback-index`` (default
      ``docs/INDEX.md``).

    A missing or unreadable config fails open to checking, never to skipping.
    """
    root = Path(project_root)
    if explicit_index is not None:
        index = Path(explicit_index)
        return (index if index.is_absolute() else root / index), None

    config = load_yaml_file(
        root / ".meta-config" / "project.yaml",
        on_error="default",
        default={},
    ) or {}
    index_cfg = _mapping_section(config, "spec-plan-workflow", "index")
    okf_cfg = _mapping_section(config, "knowledge-engine", "okf")
    mode = index_cfg.get("mode")
    # YAML 1.1 parses an unquoted `off` as boolean False; treat it as the
    # documented string value instead of silently falling through to checking.
    if mode is False:
        mode = "off"
    fallback = index_cfg.get("fallback-index") or DEFAULT_INDEX
    auto_index = okf_cfg.get("auto-index", True)

    if mode == "off":
        return None, "index mode off"
    if mode == "knowledge-engine" and auto_index:
        return None, "knowledge engine owns indexing"
    return root / fallback, None


def check_doc_index_for_project(
    project_root: Path,
    *,
    index_path: Path | None = None,
    policy: Mapping[str, str] | None = None,
    legacy_patterns: Sequence[str] = (),
    report_only: bool = False,
) -> list[Finding]:
    """Config-aware wrapper: resolve the index, check, optionally downgrade.

    ``report_only`` turns every ERROR into a WARNING marked ``[report-only]``
    -- the first-introduction mode used by ``scripts/consistency-check.py``
    (Spec IC-1314-5) so the build does not go red before the backfill. A
    skipped index yields one INFO finding with the skip reason.
    """
    index, skip_reason = resolve_index_target(project_root, explicit_index=index_path)
    if skip_reason is not None:
        return [Finding(
            severity=Severity.INFO,
            check=CHECK_SKIPPED,
            file=_rel(Path(project_root) / DEFAULT_INDEX, Path(project_root)),
            message=f"doc-index: skipped ({skip_reason})",
        )]
    findings = check_doc_index(
        project_root,
        index_path=index,
        policy=policy,
        legacy_patterns=legacy_patterns,
    )
    return [_as_report_only(f) for f in findings] if report_only else findings


def _as_report_only(finding: Finding) -> Finding:
    if finding.severity is not Severity.ERROR:
        return finding
    return Finding(
        severity=Severity.WARNING,
        check=finding.check,
        file=finding.file,
        message=f"[report-only] {finding.message}",
        suggestion=finding.suggestion,
    )


# ---------------------------------------------------------------------------
# Core check
# ---------------------------------------------------------------------------
def _mapping_section(config: object, *keys: str) -> Mapping:
    """Walk nested config mappings; any non-mapping level counts as absent.

    A malformed ``spec-plan-workflow: <scalar>`` (or ``index: <list>``) must
    read like a missing section -- the check fails open to its defaults,
    never to an AttributeError.
    """
    current: object = config
    for key in keys:
        if not isinstance(current, Mapping):
            return {}
        current = current.get(key)
    return current if isinstance(current, Mapping) else {}


def check_doc_index(
    project_root: Path,
    *,
    index_path: Path | None = None,
    policy: Mapping[str, str] | None = None,
    legacy_patterns: Sequence[str] = (),
) -> list[Finding]:
    """Return every ``doc-index.*`` finding for *project_root*.

    Read-only, never raises. ``index_path`` is the central index (relative
    paths resolve against *project_root*); ``policy=None`` uses
    :data:`INDEX_POLICY`. Paths matching ``legacy_patterns`` are skipped with
    the same matching as ``artifact_locations._matches_any``.
    """
    root = Path(project_root)
    docs = root / "docs"
    if not docs.is_dir():
        return []

    policy_map: Mapping[str, str] = INDEX_POLICY if policy is None else policy
    patterns = tuple(legacy_patterns or ())
    central = _resolve_index_path(index_path, root)

    findings: list[Finding] = []
    reader = _IndexReader(root, findings)

    # Dangling links in the central index are a property of the index itself,
    # independent of which directories exist (AC-1314.5).
    if central is not None and central.exists():
        central_text = reader.read(central)
        if central_text is not None:
            reader.check_dangling(central_text, central)

    try:
        doc_dirs = sorted((p for p in docs.iterdir() if p.is_dir()), key=lambda p: p.name)
    except OSError as exc:
        # The module contract is "never raises": an unlistable docs/ becomes
        # one INFO finding instead of aborting the whole consistency run.
        findings.append(Finding(
            severity=Severity.INFO,
            check=CHECK_SKIPPED,
            file=_rel(docs, root),
            message=f"doc-index: skipped (cannot list docs/: {exc})",
        ))
        return findings

    for entry in doc_dirs:
        findings.extend(
            _check_directory(entry, root, central, policy_map, patterns, reader)
        )

    findings.extend(_check_root_files(docs, root, central, patterns, reader))
    return findings


def _check_directory(
    directory: Path,
    root: Path,
    central: Path | None,
    policy_map: Mapping[str, str],
    patterns: Sequence[str],
    reader: "_IndexReader",
) -> list[Finding]:
    findings: list[Finding] = []
    pages = _policy_pages(directory, root, patterns)
    if not pages:
        # Empty directory (or only .gitkeep / only skipped paths): nothing to index.
        return findings

    name = directory.name
    rel_dir = _rel(directory, root)
    raw_policy = policy_map.get(name)
    if raw_policy is None:
        findings.append(Finding(
            severity=Severity.ERROR,
            check=CHECK_UNLISTED_DIR,
            file=rel_dir,
            message=(
                f"docs directory '{rel_dir}' has {len(pages)} markdown page(s) "
                "but no index policy entry"
            ),
            suggestion=(
                f"Add '{name}: indexed' (or 'aggregate:<reason>' / "
                "'exempt:<reason>') to INDEX_POLICY and to the policy table in "
                "rules/1-generic/doc-index-freshness.md"
            ),
        ))
        return findings

    kind, _, _reason = raw_policy.partition(":")
    if kind not in _KINDS:
        findings.append(Finding(
            severity=Severity.ERROR,
            check=CHECK_UNLISTED_DIR,
            file=rel_dir,
            message=(
                f"docs directory '{rel_dir}' has an invalid index policy "
                f"{raw_policy!r} (expected indexed | aggregate:<reason> | exempt:<reason>)"
            ),
            suggestion="Fix the policy entry in INDEX_POLICY and the rule table.",
        ))
        return findings

    if kind == "exempt":
        return findings

    if kind == "aggregate":
        return _check_aggregate(directory, pages, root, central, reader)

    # indexed: per-directory index wins locally, else the central index.
    index = _local_index(directory) or central
    if index is None:
        findings.append(_missing_index(rel_dir, directory))
        return findings
    if not index.exists():
        findings.append(_missing_index(rel_dir, directory, index, root))
        return findings
    text = reader.read(index)
    if text is None:
        return findings
    reader.check_dangling(text, index)
    linked = _linked_targets(text, index, root)
    rel_index = _rel(index, root)
    for page in pages:
        if _norm(page) not in linked:
            rel_page = _rel(page, root)
            findings.append(Finding(
                severity=Severity.ERROR,
                check=CHECK_MISSING_ENTRY,
                file=rel_page,
                message=f"'{rel_page}' is not linked from '{rel_index}'",
                suggestion=f"Add a link to '{rel_page}' in {rel_index}.",
            ))
    return findings


def _check_aggregate(
    directory: Path,
    pages: Sequence[Path],
    root: Path,
    central: Path | None,
    reader: "_IndexReader",
) -> list[Finding]:
    rel_dir = _rel(directory, root)
    if central is None:
        return [_missing_index(rel_dir, directory)]
    if not central.exists():
        return [_missing_index(rel_dir, directory, central, root)]
    text = reader.read(central)
    if text is None:
        return []
    rel_index = _rel(central, root)
    count = len(pages)
    found = _aggregate_count(text, directory.name, central, root)
    if found is _NO_ROW:
        return [Finding(
            severity=Severity.ERROR,
            check=CHECK_MISSING_ENTRY,
            file=rel_dir,
            message=(
                f"aggregate directory '{rel_dir}' is not listed with a link "
                f"and page count in '{rel_index}'"
            ),
            suggestion=(
                f"Add '## {directory.name} ({count})' or a table row "
                f"'| [{directory.name}/]({directory.name}/) | {count} | ... |' "
                f"to {rel_index}."
            ),
        )]
    if found != count:
        shown = "no count" if found is None else f"count {found}"
        return [Finding(
            severity=Severity.WARNING,
            check=CHECK_STALE_COUNT,
            file=rel_index,
            message=(
                f"aggregate entry for '{rel_dir}' has {shown}, "
                f"but {count} markdown page(s) exist"
            ),
            suggestion=f"Update the count for '{directory.name}' in {rel_index} to {count}.",
        )]
    return []


def _check_root_files(
    docs: Path,
    root: Path,
    central: Path | None,
    patterns: Sequence[str],
    reader: "_IndexReader",
) -> list[Finding]:
    findings: list[Finding] = []
    pages = [
        p for p in sorted(docs.glob("*.md"))
        if p.name.lower() != "index.md" and not _matches_any(_rel(p, root), patterns)
    ]
    if not pages or ROOT_FILES_POLICY == "exempt":
        return findings
    if central is None or not central.exists():
        findings.append(_missing_index("docs", docs, central, root))
        return findings
    text = reader.read(central)
    if text is None:
        return findings
    reader.check_dangling(text, central)
    root_section = _root_section(text)
    linked = _linked_targets(root_section, central, root)
    rel_index = _rel(central, root)
    for page in pages:
        if _norm(page) not in linked:
            rel_page = _rel(page, root)
            findings.append(Finding(
                severity=Severity.ERROR,
                check=CHECK_MISSING_ENTRY,
                file=rel_page,
                message=f"root page '{rel_page}' is not linked from the root section of '{rel_index}'",
                suggestion=f"Add a link to '{rel_page}' in the root section of {rel_index}.",
            ))
    return findings


# ---------------------------------------------------------------------------
# Index parsing
# ---------------------------------------------------------------------------
class _IndexReader:
    """Cached index text plus the one-per-file unreadable/dangling findings."""

    def __init__(self, root: Path, findings: list[Finding]) -> None:
        self._root = root
        self._findings = findings
        self._text: dict[Path, str | None] = {}
        self._dangling_seen: set[Path] = set()
        self._unreadable_seen: set[Path] = set()

    def read(self, path: Path) -> str | None:
        path = Path(path)
        if path in self._text:
            return self._text[path]
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            self._text[path] = None
            if path not in self._unreadable_seen:
                self._unreadable_seen.add(path)
                self._findings.append(Finding(
                    severity=Severity.ERROR,
                    check=CHECK_UNREADABLE_INDEX,
                    file=_rel(path, self._root),
                    message=f"cannot read index '{_rel(path, self._root)}': {exc}",
                    suggestion="Fix the file permissions/content or point --index at a readable file.",
                ))
            return None
        self._text[path] = text
        return text

    def check_dangling(self, text: str, index: Path) -> None:
        index = Path(index)
        if index in self._dangling_seen:
            return
        self._dangling_seen.add(index)
        rel_index = _rel(index, self._root)
        seen: set[str] = set()
        for target in _normalized_targets(text, index, self._root):
            if target in seen:
                continue
            seen.add(target)
            if target.endswith("/") or Path(target).suffix.lower() != ".md":
                continue
            if Path(target).exists():
                continue
            rel_target = _rel(Path(target), self._root)
            self._findings.append(Finding(
                severity=Severity.WARNING,
                check=CHECK_DANGLING_ENTRY,
                file=rel_index,
                message=f"index link points to '{rel_target}' which does not exist",
                suggestion=f"Remove or repair the link to '{rel_target}' in {rel_index}.",
            ))


def _parse_links(text: str) -> list[str]:
    """Raw ``[text](target)`` targets; titles and angle brackets stripped."""
    targets = []
    for raw in _LINK_RE.findall(text):
        target = raw.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        # Drop an optional Markdown title: [x](a.md "title") / [x](a.md 'title')
        target = re.split(r"\s+[\"']", target, maxsplit=1)[0].strip()
        targets.append(target)
    return targets


def _normalize_target(target: str, index: Path, root: Path) -> str | None:
    """Normalise one link target to an absolute posix path, or None to ignore.

    Fragment (``#...``) removed, ``%20`` deliberately NOT decoded (Spec
    IC-1314-1). Leading ``/`` is project-root relative (the ``/docs/x.md``
    index style), never filesystem-root. URLs/mailto/anchors are ignored.
    """
    target = target.strip()
    if not target or target.startswith("#") or target.startswith("//"):
        return None
    if _SCHEME_RE.match(target):
        return None
    target = target.split("#", 1)[0]
    if not target:
        return None
    if target.startswith("/"):
        base = Path(root).as_posix()
        target = target.lstrip("/")
    else:
        base = Path(index).parent.as_posix()
    return posixpath.normpath(posixpath.join(base, target))


def _normalized_targets(text: str, index: Path, root: Path) -> list[str]:
    out = []
    for raw in _parse_links(text):
        normalized = _normalize_target(raw, index, root)
        if normalized is not None:
            out.append(normalized)
    return out


def _linked_targets(text: str, index: Path, root: Path) -> set[str]:
    return set(_normalized_targets(text, index, root))


def _root_section(text: str) -> str:
    """The index's root-file area: preamble plus every heading containing 'root'."""
    matches = list(_HEADING_RE.finditer(text))
    if not matches:
        return text
    parts = [text[: matches[0].start()]]
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        if "root" in match.group(1).lower():
            parts.append(text[match.start():end])
    return "\n".join(parts)


_NO_ROW = object()


def _aggregate_count(text: str, name: str, index: Path, root: Path):
    """Count from the aggregate row for *name*: int, None (row without count) or _NO_ROW."""
    heading = re.compile(rf"^##\s+{re.escape(name)}\s*\((\d+)\)", re.MULTILINE)
    match = heading.search(text)
    if match:
        return int(match.group(1))

    dir_target = posixpath.normpath(
        posixpath.join(Path(index).parent.as_posix(), name)
    )
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        cells = [cell for cell in cells if cell]
        if len(cells) < 2:
            continue
        cell_targets = [
            _normalize_target(raw, index, root)
            for raw in _parse_links(cells[0])
        ]
        if dir_target not in cell_targets:
            continue
        number = re.search(r"\d+", cells[1])
        return int(number.group(0)) if number else None
    return _NO_ROW


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _resolve_index_path(index_path: Path | None, root: Path) -> Path | None:
    if index_path is None:
        return None
    path = Path(index_path)
    return path if path.is_absolute() else Path(root) / path


def _local_index(directory: Path) -> Path | None:
    for name in _INDEX_NAMES:
        candidate = directory / name
        if candidate.is_file():
            return candidate
    return None


def _policy_pages(directory: Path, root: Path, patterns: Sequence[str]) -> list[Path]:
    """Recursive ``*.md`` pages, index files and skipped paths excluded."""
    pages = []
    for page in sorted(directory.rglob("*.md")):
        if page.name.lower() == "index.md":
            continue
        if _matches_any(_rel(page, root), patterns):
            continue
        pages.append(page)
    return pages


def _missing_index(
    rel_dir: str,
    directory: Path,
    index: Path | None = None,
    root: Path | None = None,
) -> Finding:
    if index is not None and root is not None:
        rel_index = _rel(index, root)
        message = (
            f"no per-directory index in '{rel_dir}' and the central index "
            f"'{rel_index}' does not exist"
        )
    else:
        message = (
            f"no index found for '{rel_dir}' (neither {rel_dir}/index.md "
            f"nor a central index)"
        )
    return Finding(
        severity=Severity.ERROR,
        check=CHECK_MISSING_INDEX,
        file=rel_dir,
        message=message,
        suggestion=f"Add {rel_dir}/index.md or link the pages from the central index.",
    )


def _norm(path: Path) -> str:
    return posixpath.normpath(Path(path).as_posix())


def _rel(path: Path, root: Path) -> str:
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return Path(path).as_posix()


__all__ = [
    "CHECK_DANGLING_ENTRY",
    "CHECK_MISSING_ENTRY",
    "CHECK_MISSING_INDEX",
    "CHECK_SKIPPED",
    "CHECK_STALE_COUNT",
    "CHECK_UNLISTED_DIR",
    "CHECK_UNREADABLE_INDEX",
    "DEFAULT_INDEX",
    "INDEX_POLICY",
    "ROOT_FILES_POLICY",
    "check_doc_index",
    "check_doc_index_for_project",
    "resolve_index_target",
]
