"""OpenCode native MCP deny writer (issue #1707).

OpenCode's permission action for an MCP tool is ``<server>_<tool>`` with
resource ``*`` (https://opencode.ai/docs/permissions). v2 documents carry
ordered ``permissions: [{action, resource, effect}]`` triples; v1 documents
carry the equivalent flat ``permission: {<action>: <effect>}`` map. Names keep
letters, digits, ``_`` and ``-``; every other character becomes ``_``.

The writer is selected by the declared ``isolation-mechanism`` in
``mcp_deny.py`` and consumes the same ``mcp__<server>__<tool>`` rule list as the
Claude surface. Managed entries are tracked in the shared OpenCode state file
(``.opencode/agent-meta-state.json``, namespace ``mcp-deny``) so sibling
namespaces survive and stale rules are removed on the next sync.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .io import read_json_lenient, safe_path, write_checked
from .log import SyncLog

#: Canonical MCP tool namespace (same source as the Claude surface).
MCP_TOOL_PREFIX = "mcp__"
#: Namespace in the shared OpenCode state file — disjoint from isolation/gate.
MCP_DENY_STATE_KEY = "mcp-deny"
#: OpenCode MCP action name contract (https://opencode.ai/docs/permissions).
_ACTION_INVALID_RE = re.compile(r"[^A-Za-z0-9_-]")
_PERMISSION_KEY = "permission"
_PERMISSIONS_KEY = "permissions"
_DENY_RESOURCE = "*"
_DENY_EFFECT = "deny"


def normalize_opencode_mcp_name(name: str) -> str:
    """Normalize one MCP server/tool name to an OpenCode action segment."""
    return _ACTION_INVALID_RE.sub("_", str(name))


def opencode_mcp_tool_action(rule: str) -> str | None:
    """Map a canonical ``mcp__<server>__<tool>`` rule to the OpenCode action.

    Returns ``None`` for a malformed rule instead of guessing a name.
    """
    if not isinstance(rule, str) or not rule.startswith(MCP_TOOL_PREFIX):
        return None
    rest = rule[len(MCP_TOOL_PREFIX):]
    server, sep, tool = rest.partition("__")
    if not sep or not server or not tool:
        return None
    return (
        f"{normalize_opencode_mcp_name(server)}_"
        f"{normalize_opencode_mcp_name(tool)}"
    )


def _entry_of(provider_config: dict, provider: str) -> dict:
    """Return *provider*'s entry from a registry or a single provider entry."""
    if not isinstance(provider_config, dict):
        return {}
    entry = provider_config.get(provider)
    if isinstance(entry, dict):
        return entry
    if any(
        key in provider_config
        for key in ("settings_file", "isolation-mechanism", "mcp-config", "agent-transform")
    ):
        return provider_config
    return {}


def opencode_v2_active(provider_config: dict, provider: str) -> bool:
    """True when the resolved OpenCode document uses the v2 permissions list."""
    from . import opencode_v2_config

    if opencode_v2_config.v2_active(provider_config, provider):
        return True
    entry = _entry_of(provider_config, provider)
    mcp_config = entry.get("mcp-config")
    return (
        isinstance(mcp_config, dict)
        and mcp_config.get("format") == opencode_v2_config.V2_MCP_FORMAT
    )


def opencode_state_path(project_root: Path, provider_config: dict) -> Path:
    """The shared OpenCode state file, derived through the existing owner helper."""
    from . import isolation, opencode_v2_config

    root = Path(project_root)
    try:
        state_path = opencode_v2_config.opencode_state_path(root, provider_config)
        rel = state_path.relative_to(root)
        return safe_path(root, rel)
    except (ValueError, OSError):
        return safe_path(root, isolation._OPENCODE_STATE_FILE)


def _load_json_object(path: Path) -> dict | None:
    if not path.exists():
        return {}
    data = read_json_lenient(path)
    return data if isinstance(data, dict) else None


def _action_rules(rules: list[str]) -> list[tuple[str, str]]:
    """Ordered unique ``(rule, action)`` pairs from canonical deny rules."""
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for rule in rules:
        action = opencode_mcp_tool_action(rule)
        if action is None or action in seen:
            continue
        seen.add(action)
        pairs.append((rule, action))
    return pairs


def _previous_actions(previous_rules: list[str]) -> list[str]:
    """Ordered unique OpenCode actions recorded by an earlier sync."""
    actions: list[str] = []
    for rule in previous_rules:
        action = opencode_mcp_tool_action(rule)
        if action is not None and action not in actions:
            actions.append(action)
    return actions


def _permission_triple(entry: object) -> tuple | None:
    if not isinstance(entry, dict):
        return None
    action = entry.get("action")
    resource = entry.get("resource")
    effect = entry.get("effect")
    if all(isinstance(part, str) and part for part in (action, resource, effect)):
        return (action, resource, effect)
    return None


def _remove_v1_rules(existing: dict, actions: list[str]) -> bool:
    """Remove previously managed flat ``permission`` keys from *existing*."""
    permission = existing.get(_PERMISSION_KEY)
    if not isinstance(permission, dict):
        return False
    changed = False
    for action in actions:
        if permission.get(action) == _DENY_EFFECT:
            permission.pop(action, None)
            changed = True
    if changed:
        if permission:
            existing[_PERMISSION_KEY] = permission
        else:
            existing.pop(_PERMISSION_KEY, None)
    return changed


def _remove_last_v2_triple(permissions: list, triple: tuple) -> bool:
    """Remove the last exact occurrence of *triple*; True when removed."""
    for index in range(len(permissions) - 1, -1, -1):
        if _permission_triple(permissions[index]) == triple:
            del permissions[index]
            return True
    return False


def _has_v2_triple(permissions: list, triple: tuple) -> bool:
    """True when an exact *triple* occurrence exists in *permissions*."""
    return any(_permission_triple(item) == triple for item in permissions)


def _v2_deny_effective(permissions: list, action: str) -> bool:
    """True when a global deny for *action* survives last-match-wins.

    A later entry for the same action overrides the deny: with resource
    ``*``/``**`` for every resource, with a narrower resource at least for
    that one. The deny therefore only counts as effective while it is the
    last entry for the action.
    """
    last_deny: int | None = None
    last_any: int | None = None
    for index, entry in enumerate(permissions):
        triple = _permission_triple(entry)
        if triple is None or triple[0] != action:
            continue
        last_any = index
        if triple[1] in (_DENY_RESOURCE, "**") and triple[2] == _DENY_EFFECT:
            last_deny = index
    return last_deny is not None and last_deny == last_any


def _remove_v2_rules(existing: dict, actions: list[str]) -> bool:
    """Remove previously managed ``permissions[]`` triples from *existing*."""
    permissions = existing.get(_PERMISSIONS_KEY)
    if not isinstance(permissions, list):
        return False
    wanted = {
        (action, _DENY_RESOURCE, _DENY_EFFECT)
        for action in actions
    }
    changed = False
    for triple in wanted:
        for index in range(len(permissions) - 1, -1, -1):
            if _permission_triple(permissions[index]) == triple:
                del permissions[index]
                changed = True
                break
    if changed:
        if permissions:
            existing[_PERMISSIONS_KEY] = permissions
        else:
            existing.pop(_PERMISSIONS_KEY, None)
    return changed


def _merge_v1(
    existing: dict,
    pairs: list[tuple[str, str]],
    previous_actions: list[str],
    log: SyncLog,
) -> tuple[bool, list[str] | None]:
    """Merge the flat v1 ``permission`` map; ``None`` rules = data-loss skip."""
    permission = existing.get(_PERMISSION_KEY)
    if permission is None:
        permission = {}
    elif not isinstance(permission, dict):
        log.warning(
            "mcp-deny: OpenCode permission is not an object — skipping to avoid data loss",
        )
        return False, None
    changed = _remove_v1_rules(existing, previous_actions)
    permission = existing.get(_PERMISSION_KEY)
    if not isinstance(permission, dict):
        permission = {}
    for _rule, action in pairs:
        if permission.get(action) != _DENY_EFFECT:
            permission[action] = _DENY_EFFECT
            changed = True
    if permission:
        existing[_PERMISSION_KEY] = permission
    else:
        existing.pop(_PERMISSION_KEY, None)
    return changed, [rule for rule, _ in pairs]


def _merge_v2(
    existing: dict,
    pairs: list[tuple[str, str]],
    previous_actions: list[str],
    log: SyncLog,
) -> tuple[bool, list[str] | None]:
    """Merge the ordered v2 ``permissions[]`` list; ``None`` rules = skip.

    Merge is idempotent: a managed deny triple that is already present and
    still effective (no later rule overrides its action) stays in place, so a
    second sync or a dry-run does not reorder the list. Stale managed triples
    are removed, missing triples are appended once, and a managed triple that a
    later allow (or a removed/overridden occurrence) cancelled is re-appended
    at the END of the global list (last match wins). Unmanaged user triples are
    preserved; an identical user deny is only claimed when a later rule would
    otherwise cancel it.
    """
    permissions = existing.get(_PERMISSIONS_KEY)
    if permissions is None:
        permissions = []
    elif isinstance(permissions, list):
        permissions = list(permissions)
    else:
        log.warning(
            "mcp-deny: OpenCode permissions is not a list — skipping to avoid data loss",
        )
        return False, None
    original = list(permissions)

    wanted_triples = [
        (action, _DENY_RESOURCE, _DENY_EFFECT) for _rule, action in pairs
    ]
    previous_triples = [
        (action, _DENY_RESOURCE, _DENY_EFFECT) for action in previous_actions
    ]
    previous_set = set(previous_triples)
    wanted_set = set(wanted_triples)

    # Remove stale managed triples (rules no longer wanted).
    for triple in previous_triples:
        if triple not in wanted_set:
            _remove_last_v2_triple(permissions, triple)

    # Keep still-wanted managed triples in place when their deny is effective;
    # drop the tracked occurrence when missing or cancelled by a later rule so
    # the loop below re-appends it at the list end.
    kept_managed: set[tuple] = set()
    for triple in wanted_triples:
        if triple not in previous_set:
            continue
        if (
            _has_v2_triple(permissions, triple)
            and _v2_deny_effective(permissions, triple[0])
        ):
            kept_managed.add(triple)
        else:
            _remove_last_v2_triple(permissions, triple)

    present = {
        triple for triple in (_permission_triple(item) for item in permissions)
        if triple is not None
    }
    appended: set[tuple] = set()
    for triple in wanted_triples:
        if triple in kept_managed:
            continue
        if triple not in previous_set and triple in present:
            # Unmanaged user deny: keep it untouched when it is already
            # effective; otherwise append a managed deny at the list end.
            if _v2_deny_effective(permissions, triple[0]):
                continue
        permissions.append({
            "action": triple[0],
            "resource": triple[1],
            "effect": triple[2],
        })
        present.add(triple)
        appended.add(triple)

    changed = permissions != original
    if permissions:
        existing[_PERMISSIONS_KEY] = permissions
    else:
        existing.pop(_PERMISSIONS_KEY, None)

    claimed = appended | kept_managed
    managed_rules = [
        rule for rule, action in pairs
        if (action, _DENY_RESOURCE, _DENY_EFFECT) in claimed
    ]
    return changed, managed_rules


def sync_opencode_native_deny(
    project_root: Path,
    provider: str,
    provider_config: dict,
    settings_path: Path,
    state_path: Path,
    rules: list[str],
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Write/merge OpenCode MCP deny rules into ``opencode.json`` (v1 or v2)."""
    from . import isolation

    pairs = _action_rules(rules)
    previous_rules = [
        entry for entry in isolation._read_state(state_path, MCP_DENY_STATE_KEY)
        if isinstance(entry, str)
    ]
    if not rules and not settings_path.exists() and not previous_rules:
        log.note("mcp-deny", f"{provider}: no blocked MCP tools — nothing to write")
        return

    existing = _load_json_object(settings_path)
    if existing is None and settings_path.exists():
        log.warning("mcp-deny: settings file unparseable — skipping to avoid data loss")
        return
    existing = existing or {}

    previous_actions = _previous_actions(previous_rules)
    if opencode_v2_active(provider_config, provider):
        # Surface switch cleanup: drop managed v1 keys from the same document.
        cleanup_changed = _remove_v1_rules(existing, previous_actions)
        merge_changed, new_rules = _merge_v2(
            existing, pairs, previous_actions, log,
        )
    else:
        # Surface switch cleanup: drop managed v2 triples from the same document.
        cleanup_changed = _remove_v2_rules(existing, previous_actions)
        merge_changed, new_rules = _merge_v1(
            existing, pairs, previous_actions, log,
        )
    if new_rules is None:
        return
    changed = cleanup_changed or merge_changed

    settings_content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
    rel_settings = settings_path.relative_to(project_root).as_posix()
    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
    if changed:
        if write_checked(settings_path, settings_content, log, rel_settings, dry_run=dry_run):
            log.action("WRITE", rel_settings, f"mcp-deny: {len(rules)} rule(s)")
        else:
            log.note_unchanged(rel_settings)
    else:
        log.note_unchanged(rel_settings)

    if new_rules != previous_rules:
        if not new_rules and not previous_rules:
            return
        isolation._write_state(state_path, new_rules, dry_run, MCP_DENY_STATE_KEY)
        if not new_rules:
            isolation._prune_state_file_if_empty(state_path, dry_run)


def validate_opencode_deny(
    provider: str,
    provider_config: dict,
    settings_path: Path,
    rules: list[str],
) -> list[str]:
    """Return findings for OpenCode rules missing from the active document shape."""
    existing = _load_json_object(settings_path) or {}
    denied_actions: set[str] = set()
    if opencode_v2_active(provider_config, provider):
        permissions = existing.get(_PERMISSIONS_KEY)
        if isinstance(permissions, list):
            # Last matching rule wins: a global deny only counts while it is
            # the last entry for the action (a later ``**``/narrower allow
            # overrides it).
            actions = {
                triple[0]
                for triple in (
                    _permission_triple(entry) for entry in permissions
                )
                if triple is not None
            }
            denied_actions = {
                action for action in actions
                if _v2_deny_effective(permissions, action)
            }
    else:
        permission = existing.get(_PERMISSION_KEY)
        if isinstance(permission, dict):
            for action, value in permission.items():
                if value == _DENY_EFFECT or (
                    isinstance(value, dict)
                    and value.get(_DENY_RESOURCE) == _DENY_EFFECT
                ):
                    denied_actions.add(action)
    missing = [
        rule for rule in rules
        if opencode_mcp_tool_action(rule) not in denied_actions
    ]
    return [f"{provider}: missing permission deny for {rule}" for rule in sorted(missing)]
