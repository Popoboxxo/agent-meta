"""Project-local role declarations (#958, IC-3): loader and pure validation.

Two validation sites exist on purpose (D5): the JSON schema validates the
``project-roles:`` *block* (when ``jsonschema`` is installed — otherwise the
warning path applies), and this module validates the *role list* hard before
any rendering. Both check the same rules, so they never contradict each other.

No filesystem writes happen here: the loader only reads
``.meta-config/project.yaml`` through the central YAML loader (ADR 0001),
and ``validate_project_roles`` is a pure function of its inputs.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .discovery import (
    PROJECT_ROLE_KEY_RE,
    ProjectRoleIssue,
    ProjectRoleTemplate,
    project_role_frontmatter_name,
)
from .io import SyncError, load_yaml_file

#: Root key holding project-local role declarations in ``project.yaml``.
PROJECT_ROLES_KEY = "project-roles"

#: Project-relative location of the consumer project config.
PROJECT_CONFIG_RELPATH = ".meta-config/project.yaml"

#: Same pattern as ``config/project-config.schema.json`` ``projectRule.source``:
#: project-relative ``.md`` path, no absolute path, no ``..``/``.`` segment,
#: no backslash.
_PROJECT_TEMPLATE_RE = re.compile(
    r"^(?!/)(?!.*//)(?!.*\\)(?!.*(?:^|/)\.{1,2}/).+\.md$"
)

#: Allowed keys of one ``project-roles`` entry (``additionalProperties: false``).
_ALLOWED_FIELDS = frozenset({
    "model",
    "memory",
    "permission_mode",
    "workflow_tier",
    "description",
    "short_desc",
    "enabled",
    "template",
    "routing",
    "routing_patterns",
    "handoff",
})


def load_project_roles(project_root: Path) -> dict[str, dict]:
    """Load ``.meta-config/project.yaml:project-roles`` for a project.

    Missing file or missing key ⇒ ``{}`` (no-op, invariant Z6). Malformed YAML
    or a non-mapping ``project-roles`` block ⇒ ``SyncError`` (fail-closed,
    mirroring ``config_audit.load_yaml_file(on_error="raise")``).

    Args:
        project_root: consumer project root.

    Returns:
        The raw declaration mapping ``{role: entry}`` (never mutated later).

    Raises:
        SyncError: unreadable/malformed project config or a structurally
            invalid ``project-roles`` block.
    """
    path = Path(project_root) / PROJECT_CONFIG_RELPATH
    data = load_yaml_file(path, on_error="raise", default={})
    if not isinstance(data, Mapping):
        raise SyncError(
            f"project config '{path}' must be a mapping, got {type(data).__name__}"
        )
    declared = data.get(PROJECT_ROLES_KEY)
    if declared is None:
        return {}
    if not isinstance(declared, Mapping):
        raise SyncError(
            f"'{path}': '{PROJECT_ROLES_KEY}' must be a mapping of role → metadata, "
            f"got {type(declared).__name__}"
        )
    return {str(key): value for key, value in declared.items()}


def validate_project_roles(
    declared: Mapping[str, Any],
    templates: Sequence[ProjectRoleTemplate],
) -> list[ProjectRoleIssue]:
    """Validate the ``project-roles`` declaration against the templates.

    Pure function (no writes). Raises ``SyncError`` for structural defects
    that cannot be expressed as a one-sided issue (non-mapping entry, unknown
    entry key, missing/empty ``short_desc``, non-boolean ``enabled``). Returns
    ``ProjectRoleIssue`` entries for the same ``kind`` values IC-1 uses:
    ``invalid-name``, ``path-escape``, ``template-missing``,
    ``metadata-missing`` and ``name-mismatch`` — every detail names both
    sides.

    Args:
        declared: the ``project-roles`` mapping.
        templates: templates discovered by ``iter_project_role_templates``.

    Returns:
        Issues sorted by ``(kind, role, detail)``.

    Raises:
        SyncError: structural defect in a declaration entry.
    """
    if not isinstance(declared, Mapping):
        raise SyncError(
            f"'{PROJECT_ROLES_KEY}' must be a mapping of role → metadata, "
            f"got {type(declared).__name__}"
        )

    issues: list[ProjectRoleIssue] = []
    template_list = list(templates)
    template_by_role = {tpl.role: tpl for tpl in template_list}
    valid_keys: set[str] = set()

    for key in sorted(declared, key=str):
        entry = declared[key]
        if not isinstance(key, str) or not PROJECT_ROLE_KEY_RE.fullmatch(key):
            issues.append(
                ProjectRoleIssue(
                    kind="invalid-name",
                    role=key if isinstance(key, str) else None,
                    detail=(
                        f"project-roles entry {key!r} does not match "
                        f"{PROJECT_ROLE_KEY_RE.pattern!r}; expected a lowercase kebab "
                        "role id"
                    ),
                )
            )
            continue
        valid_keys.add(key)
        if not isinstance(entry, Mapping):
            raise SyncError(
                f"project-roles.{key} must be a mapping, got {type(entry).__name__}"
            )
        unknown = sorted(set(entry) - _ALLOWED_FIELDS, key=str)
        if unknown:
            raise SyncError(
                f"project-roles.{key}: unknown field(s) {', '.join(unknown)} "
                f"(allowed: {', '.join(sorted(_ALLOWED_FIELDS))})"
            )
        short_desc = entry.get("short_desc")
        if not isinstance(short_desc, str) or not short_desc.strip():
            raise SyncError(
                f"project-roles.{key}: required field 'short_desc' must be a "
                f"non-empty string, got {short_desc!r}"
            )
        if "enabled" in entry and not isinstance(entry["enabled"], bool):
            raise SyncError(
                f"project-roles.{key}.enabled must be a boolean, got "
                f"{entry['enabled']!r} ({type(entry['enabled']).__name__})"
            )

        template_value = entry.get("template")
        if template_value is not None:
            if not isinstance(template_value, str) or not _PROJECT_TEMPLATE_RE.fullmatch(
                template_value
            ):
                issues.append(
                    ProjectRoleIssue(
                        kind="path-escape",
                        role=key,
                        detail=(
                            f"project-roles.{key}.template {template_value!r} is not a "
                            "project-relative .md path (no absolute path, no '..', "
                            "no backslash)"
                        ),
                    )
                )
                continue

        template = template_by_role.get(key)
        if template is None:
            default = f".meta-config/agents/{key}.md"
            described = (
                f"template '{template_value}'" if isinstance(template_value, str)
                else f"'{default}'"
            )
            issues.append(
                ProjectRoleIssue(
                    kind="template-missing",
                    role=key,
                    detail=(
                        f"project-roles declares '{key}' with {described}, but no "
                        "matching template was discovered"
                    ),
                )
            )
            continue

        # Identity re-check (fail-closed): the frontmatter ``name:`` must equal
        # the declaration key (R7).
        frontmatter_name = project_role_frontmatter_name(template.path)
        if frontmatter_name is not None and frontmatter_name != key:
            issues.append(
                ProjectRoleIssue(
                    kind="name-mismatch",
                    role=key,
                    detail=(
                        f"project role template '{template.rel_source}' declares "
                        f"name: {frontmatter_name!r}, but 'project-roles.{key}' is "
                        "the key"
                    ),
                )
            )

    for template in template_list:
        if template.role not in valid_keys:
            issues.append(
                ProjectRoleIssue(
                    kind="metadata-missing",
                    role=template.role,
                    detail=(
                        f"project role template '{template.rel_source}' has no "
                        f"'project-roles.{template.role}' entry in "
                        f"{PROJECT_CONFIG_RELPATH}"
                    ),
                )
            )

    issues.sort(key=lambda i: (i.kind, i.role or "", i.detail))
    return issues
