"""Hooks layer: collect, sync, create."""
from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path

from .hook_state import resolve_hook_enabled
from .io import (
    is_absent_gitignored_target,
    is_unchanged,
    load_json_file,
    safe_path,
    write_atomic,
    write_checked,
)
from .log import SyncLog
from .providers import (
    GEMINI_CLI_HOOK_PROTOCOL,
    load_provider_capabilities,
    provider_capability_flag_enabled,
    provider_has_capability,
    provider_hooks_supported,
)
from .viz import parse_event_source, viz_log_required

HOOKS_DIR = "hooks"
CLAUDE_HOOKS_DIR = ".claude/hooks"

# The translating adapter every Antigravity-protocol hook registration goes
# through (issue #674 Phase 3.1). Lives in hooks/1-generic/ and is mirrored
# next to the hook scripts like any other 1-generic script.
ANTIGRAVITY_ADAPTER_SCRIPT = "antigravity-json-adapter.sh"

# The translating adapter every Gemini CLI-protocol hook registration goes
# through (issue #1430, PR C): it normalises the native tool-name vocabulary to
# the Claude contract the hook scripts are written against and passes exit
# code/streams through. Registered commands carry the deployed hook filename as
# its argument; the script itself is a protocol-specific helper, never a hook.
GEMINI_CLI_ADAPTER_SCRIPT = "gemini-cli-json-adapter.sh"

# Antigravity events whose entry shape is a FLAT command list directly under
# the event key (no matcher, no nested hooks array). PreToolUse/PostToolUse
# use the matcher + nested hooks shape instead (verified contract,
# antigravity.google/docs/hooks — issue #674 Phase 3.1; SessionStart added in
# issue #1535: the docs state "For SessionStart, PreInvocation, PostInvocation,
# and Stop, the structure is simpler (a list of handlers directly under the
# event key) and the matcher is ignored", retrieved 2026-11-30).
ANTIGRAVITY_FLAT_SHAPE_EVENTS = frozenset(
    {"SessionStart", "Stop", "PreInvocation", "PostInvocation"})

# Hook events that are NOT native runtime events. A script declaring one is
# invoked explicitly (by an agent or a human), never registered in a provider's
# runtime registration artifact — writing it would create an event bucket the
# harness never fires, so the hook would sit in settings.json and never run
# (issue #808). See hooks/1-generic/pre-release-check.sh (`event: Manual`, run
# by the release agent) and docs/guides/features/hooks.md.
NON_RUNTIME_HOOK_EVENTS = frozenset({"Manual"})

HOOK_TEMPLATE_SH = """\
#!/bin/bash
# hook: %(stem)s
# version: 1.0.0
# event: PreToolUse
# matcher: Bash
# description: %(description)s
# enabled_by_default: false

# The harness passes the hook context as JSON on stdin.
# Exit 0 = allow, exit 2 = block. On exit 2 only stderr reaches the agent —
# write the block reason to stderr (stdout is ignored).
# Full reference: docs/guides/features/hooks.md — section "Hook-Laufzeit"
#
# This starter allows every call. Replace the policy check below.

set -uo pipefail

# Shared helpers (hook_json_get, hook_json_get_many, hook_have_python).
# sync.py deploys them to <hooks_dir>/lib/hook_common.sh next to this script.
# A project hook is not a security control, so it fails OPEN here: a missing
# lib or interpreter lets the call through. Fail-closed guards fail CLOSED
# instead (source ... || exit 2 plus hook_json_usable) -- see hook_common.sh.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/hook_common.sh" 2>/dev/null || exit 0
hook_have_python || exit 0

INPUT=$(cat)

# Read one payload field: hook_json_get <json> <dotted.path> [default]
TOOL_NAME=$(hook_json_get "$INPUT" "tool_name")

# Only act on the tool this hook is registered for (see matcher above).
[ "$TOOL_NAME" = "Bash" ] || exit 0

# ---- policy check ---------------------------------------------------------
# Inspect more fields the same way, e.g.
#   COMMAND=$(hook_json_get "$INPUT" "tool_input.command")
# hook_json_get_many reads several fields in ONE interpreter start
# (NUL-terminated fields plus an "ok" trailer) -- see lib/hook_common.sh.
# To block a call: print the reason to stderr and exit 2.
# ---------------------------------------------------------------------------
exit 0
"""


def parse_hook_metadata(script_content: str) -> dict:
    """Read # key: value header comments from a hook script.

    Reads from the top of the file; stops at first non-comment / non-shebang line.
    Expected keys: hook, version, event, matcher, description, enabled_by_default,
    requires (issue #1528; the legacy `provider` key stays parseable for
    backwards compatibility but is deprecated), extra_events (issue #1529,
    see hook_extra_events), event_capability (issue #1530: gates the BASE event
    on a provider capability flag, see hook_event_capability)
    """
    meta: dict = {}
    for line in script_content.splitlines():
        line = line.rstrip()
        if line.startswith("#!"):
            continue  # skip shebang
        if not line.startswith("#"):
            break
        m = re.match(r"^#\s*([\w-]+):\s*(.+)$", line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            meta[key] = value
    return meta


def hook_requirements(meta: dict) -> list[str]:
    """Return a hook's ``# requires:`` contract requirements (issue #1528).

    Comma/space separated. Each item names a CONTRACT the deploying provider
    must satisfy, never a provider name:

    * a ``hook_protocol`` value (e.g. ``claude-code-json``), or
    * ``capability:<name>`` for an entry of the provider's ``capabilities``
      list in config/ai-providers.yaml (e.g. ``capability:hook-agent-id``).

    Replaces the deprecated ``# provider: <Name>`` header, which named the
    provider instead of what the hook actually needs.
    """
    return [item for item in re.split(r"[,\s]+", meta.get("requires", "")) if item]


def hook_requirement_met(requirement: str, provider_config: dict) -> bool:
    """Whether one ``# requires:`` item is satisfied by a provider."""
    if requirement.startswith("capability:"):
        return provider_has_capability(
            provider_config, requirement.split(":", 1)[1])
    return requirement == provider_config.get("hook_protocol")


def hook_extra_events(meta: dict) -> list[tuple[str, str, str]]:
    """Additional ``(event, capability, matcher)`` registrations of a hook.

    Declared as ``# extra_events: Event=capability[:matcher], ...`` (issue
    #1529). Each entry is registered IN ADDITION to the hook's base
    ``event``/``matcher`` pair, and only when the provider sets the named
    capability flag to ``true`` in config/provider-capabilities.yaml (default
    off -- an un-opted provider keeps the byte-identical legacy registration).

    The matcher is per extra event on purpose: the base matcher filters the
    base event's field (tool name) and must never leak into an event that
    matches something else (FileChanged matchers build a literal-filename watch
    list). An empty matcher means "match all" for that event.

    Malformed items (no ``Event=capability`` pair) are ignored, never guessed.
    """
    entries: list[tuple[str, str, str]] = []
    for item in re.split(r"\s*,\s*", meta.get("extra_events", "")):
        if not item:
            continue
        event, _, rest = item.partition("=")
        capability, _, matcher = rest.partition(":")
        event, capability = event.strip(), capability.strip()
        if event and capability:
            entries.append((event, capability, matcher.strip()))
    return entries


def hook_event_capability(meta: dict) -> str:
    """Capability flag that gates a hook's BASE event (issue #1530).

    Declared as ``# event_capability: <capability>``. Unlike ``extra_events``
    (which adds registrations), this gates the base ``event``/``matcher`` pair
    itself: the hook is registered for its base event only when the provider
    sets the named flag to ``true`` in config/provider-capabilities.yaml.
    Empty (absent header) means the legacy unconditional registration.
    """
    return str(meta.get("event_capability", "")).strip()


def hook_registered_events(
    meta: dict, provider_capabilities: dict,
) -> tuple[bool, list[tuple[str, str, str]]]:
    """Events of a hook that register for a provider -- ONE gating decision.

    Returns ``(base_registered, extra_registrations)``:

    * ``base_registered`` -- the base ``event``/``matcher`` pair registers
      unless ``# event_capability:`` names a flag the provider does not set.
    * ``extra_registrations`` -- ``(event, matcher, capability)`` for every
      ``# extra_events:`` entry whose own flag is set.

    Used by :func:`sync_hooks` (the writer) and
    :func:`hook_event_enabled_for_provider` (the drift check), so the two can
    never disagree about whether a hook registers (issues #1529/#1530).
    """
    capability = hook_event_capability(meta)
    base_registered = (
        not capability
        or provider_capability_flag_enabled(provider_capabilities, capability)
    )
    extras = [
        (event, matcher, flag)
        for event, flag, matcher in hook_extra_events(meta)
        if provider_capability_flag_enabled(provider_capabilities, flag)
    ]
    return base_registered, extras


def hook_event_enabled_for_provider(meta: dict, provider_capabilities: dict) -> bool:
    """Whether at least one of a hook's events registers for this provider.

    Shared with the ``hooks.enabled-but-not-registered`` consistency check so
    an enabled hook whose events are all capability-gated off is not reported
    as drift (issue #1530) -- and is still reported when a flag is on but the
    registration is missing.
    """
    base_registered, extras = hook_registered_events(meta, provider_capabilities)
    return base_registered or bool(extras)


def collect_hook_sources(
    agent_meta_root: Path, platforms: list[str], subdir: str = "",
    include_py: bool = False,
) -> list[tuple[Path, str]]:
    """Collect hook scripts from 0-external, 1-generic and 2-platform layers.

    Returns list of (source_path, output_filename) tuples.
    Layer priority (highest wins for same output filename):
      2-platform  >  1-generic  >  0-external

    ``subdir``: restrict collection to a subdirectory within each layer
    (e.g. "release-gates" for hooks/1-generic/release-gates/*.sh). The glob
    itself is non-recursive (`*.sh`, not `**/*.sh`), so the default (no
    subdir) never picks up files that live in a subdirectory — release-gate
    scripts are never double-collected as regular top-level hooks.

    ``include_py``: also collect ``*.py`` helper modules from the same layer
    dir (used by ``sync_hook_lib`` for the importable hook_json_many.py core,
    issues #1169/#1238). They are plain lib files, never registered as hooks.
    """
    seen: dict[str, Path] = {}
    patterns = ("*.sh", "*.py") if include_py else ("*.sh",)

    def _layer_dir(layer: str) -> Path:
        base = agent_meta_root / HOOKS_DIR / layer
        return base / subdir if subdir else base

    # 0-external
    ext_dir = _layer_dir("0-external")
    if ext_dir.exists():
        for pattern in patterns:
            for f in sorted(ext_dir.glob(pattern)):
                seen[f.name] = f

    # 1-generic
    generic_dir = _layer_dir("1-generic")
    if generic_dir.exists():
        for pattern in patterns:
            for f in sorted(generic_dir.glob(pattern)):
                seen[f.name] = f

    # 2-platform (strip platform prefix, e.g. sharkord-dod-push-check.sh → dod-push-check.sh)
    platform_dir = _layer_dir("2-platform")
    if platform_dir.exists():
        for platform in platforms:
            for pattern in patterns:
                for f in sorted(platform_dir.glob(f"{platform}-{pattern}")):
                    output_name = f.name[len(platform) + 1:]
                    seen[output_name] = f

    return [(src, name) for name, src in seen.items()]


#: Shell-variable anchor expression (e.g. ``${CLAUDE_PROJECT_DIR}``). The
#: settings writer prefixes an anchored command with ``AM_PROJECT_DIR=<anchor>``
#: so provider adapters and generic hooks share one environment contract.
_COMMAND_ANCHOR_VAR = r"\$\{[A-Za-z_][A-Za-z0-9_]*\}"

#: Supported command shapes (all optionally prefixed by ``exec``): the current
#: quoted env-prefixed anchored form
#: (``AM_PROJECT_DIR="${X}" bash "${X}"/<dir>/<f>.sh``), its whole-path-quoted
#: sibling, the unquoted env-prefixed form (pre-#1420), the old anchored form
#: and the legacy cwd-relative form. The anchor of the env prefix must match
#: the path anchor. Keeping every form in the inverse parser makes migration a
#: clean replace rather than a duplicate registration (issues #851, #1420).
_COMMAND_SHAPES = (
    # quoted env value + quoted anchor, rest unquoted (current writer output)
    (
        rf'AM_PROJECT_DIR="(?P<a1>{_COMMAND_ANCHOR_VAR})"\s+(?:exec\s+)?'
        rf'bash\s+"(?P=a1)"/{{dir}}/(?P<f1>{{fname}})'
    ),
    # quoted env value + whole path quoted
    (
        rf'AM_PROJECT_DIR="(?P<a2>{_COMMAND_ANCHOR_VAR})"\s+(?:exec\s+)?'
        rf'bash\s+"(?P=a2)/{{dir}}/(?P<f2>{{fname}})"'
    ),
    # unquoted env-prefixed form (pre-#1420 writer output)
    (
        rf'AM_PROJECT_DIR=(?P<a3>{_COMMAND_ANCHOR_VAR})\s+(?:exec\s+)?'
        rf'bash\s+(?P=a3)/{{dir}}/(?P<f3>{{fname}})'
    ),
    # old anchored form and legacy cwd-relative form
    rf'(?:exec\s+)?bash\s+(?:{_COMMAND_ANCHOR_VAR}/)?{{dir}}/(?P<f4>{{fname}})',
    # adapter forms (protocol writers that route through an adapter script,
    # issue #1430 PR C): the adapter takes exactly one argument, the deployed
    # hook filename, so the captured target is the managed identity.
    # quoted anchor:
    (
        rf'AM_PROJECT_DIR="(?P<a5>{_COMMAND_ANCHOR_VAR})"\s+(?:exec\s+)?'
        rf'bash\s+"(?P=a5)"/{{dir}}/[A-Za-z0-9._-]+-adapter\.sh\s+(?P<f5>{{fname}})'
    ),
    # unquoted anchor, or cwd-relative when the anchor prefix is absent; the
    # conditional keeps the env prefix and the path anchor consistent.
    (
        rf'(?:AM_PROJECT_DIR=(?P<a6>{_COMMAND_ANCHOR_VAR})\s+)?(?:exec\s+)?'
        rf'bash\s+(?(a6)(?P=a6)/){{dir}}/[A-Za-z0-9._-]+-adapter\.sh\s+(?P<f6>{{fname}})'
    ),
)
_HOOK_FILENAME_PATTERN = r"[A-Za-z0-9][A-Za-z0-9._-]*\.sh"


def _hook_settings_command(
    output_filename: str,
    hooks_dir: str = CLAUDE_HOOKS_DIR,
    anchor: str = "",
) -> str:
    """Return the shell command string registered in settings.json for a hook.

    ``anchor`` is a provider-config-driven prefix (e.g.
    ``${CLAUDE_PROJECT_DIR}``) that makes the command independent of the
    process cwd. A non-empty anchor is also exported as ``AM_PROJECT_DIR`` for
    the provider-neutral hook contract. When empty, the legacy cwd-relative
    form is emitted so providers without the config key stay byte-stable."""
    anchor = (anchor or "").rstrip("/")
    if anchor:
        # Quote the anchor so a project path containing spaces survives word
        # splitting (issue #1420 13a); the anchor itself is a shell variable
        # expression, so double quotes keep it expandable.
        return (
            f'AM_PROJECT_DIR="{anchor}" bash '
            f'"{anchor}"/{hooks_dir}/{output_filename}'
        )
    return f"bash {hooks_dir}/{output_filename}"


def _hook_settings_handler(
    output_filename: str,
    hooks_dir: str = CLAUDE_HOOKS_DIR,
    anchor: str = "",
    exec_args_form: bool = False,
) -> dict:
    """Hook handler object registered in settings.json for one hook.

    Default (``exec_args_form=False``) is the documented shell form: a single
    ``command`` string, byte-identical to the pre-#1533 output.

    ``exec_args_form=True`` emits the documented exec form (``command`` plus
    ``args``): Claude Code spawns ``command`` directly with ``args`` as the
    argument vector, no shell involved, so a path placeholder inside an
    ``args`` element needs no quoting (issue #1533, exec form and shell form).
    ``${CLAUDE_PROJECT_DIR}`` is still substituted by Claude Code into every
    ``args`` element as a plain string; the ``AM_PROJECT_DIR`` adapter
    contract is preserved by going through ``env`` (exec form has no inline
    ``VAR=value`` prefix of its own).
    """
    if not exec_args_form:
        return {
            "type": "command",
            "command": _hook_settings_command(output_filename, hooks_dir, anchor),
        }
    anchor = (anchor or "").rstrip("/")
    parts = output_filename.split()
    script_path = (
        f"{anchor}/{hooks_dir}/{parts[0]}" if anchor else f"{hooks_dir}/{parts[0]}"
    )
    if anchor:
        return {
            "type": "command",
            "command": "env",
            "args": [f"AM_PROJECT_DIR={anchor}", "bash", script_path, *parts[1:]],
        }
    return {"type": "command", "command": "bash", "args": [script_path, *parts[1:]]}


def _parse_hook_exec_args(tokens: list[str], hooks_dir: str) -> str | None:
    """Inverse of the exec-form handler: extract the managed hook filename.

    Accepts ``[AM_PROJECT_DIR=<anchor>] bash <anchor>/<hooks_dir>/<file>.sh``,
    with the optional protocol-adapter executable taking the deployed hook
    filename as its single trailing argument. Every token is one argument (no
    shell, no quoting, issue #1533), so a ``hooks_dir`` containing spaces is
    matched literally. Foreign executables, extra arguments and unmanaged
    script names are rejected.
    """
    if tokens and re.fullmatch(rf"AM_PROJECT_DIR={_COMMAND_ANCHOR_VAR}", tokens[0]):
        tokens = tokens[1:]
    if len(tokens) < 2 or tokens[0] != "bash":
        return None
    script, rest = tokens[1], tokens[2:]
    m = re.fullmatch(
        rf"(?:{_COMMAND_ANCHOR_VAR}/)?{re.escape(hooks_dir)}/([A-Za-z0-9._-]+\.sh)",
        script,
    )
    if not m:
        return None
    name = m.group(1)
    if name.endswith("-adapter.sh"):
        if len(rest) != 1 or not re.fullmatch(_HOOK_FILENAME_PATTERN, rest[0]):
            return None
        return rest[0]
    if rest:
        return None
    return name if re.fullmatch(_HOOK_FILENAME_PATTERN, name) else None


def parse_hook_handler(handler: dict, hooks_dir: str = CLAUDE_HOOKS_DIR) -> str | None:
    """Managed hook filename of one settings.json handler, both command forms.

    String form delegates to :func:`parse_hook_settings_command`; the exec
    form (``args`` present, issue #1533) is the inverse of
    :func:`_hook_settings_handler`'s ``exec_args_form`` output. Used for
    managed-entry identity, so a re-sync replaces an entry instead of
    duplicating it, and by the drift reader that must recognise both forms.
    """
    if not isinstance(handler, dict):
        return None
    command = handler.get("command")
    if not isinstance(command, str):
        return None
    args = handler.get("args")
    if args is None:
        return parse_hook_settings_command(command, hooks_dir)
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        return None
    tokens = args if command == "env" else [command, *args]
    return _parse_hook_exec_args(tokens, hooks_dir)


def parse_hook_settings_command(command: str, hooks_dir: str = CLAUDE_HOOKS_DIR) -> str | None:
    """Inverse of `_hook_settings_command`: extract the hook filename from a
    registered command string.

    Recognises the current quoted env-prefixed anchored form, the unquoted
    env-prefixed form, the old anchored form (``bash ${CLAUDE_PROJECT_DIR}/...``)
    and the legacy cwd-relative form (``bash .claude/hooks/...``), each with an
    optional ``exec`` keyword, plus the adapter forms whose script takes the
    deployed hook filename as its single argument, so already-deployed entries
    remain managed during migration and no duplicates are created.

    Returns the filename, or None if `command` does not match the canonical
    format this module writes. Foreign commands and additional arguments are
    rejected. Kept here next to the writer so both sides of the format live in
    one place (consumers like consistency.hook_drift must not re-derive the
    format with their own regex — a format change would silently desync
    otherwise)."""
    stripped = command.strip()
    for shape in _COMMAND_SHAPES:
        pattern = shape.replace("{dir}", re.escape(hooks_dir)).replace(
            "{fname}", _HOOK_FILENAME_PATTERN
        )
        m = re.match(r"^" + pattern + r"\s*$", stripped)
        if m:
            groups = m.groupdict()
            return next(
                groups[k] for k in ("f1", "f2", "f3", "f4", "f5", "f6")
                if groups.get(k)
            )
    return None


def _update_settings_hooks(
    project_root: Path,
    previously_managed: set[str],
    now_managed: set[str],
    active_entries: list[dict],
    log: SyncLog,
    dry_run: bool,
    settings_path_rel: str = ".claude/settings.json",
    hooks_dir: str = CLAUDE_HOOKS_DIR,
    hook_command_anchor: str = "",
    exec_args_form: bool = False,
) -> None:
    """Merge managed hook entries into settings.json.

    - Removes entries for stale managed hooks (in previously_managed but not now_managed)
    - Removes then re-adds entries for active hooks (clean replace)
    - Preserves all non-managed entries (user hooks, permissions, etc.)

    Hooks are identified in settings.json by their command (string form) or
    argument vector (exec form, issue #1533) -- see `parse_hook_handler` --
    never by an exact string match, so a project migrating from the legacy
    relative form (or between the two handler forms) does not get duplicate
    entries.
    """
    settings_path = project_root / settings_path_rel

    all_managed = previously_managed | now_managed
    if not all_managed and not settings_path.exists():
        return  # nothing to do

    # Load or initialise settings. Canonical JSON loader (Issue #479),
    # fail-soft with the original specific warning message preserved: a
    # None result (missing → n/a here, unreadable or malformed) keeps the
    # old "warn and abort the hooks update" behavior.
    if settings_path.exists():
        settings = load_json_file(settings_path, on_error="default", default=None)
        if settings is None:
            log.warning(f"{settings_path_rel} could not be parsed — hooks section not updated")
            return
    else:
        if not active_entries:
            return
        settings = {"permissions": {"allow": [], "deny": []}}

    if not isinstance(settings, dict):
        log.warning(f"{settings_path_rel} has unexpected JSON shape — hooks section not updated")
        return

    hooks_section = settings.get("hooks", {})
    if not isinstance(hooks_section, dict):
        log.warning(f"{settings_path_rel} has unexpected JSON shape — hooks section not updated")
        return
    for event_name, event_entries in hooks_section.items():
        if not isinstance(event_entries, list) or not all(
            isinstance(entry, dict) for entry in event_entries
        ):
            log.warning(
                f"{settings_path_rel} has unexpected JSON shape — hooks section not updated"
            )
            return


    def _is_managed_entry(entry: dict) -> bool:
        entry_hooks = entry.get("hooks", [])
        if not isinstance(entry_hooks, list):
            return False
        for h in entry_hooks:
            filename = parse_hook_handler(h, hooks_dir)
            if filename and filename in all_managed:
                return True
        return False


    for event_name in list(hooks_section.keys()):
        cleaned = [
            entry for entry in hooks_section[event_name]
            if not _is_managed_entry(entry)
        ]
        if cleaned:
            hooks_section[event_name] = cleaned
        else:
            del hooks_section[event_name]

    # Add back currently active entries
    for entry_meta in active_entries:
        event = entry_meta["event"]
        matcher = entry_meta.get("matcher", "")
        if entry_meta.get("file"):
            handler = _hook_settings_handler(
                entry_meta["file"], hooks_dir, hook_command_anchor, exec_args_form)
        else:
            handler = {"type": "command", "command": entry_meta["command"]}
        hook_entry: dict = {"hooks": [handler]}
        if matcher:
            hook_entry["matcher"] = matcher
        hooks_section.setdefault(event, []).append(hook_entry)  # type: ignore[attr-defined]

    # Update or remove hooks key
    if hooks_section:
        settings["hooks"] = hooks_section
    else:
        settings.pop("hooks", None)

    new_content = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"

    stale = previously_managed - now_managed
    settings_rel = str(settings_path_rel)
    if not stale and not active_entries:
        return  # no effective change

    # Only report an action when the file content would actually change, so
    # dry-run counts (used by --check) reflect real pending changes.
    if is_unchanged(settings_path, new_content):
        log.note_unchanged(settings_rel)
        return

    if is_absent_gitignored_target(settings_path, dry_run):
        log.skip(settings_rel, "absent (target root gitignored)")
        return

    if stale:
        log.action("UPDATE", settings_rel,
                   f"removed stale hooks: {', '.join(Path(s).stem for s in sorted(stale))}")
    if active_entries:
        names = ", ".join(e["name"] for e in active_entries)
        log.action("UPDATE", settings_rel, f"registered hooks: {names}")

    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(settings_path, new_content)


def _antigravity_adapter_command(
    target_filename: str, hooks_dir_rel: str, config_path_rel: str
) -> str:
    """Command string registered in hooks.json for one Antigravity hook.

    Every mirrored hook is executed THROUGH the translating adapter (payload
    keys, tool names and deny-JSON semantics differ from the Claude contract
    the hook scripts are written against — see config/ai-providers.yaml,
    issue #674 Phase 3.1).

    The command path is relative to the hooks.json directory because that is
    the documented cwd: AGY runtime documentation (embedded in the binary,
    static evidence) states that ``command`` runs via ``sh -c`` with the
    working directory set to the directory containing hooks.json —
    docs/analysis/evidence/2026-09-30-runtime-claude-antigravity.md §2.1.
    Neither that documentation nor the binary's loader strings name an
    environment variable that exposes the project root, so no
    ``hook-command-anchor``-style prefix can be used here (issue #1032).
    Runtime verification of the cwd is still pending (#860). If runtime
    evidence shows a different cwd, add a provider key analogous to
    ``hook-command-anchor`` (config/ai-providers.yaml:34) instead of changing
    this function — the relative-command pin in
    tests/test_antigravity_hooks_registration.py documents the contract.
    """
    config_dir = posixpath.dirname(config_path_rel.rstrip("/")) or "."
    rel = posixpath.relpath(posixpath.normpath(hooks_dir_rel), posixpath.normpath(config_dir))
    if not rel.startswith("."):
        rel = f"./{rel}"
    return f"bash {rel}/{ANTIGRAVITY_ADAPTER_SCRIPT} {target_filename}"


def _update_antigravity_hooks_json(
    project_root: Path,
    previously_managed: set[str],
    now_managed: set[str],
    active_entries: list[dict],
    log: SyncLog,
    dry_run: bool,
    provider_config: dict,
    exec_args_form: bool = False,
) -> None:
    """Merge managed hook entries into a provider's Antigravity hooks.json.

    Registration artifact for hook_protocol ``antigravity-hooks-json``
    (issue #674 Phase 3.1). Written in the verified Antigravity schema:

        { "<hook-name>": { "<Event>": [ ...handlers... ] } }

    - PreToolUse/PostToolUse handlers: ``{"matcher": "*", "hooks": [...]}``.
      The matcher is ALWAYS "*" (match all tools): Claude-contract matcher
      names (Bash/Edit/Write) would never match AGY's native tool names, and
      every generic hook script gates on the tool name internally anyway
      (after the adapter's tool-name translation).
    - SessionStart/PreInvocation/PostInvocation/Stop handlers: flat
      ``{"type": "command", "command": ...}`` list (verified flat shape,
      issue #1535 for SessionStart).
    - Commands go through hooks/1-generic/antigravity-json-adapter.sh, which
      translates the AGY payload to the Claude contract and maps exit 2 +
      stderr to ``{"decision": "deny", "reason": ...}``.
    - Removals/additions are keyed by top-level hook NAME (previously-/now_
      managed hold hook filenames; the stem is the hooks.json key), so user-
      authored hooks under other names are preserved untouched.

    ``exec_args_form`` is accepted for dispatch uniformity only: the
    Antigravity handler schema is its own contract (``command`` string through
    the translating adapter) and has no ``args`` field (issue #1533).
    """
    config_path_rel = provider_config.get("hooks_config_file")
    hooks_dir_rel = provider_config.get("hooks_dir", CLAUDE_HOOKS_DIR)
    if not config_path_rel:
        log.warning(
            "hooks: hook_protocol 'antigravity-hooks-json' requires a "
            "'hooks_config_file' key in config/ai-providers.yaml — "
            "hooks registration skipped"
        )
        return

    config_path = project_root / config_path_rel
    all_managed = previously_managed | now_managed
    if not all_managed and not config_path.exists():
        return  # nothing to do

    if config_path.exists():
        hooks_json = load_json_file(config_path, on_error="default", default=None)
        if hooks_json is None:
            log.warning(f"{config_path_rel} could not be parsed — hooks registration not updated")
            return
        # Valid-but-non-dict JSON (e.g. [] or "x") must not crash the sync or
        # be silently overwritten — mirror the _read_existing_json_dict guard
        # in mcp_provider_config.py: warn + skip, file stays untouched.
        if not isinstance(hooks_json, dict):
            log.warning(
                f"{config_path_rel} is not a JSON object — hooks registration not updated"
            )
            return
    else:
        if not active_entries:
            return
        hooks_json: dict = {}

    # Strip stale/rewritten managed hooks (identified by top-level key = hook
    # name stem), keep every foreign (user-authored) top-level entry.
    # Provenance marker: underscore-prefixed top-level key that never collides
    # with a hook name (hook names are file stems like "orchestrator-guard";
    # `_registered_hook_stems` skips underscore-prefixed keys). It lets
    # `is_managed_artifact()` recognize the file as agent-meta's own product,
    # so the injection-drift scanner does not misread it as a foreign artifact
    # on the first post-sync scan (issue #802). Added before the write,
    # updated in place.
    hooks_json["_agent-meta"] = {"managed": "agent-meta managed — do not edit manually"}

    stale_names = {Path(s).stem for s in (previously_managed - now_managed)}
    rewritten_names = {e["name"] for e in active_entries}
    hooks_json = {
        k: v for k, v in hooks_json.items()
        if k in ("_agent-meta",) or (k not in stale_names and k not in rewritten_names)
    }

    for entry_meta in active_entries:
        event = entry_meta["event"]
        command = _antigravity_adapter_command(
            entry_meta["file"], hooks_dir_rel, config_path_rel
        )
        handler = {"type": "command", "command": command}
        if event in ANTIGRAVITY_FLAT_SHAPE_EVENTS:
            handlers = [handler]
        else:
            handlers = [{"matcher": "*", "hooks": [handler]}]
        # One top-level key per hook name, possibly with several events
        # (issue #1529: a hook may be registered for more than one event).
        # Merge instead of overwrite so the second event does not drop the
        # first; for the single-event case this is the identical assignment.
        existing = hooks_json.get(entry_meta["name"])
        if isinstance(existing, dict):
            existing[event] = handlers
        else:
            hooks_json[entry_meta["name"]] = {event: handlers}

    new_content = json.dumps(hooks_json, indent=2, ensure_ascii=False) + "\n"

    stale = previously_managed - now_managed
    if not stale and not active_entries:
        return  # no effective change

    if is_unchanged(config_path, new_content):
        log.note_unchanged(config_path_rel)
        return

    if is_absent_gitignored_target(config_path, dry_run):
        log.skip(config_path_rel, "absent (target root gitignored)")
        return

    if stale:
        log.action("UPDATE", config_path_rel,
                   f"removed stale hooks: {', '.join(sorted(stale_names))}")
    if active_entries:
        names = ", ".join(e["name"] for e in active_entries)
        log.action("UPDATE", config_path_rel, f"registered hooks: {names}")

    if not dry_run:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(config_path, new_content)


def _gemini_cli_adapter_command(
    target_filename: str,
    hooks_dir_rel: str,
    anchor: str = "",
) -> str:
    """Command string registered in settings.json for one Gemini CLI hook.

    Routes the call through the protocol adapter and appends the deployed hook
    filename as its argument: the adapter translates the CLI payload vocabulary
    to the Claude contract the hook scripts parse (issue #1430, PR C).
    Quoting/anchor semantics are `_hook_settings_command`'s -- one format
    definition, so writer and parser cannot drift apart."""
    return _hook_settings_command(
        f"{GEMINI_CLI_ADAPTER_SCRIPT} {target_filename}", hooks_dir_rel, anchor
    )


def _gemini_cli_adapter_handler(
    target_filename: str,
    hooks_dir_rel: str,
    anchor: str = "",
    exec_args_form: bool = False,
) -> dict:
    """Handler object for one Gemini CLI hook (string or exec form).

    Same one-format rule as `_gemini_cli_adapter_command`: the exec form is
    `_hook_settings_handler`'s, with the adapter and the deployed filename as
    separate argument-vector elements (issue #1533)."""
    return _hook_settings_handler(
        f"{GEMINI_CLI_ADAPTER_SCRIPT} {target_filename}",
        hooks_dir_rel,
        anchor,
        exec_args_form,
    )


def _update_gemini_cli_settings_hooks(
    project_root: Path,
    previously_managed: set[str],
    now_managed: set[str],
    active_entries: list[dict],
    log: SyncLog,
    dry_run: bool,
    provider_config: dict,
    exec_args_form: bool = False,
) -> None:
    """Merge managed hook entries into the Gemini CLI settings.json.

    Registration artifact for hook_protocol ``gemini-cli-settings-json``
    (issue #1430, PR C). ``settings.json`` is shared write state (MCP servers,
    context, user hooks), so this is a read-modify-write merge into the
    event-keyed shape::

        { "hooks": { "<CLI event>": [ {"hooks": [ {"type", "command"} ]} ] } }

    - Managed handlers are identified through `parse_hook_handler` (never an
      exact string; both the shell-string and the exec `command`+`args` form,
      issue #1533) and removed from every event list. Foreign handlers of a
      mixed entry stay, empty entries and empty events are dropped, and the
      top-level ``hooks`` key is always kept (``{}`` instead of removed,
      OQ-6) so the template's empty block survives.
    - Active entries are appended WITHOUT a ``matcher`` (CLI events have no
      tool matcher; the hook scripts gate on the tool name themselves) under
      the CLI event name from the profile's ``hook_event_map``. A missing or
      empty mapping warns and skips the hook instead of silently dropping it.
    - A foreign event value that is not a list is left untouched (warning);
      an active event that would have to write there is skipped.
    - Malformed JSON, a non-object document or a non-object ``hooks`` value
      warns and leaves the file untouched.
    """
    settings_rel = provider_config.get("settings_file")
    if not settings_rel:
        log.warning(
            "hooks: hook_protocol 'gemini-cli-settings-json' requires a "
            "'settings_file' key in config/ai-providers.yaml — "
            "hooks registration skipped"
        )
        return
    hooks_dir_rel = provider_config.get("hooks_dir", CLAUDE_HOOKS_DIR)
    event_map = provider_config.get("hook_event_map")
    if not isinstance(event_map, dict):
        # Every active event then hits the per-entry "no mapping" warning
        # below; stale managed entries are still cleaned up.
        event_map = {}

    settings_path = project_root / settings_rel
    all_managed = previously_managed | now_managed

    if not settings_path.exists() and not active_entries:
        return  # nothing to do

    if settings_path.exists():
        settings = load_json_file(settings_path, on_error="default", default=None)
        if settings is None:
            log.warning(f"{settings_rel} could not be parsed — hooks section not updated")
            return
        if not isinstance(settings, dict):
            log.warning(
                f"{settings_rel} is not a JSON object — hooks section not updated"
            )
            return
    else:
        # Unlike the Claude writer: no permissions block, the Gemini CLI
        # settings template has none.
        settings = {}

    hooks_section = settings.get("hooks", {})
    if not isinstance(hooks_section, dict):
        log.warning(
            f"{settings_rel}: 'hooks' is not a JSON object — hooks section not updated"
        )
        return

    def _is_managed_handler(handler: object) -> bool:
        if not isinstance(handler, dict):
            return False
        # Both documented handler forms (shell string and `command`+`args`,
        # issue #1533) go through the shared identity parser: a writer that
        # emits exec form must recognise its own previous output on re-sync,
        # otherwise it appends a duplicate entry every run.
        filename = parse_hook_handler(handler, hooks_dir_rel)
        return filename is not None and filename in all_managed

    for event_name in list(hooks_section.keys()):
        event_entries = hooks_section[event_name]
        if not isinstance(event_entries, list):
            log.warning(
                f"{settings_rel}: hooks.{event_name} is not a list — left untouched"
            )
            continue
        cleaned_entries = []
        for entry in event_entries:
            if not isinstance(entry, dict):
                cleaned_entries.append(entry)
                continue
            handlers = entry.get("hooks")
            if not isinstance(handlers, list):
                cleaned_entries.append(entry)
                continue
            kept = [h for h in handlers if not _is_managed_handler(h)]
            if not kept:
                continue  # empty entry
            if len(kept) != len(handlers):
                entry = {**entry, "hooks": kept}  # keep matcher + foreign fields
            cleaned_entries.append(entry)
        if cleaned_entries:
            hooks_section[event_name] = cleaned_entries
        else:
            del hooks_section[event_name]

    anchor = str(provider_config.get("hook-command-anchor", "") or "").rstrip("/")
    registered: list[str] = []
    for entry_meta in active_entries:
        event = entry_meta["event"]
        cli_event = event_map.get(event)
        if not isinstance(cli_event, str) or not cli_event:
            log.warning(
                f"hooks: no hook_event_map mapping for event '{event}' "
                f"({entry_meta['name']}) — hook not registered in {settings_rel}"
            )
            continue
        if cli_event in hooks_section and not isinstance(hooks_section[cli_event], list):
            # Already warned above; never overwrite a foreign non-list value.
            continue
        handler = _gemini_cli_adapter_handler(
            entry_meta["file"], hooks_dir_rel, anchor, exec_args_form)
        hooks_section.setdefault(cli_event, []).append({"hooks": [handler]})
        registered.append(entry_meta["name"])

    if hooks_section or "hooks" in settings:
        # OQ-6: keep the key (empty object), never pop it.
        settings["hooks"] = hooks_section

    if not settings:
        return  # nothing to write (e.g. missing file and no registered hook)

    new_content = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"

    if is_unchanged(settings_path, new_content):
        log.note_unchanged(settings_rel)
        return

    stale = previously_managed - now_managed
    if not stale and not active_entries:
        return  # no effective change: never rewrite (reformat) a foreign settings.json
    if not stale and not registered:
        # Active entries existed but none was registered (missing mapping or a
        # foreign non-list event value): only a re-serialization would differ.
        return

    if is_absent_gitignored_target(settings_path, dry_run):
        log.skip(settings_rel, "absent (target root gitignored)")
        return

    if stale:
        log.action("UPDATE", settings_rel,
                   f"removed stale hooks: {', '.join(Path(s).stem for s in sorted(stale))}")
    if registered:
        log.action("UPDATE", settings_rel, f"registered hooks: {', '.join(registered)}")

    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(settings_path, new_content)


def _strip_predecessor_settings_hooks(
    document: dict,
    managed: set[str],
    hooks_dir_rel: str,
    artifact_rel: str,
    log: SyncLog,
) -> None:
    """Remove managed handlers from a predecessor settings.json in place.

    Same identity rule as the writers: a handler is managed when
    `parse_hook_settings_command` (evaluated with the PREDECESSOR's
    hooks_dir) extracts a filename whose stem is listed in that surface's
    index. Foreign handlers, mixed entries and foreign event values stay.
    """
    hooks_section = document.get("hooks")
    if not isinstance(hooks_section, dict):
        return
    for event_name in list(hooks_section):
        event_entries = hooks_section[event_name]
        if not isinstance(event_entries, list):
            log.warning(
                f"{artifact_rel}: hooks.{event_name} is not a list — left untouched"
            )
            continue
        cleaned_entries = []
        for entry in event_entries:
            if not isinstance(entry, dict):
                cleaned_entries.append(entry)
                continue
            handlers = entry.get("hooks")
            if not isinstance(handlers, list):
                cleaned_entries.append(entry)
                continue
            kept = []
            for handler in handlers:
                if isinstance(handler, dict):
                    filename = parse_hook_handler(handler, hooks_dir_rel)
                    if filename is not None and Path(filename).stem in managed:
                        continue
                kept.append(handler)
            if not kept:
                continue  # empty entry
            if len(kept) != len(handlers):
                entry = {**entry, "hooks": kept}
            cleaned_entries.append(entry)
        if cleaned_entries:
            hooks_section[event_name] = cleaned_entries
        else:
            del hooks_section[event_name]


def _remove_predecessor_surface_files(
    project_root: Path, hooks_dir_rel: str, log: SyncLog, dry_run: bool
) -> None:
    """Drop the predecessor's managed indexes, their listed files and emptied dirs.

    Only files listed in an index are removed -- project-owned files in the
    same directories stay, and a directory is removed only when it became
    empty (#1430 IC-6, AC-1430-7).
    """
    from .hook_plugins import (  # noqa: PLC0415 - cycle
        HOOK_LIB_SUBDIR,
        RELEASE_GATES_SUBDIR,
    )
    from .io import record_pending_removal  # noqa: PLC0415 - cycle

    hooks_dir = project_root / hooks_dir_rel
    for subdir in ("", HOOK_LIB_SUBDIR, RELEASE_GATES_SUBDIR):
        directory = hooks_dir / subdir if subdir else hooks_dir
        index_path = directory / ".agent-meta-managed"
        if not index_path.exists():
            continue
        for line in index_path.read_text(encoding="utf-8").splitlines():
            name = line.strip()
            if not name:
                continue
            if name in (".", "..") or Path(name).name != name:
                # An index line is a bare filename; never follow it out of
                # the managed directory.
                log.warning(
                    f"{index_path.relative_to(project_root)}: entry {name!r} is "
                    "not a bare filename — left untouched"
                )
                continue
            listed = directory / name
            if not listed.exists():
                continue
            if not listed.is_file():
                # A directory (or other non-regular entry) is project state,
                # not a deployed hook script: unlinking it would abort the sync.
                log.warning(
                    f"{index_path.relative_to(project_root)}: entry {name!r} is "
                    "not a regular file — left untouched"
                )
                continue
            log.action("DELETE", str(listed.relative_to(project_root)),
                       "predecessor hook surface switched")
            if dry_run:
                record_pending_removal(listed)
            else:
                listed.unlink()
        log.action("DELETE", str(index_path.relative_to(project_root)),
                   "predecessor hook surface switched")
        if dry_run:
            record_pending_removal(index_path)
        else:
            index_path.unlink()
    if dry_run:
        return
    for subdir in (HOOK_LIB_SUBDIR, RELEASE_GATES_SUBDIR, ""):
        directory = hooks_dir / subdir if subdir else hooks_dir
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()


def _cleanup_predecessor_artifact(
    project_root: Path,
    artifact_rel: str,
    hooks_dir_rel: str,
    kind: str,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Clean one predecessor registration artifact (``settings`` or ``hooks-file``)."""
    artifact_path = project_root / artifact_rel
    if not artifact_path.exists():
        return  # the predecessor surface was never rendered in this project
    document = load_json_file(artifact_path, on_error="default", default=None)
    if document is None:
        log.warning(
            f"{artifact_rel} could not be parsed — predecessor hooks not cleaned up"
        )
        return
    if not isinstance(document, dict):
        log.warning(
            f"{artifact_rel} is not a JSON object — predecessor hooks not cleaned up"
        )
        return
    index_path = project_root / hooks_dir_rel / ".agent-meta-managed"
    if not index_path.exists():
        if kind == "settings" and not document.get("hooks"):
            # settings.json is shared write state (MCP servers, context): it
            # exists without a hook registration ever having been written
            # here. Nothing could be managed -- no warning, no deletion.
            return
        log.warning(
            f"hooks: predecessor index {hooks_dir_rel}/.agent-meta-managed is "
            f"missing — {artifact_rel} left unchanged"
        )
        return
    managed = {
        Path(line.strip()).stem
        for line in index_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }

    if kind == "settings":
        _strip_predecessor_settings_hooks(
            document, managed, hooks_dir_rel, artifact_rel, log)
        # settings.json is shared write state: the hooks key stays (`{}` when
        # empty) and the file itself is never deleted.
        registration_remains = bool(document.get("hooks"))
    else:
        for key in [k for k in document
                    if k != "_agent-meta" and Path(k).stem in managed]:
            del document[key]
        if not any(k != "_agent-meta" and Path(k).stem in managed for k in document):
            document.pop("_agent-meta", None)
        registration_remains = any(not str(k).startswith("_") for k in document)
        if not registration_remains:
            log.action("DELETE", artifact_rel, "predecessor hook surface switched")
            if dry_run:
                from .io import record_pending_removal  # noqa: PLC0415 - cycle

                record_pending_removal(artifact_path)
            else:
                artifact_path.unlink()
            _remove_predecessor_surface_files(project_root, hooks_dir_rel, log, dry_run)
            return

    new_content = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if is_unchanged(artifact_path, new_content):
        log.note_unchanged(artifact_rel)
    else:
        log.action("UPDATE", artifact_rel, "removed predecessor hook registrations")
        if dry_run:
            from .io import record_pending  # noqa: PLC0415 - cycle

            record_pending(artifact_path, new_content)
        else:
            write_atomic(artifact_path, new_content)

    if not registration_remains:
        _remove_predecessor_surface_files(project_root, hooks_dir_rel, log, dry_run)


def _cleanup_predecessor_hook_surface(
    agent_meta_root: Path,
    project_root: Path,
    provider: str,
    config: dict,
    current_entry: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Remove the managed hook surface of the profile selected before a switch.

    ``provider-options.<Provider>.surface-profile`` can move a provider to a
    different hooks_dir and/or registration artifact (#1431 registry,
    #1430 IC-6). Without cleanup the old artifact keeps registering hooks
    that run twice, and the old hooks_dir keeps scripts no surface reads.

    Every OTHER declared profile plus the block default is a candidate. A
    candidate is skipped when it resolves to the current (artifact,
    hooks_dir) pair. Its artifact is only touched when it exists, its own
    ``.agent-meta-managed`` index is readable and the artifact is a JSON
    object -- a missing index or a malformed artifact warns and deletes
    nothing. Only stems listed in that index are removed; foreign
    registrations, files and indexes stay (AC-1430-7).

    Registry and surface helpers are imported locally (cycle pattern, see
    sync_hooks); the registry is read WITHOUT the project overlay so a
    candidate is always the profile's own declaration.
    """
    from .providers import load_providers_config  # noqa: PLC0415 - cycle
    from .surface_view import (  # noqa: PLC0415 - cycle
        declared_surface_profiles,
        effective_entry,
        selected_surface_profile,
    )

    registry = load_providers_config(agent_meta_root)
    provider_entry = registry.get(provider) if isinstance(registry, dict) else None
    if not isinstance(provider_entry, dict):
        return
    profiles = declared_surface_profiles(provider_entry)
    if not profiles:
        return
    selected = selected_surface_profile(provider, config, provider_entry)
    if selected is None:
        return

    current_artifact = (
        current_entry.get("hooks_config_file") or current_entry.get("settings_file")
    )
    current_hooks_dir = current_entry.get("hooks_dir", CLAUDE_HOOKS_DIR)

    seen: set[tuple] = set()
    for name in [*profiles, None]:  # every other profile + block default
        if name == selected:
            continue
        entry = effective_entry(provider_entry, name)
        artifact_rel = entry.get("hooks_config_file") or entry.get("settings_file")
        if not artifact_rel:
            continue
        hooks_dir_rel = entry.get("hooks_dir", CLAUDE_HOOKS_DIR)
        key = (artifact_rel, hooks_dir_rel)
        if key == (current_artifact, current_hooks_dir) or key in seen:
            continue
        seen.add(key)
        kind = (
            "settings"
            if artifact_rel == entry.get("settings_file")
            and not entry.get("hooks_config_file")
            else "hooks-file"
        )
        _cleanup_predecessor_artifact(
            project_root, artifact_rel, hooks_dir_rel, kind, log, dry_run)


# Registration writer per hook_protocol (issue #674 Phase 3.1). Keys are
# `hook_protocol` values from config/ai-providers.yaml — NOT provider names —
# per the provider-agnostic syncer policy: a new provider speaking an already
# implemented protocol needs zero Python changes. A MISSING protocol falls back
# to the legacy Claude settings.json writer (which the #630 protocol-revocation
# cleanup path relies on for has_hooks providers without a verified
# hook_protocol, e.g. Mammouth/Codex); a set-but-UNKNOWN protocol warns and
# writes nothing (issue #1252).
#
# Known limitation: if an adapter-based hook_protocol (e.g. antigravity-hooks-json)
# is ever revoked, the fallback cleanup deletes stale files but leaves registration
# keys in hooks_config_file (degraded-but-safe; warnings may reference settings.json wording).
_HOOK_REGISTRATION_WRITERS: dict = {
    "claude-code-json": _update_settings_hooks,
    "antigravity-hooks-json": _update_antigravity_hooks_json,
    GEMINI_CLI_HOOK_PROTOCOL: _update_gemini_cli_settings_hooks,
}


def _strict_enabled(value, key: str, log) -> bool:
    """Only a real bool ``true`` enables; anything else warns + disables (#1155).

    A quoted ``"true"``/``"false"`` must neither silently enable nor silently
    disable — same explicit-warning convention as ``_normalize_auto_commit_mode``.
    """
    if not isinstance(value, bool):
        log.warning(f"{key}: expected true/false (bool), got {value!r} "
                    f"({type(value).__name__}) — treated as disabled")
    return value is True


def sync_hooks(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str = "Claude",
    provider_config: dict | None = None,
    emit_viz_source_warning: bool = True,
    provider_capabilities: dict | None = None,
) -> None:
    """Copy hook scripts from agent-meta/hooks/ layers to the provider hooks directory.

    Layer priority (same as rules and agents):
      2-platform  >  1-generic  >  0-external

    All hook scripts are always copied (like rules — no opt-in needed for the file).
    Registration in settings.json is opt-in per project:

      .meta-config/project.yaml:
        hooks: { dod-push-check: { enabled: true } }

    ``provider_capabilities`` is this provider's entry from
    config/provider-capabilities.yaml (loaded from *agent_meta_root* when
    omitted). It gates both the additional hook events a hook declares via
    ``# extra_events:`` and a hook's base event when it declares
    ``# event_capability:`` (issues #1529/#1530) -- default off, so an
    un-opted provider keeps the byte-identical legacy registration.

    Stale managed hooks (tracked in <hooks_dir>/.agent-meta-managed) are deleted.
    Project-owned hook scripts (not in .agent-meta-managed) are never touched.

    Note: hooks/1-generic/pre-release-check.sh is a plain top-level hook like
    any other (copied here as-is, no special-cased placeholders). It is a
    pure dispatcher for the release-gates/ plugin directory — see
    hook_plugins.py::sync_release_gates() for the gate scripts it runs at
    release time.
    """
    pc = (provider_config or {}).get(provider, {})
    if provider_capabilities is None:
        provider_capabilities = load_provider_capabilities(agent_meta_root).get(provider, {})
    hooks_dir_rel = pc.get("hooks_dir", CLAUDE_HOOKS_DIR)
    settings_file_rel = pc.get("settings_file", ".claude/settings.json")
    hook_command_anchor = str(pc.get("hook-command-anchor", "") or "").rstrip("/")
    # Exec form for registered handlers (issue #1533): command + args array
    # instead of one shell string, so a path placeholder needs no quoting.
    # Strict bool opt-in per provider capability, default off -> the legacy
    # shell-form registration stays byte-identical.
    exec_args_form = provider_capability_flag_enabled(provider_capabilities, "hook-exec-args-form")

    platforms = config.get("platforms", [])
    sources = collect_hook_sources(agent_meta_root, platforms)
    known_hooks = {Path(name).stem for _, name in sources}
    for name in config.get("hooks", {}):
        if known_hooks and name not in known_hooks:
            log.warning(f"hooks.{name}: unknown hook name — no hook script "
                        "with this name exists, entry ignored")

    target_dir = project_root / hooks_dir_rel
    managed_index_path = target_dir / ".agent-meta-managed"

    # has_hooks: true alone does not mean this provider's hook event/payload
    # model is verified to match the contract these scripts are written
    # against (issue #630) — provider_hooks_supported() also requires a
    # matching hook_protocol. If protocol support was revoked/never granted,
    # deploy nothing new but still fall through to the cleanup logic below so
    # any PREVIOUSLY deployed hooks/settings.json entries get removed instead
    # of silently going stale forever. Only gated when a real provider_config
    # was supplied -- direct/low-level callers without one (e.g. unit tests)
    # keep the pre-#630 always-deploy behavior, matching the provider="Claude"
    # default.
    if provider_config is not None and not provider_hooks_supported(pc):
        if sources:
            log.note("hooks", f"{provider}: has_hooks=true but no verified "
                               "hook_protocol (issue #630) — not deploying hooks, "
                               "cleaning up any previously deployed ones")
        sources = []

    if not sources and not managed_index_path.exists():
        return

    previously_managed: set[str] = set()
    if managed_index_path.exists():
        for line in managed_index_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                previously_managed.add(line.strip())

    now_managed: set[str] = set()
    project_hooks_cfg = config.get("hooks", {})
    active_entries: list[dict] = []

    # Viz mode: conditional hooks (viz-log) are only managed when viz is enabled
    # and mode is dynamic/full.
    viz_cfg = config.get("viz", {})
    viz_enabled = _strict_enabled(viz_cfg.get("enabled", False), "viz.enabled", log)
    viz_mode = viz_cfg.get("mode", "off")
    event_source = parse_event_source(viz_cfg.get("event_source"), log)
    # viz.event_source is authoritative for viz-log (spec #1479, D5, shared
    # with the consistency check via viz_log_required): only `hook` registers
    # the PreToolUse hook; `mcp`/`none` keep the script deployed (D6).
    # Default `hook` stays behaviour-identical EXCEPT the documented cases in
    # spec Rev. 1.5 AC-1479.3: viz off or mode off|static combined with an
    # explicit hooks.viz-log.enabled: true (Vorrang table row 1/2 — no longer
    # registered) and the corrected hook header comment.
    viz_active = viz_log_required(config)

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    for source_path, output_name in sources:
        target_path = safe_path(target_dir, output_name)
        source_content = source_path.read_text(encoding="utf-8")
        # Hook scripts get no general {{VARIABLE}} substitution (unlike
        # agents/rules) -- only the placeholders below are rendered, each one
        # because the hook needs a value that only the syncer can resolve
        # deterministically per provider (never a provider-name branch in the
        # script itself).
        source_content = source_content.replace("{{AGENT_META_PROVIDER}}", provider)
        # Issue #1151 F6-05: whether this provider's hook payload carries a
        # harness-set agent_id (capability flag, never a provider-name branch).
        # orchestrator-guard-impl.sh only distrusts a main-thread sentinel
        # when this is "true".
        source_content = source_content.replace(
            "{{AGENT_META_HOOK_AGENT_ID}}",
            "true" if provider_has_capability(pc, "hook-agent-id") else "false")
        # Issue #1210: harness-set role field (`agent_type`) capability. The
        # guard only cross-checks a self-declared sentinel when this is "true";
        # config-driven, never a provider-name branch (provider-agnostic).
        source_content = source_content.replace(
            "{{AGENT_META_HOOK_ROLE_FIELD}}",
            "true" if provider_has_capability(pc, "hook-role-field") else "false")
        # Issue #1530: provider-scoped paths a lifecycle hook needs at runtime
        # (SessionStart pending tasks, SubagentStart role extension). Rendered
        # per provider from ai-providers.yaml -- no provider-name branch and no
        # runtime config lookup in the hook. Same placeholder names as the
        # agent/rule render.
        source_content = source_content.replace(
            "{{PENDING_TASKS_FILE}}",
            str(pc.get("pending_tasks_file", f".{provider.lower()}/pending-tasks.md")))
        source_content = source_content.replace(
            "{{EXTENSION_DIR}}",
            str(pc.get("extension_dir", f".{provider.lower()}/3-project")))
        meta = parse_hook_metadata(source_content)
        layer = source_path.parts[-2]
        hook_stem = Path(output_name).stem


        # `protocol:` is descriptive only; `hook_protocol:` scopes deployment.
        # Legacy provider filter (deprecated, issue #1528): kept so hooks in
        # external projects that still declare `# provider: <Name>` behave as
        # before. New hooks declare `# requires:` instead.
        hook_provider = meta.get("provider", "")
        if hook_provider and hook_provider != provider:
            log.skip(str(target_path.relative_to(project_root)),
                     f"provider-specific hook ({hook_provider} only)")
            continue

        # Contract requirements (issue #1528): `# requires:` replaces the
        # provider-name header with what the hook actually needs -- a
        # hook_protocol value or `capability:<name>`. A hook is deployed only
        # where every requirement is met.
        missing = [req for req in hook_requirements(meta)
                   if not hook_requirement_met(req, pc)]
        if missing:
            log.skip(str(target_path.relative_to(project_root)),
                     f"requirement not met ({', '.join(missing)})")
            continue

        # Protocol-scoped artifact: a script declaring `hook_protocol` is only
        # meaningful where the provider registers hooks through that same
        # contract (e.g. antigravity-json-adapter.sh for antigravity-hooks-json).
        # Deploying it elsewhere would ship a never-executed file (issue #808).
        declared_protocol = meta.get("hook_protocol", "")
        if declared_protocol and declared_protocol != pc.get("hook_protocol"):
            log.skip(str(target_path.relative_to(project_root)),
                     f"protocol-specific script ({declared_protocol} only)")
            continue

        rel_out = str(target_path.relative_to(project_root))
        rel_source = f"hooks/{layer}/{source_path.name}"
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if write_checked(target_path, source_content, log, rel_source, dry_run=dry_run):
                log.action("COPY", rel_out, rel_source)
            else:
                log.note_unchanged(rel_out)
        except Exception as exc:
            log.warning(f"Failed to deploy hook {rel_out}: {exc}")
            continue
        # Only a successful deploy is managed: a failed one must not be
        # recorded in .agent-meta-managed (it is retried, and a stale entry
        # would keep the half-deployed file alive forever).
        now_managed.add(output_name)

        # Post-write verification: confirm hook file exists on disk
        if not dry_run and not target_path.exists():
            log.warning(
                f"Hook file {rel_out} was not created — "
                f"check filesystem permissions. "
                f"Registered command 'bash {hooks_dir_rel}/{output_name}' "
                f"will fail with 'No such file or directory'."
            )

        # Helper scripts (no `# hook:` header — e.g. the *-impl.sh scripts
        # sourced by a wrapper hook, or antigravity-json-adapter.sh) are copied
        # because a registered hook needs them, but they are never registered
        # as standalone hooks themselves (issue #808). Reporting them as
        # "not enabled — add hooks:{...}" was misleading: they have no
        # registration path by design.
        if not meta.get("hook"):
            log.note(rel_out,
                     "copied (helper — invoked by another hook, not registered)")
            continue

        # viz.event_source is authoritative for viz-log (spec #1479, D5). The
        # contradiction warning fires only when the source is really `mcp` or
        # `none`: with viz disabled the Vorrang table says `event_source` is not
        # evaluated, so blaming `hook` there would be wrong. Suppressed under
        # `--check` (AC-1479.7d: output stays byte-identical).
        viz_log_inactive_reason: str | None = None
        if hook_stem == "viz-log":
            is_enabled = viz_active
            if not is_enabled:
                if not viz_enabled:
                    viz_log_inactive_reason = "viz.enabled is false"
                elif viz_mode not in ("dynamic", "full"):
                    viz_log_inactive_reason = (
                        f"viz.mode {viz_mode!r} is not dynamic/full")
                else:
                    viz_log_inactive_reason = f"event_source: {event_source}"
                viz_log_cfg = project_hooks_cfg.get("viz-log")
                if (emit_viz_source_warning and event_source != "hook"
                        and isinstance(viz_log_cfg, dict)
                        and viz_log_cfg.get("enabled") is True):
                    log.warning(
                        "hooks.viz-log.enabled: true has no effect — "
                        f"viz.event_source {event_source!r} is authoritative "
                        "for the viz-log hook (registered only with event_source: "
                        "hook, viz.enabled true and mode dynamic/full)"
                    )
        else:
            enabled_by_default = meta.get("enabled_by_default", "false").lower() == "true"
            is_enabled, invalid_value = resolve_hook_enabled(
                project_hooks_cfg, hook_stem, enabled_by_default,
            )
            if invalid_value:
                raw = project_hooks_cfg.get(hook_stem, {}).get("enabled")
                log.warning(
                    f"hooks.{hook_stem}.enabled: expected true/false (bool), got {raw!r} "
                    f"({type(raw).__name__}) — treated as disabled"
                )

        event = meta.get("event", "PreToolUse")
        if is_enabled and event in NON_RUNTIME_HOOK_EVENTS:
            # `Manual` is not a native runtime event: this hook is invoked
            # explicitly (e.g. by the release agent) and must never be written
            # into settings.json as an event bucket the harness never fires
            # (issue #808). The script is still deployed.
            log.note(rel_out,
                     f"copied (manual hook — run explicitly, not registered as '{event}')")
        elif is_enabled:
            command = _hook_settings_command(
                output_name, hooks_dir_rel, hook_command_anchor)
            artifact_rel = pc.get("hooks_config_file") or settings_file_rel
            # Capability-gated events (issues #1529/#1530): the shared helper
            # decides, so the writer and the drift check can never disagree.
            event_capability = hook_event_capability(meta)
            base_registered, extra_registrations = hook_registered_events(
                meta, provider_capabilities)
            if base_registered:
                active_entries.append({
                    "name": hook_stem,
                    "event": event,
                    "matcher": meta.get("matcher", ""),
                    "command": command,
                    # Deployed filename — the protocol-specific registration
                    # writers build their own command strings from it (the
                    # Antigravity writer routes every hook through the
                    # translating adapter, issue #674 Phase 3.1).
                    "file": output_name,
                })
                log.note(str(target_path.relative_to(project_root)),
                         f"registered in {artifact_rel} (event: {event})")
            else:
                log.note(str(target_path.relative_to(project_root)),
                         f"copied (base event {event} not registered) — capability "
                         f"{event_capability} is not enabled")
            # Additional events (issue #1529): the matcher is per event -- the
            # base matcher filters the base event's field and must never leak
            # into a different event's matcher.
            for extra_event, extra_matcher, capability in extra_registrations:
                active_entries.append({
                    "name": hook_stem,
                    "event": extra_event,
                    "matcher": extra_matcher,
                    "command": command,
                    "file": output_name,
                })
                log.note(str(target_path.relative_to(project_root)),
                         f"registered in {artifact_rel} "
                         f"(event: {extra_event}, capability: {capability})")
        elif event in NON_RUNTIME_HOOK_EVENTS:
            # Not a runtime hook and not enabled: it has no settings.json
            # registration path at all — invoked explicitly instead.
            log.note(rel_out,
                     f"copied (manual hook — run explicitly; not a runtime '{event}' hook)")
        else:
            if viz_log_inactive_reason is not None:
                # Naming the real cause instead of the generic opt-in advice:
                # `hooks.viz-log.enabled: true` is exactly what the adjacent
                # warning declares ineffective for viz-log (spec #1479, D5).
                # Always emitted — even under `--check`; only the warning is
                # suppressed there (spec Rev. 1.5, AC-1479.7d).
                log.note(rel_out,
                         f"copied (not registered) — {viz_log_inactive_reason}")
            else:
                log.note(str(target_path.relative_to(project_root)),
                         f"copied (not enabled) — add \"hooks\": {{\"{hook_stem}\": {{\"enabled\": true}}}} to activate")

    # Remove stale hook scripts
    if target_dir.exists():
        for existing in sorted(target_dir.glob("*.sh")):
            if existing.name not in now_managed and existing.name in previously_managed:
                log.action("DELETE", str(existing.relative_to(project_root)),
                           "hook removed from agent-meta sources")
                if dry_run:
                    # #1475/B4: model the removal for a measuring caller.
                    from .io import record_pending_removal  # noqa: PLC0415 - cycle

                    record_pending_removal(existing)
                else:
                    existing.unlink()

    # Update .agent-meta-managed index. Also rewritten (to empty) when
    # now_managed is empty but previously_managed was not (issue #630
    # protocol-revocation cleanup) so the index doesn't keep listing files
    # that were just deleted by the stale-hook-script pass above.
    index_text = "\n".join(sorted(now_managed)) + ("\n" if now_managed else "")
    if dry_run:
        if now_managed or previously_managed:
            # #1475/B2: record the index the run would have written, so newly
            # deployed hooks are visible to the measurement.
            from .io import record_pending  # noqa: PLC0415 - avoids a cycle

            record_pending(managed_index_path, index_text)
    elif now_managed or previously_managed:
        write_atomic(managed_index_path, index_text)

    # A surface switch (#1430, IC-6) leaves the predecessor profile's
    # registration artifact, indexes and scripts behind: hooks would run twice
    # and scripts no surface reads would go stale. Only providers that declare
    # surface profiles have a predecessor surface; the helper itself is a
    # no-op when no profile is selected.
    if pc.get("surface-profiles"):
        _cleanup_predecessor_hook_surface(
            agent_meta_root, project_root, provider, config, pc, log, dry_run)

    # Merge hooks into the provider's registration artifact. The writer is
    # selected by `hook_protocol` (dispatch table above — never a provider
    # name): the Claude contract registers in settings.json, the Antigravity
    # contract in its hooks.json (issue #674 Phase 3.1).
    proto = pc.get("hook_protocol")
    registration_writer = _HOOK_REGISTRATION_WRITERS.get(proto)
    if registration_writer is None and proto:
        # Issue #1252: a set-but-unknown protocol must never use the Claude writer.
        log.warning(f"hooks: unknown hook_protocol {proto!r} for provider "
                    f"'{provider}' — no registration written")
        return
    if registration_writer is None:
        registration_writer = _update_settings_hooks
    if registration_writer is _update_settings_hooks:
        registration_writer(
            project_root, previously_managed, now_managed, active_entries, log, dry_run,
            settings_path_rel=settings_file_rel,
            hooks_dir=hooks_dir_rel,
            hook_command_anchor=hook_command_anchor,
            exec_args_form=exec_args_form,
        )
    else:
        registration_writer(
            project_root, previously_managed, now_managed, active_entries, log, dry_run,
            provider_config=pc,
            exec_args_form=exec_args_form,
        )

    # Final verification: check all registered hook files exist on disk
    if not dry_run:
        # Name the artifact the entries were actually registered in: a
        # hooks.json-protocol provider must not be told to look at
        # settings.json (ID 130).
        registration_artifact_rel = pc.get("hooks_config_file") or settings_file_rel
        for entry in active_entries:
            # "file" is the deployed filename for every registration; the
            # command parser stays as a fallback for direct writer callers.
            filename = entry.get("file") or parse_hook_settings_command(
                entry.get("command", ""), hooks_dir_rel)
            if not filename:
                continue
            hook_file = project_root / hooks_dir_rel / filename
            if not hook_file.exists():
                log.warning(
                    f"Hook '{entry['name']}' is registered in {registration_artifact_rel} "
                    f"but {hooks_dir_rel}/{hook_file.name} does not exist — "
                    f"the hook will fail at runtime. "
                    f"Re-run sync.py to deploy the missing hook file."
                )


def create_hook(
    project_root: Path,
    name: str,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Create .claude/hooks/<name>.sh from template (never overwrites).

    The created file is a project-owned hook — it will never be touched by sync.py
    (not added to .agent-meta-managed).  To register it in settings.json, add
    it to .meta-config/project.yaml:  hooks: <name>: enabled: true
    """
    if not name.endswith(".sh"):
        name = f"{name}.sh"
    target_path = safe_path(project_root, CLAUDE_HOOKS_DIR, name)

    if target_path.exists():
        log.skip(str(target_path.relative_to(project_root)),
                 "hook already exists — edit it manually")
        return

    stem = Path(name).stem
    description = f"{stem.replace('-', ' ').replace('_', ' ').title()} hook"
    content = HOOK_TEMPLATE_SH % {"stem": stem, "description": description}

    log.action("CREATE", str(target_path.relative_to(project_root)),
               f"--create-hook {stem}")
    if not dry_run:
        # D8 (#961): the same LF-deterministic, crash-safe write as the sync
        # path. A text-mode ``write_text`` translates ``\n`` to ``os.linesep``,
        # so the created hook would land as CRLF on Windows and fail at runtime
        # with ``$'\r': command not found``. ``write_atomic`` opens with
        # ``newline="\n"`` and creates the parent directory itself.
        write_atomic(target_path, content)
