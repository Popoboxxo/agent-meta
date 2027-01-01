#!/usr/bin/env python3
"""Export agent-meta roles as a Hermes skill pack (issue #527).

Second export format beside the ``standalone/`` personas
(``scripts/lib/standalone.py``): per-role, ready-to-install skills for the
Hermes Agent framework, plus a machine-readable ``manifest.yaml`` that
carries each role's ABSTRACT cost tier — deliberately WITHOUT any concrete
model IDs. Model resolution (tier -> model) is owned by the consumer
deployment, which can re-map tiers dynamically (budget, usage limits,
provider swaps) without regenerating the pack.

Output layout::

    <output>/
    ├── manifest.yaml              # role -> abstract tier, keywords, contracts
    └── roles/<skill-name>/
        ├── SKILL.md               # Hermes skill frontmatter + usage instructions
        └── references/persona.md  # rendered via render_standalone_agent()

The directory follows the skill name (issue #1094): ``<skill-name>`` is
``agent-meta-<role>``, exactly the ``name:`` in that ``SKILL.md``. Hermes
registers skills by name, so a mismatch between directory and frontmatter
name made the pack invisible under the registered name; the ``agent-meta-``
prefix keeps the namespace collision-free.

Personas reuse :func:`scripts.lib.standalone.render_standalone_agent`, so they
stay byte-consistent with the ``standalone/`` export (fully resolved, no
``{{PLACEHOLDER}}`` left over, English-only).

Install (issue #1409): copy or symlink the generated ``roles/`` directories
into ``~/.hermes/skills/agent-meta`` (global, Hermes scans it natively), OR
point Hermes at the pack without copying by adding the pack's ``roles``
directory to ``skills.external_dirs`` in ``~/.hermes/config.yaml``. Skills
loaded from a project checkout are untrusted by default; approve them with
``hermes skills trust``. Details: ``docs/howto/hermes-skill-pack.md``.

Usage (from agent-meta repo root)::

    python3 scripts/hermes_export.py --output /tmp/hermes-skillpack
    python3 scripts/hermes_export.py --output /tmp/pack --roles code-reviewer,explorer
    python3 scripts/hermes_export.py --output /tmp/pack --export-config curation.yaml
    python3 scripts/hermes_export.py --output /tmp/pack --dry-run

Design decisions (issue #527 open questions):

1. Default role set: ALL non-deprecated 1-generic templates — flat templates
   and role templates one domain folder deep (``agents/1-generic/<domain>/``,
   #820). Same skip rules as
   :func:`scripts.lib.standalone.discover_standalone_roles`
   (``_``-prefixed files are reserved resources, ``deprecated: true``
   templates are excluded). A hardcoded curated list would rot as roles are
   added/renamed; consumers filter via ``--roles`` / ``--export-config`` or
   simply ignore manifest entries they do not use.
2. Handoff schemas: the manifest carries contract NAMES (``output_contract``,
   ``input_contracts``) and schema PATHS (``input_schema``, ``output_schema``)
   from ``config/role-defaults.yaml`` — the JSON schemas themselves are NOT
   embedded. Embedding would duplicate a maintained artifact into generated
   output (drift risk); consumers resolve schemas against the agent-meta
   version pinned in ``agent-meta-version``.
3. Naming: ``hermes-skillpack`` (manifest ``format:`` key) and the script
   name stay Hermes-specific per issue #527 — the consumer is the Hermes
   Agent framework. A generic rename can be introduced later as an alias
   without changing the manifest contract.
4. Descriptions (issue #1094): the template frontmatter ``description`` wins
   over ``config/role-defaults.yaml`` — it is the user-facing role
   description and the only source for base templates without a
   role-defaults entry. Role-defaults ``description``/``short_desc`` are
   fallbacks, the role name is the last resort.

Tier sources (abstract only):

- Per-role tier: ``config/role-defaults.yaml`` ``roles.<role>.model``
  (abstract tier name), loaded via
  :func:`scripts.lib.roles.load_roles_config`. Legacy Claude aliases
  (``haiku``/``sonnet``/``opus``) are normalized the same way
  ``scripts/lib/roles.py::_resolve_tier_to_model`` does for provider-less
  contexts; ``ultra`` collapses to ``max`` (the export vocabulary caps at
  ``max``).
- ``config/tier-presets.yaml`` (tier -> model matrices) is deliberately NOT
  consulted: resolving tiers to provider model IDs would violate this
  export's no-model-IDs contract. Unknown or empty tier values fall back to
  ``balanced`` with a warning — a raw model ID must never leak into the
  output. A base template without any ``role-defaults`` entry is the
  expected state, so it defaults to ``balanced`` silently (issue #1094);
  only an existing entry with an empty/unknown ``model`` warns.

Role selection (IC-12, #800): with a project config (``--config``) the pack
uses the same ``ActiveSet`` selection as the managed Hermes plugin export, so a
role disabled in the project is not exported. A standalone run WITHOUT project
context keeps the historical "every non-deprecated 1-generic template" set --
a documented deviation (``docs/howto/hermes-skill-pack.md``).

The manifest and skill frontmatter are serialized by a small stdlib emitter
so output is byte-stable regardless of the environment. The skill-pack export
itself reads role metadata through :func:`scripts.lib.roles.load_roles_config`,
which is PyYAML-backed, so it fails closed with an install hint when PyYAML
is unavailable. ``--export-config`` parsing likewise uses PyYAML when
available (JSON configs work without it). The export is additive-only: it
never deletes pre-existing files in the output directory; regenerate into a
fresh directory to get an exact snapshot.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure the repo root is on sys.path so ``scripts.lib`` is importable
# regardless of cwd (same bootstrap pattern as scripts/se-export.py).
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    import yaml as _yaml
    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without PyYAML
    _YAML_AVAILABLE = False

from scripts.lib.config import read_version
from scripts.lib.discovery import AGENTS_DIR, GENERIC_DIR, role_path
from scripts.lib.frontmatter import is_deprecated_template, parse_frontmatter_text
from scripts.lib.io import yaml_safe_load
from scripts.lib.roles import load_roles_config
from scripts.lib.routing_source import load_routed_roles
from scripts.lib.standalone import discover_standalone_roles, render_standalone_agent

REPO_URL = "https://github.com/Popoboxxo/agent-meta"

MANIFEST_FORMAT = "hermes-skillpack"
MANIFEST_FORMAT_VERSION = "0.1.0"
MANIFEST_NOTE = (
    "Abstract tiers only — NO model IDs. Consumer resolves tier->model locally."
)

# Abstract cost tier vocabulary of the export (issue #527). Deliberately
# narrower than roles.py::_TIER_SEQUENCE: "ultra" collapses to "max".
EXPORT_TIERS = ("nano", "fast", "balanced", "powerful", "max")
DEFAULT_TIER = "balanced"

# Skill directory name; equals the SKILL.md ``name:`` field (issue #1094).
# Hermes registers skills by frontmatter name, so ``roles/<role>/`` would be
# invisible under the registered name ``agent-meta-<role>``.
_SKILL_DIR = "agent-meta-{role}"

# Legacy Claude aliases — normalized exactly like roles.py does when no
# provider context is available (roles.py::_resolve_tier_to_model fallback).
_LEGACY_TIER_MAP = {"haiku": "fast", "sonnet": "balanced", "opus": "powerful"}

# Maximum intent keywords folded into a SKILL.md description line (routing
# hint for the consumer's trigger matching; the manifest keeps the full list).
_MAX_SKILL_KEYWORDS = 8
# Hermes skill category for all exported roles (issue #1409).
_HERMES_CATEGORY = "agent-meta-roles"


# ---------------------------------------------------------------------------
# Minimal stdlib YAML emitter (deterministic, no PyYAML dependency)
# ---------------------------------------------------------------------------

def _yaml_scalar(value: str) -> str:
    """Return *value* as a double-quoted YAML scalar.

    Always quoting keeps the emitter trivially correct for strings that
    contain colons, dashes, unicode, quotes or newlines, and makes the
    manifest byte-stable across runs.
    """
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
    )
    return f'"{escaped}"'


def _yaml_key(key: str) -> str:
    """Return a mapping key unquoted when it is a safe bare YAML key."""
    if key and key[0].isalnum() and all(ch.isalnum() or ch in "-_." for ch in key):
        return key
    return _yaml_scalar(key)


def _emit_sequence_scalar(item: object) -> str:
    """Render one sequence item scalar (manifest sequences hold scalars only)."""
    if item is None:
        return "null"
    if isinstance(item, bool):
        return "true" if item else "false"
    if isinstance(item, (int, float)):
        return str(item)
    if isinstance(item, (dict, list)):
        raise TypeError(
            "Nested collections inside YAML sequences are not supported by "
            "this emitter (manifest structure guarantees scalar items)."
        )
    return _yaml_scalar(str(item))


def _emit_yaml(data: dict, indent: int = 0) -> str:
    """Serialize a dict structure as block YAML.

    Supports exactly the value types the manifest and skill frontmatter use:
    nested dicts, scalar lists, strings, booleans, numbers, null. Empty
    collections emit flow style (``{}`` / ``[]``) so mappings stay valid YAML.
    """
    pad = "  " * indent
    lines: list[str] = []
    for key, value in data.items():
        k = _yaml_key(str(key))
        if isinstance(value, dict):
            if value:
                lines.append(f"{pad}{k}:")
                lines.append(_emit_yaml(value, indent + 1))
            else:
                lines.append(f"{pad}{k}: {{}}")
        elif isinstance(value, list):
            if value:
                lines.append(f"{pad}{k}:")
                for item in value:
                    lines.append(f"{pad}- {_emit_sequence_scalar(item)}")
            else:
                lines.append(f"{pad}{k}: []")
        elif value is None:
            lines.append(f"{pad}{k}: null")
        elif isinstance(value, bool):
            lines.append(f"{pad}{k}: {'true' if value else 'false'}")
        elif isinstance(value, (int, float)):
            lines.append(f"{pad}{k}: {value}")
        else:
            lines.append(f"{pad}{k}: {_yaml_scalar(str(value))}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Abstract tier resolution (NO model IDs may reach the output)
# ---------------------------------------------------------------------------

def resolve_abstract_tier(model_value: str) -> tuple[str, str | None]:
    """Normalize a role-defaults ``model:`` value to an abstract export tier.

    Returns ``(tier, warning)`` where ``warning`` is ``None`` when the value
    mapped cleanly. Guarantees the returned tier is always a member of
    :data:`EXPORT_TIERS` — anything unresolvable (including a raw model ID)
    falls back to :data:`DEFAULT_TIER` with a warning instead of leaking a
    model ID into the export.
    """
    value = (model_value or "").strip()
    if value in EXPORT_TIERS:
        return value, None
    if value in _LEGACY_TIER_MAP:
        return _LEGACY_TIER_MAP[value], None
    if value == "ultra":
        return "max", (
            "tier 'ultra' collapsed to 'max' (export vocabulary caps at max)"
        )
    if not value:
        return DEFAULT_TIER, (
            "no abstract tier in role-defaults.yaml — defaulting to "
            f"'{DEFAULT_TIER}'"
        )
    return DEFAULT_TIER, (
        f"'{value}' is not an abstract tier (possible model ID) — defaulting "
        f"to '{DEFAULT_TIER}'; model IDs must never appear in this export"
    )


# ---------------------------------------------------------------------------
# Role metadata -> manifest/SKILL payloads
# ---------------------------------------------------------------------------

def _generic_dir(agent_meta_root: Path) -> Path:
    """Return ``<root>/agents/1-generic``, the role template container."""
    return Path(agent_meta_root) / AGENTS_DIR / GENERIC_DIR


def _role_template(agent_meta_root: Path, role: str) -> Path | None:
    """Resolve ``role`` (``role`` or ``domain/role``) to its template file.

    Delegates to :func:`scripts.lib.discovery.role_path` (#820, IC-6): a role
    one domain folder deep resolves like a flat one, flat first. An id that
    cannot be addressed (reserved ``_`` name, uppercase, path traversal) simply
    has no template instead of raising — callers turn that into a skip reason.
    """
    try:
        return role_path(agent_meta_root, role)
    except ValueError:
        return None


def _rel_source(agent_meta_root: Path, role: str) -> str:
    """Return the agent-meta-relative source path of a role template.

    This is the value the export reports as its origin (#820, IC-6):
    ``agents/1-generic/<domain>/<role>.md`` for a domain role, and the
    unchanged ``agents/1-generic/<role>.md`` for a flat one.
    """
    template = _role_template(agent_meta_root, role)
    if template is None:
        # Only a role that vanished after discovery reaches this fallback; the
        # flat form keeps the historic metadata value deterministic.
        return f"{AGENTS_DIR}/{GENERIC_DIR}/{role}.md"
    return template.relative_to(agent_meta_root).as_posix()


def _normalize_role_id(agent_meta_root: Path, role: str) -> str:
    """Map an addressable role id to the export role (the bare stem).

    ``--roles`` / export-config entries may use the address form
    ``<domain>/<role>`` (IC-1). The export itself stays flat (D8), so the stem
    is the export identity. Anything unaddressable is returned unchanged and
    reported through :func:`_skip_reason`.
    """
    if "/" not in role:
        return role
    template = _role_template(agent_meta_root, role)
    return template.stem if template is not None else role


def _role_description(role: str, entry: dict, agent_meta_root: Path) -> str:
    """Best-effort one-line description for a role.

    Priority (issue #1094): template frontmatter ``description`` ->
    role-defaults ``description`` -> ``short_desc`` -> role name. The
    template wins because it is the user-facing role description; base
    templates (e.g. provider experts) have no role-defaults entry at all.
    """
    template = _role_template(agent_meta_root, role)
    if template is not None:
        fm = parse_frontmatter_text(template.read_text(encoding="utf-8"))
        text = str(fm.get("description", "") or "").strip()
        if text:
            return text
    for source in (entry.get("description"), entry.get("short_desc")):
        text = str(source or "").strip()
        if text:
            return text
    return role


def collect_role_meta(
    role: str, agent_meta_root: Path, roles_cfg: dict
) -> tuple[dict, str | None]:
    """Assemble the manifest/skill metadata dict for one role.

    Everything is sourced from ``config/role-defaults.yaml`` (via
    ``load_roles_config``) with template-frontmatter fallbacks — nothing new
    to maintain per-role (issue #527).

    A base template without a role-defaults entry is the expected state, so
    it gets :data:`DEFAULT_TIER` without a warning (issue #1094). An existing
    entry with an empty or unknown ``model`` still warns — that is a config
    defect, not a missing entry.
    """
    roles_map = roles_cfg.get("roles") or {}
    has_entry = isinstance(roles_map, dict) and role in roles_map
    entry = roles_map.get(role, {}) if isinstance(roles_map, dict) else {}
    if not isinstance(entry, dict):
        entry = {}
    handoff = entry.get("handoff") or {}
    if not isinstance(handoff, dict):
        handoff = {}
    routing = entry.get("routing") or {}
    if not isinstance(routing, dict):
        routing = {}
    if has_entry:
        tier, warning = resolve_abstract_tier(str(entry.get("model", "") or ""))
    else:
        tier, warning = DEFAULT_TIER, None
    meta = {
        "tier": tier,
        "source": _rel_source(agent_meta_root, role),
        "description": _role_description(role, entry, agent_meta_root),
        "keywords": [str(k) for k in (routing.get("triggers") or [])],
        "output_contract": handoff.get("output_contract"),
        "input_contracts": [str(c) for c in (handoff.get("input_contracts") or [])],
        "input_schema": handoff.get("input_schema"),
        "output_schema": handoff.get("output_schema"),
    }
    return meta, warning


def _render_skill_md(role: str, meta: dict, version: str) -> str:
    """Render one role's SKILL.md (Hermes-discoverable frontmatter + usage)."""
    keywords = meta["keywords"][:_MAX_SKILL_KEYWORDS]
    description = str(meta["description"])
    if keywords:
        description = f"{description} Triggers: {', '.join(keywords)}."
    contract = meta["output_contract"]
    contract_suffix = f" (`{contract}`)" if contract else ""

    frontmatter = _emit_yaml(
        {
            "name": _SKILL_DIR.format(role=role),
            "description": description,
            "version": version,
            "metadata": {
                "agent-meta": {
                    "role": role,
                    "tier": meta["tier"],
                    "source": meta["source"],
                },
                "hermes": {
                    "category": _HERMES_CATEGORY,
                    "tags": ["agent-meta", role],
                },
            },
        }
    )

    trigger_block = ""
    if keywords:
        trigger_block = (
            "Trigger keywords: " + ", ".join(keywords) + ".\n"
        )

    body = (
        f"# agent-meta role: {role}\n"
        "\n"
        f"Generated Hermes skill export from [agent-meta]({REPO_URL}) v{version} "
        "(`scripts/hermes_export.py`, issue #527). The full persona lives in "
        "`references/persona.md` next to this file.\n"
        "\n"
        "## When to use\n"
        "\n"
        f"Delegate a task to this skill when it matches the `{role}` role "
        f"(abstract cost tier: `{meta['tier']}`).\n"
        + trigger_block +
        "\n"
        "## How to use\n"
        "\n"
        "1. Read `references/persona.md` in full and adopt it as your working "
        "role.\n"
        "2. Execute the task according to that persona — its workflow, "
        f"reflection loop and output contract{contract_suffix} are binding.\n"
        "3. Respond structured: `STATUS` / `RESULT` / `ARTIFACTS`; return "
        "artifact paths instead of dumping raw output (result-size "
        "truncation guard).\n"
        "\n"
        "## Consumer-side delegation sketch\n"
        "\n"
        "```python\n"
        "persona = open(\"references/persona.md\", encoding=\"utf-8\").read()\n"
        "delegate_task(\n"
        "    goal=\"<task summary>\",\n"
        f"    context=\"Role: {role} (tier: {meta['tier']}).\\n\\n\" + persona\n"
        "            + \"\\n\\nTASK: <t> | CONTEXT: <ctx> | CONSTRAINTS: <con>\",\n"
        ")\n"
        "```\n"
        "\n"
        "## Tier note\n"
        "\n"
        f"`tier: {meta['tier']}` is an abstract cost tier "
        "(nano | fast | balanced | powerful | max). Map tiers to concrete "
        "models consumer-side per deployment — this skill pack deliberately "
        "contains NO model IDs.\n"
        "\n"
        "---\n"
        f"Source: `{meta['source']}` (agent-meta v{version})\n"
    )
    return f"---\n{frontmatter}\n---\n\n{body}"


def _render_manifest(manifest_roles: dict, version: str) -> str:
    """Render the pack-wide manifest.yaml content (no model IDs, ever)."""
    manifest = {
        "agent-meta-version": version,
        "format": MANIFEST_FORMAT,
        "format-version": MANIFEST_FORMAT_VERSION,
        "note": MANIFEST_NOTE,
        "tier-order": list(EXPORT_TIERS),
        "roles": manifest_roles,
    }
    return _emit_yaml(manifest) + "\n"


# ---------------------------------------------------------------------------
# Export orchestration
# ---------------------------------------------------------------------------

def _skip_reason(agent_meta_root: Path, role: str) -> str:
    """Human-readable reason why a requested role is not exported.

    Template lookup goes through :func:`scripts.lib.discovery.role_path`
    (#820, IC-6), so a role in ``agents/1-generic/<domain>/`` reports the same
    reasons as a flat one. ``_``-prefixed names are reserved resources, not
    addressable role ids, and keep their dedicated message.
    """
    if "/" not in role and role.startswith("_"):
        reserved = _generic_dir(agent_meta_root) / f"{role}.md"
        if not reserved.is_file():
            return "no template in agents/1-generic/"
        return "reserved resource (underscore-prefixed)"
    source = _role_template(agent_meta_root, role)
    if source is None:
        return "no template in agents/1-generic/"
    if is_deprecated_template(source.read_text(encoding="utf-8")):
        return "template is deprecated: true"
    return "not an active 1-generic template"


def _load_export_config(path: Path) -> tuple[list[str], dict[str, str]]:
    """Load an optional curation config: ``roles: [...]``, ``tiers: {...}``.

    YAML configs need PyYAML (clean error when unavailable); JSON configs
    work with the stdlib alone. Returns ``(roles, tier_overrides)``.
    Raises FileNotFoundError / ValueError with a clear message on problems.
    """
    if not path.exists():
        raise FileNotFoundError(f"Export config not found: {path}")
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    data: object
    if suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in export config {path}: {exc}") from exc
    elif suffix in (".yaml", ".yml"):
        if not _YAML_AVAILABLE:
            raise RuntimeError(
                "--export-config with a YAML file requires PyYAML (not "
                f"installed). Pass a JSON config instead: {path}"
            )
        try:
            data = yaml_safe_load(text)
        except _yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in export config {path}: {exc}") from exc
    else:
        raise ValueError(
            f"Unsupported export-config suffix '{path.suffix}' "
            f"(use .yaml, .yml or .json): {path}"
        )

    if not isinstance(data, dict):
        raise ValueError(
            f"Export config {path}: expected a mapping at the top level, "
            f"got {type(data).__name__}."
        )
    roles_raw = data.get("roles") or []
    if isinstance(roles_raw, str):
        roles_raw = [roles_raw]
    if not isinstance(roles_raw, list):
        raise ValueError(
            f"Export config {path}: 'roles' must be a list, "
            f"got {type(roles_raw).__name__}."
        )
    roles = [str(r) for r in roles_raw]
    tiers_raw = data.get("tiers") or {}
    if not isinstance(tiers_raw, dict):
        raise ValueError(
            f"Export config {path}: 'tiers' must be a mapping (role -> tier), "
            f"got {type(tiers_raw).__name__}."
        )
    tiers = {str(r): str(t) for r, t in tiers_raw.items()}
    unknown = sorted(set(data) - {"roles", "tiers"})
    if unknown:
        print(
            f"  !  export config {path.name}: ignoring unknown key(s): "
            f"{', '.join(unknown)} (supported: roles, tiers)",
            file=sys.stderr,
        )
    return roles, tiers


def _validate_tier_overrides(tier_overrides: dict[str, str]) -> None:
    """Reject tier overrides that are not abstract tiers (model-ID leak guard)."""
    invalid = {
        role: value
        for role, value in tier_overrides.items()
        if value not in EXPORT_TIERS
    }
    if invalid:
        details = ", ".join(f"{role}: '{value}'" for role, value in invalid.items())
        raise ValueError(
            "Invalid tier override(s) — only abstract tiers "
            f"({'|'.join(EXPORT_TIERS)}) are allowed, model IDs are forbidden "
            f"in this export: {details}"
        )


def export_skill_pack(
    agent_meta_root: Path,
    output_dir: Path,
    roles: list[str] | None = None,
    tier_overrides: dict[str, str] | None = None,
    dry_run: bool = False,
    active_roles: set[str] | None = None,
) -> dict:
    """Export the Hermes skill pack into *output_dir*.

    Args:
        agent_meta_root: agent-meta repository root.
        output_dir: Target directory (created on demand; never cleaned).
        roles: Optional role filter (default: every non-deprecated
            1-generic template, flat or one domain folder deep, see module
            docstring decision #1). Entries may use the address form
            ``<domain>/<role>``; the export role stays the bare stem.
        tier_overrides: Optional ``{role: abstract_tier}`` map (validated).
        dry_run: When True, compute everything but write nothing.
        active_roles: Optional project ActiveSet role set (IC-12/AC-9). When
            given, only active roles are exported -- the same selection the
            managed plugin writer uses. ``None`` keeps the historical
            "every non-deprecated 1-generic template" set: the documented
            deviation for a standalone run without project context.

    Returns:
        Summary dict with ``written`` (relative paths), ``skipped``
        (``(role, reason)`` tuples), ``warnings``, ``roles`` (manifest role
        map) and the rendered ``manifest`` string.

    Raises:
        RuntimeError: If PyYAML is not available (fail-closed export).
        ValueError: On invalid tier overrides (non-abstract tier values).
        FileNotFoundError: If agent_meta_root has no agents/1-generic dir.
    """
    if not _YAML_AVAILABLE:
        raise RuntimeError(
            "PyYAML required for hermes skill-pack export (not installed). "
            "Install PyYAML and retry."
        )
    generic_dir = _generic_dir(agent_meta_root)
    if not generic_dir.is_dir():
        raise FileNotFoundError(
            f"Not an agent-meta root (missing {generic_dir}): {agent_meta_root}"
        )
    resolved_root = Path(agent_meta_root).resolve()
    resolved_output = Path(output_dir).resolve()
    # The repo's own scratch directory (.tmp/) is the documented export
    # target (docs/howto/hermes-skill-pack.md). Everything else inside the
    # checkout -- the root itself and every source subtree (agents/, rules/,
    # scripts/, config/, ...) -- stays protected; paths outside the repo are
    # allowed unconditionally.
    scratch_root = resolved_root / ".tmp"
    inside_repo = (
        resolved_output == resolved_root
        or resolved_root in resolved_output.parents
    )
    in_scratch = (
        resolved_output == scratch_root
        or scratch_root in resolved_output.parents
    )
    if inside_repo and not in_scratch:
        raise ValueError(
            f"Refusing to export into the source tree: {output_dir}"
        )

    overrides = dict(tier_overrides or {})
    _validate_tier_overrides(overrides)

    available = list(discover_standalone_roles(agent_meta_root))
    skipped: list[tuple[str, str]] = []
    if roles:
        wanted: list[str] = []
        for role in roles:
            stem = _normalize_role_id(agent_meta_root, role)
            if stem not in wanted:
                wanted.append(stem)
        selected = [role for role in available if role in wanted]
        skipped = [
            (role, _skip_reason(agent_meta_root, role))
            for role in wanted
            if role not in available
        ]
    else:
        selected = available

    if active_roles is not None:
        inactive = [role for role in selected if role not in active_roles]
        selected = [role for role in selected if role in active_roles]
        skipped.extend(
            (role, "inactive in the project active set (roles:/gates)")
            for role in inactive
        )

    version = read_version(agent_meta_root)
    roles_cfg = {"roles": load_routed_roles(agent_meta_root)}

    manifest_roles: dict[str, dict] = {}
    written: list[str] = []
    warnings: list[str] = []
    for role in selected:
        meta, warning = collect_role_meta(role, agent_meta_root, roles_cfg)
        if warning:
            warnings.append(f"{role}: {warning}")
        if role in overrides:
            meta["tier"] = overrides[role]

        persona = render_standalone_agent(role, agent_meta_root)
        skill_content = _render_skill_md(role, meta, version)

        skill_dir = _SKILL_DIR.format(role=role)
        rel_skill = f"roles/{skill_dir}/SKILL.md"
        rel_persona = f"roles/{skill_dir}/references/persona.md"
        manifest_roles[role] = {
            "tier": meta["tier"],
            "description": meta["description"],
            "keywords": meta["keywords"],
            "output_contract": meta["output_contract"],
            "input_contracts": meta["input_contracts"],
            "input_schema": meta["input_schema"],
            "output_schema": meta["output_schema"],
            "skill": rel_skill,
            "persona": rel_persona,
        }
        if not dry_run:
            skill_path = output_dir / "roles" / skill_dir / "SKILL.md"
            persona_path = (
                output_dir / "roles" / skill_dir / "references" / "persona.md"
            )
            skill_path.parent.mkdir(parents=True, exist_ok=True)
            skill_path.write_text(skill_content, encoding="utf-8")
            persona_path.parent.mkdir(parents=True, exist_ok=True)
            persona_path.write_text(persona, encoding="utf-8")
        written.extend([rel_skill, rel_persona])

    manifest_content = _render_manifest(manifest_roles, version)
    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "manifest.yaml").write_text(manifest_content, encoding="utf-8")
    written.append("manifest.yaml")

    return {
        "written": written,
        "skipped": skipped,
        "warnings": warnings,
        "roles": manifest_roles,
        "manifest": manifest_content,
        "dry_run": dry_run,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    """Construct the hermes_export CLI argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Export agent-meta roles as a Hermes skill pack: per-role "
            "SKILL.md + rendered persona, with abstract cost tiers only "
            "(no model IDs) in the manifest."
        ),
        epilog=(
            "Install: copy/symlink roles/ into ~/.hermes/skills/agent-meta, "
            "or add the pack's roles directory to skills.external_dirs in "
            "~/.hermes/config.yaml. Approve project skills with "
            "`hermes skills trust`. See docs/howto/hermes-skill-pack.md."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--output",
        required=True,
        metavar="DIR",
        help="Output directory for the skill pack (created on demand).",
    )
    parser.add_argument(
        "--root",
        default=None,
        metavar="DIR",
        help=(
            "agent-meta repository root (default: the repo this script "
            "lives in)."
        ),
    )
    parser.add_argument(
        "--roles",
        default="",
        metavar="ROLE[,ROLE...]",
        help=(
            "Comma-separated role filter (default: all non-deprecated "
            "1-generic roles). Overrides export-config 'roles'."
        ),
    )
    parser.add_argument(
        "--export-config",
        dest="export_config",
        default=None,
        metavar="FILE",
        help=(
            "Optional curation config (YAML needs PyYAML, JSON works "
            "without): roles: [...] and tiers: {role: nano|fast|balanced|"
            "powerful|max}."
        ),
    )
    parser.add_argument(
        "--config",
        default=None,
        metavar="FILE",
        help=(
            "Optional project config (e.g. .meta-config/project.yaml). When "
            "given, the role set is filtered through the project ActiveSet "
            "(same selection as the managed plugin export); without it the "
            "historical role set is exported (documented deviation)."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute the export and print what would be written, without writing.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the hermes_export CLI. Returns the process exit code."""
    args = _build_parser().parse_args(argv)

    root = Path(args.root).resolve() if args.root else _REPO_ROOT
    output = Path(args.output).resolve()

    roles: list[str] | None = None
    tier_overrides: dict[str, str] = {}
    active_roles: set[str] | None = None
    try:
        if args.config:
            config_path = Path(args.config).resolve()
            if not config_path.exists():
                raise FileNotFoundError(f"Project config not found: {config_path}")
            project_root = (
                config_path.parent.parent
                if config_path.parent.name == ".meta-config"
                else config_path.parent
            )
            from scripts.lib.active_set import compute_active_set
            from scripts.lib.config import load_config

            project_config = load_config(config_path)
            active_roles = set(
                compute_active_set(project_config, root, project_root).roles
            )
        if args.export_config:
            cfg_roles, tier_overrides = _load_export_config(Path(args.export_config))
            roles = cfg_roles or None
        if args.roles:
            cli_roles = [r.strip() for r in args.roles.split(",") if r.strip()]
            if cli_roles:
                roles = cli_roles
        summary = export_skill_pack(
            root,
            output,
            roles=roles,
            tier_overrides=tier_overrides,
            dry_run=args.dry_run,
            active_roles=active_roles,
        )
    except (ValueError, FileNotFoundError, RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    prefix = "[dry-run] would write " if args.dry_run else "wrote "
    for rel_path in summary["written"]:
        print(f"{prefix}{output / rel_path}")
    for role, reason in summary["skipped"]:
        print(f"skipped {role}: {reason}", file=sys.stderr)
    for warning in summary["warnings"]:
        print(f"  !  {warning}", file=sys.stderr)
    mode = " (dry-run)" if args.dry_run else ""
    print(
        f"OK: {len(summary['roles'])} role(s) exported -> {output}{mode}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
