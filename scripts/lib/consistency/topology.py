"""Consistency checks for the resolved orchestrator topology (IC-5).

SPEC-orchestrator-topology-2026-11-03 (issue #1077), P2.

The sync resolves a position per provider (``lib.topology.resolve_topology``)
and emits/gates on that single value. This module reports the conditions the
render cannot express as a diff:

``orchestrator-topology.degraded``
    A declared value was really degraded (``degraded_from is not None``).
    An unchanged ``UNVERIFIED => no`` cell of an undeclared project is not a
    degradation and stays silent (D9, AC-16).

``orchestrator-topology.hybrid-unverified``
    ``hybrid`` was declared while its capability cell is ``UNVERIFIED``.

``orchestrator-topology.main-chat-supersedes``
    Cross-scope dominance: the project declares a topology and a provider
    override selects ``main-chat``. The validator only rejects the SAME scope;
    this is the loud cross-scope WARNING (AC-7).

``orchestrator-topology.gate-inactive``
    The runtime gate would be wanted, but the effective topology is not
    ``primary`` — the entry point (and therefore the deny) is deliberately not
    written (AC-20).

``orchestrator-topology.default-agent-conflict``
    A user-owned ``default_agent`` names the orchestrator role while the
    effective topology is not ``primary``. The value is never auto-deleted;
    the finding names the action (AC-14).

``orchestrator-topology.main-chat-derived-primary`` (WARNING)
    ``mode: main-chat`` with an undeclared topology that the resolver derives
    to ``primary``: the role is never emitted, so the derived position is
    inert. Only the derivation is reported — a *declared* topology next to
    ``main-chat`` stays the hard validator's error (D-Q1, AC-1/AC-2).

``orchestrator-topology.strict-primary-entry-mismatch`` (WARNING)
    ``mode: strict`` with an effective topology of ``primary`` while the
    committed ``default_agent`` is absent or names another role: the session
    does not start in the role the strict gate requires. Only this static part
    is checkable at sync time — the session form is a user decision (D-Q2,
    AC-4). Read-only: no state record, no rollback.

``orchestrator-topology.singleton-redundant`` (INFO, P3)
    ``orchestrator.singleton`` is present while ``max-instances`` is 1. Valid
    but redundant — the count is already the default (AC-8).

``orchestrator-topology.instances-clamped`` (WARNING, P3)
    ``max-instances > 1`` was requested but the provider capability
    (``orchestrator_instances.multiple`` / ``topology_verified_state.multiple``)
    or a cross-scope ``primary`` override clamps the effective count to 1
    (AC-9). This is G1's ``(1, reason)`` surfaced loudly.

``orchestrator-topology.subagent-unsupported`` (WARNING)
    The capability cell marks the resolved position unsupported (or a
    ``subagent`` fail-safe is declared): the orchestrator degrades to
    prose-only, named after the ``topology_degrade`` mechanism when one is
    declared.

``orchestrator-topology.primary-prose-only`` (WARNING)
    Effective ``primary`` without an explicit ``primary-role`` and without a
    ``VERIFIED-RUNTIME`` cell: the position exists only as prose, no primary
    setting is emitted.

Contract: no writes, no ``sys.exit``, only :class:`Finding` objects. Each
check ID is emitted at most once per provider and run; different IDs may fire
for the same provider in the same run. The checker never raises: malformed
input degrades to the findings collected so far, and an internal checker error
is reported as one ``orchestrator-topology.check-error`` ERROR finding
(fail-closed) instead of silently returning a partial result.

``unresolved-global-flags`` remains deferred (it needs provider-less render
provenance) and is deliberately not implemented in the checker.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..topology import (
    DEFAULT_MAX_INSTANCES,
    VALID_TOPOLOGIES,
    resolve_orchestrator_instances,
    resolve_topology,
    topology_explicit,
)
from .report import Finding, Severity

_PROJECT_CONFIG = ".meta-config/project.yaml"

# Stable check IDs (IC-5).
CHECK_DEGRADED = "orchestrator-topology.degraded"
CHECK_SUBAGENT_UNSUPPORTED = "orchestrator-topology.subagent-unsupported"
CHECK_HYBRID_UNVERIFIED = "orchestrator-topology.hybrid-unverified"
CHECK_MAIN_CHAT_SUPERSEDES = "orchestrator-topology.main-chat-supersedes"
CHECK_MAIN_CHAT_DERIVED_PRIMARY = "orchestrator-topology.main-chat-derived-primary"
CHECK_STRICT_PRIMARY_ENTRY_MISMATCH = (
    "orchestrator-topology.strict-primary-entry-mismatch"
)
CHECK_GATE_INACTIVE = "orchestrator-topology.gate-inactive"
CHECK_DEFAULT_AGENT_CONFLICT = "orchestrator-topology.default-agent-conflict"
CHECK_SINGLETON_REDUNDANT = "orchestrator-topology.singleton-redundant"
CHECK_INSTANCES_CLAMPED = "orchestrator-topology.instances-clamped"
CHECK_PRIMARY_PROSE_ONLY = "orchestrator-topology.primary-prose-only"
#: Internal checker failure: fail-closed, never a silent partial result.
CHECK_CHECK_ERROR = "orchestrator-topology.check-error"


def _orchestrator_block(config: dict) -> dict:
    block = config.get("orchestrator") if isinstance(config, dict) else None
    return block if isinstance(block, dict) else {}


def _provider_override(orch: dict, provider: str) -> dict | None:
    overrides = orch.get("provider-overrides")
    if not isinstance(overrides, dict):
        return None
    override = overrides.get(provider)
    return override if isinstance(override, dict) else None


def _main_chat_override(override: dict | None) -> bool:
    if not isinstance(override, dict):
        return False
    mode = override.get("mode")
    return isinstance(mode, str) and mode.strip().lower() == "main-chat"


def _gate_wanted(orch: dict, provider: str, pc: dict, caps: dict, agent_meta_root: Path) -> bool:
    """Whether the runtime gate would be requested for *provider*.

    Mirrors ``isolation._opencode_runtime_gate_entries``: tier ``permission``
    AND strict effectively active. Data-driven — no provider-name branch.
    """
    from ..providers import provider_runtime_gate_tier
    from .orchestrator_strict import _resolve_effective_strict

    if provider_runtime_gate_tier(pc, caps) != "permission":
        return False
    return _resolve_effective_strict(orch, provider, agent_meta_root)


def _settings_path(pc: dict) -> str | None:
    """The managed gate document's project-relative path, or ``None``."""
    mcp_config = pc.get("mcp-config")
    committed = mcp_config.get("committed-file") if isinstance(mcp_config, dict) else None
    for candidate in (pc.get("settings_file"), committed):
        if isinstance(candidate, str) and candidate:
            return candidate
    return None


@dataclass(frozen=True)
class _GateDocument:
    """One committed gate document, read once and shared by both checks (B20).

    Attributes:
        exists: the configured settings document was found on disk.
        readable: it parsed into a JSON object (a dict).
        default_agent: its non-empty ``default_agent`` string, else ``None``.
    """

    exists: bool
    readable: bool
    default_agent: str | None


def _gate_document(
    settings_root: Path,
    pc: dict,
    cache: dict[str, _GateDocument] | None = None,
) -> _GateDocument | None:
    """The committed gate document of *pc*, or ``None`` without a settings path.

    Both topology checks judge the same document; *cache* (keyed by the
    project-relative settings path) keeps that to a single read per run (B20).
    """
    rel = _settings_path(pc)
    if rel is None:
        return None
    if cache is not None and rel in cache:
        return cache[rel]

    from ..io import read_json_lenient

    path = settings_root / rel
    document = _GateDocument(False, False, None)
    if path.is_file():
        parsed = read_json_lenient(path)
        if isinstance(parsed, dict):
            current = parsed.get("default_agent")
            value = current if isinstance(current, str) and current else None
            document = _GateDocument(True, True, value)
        else:
            document = _GateDocument(True, False, None)
    if cache is not None:
        cache[rel] = document
    return document


def _user_owned_default_agent(
    settings_root: Path,
    provider_config: dict,
    provider: str,
    pc: dict,
    effective: str,
    *,
    documents: dict[str, _GateDocument] | None = None,
) -> str | None:
    """The user-owned ``default_agent`` that conflicts with *effective*, else None.

    User-owned means: the key names the provider's orchestrator role (``primary-
    role``) and no ``default-agent`` state record claims the same value. A
    still-managed value is rolled back by the sync, so it is not a conflict.
    """
    if effective == "primary":
        return None

    from ..isolation import managed_default_agent, owns_gate_surface
    from ..providers import explicit_primary_role

    if not owns_gate_surface(provider_config, provider):
        return None
    role = explicit_primary_role(provider_config, provider)
    if role is None:
        return None
    document = _gate_document(settings_root, pc, documents)
    if document is None or not document.readable:
        return None
    current = document.default_agent
    if current is None or current != role:
        return None
    return None if managed_default_agent(settings_root) == current else current


def _strict_primary_entry_mismatch(
    settings_root: Path,
    provider_config: dict,
    provider: str,
    pc: dict,
    *,
    mode: str,
    effective: str,
    documents: dict[str, _GateDocument] | None = None,
) -> str | None:
    """The committed ``default_agent`` that misses the strict gate's entry point.

    Returns ``"<absent>"`` when the gate document is missing or carries no
    ``default_agent``, the foreign value when it names a role other than the
    provider's ``primary-role`` (fallback ``orchestrator``), and ``None`` when
    the position, the surface or a matching value makes the check inapplicable.

    Read-only and stateless on purpose: unlike :func:`_user_owned_default_agent`
    this never consults the ``default-agent`` state record and never reasons
    about rollback — it only judges the committed document (D-Q2, G6).
    """
    if mode != "strict" or effective != "primary":
        return None

    from ..isolation import owns_gate_surface
    from ..providers import explicit_primary_role

    if not owns_gate_surface(provider_config, provider):
        return None
    expected = explicit_primary_role(provider_config, provider) or "orchestrator"
    document = _gate_document(settings_root, pc, documents)
    if document is None:
        return None
    if not document.exists:
        return "<absent>"
    if not document.readable:
        return None
    current = document.default_agent
    if current is None:
        return "<absent>"
    return None if current == expected else current


def _append_once(
    findings: list,
    seen: set,
    check: str,
    file: str,
    message: str,
    suggestion: str,
    severity: Severity = Severity.WARNING,
) -> None:
    """Append at most one finding per (check ID, provider) and run."""
    if check in seen:
        return
    seen.add(check)
    findings.append(Finding(
        severity=severity,
        check=check,
        file=file,
        message=message,
        suggestion=suggestion,
    ))


def _degrade_mechanism(capabilities: dict, axis: str) -> str | None:
    """Non-topology ``topology_degrade[axis]`` value (e.g. sequential-text)."""
    degrade = capabilities.get("topology_degrade")
    value = degrade.get(axis) if isinstance(degrade, dict) else None
    if isinstance(value, str) and value and value not in VALID_TOPOLOGIES:
        return value
    return None


def _subagent_fail_safe_unsupported(resolution, capabilities: dict) -> bool:
    """Fail-safe on unsupported ``subagent``; real degradations stay with DEGRADED."""
    if resolution.effective != "subagent" or resolution.degraded_from is not None:
        return False
    support = capabilities.get("topology_support")
    return (
        isinstance(support, dict)
        and support.get("subagent") is False
        and _degrade_mechanism(capabilities, "subagent") is not None
    )


def _primary_prose_only(resolution, pc: dict, provider: str, caps: dict) -> bool:
    """Effective ``primary`` without an entry mechanism / runtime proof."""
    if resolution.effective != "primary":
        return False
    from ..providers import explicit_primary_role

    if explicit_primary_role(pc, provider) is not None:
        return False
    verified = caps.get("topology_verified_state")
    state = verified.get("primary") if isinstance(verified, dict) else None
    return state != "VERIFIED-RUNTIME"


def check_orchestrator_topology(
    agent_meta_root: Path,
    project_config: dict,
    *,
    provider_config: dict | None = None,
    capabilities: dict | None = None,
    providers: list | None = None,
    active_set=None,
    project_root: Path | None = None,
) -> list:
    """Read-only WARNING findings for the resolved orchestrator topology.

    Args:
        agent_meta_root: Framework checkout that holds ``config/``.
        project_config: Loaded ``.meta-config/project.yaml`` mapping.
        provider_config: Pre-loaded ``ai-providers.yaml`` mapping. Loaded when
            omitted.
        capabilities: Pre-loaded ``provider-capabilities.yaml`` mapping.
            Loaded when omitted.
        providers: Pre-resolved active providers. Resolved from *config* when
            omitted.
        active_set: The per-run ActiveSet (or any object exposing ``roles``).
            Computed from *project_config* when omitted.
        project_root: Project tree that holds the provider settings documents.
            Defaults to *agent_meta_root* (self-hosting layout).

    Returns:
        WARNING/INFO findings, plus one ERROR
        ``orchestrator-topology.check-error`` finding if the checker itself
        fails; never raises.
    """
    settings_root = Path(project_root) if project_root is not None else agent_meta_root
    findings: list = []
    try:
        config = project_config if isinstance(project_config, dict) else {}
        orch = _orchestrator_block(config)

        if provider_config is None:
            from ..providers import load_providers_config

            provider_config = load_providers_config(agent_meta_root, config)
        if not isinstance(provider_config, dict):
            provider_config = {}
        if capabilities is None:
            from ..providers import load_provider_capabilities

            capabilities = load_provider_capabilities(agent_meta_root)
        if not isinstance(capabilities, dict):
            capabilities = {}
        if providers is None:
            from ..providers import resolve_providers

            providers = resolve_providers(config, provider_config)
        if active_set is None:
            from ..active_set import compute_active_set

            active_set = compute_active_set(
                config, agent_meta_root, agent_meta_root, warn_sink=[]
            )

        from ..providers import explicit_primary_role
        from ..variables import _resolve_orch_mode

        project_topology = orch.get("topology")
        documents: dict[str, _GateDocument] = {}
        for provider in providers:
            pc = provider_config.get(provider)
            pc = pc if isinstance(pc, dict) else {}
            caps = capabilities.get(provider)
            caps = caps if isinstance(caps, dict) else {}
            override = _provider_override(orch, provider)
            mode = _resolve_orch_mode(orch, override, validate=False)
            resolution = resolve_topology(
                config,
                provider,
                provider_config=provider_config,
                capabilities=caps,
                mode=mode,
                active_set=active_set,
                validate=False,
            )
            seen: set = set()

            # D-Q1 (AC-1/AC-2): ``main-chat`` makes the main chat the
            # orchestrator; the role is not emitted. A *derived* primary is
            # therefore inert — a dangling pointer the user never wrote. A
            # declared topology next to ``main-chat`` stays the hard
            # validator's error (config.py), not a second WARNING here.
            if (
                mode == "main-chat"
                and not topology_explicit(config, provider)
                and resolution.effective == "primary"
            ):
                _append_once(
                    findings,
                    seen,
                    CHECK_MAIN_CHAT_DERIVED_PRIMARY,
                    _PROJECT_CONFIG,
                    f"orchestrator.mode is 'main-chat' for provider "
                    f"'{provider}', but the unset orchestrator.topology derives "
                    f"'primary' (providers.{provider}.primary-role names the "
                    "role and it is in the active set). In main-chat the role "
                    "is not emitted, so the derived position is inert. Remedy: "
                    f"declare orchestrator.provider-overrides.{provider}."
                    "topology: subagent (legal next to mode: main-chat), or "
                    "remove the derivation source. Declaring "
                    "orchestrator.topology at project scope next to mode: "
                    "main-chat is an ERROR, not a remedy.",
                    f"Declare orchestrator.provider-overrides.{provider}."
                    "topology: subagent, or remove the derivation source "
                    f"(providers.{provider}.primary-role / its active-set "
                    "membership).",
                    severity=Severity.WARNING,
                )

            # P3 multiplicity axis (AC-8/AC-9). ``validate=False`` never
            # raises: a same-scope contradiction returned by the hard
            # validator as a clamp is reported here, not re-raised.
            instance_count, clamp_reason = resolve_orchestrator_instances(
                config,
                provider,
                resolution,
                capabilities=caps,
                validate=False,
            )
            if (
                "singleton" in orch
                and instance_count == DEFAULT_MAX_INSTANCES
                and clamp_reason is None
            ):
                _append_once(
                    findings,
                    seen,
                    CHECK_SINGLETON_REDUNDANT,
                    _PROJECT_CONFIG,
                    f"orchestrator.singleton is declared for provider "
                    f"'{provider}' while max-instances is 1; the alias is "
                    "redundant (max-instances: 1 is the default).",
                    "Remove orchestrator.singleton; max-instances: 1 already "
                    "expresses the same intent.",
                    severity=Severity.INFO,
                )
            if clamp_reason is not None:
                _append_once(
                    findings,
                    seen,
                    CHECK_INSTANCES_CLAMPED,
                    _PROJECT_CONFIG,
                    f"orchestrator instances for provider '{provider}' are "
                    f"clamped to {instance_count}: {clamp_reason}.",
                    "Raise the provider capability with recorded evidence, or "
                    "set max-instances: 1 for this scope.",
                )

            if resolution.degraded_from is not None:
                _append_once(
                    findings,
                    seen,
                    CHECK_DEGRADED,
                    _PROJECT_CONFIG,
                    f"orchestrator topology for provider '{provider}' was declared "
                    f"as '{resolution.degraded_from}' but resolves to "
                    f"'{resolution.effective}'"
                    + (
                        f" ({resolution.degradation_reason})"
                        if resolution.degradation_reason
                        else ""
                    )
                    + ".",
                    "The capability cell cannot support the declared position; "
                    "the sync uses the fail-safe/degrade value. Accept it, or "
                    "upgrade the provider capability with recorded evidence.",
                )

            support = caps.get("topology_support")
            if (
                (
                    resolution.declared is not None
                    and resolution.degraded_from is None
                    and isinstance(support, dict)
                    and support.get(resolution.effective) is False
                )
                or _subagent_fail_safe_unsupported(resolution, caps)
            ):
                # One check ID/message for declared + derived fail-safe (O5).
                mechanism = _degrade_mechanism(caps, "subagent") or "prose-only"
                _append_once(
                    findings, seen, CHECK_SUBAGENT_UNSUPPORTED, _PROJECT_CONFIG,
                    f"provider '{provider}' subagent unsupported → {mechanism} "
                    "degradation; the orchestrator runs as prose only.",
                    "Accept the prose-only orchestrator, or use a provider "
                    "whose capability cell supports this position.",
                )

            verified = caps.get("topology_verified_state")
            verified = verified if isinstance(verified, dict) else {}
            if resolution.declared == "hybrid" and verified.get("hybrid") == "UNVERIFIED":
                _append_once(
                    findings,
                    seen,
                    CHECK_HYBRID_UNVERIFIED,
                    _PROJECT_CONFIG,
                    f"orchestrator topology 'hybrid' is declared for provider "
                    f"'{provider}' while topology_verified_state.hybrid is "
                    "UNVERIFIED; it resolves to "
                    f"'{resolution.effective}'.",
                    "Treat 'hybrid' as designed-but-not-shipped until a recorded "
                    "probe upgrades the cell, or declare 'primary'/'subagent'.",
                )

            if (
                project_topology is not None
                and _main_chat_override(override)
                and override.get("topology") is None
            ):
                _append_once(
                    findings,
                    seen,
                    CHECK_MAIN_CHAT_SUPERSEDES,
                    _PROJECT_CONFIG,
                    f"orchestrator.topology is set at project scope, but "
                    f"provider-overrides.{provider}.mode is 'main-chat'; the "
                    "provider-scoped mode wins and the topology is inert for "
                    f"provider '{provider}'.",
                    f"Remove provider-overrides.{provider}.mode: main-chat to "
                    "honour the topology, or move the topology into that provider "
                    "override and remove the project key.",
                )

            role = explicit_primary_role(provider_config, provider)
            if _primary_prose_only(resolution, provider_config, provider, caps):
                _append_once(
                    findings, seen, CHECK_PRIMARY_PROSE_ONLY, _PROJECT_CONFIG,
                    f"orchestrator topology 'primary' for provider '{provider}' "
                    "is prose-only: no primary-role and no runtime evidence; "
                    "no primary setting is emitted.",
                    "Keep it prose until a verified probe exists; do not set a "
                    "primary-role mechanically.",
                )
            gate_role_emitted = False
            if role is not None:
                from ..active_set import role_emitted_for_provider

                gate_role_emitted = role_emitted_for_provider(
                    role, active_set, config, provider
                )
            if (
                resolution.effective != "primary"
                and gate_role_emitted
                and _gate_wanted(orch, provider, pc, caps, agent_meta_root)
            ):
                _append_once(
                    findings,
                    seen,
                    CHECK_GATE_INACTIVE,
                    _PROJECT_CONFIG,
                    f"runtime gate is wanted for provider '{provider}', but the "
                    f"effective orchestrator topology is '{resolution.effective}', "
                    "so no default_agent/entry point is written and the deny is "
                    "deliberately withheld.",
                    "Set orchestrator.topology: primary to activate the gate, or "
                    "disable the runtime gate for this provider via "
                    "orchestrator.provider-overrides.",
                )

            conflict = _user_owned_default_agent(
                settings_root, provider_config, provider, pc, resolution.effective,
                documents=documents,
            )
            if conflict is not None:
                settings = _settings_path(pc) or _PROJECT_CONFIG
                _append_once(
                    findings,
                    seen,
                    CHECK_DEFAULT_AGENT_CONFLICT,
                    settings,
                    f"default_agent '{conflict}' names the orchestrator role, but "
                    f"the effective orchestrator topology for provider "
                    f"'{provider}' is '{resolution.effective}'.",
                    "The user value is left untouched (no auto-delete); remove "
                    "the key or set orchestrator.topology: primary.",
                )

            # D-Q2 (AC-4): ``strict`` + effective ``primary`` only enforces
            # anything when the session actually starts in the orchestrator.
            # The sync cannot see the session form, but it can see whether the
            # committed entry point exists and points at that role.
            entry_mismatch = _strict_primary_entry_mismatch(
                settings_root,
                provider_config,
                provider,
                pc,
                mode=mode,
                effective=resolution.effective,
                documents=documents,
            )
            if entry_mismatch is not None:
                expected_role = (
                    explicit_primary_role(provider_config, provider) or "orchestrator"
                )
                _append_once(
                    findings,
                    seen,
                    CHECK_STRICT_PRIMARY_ENTRY_MISMATCH,
                    _settings_path(pc) or _PROJECT_CONFIG,
                    "orchestrator.mode is 'strict' and the effective "
                    f"orchestrator topology for provider '{provider}' is "
                    f"'primary', but default_agent is '{entry_mismatch}' — the "
                    "session does not start in the role that the strict gate "
                    f"requires. Set default_agent to '{expected_role}', or run "
                    "with orchestrator.mode: main-chat, or set "
                    "orchestrator.topology: subagent for this provider.",
                    f"Set default_agent to '{expected_role}', or run with "
                    "orchestrator.mode: main-chat, or set orchestrator.topology: "
                    "subagent for this provider.",
                )
    except Exception as exc:  # noqa: BLE001 - never raise, never hide a failure
        # Fail closed: a checker error must not look like a clean/partial run.
        findings.append(Finding(
            Severity.ERROR,
            CHECK_CHECK_ERROR,
            _PROJECT_CONFIG,
            f"orchestrator topology check aborted by "
            f"{type(exc).__name__}: {exc}",
            "Inspect scripts/lib/consistency/topology.py and the orchestrator "
            "configuration in .meta-config/project.yaml.",
        ))
        return findings

    return findings
