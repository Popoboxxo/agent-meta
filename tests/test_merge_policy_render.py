"""Render contract for the configurable merge policy (issue #783, IC-5/IC-10).

Covers the prompt-rendering matrix: the default render stays byte-clean and
empty, opt-in policies render their mode/source/enforcement, the capability
``merge-gate-hook`` gates the enforcement claim, and invalid configurations
render the fail-safe notice instead of leaking placeholder literals.

Run: python3 -m pytest tests/test_merge_policy_render.py -q
"""
from __future__ import annotations

from pathlib import Path

from scripts.lib.agent_sync import _build_provider_vars
from scripts.lib.config import build_variables
from scripts.lib.log import SyncLog
from scripts.lib.merge_policy import (
    render_merge_policy_block,
    resolve_merge_policy,
)
from scripts.lib.providers import (
    load_providers_config,
    provider_hooks_supported,
)
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GIT_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "git.md"
_ORCHESTRATOR_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"

# Exact literals from IC-5/IC-10 and scripts/lib/merge_policy.py (S1-T2).
_CLAIM_ENFORCED = (
    "enforced by the orchestrator guard for attributed agent calls"
)
_CLAIM_CONVENTION_ONLY = (
    "prompt-level convention only, no verified hook wiring"
)
_MERGE_VARIABLES = (
    "MERGE_POLICY_BLOCK",
    "MERGE_POLICY_NOTICE",
    "MERGE_POLICY_MODE",
    "MERGE_ENFORCEMENT",
    "MERGE_GATE_ENABLED",
    "MERGE_GATE_CLAIM",
)

_GIT_ANCHOR_BEFORE = "Verweis auf #783."
_GIT_ANCHOR_AFTER = "Commit/push/PR/merge follow Rule `delivery-contract`."
_ORCH_ANCHOR_BEFORE = "Verweis auf #783."
_ORCH_ANCHOR_AFTER = "Artifact pattern for output"


def _pc(*capabilities: str) -> dict:
    return {"capabilities": list(capabilities)}


def _config(**extra) -> dict:
    config = {
        "project": {"name": "merge-render-test", "prefix": "mr", "short": "mr"},
        "ai-providers": ["Claude"],
    }
    config.update(extra)
    return config


def _render_vars(
    config: dict,
    pc: dict | None = None,
    provider: str = "Claude",
) -> dict:
    """Build project variables and merge the provider-scoped variables."""
    variables, _warnings = build_variables(config, _REPO_ROOT, _REPO_ROOT)
    variables = dict(variables)
    variables.update(_build_provider_vars(
        pc if pc is not None else _pc(),
        provider,
        variables,
        _REPO_ROOT,
        config=config,
        active_set=frozenset(),
    ))
    return variables


def _render_template(template: Path, variables: dict) -> str:
    source = template.read_text(encoding="utf-8")
    text = substitute(source, variables, template.name, SyncLog())
    return strip_inactive_conditional_blocks(text, variables)


def _assert_no_merge_placeholder_leak(rendered: str) -> None:
    assert "{{MERGE_" not in rendered
    assert "{{#if MERGE_GATE_ENABLED}}" not in rendered
    for name in _MERGE_VARIABLES:
        assert "{{" + name + "}}" not in rendered


# --- IC-5 / AC-7: default render -------------------------------------------


def test_default_render_has_empty_policy_block():
    variables, _warnings = build_variables({}, _REPO_ROOT, _REPO_ROOT)

    assert variables["MERGE_POLICY_BLOCK"] == ""
    assert variables["MERGE_POLICY_NOTICE"] == ""
    assert variables["MERGE_GATE_ENABLED"] == "false"

    for template in (_GIT_TEMPLATE, _ORCHESTRATOR_TEMPLATE):
        rendered = _render_template(template, variables)
        _assert_no_merge_placeholder_leak(rendered)
        assert "SPEC-merge-policy-783" not in rendered


def test_policy_block_names_mode_source_and_enforcement():
    project_config = _config(
        git={"merge-policy": "agent-allowed", "merge-enforcement": "off"}
    )
    variables = _render_vars(project_config)

    block = variables["MERGE_POLICY_BLOCK"]
    assert "merge-policy='agent-allowed' (source: project)" in block
    assert "merge-enforcement='off' (source: project)" in block
    assert variables["MERGE_POLICY_MODE"] == "agent-allowed"
    assert variables["MERGE_ENFORCEMENT"] == "off"
    assert variables["MERGE_GATE_ENABLED"] == "true"

    rendered = _render_template(_GIT_TEMPLATE, variables)
    assert block in rendered

    # Precedence: provider override is named as the provenance source.
    override_config = _config(
        git={
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": {
                "Claude": {
                    "merge-policy": "manual",
                    "merge-enforcement": "deny",
                }
            },
        }
    )
    override_vars = _render_vars(override_config)
    override_block = override_vars["MERGE_POLICY_BLOCK"]
    assert "merge-policy='manual' (source: provider-override:Claude)" in override_block
    assert (
        "merge-enforcement='deny' (source: provider-override:Claude)"
        in override_block
    )

    resolution = resolve_merge_policy(override_config, "Claude")
    assert render_merge_policy_block(resolution) == override_block


# --- IC-10 / AC-6: capability-gated claim ---------------------------------


def test_capability_gated_claim():
    from scripts.lib.agent_sync import _merge_gate_claim_vars

    pc = _pc("merge-gate-hook")
    assert _merge_gate_claim_vars(pc)["MERGE_GATE_CLAIM"] == _CLAIM_ENFORCED

    config = _config(
        git={"merge-policy": "agent-allowed", "merge-enforcement": "off"}
    )
    variables = _render_vars(config, pc=pc)
    assert variables["MERGE_GATE_CLAIM"] == _CLAIM_ENFORCED

    rendered_git = _render_template(_GIT_TEMPLATE, variables)
    rendered_orch = _render_template(_ORCHESTRATOR_TEMPLATE, variables)
    assert _CLAIM_ENFORCED in rendered_git
    assert _CLAIM_ENFORCED in rendered_orch
    _assert_no_merge_placeholder_leak(rendered_git)
    _assert_no_merge_placeholder_leak(rendered_orch)


def test_capability_absent_claim_is_convention_only():
    from scripts.lib.agent_sync import _merge_gate_claim_vars

    pc = _pc()
    assert _merge_gate_claim_vars(pc)["MERGE_GATE_CLAIM"] == _CLAIM_CONVENTION_ONLY

    config = _config(
        git={"merge-policy": "agent-allowed", "merge-enforcement": "off"}
    )
    variables = _render_vars(config, pc=pc)
    assert variables["MERGE_GATE_CLAIM"] == _CLAIM_CONVENTION_ONLY

    rendered_git = _render_template(_GIT_TEMPLATE, variables)
    rendered_orch = _render_template(_ORCHESTRATOR_TEMPLATE, variables)
    assert _CLAIM_CONVENTION_ONLY in rendered_git
    assert _CLAIM_CONVENTION_ONLY in rendered_orch
    assert _CLAIM_ENFORCED not in rendered_git
    assert _CLAIM_ENFORCED not in rendered_orch
    _assert_no_merge_placeholder_leak(rendered_git)
    _assert_no_merge_placeholder_leak(rendered_orch)


# --- IC-4 / IC-5: manual+deny names the human exception --------------------


def test_manual_deny_block_names_human_exception():
    config = _config(
        git={"merge-policy": "manual", "merge-enforcement": "deny"}
    )
    variables = _render_vars(config)

    block = variables["MERGE_POLICY_BLOCK"]
    assert "merge-policy='manual' (source: project)" in block
    assert "merge-enforcement='deny' (source: project)" in block
    assert "human" in block
    assert "excluded from the merge gate" in block

    rendered_git = _render_template(_GIT_TEMPLATE, variables)
    rendered_orch = _render_template(_ORCHESTRATOR_TEMPLATE, variables)
    assert block in rendered_git
    assert block in rendered_orch


# --- Leak and anchor placement negative cases ------------------------------


def test_no_merge_variable_leaks_into_render():
    default_vars = _render_vars({})
    for template in (_GIT_TEMPLATE, _ORCHESTRATOR_TEMPLATE):
        rendered = _render_template(template, default_vars)
        _assert_no_merge_placeholder_leak(rendered)

    opt_in_config = _config(
        git={"merge-policy": "manual", "merge-enforcement": "warn"}
    )
    opt_in_vars = _render_vars(opt_in_config)
    for template in (_GIT_TEMPLATE, _ORCHESTRATOR_TEMPLATE):
        rendered = _render_template(template, opt_in_vars)
        _assert_no_merge_placeholder_leak(rendered)
        assert "SPEC-merge-policy-783" in rendered


def test_anchor_lines_are_adjacent_without_policy():
    variables, _warnings = build_variables({}, _REPO_ROOT, _REPO_ROOT)
    assert variables["MERGE_GATE_ENABLED"] == "false"

    rendered_git = _render_template(_GIT_TEMPLATE, variables)
    assert (
        _GIT_ANCHOR_BEFORE + "\n\n" + _GIT_ANCHOR_AFTER in rendered_git
    )
    assert _GIT_ANCHOR_BEFORE + "\n\n\n" + _GIT_ANCHOR_AFTER not in rendered_git
    _assert_no_merge_placeholder_leak(rendered_git)

    rendered_orch = _render_template(_ORCHESTRATOR_TEMPLATE, variables)
    assert (
        _ORCH_ANCHOR_BEFORE + "\n\n" + _ORCH_ANCHOR_AFTER in rendered_orch
    )
    assert _ORCH_ANCHOR_BEFORE + "\n\n\n" + _ORCH_ANCHOR_AFTER not in rendered_orch
    _assert_no_merge_placeholder_leak(rendered_orch)


# --- IC-10: exact capability spelling --------------------------------------


def test_capability_name_is_spelled_exactly():
    from scripts.lib.agent_sync import _merge_gate_claim_vars

    assert _merge_gate_claim_vars(_pc("merge-gate-hook"))["MERGE_GATE_CLAIM"] == (
        _CLAIM_ENFORCED
    )
    for typo in ("merge-gate_hook", "merge_gate_hook", "merge-gate-hook "):
        assert _merge_gate_claim_vars(_pc(typo))["MERGE_GATE_CLAIM"] == (
            _CLAIM_CONVENTION_ONLY
        )

    provider_config = load_providers_config(_REPO_ROOT)
    declared = []
    for name, pc in provider_config.items():
        capabilities = set(pc.get("capabilities") or [])
        assert "merge-gate_hook" not in capabilities
        assert "merge_gate_hook" not in capabilities
        assert "merge-gate-hook " not in capabilities
        if "merge-gate-hook" in capabilities:
            declared.append(name)
            assert provider_hooks_supported(pc) is True
    assert declared, "at least one provider must declare merge-gate-hook"


# --- IC-5 fail-safe: invalid config renders a notice -----------------------


def test_invalid_config_renders_failsafe_notice():
    invalid_cases = (
        (
            _config(git={"merge-policy": "aot"}),
            "merge-policy.invalid",
        ),
        (
            _config(git={"merge-policy": "agent-allowed", "merge-enforcement": "deny"}),
            "merge-policy.incompatible",
        ),
        (
            _config(git="broken"),
            "merge-policy.unreadable",
        ),
    )

    for config, expected_token in invalid_cases:
        variables = _render_vars(config)
        notice = variables["MERGE_POLICY_NOTICE"]
        assert notice != ""
        assert expected_token in notice
        assert "SPEC-merge-policy-783" in notice
        assert variables["MERGE_GATE_ENABLED"] == "true"
        assert variables["MERGE_POLICY_BLOCK"] != ""

        for template in (_GIT_TEMPLATE, _ORCHESTRATOR_TEMPLATE):
            rendered = _render_template(template, variables)
            assert "Merge policy fail-safe (SPEC-merge-policy-783):" in rendered
            assert expected_token in rendered
            _assert_no_merge_placeholder_leak(rendered)
