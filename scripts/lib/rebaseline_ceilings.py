"""Rebaseline ceiling re-pin block (issue #1115, spec step 7).

Extracted from :mod:`lib.rebaseline_pipeline` so that module stays under its
line ceiling; the pipeline re-exports :func:`ceiling_repin_block`. Pure logic:
no file is written, no console output (unusable input is reported through
``warnings``, never printed).
"""
from __future__ import annotations

import warnings
from typing import Any, List

_TOLERANCE_MIN_BYTES = 256
_TOLERANCE_RATIO = 0.02
_TOLERANCE_MAX_BYTES = 4096


def _pin_value(pins: Any, provider: str, artifact: str) -> Any:
    """Look up an Ist pin in a nested, flat or tuple-keyed pin mapping."""
    if not pins:
        return None
    if (provider, artifact) in pins:
        return pins[(provider, artifact)]
    provider_map = pins.get(provider)
    if isinstance(provider_map, dict):
        return provider_map.get(artifact)
    return pins.get("{}/{}".format(provider, artifact))


def ceiling_repin_block(report: Any, ist_full: Any, ist_compact: Any) -> str:
    """Render the ready-to-apply ceiling re-pin block (output only).

    Artifacts whose measured value stays within the documented tolerance are
    skipped. No file is written, so tolerance constants and ceiling tables stay
    byte-identical (issue #1115: verification remains a human step).

    A non-numeric pin or measurement (hand-edited table, ``null``, a unit
    string) cannot be compared or re-pinned: the artifact is skipped with a
    ``RuntimeWarning`` instead of aborting the whole block with
    ``ValueError``/``TypeError`` (#1593).
    """
    lines: List[str] = []
    for provider, artifacts in dict(report or {}).items():
        for artifact, stat in dict(artifacts or {}).items():
            measured = stat.get("bytes") if isinstance(stat, dict) else stat
            old = _pin_value(ist_full, provider, artifact)
            base = "full"
            if old is None:
                old = _pin_value(ist_compact, provider, artifact)
                base = "compact"
            if old is None or measured is None:
                continue
            try:
                old_bytes = int(old)
                measured_bytes = int(measured)
            except (TypeError, ValueError):
                warnings.warn(
                    "ceiling re-pin: skipping {}/{} — non-numeric pin/measurement "
                    "(old={!r}, measured={!r})".format(provider, artifact, old, measured),
                    RuntimeWarning,
                    stacklevel=2,
                )
                continue
            tolerance = min(
                max(_TOLERANCE_MIN_BYTES, int(_TOLERANCE_RATIO * old_bytes)),
                _TOLERANCE_MAX_BYTES,
            )
            if abs(measured_bytes - old_bytes) <= tolerance:
                continue
            lines.append(
                "CE {} {} {} old={} new={}".format(
                    base, provider, artifact, old, measured
                )
            )
    return "\n".join(lines)
