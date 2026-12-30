"""Entry-file cap checks and the shared severity policy (IC-10).

Split out of :mod:`lib.consistency.context_budget`, which is held at a 600-line
ceiling by ``tests/test_context_budget_checks.py``; ``context_budget``
re-exports the names here, so ``context_budget.check_over_hard_cap`` and friends
stay the call-site API.

Every check has the shared signature::

    check_<name>(project_root, active_providers, capabilities, active_set, report=None)
        -> list[Finding]

``capabilities[provider]`` is the merged provider mapping (ai-providers.yaml
path keys plus provider-capabilities.yaml cap/channel keys, see
``context_report.merge_provider_mappings``). Provider differences are expressed
through those keys (``context_file``, ``context_hard_cap_bytes``,
``context_soft_cap_*``) -- never through provider names.

Severity is centralised: ``SPEC_SEVERITY`` holds the level the spec prescribes
per check, ``PHASE0_SEVERITY`` the Phase-0 level (everything WARNING) and
``EMITTED_SEVERITY`` the level actually emitted: Phase 0 plus the checks in
``PHASE1_PROMOTED`` at their spec level. ``_warn`` reads ``EMITTED_SEVERITY``;
promoting a check is a one-line change in ``PHASE1_PROMOTED``. Sync end stays
report-only (ERROR lands in the sync.log error list, exit code unchanged);
``--doctor`` exits 1 on an effective ERROR.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional, Sequence

from .context_soft_cap import (
    check_soft_cap_override,
    explicit_max_lines,
    load_project_config,
    oversize_acknowledged,
    parse_soft_cap_override,
)
from .report import Finding, Severity

# Level the spec prescribes (IC-10) vs. the level emitted in Phase 0.
SPEC_SEVERITY = {
    "context.over-hard-cap": Severity.ERROR,
    "context.over-soft-cap": Severity.WARNING,
    "context.near-hard-cap": Severity.WARNING,
    "context.dangling-pointer": Severity.ERROR,   # WARN in Phase 0, ERROR from Phase 1
    "context.rule-unreachable": Severity.ERROR,   # WARN in Phase 0, ERROR from Phase 1
    "context.unread-channel": Severity.WARNING,
    "context-profile.marker-in-rule": Severity.ERROR,
    "context.declared-surface-empty": Severity.ERROR,   # WARN in Phase 0, ERROR from Phase 1
    "context.legacy-artifact-present": Severity.WARNING,
    "context.agent-description-budget": Severity.WARNING,
    "context.dangling-doc-pointer": Severity.ERROR,
}
PHASE0_SEVERITY = {check: Severity.WARNING for check in SPEC_SEVERITY}
# Phase 1 (Task 1.24): checks promoted to their spec level once the matrix
# 9 providers x rules presets reports zero findings (AC-11); rule-unreachable
# (AC-12) followed in the 1.24 follow-up (Copilot declares its path-scoped
# .github/instructions channel, Task 1.29). declared-surface-empty keeps its
# WARN: gated by ``content_expected``, empty-by-design surfaces are not reported.
PHASE1_PROMOTED = frozenset({
    "context.dangling-pointer", "context.rule-unreachable",
    "context-profile.marker-in-rule", "context.dangling-doc-pointer",
})
EMITTED_SEVERITY = {
    check: (SPEC_SEVERITY[check] if check in PHASE1_PROMOTED else level)
    for check, level in PHASE0_SEVERITY.items()
}


def _warn(check: str, file: str, message: str, suggestion: str = "") -> Finding:
    return Finding(EMITTED_SEVERITY[check], check, file, message, suggestion)


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _int_cap(caps: Mapping, key: str) -> Optional[int]:
    value = caps.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _shared_context_providers(
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    provider: str,
    context_file: str,
) -> list[str]:
    """Other active providers that write the same ``context_file`` as *provider*."""
    if not context_file:
        return []
    return [
        other for other in active_providers
        if other != provider
        and context_file == (capabilities.get(other) or {}).get("context_file")
    ]



# ---------------------------------------------------------------------------
# context.over-hard-cap / context.over-soft-cap / context.near-hard-cap
# ---------------------------------------------------------------------------

def check_over_hard_cap(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
    report: Optional[Mapping] = None,
) -> list:
    """``context.over-hard-cap``: entry file >= ``context_hard_cap_bytes`` (WARN in Phase 0; spec: ERROR)."""
    from ..context_report import measure_artifacts

    root = Path(project_root)
    findings = []
    if report is None:  # sync-end passes one shared measurement
        report = measure_artifacts(root, active_providers, capabilities)
    for provider in active_providers:
        stat = (report.get(provider) or {}).get("entry-file")
        if not stat or stat.get("cap_kind") != "hard-bytes":
            continue
        if stat["bytes"] >= stat["cap"]:
            caps = capabilities.get(provider) or {}
            context_file = str(caps.get("context_file", ""))
            others = _shared_context_providers(active_providers, capabilities, provider, context_file)
            findings.append(_warn(
                "context.over-hard-cap", context_file,
                f"{provider}: entry file ({stat['bytes']} bytes) exceeds hard cap ({stat['cap']} bytes)"
                + (f" (shared with: {', '.join(others)})" if others else ""),
                "shrink the entry file (profile compact, move content into lazy skills)"))
    return findings


def check_over_soft_cap(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
    report: Optional[Mapping] = None,
    config: Optional[Mapping] = None,
) -> list:
    """``context.over-soft-cap``: entry file above the project/provider soft cap (WARN).

    Cap resolution (#1755), per unit:

    * ``context_file.soft_cap_override.<unit>`` replaces the cap project-wide;
      a reason-only override acknowledges the provider soft caps as-is.
    * ``context_file.max_lines`` (when explicitly set) is the authoritative
      line cap and wins over ``context_soft_cap_lines``; it is the same value
      the ``context.size_guard`` check uses.
    * ``context_file.oversize_acknowledged: true`` acknowledges the line cap.
    * otherwise the provider capability cap applies.

    A valid override is surfaced as an INFO finding; an invalid one is ignored
    and surfaced as a WARNING. Hard caps are never overridden.
    """
    from ..context_report import measure_artifacts

    root = Path(project_root)
    findings = []
    if config is None:
        config = load_project_config(root)
    override, _problems = parse_soft_cap_override(config)
    findings.extend(check_soft_cap_override(config))
    if override is not None and not any(
        unit in override for unit in ("bytes", "chars", "lines")
    ):
        return findings  # reason-only waiver: acknowledge provider soft caps
    explicit_line_cap = explicit_max_lines(config)
    acknowledge_line = oversize_acknowledged(config)
    if report is None:  # sync-end passes one shared measurement
        report = measure_artifacts(root, active_providers, capabilities)
    seen_soft: set[tuple] = set()
    for provider in active_providers:
        stat = (report.get(provider) or {}).get("entry-file")
        if not stat:
            continue
        caps = capabilities.get(provider) or {}
        context_file = str(caps.get("context_file", ""))
        others = _shared_context_providers(active_providers, capabilities, provider, context_file)
        for key, unit in (("context_soft_cap_bytes", "bytes"),
                          ("context_soft_cap_chars", "chars"),
                          ("context_soft_cap_lines", "lines")):
            source = "provider"
            if override is not None and unit in override:
                cap = override[unit]
                source = "context_file.soft_cap_override"
            elif unit == "lines":
                if acknowledge_line:
                    continue
                if explicit_line_cap is not None:
                    cap = explicit_line_cap
                    source = "context_file.max_lines"
                else:
                    cap = _int_cap(caps, key)
            else:
                cap = _int_cap(caps, key)
            if cap is None:
                continue
            if unit == "chars":
                # chars <= bytes: only read the file when bytes already exceed the cap
                if stat["bytes"] <= cap:
                    continue
                text = _read_text(root / context_file)
                value = len(text) if text is not None else stat["bytes"]
            else:
                value = stat[unit]
            if value > cap:
                # Providers sharing one entry file and the same effective cap
                # report it once (mirrors the size guard's file de-duplication).
                signature = (context_file, unit, value, cap, source)
                if signature in seen_soft:
                    continue
                seen_soft.add(signature)
                cap_note = f" ({source})" if source != "provider" else ""
                findings.append(_warn(
                    "context.over-soft-cap", context_file,
                    f"{provider}: entry file has {value} {unit}, soft cap is {cap} {unit}"
                    + cap_note
                    + (f" (shared with: {', '.join(others)})" if others else ""),
                    "shrink the entry file or move reference content into lazy skills; "
                    "to accept or override the soft cap set "
                    "context_file.soft_cap_override (with reason) in "
                    ".meta-config/project.yaml"))
    return findings


#: Fraction of a provider's hard cap at which the entry file counts as "near" it
#: (#1514: the always-on block hits Codex' 32 KiB ``project_doc_max_bytes``,
#: which truncates silently).
NEAR_HARD_CAP_RATIO = 0.90


def check_near_hard_cap(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
    report: Optional[Mapping] = None,
) -> list:
    """``context.near-hard-cap``: entry file >= ``NEAR_HARD_CAP_RATIO`` of the hard cap, below it (WARN).

    At or above the cap ``check_over_hard_cap`` reports ``context.over-hard-cap``
    instead, so the two never duplicate. Guard-first decision of #1514 (option 3):
    the number is visible on every sync/CI log before a rule author has to gate a
    rule; slimming and lazy-by-default remain open in the issue.
    """
    from ..context_report import measure_artifacts

    root = Path(project_root)
    findings = []
    if report is None:  # sync-end passes one shared measurement
        report = measure_artifacts(root, active_providers, capabilities)
    for provider in active_providers:
        stat = (report.get(provider) or {}).get("entry-file")
        if not stat or stat.get("cap_kind") != "hard-bytes":
            continue
        cap = stat.get("cap")
        if not isinstance(cap, int) or isinstance(cap, bool) or cap <= 0:
            continue
        used = stat.get("bytes")
        if not isinstance(used, int) or used >= cap or used < NEAR_HARD_CAP_RATIO * cap:
            continue
        caps = capabilities.get(provider) or {}
        context_file = str(caps.get("context_file", ""))
        others = _shared_context_providers(active_providers, capabilities, provider, context_file)
        findings.append(_warn(
            "context.near-hard-cap", context_file,
            f"{provider}: entry file is {used} bytes = {100.0 * used / cap:.1f}% of the hard cap "
            f"({cap} bytes), {cap - used} bytes headroom left"
            + (f" (shared with: {', '.join(others)})" if others else ""),
            "gate the always-on content or move it to lazy skills before the cap "
            "truncates it silently (#1514)"))
    return findings
