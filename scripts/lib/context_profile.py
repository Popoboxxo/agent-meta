"""Context-profile resolution (SPEC-CONTEXT-PROFILES-2026-10-11, IC-01/IC-02).

The profile bundles the context-density measures behind a single opt-in axis
``context-profile`` (``full`` | ``compact``). Resolution is per provider so a
``provider-overrides.<P>.context-profile`` entry can scope ``compact`` to a
single provider without touching the default.

Precedence (spec §4.1, per single setting):

    explicit sub-setting (``context_file.mode``) >
    ``provider-overrides.<P>.context-profile`` >
    ``context-profile`` >
    default

``compact`` implies ``context_file.mode: compact`` only when the mode is not
explicitly set. With no opt-in key every resolved value is the ``full``/``false``
fallback, so renders stay byte-identical to the Phase-1 goldens (AC-01/AC-23).

This module is pure data resolution: no provider literals, no I/O, no render
effect (the provider-injection seam lives in ``config.py`` / ``agent_sync.py``).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, get_args

ProfileValue = Literal["full", "compact"]
SourceValue = Literal["explicit", "provider-override", "profile", "default"]

VALID_PROFILES: tuple = get_args(ProfileValue)


@dataclass(frozen=True)
class ResolvedContextProfile:
    """Effective context profile for one provider.

    Attributes:
        provider: Provider the resolution is scoped to.
        profile: Effective profile axis value (``full`` | ``compact``).
        context_file_mode: Effective entry-file density; follows the profile
            unless ``context_file.mode`` was explicitly set.
        rules_preset: Effective ``rules-preset`` (global setting, default
            ``default``).
        sources: Provenance per setting (``profile``, ``context_file_mode``,
            ``rules_preset``) — one of ``explicit``/``provider-override``/
            ``profile``/``default``. Read-only (a ``MappingProxyType``): a
            frozen dataclass cannot stop a caller from mutating a plain dict
            held in one of its fields (#1594).
    """

    provider: str
    profile: ProfileValue
    context_file_mode: ProfileValue
    rules_preset: str
    sources: Mapping[str, SourceValue]

    def __post_init__(self) -> None:
        # Freeze the provenance map too: ``frozen=True`` only blocks attribute
        # rebinding, not in-place mutation of a mutable field value.
        object.__setattr__(self, "sources", MappingProxyType(dict(self.sources)))


def _validate_profile(value: object, where: str) -> ProfileValue:
    if value not in VALID_PROFILES:
        raise ValueError(
            f"invalid {where}: {value!r} (expected one of: "
            f"{', '.join(VALID_PROFILES)})"
        )
    return value  # type: ignore[return-value]


def _override_profile(config: Mapping, provider: str) -> ProfileValue | None:
    """Return the per-provider profile value, or ``None`` when not set.

    A non-mapping block, a missing provider entry or a ``None`` value is treated
    as "not set" (inherit), mirroring the null-block convention (issue #741).
    """
    overrides = config.get("provider-overrides")
    if not isinstance(overrides, Mapping):
        return None
    entry = overrides.get(provider)
    if not isinstance(entry, Mapping):
        return None
    value = entry.get("context-profile")
    if value is None:
        return None
    return _validate_profile(value, f"provider-overrides.{provider}.context-profile")


def resolve_context_profile(config: dict, provider: str) -> ResolvedContextProfile:
    """Resolve the effective context profile for ``provider``.

    Raises:
        ValueError: when ``context-profile`` (global or per provider override)
            carries a value outside the ``full``/``compact`` enum.
    """
    override_profile = _override_profile(config, provider)
    global_profile = config.get("context-profile")

    if override_profile is not None:
        profile: ProfileValue = override_profile
        profile_source: SourceValue = "provider-override"
    elif global_profile is not None:
        profile = _validate_profile(global_profile, "context-profile")
        profile_source = "profile"
    else:
        profile = "full"
        profile_source = "default"

    explicit_mode: ProfileValue | None = None
    context_file = config.get("context_file")
    if isinstance(context_file, Mapping) and context_file.get("mode") in VALID_PROFILES:
        explicit_mode = context_file.get("mode")  # type: ignore[assignment]

    if explicit_mode is not None:
        context_file_mode: ProfileValue = explicit_mode
        mode_source: SourceValue = "explicit"
    else:
        context_file_mode = profile
        mode_source = profile_source

    preset_key_present = config.get("rules-preset") is not None
    rules_preset = config.get("rules-preset") or "default"

    sources: dict[str, SourceValue] = {
        "profile": profile_source,
        "context_file_mode": mode_source,
        "rules_preset": "explicit" if preset_key_present else "default",
    }

    return ResolvedContextProfile(
        provider=provider,
        profile=profile,
        context_file_mode=context_file_mode,
        rules_preset=str(rules_preset),
        sources=sources,
    )


def resolve_shared_file_profile(
    profiles: Iterable[ResolvedContextProfile],
) -> ProfileValue:
    """Downgrade a shared context file to ``full`` if any sharer is ``full``.

    Safe side (ADR-5/Q12): one ``full`` sharer forces ``full`` for the whole
    shared file. An empty iteration is also ``full`` (nothing to compress).
    """
    seen = False
    for resolved in profiles:
        seen = True
        if resolved.profile == "full":
            return "full"
    return "compact" if seen else "full"


def resolve_shared_emit_roster(roster_by_provider: Mapping[str, bool]) -> bool:
    """Whether a *shared* context file must emit the compact agent roster.

    C2/C3/IC-06 (SPEC-CONTEXT-PROFILES-2026-10-11): one physical file is shared
    by providers with mixed ``roster_in_harness`` flags and is rendered once, so
    the roster decision must be the same for every sharer. Safe side (mirroring
    :func:`resolve_shared_file_profile`): emit the roster as soon as ONE sharer
    has ``roster_in_harness`` false — that reader depends on the generated list.

    Returns:
        ``True`` iff at least one sharer has ``roster_in_harness`` false; ``False``
        when every sharer keeps the roster in its harness. An empty mapping is the
        safe side too: nothing proves the roster is harness-provided, so the list
        stays (``True``).
    """
    for roster_in_harness in roster_by_provider.values():
        if not roster_in_harness:
            return True
    return not roster_by_provider


def _variables_for(profile: ProfileValue) -> dict[str, str]:
    return {
        "CONTEXT_PROFILE": profile,
        "CONTEXT_PROFILE_COMPACT": "true" if profile == "compact" else "false",
    }


def context_profile_provider_variables(config: dict, provider: str) -> dict[str, str]:
    """Return ``CONTEXT_PROFILE``/``CONTEXT_PROFILE_COMPACT`` for ``provider``."""
    resolved = resolve_context_profile(config, provider)
    return _variables_for(resolved.profile)


def context_profile_log_lines(config: dict, providers: Iterable[str]) -> list[str]:
    """One INFO summary line per provider (AC-29).

    Format: ``context-profile: <P> profile=<…> mode=<…> preset=<…>
    (sources: <setting>=<source>, …)``. The provenance makes ``source=explicit``
    (``context_file.mode``) visible in ``sync.log``.
    """
    lines: list[str] = []
    for provider in providers:
        resolved = resolve_context_profile(config, provider)
        sources = ", ".join(
            f"{key}={resolved.sources[key]}" for key in sorted(resolved.sources)
        )
        lines.append(
            f"context-profile: {provider} profile={resolved.profile} "
            f"mode={resolved.context_file_mode} preset={resolved.rules_preset} "
            f"(sources: {sources})"
        )
    return lines


def context_profile_override_warnings(
    config: dict,
    providers: Iterable[str],
    context_files: Mapping[str, str] | None = None,
) -> list[str]:
    """One warning per provider whose explicit ``context_file.mode: full``
    overrides an active ``compact`` profile (#1182).

    ``context_files`` maps provider -> entry-file name (falls back to the
    provider name when unknown).
    """
    lines: list[str] = []
    for provider in providers:
        resolved = resolve_context_profile(config, provider)
        if resolved.profile == "compact" and resolved.sources[
            "context_file_mode"
        ] == "explicit" and resolved.context_file_mode == "full":
            name = (context_files or {}).get(provider, provider)
            lines.append(
                f"context-profile.mode-override: '{name}' renders "
                "context_file.mode=full while context-profile=compact is active; "
                "the compact render (gate card, roster, reference skills) still applies"
            )
    return lines


def context_profile_variables(
    config: dict,
    provider: str,
    shared_users: Iterable[str],
) -> dict[str, str]:
    """Shared-file wrapper around :func:`context_profile_provider_variables`.

    Applies :func:`resolve_shared_file_profile` across ``shared_users ∪
    {provider}`` so a shared file renders ``full`` as soon as one sharer is
    ``full``; otherwise the per-provider values are returned unchanged.
    """
    users = set(shared_users) | {provider}
    profiles = [resolve_context_profile(config, user) for user in sorted(users)]
    if resolve_shared_file_profile(profiles) == "full":
        return _variables_for("full")
    return context_profile_provider_variables(config, provider)
