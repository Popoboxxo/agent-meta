"""Checks for routing fragments and missing skill wrappers (IC-3, IC-6).

``check_routing_fragments`` validates every shipped fragment in the framework
repository, including inactive skills and plugins (IC-3). The sync itself only
checks active sources; this check closes that gap for the framework repo.

``check_routing_targets`` runs at sync end and reports an active skill role
whose provider wrapper file is missing (WARNING ``routing.target-missing``).
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

from ..role_config import load_roles_config
from ..routing_fragments import collect_sources
from ..routing_manifest import framework_routing_model
from .report import Finding, Severity

CHECK_TARGET_MISSING = "routing.target-missing"

_SOURCE_FILES = {
    "project": ".meta-config/project.yaml",
    "extension": ".meta-config/project.yaml",
    "framework": "config/routing/manifest.yaml",
    "owner": "config/routing/manifest.yaml",
    "skill": "config/skills-registry.yaml",
    "plugin": "config/plugin-catalog.yaml",
}


def _source_file(source: str) -> str:
    if source.startswith("skill:"):
        return _SOURCE_FILES["skill"]
    if source.startswith("plugin:"):
        return _SOURCE_FILES["plugin"]
    return _SOURCE_FILES.get(source, "config/routing/manifest.yaml")


def _finding(message: str) -> Finding:
    """Turn a ``"<code>: <source>: <path>: <text>"`` message into a Finding."""
    parts = message.split(": ", 3)
    if len(parts) != 4:
        return Finding(Severity.ERROR, "routing.invalid-entry",
                       "config/routing/manifest.yaml", message)
    code, source, path, text = parts
    return Finding(Severity.ERROR, code, _source_file(source),
                   f"{source}: {path}: {text}")


def check_routing_fragments(agent_meta_root: Path) -> list[Finding]:
    """Report invalid shipped fragments and framework routing violations."""
    root = Path(agent_meta_root)
    findings: list[Finding] = []
    roles = load_roles_config(root)["roles"]
    found = collect_sources(
        root, root / ".tmp" / "no-project", {},
        framework_roles=roles, everything=True)
    findings += [_finding(message) for message in found.errors]
    seen = {finding.message for finding in findings}
    for violation in framework_routing_model(root).violations:
        finding = _finding(violation)
        if finding.message not in seen:
            seen.add(finding.message)
            findings.append(finding)
    return findings


def check_routing_targets(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
    *,
    model,
) -> list[Finding]:
    """Warn for every active skill role without a generated wrapper file."""
    if model is None:
        return []
    root = Path(project_root)
    findings: list[Finding] = []
    roles = tuple(sorted(set(getattr(model, "skill_targets", ()) or ())))
    for role in roles:
        for provider in active_providers:
            caps = capabilities.get(provider) or {}
            agents_dir = caps.get("agents_dir")
            if not isinstance(agents_dir, str):
                continue
            # Skill wrappers are always ``<role>.md`` (skills.py writes the
            # wrapper with a literal ``.md``, independent of agent_ext).
            relative = f"{agents_dir}/{role}.md"
            if (root / relative).is_file():
                continue
            findings.append(Finding(
                Severity.WARNING, CHECK_TARGET_MISSING, relative,
                f"active skill role '{role}' has no wrapper file '{relative}' "
                f"for provider '{provider}'",
                "Run the sync to create the wrapper; a skill that is enabled "
                "but not approved creates a wrapper without a routing line"))
    return findings
