"""Consistency checks for the resolved orchestrator topology (IC-5).

SPEC-orchestrator-topology-2026-11-03, P2 (issue #1077), Task 14.

``check_orchestrator_topology`` is read-only: it resolves the topology exactly
like the sync does and reports WARNINGs — never a write, never an exit code.

Pinned here:

* ``degraded`` fires once per provider/run **only** when
  ``degraded_from is not None`` (a real declared != effective degradation);
  an unchanged ``UNVERIFIED => no`` cell must not warn (D9/AC-16).
* the cross-scope ``main-chat`` override produces exactly one
  ``main-chat-supersedes`` WARNING (AC-7).
* ``gate-inactive`` fires when the gate is wanted but the effective topology
  withholds the entry point (AC-20).
* ``default-agent-conflict`` fires for a user-owned ``default_agent`` on the
  orchestrator role while the topology is not ``primary`` (AC-14).
* several check IDs may fire for the same provider in the same run; each ID is
  emitted at most once per provider (not one WARNING in total).

Run: python3 -m pytest tests/test_orchestrator_topology_consistency.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.report import Severity  # noqa: E402
from lib.consistency.topology import check_orchestrator_topology  # noqa: E402

_DEGRADED = "orchestrator-topology.degraded"
_HYBRID = "orchestrator-topology.hybrid-unverified"
_MAIN_CHAT = "orchestrator-topology.main-chat-supersedes"
_GATE = "orchestrator-topology.gate-inactive"
_CONFLICT = "orchestrator-topology.default-agent-conflict"
_SINGLETON_REDUNDANT = "orchestrator-topology.singleton-redundant"
_INSTANCES_CLAMPED = "orchestrator-topology.instances-clamped"

_SUBAGENT_UNSUPPORTED_ID = "orchestrator-topology.subagent-unsupported"

_ACTIVE = SimpleNamespace(
    roles=frozenset({"orchestrator", "developer"}),
    known_roles=frozenset({"orchestrator", "developer"}),
)

# primary supported everywhere, no gate tier.
_SUPPORTED = {
    "topology_support": {"primary": True, "subagent": True, "hybrid": False},
    "topology_degrade": {"primary": None, "subagent": None, "hybrid": "subagent"},
    "topology_verified_state": {
        "primary": "DOCUMENTED",
        "subagent": "DOCUMENTED",
        "hybrid": "UNVERIFIED",
    },
}

# primary not supported -> degrade to subagent (a real degradation).
_PRIMARY_UNSUPPORTED = {
    "topology_support": {"primary": False, "subagent": True, "hybrid": False},
    "topology_degrade": {"primary": "subagent", "subagent": None, "hybrid": "subagent"},
    "topology_verified_state": {
        "primary": "UNVERIFIED",
        "subagent": "DOCUMENTED",
        "hybrid": "UNVERIFIED",
    },
}


def _check(tmp_path, config, *, providers=None, caps=None, pcs=None):
    provider_config = pcs or {
        name: {"primary-role": "orchestrator"} for name in (providers or ["Alpha"])
    }
    capabilities = caps or {name: dict(_SUPPORTED) for name in provider_config}
    return check_orchestrator_topology(
        tmp_path,
        config,
        provider_config=provider_config,
        capabilities=capabilities,
        providers=providers or list(provider_config),
        active_set=_ACTIVE,
    )


def _by_check(findings, check):
    return [f for f in findings if f.check == check]


def test_internal_checker_error_is_reported_as_error(tmp_path, monkeypatch):
    """An internal failure must be a visible ERROR, not a silent partial run."""
    from lib.consistency import topology as mod

    def _boom(_config):
        raise RuntimeError("synthetic orchestrator block failure")

    monkeypatch.setattr(mod, "_orchestrator_block", _boom)
    findings = mod.check_orchestrator_topology(tmp_path, {})
    assert [f.check for f in findings] == ["orchestrator-topology.check-error"]
    assert findings[0].severity is Severity.ERROR
    assert findings[0].file == ".meta-config/project.yaml"
    assert "RuntimeError" in findings[0].message


# --- degraded ---------------------------------------------------------------


def test_degraded_fires_once_for_a_real_degradation(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "primary"}},
        caps={"Alpha": dict(_PRIMARY_UNSUPPORTED)},
    )
    degraded = _by_check(findings, _DEGRADED)
    assert len(degraded) == 1
    assert degraded[0].severity == Severity.WARNING
    assert "primary" in degraded[0].message and "subagent" in degraded[0].message


def test_unchanged_no_cell_without_declaration_does_not_warn(tmp_path):
    # Unset key: derivation may fall back to subagent, but that is not a
    # degradation (degraded_from stays None — D9).
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict"}},
        caps={"Alpha": dict(_PRIMARY_UNSUPPORTED)},
    )
    assert _by_check(findings, _DEGRADED) == []


def test_degraded_is_one_per_provider_not_one_per_run(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "primary"}},
        providers=["Alpha", "Beta"],
        caps={"Alpha": dict(_PRIMARY_UNSUPPORTED), "Beta": dict(_PRIMARY_UNSUPPORTED)},
    )
    assert len(_by_check(findings, _DEGRADED)) == 2


# --- hybrid ----------------------------------------------------------------


def test_declared_hybrid_on_unverified_cell_warns(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "hybrid"}},
        caps={"Alpha": dict(_PRIMARY_UNSUPPORTED)},
    )
    assert len(_by_check(findings, _HYBRID)) == 1


# --- cross-scope main-chat -------------------------------------------------


def test_cross_scope_main_chat_override_is_exactly_one_warning(tmp_path):
    findings = _check(
        tmp_path,
        {
            "orchestrator": {
                "mode": "strict",
                "topology": "primary",
                "provider-overrides": {"Alpha": {"mode": "main-chat"}},
            }
        },
    )
    supersedes = _by_check(findings, _MAIN_CHAT)
    assert len(supersedes) == 1
    assert supersedes[0].severity == Severity.WARNING
    assert "Alpha" in supersedes[0].message
    # No same-scope error: the checker emits findings, never exits.
    assert all(f.severity != Severity.ERROR for f in findings)


# --- gate inactive ---------------------------------------------------------


def test_gate_inactive_when_topology_withholds_the_entry_point(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "subagent"}},
        pcs={"Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"}},
        caps={"Alpha": dict(_SUPPORTED, runtime_gate="permission")},
    )
    gate = _by_check(findings, _GATE)
    assert len(gate) == 1
    assert "subagent" in gate[0].message


def test_gate_inactive_absent_for_primary_topology(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "primary"}},
        pcs={"Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"}},
        caps={"Alpha": dict(_SUPPORTED, runtime_gate="permission")},
    )
    assert _by_check(findings, _GATE) == []


# --- default_agent conflict ------------------------------------------------


def test_user_owned_default_agent_conflicts_with_non_primary_topology(tmp_path):
    (tmp_path / "opencode.json").write_text(
        json.dumps({"default_agent": "orchestrator"}) + "\n", encoding="utf-8"
    )
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "subagent"}},
        pcs={"Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"}},
    )
    conflict = _by_check(findings, _CONFLICT)
    assert len(conflict) == 1
    assert "orchestrator" in conflict[0].message
    assert "no auto-delete" in conflict[0].suggestion.lower()


# --- B20: the shared gate document is read once per run --------------------


def test_gate_document_is_read_once_per_run(tmp_path, monkeypatch):
    """B20: two providers on one document share a single read, findings kept."""
    (tmp_path / "opencode.json").write_text(
        json.dumps({"default_agent": "orchestrator"}) + "\n", encoding="utf-8"
    )
    from lib import io as io_lib

    reads: list[str] = []
    original = io_lib.read_json_lenient

    def counting(path, *args, **kwargs):
        reads.append(Path(path).name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(io_lib, "read_json_lenient", counting)

    findings = _check(
        tmp_path,
        {"orchestrator": {"topology": "subagent"}},
        pcs={
            "Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"},
            "Beta": {"primary-role": "orchestrator", "settings_file": "opencode.json"},
        },
    )

    assert reads.count("opencode.json") == 1
    assert len(_by_check(findings, _CONFLICT)) == 2  # one per provider, unchanged
    assert {finding.check for finding in findings} == {_CONFLICT}


# --- B25: public isolation interface, no private foreign internals ---------


def test_topology_uses_no_private_isolation_internals():
    from lib.consistency import topology as mod

    source = Path(mod.__file__).read_text(encoding="utf-8")
    for private in ("_OPENCODE_STATE_FILE", "_STATE_DEFAULT_AGENT_KEY", "_read_state"):
        assert private not in source


def _write_managed_default_agent(root: Path, value: str) -> None:
    from lib import isolation

    state = root / isolation._OPENCODE_STATE_FILE
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(
        json.dumps({isolation._STATE_DEFAULT_AGENT_KEY: {"value": value}}),
        encoding="utf-8",
    )


def test_managed_default_agent_is_a_public_isolation_view(tmp_path):
    from lib import isolation

    assert isolation.managed_default_agent(tmp_path) is None
    _write_managed_default_agent(tmp_path, "orchestrator")
    assert isolation.managed_default_agent(tmp_path) == "orchestrator"


def test_managed_default_agent_is_not_a_conflict(tmp_path):
    """B25: a still-managed value is rolled back by the sync, not a finding."""
    (tmp_path / "opencode.json").write_text(
        json.dumps({"default_agent": "orchestrator"}) + "\n", encoding="utf-8"
    )
    _write_managed_default_agent(tmp_path, "orchestrator")

    findings = _check(
        tmp_path,
        {"orchestrator": {"topology": "subagent"}},
        pcs={"Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"}},
    )

    assert _by_check(findings, _CONFLICT) == []


# --- several IDs, each once ------------------------------------------------


def test_multiple_check_ids_fire_together_without_duplicates(tmp_path):
    (tmp_path / "opencode.json").write_text(
        json.dumps({"default_agent": "orchestrator"}) + "\n", encoding="utf-8"
    )
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "subagent"}},
        pcs={"Alpha": {"primary-role": "orchestrator", "settings_file": "opencode.json"}},
        caps={"Alpha": dict(_SUPPORTED, runtime_gate="permission")},
    )
    checks = [f.check for f in findings]
    assert checks.count(_GATE) == 1
    assert checks.count(_CONFLICT) == 1
    assert set(checks) == {_GATE, _CONFLICT}


# --- zero findings without the key -----------------------------------------


# --- O5: declared subagent on a provider without subagent support ----------

_SUBAGENT_UNSUPPORTED = {
    "topology_support": {"primary": False, "subagent": False, "hybrid": False},
    "topology_degrade": {"primary": "subagent", "subagent": None, "hybrid": "subagent"},
    "topology_verified_state": {
        "primary": "UNVERIFIED",
        "subagent": "UNVERIFIED",
        "hybrid": "UNVERIFIED",
    },
}


def test_declared_subagent_on_unsupported_provider_warns_once(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "subagent"}},
        caps={"Alpha": dict(_SUBAGENT_UNSUPPORTED)},
    )
    hits = _by_check(findings, _SUBAGENT_UNSUPPORTED_ID)
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "Alpha" in hits[0].message and "prose" in hits[0].message


def test_derived_subagent_on_unsupported_provider_does_not_warn(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict"}},
        caps={"Alpha": dict(_SUBAGENT_UNSUPPORTED)},
    )
    assert _by_check(findings, _SUBAGENT_UNSUPPORTED_ID) == []


def test_declared_subagent_on_supported_provider_does_not_warn(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "subagent"}},
    )
    assert _by_check(findings, _SUBAGENT_UNSUPPORTED_ID) == []


def test_declared_primary_degrading_does_not_double_warn(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "topology": "primary"}},
        caps={"Alpha": dict(_SUBAGENT_UNSUPPORTED)},
    )
    assert len(_by_check(findings, _DEGRADED)) == 1
    assert _by_check(findings, _SUBAGENT_UNSUPPORTED_ID) == []


def test_repository_without_the_key_produces_zero_findings():
    findings = check_orchestrator_topology(_REPO_ROOT, {})
    assert findings == []


# --- P3: singleton-redundant (INFO) ----------------------------------------


def test_singleton_with_one_instance_is_exactly_one_info(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "singleton": True}},
    )
    redundant = _by_check(findings, _SINGLETON_REDUNDANT)
    assert len(redundant) == 1
    assert redundant[0].severity == Severity.INFO
    assert "Alpha" in redundant[0].message
    assert "redundant" in redundant[0].message.lower()
    # Redundant, never an error: rc stays 0.
    assert all(f.severity != Severity.ERROR for f in findings)


def test_singleton_info_is_one_per_provider(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "singleton": True}},
        providers=["Alpha", "Beta"],
    )
    redundant = _by_check(findings, _SINGLETON_REDUNDANT)
    assert len(redundant) == 2
    assert {f.severity for f in redundant} == {Severity.INFO}


# --- P3: instances-clamped (WARNING) --------------------------------------


def test_three_instances_without_capability_warns_once(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "max-instances": 3}},
        caps={
            "Alpha": dict(
                _SUPPORTED,
                orchestrator_instances={"multiple": False},
            )
        },
    )
    clamped = _by_check(findings, _INSTANCES_CLAMPED)
    assert len(clamped) == 1
    assert clamped[0].severity == Severity.WARNING
    assert "Alpha" in clamped[0].message
    assert "1" in clamped[0].message
    assert all(f.severity != Severity.ERROR for f in findings)


def test_cross_scope_primary_override_with_global_multi_warns_once(tmp_path):
    findings = _check(
        tmp_path,
        {
            "orchestrator": {
                "mode": "strict",
                "max-instances": 3,
                "provider-overrides": {"Alpha": {"topology": "primary"}},
            }
        },
    )
    clamped = _by_check(findings, _INSTANCES_CLAMPED)
    assert len(clamped) == 1
    assert clamped[0].severity == Severity.WARNING
    assert "Alpha" in clamped[0].message
    # Effective N is 1: the cross-scope resolution is the G1 clamp.
    assert "1" in clamped[0].message
    assert all(f.severity != Severity.ERROR for f in findings)


def test_instance_checks_dedup_per_check_id_and_provider(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict", "max-instances": 3}},
        providers=["Alpha", "Beta"],
        caps={
            "Alpha": dict(
                _SUPPORTED, orchestrator_instances={"multiple": False}
            ),
            "Beta": dict(
                _SUPPORTED, orchestrator_instances={"multiple": False}
            ),
        },
    )
    assert len(_by_check(findings, _INSTANCES_CLAMPED)) == 2


def test_no_instance_findings_without_the_keys(tmp_path):
    findings = _check(
        tmp_path,
        {"orchestrator": {"mode": "strict"}},
    )
    assert _by_check(findings, _SINGLETON_REDUNDANT) == []
    assert _by_check(findings, _INSTANCES_CLAMPED) == []
