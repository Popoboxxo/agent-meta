"""Dispatch-tool contract and ``--validate`` hint (#1395, IC-1395, spec rev 3.6).

Two provider-agnostic checks over the data of ``config/ai-providers.yaml``
(registry + ``surface-profiles``), ``config/provider-capabilities.yaml`` and
``config/provider-tools.yaml``:

* :func:`check_dispatch_tool_contract` -- rule ``fanout.dispatch-tool-missing``
  (ERROR). It fires ONLY for a provider (or a resolved surface profile) whose
  ``agent-transform`` sets ``native-dispatch-tool: inject``: such a surface
  injects the capability ``dispatch_tool`` into the ``tools:`` list of the
  primary role, so the value must be non-empty, listed in
  ``native_agent_tools`` AND whitelisted in ``provider-tools.yaml``. Every
  declared profile is evaluated (default + each profile), so a selection by a
  project can never reach a broken injection.
* :func:`dispatch_hint_lines` -- the informational ``--validate`` hint
  "Main-Session dispatcht" for every active provider whose SELECTED surface
  profile explicitly unsets ``dispatch_tool`` (``null``): there is no dispatch
  tool to inject, the main session dispatches. Never a finding, never an exit
  code change.

No provider or profile name appears here; everything is read from data. Never
raises on malformed input.
"""
from __future__ import annotations

from typing import Mapping

from ..surface_view import (
    UnknownSurfaceProfile,
    declared_surface_profiles,
    resolve_dispatch_view,
    selected_surface_profile,
)
from .report import Finding, Severity

#: Stable finding label (spec IC-1395); CI greps for it.
CHECK_DISPATCH_TOOL_MISSING = "fanout.dispatch-tool-missing"

_CAPABILITIES_FILE = "config/provider-capabilities.yaml"

#: Spec value of ``agent-transform.native-dispatch-tool`` that enables injection.
INJECT = "inject"


def _whitelist_matches(tool: str, whitelist: list) -> bool:
    return any(
        isinstance(entry, str) and (entry == tool or (entry.endswith("*") and tool.startswith(entry[:-1])))
        for entry in whitelist
    )


def _capability_entry(capabilities: Mapping, provider: str) -> Mapping:
    entry = capabilities.get(provider)
    return entry if isinstance(entry, Mapping) else {}


def _surface_label(provider: str, profile: str | None) -> str:
    return provider if profile is None else f"{provider} (surface profile '{profile}')"


def _whitelist_entry(tools_doc: Mapping, provider: str) -> tuple[str, object]:
    """``(key, value)`` of the provider-tools whitelist for *provider*.

    Exact case-insensitive match over the document keys: the registry may spell
    a provider in mixed case while ``provider-tools.yaml`` uses the lowercase
    form. Lowercasing only the provider would silently miss a document that
    spells it differently (B22).

    Args:
        tools_doc: the loaded ``config/provider-tools.yaml`` mapping.
        provider: the provider name as the registry spells it.

    Returns:
        The matching document key (or the lowercased provider name when no key
        matches) and its value (``None`` when nothing matches).
    """
    lowered = provider.lower()
    for key, value in tools_doc.items():
        if isinstance(key, str) and key.lower() == lowered:
            return key, value
    return lowered, None


def _inject_findings(provider: str, profile: str | None, view: Mapping,
                     caps: Mapping, whitelist_key: str, whitelist: object) -> list[Finding]:
    label = _surface_label(provider, profile)
    tool = view.get("dispatch_tool")
    if not isinstance(tool, str) or not tool.strip():
        return [Finding(
            Severity.ERROR, CHECK_DISPATCH_TOOL_MISSING, _CAPABILITIES_FILE,
            f"Provider '{label}' sets native-dispatch-tool: inject but resolves "
            "no dispatch_tool -- nothing to inject into the primary role's tools.",
            f"Set dispatch_tool for '{provider}' in provider-capabilities.yaml "
            "(or in the surface profile), or drop native-dispatch-tool.",
        )]
    findings: list[Finding] = []
    native = caps.get("native_agent_tools")
    if not isinstance(native, list) or tool not in native:
        findings.append(Finding(
            Severity.ERROR, CHECK_DISPATCH_TOOL_MISSING, _CAPABILITIES_FILE,
            f"Provider '{label}': dispatch_tool '{tool}' is not listed in "
            "native_agent_tools.",
            f"Add '{tool}' to native_agent_tools of '{provider}'.",
        ))
    if not isinstance(whitelist, list) or not _whitelist_matches(tool, whitelist):
        findings.append(Finding(
            Severity.ERROR, CHECK_DISPATCH_TOOL_MISSING, "config/provider-tools.yaml",
            f"Provider '{label}': dispatch_tool '{tool}' is not in the "
            f"provider-tools.yaml whitelist '{whitelist_key}' -- the injected "
            "tool would be reported as unknown at sync time.",
            f"Add '{tool}' to the '{whitelist_key}' whitelist in provider-tools.yaml.",
        ))
    return findings


def check_dispatch_tool_contract(
    provider_config: object, capabilities: object, tools_config: object,
) -> list[Finding]:
    """``fanout.dispatch-tool-missing`` findings (see module docstring)."""
    if not isinstance(provider_config, Mapping) or not isinstance(capabilities, Mapping):
        return []
    tools_doc = tools_config if isinstance(tools_config, Mapping) else {}
    findings: list[Finding] = []
    for provider in sorted(provider_config, key=str):
        entry = provider_config.get(provider)
        if not isinstance(entry, Mapping):
            continue
        profiles = sorted(declared_surface_profiles(entry), key=str)
        for profile in (None, *profiles):
            config = {} if profile is None else {
                "provider-options": {provider: {"surface-profile": profile}}}
            try:
                view = resolve_dispatch_view(str(provider), config, provider_config, capabilities)
            except UnknownSurfaceProfile:  # pragma: no cover - names come from the registry
                continue
            if view["native-dispatch-tool"] != INJECT:
                continue
            whitelist_key, whitelist = _whitelist_entry(tools_doc, str(provider))
            findings += _inject_findings(
                str(provider), profile, view,
                _capability_entry(capabilities, provider),
                whitelist_key, whitelist,
            )
    return findings


def dispatch_hint_lines(config: object, provider_config: object) -> list[str]:
    """Informational lines for active providers whose selected profile unsets ``dispatch_tool``."""
    if not isinstance(config, Mapping) or not isinstance(provider_config, Mapping):
        return []
    from .. import providers as providers_lib

    lines: list[str] = []
    for provider in providers_lib.resolve_providers(dict(config), dict(provider_config)):
        entry = provider_config.get(provider)
        try:
            name = selected_surface_profile(provider, config, entry)
        except UnknownSurfaceProfile:
            continue  # reported by the surface-profile check
        if name is None:
            continue
        body = declared_surface_profiles(entry).get(name)
        if isinstance(body, Mapping) and "dispatch_tool" in body and body["dispatch_tool"] is None:
            lines.append(
                f"{provider}: surface profile '{name}': Main-Session dispatcht "
                "(no dispatch tool is injected for this surface)"
            )
    return lines
