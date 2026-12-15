"""Consistency checks for the configurable merge policy (issue #783, IC-6).

Seven finding ids, prefix ``merge-policy.``:

ERROR   invalid, incompatible, unreadable, unknown-key,
        capability-mismatch, render-drift
WARNING no-hook-support

The check never calls ``sys.exit`` and never raises on an unreadable project
config: a missing config yields ``[]``, a non-parseable one a single
``merge-policy.unreadable`` finding.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..io import yaml_safe_load
from ..merge_policy import (
    merge_policy_violations,
    render_merge_policy_block,
    render_merge_policy_notice,
    resolve_merge_policy,
)
from ..providers import (
    load_providers_config,
    provider_has_capability,
    provider_hooks_supported,
    resolve_providers,
)
from .report import Finding, Severity

_CONFIG_REL = ".meta-config/project.yaml"
_PROVIDERS_REL = "config/ai-providers.yaml"
_TEMPLATES = (
    "agents/1-generic/git.md",
    "agents/1-generic/orchestrator.md",
)

_CHECK_IDS = (
    "merge-policy.invalid",
    "merge-policy.incompatible",
    "merge-policy.unreadable",
    "merge-policy.unknown-key",
)

_GATE_BLOCK_RE = re.compile(
    r"\{\{#if\s+MERGE_GATE_ENABLED\s*\}\}(.*?)\{\{/if\}\}", re.DOTALL
)
_POLICY_RE = re.compile(r"merge-policy='([^']*)'")
_ENFORCEMENT_RE = re.compile(r"merge-enforcement='([^']*)'")

_SUGGESTIONS = {
    "merge-policy.invalid": (
        "Use merge-policy in {manual, agent-allowed} and "
        "merge-enforcement in {off, warn, deny}."
    ),
    "merge-policy.incompatible": (
        "agent-allowed may not be combined with warn/deny; keep "
        "merge-enforcement: off for agent-allowed."
    ),
    "merge-policy.unreadable": (
        "Fix the YAML syntax (or the git/provider-overrides mapping shape) "
        "in .meta-config/project.yaml."
    ),
    "merge-policy.unknown-key": (
        "Remove the unknown key or fix the typo — git has "
        "additionalProperties: false."
    ),
}


def check_merge_policy(
    agent_meta_root: Path,
    config_path: Path | None = None,
) -> list[Finding]:
    """Return failing consistency findings for the merge policy configuration."""
    path = config_path if config_path is not None else agent_meta_root / _CONFIG_REL
    if not path.exists():
        return []

    rel_config = _display_path(path, agent_meta_root)
    try:
        config = yaml_safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable config must not crash
        return [Finding(
            Severity.ERROR,
            "merge-policy.unreadable",
            rel_config,
            f"merge-policy.unreadable: project config '{path}' is not parseable "
            f"({exc}).",
            _SUGGESTIONS["merge-policy.unreadable"],
        )]
    if config is None:
        config = {}

    findings: list[Finding] = []
    for message in merge_policy_violations(config):
        check_id = _violation_id(message)
        findings.append(Finding(
            Severity.ERROR,
            check_id,
            rel_config,
            message,
            _SUGGESTIONS.get(check_id, ""),
        ))

    provider_config = load_providers_config(agent_meta_root)

    # ERROR: capability declared, but no verified hook wiring behind it.
    for provider in sorted(provider_config):
        pc = provider_config[provider] or {}
        if not provider_has_capability(pc, "merge-gate-hook"):
            continue
        if not provider_hooks_supported(pc):
            findings.append(Finding(
                Severity.ERROR,
                "merge-policy.capability-mismatch",
                _PROVIDERS_REL,
                f"Provider '{provider}' declares capability 'merge-gate-hook' "
                "but provider_hooks_supported() is False — enforcement would be "
                "claimed without any wired hook.",
                "Add a verified hook_protocol (claude-code-json / "
                "antigravity-hooks-json) or drop the capability.",
            ))

    try:
        active_providers = resolve_providers(config, provider_config)
    except ValueError:
        active_providers = []

    # WARNING: enforcement requested where no provider hook capability exists.
    for provider in active_providers:
        pc = provider_config.get(provider) or {}
        resolution = resolve_merge_policy(config, provider)
        if resolution.enforcement not in ("warn", "deny"):
            continue
        if not provider_has_capability(pc, "merge-gate-hook"):
            findings.append(Finding(
                Severity.WARNING,
                "merge-policy.no-hook-support",
                _PROVIDERS_REL,
                f"Provider '{provider}' has merge-enforcement="
                f"'{resolution.enforcement}' but does not declare capability "
                "'merge-gate-hook' — the policy stays a prompt-level convention.",
                "Declare merge-gate-hook only on providers with verified hook "
                "wiring, or accept the prompt-only enforcement (WARNING).",
            ))

    findings.extend(_check_render_drift(
        agent_meta_root, config, active_providers, rel_config,
    ))
    return findings


def _violation_id(message: str) -> str:
    prefix = message.split(":", 1)[0].strip()
    if prefix in _CHECK_IDS:
        return prefix
    return "merge-policy.invalid"


def _check_render_drift(
    agent_meta_root: Path,
    config: object,
    active_providers: list,
    rel_config: str,
) -> list[Finding]:
    provider = active_providers[0] if active_providers else ""
    resolution = resolve_merge_policy(config, provider)
    block = render_merge_policy_block(resolution)
    notice = render_merge_policy_notice(resolution)
    gate_enabled = bool(block or notice)

    findings: list[Finding] = []
    for rel_template in _TEMPLATES:
        template_path = agent_meta_root / rel_template
        try:
            source = template_path.read_text(encoding="utf-8")
        except OSError:
            continue

        if (
            "{{MERGE_POLICY_BLOCK}}" not in source
            or "{{MERGE_POLICY_NOTICE}}" not in source
        ):
            findings.append(_render_drift_finding(
                rel_template,
                "template is missing {{MERGE_POLICY_BLOCK}} or "
                "{{MERGE_POLICY_NOTICE}} — the resolved policy would never "
                "reach the prompt.",
                rel_config,
            ))
            continue

        rendered = _simulate_merge_render(
            source, resolution, block, notice, gate_enabled,
        )
        problems: list[str] = []
        for value in _POLICY_RE.findall(rendered):
            if value != resolution.policy:
                problems.append(
                    f"merge-policy '{value}' != resolved '{resolution.policy}'"
                )
        for value in _ENFORCEMENT_RE.findall(rendered):
            if value != resolution.enforcement:
                problems.append(
                    f"merge-enforcement '{value}' != resolved "
                    f"'{resolution.enforcement}'"
                )
        if block and block not in rendered:
            problems.append("rendered policy block does not match the resolver")
        if notice and notice not in rendered:
            problems.append("rendered fail-safe notice does not match the resolver")
        if not block and not notice and "SPEC-merge-policy-783" in rendered:
            problems.append(
                "rendered prompt claims a merge policy although the resolver "
                "resolved the clean default (manual/off)"
            )
        if problems:
            findings.append(_render_drift_finding(
                rel_template, "; ".join(problems), rel_config,
            ))
    return findings


def _render_drift_finding(
    rel_template: str, detail: str, rel_config: str,
) -> Finding:
    return Finding(
        Severity.ERROR,
        "merge-policy.render-drift",
        rel_template,
        f"merge-policy.render-drift: {detail} (config: {rel_config}).",
        "Render the merge policy exclusively via {{MERGE_POLICY_BLOCK}} / "
        "{{MERGE_POLICY_NOTICE}} inside {{#if MERGE_GATE_ENABLED}}.",
    )


def _simulate_merge_render(
    source: str,
    resolution: object,
    block: str,
    notice: str,
    gate_enabled: bool,
) -> str:
    rendered = source
    rendered = rendered.replace("{{MERGE_POLICY_BLOCK}}", block)
    rendered = rendered.replace("{{MERGE_POLICY_NOTICE}}", notice)
    rendered = rendered.replace("{{MERGE_GATE_CLAIM}}", "")
    rendered = rendered.replace("{{MERGE_POLICY_MODE}}", resolution.policy)
    rendered = rendered.replace("{{MERGE_ENFORCEMENT}}", resolution.enforcement)
    if gate_enabled:
        return _GATE_BLOCK_RE.sub(lambda match: match.group(1), rendered)
    return _GATE_BLOCK_RE.sub("", rendered)


def _display_path(path: Path, agent_meta_root: Path) -> str:
    try:
        return path.relative_to(agent_meta_root).as_posix()
    except ValueError:
        return path.name
