"""MCP provider-config generation: JSON/YAML mcp-server entries for each
provider's committed + local secrets config files.

Split out of ``mcp.py`` (module size limit — see CLAUDE.md "Python
(scripts/lib/)" conventions, <= 600 lines per module) to keep registry
loading / rule-doc generation / secrets-template bookkeeping in that module
separate from the provider-config-writing concern here. The registry
helpers (``load_mcp_registry``, ``resolve_active_mcp_servers``,
``SECRETS_LOCAL_FILE``) are imported at module top level from
``lib.registry_query`` (issue #478) — the plugins-free resolution layer —
NOT from ``mcp.py``: that direction would recreate the
mcp/mcp_provider_config/rules import cycle mcp_registry.py was extracted to
break (#613). ``mcp.py`` imports ``generate_provider_configs`` from here at
its own top level (ABI re-export); the opposite direction via registry_query
stays cycle-free.

Public interface:
    generate_provider_configs(...)  → writes committed + local MCP provider
                                       config files for one provider
    unknown_connection_keys(conn)   → sorted keys the builder ignores (#814);
                                       consumed by ``--validate`` for a warning
    format_supports_cwd(fmt)        → ``cwd-capable`` trait of a format (#814);
                                       the single gate for emitting ``cwd`` and
                                       for the ``--validate`` drop warning
    cwd_capable_formats()           → every format carrying that trait
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Mapping

from .io import (
    SyncError,
    _is_gitignored_target,
    _load_yaml_or_json,
    read_json_lenient,
    safe_path,
    write_checked,
)
from .artifact_validate import is_v2_mcp_default
from .log import SyncLog
from .mcp_plugin_preference import (
    REASON_PLUGIN_PREFERRED,
    REASON_PROVIDER_SKIP,
    resolve_skip_decisions,
)
from .registry_query import (
    SECRETS_LOCAL_FILE,
    load_mcp_registry,
    resolve_active_mcp_servers,
)
from .toml_writer import dumps as _toml_dumps

# ---------------------------------------------------------------------------
# Provider config generation helpers
# ---------------------------------------------------------------------------

def _subst_with_placeholder(value: str, secrets: dict | None, placeholder) -> str:
    """Replace {{VAR}} placeholders, shared by _subst() and _subst_opencode() (#586).

    secrets=None  → placeholder(var_name)  (committed config — env var reference, safe to commit)
    secrets=dict  → actual value from dict, or placeholder(var_name) if key
                    absent/still empty (secrets_template.py pre-fills new keys
                    as "" — those must keep falling back to the placeholder,
                    not resolve to "")
    """
    def _replace(m: re.Match) -> str:
        var_name = m.group(1)
        if secrets is not None and secrets.get(var_name):
            return str(secrets[var_name])
        return placeholder(var_name)
    return re.sub(r'\{\{([A-Z0-9_]+)\}\}', _replace, value)


def _subst(value: str, secrets: dict | None) -> str:
    """Replace {{VAR}} placeholders with ${VAR} (shell/committed-config syntax)."""
    return _subst_with_placeholder(value, secrets, lambda var_name: f"${{{var_name}}}")


def _subst_opencode(value: str, secrets: dict | None) -> str:
    """Replace {{VAR}} placeholders with opencode {env:VAR} syntax."""
    return _subst_with_placeholder(value, secrets, lambda var_name: f"{{env:{var_name}}}")


def _subst_vscode(value: str, secrets: dict | None) -> str:
    """Replace {{VAR}} placeholders with VS Code ${env:VAR} syntax.

    VS Code expands ``${env:VAR}`` natively in ``.vscode/mcp.json`` values
    (agent-mode MCP), so the committed file can reference environment
    variables without a secrets file — the same committed-placeholder
    strategy Claude's ``.mcp.json`` uses (issue #674 Phase 3.3).
    """
    return _subst_with_placeholder(value, secrets, lambda var_name: f"${{env:{var_name}}}")


def _subst_for_format(fmt: str | None):
    """Placeholder substitution function for one provider-config format."""
    return _SUBST_BY_FORMAT.get(fmt, _subst)


_SUBST_BY_FORMAT = {
    "opencode-json": _subst_opencode,
    "opencode-json-v2": _subst_opencode,
    "vscode-settings": _subst_vscode,
}

# ---------------------------------------------------------------------------
# Built-in connection placeholders resolved by agent-meta at sync/probe time.
# These are NOT secrets: do not warn as undefined, do not require in
# secrets.local.yaml, and do not treat as ${ENV} placeholders.
INTERNAL_CONNECTION_VARS = frozenset({"AGENT_META_ROOT"})


def resolve_internal_connection_placeholders(
    value,
    *,
    agent_meta_root: Path | str | None = None,
    project_root: Path | str | None = None,
):
    """Resolve built-in non-secret connection placeholders.

    Currently supports ``{{AGENT_META_ROOT}}``. The resolved value is the
    agent-meta root path relative to *project_root* when possible (stable for
    consumer projects where agent-meta is a submodule), otherwise the absolute
    path. Other ``{{...}}`` placeholders are left untouched.
    """
    if not isinstance(agent_meta_root, Path) and agent_meta_root is not None:
        agent_meta_root = Path(agent_meta_root)
    if not isinstance(project_root, Path) and project_root is not None:
        project_root = Path(project_root)

    def _root_value() -> str:
        if agent_meta_root is None:
            return "{{AGENT_META_ROOT}}"
        root = Path(agent_meta_root)
        if project_root is not None:
            try:
                root = Path(os.path.relpath(str(agent_meta_root), str(project_root)))
            except ValueError:
                # Different drives on Windows etc. — fall back to absolute.
                root = Path(agent_meta_root)
        return root.as_posix()

    def _replace_one(s: str) -> str:
        if "{{AGENT_META_ROOT}}" not in s:
            return s
        return s.replace("{{AGENT_META_ROOT}}", _root_value())

    if isinstance(value, str):
        return _replace_one(value)
    if isinstance(value, dict):
        return {
            k: resolve_internal_connection_placeholders(
                v, agent_meta_root=agent_meta_root, project_root=project_root
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [
            resolve_internal_connection_placeholders(
                v, agent_meta_root=agent_meta_root, project_root=project_root
            )
            for v in value
        ]
    return value


# ---------------------------------------------------------------------------
# Deprecated-secret canonicalisation (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07,
# IC-9 / Q6)
#
# A catalog entry lists renamed variables in ``secrets-deprecated``. The
# emitter resolves such a name to its canonical target *before* rendering, so a
# provider artifact never carries the old placeholder (no second placeholder,
# no secret value). The target is derived from the canonical ``secrets`` list
# by *directional* suffix match (``MCP_REQOGNILOOM_API_KEY`` ->
# ``REQOGNILOOM_API_KEY``: the canonical name is the suffix, never the prefix,
# issue #1593-C7); an ambiguous or unrelated pair keeps the connection verbatim.
# ---------------------------------------------------------------------------

_SECRET_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def _deprecated_target(deprecated: str, canonical: list[str]) -> "str | None":
    """Canonical secret that *deprecated* aliases, or ``None``.

    Directional by construction (issue #1593-C7): a rename means the old name
    *ends with* the canonical one (``MCP_REQOGNILOOM_API_KEY`` ->
    ``REQOGNILOOM_API_KEY``). The reverse suffix direction is deliberately not
    considered -- it would let a canonical name resolve to a *longer*
    deprecated alias, i.e. rewrite a correct placeholder into an obsolete one.
    Longest suffix match wins, so ``MCP_FOO_API_KEY`` resolves to
    ``FOO_API_KEY`` rather than a shorter incidental overlap. A name never
    aliases itself.
    """
    candidates = [
        name for name in canonical
        if name != deprecated and deprecated.endswith(name)
    ]
    if not candidates:
        return None
    return max(candidates, key=len)


def deprecated_secret_targets(server_def: dict) -> dict:
    """Return ``{deprecated_name: canonical_name}`` for one catalog server.

    Only resolvable pairs are returned; consumers (emitter, health check)
    treat an absent entry as "leave the connection untouched".
    """
    if not isinstance(server_def, dict):
        return {}
    canonical = [
        str(item) for item in (server_def.get("secrets") or []) if item
    ]
    deprecated = [
        str(item) for item in (server_def.get("secrets-deprecated") or []) if item
    ]
    targets: dict = {}
    for name in deprecated:
        target = _deprecated_target(name, canonical)
        if target:
            targets[name] = target
    return targets


def _canonicalize_placeholders(value, aliases: dict):
    """Rewrite ``{{<deprecated>}}`` to ``{{<canonical>}}`` in *value*.

    Recurses through mappings/lists (``connection.headers``, ``env``,
    ``auth``) and leaves non-string leaves untouched. Returns a new structure;
    the registry entry is never mutated.
    """
    if not aliases:
        return value
    if isinstance(value, str):
        return _SECRET_PLACEHOLDER_RE.sub(
            lambda match: "{{%s}}" % aliases.get(match.group(1), match.group(1)),
            value,
        )
    if isinstance(value, dict):
        return {key: _canonicalize_placeholders(item, aliases) for key, item in value.items()}
    if isinstance(value, list):
        return [_canonicalize_placeholders(item, aliases) for item in value]
    return value

# Per-format entry-shape traits consumed by ``_build_connection_entry``.
#
# ``cwd-capable`` (#814) — the format's own stdio server schema accepts a
# ``cwd`` key. ``format_supports_cwd``/``cwd_capable_formats`` are its only
# readers (writer + ``--validate`` warning + tests), so enabling a format is a
# one-line change here, never a second format list.
#
# Evidence per enabled format:
#   opencode-json / -v2  issue #814 AC-1 (local server ``cwd``)
#   claude-settings      issue #814 AC-1 (generic ``command``/``args``/``cwd``)
#   kimi-json            docs/providers/kimi-code.md:103 (stdio keys)
#   zcode-json           docs/analysis/evidence/2026-09-30-runtime-codex-kimi-
#                        zcode.md:112 (``.strict()`` schema: ``cwd`` optional)
# Without the trait — unverified, key dropped:
#   continue-yaml        zod strips unknown keys silently
#   gemini-settings      no verified stdio ``cwd`` key
#   antigravity-mcp-json UNVERIFIED (AC-1416-6 / #860; remote entry shape is
#                        data-driven via mcp-entry.remote-url-key /
#                        omit-remote-type, #1578)
#   vscode-settings      no verified stdio ``cwd`` key for ``.vscode/mcp.json``
#   codex-toml-mcp       not verified (``codex mcp`` unreachable in the probe)
# A strict schema rejects the WHOLE server entry on an unknown key, so an
# unverified key is worse than a missing one: no ``cwd`` is emitted there and
# ``--validate`` names the dropped server + format instead of staying silent.
_FORMAT_TRAITS = {
    "opencode-json": frozenset({"opencode", "enabled-flag", "cwd-capable"}),
    "opencode-json-v2": frozenset({"opencode", "opencode-v2", "cwd-capable"}),
    "vscode-settings": frozenset({"vscode"}),
    # Empty trait set on purpose (#1578): the remote shape (url key, no type)
    # is controlled by the provider's mcp-entry data flags, not a format trait.
    "antigravity-mcp-json": frozenset(),
    "continue-yaml": frozenset({"continue"}),
    "kimi-json": frozenset({"kimi", "cwd-capable"}),
    "claude-settings": frozenset({"cwd-capable"}),
    "zcode-json": frozenset({"cwd-capable"}),
    # Listed with an empty trait set on purpose: the table stays complete over
    # ``_FORMAT_WRITERS``, so "unverified, cwd off" is readable here instead of
    # being implied by an absent key.
    "gemini-settings": frozenset(),
    "codex-toml-mcp": frozenset(),
}

CWD_CAPABLE_TRAIT = "cwd-capable"


def format_supports_cwd(fmt: str | None) -> bool:
    """True when the format's stdio schema accepts an emitted ``cwd`` (#814).

    Single source of truth for both the builder (``_build_connection_entry``)
    and the ``--validate`` warning (``mcp_health.validate_mcp_health``) — a
    format is enabled by adding the ``cwd-capable`` trait, never by extending a
    second format list.
    """
    return CWD_CAPABLE_TRAIT in _FORMAT_TRAITS.get(fmt, frozenset())


def cwd_capable_formats() -> frozenset:
    """Every format key carrying the ``cwd-capable`` trait (tests/docs)."""
    return frozenset(fmt for fmt in _FORMAT_TRAITS if format_supports_cwd(fmt))


# Formats whose servers are written per managed path (not by replacing the
# whole MCP key); see ``generate_provider_configs``.
_MANAGED_PATH_FORMATS = frozenset({"opencode-json-v2"})

#: Managed-block markers shared by the Continue-YAML and Codex-TOML MCP writers.
MCP_BLOCK_BEGIN = "# agent-meta:mcp-begin"
MCP_BLOCK_END = "# agent-meta:mcp-end"


def _is_managed_path_format(format_key: str | None) -> bool:
    return format_key in _MANAGED_PATH_FORMATS


# Documented opencode v2 connection keys (spec §3.5, Amendment B1). The writer
# accepts only these shapes; anything else is reported by the catalog/schema
# validation layer instead of being half-written or silently renamed.
_V2_TIMEOUT_KEYS = ("catalog", "execution", "startup")
_V2_OAUTH_KEYS = ("client_id", "client_secret", "scope")
#: Documented MCP protocol values (https://opencode.ai/docs/mcp-servers,
#: retrieved 2026-11-30). `auto` probes for the 2026-07-28 revision, `legacy`
#: skips the probe, `2026-07-28` requires it.
_V2_PROTOCOL_VALUES = ("auto", "legacy", "2026-07-28")


def _is_positive_int(value: object) -> bool:
    """True for a positive JSON integer — ``true`` is not a timeout value."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _v2_timeout(conn: dict) -> dict | None:
    """Validated opencode v2 ``timeout`` object (milliseconds), else ``None``.

    All three keys are optional (schema: ``additionalProperties: false``, each a
    positive integer); an empty object, an unknown key or a non-integer value
    yields ``None`` so the entry never carries a partially valid object. The
    catalog check reports the offending source value (Task 17).
    """
    timeout = conn.get("timeout")
    if not isinstance(timeout, dict) or not timeout:
        return None
    if not set(timeout) <= set(_V2_TIMEOUT_KEYS):
        return None
    if not all(_is_positive_int(value) for value in timeout.values()):
        return None
    return {key: timeout[key] for key in _V2_TIMEOUT_KEYS if key in timeout}


def _v2_oauth(conn: dict, secrets: dict | None) -> dict | None:
    """Rendered opencode v2 ``oauth`` object (snake_case), else ``None``.

    Deliberately limited to the three supported keys — the v2-documented
    ``callback_port``/``redirect_uri``/``auth_server_metadata_url`` and
    ``oauth: false`` are not inputs here (the schema/catalog check reports
    them). ``oauth.client_secret`` is secret-named, so the structural check
    runs on the **committed** render only: that render substitutes ``{{VAR}}``
    to ``{env:VAR}`` and must never contain a literal. The local/secrets render
    legitimately carries the resolved value and follows the existing
    ``allow_secrets=True`` path instead.
    """
    oauth = conn.get("oauth")
    if not isinstance(oauth, dict) or not oauth:
        return None
    if not set(oauth) <= set(_V2_OAUTH_KEYS):
        return None
    rendered = {key: _subst_opencode(str(value), secrets) for key, value in oauth.items()}
    if secrets is None:
        # Lazy import: keeps the module graph free of a top-level
        # mcp_provider_config -> opencode_v2_config edge (see module docstring).
        from .opencode_v2_config import find_plaintext_secrets

        findings = find_plaintext_secrets(rendered, "oauth")
        if findings:
            raise SyncError(
                "Secret detected in committed MCP config: " + ", ".join(findings)
                + "\n  Use {env:VAR} placeholders (e.g. {{OC_SECRET}}) in the "
                "registry connection, or allow-committed-secrets: true (not recommended)."
            )
    return {key: rendered[key] for key in _V2_OAUTH_KEYS if key in rendered}


# Host-local interpreter resolution at sync time (#1080/D17): the catalog names
# ``python3`` (absent on some hosts is ``python``). Resolution is only allowed
# for gitignored local outputs (``.mcp.json``, secrets files), because those are
# per host; a *committed* config must keep the catalog value verbatim — otherwise
# every host would rewrite the tracked file and ``sync.py --check`` would drift
# across platforms.
_INTERPRETER_FALLBACKS: dict[str, tuple[str, ...]] = {"python3": ("python", "py")}


# Every ``connection`` key the builder understands (#814). A key outside this
# set is not rejected at write time (the catalog layer stays open, see
# ``test_opencode_v2_schema``) — ``unknown_connection_keys`` reports it so
# ``--validate`` can warn instead of dropping it silently. Adding a key here is
# the single place that keeps builder and validation in sync.
#
# Deliberately NOT listed: ``auth``. ``mcp_health._iter_secret_slots`` reads it
# for the plaintext-secret check, but the builder never emits it — so a catalog
# ``connection.auth`` block would still be dropped and deserves the warning.
_CONNECTION_KEYS = frozenset({
    "type",
    "command",
    "args",
    "env",
    "url",
    "headers",
    "cwd",
    # Opt-in header contract read by ``mcp_health.validate_mcp_health`` only
    # (never emitted); see ``AUTH_CONTRACT_SINGLE_CREDENTIAL`` there.
    "auth-contract",
    # opencode v2 keys (``_v2_timeout``/``_v2_oauth`` + the ``disabled`` flag)
    "disabled",
    "timeout",
    "oauth",
    # opencode v2 per-server protocol (auto|legacy|2026-07-28); emitted only
    # when the provider sets `opencode-mcp-protocol` (issue #1534).
    "protocol",
})


def unknown_connection_keys(conn: dict) -> list[str]:
    """Sorted keys of *conn* that the provider-config builder does not consume.

    Pure and non-raising: a non-dict *conn* (``connection: "sse"``) has nothing
    to inspect and yields ``[]``. Callers warn (``--validate``) or assert
    (catalog tests) — the builder itself never fails on an unknown key, so a
    future catalog addition degrades to a warning instead of a sync error.
    """
    if not isinstance(conn, dict):
        return []
    return sorted(key for key in conn if key not in _CONNECTION_KEYS)


def _resolve_stdio_command(cmd: str) -> str:
    """Return *cmd* as-is if it resolves, else the first resolving fallback.

    Only the catalog's interpreter aliases have fallbacks; any other command is
    returned unchanged (no guessing). When nothing resolves the original name is
    kept, so the health check can report ``mcp.command-unresolved``.

    Callers must opt in (``resolve_interpreter=True``) and only do so for a
    gitignored output; committed provider configs stay host-independent.
    """
    if not cmd:
        return cmd
    if shutil.which(cmd):
        return cmd
    for fallback in _INTERPRETER_FALLBACKS.get(cmd, ()):
        if shutil.which(fallback):
            return fallback
    return cmd


def _build_connection_entry(
    conn: dict,
    secrets: dict | None,
    fmt: str | None = None,
    *,
    resolve_interpreter: bool = False,
    mcp_entry: dict | None = None,
    capabilities: dict | None = None,
) -> dict:
    """Convert a registry connection block to a provider-config dict.

    ``mcp_entry`` carries the per-format shape flags of the provider's
    ``mcp-config.mcp-entry`` block (#1416 9b, #1578): ``omit-type: true``
    drops the ``type`` key of stdio entries, ``remote-url-key`` selects the
    remote URL key (default ``url``) and ``omit-remote-type: true`` drops the
    ``type`` key of remote (SSE) entries (all data-driven, defaults keep the
    historic shape).

    ``resolve_interpreter`` opt-in (#1080/D17): only a gitignored/local output
    may substitute a host-local interpreter fallback; the default keeps the
    catalog value verbatim so committed configs are byte-stable across hosts.

    A stdio connection's optional ``cwd`` (#814) is emitted unchanged in shape
    for both stdio forms (opencode array ``command`` and generic
    ``command``/``args``) and goes through the same placeholder substitution as
    the other string values — it is never host-resolved and an absent/empty
    value emits no key. It is emitted ONLY for a format carrying the
    ``cwd-capable`` trait (``format_supports_cwd``); an unverified format drops
    it and ``--validate`` reports the drop.

    The transport/header spelling is owned by the ``fmt`` value (never by a
    provider name — AC-14/AC-23):
      - ``opencode-json`` / ``opencode-json-v2``: command as array,
        "environment" key, ``{env:VAR}`` interpolation; remote type ``remote``.
        Only v1 emits ``enabled: true``; v2 emits ``disabled``/``timeout``/
        ``oauth`` instead (spec §3.5, AC-C7/C8/C9).
      - ``vscode-settings``: remote type ``http`` (VS Code deprecates ``sse``),
        ``${env:VAR}`` interpolation.
      - ``antigravity-mcp-json``: remote shape follows the agy 1.5.30
        documented contract via the provider's ``mcp-entry`` flags (#1578):
        ``url`` key, no ``type`` field (the legacy HTTP+SSE transport is
        unsupported). Workspace ``.agents/mcp_config.json`` loading stays
        unobserved/unverified (G-7).
      - ``continue-yaml``: SSE auth headers live under
        ``requestOptions.headers`` — a top-level ``headers`` key is dropped by
        Continue's config schema (F7/H8).
      - ``kimi-json``: KimiCode has no ``type`` discriminator; remote SSE is
        declared as ``transport: "sse"`` and stdio is inferred from ``command``
        (F11/KC-1).
      - ``claude-settings`` / ``gemini-settings`` / ``zcode-json`` /
        ``codex-toml-mcp``: generic ``type`` + ``url``/``headers`` shape
        (stdio ``type`` omitted under ``mcp-entry.omit-type``, e.g. Gemini).
    """
    conn_type = conn.get("type", "")
    orig_type = conn_type

    traits = _FORMAT_TRAITS.get(fmt or "", frozenset())
    is_opencode = "opencode" in traits
    is_opencode_v2 = "opencode-v2" in traits
    is_vscode = "vscode" in traits
    is_continue = "continue" in traits
    is_kimi = "kimi" in traits
    is_cwd_capable = CWD_CAPABLE_TRAIT in traits
    subst = _subst_for_format(fmt)

    if is_opencode:
        if conn_type == "sse":
            conn_type = "remote"
        elif conn_type == "stdio":
            conn_type = "local"
    elif is_vscode and conn_type == "sse":
        conn_type = "http"

    entry: dict = {}
    mcp_entry_flags = mcp_entry if isinstance(mcp_entry, dict) else {}
    omit_remote_type = mcp_entry_flags.get("omit-remote-type") is True
    configured_url_key = mcp_entry_flags.get("remote-url-key")
    remote_url_key = (
        configured_url_key if isinstance(configured_url_key, str) and configured_url_key
        else "url"
    )
    if is_kimi:
        # KimiCode discriminates transport by field presence, not a `type`
        # key: remote SSE requires `transport: "sse"`, stdio is inferred
        # from the presence of `command` (F11/KC-1).
        if orig_type == "sse":
            entry["transport"] = "sse"
    else:
        omit_type = mcp_entry_flags.get("omit-type") is True
        omit_remote = omit_remote_type and orig_type == "sse"
        if not ((omit_type and orig_type == "stdio") or omit_remote):
            entry["type"] = conn_type
        if "enabled-flag" in traits:
            entry["enabled"] = True

    if orig_type == "sse":
        raw_url = conn.get("url", "")
        entry[remote_url_key] = subst(raw_url, secrets)
        headers = conn.get("headers", {})
        if headers:
            rendered = {k: subst(str(v), secrets) for k, v in headers.items()}
            if is_continue:
                entry["requestOptions"] = {"headers": rendered}
            else:
                entry["headers"] = rendered

    elif orig_type == "stdio":
        raw_cmd = conn.get("command", "")
        cmd = _resolve_stdio_command(raw_cmd) if resolve_interpreter else raw_cmd
        args = list(conn.get("args", []))
        env = conn.get("env", {})
        # Optional working directory (#814). Deliberately NOT host-resolved and
        # never defaulted: a committed provider config must stay byte-stable
        # across hosts (``sync.py --check`` runs in CI elsewhere), so ``{{VAR}}``
        # goes through the same substitution path as the other string values and
        # an absent/empty value emits no key at all.
        #
        # Emitted ONLY when the format carries the ``cwd-capable`` trait: a
        # strict provider schema rejects the whole server entry on an unknown
        # key, so an unverified ``cwd`` is a silent breakage. Dropping it is not
        # silent either — ``--validate`` warns per server/format
        # (``mcp_health.validate_mcp_health``, same trait).
        raw_cwd = conn.get("cwd")
        cwd = subst(str(raw_cwd), secrets) if raw_cwd and is_cwd_capable else ""

        if is_opencode:
            entry["command"] = [cmd] + args
            if env:
                entry["environment"] = {k: _subst_opencode(str(v), secrets) for k, v in env.items()}
            if cwd:
                # ``subst`` is ``_subst_opencode`` for both opencode formats.
                entry["cwd"] = cwd
        else:
            entry["command"] = cmd
            entry["args"] = args
            if env:
                entry["env"] = {k: subst(str(v), secrets) for k, v in env.items()}
            if cwd:
                entry["cwd"] = cwd

    if is_opencode_v2:
        # v2 has no ``enabled`` flag: an active server simply omits ``disabled``
        # (spec §3.5, AC-C7). The remaining keys exist only on this format.
        if conn.get("disabled") is True:
            entry["disabled"] = True
        timeout = _v2_timeout(conn)
        if timeout is not None:
            entry["timeout"] = timeout
        oauth = _v2_oauth(conn, secrets)
        if oauth is not None:
            entry["oauth"] = oauth
        # Issue #1534: the documented per-server `protocol` key is opt-in
        # (`opencode-mcp-protocol`). An invalid value never reaches the entry;
        # the caller reports it.
        protocol = conn.get("protocol")
        if protocol in _V2_PROTOCOL_VALUES:
            from .providers import provider_capability_flag_enabled

            if provider_capability_flag_enabled(capabilities, "opencode-mcp-protocol"):
                entry["protocol"] = protocol

    return entry


def _build_mcp_entries(
    active_servers: list[str],
    registry: dict,
    secrets: dict | None,
    fmt: str | None = None,
    provider: str = "",
    *,
    resolve_interpreter: bool = False,
    mcp_entry: dict | None = None,
    skip_decisions: Mapping[str, object] | None = None,
    capabilities: dict | None = None,
    agent_meta_root: Path | str | None = None,
    project_root: Path | str | None = None,
) -> dict:
    """Build a {server_name: config_dict} map for insertion into provider configs.

    Respects per-server provider-skip: when a server lists the current provider
    in its provider-skip list, it is omitted (e.g. Honcho plugin for Opencode).
    ``skip_decisions`` carries the already-resolved single skip decision per
    server (IC-7: ``provider-skip`` before plugin preference); callers that pass
    it must not expect the skipped servers in the result, and direct callers
    keep the provider-skip behaviour without the plugin-preference check.
    ``resolve_interpreter`` is forwarded to :func:`_build_connection_entry` and
    must only be enabled for gitignored/local outputs (#1080/D17).
    """
    entries: dict = {}
    for server_name in active_servers:
        server_def = registry.get(server_name)
        if not server_def:
            continue
        if skip_decisions is not None and server_name in skip_decisions:
            continue
        skip = server_def.get("provider-skip", [])
        if isinstance(skip, (list, tuple)) and provider in skip:
            continue
        conn = server_def.get("connection")
        if not conn:
            continue
        aliases = deprecated_secret_targets(server_def)
        if aliases:
            # IC-9: canonicalise legacy placeholders before substitution so the
            # emitted artifact references the canonical variable only.
            conn = _canonicalize_placeholders(conn, aliases)
        conn = resolve_internal_connection_placeholders(
            conn,
            agent_meta_root=agent_meta_root,
            project_root=project_root,
        )
        entries[server_name] = _build_connection_entry(
            conn, secrets, fmt, resolve_interpreter=resolve_interpreter,
            mcp_entry=mcp_entry, capabilities=capabilities,
        )
    return entries


def _config_rel_label(path: Path, project_root: Path | None = None) -> str:
    """Log label for a provider config file: relative to *project_root* when
    given (so a root-level file reads ".mcp.json", not "<checkout>/.mcp.json"),
    else name plus containing directory so sibling configs (.vscode/mcp.json
    vs .cursor/mcp.json) stay distinguishable in sync.log.
    """
    if project_root is not None:
        try:
            return path.relative_to(project_root).as_posix()
        except ValueError:
            pass
    rel = str(path.name)
    if path.parent.name:
        rel = str(path.relative_to(path.parent.parent))
    return rel


def _read_existing_json_dict(path: Path, rel: str, log: SyncLog) -> dict | None:
    """Read an existing JSON provider config, tolerating empty/unparseable files.

    Returns {} when the file is missing or zero-byte (a zero-byte file is
    invalid JSON but not a real conflict — self-heal to {} instead of silently
    skipping the injection, audit #400 Secondary Finding A), the parsed dict
    otherwise, and None when the content is not a JSON object (a warning has
    already been emitted — the caller must skip to avoid data loss).
    """
    if path.exists() and path.stat().st_size > 0:
        parsed = read_json_lenient(path)
        if not isinstance(parsed, dict):
            log.warning(
                f"mcp: could not parse '{rel}' as a JSON object — "
                "MCP config not injected. Add mcpServers manually."
            )
            return None
        return parsed
    return {}


def _write_json_config(
    path: Path,
    data: dict,
    rel: str,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None,
    verify_gitignored: bool,
    log_label: str,
) -> None:
    """Serialize a provider config dict as clean JSON and write it via write_checked."""
    content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(path, content, log, rel, allow_secrets=allow_secrets, config=config,
                     dry_run=dry_run, verify_gitignored=verify_gitignored):
        log.action("WRITE", rel, log_label)
    else:
        log.note_unchanged(rel)


def _update_json_config(
    path: Path,
    mcp_key: str,
    mcp_entries: dict,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Merge mcp_entries into a JSON settings file under mcp_key.

    Reads the existing file (if any), updates the MCP key, writes clean JSON.
    Warns and skips if the file cannot be parsed.
    """
    rel = _config_rel_label(path, project_root)
    existing = _read_existing_json_dict(path, rel, log)
    if existing is None:
        return

    # Bereinigung der Legacy-Keys wurde auf Wunsch des Users entfernt,
    # um manuelle Einträge in den Config-Dateien zu erhalten.

    current = existing.get(mcp_key)
    if isinstance(current, dict):
        existing[mcp_key] = {**current, **mcp_entries}
    else:
        existing[mcp_key] = mcp_entries
    _write_json_config(path, existing, rel, log, dry_run, allow_secrets, config,
                       verify_gitignored, f"mcp-registry → {mcp_key}")


def _update_zcode_json_config(
    path: Path,
    mcp_entries: dict,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Merge mcp_entries into .zcode/config.json under the NESTED mcp.servers key.

    ZCode reads workspace MCP servers from the nested `mcp.servers` key (V2),
    not from a top-level key. All other keys in the file (user model config
    etc.) are preserved; only `mcp.servers` is replaced wholesale.
    """
    rel = _config_rel_label(path, project_root)
    existing = _read_existing_json_dict(path, rel, log)
    if existing is None:
        return
    existing.setdefault("mcp", {})["servers"] = mcp_entries
    _write_json_config(path, existing, rel, log, dry_run, allow_secrets, config,
                       verify_gitignored, "mcp-registry → mcp.servers")


def _update_opencode_v2_json_config(
    path: Path,
    mcp_entries: dict,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Merge mcp_entries into an opencode.json under the NESTED mcp.servers key.

    Mirrors `_update_zcode_json_config` (same nested `mcp.servers` shape) but
    replaces the `mcp` value instead of merging into a pre-existing flat
    map: the v2 document contract allows only `servers` and documented
    defaults (`mcp.timeout`, which is kept) under `mcp`
    (`artifact_validate._validate_opencode_v2`), so a flat v1 server map must
    not survive the v1→v2 switch. Every other top-level key is preserved.
    """
    rel = _config_rel_label(path, project_root)
    existing = _read_existing_json_dict(path, rel, log)
    if existing is None:
        return
    old = existing.get("mcp")
    kept = old.items() if isinstance(old, dict) else ()
    existing["mcp"] = {
        **{k: v for k, v in kept if is_v2_mcp_default(k, v)},
        "servers": mcp_entries,
    }
    _write_json_config(path, existing, rel, log, dry_run, allow_secrets, config,
                       verify_gitignored, "mcp-registry → mcp.servers")


def _update_continue_yaml_config(
    path: Path,
    mcp_entries: dict,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Merge mcpServers into a Continue config.yaml file.

    Injects a managed block so the section can be updated on subsequent syncs.
    User model and other settings are left untouched. The managed block also
    supplies the schema-required top-level ``name``/``version`` when the
    surrounding file does not declare them (AC-7) — needed for the generated
    ``.continue/config.local.yaml``. SSE auth headers must already be spelled
    ``requestOptions.headers`` (built by :func:`_build_connection_entry`).
    """
    try:
        import yaml as _yaml
    except ImportError:
        log.warning("mcp: PyYAML not installed — skipping Continue MCP config generation")
        return

    rel = _config_rel_label(path, project_root)

    block_re = re.compile(
        rf"^{re.escape(MCP_BLOCK_BEGIN)}.*?^{re.escape(MCP_BLOCK_END)}",
        re.MULTILINE | re.DOTALL,
    )

    existing = path.read_text(encoding="utf-8") if path.exists() else ""

    # Continue's config schema requires top-level `name`/`version` on every
    # config file (AC-7). A fresh local override file (config.local.yaml) has
    # none, so the managed block supplies them; when the surrounding user
    # content already declares them (e.g. the committed config.yaml
    # template), they are NOT repeated to avoid duplicate YAML keys. Only
    # content OUTSIDE the managed block is inspected, so re-runs stay
    # byte-identical (the injected keys live inside the block being replaced).
    user_content = block_re.sub("", existing)
    required_header = ""
    if not re.search(r"^name:", user_content, re.MULTILINE):
        required_header += "name: agent-meta\n"
    if not re.search(r"^version:", user_content, re.MULTILINE):
        required_header += "version: 1.0.0\n"

    block_content = (
        f"{MCP_BLOCK_BEGIN}\n"
        "# Generated by agent-meta — do not edit manually.\n"
        f"{required_header}"
        "mcpServers:\n"
    )
    for server_name, entry in mcp_entries.items():
        entry_yaml = _yaml.dump(
            entry, allow_unicode=True, default_flow_style=False, sort_keys=False,
        )
        # Indent each line by 2 spaces and prepend the server name
        block_content += f"  - name: {server_name}\n"
        for line in entry_yaml.splitlines():
            if line.strip():
                block_content += f"    {line}\n"
    block_content += MCP_BLOCK_END

    if existing:
        if block_re.search(existing):
            # Function replacement keeps the generated YAML block verbatim (#674).
            new_content = block_re.sub(lambda _m: block_content, existing, count=1)
        else:
            new_content = existing.rstrip("\n") + "\n\n" + block_content + "\n"
    else:
        new_content = block_content + "\n"

    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(path, new_content, log, rel, allow_secrets=allow_secrets, config=config, dry_run=dry_run,
                      verify_gitignored=verify_gitignored):
        log.action("WRITE", rel, "mcp-registry → mcpServers")
    else:
        log.note_unchanged(rel)


# Bearer-token env indirection (V8): the committed placeholder form
# "Bearer ${VAR}" (the ${VAR} rendering of the registry's "Bearer {{VAR}}")
# becomes a Codex-native bearer_token_env_var reference to the bare env var.
_BEARER_PLACEHOLDER_RE = re.compile(r"^Bearer \$\{([A-Z0-9_]+)\}$")

def _contains_literal_secret(value, config: dict | None = None) -> bool:
    """True if `value` (a parsed JSON fragment) embeds a raw secret rather than
    an env-var placeholder.

    Delegates the actual "is this a real secret" decision to
    ``lib.secrets.scan_for_secrets`` — the curated, project-configurable
    detector used everywhere else in sync — instead of a bespoke regex
    heuristic (issue #719 follow-up). The fragment is serialized to JSON so
    ``${VAR}``/``{{VAR}}`` placeholders keep matching secrets.py's safe-pattern
    allowlist and are not misreported as literal secrets.
    """
    from .secrets import scan_for_secrets

    serialized = json.dumps(value, ensure_ascii=False, default=str)
    return bool(scan_for_secrets(serialized, config=config))


def _adapt_entry_for_codex(entry: dict) -> dict:
    """Adapt a generic MCP connection entry to Codex's config.toml schema.

    Codex has no `type` discriminator in [mcp_servers.<name>] tables — stdio
    vs. remote is implied by the presence of `command` vs. `url` — so the key
    is dropped. A committed `Authorization: Bearer ${VAR}` header is replaced
    by the native env-indirection key `bearer_token_env_var = "<VAR>"` (V8
    strategy: Codex has no include/import mechanism for a secrets file, so
    secrets are referenced through the environment instead). Any remaining
    headers stay under ``http_headers`` — the documented Codex spelling
    (CX-1); a plain ``headers`` table is silently ignored. The exact
    remaining-header semantics are part of the P6 real-repo test (V8).
    """
    conn_type = entry.get("type", "")
    adapted = {k: v for k, v in entry.items() if k != "type"}
    if conn_type != "sse":
        return adapted

    headers = dict(adapted.pop("headers", None) or {})
    match = _BEARER_PLACEHOLDER_RE.match(str(headers.get("Authorization", "")))
    if match:
        del headers["Authorization"]
        adapted["bearer_token_env_var"] = match.group(1)
    if headers:
        # CX-1: Codex documents the static header map as `http_headers`;
        # a `headers` table is silently ignored by the runtime.
        adapted["http_headers"] = headers
    return adapted


def _update_codex_toml_config(
    path: Path,
    mcp_entries: dict,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Inject a managed [mcp_servers.*] block into a Codex config.toml file.

    Follows the managed-block pattern of _update_continue_yaml_config: the
    generated MCP tables live between comment markers so subsequent syncs
    replace them in place, while user content outside the block (model config,
    profiles, ...) is never reordered or rewritten. Codex has no
    include/import mechanism for a second TOML file (V8), so this committed
    block is the only MCP surface and carries ${VAR} env references directly.
    """
    rel = _config_rel_label(path, project_root)

    block_content = (
        f"{MCP_BLOCK_BEGIN}\n"
        "# Generated by agent-meta — do not edit manually.\n"
    )
    if mcp_entries:
        adapted = {name: _adapt_entry_for_codex(entry) for name, entry in mcp_entries.items()}
        toml_block = _toml_dumps({"mcp_servers": adapted})
        # toml_writer emits an empty [mcp_servers] parent-table header before
        # the per-server sections; drop that leading line — each
        # [mcp_servers.<name>] header implicitly creates the parent table,
        # which keeps the block valid, tomllib-parseable TOML.
        lines = toml_block.splitlines()
        if lines and lines[0] == "[mcp_servers]":
            lines = lines[1:]
        block_content += "\n".join(lines) + "\n"
    block_content += MCP_BLOCK_END

    if path.exists():
        existing = path.read_text(encoding="utf-8")
        block_re = re.compile(
            rf"^{re.escape(MCP_BLOCK_BEGIN)}.*?^{re.escape(MCP_BLOCK_END)}",
            re.MULTILINE | re.DOTALL,
        )
        if block_re.search(existing):
            # Function replacement keeps the generated TOML block verbatim (#674).
            new_content = block_re.sub(lambda _m: block_content, existing, count=1)
        else:
            # TOML table headers at the end of the document are safe to
            # append — no prior key/value line can be re-attributed to them.
            new_content = existing.rstrip("\n") + "\n\n" + block_content + "\n"
    else:
        new_content = (
            "# Codex project config — MCP block managed by agent-meta.\n\n"
            + block_content
            + "\n"
        )

    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(path, new_content, log, rel, allow_secrets=allow_secrets, config=config,
                     dry_run=dry_run, verify_gitignored=verify_gitignored):
        log.action("WRITE", rel, "mcp-registry → mcp_servers")
    else:
        log.note_unchanged(rel)


# ---------------------------------------------------------------------------
# Provider config generation — main entry point
# ---------------------------------------------------------------------------

def _warn_stale_mcp_servers_key(
    project_root: Path,
    provider_cfg: dict,
    committed_file: str,
    secrets_file: str | None,
    log: SyncLog,
    dry_run: bool,
    config: dict | None = None,
) -> None:
    """Warn about a leftover mcpServers key in a file no longer targeted --
    escalated to [SECURITY] when it embeds a literal secret (#719).

    Migration aid for #388/#400: projects synced before Claude's mcp-config
    moved to .mcp.json can have an inert `mcpServers` block still sitting in
    settings.json/settings.local.json. This is detection-only -- the key is
    NEVER removed automatically, for a detected secret or otherwise; the
    warning names the file so an operator can review and clean it up by
    hand. `dry_run` has no effect on this function (nothing is ever
    written) and is accepted only for call-site compatibility with
    generate_provider_configs.
    """
    current_targets = {committed_file, secrets_file}
    for key in ("settings_file", "settings_local_file"):
        stale_rel = provider_cfg.get(key)
        if not stale_rel or stale_rel in current_targets:
            continue
        stale_path = safe_path(project_root, stale_rel)
        if not stale_path.exists():
            continue
        parsed = read_json_lenient(stale_path)
        if not isinstance(parsed, dict) or "mcpServers" not in parsed:
            continue

        is_secret = _contains_literal_secret(parsed["mcpServers"], config)
        tag = "[SECURITY] " if is_secret else ""
        log.warning(
            f"mcp: {tag}found leftover 'mcpServers' key in '{stale_rel}' "
            f"(inert since MCP config moved to '{committed_file}'); remove it manually"
            + (" -- it contains what looks like a LITERAL secret, not just an "
               "env-var reference; rotate that credential if it was ever committed."
               if is_secret else ".")
        )


def generate_provider_configs(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    allow_committed_secrets: bool = False,
    home: Path | None = None,
) -> None:
    """Generate committed and local MCP provider config files.

    For the committed file: substitutes {{VAR}} → ${VAR} (safe env-var references).
    For the local/secrets file: substitutes {{VAR}} → actual value from secrets.local.yaml
    (only generated when secrets.local.yaml exists).

    ``home`` overrides the root of the provider's user-level plugin file
    (IC-7 detection); ``None`` resolves against the real home directory.

    Raises SyncError if actual secrets are found in committed content and
    allow_committed_secrets is False.
    """
    # The provider's resolved data is read BEFORE the early returns: the v2
    # rollback must also run when there is no registry, no active server or no
    # usable config — otherwise a v2→v1 switch leaves an orphaned
    # ``mcp.servers`` behind (spec §3.5 M-3, AC-C17). For non-owners the
    # rollback is a no-op *before* any state read (N-M2, AC-B20).
    pc = provider_config.get(provider, {})
    if not isinstance(pc, dict):
        pc = {}
    mcp_cfg = pc.get("mcp-config", {})
    if not isinstance(mcp_cfg, dict):
        mcp_cfg = {}

    fmt = mcp_cfg.get("format")
    mcp_entry = mcp_cfg.get("mcp-entry")
    committed_file = mcp_cfg.get("committed-file")
    secrets_file = mcp_cfg.get("secrets-file")

    # Lazy import: keeps the top-level module graph free of the
    # mcp_provider_config -> opencode_v2_config edge (see ``_v2_oauth`` and the
    # module docstring).
    from . import opencode_v2_config

    def _rollback_opencode_mcp() -> None:
        opencode_v2_config.rollback_opencode_mcp(
            project_root, provider_config, provider, log, dry_run
        )

    # Registry resolution comes from lib.registry_query (Issue #478) — the
    # plugins-free resolution layer — so this module never depends on mcp.py;
    # that direction would recreate the mcp/mcp_provider_config/rules import
    # cycle mcp_registry.py was extracted to break (#613).
    registry = load_mcp_registry(agent_meta_root, config, project_root)
    if not registry:
        _rollback_opencode_mcp()
        return

    active_servers = resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=registry)
    if not active_servers:
        # Zero active servers is still a cleanup state: the rollback runs
        # independently of the server count (AC-C17).
        _rollback_opencode_mcp()
        return

    if not mcp_cfg:
        _rollback_opencode_mcp()
        return

    if not fmt or not committed_file:
        _rollback_opencode_mcp()
        return

    if fmt != "opencode-json-v2":
        _rollback_opencode_mcp()

    _warn_stale_mcp_servers_key(project_root, pc, committed_file, secrets_file, log, dry_run, config)

    # IC-7: one skip decision per (server, provider), resolved once per sync
    # pass. Precedence: plugins.<server>.enabled: false (absent from
    # ``active_servers``) > provider-skip > plugin preference. Exactly one log
    # line per decision — never a duplicate-plugin WARN on top of it.
    skip_decisions = resolve_skip_decisions(registry, active_servers, provider, pc, home)
    for name, decision in skip_decisions.items():
        if decision.reason == REASON_PLUGIN_PREFERRED:
            log.note(
                f"mcp.plugin-preferred: {name}",
                f"{provider} plugin active ({decision.plugin_file}); "
                "catalog entry not emitted",
            )
        elif decision.reason == REASON_PROVIDER_SKIP:
            log.note(
                f"mcp.provider-skip: {name}",
                f"{provider} declared in provider-skip; catalog entry not emitted",
            )

    # Issue #1534: the per-server `protocol` key is opt-in. Load the provider
    # record once and report a declared-but-unusable value instead of dropping
    # it silently in the builder.
    from .providers import (
        load_provider_capabilities,
        provider_capability_flag_enabled,
    )

    try:
        capabilities = (load_provider_capabilities(agent_meta_root) or {}).get(provider, {})
    except Exception:  # noqa: BLE001 - unreadable registry = no opt-in
        capabilities = {}
    protocol_enabled = provider_capability_flag_enabled(
        capabilities, "opencode-mcp-protocol",
    )
    # Only the v2 format can carry the key at all; every other format ignores
    # the new connection keys silently (same contract as timeout/oauth).
    for name in active_servers if fmt == "opencode-json-v2" else ():
        if name in skip_decisions:
            continue
        conn = (registry.get(name) or {}).get("connection")
        protocol = conn.get("protocol") if isinstance(conn, dict) else None
        if protocol is None:
            continue
        if not protocol_enabled:
            log.warning(
                f"mcp: server '{name}' declares connection.protocol but "
                f"'opencode-mcp-protocol' is off for {provider} -- key dropped"
            )
        elif protocol not in _V2_PROTOCOL_VALUES:
            log.warning(
                f"mcp: server '{name}' declares the invalid connection.protocol "
                f"{protocol!r} (expected one of {_V2_PROTOCOL_VALUES}) -- key dropped"
            )

    # Load secrets.local.yaml if present
    secrets_path = project_root / SECRETS_LOCAL_FILE
    secrets: dict | None = None
    if secrets_path.exists():
        secrets_data, _ = _load_yaml_or_json(secrets_path)
        secrets = secrets_data or {}

    committed_entries = _build_mcp_entries(
        active_servers,
        registry,
        secrets=None,
        fmt=fmt,
        provider=provider,
        resolve_interpreter=_is_gitignored_target(safe_path(project_root, committed_file)),
        mcp_entry=mcp_entry,
        skip_decisions=skip_decisions,
        capabilities=capabilities,
        agent_meta_root=agent_meta_root,
        project_root=project_root,
    )
    # Local/secrets outputs are gitignored by contract, so the host-local
    # interpreter fallback is safe there (#1080/D17). The committed file above
    # keeps the catalog value verbatim unless it is itself gitignored
    # (same-file deployment such as Claude's .mcp.json).
    local_entries = (
        _build_mcp_entries(
            active_servers,
            registry,
            secrets=secrets,
            fmt=fmt,
            provider=provider,
            resolve_interpreter=True,
            mcp_entry=mcp_entry,
            skip_decisions=skip_decisions,
            capabilities=capabilities,
            agent_meta_root=agent_meta_root,
            project_root=project_root,
        )
        if secrets
        else {}
    )

    # --- Committed provider config ---
    committed_path = safe_path(project_root, committed_file)
    local_path = safe_path(project_root, secrets_file) if secrets_file else None
    # Same-file deployment (e.g. Claude: committed-file == secrets-file ==
    # gitignored .mcp.json — audit #388/#400, Claude Code only reads
    # .mcp.json at the project root): when secrets resolve, the committed
    # ${VAR}-placeholder pass would be an intermediate state that the
    # secrets pass overwrites within the same run. Writing it anyway makes
    # a lone `sync.py --check` report a permanent, unfixable false
    # "out of sync" — the dry-run evaluates both renders against the FINAL
    # on-disk state (placeholder render differs → counted as pending
    # WRITE; resolved render matches → SKIP) and can never reach exit 0.
    # Skip the redundant pass and write the final state exactly once;
    # without secrets the committed pass stays the sole writer (native
    # ${VAR} expansion fallback, see ai-providers.yaml comment).
    same_file_secrets_write = (
        local_path is not None and local_entries and local_path == committed_path
    )
    if not same_file_secrets_write:
        if _is_managed_path_format(fmt):
            # v2 manages one path per server (``mcp.servers.<name>``) instead
            # of replacing ``mcp`` wholesale, so user servers survive and a
            # deactivated server is rolled back per path (spec §3.5, M-3).
            # The local secrets file below keeps the replacement semantics of
            # ``_update_opencode_v2_json_config`` (R-14).
            opencode_v2_config.sync_opencode_mcp_managed(
                project_root,
                provider_config,
                provider,
                committed_entries,
                log,
                dry_run,
                config=config,
            )
        else:
            _write_provider_config(
                path=committed_path,
                mcp_entries=committed_entries,
                fmt=fmt,
                log=log,
                dry_run=dry_run,
                allow_secrets=allow_committed_secrets,
                config=config,
                project_root=project_root,
            )

    # --- Local/secrets provider config (only when secrets.local.yaml exists) ---
    if secrets_file and local_entries:
        _write_provider_config(
            path=local_path,
            mcp_entries=local_entries,
            fmt=fmt,
            log=log,
            dry_run=dry_run,
            allow_secrets=True,  # local files are always meant to be gitignored
            config=config,
            verify_gitignored=True,  # verify that assumption instead of trusting it (#586)
            project_root=project_root,
        )


_ENV_VAR_REF_RE = re.compile(r"\$\{[A-Z0-9_]+\}")


def _warn_kimi_unresolved_env_refs(
    path: Path,
    mcp_entries: dict,
    fmt: str,
    log: SyncLog,
    project_root: Path | None = None,
) -> None:
    """AC-8 / issue #843 F7: flag inline ``${VAR}`` env references for KimiCode.

    The KimiCode (``kimi-json``) committed config emits ``${VAR}`` references
    because it has no secrets-file indirection (see its registry
    ``mcp-config``). Whether Kimi Code expands inline ``${VAR}`` in
    ``mcp.json`` could not be verified from this repo, so AC-8 ("verified
    working or flagged for manual validation") is satisfied by flagging: the
    emitted JSON shape is left byte-identical, and this function emits one
    explicit, actionable warning per affected server naming the file.

    The check is format-keyed (``fmt == "kimi-json"``), never provider-name
    keyed (H-1 / AC-14/AC-23). It uses ``log.warning`` only — it never calls
    ``log.action``, so ``--check`` (which counts actions as "would write")
    stays rc 0. A fully resolved entries map (secrets provided) contains no
    ``${VAR}`` and therefore warns nothing; repeated calls are idempotent
    because :meth:`SyncLog.warn` deduplicates identical messages. Nothing is
    written or mutated.
    """
    if fmt != "kimi-json":
        return
    rel = _config_rel_label(path, project_root)
    for server_name, entry in mcp_entries.items():
        if not _ENV_VAR_REF_RE.search(
            json.dumps(entry, ensure_ascii=False, default=str)
        ):
            continue
        log.warning(
            f"mcp: '{rel}' server '{server_name}' uses inline '${{VAR}}' env "
            "references, but KimiCode's inline env-var expansion is UNVERIFIED — "
            "validate the generated config manually, or use the Kimi-native "
            "'bearerTokenEnvVar' + 'env' indirection instead. "
            "See docs/providers/kimi-code.md §MCP."
        )


def _write_provider_config(
    path: Path,
    mcp_entries: dict,
    fmt: str,
    log: SyncLog,
    dry_run: bool,
    allow_secrets: bool,
    config: dict | None = None,
    verify_gitignored: bool = False,
    project_root: Path | None = None,
) -> None:
    """Dispatch to format-specific writer.

    Dispatch is on the ``mcp-config.format`` string ONLY — no branch reads the
    provider name or ``surface-version`` (H-1 / ADR-10, AC-14/AC-23). The v1
    ``opencode-json`` branch is frozen: it keeps writing the flat top-level
    ``mcp`` key. The v2 split lives in the ``opencode-json-v2`` value, which
    writes the nested ``mcp.servers`` shape.
    """
    _warn_kimi_unresolved_env_refs(path, mcp_entries, fmt, log, project_root)
    writer = _FORMAT_WRITERS.get(fmt)
    if writer is None:
        log.warning(
            f"mcp: unknown provider format '{fmt}' — skipping config generation for {path.name}"
            f" (valid formats: {', '.join(sorted(_FORMAT_WRITERS))})"
        )
        return
    writer(path, mcp_entries, log, dry_run, allow_secrets, config=config,
           verify_gitignored=verify_gitignored, project_root=project_root)


def _json_key_writer(mcp_key: str):
    def _write(path, mcp_entries, log, dry_run, allow_secrets, **kwargs):
        _update_json_config(path, mcp_key, mcp_entries, log, dry_run, allow_secrets, **kwargs)
    return _write


# format key -> writer(path, entries, log, dry_run, allow_secrets, **kwargs).
# Unknown keys are reported by ``_write_provider_config`` with this key list.
_FORMAT_WRITERS = {
    "claude-settings": _json_key_writer("mcpServers"),
    "gemini-settings": _json_key_writer("mcpServers"),
    "antigravity-mcp-json": _json_key_writer("mcpServers"),
    "kimi-json": _json_key_writer("mcpServers"),
    "opencode-json": _json_key_writer("mcp"),
    # v2 writes the nested `mcp.servers` key and replaces any flat v1 server map.
    "opencode-json-v2": _update_opencode_v2_json_config,
    # VS Code agent-mode MCP (.vscode/mcp.json): top-level {"servers": ...} (#674).
    "vscode-settings": _json_key_writer("servers"),
    "continue-yaml": _update_continue_yaml_config,
    "codex-toml-mcp": _update_codex_toml_config,
    "zcode-json": _update_zcode_json_config,
}
