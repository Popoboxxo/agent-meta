"""Provider-literal check for generic templates (IC-30 / IC-32).

Generic templates (every role template below ``agents/1-generic`` — flat and one
domain level ``<domain>/<role>.md``, delivered by
:func:`lib.discovery.iter_role_templates` so no folder is skipped silently
(#1573, #820 IC-8); ``rules/1-generic`` joins the scope with Q30) must stay
provider-agnostic. Reserved ``_``-prefixed resources stay in scope because they
are templates too; a folder deeper than one domain level is reported by
``discovery.unknown-domain-folder`` instead of being skipped silently. The
literal set is derived from ``config/ai-providers.yaml`` (provider keys,
``provider_root_dirs``, ``context_file``); nothing is hardcoded. Matching is
case-sensitive with word boundaries (a literal inside a longer word is not a
hit).

Severity: ERROR since IC-15 Nr. 23 / AC-73 — a provider literal outside the
tolerated scope fails the check (Phase 0 shipped it as WARNING to measure the
baseline first). Tolerated: files matching ``provider_literal_allow``
(config/active-set-references.yaml) and example blocks. An example block starts
at a line beginning with ``> **Example (provider-specific):**`` (the marker is
recognized only at column 0, without leading spaces) and ends at the first line
that does not start with ``>`` (after optional leading whitespace) - a blank
line therefore ends the block.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .report import Finding, Severity
from ..discovery import iter_role_templates
from ..io import load_yaml_file

CHECK_ID = "templates.provider-literal"
ALLOW_DEAD_CHECK_ID = "templates.provider-literal-allow-dead"
EXAMPLE_MARKER = "> **Example (provider-specific):**"
_ALLOWLIST_FILE = "config/active-set-references.yaml"


def _literals(root: Path) -> list:
    data = load_yaml_file(root / "config" / "ai-providers.yaml") or {}
    providers = data.get("providers") or {}
    found = set()
    for name, cfg in providers.items():
        found.add(str(name))
        cfg = cfg or {}
        if not isinstance(cfg, dict):
            continue
        root_dirs = cfg.get("provider_root_dirs") or []
        if isinstance(root_dirs, str):
            root_dirs = [root_dirs]  # a scalar must not be iterated per character
        for d in root_dirs:
            found.add(str(d))
        ctx = cfg.get("context_file")
        if isinstance(ctx, str) and ctx:
            found.add(ctx)
    found.discard("")
    return sorted(found, key=len, reverse=True)


def _compile(literal: str) -> re.Pattern:
    # Boundaries only on word-character edges, so a short name does not match
    # inside a longer word while directory literals (".x/") match as prefixes.
    head = r"(?<![\w.])" if literal[0].isalnum() else r"(?<!\w)"
    tail = r"(?!\w)" if literal[-1].isalnum() else ""
    return re.compile(head + re.escape(literal) + tail)


def _allowed(rel: str, patterns: list) -> bool:
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def check_provider_literal(agent_meta_root: Path) -> list:
    root = Path(agent_meta_root)
    refs = load_yaml_file(root / "config" / "active-set-references.yaml") or {}
    allow = [str(p) for p in (refs.get("provider_literal_allow") or [])]
    literals = _literals(root)
    if not literals:
        return []
    compiled = [(lit, _compile(lit)) for lit in literals]
    findings = []
    # The scan set is the role discovery contract (flat + one domain level),
    # never an own glob: a nested template must not disappear (#1573).
    for template in iter_role_templates(root, include_reserved=True):
        rel = template.rel_source
        if _allowed(rel, allow):
            continue
        in_example = False
        try:
            content = template.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            # Read-only scan: an unreadable template is skipped, never fatal.
            continue
        for lineno, line in enumerate(content.splitlines(), 1):
            if line.startswith(EXAMPLE_MARKER):
                in_example = True
            elif not line.lstrip().startswith(">"):
                in_example = False
            if in_example:
                continue
            hits = [lit for lit, rx in compiled if rx.search(line)]
            if hits:
                findings.append(Finding(
                    Severity.ERROR, CHECK_ID, rel,
                    f"line {lineno}: provider literal(s) {', '.join(hits)}"
                    " in generic template",
                    "Use a placeholder or move into a "
                    f"'{EXAMPLE_MARKER}' block"))
    return findings


def check_provider_literal_allow_dead(agent_meta_root: Path) -> list:
    """WARNING for ``provider_literal_allow`` entries that match no template.

    An allowlist entry that matches none of the role templates from the
    discovery contract is an invisible exception: it suppresses nothing and
    only hides drift (F-06).
    """
    root = Path(agent_meta_root)
    refs = load_yaml_file(root / _ALLOWLIST_FILE) or {}
    allow = [str(p) for p in (refs.get("provider_literal_allow") or [])]
    if not allow:
        return []
    rel_sources = [
        template.rel_source
        for template in iter_role_templates(root, include_reserved=True)
    ]
    findings = []
    for pattern in allow:
        if any(fnmatch.fnmatch(rel, pattern) for rel in rel_sources):
            continue
        findings.append(Finding(
            Severity.WARNING, ALLOW_DEAD_CHECK_ID, _ALLOWLIST_FILE,
            f"provider_literal_allow entry '{pattern}' matches no role template",
            "Remove the stale allowlist entry or fix its glob pattern"))
    return findings
