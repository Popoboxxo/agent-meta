"""``--validate`` check ``surface-tool-unmapped`` (#1416 9e, AC-1416-3).

A surface whose tool vocabulary is verified declares a surface allow-list
``agent-transform.tool-allowlist`` (in ``config/ai-providers.yaml``, today only
inside a surface profile). The render maps template tools through
``agent-transform.tool-name-map`` and drops every name outside the allow-list
(:func:`lib.surface_view.apply_tool_allowlist`); this check is the guarantee on
top of it:

* configuration: every ``tool-name-map`` value of the provider block and of
  every declared surface profile that ends up with an allow-list must lie in
  that allow-list -- otherwise the mapping produces a name the render drops;
* rendered files: every ``tools:`` entry of a rendered agent of an active
  provider whose resolved (project-selected) transform has an allow-list must
  lie in it -- a stale render or a hand edit with an unmapped name is reported.

All findings are ``Severity.ERROR`` (``--validate`` exits non-zero). A surface
without the key is never checked (default surfaces stay unrestricted).
Provider-agnostic: only declared config values are read; no provider or profile
name is referenced. Never raises on malformed input.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Mapping

from ..frontmatter import parse_frontmatter_text
from ..surface_view import (
    TOOL_ALLOWLIST_KEY,
    apply_tool_allowlist,
    declared_surface_profiles,
    merge_profile_override,
)
from .foreign_frontmatter_keys import _active_providers, _agents_dir, _iter_agents
from .report import Finding, Severity

#: Stable finding label (spec IC-1416 9e); CI greps for it.
CHECK_SURFACE_TOOL_UNMAPPED = "surface-tool-unmapped"

_REGISTRY_LABEL = "config/ai-providers.yaml"


def _transform(entry: object) -> Mapping:
    transform = entry.get("agent-transform") if isinstance(entry, Mapping) else None
    return transform if isinstance(transform, Mapping) else {}


def _declared_surfaces(provider: str, entry: Mapping):
    """``(label, transform)`` for the block default and each declared profile."""
    base = _transform(entry)
    yield provider, base
    for name, body in sorted(declared_surface_profiles(entry).items(), key=lambda kv: str(kv[0])):
        override = _transform(body) if isinstance(body, Mapping) else {}
        merged = merge_profile_override(copy.deepcopy(dict(base)), override)
        yield f"{provider}.surface-profiles.{name}", merged


def _config_findings(provider: str, entry: Mapping) -> list[Finding]:
    findings: list[Finding] = []
    for label, transform in _declared_surfaces(provider, entry):
        allowlist = transform.get(TOOL_ALLOWLIST_KEY)
        if not isinstance(allowlist, list):
            continue
        tool_map = transform.get("tool-name-map")
        # Drop sentinels (null/false/__DROP__) intentionally remove a tool
        # from the rendered surface (#1708) — they are not tool names.
        drop = {None, False, "__DROP__"}
        values = [
            v for v in (tool_map.values() if isinstance(tool_map, Mapping) else [])
            if v not in drop
        ]
        _kept, dropped = apply_tool_allowlist(values, allowlist)
        for name in dropped:
            findings.append(Finding(
                Severity.ERROR, CHECK_SURFACE_TOOL_UNMAPPED, _REGISTRY_LABEL,
                f"{CHECK_SURFACE_TOOL_UNMAPPED}: {label} tool-name-map maps to "
                f"'{name}', which is not in its {TOOL_ALLOWLIST_KEY}",
                f"Add '{name}' to {label} {TOOL_ALLOWLIST_KEY} or fix the mapping.",
            ))
    return findings


def _rendered_tools(path: Path) -> list:
    try:
        parsed = parse_frontmatter_text(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - fail-soft: unparseable is another check's job
        return []
    tools = parsed.get("tools") if isinstance(parsed, dict) else None
    if isinstance(tools, dict):
        return list(tools)
    return list(tools) if isinstance(tools, list) else []


def _file_findings(provider: str, entry: Mapping, project_root: Path) -> list[Finding]:
    allowlist = _transform(entry).get(TOOL_ALLOWLIST_KEY)
    agents_dir = _agents_dir(dict(entry))
    if not isinstance(allowlist, list) or agents_dir is None:
        return []
    findings: list[Finding] = []
    for path in _iter_agents(project_root / agents_dir, str(entry.get("agent_ext", ".md"))):
        try:
            rel = path.relative_to(project_root).as_posix()
        except ValueError:
            # agents_dir may be absolute; never crash the check on it.
            rel = path.as_posix()
        _kept, dropped = apply_tool_allowlist(_rendered_tools(path), allowlist)
        for name in dropped:
            findings.append(Finding(
                Severity.ERROR, CHECK_SURFACE_TOOL_UNMAPPED, rel,
                f"{CHECK_SURFACE_TOOL_UNMAPPED}: {rel}: tool '{name}' is not in the "
                f"{provider} surface {TOOL_ALLOWLIST_KEY}",
                "Re-run sync.py; if it persists, map the template tool in "
                f"{provider} agent-transform.tool-name-map.",
            ))
    return findings


def check_surface_tool_names(
    project_root: Path,
    config: object,
    provider_config: object,
    selected_config: object = None,
) -> list[Finding]:
    """Findings for every allow-list surface.

    *provider_config* is the declared registry (``load_providers_config(root)``,
    without a profile selection): its block and profiles are checked as
    declared. *selected_config* is the registry loaded WITH the project config
    (``load_providers_config(root, config)``), so the selected profile's
    allow-list and agents directory apply to the rendered files; it defaults to
    *provider_config*.
    """
    config = config if isinstance(config, dict) else {}
    selected = provider_config if selected_config is None else selected_config
    findings: list[Finding] = []
    if isinstance(provider_config, Mapping):
        for provider in sorted(provider_config, key=str):
            entry = provider_config.get(provider)
            if isinstance(entry, Mapping):
                findings += _config_findings(str(provider), entry)
    if isinstance(selected, Mapping):
        for provider in _active_providers(config, dict(selected)):
            entry = selected.get(provider)
            if isinstance(entry, Mapping):
                findings += _file_findings(str(provider), entry, Path(project_root))
    return findings
