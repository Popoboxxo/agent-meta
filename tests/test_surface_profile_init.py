"""#1680: default surface-profile materialization (--init/--fill-defaults) and
the setup wizard/validation provider_options channel.

Run: python3 -m pytest -q tests/test_surface_profile_init.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import setup as setup_mod  # noqa: E402
from lib.config import fill_defaults  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.setup import (  # noqa: E402
    build_setup_config,
    run_setup_wizard,
    validate_setup_answers,
)
from lib.surface_view import default_surface_profile  # noqa: E402


def _run_wizard(tmp_path, inputs):
    with patch("lib.setup._QUESTIONARY_AVAILABLE", False), \
         patch("sys.stdin.isatty", return_value=True), \
         patch("builtins.input", side_effect=inputs):
        return run_setup_wizard(
            agent_meta_root=_REPO_ROOT,
            project_root=tmp_path,
            target_config=tmp_path / "project.yaml",
            dry_run=True,
        )


# ------------------------------------------------- default_surface_profile

def test_default_surface_profile_no_profiles_is_none():
    assert default_surface_profile({}) is None
    assert default_surface_profile("not-a-mapping") is None


def test_default_surface_profile_single_profile():
    entry = {"surface-profiles": {"only": {}}}
    assert default_surface_profile(entry) == "only"


def test_default_surface_profile_matches_block_hook_product():
    entry = {
        "hook_product": "cli",
        "surface-profiles": {
            "cli": {"hook_product": "cli"},
            "other": {"hook_product": "other"},
        },
    }
    assert default_surface_profile(entry) == "cli"


def test_default_surface_profile_is_none_when_ambiguous_or_unmatched():
    ambiguous = {
        "hook_product": "cli",
        "surface-profiles": {
            "a": {"hook_product": "cli"},
            "b": {"hook_product": "cli"},
        },
    }
    assert default_surface_profile(ambiguous) is None
    unmatched = {
        "hook_product": "cli",
        "surface-profiles": {
            "a": {"hook_product": "other"},
            "b": {"hook_product": "another"},
        },
    }
    assert default_surface_profile(unmatched) is None


def test_real_registry_default_surface_profile_is_gemini_cli():
    from lib.providers import load_providers_config
    registry = load_providers_config(_REPO_ROOT)
    assert default_surface_profile(registry["Gemini"]) == "gemini-cli"
    assert default_surface_profile(registry["Claude"]) is None


# ------------------------------------------------------------ wizard prompt

def test_wizard_prompts_profile_only_for_providers_with_profiles(tmp_path, capsys):
    claude_only = ["my-proj", "mp", "", "1", "", "", "", "", ""]
    config = _run_wizard(tmp_path, claude_only)
    assert "provider-options" not in config
    assert "Surface profile" not in capsys.readouterr().out

    gemini_inputs = ["my-proj", "mp", "", "2", "", "", "", "", "", ""]
    config = _run_wizard(tmp_path, gemini_inputs)
    out = capsys.readouterr().out
    assert "Surface profile for Gemini" in out
    assert config["provider-options"] == {"Gemini": {"surface-profile": "gemini-cli"}}


def test_wizard_can_select_antigravity_profile(tmp_path):
    # choices are sorted: [1] antigravity, [2] gemini-cli.
    inputs = ["my-proj", "mp", "", "2", "1", "", "", "", "", ""]
    config = _run_wizard(tmp_path, inputs)
    assert config["provider-options"] == {"Gemini": {"surface-profile": "antigravity"}}


# -------------------------------------------------- build/validate builders

def _answers(**over):
    base = {
        "name": "my-proj", "prefix": "mp", "providers": ["Gemini"],
        "git_platform": "GitHub",
    }
    base.update(over)
    return base


def test_build_setup_config_copies_provider_options():
    provider_options = {"Gemini": {"surface-profile": "gemini-cli"}}
    config = build_setup_config(_answers(provider_options=provider_options), _REPO_ROOT)
    assert config["provider-options"] == provider_options
    provider_options["Gemini"]["surface-profile"] = "mutated"
    assert config["provider-options"] == {"Gemini": {"surface-profile": "gemini-cli"}}


def test_build_setup_config_omits_empty_provider_options():
    assert "provider-options" not in build_setup_config(
        _answers(provider_options={}), _REPO_ROOT)
    assert "provider-options" not in build_setup_config(_answers(), _REPO_ROOT)


def test_validate_setup_answers_accepts_valid_provider_options():
    answers = _answers(provider_options={"Gemini": {"surface-profile": "gemini-cli"}})
    assert validate_setup_answers(answers, _REPO_ROOT) == []
    answers = _answers(provider_options={"Gemini": {"surface-profile": "antigravity"}})
    assert validate_setup_answers(answers, _REPO_ROOT) == []


def test_validate_setup_answers_rejects_bad_provider_options():
    errors = validate_setup_answers(_answers(provider_options=["Gemini"]), _REPO_ROOT)
    assert any(e.startswith("provider_options:") for e in errors)

    errors = validate_setup_answers(
        _answers(provider_options={"Claude": {"surface-profile": "x"}}), _REPO_ROOT)
    assert any("active, known" in e for e in errors)

    errors = validate_setup_answers(
        _answers(provider_options={"Gemini": "gemini-cli"}), _REPO_ROOT)
    assert any("must be a mapping" in e for e in errors)

    for bad in ("", "nope", None, 3):
        errors = validate_setup_answers(
            _answers(provider_options={"Gemini": {"surface-profile": bad}}),
            _REPO_ROOT)
        assert any("surface-profile" in e for e in errors), bad


# ------------------------------------------------------------ fill_defaults

def _write_project(tmp_path: Path, extra: str = "") -> Path:
    p = tmp_path / ".meta-config" / "project.yaml"
    p.parent.mkdir()
    p.write_text(
        "# header\nproject:\n  name: t\n  prefix: t\n  short: T\n"
        "ai-providers: [Claude, Gemini]\nroles:\n- orchestrator\n" + extra,
        encoding="utf-8",
    )
    return p


def test_fill_defaults_materializes_gemini_surface_profile(tmp_path):
    p = _write_project(tmp_path)
    fill_defaults(p, _REPO_ROOT, SyncLog(), False)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert data["provider-options"]["Gemini"]["surface-profile"] == "gemini-cli"


def test_fill_defaults_plain_sync_does_not_materialize_surface_profile(tmp_path):
    p = _write_project(tmp_path)
    fill_defaults(p, _REPO_ROOT, SyncLog(), False, silent=True,
                  materialize_presets=False)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert "provider-options" not in data


def test_fill_defaults_does_not_overwrite_existing_surface_profile(tmp_path):
    p = _write_project(
        tmp_path,
        "provider-options:\n  Gemini:\n    surface-profile: antigravity\n",
    )
    fill_defaults(p, _REPO_ROOT, SyncLog(), False)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert data["provider-options"]["Gemini"]["surface-profile"] == "antigravity"


def test_fill_defaults_does_not_overwrite_explicit_null(tmp_path):
    p = _write_project(
        tmp_path, "provider-options:\n  Gemini:\n    surface-profile: null\n")
    fill_defaults(p, _REPO_ROOT, SyncLog(), False)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert "surface-profile" in data["provider-options"]["Gemini"]
    assert data["provider-options"]["Gemini"]["surface-profile"] is None


def test_fill_defaults_skips_malformed_provider_entry(tmp_path):
    p = _write_project(tmp_path, "provider-options:\n  Gemini: not-a-mapping\n")
    fill_defaults(p, _REPO_ROOT, SyncLog(), False)
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert data["provider-options"]["Gemini"] == "not-a-mapping"


@pytest.mark.parametrize("raw_options", [None, ["not", "a", "map"], "not-a-map"])
def test_fill_defaults_skips_non_mapping_provider_options(raw_options):
    """#1680: explicit `provider-options: null` and malformed non-dict values
    are left untouched when materialize_presets=True."""
    from unittest import mock

    log = SyncLog()
    config = {"ai-providers": ["Gemini"], "provider-options": raw_options}
    with mock.patch("lib.config.load_config", return_value=config):
        fill_defaults(
            Path("/tmp/unused.yaml"), _REPO_ROOT, log, True, silent=True,
            materialize_presets=True)
    assert config["provider-options"] is raw_options
    assert not any("provider-options.Gemini.surface-profile" in action
                   for action in log.actions)
