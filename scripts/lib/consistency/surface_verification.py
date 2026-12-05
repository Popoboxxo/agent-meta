"""#1444: provider surfaces whose generated artifacts are unverified.

Kept out of :mod:`lib.consistency.context_budget` so that module stays under its
line ceiling. The surface/target vocabulary stays single-sourced there via
:func:`surface_target_key` / ``_SURFACE_TARGET_KEYS``.
"""
from __future__ import annotations

from typing import Mapping

from .context_budget import _SURFACE_TARGET_KEYS, surface_target_key


def unverified_surfaces(caps: Mapping) -> list[str]:
    """Sorted target-bearing surfaces whose provider state is ``UNVERIFIED``.

    Only surfaces with an ``_SURFACE_TARGET_KEYS`` entry can produce ignored
    generated artifacts; ``workspace_agents_autoload`` (no target) is excluded
    even though it is UNVERIFIED. Fail-safe: a non-mapping / missing block
    yields ``[]``.
    """
    if not isinstance(caps, Mapping):
        return []
    states = caps.get("surface_verified_state")
    if not isinstance(states, Mapping):
        return []
    return sorted(
        name for name in _SURFACE_TARGET_KEYS
        if surface_target_key(name) is not None
        and states.get(name) == "UNVERIFIED"
    )
