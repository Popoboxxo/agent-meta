"""``--validate`` enforcement status, one line per active provider (#1412, #1680).

The line ``<Provider>: <runtime_gate> (<state>)`` makes the honest enforcement
status of every active provider visible next to the other enforcement checks
(:mod:`.orchestrator_strict`, :mod:`.repo_containment`). It is informational
only: it never produces a finding and cannot change the exit code.

``<runtime_gate>`` is the tier declared in ``config/provider-capabilities.yaml``
(absent key -> ``advisory``, the fail-safe default). ``<state>`` is derived from
the *effective* tier that :func:`providers.provider_runtime_gate_tier` resolves
from the selected surface profile and the machine flags -- a declaration can
therefore never read stronger than the flags support:

* ``enforced``  -- effective tier ``hook`` or ``plugin`` (runtime enforcement);
  for tier ``hook`` it additionally requires the effective ``hook_product`` to
  match ``HOOK_PROTOCOL_PRODUCT[hook_protocol]`` (data-driven, #1680) -- a
  hook registered where the declared product does not read it is reported as
  ``not enforced: <reason>`` instead of ``enforced``
* ``partial``   -- effective tier ``permission`` (no delegation provenance)
* ``advisory``  -- prompt-only, no runtime enforcement

``<runtime_gate>`` honours ``runtime-gate-by-surface`` for a selected surface
profile (``surface_view.resolve_runtime_gate``); a surface declaring ``advisory``
caps the state at ``advisory`` even where the provider-wide flags say ``hook``.

Provider-agnostic: only registry values are read, no provider name is inspected.
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from .. import providers as providers_lib
from ..surface_view import (
    UnknownSurfaceProfile,
    effective_entry,
    resolve_runtime_gate,
    selected_surface_profile,
)
from .hook_target import hook_target_status

_STATE_BY_TIER = {
    "hook": "enforced",
    "plugin": "enforced",
    "permission": "partial",
    "advisory": "advisory",
}


def runtime_gate_status_lines(
    config: dict, provider_config: dict, agent_meta_root: Path
) -> list[str]:
    """Return ``["<Provider>: <runtime_gate> (<state>)", ...]`` for active providers."""
    capabilities = providers_lib.load_provider_capabilities(agent_meta_root)
    lines: list[str] = []
    for provider in providers_lib.resolve_providers(config, provider_config):
        pc = provider_config.get(provider, {})
        caps = capabilities.get(provider, {})
        caps = caps if isinstance(caps, dict) else {}
        entry = pc if isinstance(pc, Mapping) else {}
        try:
            profile_name = selected_surface_profile(provider, config, entry)
        except UnknownSurfaceProfile:
            # The real ERROR comes from consistency.surface_profiles; this
            # informational line must not abort --validate.
            profile_name = None
        # #1412: per-surface declaration (surface profile) > runtime_gate.
        try:
            declared = resolve_runtime_gate(provider, config, provider_config, capabilities)
        except UnknownSurfaceProfile:
            # The real ERROR comes from consistency.surface_profiles; the
            # informational line must not abort --validate (fallback: runtime_gate).
            declared = caps.get("runtime_gate") or "advisory"
        effective_pc = effective_entry(entry, profile_name)
        tier = providers_lib.provider_runtime_gate_tier(effective_pc, caps)
        if declared == "advisory":
            tier = "advisory"  # surface declares no runtime enforcement
        state = _STATE_BY_TIER.get(tier, "advisory")
        if tier == "hook":
            status, reason = hook_target_status(effective_pc)
            if status != "match":
                state = f"not enforced: {reason or 'hook-target unknown'}"
        lines.append(f"{provider}: {declared} ({state})")
    return lines
