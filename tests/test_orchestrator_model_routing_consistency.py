"""Consistency-check tests for the orchestrator model routing (IC-9, AC-11).

The consistency channel reports WARNING/INFO only: every IC-5 ERROR code is
owned by the load-time validation in ``scripts/lib/config.py`` and must never
be repeated here (a duplicated error is shown twice to the user).

Provider-agnostic: every case uses synthetic providers and a synthetic
framework root, so no real provider name or registry data is branched on.
"""

import sys
from pathlib import Path

import pytest
import yaml

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency import model_routing as mr
from lib.consistency.report import Severity

_PROVIDERS = ("Alpha", "Beta")

#: IC-5 ERROR codes. The load-time channel owns them; if any of these appears
#: in a consistency finding the user sees the same error twice.
_LOAD_TIME_ERROR_CODES = frozenset({
    "model-routing.invalid",
    "model-routing.main-chat-conflict",
    "model-routing.override-all-conflict",
    "model-routing.inherit-conflict",
    "model-routing.empty-pool",
    "model-routing.security-free-only",
    "model-routing.ignore-type",
    "orchestrator-model.conflict",
    "orchestrator-model.unresolved",
    "orchestrator-model.ignored-source",
    "orchestrator-model.global-nonportable",
    "orchestrator-model.double-pin",
    "model-collector.duplicate",
    "model-collector.empty-model",
    "model-collector.best-for-invalid",
    "model-collector.invalid-model",
    "model-collector.unknown-provider",
    "model-literal.unknown-role",
})


# ── fixtures ──────────────────────────────────────────────────────────────────

def _framework(tmp_path, *, capabilities=None, pricing=None):
    """Minimal framework root holding the optional capability/pricing files."""
    root = tmp_path / "framework"
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    if capabilities is not None:
        (config_dir / "provider-capabilities.yaml").write_text(
            yaml.safe_dump({"capabilities": capabilities}), encoding="utf-8"
        )
    if pricing is not None:
        (config_dir / "pricing-overlay.yaml").write_text(
            yaml.safe_dump({"prices": pricing}), encoding="utf-8"
        )
    return root


def _provider_config(**extra):
    """Registry entries for the synthetic providers (tiers + optional extras)."""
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


def _config(orchestrator=None, providers=_PROVIDERS, **extra):
    config = {"ai-providers": list(providers), "orchestrator": orchestrator or {}}
    config.update(extra)
    return config


def _run(tmp_path, config, provider_config=None, **kwargs):
    root = _framework(tmp_path, **kwargs)
    return mr.check_model_routing(
        tmp_path,
        config,
        _provider_config() if provider_config is None else provider_config,
        root,
    )


def _checks(findings):
    return [finding.check for finding in findings]


def _for(findings, check):
    return [finding for finding in findings if finding.check == check]


def _provider(finding):
    """The provider a finding is scoped to (messages start with ``<P>: ``)."""
    return finding.message.split(":", 1)[0]


# ── IC-9 warnings ────────────────────────────────────────────────────────────

_WARNING_CASES = {
    "degraded": dict(
        orchestrator={"model-routing": "orchestrator-decides"},
        capabilities={
            "Alpha": {
                "runtime_model_override": {
                    "supported": False,
                    "verified_state": "UNVERIFIED",
                }
            }
        },
        expected="model-routing.degraded",
    ),
    "ignore-static": dict(
        orchestrator={"ignore-tiers": True},
        expected="model-routing.ignore-static",
    ),
    "ignore-dead": dict(
        orchestrator={"ignore-free": True},
        provider_extra={"Alpha": {"free-models": ["alpha-free"]}},
        expected="model-routing.ignore-dead",
    ),
    "security-free-optin": dict(
        orchestrator={"ignore-tiers": True, "allow-free-for-security": True},
        provider_extra={"Alpha": {"free-models": ["alpha-free"]}},
        expected="model-routing.security-free-optin",
    ),
    "inherit-shadow": dict(
        extra_config={"model-inherit-main-chat": {"Alpha": True}},
        provider_extra={"Alpha": {"free-models": ["alpha-free"]}},
        expected="model-collector.inherit-shadow",
    ),
    "free-priced": dict(
        provider_extra={"Alpha": {"free-models": ["alpha-priced"]}},
        pricing={"gateway": {"alpha-priced": {"input": 1.5, "output": 3.0}}},
        expected="model-collector.free-priced",
    ),
    "inert": dict(
        orchestrator={
            "mode": "main-chat",
            "provider-overrides": {"Alpha": {"model-routing": "orchestrator-decides"}},
        },
        expected="model-routing.inert",
    ),
}


@pytest.mark.parametrize("case", sorted(_WARNING_CASES), ids=sorted(_WARNING_CASES))
def test_consistency_warnings(tmp_path, case):
    spec = _WARNING_CASES[case]
    findings = _run(
        tmp_path,
        _config(spec.get("orchestrator"), **spec.get("extra_config", {})),
        _provider_config(**spec.get("provider_extra", {})),
        capabilities=spec.get("capabilities"),
        pricing=spec.get("pricing"),
    )
    hits = _for(findings, spec["expected"])
    assert hits, f"{case}: {spec['expected']} missing in {_checks(findings)}"
    assert all(finding.severity == Severity.WARNING for finding in hits)
    assert all(_provider(finding) in _PROVIDERS for finding in hits)


def test_each_warning_emitted_once(tmp_path):
    config = _config(
        {
            "model-routing": "orchestrator-decides",
            "ignore-free": True,
            "ignore-preferred": True,
            "allow-free-for-security": True,
            "model": "balanced",
            "provider-overrides": {
                "Alpha": {"model-routing": "orchestrator-decides"},
                "Beta": {"model-routing": "static", "ignore-tiers": True},
            },
        },
        **{"model-inherit-main-chat": {"Beta": True}},
    )
    provider_config = _provider_config(
        Alpha={"free-models": ["alpha-free"], "preferred-models": ["alpha-pref"]},
        Beta={"free-models": ["beta-free"]},
    )

    findings = _run(tmp_path, config, provider_config)

    keys = [(finding.check, _provider(finding)) for finding in findings]
    assert len(keys) == len(set(keys)), f"duplicate finding for one provider: {keys}"
    assert all(
        finding.severity in (Severity.WARNING, Severity.INFO) for finding in findings
    )
    assert "model-routing.degraded" in _checks(findings)
    assert _for(findings, "model-routing.summary")


def test_no_load_time_error_duplicated(tmp_path):
    config = _config(
        {
            "model-routing": "orchestrator-decides",
            "model": "nano",
            "ignore-tiers": True,
            "ignore-free": True,
            "ignore-preferred": True,
            "provider-overrides": {"Alpha": {"model": "nano"}},
        },
        **{"model-inherit-main-chat": {"Alpha": True}},
    )

    findings = _run(tmp_path, config)

    assert all(finding.severity != Severity.ERROR for finding in findings)
    assert not (set(_checks(findings)) & _LOAD_TIME_ERROR_CODES)


def test_literal_shadow(tmp_path):
    provider_config = _provider_config(Alpha={"model-literal": "inherit"})

    findings = _run(tmp_path, _config({"model": "balanced"}), provider_config)
    hits = _for(findings, "orchestrator-model.literal-shadow")
    assert len(hits) == 1
    assert _provider(hits[0]) == "Alpha"
    assert "inherit" in hits[0].message

    # A per-role literal is the load-time double-pin ERROR, not a shadow warning.
    findings = _run(
        tmp_path,
        _config({
            "model": "balanced",
            "provider-overrides": {
                "Alpha": {"model-literal-overrides": {"orchestrator": "pro"}}
            },
        }),
        provider_config,
    )
    assert not _for(findings, "orchestrator-model.literal-shadow")

    # Without a pin nothing can be shadowed.
    findings = _run(tmp_path, _config(), provider_config)
    assert not _for(findings, "orchestrator-model.literal-shadow")


def test_prompt_budget(tmp_path):
    # 30 entries exceed the compact entry limit (20).
    provider_config = _provider_config(
        Alpha={"free-models": [f"alpha-model-{index:02d}" for index in range(30)]}
    )
    findings = _run(
        tmp_path,
        _config(providers=("Alpha",), **{"context-profile": "compact"}),
        provider_config,
    )
    hits = _for(findings, "model-routing.prompt-budget")
    assert len(hits) == 1
    assert "20" in hits[0].message

    # 15 long entries exceed the compact character limit (1600).
    provider_config = _provider_config(
        Alpha={"free-models": [f"alpha-{index:02d}-" + "x" * 180 for index in range(15)]}
    )
    findings = _run(
        tmp_path,
        _config(providers=("Alpha",), **{"context-profile": "compact"}),
        provider_config,
    )
    assert _for(findings, "model-routing.prompt-budget")

    # A small pool fits.
    provider_config = _provider_config(Alpha={"free-models": ["alpha-one"]})
    findings = _run(
        tmp_path,
        _config(providers=("Alpha",), **{"context-profile": "compact"}),
        provider_config,
    )
    assert not _for(findings, "model-routing.prompt-budget")


def test_summary_info_per_provider(tmp_path):
    findings = _run(
        tmp_path,
        _config({
            "model-routing": "orchestrator-decides",
            "provider-overrides": {"Beta": {"model-routing": "static"}},
        }),
        _provider_config(Alpha={"free-models": ["alpha-free"]}),
    )

    summary = _for(findings, "model-routing.summary")
    assert len(summary) == 2
    assert all(finding.severity == Severity.INFO for finding in summary)
    assert {_provider(finding) for finding in summary} == {"Alpha", "Beta"}

    alpha = next(finding for finding in summary if _provider(finding) == "Alpha")
    beta = next(finding for finding in summary if _provider(finding) == "Beta")
    assert "routing=orchestrator-decides" in alpha.message
    assert "runtime=degraded" in alpha.message
    assert "free" in alpha.message
    assert "routing=static" in beta.message


def test_check_registered_in_run_checks():
    runner = Path(__file__).resolve().parent.parent / "scripts" / "consistency-check.py"
    source = runner.read_text(encoding="utf-8")
    assert "from lib.consistency.model_routing import check_model_routing" in source
    assert "check_model_routing(" in source


# ── B23: the price lookup is provider-aware ─────────────────────────────────

def test_model_price_uses_the_providers_own_table():
    """B23: the same model id at two providers keeps each provider's price."""
    prices = {
        "Alpha": {"shared-model": {"input": 1.0, "output": 1.0}},
        "Beta": {"shared-model": {"input": 9.0, "output": 9.0}},
    }
    provider_config = _provider_config()

    assert mr._model_price("shared-model", "Alpha", provider_config, prices) == 2.0
    assert mr._model_price("shared-model", "Beta", provider_config, prices) == 18.0


def test_model_price_table_key_is_matched_case_insensitively():
    """B23: ``Gemini`` finds the ``gemini`` table, not a foreign one."""
    prices = {
        "alpha": {"shared-model": {"input": 1.0, "output": 0.0}},
        "gemini": {"shared-model": {"input": 5.0, "output": 0.0}},
    }
    provider_config = _provider_config()

    assert mr._model_price("shared-model", "Gemini", provider_config, prices) == 5.0


def test_free_priced_reports_each_providers_own_price(tmp_path):
    """B23: the free-model warning carries the provider's real price."""
    pricing = {
        "Alpha": {"shared-model": {"input": 1.0, "output": 0.0}},
        "Beta": {"shared-model": {"input": 9.0, "output": 0.0}},
    }
    provider_config = _provider_config(
        Alpha={"free-models": ["shared-model"]},
        Beta={"free-models": ["shared-model"]},
    )

    findings = _run(tmp_path, _config(), provider_config, pricing=pricing)

    hits = _for(findings, "model-collector.free-priced")
    by_provider = {_provider(finding): finding.message for finding in hits}
    assert set(by_provider) == {"Alpha", "Beta"}
    assert "shared-model (1)" in by_provider["Alpha"]
    assert "shared-model (9)" in by_provider["Beta"]
