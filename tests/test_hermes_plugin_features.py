"""Opt-in W0b data exports of the Hermes plugin (W0b-T6, IC-7/IC-3).

Covers rules, hooks, MCP metadata and project-config exports: flag gating
(strict bool, inert without the master flag), manifest provenance, reconcile
per feature, and the secret/model-ID guards.

The exports are DATA only -- no Hermes runtime seam is called and no hook/rule
registration is claimed (the runtime contract is unmeasured, O19/`[R-O19]`).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.active_set import compute_active_set  # noqa: E402
from lib.errors import SyncError  # noqa: E402
from lib.hermes_plugin import (  # noqa: E402
    CAPABILITY_EXPORT,
    CAPABILITY_HOOKS,
    CAPABILITY_MCP,
    CAPABILITY_PROJECT_CONFIG,
    CAPABILITY_ROUTES,
    CAPABILITY_RULES,
    CAPABILITY_SKILLS,
    MANAGED_INDEX_NAME,
    PLUGIN_MANIFEST_NAME,
    _project_config_component,
    desired_hermes_plugin_files,
    sync_hermes_plugin,
)
from lib.log import SyncLog  # noqa: E402

_BASE_FLAGS = {
    CAPABILITY_EXPORT: True,
    CAPABILITY_SKILLS: True,
    CAPABILITY_ROUTES: True,
}
_COMPONENT_FLAGS = (
    CAPABILITY_RULES, CAPABILITY_HOOKS, CAPABILITY_MCP, CAPABILITY_PROJECT_CONFIG,
)


def _config(**extra) -> dict:
    config = {
        "agent-meta-version": "2.0.0-beta.17",
        "ai-providers": ["Hermes"],
        "roles": ["developer"],
        "variables": {"PROJECT_NAME": "features", "PROJECT_PREFIX": "ft"},
    }
    config.update(extra)
    return config


def _desired(project: Path, config: dict, capabilities: dict) -> dict[str, bytes]:
    active = compute_active_set(config, _ROOT, project)
    return desired_hermes_plugin_files(
        project, config, {"plugin_dir": ".hermes/plugins"}, capabilities,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )


def _sync(project: Path, config: dict, capabilities: dict) -> SyncLog:
    log = SyncLog()
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, capabilities, log, False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, project),
        provider="Hermes",
    )
    return log


# ---------------------------------------------------------------------------
# Flags
# ---------------------------------------------------------------------------


def test_component_flags_are_strictly_false_in_the_pal():
    caps = yaml.safe_load(
        (_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8")
    )["capabilities"]["Hermes"]
    for flag in _COMPONENT_FLAGS:
        assert caps[flag] is False, f"{flag} must default to false"


def test_default_flags_export_no_reference_data(tmp_path: Path):
    config = _config()
    files = _desired(tmp_path, config, _BASE_FLAGS)
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    assert not any(path.startswith("references/") for path in files if path != PLUGIN_MANIFEST_NAME)
    assert manifest["rules"] == []
    assert manifest["hooks"] == []
    assert manifest["mcp"] == []
    assert manifest["project-config"] is None
    assert manifest["flags"] == {
        "skills": True,
        "routes": True,
        "rules": False,
        "hooks": False,
        "mcp": False,
        "project-config": False,
        "commands": False,
        "dashboard": False,
    }


@pytest.mark.parametrize("flag", _COMPONENT_FLAGS)
def test_component_flag_without_master_is_inert(tmp_path: Path, flag: str):
    config = _config()
    files = _desired(tmp_path, config, {flag: True})
    assert files == {}
    log = _sync(tmp_path, config, {flag: True})
    assert any("is off" in line for line in log.warnings), log.warnings
    assert not (tmp_path / ".hermes").exists()


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


def test_rules_export_writes_references_and_manifest_entries(tmp_path: Path):
    config = _config()
    files = _desired(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])

    rules = manifest["rules"]
    assert rules, "expected framework rules to be exported"
    assert manifest["flags"]["rules"] is True
    for entry in rules:
        assert set(entry) == {"name", "path", "sha256", "source"}
        assert entry["path"].startswith("references/rules/")
        assert entry["source"].startswith("rules/")
        assert files[entry["path"]], entry["path"]
        assert len(entry["sha256"]) == 64

    _sync(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    index = (tmp_path / ".hermes/plugins/agent-meta" / MANAGED_INDEX_NAME).read_text(encoding="utf-8")
    for entry in rules:
        assert entry["path"] in index


def test_rules_export_skips_platform_mcp_bundles(tmp_path: Path):
    config = _config()
    files = _desired(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    assert not any(path.endswith("-mcp.yaml") for path in files)


def test_rules_flag_off_after_a_run_prunes_the_export(tmp_path: Path):
    config = _config()
    _sync(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    plugin_root = tmp_path / ".hermes/plugins/agent-meta"
    assert (plugin_root / "references" / "rules").is_dir()

    remaining = set(_desired(tmp_path, config, _BASE_FLAGS))
    manifest = json.loads(_desired(tmp_path, config, _BASE_FLAGS)[PLUGIN_MANIFEST_NAME])
    assert manifest["rules"] == []
    assert not any(path.startswith("references/rules/") for path in remaining)

    _sync(tmp_path, config, _BASE_FLAGS)
    assert not (plugin_root / "references" / "rules").exists()


# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------


def test_hooks_export_is_data_only(tmp_path: Path):
    config = _config()
    files = _desired(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_HOOKS: True})
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    hooks = manifest["hooks"]
    assert hooks
    for entry in hooks:
        assert entry["path"].startswith("references/hooks/")
        assert entry["source"].startswith("hooks/")
    # No runtime hook registration may be claimed by the export.
    assert "register_hook" not in json.dumps(manifest)


# ---------------------------------------------------------------------------
# MCP (secret-free)
# ---------------------------------------------------------------------------


def test_mcp_export_drops_secrets_and_placeholders(tmp_path: Path):
    config = _config(**{"mcp-servers": ["home-assistant"]})
    files = _desired(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_MCP: True})
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])

    assert manifest["flags"]["mcp"] is True
    mcp = manifest["mcp"]
    assert [entry["name"] for entry in mcp] == ["home-assistant"]
    entry = mcp[0]
    assert entry["transport"] == "sse"
    assert "url" not in entry, "a {{SECRET}}-placeholdered URL must be dropped"
    assert set(entry) <= {"name", "transport", "command", "args", "url"}

    raw = files["references/mcp.json"].decode("utf-8")
    for forbidden in ("env", "headers", "Authorization", "Bearer", "{{"):
        assert forbidden not in raw, forbidden


# ---------------------------------------------------------------------------
# Project config (allowlist)
# ---------------------------------------------------------------------------


def test_project_config_export_is_an_allowlist_subset(tmp_path: Path):
    config = _config(
        **{
            "fleet": {"enabled": True, "url": "https://fleet.example"},
            "variables": {"PROJECT_NAME": "features", "SECRET_TOKEN": "x"},
            "repo_containment": {"enabled": True},
            "allow-committed-secrets": True,
            "platforms": ["linux"],
            "model_range": {"S": {"min": "nano", "max": "balanced"}},
            "tier-preset": "Normal",
            "default-provider": "Hermes",
        }
    )
    exported, payload = _project_config_component(config)
    assert exported is not None and payload is not None
    text = payload.decode("utf-8")
    for forbidden in (
        "fleet", "variables", "repo_containment", "allow-committed-secrets",
        "SECRET_TOKEN", "fleet.example",
    ):
        assert forbidden not in text, forbidden
    assert exported["ai-providers"] == ["Hermes"]
    assert exported["platforms"] == ["linux"]
    assert exported["tier-preset"] == "Normal"


def test_project_config_export_drops_paths_with_home_references():
    config = _config(**{"model_range": {"S": {"min": "nano", "max": "~/x"}}})
    exported, _ = _project_config_component(config)
    assert "model_range" not in (exported or {})


def test_secret_like_value_aborts_the_export():
    config = _config(**{"default-provider": "Authorization: Bearer abc123def456ghi"})
    with pytest.raises(SyncError):
        _project_config_component(config)


# ---------------------------------------------------------------------------
# Containment / provenance
# ---------------------------------------------------------------------------


def test_project_owned_file_under_references_is_untouched(tmp_path: Path):
    config = _config()
    _sync(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    owned = tmp_path / ".hermes/plugins/agent-meta/references/rules/PROJECT.md"
    owned.write_text("project-owned\n", encoding="utf-8")

    log = _sync(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_RULES: True})
    assert owned.read_text(encoding="utf-8") == "project-owned\n"
    assert any("not managed by agent-meta" in line for line in log.warnings)


def test_all_generated_files_are_secret_and_model_id_free(tmp_path: Path):
    config = _config(**{"mcp-servers": ["home-assistant"]})
    capabilities = {
        **_BASE_FLAGS,
        CAPABILITY_RULES: True,
        CAPABILITY_HOOKS: True,
        CAPABILITY_MCP: True,
        CAPABILITY_PROJECT_CONFIG: True,
    }
    files = _desired(tmp_path, config, capabilities)

    # Verbatim rule/hook copies may DOCUMENT a credential scheme (e.g.
    # "Authorization: Bearer <token>"); only an actual token value is a leak.
    secret_patterns = (
        re.compile(r"ghp_[A-Za-z0-9]{20,}"),
        re.compile(r"sk-[A-Za-z0-9]{16,}"),
        re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]{16,}"),
    )
    model_pattern = re.compile(r"\b(claude|gpt|gemini|glm|kimi|sonnet|opus|haiku)[- ]?\d", re.I)
    for path, content in files.items():
        if path.endswith((".json", ".md", ".yaml")):
            text = content.decode("utf-8")
            for pattern in secret_patterns:
                assert not pattern.search(text), (path, pattern.pattern)
    manifest_text = files[PLUGIN_MANIFEST_NAME].decode("utf-8")
    assert not model_pattern.search(manifest_text)


def test_mcp_flag_without_active_servers_reports_inactive(tmp_path: Path):
    config = _config()
    files = _desired(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_MCP: True})
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    assert manifest["mcp"] == []
    assert manifest["flags"]["mcp"] is False
    log = _sync(tmp_path, config, {**_BASE_FLAGS, CAPABILITY_MCP: True})
    assert any("hermes-plugin-mcp" in line and "nothing" in line for line in log.warnings), (
        log.warnings
    )
