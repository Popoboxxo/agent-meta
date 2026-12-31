"""Plugin-vs-catalog selection for MCP servers (SPEC IC-7, AC-12, AC-13).

The decision is capability-driven: a provider's ``external_plugins_file``
names a user-level file and the mapping key that lists installed plugins, the
catalog's ``external-plugin-id-prefix`` ties a server to its plugin id, and
``plugin-preferred: true`` opts the entry into "skip the catalog server while
the plugin is verifiably active". No provider or server name appears in the
code path, so the fixtures below are synthetic.

Precedence, strongest first: ``plugins.<server>.enabled: false`` (absent from
``resolve_active_mcp_servers``) > ``provider-skip`` > plugin preference. Exactly
one decision and one log line per (server, provider) — never two.

Run: python3 -m pytest tests/test_mcp_plugin_preference.py -q
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog  # noqa: E402
from lib.mcp_health import (  # noqa: E402
    SEVERITY_ERROR,
    SEVERITY_INFO,
    check_external_plugin_duplicates,
    validate_mcp_health,
)
from lib.mcp_plugin_preference import (  # noqa: E402
    REASON_PLUGIN_PREFERRED,
    REASON_PROVIDER_SKIP,
    active_plugin_file,
    enabled_plugin_ids,
    resolve_skip_decisions,
    skip_decision,
)
from lib.mcp_provider_config import generate_provider_configs  # noqa: E402
from lib.registry_query import resolve_active_mcp_servers  # noqa: E402

PROVIDER = "SyntheticA"
OTHER_PROVIDER = "SyntheticB"
SERVER = "synth-server"
PREFIX = "synth-server@"
PLUGIN_ID = "synth-server@marketplace"


def _server(**overrides) -> dict:
    entry = {
        "kind": "mcp-server",
        "external-plugin-id-prefix": PREFIX,
        "plugin-preferred": True,
        "connection": {
            "type": "sse",
            "url": "https://synth.example/mcp/sse/",
            "headers": {"X-API-Key": "${SYNTH_KEY}"},
        },
    }
    entry.update(overrides)
    return entry


def _provider_cfg(plugins_path: str = "~/.claude/settings.json") -> dict:
    return {
        "mcp-config": {
            "format": "claude-settings",
            "committed-file": ".mcp.json",
        },
        "external_plugins_file": {
            "path": plugins_path,
            "enabled_key": "enabledPlugins",
        },
    }


def _write_plugins(home: Path, value=True, plugin_id: str = PLUGIN_ID,
                   rel: str = ".claude/settings.json") -> Path:
    path = home / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"enabledPlugins": {plugin_id: value}}), encoding="utf-8"
    )
    return path


def _write_catalog(root: Path, servers: dict) -> None:
    plugins = {name: {**sdef, "kind": "mcp-server"} for name, sdef in servers.items()}
    target = root / "config" / "plugin-catalog.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump({"version": "1.0.0", "plugins": plugins}), encoding="utf-8"
    )


def _lines(log: SyncLog, needle: str) -> list[str]:
    return [line for line in log.infos if needle in line]


# ---------------------------------------------------------------------------
# Detection primitives
# ---------------------------------------------------------------------------

def test_enabled_plugin_ids_none_without_capability(tmp_path):
    assert enabled_plugin_ids({}, tmp_path) is None
    assert enabled_plugin_ids({"external_plugins_file": "not-a-mapping"}, tmp_path) is None


def test_enabled_plugin_ids_none_when_file_missing(tmp_path):
    assert enabled_plugin_ids(_provider_cfg(), tmp_path) is None


def test_enabled_plugin_ids_ignores_disabled_entries(tmp_path):
    _write_plugins(tmp_path, value=False)
    assert enabled_plugin_ids(_provider_cfg(), tmp_path) == set()
    assert active_plugin_file(_server(), _provider_cfg(), tmp_path) is None


def test_enabled_plugin_ids_empty_set_is_detectable_not_none(tmp_path):
    _write_plugins(tmp_path, value=False)
    ids = enabled_plugin_ids(_provider_cfg(), tmp_path)
    assert ids is not None and ids == set()
    assert active_plugin_file(_server(), _provider_cfg(), tmp_path) is None


def test_defective_plugin_file_is_undetectable(tmp_path):
    for index, content in enumerate(
        ("not json", "[1, 2]", '{"enabledPlugins": []}', '{"enabledPlugins": "x"}')
    ):
        home = tmp_path / str(index)
        path = home / ".claude" / "settings.json"
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
        assert enabled_plugin_ids(_provider_cfg(), home) is None
        assert skip_decision(SERVER, _server(), PROVIDER, _provider_cfg(), home) is None


def test_prefix_must_match_the_enabled_id(tmp_path):
    _write_plugins(tmp_path, plugin_id="other-plugin@marketplace")
    assert active_plugin_file(_server(), _provider_cfg(), tmp_path) is None


# ---------------------------------------------------------------------------
# Precedence and the single decision
# ---------------------------------------------------------------------------

def test_provider_skip_wins_over_plugin_preference(tmp_path):
    """IC-7/F6: both keys set -> exactly one decision, the declared one."""
    _write_plugins(tmp_path)
    server = _server(**{"provider-skip": [PROVIDER]})
    decision = skip_decision(SERVER, server, PROVIDER, _provider_cfg(), tmp_path)
    assert decision is not None
    assert decision.reason == REASON_PROVIDER_SKIP
    assert decision.plugin_file == ""


def test_plugin_preference_applies_without_provider_skip(tmp_path):
    _write_plugins(tmp_path)
    decision = skip_decision(SERVER, _server(), PROVIDER, _provider_cfg(), tmp_path)
    assert decision is not None
    assert decision.reason == REASON_PLUGIN_PREFERRED
    assert decision.plugin_file == "~/.claude/settings.json"


def test_disabled_plugin_entry_outranks_the_plugin_path(tmp_path):
    """Precedence level 1: the project disables the server outright."""
    _write_plugins(tmp_path)
    registry = {SERVER: _server()}
    config = {"plugins": {SERVER: {"enabled": False}}, "platforms": []}
    active = resolve_active_mcp_servers(config, tmp_path, tmp_path, registry=registry)
    assert active == []
    assert resolve_skip_decisions(
        registry, active, PROVIDER, _provider_cfg(), tmp_path
    ) == {}


def test_decisions_are_per_provider(tmp_path):
    """Two synthetic providers, two files, two independent outcomes."""
    _write_plugins(tmp_path, rel=".synth-a/settings.json")
    registry = {SERVER: _server()}
    decisions = resolve_skip_decisions(
        registry, [SERVER], PROVIDER, _provider_cfg("~/.synth-a/settings.json"), tmp_path
    )
    assert decisions[SERVER].reason == REASON_PLUGIN_PREFERRED
    absent = resolve_skip_decisions(
        registry, [SERVER], OTHER_PROVIDER, _provider_cfg("~/.synth-b/settings.json"), tmp_path
    )
    assert absent == {}


# ---------------------------------------------------------------------------
# Emission: the catalog entry is not written, and exactly one line is logged
# ---------------------------------------------------------------------------

def _run(tmp_path: Path, provider_cfg: dict | None = None, server: dict | None = None,
         provider: str = PROVIDER, home: Path | None = None) -> tuple[SyncLog, dict]:
    agent_meta_root = tmp_path / "framework"
    project_root = tmp_path / "project"
    project_root.mkdir(parents=True, exist_ok=True)
    _write_catalog(agent_meta_root, {SERVER: server or _server()})
    config = {"mcp-servers": [SERVER], "platforms": []}
    provider_config = {provider: provider_cfg or _provider_cfg()}
    log = SyncLog()
    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider=provider, home=home if home is not None else tmp_path,
    )
    written = json.loads((project_root / ".mcp.json").read_text(encoding="utf-8"))
    return log, written.get("mcpServers", {})


def test_active_plugin_suppresses_the_catalog_entry(tmp_path):
    _write_plugins(tmp_path)
    log, servers = _run(tmp_path)
    assert SERVER not in servers
    preferred = _lines(log, "mcp.plugin-preferred")
    assert len(preferred) == 1
    line = preferred[0]
    assert SERVER in line and PROVIDER in line and "settings.json" in line


def test_absent_plugin_file_keeps_the_catalog_entry(tmp_path):
    log, servers = _run(tmp_path)  # no plugin file written
    assert SERVER in servers
    assert _lines(log, "mcp.plugin-preferred") == []


def test_provider_without_capability_keeps_the_catalog_entry(tmp_path):
    _write_plugins(tmp_path)
    cfg = _provider_cfg()
    del cfg["external_plugins_file"]
    log, servers = _run(tmp_path, provider_cfg=cfg)
    assert SERVER in servers
    assert _lines(log, "mcp.plugin-preferred") == []


def test_provider_skip_and_plugin_preference_log_exactly_one_line(tmp_path):
    _write_plugins(tmp_path)
    log, servers = _run(
        tmp_path, server=_server(**{"provider-skip": [PROVIDER]})
    )
    assert SERVER not in servers
    assert _lines(log, "mcp.plugin-preferred") == []
    assert len(_lines(log, "mcp.provider-skip")) == 1
    decisions = [
        line for line in log.infos
        if "mcp.plugin-preferred" in line or "mcp.provider-skip" in line
    ]
    assert len(decisions) == 1
    # ... and the duplicate WARN must not pile on top of it.
    check_external_plugin_duplicates(
        {SERVER: _server(**{"provider-skip": [PROVIDER]})}, [SERVER],
        {PROVIDER: _provider_cfg()}, log, tmp_path,
    )
    assert log.warnings == []


# ---------------------------------------------------------------------------
# mcp.duplicate-plugin stays the signal for the undecided case
# ---------------------------------------------------------------------------

def test_duplicate_warning_is_suppressed_for_a_preferred_server(tmp_path):
    _write_plugins(tmp_path)
    log = SyncLog()
    check_external_plugin_duplicates(
        {SERVER: _server()}, [SERVER], {PROVIDER: _provider_cfg()}, log, tmp_path
    )
    assert log.warnings == []


def test_duplicate_warning_still_fires_without_plugin_preferred(tmp_path):
    _write_plugins(tmp_path)
    server = _server()
    del server["plugin-preferred"]
    log = SyncLog()
    check_external_plugin_duplicates(
        {SERVER: server}, [SERVER], {PROVIDER: _provider_cfg()}, log, tmp_path
    )
    assert len(log.warnings) == 1
    assert "html" not in log.warnings[0].lower()
    assert "plugin-preferred" in log.warnings[0]


def test_duplicate_warning_is_absent_for_an_inactive_plugin(tmp_path):
    _write_plugins(tmp_path, value=False)
    server = _server()
    del server["plugin-preferred"]
    log = SyncLog()
    check_external_plugin_duplicates(
        {SERVER: server}, [SERVER], {PROVIDER: _provider_cfg()}, log, tmp_path
    )
    assert log.warnings == []


# ---------------------------------------------------------------------------
# --validate: INFO only, never an ERROR
# ---------------------------------------------------------------------------

def _write_providers(root: Path) -> None:
    target = root / "config" / "ai-providers.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        yaml.safe_dump(
            {
                "providers": {
                    PROVIDER: {
                        "external_plugins_file": {
                            "path": "~/.claude/settings.json",
                            "enabled_key": "enabledPlugins",
                        }
                    },
                    OTHER_PROVIDER: {},
                }
            }
        ),
        encoding="utf-8",
    )


def test_validate_reports_plugin_preferred_as_info(tmp_path):
    root = tmp_path / "framework"
    _write_providers(root)
    project = tmp_path / "project"
    project.mkdir()
    _write_plugins(tmp_path)
    findings = validate_mcp_health(
        root, project, {"ai-providers": [PROVIDER, OTHER_PROVIDER]},
        env={"SYNTH_KEY": "synth"}, registry={SERVER: _server()}, active=[SERVER],
        formats=[], home=tmp_path,
    )
    info = [f for f in findings if f[1] == SEVERITY_INFO]
    assert len(info) == 1
    assert SERVER in info[0][2] and PROVIDER in info[0][2]
    assert [f for f in findings if f[1] == SEVERITY_ERROR] == []


def test_validate_stays_silent_when_the_plugin_is_not_detectable(tmp_path):
    root = tmp_path / "framework"
    _write_providers(root)
    project = tmp_path / "project"
    project.mkdir()
    findings = validate_mcp_health(
        root, project, {"ai-providers": [PROVIDER]},
        env={"SYNTH_KEY": "synth"}, registry={SERVER: _server()}, active=[SERVER],
        formats=[], home=tmp_path,
    )
    assert [f for f in findings if f[1] == SEVERITY_INFO] == []


# ---------------------------------------------------------------------------
# AC-13: no provider or server literal in the new code path
# ---------------------------------------------------------------------------

#: Every real provider name of the shipped registry (data, not a code branch).
_REAL_PROVIDERS = tuple(
    yaml.safe_load(
        (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
)
_REAL_SERVERS = tuple(
    yaml.safe_load(
        (_REPO_ROOT / "config" / "plugin-catalog.yaml").read_text(encoding="utf-8")
    )["plugins"]
)


def test_selection_module_contains_no_provider_or_server_literal():
    source = (
        _REPO_ROOT / "scripts" / "lib" / "mcp_plugin_preference.py"
    ).read_text(encoding="utf-8")
    for name in _REAL_PROVIDERS + _REAL_SERVERS:
        assert not re.search(rf'"{re.escape(name)}"', source), name
        assert not re.search(rf"'{re.escape(name)}'", source), name


def test_selection_behaves_identically_for_two_synthetic_providers(tmp_path):
    _write_plugins(tmp_path, rel=".synth-a/settings.json")
    _write_plugins(tmp_path, rel=".synth-b/settings.json")
    registry = {SERVER: _server()}
    first = resolve_skip_decisions(
        registry, [SERVER], PROVIDER, _provider_cfg("~/.synth-a/settings.json"), tmp_path
    )
    second = resolve_skip_decisions(
        registry, [SERVER], OTHER_PROVIDER, _provider_cfg("~/.synth-b/settings.json"), tmp_path
    )
    assert first[SERVER].reason == REASON_PLUGIN_PREFERRED
    assert second[SERVER].reason == REASON_PLUGIN_PREFERRED
    assert first[SERVER].provider == PROVIDER
    assert second[SERVER].provider == OTHER_PROVIDER


@pytest.mark.parametrize("preferred", [True, False])
def test_decision_none_without_prefix(tmp_path, preferred):
    _write_plugins(tmp_path)
    server = _server(**{"plugin-preferred": preferred})
    del server["external-plugin-id-prefix"]
    assert skip_decision(SERVER, server, PROVIDER, _provider_cfg(), tmp_path) is None
