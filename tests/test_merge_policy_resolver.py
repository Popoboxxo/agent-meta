"""Resolver tests for issue #783 (IC-2): git.merge-policy / git.merge-enforcement."""

from __future__ import annotations

import pytest

from scripts.lib.merge_policy import (
    CHECK_PREFIX,
    INCOMPATIBLE,
    MERGE_ENFORCEMENTS,
    MERGE_POLICIES,
    MergePolicyResolution,
    merge_policy_violations,
    render_merge_policy_block,
    render_merge_policy_notice,
    resolve_merge_policy,
)


# ---------------------------------------------------------------------------
# Precedence matrix (at least eight cases)
# ---------------------------------------------------------------------------


def test_precedence_project_value_without_override():
    config = {"git": {"merge-policy": "agent-allowed", "merge-enforcement": "off"}}
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "agent-allowed"
    assert res.enforcement == "off"
    assert res.policy_source == "project"
    assert res.enforcement_source == "project"
    assert res.invalid == ()


def test_precedence_provider_override_wins():
    config = {
        "git": {
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": {
                "alpha": {"merge-policy": "manual", "merge-enforcement": "deny"}
            },
        }
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "manual"
    assert res.enforcement == "deny"
    assert res.policy_source == "provider-override:alpha"
    assert res.enforcement_source == "provider-override:alpha"
    assert res.invalid == ()


def test_precedence_other_provider_keeps_project_value():
    config = {
        "git": {
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": {
                "alpha": {"merge-policy": "manual", "merge-enforcement": "deny"}
            },
        }
    }
    res = resolve_merge_policy(config, "beta")
    assert res.policy == "agent-allowed"
    assert res.enforcement == "off"
    assert res.policy_source == "project"
    assert res.enforcement_source == "project"
    assert res.invalid == ()


def test_precedence_missing_git_block_is_default():
    res = resolve_merge_policy({}, "alpha")
    assert res.policy == "manual"
    assert res.enforcement == "off"
    assert res.policy_source == "default"
    assert res.enforcement_source == "default"
    assert res.invalid == ()


def test_precedence_git_null_is_default():
    res = resolve_merge_policy({"git": None}, "alpha")
    assert res.policy == "manual"
    assert res.enforcement == "off"
    assert res.policy_source == "default"
    assert res.enforcement_source == "default"
    assert res.invalid == ()


def test_precedence_provider_overrides_null_is_absent():
    config = {
        "git": {
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": None,
        }
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "agent-allowed"
    assert res.enforcement == "off"
    assert res.policy_source == "project"
    assert res.enforcement_source == "project"
    assert res.invalid == ()


def test_precedence_sources_resolved_independently():
    config = {
        "git": {
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": {"alpha": {"merge-policy": "manual"}},
        }
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "manual"
    assert res.policy_source == "provider-override:alpha"
    assert res.enforcement == "off"
    assert res.enforcement_source == "project"
    assert res.invalid == ()


def test_precedence_override_only_for_merge_enforcement():
    config = {
        "git": {
            "merge-policy": "manual",
            "merge-enforcement": "off",
            "provider-overrides": {"alpha": {"merge-enforcement": "warn"}},
        }
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "manual"
    assert res.policy_source == "project"
    assert res.enforcement == "warn"
    assert res.enforcement_source == "provider-override:alpha"
    assert res.invalid == ()


# ---------------------------------------------------------------------------
# Fallback classes: default / invalid / unreadable
# ---------------------------------------------------------------------------


def test_fallback_missing_keys_default_without_invalid():
    config = {"git": {"platform": "linux"}}
    res = resolve_merge_policy(config, "alpha")
    assert (res.policy, res.enforcement) == ("manual", "off")
    assert (res.policy_source, res.enforcement_source) == ("default", "default")
    assert res.invalid == ()


def test_fallback_invalid_policy_value():
    config = {"git": {"merge-policy": "aot"}}
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "manual"
    assert res.policy_source == "invalid"
    assert res.enforcement == "off"
    assert res.enforcement_source == "default"
    assert len(res.invalid) == 1
    assert res.invalid[0].startswith(f"{CHECK_PREFIX}invalid:")
    assert "git.merge-policy='aot'" in res.invalid[0]


def test_fallback_invalid_enforcement_value():
    config = {"git": {"merge-enforcement": "denny"}}
    res = resolve_merge_policy(config, "alpha")
    assert res.enforcement == "off"
    assert res.enforcement_source == "invalid"
    assert res.policy == "manual"
    assert res.policy_source == "default"
    assert len(res.invalid) == 1
    assert "git.merge-enforcement='denny'" in res.invalid[0]


def test_fallback_invalid_provider_override_value():
    config = {
        "git": {
            "merge-policy": "manual",
            "provider-overrides": {"alpha": {"merge-policy": "agent-allowed-typo"}},
        }
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "manual"
    assert res.policy_source == "invalid"
    assert len(res.invalid) == 1
    assert "git.provider-overrides.alpha.merge-policy" in res.invalid[0]


def test_fallback_unreadable_mapping():
    res = resolve_merge_policy({"git": "not-a-mapping"}, "alpha")
    assert (res.policy, res.enforcement) == ("manual", "off")
    assert (res.policy_source, res.enforcement_source) == ("invalid", "invalid")
    assert len(res.invalid) == 1
    assert res.invalid[0].startswith(f"{CHECK_PREFIX}unreadable:")


def test_fallback_unreadable_config_object():
    res = resolve_merge_policy("not-a-mapping", "alpha")  # type: ignore[arg-type]
    assert (res.policy, res.enforcement) == ("manual", "off")
    assert len(res.invalid) == 1
    assert res.invalid[0].startswith(f"{CHECK_PREFIX}unreadable:")


# ---------------------------------------------------------------------------
# INCOMPATIBLE combinations and normalization
# ---------------------------------------------------------------------------


def test_enum_constants_match_schema_contract():
    assert MERGE_POLICIES == ("manual", "agent-allowed")
    assert MERGE_ENFORCEMENTS == ("off", "warn", "deny")
    assert INCOMPATIBLE == frozenset(
        {("agent-allowed", "warn"), ("agent-allowed", "deny")}
    )
    assert CHECK_PREFIX == "merge-policy."


@pytest.mark.parametrize("enforcement", ["warn", "deny"])
def test_incompatible_combination_normalizes_to_agent_allowed_off(enforcement):
    config = {
        "git": {"merge-policy": "agent-allowed", "merge-enforcement": enforcement}
    }
    res = resolve_merge_policy(config, "alpha")
    assert res.policy == "agent-allowed"
    assert res.enforcement == "off"
    assert res.enforcement_source == "invalid"
    assert len(res.invalid) == 1
    assert res.invalid[0].startswith(f"{CHECK_PREFIX}incompatible:")
    assert enforcement in res.invalid[0]


@pytest.mark.parametrize(
    "policy,enforcement",
    [("manual", "off"), ("manual", "warn"), ("manual", "deny"), ("agent-allowed", "off")],
)
def test_compatible_combinations_are_not_normalized(policy, enforcement):
    config = {"git": {"merge-policy": policy, "merge-enforcement": enforcement}}
    res = resolve_merge_policy(config, "alpha")
    assert (res.policy, res.enforcement) == (policy, enforcement)
    assert res.invalid == ()


def test_incompatible_from_provider_override_is_normalized_per_provider():
    config = {
        "git": {
            "merge-policy": "manual",
            "merge-enforcement": "deny",
            "provider-overrides": {"alpha": {"merge-policy": "agent-allowed"}},
        }
    }
    alpha = resolve_merge_policy(config, "alpha")
    assert (alpha.policy, alpha.enforcement) == ("agent-allowed", "off")
    assert alpha.enforcement_source == "invalid"
    assert len(alpha.invalid) == 1
    assert alpha.invalid[0].startswith(f"{CHECK_PREFIX}incompatible:")
    beta = resolve_merge_policy(config, "beta")
    assert (beta.policy, beta.enforcement) == ("manual", "deny")
    assert beta.invalid == ()


def test_incompatible_from_override_enforcement_against_project_policy():
    config = {
        "git": {
            "merge-policy": "agent-allowed",
            "merge-enforcement": "off",
            "provider-overrides": {"alpha": {"merge-enforcement": "deny"}},
        }
    }
    alpha = resolve_merge_policy(config, "alpha")
    assert (alpha.policy, alpha.enforcement) == ("agent-allowed", "off")
    assert alpha.policy_source == "project"
    assert len(alpha.invalid) == 1
    assert alpha.invalid[0].startswith(f"{CHECK_PREFIX}incompatible:")
    beta = resolve_merge_policy(config, "beta")
    assert (beta.policy, beta.enforcement) == ("agent-allowed", "off")
    assert beta.invalid == ()


# ---------------------------------------------------------------------------
# Render contracts
# ---------------------------------------------------------------------------


def test_render_block_empty_exactly_for_manual_off_without_invalid():
    default = MergePolicyResolution(
        policy="manual",
        enforcement="off",
        policy_source="default",
        enforcement_source="default",
        invalid=(),
    )
    assert render_merge_policy_block(default) == ""

    manual_off_invalid = MergePolicyResolution(
        policy="manual",
        enforcement="off",
        policy_source="default",
        enforcement_source="default",
        invalid=("merge-policy.invalid: git.merge-policy='aot'",),
    )
    assert render_merge_policy_block(manual_off_invalid) != ""

    manual_warn = MergePolicyResolution(
        policy="manual",
        enforcement="warn",
        policy_source="project",
        enforcement_source="project",
    )
    assert render_merge_policy_block(manual_warn) != ""

    manual_deny = MergePolicyResolution(
        policy="manual",
        enforcement="deny",
        policy_source="provider-override:alpha",
        enforcement_source="provider-override:alpha",
    )
    block = render_merge_policy_block(manual_deny)
    assert block != ""
    assert "manual" in block
    assert "deny" in block
    assert "provider-override:alpha" in block
    assert "human" in block

    agent_allowed = MergePolicyResolution(
        policy="agent-allowed",
        enforcement="off",
        policy_source="project",
        enforcement_source="project",
    )
    block = render_merge_policy_block(agent_allowed)
    assert block != ""
    assert "agent-allowed" in block
    assert "project" in block

    normalized = MergePolicyResolution(
        policy="agent-allowed",
        enforcement="off",
        policy_source="project",
        enforcement_source="invalid",
        invalid=("merge-policy.incompatible: git.merge-policy='agent-allowed' + git.merge-enforcement='deny'",),
    )
    assert render_merge_policy_block(normalized) != ""


def test_render_notice_empty_only_for_error_free_resolution():
    clean = resolve_merge_policy(
        {"git": {"merge-policy": "manual", "merge-enforcement": "warn"}}, "alpha"
    )
    assert render_merge_policy_notice(clean) == ""

    default = resolve_merge_policy({}, "alpha")
    assert render_merge_policy_notice(default) == ""

    invalid = resolve_merge_policy({"git": {"merge-policy": "aot"}}, "alpha")
    notice = render_merge_policy_notice(invalid)
    assert notice != ""
    assert "merge-policy.invalid" in notice

    unreadable = resolve_merge_policy({"git": "broken"}, "alpha")
    unreadable_notice = render_merge_policy_notice(unreadable)
    assert unreadable_notice != ""
    assert "merge enforcement disabled" in unreadable_notice

    incompatible = resolve_merge_policy(
        {"git": {"merge-policy": "agent-allowed", "merge-enforcement": "deny"}}, "alpha"
    )
    incompatible_notice = render_merge_policy_notice(incompatible)
    assert incompatible_notice != ""
    assert "merge-policy.incompatible" in incompatible_notice


# ---------------------------------------------------------------------------
# merge_policy_violations bound to the schema contract
# ---------------------------------------------------------------------------


def test_violations_missing_or_null_git_block_is_valid():
    assert merge_policy_violations({}) == []
    assert merge_policy_violations({"git": None}) == []
    assert merge_policy_violations({"git": {"platform": "linux"}}) == []


def test_violations_invalid_enum_yields_exactly_one_prefixed_message():
    violations = merge_policy_violations({"git": {"merge-policy": "aot"}})
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.")
    assert violations[0].startswith("merge-policy.invalid:")
    assert "git.merge-policy='aot'" in violations[0]


def test_violations_invalid_enforcement_enum():
    violations = merge_policy_violations({"git": {"merge-enforcement": "denny"}})
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.invalid:")
    assert "git.merge-enforcement='denny'" in violations[0]


def test_violations_invalid_type():
    violations = merge_policy_violations({"git": {"merge-policy": 3}})
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.invalid:")
    assert "git.merge-policy=3" in violations[0]


@pytest.mark.parametrize(
    "policy,enforcement",
    [("agent-allowed", "warn"), ("agent-allowed", "deny")],
)
def test_violations_incompatible_combination(policy, enforcement):
    violations = merge_policy_violations(
        {"git": {"merge-policy": policy, "merge-enforcement": enforcement}}
    )
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.incompatible:")
    assert violations[0].startswith("merge-policy.")


def test_violations_incompatible_from_provider_override():
    config = {
        "git": {
            "merge-policy": "manual",
            "merge-enforcement": "deny",
            "provider-overrides": {"alpha": {"merge-policy": "agent-allowed"}},
        }
    }
    violations = merge_policy_violations(config)
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.incompatible:")
    assert "alpha" in violations[0]


def test_violations_provider_override_invalid_value():
    config = {
        "git": {"provider-overrides": {"alpha": {"merge-enforcement": "strict"}}}
    }
    violations = merge_policy_violations(config)
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.invalid:")
    assert "git.provider-overrides.alpha.merge-enforcement='strict'" in violations[0]


def test_violations_unknown_key_under_git():
    violations = merge_policy_violations({"git": {"merge-polcy": "manual"}})
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.unknown-key:")
    assert "git.merge-polcy" in violations[0]


def test_violations_unknown_key_under_provider_override():
    config = {"git": {"provider-overrides": {"alpha": {"merge_enforcement": "deny"}}}}
    violations = merge_policy_violations(config)
    assert len(violations) == 1
    assert violations[0].startswith("merge-policy.unknown-key:")
    assert "git.provider-overrides.alpha.merge_enforcement" in violations[0]


def test_violations_known_git_keys_are_not_flagged():
    config = {
        "git": {
            "platform": "github",
            "remote-url": "git@example.com:o/r.git",
            "main-branch": "main",
            "branch-prefixes": {"feat": "feat/"},
            "merge-policy": "manual",
            "merge-enforcement": "warn",
            "provider-overrides": {"alpha": {"merge-policy": "manual"}},
        }
    }
    assert merge_policy_violations(config) == []


def test_violations_all_messages_use_check_prefix():
    config = {
        "git": {
            "merge-policy": "aot",
            "merge-enforcement": "denny",
            "merge-polcy": "manual",
            "provider-overrides": {
                "alpha": {"merge-policy": "nope", "unknown": True}
            },
        }
    }
    violations = merge_policy_violations(config)
    assert len(violations) == 5
    assert all(v.startswith(CHECK_PREFIX) for v in violations)


def test_violations_unreadable_container_is_prefixed():
    violations = merge_policy_violations({"git": "not-a-mapping"})
    assert len(violations) == 1
    assert violations[0].startswith(CHECK_PREFIX)
    assert violations[0].startswith("merge-policy.unreadable:")
