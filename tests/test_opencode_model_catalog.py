"""Tests for scripts.lib.opencode_model_catalog (#1609, IC-5, AC4/AC8).

Network-free: the runtime probe is driven through a fake ``shutil.which`` /
``subprocess.run``, the project file is a ``tmp_path`` fixture. Every write
assertion inspects the resulting bytes, so the canonical-JSON guard and the
idempotency contract are pinned directly.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts.lib import opencode_model_catalog as omc
from scripts.lib.errors import SyncError
from scripts.lib.provider_catalog import CatalogEntry, ProviderCatalog

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT / "config" / "project-config.schema.json"
EXAMPLE_FILES = (
    REPO_ROOT / "templates" / "configs" / "project.yaml.example",
    REPO_ROOT / "howto" / "configs" / "project.yaml.example",
)

OPC_CONFIG = {
    "settings_file": "opencode.json",
    "mcp-config": {"committed-file": "opencode.json"},
    "catalog-namespaces": ["opencode-go", "commandcode"],
    "catalog-write-target": "providers-models",
}


# -- Helpers ------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_runtime_cli(monkeypatch):
    """Never run a real ``opencode models``: tests that need it patch explicitly."""
    monkeypatch.setattr(omc.shutil, "which", lambda _name: None)


def _canonical_text(document: dict) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _write_json(path: Path, document: dict) -> None:
    path.write_text(_canonical_text(document), encoding="utf-8")


BASE_DOCUMENT = {
    "providers": {
        "commandcode": {
            "models": {"claude-opus-4.8": {"name": "Claude Opus 4.8"}}
        },
        "opencode-go": {"models": {}},
        "other": {"models": {"x": {"name": "X"}}},
    }
}


def _entry(raw_id: str, provider: str, **kwargs) -> CatalogEntry:
    namespace = provider
    model_id = f"{namespace}/{raw_id}" if namespace else raw_id
    kwargs.setdefault("name", raw_id)
    return CatalogEntry(
        id=model_id,
        raw_id=raw_id,
        name=kwargs.pop("name"),
        provider=namespace,
        **kwargs,
    )


def _catalog(models: list[CatalogEntry], provider: str = "Opencode") -> ProviderCatalog:
    return ProviderCatalog(
        provider=provider,
        source="modelsdev",
        sources=["modelsdev"],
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


def _three_missing_entries() -> list[CatalogEntry]:
    return [
        _entry("claude-opus-4.9", "commandcode", name="Claude Opus 4.9"),
        _entry("agent.v2:beta", "commandcode", name="Agent V2 Beta"),
        _entry("kimi-k2.6", "opencode-go", name="Kimi K2.6"),
    ]


def _hotload(
    root: Path,
    provider_config: dict | None = None,
    catalogs=None,
    project_config: dict | None = None,
    **kwargs,
):
    return omc.hotload_provider_models(
        root,
        "Opencode",
        dict(provider_config or OPC_CONFIG),
        catalogs if catalogs is not None else [_catalog(_three_missing_entries())],
        project_config=(
            project_config
            if project_config is not None
            else {"model-catalog-hotload": True}
        ),
        **kwargs,
    )


# -- probe_runtime (P3) -------------------------------------------------------


def test_probe_runtime_parses_cli_lines_and_splits_at_first_slash(monkeypatch):
    captured: dict = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured.update(kwargs)
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=(
                "opencode-go/kimi-k2.6\n"
                "commandcode/claude-opus-4.9\n"
                "broken-line\n"
                "\n"
            ),
            stderr="",
        )

    monkeypatch.setattr(omc.shutil, "which", lambda _name: "/usr/bin/opencode")
    monkeypatch.setattr(omc.subprocess, "run", fake_run)

    result = omc.probe_runtime(Path("/nonexistent"), dict(OPC_CONFIG))

    assert result.models == [
        ("opencode-go", "kimi-k2.6"),
        ("commandcode", "claude-opus-4.9"),
    ]
    assert result.origin == "cli"
    assert result.error is None
    assert captured["args"] == ["/usr/bin/opencode", "models"]
    assert captured["timeout"] == 5.0
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"


def test_probe_runtime_skips_lines_with_leading_whitespace(monkeypatch):
    monkeypatch.setattr(omc.shutil, "which", lambda _name: "/usr/bin/opencode")
    monkeypatch.setattr(
        omc.subprocess,
        "run",
        lambda args, **kwargs: subprocess.CompletedProcess(
            args, 0, stdout="  opencode-go/x\nservice/line\n", stderr=""
        ),
    )
    monkeypatch.setattr(omc, "_probe_project_file", lambda *_a, **_k: [])

    result = omc.probe_runtime(Path("/nonexistent"), dict(OPC_CONFIG))

    assert result.models == [("service", "line")]
    assert result.origin == "cli"


@pytest.mark.parametrize(
    "error",
    [
        subprocess.TimeoutExpired(cmd="opencode", timeout=5.0),
        FileNotFoundError("opencode"),
        PermissionError("opencode"),
    ],
)
def test_probe_runtime_cli_errors_never_raise(monkeypatch, error):
    def boom(_args, **_kwargs):
        raise error

    monkeypatch.setattr(omc.shutil, "which", lambda _name: "/usr/bin/opencode")
    monkeypatch.setattr(omc.subprocess, "run", boom)

    result = omc.probe_runtime(Path("/nonexistent"), dict(OPC_CONFIG))

    assert result.models == []
    assert result.origin == "none"
    assert result.error == "no runtime catalog"


def test_probe_runtime_falls_back_to_project_file(monkeypatch, tmp_path):
    monkeypatch.setattr(omc.shutil, "which", lambda _name: None)
    _write_json(
        tmp_path / "opencode.json",
        {
            "providers": {
                "opencode-go": {"models": {"kimi-k2.6": {"name": "Kimi"}}},
                "commandcode": {"models": {"claude-opus-4.9": {"name": "Opus"}}},
            }
        },
    )

    result = omc.probe_runtime(tmp_path, dict(OPC_CONFIG))

    assert result.origin == "project-file"
    assert result.error is None
    assert result.models == [
        ("opencode-go", "kimi-k2.6"),
        ("commandcode", "claude-opus-4.9"),
    ]


def test_probe_runtime_uses_the_configured_command(monkeypatch, tmp_path):
    searched: list[str] = []

    def fake_which(name):
        searched.append(name)
        return None

    monkeypatch.setattr(omc.shutil, "which", fake_which)

    omc.probe_runtime(tmp_path, dict(OPC_CONFIG), command="opencode-canary")

    assert searched == ["opencode-canary"]


def test_probe_runtime_without_cli_and_without_file_reports_none(tmp_path, monkeypatch):
    monkeypatch.setattr(omc.shutil, "which", lambda _name: None)

    result = omc.probe_runtime(tmp_path, dict(OPC_CONFIG))

    assert result.models == []
    assert result.origin == "none"
    assert result.error == "no runtime catalog"


# -- resolve_settings_target --------------------------------------------------


@pytest.mark.parametrize("name", ["opencode.json", "opencode.jsonc"])
def test_resolve_settings_target_accepts_json_and_jsonc(tmp_path, name):
    (tmp_path / name).write_text("{}\n", encoding="utf-8")
    cfg = dict(OPC_CONFIG, settings_file=name)

    assert omc.resolve_settings_target(tmp_path, cfg) == tmp_path / name


@pytest.mark.parametrize("name", ["opencode.yaml", "opencode.toml"])
def test_resolve_settings_target_rejects_unsupported_formats(tmp_path, name):
    (tmp_path / name).write_text("", encoding="utf-8")
    cfg = dict(OPC_CONFIG, settings_file=name)

    assert omc.resolve_settings_target(tmp_path, cfg) is None


def test_resolve_settings_target_uses_committed_mcp_file(tmp_path):
    (tmp_path / "mcp.json").write_text("{}\n", encoding="utf-8")
    cfg = dict(
        OPC_CONFIG,
        settings_file="opencode.toml",
        **{"mcp-config": {"committed-file": "mcp.json"}},
    )

    assert omc.resolve_settings_target(tmp_path, cfg) == tmp_path / "mcp.json"


def test_resolve_settings_target_without_suffix_defaults_to_jsonc(tmp_path):
    (tmp_path / "opencode.jsonc").write_text("{}\n", encoding="utf-8")
    cfg = dict(OPC_CONFIG, settings_file="opencode")

    assert omc.resolve_settings_target(tmp_path, cfg) == tmp_path / "opencode.jsonc"


def test_resolve_settings_target_missing_file_is_none(tmp_path):
    assert omc.resolve_settings_target(tmp_path, dict(OPC_CONFIG)) is None


# -- Opt-in gate --------------------------------------------------------------


def test_hotload_disabled_does_no_file_io(tmp_path, monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("no file I/O allowed without the opt-in")

    monkeypatch.setattr(omc, "read_json_lenient", forbidden)
    monkeypatch.setattr(omc, "write_checked", forbidden)

    result = _hotload(tmp_path, project_config={})

    assert result.enabled is False
    assert result.written_ids == []
    assert result.skipped_reason is None
    assert result.error is None


def test_hotload_requires_literal_true(tmp_path):
    result = _hotload(tmp_path, project_config={"model-catalog-hotload": "yes"})

    assert result.enabled is False


# -- AC4 core -----------------------------------------------------------------


def test_hotload_writes_three_full_keys_and_is_idempotent(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)

    result = _hotload(tmp_path)

    assert result.enabled is True
    assert result.error is None
    assert result.target_file == "opencode.json"
    assert sorted(result.written_ids) == sorted(
        [
            "commandcode/claude-opus-4.9",
            "commandcode/agent.v2:beta",
            "opencode-go/kimi-k2.6",
        ]
    )

    document = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    commandcode = document["providers"]["commandcode"]["models"]
    assert commandcode["claude-opus-4.8"] == {"name": "Claude Opus 4.8"}
    assert commandcode["claude-opus-4.9"] == {"name": "Claude Opus 4.9"}
    # The dotted/colon id is ONE key, never a nested object.
    assert commandcode["agent.v2:beta"] == {"name": "Agent V2 Beta"}
    assert document["providers"]["opencode-go"]["models"]["kimi-k2.6"] == {
        "name": "Kimi K2.6"
    }
    assert document["providers"]["other"] == BASE_DOCUMENT["providers"]["other"]

    before = (tmp_path / "opencode.json").read_bytes()
    second = _hotload(tmp_path)

    assert second.written_ids == []
    assert (tmp_path / "opencode.json").read_bytes() == before


def test_hotload_value_object_follows_p2(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    entries = [
        _entry(
            "with-prices",
            "commandcode",
            name="With Prices",
            context_length=200000,
            input_cost=1.5,
            output_cost=6.0,
        ),
        _entry(
            "only-input-price",
            "commandcode",
            name="Only Input",
            input_cost=1.5,
        ),
    ]

    _hotload(tmp_path, catalogs=[_catalog(entries)])

    document = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    models = document["providers"]["commandcode"]["models"]
    assert models["with-prices"] == {
        "name": "With Prices",
        "cost": {"input": 1.5, "output": 6.0},
    }
    # cost needs input AND output -> the partner is missing, the block is dropped.
    assert models["only-input-price"] == {"name": "Only Input"}


def test_model_value_limit_requires_context_and_output():
    assert omc._model_value(
        name="M", context_length=1000, output_limit=None, input_cost=None, output_cost=None
    ) == {"name": "M"}
    assert omc._model_value(
        name="M", context_length=1000, output_limit=500, input_cost=None, output_cost=None
    ) == {"name": "M", "limit": {"context": 1000, "output": 500}}
    assert omc._model_value(
        name="M", context_length=None, output_limit=500, input_cost=None, output_cost=None
    ) == {"name": "M"}


# -- Skipped namespaces / blocks ---------------------------------------------


def test_hotload_skips_missing_provider_block(tmp_path):
    document = {
        "providers": {
            "commandcode": {"models": {}},
            "other": {"models": {}},
        }
    }
    _write_json(tmp_path / "opencode.json", document)

    result = _hotload(tmp_path)

    assert result.written_ids == ["commandcode/claude-opus-4.9", "commandcode/agent.v2:beta"]
    assert result.skipped_reason == "provider-block-missing: opencode-go"
    written = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    assert "opencode-go" not in written["providers"]


def test_hotload_without_any_matching_block_writes_nothing(tmp_path):
    _write_json(tmp_path / "opencode.json", {"providers": {"other": {"models": {}}}})

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert "provider-block-missing: opencode-go" in result.skipped_reason
    assert "provider-block-missing: commandcode" in result.skipped_reason


def test_hotload_allowlist_writes_only_named_namespace(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    cfg = dict(OPC_CONFIG, **{"catalog-write-target": ["providers-models:commandcode"]})

    result = _hotload(tmp_path, provider_config=cfg)

    assert result.written_ids == [
        "commandcode/claude-opus-4.9",
        "commandcode/agent.v2:beta",
    ]
    document = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    assert document["providers"]["opencode-go"]["models"] == {}


def test_hotload_accepts_a_full_registry_document(tmp_path):
    """T4 passes the whole ai-providers document; the provider name resolves it."""
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    registry_document = {
        "providers": {
            "Claude": {"settings_file": ".claude/settings.json"},
            "Opencode": dict(OPC_CONFIG),
        }
    }

    result = _hotload(tmp_path, provider_config=registry_document)

    assert len(result.written_ids) == 3
    assert result.target_file == "opencode.json"


def test_hotload_comma_separated_write_target_is_accepted(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    cfg = dict(
        OPC_CONFIG,
        **{"catalog-write-target": "providers-models:commandcode,providers-models:opencode-go"},
    )

    result = _hotload(tmp_path, provider_config=cfg)

    assert len(result.written_ids) == 3


def test_hotload_invalid_write_target(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    cfg = dict(OPC_CONFIG, **{"catalog-write-target": "providers-everything"})

    result = _hotload(tmp_path, provider_config=cfg)

    assert result.written_ids == []
    assert result.skipped_reason == "invalid write target: providers-everything"


def test_hotload_without_write_target(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    cfg = dict(OPC_CONFIG)
    cfg.pop("catalog-write-target")

    result = _hotload(tmp_path, provider_config=cfg)

    assert result.written_ids == []
    assert result.skipped_reason == "no write target declared"


def test_hotload_allowlist_namespace_not_configured(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    cfg = dict(
        OPC_CONFIG,
        **{
            "catalog-namespaces": ["opencode-go"],
            "catalog-write-target": ["providers-models:commandcode"],
        },
    )

    result = _hotload(tmp_path, provider_config=cfg)

    assert result.written_ids == []
    assert result.skipped_reason == "namespace not configured: commandcode"


def test_hotload_skips_ids_known_to_the_runtime_cli(tmp_path, monkeypatch):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    monkeypatch.setattr(omc.shutil, "which", lambda _name: "/usr/bin/opencode")
    monkeypatch.setattr(
        omc.subprocess,
        "run",
        lambda args, **kwargs: subprocess.CompletedProcess(
            args, 0, stdout="commandcode/claude-opus-4.9\n", stderr=""
        ),
    )

    result = _hotload(tmp_path)

    assert "commandcode/claude-opus-4.9" not in result.written_ids
    assert "commandcode/agent.v2:beta" in result.written_ids


# -- Format guard (never a rewrite) ------------------------------------------


def test_hotload_reports_unsupported_settings_format(tmp_path):
    (tmp_path / "opencode.toml").write_text("[providers]\n", encoding="utf-8")
    cfg = dict(OPC_CONFIG, settings_file="opencode.toml")
    cfg["mcp-config"] = {"committed-file": "opencode.toml"}

    result = _hotload(tmp_path, provider_config=cfg)

    assert result.written_ids == []
    assert result.skipped_reason == "unsupported settings format"


def test_hotload_reports_missing_settings_file(tmp_path):
    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "no settings file"


def test_hotload_reports_unparseable_settings_file(tmp_path):
    (tmp_path / "opencode.json").write_text("{not json", encoding="utf-8")

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "unparseable settings file"


def test_hotload_reports_bom(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text("\ufeff" + _canonical_text(BASE_DOCUMENT), encoding="utf-8")

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "bom-present"
    assert path.read_text(encoding="utf-8").startswith("\ufeff")


def test_hotload_reports_jsonc_comments(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text("// keep me\n" + _canonical_text(BASE_DOCUMENT), encoding="utf-8")

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "jsonc-comments-present"
    assert "// keep me" in path.read_text(encoding="utf-8")


def test_hotload_reports_trailing_comma(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text(
        _canonical_text(BASE_DOCUMENT).replace(
            '"models": {}', '"models": {},'
        ),
        encoding="utf-8",
    )

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "trailing-comma-present"


def test_hotload_reports_non_canonical_formatting(tmp_path):
    path = tmp_path / "opencode.json"
    path.write_text(json.dumps(BASE_DOCUMENT, indent=4) + "\n", encoding="utf-8")

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.skipped_reason == "formatting-not-canonical"


def test_hotload_skips_namespace_owned_by_project_option(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    v2_cfg = dict(OPC_CONFIG)
    v2_cfg["agent-transform"] = {"frontmatter-mechanism": "opencode-native-v2"}
    v2_cfg["mcp-config"] = {
        "committed-file": "opencode.json",
        "format": "opencode-json-v2",
    }
    project_config = {
        "model-catalog-hotload": True,
        "provider-options": {"Opencode": {"providers": {"commandcode": {"models": {}}}}},
    }

    result = _hotload(tmp_path, provider_config=v2_cfg, project_config=project_config)

    assert result.written_ids == ["opencode-go/kimi-k2.6"]
    assert result.skipped_reason == "provider-owned-by-project-option"


def test_hotload_secret_scan_failure_leaves_file_untouched(tmp_path, monkeypatch):
    path = tmp_path / "opencode.json"
    _write_json(path, BASE_DOCUMENT)
    before = path.read_bytes()

    def boom(*_args, **_kwargs):
        raise SyncError("Secret detected in committed file 'opencode.json': api-key")

    monkeypatch.setattr(omc, "write_checked", boom)

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.error is not None
    assert result.error.startswith("secret-scan-failed: ")
    assert "Secret detected" in result.error
    assert path.read_bytes() == before


def test_hotload_reports_writer_oserror(tmp_path, monkeypatch):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)

    def boom(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(omc, "write_checked", boom)

    result = _hotload(tmp_path)

    assert result.written_ids == []
    assert result.error == "write-failed: disk full"


def test_hotload_calls_the_optional_backup_hook(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    seen: list[Path] = []

    _hotload(tmp_path, backup=lambda path: seen.append(path) or str(path))

    assert seen == [tmp_path / "opencode.json"]


# -- JSON pointer state (no dotted paths) ------------------------------------


@pytest.mark.parametrize("raw_id", ["agent.v2:beta", "ns/sub", "tilde~id", "a.b/c:d~e"])
def test_pointer_helpers_keep_the_raw_id_as_one_key(raw_id):
    document: dict = {"providers": {"ns": {"models": {}}}}

    assert omc._set_model_pointer(document, "ns", raw_id, {"name": raw_id}) is True
    assert document["providers"]["ns"]["models"][raw_id] == {"name": raw_id}
    assert omc._get_model_pointer(document, "ns", raw_id) == {"name": raw_id}
    assert list(document["providers"]["ns"]["models"]) == [raw_id]


def test_pointer_helpers_report_missing_and_foreign_shapes():
    document: dict = {"providers": {"ns": {"models": {"a": 1}}}}

    assert omc._get_model_pointer(document, "ns", "missing") is omc._ABSENT
    assert omc._get_model_pointer(document, "absent", "a") is omc._ABSENT
    assert omc._set_model_pointer(document, "absent", "a", 1) is False
    assert omc._set_model_pointer({"providers": {"ns": {"models": []}}}, "ns", "a", 1) is False


def test_state_keys_are_json_pointers_with_escaped_tokens(tmp_path):
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)
    entries = [
        _entry("agent.v2:beta", "commandcode"),
        _entry("ns/sub", "commandcode"),
        _entry("tilde~id", "commandcode"),
    ]

    _hotload(tmp_path, catalogs=[_catalog(entries)])

    state_path = tmp_path / ".opencode" / "agent-meta-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    pointers = set(state["model_catalog"])

    assert "/providers/commandcode/models/agent.v2:beta" in pointers
    assert "/providers/commandcode/models/ns~1sub" in pointers
    assert "/providers/commandcode/models/tilde~0id" in pointers
    assert all(not pointer.startswith("providers.") for pointer in pointers)


def test_writer_never_calls_the_dotted_path_helpers(tmp_path, monkeypatch):
    from scripts.lib import opencode_v2_config as v2

    def forbidden(*_args, **_kwargs):
        raise AssertionError("dotted-path helper must never see a model pointer")

    monkeypatch.setattr(v2, "_get_path", forbidden)
    monkeypatch.setattr(v2, "_set_path", forbidden)
    monkeypatch.setattr(v2, "_delete_path", forbidden)
    _write_json(tmp_path / "opencode.json", BASE_DOCUMENT)

    result = _hotload(tmp_path)

    assert len(result.written_ids) == 3


# -- Config contract ---------------------------------------------------------


def test_schema_declares_model_catalog_hotload():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    block = schema["properties"]["model-catalog-hotload"]

    assert block["type"] == "boolean"
    assert block["default"] is False


@pytest.mark.parametrize("example", EXAMPLE_FILES, ids=lambda path: path.parent.name)
def test_examples_document_the_opt_in(example):
    text = example.read_text(encoding="utf-8")

    assert "# model-catalog-hotload: false" in text
