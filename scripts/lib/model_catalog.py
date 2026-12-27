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
