"""Plugin-vs-catalog selection for MCP servers (IC-7).

SPEC-REQOGNILOOM-ACTIVATION-2026-12-07 tightened the activation contract into
one canonical path. A server that has an external-plugin sibling (catalog key
``external-plugin-id-prefix``) may be delivered by that plugin instead of the
generated provider config. This module decides which of the two bindings is
emitted — purely from capability data, never from a provider or server name:

* ``external_plugins_file`` (provider capability, ``config/ai-providers.yaml``)
  names the user-level file and the mapping key that lists installed plugins.
* ``external-plugin-id-prefix`` (catalog) ties a server entry to its plugin id.
* ``plugin-preferred`` (catalog) opts the entry into "skip the catalog server
  while the plugin is verifiably active".
* ``provider-skip`` (catalog, pre-existing) declares that a provider does not
  want the catalog server at all — the Honcho/Opencode precedent.

Precedence, strongest first (spec IC-7):

1. ``plugins.<server>.enabled: false`` in ``project.yaml`` — the server is not
   active, so no decision is made here at all (``resolve_active_mcp_servers``).
2. ``provider-skip`` — declared by the catalog, wins over a detected plugin.
3. plugin preference — detected, not declared.

Exactly one decision and one log line per (server, provider): the first
matching rule wins and the caller logs it once. Undetectable activation (file
missing, project/local plugin activation) yields no decision — the catalog entry
is emitted as before and the advisory ``mcp.duplicate-plugin`` WARN stays.

Public interface:
    provider_plugin_file(...)   → (path, mapping key) for a provider, if any
    active_plugin_file(...)     → path when the server's plugin is enabled
    skip_decision(...)          → SkipDecision | None for one server/provider
    resolve_skip_decisions(...) → {server: SkipDecision} for one provider
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, NamedTuple, Optional

from .io import read_json_lenient

#: Catalog key: server has an external plugin sibling with this id prefix.
PREFIX_KEY = "external-plugin-id-prefix"
#: Catalog key: prefer the plugin over the catalog entry when detectable.
PREFERRED_KEY = "plugin-preferred"
#: Catalog key: provider names that never receive this catalog server.
PROVIDER_SKIP_KEY = "provider-skip"
#: Provider capability: user-level file listing installed plugins.
PLUGINS_FILE_KEY = "external_plugins_file"

REASON_PROVIDER_SKIP = "provider-skip"
REASON_PLUGIN_PREFERRED = "plugin-preferred"


class SkipDecision(NamedTuple):
    """One skip decision for a (server, provider) pair."""

    server: str
    provider: str
    reason: str
    #: Catalog-declared plugin file (``~/.claude/settings.json``) or "" for a
    #: ``provider-skip`` decision. Deliberately the catalog value, not the
    #: host-resolved path, so log lines stay stable across hosts.
    plugin_file: str = ""


def provider_plugin_file(
    provider_cfg: Mapping | None, home: Optional[Path] = None
) -> "tuple[Path, str] | None":
    """Resolve a provider's ``external_plugins_file`` to ``(path, key)``.

    Returns None when the provider carries no usable capability — providers
    without a plugin system never take part in the decision.
    """
    flag = (provider_cfg or {}).get(PLUGINS_FILE_KEY)
    if not isinstance(flag, Mapping):
        return None
    raw_path, key = flag.get("path"), flag.get("enabled_key")
    if not isinstance(raw_path, str) or not raw_path:
        return None
    if not isinstance(key, str) or not key:
        return None
    home_dir = Path.home() if home is None else Path(home)
    # Shortcut: ``~/`` only, resolved against ``home`` (not $HOME), so tests and
    # the admin server can point at a fixture tree.
    path = home_dir / raw_path[2:] if raw_path.startswith("~/") else Path(raw_path)
    return path, key


def _enabled_mapping(path: Path, key: str) -> "dict | None":
    """Read the activation mapping from the plugin file; None when undetectable."""
    try:
        data = read_json_lenient(path)
    except (OSError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    enabled = data.get(key)
    return enabled if isinstance(enabled, dict) else None


def enabled_plugin_ids(
    provider_cfg: Mapping | None, home: Optional[Path] = None
) -> "set[str] | None":
    """Ids whose value is ``true`` in the provider's plugin file.

    None means "not detectable" (no capability, missing/unreadable file): the
    caller must fall back to today's behaviour instead of guessing.
    """
    resolved = provider_plugin_file(provider_cfg, home)
    if resolved is None:
        return None
    path, key = resolved
    enabled = _enabled_mapping(path, key)
    if enabled is None:
        return None
    return {
        str(plugin_id)
        for plugin_id, value in enabled.items()
        if isinstance(plugin_id, str) and value is True
    }


def _plugin_prefix(server_def: Mapping | None) -> str:
    prefix = (server_def or {}).get(PREFIX_KEY)
    return prefix if isinstance(prefix, str) and prefix else ""


def active_plugin_file(
    server_def: Mapping | None,
    provider_cfg: Mapping | None,
    home: Optional[Path] = None,
) -> "str | None":
    """Catalog-declared plugin file when this server's plugin is enabled.

    Undetectable activation returns None — never a guess.
    """
    prefix = _plugin_prefix(server_def)
    if not prefix:
        return None
    ids = enabled_plugin_ids(provider_cfg, home)
    if ids is None:
        return None
    if not any(plugin_id.startswith(prefix) for plugin_id in ids):
        return None
    flag = (provider_cfg or {}).get(PLUGINS_FILE_KEY)
    declared = flag.get("path") if isinstance(flag, Mapping) else None
    return declared if isinstance(declared, str) else ""


def skip_decision(
    server: str,
    server_def: Mapping | None,
    provider: str,
    provider_cfg: Mapping | None,
    home: Optional[Path] = None,
) -> "SkipDecision | None":
    """The single skip reason for one (server, provider) pair, or None.

    ``provider-skip`` is decided first: a server that declares the provider as
    skipped must not additionally report a plugin preference (IC-7, F6).
    """
    if not isinstance(server_def, Mapping):
        return None
    declared_skip = server_def.get(PROVIDER_SKIP_KEY)
    if isinstance(declared_skip, (list, tuple)) and provider in declared_skip:
        return SkipDecision(server, provider, REASON_PROVIDER_SKIP)
    if server_def.get(PREFERRED_KEY) is not True:
        return None
    plugin_file = active_plugin_file(server_def, provider_cfg, home)
    if plugin_file is None:
        return None
    return SkipDecision(server, provider, REASON_PLUGIN_PREFERRED, plugin_file)


def resolve_skip_decisions(
    registry: Mapping,
    active_servers: list[str],
    provider: str,
    provider_cfg: Mapping | None,
    home: Optional[Path] = None,
) -> "dict[str, SkipDecision]":
    """One decision per skipped server, for one provider (ordered by ``active``).

    Servers that ``resolve_active_mcp_servers`` did not return are absent:
    a project-level ``plugins.<server>.enabled: false`` therefore outranks both
    other rules without a second code path.
    """
    decisions: dict[str, SkipDecision] = {}
    for name in active_servers:
        decision = skip_decision(
            name, registry.get(name), provider, provider_cfg, home
        )
        if decision is not None:
            decisions[name] = decision
    return decisions
