"""Merge-policy resolver for issue #783 (IC-2).

Pure stdlib functions without side effects. Resolves the effective merge
authority (``merge-policy``) and merge enforcement (``merge-enforcement``)
from the ``git`` block of the project config with the precedence
``provider override > project value > default``.

Provider names are data values only: the resolver compares ``provider``
against keys of ``provider-overrides`` and never hardcodes a provider name.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MERGE_POLICIES: tuple[str, ...] = ("manual", "agent-allowed")
MERGE_ENFORCEMENTS: tuple[str, ...] = ("off", "warn", "deny")
INCOMPATIBLE: frozenset[tuple[str, str]] = frozenset({
    ("agent-allowed", "warn"),
    ("agent-allowed", "deny"),
})
CHECK_PREFIX = "merge-policy."

_DEFAULT_POLICY = "manual"
_DEFAULT_ENFORCEMENT = "off"

_FIELD_POLICY = "merge-policy"
_FIELD_ENFORCEMENT = "merge-enforcement"

_GIT_KNOWN_KEYS = frozenset({
    "platform",
    "remote-url",
    "main-branch",
    "branch-prefixes",
    _FIELD_POLICY,
    _FIELD_ENFORCEMENT,
    "provider-overrides",
})
_OVERRIDE_KNOWN_KEYS = frozenset({_FIELD_POLICY, _FIELD_ENFORCEMENT})


@dataclass(frozen=True)
class MergePolicyResolution:
    """Effective merge policy plus provenance and soft errors."""

    policy: str
    enforcement: str
    policy_source: str
    enforcement_source: str
    invalid: tuple[str, ...] = ()


def _unreadable(message: str) -> str:
    return f"{CHECK_PREFIX}unreadable: {message}"


def _invalid(path: str, value: Any) -> str:
    return f"{CHECK_PREFIX}invalid: {path}={value!r}"


def _incompatible(scope: str, policy: str, enforcement: str) -> str:
    return (
        f"{CHECK_PREFIX}incompatible: {scope} "
        f"{_FIELD_POLICY}={policy!r} + {_FIELD_ENFORCEMENT}={enforcement!r}"
    )


def _unknown_key(path: str) -> str:
    return f"{CHECK_PREFIX}unknown-key: {path}"


def _git_sections(
    config: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    """Return ``(git_block, provider_overrides, structural_errors)``."""
    if not isinstance(config, Mapping):
        return {}, {}, [_unreadable("config is not a mapping")]
    raw_git = config.get("git")
    if raw_git is None:
        return {}, {}, []
    if not isinstance(raw_git, Mapping):
        return {}, {}, [_unreadable("git must be a mapping")]
    git_block = dict(raw_git)
    raw_overrides = git_block.get("provider-overrides")
    if raw_overrides is None:
        return git_block, {}, []
    if not isinstance(raw_overrides, Mapping):
        return git_block, {}, [
            _unreadable("git.provider-overrides must be a mapping")
        ]
    overrides = dict(raw_overrides)
    return git_block, overrides, []


def _provider_entry(
    overrides: Mapping[str, Any], provider: str
) -> tuple[dict[str, Any], str | None]:
    """Return ``(entry, error)`` for one provider override entry."""
    raw_entry = overrides.get(provider)
    if raw_entry is None:
        return {}, None
    if not isinstance(raw_entry, Mapping):
        return {}, _unreadable(
            f"git.provider-overrides.{provider} must be a mapping"
        )
    return dict(raw_entry), None


def _resolve_field(
    git_block: Mapping[str, Any],
    override_entry: Mapping[str, Any],
    provider: str,
    field: str,
    allowed: tuple[str, ...],
    default: str,
) -> tuple[str, str, str | None]:
    """Resolve one field independently; returns ``(value, source, error)``."""
    if field in override_entry:
        value = override_entry[field]
        if value not in allowed:
            path = f"git.provider-overrides.{provider}.{field}"
            return default, "invalid", _invalid(path, value)
        return value, f"provider-override:{provider}", None
    if field in git_block:
        value = git_block[field]
        if value not in allowed:
            return default, "invalid", _invalid(f"git.{field}", value)
        return value, "project", None
    return default, "default", None


def resolve_merge_policy(
    config: Mapping[str, Any], provider: str
) -> MergePolicyResolution:
    """Resolve effective merge policy for ``provider`` from ``config``."""
    git_block, overrides, structural = _git_sections(config)
    if structural:
        return MergePolicyResolution(
            policy=_DEFAULT_POLICY,
            enforcement=_DEFAULT_ENFORCEMENT,
            policy_source="invalid",
            enforcement_source="invalid",
            invalid=tuple(structural),
        )

    override_entry, entry_error = _provider_entry(overrides, provider)
    if entry_error:
        return MergePolicyResolution(
            policy=_DEFAULT_POLICY,
            enforcement=_DEFAULT_ENFORCEMENT,
            policy_source="invalid",
            enforcement_source="invalid",
            invalid=(entry_error,),
        )

    policy, policy_source, policy_error = _resolve_field(
        git_block,
        override_entry,
        provider,
        _FIELD_POLICY,
        MERGE_POLICIES,
        _DEFAULT_POLICY,
    )
    enforcement, enforcement_source, enforcement_error = _resolve_field(
        git_block,
        override_entry,
        provider,
        _FIELD_ENFORCEMENT,
        MERGE_ENFORCEMENTS,
        _DEFAULT_ENFORCEMENT,
    )

    errors: list[str] = []
    if policy_error:
        errors.append(policy_error)
    if enforcement_error:
        errors.append(enforcement_error)

    if not errors and (policy, enforcement) in INCOMPATIBLE:
        errors.append(_incompatible("effective", policy, enforcement))
        enforcement = _DEFAULT_ENFORCEMENT
        enforcement_source = "invalid"

    return MergePolicyResolution(
        policy=policy,
        enforcement=enforcement,
        policy_source=policy_source,
        enforcement_source=enforcement_source,
        invalid=tuple(errors),
    )


def _field_violation(path: str, value: Any, allowed: tuple[str, ...]) -> str | None:
    if value in allowed:
        return None
    return _invalid(path, value)


def merge_policy_violations(config: Mapping[str, Any]) -> list[str]:
    """Schema/combination violations of the git.* policy keys.

    Every violation is one message prefixed with ``merge-policy.``.
    """
    if not isinstance(config, Mapping):
        return [_unreadable("config is not a mapping")]
    git_block, overrides, structural = _git_sections(config)
    if structural:
        return list(structural)

    violations: list[str] = []
    for key in sorted(set(git_block) - _GIT_KNOWN_KEYS):
        violations.append(_unknown_key(f"git.{key}"))

    project_values: dict[str, Any] = {}
    project_valid = True
    for field, allowed in (
        (_FIELD_POLICY, MERGE_POLICIES),
        (_FIELD_ENFORCEMENT, MERGE_ENFORCEMENTS),
    ):
        if field not in git_block:
            continue
        value = git_block[field]
        message = _field_violation(f"git.{field}", value, allowed)
        if message:
            violations.append(message)
            project_valid = False
        else:
            project_values[field] = value

    project_policy = project_values.get(_FIELD_POLICY, _DEFAULT_POLICY)
    project_enforcement = project_values.get(
        _FIELD_ENFORCEMENT, _DEFAULT_ENFORCEMENT
    )
    if project_valid and (project_policy, project_enforcement) in INCOMPATIBLE:
        violations.append(
            _incompatible(
                "git.merge-policy + git.merge-enforcement",
                project_policy,
                project_enforcement,
            )
        )

    for provider in sorted(overrides):
        raw_entry = overrides[provider]
        if raw_entry is None:
            continue
        if not isinstance(raw_entry, Mapping):
            violations.append(
                _unreadable(f"git.provider-overrides.{provider} must be a mapping")
            )
            continue
        entry = dict(raw_entry)

        for key in sorted(set(entry) - _OVERRIDE_KNOWN_KEYS):
            violations.append(
                _unknown_key(f"git.provider-overrides.{provider}.{key}")
            )

        override_values: dict[str, Any] = {}
        entry_valid = True
        for field, allowed in (
            (_FIELD_POLICY, MERGE_POLICIES),
            (_FIELD_ENFORCEMENT, MERGE_ENFORCEMENTS),
        ):
            if field not in entry:
                continue
            value = entry[field]
            message = _field_violation(
                f"git.provider-overrides.{provider}.{field}", value, allowed
            )
            if message:
                violations.append(message)
                entry_valid = False
            else:
                override_values[field] = value

        if entry_valid and override_values:
            effective_policy = override_values.get(_FIELD_POLICY, project_policy)
            effective_enforcement = override_values.get(
                _FIELD_ENFORCEMENT, project_enforcement
            )
            if (effective_policy, effective_enforcement) in INCOMPATIBLE:
                violations.append(
                    _incompatible(
                        f"git.provider-overrides.{provider}",
                        effective_policy,
                        effective_enforcement,
                    )
                )

    return violations


def render_merge_policy_block(resolution: MergePolicyResolution) -> str:
    """Prose block for the rendered prompt.

    Returns ``""`` exactly for ``(manual, off)`` without ``invalid``.
    """
    if (
        resolution.policy == "manual"
        and resolution.enforcement == "off"
        and not resolution.invalid
    ):
        return ""

    lines = [
        "Merge policy (SPEC-merge-policy-783): "
        f"merge-policy='{resolution.policy}' (source: {resolution.policy_source}), "
        f"merge-enforcement='{resolution.enforcement}' "
        f"(source: {resolution.enforcement_source})."
    ]
    if resolution.policy == "manual" and resolution.enforcement == "deny":
        lines.append(
            "Merge authority: attributed agent merge calls (agent:git, agent:other) "
            "are denied; human merge calls are excluded from the merge gate."
        )
    elif resolution.policy == "manual" and resolution.enforcement == "warn":
        lines.append(
            "Merge authority: human merge calls are allowed; attributed agent merge "
            "calls (agent:git, agent:other) are reported but not blocked."
        )
    elif resolution.policy == "agent-allowed":
        lines.append(
            "Merge authority: the git role may merge an approved PR under DC-8; "
            "the merge gate is off."
        )
    else:
        lines.append(
            "Merge authority: manual (human merge calls only); enforcement is off."
        )
    if resolution.invalid:
        lines.append(
            "Fail-safe fallback: the configured merge policy is invalid or "
            "unreadable; merge enforcement is disabled."
        )
    return "\n".join(lines)


def render_merge_policy_notice(resolution: MergePolicyResolution) -> str:
    """Fail-safe notice for invalid/incompatible/unreadable; ``""`` if clean."""
    if not resolution.invalid:
        return ""

    lines = [
        "Merge policy fail-safe (SPEC-merge-policy-783): "
        + "; ".join(resolution.invalid)
    ]
    if any(
        entry.startswith(f"{CHECK_PREFIX}unreadable:")
        for entry in resolution.invalid
    ):
        lines.append(
            "Config unreadable — merge enforcement disabled; falling back to "
            "merge-policy='manual', merge-enforcement='off'."
        )
    else:
        lines.append(
            f"Falling back to merge-policy='{resolution.policy}', "
            f"merge-enforcement='{resolution.enforcement}'."
        )
    return "\n".join(lines)
