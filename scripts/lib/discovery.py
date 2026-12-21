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
import os
import re
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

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

def scan_role_tree(
    agent_meta_root: Path,
    *,
    max_depth: int = MAX_DEPTH,
    include_reserved: bool = False,
    log: Any | None = None,
) -> tuple[list[RoleTemplate], tuple[str, ...]]:
    """Scan the role tree once and return ``(templates, depth_violations)``.

    The single scan primitive behind :func:`iter_role_templates`,
    :func:`find_depth_violations` and every consumer that needs both views.
    Consumers that need the templates *and* the violations (the consistency
    scanners) call this instead of walking the tree twice (B21).

    Args:
        agent_meta_root: agent-meta repository root.
        max_depth: same depth contract as :func:`iter_role_templates`.
        include_reserved: include ``_``-prefixed role files.
        log: optional ``SyncLog``-compatible object (symlink and depth warnings).

    Returns:
        ``(templates sorted by (domain is not None, rel_source), violations)``.

    Raises:
        DiscoveryError: a role directory is unreadable (fail-closed).
    """
    templates, violations = _scan(
        agent_meta_root,
        max_depth=max_depth,
        include_reserved=include_reserved,
        log=log,
    )
    return templates, tuple(violations)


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
    templates, violations = scan_role_tree(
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
    _, violations = scan_role_tree(
        agent_meta_root,
        max_depth=max_depth,
        include_reserved=include_reserved,
    )
    return violations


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
        mode = _entry_mode(candidate)
        if mode is None or not stat.S_ISDIR(mode):
            # One lstat decides the folder type (#1594): a domain folder that
            # is (or became) a symlink is never descended into, so the historic
            # ``is_symlink() or not is_dir()`` TOCTOU pair is gone.
            continue
        if not _DOMAIN_RE.match(candidate.name):
            continue
        nested = candidate / f"{stem}.md"
        try:
            # Resolution semantics unchanged: a template alias is still found
            # (single stat, no classification window to race).
            nested_mode = os.stat(nested).st_mode
        except OSError:
            continue
        if stat.S_ISREG(nested_mode):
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


def group_duplicate_stems(
    templates: Iterable[RoleTemplate],
) -> dict[str, tuple[RoleTemplate, ...]]:
    """Group already-scanned *templates* by stem (pure, no file I/O).

    The grouping half of :func:`find_duplicate_stems`, for consumers that
    already hold one scan result (B21).

    Args:
        templates: discovered role templates (any order, duplicates included).

    Returns:
        ``{role: (templates...)}`` for every stem with two or more files,
        ordered by role name; ``{}`` when the input is unambiguous.
    """
    buckets: dict[str, list[RoleTemplate]] = {}
    for template in templates:
        buckets.setdefault(template.role, []).append(template)
    return {
        role: tuple(grouped)
        for role, grouped in sorted(buckets.items())
        if len(grouped) > 1
    }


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
    return group_duplicate_stems(iter_role_templates(agent_meta_root))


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
# Project-local role source (#958, IC-1)
# ---------------------------------------------------------------------------

#: Project-relative directory holding project-local role templates.
PROJECT_ROLES_RELPATH = ".meta-config/agents"

#: Role-id grammar for a project role key: flat lowercase kebab, no domain
#: prefix (project roles have no domain level, #820 D3).
PROJECT_ROLE_KEY_RE = re.compile(r"^[a-z][a-z0-9-]*$")

#: Extension-file suffix, duplicated from ``frontmatter.EXT_SUFFIX`` on purpose
#: (importing that module here would close an import cycle).
_PROJECT_EXT_SUFFIX = "-ext"

#: Same pattern as ``config/project-config.schema.json`` ``projectRule.source``:
#: project-relative, no absolute path, no ``..``/``.`` segment, no backslash.
_PROJECT_TEMPLATE_RE = re.compile(
    r"^(?!/)(?!.*//)(?!.*\\)(?!.*(?:^|/)\.{1,2}/).+\.md$"
)


class ProjectRoleError(DiscoveryError):
    """Project role directory or template unreadable/structurally invalid."""


@dataclass(frozen=True)
class ProjectRoleTemplate:
    """One discovered project-local role template.

    Attributes:
        path: Absolute, containment-checked path under ``project_root``.
        role: Role key/stem — the global role identity.
        rel_source: POSIX path relative to ``project_root``.
        declared: ``True`` when a ``project-roles`` entry exists for the role.
    """

    path: Path
    role: str
    rel_source: str
    declared: bool


@dataclass(frozen=True)
class ProjectRoleIssue:
    """One one-sided or invalid project role declaration (IC-1).

    ``kind`` is one of ``metadata-missing``, ``template-missing``,
    ``name-mismatch``, ``invalid-name``, ``path-escape``, ``legacy-path``;
    ``detail`` always names the involved sides.
    """

    kind: str
    role: str | None
    detail: str

def iter_project_role_templates(
    project_root: Path,
    *,
    declared: Mapping[str, Any],
    log: Any | None = None,
) -> tuple[list[ProjectRoleTemplate], list[ProjectRoleIssue]]:
    """Discover project-local role templates — the SECOND role source (#958).

    A project role lives in the consumer project, not in ``agents/``: the
    template is ``<project_root>/.meta-config/agents/<role>.md`` (or the
    file named by the declaration's ``template:``) and its dispatch metadata
    is the ``project-roles:`` block (IC-3). This function only *reads*; it
    never changes the framework overlay order (``0-external``/``1-generic``/
    ``2-platform``/``3-project`` stay the order — project roles are a source,
    not a fourth stage, D1/B1-a).

    Contract (IC-1):
    - missing ``.meta-config/agents/`` ⇒ ``([], [])``: a no-op, not an error
      (the framework repository has no such directory; Z6/AC-1);
    - the scan is flat — one subfolder level is *not* a domain level;
    - ``_``-prefixed files (``RESERVED_PREFIX``) and ``*-ext.md`` files
      (``EXT_SUFFIX`` of the extension contract) are not roles;
    - symlinks are skipped and warned about once per path;
    - containment is a convention, not a security boundary: a resolved path
      outside ``project_root`` is a ``path-escape`` issue, never a template;
    - a one-sided declaration is an issue in both directions
      (``metadata-missing`` / ``template-missing``) and a frontmatter
      ``name:`` that contradicts the key is ``name-mismatch`` — no rendering;
    - ``.claude/3-project/<role>.md`` is never read and is reported as
      ``legacy-path`` (warning intent) so a user learns it is ineffective.

    Args:
        project_root: consumer project root (the directory that holds
            ``.meta-config/project.yaml``).
        declared: the ``project-roles:`` mapping (IC-3). Taken as-is; the
            loader/validator own the shape checks that need YAML types.
        log: optional ``SyncLog``-compatible object for the symlink and
            legacy warnings.

    Returns:
        ``(templates, issues)`` — templates sorted by ``rel_source``, issues
        sorted by ``(kind, role, detail)``. Both empty for a project without
        project roles.

    Raises:
        ProjectRoleError: the role directory or a template file cannot be read
            (fail-closed: an unreadable directory must never look like "this
            project has no project roles").
    """
    root = Path(project_root).resolve()
    roles_dir = root / PROJECT_ROLES_RELPATH
    declared_map: dict[str, Any] = dict(declared or {})

    templates: list[ProjectRoleTemplate] = []
    issues: list[ProjectRoleIssue] = []

    # 1. Declaration side: key grammar. An invalid key is reported and never
    #    resolved to a file (it cannot become a role identity).
    valid_declared: dict[str, Any] = {}
    for key in sorted(declared_map, key=str):
        if isinstance(key, str) and PROJECT_ROLE_KEY_RE.fullmatch(key):
            valid_declared[key] = declared_map[key]
        else:
            issues.append(
                ProjectRoleIssue(
                    kind="invalid-name",
                    role=key if isinstance(key, str) else None,
                    detail=(
                        f"project-roles entry {key!r} does not match "
                        f"{PROJECT_ROLE_KEY_RE.pattern!r}; expected a lowercase kebab role id"
                    ),
                )
            )

    #: Declared roles whose default file is superseded by ``template:``.
    overridden: set[str] = set()

    # 2. Directory scan (flat, exclusions, symlink skip).
    scanned: dict[str, Path] = {}
    #: Symlinks whose target resolves outside the project root (path-escape).
    escaped_symlinks: set[str] = set()
    if roles_dir.exists() and not roles_dir.is_dir():
        raise ProjectRoleError(
            f"project role path '{roles_dir}' exists but is not a directory"
        )
    if roles_dir.is_dir():
        try:
            entries = sorted(roles_dir.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise ProjectRoleError(
                f"cannot read project role directory '{roles_dir}': {exc}"
            ) from exc
        for entry in entries:
            if not entry.name.endswith(".md"):
                continue
            if entry.name.startswith(RESERVED_PREFIX):
                continue
            if entry.stem.endswith(_PROJECT_EXT_SUFFIX):
                continue
            rel = _rel_posix(entry, root)
            if entry.is_symlink():
                _warn_once(
                    log,
                    ("project-role-symlink", rel),
                    f"project-role: skipped symlinked template '{rel}' "
                    "(project role templates must be regular files)",
                )
                if _contained_path(entry, root) is None:
                    escaped_symlinks.add(entry.stem)
                    issues.append(
                        ProjectRoleIssue(
                            kind="path-escape",
                            role=entry.stem,
                            detail=(
                                f"project role symlink '{rel}' resolves outside the "
                                f"project root '{root}'"
                            ),
                        )
                    )
                continue
            scanned[entry.stem] = entry

    # 3. Declaration side: resolve each entry to its template.
    for key, entry in valid_declared.items():
        options = entry if isinstance(entry, Mapping) else {}
        override = options.get("template")
        if override is not None:
            candidate_rel = str(override)
            if not _PROJECT_TEMPLATE_RE.fullmatch(candidate_rel):
                issues.append(
                    ProjectRoleIssue(
                        kind="path-escape",
                        role=key,
                        detail=(
                            f"project-roles.{key}.template {candidate_rel!r} is not a "
                            "project-relative .md path (no absolute path, no '..', "
                            "no backslash)"
                        ),
                    )
                )
                overridden.add(key)
                continue
            candidate = root / candidate_rel
            resolved = _contained_path(candidate, root)
            if resolved is None:
                issues.append(
                    ProjectRoleIssue(
                        kind="path-escape",
                        role=key,
                        detail=(
                            f"project-roles.{key}.template {candidate_rel!r} resolves "
                            f"outside the project root '{root}'"
                        ),
                    )
                )
                overridden.add(key)
                continue
            overridden.add(key)
            if not resolved.is_file():
                issues.append(
                    ProjectRoleIssue(
                        kind="template-missing",
                        role=key,
                        detail=(
                            f"project-roles declares '{key}' with template "
                            f"'{candidate_rel}', but no such file exists under '{root}'"
                        ),
                    )
                )
                continue
            scanned.pop(key, None)
            templates.append(
                ProjectRoleTemplate(
                    path=resolved,
                    role=key,
                    rel_source=candidate_rel,
                    declared=True,
                )
            )
            continue

        if key in escaped_symlinks:
            continue
        path = scanned.get(key)
        if path is None:
            issues.append(
                ProjectRoleIssue(
                    kind="template-missing",
                    role=key,
                    detail=(
                        f"project-roles declares '{key}', but "
                        f"'{PROJECT_ROLES_RELPATH}/{key}.md' (and no template:) exists "
                        f"under '{root}'"
                    ),
                )
            )
            continue
        resolved = _contained_path(path, root)
        if resolved is None:
            issues.append(
                ProjectRoleIssue(
                    kind="path-escape",
                    role=key,
                    detail=(
                        f"project-role template '{_rel_posix(path, root)}' resolves "
                        f"outside the project root '{root}'"
                    ),
                )
            )
            scanned.pop(key, None)
            continue
        scanned.pop(key, None)
        templates.append(
            ProjectRoleTemplate(
                path=resolved,
                role=key,
                rel_source=_rel_posix(path, root),
                declared=True,
            )
        )

    # 4. Remaining scanned files: undeclared roles (never rendered silently —
    #    the file is reported and dropped).
    for stem, path in sorted(scanned.items()):
        resolved = _contained_path(path, root)
        if resolved is None:
            issues.append(
                ProjectRoleIssue(
                    kind="path-escape",
                    role=stem,
                    detail=(
                        f"project role template '{_rel_posix(path, root)}' resolves "
                        f"outside the project root '{root}'"
                    ),
                )
            )
            continue
        issues.append(
            ProjectRoleIssue(
                kind="metadata-missing",
                role=stem,
                detail=(
                    f"project role template '{_rel_posix(path, root)}' has no "
                    f"'project-roles.{stem}' entry in .meta-config/project.yaml"
                ),
            )
        )

    # 5. Identity check: the template's ``name:`` must equal the role key,
    #    otherwise the rendered agent and the routing entry would diverge.
    kept: list[ProjectRoleTemplate] = []
    for template in templates:
        name = project_role_frontmatter_name(template.path)
        if name is not None and name != template.role:
            issues.append(
                ProjectRoleIssue(
                    kind="name-mismatch",
                    role=template.role,
                    detail=(
                        f"project role template '{template.rel_source}' declares "
                        f"name: {name!r}, but 'project-roles.{template.role}' is the key"
                    ),
                )
            )
            continue
        kept.append(template)

    # 6. Legacy path: the documented-but-unread ``.claude/3-project/<role>.md``.
    legacy_dir = root / ".claude" / "3-project"
    legacy_roles = sorted({t.role for t in kept} | set(valid_declared))
    for role in legacy_roles:
        legacy = legacy_dir / f"{role}.md"
        if legacy.is_file():
            issues.append(
                ProjectRoleIssue(
                    kind="legacy-path",
                    role=role,
                    detail=(
                        f"legacy project role file '.claude/3-project/{role}.md' is "
                        "never read by the sync; declare it as "
                        f"'.meta-config/agents/{role}.md' plus 'project-roles.{role}'"
                    ),
                )
            )

    kept.sort(key=lambda t: t.rel_source)
    issues.sort(key=lambda i: (i.kind, i.role or "", i.detail))
    return kept, issues


def _rel_posix(path: Path, root: Path) -> str:
    """Return ``path`` relative to ``root`` in POSIX form (best effort)."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _contained_path(path: Path, root: Path) -> Path | None:
    """Return the resolved ``path`` when it stays below ``root``, else ``None``.

    Convention, not a security boundary (N11): the check stops accidental
    traversal and symlinks that point out of the project, not a deliberate
    actor with file access.
    """
    try:
        resolved = path.resolve()
    except OSError:  # pragma: no cover - resolve() rarely raises
        return None
    try:
        resolved.relative_to(root)
    except ValueError:
        return None
    return resolved


def project_role_frontmatter_name(path: Path) -> str | None:
    """Read the frontmatter ``name:`` of a template, or ``None`` when absent.

    Deliberately a local minimal reader: importing ``frontmatter`` here would
    close an import cycle (that module imports this one).

    Raises:
        ProjectRoleError: the file is unreadable or its frontmatter is not a
            mapping (fail-closed — an unreadable template is not "no name").
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ProjectRoleError(f"cannot read project role template '{path}': {exc}") from exc
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    try:
        data = yaml_safe_load(text[3:end])
    except Exception as exc:  # noqa: BLE001 - PyYAML error types vary
        raise ProjectRoleError(f"cannot parse frontmatter of '{path}': {exc}") from exc
    if not isinstance(data, dict):
        return None
    name = data.get("name")
    return str(name) if name is not None else None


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
    """True when ``directory`` holds a role candidate at or below it.

    Walks with ``os.scandir`` and the same ``lstat`` classification as
    :func:`_entry_mode` instead of ``Path.rglob``: on Python <= 3.12
    ``rglob`` consults ``Path.is_dir``/``Path.is_file`` internally, which is
    exactly the following predicate discovery must not use (#1594), and it
    descended into symlinked folders. Here a link is never entered, an
    uninspectable entry is skipped (fail closed), and only regular ``*.md``
    files count as role candidates.
    """
    try:
        pending = [directory]
        while pending:
            current = pending.pop()
            with os.scandir(current) as scan:
                for entry in scan:
                    mode = _entry_mode(Path(entry.path))
                    if mode is None:
                        continue  # fail closed: never chase an unknown entry
                    if stat.S_ISDIR(mode):
                        pending.append(Path(entry.path))
                        continue
                    if not stat.S_ISREG(mode):
                        continue  # symlinks and specials are not candidates
                    if not entry.name.endswith(".md"):
                        continue
                    if entry.name.startswith(RESERVED_PREFIX) and not include_reserved:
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


def _entry_mode(entry: Path) -> int | None:
    """``lstat`` mode of *entry*, or ``None`` when it cannot be inspected.

    ``lstat`` never follows a link, so a single call classifies the entry. The
    historic ``is_symlink()`` + ``is_dir()``/``is_file()`` pair left a TOCTOU
    window between the two calls: an entry swapped for a link in between was
    traversed out of the repository (#1594).
    """
    try:
        return os.lstat(entry).st_mode
    except OSError:
        return None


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
    mode = _entry_mode(entry)
    if mode is None or not stat.S_ISDIR(mode):
        # Use-time re-check (fail closed, #1594): the entry was classified one
        # level up and must still be a real directory right before it is
        # traversed; a link swapped in between is never followed.
        _warn_once(
            log,
            ("subdir-changed", child_rel),
            f"role discovery skips '{child_rel}': the entry is no longer a "
            "real directory (symlink or vanished)",
        )
        return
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
    rel_source = f"{rel_prefix}/{name}"
    if name.startswith("."):
        return  # dot files/folders: .git, .ipynb_checkpoints, .DS_Store
    mode = _entry_mode(entry)
    if mode is None:
        # Fail closed: an entry whose type is unknown is skipped, never chased.
        _warn_once(
            log,
            ("uninspectable", rel_source),
            f"role discovery skips '{rel_source}': the entry cannot be "
            "inspected (stat failed)",
        )
        return
    if stat.S_ISLNK(mode):
        # One lstat decides the type (#1594): the entry is never re-queried
        # with a following predicate, so a swap cannot turn it into a folder
        # or template. The message names what is skipped, not just "folder".
        _warn_once(
            log,
            ("symlink", rel_source),
            f"role discovery skips symlink '{rel_source}': links are not "
            "followed -- a role template or role folder must be a real entry "
            "inside the repository",
        )
        return
    if stat.S_ISDIR(mode):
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
    if not stat.S_ISREG(mode) or entry.suffix != ".md":
        return
    if name.startswith(RESERVED_PREFIX) and not include_reserved:
        return
    templates.append(
        RoleTemplate(
            path=entry,
            role=entry.stem,
            domain=domain,
            rel_source=rel_source,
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
