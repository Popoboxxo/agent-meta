"""Preset-file contract (Issue #1188, T2, AC-2).

``config/issue-conventions-presets.yaml`` has exactly two sections and is pure
data: the loader must not encode a code path per preset name, and ``platform``
carries projection keys only (separator per cardinality, color-format).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.io import yaml_safe_load  # noqa: E402
from lib.issue_conventions import (  # noqa: E402
    ISSUE_PRESETS_CONFIG_YAML,
    load_issue_presets,
    load_platform_defaults,
)

MODULE_PATH = REPO_ROOT / "scripts" / "lib" / "issue_conventions.py"


def _raw() -> dict:
    return yaml_safe_load((REPO_ROOT / ISSUE_PRESETS_CONFIG_YAML).read_text(encoding="utf-8"))


def test_two_sections_only():
    assert set(_raw()) == {"presets", "platform"}


def test_default_preset_has_three_axes():
    presets = load_issue_presets(REPO_ROOT)
    axes = presets["default"]["taxonomy"]
    assert set(axes) == {"type", "area", "priority"}
    assert axes["type"]["enabled"] is True
    assert axes["type"]["cardinality"] == "single"
    assert axes["area"]["enabled"] is False
    assert axes["area"]["cardinality"] == "multi"
    assert axes["priority"]["enabled"] is True
    assert axes["priority"]["cardinality"] == "single"
    assert "bug" in axes["type"]["values"]
    assert "P0" in axes["priority"]["values"]


def test_minimal_is_type_only():
    axes = load_issue_presets(REPO_ROOT)["minimal"]["taxonomy"]
    assert axes["type"]["enabled"] is True
    assert axes["area"]["enabled"] is False
    assert axes["priority"]["enabled"] is False
    assert axes["area"]["values"] == {}
    assert axes["priority"]["values"] == {}


def test_conventional_has_mapping_only():
    preset = load_issue_presets(REPO_ROOT)["conventional"]
    assert set(preset) == {"mapping"}
    assert preset["mapping"]["feat"] == "feature"
    assert preset["mapping"]["fix"] == "bug"


def test_platform_separators():
    platform = load_platform_defaults(REPO_ROOT)
    assert set(platform) == {"gitlab", "github", "gitea"}
    assert platform["gitlab"]["defaults"]["separator"] == {"single": "::", "multi": "-"}
    assert platform["github"]["defaults"]["separator"] == {"single": "/", "multi": "/"}
    assert platform["github"]["defaults"]["color-format"] == "{color}"
    assert platform["gitlab"]["defaults"]["color-format"] == "#{color}"


def test_platform_section_is_projection_only():
    """AC-14 levels 4/5: content (taxonomy/mapping) never lives under ``platform``."""
    for name, entry in load_platform_defaults(REPO_ROOT).items():
        assert set(entry) == {"defaults"}, name
        assert "taxonomy" not in entry and "mapping" not in entry, name


def test_no_preset_name_in_python():
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert '"minimal"' not in source
    assert "'minimal'" not in source
    assert "conventional" not in source
