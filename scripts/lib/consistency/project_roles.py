"""Project-role consistency checks (#958, spec IC-11).

Ten stable finding IDs (closed list — never rename, CI baselines key on them):

==========================================  =======  ===================================
ID                                          Severity Condition
==========================================  =======  ===================================
``project-role.stem-collision``             ERROR    project stem exists in framework/role-defaults
``project-role.metadata-missing``           ERROR    template file without ``project-roles`` entry
``project-role.template-missing``           ERROR    ``project-roles`` entry without template file
``project-role.invalid-name``               ERROR    key violates ``^[a-z][a-z0-9-]*$``
``project-role.name-mismatch``              ERROR    frontmatter ``name:`` differs from declaration key
``project-role.path-escape``                ERROR    ``template:``/realpath outside ``project_root``
``project-role.based-on-unsupported``       ERROR    ``based-on:`` in a project template (IC-10)
``project-role.project-base-unsupported``   ERROR    ``extends:`` on a project-local file (IC-10)
``project-role.legacy-path``                WARNING  ``.claude/3-project/<role>.md`` (unread)
``project-role.inventory``                  INFO     one line per project role
==========================================  =======  ===================================

The check reads the project root of the call (``--root`` semantics of
``consistency-check.py``). A framework repository without
``.meta-config/agents/`` yields zero findings — no noise against the baseline.
Structural problems are findings; ``ProjectRoleError`` from an unreadable
project-role directory is deliberately not caught (loud abort, traceback —
mirrors ``consistency/discovery.py``).
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..discovery import (
    AGENTS_DIR,
    PROJECT_ROLES_RELPATH,
    iter_project_role_templates,
    iter_role_templates,
    resolve_extends_path,
)
from ..frontmatter import parse_frontmatter_file
from ..project_roles import (
    PROJECT_CONFIG_RELPATH,
    load_project_roles,
    validate_project_roles,
)
from ..role_config import load_roles_config
from .report import Finding, Severity

CHECK_STEM_COLLISION = "project-role.stem-collision"
CHECK_METADATA_MISSING = "project-role.metadata-missing"
CHECK_TEMPLATE_MISSING = "project-role.template-missing"
CHECK_INVALID_NAME = "project-role.invalid-name"
CHECK_NAME_MISMATCH = "project-role.name-mismatch"
CHECK_PATH_ESCAPE = "project-role.path-escape"
CHECK_BASED_ON_UNSUPPORTED = "project-role.based-on-unsupported"
CHECK_PROJECT_BASE_UNSUPPORTED = "project-role.project-base-unsupported"
CHECK_LEGACY_PATH = "project-role.legacy-path"
CHECK_INVENTORY = "project-role.inventory"

#: Closed ID list (IC-11 severity matrix).
CHECK_IDS = (
    CHECK_STEM_COLLISION,
    CHECK_METADATA_MISSING,
    CHECK_TEMPLATE_MISSING,
    CHECK_INVALID_NAME,
    CHECK_NAME_MISMATCH,
    CHECK_PATH_ESCAPE,
    CHECK_BASED_ON_UNSUPPORTED,
    CHECK_PROJECT_BASE_UNSUPPORTED,
    CHECK_LEGACY_PATH,
    CHECK_INVENTORY,
)

_ISSUE_CHECKS = {
    "metadata-missing": CHECK_METADATA_MISSING,
    "template-missing": CHECK_TEMPLATE_MISSING,
    "invalid-name": CHECK_INVALID_NAME,
    "name-mismatch": CHECK_NAME_MISMATCH,
    "path-escape": CHECK_PATH_ESCAPE,
    "legacy-path": CHECK_LEGACY_PATH,
}

_PROJECT_DIR = "3-project"
_LEGACY_DIR = f".claude/{_PROJECT_DIR}"
_EXT_SUFFIX = "-ext"

#: Framework checkout used when the public single-argument call has no
#: consumer submodule layout (``<project>/.agent-meta``) and no combined tree.
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]


def check_project_roles(
    project_root: Path,
    *,
    agent_meta_root: Path | None = None,
) -> list[Finding]:
    """Run all project-role consistency checks against a project root.

    Args:
        project_root: consumer project root (or the framework checkout itself
            under the standalone ``--root`` semantics).
        agent_meta_root: framework checkout holding ``agents/`` and
            ``config/role-defaults.yaml``; passed by ``consistency-check.py``
            when framework and project trees differ.

    Returns:
        Findings for the closed ID list. Empty for the framework repository
        without ``.meta-config/agents/`` (invariant Z6/IC-11).

    Raises:
        ProjectRoleError: project-role directory or template unreadable
            (loud fail-closed abort, never an empty result).
    """
    project = Path(project_root)
    declared = load_project_roles(project)
    roles_dir = project / PROJECT_ROLES_RELPATH
    legacy_dir = project / _LEGACY_DIR

    if not declared and not roles_dir.exists() and not _legacy_files(legacy_dir):
        return []

    framework_root = _resolve_framework_root(project, agent_meta_root)
    templates, issues = iter_project_role_templates(project, declared=declared)

    combined = list(issues)
    seen = {(issue.kind, issue.role) for issue in combined}
    for issue in validate_project_roles(declared, templates):
        key = (issue.kind, issue.role)
        if key not in seen:
            combined.append(issue)
            seen.add(key)

    findings: list[Finding] = []
    template_by_role = {tpl.role: tpl for tpl in templates}
    for issue in combined:
        findings.append(_finding_for_issue(issue, template_by_role))

    # Legacy files that discovery did not already report (e.g. no declaration
    # at all): a `.claude/3-project/<role>.md` without `-ext` is never read.
    reported_legacy = {
        issue.role for issue in combined if issue.kind == "legacy-path"
    }
    for path in _legacy_files(legacy_dir):
        if path.stem in reported_legacy:
            continue
        role = path.stem
        findings.append(
            Finding(
                severity=Severity.WARNING,
                check=CHECK_LEGACY_PATH,
                file=f"{_LEGACY_DIR}/{role}.md",
                message=(
                    f"legacy project role file '{_LEGACY_DIR}/{role}.md' is never "
                    f"read by the sync; declare it as '.meta-config/agents/{role}.md' "
                    f"plus 'project-roles.{role}'"
                ),
                suggestion=(
                    f"move the template to '.meta-config/agents/{role}.md' and add "
                    f"'project-roles.{role}' to {PROJECT_CONFIG_RELPATH}"
                ),
            )
        )

    findings.extend(_composition_findings(templates, framework_root))
    findings.extend(_collision_findings(templates, framework_root))
    findings.extend(_inventory_findings(templates, declared))
    return findings


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _resolve_framework_root(
    project: Path, agent_meta_root: Path | None
) -> Path:
    """Resolve the framework tree holding role-defaults and agents/."""
    if agent_meta_root is not None:
        return Path(agent_meta_root)
    if (project / AGENTS_DIR).is_dir() or _has_role_defaults(project):
        return project
    submodule = project / ".agent-meta"
    if (submodule / AGENTS_DIR).is_dir() or _has_role_defaults(submodule):
        return submodule
    return _FRAMEWORK_ROOT


def _has_role_defaults(root: Path) -> bool:
    return (root / "config" / "role-defaults.yaml").is_file()


def _legacy_files(legacy_dir: Path) -> list[Path]:
    """Non-``-ext`` Markdown files in the legacy ``3-project`` directory."""
    if not legacy_dir.is_dir():
        return []
    return [
        path
        for path in sorted(legacy_dir.glob("*.md"), key=lambda p: p.name)
        if not path.name.startswith("_")
        and not path.stem.endswith(_EXT_SUFFIX)
        and not path.is_symlink()
    ]


def _finding_for_issue(issue: Any, template_by_role: Mapping[str, Any]) -> Finding:
    """Map one ``ProjectRoleIssue`` to its stable finding ID."""
    check = _ISSUE_CHECKS.get(
        issue.kind, f"project-role.{issue.kind}"
    )
    severity = (
        Severity.WARNING if issue.kind == "legacy-path" else Severity.ERROR
    )
    role = issue.role
    if issue.kind == "metadata-missing":
        template = template_by_role.get(role)
        file = (
            template.rel_source if template is not None
            else f"{PROJECT_ROLES_RELPATH}/{role}.md"
        )
    elif issue.kind == "name-mismatch":
        template = template_by_role.get(role)
        file = (
            template.rel_source if template is not None
            else f"{PROJECT_ROLES_RELPATH}/{role}.md"
        )
    elif issue.kind == "legacy-path":
        file = f"{_LEGACY_DIR}/{role}.md"
    else:
        file = PROJECT_CONFIG_RELPATH
    return Finding(
        severity=severity,
        check=check,
        file=file,
        message=issue.detail,
        suggestion=_suggestion_for(issue.kind),
    )


def _suggestion_for(kind: str) -> str:
    if kind == "metadata-missing":
        return (
            "add a matching 'project-roles.<role>' entry with 'short_desc' to "
            f"{PROJECT_CONFIG_RELPATH}"
        )
    if kind == "template-missing":
        return (
            "create the template under '.meta-config/agents/<role>.md' or remove "
            "the 'project-roles' entry"
        )
    if kind == "invalid-name":
        return "use a lowercase kebab-case role id matching ^[a-z][a-z0-9-]*$"
    if kind == "name-mismatch":
        return "align the template frontmatter 'name:' with the 'project-roles' key"
    if kind == "path-escape":
        return (
            "use a project-relative .md path (no absolute path, no '..', no "
            "backslash) inside the project root"
        )
    if kind == "legacy-path":
        return (
            "move the file to '.meta-config/agents/<role>.md' and declare it via "
            "'project-roles'"
        )
    return ""


def _composition_findings(templates: list[Any], framework_root: Path) -> list[Finding]:
    """IC-10: ``based-on:`` and project-local ``extends:`` are unsupported."""
    findings: list[Finding] = []
    for template in templates:
        fm = parse_frontmatter_file(template.path)
        if not fm:
            continue
        if fm.get("based-on"):
            findings.append(
                Finding(
                    severity=Severity.ERROR,
                    check=CHECK_BASED_ON_UNSUPPORTED,
                    file=template.rel_source,
                    message=(
                        f"project role template '{template.rel_source}' declares "
                        f"'based-on: {fm.get('based-on')!r}' — unsupported for "
                        "project roles (platform-pin mechanism; IC-10)"
                    ),
                    suggestion=(
                        "remove 'based-on'; use extends: on a framework role or "
                        "declare the role metadata explicitly"
                    ),
                )
            )
        extends_value = fm.get("extends")
        if extends_value:
            if not _is_framework_extends(framework_root, extends_value):
                findings.append(
                    Finding(
                        severity=Severity.ERROR,
                        check=CHECK_PROJECT_BASE_UNSUPPORTED,
                        file=template.rel_source,
                        message=(
                            f"project role template '{template.rel_source}' extends "
                            f"'{extends_value}', which is not a framework role under "
                            f"'{AGENTS_DIR}/' — project-local bases are unsupported "
                            "(IC-10)"
                        ),
                        suggestion=(
                            "extend a framework role (e.g. '1-generic/developer.md') "
                            "or inline the base content"
                        ),
                    )
                )
    return findings


def _is_framework_extends(framework_root: Path, extends_value: str) -> bool:
    """True when ``extends_value`` resolves to a framework file under agents/."""
    try:
        base = resolve_extends_path(framework_root, extends_value)
    except ValueError:
        return False
    if not base.is_file():
        # A project-local path may still exist under the project root, but it
        # is outside agents/ and therefore unsupported (IC-10).
        return False
    try:
        base.resolve().relative_to((framework_root / AGENTS_DIR).resolve())
    except ValueError:
        return False
    return True


def _framework_role_locations(framework_root: Path) -> dict[str, list[str]]:
    """Map every framework role stem to its framework source path(s)."""
    locations: dict[str, list[str]] = {}

    def _add(role: str, rel_source: str) -> None:
        bucket = locations.setdefault(role, [])
        if rel_source not in bucket:
            bucket.append(rel_source)

    if framework_root.exists():
        for template in iter_role_templates(framework_root):
            _add(template.role, template.rel_source)
    platform_dir = framework_root / AGENTS_DIR / "2-platform"
    if platform_dir.is_dir():
        for path in sorted(platform_dir.glob("*.md"), key=lambda p: p.name):
            if path.name.startswith("_"):
                continue
            _add(path.stem, f"{AGENTS_DIR}/2-platform/{path.name}")
    project_dir = framework_root / AGENTS_DIR / _PROJECT_DIR
    if project_dir.is_dir():
        for path in sorted(project_dir.glob("*.md"), key=lambda p: p.name):
            if path.name.startswith("_"):
                continue
            role = (
                path.stem[: -len(_EXT_SUFFIX)]
                if path.stem.endswith(_EXT_SUFFIX)
                else path.stem
            )
            _add(role, f"{AGENTS_DIR}/{_PROJECT_DIR}/{path.name}")
    if _has_role_defaults(framework_root):
        for role in load_roles_config(framework_root).get("roles", {}):
            _add(str(role), "config/role-defaults.yaml")
    return locations


def _collision_findings(
    templates: list[Any], framework_root: Path
) -> list[Finding]:
    """D3/B2-a: a project stem never overrides a framework role."""
    if not templates:
        return []
    locations = _framework_role_locations(framework_root)
    findings: list[Finding] = []
    for template in templates:
        framework_sources = locations.get(template.role)
        if not framework_sources:
            continue
        joined = ", ".join(sorted(framework_sources))
        findings.append(
            Finding(
                severity=Severity.ERROR,
                check=CHECK_STEM_COLLISION,
                file=template.rel_source,
                message=(
                    f"project role stem '{template.role}' collides with framework "
                    f"role source(s) [{joined}]; project template "
                    f"'{template.rel_source}' is not rendered (project roles are a "
                    "second source, never an override)"
                ),
                suggestion=(
                    "rename the project role so its file stem is globally unique, "
                    "or use an extension (-ext.md) for an existing framework role"
                ),
            )
        )
    return findings


def _inventory_findings(
    templates: list[Any], declared: Mapping[str, Any]
) -> list[Finding]:
    """One INFO line per project role with role, rel_source and enabled."""
    findings: list[Finding] = []
    for template in templates:
        entry = declared.get(template.role)
        enabled = True
        if isinstance(entry, Mapping) and "enabled" in entry:
            enabled = entry.get("enabled") is not False
        findings.append(
            Finding(
                severity=Severity.INFO,
                check=CHECK_INVENTORY,
                file=template.rel_source,
                message=(
                    f"project role '{template.role}': rel_source="
                    f"'{template.rel_source}', enabled={str(enabled).lower()}"
                ),
                suggestion="informational only: project roles are declared per project",
            )
        )
    return findings
