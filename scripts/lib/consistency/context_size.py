"""Provider context file size guard (issue #540, Phase C2).

Warns when a sync-generated provider context file (CLAUDE.md, AGENTS.md,
MAMMOUTH.md, ...) exceeds a soft line limit without explicit acknowledgment.
This is a WARNING-level signal, never an error: oversized context files are
a compression target (#540), not a hard failure.

Acknowledgment lives in .meta-config/project.yaml::

    context_file:
      max_lines: 200                  # soft limit (default: 200, #1755)
      oversize_acknowledged: true     # suppresses the warning for ALL files
      soft_cap_override:              # optional explicit override/waiver (#1755)
        reason: "..."
        lines: 250

Files without the agent-meta managed-block marker are not sync output and
are therefore never reported. The line limit is shared with the
``context.over-soft-cap`` line check (see :mod:`.context_soft_cap`).
"""

from __future__ import annotations

from pathlib import Path

from ..path_guard import resolve_contained
from .context_soft_cap import (
    DEFAULT_MAX_LINES,
    effective_max_lines,
    load_project_config,
)
from .report import Finding, Severity

_PROJECT_CONFIG = ".meta-config/project.yaml"
# Substring marker of a sync-generated managed region (context.py writes
# "<!-- agent-meta:managed-begin -->"; substring match tolerates whitespace
# variants and keeps this module independent of context.py internals).
_MANAGED_MARKER = "agent-meta:managed-begin"


def _load_project_config(root: Path) -> dict:
    """Load the full project config from root. Returns {} on absence."""
    return load_project_config(root)


def check_context_file_size(
    root: Path,
    config: dict | None = None,
    provider_config: dict | None = None,
) -> list[Finding]:
    """Warn when generated provider context files exceed the line limit.

    Args:
        root: Project root that holds both the generated context files and
            .meta-config/project.yaml (self-hosted agent-meta layout).
        config: Pre-loaded project config dict. Loaded from ``root`` when None
            (injection keeps the check unit-testable without fixtures).
        provider_config: Pre-loaded ai-providers mapping. Loaded via
            lib.providers when None.

    Returns:
        Findings with Severity.WARNING — at most one per distinct file.
    """
    findings: list[Finding] = []

    if config is None:
        config = _load_project_config(root)
    cfg = config.get("context_file")
    cfg = cfg if isinstance(cfg, dict) else {}

    # Authoritative line limit: soft_cap_override.lines > max_lines > default
    # (the same resolution the over-soft-cap line check uses, #1755).
    max_lines = effective_max_lines(config)
    acknowledged = cfg.get("oversize_acknowledged", False) is True

    if acknowledged:
        return findings

    if provider_config is None:
        from ..providers import load_providers_config, resolve_providers

        provider_config = load_providers_config(root)
        active = resolve_providers(config, provider_config)
    else:
        # Injected mapping (tests): treat every entry as active so the guard
        # stays decoupled from provider-deactivation semantics.
        active = [p for p in provider_config
                  if isinstance(provider_config[p], dict)]

    # Several providers may share one context file (Gemini + Opencode both
    # write AGENTS.md) — report each distinct file exactly once.
    seen_paths: set[Path] = set()
    for provider in active:
        pc = provider_config.get(provider)
        if not isinstance(pc, dict):
            continue
        # Core context file first, then the adapter file (IC-13): an adapter
        # path that is also a core path (Claude: CLAUDE.md) is reported once,
        # as the core. Missing/foreign files are never reported.
        findings.extend(_check_one_context_path(
            root, pc.get("context_file"), "context file", max_lines, seen_paths,
        ))
    for provider in active:
        pc = provider_config.get(provider)
        if not isinstance(pc, dict):
            continue
        findings.extend(_check_one_context_path(
            root, pc.get("context_adapter_file"), "context adapter file",
            max_lines, seen_paths,
        ))

    return findings


def _check_one_context_path(
    root: Path,
    rel: object,
    kind: str,
    max_lines: int,
    seen_paths: set,
) -> list[Finding]:
    """One WARNING when a generated context (or adapter) file is oversized.

    Shared by the core and the adapter iteration so both count against the same
    ``context_file.max_lines`` and the same ``seen_paths`` de-duplication.

    Strict containment (security decision 1): a configured path that is
    absolute, contains ``..`` or resolves outside the project root is reported
    as a WARNING and never read.
    """
    if not isinstance(rel, str) or not rel.strip():
        return []
    path, error = resolve_contained(root, rel)
    if path is None:
        return [Finding(
            severity=Severity.WARNING,
            check="context.size_guard",
            file=rel,
            message=(
                f"Configured {kind} path {rel!r} {error} — not read "
                "(repo-root containment)"
            ),
            suggestion=(
                "Declare the context file relative to the project root "
                f"in {_PROJECT_CONFIG}."
            ),
        )]
    if path in seen_paths or not path.is_file():
        return []
    seen_paths.add(path)

    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return []
    if _MANAGED_MARKER not in content:
        return []  # hand-written file, not sync output

    lines = content.splitlines()
    if len(lines) <= max_lines:
        return []

    return [Finding(
        severity=Severity.WARNING,
        check="context.size_guard",
        file=rel,
        message=(
            f"Generated {kind} has {len(lines)} lines "
            f"(limit: {max_lines}) without acknowledged oversize"
        ),
        suggestion=(
            f"Reduce the file size (context_file.mode: compact, issue #540), "
            f"raise context_file.max_lines, or set "
            f"context_file.oversize_acknowledged: true in {_PROJECT_CONFIG}."
        ),
    )]
