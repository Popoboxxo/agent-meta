"""Provider-agnostic model catalog with adapters, cache and budget (#1609).

The catalog layers one registry of adapters (``modelsdev``, ``runtime``,
``provider-api``, ``registry``, ``static``) on top of the provider registry
``config/ai-providers.yaml``. Per provider, ``catalog-sources`` declares the
sources in priority order; results are merged (dedupe by exact ``id``) and
cached per ``(provider, source)`` with a 1 h TTL and a 60 s negative cache.

No provider name is hardcoded: every adapter selection is driven by the
``catalog-sources`` / ``model-catalog.adapters`` configuration keys.

``providers_config`` is the full ``ai-providers.yaml`` document, i.e. it
carries both the ``providers:`` mapping and the sibling root block
``model-catalog`` (adapter definitions, timeouts). A bare provider mapping is
accepted as a compatibility fallback but then no configured adapter exists.

All error strings follow the unified ``"<code>: <message>"`` format
(``"<code>"`` alone when the code is the whole message).
"""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Collection, Mapping, Protocol, Sequence

from .io import load_json_file

LIVE_SOURCES = ("modelsdev", "runtime", "provider-api")
FALLBACK_SOURCES = ("registry", "static")
SOURCE_ORDER = LIVE_SOURCES + FALLBACK_SOURCES
CACHE_TTL_SECONDS: float = 3600.0
ERROR_TTL_SECONDS: float = 60.0
CATALOG_HTTP_TIMEOUT: float = 5.0
CATALOG_TOTAL_BUDGET_SECONDS: float = 8.0

_ADAPTERLESS_SOURCES = ("modelsdev", "registry", "static")
_CONFIGURED_LIVE_SOURCES = ("runtime", "provider-api")


# ---------------------------------------------------------------------------
# Errors and pure id resolution
# ---------------------------------------------------------------------------


class CatalogAdapterError(Exception):
    """Adapter failure carrying the unified ``"<code>: <message>"`` format."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = str(code) or "error"
        self.message = str(message) if message else ""
        super().__init__(self.error_text())

    def error_text(self) -> str:
        if self.message:
            return f"{self.code}: {self.message}"
        return self.code

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.error_text()


def is_unanimously_namespaced(
    ids: Collection[str], provider_slug: str
) -> bool:
    """True when every registry id of ``provider_slug`` is namespaced.

    An empty id set is not namespaced. Mirrors the semantics documented on
    ``ModelsService._is_unanimously_namespaced`` in ``admin-server.py``.
    """
    if not ids:
        return False
    prefix = f"{provider_slug}/"
    return all(str(i).startswith(prefix) for i in ids)


def resolve_registry_model_id(
    ids_by_provider: Mapping[str, Collection[str]],
    provider_slug: str,
    raw_id: str,
) -> str:
    """Resolve the registry-conform id for a bare catalog model id.

    Order (identical to ``ModelsService._resolve_registry_model_id``):

    1. the bare id exists in the registry for this provider -> bare;
    2. EVERY registry id of this provider is namespaced -> ``<slug>/<raw>``;
    3. otherwise -> bare (mixed conventions follow the canonical bare form).
    """
    ids = ids_by_provider.get(provider_slug, ())
    ids_set = set(ids)
    if raw_id in ids_set:
        return raw_id
    if is_unanimously_namespaced(ids_set, provider_slug):
        return f"{provider_slug}/{raw_id}"
    return raw_id


# ---------------------------------------------------------------------------
# Data model (IC-2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogEntry:
    id: str
    raw_id: str
    name: str
    provider: str  # namespace / registry slug, NOT the framework provider
    context_length: int | None = None
    input_cost: float | None = None  # USD / 1M tokens
    output_cost: float | None = None
    hidden: bool = False
    deprecated: bool = False
    minimum_plan: str | None = None
    aliases: tuple[str, ...] = ()


@dataclass
class SourceStatus:
    source: str
    ok: bool
    stale: bool
    count: int
    fetched_at: str
    error: str | None = None


@dataclass
class ProviderCatalog:
    provider: str  # framework provider, e.g. "Opencode"
    source: str  # exactly sources[0], a single enum value
    sources: list[str]  # normalized, priority order, deduplicated
    models: list[CatalogEntry]
    fetched_at: str
    stale: bool
    error: str | None
    static_only: bool
    live: bool
    registry_live: bool
    catalog_version: str
    source_status: list[SourceStatus]


@dataclass
class CatalogContext:
    root: Path
    providers_config: Mapping[str, Any]
    project_config: Mapping[str, Any] = field(default_factory=dict)
    timeout: float = CATALOG_HTTP_TIMEOUT
    total_budget: float = CATALOG_TOTAL_BUDGET_SECONDS
    force: bool = False
    now: float | None = None
    exclude_sources: frozenset[str] = frozenset()
    resolve_registry_id: Callable[[str, str], str] | None = None
    modelsdev_loader: Callable[[bool], Mapping[str, Any] | None] | None = None


class CatalogAdapter(Protocol):
    source: str

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]: ...


# ---------------------------------------------------------------------------
# Config access helpers (no provider-name branches)
# ---------------------------------------------------------------------------


def _providers_section(providers_config: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(providers_config, Mapping):
        return {}
    providers = providers_config.get("providers")
    if isinstance(providers, Mapping):
        return providers
    return providers_config


def _model_catalog_block(providers_config: Mapping[str, Any]) -> Mapping[str, Any]:
    if not isinstance(providers_config, Mapping):
        return {}
    block = providers_config.get("model-catalog")
    return block if isinstance(block, Mapping) else {}


def _adapters_config(providers_config: Mapping[str, Any]) -> Mapping[str, Any]:
    adapters = _model_catalog_block(providers_config).get("adapters")
    return adapters if isinstance(adapters, Mapping) else {}


def _provider_config(
    provider: str, providers_config: Mapping[str, Any]
) -> Mapping[str, Any]:
    providers = _providers_section(providers_config)
    cfg = providers.get(provider) if isinstance(providers, Mapping) else None
    return cfg if isinstance(cfg, Mapping) else {}


def configured_providers(providers_config: Mapping[str, Any]) -> list[str]:
    """Return the configured framework provider names in document order."""
    providers = _providers_section(providers_config)
    if not isinstance(providers, Mapping):
        return []
    return [str(name) for name in providers.keys()]


def _configured_entries(
    provider: str, providers_config: Mapping[str, Any]
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Normalize ``catalog-sources`` into ``[(base, adapter_id)]`` + issues.

    Duplicates keep their first occurrence. ``runtime:<id>`` /
    ``provider-api:<id>`` require a matching adapter definition in
    ``model-catalog.adapters`` (``type`` must match the token prefix),
    otherwise the token is dropped and an ``unknown adapter: <id>`` issue is
    recorded. A missing/empty list falls back to ``["static"]``.
    """
    pcfg = _provider_config(provider, providers_config)
    raw = pcfg.get("catalog-sources")
    tokens: list[str] = []
    if isinstance(raw, (list, tuple)):
        tokens = [
            str(token).strip()
            for token in raw
            if isinstance(token, str) and str(token).strip()
        ]
    if not tokens:
        return [("static", "static")], []

    adapters_cfg = _adapters_config(providers_config)
    entries: list[tuple[str, str]] = []
    issues: list[tuple[str, str]] = []
    seen: set[str] = set()
    for token in tokens:
        if token in _ADAPTERLESS_SOURCES:
            base, adapter_id = token, token
        elif token.startswith("runtime:") or token.startswith("provider-api:"):
            base, adapter_id = token.split(":", 1)
            base = base.strip()
            adapter_id = adapter_id.strip()
            adapter_cfg = adapters_cfg.get(adapter_id)
            if not isinstance(adapter_cfg, Mapping) or adapter_cfg.get("type") != base:
                issues.append((base, f"unknown adapter: {adapter_id}"))
                continue
        else:
            issues.append((token, f"unknown adapter: {token}"))
            continue
        if base in seen:
            continue
        seen.add(base)
        entries.append((base, adapter_id))
    return entries, issues


def sources_for(provider: str, providers_config: Mapping[str, Any]) -> list[str]:
    """Return the normalized ``catalog-sources`` base names for ``provider``."""
    entries, _issues = _configured_entries(provider, providers_config)
    return [base for base, _adapter_id in entries]


def adapter_coverage(providers_config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return one IC-1 coverage row per configured provider."""
    rows: list[dict[str, Any]] = []
    for provider in configured_providers(providers_config):
        pcfg = _provider_config(provider, providers_config)
        sources = sources_for(provider, providers_config)
        live = any(source in LIVE_SOURCES for source in sources)
        registry_live = any(
            source in _CONFIGURED_LIVE_SOURCES for source in sources
        )
        static_only = not live
        if registry_live:
            discovery = "adapter"
        elif live:
            discovery = "display-only"
        else:
            discovery = "static-only"
        slug = pcfg.get("modelsdev-slug")
        rows.append(
            {
                "provider": provider,
                "modelsdev_slug": str(slug) if isinstance(slug, str) and slug else None,
                "sources": sources,
                "live": live,
                "registry_live": registry_live,
                "static_only": static_only,
                "discovery": discovery,
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Adapter implementations
# ---------------------------------------------------------------------------


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _as_aliases(value: Any) -> tuple[str, ...]:
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value if item is not None and str(item))
    return ()


def _skip(entry: Mapping[str, Any]) -> bool:
    return bool(entry.get("hidden")) or bool(entry.get("deprecated"))


class ModelsDevAdapter:
    """models.dev catalog via the injected ``ctx.modelsdev_loader``."""

    source = "modelsdev"

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]:
        pcfg = _provider_config(provider, ctx.providers_config)
        slug = pcfg.get("modelsdev-slug")
        if not isinstance(slug, str) or not slug:
            raise CatalogAdapterError("no-modelsdev-slug", provider)
        loader = ctx.modelsdev_loader
        if loader is None:
            raise CatalogAdapterError("adapter not registered")
        payload = loader(force)
        if not isinstance(payload, Mapping):
            raise CatalogAdapterError("payload-unavailable")
        providers = payload.get("providers")
        if not isinstance(providers, Mapping):
            raise CatalogAdapterError("payload-unavailable")
        node = providers.get(slug)
        if not isinstance(node, Mapping):
            raise CatalogAdapterError("provider-not-found", slug)
        models_node = node.get("models")
        if isinstance(models_node, Mapping):
            items: list[Any] = list(models_node.values())
            fallback_keys: list[str | None] = [str(k) for k in models_node.keys()]
        elif isinstance(models_node, list):
            items = list(models_node)
            fallback_keys = [None] * len(items)
        else:
            raise CatalogAdapterError("payload-unavailable")

        out: list[CatalogEntry] = []
        for item, key in zip(items, fallback_keys):
            if not isinstance(item, Mapping) or _skip(item):
                continue
            raw = item.get("id") or key
            if not raw:
                continue
            raw_id = str(raw)
            model_id = (
                ctx.resolve_registry_id(slug, raw_id)
                if ctx.resolve_registry_id is not None
                else raw_id
            )
            limit = item.get("limit")
            context_length = _as_int(item.get("context_length"))
            if context_length is None and isinstance(limit, Mapping):
                context_length = _as_int(limit.get("context"))
            cost = item.get("cost")
            input_cost = _as_float(item.get("input_cost"))
            output_cost = _as_float(item.get("output_cost"))
            if isinstance(cost, Mapping):
                if input_cost is None:
                    input_cost = _as_float(cost.get("input"))
                if output_cost is None:
                    output_cost = _as_float(cost.get("output"))
            minimum_plan = item.get("minimumPlan") or item.get("minimum_plan")
            out.append(
                CatalogEntry(
                    id=model_id,
                    raw_id=raw_id,
                    name=str(item.get("name") or raw_id),
                    provider=slug,
                    context_length=context_length,
                    input_cost=input_cost,
                    output_cost=output_cost,
                    hidden=bool(item.get("hidden")),
                    deprecated=bool(item.get("deprecated")),
                    minimum_plan=str(minimum_plan) if minimum_plan else None,
                    aliases=_as_aliases(item.get("aliases")),
                )
            )
        return out


def _runtime_probe(
    project_root: Path,
    provider_config: Mapping[str, Any],
    timeout: float,
    command: str | None = None,
) -> Any:
    """Module hook for the runtime probe (lazy import, monkeypatch-friendly)."""
    from .opencode_model_catalog import probe_runtime

    return probe_runtime(
        project_root, provider_config, timeout=timeout, command=command
    )


class RuntimeAdapter:
    """Runtime catalog via ``opencode models`` (IC-5 probe)."""

    source = "runtime"

    def __init__(self, adapter_config: Mapping[str, Any], adapter_id: str) -> None:
        self.config = adapter_config
        self.adapter_id = adapter_id

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]:
        pcfg = _provider_config(provider, ctx.providers_config)
        command = self.config.get("command")
        command_arg = (
            command.strip()
            if isinstance(command, str) and command.strip()
            else None
        )
        try:
            result = _runtime_probe(
                Path(ctx.root), pcfg, ctx.timeout, command=command_arg
            )
        except CatalogAdapterError:
            raise
        except Exception as exc:  # noqa: BLE001 - never leak probe exceptions
            raise CatalogAdapterError("runtime-probe-failed", str(exc)) from exc
        models = list(getattr(result, "models", None) or [])
        if not models:
            error = getattr(result, "error", None)
            raise CatalogAdapterError(str(error) if error else "empty catalog")
        fallback_ns = str(self.config.get("namespace") or "")
        out: list[CatalogEntry] = []
        for item in models:
            if not isinstance(item, (tuple, list)) or len(item) < 2:
                continue
            namespace = str(item[0] or fallback_ns)
            raw_id = str(item[1] or "")
            if not raw_id:
                continue
            model_id = f"{namespace}/{raw_id}" if namespace else raw_id
            out.append(
                CatalogEntry(
                    id=model_id,
                    raw_id=raw_id,
                    name=raw_id,
                    provider=namespace,
                )
            )
        if not out:
            raise CatalogAdapterError("empty catalog")
        return out


def _http_get_json(url: str, timeout: float) -> Any:
    """Fetch a JSON document (stdlib only); raises ``CatalogAdapterError``."""
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "agent-meta/provider-catalog",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise CatalogAdapterError(f"http-{exc.code}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise CatalogAdapterError("timeout") from exc
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(
            reason
        ).lower():
            raise CatalogAdapterError("timeout") from exc
        raise CatalogAdapterError("network-error", str(reason)) from exc
    except OSError as exc:
        raise CatalogAdapterError("network-error", str(exc)) from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CatalogAdapterError("invalid-json", str(exc)) from exc


class ProviderApiAdapter:
    """Provider API adapter (``format: opencode-provider-v1``)."""

    source = "provider-api"

    def __init__(self, adapter_config: Mapping[str, Any], adapter_id: str) -> None:
        self.config = adapter_config
        self.adapter_id = adapter_id

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]:
        url = self.config.get("url")
        if not isinstance(url, str) or not url:
            raise CatalogAdapterError("missing-url")
        fmt = str(self.config.get("format") or "opencode-provider-v1")
        if fmt != "opencode-provider-v1":
            raise CatalogAdapterError("unsupported-format", fmt)
        namespace = str(self.config.get("namespace") or self.adapter_id or "")
        payload = _http_get_json(url, ctx.timeout)
        if isinstance(payload, Mapping):
            items = payload.get("models")
            if items is None:
                items = payload.get("data")
        elif isinstance(payload, list):
            items = payload
        else:
            items = None
        if not isinstance(items, list):
            raise CatalogAdapterError("invalid-payload")

        out: list[CatalogEntry] = []
        for item in items:
            if not isinstance(item, Mapping) or _skip(item):
                continue
            raw = item.get("id")
            if not raw:
                continue
            raw_id = str(raw)
            display = item.get("display")
            name = None
            if isinstance(display, Mapping):
                name = display.get("label")
            if not name:
                name = item.get("name") or raw_id
            pricing = item.get("pricing")
            input_cost = _as_float(item.get("input_cost"))
            output_cost = _as_float(item.get("output_cost"))
            if isinstance(pricing, Mapping):
                if input_cost is None:
                    input_cost = _as_float(pricing.get("input"))
                if output_cost is None:
                    output_cost = _as_float(pricing.get("output"))
            minimum_plan = item.get("minimumPlan") or item.get("minimum_plan")
            model_id = f"{namespace}/{raw_id}" if namespace else raw_id
            out.append(
                CatalogEntry(
                    id=model_id,
                    raw_id=raw_id,
                    name=str(name),
                    provider=namespace,
                    context_length=_as_int(item.get("context_length")),
                    input_cost=input_cost,
                    output_cost=output_cost,
                    hidden=bool(item.get("hidden")),
                    deprecated=bool(item.get("deprecated")),
                    minimum_plan=str(minimum_plan) if minimum_plan else None,
                    aliases=_as_aliases(item.get("aliases")),
                )
            )
        return out


class RegistryAdapter:
    """Non-live fallback over ``config/generated/model-registry.json``."""

    source = "registry"

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]:
        pcfg = _provider_config(provider, ctx.providers_config)
        raw_namespaces = pcfg.get("catalog-namespaces")
        namespaces: list[str] = []
        if isinstance(raw_namespaces, (list, tuple)):
            namespaces = [
                str(ns) for ns in raw_namespaces if isinstance(ns, str) and ns
            ]
        if not namespaces:
            slug = pcfg.get("modelsdev-slug")
            if isinstance(slug, str) and slug:
                namespaces = [slug]
            else:
                raise CatalogAdapterError("no registry namespace configured")
        path = (
            Path(ctx.root) / "config" / "generated" / "model-registry.json"
        )
        data = load_json_file(path, on_error="default", default={})
        if not isinstance(data, Mapping) or not isinstance(data.get("models"), list):
            raise CatalogAdapterError("registry unavailable")
        namespace_set = set(namespaces)
        out: list[CatalogEntry] = []
        for item in data["models"]:
            if not isinstance(item, Mapping) or _skip(item):
                continue
            entry_provider = item.get("provider")
            model_id = item.get("id")
            if not entry_provider or not model_id:
                continue
            entry_provider = str(entry_provider)
            if entry_provider not in namespace_set:
                continue
            model_id = str(model_id)
            prefix = f"{entry_provider}/"
            raw_id = model_id[len(prefix):] if model_id.startswith(prefix) else model_id
            input_cost = _as_float(item.get("input_cost_api"))
            if input_cost is None:
                input_cost = _as_float(item.get("input_cost"))
            output_cost = _as_float(item.get("output_cost_api"))
            if output_cost is None:
                output_cost = _as_float(item.get("output_cost"))
            minimum_plan = item.get("minimumPlan") or item.get("minimum_plan")
            out.append(
                CatalogEntry(
                    id=model_id,
                    raw_id=raw_id,
                    name=str(item.get("name") or model_id),
                    provider=entry_provider,
                    context_length=_as_int(item.get("context_length")),
                    input_cost=input_cost,
                    output_cost=output_cost,
                    hidden=bool(item.get("hidden")),
                    deprecated=bool(item.get("deprecated")),
                    minimum_plan=str(minimum_plan) if minimum_plan else None,
                    aliases=_as_aliases(item.get("aliases")),
                )
            )
        return out


class StaticAdapter:
    """Static lists: ``model-catalog``, ``model-tiers``, ``free-models``,
    ``preferred-models`` (ids stay verbatim)."""

    source = "static"

    def fetch(
        self, provider: str, ctx: CatalogContext, *, force: bool = False
    ) -> list[CatalogEntry]:
        pcfg = _provider_config(provider, ctx.providers_config)
        ids: list[str] = []

        def add(value: Any) -> None:
            if isinstance(value, str) and value and value not in ids:
                ids.append(value)

        # AC1 pins KimiCode to exactly its six `model-catalog` ids, so an
        # explicit non-empty catalog list is authoritative; the derived lists
        # (model-tiers/free-models/preferred-models) only fill the gap for
        # providers without a curated catalog (Mammouth, Codex, ZCode, ...).
        raw_catalog = pcfg.get("model-catalog")
        if isinstance(raw_catalog, (list, tuple)):
            for item in raw_catalog:
                add(item)
        if not ids:
            raw_tiers = pcfg.get("model-tiers")
            if isinstance(raw_tiers, Mapping):
                for item in raw_tiers.values():
                    add(item)
            for key in ("free-models", "preferred-models"):
                items = pcfg.get(key)
                if not isinstance(items, (list, tuple)):
                    continue
                for item in items:
                    if isinstance(item, Mapping):
                        add(item.get("model") or item.get("id"))
                    else:
                        add(item)
        if not ids:
            raise CatalogAdapterError("empty catalog")
        return [
            CatalogEntry(id=model_id, raw_id=model_id, name=model_id, provider=provider)
            for model_id in ids
        ]


# ---------------------------------------------------------------------------
# Adapter registry
# ---------------------------------------------------------------------------

_REGISTRY: dict[tuple[str, str], Callable[[Mapping[str, Any], str], CatalogAdapter]] = {}


def register_adapter(
    source: str,
    adapter_id: str,
    factory: Callable[[Mapping[str, Any], str], CatalogAdapter],
) -> None:
    """Register an adapter factory under ``(source, adapter_id)``."""
    _REGISTRY[(str(source), str(adapter_id))] = factory


def _builtin_factory(source: str) -> Callable[[Mapping[str, Any], str], CatalogAdapter] | None:
    if source == "modelsdev":
        return lambda _cfg, _aid: ModelsDevAdapter()
    if source == "registry":
        return lambda _cfg, _aid: RegistryAdapter()
    if source == "static":
        return lambda _cfg, _aid: StaticAdapter()
    if source == "runtime":
        return lambda cfg, aid: RuntimeAdapter(cfg, aid)
    if source == "provider-api":
        return lambda cfg, aid: ProviderApiAdapter(cfg, aid)
    return None


for _source in _ADAPTERLESS_SOURCES:
    register_adapter(_source, _source, _builtin_factory(_source))  # type: ignore[arg-type]
register_adapter("runtime", "opencode-runtime", _builtin_factory("runtime"))  # type: ignore[arg-type]
register_adapter("provider-api", "commandcode", _builtin_factory("provider-api"))  # type: ignore[arg-type]


def _make_adapter(
    source: str,
    adapter_id: str,
    adapter_config: Mapping[str, Any] | None,
    ctx: CatalogContext,
) -> CatalogAdapter | None:
    if source == "modelsdev" and ctx.modelsdev_loader is None:
        return None
    factory = _REGISTRY.get((source, adapter_id))
    config = adapter_config if isinstance(adapter_config, Mapping) else {}
    if factory is not None:
        return factory(config, adapter_id)
    # Config-declared runtime/provider-api adapter ids instantiate the
    # built-in implementation for their declared `type`.
    if source in _CONFIGURED_LIVE_SOURCES:
        builtin = _builtin_factory(source)
        if builtin is not None:
            return builtin(config, adapter_id)
    return None


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


@dataclass
class _CacheEntry:
    models: list[CatalogEntry]
    ok: bool
    fetched_at: str
    ts: float
    error: str | None


_CACHE: dict[tuple[str, str], _CacheEntry] = {}
_CACHE_LOCK = threading.RLock()


def _cache_get(key: tuple[str, str]) -> _CacheEntry | None:
    with _CACHE_LOCK:
        return _CACHE.get(key)


def _cache_put(key: tuple[str, str], entry: _CacheEntry) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = entry


def clear_cache(provider: str | None = None, source: str | None = None) -> None:
    """Drop cached entries filtered by provider and/or source."""
    with _CACHE_LOCK:
        for key in list(_CACHE.keys()):
            cached_provider, cached_source = key
            if provider is not None and cached_provider != provider:
                continue
            if source is not None and cached_source != source:
                continue
            del _CACHE[key]


def _now(ctx: CatalogContext) -> float:
    return float(ctx.now) if ctx.now is not None else time.time()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Fetch / merge
# ---------------------------------------------------------------------------


def _fetch_source(
    provider: str,
    source: str,
    adapter: CatalogAdapter,
    ctx: CatalogContext,
    deadline: float,
) -> tuple[SourceStatus, list[CatalogEntry]]:
    force = bool(ctx.force)
    now = _now(ctx)
    now_iso = _iso(now)
    key = (provider, source)
    cached = _cache_get(key)

    if not force and cached is not None:
        age = now - cached.ts
        if cached.ok and age < CACHE_TTL_SECONDS:
            return (
                SourceStatus(
                    source=source,
                    ok=True,
                    stale=False,
                    count=len(cached.models),
                    fetched_at=cached.fetched_at,
                    error=None,
                ),
                cached.models,
            )
        if not cached.ok and age < ERROR_TTL_SECONDS:
            return (
                SourceStatus(
                    source=source,
                    ok=False,
                    stale=False,
                    count=0,
                    fetched_at=cached.fetched_at,
                    error=cached.error,
                ),
                [],
            )

    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return (
            SourceStatus(
                source=source,
                ok=False,
                stale=False,
                count=0,
                fetched_at=now_iso,
                error="budget exhausted",
            ),
            [],
        )

    fetch_ctx = replace(ctx, timeout=max(0.0, min(ctx.timeout, remaining)))
    try:
        models = adapter.fetch(provider, fetch_ctx, force=force)
    except CatalogAdapterError as exc:
        error_text = exc.error_text()
    except Exception as exc:  # noqa: BLE001 - never leak adapter exceptions
        error_text = f"unexpected-error: {exc}"
    else:
        models = list(models or [])
        _cache_put(
            key,
            _CacheEntry(
                models=models, ok=True, fetched_at=now_iso, ts=now, error=None
            ),
        )
        return (
            SourceStatus(
                source=source,
                ok=True,
                stale=False,
                count=len(models),
                fetched_at=now_iso,
                error=None,
            ),
            models,
        )

    if not force and cached is not None and cached.ok:
        return (
            SourceStatus(
                source=source,
                ok=True,
                stale=True,
                count=len(cached.models),
                fetched_at=cached.fetched_at,
                error=error_text,
            ),
            cached.models,
        )
    if not force:
        _cache_put(
            key,
            _CacheEntry(
                models=[], ok=False, fetched_at=now_iso, ts=now, error=error_text
            ),
        )
    return (
        SourceStatus(
            source=source,
            ok=False,
            stale=False,
            count=0,
            fetched_at=now_iso,
            error=error_text,
        ),
        [],
    )


def _merge(
    models_by_source: Sequence[tuple[str, list[CatalogEntry]]]
) -> list[CatalogEntry]:
    merged: list[CatalogEntry] = []
    index_by_id: dict[str, int] = {}
    for source, models in models_by_source:
        for entry in models:
            if entry.hidden or entry.deprecated:
                continue
            index = index_by_id.get(entry.id)
            if index is None:
                index_by_id[entry.id] = len(merged)
                merged.append(entry)
                continue
            if source == "modelsdev":
                first = merged[index]
                merged[index] = replace(
                    first,
                    input_cost=(
                        entry.input_cost
                        if entry.input_cost is not None
                        else first.input_cost
                    ),
                    output_cost=(
                        entry.output_cost
                        if entry.output_cost is not None
                        else first.output_cost
                    ),
                )
    return merged


def _catalog_version(models: Sequence[CatalogEntry]) -> str:
    joined = "\n".join(sorted(entry.id for entry in models))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:12]


def _build_catalog(
    provider: str, ctx: CatalogContext, deadline: float
) -> ProviderCatalog:
    entries, issues = _configured_entries(provider, ctx.providers_config)
    adapters_cfg = _adapters_config(ctx.providers_config)
    now_iso = _iso(_now(ctx))

    sources: list[str] = []
    statuses: list[SourceStatus] = []
    models_by_source: list[tuple[str, list[CatalogEntry]]] = []

    for base, adapter_id in entries:
        if base in ctx.exclude_sources:
            continue
        adapter_cfg = adapters_cfg.get(adapter_id)
        adapter = _make_adapter(base, adapter_id, adapter_cfg, ctx)
        if adapter is None:
            statuses.append(
                SourceStatus(
                    source=base,
                    ok=False,
                    stale=False,
                    count=0,
                    fetched_at=now_iso,
                    error="adapter not registered",
                )
            )
            continue
        sources.append(base)
        status, models = _fetch_source(provider, base, adapter, ctx, deadline)
        statuses.append(status)
        models_by_source.append((base, models))

    for base, error in issues:
        if base in ctx.exclude_sources:
            continue
        statuses.append(
            SourceStatus(
                source=base,
                ok=False,
                stale=False,
                count=0,
                fetched_at=now_iso,
                error=error,
            )
        )

    models = _merge(models_by_source)
    successful = [status for status in statuses if status.ok]
    fetched_at = (
        min(status.fetched_at for status in successful) if successful else now_iso
    )
    stale = any(status.stale for status in statuses)
    error_text = "; ".join(
        f"{status.source}: {status.error}"
        for status in statuses
        if status.error
    )
    static_only = not any(source in LIVE_SOURCES for source in sources)
    registry_live = any(
        source in _CONFIGURED_LIVE_SOURCES for source in sources
    )
    return ProviderCatalog(
        provider=provider,
        source=sources[0] if sources else "",
        sources=sources,
        models=models,
        fetched_at=fetched_at,
        stale=stale,
        error=error_text or None,
        static_only=static_only,
        live=not static_only,
        registry_live=registry_live,
        catalog_version=_catalog_version(models),
        source_status=statuses,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_catalog(provider: str, ctx: CatalogContext) -> ProviderCatalog:
    """Build the merged catalog for one configured provider."""
    if provider not in configured_providers(ctx.providers_config):
        raise ValueError(f"unknown provider: {provider}")
    deadline = time.monotonic() + ctx.total_budget
    return _build_catalog(provider, ctx, deadline)


def get_all_catalogs(
    ctx: CatalogContext, providers: Sequence[str] | None = None
) -> list[ProviderCatalog]:
    """Build catalogs for all (or the given) providers in parallel."""
    configured = configured_providers(ctx.providers_config)
    targets = list(configured) if providers is None else [str(p) for p in providers]
    for name in targets:
        if name not in configured:
            raise ValueError(f"unknown provider: {name}")
    if not targets:
        return []
    deadline = time.monotonic() + ctx.total_budget
    if len(targets) == 1:
        return [_build_catalog(targets[0], ctx, deadline)]
    workers = min(8, len(targets))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(_build_catalog, name, ctx, deadline) for name in targets
        ]
        return [future.result() for future in futures]


def refresh(
    provider: str | None, ctx: CatalogContext
) -> list[ProviderCatalog]:
    """Invalidate the cache, force-fetch and return fresh catalogs."""
    configured = configured_providers(ctx.providers_config)
    if provider is not None:
        if provider not in configured:
            raise ValueError(f"unknown provider: {provider}")
        clear_cache(provider=provider)
        targets = [provider]
    else:
        clear_cache()
        targets = list(configured)
    ctx.force = True
    return get_all_catalogs(ctx, targets)
