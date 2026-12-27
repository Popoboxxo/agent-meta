"""Consistency checks for local model routing and delegation (IC-4).

WARNING/INFO only: the load-time validation in ``scripts/lib/config.py`` owns
every ERROR code, so the consistency channel never repeats one and never emits
``Severity.ERROR``. Role-dependent checks consume the fail-soft active-role
set resolved once in ``check_model_routing``.

Covers AC 18, 19, 23, 24, 35, 42, 44, 45, 48, 51, 54, 57, 59, 65, 78, 80, 91,
95 and D10/D11 consistency semantics.
"""

import inspect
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
_SECURITY_ROLES = ("code-reviewer", "security-auditor")
_ROLES_CONFIG = {
    "roles": {
        "developer": {},
        "code-reviewer": {},
        "security-auditor": {},
        "orchestrator": {},
    },
    "tier-override-policy": {
        "security-critical-roles": list(_SECURITY_ROLES),
    },
}

#: Error codes the load-time validation owns (never duplicated here).
_LOAD_TIME_ERROR_CODES = frozenset({
    "model-routing.invalid",
    "model-routing.main-chat-conflict",
    "model-routing.override-all-conflict",
    "model-routing.inherit-conflict",
    "model-routing.empty-pool",
    "model-routing.security-free-only",
    "model-routing.security-local-only",
    "model-routing.security-local-override",
    "model-routing.ignore-type",
    "model-routing.flag-type",
    "model-routing.local-workers-type",
    "model-routing.security-local-blocked",
    "local-workers.override-all-conflict",
    "local-workers.inherit-conflict",
    "local-workers.ignored-local",
    "local-workers.unresolved",
    "local-workers.security-blocked",
    "local-workers.scope-invalid",
    "local-delegation.invalid",
    "local-delegation.unknown-role",
    "local-delegation.unresolved",
    "local-delegation.security-role-blocked",
    "local-delegation.on-zero-write-invalid",
    "local-delegation.runtime-instructions-invalid",
    "delegation.task-sizes.invalid",
    "delegation.task-sizes.non-monotone",
    "delegation.max-files-per-dispatch.invalid",
    "delegation.local-max-files.invalid",
    "delegation.spawn-limits.invalid",
    "delegation.spawn-limits.max-parallel-invalid",
    "delegation.spawn-limits.max-total-invalid",
    "max-parallel-agents.invalid",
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


# ── fixtures ─────────────────────────────────────────────────────────────────

def _framework(
    tmp_path,
    *,
    roles=_ROLES_CONFIG,
    capabilities=None,
    pricing=None,
    omit_roles=False,
    omit_capabilities=False,
):
    root = tmp_path / "framework"
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    if not omit_roles:
        (config_dir / "role-defaults.yaml").write_text(
            yaml.safe_dump(roles), encoding="utf-8"
        )
    if not omit_capabilities:
        payload = {"capabilities": capabilities} if capabilities is not None else {}
        (config_dir / "provider-capabilities.yaml").write_text(
            yaml.safe_dump(payload), encoding="utf-8"
        )
    if pricing is not None:
        (config_dir / "pricing-overlay.yaml").write_text(
            yaml.safe_dump({"prices": pricing}), encoding="utf-8"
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
    provider_extra=None,
    provider_config=None,
    capabilities=None,
    pricing=None,
    roles=None,
    omit_roles=False,
    omit_capabilities=False,
    providers=_PROVIDERS,
):
    root = _framework(
        tmp_path,
        roles=roles if roles is not None else _ROLES_CONFIG,
        capabilities=capabilities,
        pricing=pricing,
        omit_roles=omit_roles,
        omit_capabilities=omit_capabilities,
    )
    config = {"ai-providers": list(providers), "orchestrator": orchestrator or {}}
    if extra_config:
        config.update(extra_config)
    provider_cfg = (
        _provider_config(**(provider_extra or {}))
        if provider_config is None
        else provider_config
    )
    return mr.check_model_routing(tmp_path, config, provider_cfg, root)


def _checks(findings):
    return [finding.check for finding in findings]


def _for(findings, check):
    return [finding for finding in findings if finding.check == check]


def _provider(finding):
    """The provider a provider-scoped finding starts with."""
    return finding.message.split(":", 1)[0]


def _assert_no_errors(findings):
    assert all(
        finding.severity in (Severity.WARNING, Severity.INFO)
        for finding in findings
    ), [(f.check, f.severity) for f in findings]
    assert not (set(_checks(findings)) & _LOAD_TIME_ERROR_CODES)


# ── named task tests ─────────────────────────────────────────────────────────

def test_task_11_consistency_checks(tmp_path):
    """New checks per condition, once per provider, summary and constants."""
    # Constants exist with the documented IDs (D9/D10/D11).
    assert mr.CHECK_SECURITY_LOCAL_OPTIN == "model-routing.security-local-optin"
    assert mr.CHECK_MIXED_SECURITY_POOL == "model-routing.mixed-security-pool"
    assert mr.CHECK_LOCAL_DEGRADED == "model-routing.local-degraded"
    assert mr.CHECK_LOCAL_DELEGATION_INERT == "model-routing.local-delegation-inert"
    assert (
        mr.CHECK_LOCAL_DELEGATION_EMPTY_ALLOWLIST
        == "model-routing.local-delegation-empty-allowlist"
    )
    assert (
        mr.CHECK_LOCAL_DELEGATION_SECURITY_EXCLUDED
        == "local-delegation.security-excluded"
    )
    assert mr.CHECK_LOCAL_WORKERS_SECURITY_OPTIN == "local-workers.security-optin"
    assert mr.CHECK_LOCAL_ZERO_WRITE_ESCALATE == "local-delegation.zero-write-escalate"
    assert mr.CHECK_DELEGATION_SUMMARY == "delegation.summary"
    assert mr.CHECK_SPAWN_LIMITS_CLAMPED == "delegation.spawn-limits.clamped"
    assert mr._IGNORE_SOURCES["ignore-local"] == "local"
    assert "local" in mr._POOL_SOURCES
    assert "local-delegation" in mr._ROUTING_PROJECT_KEYS
    assert "ignore-local" in mr._ROUTING_PROJECT_KEYS
    assert "allow-local-for-security" in mr._ROUTING_PROJECT_KEYS
    assert "local-models" in mr._ROUTING_PROJECT_KEYS
    assert "local-workers" in mr._ROUTING_PROJECT_KEYS

    # 1. ignore-dead extended to ignore-local (once per provider).
    findings = _run(
        tmp_path,
        {
            "ignore-local": True,
            "provider-overrides": {
                "Alpha": {"local-models": ["alpha-local"]},
                "Beta": {"local-models": ["beta-local"]},
            },
        },
    )
    hits = _for(findings, "model-routing.ignore-dead")
    assert len(hits) == 2
    assert {_provider(finding) for finding in hits} == {"Alpha", "Beta"}
    assert all(
        "ignore-local" in finding.message and "local-models" in finding.message
        for finding in hits
    )
    _assert_no_errors(findings)

    # 2. security-local-optin (once per provider, active local pool).
    findings = _run(
        tmp_path,
        {
            "allow-local-for-security": True,
            "provider-overrides": {
                "Alpha": {"local-models": ["alpha-local"]},
                "Beta": {"local-models": ["beta-local"]},
            },
        },
    )
    hits = _for(findings, "model-routing.security-local-optin")
    assert len(hits) == 2
    assert all(finding.severity == Severity.WARNING for finding in hits)
    alpha = next(finding for finding in hits if _provider(finding) == "Alpha")
    assert "allow-local-for-security" in alpha.message
    assert "alpha-local" in alpha.message
    _assert_no_errors(findings)

    # 2a. security-local-optin is not role-gated (IC-4): fires even when no
    # security-critical role is active.
    findings = _run(
        tmp_path,
        {
            "allow-local-for-security": True,
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        extra_config={"roles": ["developer"]},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-routing.security-local-optin")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "alpha-local" in hits[0].message

    # 2b. security-local-optin does not fire without an active local pool.
    findings = _run(
        tmp_path,
        {"allow-local-for-security": True},
        providers=("Alpha",),
        provider_extra={"Alpha": {"local-models": []}},
    )
    assert not _for(findings, "model-routing.security-local-optin")

    # 3. mixed-security-pool: no tiers, free+local, active security roles,
    # missing opt-in. Both opt-ins -> no mixed warning.
    findings = _run(
        tmp_path,
        {
            "ignore-tiers": True,
            "provider-overrides": {
                "Alpha": {
                    "free-models": ["alpha-free"],
                    "local-models": ["alpha-local"],
                }
            },
        },
        providers=("Alpha",),
    )
    hits = _for(findings, "model-routing.mixed-security-pool")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "free" in hits[0].message and "local" in hits[0].message
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {
            "ignore-tiers": True,
            "allow-free-for-security": True,
            "allow-local-for-security": True,
            "provider-overrides": {
                "Alpha": {
                    "free-models": ["alpha-free"],
                    "local-models": ["alpha-local"],
                }
            },
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.mixed-security-pool")

    # 3b. mixed-security-pool skipped when no security-critical role is active.
    findings = _run(
        tmp_path,
        {
            "ignore-tiers": True,
            "provider-overrides": {
                "Alpha": {
                    "free-models": ["alpha-free"],
                    "local-models": ["alpha-local"],
                }
            },
        },
        extra_config={"roles": ["developer"]},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.mixed-security-pool")

    # 4. local-degraded: mode != off and capability not effective.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {
                "Alpha": {"local-models": ["alpha-local"]},
                "Beta": {"local-models": ["beta-local"]},
            },
        },
    )
    hits = _for(findings, "model-routing.local-degraded")
    assert len(hits) == 2
    assert all(finding.severity == Severity.WARNING for finding in hits)
    assert all("runtime_model_override" in finding.message for finding in hits)
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "all-workers"}},
        providers=("Alpha",),
        capabilities={
            "Alpha": {
                "runtime_model_override": {
                    "supported": False,
                    "verified_state": "UNVERIFIED",
                }
            }
        },
    )
    hits = _for(findings, "model-routing.local-degraded")
    assert len(hits) == 1
    assert "supported is not true" in hits[0].message

    # 4b. local-degraded absent for mode off or an effective capability.
    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "off"}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.local-degraded")

    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
        capabilities={
            "Alpha": {
                "runtime_model_override": {
                    "supported": True,
                    "verified_state": "VERIFIED-RUNTIME",
                }
            }
        },
    )
    assert not _for(findings, "model-routing.local-degraded")

    # 4c. static routing still emits local-degraded for mode != off (AC 35/45).
    findings = _run(
        tmp_path,
        {
            "model-routing": "static",
            "local-delegation": {"mode": "all-workers"},
        },
        providers=("Alpha",),
    )
    assert _for(findings, "model-routing.local-degraded")

    # 5. local-delegation-inert: mode != off while model-routing != decides.
    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "all-workers"}},
        providers=_PROVIDERS,
    )
    hits = _for(findings, "model-routing.local-delegation-inert")
    assert len(hits) == 2
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {"mode": "all-workers"},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.local-delegation-inert")

    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {"Beta": {"model-routing": "orchestrator-decides"}},
        },
    )
    hits = _for(findings, "model-routing.local-delegation-inert")
    assert len(hits) == 1
    assert _provider(hits[0]) == "Alpha"

    # 6. local-delegation-empty-allowlist.
    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "allowlist", "allowed-roles": []}},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-routing.local-delegation-empty-allowlist")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "allowlist", "allowed-roles": ["developer"]}},
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.local-delegation-empty-allowlist")

    # 7. local-delegation.security-excluded (all-workers, active security role,
    # opt-in false). Opt-in true or allowlist mode -> absent.
    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "all-workers"}},
        providers=("Alpha",),
    )
    hits = _for(findings, "local-delegation.security-excluded")
    assert len(hits) == 1
    assert all(role in hits[0].message for role in _SECURITY_ROLES)
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {
            "allow-local-for-security": True,
            "local-delegation": {"mode": "all-workers"},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.security-excluded")

    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "all-workers"}},
        extra_config={"roles": ["developer"]},
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.security-excluded")

    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "allowlist", "allowed-roles": ["developer"]}},
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.security-excluded")

    # 8. local-workers.security-optin: local-workers true + opt-in true.
    findings = _run(
        tmp_path,
        {
            "allow-local-for-security": True,
            "provider-overrides": {
                "Alpha": {"local-workers": True, "local-models": ["alpha-local"]},
                "Beta": {"local-models": ["beta-local"]},
            },
        },
    )
    hits = _for(findings, "local-workers.security-optin")
    assert len(hits) == 1
    assert _provider(hits[0]) == "Alpha"
    _assert_no_errors(findings)

    findings = _run(
        tmp_path,
        {
            "provider-overrides": {
                "Alpha": {"local-workers": True, "local-models": ["alpha-local"]}
            }
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-workers.security-optin")

    # 8b. local-workers.security-optin is not role-gated (IC-4): fires even
    # when no security-critical role is active.
    findings = _run(
        tmp_path,
        {
            "allow-local-for-security": True,
            "provider-overrides": {
                "Alpha": {"local-workers": True, "local-models": ["alpha-local"]}
            },
        },
        extra_config={"roles": ["developer"]},
        providers=("Alpha",),
    )
    hits = _for(findings, "local-workers.security-optin")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING

    # 9. delegation.summary: once per run only when a delegation key is set.
    findings = _run(
        tmp_path,
        {
            "delegation": {
                "task-sizes": {"S": 1, "M": 4, "L": 9, "XL": 12},
                "max-files-per-dispatch": 3,
                "local-max-files": 2,
            }
        },
    )
    hits = _for(findings, "delegation.summary")
    assert len(hits) == 1
    assert hits[0].severity == Severity.INFO
    message = hits[0].message
    assert "S=1" in message and "M=4" in message
    assert "L=9" in message and "XL=12" in message
    assert "max-files-per-dispatch=3" in message
    assert "local-max-files=2" in message
    assert "max-parallel=" not in message
    _assert_no_errors(findings)

    findings = _run(tmp_path, {"delegation": {}}, providers=("Alpha",))
    assert not _for(findings, "delegation.summary")
    findings = _run(tmp_path, {}, providers=("Alpha",))
    assert not _for(findings, "delegation.summary")

    # 10. model-routing.summary adds local to sources= only when active.
    findings = _run(
        tmp_path,
        {
            "model-routing": "orchestrator-decides",
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=_PROVIDERS,
    )
    summary = _for(findings, "model-routing.summary")
    assert len(summary) == 2
    alpha = next(finding for finding in summary if _provider(finding) == "Alpha")
    beta = next(finding for finding in summary if _provider(finding) == "Beta")
    assert "sources=tiers,local" in alpha.message
    assert "local" not in beta.message

    # ignore-local removes local from the summary sources.
    findings = _run(
        tmp_path,
        {
            "ignore-local": True,
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    summary = _for(findings, "model-routing.summary")
    assert len(summary) == 1
    assert "local" not in summary[0].message


def test_task_11_d10_d11_checks(tmp_path):
    """D10 zero-write predicate/no new ID; D11 clamped warning + summary."""
    # D10: neither default true nor explicit false adds a finding.
    base_orchestrator = {
        "local-delegation": {"mode": "all-workers"},
        "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
    }
    findings_default = _run(
        tmp_path, base_orchestrator, providers=("Alpha",)
    )
    variants = []
    for value in (True, False):
        variants.append(
            _run(
                tmp_path,
                {
                    "local-delegation": {
                        "mode": "all-workers",
                        "runtime-instructions": value,
                    },
                    "provider-overrides": {
                        "Alpha": {"local-models": ["alpha-local"]}
                    },
                },
                providers=("Alpha",),
            )
        )
    # Provider-scoped false changes nothing either.
    variants.append(
        _run(
            tmp_path,
            {
                "provider-overrides": {
                    "Alpha": {
                        "local-models": ["alpha-local"],
                        "local-delegation": {
                            "mode": "all-workers",
                            "runtime-instructions": False,
                        },
                    }
                }
            },
            providers=("Alpha",),
        )
    )
    base_rows = sorted(
        (f.check, f.severity, f.message) for f in findings_default
    )
    for findings in variants:
        rows = sorted((f.check, f.severity, f.message) for f in findings)
        assert rows == base_rows
        assert not [
            finding
            for finding in findings
            if "runtime" in finding.check or "instruction" in finding.check
        ]
        _assert_no_errors(findings)

    # D10 predicate (ii): escalate + active local pool + default runtime
    # instructions fires without any local worker path.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "off", "on-zero-write": "escalate"},
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    hits = _for(findings, "local-delegation.zero-write-escalate")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "external" in hits[0].message or "role-default" in hits[0].message
    assert "locality" in hits[0].message
    _assert_no_errors(findings)

    # runtime-instructions: false without an active local worker path -> none.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {
                "mode": "off",
                "on-zero-write": "escalate",
                "runtime-instructions": False,
            },
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")

    # runtime-instructions: false WITH an active local worker path -> fires.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {
                "mode": "off",
                "on-zero-write": "escalate",
                "runtime-instructions": False,
            },
            "provider-overrides": {
                "Alpha": {"local-workers": True, "local-models": ["alpha-local"]}
            },
        },
        providers=("Alpha",),
    )
    assert _for(findings, "local-delegation.zero-write-escalate")

    # Static local worker assignment is an active local worker path.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {
                "mode": "off",
                "on-zero-write": "escalate",
                "runtime-instructions": False,
            }
        },
        extra_config={"model-overrides": {"developer": "local"}},
        providers=("Alpha",),
    )
    assert _for(findings, "local-delegation.zero-write-escalate")

    # Eligible dynamic local policy is an active local worker path even with
    # runtime-instructions: false.
    findings = _run(
        tmp_path,
        {
            "model-routing": "orchestrator-decides",
            "local-delegation": {
                "mode": "all-workers",
                "on-zero-write": "escalate",
                "runtime-instructions": False,
            },
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    assert _for(findings, "local-delegation.zero-write-escalate")

    # Inert policy alone (no pool, no worker path) does not trigger.
    findings = _run(
        tmp_path,
        {"local-delegation": {"mode": "all-workers", "on-zero-write": "escalate"}},
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")

    # Orchestrator-only local pin does not trigger.
    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "off", "on-zero-write": "escalate"},
            "provider-overrides": {"Alpha": {"model": "local"}},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")

    # on-zero-write block (default) never triggers the warning.
    findings = _run(
        tmp_path,
        {
            "provider-overrides": {
                "Alpha": {"local-workers": True, "local-models": ["alpha-local"]}
            }
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")

    # Ignored or empty local pool satisfies neither runtime path.
    findings = _run(
        tmp_path,
        {
            "ignore-local": True,
            "local-delegation": {"mode": "off", "on-zero-write": "escalate"},
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")
    findings = _run(
        tmp_path,
        {
            "local-delegation": {"mode": "off", "on-zero-write": "escalate"},
            "provider-overrides": {"Alpha": {"local-models": []}},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "local-delegation.zero-write-escalate")

    # D11 clamped WARNING: once per run, names class/cap/global/effective.
    findings = _run(
        tmp_path,
        {
            "delegation": {
                "spawn-limits": {
                    "nano": {"max-parallel": 6},
                    "balanced": {"max-parallel": 4},
                }
            }
        },
        extra_config={"max-parallel-agents": 2},
        providers=_PROVIDERS,
    )
    hits = _for(findings, "delegation.spawn-limits.clamped")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    message = hits[0].message
    assert "nano" in message and "balanced" in message
    assert "max-parallel=6" in message
    assert "max-parallel=4" in message
    assert "max-parallel-agents=2" in message
    assert "effective max-parallel=2" in message
    _assert_no_errors(findings)

    # No clamped warning without the spawn-limits key (BC, defaults ignored).
    findings = _run(tmp_path, {}, providers=("Alpha",))
    assert not _for(findings, "delegation.spawn-limits.clamped")
    findings = _run(
        tmp_path,
        {"delegation": {"task-sizes": {"S": 1}}},
        extra_config={"max-parallel-agents": 2},
        providers=("Alpha",),
    )
    assert not _for(findings, "delegation.spawn-limits.clamped")

    # Explicit caps <= global and explicit null are not clamped.
    findings = _run(
        tmp_path,
        {
            "delegation": {
                "spawn-limits": {
                    "nano": {"max-parallel": 2},
                    "fast": {"max-parallel": 1},
                }
            }
        },
        extra_config={"max-parallel-agents": 2},
        providers=("Alpha",),
    )
    assert not _for(findings, "delegation.spawn-limits.clamped")
    findings = _run(
        tmp_path,
        {"delegation": {"spawn-limits": {"nano": {"max-parallel": None}}}},
        extra_config={"max-parallel-agents": 2},
        providers=("Alpha",),
    )
    assert not _for(findings, "delegation.spawn-limits.clamped")

    # Global ceiling 5 clamps a cap of 6 to 5.
    findings = _run(
        tmp_path,
        {"delegation": {"spawn-limits": {"balanced": {"max-parallel": 6}}}},
        extra_config={"max-parallel-agents": 5},
        providers=("Alpha",),
    )
    hits = _for(findings, "delegation.spawn-limits.clamped")
    assert len(hits) == 1
    assert "max-parallel=6" in hits[0].message
    assert "max-parallel-agents=5" in hits[0].message
    assert "effective max-parallel=5" in hits[0].message

    # D11 extended delegation.summary: spawn-limits triggers and lists the
    # effective per-class values in the documented format.
    findings = _run(
        tmp_path,
        {
            "delegation": {
                "spawn-limits": {
                    "local": {"max-total": 2},
                    "balanced": {"max-parallel": 4},
                }
            }
        },
        extra_config={"max-parallel-agents": 2},
        providers=_PROVIDERS,
    )
    hits = _for(findings, "delegation.summary")
    assert len(hits) == 1
    assert hits[0].severity == Severity.INFO
    message = hits[0].message
    assert "local max-parallel=1/1 max-total=2" in message
    assert "balanced max-parallel=2/4 max-total=4" in message
    assert "nano max-parallel=2/4 max-total=unlimited" in message
    assert "free max-parallel=2/4 max-total=unlimited" in message
    _assert_no_errors(findings)

    # Malformed spawn-limits never raises and never emits clamped/ERROR.
    findings = _run(
        tmp_path,
        {
            "delegation": {
                "spawn-limits": {"local": {"max-parallel": "bad", "max-total": 0}}
            }
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "delegation.spawn-limits.clamped")
    assert _for(findings, "delegation.summary")
    _assert_no_errors(findings)


def test_task_11_active_roles_fail_soft(tmp_path, monkeypatch):
    """Active roles resolve once fail-soft; failure skips role checks."""
    signature = inspect.signature(mr._check_provider)
    parameter = signature.parameters["active_roles"]
    assert parameter.kind == inspect.Parameter.KEYWORD_ONLY
    assert parameter.default == frozenset()

    def _boom(*args, **kwargs):
        raise RuntimeError("roles registry broken")

    monkeypatch.setattr(mr, "resolve_active_roles", _boom)
    findings = _run(
        tmp_path,
        {
            "model-routing": "orchestrator-decides",
            "ignore-tiers": True,
            "allow-local-for-security": True,
            "local-delegation": {"mode": "all-workers", "on-zero-write": "escalate"},
            "provider-overrides": {
                "Alpha": {
                    "free-models": ["alpha-free"],
                    "local-models": ["alpha-local"],
                    "local-workers": True,
                }
            },
        },
        providers=("Alpha",),
    )
    _assert_no_errors(findings)
    # Role-dependent checks are skipped with an empty active-role set.
    assert not _for(findings, "model-routing.mixed-security-pool")
    assert not _for(findings, "local-delegation.security-excluded")
    # Role-independent opt-in warnings still fire (IC-4 condition holds).
    assert _for(findings, "model-routing.security-local-optin")
    assert _for(findings, "local-workers.security-optin")
    # Non-role checks still run.
    assert _for(findings, "model-routing.local-degraded")
    assert _for(findings, "local-delegation.zero-write-escalate")

    monkeypatch.undo()

    # Missing roles registry is fail-soft too (no exception, role checks skipped).
    findings = _run(
        tmp_path / "missing-roles",
        {
            "local-delegation": {"mode": "all-workers"},
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
        omit_roles=True,
    )
    assert not _for(findings, "local-delegation.security-excluded")
    assert _for(findings, "model-routing.local-degraded")


def test_task_11_extended_existing_checks(tmp_path):
    """Existing checks extended for local, free-only guard unchanged, BC."""
    # inherit-shadow includes local entries.
    findings = _run(
        tmp_path,
        {},
        extra_config={"model-inherit-main-chat": {"Alpha": True}},
        provider_extra={"Alpha": {"local-models": ["alpha-local"]}},
        providers=("Alpha",),
    )
    hits = _for(findings, "model-collector.inherit-shadow")
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING

    # prompt-budget sees local entries through _POOL_SOURCES.
    provider_config = _provider_config(
        Alpha={"local-models": [f"alpha-local-{index:02d}" for index in range(30)]}
    )
    findings = _run(
        tmp_path,
        {},
        extra_config={"context-profile": "compact"},
        provider_config=provider_config,
        providers=("Alpha",),
    )
    hits = _for(findings, "model-routing.prompt-budget")
    assert len(hits) == 1
    assert "over the effective profile budget" in hits[0].message

    # ignore-static fires for ignore-local via _IGNORE_SOURCES.
    findings = _run(
        tmp_path,
        {
            "ignore-local": True,
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    hits = _for(findings, "model-routing.ignore-static")
    assert len(hits) == 1
    assert "ignore-local" in hits[0].message

    # security-free-optin remains free-only unchanged.
    findings = _run(
        tmp_path,
        {
            "ignore-tiers": True,
            "allow-free-for-security": True,
            "provider-overrides": {"Alpha": {"free-models": ["alpha-free"]}},
        },
        providers=("Alpha",),
    )
    assert _for(findings, "model-routing.security-free-optin")

    findings = _run(
        tmp_path,
        {
            "ignore-tiers": True,
            "allow-local-for-security": True,
            "provider-overrides": {"Alpha": {"local-models": ["alpha-local"]}},
        },
        providers=("Alpha",),
    )
    assert not _for(findings, "model-routing.security-free-optin")
    assert _for(findings, "model-routing.security-local-optin")
    _assert_no_errors(findings)

    # BC: a project without new keys keeps the pre-feature finding set.
    findings = _run(tmp_path, {}, providers=("Alpha",))
    assert findings == []
    findings = _run(
        tmp_path,
        {"model-routing": "orchestrator-decides", "ignore-free": True},
        provider_extra={"Alpha": {"free-models": ["alpha-free"]}},
        providers=("Alpha",),
    )
    old_checks = {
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
    }
    assert set(_checks(findings)) <= old_checks
    assert not _for(findings, "delegation.summary")
    _assert_no_errors(findings)
