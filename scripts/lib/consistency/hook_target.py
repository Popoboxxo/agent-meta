"""``--validate`` check ``hook-target`` (#1430, IC-2).

Compares the product a provider's hook registration artifact is written for
against the product its ``hook_protocol`` belongs to
(:data:`lib.providers.HOOK_PROTOCOL_PRODUCT`):

* ``hook_product`` names the semantic surface that READS the artifact,
  resolved through the selected surface profile
  (``provider-options.<P>.surface-profile``, see :mod:`lib.surface_view`);
* ``hook_protocol`` selects the registration format/writer.

A mismatch means hooks are registered where the declared product does not
read them (the #1430 bug: a surface profile names a product that does not
read the registration artifact inherited from its protocol). Severity is
``ERROR`` when a surface profile is explicitly selected -- the mismatch is
then a deliberate surface choice -- and ``WARNING`` otherwise (legacy
default, spec OQ-3/OQ-8).

Provider-agnostic: every value is read from the registry data; no provider or
profile name is branched on. A missing ``hook_product`` or an unknown
protocol yields no finding (no guessing -- an unknown protocol stays the
sync's warning), and malformed input never raises.
"""
from __future__ import annotations

from typing import Mapping

from ..providers import HOOK_PROTOCOL_PRODUCT
from ..surface_view import UnknownSurfaceProfile, effective_entry, selected_surface_profile
from .report import Finding, Severity

#: Stable finding label (spec IC-2); CI greps for it.
CHECK_HOOK_TARGET = "hook-target"


def check_hook_targets(
    config: object,
    provider_config: object,
    config_label: str = "project.yaml",
) -> list[Finding]:
    """Findings for hook-enabled providers whose product cannot read the artifact.

    Iterates the whole registry on purpose: spec IC-2 is literal ("every
    provider entry with ``has_hooks == true``"), not only the active providers
    -- a mismatched target is a config defect even when the provider is
    inactive in this project.
    """
    config = config if isinstance(config, Mapping) else {}
    if not isinstance(provider_config, Mapping):
        return []
    findings: list[Finding] = []
    for provider in sorted(provider_config, key=str):
        entry = provider_config.get(provider)
        if not isinstance(entry, Mapping) or entry.get("has_hooks") is not True:
            continue
        try:
            profile_name = selected_surface_profile(str(provider), config, entry)
        except UnknownSurfaceProfile:
            # The surface-profile check reports the unknown selection; skip.
            continue
        effective = effective_entry(entry, profile_name)
        protocol = effective.get("hook_protocol")
        product = effective.get("hook_product")
        expected = HOOK_PROTOCOL_PRODUCT.get(protocol) if isinstance(protocol, str) else None
        if not product or not expected or product == expected:
            continue
        artifact = (effective.get("hooks_config_file")
                    or effective.get("hooks_dir")
                    or "(provider hook default)")
        findings.append(Finding(
            Severity.ERROR if profile_name is not None else Severity.WARNING,
            CHECK_HOOK_TARGET,
            config_label,
            f"{CHECK_HOOK_TARGET}: {provider}: hooks are written to {artifact}, "
            f"but product {product!r} does not read them (protocol "
            f"{protocol!r} belongs to {expected!r})",
            f"Register the hooks where {product!r} reads them, or align "
            f"hook_product with the protocol's product ({expected!r}).",
        ))
    return findings
