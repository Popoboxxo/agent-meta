"""Line-based remediation for :mod:`config_audit` findings.

Split out of ``config_audit.py`` (which crossed the 600-line module limit,
see ``.claude/skills/conventions`` / CLAUDE.md) -- detection (``audit_config``)
and remediation (``apply_audit``) are separate concerns and the only coupling
between them is the :class:`~config_audit_types.AuditReport` data shape,
imported from the ``config_audit_types`` leaf module (Issue #478) so the pair
never references each other.

Design constraint: :func:`apply_audit` edits ``project.yaml`` line-by-line
instead of re-dumping via ``yaml.dump`` so hand-written comments survive
untouched. Idempotent: lines already carrying the ``# AUTO-DISABLED`` marker
are skipped on re-runs.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from .config_audit_types import AuditReport
from .io import write_atomic

# Marker written into disabled role lines — also used to detect already-disabled
# lines for idempotency.
_AUTO_DISABLED_MARKER = "# AUTO-DISABLED"

# Matches a YAML list item inside the ``roles:`` block, e.g. ``  - developer``.
# Captures leading indentation (group "indent") and the role name (group "role").
_ROLE_LINE_RE = re.compile(r"^(?P<indent>\s*)-\s+(?P<role>[A-Za-z0-9_-]+)\s*$")

# Top-level ``roles:`` section header (indent 0, optional inline comment).
# Only lines inside this section may be disabled -- a deprecated role name in
# any other list (``platforms:``, nested blocks, ...) must stay untouched.
_ROLES_SECTION_RE = re.compile(r"^roles:[ \t]*(?:#[^\r\n]*)?$")


def apply_audit(report: AuditReport, project_config_path: Path) -> int:
    """Comment out deprecated role lines in project.yaml (line-based, idempotent).

    Only roles flagged under the ``deprecated_roles`` category are disabled.
    Each matching ``  - <role>`` line is rewritten as::

        # - <role>  # AUTO-DISABLED YYYY-MM-DD: deprecated

    The file is read and written line-by-line so YAML comments are preserved.
    Lines already carrying the ``# AUTO-DISABLED`` marker are skipped, making
    repeated invocations a no-op.

    Args:
        report: The :class:`config_audit.AuditReport` whose deprecated roles
            should be disabled.
        project_config_path: Path to ``.meta-config/project.yaml``.

    Returns:
        The number of lines that were changed.
    """
    deprecated = set(report.deprecated_roles)
    if not deprecated:
        return 0
    if not project_config_path.exists():
        return 0

    text = project_config_path.read_text(encoding="utf-8")
    # Preserve the original line endings split; keepends=True retains "\n".
    lines = text.splitlines(keepends=True)
    today = date.today().isoformat()  # noqa: DTZ011
    changed = 0

    in_roles_section = False

    for index, line in enumerate(lines):
        # Separate the line body from its trailing newline to rebuild cleanly.
        stripped_newline = ""
        body = line
        if body.endswith("\r\n"):
            stripped_newline = "\r\n"
            body = body[:-2]
        elif body.endswith("\n"):
            stripped_newline = "\n"
            body = body[:-1]

        # Section tracking: start at the top-level ``roles:`` key and stop at
        # the next top-level key. Blank lines, comments and zero-indent list
        # items remain part of the section.
        if _ROLES_SECTION_RE.match(body):
            in_roles_section = True
            continue
        if in_roles_section:
            stripped = body.strip()
            if (
                stripped
                and not stripped.startswith("#")
                and not body[:1].isspace()
                and not stripped.startswith("-")
            ):
                in_roles_section = False
        if not in_roles_section:
            continue
        # Idempotency: never touch lines we already disabled.
        if _AUTO_DISABLED_MARKER in line:
            continue

        match = _ROLE_LINE_RE.match(body)
        if not match:
            continue
        if match.group("role") not in deprecated:
            continue

        indent = match.group("indent")
        role = match.group("role")
        lines[index] = (
            f"{indent}# - {role}  "
            f"{_AUTO_DISABLED_MARKER} {today}: deprecated{stripped_newline}"
        )
        changed += 1

    if changed:
        # project.yaml may hold the admin token: keep it owner-only.
        write_atomic(project_config_path, "".join(lines), private=True)

    return changed
