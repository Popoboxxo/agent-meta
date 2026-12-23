"""Model library: which model registry, prices and curation apply to a project.

Two installations exist (SPEC-model-library-update-models):

* **Master** -- ``agent_meta_root == project_root``. Its library is
  ``config/generated/model-registry.json`` plus ``config/pricing-overlay.yaml``
  and ``config/model-curation.yaml``.
* **Consumer** -- the framework is embedded (submodule). It is never written;
  everything project-owned lives below ``<project>/.meta-config/``.

A consumer picks its layers with ``model-library.source``: ``local`` (default,
frozen copy, no upstream) or ``global`` (framework first, local files on top).
``model-library.entries`` always win. Readers never raise on broken files: a
defective layer is skipped with a warning.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from .curation import load_curation_file
from .errors import SyncError
from .io import load_yaml_file, write_atomic, yaml_safe_load

logger = logging.getLogger(__name__)

REGISTRY, PRICING, CURATION = "registry", "pricing", "curation"
_FILES = {
    REGISTRY: "generated/model-registry.json",
    PRICING: "pricing-overlay.yaml",
    CURATION: "model-curation.yaml",
}
#: Upstream prices/curation as last copied into the project. It is the merge
#: base of :func:`adopt_upstream`: only values the user did not touch follow
#: upstream.
_BASE_FILE = "generated/model-library-base.json"
#: Fewer models than this are treated as a failed discovery, never as data.
MIN_MODELS = 10


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def is_master(agent_meta_root: Path, project_root: Path) -> bool:
    """True when the project is the framework checkout itself."""
    return Path(agent_meta_root).resolve() == Path(project_root).resolve()


def library_source(project_config: Mapping[str, Any] | None) -> str:
    """Return ``model-library.source``; anything but ``global`` means ``local``."""
    block = (project_config or {}).get("model-library")
    source = block.get("source") if isinstance(block, Mapping) else None
    return "global" if source == "global" else "local"


def layer_paths(
    kind: str,
    agent_meta_root: Path,
    project_root: Path,
    project_config: Mapping[str, Any] | None,
) -> list[Path]:
    """Return the files read for *kind*, lowest precedence first."""
    framework = Path(agent_meta_root) / "config" / _FILES[kind]
    if is_master(agent_meta_root, project_root):
        return [framework]
    local = Path(project_root) / ".meta-config" / _FILES[kind]
    return [framework, local] if library_source(project_config) == "global" else [local]


def writable_path(kind: str, agent_meta_root: Path, project_root: Path) -> Path:
    """Return the only file that may be written for *kind*.

    Raises:
        SyncError: a consumer target resolves into the framework checkout
            (nested project, symlinked ``.meta-config``).
    """
    if is_master(agent_meta_root, project_root):
        return Path(agent_meta_root) / "config" / _FILES[kind]
    target = Path(project_root) / ".meta-config" / _FILES[kind]
    if target.resolve().is_relative_to(Path(agent_meta_root).resolve()):
        raise SyncError(
            f"model library target {target} lies inside the framework checkout "
            f"{agent_meta_root}; nothing was written"
        )
    return target


def resolve_library_target(
    agent_meta_root: Path, project_root: Path
) -> tuple[Path, bool]:
    """Return ``(registry target, is_master)`` for ``--update-models``."""
    return (
        writable_path(REGISTRY, agent_meta_root, project_root),
        is_master(agent_meta_root, project_root),
    )


# ---------------------------------------------------------------------------
# Readers (never raise)
# ---------------------------------------------------------------------------


def read_registry(path: Path) -> list[dict] | None:
    """Return the ``models`` list of a registry file, ``None`` if unusable."""
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("model registry %s unreadable: %s", path, exc)
        return None
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        logger.warning("model registry %s: expected an object with a 'models' list", path)
        return None
    return [m for m in models if isinstance(m, dict) and m.get("id")]


def _read_pricing(path: Path) -> dict:
    """Return a pricing document; missing or broken files yield ``{}``."""
    if not path.exists():
        return {}
    try:
        data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError) as exc:
        logger.warning("pricing overlay %s unreadable: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("pricing overlay %s: expected a mapping", path)
        return {}
    return data


def _prices(document: Mapping[str, Any]) -> dict:
    prices = document.get("prices")
    return prices if isinstance(prices, dict) else {}


def own_entries(project_config: Mapping[str, Any] | None) -> list[dict]:
    """Return the valid hand-maintained ``model-library.entries``."""
    block = (project_config or {}).get("model-library")
    entries = block.get("entries") if isinstance(block, Mapping) else None
    return [
        dict(entry) for entry in (entries if isinstance(entries, list) else [])
        if isinstance(entry, Mapping) and entry.get("id") and entry.get("provider")
    ]


def load_effective_pricing(
    agent_meta_root: Path,
    project_root: Path,
    project_config: Mapping[str, Any] | None,
) -> dict[str, dict]:
    """Return ``{provider: {model id: {input, output}}}`` over all layers.

    Own entries form the top layer, so their price beats every overlay.
    """
    own: dict[str, dict] = {}
    for entry in own_entries(project_config):
        price = {
            side: entry[key]
            for side, key in (("input", "input_cost_api"), ("output", "output_cost_api"))
            if entry.get(key) is not None
        }
        if price:
            own.setdefault(str(entry["provider"]), {})[str(entry["id"])] = price
    layers = [
        _prices(_read_pricing(path))
        for path in layer_paths(PRICING, agent_meta_root, project_root, project_config)
    ]
    merged: dict[str, dict] = {}
    for layer in [*layers, own]:
        for provider, models in layer.items():
            if not isinstance(models, dict):
                continue
            target = merged.setdefault(provider, {})
            for key, value in models.items():
                # pop + reinsert: overlay keys exist bare and namespaced for one
                # model, and consumers let the later key win.
                previous = target.pop(key, None)
                if isinstance(previous, dict) and isinstance(value, dict):
                    value = {**previous, **value}
                target[key] = value
    return merged


def load_effective_curation(
    agent_meta_root: Path,
    project_root: Path,
    project_config: Mapping[str, Any] | None,
) -> dict[str, list[str]]:
    """Return the union of ``blacklist``/``disabled`` over all layers."""
    merged: dict[str, list[str]] = {"blacklist": [], "disabled": []}
    for path in layer_paths(CURATION, agent_meta_root, project_root, project_config):
        for key, ids in load_curation_file(path).items():
            merged[key] = list(dict.fromkeys([*merged[key], *ids]))
    return merged


def load_effective_registry(
    agent_meta_root: Path,
    project_root: Path,
    project_config: Mapping[str, Any] | None,
) -> list[dict]:
    """Return the models that apply to the project (raw prices, no overlay)."""
    models: dict[str, dict] = {}
    for path in layer_paths(REGISTRY, agent_meta_root, project_root, project_config):
        for model in read_registry(path) or []:
            model_id = str(model["id"])
            models[model_id] = {**models.get(model_id, {}), **model}
    if not is_master(agent_meta_root, project_root):
        # A consumer layer may predate the blacklist (seed, framework layer);
        # the master registry is already filtered during discovery.
        for blocked in load_effective_curation(
            agent_meta_root, project_root, project_config
        )["blacklist"]:
            models.pop(blocked, None)
    for entry in own_entries(project_config):
        model_id = str(entry["id"])
        base = models.get(model_id, {"name": model_id, "tier": "Standard"})
        models[model_id] = {**base, **entry}
    return list(models.values())


# ---------------------------------------------------------------------------
# Writers (consumer only)
# ---------------------------------------------------------------------------


def _write_yaml(path: Path, document: Mapping[str, Any]) -> None:
    write_atomic(
        path, yaml.safe_dump(dict(document), sort_keys=False, allow_unicode=True))


def _base_path(agent_meta_root: Path, project_root: Path) -> Path:
    return writable_path(REGISTRY, agent_meta_root, project_root).with_name(
        Path(_BASE_FILE).name)


def _read_base(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # unknown base: every local value counts as the user's own
    return data if isinstance(data, dict) else {}


def _upstream_documents(agent_meta_root: Path) -> dict[str, dict]:
    config_dir = Path(agent_meta_root) / "config"
    return {
        PRICING: _read_pricing(config_dir / _FILES[PRICING]),
        CURATION: dict(load_curation_file(config_dir / _FILES[CURATION])),
    }


def seed_local_library(agent_meta_root: Path, project_root: Path) -> list[Path]:
    """Copy missing library files from the framework once; return what was written.

    Existing local files are never touched. No-op in the master.
    """
    if is_master(agent_meta_root, project_root):
        return []
    written: list[Path] = []
    base_path = _base_path(agent_meta_root, project_root)
    base = _read_base(base_path)
    upstream = _upstream_documents(agent_meta_root)
    for kind, name in _FILES.items():
        source = Path(agent_meta_root) / "config" / name
        target = writable_path(kind, agent_meta_root, project_root)
        if target.exists() or not source.is_file():
            continue
        if kind == REGISTRY and read_registry(source) is None:
            continue
        write_atomic(target, source.read_text(encoding="utf-8"))
        written.append(target)
        if kind != REGISTRY:
            base[kind] = upstream[kind]
    if any(path.name != Path(_FILES[REGISTRY]).name for path in written):
        write_atomic(base_path, json.dumps(base, indent=2) + "\n")
        written.append(base_path)
    return written


def _merge_untouched(base: dict, local: dict, upstream: dict) -> dict:
    """Take upstream wherever *local* still equals *base*; keep user changes."""
    absent = object()
    merged = dict(local)
    for key in [*base, *(k for k in upstream if k not in base)]:
        if local.get(key, absent) != base.get(key, absent):
            continue
        if key in upstream:
            merged[key] = upstream[key]
        else:
            merged.pop(key, None)
    return merged


def _flat_prices(document: Mapping[str, Any]) -> dict[tuple[str, str], Any]:
    return {
        (provider, key): value
        for provider, models in _prices(document).items() if isinstance(models, dict)
        for key, value in models.items()
    }


def _flat_curation(document: Mapping[str, Any]) -> dict[tuple[str, str], bool]:
    return {
        (key, str(item)): True
        for key in ("blacklist", "disabled") for item in document.get(key) or []
    }


def adopt_upstream(agent_meta_root: Path, project_root: Path) -> list[Path]:
    """Import framework models, prices and curation into the local library once.

    Upstream models are added or replaced by id, local-only models stay. Prices
    and curation follow upstream except where the user changed them. The
    project config (``model-library.entries``, ``source``) is not touched.
    """
    upstream_models = read_registry(Path(agent_meta_root) / "config" / _FILES[REGISTRY])
    if not upstream_models:
        raise SyncError("framework model registry is missing or unreadable; nothing imported")
    targets = {k: writable_path(k, agent_meta_root, project_root) for k in _FILES}
    base_path = _base_path(agent_meta_root, project_root)
    base = _read_base(base_path)
    upstream = _upstream_documents(agent_meta_root)

    # A broken local file must abort here: treating it as empty would overwrite
    # the user's data. load_yaml_file(on_error="raise") names the path.
    local_pricing = load_yaml_file(targets[PRICING], on_error="raise", default={}) or {}
    load_yaml_file(targets[CURATION], on_error="raise", default={})
    local_curation = load_curation_file(targets[CURATION])
    if targets[REGISTRY].exists() and read_registry(targets[REGISTRY]) is None:
        raise SyncError(f"local model registry {targets[REGISTRY]} is unreadable; nothing imported")

    models = {str(m["id"]): m for m in read_registry(targets[REGISTRY]) or []}
    models.update({str(m["id"]): m for m in upstream_models})

    prices: dict[str, dict] = {}
    for (provider, key), value in _merge_untouched(
        _flat_prices(base.get(PRICING) or {}),
        _flat_prices(local_pricing),
        _flat_prices(upstream[PRICING]),
    ).items():
        prices.setdefault(provider, {})[key] = value
    curation: dict[str, list[str]] = {"blacklist": [], "disabled": []}
    for key, item in _merge_untouched(
        _flat_curation(base.get(CURATION) or {}),
        _flat_curation(local_curation),
        _flat_curation(upstream[CURATION]),
    ):
        curation[key].append(item)

    write_atomic(
        targets[REGISTRY], json.dumps({"models": list(models.values())}, indent=2))
    _write_yaml(targets[PRICING], {**local_pricing, "prices": prices})
    _write_yaml(targets[CURATION], curation)
    write_atomic(base_path, json.dumps(upstream, indent=2) + "\n")
    return [*targets.values(), base_path]


# ---------------------------------------------------------------------------
# Drift reports
# ---------------------------------------------------------------------------


def upstream_not_adopted(
    agent_meta_root: Path,
    project_root: Path,
    project_config: Mapping[str, Any] | None,
) -> list[str]:
    """Return framework model ids that the project's library does not contain."""
    known = {
        str(m["id"])
        for m in load_effective_registry(agent_meta_root, project_root, project_config)
    }
    known.update(
        load_effective_curation(agent_meta_root, project_root, project_config)["blacklist"])
    upstream = read_registry(Path(agent_meta_root) / "config" / _FILES[REGISTRY]) or []
    return [str(m["id"]) for m in upstream if str(m["id"]) not in known]


def dirty_framework_files(agent_meta_root: Path, project_root: Path) -> list[str]:
    """Return library files modified inside an embedded framework checkout.

    Leftover of framework versions that wrote there. A framework outside the
    project is somebody's working copy, not a leftover, and is not judged.
    """
    root = Path(agent_meta_root).resolve()
    if is_master(root, project_root) or not root.is_relative_to(Path(project_root).resolve()):
        return []
    try:
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--",
             *(f"config/{name}" for name in _FILES.values())],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line[3:] for line in status.stdout.splitlines()] if status.returncode == 0 else []


def _tier_values(node: Any, label: str) -> list[tuple[str, str]]:
    tiers = node if isinstance(node, Mapping) else {}
    return [(f"{label}.{tier}", str(model)) for tier, model in tiers.items() if model]


def _model_references(
    agent_meta_root: Path, project_config: Mapping[str, Any] | None
) -> list[tuple[str, Mapping[str, Any], str, str]]:
    """Return ``(provider, provider config, where, model)`` for every tier model.

    Without *project_config* all framework providers and presets count (master
    report); with it only the active providers, the active preset and the
    project's own overrides.
    """
    config_dir = Path(agent_meta_root) / "config"
    document = load_yaml_file(
        config_dir / "ai-providers.yaml", on_error="default", default={}) or {}
    presets = load_yaml_file(
        config_dir / "tier-presets.yaml", on_error="default", default={}) or {}
    providers = document.get("providers") or {}
    overrides: Mapping[str, Any] = {}
    if project_config is not None and providers:
        from .deactivation import get_active_providers

        active = get_active_providers(dict(project_config), providers)
        providers = {name: providers[name] for name in active if name in providers}
        presets = {**presets, **(project_config.get("tier-presets") or {})}
        name = str(project_config.get("tier-preset") or "Normal").replace(" (SE)", "")
        presets = {name: presets.get(name)}
        overrides = project_config.get("provider-tier-overrides") or {}

    references = []
    for provider, config in providers.items():
        if not isinstance(config, Mapping):
            continue
        found = _tier_values(config.get("model-tiers"), "model-tiers")
        for key in ("free-models", "preferred-models"):
            found += [
                (key, str(item.get("model") if isinstance(item, Mapping) else item))
                for item in config.get(key) or [] if item
            ]
        for name, preset in presets.items():
            blocks = (preset.get("providers") or {}) if isinstance(preset, Mapping) else {}
            found += _tier_values(
                (blocks.get(provider) or {}).get("tiers"), f"tier-presets.{name}")
        found += _tier_values(overrides.get(provider), "provider-tier-overrides")
        references += [(provider, config, where, model) for where, model in found]
    return references


def tier_models_missing(
    agent_meta_root: Path,
    registry: list[dict],
    project_config: Mapping[str, Any] | None = None,
) -> list[dict]:
    """Return tier/preset/routing models that *registry* does not contain.

    Providers whose ``catalog-namespaces`` do not occur in *registry* are
    skipped: discovery has no source for them, so absence proves nothing.
    """
    ids = {str(m.get("id")) for m in registry}
    namespaces = {str(m.get("provider")) for m in registry}
    missing: dict[tuple[str, str], dict] = {}
    for provider, config, where, model in _model_references(agent_meta_root, project_config):
        covered = [n for n in config.get("catalog-namespaces") or [] if n in namespaces]
        if not covered:
            continue
        model = str((config.get("model-aliases") or {}).get(model, model))
        # Runtime suffixes (`#variant`, `[1m]`) are not part of the catalog id.
        bare = re.split(r"[#\[]", model, maxsplit=1)[0]
        if bare in ids or any(f"{n}/{bare}" in ids for n in covered):
            continue
        row = missing.setdefault(
            (provider, model), {"provider": provider, "model": model, "used-by": []})
        row["used-by"].append(where)
    return list(missing.values())
