"""Consistency check: deployed hook copies vs. current hooks/1-generic/ source.

Platform-overrides (2-platform/) have had a staleness warning since issue #560
(``stale_platform_overrides`` in config_audit.py): a ``based-on:
"1-generic/<role>.md@<version>"`` pin that has fallen behind the current
generic template is flagged. Hooks deployed into a project (``.claude/hooks/``
or another provider's ``hooks_dir``) had no equivalent -- only a managed-index
based stale-*file* cleanup (deletes hooks no longer part of the managed set),
not a version-*drift* comparison against the still-current hooks/1-generic/
source (issue #630). A project that does not re-run sync.py after a hook
source bump keeps running the old script version indefinitely, unnoticed.

Scope note -- this module CHECKS the mirror, it never owns it:

* ``hooks/1-generic/`` (plus ``0-external/``/``2-platform/``) is the only
  canonical source; every deployed copy is generated output. ``.agents/hooks/``
  is such a copy (the Gemini CLI / Antigravity contract) and stays committed so
  that contract is readable without a sync run -- committed is not hand-edited.
* Hence "fix" for every finding here is ``python3 scripts/sync.py``, never an
  edit in the deployed directory (a manual edit is overwritten by the next sync
  and only widens the drift).
* The byte-level half of the same story lives elsewhere: ``sync.py --check``
  compares generated files against the source, and
  ``.meta-config/generated-file-hashes.json`` pins the deployed content. This
  module covers the semantic half -- header version, enabled-but-missing-file,
  enabled-but-not-registered -- so a stale copy is reported even when nobody
  compares bytes.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ..hooks import (
    CLAUDE_HOOKS_DIR,
    NON_RUNTIME_HOOK_EVENTS,
    collect_hook_sources,
    hook_event_enabled_for_provider,
    parse_hook_handler,
    parse_hook_metadata,
)
from ..io import read_json_lenient
from ..providers import GEMINI_CLI_HOOK_PROTOCOL, load_provider_capabilities
from ..viz import viz_log_required
from .report import Finding, Severity


def check_stale_deployed_hooks(
    project_root: Path, agent_meta_root: Path, config: dict, provider_config: dict
) -> list[Finding]:
    """Warn when a deployed hook's ``# version:`` header is behind its source.

    Compares every provider's deployed ``<hooks_dir>/*.sh`` against the
    current ``hooks/1-generic/`` (+ 0-external/2-platform layering) source
    with the same output filename. Only hooks tracked in the target's
    ``.agent-meta-managed`` index are compared -- project-owned hook scripts
    are never touched or judged by this check.
    """
    findings: list[Finding] = []
    platforms = config.get("platforms", [])
    sources = collect_hook_sources(agent_meta_root, platforms)
    if not sources:
        return findings
    source_versions: dict[str, str | None] = {}
    for src, name in sources:
        try:
            text = src.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            # Read-only drift check: an unreadable source cannot be compared.
            continue
        source_versions[name] = parse_hook_metadata(text).get("version")

    seen_dirs: set[Path] = set()
    for pc in provider_config.values():
        hooks_dir_rel = pc.get("hooks_dir", CLAUDE_HOOKS_DIR)
        target_dir = project_root / hooks_dir_rel
        if target_dir in seen_dirs or not target_dir.is_dir():
            continue
        seen_dirs.add(target_dir)

        managed_index = target_dir / ".agent-meta-managed"
        if not managed_index.is_file():
            continue
        managed = {
            line.strip() for line in managed_index.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

        for name, source_version in source_versions.items():
            if not source_version or name not in managed:
                continue
            deployed = target_dir / name
            if not deployed.is_file():
                continue
            deployed_version = parse_hook_metadata(
                deployed.read_text(encoding="utf-8")
            ).get("version")
            if deployed_version and deployed_version != source_version:
                findings.append(Finding(
                    Severity.WARNING,
                    "hooks.stale-deployed-version",
                    str(deployed.relative_to(project_root)),
                    f"Deployed hook '{name}' is at version {deployed_version}, but "
                    f"the current source (hooks/1-generic/{name}) is at "
                    f"{source_version} -- run sync.py to pick up the update.",
                    "python scripts/sync.py",
                ))
    return findings


def check_hook_enablement_consistency(
    project_root: Path, agent_meta_root: Path, config: dict, provider_config: dict
) -> list[Finding]:
    """Flag hooks that SHOULD guard tool calls but currently do not (#712, #714).

    "Should guard" is computed with the exact same enablement precedence
    ``sync_hooks()`` (lib/hooks.py) uses at deploy time: a hook's own
    ``# enabled_by_default:`` header, overridable per-project via
    ``project.yaml``'s ``hooks.<name>.enabled``. Two failure modes, both
    fail OPEN today (the tool call goes through unguarded, no error):

    - #712: the hook is enabled and listed in ``.agent-meta-managed``, but
      the deployed script file itself is gone (partial sync, manual
      deletion). ``bash <missing file>`` exits 127 before any guard logic
      runs -- a non-JSON, non-zero PreToolUse exit is non-blocking.
    - #714: the hook is enabled and the file is deployed, but no
      settings.json command entry actually invokes it -- the guard exists
      on disk but nothing ever runs it.

    Both share the same "what SHOULD be active" computation, so they are
    checked together in one function (see docs/superpowers/plans/
    2026-09-10-bug-batch-703-720.md Task 1 for why #712/#714 were merged).

    Deliberately excludes the viz-log auto-enable special case — for
    ``viz-log`` the shared ``viz.viz_log_required(config)`` helper decides
    (spec #1479, Rev. 1.5, AC-1479.6(b)): when it is false, an explicit
    ``hooks.viz-log.enabled: true`` is intentionally not registered, so this
    check must not report it.

    Also excludes a hook whose every event is capability-gated off for the
    provider (``# event_capability:`` / ``# extra_events:``, issues
    #1529/#1530) from the *registration* check: sync_hooks registers nothing
    there by design. With at least one flag on, a missing registration is
    still an error. The missing-file check (#712) is never gated -- a
    vanished script fails open no matter which events it would serve.
    """
    findings: list[Finding] = []
    platforms = config.get("platforms", [])
    sources = collect_hook_sources(agent_meta_root, platforms)
    if not sources:
        return findings
    project_hooks_cfg = config.get("hooks", {})
    viz_log_active = viz_log_required(config)
    # Parse each source's metadata once up front, not once per provider inside
    # the loop below (matching check_stale_deployed_hooks' source_versions).
    source_metas = {}
    for source_path, _ in sources:
        try:
            text = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            # Unreadable source: its enablement cannot be judged, skip it.
            continue
        source_metas[source_path] = parse_hook_metadata(text)
    provider_capabilities = load_provider_capabilities(agent_meta_root)

    seen_dirs: set[Path] = set()
    for provider_name, pc in provider_config.items():
        hooks_dir_rel = pc.get("hooks_dir", CLAUDE_HOOKS_DIR)
        target_dir = project_root / hooks_dir_rel
        if target_dir in seen_dirs or not target_dir.is_dir():
            continue
        seen_dirs.add(target_dir)
        capabilities = provider_capabilities.get(provider_name, {})

        managed_index = target_dir / ".agent-meta-managed"
        if not managed_index.is_file():
            continue
        managed = {
            line.strip() for line in managed_index.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        registered = _registered_hook_stems(project_root, pc, hooks_dir_rel)

        for source_path, output_name in sources:
            if output_name not in managed:
                continue  # not managed for this project -- not our call
            meta = source_metas.get(source_path)
            if meta is None:
                continue  # unreadable source -- cannot judge its enablement
            hook_stem = Path(output_name).stem
            # viz-log is registered only when the shared authority allows it;
            # otherwise an explicit hooks.viz-log.enabled: true is intentionally
            # ineffective (spec #1479, D5) — no drift finding.
            if hook_stem == "viz-log" and not viz_log_active:
                continue
            # Helper scripts (no `# hook:` header) and non-runtime events
            # (`Manual`) are never registered by sync_hooks(), so they can
            # never be "enabled but not registered" — flagging them would be a
            # false positive (issue #808).
            if not meta.get("hook"):
                continue
            if meta.get("event") in NON_RUNTIME_HOOK_EVENTS:
                continue
            should_be_active = project_hooks_cfg.get(hook_stem, {}).get(
                "enabled", meta.get("enabled_by_default", "false").lower() == "true"
            ) is True  # same rule as hooks.sync_hooks (#1155)
            if not should_be_active:
                continue
            deployed = target_dir / output_name
            rel_deployed = str(deployed.relative_to(project_root))
            if not deployed.is_file():
                # #712 is NOT capability-gated: an enabled hook whose script is
                # gone fails open regardless of whether its event would be
                # registered -- the guard is listed in the managed index and
                # any tool call it should guard goes through unguarded.
                findings.append(Finding(
                    Severity.ERROR,
                    "hooks.enabled-but-missing-file",
                    rel_deployed,
                    f"Hook '{output_name}' is enabled and listed in "
                    f"{managed_index.relative_to(project_root)}, but the deployed "
                    "file is missing -- any tool call this hook should guard now "
                    "goes through UNGUARDED (issue #712).",
                    "python scripts/sync.py",
                ))
                continue
            # Capability-gated events (issues #1529/#1530): when every event of
            # this hook is gated off for this provider, sync_hooks registers
            # nothing by design -- not drift. With a flag on, a missing
            # registration is still reported below. Only the registration half
            # is gated; the missing-file check above always runs.
            if not hook_event_enabled_for_provider(meta, capabilities):
                continue
            if hook_stem not in registered:
                findings.append(Finding(
                    Severity.ERROR,
                    "hooks.enabled-but-not-registered",
                    rel_deployed,
                    f"Hook '{output_name}' is enabled and deployed, but its "
                    "registration artifact has no matching entry -- the "
                    "guard script exists but never runs (issue #714).",
                    "python scripts/sync.py",
                ))
    return findings


def _registered_hook_stems(
    project_root: Path, provider_cfg: dict, hooks_dir_rel: str
) -> set[str]:
    """Return the stems of hooks currently registered for a provider.

    The registration ARTIFACT and format are provider-agnostic: they follow
    the provider's ``hook_protocol`` capability flag, mirroring sync's own
    ``_HOOK_REGISTRATION_WRITERS`` dispatch (lib/hooks.py) rather than
    assuming Claude's settings.json shape for everyone. Three protocols are
    understood; an unknown/absent protocol falls back to the same default sync
    uses (``claude-code-json``), so a new provider speaking an already
    implemented protocol needs zero changes here.

    - ``antigravity-hooks-json``: hooks live in ``hooks_config_file`` as
      top-level keys (the hook-name stem itself).
    - ``gemini-cli-settings-json`` (:data:`lib.providers.GEMINI_CLI_HOOK_PROTOCOL`):
      an event-keyed ``hooks`` block in ``settings_file``; the stem is derived
      from the command string like the Claude form.
    - ``claude-code-json`` (and the default): hooks are ``bash
      <hooks_dir>/<file>`` command strings inside ``settings_file``'s
      ``hooks`` block; the stem is derived from ``<file>``.
    """
    protocol = provider_cfg.get("hook_protocol")
    if protocol == "antigravity-hooks-json":
        config_rel = provider_cfg.get("hooks_config_file")
        if not config_rel:
            return set()
        data = read_json_lenient(project_root / config_rel)
        if not isinstance(data, dict):
            return set()
        # Skip metadata keys (e.g. hooks.py's "_agent-meta" provenance marker):
        # they are not hook names and must never count as a registration.
        return {str(k) for k in data if not str(k).startswith("_")}

    settings_rel = provider_cfg.get("settings_file", ".claude/settings.json")
    settings_path = project_root / settings_rel
    if not settings_path.is_file():
        return set()
    data = read_json_lenient(settings_path)
    if not isinstance(data, dict):
        return set()
    hooks_block = data.get("hooks", {})
    if protocol == GEMINI_CLI_HOOK_PROTOCOL:
        # The Gemini CLI reader is defensive end-to-end: malformed settings are
        # the writer's error path (IC-5), never a --validate crash -- including
        # nested shapes like {"hooks": {"BeforeTool": [{"hooks": 3}]}}.
        if not isinstance(hooks_block, dict):
            return set()
        try:
            return _stems_from_event_entries(hooks_block, hooks_dir_rel)
        except (AttributeError, TypeError):
            return set()
    return _stems_from_event_entries(hooks_block, hooks_dir_rel)


def _stems_from_event_entries(event_entries_by_event: Mapping, hooks_dir_rel: str) -> set[str]:
    """Stems of registered hook commands in an event-keyed ``hooks`` block.

    Shared by the Claude and Gemini CLI settings protocols: both nest
    ``{"<event>": [{"hooks": [{"command": ...}]}]}`` -- only the event
    vocabulary differs, and the command parser is vocabulary-free. Every
    level is shape-checked: a malformed ``hooks`` block (non-mapping events,
    non-list entries, non-list ``hooks``) yields no stems instead of a
    ``--validate`` crash.
    """
    stems: set[str] = set()
    if not isinstance(event_entries_by_event, Mapping):
        return stems
    for event_entries in event_entries_by_event.values():
        if not isinstance(event_entries, list):
            continue
        for entry in event_entries:
            if not isinstance(entry, dict):
                continue
            hooks = entry.get("hooks")
            if not isinstance(hooks, list):
                continue
            for h in hooks:
                if not isinstance(h, dict):
                    continue
                filename = parse_hook_handler(h, hooks_dir_rel)
                if filename:
                    stems.add(Path(filename).stem)
    return stems
