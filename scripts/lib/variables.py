"""Pure variable-resolution helpers — no cyclic dependencies.

Scope: turning project config + a variables dict into rendered/derived
values. Three families of pure functions live here so that agents.py,
config.py, context.py and rules.py can import them at module level without
re-introducing the historic agents ↔ config ↔ context import cycle
(Issue #565):

  * Template substitution   — substitute(), strip_inactive_conditional_blocks()
    (substitute() delegates its replacement pass to the shared escape-safe
    core in substitution.py — issue #476)
  * Orchestrator-mode flags  — _resolve_orch_mode(), _orch_mode_flags()
  * Topology flags          — _topology_flags() (IC-4),
    _effective_topology_flags()/_provider_topology_flags() (G2/G3)

This module's module-level imports stay in the neutral low-level layer (io,
log, substitution) plus the stdlib. Higher-level modules are imported lazily
inside the function that needs them (``topology`` in the topology flags), never
at module level; agents/config/context/rules are never imported at all. That
invariant is what keeps the dependency graph acyclic.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from .io import SyncError
from .log import SyncLog
from .substitution import substitute_placeholders

if TYPE_CHECKING:  # topology stays a lazy runtime import (see __doc__)
    from .topology import TopologyResolution

_VALID_ORCH_MODES = {"strict", "advisory", "main-chat"}

#: Empty-string fallback for the per-provider worker-control tool list
#: (SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19, IC-3). The enclosing
#: ``{{#if WORKER_CONTROL_ENABLED}}`` gate is closed whenever the provider
#: declares no tools, so this value only reaches output for a tool-bearing
#: provider; standalone and other non-render paths use the empty fallback.
WORKER_CONTROL_TOOLS_FALLBACK: str = ""


def render_worker_control_tools(tools) -> str:
    """Render declared worker-control tool names as a backtick prose list.

    Pure and provider-name-free: the caller passes the tool names read from
    ``capabilities.<provider>.worker_control_tools`` (config / agent_sync),
    so every provider is rendered through the same capability seam. Empty or
    malformed input resolves to the empty-string fallback (IC-3 fail-safe):
    anything that is not a list/tuple (a bare string must not be iterated
    character-wise) yields the fallback.
    """
    if not isinstance(tools, (list, tuple)):
        return WORKER_CONTROL_TOOLS_FALLBACK
    return ", ".join(
        f"`{tool}`" for tool in tools
        if isinstance(tool, str) and tool
    ) or WORKER_CONTROL_TOOLS_FALLBACK

#: Empty-string fallback for the per-provider status-probe tool list
#: (SPEC-status-command Rev. 7, IC-8). The enclosing
#: ``{{#if STATUS_PROBE_ENABLED}}`` gate is closed whenever the provider
#: declares no tools, so this value only reaches output for a tool-bearing
#: provider; standalone and other non-render paths use the empty fallback.
STATUS_PROBE_TOOLS_FALLBACK: str = ""


def render_status_probe_tools(tools) -> str:
    """Render declared status-probe tool names as a backtick prose list.

    Pure and provider-name-free: the caller passes the tool names read from
    ``capabilities.<provider>.worker_status_probe_tools`` (config / command
    layer), so every provider is rendered through the same capability seam.
    Empty or malformed input resolves to the empty-string fallback (IC-8
    fail-safe): anything that is not a list/tuple (a bare string must not be
    iterated character-wise) yields the fallback.
    """
    if not isinstance(tools, (list, tuple)):
        return STATUS_PROBE_TOOLS_FALLBACK
    return ", ".join(
        f"`{tool}`" for tool in tools
        if isinstance(tool, str) and tool.strip()
    ) or STATUS_PROBE_TOOLS_FALLBACK


def resolve_command_probe_vars(capabilities: dict) -> dict[str, str]:
    """Resolve the per-provider command probe render variables (IC-8).

    Returns exactly ``STATUS_PROBE_ENABLED`` (``"true"`` only for a list with
    at least one non-empty string) and ``STATUS_PROBE_TOOLS`` (backtick list).
    Never raises: malformed capabilities fail safe to the closed gate.
    """
    tools = (
        capabilities.get("worker_status_probe_tools")
        if isinstance(capabilities, dict) else None
    )
    valid = (
        [tool for tool in tools if isinstance(tool, str) and tool.strip()]
        if isinstance(tools, list) else []
    )
    return {
        "STATUS_PROBE_ENABLED": "true" if valid else "false",
        "STATUS_PROBE_TOOLS": render_status_probe_tools(valid),
    }

#: The ONE source of the legacy default (D1b). ``config/project-config.schema.json``
#: declares ``orchestrator.mode`` default ``strict``; the legacy ``enabled``/
#: ``strict`` fallback must resolve to exactly the same mode, otherwise the
#: rendered template (``ORCH_MODE_STRICT``) and the runtime gate diverge.
#: ``consistency.orchestrator_strict._resolve_effective_strict`` delegates here.
_ORCH_STRICT_DEFAULT = True

# Subagent-permission policy (Feature A). Neutral, stdlib-only layer so
# config.py/rules.py/standalone.py can share one resolution without
# re-introducing the historic import cycle (Issue #565).
_VALID_SUBAGENT_PERMISSION_MODES: frozenset[str] = frozenset({"strict", "warn", "off"})

#: Boolean gates of the orchestrator model-routing render state (IC-6,
#: SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07). Opt-in exactly like the
#: topology axis: an absent flag must read INACTIVE so a project without the
#: new keys renders the historic branch. The two VALUE variables
#: (``ORCH_MODEL_FIXED``, ``ORCH_MODEL_POOL_BLOCK``) are deliberately not in
#: this set -- a non-empty model ID is not a boolean (RVW-OMR-08).
_MODEL_ROUTING_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_MODEL_ROUTING_DECIDES",
    "ORCH_MODEL_ROUTING_EFFECTIVE",
    "ORCH_MODEL_ROUTING_DEGRADED",
    "ORCH_MODEL_FIXED_SET",
    "ORCH_DYNAMIC_TIERS",
    "ORCH_DYNAMIC_FREE",
    "ORCH_DYNAMIC_PREFERRED",
    # D3/D8/D9 local routing render state (SPEC-local-model-routing, IC-5).
    "ORCH_DYNAMIC_LOCAL",
    "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE",
    "ORCH_LOCAL_DELEGATION_DEGRADED",
})

#: Boolean gates of the delegation/local-worker render state (IC-5, D9/D11).
#: Every gate here is opt-in / false-default: an absent flag reads INACTIVE.
_DELEGATION_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_DELEGATION_CAP_ACTIVE",
    "MAX_FILES_PER_DISPATCH_SET",
    "ORCH_LOCAL_DELEGATION_CONFIGURED",
    "ORCH_LOCAL_MINI_TASK_ACTIVE",
    "ORCH_SPAWN_LIMITS_CONFIGURED",
})

#: D10 runtime local-delegation instructions gate (default ON). Deliberately
#: NOT in ``_FALSE_DEFAULT_CONDITIONALS``/``_MODEL_ROUTING_CONDITIONAL_FLAGS``/
#: ``_DELEGATION_CONDITIONAL_FLAGS``: an absent flag must resolve ACTIVE
#: (default ON), like ``PROJECT_CONTEXT_INJECTED``. Statically whitelisted in
#: ``strip_inactive_conditional_blocks`` so an absent wire does not keep both
#: branches.
_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_LOCAL_RUNTIME_INSTRUCTIONS",
})

#: Prompt-budget limits for the rendered model pool (IC-6, AC-14):
#: context profile -> (max entries, max characters). Each ``best_for`` is
#: capped at 120 characters by load-time validation, not here.
MODEL_POOL_LIMITS: dict[str, tuple[int, int]] = {
    "compact": (20, 1600),
    "full": (40, 4000),
}

#: Conditionals whose *absence* means "inactive". The engine's generic default
#: is the opposite (an absent variable keeps its ``{{#if}}`` block, see
#: ``_conditional_active``), which is correct for opt-out feature flags. A
#: render *state* has to be asked for explicitly instead: ``GATE_NEUTRAL`` is
#: only active when the canonical core is rendered in ``per-provider``
#: topology (SPEC-CONTEXT-FILE-MODES-2026-09-13, AC-23) and must never leak
#: into the shared/``unified`` or provider-native rules render by omission.
# Context-profile flag (IC-03): opt-in, so an absent value must read as
# inactive — otherwise a bare {{#if CONTEXT_PROFILE_COMPACT}} would leak into
# the render path everywhere the provider injection is not applied.
_FALSE_DEFAULT_CONDITIONALS: frozenset[str] = frozenset({
    "GATE_NEUTRAL",
    "CONTEXT_PROFILE_COMPACT",
    "ROSTER_IN_HARNESS",
    # Orchestrator topology axis (IC-4): the position is opt-in. An absent
    # variable must read as INACTIVE so a consumer project without
    # ``orchestrator.topology`` renders the historic branch, never the new
    # one (AC-18 fail-closed).
    "ORCH_TOPOLOGY_EXPLICIT",
    "ORCH_TOPOLOGY_PRIMARY",
    "ORCH_TOPOLOGY_SUBAGENT",
    "ORCH_TOPOLOGY_HYBRID",
    # Effective-topology axis (G2, issue #1190, AC-15): opt-in exactly like
    # the declared position. Absent must read INACTIVE so a consumer project
    # that never configures the effective axis renders the historic branch.
    "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT",
    "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY",
    "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT",
    "ORCH_TOPOLOGY_EFFECTIVE_HYBRID",
    "ORCH_TOPOLOGY_INERT",
    # Orchestrator multiplicity axis (P3, AC-8): opt-in exactly like the
    # position flags. An absent value must read as inactive so a consumer
    # project without ``max-instances``/``singleton`` keeps the historic
    # branch. ``ORCH_MAX_INSTANCES`` carries a count ("1".."8"), never "true",
    # so it is registered for resolvability but is not a boolean gate (K-2).
    "ORCH_MAX_INSTANCES",
    "ORCH_SINGLETON_DECLARED",
    # #1335: opt-in render state. An unwired/absent value must read INACTIVE
    # so the {{else}} (sentinel) branch survives instead of variant C — keeps
    # the established fail-safe sentinel posture for renders that do not wire
    # _build_provider_vars (see the strip registration comment below).
    "GIT_PAYLOAD_ATTRIBUTION",
    # Ask-user surface (issue #1113): opt-in render states. An absent value
    # must read INACTIVE so an unwired render keeps the policy-only baseline
    # (no native-tool guide) and no relay guide leaks into a shared artifact.
    "ASK_USER_TOOL_ENABLED",
    "ASK_USER_RELAY_ENABLED",
    # Merge-policy render gate (issue #783, IC-5/AC-7): opt-in exactly like
    # the other render states. An absent value must read INACTIVE so the
    # {{#if MERGE_GATE_ENABLED}} block falls back to "" and a default project
    # renders byte-identically.
    "MERGE_GATE_ENABLED",
    # Status-command probe render gate (SPEC-status-command Rev. 7, IC-8):
    # opt-in capability gate, false-default so an absent flag renders the
    # artefact-only branch instead of leaking both branches.
    "STATUS_PROBE_ENABLED",
    # Intent-routing stage 6a: both gates are capability/provider-derived and
    # false-default, so an unwired render drops the selection sentence/script
    # branch instead of keeping it.
    "SELECTIONS_ENABLED",
    "SUBAGENT_SHELL_ENABLED",
}) | _MODEL_ROUTING_CONDITIONAL_FLAGS | _DELEGATION_CONDITIONAL_FLAGS

#: The four boolean topology flags as a static set. The strip helper builds
#: its whitelist from the *present* variables; the static registration keeps an
#: absent flag resolvable (and, via ``_FALSE_DEFAULT_CONDITIONALS``, inactive)
#: instead of leaving both branches in the output through the orphaned-marker
#: cleanup.
_TOPOLOGY_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_TOPOLOGY_EXPLICIT",
    "ORCH_TOPOLOGY_PRIMARY",
    "ORCH_TOPOLOGY_SUBAGENT",
    "ORCH_TOPOLOGY_HYBRID",
})

#: The five boolean flags of the *effective* topology axis (G2, issue #1190).
#: Opt-in: an absent value must read inactive (AC-15 fail-closed), so the names
#: are statically whitelisted here in addition to ``_FALSE_DEFAULT_CONDITIONALS``
#: — without a whitelist entry the orphaned-marker cleanup would keep both
#: branches of an absent flag. The two string flags (``ORCH_TOPOLOGY_EFFECTIVE``,
#: ``ORCH_TOPOLOGY_EFFECTIVE_SOURCE``) are audit-only and stay out of every
#: boolean registration.
_TOPOLOGY_EFFECTIVE_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT",
    "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY",
    "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT",
    "ORCH_TOPOLOGY_EFFECTIVE_HYBRID",
    "ORCH_TOPOLOGY_INERT",
})

#: P3 instance flags registered in the strip whitelist. Unlike the topology
#: family they have no shared prefix the helper could discover, so the names
#: must be present statically (absent => inactive, AC-8 fail-closed).
_INSTANCE_CONDITIONAL_FLAGS: frozenset[str] = frozenset({
    "ORCH_MAX_INSTANCES",
    "ORCH_SINGLETON_DECLARED",
})

# Only these are safe as {{#if}} conditionals: strip_inactive_conditional_blocks
# treats every value except the literal "false" as active, so a mode STRING
# (SUBAGENT_PERMISSIONS_MODE) must never be used as a conditional.
_BOOLEAN_SUBAGENT_PERMISSION_FLAGS: frozenset[str] = frozenset({
    "SUBAGENT_PERMISSIONS_STRICT",
    "SUBAGENT_PERMISSIONS_WARN",
    "SUBAGENT_PERMISSIONS_OFF",
    "SUBAGENT_PERMISSIONS_ENABLED",
})

# {{VAR}} placeholder pattern for substitute() — uppercase names only, no
# inner whitespace. Group 1 captures the name (contract of the shared
# substitution core, issue #476).
_VAR_PATTERN = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

#: D3(a) grace window — pure data, version-driven, provider-agnostic.
#:
#: A placeholder that is *referenced* in a template but *not defined* (no
#: variable builder, no project `variables:` entry) must fail the sync instead
#: of shipping a literal token (agents) or dropping the line (context files,
#: `context.omit_unresolved_placeholder_lines`). Making that an immediate hard
#: error would break every existing project that carries such a token today, so
#: it is announced for one minor release: until this version the render only
#: warns *and names the future error verbatim*; from this version on it raises
#: `SyncError` (issue #983 / D3(a)). The release that makes it hard only moves
#: this tuple — there is no provider- or role-specific branch anywhere.
_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL: tuple[int, int, int] = (2, 1, 0)


def framework_root() -> Path:
    """The agent-meta checkout root that contains this module (stdlib only).

    ``scripts/lib/variables.py`` → ``parents[2]`` is the checkout root, which is
    the repository root when self-hosting and the ``.agent-meta/`` submodule
    checkout when embedded. Used to read ``VERSION`` for grace windows.
    """
    return Path(__file__).resolve().parents[2]


def _version_tuple(raw: str) -> tuple[int, int, int]:
    """Lenient ``MAJOR.MINOR.PATCH`` parse; unparsable parts count as ``0``."""
    parts: list[int] = []
    for chunk in str(raw).strip().lstrip("vV").split(".")[:3]:
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def grace_window_active(agent_meta_root: Path | None,
                        until: tuple[int, int, int]) -> bool:
    """True while *until* lies in the future (the announced grace still runs).

    The decision is data: ``<agent_meta_root>/VERSION`` against *until*. A
    missing or unreadable ``VERSION`` counts as INSIDE the window — silently
    hardening an installation whose version cannot be read is exactly the
    unannounced behaviour change a grace window rules out. ``agent_meta_root is
    None`` is ``False`` (no installation, no version, nothing to announce).
    """
    if agent_meta_root is None:
        return False
    try:
        raw = (Path(agent_meta_root) / "VERSION").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return True
    return _version_tuple(raw) < tuple(until)


def unresolved_placeholder_grace_active(
    agent_meta_root: Path | None = None,
) -> bool:
    """True while an undefined placeholder warns instead of aborting (D3(a))."""
    root = framework_root() if agent_meta_root is None else Path(agent_meta_root)
    return grace_window_active(root, _UNRESOLVED_PLACEHOLDER_GRACE_UNTIL)


def unknown_placeholder_error_text(key: str, source_label: str) -> str:
    """The ONE error text for an undefined placeholder (announced in the WARN)."""
    return (f"Unknown placeholder {{{{{key}}}}} in {source_label} — "
            f"not found in config variables.")


def unresolved_placeholder_notice(key: str, source_label: str) -> str:
    """The D3(a) grace WARN: states the behaviour AND the future error verbatim."""
    until = ".".join(str(part) for part in _UNRESOLVED_PLACEHOLDER_GRACE_UNTIL)
    error_text = unknown_placeholder_error_text(key, source_label)
    return (
        f"Variable {key} not in config — placeholder remains in: {source_label}. "
        f"D3(a) grace: until {until} this only warns; from {until} it aborts the "
        f"sync with SyncError: \"{error_text}\" "
        f"Add '{key}' under variables: in .meta-config/project.yaml, or fix the "
        f"spelling."
    )


def _placeholder_keep(matched: str, key: str, source_label: str,
                      strict: bool, log: SyncLog | None,
                      grace_active: bool | None = None) -> str:
    """PAL_* pass-through, then hard error / grace WARN / literal keep.

    Shared by both substitution engines (``substitute()`` here and
    ``context_templates.builder.TemplateBuilder.resolve_variables``) so the
    grace decision and the error text cannot drift apart.

    ``substitute()`` only reaches this helper for tokens that survive the
    conditional strip (it probes the stripped text without rewriting its
    output), so a token inside an inactive ``{{#if}}``/``{{#unless}}`` block is
    never evaluated: it cannot warn and cannot abort once the grace window
    closes. The builder engine resolves conditionals before variables for the
    same reason.

    ``grace_active`` lets a caller that evaluates many tokens pass the
    once-per-run grace decision instead of re-reading ``VERSION`` for every
    unresolved placeholder; ``None`` keeps the on-demand read.
    """
    if key.startswith("PAL_"):
        return matched
    if strict or not (
        unresolved_placeholder_grace_active() if grace_active is None else grace_active
    ):
        raise SyncError(unknown_placeholder_error_text(key, source_label))
    if log is not None:
        log.warn(unresolved_placeholder_notice(key, source_label))
    return matched


_LINE_LEADING_WS_RE = re.compile(r"^[ \t]*\Z")


def _placeholder_line_indent(match: "re.Match[str]") -> str:
    """Return the indentation of the line the placeholder sits on.

    Returns ``""`` unless the placeholder starts its own line, i.e. unless
    everything between the start of its line and the match is whitespace. An
    inline placeholder inside a sentence (``prefix {{VAR}}``) has no line
    indentation of its own and is never re-indented.
    """
    line_start = match.string.rfind("\n", 0, match.start()) + 1
    prefix = match.string[line_start:match.start()]
    return prefix if _LINE_LEADING_WS_RE.match(prefix) else ""


def _reindent_to_placeholder(match: "re.Match[str]", value: str) -> str:
    """Re-indent the continuation lines of a multi-line value.

    A block value (``{{SOME_BLOCK}}``) whose placeholder is indented at the
    use site — a YAML literal block, a nested list item — must keep that
    indentation on *every* content line, otherwise the first line is indented
    and the rest lands on column 0. Single-line values and column-0
    placeholders are returned unchanged, so this is a no-op for the normal
    (column-0) case.

    Blank lines are exempt: indenting them would emit whitespace-only lines
    that trip ``git diff --check`` and trailing-whitespace hooks in consumer
    projects. A value's own whitespace is never altered — only non-blank
    continuation lines receive the use-site indentation.

    Only continuation lines are touched. The first line is emitted verbatim
    because ``re.sub`` replaces the placeholder text only — the indentation
    that precedes it in the template is still in place for that line.
    """
    if "\n" not in value:
        return value
    indent = _placeholder_line_indent(match)
    if not indent:
        return value
    first, *rest = value.split("\n")
    return "\n".join(
        [first] + [indent + line if line.strip() else line for line in rest]
    )


def _resolve_orch_mode(
    orch_config: dict,
    provider_override: dict | None = None,
    *,
    validate: bool = True,
) -> str:
    """Compute the effective orchestrator mode ('strict'|'advisory'|'main-chat').

    Precedence: provider_override['mode'] > orch_config['mode'] > legacy
    enabled/strict booleans (matching the schema default enabled=true/strict=true
    → 'strict'). provider_override is typically
    orchestrator.provider-overrides.<Provider> from project.yaml; pass None (or a
    dict without 'mode') to fall back to the global orchestrator.mode.

    This is the ONE mode resolver (D1b): ``consistency.orchestrator_strict``
    delegates here instead of keeping a second legacy fallback. ``validate=False``
    keeps the checker's historic fail-soft behaviour for an invalid value (it
    returns the normalized string; callers comparing to ``"strict"`` get
    ``False``) instead of aborting the process.
    """
    _mode = None
    if provider_override and provider_override.get("mode") is not None:
        _mode = provider_override.get("mode")
    else:
        _mode = orch_config.get("mode")

    if _mode is not None:
        _normalized_mode = str(_mode).strip().lower()
        if _normalized_mode not in _VALID_ORCH_MODES:
            if not validate:
                return _normalized_mode
            raise SyncError(
                f"Invalid orchestrator.mode value: {_mode!r}. "
                f"Valid values are: {sorted(_VALID_ORCH_MODES)}. "
                "Hint: use 'main-chat' instead of 'disabled'."
            )
        return _normalized_mode

    _orch_enabled = orch_config.get("enabled", True)
    _orch_strict = orch_config.get("strict", _ORCH_STRICT_DEFAULT)
    if not _orch_enabled:
        return "main-chat"
    elif _orch_strict:
        return "strict"
    else:
        return "advisory"


def _orch_mode_flags(orch_mode: str) -> dict:
    """Return the mutually-exclusive, flat ORCH_MODE_* flags for a resolved mode.

    Exactly one of ORCH_MODE_STRICT/ORCH_MODE_ADVISORY/ORCH_MODE_MAIN_CHAT is
    "true". Used both for the global variables dict and for per-provider
    overrides (see scripts/sync.py per-provider loop).
    """
    _is_main_chat = orch_mode == "main-chat"
    return {
        # ORCH_MODE_DISABLED is a deprecated alias kept for backward compat — it
        # mirrors ORCH_MODE_MAIN_CHAT so legacy templates keep rendering. New
        # templates use ORCH_MODE_MAIN_CHAT.
        "ORCH_MODE_MAIN_CHAT": "true" if _is_main_chat else "false",
        "ORCH_MODE_DISABLED": "true" if _is_main_chat else "false",
        "ORCH_MODE_STRICT": "true" if orch_mode == "strict" else "false",
        "ORCH_MODE_ADVISORY": "true" if orch_mode == "advisory" else "false",
    }


def _topology_flags(topology: str, *, explicit: bool, source: str) -> dict:
    """Return the flat ORCH_TOPOLOGY_* flags for a resolved position (IC-4).

    Pure and provider-agnostic: the caller passes the already-resolved
    topology, whether the declaration is project-scoped (``explicit``) and the
    resolution source. Exactly one of ``ORCH_TOPOLOGY_PRIMARY`` /
    ``_SUBAGENT`` / ``_HYBRID`` is ``"true"`` when a topology is set; all three
    are ``"false"`` when the key is unset (``ORCH_TOPOLOGY == ""``).

    ``explicit`` is the *project-scope* question: a provider override makes the
    flags explicit for that provider's render, never for the provider-less
    global block (spec IC-4, "Provider-Override zählt nicht").

    An unknown value fails closed to ``""``/all-false; the hard enum check
    lives in ``config._validate_orchestrator_topology``.
    """
    from .topology import VALID_TOPOLOGIES

    normalized = topology if topology in VALID_TOPOLOGIES else ""
    return {
        "ORCH_TOPOLOGY": normalized,
        "ORCH_TOPOLOGY_EXPLICIT": "true" if explicit else "false",
        "ORCH_TOPOLOGY_PRIMARY": "true" if normalized == "primary" else "false",
        "ORCH_TOPOLOGY_SUBAGENT": "true" if normalized == "subagent" else "false",
        "ORCH_TOPOLOGY_HYBRID": "true" if normalized == "hybrid" else "false",
        "ORCH_TOPOLOGY_SOURCE": source,
    }


def _effective_topology_flags(
    resolution: TopologyResolution, *, mode: str
) -> dict[str, str]:
    """Return the flat ``ORCH_TOPOLOGY_EFFECTIVE_*`` flags (G2).

    Reports the *resolved* position instead of the declaration: ``effective``
    is what the provider can actually do, so it differs from ``ORCH_TOPOLOGY``
    whenever the value was derived or degraded.

    ``ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT`` is the Rev. 2 K-1 formula
    ``source != "derived"`` — never ``effective != declared``, which would be
    true for every unset key and open the ``{{#if}}`` branch in default
    consumers.

    The two string flags (``_EFFECTIVE``, ``_EFFECTIVE_SOURCE``) and
    ``_EFFECTIVE_EXPLICIT`` are audit values; only the three position flags
    and ``ORCH_TOPOLOGY_INERT`` are ``{{#if}}`` conditionals. ``effective`` is
    never ``"none"`` — the inert case is expressed exclusively through
    ``ORCH_TOPOLOGY_INERT`` (``mode == "main-chat"``), keeping the resolver
    invariant untouched.
    """
    from .topology import VALID_TOPOLOGIES

    effective = resolution.effective
    if effective not in VALID_TOPOLOGIES:  # never "none", resolver invariant
        raise SyncError(
            f"topology resolver produced invalid effective topology {effective!r}"
        )
    return {
        "ORCH_TOPOLOGY_EFFECTIVE": effective,
        "ORCH_TOPOLOGY_EFFECTIVE_SOURCE": resolution.source,
        "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT": (
            "true" if resolution.source != "derived" else "false"
        ),
        "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY": (
            "true" if effective == "primary" else "false"
        ),
        "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT": (
            "true" if effective == "subagent" else "false"
        ),
        "ORCH_TOPOLOGY_EFFECTIVE_HYBRID": (
            "true" if effective == "hybrid" else "false"
        ),
        "ORCH_TOPOLOGY_INERT": "true" if mode == "main-chat" else "false",
    }


def _provider_topology_flags(
    config: dict,
    provider: str,
    *,
    agent_meta_root: Path,
    mode: str,
    active_set,
) -> dict[str, str]:
    """Return the provider-scoped ``ORCH_TOPOLOGY_EFFECTIVE_*`` flags (G2/G3).

    The single render seam for the effective axis: the already-resolved
    position + the per-sync ActiveSet are passed to the render seams; no
    fourth resolver. ``resolve_topology`` is the ONE resolver and is called
    exactly once here; ``active_set`` is a required keyword (never resolved
    here, never defaulted — the caller owns the per-sync ActiveSet) and
    ``mode`` arrives already resolved by ``_resolve_orch_mode``.

    Provider differences come from the capability data and the provider
    registry only — this helper never branches on a provider name.
    """
    from .providers import load_provider_capabilities, load_providers_config
    from .topology import resolve_topology

    resolution = resolve_topology(
        config,
        provider,
        provider_config=load_providers_config(agent_meta_root),
        capabilities=load_provider_capabilities(agent_meta_root).get(provider, {}),
        mode=mode,
        active_set=active_set,
    )
    return _effective_topology_flags(resolution, mode=mode)


def _instance_flags(max_instances, *, singleton_declared: bool) -> dict:
    """Return the flat ``ORCH_MAX_INSTANCES``/``ORCH_SINGLETON_DECLARED`` flags.

    Pure and provider-agnostic (P3, AC-8). ``max_instances`` is the *declared
    project* value; ``None`` (unset) is the single-instance default ``"1"``.
    Anything outside the schema range ``1..8`` — including bools, strings and
    floats — fails closed to ``"1"``; the hard range error lives in
    ``config._validate_orchestrator_topology`` and ``topology.resolve_orchestrator_instances``.

    ``singleton_declared`` is the *presence* question, never truthiness:
    ``"singleton" in orchestrator`` is what the caller passes, so
    ``singleton: false`` still renders ``"true"`` here (the schema rejects that
    value; this helper only reports the declaration).
    """
    if (
        isinstance(max_instances, bool)
        or not isinstance(max_instances, int)
        or not 1 <= max_instances <= 8
    ):
        normalized = "1"
    else:
        normalized = str(max_instances)
    return {
        "ORCH_MAX_INSTANCES": normalized,
        "ORCH_SINGLETON_DECLARED": "true" if singleton_declared else "false",
    }


def _active_pool_sources(
    provider: str, provider_config: dict, project_config: dict
) -> dict[str, list[str]]:
    """Active (not ignored, non-empty) pool entries per source (IC-6).

    ``tiers`` entries carry the resolved model ID (``"<tier> → <id>"``,
    RVW-OMR-13); collector entries are ``"<model>"`` or
    ``"<model> (<best_for>)"``. The ``tiers``/``free``/``preferred``/``local``
    order is also the truncation priority: the budget drops from the tail, so
    tiers survive longest and local entries are dropped first.
    """
    from .roles import (
        _TIER_SEQUENCE,
        _resolve_tier_to_model,
        apply_model_format,
        resolve_model_collectors,
    )

    provider_config = provider_config or {}
    project_config = project_config or {}
    collectors = resolve_model_collectors(provider, provider_config, project_config)
    ignore = collectors.get("ignore") or {}

    tiers: list[str] = []
    if not ignore.get("tiers"):
        for tier in _TIER_SEQUENCE:
            model = _resolve_tier_to_model(
                tier, provider, provider_config, project_config
            )
            if model:
                tiers.append(
                    f"{tier} → {apply_model_format(model, provider_config, provider)}"
                )

    def _collector(source: str) -> list[str]:
        if ignore.get(source):
            return []
        rendered: list[str] = []
        for entry in collectors.get(source) or []:
            model = entry.get("model") or ""
            if not model:
                continue
            best_for = entry.get("best_for") or ""
            rendered.append(f"{model} ({best_for})" if best_for else model)
        return rendered

    return {
        "tiers": tiers,
        "free": _collector("free"),
        "preferred": _collector("preferred"),
        "local": _collector("local"),
    }


def _model_pool_limits(project_config: dict, provider: str) -> tuple[int, int]:
    """``(max entries, max chars)`` for the provider's effective profile.

    The compact/full profile is the existing per-provider context-profile axis;
    an invalid value is a load-time error (``context-profile.invalid``), so the
    renderer falls back to the larger budget instead of aborting a sync.
    """
    from .context_profile import resolve_context_profile

    try:
        profile = resolve_context_profile(project_config or {}, provider).profile
    except ValueError:
        profile = "full"
    return MODEL_POOL_LIMITS.get(profile, MODEL_POOL_LIMITS["full"])


def _render_pool_entries(entries: list[tuple[str, str]], *, dropped: int) -> str:
    """Group kept ``(source, text)`` entries into ``- <source>: a; b`` lines."""
    grouped: dict[str, list[str]] = {}
    for source, item in entries:
        grouped.setdefault(source, []).append(item)
    lines = [
        f"- {source}: " + "; ".join(grouped[source])
        for source in ("tiers", "free", "preferred", "local")
        if grouped.get(source)
    ]
    if dropped and lines:
        lines[-1] += f" … ({dropped} weitere gekürzt)"
    return "\n".join(lines)


def _model_pool_block(
    provider: str, provider_config: dict, project_config: dict
) -> str:
    """Render the orchestrator prompt pool within the IC-6 budget.

    Only active sources are rendered (ignored or empty ones disappear). The
    budget from :data:`MODEL_POOL_LIMITS` is enforced by dropping entries from
    the tail (preferred first, tiers last) until both the entry count and the
    character count fit; a truncation ends with ``… (N weitere gekürzt)``.
    Returns ``""`` when no source is active, so the enclosing template gate
    stays closed.
    """
    sources = _active_pool_sources(provider, provider_config, project_config)
    ordered = [
        (source, item)
        for source in ("tiers", "free", "preferred", "local")
        for item in sources.get(source, [])
    ]
    if not ordered:
        return ""

    max_entries, max_chars = _model_pool_limits(project_config, provider)
    kept = list(ordered)
    while kept:
        text = _render_pool_entries(kept, dropped=len(ordered) - len(kept))
        if len(kept) <= max_entries and len(text) <= max_chars:
            return text
        kept.pop()
    return ""


def _has_static_local_assignment(
    provider: str, provider_config: dict, project_config: dict
) -> bool:
    """True iff an effective static worker model assignment resolves to local.

    Worker-only paths (SPEC-local-model-routing IC-5, D9): ``model-override-
    all.<P>``, ``model-overrides.<P>.<role>``, flat ``model-overrides.<role>``,
    ``tier-overrides.<role>`` and ``role-defaults.<role>.model``. The provider
    orchestrator pin (``provider-overrides.<P>.model``) and the ``orchestrator``
    role key are deliberately excluded; ``local-workers`` is handled by the
    mini-task gate separately. Defensive and provider-agnostic: malformed
    configs never raise. ``provider_config`` is accepted for the shared caller
    signature; static token paths are project/role-default data.
    """
    try:
        project = project_config if isinstance(project_config, dict) else {}
        provider_name = provider if isinstance(provider, str) else ""

        def _is_local(value: object) -> bool:
            return isinstance(value, str) and value.strip() == "local"

        override_all = project.get("model-override-all")
        if isinstance(override_all, dict):
            raw_all = override_all.get(provider_name)
            if raw_all:
                return _is_local(raw_all)

        inherit = project.get("model-inherit-main-chat")
        if isinstance(inherit, dict) and inherit.get(provider_name):
            return False

        model_overrides = project.get("model-overrides")
        model_overrides = model_overrides if isinstance(model_overrides, dict) else {}
        provider_specific = model_overrides.get(provider_name)
        provider_specific = (
            provider_specific if isinstance(provider_specific, dict) else {}
        )
        tier_overrides = project.get("tier-overrides")
        tier_overrides = tier_overrides if isinstance(tier_overrides, dict) else {}

        role_defaults: dict = {}
        try:
            from .role_config import _FRAMEWORK_ROOT, load_roles_config

            roles_cfg = load_roles_config(_FRAMEWORK_ROOT) or {}
            entries = roles_cfg.get("roles") if isinstance(roles_cfg, dict) else None
            if isinstance(entries, dict):
                role_defaults = entries
        except Exception:  # noqa: BLE001 - render helper never raises
            role_defaults = {}

        candidate_roles: set[str] = set()
        for role_key in provider_specific:
            if isinstance(role_key, str):
                candidate_roles.add(role_key)
        for role_key, flat_value in model_overrides.items():
            if isinstance(role_key, str) and not isinstance(flat_value, dict):
                candidate_roles.add(role_key)
        for role_key in tier_overrides:
            if isinstance(role_key, str):
                candidate_roles.add(role_key)
        for role_key in role_defaults:
            if isinstance(role_key, str):
                candidate_roles.add(role_key)
        candidate_roles.discard("orchestrator")
        candidate_roles.discard("")

        for role in candidate_roles:
            model_choice: object = ""
            if role in provider_specific:
                model_choice = provider_specific[role]
            elif role in model_overrides and not isinstance(
                model_overrides.get(role), dict
            ):
                model_choice = model_overrides.get(role)
            elif role in tier_overrides:
                model_choice = tier_overrides[role]
            else:
                entry = role_defaults.get(role)
                if isinstance(entry, dict):
                    model_choice = entry.get("model")
            if _is_local(model_choice):
                return True
        return False
    except Exception:  # noqa: BLE001 - defensive render helper
        return False


def _local_delegation_block(mode: str, roles: str, max_size: str) -> str:
    """Rendered ``ORCH_LOCAL_DELEGATION_BLOCK`` summary when mode != off."""
    if mode == "off":
        return ""
    max_size_text = max_size if mode == "allowlist" and max_size else "-"
    return (
        f"Lokale Delegation aktiv: mode={mode}; roles={roles or '-'}; "
        f"max-task-size={max_size_text}; Sicherheitsrollen erhalten nur mit "
        "`allow-local-for-security: true` (Opt-in) ein lokales Modell."
    )


def _local_mini_task_block() -> str:
    """Rendered ``ORCH_LOCAL_MINI_TASK_BLOCK`` (D9, gate active)."""
    return (
        "Lokaler Mini-Task (genau ein Deliverable/Finding pro lokalem Dispatch):\n"
        "- Briefing: exakter Dateipfad, Zeile/Symbol-Anker (falls zutreffend), "
        "Minimal-Fix-Beschreibung, erwartete Dateimenge.\n"
        "- Pflichtsequenz: gezielt lesen → editieren → py_compile/zielgerichteter "
        "Test → Commit → Report.\n"
        "- Effektiver lokaler Datei-Cap = Minimum aus max-files-per-dispatch "
        "(falls gesetzt) und local-max-files aus resolve_delegation_limits; die "
        "Chunking-Regel oben besitzt die Zahlen und die Split-/Ownership-Regeln.\n"
        "- Zero-Write-Regel: siehe §10 (lokale Zero-Write-Regel)."
    )


def _local_zero_write_rule(on_zero_write: str) -> str:
    """Rendered ``ORCH_LOCAL_ZERO_WRITE_RULE`` for the effective enum (D9)."""
    if on_zero_write == "escalate":
        return (
            "Lokale Zero-Write-Regel (on-zero-write=escalate): kein weiterer "
            "lokaler Retry nach Zero-Write oder fehlgeschlagener Write-"
            "Verifikation; höchstens ein Dispatch auf das rollen-externe/"
            "Rollen-Default-Modell, nur wenn dieses Modell nicht lokal ist "
            "(sonst Blocker); wenn dieses Modell lokal ist oder der externe "
            "Dispatch ebenfalls nichts schreibt → Blocker-Meldung an main_chat, "
            "kein weiterer Retry; nie Schleife."
        )
    return (
        "Lokale Zero-Write-Regel (on-zero-write=block): kein weiterer lokaler "
        "Retry nach Zero-Write oder fehlgeschlagener Write-Verifikation; "
        "Blocker-Meldung an main_chat, kein automatischer externer Dispatch, "
        "nie Schleife."
    )


def _model_routing_flags(
    config: dict, provider: str, provider_config: dict
) -> dict[str, str]:
    """Flat ``ORCH_MODEL_*``/``ORCH_DYNAMIC_*`` render state for one provider.

    ``config`` is the loaded project config, ``provider_config`` the loaded
    provider registry (provider name -> entry). Every boolean gate is emitted
    as ``"true"``/``"false"``; the two values (``ORCH_MODEL_FIXED`` resolved pin
    ID, ``ORCH_MODEL_POOL_BLOCK``) are never gates. ``EFFECTIVE`` requires both
    ``orchestrator-decides`` AND an effective runtime capability
    (``supported is True and verified_state == "VERIFIED-RUNTIME"``);
    ``DEGRADED`` is the honest complement. No provider name is branched on --
    capability, registry and project data decide.

    Local routing (D3/D8/D9/D10): adds the documented ``ORCH_LOCAL_*`` /
    ``ORCH_DYNAMIC_LOCAL`` / ``ORCH_DELEGATION_CAP_ACTIVE`` render state.
    D11 spawn limits are global project config and deliberately add no key
    and no provider merge here.
    """
    from .providers import load_provider_capabilities
    from .roles import (
        ORCHESTRATOR_ROLE,
        _resolve_orchestrator_pin,
        resolve_local_delegation,
        resolve_local_workers,
        resolve_routing_scope,
    )
    from .surface_view import resolve_runtime_model_capability

    project_config = config or {}
    provider_config = provider_config or {}
    scope = resolve_routing_scope(project_config, provider)
    decides = scope.get("model-routing") == "orchestrator-decides"

    capability = resolve_runtime_model_capability(
        provider,
        project_config,
        provider_config,
        load_provider_capabilities(framework_root()),
    )
    runtime_capable = bool(
        capability.get("supported") is True
        and capability.get("verified_state") == "VERIFIED-RUNTIME"
    )
    effective = decides and runtime_capable

    pin = str(scope.get("model") or "")
    fixed = ""
    if pin:
        try:
            fixed = _resolve_orchestrator_pin(
                ORCHESTRATOR_ROLE, project_config, provider, provider_config
            ) or ""
        except SyncError:
            # Load-time validation owns the hard error (IC-5); the renderer
            # stays fail-soft and shows the raw pin instead of aborting.
            fixed = pin

    sources = _active_pool_sources(provider, provider_config, project_config)
    local_policy = resolve_local_delegation(project_config, provider)
    local_workers = resolve_local_workers(project_config, provider)
    mode = local_policy.get("mode", "off")
    allowed_roles = local_policy.get("allowed-roles") or []
    max_task_size = local_policy.get("max-task-size") or ""
    on_zero_write = local_policy.get("on-zero-write", "block")
    runtime_instructions = local_policy.get("runtime-instructions", True) is True

    dynamic_local = bool(
        sources.get("local")
        and decides
        and (
            mode == "all-workers"
            or (mode == "allowlist" and bool(allowed_roles))
        )
    )
    mini_task_active = bool(
        local_workers
        or dynamic_local
        or _has_static_local_assignment(provider, provider_config, project_config)
    )
    try:
        from .config import resolve_delegation_limits

        max_files = resolve_delegation_limits(project_config).get(
            "max-files-per-dispatch"
        )
    except Exception:  # noqa: BLE001 - render state stays fail-soft
        max_files = None
    cap_active = max_files is not None or mini_task_active

    if mode == "all-workers":
        roles_text = "all"
    elif mode == "allowlist":
        roles_text = ",".join(str(role) for role in allowed_roles)
    else:
        roles_text = ""
    max_size_text = max_task_size if mode == "allowlist" else ""

    return {
        "ORCH_MODEL_ROUTING_DECIDES": "true" if decides else "false",
        "ORCH_MODEL_ROUTING_EFFECTIVE": "true" if effective else "false",
        "ORCH_MODEL_ROUTING_DEGRADED": "true" if decides and not effective else "false",
        "ORCH_MODEL_FIXED_SET": "true" if pin else "false",
        "ORCH_DYNAMIC_TIERS": "true" if sources["tiers"] else "false",
        "ORCH_DYNAMIC_FREE": "true" if sources["free"] else "false",
        "ORCH_DYNAMIC_PREFERRED": "true" if sources["preferred"] else "false",
        "ORCH_MODEL_FIXED": fixed,
        "ORCH_MODEL_POOL_BLOCK": _model_pool_block(
            provider, provider_config, project_config
        ),
        "ORCH_DYNAMIC_LOCAL": "true" if dynamic_local else "false",
        "ORCH_LOCAL_WORKERS": "true" if local_workers else "false",
        "ORCH_LOCAL_DELEGATION_ACTIVE": "true" if mode != "off" else "false",
        "ORCH_LOCAL_DELEGATION_DEGRADED": (
            "true" if mode != "off" and not runtime_capable else "false"
        ),
        "ORCH_LOCAL_DELEGATION_MODE": mode,
        "ORCH_LOCAL_DELEGATION_ROLES": roles_text,
        "ORCH_LOCAL_DELEGATION_MAX_SIZE": max_size_text,
        "ORCH_LOCAL_DELEGATION_BLOCK": _local_delegation_block(
            mode, roles_text, max_size_text
        ),
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS": (
            "true" if runtime_instructions else "false"
        ),
        "ORCH_LOCAL_MINI_TASK_ACTIVE": "true" if mini_task_active else "false",
        "ORCH_LOCAL_MINI_TASK_BLOCK": (
            _local_mini_task_block() if mini_task_active else ""
        ),
        "ORCH_LOCAL_ON_ZERO_WRITE": on_zero_write,
        "ORCH_LOCAL_ZERO_WRITE_RULE": (
            _local_zero_write_rule(on_zero_write) if mini_task_active else ""
        ),
        "ORCH_DELEGATION_CAP_ACTIVE": "true" if cap_active else "false",
    }


def _repo_containment_block(enabled: bool, sink_active: bool, tmp_path: str) -> str:
    """Render the effective repo-containment policy text (spec §4.5).

    Mirrors ``A2A_HANDOFF_BLOCK``: a non-empty German policy sentence when
    containment is active, the empty string when it is off. Keeping the text
    derived (rather than hand-written per template) means agent prompts and the
    ``repo-containment`` rule always describe the same effective policy.
    """
    if not enabled:
        return ""
    # The rule renders this sentence directly above its "Zusatzwurzeln"
    # line (#1415, ADR 0006), hence "(unten)"; never claim a single exception.
    if sink_active:
        return (
            "Repo-Containment ist AKTIV: Schreibzugriffe nur in Projekt-Wurzel "
            f"und Zusatzwurzeln (unten); Scratch-Sink ist `{tmp_path}/`."
        )
    return (
        "Repo-Containment ist AKTIV: Schreibzugriffe nur in Projekt-Wurzel "
        "und Zusatzwurzeln (unten); kein Scratch-Sink aktiv."
    )


def repo_containment_variables(config: dict, provider: str | None = None) -> dict:
    """Compute the flat ``REPO_CONTAINMENT_*`` variables for a config/provider pair.

    Mirrors ``_orch_mode_flags``: the flag derivation is pure and the actual
    precedence resolution is delegated to the non-exiting resolver
    :func:`scripts.lib.repo_containment.resolve_effective_repo_containment`
    (``provider-override > project > framework default``; spec §2.3) — it is
    never re-implemented here. Pass ``provider=None`` for the project/default
    state (the tmp-sink settings are not provider-scoped).

    Returns:
        REPO_CONTAINMENT_ENABLED: ``"true"``/``"false"`` effective master switch.
        REPO_CONTAINMENT_TMP_SINK_ENABLED: ``"true"`` when the tmp sink is
            enabled. Mirroring the resolver, the tmp-sink settings are resolved
            **independently** of the master switch (the sink is provisioned even
            when containment is off).
        REPO_CONTAINMENT_TMP_PATH: validated project-relative scratch path.
        REPO_CONTAINMENT_BLOCK: rendered policy text when active, else ``""``.
    """
    from .repo_containment import resolve_effective_repo_containment

    effective = resolve_effective_repo_containment(config, provider)
    sink_enabled = bool(effective.tmp_sink_enabled)
    return {
        "REPO_CONTAINMENT_ENABLED": "true" if effective.enabled else "false",
        "REPO_CONTAINMENT_TMP_SINK_ENABLED": "true" if sink_enabled else "false",
        "REPO_CONTAINMENT_TMP_PATH": effective.tmp_sink_path,
        "REPO_CONTAINMENT_BLOCK": _repo_containment_block(
            effective.enabled, sink_enabled, effective.tmp_sink_path
        ),
    }


def normalize_subagent_permission_mode(value: object) -> str | None:
    """Canonicalize a subagent-permission mode value to ``strict``/``warn``/``off``.

    Pure and non-exiting. Returns ``None`` when ``value`` is missing or not one
    of the three canonical strings. Strings are lowercased and stripped; every
    bool normalizes to ``None`` (safe-side: the policy must be opted in with a
    quoted mode name, never inferred from a YAML 1.1 boolean such as an
    unquoted ``off``/``on``).
    """
    if isinstance(value, bool):
        return None
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    if normalized in _VALID_SUBAGENT_PERMISSION_MODES:
        return normalized
    return None


def _resolve_subagent_permissions_mode(
    cfg: dict,
    provider_override: dict | None = None,
) -> str:
    """Effective subagent-permission mode for ``cfg`` + optional override.

    Precedence: ``provider_override['mode']`` > ``cfg['mode']`` > ``"off"``.
    This resolver NEVER calls ``sys.exit`` — an invalid/absent value resolves
    to the safe-side default ``"off"``. All nested access goes through
    ``.get()`` with ``isinstance`` guards (M1); the hard fail lives only in
    ``config._validate_subagent_permissions``.
    """
    mode: object = None
    if isinstance(provider_override, dict) and provider_override.get("mode") is not None:
        mode = provider_override.get("mode")
    elif isinstance(cfg, dict) and cfg.get("mode") is not None:
        mode = cfg.get("mode")

    normalized = normalize_subagent_permission_mode(mode)
    return normalized if normalized is not None else "off"


def _subagent_permission_flags(mode: str) -> dict:
    """Return the flat ``SUBAGENT_PERMISSIONS_*`` flags for a resolved mode.

    Exactly one of STRICT/WARN/OFF is ``"true"``; MODE carries the mode string
    itself. ``SUBAGENT_PERMISSIONS_ENABLED`` is ``"false"`` only for ``off``.
    """
    return {
        "SUBAGENT_PERMISSIONS_MODE": mode,
        "SUBAGENT_PERMISSIONS_STRICT": "true" if mode == "strict" else "false",
        "SUBAGENT_PERMISSIONS_WARN": "true" if mode == "warn" else "false",
        "SUBAGENT_PERMISSIONS_OFF": "true" if mode == "off" else "false",
        "SUBAGENT_PERMISSIONS_ENABLED": "false" if mode == "off" else "true",
    }



def _conditional_active(variables: dict, var: str) -> bool:
    """Whether a ``{{#if VAR}}`` block is active for ``variables``.

    An absent variable keeps its block (historic default: feature flags are
    opt-out) — except for the explicit default-off render states in
    ``_FALSE_DEFAULT_CONDITIONALS``, which only activate when set to
    ``"true"``. This keeps ``GATE_NEUTRAL`` opt-in without touching every
    render path that never mentions it.
    """
    default = "false" if var in _FALSE_DEFAULT_CONDITIONALS else "true"
    return variables.get(var, default) == "true"


# --- compiled conditional patterns (issue #1138) ---------------------------
# The strip pass used to build its three regexes as *strings* inside the
# per-variable loop and hand them to ``re.sub``. CPython caches only
# ``re._MAXCACHE`` (512) patterns, while the working set is ~3 x the number of
# conditional variables (DOD_*, ROLE_*_ACTIVE for every role, ORCH_*, ...), so
# the cache thrashed and nearly every call recompiled: cProfile counted
# 143,441 ``re._compile`` calls for ONE single-provider ``--init``
# (85 s of 99 s, issue #1138).
#
# The only input to a pattern is the variable NAME, so compiling once per name
# per process is a pure cache: the same three patterns are then reused by every
# template, every pass and every caller. Semantics are unchanged -- same
# pattern strings, same DOTALL flag, same order of application.
_SIMPLE_BODY = r"(?:(?!\{\{/if\}\}|\{\{else\}\}|\{\{#if |\{\{#unless ).)*?"
_UNLESS_BODY = r"(?:(?!\{\{/unless\}\}|\{\{/if\}\}|\{\{else\}\}|\{\{#if |\{\{#unless ).)*?"


@lru_cache(maxsize=None)
def _conditional_patterns(var: str) -> tuple:
    """Compiled ``if`` / ``unless`` / ``if-else`` patterns for one variable."""
    var_pattern = re.escape(var)
    pattern_if = re.compile(
        rf"\{{{{#if {var_pattern}\}}}}\n?({_SIMPLE_BODY})\{{{{/if\}}}}\n?",
        re.DOTALL,
    )
    pattern_unless = re.compile(
        rf"\{{{{#unless {var_pattern}\}}}}\n?({_UNLESS_BODY})\{{{{/unless\}}}}\n?",
        re.DOTALL,
    )
    pattern_if_else = re.compile(
        rf"\{{{{#if {var_pattern}\}}}}\n?({_SIMPLE_BODY})\{{{{else\}}}}\n?"
        rf"({_SIMPLE_BODY})\{{{{/if\}}}}\n?",
        re.DOTALL,
    )
    return pattern_if, pattern_unless, pattern_if_else


# Var-independent final-cleanup patterns, compiled once instead of per call.
_ORPHAN_IF = re.compile(r"\{\{#if\s+\w+\}\}")
_ORPHAN_ENDIF = re.compile(r"\{\{/if\}\}")
_ORPHAN_ELSE = re.compile(r"\{\{else\}\}")
_ORPHAN_UNLESS = re.compile(r"\{\{#unless\s+\w+\}\}")
_ORPHAN_ENDUNLESS = re.compile(r"\{\{/unless\}\}")


def strip_inactive_conditional_blocks(
    text: str, variables: dict, *, log: SyncLog | None = None
) -> str:
    """Remove conditional blocks that are inactive in this project.

    Handles:
        {{#if VAR}}...content...{{/if}}
        {{#if VAR}}...content...{{else}}...alt-content...{{/if}}
        {{#unless VAR}}...content...{{/unless}}

    Nested blocks are resolved via repeated passes until no markers remain.

    Uses a guarded non-greedy pattern to prevent cross-block matching
    (e.g. DOD_REQ_TRACEABILITY accidentally matching the ORCHESTRATOR_ENABLED
    block's {{else}} token).

    ``log`` is optional and never changes the returned text: when given, it
    receives a warning if the pass limit is exhausted with markers still
    present and one if orphaned markers are removed in the final cleanup
    (#1593) — both used to happen silently.
    """
    conditional_vars = {k for k in variables if (k.startswith("DOD_") or k in ("SE_ENABLED", "VALIDATOR_ENABLED", "QUALITY_PIPELINES_ENABLED", "DEVELOPER_TIERS_ENABLED", "EFFORT_ESTIMATOR_ENABLED", "WEB_PROJECT_ENABLED", "KNOWLEDGE_ENGINE_ENABLED")) and k != "DOD_PRESET"}
    conditional_vars.update({k for k in variables if k.startswith("PIPELINE_") and k.endswith("_ENABLED")})
    conditional_vars.update({k for k in variables if k in ("ORCHESTRATOR_ENABLED", "ORCHESTRATOR_STRICT", "DIRECT_DISPATCH_ENABLED", "DELEGATION_FIRST_ENABLED", "UNKNOWN_FALLBACK_ASK_USER", "UNKNOWN_FALLBACK_META_FEEDBACK", "UNKNOWN_FALLBACK_MAIN_CHAT", "A2A_PROTOCOL_ENABLED", "ORCHESTRATOR_OUTCOME_CACHING", "CHECKPOINTING_ENABLED", "NATIVE_EXTENSIONS_ENABLED", "NATIVE_EXTENSIONS_WHITELIST_ACTIVE", "ANALYSIS_ENABLED", "FILE_BASED_AGENTS", "AUTO_COMMIT_ENABLED", "PROGRESS_CHAT_PUSH_ENABLED", "WORKER_CONTROL_ENABLED", "SPEC_PLAN_WORKFLOW_ENABLED", "SPEC_PLAN_APPROVAL_DELEGATED", "ROUTE_INTENT_CALLABLE", "SUBAGENT_BACKGROUND_ALWAYS", "SUBAGENT_BACKGROUND_DISPATCH", "SUBAGENT_BACKGROUND_SINGLE_SHOT", "ASK_USER_TOOL_ENABLED", "ASK_USER_RELAY_ENABLED")})
    # IC-05: mutually-exclusive runtime-gate tiers are strippable conditionals.
    conditional_vars.update({"GATE_ENFORCED", "GATE_PARTIAL", "GATE_ADVISORY", "GATE_NEUTRAL"})
    # IC-03: the opt-in context-profile flag. Whitelisted so profile
    # conditionals in agents/context templates resolve; source rules/ must
    # never use it (context-profile.marker-in-rule, ERROR).
    conditional_vars.update({"CONTEXT_PROFILE_COMPACT"})
    # IC-09 / C2: the per-provider ``roster_in_harness`` capability gates the
    # compact agent table (orchestrator template). Default-off: only an explicit
    # "true" omits the roster, so an unwired render keeps the names list.
    conditional_vars.update({"ROSTER_IN_HARNESS"})
    # PR 4.1 / P26: the lazy routing detail-file pointer is gated by
    # routing-overrides.detail-file; register so {{#if}} strips cleanly.
    conditional_vars.update({"ROUTING_DETAILS_ENABLED"})
    # Intent-routing stage 6a: per-provider selection file / shell grant.
    conditional_vars.update({"SELECTIONS_ENABLED", "SUBAGENT_SHELL_ENABLED"})
    conditional_vars.update({k for k in variables if k.startswith("ORCH_MODE_")})
    # IC-4: the topology axis. The prefix catches every present builder value;
    # the static set keeps the four boolean flags resolvable even when the
    # variables dict does not carry them yet (absent => inactive, AC-18).
    conditional_vars.update({k for k in variables if k.startswith("ORCH_TOPOLOGY_")})
    conditional_vars.update(_TOPOLOGY_CONDITIONAL_FLAGS)
    # G2 effective axis: statically whitelisted so an absent flag resolves to
    # its (inactive) else branch instead of keeping both branches (AC-15).
    conditional_vars.update(_TOPOLOGY_EFFECTIVE_CONDITIONAL_FLAGS)
    # P3 instance flags (AC-8): statically whitelisted so an absent value is
    # inactive even when the variables dict does not carry it yet.
    conditional_vars.update(_INSTANCE_CONDITIONAL_FLAGS)
    # Model-routing render state (IC-6): statically whitelisted so an absent
    # flag resolves to its (inactive) historic branch instead of keeping both
    # branches. The two value variables are never conditionals and stay out.
    conditional_vars.update(_MODEL_ROUTING_CONDITIONAL_FLAGS)
    # D9/D11 delegation/local-worker gates: false-default, statically
    # whitelisted so an absent flag resolves inactive (never keeps both
    # branches because an unwired render omits the key).
    conditional_vars.update(_DELEGATION_CONDITIONAL_FLAGS)
    # D10 default-ON gate: statically whitelisted so an absent flag resolves
    # ACTIVE (default ON) instead of keeping both branches; deliberately NOT
    # in _FALSE_DEFAULT_CONDITIONALS (same pattern as PROJECT_CONTEXT_INJECTED).
    conditional_vars.update(_RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS)
    conditional_vars.update({k for k in variables if k.startswith("REPO_CONTAINMENT_")})
    # #1187: the project-context injection gate. Statically whitelisted so an
    # absent value keeps the historic `all` branch active (deliberately NOT in
    # _FALSE_DEFAULT_CONDITIONALS): it is only set explicitly to "false" for
    # excluded roles by agent_sync.apply_project_context_scope. Without this
    # entry the orphaned-marker cleanup keeps BOTH {{#if}} branches, doubling
    # the project-context prose in every template that uses the gate.
    conditional_vars.update({"PROJECT_CONTEXT_INJECTED"})
    # #1335: the capability-derived git payload-attribution render flag gates
    # the conditional identity/example blocks in agents/1-generic/git.md.
    # Statically whitelisted so an unwired render keeps the sentinel (else)
    # branch instead of emitting both branches with sentinel literals.
    conditional_vars.update({"GIT_PAYLOAD_ATTRIBUTION"})
    # #783: the merge-policy render gate must be strippable, default inactive
    # via _FALSE_DEFAULT_CONDITIONALS, so a default render leaves no blank line.
    conditional_vars.update({"MERGE_GATE_ENABLED"})
    # IC-8: status-command probe gate, statically whitelisted so an absent
    # flag resolves fail-closed to the artefact-only (else) branch.
    conditional_vars.update({"STATUS_PROBE_ENABLED"})
    conditional_vars.update({k for k in variables if k.startswith("SUBAGENT_PERMISSIONS_")})
    conditional_vars.update({k for k in variables if k.startswith("RELEASE_CHECKLIST_")})
    conditional_vars.update({k for k in variables if k.endswith("_SET")})
    # #1209 / SPEC-artifact-mode-gating-2026-11-20 §3.2 (Entscheidung 56):
    # the two derived artifact-mode gates are strippable conditionals. Suffix
    # match only — a plain ARTIFACT_ prefix would also capture the unrelated
    # release vars ARTIFACT_ZIP_CMD / ARTIFACT_TAR_CMD (Abweichung 10).
    conditional_vars.update({
        k for k in variables
        if k.startswith("ARTIFACT_")
        and k.endswith(("_MODE_FILES", "_MODE_INLINE"))
    })
    # IC-03 / IC-17: per-role activity flags (ROLE_<UPPER_SNAKE>_ACTIVE);
    # built from the ActiveSet by build_variables (IC-18 no. 18)
    conditional_vars.update({k for k in variables if k.startswith("ROLE_") and k.endswith("_ACTIVE")})

    if not conditional_vars:
        return text

    # Repeat until stable — handles nested blocks
    max_passes = 10
    pass_limit_hit = True
    for _pass in range(max_passes):
        made_change = False
        for var in conditional_vars:
            # Issue #1138: a variable whose markers are not in the text cannot
            # change it. This substring test is a fast scan, while each of the
            # three regexes below walks the whole document; after the first pass
            # only a handful of variables still match, so passes 2..10 now skip
            # the bulk of them. Same semantics: no marker => no possible match.
            if (
                f"{{{{#if {var}}}}}" not in text
                and f"{{{{#unless {var}}}}}" not in text
            ):
                continue

            pattern_if, pattern_unless, pattern_if_else = _conditional_patterns(var)

            # Process simple-if FIRST (before if-else) to prevent
            # cross-block matching: a simple {{#if A}}...{{/if}} should
            # never accidentally capture a downstream {{else}} token.
            #
            # 1. Handle {{#if VAR}}...{{/if}} (simple, no else)
            def replace_if(m: re.Match, _var: str = var) -> str:
                block_content = m.group(1)
                if not _conditional_active(variables, _var):
                    return ""
                stripped = block_content.strip("\n")
                if m.group(0).endswith("\n"):
                    return stripped + "\n"
                return stripped

            # Guard: prevent simple-if from matching if-else blocks
            # by not crossing {{/if}} or {{else}} boundaries. Also refuse to
            # cross a nested opening marker ({{#if}}/{{#unless}}), so only true
            # innermost blocks match. This makes stripping resolve nested blocks
            # inner-to-outer regardless of the (set-derived) variable iteration
            # order — otherwise output is non-deterministic across processes.
            old_text = text
            text = pattern_if.sub(replace_if, text)
            if text != old_text:
                made_change = True

            # 2. Handle {{#unless VAR}}...{{/unless}}
            def replace_unless(m: re.Match, _var: str = var) -> str:
                block_content = m.group(1)
                is_true = _conditional_active(variables, _var)
                if is_true:
                    return ""
                stripped = block_content.strip("\n")
                if m.group(0).endswith("\n") and stripped:
                    return stripped + "\n"
                return stripped

            old_text = text
            text = pattern_unless.sub(replace_unless, text)
            if text != old_text:
                made_change = True

            # 3. Handle {{#if VAR}}...{{else}}...{{/if}} (if-else-endif)
            def replace_if_else(m: re.Match, _var: str = var) -> str:
                true_branch = m.group(1)
                false_branch = m.group(2)
                is_true = _conditional_active(variables, _var)
                result = true_branch if is_true else false_branch
                # Preserve trailing newline if original match ended with one
                if m.group(0).endswith("\n"):  # noqa: SIM102
                    if not result.endswith("\n"):
                        result = result + "\n"
                return result

            # Guard: prevent if-else from matching past {{/if}} into
            # other blocks (e.g. DOD simple-if capturing orchestrator's {{else}}).
            # Both branches refuse to cross nested opening markers so if-else
            # blocks also resolve inner-to-outer (order-independent, see above).
            old_text = text
            text = pattern_if_else.sub(replace_if_else, text)
            if text != old_text:
                made_change = True

        if not made_change:
            pass_limit_hit = False
            break

    if pass_limit_hit and log is not None:
        log.warning(
            f"conditional strip: pass limit ({max_passes}) reached with "
            "markers still present — remaining markers are removed by the "
            "orphan cleanup"
        )

    # Final cleanup: remove any remaining orphaned template markers
    # (e.g. from nested {{#unless A}}{{#unless B}}...{{/unless}}{{/unless}}).
    # Compiled once at module level (issue #1138).
    before_cleanup = text
    text = _ORPHAN_IF.sub('', text)
    text = _ORPHAN_ENDIF.sub('', text)
    text = _ORPHAN_ELSE.sub('', text)
    text = _ORPHAN_UNLESS.sub('', text)
    text = _ORPHAN_ENDUNLESS.sub('', text)
    if text != before_cleanup and log is not None:
        log.warning(
            "conditional strip: removed orphaned template markers "
            "(unresolved or unbalanced {{#if}}/{{#unless}}/{{else}}/{{/if}})"
        )

    return text


def substitute(
    text: str,
    variables: dict,
    source_label: str,
    log: SyncLog,
    strict: bool = False,
) -> str:
    """Replace {{VAR}} occurrences. Warn for missing variables.

    Escape syntax: {{%VAR%}} renders as {{VAR}} without substitution (for literal docs).

    A multi-line value is re-indented to the line indentation of its
    placeholder (``_reindent_to_placeholder``), so a ``{{..._BLOCK}}``
    placeholder nested in a YAML literal block or a list item keeps that
    indentation on every line.

    The replacement pass delegates to the shared escape-safe substitution
    core (scripts/lib/substitution.py, issue #476) — function replacement
    keeps values verbatim, never interpreting backslashes or $-group
    references as re.sub replacement escapes (issue #674).

    Args:
        strict: if True, raise SyncError on the first unknown placeholder
            instead of warning and leaving it unsubstituted. Escaped
            placeholders ({{%VAR%}}) and PAL_* placeholders are never
            considered "unknown" — they are exempt in both modes.
            Default False keeps the announce-then-harden behaviour: while the
            D3(a) grace window runs (``_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL``)
            an undefined placeholder warns and names the future error verbatim;
            once the window has passed the call raises that same SyncError
            (issue #983).

    D3(a) live-output guarantee: a placeholder is only evaluated against the
    text that survives conditional stripping. The liveness probe runs the same
    ``strip_inactive_conditional_blocks`` engine on the input and never
    changes the returned text — order-sensitive callers (``agent_sync`` runs
    the PAL deck engine between substitute and strip, issue #277) keep their
    historic substitute-then-strip behaviour byte-for-byte. A token that
    cannot reach the output (e.g. ``{{PIPELINE_DETAILS_DIR}}`` in the
    ``ORCH_MODE_MAIN_CHAT`` branch of ``use-orchestrator.md`` for a strict-mode
    project) therefore never warns and never aborts, while a token in live
    output still does.
    """
    # First pass: protect escaped literals {{%VAR%}} with a sentinel that
    # cannot collide with the input text.
    _SENTINEL = "\x00ESC\x00"
    while _SENTINEL in text:
        _SENTINEL += "\x00"
    escaped: list[str] = []

    def stash_escape(m):
        escaped.append(m.group(1))
        return f"{_SENTINEL}{len(escaped) - 1}{_SENTINEL}"

    text = re.sub(r"\{\{%([A-Z0-9_]+)%\}\}", stash_escape, text)

    # Liveness probe for the D3(a) decision (issue #983 follow-up): a token
    # that sits only in an inactive {{#if}}/{{#unless}} block is dropped by the
    # caller's conditional strip and never reaches the output, so it must not
    # warn now / abort once `_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL` passes. The
    # probe is computed lazily (only when an unresolved token triggers `keep`)
    # and never rewrites `text`: order-sensitive callers (agent_sync runs the
    # PAL engine between substitute and strip, issue #277) stay byte-identical.
    _live_text_cache: list[str] = []
    # VERSION is read once per substitution, not once per unresolved token.
    _grace_cache: list[bool] = []

    def _grace_active() -> bool:
        if not _grace_cache:
            _grace_cache.append(unresolved_placeholder_grace_active())
        return _grace_cache[0]

    def _survives_conditional_strip(matched: str) -> bool:
        if "{{#if" not in text and "{{#unless" not in text:
            return True
        if not _live_text_cache:
            _live_text_cache.append(
                strip_inactive_conditional_blocks(text, variables))
        return matched in _live_text_cache[0]

    # Second pass: substitute real {{VAR}} placeholders via the shared
    # escape-safe core (issue #476). PAL_* placeholders are handled by the
    # delegation syntax engine, not by general substitution — exempt them
    # before the variables-dict check.
    def lookup(key: str) -> str | None:
        if key.startswith("PAL_"):
            return None
        if key in variables:
            return str(variables[key])
        return None

    def keep(matched: str, key: str) -> str:
        if key.startswith("PAL_"):
            return matched
        if not _survives_conditional_strip(matched):
            return matched
        grace = None if strict else _grace_active()
        return _placeholder_keep(
            matched, key, source_label, strict, log, grace_active=grace)

    text = substitute_placeholders(
        text, _VAR_PATTERN, lookup, keep, _reindent_to_placeholder
    )

    # Third pass: restore escaped literals as {{VAR}} (no substitution happened)
    for i, name in enumerate(escaped):
        text = text.replace(f"{_SENTINEL}{i}{_SENTINEL}", f"{{{{{name}}}}}")

    return text


# --- AGENT_META_REPO derivation (issue #1037) ------------------------------
# AGENT_META_REPO (owner/repo of the agent-meta upstream) is used by the
# meta-feedback/agent-meta-scout/documenter templates. It used to be reachable
# only through an explicit project.yaml `variables:` entry (the --setup wizard
# writes one), so a hand-written project shipped the literal token (27x per
# 9-provider sync). The slug is derivable — no guesswork, no hardcoded fork
# default: the embedded submodule URL or the checkout's own git remote.

_SLUG_PART_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_GITMODULE_SECTION_RE = re.compile(r'^\[submodule\s+"([^"]+)"\]$')
_GIT_REMOTE_SECTION_RE = re.compile(r'^\[remote\s+"([^"]+)"\]$')
_GITDIR_POINTER_RE = re.compile(r"^gitdir:\s*(.+)$")


def parse_repo_slug(url: str) -> str:
    """``owner/repo`` from a git URL; ``""`` when no slug can be parsed.

    Handles ``https://host/owner/repo(.git)``, ``ssh://git@host[:port]/owner/
    repo``, the scp-like ``git@host:owner/repo`` and a bare ``owner/repo``.
    """
    raw = str(url or "").strip().rstrip("/")
    if not raw:
        return ""
    if raw.endswith(".git"):
        raw = raw[:-4]
    # scp-like 'git@host:owner/repo' — everything after the FIRST colon is the
    # path. Only when there is no scheme, otherwise the colon belongs to it.
    if "://" not in raw and ":" in raw:
        raw = raw.split(":", 1)[1]
    parts = [part for part in raw.split("/") if part]
    if len(parts) < 2:
        return ""
    owner, repo = parts[-2], parts[-1]
    if not (_SLUG_PART_RE.fullmatch(owner) and _SLUG_PART_RE.fullmatch(repo)):
        return ""
    return f"{owner}/{repo}"


def _ini_sections(text: str) -> dict[str, dict[str, str]]:
    """Minimal INI reader for ``.git/config`` (stdlib only).

    Section names keep their quoting as written (``remote "origin"``) so the
    caller can match the sub-section verbatim; keys are lower-cased.
    """
    sections: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            current = sections.setdefault(stripped[1:-1].strip(), {})
            continue
        if current is not None and "=" in stripped:
            key, _, value = stripped.partition("=")
            current[key.strip().lower()] = value.strip()
    return sections


def _parse_gitmodules(text: str) -> list[tuple[str, str]]:
    """``(path, url)`` pairs of a ``.gitmodules`` body (via the INI reader)."""
    pairs: list[tuple[str, str]] = []
    for section, values in _ini_sections(text).items():
        if _GITMODULE_SECTION_RE.match(f"[{section}]"):
            pairs.append((values.get("path", ""), values.get("url", "")))
    return [(path, url) for path, url in pairs if path or url]


def _git_remote_url(checkout_root: Path, remote: str = "origin") -> str:
    """URL of *remote* from the checkout's git config, or ``""``.

    A submodule checkout has a ``.git`` *file* holding a ``gitdir:`` pointer
    into the superproject's ``.git/modules/<name>``; the config that carries
    the submodule's own remote lives there. Unreadable/missing → ``""``.
    """
    marker = Path(checkout_root) / ".git"
    git_dir: Path | None = None
    try:
        if marker.is_dir():
            git_dir = marker
        elif marker.is_file():
            match = _GITDIR_POINTER_RE.match(
                marker.read_text(encoding="utf-8").strip())
            if match:
                pointer = match.group(1).strip()
                git_dir = (Path(checkout_root) / pointer).resolve()
    except (OSError, UnicodeDecodeError):
        return ""
    if git_dir is None:
        return ""
    config_paths = [git_dir / "config"]
    # Worktree checkouts keep remotes in the common git dir (commondir file).
    try:
        commondir = (git_dir / "commondir").read_text(encoding="utf-8").strip()
        if commondir:
            config_paths.append((git_dir / commondir).resolve() / "config")
    except (OSError, UnicodeDecodeError):
        pass
    for config_path in config_paths:
        try:
            config_text = config_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for section, values in _ini_sections(config_text).items():
            match = _GIT_REMOTE_SECTION_RE.match(f"[{section}]")
            if match and match.group(1) == remote:
                return values.get("url", "")
    return ""


def derive_agent_meta_repo(
    agent_meta_root: Path,
    project_root: Path | None = None,
    rel_path: str = "",
) -> str:
    """Derive the ``owner/repo`` slug of the agent-meta upstream, or ``""``.

    Sources, in order:

    1. ``<project_root>/.gitmodules`` — the submodule whose ``path`` matches
       the embedded checkout (*rel_path*, e.g. ``.agent-meta``), otherwise the
       single submodule whose URL names agent-meta.
    2. the agent-meta checkout's own git remote ``origin`` (self-hosting:
       ``<root>/.git/config``; embedded: the ``gitdir:`` pointer target).

    Returns ``""`` when neither source yields a slug: the caller reports the
    miss instead of emitting a guessed/forked repository. An explicit
    ``variables.AGENT_META_REPO`` entry always wins upstream of this helper.
    """
    want_path = (rel_path or "").strip().strip("/")
    gitmodules = (Path(project_root) / ".gitmodules") if project_root else None
    if gitmodules is not None and gitmodules.is_file():
        try:
            pairs = _parse_gitmodules(gitmodules.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            pairs = []
        if want_path:
            for path, url in pairs:
                if path.strip().strip("/") == want_path:
                    slug = parse_repo_slug(url)
                    if slug:
                        return slug
        named = [parse_repo_slug(url) for _path, url in pairs
                 if "agent-meta" in str(url)]
        named = [slug for slug in named if slug]
        if len(named) == 1:
            return named[0]
    return parse_repo_slug(_git_remote_url(Path(agent_meta_root)))
