"""``--validate`` check ``surface-profile`` (#1411, ADR-B, IC-1411).

Per-profile consistency of the ``surface-profiles`` map a provider entry may
declare in ``config/ai-providers.yaml`` (see :mod:`lib.surface_view`):

* every profile is a mapping;
* a profile that enables ``agent-discovery`` needs the entry's ``discovery``
  path map (otherwise the paths silently stay on the default surface) and must
  not set top-level path keys at the same time (``resolve_discovery_paths``
  replaces them with the ``discovery`` values, so they would be ignored);
* a project selection naming an undeclared profile is reported (the sync
  itself fails on it, AC-1411-0);
* a project ``provider-options.<P>`` key that the selected profile also sets,
  with a different value, is reported -- the profile wins (precedence
  profile > provider file > block default), so the explicit option would be
  ignored silently.

All findings are ``Severity.ERROR``. Provider-agnostic: profiles are read from
the data of every provider entry; no provider or profile name is referenced.
Never raises on malformed input.
"""
from __future__ import annotations

from typing import Mapping

from ..surface_view import (
    SURFACE_PROFILE_OPTION,
    SURFACE_PROFILES_KEY,
    UnknownSurfaceProfile,
    declared_surface_profiles,
    selected_surface_profile,
)
from .report import Finding, Severity

#: Stable finding label (spec IC-1411); CI greps for it.
CHECK_SURFACE_PROFILE = "surface-profile"

_REGISTRY_LABEL = "config/ai-providers.yaml"

#: Top-level path keys the discovery surface overlays (sync_pipeline
#: ``resolve_discovery_paths``) when ``agent-discovery`` is true.
_DISCOVERY_OVERLAID_KEYS = ("agents_dir", "rules_dir", "skills_dir", "mcp-config")


def _profile_findings(provider: str, entry: Mapping) -> list[Finding]:
    findings: list[Finding] = []
    has_discovery = isinstance(entry.get("discovery"), Mapping)
    for name, body in declared_surface_profiles(entry).items():
        where = f"{provider}.{SURFACE_PROFILES_KEY}.{name}"
        if not isinstance(body, Mapping):
            findings.append(Finding(
                Severity.ERROR, CHECK_SURFACE_PROFILE, _REGISTRY_LABEL,
                f"{CHECK_SURFACE_PROFILE}: {where} must be a mapping of overrides",
                f"Declare {where} as a mapping (or remove it).",
            ))
            continue
        if body.get("agent-discovery") is True and not has_discovery:
            findings.append(Finding(
                Severity.ERROR, CHECK_SURFACE_PROFILE, _REGISTRY_LABEL,
                f"{CHECK_SURFACE_PROFILE}: {where} enables agent-discovery but "
                f"{provider} declares no discovery path map",
                f"Add a discovery block to {provider} or drop agent-discovery from {where}.",
            ))
        if body.get("agent-discovery") is True and has_discovery:
            discovery = entry["discovery"]
            for key in _DISCOVERY_OVERLAID_KEYS:
                if key not in body or not discovery.get(key):
                    continue
                findings.append(Finding(
                    Severity.ERROR, CHECK_SURFACE_PROFILE, _REGISTRY_LABEL,
                    f"{CHECK_SURFACE_PROFILE}: {where} sets {key} together with "
                    "agent-discovery: true; the discovery surface overrides it",
                    f"Move {key} into {provider}.discovery or drop it from {where}.",
                ))
    return findings


def _selection_findings(provider: str, entry: Mapping, config: Mapping,
                        config_label: str) -> list[Finding]:
    try:
        name = selected_surface_profile(provider, config, entry)
    except UnknownSurfaceProfile as exc:
        return [Finding(
            Severity.ERROR, CHECK_SURFACE_PROFILE, config_label,
            f"{CHECK_SURFACE_PROFILE}: {exc}",
            f"Use one of the declared profiles or remove {SURFACE_PROFILE_OPTION}.",
        )]
    if name is None:
        return []
    body = declared_surface_profiles(entry).get(name)
    provider_options = config.get("provider-options")
    provider_options = (
        provider_options if isinstance(provider_options, Mapping) else {}
    )
    options = provider_options.get(provider, {})
    if not isinstance(body, Mapping) or not isinstance(options, Mapping):
        return []
    findings: list[Finding] = []
    for key in sorted(set(body) & set(options)):
        if key == SURFACE_PROFILE_OPTION or options[key] == body[key]:
            continue
        findings.append(Finding(
            Severity.ERROR, CHECK_SURFACE_PROFILE, config_label,
            f"{CHECK_SURFACE_PROFILE}: provider-options.{provider}.{key}="
            f"{options[key]!r} conflicts with surface profile {name!r} "
            f"({key}={body[key]!r}); the profile wins",
            f"Remove provider-options.{provider}.{key} or choose another profile.",
        ))
    return findings


def check_surface_profiles(
    config: object,
    provider_config: object,
    config_label: str = "project.yaml",
) -> list[Finding]:
    """Findings for every provider entry that declares ``surface-profiles``."""
    config = config if isinstance(config, Mapping) else {}
    if not isinstance(provider_config, Mapping):
        return []
    findings: list[Finding] = []
    for provider in sorted(provider_config, key=str):
        entry = provider_config.get(provider)
        if not isinstance(entry, Mapping) or SURFACE_PROFILES_KEY not in entry:
            continue
        findings += _profile_findings(str(provider), entry)
        findings += _selection_findings(str(provider), entry, config, config_label)
    return findings
