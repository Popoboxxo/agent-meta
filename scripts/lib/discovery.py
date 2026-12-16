"""Role discovery for ``agents/1-generic`` — the single source of role truth.

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-1/IC-5 (#820).

This module is a leaf of the ``scripts/lib`` dependency tree: it imports the
stdlib, the central YAML loader (``lib.io``, which never imports back) and
PyYAML as the loader's backend, nothing else. That is what lets
``frontmatter``, ``standalone``, ``hermes_export``, the consistency scanners
and ``admin-server`` all consume one discovery implementation without
introducing an import cycle.

Contract in one paragraph: a role template is a ``*.md`` file directly under
``agents/1-generic`` (depth 0, ``domain is None``) or under exactly one domain
folder ``agents/1-generic/<domain>/`` (depth 1). The role identity is the file
stem, globally unique across domains — ``<domain>/<role>`` is only an
addressing form. ``MAX_DEPTH`` fixes the contract at one domain level; the
``max_depth`` parameter can scan deeper (2) but no production caller does, and
anything deeper than the requested depth is reported via
``find_depth_violations`` instead of disappearing silently.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .io import yaml_safe_load

try:  # PyYAML is the one documented runtime exception (ADR 0001).
    import yaml as _yaml
except ImportError:  # pragma: no cover - PyYAML is a documented dependency
    _yaml = None

# Directory layer constants, duplicated from ``frontmatter`` on purpose:
# importing that module here would close an import cycle (it imports us).
AGENTS_DIR = "agents"
GENERIC_DIR = "1-generic"

#: Contract depth: flat templates plus exactly one domain level (OQ-3, D1).
MAX_DEPTH = 1

#: Reserved prefix: ``_README.md``, ``_reference-agent.md`` and the
#: ``_wf-*-reference.md`` workflow resources are not roles.
RESERVED_PREFIX = "_"

#: Folders that are never role containers.
_SKIP_DIR_NAMES = frozenset({"__pycache__"})

#: Domain folder names (IC-1: ``^[a-z][a-z0-9-]*$``).
_DOMAIN_RE = re.compile(r"^[a-z][a-z0-9-]*$")

#: Role id grammar (IC-1): ``role`` or ``domain/role``, lowercase kebab.
_ROLE_ID_RE = re.compile(r"^(?:[a-z][a-z0-9-]*/)?[a-z][a-z0-9-]*$")

#: Relative location of the domain allowlist (IC-9).
DOMAINS_RELPATH = "config/domains.yaml"


class DiscoveryError(RuntimeError):
    """A role directory is unreadable or structurally invalid.

    Raised instead of returning an empty result: an unreadable directory must
    never look like "this repository has no roles" (fail-closed, IC-1).
    """


@dataclass(frozen=True)
class RoleTemplate:
    """One discovered role template file.

    Attributes:
        path: File path as produced by the scan (same form the historic flat
            glob returned, so ``relative_to(agent_meta_root)`` keeps working).
        role: File stem — the global role identity.
        domain: Domain folder name, or ``None`` for a flat template.
        rel_source: ``agents/1-generic[/<domain>]/<role>.md``.
    """

    path: Path
    role: str
    domain: str | None
    rel_source: str


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def iter_role_templates(
    agent_meta_root: Path,
    *,
    max_depth: int = MAX_DEPTH,
    include_reserved: bool = False,
    log: Any | None = None,
) -> Iterator[RoleTemplate]:
    """Yield every role template below ``agents/1-generic``.

    Args:
        agent_meta_root: agent-meta repository root (the directory that
            contains ``agents/``).
        max_depth: ``0`` = flat only, ``1`` (default, the contract) = one
            domain level, ``2`` = an extra nested level (no production caller).
        include_reserved: include ``_``-prefixed files (``_README.md`` etc.).
            ``_``-prefixed *folders* stay excluded: they are resources, not
            domains.
        log: optional ``SyncLog``-compatible object. A skipped symlink and a
            role file below ``max_depth`` are reported once per path. Without a
            log the caller still gets the depth signal via
            :func:`find_depth_violations`; nothing disappears silently by
            accident.

    Yields:
        ``RoleTemplate`` entries, sorted by ``(domain is not None, rel_source)``
        — flat roles first, then domain roles. Duplicates are delivered
        completely (no dedupe); ``find_duplicate_stems`` groups them.

    Raises:
        DiscoveryError: a role directory is unreadable. A missing
            ``agents/1-generic`` is *not* an error (project mode), matching the
            historic behavior.
    """
    templates, violations = _scan(
        agent_meta_root,
        max_depth=max_depth,
        include_reserved=include_reserved,
        log=log,
    )
    for rel_source in violations:
        _warn_once(
            log,
            ("depth", rel_source),
            f"role discovery skipped role templates below '{rel_source}': "
            f"domain subfolders deeper than max_depth={max_depth} are not "
            "supported (#820 OQ-3)",
        )
    yield from templates


def find_depth_violations(
    agent_meta_root: Path,
    *,
    max_depth: int = MAX_DEPTH,
    include_reserved: bool = False,
) -> tuple[str, ...]:
    """Return the relative folders that hold role files below ``max_depth``.

    Exists so a scanner can turn "there is a role we cannot see" into a finding
    instead of a silent skip. An empty tuple means the tree fits the contract.

    Args:
        agent_meta_root: agent-meta repository root.
        max_depth: same depth contract as :func:`iter_role_templates`.
        include_reserved: count ``_``-prefixed role files as roles too.

    Returns:
        ``agents/1-generic/...`` folder paths in traversal order (sorted
        directory entries; no explicit sort or de-duplication of the result).
    """
    _, violations = _scan(
        agent_meta_root,
        max_depth=max_depth,
        include_reserved=include_reserved,
    )
    return tuple(violations)


def role_path(agent_meta_root: Path, role_id: str) -> Path | None:
    """Resolve a role id to its template file.

    Resolution order is flat first, then domain (IC-1), so a duplicate stem
    resolves to the same file ``collect_sources`` picks.

    Args:
        agent_meta_root: agent-meta repository root.
        role_id: ``role`` or ``domain/role``.

    Returns:
        The existing template path, or ``None`` when nothing exists.

    Raises:
        ValueError: ``role_id`` violates the role-id grammar.
    """
    validated = validate_role_id(role_id)
    generic_dir = Path(agent_meta_root) / AGENTS_DIR / GENERIC_DIR
    domain, _, stem = validated.rpartition("/")
    flat = generic_dir / f"{stem}.md"
    if flat.is_file():
        return flat
    if domain:
        nested = generic_dir / domain / f"{stem}.md"
        return nested if nested.is_file() else None
    return _find_domain_role(generic_dir, stem)


def _find_domain_role(generic_dir: Path, stem: str) -> Path | None:
    """Find ``<domain>/<stem>.md`` in sorted domain order, or None."""
    try:
        candidates = sorted(generic_dir.iterdir(), key=lambda p: p.name)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise DiscoveryError(
            f"cannot read role directory '{generic_dir}': {exc}"
        ) from exc
    for candidate in candidates:
        if candidate.is_symlink() or not candidate.is_dir():
            continue
        if not _DOMAIN_RE.match(candidate.name):
            continue
        nested = candidate / f"{stem}.md"
        if nested.is_file():
            return nested
    return None


def validate_role_id(role_id: str) -> str:
    """Validate a role id (``role`` or ``domain/role``) and return it.

    The grammar is an allowlist, not a blocklist: lowercase kebab segments
    only, so ``..``, ``a//b``, backslashes, uppercase, spaces and ``/``-prefixes
    are rejected by construction.

    Args:
        role_id: candidate id.

    Returns:
        The unchanged id when valid.

    Raises:
        ValueError: the id is not a string or violates the grammar.
    """
    if not isinstance(role_id, str) or not _ROLE_ID_RE.fullmatch(role_id):
        raise ValueError(
            f"invalid role id {role_id!r}: expected 'role' or 'domain/role' with "
            "segments matching [a-z][a-z0-9-]*"
        )
    return role_id


def domain_of_rel(rel_source: str) -> str | None:
    """Return the domain of a template's ``rel_source``, or ``None`` if flat.

    Args:
        rel_source: ``agents/1-generic[/<domain>[/...]]/<role>.md``.

    Returns:
        The top-level domain folder name, or ``None`` for a flat template.

    Raises:
        ValueError: ``rel_source`` is not a template path.
    """
    normalized = str(rel_source).replace("\\", "/").strip("/")
    parts = [part for part in normalized.split("/") if part]
    if (
        len(parts) >= 3
        and parts[0] == AGENTS_DIR
        and parts[1] == GENERIC_DIR
        and parts[-1].endswith(".md")
    ):
        return parts[2] if len(parts) > 3 else None
    raise ValueError(f"not a role template path: {rel_source!r}")


def find_duplicate_stems(agent_meta_root: Path) -> dict[str, tuple[RoleTemplate, ...]]:
    """Group role templates that share a stem.

    Grouping only — the severity/message decision belongs to the consistency
    scanner (IC-3), not to the discovery layer.

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        ``{role: (templates...)}`` for every stem with two or more files,
        ordered by role name; ``{}`` when the tree is unambiguous.

    Raises:
        DiscoveryError: see :func:`iter_role_templates`.
    """
    buckets: dict[str, list[RoleTemplate]] = {}
    for template in iter_role_templates(agent_meta_root):
        buckets.setdefault(template.role, []).append(template)
    return {
        role: tuple(templates)
        for role, templates in sorted(buckets.items())
        if len(templates) > 1
    }


def corpus_digest(agent_meta_root: Path) -> tuple[str, int, int]:
    """Return the inventory digest ``(sha256:<hex>, templates, roles)``.

    The digest covers the sorted ``rel_source`` of the role discovery only
    (names, not contents): it answers "has somebody looked at this corpus?",
    not "is the text unchanged" (IC-6, Q4/D5). Reserved ``_``-prefixed
    resources are not roles and stay out of the inventory.

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        ``("sha256:<64 hex>", template_count, distinct_role_count)``.

    Raises:
        DiscoveryError: see :func:`iter_role_templates`.
    """
    templates = list(iter_role_templates(agent_meta_root))
    rel_sources = sorted(template.rel_source for template in templates)
    digest = hashlib.sha256("\n".join(rel_sources).encode("utf-8")).hexdigest()
    return "sha256:" + digest, len(templates), len({template.role for template in templates})


def load_domains(agent_meta_root: Path) -> frozenset[str]:
    """Load the domain allowlist from ``config/domains.yaml`` (IC-9).

    ``config/domains.yaml`` is a framework file, not project config: it
    declares which folder names under ``agents/1-generic`` are legal. A
    declaration without a folder is allowed (preparation); a folder without a
    declaration is an ERROR for the scanner.

    Args:
        agent_meta_root: agent-meta repository root.

    Returns:
        The declared domain names; an empty file means *no* domain folder is
        allowed (fail-closed).

    Raises:
        DiscoveryError: file missing, unreadable, not a mapping, ``domains`` not
            a list of strings, or invalid YAML.
    """
    path = Path(agent_meta_root) / DOMAINS_RELPATH
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise DiscoveryError(
            f"missing domain allowlist '{path}': a role folder under "
            f"agents/{GENERIC_DIR}/ requires a declaration"
        ) from exc
    except OSError as exc:
        raise DiscoveryError(f"cannot read domain allowlist '{path}': {exc}") from exc

    if _yaml is None:  # pragma: no cover - documented runtime dependency
        raise DiscoveryError(f"cannot parse domain allowlist '{path}': PyYAML missing")
    try:
        data = yaml_safe_load(text)
    except _yaml.YAMLError as exc:
        raise DiscoveryError(f"cannot parse domain allowlist '{path}': {exc}") from exc

    if not isinstance(data, dict):
        raise DiscoveryError(
            f"domain allowlist '{path}' must be a mapping with a 'domains:' list, "
            f"got {type(data).__name__}"
        )
    domains = data.get("domains")
    if not isinstance(domains, list) or not all(isinstance(d, str) for d in domains):
        raise DiscoveryError(
            f"domain allowlist '{path}': 'domains' must be a list of strings"
        )
    return frozenset(domains)


def resolve_extends_path(agent_meta_root: Path, extends_value: str) -> Path:
    """Resolve an ``extends:`` value to a file below ``agents/`` (IC-5).

    One resolver for both readers (``agent_sync`` and ``subagent_permissions``)
    so a subpath base resolves identically in composition and in permission
    inheritance.

    Args:
        agent_meta_root: agent-meta repository root.
        extends_value: path relative to ``agents/``, e.g.
            ``1-generic/knowledge/knowledge-ingestor.md``.

    Returns:
        The normalized path (existence is the caller's check).

    Raises:
        ValueError: empty value, absolute path, backslashes, or ``..``
            traversal — no path outside ``agents/`` is ever built.
    """
    parts = _extends_path_parts(extends_value)
    return Path(agent_meta_root) / AGENTS_DIR / Path(*parts)


def _extends_path_parts(extends_value: str) -> list[str]:
    """Validate an ``extends:`` value and return its safe path segments."""
    if not isinstance(extends_value, str) or not extends_value.strip():
        raise ValueError("extends value must be a non-empty path relative to 'agents/'")
    raw = extends_value.strip()
    if "\\" in raw or Path(raw).is_absolute() or raw.startswith("/"):
        raise ValueError(f"extends value must be a relative POSIX path: {extends_value!r}")
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError(f"extends value must not traverse: {extends_value!r}")
    return parts


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _warn_once(log: Any | None, signature: tuple, message: str) -> None:
    """Report ``message`` once per ``signature`` per sync run.

    Mirrors ``SyncLog.seen_collisions`` (#703) so a skip is not re-reported on
    every provider pass; without a dedupe set the warning is still emitted.
    """
    if log is None:
        return
    seen = getattr(log, "seen_collisions", None)
    if seen is None:
        log.warning(message)
        return
    if signature in seen:
        return
    seen.add(signature)
    log.warning(message)


def _scan(
    agent_meta_root: Path,
    *,
    max_depth: int,
    include_reserved: bool,
    log: Any | None = None,
) -> tuple[list[RoleTemplate], list[str]]:
    """Collect templates, depth violations and symlink skips in one pass.

    Returns:
        ``(templates sorted by (domain is not None, rel_source), violations)``.
    """
    if max_depth < 0:
        raise ValueError(f"max_depth must be >= 0, got {max_depth}")

    generic_dir = Path(agent_meta_root) / AGENTS_DIR / GENERIC_DIR
    templates: list[RoleTemplate] = []
    violations: list[str] = []
    _collect(
        generic_dir,
        depth=0,
        domain=None,
        rel_prefix=f"{AGENTS_DIR}/{GENERIC_DIR}",
        max_depth=max_depth,
        include_reserved=include_reserved,
        templates=templates,
        violations=violations,
        log=log,
        missing_ok=True,
    )
    templates.sort(key=lambda t: (t.domain is not None, t.rel_source))
    return templates, violations


def _has_role_file(directory: Path, include_reserved: bool) -> bool:
    """True when ``directory`` holds a role candidate at or below it."""
    try:
        for candidate in directory.rglob("*.md"):
            if candidate.name.startswith(RESERVED_PREFIX) and not include_reserved:
                continue
            return True
    except OSError as exc:
        raise DiscoveryError(f"cannot read role directory '{directory}': {exc}") from exc
    return False


def _collect_entries(
    directory: Path, *, missing_ok: bool
) -> list[Path]:
    """Return sorted directory entries, mapping read errors to DiscoveryError."""
    try:
        return sorted(directory.iterdir(), key=lambda p: p.name)
    except FileNotFoundError:
        if missing_ok:
            return []
        raise DiscoveryError(
            f"role directory '{directory}' disappeared during discovery"
        ) from None
    except OSError as exc:
        raise DiscoveryError(f"cannot read role directory '{directory}': {exc}") from exc


def _collect_subdir(
    entry: Path,
    *,
    depth: int,
    domain: str | None,
    rel_prefix: str,
    max_depth: int,
    include_reserved: bool,
    templates: list[RoleTemplate],
    violations: list[str],
    log: Any | None,
) -> None:
    """Recurse into one candidate subdirectory or record a depth violation."""
    name = entry.name
    if name in _SKIP_DIR_NAMES or name.startswith(RESERVED_PREFIX):
        return
    if depth == 0 and not _DOMAIN_RE.match(name):
        # Not a valid domain folder name (IC-1: ^[a-z][a-z0-9-]*$) and
        # therefore not addressable through the role-id grammar either
        # (``role_path`` rejects it). The consistency scanner reports
        # the folder itself as ``discovery.unknown-domain-folder``, so
        # this stays a reported state, not a silent one.
        return
    child_rel = f"{rel_prefix}/{name}"
    if depth + 1 > max_depth:
        if _has_role_file(entry, include_reserved):
            violations.append(child_rel)
        return
    _collect(
        entry,
        depth=depth + 1,
        domain=name if depth == 0 else domain,
        rel_prefix=child_rel,
        max_depth=max_depth,
        include_reserved=include_reserved,
        templates=templates,
        violations=violations,
        log=log,
    )


def _collect_entry(
    entry: Path,
    *,
    depth: int,
    domain: str | None,
    rel_prefix: str,
    max_depth: int,
    include_reserved: bool,
    templates: list[RoleTemplate],
    violations: list[str],
    log: Any | None,
) -> None:
    """Classify one directory entry (dot, symlink, subdir, role file)."""
    name = entry.name
    if name.startswith("."):
        return  # dot files/folders: .git, .ipynb_checkpoints, .DS_Store
    if entry.is_symlink():
        # A symlinked folder could point outside the repo; skip, don't chase.
        rel_source = f"{rel_prefix}/{name}"
        _warn_once(
            log,
            ("symlink", rel_source),
            f"role discovery skips symlink '{rel_source}': a role folder "
            "may not resolve outside the repository",
        )
        return
    if entry.is_dir():
        _collect_subdir(
            entry,
            depth=depth,
            domain=domain,
            rel_prefix=rel_prefix,
            max_depth=max_depth,
            include_reserved=include_reserved,
            templates=templates,
            violations=violations,
            log=log,
        )
        return
    if not entry.is_file() or entry.suffix != ".md":
        return
    if name.startswith(RESERVED_PREFIX) and not include_reserved:
        return
    templates.append(
        RoleTemplate(
            path=entry,
            role=entry.stem,
            domain=domain,
            rel_source=f"{rel_prefix}/{name}",
        )
    )


def _collect(
    directory: Path,
    *,
    depth: int,
    domain: str | None,
    rel_prefix: str,
    max_depth: int,
    include_reserved: bool,
    templates: list[RoleTemplate],
    violations: list[str],
    log: Any | None = None,
    missing_ok: bool = False,
) -> None:
    """Walk one directory level (recursive) and append findings to the sinks."""
    entries = _collect_entries(directory, missing_ok=missing_ok)
    for entry in entries:
        _collect_entry(
            entry,
            depth=depth,
            domain=domain,
            rel_prefix=rel_prefix,
            max_depth=max_depth,
            include_reserved=include_reserved,
            templates=templates,
            violations=violations,
            log=log,
        )
