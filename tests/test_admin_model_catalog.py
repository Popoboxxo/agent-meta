"""Tests for the admin-server model catalog layer (#1609, T4).

Covers AC1 (route + field contract + 400), AC2 (both caches, force, SDK
counter-check), AC3 (suggestions union, resolver equivalence F9), AC4-Response
(``hotload`` incl. ``error``), AC6 (``static_only``/``live``/``error`` per
provider) and AC8 (admin route compatibility, network-free fixtures).

All tests are network-free: the models.dev loaders are patched on
``ModelsService``, the provider-API HTTP call and the runtime probe on
``lib.provider_catalog``, and the OpenCode CLI probe on
``lib.opencode_model_catalog``.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from unittest import mock

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
if str(_PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))

from lib import opencode_model_catalog as omc  # noqa: E402
from lib import provider_catalog as pc  # noqa: E402
from lib.errors import SyncError  # noqa: E402
from lib.opencode_model_catalog import RuntimeProbeResult  # noqa: E402
from lib.provider_catalog import resolve_registry_model_id  # noqa: E402

_MODELS_DEV_CACHE_ATTRS = ("_models_dev_cache", "_models_dev_cache_ts", "_models_dev_error")


def _load_admin_server():
    """Load ``admin-server.py`` under a test-private module name."""
    spec = importlib.util.spec_from_file_location(
        "admin_server_model_catalog", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_model_catalog"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


# --------------------------------------------------------------------------- #
# Fixtures                                                                    #
# --------------------------------------------------------------------------- #

REGISTRY_MODELS = [
    {"id": "opencode-go/glm-5", "name": "GLM 5", "provider": "opencode-go",
     "input_cost_api": 0.0, "output_cost_api": 0.0},
    {"id": "opencode-go/kimi-k3", "name": "Kimi K3", "provider": "opencode-go",
     "input_cost_api": 0.0, "output_cost_api": 0.0},
    {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6", "provider": "anthropic",
     "input_cost_api": 3.0, "output_cost_api": 15.0},
    {"id": "claude-opus-5", "name": "Claude Opus 5", "provider": "anthropic",
     "input_cost_api": 5.0, "output_cost_api": 25.0},
    {"id": "anthropic/claude-opus-4.8-fast", "name": "Claude Opus 4.8 Fast",
     "provider": "anthropic", "input_cost_api": 5.0, "output_cost_api": 25.0},
]

PROVIDERS_DOCUMENT = {
    "providers": {
        "Claude": {
            "modelsdev-slug": "anthropic",
            "catalog-sources": ["modelsdev"],
            "catalog-namespaces": ["anthropic"],
            "model-tiers": {"balanced": "claude-sonnet-4-6"},
        },
        "Gemini": {
            "modelsdev-slug": "google",
            "catalog-sources": ["modelsdev"],
            "catalog-namespaces": ["google"],
        },
        "Copilot": {
            "modelsdev-slug": "github-copilot",
            "catalog-sources": ["modelsdev"],
            "catalog-namespaces": ["github-copilot"],
        },
        "Opencode": {
            "modelsdev-slug": "opencode-go",
            "catalog-sources": [
                "modelsdev",
                "runtime:opencode-runtime",
                "provider-api:commandcode",
            ],
            "catalog-namespaces": ["opencode-go", "commandcode"],
            "catalog-write-target": "providers-models",
            "mcp-config": {"committed-file": "opencode.json"},
        },
        # AC1 static case (a): six curated ids, no live source -> error None.
        "KimiCode": {
            "catalog-sources": ["static"],
            "catalog-namespaces": [],
            "model-catalog": [
                "kimi-k2.6", "kimi-k2.5", "kimi-k1.5",
                "kimi-dev-72b", "kimi-latest", "kimi-thinking",
            ],
        },
        # AC1 static case (b): empty catalog -> "static: empty catalog".
        "Continue": {"catalog-sources": ["static"], "catalog-namespaces": [], "model-tiers": {}},
    },
    "model-catalog": {
        "http-timeout": 5.0,
        "total-budget": 8.0,
        "adapters": {
            "opencode-runtime": {"type": "runtime", "command": "opencode"},
            "commandcode": {
                "type": "provider-api",
                "url": "https://api.commandcode.test/provider/v1/models?view=client",
                "namespace": "commandcode",
                "format": "opencode-provider-v1",
            },
        },
    },
}

MODELSDEV_PAYLOAD = {
    "source": "api",
    "generated_at": "2026-12-17T00:00:00+00:00",
    "providers": {
        "opencode-go": {
            "models": {
                "kimi-k2.6": {
                    "id": "kimi-k2.6",
                    "name": "Kimi K2.6",
                    "limit": {"context": 200000, "output": 32000},
                    "cost": {"input": 0.5, "output": 1.5},
                    "minimumPlan": "go",
                },
                "hidden-model": {"id": "hidden-model", "name": "Hidden", "hidden": True},
                "old-model": {"id": "old-model", "name": "Old", "deprecated": True},
            }
        },
        "anthropic": {
            "models": {"claude-sonnet-4-6": {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6"}}
        },
        "google": {"models": {"gemini-3.1-pro-low": {"id": "gemini-3.1-pro-low", "name": "Gemini 3.1 Pro"}}},
        "github-copilot": {"models": {"gpt-5": {"id": "gpt-5", "name": "GPT-5"}}},
    },
    "models": {},
}

COMMANDCODE_PAYLOAD = {
    "models": [
        {
            "id": "claude-opus-4.9",
            "display": {"label": "Claude Opus 4.9"},
            "context_length": 200000,
            "pricing": {"input": 3.0, "output": 15.0},
            "minimumPlan": "max",
        },
        {"id": "agent.v2:beta", "display": {"label": "Agent V2 Beta"}},
        {"id": "internal-hidden", "display": {"label": "Hidden"}, "hidden": True},
        {"id": "legacy-model", "display": {"label": "Legacy"}, "deprecated": True},
    ]
}

RUNTIME_MODELS = [("opencode-go", "kimi-runtime")]

OPCODE_JSON_DOCUMENT = {
    "providers": {
        "commandcode": {"models": {}},
        "opencode-go": {"models": {}},
        "other": {"models": {"x": {"name": "X"}}},
    }
}


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_root(
    tmp_path: Path,
    *,
    document: dict | None = None,
    registry: list[dict] | None = None,
    project: dict | None = None,
    opencode_json: dict | None = None,
) -> Path:
    """Build a super-admin fixture root with the catalog registry and settings."""
    root = tmp_path
    _write_text(
        root / "config" / "ai-providers.yaml",
        yaml.dump(document if document is not None else PROVIDERS_DOCUMENT, sort_keys=False),
    )
    _write_text(
        root / "config" / "generated" / "model-registry.json",
        json.dumps({"models": registry if registry is not None else REGISTRY_MODELS}),
    )
    (root / "agents" / "1-generic").mkdir(parents=True, exist_ok=True)
    if project is not None:
        _write_text(root / ".meta-config" / "project.yaml", yaml.dump(project, sort_keys=False))
    if opencode_json is not None:
        _write_text(
            root / "opencode.json",
            json.dumps(opencode_json, indent=2, ensure_ascii=False) + "\n",
        )
    return root


def _make_handler(root: Path, path: str = "/api/model-catalog"):
    """Bare handler wired to the fixture root with a captured ``_send_json``."""
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )
    captured: dict = {}
    handler._send_json = lambda payload, status=200, **kwargs: captured.update(
        payload=payload, status=status
    )
    handler.path = path
    return handler, captured


def _reset_models_dev_state() -> None:
    for attr in _MODELS_DEV_CACHE_ATTRS:
        if hasattr(admin_server.AdminRequestHandler, attr):
            delattr(admin_server.AdminRequestHandler, attr)


@pytest.fixture(autouse=True)
def catalog_isolation(monkeypatch):
    """Network-free seams + cache isolation for every test."""
    pc.clear_cache()
    _reset_models_dev_state()
    monkeypatch.setattr(
        pc,
        "_runtime_probe",
        lambda *args, **kwargs: RuntimeProbeResult(models=list(RUNTIME_MODELS), origin="cli"),
    )
    monkeypatch.setattr(pc, "_http_get_json", lambda url, timeout: COMMANDCODE_PAYLOAD)
    # The writer's own runtime probe must never touch a real `opencode` CLI.
    monkeypatch.setattr(omc.shutil, "which", lambda _name: None)
    api = mock.Mock(return_value=MODELSDEV_PAYLOAD)
    sdk = mock.Mock(return_value=None)
    monkeypatch.setattr(admin_server.ModelsService, "_load_from_models_dev_api", api)
    monkeypatch.setattr(admin_server.ModelsService, "_load_from_sdk_snapshot", sdk)
    yield SimpleNamespace(api=api, sdk=sdk)
    pc.clear_cache()
    _reset_models_dev_state()
    admin_server.AdminRequestHandler.config_manager = None  # type: ignore[assignment]


# --------------------------------------------------------------------------- #
# AC1 — GET /api/model-catalog                                                #
# --------------------------------------------------------------------------- #


def _catalog_rows(captured: dict) -> dict[str, dict]:
    return {row["provider"]: row for row in captured["payload"]["providers"]}


def test_get_model_catalog_envelope_and_field_contract(tmp_path):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root)

    handler._handle_get_model_catalog()

    assert captured["status"] == 200
    payload = captured["payload"]
    assert set(payload) == {"generated_at", "providers"}
    required = {
        "provider", "source", "sources", "models", "fetched_at", "stale",
        "static_only", "live", "registry_live", "catalog_version", "source_status",
    }
    for row in payload["providers"]:
        assert required <= set(row)
        assert row["source"] == row["sources"][0]

    rows = _catalog_rows(captured)
    opencode = rows["Opencode"]
    assert opencode["sources"] == ["modelsdev", "runtime", "provider-api"]
    assert opencode["source"] == "modelsdev"
    assert opencode["live"] is True
    assert opencode["registry_live"] is True
    assert opencode["static_only"] is False
    ids = {model["id"] for model in opencode["models"]}
    assert "opencode-go/kimi-k2.6" in ids          # modelsdev, namespaced
    assert "opencode-go/kimi-runtime" in ids       # runtime probe (additive)
    assert "commandcode/claude-opus-4.9" in ids    # provider-api
    assert "opencode-go/hidden-model" not in ids   # hidden filtered
    assert "opencode-go/old-model" not in ids      # deprecated filtered
    assert [status["source"] for status in opencode["source_status"]] == [
        "modelsdev", "runtime", "provider-api"
    ]


def test_get_model_catalog_static_cases(tmp_path):
    """AC1 split: curated static rows carry no error, an empty one explains itself."""
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root)

    handler._handle_get_model_catalog()

    rows = _catalog_rows(captured)
    kimi = rows["KimiCode"]
    assert kimi["sources"] == ["static"]
    assert kimi["source"] == "static"
    assert kimi["static_only"] is True
    assert len(kimi["models"]) == 6
    assert kimi["error"] is None

    continue_row = rows["Continue"]
    assert continue_row["models"] == []
    assert continue_row["static_only"] is True
    assert continue_row["error"] == "static: empty catalog"


def test_get_model_catalog_filters_provider(tmp_path):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog?provider=Opencode")

    handler._handle_get_model_catalog()

    assert captured["status"] == 200
    assert [row["provider"] for row in captured["payload"]["providers"]] == ["Opencode"]


def test_get_model_catalog_unknown_provider_is_400(tmp_path):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog?provider=Nope")

    handler._handle_get_model_catalog()

    assert captured["status"] == 400
    assert captured["payload"] == {"error": "unknown provider: Nope"}


def test_post_model_catalog_refresh_unknown_provider_is_400(tmp_path):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Nope")

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 400
    assert captured["payload"] == {"error": "unknown provider: Nope"}


def test_catalog_routes_are_registered():
    routes = admin_server.AdminRequestHandler
    assert routes._GET_EXACT_ROUTES["/api/model-catalog"] == "_handle_get_model_catalog"
    assert (
        routes._POST_EXACT_ROUTES["/api/model-catalog/refresh"]
        == "_handle_post_model_catalog_refresh"
    )


# --------------------------------------------------------------------------- #
# AC6 — honest coverage in the API                                            #
# --------------------------------------------------------------------------- #


def test_get_model_catalog_reports_live_and_static_only_per_provider(tmp_path):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root)

    handler._handle_get_model_catalog()

    rows = _catalog_rows(captured)
    assert rows["Claude"]["live"] is True
    assert rows["Claude"]["static_only"] is False
    assert rows["KimiCode"]["static_only"] is True
    assert rows["KimiCode"]["live"] is False
    assert rows["Continue"]["error"] == "static: empty catalog"


# --------------------------------------------------------------------------- #
# AC2 — refresh invalidates both caches and forces the API loader             #
# --------------------------------------------------------------------------- #


def test_refresh_clears_both_caches_and_forces_api(tmp_path, catalog_isolation, monkeypatch):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")
    handler_cls = admin_server.AdminRequestHandler

    # Seed the class-level models.dev cache ("sdk") and the provider catalog
    # cache for (Opencode, modelsdev).
    handler_cls._models_dev_cache = {"source": "sdk", "providers": {}, "models": {}}
    handler_cls._models_dev_cache_ts = time.time()
    stale_entry = pc._CacheEntry(models=[], ok=True, fetched_at="stale", ts=time.time(), error=None)
    pc._cache_put(("Opencode", "modelsdev"), stale_entry)

    force_calls: list[bool] = []
    original_fetch = pc.ModelsDevAdapter.fetch

    def spy_fetch(self_, provider, ctx, *, force=False):
        force_calls.append(force)
        return original_fetch(self_, provider, ctx, force=force)

    monkeypatch.setattr(pc.ModelsDevAdapter, "fetch", spy_fetch)

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    assert catalog_isolation.api.call_count == 1
    assert catalog_isolation.sdk.call_count == 0
    assert force_calls and all(force_calls)
    # Timeout passthrough: the catalog http-timeout reaches the API loader.
    assert catalog_isolation.api.call_args.kwargs["timeout"] == 5.0
    # F3: the forced live payload is mirrored into the class cache, replacing
    # the seeded SDK snapshot, so `GET /api/models-dev` serves it without a
    # second network call.
    assert handler_cls._models_dev_cache["source"] == "api"
    dev_handler, dev_captured = _make_handler(root, "/api/models-dev")
    dev_handler._handle_get_models_dev()
    assert dev_captured["payload"]["source"] == "api"
    assert catalog_isolation.api.call_count == 1

    row = captured["payload"]["providers"][0]
    assert row["provider"] == "Opencode"
    assert row["source"] == "modelsdev"
    assert row["sources"] == ["modelsdev", "runtime", "provider-api"]
    assert row["count"] >= 3
    assert row["catalog_version"]
    assert pc._cache_get(("Opencode", "modelsdev")) is not stale_entry


def test_refresh_reports_provider_adapter_failure_as_200(tmp_path, catalog_isolation):
    root = _make_root(tmp_path, project={"model-catalog-hotload": False})
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")
    catalog_isolation.api.return_value = {
        "source": "error", "error": "models.dev fetch failed: boom", "providers": {}, "models": {}
    }

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    row = captured["payload"]["providers"][0]
    assert row["source"] == "modelsdev"
    assert "modelsdev:" in row["error"]
    # Runtime/provider-api models stay visible (partial failure, AC8).
    assert row["count"] >= 2


def test_models_dev_refresh_keeps_response_and_clears_both_caches(
    tmp_path, catalog_isolation
):
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/models-dev/refresh")
    handler_cls = admin_server.AdminRequestHandler
    handler_cls._models_dev_cache = {"source": "sdk", "providers": {}, "models": {}}
    handler_cls._models_dev_cache_ts = time.time()
    pc._cache_put(
        ("Claude", "modelsdev"),
        pc._CacheEntry(models=[], ok=True, fetched_at="stale", ts=time.time(), error=None),
    )

    handler._handle_post_models_dev_refresh()

    payload = captured["payload"]
    assert payload["source"] == "api"
    assert "providers" in payload and "models" in payload
    assert catalog_isolation.api.call_count == 1
    assert pc._cache_get(("Claude", "modelsdev")) is None


def test_get_model_catalog_still_prefers_sdk_snapshot(tmp_path, catalog_isolation):
    """Counter-check (AC2): the non-force path keeps SDK primary, API fallback."""
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog?provider=Opencode")
    catalog_isolation.sdk.return_value = MODELSDEV_PAYLOAD

    handler._handle_get_model_catalog()

    assert captured["status"] == 200
    assert catalog_isolation.sdk.call_count == 1
    assert catalog_isolation.api.call_count == 0


# --------------------------------------------------------------------------- #
# AC3 — suggestions union incl. runtime/provider-api, registry fallback       #
# --------------------------------------------------------------------------- #


def test_suggestions_union_includes_runtime_and_provider_api(tmp_path):
    root = _make_root(
        tmp_path, project={"model-source-preference": {"Opencode": "modelsdev"}}
    )
    handler, captured = _make_handler(root, "/api/model-suggestions?provider=Opencode")

    handler._handle_get_model_suggestions()

    payload = captured["payload"]
    assert payload["source"] == "modelsdev"
    assert payload["catalog"] == {
        "source": "modelsdev",
        "sources": ["modelsdev", "runtime", "provider-api"],
        "stale": False,
    }
    by_id = {model["id"]: model for model in payload["models"]}
    assert by_id["opencode-go/kimi-k2.6"]["minimum_plan"] == "go"
    assert by_id["opencode-go/kimi-k2.6"]["context_length"] == 200000
    assert by_id["opencode-go/kimi-runtime"]["provider"] == "opencode-go"
    assert by_id["commandcode/claude-opus-4.9"]["provider"] == "commandcode"
    assert by_id["commandcode/claude-opus-4.9"]["minimum_plan"] == "max"
    assert "commandcode/agent.v2:beta" in by_id
    assert "opencode-go/hidden-model" not in by_id
    assert "opencode-go/old-model" not in by_id
    assert "commandcode/internal-hidden" not in by_id
    assert "commandcode/legacy-model" not in by_id


def test_suggestions_empty_catalog_falls_back_to_registry(tmp_path, catalog_isolation):
    root = _make_root(tmp_path, project={"model-source-preference": {"Claude": "modelsdev"}})
    handler, captured = _make_handler(root, "/api/model-suggestions?provider=Claude")
    catalog_isolation.api.return_value = {
        "source": "error", "error": "models.dev fetch failed: boom", "providers": {}, "models": {}
    }

    handler._handle_get_model_suggestions()

    payload = captured["payload"]
    assert payload["source"] == "registry"
    ids = [model["id"] for model in payload["models"]]
    assert "claude-sonnet-4-6" in ids
    assert all(model["provider"] == "anthropic" for model in payload["models"])
    assert payload["catalog"]["sources"] == ["modelsdev"]
    assert payload["catalog"]["error"].startswith("modelsdev:")


def test_suggestions_docstring_drops_exclusive_invariant():
    docstring = admin_server.AdminRequestHandler._handle_get_model_suggestions.__doc__ or ""
    assert "EXCLUSIVELY" not in docstring
    assert "un-mixed" not in docstring
    assert "union" in docstring.lower()


def test_suggestions_provider_missing_from_project_registry_is_200(tmp_path, catalog_isolation):
    """F1 regression: an unknown provider must never 500 the suggestions route.

    The import-time slug facade still knows ``Claude`` while the project's own
    ``ai-providers.yaml`` does not — the catalog row is unavailable, models.dev
    yields nothing, so the registry replaces the result (HTTP 200).
    """
    document = dict(PROVIDERS_DOCUMENT)
    document["providers"] = {
        name: conf
        for name, conf in PROVIDERS_DOCUMENT["providers"].items()
        if name != "Claude"
    }
    root = _make_root(
        tmp_path,
        document=document,
        project={"model-source-preference": {"Claude": "modelsdev"}},
    )
    handler, captured = _make_handler(root, "/api/model-suggestions?provider=Claude")
    catalog_isolation.api.return_value = {
        "source": "error", "error": "boom", "providers": {}, "models": {}
    }
    assert "Claude" in admin_server.PROVIDER_MODELSDEV_SLUGS

    handler._handle_get_model_suggestions()

    assert captured["status"] == 200
    payload = captured["payload"]
    assert payload["source"] == "registry"
    assert payload["models"] == []
    assert payload["catalog"]["error"] == "unknown provider: Claude"


def test_suggestions_catalog_object_for_static_provider(tmp_path):
    """F8 d: a static/registry-only provider still reports its catalog state."""
    root = _make_root(
        tmp_path, project={"model-source-preference": {"KimiCode": "modelsdev"}}
    )
    handler, captured = _make_handler(root, "/api/model-suggestions?provider=KimiCode")

    handler._handle_get_model_suggestions()

    payload = captured["payload"]
    assert payload["source"] == "registry"
    assert payload["catalog"] == {"source": "static", "sources": ["static"], "stale": False}


# --------------------------------------------------------------------------- #
# F9 / AC3 — resolver equivalence (provider_catalog vs ModelsService)         #
# --------------------------------------------------------------------------- #


def test_resolve_registry_model_id_matches_pure_resolver(tmp_path):
    root = _make_root(tmp_path)
    handler, _captured = _make_handler(root)
    service = handler._models_service()
    ids_by_provider = {
        # mixed convention: bare canonical ids + namespaced OpenRouter extras
        "anthropic": {"claude-opus-5", "anthropic/claude-opus-4.8-fast"},
        "opencode-go": {"opencode-go/glm-5"},
        "google": set(),
    }
    cases = [
        ("anthropic", "claude-opus-5"),           # bare hit -> bare
        ("anthropic", "claude-opus-4.8-fast"),    # mixed -> bare (never promoted)
        ("anthropic", "new-claude"),              # mixed -> bare
        ("opencode-go", "glm-5"),                 # namespaced hit -> namespaced
        ("opencode-go", "glm-7"),                 # namespaced unknown -> namespaced
        ("google", "gemini-x"),                   # empty set -> bare
    ]
    for slug, raw_id in cases:
        assert service._resolve_registry_model_id(slug, raw_id, ids_by_provider) == (
            resolve_registry_model_id(ids_by_provider, slug, raw_id)
        )

    assert service._resolve_registry_model_id("anthropic", "claude-opus-5") == "claude-opus-5"
    assert service._resolve_registry_model_id("anthropic", "new-claude") == "new-claude"
    assert service._resolve_registry_model_id("opencode-go", "glm-7") == "opencode-go/glm-7"


def test_resolve_registry_model_id_literal_expectations(tmp_path):
    """F9: independent expectation table (literals), not a self-comparison."""
    root = _make_root(tmp_path)
    handler, _captured = _make_handler(root)
    service = handler._models_service()

    mixed = {"claude-opus-5", "anthropic/claude-opus-4.8-fast"}
    cases = [
        # (registry ids, slug, raw id, expected)
        ({"anthropic": mixed}, "anthropic", "claude-opus-5", "claude-opus-5"),
        ({"anthropic": mixed}, "anthropic", "claude-opus-4.8-fast", "claude-opus-4.8-fast"),
        ({"anthropic": mixed}, "anthropic", "claude-new", "claude-new"),
        ({"opencode-go": {"opencode-go/glm-5"}}, "opencode-go", "glm-5", "opencode-go/glm-5"),
        ({"opencode-go": {"opencode-go/glm-5"}}, "opencode-go", "glm-7", "opencode-go/glm-7"),
        # exclusively namespaced anthropic registry -> namespaced, even unknown
        ({"anthropic": {"anthropic/claude-opus-5"}}, "anthropic", "claude-opus-5",
         "anthropic/claude-opus-5"),
        ({"anthropic": {"anthropic/claude-opus-5"}}, "anthropic", "claude-new",
         "anthropic/claude-new"),
        # unknown provider (no ids at all) -> bare
        ({"google": set()}, "google", "gemini-x", "gemini-x"),
        ({"google": set()}, "unknown-slug", "model-x", "model-x"),
    ]
    for ids_by_provider, slug, raw_id, expected in cases:
        assert resolve_registry_model_id(ids_by_provider, slug, raw_id) == expected
        assert service._resolve_registry_model_id(slug, raw_id, ids_by_provider) == expected


# --------------------------------------------------------------------------- #
# AC4-Response — hotload object in the refresh response                       #
# --------------------------------------------------------------------------- #


def test_refresh_hotload_disabled_without_opt_in(tmp_path):
    root = _make_root(tmp_path)  # project.yaml without model-catalog-hotload
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    hotload = captured["payload"]["providers"][0]["hotload"]
    assert hotload["enabled"] is False
    assert hotload["written_ids"] == []
    assert not (root / "opencode.json").exists()


def test_refresh_hotload_writes_missing_models_once(tmp_path):
    root = _make_root(
        tmp_path,
        project={"model-catalog-hotload": True},
        opencode_json=OPCODE_JSON_DOCUMENT,
    )
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")

    handler._handle_post_model_catalog_refresh()

    hotload = captured["payload"]["providers"][0]["hotload"]
    assert hotload["enabled"] is True
    assert hotload["error"] is None
    assert hotload["target_file"] == "opencode.json"
    assert set(hotload["written_ids"]) == {
        "opencode-go/kimi-k2.6",
        "opencode-go/kimi-runtime",
        "commandcode/claude-opus-4.9",
        "commandcode/agent.v2:beta",
    }
    written = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
    assert "kimi-k2.6" in written["providers"]["opencode-go"]["models"]
    assert "claude-opus-4.9" in written["providers"]["commandcode"]["models"]
    assert "agent.v2:beta" in written["providers"]["commandcode"]["models"]
    assert written["providers"]["other"] == {"models": {"x": {"name": "X"}}}

    first_bytes = (root / "opencode.json").read_bytes()
    handler._handle_post_model_catalog_refresh()
    second = captured["payload"]["providers"][0]["hotload"]
    assert second["written_ids"] == []
    assert (root / "opencode.json").read_bytes() == first_bytes


def test_refresh_hotload_secret_scan_error_is_reported(tmp_path, monkeypatch):
    root = _make_root(
        tmp_path,
        project={"model-catalog-hotload": True},
        opencode_json=OPCODE_JSON_DOCUMENT,
    )
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")
    before = (root / "opencode.json").read_bytes()

    def _raising(*_args, **_kwargs):
        raise SyncError("Secret detected in committed file 'opencode.json': aws-key")

    monkeypatch.setattr(omc, "write_checked", _raising)

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    hotload = captured["payload"]["providers"][0]["hotload"]
    assert hotload["error"].startswith("secret-scan-failed:")
    assert hotload["written_ids"] == []
    assert (root / "opencode.json").read_bytes() == before


def test_refresh_hotload_unexpected_exception_is_reported(tmp_path, monkeypatch):
    """F8 a: an unexpected writer bug degrades to ``hotload-failed:`` at 200."""
    root = _make_root(
        tmp_path,
        project={"model-catalog-hotload": True},
        opencode_json=OPCODE_JSON_DOCUMENT,
    )
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Opencode")

    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(omc, "hotload_provider_models", _boom)

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    hotload = captured["payload"]["providers"][0]["hotload"]
    assert hotload["error"] == "hotload-failed: boom"
    assert hotload["written_ids"] == []


def test_refresh_provider_without_write_target_has_no_hotload_key(tmp_path):
    """F8 c: only providers declaring ``catalog-write-target`` carry hotload."""
    root = _make_root(tmp_path, project={"model-catalog-hotload": True})
    handler, captured = _make_handler(root, "/api/model-catalog/refresh")

    handler._handle_post_model_catalog_refresh()

    rows = {row["provider"]: row for row in captured["payload"]["providers"]}
    assert "hotload" not in rows["Claude"]
    assert "hotload" not in rows["KimiCode"]
    assert "hotload" in rows["Opencode"]


def test_refresh_unknown_provider_leaves_both_caches_untouched(tmp_path):
    """F8 b: the 400 path validates before invalidating (no cache reset)."""
    root = _make_root(tmp_path)
    handler, captured = _make_handler(root, "/api/model-catalog/refresh?provider=Nope")
    handler_cls = admin_server.AdminRequestHandler
    seeded_cache = {"source": "sdk", "providers": {}, "models": {}}
    handler_cls._models_dev_cache = seeded_cache
    handler_cls._models_dev_cache_ts = time.time()
    seeded_entry = pc._CacheEntry(
        models=[], ok=True, fetched_at="seeded", ts=time.time(), error=None
    )
    pc._cache_put(("Opencode", "modelsdev"), seeded_entry)

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 400
    assert captured["payload"] == {"error": "unknown provider: Nope"}
    assert handler_cls._models_dev_cache is seeded_cache
    assert pc._cache_get(("Opencode", "modelsdev")) is seeded_entry


# --------------------------------------------------------------------------- #
# F4 — one models.dev API call per refresh (four modelsdev providers)         #
# --------------------------------------------------------------------------- #


def test_refresh_fetches_models_dev_once_for_all_providers(tmp_path, catalog_isolation):
    root = _make_root(tmp_path, project={"model-catalog-hotload": False})
    handler, captured = _make_handler(root, "/api/model-catalog/refresh")

    handler._handle_post_model_catalog_refresh()

    assert captured["status"] == 200
    assert len(captured["payload"]["providers"]) == 6
    # Claude, Gemini, Opencode and Copilot all declare a modelsdev-slug; the
    # per-run memo collapses them onto exactly one API call.
    assert catalog_isolation.api.call_count == 1


def test_catalog_context_loads_registry_ids_once(tmp_path, catalog_isolation, monkeypatch):
    """F2: 230 modelsdev entries must not trigger 230 registry reloads."""
    entries = {
        f"model-{index}": {"id": f"model-{index}", "name": f"Model {index}"}
        for index in range(230)
    }
    catalog_isolation.api.return_value = {
        "source": "api",
        "providers": {"opencode-go": {"models": entries}},
        "models": {},
    }
    root = _make_root(tmp_path)
    handler, _captured = _make_handler(root)
    service = handler._models_service()

    calls: list[int] = []
    original = admin_server.ModelsService._registry_model_ids_by_provider

    def counting(self_):
        calls.append(1)
        return original(self_)

    monkeypatch.setattr(
        admin_server.ModelsService, "_registry_model_ids_by_provider", counting
    )

    row = service._catalog_provider("Opencode")

    opencode_ids = [m["id"] for m in row["models"] if m["provider"] == "opencode-go"]
    modelsdev_ids = [i for i in opencode_ids if i.startswith("opencode-go/model-")]
    assert len(modelsdev_ids) == 230
    assert len(calls) == 1


# --------------------------------------------------------------------------- #
# AC7 handler — fleet refresh-models write command                            #
# --------------------------------------------------------------------------- #


def test_fleet_refresh_models_handler_ack(tmp_path):
    root = _make_root(
        tmp_path,
        project={"model-catalog-hotload": True},
        opencode_json=OPCODE_JSON_DOCUMENT,
    )
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )

    result = admin_server._fleet_refresh_models_handler({"provider": "Opencode"})

    assert result["status"] == "ok"
    ack = result["result"]
    assert ack["provider"] == "Opencode"
    assert ack["source"] == "modelsdev"
    assert ack["count"] >= 3
    assert "error" not in ack
    # Opt-in hot-write ran through the same service call.
    written = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
    assert "kimi-k2.6" in written["providers"]["opencode-go"]["models"]


def test_fleet_refresh_models_handler_all_providers(tmp_path):
    root = _make_root(tmp_path, project={"model-catalog-hotload": False})
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )

    result = admin_server._fleet_refresh_models_handler({"provider": None})

    assert result["status"] == "ok"
    ack = result["result"]
    assert ack["provider"] is None
    assert ack["source"] is None  # mixed sources across providers
    assert ack["count"] > 0


def test_fleet_refresh_models_handler_rejects_unknown_provider(tmp_path):
    root = _make_root(tmp_path, project={"model-catalog-hotload": False})
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )

    result = admin_server._fleet_refresh_models_handler({"provider": "Nope"})

    assert result["status"] == "error"
    assert result["error"]["code"] == "unknown_provider"


def test_fleet_refresh_models_handler_rejects_non_string_provider(tmp_path):
    result = admin_server._fleet_refresh_models_handler({"provider": 3})

    assert result["status"] == "error"
    assert result["error"]["code"] == "invalid_args"


def test_fleet_write_handlers_registers_refresh_models():
    handlers = admin_server._fleet_write_handlers()
    assert handlers["refresh-models"] is admin_server._fleet_refresh_models_handler


# --------------------------------------------------------------------------- #
# Whitelist + facade                                                          #
# --------------------------------------------------------------------------- #


def test_project_writable_sections_includes_hotload_optin():
    assert "model-catalog-hotload" in admin_server.PROJECT_WRITABLE_SECTIONS


def test_modelsdev_slug_facade_is_derived_from_registry():
    """The facade is derived from ``modelsdev-slug`` plus source-only data sources."""
    document = yaml.safe_load(
        (_PROJECT_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )
    expected = {
        name: conf["modelsdev-slug"]
        for name, conf in document["providers"].items()
        if isinstance(conf, dict) and conf.get("modelsdev-slug")
    }
    expected.update(admin_server.SOURCE_ONLY_MODELSDEV_SLUGS)
    assert admin_server.PROVIDER_MODELSDEV_SLUGS == expected
    assert "Opencode" in expected


# --------------------------------------------------------------------------- #
# Model library in a consumer (SPEC-model-library-update-models, AC 12/13)
# --------------------------------------------------------------------------- #


def _consumer_root(tmp_path: Path, source: str) -> Path:
    """Project with the fixture framework embedded under ``.agent-meta/``."""
    root = tmp_path / "project"
    framework = _make_root(root / ".agent-meta")
    _write_text(framework / "config" / "pricing-overlay.yaml",
                "prices:\n  anthropic:\n    fw-model: {input: 5.0, output: 6.0}\n")
    _write_text(framework / "config" / "model-curation.yaml",
                "blacklist: []\ndisabled: [fw-disabled]\n")
    _write_text(framework / "config" / "generated" / "model-registry.json", json.dumps({
        "models": [
            {"id": "fw-model", "provider": "anthropic", "input_cost_api": 1.0, "output_cost_api": 1.0},
            {"id": "fw-disabled", "provider": "anthropic"},
        ]}))
    _write_text(root / ".meta-config" / "project.yaml",
                yaml.dump({"model-library": {"source": source}}))
    return root


def _framework_state(root: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in (root / ".agent-meta").rglob("*") if p.is_file()}


@pytest.mark.parametrize("source", ["local", "global"])
def test_consumer_saves_stay_in_meta_config(tmp_path, source):
    root = _consumer_root(tmp_path, source)
    before = _framework_state(root)
    handler, captured = _make_handler(root)

    handler._read_raw_body = lambda: json.dumps({"updates": [
        {"provider": "anthropic", "id": "fw-model", "input_cost": 9, "output_cost": 9}]}).encode()
    handler._handle_post_pricing_update()
    assert captured["payload"] == {"success": True}
    handler._read_raw_body = lambda: json.dumps({"ids": ["fw-model"]}).encode()
    handler._handle_post_models_disable()
    assert captured["payload"]["disabled_count"] == 1

    assert _framework_state(root) == before
    meta = root / ".meta-config"
    prices = yaml.safe_load((meta / "pricing-overlay.yaml").read_text(encoding="utf-8"))
    assert prices["prices"]["anthropic"]["fw-model"] == {"input": 9.0, "output": 9.0}
    curation = yaml.safe_load((meta / "model-curation.yaml").read_text(encoding="utf-8"))
    # local starts from the seeded copy, global stores the project's delta only
    assert curation["disabled"] == (
        ["fw-disabled", "fw-model"] if source == "local" else ["fw-model"])

    handler._handle_get_models()
    models = {m["id"]: m for m in captured["payload"]["models"]}
    assert captured["payload"]["library"] == {"role": "consumer", "source": source}
    assert models["fw-model"]["input_cost"] == 9.0
    assert not models["fw-model"]["enabled"] and not models["fw-disabled"]["enabled"]


def test_consumer_global_cannot_enable_a_framework_disabled_model(tmp_path):
    handler, captured = _make_handler(_consumer_root(tmp_path, "global"))
    handler._read_raw_body = lambda: json.dumps({"ids": ["fw-disabled"]}).encode()
    handler._handle_post_models_enable()
    assert captured["status"] == 409
    assert "fw-disabled" in captured["payload"]["error"]


def test_consumer_update_models_runs_the_cli(tmp_path, monkeypatch):
    handler, captured = _make_handler(_consumer_root(tmp_path, "local"))
    calls = []
    monkeypatch.setattr(
        admin_server.AdminRequestHandler, "sync_executor",
        type("Executor", (), {"_run": staticmethod(
            lambda args: calls.append(args) or {"success": True})}), raising=False)
    monkeypatch.setattr(admin_server.urllib.request, "urlopen",
                        lambda *a, **k: pytest.fail("no download"))
    handler._handle_post_models_update()
    assert calls == [["--update-models"]]
    assert captured["payload"] == {"success": True}
