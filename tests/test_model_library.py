"""Model library of master and consumer (SPEC-model-library-update-models).

AC numbers refer to docs/specs/2026-12-23-model-library-spec.md. Discovery is
network-free: every fetcher and catalog adapter is patched.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_ROOT / "scripts"))

from lib import cli_commands, model_discovery
from lib import model_library as ml
from lib.doctor_model_library import model_library_findings
from lib.errors import SyncError
from lib.log import SyncLog
from lib.sync_pipeline import _sync_stage_model_library

GLOBAL = {"model-library": {"source": "global"}}
PROVIDERS = {"providers": {
    "Claude": {
        "catalog-namespaces": ["anthropic"],
        "model-tiers": {"nano": "claude-a", "max": "claude-gone"},
        "model-aliases": {"a": "claude-a"},
    },
    "Codex": {"catalog-namespaces": [], "model-tiers": {"nano": "gpt-x"}},
}}


def _model(model_id: str, provider: str = "anthropic", **extra) -> dict:
    return {"id": model_id, "name": model_id, "provider": provider,
            "input_cost_api": 1.0, "output_cost_api": 2.0, "tier": "Standard", **extra}


def _dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _registry(path: Path, *models: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"models": list(models)}), encoding="utf-8")


def _git(root: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         *args], check=True, capture_output=True, text=True, env=env).stdout


@pytest.fixture
def consumer(tmp_path):
    """``<tmp>/project`` with an embedded, committed framework checkout."""
    project = tmp_path / "project"
    framework = project / ".agent-meta"
    _registry(framework / "config/generated/model-registry.json",
              *(_model(f"claude-{c}") for c in "abcdefghijkl"))
    _dump(framework / "config/pricing-overlay.yaml",
          {"prices": {"anthropic": {"claude-a": {"input": 5.0, "output": 6.0}}}})
    _dump(framework / "config/model-curation.yaml",
          {"blacklist": ["claude-l"], "disabled": ["claude-b"]})
    _dump(framework / "config/ai-providers.yaml", PROVIDERS)
    _dump(project / ".meta-config/project.yaml", {"ai-providers": ["Claude"]})
    _git(framework, "init", "-q")
    _git(framework, "add", "-A")
    _git(framework, "commit", "-qm", "init")
    return SimpleNamespace(
        project=project, framework=framework, meta=project / ".meta-config",
        config=project / ".meta-config/project.yaml")


@pytest.fixture
def fetch(monkeypatch):
    """Patch discovery; returns the list of models the next run will fetch."""
    models = [_model(f"live-{i}") for i in range(12)]
    empty = lambda blacklist=None, timeout=None: []
    monkeypatch.setattr(model_discovery, "fetch_anthropic_models",
                        lambda blacklist=None, timeout=None: [dict(m) for m in models])
    monkeypatch.setattr(model_discovery, "fetch_openrouter_models", empty)
    monkeypatch.setattr(model_discovery, "fetch_opencode_go_models", empty)
    monkeypatch.setattr(model_discovery, "get_all_catalogs", lambda ctx, providers=None: [])
    return models


def _update(framework: Path, project: Path, monkeypatch, **flags) -> None:
    args = SimpleNamespace(**{"config": None, "json": False, "adopt_upstream": False, **flags})
    monkeypatch.chdir(project)
    monkeypatch.delenv("AGENT_META_HARNESS", raising=False)
    cli_commands._update_models(args, framework, SyncLog())


def _ids(models: list[dict]) -> set[str]:
    return {m["id"] for m in models}


def _effective(c, config: dict | None = None) -> dict[str, dict]:
    return {m["id"]: m for m in ml.load_effective_registry(c.framework, c.project, config)}


# ------------------------------------------------------------ master (AC 1, 2)

def test_ac1_ac2_master_writes_only_the_registry_and_reports_tier_drift(
        tmp_path, fetch, monkeypatch, capsys):
    _dump(tmp_path / "config/ai-providers.yaml", PROVIDERS)
    _dump(tmp_path / "config/tier-presets.yaml",
          {"Normal": {"providers": {"Claude": {"tiers": {"max": "live-1"}}}}})
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    _update(tmp_path, tmp_path, monkeypatch)

    changed = {p for p in tmp_path.rglob("*") if p.is_file() and before.get(p) != p.read_bytes()}
    assert changed == {tmp_path / "config/generated/model-registry.json"}
    out = capsys.readouterr().out
    assert "tier-models-not-in-registry" in out and "claude-gone" in out
    assert "live-1" not in out
    assert "gpt-x" not in out, "no discovery source for that namespace"


def test_master_run_excludes_host_local_catalogs(tmp_path, fetch, monkeypatch):
    """Regression f5cb199a: `opencode models` of this host leaked into the registry."""
    framework, project = tmp_path / "fw", tmp_path / "project"
    _dump(framework / "config/ai-providers.yaml", {
        "providers": {"P": {
            "catalog-sources": ["runtime:cli", "provider-api:pub"],
            "catalog-namespaces": ["pub"]}},
        "model-catalog": {"adapters": {
            "cli": {"type": "runtime", "command": "cli"},
            "pub": {"type": "provider-api", "url": "https://example.invalid/", "namespace": "pub"}}},
    })
    from lib import provider_catalog as pc

    pc.clear_cache()
    monkeypatch.setattr(model_discovery, "get_all_catalogs", pc.get_all_catalogs)
    monkeypatch.setattr(pc, "_runtime_probe", lambda *a, **k: SimpleNamespace(
        models=[("strata", "local-1"), ("pub", "m")], error=None))
    monkeypatch.setattr(pc, "_http_get_json", lambda url, timeout: {
        "models": [{"id": "m", "name": "Public M"}]})

    master = model_discovery.discover_models(str(framework))["models"]
    assert "strata/local-1" not in _ids(master)
    assert next(m for m in master if m["id"] == "pub/m")["name"] == "Public M"

    own = model_discovery.discover_models(str(framework), project_root=project)["models"]
    assert "strata/local-1" in _ids(own), "a project's own library may be host-local"
    pc.clear_cache()


# ---------------------------------------------------------- consumer (AC 3, 4)

@pytest.mark.parametrize("source", ["local", "global"])
def test_ac3_ac9_consumer_run_never_touches_the_framework(consumer, fetch, monkeypatch, source):
    _dump(consumer.config, {"ai-providers": ["Claude"], "model-library": {
        "source": source,
        "entries": [{"id": "live-1", "provider": "anthropic", "input_cost_api": 42.0}]}})
    before = consumer.config.read_bytes()

    _update(consumer.framework, consumer.project, monkeypatch)

    assert _git(consumer.framework, "status", "--porcelain") == ""
    written = ml.read_registry(consumer.meta / "generated/model-registry.json")
    assert {"live-0", "live-11"} <= _ids(written)
    assert consumer.config.read_bytes() == before
    config = yaml.safe_load(before)
    assert _effective(consumer, config)["live-1"]["input_cost_api"] == 42.0
    assert ("claude-c" in _effective(consumer, config)) is (source == "global")


def test_ac4_target_inside_framework_exits_without_writing(tmp_path, fetch, monkeypatch, capsys):
    nested = tmp_path / "sub"
    _dump(nested / ".meta-config/project.yaml", {})
    with pytest.raises(SystemExit) as exc:
        _update(tmp_path, nested, monkeypatch)
    assert exc.value.code == 1
    assert "inside the framework checkout" in capsys.readouterr().err
    assert [p.name for p in tmp_path.rglob("*") if p.is_file()] == ["project.yaml"]


def test_submodule_checkout_is_never_its_own_master(tmp_path, fetch, monkeypatch, capsys):
    (tmp_path / ".git").write_text("gitdir: ../.git/modules/.agent-meta\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        _update(tmp_path, tmp_path, monkeypatch)
    assert exc.value.code == 1
    assert "submodule" in capsys.readouterr().err
    assert not (tmp_path / "config").exists()


def test_no_project_config_outside_the_framework_exits(tmp_path, fetch, monkeypatch):
    framework, cwd = tmp_path / "fw", tmp_path / "elsewhere"
    framework.mkdir()
    cwd.mkdir()
    with pytest.raises(SystemExit) as exc:
        _update(framework, cwd, monkeypatch)
    assert exc.value.code == 1


def test_consumer_blacklist_filters_the_fetch(consumer, fetch, monkeypatch):
    ml.seed_local_library(consumer.framework, consumer.project)
    _dump(consumer.meta / "model-curation.yaml", {"blacklist": ["live-3"]})
    _update(consumer.framework, consumer.project, monkeypatch)
    assert "live-3" not in _ids(ml.read_registry(consumer.meta / "generated/model-registry.json"))


def test_ac10_hotload_reads_the_projects_config(consumer, fetch, monkeypatch):
    seen = []
    monkeypatch.setattr(model_discovery, "_hotload_after_discovery",
                        lambda root, providers, catalogs: seen.append(root))
    _update(consumer.framework, consumer.project, monkeypatch)
    assert [p.resolve() for p in seen] == [consumer.project.resolve()]


# ------------------------------------------------------------ merge (AC 5, 8, 11)

@pytest.mark.parametrize("config", [None, {}, {"model-library": None}, {"model-library": {}}])
def test_ac5_default_is_local_and_ignores_the_framework(consumer, config):
    assert ml.library_source(config) == "local"
    assert _effective(consumer, config) == {}


def test_ac8_global_layers_and_own_entries(consumer):
    _registry(consumer.meta / "generated/model-registry.json",
              _model("claude-c", name="Local C"), _model("own-host", "strata"))
    config = {"model-library": {"source": "global", "entries": [
        {"id": "claude-a", "provider": "anthropic", "name": "Mine", "input_cost_api": 9.0}]}}

    models = _effective(consumer, config)

    assert models["claude-d"]["name"] == "claude-d"
    assert models["claude-c"]["name"] == "Local C"
    assert "own-host" in models
    assert "claude-l" not in models, "framework blacklist"
    assert models["claude-a"]["name"] == "Mine"
    prices = ml.load_effective_pricing(consumer.framework, consumer.project, config)
    assert prices["anthropic"]["claude-a"] == {"input": 9.0, "output": 6.0}
    assert _git(consumer.framework, "status", "--porcelain") == ""


def test_ac11_corrupt_local_registry_degrades(consumer, caplog):
    path = consumer.meta / "generated/model-registry.json"
    path.parent.mkdir(parents=True)
    path.write_text("{broken", encoding="utf-8")
    entry = {"id": "x", "provider": "anthropic"}
    assert "claude-a" in _effective(consumer, GLOBAL)
    assert set(_effective(consumer, {"model-library": {"entries": [entry]}})) == {"x"}
    assert "unreadable" in caplog.text


# --------------------------------------------------- seeding / sync (AC 6, 7, 14)

def _stage(c, config: dict, *, dry_run: bool = False) -> SyncLog:
    log = SyncLog()
    _sync_stage_model_library(
        c.framework, c.project, config, SimpleNamespace(dry_run=dry_run), log)
    return log


def test_ac6_first_sync_seeds_once(consumer):
    config = {"ai-providers": ["Claude"]}
    assert _stage(consumer, config, dry_run=True).actions == []
    assert not (consumer.meta / "generated").exists()

    log = _stage(consumer, config)
    for name in ("generated/model-registry.json", "pricing-overlay.yaml", "model-curation.yaml"):
        assert (consumer.meta / name).read_bytes() == \
            (consumer.framework / "config" / name).read_bytes()
        assert any(f".meta-config/{name}" in line for line in log.actions)

    (consumer.meta / "pricing-overlay.yaml").write_text("prices: {}\n", encoding="utf-8")
    assert _stage(consumer, config).actions == []
    assert (consumer.meta / "pricing-overlay.yaml").read_text(encoding="utf-8") == "prices: {}\n"


def test_ac6_global_and_master_never_seed(consumer):
    assert _stage(consumer, GLOBAL).actions == []
    assert ml.seed_local_library(consumer.framework, consumer.framework) == []
    assert not (consumer.meta / "generated").exists()


def test_ac7_new_upstream_model_is_reported_not_adopted(consumer):
    config = {"ai-providers": ["Claude"]}
    first = _stage(consumer, config)
    assert not any("not adopted" in line for line in first.infos)
    _registry(consumer.framework / "config/generated/model-registry.json",
              *(_model(f"claude-{c}") for c in "abcdefghijkl"), _model("claude-z"))

    log = _stage(consumer, config)

    assert any("1 upstream model(s) not adopted" in line for line in log.infos)
    assert "claude-z" not in _effective(consumer, config)


def test_missing_tier_model_warns_but_never_aborts(consumer):
    log = _stage(consumer, {"ai-providers": ["Claude"]})
    (warning,) = log.warnings
    assert "Claude: claude-gone" in warning and "claude-a" not in warning
    assert log.errors == []


def test_tier_check_resolves_aliases_suffixes_and_project_overrides(consumer):
    config = {"ai-providers": ["Claude"], "provider-tier-overrides": {
        "Claude": {"fast": "a", "balanced": "claude-c[1m]", "powerful": "claude-nope"}}}
    rows = ml.tier_models_missing(
        consumer.framework, [_model("claude-a"), _model("claude-c")], config)
    assert {r["model"] for r in rows} == {"claude-gone", "claude-nope"}


# --------------------------------------------------------------- adopt-upstream

def test_adopt_upstream_imports_and_keeps_user_values(consumer, fetch, monkeypatch):
    _dump(consumer.config, {"ai-providers": ["Claude"], "model-library": {
        "entries": [{"id": "claude-a", "provider": "anthropic", "name": "Mine"}]}})
    before = consumer.config.read_bytes()
    _dump(consumer.framework / "config/pricing-overlay.yaml", {"prices": {"anthropic": {
        "claude-a": {"input": 5.0, "output": 6.0}, "claude-b": {"input": 1.0, "output": 1.0}}}})
    ml.seed_local_library(consumer.framework, consumer.project)
    # User: own price for b, own model, extra disabled id, framework one re-enabled.
    _dump(consumer.meta / "pricing-overlay.yaml", {"prices": {"anthropic": {
        "claude-a": {"input": 5.0, "output": 6.0}, "claude-b": {"input": 7.0, "output": 7.0}}}})
    _dump(consumer.meta / "model-curation.yaml", {"blacklist": ["claude-l"], "disabled": ["claude-c"]})
    registry = consumer.meta / "generated/model-registry.json"
    _registry(registry, *ml.read_registry(registry), _model("own-host", "strata"))
    # Upstream: new model, corrected price for a and b, new blacklist entry.
    _registry(consumer.framework / "config/generated/model-registry.json",
              *(_model(f"claude-{c}") for c in "abcdefghijkl"), _model("claude-z"))
    _dump(consumer.framework / "config/pricing-overlay.yaml", {"prices": {"anthropic": {
        "claude-a": {"input": 3.0, "output": 4.0}, "claude-b": {"input": 2.0, "output": 2.0}}}})
    _dump(consumer.framework / "config/model-curation.yaml",
          {"blacklist": ["claude-l", "claude-k"], "disabled": ["claude-b"]})

    _update(consumer.framework, consumer.project, monkeypatch, adopt_upstream=True)

    assert {"claude-z", "own-host"} <= _ids(ml.read_registry(registry))
    assert not any(i.startswith("live-") for i in _ids(ml.read_registry(registry))), "no fetch"
    prices = yaml.safe_load((consumer.meta / "pricing-overlay.yaml").read_text())["prices"]["anthropic"]
    assert prices["claude-a"] == {"input": 3.0, "output": 4.0}
    assert prices["claude-b"] == {"input": 7.0, "output": 7.0}
    assert yaml.safe_load((consumer.meta / "model-curation.yaml").read_text()) == {
        "blacklist": ["claude-l", "claude-k"], "disabled": ["claude-c"]}
    assert consumer.config.read_bytes() == before


def test_adopt_upstream_without_merge_base_keeps_every_local_price(consumer):
    _dump(consumer.meta / "pricing-overlay.yaml",
          {"prices": {"anthropic": {"claude-a": {"input": 8.0, "output": 8.0}}}})
    ml.adopt_upstream(consumer.framework, consumer.project)
    prices = yaml.safe_load((consumer.meta / "pricing-overlay.yaml").read_text())["prices"]
    assert prices["anthropic"]["claude-a"] == {"input": 8.0, "output": 8.0}


def test_adopt_upstream_refuses_to_overwrite_a_broken_local_file(consumer):
    path = consumer.meta / "pricing-overlay.yaml"
    path.write_text("prices: [unclosed\n", encoding="utf-8")
    with pytest.raises(SyncError):
        ml.adopt_upstream(consumer.framework, consumer.project)
    assert path.read_text(encoding="utf-8") == "prices: [unclosed\n"
    assert not (consumer.meta / "generated").exists()


def test_adopt_upstream_needs_a_local_consumer(consumer, monkeypatch):
    _dump(consumer.config, {"ai-providers": ["Claude"], **GLOBAL})
    with pytest.raises(SystemExit):
        _update(consumer.framework, consumer.project, monkeypatch, adopt_upstream=True)
    assert not (consumer.meta / "generated").exists()


@pytest.mark.parametrize("argv", [["--adopt-upstream"], ["--update-models", "--dry-run"]])
def test_invalid_flag_combinations_are_usage_errors(argv, tmp_path):
    result = subprocess.run(
        [sys.executable, str(_ROOT / "scripts/sync.py"), *argv],
        cwd=tmp_path, capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert list(tmp_path.iterdir()) == []


# --------------------------------------------------------------- doctor (AC 15)

def _library_findings(c, config: dict) -> list[str]:
    return [f.message.split(":")[0]
            for f in model_library_findings(c.project, c.framework, config)]


def test_ac15_doctor_reports_each_problem(consumer):
    config = {"ai-providers": ["Claude"]}
    assert _library_findings(consumer, config) == ["local-library-missing", "mode-report"]

    ml.seed_local_library(consumer.framework, consumer.project)
    assert _library_findings(consumer, config) == ["tier-model-missing", "mode-report"]

    healthy = {**config, "model-library": {
        "entries": [{"id": "claude-gone", "provider": "anthropic"}]}}
    assert _library_findings(consumer, healthy) == ["mode-report"]

    _dump(consumer.framework / "config/pricing-overlay.yaml", {"prices": {}})
    findings = model_library_findings(consumer.project, consumer.framework, healthy)
    assert findings[0].message.startswith("submodule-dirty")
    assert "config/pricing-overlay.yaml" in findings[0].suggestion
    assert "back up" in findings[0].suggestion

    (consumer.meta / "generated/model-registry.json").write_text("[]", encoding="utf-8")
    assert "local-library-corrupt" in _library_findings(consumer, healthy)


# --------------------------------------------------------- schema / template

def test_schema_contract():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((_ROOT / "config/project-config.schema.json").read_text(encoding="utf-8"))
    block = schema["properties"]["model-library"]
    assert block["properties"]["source"]["default"] == "local"
    valid = {"source": "global", "entries": [{"id": "x", "provider": "p"}]}
    jsonschema.validate(valid, block)
    for bad in ({"source": "upstream"}, {"entries": [{"id": "x"}]}, {"unknown": 1}):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(bad, block)


def test_ac16_manager_template_documents_the_library():
    text = (_ROOT / "agents/1-generic/agent-meta-manager.md").read_text(encoding="utf-8")
    assert 'version: "2.3.0"' in text
    section = text.split("## 8d. ", 1)[1].split("\n## 9. ", 1)[0]
    for word in ("**Explain**", "**Manage**", "**Diagnose**", "**Correct**",
                 "--adopt-upstream", "--health", "submodule-dirty", "confirmation", "back up"):
        assert word in section, word
    assert "§8d" in text.split("## 19.", 1)[1]
