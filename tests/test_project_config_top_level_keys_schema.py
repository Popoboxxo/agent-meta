"""Regression: declared top-level keys in project-config.schema.json (#1765)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "config" / "project-config.schema.json"


def _props() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]


def test_missing_top_level_keys_are_declared():
    props = _props()
    for key in (
        "rules-preset",
        "systems-engineering",
        "test-repo",
        "agent-prompts",
        "tier-presets",
        "environments",
    ):
        assert key in props, f"missing top-level schema property: {key}"


def test_rules_remains_declared():
    assert "rules" in _props()
