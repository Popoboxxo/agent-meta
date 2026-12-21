"""Tests for the provider-agnostic model catalog (issue #1609, T1).

All tests are network-free: HTTP, runtime probes and models.dev loaders are
injected via monkeypatch/fixtures.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from lib import provider_catalog as pc
from lib.provider_catalog import (
    CACHE_TTL_SECONDS,
    ERROR_TTL_SECONDS,
    SOURCE_ORDER,
    CatalogAdapterError,
    CatalogContext,
    CatalogEntry,
    is_unanimously_namespaced,
    resolve_registry_model_id,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_CONFIG_PATH = REPO_ROOT / "config" / "ai-providers.yaml"


@pytest.fixture(autouse=True)
def _isolate_catalog_state():
    """Clear the process cache and restore the adapter registry per test."""
    saved_registry = dict(pc._REGISTRY)
    pc.clear_cache()
    yield
    pc.clear_cache()
    pc._REGISTRY.clear()
    pc._REGISTRY.update(saved_registry)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _ctx(
    tmp_path: Path,
    doc: dict,
    *,
    now: float | None = 1000.0,
    force: bool = False,
    timeout: float = 5.0,
    total_budget: float = 8.0,
    exclude_sources: frozenset[str] = frozenset(),
    resolve_registry_id=None,
    modelsdev_loader=None,
) -> CatalogContext:
    return CatalogContext(
        root=tmp_path,
        providers_config=doc,
        timeout=timeout,
        total_budget=total_budget,
        force=force,
        now=now,
        exclude_sources=exclude_sources,
        resolve_registry_id=resolve_registry_id,
        modelsdev_loader=modelsdev_loader,
    )


def _doc(providers: dict, adapters: dict | None = None) -> dict:
    mc: dict = {"http-timeout": 5.0, "total-budget": 8.0}
    if adapters is not None:
        mc["adapters"] = adapters
    return {"providers": providers, "model-catalog": mc}


class _FakeAdapter:
    source = "runtime"

    def __init__(self, entries=None, *, error=None, delay: float = 0.0):
        self.entries = list(entries or [])
        self.error = error
        self.delay = delay
        self.calls: list[bool] = []

    def fetch(self, provider, ctx, *, force=False):
        self.calls.append(force)
        if self.delay:
            time.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return list(self.entries)


# --- Config contract -------------------------------------------------------


def test_config_contract_root_block_and_provider_keys():
    data = yaml.safe_load(REAL_CONFIG_PATH.read_text(encoding="utf-8"))
    assert "providers" in data and "model-catalog" in data

    mc = data["model-catalog"]
    assert mc["http-timeout"] == 5.0
    assert mc["total-budget"] == 8.0
    adapters = mc["adapters"]
    assert adapters["opencode-runtime"]["type"] == "runtime"
    assert adapters["opencode-runtime"]["command"] == "opencode"
    cc = adapters["commandcode"]
    assert cc["type"] == "provider-api"
    assert cc["namespace"] == "commandcode"
    assert cc["format"] == "opencode-provider-v1"
    assert "api.commandcode.ai" in cc["url"]

    providers = data["providers"]
    assert list(providers.keys()) == [
        "Claude", "Gemini", "Opencode", "Continue", "Copilot",
        "Mammouth", "Codex", "ZCode", "KimiCode", "Hermes",
    ]

    expected = {
        "Claude": (["modelsdev"], ["anthropic"], "anthropic"),
        "Gemini": (["modelsdev"], ["google"], "google"),
        "Opencode": (
            ["modelsdev", "runtime:opencode-runtime", "provider-api:commandcode"],
            ["opencode-go", "commandcode"],
            "opencode-go",
        ),
        "Continue": (["static"], [], None),
        "Copilot": (["modelsdev"], ["github-copilot"], "github-copilot"),
        "Mammouth": (["static"], [], None),
        "Codex": (["static"], [], None),
        "ZCode": (["static"], [], None),
        "KimiCode": (["static"], [], None),
        # ADR 0019: Hermes resolves tiers to models in its own profile config,
        # so the registry carries no catalog source (static-only, like the
        # other no-registry providers).
        "Hermes": (["static"], [], None),
    }
    for name, (sources, namespaces, slug) in expected.items():
        pcfg = providers[name]
        assert pcfg["catalog-sources"] == sources, name
        assert pcfg["catalog-namespaces"] == namespaces, name
        if slug is None:
            assert not pcfg.get("modelsdev-slug"), name
        else:
            assert pcfg["modelsdev-slug"] == slug, name

    assert providers["Opencode"]["catalog-write-target"] == "providers-models"
    for name in expected:
        if name != "Opencode":
            assert "catalog-write-target" not in providers[name], name

    assert providers["KimiCode"]["model-catalog"] == [
        "kimi-code/kimi-k2.6",
        "kimi-code/kimi-k2.7-code",
        "kimi-code/kimi-for-coding",
        "kimi-code/kimi-for-coding-highspeed",
        "kimi-code/k3",
        "kimi-code/k3-256k",
    ]


# --- sources_for / normalization ------------------------------------------


def test_sources_for_normalization_and_unknown_adapter():
    adapters = {
        "rt": {"type": "runtime", "command": "opencode"},
        "api": {"type": "provider-api", "url": "https://example.invalid", "namespace": "cc"},
    }
    doc = _doc(
        {
            "P": {
                "catalog-sources": [
                    "runtime:rt",
                    "runtime:rt",
                    "provider-api:api",
                    "static",
                ],
            },
            "Empty": {"catalog-sources": []},
            "Missing": {},
            "Bad": {"catalog-sources": ["runtime:missing", "static"]},
            "WrongType": {"catalog-sources": ["provider-api:rt"]},
        },
        adapters,
    )
    assert pc.sources_for("P", doc) == ["runtime", "provider-api", "static"]
    assert pc.sources_for("Empty", doc) == ["static"]
    assert pc.sources_for("Missing", doc) == ["static"]
    assert pc.sources_for("Bad", doc) == ["static"]
    assert pc.sources_for("WrongType", doc) == []

    ctx = _ctx(Path("/tmp"), doc)
    cat = pc.get_catalog("Bad", ctx)
    assert "static" in cat.sources
    assert cat.error is not None
    assert "unknown adapter: missing" in cat.error
    cat_wrong = pc.get_catalog("WrongType", ctx)
    assert "unknown adapter: rt" in (cat_wrong.error or "")


# --- Provider-API adapter parsing -----------------------------------------


def test_provider_api_adapter_parses_opencode_provider_v1(monkeypatch, tmp_path):
    payload = {
        "models": [
            {
                "id": "claude-opus-4.9",
                "display": {"label": "Claude Opus 4.9"},
                "context_length": 200000,
                "pricing": {"input": 3.0, "output": 15.0},
                "reasoningEfforts": ["low", "high"],
                "minimumPlan": "max",
                "aliases": ["claude-opus-4.9-preview"],
            },
            {
                "id": "agent.v2:beta",
                "display": {"label": "Agent v2 Beta"},
                "context_length": 128000,
            },
            {"id": "hidden-model", "hidden": True},
            {"id": "deprecated-model", "deprecated": True},
        ]
    }
    monkeypatch.setattr(pc, "_http_get_json", lambda url, timeout: payload)

    doc = _doc(
        {
            "Opencode": {
                "catalog-sources": ["provider-api:commandcode"],
                "catalog-namespaces": ["commandcode"],
            }
        },
        {
            "commandcode": {
                "type": "provider-api",
                "url": "https://api.commandcode.ai/provider/v1/models?view=client",
                "namespace": "commandcode",
                "format": "opencode-provider-v1",
            }
        },
    )
    cat = pc.get_catalog("Opencode", _ctx(tmp_path, doc))
    assert cat.error is None
    assert cat.source == "provider-api"
    ids = [m.id for m in cat.models]
    assert ids == ["commandcode/claude-opus-4.9", "commandcode/agent.v2:beta"]
    first = cat.models[0]
    assert first.raw_id == "claude-opus-4.9"
    assert first.provider == "commandcode"
    assert first.name == "Claude Opus 4.9"
    assert first.context_length == 200000
    assert first.input_cost == 3.0
    assert first.output_cost == 15.0
    assert first.minimum_plan == "max"
    assert first.aliases == ("claude-opus-4.9-preview",)
    assert first.hidden is False and first.deprecated is False


# --- Runtime adapter -------------------------------------------------------


def test_runtime_adapter_uses_runtime_probe(monkeypatch, tmp_path):
    calls = []

    def fake_probe(project_root, provider_config, timeout, **_kwargs):
        calls.append((project_root, provider_config, timeout))
        return SimpleNamespace(
            models=[("opencode-go", "kimi-k2.6"), ("commandcode", "claude-opus-4.9")],
            origin="cli",
            error=None,
        )

    monkeypatch.setattr(pc, "_runtime_probe", fake_probe)
    doc = _doc(
        {"Opencode": {"catalog-sources": ["runtime:opencode-runtime"]}},
        {"opencode-runtime": {"type": "runtime", "command": "opencode"}},
    )
    cat = pc.get_catalog("Opencode", _ctx(tmp_path, doc, timeout=2.5))
    assert cat.error is None
    assert [m.id for m in cat.models] == [
        "opencode-go/kimi-k2.6", "commandcode/claude-opus-4.9",
    ]
    assert [m.provider for m in cat.models] == ["opencode-go", "commandcode"]
    assert calls and calls[0][2] == 2.5


def test_runtime_adapter_passes_configured_command(monkeypatch, tmp_path):
    seen: list[str | None] = []

    def fake_probe(_root, _cfg, _timeout, command=None):
        seen.append(command)
        return SimpleNamespace(models=[("opencode-go", "m")], origin="cli", error=None)

    monkeypatch.setattr(pc, "_runtime_probe", fake_probe)
    with_command = _doc(
        {"Opencode": {"catalog-sources": ["runtime:opencode-runtime"]}},
        {"opencode-runtime": {"type": "runtime", "command": "opencode-canary"}},
    )
    pc.get_catalog("Opencode", _ctx(tmp_path, with_command))
    pc.clear_cache()
    without_command = _doc(
        {"Opencode": {"catalog-sources": ["runtime:opencode-runtime"]}},
        {"opencode-runtime": {"type": "runtime"}},
    )
    pc.get_catalog("Opencode", _ctx(tmp_path, without_command, now=0.0))

    assert seen == ["opencode-canary", None]


def test_runtime_adapter_error_when_probe_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pc, "_runtime_probe",
        lambda root, cfg, timeout, **_kwargs: SimpleNamespace(
            models=[], origin="none", error="no runtime catalog"
        ),
    )
    doc = _doc(
        {"Opencode": {"catalog-sources": ["runtime:opencode-runtime"]}},
        {"opencode-runtime": {"type": "runtime"}},
    )
    cat = pc.get_catalog("Opencode", _ctx(tmp_path, doc))
    assert cat.models == []
    assert cat.error == "runtime: no runtime catalog"


# --- Static adapter --------------------------------------------------------


def test_static_adapter_kimicode_and_continue(tmp_path):
    data = yaml.safe_load(REAL_CONFIG_PATH.read_text(encoding="utf-8"))
    kimi = pc.get_catalog("KimiCode", _ctx(tmp_path, data))
    assert len(kimi.models) == 6
    assert kimi.error is None
    assert kimi.sources == ["static"]
    assert kimi.source == "static"
    assert kimi.static_only is True
    assert kimi.live is False
    assert kimi.registry_live is False
    assert kimi.models[0].id == "kimi-code/kimi-k2.6"

    cont = pc.get_catalog("Continue", _ctx(tmp_path, data))
    assert cont.models == []
    assert cont.sources == ["static"]
    assert cont.source == "static"
    assert cont.static_only is True
    assert cont.error == "static: empty catalog"


def test_static_adapter_collects_derived_lists(tmp_path):
    doc = _doc(
        {
            "P": {
                "catalog-sources": ["static"],
                "model-tiers": {"nano": "b", "fast": "a"},
                "free-models": [{"model": "c", "best_for": "x"}],
                "preferred-models": [{"model": "d", "best_for": "y"}],
            }
        }
    )
    cat = pc.get_catalog("P", _ctx(tmp_path, doc))
    assert cat.error is None
    assert [m.id for m in cat.models] == ["b", "a", "c", "d"]
    assert all(m.provider == "P" for m in cat.models)

    # An explicit curated catalog is authoritative (AC1: KimiCode = 6 ids).
    doc_curated = _doc(
        {
            "Q": {
                "catalog-sources": ["static"],
                "model-catalog": ["curated"],
                "model-tiers": {"nano": "tier"},
            }
        }
    )
    curated = pc.get_catalog("Q", _ctx(tmp_path, doc_curated))
    assert [m.id for m in curated.models] == ["curated"]


# --- Registry adapter ------------------------------------------------------


def _write_registry(root: Path, models: list[dict]) -> None:
    path = root / "config" / "generated" / "model-registry.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"models": models}), encoding="utf-8")


def test_registry_adapter_filters_namespaces_and_verbatim_ids(tmp_path):
    _write_registry(
        tmp_path,
        [
            {"id": "claude-fable-5-1", "name": "Fable", "provider": "anthropic"},
            {"id": "opencode-go/kimi-k2.6", "name": "Kimi", "provider": "opencode-go"},
            {"id": "other/x", "name": "Other", "provider": "other"},
        ],
    )
    doc = _doc(
        {
            "P": {
                "catalog-sources": ["registry"],
                "catalog-namespaces": ["anthropic"],
                "modelsdev-slug": "anthropic",
            }
        }
    )
    cat = pc.get_catalog("P", _ctx(tmp_path, doc))
    assert cat.error is None
    assert [m.id for m in cat.models] == ["claude-fable-5-1"]
    assert cat.static_only is True
    assert cat.live is False


def test_registry_adapter_missing_file_and_missing_namespace(tmp_path):
    doc = _doc({"P": {"catalog-sources": ["registry"], "catalog-namespaces": ["x"]}})
    cat = pc.get_catalog("P", _ctx(tmp_path, doc))
    assert cat.models == []
    assert cat.error == "registry: registry unavailable"

    doc_no_ns = _doc({"Q": {"catalog-sources": ["registry"]}})
    cat2 = pc.get_catalog("Q", _ctx(tmp_path, doc_no_ns))
    assert cat2.models == []
    assert cat2.error == "registry: no registry namespace configured"


# --- models.dev adapter ----------------------------------------------------


def _modelsdev_payload() -> dict:
    return {
        "providers": {
            "opencode-go": {
                "models": {
                    "kimi-k2.6": {
                        "id": "kimi-k2.6",
                        "name": "Kimi K2.6",
                        "cost": {"input": 1.0, "output": 2.0},
                        "limit": {"context": 128000, "output": 8192},
                    },
                    "hidden-model": {"id": "hidden-model", "name": "H", "hidden": True},
                }
            }
        }
    }


def test_modelsdev_adapter_passes_force_and_parses(tmp_path):
    flags = []

    def loader(force):
        flags.append(force)
        return _modelsdev_payload()

    doc = _doc(
        {"Opencode": {"modelsdev-slug": "opencode-go", "catalog-sources": ["modelsdev"]}}
    )
    ctx = _ctx(
        tmp_path, doc,
        resolve_registry_id=lambda slug, raw: f"{slug}/{raw}",
        modelsdev_loader=loader,
    )
    cat = pc.get_catalog("Opencode", ctx)
    assert flags == [False]
    assert cat.error is None
    assert [m.id for m in cat.models] == ["opencode-go/kimi-k2.6"]
    entry = cat.models[0]
    assert entry.provider == "opencode-go"
    assert entry.raw_id == "kimi-k2.6"
    assert entry.name == "Kimi K2.6"
    assert entry.input_cost == 1.0 and entry.output_cost == 2.0
    assert entry.context_length == 128000

    ctx.force = True
    pc.get_catalog("Opencode", ctx)
    assert flags == [False, True]


def test_modelsdev_without_loader_is_not_registered(tmp_path):
    doc = _doc(
        {"Opencode": {"modelsdev-slug": "opencode-go", "catalog-sources": ["modelsdev"]}}
    )
    cat = pc.get_catalog("Opencode", _ctx(tmp_path, doc))
    assert "modelsdev" not in cat.sources
    statuses = cat.source_status
    assert any(
        s.source == "modelsdev" and s.ok is False and s.error == "adapter not registered"
        for s in statuses
    )
    assert cat.error == "modelsdev: adapter not registered"


def test_modelsdev_without_resolver_uses_raw_id(tmp_path):
    doc = _doc(
        {"P": {"modelsdev-slug": "opencode-go", "catalog-sources": ["modelsdev"]}}
    )
    ctx = _ctx(tmp_path, doc, modelsdev_loader=lambda force: _modelsdev_payload())
    cat = pc.get_catalog("P", ctx)
    assert [m.id for m in cat.models] == ["kimi-k2.6"]


# --- ID convention ---------------------------------------------------------


def test_is_unanimously_namespaced_and_resolver():
    assert is_unanimously_namespaced(set(), "anthropic") is False
    assert is_unanimously_namespaced({"opencode-go/a", "opencode-go/b"}, "opencode-go") is True
    assert is_unanimously_namespaced({"a", "opencode-go/b"}, "opencode-go") is False

    ids = {
        "anthropic": {"claude-fable-5-1", "anthropic/claude-opus-4.8-fast"},
        "opencode-go": {"opencode-go/kimi-k2.6", "opencode-go/deepseek-v4-pro"},
    }
    # bare exists -> bare
    assert resolve_registry_model_id(ids, "anthropic", "claude-fable-5-1") == "claude-fable-5-1"
    # mixed convention -> bare even when missing from registry
    assert resolve_registry_model_id(ids, "anthropic", "claude-new") == "claude-new"
    # unanimous namespaced -> prefix
    assert resolve_registry_model_id(ids, "opencode-go", "kimi-k3") == "opencode-go/kimi-k3"
    # exact namespaced id still resolves via prefix (not in ids as raw)
    assert (
        resolve_registry_model_id(ids, "opencode-go", "kimi-k2.6")
        == "opencode-go/kimi-k2.6"
    )
    # uppercase framework provider still resolved via slug argument
    assert resolve_registry_model_id(ids, "opencode-go", "new-model") == "opencode-go/new-model"


# --- Union / merge / partial failure -------------------------------------


def test_union_merge_opencode_fixture(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pc, "_runtime_probe",
        lambda root, cfg, timeout, **_kwargs: SimpleNamespace(
            models=[("opencode-go", "kimi-k2.6"), ("opencode-go", "runtime-only")],
            origin="cli",
            error=None,
        ),
    )
    api_payload = {
        "models": [
            {
                "id": "claude-opus-4.9",
                "display": {"label": "Claude Opus 4.9"},
                "pricing": {"input": 3.0, "output": 15.0},
                "minimumPlan": "pro",
            },
            {"id": "deprecated-model", "deprecated": True},
        ]
    }
    monkeypatch.setattr(pc, "_http_get_json", lambda url, timeout: api_payload)

    data = yaml.safe_load(REAL_CONFIG_PATH.read_text(encoding="utf-8"))
    registry_ids = {
        "opencode-go": {"opencode-go/kimi-k2.6", "opencode-go/runtime-only"},
    }
    ctx = _ctx(
        tmp_path,
        data,
        resolve_registry_id=lambda slug, raw: resolve_registry_model_id(
            registry_ids, slug, raw
        ),
        modelsdev_loader=lambda force: _modelsdev_payload(),
    )
    cat = pc.get_catalog("Opencode", ctx)
    assert cat.sources == ["modelsdev", "runtime", "provider-api"]
    assert cat.source == "modelsdev"
    assert cat.error is None
    assert cat.live is True
    assert cat.registry_live is True
    assert cat.static_only is False

    ids = [m.id for m in cat.models]
    assert ids == [
        "opencode-go/kimi-k2.6",
        "opencode-go/runtime-only",
        "commandcode/claude-opus-4.9",
    ]
    # dedupe by id keeps first occurrence (modelsdev)
    kimi = cat.models[0]
    assert kimi.provider == "opencode-go"
    assert kimi.name == "Kimi K2.6"
    cc = cat.models[-1]
    assert cc.provider == "commandcode"
    assert cc.minimum_plan == "pro"

    expected_version = hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()[:12]
    assert cat.catalog_version == expected_version
    assert [s.source for s in cat.source_status] == ["modelsdev", "runtime", "provider-api"]
    assert all(s.ok for s in cat.source_status)


def test_merge_modelsdev_price_precedence(monkeypatch, tmp_path):
    api_payload = {
        "models": [
            {
                "id": "shared",
                "display": {"label": "From API"},
                "pricing": {"input": 9.0, "output": 18.0},
                "context_length": 1000,
            }
        ]
    }
    md_payload = {
        "providers": {
            "acme": {
                "models": {
                    "shared": {
                        "id": "shared",
                        "name": "From modelsdev",
                        "cost": {"input": 0.5, "output": 1.0},
                    }
                }
            }
        }
    }
    monkeypatch.setattr(pc, "_http_get_json", lambda url, timeout: api_payload)
    doc = _doc(
        {
            "P": {
                "modelsdev-slug": "acme",
                "catalog-sources": ["provider-api:acme-api", "modelsdev"],
            }
        },
        {
            "acme-api": {
                "type": "provider-api",
                "url": "https://example.invalid/models",
                "namespace": "acme",
                "format": "opencode-provider-v1",
            }
        },
    )
    ctx = _ctx(
        tmp_path, doc,
        resolve_registry_id=lambda slug, raw: f"{slug}/{raw}",
        modelsdev_loader=lambda force: md_payload,
    )
    cat = pc.get_catalog("P", ctx)
    assert len(cat.models) == 1
    entry = cat.models[0]
    assert entry.id == "acme/shared"
    # first occurrence metadata wins, modelsdev wins pricing
    assert entry.name == "From API"
    assert entry.context_length == 1000
    assert entry.input_cost == 0.5
    assert entry.output_cost == 1.0


def test_partial_failure_keeps_models_and_reports_error(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pc, "_runtime_probe",
        lambda root, cfg, timeout, **_kwargs: SimpleNamespace(
            models=[("opencode-go", "kimi-k2.6")], origin="cli", error=None
        ),
    )

    def failing_http(url, timeout):
        raise CatalogAdapterError("http-500")

    monkeypatch.setattr(pc, "_http_get_json", failing_http)
    data = yaml.safe_load(REAL_CONFIG_PATH.read_text(encoding="utf-8"))
    ctx = _ctx(tmp_path, data, modelsdev_loader=lambda force: _modelsdev_payload())
    cat = pc.get_catalog("Opencode", ctx)
    assert cat.source == "modelsdev"
    assert cat.error == "provider-api: http-500"
    ids = {m.id for m in cat.models}
    assert "kimi-k2.6" in ids  # no resolver -> bare from modelsdev
    assert "opencode-go/kimi-k2.6" in ids  # runtime namespaced
    by_source = {s.source: s for s in cat.source_status}
    assert by_source["modelsdev"].ok is True
    assert by_source["runtime"].ok is True
    assert by_source["provider-api"].ok is False
    assert by_source["provider-api"].error == "http-500"
    assert by_source["provider-api"].count == 0


# --- Cache semantics -------------------------------------------------------


def test_cache_ttl_success(monkeypatch, tmp_path):
    counter = {"n": 0}

    def probe(root, cfg, timeout, **_kwargs):
        counter["n"] += 1
        return SimpleNamespace(
            models=[("opencode-go", f"m{counter['n']}")], origin="cli", error=None
        )

    monkeypatch.setattr(pc, "_runtime_probe", probe)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    cat1 = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    assert [m.id for m in cat1.models] == ["opencode-go/m1"]
    assert counter["n"] == 1

    cat2 = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0 + CACHE_TTL_SECONDS - 1))
    assert [m.id for m in cat2.models] == ["opencode-go/m1"]
    assert counter["n"] == 1
    assert cat2.stale is False

    cat3 = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0 + CACHE_TTL_SECONDS))
    assert [m.id for m in cat3.models] == ["opencode-go/m2"]
    assert counter["n"] == 2
    assert cat3.stale is False


def test_cache_expired_error_returns_stale_value(monkeypatch, tmp_path):
    state = {"fail": False}

    def probe(root, cfg, timeout, **_kwargs):
        if state["fail"]:
            return SimpleNamespace(models=[], origin="none", error="no runtime catalog")
        return SimpleNamespace(
            models=[("opencode-go", "kimi-k2.6")], origin="cli", error=None
        )

    monkeypatch.setattr(pc, "_runtime_probe", probe)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    first = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    assert first.stale is False

    state["fail"] = True
    second = pc.get_catalog(
        "P", _ctx(tmp_path, doc, now=1000.0 + CACHE_TTL_SECONDS + 1)
    )
    assert [m.id for m in second.models] == ["opencode-go/kimi-k2.6"]
    assert second.stale is True
    assert second.error == "runtime: no runtime catalog"
    status = second.source_status[0]
    assert status.stale is True
    assert status.count == 1
    assert second.fetched_at == _iso(1000.0)


def test_negative_cache_ttl(monkeypatch, tmp_path):
    counter = {"n": 0}

    def probe(root, cfg, timeout, **_kwargs):
        counter["n"] += 1
        return SimpleNamespace(models=[], origin="none", error="no runtime catalog")

    monkeypatch.setattr(pc, "_runtime_probe", probe)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    first = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    assert first.error == "runtime: no runtime catalog"
    assert counter["n"] == 1

    second = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0 + ERROR_TTL_SECONDS - 1))
    assert second.models == []
    assert second.error == "runtime: no runtime catalog"
    assert counter["n"] == 1

    pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0 + ERROR_TTL_SECONDS))
    assert counter["n"] == 2


def test_clear_cache_and_unknown_provider(tmp_path):
    doc = _doc({"P": {"catalog-sources": ["static"], "model-catalog": ["a"]}})
    ctx = _ctx(tmp_path, doc)
    pc.get_catalog("P", ctx)
    assert pc._CACHE
    pc.clear_cache(provider="Other")
    assert pc._CACHE
    pc.clear_cache(provider="P")
    assert not pc._CACHE

    with pytest.raises(ValueError, match="unknown provider: Unbekannt"):
        pc.refresh("Unbekannt", ctx)


def test_fetched_at_is_min_of_successful_sources(tmp_path):
    doc = _doc(
        {
            "P": {
                "catalog-sources": ["runtime:rt", "static"],
                "model-tiers": {"max": "static-model"},
            }
        },
        {"rt": {"type": "runtime"}},
    )
    adapter = _FakeAdapter([CatalogEntry("ns/a", "a", "A", "ns")])
    pc.register_adapter("runtime", "rt", lambda cfg, aid: adapter)
    pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    second = pc.get_catalog("P", _ctx(tmp_path, doc, now=1200.0))
    assert second.fetched_at == _iso(1000.0)
    assert len(adapter.calls) == 1


# --- Force / refresh -------------------------------------------------------


def test_refresh_sets_force_and_passes_it_to_fetch(tmp_path):
    adapter = _FakeAdapter([CatalogEntry("ns/a", "a", "A", "ns")])
    pc.register_adapter("runtime", "rt", lambda cfg, aid: adapter)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    ctx = _ctx(tmp_path, doc, now=1000.0)
    pc.get_catalog("P", ctx)
    assert adapter.calls == [False]

    result = pc.refresh("P", ctx)
    assert ctx.force is True
    assert adapter.calls == [False, True]
    assert len(result) == 1
    assert result[0].error is None


def test_force_failure_keeps_cache_and_skips_stale(tmp_path):
    adapter = _FakeAdapter([CatalogEntry("ns/a", "a", "A", "ns")])
    pc.register_adapter("runtime", "rt", lambda cfg, aid: adapter)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    warm = pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    assert warm.error is None
    assert adapter.calls == [False]

    adapter.error = CatalogAdapterError("timeout")
    forced = pc.get_catalog(
        "P", _ctx(tmp_path, doc, now=2000.0, force=True)
    )
    assert forced.models == []
    assert forced.error == "runtime: timeout"
    assert adapter.calls == [False, True]

    # cache remains intact: expired normal read still serves stale old value
    later = pc.get_catalog(
        "P", _ctx(tmp_path, doc, now=1000.0 + CACHE_TTL_SECONDS + 1)
    )
    assert [m.id for m in later.models] == ["ns/a"]
    assert later.stale is True
    assert adapter.calls == [False, True, False]


def test_force_does_not_read_negative_cache(tmp_path):
    adapter = _FakeAdapter(error=CatalogAdapterError("http-500"))
    pc.register_adapter("runtime", "rt", lambda cfg, aid: adapter)
    doc = _doc(
        {"P": {"catalog-sources": ["runtime:rt"]}},
        {"rt": {"type": "runtime"}},
    )
    pc.get_catalog("P", _ctx(tmp_path, doc, now=1000.0))
    assert len(adapter.calls) == 1
    pc.get_catalog("P", _ctx(tmp_path, doc, now=1005.0, force=True))
    assert len(adapter.calls) == 2
    assert adapter.calls == [False, True]


# --- Budget / parallelism --------------------------------------------------


def test_budget_exhausted_skips_remaining_sources(tmp_path):
    slow = _FakeAdapter(
        [CatalogEntry("ns/a", "a", "A", "ns")], delay=0.15
    )
    pc.register_adapter("runtime", "slow", lambda cfg, aid: slow)
    doc = _doc(
        {
            "P": {
                "catalog-sources": ["runtime:slow", "static"],
                "model-tiers": {"max": "static-model"},
            }
        },
        {"slow": {"type": "runtime"}},
    )
    ctx = _ctx(tmp_path, doc, timeout=0.05, total_budget=0.05, now=1000.0)
    cat = pc.get_catalog("P", ctx)
    by_source = {s.source: s for s in cat.source_status}
    assert by_source["runtime"].ok is True
    assert by_source["static"].ok is False
    assert by_source["static"].error == "budget exhausted"
    assert "static: budget exhausted" in (cat.error or "")
    assert [m.id for m in cat.models] == ["ns/a"]


def test_three_sources_sleep_respects_budget_bound(tmp_path):
    delay = 0.12
    adapters = {
        "rt": {"type": "runtime"},
        "api": {
            "type": "provider-api",
            "url": "https://example.invalid",
            "namespace": "ns",
            "format": "opencode-provider-v1",
        },
    }
    pc.register_adapter("runtime", "rt", lambda cfg, aid: _FakeAdapter(
        [CatalogEntry("ns/rt", "rt", "RT", "ns")], delay=delay
    ))
    pc.register_adapter("provider-api", "api", lambda cfg, aid: _FakeAdapter(
        [CatalogEntry("ns/api", "api", "API", "ns")], delay=delay
    ))

    def slow_loader(force):
        time.sleep(delay)
        return {"providers": {}}

    doc = _doc(
        {
            "P": {
                "modelsdev-slug": "miss",
                "catalog-sources": ["modelsdev", "runtime:rt", "provider-api:api"],
            }
        },
        adapters,
    )
    ctx = _ctx(
        tmp_path, doc, timeout=delay, total_budget=0.15,
        modelsdev_loader=slow_loader,
    )
    start = time.monotonic()
    cat = pc.get_catalog("P", ctx)
    elapsed = time.monotonic() - start
    assert elapsed < 0.15 + 2.0
    assert [s.source for s in cat.source_status] == ["modelsdev", "runtime", "provider-api"]
    by_source = {s.source: s for s in cat.source_status}
    assert by_source["provider-api"].error == "budget exhausted"


def test_providers_fetched_in_parallel(tmp_path):
    delay = 0.15
    adapters = {"rt": {"type": "runtime"}}
    created = []

    def factory(cfg, aid):
        adapter = _FakeAdapter(
            [CatalogEntry("ns/a", "a", "A", "ns")], delay=delay
        )
        created.append(adapter)
        return adapter

    pc.register_adapter("runtime", "rt", factory)
    providers = {
        f"P{i}": {"catalog-sources": ["runtime:rt"]} for i in range(3)
    }
    doc = _doc(providers, adapters)
    ctx = _ctx(tmp_path, doc, timeout=0.5, total_budget=1.0)
    start = time.monotonic()
    cats = pc.get_all_catalogs(ctx)
    elapsed = time.monotonic() - start
    assert [c.provider for c in cats] == ["P0", "P1", "P2"]
    assert len(created) == 3
    assert elapsed < delay * 2.5


# --- Adapter coverage ------------------------------------------------------


def test_adapter_coverage_matches_ic1_table():
    data = yaml.safe_load(REAL_CONFIG_PATH.read_text(encoding="utf-8"))
    coverage = {row["provider"]: row for row in pc.adapter_coverage(data)}
    assert set(coverage) == {
        "Claude", "Gemini", "Opencode", "Continue", "Copilot",
        "Mammouth", "Codex", "ZCode", "KimiCode", "Hermes",
    }
    expectations = {
        "Claude": (True, False, False, "display-only"),
        "Gemini": (True, False, False, "display-only"),
        "Opencode": (True, True, False, "adapter"),
        "Continue": (False, False, True, "static-only"),
        "Copilot": (True, False, False, "display-only"),
        "Mammouth": (False, False, True, "static-only"),
        "Codex": (False, False, True, "static-only"),
        "ZCode": (False, False, True, "static-only"),
        "KimiCode": (False, False, True, "static-only"),
        # ADR 0019: tier->model resolution happens in the Hermes profile config.
        "Hermes": (False, False, True, "static-only"),
    }
    for name, (live, registry_live, static_only, discovery) in expectations.items():
        row = coverage[name]
        assert row["live"] is live, name
        assert row["registry_live"] is registry_live, name
        assert row["static_only"] is static_only, name
        assert row["discovery"] == discovery, name

    assert coverage["Claude"]["modelsdev_slug"] == "anthropic"
    assert coverage["Opencode"]["sources"] == ["modelsdev", "runtime", "provider-api"]
    assert coverage["KimiCode"]["sources"] == ["static"]


def test_source_order_constants():
    assert SOURCE_ORDER == (
        "modelsdev", "runtime", "provider-api", "registry", "static",
    )
