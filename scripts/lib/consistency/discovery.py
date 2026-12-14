"""Role-discovery consistency checks (spec #820 IC-3, plan S4-T1).

Four stable finding IDs keep the ``agents/1-generic`` tree inside the domain
contract (IC-1/IC-9) without ever blocking the render path:

===============================  =======  =====================================
ID                               Severity Condition
===============================  =======  =====================================
``discovery.duplicate-role-stem``    ERROR  two templates share a role stem
``discovery.unknown-domain-folder``  ERROR  folder not declared, or below a domain
``discovery.domains-unreadable``     ERROR  ``config/domains.yaml`` unusable
``discovery.domain-inventory``       INFO   one finding per domain (role count)
===============================  =======  =====================================

A duplicate does **not** block ``sync.py`` (the flat template wins, IC-2), but
``--validate`` turns red (AC-5). A declaration without a folder stays INFO
(preparation entry, AC-13); a folder without a declaration is an ERROR.

Every structural problem is reported as a finding instead of an exception. The
one deliberate exception is ``DiscoveryError`` from an unreadable role
directory: IC-3/IC-8 keep that abort loud (traceback, fail-closed) instead of
degrading to "this repository has no roles".
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from ..discovery import (
    AGENTS_DIR,
    GENERIC_DIR,
    DOMAINS_RELPATH,
    MAX_DEPTH,
    DiscoveryError,
    find_depth_violations,
    find_duplicate_stems,
    iter_role_templates,
    load_domains,
    validate_role_id,
)
from .report import Finding, Severity

# Stable check IDs (IC-3). Never rename: CI baselines and reports key on them.
CHECK_DUPLICATE_ROLE_STEM = "discovery.duplicate-role-stem"
CHECK_UNKNOWN_DOMAIN_FOLDER = "discovery.unknown-domain-folder"
CHECK_DOMAINS_UNREADABLE = "discovery.domains-unreadable"
CHECK_DOMAIN_INVENTORY = "discovery.domain-inventory"

#: Folders that are never role containers (mirrors ``discovery._SKIP_DIR_NAMES``).
_SKIP_DIR_NAMES = frozenset({"__pycache__"})

_SUGGEST_DUPLICATE = (
    "rename one of the role templates: the file stem is the global role "
    "identity, so it must be unique across flat and domain folders"
)
_SUGGEST_UNKNOWN = (
    "declare the folder in config/domains.yaml or move its role templates "
    "into agents/{generic}/".format(generic=GENERIC_DIR)
)
_SUGGEST_INVALID_NAME = (
    "domain folder names must match [a-z][a-z0-9-]* "
    "(lowercase kebab-case, no spaces or capitals)"
)
_SUGGEST_DEPTH = (
    "flatten the folder: exactly one domain level "
    "agents/{generic}/<domain>/<role>.md is supported (max depth {depth})".format(
        generic=GENERIC_DIR, depth=MAX_DEPTH,
    )
)
_SUGGEST_UNREADABLE = (
    "create a valid config/domains.yaml (framework file) with a 'domains:' "
    "list; an empty list is fail-closed and allows no domain folder"
)
_SUGGEST_INVENTORY = "informational only: unknown folders are reported as ERROR"


def check_discovery(agent_meta_root: Path) -> list[Finding]:
    """Run all four role-discovery checks against the framework tree.

    Args:
        agent_meta_root: agent-meta repository root (contains ``agents/`` and
            ``config/``).

    Returns:
        Findings ordered duplicate stems, unknown folders/depth, allowlist
        errors, inventory. Empty on a tree without domain folders, which is
        the current repository baseline.

    Raises:
        DiscoveryError: a role directory is unreadable (IC-3/IC-8: loud abort).
    """
    root = Path(agent_meta_root)
    findings: list[Finding] = []
    findings.extend(check_duplicate_role_stems(root))
    findings.extend(check_domain_folders(root))
    return findings


def check_duplicate_role_stems(agent_meta_root: Path) -> list[Finding]:
    """Report every role stem that exists more than once (AC-5).

    Duplicates are delivered by :func:`find_duplicate_stems` and evaluated here
    (the helper deliberately only groups). One ERROR per stem, naming every
    ``rel_source`` so the winner/loser question is answerable from the report.

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        One ERROR finding per duplicated role stem.

    Raises:
        DiscoveryError: a role directory is unreadable (see :func:`check_discovery`).
    """
    findings: list[Finding] = []
    for role, templates in find_duplicate_stems(agent_meta_root).items():
        locations = ", ".join(template.rel_source for template in templates)
        findings.append(
            Finding(
                severity=Severity.ERROR,
                check=CHECK_DUPLICATE_ROLE_STEM,
                file=templates[0].rel_source,
                message=(
                    f"role stem '{role}' exists in {len(templates)} locations: "
                    f"{locations}"
                ),
                suggestion=_SUGGEST_DUPLICATE,
            )
        )
    return findings


def check_domain_folders(agent_meta_root: Path) -> list[Finding]:
    """Check the domain allowlist, folder depth and folder inventory (AC-13).

    Sub-checks, each fail-soft:

    * ``discovery.domains-unreadable`` — ``config/domains.yaml`` missing or
      invalid. The allowlist comparison is then skipped (one root cause is
      enough) but depth violations and the inventory still run.
    * ``discovery.unknown-domain-folder`` — an existing folder that is not
      declared, or any folder below a domain folder (depth >= 2, OQ-3).
    * ``discovery.domain-inventory`` — INFO per declared or existing domain,
      only when at least one domain folder exists.

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        Findings for the three IDs above; empty when there is no domain folder
        and the allowlist is readable.
    """
    root = Path(agent_meta_root)
    findings: list[Finding] = []

    declared: frozenset[str] | None
    try:
        declared = load_domains(root)
    except DiscoveryError as exc:
        declared = None
        findings.append(
            Finding(
                severity=Severity.ERROR,
                check=CHECK_DOMAINS_UNREADABLE,
                file=DOMAINS_RELPATH,
                message=f"cannot read {DOMAINS_RELPATH}: {exc}",
                suggestion=_SUGGEST_UNREADABLE,
            )
        )

    # Depth violations are independent of the allowlist: a folder below a
    # domain is never supported, declared or not (OQ-3, D1).
    for rel_folder in find_depth_violations(root):
        findings.append(
            Finding(
                severity=Severity.ERROR,
                check=CHECK_UNKNOWN_DOMAIN_FOLDER,
                file=rel_folder,
                message=(
                    f"folder '{rel_folder}' is below a domain folder "
                    f"(max depth {MAX_DEPTH})"
                ),
                suggestion=_SUGGEST_DEPTH,
            )
        )

    folders = _iter_domain_folders(root)

    if declared is not None:
        for name in folders:
            if name in declared:
                continue
            findings.append(
                Finding(
                    severity=Severity.ERROR,
                    check=CHECK_UNKNOWN_DOMAIN_FOLDER,
                    file=_rel_folder(name),
                    message=(
                        f"folder '{name}' is not declared in {DOMAINS_RELPATH}"
                    ),
                    suggestion=(
                        _SUGGEST_INVALID_NAME
                        if not _is_valid_domain_name(name)
                        else _SUGGEST_UNKNOWN
                    ),
                )
            )

    if folders:
        findings.extend(_inventory(root, folders, declared))
    return findings


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _is_valid_domain_name(name: str) -> bool:
    """True when ``name`` matches the domain-folder grammar (IC-1).

    Reuses the public role-id validator instead of duplicating the regex: a
    folder name is legal exactly when ``<name>/<role>`` is a legal role id.
    """
    try:
        validate_role_id(f"{name}/role")
    except ValueError:
        return False
    return True


def _rel_folder(name: str) -> str:
    """Return the repository-relative folder path used as the finding's file."""
    return f"{AGENTS_DIR}/{GENERIC_DIR}/{name}"


def _iter_domain_folders(agent_meta_root: Path) -> list[str]:
    """List the candidate domain folders directly below ``agents/1-generic``.

    Uses a plain directory listing (not the role scan) so an *empty* unknown
    folder is still reported — a typo must not hide behind "no roles inside".

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        Sorted folder names, excluding dot folders, ``_``-prefixed resource
        folders, ``__pycache__`` and symlinks.

    Raises:
        DiscoveryError: the role directory exists but cannot be read (loud
            abort, same contract as :func:`iter_role_templates`).
    """
    generic_dir = Path(agent_meta_root) / AGENTS_DIR / GENERIC_DIR
    entries = _list_generic_entries(generic_dir)
    return [
        entry.name
        for entry in entries
        if _is_candidate_domain_folder(entry)
    ]


def _list_generic_entries(generic_dir: Path) -> list[Path]:
    """Sorted entries of ``agents/1-generic``; [] when the dir is absent."""
    try:
        return sorted(generic_dir.iterdir(), key=lambda p: p.name)
    except FileNotFoundError:
        return []  # project mode without a framework tree
    except OSError as exc:
        raise DiscoveryError(
            f"cannot read role directory '{generic_dir}': {exc}"
        ) from exc


def _is_candidate_domain_folder(entry: Path) -> bool:
    """True for a non-reserved, non-symlink directory entry."""
    name = entry.name
    if name.startswith(".") or name.startswith("_") or name in _SKIP_DIR_NAMES:
        return False
    return not entry.is_symlink() and entry.is_dir()


def _inventory(
    agent_meta_root: Path,
    folders: list[str],
    declared: frozenset[str] | None,
) -> list[Finding]:
    """Build one INFO finding per existing or declared domain (role count).

    Args:
        agent_meta_root: agent-meta repository root.
        folders: existing domain folder names.
        declared: allowlist, or ``None`` when it was unreadable.

    Returns:
        One INFO finding per domain name, ``se`` and ``knowledge`` included
        with ``0 role(s)`` when they are declared but not created yet.
    """
    counts = Counter(
        template.domain
        for template in iter_role_templates(agent_meta_root)
        if template.domain is not None
    )
    names = set(folders) | set(declared or frozenset())
    return [
        Finding(
            severity=Severity.INFO,
            check=CHECK_DOMAIN_INVENTORY,
            file=_rel_folder(name),
            message=f"domain '{name}': {counts.get(name, 0)} role(s)",
            suggestion=_SUGGEST_INVENTORY,
        )
        for name in sorted(names)
    ]
