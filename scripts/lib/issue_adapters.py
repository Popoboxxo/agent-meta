"""YAML-driven tracker adapter registry (SPEC-issue-label-taxonomy-2026-11-09, IC-3).

The tracker API is described as data in ``config/issue-adapters.yaml``; this module
turns that data into ``AdapterConfig`` objects and enforces the transport rules
H-1/H-2/H-3/H-6 **at load time** (not at request time), so a broken adapter fails
before any HTTP call is attempted.

No adapter name appears in this module's control flow — selection goes through
``git.platform``, the ``aliases`` data and the adapter id, and later behaviour goes
through capability flags (T16-T20).
"""
from __future__ import annotations

import copy
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from .io import _deep_merge, _load_yaml_or_json
from .issue_conventions import IssueConfigError

ISSUE_ADAPTERS_CONFIG_YAML = "config/issue-adapters.yaml"

#: Hosts for which plain http is tolerated (loopback test trackers, H-1).
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})

#: The only path placeholders (IC-3 rule 6).
PATH_PLACEHOLDERS = frozenset({"name", "id", "owner", "repo", "project_id"})

#: ``<Header-Name>: [<scheme words> ]{token}`` — the credential slot closes the
#: header, so no literal may follow it (H-6).
_HEADER_WITH_TOKEN = re.compile(
    r"^[A-Za-z][A-Za-z0-9-]*:[ \t]*(?:[A-Za-z]+[ \t]+)*\{token\}$"
)
_ENV_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_PATH_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")

#: Keys a project may override per adapter (IC-1, closed value per adapter).
_OVERRIDABLE_KEYS = frozenset(
    {"taxonomy", "mapping", "base-url", "api", "ids", "pagination", "auth", "defaults"}
)

_BANNED_AUTH_KEYS = ("token", "password", "secret")


@dataclass(frozen=True)
class AdapterConfig:
    """One resolved tracker adapter.

    ``auth_env`` is the name of the environment variable, never the token itself;
    ``auth_header`` is the header template containing ``{token}``.
    """

    id: str
    kind: str
    auth_env: str
    auth_header: str
    base_url: str
    defaults: dict
    api: dict
    ids: Optional[dict]
    pagination: dict
    capabilities: frozenset
    aliases: dict


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _expand_env(value: str) -> str:
    """Expand ``{ENV_NAME}`` placeholders from the environment.

    Only ``base-url`` may carry them (H-2: the host lives in the environment, not
    in ``project.yaml``). An unset variable leaves the placeholder in place; the
    URL is then validated when the request is built, not at load time.
    """

    def _replace(match):
        name = match.group(1)
        if name in PATH_PLACEHOLDERS:
            return match.group(0)
        return os.environ.get(name, match.group(0))

    return _ENV_PLACEHOLDER.sub(_replace, value)


def _authority_text(url: str) -> str:
    """Textual authority of a URL that may still contain placeholders.

    Works without parsing, so an unresolved env placeholder cannot hide a
    userinfo section (``user:pw@host``).
    """
    rest = url.split("://", 1)[1] if "://" in url else url
    return re.split(r"[/?#]", rest, maxsplit=1)[0]


def _host_prefix(url: str) -> str:
    """Leading literal+placeholder host prefix of an env-derived framework URL.

    ``"{GITEA_URL}/api/v1"`` -> ``"{GITEA_URL}"``,
    ``"https://{HOST}/api"`` -> ``"https://{HOST}"``. Empty when the URL carries
    no leading ``{NAME}`` placeholder.
    """
    match = re.match(r"^[^{]*\{[A-Za-z_][A-Za-z0-9_]*\}", url)
    return match.group(0) if match else ""


def _check_pinned_prefix(adapter_id: str, prefix: str) -> None:
    """Enforce H-1 on the literal part of a framework host prefix."""
    literal = prefix.split("{", 1)[0]
    if not literal:
        return  # scheme and host come entirely from the environment
    parts = urlsplit(prefix)
    scheme = (parts.scheme or "").lower()
    host = (parts.hostname or "").lower()
    if scheme == "https" or (scheme == "http" and host in LOOPBACK_HOSTS):
        return
    raise IssueConfigError(
        f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' framework base-url "
        f"prefix {literal!r} must use https (H-1); plain http is allowed for loopback "
        f"hosts only ({', '.join(sorted(LOOPBACK_HOSTS))})."
    )


def _check_host_pin(adapter_id: str, base_url: str, framework_base_url: str) -> None:
    """H-2: an override may change the path only — never the host.

    A framework URL with a placeholder host (``{GITEA_URL}/api/v1``) pins the
    placeholder itself: the override must start with the identical prefix and
    append a plain path. A framework URL with a literal host pins scheme+netloc.
    """
    if not framework_base_url:
        return
    if "{" in framework_base_url:
        prefix = _host_prefix(framework_base_url)
        if not prefix:
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' framework "
                f"base-url {framework_base_url!r} carries a placeholder without a "
                "leading host prefix; the host cannot be pinned (H-2)."
            )
        _check_pinned_prefix(adapter_id, prefix)
        if not base_url.startswith(prefix):
            raise IssueConfigError(
                f"issue-conventions.platform-overrides.{adapter_id}.base-url may keep "
                f"the host only (H-2): it must start with the env-derived framework "
                f"prefix {prefix!r}, got {base_url!r}."
            )
        remainder = base_url[len(prefix):]
        if remainder and (
            not remainder.startswith("/") or remainder.startswith("//") or "{" in remainder
        ):
            raise IssueConfigError(
                f"issue-conventions.platform-overrides.{adapter_id}.base-url may change "
                f"the path only (H-2): the remainder after {prefix!r} must be a plain "
                f"path, got {remainder!r}."
            )
        return
    framework = urlsplit(framework_base_url)
    candidate = urlsplit(base_url)
    if (candidate.scheme.lower(), candidate.netloc.lower()) != (
        framework.scheme.lower(),
        framework.netloc.lower(),
    ):
        raise IssueConfigError(
            f"issue-conventions.platform-overrides.{adapter_id}.base-url may change "
            f"the path only (H-2): scheme and host are pinned to "
            f"'{framework.scheme}://{framework.netloc}' by the framework, got "
            f"'{candidate.scheme}://{candidate.netloc}'."
        )


def _check_base_url(adapter_id: str, base_url: str, framework_base_url: str = "") -> str:
    """Enforce H-1 (https, loopback exception), H-2 (pinned host) and IC-6.

    Returns the env-expanded URL. The host pin is evaluated on the *unexpanded*
    value, so a placeholder host can only be kept verbatim — never substituted by
    the project.
    """
    if not base_url:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' has no 'base-url'. "
            "Declare the tracker base URL (https)."
        )
    _check_host_pin(adapter_id, base_url, framework_base_url)
    if "@" in _authority_text(base_url):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url {base_url!r} "
            "must not embed credentials (userinfo) — secrets are referenced by "
            "environment variable name only (IC-6)."
        )
    resolved = _expand_env(base_url)
    if "{" in resolved:
        # Host known only at request time (H-2); only literal parts are checkable.
        if "?" in resolved or "#" in resolved:
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url "
                f"{base_url!r} must not carry a query string or fragment (H-2)."
            )
        return resolved
    parts = urlsplit(resolved)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url "
            f"{resolved!r} is not an absolute http(s) URL."
        )
    if parts.username or parts.password:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url "
            f"{resolved!r} must not embed credentials (userinfo) — secrets are "
            "referenced by environment variable name only (IC-6)."
        )
    if parts.query or parts.fragment:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url "
            f"{resolved!r} must not carry a query string or fragment (H-2)."
        )
    host = (parts.hostname or "").lower()
    if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' base-url must use "
            f"https (H-1); plain http is allowed for loopback hosts only "
            f"({', '.join(sorted(LOOPBACK_HOSTS))})."
        )
    return resolved


def _check_api_paths(adapter_id: str, api: dict) -> None:
    """Enforce H-3 (relative path) and IC-3 rule 6 (whitelisted placeholders)."""
    for op in sorted(api):
        operation = api[op] or {}
        if not isinstance(operation, dict):
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op} must be "
                f"a mapping."
            )
        path = operation.get("path")
        if not isinstance(path, str) or not path:
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op} declares "
                "no 'path'."
            )
        if "://" in path or path.startswith("//") or ".." in path.split("/"):
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op}.path "
                f"{path!r} must be a relative path without scheme, '//' prefix or '..' "
                "(H-3)."
            )
        if not path.startswith("/"):
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op}.path "
                f"{path!r} must start with '/'."
            )
        for placeholder in _PATH_PLACEHOLDER.findall(path):
            if placeholder not in PATH_PLACEHOLDERS:
                raise IssueConfigError(
                    f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op}.path "
                    f"uses the unknown placeholder '{{{placeholder}}}'. Allowed: "
                    + ", ".join("{%s}" % p for p in sorted(PATH_PLACEHOLDERS))
                    + " (IC-3 rule 6)."
                )


def _check_auth(adapter_id: str, auth: dict) -> tuple:
    """Return ``(auth_env, auth_header)``; enforce IC-6 and H-6."""
    if not isinstance(auth, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' needs an 'auth' "
            "mapping with 'env' and 'header'."
        )
    for banned in _BANNED_AUTH_KEYS:
        if banned in auth:
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' declares "
                f"auth.{banned} — secrets are referenced by environment variable name "
                "only ('auth.env'), never stored in configuration (IC-6)."
            )
    auth_env = str(auth.get("env") or "").strip()
    if not auth_env:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' has no 'auth.env'. "
            "The name of the token environment variable is mandatory."
        )
    if not re.match(r"^[A-Z][A-Z0-9_]*$", auth_env):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' auth.env {auth_env!r} "
            "is not an environment variable name (expected e.g. 'GITHUB_TOKEN')."
        )
    auth_header = str(auth.get("header") or "").strip()
    if not auth_header:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' has no 'auth.header' "
            "template."
        )
    if "{token}" not in auth_header:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' auth.header "
            f"{auth_header!r} must contain exactly one '{{token}}' placeholder (H-6)."
        )
    if not _HEADER_WITH_TOKEN.match(auth_header):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' auth.header "
            f"{auth_header!r} contains a literal credential next to '{{token}}'. The "
            "template must be '<Header-Name>: [{scheme} ]{token}' (H-6)."
        )
    return auth_env, auth_header


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

def _project_overrides(config: dict) -> dict:
    """Return ``issue-conventions.platform-overrides`` (validated per adapter)."""
    section = (config or {}).get("issue-conventions") or {}
    if not isinstance(section, dict):
        return {}
    overrides = section.get("platform-overrides") or {}
    if not isinstance(overrides, dict):
        raise IssueConfigError(
            "issue-conventions.platform-overrides must be a mapping of adapter id to "
            "override object."
        )
    cleaned = {}
    for adapter_id, override in overrides.items():
        if not isinstance(override, dict):
            raise IssueConfigError(
                f"issue-conventions.platform-overrides.{adapter_id} must be a mapping."
            )
        unknown = sorted(set(override) - _OVERRIDABLE_KEYS)
        if unknown:
            raise IssueConfigError(
                f"issue-conventions.platform-overrides.{adapter_id} declares the "
                f"unknown key(s) {', '.join(unknown)}. Allowed: "
                + ", ".join(sorted(_OVERRIDABLE_KEYS))
                + "."
            )
        auth = override.get("auth")
        if isinstance(auth, dict):
            if "env" in auth:
                raise IssueConfigError(
                    f"issue-conventions.platform-overrides.{adapter_id}.auth.env is not "
                    "overridable — a project may change the header template, never the "
                    "token source (IC-6)."
                )
            for banned in _BANNED_AUTH_KEYS:
                if banned in auth:
                    raise IssueConfigError(
                        f"issue-conventions.platform-overrides.{adapter_id}.auth."
                        f"{banned} is not allowed — only 'auth.header' (IC-6)."
                    )
        cleaned[adapter_id] = override
    return cleaned


def _build_adapter(adapter_id: str, raw: dict, override: dict) -> AdapterConfig:
    if not isinstance(raw, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' must be a mapping."
        )
    spec = copy.deepcopy(raw)
    if override:
        _deep_merge(spec, copy.deepcopy(override))

    auth_env, auth_header = _check_auth(adapter_id, spec.get("auth") or {})

    framework_base_url = str(raw.get("base-url") or "")
    base_url = _check_base_url(
        adapter_id, str(spec.get("base-url") or ""), framework_base_url
    )

    api = spec.get("api") or {}
    if not isinstance(api, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api must be a mapping."
        )
    _check_api_paths(adapter_id, api)

    pagination = spec.get("pagination") or {}
    if not isinstance(pagination, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' pagination must be a "
            "mapping."
        )

    ids = spec.get("ids")
    if ids is not None and not isinstance(ids, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' ids must be a mapping."
        )

    defaults = spec.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' defaults must be a "
            "mapping."
        )

    capabilities = spec.get("capabilities") or []
    if not isinstance(capabilities, (list, tuple)):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' capabilities must be "
            "a list of capability flags."
        )

    aliases = spec.get("aliases") or {}
    if not isinstance(aliases, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' aliases must be a "
            "mapping of platform name to adapter id."
        )

    return AdapterConfig(
        id=adapter_id,
        kind=str(spec.get("kind") or "http"),
        auth_env=auth_env,
        auth_header=auth_header,
        base_url=base_url,
        defaults=defaults,
        api=api,
        ids=ids,
        pagination=pagination,
        capabilities=frozenset(str(c) for c in capabilities),
        aliases={str(k): str(v) for k, v in aliases.items()},
    )


def load_issue_adapters(agent_meta_root: Path, config: Optional[dict] = None) -> dict:
    """Load the adapter registry and merge project overrides onto it.

    Project overrides come exclusively from
    ``issue-conventions.platform-overrides.<adapter>`` and may change paths, the
    path prefix, header template, ids, pagination and defaults — never the token
    source and never scheme/host.
    """
    data, _ = _load_yaml_or_json(Path(agent_meta_root) / ISSUE_ADAPTERS_CONFIG_YAML)
    raw = (data or {}).get("adapters") or {}
    if not isinstance(raw, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: 'adapters' must be a mapping."
        )
    overrides = _project_overrides(config or {})
    unknown = sorted(set(overrides) - set(raw))
    if unknown:
        raise IssueConfigError(
            "issue-conventions.platform-overrides names the unknown adapter(s) "
            f"{', '.join(unknown)}. Known: {', '.join(sorted(raw))}."
        )
    adapters = {}
    for adapter_id in sorted(raw):
        if str(adapter_id).startswith("_"):
            continue
        adapters[adapter_id] = _build_adapter(
            adapter_id, raw[adapter_id] or {}, overrides.get(adapter_id) or {}
        )
    return adapters


def _alias_target(adapters: dict, platform: str) -> str:
    """Resolve a platform name through the ``aliases`` data (K-3)."""
    lowered = platform.strip().lower()
    for adapter in adapters.values():
        for name, target in adapter.aliases.items():
            if name.strip().lower() == lowered:
                return str(target).lower()
    return ""


def select_adapter(adapters: dict, configured: str, config: Optional[dict] = None) -> AdapterConfig:
    """Select the adapter for ``issue-conventions.adapter``.

    ``inherit`` (the default) resolves ``git.platform`` and then the alias table —
    ``Codeberg`` is an alias of an adapter, not an adapter of its own (K-3). No
    provider name appears in this function.
    """
    if not adapters:
        raise IssueConfigError(
            f"No tracker adapters are declared in {ISSUE_ADAPTERS_CONFIG_YAML}."
        )
    name = str(configured or "inherit").strip()
    # NIT 9: adapter keys are matched case-insensitively on both sides (alias
    # targets already resolve to lower case).
    by_id = {str(key).lower(): value for key, value in adapters.items()}
    if not name or name == "inherit":
        platform = ((config or {}).get("git") or {}).get("platform") or ""
        candidate = str(platform).strip().lower()
        alias = _alias_target(adapters, candidate)
        if alias:
            candidate = alias
        if candidate in by_id:
            return by_id[candidate]
        raise IssueConfigError(
            "'issue-conventions.adapter: inherit' cannot be resolved: git.platform "
            f"{platform!r} maps to no adapter id and no alias. Known adapters: "
            f"{', '.join(sorted(adapters))}; set 'issue-conventions.adapter' explicitly."
        )
    lowered = name.lower()
    if lowered in by_id:
        return by_id[lowered]
    alias = _alias_target(adapters, lowered)
    if alias in by_id:
        return by_id[alias]
    raise IssueConfigError(
        f"Unknown tracker adapter '{name}'. Known adapters: "
        f"{', '.join(sorted(adapters))}."
    )


def resolved_adapter_dump(adapter: AdapterConfig) -> dict:
    """Admin/explain-safe projection of an adapter: the env *name*, never a token."""
    return {
        "id": adapter.id,
        "kind": adapter.kind,
        "base-url": adapter.base_url,
        "auth": {"env": adapter.auth_env},
        "capabilities": sorted(adapter.capabilities),
    }
