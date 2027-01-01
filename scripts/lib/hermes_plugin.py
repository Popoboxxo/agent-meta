"""Managed Hermes plugin export (issue #800, SPEC-hermes-plugin-provider IC-2).

Hermes Agent loads plugins profile-based from ``$HERMES_HOME/plugins/<name>``
and calls ``register(ctx)`` on the plugin module after import (source-proven,
hermes-agent ``@6cef38a0``; runtime behaviour is unmeasured -- see the O19 gate
in ``docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md``).

This module owns the **project-side** half of that contract: it renders a
self-contained, managed plugin directory under ``<project_root>/<plugin_dir>/
agent-meta`` so a project checkout carries a reviewable, deterministic plugin
snapshot:

    plugin.yaml                        minimal Hermes manifest (IC-14)
    __init__.py                        thin registration shell (IC-11)
    hermes-plugin-manifest.json        JSON data contract (IC-3)
    roles/agent-meta-<role>/SKILL.md   role skill (IC-6)
    roles/agent-meta-<role>/references/persona.md
    .agent-meta-managed                provenance index of this writer

Design rules (binding):

* **Opt-in only.** Every capability flag is strictly boolean and defaults to
  ``false``. With the master flag off the writer only rolls back what it
  previously managed -- no directory is ever created by a default run, and the
  default output stays byte-identical (AC-1). Component flags without the
  master flag are inert and warn (AC-14).
* **The sync never writes into the Hermes profile.** ``$HERMES_HOME`` /
  ``~/.hermes`` are not a target of this module; the separate install command
  (``scripts/hermes_plugin_install.py``) is the only writer there (AC-13, O2).
* **Data, not behaviour.** The plugin ships rendering output plus a JSON
  manifest; the Hermes runtime gets no template, no config evaluation and no
  ``sync.py`` call. Route tiers are abstract and ``model_range``-clamped -- a
  model ID must never reach a generated file (AC-8, AC-10).
* **Roles come from the ActiveSet** (``compute_active_set``), never from an own
  discovery walk (AC-9). An inactive role is neither skill nor route.
* **Managed reconciliation** follows ``scripts/lib/plugin_export.py``:
  ``.agent-meta-managed`` index, safe-path writes, prune of directories this
  writer emptied, full rollback when the flag goes off, dry-run without any
  write/delete, project-owned files untouched with a warning.
* **Ownership before rollback.** The index filename is shared with
  ``plugin_export.py``, so a rollback runs only when the index actually lists a
  Hermes-only artifact (:data:`OWNERSHIP_MARKERS`). A foreign
  ``<plugin_dir>/agent-meta`` is never touched, and a symlink entry in the
  index is skipped with a warning instead of being deleted.

Everything in this module is data-driven; no branch reads a provider name.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import SyncError
from .io import is_unchanged, safe_path, write_atomic
from .log import SyncLog
from .providers import provider_capability_flag_enabled

#: Fixed plugin name (stable registry coordinate; AC-2 of the spec's Anhang B).
HERMES_PLUGIN_NAME = "agent-meta"

#: Master capability flag: gates the whole managed plugin directory.
CAPABILITY_EXPORT = "hermes-plugin-export"
#: Component flags (each inert without :data:`CAPABILITY_EXPORT`).
CAPABILITY_SKILLS = "hermes-plugin-skills"
CAPABILITY_ROUTES = "hermes-plugin-routes"
CAPABILITY_RULES = "hermes-plugin-rules"
CAPABILITY_HOOKS = "hermes-plugin-hooks"
CAPABILITY_MCP = "hermes-plugin-mcp"
CAPABILITY_PROJECT_CONFIG = "hermes-plugin-project-config"
#: W1 flags -- declared here so the writer's flag surface is complete.
CAPABILITY_COMMANDS = "hermes-plugin-commands"
CAPABILITY_DASHBOARD = "hermes-plugin-dashboard"

#: Manifest / shell / provenance filenames.
PLUGIN_MANIFEST_NAME = "hermes-plugin-manifest.json"
PLUGIN_YAML_NAME = "plugin.yaml"
PLUGIN_SHELL_NAME = "__init__.py"
MANAGED_INDEX_NAME = ".agent-meta-managed"

#: Artifacts only this writer produces. Their presence in a managed index is
#: the ownership proof that ``<plugin_dir>/agent-meta`` is THIS writer's
#: coordinate: the Antigravity export (``plugin_export.py``) uses the same
#: index filename under the same plugin root for a different provider, so the
#: index filename alone never proves Hermes ownership (review W0b F1).
OWNERSHIP_MARKERS: tuple[str, ...] = (PLUGIN_YAML_NAME, PLUGIN_MANIFEST_NAME)

#: Manifest format contract (IC-3).
PLUGIN_MANIFEST_FORMAT = "agent-meta-hermes-plugin"
PLUGIN_MANIFEST_FORMAT_VERSION = "1.0.0"
REQUIRES_HERMES = ">=0.23.6"
PLUGIN_DESCRIPTION = "agent-meta Hermes plugin (managed; thin registration shell)"

#: Plugin-relative directories.
ROLES_DIR = "roles"
PERSONA_NAME = "references/persona.md"
SKILL_NAME = "SKILL.md"

#: Abstract tier vocabulary of the export (ADR 0019 / H7). Deliberately
#: narrower than the internal ladder: ``ultra`` collapses to ``max``.
ABSTRACT_TIERS: tuple[str, ...] = ("nano", "fast", "balanced", "powerful", "max")
#: Legacy Claude aliases, normalized like ``hermes_export.py`` does.
_LEGACY_TIER_MAP = {"haiku": "fast", "sonnet": "balanced", "opus": "powerful"}

#: Model-ID shape guard (AC-8): lower-case family name + version number.
_MODEL_ID_RE = re.compile(r"^[a-z][a-z0-9]*-[0-9]")

#: Component flags, for the inert-without-master warning.
COMPONENT_CAPABILITIES: tuple[str, ...] = (
    CAPABILITY_SKILLS,
    CAPABILITY_ROUTES,
    CAPABILITY_RULES,
    CAPABILITY_HOOKS,
    CAPABILITY_MCP,
    CAPABILITY_PROJECT_CONFIG,
    CAPABILITY_COMMANDS,
    CAPABILITY_DASHBOARD,
)


@dataclass(frozen=True)
class HermesRoute:
    """One delegation route of the plugin manifest (IC-5).

    ``tier`` is an abstract cost tier clamped by the project ``model_range``
    policy -- never a model ID. The concrete model choice stays in the Hermes
    profile config (``delegation.backend``/presets), which agent-meta does not
    write.
    """

    role: str
    tier: str
    description: str
    keywords: tuple[str, ...]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def canonical_manifest_json(payload: dict) -> bytes:
    """Canonical JSON bytes used for the ``content-hash`` (IC-3).

    The generated plugin shell recomputes the same hash with the same
    parameters, so writer and consumer cannot drift.
    """
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def manifest_content_hash(payload: dict) -> str:
    """``sha256:<hex>`` over the canonical manifest without ``content-hash``."""
    body = {key: value for key, value in payload.items() if key != "content-hash"}
    return "sha256:" + hashlib.sha256(canonical_manifest_json(body)).hexdigest()


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _project_relative(path: Path, project_root: Path) -> str:
    """Project-relative label for logging, falling back to the full path."""
    try:
        return str(Path(path).relative_to(Path(project_root).resolve()))
    except ValueError:
        return str(path)


def hermes_plugin_root(
    project_root: Path, provider_config: dict, log: SyncLog | None = None,
) -> Path | None:
    """Resolve ``<project_root>/<plugin_dir>/agent-meta``; warn on escape.

    ``None`` means "no usable coordinate": a missing/unsafe ``plugin_dir`` is a
    data defect, not a crash -- the writer skips the provider with a warning
    (same policy as ``plugin_export.py``).
    """
    plugin_dir_rel = (provider_config or {}).get("plugin_dir")
    if not plugin_dir_rel:
        if log is not None:
            log.warning(
                "hermes-plugin: provider declares no 'plugin_dir' -- "
                "no plugin export"
            )
        return None
    try:
        plugin_dir = safe_path(Path(project_root), str(plugin_dir_rel))
    except ValueError as exc:
        if log is not None:
            log.warning(
                f"hermes-plugin: unsafe plugin_dir {plugin_dir_rel!r} -- {exc}"
            )
        return None
    return plugin_dir / HERMES_PLUGIN_NAME


def _warn_inert_component_flags(
    capabilities: dict | None, export_enabled: bool, log: SyncLog | None,
) -> None:
    """Warn when a component flag is set without the master flag (AC-14)."""
    if export_enabled or log is None:
        return
    for flag in COMPONENT_CAPABILITIES:
        if provider_capability_flag_enabled(capabilities, flag):
            log.warning(
                f"hermes-plugin: {flag} is set but {CAPABILITY_EXPORT} is off "
                "-- the component stays inert (no export, no rollback)"
            )


def _active_flags(capabilities: dict | None) -> dict:
    """The flag map published in the manifest (``flags``)."""
    return {
        "skills": provider_capability_flag_enabled(capabilities, CAPABILITY_SKILLS),
        "routes": provider_capability_flag_enabled(capabilities, CAPABILITY_ROUTES),
        "rules": provider_capability_flag_enabled(capabilities, CAPABILITY_RULES),
        "hooks": provider_capability_flag_enabled(capabilities, CAPABILITY_HOOKS),
        "mcp": provider_capability_flag_enabled(capabilities, CAPABILITY_MCP),
        "project-config": provider_capability_flag_enabled(
            capabilities, CAPABILITY_PROJECT_CONFIG,
        ),
        "commands": provider_capability_flag_enabled(capabilities, CAPABILITY_COMMANDS),
        "dashboard": provider_capability_flag_enabled(capabilities, CAPABILITY_DASHBOARD),
    }


# ---------------------------------------------------------------------------
# Role metadata and route tiers
# ---------------------------------------------------------------------------


def _normalize_tier(role: str, raw: object, *, source: str) -> str:
    """Map a role-defaults ``model:`` value to an abstract export tier.

    Raises :class:`SyncError` for an empty/unknown value: an unknown token is
    a config defect (or a model ID) and must not silently become a default
    route (IC-5: "unbekannt/leer ⇒ Sync-Fehler").
    """
    value = str(raw or "").strip()
    if value in ABSTRACT_TIERS:
        return value
    if value in _LEGACY_TIER_MAP:
        return _LEGACY_TIER_MAP[value]
    if value == "ultra":
        return "max"
    raise SyncError(
        f"hermes-plugin: role {role!r} has no abstract route tier "
        f"({source} = {value!r}); expected one of "
        f"{'|'.join(ABSTRACT_TIERS)} -- no default, no model ID"
    )


def _preset_tier_scope(config: dict, agent_meta_root: Path) -> frozenset:
    """Tier names of the active tier preset (project-first, provider-neutral).

    Only the preset's global ``tiers``/``mapping`` keys are read: the plugin
    route is provider-agnostic and Hermes resolves models in its own config, so
    a provider-specific preset block is deliberately not consulted.
    """
    preset_name = str(config.get("tier-preset") or "Normal")
    if preset_name.endswith(" (SE)"):
        preset_name = preset_name.replace(" (SE)", "")
    preset_data: object = None
    project_presets = config.get("tier-presets")
    if isinstance(project_presets, dict) and preset_name in project_presets:
        preset_data = project_presets[preset_name]
    if not isinstance(preset_data, dict):
        from .tier_mapping import load_tier_presets  # noqa: PLC0415 - cycle-free but late

        preset_data = load_tier_presets(Path(agent_meta_root)).get(preset_name) or {}
    if not isinstance(preset_data, dict):
        return frozenset()
    tiers: set[str] = set()
    for key in ("tiers", "mapping"):
        block = preset_data.get(key)
        if isinstance(block, dict):
            tiers.update(block)
    return frozenset(tiers)


def _role_entry(role: str, roles_cfg: dict) -> dict:
    roles_map = roles_cfg.get("roles") if isinstance(roles_cfg, dict) else None
    entry = roles_map.get(role) if isinstance(roles_map, dict) else None
    return entry if isinstance(entry, dict) else {}


def resolve_hermes_route_tier(
    role: str,
    config: dict,
    agent_meta_root: Path,
    *,
    provider: str = "",
    log: SyncLog | None = None,
) -> str:
    """Abstract route tier for ``role`` with the ``model_range`` clamp applied.

    Mirrors the semantics of ``model_resolution._clamp_tier_by_model_range``
    (ADR 0010 P1-P5): bracket lookup by the role's ``size_class``, inward
    normalization against the active preset's tier vocabulary, and explicit
    ``tier-overrides`` / ``ignore-tiers`` winning over the clamp. Exactly one
    abstract tier is returned; a model ID can never be the result.

    ``provider`` scopes the ``ignore-tiers`` routing setting (the orchestrator
    block may override per provider). It defaults to the global scope, so the
    function stays provider-agnostic -- the caller passes the registry key.
    """
    from .model_resolution import resolve_routing_scope  # noqa: PLC0415 - heavy
    from .roles import load_roles_config  # noqa: PLC0415 - heavy
    from .tier_mapping import (  # noqa: PLC0415 - cycle-free but late
        clamp_tier_to_range,
        normalize_bracket_to_preset,
        resolve_bracket,
    )

    agent_meta_root = Path(agent_meta_root)
    roles_cfg = load_roles_config(agent_meta_root)
    entry = _role_entry(role, roles_cfg)
    if not entry:
        raise SyncError(
            f"hermes-plugin: role {role!r} has no config/role-defaults.yaml "
            "entry -- no abstract route tier resolvable (no default)"
        )
    tier = _normalize_tier(role, entry.get("model"), source="role-defaults model")

    overrides = config.get("tier-overrides")
    if isinstance(overrides, dict) and role in overrides:
        return _normalize_tier(role, overrides[role], source="tier-overrides")

    scope = resolve_routing_scope(config or {}, provider)
    if bool(scope.get("ignore-tiers")):
        return tier

    bracket = resolve_bracket(
        config or {}, _role_size_class(role, config or {}, agent_meta_root),
    )
    if bracket is None:
        return tier
    normalized = normalize_bracket_to_preset(
        bracket[0], bracket[1], _preset_tier_scope(config or {}, agent_meta_root),
    )
    if normalized is None:
        return tier
    clamped = clamp_tier_to_range(tier, normalized[0], normalized[1])
    if log is not None and clamped != tier:
        log.debug(
            f"hermes-plugin/{role}",
            f"route tier '{tier}' clamped to '{clamped}' by model_range "
            f"[{normalized[0]}, {normalized[1]}]",
        )
    return clamped


def _role_size_class(role: str, config: dict, agent_meta_root: Path) -> str | None:
    """The role's task size class (project routing wins, then role-defaults)."""
    from .model_resolution import _role_size_class as _size_class  # noqa: PLC0415

    return _size_class(role, config, agent_meta_root)


def _role_description(role: str, entry: dict, agent_meta_root: Path) -> str:
    """One-line role description: template frontmatter, then role-defaults."""
    from .discovery import role_path  # noqa: PLC0415 - heavy module
    from .frontmatter import parse_frontmatter_text  # noqa: PLC0415

    try:
        template = role_path(Path(agent_meta_root), role)
    except ValueError:
        template = None
    if template is not None:
        frontmatter = parse_frontmatter_text(template.read_text(encoding="utf-8"))
        text = str(frontmatter.get("description") or "").strip()
        if text:
            return text
    for key in ("description", "short_desc"):
        text = str(entry.get(key) or "").strip()
        if text:
            return text
    return role


def build_hermes_routes(
    roles: list[str], config: dict, agent_meta_root: Path, *,
    provider: str = "", log: SyncLog | None = None,
) -> list[HermesRoute]:
    """One :class:`HermesRoute` per role, sorted by role (AC-8, AC-18)."""
    from .routing_source import load_routed_roles  # noqa: PLC0415

    agent_meta_root = Path(agent_meta_root)
    roles_cfg = {"roles": load_routed_roles(agent_meta_root)}
    routes: list[HermesRoute] = []
    for role in sorted(roles):
        entry = _role_entry(role, roles_cfg)
        tier = resolve_hermes_route_tier(
            role, config, agent_meta_root, provider=provider, log=log,
        )
        routing = entry.get("routing")
        routing = routing if isinstance(routing, dict) else {}
        keywords = tuple(str(keyword) for keyword in (routing.get("triggers") or []))
        routes.append(
            HermesRoute(
                role=role,
                tier=tier,
                description=_role_description(role, entry, agent_meta_root),
                keywords=keywords,
            )
        )
    return routes


# ---------------------------------------------------------------------------
# Rendered plugin payloads
# ---------------------------------------------------------------------------


def _yaml_scalar(value: str) -> str:
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def render_plugin_yaml(version: str) -> str:
    """The minimal Hermes ``plugin.yaml`` (IC-14: only source-proven keys)."""
    return "\n".join(
        (
            f"name: {HERMES_PLUGIN_NAME}",
            f"version: {_yaml_scalar(version)}",
            f"description: {_yaml_scalar(PLUGIN_DESCRIPTION)}",
            "manifest_version: 2",
            f"requires_hermes: {_yaml_scalar(REQUIRES_HERMES)}",
            "",
        )
    )


def _project_context_section(config: dict) -> str:
    """Small, deterministic project context for plugin role skills (#1706).

    Includes only non-secret project metadata so a role skill carries enough
    context to act in the target project without embedding credentials.
    """
    variables = config.get("variables") if isinstance(config.get("variables"), dict) else {}
    project_name = str(variables.get("PROJECT_NAME") or config.get("project-name") or "").strip()
    project_prefix = str(variables.get("PROJECT_PREFIX") or config.get("project-prefix") or "").strip()
    description = str(variables.get("PROJECT_DESCRIPTION") or config.get("description") or "").strip()
    goal = str(variables.get("PROJECT_GOAL") or "").strip()
    languages = str(variables.get("PROJECT_LANGUAGES") or "").strip()
    context_file = str(config.get("context_file") or "AGENTS.md").strip()
    lines = [
        "## Project context (agent-meta)",
        "",
        "This role skill is shipped by agent-meta for the following project.",
        "",
    ]
    if project_name:
        lines.append(f"- Project: {project_name}")
    if project_prefix:
        lines.append(f"- Prefix: {project_prefix}")
    lines.append(f"- Project context file: {context_file}")
    if description:
        lines.append(f"- Description: {description}")
    if goal:
        lines.append(f"- Goal: {goal}")
    if languages:
        lines.append(f"- Languages: {languages}")
    lines.extend([
        "",
        "Use the project context file and repository instructions when they are available.",
        "Do not assume or invent secrets; credentials stay outside generated skill files.",
    ])
    return "\n".join(lines).rstrip() + "\n"


def _append_project_context(persona: str, config: dict) -> str:
    """Append a small project-context section to a rendered persona (#1706)."""
    section = _project_context_section(config)
    persona = persona.rstrip() + "\n\n" + section
    return persona


def render_skill_md(role: str, route: HermesRoute, version: str) -> str:
    """One role's ``SKILL.md`` (Hermes-discoverable frontmatter + usage)."""
    skill_name = f"{HERMES_PLUGIN_NAME}-{role}"
    keywords = route.keywords[:8]
    description = route.description
    if keywords:
        description = f"{description} Triggers: {', '.join(keywords)}."
    frontmatter = "\n".join(
        (
            f"name: {_yaml_scalar(skill_name)}",
            f"description: {_yaml_scalar(description)}",
            f"version: {_yaml_scalar(version)}",
            "metadata:",
            "  agent-meta:",
            f"    role: {_yaml_scalar(role)}",
            f"    tier: {_yaml_scalar(route.tier)}",
            "  hermes:",
            "    category: \"agent-meta-roles\"",
            "    tags: [\"agent-meta\", " + _yaml_scalar(role) + "]",
        )
    )
    trigger_block = (
        f"Trigger keywords: {', '.join(keywords)}.\n" if keywords else ""
    )
    body = (
        f"# agent-meta role: {role}\n"
        "\n"
        f"Managed Hermes plugin skill generated from agent-meta v{version}. "
        "The full persona lives in `references/persona.md` next to this file.\n"
        "\n"
        "## When to use\n"
        "\n"
        f"Delegate a task to this skill when it matches the `{role}` role "
        f"(abstract cost tier: `{route.tier}`).\n"
        + trigger_block +
        "\n"
        "## How to use\n"
        "\n"
        "1. Read `references/persona.md` in full and adopt it as your working "
        "role.\n"
        "2. Execute the task according to that persona — its workflow, "
        "reflection loop and output contract are binding.\n"
        "3. Respond structured: `STATUS` / `RESULT` / `ARTIFACTS`; return "
        "artifact paths instead of dumping raw output.\n"
        "\n"
        "## Tier note\n"
        "\n"
        f"`tier: {route.tier}` is an abstract cost tier "
        "(nano | fast | balanced | powerful | max). Map tiers to concrete "
        "models in the Hermes profile config — this plugin deliberately "
        "contains NO model IDs.\n"
    )
    return f"---\n{frontmatter}\n---\n\n{body}"


def build_hermes_manifest(
    config: dict,
    *,
    agent_meta_root: Path,
    files: dict[str, bytes],
    skills: list[dict],
    routes: list[dict],
    flags: dict,
    commands: list[dict],
    rules: list[dict],
    hooks: list[dict],
    mcp: list[dict],
    project_config: dict | None,
) -> dict:
    """The plugin's JSON data contract (IC-3), including its ``content-hash``.

    ``files[]`` lists every delivered file except the manifest itself, sorted
    by path, with ``sha256`` and ``bytes``. There is deliberately no
    ``generated-at``: two sync runs of the same input must be byte-identical
    (AC-18).
    """
    from .config import read_version  # noqa: PLC0415 - avoids an import cycle

    version = read_version(Path(agent_meta_root))
    payload: dict = {
        "format": PLUGIN_MANIFEST_FORMAT,
        "format-version": PLUGIN_MANIFEST_FORMAT_VERSION,
        "name": HERMES_PLUGIN_NAME,
        "version": version,
        "agent-meta-version": version,
        "requires_hermes": REQUIRES_HERMES,
        "files": [
            {
                "path": path,
                "sha256": _sha256(content),
                "bytes": len(content),
            }
            for path, content in sorted(files.items())
            if path != PLUGIN_MANIFEST_NAME
        ],
        "skills": sorted(skills, key=lambda entry: entry["name"]),
        "routes": sorted(routes, key=lambda entry: entry["role"]),
        "commands": sorted(commands, key=lambda entry: entry["name"]),
        "flags": dict(flags),
        "rules": sorted(rules, key=lambda entry: entry["path"]),
        "hooks": sorted(hooks, key=lambda entry: entry["path"]),
        "mcp": sorted(mcp, key=lambda entry: entry["name"]),
        "project-config": project_config,
    }
    payload["content-hash"] = manifest_content_hash(payload)
    return payload


def render_manifest(payload: dict) -> bytes:
    """Serialize the manifest deterministically (two-space indent, LF)."""
    return (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Desired file set
# ---------------------------------------------------------------------------


def _active_roles(active_set, agent_meta_root: Path, log: SyncLog | None) -> list[str]:
    """Roles to export: the ActiveSet intersected with renderable templates."""
    from .standalone import discover_standalone_roles  # noqa: PLC0415 - heavy

    renderable = set(discover_standalone_roles(Path(agent_meta_root)))
    roles = sorted(role for role in active_set.roles if role in renderable)
    missing = sorted(role for role in active_set.roles if role not in renderable)
    if missing and log is not None:
        log.warning(
            "hermes-plugin: active-set role(s) without a 1-generic standalone "
            f"template are not exported: {', '.join(missing)}"
        )
    return roles


def desired_hermes_plugin_files(
    project_root: Path,
    config: dict,
    provider_config: dict,
    capabilities: dict | None,
    *,
    agent_meta_root: Path,
    active_set,
    provider: str = "",
    log: SyncLog | None = None,
) -> dict[str, bytes]:
    """The files the managed plugin directory should contain.

    Master flag off means an empty set: the reconcile then only removes what
    this writer previously managed (rollback), so a default run produces no
    output at all (AC-1, AC-4).

    ``provider`` scopes the ``ignore-tiers`` routing setting; it is passed
    through to the route-tier resolution and never used as a dispatch literal.
    """
    if not provider_capability_flag_enabled(capabilities, CAPABILITY_EXPORT):
        return {}

    agent_meta_root = Path(agent_meta_root)
    from .config import read_version  # noqa: PLC0415
    from .standalone import render_standalone_agent  # noqa: PLC0415 - heavy

    version = read_version(agent_meta_root)
    roles = _active_roles(active_set, agent_meta_root, log)
    routes = build_hermes_routes(
        roles, config, agent_meta_root, provider=provider, log=log,
    )
    route_by_role = {route.role: route for route in routes}

    files: dict[str, bytes] = {
        PLUGIN_YAML_NAME: render_plugin_yaml(version).encode("utf-8"),
        PLUGIN_SHELL_NAME: render_plugin_shell(version).encode("utf-8"),
    }
    skills: list[dict] = []
    if provider_capability_flag_enabled(capabilities, CAPABILITY_SKILLS):
        for role in roles:
            route = route_by_role[role]
            skill_dir = f"{ROLES_DIR}/{HERMES_PLUGIN_NAME}-{role}"
            rel_skill = f"{skill_dir}/{SKILL_NAME}"
            rel_persona = f"{skill_dir}/{PERSONA_NAME}"
            try:
                persona = render_standalone_agent(role, agent_meta_root)
            except FileNotFoundError as exc:
                if log is not None:
                    log.warning(
                        f"hermes-plugin: cannot render persona for {role!r} -- "
                        f"{exc}; role skipped"
                    )
                continue
            persona = _append_project_context(persona, config)
            files[rel_skill] = render_skill_md(role, route, version).encode("utf-8")
            files[f"{skill_dir}/{PERSONA_NAME}"] = persona.encode("utf-8")
            skills.append(
                {
                    "name": f"{HERMES_PLUGIN_NAME}-{role}",
                    "role": role,
                    "path": rel_skill,
                    "description": route.description,
                }
            )

    # Opt-in data exports (IC-7). Each is inert without the master flag (the
    # guard above already returned) and each source is read-only data.
    rules_entries: list[dict] = []
    hooks_entries: list[dict] = []
    mcp_entries: list[dict] = []
    project_config_data: dict | None = None
    if provider_capability_flag_enabled(capabilities, CAPABILITY_RULES):
        component, rules_entries = _rules_component(agent_meta_root, log)
        files.update(component)
    if provider_capability_flag_enabled(capabilities, CAPABILITY_HOOKS):
        component, hooks_entries = _hooks_component(agent_meta_root, log)
        files.update(component)
    if provider_capability_flag_enabled(capabilities, CAPABILITY_MCP):
        component, mcp_entries = _mcp_component(
            project_root, config, agent_meta_root, log,
        )
        files.update(component)
    if provider_capability_flag_enabled(capabilities, CAPABILITY_PROJECT_CONFIG):
        project_config_data, component_file = _project_config_component(config)
        if component_file is not None:
            files["references/project-config.json"] = component_file

    flags = _active_flags(capabilities)
    routes_payload = (
        [
            {
                "role": route.role,
                "tier": route.tier,
                "description": route.description,
                "keywords": list(route.keywords),
            }
            for route in routes
        ]
        if flags["routes"]
        else []
    )
    # The published flags mirror what was ACTUALLY exported (IC-3): a flag
    # whose source is missing/empty reports false and warns -- no silent
    # half-export (IC-7).
    for key, present in (
        ("skills", bool(skills)),
        ("routes", bool(routes_payload)),
        ("rules", bool(rules_entries)),
        ("hooks", bool(hooks_entries)),
        ("mcp", bool(mcp_entries)),
        ("project-config", project_config_data is not None),
        ("commands", False),   # no writer (W1): never report as active
        ("dashboard", False),  # no writer (W1): never report as active
    ):
        if flags.get(key) and not present and log is not None:
            log.warning(
                f"hermes-plugin: {'hermes-plugin-' + key} is set but exported "
                "nothing (source missing or empty) -- flag reported as inactive"
            )
        if key in flags:
            flags[key] = bool(flags[key] and present)

    manifest = build_hermes_manifest(
        config,
        agent_meta_root=agent_meta_root,
        files=files,
        skills=skills,
        routes=routes_payload,
        flags=flags,
        commands=[],
        rules=rules_entries,
        hooks=hooks_entries,
        mcp=mcp_entries,
        project_config=project_config_data,
    )
    files[PLUGIN_MANIFEST_NAME] = render_manifest(manifest)
    _assert_no_model_ids(files)
    return files


#: Layers of the framework rules/hooks trees, lowest priority first.
_FRAMEWORK_LAYERS: tuple[str, ...] = ("0-external", "1-generic", "2-platform")

#: Platform MCP bundles live inside the rules tree but are MCP data, not rules.
_MCP_BUNDLE_SUFFIX = "-mcp.yaml"

#: Allowlisted project-config keys of the data export (IC-7).
PROJECT_CONFIG_ALLOWLIST: tuple[str, ...] = (
    "default-provider",
    "ai-providers",
    "platforms",
    "model_range",
    "tier-preset",
    "roles",
)

#: Values that must never leave the checkout via the project-config export.
_FORBIDDEN_VALUE_RE = re.compile(r"(~|\$HOME|\{\{[A-Z0-9_]*SECRET[A-Z0-9_]*\}\})")


def _collect_layer_files(
    root: Path, layer: str, log: SyncLog | None, *, skip_suffix: str | None = None,
) -> dict[str, bytes]:
    """Regular files of one framework layer, keyed layer-relative POSIX paths."""
    base = Path(root) / layer
    if not base.is_dir():
        return {}
    collected: dict[str, bytes] = {}
    for source in sorted(base.rglob("*")):
        if source.is_symlink() or not source.is_file():
            if source.is_symlink() and log is not None:
                log.warning(
                    f"hermes-plugin: skipping symlink {source} in the {layer} layer"
                )
            continue
        rel = source.relative_to(base).as_posix()
        if source.name.startswith(".") or source.name == MANAGED_INDEX_NAME:
            continue  # dotfiles (.gitkeep etc.) are not payload
        if skip_suffix and rel.endswith(skip_suffix):
            continue
        try:
            collected[rel] = source.read_bytes()
        except OSError as exc:
            if log is not None:
                log.warning(f"hermes-plugin: cannot read {source} -- {exc}")
    return collected


def _rules_component(
    agent_meta_root: Path, log: SyncLog | None = None,
) -> tuple[dict[str, bytes], list[dict]]:
    """Framework rules as ``references/rules/<layer>/<relpath>`` (IC-7).

    Same layers as ``sync_rules`` (0-external, 1-generic, 2-platform). Project
    rules are not exported: Hermes has no evidenced project rules channel, so a
    second content channel would duplicate the skill personas (R12).
    """
    files: dict[str, bytes] = {}
    entries: list[dict] = []
    for layer in _FRAMEWORK_LAYERS:
        for rel, content in _collect_layer_files(
            Path(agent_meta_root) / "rules", layer, log,
            skip_suffix=_MCP_BUNDLE_SUFFIX,
        ).items():
            path = f"references/rules/{layer}/{rel}"
            files[path] = content
            entries.append(
                {
                    "name": rel,
                    "path": path,
                    "sha256": _sha256(content),
                    "source": f"rules/{layer}/{rel}",
                }
            )
    return files, entries


def _hooks_component(
    agent_meta_root: Path, log: SyncLog | None = None,
) -> tuple[dict[str, bytes], list[dict]]:
    """Hook sources as ``references/hooks/<layer>/<relpath>`` (IC-7).

    Data export only: no hook is registered and no hook name is invented --
    the runtime hook contract is unmeasured (O19).
    """
    files: dict[str, bytes] = {}
    entries: list[dict] = []
    for layer in _FRAMEWORK_LAYERS:
        for rel, content in _collect_layer_files(
            Path(agent_meta_root) / "hooks", layer, log,
        ).items():
            path = f"references/hooks/{layer}/{rel}"
            files[path] = content
            entries.append(
                {
                    "name": rel,
                    "path": path,
                    "sha256": _sha256(content),
                    "source": f"hooks/{layer}/{rel}",
                }
            )
    return files, entries


def _safe_mcp_url(url: object) -> str | None:
    """A URL only when it carries no credentials and no query string."""
    if not isinstance(url, str) or not url.strip():
        return None
    value = url.strip()
    if not re.match(r"^(https?|wss?)://", value, re.IGNORECASE):
        return None
    if "@" in value.split("://", 1)[1].split("/", 1)[0]:
        return None
    if "?" in value or "#" in value:
        return None
    if "{{" in value or "}}" in value:
        return None
    return value


def _mcp_component(
    project_root: Path, config: dict, agent_meta_root: Path,
    log: SyncLog | None = None,
) -> tuple[dict[str, bytes], list[dict]]:
    """Secret-free MCP server metadata as ``references/mcp.json`` (IC-7).

    Only ``name``/``transport``/``command``/``args`` (plus a credential-free
    URL) are exported. ``env``, headers, tokens and ``{{SECRET}}`` placeholders
    are dropped, never expanded.
    """
    from .registry_query import (  # noqa: PLC0415 - heavy, cycle-free
        load_mcp_registry,
        resolve_active_mcp_servers,
    )

    try:
        registry = load_mcp_registry(Path(agent_meta_root), config, project_root)
        active = resolve_active_mcp_servers(
            config, Path(agent_meta_root), project_root, registry=registry,
        )
    except Exception as exc:  # noqa: BLE001 - a broken catalog must not crash
        if log is not None:
            log.warning(
                f"hermes-plugin: MCP catalog unavailable ({exc}) -- no MCP "
                "metadata exported"
            )
        return {}, []

    entries: list[dict] = []
    for name in active:
        server = registry.get(name) or {}
        connection = server.get("connection") if isinstance(server, dict) else None
        connection = connection if isinstance(connection, dict) else {}
        transport = connection.get("type") or connection.get("transport") or "stdio"
        entry: dict = {"name": name, "transport": str(transport)}
        command = connection.get("command")
        if isinstance(command, str) and command.strip() and "{{" not in command:
            entry["command"] = command.strip()
        args = connection.get("args")
        if isinstance(args, list):
            safe_args = [
                str(arg) for arg in args
                if isinstance(arg, (str, int, float)) and "{{" not in str(arg)
            ]
            if safe_args:
                entry["args"] = safe_args
        url = _safe_mcp_url(connection.get("url"))
        if url:
            entry["url"] = url
        entries.append(entry)
    if not entries:
        return {}, []
    payload = json.dumps({"servers": entries}, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    _reject_secret_like("references/mcp.json", payload)
    return {"references/mcp.json": payload.encode("utf-8")}, entries


def _project_config_component(config: dict) -> tuple[dict | None, bytes | None]:
    """Allowlisted project-config subset as ``references/project-config.json``.

    Excluded by construction: ``fleet``, ``variables``, MCP secrets,
    ``repo_containment``, ``allow-committed-secrets``, tokens and any value
    carrying ``~``/``$HOME``/a ``{{...SECRET...}}`` placeholder (IC-7/AC-10).
    """
    exported: dict = {}
    project = config.get("project")
    if isinstance(project, dict):
        exported_project = {
            key: project[key]
            for key in ("name", "description")
            if isinstance(project.get(key), (str, int, float))
        }
        if exported_project:
            exported["project"] = exported_project
    for key in PROJECT_CONFIG_ALLOWLIST:
        if key not in config:
            continue
        value = config[key]
        if _contains_forbidden_value(value):
            continue
        exported[key] = value
    if not exported:
        return None, None
    payload = json.dumps(exported, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    _reject_secret_like("references/project-config.json", payload)
    return exported, payload.encode("utf-8")


def _contains_forbidden_value(value: object) -> bool:
    if isinstance(value, str):
        return bool(_FORBIDDEN_VALUE_RE.search(value))
    if isinstance(value, dict):
        return any(_contains_forbidden_value(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_forbidden_value(item) for item in value)
    return False


def _reject_secret_like(path: str, text: str) -> None:
    """Refuse a derived export the redactor would have to mask (AC-10)."""
    from .redaction import redact_text  # noqa: PLC0415

    masked = redact_text(text)
    if masked != text:
        raise SyncError(
            f"hermes-plugin: {path} would contain secret-like content -- "
            "export aborted (AC-10)"
        )


def _assert_no_model_ids(files: dict[str, bytes]) -> None:
    """Refuse to deliver a file whose route tier looks like a model ID (AC-8)."""
    for path, content in files.items():
        if not path.endswith((".json", ".md", ".yaml")):
            continue
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for line in text.splitlines():
            match = re.search(r'"tier"\s*:\s*"([^"]+)"', line)
            if match and _MODEL_ID_RE.match(match.group(1)):
                raise SyncError(
                    f"hermes-plugin: {path} carries a model-ID-shaped route "
                    f"tier {match.group(1)!r} -- refusing to export (AC-8)"
                )


# ---------------------------------------------------------------------------
# Manifest validation (repo side; the generated shell carries its own copy)
# ---------------------------------------------------------------------------


class HermesManifestError(SyncError):
    """A generated plugin manifest is missing, malformed or inconsistent."""


#: Keys the data contract requires (IC-3). Additive minor fields are allowed.
REQUIRED_MANIFEST_KEYS: tuple[str, ...] = (
    "format", "format-version", "name", "version", "agent-meta-version",
    "requires_hermes", "content-hash", "files", "skills", "routes", "flags",
)


def plugin_rel_path(plugin_root: Path, relative: object) -> Path:
    """Resolve a manifest-relative POSIX path inside ``plugin_root`` (IC-13).

    Absolute paths, ``..`` segments, backslashes, NUL bytes, symlinks and any
    path resolving outside the plugin root are rejected. Used by the repo-side
    validator and by the install command.
    """
    if not isinstance(relative, str) or not relative:
        raise HermesManifestError(
            f"manifest path {relative!r} is not a non-empty string"
        )
    if "\x00" in relative or "\\" in relative:
        raise HermesManifestError(
            f"manifest path {relative!r} carries a NUL byte or a backslash"
        )
    posix = relative.replace("\\", "/")
    if (
        posix.startswith("/")
        or posix.startswith("../")
        or "/../" in posix
        or posix in (".", "..")
    ):
        raise HermesManifestError(f"manifest path {relative!r} escapes the plugin root")
    root = Path(plugin_root).resolve()
    # O19 K3: the Hermes loader follows symlinks although the installer rejects
    # them -- so containment must be checked on the *unresolved* path first.
    # ``Path.resolve()`` would silently collapse a link before any is_symlink()
    # test could see it.
    current = root
    for part in posix.split("/"):
        current = current / part
        if current.is_symlink():
            raise HermesManifestError(f"manifest path {relative!r} is a symlink")
    candidate = (root / posix).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HermesManifestError(
            f"manifest path {relative!r} escapes the plugin root"
        ) from None
    return candidate


def validate_plugin_manifest(
    payload: object, plugin_root: Path, *, verify_files: bool = True,
) -> dict:
    """Validate a manifest payload against the IC-3/IC-13 contract.

    ``verify_files`` also checks that every ``files[]`` entry exists, is not a
    symlink and matches its ``sha256``/``bytes`` -- the install command and the
    generated shell both need that; a pure schema check can skip it.
    """
    if not isinstance(payload, dict):
        raise HermesManifestError("manifest is not a JSON object")
    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in payload]
    if missing:
        raise HermesManifestError(f"manifest is missing required key(s): {missing}")
    if payload.get("format") != PLUGIN_MANIFEST_FORMAT:
        raise HermesManifestError(
            f"manifest format {payload.get('format')!r} is not "
            f"{PLUGIN_MANIFEST_FORMAT!r}"
        )
    raw_version = str(payload.get("format-version") or "")
    try:
        major = int(raw_version.split(".", 1)[0])
    except (TypeError, ValueError):
        raise HermesManifestError(
            f"manifest format-version {raw_version!r} is not parseable"
        ) from None
    if major != 1:
        raise HermesManifestError(
            f"manifest format-version {raw_version!r} is incompatible (major {major})"
        )
    if payload.get("name") != HERMES_PLUGIN_NAME:
        raise HermesManifestError(
            f"manifest name {payload.get('name')!r} is not {HERMES_PLUGIN_NAME!r}"
        )
    if payload.get("requires_hermes") != REQUIRES_HERMES:
        raise HermesManifestError(
            f"manifest requires_hermes {payload.get('requires_hermes')!r} is not "
            f"{REQUIRES_HERMES!r}"
        )
    declared = payload.get("content-hash")
    if not isinstance(declared, str) or declared != manifest_content_hash(payload):
        raise HermesManifestError("manifest content-hash does not match its body")

    files = payload.get("files")
    if not isinstance(files, list) or not files:
        raise HermesManifestError("manifest carries no files[]")
    seen: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise HermesManifestError("manifest files[] entry is not an object")
        path = entry.get("path")
        if path in seen:
            raise HermesManifestError(f"manifest lists {path!r} twice")
        seen.add(path)
        if entry.get("path") == PLUGIN_MANIFEST_NAME:
            raise HermesManifestError("manifest must not list itself in files[]")
        target = plugin_rel_path(plugin_root, path)
        if not verify_files:
            continue
        if not target.is_file():
            raise HermesManifestError(f"manifest path {path!r} is missing")
        content = target.read_bytes()
        if entry.get("sha256") != _sha256(content):
            raise HermesManifestError(f"manifest hash mismatch for {path!r}")
        if entry.get("bytes") is not None and entry.get("bytes") != len(content):
            raise HermesManifestError(f"manifest size mismatch for {path!r}")

    names: set[str] = set()
    for skill in payload.get("skills") or []:
        if not isinstance(skill, dict):
            raise HermesManifestError("manifest skills[] entry is not an object")
        name = skill.get("name")
        if not isinstance(name, str) or not name or ":" in name:
            raise HermesManifestError(f"invalid skill name {name!r}")
        if name in names:
            raise HermesManifestError(f"skill name {name!r} is listed twice")
        names.add(name)
        plugin_rel_path(plugin_root, skill.get("path"))

    roles: set[str] = set()
    for route in payload.get("routes") or []:
        if not isinstance(route, dict):
            raise HermesManifestError("manifest routes[] entry is not an object")
        role = route.get("role")
        if not isinstance(role, str) or not role:
            raise HermesManifestError(f"invalid route role {role!r}")
        if role in roles:
            raise HermesManifestError(f"route role {role!r} is listed twice")
        roles.add(role)
        tier = route.get("tier")
        if tier is not None and tier not in ABSTRACT_TIERS:
            raise HermesManifestError(
                f"route {role!r} carries tier {tier!r} outside the abstract "
                f"vocabulary ({'|'.join(ABSTRACT_TIERS)}) -- model IDs are "
                "forbidden"
            )
    return payload


def load_plugin_manifest(plugin_root: Path, *, verify_files: bool = True) -> dict:
    """Read and validate ``<plugin_root>/hermes-plugin-manifest.json``."""
    root = Path(plugin_root)
    path = root / PLUGIN_MANIFEST_NAME
    if not path.is_file():
        raise HermesManifestError(f"no {PLUGIN_MANIFEST_NAME} in {root}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise HermesManifestError(f"cannot read {path}: {exc}") from exc
    return validate_plugin_manifest(payload, root, verify_files=verify_files)


# ---------------------------------------------------------------------------
# Generated plugin shell (IC-11/IC-14)
# ---------------------------------------------------------------------------

PLUGIN_SHELL_TEMPLATE = '''"""agent-meta Hermes plugin shell (managed; generated for agent-meta v__AGENT_META_VERSION__).

Thin registration shell: it reads only ``hermes-plugin-manifest.json`` and the
exported persona files it names, then registers the source-proven Hermes seams.
It renders nothing, reads no template or project config, writes no file and
opens no socket.

Guard order (all guards run BEFORE the first registration):

1. Version guard -- Hermes ``>= 0.23.6``. ``requires_hermes`` in ``plugin.yaml``
   is fail-open in Hermes (an unknown/unparseable running version passes), so
   the plugin re-checks and fails loud. The version comes from
   ``hermes_cli.plugins_manifest.running_hermes_version()`` with the documented
   fallback ``hermes_cli.version_info.get_version_info().base_version``
   (O19 K1 -- ``hermes_cli.version_info`` has no ``running_hermes_version``).
2. Seam guard -- the required ``ctx`` methods exist and are callable.
3. Manifest guard -- format, major version, name, required fields,
   ``files[]`` hashes, ``content-hash``, path containment and -- when the
   profile marker exists -- the staleness comparison against
   ``.agent-meta-install.json`` (Hermes itself never detects staleness, O19 K5).

Every single registration is isolated in its own ``try``/``except`` so a broken
item cannot leave a partial registration behind.

Runtime behaviour of the seams is measured only by the O19 probe in a running
installation; this shell assumes nothing beyond the source-proven contract.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

PLUGIN_NAME = "agent-meta"
MANIFEST_NAME = "hermes-plugin-manifest.json"
INSTALL_MARKER_NAME = ".agent-meta-install.json"
MANIFEST_FORMAT = "agent-meta-hermes-plugin"
MANIFEST_MAJOR = 1
REQUIRES_HERMES = ">=0.23.6"
MIN_HERMES = (0, 23, 6)

_VERSION_RE = re.compile(r"^v?(\\d+)\\.(\\d+)\\.(\\d+)$")
_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

#: Hermes route vocabulary (agent/delegation_provider.py ROUTE_KEYS). A route
#: answer may only carry these keys; Hermes silently drops anything else.
_ROUTE_KEYS = frozenset({
    "model", "provider", "base_url", "api_key", "api_mode", "request_overrides",
    "reasoning_effort", "service_tier", "fallback_providers", "profile", "label",
    "instructions", "toolsets",
})
#: Delegation-config keys that belong to named routes only (mirrors Hermes'
#: DefaultDelegationProvider so a stray delegation-section key never briefs or
#: caps every role).
_NAMED_ROUTE_ONLY = frozenset({"service_tier", "instructions", "toolsets"})

try:  # source-proven base class and exception of the delegation seam
    from agent.delegation_provider import (  # type: ignore[import-not-found]
        DelegationProvider as _DelegationProviderBase,
        DelegationRouteError as _HermesDelegationRouteError,
    )
except Exception:  # pragma: no cover - only outside a Hermes runtime
    _DelegationProviderBase = object

    class _HermesDelegationRouteError(RuntimeError):
        """Fallback when the Hermes delegation module is unavailable."""


DelegationRouteError = _HermesDelegationRouteError


class HermesPluginGuardError(RuntimeError):
    """A pre-registration guard failed -- nothing may be registered."""


def _log(message):
    print(f"[agent-meta] {message}", file=sys.stderr)


def _hermes_version_ok(raw) -> bool:
    """True only for a parseable version >= 0.23.6 (fail-loud, not fail-open)."""
    if not isinstance(raw, str):
        return False
    match = _VERSION_RE.match(raw.strip())
    if match is None:
        return False
    return tuple(int(part) for part in match.groups()) >= MIN_HERMES


def _running_version():
    """Running Hermes version, or ``"unknown"`` when it cannot be resolved.

    Source-proven sources (O19 K1): ``hermes_cli.plugins_manifest.
    running_hermes_version()`` -- it reads ``hermes_cli.version_info.
    get_version_info().base_version``. ``hermes_cli.version_info`` itself has
    no ``running_hermes_version``, so the info object is the documented
    fallback; anything else stays ``"unknown"`` and fails loud (never open).
    """
    try:
        from hermes_cli.plugins_manifest import running_hermes_version
    except Exception:
        running_hermes_version = None
    if callable(running_hermes_version):
        try:
            value = running_hermes_version()
        except Exception:
            value = None
        if isinstance(value, str) and value.strip():
            return value
    try:
        from hermes_cli.version_info import get_version_info
    except Exception:
        get_version_info = None
    if callable(get_version_info):
        try:
            info = get_version_info()
        except Exception:
            info = None
        for attribute in ("base_version", "derived_version"):
            candidate = getattr(info, attribute, None)
            if isinstance(candidate, str) and candidate.strip():
                return candidate
    try:
        from hermes_cli import version_info
    except Exception:
        return "unknown"
    for attribute in ("running_hermes_version", "hermes_version", "version"):
        candidate = getattr(version_info, attribute, None)
        if callable(candidate):
            try:
                value = candidate()
            except Exception:
                continue
            if isinstance(value, str) and value.strip():
                return value
        elif isinstance(candidate, str) and candidate.strip():
            return candidate
    return "unknown"


def _canonical_hash(payload) -> str:
    body = {key: value for key, value in payload.items() if key != "content-hash"}
    blob = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def _safe_plugin_path(plugin_root, relative):
    """Resolve a manifest-relative POSIX path inside ``plugin_root`` (IC-13)."""
    if not isinstance(relative, str) or not relative:
        raise HermesPluginGuardError(f"manifest path {relative!r} is not a non-empty string")
    if "\\x00" in relative or "\\\\" in relative:
        raise HermesPluginGuardError(f"manifest path {relative!r} carries a NUL/backslash")
    posix = relative.replace("\\\\", "/")
    if posix.startswith("/") or posix.startswith("../") or "/../" in posix or posix in (".", ".."):
        raise HermesPluginGuardError(f"manifest path {relative!r} escapes the plugin root")
    root = plugin_root.resolve()
    # O19 K3: Hermes' loader follows symlinks (only ``hermes plugins install``
    # rejects them), so containment is checked on the unresolved path first --
    # ``resolve()`` would collapse a link before it could be seen.
    current = root
    for part in posix.split("/"):
        current = current / part
        if current.is_symlink():
            raise HermesPluginGuardError(f"manifest path {relative!r} is a symlink")
    candidate = (root / posix).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HermesPluginGuardError(
            f"manifest path {relative!r} escapes the plugin root"
        ) from None
    return candidate


def _validate_manifest(payload, plugin_root):
    if not isinstance(payload, dict):
        raise HermesPluginGuardError("manifest is not a JSON object")
    if payload.get("format") != MANIFEST_FORMAT:
        raise HermesPluginGuardError(
            f"manifest format {payload.get('format')!r} is not {MANIFEST_FORMAT!r}"
        )
    raw_version = str(payload.get("format-version") or "")
    try:
        major = int(raw_version.split(".", 1)[0])
    except (TypeError, ValueError):
        raise HermesPluginGuardError(
            f"manifest format-version {raw_version!r} is not parseable"
        ) from None
    if major != MANIFEST_MAJOR:
        raise HermesPluginGuardError(
            f"manifest format-version {raw_version!r} is incompatible (major {major})"
        )
    if payload.get("name") != PLUGIN_NAME:
        raise HermesPluginGuardError(
            f"manifest name {payload.get('name')!r} is not {PLUGIN_NAME!r}"
        )
    if payload.get("requires_hermes") != REQUIRES_HERMES:
        raise HermesPluginGuardError(
            f"manifest requires_hermes {payload.get('requires_hermes')!r} is not "
            f"{REQUIRES_HERMES!r}"
        )
    declared = payload.get("content-hash")
    if not isinstance(declared, str) or declared != _canonical_hash(payload):
        raise HermesPluginGuardError("manifest content-hash does not match its body")
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        raise HermesPluginGuardError("manifest carries no files[]")
    seen = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise HermesPluginGuardError("manifest files[] entry is not an object")
        path = entry.get("path")
        if path in seen:
            raise HermesPluginGuardError(f"manifest lists {path!r} twice")
        seen.add(path)
        target = _safe_plugin_path(plugin_root, path)
        if not target.is_file():
            raise HermesPluginGuardError(f"manifest path {path!r} is missing")
        content = target.read_bytes()
        if entry.get("sha256") != hashlib.sha256(content).hexdigest():
            raise HermesPluginGuardError(f"manifest hash mismatch for {path!r}")
        if entry.get("bytes") is not None and entry.get("bytes") != len(content):
            raise HermesPluginGuardError(f"manifest size mismatch for {path!r}")
    skills = payload.get("skills") or []
    names = set()
    for skill in skills:
        name = (skill or {}).get("name")
        if not isinstance(name, str) or not _SKILL_NAME_RE.match(name):
            raise HermesPluginGuardError(f"invalid skill name {name!r}")
        if ":" in name:
            raise HermesPluginGuardError(f"skill name {name!r} contains ':'")
        if name in names:
            raise HermesPluginGuardError(f"skill name {name!r} is listed twice")
        names.add(name)
        _safe_plugin_path(plugin_root, (skill or {}).get("path"))
    routes = payload.get("routes") or []
    roles = set()
    for route in routes:
        role = (route or {}).get("role")
        if not isinstance(role, str) or not role:
            raise HermesPluginGuardError(f"invalid route role {role!r}")
        if role in roles:
            raise HermesPluginGuardError(f"route role {role!r} is listed twice")
        roles.add(role)
    return payload


def _load_manifest(plugin_root):
    path = plugin_root / MANIFEST_NAME
    if not path.is_file():
        raise HermesPluginGuardError(
            f"manifest {MANIFEST_NAME!r} is missing next to __init__.py -- "
            "run the agent-meta sync and install the plugin again"
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HermesPluginGuardError(f"manifest is unreadable: {exc}") from exc
    return _validate_manifest(payload, plugin_root)


def _check_install_marker(plugin_root, manifest):
    """Staleness guard against the agent-meta install marker (O19 K5/P7).

    Hermes itself never compares the project plugin with the profile copy and
    loads a stale copy without any warning, so this comparison is the only
    staleness signal and therefore mandatory: whenever
    ``.agent-meta-install.json`` exists (profile copy written by
    ``scripts/hermes_plugin_install.py``) it must match the manifest. A
    *missing* marker means "project-side plugin, never installed into a
    profile" -- there is no profile copy to compare against, and the manifest
    self-check (``content-hash`` + ``files[]`` hashes) still applies. Hermes'
    own ``.install-metadata.json`` is deliberately NOT used: it is Hermes
    bookkeeping (source/revision/pinned), not an agent-meta provenance source.
    """
    path = plugin_root / INSTALL_MARKER_NAME
    if not path.is_file():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HermesPluginGuardError(f"install marker is unreadable: {exc}") from exc
    if not isinstance(payload, dict):
        raise HermesPluginGuardError("install marker is not a JSON object")
    if payload.get("plugin") != PLUGIN_NAME:
        raise HermesPluginGuardError(
            f"install marker names {payload.get('plugin')!r}, not {PLUGIN_NAME!r}"
        )
    if payload.get("content-hash") != manifest.get("content-hash"):
        raise HermesPluginGuardError(
            "profile copy is stale: the install marker content-hash does not "
            "match the manifest -- reinstall with scripts/hermes_plugin_install.py"
        )
    marker_version = payload.get("version")
    if (
        isinstance(marker_version, str)
        and isinstance(manifest.get("version"), str)
        and marker_version != manifest.get("version")
    ):
        raise HermesPluginGuardError(
            f"profile copy is stale: marker version {marker_version!r} does not "
            f"match manifest version {manifest.get('version')!r}"
        )


def _default_route(config):
    """The delegation default route: ``dict(config)`` restricted to route keys."""
    if not isinstance(config, Mapping):
        return {}
    return {key: value for key, value in dict(config).items() if key in _ROUTE_KEYS}


def _config_default_route(config):
    """Default route for a role task: no named-route-only keys from config."""
    if not isinstance(config, Mapping):
        return {}
    return {
        key: value for key, value in dict(config).items()
        if key in _ROUTE_KEYS and key not in _NAMED_ROUTE_ONLY
    }


def _tier_settings_entry(settings, tier):
    """Find ``tier`` in ``delegation.backends.agent-meta.tiers``."""
    if not isinstance(settings, Mapping):
        return None
    tiers = settings.get("tiers")
    if not isinstance(tiers, Mapping):
        return None
    return tiers.get(tier)


def _route_for_tier(settings, tier):
    """Resolve an abstract tier to a route-key subset from backend settings."""
    value = _tier_settings_entry(settings, tier)
    if value is None:
        return {}
    if isinstance(value, str):
        text = value.strip()
        return {"model": text} if text else {}
    if not isinstance(value, Mapping):
        return {}
    route = {key: val for key, val in value.items() if key in _ROUTE_KEYS}
    profile = route.get("profile")
    if profile is not None:
        if not (isinstance(profile, str) and profile.strip()):
            return {}
        route["profile"] = profile.strip()
    return route


def _role_of_task(task, config):
    if isinstance(task, str):
        return task.strip()
    if isinstance(task, Mapping):
        for key in ("agent_role", "role", "subagent_type", "agent", "route"):
            value = task.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        nested = task.get("task")
        if isinstance(nested, str):
            return nested.strip()
        return ""
    for attribute in ("agent_role", "role", "subagent_type", "agent", "route"):
        value = getattr(task, attribute, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


class AgentMetaDelegationProvider(_DelegationProviderBase):
    """Delegation provider answering role -> abstract route from the manifest."""

    name = "agent-meta"

    def __init__(self, routes, plugin_root=None):
        self._routes = {route["role"]: dict(route) for route in routes}
        self._plugin_root = Path(plugin_root) if plugin_root is not None else None
        self._personas = {}

    def _backend_settings(self, config):
        """``self.settings(config)`` when available, with the same shape fallback."""
        settings_fn = getattr(self, "settings", None)
        if callable(settings_fn):
            try:
                settings = settings_fn(config)
            except Exception:
                settings = None
            if isinstance(settings, Mapping):
                return settings
        if not isinstance(config, Mapping):
            return {}
        backends = config.get("backends")
        own = backends.get(self.name) if isinstance(backends, Mapping) else None
        return own if isinstance(own, Mapping) else {}

    def _persona(self, role):
        """The role's exported persona text, or ``None`` when skills are off."""
        if self._plugin_root is None:
            return None
        if role in self._personas:
            return self._personas[role]
        text = None
        try:
            path = _safe_plugin_path(
                self._plugin_root,
                f"roles/{PLUGIN_NAME}-{role}/references/persona.md",
            )
            if path.is_file():
                content = path.read_text(encoding="utf-8").strip()
                if content:
                    text = content
        except Exception:
            text = None
        self._personas[role] = text
        return text

    def task_parameters(self, config=None):
        """Declare ``agent_role`` (non-reserved) as the role selector."""
        roles = sorted(self._routes)
        if not roles:
            return {}
        return {
            "agent_role": {
                "type": "string",
                "enum": roles,
                "description": (
                    "agent-meta role to delegate to; one of: " + ", ".join(roles)
                ),
            }
        }

    def description(self, config=None):
        roles = sorted(self._routes)
        if not roles:
            return ""
        return (
            "agent-meta routes delegate_task tasks by role. Set 'agent_role' to one "
            "of: " + ", ".join(roles) + ". Omit 'agent_role' to use the delegation "
            "default route."
        )

    def route_task(self, task, config=None):
        config = config if isinstance(config, Mapping) else {}
        role = _role_of_task(task, config)
        if not role:
            return _default_route(config)
        route = self._routes.get(role)
        if route is None:
            raise DelegationRouteError(
                "agent-meta has no route for role "
                f"{role!r} (known roles: {', '.join(sorted(self._routes))})"
            )
        tier = route.get("tier")
        tier_route = (
            _route_for_tier(self._backend_settings(config), tier)
            if isinstance(tier, str)
            else {}
        )
        answer = _config_default_route(config)
        answer.update(tier_route)
        answer = {key: val for key, val in answer.items() if key in _ROUTE_KEYS}
        profile = tier_route.get("profile")
        if profile is not None:
            answer["profile"] = profile
        persona = self._persona(role)
        if persona:
            answer["instructions"] = persona
        label = answer.get("label")
        if not isinstance(label, str) or not label.strip():
            answer["label"] = route["role"]
        if "toolsets" in answer:
            toolsets = answer["toolsets"]
            if not (
                isinstance(toolsets, list)
                and toolsets
                and all(isinstance(item, str) and item.strip() for item in toolsets)
            ):
                answer.pop("toolsets", None)
        return answer


def _register_skills(ctx, plugin_root, manifest):
    registered = 0
    for skill in manifest.get("skills") or []:
        try:
            path = _safe_plugin_path(plugin_root, skill.get("path"))
            if not path.is_file():
                raise HermesPluginGuardError(f"skill file {skill.get('path')!r} is missing")
            ctx.register_skill(skill["name"], path, skill.get("description", ""))
            registered += 1
        except Exception as exc:  # noqa: BLE001 - one broken skill must not abort
            _log(f"skill {skill.get('name')!r} not registered: {exc}")
    return registered


def _register_routes(ctx, manifest, plugin_root=None):
    routes = manifest.get("routes") or []
    if not routes:
        return 0
    try:
        provider = AgentMetaDelegationProvider(routes, plugin_root=plugin_root)
        ctx.register_delegation_provider(provider)
        return 1
    except Exception as exc:  # noqa: BLE001 - loud, never silent
        _log(f"delegation provider not registered: {exc}")
        return 0


def register(ctx) -> None:
    """Register the manifest's skills and delegation routes (fail-loud)."""
    version = _running_version()
    if not _hermes_version_ok(version):
        raise HermesPluginGuardError(
            f"{PLUGIN_NAME} requires Hermes {REQUIRES_HERMES}; running version "
            f"is {version!r} -- no registration performed"
        )
    plugin_root = Path(__file__).resolve().parent
    missing = [
        seam for seam in ("register_skill", "register_delegation_provider")
        if not callable(getattr(ctx, seam, None))
    ]
    if missing:
        raise HermesPluginGuardError(
            f"{PLUGIN_NAME} needs the seam(s) {', '.join(missing)} -- "
            "not available in this Hermes context, no registration performed"
        )
    manifest = _load_manifest(plugin_root)
    _check_install_marker(plugin_root, manifest)
    skills = _register_skills(ctx, plugin_root, manifest)
    routes = _register_routes(ctx, manifest, plugin_root)
    _log(f"registered {skills} skill(s) and {routes} delegation provider(s)")
'''


def render_plugin_shell(version: str) -> str:
    """The generated plugin shell ``__init__.py`` (deterministic, IC-11/IC-14).

    The version only appears in the module docstring: the shell itself reads
    everything else from the manifest, so two syncs of the same input produce
    byte-identical output (AC-18).
    """
    return PLUGIN_SHELL_TEMPLATE.replace("__AGENT_META_VERSION__", str(version))


# ---------------------------------------------------------------------------
# Reconcile
# ---------------------------------------------------------------------------


def _read_index(path: Path, log: SyncLog | None = None) -> set[str]:
    if not path.exists():
        return set()
    try:
        return {
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    except (OSError, UnicodeDecodeError) as exc:
        if log is not None:
            log.warning(
                f"hermes-plugin: cannot read managed index {path} -- "
                f"{type(exc).__name__}: {exc}; treating as empty"
            )
        return set()


def index_is_hermes_owned(index_path: Path, log: SyncLog | None = None) -> bool:
    """True iff *index_path* lists a file only this writer produces.

    The managed index filename is shared with ``plugin_export.py``
    (``.agent-meta-managed``), and providers such as Antigravity/Opencode
    declare their own ``plugin_dir`` under which a foreign ``agent-meta`` plugin
    directory may legitimately exist. Rolling that directory back because this
    writer happens to look at it would delete another writer's output (review
    W0b F1), so the index must additionally prove Hermes ownership via
    :data:`OWNERSHIP_MARKERS`.
    """
    return bool(_read_index(index_path, log).intersection(OWNERSHIP_MARKERS))


def _resolve_plugin_path(
    plugin_root: Path, name: str, log: SyncLog, label: str,
) -> Path | None:
    """Resolve an index/desired name inside the plugin root, link-free.

    Uses :func:`plugin_rel_path` (O19 K3) instead of ``safe_path``: the Hermes
    loader follows symlinks, so containment has to be checked on the
    UNRESOLVED path -- ``safe_path`` collapses a link before ``is_symlink()``
    could see it, which made the documented "a symlink entry is skipped"
    promise unreachable (review W0b F5). A link in the index or at a desired
    path is skipped with a warning and never followed, neither for a write nor
    for a deletion of the file it points at.
    """
    try:
        return plugin_rel_path(plugin_root, name)
    except HermesManifestError as exc:
        log.warning(f"hermes-plugin: {label} {name!r} skipped -- {exc}")
        return None


def _prune_empty_dirs(
    path: Path, stop: Path, dry_run: bool, planned: "set[Path] | frozenset[Path]",
) -> list[Path]:
    """Remove directories emptied by this run, from ``path`` up to ``stop``.

    ``stop`` is the containment boundary (the shared ``plugin_dir``): it is
    never pruned, and a directory still holding project-owned files stops the
    walk. A dry run returns what a real run would remove.
    """
    pruned: list[Path] = []
    path, stop = Path(path), Path(stop)
    considered = set(planned)
    originals = set(planned)
    while path != stop and stop in path.parents:
        if not any(path == item or path in item.parents for item in originals):
            return pruned
        if dry_run:
            try:
                if set(path.iterdir()) - considered:
                    return pruned
            except OSError:
                return pruned
        else:
            try:
                path.rmdir()
            except OSError:
                return pruned
        pruned.append(path)
        considered.add(path)
        path = path.parent
    return pruned


def _reconcile(
    plugin_root: Path,
    index_path: Path,
    desired: dict[str, bytes],
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Make ``plugin_root`` match ``desired`` and rewrite the managed index."""
    managed = _read_index(index_path, log)

    stale: list[Path] = []
    for name in sorted(managed - set(desired)):
        target = _resolve_plugin_path(plugin_root, name, log, "managed index entry")
        if target is None or not target.is_file():
            continue
        stale.append(target)
    planned = set(stale)
    for target in stale:
        log.action("DELETE", _project_relative(target, project_root),
                   "managed hermes plugin file removed")
        if not dry_run:
            target.unlink()
        for pruned in _prune_empty_dirs(
            target.parent, plugin_root.parent, dry_run, planned,
        ):
            log.action("DELETE", _project_relative(pruned, project_root),
                       "empty plugin directory pruned")

    to_manage = dict(desired)
    for name in sorted(desired):
        content = desired[name]
        target = _resolve_plugin_path(plugin_root, name, log, "desired file")
        if target is None:
            del to_manage[name]
            continue
        rel = _project_relative(target, project_root)
        if target.exists() and name not in managed:
            log.warning(
                f"hermes-plugin: {rel} exists but is not managed by agent-meta "
                "-- left untouched; remove it to let the export manage it"
            )
            del to_manage[name]
            continue
        if target.is_file() and target.read_bytes() == content:
            log.note_unchanged(rel)
            continue
        log.action("UPDATE" if target.exists() else "CREATE", rel,
                   f"hermes plugin export ({CAPABILITY_EXPORT})")
        if dry_run:
            continue
        try:
            write_atomic(target, content, mode="wb")
        except OSError as exc:
            log.warning(f"hermes-plugin: cannot write {rel} -- {exc} -- skipped")

    keys = sorted(to_manage)
    if keys:
        index_content = "".join(f"{key}\n" for key in keys)
        if not dry_run and not is_unchanged(index_path, index_content):
            write_atomic(index_path, index_content)
    elif index_path.exists():
        log.action("DELETE", _project_relative(index_path, project_root),
                   "managed hermes plugin index removed")
        if not dry_run:
            index_path.unlink()
        for pruned in _prune_empty_dirs(
            plugin_root, plugin_root.parent, dry_run, {index_path, *stale},
        ):
            log.action("DELETE", _project_relative(pruned, project_root),
                       "empty plugin directory pruned")

    _warn_project_owned_files(plugin_root, desired, managed, project_root, log)


def _warn_project_owned_files(
    plugin_root: Path, desired: dict[str, bytes], managed: set[str],
    project_root: Path, log: SyncLog | None,
) -> None:
    """Warn about files in the plugin tree this writer does not own (AC-4).

    A project-owned file inside the managed plugin directory is never touched;
    it is reported once so the state is visible instead of silently surviving
    a reconciliation.
    """
    if log is None or not plugin_root.is_dir():
        return
    owned = set(desired) | managed | {MANAGED_INDEX_NAME}
    for path in sorted(plugin_root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(plugin_root).as_posix()
        if rel in owned:
            continue
        log.warning(
            f"hermes-plugin: {_project_relative(path, project_root)} exists but "
            "is not managed by agent-meta -- left untouched"
        )


def sync_hermes_plugin(
    project_root: Path,
    config: dict,
    provider_config: dict,
    capabilities: dict | None,
    log: SyncLog,
    dry_run: bool,
    *,
    agent_meta_root: Path,
    active_set,
    provider: str = "",
) -> None:
    """Reconcile the opt-in managed Hermes plugin directory (IC-2).

    Master flag off → :func:`desired_hermes_plugin_files` is empty and the run
    only rolls back what this writer previously managed. No directory is
    created on a default run, and nothing outside ``<plugin_dir>/agent-meta``
    is written (the Hermes profile is the install command's business, AC-13).
    """
    project_root = Path(project_root)
    if not any(
        str(key).startswith("hermes-plugin-") for key in (capabilities or {})
    ):
        # Not a Hermes plugin target (the other providers' capability entries
        # declare no hermes-plugin-* key). Silent no-op -- except when a
        # previous run left a managed export behind (e.g. the provider entry
        # was removed): then roll it back. The leftover directory is only this
        # writer's own if its index proves Hermes ownership (F1): another
        # writer's ``<plugin_dir>/agent-meta`` (Antigravity export) carries the
        # same index filename and must never be rolled back from here.
        leftover = hermes_plugin_root(project_root, provider_config)
        if leftover is not None:
            leftover_index = leftover / MANAGED_INDEX_NAME
            if leftover_index.exists() and index_is_hermes_owned(leftover_index, log):
                _reconcile(
                    leftover, leftover_index, {}, project_root, log, dry_run,
                )
            elif leftover_index.exists():
                log.debug(
                    "hermes-plugin",
                    f"{_project_relative(leftover, project_root)} is managed by "
                    "another writer -- not rolled back",
                )
        return
    plugin_root = hermes_plugin_root(project_root, provider_config, log)
    if plugin_root is None:
        return
    index_path = plugin_root / MANAGED_INDEX_NAME

    export_enabled = provider_capability_flag_enabled(capabilities, CAPABILITY_EXPORT)
    _warn_inert_component_flags(capabilities, export_enabled, log)
    if not export_enabled and not index_path.exists():
        # Nothing was ever managed here: a default run must not create the
        # directory (AC-1 byte invariance).
        return
    if export_enabled and active_set is None:
        log.warning(
            "hermes-plugin: no ActiveSet available -- the plugin export needs "
            "the per-sync role set; nothing written"
        )
        return

    desired = desired_hermes_plugin_files(
        project_root, config, provider_config, capabilities,
        agent_meta_root=agent_meta_root,
        active_set=active_set,
        provider=provider,
        log=log,
    )
    _reconcile(plugin_root, index_path, desired, project_root, log, dry_run)
