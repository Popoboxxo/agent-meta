"""Template audit evidence checks (IC-6 / G6, issue #885).

The template audit is only provable if its run leaves a machine-readable
evidence block in ``docs/audits/template-<date>-<slug>.md``::

    <!-- template-audit: corpus=sha256:<64 hex> templates=<n> roles=<n>
         date=<YYYY-MM-DD> auditor=template-auditor -->

Three WARNING checks (never ERROR, N8 — an inventory change must not block
sync but must stay visible)::

    templates.audit-evidence-missing     no template-*.md with a valid block
    templates.audit-evidence-stale       youngest valid block != corpus_digest()
    templates.audit-evidence-unreadable  block present but unparseable

Several evidence files are allowed: the youngest valid block (max ``date``)
decides; older history is not reported.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .report import Finding, Severity
from ..discovery import corpus_digest

CHECK_ID_MISSING = "templates.audit-evidence-missing"
CHECK_ID_STALE = "templates.audit-evidence-stale"
CHECK_ID_UNREADABLE = "templates.audit-evidence-unreadable"

_AUDITS_RELPATH = Path("docs") / "audits"
_EVIDENCE_GLOB = "template-*.md"

_BLOCK_RE = re.compile(r"<!--\s*template-audit\b(.*?)-->", re.DOTALL)
_FIELD_RE = re.compile(r"([a-z]+)=([^\s]+)")
_CORPUS_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class AuditEvidence:
    """One parsed ``template-audit`` evidence block."""

    rel_path: str
    corpus: str
    templates: int
    roles: int
    date: str


def _parse_fields(body: str) -> dict[str, str] | None:
    stripped = body.strip()
    if stripped.startswith(":"):
        stripped = stripped[1:]
    fields: dict[str, str] = {}
    for match in _FIELD_RE.finditer(stripped):
        fields[match.group(1)] = match.group(2)
    return fields or None


def _to_evidence(rel_path: str, fields: dict[str, str]) -> AuditEvidence | None:
    corpus = fields.get("corpus", "")
    date = fields.get("date", "")
    if not _CORPUS_RE.match(corpus) or not _DATE_RE.match(date):
        return None
    try:
        templates = int(fields["templates"])
        roles = int(fields["roles"])
    except (KeyError, ValueError):
        return None
    if templates < 0 or roles < 0:
        return None
    return AuditEvidence(rel_path, corpus, templates, roles, date)


def _collect(
    root: Path,
) -> tuple[list[AuditEvidence], list[str], bool]:
    """Scan ``docs/audits/template-*.md`` for evidence blocks.

    Returns:
        ``(valid_records, unreadable_paths, saw_any_block)``.
    """
    audits_dir = root / _AUDITS_RELPATH
    if not audits_dir.is_dir():
        return [], [], False
    valid: list[AuditEvidence] = []
    unreadable: list[str] = []
    saw_any_block = False
    for path in sorted(audits_dir.glob(_EVIDENCE_GLOB)):
        if not path.is_file():
            continue
        rel_path = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            unreadable.append(rel_path)
            continue
        blocks = list(_BLOCK_RE.finditer(text))
        if not blocks:
            continue
        saw_any_block = True
        file_unreadable = False
        for block in blocks:
            fields = _parse_fields(block.group(1))
            evidence = _to_evidence(rel_path, fields) if fields else None
            if evidence is None:
                file_unreadable = True
                continue
            valid.append(evidence)
        if file_unreadable and rel_path not in unreadable:
            unreadable.append(rel_path)
    return valid, unreadable, saw_any_block


def check_template_audit_evidence(agent_meta_root: Path) -> list[Finding]:
    """Check that the youngest template audit evidence matches the inventory.

    Args:
        agent_meta_root: agent-meta repository root (contains ``agents/`` and
            ``docs/audits``).

    Returns:
        WARNING findings for missing, stale or unreadable evidence; an empty
        list when the youngest valid block matches :func:`corpus_digest`.
    """
    root = Path(agent_meta_root)
    findings: list[Finding] = []
    valid, unreadable, saw_any_block = _collect(root)
    for rel_path in unreadable:
        findings.append(Finding(
            Severity.WARNING, CHECK_ID_UNREADABLE, rel_path,
            f"{rel_path}: template-audit block is not parseable "
            "(requires corpus=sha256:<64 hex>, templates, roles, date)",
            "Restore the machine-readable template-audit block (IC-6)",
        ))
    if not valid:
        if saw_any_block or unreadable:
            return findings
        findings.append(Finding(
            Severity.WARNING, CHECK_ID_MISSING,
            (_AUDITS_RELPATH / _EVIDENCE_GLOB).as_posix(),
            "no template audit evidence with a valid template-audit block found",
            "Run template-auditor and persist docs/audits/template-<date>-<topic>.md",
        ))
        return findings

    youngest = max(valid, key=lambda evidence: (evidence.date, evidence.rel_path))
    digest, _, _ = corpus_digest(root)
    if youngest.corpus != digest:
        findings.append(Finding(
            Severity.WARNING, CHECK_ID_STALE, youngest.rel_path,
            f"{youngest.rel_path}: template audit evidence is stale "
            f"(corpus {youngest.corpus} != {digest})",
            "Re-run template-auditor and update the template-audit block",
        ))
    return findings
