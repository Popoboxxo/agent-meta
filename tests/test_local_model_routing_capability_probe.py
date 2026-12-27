"""Runtime capability baseline and D4 probe-gate invariants (PLAN task-13).

SPEC-local-model-routing IC-6, D4, AC 34 / AC 50.

Pins the feature baseline in ``config/provider-capabilities.yaml`` (read-only):
no provider's effective ``runtime_model_override`` is ``VERIFIED-RUNTIME``;
the consumer predicate is exactly ``supported is True and
verified_state == "VERIFIED-RUNTIME"``; and the existing capability invariant
rejects ``VERIFIED-RUNTIME`` without a non-empty ``probe_ref`` or
``value_kind: enum-token`` without a non-empty ``token_map``. Negative probes
run only against in-memory or temporary copies -- the real framework config is
never modified.
"""
from __future__ import annotations

import copy
import shutil
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _path in (_REPO_ROOT, _REPO_ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from lib.consistency.model_routing import _capability_effective  # noqa: E402
from lib.providers import (  # noqa: E402
    load_provider_capabilities,
    load_providers_config,
    registered_provider_names,
)
from lib.surface_view import (  # noqa: E402
    merge_profile_override,
    resolve_runtime_model_capability,
)
from tests.test_provider_agnostic_dispatch import (  # noqa: E402
    _runtime_model_override_errors,
)

_CAPS_PATH = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_PLAN_PATH = _REPO_ROOT / "docs" / "plans" / "2026-12-26-local-model-routing-plan.md"
_EFFECTIVE_PREDICATE_TEXT = 'supported is True and verified_state == "VERIFIED-RUNTIME"'


def _base_declaration(declaration: dict) -> dict:
    return {key: value for key, value in declaration.items() if key != "by-surface"}


def test_task_13_capability_baseline():
    """AC 34: no provider is promoted in this feature baseline.

    Every registered provider keeps ``supported: false`` / ``UNVERIFIED`` in
    the base declaration; every declared surface overlay and every resolved
    surface selection stays non-effective under the unchanged D4 predicate.
    """
    capabilities = load_provider_capabilities(_REPO_ROOT)
    providers = registered_provider_names(_REPO_ROOT)
    provider_config = load_providers_config(_REPO_ROOT)

    assert providers, "provider registry must not be empty"
    assert _EFFECTIVE_PREDICATE_TEXT in _PLAN_PATH.read_text(encoding="utf-8")

    resolved_count = 0
    for provider in providers:
        declaration = capabilities.get(provider, {}).get("runtime_model_override")
        assert isinstance(declaration, dict), (
            f"Provider '{provider}' has no runtime_model_override declaration"
        )
        assert declaration.get("supported") is False, provider
        assert declaration.get("verified_state") == "UNVERIFIED", provider
        assert not _runtime_model_override_errors(declaration), provider

        base = resolve_runtime_model_capability(provider, {}, provider_config, capabilities)
        assert _capability_effective(base) is False, (provider, base)
        resolved_count += 1

        base_declaration = _base_declaration(declaration)
        for profile, overlay in (declaration.get("by-surface") or {}).items():
            assert isinstance(overlay, dict), (provider, profile)
            merged = merge_profile_override(copy.deepcopy(base_declaration), overlay)
            assert _capability_effective(merged) is False, (provider, profile, merged)

        profiles = sorted((provider_config.get(provider, {}).get("surface-profiles") or {}))
        for profile in profiles:
            config = {
                "ai-providers": [provider],
                "provider-options": {provider: {"surface-profile": profile}},
            }
            resolved = resolve_runtime_model_capability(
                provider,
                config,
                load_providers_config(_REPO_ROOT, config),
                capabilities,
            )
            assert _capability_effective(resolved) is False, (provider, profile, resolved)
            assert resolved.get("verified_state") != "VERIFIED-RUNTIME"
            resolved_count += 1

    assert resolved_count >= len(providers)


@pytest.mark.parametrize(
    ("capability", "expected"),
    [
        ({"supported": True, "verified_state": "VERIFIED-RUNTIME"}, True),
        ({"supported": False, "verified_state": "VERIFIED-RUNTIME"}, False),
        ({"supported": True, "verified_state": "UNVERIFIED"}, False),
        ({"supported": True, "verified_state": "DOCUMENTED"}, False),
        ({"supported": True, "verified_state": "verified-runtime"}, False),
        ({"supported": 1, "verified_state": "VERIFIED-RUNTIME"}, False),
        ({"supported": "true", "verified_state": "VERIFIED-RUNTIME"}, False),
        ({"verified_state": "VERIFIED-RUNTIME"}, False),
        ({"supported": True}, False),
        ({}, False),
    ],
)
def test_task_13_effective_predicate_is_exact(capability, expected):
    assert _capability_effective(capability) is expected
    assert _capability_effective(capability) == (
        capability.get("supported") is True
        and capability.get("verified_state") == "VERIFIED-RUNTIME"
    )


def test_task_13_d4_probe_procedure_referenced():
    """The binding D4 probe gate procedure is documented in the plan."""
    plan = _PLAN_PATH.read_text(encoding="utf-8")
    assert "## Runtime capability probe gate (D4)" in plan
    assert "tests/test_local_model_routing_capability_probe.py" in plan
    assert _EFFECTIVE_PREDICATE_TEXT in plan
    for needle in ("probe_ref", "token_map", "VERIFIED-RUNTIME", "supported: true"):
        assert needle in plan


def test_task_13_probe_gate_requires_probe_ref_and_token_map():
    """Existing invariant helper rejects unproven runtime promotions."""
    base = {
        "supported": False,
        "verified_state": "UNVERIFIED",
        "tool_param": None,
        "value_kind": None,
        "token_map": {},
        "probe_ref": None,
    }
    assert not _runtime_model_override_errors(base)

    promoted_without_probe = {**base, "supported": True, "verified_state": "VERIFIED-RUNTIME"}
    errors = _runtime_model_override_errors(promoted_without_probe)
    assert any("probe_ref" in error for error in errors)

    blank_probe = {**promoted_without_probe, "probe_ref": "   "}
    assert _runtime_model_override_errors(blank_probe)

    enum_without_tokens = {
        **promoted_without_probe,
        "probe_ref": "docs/analysis/evidence/synthetic-runtime-probe.md",
        "value_kind": "enum-token",
        "token_map": {},
    }
    assert any("token_map" in error for error in _runtime_model_override_errors(enum_without_tokens))

    enum_with_tokens = {**enum_without_tokens, "token_map": {"balanced": "synthetic-token"}}
    assert not _runtime_model_override_errors(enum_with_tokens)


def test_task_13_negative_probe_in_memory_fixture():
    """In-memory promotion fixture: predicate alone is not a probe gate."""
    unverified = {
        "supported": False,
        "verified_state": "UNVERIFIED",
        "tool_param": None,
        "value_kind": None,
        "token_map": {},
        "probe_ref": None,
    }
    promoted = {
        **unverified,
        "supported": True,
        "verified_state": "VERIFIED-RUNTIME",
        "tool_param": "model",
    }
    caps = {"Synthetic": {"runtime_model_override": promoted}}
    pcfg = {"Synthetic": {"surface-profiles": {}}}

    resolved = resolve_runtime_model_capability("Synthetic", {}, pcfg, caps)
    assert _capability_effective(resolved) is True
    assert _runtime_model_override_errors(resolved)


def test_task_13_negative_probe_on_temp_copy_only(tmp_path):
    """Promotion probe failure lives on a temp copy; real config stays intact."""
    real_before = _CAPS_PATH.read_bytes()
    temp_caps_path = tmp_path / "provider-capabilities.yaml"
    shutil.copyfile(_CAPS_PATH, temp_caps_path)

    data = yaml.safe_load(temp_caps_path.read_text(encoding="utf-8"))
    provider = registered_provider_names(_REPO_ROOT)[0]
    original = data["capabilities"][provider]["runtime_model_override"]
    candidate = _base_declaration(copy.deepcopy(original))
    candidate.update(
        {
            "supported": True,
            "verified_state": "VERIFIED-RUNTIME",
            "tool_param": "model",
            "value_kind": "enum-token",
            "probe_ref": None,
            "token_map": {},
        }
    )
    assert _runtime_model_override_errors(candidate)

    candidate["probe_ref"] = "docs/analysis/evidence/synthetic-runtime-probe.md"
    assert _runtime_model_override_errors(candidate)

    candidate["token_map"] = {"balanced": "synthetic-token"}
    assert not _runtime_model_override_errors(candidate)

    data["capabilities"][provider]["runtime_model_override"] = candidate
    temp_caps_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    temp_data = yaml.safe_load(temp_caps_path.read_text(encoding="utf-8"))
    assert temp_data["capabilities"][provider]["runtime_model_override"]["verified_state"] == (
        "VERIFIED-RUNTIME"
    )
    assert _CAPS_PATH.read_bytes() == real_before
