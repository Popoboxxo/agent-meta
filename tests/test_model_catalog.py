"""Unit tests for the generic model-catalog deprecation helpers.

Covers ``scripts/lib/model_catalog.py``: status normalization, deprecated
detection, non-mutating collection/provider-node filtering, dict *and* list
collection shapes, and defensive handling of ``None`` / non-dict input.

All fixtures are inline; there is no network access and no third-party
dependency. The logic is provider/source agnostic: no model-source slug is
special-cased.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))

from lib import model_catalog as mc  # noqa: E402


# --------------------------------------------------------------------------- #
# Inline fixtures                                                             #
# --------------------------------------------------------------------------- #


def _models_dict() -> dict:
    """models.dev-style ``id -> entry`` collection with mixed statuses."""
    return {
        "active": {"id": "active", "name": "Active", "status": "active"},
        "beta": {"id": "beta", "name": "Beta", "status": "beta"},
        "unknown": {"id": "unknown", "name": "Mystery", "status": "weird-state"},
        "missing": {"id": "missing", "name": "NoStatus"},
        "empty": {"id": "empty", "name": "Empty", "status": ""},
        "old": {"id": "old", "name": "Old", "status": "deprecated"},
    }


def _models_list() -> list:
    """List-shaped collection (list-based catalog source), incl. non-dicts."""
    return [
        {"id": "active", "status": "active"},
        {"id": "beta", "status": "beta"},
        {"id": "missing"},
        {"id": "old", "status": "deprecated"},
        "bare-non-dict-entry",
        None,
    ]


def _provider_node() -> dict:
    """A models.dev provider node: sibling keys + a ``models`` dict."""
    return {
        "id": "example-slug",
        "name": "Example Provider",
        "slug": "example-slug",
        "api": "https://models.dev",
        "models": _models_dict(),
    }


# --------------------------------------------------------------------------- #
# model_status / is_deprecated_model                                          #
# --------------------------------------------------------------------------- #


class TestStatusNormalization:
    def test_exact_deprecated(self):
        assert mc.model_status({"status": "deprecated"}) == "deprecated"
        assert mc.is_deprecated_model({"status": "deprecated"}) is True

    @pytest.mark.parametrize("raw", ["DEPRECATED", " Deprecated ", "\tDePrEcAtEd\n"])
    def test_case_and_whitespace_are_normalized(self, raw):
        assert mc.model_status({"status": raw}) == "deprecated"
        assert mc.is_deprecated_model({"status": raw}) is True

    @pytest.mark.parametrize(
        "entry",
        [
            {},
            {"status": ""},
            {"status": None},
            {"status": 0},
            {"status": False},
        ],
    )
    def test_missing_or_empty_status_is_empty_string(self, entry):
        assert mc.model_status(entry) == ""
        assert mc.is_deprecated_model(entry) is False

    @pytest.mark.parametrize("entry", [None, "not-a-dict", 42, ["a"], ("b",)])
    def test_non_dict_entry_is_empty_and_not_deprecated(self, entry):
        assert mc.model_status(entry) == ""
        assert mc.is_deprecated_model(entry) is False

    @pytest.mark.parametrize("status", ["active", "beta", "unknown", "stable", "weird-state"])
    def test_non_deprecated_statuses_are_not_flagged(self, status):
        entry = {"status": status}
        assert mc.is_deprecated_model(entry) is False


# --------------------------------------------------------------------------- #
# filter_modelsdev_models — dict collection                                   #
# --------------------------------------------------------------------------- #


class TestFilterModelsDict:
    def test_default_removes_only_deprecated(self):
        result = mc.filter_modelsdev_models(_models_dict())
        assert "old" not in result
        # active / beta / unknown / missing-status / empty-status all survive
        assert set(result) == {"active", "beta", "unknown", "missing", "empty"}

    def test_include_deprecated_returns_everything_in_new_container(self):
        models = _models_dict()
        result = mc.filter_modelsdev_models(models, include_deprecated=True)
        assert set(result) == set(models)
        assert "old" in result
        assert result is not models  # never hand back the same mutable input

    def test_deprecated_status_variants_are_filtered_by_default(self):
        models = {
            "loud": {"id": "loud", "status": "  DePrEcAtEd "},
            "upper": {"id": "upper", "status": "DEPRECATED"},
            "keep": {"id": "keep", "status": "beta"},
        }
        assert set(mc.filter_modelsdev_models(models)) == {"keep"}
        shown = mc.filter_modelsdev_models(models, include_deprecated=True)
        assert set(shown) == {"loud", "upper", "keep"}

    def test_non_dict_values_are_retained_not_hidden(self):
        models = {
            "a": {"id": "a", "status": "active"},
            "old": {"id": "old", "status": "deprecated"},
            "weird_string": "just-a-string",
            "none_value": None,
            "number": 42,
        }
        result = mc.filter_modelsdev_models(models)
        assert "old" not in result
        # Non-dict values cannot be recognized as deprecated -> keep them.
        assert set(result) == {"a", "weird_string", "none_value", "number"}

    def test_none_collection_normalizes_to_empty_dict(self):
        assert mc.filter_modelsdev_models(None) == {}

    def test_unrecognized_collection_is_returned_unchanged_no_crash(self):
        # Defensive: do not guess, do not destroy data, do not raise.
        assert mc.filter_modelsdev_models(42) == 42
        assert mc.filter_modelsdev_models("nope") == "nope"

    def test_input_is_not_mutated(self):
        models = _models_dict()
        snapshot = copy.deepcopy(models)
        result = mc.filter_modelsdev_models(models)

        assert result is not models
        assert models == snapshot
        # The deprecated entry is still present, untouched, in the original.
        assert "old" in models
        assert models["old"]["status"] == "deprecated"


# --------------------------------------------------------------------------- #
# filter_modelsdev_models — list collection                                   #
# --------------------------------------------------------------------------- #


class TestFilterModelsList:
    def test_default_filters_deprecated_and_keeps_non_dict_items(self):
        result = mc.filter_modelsdev_models(_models_list())
        # active, beta, missing-status + the two non-dict items survive;
        # only the deprecated dict is removed.
        assert len(result) == 5
        assert not any(
            isinstance(m, dict) and m.get("status") == "deprecated" for m in result
        )
        assert "bare-non-dict-entry" in result
        assert None in result

    def test_include_deprecated_returns_all_in_new_list(self):
        models = _models_list()
        result = mc.filter_modelsdev_models(models, include_deprecated=True)
        assert result == models
        assert result is not models

    def test_list_input_is_not_mutated(self):
        models = _models_list()
        snapshot = copy.deepcopy(models)
        mc.filter_modelsdev_models(models)
        assert models == snapshot
        assert any(
            isinstance(m, dict) and m.get("status") == "deprecated" for m in models
        )


# --------------------------------------------------------------------------- #
# filter_modelsdev_provider_node                                              #
# --------------------------------------------------------------------------- #


class TestFilterProviderNode:
    def test_filters_models_and_preserves_sibling_keys(self):
        result = mc.filter_modelsdev_provider_node(_provider_node())

        assert "old" not in result["models"]
        assert set(result["models"]) == {
            "active", "beta", "unknown", "missing", "empty",
        }
        # Sibling provider-node keys (slug/name/...) are preserved.
        assert result["id"] == "example-slug"
        assert result["name"] == "Example Provider"
        assert result["slug"] == "example-slug"
        assert result["api"] == "https://models.dev"

    def test_include_deprecated_keeps_all_models(self):
        node = _provider_node()
        result = mc.filter_modelsdev_provider_node(node, include_deprecated=True)
        assert set(result["models"]) == set(node["models"])
        assert "old" in result["models"]

    def test_node_and_models_are_copied_not_mutated(self):
        node = _provider_node()
        snapshot = copy.deepcopy(node)

        result = mc.filter_modelsdev_provider_node(node)

        # Original node + its models collection are untouched.
        assert node == snapshot
        assert "old" in node["models"]
        assert node["models"]["old"]["status"] == "deprecated"
        # Returned node and models collection are new containers.
        assert result is not node
        assert result["models"] is not node["models"]

    def test_node_with_list_shaped_models(self):
        node = {"id": "list-source", "name": "List Source", "models": _models_list()}
        result = mc.filter_modelsdev_provider_node(node)

        assert result["id"] == "list-source"
        assert result["name"] == "List Source"
        assert len(result["models"]) == 5
        assert "bare-non-dict-entry" in result["models"]
        # Original list-shaped models collection is not mutated.
        assert any(
            isinstance(m, dict) and m.get("status") == "deprecated"
            for m in node["models"]
        )

    def test_node_without_models_key_is_tolerated(self):
        node = {"id": "no-models", "name": "No Models"}
        result = mc.filter_modelsdev_provider_node(node)

        assert result["id"] == "no-models"
        assert result["name"] == "No Models"
        assert result["models"] == {}
        # The input node itself is not modified (no key invented on it).
        assert "models" not in node

    @pytest.mark.parametrize("bad_node", [None, "not-a-dict", 42, ["a", "list"]])
    def test_non_dict_node_returned_unchanged_no_crash(self, bad_node):
        # Defensive: unverändert / leer, niemals crashen.
        assert mc.filter_modelsdev_provider_node(bad_node) == bad_node
