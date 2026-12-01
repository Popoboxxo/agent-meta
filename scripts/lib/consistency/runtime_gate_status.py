"""``--validate`` enforcement status, one line per active provider (#1412).

The line ``<Provider>: <runtime_gate> (<state>)`` makes the honest enforcement
status of every active provider visible next to the other enforcement checks
(:mod:`.orchestrator_strict`, :mod:`.repo_containment`). It is informational
only: it never produces a finding and cannot change the exit code.

``<runtime_gate>`` is the tier declared in ``config/provider-capabilities.yaml``
(absent key -> ``advisory``, the fail-safe default). ``<state>`` is derived from
the *effective* tier that :func:`providers.provider_runtime_gate_tier` resolves
from the machine flags -- a declaration can therefore never read stronger than
the flags support:

* ``enforced``  -- effective tier ``hook`` or ``plugin`` (runtime enforcement)
* ``partial``   -- effective tier ``permission`` (no delegation provenance)
* ``advisory``  -- prompt-only, no runtime enforcement

Provider-agnostic: only registry values are read, no provider name is inspected.
"""
from __future__ import annotations

from pathlib import Path

from .. import providers as providers_lib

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
        declared = caps.get("runtime_gate") or "advisory"
        tier = providers_lib.provider_runtime_gate_tier(pc, caps)
        lines.append(f"{provider}: {declared} ({_STATE_BY_TIER.get(tier, 'advisory')})")
    return lines
