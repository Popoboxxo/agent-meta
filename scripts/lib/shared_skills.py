"""Shared skills-target predicate (IC-1..IC-3, IC-9, issue #1427).

Two providers write the *same* ``skills_dir`` (for example a provider whose
``discovery`` surface resolves to ``.agents/skills`` and another that declares
that path directly). Where that happens, the lazy-rule channel renders two
bodies into one physical directory, so the bodies have to agree byte for byte.
This module answers only one question -- *which resolved paths are claimed by
more than one active provider* -- and it answers it purely by path equality:
there is no provider-name literal anywhere, because a name-keyed exception
would rot the moment a new provider opts into the same discovery surface.

Two callers share this module (§A1, §C1.2): the rule renderer, which neutralises
the bodies it writes, and the ``--validate`` gate, which reports divergence.

**Ordering invariant (normative, spec §A1 rule 2).** :func:`resolve_skills_targets`
resolves *every* provider entry itself through :func:`_effective_entry_for_render`
and never treats the caller's ``skills_dir`` as authoritative. The reason is that
``apply_discovery_migration`` (``scripts/lib/sync_pipeline.py:542-571``) writes
the resolved entry back for **the current provider only**
(``sync_pipeline.py:861-862``), so the registry a caller passes in is a
partially migrated map whose content depends on sync-loop position. Trusting the
caller's key would therefore make this provider's "is it shared?" answer depend
on iteration order -- reintroducing the last-writer-wins hole one layer up.
``resolve_discovery_paths`` is idempotent, so re-resolving an already-resolved
entry simply converges.

The surface-profile half of the entry *is* authoritative and is read as given:
the caller applied it via ``providers.load_providers_config(agent_meta_root,
config)`` (``providers.py:348``). This module re-derives only the discovery
overlay, never the profile.

No module-level caching: the sync loop and ``--validate`` each call once per
provider, and the cost is O(providers²) over a nine-entry registry.
"""
from __future__ import annotations

import posixpath
from pathlib import Path
from typing import Mapping

from .providers import resolve_providers

__all__ = [
    "resolve_skills_targets",
    "shared_skills_dirs",
    "skills_dir_is_shared",
]


def resolve_skills_targets(
    config: dict, provider_config: dict, agent_meta_root: Path
) -> dict[str, str]:
    """Map every **active** provider to its discovery-resolved ``skills_dir``.

    The provider set is ``providers.resolve_providers(config, provider_config)``
    -- the project's configured writers, not every provider merely *defined* in
    the registry (``is_provider_active`` alone is the wrong predicate; see
    ``scripts/lib/external_tools_drift.py:333-342``). Entries without a
    non-empty string ``skills_dir`` are skipped.

    *agent_meta_root* is part of the IC-1 call shape so that every consumer
    (rule renderer, ``--validate`` gate) names the framework root at the same
    position; the resolution itself reads no framework file.

    Never raises: malformed input (``None``, a non-mapping registry, a non-dict
    entry, an unknown provider name, a malformed ``provider-deactivation``
    block) yields ``{}``.
    """
    if not isinstance(config, Mapping):
        return {}
    try:
        providers = resolve_providers(config, provider_config)
    except (TypeError, ValueError, AttributeError, KeyError):
        # Mirrors consistency/foreign_frontmatter_keys.py:100-105: an
        # unusable config means "no writers we can reason about", not a crash.
        # ``AttributeError``/``KeyError`` widen the spec's TypeError/ValueError
        # fallback to the shapes a malformed registry actually surfaces
        # (e.g. ``provider-deactivation`` given as a string), so rule 6 holds.
        return {}
    if not isinstance(providers, list):
        return {}
    if provider_config is None or not isinstance(provider_config, Mapping):
        return {}

    targets: dict[str, str] = {}
    for provider in providers:
        if not isinstance(provider, str) or not provider:
            continue
        entry = provider_config.get(provider)
        if not isinstance(entry, Mapping):
            continue
        resolved = _effective_entry_for_render(entry)
        if not isinstance(resolved, Mapping):
            continue
        skills_dir = resolved.get("skills_dir")
        if not isinstance(skills_dir, str) or not skills_dir.strip():
            continue
        targets[provider] = skills_dir
    return targets


def _effective_entry_for_render(pc: object) -> object:
    """Return *pc* with the discovery overlay applied (IC-9 resolution seam).

    This is the single place where a renderer- or gate-facing entry is resolved,
    so ``resolve_skills_targets`` and the rule renderer can never disagree, and
    a test can patch exactly one thing. Non-mapping input is returned unchanged
    (the caller owns the guard).

    ``resolve_discovery_paths`` is imported lazily inside the function: it lives
    in ``sync_pipeline``, which imports ``rules``, which imports this module --
    a module-level import would close the cycle. The accepted precedent is
    ``surface_view._resolved_paths`` (``scripts/lib/surface_view.py:154-163``).
    """
    if not isinstance(pc, Mapping):
        return pc
    from .sync_pipeline import resolve_discovery_paths

    return resolve_discovery_paths(pc)


def _path_key(path: str) -> str:
    """Normalized comparison key for a configured skills_dir.

    Two providers may name the same directory with different spelling
    (``./.agents/skills`` vs ``.agents/skills/``); path equality has to
    compare the normalized form, not the raw string (issue #1593).
    """
    return posixpath.normpath(path.strip().replace("\\", "/"))


def shared_skills_dirs(targets: Mapping) -> dict[str, list[str]]:
    """Return ``{path: sorted providers}`` for paths claimed by >= 2 providers.

    Non-mapping input, non-string paths and non-string provider names are
    ignored. A provider that names the same path more than once counts once
    (the claimants are a set) and paths are compared normalized (see
    :func:`_path_key`). Never raises.
    """
    if not isinstance(targets, Mapping):
        return {}
    claimants: dict[str, set[str]] = {}
    for provider, path in targets.items():
        if not isinstance(provider, str) or not provider:
            continue
        if not isinstance(path, str) or not path.strip():
            continue
        claimants.setdefault(_path_key(path), set()).add(provider)
    return {
        path: sorted(providers)
        for path, providers in sorted(claimants.items())
        if len(providers) >= 2
    }


def skills_dir_is_shared(targets: Mapping, provider: str) -> bool:
    """``True`` iff *provider* claims a path that at least one other provider also claims.

    Unknown or omitted providers, non-mapping ``targets`` and unreadable entries
    all return ``False``; paths are compared normalized. Never raises.
    """
    if not isinstance(targets, Mapping) or not isinstance(provider, str) or not provider:
        return False
    path = targets.get(provider)
    if not isinstance(path, str) or not path.strip():
        return False
    key = _path_key(path)
    for other, other_path in targets.items():
        if other == provider or not isinstance(other_path, str) or not other_path.strip():
            continue
        if _path_key(other_path) == key:
            return True
    return False
