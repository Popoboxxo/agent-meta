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
import hashlib
import json
import math
import os
import re
import socket
import time
import urllib.error
import urllib.request
import weakref
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional, Protocol
from urllib.parse import quote, unquote, urlencode, urlsplit

from .io import _deep_merge, _load_yaml_or_json, write_atomic
from .issue_conventions import (
    CreatePolicy,
    IssueConfigError,
    creation_policy,
    project_label,
)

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
        if "?" in path or "#" in path:
            # H-3 covers the scheme/'//'/'..' forms; a query or fragment would
            # smuggle a second request target past the placeholder whitelist.
            raise IssueConfigError(
                f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter_id}' api.{op}.path "
                f"{path!r} must not carry a query string or fragment ('?'/'#')."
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


def _adapters_config_path(agent_meta_root: Path) -> Path:
    """Path of the adapter registry for *agent_meta_root*.

    The registry is framework data. A partial/fixture root without
    ``config/issue-adapters.yaml`` (e.g. a minimal temp checkout or an archived
    baseline tree) falls back to the registry shipped with this module so the
    default-enabled issue conventions still resolve ``adapter: inherit``
    (``variables.GIT_PLATFORM`` > ``git.platform`` > schema default). A present
    but invalid file still fails closed in the loader below.
    """
    candidate = Path(agent_meta_root) / ISSUE_ADAPTERS_CONFIG_YAML
    if candidate.exists():
        return candidate
    fallback = Path(__file__).resolve().parents[2] / ISSUE_ADAPTERS_CONFIG_YAML
    return fallback if fallback.exists() else candidate


def load_issue_adapters(agent_meta_root: Path, config: Optional[dict] = None) -> dict:
    """Load the adapter registry and merge project overrides onto it.

    Project overrides come exclusively from
    ``issue-conventions.platform-overrides.<adapter>`` and may change paths, the
    path prefix, header template, ids, pagination and defaults — never the token
    source and never scheme/host.
    """
    data, _ = _load_yaml_or_json(_adapters_config_path(agent_meta_root))
    raw = (data or {}).get("adapters") or {}
    if not isinstance(raw, dict):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: 'adapters' must be a mapping."
        )
    overrides = _project_overrides(config or {})
    visible = sorted(adapter_id for adapter_id in raw
                     if not str(adapter_id).startswith("_"))
    unknown = sorted(set(overrides) - set(visible))
    if unknown:
        raise IssueConfigError(
            "issue-conventions.platform-overrides names the unknown adapter(s) "
            f"{', '.join(unknown)}. Known: {', '.join(visible)}."
        )
    adapters = {}
    for adapter_id in visible:
        adapters[adapter_id] = _build_adapter(
            adapter_id, raw[adapter_id] or {}, overrides.get(adapter_id) or {}
        )
    return adapters


#: The meta-optimizer sentinel render (IC-24) wraps every text variable as
#: ``QZ<NAME>QZ<value>ZQ<NAME>ZQ``. Adapter selection inherits the platform
#: from ``variables.GIT_PLATFORM``; unwrapping keeps the optimizer render on
#: the same adapter as the real sync instead of failing on the sentinel token.
_OPTIMIZER_SENTINEL = re.compile(r"^QZ([A-Z0-9_]+)QZ(.*)ZQ\1ZQ$", re.DOTALL)


def _unwrap_optimizer_sentinel(value: str) -> str:
    match = _OPTIMIZER_SENTINEL.match(value)
    return match.group(2) if match else value


def _configured_platform(config: Optional[dict]) -> str:
    """Resolve the platform used by ``adapter: inherit``.

    Mirrors the canonical ``GIT_PLATFORM`` resolution (explicit
    ``variables.GIT_PLATFORM`` > ``git.platform`` > schema default ``GitHub``)
    so a project without a ``git`` section — the common case since #1211 —
    still resolves an adapter instead of failing the whole sync.
    """
    config = config or {}
    variables = config.get("variables")
    platform = variables.get("GIT_PLATFORM") if isinstance(variables, dict) else None
    if platform:
        platform = _unwrap_optimizer_sentinel(str(platform))
    if not platform:
        git_section = config.get("git")
        platform = (
            git_section.get("platform") if isinstance(git_section, dict) else None
        )
    return str(platform or "GitHub").strip()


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
        platform = _configured_platform(config)
        candidate = platform.lower()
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


# ---------------------------------------------------------------------------
# Repository identity: parser + precedence chain (T15, AC-16 / D9 / K-12)
# ---------------------------------------------------------------------------

#: Schemes accepted in a remote URL. Data, never a provider switch.
_URL_SCHEMES = frozenset({"http", "https", "ssh", "git"})

#: ``user@host:path`` scp-like form (``git@github.com:owner/repo.git``).
_SCP_FORM = re.compile(r"^(?P<user>[^@/\s]+)@(?P<host>[^:/\s]+):(?P<path>[^\s]+)$")


@dataclass(frozen=True)
class RepositoryIdentity:
    """Tracker repository identity, derived from one of three sources (D9).

    ``project_id`` is the URL-encoded full project path (``group%2Fsub%2Frepo``
    for a subgroup tracker, ``owner%2Frepo`` otherwise); ``host`` stays empty
    when the source carried no host (override section, CI env).
    """

    owner: str
    repo: str
    project_id: str = ""
    host: str = ""


def _path_segments(path: str) -> list:
    """Split a project path/URL path into non-empty segments, dropping ``.git``."""
    text = (path or "").strip().strip("/")
    if text.lower().endswith(".git"):
        text = text[:-4].rstrip("/")
    return [segment for segment in text.split("/") if segment]


def _identity_from_segments(segments: list, host: str) -> "RepositoryIdentity":
    """Build the identity from at least two segments: first = owner, last = repo.

    The full path becomes ``project_id``; a subgroup path therefore yields
    ``owner == <group>``, ``repo == <repo>`` and ``project_id == quote(path)``.
    """
    project = "/".join(segments)
    return RepositoryIdentity(
        owner=segments[0],
        repo=segments[-1],
        project_id=quote(project, safe=""),
        host=host,
    )


def _unparsable_remote(raw: str) -> IssueConfigError:
    """The one error ``parse_remote_url`` raises, always naming the URL (AC-16)."""
    shown = raw if raw else "<empty>"
    return IssueConfigError(
        f"Cannot parse the repository identity from the git remote URL {shown!r}. "
        "Supported forms are 'https://<host>/<owner>/<repo>[.git]', "
        "'ssh://<host>/<owner>/<repo>[.git]', 'git@<host>:<owner>/<repo>[.git]' "
        "and a subgroup path 'https://<host>/<group>/<sub>/<repo>'. "
        "Set 'issue-conventions.repository.owner' and '.repo' explicitly, or "
        "provide 'GITHUB_REPOSITORY' / 'CI_PROJECT_PATH' in the environment."
    )


def _slug_identity(
    value: str, *, min_segments: int, max_segments: Optional[int] = None
) -> Optional[RepositoryIdentity]:
    """Parse a CI slug such as ``owner/repo`` or ``group/sub/repo``; None if unfit."""
    segments = _path_segments(value)
    if len(segments) < min_segments:
        return None
    if max_segments is not None and len(segments) > max_segments:
        return None
    return _identity_from_segments(segments, "")


def parse_remote_url(url: str) -> RepositoryIdentity:
    """Parse one of the four supported remote forms, offline (no subprocess).

    Which part becomes ``project_id`` versus ``owner``/``repo`` follows the host
    and path shape only: both are always populated, never an empty value.
    Raises ``IssueConfigError`` naming the URL when nothing fits.
    """
    raw = (url or "").strip()
    if raw:
        scp = _SCP_FORM.match(raw)
        if scp:
            segments = _path_segments(scp.group("path"))
            if len(segments) >= 2:
                return _identity_from_segments(segments, scp.group("host"))
        parts = urlsplit(raw)
        if parts.scheme.lower() in _URL_SCHEMES and parts.netloc:
            segments = _path_segments(parts.path)
            if len(segments) >= 2:
                return _identity_from_segments(segments, parts.hostname or "")
    raise _unparsable_remote(raw)


def parse_github_repository_env(value: str) -> Optional[RepositoryIdentity]:
    """``GITHUB_REPOSITORY`` is exactly ``owner/repo``; anything else is unparsable."""
    return _slug_identity(value, min_segments=2, max_segments=2)


def parse_ci_project_path(value: str) -> Optional[RepositoryIdentity]:
    """``CI_PROJECT_PATH`` is ``group/repo`` or ``group/sub/repo`` (encoded project id)."""
    return _slug_identity(value, min_segments=2)


#: Last precedence level, in order: (env variable, parser). Data, not a provider switch.
_CI_ENV_PARSERS = (
    ("GITHUB_REPOSITORY", parse_github_repository_env),
    ("CI_PROJECT_PATH", parse_ci_project_path),
)


def _repository_override(config: dict) -> Optional[RepositoryIdentity]:
    """Level 1: ``issue-conventions.repository.{owner,repo}`` / ``project-id``."""
    section = (config or {}).get("issue-conventions")
    override = section.get("repository") if isinstance(section, dict) else None
    if not isinstance(override, dict):
        return None
    owner = str(override.get("owner") or "").strip()
    repo = str(override.get("repo") or "").strip()
    project_id = str(override.get("project-id") or "").strip()
    if project_id:
        # The identity contract stores the id URL-encoded and inserts it into
        # the request path verbatim: accept a raw path ("group/sub/repo") as
        # well as an already-encoded id, but always keep the single-encoded
        # form (no "%252F" double encoding, no extra path segments).
        project_id = quote(unquote(project_id), safe="")
    if owner and repo:
        return RepositoryIdentity(
            owner=owner,
            repo=repo,
            project_id=project_id or quote(f"{owner}/{repo}", safe=""),
            host="",
        )
    if project_id:
        # A project id alone is still a complete identity if it decodes to a path.
        segments = _path_segments(unquote(project_id))
        if len(segments) >= 2:
            return RepositoryIdentity(
                owner=segments[0],
                repo=segments[-1],
                project_id=project_id,
                host="",
            )
    return None


def _remote_url(config: dict) -> str:
    """Level 2: ``git.remote-url`` (may be empty, never shelled out for)."""
    git_section = (config or {}).get("git")
    if not isinstance(git_section, dict):
        return ""
    return str(git_section.get("remote-url") or "").strip()


def _missing_repository(remote: str) -> IssueConfigError:
    """The one error ``resolve_repository`` raises: all three ways, no empty value."""
    message = (
        "Cannot determine the tracker repository: all three sources are "
        "missing or unparsable. Set 'issue-conventions.repository.owner' and "
        "'issue-conventions.repository.repo' (or '.project-id'), or 'git.remote-url', "
        "or the 'GITHUB_REPOSITORY' / 'CI_PROJECT_PATH' environment variable."
    )
    if remote:
        message += f" The configured git.remote-url {remote!r} is not parsable."
    return IssueConfigError(message)


def resolve_repository(
    config: Optional[dict],
    resolved: Optional[object],
    *,
    env: Optional[dict] = None,
) -> RepositoryIdentity:
    """Resolve the tracker repository identity with the strict precedence D9/K-12.

    Levels: ``issue-conventions.repository.*`` -> ``git.remote-url`` -> CI env
    (``GITHUB_REPOSITORY``, then ``CI_PROJECT_PATH``). A source is only accepted
    when it parses completely; otherwise it is skipped in favour of the next
    level, and a single ``IssueConfigError`` is raised when all three fail.

    ``resolved`` is the ``ResolvedTaxonomy`` of ``resolve_issue_conventions``
    (possibly ``enabled=False``); it is accepted for call-site symmetry and
    deliberately not read — the override is read from ``config`` directly.
    Pure data logic (K-4): no shell call, no network.
    """
    identity = _repository_override(config or {})
    remote = _remote_url(config or {})
    if identity is None and remote:
        try:
            identity = parse_remote_url(remote)
        except IssueConfigError:
            identity = None
    if identity is None:
        environment = os.environ if env is None else env
        for variable, parser in _CI_ENV_PARSERS:
            identity = parser(str(environment.get(variable) or ""))
            if identity is not None:
                break
    if identity is None:
        raise _missing_repository(remote)
    return identity


# ---------------------------------------------------------------------------
# HTTP executor: transport, auth, URL encoding, retry (T16, AC-8 / IC-6 / §4.12)
# ---------------------------------------------------------------------------

#: Per-request socket timeout in seconds (D14: a timeout is an error, no retry).
DEFAULT_TIMEOUT_SECONDS = 15.0

#: ``Retry-After`` handling (K-17): default on a missing/unparsable header, cap.
RETRY_AFTER_DEFAULT_SECONDS = 1.0
RETRY_AFTER_CAP_SECONDS = 30.0

#: The only status that is retried, and only once (D14/K-17).
RETRY_STATUS = 429

#: Placeholders a body template may use (T16 Step 2). Bodies are JSON, never
#: URL-encoded.
BODY_PLACEHOLDERS = frozenset(
    {"name", "color", "description", "owner", "repo", "project_id"}
)

#: ``.env`` in the project root is the only non-environment token source (IC-6).
DOTENV_FILENAME = ".env"

#: Defensive bound for the pagination loop (a broken ``pagination`` block must
#: never turn into an endless run).
MAX_PAGES = 1000

#: Name→id maps, keyed by transport so one run resolves the map exactly once.
_ID_MAP_CACHE = weakref.WeakKeyDictionary()

_REDACTED = "<redacted>"


class TransportError(Exception):
    """A transport-level failure (timeout, DNS, TLS) — never retried (K-17)."""


class TrackerRequestError(Exception):
    """A tracker exchange that did not end in a 2xx status.

    Carries the status so the apply engine (T18) can classify a partial failure
    without re-parsing the payload.
    """

    def __init__(self, status: int, message: str, payload=None):
        super().__init__(message)
        self.status = status
        self.payload = payload


class HttpTransport(Protocol):
    """One HTTP exchange, redirects disabled by construction.

    ``send`` returns ``(status, payload)`` where ``payload`` is the decoded JSON
    body (or the raw text). Two optional attributes are read by ``request``:

    * ``sleep`` — used for the single ``429`` wait, so tests never wait;
    * ``last_headers`` — the response headers of the last exchange, the only
      place ``Retry-After`` can come from.

    A transport without them falls back to ``time.sleep`` and "no header".
    """

    def send(
        self,
        method: str,
        url: str,
        headers: dict,
        body: Optional[bytes] = None,
    ) -> tuple:
        ...


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """H-5: a 3xx is an error, never a hop.

    Returning ``None`` makes urllib treat the response as unhandled, so
    ``HTTPDefaultErrorHandler`` turns it into an ``HTTPError`` with the 3xx
    status: the second host is never contacted and the auth header never leaves
    the pinned host.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _build_no_redirect_opener():
    """``build_opener`` replaces its default redirect handler with ours."""
    return urllib.request.build_opener(_NoRedirectHandler())


def _parse_payload(raw) -> object:
    """Decode a response body: JSON when possible, text otherwise."""
    if raw is None:
        return None
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", "replace")
    else:
        text = str(raw)
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError:
        return text


class UrllibTransport:
    """stdlib transport (``urllib.request``) with a no-redirect opener.

    ``timeout`` defaults to 15 s, ``sleep`` and ``urlopen`` are injectable: the
    tests pass a fake opener and a recording sleep, so no socket and no waiting
    is involved.
    """

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        sleep=time.sleep,
        urlopen=None,
    ):
        self.timeout = timeout
        self.sleep = sleep
        self.last_headers = {}
        opener = _build_no_redirect_opener() if urlopen is None else None
        self._open = urlopen if urlopen is not None else opener.open

    def send(
        self,
        method: str,
        url: str,
        headers: dict,
        body: Optional[bytes] = None,
    ) -> tuple:
        outgoing = urllib.request.Request(url, data=body, method=str(method).upper())
        for name, value in headers.items():
            outgoing.add_header(str(name), str(value))
        try:
            response = self._open(outgoing, timeout=self.timeout)
            try:
                self.last_headers = dict(response.headers)
                return int(response.status), _parse_payload(response.read())
            finally:
                response.close()
        except urllib.error.HTTPError as exc:
            self.last_headers = dict(exc.headers or {})
            return int(exc.code), _parse_payload(exc.read())
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            # No token in the message: the transport never sees it in the URL.
            raise TransportError(f"{type(exc).__name__}: {exc}") from None


def _http_date_delay(text: str) -> Optional[float]:
    """Seconds until an HTTP-date ``Retry-After`` value; None when unparsable."""
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (when - datetime.now(timezone.utc)).total_seconds()


def retry_delay(retry_after: Optional[str]) -> float:
    """Wait before the single retry (D14): seconds or HTTP-date, capped at 30 s.

    A missing or unparsable header yields 1 s; a negative delta clamps to 0.
    """
    if retry_after is None:
        return RETRY_AFTER_DEFAULT_SECONDS
    text = str(retry_after).strip()
    if not text:
        return RETRY_AFTER_DEFAULT_SECONDS
    try:
        seconds = float(text)
    except ValueError:
        seconds = _http_date_delay(text)
    # NaN compares false against everything: min/max would pass it through and
    # time.sleep(nan) raises instead of using the documented 1 s fallback.
    if seconds is None or math.isnan(seconds):
        return RETRY_AFTER_DEFAULT_SECONDS
    return min(max(seconds, 0.0), RETRY_AFTER_CAP_SECONDS)


def _parse_dotenv(path: Path) -> dict:
    """Minimal ``KEY=VALUE`` reader: no expansion, no echo, no dependency.

    Missing or unreadable file yields an empty mapping.
    """
    values = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for line in text.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[len("export "):].strip()
        key, separator, value = entry.partition("=")
        key = key.strip()
        if not separator or not key:
            continue
        values[key] = _unquote_env_value(value.strip())
    return values


def _unquote_env_value(value: str) -> str:
    """Strip one pair of matching surrounding quotes (``.env`` convention)."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def resolve_token(
    adapter: AdapterConfig,
    *,
    env: Optional[dict] = None,
    project_root: Optional[Path] = None,
) -> str:
    """The adapter token: ``auth.env`` from the environment, else ``.env``.

    A token is mandatory (IC-6): a missing one is an ``IssueConfigError`` raised
    *before* any request, never a silent anonymous call. The error names the
    variable, never a value (H-7).
    """
    environment = os.environ if env is None else env
    token = str(environment.get(adapter.auth_env) or "").strip()
    if token:
        return token
    root = Path(project_root) if project_root is not None else Path.cwd()
    token = str(_parse_dotenv(root / DOTENV_FILENAME).get(adapter.auth_env) or "").strip()
    if token:
        return token
    raise IssueConfigError(
        f"No tracker token for adapter '{adapter.id}': the environment variable "
        f"'{adapter.auth_env}' is unset and no '{DOTENV_FILENAME}' entry in the project "
        "root provides it. Tokens are read from the environment only (IC-6), never from "
        "project.yaml and never from the adapter dump. Export the variable before "
        "running the tracker command."
    )


def build_headers(adapter: AdapterConfig, token: str) -> dict:
    """Render ``auth.header`` with ``{token}`` substituted — nothing else (H-6)."""
    template = str(adapter.auth_header or "")
    if "{token}" not in template:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' auth.header must "
            "contain '{token}' (H-6)."
        )
    name, separator, value = template.partition(":")
    header_name = name.strip()
    if not separator or not header_name:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' auth.header "
            f"{template!r} is not a '<Header-Name>: {_REDACTED}' template (H-6)."
        )
    header_value = value.strip().replace("{token}", str(token))
    if not header_value:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' auth.header "
            f"{template!r} renders an empty value for '{_REDACTED}' (H-6)."
        )
    return {header_name: header_value}


def _expanded_base_url(adapter: AdapterConfig) -> str:
    """The pinned base URL, with ``{GITEA_URL}``-style env placeholders expanded.

    Request-time expansion (H-2): the host comes from the environment, never from
    ``project.yaml``. HTTPS (loopback exception) and the absence of query,
    fragment and userinfo are re-checked here, because a placeholder hides them
    from the load-time check.
    """
    expanded = _expand_env(str(adapter.base_url or "")).strip().rstrip("/")
    if "{" in expanded:
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' base-url "
            f"{adapter.base_url!r} still contains an unresolved environment placeholder. "
            "Set the variable before running — the tracker host is never taken from "
            "project.yaml (H-2)."
        )
    return _check_base_url(adapter.id, expanded)


def _scheme_host(parts) -> str:
    """Normalised ``scheme://host:port`` key for the host pin (H-2)."""
    scheme = (parts.scheme or "").lower()
    host = (parts.hostname or "").lower()
    try:
        port = parts.port
    except ValueError:
        port = None
    if port is None:
        port = 443 if scheme == "https" else 80
    return f"{scheme}://{host}:{port}"


def check_request_url(adapter: AdapterConfig, url: str) -> str:
    """Host pin (H-2) and no-redirect guarantee (H-5) for one outgoing URL.

    Called before every exchange: the URL must keep the scheme and host of the
    adapter's (env-expanded) ``base-url``. A mismatch aborts before the call, so
    the auth header can never reach a foreign host. The message names both hosts
    and never a token.
    """
    pinned = _scheme_host(urlsplit(_expanded_base_url(adapter)))
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise IssueConfigError(
            "Refusing to send a tracker request for adapter "
            f"'{adapter.id}': {url!r} is not an absolute http(s) URL (H-2)."
        )
    target = _scheme_host(parts)
    if target != pinned:
        raise IssueConfigError(
            f"Refusing to send the credentials of adapter '{adapter.id}' to '{target}' "
            f"(H-2/H-5): scheme and host are pinned to the adapter base-url '{pinned}'. "
            "A project override may change the path only; the request was not sent."
        )
    return url


def _operation(adapter: AdapterConfig, op: str) -> dict:
    """The ``api.<op>`` mapping, or an ``IssueConfigError`` naming the known ops."""
    api = adapter.api or {}
    operation = api.get(op)
    if not isinstance(operation, dict) or not operation.get("path"):
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' declares no "
            f"'api.{op}'. Known operations: {', '.join(sorted(api)) or '<none>'}."
        )
    return operation


def _identity_value(placeholder: str, identity: RepositoryIdentity) -> str:
    """``{owner}``/``{repo}``/``{project_id}`` from the resolved identity."""
    if placeholder == "owner":
        return identity.owner
    if placeholder == "repo":
        return identity.repo
    if placeholder == "project_id":
        # Already URL-encoded by ``RepositoryIdentity`` (T15): inserting it
        # verbatim avoids the ``%252F`` double encoding.
        if identity.project_id:
            return identity.project_id
        return quote(f"{identity.owner}/{identity.repo}", safe="")
    return ""


def _path_value(
    placeholder: str,
    identity: RepositoryIdentity,
    fields: dict,
    id_map: Optional[dict],
) -> str:
    """One path placeholder value; ``{name}``/``{id}`` are per-segment encoded."""
    if placeholder in ("owner", "repo", "project_id"):
        value = _identity_value(placeholder, identity)
        if not value:
            raise IssueConfigError(
                f"The repository identity carries no '{placeholder}'; cannot build a "
                "tracker URL (see resolve_repository)."
            )
        return value
    name = str(fields.get("name") or "")
    if not name:
        raise IssueConfigError(
            f"The path placeholder '{{{placeholder}}}' needs a label name; pass "
            "'name=<label>' to the request."
        )
    if placeholder == "name":
        return name
    if placeholder == "id":
        if id_map is None:
            raise IssueConfigError(
                f"The adapter path addresses labels by '{{id}}', but no name→id map was "
                f"resolved; call resolve_id_map first (adapter declares 'ids')."
            )
        if name not in id_map:
            raise IssueConfigError(
                f"The tracker returned no numeric id for the label {name!r}; the adapter "
                "addresses labels by 'id' (adapter 'ids'), so the request cannot be "
                "built. Re-run 'list' and check that the label exists."
            )
        return str(id_map[name])
    raise IssueConfigError(f"Unsupported path placeholder '{{{placeholder}}}'.")


def build_target_url(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    op: str,
    *,
    fields: Optional[dict] = None,
    id_map: Optional[dict] = None,
) -> str:
    """Absolute request URL for one operation (H-3/H-4).

    Every ``{...}`` placeholder is substituted **per path segment**: labels go
    through ``quote(value, safe="")``, so ``type/bug`` becomes ``type%2Fbug`` and
    never an extra path segment. ``{id}`` comes from ``id_map`` (missing entry ⇒
    ``IssueConfigError``) and is never the encoded label name.
    """
    values = dict(fields or {})
    operation = _operation(adapter, op)
    path = str(operation.get("path") or "")
    for placeholder in sorted(set(_PATH_PLACEHOLDER.findall(path))):
        value = _path_value(placeholder, identity, values, id_map)
        encoded = value if placeholder == "project_id" else quote(value, safe="")
        path = path.replace("{" + placeholder + "}", encoded)
    return _expanded_base_url(adapter) + path


def _body_context(identity: RepositoryIdentity, fields: dict) -> dict:
    """Values a body template may use; never a token."""
    context = {
        "owner": identity.owner,
        "repo": identity.repo,
        "project_id": _identity_value("project_id", identity),
    }
    for key, value in (fields or {}).items():
        if value is None:
            continue
        context[str(key)] = str(value)
    return context


def _render_body(template, context: dict):
    """Substitute body placeholders recursively; bodies are not URL-encoded."""

    def _value(name: str) -> str:
        if name not in BODY_PLACEHOLDERS:
            raise IssueConfigError(
                f"A body template uses the unknown placeholder '{{{name}}}'. Allowed: "
                + ", ".join("{%s}" % p for p in sorted(BODY_PLACEHOLDERS))
                + "."
            )
        value = str(context.get(name) or "")
        if not value:
            raise IssueConfigError(
                f"The body placeholder '{{{name}}}' needs the field '{name}'; pass it "
                "to the request."
            )
        return value

    if isinstance(template, str):
        return _PATH_PLACEHOLDER.sub(lambda match: _value(match.group(1)), template)
    if isinstance(template, dict):
        return {key: _render_body(value, context) for key, value in template.items()}
    if isinstance(template, (list, tuple)):
        return [_render_body(value, context) for value in template]
    return template


def _retry_after(transport) -> Optional[str]:
    """``Retry-After`` of the last exchange, from ``transport.last_headers``."""
    headers = getattr(transport, "last_headers", None) or {}
    for key, value in headers.items():
        if str(key).lower() == "retry-after":
            return str(value)
    return None


def _send_once(transport, method: str, url: str, headers: dict, body) -> tuple:
    """One exchange; a transport failure becomes the ``(0, {...})`` error value."""
    try:
        status, payload = transport.send(method, url, headers, body)
    except TransportError as exc:
        return 0, {"error": str(exc)}
    return int(status), payload


def _execute(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    op: str,
    *,
    transport,
    fields: Optional[dict] = None,
    id_map: Optional[dict] = None,
    query: Optional[dict] = None,
    env: Optional[dict] = None,
    project_root: Optional[Path] = None,
) -> tuple:
    """Build and send one request, including the single ``429`` retry (K-17)."""
    values = dict(fields or {})
    operation = _operation(adapter, op)
    path = str(operation.get("path") or "")
    if "{id}" in path and id_map is None:
        id_map = resolve_id_map(
            adapter, identity, transport, env=env, project_root=project_root
        )
    token = resolve_token(adapter, env=env, project_root=project_root)
    headers = build_headers(adapter, token)
    url = build_target_url(adapter, identity, op, fields=values, id_map=id_map)
    if query:
        url = f"{url}?{urlencode(query)}"
    check_request_url(adapter, url)
    body = None
    template = operation.get("body")
    if template is not None:
        body = json.dumps(
            _render_body(template, _body_context(identity, values)), sort_keys=True
        ).encode("utf-8")
        headers = dict(headers)
        headers.setdefault("Content-Type", "application/json")
    method = str(operation.get("method") or "GET").upper()
    sleep = getattr(transport, "sleep", time.sleep)
    status, payload = _send_once(transport, method, url, headers, body)
    if status == RETRY_STATUS:
        sleep(retry_delay(_retry_after(transport)))
        status, payload = _send_once(transport, method, url, headers, body)
    return status, payload


def request(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    op: str,
    *,
    transport: Optional[HttpTransport] = None,
    id_map: Optional[dict] = None,
    env: Optional[dict] = None,
    project_root: Optional[Path] = None,
    **fields,
) -> tuple:
    """Issue one tracker request and return ``(status, payload)``.

    ``payload`` is the decoded JSON body. A transport-level failure (timeout,
    DNS, TLS) is returned as ``(0, {"error": ...})``: it is an error value, not
    an exception, and is never retried (K-17). ``401``/``403`` are plain status
    values — the abort semantics live in the apply engine (T18).

    ``fields`` are the label fields (``name``, ``color``, ``description``); they
    fill both the path and the body template.
    """
    effective = transport if transport is not None else UrllibTransport()
    return _execute(
        adapter,
        identity,
        op,
        transport=effective,
        fields=fields,
        id_map=id_map,
        env=env,
        project_root=project_root,
    )


def iter_pages(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    transport: HttpTransport,
    *,
    env: Optional[dict] = None,
    project_root: Optional[Path] = None,
) -> list:
    """Read every page of the ``list`` operation (IC-3 rule 7).

    Pagination is adapter data: ``{param, size-param, size}``. A full page
    triggers the next one, a short page ends the run; without a ``pagination``
    block exactly one page is read. A non-2xx status raises
    ``TrackerRequestError`` — a half-read list must never masquerade as the
    tracker's state.
    """
    entries = []
    pagination = dict(adapter.pagination or {})
    page_param = str(pagination.get("param") or "page")
    size_param = str(pagination.get("size-param") or "")
    try:
        size = int(pagination.get("size") or 100)
    except (TypeError, ValueError):
        size = 100
    if size <= 0:
        size = 100
    declared = bool(pagination)
    page = 1
    status, payload = 0, None
    while page <= MAX_PAGES:
        query = {page_param: str(page)}
        if size_param:
            query[size_param] = str(size)
        status, payload = _execute(
            adapter,
            identity,
            "list",
            transport=transport,
            fields={},
            query=query,
            env=env,
            project_root=project_root,
        )
        if not 200 <= status <= 299:
            raise TrackerRequestError(
                status,
                f"adapter '{adapter.id}' list request failed with HTTP status {status}; "
                "the label set is incomplete.",
                payload,
            )
        if not isinstance(payload, list):
            raise TrackerRequestError(
                status,
                f"adapter '{adapter.id}' list request returned no JSON array; the label "
                "set is incomplete.",
                payload,
            )
        entries.extend(payload)
        if not declared or len(payload) < size:
            break
        page += 1
    else:
        # Still a full page at the cap: the tracker holds more labels than we
        # read. Never return the subset as if it were the complete set.
        raise TrackerRequestError(
            status,
            f"adapter '{adapter.id}' list request hit the pagination cap "
            f"(MAX_PAGES={MAX_PAGES}) with a full page; the label set is incomplete.",
            payload,
        )
    return entries


def _id_map_cache(transport) -> Optional[dict]:
    """Per-transport cache slot; None when the transport is not weak-referenceable."""
    try:
        return _ID_MAP_CACHE.setdefault(transport, {})
    except TypeError:
        return None


def _id_map_key(adapter: AdapterConfig, identity: RepositoryIdentity) -> tuple:
    return (
        adapter.id,
        adapter.base_url,
        identity.owner,
        identity.repo,
        identity.project_id,
    )


def resolve_id_map(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    transport: HttpTransport,
    *,
    env: Optional[dict] = None,
    project_root: Optional[Path] = None,
) -> dict:
    """Name→id map for adapters that address labels numerically (``ids``).

    One ``list`` call per run: the result is cached on the transport, so a
    hundred labels still cost one list request (RVW-1188-01). Adapters without
    ``ids`` get an empty map and no request at all.
    """
    if not adapter.ids:
        return {}
    key = _id_map_key(adapter, identity)
    cache = _id_map_cache(transport)
    if cache is not None and key in cache:
        return dict(cache[key])
    op = str(adapter.ids.get("op") or "list")
    id_field = str(adapter.ids.get("key") or "id")
    if op != "list":
        raise IssueConfigError(
            f"{ISSUE_ADAPTERS_CONFIG_YAML}: adapter '{adapter.id}' ids.op "
            f"{op!r} is not supported; the name→id map is built from 'list'."
        )
    mapping = {}
    for entry in iter_pages(
        adapter, identity, transport, env=env, project_root=project_root
    ):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "")
        if not name or id_field not in entry:
            continue
        mapping[name] = str(entry[id_field])
    if cache is not None:
        cache[key] = dict(mapping)
    return mapping


# ---------------------------------------------------------------------------
# Diff engine, prune manifest, persisted state (T17, AC-10 / IC-5 / IC-8)
# ---------------------------------------------------------------------------

#: The only local memory of the feature (IC-8): one file per project, the repo
#: key is the second level.
STATE_REL_PATH = Path(".meta-config") / "issue-labels-state.json"

#: Format version of ``issue-labels-state.json`` (IC-8 rule 2).
STATE_VERSION = 1

#: Prefix of a label digest — ``sha256:<hex>`` (IC-8 rule 3).
DIGEST_PREFIX = "sha256:"

#: Operations a diff entry may carry (IC-5). ``rename`` stays reserved and is
#: never emitted in v1 (K-13/D10) — it is deliberately absent from this set.
DIFF_OPS = frozenset({"create", "update", "no-op", "delete"})

#: Info messages a diff entry may carry instead of an action.
INFO_PRUNE_NEEDS_MANIFEST = "prune-needs-manifest"


@dataclass(frozen=True)
class DesiredLabel:
    """One projected label of the desired set.

    ``color`` is the raw, prefix-free hex value in lowercase (``d73a4a``, see
    :func:`normalize_color`) — never the ``format_color`` output — because the
    adapter's body template adds the prefix itself (``"{color}"`` vs
    ``"#{color}"``) and the diff compares colours prefix-insensitively
    (:func:`normalize_color`). ``name`` is UNENCODED (K-7:
    URL encoding happens in the transport only) and ``digest`` is
    ``sha256:<hex>`` over ``name|color|description`` as written to the manifest
    (IC-8 rule 3).
    """

    name: str
    color: str
    description: str
    axis: str
    value: str
    digest: str


@dataclass(frozen=True)
class DiffEntry:
    """One row of a diff.

    ``op`` is one of :data:`DIFF_OPS`. An entry that carries ``info`` instead of
    an action uses ``op="no-op"``: the message never authorises a write, so
    ``--check`` can print it and the apply engine (T18) skips it. Rename
    suspicion is reported this way and never as an operation (K-13/D10).
    """

    op: str
    name: str
    desired: Optional[DesiredLabel] = None
    actual: Optional[dict] = None
    info: tuple = ()

    def __post_init__(self):
        if self.op not in DIFF_OPS:
            raise ValueError(
                f"DiffEntry op {self.op!r} is not one of "
                + ", ".join(sorted(DIFF_OPS))
            )


def normalize_color(value) -> str:
    """Comparison form of a colour: case-insensitive, leading ``#`` dropped.

    Data normalisation only — no adapter is special-cased (T20). The tracker
    returns ``d73a4a`` or ``#d73a4a`` interchangeably for the same colour.
    """
    text = str(value or "").strip().lower()
    return text.lstrip("#")


def label_digest(name: str, color: str, description: str) -> str:
    """``sha256:<hex>`` over ``name|color|description`` (IC-8 rule 3)."""
    payload = f"{name}|{color}|{description}".encode("utf-8")
    return DIGEST_PREFIX + hashlib.sha256(payload).hexdigest()


def build_desired_labels(resolved) -> dict:
    """The desired label set of the enabled axes (AC-11 axis gate).

    Keys are the projected, unencoded label names in stable (sorted) order, so a
    caller can iterate the diff deterministically. A disabled axis contributes
    nothing at all — no label, no colour, no delete candidate (IC-5).

    ``color`` is the RAW hex value (``axis.color or value.color``), normalised
    once by :func:`normalize_color` (leading ``#`` stripped, lowercased,
    trimmed): a preset that writes ``color: "#D73A4A"`` must not reach the
    adapter body template as ``"#D73A4A"`` — the template owns the prefix
    (``color-format``: ``"{color}"`` for github, ``"#{color}"`` for
    gitlab/gitea), so a pre-prefixed value would emit ``##d73a4a`` and cause a
    permanent ``update`` loop. Normalising here also makes the manifest
    ``digest`` canonical. The diff compares colours prefix-insensitively on top
    of that (:func:`normalize_color` in :func:`_matches`).
    """
    projection = resolved.projection
    labels = {}
    for axis in resolved.active_axes():
        for value_name, value in sorted(axis.values.items()):
            name = project_label(axis, value, projection)
            color = normalize_color(axis.color or value.color or "")
            description = str(value.description or f"{axis.name}: {value_name}")
            labels[name] = DesiredLabel(
                name=name,
                color=color,
                description=description,
                axis=axis.name,
                value=value_name,
                digest=label_digest(name, color, description),
            )
    return {name: labels[name] for name in sorted(labels)}


def _label_case(text: str, axis, projection) -> str:
    """Label-case normalisation shared with ``project_label`` (T7)."""
    case = str(axis.label_case or projection.label_case.value or "lower")
    if case == "lower":
        return text.lower()
    if case == "upper":
        return text.upper()
    return text


def axis_prefix(axis, projection) -> str:
    """``<axis><separator>`` in the projection's case (IC-5 inactive subtraction).

    The prefix needs no ``values`` resolution: a disabled axis carries no values
    but still owns its namespace prefix.
    """
    separator = (
        projection.separator_single.value
        if axis.cardinality == "single"
        else projection.separator_multi.value
    )
    return _label_case(f"{axis.name}{separator}", axis, projection)


def owned_prefixes(projection) -> tuple:
    """Namespace markers of the projection — **classification only**.

    Never a delete reason (RVW-1188-04): a label that carries one of our
    separators is merely eligible for the ``prune-candidate-unowned`` info, so a
    human label such as ``type/needs-design`` is visible but untouchable.
    """
    markers = {
        str(projection.separator_single.value or ""),
        str(projection.separator_multi.value or ""),
    }
    return tuple(sorted(marker for marker in markers if marker))


def active_prefixes(resolved) -> tuple:
    """Projected prefixes of the ENABLED axes (rename classification, K-13)."""
    projection = resolved.projection
    return tuple(axis_prefix(axis, projection) for axis in resolved.active_axes())


def inactive_prefixes(resolved) -> tuple:
    """Projected prefixes of the DISABLED axes (IC-5 subtraction, RVW2-1188-01).

    Used exclusively as an exception — a manifest entry below such a prefix is
    never a delete candidate, even when an earlier run recorded it.
    """
    projection = resolved.projection
    return tuple(
        axis_prefix(resolved.axes[name], projection)
        for name in sorted(resolved.axes)
        if not resolved.axes[name].enabled
    )


def _actual_by_name(actual) -> dict:
    """Index the paginated ``list`` result by label name (first entry wins)."""
    indexed = {}
    for entry in actual or ():
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "")
        if name and name not in indexed:
            indexed[name] = entry
    return indexed


def _names(value) -> list:
    """Normalise a manifest/allowlist argument to a de-duplicated name list."""
    if not value:
        return []
    if isinstance(value, dict):
        items = value.keys()
    elif isinstance(value, str):
        items = [value]
    else:
        items = value
    names = []
    for item in items:
        name = str(item or "")
        if name and name not in names:
            names.append(name)
    return names


def _has_prefix(name: str, prefixes) -> bool:
    return any(prefix and name.startswith(prefix) for prefix in prefixes or ())


def _matches(desired: DesiredLabel, actual: dict) -> bool:
    """Comparison rule (IC-5/T17): colour normalised, description exact."""
    return (
        normalize_color(actual.get("color")) == normalize_color(desired.color)
        and str(actual.get("description") or "") == desired.description
    )


def prune_candidates(
    actual,
    desired,
    manifest,
    prune_allow,
    *,
    inactive_prefixes=(),
    active_prefixes=(),
) -> tuple:
    """Delete candidates and info entries for ``prune`` (IC-5, K-9).

    Returns ``(deletes, infos)``, both lists of :class:`DiffEntry`. A tracker
    label is a delete candidate only when it is present, not desired, and either
    recorded in the manifest of an earlier run or listed in ``prune_allow``. The
    candidate set is ``(manifest ∖ desired) ∖ labels(inactive axes)``: a disabled
    axis never deletes (IC-5). ``prune_allow`` works without a manifest; without
    both there is nothing to delete and one ``prune-needs-manifest`` info is
    returned (safe default, RVW2-1188-01).

    ``inactive_prefixes``/``active_prefixes`` extend the plan signature
    additively: the plan carries no axis information, IC-5 needs it. A manifest
    entry below an ACTIVE axis prefix that left the desired set is a rename
    candidate (K-13/D10) and therefore not a delete — unless it is named
    explicitly in ``prune_allow``, where the human opt-in wins.

    ``sync.prune`` is NOT read here: the function computes *would-be* candidates
    and :func:`label_diff` gates the call on ``prune``.
    """
    actual_by_name = _actual_by_name(actual)
    desired_names = set(_names(desired))
    manifest_names = _names(manifest)
    allow_names = _names(prune_allow)
    allow_set = set(allow_names)
    inactive = tuple(inactive_prefixes or ())
    active = tuple(active_prefixes or ())

    deletes = []
    infos = []
    if not manifest_names and not allow_names:
        infos.append(
            DiffEntry(
                "no-op",
                "",
                info=(INFO_PRUNE_NEEDS_MANIFEST,),
            )
        )
        return deletes, infos

    candidates = set()
    for name in manifest_names:
        if name in desired_names or name not in actual_by_name:
            continue
        if _has_prefix(name, inactive):
            continue
        if _has_prefix(name, active) and name not in allow_set:
            # K-13/D10: the old value stays in the tracker, no rename in v1.
            continue
        candidates.add(name)
    for name in allow_names:
        if name in desired_names or name not in actual_by_name:
            continue
        if _has_prefix(name, inactive):
            continue
        candidates.add(name)

    for name in sorted(candidates):
        deletes.append(DiffEntry("delete", name, actual=actual_by_name[name]))

    if active or inactive:
        for name in sorted(actual_by_name):
            if name in desired_names or name in manifest_names or name in allow_set:
                continue
            if not (_has_prefix(name, active) or _has_prefix(name, inactive)):
                continue
            infos.append(
                DiffEntry(
                    "no-op",
                    name,
                    actual=actual_by_name[name],
                    info=(f"prune-candidate-unowned {name}",),
                )
            )
    return deletes, infos


def _prefixes_from_desired(desired: dict) -> tuple:
    """Active axis prefixes derived from the desired set (``<name>`` minus value)."""
    prefixes = set()
    for name, want in desired.items():
        value = str(want.value or "")
        if value and len(name) > len(value) and name.lower().endswith(value.lower()):
            prefixes.add(name[: len(name) - len(value)])
    return tuple(sorted(prefixes))


def rename_candidates(desired, manifest, *, prune_allow=(), inactive_prefixes=(),
                      active_prefixes=()) -> list:
    """Manifest entries that left the desired set on an ACTIVE axis (K-13/D10).

    Reported as ``info: rename-candidate <alt>`` — never as ``update.new_name``,
    never as ``rename``, never as ``delete`` (IC-5: no rename in v1).
    """
    desired_names = set(_names(desired))
    allow_set = set(_names(prune_allow))
    prefixes = tuple(active_prefixes or ())
    entries = []
    for name in _names(manifest):
        if name in desired_names or name in allow_set:
            continue
        if _has_prefix(name, inactive_prefixes):
            continue
        if not _has_prefix(name, prefixes):
            continue
        entries.append(
            DiffEntry("no-op", name, info=(f"rename-candidate {name}",))
        )
    return entries


def label_diff(
    desired,
    actual,
    projection,
    *,
    prune=False,
    manifest=None,
    prune_allow=None,
    inactive_prefixes=(),
    active_prefixes=(),
) -> list:
    """Compare the desired set against the tracker's ``list`` result.

    ``desired`` is :func:`build_desired_labels` output, ``actual`` the paginated
    ``list`` payload (dicts with ``name``/``color``/``description``). Rows are
    ordered: desired labels by name (``create``/``update``/``no-op``), then
    rename infos, then prune rows. ``delete`` is emitted **only** when the caller
    passes ``prune=True`` — ``--check`` (prune=False) is read-only by construction
    and never sees a ``delete`` for a name that is still desired (rule 8).

    ``prune``/``manifest``/``prune_allow`` are the IC-1 ``sync.*`` values; the
    axis prefix tuples extend the plan signature additively (see
    :func:`prune_candidates`). When ``active_prefixes`` is omitted it is derived
    from the desired set, so a caller needs no extra taxonomy access.
    """
    desired_labels = dict(desired or {})
    actual_by_name = _actual_by_name(actual)
    active = tuple(active_prefixes or ()) or _prefixes_from_desired(desired_labels)

    entries = []
    for name in sorted(desired_labels):
        want = desired_labels[name]
        have = actual_by_name.get(name)
        if have is None:
            entries.append(DiffEntry("create", name, desired=want))
        elif _matches(want, have):
            entries.append(DiffEntry("no-op", name, desired=want, actual=have))
        else:
            entries.append(DiffEntry("update", name, desired=want, actual=have))

    if manifest:
        entries.extend(
            rename_candidates(
                desired_labels,
                manifest,
                prune_allow=prune_allow,
                inactive_prefixes=inactive_prefixes,
                active_prefixes=active,
            )
        )

    if prune:
        deletes, infos = prune_candidates(
            actual,
            desired_labels,
            manifest,
            prune_allow,
            inactive_prefixes=inactive_prefixes,
            active_prefixes=active,
        )
        entries.extend(deletes)
        entries.extend(infos)
    return entries


@dataclass(frozen=True)
class State:
    """``.meta-config/issue-labels-state.json`` as an immutable value (IC-8).

    ``adapters`` is ``{adapter_id: {repo_key: {"labels": {name: digest}}}}``.
    Reading is schema-free (IC-8 rule 4); a missing file is an empty state.
    """

    version: int = STATE_VERSION
    adapters: dict = field(default_factory=dict)

    def labels_for(self, adapter_id, repo_key) -> dict:
        """Recorded labels of one adapter/repository (empty when unknown)."""
        repo = (self.adapters.get(str(adapter_id)) or {}).get(str(repo_key)) or {}
        labels = repo.get("labels") or {}
        return {str(name): str(digest) for name, digest in labels.items()}

    def with_labels(self, adapter_id, repo_key, labels) -> "State":
        """Immutable update: merge ``{name: digest}`` into the record."""
        adapters = copy.deepcopy(self.adapters)
        repo = adapters.setdefault(str(adapter_id), {}).setdefault(str(repo_key), {})
        merged = {str(name): str(digest) for name, digest in
                  (repo.get("labels") or {}).items()}
        merged.update({str(name): str(digest) for name, digest in (labels or {}).items()})
        repo["labels"] = {name: merged[name] for name in sorted(merged)}
        return State(version=self.version, adapters=adapters)

    def to_dict(self) -> dict:
        return {"version": int(self.version), "adapters": copy.deepcopy(self.adapters)}


def _state_path(project_root) -> Path:
    return Path(project_root) / STATE_REL_PATH


def _normalized_adapters(raw) -> dict:
    """Keep only ``{adapter: {repo: {"labels": {name: str}}}}`` — additive read."""
    adapters = {}
    if not isinstance(raw, dict):
        return adapters
    for adapter_id, repos in raw.items():
        if not isinstance(repos, dict):
            continue
        for repo_key, record in repos.items():
            labels = (record or {}).get("labels") if isinstance(record, dict) else None
            if not isinstance(labels, dict):
                continue
            kept = {
                str(name): str(digest)
                for name, digest in labels.items()
                if isinstance(digest, str)
            }
            adapters.setdefault(str(adapter_id), {})[str(repo_key)] = {
                "labels": {name: kept[name] for name in sorted(kept)}
            }
    return adapters


def load_state(project_root) -> State:
    """Read the state manifest; a missing file is an empty state (IC-8 rule 4)."""
    path = _state_path(project_root)
    if not path.exists():
        return State()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IssueConfigError(
            f"{STATE_REL_PATH.as_posix()}: unreadable label state manifest ({exc})."
        )
    if not isinstance(data, dict):
        raise IssueConfigError(
            f"{STATE_REL_PATH.as_posix()}: expected a JSON object with 'version' and "
            "'adapters'."
        )
    try:
        version = int(data.get("version") or STATE_VERSION)
    except (TypeError, ValueError):
        version = STATE_VERSION
    return State(version=version, adapters=_normalized_adapters(data.get("adapters")))


def _applied_labels(applied_names, state: State, adapter_id, repo_key) -> dict:
    """Normalise ``applied_names`` to ``{name: digest}``.

    Accepted: a mapping ``name -> digest``, an iterable of
    :class:`DesiredLabel` or ``(name, digest)`` pairs, or plain names whose
    digest is already recorded in ``state``.
    """
    if isinstance(applied_names, dict):
        return {str(name): str(digest) for name, digest in applied_names.items()}
    known = state.labels_for(adapter_id, repo_key)
    applied = {}
    for item in applied_names or ():
        if isinstance(item, DesiredLabel):
            applied[item.name] = item.digest
            continue
        if isinstance(item, str):
            if item not in known:
                raise IssueConfigError(
                    f"label state: no digest recorded for {item!r}; pass the "
                    "DesiredLabel (or 'name, digest') of the applied label."
                )
            applied[item] = known[item]
            continue
        try:
            name, digest = item
        except (TypeError, ValueError):
            raise IssueConfigError(
                "label state: applied_names entries must be DesiredLabel, a "
                "(name, digest) pair or a name already recorded in the manifest."
            )
        applied[str(name)] = str(digest)
    return applied


def save_state(project_root, state, *, applied_names, adapter_id, repo_key) -> Path:
    """Persist the manifest atomically; only successful labels are recorded.

    IC-8 rule 1: content is the labels whose ``create``/``update`` succeeded in
    this run — a failed label stays out. Entries of earlier runs are merged, so a
    no-op label does not vanish from the manifest. Written as ``.tmp`` sibling
    plus ``os.replace`` (``write_atomic``), sorted keys, one label per line for
    merge-friendly diffs (IC-8 rule 2). No token, ever (IC-8 rule 3).

    The returned path is what the CLI prints in its result table (K-16/D13);
    nothing here commits or touches ``git``.
    """
    applied = _applied_labels(applied_names, state, adapter_id, repo_key)
    target = state.with_labels(adapter_id, repo_key, applied)
    path = _state_path(project_root)
    content = json.dumps(target.to_dict(), indent=2, sort_keys=True) + "\n"
    write_atomic(path, content)
    return path


# ---------------------------------------------------------------------------
# Apply engine (T18, AC-7 / AC-18 / AC-19, K-17)
# ---------------------------------------------------------------------------

#: Result statuses of one applied diff row. ``no-op`` is an unchanged label that
#: was never sent to the tracker; ``skipped`` stays reserved for a row that could
#: not be acted on. The status mirrors ``DiffEntry.op`` for ``no-op`` rows, so the
#: table reads ``no-op type/bug`` and never ``skipped type/bug: no change``.
APPLY_STATUSES = frozenset(
    {"created", "updated", "deleted", "failed", "no-op", "skipped"}
)

#: ``DiffEntry.op`` -> (tracker ``api`` op, success status). Only these three ops
#: ever reach the network; ``no-op`` is not in the mapping by construction.
APPLY_OPERATIONS = {
    "create": ("create", "created"),
    "update": ("update", "updated"),
    "delete": ("delete", "deleted"),
}

#: Statuses that stop the run immediately (AC-19): no further request is issued,
#: the rows collected so far stay in the result.
ABORT_STATUSES = frozenset({401, 403})

#: Modes of ``issue-conventions.enforcement.single-axis-per-issue`` (AC-7).
SINGLE_AXIS_MODES = frozenset({"error", "warn", "off"})

SINGLE_AXIS_ALLOW = "allow"
SINGLE_AXIS_REPLACE = "replace"
SINGLE_AXIS_REFUSE = "refuse"

SINGLE_AXIS_DECISIONS = frozenset(
    {SINGLE_AXIS_ALLOW, SINGLE_AXIS_REPLACE, SINGLE_AXIS_REFUSE}
)

REASON_NO_CONFLICT = "no-conflict"
REASON_SCOPED_LABELS = "scoped-labels"
REASON_SINGLE_AXIS_CONFLICT = "single-axis-conflict"


@dataclass(frozen=True)
class ApplyEntry:
    """One row of an apply run.

    ``status`` is one of :data:`APPLY_STATUSES`; ``message`` carries the reason of
    a ``failed`` row (``HTTP 500``, the transport error text) and the info text of
    a ``no-op`` row (``rename-candidate <name>``); it is empty for a plain
    success. ``op`` is the originating :class:`DiffEntry` op.
    """

    op: str
    name: str
    status: str
    message: str = ""

    def __post_init__(self):
        if self.status not in APPLY_STATUSES:
            raise ValueError(
                f"ApplyEntry status {self.status!r} is not one of "
                + ", ".join(sorted(APPLY_STATUSES))
            )


@dataclass(frozen=True)
class ApplyResult:
    """Outcome of :func:`apply_labels`.

    ``failed`` counts the failed rows, ``aborted`` records an auth abort
    (``401``/``403``) and ``exit_code`` is ``1`` when either applies, else ``0``.
    Nothing was rolled back; every row of ``entries`` documents one label.
    ``notes`` carries global info messages of the diff that belong to no single
    label (``prune-needs-manifest``): they are rendered as one ``info:`` line
    instead of an empty-name row.
    """

    entries: tuple[ApplyEntry, ...] = ()
    failed: int = 0
    aborted: bool = False
    exit_code: int = 0
    notes: tuple[str, ...] = ()


def apply_labels(
    adapter: AdapterConfig,
    identity: RepositoryIdentity,
    diff: list[DiffEntry] | None,
    *,
    transport,
    log=None,
    id_map: Optional[dict] = None,
) -> ApplyResult:
    """Apply a diff sequentially, collecting failures (AC-18 / AC-19, K-17).

    One :func:`request` per actionable entry: ``create``/``update`` send the
    desired name, colour and description, ``delete`` addresses the label name
    only (T17 emits ``delete`` exclusively under ``prune``). ``no-op`` entries are
    never sent; a named one becomes a ``no-op`` row, a global info entry without
    a name becomes one ``info:`` note.

    Errors are collected, never rolled back: a ``5xx`` or a transport failure
    becomes a ``failed`` row and the run continues. ``401``/``403`` set
    ``aborted`` and stop immediately — no further call is issued and the rows
    collected so far are kept.

    This function repeats nothing itself: the single ``429`` retry lives in
    :func:`request` / the transport (D14/K-17), so one ``failed`` row means "still
    failing after the transport's one retry".
    """
    entries = []
    notes = []
    failed = 0
    aborted = False
    for entry in diff or ():
        if aborted:
            break
        if entry.op == "no-op":
            # Unchanged label: keep the diff op as the status (never "skipped").
            # A global info entry carries no name and becomes one ``info:`` note.
            message = "; ".join(str(info) for info in entry.info or ())
            if entry.name:
                entries.append(ApplyEntry(entry.op, entry.name, entry.op, message))
            elif message:
                notes.append(message)
            continue
        action = APPLY_OPERATIONS.get(entry.op)
        if action is None:
            message = "; ".join(str(info) for info in entry.info) or "no change"
            entries.append(ApplyEntry(entry.op, entry.name, "skipped", message))
            continue
        if entry.op in ("create", "update") and entry.desired is None:
            entries.append(
                ApplyEntry(entry.op, entry.name, "failed", "missing desired label")
            )
            failed += 1
            continue
        api_op, success_status = action
        status, payload = request(
            adapter,
            identity,
            api_op,
            transport=transport,
            id_map=id_map,
            **_apply_fields(entry),
        )
        if status == 0:
            entries.append(
                ApplyEntry(entry.op, entry.name, "failed", _transport_error_text(payload))
            )
            failed += 1
            continue
        if status in ABORT_STATUSES:
            entries.append(
                ApplyEntry(entry.op, entry.name, "failed", f"HTTP {status}")
            )
            failed += 1
            aborted = True
            continue
        if 200 <= status <= 299:
            entries.append(ApplyEntry(entry.op, entry.name, success_status))
            continue
        entries.append(ApplyEntry(entry.op, entry.name, "failed", f"HTTP {status}"))
        failed += 1

    result = ApplyResult(
        entries=tuple(entries),
        failed=failed,
        aborted=aborted,
        exit_code=1 if (failed or aborted) else 0,
        notes=tuple(notes),
    )
    if log is not None:
        for row in render_apply_table(result):
            log(row)
    return result


def _apply_fields(entry: DiffEntry) -> dict:
    """Request fields of one diff row.

    ``delete`` addresses the label by name only; a delete never carries a colour
    or a description (nothing to write). ``create``/``update`` always carry the
    desired triple, so the body template renders without a placeholder gap.
    """
    fields = {"name": entry.name}
    desired = entry.desired
    if entry.op != "delete" and desired is not None:
        fields["color"] = desired.color
        fields["description"] = desired.description
    return fields


def _transport_error_text(payload) -> str:
    """The ``(0, {...})`` error value as one deterministic line."""
    if isinstance(payload, dict):
        return str(payload.get("error") or "transport error")
    return "transport error"


def render_apply_table(result: ApplyResult) -> list[str]:
    """Stable result rows, one per entry plus one per global note (T21).

    Pure and deterministic: ``created type/bug`` for a success, ``failed
    area/core: HTTP 500`` for a failure, ``no-op type/bug`` for an unchanged
    label. A note that belongs to no single label (``prune-needs-manifest``) is
    rendered as ``info: prune-needs-manifest`` — never as a row with an empty
    name.
    """
    rows = []
    for entry in result.entries:
        if not entry.name:
            rows.append(f"info: {entry.message or entry.op}")
        elif entry.message:
            rows.append(f"{entry.status} {entry.name}: {entry.message}")
        else:
            rows.append(f"{entry.status} {entry.name}")
    for note in result.notes or ():
        rows.append(f"info: {note}")
    return rows


@dataclass(frozen=True)
class SingleAxisOutcome:
    """Decision of the single-axis rule (AC-7).

    ``decision`` is ``allow``/``replace``/``refuse``. With a ``replace`` the
    ``labels`` are already the reduced set (exactly one value per scope) and
    ``message`` names the replaced values; a ``refuse`` keeps the input set so a
    caller can render the conflict, and the call is never applied.
    """

    decision: str
    labels: tuple = ()
    message: str = ""
    reason: str = ""

    def __post_init__(self):
        if self.decision not in SINGLE_AXIS_DECISIONS:
            raise ValueError(
                f"SingleAxisOutcome decision {self.decision!r} is not one of "
                + ", ".join(sorted(SINGLE_AXIS_DECISIONS))
            )


def scoped_separator(labels) -> str:
    """The separator of the label set: ``::`` when present, else ``/``.

    Scoped trackers mark the axis as the prefix before ``::``; the
    slash-separated projection used by unscoped trackers groups by the segment
    before ``/``. Pure data inference — no adapter name is involved.
    """
    names = [str(name) for name in (labels or ())]
    for name in names:
        if "::" in name:
            return "::"
    for name in names:
        if "/" in name:
            return "/"
    return "::"


def _label_scope(name) -> tuple:
    """``(scope, separator)`` of one label; ``::`` wins over ``/`` within a name.

    Mixed label sets (some ``type::bug``, some ``area/core``) are the reason
    this is per label: one global separator silently hides the labels that use
    the other form from the single-axis rule.
    """
    text = str(name)
    for separator in ("::", "/"):
        scope, found, _value = text.partition(separator)
        if found:
            return scope, separator
    return "", ""


def _axis_scopes(labels) -> dict:
    """``{scope: sorted(names)}`` for the labels that carry a scope prefix."""
    scopes = {}
    for name in labels:
        scope, _separator = _label_scope(name)
        if not scope:
            continue
        scopes.setdefault(scope, []).append(str(name))
    return {scope: sorted(names) for scope, names in scopes.items()}


def enforce_single_axis(adapter: AdapterConfig, labels, *, mode: str = "error"):
    """Enforce at most one value per axis on the desired set (AC-7).

    The decision depends **only** on ``"scoped-labels" in adapter.capabilities``:

    * with the capability a conflict is resolved by keeping the first name in
      sorted order of every scope (``replace``) and reporting the dropped ones —
      the choice is deterministic, not first-seen;
    * without the capability the conflict ``refuse``s in ``error`` mode, ``allow``s
      with a warning in ``warn`` mode and ``allow``s silently in ``off`` mode.

    A conflict is a scope that carries more than one value. Cardinality itself is
    caller knowledge: the apply path only feeds the labels of single-cardinality
    axes, so no taxonomy access is needed here.
    """
    if mode not in SINGLE_AXIS_MODES:
        raise IssueConfigError(
            "issue-conventions.enforcement.single-axis-per-issue must be one of "
            + ", ".join(sorted(SINGLE_AXIS_MODES))
            + f", not {mode!r}."
        )
    names = tuple(str(name) for name in (labels or ()))
    scopes = _axis_scopes(names)
    conflicts = {scope: values for scope, values in scopes.items() if len(values) > 1}

    if "scoped-labels" in adapter.capabilities:
        if not conflicts:
            return SingleAxisOutcome(
                SINGLE_AXIS_ALLOW, names, "", REASON_NO_CONFLICT
            )
        winners = {scope: values[0] for scope, values in conflicts.items()}
        kept = []
        dropped = []
        for name in names:
            scope, _separator = _label_scope(name)
            if scope in winners and name != winners[scope]:
                dropped.append(name)
                continue
            kept.append(name)
        return SingleAxisOutcome(
            SINGLE_AXIS_REPLACE,
            tuple(kept),
            "replaced " + ", ".join(sorted(dropped)),
            REASON_SCOPED_LABELS,
        )

    if not conflicts:
        return SingleAxisOutcome(SINGLE_AXIS_ALLOW, names, "", REASON_NO_CONFLICT)

    conflict_text = "; ".join(
        f"{scope}: {', '.join(values)}" for scope, values in sorted(conflicts.items())
    )
    if mode == "off":
        return SingleAxisOutcome(
            SINGLE_AXIS_ALLOW, names, "", REASON_SINGLE_AXIS_CONFLICT
        )
    if mode == "warn":
        return SingleAxisOutcome(
            SINGLE_AXIS_ALLOW,
            names,
            f"warning: more than one value per axis ({conflict_text})",
            REASON_SINGLE_AXIS_CONFLICT,
        )
    return SingleAxisOutcome(
        SINGLE_AXIS_REFUSE,
        names,
        f"more than one value per axis ({conflict_text})",
        REASON_SINGLE_AXIS_CONFLICT,
    )


