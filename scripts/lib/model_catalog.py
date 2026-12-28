"""Generic model-catalog deprecation helpers (pure, non-mutating).

Provider- and source-agnostic filter/normalization for model catalog entries.
The logic is fully data-driven: it only interprets the common ``status`` field
carried by catalog entries and the structural ``models`` collection key. No
provider or source slug is special-cased — a slug such as ``commandcode`` is
just data, never a branch.

The canonical payload shape is the models.dev catalog::

    {"providers": {"<slug>": {"id": ..., "name": ..., "models": {"<id>": entry}}}}

but the collection helpers also tolerate list-shaped ``models`` (as used by
list-based catalog sources) and ``None`` / non-dict input defensively.

Functions:
    model_status: Normalize an entry's ``status`` string.
    is_deprecated_model: Whether an entry carries an explicit deprecated status.
    filter_modelsdev_models: Filter one model collection (dict id->entry or list).
    filter_modelsdev_provider_node: Copy + filter one provider node.

Every function is pure: inputs are never mutated and new containers are
returned. Stdlib only.
"""

from __future__ import annotations

from typing import Any

#: Normalized status value that marks a model as deprecated.
DEPRECATED_STATUS = "deprecated"

#: Key under which a provider node holds its model collection in a models.dev
#: payload (``providers -> <slug> -> models``). Structural, same for all slugs.
MODELS_KEY = "models"


def model_status(entry: Any) -> str:
    """Return the normalized ``status`` of a model catalog entry.

    The value is ``str((entry or {}).get("status") or "").strip().lower()``.
    A non-dict / ``None`` entry yields ``""`` instead of raising.
    """
    if not isinstance(entry, dict):
        return ""
    return str((entry or {}).get("status") or "").strip().lower()


def is_deprecated_model(entry: Any) -> bool:
    """Return ``True`` iff *entry* has an explicit deprecated status.

    Missing, empty, beta/unknown statuses and non-dict / ``None`` entries are
    NOT deprecated — they must never be hidden by the default filter.
    """
    return model_status(entry) == DEPRECATED_STATUS


def filter_modelsdev_models(
    models: Any, *, include_deprecated: bool = False
) -> Any:
    """Filter a model collection, removing deprecated entries by default.

    Accepts either collection shape found in catalog payloads:

    * ``dict`` mapping model id -> entry (``node["models"]``, iterated via
      ``.values()`` in the admin server), or
    * ``list`` / ``tuple`` of model entries (list-based catalog sources).

    Returns a NEW container of the same kind (dict -> dict, sequence -> list);
    the input collection and the entry dicts are never mutated. When
    *include_deprecated* is true every entry is returned — deprecated entries
    stay on their original ``status`` field and remain identifiable via
    :func:`is_deprecated_model`.

    Non-dict entries are always retained: they cannot be recognized as
    deprecated, so dropping them would lose data. A missing/``None`` collection
    normalizes to an empty dict (the canonical models.dev shape); any other
    unrecognized type is returned unchanged rather than guessed or crashed on.
    """
    if isinstance(models, dict):
        return {
            key: entry
            for key, entry in models.items()
            if include_deprecated or not is_deprecated_model(entry)
        }
    if isinstance(models, (list, tuple)):
        return [
            entry
            for entry in models
            if include_deprecated or not is_deprecated_model(entry)
        ]
    if models is None:
        return {}
    # Unrecognized collection type: do not guess, do not mutate, do not crash.
    return models


def filter_modelsdev_provider_node(
    node: Any, *, include_deprecated: bool = False
) -> Any:
    """Copy a provider node and filter its ``models`` collection.

    The node is copied non-mutatingly (a shallow copy); all sibling keys such
    as ``id``/``name``/``slug`` are preserved and only the ``models`` collection
    is replaced with a filtered copy. The original node, its models collection
    and its entries are never mutated — safe to call on cached payloads.

    A non-dict / ``None`` node is returned unchanged (defensive; never raises).
    """
    if not isinstance(node, dict):
        return node
    filtered_node = dict(node)
    filtered_node[MODELS_KEY] = filter_modelsdev_models(
        node.get(MODELS_KEY), include_deprecated=include_deprecated
    )
    return filtered_node


# ---------------------------------------------------------------------------
# Built-in model-source defaults (regression-safe)
# ---------------------------------------------------------------------------

#: Framework-default model source definitions. Single source of truth for
#: built-in defaults; mirrored in config/model-sources.yaml.
#: Regression-safe: opencode-go/anthropic/google/github-copilot enabled true;
#: commandcode enabled false (provider:null, modelsdev slug commandcode);
#: openrouter-anthropic enabled true kind discovery_adapter.
BUILTIN_MODEL_SOURCES: dict[str, dict[str, Any]] = {
    "opencode-go": {
        "label": "OpenCode Go (models.dev)",
        "kind": "modelsdev",
        "modelsdev_slug": "opencode-go",
        "enabled": True,
        "discovery_adapter": "opencode_go_api",
    },
    "anthropic": {
        "label": "Anthropic (models.dev / docs)",
        "kind": "modelsdev",
        "modelsdev_slug": "anthropic",
        "enabled": True,
        "discovery_adapter": "anthropic_docs",
    },
    "google": {
        "label": "Google (models.dev)",
        "kind": "modelsdev",
        "modelsdev_slug": "google",
        "enabled": True,
    },
    "github-copilot": {
        "label": "GitHub Copilot (models.dev)",
        "kind": "modelsdev",
        "modelsdev_slug": "github-copilot",
        "enabled": True,
    },
    "commandcode": {
        "label": "CommandCode (models.dev, nur Modell-Quelle)",
        "kind": "modelsdev",
        "modelsdev_slug": "commandcode",
        "enabled": False,
        "provider": None,
    },
    "openrouter-anthropic": {
        "label": "OpenRouter (anthropic)",
        "kind": "discovery_adapter",
        "enabled": True,
    },
}

BUILTIN_MODEL_CATALOG_DEFAULTS: dict[str, Any] = {
    "include_deprecated": False,
}


def _copy_source_def(source_def: Any) -> dict[str, Any]:
    """Return a shallow copy of a source definition dict (defensive)."""
    if not isinstance(source_def, dict):
        return {}
    return dict(source_def)


def _copy_sources(sources: Any) -> dict[str, dict[str, Any]]:
    """Return a new dict of shallow-copied source definition dicts."""
    if not isinstance(sources, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for name, source_def in sources.items():
        if not isinstance(name, str):
            continue
        out[name] = _copy_source_def(source_def)
    return out


def filter_modelsdev_payload(
    payload: Any, *, include_deprecated: bool = False, enabled_slugs: Any = None
) -> Any:
    """Copy a models.dev payload and filter its providers/models.

    Returns a NEW payload dict (no mutation). The ``providers`` mapping is
    filtered to *enabled_slugs* when provided (a collection of slug strings);
    each retained provider node has its ``models`` collection filtered by
    :func:`filter_modelsdev_provider_node`.

    * ``enabled_slugs is None`` means "no slug filter" (keep all providers).
    * An empty *enabled_slugs* collection means "keep none".
    * Non-dict payloads or missing/non-dict ``providers`` are returned as a
      shallow copy / unchanged defensively.
    """
    if not isinstance(payload, dict):
        return payload
    result = dict(payload)
    providers = payload.get("providers")
    if not isinstance(providers, dict):
        # Preserve original shape; nothing to filter.
        return result
    allowed: set[str] | None = None
    if enabled_slugs is not None:
        if isinstance(enabled_slugs, (str, bytes)):
            allowed = {str(enabled_slugs)}
        else:
            try:
                allowed = {str(s) for s in enabled_slugs}
            except TypeError:
                # Unusable allowlist type: treat as "no filter" rather than crash.
                allowed = None
    new_providers: dict[str, Any] = {}
    for slug, node in providers.items():
        if allowed is not None and str(slug) not in allowed:
            continue
        new_providers[str(slug)] = filter_modelsdev_provider_node(
            node, include_deprecated=include_deprecated
        )
    result["providers"] = new_providers
    return result


def load_framework_model_sources(agent_meta_root: Any) -> dict[str, Any]:
    """Load framework model-source defaults from ``config/model-sources.yaml``.

    Falls back to :data:`BUILTIN_MODEL_SOURCES` when the file is missing,
    unreadable, malformed, or does not contain a usable mapping. The fallback
    is regression-safe and never raises.
    """
    from pathlib import Path as _Path

    root = _Path(agent_meta_root)
    path = root / "config" / "model-sources.yaml"
    data: Any = None
    try:
        from .io import load_yaml_file

        data = load_yaml_file(path)
    except Exception:
        data = None
    if not isinstance(data, dict):
        return {
            "version": 1,
            "defaults": dict(BUILTIN_MODEL_CATALOG_DEFAULTS),
            "sources": _copy_sources(BUILTIN_MODEL_SOURCES),
        }
    defaults = data.get("defaults")
    sources = data.get("sources")
    return {
        "version": data.get("version", 1),
        "defaults": dict(defaults) if isinstance(defaults, dict) else dict(BUILTIN_MODEL_CATALOG_DEFAULTS),
        "sources": _copy_sources(sources) if isinstance(sources, dict) and sources else _copy_sources(BUILTIN_MODEL_SOURCES),
    }


def resolve_model_catalog_config(
    agent_meta_root: Any,
    project_config: Any = None,
    *,
    warn: Any = None,
) -> dict[str, Any]:
    """Resolve effective model-catalog config (framework defaults + project override).

    Merge rules (project wins, framework defaults as base):
    - ``model-catalog`` missing in project config => framework defaults.
    - ``include_deprecated``: project bool overrides framework default.
    - ``source_overrides``: per-source dict merged (shallow) into known sources;
      unknown source names are ignored and reported via *warn* (no crash).
    - ``enabled_sources``: when provided as a list, acts as an allowlist —
      listed known sources are enabled, listed unknown sources are warned+ignored,
      and known sources not listed are disabled. When absent, source enabled
      flags come from (defaults + source_overrides).

    Unknown sources never crash. *warn* is an optional callable(message: str).
    """
    def _warn(msg: str) -> None:
        if callable(warn):
            try:
                warn(msg)
            except Exception:
                pass

    framework = load_framework_model_sources(agent_meta_root)
    fw_defaults = framework.get("defaults") if isinstance(framework.get("defaults"), dict) else {}
    sources = _copy_sources(framework.get("sources"))

    # Start with framework default for include_deprecated.
    include_deprecated = bool(fw_defaults.get("include_deprecated", False))

    # No project block => framework defaults.
    if not isinstance(project_config, dict):
        return {
            "include_deprecated": include_deprecated,
            "sources": sources,
        }

    block = project_config.get("model-catalog")
    if not isinstance(block, dict):
        return {
            "include_deprecated": include_deprecated,
            "sources": sources,
        }

    # include_deprecated (project wins)
    if "include_deprecated" in block:
        val = block.get("include_deprecated")
        if isinstance(val, bool):
            include_deprecated = val
        else:
            _warn(
                "model-catalog.include_deprecated must be a boolean, got "
                f"{type(val).__name__}; using default {include_deprecated!r}"
            )

    # source_overrides (project wins per source)
    overrides = block.get("source_overrides")
    if isinstance(overrides, dict):
        for name, override in overrides.items():
            if not isinstance(name, str):
                continue
            if name not in sources:
                _warn(f"model-catalog.source_overrides: unknown source {name!r} ignored")
                continue
            if not isinstance(override, dict):
                _warn(f"model-catalog.source_overrides.{name} must be an object; ignored")
                continue
            merged = dict(sources.get(name) or {})
            merged.update(override)
            sources[name] = merged
    elif overrides is not None:
        _warn("model-catalog.source_overrides must be an object; ignored")

    # enabled_sources allowlist (project wins, authoritative when present)
    if "enabled_sources" in block:
        enabled_sources = block.get("enabled_sources")
        if isinstance(enabled_sources, list):
            requested: list[str] = []
            for item in enabled_sources:
                if not isinstance(item, str):
                    _warn(
                        "model-catalog.enabled_sources entry must be a string, got "
                        f"{type(item).__name__}; ignored"
                    )
                    continue
                if item not in sources:
                    _warn(f"model-catalog.enabled_sources: unknown source {item!r} ignored")
                    continue
                requested.append(item)
            requested_set = set(requested)
            for name, source_def in sources.items():
                source_def["enabled"] = name in requested_set
        elif enabled_sources is not None:
            _warn("model-catalog.enabled_sources must be a list; ignored")

    return {
        "include_deprecated": include_deprecated,
        "sources": sources,
    }


def modelsdev_slug_for(source_name: str, config: Any) -> str | None:
    """Return the models.dev provider slug for a source, or ``None``.

    Looks up ``modelsdev_slug`` in the resolved source definition. For a
    ``modelsdev``-kind source without an explicit slug, falls back to the
    source name itself.
    """
    if not isinstance(config, dict):
        return None
    sources = config.get("sources")
    if not isinstance(sources, dict):
        return None
    source_def = sources.get(source_name)
    if not isinstance(source_def, dict):
        return None
    slug = source_def.get("modelsdev_slug")
    if isinstance(slug, str) and slug.strip():
        return slug.strip()
    # Fallback: for modelsdev-kind sources, the source name is the slug.
    if source_def.get("kind") == "modelsdev" and isinstance(source_name, str):
        return source_name
    return None


def iter_enabled_discovery_sources(
    config: Any, kind: str | None = None
) -> list[tuple[str, dict[str, Any]]]:
    """Return enabled sources as ``(name, source_def)`` pairs.

    When *kind* is given, only sources whose ``kind`` matches are returned.
    Order follows the source mapping order.
    """
    if not isinstance(config, dict):
        return []
    sources = config.get("sources")
    if not isinstance(sources, dict):
        return []
    out: list[tuple[str, dict[str, Any]]] = []
    for name, source_def in sources.items():
        if not isinstance(name, str) or not isinstance(source_def, dict):
            continue
        if not source_def.get("enabled", False):
            continue
        if kind is not None and source_def.get("kind") != kind:
            continue
        out.append((name, source_def))
    return out


def enabled_modelsdev_slugs(config: Any) -> list[str]:
    """Return models.dev slugs for enabled ``modelsdev`` sources.

    Deduped, order-preserving. Sources without an explicit ``modelsdev_slug``
    fall back to the source name.
    """
    seen: set[str] = set()
    slugs: list[str] = []
    for name, source_def in iter_enabled_discovery_sources(config, kind="modelsdev"):
        slug = source_def.get("modelsdev_slug")
        if not isinstance(slug, str) or not slug.strip():
            slug = name
        slug = slug.strip()
        if slug and slug not in seen:
            seen.add(slug)
            slugs.append(slug)
    return slugs
