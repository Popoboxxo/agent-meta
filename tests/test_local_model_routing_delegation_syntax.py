"""A2A effective pool local source and override guards (task-12).

Covers IC-6 and AC 36/41/75/78/90/94 of SPEC-local-model-routing for
``scripts/lib/delegation_syntax.py``:

* ``_effective_model_pool`` includes active (not ignored) local collector
  entries with source ``local`` and keeps the conservative precedence
  ``free`` > ``preferred`` > ``local`` > ``tier``.
* ``resolve_model_override`` applies a local model only under the effective
  default-deny ``local-delegation`` policy (``all-workers`` or ``allowlist``
  for the target role) and, for security-critical roles, only with
  ``allow-local-for-security``; otherwise it rejects with the documented
  codes ``model-override.local-delegation-denied`` /
  ``model-routing.security-local-blocked`` and falls back to the role default.
* ``tier_override: local`` stays rejected; existing outside-pool code stays.
* D10/D11 stateless boundary: ``runtime-instructions`` is not consulted,
  spawn limits add no envelope/schema/counter field, no session override is
  carried in the envelope, and the dormant reference functions keep their
  signatures.
"""
from __future__ import annotations

import copy
import inspect
import json
from pathlib import Path

import pytest

from scripts.lib.delegation_syntax import DelegationSyntaxEngine

REPO_ROOT = Path(__file__).resolve().parents[1]
_PROVIDER = "Test"
_PROVIDER_CONFIG = {
    _PROVIDER: {
        "model-format": "test/{model}",
        "model-tiers": {"fast": "cheap", "balanced": "mid", "powerful": "strong"},
    },
}

_SPAWN_LIMITS = {
    "local": {"max-parallel": 1, "max-total": 1},
    "free": {"max-parallel": 4, "max-total": None},
    "preferred": {"max-parallel": 3, "max-total": 4},
    "nano": {"max-parallel": 4, "max-total": None},
    "fast": {"max-parallel": 4, "max-total": None},
    "balanced": {"max-parallel": 3, "max-total": 4},
    "powerful": {"max-parallel": 1, "max-total": 2},
    "max": {"max-parallel": 1, "max-total": 1},
    "ultra": {"max-parallel": 1, "max-total": 1},
}


def _base_envelope(**overrides):
    envelope = {
        "protocol_version": "1.0.0",
        "handoff_id": "HOFF-20261226-001",
        "source_agent": "orchestrator",
        "target_agent": "developer",
        "payload": {"t": "Fix the thing"},
        "delegation_depth": 1,
    }
    envelope.update(overrides)
    return envelope


@pytest.fixture()
def routing_engine(tmp_path):
    """Engine over a synthetic root: role defaults + security-critical policy."""
    config_dir = tmp_path / "agent-meta" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "role-defaults.yaml").write_text(
        "roles:\n"
        "  developer:\n    model: balanced\n"
        "  tester:\n    model: fast\n"
        "  security-auditor:\n    model: powerful\n"
        "tier-override-policy:\n"
        "  security-critical-roles:\n"
        "  - security-auditor\n",
        encoding="utf-8",
    )
    return DelegationSyntaxEngine(config_dir=config_dir)


def _project(
    provider_scope: dict | None = None,
    global_block: dict | None = None,
    spawn_limits: dict | None = None,
):
    """Project config with free/preferred/local collectors for ``Test``."""
    scope: dict = {
        "free-models": ["free-a"],
        "preferred-models": ["pref-a"],
        "local-models": ["local-a", "local-b"],
    }
    if provider_scope:
        scope.update(provider_scope)
    orchestrator: dict = {"provider-overrides": {_PROVIDER: scope}}
    if global_block is not None:
        orchestrator["local-delegation"] = global_block
    if spawn_limits is not None:
        orchestrator["delegation"] = {"spawn-limits": spawn_limits}
    return {
        "tier-presets": {"Normal": {"tiers": {}}},
        "orchestrator": orchestrator,
    }


def _resolve_override(
    routing_engine,
    *,
    project,
    target_agent="developer",
    model_override="test/local-a",
    role=None,
    envelope=None,
):
    envelope = envelope or _base_envelope(
        target_agent=target_agent,
        payload={"t": "Fix", "model_override": model_override},
    )
    return routing_engine.resolve_model_override(
        envelope,
        _PROVIDER,
        role=role,
        project_config=project,
        provider_config=_PROVIDER_CONFIG,
    )


# ---------------------------------------------------------------------------
# Effective pool: local source and precedence
# ---------------------------------------------------------------------------


def test_task_12_effective_pool(routing_engine):
    """Active local entries are in the pool; ignored are excluded; precedence holds."""
    project = _project()
    pool = routing_engine._effective_model_pool(
        _PROVIDER, _PROVIDER_CONFIG, project
    )
    assert pool["test/local-a"] == "local"
    assert pool["test/local-b"] == "local"
    # Existing sources unchanged.
    assert pool["test/free-a"] == "free"
    assert pool["test/pref-a"] == "preferred"
    assert pool["test/cheap"] == "tier"
    assert pool["test/mid"] == "tier"
    assert pool["test/strong"] == "tier"

    # ignore-local excludes all local entries from the pool.
    ignored = routing_engine._effective_model_pool(
        _PROVIDER,
        _PROVIDER_CONFIG,
        _project(provider_scope={"ignore-local": True}),
    )
    assert "test/local-a" not in ignored
    assert "test/local-b" not in ignored
    assert ignored["test/free-a"] == "free"

    # Duplicate model IDs keep the most conservative label:
    # free > preferred > local > tier.
    duplicate_project = _project(
        provider_scope={"local-models": ["free-a", "pref-a", "mid", "local-a"]}
    )
    pool = routing_engine._effective_model_pool(
        _PROVIDER, _PROVIDER_CONFIG, duplicate_project
    )
    assert pool["test/free-a"] == "free"
    assert pool["test/pref-a"] == "preferred"
    assert pool["test/mid"] == "local"  # local stays before tier
    assert pool["test/local-a"] == "local"

    # When the free collector is ignored, a model still listed by local
    # falls back to the next conservative active source.
    pool = routing_engine._effective_model_pool(
        _PROVIDER,
        _PROVIDER_CONFIG,
        _project(
            provider_scope={
                "ignore-free": True,
                "local-models": ["free-a", "pref-a"],
            }
        ),
    )
    assert pool["test/free-a"] == "local"
    assert pool["test/pref-a"] == "preferred"


# ---------------------------------------------------------------------------
# resolve_model_override: policy guard and security guard
# ---------------------------------------------------------------------------


def test_task_12_override_allowed_by_all_workers_and_allowlist(routing_engine):
    """Local override applies when local-delegation policy permits the role."""
    allowed = _project(provider_scope={"local-delegation": {"mode": "all-workers"}})
    result = _resolve_override(routing_engine, project=allowed)
    assert result["applied"] is True
    assert result["effective"] == "test/local-a"
    assert result["errors"] == []
    assert result["audit"]["decision"] == "applied"
    assert result["audit"]["source"] == "local"
    assert "local-delegation" in result["audit"]["reason"]

    allowlisted = _project(
        provider_scope={
            "local-delegation": {
                "mode": "allowlist",
                "allowed-roles": ["developer", "tester"],
            }
        }
    )
    result = _resolve_override(routing_engine, project=allowlisted)
    assert result["applied"] is True
    assert result["effective"] == "test/local-a"
    assert result["audit"]["source"] == "local"
    assert result["audit"]["decision"] == "applied"

    # Global block also serves as policy when provider block lacks the key.
    global_only = _project(global_block={"mode": "all-workers"})
    result = _resolve_override(routing_engine, project=global_only)
    assert result["applied"] is True
    assert result["effective"] == "test/local-a"


def test_task_12_override_denied_with_mode_off_or_role_not_allowed(routing_engine):
    """Default-deny: off / non-allowlisted role rejects with the policy code."""
    for project in (
        _project(),
        _project(global_block={"mode": "off"}),
        _project(provider_scope={"local-delegation": {"mode": "off"}}),
        _project(
            provider_scope={
                "local-delegation": {
                    "mode": "allowlist",
                    "allowed-roles": ["tester"],
                }
            }
        ),
    ):
        result = _resolve_override(routing_engine, project=project)
        assert result["applied"] is False
        assert result["effective"] == "test/mid"  # developer default: balanced
        assert result["audit"]["decision"] == "rejected"
        assert result["audit"]["source"] == "local"
        assert "local-delegation" in result["audit"]["reason"]
        assert any(
            "model-override.local-delegation-denied" in error
            for error in result["errors"]
        )

    # A non-local source (preferred) is unaffected by the local policy guard.
    result = _resolve_override(
        routing_engine,
        project=_project(),
        envelope=_base_envelope(
            target_agent="developer",
            payload={"t": "Fix", "model_override": "test/pref-a"},
        ),
    )
    assert result["applied"] is True
    assert result["audit"]["source"] == "preferred"
    assert result["effective"] == "test/pref-a"


def test_task_12_override_security_guard(routing_engine):
    """Security-critical role needs allow-local-for-security in addition to policy."""
    policy = {"mode": "allowlist", "allowed-roles": ["security-auditor"]}
    project = _project(provider_scope={"local-delegation": policy})

    blocked = _resolve_override(
        routing_engine,
        project=project,
        target_agent="security-auditor",
        role="security-auditor",
    )
    assert blocked["applied"] is False
    assert blocked["effective"] == "test/strong"  # default: powerful
    assert blocked["audit"]["decision"] == "rejected"
    assert blocked["audit"]["source"] == "local"
    assert "allow-local-for-security" in blocked["audit"]["reason"]
    assert any(
        "model-routing.security-local-blocked" in error
        for error in blocked["errors"]
    )

    opt_in = _project(
        provider_scope={
            "local-delegation": policy,
            "allow-local-for-security": True,
        }
    )
    allowed = _resolve_override(
        routing_engine,
        project=opt_in,
        target_agent="security-auditor",
        role="security-auditor",
    )
    assert allowed["applied"] is True
    assert allowed["effective"] == "test/local-a"
    assert allowed["errors"] == []
    assert allowed["audit"]["decision"] == "applied"
    assert allowed["audit"]["source"] == "local"
    assert "allow-local-for-security" in allowed["audit"]["reason"]
    assert "opt-in" in allowed["audit"]["reason"]

    # Policy guard still applies first even when the opt-in is set.
    denied = _resolve_override(
        routing_engine,
        project=_project(
            provider_scope={
                "local-delegation": {"mode": "off"},
                "allow-local-for-security": True,
            }
        ),
        target_agent="security-auditor",
        role="security-auditor",
    )
    assert denied["applied"] is False
    assert any(
        "model-override.local-delegation-denied" in error
        for error in denied["errors"]
    )
    assert not any(
        "model-routing.security-local-blocked" in error
        for error in denied["errors"]
    )


def test_task_12_override_outside_pool_existing_code(routing_engine):
    """A local-looking model outside the active pool keeps the existing code."""
    result = _resolve_override(
        routing_engine,
        project=_project(provider_scope={"local-delegation": {"mode": "all-workers"}}),
        model_override="test/local-missing",
    )
    assert result["applied"] is False
    assert result["effective"] == "test/mid"
    assert result["audit"]["decision"] == "rejected"
    assert result["audit"]["source"] == "unknown"
    assert any(
        "model-override.outside-pool" in error for error in result["errors"]
    )
    assert not any(
        "local-delegation-denied" in error for error in result["errors"]
    )

    # Ignored local models are not in the pool either.
    ignored = _resolve_override(
        routing_engine,
        project=_project(
            provider_scope={
                "ignore-local": True,
                "local-delegation": {"mode": "all-workers"},
            }
        ),
    )
    assert ignored["applied"] is False
    assert ignored["audit"]["source"] == "unknown"
    assert any(
        "model-override.outside-pool" in error for error in ignored["errors"]
    )


def test_task_12_tier_override_local_rejected(routing_engine):
    """``local`` is a source, never an abstract tier_override."""
    result = routing_engine.resolve_tier_override(
        {
            "target_agent": "developer",
            "payload": {"tier_override": "local"},
        },
        role="developer",
    )
    assert result["applied"] is False
    assert result["effective"] is None
    assert result["audit"]["decision"] == "rejected"
    assert any("Unknown tier" in error for error in result["errors"])


def test_task_12_signatures_and_dormant_contract():
    """Reference utilities stay dormant with unchanged signatures."""
    assert list(
        inspect.signature(
            DelegationSyntaxEngine.resolve_model_override
        ).parameters
    ) == ["self", "envelope", "provider", "role", "project_config", "provider_config"]
    assert list(
        inspect.signature(
            DelegationSyntaxEngine.resolve_tier_override
        ).parameters
    ) == ["self", "envelope", "role", "active_preset", "provider"]
    assert list(
        inspect.signature(DelegationSyntaxEngine.validate_envelope).parameters
    ) == ["self", "envelope", "schema_name", "agent_meta_root", "t_size_limit"]
    assert list(
        inspect.signature(
            DelegationSyntaxEngine._effective_model_pool
        ).parameters
    ) == ["self", "provider", "provider_config", "project_config"]

    for name in ("resolve_model_override", "resolve_tier_override"):
        doc = getattr(DelegationSyntaxEngine, name).__doc__ or ""
        assert "Dormant by design" in doc
    validate_doc = DelegationSyntaxEngine.validate_envelope.__doc__ or ""
    assert "not a runtime gate" in validate_doc


# ---------------------------------------------------------------------------
# D10/D11 stateless boundary (doc-only, no envelope/schema/counter fields)
# ---------------------------------------------------------------------------


def _schema_property_names() -> set[str]:
    schema = json.loads(
        (REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(
            encoding="utf-8"
        )
    )
    names: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict):
                names.update(props.keys())
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return names


def test_task_12_d10_d11_boundary(routing_engine):
    """D10 switch is not consulted; D11 limits add no envelope/counter field."""
    project_scope = {"local-delegation": {"mode": "all-workers"}}
    base_project = _project(provider_scope=project_scope)
    disabled_switch = _project(
        provider_scope={
            "local-delegation": {"mode": "all-workers", "runtime-instructions": False}
        }
    )
    enabled_switch = _project(
        provider_scope={
            "local-delegation": {"mode": "all-workers", "runtime-instructions": True}
        }
    )

    envelope = _base_envelope(
        target_agent="developer",
        payload={"t": "Fix", "model_override": "test/local-a"},
    )
    original_envelope = copy.deepcopy(envelope)

    base = _resolve_override(
        routing_engine, project=base_project, envelope=envelope
    )
    disabled = _resolve_override(
        routing_engine, project=disabled_switch, envelope=envelope
    )
    enabled = _resolve_override(
        routing_engine, project=enabled_switch, envelope=envelope
    )
    assert base["applied"] is True
    assert base["effective"] == "test/local-a"
    assert disabled == enabled == base

    # D10: no session override / runtime instruction field in envelope or result.
    assert envelope == original_envelope
    assert set(base) == {"requested", "effective", "applied", "errors", "audit"}
    assert set(base["audit"]) == {
        "event",
        "target_agent",
        "role",
        "provider",
        "requested",
        "source",
        "decision",
        "reason",
    }
    for forbidden in (
        "runtime_instructions",
        "runtime-instructions",
        "session",
        "session_override",
        "local_instruction",
    ):
        assert forbidden not in str(envelope)
        assert forbidden not in base["audit"]

    # D11: configured spawn-limits change no override decision and carry no
    # counter/envelope field.
    with_limits = _project(
        provider_scope=project_scope, spawn_limits=_SPAWN_LIMITS
    )
    limited = _resolve_override(
        routing_engine, project=with_limits, envelope=envelope
    )
    assert limited == base
    assert envelope == original_envelope
    for forbidden in (
        "spawn_counts",
        "spawn-inflight",
        "spawn_inflight",
        "spawn_limit",
        "spawn-limit",
        "max_total",
        "max-total",
    ):
        assert forbidden not in str(envelope)
        assert forbidden not in limited["audit"]

    # Schema exposes no D10/D11 envelope fields; payload shape unchanged.
    schema = json.loads(
        (REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(
            encoding="utf-8"
        )
    )
    payload_schema = schema["properties"]["payload"]
    assert set(payload_schema["properties"]) == {
        "t",
        "tier_override",
        "model_override",
    }
    assert set(payload_schema["items"]["properties"]) == {"t", "model_override"}
    property_names = _schema_property_names()
    for forbidden in (
        "runtime_instructions",
        "local_delegation",
        "local-delegation",
        "spawn_limits",
        "spawn-limits",
        "spawn_counts",
        "spawn_totals",
        "max_total",
        "max_parallel",
    ):
        assert forbidden not in property_names

    # Doc-only boundary contract is recorded on resolve_model_override.
    doc = DelegationSyntaxEngine.resolve_model_override.__doc__ or ""
    assert "stateless" in doc
    assert "runtime-instructions" in doc
    assert "spawn limits" in doc or "spawn-limits" in doc
