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


# --------------------------------------------------------------------------- #
# filter_modelsdev_payload (PR2 Wave 1)                                       #
# --------------------------------------------------------------------------- #


class TestFilterModelsdevPayload:
    def _payload(self) -> dict:
        return {
            "providers": {
                "opencode-go": {
                    "id": "opencode-go",
                    "name": "OpenCode Go",
                    "models": {
                        "keep": {"id": "keep", "status": "active"},
                        "old": {"id": "old", "status": "deprecated"},
                    },
                },
                "commandcode": {
                    "id": "commandcode",
                    "name": "CommandCode",
                    "models": {
                        "m1": {"id": "m1", "status": "active"},
                        "m2": {"id": "m2", "status": "deprecated"},
                    },
                },
                "anthropic": {
                    "id": "anthropic",
                    "name": "Anthropic",
                    "models": {
                        "a1": {"id": "a1", "status": "active"},
                    },
                },
            },
            "meta": {"source": "test"},
        }

    def test_filters_deprecated_by_default_and_preserves_shape(self):
        payload = self._payload()
        result = mc.filter_modelsdev_payload(payload)

        assert set(result["providers"]) == {"opencode-go", "commandcode", "anthropic"}
        assert set(result["providers"]["opencode-go"]["models"]) == {"keep"}
        assert set(result["providers"]["commandcode"]["models"]) == {"m1"}
        assert result["meta"] == {"source": "test"}

    def test_include_deprecated_true_keeps_deprecated_models(self):
        payload = self._payload()
        result = mc.filter_modelsdev_payload(payload, include_deprecated=True)

        assert set(result["providers"]["opencode-go"]["models"]) == {"keep", "old"}
        assert set(result["providers"]["commandcode"]["models"]) == {"m1", "m2"}

    def test_enabled_slugs_filters_provider_nodes(self):
        payload = self._payload()
        result = mc.filter_modelsdev_payload(payload, enabled_slugs=["commandcode", "anthropic"])

        assert set(result["providers"]) == {"commandcode", "anthropic"}
        assert "opencode-go" not in result["providers"]
        # deprecated still filtered by default
        assert set(result["providers"]["commandcode"]["models"]) == {"m1"}

    def test_enabled_slugs_empty_means_keep_none(self):
        payload = self._payload()
        result = mc.filter_modelsdev_payload(payload, enabled_slugs=[])
        assert result["providers"] == {}

    def test_no_mutation_of_payload_or_nodes(self):
        payload = self._payload()
        snapshot = copy.deepcopy(payload)

        result = mc.filter_modelsdev_payload(payload, enabled_slugs=["opencode-go"])

        assert payload == snapshot
        assert result is not payload
        assert result["providers"] is not payload["providers"]
        assert result["providers"]["opencode-go"] is not payload["providers"]["opencode-go"]
        assert result["providers"]["opencode-go"]["models"] is not payload["providers"]["opencode-go"]["models"]
        # original still has deprecated entry
        assert "old" in payload["providers"]["opencode-go"]["models"]


# --------------------------------------------------------------------------- #
# resolve_model_catalog_config (PR2 Wave 1)                                   #
# --------------------------------------------------------------------------- #


class TestResolveModelCatalogConfig:
    def test_defaults_when_no_project_block(self, tmp_path):
        # No config/model-sources.yaml and no project block => built-in defaults.
        result = mc.resolve_model_catalog_config(tmp_path, project_config={})

        assert result["include_deprecated"] is False
        sources = result["sources"]
        assert isinstance(sources, dict)
        # regression-safe enabled defaults
        assert sources["opencode-go"]["enabled"] is True
        assert sources["anthropic"]["enabled"] is True
        assert sources["google"]["enabled"] is True
        assert sources["github-copilot"]["enabled"] is True
        # commandcode is a disabled source (not a provider)
        assert sources["commandcode"]["enabled"] is False
        assert sources["commandcode"]["provider"] is None
        assert sources["commandcode"]["modelsdev_slug"] == "commandcode"
        assert sources["commandcode"]["kind"] == "modelsdev"
        # discovery adapter enabled
        assert sources["openrouter-anthropic"]["enabled"] is True
        assert sources["openrouter-anthropic"]["kind"] == "discovery_adapter"

    def test_defaults_when_project_config_none(self, tmp_path):
        result = mc.resolve_model_catalog_config(tmp_path, project_config=None)
        assert result["include_deprecated"] is False
        assert result["sources"]["commandcode"]["enabled"] is False

    def test_project_override_wins_include_deprecated(self, tmp_path):
        project = {"model-catalog": {"include_deprecated": True}}
        result = mc.resolve_model_catalog_config(tmp_path, project_config=project)
        assert result["include_deprecated"] is True

    def test_project_source_overrides_merge_and_win(self, tmp_path):
        project = {
            "model-catalog": {
                "source_overrides": {
                    "commandcode": {"enabled": True, "label": "Custom CommandCode"}
                }
            }
        }
        result = mc.resolve_model_catalog_config(tmp_path, project_config=project)
        cc = result["sources"]["commandcode"]
        assert cc["enabled"] is True
        assert cc["label"] == "Custom CommandCode"
        # non-overridden fields preserved
        assert cc["provider"] is None
        assert cc["modelsdev_slug"] == "commandcode"
        assert cc["kind"] == "modelsdev"
        # other sources unchanged
        assert result["sources"]["opencode-go"]["enabled"] is True

    def test_unknown_source_ignored_with_warning_no_crash(self, tmp_path):
        warnings: list[str] = []
        project = {
            "model-catalog": {
                "source_overrides": {
                    "not-a-real-source": {"enabled": True},
                    "commandcode": {"enabled": True},
                }
            }
        }
        result = mc.resolve_model_catalog_config(
            tmp_path, project_config=project, warn=warnings.append
        )

        assert "not-a-real-source" not in result["sources"]
        assert result["sources"]["commandcode"]["enabled"] is True
        assert any("not-a-real-source" in w for w in warnings)

    def test_enabled_sources_allowlist(self, tmp_path):
        warnings: list[str] = []
        project = {
            "model-catalog": {
                "enabled_sources": ["opencode-go", "commandcode", "typo-source"]
            }
        }
        result = mc.resolve_model_catalog_config(
            tmp_path, project_config=project, warn=warnings.append
        )

        sources = result["sources"]
        assert sources["opencode-go"]["enabled"] is True
        assert sources["commandcode"]["enabled"] is True
        # not listed => disabled
        assert sources["anthropic"]["enabled"] is False
        assert sources["google"]["enabled"] is False
        assert sources["github-copilot"]["enabled"] is False
        assert sources["openrouter-anthropic"]["enabled"] is False
        # unknown ignored with warning, no crash
        assert any("typo-source" in w for w in warnings)
        assert "typo-source" not in sources

    def test_enabled_sources_empty_list_disables_all(self, tmp_path):
        project = {"model-catalog": {"enabled_sources": []}}
        result = mc.resolve_model_catalog_config(tmp_path, project_config=project)
        assert all(not s["enabled"] for s in result["sources"].values())

    def test_commandcode_disabled_by_default_and_has_null_provider(self, tmp_path):
        result = mc.resolve_model_catalog_config(tmp_path, project_config={})
        cc = result["sources"]["commandcode"]
        assert cc["enabled"] is False
        assert cc["provider"] is None
        assert cc["modelsdev_slug"] == "commandcode"

    def test_reads_framework_yaml_when_present(self, tmp_path):
        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "model-sources.yaml").write_text(
            "version: 1\n"
            "defaults:\n  include_deprecated: true\n"
            "sources:\n"
            "  only-one:\n"
            "    label: Only One\n"
            "    kind: modelsdev\n"
            "    modelsdev_slug: only-one\n"
            "    enabled: true\n",
            encoding="utf-8",
        )
        result = mc.resolve_model_catalog_config(tmp_path, project_config={})
        assert result["include_deprecated"] is True
        assert set(result["sources"]) == {"only-one"}
        assert result["sources"]["only-one"]["enabled"] is True

    def test_malformed_framework_yaml_falls_back_to_builtins(self, tmp_path):
        cfg_dir = tmp_path / "config"
        cfg_dir.mkdir(parents=True)
        (cfg_dir / "model-sources.yaml").write_text(":\n  - [\n", encoding="utf-8")
        result = mc.resolve_model_catalog_config(tmp_path, project_config={})
        # fallback to built-ins
        assert "commandcode" in result["sources"]
        assert result["include_deprecated"] is False

    def test_project_overrides_unknown_enabled_sources_warns_no_crash(self, tmp_path):
        warnings: list[str] = []
        project = {"model-catalog": {"enabled_sources": ["missing-source"]}}
        result = mc.resolve_model_catalog_config(
            tmp_path, project_config=project, warn=warnings.append
        )
        assert any("missing-source" in w for w in warnings)
        # known sources disabled because allowlist was present but only unknown
        assert all(not s["enabled"] for s in result["sources"].values())


class TestModelSourceHelpers:
    def test_modelsdev_slug_for(self):
        config = {
            "sources": {
                "commandcode": {"kind": "modelsdev", "modelsdev_slug": "commandcode"},
                "openrouter-anthropic": {"kind": "discovery_adapter"},
            }
        }
        assert mc.modelsdev_slug_for("commandcode", config) == "commandcode"
        assert mc.modelsdev_slug_for("openrouter-anthropic", config) is None
        assert mc.modelsdev_slug_for("missing", config) is None

    def test_iter_enabled_discovery_sources_filters_by_kind(self):
        config = {
            "sources": {
                "opencode-go": {"kind": "modelsdev", "enabled": True},
                "anthropic": {"kind": "modelsdev", "enabled": False},
                "openrouter-anthropic": {"kind": "discovery_adapter", "enabled": True},
            }
        }
        assert [n for n, _ in mc.iter_enabled_discovery_sources(config)] == [
            "opencode-go",
            "openrouter-anthropic",
        ]
        assert [n for n, _ in mc.iter_enabled_discovery_sources(config, kind="modelsdev")] == [
            "opencode-go",
        ]
        assert [
            n for n, _ in mc.iter_enabled_discovery_sources(config, kind="discovery_adapter")
        ] == ["openrouter-anthropic"]

    def test_enabled_modelsdev_slugs_dedupes_and_preserves_order(self):
        config = {
            "sources": {
                "opencode-go": {"kind": "modelsdev", "modelsdev_slug": "opencode-go", "enabled": True},
                "alias": {"kind": "modelsdev", "modelsdev_slug": "opencode-go", "enabled": True},
                "commandcode": {"kind": "modelsdev", "modelsdev_slug": "commandcode", "enabled": False},
                "google": {"kind": "modelsdev", "modelsdev_slug": "google", "enabled": True},
            }
        }
        assert mc.enabled_modelsdev_slugs(config) == ["opencode-go", "google"]
