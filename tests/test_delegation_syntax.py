"""Tests for DelegationSyntaxEngine.validate_envelope().

validate_envelope() has no automatic runtime interception point (the
orchestrator dispatches subagents via the Agent/Task tool call, not through
this Python module — see docs/concepts/a2a-handoff-protocol.md §12). It is a
manually-invokable validation utility. These tests are what makes it a real,
usable asset instead of untested dead code.
"""

from pathlib import Path

import pytest

from scripts.lib import delegation_syntax
from scripts.lib.delegation_syntax import (
    _BARRIER_EXPECTATION,
    FANOUT_MECHANISMS,
    DelegationSyntaxEngine,
    expects_barrier_collect,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _base_envelope(**overrides):
    envelope = {
        "protocol_version": "1.0.0",
        "handoff_id": "HOFF-20260807-001",
        "source_agent": "orchestrator",
        "target_agent": "developer",
        "payload": {"t": "Fix the thing"},
        "delegation_depth": 1,
    }
    envelope.update(overrides)
    return envelope


def test_valid_envelope_has_no_errors():
    engine = DelegationSyntaxEngine()
    errors = engine.validate_envelope(_base_envelope(), agent_meta_root=REPO_ROOT)
    assert errors == []


def test_missing_required_field_is_reported():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope()
    del envelope["target_agent"]
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("target_agent" in e for e in errors)


def test_self_handoff_is_rejected():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(source_agent="developer", target_agent="developer")
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("Self-handoff" in e for e in errors)


def test_delegation_depth_within_default_max_is_accepted():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(delegation_depth=10)
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert errors == []


# --- Issue #346: depth gate degraded to documentation ---
# The former max_depth range check was removed from validate_envelope():
# platform limits (e.g. Claude Code's own subagent depth cap) already enforce
# a ceiling, so the local check was ritual without gate effect. The
# `max_depth` project.yaml configuration stays documented
# (docs/concepts/a2a-handoff-protocol.md) but is no longer plumbed through.

def test_delegation_depth_exceeding_max_is_not_enforced():
    """Issue #346: delegation_depth range is no longer a validation error —
    the gate was degraded to a documented convention."""
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(delegation_depth=11)
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert errors == []
    assert not any("out of range" in e for e in errors)


def test_validate_envelope_has_no_max_depth_parameter():
    """Issue #346: the enforced max_depth path (project.yaml plumbing) was
    removed — the parameter no longer exists on validate_envelope()."""
    import inspect
    params = inspect.signature(DelegationSyntaxEngine.validate_envelope).parameters
    assert "max_depth" not in params


def test_tier_override_must_be_string_when_present():
    """Structural tier_override check in validate_envelope; the full
    guardrails (preset bounds, downgrade block) live in resolve_tier_override
    (see tests/test_tier_override.py)."""
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(payload={"t": "Fix the thing", "tier_override": 7})
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("tier_override" in e for e in errors)

    ok = _base_envelope(payload={"t": "Fix the thing", "tier_override": "max"})
    assert engine.validate_envelope(ok, agent_meta_root=REPO_ROOT) == []


def test_get_schema_ref_known_names():
    engine = DelegationSyntaxEngine()
    assert engine.get_schema_ref("a2a-handoff") == "schemas/a2a-handoff.schema.json"
    assert engine.get_schema_ref("task-spec") == "schemas/handoffs/task-spec.schema.json"


def test_get_schema_ref_unknown_name_returns_empty_string():
    engine = DelegationSyntaxEngine()
    assert engine.get_schema_ref("does-not-exist") == ""


def test_full_schema_validation_catches_bad_handoff_id_format():
    pytest.importorskip("jsonschema")
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(handoff_id="not-a-valid-id")
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("does not match" in e for e in errors)


# --- Regression coverage for the 2026-08-07 A2A concept cleanup ---
# (docs/concepts/a2a-best-practice-analysis-2026-08.md): several envelope
# fields and project.yaml handoff config keys were removed because they had
# no consumer anywhere (neither code nor agent prompt text). These tests
# guard against them silently creeping back in.

_REMOVED_ENVELOPE_FIELDS = (
    "retry_count", "max_retries", "escalation", "timeout_seconds", "negotiated_format",
)
_REMOVED_DEFINITIONS = ("handoffRoute", "agentContract", "handoffRegistry")
_REMOVED_PROJECT_HANDOFF_KEYS = (
    "validate-before-delegate", "supersession-tracking", "strict-validation",
    "compact-mode", "max_retries", "human_approval_required", "protocol_routing",
    "token-budget",
)


def test_envelope_schema_has_no_unimplemented_fields():
    import json
    schema = json.loads((REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(encoding="utf-8"))
    for field in _REMOVED_ENVELOPE_FIELDS:
        assert field not in schema["properties"], f"{field} should have been removed (no implementation)"
    for definition in _REMOVED_DEFINITIONS:
        assert definition not in schema.get("definitions", {}), f"{definition} should have been removed (unused)"


# --- Issue #812: payload.t length is machine-enforced in the schema ---------

def test_envelope_schema_payload_t_declares_max_length():
    import json
    schema = json.loads((REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(encoding="utf-8"))
    payload = schema["properties"]["payload"]
    assert payload["properties"]["t"]["maxLength"] == 300
    # FANOUT batch form: every entry carries the same ceiling.
    assert payload["items"]["properties"]["t"]["maxLength"] == 300


def test_task_spec_schema_t_declares_max_length():
    import json
    schema = json.loads(
        (REPO_ROOT / "schemas" / "handoffs" / "task-spec.schema.json").read_text(encoding="utf-8")
    )
    assert schema["properties"]["t"]["maxLength"] == 300


def test_schema_max_length_matches_framework_default():
    """The schema ceiling and the config default must not drift (single source)."""
    import json
    from scripts.lib.config import DEFAULT_A2A_T_SIZE_LIMIT
    schema = json.loads((REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["payload"]["properties"]["t"]["maxLength"] == DEFAULT_A2A_T_SIZE_LIMIT


def test_payload_t_at_limit_is_accepted():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(payload={"t": "x" * 300})
    assert engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT) == []


def test_payload_t_over_limit_is_rejected():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(payload={"t": "x" * 301})
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("payload.t exceeds" in e and "301" in e for e in errors)


def test_custom_t_size_limit_is_honored():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(payload={"t": "x" * 50})
    assert any(
        "payload.t exceeds" in e
        for e in engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT, t_size_limit=40)
    )
    assert engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT, t_size_limit=50) == []


def test_batch_payload_entries_are_length_checked():
    engine = DelegationSyntaxEngine()
    envelope = _base_envelope(batch=True, payload=[{"task_id": "b1", "t": "x" * 301}])
    errors = engine.validate_envelope(envelope, agent_meta_root=REPO_ROOT)
    assert any("payload[0].t exceeds" in e for e in errors)


def test_project_config_schema_handoff_declares_only_known_keys():
    import json
    schema = json.loads((REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
    handoff_props = schema["properties"]["orchestrator"]["properties"]["handoff"]["properties"]
    assert set(handoff_props) == {"protocol", "t-size-limit"}


def test_local_project_yaml_handoff_block_has_no_dead_keys():
    import yaml as _yaml
    config = _yaml.safe_load((REPO_ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
    handoff_cfg = config.get("orchestrator", {}).get("handoff", {})
    for key in _REMOVED_PROJECT_HANDOFF_KEYS:
        assert key not in handoff_cfg, f"{key} should have been removed from project.yaml (no consumer)"


# ---------------------------------------------------------------------------
# Gemini native dispatch syntax (issue #674 Phase 3.2)
# ---------------------------------------------------------------------------

def test_gemini_delegate_entries_use_native_invoke_subagent():
    """The Gemini entries must carry the native `invoke_subagent` toolcall
    (the dispatch API the runtime exposes and the pipeline renderers already
    emit) instead of the former free-text instruction."""
    engine = DelegationSyntaxEngine()
    syntax = engine.get_syntax("Gemini")
    for key in ("delegate", "fanout", "parallel_group", "parallel_pattern"):
        value = syntax.get(key, "")
        assert "invoke_subagent" in value, (
            f"Gemini '{key}' must use the native invoke_subagent toolcall "
            "(issue #674 Phase 3.2)"
        )


def test_gemini_bootstrap_and_fallback_unchanged():
    """Phase 3.2 replaces ONLY the dispatch syntax — registration stays
    api-define_subagent (session-start), fallback stays self-processing."""
    engine = DelegationSyntaxEngine()
    syntax = engine.get_syntax("Gemini")
    assert syntax.get("bootstrap") == "api-define_subagent"
    assert "define_subagent" in syntax["bootstrap_sequence"][0]["template"]
    assert syntax.get("fallback")  # still present


def test_gemini_values_follow_string_encoding_conventions():
    """No {{var}} inside values (LLM would read them as unresolved sync
    placeholders); runtime slots use <angle-brackets> in the instructional
    entries (delegate/fanout/parallel_group). parallel_pattern follows the
    repo-wide concrete-example style (see the Claude/Codex entries).

    OMR-11: ``{{PAL_MODEL_SLOT}}`` is the one allowed exception — it is a
    build-time PAL token the delegation engine always resolves/removes before
    the prompt reaches the LLM (never an unresolved sync.py placeholder).
    """
    engine = DelegationSyntaxEngine()
    syntax = engine.get_syntax("Gemini")
    for key in ("delegate", "fanout", "parallel_group", "parallel_pattern"):
        value = syntax.get(key, "").replace("{{PAL_MODEL_SLOT}}", "")
        assert "{{" not in value, f"Gemini '{key}' must not contain {{...}} tokens"
    for key in ("delegate", "fanout", "parallel_group"):
        value = syntax.get(key, "")
        assert "<" in value and ">" in value, (
            f"Gemini '{key}' should keep the <angle-brackets> runtime-slot convention"
        )


def test_gemini_pal_placeholders_resolve_without_leftovers():
    """End-to-end: the PAL engine substitutes all delegation placeholders for
    Gemini and the output neither carries leftover {{PAL_*}} tokens nor an
    empty delegate instruction."""
    engine = DelegationSyntaxEngine()
    template = (
        "{{PAL_DELEGATE}}\n"
        "{{PAL_FANOUT}}\n"
        "{{PAL_PARALLEL_GROUP}}\n"
        "{{PAL_FALLBACK}}\n"
        "{{PAL_PARALLEL_PATTERN}}\n"
    )
    import re as _re
    resolved = engine.apply(template, provider="Gemini")
    assert not _re.search(r"\{\{PAL_[A-Z_]+\}\}", resolved)
    assert "invoke_subagent" in resolved


# ---------------------------------------------------------------------------
# FANOUT/BARRIER capability getters (issue #265)
# ---------------------------------------------------------------------------

# Capability matrix: provider → (fanout_mechanism, has_async_fanout,
# barrier_collect). Every provider of config/ai-providers.yaml must be
# mapped — conservative default for unverified parallelism is
# sequential-fallback / false.
_FANOUT_CAPABILITY_MATRIX = {
    # Issue #1723: interactive Claude dispatch is background-report (no sync
    # barrier, reports arrive as later wake-ups); modeled as default, not always.
    "Claude":     ("background-report",    True,  False),
    # Issue #1426: parallel dispatch, but collected as later reports — no
    # synchronous barrier (spike S-O2, OpenCode v2.4.2).
    "Opencode":   ("background-report",    True,  False),
    # #1728: native-batch mechanism can barrier by construction, but not live-verified
    # in repo — declared conservative false (unverified).
    "Gemini":     ("native-batch",         True,  False),
    "Continue":   ("sequential-fallback",  False, False),
    "Copilot":    ("sequential-fallback",  False, False),
    "Mammouth":   ("sequential-fallback",  False, False),
    # #1728: tool-mediated wait_agent barrier not live-verified — conservative false.
    "Codex":      ("tool-mediated",        True,  False),
    "ZCode":      ("sequential-fallback",  False, False),
    # #1728: AgentSwarm single-return barrier not live-verified — conservative false.
    "KimiCode":   ("swarm",                True,  False),
}


def test_get_fanout_mechanism_covers_all_providers():
    engine = DelegationSyntaxEngine()
    for provider, (mechanism, _async, _barrier) in _FANOUT_CAPABILITY_MATRIX.items():
        assert engine.get_fanout_mechanism(provider) == mechanism, provider


def test_has_async_fanout_matrix():
    engine = DelegationSyntaxEngine()
    for provider, (_mechanism, async_fanout, _barrier) in _FANOUT_CAPABILITY_MATRIX.items():
        assert engine.has_async_fanout(provider) is async_fanout, provider


def test_get_barrier_collect_matrix():
    engine = DelegationSyntaxEngine()
    for provider, (_mechanism, _async, barrier) in _FANOUT_CAPABILITY_MATRIX.items():
        assert engine.get_barrier_collect(provider) is barrier, provider


def test_all_ai_providers_have_fanout_mechanism_mapped():
    """Every provider registry entry must have a fanout_mechanism key — a new
    provider added to ai-providers.yaml without a mapping is config drift."""
    from scripts.lib.io import load_yaml_file
    providers = load_yaml_file(REPO_ROOT / "config" / "ai-providers.yaml") or {}
    engine = DelegationSyntaxEngine()
    for provider in (providers.get("providers") or {}):
        assert engine.get_fanout_mechanism(provider) is not None, (
            f"provider '{provider}' has no fanout_mechanism mapping "
            "(issue #265 capability matrix is incomplete)"
        )


def test_get_fanout_mechanism_unknown_key_raises():
    """Mechanism-key validation must fail loudly on config drift (spike §8
    step 1 acceptance criterion) — never silently degrade."""
    engine = DelegationSyntaxEngine()
    engine._capabilities_registry = {
        "capabilities": {"X": {"fanout_mechanism": "warp-drive"}},
    }
    with pytest.raises(ValueError, match="Unknown fanout_mechanism 'warp-drive'"):
        engine.get_fanout_mechanism("X")


def test_fanout_getters_fail_closed_for_unknown_provider():
    engine = DelegationSyntaxEngine()
    assert engine.get_fanout_mechanism("DoesNotExist") is None
    assert engine.has_async_fanout("DoesNotExist") is False
    assert engine.get_barrier_collect("DoesNotExist") is False


def test_barrier_collect_consistent_with_mechanism():
    """Declared barrier_collect must not over-claim: a mechanism that cannot
    provide a barrier (expected False) MUST NOT declare barrier_collect true.
    A conservative downgrade to false is allowed for mechanisms that could
    barrier but are not live-verified (#1728) — the dangerous case is the
    false positive guarded here and in fanout_contracts.py.
    """
    engine = DelegationSyntaxEngine()
    for provider in _FANOUT_CAPABILITY_MATRIX:
        mechanism = engine.get_fanout_mechanism(provider)
        expected = expects_barrier_collect(mechanism)
        declared = engine.get_barrier_collect(provider)
        if not expected:
            assert declared is False, (
                f"provider '{provider}' declares barrier_collect: true but "
                f"mechanism '{mechanism}' cannot provide a barrier (expected {expected})"
            )
        # expected True but declared False is a conservative/unverified downgrade (#1728).


def test_barrier_expectation_covers_every_mechanism():
    """The mapping must equal the mechanism set exactly — an added key without
    an explicit True/False decision (or a stale expectation for a removed key)
    fails here, and at import time in the module invariant."""
    assert set(_BARRIER_EXPECTATION) == FANOUT_MECHANISMS


def test_every_mechanism_has_a_strict_bool_barrier_expectation():
    """Every known mechanism resolves to a real ``bool`` — never a truthy
    sentinel and never a silent default."""
    for mechanism in FANOUT_MECHANISMS:
        expected = expects_barrier_collect(mechanism)
        assert type(expected) is bool, (mechanism, type(expected))


def test_expects_barrier_collect_raises_for_unmapped_mechanism():
    """An unmapped mechanism is loud, not a silent ``False`` (issue #1426 F3).

    Without this, a new mechanism added to ``FANOUT_MECHANISMS`` but forgotten
    in the barrier mapping would fail OPEN: ``fanout_contracts`` would demand
    ``barrier_collect: false`` from every provider using it.
    """
    with pytest.raises(ValueError, match="no barrier expectation"):
        expects_barrier_collect("warp-drive")


def test_none_mechanism_stays_fail_closed():
    """``None`` (provider without a mapping) keeps its documented fail-closed
    ``False`` — the loud raise is reserved for *unknown keys*."""
    assert expects_barrier_collect(None) is False


def test_import_time_invariant_rejects_incomplete_mapping(monkeypatch):
    """Construct the drift: a mechanism present in FANOUT_MECHANISMS but absent
    from the mapping must make the module invariant raise, not default."""
    extended = FANOUT_MECHANISMS | {"warp-drive"}
    monkeypatch.setattr(delegation_syntax, "FANOUT_MECHANISMS", extended)
    with pytest.raises(RuntimeError, match=r"missing=\['warp-drive'\]"):
        delegation_syntax._assert_barrier_expectation_exhaustive()


def test_background_report_mechanism_has_no_barrier():
    """Issue #1426: ``background-report`` dispatches in parallel but collects
    each result as a later report message — never at a synchronous barrier."""
    assert "background-report" in FANOUT_MECHANISMS
    assert expects_barrier_collect("background-report") is False


def test_declared_barrier_collect_matches_expectation_for_every_provider():
    """Issue #1426/#1728 regression guard: read config/provider-capabilities.yaml and
    assert no provider over-claims a barrier. A mechanism that cannot provide a
    barrier (expected False) MUST NOT declare barrier_collect true. A conservative
    downgrade to false is allowed for mechanisms that could barrier but are not
    live-verified (#1728). Data driven — no provider-name branch."""
    engine = DelegationSyntaxEngine()
    for provider, caps in (engine.capabilities_registry.get("capabilities") or {}).items():
        if not isinstance(caps, dict) or "fanout_mechanism" not in caps:
            continue
        mechanism = engine.get_fanout_mechanism(provider)
        expected = expects_barrier_collect(mechanism)
        declared = bool(caps.get("barrier_collect", False))
        if not expected:
            assert declared is False, (
                f"provider '{provider}' declares barrier_collect: {declared} "
                f"but mechanism '{mechanism}' cannot provide a barrier (expected {expected})"
            )
        # expected True but declared False is allowed (conservative/unverified, #1728).


def test_background_dispatch_providers_declare_no_barrier():
    """Issue #1426/#1723: background dispatch (``subagent-background`` always/default,
    dispatch returns at once, reports arrive later) can never coexist with
    ``barrier_collect: true``."""
    engine = DelegationSyntaxEngine()
    for provider, caps in (engine.capabilities_registry.get("capabilities") or {}).items():
        if not isinstance(caps, dict):
            continue
        if caps.get("subagent-background") not in ("always", "default"):
            continue
        assert bool(caps.get("barrier_collect", False)) is False, (
            f"provider '{provider}' is background-dispatch ({caps.get('subagent-background')}) "
            "but declares barrier_collect: true — contradictory contract (issue #1723)"
        )


# ---------------------------------------------------------------------------
# Model slot (OMR-11, SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07 IC-7)
# ---------------------------------------------------------------------------

def _write_slot_config(
    tmp_path,
    *,
    delegate="Dispatch{{PAL_MODEL_SLOT}}",
    fanout="Fanout{{PAL_MODEL_SLOT}}",
):
    """Minimal delegation-syntax registry declaring the model-slot extension."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "delegation-syntax.yaml").write_text(
        "delegation_syntax:\n"
        "  Claude:\n"
        f"    delegate: '{delegate}'\n"
        f"    fanout: '{fanout}'\n"
        "    model_slot: ', model=\"<model>\"'\n",
        encoding="utf-8",
    )
    return config_dir


def test_apply_replaces_model_slot(tmp_path):
    """An active slot renders the provider's declared slot shape verbatim.

    ``<model>`` stays the runtime placeholder: the orchestrator picks the
    concrete model from the pool at dispatch time, never at sync time.
    """
    engine = DelegationSyntaxEngine(config_dir=_write_slot_config(tmp_path))
    resolved = engine.apply("{{PAL_DELEGATE}}", "Claude", model_slot="<model>")
    assert resolved == 'Dispatch, model="<model>"'
    assert "<model>" in resolved


def test_apply_without_slot_keeps_delegate_bytes():
    """Without a caller-computed slot the dispatch strings stay byte-identical."""
    engine = DelegationSyntaxEngine()
    syntax = engine.get_syntax("Claude")
    expected = syntax["delegate"].removesuffix("{{PAL_MODEL_SLOT}}")
    assert "{{PAL_MODEL_SLOT}}" in syntax["delegate"]
    assert engine.apply("{{PAL_DELEGATE}}", "Claude") == expected
    assert engine.apply("{{PAL_DELEGATE}}", "Claude", model_slot=None) == expected
    # IC-7: fanout is a slot extension point too (delegate/fanout + model_slot);
    # without a caller-computed slot its bytes stay unchanged as well.
    expected_fanout = syntax["fanout"].removesuffix("{{PAL_MODEL_SLOT}}")
    assert engine.apply("{{PAL_FANOUT}}", "Claude") == expected_fanout
    assert engine.apply("{{PAL_FANOUT}}", "Claude", model_slot=None) == expected_fanout


def test_fanout_dispatch_renders_model_slot(tmp_path):
    """(a) IC-7: the fanout dispatch carries the model slot like delegate.

    Effective routing renders the provider's declared slot shape on the fanout
    block; without the slot the fanout text stays unchanged.
    """
    engine = DelegationSyntaxEngine(config_dir=_write_slot_config(tmp_path))
    assert engine.apply("{{PAL_FANOUT}}", "Claude", model_slot="<model>") == (
        'Fanout, model="<model>"')
    assert "<model>" not in engine.apply("{{PAL_FANOUT}}", "Claude")
    assert "<model>" not in engine.apply("{{PAL_FANOUT}}", "Claude", model_slot=None)


def test_every_provider_fanout_is_a_model_slot_extension_point():
    """(a) Every registered provider's fanout string carries {{PAL_MODEL_SLOT}}.

    Iterates config/ai-providers.yaml (the provider registry) rather than the
    local capability matrix, so a newly registered provider cannot silently
    skip this check (IC-7).
    """
    from scripts.lib.io import load_yaml_file
    providers = load_yaml_file(REPO_ROOT / "config" / "ai-providers.yaml") or {}
    engine = DelegationSyntaxEngine()
    for provider in (providers.get("providers") or {}):
        fanout = engine.get_syntax(provider).get("fanout", "")
        assert "{{PAL_MODEL_SLOT}}" in fanout, provider


def test_slot_only_for_orchestrator_and_effective():
    """The slot is built for the orchestrator role and an effective runtime
    model override only, never for other roles of the same provider."""
    from scripts.lib.agent_sync import _model_slot_for_role

    effective = {"ORCH_MODEL_ROUTING_EFFECTIVE": "true"}
    assert _model_slot_for_role("orchestrator", effective, {}) == "<model>"
    assert _model_slot_for_role("developer", effective, {}) == ""
    assert _model_slot_for_role(
        "orchestrator", {"ORCH_MODEL_ROUTING_EFFECTIVE": "false"}, {}
    ) == ""


def test_unmapped_token_warns_and_emits_empty(tmp_path):
    """Q1: no ``token_map`` values yet means no guessed runtime token.

    The capability hint stays empty and the engine warns
    ``model-slot.unmapped`` instead of emitting a slot.
    """
    from scripts.lib.agent_sync import _model_token_hint
    from scripts.lib.log import SyncLog

    hint = _model_token_hint("Gemini", {}, {"ORCH_MODEL_ROUTING_EFFECTIVE": "true"})
    assert hint == ""

    engine = DelegationSyntaxEngine(config_dir=_write_slot_config(tmp_path))
    log = SyncLog()
    resolved = engine.apply(
        "{{PAL_DELEGATE}}", "Claude", log=log, model_slot=hint
    )
    assert resolved == "Dispatch"
    assert any("model-slot.unmapped" in warning for warning in log.warnings)


def test_model_token_hint_uses_surface_overlay(monkeypatch):
    """(b) IC-3/IC-7: the by-surface token_map applies to the selected surface.

    The project config (``provider-options.<P>.surface-profile``) must reach
    ``_model_token_hint``; with an empty config the ``by-surface`` overlay is
    never merged and the hint stays empty.
    """
    from scripts.lib import agent_sync, providers

    caps = {
        "capabilities": {
            "X": {
                "runtime_model_override": {
                    "supported": True,
                    "verified_state": "VERIFIED-RUNTIME",
                    "tool_param": "model",
                    "value_kind": "enum-token",
                    "token_map": {},
                    "probe_ref": "probe/x",
                    "by-surface": {
                        "surface-a": {"token_map": {"balanced": "surface-token"}}
                    },
                }
            }
        }
    }
    monkeypatch.setattr(
        providers, "load_provider_capabilities", lambda *a, **k: caps)
    provider_config = {"X": {"surface-profiles": {"surface-a": {}}}}
    merged_vars = {"ORCH_MODEL_ROUTING_EFFECTIVE": "true"}

    # No selected profile: base declaration only (empty token_map -> no hint).
    assert agent_sync._model_token_hint("X", provider_config, merged_vars) == ""

    selected = {"provider-options": {"X": {"surface-profile": "surface-a"}}}
    hint = agent_sync._model_token_hint(
        "X", provider_config, merged_vars, selected)
    assert "surface-token" in hint


def test_tier_override_rejects_free():
    """AC-3: ``free`` is a pool source, not an abstract tier."""
    engine = DelegationSyntaxEngine()
    result = engine.resolve_tier_override(
        {"target_agent": "developer", "payload": {"tier_override": "free"}},
        role="developer",
    )
    assert result["applied"] is False
    assert result["effective"] is None
    assert any("Unknown tier" in error for error in result["errors"])


# ---------------------------------------------------------------------------
# OMR-12 (IC-8): A2A `model_override` contract
# ---------------------------------------------------------------------------
#
# ``resolve_model_override()`` is the testable reference implementation of the
# ``payload.model_override`` guardrails (dormant by design, like
# ``resolve_tier_override``). The synthetic config root keeps the tests
# independent of the shipped registry: only the local role-defaults table and
# the tier-override policy are needed.

_PROVIDER = "Test"
_PROVIDER_CONFIG = {
    "Test": {
        "model-format": "test/{model}",
        "model-tiers": {"fast": "cheap", "balanced": "mid", "powerful": "strong"},
    },
}


@pytest.fixture()
def routing_engine(tmp_path):
    """Engine over a synthetic root: role defaults + security-critical policy.

    The project-local empty ``Normal`` preset in :func:`_routing_project` keeps
    the real framework preset out of the pool, so the expected model IDs below
    are exactly the synthetic registry/collector entries.
    """
    config_dir = tmp_path / "agent-meta" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "role-defaults.yaml").write_text(
        "roles:\n"
        "  developer:\n    model: balanced\n"
        "  security-auditor:\n    model: powerful\n"
        "tier-override-policy:\n"
        "  security-critical-roles:\n"
        "  - security-auditor\n",
        encoding="utf-8",
    )
    return DelegationSyntaxEngine(config_dir=config_dir)


def _routing_project(**provider_scope):
    """Project config with collectors for ``Test``; extra keys go in the scope."""
    scope = {"free-models": ["free-a"], "preferred-models": ["pref-a"]}
    scope.update(provider_scope)
    return {
        "tier-presets": {"Normal": {"tiers": {}}},
        "orchestrator": {"provider-overrides": {_PROVIDER: scope}},
    }


def test_model_override_outside_pool_rejected(routing_engine):
    """A model outside the effective pool is discarded; the role default wins."""
    envelope = _base_envelope(
        target_agent="developer",
        payload={"t": "Fix", "model_override": "test/not-in-pool"},
    )
    result = routing_engine.resolve_model_override(
        envelope,
        _PROVIDER,
        project_config=_routing_project(),
        provider_config=_PROVIDER_CONFIG,
    )
    assert result["requested"] == "test/not-in-pool"
    assert result["applied"] is False
    assert result["effective"] == "test/mid"  # developer default: balanced
    assert result["audit"]["decision"] == "rejected"
    assert result["audit"]["source"] == "unknown"
    assert result["audit"]["reason"]
    assert any("model-override.outside-pool" in error for error in result["errors"])


def test_model_override_requires_provider(routing_engine):
    """``provider`` is mandatory and never derived from the envelope."""
    envelope = _base_envelope(payload={"t": "x", "model_override": "test/mid"})
    with pytest.raises(ValueError):
        routing_engine.resolve_model_override(envelope, "")


def test_model_override_batch_default_and_entry(routing_engine):
    """The object form's top-level value is the default; batch entries are independent.

    A JSON array has no slot for a sibling default, so in the batch form each
    entry carries its own value (an entry without one keeps the role default).
    """
    project = _routing_project()

    single = _base_envelope(
        target_agent="developer",
        payload={"t": "x", "model_override": "test/strong"},
    )
    result = routing_engine.resolve_model_override(
        single, _PROVIDER, project_config=project, provider_config=_PROVIDER_CONFIG
    )
    assert result["requested"] == "test/strong"
    assert result["applied"] is True
    assert result["effective"] == "test/strong"
    assert result["audit"]["source"] == "tier"

    batch = _base_envelope(
        batch=True,
        target_agent="developer",
        payload=[
            {"task_id": "b1", "t": "x"},
            {"task_id": "b2", "t": "y", "model_override": "test/cheap"},
        ],
    )
    result = routing_engine.resolve_model_override(
        batch, _PROVIDER, project_config=project, provider_config=_PROVIDER_CONFIG
    )
    assert result["requested"] is None
    assert result["effective"] == ["test/mid", "test/cheap"]
    assert result["applied"] == [False, True]
    assert [record["requested"] for record in result["audit"]] == ["test/cheap"]


def test_security_role_free_blocked_without_opt_in(routing_engine):
    """Free models for security-critical roles need ``allow-free-for-security``."""
    envelope = _base_envelope(
        target_agent="security-auditor",
        payload={"t": "Audit", "model_override": "test/free-a"},
    )
    blocked = routing_engine.resolve_model_override(
        envelope,
        _PROVIDER,
        project_config=_routing_project(),
        provider_config=_PROVIDER_CONFIG,
    )
    assert blocked["applied"] is False
    assert blocked["effective"] == "test/strong"  # security-auditor default: powerful
    assert blocked["audit"]["source"] == "free"
    assert blocked["audit"]["decision"] == "rejected"
    assert "allow-free-for-security" in blocked["audit"]["reason"]
    assert any(
        "model-routing.security-free-blocked" in error for error in blocked["errors"]
    )

    allowed = routing_engine.resolve_model_override(
        envelope,
        _PROVIDER,
        project_config=_routing_project(**{"allow-free-for-security": True}),
        provider_config=_PROVIDER_CONFIG,
    )
    assert allowed["applied"] is True
    assert allowed["effective"] == "test/free-a"
    assert allowed["audit"]["decision"] == "applied"
    assert "allow-free-for-security" in allowed["audit"]["reason"]
    assert allowed["errors"] == []


def test_audit_record_applied_and_rejected(routing_engine):
    """Every attempt yields a record with the fixed IC-8 field set."""
    envelope = _base_envelope(
        batch=True,
        target_agent="developer",
        payload=[
            {"task_id": "b1", "t": "x", "model_override": "test/pref-a"},
            {"task_id": "b2", "t": "y", "model_override": "test/nope"},
        ],
    )
    result = routing_engine.resolve_model_override(
        envelope,
        _PROVIDER,
        project_config=_routing_project(),
        provider_config=_PROVIDER_CONFIG,
    )
    applied, rejected = result["audit"]
    expected_keys = {
        "event",
        "target_agent",
        "role",
        "provider",
        "requested",
        "source",
        "decision",
        "reason",
    }
    assert set(applied) == expected_keys
    assert set(rejected) == expected_keys
    assert applied["event"] == "model_override"
    assert applied["target_agent"] == "developer"
    assert applied["role"] == "developer"
    assert applied["provider"] == _PROVIDER
    assert (applied["decision"], applied["source"]) == ("applied", "preferred")
    assert (rejected["decision"], rejected["source"]) == ("rejected", "unknown")
    assert applied["reason"] and rejected["reason"]
    assert result["effective"] == ["test/pref-a", "test/mid"]
    assert result["applied"] == [True, False]


def test_schema_accepts_model_override():
    """The schema declares the field on both payload shapes and the validator accepts it."""
    import json

    schema = json.loads(
        (REPO_ROOT / "schemas" / "a2a-handoff.schema.json").read_text(encoding="utf-8")
    )
    payload = schema["properties"]["payload"]
    assert payload["properties"]["model_override"]["type"] == "string"
    assert payload["items"]["properties"]["model_override"]["type"] == "string"

    engine = DelegationSyntaxEngine()
    single = _base_envelope(
        payload={"t": "x", "model_override": "claude-sonnet-5-5"}
    )
    assert engine.validate_envelope(single, agent_meta_root=REPO_ROOT) == []

    batch = _base_envelope(
        batch=True,
        payload=[
            {"task_id": "b1", "t": "x", "model_override": "claude-haiku-5-5"},
        ],
    )
    assert engine.validate_envelope(batch, agent_meta_root=REPO_ROOT) == []

    invalid = _base_envelope(payload={"t": "x", "model_override": 7})
    assert any(
        "model_override" in error
        for error in engine.validate_envelope(invalid, agent_meta_root=REPO_ROOT)
    )

# Progress-report gate of the checkpointing snippet (#1279)
# ---------------------------------------------------------------------------

#: The two complementary PAL keys around the checkpointing prose. PAL has no
#: {{else}}, so exactly one of them is "true" for every provider: Opencode
#: renders the expanded progress-report text, everyone else the baseline.
_PROGRESS_REPORT_KEYS = ("progress_report", "progress_report_baseline")


def test_every_provider_declares_exactly_one_progress_report_variant():
    """Guard: no provider may render both or neither checkpointing variant."""
    engine = DelegationSyntaxEngine()
    registry = engine.syntax_registry.get("delegation_syntax") or {}
    assert registry, "delegation-syntax.yaml is empty or unreadable"
    for provider, block in registry.items():
        declared = [
            key for key in _PROGRESS_REPORT_KEYS if (block or {}).get(key) == "true"
        ]
        assert len(declared) == 1, (
            f"provider '{provider}' declares {declared or 'no'} progress-report "
            f"variant(s) as true — exactly one of {_PROGRESS_REPORT_KEYS} is required"
        )


def test_route_source_phrases_do_not_name_removed_routing_keys():
    """Guard: no provider's ``route_source_phrase`` points at the removed
    ``name_index`` / ``routing.rules`` keys; the phrase names the derived
    routing data (§3) instead."""
    engine = DelegationSyntaxEngine()
    registry = engine.syntax_registry.get("delegation_syntax") or {}
    phrases = {
        provider: block["route_source_phrase"]
        for provider, block in registry.items()
        if (block or {}).get("route_source_phrase")
    }
    assert phrases, "no provider declares route_source_phrase"
    for provider, phrase in phrases.items():
        assert "name_index" not in phrase, f"{provider}: {phrase!r}"
        assert "routing.rules" not in phrase, f"{provider}: {phrase!r}"
