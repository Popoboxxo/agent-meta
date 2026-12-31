"""Runtime-gate seam: canonical tier vocabulary for provider gate enforcement.

The CRITICAL GATE ("MAIN CHAT darf nicht selbst editieren. ALLES ->
``orchestrator``. Keine Ausnahmen.") is only as strong as the provider runtime
that backs it. This module owns the canonical vocabulary that names **how** a
provider enforces the gate, so every consumer (resolver, rendering, consistency)
speaks the same four tiers:

``hook``
    Verified PreToolUse hook contract (the provider mirrors the framework hook
    scripts and the runtime blocks the tool call).
``plugin``
    Verified native plugin runtime (Phase 1, capability-gated). The P6
    real-repo verification passed on 2026-12-16 (opencode v2.5.1, P1-P7), so
    the generated artifact now ships ``MODE=enforce`` + ``STRICT=true``.
``permission``
    Native permission layer blocks Main-Chat writes. **Partial**: the block
    carries no delegation provenance (a delegated child session is not
    distinguishable from the Main Chat).
``advisory``
    Prompt adherence only — no runtime enforcement. This is the fail-safe
    default for a provider without a resolved, stronger tier.

Seam boundary (IC-03): this module owns the tier vocabulary and the weak->strong
fold. The tier *resolver* (`provider_runtime_gate_tier`) lives in
``providers.py`` next to the other capability resolvers, so there is exactly one
source of truth. Phase 1 (IC-08) adds the capability-gated plugin generator
below; it ships ``observe`` only and never blocks a tool call.

This module also owns the weak→strong ordering ``RUNTIME_GATE_TIER_RANK`` and
``weakest_runtime_gate_tier``, which folds several tiers to the weakest one.
That fold is the shared-context-file guarantee: a context file rendered for
several providers is only as strong as its weakest reader, so every sharer
must render the same (weakest) gate bundle.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Set, Tuple

from .io import load_yaml_file, safe_path, write_checked
from .log import SyncLog

#: Canonical gate tiers, ordered strongest first. Consumers must treat any
#: value outside this tuple as an unknown tier and fail safe to ``advisory``.
RUNTIME_GATE_TIERS: Tuple[str, ...] = ("hook", "plugin", "permission", "advisory")

#: Explicit weak -> strong order for the weakest-tier resolution of a shared
#: context file (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-01). ``RUNTIME_GATE_TIERS``
#: keeps its historic strong -> weak order and is intentionally NOT reordered.
RUNTIME_GATE_TIER_RANK: Mapping[str, int] = {
    "advisory": 0,
    "permission": 1,
    "plugin": 2,
    "hook": 3,
}

_ADVISORY_TIER = "advisory"


def weakest_runtime_gate_tier(tiers: Iterable[str]) -> str:
    """Return the minimum tier by ``RUNTIME_GATE_TIER_RANK`` (weak -> strong).

    A context file shared by several providers is only as strong as its weakest
    reader, so the effective gate tier is the minimum over all provided tiers.
    Unknown names are ignored for the minimum but do not raise; ``None``, an
    empty iterable or a non-iterable input yields ``"advisory"`` (the weakest
    assumed tier — fail-safe). A bare tier-name string is treated as a single
    tier (``"hook"`` -> ``"hook"``), never iterated character by character.
    This function never raises.
    """
    if isinstance(tiers, str):
        tiers = (tiers,)
    try:
        known = [t for t in tiers if t in RUNTIME_GATE_TIER_RANK]
    except TypeError:
        return _ADVISORY_TIER
    if not known:
        return _ADVISORY_TIER
    return min(known, key=RUNTIME_GATE_TIER_RANK.__getitem__)


# --- Phase 1 plugin generator (IC-08) -------------------------------------
#
# Capability-gated native gate artifact. It maps a provider's declared
# ``plugin_protocol`` (a config key, never a provider name) to a template and
# deploys it into the provider's ``plugin_dir``. Since the P6 real-repo
# verification passed (2026-12-16, opencode v2.5.1, P1-P7 all green, #1256) the
# artifact bakes ``MODE=enforce`` and ``STRICT=true``: the permission hook
# decides by agent provenance and blocks via ``effect``/``message``. The
# ``observe`` mode remains renderable for tests/legacy runs.

PLUGIN_TEMPLATE_BY_PROTOCOL: Dict[str, str] = {
    "opencode-plugin-js": "templates/plugins/runtime-gate.opencode-plugin.js.tmpl",
    # v2 reads the default export as an object with ``id``/``setup(ctx)`` and
    # registers hooks via ``ctx.tool.hook(…)``; the v1 factory is ignored
    # (SPEC-OPENCODE-V2-SUPPORT-2026-10-22 §3.6; spike Q4). Activation is
    # justified by the reproducible Q3 probe in
    # ``docs/spikes/2026-10-22-issue-1007-opencode-v2-plugin-api-spike.md``
    # (``VERDICT-C3: GO``; Lauf 17 shows the hook firing in a subagent session
    # with a distinguishable parent/child ``sessionID``).
    "opencode-plugin-v2-js": (
        "templates/plugins/runtime-gate.opencode-v2-plugin.js.tmpl"
    ),
}

PLUGIN_STEM = "agent-meta-runtime-gate"

MANAGED_INDEX_NAME = ".agent-meta-managed"

#: Canonical plugin modes. ``PLUGIN_MODE_OBSERVE`` stays as the explicit test
#: variant; ``PLUGIN_MODE_ENFORCE`` is the shipped default since P6 (2026-12-16).
PLUGIN_MODE_OBSERVE = "observe"
PLUGIN_MODE_ENFORCE = "enforce"


def runtime_gate_plugin_relpath(pc: Optional[dict]) -> Optional[str]:
    """Return ``plugin_dir/<PLUGIN_STEM><plugin_ext>`` or ``None``.

    ``None`` when ``has_plugins`` is falsy or ``plugin_dir``/``plugin_ext`` is
    missing. Provider-agnostic — only config keys are read, never a provider
    name at this seam. Never raises.
    """
    if not isinstance(pc, dict) or not pc.get("has_plugins", False):
        return None
    plugin_dir = pc.get("plugin_dir")
    plugin_ext = pc.get("plugin_ext")
    if not plugin_dir or not plugin_ext:
        return None
    return f"{str(plugin_dir).rstrip('/')}/{PLUGIN_STEM}{plugin_ext}"


def _baked_plugin_mode() -> str:
    """Return the plugin mode baked into the generated artifact.

    Always ``enforce`` since the P6 real-repo verification passed on
    2026-12-16 (opencode v2.5.1, P1-P7 all green, #1256). The same PR flips
    ``STRICT`` to ``true``.

    The ``runtime-gate.plugin-mode`` project-config key stays declarative: it
    feeds the ``GATE_*`` bundle (``providers.py``, default ``enforce``) but does
    NOT override the baked artifact — an explicit ``observe`` still renders
    ``MODE = "enforce"``.
    """
    return PLUGIN_MODE_ENFORCE


def _plugin_roles_by_addressability(
    agent_meta_root: Path, addressability: str
) -> List[str]:
    """Return role names whose ``routing.addressability`` equals *addressability*.

    Shared data reader for the two provenance lists baked into the plugin:
    ``excluded`` yields the dispatcher/entry roles (``orchestrator``), the
    complement yields the delegated worker roles. Provider-agnostic and
    fail-safe: a missing/malformed registry or routing entry is skipped, never
    raises. A malformed entry can therefore only shrink a list, never widen an
    exemption.
    """
    data = load_yaml_file(
        agent_meta_root / "config" / "role-defaults.yaml",
        on_error="default",
        default={},
    )
    roles = data.get("roles") if isinstance(data, dict) else None
    if not isinstance(roles, dict):
        return []
    names: List[str] = []
    for name, entry in roles.items():
        routing = entry.get("routing") if isinstance(entry, dict) else None
        if not isinstance(routing, dict):
            continue
        if routing.get("addressability") == addressability:
            names.append(str(name))
    return sorted(names)


def _plugin_agent_allowlist(
    agent_meta_root: Path,
    active_roles: Optional[Iterable[str]] = None,
) -> List[str]:
    """Return the delegated role names of this project baked into the artifact.

    The allowlist is the framework's registered role inventory
    (``config/role-defaults.yaml``) intersected with *active_roles* (the
    project's active roles from the per-sync ActiveSet), minus every role whose
    ``routing.addressability`` is ``"excluded"``: an excluded role is an entry
    point, not a delegated role, so allowlisting it would exempt the Main Chat
    from the enforce path. When *active_roles* is ``None`` the full delegated
    framework inventory is returned (direct helper use without project scope).
    Provider-agnostic and fail-closed: a missing or malformed registry yields
    ``[]``, and a role entry with missing or malformed routing data is treated
    as NOT delegated (excluded) rather than allowlisted. Never raises.
    """
    excluded = set(_plugin_roles_by_addressability(agent_meta_root, "excluded"))
    data = load_yaml_file(
        agent_meta_root / "config" / "role-defaults.yaml",
        on_error="default",
        default={},
    )
    roles = data.get("roles") if isinstance(data, dict) else None
    if not isinstance(roles, dict):
        return []
    active: Optional[Set[str]]
    if active_roles is None:
        active = None
    else:
        try:
            active = {str(role) for role in active_roles}
        except TypeError:
            active = set()
    allowed: List[str] = []
    for name, entry in roles.items():
        routing = entry.get("routing") if isinstance(entry, dict) else None
        if not isinstance(routing, dict):
            # No usable routing data -> cannot prove it is delegated: exclude.
            continue
        if str(name) in excluded:
            continue
        if active is not None and str(name) not in active:
            continue
        allowed.append(str(name))
    return sorted(allowed)


def _plugin_dispatcher_roles(agent_meta_root: Path) -> List[str]:
    """Return the entry-point/dispatcher role names (addressability excluded).

    Issue #1713: the runtime guard must distinguish the orchestrator (allowed
    to spawn workers) from the Main Chat / built-in primary agent (must route
    through the orchestrator first). The role registry already declares that
    boundary via ``routing.addressability: excluded``; baking it keeps the
    plugin data-driven and provider-agnostic.
    """
    return _plugin_roles_by_addressability(agent_meta_root, "excluded")


#: Direct worker spawns the Main Chat may still perform under the strict route
#: guard (issue #1713). ``git`` is the documented #1172 merge path plus the
#: explicit single-git-request 1-step exception in ``use-orchestrator.md``.
#: Everything else must go through the dispatcher role.
MAIN_CHAT_DIRECT_DISPATCH_TARGETS: Tuple[str, ...] = ("git",)


def _plugin_enforce_orchestrator_routing(config: dict, provider: str) -> str:
    """Return ``"true"`` when the strict orchestrator route guard applies.

    Only ``orchestrator.mode: strict`` requires every dev task to route through
    the orchestrator; ``advisory`` explicitly allows direct dispatch/user
    overrides and ``main-chat`` makes the Main Chat the router itself. Uses the
    single mode resolver (``variables._resolve_orch_mode``) with the provider
    override, so no provider-name branch exists. Fail-safe to ``"true"``
    (strict) when the mode cannot be resolved: only the explicit ``advisory``
    and ``main-chat`` modes disable the guard, any unknown/invalid mode keeps
    it enabled.
    """
    from .variables import _resolve_orch_mode

    orch = config.get("orchestrator") if isinstance(config, dict) else None
    orch = orch if isinstance(orch, dict) else {}
    overrides = orch.get("provider-overrides")
    override = overrides.get(provider) if isinstance(overrides, dict) else None
    try:
        mode = _resolve_orch_mode(
            orch, override if isinstance(override, dict) else None, validate=False
        )
    except Exception:  # noqa: BLE001 - fail-safe to the strict route
        mode = "strict"
    return "false" if mode in ("advisory", "main-chat") else "true"


#: Opt-in hook registrations of the generated v2 runtime-gate plugin (issue
#: #1534): capability flag -> JS statements appended to ``setup``. Every
#: snippet is an OBSERVE-ONLY logger: it never mutates the event, never blocks
#: and never changes MODE/STRICT. Data only -- adding a documented hook is one
#: entry plus its capability key, never a provider-name branch.
_OPTIONAL_HOOK_SNIPPETS: Dict[str, str] = {
    "opencode-plugin-hook-execute-after": (
        '    await ctx.tool.hook("execute.after", async (event) => {\n'
        '      const status = event && typeof event.status === "string" ? event.status : "unknown";\n'
        '      console.debug(`${MARKER} observe hook=execute.after status=${status}`);\n'
        '    });\n'
    ),
    "opencode-plugin-hook-shell-create-before": (
        '    await ctx.shell.hook("create.before", async (event) => {\n'
        '      // First token only: a full command line can carry secrets.\n'
        '      const command = event && typeof event.command === "string" ? event.command.split(/\\s+/)[0] : "";\n'
        '      console.debug(`${MARKER} observe hook=shell.create.before command=${command}`);\n'
        '    });\n'
    ),
    "opencode-plugin-hook-session-compaction": (
        '    await ctx.session.hook("compaction", async () => {\n'
        '      console.debug(`${MARKER} observe hook=session.compaction`);\n'
        '    });\n'
    ),
    "opencode-plugin-hook-session-context": (
        '    await ctx.session.hook("context", async (event) => {\n'
        '      const count = event && Array.isArray(event.messages) ? event.messages.length : 0;\n'
        '      console.debug(`${MARKER} observe hook=session.context messages=${count}`);\n'
        '    });\n'
    ),
    "opencode-plugin-hook-session-prompt": (
        '    await ctx.session.hook("prompt", async (event) => {\n'
        '      const text = event && event.prompt && typeof event.prompt.text === "string" ? event.prompt.text : "";\n'
        '      // Length only: prompt text can carry secrets.\n'
        '      console.debug(`${MARKER} observe hook=session.prompt textLength=${text.length}`);\n'
        '    });\n'
    ),
}


def _render_plugin_template(
    template_text: str, mode: str, allowlist: List[str], strict: str = "true",
    optional_hooks: Optional[dict] = None,
    dispatcher_roles: Optional[List[str]] = None,
    enforce_orchestrator_routing: str = "false",
    direct_dispatch_targets: Optional[List[str]] = None,
) -> str:
    """Substitute the sync-time-baked constants into the plugin template.

    ``strict`` defaults to ``"true"`` (shipped since P6 passed 2026-12-16).
    The parameter exists so tests can render the observe/false variant without
    changing the baked default.

    ``optional_hooks`` is the provider's scoped capability record (as resolved
    by :func:`_scoped_capabilities` in :func:`sync_runtime_gate_plugins`; the
    full ``provider-capabilities.yaml`` registry is not scoped here). Every flag
    of :data:`_OPTIONAL_HOOK_SNIPPETS` that is a real bool ``true`` appends its
    observe-only hook registration; with no flag set the
    ``{{RUNTIME_GATE_PLUGIN_EXTRA_HOOKS}}`` placeholder is replaced by the
    empty string, so the rendered artifact is byte-identical to the
    pre-#1534 output.

    ``dispatcher_roles`` / ``enforce_orchestrator_routing`` /
    ``direct_dispatch_targets`` drive the issue-#1713 orchestrator-route guard.
    Their defaults preserve the legacy render for direct callers/tests; the
    writer always passes the resolved values.
    """
    # Lazy import: ``providers`` imports this module at its top, so a
    # module-level import would cycle.
    from .providers import provider_capability_flag_enabled

    extra_hooks = "".join(
        snippet
        for flag, snippet in _OPTIONAL_HOOK_SNIPPETS.items()
        if provider_capability_flag_enabled(optional_hooks, flag)
    )
    return (
        template_text.replace("{{RUNTIME_GATE_PLUGIN_MODE}}", mode)
        .replace("{{RUNTIME_GATE_PLUGIN_STRICT}}", strict)
        .replace("{{RUNTIME_GATE_PLUGIN_AGENT_ALLOWLIST}}", json.dumps(allowlist))
        .replace(
            "{{RUNTIME_GATE_PLUGIN_DISPATCHER_ROLES}}",
            json.dumps(list(dispatcher_roles or [])),
        )
        .replace(
            "{{RUNTIME_GATE_PLUGIN_ENFORCE_ROUTING}}",
            enforce_orchestrator_routing,
        )
        .replace(
            "{{RUNTIME_GATE_PLUGIN_DIRECT_DISPATCH_TARGETS}}",
            json.dumps(
                list(
                    MAIN_CHAT_DIRECT_DISPATCH_TARGETS
                    if direct_dispatch_targets is None
                    else direct_dispatch_targets
                )
            ),
        )
        .replace("{{RUNTIME_GATE_PLUGIN_EXTRA_HOOKS}}", extra_hooks)
    )


def _read_managed_index(path: Path) -> Set[str]:
    """Return the tracked filenames from a ``.agent-meta-managed`` index."""
    if not path.is_file():
        return set()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        # Fail soft: an unreadable index must not abort the sync. Worst case
        # every file in the directory counts as project-owned (never pruned).
        return set()
    return {
        line.strip()
        for line in text.splitlines()
        if line.strip()
    }


def _scoped_capabilities(capabilities: Optional[dict], provider: str) -> dict:
    """The per-provider capability record out of a registry or a single entry.

    Same tolerance as ``isolation._capabilities_for``: callers pass either the
    full ``provider-capabilities.yaml`` registry or one provider record.
    """
    if not isinstance(capabilities, dict):
        return {}
    scoped = capabilities.get(provider)
    if isinstance(scoped, dict):
        return scoped
    return capabilities


def _active_role_names(active_set) -> Optional[Set[str]]:
    """Return the role names of an ActiveSet (or a plain role iterable).

    ``None`` means no active-set information was supplied. A plain iterable is
    accepted like in ``topology.resolve_topology``, so tests can pass a
    ``frozenset`` without building a full ActiveSet.
    """
    if active_set is None:
        return None
    roles = getattr(active_set, "roles", active_set)
    if isinstance(roles, (str, bytes)):
        return set()
    try:
        return {str(role) for role in roles}
    except TypeError:
        return set()


def sync_runtime_gate_plugins(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: Optional[dict] = None,
    provider_capabilities: Optional[dict] = None,
    active_set=None,
) -> None:
    """Deploy the provider-native gate artifact, capability-gated (IC-08).

    Mirrors ``hook_plugins.sync_release_gates``' always-copy /
    ``.agent-meta-managed`` / never-touch-project-owned pattern for the gate
    plugin directory. The artifact is deployed only when
    ``provider_runtime_gate_supported(pc)`` is true (``has_plugins`` plus a
    verified ``plugin_protocol``). When the capability is off, the previously
    managed artifact is removed and project-owned files are left untouched.

    Since the P6 real-repo verification is green (2026-12-16, #1256) the
    artifact bakes ``MODE=enforce`` + ``STRICT=true``: the permission hook
    decides by agent provenance and blocks via ``effect``/``message``.

    Error paths (AC-18): an unsupported ``plugin_protocol`` or a missing
    template logs a warning and writes nothing — never silent, never a crash.
    ``dry_run`` never writes. Provider-agnostic: only config keys and the
    resolver are used, never a provider literal.

    ``provider_capabilities`` is the capability registry (or this provider's
    record). Its ``opencode-plugin-hook-*`` flags opt the generated v2 plugin
    into extra observe-only hook registrations (issue #1534); with none set the
    artifact is byte-identical to the pre-#1534 render.

    ``active_set`` scopes the baked ``AGENT_ALLOWLIST`` to the project's active
    roles (issue #1717). Without one the ActiveSet is computed from *config*
    and *project_root*; failures fail closed to an empty allowlist.
    """
    pc = (provider_config or {}).get(provider, {}) if isinstance(provider_config, dict) else {}
    if not isinstance(pc, dict):
        pc = {}

    plugin_dir_rel = pc.get("plugin_dir")
    if not plugin_dir_rel:
        # Capability declared but no directory to write into (IC-08): never
        # silent, but also nothing to deploy or roll back. A provider without
        # the capability stays a no-op.
        if pc.get("has_plugins", False):
            log.warning(
                f"runtime-gate plugin: {provider} declares has_plugins but no "
                "plugin_dir; nothing written"
            )
        return

    target_dir = project_root / str(plugin_dir_rel)
    managed_index_path = target_dir / MANAGED_INDEX_NAME
    previously_managed = _read_managed_index(managed_index_path)

    # Deferred import: ``providers`` imports this module at its top (for
    # ``weakest_runtime_gate_tier``), so a module-level import would cycle.
    from .providers import provider_runtime_gate_supported

    now_managed: Set[str] = set()
    prune_managed = False

    if provider_runtime_gate_supported(pc):
        relpath = runtime_gate_plugin_relpath(pc)
        if relpath is None:
            log.warning(
                f"runtime-gate plugin: {provider} declares has_plugins but no "
                "plugin_dir/plugin_ext; nothing written"
            )
        else:
            output_name = Path(relpath).name
            template_rel = PLUGIN_TEMPLATE_BY_PROTOCOL.get(pc.get("plugin_protocol"))
            template_path = agent_meta_root / template_rel if template_rel else None
            if template_path is None or not template_path.is_file():
                log.warning(
                    "runtime-gate plugin: no template for plugin_protocol "
                    f"{pc.get('plugin_protocol')!r}; nothing written"
                )
            else:
                dispatcher_roles = _plugin_dispatcher_roles(agent_meta_root)
                enforce_routing = _plugin_enforce_orchestrator_routing(
                    config, provider,
                )
                if enforce_routing == "true" and not dispatcher_roles:
                    # Fail-open condition (#1713 review): without a dispatcher
                    # role the plugin cannot tell a dispatcher from the Main
                    # Chat and allows every subagent spawn. The plugin warns
                    # again at runtime; this makes the sync output loud too.
                    log.warning(
                        "runtime-gate plugin: no dispatcher roles "
                        "(routing.addressability: excluded) in "
                        "config/role-defaults.yaml; orchestrator route guard "
                        "fails open for all subagent spawns"
                    )
                active_roles = _active_role_names(active_set)
                if active_roles is None:
                    from .active_set import compute_active_set
                    try:
                        active_roles = _active_role_names(compute_active_set(
                            config if isinstance(config, dict) else {},
                            agent_meta_root,
                            project_root,
                            warn_sink=[],
                        ))
                    except Exception as exc:  # noqa: BLE001 - fail closed
                        log.warning(
                            "runtime-gate plugin: active-set resolution failed "
                            f"({exc}); AGENT_ALLOWLIST is empty"
                        )
                        active_roles = set()
                content = _render_plugin_template(
                    template_path.read_text(encoding="utf-8"),
                    _baked_plugin_mode(),
                    _plugin_agent_allowlist(agent_meta_root, active_roles),
                    optional_hooks=_scoped_capabilities(
                        provider_capabilities, provider,
                    ),
                    dispatcher_roles=dispatcher_roles,
                    enforce_orchestrator_routing=enforce_routing,
                    direct_dispatch_targets=list(MAIN_CHAT_DIRECT_DISPATCH_TARGETS),
                )
                target_path = safe_path(target_dir, output_name)
                now_managed.add(output_name)
                prune_managed = True
                rel_out = str(target_path.relative_to(project_root))
                rel_source = str(template_path.relative_to(agent_meta_root))
                if not dry_run:
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    if write_checked(target_path, content, log, rel_source, dry_run=dry_run):
                        log.action("COPY", rel_out, rel_source)
                    else:
                        log.note_unchanged(rel_out)
                except Exception as exc:  # noqa: BLE001 — mirror hook_plugins fail-soft
                    log.warning(f"Failed to deploy runtime-gate plugin {rel_out}: {exc}")
                    now_managed.discard(output_name)
                    prune_managed = False
    elif pc.get("has_plugins", False):
        # has_plugins=true but no verified plugin_protocol -> warn, no write,
        # and leave any previously managed artifact in place (conservative).
        log.warning(
            "runtime-gate plugin: unsupported plugin_protocol "
            f"{pc.get('plugin_protocol')!r}; nothing written"
        )
    else:
        # Capability off -> remove the previously managed artifact.
        prune_managed = True

    # Names whose removal failed keep their index entry: the file is still
    # present on disk and must stay tracked for the next sync run.
    failed_removals: Set[str] = set()
    if prune_managed and target_dir.is_dir():
        for name in sorted(previously_managed - now_managed):
            stale = safe_path(target_dir, name)
            if not stale.is_file():
                continue
            if dry_run:
                log.action(
                    "DELETE",
                    str(stale.relative_to(project_root)),
                    "runtime-gate plugin removed (capability off)",
                )
                # #1475/B4: model the removal so a measuring caller sees it.
                from .io import record_pending_removal  # noqa: PLC0415 - cycle

                record_pending_removal(stale)
                continue
            try:
                stale.unlink()
            except OSError as exc:
                log.warning(
                    f"runtime-gate plugin: could not remove stale "
                    f"{stale}: {exc}"
                )
                failed_removals.add(name)
                continue
            log.action(
                "DELETE",
                str(stale.relative_to(project_root)),
                "runtime-gate plugin removed (capability off)",
            )

    kept_managed = now_managed | failed_removals
    if dry_run:
        # #1475/B2: record the index the run would have written.
        from .io import record_pending  # noqa: PLC0415 - avoids a cycle

        if kept_managed:
            record_pending(
                managed_index_path,
                "\n".join(sorted(kept_managed)) + "\n",
            )
        elif managed_index_path.exists():
            # #1475/D3: the real run UNLINKS the index, so model exactly that.
            # Recording an empty *write* would leave the file in the would-be
            # state -- one step away from what the run does.
            record_pending_removal(managed_index_path)
        return
    if kept_managed:
        managed_index_path.parent.mkdir(parents=True, exist_ok=True)
        managed_index_path.write_text(
            "\n".join(sorted(kept_managed)) + "\n", encoding="utf-8"
        )
    elif managed_index_path.exists():
        try:
            managed_index_path.unlink()
        except OSError as exc:
            log.warning(
                f"runtime-gate plugin: could not remove managed index "
                f"{managed_index_path}: {exc}"
            )
