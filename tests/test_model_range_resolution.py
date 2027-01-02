"""Tests for the model_range tier clamp in model resolution (S2-T1, #960).

Covers IC-3 of SPEC-model-range-960 and plan decisions P2/P3/P5:

* the clamp in ``_resolve_model_raw`` (a role's resolved tier is clamped into
  the configured ``model_range`` bracket of its task size class);
* the fixpoint property of ``MODEL_RANGE_DEFAULT`` for the four developer
  roles;
* AC-1: byte-identical model IDs (frozen fixture list) for every role and all
  three primary providers when no ``model_range`` is configured;
* AC-4: the complete precedence matrix (overrides win over the clamp);
* non-clamp cases (missing size class, sparse range, ignore-tiers, concrete
  model ID, unmapped tier);
* preset normalization (an ``ultra`` bound under ``Cheap`` clamps to ``max``).
"""
from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path

import pytest

from scripts.lib import model_resolution
from scripts.lib.model_resolution import _model_range_bracket
from scripts.lib.providers import load_providers_config
from scripts.lib.roles import load_roles_config, resolve_model
from scripts.lib.tier_mapping import (
    MODEL_RANGE_DEFAULT,
    normalize_bracket_to_preset,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
_PROVIDER_CONFIG = load_providers_config(REPO_ROOT)
_PROVIDERS = ("Claude", "Gemini", "Opencode")


class _RecordingLog:
    """Minimal log sink that records warnings and debug messages."""

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.debugs: list[tuple[str, str]] = []

    def warn(self, message: str, p0: bool = False) -> None:
        self.warnings.append(message)

    def debug(self, target: str, message: str) -> None:
        self.debugs.append((target, message))


def _resolve(
    role: str,
    config: dict | None = None,
    *,
    provider: str = "Claude",
    root: Path = REPO_ROOT,
    provider_config: dict | None = None,
    log: _RecordingLog | None = None,
) -> str:
    project_config: dict = {"tier-preset": "Normal"}
    if config:
        project_config.update(config)
    return resolve_model(
        role=role,
        project_config=project_config,
        agent_meta_root=root,
        provider=provider,
        provider_config=provider_config or _PROVIDER_CONFIG,
        log=log,
    )


def _size_config(role: str, size_class: str, **extra: object) -> dict:
    """Project config declaring ``role``'s size class plus extra blocks."""
    config: dict = {
        "routing-overrides": {"roles": {role: {"size_class": size_class}}},
    }
    config.update(extra)
    return config


def _write_agent_root(tmp_path: Path, roles_yaml: str) -> Path:
    """Create a minimal agent-meta root with role defaults and tier presets."""
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "role-defaults.yaml").write_text(roles_yaml, encoding="utf-8")
    shutil.copyfile(
        REPO_ROOT / "config" / "tier-presets.yaml",
        config_dir / "tier-presets.yaml",
    )
    return tmp_path


# ---------------------------------------------------------------------------
# AC-1: frozen baseline (no model_range) for all roles x three providers
# ---------------------------------------------------------------------------

_BASELINE_MODELS: dict[str, dict[str, str]] = {
    "Claude": json.loads(
        '{"accessibility-specialist":"claude-sonnet-5-6","agent-meta-manager":"claude-haiku-5-5","agent-meta-scout":"claude-haiku-5-5","ai-governance-engineer":"claude-opus-5-6","ai-observability-engineer":"claude-sonnet-5-6","ai-security-guardian":"claude-opus-5-6","api-specialist":"claude-sonnet-5-6","app-lifecycle-governor":"claude-sonnet-5-6","backend-reviewer":"claude-sonnet-5-6","bug-feature-analyzer":"claude-haiku-5-5","chaos-engineer":"claude-sonnet-5-6","claude-expert":"claude-opus-5-6","code-reviewer":"claude-opus-5-6","concept-architect":"claude-opus-5-6","concept-reviewer":"claude-opus-5-6","concept-specifier":"claude-sonnet-5-6","context-engineer":"claude-sonnet-5-6","continue-expert":"claude-opus-5-6","control-framework-assessor":"claude-opus-5-6","copilot-expert":"claude-opus-5-6","copyeditor":"claude-sonnet-5-6","data-engineer":"claude-sonnet-5-6","database-engineer":"claude-opus-5-6","database-reviewer":"claude-opus-5-6","dependency-auditor":"claude-sonnet-5-6","design-system-architect":"claude-sonnet-5-6","developer":"claude-sonnet-5-6","devops-engineer":"claude-haiku-5-5","docker":"claude-haiku-5-5","documenter":"claude-haiku-5-5","e2e-tester":"claude-sonnet-5-6","effort-estimator":"claude-haiku-5-5","explorer":"claude-haiku-5-5","export-manager":"claude-haiku-5-5","feedback":"claude-haiku-5-5","fraud-risk-assessor":"claude-opus-5-6","frontend-component-engineer":"claude-sonnet-5-6","frontend-reviewer":"claude-sonnet-5-6","gemini-expert":"claude-sonnet-5-6","git":"claude-haiku-5-5","ideation":"claude-sonnet-5-6","incident-responder":"claude-sonnet-5-6","intern-developer":"claude-haiku-5-5","junior-developer":"claude-haiku-5-5","knowledge-curator":"claude-sonnet-5-6","knowledge-gardener":"claude-haiku-5-5","knowledge-indexer":"claude-haiku-5-5","knowledge-ingestor":"claude-sonnet-5-6","knowledge-linter":"claude-haiku-5-5","knowledge-migrator":"claude-sonnet-5-6","knowledge-querier":"claude-haiku-5-5","llm-evaluator":"claude-opus-5-6","log-analyzer":"claude-haiku-5-5","mammouth-expert":"claude-sonnet-5-6","memory-architect":"claude-sonnet-5-6","meta-doctor":"claude-haiku-5-5","meta-feedback":"claude-haiku-5-5","meta-optimizer":"claude-sonnet-5-6","opencode-expert":"claude-sonnet-5-6","openscad-developer":"claude-sonnet-5-6","orchestrator":"claude-sonnet-5-6","performance-optimizer":"claude-opus-5-6","planner":"claude-sonnet-5-6","plugin-lifecycle-manager":"claude-haiku-5-5","principal-developer":"claude-opus-5-6","privacy-compliance-officer":"claude-sonnet-5-6","product-manager":"claude-sonnet-5-6","prompt-engineer":"claude-sonnet-5-6","prompt-governor":"claude-sonnet-5-6","proofreader":"claude-sonnet-5-6","provider-expert":"claude-sonnet-5-6","rag-engineer":"claude-sonnet-5-6","red-team-agent":"claude-sonnet-5-6","refactoring-specialist":"claude-sonnet-5-6","release":"claude-haiku-5-5","reproducible-builds-engineer":"claude-sonnet-5-6","requirements":"claude-haiku-5-5","risk-based-audit-planner":"claude-sonnet-5-6","se-architect":"claude-opus-5-6","se-component-requirements":"claude-sonnet-5-6","se-critic":"claude-opus-5-6","se-developer":"claude-sonnet-5-6","se-integration-and-test-manager":"claude-sonnet-5-6","se-interface-mgr":"claude-haiku-5-5","se-junior-developer":"claude-haiku-5-5","se-requirements":"claude-sonnet-5-6","se-senior-developer":"claude-opus-5-6","se-termination":"claude-haiku-5-5","se-test-engineer":"claude-sonnet-5-6","se-testreviewer":"claude-opus-5-6","se-validator":"claude-opus-5-6","se-verifier":"claude-sonnet-5-6","secrets-manager":"claude-sonnet-5-6","security-auditor":"claude-opus-5-6","senior-developer":"claude-opus-5-6","sre-engineer":"claude-sonnet-5-6","technical-writer":"claude-haiku-5-5","template-auditor":"claude-haiku-5-5","test-executor":"claude-haiku-5-5","tester":"claude-haiku-5-5","ui-reviewer":"claude-sonnet-5-6","ui-ux-designer":"claude-sonnet-5-6","ux-researcher":"claude-sonnet-5-6","validator":"claude-sonnet-5-6"}'
    ),
    "Gemini": json.loads(
        '{"accessibility-specialist":"gemini-3.1-pro-low","agent-meta-manager":"gemini-3.5-flash-high","agent-meta-scout":"gemini-3.5-flash-high","ai-governance-engineer":"gemini-3.1-pro-high","ai-observability-engineer":"gemini-3.1-pro-low","ai-security-guardian":"gemini-3.1-pro-high","api-specialist":"gemini-3.1-pro-low","app-lifecycle-governor":"gemini-3.1-pro-low","backend-reviewer":"gemini-3.1-pro-low","bug-feature-analyzer":"gemini-3.5-flash-high","chaos-engineer":"gemini-3.1-pro-low","claude-expert":"gemini-3.1-pro-high","code-reviewer":"gemini-3.1-pro-high","concept-architect":"gemini-3.1-pro-high","concept-reviewer":"gemini-3.1-pro-high","concept-specifier":"gemini-3.1-pro-low","context-engineer":"gemini-3.1-pro-low","continue-expert":"gemini-3.1-pro-high","control-framework-assessor":"gemini-3.1-pro-high","copilot-expert":"gemini-3.1-pro-high","copyeditor":"gemini-3.1-pro-low","data-engineer":"gemini-3.1-pro-low","database-engineer":"gemini-3.1-pro-high","database-reviewer":"gemini-3.1-pro-high","dependency-auditor":"gemini-3.1-pro-low","design-system-architect":"gemini-3.1-pro-low","developer":"gemini-3.1-pro-low","devops-engineer":"gemini-3.5-flash-high","docker":"gemini-3.5-flash-high","documenter":"gemini-3.5-flash-high","e2e-tester":"gemini-3.1-pro-low","effort-estimator":"gemini-3.5-flash-high","explorer":"gemini-3.5-flash-high","export-manager":"gemini-3.5-flash-high","feedback":"gemini-3.5-flash-medium","fraud-risk-assessor":"gemini-3.1-pro-high","frontend-component-engineer":"gemini-3.1-pro-low","frontend-reviewer":"gemini-3.1-pro-low","gemini-expert":"gemini-3.1-pro-low","git":"gemini-3.5-flash-medium","ideation":"gemini-3.1-pro-low","incident-responder":"gemini-3.1-pro-low","intern-developer":"gemini-3.5-flash-medium","junior-developer":"gemini-3.5-flash-high","knowledge-curator":"gemini-3.1-pro-low","knowledge-gardener":"gemini-3.5-flash-medium","knowledge-indexer":"gemini-3.5-flash-medium","knowledge-ingestor":"gemini-3.1-pro-low","knowledge-linter":"gemini-3.5-flash-high","knowledge-migrator":"gemini-3.1-pro-low","knowledge-querier":"gemini-3.5-flash-high","llm-evaluator":"gemini-3.1-pro-high","log-analyzer":"gemini-3.5-flash-high","mammouth-expert":"gemini-3.1-pro-low","memory-architect":"gemini-3.1-pro-low","meta-doctor":"gemini-3.5-flash-high","meta-feedback":"gemini-3.5-flash-high","meta-optimizer":"gemini-3.1-pro-low","opencode-expert":"gemini-3.1-pro-low","openscad-developer":"gemini-3.1-pro-low","orchestrator":"gemini-3.1-pro-low","performance-optimizer":"gemini-3.1-pro-high","planner":"gemini-3.1-pro-low","plugin-lifecycle-manager":"gemini-3.5-flash-high","principal-developer":"gemini-3.1-pro-high","privacy-compliance-officer":"gemini-3.1-pro-low","product-manager":"gemini-3.1-pro-low","prompt-engineer":"gemini-3.1-pro-low","prompt-governor":"gemini-3.1-pro-low","proofreader":"gemini-3.1-pro-low","provider-expert":"gemini-3.1-pro-low","rag-engineer":"gemini-3.1-pro-low","red-team-agent":"gemini-3.1-pro-low","refactoring-specialist":"gemini-3.1-pro-low","release":"gemini-3.5-flash-high","reproducible-builds-engineer":"gemini-3.1-pro-low","requirements":"gemini-3.5-flash-high","risk-based-audit-planner":"gemini-3.1-pro-low","se-architect":"gemini-3.1-pro-high","se-component-requirements":"gemini-3.1-pro-low","se-critic":"gemini-3.1-pro-high","se-developer":"gemini-3.1-pro-low","se-integration-and-test-manager":"gemini-3.1-pro-low","se-interface-mgr":"gemini-3.5-flash-high","se-junior-developer":"gemini-3.5-flash-high","se-requirements":"gemini-3.1-pro-low","se-senior-developer":"gemini-3.1-pro-high","se-termination":"gemini-3.5-flash-high","se-test-engineer":"gemini-3.1-pro-low","se-testreviewer":"gemini-3.1-pro-high","se-validator":"gemini-3.1-pro-high","se-verifier":"gemini-3.1-pro-low","secrets-manager":"gemini-3.1-pro-low","security-auditor":"gemini-3.1-pro-high","senior-developer":"gemini-3.1-pro-high","sre-engineer":"gemini-3.1-pro-low","technical-writer":"gemini-3.5-flash-high","template-auditor":"gemini-3.5-flash-high","test-executor":"gemini-3.5-flash-medium","tester":"gemini-3.5-flash-high","ui-reviewer":"gemini-3.1-pro-low","ui-ux-designer":"gemini-3.1-pro-low","ux-researcher":"gemini-3.1-pro-low","validator":"gemini-3.1-pro-low"}'
    ),
    "Opencode": json.loads(
        '{"accessibility-specialist":"opencode-go/deepseek-v4.1-flash","agent-meta-manager":"opencode-go/deepseek-v4.1-flash","agent-meta-scout":"opencode-go/deepseek-v4.1-flash","ai-governance-engineer":"opencode-go/deepseek-v4.1-flash","ai-observability-engineer":"opencode-go/deepseek-v4.1-flash","ai-security-guardian":"opencode-go/deepseek-v4.1-flash","api-specialist":"opencode-go/deepseek-v4.1-flash","app-lifecycle-governor":"opencode-go/deepseek-v4.1-flash","backend-reviewer":"opencode-go/deepseek-v4.1-flash","bug-feature-analyzer":"opencode-go/deepseek-v4.1-flash","chaos-engineer":"opencode-go/deepseek-v4.1-flash","claude-expert":"opencode-go/deepseek-v4.1-flash","code-reviewer":"opencode-go/deepseek-v4.1-flash","concept-architect":"opencode-go/deepseek-v4.1-flash","concept-reviewer":"opencode-go/deepseek-v4.1-flash","concept-specifier":"opencode-go/deepseek-v4.1-flash","context-engineer":"opencode-go/deepseek-v4.1-flash","continue-expert":"opencode-go/deepseek-v4.1-flash","control-framework-assessor":"opencode-go/deepseek-v4.1-flash","copilot-expert":"opencode-go/deepseek-v4.1-flash","copyeditor":"opencode-go/deepseek-v4.1-flash","data-engineer":"opencode-go/deepseek-v4.1-flash","database-engineer":"opencode-go/deepseek-v4.1-flash","database-reviewer":"opencode-go/deepseek-v4.1-flash","dependency-auditor":"opencode-go/deepseek-v4.1-flash","design-system-architect":"opencode-go/deepseek-v4.1-flash","developer":"opencode-go/deepseek-v4.1-flash","devops-engineer":"opencode-go/deepseek-v4.1-flash","docker":"opencode-go/deepseek-v4.1-flash","documenter":"opencode-go/deepseek-v4.1-flash","e2e-tester":"opencode-go/deepseek-v4.1-flash","effort-estimator":"opencode-go/deepseek-v4.1-flash","explorer":"opencode-go/deepseek-v4.1-flash","export-manager":"opencode-go/deepseek-v4.1-flash","feedback":"opencode-go/deepseek-v4.1-flash","fraud-risk-assessor":"opencode-go/deepseek-v4.1-flash","frontend-component-engineer":"opencode-go/deepseek-v4.1-flash","frontend-reviewer":"opencode-go/deepseek-v4.1-flash","gemini-expert":"opencode-go/deepseek-v4.1-flash","git":"opencode-go/deepseek-v4.1-flash","ideation":"opencode-go/deepseek-v4.1-flash","incident-responder":"opencode-go/deepseek-v4.1-flash","intern-developer":"opencode-go/deepseek-v4.1-flash","junior-developer":"opencode-go/deepseek-v4.1-flash","knowledge-curator":"opencode-go/deepseek-v4.1-flash","knowledge-gardener":"opencode-go/deepseek-v4.1-flash","knowledge-indexer":"opencode-go/deepseek-v4.1-flash","knowledge-ingestor":"opencode-go/deepseek-v4.1-flash","knowledge-linter":"opencode-go/deepseek-v4.1-flash","knowledge-migrator":"opencode-go/deepseek-v4.1-flash","knowledge-querier":"opencode-go/deepseek-v4.1-flash","llm-evaluator":"opencode-go/deepseek-v4.1-flash","log-analyzer":"opencode-go/deepseek-v4.1-flash","mammouth-expert":"opencode-go/deepseek-v4.1-flash","memory-architect":"opencode-go/deepseek-v4.1-flash","meta-doctor":"opencode-go/deepseek-v4.1-flash","meta-feedback":"opencode-go/deepseek-v4.1-flash","meta-optimizer":"opencode-go/deepseek-v4.1-flash","opencode-expert":"opencode-go/deepseek-v4.1-flash","openscad-developer":"opencode-go/deepseek-v4.1-flash","orchestrator":"opencode-go/deepseek-v4.1-flash","performance-optimizer":"opencode-go/deepseek-v4.1-flash","planner":"opencode-go/deepseek-v4.1-flash","plugin-lifecycle-manager":"opencode-go/deepseek-v4.1-flash","principal-developer":"opencode-go/deepseek-v4-pro","privacy-compliance-officer":"opencode-go/deepseek-v4.1-flash","product-manager":"opencode-go/deepseek-v4.1-flash","prompt-engineer":"opencode-go/deepseek-v4.1-flash","prompt-governor":"opencode-go/deepseek-v4.1-flash","proofreader":"opencode-go/deepseek-v4.1-flash","provider-expert":"opencode-go/deepseek-v4.1-flash","rag-engineer":"opencode-go/deepseek-v4.1-flash","red-team-agent":"opencode-go/deepseek-v4.1-flash","refactoring-specialist":"opencode-go/deepseek-v4.1-flash","release":"opencode-go/deepseek-v4.1-flash","reproducible-builds-engineer":"opencode-go/deepseek-v4.1-flash","requirements":"opencode-go/deepseek-v4.1-flash","risk-based-audit-planner":"opencode-go/deepseek-v4.1-flash","se-architect":"opencode-go/deepseek-v4.1-flash","se-component-requirements":"opencode-go/deepseek-v4.1-flash","se-critic":"opencode-go/deepseek-v4.1-flash","se-developer":"opencode-go/deepseek-v4.1-flash","se-integration-and-test-manager":"opencode-go/deepseek-v4.1-flash","se-interface-mgr":"opencode-go/deepseek-v4.1-flash","se-junior-developer":"opencode-go/deepseek-v4.1-flash","se-requirements":"opencode-go/deepseek-v4.1-flash","se-senior-developer":"opencode-go/deepseek-v4.1-flash","se-termination":"opencode-go/deepseek-v4.1-flash","se-test-engineer":"opencode-go/deepseek-v4.1-flash","se-testreviewer":"opencode-go/deepseek-v4.1-flash","se-validator":"opencode-go/deepseek-v4.1-flash","se-verifier":"opencode-go/deepseek-v4.1-flash","secrets-manager":"opencode-go/deepseek-v4.1-flash","security-auditor":"opencode-go/deepseek-v4.1-flash","senior-developer":"opencode-go/deepseek-v4.1-flash","sre-engineer":"opencode-go/deepseek-v4.1-flash","technical-writer":"opencode-go/deepseek-v4.1-flash","template-auditor":"opencode-go/deepseek-v4.1-flash","test-executor":"opencode-go/deepseek-v4.1-flash","tester":"opencode-go/deepseek-v4.1-flash","ui-reviewer":"opencode-go/deepseek-v4.1-flash","ui-ux-designer":"opencode-go/deepseek-v4.1-flash","ux-researcher":"opencode-go/deepseek-v4.1-flash","validator":"opencode-go/deepseek-v4.1-flash"}'
    ),
}


def test_ac1_without_model_range_is_identical_for_all_roles_and_providers() -> None:
    """Without ``model_range`` every role resolves exactly as the frozen baseline."""
    roles = sorted(load_roles_config(REPO_ROOT)["roles"])
    assert set(roles) == set(_BASELINE_MODELS["Claude"])
    assert set(_BASELINE_MODELS) == set(_PROVIDERS)
    for provider in _PROVIDERS:
        log = _RecordingLog()
        for role in roles:
            resolved = _resolve(role, provider=provider, log=log)
            assert resolved == _BASELINE_MODELS[provider][role], (
                f"{provider}/{role}: expected {_BASELINE_MODELS[provider][role]!r}, "
                f"got {resolved!r}"
            )
        assert not [w for w in log.warnings if "model-tier.unmapped" in w]
        assert log.warnings == []


# ---------------------------------------------------------------------------
# _model_range_bracket contract
# ---------------------------------------------------------------------------


def test_model_range_bracket_returns_none_without_range() -> None:
    assert _model_range_bracket("git", {}, REPO_ROOT) is None
    assert _model_range_bracket("git", {"model_range": {}}, REPO_ROOT) is None


def test_model_range_bracket_reads_project_routing_roles() -> None:
    config = {
        "model_range": MODEL_RANGE_DEFAULT,
        "routing": {"roles": {"developer": {"size_class": "S"}}},
    }
    assert _model_range_bracket("developer", config, REPO_ROOT) == (
        "nano",
        "balanced",
    )


def test_model_range_bracket_reads_routing_overrides_roles() -> None:
    config = {
        "model_range": MODEL_RANGE_DEFAULT,
        "routing-overrides": {"roles": {"developer": {"size_class": "L"}}},
    }
    assert _model_range_bracket("developer", config, REPO_ROOT) == (
        "balanced",
        "max",
    )


def test_model_range_bracket_falls_back_to_role_defaults() -> None:
    # role-defaults.yaml declares git -> routing.size_class: S
    assert _model_range_bracket(
        "git", {"model_range": MODEL_RANGE_DEFAULT}, REPO_ROOT
    ) == ("nano", "balanced")


def test_model_range_bracket_project_size_class_beats_role_defaults() -> None:
    config = {
        "model_range": MODEL_RANGE_DEFAULT,
        "routing-overrides": {"roles": {"git": {"size_class": "XL"}}},
    }
    assert _model_range_bracket("git", config, REPO_ROOT) == ("powerful", "max")


@pytest.mark.parametrize("invalid", ["XXL", "s", ["S"], 1])
def test_invalid_size_class_override_keeps_the_framework_clamp(invalid: object) -> None:
    base = {"model_range": MODEL_RANGE_DEFAULT}
    override = _size_config("git", invalid, model_range=MODEL_RANGE_DEFAULT)
    assert _model_range_bracket("git", override, REPO_ROOT) == ("nano", "balanced")
    assert _resolve("git", override) == _resolve("git", base)


def test_size_class_override_of_a_non_framework_role_applies() -> None:
    """Stage 3 Task 3 Step 4: project roles take the override too."""
    config = _size_config("billing-expert", "S", model_range=MODEL_RANGE_DEFAULT)
    assert _model_range_bracket("billing-expert", config, REPO_ROOT) == (
        "nano",
        "balanced",
    )


def test_model_range_bracket_unknown_size_returns_none() -> None:
    config = {"model_range": {"S": {"min": "nano", "max": "balanced"}}}
    assert _model_range_bracket("senior-developer", config, REPO_ROOT) is None


# ---------------------------------------------------------------------------
# Grundfall + P2 fixpoints
# ---------------------------------------------------------------------------


def test_clamps_tier_above_range_to_max() -> None:
    """Role with size_class S and model powerful is clamped to balanced."""
    # senior-developer defaults to model: powerful (claude-opus-5-6 in Normal).
    baseline = _resolve("senior-developer")
    assert baseline == _BASELINE_MODELS["Claude"]["senior-developer"]

    config = _size_config(
        "senior-developer", "S", model_range=MODEL_RANGE_DEFAULT
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == "claude-sonnet-5-6", (
        f"powerful must clamp into S [nano, balanced], got {resolved!r}"
    )
    assert resolved != baseline


@pytest.mark.parametrize(
    "role,size_class",
    [
        ("junior-developer", "S"),
        ("developer", "M"),
        ("senior-developer", "L"),
        ("principal-developer", "XL"),
    ],
)
def test_p2_default_range_fixpoints_are_noops(role: str, size_class: str) -> None:
    """The four developer roles are fixed points of their own size (P2)."""
    base = _resolve(role, _size_config(role, size_class))
    with_range = _resolve(
        role,
        _size_config(role, size_class, model_range=MODEL_RANGE_DEFAULT),
    )
    assert with_range == base
    assert with_range == _BASELINE_MODELS["Claude"][role]


# ---------------------------------------------------------------------------
# AC-4: precedence matrix
# ---------------------------------------------------------------------------


def test_precedence_model_override_all_disables_clamp() -> None:
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{"model-override-all": {"Claude": "max"}},
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == "claude-opus-5-6", (
        f"model-override-all must bypass the clamp, got {resolved!r}"
    )


def test_precedence_model_inherit_main_chat_returns_empty() -> None:
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{"model-inherit-main-chat": {"Claude": True}},
    )
    assert _resolve("senior-developer", config) == ""


def test_precedence_model_overrides_wins_over_clamp() -> None:
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{"model-overrides": {"Claude": {"senior-developer": "max"}}},
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == "claude-opus-5-6", (
        f"model-overrides must win over the clamp, got {resolved!r}"
    )


def test_precedence_tier_overrides_wins_outside_clamp() -> None:
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{"tier-overrides": {"senior-developer": "max"}},
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == "claude-opus-5-6", (
        f"tier-overrides must win even outside the bracket, got {resolved!r}"
    )


def test_precedence_provider_tier_overrides_wins_after_clamp() -> None:
    sentinel = "claude-sentinel-after-clamp"
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{"provider-tier-overrides": {"Claude": {"balanced": sentinel}}},
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == sentinel, (
        f"provider-tier-overrides must apply to the clamped tier, got {resolved!r}"
    )


# ---------------------------------------------------------------------------
# Non-clamp cases
# ---------------------------------------------------------------------------


def test_no_clamp_without_size_class() -> None:
    resolved = _resolve(
        "senior-developer", {"model_range": MODEL_RANGE_DEFAULT}
    )
    assert resolved == "claude-opus-5-6"


def test_no_clamp_for_sparse_range_missing_size() -> None:
    config = _size_config(
        "senior-developer",
        "XL",
        model_range={"S": {"min": "nano", "max": "balanced"}},
    )
    resolved = _resolve("senior-developer", config)
    assert resolved == "claude-opus-5-6"


def test_ignore_tiers_disables_clamp_and_uses_collector_fallback() -> None:
    provider_config = {
        "Claude": {
            "model-format": "{model}",
            "model-tiers": {
                "nano": "tier-nano",
                "fast": "tier-fast",
                "balanced": "tier-balanced",
                "powerful": "tier-powerful",
                "max": "tier-max",
            },
            "free-models": ["collector-fallback-model"],
        }
    }
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        orchestrator={"ignore-tiers": True},
    )
    resolved = _resolve("senior-developer", config, provider_config=provider_config)
    assert resolved == "collector-fallback-model", (
        f"ignore-tiers must win over the clamp and use the collector fallback, got {resolved!r}"
    )


def test_concrete_model_id_is_not_clamped(tmp_path: Path) -> None:
    root = _write_agent_root(
        tmp_path,
        "roles:\n"
        "  model-id-role:\n"
        "    model: claude-sonnet-5-6\n"
        "    routing:\n"
        "      size_class: S\n",
    )
    config = {"model_range": {"S": {"min": "nano", "max": "fast"}}}
    resolved = _resolve("model-id-role", config, root=root)
    assert resolved == "claude-sonnet-5-6"


def test_unmapped_ultra_tier_under_cheap_is_not_clamped_and_warns() -> None:
    config = _size_config(
        "senior-developer",
        "S",
        model_range=MODEL_RANGE_DEFAULT,
        **{
            "tier-preset": "Cheap",
            "model-overrides": {"Claude": {"senior-developer": "ultra"}},
        },
    )
    log = _RecordingLog()
    resolved = _resolve("senior-developer", config, log=log)
    assert resolved == "", (
        f"an unmapped explicit tier must stay '' (never a silent value), got {resolved!r}"
    )
    unmapped = [w for w in log.warnings if w.startswith("model-tier.unmapped")]
    assert len(unmapped) == 1, log.warnings
    assert "'ultra'" in unmapped[0]


# ---------------------------------------------------------------------------
# Preset normalization
# ---------------------------------------------------------------------------


def test_preset_normalization_clamps_ultra_bound_to_cheap_max(
    tmp_path: Path,
) -> None:
    """bracket {min: balanced, max: ultra} under Cheap normalizes to max."""
    preset_tiers = {
        "nano",
        "fast",
        "balanced",
        "powerful",
        "max",
    }
    assert normalize_bracket_to_preset("balanced", "ultra", preset_tiers) == (
        "balanced",
        "max",
    )

    root = _write_agent_root(
        tmp_path,
        "roles:\n"
        "  ultra-role:\n"
        "    model: ultra\n"
        "    routing:\n"
        "      size_class: S\n",
    )
    config = {
        "tier-preset": "Cheap",
        "model_range": {"S": {"min": "balanced", "max": "ultra"}},
    }
    resolved = _resolve("ultra-role", config, root=root)
    # Cheap maps max -> claude-sonnet-5-6 (Claude provider tiers); ultra does
    # not exist in Cheap at all, so clamping to max is the only valid tier.
    assert resolved == "claude-sonnet-5-6", (
        f"ultra bound must normalize to Cheap max, got {resolved!r}"
    )


# ---------------------------------------------------------------------------
# P5: resolver signatures stay unchanged
# ---------------------------------------------------------------------------


def test_resolver_signatures_unchanged() -> None:
    expected = [
        "role",
        "project_config",
        "agent_meta_root",
        "provider",
        "provider_config",
        "log",
    ]
    assert list(inspect.signature(resolve_model).parameters) == expected
    assert (
        list(inspect.signature(model_resolution._resolve_model_raw).parameters)
        == expected
    )
