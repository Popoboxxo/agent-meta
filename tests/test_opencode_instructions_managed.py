"""Opt-in managed ``instructions`` key of opencode.json (issue #1534).

``provider-options.<P>.instructions`` (files, globs or HTTP(S) URLs) reaches the
v2 managed key set only when the provider sets
``opencode-config-instructions``. Default off means the key is not managed at
all (byte-identical document).

Run: python3 -m pytest tests/test_opencode_instructions_managed.py -v
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import opencode_v2_config, providers  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_INSTRUCTIONS = ["CONTRIBUTING.md", "docs/guidelines/*.md"]


def _v2_provider_config() -> dict:
    registry = copy.deepcopy(providers.load_providers_config(_REPO_ROOT))
    entry = registry["Opencode"]
    entry["surface-version"] = "v2"
    entry["agent-transform"]["frontmatter-mechanism"] = "opencode-native-v2"
    entry["mcp-config"]["format"] = "opencode-json-v2"
    return registry


def _caps(flag: bool) -> dict:
    registry = copy.deepcopy(providers.load_provider_capabilities(_REPO_ROOT))
    registry["Opencode"]["opencode-config-instructions"] = flag
    return registry


def _managed(monkeypatch, flag: bool, options: dict) -> tuple[dict, SyncLog]:
    # Resolve the registry BEFORE patching the loader (a patched loader that
    # calls itself would recurse).
    caps = _caps(flag)
    monkeypatch.setattr(
        providers, "load_provider_capabilities", lambda root: caps,
    )
    log = SyncLog()
    config = {"provider-options": {"Opencode": options}}
    return (
        opencode_v2_config.build_managed_keys(
            config, "Opencode", _v2_provider_config(), _REPO_ROOT, log,
        ),
        log,
    )


def test_flag_off_does_not_manage_the_key(monkeypatch):
    managed, log = _managed(monkeypatch, False, {"instructions": _INSTRUCTIONS})
    assert "instructions" not in managed
    assert any("opencode-config-instructions" in w for w in log.warnings)


def test_flag_on_manages_the_configured_list(monkeypatch):
    managed, log = _managed(monkeypatch, True, {"instructions": _INSTRUCTIONS})
    assert managed["instructions"] == _INSTRUCTIONS
    assert log.warnings == []


def test_absent_option_manages_nothing(monkeypatch):
    managed, log = _managed(monkeypatch, True, {})
    assert "instructions" not in managed
    assert log.warnings == []


@pytest.mark.parametrize(
    "value", [None, "CONTRIBUTING.md", [], [""], ["ok", 3]],
)
def test_invalid_value_warns_and_manages_nothing(monkeypatch, value):
    managed, log = _managed(monkeypatch, True, {"instructions": value})
    assert "instructions" not in managed
    if value is not None:
        assert log.warnings


def test_non_v2_surface_manages_nothing(monkeypatch):
    """The key belongs to the v2 managed set: a v1 surface returns {}."""
    caps = _caps(True)
    monkeypatch.setattr(
        providers, "load_provider_capabilities", lambda root: caps,
    )
    registry = copy.deepcopy(providers.load_providers_config(
        _REPO_ROOT,
        {"provider-options": {"Opencode": {"surface-version": "v1"}}},
    ))
    config = {"provider-options": {"Opencode": {"instructions": _INSTRUCTIONS}}}
    assert opencode_v2_config.build_managed_keys(
        config, "Opencode", registry, _REPO_ROOT, SyncLog(),
    ) == {}
