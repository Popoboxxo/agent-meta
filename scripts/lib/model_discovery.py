"""Model discovery for the agent-meta registry.

Fetches models from external endpoints (OpenRouter, OpenCode Go) and writes a
merged, deduplicated registry: ``config/generated/model-registry.json`` in the
master checkout, ``.meta-config/generated/model-registry.json`` in a consumer
project (see :mod:`scripts.lib.model_library`).

Design notes:
    * Provider attribution uses the **exact prefix** of the model id
      (``provider/<name>``). No bucket heuristics are applied — the prefix is
      the provider.
    * OpenRouter models are filtered to ``ALLOWED_OPENROUTER_PROVIDER_PREFIXES``
      (currently ``anthropic`` only). Only Claude Code, Opencode Go, GitHub
      Copilot, and Continue are wired up in ``config/ai-providers.yaml``; all
      other upstream providers would be noise in the picker UI.
    * OpenCode Zen was removed — superseded by the OpenCode Go catalog.
      ``fetch_opencode_zen_models`` and ``OPENCODE_ZEN_URL`` remain for
      backward compatibility (tests, ad-hoc scripts) but are no longer called
      from :func:`discover_models`.
    * Anthropic models are sourced from
      ``https://platform.claude.com/docs/en/about-claude/models/overview.md``
      (the Claude Code platform docs, Markdown variant).  docs.anthropic.com
      is intentionally NOT used — it lists API-only models that Claude Code
      does not accept.  The HTML overview page is a SPA and uncrawlable from
      Python; the site serves a ``.md`` sibling at the same path which is
      fetched and parsed (see ``_parse_anthropic_markdown``).  On network
      failure the curated ``ANTHROPIC_FALLBACK_MODELS`` list is used.
    * Host-local catalogs (``runtime`` adapter = the CLI on this machine) never
      feed the master registry, only a consumer's own library.
    * Hard exclusion (blacklist) is sourced from ``config/model-curation.yaml``
      (see :mod:`scripts.lib.curation`), not from ``pricing-overlay.yaml``.
    * Network failures are non-fatal: each fetcher returns ``[]`` on error so
      sync runs degrade gracefully in offline environments.
    * Catalog layer (#1609, IC-4): providers covered by a discovery adapter
      (``runtime``/``provider-api``) contribute their ``CatalogEntry.id``s
      **additively** to the legacy fetcher set — exact-id dedupe, first
      occurrence wins, registry ids stay verbatim. That catalog context runs
      with ``exclude_sources={"registry", "modelsdev"}`` (no self-reference,
      no second models.dev path) and feeds the opt-in hot-write afterwards.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .io import load_json_file, load_yaml_file, write_atomic
from .model_catalog import (
    filter_modelsdev_models,
    is_deprecated_model,
    iter_enabled_discovery_sources,
    resolve_model_catalog_config,
)
from .model_library import (
    MIN_MODELS,
    load_effective_curation,
    resolve_library_target,
)
from .provider_catalog import (
    CATALOG_HTTP_TIMEOUT,
    CATALOG_TOTAL_BUDGET_SECONDS,
    CatalogContext,
    ProviderCatalog,
    adapter_coverage,
    configured_providers,
    get_all_catalogs,
)

logger = logging.getLogger(__name__)


def _fetch_failed(fetcher: str, exc: Exception) -> list[dict[str, Any]]:
    """Log one fetcher failure and return the fail-soft empty result."""
    logger.error(f"{fetcher} failed: {exc}")
    return []


OPENROUTER_URL = "https://openrouter.ai/api/v1/models"
OPENCODE_ZEN_URL = "https://opencode.ai/zen/v1/models"
OPENCODE_GO_URL = "https://opencode.ai/zen/go/v1/models"
ANTHROPIC_DOCS_URL = (
    "https://platform.claude.com/docs/en/about-claude/models/overview.md"
)
HTTP_TIMEOUT = 20

#: Sources the discovery catalog context must NOT consult (#1609, IC-4):
#: ``registry`` would read discovery's own output, ``modelsdev`` would open a
#: second, non-runtime path next to the legacy fetchers.
_CATALOG_DISCOVERY_EXCLUDE_SOURCES = frozenset({"registry", "modelsdev"})

#: Catalog sources that describe THIS host (CLI login, local provider config)
#: instead of a public catalog. They never feed the shipped framework registry;
#: a consumer's own library may contain them.
_HOST_LOCAL_SOURCES = frozenset({"runtime"})

# Curated fallback for Anthropic model catalog.
# Source: https://platform.claude.com/docs/en/about-claude/models/overview.md
# Last verified: 2026-10-08
# Used when the live fetch fails (network error or non-markdown response).
# The format mirrors the registry dict produced by the other fetchers
# so ``discover_models`` can use the result transparently.
#
# ID conventions (per platform.claude.com/docs/en/about-claude/models/model-ids-and-versions):
#   * 4.6 generation and later: dateless pinned snapshot IDs (claude-{name}-{major}-{minor}).
#   * pre-4.6: dated IDs (claude-{name}-{major}-{minor}-{YYYYMMDD}), optionally aliased
#     to the dateless form on the Claude API.
# We use the canonical (dated for pre-4.6, dateless for 4.6+) IDs as primary
# and expose the pre-4.6 aliases as additional entries with ``name`` prefixed
# ``(alias)`` so they surface in the UI but are visually distinct.
ANTHROPIC_FALLBACK_MODELS: list[dict[str, Any]] = [
    # Current generation (2026-12-23; retired sonnet-4-5 and opus-4-1 dropped)
    {
        "id": "claude-fable-5-1",
        "name": "Claude Fable 5.1",
        "provider": "anthropic",
        "input_cost_api": 10.00,
        "output_cost_api": 50.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-5-6",
        "name": "Claude Opus 5.6",
        "provider": "anthropic",
        "input_cost_api": 4.00,
        "output_cost_api": 20.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-sonnet-5-6",
        "name": "Claude Sonnet 5.6",
        "provider": "anthropic",
        "input_cost_api": 2.00,
        "output_cost_api": 10.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-5-5",
        "name": "Claude Opus 5.5",
        "provider": "anthropic",
        "input_cost_api": 4.00,
        "output_cost_api": 20.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-sonnet-5-5",
        "name": "Claude Sonnet 5.5",
        "provider": "anthropic",
        "input_cost_api": 2.00,
        "output_cost_api": 10.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-haiku-5-5",
        "name": "Claude Haiku 5.5",
        "provider": "anthropic",
        "input_cost_api": 0.10,
        "output_cost_api": 0.50,
        "context_length": 1000000,
        "tier": "Standard",
    },
    # Legacy
    {
        "id": "claude-haiku-4-5-20251001",
        "name": "Claude Haiku 4.5",
        "provider": "anthropic",
        "input_cost_api": 1.00,
        "output_cost_api": 5.00,
        "context_length": 200000,
        "tier": "Standard",
    },
    {
        "id": "claude-haiku-4-5",
        "name": "(alias) Claude Haiku 4.5",
        "provider": "anthropic",
        "input_cost_api": 1.00,
        "output_cost_api": 5.00,
        "context_length": 200000,
        "tier": "Standard",
    },
    {
        "id": "claude-sonnet-4-6",
        "name": "Claude Sonnet 4.6",
        "provider": "anthropic",
        "input_cost_api": 3.00,
        "output_cost_api": 15.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-5",
        "name": "Claude Opus 5",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-4-8",
        "name": "Claude Opus 4.8",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-4-7",
        "name": "Claude Opus 4.7",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-4-6",
        "name": "Claude Opus 4.6",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-4-5-20251101",
        "name": "Claude Opus 4.5",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 200000,
        "tier": "Standard",
    },
    {
        "id": "claude-opus-4-5",
        "name": "(alias) Claude Opus 4.5",
        "provider": "anthropic",
        "input_cost_api": 5.00,
        "output_cost_api": 25.00,
        "context_length": 200000,
        "tier": "Standard",
    },
    {
        "id": "claude-fable-5",
        "name": "Claude Fable 5",
        "provider": "anthropic",
        "input_cost_api": 10.00,
        "output_cost_api": 50.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
    {
        "id": "claude-mythos-5",
        "name": "Claude Mythos 5",
        "provider": "anthropic",
        "input_cost_api": 10.00,
        "output_cost_api": 50.00,
        "context_length": 1000000,
        "tier": "Standard",
    },
]

# Only these OpenRouter provider prefixes are admitted to the registry. Adding
# a new provider here requires wiring it into ``config/ai-providers.yaml`` first.
ALLOWED_OPENROUTER_PROVIDER_PREFIXES: tuple = ("anthropic",)

# A browser-like User-Agent is required: opencode.ai returns HTTP 403 for the
# default urllib agent. OpenRouter works without it but is sent the same header
# for consistency and robustness.
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (agent-meta model-discovery)"}


def fetch_openrouter_models(
    blacklist: list[str] | None = None,
    *,
    timeout: float = HTTP_TIMEOUT,
) -> list[dict[str, Any]]:
    """Fetch models from the keyless OpenRouter API.

    The provider attribution is the exact prefix before the first ``/`` in the
    model id (e.g. ``qwen/qwen3-coder`` → provider ``qwen``). No bucket
    heuristics are applied; the prefix is authoritative.

    Args:
        blacklist: Optional list of model ids to exclude from the result.
        timeout: HTTP timeout in seconds (``CatalogContext.timeout``, IC-2).

    Returns:
        List of model dicts. Empty list on any network or parse error.
    """
    if blacklist is None:
        blacklist = []
    blacklist_set = set(blacklist)
    models: list[dict[str, Any]] = []
    try:
        req = urllib.request.Request(OPENROUTER_URL, headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))

        for m in data.get("data", []):
            model_id = m.get("id", "")
            if not model_id or "/" not in model_id:
                continue
            if model_id in blacklist_set:
                continue

            provider = model_id.split("/", 1)[0]
            model_name = m.get("name") or model_id

            pricing = m.get("pricing", {}) or {}
            try:
                input_cost = float(pricing.get("prompt", 0)) * 1_000_000
            except (ValueError, TypeError):
                input_cost = 0.0
            try:
                output_cost = float(pricing.get("completion", 0)) * 1_000_000
            except (ValueError, TypeError):
                output_cost = 0.0

            context_length = m.get("context_length")

            models.append({
                "id": model_id,
                "name": model_name,
                "provider": provider,
                "input_cost_api": input_cost,
                "output_cost_api": output_cost,
                "context_length": context_length,
                "tier": "Standard",  # Fallback if needed by UI
            })
    except Exception as e:  # noqa: BLE001
        return _fetch_failed("fetch_openrouter_models", e)
    return models


def fetch_opencode_zen_models(
    blacklist: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Fetch models from the OpenCode Zen endpoint.

    The endpoint is keyless and returns a ``data[]`` array of model objects.
    Registry ids are namespaced as ``opencode/<raw_id>`` to keep them
    distinguishable from OpenRouter ids.

    Args:
        blacklist: Optional list of model ids (post-namespacing) to exclude.

    Returns:
        List of model dicts. Empty list on any network or parse error.
    """
    if blacklist is None:
        blacklist = []
    blacklist_set = set(blacklist)
    models: list[dict[str, Any]] = []
    try:
        req = urllib.request.Request(OPENCODE_ZEN_URL, headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))

        for m in data.get("data", []):
            raw_id = m.get("id", "")
            if not raw_id:
                continue
            namespaced_id = f"opencode/{raw_id}"
            if namespaced_id in blacklist_set or raw_id in blacklist_set:
                continue

            display_name = raw_id.replace("-", " ").title()
            # The live endpoint reports the window as ``limit.context``.
            context_length = m.get("context_length") or (m.get("limit") or {}).get("context")

            item: dict[str, Any] = {
                "id": namespaced_id,
                "name": display_name,
                "provider": "opencode-zen",
                "context_length": context_length,
                "tier": "Standard",
            }
            input_cost, output_cost = _opencode_text_prices(m)
            if input_cost is not None:
                item["input_cost_api"] = input_cost
            if output_cost is not None:
                item["output_cost_api"] = output_cost
            models.append(item)
    except Exception as e:  # noqa: BLE001
        return _fetch_failed("fetch_opencode_zen_models", e)
    return models


def _opencode_text_prices(model: dict[str, Any]) -> tuple[float | None, float | None]:
    """Base USD/MTok text prices from an OpenCode ``cost`` block (None = unknown).

    shortcut: context overrides and time-of-day multipliers are ignored (base
    price only), upgrade if the registry ever models tiered pricing.
    """
    text = (model.get("cost") or {}).get("text") or {}

    def _price(side: str) -> float | None:
        value = (text.get(side) or {}).get("price")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)

    return _price("input"), _price("output")


def fetch_opencode_go_models(
    blacklist: list[str] | None = None,
    *,
    timeout: float = HTTP_TIMEOUT,
) -> list[dict[str, Any]]:
    """Fetch models from the OpenCode Go endpoint.

    The endpoint is keyless and returns a ``data[]`` array of model objects.
    Registry ids are namespaced as ``opencode-go/<raw_id>`` to keep them
    distinguishable from OpenRouter and OpenCode Zen ids.

    Args:
        blacklist: Optional list of model ids (post-namespacing) to exclude.
        timeout: HTTP timeout in seconds (``CatalogContext.timeout``, IC-2).

    Returns:
        List of model dicts. Empty list on any network or parse error.
    """
    if blacklist is None:
        blacklist = []
    blacklist_set = set(blacklist)
    models: list[dict[str, Any]] = []
    try:
        req = urllib.request.Request(OPENCODE_GO_URL, headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))

        for m in data.get("data", []):
            raw_id = m.get("id", "")
            if not raw_id:
                continue
            namespaced_id = f"opencode-go/{raw_id}"
            if namespaced_id in blacklist_set or raw_id in blacklist_set:
                continue

            display_name = raw_id.replace("-", " ").title()
            # The live endpoint reports the window as ``limit.context``.
            context_length = m.get("context_length") or (m.get("limit") or {}).get("context")

            item: dict[str, Any] = {
                "id": namespaced_id,
                "name": display_name,
                "provider": "opencode-go",
                "context_length": context_length,
                "tier": "Standard",
            }
            # Go is a subscription whose usage is metered at list price, so the
            # endpoint's base text price is kept; an absent price stays unknown
            # (no key) instead of being faked as free.
            input_cost, output_cost = _opencode_text_prices(m)
            if input_cost is not None:
                item["input_cost_api"] = input_cost
            if output_cost is not None:
                item["output_cost_api"] = output_cost
            models.append(item)
    except Exception as e:  # noqa: BLE001
        return _fetch_failed("fetch_opencode_go_models", e)
    return models


def _parse_anthropic_markdown(md_text: str) -> list[dict[str, Any]]:
    """Parse the platform.claude.com ``overview.md`` table set.

    The page contains up to three GFM-style tables that list Claude models:
      1. **Fable 5 / Mythos 5** — 2 columns, pricing formatted as
         ``$X / $Y per MTok (input / output)``.
      2. **Latest models comparison** — 3 columns, pricing formatted as
         ``\\$X / input MTok<br/>\\$Y / output MTok``.
      3. **Legacy models** — 5 columns, same pricing format as #2.

    Each model column provides (a) a ``Claude API ID`` row, (b) an optional
    ``Claude API alias`` row, (c) a ``Pricing`` row, and (d) a
    ``Context window`` row.  The display name is taken from the column
    header (e.g. ``Claude Opus 4.8``).  Aliases are emitted as additional
    entries prefixed ``(alias)`` in the display name.

    Args:
        md_text: Raw markdown body of ``overview.md``.

    Returns:
        List of model dicts in the registry shape. Empty if the input
        contains no parseable model tables (e.g. SPA shell HTML).
    """
    models: list[dict[str, Any]] = []
    if not md_text or "claude-" not in md_text:
        return models

    # Pre-pass: extract retirement dates for deprecated models from
    # <Warning> blocks. The model id's trailing YYYYMMDD is the *release*
    # date, not the retirement date, so the warning text is authoritative.
    retirement_dates: dict[str, str] = {}
    for warn_match in re.finditer(
        r"<Warning[^>]*>(.*?)</Warning>", md_text, re.DOTALL
    ):
        block = warn_match.group(1)
        id_match = re.search(r"`(claude-[\w-]+)`", block)
        date_match = re.search(
            r"retired\s+on\s+(\w+\s+\d{1,2},\s*\d{4})", block
        )
        if not (id_match and date_match):
            continue
        try:
            dt = datetime.strptime(date_match.group(1), "%B %d, %Y")  # noqa: DTZ007
            retirement_dates[id_match.group(1)] = dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Group consecutive "|..." lines into tables. Each table is a list of
    # raw pipe-delimited lines (header, separator, body rows).
    tables: list[list[str]] = []
    current: list[str] = []
    for line in md_text.splitlines():
        if line.lstrip().startswith("|"):
            current.append(line)
        else:
            if current:
                tables.append(current)
                current = []
    if current:
        tables.append(current)

    for table in tables:
        if len(table) < 3:
            continue
        header_cells = [c.strip() for c in table[0].split("|")[1:-1]]
        if len(header_cells) < 2 or header_cells[0].lower() != "feature":
            continue
        rows_by_label: dict[str, list[str]] = {}
        for row in table[2:]:
            cells = [c.strip() for c in row.split("|")[1:-1]]
            if not cells:
                continue
            # Strip HTML tags (Tooltip, sup, etc.) and markdown link wrappers
            label = re.sub(r"<[^>]+>", "", cells[0])
            label = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", label)
            label = label.replace("**", "")
            # Strip trailing footnote markers ("1", "1, 2", "3,4")
            label = re.sub(r"[\d,\s]+$", "", label)
            label = label.strip().rstrip(":").lower()
            rows_by_label.setdefault(label, cells)

        if "claude api id" not in rows_by_label:
            continue

        id_cells = rows_by_label["claude api id"]
        alias_cells = rows_by_label.get("claude api alias", [])
        pricing_cells = rows_by_label.get("pricing", [])
        context_cells = rows_by_label.get("context window", [])

        for i in range(1, len(header_cells)):
            if i >= len(id_cells):
                break
            raw_id = id_cells[i].strip().strip("`").strip()
            if not raw_id.startswith("claude-"):
                continue

            header = re.sub(r"<[^>]+>", "", header_cells[i]).strip()
            display_name = header
            is_deprecated = "(deprecated)" in display_name
            display_name = display_name.replace("(deprecated)", "").strip()

            input_cost = 0.0
            output_cost = 0.0
            if i < len(pricing_cells):
                pcell = pricing_cells[i]
                # Format A: \$X / input MTok<br/>\$Y / output MTok
                m_in = re.search(
                    r"\$([0-9]+(?:\.[0-9]+)?)\s*/\s*input\s*MTok", pcell
                )
                m_out = re.search(
                    r"\$([0-9]+(?:\.[0-9]+)?)\s*/\s*output\s*MTok", pcell
                )
                if m_in and m_out:
                    input_cost = float(m_in.group(1))
                    output_cost = float(m_out.group(1))
                else:
                    # Format B: $X / $Y per MTok (input / output)
                    prices = re.findall(r"\$([0-9]+(?:\.[0-9]+)?)", pcell)
                    if len(prices) >= 2:
                        input_cost = float(prices[0])
                        output_cost = float(prices[1])

            if input_cost <= 0 or output_cost <= 0:
                continue

            context_length: int | None = None
            if i < len(context_cells):
                ccell = context_cells[i]
                m = re.search(r"(\d+)([kKmM]?)\s*tokens", ccell)
                if m:
                    n = int(m.group(1))
                    unit = m.group(2).lower()
                    if unit == "k":
                        context_length = n * 1_000
                    elif unit == "m":
                        context_length = n * 1_000_000
                    else:
                        context_length = n

            if is_deprecated:
                retirement = retirement_dates.get(raw_id)
                if retirement:
                    display_name = f"{display_name} (deprecated, retires {retirement})"
                else:
                    display_name = f"{display_name} (deprecated)"

            models.append({
                "id": raw_id,
                "name": display_name,
                "provider": "anthropic",
                "input_cost_api": input_cost,
                "output_cost_api": output_cost,
                "context_length": context_length,
                "tier": "Standard",
            })

            if i < len(alias_cells):
                alias = alias_cells[i].strip().strip("`").strip()
                if alias and alias != raw_id and alias.startswith("claude-"):
                    models.append({
                        "id": alias,
                        "name": f"(alias) {display_name}",
                        "provider": "anthropic",
                        "input_cost_api": input_cost,
                        "output_cost_api": output_cost,
                        "context_length": context_length,
                        "tier": "Standard",
                    })

    return models


def fetch_anthropic_models(
    blacklist: list[str] | None = None,
    *,
    timeout: float = HTTP_TIMEOUT,
) -> list[dict[str, Any]]:
    """Fetch the canonical Anthropic model catalog from the Claude Code platform docs.

    The source is
    ``https://platform.claude.com/docs/en/about-claude/models/overview.md``
    (the Claude Code platform documentation, Markdown variant).  The HTML
    page ``overview`` is a JS-rendered SPA which ``urllib`` cannot parse;
    the site serves a ``.md`` sibling at the same path which contains the
    same content in plain Markdown — discovered 2026-06-24.

    We attempt a live fetch first and parse the markdown with
    :func:`_parse_anthropic_markdown`.  On any failure (network error,
    HTTP non-2xx, response body is HTML, or the parser returns 0 models)
    we fall back to the curated ``ANTHROPIC_FALLBACK_MODELS`` list, which
    is kept in lockstep with the docs.

    docs.anthropic.com is intentionally NOT used — it lists API-only
    models that Claude Code does not accept as ``model:`` values.

    The returned models use ``provider == "anthropic"`` (unprefixed).  The
    registry consumer (``_collect_models``-style code) is responsible for
    namespace-prefixing the id if needed.

    Args:
        blacklist: Optional list of model ids to exclude from the result.
        timeout: HTTP timeout in seconds (``CatalogContext.timeout``, IC-2).

    Returns:
        List of model dicts.  Never empty on a working install — the
        curated fallback always provides the canonical catalog.  Returns
        ``[]`` only if both the live fetch and the curated fallback are
        unavailable (e.g. ``ANTHROPIC_FALLBACK_MODELS`` was patched out in
        a test).
    """
    if blacklist is None:
        blacklist = []
    blacklist_set = set(blacklist)

    live_models: list[dict[str, Any]] = []
    try:
        req = urllib.request.Request(ANTHROPIC_DOCS_URL, headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            ct = response.headers.get("Content-Type", "")
            body = response.read().decode("utf-8", errors="replace")
        if "markdown" not in ct.lower() and not body.lstrip().startswith("#"):
            logger.info(
                f"fetch_anthropic_models: live response Content-Type={ct!r} "
                "is not markdown — using curated fallback"
            )
        else:
            live_models = _parse_anthropic_markdown(body)
            if not live_models:
                logger.info(
                    "fetch_anthropic_models: markdown parser yielded 0 models "
                    "— using curated fallback"
                )
    except Exception as e:  # noqa: BLE001
        logger.info(
            f"fetch_anthropic_models: live fetch failed ({e}) — using curated fallback"
        )

    source_models = live_models if live_models else list(ANTHROPIC_FALLBACK_MODELS)
    models: list[dict[str, Any]] = []
    for m in source_models:
        model_id = m.get("id")
        if not model_id or model_id in blacklist_set:
            continue
        models.append(dict(m))

    if not live_models and models:
        logger.info(
            f"fetch_anthropic_models: serving {len(models)} models from "
            f"curated fallback (source: {ANTHROPIC_DOCS_URL})"
        )
    elif live_models:
        logger.info(
            f"fetch_anthropic_models: serving {len(models)} models from "
            f"live markdown fetch ({ANTHROPIC_DOCS_URL})"
        )
    return models


# Discovery adapter key -> fetcher spec. Keys come from source config
# (discovery_adapter field, or the source name for kind=discovery_adapter).
# Data-driven dispatch: no provider-name branches.
_DISCOVERY_FETCHER_SPECS: dict[str, dict[str, str]] = {
    "anthropic_docs": {"handler": "fetch_anthropic_models", "bucket": "anthropic"},
    "opencode_go_api": {"handler": "fetch_opencode_go_models", "bucket": "go"},
    "openrouter-anthropic": {"handler": "fetch_openrouter_models", "bucket": "openrouter"},
}


def _load_providers_document(project_root: Path) -> dict[str, Any]:
    """Load the raw ``config/ai-providers.yaml`` document (root block included).

    The catalog layer needs the sibling root block ``model-catalog`` (adapter
    definitions), which :func:`scripts.lib.providers.load_providers_config`
    strips down to the bare provider mapping. Optional-file semantics: a
    missing/malformed registry yields ``{}`` and disables the catalog layer.
    """
    data = load_yaml_file(
        project_root / "config" / "ai-providers.yaml",
        on_error="default",
        default={},
    )
    return data if isinstance(data, dict) else {}


def _catalog_context(
    project_root: Path,
    providers_config: dict[str, Any],
    exclude_sources: frozenset[str] = _CATALOG_DISCOVERY_EXCLUDE_SOURCES,
) -> CatalogContext:
    """Discovery catalog context (IC-4/RVW2-02): no modelsdev, no registry.

    ``modelsdev`` (no loader configured) and ``registry`` are excluded
    outright, so discovery neither reads its own output (``model-registry.json``)
    nor opens a second models.dev path. Only ``runtime``/``provider-api``
    adapters of ``registry_live`` providers remain. Timeouts come from the
    ``model-catalog`` root block (IC-1) when present. ``project_root`` is where
    the runtime probe runs.
    """
    block = providers_config.get("model-catalog")
    block = block if isinstance(block, dict) else {}
    return CatalogContext(
        root=project_root,
        providers_config=providers_config,
        timeout=_positive_float(block.get("http-timeout"), CATALOG_HTTP_TIMEOUT),
        total_budget=_positive_float(
            block.get("total-budget"), CATALOG_TOTAL_BUDGET_SECONDS
        ),
        exclude_sources=exclude_sources,
        resolve_registry_id=None,
        modelsdev_loader=None,
    )


def _positive_float(value: Any, default: float) -> float:
    """Return *value* as a positive float, else *default* (config tolerance)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    return float(value) if value > 0 else default


def _discovery_catalog_models(
    ctx: CatalogContext,
) -> tuple[list[dict[str, Any]], list[ProviderCatalog]]:
    """Return the additive catalog models and the catalogs (for the hot-write).

    Only providers with a discovery adapter (``registry_live``: ``runtime`` or
    ``provider-api``) are queried. Any adapter failure already surfaces as a
    catalog ``error``/partial result; an unexpected exception here must not
    abort the legacy fetcher path, so it degrades to "no catalog models".
    """
    if not ctx.providers_config:
        return [], []
    targets = [
        row["provider"]
        for row in adapter_coverage(ctx.providers_config)
        if row.get("registry_live")
    ]
    if not targets:
        return [], []
    try:
        catalogs = get_all_catalogs(ctx, providers=targets)
    except Exception as exc:  # noqa: BLE001 - never break discovery
        logger.warning(f"model catalog discovery skipped: {exc}")
        return [], []
    models: list[dict[str, Any]] = []
    for catalog in catalogs:
        for entry in catalog.models:
            item: dict[str, Any] = {
                "id": entry.id,
                "name": entry.name,
                "provider": entry.provider,
                "tier": "Standard",
            }
            if entry.context_length is not None:
                item["context_length"] = entry.context_length
            if entry.input_cost is not None:
                item["input_cost_api"] = entry.input_cost
            if entry.output_cost is not None:
                item["output_cost_api"] = entry.output_cost
            models.append(item)
    return models, catalogs


def _load_project_config(project_root: Path) -> dict[str, Any]:
    """Load ``.meta-config/project.yaml`` for the hot-write opt-in.

    Optional-file semantics: a missing or unreadable project config means "no
    opt-in" (default off, D3), never an aborted discovery run.
    """
    path = project_root / ".meta-config" / "project.yaml"
    if not path.exists():
        return {}
    try:
        from .config import load_config

        config = load_config(path)
    except Exception as exc:  # noqa: BLE001 - hot-write stays off
        logger.warning(f"project config unreadable for model catalog hotload: {exc}")
        return {}
    return config if isinstance(config, dict) else {}


def _fetch_modelsdev_source_models(
    slug: str,
    *,
    blacklist: list[str] | None = None,
    include_deprecated: bool = False,
    timeout: float = HTTP_TIMEOUT,
) -> list[dict[str, Any]]:
    """Fetch one models.dev provider slug and return registry-shaped model dicts.

    Used for enabled ``modelsdev`` sources that have no dedicated discovery
    adapter (source-only catalog sources). Fail-soft: returns ``[]`` on any
    network/parse error. The payload is never mutated.
    """
    if blacklist is None:
        blacklist = []
    blacklist_set = set(blacklist)
    try:
        from .fleet_client import modelsdev_loader

        payload = modelsdev_loader(False, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return _fetch_failed(f"_fetch_modelsdev_source_models({slug})", e)
    if not isinstance(payload, dict):
        return []
    providers = payload.get("providers")
    if not isinstance(providers, dict):
        return []
    node = providers.get(slug)
    if not isinstance(node, dict):
        return []
    # Copy/filter only the models collection; never mutate cached payload.
    models = filter_modelsdev_models(node.get("models"), include_deprecated=include_deprecated)
    out: list[dict[str, Any]] = []
    items = models.values() if isinstance(models, dict) else []
    for m in items:
        if not isinstance(m, dict):
            continue
        raw_id = m.get("id")
        if not raw_id:
            continue
        namespaced_id = f"{slug}/{raw_id}"
        if namespaced_id in blacklist_set or str(raw_id) in blacklist_set:
            continue
        display_name = m.get("name") or str(raw_id).replace("-", " ").title()
        context_length = None
        limit = m.get("limit")
        if isinstance(limit, dict):
            context_length = limit.get("context")
        if context_length is None:
            context_length = m.get("context_length")
        item: dict[str, Any] = {
            "id": namespaced_id,
            "name": display_name,
            "provider": slug,
            "context_length": context_length,
            "tier": "Standard",
        }
        cost = m.get("cost")
        if isinstance(cost, dict):
            text = cost.get("text")
            if isinstance(text, dict):
                inp = (text.get("input") or {}).get("price") if isinstance(text.get("input"), dict) else None
                outp = (text.get("output") or {}).get("price") if isinstance(text.get("output"), dict) else None
                if isinstance(inp, (int, float)) and not isinstance(inp, bool):
                    item["input_cost_api"] = float(inp)
                if isinstance(outp, (int, float)) and not isinstance(outp, bool):
                    item["output_cost_api"] = float(outp)
        out.append(item)
    return out


def _hotload_after_discovery(
    project_root: Path,
    providers_config: dict[str, Any],
    catalogs: list[ProviderCatalog] | None,
) -> None:
    """Run the opt-in hot-write for every provider with a write target (IC-5).

    Default off: without ``model-catalog-hotload: true`` nothing is read or
    written here (the writer's own gate repeats the check). This runs in the
    discovery path only (R-8 operator invariant: never parallel to a sync).

    ``catalogs=None`` means the registry run left out host-local sources; the
    hot-write targets this host's settings file, so it queries them here.
    """
    if not providers_config:
        return
    project_config = _load_project_config(project_root)
    if project_config.get("model-catalog-hotload") is not True:
        return
    if catalogs is None:
        _models, catalogs = _discovery_catalog_models(
            _catalog_context(project_root, providers_config))
    if not catalogs:
        return
    providers = providers_config.get("providers")
    if not isinstance(providers, dict):
        return
    from .opencode_model_catalog import hotload_provider_models

    for provider in configured_providers(providers_config):
        entry = providers.get(provider)
        if not isinstance(entry, dict) or "catalog-write-target" not in entry:
            continue
        try:
            result = hotload_provider_models(
                project_root,
                provider,
                entry,
                catalogs,
                project_config=project_config,
            )
        except Exception as exc:  # noqa: BLE001 - never break discovery
            logger.warning(f"model catalog hotload failed for {provider}: {exc}")
            continue
        if result.written_ids:
            logger.info(
                f"model catalog hotload: {provider} wrote "
                f"{len(result.written_ids)} model key(s)"
            )
        elif result.error:
            logger.warning(f"model catalog hotload: {provider}: {result.error}")


def _filter_deprecated_models(
    models: list[dict[str, Any]], *, include_deprecated: bool
) -> list[dict[str, Any]]:
    """Return models filtered by deprecation status (non-mutating).

    Models without a status field are treated as not deprecated.
    """
    if include_deprecated:
        return list(models)
    return [m for m in models if not is_deprecated_model(m)]


def discover_models(
    _project_root: str | None = None,
    *,
    project_root: Path | None = None,
    project_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch all upstream models, merge, deduplicate and persist the registry.

    OpenRouter results are filtered to ``ALLOWED_OPENROUTER_PROVIDER_PREFIXES``
    (currently ``anthropic`` only). OpenCode Zen is intentionally not queried
    — the Go catalog supersedes it.

    Providers with a discovery adapter (``runtime``/``provider-api``) add their
    catalog ids **additively** (IC-4). Afterwards, and only with the project
    opt-in ``model-catalog-hotload: true``, the missing catalog models of every
    provider declaring ``catalog-write-target`` are hot-written (IC-5).

    Args:
        _project_root: Framework root (default: this checkout).
        project_root: Project the run belongs to (default: the framework root,
            i.e. the master). A different root is a consumer: only its own
            library below ``.meta-config/`` is written.
        project_config: The consumer's config (``model-library.source``).

    Returns:
        The registry dict written to the library target.

    Raises:
        SyncError: the consumer target lies inside the framework checkout.
    """
    logger.info("Discovering models from enabled model sources...")
    if _project_root is None:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        framework_root = Path(os.path.abspath(os.path.join(script_dir, "..", "..")))
    else:
        framework_root = Path(_project_root)
    project_root = framework_root if project_root is None else Path(project_root)
    registry_path, master = resolve_library_target(framework_root, project_root)

    catalog_project_config = project_config if isinstance(project_config, dict) else _load_project_config(project_root)
    blacklist = load_effective_curation(
        framework_root, project_root, project_config)["blacklist"]

    effective_catalog = resolve_model_catalog_config(
        framework_root,
        catalog_project_config,
        warn=lambda msg: logger.warning(msg),
    )
    include_deprecated = bool(effective_catalog.get("include_deprecated", False))

    providers_config = _load_providers_document(framework_root)
    exclude = _CATALOG_DISCOVERY_EXCLUDE_SOURCES
    if master:
        exclude |= _HOST_LOCAL_SOURCES
    catalog_ctx = _catalog_context(project_root, providers_config, exclude)
    catalog_models, catalogs = _discovery_catalog_models(catalog_ctx)

    anthropic_models: list[dict[str, Any]] = []
    or_models: list[dict[str, Any]] = []
    go_models: list[dict[str, Any]] = []
    modelsdev_source_models: list[dict[str, Any]] = []

    for name, source_def in iter_enabled_discovery_sources(effective_catalog):
        adapter = source_def.get("discovery_adapter")
        kind = source_def.get("kind")
        adapter_key = adapter if isinstance(adapter, str) and adapter else (
            name if kind == "discovery_adapter" else None
        )

        spec = _DISCOVERY_FETCHER_SPECS.get(str(adapter_key)) if adapter_key else None
        if spec:
            handler = globals().get(spec["handler"])
            if handler is None:
                continue
            fetched = handler(blacklist, timeout=catalog_ctx.timeout)
            bucket = spec.get("bucket")
            if bucket == "anthropic":
                anthropic_models = fetched
            elif bucket == "go":
                go_models = fetched
            else:
                # Generic discovery_adapter fetcher (e.g. openrouter-anthropic).
                # Apply the existing allowlist to keep registry scope unchanged.
                or_models.extend(
                    m for m in fetched
                    if m.get("provider") in ALLOWED_OPENROUTER_PROVIDER_PREFIXES
                )
            continue

        if kind == "modelsdev" and not adapter and source_def.get("provider", "__missing__") is None:
            slug = source_def.get("modelsdev_slug") or name
            if isinstance(slug, str) and slug:
                modelsdev_source_models.extend(
                    _fetch_modelsdev_source_models(
                        slug,
                        blacklist=blacklist,
                        include_deprecated=include_deprecated,
                        timeout=catalog_ctx.timeout,
                    )
                )
            continue
        # google/github-copilot and other modelsdev catalog sources without a
        # discovery fetcher remain unchanged (no new network fetcher).

    # Deprecation filter (shared normalization). Applied generically; models
    # without status are treated as not deprecated.
    anthropic_models = _filter_deprecated_models(anthropic_models, include_deprecated=include_deprecated)
    or_models = _filter_deprecated_models(or_models, include_deprecated=include_deprecated)
    go_models = _filter_deprecated_models(go_models, include_deprecated=include_deprecated)
    modelsdev_source_models = _filter_deprecated_models(
        modelsdev_source_models, include_deprecated=include_deprecated
    )

    # Prefer platform.claude.com for canonical anthropic/* ids and pricing.
    # OpenRouter is fallback for models not yet in the platform catalog
    # (e.g. freshly released, not yet scraped).  If the Anthropic fetcher
    # returns 0 models (network failure) the OpenRouter anthropic/* results
    # are used as-is (the historical behavior).
    if anthropic_models:
        platform_ids = {m["id"] for m in anthropic_models}
        # Drop OpenRouter entries that duplicate a platform.claude.com id.
        # OpenRouter spells versions with dots (anthropic/claude-opus-4.8)
        # while Claude Code ids use dashes (claude-opus-4-8) — normalize the
        # unprefixed OpenRouter id before comparing, otherwise every
        # duplicate would slip through and pollute the model picker with
        # ids Claude Code does not accept.
        or_models_filtered = [
            m for m in or_models
            if m.get("id", "").split("/", 1)[-1].replace(".", "-")
            not in platform_ids
        ]
    else:
        or_models_filtered = or_models

    all_models = anthropic_models + or_models_filtered + go_models + modelsdev_source_models + catalog_models

    # Deduplicate by id, keep first occurrence. Seeding with the blacklist also
    # covers the catalog models, whose adapters do not know it.
    seen: set = set(blacklist)
    deduped: list[dict[str, Any]] = []
    for m in all_models:
        mid = m.get("id")
        if not mid or mid in seen:
            continue
        seen.add(mid)
        deduped.append(m)

    # Safety guard: don't overwrite a populated registry with an empty/tiny result
    # that is almost certainly caused by a network outage rather than real data.
    if len(deduped) < MIN_MODELS:
        # Try to preserve the existing registry. Canonical JSON loader
        # (Issue #479), strict: a malformed registry now raises SyncError
        # (with path) instead of a raw JSONDecodeError — same abort-with-
        # clear-message semantics.
        if registry_path.exists():
            _existing = load_json_file(registry_path, on_error="raise", default={})
            existing_count = len(_existing.get("models", []))
            if existing_count >= MIN_MODELS:
                logger.warning(
                    f"Discovery returned only {len(deduped)} models "
                    f"(existing registry has {existing_count}). "
                    "Possible network outage — registry NOT overwritten."
                )
                return _existing
        logger.warning(f"Discovery returned only {len(deduped)} models — writing anyway (no existing registry).")

    registry = {"models": deduped}
    write_atomic(registry_path, json.dumps(registry, indent=2))

    _hotload_after_discovery(
        project_root, providers_config, None if master else catalogs)

    logger.info(
        f"Model registry updated at {registry_path} "
        f"(anthropic={len(anthropic_models)}, "
        f"openrouter-anthropic={len(or_models_filtered)}, "
        f"opencode-go={len(go_models)}, "
        f"modelsdev-sources={len(modelsdev_source_models)}, "
        f"catalog={len(catalog_models)}, merged={len(deduped)})"
    )
    return registry


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    discover_models()
