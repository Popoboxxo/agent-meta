"""Declarative issue-label taxonomy: presets, resolution model, validation.

Framework defaults live in ``config/issue-conventions-presets.yaml`` (content
presets + platform projection defaults) and ``config/issue-adapters.yaml``
(tracker adapter registry). No adapter name appears in this module: every
behavioural branch goes through a capability flag or through loaded data.

Nothing in here is active while ``issue-conventions.enabled`` is false — that is
the default, and in that case the rendered output stays byte-identical to the
output without the section (AC-9).

Implemented so far: the preset loaders (T2) and the configuration validator
(T4). The seven-level resolver, projection and renderers follow in T5-T9.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .io import _load_yaml_or_json

ISSUE_PRESETS_CONFIG_YAML = "config/issue-conventions-presets.yaml"

#: Emitted when the ``type`` axis is disabled while the taxonomy is enabled
#: (AC-13). A warning, never an error.
TYPE_AXIS_DISABLED_WARNING = (
    "issue-conventions.taxonomy.type.enabled is false: each issue then carries no "
    "type label, so neither triage nor filtering by kind is possible — enable the "
    "type axis unless the tracker has an equivalent built-in field."
)

#: Emitted when a multi-cardinality axis is projected with a scoped separator.
SCOPED_MULTI_SEPARATOR_WARNING = (
    "issue-conventions.defaults.separator.multi contains ':': a scoped separator on a "
    "multi-cardinality axis lets each new value replace the previous one on trackers "
    "with scoped labels — use a non-scoped separator (e.g. '-') for multi axes."
)


class IssueConfigError(ValueError):
    """Invalid issue-conventions configuration.

    Carries a user-facing message that names the offending path and the required
    state; the CLI maps it to exit code 2 and performs no API call.
    """


# ---------------------------------------------------------------------------
# Preset loading (T2, IC-2)
# ---------------------------------------------------------------------------

def _load_presets_section(agent_meta_root: Path, section: str) -> dict:
    """Load one top-level section of the presets file, dropping ``_``-prefixed keys.

    Same loader pattern as ``conventions.py::load_conventions_presets``: the
    underscore filter keeps documentation/comment keys out of the data model.
    """
    data, _ = _load_yaml_or_json(Path(agent_meta_root) / ISSUE_PRESETS_CONFIG_YAML)
    if not data:
        return {}
    raw = data.get(section)
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise IssueConfigError(
            f"{ISSUE_PRESETS_CONFIG_YAML}: section '{section}' must be a mapping, "
            f"got {type(raw).__name__}."
        )
    return {k: v for k, v in raw.items() if not str(k).startswith("_")}


def load_issue_presets(agent_meta_root: Path) -> dict:
    """Return ``presets.<name>`` from ``config/issue-conventions-presets.yaml``.

    Content level only (axes, values, mapping). Never a code path per preset
    name (AC-2) — callers look a preset up by the configured string.
    """
    return _load_presets_section(agent_meta_root, "presets")


def load_platform_defaults(agent_meta_root: Path) -> dict:
    """Return ``platform.<adapter>`` projection defaults from the presets file.

    Carries projection keys only (``defaults.separator.{single,multi}``,
    ``color-format``) — level 4 of the precedence, hence stronger than
    ``presets.<name>`` (level 5) but weaker than any project value (AC-14).
    """
    return _load_presets_section(agent_meta_root, "platform")


# ---------------------------------------------------------------------------
# Resolution model (stub; extended by T5-T8)
# ---------------------------------------------------------------------------

@dataclass
class AxisValue:
    """One taxonomy value with its own provenance."""

    name: str
    color: str = ""
    description: str = ""
    source: str = ""


@dataclass
class Axis:
    """One taxonomy axis (``type``, ``area`` or ``priority``)."""

    name: str
    enabled: bool = False
    cardinality: str = "single"
    color: str = ""
    label_case: str = "lower"
    max_length: int = 50
    allowed_pattern: str = ""
    values: dict = field(default_factory=dict)
    source: str = ""


@dataclass
class ResolvedTaxonomy:
    """Result of the seven-level resolution (T5).

    Only the fields the validator needs today are declared; T5 adds per-key
    ``SourcedValue`` maps, projection and the rendered-block model.
    """

    enabled: bool = False
    preset: str = "default"
    adapter: str = ""
    axes: dict = field(default_factory=dict)
    mapping: dict = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Configuration validation (T4, AC-12 / AC-13)
# ---------------------------------------------------------------------------

def _axis_label(axis: Axis) -> str:
    return f"issue-conventions.taxonomy.{axis.name}"


def validate_issue_conventions(resolved: ResolvedTaxonomy) -> tuple:
    """Validate a resolved taxonomy; raise ``IssueConfigError`` or return warnings.

    AC-12 (hard errors): an enabled axis without values, and ``enabled: true``
    with no active axis at all. AC-13 (warnings): ``type`` disabled, plus a
    scoped separator on a multi-cardinality axis (allowed, but documented).

    Returns the warning strings instead of ``None`` so the caller can log them;
    an empty tuple means "clean".
    """
    warnings = []

    if not resolved.enabled:
        return ()

    axes = {name: axis for name, axis in (resolved.axes or {}).items() if axis is not None}

    active = [axis for axis in axes.values() if axis.enabled]
    for name in sorted(axes):
        axis = axes[name]
        if axis.enabled and not axis.values:
            raise IssueConfigError(
                f"{_axis_label(axis)}: the axis is enabled but declares no values "
                f"('taxonomy.{name}.values' is empty). Add at least one value or set "
                f"'taxonomy.{name}.enabled: false'."
            )

    if not active:
        raise IssueConfigError(
            "issue-conventions: 'enabled: true' is set but no taxonomy axis is enabled. "
            "Enable at least one of 'taxonomy.type', 'taxonomy.area', "
            "'taxonomy.priority' or remove the section."
        )

    for name in sorted(axes):
        axis = axes[name]
        pattern = axis.allowed_pattern or ""
        if not pattern:
            continue
        try:
            re.compile(pattern)
        except re.error as exc:
            raise IssueConfigError(
                f"{_axis_label(axis)}.allowed-pattern is not a valid regular "
                f"expression ({exc}): {pattern!r}."
            ) from exc

    type_axis = axes.get("type")
    if type_axis is not None and not type_axis.enabled:
        warnings.append(TYPE_AXIS_DISABLED_WARNING)

    separator = (resolved.defaults or {}).get("separator") or {}
    if isinstance(separator, dict):
        multi = separator.get("multi")
        if isinstance(multi, str) and ":" in multi and any(
            axis.enabled and axis.cardinality == "multi" for axis in axes.values()
        ):
            warnings.append(SCOPED_MULTI_SEPARATOR_WARNING)

    return tuple(warnings)
