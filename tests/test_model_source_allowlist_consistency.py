"""Consistency checks for the model source allowlist (IC-4, AC 11, 18).

WARNING/INFO only. Covers:

* allowlist-derived ignores do not surface as explicit ignore-flag findings
  (``model-routing.ignore-static`` / ``model-routing.ignore-dead``), while
  explicit scope flags still do;
* ``model-routing.summary`` appends ``allowlist=<tokens>`` only when configured
  and stays byte-identical otherwise;
* the three new warnings ``model-source-allowlist.inherit-shadow``,
  ``model-source-allowlist.unclassified-override`` and
  ``model-source-allowlist.literal-override`` fire under their documented
  conditions and not otherwise;
* BC: no findings at all for a config without the new keys.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency import model_routing as mr  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402

_PROVIDERS = ("Alpha", "Beta")
_ROLES_CONFIG = {
    "roles": {
        "developer": {},
        "code-reviewer": {},
        "security-auditor": {},
        "orchestrator": {},
    },
    "tier-override-policy": {
        "security-critical-roles": ["code-reviewer", "security-auditor"],
    },
}


def _framework(tmp_path, *, roles=_ROLES_CONFIG):
    root = tmp_path / "framework"
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "role-defaults.yaml").write_text(
        yaml.safe_dump(roles), encoding="utf-8"
    )
    (config_dir / "provider-capabilities.yaml").write_text(
        yaml.safe_dump({}), encoding="utf-8"
    )
    return root


def _provider_config(**extra):
    base = {
        name: {
            "model-format": "{model}",
            "model-tiers": {"balanced": f"{name.lower()}-balanced"},
        }
        for name in _PROVIDERS
    }
    for name, values in extra.items():
        base.setdefault(name, {"model-format": "{model}"}).update(values)
    return base


def _run(
    tmp_path,
    orchestrator=None,
    *,
    extra_config=None,
    provider_config=None,
    providers=_PROVIDERS,
):
    root = _framework(tmp_path)
    config = {"ai-providers": list(providers), "orchestrator": orchestrator or {}}
    if extra_config:
        config.update(extra_config)
    provider_cfg = (
        _provider_config() if provider_config is None else provider_config
    )
    return mr.check_model_routing(tmp_path, config, provider_cfg, root)


def _for(findings, check):
    return [finding for finding in findings if finding.check == check]


def _provider(finding):
    return finding.message.split(":", 1)[0]


def _assert_no_errors(findings):
    assert all(
        finding.severity in (Severity.WARNING, Severity.INFO)
        for finding in findings
    )


def test_allowlist_derived_ignores_are_not_explicit_flag_findings(tmp_path):
    provider_config = _provider_config(
        Alpha={
            "free-models": ["alpha-free"],
            "preferred-models": ["alpha-preferred"],
            "local-models": ["alpha-local"],
        },
        Beta={
            "free-models": ["beta-free"],
            "preferred-models": ["beta-preferred"],
            "local-models": ["beta-local"],
        },
    )
    findings = _run(
        tmp_path,
        {"allowed-sources": ["local"]},
        provider_config=provider_config,
    )
    assert not _for(findings, "model-routing.ignore-static")
    assert not _for(findings, "model-routing.ignore-dead")
    _assert_no_errors(findings)

    # Explicit scope flags remain explicit findings.
    findings = _run(
        tmp_path,
        {
            "ignore-free": True,
            "provider-overrides": {
                "Alpha": {"free-models": ["alpha-free"]}
            },
        },
        provider_config=provider_config,
        providers=("Alpha",),
    )
    assert _for(findings, "model-routing.ignore-static")
    dead = _for(findings, "model-routing.ignore-dead")
    assert dead and "ignore-free" in dead[0].message
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {
            "ignore-local": True,
            "provider-overrides": {
                "Alpha": {"local-models": ["alpha-local"]}
            },
        },
        provider_config=provider_config,
        providers=("Alpha",),
    )
    dead = _for(findings, "model-routing.ignore-dead")
    assert dead and "ignore-local" in dead[0].message


def test_summary_allowlist_suffix_and_bc(tmp_path):
    # Baseline summary has no allowlist suffix (byte-identical).
    findings = _run(
        tmp_path / "baseline",
        {"model-routing": "orchestrator-decides"},
        providers=("Alpha",),
    )
    summary = _for(findings, "model-routing.summary")
    assert len(summary) == 1
    assert summary[0].message == (
        "Alpha: routing=orchestrator-decides, sources=tiers, "
        "runtime=degraded, pin=none"
    )

    provider_config = _provider_config(
        Alpha={
            "free-models": ["alpha-free"],
            "local-models": ["alpha-local"],
        },
        Beta={
            "free-models": ["beta-free"],
            "local-models": ["beta-local"],
        },
    )
    findings = _run(
        tmp_path / "with-allowlist",
        {"allowed-sources": ["free", "local"]},
        provider_config=provider_config,
        providers=("Alpha",),
    )
    summary = _for(findings, "model-routing.summary")
    assert len(summary) == 1
    assert summary[0].severity == Severity.INFO
    assert summary[0].message.endswith(" allowlist=free,local")

    # Provider override replaces the global list in the summary.
    findings = _run(
        tmp_path / "provider-override",
        {
            "allowed-sources": ["local"],
            "provider-overrides": {"Alpha": {"allowed-sources": ["free"]}},
        },
        provider_config=provider_config,
    )
    summary = _for(findings, "model-routing.summary")
    alpha = next(f for f in summary if _provider(f) == "Alpha")
    beta = next(f for f in summary if _provider(f) == "Beta")
    assert alpha.message.endswith(" allowlist=free")
    assert beta.message.endswith(" allowlist=local")
    _assert_no_errors(findings)


def test_inherit_shadow_warning(tmp_path):
    findings = _run(
        tmp_path,
        {"allowed-sources": ["free"]},
        extra_config={"model-inherit-main-chat": {"Alpha": True}},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.inherit-shadow")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "inherit" in hits[0].message
    assert "allowlist" in hits[0].message
    _assert_no_errors(findings)

    # Not fired when inherit is false or the allowlist is absent.
    findings = _run(
        tmp_path / "false",
        {"allowed-sources": ["free"]},
        extra_config={"model-inherit-main-chat": {"Alpha": False}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.inherit-shadow")

    findings = _run(
        tmp_path / "no-allowlist",
        {},
        extra_config={"model-inherit-main-chat": {"Alpha": True}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.inherit-shadow")


def test_unclassified_override_warning(tmp_path):
    findings = _run(
        tmp_path,
        {"allowed-sources": ["free"]},
        extra_config={"model-override-all": {"Alpha": "mystery-model-xyz"}},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.unclassified-override")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "mystery-model-xyz" in hits[0].message
    _assert_no_errors(findings)

    # A classified literal is not an unclassified override.
    findings = _run(
        tmp_path / "classified",
        {"allowed-sources": ["free"]},
        extra_config={"model-override-all": {"Alpha": "alpha-free-1"}},
        provider_config=_provider_config(
            Alpha={"free-models": ["alpha-free-1"]}
        ),
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.unclassified-override")

    # A tier literal classifies as tiers, not unclassified.
    findings = _run(
        tmp_path / "tier",
        {"allowed-sources": ["local"]},
        extra_config={"model-override-all": {"Alpha": "balanced"}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.unclassified-override")

    # No warning when the allowlist is absent.
    findings = _run(
        tmp_path / "no-allowlist",
        {},
        extra_config={"model-override-all": {"Alpha": "mystery-model-xyz"}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.unclassified-override")


def test_literal_override_warning_for_all_sources(tmp_path, monkeypatch):
    # Keep role-defaults empty for the focused per-role source tests.
    monkeypatch.setattr(mr, "load_roles_config", lambda root: {"roles": {}})
    provider_config = _provider_config(
        Alpha={"free-models": ["alpha-free-1"]}
    )

    # Provider-scoped model-overrides.<P>.<role>.
    findings = _run(
        tmp_path / "provider-override",
        {"allowed-sources": ["local"]},
        extra_config={
            "model-overrides": {"Alpha": {"developer": "alpha-free-1"}}
        },
        provider_config=provider_config,
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.literal-override")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "developer" in hits[0].message
    _assert_no_errors(findings)

    # Flat model-overrides.<role> (plain string only).
    findings = _run(
        tmp_path / "flat-override",
        {"allowed-sources": ["local"]},
        extra_config={"model-overrides": {"tester": "alpha-free-1"}},
        provider_config=provider_config,
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.literal-override")
    assert len(hits) == 1
    assert "tester" in hits[0].message

    # tier-overrides.<role> classified into an excluded tier path.
    findings = _run(
        tmp_path / "tier-override",
        {"allowed-sources": ["free"]},
        extra_config={"tier-overrides": {"developer": "balanced"}},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.literal-override")
    assert len(hits) == 1
    assert "developer" in hits[0].message

    # Allowed source literal does not warn.
    findings = _run(
        tmp_path / "allowed",
        {"allowed-sources": ["local", "free"]},
        extra_config={
            "model-overrides": {"Alpha": {"developer": "alpha-free-1"}}
        },
        provider_config=provider_config,
        providers=("Alpha",),
    )
    assert not _for(findings, "model-source-allowlist.literal-override")

    # role-defaults.<role>.model source (loaded through load_roles_config).
    monkeypatch.setattr(
        mr,
        "load_roles_config",
        lambda root: {
            "roles": {
                "developer": {"model": "balanced"},
                "tester": {"model": "alpha-free-1"},
            }
        },
    )
    findings = _run(
        tmp_path / "role-defaults",
        {"allowed-sources": ["free"]},
        provider_config=provider_config,
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.literal-override")
    assert len(hits) == 1
    assert "developer" in hits[0].message
    assert "tester" not in hits[0].message

    # Several roles across sources still produce one finding per provider.
    monkeypatch.setattr(mr, "load_roles_config", lambda root: {"roles": {}})
    findings = _run(
        tmp_path / "dedup",
        {"allowed-sources": ["local"]},
        extra_config={
            "model-overrides": {
                "Alpha": {"developer": "alpha-free-1"},
                "tester": "alpha-free-1",
            },
            "tier-overrides": {"code-reviewer": "balanced"},
        },
        provider_config=provider_config,
        providers=("Alpha",),
    )
    hits = _for(findings, "model-source-allowlist.literal-override")
    assert len(hits) == 1
    assert _provider(hits[0]) == "Alpha"
    for role in ("developer", "tester", "code-reviewer"):
        assert role in hits[0].message


def test_new_checks_skipped_without_new_keys_and_bc(tmp_path):
    # Minimal config: no findings at all.
    findings = _run(tmp_path / "minimal", {})
    assert findings == []

    # Legacy project keys without the allowlist keys never emit new checks.
    findings = _run(
        tmp_path / "legacy",
        {},
        extra_config={
            "model-inherit-main-chat": {"Alpha": True},
            "model-override-all": {"Alpha": "mystery-model-xyz"},
            "model-overrides": {"Alpha": {"developer": "alpha-free-1"}},
        },
        provider_config=_provider_config(
            Alpha={"free-models": ["alpha-free-1"]}
        ),
        providers=("Alpha",),
    )
    assert not [
        finding
        for finding in findings
        if finding.check.startswith("model-source-allowlist.")
    ]
