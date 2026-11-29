"""Declarative issue-label taxonomy: presets, resolution, projection, rendering.

Framework defaults live in ``config/issue-conventions-presets.yaml`` (content
presets + platform projection defaults) and ``config/issue-adapters.yaml``
(tracker adapter registry). No adapter name appears in this module: every
behavioural branch goes through a capability flag or through loaded data.

Nothing in here is active while ``issue-conventions.enabled`` is false — that is
the default, and in that case the rendered output stays byte-identical to the
output without the section (AC-9).

Layer overview:
    T2  preset loaders
    T4  configuration validator
    T5  seven-level resolver with per-key ``source``
    T6  axis gate / ``enabled: false`` neutral model
    T7  projection and label-name limits
    T8  ``--explain`` model
    T9  rendered template blocks + legacy role constants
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

#: Framework constant (D15 / K-18): triage labels are status, not classification.
#: They are never part of the taxonomy, never created or pruned by the sync.
TRIAGE_LABELS = ("triage", "needs-info")

#: Top-level keys of the section that carry resolved content (everything else is
#: transport/behaviour and is handled elsewhere).
_CONTENT_KEYS = ("taxonomy", "mapping", "defaults")

#: Schema defaults that are not a plain static path lookup.
_UNSET = object()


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
# Resolution model (T5)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SourcedValue:
    """One resolved value together with the precedence level that produced it."""

    value: object = ""
    source: str = "schema-default"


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
class Projection:
    """Resolved projection settings (separator per cardinality, colour, limits)."""

    separator_single: SourcedValue = field(
        default_factory=lambda: SourcedValue("/", "schema-default"))
    separator_multi: SourcedValue = field(
        default_factory=lambda: SourcedValue("/", "schema-default"))
    color_format: SourcedValue = field(
        default_factory=lambda: SourcedValue("{color}", "schema-default"))
    label_case: SourcedValue = field(
        default_factory=lambda: SourcedValue("lower", "schema-default"))
    max_length: SourcedValue = field(
        default_factory=lambda: SourcedValue(50, "schema-default"))
    allowed_pattern: SourcedValue = field(
        default_factory=lambda: SourcedValue("", "schema-default"))
    sources: dict = field(default_factory=dict)


@dataclass
class ResolvedTaxonomy:
    """Result of the seven-level resolution (T5).

    ``defaults`` stays a nested plain dict (``separator``/``language``/
    ``title-format``/``closing-keywords``) so ``validate_issue_conventions`` and
    the template renderers keep working on a simple value model; provenance
    lives in ``sources`` / ``overridden_sources``.
    """

    enabled: bool = False
    preset: str = "default"
    adapter: str = ""
    language: str = "english"
    axes: dict = field(default_factory=dict)
    mapping: dict = field(default_factory=dict)
    defaults: dict = field(default_factory=dict)
    projection: Projection = field(default_factory=Projection)
    sources: dict = field(default_factory=dict)
    overridden_sources: dict = field(default_factory=dict)
    create_policy: str = "warn-and-omit"
    warnings: tuple = ()

    def active_axes(self) -> tuple:
        """Enabled axes only, stable order (axis gate, T6).

        A disabled axis contributes no values, no projected label and no source
        entry for its values.
        """
        return tuple(
            self.axes[name] for name in sorted(self.axes)
            if self.axes[name].enabled
        )


# ---------------------------------------------------------------------------
# Seven-level resolver (T5/T6, AC-14 / AC-15)
# ---------------------------------------------------------------------------

def _flatten(prefix: str, node, flat: dict, containers: dict) -> None:
    """Flatten a nested mapping into dotted paths; record container paths.

    Lists and scalars are leaves. ``containers`` records every mapping path so
    callers can detect "this value name is defined here" independent of which
    sub-key the winning level carries.
    """
    if isinstance(node, dict):
        if prefix:
            containers[prefix] = True
            if not node:
                flat[prefix] = {}
        for key, value in node.items():
            if str(key).startswith("_"):
                continue
            path = f"{prefix}.{key}" if prefix else str(key)
            _flatten(path, value, flat, containers)
        return
    if prefix:
        flat[prefix] = node


def _content_subtree(node) -> dict:
    """Only taxonomy/mapping/defaults — the resolved content of a section."""
    if not isinstance(node, dict):
        return {}
    return {
        key: value for key, value in node.items()
        if key in _CONTENT_KEYS and not str(key).startswith("_")
    }


_AXIS_SCHEMA_DEFAULTS = {
    "enabled": False,
    "cardinality": "single",
    "color": "",
    "label-case": "lower",
    "max-length": 50,
    "allowed-pattern": "",
}
_VALUE_SCHEMA_DEFAULTS = {"color": "", "description": ""}
_DEFAULT_SCHEMA_DEFAULTS = {
    "defaults.color-format": "{color}",
    "defaults.label-case": "lower",
    "defaults.max-length": 50,
    "defaults.allowed-pattern": "",
    "defaults.language": "english",
    "defaults.title-format": "{type}: {description}",
    "defaults.closing-keywords": [],
}


def _schema_default(path: str):
    """Level 7: the documented schema default for ``path`` (or ``_UNSET``).

    Only the paths this resolver actually reads have a default; ``mapping.*``
    and value-name containers have none (their existence is data-driven).
    """
    if path.startswith("taxonomy."):
        if ".values." in path:
            return _VALUE_SCHEMA_DEFAULTS.get(path.rsplit(".", 1)[-1], _UNSET)
        parts = path.split(".")
        if len(parts) == 3:
            return _AXIS_SCHEMA_DEFAULTS.get(parts[2], _UNSET)
        return _UNSET
    return _DEFAULT_SCHEMA_DEFAULTS.get(path, _UNSET)


class _Resolver:
    """Per-leaf merge over the ordered precedence levels.

    Each level is ``(source, content_tree)``; stronger levels come first.
    Per leaf the strongest definition wins, value names are unioned across
    levels, and every weaker defining level is recorded for ``--explain``
    (AC-15).
    """

    def __init__(self, levels):
        self._levels = []
        for source, tree in levels:
            flat, containers = {}, {}
            _flatten("", tree, flat, containers)
            self._levels.append((source, flat, containers))
        self._cache = {}
        self.overridden = {}
        self.resolved_sources = {}

    def resolve(self, path: str):
        if path in self._cache:
            return self._cache[path]
        winner = None
        weaker = []
        for source, flat, _containers in self._levels:
            if path in flat:
                if winner is None:
                    winner = SourcedValue(flat[path], source)
                elif source not in weaker:
                    weaker.append(source)
        if winner is None:
            default = _schema_default(path)
            if default is _UNSET:
                self._cache[path] = None
                return None
            winner = SourcedValue(default, "schema-default")
        elif weaker:
            self.overridden[path] = tuple(weaker)
        self._cache[path] = winner
        self.resolved_sources[path] = winner.source
        return winner

    def container_source(self, path: str) -> str:
        """Strongest level whose tree contains the mapping at ``path``."""
        for source, _flat, containers in self._levels:
            if path in containers:
                return source
        return "schema-default"

    def leaf_paths(self) -> set:
        paths = set()
        for _source, flat, _containers in self._levels:
            paths |= set(flat)
        return paths

    def container_paths(self) -> set:
        paths = set()
        for _source, _flat, containers in self._levels:
            paths |= set(containers)
        return paths


def _legacy_issue_language(config: dict, agent_meta_root: Path) -> str:
    """``conventions.issues.language`` — the pre-taxonomy source (issue #579)."""
    try:
        from .conventions import resolve_conventions
        resolved = resolve_conventions(config or {}, agent_meta_root)
    except ValueError:
        return ""
    issues = resolved.get("issues") if isinstance(resolved, dict) else None
    if isinstance(issues, dict):
        return str(issues.get("language") or "")
    return ""


def _axis_scalar(resolver: _Resolver, axis_name: str, key: str,
                 fallback: SourcedValue):
    """Axis-level key wins over the adapter/projection default (T7).

    The axis key exists with a schema default (level 7); a schema-default hit
    means "not configured per axis", so the projection value is used instead —
    otherwise the adapter default would be shadowed by the schema.
    """
    sourced = resolver.resolve(f"taxonomy.{axis_name}.{key}")
    if sourced is None or sourced.source == "schema-default":
        return fallback.value
    return sourced.value


def _build_axes(resolver: _Resolver, projection: Projection) -> dict:
    leaf_paths = resolver.leaf_paths()
    container_paths = resolver.container_paths()
    axis_names = sorted({
        path.split(".")[1]
        for path in leaf_paths
        if path.startswith("taxonomy.") and len(path.split(".")) >= 3
    })
    value_names = {}
    for path in container_paths:
        parts = path.split(".")
        if len(parts) == 4 and parts[0] == "taxonomy" and parts[2] == "values":
            value_names.setdefault(parts[1], set()).add(parts[3])

    axes = {}
    for name in axis_names:
        enabled_sv = resolver.resolve(f"taxonomy.{name}.enabled")
        enabled = bool(enabled_sv.value) if enabled_sv is not None else False
        cardinality_sv = resolver.resolve(f"taxonomy.{name}.cardinality")
        color_sv = resolver.resolve(f"taxonomy.{name}.color")
        axis = Axis(
            name=name,
            enabled=enabled,
            cardinality=str(cardinality_sv.value) if cardinality_sv else "single",
            color=str(color_sv.value) if color_sv else "",
            label_case=str(_axis_scalar(resolver, name, "label-case",
                                        projection.label_case)),
            max_length=int(_axis_scalar(resolver, name, "max-length",
                                        projection.max_length)),
            allowed_pattern=str(_axis_scalar(resolver, name, "allowed-pattern",
                                             projection.allowed_pattern)),
            source=enabled_sv.source if enabled_sv is not None else "schema-default",
        )
        if enabled:
            for value_name in sorted(value_names.get(name, ())):
                color = resolver.resolve(f"taxonomy.{name}.values.{value_name}.color")
                description = resolver.resolve(
                    f"taxonomy.{name}.values.{value_name}.description")
                value_source = resolver.container_source(
                    f"taxonomy.{name}.values.{value_name}")
                axis.values[value_name] = AxisValue(
                    name=value_name,
                    color=str(color.value) if color else "",
                    description=str(description.value) if description else "",
                    source=value_source,
                )
                resolver.resolved_sources.setdefault(
                    f"taxonomy.{name}.values.{value_name}", value_source)
        axes[name] = axis
    return axes


def _build_mapping(resolver: _Resolver) -> dict:
    mapping = {}
    for path in sorted(resolver.container_paths() | resolver.leaf_paths()):
        parts = path.split(".")
        if len(parts) == 2 and parts[0] == "mapping":
            sourced = resolver.resolve(path)
            if sourced is not None and not isinstance(sourced.value, dict):
                mapping[parts[1]] = str(sourced.value)
    return mapping


def _select_adapter(config: dict, agent_meta_root: Path, section: dict, adapter):
    """Resolve the tracker adapter (data-driven; no provider literal)."""
    from .issue_adapters import load_issue_adapters, select_adapter

    if adapter is not None and hasattr(adapter, "defaults") and hasattr(adapter, "id"):
        return adapter
    adapters = load_issue_adapters(agent_meta_root, config)
    configured = str(adapter) if isinstance(adapter, str) else (
        section.get("adapter") or "inherit")
    return select_adapter(adapters, str(configured), config)


def resolve_issue_conventions(config: dict, agent_meta_root: Path, *,
                              adapter=None) -> ResolvedTaxonomy:
    """Resolve the issue taxonomy over the seven precedence levels (AC-14).

    Precedence, strongest first (per dotted key path):
        1. ``issue-conventions.platform-overrides.<adapter>.<path>``  ``project:platform-overrides:<adapter>``
        2. ``issue-conventions.<path>``                                ``project``
        3. content of an explicitly configured project preset         ``project:preset:<name>``
        4. ``platform.<adapter>.<path>`` from the presets file         ``framework:platform:<adapter>``
        5. content of ``presets.<preset name>``                        ``preset:<name>``
        6. ``adapters.<id>.defaults.<path>`` (projection keys)         ``adapter:<id>``
        7. schema defaults                                            ``schema-default``

    Language precedence in enabled mode (deliberately outside the seven levels,
    preserving the issue #579 semantics and ``tests/test_issue_language.py``):
    ``issue-conventions.defaults.language`` > ``conventions.issues.language`` >
    ``"english"``. In DISABLED mode only the pre-taxonomy source applies —
    ``conventions.issues.language`` > ``"english"`` — because a section that
    does not activate the taxonomy must not change today's ``ISSUE_LANGUAGE``
    (AC-9).

    Disabled or missing section: returns ``ResolvedTaxonomy(enabled=False)``
    immediately with only the legacy language — no adapter load, no separator
    resolution, no repository resolution (K-4). ``project`` / ``adapters`` are
    never touched in that case, so ``derive_builder_vars`` stays safe.
    """
    config = config or {}
    section = config.get("issue-conventions")
    section = section if isinstance(section, dict) else {}
    legacy_language = _legacy_issue_language(config, agent_meta_root)
    project_language = ((section.get("defaults") or {}).get("language")
                        if isinstance(section.get("defaults"), dict) else None)

    if not section.get("enabled", False):
        language = legacy_language or "english"
        return ResolvedTaxonomy(enabled=False, language=language,
                                defaults={"language": language})

    preset_name = str(section.get("preset") or "default")
    explicit_preset = "preset" in section and bool(section.get("preset"))

    selected = _select_adapter(config, agent_meta_root, section, adapter)
    presets = load_issue_presets(agent_meta_root)
    platform_defaults = load_platform_defaults(agent_meta_root)
    if preset_name not in presets:
        if explicit_preset:
            raise IssueConfigError(
                f"issue-conventions.preset '{preset_name}' is unknown; available "
                f"presets: {', '.join(sorted(presets)) or '(none)'}."
            )
        framework_preset = {}
    else:
        framework_preset = presets[preset_name]

    overrides = section.get("platform-overrides")
    override_tree = {}
    if isinstance(overrides, dict) and isinstance(overrides.get(selected.id), dict):
        override_tree = _content_subtree(overrides[selected.id])

    levels = [
        (f"project:platform-overrides:{selected.id}", override_tree),
        ("project", _content_subtree(section)),
        (f"project:preset:{preset_name}", framework_preset if explicit_preset else {}),
        (f"framework:platform:{selected.id}",
         platform_defaults.get(selected.id) or {}),
        # Level 3 vs 5 are mutually exclusive: an explicit project preset owns
        # the content (level 3); otherwise the framework preset is level 5.
        (f"preset:{preset_name}", {} if explicit_preset else framework_preset),
        (f"adapter:{selected.id}", {"defaults": dict(selected.defaults or {})}),
    ]
    resolver = _Resolver(levels)

    defaults_node = section.get("defaults")
    defaults_node = defaults_node if isinstance(defaults_node, dict) else {}
    if project_language:
        language = str(project_language)
        language_source = "project"
    elif legacy_language:
        language = legacy_language
        language_source = "conventions:issues"
    else:
        language = "english"
        language_source = "schema-default"

    sep_single = resolver.resolve("defaults.separator.single")
    sep_multi = resolver.resolve("defaults.separator.multi")
    for separator_path, sourced in (
        ("defaults.separator.single", sep_single),
        ("defaults.separator.multi", sep_multi),
    ):
        if sourced is None:
            raise IssueConfigError(
                f"issue-conventions.{separator_path}: no separator resolves — "
                f"neither level 4 ('platform.{selected.id}.{separator_path}' in "
                f"{ISSUE_PRESETS_CONFIG_YAML}) nor level 6 "
                f"('adapters.{selected.id}.defaults') provides it. Declare it in "
                "the adapter registry or the platform defaults; the schema has no "
                "separator default."
            )
    color_format = resolver.resolve("defaults.color-format")
    label_case = resolver.resolve("defaults.label-case")
    max_length = resolver.resolve("defaults.max-length")
    allowed_pattern = resolver.resolve("defaults.allowed-pattern")
    title_format = resolver.resolve("defaults.title-format")
    closing_keywords = resolver.resolve("defaults.closing-keywords")

    projection = Projection(
        separator_single=sep_single,
        separator_multi=sep_multi,
        color_format=color_format,
        label_case=label_case,
        max_length=max_length,
        allowed_pattern=allowed_pattern,
        sources=dict(resolver.resolved_sources),
    )
    projection.sources["defaults.language"] = language_source

    defaults = {
        "separator": {
            "single": sep_single.value,
            "multi": sep_multi.value,
        },
        "language": language,
        "title-format": title_format.value if title_format else "{type}: {description}",
        "closing-keywords": list(closing_keywords.value) if closing_keywords else [],
    }

    axes = _build_axes(resolver, projection)
    mapping = _build_mapping(resolver)

    sources = dict(resolver.resolved_sources)
    overridden_sources = dict(resolver.overridden)
    # Axis gate: a disabled axis contributes no value-level source entries.
    for name, axis in axes.items():
        if axis.enabled:
            continue
        prefix = f"taxonomy.{name}.values"
        for path in [p for p in sources if p.startswith(prefix)]:
            del sources[path]
        for path in [p for p in overridden_sources if p.startswith(prefix)]:
            del overridden_sources[path]

    resolved = ResolvedTaxonomy(
        enabled=True,
        preset=preset_name,
        adapter=selected.id,
        language=language,
        axes=axes,
        mapping=mapping,
        defaults=defaults,
        projection=projection,
        sources=sources,
        overridden_sources=overridden_sources,
        create_policy=str(((section.get("create") or {}).get("on-missing-label"))
                          or "warn-and-omit")
        if isinstance(section.get("create"), dict) else "warn-and-omit",
    )

    # AC-20: validate every projected label before any HTTP call.
    for axis in resolved.active_axes():
        for value_name, value in sorted(axis.values.items()):
            label = project_label(axis, value_name, resolved.projection)
            validate_label_name(label, resolved.projection, axis=axis,
                                value=value_name, source=value.source)
    return resolved


# ---------------------------------------------------------------------------
# Projection and limits (T7, AC-2b / AC-20)
# ---------------------------------------------------------------------------

def project_label(axis: Axis, value, projection: Projection) -> str:
    """Project ``<axis><separator><value>``; returns an UNENCODED name.

    Separator by cardinality (``single`` / ``multi``), then label-case
    normalisation. Encoding happens in the transport layer only (K-7).
    """
    name = value.name if isinstance(value, AxisValue) else str(value)
    separator = (
        projection.separator_single.value
        if axis.cardinality == "single"
        else projection.separator_multi.value
    )
    label = f"{axis.name}{separator}{name}"
    case = str(axis.label_case or projection.label_case.value or "lower")
    if case == "lower":
        return label.lower()
    if case == "upper":
        return label.upper()
    return label


def format_color(value: str, projection: Projection) -> str:
    """Render a colour for display in the canonical form (``#d73a4a``).

    Two normalisations, both display-only:

    * Case and whitespace: the value is trimmed and lowercased, matching the
      canonical form that ``build_desired_labels`` compares against and the
      adapter body templates send. A preset written as ``color: "#D73A4A"``
      therefore renders ``#d73a4a`` — display, diff and payload agree.
    * Prefix: every leading ``#`` is dropped before the template is applied, so
      the template owns the prefix and a pre-prefixed value never renders
      ``##d73a4a``. The result carries exactly one ``#`` when the adapter's
      ``color-format`` declares one, and none otherwise.
    """
    template = str(projection.color_format.value or "{color}")
    raw = str(value or "").strip().lstrip("#").lower()
    return template.replace("{color}", raw)


def validate_label_name(name: str, projection: Projection, *, axis=None,
                        value: str = "", source: str = "") -> None:
    """Enforce ``max-length`` and ``allowed-pattern`` before any HTTP (AC-20).

    An axis-level limit beats the adapter/projection default: when ``axis`` is
    passed, its effective values are used. The error names axis, value, limit
    and the resolved source.
    """
    if axis is not None:
        max_length = int(axis.max_length)
        pattern = str(axis.allowed_pattern or "")
        limit_source = projection.max_length.source
    else:
        max_length = int(projection.max_length.value)
        pattern = str(projection.allowed_pattern.value or "")
        limit_source = projection.max_length.source
    label = f"{axis.name}/{value}" if axis is not None else (value or name)
    resolved_source = source or limit_source
    if len(name) > max_length:
        raise IssueConfigError(
            f"issue-conventions: label {label!r} projects to {name!r} "
            f"({len(name)} characters), exceeding max-length {max_length} "
            f"(source: {limit_source})."
        )
    if pattern and not re.fullmatch(pattern, name):
        raise IssueConfigError(
            f"issue-conventions: label {label!r} projects to {name!r}, which does "
            f"not match allowed-pattern {pattern!r} (source: {resolved_source})."
        )


# ---------------------------------------------------------------------------
# Explain (T8, AC-14 / AC-15)
# ---------------------------------------------------------------------------

def render_explain(resolved: ResolvedTaxonomy) -> list:
    """Stable, sorted ``<key> ← <source>`` lines for every axis and its values."""
    if not resolved.enabled:
        return []
    lines = []
    for name in sorted(resolved.axes):
        axis = resolved.axes[name]
        if axis.enabled:
            for value_name in sorted(axis.values):
                source = axis.values[value_name].source
                lines.append(_explain_line(
                    f"{name}/{value_name}", source,
                    resolved.overridden_sources.get(
                        f"taxonomy.{name}.values.{value_name}")))
        else:
            lines.append(_explain_line(
                name, axis.source,
                resolved.overridden_sources.get(f"taxonomy.{name}.enabled")))
    separator = resolved.projection.separator_single
    lines.append(_explain_line(
        "separator", separator.source,
        resolved.overridden_sources.get("defaults.separator.single")))
    return lines


def _explain_line(key: str, source: str, overruled) -> str:
    line = f"{key} ← {source}"
    if overruled:
        line += f" (overruled: {', '.join(overruled)})"
    return line


# ---------------------------------------------------------------------------
# Legacy role blocks (T9, AC-6 / AC-9)
# ---------------------------------------------------------------------------
# Verbatim copies of the hardcoded fragments in the four consumer templates,
# frozen before the templates are switched to the placeholders (T11-T14). In
# disabled mode the per-role overlay restores exactly these strings, so the
# output stays byte-identical (AC-9). No trailing newline.

_LEGACY_FEEDBACK_TABLE = (
    "| Type | Title prefix | Label(s) | When |\n"
    "|------|--------------|----------|------|\n"
    "| `bug` | `fix:` | `bug` | Reproducible misbehavior |\n"
    "| `feat` | `feat:` | `enhancement` | New capability / feature |\n"
    "| `improvement` | `improvement:` | `improvement` | Improve existing function |\n"
    "| `docs` | `docs:` | `documentation` | Doc gap or outdated |\n"
    "| `security` | `security:` | `security` | Security-relevant problem |\n"
    "| `question` | `question:` | `question` | Need for clarification |"
)

_LEGACY_META_LABEL_MAP = (
    "- `bug`, `enhancement`, `improvement`, `documentation`, `design`, `feature-request`\n"
    "- Platform label if platform-specific\n"
    "- Severity: P0-P3 (as in the `bug-feature-analyzer` matrix)"
)

_LEGACY_BFA_TAXONOMY_TABLE = (
    "**Priority rating:**\n"
    "\n"
    "| Criterion | P0 | P1 | P2 | P3 |\n"
    "|-----------|----|----|----|----|\n"
    "| BUG | Data-loss, security | Feature broken | Cosmetic | Typos |\n"
    "| FEATURE | \u2014 | Blocks others | Important | Nice-to-have |\n"
    "| USER-ERROR | \u2014 | Frequent | Occasional | One-off |"
)

_LEGACY_BFA_TRIAGE_LABELS = (
    "**Label schema:** apply triage labels consistently: `triage` (awaiting triage), "
    "`needs-info` (follow-up outstanding), `bug` / `feature` (confirmed classification)."
)

_LEGACY_GIT_TITLE_FORMAT = (
    "**Issue-Titel-Format:** `<type>: <description>` — Types: `feat`, `fix`, "
    "`docs`, `chore`, `refactor`, `test`, `perf` (identisch zum "
    "Commit-Type-Vokabular, siehe `commit-conventions.md`)."
)
_LEGACY_GIT_LABEL_MAP = "**Labels:** `type: <type>` (Namespace-Label je Issue-Type)."
_LEGACY_GIT_CLOSING_KEYWORDS = (
    "**Closing-Keywords:** `Fixes #123`, `Closes #123`, `Resolves #123` im PR/Commit."
)

_ISSUE_VARIABLES = (
    "ISSUE_TAXONOMY_TABLE",
    "ISSUE_LABEL_MAP",
    "ISSUE_TITLE_FORMAT",
    "ISSUE_CLOSING_KEYWORDS",
    "ISSUE_TRIAGE_LABELS",
    "ISSUE_TAXONOMY_ENABLED",
)


def _legacy(**overrides) -> dict:
    block = {name: "" for name in _ISSUE_VARIABLES}
    block["ISSUE_TAXONOMY_ENABLED"] = "false"
    block.update(overrides)
    return block


#: Per-role legacy fragments (K-1). ``__default__`` is the neutral block used
#: globally in disabled mode; the four roles restore their own text.
LEGACY_ROLE_BLOCKS = {
    "__default__": _legacy(),
    "feedback": _legacy(ISSUE_TAXONOMY_TABLE=_LEGACY_FEEDBACK_TABLE),
    "meta-feedback": _legacy(
        ISSUE_LABEL_MAP=_LEGACY_META_LABEL_MAP,
        ISSUE_TAXONOMY_TABLE="",
    ),
    "bug-feature-analyzer": _legacy(
        ISSUE_TAXONOMY_TABLE=_LEGACY_BFA_TAXONOMY_TABLE,
        ISSUE_TRIAGE_LABELS=_LEGACY_BFA_TRIAGE_LABELS,
    ),
    "git": _legacy(
        ISSUE_TITLE_FORMAT=_LEGACY_GIT_TITLE_FORMAT,
        ISSUE_LABEL_MAP=_LEGACY_GIT_LABEL_MAP,
        ISSUE_CLOSING_KEYWORDS=_LEGACY_GIT_CLOSING_KEYWORDS,
        ISSUE_TAXONOMY_TABLE="",
    ),
}


# ---------------------------------------------------------------------------
# Missing-label policy on issue creation (T19, AC-17)
# ---------------------------------------------------------------------------

#: The three modes of ``issue-conventions.create.on-missing-label`` (AC-17).
CREATE_POLICY_MODES = ("warn-and-omit", "create", "fail")


@dataclass(frozen=True)
class CreatePolicy:
    """Behaviour when a taxonomy label is missing while an issue is created.

    ``pre_sync`` means the label set is synced before the issue is written
    (``sync.py --labels --apply``); ``omit_on_missing`` drops the missing label
    and keeps the issue; ``abort_on_missing`` refuses the creation. Exactly one
    of ``omit_on_missing``/``abort_on_missing`` is set.
    """

    pre_sync: bool
    omit_on_missing: bool
    abort_on_missing: bool


def normalize_create_policy(mode) -> str:
    """Canonical mode name; empty and unknown values fall back to the default."""
    text = str(mode or "").strip().lower()
    return text if text in CREATE_POLICY_MODES else "warn-and-omit"


def creation_policy(mode) -> CreatePolicy:
    """Map ``create.on-missing-label`` onto the three flags (AC-17).

    ``warn-and-omit`` (default, also for unknown/empty values) warns and drops
    the label. ``create`` syncs the label set first (the rendered hint names
    ``sync.py --labels --apply``). ``fail`` aborts the issue creation.
    """
    name = normalize_create_policy(mode)
    if name == "create":
        return CreatePolicy(pre_sync=True, omit_on_missing=False,
                            abort_on_missing=False)
    if name == "fail":
        return CreatePolicy(pre_sync=False, omit_on_missing=False,
                            abort_on_missing=True)
    return CreatePolicy(pre_sync=False, omit_on_missing=True,
                        abort_on_missing=False)


def render_creation_policy(resolved: ResolvedTaxonomy) -> str:
    """The active missing-label rule plus all three mode names (T19).

    Appended to :func:`render_label_map`; it is **not** a seventh template
    variable. Disabled mode renders ``""``, like every other renderer.
    """
    if not resolved.enabled:
        return ""
    name = normalize_create_policy(resolved.create_policy)
    policy = creation_policy(name)
    lines = [f"- Missing label on create \u2014 active mode: `{name}`."]
    if policy.pre_sync:
        lines.append(
            "- Before creating the issue: run `python scripts/sync.py "
            "--labels --apply` so every taxonomy label exists."
        )
    if policy.abort_on_missing:
        lines.append(
            "- If a label is missing: abort the issue creation and report the "
            "missing label."
        )
    if policy.omit_on_missing:
        lines.append(
            "- If a label is missing: warn and omit that label; the issue is "
            "still created."
        )
    lines.append(
        "- Modes: `warn-and-omit` (default, omit and warn) | `create` (sync "
        "the labels first) | `fail` (abort)."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Renderers (T9, AC-6)
# ---------------------------------------------------------------------------

def render_taxonomy_table(resolved: ResolvedTaxonomy) -> str:
    """Markdown table: every active axis value with projected label and colour."""
    if not resolved.enabled:
        return ""
    rows = []
    for axis in resolved.active_axes():
        for name in sorted(axis.values):
            value = axis.values[name]
            label = project_label(axis, name, resolved.projection)
            color = format_color(value.color, resolved.projection)
            rows.append(
                f"| {axis.name} | `{name}` | `{label}` | `{color}` | "
                f"{value.description} |"
            )
    if not rows:
        return ""
    header = [
        "| Axis | Value | Label | Color | Description |",
        "|------|-------|-------|-------|-------------|",
    ]
    return "\n".join(header + rows)


def render_label_map(resolved: ResolvedTaxonomy) -> str:
    """Commit type → issue type mapping plus the single-value and create rules."""
    if not resolved.enabled:
        return ""
    lines = [
        f"- `{commit}` \u2192 `{issue}`"
        for commit, issue in sorted((resolved.mapping or {}).items())
    ]
    lines.append("- Apply exactly one value per single-cardinality axis per issue.")
    lines.append(
        f"- Missing label on create: `{resolved.create_policy}` "
        "(warn-and-omit | create | fail)."
    )
    policy = render_creation_policy(resolved)
    if policy:
        lines.append(policy)
    return "\n".join(lines)


def render_title_format(resolved: ResolvedTaxonomy) -> str:
    if not resolved.enabled:
        return ""
    return str((resolved.defaults or {}).get("title-format")
               or "{type}: {description}")


def render_closing_keywords(resolved: ResolvedTaxonomy) -> str:
    if not resolved.enabled:
        return ""
    keywords = (resolved.defaults or {}).get("closing-keywords") or []
    return ", ".join(f"`{keyword}`" for keyword in keywords)


def render_triage_labels(resolved: ResolvedTaxonomy) -> str:
    """Triage labels from the framework constant — never from the taxonomy (D15)."""
    return (
        "apply triage labels consistently: "
        "`triage` (awaiting triage), `needs-info` (follow-up outstanding) — "
        "these are status labels, not part of the taxonomy."
    )


def render_issue_variables(resolved: ResolvedTaxonomy) -> dict:
    """The six template variables for one resolved taxonomy (T9).

    Enabled: taxonomy-derived text. Disabled: the neutral legacy block, so a
    template never sees an unresolved placeholder.
    """
    if not resolved.enabled:
        return dict(LEGACY_ROLE_BLOCKS["__default__"])
    return {
        "ISSUE_TAXONOMY_TABLE": render_taxonomy_table(resolved),
        "ISSUE_LABEL_MAP": render_label_map(resolved),
        "ISSUE_TITLE_FORMAT": render_title_format(resolved),
        "ISSUE_CLOSING_KEYWORDS": render_closing_keywords(resolved),
        "ISSUE_TRIAGE_LABELS": render_triage_labels(resolved),
        "ISSUE_TAXONOMY_ENABLED": "true",
    }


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
