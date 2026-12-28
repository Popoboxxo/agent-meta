"""Regression: provider-tier-overrides schema describes tier->model-id mapping (#1762)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "config" / "project-config.schema.json"


def _pto() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["provider-tier-overrides"]


def test_provider_tier_overrides_describes_tier_to_model_id():
    pto = _pto()
    desc = pto["description"]
    inner = pto["additionalProperties"]["description"]
    assert "tier name" in desc.lower()
    assert "model-id" in desc.lower()
    assert "model-overrides.<Provider>.<role>" in desc
    assert "model-overrides.<role>" in desc
    assert "tier-to-model-id" in inner.lower()
    assert "model-id" in inner.lower()


def test_provider_tier_overrides_does_not_describe_role_to_tier():
    pto = _pto()
    combined = (pto["description"] + "\n" + pto["additionalProperties"]["description"]).lower()
    assert "role → tier" not in combined
    assert "role-to-tier" not in combined
