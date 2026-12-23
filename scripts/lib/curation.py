"""Curation helpers for the model registry.

The curation file (``config/model-curation.yaml`` in the framework,
``.meta-config/model-curation.yaml`` in a consumer project, see
:mod:`scripts.lib.model_library`) is the source of truth for model visibility:

* ``blacklist`` — hard exclusion, filtered during discovery, never appears in
  the generated registry.
* ``disabled`` — soft exclusion, stays in the registry but is hidden from tier
  dropdowns and pickers in the admin UI.

Both lists default to empty when the file is missing or malformed, so callers
can rely on ``load_curation()`` returning a usable dict in all environments.
"""

import os
from pathlib import Path
from typing import Any

from .frontmatter import _YAML_AVAILABLE
from .io import load_yaml_file, write_atomic

try:
    import yaml as _yaml  # only used by save_curation's YAML dump
except ImportError:  # pragma: no cover - exercised in environments without PyYAML
    _yaml = None

CURATION_FILE = os.path.join("config", "model-curation.yaml")


def _default() -> dict[str, list[str]]:
    """Return a fresh copy of the default curation document."""
    return {"blacklist": [], "disabled": []}


def _normalize(data: Any) -> dict[str, list[str]]:
    """Coerce a parsed YAML document into the canonical curation shape."""
    if not isinstance(data, dict):
        return _default()
    result = _default()
    for key in ("blacklist", "disabled"):
        value = data.get(key, [])
        if isinstance(value, list):
            result[key] = [str(item) for item in value]
    return result


def load_curation_file(path: Path) -> dict[str, list[str]]:
    """Load one curation file.

    Returns the default (both lists empty) if the file is missing, unreadable,
    or PyYAML is unavailable -- the fail-soft semantics of the canonical
    single-file loader (Issue #479).
    """
    raw = load_yaml_file(Path(path), on_error="default", default=_default())
    return _normalize(raw)


def load_curation(root: str) -> dict[str, list[str]]:
    """Load ``config/model-curation.yaml`` from the framework root ``root``."""
    return load_curation_file(Path(root) / CURATION_FILE)


def save_curation_file(path: Path, data: dict[str, list[str]]) -> None:
    """Write ``data`` to ``path`` atomically.

    Args:
        path: Target file; missing parent directories are created.
        data: Curation dict; only the ``blacklist`` and ``disabled`` keys are
            persisted, both coerced to lists of strings.

    Raises:
        RuntimeError: If PyYAML is not available in the runtime.
    """
    if not _YAML_AVAILABLE:
        raise RuntimeError("PyYAML is required to write model-curation.yaml")
    write_atomic(
        Path(path),
        _yaml.safe_dump(_normalize(data), default_flow_style=False, sort_keys=False),
    )


def save_curation(root: str, data: dict[str, list[str]]) -> None:
    """Write ``data`` to ``config/model-curation.yaml`` below ``root``."""
    save_curation_file(Path(root) / CURATION_FILE, data)
