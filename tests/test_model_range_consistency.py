"""Consistency-check tests for the ``model_range`` findings (S2-T2, #960).

Covers the three ``model-range.*`` findings emitted by
``check_model_routing`` (plan S2-T2 / IC-5-nah):

* ``model-range.preset-gap`` (WARNING): a bracket bound is missing from the
  active preset -- the message names size, bound and preset.
* ``model-range.inert`` (WARNING): ``model_range`` is set, but no active role
  declares a ``size_class``.
* ``model-range.summary`` (INFO): one line naming clamped roles and the used
  brackets; the only finding in a healthy configuration.

Contract: WARNING/INFO only, never ERROR; German finding texts, English IDs;
no ``model_range`` in the project config yields zero ``model-range.*`` findings
and leaves every existing ``model-routing.*``/``model-collector.*`` finding
unchanged. Provider-agnostic synthetic fixtures (no real provider name).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency import model_routing as mr
from lib.consistency.report import Severity, print_report
from lib.io import load_yaml_file
from lib.providers import load_providers_config

_PROVIDERS = ("Alpha", "Beta")

_PRESET_GAP = "model-range.preset-gap"
_INERT = "model-range.inert"
_SUMMARY = "model-range.summary"

_PRESETS_YAML = """\
Cheap:
  tiers:
    nano: model-nano
    fast: model-fast
    balanced: model-balanced
    powerful: model-powerful
    max: model-max
Normal:
  tiers:
    nano: model-nano
    fast: model-fast
    balanced: model-balanced
    powerful: model-powerful
    max: model-max
"""

_SIZE_ROLE_YAML = """\
roles:
  alpha-role:
    model: powerful
    routing:
      size_class: S
"""

_NO_SIZE_ROLE_YAML = """\
roles:
  alpha-role:
    model: balanced
"""

#: Frozen consistency-code inventory of the existing OMR channel (mirrors
#: ``tests/test_orchestrator_model_routing_consistency.py`` and the module
#: docstring of ``lib.consistency.model_routing``).
_EXISTING_CONSISTENCY_CODES = frozenset({
    "model-routing.degraded",
    "model-routing.inert",
    "model-routing.ignore-static",
    "model-routing.ignore-dead",
    "model-routing.security-free-optin",
    "model-collector.inherit-shadow",
    "model-collector.free-priced",
    "orchestrator-model.literal-shadow",
    "model-routing.prompt-budget",
    "model-routing.summary",
})

#: Frozen existing findings on today's project checkout (no ``model_range``).
_BASELINE_EXISTING_FINDINGS = [
    (
        Severity.WARNING,
        "model-collector.inherit-shadow",
        "Opencode: model-inherit-main-chat is active while the collector lists "
        "are configured; the collectors are statically ineffective (the agent "
        "inherits the main-chat model).",
    ),
]


def _framework(tmp_path: Path, *, roles_yaml: str) -> Path:
    root = tmp_path / "framework"
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "role-defaults.yaml").write_text(roles_yaml, encoding="utf-8")
    (config_dir / "tier-presets.yaml").write_text(_PRESETS_YAML, encoding="utf-8")
    return root


def _provider_config() -> dict:
    return {
        name: {
            "model-format": "{model}",
            "model-tiers": {"balanced": f"{name.lower()}-balanced"},
        }
        for name in _PROVIDERS
    }


def _config(model_range: dict | None = None, **extra) -> dict:
    config: dict = {"ai-providers": list(_PROVIDERS)}
    if model_range is not None:
        config["model_range"] = model_range
    config.update(extra)
    return config


def _run(tmp_path: Path, config: dict, *, roles_yaml: str) -> list:
    root = _framework(tmp_path, roles_yaml=roles_yaml)
    return mr.check_model_routing(tmp_path, config, _provider_config(), root)


def _for(findings, check: str):
    return [finding for finding in findings if finding.check == check]


def _checks(findings):
    return [finding.check for finding in findings]


# ── preset-gap ────────────────────────────────────────────────────────────────

def test_ultra_bound_under_cheap_reports_exactly_one_preset_gap(tmp_path):
    findings = _run(
        tmp_path,
        _config(
            {"S": {"min": "balanced", "max": "ultra"}},
            **{"tier-preset": "Cheap"},
        ),
        roles_yaml=_SIZE_ROLE_YAML,
    )

    gaps = _for(findings, _PRESET_GAP)
    assert len(gaps) == 1, _checks(findings)
    gap = gaps[0]
    assert gap.severity == Severity.WARNING
    assert gap.check == _PRESET_GAP
    # The message names the size, the bound and the active preset.
    assert "S" in gap.message
    assert "max" in gap.message
    assert "ultra" in gap.message
    assert "Cheap" in gap.message
    # No ERROR finding in any case; warnings alone keep the report rc at 0.
    assert not [f for f in findings if f.severity == Severity.ERROR]
    assert set(_checks(findings)) <= {_PRESET_GAP, _SUMMARY}
    assert print_report(findings, tmp_path, False) == 0


def test_preset_gap_absent_when_bounds_exist_in_active_preset(tmp_path):
    findings = _run(
        tmp_path,
        _config({"S": {"min": "nano", "max": "balanced"}}),
        roles_yaml=_SIZE_ROLE_YAML,
    )
    assert not _for(findings, _PRESET_GAP)


# ── inert ─────────────────────────────────────────────────────────────────────

def test_model_range_without_any_size_class_is_inert(tmp_path):
    findings = _run(
        tmp_path,
        _config({"S": {"min": "nano", "max": "balanced"}}),
        roles_yaml=_NO_SIZE_ROLE_YAML,
    )

    inert = _for(findings, _INERT)
    assert len(inert) == 1, _checks(findings)
    assert inert[0].severity == Severity.WARNING
    assert "size_class" in inert[0].message
    assert not [f for f in findings if f.severity == Severity.ERROR]
    assert set(_checks(findings)) <= {_INERT, _SUMMARY}


# ── healthy state ─────────────────────────────────────────────────────────────

def test_healthy_state_has_only_the_summary_info(tmp_path):
    findings = _run(
        tmp_path,
        _config({"S": {"min": "nano", "max": "balanced"}}),
        roles_yaml=_SIZE_ROLE_YAML,
    )

    assert _checks(findings) == [_SUMMARY], _checks(findings)
    summary = findings[0]
    assert summary.severity == Severity.INFO
    assert summary.check == _SUMMARY
    assert "alpha-role" in summary.message
    assert "powerful->balanced" in summary.message
    assert "S=[nano, balanced]" in summary.message
    assert "\n" not in summary.message
    assert print_report(findings, tmp_path, False) == 0


# ── regression: existing OMR channel unchanged ───────────────────────────────

def test_repo_baseline_has_no_model_range_findings():
    config = load_yaml_file(
        _REPO_ROOT / ".meta-config" / "project.yaml",
        on_error="default",
        default={},
    )
    assert "model_range" not in config
    provider_config = load_providers_config(_REPO_ROOT, config)
    findings = mr.check_model_routing(
        _REPO_ROOT, config, provider_config, _REPO_ROOT
    )

    assert not [f for f in findings if f.check.startswith("model-range.")]
    assert not [f for f in findings if f.severity == Severity.ERROR]
    non_range = [f for f in findings if not f.check.startswith("model-range.")]
    assert {
        (f.severity, f.check, f.message) for f in non_range
    } == set(_BASELINE_EXISTING_FINDINGS)
    assert {f.check for f in non_range} <= _EXISTING_CONSISTENCY_CODES


# ── --strict turns the model-range WARNING into rc 1 ─────────────────────────

def _load_runner():
    spec = importlib.util.spec_from_file_location(
        "consistency_check_runner_model_range",
        _SCRIPTS / "consistency-check.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_strict_flag_turns_preset_gap_warning_into_rc_1(tmp_path, monkeypatch):
    findings = _run(
        tmp_path,
        _config(
            {"S": {"min": "balanced", "max": "ultra"}},
            **{"tier-preset": "Cheap"},
        ),
        roles_yaml=_SIZE_ROLE_YAML,
    )
    assert _for(findings, _PRESET_GAP)
    assert all(f.severity != Severity.ERROR for f in findings)

    module = _load_runner()
    monkeypatch.setattr(module, "run_checks", lambda *args, **kwargs: findings)

    monkeypatch.setattr(sys, "argv", ["consistency-check.py", "--json"])
    assert module.main() == 0

    monkeypatch.setattr(
        sys, "argv", ["consistency-check.py", "--json", "--strict"]
    )
    assert module.main() == 1
