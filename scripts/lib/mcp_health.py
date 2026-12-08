"""MCP health checks (#1080 / D17, #1262 / C1).

``check_mcp_health`` is advisory only: sync never fails and never blocks on an
empty secret or an unresolvable command; it reports one WARNING per affected,
active server so the operator can act.

``validate_mcp_health`` backs ``--validate`` (#1262): it returns
``(server, severity, message)`` tuples for syntactically invalid MCP URLs and
for plaintext secrets where an env reference belongs. Purely structural — no
network call is ever made — and it never echoes a secret value. Three advisory
WARNINGs guard the catalog's silent-drop holes (#814): a ``connection`` key the
provider-config builder does not understand, an entry whose host config is
written by an external tool (``config-generated-by``), and a ``connection.cwd``
that an active provider's format cannot carry (unverified → dropped, never
silent).

Provider-agnostic — everything is derived from the resolved MCP registry and
the per-project secrets/env sources, never from a provider name.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Mapping, Optional
from urllib.parse import urlparse

from .io import _load_yaml_or_json
from .log import SyncLog
from .mcp_plugin_preference import (
    REASON_PLUGIN_PREFERRED,
    active_plugin_file,
    skip_decision,
)
from .mcp_provider_config import (
    _resolve_stdio_command,
    deprecated_secret_targets,
    format_supports_cwd,
    unknown_connection_keys,
)
from .registry_query import (
    SECRETS_LOCAL_FILE,
    load_mcp_registry,
    resolve_active_mcp_servers,
)


def _load_secrets(project_root: Path) -> dict:
    """Read ``secrets.local.yaml``; an unreadable file degrades to ``{}``."""
    try:
        data, _ = _load_yaml_or_json(Path(project_root) / SECRETS_LOCAL_FILE)
    except Exception:  # noqa: BLE001 - the health check is advisory only
        return {}
    return data if isinstance(data, dict) else {}


def _is_set(name: str, secrets: dict, env: Mapping[str, str]) -> bool:
    """True when *name* has a non-empty value in secrets or the environment."""
    return bool(
        str(secrets.get(name) or "").strip() or str(env.get(name) or "").strip()
    )


def check_external_plugin_duplicates(
    registry: dict,
    active: list,
    provider_cfgs: Mapping[str, Mapping],
    log: SyncLog,
    home: Optional[Path] = None,
) -> None:
    """WARN once per server/provider when it is also enabled as external plugin.

    Best-effort and read-only (#1261): missing/defective files only debug-log.
    Capability-driven (``external_plugins_file`` per provider, catalog
    ``external-plugin-id-prefix``) — no provider or plugin name in code.

    Since IC-7 (SPEC-REQOGNILOOM-ACTIVATION) a server that sets
    ``plugin-preferred: true`` is not emitted for a provider whose plugin is
    verifiably active, so there is no duplicate to warn about: the skip path
    owns that case and logs ``mcp.plugin-preferred`` once. The WARN therefore
    only covers entries that still emit alongside their plugin.
    """
    for name in active:
        server = registry.get(name)
        prefix = server.get("external-plugin-id-prefix") if isinstance(server, dict) else None
        if not isinstance(prefix, str) or not prefix:
            continue
        preferred = isinstance(server, dict) and server.get("plugin-preferred") is True
        for provider, cfg in provider_cfgs.items():
            plugin_file = active_plugin_file(server, cfg, home)
            if plugin_file is None:
                continue
            if preferred:
                log.debug(
                    "mcp-health",
                    f"server '{name}' skipped for {provider} "
                    f"(plugin-preferred, {plugin_file})",
                )
                continue
            log.warn(
                f"mcp.duplicate-plugin: server '{name}' is active in the "
                f"catalog AND enabled as external plugin ({plugin_file}, "
                f"{provider}). Set `enabled: false` for '{name}' under "
                "`plugins:` in project.yaml or disable one of the two "
                "bindings; the catalog entry is only skipped automatically "
                "when it sets `plugin-preferred: true`."
            )


def check_mcp_health(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    env: Optional[Mapping[str, str]] = None,
    provider_cfgs: Optional[Mapping[str, Mapping]] = None,
    home: Optional[Path] = None,
) -> None:
    """Emit one WARN per active server with an empty secret or bad command.

    ``provider_cfgs`` (active providers only) enables the external-plugin
    duplicate check (#1261); ``None`` skips it.
    """
    env_vars = os.environ if env is None else env
    try:
        registry = load_mcp_registry(
            Path(agent_meta_root), config, Path(project_root)
        )
        if not isinstance(registry, dict):
            registry = {}
        active = resolve_active_mcp_servers(
            config, Path(agent_meta_root), Path(project_root), registry=registry
        )
        secrets = _load_secrets(Path(project_root))
    except Exception as exc:  # noqa: BLE001 - advisory, never breaks the sync
        log.debug("mcp-health", f"skipped: {exc}")
        return

    if provider_cfgs is not None:
        try:
            check_external_plugin_duplicates(
                registry, list(active), provider_cfgs, log, home
            )
        except Exception as exc:  # noqa: BLE001 - advisory, never breaks the sync
            log.debug("mcp-health", f"plugin duplicate check skipped: {exc}")

    for name in active:
        server = registry.get(name) or {}
        if not isinstance(server, dict):
            # A malformed catalog override must never abort the sync from an
            # advisory check (the loop runs outside the try above).
            continue
        required = [str(item) for item in (server.get("secrets") or []) if item]
        alias_targets = deprecated_secret_targets(server)
        aliased: set[str] = set()
        for old_name, new_name in alias_targets.items():
            if not _is_set(old_name, secrets, env_vars):
                continue
            if _is_set(new_name, secrets, env_vars):
                continue  # canonical name wins; nothing to warn about
            aliased.add(new_name)
            # One warning per server naming the canonical target (#1261, IC-9).
            # The alias stays readable for one minor release (Q2); the sync
            # continues and never echoes a value.
            log.warn(
                f"mcp.secret-deprecated: server '{name}': deprecated secret "
                f"'{old_name}' is set — configure the canonical '{new_name}' "
                "instead (the old name works for one minor release)"
            )
        missing = [
            item for item in required
            if item not in aliased and not _is_set(item, secrets, env_vars)
        ]
        if missing:
            log.warn(
                f"mcp.secret-empty: server '{name}': required secret(s) "
                f"{', '.join(missing)} empty (secrets.local.yaml / environment) "
                "— server will not connect"
            )
        connection = server.get("connection") or {}
        if not isinstance(connection, dict):
            # ``connection: "sse"`` (a string override) has no ``.get``; skip
            # the command check instead of raising AttributeError (#1080).
            continue
        if connection.get("type") == "stdio":
            command = str(connection.get("command") or "")
            if shutil.which(_resolve_stdio_command(command)) is None:
                log.warn(
                    f"mcp.command-unresolved: server '{name}': command "
                    f"'{command}' not found on PATH"
                )


# ---------------------------------------------------------------------------
# Structural validation for --validate (#1262 / C1) — no network, ever
# ---------------------------------------------------------------------------

SEVERITY_ERROR = "ERROR"
SEVERITY_WARNING = "WARNING"
#: Informational finding (IC-7/IC-8 ``mcp.plugin-preferred``): a catalog server
#: is deliberately not emitted because its plugin sibling is active. Never
#: affects the ``--validate`` exit code.
SEVERITY_INFO = "INFO"

#: Connection opt-in for the single-credential header contract (IC-1/IC-8).
#: Only servers that declare this value are checked; the catalog key is data,
#: so no server name enters the validator.
AUTH_CONTRACT_SINGLE_CREDENTIAL = "single-credential"

ALLOWED_MCP_URL_SCHEMES = frozenset({"http", "https", "ws", "wss"})

# Env-reference forms seen in the committed outputs: ``${VAR}`` (shell /
# committed config), ``{{VAR}}`` (catalog template), ``$VAR`` and the
# provider-specific ``${env:VAR}`` / ``{env:VAR}`` variants.
_ENV_REF_RX = re.compile(
    r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}"
    r"|\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}"
    r"|\$\{env:([A-Za-z_][A-Za-z0-9_]*)\}"
    r"|\{env:([A-Za-z_][A-Za-z0-9_]*)\}"
    r"|\$([A-Za-z_][A-Za-z0-9_]*)"
)

_REF_TOKEN = (
    r"(?:\$\{[A-Za-z_][A-Za-z0-9_]*\}"
    r"|\{\{[A-Za-z_][A-Za-z0-9_]*\}\}"
    r"|\$\{env:[A-Za-z_][A-Za-z0-9_]*\}"
    r"|\{env:[A-Za-z_][A-Za-z0-9_]*\}"
    r"|\$[A-Za-z_][A-Za-z0-9_]*)"
)
_EXACT_REF_RX = re.compile(rf"^\s*{_REF_TOKEN}\s*$")
# ``Authorization: Bearer ${VAR}`` is still a reference — the scheme prefix is
# syntax, not a secret value.
_PREFIXED_REF_RX = re.compile(
    rf"^\s*(?:Bearer|Basic|Token|Digest)\s+{_REF_TOKEN}\s*$", re.IGNORECASE
)

# Distinctive credential words, matched inside a single key segment so that
# compounds such as ``authtoken`` or ``accesstokenvalue`` still count.
_LONG_SECRET_WORDS = (
    "token", "secret", "password", "passwd", "passphrase", "apikey",
    "authorization", "bearer", "credential",
)
# Short, ambiguity-prone word: exact segment only, so ``X-Author`` (a person's
# name) is not read as ``auth``.
_SHORT_SECRET_WORDS = frozenset({"auth"})
# ``api`` + ``key`` is a credential only as that pair (``api_key``,
# ``X-API-KEY``, ``apiKey``) — a lone ``key`` segment is not one.
_SECRET_PHRASES = (("api", "key"), ("api", "keys"))
# A trailing segment naming a *locator* rather than a value means the entry
# points at an endpoint/metadata, not at a literal credential
# (``token_url``, ``authorization_uri``, ``client_secret_name``).
_NON_SECRET_SUFFIXES = frozenset({
    "url", "uri", "endpoint", "path", "host", "port", "scheme", "method",
    "name", "type", "id", "label", "field", "header", "headers", "format",
    "prefix", "count", "len", "length", "timeout", "mode", "scope", "scopes",
})


def _key_segments(key: str) -> list[str]:
    """Split a key into lowercase word segments (``X-Api-Key`` → x, api, key)."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(key))
    return [seg for seg in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if seg]


def _is_sensitive_key(key: str) -> bool:
    """True when *key* names a credential slot (never a credential *endpoint*)."""
    segments = _key_segments(key)
    if not segments or segments[-1] in _NON_SECRET_SUFFIXES:
        return False
    for segment in segments:
        if segment in _SHORT_SECRET_WORDS:
            return True
        if any(word in segment for word in _LONG_SECRET_WORDS):
            return True
    joined = "_".join(segments)
    return any("_".join(phrase) in joined for phrase in _SECRET_PHRASES)


def _env_ref_names(value: str) -> list[str]:
    """Names referenced by *value*, in order of appearance."""
    names: list[str] = []
    for match in _ENV_REF_RX.finditer(value):
        name = next((group for group in match.groups() if group), None)
        if name and name not in names:
            names.append(name)
    return names


def _lookup_reference(name: str, secrets: Mapping, env: Mapping[str, str]) -> Optional[str]:
    """Resolve *name* from secrets/environment; ``None`` when unset/empty."""
    for source in (secrets, env):
        raw = source.get(name) if hasattr(source, "get") else None
        value = str(raw or "").strip()
        if value:
            return value
    return None


def _is_env_reference(value: str, *, allow_scheme_prefix: bool = False) -> bool:
    """True when *value* consists only of an env-reference token."""
    if _EXACT_REF_RX.match(value):
        return True
    return allow_scheme_prefix and bool(_PREFIXED_REF_RX.match(value))


def _substitute(value: str, secrets: Mapping, env: Mapping[str, str]) -> tuple[str, list[str]]:
    """Replace resolvable env references; return ``(text, missing_names)``."""
    missing: list[str] = []

    def _replace(match: re.Match) -> str:
        name = next((group for group in match.groups() if group), None)
        if not name:  # pragma: no cover - defensive, the regex always groups
            return match.group(0)
        resolved = _lookup_reference(name, secrets, env)
        if resolved is None:
            if name not in missing:
                missing.append(name)
            return match.group(0)
        return resolved

    return _ENV_REF_RX.sub(_replace, value), missing


def _check_url(
    connection: Mapping,
    secrets: Mapping,
    env: Mapping[str, str],
    out: list[tuple[str, str]],
) -> None:
    """Append URL findings; messages never contain the resolved URL."""
    url = connection.get("url")
    if not isinstance(url, str) or not url.strip():
        return
    resolved, missing = _substitute(url, secrets, env)
    for name in missing:
        out.append((
            SEVERITY_WARNING,
            f"environment variable '{name}' is not set (referenced in "
            "connection.url); URL syntax not checked",
        ))
    if missing:
        return
    parsed = urlparse(resolved)
    scheme = (parsed.scheme or "").lower()
    if not scheme:
        out.append((
            SEVERITY_ERROR,
            "connection.url has no scheme (expected http, https, ws or wss)",
        ))
        return
    if scheme not in ALLOWED_MCP_URL_SCHEMES:
        out.append((
            SEVERITY_ERROR,
            f"connection.url uses unsupported scheme '{scheme}' "
            "(allowed: http, https, ws, wss)",
        ))
        return
    if not parsed.netloc:
        out.append((SEVERITY_ERROR, "connection.url has no host"))
        return
    if parsed.username is not None or parsed.password is not None:
        out.append((
            SEVERITY_ERROR,
            "connection.url embeds plaintext credentials — use an env "
            "reference (${VAR})",
        ))


def _iter_secret_slots(connection: Mapping):
    """Yield ``(path, value, allow_scheme_prefix)`` for credential slots."""
    headers = connection.get("headers")
    if isinstance(headers, Mapping):
        for key, value in headers.items():
            if _is_sensitive_key(str(key)):
                yield f"headers.{key}", value, True
    auth = connection.get("auth")
    if isinstance(auth, str):
        yield "auth", auth, True
    elif isinstance(auth, Mapping):
        for key, value in auth.items():
            if _is_sensitive_key(str(key)):
                yield f"auth.{key}", value, True
    env_map = connection.get("env")
    if isinstance(env_map, Mapping):
        for key, value in env_map.items():
            if _is_sensitive_key(str(key)):
                yield f"env.{key}", value, False
    for key, value in connection.items():
        if key in ("headers", "auth", "env", "url", "auth-contract"):
            continue
        if _is_sensitive_key(str(key)):
            yield str(key), value, False


def _check_secret_references(
    connection: Mapping,
    secrets: Mapping,
    env: Mapping[str, str],
    out: list[tuple[str, str]],
) -> None:
    """Append ERRORs for literal credentials — never the literal itself."""
    for path, value, allow_prefix in _iter_secret_slots(connection):
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            continue
        text = str(value).strip()
        if not text:
            continue
        if _is_env_reference(text, allow_scheme_prefix=allow_prefix):
            for name in _env_ref_names(text):
                if _lookup_reference(name, secrets, env) is None:
                    out.append((
                        SEVERITY_WARNING,
                        f"environment variable '{name}' is not set "
                        f"(referenced in connection.{path})",
                    ))
            continue
        out.append((
            SEVERITY_ERROR,
            f"plaintext secret in connection.{path} — use an env reference "
            "(${VAR}); the literal value is not echoed",
        ))


#: Decorative identity headers (``X-Project-ID``, ``X-User-ID``, ...). The
#: server never reads them for identity; the single credential header is the
#: only auth-relevant slot (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07, IC-1).
_IDENTITY_HEADER_RE = re.compile(r"(?i)^x-[a-z0-9]+(?:-[a-z0-9]+)*-id$")


def _identity_header_names(headers: Mapping) -> list[str]:
    """Header names matching the decorative ``X-*-ID`` identity pattern."""
    names: list[str] = []
    for key in headers:
        text = str(key)
        if _IDENTITY_HEADER_RE.match(text) and text not in names:
            names.append(text)
    return names


def _check_connection_headers(
    connection: Mapping, out: list[tuple[str, str]],
) -> None:
    """Append one ERROR per structural header-contract violation.

    Called only for entries that opt in with
    ``connection.auth-contract: single-credential`` (IC-8), so unrelated
    servers keep their own header semantics. Exactly one credential-bearing
    header is allowed, and no ``X-*-ID`` identity header. Names only — header
    values are never echoed.
    """
    headers = connection.get("headers")
    if not isinstance(headers, Mapping):
        return
    credential = [
        str(key) for key in headers if _is_sensitive_key(str(key))
    ]
    if len(credential) > 1:
        out.append((
            SEVERITY_ERROR,
            "connection.headers carries "
            f"{len(credential)} credential headers "
            f"({', '.join(credential)}) — exactly one is expected",
        ))
    identity = _identity_header_names(headers)
    if identity:
        out.append((
            SEVERITY_ERROR,
            "identity header(s) "
            f"{', '.join(identity)} in connection.headers are decorative and "
            "must be removed — keep only the single credential header",
        ))


def _dropped_cwd_formats(connection: Mapping, formats: list[str]) -> list[str]:
    """Formats that would drop the connection's ``cwd`` (#814).

    Reuses the writer's ``cwd-capable`` trait — no second format list — so a
    format added or removed in ``_FORMAT_TRAITS`` changes writer, validation and
    this warning together. ``cwd`` is only relevant for a stdio connection and
    only when a value is actually set.
    """
    cwd = connection.get("cwd")
    if not isinstance(cwd, str) or not cwd.strip():
        return []
    if connection.get("type") != "stdio":
        return []
    return [fmt for fmt in formats if not format_supports_cwd(fmt)]


def _active_mcp_formats(agent_meta_root: Path, config: dict) -> list[str]:
    """Resolved ``mcp-config.format`` values of the active providers (#814).

    Data-driven: the only inputs are the provider registry and the project's
    ``ai-providers`` selection — never a provider name. ``load_providers_config``
    already applied the ``surface-version`` → ``surface-formats`` selection, so
    the value matches what the writer dispatches on.

    Fail-soft: an unreadable registry yields ``[]`` (no ``cwd`` warning), so the
    advisory check can never break ``--validate``.
    """
    try:
        from .deactivation import get_active_providers
        from .providers import load_providers_config

        provider_config = load_providers_config(Path(agent_meta_root), config)
        formats: list[str] = []
        for provider in get_active_providers(config, provider_config):
            entry = provider_config.get(provider)
            mcp_config = entry.get("mcp-config") if isinstance(entry, dict) else None
            fmt = mcp_config.get("format") if isinstance(mcp_config, dict) else None
            if isinstance(fmt, str) and fmt and fmt not in formats:
                formats.append(fmt)
        return formats
    except Exception:  # noqa: BLE001 - advisory, never breaks --validate
        return []


def _plugin_preferred_findings(
    agent_meta_root: Path, config: dict, registry: dict, active: list,
    home: Optional[Path] = None,
) -> list[tuple[str, str, str]]:
    """INFO per (server, provider) whose catalog entry is skipped (IC-7/IC-8).

    Pure data: active providers, their ``external_plugins_file`` capability and
    the catalog's ``plugin-preferred`` / ``external-plugin-id-prefix``. A plugin
    that is not verifiably active yields no finding — the entry is emitted as
    before and the ``mcp.duplicate-plugin`` WARN stays the signal.

    Fail-soft like the rest of the advisory checks: an unreadable provider
    registry yields no findings, so ``--validate`` can never break on it.
    """
    try:
        from .deactivation import get_active_providers
        from .providers import load_providers_config

        provider_config = load_providers_config(Path(agent_meta_root), config)
        out: list[tuple[str, str, str]] = []
        for provider in get_active_providers(config, provider_config):
            entry = provider_config.get(provider)
            if not isinstance(entry, Mapping):
                continue
            for name in active or []:
                decision = skip_decision(
                    str(name), registry.get(name), provider, entry, home
                )
                if decision is None or decision.reason != REASON_PLUGIN_PREFERRED:
                    continue
                out.append((
                    str(name),
                    SEVERITY_INFO,
                    f"server '{name}': catalog entry not emitted for {provider} — "
                    f"plugin active ({decision.plugin_file})",
                ))
        return out
    except Exception:  # noqa: BLE001 - advisory, never breaks --validate
        return []


def validate_mcp_health(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    env: Optional[Mapping[str, str]] = None,
    registry: Optional[dict] = None,
    active: Optional[list] = None,
    formats: Optional[list] = None,
    home: Optional[Path] = None,
) -> list[tuple[str, str, str]]:
    """Return ``(server, severity, message)`` findings for ``--validate``.

    Structural only (``urllib.parse``), never a network call (#1262 / C1).
    URL placeholders resolve from ``secrets.local.yaml`` then the environment;
    a missing variable degrades to a WARNING, never an exception. Secrets must
    stay env references — a literal credential is an ERROR, and the literal is
    never part of the message.

    ``registry``/``active`` may be pre-loaded by the caller to avoid re-reading
    the plugin catalog; otherwise they are resolved here. ``formats`` are the
    resolved ``mcp-config.format`` values of the active providers (``None``
    resolves them the same way) and drive the ``cwd`` capability warning
    (#814). Malformed catalog entries are skipped, so an advisory check can
    never break ``--validate``. ``home`` overrides the root of the provider's
    user-level plugin file for the IC-7 ``mcp.plugin-preferred`` INFO finding.
    """
    env_vars = os.environ if env is None else env
    findings: list[tuple[str, str, str]] = []
    try:
        if registry is None:
            registry = load_mcp_registry(
                Path(agent_meta_root), config, Path(project_root)
            )
        if not isinstance(registry, dict):
            registry = {}
        if active is None:
            active = resolve_active_mcp_servers(
                config, Path(agent_meta_root), Path(project_root), registry=registry
            )
        secrets = _load_secrets(Path(project_root))
        if formats is None:
            formats = _active_mcp_formats(Path(agent_meta_root), config)
    except Exception:  # noqa: BLE001 - advisory, never breaks --validate
        return findings

    for name in active or []:
        server = registry.get(name)
        if not isinstance(server, dict):
            continue
        generated_by = server.get("config-generated-by")
        if isinstance(generated_by, str) and generated_by.strip():
            # (#814 AC-2b/AC-3) An entry whose host config is written by an
            # external tool (e.g. ``projectatlas init``) cannot be synthesised
            # here — the emitted entry may not be runnable until that command
            # ran in the repository. Advisory only, never an exception.
            findings.append((
                str(name),
                SEVERITY_WARNING,
                f"server '{name}': host config is generated by '{generated_by}' — "
                "the emitted entry may not be runnable until that command ran in "
                "this repository",
            ))
        connection = server.get("connection")
        if not isinstance(connection, dict):
            # ``connection: "sse"`` (a string override) has nothing to inspect.
            continue
        unknown = unknown_connection_keys(connection)
        if unknown:
            # (#814 AC-4) The builder consumes a fixed key set; anything else
            # was dropped silently and never reached the provider config.
            findings.append((
                str(name),
                SEVERITY_WARNING,
                f"server '{name}': unsupported connection key(s) "
                f"{', '.join(unknown)} — ignored by the provider-config builder",
            ))
        dropped_cwd = _dropped_cwd_formats(connection, formats or [])
        if dropped_cwd:
            # (#814) An unverified format must not receive ``cwd`` (a strict
            # schema rejects the whole server entry), but the drop is never
            # silent: name the server and every active format that drops it.
            findings.append((
                str(name),
                SEVERITY_WARNING,
                f"server '{name}': connection.cwd is dropped for format(s) "
                f"{', '.join(dropped_cwd)} — cwd support is unverified there, "
                "so the key is not emitted",
            ))
        server_findings: list[tuple[str, str]] = []
        if connection.get("auth-contract") == AUTH_CONTRACT_SINGLE_CREDENTIAL:
            # Opt-in contract (IC-8): flagged only for entries that declare it,
            # so untouched servers with unverified header semantics stay green.
            _check_connection_headers(connection, server_findings)
        _check_url(connection, secrets, env_vars, server_findings)
        _check_secret_references(connection, secrets, env_vars, server_findings)
        for severity, message in server_findings:
            findings.append((str(name), severity, f"server '{name}': {message}"))
    findings.extend(
        _plugin_preferred_findings(
            Path(agent_meta_root), config, registry, list(active or []), home
        )
    )
    return findings
