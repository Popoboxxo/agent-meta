"""E-23 / PR 4.1: compact routing line format is the DEFAULT (no opt-in).

The compact block must be capability/config gated through ``routing-overrides.format``
(default ``auto``), NOT through the global ``context-profile`` (W1 / E-29). ``format: json``
is the documented rollback to the legacy render (AC-R1).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.active_set_render import default_config, sync_config
from scripts.lib.agents import build_routing_tool_definitions_for_providers
from scripts.lib.config import _normalize_routing_format, load_config
from scripts.lib.intent_routing import resolve_routing_format
from scripts.lib.io import SyncError

_ROOT = Path(".")
_BASE_VARS: dict = {
    "SE_ENABLED": "false",
    "VALIDATOR_ENABLED": "true",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "DEVELOPER_TIERS_ENABLED": "false",
}


def _claude(config: dict) -> str:
    return build_routing_tool_definitions_for_providers(
        _ROOT, config, dict(_BASE_VARS), providers=["Claude"]
    )["Claude"]


def test_format_auto_is_compact_with_context_profile_full():
    """Default format is compact even without the global compact profile (E-23a/e)."""
    config = {"roles": ["developer", "tester"], "context-profile": "full"}
    body = _claude(config)
    assert not body.lstrip().startswith("{"), "compact must not emit the JSON envelope"
    assert "developer|" in body
    assert config["context-profile"] == "full", "global context profile must stay untouched"


def test_format_json_is_legacy_render():
    """E-23 rollback: routing-overrides.format json restores the old envelope (AC-R1)."""
    body = _claude({"roles": ["developer"], "routing-overrides": {"format": "json"}})
    assert json.loads(body)["tool"]["name"] == "route_intent"


def test_resolve_routing_format_capability_gated():
    assert resolve_routing_format({}, "Claude", route_intent_tool=False) == "compact"
    assert resolve_routing_format({}, "Claude", route_intent_tool=True) == "json"
    assert resolve_routing_format(
        {"routing-overrides": {"format": "off"}}, "Claude", route_intent_tool=False
    ) == "off"
    assert resolve_routing_format(
        {"routing-overrides": {"format": "json"}}, "Claude", route_intent_tool=False
    ) == "json"


def test_invalid_format_raises_instead_of_rendering_json():
    with pytest.raises(SyncError, match="routing-overrides.format"):
        _claude({"roles": ["developer"], "routing-overrides": {"format": "bogus"}})


# ---------------------------------------------------------------------------
# unquoted ``format: off`` is YAML False
# ---------------------------------------------------------------------------

def _write_config(project: Path, body: str) -> Path:
    path = project / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("ai-providers: [Claude]\n" + body, encoding="utf-8")
    return path


def test_unquoted_off_is_loaded_as_off(tmp_path):
    config = load_config(_write_config(tmp_path, "routing-overrides:\n  format: off\n"))
    assert resolve_routing_format(config, "Claude") == "off"


def test_unquoted_off_per_provider_is_read_as_off():
    # Below load_config: the closed JSON schema does not know this block yet.
    config = {"provider-overrides": {"Claude": {"routing-overrides": {"format": False}}, "P": None}}
    _normalize_routing_format(config)
    assert resolve_routing_format(config, "Claude") == "off"


def test_unquoted_on_is_not_a_format(tmp_path):
    config = load_config(_write_config(tmp_path, "routing-overrides:\n  format: on\n"))
    with pytest.raises(SyncError, match="routing-overrides.format"):
        resolve_routing_format(config, "Claude")


# ---------------------------------------------------------------------------
# sync.py: findings, exit codes, no partial writes
# ---------------------------------------------------------------------------

def _tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


@pytest.mark.parametrize("mode", [[], ["--check"], ["--validate"], ["--validate-config-only"]])
@pytest.mark.parametrize("overrides,needles", [
    ("  format: bogus\n  roles:\n    tseter: {priority: 70}\n",
     ["routing.invalid-entry: override: routing-overrides.format: ",
      "routing.unknown-role: override: routing-overrides.roles.tseter: "]),
])
def test_invalid_format_raises_sync_error_before_first_write(tmp_path, mode, overrides, needles):
    config = _write_config(tmp_path, "routing-overrides:\n" + overrides)
    before = _tree_hash(tmp_path)
    result = subprocess.run(
        [sys.executable, "scripts/sync.py", "--config", str(config), *mode],
        cwd=_ROOT, capture_output=True, text=True, timeout=600)
    assert result.returncode == 1, result.stdout[-1500:] + result.stderr[-1500:]
    assert "Traceback" not in result.stderr
    for needle in needles:  # every finding, not only the first
        assert needle in result.stderr
    assert _tree_hash(tmp_path) == before


def _synced(project: Path, overrides: dict | None = None) -> str:
    config = default_config()
    if overrides is not None:
        config["routing-overrides"] = overrides
    sync_config(project, config)
    return (project / "sync.log").read_text(encoding="utf-8")


def test_sync_lists_effective_overrides_as_role_dot_field(tmp_path):
    log = _synced(tmp_path, {"roles": {
        "tester": {"priority": 70, "size_class": "XXL", "intents": ["review"]}}})
    line = next(line for line in log.splitlines() if "routing-overrides  " in line)
    assert line.startswith("[INFO]")
    assert line.endswith("(in effect: tester.intents, tester.priority)")
    assert "[WARN]   routing.invalid-entry: override: routing-overrides.roles.tester.size_class: " in log
    # The lazy detail file shows the same effective values as the inline block.
    detail = (tmp_path / ".claude" / "routing-details.md").read_text(encoding="utf-8")
    section = detail.split("## tester\n", 1)[1].split("\n## ", 1)[0]
    assert "| intents | review |" in section
    assert "| priority | p70 |" in section


def test_sync_without_overrides_prints_no_override_line(tmp_path):
    assert "in effect:" not in _synced(tmp_path)
