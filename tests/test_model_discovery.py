"""Tests for scripts.lib.model_discovery (keyless OpenRouter + OpenCode Zen/Go).

Network is mocked via unittest.mock — no real HTTP requests are made.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts.lib.model_discovery import (
    ANTHROPIC_FALLBACK_MODELS,
    _parse_anthropic_markdown,
    discover_models,
    fetch_anthropic_models,
    fetch_opencode_go_models,
    fetch_opencode_zen_models,
    fetch_openrouter_models,
)
from scripts.lib.provider_catalog import CatalogEntry, ProviderCatalog

# -- Helpers ------------------------------------------------------------------


def _make_urlopen_mock(payload):
    """Return a MagicMock that mimics urllib.request.urlopen() as a context manager."""
    response = MagicMock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    cm = MagicMock()
    cm.__enter__.return_value = response
    cm.__exit__.return_value = False
    return cm


def _make_text_urlopen_mock(
    body: str,
    content_type: str = "text/markdown; charset=utf-8",
):
    """urlopen mock returning a raw text body with an explicit Content-Type.

    ``fetch_anthropic_models`` picks its source from the response, not from the
    ambient environment: a markdown Content-Type (or a body starting with
    ``#``) drives the live-parse branch, anything else drives the curated
    fallback.  Pinning the transport here keeps these tests hermetic — they
    describe the documented contract instead of whatever the live
    platform.claude.com catalog happens to contain on the day they run.
    """
    response = MagicMock()
    response.headers = {"Content-Type": content_type}
    response.read.return_value = body.encode("utf-8")
    cm = MagicMock()
    cm.__enter__.return_value = response
    cm.__exit__.return_value = False
    return cm


def _sample_openrouter_payload():
    return {
        "data": [
            {
                "id": "anthropic/claude-3.5-sonnet",
                "name": "Claude 3.5 Sonnet",
                "pricing": {"prompt": "0.000003", "completion": "0.000015"},
            },
            {
                "id": "google/gemini-2.0-flash",
                "name": "Gemini 2.0 Flash",
                "pricing": {"prompt": "0.0000001", "completion": "0.0000004"},
            },
            {
                "id": "openai/gpt-4o",
                "name": "GPT-4o",
                "pricing": {"prompt": "0.0000025", "completion": "0.00001"},
            },
            {
                "id": "mistralai/mistral-large",
                "name": "Mistral Large",
                "pricing": {"prompt": "0.000002", "completion": "0.000006"},
            },
            {
                "id": "deprecated/model-x",
                "name": "Deprecated Model X",
                "pricing": {"prompt": "0", "completion": "0"},
            },
        ]
    }


def _sample_opencode_zen_payload():
    return {
        "data": [
            {"id": "deepseek-v4-flash-free", "context_length": 128000},
            {"id": "qwen3.6-plus", "context_length": 128000},
            {"id": "kimi-k2.6", "context_length": 200000},
        ]
    }


def _sample_opencode_go_payload():
    return {
        "data": [
            {"id": "deepseek-v4-flash", "context_length": 128000},
            {"id": "kimi-k2.6", "context_length": 200000},
            {"id": "qwen3.6-plus", "context_length": 128000},
        ]
    }


# -- fetch_openrouter_models: provider mapping (literal prefix) ---------------


def test_fetch_openrouter_models_provider_mapping_is_literal_prefix():
    payload = _sample_openrouter_payload()
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_openrouter_models()

    by_id = {m["id"]: m for m in models}
    # Provider is the literal prefix before the first slash — no bucket heuristic.
    assert by_id["anthropic/claude-3.5-sonnet"]["provider"] == "anthropic"
    assert by_id["google/gemini-2.0-flash"]["provider"] == "google"
    assert by_id["openai/gpt-4o"]["provider"] == "openai"
    assert by_id["mistralai/mistral-large"]["provider"] == "mistralai"


# -- fetch_openrouter_models: blacklist ---------------------------------------


def test_fetch_openrouter_models_respects_blacklist():
    payload = _sample_openrouter_payload()
    blacklist = ["deprecated/model-x", "openai/gpt-4o"]
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_openrouter_models(blacklist=blacklist)

    ids = {m["id"] for m in models}
    assert "deprecated/model-x" not in ids
    assert "openai/gpt-4o" not in ids
    assert "anthropic/claude-3.5-sonnet" in ids


# -- fetch_openrouter_models: cost scaling ------------------------------------


def test_fetch_openrouter_models_cost_scaling():
    payload = _sample_openrouter_payload()
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_openrouter_models()

    by_id = {m["id"]: m for m in models}
    # 0.000003 $/token * 1_000_000 = 3.0 $/1M
    assert by_id["anthropic/claude-3.5-sonnet"]["input_cost_api"] == pytest.approx(3.0)
    assert by_id["anthropic/claude-3.5-sonnet"]["output_cost_api"] == pytest.approx(15.0)
    # 0.0000025 $/token * 1_000_000 = 2.5 $/1M
    assert by_id["openai/gpt-4o"]["input_cost_api"] == pytest.approx(2.5)
    assert by_id["openai/gpt-4o"]["output_cost_api"] == pytest.approx(10.0)


# -- fetch_openrouter_models: network error returns [] ------------------------


def test_fetch_openrouter_models_network_error_returns_empty():
    with patch("urllib.request.urlopen", side_effect=OSError("network down")):
        models = fetch_openrouter_models()
    assert models == []


# -- fetch_opencode_zen_models: namespacing and provider tag ------------------


def test_fetch_opencode_zen_models_namespaces_ids():
    payload = _sample_opencode_zen_payload()
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_opencode_zen_models()

    ids = {m["id"] for m in models}
    assert "opencode/deepseek-v4-flash-free" in ids
    assert "opencode/qwen3.6-plus" in ids
    assert "opencode/kimi-k2.6" in ids

    for m in models:
        assert m["provider"] == "opencode-zen"
        assert m["id"].startswith("opencode/")


def test_fetch_opencode_zen_models_blacklist_matches_both_forms():
    payload = _sample_opencode_zen_payload()
    # Blacklist by both raw id and namespaced id forms.
    blacklist = ["kimi-k2.6", "opencode/qwen3.6-plus"]
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_opencode_zen_models(blacklist=blacklist)

    ids = {m["id"] for m in models}
    assert "opencode/kimi-k2.6" not in ids
    assert "opencode/qwen3.6-plus" not in ids
    assert "opencode/deepseek-v4-flash-free" in ids


def test_fetch_opencode_zen_models_network_error_returns_empty():
    with patch("urllib.request.urlopen", side_effect=OSError("network down")):
        models = fetch_opencode_zen_models()
    assert models == []


# -- fetch_opencode_go_models: namespacing and provider tag -------------------


def test_fetch_opencode_go_models_namespaces_ids():
    payload = _sample_opencode_go_payload()
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_opencode_go_models()

    ids = {m["id"] for m in models}
    assert "opencode-go/deepseek-v4-flash" in ids
    assert "opencode-go/kimi-k2.6" in ids
    assert "opencode-go/qwen3.6-plus" in ids

    for m in models:
        assert m["provider"] == "opencode-go"
        assert m["id"].startswith("opencode-go/")
        # The sample payload carries no ``cost`` block: price stays unknown.
        assert "input_cost_api" not in m
        assert "output_cost_api" not in m


def test_fetch_opencode_go_models_keeps_live_prices():
    """Paid Go models keep their endpoint price; free ones stay at 0."""
    payload = {
        "data": [
            {
                "id": "deepseek-v4.1-flash",
                "limit": {"context": 1000000},
                "cost": {"text": {"input": {"price": 0.15}, "output": {"price": 0.6}}},
            },
            {
                "id": "subq-savant-1.4-free",
                "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}},
            },
        ]
    }
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        by_id = {m["id"]: m for m in fetch_opencode_go_models()}

    paid = by_id["opencode-go/deepseek-v4.1-flash"]
    assert (paid["input_cost_api"], paid["output_cost_api"]) == (0.15, 0.6)
    assert paid["context_length"] == 1000000
    free = by_id["opencode-go/subq-savant-1.4-free"]
    assert (free["input_cost_api"], free["output_cost_api"]) == (0.0, 0.0)


def test_pricing_overlay_prices_only_free_opencode_go_models():
    """The overlay must not mask Go list prices with a blanket 0.0 (regression)."""
    import yaml

    overlay = yaml.safe_load(
        (Path(__file__).resolve().parent.parent / "config" / "pricing-overlay.yaml")
        .read_text(encoding="utf-8")
    )
    go = overlay["prices"].get("opencode-go", {})
    assert set(go) == {
        "opencode-go/beam-contributor",
        "opencode-go/iceman-contributor-free",
        "opencode-go/subq-savant-1.4-free",
    }


def test_fetch_opencode_go_models_blacklist_matches_both_forms():
    payload = _sample_opencode_go_payload()
    # Blacklist by both raw id and namespaced id forms.
    blacklist = ["kimi-k2.6", "opencode-go/qwen3.6-plus"]
    with patch("urllib.request.urlopen", return_value=_make_urlopen_mock(payload)):
        models = fetch_opencode_go_models(blacklist=blacklist)

    ids = {m["id"] for m in models}
    assert "opencode-go/kimi-k2.6" not in ids
    assert "opencode-go/qwen3.6-plus" not in ids
    assert "opencode-go/deepseek-v4-flash" in ids


def test_fetch_opencode_go_models_network_error_returns_empty():
    with patch("urllib.request.urlopen", side_effect=OSError("network down")):
        models = fetch_opencode_go_models()
    assert models == []


# -- discover_models ----------------------------------------------------------


def test_discover_models_merges_openrouter_anthropic_and_go(tmp_path, monkeypatch):
    """Only OpenRouter models with an allowed provider prefix are merged.

    OpenCode Zen is intentionally not queried any more — see the
    ALLOWED_OPENROUTER_PROVIDER_PREFIXES constant in model_discovery.py.
    The platform.claude.com catalog (``fetch_anthropic_models``) is patched
    out here so the test exercises the OpenRouter path in isolation.
    """
    or_fetched = [
        {
            "id": "anthropic/claude-test",
            "name": "Claude Test",
            "provider": "anthropic",
            "input_cost_api": 1.0,
            "output_cost_api": 2.0,
            "tier": "Standard",
        },
        {
            "id": "openai/gpt-test",
            "name": "GPT Test",
            "provider": "openai",
            "input_cost_api": 0.5,
            "output_cost_api": 1.5,
            "tier": "Standard",
        },
    ]
    go_fetched = [
        {
            "id": "opencode-go/deepseek-v4-flash",
            "name": "Deepseek V4 Flash",
            "provider": "opencode-go",
            "input_cost_api": 0.0,
            "output_cost_api": 0.0,
            "tier": "Standard",
        },
    ]

    with patch(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        return_value=[],
    ), patch(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        return_value=list(or_fetched),
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        return_value=list(go_fetched),
    ):
        registry = discover_models(_project_root=str(tmp_path))

    assert isinstance(registry, dict)
    assert "models" in registry

    ids = [m["id"] for m in registry["models"]]
    providers = {m["provider"] for m in registry["models"]}

    # Allowed OpenRouter prefix is admitted.
    assert "anthropic/claude-test" in ids
    # Non-allowed OpenRouter prefix is dropped.
    assert "openai/gpt-test" not in ids
    assert "openai" not in providers
    # Go catalog is still merged.
    assert "opencode-go/deepseek-v4-flash" in ids
    assert "opencode-go" in providers
    # Only the allowed provider + opencode-go survive.
    assert providers <= {"anthropic", "opencode-go"}


def test_discover_models_deduplicates_by_id(tmp_path):
    duplicated = [
        {
            "id": "anthropic/claude-test",
            "name": "Claude Test A",
            "provider": "anthropic",
            "input_cost_api": 1.0,
            "output_cost_api": 2.0,
            "tier": "Standard",
        },
        {
            "id": "anthropic/claude-test",
            "name": "Claude Test B",  # second occurrence should be dropped
            "provider": "anthropic",
            "input_cost_api": 9.0,
            "output_cost_api": 9.0,
            "tier": "Standard",
        },
    ]

    with patch(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        return_value=[],
    ), patch(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        return_value=list(duplicated),
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_zen_models",
        return_value=[],
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        return_value=[],
    ):
        registry = discover_models(_project_root=str(tmp_path))

    matching = [m for m in registry["models"] if m["id"] == "anthropic/claude-test"]
    assert len(matching) == 1
    assert matching[0]["name"] == "Claude Test A"


def test_discover_models_platform_claude_preferred_over_openrouter(tmp_path, monkeypatch):
    """When the platform.claude.com catalog returns >=1 model, OpenRouter
    entries whose unprefixed id matches a platform id are dropped (the
    platform source is canonical for ids and pricing)."""
    platform = [
        {
            "id": "claude-haiku-4-5-20251001",
            "name": "Claude Haiku 4.5",
            "provider": "anthropic",
            "input_cost_api": 1.0,
            "output_cost_api": 5.0,
            "tier": "Standard",
        },
        {
            "id": "claude-opus-4-8",
            "name": "Claude Opus 4.8",
            "provider": "anthropic",
            "input_cost_api": 5.0,
            "output_cost_api": 25.0,
            "tier": "Standard",
        },
    ]
    or_fetched = [
        # Same id (unprefixed) — must be dropped in favor of platform entry.
        {
            "id": "anthropic/claude-opus-4-8",
            "name": "OR Claude Opus 4.8 (stale)",
            "provider": "anthropic",
            "input_cost_api": 9.0,
            "output_cost_api": 9.0,
            "tier": "Standard",
        },
        # Brand-new model not yet in the platform catalog — must survive.
        {
            "id": "anthropic/claude-future-9",
            "name": "Claude Future 9",
            "provider": "anthropic",
            "input_cost_api": 7.0,
            "output_cost_api": 35.0,
            "tier": "Standard",
        },
    ]

    with patch(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        return_value=list(platform),
    ), patch(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        return_value=list(or_fetched),
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        return_value=[],
    ):
        registry = discover_models(_project_root=str(tmp_path))

    ids = [m["id"] for m in registry["models"]]
    # Platform ids present
    assert "claude-haiku-4-5-20251001" in ids
    assert "claude-opus-4-8" in ids
    # OpenRouter duplicate of a platform id is dropped.
    assert "anthropic/claude-opus-4-8" not in ids
    # OpenRouter-only model is kept.
    assert "anthropic/claude-future-9" in ids

    # The platform entry wins for id and pricing.
    opus = next(m for m in registry["models"] if m["id"] == "claude-opus-4-8")
    assert opus["input_cost_api"] == 5.0
    assert opus["output_cost_api"] == 25.0
    assert opus["name"] == "Claude Opus 4.8"


def test_discover_models_drops_dot_notation_openrouter_duplicates(tmp_path):
    """OpenRouter spells versions with dots (anthropic/claude-opus-4.8);
    Claude Code ids use dashes (claude-opus-4-8). The dedup must normalize
    dots to dashes before comparing, otherwise dot-notation duplicates
    pollute the registry with ids Claude Code does not accept."""
    platform = [
        {
            "id": "claude-opus-4-8",
            "name": "Claude Opus 4.8",
            "provider": "anthropic",
            "input_cost_api": 5.0,
            "output_cost_api": 25.0,
            "tier": "Standard",
        },
    ]
    or_fetched = [
        # Dot-notation duplicate of a platform id — must be dropped.
        {
            "id": "anthropic/claude-opus-4.8",
            "name": "Anthropic: Claude Opus 4.8",
            "provider": "anthropic",
            "input_cost_api": 9.0,
            "output_cost_api": 9.0,
            "tier": "Standard",
        },
        # Dot-notation model without a platform counterpart — must survive.
        {
            "id": "anthropic/claude-opus-4.8-fast",
            "name": "Anthropic: Claude Opus 4.8 (Fast)",
            "provider": "anthropic",
            "input_cost_api": 9.0,
            "output_cost_api": 9.0,
            "tier": "Standard",
        },
    ]

    with patch(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        return_value=list(platform),
    ), patch(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        return_value=list(or_fetched),
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        return_value=[],
    ):
        registry = discover_models(_project_root=str(tmp_path))

    ids = [m["id"] for m in registry["models"]]
    assert "claude-opus-4-8" in ids
    assert "anthropic/claude-opus-4.8" not in ids
    assert "anthropic/claude-opus-4.8-fast" in ids


def test_discover_models_falls_back_to_openrouter_when_platform_empty(tmp_path, monkeypatch):
    """If the platform.claude.com fetcher returns 0 models (network failure),
    OpenRouter anthropic/* results are used as-is (legacy behavior)."""
    or_fetched = [
        {
            "id": "anthropic/claude-fallback",
            "name": "Claude Fallback",
            "provider": "anthropic",
            "input_cost_api": 1.0,
            "output_cost_api": 2.0,
            "tier": "Standard",
        },
    ]

    with patch(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        return_value=[],
    ), patch(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        return_value=list(or_fetched),
    ), patch(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        return_value=[],
    ):
        registry = discover_models(_project_root=str(tmp_path))

    ids = [m["id"] for m in registry["models"]]
    assert "anthropic/claude-fallback" in ids


def test_discover_models_does_not_overwrite_on_empty_result(tmp_path, monkeypatch):
    """If all fetchers return [] but a populated registry exists, it must be preserved."""
    from scripts.lib import model_discovery as md

    # Create a pre-existing registry with enough models
    registry_dir = tmp_path / "config" / "generated"
    registry_dir.mkdir(parents=True)
    existing_models = [{"id": f"x/model-{i}", "provider": "x", "name": f"Model {i}"} for i in range(20)]
    existing = {"models": existing_models}
    registry_file = registry_dir / "model-registry.json"
    registry_file.write_text(json.dumps(existing))

    # Patch fetchers to return empty
    monkeypatch.setattr(md, "fetch_anthropic_models", lambda blacklist=None, timeout=None: [])
    monkeypatch.setattr(md, "fetch_openrouter_models", lambda blacklist=None, timeout=None: [])
    monkeypatch.setattr(md, "fetch_opencode_zen_models", lambda blacklist=None: [])
    monkeypatch.setattr(md, "fetch_opencode_go_models", lambda blacklist=None, timeout=None: [])
    # The catalog layer would otherwise consult the real repository registry
    # and probe the local runtime (network/subprocess in a unit test).
    monkeypatch.setattr(md, "get_all_catalogs", lambda ctx, providers=None: [])

    result = discover_models(_project_root=str(tmp_path))

    # Should return existing registry unchanged
    assert len(result.get("models", [])) == 20
    # Registry file should still have 20 models
    on_disk = json.loads(registry_file.read_text(encoding="utf-8"))
    assert len(on_disk.get("models", [])) == 20


# -- fetch_anthropic_models ---------------------------------------------------


def test_fetch_anthropic_models_uses_curated_fallback():
    """The docs page is SPA-rendered; urllib gets the shell, not the table.
    The fetcher falls back to ANTHROPIC_FALLBACK_MODELS regardless."""
    from scripts.lib.model_discovery import ANTHROPIC_DOCS_URL


    spa_shell = "<html><body><div id='__next'></div></body></html>"
    with patch(
        "urllib.request.urlopen",
        return_value=_make_text_urlopen_mock(
            spa_shell, content_type="text/html; charset=utf-8"
        ),
    ):
        models = fetch_anthropic_models()

    assert len(models) > 0
    assert all(m["provider"] == "anthropic" for m in models)
    # Latest model must be present
    ids = {m["id"] for m in models}
    assert {"claude-fable-5-1", "claude-opus-5-5", "claude-sonnet-5-5",
            "claude-haiku-5-5"} <= ids
    assert "claude-opus-4-8" in ids
    assert "claude-fable-5" in ids
    assert "claude-haiku-4-5-20251001" in ids
    # Sanity: URL constant points at the platform (NOT docs.anthropic.com).
    assert ANTHROPIC_DOCS_URL.startswith("https://platform.claude.com/")


def test_fetch_anthropic_models_respects_blacklist():
    """Blacklist filtering is exact-id and applies to the live-parsed catalog.

    The transport is mocked, so the source is pinned to the live markdown
    branch.  This asserts the *contract* (a blacklisted id is dropped, a
    non-blacklisted one is kept) rather than the current content of a
    continuously changing upstream page — the live catalog has already moved
    on more than once (e.g. ``claude-opus-4-8`` -> ``claude-opus-5`` ->
    ``claude-opus-5-5``), and pinning those ids here would make this test a
    catalog-drift alarm instead of a blacklist test.
    """
    blacklist = ["claude-fable-5", "claude-opus-4-1-20250805"]

    with patch(
        "urllib.request.urlopen",
        return_value=_make_text_urlopen_mock(_SAMPLE_OVERVIEW_MD),
    ):
        models = fetch_anthropic_models(blacklist=blacklist)

    ids = {m["id"] for m in models}
    assert "claude-fable-5" not in ids
    assert "claude-opus-4-1-20250805" not in ids
    assert "claude-haiku-4-5-20251001" in ids
    assert "claude-opus-4-8" in ids


def test_fetch_anthropic_models_offline_fallback_respects_blacklist():
    """Offline: the curated fallback is served *and* the blacklist still applies.

    The blacklist filter runs after source selection, so it must hold for
    both branches.  Expectations are derived from ANTHROPIC_FALLBACK_MODELS
    instead of being hardcoded, so adding a model to the canonical fallback
    does not break this test.
    """
    blacklist = ["claude-fable-5", "claude-opus-4-1-20250805"]

    with patch("urllib.request.urlopen", side_effect=OSError("network down")):
        models = fetch_anthropic_models(blacklist=blacklist)

    ids = {m["id"] for m in models}
    expected = {m["id"] for m in ANTHROPIC_FALLBACK_MODELS} - set(blacklist)

    assert expected, "canonical fallback unexpectedly empty"
    assert ids == expected


def test_fetch_anthropic_models_blacklist_is_exact_not_alias_aware():
    """A canonical id and its ``(alias)`` row are independent registry entries.

    Blacklist matching is exact (``m["id"] in blacklist_set``), so listing one
    form must not silently remove the other.  Aliases are separate runnable
    model ids, hence separately curate-able.
    """
    with patch(
        "urllib.request.urlopen",
        return_value=_make_text_urlopen_mock(_SAMPLE_OVERVIEW_MD),
    ):
        canonical_dropped = fetch_anthropic_models(
            blacklist=["claude-haiku-4-5-20251001"],
        )
    canonical_ids = {m["id"] for m in canonical_dropped}
    assert "claude-haiku-4-5-20251001" not in canonical_ids
    assert "claude-haiku-4-5" in canonical_ids

    with patch(
        "urllib.request.urlopen",
        return_value=_make_text_urlopen_mock(_SAMPLE_OVERVIEW_MD),
    ):
        alias_dropped = fetch_anthropic_models(blacklist=["claude-haiku-4-5"])
    alias_ids = {m["id"] for m in alias_dropped}
    assert "claude-haiku-4-5" not in alias_ids
    assert "claude-haiku-4-5-20251001" in alias_ids


@pytest.mark.parametrize("source", ["live_markdown", "curated_fallback"])
def test_fetch_anthropic_models_pricing_shape(source):
    """Each model has both input_cost_api and output_cost_api as positive floats.

    Parametrized over both documented sources so the invariant is verified on
    the live-parsed catalog *and* the curated fallback, without either
    depending on real network access.
    """
    if source == "live_markdown":
        with patch(
            "urllib.request.urlopen",
            return_value=_make_text_urlopen_mock(_SAMPLE_OVERVIEW_MD),
        ):
            models = fetch_anthropic_models()
    else:
        with patch("urllib.request.urlopen", side_effect=OSError("network down")):
            models = fetch_anthropic_models()

    assert models
    for m in models:
        assert isinstance(m["input_cost_api"], (int, float))
        assert isinstance(m["output_cost_api"], (int, float))
        assert m["input_cost_api"] > 0
        assert m["output_cost_api"] > 0
        # Output tokens cost more than input tokens (industry convention).
        assert m["output_cost_api"] >= m["input_cost_api"]


def test_fetch_anthropic_models_fallback_in_sync_with_docs():
    """The curated fallback must reflect the verified pricing from
    platform.claude.com/docs/en/about-claude/models/overview (2026-10-08)."""
    by_id = {m["id"]: m for m in ANTHROPIC_FALLBACK_MODELS}
    # Current generation (2026-10-08)
    assert by_id["claude-fable-5-1"]["input_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-fable-5-1"]["output_cost_api"] == pytest.approx(50.0)
    assert by_id["claude-opus-5-6"]["input_cost_api"] == pytest.approx(4.0)
    assert by_id["claude-opus-5-6"]["output_cost_api"] == pytest.approx(20.0)
    assert by_id["claude-sonnet-5-6"]["input_cost_api"] == pytest.approx(2.0)
    assert by_id["claude-sonnet-5-6"]["output_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-opus-5-5"]["input_cost_api"] == pytest.approx(4.0)
    assert by_id["claude-opus-5-5"]["output_cost_api"] == pytest.approx(20.0)
    assert by_id["claude-sonnet-5-5"]["input_cost_api"] == pytest.approx(2.0)
    assert by_id["claude-sonnet-5-5"]["output_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-haiku-5-5"]["input_cost_api"] == pytest.approx(0.10)
    assert by_id["claude-haiku-5-5"]["output_cost_api"] == pytest.approx(0.50)
    # Legacy (verified 2026-06-24)
    assert by_id["claude-haiku-4-5-20251001"]["input_cost_api"] == pytest.approx(1.0)
    assert by_id["claude-haiku-4-5-20251001"]["output_cost_api"] == pytest.approx(5.0)
    assert by_id["claude-sonnet-4-6"]["input_cost_api"] == pytest.approx(3.0)
    assert by_id["claude-sonnet-4-6"]["output_cost_api"] == pytest.approx(15.0)
    assert by_id["claude-opus-4-8"]["input_cost_api"] == pytest.approx(5.0)
    assert by_id["claude-opus-4-8"]["output_cost_api"] == pytest.approx(25.0)
    assert by_id["claude-fable-5"]["input_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-fable-5"]["output_cost_api"] == pytest.approx(50.0)
    # Retired models are dropped from the fallback (2026-12-23)
    assert "claude-opus-4-1-20250805" not in by_id
    assert "claude-sonnet-4-5-20250929" not in by_id
    # Mythos 5 (added 2026-06-09, not in older snapshots of the fallback)
    assert by_id["claude-mythos-5"]["input_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-mythos-5"]["output_cost_api"] == pytest.approx(50.0)


# -- _parse_anthropic_markdown / live .md endpoint ----------------------------


# Minimal but representative slice of platform.claude.com/docs/.../overview.md
# (2026-06-24). Contains all three table formats the parser must handle:
#   1. Fable 5 / Mythos 5:  pricing="$X / $Y per MTok (input / output)"
#   2. Latest:              pricing="\$X / input MTok<br/>\$Y / output MTok"
#   3. Legacy:              pricing="\$X / input MTok<br/>\$Y / output MTok"
_SAMPLE_OVERVIEW_MD = """# Models overview

### Claude Fable 5 and Claude Mythos 5

| Feature | Claude Fable 5 | Claude Mythos 5 |
|:--------|:-------------|:-------------|
| **Claude API ID** | `claude-fable-5` | `claude-mythos-5` |
| **Pricing** | $10 / $50 per MTok (input / output) | $10 / $50 per MTok (input / output) |
| **Context window** | <Tooltip>1M tokens</Tooltip> | <Tooltip>1M tokens</Tooltip> |

### Latest models comparison

| Feature | Claude Opus 4.8 | Claude Sonnet 4.6 | Claude Haiku 4.5 |
|:--------|:-------------|:------------------|:-----------------|
| **Claude API ID** | claude-opus-4-8 | claude-sonnet-4-6 | claude-haiku-4-5-20251001 |
| **Claude API alias** | claude-opus-4-8 | claude-sonnet-4-6 | claude-haiku-4-5 |
| **Pricing** | \\$5 / input MTok<br/>\\$25 / output MTok | \\$3 / input MTok<br/>\\$15 / output MTok | \\$1 / input MTok<br/>\\$5 / output MTok |
| **Context window** | <Tooltip>1M tokens</Tooltip> | <Tooltip>1M tokens</Tooltip> | <Tooltip>200k tokens</Tooltip> |

<section title="Legacy models">

| Feature | Claude Opus 4.7 | Claude Opus 4.6 | Claude Sonnet 4.5 | Claude Opus 4.5 | Claude Opus 4.1 (deprecated) |
|:--------|:----------------|:----------------|:------------------|:----------------|:----------------|
| **Claude API ID** | claude-opus-4-7 | claude-opus-4-6 | claude-sonnet-4-5-20250929 | claude-opus-4-5-20251101 | claude-opus-4-1-20250805 |
| **Claude API alias** | claude-opus-4-7 | claude-opus-4-6 | claude-sonnet-4-5 | claude-opus-4-5 | claude-opus-4-1 |
| **Pricing** | \\$5 / input MTok<br/>\\$25 / output MTok | \\$5 / input MTok<br/>\\$25 / output MTok | \\$3 / input MTok<br/>\\$15 / output MTok | \\$5 / input MTok<br/>\\$25 / output MTok | \\$15 / input MTok<br/>\\$75 / output MTok |
| **Context window** | <Tooltip>1M tokens</Tooltip> | <Tooltip>1M tokens</Tooltip> | <Tooltip>200k tokens</Tooltip> | <Tooltip>200k tokens</Tooltip> | <Tooltip>200k tokens</Tooltip> |

<Warning>
Claude Opus 4.1 (`claude-opus-4-1-20250805`) is deprecated and will be retired on August 5, 2026.
</Warning>

</section>
"""


def test_parse_anthropic_markdown_extracts_all_three_tables():
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    ids = {m["id"] for m in models}
    # Fable/Mythos table (format B pricing)
    assert "claude-fable-5" in ids
    assert "claude-mythos-5" in ids
    # Latest table (format A pricing)
    assert "claude-opus-4-8" in ids
    assert "claude-sonnet-4-6" in ids
    assert "claude-haiku-4-5-20251001" in ids
    # Legacy table (format A pricing)
    assert "claude-opus-4-7" in ids
    assert "claude-opus-4-6" in ids
    assert "claude-sonnet-4-5-20250929" in ids
    assert "claude-opus-4-5-20251101" in ids
    assert "claude-opus-4-1-20250805" in ids


def test_parse_anthropic_markdown_format_a_pricing():
    """Format A: \\$X / input MTok<br/>\\$Y / output MTok (Latest + Legacy)."""
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    by_id = {m["id"]: m for m in models}

    assert by_id["claude-opus-4-8"]["input_cost_api"] == pytest.approx(5.0)
    assert by_id["claude-opus-4-8"]["output_cost_api"] == pytest.approx(25.0)
    assert by_id["claude-sonnet-4-6"]["input_cost_api"] == pytest.approx(3.0)
    assert by_id["claude-sonnet-4-6"]["output_cost_api"] == pytest.approx(15.0)
    assert by_id["claude-haiku-4-5-20251001"]["input_cost_api"] == pytest.approx(1.0)
    assert by_id["claude-haiku-4-5-20251001"]["output_cost_api"] == pytest.approx(5.0)
    assert by_id["claude-opus-4-1-20250805"]["input_cost_api"] == pytest.approx(15.0)
    assert by_id["claude-opus-4-1-20250805"]["output_cost_api"] == pytest.approx(75.0)


def test_parse_anthropic_markdown_format_b_pricing():
    """Format B: $X / $Y per MTok (input / output) (Fable/Mythos table)."""
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    by_id = {m["id"]: m for m in models}

    assert by_id["claude-fable-5"]["input_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-fable-5"]["output_cost_api"] == pytest.approx(50.0)
    assert by_id["claude-mythos-5"]["input_cost_api"] == pytest.approx(10.0)
    assert by_id["claude-mythos-5"]["output_cost_api"] == pytest.approx(50.0)


def test_parse_anthropic_markdown_context_window_units():
    """Context window is parsed with k/M unit multipliers."""
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    by_id = {m["id"]: m for m in models}

    # 1M tokens → 1_000_000
    assert by_id["claude-opus-4-8"]["context_length"] == 1_000_000
    assert by_id["claude-sonnet-4-6"]["context_length"] == 1_000_000
    assert by_id["claude-fable-5"]["context_length"] == 1_000_000
    # 200k tokens → 200_000
    assert by_id["claude-haiku-4-5-20251001"]["context_length"] == 200_000
    assert by_id["claude-opus-4-1-20250805"]["context_length"] == 200_000


def test_parse_anthropic_markdown_creates_alias_entries():
    """Each model with a non-empty alias gets an additional '(alias)' entry."""
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    by_id = {m["id"]: m for m in models}

    # Aliases that differ from the canonical id
    assert "claude-haiku-4-5" in by_id
    assert "claude-sonnet-4-5" in by_id
    assert "claude-opus-4-5" in by_id
    assert "claude-opus-4-1" in by_id
    # Aliases identical to canonical id are NOT emitted a second time
    assert sum(1 for m in models if m["id"] == "claude-opus-4-8") == 1
    # Aliases share the canonical entry's pricing
    assert by_id["claude-haiku-4-5"]["input_cost_api"] == pytest.approx(1.0)
    assert by_id["claude-haiku-4-5"]["output_cost_api"] == pytest.approx(5.0)
    # Alias names are prefixed '(alias) '
    assert by_id["claude-haiku-4-5"]["name"].startswith("(alias) ")


def test_parse_anthropic_markdown_marks_deprecated_models():
    models = _parse_anthropic_markdown(_SAMPLE_OVERVIEW_MD)
    by_id = {m["id"]: m for m in models}

    # Date suffix on canonical id is used as the retirement date
    assert "deprecated, retires 2026-08-05" in by_id["claude-opus-4-1-20250805"]["name"]
    # Alias for a deprecated model carries the same suffix
    assert "deprecated, retires 2026-08-05" in by_id["claude-opus-4-1"]["name"]


def test_parse_anthropic_markdown_returns_empty_for_spa_shell():
    """The HTML overview page (SPA shell) has no pipe tables — empty result."""
    spa_shell = (
        "<!doctype html><html><body>"
        "<div id='__next'></div>"
        "<p>Loading Claude platform…</p>"
        "</body></html>"
    )
    assert _parse_anthropic_markdown(spa_shell) == []


def test_parse_anthropic_markdown_ignores_non_claude_columns():
    """A table without a 'Claude API ID' row is skipped (e.g. unrelated GFM table)."""
    unrelated = (
        "| Feature | A | B |\n"
        "|:--------|:-|:-|\n"
        "| **Note** | x | y |\n"
    )
    assert _parse_anthropic_markdown(unrelated) == []


def test_fetch_anthropic_models_uses_live_markdown_endpoint():
    """fetch_anthropic_models hits the .md endpoint and parses the response."""
    cm = _make_text_urlopen_mock(_SAMPLE_OVERVIEW_MD)

    with patch("urllib.request.urlopen", return_value=cm) as mocked:
        models = fetch_anthropic_models()

    # Endpoint is the .md variant
    from scripts.lib.model_discovery import ANTHROPIC_DOCS_URL
    assert ANTHROPIC_DOCS_URL.endswith("/overview.md")
    assert mocked.called
    args, _ = mocked.call_args
    assert args[0].full_url == ANTHROPIC_DOCS_URL
    # All tables represented in the sample are surfaced
    ids = {m["id"] for m in models}
    assert "claude-fable-5" in ids
    assert "claude-mythos-5" in ids
    assert "claude-opus-4-8" in ids
    assert "claude-haiku-4-5" in ids
    assert "claude-opus-4-1-20250805" in ids


def test_fetch_anthropic_models_falls_back_on_network_error():
    """When the live fetch raises (e.g. offline), the curated list is served."""
    with patch("urllib.request.urlopen", side_effect=OSError("network down")):
        models = fetch_anthropic_models()
    assert len(models) > 0
    assert all(m["provider"] == "anthropic" for m in models)
    # Must contain canonical entries from the fallback
    ids = {m["id"] for m in models}
    assert "claude-opus-4-8" in ids
    assert "claude-fable-5" in ids


def test_fetch_anthropic_models_falls_back_on_non_markdown_response():
    """If the live response is HTML (SPA shell slipped through), fall back."""
    spa_shell = "<html><body><div id='__next'></div></body></html>"
    with patch(
        "urllib.request.urlopen",
        return_value=_make_text_urlopen_mock(
            spa_shell, content_type="text/html; charset=utf-8"
        ),
    ):
        models = fetch_anthropic_models()

    assert len(models) > 0
    assert "claude-opus-4-8" in {m["id"] for m in models}


# -- Catalog layer (#1609, IC-4/AC6) -----------------------------------------

PROVIDERS_DOC_WITH_CATALOG = """\
model-catalog:
  http-timeout: 5.0
  total-budget: 8.0
  adapters:
    opencode-runtime:
      type: runtime
      command: opencode
    commandcode:
      type: provider-api
      url: "https://example.invalid/provider/v1/models?view=client"
      namespace: commandcode
      format: opencode-provider-v1
providers:
  Claude:
    modelsdev-slug: anthropic
    catalog-sources: [modelsdev]
  Opencode:
    modelsdev-slug: opencode-go
    catalog-sources: [modelsdev, "runtime:opencode-runtime", "provider-api:commandcode"]
    catalog-namespaces: [opencode-go, commandcode]
    catalog-write-target: providers-models
    settings_file: opencode.json
    mcp-config:
      committed-file: opencode.json
"""

NO_CATALOG_DOC = """\
providers:
  Claude:
    modelsdev-slug: anthropic
    catalog-sources: [modelsdev]
"""


def _write_providers_doc(tmp_path: Path, text: str = PROVIDERS_DOC_WITH_CATALOG) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "ai-providers.yaml").write_text(text, encoding="utf-8")


def _catalog_entry(raw_id: str, provider: str, name: str | None = None) -> CatalogEntry:
    return CatalogEntry(
        id=f"{provider}/{raw_id}",
        raw_id=raw_id,
        name=name or raw_id,
        provider=provider,
    )


def _provider_catalog(models, provider: str = "Opencode") -> ProviderCatalog:
    return ProviderCatalog(
        provider=provider,
        source="runtime",
        sources=["runtime"],
        models=list(models),
        fetched_at="2026-12-17T00:00:00+00:00",
        stale=False,
        error=None,
        static_only=False,
        live=True,
        registry_live=True,
        catalog_version="0123456789ab",
        source_status=[],
    )


def _patch_empty_fetchers(monkeypatch):
    empty = lambda blacklist=None, timeout=None: []  # noqa: E731
    monkeypatch.setattr("scripts.lib.model_discovery.fetch_anthropic_models", empty)
    monkeypatch.setattr("scripts.lib.model_discovery.fetch_openrouter_models", empty)
    monkeypatch.setattr("scripts.lib.model_discovery.fetch_opencode_go_models", empty)


def test_discover_models_catalog_context_is_discovery_scoped(tmp_path, monkeypatch):
    """IC-4/RVW2-02: no registry, no modelsdev, no resolver, no loader."""
    _write_providers_doc(tmp_path)
    _patch_empty_fetchers(monkeypatch)
    captured = {}

    def fake_get_all_catalogs(ctx, providers=None):
        captured["ctx"] = ctx
        captured["providers"] = list(providers or [])
        return [_provider_catalog([_catalog_entry("claude-opus-4.9", "commandcode")])]

    monkeypatch.setattr(
        "scripts.lib.model_discovery.get_all_catalogs", fake_get_all_catalogs
    )

    discover_models(_project_root=str(tmp_path))

    ctx = captured["ctx"]
    # Master run: the host-local runtime probe is excluded as well.
    assert ctx.exclude_sources == frozenset({"registry", "modelsdev", "runtime"})
    assert ctx.modelsdev_loader is None
    assert ctx.resolve_registry_id is None
    assert ctx.timeout == 5.0
    # Only the registry_live provider (Opencode) is queried.
    assert captured["providers"] == ["Opencode"]


def test_discover_models_appends_catalog_ids_additively(tmp_path, monkeypatch):
    _write_providers_doc(tmp_path)
    legacy_anthropic = {
        "id": "claude-fable-5-1",
        "name": "Claude Fable 5.1",
        "provider": "anthropic",
        "input_cost_api": 10.0,
        "output_cost_api": 50.0,
        "tier": "Standard",
    }
    legacy_go = {
        "id": "opencode-go/kimi-k2.6",
        "name": "Kimi Legacy",
        "provider": "opencode-go",
        "input_cost_api": 0.0,
        "output_cost_api": 0.0,
        "tier": "Standard",
    }
    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_anthropic_models",
        lambda blacklist=None, timeout=None: [dict(legacy_anthropic)],
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_openrouter_models",
        lambda blacklist=None, timeout=None: [],
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_opencode_go_models",
        lambda blacklist=None, timeout=None: [dict(legacy_go)],
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.get_all_catalogs",
        lambda ctx, providers=None: [
            _provider_catalog(
                [
                    _catalog_entry("claude-opus-4.9", "commandcode"),
                    _catalog_entry("kimi-k2.6", "opencode-go", name="Kimi Catalog"),
                ]
            )
        ],
    )

    registry = discover_models(_project_root=str(tmp_path))
    models = registry["models"]
    ids = [m["id"] for m in models]

    assert "commandcode/claude-opus-4.9" in ids
    # Exact-id dedupe: the legacy occurrence wins verbatim.
    occurrences = [m for m in models if m["id"] == "opencode-go/kimi-k2.6"]
    assert len(occurrences) == 1
    assert occurrences[0]["name"] == "Kimi Legacy"
    # No extra provider prefix, existing ids stay verbatim.
    assert "claude-fable-5-1" in ids
    assert all(not mid.startswith("Opencode/") for mid in ids)
    catalog_model = next(m for m in models if m["id"] == "commandcode/claude-opus-4.9")
    assert catalog_model["provider"] == "commandcode"


def test_discover_models_forwards_catalog_timeout_to_fetchers(tmp_path, monkeypatch):
    _write_providers_doc(tmp_path)
    seen: list[tuple[str, float]] = []

    def recorder(name):
        def fetch(blacklist=None, *, timeout=None):
            seen.append((name, timeout))
            return []

        return fetch

    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_anthropic_models", recorder("anthropic")
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_openrouter_models", recorder("openrouter")
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.fetch_opencode_go_models", recorder("opencode-go")
    )
    monkeypatch.setattr(
        "scripts.lib.model_discovery.get_all_catalogs",
        lambda ctx, providers=None: [],
    )

    discover_models(_project_root=str(tmp_path))

    assert dict(seen) == {"anthropic": 5.0, "openrouter": 5.0, "opencode-go": 5.0}


def test_discover_models_hot_write_requires_project_opt_in(tmp_path, monkeypatch):
    from scripts.lib import opencode_model_catalog as omc

    _write_providers_doc(tmp_path)
    (tmp_path / "opencode.json").write_text(
        json.dumps(
            {
                "providers": {
                    "commandcode": {"models": {}},
                    "opencode-go": {"models": {}},
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    _patch_empty_fetchers(monkeypatch)
    monkeypatch.setattr(
        "scripts.lib.model_discovery.get_all_catalogs",
        lambda ctx, providers=None: [
            _provider_catalog([_catalog_entry("claude-opus-4.9", "commandcode")])
        ],
    )
    calls: list[tuple] = []
    monkeypatch.setattr(
        omc,
        "hotload_provider_models",
        lambda *args, **kwargs: calls.append((args, kwargs))
        or omc.HotloadResult(enabled=True, provider=args[1]),
    )

    discover_models(_project_root=str(tmp_path))
    assert calls == [], "no hot-write without the project opt-in"

    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "project.yaml").write_text(
        "model-catalog-hotload: true\n", encoding="utf-8"
    )

    discover_models(_project_root=str(tmp_path))

    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[0] == tmp_path
    assert args[1] == "Opencode"
    assert kwargs["project_config"]["model-catalog-hotload"] is True


# -- source-config driven discovery (model-catalog, PR2 Wave 3) ---------------


def _patch_empty_fetchers_for_sources(monkeypatch):
    """Patch legacy fetchers to empty; return call counters."""
    calls = {"anthropic": 0, "openrouter": 0, "opencode_go": 0}

    def _mk(name):
        def _f(blacklist=None, *, timeout=None):
            calls[name] += 1
            return []
        return _f

    monkeypatch.setattr("scripts.lib.model_discovery.fetch_anthropic_models", _mk("anthropic"))
    monkeypatch.setattr("scripts.lib.model_discovery.fetch_openrouter_models", _mk("openrouter"))
    monkeypatch.setattr("scripts.lib.model_discovery.fetch_opencode_go_models", _mk("opencode_go"))
    return calls


def test_discover_models_disabled_source_not_queried(tmp_path, monkeypatch):
    calls = _patch_empty_fetchers_for_sources(monkeypatch)
    monkeypatch.setattr("scripts.lib.model_discovery.get_all_catalogs", lambda ctx, providers=None: [])

    # Disable openrouter-anthropic explicitly; keep others enabled by default.
    project_config = {
        "model-catalog": {
            "source_overrides": {
                "openrouter-anthropic": {"enabled": False},
            }
        }
    }

    discover_models(_project_root=str(tmp_path), project_config=project_config)

    assert calls["openrouter"] == 0
    assert calls["anthropic"] == 1
    assert calls["opencode_go"] == 1


def test_discover_models_enabled_commandcode_source_merged(tmp_path, monkeypatch):
    calls = _patch_empty_fetchers_for_sources(monkeypatch)
    monkeypatch.setattr("scripts.lib.model_discovery.get_all_catalogs", lambda ctx, providers=None: [])

    payload = {
        "providers": {
            "commandcode": {
                "id": "commandcode",
                "models": {
                    "claude-opus-4.9": {
                        "id": "claude-opus-4.9",
                        "name": "Claude Opus 4.9",
                        "status": "active",
                        "limit": {"context": 200000},
                    }
                },
            }
        }
    }
    monkeypatch.setattr(
        "scripts.lib.fleet_client.modelsdev_loader",
        lambda force=False, *, timeout=0: payload,
    )

    project_config = {
        "model-catalog": {
            "enabled_sources": [
                "opencode-go",
                "anthropic",
                "openrouter-anthropic",
                "commandcode",
            ]
        }
    }

    registry = discover_models(_project_root=str(tmp_path), project_config=project_config)
    ids = [m["id"] for m in registry["models"]]
    assert "commandcode/claude-opus-4.9" in ids
    m = next(x for x in registry["models"] if x["id"] == "commandcode/claude-opus-4.9")
    assert m["provider"] == "commandcode"
    assert m["context_length"] == 200000


def test_discover_models_include_deprecated_default_false_for_modelsdev_source(tmp_path, monkeypatch):
    calls = _patch_empty_fetchers_for_sources(monkeypatch)
    monkeypatch.setattr("scripts.lib.model_discovery.get_all_catalogs", lambda ctx, providers=None: [])

    payload = {
        "providers": {
            "commandcode": {
                "id": "commandcode",
                "models": {
                    "fresh-model": {"id": "fresh-model", "name": "Fresh", "status": "active"},
                    "old-model": {"id": "old-model", "name": "Old", "status": "deprecated"},
                },
            }
        }
    }
    monkeypatch.setattr(
        "scripts.lib.fleet_client.modelsdev_loader",
        lambda force=False, *, timeout=0: payload,
    )

    # Default: include_deprecated is false.
    project_config = {
        "model-catalog": {
            "enabled_sources": ["commandcode"],
            "source_overrides": {},
        }
    }
    registry = discover_models(_project_root=str(tmp_path), project_config=project_config)
    ids = [m["id"] for m in registry["models"]]
    assert "commandcode/fresh-model" in ids
    assert "commandcode/old-model" not in ids

    # Explicit include_deprecated true keeps deprecated.
    project_config_true = {
        "model-catalog": {
            "include_deprecated": True,
            "enabled_sources": ["commandcode"],
        }
    }
    registry2 = discover_models(_project_root=str(tmp_path), project_config=project_config_true)
    ids2 = [m["id"] for m in registry2["models"]]
    assert "commandcode/fresh-model" in ids2
    assert "commandcode/old-model" in ids2


def test_discover_models_legacy_project_without_model_catalog_unchanged(tmp_path, monkeypatch):
    calls = _patch_empty_fetchers_for_sources(monkeypatch)
    monkeypatch.setattr("scripts.lib.model_discovery.get_all_catalogs", lambda ctx, providers=None: [])

    modelsdev_calls = {"count": 0}

    def fake_loader(force=False, *, timeout=0):
        modelsdev_calls["count"] += 1
        return {"providers": {}}

    monkeypatch.setattr("scripts.lib.fleet_client.modelsdev_loader", fake_loader)

    # Legacy project config: no model-catalog block.
    registry = discover_models(_project_root=str(tmp_path), project_config={})

    assert isinstance(registry, dict)
    assert "models" in registry
    # Default enabled discovery adapters still queried.
    assert calls["anthropic"] == 1
    assert calls["openrouter"] == 1
    assert calls["opencode_go"] == 1
    # commandcode is disabled by default -> no models.dev source fetch.
    assert modelsdev_calls["count"] == 0
