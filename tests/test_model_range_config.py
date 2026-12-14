"""Tests for the model_range tier vocabulary, clamp and preset normalization.

Covers IC-3 (S1-T1): tier rank over the single ``_TIER_SEQUENCE`` ladder,
tier clamping into ``[min, max]``, inward preset normalization of brackets,
``resolve_bracket`` config lookup and the P2 recommendation table contract.
Pure unit tests, no filesystem writes, no provider-name branches.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from scripts.lib import provider_transform, tier_mapping
from scripts.lib.io import _load_yaml_or_json
from scripts.lib.tier_mapping import (
    MODEL_RANGE_DEFAULT,
    MODEL_RANGE_SIZES,
    TIER_RANK,
    _KNOWN_TIERS,
    _TIER_SEQUENCE,
    clamp_tier_to_range,
    load_tier_presets,
    normalize_bracket_to_preset,
    resolve_bracket,
    tier_rank,
)

REPO_ROOT = Path(__file__).parent.parent

_PORTABLE_TIERS = {"nano", "fast", "balanced", "powerful", "max"}


# ---------------------------------------------------------------------------
# Rank matrix
# ---------------------------------------------------------------------------

def test_tier_rank_matrix() -> None:
    assert tier_rank("nano") == 0
    assert tier_rank("ultra") == 5
    assert tier_rank("bogus") is None


def test_tier_rank_follows_tier_sequence() -> None:
    """Rank is derived exclusively from _TIER_SEQUENCE, never a second table."""
    assert TIER_RANK == {tier: i for i, tier in enumerate(_TIER_SEQUENCE)}
    for index, tier in enumerate(_TIER_SEQUENCE):
        assert tier_rank(tier) == index
    assert set(TIER_RANK) == _KNOWN_TIERS


# ---------------------------------------------------------------------------
# Clamp matrix
# ---------------------------------------------------------------------------

def test_clamp_in_range_is_identity() -> None:
    assert clamp_tier_to_range("balanced", "fast", "powerful") == "balanced"


def test_clamp_below_min_moves_up() -> None:
    assert clamp_tier_to_range("nano", "fast", "powerful") == "fast"


def test_clamp_above_max_moves_down() -> None:
    assert clamp_tier_to_range("max", "nano", "balanced") == "balanced"


def test_clamp_min_equals_max_is_pin() -> None:
    assert clamp_tier_to_range("balanced", "powerful", "powerful") == "powerful"
    assert clamp_tier_to_range("nano", "powerful", "powerful") == "powerful"


def test_clamp_unknown_tier_passes_through() -> None:
    assert clamp_tier_to_range("bogus", "fast", "powerful") == "bogus"
    assert clamp_tier_to_range("concrete-model-id", "fast", "powerful") == "concrete-model-id"


def test_clamp_unknown_bounds_pass_through() -> None:
    assert clamp_tier_to_range("balanced", "bogus", "powerful") == "balanced"
    assert clamp_tier_to_range("balanced", "fast", "bogus") == "balanced"


# ---------------------------------------------------------------------------
# Preset normalization (inward)
# ---------------------------------------------------------------------------

def _preset_tiers(name: str) -> set[str]:
    return set((load_tier_presets(REPO_ROOT).get(name, {}) or {}).get("tiers", {}))


def test_normalize_cheap_unchanged_for_portable_bracket() -> None:
    assert normalize_bracket_to_preset("nano", "max", _preset_tiers("Cheap")) == (
        "nano",
        "max",
    )


def test_normalize_cheap_pulls_upper_bound_inward() -> None:
    assert normalize_bracket_to_preset("balanced", "ultra", _preset_tiers("Cheap")) == (
        "balanced",
        "max",
    )


def test_normalize_cheap_empty_bracket_returns_none() -> None:
    assert normalize_bracket_to_preset("ultra", "ultra", _preset_tiers("Cheap")) is None


def test_normalize_normal_unchanged() -> None:
    assert normalize_bracket_to_preset("fast", "balanced", _preset_tiers("Normal")) == (
        "fast",
        "balanced",
    )


def test_normalize_invalid_bracket_returns_none() -> None:
    cheap = _preset_tiers("Cheap")
    assert normalize_bracket_to_preset("bogus", "max", cheap) is None
    assert normalize_bracket_to_preset("max", "nano", cheap) is None
    assert normalize_bracket_to_preset("balanced", "max", set()) is None


# ---------------------------------------------------------------------------
# resolve_bracket
# ---------------------------------------------------------------------------

def test_resolve_bracket_missing_key_returns_none() -> None:
    assert resolve_bracket({}, "M") is None
    assert resolve_bracket({"model_range": {}}, "M") is None
    assert resolve_bracket({"model_range": MODEL_RANGE_DEFAULT}, None) is None


def test_resolve_bracket_full_block() -> None:
    assert resolve_bracket({"model_range": MODEL_RANGE_DEFAULT}, "S") == (
        "nano",
        "balanced",
    )
    assert resolve_bracket({"model_range": MODEL_RANGE_DEFAULT}, "M") == (
        "fast",
        "powerful",
    )
    assert resolve_bracket({"model_range": MODEL_RANGE_DEFAULT}, "L") == (
        "balanced",
        "max",
    )
    assert resolve_bracket({"model_range": MODEL_RANGE_DEFAULT}, "XL") == (
        "powerful",
        "max",
    )


def test_resolve_bracket_sparse_block() -> None:
    config = {"model_range": {"M": {"min": "fast", "max": "powerful"}}}
    assert resolve_bracket(config, "M") == ("fast", "powerful")
    assert resolve_bracket(config, "S") is None
    assert resolve_bracket(config, "L") is None
    assert resolve_bracket(config, "XL") is None


def test_resolve_bracket_malformed_entry_returns_none() -> None:
    assert resolve_bracket({"model_range": "nope"}, "M") is None
    assert resolve_bracket({"model_range": {"M": "fast"}}, "M") is None
    assert resolve_bracket({"model_range": {"M": {"min": "fast"}}}, "M") is None


# ---------------------------------------------------------------------------
# MODEL_RANGE_DEFAULT contract (P2/P3)
# ---------------------------------------------------------------------------

def test_model_range_default_exact_p2_table() -> None:
    assert MODEL_RANGE_DEFAULT == {
        "S": {"min": "nano", "max": "balanced"},
        "M": {"min": "fast", "max": "powerful"},
        "L": {"min": "balanced", "max": "max"},
        "XL": {"min": "powerful", "max": "max"},
    }


def test_model_range_sizes_and_default_keys_match() -> None:
    assert MODEL_RANGE_SIZES == ("S", "M", "L", "XL")
    assert tuple(MODEL_RANGE_DEFAULT) == MODEL_RANGE_SIZES


def test_model_range_default_monotone_in_min_and_max() -> None:
    min_ranks = [tier_rank(MODEL_RANGE_DEFAULT[size]["min"]) for size in MODEL_RANGE_SIZES]
    max_ranks = [tier_rank(MODEL_RANGE_DEFAULT[size]["max"]) for size in MODEL_RANGE_SIZES]
    assert all(rank is not None for rank in min_ranks + max_ranks)
    assert min_ranks == sorted(min_ranks)
    assert max_ranks == sorted(max_ranks)


def test_model_range_default_only_preset_portable_tiers() -> None:
    for size in MODEL_RANGE_SIZES:
        bracket = MODEL_RANGE_DEFAULT[size]
        assert bracket["min"] in _KNOWN_TIERS
        assert bracket["max"] in _KNOWN_TIERS
        assert bracket["min"] in _PORTABLE_TIERS
        assert bracket["max"] in _PORTABLE_TIERS
        assert bracket["min"] != "ultra"
        assert bracket["max"] != "ultra"
        assert tier_rank(bracket["min"]) <= tier_rank(bracket["max"])


# ---------------------------------------------------------------------------
# Drift guard: second tier vocabulary in provider_transform
# ---------------------------------------------------------------------------

def test_provider_transform_known_tier_tokens_match_tier_mapping() -> None:
    assert provider_transform._KNOWN_TIER_TOKENS == tier_mapping._KNOWN_TIERS


# ---------------------------------------------------------------------------
# Validator _validate_model_range (S1-T2, IC-2/IC-3, plan decision P4)
# ---------------------------------------------------------------------------

def _validate_model_range(config: dict, config_path: Path) -> None:
    from scripts.lib.config import _validate_model_range as validate

    validate(config, config_path)


def _expect_validator_error(capsys, config: dict, code: str) -> str:
    with pytest.raises(SystemExit) as excinfo:
        _validate_model_range(config, Path("project.yaml"))
    assert excinfo.value.code == 1
    stderr = capsys.readouterr().err
    assert f"ERROR: project.yaml: {code}:" in stderr, stderr
    return stderr


def _expect_validator_ok(capsys, config: dict) -> str:
    _validate_model_range(config, Path("project.yaml"))
    stderr = capsys.readouterr().err
    assert stderr == "", stderr
    return stderr


@pytest.mark.parametrize(
    "model_range",
    [
        "nano",
        ["S"],
        None,
        {"M": "fast"},
        {"M": {"min": "fast"}},
        {"M": {"min": "fast", "max": 3}},
    ],
)
def test_validator_invalid_shape_rejected(capsys, model_range) -> None:
    stderr = _expect_validator_error(
        capsys, {"model_range": model_range}, "model-range.invalid"
    )
    assert "model_range" in stderr


@pytest.mark.parametrize("size_key", ["M ", "XXL", "s"])
def test_validator_unknown_size_key_rejected(capsys, size_key) -> None:
    config = {"model_range": {size_key: {"min": "fast", "max": "powerful"}}}
    stderr = _expect_validator_error(capsys, config, "model-range.size-unknown")
    assert repr(size_key) in stderr


@pytest.mark.parametrize(
    "bracket",
    [
        {"min": "turbo", "max": "max"},
        {"min": "fast", "max": "bogus"},
    ],
)
def test_validator_unknown_tier_rejected(capsys, bracket) -> None:
    config = {"model_range": {"M": bracket}}
    _expect_validator_error(capsys, config, "model-range.tier-unknown")


def test_validator_min_above_max_names_size(capsys) -> None:
    config = {"model_range": {"M": {"min": "powerful", "max": "balanced"}}}
    stderr = _expect_validator_error(capsys, config, "model-range.min-above-max")
    assert "M" in stderr


def test_validator_non_monotone_names_both_sizes(capsys) -> None:
    config = {
        "model_range": {
            "S": {"min": "balanced", "max": "powerful"},
            "M": {"min": "nano", "max": "fast"},
        }
    }
    stderr = _expect_validator_error(capsys, config, "model-range.non-monotone")
    assert "S" in stderr and "M" in stderr


def test_validator_non_monotone_max_detected(capsys) -> None:
    config = {
        "model_range": {
            "M": {"min": "fast", "max": "powerful"},
            "L": {"min": "balanced", "max": "balanced"},
        }
    }
    stderr = _expect_validator_error(capsys, config, "model-range.non-monotone")
    assert "M" in stderr and "L" in stderr


def test_validator_accepts_min_equals_max_pin(capsys) -> None:
    config = {"model_range": {"M": {"min": "balanced", "max": "balanced"}}}
    _expect_validator_ok(capsys, config)


def test_validator_accepts_sparse_block(capsys) -> None:
    config = {"model_range": {"M": {"min": "fast", "max": "powerful"}}}
    _expect_validator_ok(capsys, config)


def test_validator_accepts_empty_block(capsys) -> None:
    _expect_validator_ok(capsys, {"model_range": {}})


def test_validator_accepts_missing_key_silently(capsys) -> None:
    _expect_validator_ok(capsys, {"project": "demo"})


def test_validator_accepts_ultra_from_known_tiers(capsys) -> None:
    config = {"model_range": {"M": {"min": "fast", "max": "ultra"}}}
    _expect_validator_ok(capsys, config)


# ---------------------------------------------------------------------------
# Schema shape and schema-vs-code divergence guard (S1-T2)
# ---------------------------------------------------------------------------

def _schema() -> dict:
    path = REPO_ROOT / "config" / "project-config.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_schema_model_range_shape() -> None:
    schema = _schema()
    prop = schema["properties"]["model_range"]
    assert prop["type"] == "object"
    assert prop["additionalProperties"] is False
    assert prop["propertyNames"]["enum"] == list(MODEL_RANGE_SIZES)
    assert list(prop["properties"]) == list(MODEL_RANGE_SIZES)
    for size in MODEL_RANGE_SIZES:
        bracket = prop["properties"][size]
        assert bracket["type"] == "object"
        assert bracket["additionalProperties"] is False
        assert bracket["required"] == ["min", "max"]
        assert set(bracket["properties"]) == {"min", "max"}
        for bound in ("min", "max"):
            assert bracket["properties"][bound]["type"] == "string"
            assert bracket["properties"][bound]["enum"] == sorted(_KNOWN_TIERS)


def test_schema_model_range_enums_match_python_vocabulary() -> None:
    prop = _schema()["properties"]["model_range"]
    assert prop["propertyNames"]["enum"] == list(MODEL_RANGE_SIZES)
    for size in MODEL_RANGE_SIZES:
        for bound in ("min", "max"):
            assert prop["properties"][size]["properties"][bound]["enum"] == sorted(
                tier_mapping._KNOWN_TIERS
            )


# ---------------------------------------------------------------------------
# AC-1: no active model_range default and validator wired into _validate_config
# ---------------------------------------------------------------------------

def test_role_defaults_has_no_active_model_range_key() -> None:
    data, _ = _load_yaml_or_json(REPO_ROOT / "config" / "role-defaults.yaml")
    assert isinstance(data, dict)

    def _contains_key(node, key: str) -> bool:
        if isinstance(node, dict):
            if key in node:
                return True
            return any(_contains_key(value, key) for value in node.values())
        if isinstance(node, list):
            return any(_contains_key(value, key) for value in node)
        return False

    assert not _contains_key(data, "model_range")


def test_validate_model_range_wired_into_validate_config() -> None:
    source = (REPO_ROOT / "scripts" / "lib" / "config.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    fn = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_validate_config"
    )
    calls = [
        node.func.id
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ]
    assert calls.index("_validate_model_inheritance") < calls.index(
        "_validate_model_range"
    )
