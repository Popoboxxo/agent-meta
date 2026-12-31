"""Provider configuration loading and resolution."""
from __future__ import annotations

import copy
import json
import logging
import re
import threading
from pathlib import Path
from typing import Mapping, Optional

from .frontmatter import REFERENCE_STANDARDS_FIELD
from .io import (
    _YAML_AVAILABLE,
    SyncError,
    _load_yaml_or_json,
    load_yaml_cached,
)
from .runtime_gate import weakest_runtime_gate_tier
from .surface_view import apply_surface_profiles, resolve_runtime_gate

_logger = logging.getLogger(__name__)

#: Implicit fallback when a provider entry declares no ``surface-version``
#: (#1727). Data resolution uses this value as a map lookup key only.
_SURFACE_DEFAULT_VERSION = "v2"

PROVIDERS_CONFIG_YAML = "config/ai-providers.yaml"
_PROVIDERS_CONFIG_LEGACY = "providers.config.yaml"
_PROVIDERS_CONFIG_JSON = "providers.config.json"
PROVIDER_CAPABILITIES_YAML = "config/provider-capabilities.yaml"  # secondary source

#: Provider-map section key of each capability source document. The loaders
#: unwrap them already; the conflict/merge helpers accept both shapes (raw
#: document and unwrapped map) so tests and callers can pass either.
PROVIDERS_SECTION = "providers"
CAPABILITIES_SECTION = "capabilities"


class ProviderSourceConflict(SyncError):
    """Both capability sources declare the same provider key differently (Q6).

    ``config/ai-providers.yaml`` is the leading source; a differing duplicate
    in ``config/provider-capabilities.yaml`` is a configuration error naming
    both file locations, never a silent override in either direction.
    """


#: JSON Schema of one provider registry entry (issue #1239 / C3).
#: Validated by ``config._validate_provider_registry`` on every ``load_config``
#: (therefore by ``sync.py --validate`` and every sync). ``jsonschema`` is
#: optional: the stdlib fallback below emits the same
#: ``provider '<name>': ... '<field>'`` contract, so no new dependency is
#: introduced (ADR-0001: PyYAML stays the only runtime exception).
PROVIDER_ENTRY_SCHEMA = "schemas/provider-entry.schema.json"

try:  # optional dependency — mirrors config.py's jsonschema import
    import jsonschema as _jsonschema
    _JSONSCHEMA_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised via monkeypatch in tests
    _jsonschema = None
    _JSONSCHEMA_AVAILABLE = False


def resolve_agent_meta_root(project_root: Path) -> Path:
    """Resolve the agent-meta framework root from a project root.

    agent-meta is embedded in downstream projects as a ``.agent-meta/``
    submodule, but self-hosts inside its own checkout. Mirrors the layout
    detection every other asset lookup uses (admin-server ServiceContext.
    agent_meta_root, viz-report, consistency-check):

    1. ``project_root`` itself when it is a framework checkout
       (``agents/1-generic`` present) — self-hosting / super-admin.
    2. ``project_root/.agent-meta`` when that is a framework checkout —
       submodule layout in a downstream project.
    3. ``project_root`` as a last-resort fallback.

    Without this, a caller that omits ``agent_meta_root`` silently reads
    provider config from the PROJECT root, finds none, falls back to the
    embedded Claude-only default and mis-classifies a hook-less provider as
    Tier A (issue: live-progress-channel PR #721, Finding 1).
    """
    project_root = Path(project_root)
    if (project_root / "agents" / "1-generic").is_dir():
        return project_root
    submodule = project_root / ".agent-meta"
    if (submodule / "agents" / "1-generic").is_dir():
        return submodule
    return project_root


def explicit_primary_role(provider_config: dict, provider: str) -> str | None:
    """Declared ``primary-role`` of *provider* or ``None``.

    Returns the value only when ``provider_config[provider]['primary-role']`` is
    a non-empty ``str``. NO code default (unlike the Kimi allow-list default at
    the ``subagents-allowlist`` step) — a provider that never declares the key
    is never promoted to a primary agent implicitly (#1006, IC-1). Never raises:
    missing provider / non-dict entry / non-str / empty value -> ``None``.
    """
    entry = provider_config.get(provider) if isinstance(provider_config, dict) else None
    value = entry.get("primary-role") if isinstance(entry, dict) else None
    return value if isinstance(value, str) and value else None


def _effective_surface_version(entry: dict) -> str | None:
    """Return the entry's surface-version key, applying the v2 default (#1727).

    An absent key or the empty-string "unset" sentinel resolves to
    :data:`_SURFACE_DEFAULT_VERSION`; an explicit malformed non-string value
    returns ``None`` so callers keep the statically declared shape (fail-safe).
    """
    surface_version = entry.get("surface-version")
    if surface_version is None or surface_version == "":
        return _SURFACE_DEFAULT_VERSION
    if isinstance(surface_version, str):
        return surface_version
    return None


def _apply_surface_format_selection(provider_config: dict) -> dict:
    """Resolve ``mcp-config.format`` from ``surface-version`` + ``mcp-config.surface-formats``.

    Provider-agnostic and data-driven (SPEC-PROVIDER-AUDIT-OPENCODE-V2-2026-09-30,
    Task-4 addendum / design §3.1/§3.4, DECISION-7): for every provider whose
    ``mcp-config`` block declares a ``surface-formats`` mapping AND whose
    ``surface-version`` value is a key of that mapping, the declared ``format``
    is replaced with the mapped value. The writer still dispatches on the
    resolved ``mcp-config.format`` value ONLY and never reads ``surface-version``.

    Providers without the map, without an ``mcp-config`` block, or with a
    ``surface-version`` absent from the map keep their statically declared
    ``format`` byte-for-byte (the declared value is the fallback). The mapping
    is looked up by value — no provider-name literal is involved. Returns the
    same mapping object with per-entry ``mcp-config`` dicts updated in place.
    """
    if not isinstance(provider_config, dict):
        return provider_config
    for entry in provider_config.values():
        if not isinstance(entry, dict):
            continue
        mcp_config = entry.get("mcp-config")
        if not isinstance(mcp_config, dict):
            continue
        surface_formats = mcp_config.get("surface-formats")
        if not isinstance(surface_formats, dict) or not surface_formats:
            continue
        surface_version = _effective_surface_version(entry)
        if surface_version is None or surface_version not in surface_formats:
            continue
        selected_format = surface_formats[surface_version]
        if isinstance(selected_format, str) and selected_format:
            mcp_config["format"] = selected_format
    return provider_config


def _apply_surface_mechanism_selection(provider_config: dict) -> dict:
    """Resolve ``agent-transform.frontmatter-mechanism`` from ``surface-version``.

    Analogous to :func:`_apply_surface_format_selection` (SPEC-PROVIDER-AUDIT-
    OPENCODE-V2-2026-09-30, §3.4/DECISION-7): for every provider whose
    ``agent-transform`` block declares a ``surface-mechanisms`` mapping AND
    whose ``surface-version`` value is a key of that mapping, the declared
    ``frontmatter-mechanism`` is replaced with the mapped value. The transform
    writer still dispatches on the resolved ``frontmatter-mechanism`` value ONLY
    and never reads ``surface-version``.

    Providers without the map, without an ``agent-transform`` block, or with a
    ``surface-version`` absent from the map keep their statically declared
    ``frontmatter-mechanism`` byte-for-byte (the declared value is the
    fallback). The mapping is looked up by value — no provider-name literal is
    involved. Returns the same mapping object with per-entry ``agent-transform``
    dicts updated in place.
    """
    if not isinstance(provider_config, dict):
        return provider_config
    for entry in provider_config.values():
        if not isinstance(entry, dict):
            continue
        transform = entry.get("agent-transform")
        if not isinstance(transform, dict):
            continue
        surface_mechanisms = transform.get("surface-mechanisms")
        if not isinstance(surface_mechanisms, dict) or not surface_mechanisms:
            continue
        surface_version = _effective_surface_version(entry)
        if surface_version is None or surface_version not in surface_mechanisms:
            continue
        selected_mechanism = surface_mechanisms[surface_version]
        if isinstance(selected_mechanism, str) and selected_mechanism:
            transform["frontmatter-mechanism"] = selected_mechanism
    return provider_config


def _apply_surface_aux_selection(provider_config: dict) -> dict:
    """Resolve auxiliary surface values from ``surface-version``.

    SPEC-OPENCODE-V2-SUPPORT-2026-10-22 §3.1 (plan Task 6; AC-B12 resolution,
    AC-D7 resolution). Two generic per-surface maps are resolved with the same
    lookup-by-value pattern as :func:`_apply_surface_format_selection`:

    - ``entry["cli-files"][<surface-version>]`` → flat ``entry["cli_file"]``
      (the committed CLI settings filename for that surface);
    - ``entry["surface-plugin-protocols"][<surface-version>]`` → flat
      ``entry["plugin_protocol"]`` (the verified plugin runtime protocol);
    - ``entry["surface-has-plugins"][<surface-version>]`` → flat
      ``entry["has_plugins"]`` (the capability flag of that surface);
    - ``entry["agent-transform"]["surface-model-patterns"][<surface-version>]``
      → ``entry["agent-transform"]["model-pattern"]`` (the model-id contract);
    - ``entry["agent-transform"]["surface-provenance-strip-fields"][<surface-version>]``
      → **unioned** into ``entry["frontmatter_strip_fields"]`` (#1464): the keys
      that leave the provider frontmatter and move into the single
      ``agent-meta-provenance`` comment on that surface. Unioned, not replaced,
      so an entry-level declaration survives; resolved BEFORE the model-pattern
      block, whose ``continue`` would otherwise skip it (spec R4).

    The plugin maps are the C3 activation channel: the static ``has_plugins``
    stays ``false`` so a surface without an entry (``v1``) never resolves to
    tier ``plugin`` (spec §3.1 B-1 / B-D7). Both values are type-checked; a
    malformed map value leaves the statically declared key untouched.

    Providers without the map, without the relevant block, or whose
    ``surface-version`` is not a key of the map keep their statically declared
    ``cli_file`` / ``model-pattern`` byte-for-byte (fail-safe, never raises —
    a missing surface key is not an error). The mapping is looked up by value,
    so no provider-name literal and no ``surface-version`` comparison is
    involved; the writers dispatch on the resolved ``cli_file`` /
    ``model-pattern`` values only.

    Returns the same mapping object with per-entry dicts updated in place.
    """
    if not isinstance(provider_config, dict):
        return provider_config
    for entry in provider_config.values():
        if not isinstance(entry, dict):
            continue
        surface_version = _effective_surface_version(entry)
        if surface_version is None:
            continue
        cli_files = entry.get("cli-files")
        if isinstance(cli_files, dict) and cli_files:
            selected_cli_file = cli_files.get(surface_version)
            if isinstance(selected_cli_file, str) and selected_cli_file:
                entry["cli_file"] = selected_cli_file
        plugin_protocols = entry.get("surface-plugin-protocols")
        if isinstance(plugin_protocols, dict) and plugin_protocols:
            selected_protocol = plugin_protocols.get(surface_version)
            if isinstance(selected_protocol, str) and selected_protocol:
                entry["plugin_protocol"] = selected_protocol
        has_plugins_by_surface = entry.get("surface-has-plugins")
        if (
            isinstance(has_plugins_by_surface, dict)
            and has_plugins_by_surface
            and isinstance(has_plugins_by_surface.get(surface_version), bool)
        ):
            entry["has_plugins"] = has_plugins_by_surface[surface_version]
        transform = entry.get("agent-transform")
        if not isinstance(transform, dict):
            continue
        # #1464 (IC-2a): the surface-scoped provenance strip map resolves INTO
        # `frontmatter_strip_fields` — deliberately BEFORE the model-pattern
        # block below, whose `continue` would otherwise skip this branch for
        # every provider without `surface-model-patterns` (spec R4). The union
        # is required because `strip_fields` has TWO consumers:
        # `build_frontmatter` (which writes the single provenance comment) and
        # the native v2 builder (which must not write a second one). Carrying
        # the keys on a separate channel made `build_frontmatter` see only the
        # quiet `reference_standards` default and emit NO comment at all
        # (spec F1/N1).
        provenance_map = transform.get("surface-provenance-strip-fields")
        if isinstance(provenance_map, dict) and provenance_map:
            selected_keys = provenance_map.get(surface_version)
            if isinstance(selected_keys, (list, tuple)):
                keys = [
                    key for key in selected_keys
                    if isinstance(key, str) and key
                ]
                if keys:
                    declared = entry.get("frontmatter_strip_fields")
                    unioned = (
                        list(declared)
                        if isinstance(declared, (list, tuple))
                        else []
                    )
                    for key in keys:
                        if key not in unioned:
                            unioned.append(key)
                    entry["frontmatter_strip_fields"] = unioned
        model_patterns = transform.get("surface-model-patterns")
        if not isinstance(model_patterns, dict) or not model_patterns:
            continue
        selected_pattern = model_patterns.get(surface_version)
        if isinstance(selected_pattern, str) and selected_pattern:
            transform["model-pattern"] = selected_pattern
    return provider_config


#: Value type per allow-listed override key. Used instead of an inline
#: ``key == "surface-version"`` branch so the override stays data-driven and
#: never appears as a surface-version comparison (AC-23 guard).
_SURFACE_OVERRIDE_TYPES: dict[str, type] = {
    "surface-version": str,
    "agent-discovery": bool,
}

#: Project ``provider-options.<Provider>`` keys copied onto the matching
#: registry entry before surface resolution (D1 allow-list). Provider-neutral:
#: the keys name the surface channel, never a provider. Derived from the type
#: map so the allow-list and its validators cannot drift apart.
_SURFACE_OVERRIDE_KEYS: tuple[str, ...] = tuple(_SURFACE_OVERRIDE_TYPES)

#: ``surface-version`` values that are the implicit default / no-op. Kept as a
#: module constant (not an inline literal) so the REV-R5 check below never pairs
#: a surface-version literal with a comparison — the AC-23 guard scans
#: comparison nodes for the surface-version domain literals regardless of
#: variable naming.
_SURFACE_DEFAULT_VERSIONS: frozenset[str] = frozenset(
    {"", _SURFACE_DEFAULT_VERSION}
)


def _apply_project_surface_overrides(
    provider_config: dict, project_config: dict | None
) -> dict:
    """Copy allow-listed project ``provider-options`` surface keys onto the registry.

    SPEC-ADMIN-UI-OPENCODE-SURFACE-AMENDMENT-2026-10-03, D1/D2. Iterates the
    project's ``provider-options`` mapping and, for every provider that also
    exists in *provider_config*, copies only the :data:`_SURFACE_OVERRIDE_KEYS`
    that are present. No provider-name literal is involved — the loop is over
    the data.

    Contract (fail-safe, never raises; mirrors
    :func:`resolve_frontmatter_strip_fields`):

    - *project_config* not a dict, or no ``provider-options`` dict → no-op;
    - a provider not present in *provider_config* is skipped;
    - a non-dict ``options`` value is skipped;
    - ``surface-version`` is copied only when it is a non-empty string;
    - ``agent-discovery`` is copied only when it is a bool;
    - non-allow-listed keys are never copied (``frontmatter-*`` stay handled by
      :func:`resolve_frontmatter_strip_fields`).

    Returns the SAME mapping with per-entry dicts updated in place.
    """
    if not isinstance(provider_config, dict) or not isinstance(project_config, dict):
        return provider_config
    project_options = project_config.get("provider-options")
    if not isinstance(project_options, dict):
        return provider_config

    for provider, options in project_options.items():
        if not isinstance(options, dict):
            continue
        entry = provider_config.get(provider)
        if not isinstance(entry, dict):
            continue
        for key in _SURFACE_OVERRIDE_KEYS:
            if key not in options:
                continue
            expected = _SURFACE_OVERRIDE_TYPES.get(key)
            value = options[key]
            if expected is None or not isinstance(value, expected):
                continue
            if isinstance(value, str) and not value:
                continue
            entry[key] = value
    return provider_config


def _surface_version_warnings(provider_config: dict) -> list[str]:
    """REV-R5 warnings: non-default ``surface-version`` without a format map.

    SPEC-ADMIN-UI-OPENCODE-SURFACE-AMENDMENT-2026-10-03 §3.1. A provider that
    declares an explicit, non-default ``surface-version`` but no
    ``mcp-config.surface-formats`` mapping cannot resolve it (the resolver is
    fail-safe and keeps the declared shape). That is a reject-or-warn pair —
    the server rejects it, and sync/check must surface it as a WARNING finding
    instead of silently passing. Returns one message per offending provider;
    an empty list means no provider is affected. Never raises.
    """
    warnings: list[str] = []
    if not isinstance(provider_config, dict):
        return warnings
    for provider, entry in provider_config.items():
        if not isinstance(entry, dict):
            continue
        surface_version = entry.get("surface-version")
        if not isinstance(surface_version, str) or surface_version in _SURFACE_DEFAULT_VERSIONS:
            continue
        mcp_config = entry.get("mcp-config")
        surface_formats = (
            mcp_config.get("surface-formats") if isinstance(mcp_config, dict) else None
        )
        if isinstance(surface_formats, dict) and surface_formats:
            if surface_version in surface_formats:
                continue
            detail = (
                f"surface-version '{surface_version}' is not a key of "
                "mcp-config.surface-formats"
            )
        else:
            detail = (
                f"surface-version '{surface_version}' is declared without an "
                "mcp-config.surface-formats map"
            )
        warnings.append(
            f"provider '{provider}': {detail} — the declared "
            "surface stays unchanged; add surface-formats or use the default v2."
        )
    return warnings


def load_providers_config(
    agent_meta_root: Path, project_config: dict | None = None
) -> dict:
    """Load config/ai-providers.yaml with fallback to legacy paths.

    The returned registry is normalized once so ``mcp-config.format`` already
    reflects the ``surface-version`` selection (see
    ``_apply_surface_format_selection``), ``agent-transform.frontmatter-
    mechanism`` reflects the ``surface-version`` selection (see
    ``_apply_surface_mechanism_selection``) and the auxiliary surface values
    (``cli_file``, ``agent-transform.model-pattern``) reflect it too (see
    ``_apply_surface_aux_selection``); the writers never read
    ``surface-version``.

    When *project_config* is given, the project ``provider-options`` surface
    overrides and the selected ``surface-profile`` (#1411, see
    ``lib.surface_view``; an unknown profile raises ``UnknownSurfaceProfile``)
    are applied **before** surface resolution (D1/D2) so every consumer of the
    resolved config agrees. ``project_config=None`` (the
    default) is a strict no-op that keeps the default (v2) output byte-stable;
    an explicit ``surface-version: v1`` keeps the v1 output byte-frozen (D5).
    """
    if not _YAML_AVAILABLE and (agent_meta_root / PROVIDERS_CONFIG_YAML).exists():
        # SR-A-16: without PyYAML the registry would silently degrade to the
        # Claude-only fallback below and the sync would "succeed" with the
        # wrong provider set. The registry is the framework's source of truth.
        raise SyncError(
            f"PyYAML is required to read {PROVIDERS_CONFIG_YAML} -- "
            "install it (pip install pyyaml) for the interpreter running sync.py."
        )
    data, _ = _load_yaml_or_json(
        agent_meta_root / PROVIDERS_CONFIG_YAML,
        agent_meta_root / _PROVIDERS_CONFIG_LEGACY,
        agent_meta_root / _PROVIDERS_CONFIG_JSON,
    )
    if not data:
        # Minimal fallback — fires only when ai-providers.yaml is missing
        # entirely. Mirrors *most* of the current Claude provider schema
        # (identity, capability flags, `capabilities` list,
        # `model-tiers`/`model-aliases`) so downstream code that reads e.g. caps
        # or tiers does not trip over partial data. Five fields are intentionally
        # absent (#492): `orchestrator_hint`, `settings_local_file`,
        # `settings_local_template`, `isolation-dirs`, `mcp-config`. Every read
        # site uses `.get()` defaults, so the gap degrades gracefully (MCP stays
        # disabled, the generic orchestrator_hint applies) instead of crashing.
        # Keeping field names in sync with config/ai-providers.yaml::Claude
        # remains a manual convention, not enforced.
        return {
            "Claude": {
                "agents_dir": ".claude/agents",
                "agent_ext": ".md",
                "context_file": "CLAUDE.md",
                "context_template": "templates/configs/CLAUDE.project-template.md",
                "has_dedicated_context_file": True,
                "has_rules": True,
                "has_hooks": True,
                "hook_protocol": "claude-code-json",
                "hook_product": "claude-code",
                "has_commands": True,
                "has_settings": True,
                "capabilities": [
                    "agents",
                    "rules",
                    "hooks",
                    "commands",
                    "settings",
                    "snippets",
                    "skills",
                    "context-managed-block",
                    "artifacts",
                    "checkpoints",
                    "mcp",
                ],
                "artifact_dir": ".claude/artifacts",
                "checkpoint_dir": ".meta-viz",
                "settings_file": ".claude/settings.json",
                "settings_template": "templates/configs/CLAUDE.settings-template.json",
                "skills_dir": ".claude/skills",
                "snippets_dir": ".claude/snippets",
                "pending_tasks_file": ".claude/pending-tasks.md",
                "extension_dir": ".claude/3-project",
                "gitignore_entries": [
                    ".claude/settings.local.json",
                    ".claude/agent-memory-local/",
                    ".claude/pending-tasks.md",
                    "CLAUDE.local.md",
                    "CLAUDE.personal.md",
                    "sync.log",
                    ".mcp.json",
                ],
                "model-tiers": {
                    "nano": "claude-haiku-5-5",
                    "fast": "claude-haiku-5-5",
                    "balanced": "claude-sonnet-5-6",
                    "powerful": "claude-opus-5-6",
                    "max": "claude-opus-5-6",
                },
                "model-aliases": {
                    "haiku": "claude-haiku-5-5",
                    "sonnet": "claude-sonnet-5-6",
                    "opus": "claude-opus-5-6",
                },
            }
        }
    providers = data.get("providers", data)
    if project_config is not None:
        providers = _apply_project_surface_overrides(providers, project_config)
        # #1411 (ADR-B): the selected surface profile overlays the entry after
        # the explicit project overrides (profile wins) and before the
        # surface-version resolution; no selection = strict no-op.
        providers = apply_surface_profiles(providers, project_config)
        # #1700: remember the project provider-options so every capability
        # consumer (which receives only the framework root) resolves the same
        # effective overlay without a signature change across all callers.
        set_active_project_config(agent_meta_root, project_config)
    providers = _apply_surface_format_selection(providers)
    providers = _apply_surface_mechanism_selection(providers)
    return _apply_surface_aux_selection(providers)


#: Project ``provider-options.<Provider>`` key carrying the opt-in capability
#: overlay (#1700): ``provider-options.<Provider>.capabilities.<flag>: true``.
CAPABILITY_OVERLAY_OPTION = "capabilities"

#: Top-level key in ``config/provider-capabilities.yaml`` listing the explicit
#: project-overridable opt-in capability flags (#1700).
_OPT_IN_CAPABILITIES_KEY = "opt_in_capabilities"

#: Project schema file used to derive the known ``provider-options.<P>`` keys
#: for the unknown-option WARNING (#1700).
_PROJECT_CONFIG_SCHEMA = "config/project-config.schema.json"

#: Fallback set when the schema cannot be read (kept in sync with the modeled
#: provider blocks plus the #1700 capability overlay key).
_PROVIDER_OPTION_KEYS_FALLBACK: frozenset[str] = frozenset({
    "agent-discovery",
    "agent-frontmatter",
    "capabilities",
    "cli",
    "command-frontmatter",
    "experimental-subagent-depth",
    "experimental-todo",
    "frontmatter-keep-fields",
    "frontmatter-strip-fields",
    "generate-prompts",
    "instructions",
    "model-variants",
    "prompt-mode",
    "providers",
    "skill-autoinvoke",
    "skill-disable-model-invocation",
    "subagent-fields",
    "surface-profile",
    "surface-version",
    "validate-allowed-keys",
})

#: Framework root -> shallow project-options snapshot for the active config
#: (#1700). Only ``provider-options`` is stored (the overlay source); the map
#: is process-scoped so sync, --validate and standalone callers that only pass
#: ``agent_meta_root`` all see the same effective capability view.
#:
#: Lifecycle: registered by config loading / ``load_providers_config`` via
#: :func:`set_active_project_config` (deep copy on write, replaced wholesale on
#: the next registration), cleared by a project config without
#: ``provider-options`` or explicitly via :func:`clear_active_project_config`.
#: Reads return deep copies so callers can never mutate the snapshot.
_ACTIVE_PROJECT_OPTIONS: dict[str, dict] = {}
_ACTIVE_PROJECT_OPTIONS_LOCK = threading.Lock()


def _root_key(agent_meta_root: Path) -> str:
    try:
        return str(Path(agent_meta_root).resolve())
    except OSError:
        return str(agent_meta_root)


def set_active_project_config(
    agent_meta_root: Path, project_config: dict | None
) -> None:
    """Register the active project's ``provider-options`` for *agent_meta_root*.

    Called once from config loading and from :func:`load_providers_config`
    whenever a project config is supplied. A project config without a
    ``provider-options`` mapping clears the snapshot (strict no-op default,
    byte-identical output). A later registration for the same framework root
    replaces the previous snapshot wholesale. The stored value is a deep copy,
    so mutating *project_config* afterwards has no effect. Never raises.
    """
    key = _root_key(agent_meta_root)
    options = project_config.get("provider-options") if isinstance(project_config, dict) else None
    if not isinstance(options, dict) or not options:
        with _ACTIVE_PROJECT_OPTIONS_LOCK:
            _ACTIVE_PROJECT_OPTIONS.pop(key, None)
        return
    snapshot = copy.deepcopy({"provider-options": options})
    with _ACTIVE_PROJECT_OPTIONS_LOCK:
        _ACTIVE_PROJECT_OPTIONS[key] = snapshot


def clear_active_project_config(agent_meta_root: Path | None = None) -> None:
    """Clear the registered project-options snapshot (all roots or one root).

    Tests and long-lived processes that switch projects call this explicitly;
    the next :func:`load_provider_capabilities` then returns the base registry.
    """
    with _ACTIVE_PROJECT_OPTIONS_LOCK:
        if agent_meta_root is None:
            _ACTIVE_PROJECT_OPTIONS.clear()
        else:
            _ACTIVE_PROJECT_OPTIONS.pop(_root_key(agent_meta_root), None)


def _active_project_config(agent_meta_root: Path) -> dict | None:
    with _ACTIVE_PROJECT_OPTIONS_LOCK:
        snapshot = _ACTIVE_PROJECT_OPTIONS.get(_root_key(agent_meta_root))
        return copy.deepcopy(snapshot) if snapshot is not None else None


def _load_provider_capabilities_document(agent_meta_root: Path) -> dict:
    """Read the raw ``config/provider-capabilities.yaml`` document (cached)."""
    data = load_yaml_cached(
        Path(agent_meta_root) / PROVIDER_CAPABILITIES_YAML,
        on_error="default",
        default={},
    )
    return data if isinstance(data, dict) else {}


def _load_base_provider_capabilities(agent_meta_root: Path) -> dict:
    """Read the framework ``capabilities:`` map WITHOUT the project overlay."""
    data = _load_provider_capabilities_document(agent_meta_root)
    caps = data.get("capabilities", {})
    return copy.deepcopy(caps) if isinstance(caps, dict) else {}


def opt_in_capability_flags(agent_meta_root: Path) -> frozenset[str]:
    """Return the explicit project-overridable opt-in allowlist (#1700).

    Read from the top-level ``opt_in_capabilities:`` list in
    ``config/provider-capabilities.yaml``. The list is authoritative metadata:
    a capability key is overridable only when it is named there. Factual
    harness capabilities (``route_intent_tool``, ``supports-permission-deny``,
    ``runtime_gate``, ``*_verified_state``, ...) can therefore never be forged
    by a value-derived heuristic, even when every provider currently declares
    them ``false``. Missing or malformed metadata fails closed (empty list).
    """
    data = _load_provider_capabilities_document(agent_meta_root)
    listed = data.get(_OPT_IN_CAPABILITIES_KEY)
    if not isinstance(listed, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(
        item for item in listed if isinstance(item, str) and item
    )


def _has_capability_overlay(project_config: object) -> bool:
    """True when *project_config* declares at least one capability overlay."""
    if not isinstance(project_config, Mapping):
        return False
    project_options = project_config.get("provider-options")
    if not isinstance(project_options, Mapping):
        return False
    return any(
        isinstance(options, Mapping) and CAPABILITY_OVERLAY_OPTION in options
        for options in project_options.values()
    )


def _project_capability_overlay(
    agent_meta_root: Path, base_capabilities: Mapping, project_config: object
) -> tuple[dict[str, dict[str, bool]], list[str]]:
    """Compute the allow-listed capability overlay and its warnings (#1700).

    Reads ``provider-options.<P>.capabilities`` only. Returns
    ``(provider -> {flag: bool}, warnings)``. Non-mapping overlay values,
    unknown providers, non-allow-listed (factual) keys and non-boolean values
    are ignored with a warning; never raises.
    """
    applied: dict[str, dict[str, bool]] = {}
    warnings: list[str] = []
    if not isinstance(project_config, Mapping):
        return applied, warnings
    project_options = project_config.get("provider-options")
    if not isinstance(project_options, Mapping):
        return applied, warnings
    allowlist = opt_in_capability_flags(agent_meta_root)
    for provider in sorted(project_options, key=str):
        options = project_options.get(provider)
        if not isinstance(options, Mapping) or CAPABILITY_OVERLAY_OPTION not in options:
            continue
        overlay = options.get(CAPABILITY_OVERLAY_OPTION)
        if not isinstance(overlay, Mapping):
            warnings.append(
                f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION} must be "
                f"a mapping of flag -> boolean (got {type(overlay).__name__}) — ignored"
            )
            continue
        entry = base_capabilities.get(provider) if isinstance(base_capabilities, Mapping) else None
        if not isinstance(entry, Mapping):
            warnings.append(
                f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION}: "
                f"provider '{provider}' has no entry in {PROVIDER_CAPABILITIES_YAML} — ignored"
            )
            continue
        changes: dict[str, bool] = {}
        for flag in sorted(overlay, key=str):
            value = overlay[flag]
            if not isinstance(flag, str) or flag not in allowlist:
                warnings.append(
                    f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION}.{flag}: "
                    f"'{flag}' is not an opt-in capability flag (factual capabilities "
                    "cannot be overridden) — ignored"
                )
                continue
            if flag not in entry:
                warnings.append(
                    f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION}.{flag}: "
                    f"'{flag}' is not declared for provider '{provider}' — ignored"
                )
                continue
            if not isinstance(value, bool):
                warnings.append(
                    f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION}.{flag} "
                    f"must be a boolean (got {type(value).__name__}) — ignored"
                )
                continue
            changes[flag] = value
        if changes:
            applied[str(provider)] = changes
    return applied, warnings


def _schema_provider_option_blocks(agent_meta_root: Path) -> dict | None:
    """``provider-options`` provider blocks from the project schema.

    Returns ``None`` when the schema is missing/unreadable (callers fall back
    to the static key set); an empty dict is a valid (empty) schema tree.
    """
    schema_path = Path(agent_meta_root) / _PROJECT_CONFIG_SCHEMA
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        provider_blocks = schema["properties"]["provider-options"]["properties"]
    except (KeyError, TypeError):
        return None
    return provider_blocks if isinstance(provider_blocks, dict) else {}


def _registered_provider_option_names(
    agent_meta_root: Path, provider_blocks: Mapping | None
) -> frozenset[str]:
    """Provider names known to the project schema and/or capability registry."""
    names = set(_load_base_provider_capabilities(agent_meta_root).keys())
    if isinstance(provider_blocks, Mapping):
        names.update(str(name) for name in provider_blocks)
    return frozenset(names)


def known_provider_option_keys_by_provider(
    agent_meta_root: Path,
) -> dict[str, frozenset[str]] | None:
    """Per-provider known ``provider-options.<P>`` keys from the schema.

    A key is valid only for the provider block that declares it (the former
    union allowed e.g. ``provider-options.Hermes.surface-version`` silently).
    Registered providers without a schema block are restricted to the #1700
    ``capabilities`` overlay key. Returns ``None`` when the schema cannot be
    read so callers can fall back to the static union.
    """
    provider_blocks = _schema_provider_option_blocks(agent_meta_root)
    if provider_blocks is None:
        return None
    known: dict[str, frozenset[str]] = {}
    for name, block in provider_blocks.items():
        keys: set[str] = {CAPABILITY_OVERLAY_OPTION}
        if isinstance(block, dict) and isinstance(block.get("properties"), dict):
            keys.update(str(key) for key in block["properties"])
        known[str(name)] = frozenset(keys)
    for name in _registered_provider_option_names(agent_meta_root, provider_blocks):
        known.setdefault(name, frozenset({CAPABILITY_OVERLAY_OPTION}))
    return known


def known_provider_option_keys(agent_meta_root: Path) -> frozenset[str]:
    """Union of all known ``provider-options.<P>`` option keys.

    Union of the per-provider schema blocks (plus the #1700 ``capabilities``
    overlay key); falls back to a static set when the schema is
    missing/unreadable. Per-provider validation uses
    :func:`known_provider_option_keys_by_provider`.
    """
    by_provider = known_provider_option_keys_by_provider(agent_meta_root)
    if by_provider is None:
        return _PROVIDER_OPTION_KEYS_FALLBACK | {CAPABILITY_OVERLAY_OPTION}
    keys: set[str] = set()
    for provider_keys in by_provider.values():
        keys.update(provider_keys)
    return frozenset(keys)


def provider_option_warnings(
    agent_meta_root: Path, project_config: dict | None
) -> list[str]:
    """Warnings for ignored/unknown ``provider-options`` entries (#1700).

    Covers unknown provider names, unknown ``provider-options.<P>.<key>``
    names (validated per provider, not against the union of all blocks),
    non-mapping provider blocks and invalid/factual/non-boolean entries inside
    the ``capabilities`` project overlay. Never raises; deterministic order.
    """
    if not isinstance(project_config, Mapping):
        return []
    warnings: list[str] = []
    project_options = project_config.get("provider-options")
    if not isinstance(project_options, Mapping) or not project_options:
        return warnings
    provider_blocks = _schema_provider_option_blocks(agent_meta_root)
    known_by_provider = known_provider_option_keys_by_provider(agent_meta_root)
    provider_names = _registered_provider_option_names(agent_meta_root, provider_blocks)
    fallback_known = _PROVIDER_OPTION_KEYS_FALLBACK | {CAPABILITY_OVERLAY_OPTION}
    allowlist: frozenset[str] | None = None
    for provider in sorted(project_options, key=str):
        provider_name = str(provider)
        options = project_options.get(provider)
        if provider_names and provider_name not in provider_names:
            warnings.append(
                f"provider-options.{provider}: unknown provider '{provider}' — ignored"
            )
            continue
        if not isinstance(options, Mapping):
            warnings.append(
                f"provider-options.{provider} must be a mapping of option -> value "
                f"(got {type(options).__name__}) — ignored"
            )
            continue
        if known_by_provider is None:
            known = fallback_known
        else:
            known = known_by_provider.get(
                provider_name, frozenset({CAPABILITY_OVERLAY_OPTION})
            )
        for key in sorted(options, key=str):
            if not isinstance(key, str) or key in known:
                continue
            if allowlist is None:
                allowlist = opt_in_capability_flags(agent_meta_root)
            if key in allowlist:
                warnings.append(
                    f"provider-options.{provider}.{key}: unknown provider option — "
                    f"opt-in capabilities are enabled via "
                    f"provider-options.{provider}.{CAPABILITY_OVERLAY_OPTION}.{key} "
                    "(ignored)"
                )
            else:
                warnings.append(
                    f"provider-options.{provider}.{key}: unknown provider option — ignored"
                )
    if _has_capability_overlay(project_config):
        base_caps = _load_base_provider_capabilities(agent_meta_root)
        _, overlay_warnings = _project_capability_overlay(
            agent_meta_root, base_caps, project_config
        )
        warnings.extend(overlay_warnings)
    return sorted(warnings)


def load_provider_capabilities(
    agent_meta_root: Path, project_config: dict | None = None
) -> dict:
    """Load the `capabilities:` block of config/provider-capabilities.yaml.

    Secondary capability source (Q6): it only *adds* keys to the entries of
    ``config/ai-providers.yaml`` (see :func:`merge_capability_sources`); a key
    both sources declare with different values is a conflict, not an override.

    Framework config; a missing or malformed file yields ``{}`` (optional-file
    semantics — callers fall back to ai-providers.yaml).

    Issue #1700: when *project_config* (or the active project config
    registered by config loading / :func:`load_providers_config`) carries
    ``provider-options.<P>.capabilities``, the allow-listed opt-in flags are
    overlaid **before** returning, so every consumer of the capability
    registry sees the same effective view. Factual capabilities remain
    non-overridable; no project overlay = byte-identical base copy.

    Stat-cached (`load_yaml_cached`): the context hard-cap guard and the
    delegation engine otherwise re-parse this file hundreds of times per sync,
    which dominated sync wall-clock on slow interpreters (multi-provider sync
    breached its 300 s test limit on Python 3.9).

    The result is an isolated deep copy, so callers may mutate it without
    touching the shared parse cache.
    """
    caps = _load_base_provider_capabilities(agent_meta_root)
    effective_config = (
        project_config if project_config is not None
        else _active_project_config(agent_meta_root)
    )
    if not isinstance(effective_config, Mapping):
        return caps
    if not _has_capability_overlay(effective_config):
        return caps
    applied, _ = _project_capability_overlay(
        agent_meta_root, caps, effective_config
    )
    for provider, changes in applied.items():
        entry = caps.get(provider)
        if isinstance(entry, dict):
            entry.update(changes)
    return caps


def _mapping_section(document: object, section: str) -> Mapping:
    """Provider map of a registry document (``<section>:`` wrapper or bare map)."""
    if not isinstance(document, Mapping):
        return {}
    nested = document.get(section)
    if isinstance(nested, Mapping):
        return nested
    return document


def _provider_source_conflict(provider: object, key: str, leading: object,
                              secondary: object) -> str:
    """Conflict message naming both file locations, both YAML paths and both values."""
    return (
        f"provider {provider!r}: key {key!r} conflicts between sources — "
        f"{PROVIDERS_CONFIG_YAML} {PROVIDERS_SECTION}.{provider}.{key}={leading!r} "
        f"(leading source, Q6) vs {PROVIDER_CAPABILITIES_YAML} "
        f"{CAPABILITIES_SECTION}.{provider}.{key}={secondary!r}"
    )


def provider_source_conflicts(
    provider_config: Mapping, capabilities: Mapping
) -> list[str]:
    """Messages for every key the two capability sources declare differently.

    ``config/ai-providers.yaml`` is the leading capability source (Q6); the
    capability matrix may only *add* keys. A key present in both with identical
    values is not a conflict (the merge is a no-op). Providers declared only in
    the capability matrix, and non-mapping entries, are skipped — they have no
    pair of locations to compare. Deterministic order (provider, then key).
    """
    leading = _mapping_section(provider_config, PROVIDERS_SECTION)
    secondary = _mapping_section(capabilities, CAPABILITIES_SECTION)
    messages: list[str] = []
    for provider in sorted(leading, key=str):
        entry = leading[provider]
        caps = secondary.get(provider)
        if not isinstance(entry, Mapping) or not isinstance(caps, Mapping):
            continue
        for key in sorted(caps, key=str):
            if key in entry and entry[key] != caps[key]:
                messages.append(
                    _provider_source_conflict(provider, str(key), entry[key], caps[key])
                )
    return messages


def merge_capability_sources(provider_config: Mapping, capabilities: Mapping) -> dict:
    """Merge the two capability sources, ``ai-providers.yaml`` leading (Q6).

    Every ``config/ai-providers.yaml`` value is copied verbatim and is never
    overridden; a ``config/provider-capabilities.yaml`` key is added only where
    the registry entry has no value yet. A differing duplicate raises
    :class:`ProviderSourceConflict` naming both file locations — the check runs
    before the merge, so a conflict never yields a partial result and is never
    resolved silently in either direction.

    Fail-safe on shape only: a non-mapping document, entry or capability block
    is skipped (mirrors the previous merge behaviour); missing files are the
    loaders' business (they return ``{}``).
    """
    conflicts = provider_source_conflicts(provider_config, capabilities)
    if conflicts:
        header = "provider capability sources conflict ({} conflict(s))".format(
            len(conflicts))
        raise ProviderSourceConflict(header + ":\n  " + "\n  ".join(conflicts))

    leading = _mapping_section(provider_config, PROVIDERS_SECTION)
    secondary = _mapping_section(capabilities, CAPABILITIES_SECTION)
    merged: dict = {}
    for provider, entry in leading.items():
        if not isinstance(entry, Mapping):
            continue
        combined = dict(entry)
        caps = secondary.get(provider)
        if isinstance(caps, Mapping):
            for key, value in caps.items():
                combined.setdefault(key, value)
        merged[provider] = combined
    return merged


def load_provider_entry_schema(agent_meta_root: Path) -> dict:
    """Load ``schemas/provider-entry.schema.json`` ({} if missing/unreadable).

    Optional-file semantics: a framework checkout without the schema keeps
    working (the provider-registry check is skipped), mirroring the
    ``project-config.schema.json`` handling in ``config._validate_config``.
    """
    schema_path = Path(agent_meta_root) / PROVIDER_ENTRY_SCHEMA
    try:
        with schema_path.open(encoding="utf-8") as f:
            schema = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    return schema if isinstance(schema, dict) else {}


_JSON_TYPE_PREDICATES = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "boolean": lambda value: isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "null": lambda value: value is None,
}


def _json_type_name(value: object) -> str:
    """JSON type name of a parsed YAML/JSON value (bools are not integers)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _join_field(parent: str, key: object) -> str:
    """Dotted field path relative to the provider entry (``mcp-config.format``)."""
    key = str(key)
    return f"{parent}.{key}" if parent else key


def _resolve_local_ref(root_schema: dict, node: dict) -> dict:
    """Resolve a local ``#/definitions/<name>`` reference (identity otherwise)."""
    ref = node.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return node
    target: object = root_schema
    for part in ref[2:].split("/"):
        if not isinstance(target, dict) or part not in target:
            return node
        target = target[part]
    return target if isinstance(target, dict) else node


def _fallback_validate_node(
    value: object,
    schema: dict,
    root_schema: dict,
    field: str,
    provider: object,
    messages: list[str],
) -> None:
    """Validate one node against the schema subset used by our schema file.

    Supports ``type`` (string or list), ``properties``, ``required``,
    ``additionalProperties`` (false or schema), ``items``, ``minProperties``,
    ``enum`` and local ``$ref``. That subset is exactly what
    ``schemas/provider-entry.schema.json`` uses, so the fallback reproduces the
    jsonschema contract without the dependency.
    """
    schema = _resolve_local_ref(root_schema, schema)
    expected = schema.get("type")
    if expected is not None:
        expected_types = [expected] if isinstance(expected, str) else list(expected)
        matches = any(
            _JSON_TYPE_PREDICATES.get(name, lambda _value: True)(value)
            for name in expected_types
        )
        if not matches:
            messages.append(
                f"provider {provider!r}: field '{field or '(entry)'}' must be "
                f"{' or '.join(expected_types)} (got {_json_type_name(value)})"
            )
            return

    enum = schema.get("enum")
    if isinstance(enum, list) and value not in enum:
        allowed = ", ".join(repr(item) for item in enum)
        messages.append(
            f"provider {provider!r}: field '{field or '(entry)'}' must be one of "
            f"{allowed} (got {value!r})"
        )

    if isinstance(value, dict):
        minimum = schema.get("minProperties")
        if isinstance(minimum, int) and len(value) < minimum:
            messages.append(
                f"provider {provider!r}: field '{field or '(entry)'}' must "
                f"declare at least {minimum} key(s)"
            )
        properties = schema.get("properties") or {}
        for key in schema.get("required") or []:
            if key not in value:
                messages.append(
                    f"provider {provider!r}: missing required field "
                    f"'{_join_field(field, key)}'"
                )
        additional = schema.get("additionalProperties", True)
        for key, item in value.items():
            child = properties.get(key)
            if isinstance(child, dict):
                _fallback_validate_node(
                    item, child, root_schema, _join_field(field, key), provider,
                    messages)
            elif additional is False:
                messages.append(
                    f"provider {provider!r}: unknown key "
                    f"'{_join_field(field, key)}'"
                )
            elif isinstance(additional, dict):
                _fallback_validate_node(
                    item, additional, root_schema, _join_field(field, key),
                    provider, messages)
    elif isinstance(value, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                _fallback_validate_node(
                    item, items, root_schema, _join_field(field, index), provider,
                    messages)


def _fallback_validate_registry(providers: dict, schema: dict) -> list[str]:
    """Validate the provider map with the stdlib fallback walker."""
    messages: list[str] = []
    minimum = schema.get("minProperties")
    if isinstance(minimum, int) and len(providers) < minimum:
        messages.append(
            f"provider registry: must declare at least {minimum} entry(ies) "
            f"(got {len(providers)})"
        )
    entry_schema = schema.get("additionalProperties")
    if not isinstance(entry_schema, dict):
        return messages
    for name, entry in providers.items():
        _fallback_validate_node(entry, entry_schema, schema, "", name, messages)
    return messages


def _jsonschema_error_messages(errors) -> list[str]:
    """Translate ``jsonschema`` errors into the shared message contract.

    The messages are byte-identical to :func:`_fallback_validate_registry`
    (provider + dotted field), so a project without ``jsonschema`` sees the
    same diagnostics as one with it.
    """
    messages: list[str] = []
    for err in errors:
        path = list(err.path)
        if not path:
            messages.append(f"provider registry: {err.message}")
            continue
        provider = path[0]
        parent = ".".join(str(part) for part in path[1:])
        validator = err.validator
        if validator == "additionalProperties":
            names = re.findall(r"'([^']+)'", err.message)
            for name in names or ["?"]:
                messages.append(
                    f"provider {provider!r}: unknown key "
                    f"'{_join_field(parent, name)}'"
                )
        elif validator == "required":
            instance = err.instance if isinstance(err.instance, dict) else {}
            required = err.validator_value or []
            for key in required:
                if key not in instance:
                    messages.append(
                        f"provider {provider!r}: missing required field "
                        f"'{_join_field(parent, key)}'"
                    )
        elif validator == "type":
            expected = err.validator_value
            expected_types = [expected] if isinstance(expected, str) else list(expected)
            messages.append(
                f"provider {provider!r}: field '{parent or '(entry)'}' must be "
                f"{' or '.join(expected_types)} (got {_json_type_name(err.instance)})"
            )
        elif validator == "enum":
            allowed = ", ".join(repr(item) for item in (err.validator_value or []))
            messages.append(
                f"provider {provider!r}: field '{parent or '(entry)'}' must be "
                f"one of {allowed} (got {err.instance!r})"
            )
        elif validator == "minProperties":
            minimum = err.validator_value
            messages.append(
                f"provider {provider!r}: field '{parent or '(entry)'}' must "
                f"declare at least {minimum} key(s)"
            )
        else:
            # Unknown keyword: keep the jsonschema wording, still provider-prefixed.
            messages.append(
                f"provider {provider!r}: field '{parent or '(entry)'}': "
                f"{err.message}"
            )
    return messages


def validate_provider_registry(
    agent_meta_root: Path, *, document: dict | None = None
) -> list[str]:
    """Validate ``config/ai-providers.yaml`` against the provider-entry schema.

    Returns one message per violation, each naming the provider and the dotted
    field (``provider 'Claude': unknown key 'agents_dirr'``), sorted for a
    deterministic output. An empty list means the registry is valid.

    Contract (AC-2): unknown key or a type error is a violation, which
    ``config._validate_provider_registry`` turns into ``exit 1``. ``jsonschema``
    is used when installed; otherwise the stdlib fallback produces the same
    messages (optional dependency, ADR-0001 unchanged).

    Optional-file semantics: a missing schema file or an empty/absent registry
    returns ``[]`` — never raises. *document* lets tests (and future callers)
    inject a registry instead of reading the framework file.

    Also reports cross-source conflicts (AC-3, Q6): a provider key that
    ``config/provider-capabilities.yaml`` declares with a different value than
    the leading ``config/ai-providers.yaml`` is a violation naming both file
    locations, so ``--validate`` exits 1 instead of a silent override. This
    check is independent of the schema file and of ``jsonschema``.
    """
    if document is None:
        data, _ = _load_yaml_or_json(
            Path(agent_meta_root) / PROVIDERS_CONFIG_YAML,
            Path(agent_meta_root) / _PROVIDERS_CONFIG_LEGACY,
            Path(agent_meta_root) / _PROVIDERS_CONFIG_JSON,
        )
    else:
        data = document
    if not isinstance(data, dict) or not data:
        return []
    providers = data.get("providers", data)
    if not isinstance(providers, dict):
        return []

    messages = provider_source_conflicts(
        providers, _load_base_provider_capabilities(Path(agent_meta_root)))

    schema = load_provider_entry_schema(agent_meta_root)
    if not schema:
        return sorted(messages)

    if _JSONSCHEMA_AVAILABLE:
        validator = _jsonschema.Draft7Validator(schema)
        messages.extend(_jsonschema_error_messages(
            sorted(validator.iter_errors(providers), key=lambda e: list(e.path)),
        ))
    else:
        messages.extend(_fallback_validate_registry(providers, schema))
    return sorted(messages)


def provider_has_capability(pc: dict | None, capability: str) -> bool:
    """True when a provider's config/ai-providers.yaml ``capabilities`` list
    declares ``capability`` (issue #735).

    The provider-agnostic replacement for per-dimension
    ``if provider == "Name"`` checks. An absent entry or an absent provider is
    an explicit ``False`` — never a silent Claude fallback.
    """
    return capability in ((pc or {}).get("capabilities") or [])


def provider_commands_supported(caps: dict | None) -> bool:
    """Whether slash-commands sync is enabled for a provider (issue #735).

    ``caps`` is the provider's entry from config/provider-capabilities.yaml
    (see ``load_provider_capabilities``). Only an explicit ``commands: true``
    enables the path; absent or false is an explicit "unsupported" that
    scripts/lib/commands.py reports, instead of silently returning — the old
    silent else-branch is what left 5/9 providers without any commands.
    """
    return (caps or {}).get("commands") is True


def provider_capability_flag_enabled(caps: dict | None, flag: str) -> bool:
    """Strict opt-in for one boolean flag in config/provider-capabilities.yaml.

    Only a real bool ``true`` enables a flag: an absent key, ``null`` or a
    quoted ``"true"`` never does (same fail-safe reading as
    ``provider_commands_supported``). The shared consumer for capability-gated
    writers outside the hooks module (issue #1533).
    """
    return (caps or {}).get(flag) is True


def registered_provider_names(agent_meta_root: Path) -> list[str]:
    """Return the canonical, sorted provider registry (issue #732).

    Union of the provider names declared in ``config/provider-capabilities.yaml``
    and ``config/ai-providers.yaml`` — the two framework registries kept in
    sync by tests/test_provider_three_file_invariant.py. Consumed by schema
    generation (schema.update_providers_enum) and load-time validation
    (config._validate_providers).
    """
    names = set(_load_base_provider_capabilities(agent_meta_root).keys())
    names.update(load_providers_config(agent_meta_root).keys())
    return sorted(names)


#: The one keyword accepted instead of a provider name ("deactivate everything").
#: Matched case-insensitively; every other token is an exact registry key.
ALL_PROVIDERS_KEYWORD = "all"


class UnknownProviderName(ValueError):
    """A requested provider name is not in the provider registry.

    Strict validation, no silent fallback (audit finding S27). The deactivate and
    activate entry points used to *drop* unknown names: ``--deactivate-providers
    opencode`` (wrong case) printed ``{}`` and then rewrote
    ``provider-deactivation`` to ``enabled: false``, while ``activate_providers``
    answered with an empty result dict. Provider names also reach a filesystem
    path (``provider_config[<name>]["agents_dir"]``), so they are a traversal
    surface (``../Claude``).

    Subclasses ``ValueError`` for parity with :func:`resolve_providers`
    (issue #732) and so ``admin-server`` can map it to HTTP 400 — the message
    only echoes the client's own input, never a resolved path.
    """


def _provider_name_problem(name: object) -> str | None:
    """Return why ``name`` cannot be a provider name, or ``None`` if it can.

    Purely lexical: registry membership is checked by the caller, so this stays
    reusable and never touches the filesystem.
    """
    if not isinstance(name, str):
        return f"expected a string, got {type(name).__name__}"
    if not name:
        return "name is empty"
    if name.strip() != name:
        return "leading/trailing whitespace is not allowed"
    if name in (".", "..") or "/" in name or "\\" in name or ".." in name:
        return "path separators and '..' are not allowed"
    return None


def validate_provider_names(
    providers: list | tuple | None,
    provider_config: dict,
) -> list[str]:
    """Resolve a requested provider list strictly against the registry.

    Validation policy (S27):

    * ``None``/``[]`` -> every registered provider (the documented "all" default
      of ``--deactivate-providers``/``--activate-providers`` and of both admin
      routes; an empty *list* is a valid request, an empty *name* is not).
    * ``"all"`` in any case -> every registered provider.
    * Every other token must be an exact, case-sensitive registry key
      (``Claude``, not ``claude``/``CLAUDE``). The registry is the *caller's*
      ``provider_config``: the deactivate/activate paths pass
      ``load_providers_config``, i.e. the ``providers`` section of
      ``config/ai-providers.yaml`` (``tests/test_provider_three_file_invariant.py``
      keeps its key set equal to ``config/provider-capabilities.yaml``). A newly
      registered provider is picked up automatically, nothing is hard-wired here.
    * Non-strings, empty names, surrounding whitespace and anything containing
      ``/``, ``\\`` or ``..`` are rejected lexically before the registry lookup.

    Args:
        providers: Requested names (list/tuple), or ``None`` for "all". A bare
            string or any other non-sequence is an API misuse, not a name list.
        provider_config: The registry to validate against (its keys are the
            accepted names).

    Returns:
        The accepted names in request order, or every registry key for "all".

    Raises:
        TypeError: ``providers`` is neither ``None`` nor a list/tuple.
        UnknownProviderName: on the first invalid or unknown name. Nothing is
            written by this function, so callers can validate before touching
            the filesystem or ``project.yaml``.
    """
    if providers is not None and not isinstance(providers, (list, tuple)):
        # Guard before iteration: a bare string would otherwise be walked
        # character by character and rejected as "provider 'C'".
        raise TypeError(
            "providers must be a list of provider names or None, "
            f"got {type(providers).__name__}"
        )

    registered = list(provider_config.keys())

    def _reject(value: object, problem: str) -> UnknownProviderName:
        return UnknownProviderName(
            f"invalid provider {value!r}: {problem}. "
            f"Registered providers: {', '.join(registered) or '(none)'} "
            f"(exact, case-sensitive names; {ALL_PROVIDERS_KEYWORD!r} selects all)."
        )

    if not providers:
        return registered

    # Single pass: every token is validated as it is visited and "all" is only
    # expanded *after* the loop, so ``["all", "nope"]`` raises instead of
    # silently honouring "all" and dropping the typo.
    select_all = False
    targets: list[str] = []
    for raw in providers:
        problem = _provider_name_problem(raw)
        if problem is not None:
            raise _reject(raw, problem)
        if raw.lower() == ALL_PROVIDERS_KEYWORD:
            select_all = True
            continue
        if raw not in provider_config:
            raise _reject(raw, "not a registered provider")
        if raw not in targets:
            targets.append(raw)
    return registered if select_all else targets


def build_provider_routing(providers: list, provider_config: dict) -> str:
    """Routing banner ``> **AI ROUTING:** A, B -> AGENTS.md | C -> C.md`` of *providers*.

    Groups the given (active) providers by their ``context_file`` in order of
    first appearance; empty string when none has a context file. Shared by the
    project-template variable ``PROVIDER_ROUTING`` and the AGENTS.md managed
    block header (IC-15 Nr. 12: only active providers, no hard-wired names).
    """
    groups: dict = {}
    for p in providers:
        cfile = (provider_config.get(p) or {}).get("context_file")
        if cfile:
            groups.setdefault(cfile, []).append(p)
    hints = [f"{', '.join(names)} -> {cfile}" for cfile, names in groups.items()]
    return "> **AI ROUTING:** " + " | ".join(hints) if hints else ""


def resolve_providers(config: dict, provider_config: dict, filter_deactivated: bool = True,
                      tolerate_unknown: bool = False) -> list:
    """Resolve active AI providers from config.

    Supports:
    - "ai-providers": ["Claude", "Gemini"]  (new multi-provider)
    - "ai-provider":  "Claude"               (legacy, backward-compat)

    Falls back to config["default-provider"] if neither key is set (issue #631)
    -- whose own default is the literal "Claude" for backward compatibility
    (documented in config/project-config.schema.json). This literal is a
    deliberate absent-key default, not a silent typo fallback: unknown names in
    any of the three keys still fail loud via ``_reject`` below (#732).

    When filter_deactivated is True (default), providers marked as deactivated in
    provider-deactivation config are excluded.

    ``tolerate_unknown`` (default False) drops unknown names instead of raising
    (#732). A strict catalog check belongs to config-load time
    (``config._validate_providers``); read-only per-file callers — the context
    hard-cap reader discovery — must not lose the registered readers because a
    synthetic/custom name is exotic, so they pass True.
    """
    registered = set(provider_config)

    def _reject(value: object, field: str) -> None:
        # Issue #732: an unknown provider used to be silently dropped, which
        # then fell back to Claude. Fail loud instead of producing a silent
        # Claude run (load_config._validate_providers catches this earlier for
        # the normal sync path; this guards direct resolve_providers() callers).
        if tolerate_unknown:
            return
        raise ValueError(
            f"Unknown provider {value!r} in '{field}' — registered providers: "
            f"{', '.join(sorted(registered)) or '(none)'}. "
            "Use a provider from config/provider-capabilities.yaml."
        )

    providers: list[str] = []
    if "ai-providers" in config:
        raw = config["ai-providers"]
        if isinstance(raw, list):
            for item in raw:
                if not isinstance(item, str) or item not in registered:
                    _reject(item, "ai-providers")
                    if tolerate_unknown:
                        continue
                providers.append(item)
        elif isinstance(raw, str):
            if raw not in registered:
                _reject(raw, "ai-providers")
                if tolerate_unknown:
                    providers = []
            else:
                providers = [raw]

    if not providers and "ai-provider" in config:
        p = config["ai-provider"]
        if isinstance(p, str):
            if p not in registered:
                _reject(p, "ai-provider")
                if tolerate_unknown:
                    providers = []
            else:
                providers = [p]

    if not providers:
        # Absent-key backward-compatibility default (schema-documented);
        # misspelled names are rejected above/at load time (#732).
        default_provider = config.get("default-provider", "Claude")
        if default_provider not in registered:
            _reject(default_provider, "default-provider")
        if default_provider in registered:
            providers = [default_provider]

    if filter_deactivated:
        dc = config.get("provider-deactivation", {})
        if dc.get("enabled", False):
            mode = dc.get("mode", "all")
            if mode == "all":
                return []
            deactivated = set(dc.get("providers", []) if isinstance(dc.get("providers"), list) else [])
            providers = [p for p in providers if p not in deactivated]

    return providers


def _framework_provider_entry(provider: str) -> dict:
    """Look up a provider's entry from the framework's config/ai-providers.yaml.

    Fallback for `resolve_context_filename` callers that only pass a provider
    name (no `pc`): the dedicated-context capability is read from the
    provider registry instead of branching on the provider name. The framework
    root is the checkout containing this module
    (``<root>/scripts/lib/providers.py``), which also holds when embedded as a
    submodule (``<project>/.agent-meta/scripts/lib/providers.py``).
    """
    root = Path(__file__).resolve().parents[2]
    return load_providers_config(root).get(provider, {}) or {}


def resolve_context_filename(context_file: str, provider: str, pc: dict | None = None) -> str:
    """Resolve the effective context filename for a provider.

    Providers that still resolve to the default "CLAUDE.md" (i.e. they have
    no explicit `context_file` override in config/ai-providers.yaml) AND
    don't have their own dedicated context file fall back to "AGENTS.md"
    instead — e.g. Opencode/Gemini-style providers share a generic context
    file rather than a Claude-specific one.

    Driven by the `has_dedicated_context_file` capability flag (issue #631)
    instead of a literal `provider != "Claude"` check -- Claude is the only
    provider with that flag set today, but any future provider with its own
    dedicated context-file handling (like Claude's sync_claude_md_static())
    can opt in via config/ai-providers.yaml alone, no code change needed.
    When `pc` is omitted, the capability is looked up from the provider
    registry via `_framework_provider_entry` (still config-driven, never a
    provider-name comparison).

    Args:
        context_file: The raw context filename, e.g. from
            `provider_config[provider].get("context_file", f"{provider.upper()}.md")`.
        provider: The provider name (e.g. "Claude", "Opencode"). Used only to
            resolve the registry entry when `pc` is not supplied — behavior is
            still resolved from the `has_dedicated_context_file` capability.
        pc: This provider's config/ai-providers.yaml entry, if available.

    Returns:
        "AGENTS.md" if `context_file == "CLAUDE.md"` and the provider has no
        dedicated context file, otherwise `context_file` unchanged.
    """
    if pc is None:
        pc = _framework_provider_entry(provider)
    if not isinstance(pc, Mapping):
        pc = {}
    adapter_file = pc.get("context_adapter_file")
    if (
        pc.get("context_adapter") is True
        and isinstance(adapter_file, str)
        and adapter_file.strip()
    ):
        return adapter_file
    has_dedicated = pc.get("has_dedicated_context_file", False)
    if context_file == "CLAUDE.md" and not has_dedicated:
        return "AGENTS.md"
    return context_file


def context_topology(config: Optional[dict], provider: Optional[str] = None) -> str:
    """Resolve ``context_file.topology`` (topology, not density).

    Precedence (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-05):

    1. ``context_file.provider-overrides.<provider>.topology``
    2. ``context_file.topology``
    3. ``"unified"``

    Fail-safe: a non-mapping config/block, a non-string value or a value
    outside the enum falls through to the next level and finally to
    ``"unified"``. Never raises. Pass ``provider=None`` for the project-level
    value (no provider override is consulted). Fully config-driven — no
    provider-name literal.
    """
    valid = ("unified", "per-provider")
    cfg = config if isinstance(config, dict) else {}
    block = cfg.get("context_file")
    if not isinstance(block, dict):
        return "unified"

    if isinstance(provider, str):
        overrides = block.get("provider-overrides")
        if isinstance(overrides, dict):
            entry = overrides.get(provider)
            if isinstance(entry, dict):
                override = entry.get("topology")
                if override in valid:
                    return override

    value = block.get("topology")
    if value in valid:
        return value
    return "unified"


# Hook event/payload contracts sync.py knows how to mirror hook scripts for.
# hooks/1-generic/*.sh are written against exactly one contract today (JSON on
# stdin, PreToolUse/PostToolUse, exit-code-2-blocks) — see ai-providers.yaml's
# `hook_protocol` field comment (issue #630).
#
# `antigravity-hooks-json` (issue #674 Phase 3.1): Google Antigravity's
# hooks.json contract (verified 2026-09 against antigravity.google/docs/hooks).
# It deviates from the Claude contract in three verified ways — registration
# artifact (hooks.json at the workspace .agents/ location, hook-name-keyed
# schema — NOT settings.json), stdin payload keys (hookEventName/
# toolCall.{name,args} camelCase, no cwd) and output semantics ({"decision":
# "deny", "reason"} JSON on stdout instead of exit-code-2 + stderr) — so it is
# a dedicated protocol value, not a claude-code-json alias. hooks/1-generic/
# antigravity-json-adapter.sh translates between the two contracts at runtime.
SUPPORTED_HOOK_PROTOCOLS = {
    "claude-code-json",
    "antigravity-hooks-json",
    "gemini-cli-settings-json",
}

#: Gemini CLI's native settings.json hook protocol (#1430, PR C): the drift
#: reader understands its event-keyed ``hooks`` block (PR B) and the
#: settings.json writer/registration is implemented (PR C), so it is listed in
#: SUPPORTED_HOOK_PROTOCOLS / HOOK_PROTOCOL_PRODUCT. The profile only opts in
#: explicitly -- listing the protocol here never changes any provider's target
#: on its own (sequence trap spec §7A: dispatch + whitelist first, profile
#: second).
GEMINI_CLI_HOOK_PROTOCOL = "gemini-cli-settings-json"

#: protocol -> product that reads its registration artifact (#1430, IC-3).
#: Consumed by the `hook-target` --validate check: a provider whose effective
#: `hook_product` differs from the product this table assigns to its
#: `hook_protocol` registers hooks where the declared product does not read
#: them. Every SUPPORTED_HOOK_PROTOCOLS entry must have an entry here (parity
#: test, AC-1430-3).
HOOK_PROTOCOL_PRODUCT: dict[str, str] = {
    "claude-code-json": "claude-code",
    "antigravity-hooks-json": "antigravity",
    "gemini-cli-settings-json": "gemini-cli",
}

# Plugin analogue of SUPPORTED_HOOK_PROTOCOLS: only a `plugin_protocol` listed
# here counts as a verified native plugin runtime. `opencode-plugin-v2-js` is
# added by SPEC-OPENCODE-V2-SUPPORT-2026-10-22 §3.6 (phase C3) after the C0
# spike recorded `VERDICT-C3: GO` with reproducible Q1–Q3 probes; the v1
# protocol stays supported so both surfaces keep their verified runtime.
SUPPORTED_PLUGIN_PROTOCOLS = {"opencode-plugin-js", "opencode-plugin-v2-js"}


def provider_hooks_supported(pc: dict) -> bool:
    """Whether a provider's hooks should actually be synced/mirrored.

    `has_hooks: true` alone only records that a hooks_dir/settings_file path
    is configured for the provider — it does NOT mean the provider's hook
    event/payload model is verified to match the contract hooks/1-generic/
    scripts are written against. Only providers with a `hook_protocol` in
    `SUPPORTED_HOOK_PROTOCOLS` get hooks mirrored (issue #630).
    """
    return bool(pc.get("has_hooks", False)) and pc.get("hook_protocol") in SUPPORTED_HOOK_PROTOCOLS


def all_providers_support_hooks(active: list, provider_config: dict) -> bool:
    """Tier-A gate: True only when the active set is non-empty AND every
    active provider has a verified hook_protocol (provider_hooks_supported).

    Single source of truth for the "Tier A iff all active providers support
    hooks" rule, shared by the runtime tier decision (checkpoint._progress_tier)
    and the sync-time PROGRESS_CHAT_PUSH_ENABLED variable
    (config._build_orch_variables) — see the live-progress-channel design doc
    2026-09-10, Architecture §1. A mixed Tier-A/Tier-B provider set returns
    False so no hook-less provider silently loses its only progress signal.
    """
    return bool(active) and all(
        provider_hooks_supported(provider_config.get(p, {})) for p in active
    )


def provider_runtime_gate_supported(pc: Optional[dict]) -> bool:
    """Whether a provider has a verified native plugin runtime for the gate.

    Mirrors `provider_hooks_supported`: `has_plugins: true` alone only records
    that a plugin dir/protocol could be emitted — it does NOT mean the plugin
    runtime is verified. Only a `plugin_protocol` in
    `SUPPORTED_PLUGIN_PROTOCOLS` counts. A non-mapping `pc` is an explicit
    ``False`` (fail-safe), never a silent fallback.
    """
    if not isinstance(pc, dict):
        return False
    return bool(pc.get("has_plugins", False)) and pc.get("plugin_protocol") in SUPPORTED_PLUGIN_PROTOCOLS


def provider_runtime_gate_tier(pc: Optional[dict], capabilities: Optional[dict] = None) -> str:
    """Resolve the provider's runtime-gate tier (IC-03), fail-safe.

    Precedence, first match wins:

    1. ``provider_hooks_supported(pc)``                          -> ``hook``
    2. ``provider_runtime_gate_supported(pc)``                   -> ``plugin``
    3. ``(capabilities or {}).get("runtime_gate") == "permission"`` -> ``permission``
    4. otherwise                                                 -> ``advisory``

    The two registries are split (D-C1): the machine flags come from the
    `ai-providers.yaml` entry (`pc`), the declared tier from the
    `provider-capabilities.yaml` entry (`capabilities`). Only `permission` is
    read at runtime beyond the flags; `hook`/`plugin` are derived from the
    machine flags, so an unverified declaration can never yield a stronger
    tier than the flags support.

    This function never raises, never calls `sys.exit`, and never falls back
    to a hook/Claude truth. `pc`/`capabilities` that are not mappings are
    treated as ``{}``.
    """
    if not isinstance(pc, dict):
        pc = {}
    if provider_hooks_supported(pc):
        return "hook"
    if provider_runtime_gate_supported(pc):
        return "plugin"
    if isinstance(capabilities, dict) and capabilities.get("runtime_gate") == "permission":
        return "permission"
    return "advisory"


def effective_runtime_gate_tier(
    provider: str,
    config: dict,
    provider_config: dict,
    capabilities: object,
) -> str:
    """Resolve the runtime-gate tier of *provider* on the selected surface.

    The single tier source shared by every render and decision seam (#1428,
    IC-1428-1). ``declared`` is the surface declaration
    (``surface_view.resolve_runtime_gate``: the profile-specific
    ``runtime-gate-by-surface`` entry or the provider-wide ``runtime_gate``);
    ``tier`` is the machine-flag resolution
    (:func:`provider_runtime_gate_tier`). A surface may only **weaken** the
    flag tier: an ``advisory`` declaration caps it, every other declaration
    leaves the flags authoritative (Q2/ADR-1, so ``plugin``/``permission`` are
    never downgraded).

    ``capabilities`` is the full registry (``load_provider_capabilities``),
    optionally in the wrapped ``{"capabilities": {...}}`` document form. The
    per-provider entry is extracted with a mapping guard — the registry must
    not be forwarded to :func:`provider_runtime_gate_tier` directly, or a
    provider that declares ``runtime_gate: permission`` without machine flags
    would silently degrade to ``advisory`` (F5).

    Never raises on shape (non-mappings degrade to ``{}``); an unknown surface
    profile propagates ``UnknownSurfaceProfile`` unchanged — a silent fallback
    would hide a sync error (F16/R3).
    """
    doc = capabilities if isinstance(capabilities, Mapping) else {}
    table = doc.get("capabilities") if isinstance(doc.get("capabilities"), Mapping) else doc
    per_provider_caps = table.get(provider, {})
    pc = provider_config.get(provider) if isinstance(provider_config, Mapping) else None
    declared = resolve_runtime_gate(provider, config, provider_config, capabilities)
    tier = provider_runtime_gate_tier(pc, per_provider_caps)
    return "advisory" if declared == "advisory" else tier


def _runtime_gate_bundle(tier: str, config: Optional[dict]) -> dict:
    """Build the ``GATE_*`` bundle for an already-resolved ``tier``.

    Byte-identical to the historic ``runtime_gate_vars`` body
    (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-02). Internal helper; the public
    contract lives in ``runtime_gate_vars`` / ``shared_runtime_gate_vars``.

    Every value is a string so the bundle merges into any ``provider_variables``
    dict unchanged:

    - ``ENFORCEMENT_TIER``     — resolved tier name
    - ``GATE_ENFORCED``        — ``"true"`` iff tier in ``(hook, plugin)``
    - ``GATE_PARTIAL``         — ``"true"`` iff tier ``permission``
    - ``GATE_ADVISORY``        — ``"true"`` iff tier ``advisory``
    - ``RUNTIME_GATE_PLUGIN_MODE`` — ``config["runtime-gate"]["plugin-mode"]``
      validated against ``{observe, enforce}``, default/fail-safe ``"enforce"``
      (P6 green 2026-12-16, #1256; the artifact itself always bakes ``enforce``)

    Never raises: a non-mapping ``config`` is treated as ``{}``.
    """
    if not isinstance(config, dict):
        config = {}
    runtime_gate = config.get("runtime-gate", {})
    if not isinstance(runtime_gate, dict):
        runtime_gate = {}
    plugin_mode = runtime_gate.get("plugin-mode", "enforce")
    if plugin_mode not in ("observe", "enforce"):
        plugin_mode = "enforce"
    return {
        "ENFORCEMENT_TIER": tier,
        "GATE_ENFORCED": "true" if tier in ("hook", "plugin") else "false",
        "GATE_PARTIAL": "true" if tier == "permission" else "false",
        "GATE_ADVISORY": "true" if tier == "advisory" else "false",
        "RUNTIME_GATE_PLUGIN_MODE": plugin_mode,
    }


def runtime_gate_vars(
    pc: Optional[dict],
    capabilities: Optional[dict],
    config: Optional[dict],
    *,
    tier: Optional[str] = None,
) -> dict:
    """Return the per-provider rendering bundle for the resolved gate tier.

    Single source of truth for the ``GATE_*`` variables consumed by the
    rules/context renderers (IC-04). Without ``tier`` it delegates to
    ``_runtime_gate_bundle`` with the fail-safe `provider_runtime_gate_tier`;
    the public contract is unchanged (the five string keys documented on
    ``_runtime_gate_bundle``).

    ``tier`` (keyword-only) bundles an already-resolved tier — the effective
    surface tier from :func:`effective_runtime_gate_tier` (#1428, IC-1428-2).
    ``None`` (the default) keeps the historic machine-flag resolution, so the
    output stays dict-identical to the pre-kwarg behaviour.
    """
    resolved = tier if tier is not None else provider_runtime_gate_tier(pc, capabilities)
    return _runtime_gate_bundle(resolved, config)


def shared_runtime_gate_vars(
    shared_users: list,
    provider_config: dict,
    capabilities_config: Optional[dict],
    config: Optional[dict],
    *,
    declared_by_user: Optional[dict] = None,
) -> dict:
    """Return the ``GATE_*`` bundle of a shared context file.

    The effective tier of a physical file shared by several providers is the
    **weakest** tier over its active sharers (``advisory < permission < plugin <
    hook``), so every sharer renders a byte-identical gate block
    (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-02).

    ``shared_users`` are the **active** sharers of the file; the caller filters
    with ``resolve_providers`` — this function does not filter. Fail-safe and
    never raises: a provider absent from ``provider_config`` is looked up as
    ``{}``, a non-mapping entry, ``capabilities_config`` or ``config`` degrades
    to ``{}`` (which resolves to ``advisory``). A non-iterable ``shared_users``
    is treated as no sharers (``advisory``) instead of raising ``TypeError``
    from the eager outer iterable of the tier generator (CR-04).

    ``declared_by_user`` (keyword-only, #1428/IC-1428-2) optionally caps the
    per-sharer flag tier with the surface declaration of that sharer: only an
    ``"advisory"`` declaration caps (``advisory`` wins over every flag tier,
    Q2/ADR-1), every other value leaves the flags authoritative — a surface can
    weaken the gate but never strengthen it. Any other key is ignored, a
    missing entry means no cap, and a non-mapping argument degrades to ``{}``
    (the historic flag-only fold).
    """
    pcs = provider_config if isinstance(provider_config, dict) else {}
    caps_doc = capabilities_config if isinstance(capabilities_config, Mapping) else {}
    caps = (
        caps_doc.get("capabilities")
        if isinstance(caps_doc.get("capabilities"), Mapping)
        else caps_doc
    )
    declared = declared_by_user if isinstance(declared_by_user, Mapping) else {}
    try:
        users = list(shared_users) if shared_users else []
    except TypeError:
        users = []

    def _user_tier(user: str) -> str:
        user_tier = provider_runtime_gate_tier(
            pcs.get(user, {}),
            caps.get(user),
        )
        if declared.get(user) == "advisory":
            return "advisory"
        return user_tier

    return _runtime_gate_bundle(
        weakest_runtime_gate_tier(_user_tier(u) for u in users), config
    )


def resolve_provider_options(config: dict, provider: str) -> dict:
    """Return provider-specific options from config["provider-options"][provider].

    Falls back to empty dict — all options are optional.

    Example config:
        "provider-options": {
            "Continue": {
                "generate-prompts": true,
                "prompt-mode": "full"   # "full" | "slim"
            }
        }
    """
    return config.get("provider-options", {}).get(provider, {})


# Provider-agnostic frontmatter strip policy (SPEC-REFERENCE-STANDARDS-2026-09-15,
# IC-03). Module constant (not an ai-providers top-level key) because
# load_providers_config() returns `data.get("providers", data)` and would drop it.
FRONTMATTER_STRIP_DEFAULTS: tuple[str, ...] = (REFERENCE_STANDARDS_FIELD,)

# Malformed strip/keep channel values already warned about, keyed by
# (provider, key) so a broken config warns at most once per process.
_WARNED_MALFORMED_STRIP_KEYS: set[tuple[str, str]] = set()


def _as_str_list(value: object, provider: str, key: str) -> list[str]:
    """Coerce one strip/keep channel value to a list of strings (fail-safe).

    ``None`` and any non-list value contribute nothing. A non-list value also
    logs at most one WARNING per ``(provider, key)``; non-string items inside a
    list are dropped silently (they cannot be frontmatter field names). This
    helper never raises.
    """
    if value is None:
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    marker = (provider, key)
    if marker not in _WARNED_MALFORMED_STRIP_KEYS:
        _WARNED_MALFORMED_STRIP_KEYS.add(marker)
        _logger.warning(
            "provider '%s': '%s' must be a list of strings (got %s) — ignoring "
            "this channel; the default frontmatter strip stays active",
            provider,
            key,
            type(value).__name__,
        )
    return []


def resolve_frontmatter_strip_fields(
    provider: str,
    config: dict,
    provider_config: dict,
) -> list[str]:
    """Effective frontmatter strip set for ``provider`` (provider-agnostic).

    ``strip = FRONTMATTER_STRIP_DEFAULTS ∪ project ∪ ai-providers`` and
    ``keep = project ∪ ai-providers``; the result is the stable-ordered
    ``strip \\ keep`` (keep wins). The two config channels are combined as a
    union (spec F-02). Every source is optional and malformed values are
    fail-safe (see ``_as_str_list``) — this function never raises. No provider
    name literal is involved: the policy comes only from these config keys.
    """
    if not isinstance(config, dict):
        config = {}
    if not isinstance(provider_config, dict):
        provider_config = {}

    project_options = config.get("provider-options")
    if not isinstance(project_options, dict):
        project_options = {}
    project_options = project_options.get(provider)
    if not isinstance(project_options, dict):
        project_options = {}

    provider_entry = provider_config.get(provider)
    if not isinstance(provider_entry, dict):
        provider_entry = {}

    strip_fields: list[str] = list(FRONTMATTER_STRIP_DEFAULTS)
    for value, key in (
        (project_options.get("frontmatter-strip-fields"), "frontmatter-strip-fields"),
        (provider_entry.get("frontmatter_strip_fields"), "frontmatter_strip_fields"),
    ):
        for field in _as_str_list(value, provider, key):
            if field not in strip_fields:
                strip_fields.append(field)

    keep_fields: set[str] = set()
    for value, key in (
        (project_options.get("frontmatter-keep-fields"), "frontmatter-keep-fields"),
        (provider_entry.get("frontmatter_keep_fields"), "frontmatter_keep_fields"),
    ):
        keep_fields.update(_as_str_list(value, provider, key))

    return [field for field in strip_fields if field not in keep_fields]
