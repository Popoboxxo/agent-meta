"""Config audit: detect inconsistencies between project.yaml, role-defaults and templates.

This module provides a read-only audit routine (:func:`audit_config`). The
matching line-based remediation step (``apply_audit``, disables deprecated
roles in ``.meta-config/project.yaml`` without destroying YAML comments) lives
in :mod:`config_audit_apply` (split out to keep this module under the 600-line
convention) and is re-exported here for backward compatibility.

Design constraints:
    * No external Python dependencies beyond the stdlib + PyYAML (already used
      project-wide). YAML is only *read* via PyYAML — never re-dumped, since
      ``yaml.dump`` discards comments and reorders keys.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .auto_commit import is_report_write_only
from .config_audit_apply import apply_audit  # noqa: F401 -- re-exported, see below
from .config_audit_providers import find_missing_providers
from .config_audit_types import AuditIssue, AuditReport  # noqa: F401 -- re-exported for API compat
from .context_profile import VALID_PROFILES
from .discovery import (
    iter_project_role_templates,
    iter_role_templates,
    resolve_extends_path,
    role_path,
)
from .frontmatter import WRAPPER_TEMPLATES, parse_frontmatter_file
from .io import SyncError, load_yaml_file
from .providers import (
    PROVIDER_CAPABILITIES_YAML,
    load_provider_capabilities,
    load_providers_config,
)
from .project_roles import load_project_roles
from .reflection import load_reflection_pairs, resolve_stage_loop
from .roles import load_roles_config


# Matches a `based-on:` frontmatter value, e.g. ``1-generic/developer.md@3.1.1``
# or its domain-scoped form ``1-generic/knowledge/knowledge-ingestor.md@2.1.0``
# (#820 IC-4). Group "path" is ``<stem>`` or ``<domain>/<stem>``; the stem is
# derived with :func:`_stem_of`. The flat form matches byte-identically to the
# pre-#820 pattern, so every existing pin keeps its meaning.
_BASED_ON_RE = re.compile(
    r"^1-generic/(?P<path>(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9_-]+)\.md@(?P<version>[\w.\-]+)$"
)

# Leading integer run of a semver-ish string, e.g. "4" from "4.0.1" or
# "3.1.1-beta.2". Non-numeric/missing major segments return None.
_MAJOR_VERSION_RE = re.compile(r"^(\d+)")

# Extracts the content of a `<persona>...</persona>` block (DOTALL so the
# persona's mission statement can span multiple lines).
_PERSONA_BLOCK_RE = re.compile(r"<persona>(.*?)</persona>", re.S)

# Tools that grant write access to the filesystem. A role whose persona
# explicitly declares itself "read-only" must not carry either (issue #575).
_WRITE_TOOLS = frozenset({"Write", "Edit"})

# Matches a line that consists of *nothing but* an XML-ish tag, e.g.
# ``<persona>`` or ``</output_contract>``. Deliberately anchored to the full
# (stripped) line rather than scanning free text -- templates frequently
# mention tag names inline in prose (`` `<context>` ``) or use tag-shaped
# placeholders inside fenced output examples (``<list>``, ``<role>``), and a
# substring scan would misreport those as real structural tags (issue #567).
_STANDALONE_TAG_RE = re.compile(r"^(</?)([A-Za-z][A-Za-z0-9_-]*)>$")


# AuditIssue/AuditReport now live in the config_audit_types leaf module
# (Issue #478) and are re-exported above for API compatibility — tests and
# callers import them from this module.

#: Single source for the report layout: ``(category, title, severity tag)``.
#: :func:`format_report` and :func:`report_to_dict` both derive from this
#: table, so a new category cannot drift between console and JSON output.
#: Every tag is exactly seven characters wide (``[WARN] `` / ``[ERROR] `` /
#: ``[INFO] ``) so the finding columns stay aligned.
_AUDIT_CATEGORY_TABLE: tuple[tuple[str, str, str], ...] = (
    ("deprecated_roles", "Deprecated Roles [auto-fixable with --apply]", "[WARN] "),
    ("roles_without_template", "Roles Without Template", "[ERROR] "),
    ("project_role_without_metadata", "Project Role Templates Without Metadata", "[ERROR] "),
    ("project_role_metadata_without_template", "Project Role Metadata Without Template", "[ERROR] "),
    ("context-profile.invalid", "Invalid Context Profile (full|compact)", "[ERROR] "),
    ("templates_without_default", "Templates Without Role-Default", "[INFO] "),
    ("role_defaults_without_template", "Role-Default Entries Without Template (framework drift)", "[WARN] "),
    ("orphaned_pipelines", "Orphaned Pipeline References", "[WARN] "),
    ("reflection_pairs_unreadable", "Reflection Pairs Unreadable (pipeline role refs incomplete)", "[WARN] "),
    ("stale_platform_overrides", "Stale Platform Overrides (based-on drift)", "[WARN] "),
    ("based-on.unresolved", "Unresolved based-on Pins (missing template)", "[WARN] "),
    ("based-on.invalid", "Invalid based-on Pins (unparseable value)", "[WARN] "),
    ("unpaired_closing_tags", "Unpaired Closing Tags", "[ERROR] "),
    ("tool_privilege_mismatch", "Tool-Privilege Mismatches (read-only vs. Write/Edit)", "[WARN] "),
    ("provider_registry_completeness", "Provider Registry Completeness (missing from a known enumeration)", "[WARN] "),
)


def _stem_of(match: re.Match) -> str:
    """Return the generic template stem of a ``based-on`` match.

    ``path`` is ``<stem>`` or ``<domain>/<stem>``; the role identity is the
    file stem, so the domain prefix is dropped (IC-3/#820).
    """
    return match.group("path").rsplit("/", 1)[-1]


def _template_path_for_role(
    agent_meta_root: Path,
    role: str,
    *,
    project_root: Path | None = None,
    project_roles: Mapping[str, Any] | None = None,
) -> Path:
    """Return the expected template path for a role name.

    Resolution goes through :func:`discovery.role_path` first so a domain-scoped
    role (``knowledge/knowledge-ingestor``) resolves to
    ``agents/1-generic/<domain>/<role>.md`` instead of being reported as
    "no template" (#820 IC-8). When no framework template resolves and a
    ``project_root`` is supplied, a discovered project-local role template
    (``.meta-config/agents/<role>.md`` or its ``template:`` override, #958
    IC-8) is returned next. Without ``project_root`` the behaviour is exactly
    the historic framework-only lookup. When nothing resolves, the candidate
    path the caller asked for is returned for the ``.exists()`` check and the
    finding detail (unchanged behaviour for flat, unknown role names).
    """
    try:
        found = role_path(agent_meta_root, role)
    except ValueError:
        # Not a valid role id (e.g. legacy free-form entry): keep the historic
        # flat candidate instead of failing the whole audit.
        found = None
    if found is not None:
        return found
    if project_root is not None:
        project_template = _project_template_for_role(
            project_root, role, project_roles
        )
        if project_template is not None:
            return project_template
    domain, _, stem = role.rpartition("/")
    generic_dir = agent_meta_root / "agents" / "1-generic"
    if domain:
        return generic_dir / domain / f"{stem}.md"
    return generic_dir / f"{stem}.md"


def _project_template_for_role(
    project_root: Path,
    role: str,
    project_roles: Mapping[str, Any] | None,
) -> Path | None:
    """Return the discovered project role template path for ``role``, if any."""
    declared = (
        load_project_roles(project_root)
        if project_roles is None
        else project_roles
    )
    if not isinstance(declared, Mapping):
        declared = {}
    templates, _issues = iter_project_role_templates(
        project_root, declared=declared
    )
    for template in templates:
        if template.role == role:
            return template.path
    return None


def _project_root_for_config(project_config_path: Path) -> Path:
    """Mirror the CLI project-root resolution for ``.meta-config/project.yaml``."""
    config_path = Path(project_config_path).resolve()
    if config_path.parent.name == ".meta-config":
        return config_path.parent.parent
    return config_path.parent


# WRAPPER_TEMPLATES (generic templates intentionally never instantiated as a
# standalone role -- e.g. provider-expert, the base for the 2-platform
# *-expert overrides) is defined once in frontmatter.py, the cycle-free
# discovery layer, and imported above for the template-role checks below.
# Flagging wrappers under "templates_without_default" on every --audit-config
# run is a known false positive, not a gap to fix (audit #415).


def _is_role_template(path: Path) -> bool:
    """True for generic templates that represent an actual role.

    Underscore-prefixed files (``_skill-wrapper.md``, ``_wf-*.md``) are partials
    or workflow includes, not standalone roles. Files in WRAPPER_TEMPLATES are
    real files but intentionally have no role-defaults entry of their own.
    """
    return (
        path.suffix == ".md"
        and not path.name.startswith("_")
        and path.stem not in WRAPPER_TEMPLATES
    )


def _collect_based_on_roles(agent_meta_root: Path) -> set[str]:
    """Return roles generated via ``based-on`` from a 2-platform override.

    Thin local wrapper that defers to :func:`crossrefs.get_based_on_role_names`
    (DRY — the cross-reference scanner is the single source of truth for the
    ``based-on:`` multi-instance pattern). The import is local because the
    consistency package would otherwise pull in heavier transitive deps that
    config_audit does not need.

    Returns an empty set when the consistency module is unavailable so callers
    can treat the result as "no exclusions" without special-casing imports.
    """
    try:
        from .consistency.crossrefs import get_based_on_role_names
    except ImportError:
        return set()
    return get_based_on_role_names(agent_meta_root)


def _major_version(version: object) -> int | None:
    """Extract the leading major-version integer from a version string.

    Returns None when ``version`` has no parseable leading integer (e.g. an
    empty string or a non-numeric placeholder) so callers can skip comparison
    instead of crashing.
    """
    match = _MAJOR_VERSION_RE.match(str(version).strip())
    return int(match.group(1)) if match else None


def _collect_platform_overrides(agent_meta_root: Path) -> list[Path]:
    """Return all 2-platform override templates (underscore partials excluded)."""
    platform_dir = agent_meta_root / "agents" / "2-platform"
    if not platform_dir.is_dir():
        return []
    return sorted(p for p in platform_dir.glob("*.md") if not p.name.startswith("_"))


def _find_unpaired_closing_tags(text: str) -> list[str]:
    """Return tag names with a standalone closing line but no matching open.

    Only counts lines that are *exactly* a tag (see :data:`_STANDALONE_TAG_RE`)
    so free-text mentions or placeholder examples never trigger a false
    positive -- only a genuine orphaned closing tag (open count 0, close
    count >= 1) is reported. This is one-directional by design: an unclosed
    *opening* tag (e.g. a template placeholder like ``<list>``) is not this
    check's concern (issue #567). Takes the already-read file *text* so the
    audit does not read every template once per check.
    """
    opens: Counter = Counter()
    closes: Counter = Counter()
    for line in text.splitlines():
        match = _STANDALONE_TAG_RE.match(line.strip())
        if not match:
            continue
        slash, name = match.groups()
        if slash == "</":
            closes[name] += 1
        else:
            opens[name] += 1
    return sorted(name for name, count in closes.items() if count > opens.get(name, 0))


def _find_tool_privilege_mismatch(path: Path, agent_meta_root: Path,
                                  text: str) -> str | None:
    """Return a mismatch message when a role declares itself read-only but
    carries a write-capable tool (``Write``/``Edit``).

    Scoped to the ``<persona>`` block only (not the whole file) -- "read-only"
    shows up in many templates as a description of an *external* concept
    (e.g. a CLI's read-only mode) rather than a claim about the agent's own
    tool access; only the persona's self-description is authoritative here
    (issue #575, decision: keep `Bash` on `validator`/`code-reviewer` per the
    established "(read-only)" tools-bullet annotation convention -- this
    check targets the stronger Write/Edit signal instead).

    *text* is the already-read file content (one read per template per audit).
    """
    match = _PERSONA_BLOCK_RE.search(text)
    if not match or not re.search(r"read-only", match.group(1), re.IGNORECASE):
        return None
    tools = parse_frontmatter_file(path).get("tools") or []
    if not isinstance(tools, list):
        return None
    offending = sorted(_WRITE_TOOLS.intersection(tools))
    # Narrow, data-driven exemption: `report_write_only` roles (role-defaults).
    if offending and is_report_write_only(path.stem, agent_meta_root):
        return None
    if not offending:
        return None
    return (
        f"declares itself read-only in <persona> but has write-capable "
        f"tool(s): {', '.join(offending)}"
    )


def _collect_template_files(agent_meta_root: Path) -> list[Path]:
    """Return all agent template Markdown files (1-generic + 2-platform).

    The 1-generic part comes from :func:`discovery.iter_role_templates` — the
    single discovery source — so domain-scoped templates
    (``1-generic/<domain>/<role>.md``) are scanned instead of being invisible
    to the integrity checks (#820 IC-8). ``include_reserved=True`` preserves
    the historic scope: ``_``-prefixed partials were always scanned here.
    """
    files = [
        template.path
        for template in iter_role_templates(agent_meta_root, include_reserved=True)
    ]
    # 2-platform stays a flat glob: overrides are never domain-scoped.
    platform_files = sorted((agent_meta_root / "agents" / "2-platform").glob("*.md"))
    return files + platform_files


def _collect_pipeline_role_refs(config: dict, reflection_pairs: list | None = None) -> set[str]:
    """Return every role referenced by a quality pipeline.

    Handles both the project-override shape (``quality-pipelines.overrides``)
    and a fully-specified ``quality_pipelines`` block. Nested ``loop``,
    ``parallel_group`` and ``plan-driven`` agent references are included. ``loop_ref`` stages are
    resolved against ``reflection_pairs`` so the generator/critic of the
    referenced pair are not lost (spec §Revision v6 A.3).
    """
    refs: set[str] = set()
    pairs = reflection_pairs or []

    def _walk(node: object) -> None:
        if isinstance(node, dict):
            agent = node.get("agent")
            if isinstance(agent, str) and agent:
                refs.add(agent)
            if node.get("loop_ref"):
                resolved = resolve_stage_loop(node, pairs)
                for key in ("generator", "critic"):
                    val = resolved.get(key)
                    if isinstance(val, str) and val:
                        refs.add(val)
            for key in ("generator", "critic", "fallback_agent"):
                val = node.get(key)
                if isinstance(val, str) and val:
                    refs.add(val)
            allowed = node.get("allowed_agents")
            if isinstance(allowed, list):
                refs.update(val for val in allowed if isinstance(val, str) and val)
            for value in node.values():
                _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    for key in ("quality_pipelines", "quality-pipelines"):
        block = config.get(key)
        if block:
            _walk(block)
    return refs


def audit_config(agent_meta_root: Path, project_config_path: Path) -> AuditReport:
    """Audit a project config against agent templates and role defaults.

    Detected categories:
        * ``roles_without_template`` (error): a role listed in project.yaml has
          no ``agents/1-generic/<role>.md`` template and no project-role
          template (``.meta-config/agents/<role>.md``, #958 IC-8).
        * ``project_role_without_metadata`` (error): a project role template
          exists under ``.meta-config/agents/`` without a matching
          ``project-roles`` entry (#958 IC-8).
        * ``project_role_metadata_without_template`` (error): a
          ``project-roles`` entry has no matching project role template
          (#958 IC-8).
        * ``templates_without_default`` (info): a generic role template has no
          entry in ``config/role-defaults.yaml`` (underscore files ignored).
        * ``role_defaults_without_template`` (warning): a role entry in
          ``config/role-defaults.yaml`` has no matching 1-generic template and
          is not generated via a 2-platform ``based-on:`` override
          (framework-level drift, issue #736).
        * ``deprecated_roles`` (warning): a listed role points to a template
          whose frontmatter has ``deprecated: true``.
        * ``orphaned_pipelines`` (warning): a quality pipeline references a role
          that is not part of the project's ``roles`` list.
        * ``reflection_pairs_unreadable`` (warning): ``role-defaults.yaml``
          could not be read, so ``loop_ref`` stages cannot be resolved and the
          orphaned-pipeline check above is incomplete.
        * ``stale_platform_overrides`` (warning): a 2-platform override's
          ``based-on: "1-generic/[<domain>/]<role>.md@<version>"`` pin has
          fallen 1+ major versions behind the current generic template
          (issue #560).
        * ``based-on.unresolved`` (warning): a syntactically valid ``based-on:``
          pin names a generic template that does not exist (#820 IC-4) — e.g.
          a renamed base or a domain subpath with no file behind it.
        * ``based-on.invalid`` (warning): a ``based-on:`` value matches none of
          the accepted pin forms (#820 IC-4), e.g. no ``1-generic/`` prefix or
          no ``@<version>``.
        * ``unpaired_closing_tags`` (error): a template has a standalone
          closing tag (e.g. ``</output>``) with no matching opening tag
          anywhere in the file (issue #567).
        * ``tool_privilege_mismatch`` (warning): a role's ``<persona>``
          declares itself read-only but its frontmatter ``tools:`` list
          grants ``Write``/``Edit`` access (issue #575).
        * ``provider_registry_completeness`` (warning): a provider registered
          in ``config/ai-providers.yaml`` is missing from a known
          provider-keyed Python enumeration in ``scripts/`` (issue #625).
        * ``context-profile.invalid`` (error): ``context-profile`` (top level
          or ``provider-overrides.<P>.context-profile``) carries a value
          outside the ``full``/``compact`` enum (IC-01). The sync path aborts
          on these for active providers; the audit also covers inactive
          providers, which the sync never resolves.

    Args:
        agent_meta_root: Repository root containing ``agents/`` and ``config/``.
        project_config_path: Path to ``.meta-config/project.yaml``.

    Returns:
        An :class:`AuditReport` with all discovered issues.
    """
    report = AuditReport()
    # Canonical single-file loader (Issue #479), fail-closed: raises SyncError
    # (with file + location) on malformed YAML / missing PyYAML instead of the
    # former _read_yaml's RuntimeError; missing file still yields {}.
    config = load_yaml_file(project_config_path, on_error="raise", default={})

    project_roles = config.get("roles", [])
    if not isinstance(project_roles, list):
        project_roles = []
    project_roles_set = set(project_roles)

    # Project-local role source (#958, IC-8): derive the project root the same
    # way the CLI does, so a project role template suppresses the historic
    # "no generic template" error and the two one-sided declaration defects
    # surface as audit categories. Without project roles both lists are empty
    # and the report stays byte-identical to the framework-only audit.
    config_project_root = _project_root_for_config(project_config_path)
    declared_project_roles = load_project_roles(config_project_root)
    project_roles_set |= {
        key for key in declared_project_roles if isinstance(key, str)
    }
    _project_templates, project_role_issues = iter_project_role_templates(
        config_project_root, declared=declared_project_roles
    )  # noqa: F841

    role_defaults = set(load_roles_config(agent_meta_root)["roles"].keys())

    # Roles produced by a 2-platform override via ``based-on:`` (e.g. the five
    # provider-expert instances). They have no own 1-generic template by design
    # and must not be reported as "roles_without_template".
    based_on_roles = _collect_based_on_roles(agent_meta_root)

    # --- 1. roles_without_template + 3. deprecated_roles -------------------
    for role in project_roles:
        if not isinstance(role, str):
            continue
        template = _template_path_for_role(
            agent_meta_root,
            role,
            project_root=config_project_root,
            project_roles=declared_project_roles,
        )
        if not template.exists():
            if role in based_on_roles:
                # Generated via based-on from a 2-platform override — not a
                # missing template.
                continue
            report.add(
                category="roles_without_template",
                severity="error",
                role=role,
                message=f"Role '{role}' has no generic template",
                detail=str(template),
            )
            continue
        frontmatter = parse_frontmatter_file(template)
        if frontmatter.get("deprecated") is True:
            report.add(
                category="deprecated_roles",
                severity="warning",
                role=role,
                message=f"Role '{role}' points to a deprecated template",
                detail=str(template),
            )

    # --- 1b. project-role one-sided declarations (#958, IC-8) ---------------
    # Only the two pairing defects become audit categories; the remaining
    # project-role findings (name mismatch, path escape, legacy path, ...)
    # belong to scripts/lib/consistency/project_roles.py (IC-11).
    for issue in project_role_issues:
        if issue.kind == "metadata-missing":
            category = "project_role_without_metadata"
        elif issue.kind == "template-missing":
            category = "project_role_metadata_without_template"
        else:
            continue
        report.add(
            category=category,
            severity="error",
            role=issue.role or "",
            message=issue.detail,
            detail=str(project_config_path),
        )

    # --- 2. templates_without_default --------------------------------------
    # Inventory via the discovery helper, so domain-scoped templates are seen
    # (#820 IC-8). Reserved partials are already filtered at depth 0; the
    # _is_role_template guard still keeps the WRAPPER_TEMPLATES exemption.
    role_templates = list(iter_role_templates(agent_meta_root))
    for template in role_templates:
        if not _is_role_template(template.path):
            continue
        if template.role not in role_defaults:
            report.add(
                category="templates_without_default",
                severity="info",
                role=template.role,
                message=(
                    f"Template '{template.role}' has no entry in role-defaults.yaml"
                ),
                detail=str(template.path),
            )

    # --- 2b. role_defaults_without_template (framework-level drift, #736) ---
    # Reverse of templates_without_default: a role-defaults.yaml entry that
    # resolves to neither a 1-generic template nor a role produced by a
    # 2-platform `based-on:` override. Without this, --audit-config only ever
    # checked the current project's `roles:` list and stayed blind to
    # framework-level drift (e.g. a role entry whose template was renamed or
    # deleted). The WRAPPER_TEMPLATES exemption is honoured symmetrically:
    # wrappers are templates without a role entry, so they never appear in
    # role-defaults and cannot produce a false positive here.
    generic_role_stems = {
        t.role for t in role_templates if _is_role_template(t.path)
    }
    for role_name in sorted(role_defaults):
        if role_name in generic_role_stems:
            continue
        if role_name in based_on_roles:
            continue
        if role_name in WRAPPER_TEMPLATES:
            continue
        report.add(
            category="role_defaults_without_template",
            severity="warning",
            role=role_name,
            message=(
                f"Role '{role_name}' has no 1-generic template and is not "
                f"generated via a 2-platform based-on override"
            ),
            detail=str(_template_path_for_role(agent_meta_root, role_name)),
        )

    # --- 4. orphaned_pipelines ---------------------------------------------
    try:
        reflection_pairs = load_reflection_pairs(str(agent_meta_root / "config"))
    except (SyncError, OSError) as exc:
        # Unreadable role-defaults must not silently produce incomplete
        # pipeline role references (loop_ref stages would lose their
        # generator/critic) -- surface it as an audit finding instead.
        reflection_pairs = []
        report.add(
            category="reflection_pairs_unreadable",
            severity="warning",
            role="",
            message=f"reflection pairs could not be loaded: {exc}",
            detail=str(agent_meta_root / "config" / "role-defaults.yaml"),
        )
    pipeline_refs = _collect_pipeline_role_refs(config, reflection_pairs)
    for ref in sorted(pipeline_refs):
        if project_roles_set and ref not in project_roles_set:
            report.add(
                category="orphaned_pipelines",
                severity="warning",
                role=ref,
                message=(
                    f"Pipeline references role '{ref}' not in project roles list"
                ),
            )

    # --- 5. stale_platform_overrides ----------------------------------------
    # Full-replacement 2-platform overrides pin the generic template they were
    # copied from via `based-on: "1-generic/<domain>/<role>.md@<version>"`.
    # Unlike the `extends:`+`patches:` composition style, a full-replacement
    # override does not automatically inherit changes to its generic base —
    # including security-relevant workflow steps added later (issue #560).
    # Flag any override whose pinned major version has fallen 1+ major versions
    # behind the current generic template so the drift becomes visible instead
    # of silently accumulating.
    #
    # A pin that resolves to no file is a finding too (#820 IC-4): silently
    # skipping it hid typos, stale renames and domain-scoped pins from the
    # audit. Both new categories are WARNING — a pin is not a role defect.
    for override in _collect_platform_overrides(agent_meta_root):
        frontmatter = parse_frontmatter_file(override)
        based_on = frontmatter.get("based-on", "")
        if not isinstance(based_on, str) or not based_on:
            continue
        match = _BASED_ON_RE.match(based_on)
        if not match:
            report.add(
                category="based-on.invalid",
                severity="warning",
                role=override.stem,
                message=(
                    f"Override '{override.name}' has a malformed based-on pin "
                    f"'{based_on}': expected "
                    f"'1-generic/[<domain>/]<role>.md@<version>'"
                ),
                detail=str(override),
            )
            continue
        pin_path = match.group("path")
        generic_stem = _stem_of(match)
        pinned_version = match.group("version")

        generic_template = resolve_extends_path(
            agent_meta_root, f"1-generic/{pin_path}.md"
        )
        if not generic_template.is_file():
            report.add(
                category="based-on.unresolved",
                severity="warning",
                role=override.stem,
                message=(
                    f"Override '{override.name}' pins based-on '{based_on}', "
                    f"but base role '{generic_stem}' has no template at "
                    f"'{generic_template}'"
                ),
                detail=str(generic_template),
            )
            continue
        current_version = parse_frontmatter_file(generic_template).get("version")
        if not current_version:
            continue

        pinned_major = _major_version(pinned_version)
        current_major = _major_version(current_version)
        if pinned_major is None or current_major is None:
            continue

        major_diff = current_major - pinned_major
        if major_diff >= 1:
            report.add(
                category="stale_platform_overrides",
                severity="warning",
                role=override.stem,
                message=(
                    f"Override '{override.name}' is based-on "
                    f"{pin_path}.md@{pinned_version}, but the generic "
                    f"template is now at @{current_version} "
                    f"({major_diff} major version(s) behind)"
                ),
                detail=str(override),
            )

    # --- 6. unpaired_closing_tags -------------------------------------------
    # Copy-paste artifacts (a trailing `</output>` with no `<output>` anywhere
    # in the file) silently ship broken structural markup into every synced
    # project (issue #567). Scoped to 1-generic + 2-platform since those are
    # the only template layers maintained in this repo.
    # Discover once and read each template once for both template checks below.
    template_files = _collect_template_files(agent_meta_root)
    template_texts = {
        template: template.read_text(encoding="utf-8") for template in template_files
    }
    for template in template_files:
        for tag in _find_unpaired_closing_tags(template_texts[template]):
            report.add(
                category="unpaired_closing_tags",
                severity="error",
                role=template.stem,
                message=(
                    f"Template '{template.name}' has an unpaired closing "
                    f"tag </{tag}> with no matching <{tag}>"
                ),
                detail=str(template),
            )

    # --- 7. tool_privilege_mismatch -----------------------------------------
    # Least-privilege drift: a role whose persona explicitly claims to be
    # read-only must not silently gain Write/Edit access via a copy-pasted
    # tools list (issue #575).
    for template in template_files:
        message = _find_tool_privilege_mismatch(
            template, agent_meta_root, template_texts[template])
        if message:
            report.add(
                category="tool_privilege_mismatch",
                severity="warning",
                role=template.stem,
                message=f"Template '{template.name}' {message}",
                detail=str(template),
            )

    # --- 8. provider_registry_completeness (issue #625) ---------------------
    # WARN only: a provider can be legitimately excluded from a touchpoint;
    # see config_audit_providers.py for the check itself and its rationale.
    registered_providers = set(load_providers_config(agent_meta_root).keys())
    for touchpoint, provider in find_missing_providers(agent_meta_root, registered_providers):
        report.add(
            category="provider_registry_completeness",
            severity="warning",
            role=provider,
            message=f"Provider '{provider}' is missing from {touchpoint.description}",
            detail=touchpoint.file,
        )

    # --- 8b. commands capability completeness (issue #735) ------------------
    # Every registered provider MUST declare an explicit `commands: true|false`
    # in config/provider-capabilities.yaml: scripts/lib/commands.py gates the
    # whole commands path on it, and an absent key used to fall through to a
    # silent `return` (5/9 providers received zero commands with no signal).
    # Skipped when the registry file is absent (minimal audit fixtures).
    if (agent_meta_root / PROVIDER_CAPABILITIES_YAML).is_file():
        provider_caps = load_provider_capabilities(agent_meta_root)
        for provider in sorted(registered_providers):
            if "commands" not in provider_caps.get(provider, {}):
                report.add(
                    category="provider_registry_completeness",
                    severity="warning",
                    role=provider,
                    message=(
                        f"Provider '{provider}' has no explicit 'commands' capability "
                        f"in {PROVIDER_CAPABILITIES_YAML} (issue #735) — commands "
                        "sync silently falls back to unsupported"
                    ),
                    detail=PROVIDER_CAPABILITIES_YAML,
                )

    # --- 9. context-profile.invalid (IC-01) ---------------------------------
    # Out-of-enum context-profile values (top level or per provider override).
    # The sync path aborts these as `context-profile.invalid` for *active*
    # providers only; the audit reports all of them so the error stays visible
    # via --validate / --audit-config / the admin config-audit API, including
    # for providers the sync never resolves.
    def _flag_invalid_profile(role: str, location: str, value: object) -> None:
        if value is None or value in VALID_PROFILES:
            return
        report.add(
            category="context-profile.invalid",
            severity="error",
            role=role,
            message=(
                f"{location}: invalid value {value!r} "
                f"(allowed: {', '.join(VALID_PROFILES)})"
            ),
            detail=str(project_config_path),
        )

    _flag_invalid_profile("", "context-profile", config.get("context-profile"))
    _overrides = config.get("provider-overrides")
    if isinstance(_overrides, dict):
        for _provider, _entry in sorted(_overrides.items()):
            if isinstance(_entry, dict):
                _flag_invalid_profile(
                    _provider,
                    f"provider-overrides.{_provider}.context-profile",
                    _entry.get("context-profile"),
                )

    return report


def format_report(report: AuditReport) -> str:
    """Render an :class:`AuditReport` as a human-readable console block.

    Findings are grouped by category in stable order and prefixed with a short
    severity tag. Empty reports return a single ``ok`` line so callers can print
    the result unconditionally.
    """
    if not report.has_issues:
        return "Config audit: no issues found."

    lines: list[str] = ["Config Audit Report", "=" * 40]

    for category, title, tag in _AUDIT_CATEGORY_TABLE:
        issues = report.by_category(category)
        if not issues:
            continue
        lines.append(f"\n{tag} {title} ({len(issues)}):")
        for issue in issues:
            lines.append(f"  - {issue.role or '-'}: {issue.message}")
            if issue.detail and issue.detail != issue.message:
                lines.append(f"      ({issue.detail})")

    lines.append(f"\nTotal: {len(report.issues)} issue(s) found.")
    return "\n".join(lines)


def report_to_dict(report: AuditReport) -> dict:
    """Return a JSON-serialisable dict grouping all issues by category.

    Intended for the admin-server REST endpoint (``GET /api/config-audit``).
    """
    categories = tuple(category for category, _title, _tag in _AUDIT_CATEGORY_TABLE)
    grouped: dict[str, list[dict]] = {c: [] for c in categories}
    for issue in report.issues:
        grouped.setdefault(issue.category, []).append({
            "category": issue.category,
            "severity": issue.severity,
            "role": issue.role,
            "message": issue.message,
            "detail": issue.detail,
        })
    return {
        "has_issues": report.has_issues,
        "total": len(report.issues),
        "categories": grouped,
    }


# apply_audit() lives in config_audit_apply.py, re-exported via the import above.
