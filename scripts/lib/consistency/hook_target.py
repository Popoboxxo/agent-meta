"""``--validate`` checks for hook targets and event maps (#1430, IC-2/IC-4).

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
sync's warning), and malformed input never raises. ``--validate``'s
enforcement status line reuses :func:`hook_target_status` so a ``hook`` tier
only reads ``enforced`` when the hook product matches the protocol's product.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

from ..hooks import (
    NON_RUNTIME_HOOK_EVENTS,
    collect_hook_sources,
    hook_extra_events,
    parse_hook_metadata,
)
from ..providers import HOOK_PROTOCOL_PRODUCT
from ..surface_view import UnknownSurfaceProfile, effective_entry, selected_surface_profile
from .report import Finding, Severity

#: Stable finding label (spec IC-2); CI greps for it.
CHECK_HOOK_TARGET = "hook-target"


def hook_target_status(effective_entry: object) -> tuple[str, str | None]:
    """Compare an effective entry's ``hook_product`` with its protocol product.

    Returns ``(status, reason)`` where *status* is one of:

    * ``"match"`` -- ``hook_product`` equals
      ``HOOK_PROTOCOL_PRODUCT[hook_protocol]`` (``reason`` is ``None``);
    * ``"mismatch"`` -- both are declared and differ;
    * ``"missing-product"`` -- the protocol has a known product but
      ``hook_product`` is absent or empty;
    * ``"unknown"`` -- no/unknown protocol, or malformed input (never raises).

    *reason* is a short human-readable explanation for every non-match status,
    phrased without nested parentheses so callers can embed it in a status
    line. Provider-agnostic: only ``HOOK_PROTOCOL_PRODUCT`` is consulted.
    """
    if not isinstance(effective_entry, Mapping):
        return "unknown", "hook-target unknown -- provider entry is not a mapping"
    protocol = effective_entry.get("hook_protocol")
    if not isinstance(protocol, str):
        return "unknown", "hook-target unknown -- hook_protocol is not declared"
    expected = HOOK_PROTOCOL_PRODUCT.get(protocol)
    if expected is None:
        return "unknown", (
            f"hook-target unknown -- hook_protocol {protocol!r} has no known "
            f"product, hook_product is {effective_entry.get('hook_product')!r}"
        )
    product = effective_entry.get("hook_product")
    if not product:
        return "missing-product", (
            f"hook-product missing -- protocol {protocol!r} belongs to "
            f"{expected!r}, hook_product is not declared"
        )
    if product == expected:
        return "match", None
    return "mismatch", (
        f"hook-target mismatch -- protocol {protocol!r} belongs to "
        f"{expected!r}, hook_product is {product!r}"
    )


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
        status, _reason = hook_target_status(effective)
        if status != "mismatch":
            # Missing product / unknown protocol / match: no finding.
            continue
        protocol = effective.get("hook_protocol")
        product = effective.get("hook_product")
        expected = HOOK_PROTOCOL_PRODUCT.get(protocol)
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


def check_hook_event_maps(
    config: object,
    provider_config: object,
    agent_meta_root: Path,
    config_label: str = "project.yaml",
) -> list[Finding]:
    """Validate every effective ``hook_event_map`` (issue #1430, IC-4).

    ``hook_event_map`` maps an agent-meta runtime event to the provider event
    name the writer must register instead. The map ships per surface profile
    (a provider's surface-profile block), so the key is checked only when
    present -- an absent map yields no finding. The canonical agent-meta event
    set is derived from the hook sources' own ``# event:`` metadata minus
    :data:`lib.hooks.NON_RUNTIME_HOOK_EVENTS`, never from a second list.

    Severity is always ``WARNING``: a bad map mis-registers a hook, but never
    corrupts write state. An absent (or explicitly ``null``) map is the unset
    convention from :mod:`lib.surface_view` and yields no finding. Malformed
    input never raises.
    """
    config = config if isinstance(config, Mapping) else {}
    if not isinstance(provider_config, Mapping):
        return []
    platforms = config.get("platforms", [])
    canonical: set[str] | None = None
    findings: list[Finding] = []
    for provider in sorted(provider_config, key=str):
        entry = provider_config.get(provider)
        if not isinstance(entry, Mapping) or entry.get("has_hooks") is not True:
            continue
        try:
            profile_name = selected_surface_profile(str(provider), config, entry)
        except UnknownSurfaceProfile:
            # The surface-profile check reports the unknown selection.
            continue
        effective = effective_entry(entry, profile_name)
        if "hook_event_map" not in effective:
            continue
        if canonical is None:  # lazy: no map anywhere -> no hook-source scan
            canonical = _canonical_runtime_events(
                agent_meta_root, platforms if isinstance(platforms, list) else [])
        findings.extend(
            _event_map_findings(str(provider), effective, canonical, config_label))
    return findings


def _canonical_runtime_events(agent_meta_root: Path, platforms: list[str]) -> set[str]:
    """Canonical agent-meta runtime event names (issue #1430, IC-4).

    Derived from the ``# event:`` header of every collected hook source plus
    every event a hook opts into via ``# extra_events:`` (issue #1529),
    minus :data:`lib.hooks.NON_RUNTIME_HOOK_EVENTS` (``Manual`` is invoked
    explicitly, never registered) -- there is deliberately no second
    hardcoded event list.
    """
    events: set[str] = set()
    for source_path, _ in collect_hook_sources(agent_meta_root, platforms):
        try:
            text = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        meta = parse_hook_metadata(text)
        event = meta.get("event")
        if event:
            events.add(event)
        events.update(extra_event for extra_event, _, _ in hook_extra_events(meta))
    return events - NON_RUNTIME_HOOK_EVENTS


def _event_map_findings(
    provider: str, entry: Mapping, canonical: set[str], config_label: str
) -> list[Finding]:
    """Findings for one provider's effective ``hook_event_map`` value."""
    if "hook_event_map" not in entry:
        return []
    raw = entry.get("hook_event_map")
    if raw is None:
        return []  # explicit unset (surface_view convention): nothing to check
    if not isinstance(raw, Mapping):
        return [Finding(
            Severity.WARNING,
            CHECK_HOOK_TARGET,
            config_label,
            f"{CHECK_HOOK_TARGET}: {provider}: hook_event_map must be a mapping "
            f"of agent-meta event -> provider event string, got "
            f"{type(raw).__name__} {raw!r}",
            "Declare hook_event_map as a YAML mapping, e.g. "
            "``PreToolUse: <provider event>``.",
        )]
    findings: list[Finding] = []
    known = ", ".join(sorted(canonical)) or "(none)"
    for event, target in raw.items():
        if not isinstance(event, str) or event not in canonical:
            findings.append(Finding(
                Severity.WARNING,
                CHECK_HOOK_TARGET,
                config_label,
                f"{CHECK_HOOK_TARGET}: {provider}: hook_event_map key "
                f"{event!r} is not an agent-meta runtime event (known: {known})",
                "Use an event declared by a hook source (see hooks/*/ "
                "``# event:`` headers) or remove the entry.",
            ))
        if not isinstance(target, str) or not target.strip():
            findings.append(Finding(
                Severity.WARNING,
                CHECK_HOOK_TARGET,
                config_label,
                f"{CHECK_HOOK_TARGET}: {provider}: hook_event_map[{event!r}] "
                f"must be a non-empty string, got {target!r}",
                "Name the provider event this agent-meta event maps to.",
            ))
    return findings
