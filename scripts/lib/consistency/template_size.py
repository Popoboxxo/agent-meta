"""Template size check for role templates (IC-5 / G5, issue #885).

Soft caps from ``agents/1-generic/template-auditor.md:78`` (§3.9 Kompaktheit:
">300 Zeilen oder >20 KB → Progressive-Disclosure-Kandidat"): a role template
above either threshold is a compaction candidate, not a conformity break, so
every finding is a WARNING. ``consistency-check.py --strict`` turns warnings
into a failing exit code when a project opts into that.

The scan set is the role discovery contract
:func:`lib.discovery.iter_role_templates` with ``include_reserved=True`` —
the same discovery truth as ``provider_literals.py``; never an own glob
(#1573 / #820 lesson). An unreadable template is reported as its own WARNING
instead of being skipped silently.
"""
from __future__ import annotations

from pathlib import Path

from .report import Finding, Severity
from ..discovery import iter_role_templates

#: Soft line cap documented in agents/1-generic/template-auditor.md:78.
MAX_TEMPLATE_LINES = 300
#: Soft byte cap (20 KB) documented in agents/1-generic/template-auditor.md:78.
MAX_TEMPLATE_BYTES = 20 * 1024

CHECK_ID_LINES = "templates.size-lines"
CHECK_ID_BYTES = "templates.size-bytes"
CHECK_ID_UNREADABLE = "templates.size-unreadable"


def check_template_size(agent_meta_root: Path) -> list[Finding]:
    """Warn about role templates above the documented soft caps.

    Args:
        agent_meta_root: agent-meta repository root (contains ``agents/``).

    Returns:
        One WARNING per exceeded soft cap (``templates.size-lines`` /
        ``templates.size-bytes``) and one WARNING per unreadable template
        (``templates.size-unreadable``). An empty template is clean.
    """
    root = Path(agent_meta_root)
    findings: list[Finding] = []
    for template in iter_role_templates(root, include_reserved=True):
        rel = template.rel_source
        try:
            size = template.path.stat().st_size
            content = template.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            findings.append(Finding(
                Severity.WARNING, CHECK_ID_UNREADABLE, rel,
                f"{rel}: cannot read template: {exc}",
                "Fix the file permissions/encoding so the size check can run"))
            continue
        lines = content.splitlines()
        if len(lines) > MAX_TEMPLATE_LINES:
            findings.append(Finding(
                Severity.WARNING, CHECK_ID_LINES, rel,
                f"{rel}: {len(lines)} lines (soft cap {MAX_TEMPLATE_LINES})"
                " — Progressive-Disclosure-Kandidat",
                "Split the template or move detail into a referenced resource"))
        if size > MAX_TEMPLATE_BYTES:
            findings.append(Finding(
                Severity.WARNING, CHECK_ID_BYTES, rel,
                f"{rel}: {size} bytes (soft cap {MAX_TEMPLATE_BYTES})",
                "Trim the template below the soft byte cap"))
    return findings
