"""Surface profiles and the resolved surface view (#1411, ADR-B, IC-1411).

A provider entry in ``config/ai-providers.yaml`` may declare a map
``surface-profiles: {<profile>: {<override>: <value>, ...}}``. A project selects
one profile through ``provider-options.<Provider>.surface-profile``. Without the
selection key nothing changes (byte-identical default output); an unknown
profile name is a :class:`UnknownSurfaceProfile` sync error -- never a silent
fallback.

Precedence per value (spec IC-1411, N3-1)::

    profile override (surface-profiles.<profile>)
      > provider file (provider-tools.yaml ``terminal_tool``,
                       provider-capabilities.yaml ``dispatch_tool``)
      > provider-block default (ai-providers.yaml, e.g. ``bash_tool_name``)

A missing profile key inherits; an explicit ``null`` unsets the value (a
registry key is removed, a view-only value resolves to ``None`` with no
further fallback).

Two entry points, one place:

* :func:`apply_surface_profiles` overlays the selected profile onto the
  registry entries (called by ``providers.load_providers_config`` before the
  surface-version resolution), so every registry consumer -- agent paths via
  ``agent-discovery``, ``agent-transform.tool-name-map``, ``bash_tool_name`` --
  reads the profile values without knowing about profiles;
* :func:`resolve_surface_view` returns the resolved cross-file view
  (registry + provider-tools + capabilities) for consumers that read values
  owned by another config file (``terminal_tool``, ``dispatch_tool``).

Provider-agnostic: profiles are read generically from every provider entry; no
provider or profile name appears in this module.
"""
from __future__ import annotations

import copy
from collections.abc import Mapping

from .errors import SyncError

#: Registry key holding the profile map of a provider entry.
SURFACE_PROFILES_KEY = "surface-profiles"

#: Project ``provider-options.<Provider>`` key selecting a profile.
SURFACE_PROFILE_OPTION = "surface-profile"

#: Profile keys owned by another config file. They are never written into the
#: registry entry (the provider-entry schema does not know them and the
#: capability-source merge would see them as conflicts); only
#: :func:`resolve_surface_view` reads them.
VIEW_ONLY_KEYS: tuple[str, ...] = ("terminal_tool", "dispatch_tool")

#: Registry path keys resolved through the ``agent-discovery`` surface.
_PATH_KEYS: tuple[str, ...] = ("agents_dir", "rules_dir", "skills_dir")


class UnknownSurfaceProfile(SyncError):
    """``provider-options.<P>.surface-profile`` names no declared profile."""


def _project_options(config: object, provider: str) -> Mapping[str, object]:
    options = config.get("provider-options") if isinstance(config, Mapping) else None
    entry = options.get(provider) if isinstance(options, Mapping) else None
    return entry if isinstance(entry, Mapping) else {}


def declared_surface_profiles(provider_entry: object) -> dict[str, object]:
    """The ``surface-profiles`` map of one registry entry (``{}`` when absent)."""
    if not isinstance(provider_entry, Mapping):
        return {}
    profiles = provider_entry.get(SURFACE_PROFILES_KEY)
    return dict(profiles) if isinstance(profiles, Mapping) else {}


def default_surface_profile(provider_entry: object) -> str | None:
    """Deterministic default surface-profile name for *provider_entry*, or ``None``.

    * ``None`` when no profiles are declared;
    * the single declared profile when there is exactly one;
    * with multiple profiles, the profile whose body ``hook_product`` equals
      the block ``hook_product`` iff exactly one profile matches;
    * otherwise ``None`` -- never guess.

    Provider-agnostic: only the provider entry's own declared data is read.
    """
    if not isinstance(provider_entry, Mapping):
        return None
    profiles = declared_surface_profiles(provider_entry)
    if not profiles:
        return None
    if len(profiles) == 1:
        return str(next(iter(profiles)))
    block_product = provider_entry.get("hook_product")
    if block_product is None:
        return None
    matches = [
        str(name)
        for name, body in profiles.items()
        if isinstance(body, Mapping) and body.get("hook_product") == block_product
    ]
    return matches[0] if len(matches) == 1 else None


def selected_surface_profile(
    provider: str, config: object, provider_entry: object
) -> str | None:
    """Name of the profile the project selects for *provider*, or ``None``.

    ``None`` means "no selection" (key absent or ``null``): the registry stays
    as declared. Any other value must name a declared profile, otherwise
    :class:`UnknownSurfaceProfile` is raised (spec AC-1411-0).
    """
    options = _project_options(config, provider)
    if SURFACE_PROFILE_OPTION not in options:
        return None
    name = options[SURFACE_PROFILE_OPTION]
    if name is None:
        return None
    if not isinstance(provider_entry, Mapping):
        raise UnknownSurfaceProfile(
            f"provider-options.{provider}.{SURFACE_PROFILE_OPTION}: provider "
            f"{provider!r} has no entry in config/ai-providers.yaml -- cannot "
            f"resolve surface profile {name!r}"
        )
    profiles = declared_surface_profiles(provider_entry)
    if not isinstance(name, str) or name not in profiles:
        known = ", ".join(sorted(str(key) for key in profiles)) or "(none declared)"
        raise UnknownSurfaceProfile(
            f"provider-options.{provider}.{SURFACE_PROFILE_OPTION}: unknown "
            f"surface profile {name!r} -- declared profiles: {known} "
            f"(config/ai-providers.yaml {provider}.{SURFACE_PROFILES_KEY})"
        )
    return name


def _profile_body(provider_entry: object, name: str | None) -> dict[str, object]:
    if name is None:
        return {}
    body = declared_surface_profiles(provider_entry).get(name)
    return dict(body) if isinstance(body, Mapping) else {}


def merge_profile_override(
    target: dict[str, object], override: Mapping[str, object],
) -> dict[str, object]:
    """Recursively overlay *override* onto *target* in place and return it.

    Mapping onto mapping recurses (a missing key inherits); ``None`` removes
    the key (explicit unset); any other value replaces a deep copy.
    """
    for key, value in override.items():
        if value is None:
            target.pop(key, None)
        elif isinstance(value, Mapping) and isinstance(target.get(key), Mapping):
            nested = dict(target[key])
            target[key] = merge_profile_override(nested, value)
        else:
            target[key] = copy.deepcopy(value)
    return target


def _registry_overlay(profile: Mapping) -> dict[str, object]:
    return {key: value for key, value in profile.items() if key not in VIEW_ONLY_KEYS}


def effective_entry(provider_entry: object, name: str | None) -> dict[str, object]:
    """Deep copy of *provider_entry* with surface profile *name* overlaid.

    Single overlay definition shared by :func:`apply_surface_profiles` and the
    resolve views: a missing profile key inherits, ``None`` unsets, and
    view-only keys (:data:`VIEW_ONLY_KEYS`) never enter the registry entry.
    Idempotent -- an already overlaid entry yields the same values.
    """
    entry = dict(provider_entry) if isinstance(provider_entry, Mapping) else {}
    return merge_profile_override(
        copy.deepcopy(entry), _registry_overlay(_profile_body(entry, name)))


def apply_surface_profiles(
    provider_config: dict[str, object], project_config: object,
) -> dict[str, object]:
    """Overlay every selected profile onto its registry entry (in place).

    No-op without a project ``provider-options.<P>.surface-profile``; raises
    :class:`UnknownSurfaceProfile` for an undeclared profile name. Only
    providers present in *provider_config* are considered. View-only keys
    (:data:`VIEW_ONLY_KEYS`) are never written into the registry.
    """
    if not isinstance(provider_config, dict) or not isinstance(project_config, Mapping):
        return provider_config
    project_options = project_config.get("provider-options")
    if not isinstance(project_options, Mapping):
        return provider_config
    for provider in project_options:
        entry = provider_config.get(provider)
        if not isinstance(entry, dict):
            continue
        name = selected_surface_profile(provider, project_config, entry)
        if name is None:
            continue
        merged = effective_entry(entry, name)
        entry.clear()
        entry.update(merged)
    return provider_config


def _resolved_paths(effective: dict[str, object]) -> dict[str, object]:
    # Lazy import: sync_pipeline owns the discovery-path overlay (single
    # source); a top-level import would invert the lib import graph.
    from .sync_pipeline import resolve_discovery_paths

    resolved = resolve_discovery_paths(effective)
    paths = {key: resolved.get(key) for key in _PATH_KEYS}
    mcp = resolved.get("mcp-config")
    paths["mcp-config"] = copy.deepcopy(mcp) if isinstance(mcp, Mapping) else None
    return paths


def _provider_file_value(document: object, section: str, provider: str):
    """``(found, value)`` of ``document[section][provider]`` (tools file shape)."""
    table = document.get(section) if isinstance(document, Mapping) else None
    if isinstance(table, Mapping) and provider in table:
        return True, table[provider]
    return False, None


def _capability_value(capabilities: object, provider: str, key: str):
    """``(found, value)`` of a capability key (accepts wrapped or bare map)."""
    if not isinstance(capabilities, Mapping):
        return False, None
    section = capabilities.get("capabilities")
    table = section if isinstance(section, Mapping) else capabilities
    entry = table.get(provider)
    if isinstance(entry, Mapping) and key in entry:
        return True, entry[key]
    return False, None


def resolve_dispatch_view(
    provider: str,
    config: object,
    provider_config: Mapping,
    capabilities: object,
) -> dict[str, object]:
    """Dispatch-tool slice of the surface view (#1395), without path resolution.

    Keys: ``surface-profile`` (name or ``None``), ``native-dispatch-tool`` (the
    ``agent-transform`` spec key after the profile overlay), ``dispatch_tool``
    (profile > ``provider-capabilities.yaml`` > unset) and ``dispatch_tool_unset``
    (``True`` when the selected profile carries an explicit ``dispatch_tool:
    null``). Same precedence and errors as :func:`resolve_surface_view`.
    """
    entry = provider_config.get(provider) if isinstance(provider_config, Mapping) else None
    name = selected_surface_profile(provider, config, entry)
    profile = _profile_body(entry, name)
    effective = effective_entry(entry, name)
    return {
        "surface-profile": name,
        **_dispatch_values(provider, profile, effective, capabilities),
    }


def _dispatch_values(
    provider: str, profile: Mapping, effective: Mapping, capabilities: object,
) -> dict[str, object]:
    """Dispatch-tool values from an already-resolved profile/effective entry."""
    transform = effective.get("agent-transform")
    transform = transform if isinstance(transform, Mapping) else {}
    if "dispatch_tool" in profile:
        dispatch_tool = profile["dispatch_tool"]
    else:
        _found, dispatch_tool = _capability_value(capabilities, provider, "dispatch_tool")
    return {
        "native-dispatch-tool": transform.get("native-dispatch-tool"),
        "dispatch_tool": dispatch_tool,
        "dispatch_tool_unset": "dispatch_tool" in profile and profile["dispatch_tool"] is None,
    }


def resolve_surface_view(
    provider: str,
    config: object,
    provider_config: Mapping,
    tools_config: object,
    capabilities: object,
) -> dict[str, object]:
    """Resolved surface values of *provider* under the selected profile.

    *provider_config* is the registry map (raw or already overlaid by
    :func:`apply_surface_profiles` -- the overlay is idempotent);
    *tools_config* the ``config/provider-tools.yaml`` document; *capabilities*
    the capability map (``{provider: {...}}`` or the wrapped document).
    Raises :class:`UnknownSurfaceProfile` like :func:`apply_surface_profiles`.

    Keys: ``surface-profile`` (name or ``None``), ``agent-discovery``,
    ``agents_dir``, ``rules_dir``, ``skills_dir``, ``mcp-config``,
    ``bash_tool_name``, ``tool-name-map``, ``native-dispatch-tool``,
    ``terminal_tool``, ``dispatch_tool``.
    """
    entry = provider_config.get(provider) if isinstance(provider_config, Mapping) else None
    name = selected_surface_profile(provider, config, entry)
    profile = _profile_body(entry, name)
    effective = effective_entry(entry, name)
    transform = effective.get("agent-transform")
    transform = transform if isinstance(transform, Mapping) else {}
    tool_map = transform.get("tool-name-map")

    view: dict = {
        "surface-profile": name,
        "agent-discovery": effective.get("agent-discovery") is True,
        **_resolved_paths(effective),
        "bash_tool_name": effective.get("bash_tool_name"),
        "tool-name-map": dict(tool_map) if isinstance(tool_map, Mapping) else {},
        "native-dispatch-tool": transform.get("native-dispatch-tool"),
    }

    # terminal_tool: profile > provider-tools.yaml terminal_tool > bash_tool_name.
    if "terminal_tool" in profile:
        view["terminal_tool"] = profile["terminal_tool"]
    else:
        found, value = _provider_file_value(tools_config, "terminal_tool", provider)
        view["terminal_tool"] = value if found else view["bash_tool_name"]

    # dispatch_tool: profile > provider-capabilities.yaml dispatch_tool > unset.
    view["dispatch_tool"] = _dispatch_values(
        provider, profile, effective, capabilities)["dispatch_tool"]
    return view


#: Capability key mapping a surface profile to its runtime-gate value (#1412).
RUNTIME_GATE_BY_SURFACE_KEY = "runtime-gate-by-surface"


def resolve_runtime_gate(
    provider: str,
    config: object,
    provider_config: Mapping,
    capabilities: object,
) -> str:
    """Declared runtime gate of *provider* under the selected surface (#1412).

    ``provider-capabilities.yaml`` ``runtime-gate-by-surface[<profile>]`` wins
    when the project selects a profile (``provider-options.<P>.surface-profile``)
    and the map carries it; otherwise the provider-wide ``runtime_gate`` applies
    (absent -> ``advisory``, fail-safe). Same errors as
    :func:`selected_surface_profile`. This is the *declared* value only; the
    effective tier is still capped by the machine flags.
    """
    entry = provider_config.get(provider) if isinstance(provider_config, Mapping) else None
    name = selected_surface_profile(provider, config, entry)
    if name is not None:
        _found, by_surface = _capability_value(
            capabilities, provider, RUNTIME_GATE_BY_SURFACE_KEY)
        value = by_surface.get(name) if isinstance(by_surface, Mapping) else None
        if value is not None:
            return str(value)
    _found, declared = _capability_value(capabilities, provider, "runtime_gate")
    return str(declared) if declared else "advisory"


#: Capability key declaring the runtime model-override contract (IC-3,
#: SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07).
RUNTIME_MODEL_OVERRIDE_KEY = "runtime_model_override"

#: Surface-scoped declaration map inside :data:`RUNTIME_MODEL_OVERRIDE_KEY`.
RUNTIME_MODEL_BY_SURFACE_KEY = "by-surface"


def resolve_runtime_model_capability(
    provider: str,
    config: dict,
    provider_config: dict,
    capabilities: dict,
) -> dict[str, object]:
    """Effective runtime model-override capability of *provider* (IC-3).

    ``provider-capabilities.yaml`` ``runtime_model_override`` is the base
    declaration; when the project selects a surface profile
    (``provider-options.<P>.surface-profile``) and its optional
    ``by-surface`` map carries that profile, the overlay is merged onto the
    base (same semantics as :func:`merge_profile_override`: a missing key
    inherits, ``null`` unsets). Without a selection the base stays untouched.
    An undeclared provider resolves to ``{}`` (fail-safe: no runtime model
    override). Same errors as :func:`selected_surface_profile`.

    The returned dict is the declaration only -- the effective predicate
    (``supported is True and verified_state == "VERIFIED-RUNTIME"``) is the
    consumer's decision.
    """
    entry = provider_config.get(provider) if isinstance(provider_config, Mapping) else None
    name = selected_surface_profile(provider, config, entry)
    _found, declaration = _capability_value(capabilities, provider, RUNTIME_MODEL_OVERRIDE_KEY)
    resolved = copy.deepcopy(dict(declaration)) if isinstance(declaration, Mapping) else {}
    by_surface = resolved.get(RUNTIME_MODEL_BY_SURFACE_KEY)
    if name is not None and isinstance(by_surface, Mapping):
        overlay = by_surface.get(name)
        if isinstance(overlay, Mapping):
            merge_profile_override(resolved, overlay)
    return resolved


#: ``agent-transform`` key holding a surface tool allow-list (#1416 9e).
TOOL_ALLOWLIST_KEY = "tool-allowlist"


def apply_tool_allowlist(tools: list, allowlist: object) -> tuple[list, list]:
    """Split mapped *tools* into ``(kept, dropped)`` against a surface allow-list.

    ``allowlist`` is ``agent-transform.tool-allowlist`` (#1416 9e); entries
    ending in ``*`` match by prefix. Without a list (``None``/non-list) every
    tool is kept -- the surface is unrestricted. Order is preserved.

    An explicitly empty (or pattern-less) list is a configuration error, not
    "allow nothing": silently dropping every tool would leave the agent with
    no tools at all. Remove the key to leave the surface unrestricted.
    """
    if not isinstance(allowlist, list):
        return list(tools), []
    patterns = [str(item) for item in allowlist if isinstance(item, str) and item]
    if not patterns:
        raise ValueError(
            "tool-allowlist is empty -- it would silently drop every tool; "
            "remove the key for an unrestricted surface or list the allowed tools"
        )

    def _allowed(name: object) -> bool:
        return isinstance(name, str) and any(
            name == item or (item.endswith("*") and name.startswith(item[:-1]))
            for item in patterns
        )

    kept: list = []
    dropped: list = []
    for tool in tools:
        # Evaluate the allow-list once per tool, not once per output list.
        (kept if _allowed(tool) else dropped).append(tool)
    return kept, dropped
