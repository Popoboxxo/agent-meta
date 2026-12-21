"""Regression tests for issues #1594-T3 and #1594-T2 (opencode v2 registry).

T3: ``_provider_entry`` fell back to the whole registry dict when the requested
provider was absent, so a *missing* provider looked exactly like a *single*
resolved entry. Every ``pc.get(<entry key>)`` then read the registry root, and
``_owned_committed_file`` could even borrow a foreign entry's value.

T2: the registry key spellings (``cli-files`` kebab-case map vs the resolved
``cli_file`` snake_case value, ``mcp-config``, ``committed-file``) are loader
contract. They are named once as module constants; a local literal typo in one
of them is a silent no-op, so the spellings are asserted here.
"""

import re
from pathlib import Path

from scripts.lib import opencode_v2_config as v2
from scripts.lib.opencode_v2_config import (
    KEY_CLI_FILE,
    KEY_CLI_FILES,
    KEY_COMMITTED_FILE,
    KEY_MCP_CONFIG,
    _provider_entry,
    owns_opencode_surface,
)
from scripts.lib.providers import load_providers_config

_REPO_ROOT = Path(__file__).resolve().parents[1]
_PROVIDER = "Opencode"

_V2_ENTRY = {
    "agent-transform": {"frontmatter-mechanism": v2.V2_FRONTMATTER_MECHANISM},
    "mcp-config": {
        "committed-file": "opencode.json",
        "format": v2.V2_MCP_FORMAT,
        "surface-formats": {"v1": "opencode-json", "v2": v2.V2_MCP_FORMAT},
    },
    "cli_file": "cli.json",
    "cli-files": {"v2": "cli.json"},
}


def test_missing_provider_in_a_registry_yields_no_entry():
    registry = {_PROVIDER: _V2_ENTRY}
    assert _provider_entry(registry, "SomeOtherProvider") == {}


def test_missing_provider_cannot_borrow_another_entrys_mcp_config():
    registry = {_PROVIDER: _V2_ENTRY}
    assert v2.v2_active(registry, "SomeOtherProvider") is False
    assert owns_opencode_surface(registry, "SomeOtherProvider") is False
    assert v2._mcp_config(_provider_entry(registry, "SomeOtherProvider")) == {}


def test_missing_provider_has_no_state_path_owner():
    registry = {_PROVIDER: _V2_ENTRY}
    assert v2._owned_committed_file(_provider_entry(registry, "SomeOtherProvider")) is None


def test_present_provider_and_single_entry_still_resolve():
    registry = {_PROVIDER: _V2_ENTRY}
    assert _provider_entry(registry, _PROVIDER) == _V2_ENTRY
    # Bare-entry shape (documented second calling convention) keeps working.
    assert _provider_entry(_V2_ENTRY, _PROVIDER) == _V2_ENTRY
    assert v2.v2_active(_V2_ENTRY, _PROVIDER) is True
    assert v2.v2_active(registry, _PROVIDER) is True


def test_invalid_inputs_degrade_to_empty_mapping():
    assert _provider_entry(None, _PROVIDER) == {}
    assert _provider_entry({}, _PROVIDER) == {}
    assert _provider_entry({_PROVIDER: "not-a-dict"}, _PROVIDER) == {}


def test_real_registry_entries_are_recognised_per_provider():
    """No registered provider may fall through to the registry-root fallback."""
    registry = load_providers_config(_REPO_ROOT, None)
    for provider in registry:
        entry = _provider_entry(registry, provider)
        assert entry is not registry
        # A resolved entry carries a surface coordinate. `mcp-config` /
        # `settings_file` cover the repo-file providers; a plugin-only target
        # (Hermes, `has_settings: false`, MCP delivered through the opt-in
        # plugin) has neither and proves its entry via `plugin_dir` instead of
        # inventing a file path the harness never reads (W0b, ADR 0016).
        assert (
            KEY_MCP_CONFIG in entry
            or "settings_file" in entry
            or "plugin_dir" in entry
        )


def test_registry_key_constants_match_the_loader_contract():
    v2_project = {"provider-options": {_PROVIDER: {"surface-version": "v2"}}}
    raw = load_providers_config(_REPO_ROOT, v2_project)[_PROVIDER]
    assert KEY_MCP_CONFIG in raw
    assert KEY_COMMITTED_FILE in raw[KEY_MCP_CONFIG]
    assert KEY_CLI_FILES in raw
    # The loader resolves the map value into the flat snake_case key.
    assert raw[KEY_CLI_FILE] == raw[KEY_CLI_FILES]["v2"]


def test_no_local_key_literals_outside_the_constant_block():
    """T2: every read goes through the constants, so spelling cannot drift."""
    source = (_REPO_ROOT / "scripts/lib/opencode_v2_config.py").read_text(encoding="utf-8")
    body = "\n".join(
        line
        for line in source.splitlines()
        if not re.match(r"^(KEY_[A-Z_]+ = )", line)
    )
    for literal in (
        '"mcp-config"',
        '"committed-file"',
        '"cli-files"',
        '"cli_file"',
        '"agent-transform"',
        '"settings_file"',
    ):
        assert literal not in body, literal
