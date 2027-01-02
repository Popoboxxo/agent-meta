#!/usr/bin/env python3
"""
agent-meta Admin UI Server
==========================
Zero-dependency HTTP server (Python stdlib + PyYAML) that exposes a visual
configuration surface for agent-meta. Serves a single-page web UI from
``docs/ui/admin-ui.html`` and provides REST + SSE endpoints over the YAML/JSON
configuration files of the framework.

Two modes:
  * ``super_admin`` — running inside the agent-meta framework repository
    itself (``agents/1-generic/`` exists). All super-admin configs become
    editable.
  * ``project_admin`` — running inside a target repository that has agent-meta
    integrated as a submodule. Only ``.meta-config/project.yaml`` is exposed.

Start:
  python scripts/admin-server.py               (Admin UI + Viz dashboard + MCP server, foreground)
  python scripts/admin-server.py --no-viz      (Admin UI only, lightweight mode)
  python scripts/admin-server.py --port 7420 --root .
  python scripts/sync.py --admin               (after a normal sync)
  python scripts/sync.py --admin-only          (skip sync)

Detached background mode (for scripts / slash-commands):
  python scripts/admin-server.py start          (launch detached, returns immediately)
  python scripts/admin-server.py stop           (stop Admin UI + Viz + MCP)
  python scripts/admin-server.py status         (show running state)
  python scripts/admin-server.py restart

Unified entry-point:
  In super_admin mode the server also starts the Viz dashboard (viz-report.py)
  and the MCP SSE server (viz-logger.py) as supervised subprocesses unless
  ``--no-viz`` is passed.  PID-files and logs are written to ``.meta-viz/``.
  In project_admin (target-repo) mode the same subprocesses are started via
  the submodule path (``.agent-meta/scripts/``).
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import difflib
import errno
import functools
import hashlib
import hmac
import json
import logging
import os
import queue
import re
import secrets
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import parse_qs, urlparse

try:
    import yaml
except ImportError:  # pragma: no cover
    print("  !  PyYAML is required. Install: pip install pyyaml", file=sys.stderr)
    sys.exit(1)

# Central YAML loader (CSafeLoader-backed, shared with sync.py). ``scripts/``
# is on sys.path both when this file runs as a script and under the test
# conftest, so the ``lib`` package is importable at module load.
from lib.discovery import (  # noqa: E402
    DOMAINS_RELPATH,
    DiscoveryError,
    iter_role_templates,
    load_domains,
    role_path,
    validate_role_id,
)
from lib.http_origin import OriginRejected, check_origin_host  # noqa: E402
from lib.io import yaml_safe_load  # noqa: E402
from lib.model_catalog import (  # noqa: E402
    enabled_modelsdev_slugs,
    filter_modelsdev_payload,
    is_deprecated_model,
    load_framework_model_sources,
    model_status,
    resolve_model_catalog_config,
)
from lib.viz import append_event  # noqa: E402

# --------------------------------------------------------------------------- #
# Logging                                                                     #
# --------------------------------------------------------------------------- #

# Full exception details (stack traces, file paths, library internals) are
# logged server-side only — never sent to HTTP clients, see
# ``AdminRequestHandler._handle_error`` (issue #581). No handler is attached
# here on purpose: Python's logging "handler of last resort" already prints
# WARNING+ to stderr, which matches this script's existing stderr-only
# diagnostic convention without adding a second, competing output path.
logger = logging.getLogger("agent_meta.admin_server")


# --------------------------------------------------------------------------- #
# Constants                                                                   #
# --------------------------------------------------------------------------- #

DEFAULT_PORT = 7420
DEFAULT_HOST = "127.0.0.1"
MAX_BACKUPS = 5
SSE_HEARTBEAT_SECONDS = 15
#: Upper bound on ``backups_to_prune`` entries accepted from one
#: ``sync.py --cleanup-preview`` provider block (issue #1593 / S4). The list is
#: already bounded by the retention policy (3/30/30 by default), so this is a
#: runaway guard against a corrupt/hostile payload, not a policy value.
MAX_PREVIEW_BACKUP_ENTRIES = 10_000
#: Per-subscriber SSE queue bound (issue #1593). A slow/stalled client must
#: not grow server memory without bound; on overflow the oldest queued event
#: is dropped so the consumer keeps the freshest state.
SSE_QUEUE_MAXSIZE = 256
# Upper bound on a single PUT/POST request body (issue #585). Every current
# use case — model config edits, pricing overlays, pipeline/reflection-pair
# definitions — is well under 1 MB; 10 MB leaves generous headroom while
# still bounding memory allocation per request (``_read_body`` would
# otherwise call ``self.rfile.read(length)`` with an attacker/client-supplied
# ``Content-Length``, unbounded).
MAX_BODY_SIZE = 10 * 1024 * 1024  # 10 MB

# --- Centralized per-provider model-source preference ---------------------- #
# The preference decides which PATH a provider's suggestions come from: the
# local registry (model-registry.json + pricing overlay) or the live models.dev
# catalog. For ``modelsdev`` the returned set is the CATALOG UNION of
# models.dev, the runtime probe and the configured provider API (issue #1609,
# IC-3) — those are the ids the runtime can actually execute. The preference is
# persisted centrally in ``.meta-config/project.yaml`` under
# ``model-source-preference`` and is the single source of truth for every model
# suggestion endpoint — no client-side state; registry and modelsdev results
# are never mixed in one response.
#
# The framework-wide default (fallback when no per-provider override exists)
# lives in ``config/ai-providers.yaml`` -> ``default-model-source`` (see
# ``AdminRequestHandler._default_model_source``) rather than being hardcoded
# here, so operators can change it without touching Python.
_FALLBACK_MODEL_SOURCE = "registry"
VALID_MODEL_SOURCES: tuple[str, ...] = ("registry", "modelsdev")
# The two mutually exclusive per-provider model blocks in project.yaml.
# A provider may be truthy-set in at most ONE of them. Sync-side enforcement
# lives in lib/config.py::_validate_model_inheritance (hard-fatal, SystemExit);
# the admin-server counterparts below keep UI/section writes from persisting a
# config that would kill every later sync run.
MODEL_EXCLUSIVE_BLOCKS: tuple[str, str] = ("model-override-all", "model-inherit-main-chat")


def _other_model_block(section: str) -> str:
    """Return the opposite block of :data:`MODEL_EXCLUSIVE_BLOCKS`."""
    return MODEL_EXCLUSIVE_BLOCKS[1] if section == MODEL_EXCLUSIVE_BLOCKS[0] else MODEL_EXCLUSIVE_BLOCKS[0]


def find_model_block_conflicts(data: Any, other: Any) -> list[str]:
    """Return providers that would be truthy-set in BOTH exclusive blocks.

    ``data`` is the incoming payload for one block, ``other`` the currently
    persisted opposite block. Only truthy entries on both sides conflict —
    ``false`` counts as unset and different providers never conflict,
    mirroring lib/config.py::_validate_model_inheritance().
    """
    if not isinstance(data, dict) or not isinstance(other, dict):
        return []
    return [provider for provider, value in data.items() if value and other.get(provider)]


def _normalized_model_id(model_id: str) -> str:
    """Normalize a model id for drift-tolerant curation matching.

    Registry id formats changed across discovery generations (bare vs.
    provider-prefixed, dash vs. dot version separators), so curation entries
    written against an older registry would silently stop matching with a
    plain equality check (e.g. ``claude-opus-4-1`` vs. the current
    ``anthropic/claude-opus-4.1``). The comparison key strips any
    ``<provider>/`` namespace (keeping only the last ``/``-segment),
    lowercases and maps dots to dashes, so both spellings above normalize
    to ``claude-opus-4-1``. Used ONLY for the ``curation.disabled`` check —
    surfaced model ids are never rewritten.

    Accepted trade-off: stripping the namespace makes a disabled entry match
    the same tail id under EVERY provider (``openai/gpt-4o`` also disables a
    hypothetical bare ``gpt-4o`` of another provider). Curation intent is
    model-level ("disable this model everywhere"), so this cross-provider
    overreach is deliberate; distinct models keep distinct tails (e.g.
    ``4.1`` vs ``4.1:batch``), which the tail-preserving comparison keeps
    apart.
    """
    tail = str(model_id).strip().lower().rsplit("/", 1)[-1]
    return tail.replace(".", "-")


# Framework provider name -> models.dev catalog slug. Derived from the
# ``modelsdev-slug`` key of every provider in ``config/ai-providers.yaml``
# (issue #1609, IC-1): the registry is the single source of truth, this module
# only exposes it as a compatibility facade for the legacy suggestion paths.
# Providers without the key (Mammouth, Continue, ...) have no models.dev
# catalog entry, so ``modelsdev`` yields no suggestions for them. Opencode maps
# to the "opencode-go" slug: models.dev's catalog exposes it as a distinct
# provider entry (api https://opencode.ai/zen/go/v1) that is the exact same
# endpoint ``fetch_opencode_go_models()`` in
# ``scripts/lib/model_discovery.py`` fetches directly, so the two sources
# describe the same catalog and it's safe to resolve suggestions from
# models.dev for this provider. Catalog code (``ModelsService._catalog_context``)
# reads the live provider document instead of this module-level snapshot.
def _derive_modelsdev_slugs() -> dict[str, str]:
    """Derive the provider -> models.dev slug facade from the registry (#1609).

    The framework ``config/ai-providers.yaml`` next to this script is read at
    import time (both directory layouts resolve to it: ``<root>/config`` and
    ``<root>/.agent-meta/config``). A missing/unreadable registry degrades to
    ``{}`` — models.dev suggestions are simply unavailable — instead of failing
    the server import. No provider name is hardcoded.
    """
    registry_path = Path(__file__).resolve().parent.parent / "config" / "ai-providers.yaml"
    try:
        data = yaml_safe_load(registry_path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    providers = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(providers, dict):
        return {}
    slugs: dict[str, str] = {}
    for name, conf in providers.items():
        slug = conf.get("modelsdev-slug") if isinstance(conf, dict) else None
        if isinstance(slug, str) and slug:
            slugs[str(name)] = slug
    return slugs


# Source-only models.dev slugs (no ai-providers.yaml provider entry, no tiers/roles).
# Data-only mapping; not a provider and no tier/role mapping.
SOURCE_ONLY_MODELSDEV_SLUGS: dict[str, str] = {
    "commandcode": "commandcode",
}
PROVIDER_MODELSDEV_SLUGS: dict[str, str] = {
    **_derive_modelsdev_slugs(),
    **SOURCE_ONLY_MODELSDEV_SLUGS,
}

# Serializes the atomic invalidation of the models.dev caches across the two
# refresh routes (issue #1609, IC-3/RVW-04). The fetch that follows runs
# OUTSIDE this lock: only the cache reset is atomic, never the network call.
_MODELS_DEV_CACHE_LOCK = threading.Lock()

# PID files and logs for supervised sub-servers (relative to project root).
VIZ_PID_FILE   = ".meta-viz/.server-pid"
VIZ_LOG_FILE   = ".meta-viz/server.log"
MCP_PID_FILE   = ".meta-viz/.mcp-server-pid"
MCP_LOG_FILE   = ".meta-viz/mcp-server.log"
ADMIN_PID_FILE = ".meta-viz/.admin-server-pid"
ADMIN_LOG_FILE = ".meta-viz/admin-server.log"

_DEFAULT_VIZ_PORT          = 8765
_DEFAULT_VIZ_TIMEOUT       = 300
_DEFAULT_MCP_PORT          = 9090
_DEFAULT_VIZ_ENABLED       = False
_DEFAULT_VIZ_MODE          = "off"
_DEFAULT_VIZ_EVENT_LOG     = ".meta-viz/events.jsonl"
_DEFAULT_VIZ_RETENTION     = 7
_DEFAULT_VIZ_SESSION_TIMEOUT = 5

# Loopback addresses are the default values the ``--host`` flag accepts.
# Remote binding is now possible when token authentication (``--admin-token``)
# is configured — see ``--help`` for details.  Without token auth, the in-process
# guard still restricts binding to DEFAULT_ALLOWED_HOSTS.
DEFAULT_ALLOWED_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
LOOPBACK_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
# Bind addresses that name no concrete, reachable address (#897).
WILDCARD_HOSTS: tuple[str, ...] = ("0.0.0.0", "::", "")

# Super-admin config files (only available when ``agents/1-generic/`` exists).
SUPER_ADMIN_FILES: dict[str, str] = {
    "role-defaults":     "config/role-defaults.yaml",
    "ai-providers":      "config/ai-providers.yaml",
    "skills-registry":   "config/skills-registry.yaml",
    "dod-presets":       "config/dod-presets.yaml",
    "rules-presets":     "config/rules-presets.yaml",
    "conventions-presets": "config/conventions-presets.yaml",
    "delegation-syntax": "config/delegation-syntax.yaml",
    "export":            "config/export.yaml",
    "plugin-catalog":    "config/plugin-catalog.yaml",
    # Issue #1188 (T27): read-only framework views for the label taxonomy.
    "issue-conventions-presets": "config/issue-conventions-presets.yaml",
    "issue-adapters":            "config/issue-adapters.yaml",
}

# Always-available project configs.
PROJECT_FILES: dict[str, str] = {
    "project": ".meta-config/project.yaml",
    "project-plugin-catalog": ".meta-config/plugin-catalog.yaml",
}


# Top-level sections of ``.meta-config/project.yaml`` writable through the Admin
# API. Every project.yaml write path validates against this single set via
# :meth:`AdminRequestHandler._assert_project_sections_writable` /
# :meth:`AdminRequestHandler._assert_project_update_writable`, so a non-writable
# section yields an explicit HTTP 400 instead of a silent no-op or a partial
# write (issue #730 / WP3).
#
# Keep in sync with ``config/project-config.schema.json``. ``backup`` and
# ``submodule-protection`` are runtime sections that predate/reach beyond the
# schema; both are consumed by sync.py (lib/backup.py, lib/hooks.py).
PROJECT_WRITABLE_SECTIONS: frozenset[str] = frozenset({
    # Issue #1186 (T17): artifact output-location matrix. Hand-maintained here;
    # the schema-derived whitelist is T22 (follow-up, after #1141).
    "agent-prompts", "artifact-locations", "model-overrides", "model-override-all",
    "model-inherit-main-chat", "memory-overrides", "permission-mode-overrides",
    "steps-overrides", "dod", "rules", "roles", "orchestrator", "viz",
    "admin-ui", "provider-tier-overrides", "project", "dod-preset",
    "rules-preset", "speech-mode", "conventions", "conventions-preset",
    "tier-preset", "se-focus", "ai-providers", "platforms", "provider-options",
    "provider-isolation", "environments", "model-source-preference", "model-catalog",
    "knowledge-engine", "gitignore", "external-skills", "skills-registry",
    "context_file", "context-profile", "project-context-injection", "plugins",
    "repo_containment",
    # Roadmap PR 5.4 / P27 (E-27): framework-default routing overrides. Written
    # through the existing PUT /api/config/project/section route and guarded by
    # _guard_routing_overrides_write (resolver + IC-9 collisions, fail-closed).
    "routing-overrides",
    # SPEC-intent-routing-manifest IC-4/IC-11 (stage 3): project routing
    # fragment. Same write path and guard as routing-overrides.
    "routing-extensions",
    # Test environments (issue #1089): validated by
    # _guard_test_environments_write so a bad payload never reaches disk.
    "test-environments",
    # WP3 (#730): newly exposed project.yaml sections.
    "hooks", "debug-mode", "tier-overrides", "mcp-role-overrides", "backup",
    # Feature: subagent permissions + git repo settings + auto-commit (Admin UI).
    # The whitelist is mode-independent -- both super_admin and project_admin
    # may write these sections (they are project-instance settings).
    "subagent_permissions", "git", "auto_commit",
    # Feature: release checklist (Admin UI). Guarded by
    # _guard_release_checklist_write so a bad payload never reaches disk.
    "release-checklist",
    # Commit-trailer contract (E-19): guarded by _guard_commit_write.
    "commit",
    # Issue #1609 (T4): project opt-in for the additive, idempotent hot-write
    # of missing provider catalog models into the project settings file
    # (opencode.json(c)). Default absent = no catalog key is ever written.
    "model-catalog-hotload",
    # Model library source/own entries (SPEC-model-library-update-models).
    "model-library",
    # Written internally by the fixed-section endpoints
    # (_write_submodule_protection).
    "submodule-protection",
    # Issue #1188 (T26): issue-label taxonomy section. The Admin UI edits it
    # through the existing partial-section route; the preview route stays
    # read-only (no sync, no write).
    "issue-conventions",
    # Spec IC-16: project pipelines. Checked by check_pipeline_config() on every
    # write path; deliberately not in the fleet's REMOTE_WRITE_ALLOWLIST.
    "quality-pipelines",
})


# --------------------------------------------------------------------------- #
# Asset resolution                                                            #
# --------------------------------------------------------------------------- #


def resolve_asset(root: Path, *parts: str) -> Path:
    """Resolve a framework asset path, honouring the submodule layout.

    agent-meta can be checked out at the project root (super-admin) or embedded
    as a submodule under ``.agent-meta/`` (project-admin). Every framework asset
    (``config/``, ``docs/``, ``agents/``, ``scripts/``, ``VERSION`` …) therefore
    lives under one of two prefixes. Resolution order:

      1. ``<root>/<*parts>``               -- top-level checkout
      2. ``<root>/.agent-meta/<*parts>``   -- submodule layout

    Returns the primary path even when neither exists, so callers can surface
    the expected top-level location in ``not_found`` errors and route new writes
    there. To pick the correct layout for a file that may not exist yet (e.g. an
    optional overlay), resolve its parent directory instead, then join the file
    name: ``resolve_asset(root, "config") / "pricing-overlay.yaml"``.
    """
    primary = root.joinpath(*parts)
    if primary.exists():
        return primary
    fallback = root.joinpath(".agent-meta", *parts)
    if fallback.exists():
        return fallback
    return primary


# --------------------------------------------------------------------------- #
# Project-config schema validation (issue #1681)                              #
# --------------------------------------------------------------------------- #

# Root types for writable runtime-only sections that predate / reach beyond
# ``config/project-config.schema.json``. Keeps the admin write path fail-closed
# even where the schema has no property entry.
_RUNTIME_SECTION_TYPES: dict[str, tuple[str, ...]] = {
    "agent-prompts": ("object",),
    "backup": ("object",),
    "environments": ("object",),
    "rules-preset": ("string",),
    "skills-registry": ("object",),
    "steps-overrides": ("object",),
    "submodule-protection": ("boolean", "string"),
}

_SCHEMA_TYPE_CHECKS = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "boolean": lambda value: isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "null": lambda value: value is None,
}


def _schema_type_ok(value: Any, expected: Any) -> bool:
    """True when *value* matches a JSON-schema ``type`` (string or list)."""
    names = [expected] if isinstance(expected, str) else list(expected or [])
    return any(_SCHEMA_TYPE_CHECKS.get(name, lambda _v: True)(value) for name in names)


def _resolve_schema_ref(schema: dict, root_schema: dict) -> dict:
    """Follow a local ``#/...`` ``$ref`` (identity for non-refs/unknown refs)."""
    seen: set[str] = set()
    while isinstance(schema, dict):
        ref = schema.get("$ref")
        if not isinstance(ref, str) or not ref.startswith("#/") or ref in seen:
            return schema
        seen.add(ref)
        target: Any = root_schema
        for part in ref[2:].split("/"):
            if isinstance(target, dict) and part in target:
                target = target[part]
            else:
                return schema
        if not isinstance(target, dict):
            return schema
        schema = target
    return schema


_SCHEMA_MAP_KEYS = ("properties", "patternProperties", "$defs", "definitions")
_SCHEMA_LIST_KEYS = ("allOf", "oneOf", "anyOf")
_SCHEMA_NODE_KEYS = (
    "items", "additionalProperties", "not", "if", "then", "else",
    "contains", "propertyNames",
)


def _dereference_schema(schema: Any, root_schema: dict, *, subset: bool = False) -> Any:
    """Return a copy with local ``$ref``s inlined recursively.

    ``validate_schema_subset`` does not follow ``$ref`` and rejects keys matched
    by ``patternProperties`` when ``additionalProperties`` is false. Inlining
    refs (and dropping the false flag on pattern-bearing nodes for the subset
    pass only — :func:`_validate_schema_extra` still enforces it) closes both
    gaps while keeping the shared validator as the type/required/enum layer.
    """
    resolved = (
        _resolve_schema_ref(schema, root_schema)
        if isinstance(schema, dict) else schema
    )
    if isinstance(resolved, dict):
        out: dict = {}
        for key, value in resolved.items():
            if key in _SCHEMA_MAP_KEYS and isinstance(value, dict):
                out[key] = {
                    name: _dereference_schema(sub, root_schema, subset=subset)
                    for name, sub in value.items()
                }
            elif key in _SCHEMA_LIST_KEYS and isinstance(value, list):
                out[key] = [
                    _dereference_schema(sub, root_schema, subset=subset)
                    for sub in value
                ]
            elif key in _SCHEMA_NODE_KEYS and isinstance(value, dict):
                out[key] = _dereference_schema(value, root_schema, subset=subset)
            else:
                out[key] = value
        if (
            subset
            and "patternProperties" in out
            and out.get("additionalProperties") is False
        ):
            out.pop("additionalProperties", None)
        return out
    if isinstance(resolved, list):
        return [
            _dereference_schema(item, root_schema, subset=subset)
            for item in resolved
        ]
    return resolved


def _json_equal(left: Any, right: Any) -> bool:
    """JSON-schema equality (booleans stay distinct from numbers)."""
    if isinstance(left, bool) or isinstance(right, bool):
        return (
            isinstance(left, bool)
            and isinstance(right, bool)
            and left == right
        )
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _json_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _json_equal(a, b) for a, b in zip(left, right)
        )
    return type(left) is type(right) and left == right


def _schema_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _schema_bound(schema: dict, keyword: str, *, integer: bool = False) -> Any:
    """Return a validated numeric keyword bound, or ``None`` when absent."""
    if keyword not in schema:
        return None
    raw = schema[keyword]
    if integer:
        if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
            raise ValueError(
                f"invalid schema: {keyword} must be a non-negative integer"
            )
    elif not _schema_number(raw):
        raise ValueError(f"invalid schema: {keyword} must be a number")
    return raw


def _compile_schema_pattern(pattern: Any, keyword: str) -> re.Pattern:
    """Compile a schema regex; malformed schemas fail closed as ``ValueError``."""
    if not isinstance(pattern, str):
        raise ValueError(f"invalid schema: {keyword} must be a string")
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise ValueError(
            f"invalid schema: {keyword} contains an invalid regex"
        ) from exc


def _validate_subschema(
    value: Any, schema: Any, root_schema: dict, path: str
) -> list[str]:
    """Validate against a nested subschema (object or boolean schema)."""
    if isinstance(schema, bool):
        return [] if schema else [f"{path}: value not allowed"]
    if not isinstance(schema, dict):
        raise ValueError("invalid schema: subschema must be an object or boolean")
    return _validate_schema_node(value, schema, root_schema, path)


def _validate_schema_extra(
    value: Any, schema: dict, root_schema: dict, path: str
) -> list[str]:
    """Validate schema keywords ``validate_schema_subset`` does not cover.

    Adds local ``$ref``, ``allOf``/``anyOf``/``oneOf``, ``not``,
    ``if``/``then``/``else``, ``const``, ``pattern``, string/array/object
    length and numeric bounds (``minimum``/``maximum``/``exclusive*``/
    ``multipleOf``), ``uniqueItems``, ``contains``, dynamic
    ``additionalProperties`` schemas, ``patternProperties``, ``propertyNames``
    and ``items`` so dynamic sections (hooks, provider-options, rules,
    plugins, ...) are checked too. Type/required/enum/properties/
    additionalProperties:false stay in the shared
    :func:`lib.doctor_formats.validate_schema_subset`.
    """
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors
    schema = _resolve_schema_ref(schema, root_schema)

    for sub in schema.get("allOf") or []:
        if isinstance(sub, dict):
            errors.extend(_validate_schema_node(value, sub, root_schema, path))

    branches = schema.get("oneOf")
    if isinstance(branches, list):
        branch_errors: list[str] = []
        matches = 0
        for sub in branches:
            if not isinstance(sub, dict):
                continue
            sub_errors = _validate_schema_node(value, sub, root_schema, path)
            if sub_errors:
                branch_errors.extend(sub_errors)
            else:
                matches += 1
        if matches == 0:
            detail = f" ({branch_errors[0]})" if branch_errors else ""
            errors.append(f"{path}: does not match any allowed shape{detail}")
        elif matches > 1:
            errors.append(f"{path}: matches multiple allowed shapes")

    any_of = schema.get("anyOf")
    if isinstance(any_of, list):
        any_errors: list[str] = []
        matched_any = False
        for sub in any_of:
            sub_errors = _validate_subschema(value, sub, root_schema, path)
            if sub_errors:
                any_errors.extend(sub_errors)
            else:
                matched_any = True
                break
        if not matched_any:
            detail = f" ({any_errors[0]})" if any_errors else ""
            errors.append(f"{path}: does not match any allowed shape{detail}")

    if "const" in schema and not _json_equal(value, schema["const"]):
        errors.append(f"{path}: value does not match const")

    if "not" in schema:
        if not _validate_subschema(value, schema["not"], root_schema, path):
            errors.append(f"{path}: value must not match schema")

    if "if" in schema:
        if not _validate_subschema(value, schema["if"], root_schema, path):
            if "then" in schema:
                errors.extend(_validate_subschema(
                    value, schema["then"], root_schema, path))
        elif "else" in schema:
            errors.extend(_validate_subschema(
                value, schema["else"], root_schema, path))

    if "pattern" in schema:
        pattern_re = _compile_schema_pattern(schema["pattern"], "pattern")
        if isinstance(value, str) and pattern_re.search(value) is None:
            errors.append(f"{path}: does not match pattern")

    min_length = _schema_bound(schema, "minLength", integer=True)
    if min_length is not None and isinstance(value, str) and len(value) < min_length:
        errors.append(f"{path}: shorter than minLength {min_length}")
    max_length = _schema_bound(schema, "maxLength", integer=True)
    if max_length is not None and isinstance(value, str) and len(value) > max_length:
        errors.append(f"{path}: longer than maxLength {max_length}")

    min_items = _schema_bound(schema, "minItems", integer=True)
    if min_items is not None and isinstance(value, list) and len(value) < min_items:
        errors.append(f"{path}: fewer than minItems {min_items}")
    max_items = _schema_bound(schema, "maxItems", integer=True)
    if max_items is not None and isinstance(value, list) and len(value) > max_items:
        errors.append(f"{path}: more than maxItems {max_items}")

    if "uniqueItems" in schema:
        if not isinstance(schema["uniqueItems"], bool):
            raise ValueError("invalid schema: uniqueItems must be a boolean")
        if schema["uniqueItems"] and isinstance(value, list):
            for index, item in enumerate(value):
                if any(_json_equal(item, other) for other in value[:index]):
                    errors.append(f"{path}: duplicate items are not allowed")
                    break

    if "contains" in schema and isinstance(value, list):
        if not any(
            not _validate_subschema(
                item, schema["contains"], root_schema, f"{path}.{index}")
            for index, item in enumerate(value)
        ):
            errors.append(f"{path}: no item matches contains schema")

    if _schema_number(value):
        minimum = _schema_bound(schema, "minimum")
        if minimum is not None and value < minimum:
            errors.append(f"{path}: below minimum {minimum}")
        maximum = _schema_bound(schema, "maximum")
        if maximum is not None and value > maximum:
            errors.append(f"{path}: above maximum {maximum}")
        excl_min = _schema_bound(schema, "exclusiveMinimum")
        if excl_min is not None and value <= excl_min:
            errors.append(f"{path}: not above exclusiveMinimum {excl_min}")
        excl_max = _schema_bound(schema, "exclusiveMaximum")
        if excl_max is not None and value >= excl_max:
            errors.append(f"{path}: not below exclusiveMaximum {excl_max}")
        if "multipleOf" in schema:
            multiple = _schema_bound(schema, "multipleOf")
            if multiple <= 0:
                raise ValueError("invalid schema: multipleOf must be positive")
            quotient = value / multiple
            if abs(quotient - round(quotient)) > 1e-9:
                errors.append(f"{path}: not a multiple of {multiple}")

    min_props = _schema_bound(schema, "minProperties", integer=True)
    if min_props is not None and isinstance(value, dict) and len(value) < min_props:
        errors.append(f"{path}: fewer than minProperties {min_props}")
    max_props = _schema_bound(schema, "maxProperties", integer=True)
    if max_props is not None and isinstance(value, dict) and len(value) > max_props:
        errors.append(f"{path}: more than maxProperties {max_props}")

    if isinstance(value, dict):
        properties = schema.get("properties") or {}
        patterns = schema.get("patternProperties") or {}
        if not isinstance(patterns, dict):
            raise ValueError("invalid schema: patternProperties must be an object")
        compiled_patterns = [
            (_compile_schema_pattern(pattern, "patternProperties"), sub)
            for pattern, sub in patterns.items()
        ]
        additional = schema.get("additionalProperties", True)
        for key, item in value.items():
            key_str = str(key)
            child_path = f"{path}.{key_str}" if path else key_str
            matched_pattern = False
            if key in properties and isinstance(properties[key], dict):
                errors.extend(_validate_schema_node(
                    item, properties[key], root_schema, child_path))
            for pattern_re, sub in compiled_patterns:
                if pattern_re.search(key_str) is not None:
                    matched_pattern = True
                    if isinstance(sub, dict):
                        errors.extend(_validate_schema_node(
                            item, sub, root_schema, child_path))
            if key not in properties and not matched_pattern:
                if additional is False:
                    errors.append(f"{path}: unexpected property {key_str}")
                elif isinstance(additional, dict):
                    errors.extend(_validate_schema_node(
                        item, additional, root_schema, child_path))
        prop_names = schema.get("propertyNames")
        if isinstance(prop_names, (dict, bool)):
            for key in value:
                key_path = f"{path}.{key}" if path else str(key)
                if _validate_subschema(
                    str(key), prop_names, root_schema, key_path
                ):
                    errors.append(f"{path}: invalid property name {key}")
    elif isinstance(value, list):
        items_schema = schema.get("items")
        if isinstance(items_schema, dict):
            for index, item in enumerate(value):
                errors.extend(_validate_schema_node(
                    item, items_schema, root_schema, f"{path}.{index}"))
        elif isinstance(items_schema, list):
            for index, sub in enumerate(items_schema):
                if index < len(value):
                    errors.extend(_validate_subschema(
                        value[index], sub, root_schema, f"{path}.{index}"))

    return errors


def _validate_schema_node(
    value: Any, schema: dict, root_schema: dict, path: str
) -> list[str]:
    """Validate *value* against one schema node (subset + dynamic extension)."""
    from lib.doctor_formats import validate_schema_subset

    resolved = _resolve_schema_ref(schema, root_schema)
    subset_schema = _dereference_schema(resolved, root_schema, subset=True)
    errors = validate_schema_subset(value, subset_schema, path)
    if errors:
        return errors
    return _validate_schema_extra(value, resolved, root_schema, path)


def _ensure_scripts_on_path(root: Path) -> None:
    """Idempotently make ``lib.*`` importable for both directory layouts.

    Many handler methods perform a deferred ``from lib.<module> import ...``
    (kept lazy so the server still starts when ``lib`` isn't needed for a
    given request) and need one of two directories on ``sys.path`` first:
    ``<root>/scripts`` (super-admin layout) or ``<root>/.agent-meta/scripts``
    (project-admin/submodule layout). ``root`` is constant for the lifetime
    of a running server, so re-inserting the same two paths on every single
    request — as every call site used to do — makes ``sys.path`` grow without
    bound (issue #584). Skip paths already present instead.
    """
    for candidate in (root / "scripts", root / ".agent-meta" / "scripts"):
        str_candidate = str(candidate)
        if str_candidate not in sys.path:
            sys.path.insert(0, str_candidate)


def _tmp_sink_env(root: Path, base: dict | None = None) -> dict | None:
    """Return a child-process environment pinned to the project tmp-sink.

    The pin comes from :func:`lib.tmp_paths.tmp_env` (TMPDIR/TEMP/TMP absolute
    and inherited ``PATH``/``HOME`` merged in, IC-18/ADR-12). ``None`` means
    "inherit the parent environment" and is returned **only** for the three
    defined states: no project config, a *disabled* sink, or the framework
    ``lib`` not being importable (a single warning on stderr). Every other
    failure (unreadable/invalid config, unresolvable sink) raises
    ``TmpSinkError("tmp-sink.pin-unavailable", ...)`` so the caller aborts
    visibly instead of spawning an unpinned child (#1189, IC-5a/IC-5b).
    """
    config_path = Path(root) / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return None
    try:
        _ensure_scripts_on_path(Path(root))
        from lib.config import load_config
        from lib.repo_containment import TmpSinkError
        from lib.tmp_paths import resolve_tmp_paths, tmp_env
    except ImportError:
        print(
            "  !  tmp-sink pin unavailable: framework lib not importable; "
            "inheriting environment",
            file=sys.stderr,
        )
        return None
    try:
        paths = resolve_tmp_paths(Path(root), load_config(config_path))
        if not paths.enabled:
            return None
        return tmp_env(paths, base)
    # SystemExit: load_config exits on a broken config; in a request thread it
    # would be swallowed without any message.
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        raise TmpSinkError(
            "tmp-sink.pin-unavailable",
            f"{exc}; repair: python scripts/sync.py --validate",
        ) from exc


class _NoTmpSinkError(Exception):
    """Never raised; stands in for ``TmpSinkError`` when ``lib`` is missing."""


def _tmp_sink_error_class(root: Path) -> type:
    """Return ``lib.repo_containment.TmpSinkError`` (lazy, for ``except``)."""
    try:
        _ensure_scripts_on_path(Path(root))
        from lib.repo_containment import TmpSinkError
    except ImportError:
        return _NoTmpSinkError
    return TmpSinkError


def _is_bare_backup_name(name: Any) -> bool:
    """Return True if ``name`` is a bare ``*.zip`` file name (no path parts).

    Trust boundary for the backup HTTP handlers (SR-D-01): ``lib.backup``
    falls back to ``Path(archive_name)`` for CLI use, so an absolute path or
    ``../`` traversal must never reach it from an HTTP request.
    """
    return (
        isinstance(name, str)
        and name not in (".", "..")
        and re.fullmatch(r"[\w.-]+\.zip", name) is not None
    )


#: Implicit resolvable surface versions (SPEC-ADMIN-UI-OPENCODE-SURFACE-
#: AMENDMENT-2026-10-03, REV-R5; default v2 since #1727). Mirrors
#: ``_SURFACE_DEFAULT_VERSIONS`` in ``lib/providers.py``: a provider without an
#: ``mcp-config.surface-formats`` map can only resolve the default ``v2``; any
#: other declared value must be rejected (no silent ``{v1, v2}`` acceptance
#: fallback).
#:
#: ``""`` is the explicit "unset" sentinel: an empty string is treated exactly
#: like the implicit ``v2`` default (the resolver ignores it — see
#: ``lib/providers.py::_apply_surface_format_selection`` /
#: ``_surface_version_warnings``), so it is neither rejected nor exposed as a
#: distinct active-surface value.
_SURFACE_DEFAULT_VERSIONS: frozenset[str] = frozenset({"", "v2"})


def _validate_surface_versions(
    providers: dict, *, allow_no_formats: bool = False
) -> None:
    """Fail-loud validator for declared ``surface-version`` values.

    SPEC-ADMIN-UI-OPENCODE-SURFACE-AMENDMENT-2026-10-03 §3.2. Raises
    :class:`ValueError` (mapped to HTTP 400 by ``do_PUT`` / ``do_POST``) when
    any provider entry carries a string ``surface-version`` that cannot be
    resolved:

    - provider declares ``mcp-config.surface-formats``: the value MUST be a
      key of that mapping; an unknown value is rejected.
    - provider declares NO ``surface-formats`` map: only the implicit default
      (``v2``) is accepted; any other value is rejected (REV-R5). Passing
      ``allow_no_formats=True`` opts out of that rejection.
    - a non-string ``surface-version`` (or an absent one) is ignored — the
      resolver ignores it too, so there is nothing to resolve.

    Provider-agnostic: the allowed set is read from the same data the resolver
    reads; no provider-name literal is involved.
    """
    if not isinstance(providers, dict):
        return
    for provider, entry in providers.items():
        if not isinstance(entry, dict):
            continue
        surface_version = entry.get("surface-version")
        if not isinstance(surface_version, str):
            continue
        if surface_version in _SURFACE_DEFAULT_VERSIONS:
            continue
        mcp_config = entry.get("mcp-config")
        surface_formats = (
            mcp_config.get("surface-formats")
            if isinstance(mcp_config, dict)
            else None
        )
        if isinstance(surface_formats, dict) and surface_formats:
            if surface_version not in surface_formats:
                allowed = ", ".join(sorted(str(k) for k in surface_formats))
                raise ValueError(
                    f"provider '{provider}': surface-version "
                    f"'{surface_version}' is not one of the declared "
                    f"surface-formats ({allowed})"
                )
            continue
        if allow_no_formats:
            continue
        raise ValueError(
            f"provider '{provider}': surface-version '{surface_version}' is "
            "declared without an mcp-config.surface-formats map — only the "
            "implicit default 'v2' is resolvable"
        )


def _compute_active_surface(providers: dict) -> dict:
    """Return the read-only ``active-surface`` map for the GET payload.

    SPEC-ADMIN-UI-OPENCODE-SURFACE-AMENDMENT-2026-10-03 §3.2. For every
    provider that declares an ``mcp-config.surface-formats`` map, expose the
    resolved ``version`` (declared or implicit ``v2``), ``format``
    (``mcp-config.format``) and ``mechanism``
    (``agent-transform.frontmatter-mechanism``). The input is expected to be
    the *resolved* registry (``load_providers_config``), so format/mechanism
    already reflect the surface selection. Data-driven — no provider-name
    literal. Never raises; malformed entries are skipped.
    """
    active: dict = {}
    if not isinstance(providers, dict):
        return active
    for provider, entry in providers.items():
        if not isinstance(entry, dict):
            continue
        mcp_config = entry.get("mcp-config")
        surface_formats = (
            mcp_config.get("surface-formats")
            if isinstance(mcp_config, dict)
            else None
        )
        if not isinstance(surface_formats, dict) or not surface_formats:
            continue
        surface_version = entry.get("surface-version")
        if not isinstance(surface_version, str) or not surface_version:
            surface_version = "v2"
        transform = entry.get("agent-transform")
        mechanism = (
            transform.get("frontmatter-mechanism")
            if isinstance(transform, dict)
            else None
        )
        active[provider] = {
            "version": surface_version,
            "format": mcp_config.get("format"),
            "mechanism": mechanism,
        }
    return active


# --------------------------------------------------------------------------- #
# Viz / MCP sub-server manager                                               #
# --------------------------------------------------------------------------- #


def _viz_defaults() -> dict:
    """Return the full default viz configuration block."""
    return {
        "enabled":     _DEFAULT_VIZ_ENABLED,
        "mode":        _DEFAULT_VIZ_MODE,
        "event_log":   _DEFAULT_VIZ_EVENT_LOG,
        "viz_port":    _DEFAULT_VIZ_PORT,
        "viz_timeout": _DEFAULT_VIZ_TIMEOUT,
        "mcp_port":    _DEFAULT_MCP_PORT,
        "retention_days":      _DEFAULT_VIZ_RETENTION,
        "session_timeout_min": _DEFAULT_VIZ_SESSION_TIMEOUT,
    }


def _load_viz_config(root: Path) -> dict:
    """Load the full viz configuration from ``.meta-config/project.yaml``.

    Returns a flat dict with all viz fields the Admin UI exposes:
      * ``enabled``              (bool)        — viz.enabled
      * ``mode``                 (str)         — viz.mode
      * ``event_log``            (str)         — viz.event_log
      * ``viz_port``             (int)         — viz.server.port
      * ``viz_timeout``          (int)         — viz.server.timeout_sec
      * ``mcp_port``             (int)         — viz.mcp.port
      * ``retention_days``       (int)         — viz.report.retention_days
      * ``session_timeout_min``  (int)         — viz.report.session_timeout_min

    Falls back to the documented defaults on any read/parse error so the
    Viz/MCP supervisor can still start with sensible values.
    """
    config_path = root / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return _viz_defaults()
    try:
        _ensure_scripts_on_path(root)
        from lib.config import load_config
        config = load_config(config_path)
        viz_cfg = config.get("viz") or {}  # runtime-reader:viz
        server_cfg = viz_cfg.get("server") or {}
        mcp_cfg = viz_cfg.get("mcp") or {}
        report_cfg = viz_cfg.get("report") or {}
        return {
            "enabled":     bool(viz_cfg.get("enabled", _DEFAULT_VIZ_ENABLED)),
            "mode":        str(viz_cfg.get("mode", _DEFAULT_VIZ_MODE)),
            "event_log":   str(viz_cfg.get("event_log", _DEFAULT_VIZ_EVENT_LOG)),
            "viz_port":    int(server_cfg.get("port", _DEFAULT_VIZ_PORT)),
            "viz_timeout": int(server_cfg.get("timeout_sec", _DEFAULT_VIZ_TIMEOUT)),
            "mcp_port":    int(mcp_cfg.get("port", _DEFAULT_MCP_PORT)),
            "retention_days":      int(report_cfg.get("retention_days", _DEFAULT_VIZ_RETENTION)),
            "session_timeout_min": int(report_cfg.get("session_timeout_min", _DEFAULT_VIZ_SESSION_TIMEOUT)),
        }
    # lib.config.load_config aborts via sys.exit(1) on a malformed file; as a
    # runtime config reader this helper must degrade to defaults instead.
    except (Exception, SystemExit):
        return _viz_defaults()


def _load_admin_ui_config(root: Path) -> dict:
    """Load admin-ui configuration from ``.meta-config/project.yaml``.

    Returns a flat dict:
      * ``bind_host``     (str)          — admin-ui.bind-host
      * ``token``         (str | None)   — admin-ui.token (None if not set)
      * ``token_file``    (str | None)   — admin-ui.token-file (None if not set)
      * ``allowed_hosts`` (list[str])    — admin-ui.allowed-hosts
      * ``enabled``       (bool)         — admin-ui.enabled
      * ``port``          (int)          — admin-ui.port
    """
    config_path = root / ".meta-config" / "project.yaml"
    if not config_path.exists():
        return {
            "bind_host":     DEFAULT_HOST,
            "token":         None,
            "token_file":    None,
            "allowed_hosts": list(DEFAULT_ALLOWED_HOSTS),
            "enabled":       True,
            "port":          DEFAULT_PORT,
        }
    try:
        _ensure_scripts_on_path(root)
        from lib.config import load_config
        config = load_config(config_path)
        admin_cfg = config.get("admin-ui") or {}  # runtime-reader:admin-ui
        return {
            "bind_host":     str(admin_cfg.get("bind-host", DEFAULT_HOST)),
            "token":         admin_cfg.get("token"),
            "token_file":    admin_cfg.get("token-file"),  # credential-key:admin-ui.token-file
            "allowed_hosts": list(admin_cfg.get("allowed-hosts", list(DEFAULT_ALLOWED_HOSTS))),
            "enabled":       bool(admin_cfg.get("enabled", True)),
            "port":          int(admin_cfg.get("port", DEFAULT_PORT)),
        }
    # lib.config.load_config aborts via sys.exit(1) on a malformed project.yaml.
    # As a runtime config reader this helper must degrade to defaults instead —
    # but never silently: an unreadable config discards admin-ui.token /
    # bind-host, so surface the fallback with a warning.
    except (Exception, SystemExit) as exc:
        logger.warning(
            "admin-ui config %s unreadable (%s); falling back to defaults: %s",
            config_path, type(exc).__name__, exc,
        )
        return {
            "bind_host":     DEFAULT_HOST,
            "token":         None,
            "token_file":    None,
            "allowed_hosts": list(DEFAULT_ALLOWED_HOSTS),
            "enabled":       True,
            "port":          DEFAULT_PORT,
        }


def _resolve_bind_mode(
    *,
    mode: str | None,
    cli_host: str | None,
    cfg_bind_host: str,
) -> str:
    """Resolve the effective bind host from the requested start mode.

    ``local`` (issue #896) always binds loopback and refuses a non-loopback
    ``--host`` override so a "local" start can never expose the server.
    ``network`` prefers an explicit non-loopback ``--host``, then a configured
    non-loopback ``admin-ui.bind-host``, and finally falls back to the wildcard
    address. ``None`` preserves the historic ``--host``-wins behaviour.
    """
    if mode == "local":
        if cli_host and cli_host not in LOOPBACK_HOSTS:
            raise ValueError(
                f"--mode local requires a loopback --host, got {cli_host!r}"
            )
        return "127.0.0.1"
    if mode == "network":
        if cli_host and cli_host not in LOOPBACK_HOSTS:
            return cli_host
        if cfg_bind_host and cfg_bind_host not in LOOPBACK_HOSTS:
            return cfg_bind_host
        return "0.0.0.0"
    return cli_host or cfg_bind_host


def _probe_port_listening(host: str, port: int, timeout: float = 0.5) -> bool:
    """TCP connect probe: True if something listens on ``(host, port)`` (#1790).

    Wildcard bind hosts map to loopback. Never raises; a refused or timed-out
    connection counts as "not listening".
    """
    if not port or port <= 0:
        return False
    probe_host = {"0.0.0.0": "127.0.0.1", "::": "::1", "": "127.0.0.1"}.get(host, host)
    try:
        with socket.create_connection((probe_host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _status_reason(
    pid_file: Path, pid: int | None, listening: bool, names: tuple,
) -> str:
    """Human-readable reason for a status line (socket probe is authoritative)."""
    pid_alive = _is_pid_running(pid)
    if listening:
        if pid is None:
            return "port listening (no pidfile)"
        if not pid_alive:
            return f"port listening (stale pidfile, PID {pid} not running)"
        if not _pid_identity_ok(pid, pid_file, names):
            return f"port listening (stale pidfile, PID {pid} is a foreign process)"
        return "port listening"
    if pid is None:
        return "port not listening, no pidfile"
    if not pid_alive:
        return f"port not listening, stale pidfile (PID {pid} not running)"
    if not _pid_identity_ok(pid, pid_file, names):
        return f"port not listening, stale pidfile (PID {pid} is a foreign process)"
    return f"port not listening, process alive (PID {pid}) but not listening"


def _pid_cmdline(pid: int) -> str | None:
    """Command line of *pid* via Linux /proc, else None (unknown)."""
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    return raw.replace(b"\0", b" ").decode("utf-8", "replace")


def _pid_starttime(pid: int) -> str | None:
    """Start time (clock ticks, /proc/<pid>/stat field 22) or None (unknown)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # comm (field 2) is parenthesised and may hold spaces/")": split after the last ")".
    fields = stat.rpartition(")")[2].split()
    return fields[19] if len(fields) > 19 else None  # field 22 = index 19 after comm


def _write_pid(pid_file: Path, pid: int) -> None:
    """Write "<pid> <starttime>" atomically (starttime only when /proc yields it)."""
    start = _pid_starttime(pid)
    payload = f"{pid} {start}" if start else str(pid)
    tmp_path = pid_file.with_name(f"{pid_file.name}.{os.getpid()}.tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, pid_file)


def _pid_identity_ok(pid: int, pid_file: Path, names: tuple) -> bool:
    """False if *pid* is provably not the process recorded in *pid_file*.

    Checks the recorded start time (new-format pidfiles only) and the cmdline
    against *names*. Unknown (no /proc, old pidfile) counts as ok.
    """
    try:
        tokens = pid_file.read_text(encoding="utf-8").split()
    except OSError:
        tokens = []
    if len(tokens) > 1:
        now = _pid_starttime(pid)
        if now is not None and now != tokens[1]:
            return False
    cmdline = _pid_cmdline(pid)
    return cmdline is None or any(name in cmdline for name in names)


def _is_pid_running(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            handle = kernel32.OpenProcess(1, False, pid)
            if handle:
                kernel32.CloseHandle(handle)
                return True
            return False
        else:
            os.kill(pid, 0)
            return not _is_zombie(pid)
    except OSError:
        return False


def _is_zombie(pid: int) -> bool:
    """True if ``/proc/<pid>/stat`` reports state ``Z`` (POSIX, best effort).

    Any read/parse failure (no procfs, macOS, race) means "not known to be a
    zombie", so callers keep the plain ``kill(pid, 0)`` answer (#1189, IC-6).
    """
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        # Field 2 (comm) may contain spaces/parens: state follows the last ")".
        return stat.rsplit(")", 1)[1].split()[0] == "Z"
    except (OSError, IndexError):
        return False


def _probe_port_bindable(host: str, port: int) -> tuple[bool, str]:
    """Pre-flight: could a child bind ``(host, port)``? Never raises (#1189, IC-12).

    Binds and closes immediately (no ``listen``/``accept``, ``SO_REUSEADDR``
    like ``HTTPServer.allow_reuse_address``, no ``SO_REUSEPORT``). Prefers
    AF_INET because ``_DaemonThreadingHTTPServer`` binds AF_INET; AF_INET6 only
    when the host has no IPv4 entry (IPv6 literal). Port 0 is not probed.

    Scope: a snapshot. Between ``close()`` and the child bind another process
    may take the port (TOCTOU), and the probe proves nothing about who holds a
    busy port. ``VizManager._start`` is not probed (own config ports).
    """
    if port == 0:
        return True, "skipped:port-0"
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM,
                                   flags=socket.AI_PASSIVE)
        chosen = next((i for i in infos if i[0] == socket.AF_INET), infos[0])
        family, sockaddr = chosen[0], chosen[4]
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(sockaddr)
        finally:
            sock.close()
    except OSError as exc:  # socket.gaierror is an OSError subclass
        name = errno.errorcode.get(exc.errno, type(exc).__name__)
        return False, f"{name}: {exc.strerror or exc}"
    except IndexError:
        return False, "no address for host"
    return True, ""


VIZ_START_GRACE = 1.5        # viz/mcp children: no health contract, liveness only (s)
START_VERIFY_TIMEOUT = 5.0   # candidate search window (s)
START_VERIFY_INTERVAL = 0.1  # pause between health probes (s)
START_CONFIRM_GRACE = 1.0    # criterion must hold this long, uninterrupted (s)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401
        return None


def _health_opener() -> urllib.request.OpenerDirector:
    """Opener without proxies and without redirects (health probe only)."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _health_probe(opener, url: str) -> tuple[int | None, Any]:
    """One token-less GET; ``(None, None)`` when nothing answered."""
    try:
        with opener.open(urllib.request.Request(url), timeout=1.0) as resp:
            try:
                return resp.status, json.loads(resp.read().decode("utf-8"))
            except ValueError:
                return resp.status, None
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (OSError, ValueError):
        return None, None


def _wait_for_admin(
    proc: subprocess.Popen,
    host: str,
    port: int,
    *,
    expected_mode: str,
    token_configured: bool,
    timeout: float = START_VERIFY_TIMEOUT,
    interval: float = START_VERIFY_INTERVAL,
    confirm_grace: float = START_CONFIRM_GRACE,
) -> tuple[bool, str]:
    """Heuristic start check over the child lifetime -- no success guarantee.

    Success = the candidate criterion (token-less ``/api/health`` 200 with
    matching pid/mode, or HTTP 401 when a token is configured) holds
    uninterrupted for ``confirm_grace`` seconds AND the child is still alive.
    It does NOT prove the child bound the port: if the window ends before the
    child reaches its bind, an already-running port holder can still look like
    success; the failing child then exits afterwards (visible via ``status``
    and the log). The deterministic part is ``_probe_port_bindable`` before the
    spawn. ``timeout`` bounds the candidate search; a running window may
    overrun it by at most ``confirm_grace``. No token is ever sent (#1189).
    """
    probe_host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    if ":" in probe_host:
        probe_host = f"[{probe_host}]"
    url = f"http://{probe_host}:{port}/api/health"
    opener = _health_opener()
    deadline = time.monotonic() + timeout
    confirm_since: float | None = None
    seen_candidate = False
    last_status: int | None = None
    last_reason = ""
    while True:
        code = proc.poll()
        if code is not None:
            return False, f"exited:{code}"
        if confirm_since is None and time.monotonic() >= deadline:
            break
        status, data = _health_probe(opener, url)
        ok, reason = False, ""
        if status is not None:
            last_status = status
            if token_configured:
                ok = status == 401
            elif status == 200 and isinstance(data, dict) and data.get("status") == "ok":
                if "pid" in data:
                    ok, reason = data["pid"] == proc.pid, "identity:pid"
                else:
                    ok, reason = data.get("mode") == expected_mode, "identity:mode"
            elif status == 200:
                reason = "identity:body"
            if not ok and not reason:
                reason = f"health:{status}"
        if ok:
            seen_candidate = True
            now = time.monotonic()
            if confirm_since is None:
                confirm_since = now
            if now - confirm_since >= confirm_grace:
                code = proc.poll()
                return (True, "") if code is None else (False, f"exited:{code}")
        else:
            confirm_since = None
            last_reason = reason
        time.sleep(interval)
    if seen_candidate:
        return False, f"unconfirmed:{last_status}"
    return False, last_reason or "timeout"


def _read_pid(pid_file: Path) -> int | None:
    if pid_file.exists():
        try:
            return int(pid_file.read_text(encoding="utf-8").split()[0])
        except (ValueError, IndexError, OSError):
            pass
    return None


_VIZ_PROC_NAMES = ("viz-report.py", "viz-logger.py", "admin-server.py")


class VizManager:
    """Manages the Viz dashboard and MCP SSE server as supervised subprocesses.

    Both sub-servers run in detached sessions (``start_new_session=True`` on
    POSIX, ``CREATE_NEW_PROCESS_GROUP`` on Windows) so they survive a parent
    process re-exec but are cleaned up when :meth:`stop_all` is called.

    Resolution order for script paths (same pattern as SyncExecutor):
      1. ``<root>/scripts/viz-report.py``              -- top-level checkout
      2. ``<root>/.agent-meta/scripts/viz-report.py``  -- submodule layout
    """

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._viz_report = self._resolve_script("viz-report.py")
        self._viz_logger = self._resolve_script("viz-logger.py")

    # ---------------------------------------------------------------------- #
    # Internal helpers                                                       #
    # ---------------------------------------------------------------------- #

    def _resolve_script(self, name: str) -> Path:
        return resolve_asset(self.root, "scripts", name)

    def _start(
        self,
        args: list,
        pid_file: Path,
        log_file: Path,
        label: str,
    ) -> bool:
        """Start a detached subprocess, record its PID, return True on success."""
        pid_file.parent.mkdir(parents=True, exist_ok=True)
        if log_file.exists():
            try:
                log_file.unlink()
            except PermissionError:
                pass

        try:
            child_env = _tmp_sink_env(self.root)
        except _tmp_sink_error_class(self.root) as exc:
            print(f"  !  {label} not started: tmp-sink pin unavailable: {exc}")
            return False

        # The child inherits a duplicate of this FD, so the parent closes
        # its own copy once Popen() returns to avoid a handle leak.
        try:
            with open(log_file, "a", encoding="utf-8") as log_fh:
                if sys.platform == "win32":
                    si = subprocess.STARTUPINFO()
                    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    si.wShowWindow = 0
                    proc = subprocess.Popen(
                        args,
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        startupinfo=si,
                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                        cwd=str(self.root),
                        env=child_env,
                    )
                else:
                    proc = subprocess.Popen(
                        args,
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                        cwd=str(self.root),
                        env=child_env,
                    )
        except OSError as exc:
            print(f"  !  {label} not started: {exc}")
            return False

        _write_pid(pid_file, proc.pid)
        # A healthy child never exits, so success is only provable by the
        # child still being alive after the grace window (poll, not kill(0)).
        deadline = time.monotonic() + VIZ_START_GRACE
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)

        if proc.poll() is None:
            print(f"  +  {label} started (PID: {proc.pid})")
            return True
        print(f"  !  {label} failed to start -- see {log_file}")
        for line in _log_tail(log_file):
            print(f"     | {line}")
        pid_file.unlink(missing_ok=True)
        return False

    def _stop(self, pid_file: Path, label: str) -> None:
        pid = _read_pid(pid_file)
        if not pid or not _is_pid_running(pid):
            pid_file.unlink(missing_ok=True)
            return
        # shortcut: without /proc (or with an old pidfile lacking the start time)
        # there is no identity check for that part (behaviour as before);
        # upgrade when Windows/macOS users report PID reuse.
        if not _pid_identity_ok(pid, pid_file, _VIZ_PROC_NAMES):
            pid_file.unlink(missing_ok=True)
            print(f"  -  {label}: stale pidfile (PID {pid} is a foreign process), not killing")
            return
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"],
                    check=True, capture_output=True,
                )
            else:
                os.kill(pid, 15)
                deadline = time.monotonic() + 5  # SIGKILL grace
                while _is_pid_running(pid) and time.monotonic() < deadline:
                    time.sleep(0.1)
                if _is_pid_running(pid):
                    # Re-identify right before SIGKILL (PID reuse during the grace window).
                    if not _pid_identity_ok(pid, pid_file, _VIZ_PROC_NAMES):
                        print(f"  -  {label}: PID {pid} changed identity, not killing")
                        return
                    os.kill(pid, 9)
            print(f"  -  {label} stopped (PID: {pid})")
        except Exception as exc:  # noqa: BLE001
            print(f"  !  Error stopping {label}: {exc}")
        finally:
            pid_file.unlink(missing_ok=True)

    # ---------------------------------------------------------------------- #
    # Public interface                                                       #
    # ---------------------------------------------------------------------- #

    def start_all(self) -> None:
        """Start both the Viz dashboard and the MCP server."""
        cfg = _load_viz_config(self.root)

        # --- Viz dashboard ---
        viz_pid = self.root / VIZ_PID_FILE
        viz_log = self.root / VIZ_LOG_FILE
        if not _is_pid_running(_read_pid(viz_pid)):
            if self._viz_report.exists():
                self._start(
                    [
                        sys.executable,
                        str(self._viz_report),
                        "--serve",
                        "--port", str(cfg["viz_port"]),
                        "--timeout", str(cfg["viz_timeout"]),
                    ],
                    viz_pid, viz_log,
                    f"Viz dashboard (port {cfg['viz_port']})",
                )
            else:
                print("  -  viz-report.py not found, skipping Viz dashboard")

        # --- MCP server ---
        mcp_pid = self.root / MCP_PID_FILE
        mcp_log = self.root / MCP_LOG_FILE
        if not _is_pid_running(_read_pid(mcp_pid)):
            if self._viz_logger.exists():
                self._start(
                    [
                        sys.executable, "-u",
                        str(self._viz_logger),
                        "--root", str(self.root),
                        "--http", str(cfg["mcp_port"]),
                    ],
                    mcp_pid, mcp_log,
                    f"MCP server (port {cfg['mcp_port']})",
                )
            else:
                print("  -  viz-logger.py not found, skipping MCP server")

    def stop_all(self) -> None:
        """Terminate both sub-servers."""
        self._stop(self.root / VIZ_PID_FILE, "Viz dashboard")
        self._stop(self.root / MCP_PID_FILE, "MCP server")

    # ---------------------------------------------------------------------- #
    # Individual service control                                             #
    # ---------------------------------------------------------------------- #

    def start_viz(self) -> bool:
        """Start only the Viz dashboard subserver.

        Returns ``True`` if the server is running afterwards (either freshly
        started or already alive), ``False`` if the launch failed or the
        ``viz-report.py`` script could not be resolved.
        """
        cfg = _load_viz_config(self.root)
        viz_pid = self.root / VIZ_PID_FILE
        viz_log = self.root / VIZ_LOG_FILE
        if _is_pid_running(_read_pid(viz_pid)):
            return True
        if not self._viz_report.exists():
            return False
        return self._start(
            [
                sys.executable,
                str(self._viz_report),
                "--serve",
                "--port", str(cfg["viz_port"]),
                "--timeout", str(cfg["viz_timeout"]),
            ],
            viz_pid, viz_log,
            f"Viz dashboard (port {cfg['viz_port']})",
        )

    def stop_viz(self) -> bool:
        """Stop only the Viz dashboard subserver. Always returns ``True``."""
        self._stop(self.root / VIZ_PID_FILE, "Viz dashboard")
        return True

    def restart_viz(self) -> bool:
        """Restart the Viz dashboard subserver."""
        self.stop_viz()
        return self.start_viz()

    def start_mcp(self) -> bool:
        """Start only the MCP SSE server subserver.

        Returns ``True`` if the server is running afterwards (either freshly
        started or already alive), ``False`` if the launch failed or the
        ``viz-logger.py`` script could not be resolved.
        """
        cfg = _load_viz_config(self.root)
        mcp_pid = self.root / MCP_PID_FILE
        mcp_log = self.root / MCP_LOG_FILE
        if _is_pid_running(_read_pid(mcp_pid)):
            return True
        if not self._viz_logger.exists():
            return False
        return self._start(
            [
                sys.executable, "-u",
                str(self._viz_logger),
                "--root", str(self.root),
                "--http", str(cfg["mcp_port"]),
            ],
            mcp_pid, mcp_log,
            f"MCP server (port {cfg['mcp_port']})",
        )

    def stop_mcp(self) -> bool:
        """Stop only the MCP SSE server subserver. Always returns ``True``."""
        self._stop(self.root / MCP_PID_FILE, "MCP server")
        return True

    def restart_mcp(self) -> bool:
        """Restart the MCP SSE server subserver."""
        self.stop_mcp()
        return self.start_mcp()

    def status(self) -> dict:
        """Return a status dict for the ``/api/subserver-status`` endpoint.

        Includes both the live subserver state (running flags, PIDs, URLs) and
        the full viz configuration so the Admin UI can render the editor
        without a second round-trip.
        """
        cfg = _load_viz_config(self.root)
        viz_pid_file = self.root / VIZ_PID_FILE
        mcp_pid_file = self.root / MCP_PID_FILE
        viz_pid_val = _read_pid(viz_pid_file)
        mcp_pid_val = _read_pid(mcp_pid_file)
        # Issue #1790: the listening socket is the source of truth; a PID
        # file can be missing (foreground start) or stale (PID reuse).
        viz_listening = _probe_port_listening("127.0.0.1", cfg["viz_port"])
        mcp_listening = _probe_port_listening("127.0.0.1", cfg["mcp_port"])
        return {
            "viz": {
                "running": viz_listening,
                "reason":  _status_reason(
                    viz_pid_file, viz_pid_val, viz_listening, _VIZ_PROC_NAMES),
                "pid":     viz_pid_val,
                "port":    cfg["viz_port"],
                "url":     f"http://localhost:{cfg['viz_port']}/",
                "log":     VIZ_LOG_FILE,
            },
            "mcp": {
                "running": mcp_listening,
                "reason":  _status_reason(
                    mcp_pid_file, mcp_pid_val, mcp_listening, _VIZ_PROC_NAMES),
                "pid":     mcp_pid_val,
                "port":    cfg["mcp_port"],
                "url":     f"http://127.0.0.1:{cfg['mcp_port']}/sse",
                "log":     MCP_LOG_FILE,
            },
            "config": {
                "enabled":             cfg["enabled"],
                "mode":                cfg["mode"],
                "event_log":           cfg["event_log"],
                "server_port":         cfg["viz_port"],
                "server_timeout_sec":  cfg["viz_timeout"],
                "mcp_port":            cfg["mcp_port"],
                "retention_days":      cfg["retention_days"],
                "session_timeout_min": cfg["session_timeout_min"],
            },
        }


# --------------------------------------------------------------------------- #
# Exceptions                                                                  #
# --------------------------------------------------------------------------- #


class SecurityError(Exception):
    """Raised when a write/read attempt fails security validation."""


class AuthError(Exception):
    """Raised when token authentication fails. Mapped to HTTP 401."""


class PayloadTooLargeError(Exception):
    """Raised when a request body exceeds ``MAX_BODY_SIZE``. Mapped to HTTP 413."""


class SaveRejectedError(ValueError):
    """A refused config save with its own HTTP status and JSON body (IC-16).

    ``ValueError`` on purpose: callers that only know rejected values (the fleet
    handler) treat it like any other invalid config.
    """

    def __init__(self, status: int, error: str, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.status = status
        self.payload = {"error": error, "detail": detail, **extra}


def _verify_token(provided: str | None, expected: str | None) -> bool:
    """Constant-time token comparison using hmac.compare_digest."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(
        provided.encode("utf-8"),
        expected.encode("utf-8"),
    )


def _require_network_token(resolved: str | None) -> str:
    """Return the operator-supplied token for a network-mode start.

    Issue #896 introduced a generated network token that the start banner
    printed together with ``?token=`` deep links. That printed token leaked
    into shell history, terminal scrollback and log captures (audit #1593).
    The token is therefore never generated, never printed and never embedded
    in a URL any more: it only lives in this process and in the browser's JS
    memory after the operator pasted it into the login overlay.

    Consequence: network mode requires an explicit token (``--admin-token``,
    ``ADMIN_UI_TOKEN``, ``admin-ui.token`` or ``admin-ui.token-file``); a
    silently generated token could not reach the operator at all.
    """
    if resolved:
        return resolved
    raise ValueError(
        "network mode requires an explicit admin token: pass --admin-token, "
        "set ADMIN_UI_TOKEN, or configure admin-ui.token / admin-ui.token-file. "
        "The server never generates or prints a token."
    )


def _redact_secret(text: str, secret: str | None) -> str:
    """Replace *secret* with ``***`` in *text* (defence in depth).

    Nothing in the server is supposed to write the token anywhere but process
    memory. This helper guards the one place where foreign text is echoed back
    to the console: the child log tail printed after a failed start. If the
    child log ever contains the token (bug, crash dump, debug print), the
    parent must not repeat it.
    """
    if not text or not secret:
        return text
    return text.replace(secret, "***")


def _resolve_admin_token(
    cli_token: str | None,
    config_token: str | None,
    config_token_file: str | None,
    env_var_name: str = "ADMIN_UI_TOKEN",
) -> str | None:
    """Resolve the admin token from multiple sources. Priority: CLI > env > config > file."""
    if cli_token:
        return cli_token
    env_token = os.environ.get(env_var_name)
    if env_token:
        return env_token
    if config_token:
        return config_token
    if config_token_file:
        try:
            return Path(config_token_file).read_text().strip()
        except (OSError, UnicodeError) as exc:
            # Fail closed: do not silently pretend a token was configured.
            # Non-loopback and network mode then refuse to start
            # (see AdminServer.__init__); loopback-only mode stays local.
            logger.warning(
                "admin-ui token-file %r could not be read (%s); ignoring it",
                config_token_file,
                exc,
            )
    return None


class AuthService:
    """Stateless token- and origin-verification for the admin HTTP endpoints.

    Extracted from :class:`AdminRequestHandler` (issue #572). Holds the pure
    authentication/authorization logic: it receives the already-extracted
    request fields plus the configured expectations, raises :class:`AuthError`
    / :class:`SecurityError` on failure and returns ``None`` on success. The
    handler keeps thin ``_check_token`` / ``_check_origin`` wrappers that feed
    it the per-request headers and the class-level server configuration, so the
    HTTP layer stays free of auth business logic.
    """

    @staticmethod
    def check_token(
        *,
        expected: str | None,
        auth_header: str,
    ) -> None:
        """Verify the admin token when token auth is configured.

        Accepts the token from ``Authorization: Bearer <token>`` **only**.
        There is no query-parameter path any more (audit #1593, decision 2):
        query strings leak into proxy access logs, browser history and
        ``Referer`` headers, so a token must never appear in a URL — not even
        on the read-only SSE route, whose client now sends the header through
        a fetch-based stream reader. When ``expected`` is ``None`` no token is
        configured (loopback-only mode) and the check is a no-op.

        Raises :class:`AuthError` on mismatch or a missing token.
        """
        if expected is None:
            return  # No token configured → no check needed (loopback-only mode)

        scheme, _, provided = auth_header.partition(" ")
        if scheme.lower() == "bearer" and _verify_token(provided, expected):
            return

        raise AuthError("invalid or missing admin token")

    @staticmethod
    def check_origin(
        *,
        origin: str | None,
        host: str,
        allowed_hosts: Iterable[str],
        bind_host: str,
        bind_port: int,
    ) -> None:
        """Reject mutating requests whose Origin/Host is not allow-listed.

        Contract (issue #588):

        - ``origin`` **present** (including the empty string): must equal one of
          ``http://<allowed-host>:<bind-port>`` exactly; an empty string is
          *present but invalid* and therefore rejected.
        - ``origin`` **absent** (``None``): only the Host header is checked —
          curl/wget and other non-browser CLI clients omit Origin and must stay
          usable for local admin scripting.
        - In both cases ``host`` must equal ``<allowed-host>:<bind-port>`` or the
          actual ``<bind-host>:<bind-port>``. A missing/malformed Host header is
          rejected.

        Raises :class:`SecurityError` on any mismatch. The decision itself
        lives in :func:`lib.http_origin.check_origin_host`; this wrapper keeps
        the historic message wording (including ``!r`` quoting of the rejected
        value) so existing consumers and tests stay stable.
        """
        try:
            check_origin_host(
                origin=origin,
                host=host,
                allowed_hosts=list(allowed_hosts),
                bind_host=bind_host,
                bind_port=bind_port,
                wildcard_hosts=WILDCARD_HOSTS,
            )
        except OriginRejected as exc:
            if exc.reason == "origin-not-allowed":
                raise SecurityError(
                    f"origin not allowed: {exc.detail!r} -- to use the admin UI from this "
                    "address, start the server with --allowed-hosts <host> or add it to "
                    "admin-ui.allowed-hosts in .meta-config/project.yaml"
                ) from None
            raise SecurityError(
                f"host header not allowed: {exc.detail!r} -- to use the admin UI from this "
                "address, start the server with --allowed-hosts <host> or add it to "
                "admin-ui.allowed-hosts in .meta-config/project.yaml; "
                "include loopback names if needed"
            ) from None


def _warn_if_world_readable(path: Path) -> None:
    """Print a stderr warning if ``path`` is readable by group or other.

    ``.meta-config/project.yaml`` can hold a plaintext admin token
    (``admin-ui.token``); with a typical ``022`` umask a freshly created file
    is world-readable, letting any other local user read the token (issue
    #589). Best-effort / non-fatal: startup must not break on platforms or
    filesystems without POSIX permission bits.
    """
    if not path.exists():
        return
    try:
        mode = path.stat().st_mode
    except OSError:
        return
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(
            f"  !  WARNING: {path} is readable by group/other users "
            f"(mode {oct(mode & 0o777)}). It may contain a plaintext admin "
            f"token — run: chmod 600 {path}",
            file=sys.stderr,
        )


# --------------------------------------------------------------------------- #
# Mode detection                                                              #
# --------------------------------------------------------------------------- #


def detect_mode(root: Path) -> str:
    """Return ``"super_admin"`` if ``agents/1-generic/`` exists, otherwise
    ``"project_admin"``.

    The presence of the generic agent templates is the canonical marker of the
    agent-meta framework repository itself. A target project never carries
    these files (it consumes them through the submodule).
    """
    return "super_admin" if (root / "agents" / "1-generic").is_dir() else "project_admin"


def _label_transport():
    """Production transport for the label preview (tests monkeypatch this).

    The same ``UrllibTransport`` the ``--labels`` CLI uses, so transport
    hardening (H-1…H-7) applies identically to the Admin UI preview.
    """
    from lib.issue_adapters import UrllibTransport

    return UrllibTransport()


# --------------------------------------------------------------------------- #
# Config manager                                                              #
# --------------------------------------------------------------------------- #


# C26 / #1592: project.yaml writes are read-modify-write cycles executed by the
# ThreadingHTTPServer, so concurrent requests can interleave and lose updates.
# Every writer in this process holds this lock from the read to the write
# (#1860); never nest it. A sync.py subprocess is outside of it.
_PROJECT_CONFIG_WRITE_LOCK = threading.Lock()

# Write routes that check ``base_hash`` (#1856); all others answer HTTP 400.
_BASE_HASH_PATHS = frozenset({
    "/api/config/project", "/api/config/project/section", "/api/config/role-defaults",
    "/api/submodule-protection", "/api/model-source", "/api/model-source/batch",
    "/api/model-sources", "/api/model-inherit", "/api/config-audit/apply",
    "/api/pipelines", "/api/reflection-pairs"})
_BASE_HASH_PREFIXES = ("/api/pipelines/", "/api/reflection-pairs/", "/api/environments/")

# Same for role-defaults.yaml. A framework save also looks for users in
# project.yaml, so it takes both locks: always this one first.
_ROLE_DEFAULTS_WRITE_LOCK = threading.Lock()


def _tmp_sibling(path: Path) -> Path:
    """Unique temp path next to *path*: concurrent writers must not collide."""
    return path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")


def _write_tmp(tmp_path: Path, text: str, *, newline: str | None,
               private: bool = False) -> None:
    """Write *text* to *tmp_path*, owner-only from the first byte when *private*.

    Issue #1593: a ``PROJECT_FILES`` config (``.meta-config/*.yaml``) can carry
    plaintext secrets (``admin-ui.token``, MCP/external-tool credentials). The
    historical sequence — create with umask permissions, write, ``os.replace``,
    then ``chmod 0o600`` — left the secrets readable by group/other for the
    whole write, and the final ``chmod`` came *after* the target was already
    swapped in. ``os.open(..., 0o600)`` applies the mode at creation time and
    ``os.fchmod`` defeats a permissive umask, so the ``os.replace`` that follows
    already moves an owner-only file into place: there is no window, and no
    permissions are ever widened.

    ``newline=None`` keeps the platform newline translation of a plain
    ``open()`` (full-dump path); ``newline=""`` writes bytes verbatim (segment
    patch, CRLF preserved).
    """
    flags = (os.O_WRONLY | os.O_CREAT | os.O_TRUNC
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    fd = os.open(str(tmp_path), flags, 0o600 if private else 0o666)
    try:
        if private:
            try:
                os.fchmod(fd, 0o600)
            except (AttributeError, OSError):
                # Platforms without fchmod do not get here (os.open already
                # applied 0o600), but a monkeypatched/partial os module or a
                # filesystem that rejects fchmod must not lose the write:
                # same contract as ConfigManager._backup (best-effort narrowing).
                pass
        handle = os.fdopen(fd, "w", encoding="utf-8", newline=newline)
        fd = -1  # the file object owns the descriptor from here on
        with handle:
            handle.write(text)
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:  # pragma: no cover - close never fails here
                pass
        raise


class ConfigManager:
    """Read/write YAML configuration files with backup + atomic write.

    All filesystem access is mediated by :py:meth:`resolve_path`, which is the
    only place that maps logical keys to actual paths. Unknown keys raise a
    :class:`SecurityError` — there is no fallback to user-supplied paths.
    """

    def __init__(self, root: Path, mode: str) -> None:
        self.root = root.resolve()
        self.mode = mode

    # ------------------------------------------------------------------ #
    # Path resolution                                                    #
    # ------------------------------------------------------------------ #

    def _allowed_keys(self) -> dict[str, str]:
        # Always allow reading both so project_admin mode can view framework defaults
        return {**PROJECT_FILES, **SUPER_ADMIN_FILES}

    @staticmethod
    def _is_relative_to(path: Path, base: Path) -> bool:
        """True if ``path`` lives under ``base`` (no ``None`` sentinel)."""
        try:
            path.relative_to(base)
        except ValueError:
            return False
        return True

    def resolve_path(self, key: str) -> Path:
        """Translate a logical config key (e.g. ``role-defaults``) to its
        absolute path on disk.

        Supports both layouts for super-admin files:
          * ``<root>/config/...``           — top-level checkout of agent-meta
          * ``<root>/.agent-meta/config/...`` — agent-meta as a submodule

        If a file already exists in the submodule layout, that path is
        returned to keep edits consistent with the rest of the code base
        (``_build_agent_hierarchy``, ``_find_schema_path``). Otherwise the
        primary path is returned (the file may not exist yet).

        Issue #1095: ``.agent-meta`` is frequently a symlink to a framework
        checkout, so the fallback target resolves outside ``root``. Only the
        framework link's ``config/`` subtree is allowed to escape; the
        containment check keeps blocking everything else (including a
        framework ``config`` that is itself a symlink pointing elsewhere).
        Writes through the framework symlink are rejected in :py:meth:`write`.

        Deliberately mode-agnostic: ``_allowed_keys()`` always returns both
        ``PROJECT_FILES`` and ``SUPER_ADMIN_FILES`` so project_admin mode can
        still *view* framework defaults (e.g. ``role-defaults``). The write
        boundary for project_admin mode is enforced in :py:meth:`write`, not
        here -- resolving a path is not the same as being allowed to write it.

        Raises:
            SecurityError: if ``key`` is unknown, or the resolved path would
                escape ``root`` (path traversal protection). Does NOT raise
                for mode restrictions -- see :py:meth:`write`.
        """
        return self._resolve_path_with_flag(key)[0]

    def _resolve_path_with_flag(self, key: str) -> tuple[Path, bool]:
        """Resolve ``key`` and report whether the framework fallback was used.

        ``write`` needs the flag: a fallback target can still live *inside*
        ``root`` (``.agent-meta`` symlinked to an in-root checkout), so
        containment alone is not enough to keep the vendored framework config
        read-only (D15, PR #1118 advisory 1).
        """
        if not isinstance(key, str) or not key:
            raise SecurityError("invalid config key")
        if any(sep in key for sep in ("/", "\\", "..")):
            raise SecurityError(f"path traversal attempt blocked: {key!r}")

        mapping = self._allowed_keys()
        rel = mapping.get(key)
        if rel is None:
            raise SecurityError(f"config key not in whitelist: {key!r}")

        primary = (self.root / rel).resolve()
        # Only super-admin config keys live under ``config/`` — fall back to the
        # submodule layout (``.agent-meta/config/``) if the primary path does
        # not exist there. Project-admin files (.meta-config/...) never get a
        # fallback (they are always at the project root).
        used_fallback = False
        if rel.startswith("config/") and not primary.exists():
            fallback = (self.root / ".agent-meta" / rel).resolve()
            if fallback.exists():
                target = fallback
                used_fallback = True
            else:
                target = primary
        else:
            target = primary

        # Ensure the resolved path stays within the project root. Issue #1095:
        # ``.agent-meta`` may be a symlink to a framework checkout, so the
        # fallback target resolves outside ``root``. That is allowed only for
        # the ``config/`` subtree of the framework link; ``config`` itself is
        # deliberately NOT resolved, so a framework ``config`` that is itself a
        # symlink pointing elsewhere stays blocked (containment unchanged).
        if not self._is_relative_to(target, self.root):
            fw_config = (self.root / ".agent-meta").resolve() / "config"
            if not (used_fallback and self._is_relative_to(target, fw_config)):
                raise SecurityError(f"resolved path escapes root: {target}")
        return target, used_fallback

    # ------------------------------------------------------------------ #
    # Read / write                                                       #
    # ------------------------------------------------------------------ #

    def read(self, key: str) -> dict:
        """Load and return a YAML file as a Python dict. Returns ``{}`` if the
        file does not exist (so the UI can render an empty form)."""
        path = self.resolve_path(key)
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = yaml_safe_load(fh)
        return data if data is not None else {}

    @staticmethod
    def render(key: str, data: Any, path: Path) -> tuple[str | None, str, bool]:
        """Return ``(text on disk, text to write, patched)`` for ``data``.

        The text on disk is only read for ``project``. Writes nothing.
        """
        # Preserve block-literal (`|`) style for multi-line string values so an
        # admin-UI write round-trips them intact, matching sync.py's own YAML
        # writes (issue #717) — plain yaml.dump() folds embedded newlines away.
        from lib.io import yaml_dump_preserving_multiline

        def _dump(payload: dict) -> str:
            return yaml_dump_preserving_multiline(
                yaml,
                payload,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )

        # issues #1074/#1092 (D14): prefer a top-level segment patch for
        # project.yaml so only the changed blocks are re-rendered — every
        # comment, blank line and unrelated byte survives an admin save.
        # ``None`` means the document cannot be patched safely (anchors,
        # multi-doc, tabs, self-check mismatch, …): fall back to the full dump
        # below, which is where the round-trip guard applies.
        original_text: str | None = None
        patched: str | None = None
        if key == "project" and path.exists():
            try:
                # ``newline=""`` keeps CRLF byte-for-byte; ``read_text`` would
                # normalise it to LF before the patcher ever sees it.
                with path.open("r", encoding="utf-8", newline="") as fh:
                    original_text = fh.read()
            except OSError:  # pragma: no cover - unreadable file, let dumps handle it
                original_text = None
            if original_text is not None and isinstance(data, dict):
                from lib.yaml_patch import patch_top_level

                patched = patch_top_level(original_text, data, _dump)

        return original_text, patched if patched is not None else _dump(data), patched is not None

    def write(self, key: str, data: Any, *, allow_lossy: bool = False,
              roundtrip_guard: bool = False) -> dict:
        """Write a Python object back as YAML using atomic replace + backup.

        Returns a status dict describing where the backup was stored.

        ``allow_lossy`` opts out of the round-trip guard for ``ai-providers``
        (issue #847); by default a save that would drop YAML comments or
        reorder mapping keys is aborted with :class:`YamlRoundTripLoss`
        (mapped to HTTP 400) so hand-authored comments are never silently
        destroyed.

        ``roundtrip_guard`` extends the abort-on-lossy-save guard to any key,
        independent of whether the segment patch applied (used by the fleet
        ``put-config`` handler, never set by the admin UI).
        """
        if self.mode != "super_admin" and key in SUPER_ADMIN_FILES and key not in PROJECT_FILES:
            raise SecurityError(f"Cannot write super-admin config '{key}' in project mode.")

        # Guard against corrupting a YAML config file with a scalar payload
        # (e.g. PUT /api/config/role-defaults with body "just a string").
        # A valid config document is always a mapping or a sequence.
        if not isinstance(data, (dict, list)):
            raise ValueError("Invalid payload type: expected object")  # noqa: TRY004
        path, used_fallback = self._resolve_path_with_flag(key)
        # Issue #1095 / D15: reading framework defaults through a symlinked
        # ``.agent-meta`` is fine, writing through it is not. The fallback flag
        # matters even when the target is INSIDE ``root`` (a symlink to an
        # in-root vendored checkout passes containment but must stay read-only
        # -- PR #1118 advisory 1). A path that escapes ``root`` is rejected for
        # the same reason.
        if used_fallback or not self._is_relative_to(path, self.root):
            raise SecurityError("framework symlink is read-only via Admin UI")
        path.parent.mkdir(parents=True, exist_ok=True)

        from lib.io import invalidate_yaml_cache

        original_text, new_text, patched = self.render(key, data, path)

        # issue #847 / D14: PyYAML cannot round-trip comments, so the guard
        # protects the full-dump FALLBACK only. A successfully patched
        # project.yaml keeps its comments by construction and must not be
        # rejected for a changed section. ai-providers keeps its historical
        # always-guarded behaviour (no segment patch is attempted for it).
        guarded_key = (key == "ai-providers" or roundtrip_guard
                       or (key == "project" and not patched))
        if guarded_key and path.exists():
            from lib.yaml_roundtrip import assert_roundtrip_preserved

            if original_text is None:
                original_text = path.read_text(encoding="utf-8")
            assert_roundtrip_preserved(
                original_text,
                new_text,
                context=f"config/{path.name}",
                allow_lossy=allow_lossy,
            )

        backup_info: str | None = None
        if path.exists():
            backup_info = self._backup(path)
            self._prune_backups(path)

        tmp_path = _tmp_sibling(path)
        # Issue #1593: PROJECT_FILES carry plaintext secrets, so the temp file
        # must be born owner-only -- a chmod after ``os.replace`` would leave a
        # readable window for the whole write (#589 kept that chmod as the
        # belt-and-braces sync of an already-private file).
        private_target = key in PROJECT_FILES
        try:
            # A patched document is written byte-for-byte (``newline=""``) so
            # its CRLF line endings and missing final newline survive; the full
            # dump keeps the historical platform-newline behaviour.
            _write_tmp(
                tmp_path,
                new_text,
                newline="" if patched else None,
                private=private_target,
            )
            os.replace(tmp_path, path)
            invalidate_yaml_cache(path)
        except Exception:
            # Never leave an orphaned .tmp behind if yaml.dump or os.replace
            # fails — that would surface as confusing diff noise on the next run.
            tmp_path.unlink(missing_ok=True)
            raise

        if private_target:
            # PROJECT_FILES (``.meta-config/*.yaml``) are per-instance runtime
            # config that can hold plaintext secrets (``admin-ui.token``,
            # MCP/external-tool credentials) — unlike SUPER_ADMIN_FILES
            # (``config/*.yaml``), which are framework templates meant to be
            # git-committed and shared. Restrict to owner-only (issue #589);
            # best-effort — not fatal on platforms/filesystems without POSIX
            # permission bits (e.g. some Windows/FAT mounts).
            try:
                os.chmod(path, 0o600)
            except OSError:  # pragma: no cover - platform-dependent
                pass

        return {
            "status": "saved",
            "key": key,
            "path": str(path.relative_to(self.root)),
            "backup": backup_info,
        }

    # ------------------------------------------------------------------ #
    # Backup helpers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _backup(path: Path) -> str:
        """Create a timestamped backup copy of ``path`` next to the original.

        Uses UTC (issue #589) — a naive local-time timestamp is ambiguous
        across instances/hosts in different timezones (which backup is
        newer? sorting by filename breaks if clocks/timezones drift), and
        silently shifts if the host timezone ever changes.
        """
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
        backup_path = path.with_suffix(path.suffix + f".bak.{stamp}")
        # Second-granular stamps collide on fast successive saves: never
        # overwrite an existing backup, pick the next free suffix instead.
        attempt = 1
        while backup_path.exists():
            backup_path = path.with_suffix(path.suffix + f".bak.{stamp}_{attempt}")
            attempt += 1
        data = path.read_bytes()
        # Backups may hold secrets: create 0600 up front (no looser window)
        # and fchmod so the result is independent of the process umask.
        # O_NOFOLLOW: never write through a symlink planted at the backup name.
        fd = os.open(
            backup_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            try:
                os.fchmod(fd, 0o600)
            except (AttributeError, OSError):  # pragma: no cover - platform-dependent
                pass  # best-effort; os.open(0o600) already caps the mode
            with os.fdopen(fd, "wb") as fh:
                fd = -1
                fh.write(data)
        except BaseException:
            if fd >= 0:
                os.close(fd)
            backup_path.unlink(missing_ok=True)  # never leave a partial backup
            raise
        return str(backup_path.name)

    @staticmethod
    def _prune_backups(path: Path) -> None:
        """Keep at most ``MAX_BACKUPS`` backup copies, deleting the oldest."""
        pattern = f"{path.name}.bak.*"
        backups: list[tuple[float, Path]] = []
        for candidate in path.parent.glob(pattern):
            try:
                backups.append((candidate.stat().st_mtime, candidate))
            except OSError:
                continue  # vanished/unreadable since glob: nothing to prune
        # ``backups[:-MAX_BACKUPS]`` is the oldest slice that exceeds the cap.
        # If ``len(backups) <= MAX_BACKUPS`` the slice is empty and the loop
        # is a no-op.
        for _, old in sorted(backups)[:-MAX_BACKUPS]:
            old.unlink(missing_ok=True)


# --------------------------------------------------------------------------- #
# Sync executor                                                               #
# --------------------------------------------------------------------------- #


def _project_config_path(root: Path) -> Path:
    """Return the fixed ``<root>/.meta-config/project.yaml`` path (never from input)."""
    return Path(root) / ".meta-config" / "project.yaml"


def _publish_create_only(tmp: Path, target: Path) -> None:
    """Atomically publish ``tmp`` as ``target``; raise FileExistsError if it exists.

    Prefers ``os.link`` (atomic, create-only). On filesystems without hard-link
    support (EPERM/ENOTSUP/EXDEV) falls back to ``O_CREAT|O_EXCL`` plus a byte copy.
    """
    try:
        os.link(str(tmp), str(target))
        return
    except FileExistsError:
        raise
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.ENOTSUP, errno.EXDEV):
            raise
    data = tmp.read_bytes()
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except BaseException:
        # C24 / #1592: a failed write leaves a truncated/empty target behind;
        # unlink it so create-only publication stays all-or-nothing.
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise


class SyncExecutor:
    """Run ``sync.py`` as a subprocess and capture its output.

    The executor is a per-instance singleton (``AdminRequestHandler`` is
    served by a threading HTTP server), so it also owns the instance-wide
    sync lock: two concurrent runs would write the same generated artefacts
    and corrupt each other's output. A second sync-starting request while a
    run is in flight is rejected with ``{"error": "sync_in_progress"}``
    (HTTP 409) instead of racing the first one.
    """

    #: Sidecar file that records metadata about the most recent sync run.
    STATUS_FILE = Path(".meta-viz") / "sync-status.json"

    #: Wall-clock ceiling of a single ``sync.py`` subprocess (``_run`` timeout).
    SYNC_TIMEOUT_SECONDS = 300
    #: Ceiling of the read-only ``--check`` behind :meth:`check` (measured ~8 s).
    CHECK_TIMEOUT_SECONDS = 120
    #: Extra slack on top of the subprocess timeout before a held lock is
    #: considered abandoned (hung thread, killed interpreter) and is taken over.
    SYNC_LOCK_GRACE_SECONDS = 30
    #: Age at which a still-held lock is treated as stale and reclaimed.
    SYNC_LOCK_STALE_SECONDS = SYNC_TIMEOUT_SECONDS + SYNC_LOCK_GRACE_SECONDS
    #: Machine-readable error returned to a caller that lost the race.
    SYNC_IN_PROGRESS_ERROR = "sync_in_progress"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        # Fallback to the submodule layout for target repos that embed
        # agent-meta under ``.agent-meta/``.
        self.sync_script = resolve_asset(self.root, "scripts", "sync.py")
        # Instance-wide sync lock. ``_lock_guard`` only protects the tiny
        # bookkeeping below (never the subprocess), ``_sync_started_at`` is the
        # monotonic timestamp of the run that currently holds the slot.
        self._lock_guard = threading.Lock()
        self._sync_started_at: float | None = None
        # Injectable clock so tests can simulate an aged (stale) lock.
        self._clock = time.monotonic

    # ------------------------------------------------------------------ #
    # Sync lock                                                          #
    # ------------------------------------------------------------------ #

    @property
    def sync_in_progress(self) -> bool:
        """True while a sync run holds the instance-wide slot."""
        with self._lock_guard:
            return self._sync_started_at is not None

    def lock_age_seconds(self) -> float | None:
        """Seconds the current lock has been held, or None when free."""
        with self._lock_guard:
            if self._sync_started_at is None:
                return None
            return max(0.0, self._clock() - self._sync_started_at)

    def _acquire_sync_lock(self) -> bool:
        """Claim the slot; False when another run legitimately holds it.

        A lock older than :attr:`SYNC_LOCK_STALE_SECONDS` is considered
        abandoned (the subprocess timeout plus grace has long passed, so no
        live run can still own it) and is taken over with a warning, otherwise
        a crashed run would block the UI until restart.
        """
        with self._lock_guard:
            now = self._clock()
            if self._sync_started_at is not None:
                age = now - self._sync_started_at
                if age < self.SYNC_LOCK_STALE_SECONDS:
                    return False
                logger.warning(
                    "sync lock stale after %.1fs (threshold %ss) — taking over",
                    age,
                    self.SYNC_LOCK_STALE_SECONDS,
                )
            self._sync_started_at = now
            return True

    def _release_sync_lock(self) -> None:
        """Release the slot; safe to call from a ``finally`` block."""
        with self._lock_guard:
            self._sync_started_at = None

    def _config_missing_result(self) -> dict | None:
        """Return a failure result when ``project.yaml`` is absent, else None.

        Guards plain sync runs so a not-yet-configured project never spawns
        ``sync.py`` (which would abort or hang without a config).
        """
        if _project_config_path(self.root).exists():
            return None
        return {"success": False, "output": "project.yaml missing", "returncode": -1}

    def _run(self, extra_args: list[str]) -> dict:
        """Run ``sync.py`` under the instance-wide lock (see class docstring).

        Every sync-starting entry point funnels through here, so the lock
        covers ``run``, ``dry_run``, ``init_run``, ``cleanup_preview``,
        ``render_standalone`` and ``--update-models`` alike. The slot is
        released on success, failure, non-zero exit, timeout and exception —
        the ``finally`` below is the single release point.
        """
        if not self.sync_script.exists():
            return {
                "success": False,
                "output": f"sync.py not found at {self.sync_script}",
                "returncode": -1,
            }
        if not self._acquire_sync_lock():
            return {
                "success": False,
                "error": self.SYNC_IN_PROGRESS_ERROR,
                "output": "another sync run is already in progress",
                "returncode": -1,
            }
        try:
            result = self._run_locked(extra_args)
            self._record_run(result)
            return result
        finally:
            self._release_sync_lock()

    def check(self) -> dict:
        """Report whether the generated files match the config (``--check``).

        ``in_sync`` is None whenever that cannot be answered, with ``reason``
        ``config_missing``, ``not_generated``, ``timeout`` or ``check_failed``.
        Runs under the sync lock but never calls :meth:`_record_run`.
        """
        missing = self._config_missing_result()
        if missing is not None:
            return {"in_sync": None, "reason": "config_missing", "output": missing["output"]}
        if not self._acquire_sync_lock():
            return {"error": self.SYNC_IN_PROGRESS_ERROR,
                    "output": "another sync run is already in progress"}
        try:
            if self._orchestrator_missing():
                return {"in_sync": None, "reason": "not_generated", "output": ""}
            result = self._run_locked(["--check"], timeout=self.CHECK_TIMEOUT_SECONDS)
        finally:
            self._release_sync_lock()
        output = result.get("output", "")
        if result["returncode"] == 0:
            in_sync, reason = True, None
        elif result["returncode"] == 1 and re.search(r"\d+ file\(s\) out of sync", output):
            in_sync, reason = False, None
        else:
            in_sync, reason = None, "timeout" if result.get("timed_out") else "check_failed"
        return {"in_sync": in_sync, "reason": reason, "output": output}

    def _orchestrator_missing(self) -> bool:
        """True when an active provider's orchestrator file does not exist.

        ``--check`` does not count an absent gitignored target as drift, so it
        cannot answer "never synced" itself. A config that cannot be loaded is
        left to the ``--check`` run, which reports the real error.
        """
        try:
            from lib.active_set import compute_active_set, role_emitted_for_provider
            from lib.config import load_effective_config
            from lib.frontmatter import target_filename
            from lib.project_roles import load_project_roles
            from lib.providers import load_providers_config, resolve_providers
            from lib.roles import build_role_map
            from lib.sync_pipeline import resolve_discovery_paths

            framework = self.sync_script.parent.parent
            config = load_effective_config(_project_config_path(self.root))
            providers = load_providers_config(framework, config)
            active = compute_active_set(config, framework, self.root, warn_sink=[])
            role_map = build_role_map(framework, project_roles=load_project_roles(self.root))
            for provider in resolve_providers(config, providers):
                if not role_emitted_for_provider("orchestrator", active, config, provider):
                    continue
                paths = resolve_discovery_paths(providers[provider])
                name = target_filename(
                    "orchestrator", role_map, ext=paths.get("agent_ext", ".md"))
                agents_dir = paths.get("agents_dir")
                if name and agents_dir and not (self.root / agents_dir / name).exists():
                    return True
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - config errors exit
            logger.warning("sync state: orchestrator pre-check skipped: %s", exc)
        return False

    def _run_locked(self, extra_args: list[str], timeout: int | None = None) -> dict:
        """Spawn ``sync.py``; caller must hold the sync lock."""
        timeout = timeout or self.SYNC_TIMEOUT_SECONDS
        cmd = [sys.executable, str(self.sync_script), *extra_args]
        pin_error = _tmp_sink_error_class(self.root)
        try:
            proc = subprocess.run(  # noqa: PLW1510
                cmd,
                cwd=str(self.root),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                env=_tmp_sink_env(self.root),
            )
            output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            return {
                "success": proc.returncode == 0,
                "output": output,
                "returncode": proc.returncode,
                "command": " ".join(cmd),
            }
        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "output": f"sync.py timed out ({timeout}s)",
                "returncode": -1,
                "timed_out": True,
            }
        except pin_error as exc:
            return {
                "success": False,
                "output": f"tmp-sink pin unavailable: {exc}",
                "returncode": -1,
            }
        except Exception as exc:  # pragma: no cover  # noqa: BLE001
            return {"success": False, "output": f"sync.py failed: {exc}", "returncode": -1}

    @staticmethod
    def _extract_summary(output: str) -> str | None:
        """Return the sync SUMMARY line (e.g. ``61 action(s) | 89 skipped | ...``)."""
        for line in output.splitlines():
            stripped = line.strip()
            if "action(s)" in stripped and "skipped" in stripped:
                return stripped
        return None

    def _record_run(self, result: dict) -> None:
        """Persist run metadata to ``.meta-viz/sync-status.json``."""
        status_path = self.root / self.STATUS_FILE
        payload = {
            "last_run_timestamp": datetime.now(timezone.utc).isoformat(),
            "last_run_exit_code": result.get("returncode"),
            "last_run_summary": self._extract_summary(result.get("output", "")),
        }
        try:
            status_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = _tmp_sibling(status_path)
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp_path, status_path)
        except OSError:
            pass  # status persistence is best-effort

    def dry_run(self) -> dict:
        """Execute ``sync.py --validate``. The flag is used because ``--dry-run``
        in agent-meta still touches some artefacts; ``--validate`` is a pure
        read-only check that returns a diff-like report."""
        missing = self._config_missing_result()
        if missing is not None:
            return missing
        return self._run(["--validate"])

    def run(self) -> dict:
        """Execute a real ``sync.py`` run (no extra flags)."""
        missing = self._config_missing_result()
        if missing is not None:
            return missing
        return self._run([])

    def init_run(self) -> dict:
        """Execute ``sync.py --init`` against the fixed project.yaml path.

        Only fixed arguments reach argv (no form data). Not blocked by the
        missing-config guard: the caller (``/api/setup/init-sync``) checks
        existence itself.
        """
        return self._run(["--config", str(_project_config_path(self.root)), "--init"])

    def cleanup_preview(self) -> dict:
        """Run ``sync.py --cleanup-preview`` and parse its single JSON object.

        The CLI mode is a planning-only, side-effect-free traversal (IC-06):
        it writes no index, unlinks nothing and creates no backup. The single
        JSON object on stdout is flattened across providers so callers receive
        one ``stale``/``foreign`` list whose entries each carry their
        ``provider`` (IC-07). On subprocess failure or unparseable stdout the
        method returns ``{"success": False, "error": "sync_preview_failed",
        "output": "..."}``.
        """
        if self._config_missing_result() is not None:
            return {
                "success": False,
                "error": "sync_preview_failed",
                "output": "project.yaml missing",
            }
        result = self._run(["--cleanup-preview"])
        output = result.get("output", "") or ""
        if result.get("error") == self.SYNC_IN_PROGRESS_ERROR:
            # Preserve the 409 mapping: a lost lock race is not a preview defect.
            return result
        if not result.get("success"):
            return {
                "success": False,
                "error": "sync_preview_failed",
                "output": output,
            }
        try:
            payload, _end = json.JSONDecoder().raw_decode(output.lstrip())
        except (ValueError, TypeError):
            return {
                "success": False,
                "error": "sync_preview_failed",
                "output": output,
            }
        if not isinstance(payload, dict) or not isinstance(
            payload.get("providers"), list
        ):
            return {
                "success": False,
                "error": "sync_preview_failed",
                "output": output,
            }
        stale: list = []
        foreign: list = []
        backups: list = []
        for provider_entry in payload.get("providers", []):
            if not isinstance(provider_entry, dict):
                continue
            provider = provider_entry.get("provider")
            for item in provider_entry.get("stale") or []:
                if isinstance(item, dict):
                    stale.append({"provider": provider, **item})
            for item in provider_entry.get("foreign") or []:
                if isinstance(item, dict):
                    foreign.append({"provider": provider, **item})
            raw_backups = provider_entry.get("backups_to_prune")
            if raw_backups is None:
                continue
            # ``backups_to_prune`` is a list of path strings (see
            # ``sync._preview_backups_to_prune``). The payload is parsed from
            # subprocess stdout, so its shape is validated here instead of
            # being merged blindly: a scalar/dict body would otherwise land in
            # the merged list and be rendered/handled as a path (issue #1593/S4).
            if not isinstance(raw_backups, list):
                return {
                    "success": False,
                    "error": "sync_preview_failed",
                    "output": output,
                    "detail": "backups_to_prune must be a list",
                }
            for backup_entry in raw_backups:
                if not isinstance(backup_entry, str) or not backup_entry.strip():
                    return {
                        "success": False,
                        "error": "sync_preview_failed",
                        "output": output,
                        "detail": "backups_to_prune entries must be non-empty path strings",
                    }
                backups.append(backup_entry)
                if len(backups) > MAX_PREVIEW_BACKUP_ENTRIES:
                    return {
                        "success": False,
                        "error": "sync_preview_failed",
                        "output": output,
                        "detail": (
                            "backups_to_prune exceeds "
                            f"{MAX_PREVIEW_BACKUP_ENTRIES} entries"
                        ),
                    }
        return {
            "success": True,
            "stale": stale,
            "foreign": foreign,
            "backups_to_prune": backups,
            "fingerprint": payload.get("fingerprint", ""),
        }

    def render_standalone(self) -> dict:
        """Execute ``sync.py --render-standalone``: regenerate the fully
        self-contained, English-only agent personas under ``standalone/``
        that don't require a Python install to use."""
        return self._run(["--render-standalone"])

    def status(self) -> dict:
        """Return current sync status for the admin UI.

        Combines persisted run metadata (``.meta-viz/sync-status.json``) with
        live filesystem checks for context hashes and pending tasks.
        """
        status = {
            "last_run_timestamp": None,
            "last_run_exit_code": None,
            "last_run_summary": None,
            "context_hashes_present": (
                self.root / ".meta-config" / "context-hashes.json"
            ).exists(),
            "pending_tasks_present": self._has_pending_tasks(),
        }
        status_path = self.root / self.STATUS_FILE
        if status_path.exists():
            try:
                saved = json.loads(status_path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    for key in ("last_run_timestamp", "last_run_exit_code", "last_run_summary"):
                        status[key] = saved.get(key)
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                pass
        return status

    def _has_pending_tasks(self) -> bool:
        """True if ``.claude/pending-tasks.md`` exists with at least one open item."""
        pending = self.root / ".claude" / "pending-tasks.md"
        if not pending.exists():
            return False
        try:
            return any(
                line.lstrip().startswith("- [ ]")
                for line in pending.read_text(encoding="utf-8").splitlines()
            )
        except (OSError, UnicodeDecodeError):
            return False


# --------------------------------------------------------------------------- #
# Config watcher                                                              #
# --------------------------------------------------------------------------- #


class ConfigWatcher(threading.Thread):
    """Polls configuration files for changes and appends events to
    ``.meta-viz/events.jsonl`` so the live dashboard can react.

    Pure polling is used to remain dependency-free (no ``watchdog``).
    """

    daemon = True

    def __init__(self, root: Path, interval: float = 2.0) -> None:
        super().__init__(name="ConfigWatcher")
        self.root = root.resolve()
        self.interval = interval
        self._stop_event = threading.Event()
        self._mtimes: dict[Path, float] = {}
        self._events_path = self.root / ".meta-viz" / "events.jsonl"
        self._subscribers: list[queue.Queue] = []
        self._subscribers_lock = threading.Lock()

    def stop(self) -> None:
        self._stop_event.set()

    def subscribe(self) -> queue.Queue:
        """Register a listener for config change events.

        Returns a fresh :class:`queue.Queue`. Emitted event dicts are pushed to
        every registered queue; consumers call ``get(timeout=...)`` and catch
        :class:`queue.Empty` for heartbeats. The SSE handler owns one queue per
        open connection.
        """
        q: queue.Queue = queue.Queue(maxsize=SSE_QUEUE_MAXSIZE)
        with self._subscribers_lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        """Remove a previously registered listener queue."""
        with self._subscribers_lock:
            try:
                self._subscribers.remove(q)
            except ValueError:
                pass

    def _tracked_files(self) -> Iterable[Path]:
        for rel in {**PROJECT_FILES, **SUPER_ADMIN_FILES}.values():
            path = self.root / rel
            if path.exists():
                yield path

    def run(self) -> None:
        # Initial snapshot — do not fire events for already-present files.
        for path in self._tracked_files():
            try:
                self._mtimes[path] = path.stat().st_mtime
            except OSError:
                continue

        while not self._stop_event.is_set():
            for path in self._tracked_files():
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue
                prev = self._mtimes.get(path)
                if prev is None:
                    self._mtimes[path] = mtime
                    self._emit("config-created", path)
                elif mtime > prev:
                    self._mtimes[path] = mtime
                    self._emit("config-modified", path)
            self._stop_event.wait(self.interval)

    def _emit(self, event_type: str, path: Path) -> None:
        try:
            rel_path = str(path.relative_to(self.root))
        except ValueError:
            rel_path = str(path)
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": "config_change",
            "agent": "admin-server",
            "payload": {"type": event_type, "path": rel_path},
        }
        append_event(self.root, entry)
        # Fan out to live SSE subscribers regardless of file-write success.
        with self._subscribers_lock:
            subscribers = list(self._subscribers)
        for q in subscribers:
            try:
                q.put_nowait(entry)
            except queue.Full:
                # Slow consumer: drop the oldest queued event to keep memory
                # bounded and deliver the newest event instead.
                try:
                    q.get_nowait()
                    q.put_nowait(entry)
                except (queue.Empty, queue.Full):
                    pass


# --------------------------------------------------------------------------- #
# Request handler                                                             #
# --------------------------------------------------------------------------- #


def _generic_error_response(
    exc: Exception, error_code: str = "ERR_INTERNAL"
) -> tuple[int, dict[str, str]]:
    """Log ``exc`` with full server-side detail and return a generic,
    client-safe ``(status, body)`` pair.

    Raw exception text (absolute file paths, internal variable/function names,
    library-internal details) must never reach an HTTP client — it helps an
    attacker map the server's filesystem and architecture (issue #581). The
    stable ``error_code`` lets client-side handling distinguish failure modes
    without any leaked detail. Shared by :meth:`AdminRequestHandler._handle_error`
    and the extracted service classes (issue #572).
    """
    logger.error("%s: %s", error_code, exc, exc_info=True)
    return 500, {"error": error_code, "message": "Internal server error"}


# --------------------------------------------------------------------------- #
# Model catalog serialization (#1609, IC-3)                                   #
# --------------------------------------------------------------------------- #


def _utc_now_iso() -> str:
    """UTC ISO-8601 timestamp for catalog envelopes (``generated_at``/``refreshed_at``)."""
    return datetime.now(timezone.utc).isoformat()


class _UnknownProviderError(ValueError):
    """Unknown provider name — mapped to ``400`` (IC-3).

    Raised for an unknown ``?provider=`` filter and for an unknown/malformed
    provider name in a deactivate/activate request (finding S27). A dedicated
    type keeps the 400 mapping drift-proof: no string matching on the message,
    and an unrelated ``ValueError`` can never be masked as a client error.
    """


class _ProjectConfigMissingError(RuntimeError):
    """``project.yaml`` is missing or not a mapping.

    Server-side state problem, not a bad request: mapped to ``500`` with the
    stable ``project_config_missing`` code instead of a ``200`` body carrying
    ``{"error": ...}`` (issue #1593 U-review finding s11).
    """


def _provider_selection(body: dict) -> list:
    """Return the request's ``providers`` array, or raise for a non-array (S27).

    An absent key or ``[]`` keeps the documented "all registered providers"
    contract of both admin routes. Anything else that is not a JSON array is a
    malformed request, never an implicit "all": coercing it to ``[]`` used to
    deactivate/activate *every* provider and answer HTTP 200
    (``{"providers": "Claude"}``, ``{"providers": {"x": 1}}``,
    ``{"providers": 5}``, ``{"providers": null}``).
    """
    providers = body.get("providers", [])
    if not isinstance(providers, list):
        raise _UnknownProviderError(
            "'providers' must be a JSON array of provider names, "
            f"got {type(providers).__name__}"
        )
    return providers


def _catalog_dict(catalog: Any) -> dict[str, Any]:
    """Serialize a ``ProviderCatalog`` into the AC1 wire shape (snake_case).

    ``dataclasses.asdict`` recurses into ``CatalogEntry``/``SourceStatus``, so
    every nested field keeps its snake_case name and no hand-maintained field
    list can drift from the provider-agnostic catalog core.
    """
    from dataclasses import asdict

    return asdict(catalog)


#: Fields of a refresh row (IC-3); ``models`` is replaced by ``count``.
_CATALOG_REFRESH_FIELDS = (
    "provider",
    "source",
    "sources",
    "fetched_at",
    "stale",
    "static_only",
    "catalog_version",
    "error",
)


def _catalog_refresh_row(catalog: Any) -> dict[str, Any]:
    """Serialize one refreshed ``ProviderCatalog`` (IC-3 refresh response).

    ``error`` is always present (``null`` on success) so the refresh rows and
    the AC1 rows expose one shape for the same field (F10).
    """
    full = _catalog_dict(catalog)
    row = {field: full.get(field) for field in _CATALOG_REFRESH_FIELDS}
    row["count"] = len(full.get("models") or [])
    return row


class ServiceContext:
    """Live view onto the shared collaborators an :class:`AdminRequestHandler`
    exposes, handed to the extracted service classes (issue #572).

    Attributes are read off the handler **class** on every access, so the
    established unit-test seam — reassigning ``AdminRequestHandler.root`` /
    ``.config_manager`` on a handler built via ``__new__`` — is always
    reflected. This keeps the domain services free of any direct back-reference
    into the HTTP handler for framework state.
    """

    def __init__(self, handler_cls: type, handler: AdminRequestHandler | None = None) -> None:
        self._handler_cls = handler_cls
        self._handler = handler

    @property
    def handler(self) -> AdminRequestHandler | None:
        """The live handler instance, when a service was built for one request.

        Services route calls to methods that unit tests monkeypatch on the
        handler *instance* (notably ``_load_models_dev_data``, the models.dev
        cache/network seam) through this reference so those mocks still take
        effect after the logic moved into a service (issue #572)."""
        return self._handler

    @property
    def handler_cls(self) -> type:
        """The AdminRequestHandler class itself — used by :class:`ModelsService`
        as the store for its process-wide models.dev cache (the attributes the
        unit tests seed and reset directly)."""
        return self._handler_cls

    @property
    def root(self) -> Path:
        return self._handler_cls.root

    @property
    def config_manager(self) -> ConfigManager:
        return self._handler_cls.config_manager

    @property
    def mode(self) -> str:
        return self._handler_cls.mode

    @property
    def version(self) -> str:
        return self._handler_cls.version

    def agent_meta_root(self) -> Path:
        """Resolve the agent-meta framework root for lib helpers.

        In super_admin mode the server root is the framework checkout; in
        project_admin mode the framework sources live under ``.agent-meta/``.
        """
        root = self.root
        if (root / "agents" / "1-generic").is_dir():
            return root
        submodule = root / ".agent-meta"
        if (submodule / "agents" / "1-generic").is_dir():
            return submodule
        return root

    def ensure_lib_on_path(self) -> None:
        """Ensure ``scripts/lib`` is on ``sys.path`` for framework imports."""
        lib = self.root / "scripts" / "lib"
        if str(lib) not in sys.path:
            sys.path.insert(0, str(lib))

    def role_defaults_path(self) -> Path:
        """Resolve ``config/role-defaults.yaml`` for either layout — shared by
        the template, pipeline and reflection services."""
        return resolve_asset(self.agent_meta_root(), "config", "role-defaults.yaml")


class AuditService:
    """Consistency checks, config audit, external-tool drift and provider
    (de)activation — the read-only/analysis business domain extracted from
    :class:`AdminRequestHandler` (issue #572).

    Methods return plain data (or raise) — the handler keeps thin wrappers that
    format the HTTP response. Internal failure branches reuse
    :func:`_generic_error_response` so no raw exception text leaks (issue #581).
    """

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx

    def run_consistency_check(self) -> dict:
        """Run the overall repository consistency check and return JSON."""
        # Layout-aware resolution (issue #587): in project_admin (submodule)
        # mode the script lives under ".agent-meta/scripts/", not the top-level
        # "scripts/" — use the same resolution every other asset lookup uses.
        check_script = resolve_asset(self._ctx.root, "scripts", "consistency-check.py")
        pin_error = _tmp_sink_error_class(self._ctx.root)
        try:
            r = subprocess.run(  # noqa: PLW1510
                [sys.executable, str(check_script), "--json"],
                cwd=str(self._ctx.root),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                env=_tmp_sink_env(self._ctx.root),
            )
            # consistency-check.py --json prints pure JSON to stdout regardless
            # of exit code.
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return {
                "error": "Failed to parse JSON output",
                "output": r.stdout,
                "findings": [],
                "summary": {"total": 0, "errors": 0, "warnings": 0},
            }
        except pin_error as exc:
            return {
                "error": f"tmp-sink pin unavailable: {exc}",
                "findings": [],
                "summary": {"total": 0, "errors": 0, "warnings": 0},
            }
        except Exception as exc:  # noqa: BLE001
            _, body = _generic_error_response(exc, "ERR_CONSISTENCY_CHECK")
            return {
                "error": body["error"],
                "findings": [],
                "summary": {"total": 0, "errors": 0, "warnings": 0},
            }

    def run_config_audit(self) -> dict:
        """Run the consistency audit over the current configuration."""
        self._ctx.ensure_lib_on_path()
        import dataclasses

        from lib.config_audit import audit_config
        project_config_path = self._ctx.root / ".meta-config" / "project.yaml"
        report = audit_config(self._ctx.agent_meta_root(), project_config_path)
        root_prefix = str(self._ctx.root).rstrip("/\\") + os.sep

        def _rel(issue: Any) -> dict:
            row = dataclasses.asdict(issue)
            for key, val in row.items():
                if isinstance(val, str) and root_prefix in val:
                    row[key] = val.replace(root_prefix, "")
            return row

        return {
            "has_issues": report.has_issues,
            "errors": [_rel(i) for i in report.errors],
            "warnings": [_rel(i) for i in report.warnings],
            "issues": [_rel(i) for i in report.issues],
        }

    def apply_config_audit(self) -> dict:
        """Apply safe fixes reported by the consistency audit."""
        self._ctx.ensure_lib_on_path()
        from lib.config_audit import apply_audit, audit_config
        project_config_path = self._ctx.root / ".meta-config" / "project.yaml"
        report = audit_config(self._ctx.agent_meta_root(), project_config_path)
        count = apply_audit(report, project_config_path)
        return {"fixed": count}

    def compute_injection_drift(self) -> dict:
        """Return undeclared external-tool artifacts per active provider."""
        project_root = self._ctx.root
        try:
            _ensure_scripts_on_path(project_root)
            from lib.external_tools import scan_injection_drift  # type: ignore[import]
            from lib.providers import load_providers_config  # type: ignore[import]

            # agent_meta_root, NOT project_root: in project_admin (submodule)
            # mode the framework's config/ai-providers.yaml and
            # config/plugin-catalog.yaml live under .agent-meta/, not
            # the project root — passing project_root there silently finds
            # nothing and produces false-positive "undeclared artifact"
            # findings for every legitimately registered tool/provider.
            agent_meta_root = self._ctx.agent_meta_root()
            project_config = self._ctx.config_manager.read("project")
            provider_config = load_providers_config(agent_meta_root)
            findings = scan_injection_drift(agent_meta_root, project_root, project_config, provider_config)
            return {"findings": findings}
        except Exception as exc:  # noqa: BLE001
            _, body = _generic_error_response(exc, "ERR_INJECTION_DRIFT")
            return body

    def deactivation_status(self) -> dict:
        """Return current provider deactivation status."""
        root = self._ctx.root
        try:
            _ensure_scripts_on_path(root)
            from lib.deactivation import get_deactivation_status  # type: ignore[import]
            from lib.providers import load_providers_config  # type: ignore[import]

            project_config = self._ctx.config_manager.read("project")
            provider_config = load_providers_config(root)
            return get_deactivation_status(root, project_config, provider_config)
        except Exception as exc:  # noqa: BLE001
            _, body = _generic_error_response(exc, "ERR_DEACTIVATION_STATUS")
            return body

    def test_plugin(self, plugin_id: str) -> dict:
        """Run the health check for one catalog plugin. Reuses the exact CLI
        implementation (lib.plugin_test.run_plugin_test) — no duplicate logic."""
        project_root = self._ctx.root
        try:
            _ensure_scripts_on_path(project_root)
            from lib.io import _load_yaml_or_json  # type: ignore[import]
            from lib.plugin_test import run_plugin_test  # type: ignore[import]
            from lib.plugins import load_plugin_catalog  # type: ignore[import]
            agent_meta_root = self._ctx.agent_meta_root()
            catalog = load_plugin_catalog(agent_meta_root=agent_meta_root, project_root=project_root)
            plugin_def = catalog.get(plugin_id)
            if not plugin_def:
                return {"status": "UNKNOWN", "message": f"'{plugin_id}' not in catalog", "latency_ms": 0}
            secrets, _ = _load_yaml_or_json(project_root / ".meta-config" / "secrets.local.yaml")
            return run_plugin_test(plugin_id, plugin_def, secrets=secrets or {})
        except Exception as exc:  # noqa: BLE001
            _, body = _generic_error_response(exc, "ERR_PLUGIN_TEST")
            return body

    def deactivate_providers(self, providers: list) -> dict:
        """Deactivate ``providers`` (zip + remove their directories) and return
        the result payload. Raises on failure — the caller formats the error.

        Unknown/malformed provider names raise
        :class:`_UnknownProviderError` (HTTP 400) *before* the first backup or
        removal: ``lib.deactivation`` validates strictly (finding S27), so a
        typo in a multi-name request leaves the project untouched.
        """
        root = self._ctx.root
        _ensure_scripts_on_path(root)
        from lib.deactivation import (  # type: ignore[import]
            UnknownProviderName,
            deactivate_providers,
            get_deactivation_status,
        )
        from lib.providers import load_providers_config  # type: ignore[import]

        project_config = self._ctx.config_manager.read("project")
        provider_config = load_providers_config(root)
        try:
            results = deactivate_providers(
                root, providers if providers else ["all"],
                provider_config, project_config, _NullDeactivationLog(), dry_run=False,
            )
        except UnknownProviderName as exc:
            raise _UnknownProviderError(str(exc)) from exc
        return {
            "success": True,
            "results": results,
            "status": get_deactivation_status(root, project_config, provider_config),
        }

    def activate_providers(self, providers: list) -> dict:
        """Activate ``providers`` (restore from backup zips) and return the
        result payload. Raises on failure — the caller formats the error.

        Unknown/malformed provider names raise
        :class:`_UnknownProviderError` (HTTP 400) before any restore (finding
        S27).
        """
        root = self._ctx.root
        _ensure_scripts_on_path(root)
        from lib.deactivation import (  # type: ignore[import]
            UnknownProviderName,
            activate_providers,
            get_deactivation_status,
        )
        from lib.providers import load_providers_config  # type: ignore[import]

        project_config = self._ctx.config_manager.read("project")
        provider_config = load_providers_config(root)
        try:
            results = activate_providers(
                root, providers,
                provider_config, project_config, _NullDeactivationLog(), dry_run=False,
            )
        except UnknownProviderName as exc:
            raise _UnknownProviderError(str(exc)) from exc
        return {
            "success": True,
            "results": results,
            "status": get_deactivation_status(root, project_config, provider_config),
        }


class _NullDeactivationLog:
    """Silent logger sink accepted by the ``lib.deactivation`` helpers.

    Must mirror every method the deactivation/backup path calls —
    ``info``/``warn``/``error`` *and* ``note`` (``SyncLog.note`` is the progress
    sink of ``create_backup``/``restore``; without it both admin routes raised
    ``AttributeError`` -> HTTP 500 on every valid request).
    """

    def info(self, *a: Any) -> None: ...
    def warn(self, *a: Any) -> None: ...
    def error(self, *a: Any) -> None: ...
    def note(self, *a: Any) -> None: ...


def _admin_collision_errors(root: Path, config: dict, model, active_set,
                            stock=None) -> list[str]:
    """ERROR findings of the ``admin`` collision surface (IC-9, AC-26)."""
    from lib.consistency import routing_collisions
    from lib.consistency.report import Severity

    return [finding.message for finding in routing_collisions.project_collision_findings(
        root, config, model, active_set, surface="admin", stock=stock)
        if finding.severity == Severity.ERROR]


def _project_collision_hints(root: Path, config: dict, model, active_set,
                             stock=None) -> list[dict]:
    """Collision hints of the project for model and preview (IC-9, IC-11).

    Scope, stock filter and severity come from ``routing_collisions`` — the
    same evaluation as the lint and the write guard.
    """
    from lib.consistency import routing_collisions as rc
    from lib.pipelines import effective_signal_pipelines

    return rc.collision_hints(
        model,
        effective_signal_pipelines(root, config, active_set),
        rc.project_collision_entries(config),
        stock=rc.framework_stock(root) if stock is None else stock,
        surface="admin",
    )


class RoutingService:
    """Read-only routing model + server-side preview (PR 5.4 / P27, E-27).

    Both entry points use the sync's own resolver (``resolve_routing_model``)
    and render pipeline (``build_variables``), so the preview is the same bytes
    sync.py would emit — no merge or renderer duplicate. All provider decisions
    are capability/config driven; there is no provider literal or
    ``if provider ==`` branch (provider-agnostic policy).
    """

    DRAFT_SECTIONS = ("routing-overrides", "routing-extensions", "quality-pipelines")
    _TOP_FIELDS = ("format", "detail-file")
    _ROLE_FIELDS = (
        "addressability", "intents", "triggers", "size_class", "priority",
        "direct_dispatch", "orchestrator_only", "parallel",
    )

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx

    def _effective_config(self, sections: dict) -> tuple[dict, list]:
        """Stored project config + draft + local overlay, normalized like sync.

        The loaders report errors via ``sys.exit``; those become violations and
        the returned config stays the un-finalized draft.
        """
        from lib.config import (
            _enforce_protected_equality,
            _finalize_config,
            _normalize_null_blocks,
            _normalize_routing_format,
            _parse_config_file,
            _validate_local_overlay,
            local_overlay_path,
            merge_local_overlay,
        )
        from lib.io import SyncError

        manager = self._ctx.config_manager
        stored = manager.read("project")
        draft = dict(stored) if isinstance(stored, dict) else {}
        draft.update(copy.deepcopy(sections))
        path = manager.resolve_path("project")
        try:
            merged = draft
            overlay_path = local_overlay_path(path)
            if overlay_path is not None and overlay_path.exists():
                overlay = _parse_config_file(overlay_path, force_yaml=True)
                _validate_local_overlay(overlay, overlay_path)
                merged = merge_local_overlay(draft, overlay)
                _enforce_protected_equality(draft, merged, overlay_path)
            return _finalize_config(copy.deepcopy(merged), path), []
        except (SystemExit, SyncError):
            _normalize_null_blocks(draft)
            _normalize_routing_format(draft)
            return draft, ["config: project configuration or local overlay is "
                           "invalid, see the server log"]

    def _resolve(self, config: dict):
        from lib.active_set import compute_active_set
        from lib.routing_manifest import resolve_routing_model

        root = self._ctx.agent_meta_root()
        active = compute_active_set(config, root, self._ctx.root, warn_sink=[])
        return active, resolve_routing_model(root, self._ctx.root, config, active)

    def get_model(self) -> dict:
        """Effective routing model with a per-field ``default``/``override`` map."""
        from lib.io import SyncError
        from lib.pipelines import apply_overrides, load_quality_pipelines
        from lib.routing_source import load_routed_roles

        config, problems = self._effective_config({})
        active, model = self._resolve(config)
        root = self._ctx.agent_meta_root()
        try:
            framework = load_routed_roles(root)
        except SyncError as exc:
            raise SaveRejectedError(400, "bad_request", str(exc)) from exc
        overrides = config.get("routing-overrides")
        overrides = overrides if isinstance(overrides, dict) else {}
        source = {field: "override" if field in overrides else "default"
                  for field in self._TOP_FIELDS}

        roles: dict = {}
        for name, info in model.roles.items():
            routing = info.get("routing") or {}
            base = framework.get(name, {}).get("routing") or {}
            base_examples = base.get("examples")
            if isinstance(base_examples, dict):
                base_examples = any(base_examples.values())
            roles[name] = {
                "addressability": routing.get("addressability") or (
                    "keyword" if routing.get("triggers") else "name_only"),
                "intents": list(routing.get("intents") or []),
                "triggers": list(routing.get("triggers") or []),
                "size_class": routing.get("size_class") or "M",
                "priority": routing.get("priority"),
                "direct_dispatch": bool(routing.get("direct_dispatch", False)),
                "orchestrator_only": bool(routing.get("orchestrator_only", False)),
                "parallel": bool(routing.get("parallel", False)),
                # A list, or a mapping de/en of lists.
                "examples": copy.deepcopy(routing.get("examples") or []),
                "description": str(info.get("description") or ""),
                # The effective lists are empty for name_only roles; the UI
                # still has to offer the way back to "keyword".
                "framework_patterns": bool(base.get("triggers") or base_examples),
                "direct_dispatch_available": bool(
                    base.get("direct_dispatch_operation")
                    and base.get("direct_dispatch_condition")),
            }
            for field in self._ROLE_FIELDS:
                source[f"roles.{name}.{field}"] = (
                    "override" if model.sources.get(f"{name}.{field}") == "override"
                    else "default")

        framework_pipelines = load_quality_pipelines(str(root))
        pipelines = framework_pipelines
        project_pipelines = config.get("quality-pipelines") or {}
        try:
            pipelines = apply_overrides(
                copy.deepcopy(pipelines), copy.deepcopy(project_pipelines),
                reflection_pairs=_config_effective_pairs(root, config))
            for key in ("overrides", "custom-pipelines"):
                for pname, pipeline in (project_pipelines.get(key) or {}).items():
                    if not isinstance(pipeline, dict):
                        problems.append(
                            f"quality-pipelines.{key}.{pname}: not a mapping, ignored")
                    elif "signal_keywords" in pipeline:
                        source[f"pipelines.{pname}.signal_keywords"] = "override"
        except (AttributeError, KeyError, TypeError):
            problems.append("quality-pipelines: invalid structure, showing framework pipelines")

        from lib.routing_selection import selection_users
        selection_user_map = {
            str(name): selection_users(name, framework_pipelines, config)
            for name in sorted(model.selections, key=str)}

        return {
            "format": overrides.get("format", "auto"),
            "detail-file": model.detail_file,
            "roles": roles,
            "pipelines": pipelines,
            "source": source,
            "sources": dict(model.sources),
            "overrides": overrides,
            "violations": problems + list(model.violations),
            "warnings": list(model.warnings),
            "notes": list(model.notes),
            "collisions": _project_collision_hints(root, config, model, active),
            "selections": copy.deepcopy(dict(model.selections)),
            "path_groups": {str(name): list(patterns)
                            for name, patterns in model.path_groups.items()},
            "selection_users": selection_user_map,
            "active_roles": sorted(model.targets),
        }

    SELECT_INPUT_KEYS = frozenset({"selection", "files", "size", "complexity"})

    def select(self, body: object) -> dict:
        """Evaluate a specialist selection over file paths; reads only (IC-11/12)."""
        from lib.io import SyncError
        from lib.routing_selection import select_specialists

        if not isinstance(body, Mapping):
            raise ValueError("expected a JSON object with 'selection' and 'files'")
        unknown = sorted(str(key) for key in body if key not in self.SELECT_INPUT_KEYS)
        if unknown:
            raise ValueError("unknown field(s): " + ", ".join(unknown)
                             + "; allowed: " + ", ".join(sorted(self.SELECT_INPUT_KEYS)))
        selection = body.get("selection")
        if not isinstance(selection, str) or not selection:
            raise ValueError("'selection' must be a non-empty string")
        files = body.get("files", [])
        if not isinstance(files, list) or not all(isinstance(item, str) for item in files):
            raise ValueError("'files' must be a list of file paths")
        size, complexity = body.get("size"), body.get("complexity")
        for label, value in (("size", size), ("complexity", complexity)):
            if value is not None and not isinstance(value, str):
                raise ValueError(f"'{label}' must be a string")
        try:
            config, _problems = self._effective_config({})
            _active, model = self._resolve(config)
            result = select_specialists(
                model, selection, files=files, size=size, complexity=complexity)
        except SyncError as exc:
            raise ValueError(str(exc)) from exc
        except SystemExit as exc:
            raise ValueError("config: project configuration is invalid") from exc
        return {
            "roles": list(result.roles),
            "inactive": list(result.inactive),
            "undecided": list(result.undecided),
            "reasons": dict(result.reasons),
            "complexity": result.complexity,
        }

    def get_preview(self, provider: str, sections: dict | None = None) -> dict:
        """Render the routing block of ``provider`` for the stored config or a draft."""
        from lib.config import build_variables
        from lib.context_report import count_text_stats
        from lib.delegation_syntax import DelegationSyntaxEngine
        from lib.intent_routing import resolve_routing_format
        from lib.io import SyncError

        if not provider:
            raise ValueError("routing preview requires a 'provider' query parameter")
        root = self._ctx.agent_meta_root()
        config, violations = self._effective_config(sections or {})
        fmt, block, warnings, lint, collisions = "", "", [], [], []
        try:
            active, model = self._resolve(config)
            violations += model.violations
            warnings = list(model.warnings)
            if not violations:
                variables, _pre = build_variables(
                    config, root, self._ctx.root, active_set=active)
                fmt = resolve_routing_format(
                    config, provider,
                    route_intent_tool=DelegationSyntaxEngine().has_route_intent_tool(provider))
                # Same lookup as agent_sync; unknown or disabled provider -> "".
                block = variables["_INTENT_ROUTING_TOOL_DEFS"].get(provider, "")
                from lib.consistency import routing_collisions
                stock = routing_collisions.framework_stock(root)
                lint = [{"severity": f.severity.value, "check": f.check, "message": f.message}
                        for f in routing_collisions.project_collision_findings(
                            root, config, model, active, surface="admin", stock=stock)]
                collisions = _project_collision_hints(
                    root, config, model, active, stock=stock)
        except (SystemExit, SyncError) as exc:
            violations.append(str(exc) if isinstance(exc, SyncError) else
                              "config: project configuration is invalid, see the server log")
        stats = count_text_stats(block.encode("utf-8"))
        return {
            "provider": provider,
            "format": fmt,
            "block": block,
            "violations": violations,
            "warnings": warnings,
            "bytes": stats["bytes"],
            "lines": stats["lines"],
            "tokens_est": stats["tokens_est"],
            "token_basis": "bytes/4 (proxy)",
            "lint": lint,
            "collisions": collisions,
        }


class TemplateService:
    """Agent-template discovery, resolution, reading and writing — the template
    business domain extracted from :class:`AdminRequestHandler` (issue #572).

    Methods return plain data (or raise) and the handler keeps thin wrappers
    that format the HTTP response.
    """

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx

    def find_schema_path(self) -> Path:
        return resolve_asset(self._ctx.root, "config", "project-config.schema.json")

    def _validated_role_id(self, role_id: str) -> str:
        """Validate a role id (``role`` or ``domain/role``), issue #820 IC-7.

        The allowlist grammar of :func:`lib.discovery.validate_role_id` replaces
        the historic "no slash/backslash/dot-dot" blocklist: lowercase kebab
        segments only, so ``../etc/passwd``, ``a//b``, ``Knowledge/role`` and
        backslashes are rejected by construction, not by enumeration. A grammar
        violation stays a :class:`SecurityError` — the HTTP mapping (403) is
        unchanged.

        Raises:
            SecurityError: the id is empty or violates the role-id grammar.
        """
        try:
            return validate_role_id(role_id)
        except ValueError as exc:
            raise SecurityError(f"invalid role name: {role_id!r}") from exc

    def _generic_dir(self) -> Path:
        """Return ``<agent_meta_root>/agents/1-generic`` — the only write root."""
        return self._ctx.agent_meta_root() / "agents" / "1-generic"

    def _declared_domains(self) -> frozenset[str]:
        """Return the domain allowlist from ``config/domains.yaml`` (IC-9).

        Raises:
            DiscoveryError: the allowlist is missing or malformed. Callers
                decide how loud that is (403 on read, 400 on write) — an
                unreadable allowlist never widens access.
        """
        return load_domains(self._ctx.agent_meta_root())

    def _require_declared_domain(
        self, domain: str, *, error: type[Exception] = SecurityError
    ) -> None:
        """Reject a domain folder that is not declared in the allowlist.

        Domains are addressable only when declared (#820 IC-9): a slash alone no
        longer grants access, which keeps the historic rejection of ids such as
        ``foo/bar`` intact for undeclared folders. Fail-closed on an unreadable
        allowlist.

        Args:
            domain: domain folder name taken from a role id.
            error: exception type to raise — ``SecurityError`` (403) for reads,
                ``ValueError`` (400) for writes, where the plan names a client
                error with the scanner's finding wording.

        Raises:
            SecurityError: the default — undeclared domain or unreadable
                allowlist.
            ValueError: when ``error`` is ``ValueError``; same conditions.
        """
        try:
            declared = self._declared_domains()
        except DiscoveryError as exc:
            raise error(
                f"cannot verify domain {domain!r} "
                f"(discovery.unknown-domain-folder): {exc}"
            ) from exc
        if domain not in declared:
            raise error(
                f"unknown domain folder {domain!r}: not declared in "
                f"{DOMAINS_RELPATH} (discovery.unknown-domain-folder)"
            )

    def template_path(self, role: str) -> Path | None:
        """Resolve the template path sync.py would actually use for this role.

        Two forms are addressable (#820 IC-7):

        * ``role`` — flat resolution, unchanged: ``lib.frontmatter.
          collect_sources`` first (the SAME resolution sync.py uses:
          1-generic < 2-platform < 3-project, scoped to this project's own
          active ``platforms`` list, in list order), then the flat
          ``agents/1-generic/<role>.md`` candidate. Globbing all of
          ``agents/2-platform/*.md`` instead would let an unrelated but
          same-named platform override (e.g. ``sharkord-developer.md``) be
          loaded AND saved in filesystem order — see the original method's
          history.
        * ``domain/role`` — resolved through :func:`lib.discovery.role_path`,
          i.e. exactly ``agents/1-generic/<domain>/<role>.md``. The
          stem-keyed platform/override map is deliberately not consulted here:
          an override belongs to the role stem, not to the domain, so it must
          never redirect a domain-qualified save. An undeclared domain is
          refused before any path is built.

        Raises:
            SecurityError: invalid role id or undeclared domain folder.
        """
        validated = self._validated_role_id(role)
        domain, _, role_name = validated.rpartition("/")
        agent_meta_root = self._ctx.agent_meta_root()

        if domain:
            self._require_declared_domain(domain)
            nested = self._generic_dir() / domain / f"{role_name}.md"
            resolved = role_path(agent_meta_root, validated)
            # ``role_path`` prefers the flat file when the same stem exists in
            # both places (duplicate-stem resolution, IC-1). A qualified id must
            # never be redirected to that flat file — the consistency check
            # reports the duplicate as ERROR, and a save through ``domain/role``
            # must not silently overwrite the flat role.
            if resolved is not None and resolved == nested:
                return resolved
            # Miss inside a declared domain: return the path a create WOULD use.
            # ``write_template`` refuses the create itself (no auto-create in
            # domain folders); the read path turns this into a plain 404.
            return nested

        candidate = self._generic_dir() / f"{role_name}.md"
        try:
            project_root = self._ctx.root
            _ensure_scripts_on_path(project_root)
            from lib.frontmatter import collect_sources  # type: ignore[import]
            project_config = self._ctx.config_manager.read("project") or {}
            active_platforms = project_config.get("platforms", [])
            overrides, _ = collect_sources(agent_meta_root, active_platforms)
            resolved = overrides.get(role_name)
            if resolved is not None:
                return resolved
        except Exception:  # noqa: BLE001
            # Fall through to the plain generic-template path — better to edit
            # the generic base than to error out of the Templates page.
            pass
        return candidate

    def read_template_description(self, role: str) -> str:
        """Read the ``description`` from a generated template's frontmatter."""
        try:
            path = self.template_path(role)
        except SecurityError:
            return ""
        if not path or not path.exists():
            return ""
        with path.open("r", encoding="utf-8") as fh:
            text = fh.read()
        if not text.startswith("---"):
            return ""
        try:
            _, front, _ = text.split("---", 2)
            # yaml-substring-parser: direct safe_load is intentional (no file read)
            front_data = yaml.safe_load(front) or {}
            desc = front_data.get("description")
            if isinstance(desc, str):
                return desc.strip()
        except Exception:  # noqa: BLE001, S110
            pass
        return ""

    def list_agent_templates(self) -> dict:
        """Return the agent templates available for generation.

        Entries stay plain id strings so every existing client keeps working
        (``docs/ui/admin-ui.html`` interpolates the id straight into
        ``/api/agent-template/<id>``): a flat role keeps its bare id, a domain
        role is qualified as ``domain/role`` (#820 IC-7). The domain of each id
        is reported in the sibling ``domains`` mapping (``id -> domain|None``)
        — additive, no API form change.

        Reserved resources (``_README.md``, ``_reference-agent.md``, ...) are
        never roles and stay excluded; the list is sorted deterministically.
        """
        templates_dir = resolve_asset(self._ctx.root, "agents", "1-generic")
        if not templates_dir.is_dir():
            return {"templates": [], "domains": {}, "available": False}
        entries = sorted(
            (
                (f"{tpl.domain}/{tpl.role}" if tpl.domain is not None else tpl.role,
                 tpl.domain)
                for tpl in iter_role_templates(self._ctx.agent_meta_root())
            ),
            key=lambda entry: entry[0],
        )
        return {
            "templates": [role_id for role_id, _domain in entries],
            "domains": dict(entries),
            "available": True,
        }

    def build_agent_hierarchy(self) -> dict:
        """Derive a lightweight role hierarchy from ``config/role-defaults.yaml``.

        Falls back to an empty list when the file is missing (project-admin mode
        without super-admin configs). Each role entry carries name/tier/model/
        memory/parallel/permission_mode, a never-empty ``description`` (falls
        back to the template frontmatter) and ``targets`` (delegation targets).
        """
        role_defaults_path = self._ctx.role_defaults_path()
        roles: list[dict] = []

        if role_defaults_path.exists():
            with role_defaults_path.open("r", encoding="utf-8") as fh:
                data = yaml_safe_load(fh) or {}
            raw = data.get("roles") or data
            if isinstance(raw, dict):
                for name, attrs in raw.items():
                    if not isinstance(attrs, dict):
                        continue
                    handoff = attrs.get("handoff") or {}
                    targets_raw = handoff.get("target_roles") if isinstance(handoff, dict) else None
                    targets: list[str] = []
                    if isinstance(targets_raw, list):
                        targets = [str(t) for t in targets_raw if isinstance(t, str) and t]

                    description = attrs.get("description") or ""
                    if not description:
                        description = self.read_template_description(name)
                    if not description:
                        description = f"{name} agent (no description)"

                    roles.append({
                        "name": name,
                        "tier": (attrs.get("workflow_tier")
                                 or attrs.get("tier")
                                 or attrs.get("workflow-tier")
                                 or "optional"),
                        "model": attrs.get("model"),
                        "memory": attrs.get("memory"),
                        "parallel": bool(attrs.get("parallel", False)),
                        "permission_mode": attrs.get("permissionMode") or attrs.get("permission_mode"),
                        "description": description,
                        "targets": targets,
                        "group": attrs.get("group"),
                    })
        return {"roles": roles, "count": len(roles)}

    def write_template(self, role: str, body: Any) -> dict:
        """Validate and atomically write a template back to disk, returning the
        result payload.

        Accepts the same ids as :meth:`template_path` (#820 IC-7). A
        domain-qualified id always lands in ``agents/1-generic/<domain>/`` — no
        write target outside that folder is reachable. Missing/undeclared
        domains are a client error, never an auto-created folder.

        Raises:
            ValueError: empty/invalid body or an undeclared domain (HTTP 400).
            FileNotFoundError: role missing in a declared domain (HTTP 404).
            SecurityError: invalid role id or a write target outside the
                requested domain folder (HTTP 403).
        """
        if body is None:
            raise ValueError("empty body")
        # Frontend sends JSON ``{"content": "..."}``; a bare string body is
        # tolerated for backward compatibility with plain-text clients.
        if isinstance(body, dict):
            content = body.get("content")
        elif isinstance(body, str):
            content = body
        else:
            content = None
        if not isinstance(content, str):
            raise ValueError("expected 'content' field with template text")  # noqa: TRY004
        validated = self._validated_role_id(role)
        domain, _, role_name = validated.rpartition("/")
        if domain:
            # The domain check runs before path resolution so an unknown domain
            # is a 400 with the scanner's wording, not a 403/500.
            self._require_declared_domain(domain, error=ValueError)
            # A role that is missing inside a declared domain is NOT created:
            # domain folders are curated, the flat fallback below is not.
            nested = self._generic_dir() / domain / f"{role_name}.md"
            path = role_path(self._ctx.agent_meta_root(), validated)
            if path is None:
                raise FileNotFoundError(f"template not found: {role}")
            if path != nested:
                raise SecurityError(
                    f"refusing to write '{role}': the role stem resolves to "
                    f"'{path}', not to the requested domain folder '{nested.parent}'"
                )
        else:
            path = self.template_path(role)
            if not path:
                raise FileNotFoundError(f"template not found: {role}")
        cm = self._ctx.config_manager
        if path.exists():
            backup = cm._backup(path)
            cm._prune_backups(path)
        else:
            backup = None
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = _tmp_sibling(path)
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
        return {
            "status": "saved",
            "role": role,
            "backup": backup,
            "bytes": len(content.encode("utf-8")),
        }


@functools.lru_cache(maxsize=None)
def _section_header_re(key: str) -> "re.Pattern[str]":
    """Compiled per-key section regex for :meth:`RoleDefaultsEditor.update_section`."""
    return re.compile(
        rf"^{re.escape(key)}:\s*(?:\n|$)"
        rf"(?P<body>.*?)"
        rf"(?=\n^[A-Za-z0-9_\-]+:\s*(?:\n|$)|\Z)",
        re.MULTILINE | re.DOTALL,
    )


def _parses_to(text: str, key: str, expected: dict) -> bool:
    """Whether ``text`` is the document ``expected`` with unique keys in section ``key``.

    The loader keeps the last of two equal keys, so a duplicated block is
    invisible in the parsed document.
    """
    try:
        loaded = yaml_safe_load(text)
        # != alone misses True == 1 and a changed key order.
        if loaded != expected or repr(loaded.get(key)) != repr(expected.get(key)):
            return False
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return False
    names = [name.value for top, node in root.value
             if top.value == key and isinstance(node, yaml.MappingNode)
             for name, _ in node.value]
    return len(names) == len(set(names))


def _dump_section_fresh(text: str, key: str, value: Any) -> str:
    """``text`` with section ``key`` dumped anew; everything else stays as it is.

    The section is located by the YAML parser, so inline forms (``key: []``) are
    replaced too. Trailing blank and column-0 comment lines head the next
    section and are kept.
    """
    snippet = yaml.dump(
        {key: value}, default_flow_style=False, allow_unicode=True, sort_keys=False)
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    names = [name for name, _ in root.value] if root else []
    for index, name in enumerate(names):
        if name.value != key:
            continue
        start = name.start_mark.index
        end = names[index + 1].start_mark.index if index + 1 < len(names) else len(text)
        lines = text[start:end].splitlines(keepends=True)
        keep = len(lines)
        while keep and (not lines[keep - 1].strip() or lines[keep - 1].startswith("#")):
            keep -= 1
        return text[:start] + snippet + "".join(lines[keep:]) + text[end:]
    return text.rstrip("\n") + "\n\n" + snippet


class RoleDefaultsEditor:
    """Formatting-preserving editor for ``config/role-defaults.yaml``, shared by
    :class:`PipelineService` and :class:`ReflectionService` (issue #572).

    ``update_section`` replaces a single top-level section in place with a
    fine-grained, child-aware edit so untouched inner keys, list items and
    comments keep their original formatting; only new/changed children are
    re-serialised. ``load`` returns the parsed document (``{}`` when absent).
    """

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx

    def _assert_writable(self, path: Path) -> None:
        """Refuse framework-config writes outside super_admin / the project root."""
        if self._ctx.mode != "super_admin":
            raise SecurityError(
                "role-defaults.yaml is framework config and read-only in "
                "project_admin mode"
            )
        root = self._ctx.root.resolve()
        resolved = path.resolve()
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise SecurityError(
                "role-defaults.yaml path escapes the project root"
            ) from exc
        try:
            _, used_fallback = self._ctx.config_manager._resolve_path_with_flag(
                "role-defaults"
            )
        except Exception:  # noqa: BLE001 - resolver refusal is handled above
            used_fallback = False
        if used_fallback:
            raise SecurityError("framework config is read-only via Admin UI")

    def load(self) -> dict:
        """Return the parsed role-defaults document, or ``{}`` if missing/blank."""
        path = self._ctx.role_defaults_path()
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as fh:
            data = yaml_safe_load(fh) or {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _indent_yaml_dump(value: Any, indent: int) -> list[str]:
        """Dump ``value`` to YAML and prefix every line with ``indent`` spaces."""
        raw = yaml.dump(
            value,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )
        if not raw.endswith("\n"):
            raw += "\n"
        out: list[str] = []
        for line in raw.splitlines(keepends=True):
            if line == "\n":
                out.append("\n")
            else:
                out.append(" " * indent + line)
        return out
    @staticmethod
    def _format_yaml_list_item(item: Any, indent: int, value_indent: int) -> list[str]:
        """Format a list item (``- key: value``) preserving nested indentation.

        ``indent`` is the column of the ``-`` marker; ``value_indent`` is the
        column used for the item's body lines.
        """
        lines = RoleDefaultsEditor._indent_yaml_dump(item, value_indent)
        if not lines:
            return [(" " * indent) + "- \n"]
        # The first dumped line already has ``value_indent`` spaces; replace
        # them with the list marker at ``indent``.
        first_content = lines[0][value_indent:]
        lines[0] = (" " * indent) + "- " + first_content
        return lines
    @staticmethod
    def _infer_list_base_indent(body_lines: list[str]) -> int:
        """Return the indentation column of ``- `` list markers in a section body.

        Block sequences directly under a top-level mapping key are dumped by
        PyYAML with the dash at column 0 (``key:\\n- item``), unlike nested
        dict keys which sit at column 2 (``key:\\n  child: value``). List
        sections therefore need their own base indent instead of the
        dict-section default of 2 (issue #611) — using 2 there made
        ``_split_list_children`` never match an existing ``- id: ...`` marker,
        so every item was treated as new and duplicated onto the unchanged
        original body. Falls back to 0 (PyYAML's own default) for an empty
        or not-yet-existing section body.
        """
        for line in body_lines:
            stripped = line.lstrip()
            if stripped.startswith("- "):
                return len(line) - len(stripped)
        return 0

    @staticmethod
    def _infer_child_value_indent(body_lines: list[str], base_indent: int) -> int:
        """Return the indentation used for a child mapping/list body.

        Falls back to ``base_indent + 2`` when the body is empty.
        """
        for line in body_lines:
            stripped = line.lstrip()
            if stripped in ("", "\n"):
                continue
            indent = len(line) - len(stripped)
            if indent > base_indent:
                return indent
        return base_indent + 2
    @staticmethod
    def _trailing_blank_lines(lines: list[str]) -> list[str]:
        """Return only the trailing blank/whitespace lines of a block."""
        last = -1
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].strip() not in ("", "\n"):
                last = i
                break
        if last == -1:
            return lines[:]
        return lines[last + 1 :]
    @staticmethod
    def _extract_list_item_id(lines: list[str]) -> str | None:
        """Parse a single YAML list item and return its ``id`` field, if any."""
        try:
            # yaml-substring-parser: direct safe_load is intentional (no file read)
            data = yaml.safe_load("".join(lines))
            if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
                return data[0].get("id")
        except Exception:  # noqa: BLE001, S110
            pass
        return None
    @staticmethod
    def _split_dict_children(body_lines: list[str], base_indent: int) -> list[dict]:
        """Locate top-level mapping keys inside a section body."""
        children: list[dict] = []
        i = 0
        n = len(body_lines)
        while i < n:
            line = body_lines[i]
            stripped = line.lstrip()
            if stripped in ("", "\n"):
                i += 1
                continue
            indent = len(line) - len(stripped)
            if indent < base_indent:
                break
            if indent == base_indent and not stripped.startswith("-") and ":" in stripped:
                key_name = stripped.split(":", 1)[0]
                start = i
                i += 1
                while i < n:
                    l = body_lines[i]
                    if l.strip() in ("", "\n"):
                        i += 1
                        continue
                    ind = len(l) - len(l.lstrip())
                    if ind < base_indent:
                        break
                    if ind == base_indent and not l.lstrip().startswith("-"):
                        break
                    i += 1
                children.append({"type": "dict", "key": key_name, "start": start, "end": i})
            else:
                i += 1
        return children
    @staticmethod
    def _split_list_children(body_lines: list[str], base_indent: int) -> list[dict]:
        """Locate top-level list items inside a section body."""
        children: list[dict] = []
        i = 0
        n = len(body_lines)
        while i < n:
            line = body_lines[i]
            stripped = line.lstrip()
            if stripped in ("", "\n"):
                i += 1
                continue
            indent = len(line) - len(stripped)
            if indent < base_indent:
                break
            if indent == base_indent and stripped.startswith("- "):
                start = i
                i += 1
                while i < n:
                    l = body_lines[i]
                    if l.strip() in ("", "\n"):
                        i += 1
                        continue
                    ind = len(l) - len(l.lstrip())
                    if ind <= base_indent:
                        break
                    i += 1
                children.append({"start": start, "end": i})
            else:
                i += 1
        return children
    @staticmethod
    def _splice_appended_children(
        new_lines: list[str], tail: list[str], appended_new: list[str]
    ) -> None:
        """Attach freshly appended children to ``new_lines`` in-place.

        New children are spliced in *after* the existing content but *before*
        ``tail`` — the trailing blank/comment lines that were captured with the
        section body but usually head the *following* top-level section (e.g.
        the ``# SE cascade variables`` comment that precedes ``se_variables:``).
        Placing new keys after that tail would glue them onto the comment line
        (the section-body regex drops the final newline before the next key),
        silently commenting the new key out. Newline boundaries are enforced so
        a new key can never land on the same physical line as a trailing comment.

        When there are no new children the tail is appended verbatim, preserving
        the exact byte layout of update-only and delete writes.
        """
        if not appended_new:
            new_lines.extend(tail)
            return
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] = new_lines[-1] + "\n"
        new_lines.extend(appended_new)
        if tail:
            if new_lines and not new_lines[-1].endswith("\n"):
                new_lines[-1] = new_lines[-1] + "\n"
            new_lines.extend(tail)
    def _build_role_defaults_section_body(
        self, key: str, value: Any, body_lines: list[str]
    ) -> str:
        """Rebuild the body of a top-level ``role-defaults.yaml`` section.

        Dict sections (e.g. ``quality_pipelines``) are edited child-by-child.
        Children whose parsed value equals the new value keep their original
        formatting; only changed or new children are re-serialised. List
        sections with an ``id`` field (e.g. ``reflection_pairs``) are matched
        by id using the same rule. Comments and blank lines that are not part
        of a child block are preserved unchanged.
        """
        is_list_section = isinstance(value, list) and key == "reflection_pairs"
        base_indent = (
            self._infer_list_base_indent(body_lines) if is_list_section else 2
        )
        value_indent = self._infer_child_value_indent(body_lines, base_indent)

        def _scalar_dump(v: Any) -> str:
            return yaml.dump(v, default_flow_style=True, allow_unicode=True).strip()

        def _build_dict_child(k: str, v: Any, child: dict | None) -> list[str]:
            if not isinstance(k, str):  # YAML keys such as null or 123
                return self._indent_yaml_dump({k: v}, base_indent) + ["\n"]
            if child:
                trailing = self._trailing_blank_lines(
                    body_lines[child["start"] : child["end"]]
                )
                if isinstance(v, (dict, list)):
                    header = body_lines[child["start"]]
                    child_value_indent = self._infer_child_value_indent(
                        body_lines[child["start"] + 1 : child["end"]], base_indent
                    )
                    value_lines = self._indent_yaml_dump(v, child_value_indent)
                    return [header] + value_lines + trailing
                else:
                    return [
                        " " * base_indent + k + ": " + _scalar_dump(v) + "\n"
                    ] + trailing
            else:
                if isinstance(v, (dict, list)):
                    header = " " * base_indent + k + ":\n"
                    value_lines = self._indent_yaml_dump(v, value_indent)
                    return [header] + value_lines + ["\n"]
                else:
                    return [
                        " " * base_indent + k + ": " + _scalar_dump(v) + "\n",
                        "\n",
                    ]

        def _build_list_child(item: dict, child: dict | None) -> list[str]:
            if child:
                trailing = self._trailing_blank_lines(
                    body_lines[child["start"] : child["end"]]
                )
                value_lines = self._format_yaml_list_item(item, base_indent, value_indent)
                return value_lines + trailing
            else:
                value_lines = self._format_yaml_list_item(item, base_indent, value_indent)
                return value_lines + ["\n"]

        def _assigned_indices(children: list[dict]) -> set[int]:
            indices: set[int] = set()
            for child in children:
                indices.update(range(child["start"], child["end"]))
            return indices

        def _with_comment(child: dict) -> range:
            start = child["start"]
            indent = len(body_lines[start]) - len(body_lines[start].lstrip())
            while (start and body_lines[start - 1].lstrip().startswith("#")
                   and len(body_lines[start - 1]) - len(body_lines[start - 1].lstrip()) == indent):
                start -= 1
            return range(start, child["end"])

        if isinstance(value, dict):
            children = self._split_dict_children(body_lines, base_indent)
            old_by_key = {c["key"]: c for c in children if c["type"] == "dict"}
            # Line indices that belong to deleted children must be skipped so
            # that deleting a pipeline actually removes it from the written YAML.
            deleted_indices: set[int] = set()
            for old_key, old_child in old_by_key.items():
                if old_key not in value:
                    deleted_indices.update(_with_comment(old_child))
            new_lines: list[str] = []
            pos = 0
            appended_new: list[str] = []
            for k, v in value.items():
                child = old_by_key.get(k)
                if child:
                    new_lines.extend(
                        body_lines[i]
                        for i in range(pos, child["start"])
                        if i not in deleted_indices
                    )
                    old_block = body_lines[child["start"] : child["end"]]
                    try:
                        # yaml-substring-parser: direct safe_load is intentional (no file read)
                        parsed = yaml.safe_load("".join(old_block))
                        old_value = parsed.get(k) if isinstance(parsed, dict) else None
                    except Exception:  # noqa: BLE001
                        old_value = None
                    if repr(old_value) == repr(v):
                        new_lines.extend(old_block)
                    else:
                        new_lines.extend(_build_dict_child(k, v, child))
                    pos = child["end"]
                else:
                    appended_new.extend(_build_dict_child(k, v, None))
            tail = [
                body_lines[i]
                for i in range(pos, len(body_lines))
                if i not in deleted_indices
            ]
            self._splice_appended_children(new_lines, tail, appended_new)
            return "".join(new_lines)

        if isinstance(value, list) and key == "reflection_pairs":
            children = self._split_list_children(body_lines, base_indent)
            old_by_id: dict[str, dict] = {}
            for child in children:
                item_id = self._extract_list_item_id(
                    body_lines[child["start"] : child["end"]]
                )
                if item_id:
                    old_by_id[item_id] = child

            # Mirrors the dict-section deletion handling above: an id that
            # existed before but is absent from the new list must have its
            # lines dropped, not just left unreferenced -- otherwise a
            # deleted pair's block silently survives in the tail/gap slices
            # below (issue #611 follow-up).
            new_ids = {
                item.get("id")
                for item in value
                if isinstance(item, dict) and item.get("id")
            }
            deleted_indices: set[int] = set()
            for old_id, old_child in old_by_id.items():
                if old_id not in new_ids:
                    deleted_indices.update(_with_comment(old_child))

            new_lines: list[str] = []
            pos = 0
            appended_new: list[str] = []
            for item in value:
                if not isinstance(item, dict):
                    continue
                item_id = item.get("id")
                child = old_by_id.get(item_id) if item_id else None
                if child:
                    new_lines.extend(
                        body_lines[i]
                        for i in range(pos, child["start"])
                        if i not in deleted_indices
                    )
                    old_block = body_lines[child["start"] : child["end"]]
                    try:
                        # yaml-substring-parser: direct safe_load is intentional (no file read)
                        parsed = yaml.safe_load("".join(old_block))
                        old_value = parsed[0] if isinstance(parsed, list) and parsed else None
                    except Exception:  # noqa: BLE001
                        old_value = None
                    if repr(old_value) == repr(item):
                        new_lines.extend(old_block)
                    else:
                        new_lines.extend(_build_list_child(item, child))
                    pos = child["end"]
                else:
                    appended_new.extend(_build_list_child(item, None))
            tail = [
                body_lines[i]
                for i in range(pos, len(body_lines))
                if i not in deleted_indices
            ]
            self._splice_appended_children(new_lines, tail, appended_new)
            return "".join(new_lines)

        # Fallback for any other shape: replace the whole body with a fresh dump.
        snippet = yaml.dump(
            {key: value},
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )
        lines = snippet.splitlines(keepends=True)
        if lines and lines[0].startswith(key + ":"):
            return "".join(lines[1:])
        return snippet

    def render_section(self, key: str, value: Any) -> tuple[str, str]:
        """Return ``(current text, text with section key replaced)``; writes nothing.

        The formatting-preserving splice is only used when its result parses back
        to the requested document; otherwise the section is dumped anew (#1852).
        """
        path = self._ctx.role_defaults_path()
        original_text = path.read_text(encoding="utf-8") if path.exists() else ""
        text = original_text.replace("\r\n", "\n")

        try:
            parsed_original = yaml_safe_load(original_text) or {}
        except Exception:  # noqa: BLE001
            parsed_original = {}
        if isinstance(parsed_original, dict) and repr(parsed_original.get(key)) == repr(value):
            return text, text

        match = _section_header_re(key).search(text)
        if match and isinstance(parsed_original, dict):
            body_lines = match.group("body").splitlines(keepends=True)
            new_body = self._build_role_defaults_section_body(key, value, body_lines)
            spliced = text[:match.start("body")] + new_body + text[match.end():]
            if _parses_to(spliced, key, {**parsed_original, key: value}):
                return text, spliced
        fresh = _dump_section_fresh(text, key, value)
        expected = {**parsed_original, key: value} if isinstance(parsed_original, dict) else {key: value}
        if not _parses_to(fresh, key, expected):
            # e.g. an anchor that a later section aliases was inside the replaced section
            raise SaveRejectedError(
                400, "bad_request",
                f"cannot write {key}: the result would not load "
                "(a YAML anchor used elsewhere would be removed)")
        return text, fresh

    def save_checked(self, key: str, change: Callable[[Any], Any], *,
                     base_hash: str | None = None, dry_run: bool = False,
                     allow_lossy: bool = False, extra: dict | None = None) -> dict:
        """Check and write section ``key`` under the write locks (IC-16).

        ``change`` maps the stored section to the new one; ``extra`` is added to
        the response of a real save.
        """
        path = self._ctx.role_defaults_path()
        self._assert_writable(path)
        with _ROLE_DEFAULTS_WRITE_LOCK, _PROJECT_CONFIG_WRITE_LOCK:
            _assert_fresh(path, base_hash)
            old = self.load()
            new = {**old, key: change(copy.deepcopy(old.get(key)))}
            errors = _framework_save_errors(
                old, new, self._ctx.config_manager.read("project"),
                self._ctx.agent_meta_root())
            before, after = self.render_section(key, new[key])
            return _finish_checked_save(
                path, before, after, errors, [],
                lambda: {**self.update_section(key, new[key]), **(extra or {})},
                dry_run=dry_run, allow_lossy=allow_lossy)

    def update_section(self, key: str, value: Any) -> dict:
        """Replace one top-level section of ``role-defaults.yaml`` in-place.

        Uses a fine-grained, child-aware edit so that untouched inner keys,
        list items, and comments keep their original formatting. Only new or
        changed children are re-serialised with PyYAML. Falls back to a full
        block dump when the section is missing or its structure is unexpected.
        Backup + atomic-replace rules mirror :class:`ConfigManager`.

        Issue #1685: ``role-defaults.yaml`` is framework config. Writes are
        refused (``SecurityError`` -> HTTP 403) in ``project_admin`` mode and
        whenever the resolved target escapes the project root or comes from the
        framework fallback (same guard semantics as :meth:`ConfigManager.write`).
        """
        path = self._ctx.role_defaults_path()
        self._assert_writable(path)
        text, new_text = self.render_section(key, value)
        # Skip the actual write if the parsed content is unchanged.
        if new_text == text:
            return {
                "status": "unchanged",
                "key": key,
                "path": str(path.relative_to(self._ctx.root)),
                "backup": None,
            }

        cm = self._ctx.config_manager
        if path.exists():
            backup = cm._backup(path)
            cm._prune_backups(path)
        else:
            backup = None
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = _tmp_sibling(path)
        tmp.write_text(new_text, encoding="utf-8")
        os.replace(tmp, path)
        from lib.io import invalidate_yaml_cache

        invalidate_yaml_cache(path)
        return {
            "status": "saved",
            "key": key,
            "path": str(path.relative_to(self._ctx.root)),
            "backup": backup,
        }


# --------------------------------------------------------------------------- #
# Checked saves of pipelines and reflection pairs (spec IC-16)                #
# --------------------------------------------------------------------------- #


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _file_hash(path: Path) -> str:
    """SHA-256 of the file content; a missing file counts as empty."""
    return hashlib.sha256(path.read_bytes() if path.exists() else b"").hexdigest()


def _assert_fresh(path: Path, base_hash: str | None) -> None:
    """Reject a save that is based on an older file state (HTTP 409)."""
    if base_hash is not None and base_hash != _file_hash(path):
        raise SaveRejectedError(
            409, "stale", f"{path.name} changed since it was loaded; reload and retry")


def _assert_no_findings(errors: list[str]) -> None:
    """Reject a save with pipeline findings (HTTP 400, body field ``errors``)."""
    if errors:
        raise SaveRejectedError(
            400, "bad_request", "invalid pipeline config: " + "; ".join(errors), errors=errors)


def _finish_checked_save(path: Path, before: str, after: str, errors: list, notices: list,
                         write: Callable[[], dict], *, dry_run: bool, allow_lossy: bool) -> dict:
    """Report a dry run, or reject, or ``write()``. The caller holds the lock."""
    from lib.yaml_roundtrip import analyze_roundtrip

    # Comments only: adding one field already changes the first-seen key order
    # over all stages, so the order check of the shared guard would misfire.
    lost_comments = analyze_roundtrip(before, after).lost_comments
    if dry_run:
        diff = difflib.unified_diff(before.splitlines(), after.splitlines(),
                                    f"a/{path.name}", f"b/{path.name}", lineterm="")
        return {"diff": "\n".join(diff), "lost_comments": lost_comments > 0,
                "errors": errors, "notices": notices, "base_hash": _file_hash(path)}
    _assert_no_findings(errors)
    if lost_comments and not allow_lossy:
        raise SaveRejectedError(
            409, "lossy", f"{lost_comments} YAML comment line(s) in {path.name} would be lost; "
                          "resend with allow_lossy=1 to accept that")
    return {**write(), "base_hash": _file_hash(path)}


def _by_path(prefix: str, entries: Any) -> dict:
    return {f"{prefix}.{name}": entry for name, entry in _as_dict(entries).items()}


def _stage_users(pipelines: dict, field: str, value: str) -> list[str]:
    """Paths of all stages whose ``field`` is ``value``; ``pipelines`` is keyed by path.

    Stages come as a list or, in overrides, keyed by id.
    """
    users = []
    for path, pipeline in pipelines.items():
        stages = _as_dict(pipeline).get("stages")
        by_id = ([(_as_dict(stage).get("id") or index, stage)
                  for index, stage in enumerate(stages)] if isinstance(stages, list)
                 else _as_dict(stages).items())
        users += [f"{path}.stages.{stage_id}" for stage_id, stage in by_id
                  if _as_dict(stage).get(field) == value]
    return users


def _entry_users(framework: dict, project: Any, field: str, value: str, section: str) -> list[str]:
    """Users of one framework entry: stages in both configs and its project override."""
    project = _as_dict(project)
    own = _as_dict(project.get("quality-pipelines"))
    users = _stage_users({
        **_by_path("quality_pipelines", framework.get("quality_pipelines")),
        **_by_path("quality-pipelines.overrides", own.get("overrides")),
        **_by_path("quality-pipelines.custom-pipelines", own.get("custom-pipelines")),
    }, field, value)
    if value in _as_dict(_as_dict(project.get(section)).get("overrides")):
        users.append(f"{section}.overrides.{value}")
    return users


def _project_selection_users(framework_pipelines: Mapping, project: Any, name: str) -> list[str]:
    """Stages that select ``name``, also in overrides and own pipelines (AC-62)."""
    own = _as_dict(_as_dict(project).get("quality-pipelines"))
    return sorted(set(_stage_users({
        **_by_path("quality_pipelines", _as_dict(framework_pipelines)),
        **_by_path("quality-pipelines.overrides", own.get("overrides")),
        **_by_path("quality-pipelines.custom-pipelines", own.get("custom-pipelines")),
    }, "select", name)))


def delegate_users(roles: Any, prefix: str, pipeline: str) -> list[str]:
    """Routing entries whose ``not_for`` hands over to ``pipeline``."""
    target = f"pipeline:{pipeline}"
    users = []
    for role, entry in _as_dict(roles).items():
        cases = _as_dict(entry).get("not_for")
        if isinstance(cases, list) and any(
                isinstance(case, dict) and case.get("delegate_to") == target for case in cases):
            users.append(f"{prefix}.{role}.not_for")
    return users


def _delegation_sources(project: Any, root: Path) -> list[tuple[Any, str]]:
    """Role mappings that may delegate to a pipeline (IC-16).

    The project's ``routing-overrides.roles`` and the framework manifest's
    ``roles``. An unreadable manifest rejects the save with HTTP 400 carrying
    the loader's message.
    """
    from lib.io import SyncError
    from lib.routing_source import load_routing_manifest

    try:
        manifest = load_routing_manifest(Path(root))
    except SyncError as error:
        raise SaveRejectedError(400, "bad_request", str(error)) from error
    overrides = _as_dict(_as_dict(project).get("routing-overrides")).get("roles")
    return [(overrides, "routing-overrides.roles"), (manifest.get("roles"), "roles")]


def _delegated_users(sources: list[tuple[Any, str]], name: str) -> list[str]:
    """Delegation users of pipeline ``name`` over all ``sources``."""
    return [user for roles, prefix in sources for user in delegate_users(roles, prefix, name)]


def pipeline_users(framework: dict, project: Any, name: str, root: Path) -> list[str]:
    """Everything that refers to framework pipeline ``name``."""
    return (_entry_users(framework, project, "run_pipeline", name, "quality-pipelines")
            + _delegated_users(_delegation_sources(project, root), name))


def pair_users(framework: dict, project: Any, pair_id: str) -> list[str]:
    """Everything that refers to framework reflection pair ``pair_id``."""
    return _entry_users(framework, project, "loop_ref", pair_id, "reflection-pairs")


def _assert_unused(users_by_entry: dict) -> None:
    """Reject the removal of used entries (HTTP 409); ``{label: [user path]}``."""
    used = {label: users for label, users in users_by_entry.items() if users}
    if used:
        raise SaveRejectedError(
            409, "in_use",
            "; ".join(f"{label} is used by {', '.join(sorted(users))}"
                      for label, users in used.items()),
            used_by=sorted({user for users in used.values() for user in users}))


def _changed_entries(prefix: str, old: Any, new: Any) -> set[str]:
    """Paths of the entries of ``new`` that differ from ``old``."""
    old, new = _by_path(prefix, old), _by_path(prefix, new)
    # repr(), not ==: True == 1 would hide a type change.
    return {path for path, entry in new.items()
            if path not in old or repr(old[path]) != repr(entry)}


def _new_findings(old: list, new: list, changed: set[str], entries: set[str]) -> list[str]:
    """Findings of ``new`` that block a save.

    A finding that is already stored blocks only when its entry is changed,
    so one grace-period value does not lock every other pipeline.
    """
    def _touched(finding: str) -> bool:
        # "<path>: <text>"; no split of the path, a pipeline name may contain ": ".
        rest = finding.split(": ", 2)[2]
        owners = [e for e in entries if rest.startswith((e + ":", e + "."))]
        # "a" also prefixes "a.b" and "a: b": the longest name owns the finding.
        return max(owners, key=len, default=None) in changed

    return [finding for finding in new if finding not in old or _touched(finding)]


def _pair_list(framework: dict) -> list[dict]:
    pairs = framework.get("reflection_pairs")
    return [p for p in pairs if isinstance(p, dict)] if isinstance(pairs, list) else []


def _pair_paths(framework: dict) -> list[tuple[str, Any]]:
    """``(path, entry)`` of every stored reflection pair, by id where it has one."""
    pairs = framework.get("reflection_pairs")
    result = []
    for index, pair in enumerate(pairs if isinstance(pairs, list) else []):
        pair_id = _as_dict(pair).get("id")
        named = isinstance(pair_id, str) and pair_id
        result.append((f"reflection_pairs.{pair_id}" if named else f"reflection_pairs[{index}]",
                       pair))
    return result


def _pair_findings(framework: dict) -> list[str]:
    """Same lower bound and type rule as for an inline ``loop``, plus unique ids."""
    pairs = framework.get("reflection_pairs")
    if pairs is not None and not isinstance(pairs, list):
        return ["reflection.invalid-type: framework: reflection_pairs: expected a list"]
    findings, seen = [], set()
    for path, pair in _pair_paths(framework):
        if not isinstance(pair, dict):
            findings.append(f"reflection.invalid-type: framework: {path}: expected a mapping")
            continue
        if path in seen:
            findings.append(f"reflection.duplicate-id: framework: {path}.id: "
                            "the pair id is used more than once")
        seen.add(path)
        rounds = pair.get("max_iterations", 1)
        where = f"framework: {path}.max_iterations"
        if type(rounds) is not int:  # bool is a subclass of int
            findings.append(f"reflection.invalid-type: {where}: expected a whole number")
        elif rounds < 1:
            findings.append(f"reflection.out-of-range: {where}: must be at least 1, got {rounds}")
    return findings


def _framework_save_errors(old: dict, new: dict, project: Any, root: Path) -> list[str]:
    """Check pipelines and pairs of a new ``role-defaults.yaml`` document.

    Returns the findings that block the save; raises ``SaveRejectedError`` when
    an entry that is still used would disappear.
    """
    from lib.pipelines import check_pipeline_config

    old_pipelines, pipelines = (_as_dict(doc.get("quality_pipelines")) for doc in (old, new))
    old_ids, ids = ({pair["id"] for pair in _pair_list(doc) if isinstance(pair.get("id"), str)}
                    for doc in (old, new))
    _assert_unused({
        **{f"pipeline '{name}'": pipeline_users(new, project, name, root)
           # A YAML key like ``null:`` would match every stage without the field.
           for name in old_pipelines if isinstance(name, str) and name not in pipelines},
        **{f"reflection pair '{pair_id}'": pair_users(new, project, pair_id)
           for pair_id in old_ids - ids}})
    selections = _pipeline_selection_names(root)
    before, after = (
        check_pipeline_config(_as_dict(doc.get("quality_pipelines")), {},
                              known_roles={str(role) for role in _as_dict(doc.get("roles"))},
                              reflection_pairs=_pair_list(doc),
                              selections=selections)
        for doc in (old, new))
    entries = {"reflection_pairs",
               *_by_path("quality_pipelines", old_pipelines),
               *_by_path("quality_pipelines", pipelines),
               *(path for doc in (old, new) for path, _ in _pair_paths(doc))}
    stored: dict = {}
    for path, pair in _pair_paths(old):
        stored.setdefault(path, []).append(repr(pair))
    changed = _changed_entries("quality_pipelines", old_pipelines, pipelines) | {
        path for path, pair in _pair_paths(new) if repr(pair) not in stored.get(path, [])}
    if repr(old.get("reflection_pairs")) != repr(new.get("reflection_pairs")):
        changed.add("reflection_pairs")
    return _new_findings(before + _pair_findings(old), after + _pair_findings(new),
                         changed, entries)


def _effective_pairs(framework: dict, project_doc: dict) -> list[dict]:
    """Framework reflection pairs with the project's ``reflection-pairs.overrides`` applied."""
    from lib.reflection import apply_project_overrides

    pair_overrides = _as_dict(_as_dict(project_doc.get("reflection-pairs")).get("overrides"))
    return apply_project_overrides(
        # The merge looks ids up in a dict, so a list or mapping id would raise.
        [pair for pair in _pair_list(framework) if isinstance(pair.get("id"), str)],
        {pair_id: entry for pair_id, entry in pair_overrides.items() if isinstance(entry, dict)})


def _config_effective_pairs(root: Path, config: Any) -> list[dict]:
    """Effective reflection pairs for a config document (no role-defaults doc at hand)."""
    from lib.reflection import apply_project_overrides, load_reflection_pairs

    try:
        pairs = load_reflection_pairs(str(Path(root) / "config"))
    except Exception:  # noqa: BLE001 - unreadable framework pairs degrade to none
        return []
    overrides = _as_dict(_as_dict(_as_dict(config).get("reflection-pairs")).get("overrides"))
    return apply_project_overrides(
        [pair for pair in pairs if isinstance(pair, dict) and isinstance(pair.get("id"), str)],
        {key: value for key, value in overrides.items() if isinstance(value, dict)})


def _pipeline_selection_names(root: Path, project_doc: Any = None) -> set | None:
    """Known selection names for check_pipeline_config(), or None if unreadable."""
    try:
        from lib.routing_source import load_routing_manifest
        manifest = load_routing_manifest(Path(root))
    except Exception:  # noqa: BLE001 - manifest errors are reported elsewhere
        return None
    raw = manifest.get("selections")
    names = set(raw) if isinstance(raw, dict) else set()
    extensions = _as_dict(_as_dict(project_doc).get("routing-extensions")).get("selections")
    if isinstance(extensions, dict):
        names.update(str(name) for name in extensions)
    return names


def _project_save_errors(framework: dict, old: dict, new: dict, root: Path) -> list[str]:
    """Same check for ``quality-pipelines`` of a new ``project.yaml`` document."""
    from lib.pipelines import _pipeline_location, apply_overrides, check_pipeline_config
    from lib.project_roles import PROJECT_ROLES_KEY

    base = _as_dict(framework.get("quality_pipelines"))
    known_roles = {str(role) for role in (*_as_dict(framework.get("roles")),
                                          *_as_dict(new.get(PROJECT_ROLES_KEY)))}
    pairs = _effective_pairs(framework, new)
    old_section, section = old.get("quality-pipelines"), new.get("quality-pipelines")

    # Effective state: a disabled framework pipeline no longer uses anything.
    effective = apply_overrides(base, section, reflection_pairs=pairs)
    by_path = {_pipeline_location(name, section)[1]: pipeline
               for name, pipeline in effective.items()}
    removed = [name for name in apply_overrides(base, old_section, reflection_pairs=pairs)
               if isinstance(name, str) and name not in effective]
    # Only a real removal reads the manifest; other saves stay independent of it.
    sources = _delegation_sources(new, root) if removed else []
    _assert_unused({f"pipeline '{name}'": _stage_users(by_path, "run_pipeline", name)
                                  + _delegated_users(sources, name)
                    for name in removed})

    selections = _pipeline_selection_names(root, new)
    before, after = (
        check_pipeline_config(base, state, known_roles=known_roles, reflection_pairs=pairs,
                              selections=selections)
        for state in (old_section, section))
    changed: set[str] = set()
    entries: set[str] = set()
    for part in ("overrides", "custom-pipelines"):
        prefix = f"quality-pipelines.{part}"
        old_part, new_part = _as_dict(old_section).get(part), _as_dict(section).get(part)
        changed |= _changed_entries(prefix, old_part, new_part)
        entries |= {*_by_path(prefix, old_part), *_by_path(prefix, new_part)}
    return _new_findings(before, after, changed, entries)


class PipelineService:
    """Quality-pipeline CRUD + help, backed by :class:`RoleDefaultsEditor`
    (issue #572)."""

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx
        self._editor = RoleDefaultsEditor(ctx)

    def _assert_writable(self) -> None:
        """Refuse pipeline mutations in project_admin (issue #1685, HTTP 403)."""
        if self._ctx.mode != "super_admin":
            raise SecurityError(
                "quality pipelines are read-only in project_admin mode; "
                "role-defaults.yaml is framework config"
            )

    def read_pipelines(self) -> dict:
        """Return the ``quality_pipelines`` block in a stable envelope shape."""
        pipelines = self._editor.load().get("quality_pipelines") or {}
        if not isinstance(pipelines, dict):
            pipelines = {}
        return {"pipelines": pipelines}

    def read_state(self) -> dict:
        """Framework pipelines plus the project's section and the effective result."""
        from lib.pipelines import _pipeline_location, apply_overrides

        manager = self._ctx.config_manager
        # Hashes first: a write in between makes them stale instead of too new.
        base_hash = {"framework": _file_hash(self._ctx.role_defaults_path()),
                     "project": _file_hash(manager.resolve_path("project"))}
        framework = self.read_pipelines()["pipelines"]
        project_doc = _as_dict(manager.read("project"))
        project = project_doc.get("quality-pipelines") or {}
        pairs = _effective_pairs(self._editor.load(), project_doc)
        effective = apply_overrides(framework, project, reflection_pairs=pairs)
        return {
            "pipelines": framework,
            "effective": effective,
            # Reflection pairs as the project sees them (disabled ones are absent).
            "effective_pairs": pairs,
            # Includes framework pipelines the project disables ("override").
            "origins": {name: _pipeline_location(name, project)[0]
                        for name in {**framework, **effective}},
            "project": project,
            "base_hash": base_hash,
        }

    def project_save_errors(self, existing: dict, candidate: dict) -> list[str]:
        """Blocking findings for ``quality-pipelines`` in ``candidate`` (IC-16)."""
        return _project_save_errors(self._editor.load(), existing, candidate,
                                    self._ctx.agent_meta_root())

    def write_project_pipelines(self, section: Any, *, base_hash: str | None = None,
                                dry_run: bool = False, allow_lossy: bool = False) -> dict:
        """Check and write ``quality-pipelines`` of ``project.yaml``."""
        from lib.pipelines import pipeline_config_notices

        manager = self._ctx.config_manager
        path = manager.resolve_path("project")
        with _PROJECT_CONFIG_WRITE_LOCK:
            _assert_fresh(path, base_hash)
            existing = _as_dict(manager.read("project"))
            candidate = {**existing, "quality-pipelines": section}
            errors = self.project_save_errors(existing, candidate)
            before, after, _patched = manager.render("project", candidate, path)
            # Comment loss is settled in _finish_checked_save().
            return _finish_checked_save(
                path, before or "", after, errors,
                pipeline_config_notices(self.read_pipelines()["pipelines"], section),
                lambda: manager.write("project", candidate, allow_lossy=True),
                dry_run=dry_run, allow_lossy=allow_lossy)

    def read_single_pipeline(self, name: str) -> dict:
        """Return a single pipeline by name or raise."""
        pipelines = self.read_pipelines().get("pipelines", {})
        if name not in pipelines:
            raise FileNotFoundError(f"pipeline not found: {name}")
        return {"pipeline": pipelines[name]}

    def write_pipelines(self, pipelines: dict, **options: Any) -> dict:
        """Replace ONLY the ``quality_pipelines`` key in ``role-defaults.yaml``.

        ``options`` of all three writers: see :meth:`RoleDefaultsEditor.save_checked`.
        """
        self._assert_writable()
        return self._editor.save_checked("quality_pipelines", lambda _old: pipelines, **options)

    def write_single_pipeline(self, name: str, pipeline: dict, **options: Any) -> dict:
        """Create or update a single pipeline by name."""
        self._assert_writable()
        return self._editor.save_checked(
            "quality_pipelines", lambda old: {**_as_dict(old), name: pipeline},
            extra={"pipeline": pipeline, "name": name}, **options)

    def delete_pipeline(self, name: str, **options: Any) -> dict:
        """Delete a single pipeline by name."""
        self._assert_writable()

        def _without(old: Any) -> dict:
            if name not in _as_dict(old):
                raise FileNotFoundError(f"pipeline not found: {name}")
            return {key: value for key, value in old.items() if key != name}

        return self._editor.save_checked(
            "quality_pipelines", _without, extra={"deleted": name}, **options)

    def pipeline_help(self) -> dict:
        """Return comprehensive help documentation for the pipelines API."""
        from lib.pipelines import PIPELINE_MODES

        pipeline_names = list(self.read_pipelines().get("pipelines", {}).keys())
        return {
            "help": {
                "title": "Quality Pipelines API",
                "version": self._ctx.version,
                "description": (
                    "Quality Pipelines define multi-stage workflows for agent orchestration. "
                    "Each pipeline consists of sequential, parallel, loop, or conditional stages "
                    "that delegate work to specific agents."
                ),
                "endpoints": {
                    "GET /api/pipelines": {
                        "description": "List all pipelines with their full stage definitions.",
                        "response": '{"pipelines": {"<name>": {...}}}',
                    },
                    "GET /api/pipelines?help": {
                        "description": "Show this help documentation.",
                        "response": '{"help": {...}}',
                    },
                    "GET /api/pipelines/<name>": {
                        "description": "Get a single pipeline by name.",
                        "response": '{"pipeline": {...}}',
                        "example": f"/api/pipelines/{pipeline_names[0]}" if pipeline_names else "/api/pipelines/standard-feature",
                    },
                    "PUT /api/pipelines": {
                        "description": "Replace ALL pipelines (whole-file replace with backup).",
                        "body": '{"pipelines": {"<name>": {...}}}',
                        "warning": "This replaces the entire quality_pipelines block. Use with care.",
                    },
                    "PUT /api/pipelines/<name>": {
                        "description": "Create or update a single pipeline by name.",
                        "body": '{"description": "...", "stages": [...], "on_error": "..."}',
                    },
                    "DELETE /api/pipelines/<name>": {
                        "description": "Delete a single pipeline by name.",
                        "response": '{"deleted": "<name>"}',
                    },
                },
                "pipeline_structure": {
                    "description": "string — human-readable description of the pipeline",
                    "on_error": "enum: escalate_to_orchestrator | skip | abort | retry",
                    "stages": [
                        {
                            "id": "string — unique stage identifier within the pipeline",
                            "agent": "string — role name of the agent to delegate to",
                            "task": "string — task description for the agent",
                            "mode": "enum: " + " | ".join(PIPELINE_MODES),
                            "loop": {
                                "description": "Only required when mode=loop",
                                "generator": "string — agent that produces output",
                                "critic": "string — agent that reviews output",
                                "max_iterations": "integer — loop limit (default 3)",
                            },
                            "loop_ref": "string — reflection pair id, alternative to an inline loop",
                            "condition": {
                                "description": "Only required when mode=conditional",
                                "type": "agent_decision",
                                "agent": "string — agent making the decision",
                            },
                            "parallel_group": {
                                "description": "Only required when mode=parallel_group",
                                "items": [{"agent": "string", "task": "string"}],
                            },
                        }
                    ],
                },
                "stage_modes_explained": {
                    "sequential": "Run one agent after another in sequence.",
                    "parallel_group": "Run multiple agents in parallel (fixed list).",
                    "fanout": "Split work across N independent instances of the same agent.",
                    "loop": "Generator→Critic loop for iterative refinement (e.g. implement→review).",
                    "conditional": "Agent decides which path to take next.",
                    "plan-driven": "Stage is driven by an approved plan (spec-plan-workflow).",
                    "run_pipeline": "Runs another named pipeline as this stage.",
                },
                "query_parameters": {
                    "base_hash": "Hash from the last read; a changed file answers 409 (stale).",
                    "dry_run": "1 returns the diff and the errors, writes nothing.",
                    "allow_lossy": "1 allows a save that drops YAML comments.",
                },
                "get_fields": {
                    "pipelines": "Framework pipelines as stored in role-defaults.yaml.",
                    "effective": "Pipelines as this project sees them (overrides applied).",
                    "effective_pairs": "Reflection pairs as this project sees them.",
                    "origins": "Per pipeline: framework, override or custom.",
                    "project": "The quality-pipelines section of project.yaml.",
                    "base_hash": "Hashes of the framework and project files.",
                },
                "available_pipelines": pipeline_names,
            },
        }


class ReflectionService:
    """Reflection-pair CRUD, backed by :class:`RoleDefaultsEditor` (issue #572)."""

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx
        self._editor = RoleDefaultsEditor(ctx)

    def read_reflection_pairs(self) -> dict:
        """Return the ``reflection_pairs`` block (always a list, empty if absent)."""
        pairs = self._editor.load().get("reflection_pairs") or []
        if not isinstance(pairs, list):
            pairs = []
        return {"reflection_pairs": pairs}

    def read_reflection_pair(self, pair_id: str) -> dict:
        """Return a single reflection pair by ``id`` or raise."""
        for pair in self.read_reflection_pairs().get("reflection_pairs", []):
            if isinstance(pair, dict) and pair.get("id") == pair_id:
                return {"reflection_pair": pair}
        raise FileNotFoundError(f"reflection pair not found: {pair_id}")

    def _save(self, change: Callable[[list], list], extra: dict, options: dict) -> dict:
        """Checked save of the changed list; the response carries the stored pairs."""
        def _change(old: Any) -> list:
            pairs = change(old if isinstance(old, list) else [])
            extra.update(reflection_pairs=pairs, count=len(pairs))
            return pairs

        return self._editor.save_checked("reflection_pairs", _change, extra=extra, **options)

    def write_reflection_pairs(self, pairs: list, **options: Any) -> dict:
        """Replace ONLY the ``reflection_pairs`` key in ``role-defaults.yaml``.

        ``options`` of all three writers: see :meth:`RoleDefaultsEditor.save_checked`.
        """
        return self._save(lambda _old: pairs, {}, options)

    def ensure_pair_id(self, pair: dict, pair_id: str | None = None) -> str:
        """Return a valid id for a reflection pair, generating one if missing."""
        if pair_id:
            pair["id"] = pair_id
            return pair_id
        if not pair.get("id"):
            existing = self.read_reflection_pairs().get("reflection_pairs", [])
            base = str(pair.get("generator") or "pair") + "-" + str(pair.get("critic") or "critic")
            idx = 1
            candidate = f"{base}-{idx}"
            old_ids = {p.get("id") for p in existing if isinstance(p, dict)}
            while candidate in old_ids:
                idx += 1
                candidate = f"{base}-{idx}"
            pair["id"] = candidate
        return pair["id"]

    def write_reflection_pair(self, pair_id: str, pair: dict, **options: Any) -> dict:
        """Create or update a single reflection pair by id."""
        resolved_id = self.ensure_pair_id(pair, pair_id)

        def _put(pairs: list) -> list:
            for i, existing in enumerate(pairs):
                if isinstance(existing, dict) and existing.get("id") == resolved_id:
                    pairs[i] = pair
                    return pairs
            return [*pairs, pair]

        return self._save(_put, {"reflection_pair": pair}, options)

    def delete_reflection_pair(self, pair_id: str, **options: Any) -> dict:
        """Delete a single reflection pair by id."""
        def _without(pairs: list) -> list:
            remaining = [p for p in pairs if not (isinstance(p, dict) and p.get("id") == pair_id)]
            if len(remaining) == len(pairs):
                raise FileNotFoundError(f"reflection pair not found: {pair_id}")
            return remaining

        return self._save(_without, {"deleted": pair_id}, options)

class ModelsService:
    """Model registry + pricing overlay + curation, the models.dev catalog
    (SDK snapshot / live API with class-level caching), provider/tier model
    resolution and suggestions — the model business domain extracted from
    :class:`AdminRequestHandler` (issue #572).

    The models.dev cache stays on the handler class (``ctx.handler_cls``):
    it is process-wide state the unit tests seed and reset directly, and the
    ``_MODELS_DEV_ERROR_TTL_SECONDS`` constant likewise lives on the handler.
    """

    # Overlay provider keys with no real models.dev catalog entry; kept in
    # sync with ``REGISTRY_ONLY`` in ``docs/ui/admin-ui.html``.
    CURATED_ONLY_PROVIDER_KEYS: ClassVar[set[str]] = {"mammouth", "continue"}

    def __init__(self, ctx: ServiceContext) -> None:
        self._ctx = ctx

    def _library_args(self) -> tuple[Path, Path, dict[str, Any]]:
        """Return ``(agent_meta_root, project_root, project config)``.

        The three arguments of every :mod:`lib.model_library` reader, so the
        admin UI resolves the same master/consumer layers as the CLI.
        """
        _ensure_scripts_on_path(self._ctx.root)
        return (
            self._ctx.agent_meta_root(), Path(self._ctx.root),
            self._project_config_snapshot(),
        )

    def resolve_writable_asset(self, kind: str) -> Path:
        """Return the file the admin may write for ``pricing``/``curation``.

        In a consumer this is always below ``.meta-config/``, never inside the
        framework checkout. A ``local`` library is seeded first: writing into a
        not-yet-seeded file would otherwise hide every framework value.
        """
        agent_meta_root, project_root, config = self._library_args()
        from lib import model_library  # type: ignore[import]

        target = model_library.writable_path(kind, agent_meta_root, project_root)
        if model_library.library_source(config) == "local":
            model_library.seed_local_library(agent_meta_root, project_root)
        return target

    def library_info(self) -> dict[str, str]:
        """Return the library role/source shown on the Models page."""
        agent_meta_root, project_root, config = self._library_args()
        from lib import model_library  # type: ignore[import]

        master = model_library.is_master(agent_meta_root, project_root)
        return {
            "role": "master" if master else "consumer",
            "source": model_library.library_source(config),
        }

    def _load_curation(self) -> dict:
        """Load the effective curation (all layers) for display.

        The ``lib`` import is lazy to mirror ``_load_viz_config``: the admin
        server must keep starting even when the ``lib`` package is not on
        ``sys.path`` at process boot.
        """
        args = self._library_args()
        from lib.model_library import load_effective_curation  # type: ignore[import]

        return load_effective_curation(*args)

    def _load_writable_curation(self) -> tuple[Path, dict]:
        """Return the writable curation file and its own content only.

        Framework-layer ids must not be copied into the project file.
        """
        path = self.resolve_writable_asset("curation")
        from lib.curation import load_curation_file  # type: ignore[import]

        return path, load_curation_file(path)

    def _collect_models(self) -> list[dict]:
        """Resolve the model registry + pricing overlay + curation into the
        enriched ``models`` list that powers both ``/api/models`` and
        ``/api/models/active``.

        Each entry exposes the legacy pricing fields (``input_cost``,
        ``output_cost``, ``cost_factor`` …) plus the new curation flags:

        * ``enabled``     — ``True`` unless the id is in ``curation.disabled``.
        * ``blacklisted`` — always ``False`` here. Blacklisted ids are filtered
          out during registry generation, so a blacklisted model never reaches
          this code path; the field is included for response-shape stability.
        """
        # Broken registry/pricing files degrade to the next layer with a
        # warning instead of raising HTTP 500 (C25 / #1592).
        args = self._library_args()
        from lib.model_library import (  # type: ignore[import]
            load_effective_pricing,
            load_effective_registry,
        )

        models = load_effective_registry(*args)
        prices = load_effective_pricing(*args)
        curation = self._load_curation()
        # Tolerant comparison (see _normalized_model_id): curation entries
        # written against older registry id formats must keep matching.
        disabled_ids = {
            _normalized_model_id(x) for x in curation.get("disabled", [])
            if isinstance(x, str) and x
        }

        for m in models:
            provider = m.get("provider", "")
            model_id = m.get("id", "")
            model_name = m.get("name") or model_id

            api_input = m.get("input_cost_api", 0.0)
            api_output = m.get("output_cost_api", 0.0)

            provider_prices = prices.get(provider, {})
            model_prices = provider_prices.get(model_id, {}) if isinstance(provider_prices, dict) else {}

            overlay_input = model_prices.get("input") if isinstance(model_prices, dict) else None
            overlay_output = model_prices.get("output") if isinstance(model_prices, dict) else None

            input_cost = overlay_input if overlay_input is not None else api_input
            output_cost = overlay_output if overlay_output is not None else api_output

            input_source = "Overlay" if overlay_input is not None else "API"
            output_source = "Overlay" if overlay_output is not None else "API"

            # Blended cost per 1M tokens (30% input, 70% output)
            cost_factor = round((input_cost * 0.3) + (output_cost * 0.7), 2)

            m["name"] = model_name
            m["input_cost"] = input_cost
            m["output_cost"] = output_cost
            m["input_source"] = input_source
            m["output_source"] = output_source
            m["cost_factor"] = cost_factor
            m["source_url"] = provider_prices.get("_url", "") if isinstance(provider_prices, dict) else ""
            m["enabled"] = _normalized_model_id(model_id) not in disabled_ids
            # Blacklisted ids are filtered during discovery and never appear in
            # the registry; surfaced models are therefore always non-blacklisted.
            m["blacklisted"] = False

        return models
    def _load_models_dev_data(
        self, force_refresh: bool = False, timeout: float = 30.0
    ) -> dict:
        """Load the models.dev catalog payload (class-level cached).

        Normal resolution order: fresh in-memory cache → SDK snapshot
        (``node_modules/@opencode-ai/models``) → live models.dev API → stale
        cache → short-TTL negative cache of the last total failure. An
        explicit ``force_refresh`` (the UI's ↻ button) bypasses all caches
        and reverses API/SDK precedence so a refresh actually reaches the
        network even when a stale SDK snapshot exists.

        ``timeout`` is forwarded to :meth:`_load_from_models_dev_api` (issue
        #1609: the catalog context's ``ctx.timeout`` is the single budget seam;
        the UI refresh keeps the 30 s default).

        A total failure returns ``{"source": "error", "error": <reason>,
        "providers": {}, "models": {}}`` and is negative-cached for
        ``_MODELS_DEV_ERROR_TTL_SECONDS`` so an unreachable network cannot
        turn every request into a fresh 30 s blocking fetch attempt.
        """
        cls = self._ctx.handler_cls
        now = time.time()

        if not force_refresh:
            cache = getattr(cls, '_models_dev_cache', None)
            cache_ts = getattr(cls, '_models_dev_cache_ts', 0)
            if cache and cache.get('source') == 'sdk':
                return cache
            if cache and cache.get('source') == 'api' and (now - cache_ts) < 3600:
                return cache
            error_cache = getattr(cls, '_models_dev_error', None)
            if (isinstance(error_cache, tuple) and len(error_cache) == 2
                    and (now - error_cache[1]) < self._ctx.handler_cls._MODELS_DEV_ERROR_TTL_SECONDS):
                return error_cache[0]

        if force_refresh:
            # Explicit refresh: live data wins over the (potentially stale)
            # bundled SDK snapshot; the snapshot is the offline fallback.
            loaded = self._load_from_models_dev_api(timeout=timeout)
            if not loaded:
                loaded = self._load_from_sdk_snapshot()
        else:
            loaded = self._load_from_sdk_snapshot()
            if not loaded:
                loaded = self._load_from_models_dev_api(timeout=timeout)

        if loaded:
            cls._models_dev_cache = loaded
            cls._models_dev_cache_ts = time.time()
            if hasattr(cls, '_models_dev_error'):
                delattr(cls, '_models_dev_error')
            return loaded

        # Total failure — serve any stale cache before reporting the error,
        # and stamp it as the negative-cache entry so subsequent requests
        # within the TTL re-serve the stale payload WITHOUT re-attempting the
        # (up to 30 s blocking) fetch.
        stale = getattr(cls, '_models_dev_cache', None)
        if stale:
            cls._models_dev_error = (stale, time.time())
            return stale
        detail = getattr(cls, '_models_dev_last_fetch_error', '') or 'No data available'
        error_payload = {"source": "error", "error": detail, "providers": {}, "models": {}}
        cls._models_dev_error = (error_payload, time.time())
        return error_payload
    def _load_from_sdk_snapshot(self) -> dict | None:
        try:
            snapshot_path = resolve_asset(self._ctx.root, "node_modules",
                                          "@opencode-ai", "models", "dist", "snapshot.js")
            if not snapshot_path.exists():
                return None

            content = snapshot_path.read_text(encoding="utf-8")
            prefix = 'JSON.parse("'
            start = content.find(prefix)
            if start == -1:
                return None
            start += len(prefix)
            # Find closing ") before \nexport
            end = content.find('")' + '\nexport', start)
            if end == -1:
                # Fallback: find last ") before export
                export_pos = content.find('\nexport const providers', start)
                if export_pos == -1:
                    return None
                end = content.rfind('")', start, export_pos)
                if end == -1:
                    return None

            json_str = content[start:end]
            # Unescape JS string: \" → "  \\ → \
            json_str = json_str.replace('\\\\', '\x00bs\x00')
            json_str = json_str.replace('\\"', '"')
            json_str = json_str.replace('\x00bs\x00', '\\')
            data = json.loads(json_str)

            generated_at = ""
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith("export const generatedAt = "):
                    quote_start = stripped.find('"')
                    if quote_start != -1:
                        quote_end = stripped.find('"', quote_start + 1)
                        if quote_end != -1:
                            generated_at = stripped[quote_start + 1:quote_end]
                    break

            return {
                "source": "sdk",
                "generated_at": generated_at,
                "providers": data.get("providers", {}),
                "models": data.get("models", {}),
            }
        except Exception as exc:  # noqa: BLE001
            self._ctx.handler_cls._models_dev_last_fetch_error = f"SDK snapshot read failed: {exc}"
            return None
    def _load_from_models_dev_api(self, timeout: float = 30.0) -> dict | None:
        try:
            from urllib.request import Request, urlopen

            req = Request("https://models.dev/catalog.json",
                          headers={"User-Agent": "agent-meta-admin/1.0"})
            with urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            # Success — clear any stale failure reason so the error payload
            # never reports an ancient message after a later recovery.
            self._ctx.handler_cls._models_dev_last_fetch_error = ""
            return {
                "source": "api",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "providers": data.get("providers", {}),
                "models": data.get("models", {}),
            }
        except Exception as exc:  # noqa: BLE001
            # Record WHY the fetch failed so the error payload returned to the
            # UI can explain itself instead of a bare "No data available".
            self._ctx.handler_cls._models_dev_last_fetch_error = f"models.dev fetch failed: {exc}"
            return None
    def _apply_pricing_overlay(self, providers: dict) -> dict:
        """Merge the effective pricing overlay on top of models.dev provider data.

        Two behaviors, mirroring how ``_collect_models`` already merges the
        overlay into the Legacy registry view:

        * **Override** — if the overlay's provider key matches a real
          models.dev provider id (e.g. ``anthropic``), matching model ids get
          their ``cost.input``/``cost.output`` replaced by the overlay value.
          Overridden models are tagged ``_costSource: "overlay"`` so the UI
          can surface provenance.
        * **Curated** — if the overlay's provider key is listed in
          ``CURATED_ONLY_PROVIDER_KEYS`` (no real models.dev catalog entry,
          e.g. Mammouth — a flat-fee multi-model gateway with no public
          per-token pricing), a synthetic provider node is added with
          ``source: "curated"`` so the models.dev live view can render it
          with a provenance badge instead of the previous strikethrough
          workaround.

        Always returns a NEW dict: a shallow copy of ``providers`` when the
        overlay does not apply (missing/unreadable file, no ``prices`` map),
        the merged copy otherwise. ``providers`` itself is never mutated in
        place (the caller may hold a reference to the cached models.dev
        payload), so a caller is free to mutate the returned mapping.
        """
        args = self._library_args()
        from lib.model_library import load_effective_pricing  # type: ignore[import]

        prices = load_effective_pricing(*args)
        merged = dict(providers)
        for provider_key, provider_prices in prices.items():
            if not isinstance(provider_prices, dict):
                continue
            model_entries = {
                k: v for k, v in provider_prices.items()
                if not k.startswith("_") and isinstance(v, dict)
            }
            if not model_entries:
                continue

            if provider_key in merged:
                # Override path: real models.dev provider — patch matching models only.
                provider_node = dict(merged[provider_key])
                models = dict(provider_node.get("models", {}))
                overlay_prefix = f"{provider_key}/"
                for model_id, price in model_entries.items():
                    # config/pricing-overlay.yaml key format is inconsistent
                    # across providers: anthropic/gemini/mammouth use bare ids
                    # matching models.dev directly, but opencode-go's ids are
                    # prefixed with "opencode-go/" (that prefix IS the real,
                    # runnable model id for this framework's `model:` config
                    # field — model-registry.json's own `id` matches it, and
                    # the legacy /models-legacy view resolves correctly off of
                    # that). The live models.dev catalog itself only knows the
                    # bare id, so try both before giving up — without this,
                    # every opencode-go override silently no-ops and the UI
                    # falls back to models.dev's own (inapplicable, since
                    # opencode-go is a flat-fee gateway with no real per-token
                    # cost) pricing guess instead of our curated $0 override.
                    resolved_id = model_id if model_id in models else None
                    if resolved_id is None and model_id.startswith(overlay_prefix):
                        bare_id = model_id[len(overlay_prefix):]
                        if bare_id in models:
                            resolved_id = bare_id
                    if resolved_id is None:
                        continue
                    model = dict(models[resolved_id])
                    cost = dict(model.get("cost") or {})
                    if price.get("input") is not None:
                        cost["input"] = price["input"]
                    if price.get("output") is not None:
                        cost["output"] = price["output"]
                    model["cost"] = cost
                    model["_costSource"] = "overlay"
                    models[resolved_id] = model
                provider_node["models"] = models
                merged[provider_key] = provider_node
            elif provider_key in self.CURATED_ONLY_PROVIDER_KEYS:
                # Curated path: no real models.dev slug for this provider.
                curated_models = {}
                for model_id, price in model_entries.items():
                    curated_models[model_id] = {
                        "id": model_id,
                        "name": price.get("name") or model_id,
                        "cost": {"input": price.get("input"), "output": price.get("output")},
                    }
                merged[provider_key] = {
                    "name": provider_prices.get("_name") or provider_key.capitalize(),
                    "models": curated_models,
                    "source": "curated",
                }
            # else: overlay key doesn't match a real provider and isn't on
            # the curated allow-list — inert legacy data, ignored.
        return merged
    def _read_model_source_prefs(self) -> dict:
        """Load the per-provider model-source map from ``project.yaml``.

        Returns a ``{provider_name: "registry"|"modelsdev"}`` dict, dropping
        any entries whose value is not a recognised source. Missing/invalid
        section yields ``{}`` (every provider then defaults to the central
        ``default-model-source`` from ``config/ai-providers.yaml``, see
        ``_default_model_source``).
        """
        project = self._ctx.config_manager.read("project") or {}
        prefs = project.get("model-source-preference") if isinstance(project, dict) else None
        if not isinstance(prefs, dict):
            return {}
        return {
            str(k): v for k, v in prefs.items()
            if isinstance(v, str) and v in VALID_MODEL_SOURCES
        }
    def _default_model_source(self) -> str:
        """Read the framework-wide default model source from
        ``config/ai-providers.yaml`` -> ``default-model-source``.

        Falls back to ``_FALLBACK_MODEL_SOURCE`` when the file or key is
        missing (older projects synced before this key existed) or the value
        is not one of ``VALID_MODEL_SOURCES``.
        """
        try:
            path = self._ai_providers_path()
            if not path.exists():
                return _FALLBACK_MODEL_SOURCE
            data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
            value = data.get("default-model-source") if isinstance(data, dict) else None
            if isinstance(value, str) and value in VALID_MODEL_SOURCES:
                return value
            return _FALLBACK_MODEL_SOURCE
        except Exception:  # noqa: BLE001
            return _FALLBACK_MODEL_SOURCE
    def _resolve_model_source(self, provider_name: str) -> str:
        """Resolve the effective source for ``provider_name`` (per-provider
        override from ``project.yaml``, or the central default when unset)."""
        return self._read_model_source_prefs().get(provider_name, self._default_model_source())

    def _effective_model_catalog_config(self, *, warn: Any = None) -> dict[str, Any]:
        """Resolve effective model-catalog config (framework defaults + project override)."""
        agent_meta_root, _project_root, project_config = self._library_args()
        return resolve_model_catalog_config(agent_meta_root, project_config, warn=warn)

    def _model_catalog_unknown_sources(self, project_config: Any | None = None) -> list[str]:
        """Unknown source names referenced by project model-catalog block (ignored, no crash)."""
        if not isinstance(project_config, dict):
            project_config = self._project_config_snapshot()
        block = project_config.get("model-catalog") if isinstance(project_config, dict) else None
        if not isinstance(block, dict):
            return []
        agent_meta_root, _project_root, _cfg = self._library_args()
        framework = load_framework_model_sources(agent_meta_root)
        known = set((framework.get("sources") or {}).keys()) if isinstance(framework, dict) else set()
        unknown: list[str] = []
        seen: set[str] = set()
        overrides = block.get("source_overrides")
        if isinstance(overrides, dict):
            for name in overrides.keys():
                if isinstance(name, str) and name not in known and name not in seen:
                    seen.add(name)
                    unknown.append(name)
        enabled = block.get("enabled_sources")
        if isinstance(enabled, list):
            for name in enabled:
                if isinstance(name, str) and name not in known and name not in seen:
                    seen.add(name)
                    unknown.append(name)
        return unknown
    def _provider_model_tiers(self, provider_name: str) -> dict:
        """Return the ``model-tiers`` map for ``provider_name`` from
        ``ai-providers.yaml`` (``{}`` when absent)."""
        path = self._ai_providers_path()
        if not path.exists():
            return {}
        try:
            data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError, yaml.YAMLError):
            return {}
        if not isinstance(data, dict):
            return {}
        providers = data.get("providers") or {}
        # Explicit parentheses: ``x or {} if cond else {}`` relies on the
        # conditional binding looser than ``or``. The intent is "guard the
        # lookup, then default", so say it directly (behaviour unchanged).
        conf = (providers.get(provider_name) or {}) if isinstance(providers, dict) else {}
        tiers = (conf.get("model-tiers") or {}) if isinstance(conf, dict) else {}
        return tiers if isinstance(tiers, dict) else {}
    def _suggestions_from_registry(self, provider_name: str) -> list[dict]:
        """Registry-sourced model suggestions for ``provider_name``.

        The provider's tier values pin down which registry provider slug(s)
        (e.g. ``opencode-go``, ``anthropic``) belong to this framework
        provider, and only active (non-disabled) models for those slugs are
        returned. When no slug can be inferred, ``[]`` is returned — the
        previous behaviour of offering ALL active models flooded datalists
        with cross-provider ids that would corrupt the config if selected
        (e.g. Gemini's bare ``gemini-*`` tier ids do not exist in a registry
        that only carries anthropic + opencode-go entries).
        """
        models = [m for m in self._collect_models() if m.get("enabled")]
        tier_vals = [str(v) for v in self._provider_model_tiers(provider_name).values() if v]
        registry_slugs: set = set()
        for model_id in tier_vals:
            if "/" in model_id:
                prefix = model_id.split("/", 1)[0]
                for m in models:
                    if str(m.get("id", "")).startswith(prefix + "/"):
                        slug = m.get("provider")
                        if slug:
                            registry_slugs.add(slug)
            else:
                for m in models:
                    if m.get("id") == model_id:
                        slug = m.get("provider")
                        if slug:
                            registry_slugs.add(slug)
        if not registry_slugs:
            return []
        selected = [m for m in models if m.get("provider") in registry_slugs]
        ids_by_provider = self._registry_model_ids_by_provider()
        out: list[dict] = []
        for m in selected:
            provider = str(m.get("provider") or "")
            model_id = str(m.get("id") or "")
            # Namespaced ids of a mixed-convention provider are extras
            # (OpenRouter entries under ``anthropic``), not runnable model
            # ids: offering them invites a broken ``model:`` value.
            if (provider and model_id.startswith(f"{provider}/")
                    and not self._is_unanimously_namespaced(
                        ids_by_provider.get(provider, set()), provider)):
                continue
            out.append({"id": model_id, "name": m.get("name") or model_id, "provider": provider})
        return out
    def _registry_model_ids_by_provider(self) -> dict[str, set[str]]:
        """Map every registry provider slug to the set of its registry ids.

        Reads the SAME effective library ``_collect_models()`` uses, so ids resolved
        through :meth:`_resolve_registry_model_id` always line up with the
        ids ``_collect_models`` looks the pricing overlay up by.
        """
        out: dict[str, set[str]] = {}
        try:
            collected = self._collect_models()
        except Exception:  # noqa: BLE001
            return out
        for m in collected:
            provider = str(m.get("provider") or "")
            model_id = str(m.get("id") or "")
            if provider and model_id:
                out.setdefault(provider, set()).add(model_id)
        return out
    @staticmethod
    def _is_unanimously_namespaced(ids: set[str], provider_slug: str) -> bool:
        """True when every registry id of ``provider_slug`` is namespaced.

        A provider with even one bare id follows the canonical bare
        convention; its namespaced ids are then provider extras (e.g.
        OpenRouter entries under ``anthropic``), never runnable ids to offer
        or persist. An empty id set is not namespaced.
        """
        return bool(ids) and all(i.startswith(f"{provider_slug}/") for i in ids)
    def _resolve_registry_model_id(
        self,
        provider_slug: str,
        raw_id: str,
        ids_by_provider: dict[str, set[str]] | None = None,
    ) -> str:
        """Delegate to the pure catalog resolver (issue #1609, RVW2-02).

        Registry id conventions are PER MODEL, not per provider: anthropic
        carries bare canonical ids (``claude-opus-5``) AND namespaced
        OpenRouter extras (``anthropic/claude-opus-4.8-fast``), while
        opencode-go namespaces every id. The single implementation lives in
        :func:`lib.provider_catalog.resolve_registry_model_id` so the admin
        path and the catalog adapters can never drift apart (AC3 equivalence):

        1. the bare id exists in the registry for this provider → bare;
        2. EVERY registry id of this provider is namespaced (unanimous
           convention) → namespaced, even when the exact id is not in the
           registry yet (a not-yet-synced opencode-go model stays runnable
           as ``opencode-go/<raw>``);
        3. otherwise → bare. A mixed-convention provider (anthropic) follows
           the canonical bare convention: a namespaced OpenRouter extra is
           never promoted, even when the bare id is missing from the registry.

        No provider names are hardcoded; the convention is derived entirely
        from the registry. Callers resolving many ids should pass
        ``ids_by_provider`` (from :meth:`_registry_model_ids_by_provider`)
        to avoid re-reading the registry per model. The resolved id is what
        ``_collect_models()`` looks the pricing overlay up by and what
        ``roles.py::_resolve_tier_to_model`` persists verbatim into the
        ``model:`` frontmatter — both consumers need the exact registry id.
        """
        root = self._ctx.root
        _ensure_scripts_on_path(root)
        from lib.provider_catalog import resolve_registry_model_id  # type: ignore[import]

        if ids_by_provider is None:
            ids_by_provider = self._registry_model_ids_by_provider()
        return resolve_registry_model_id(ids_by_provider, provider_slug, raw_id)
    def _suggestions_from_models_dev(self, provider_name: str, *, include_deprecated: bool = False) -> list[dict]:
        """models.dev-sourced model suggestions for ``provider_name``.

        Returns ``[]`` for providers without a models.dev catalog slug.
        Suggestion ids match the registry's PER-MODEL id convention (see
        :meth:`_resolve_registry_model_id`): bare models.dev ids stay 1:1
        where the registry is bare (anthropic, google, github-copilot) and
        get the ``<slug>/`` prefix where the registry is namespaced
        (currently opencode-go) — the value persisted on save (model-tiers /
        tier-preset / provider-tier overrides) must be the runnable config
        id, and ``roles.py::_resolve_tier_to_model`` passes it through
        verbatim. The ``provider`` field always carries the models.dev slug
        (e.g. ``opencode-go``) as namespace info for display.
        """
        slug = PROVIDER_MODELSDEV_SLUGS.get(provider_name)
        if not slug:
            return []
        # Respect effective model-catalog config: disabled models.dev source -> no suggestions.
        try:
            effective = self._effective_model_catalog_config()
            if slug not in set(enabled_modelsdev_slugs(effective)):
                return []
        except Exception:  # noqa: BLE001 - fail open to compatibility for broken config reads
            pass
        data = (self._ctx.handler or self)._load_models_dev_data()
        providers = self._apply_pricing_overlay(dict(data.get("providers", {})))
        node = providers.get(slug)
        if not isinstance(node, dict):
            return []
        ids_by_provider = self._registry_model_ids_by_provider()
        out: list[dict] = []
        for m in (node.get("models") or {}).values():
            raw_id = m.get("id")
            if not raw_id:
                continue
            if not include_deprecated and is_deprecated_model(m):
                continue
            suggestion_id = self._resolve_registry_model_id(slug, str(raw_id), ids_by_provider)
            out.append({
                "id": suggestion_id,
                "name": m.get("name") or raw_id,
                "provider": slug,
                "status": model_status(m),
                "deprecated": is_deprecated_model(m),
            })
        return out
    # ------------------------------------------------------------------ #
    # Provider catalog (issue #1609, IC-3)                               #
    # ------------------------------------------------------------------ #

    #: Catalog sources whose entries the runtime can actually execute.
    _LIVE_CATALOG_SOURCES = frozenset({"modelsdev", "runtime", "provider-api"})

    def _providers_document(self) -> dict[str, Any]:
        """Load the full ``config/ai-providers.yaml`` document (root block included).

        The catalog layer needs the sibling ``model-catalog`` root block
        (adapter definitions, timeouts), which
        :func:`lib.providers.load_providers_config` strips down to the bare
        provider mapping. Optional-file semantics: a missing/malformed registry
        yields ``{}`` and the catalog collapses to static provider rows instead
        of surfacing an HTTP 500.
        """
        path = self._ai_providers_path()
        try:
            data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError, yaml.YAMLError):
            return {}
        return data if isinstance(data, dict) else {}

    def _project_config_snapshot(self) -> dict[str, Any]:
        """Read ``.meta-config/project.yaml`` as a dict (never raises).

        The hot-write opt-in (``model-catalog-hotload``) and the secret
        allow-list (``allow-committed-secrets``) are project data; an absent
        config manager (unit tests, headless use) degrades to ``{}`` so the
        catalog stays read-only.
        """
        try:
            data = self._ctx.config_manager.read("project")
        except Exception:  # noqa: BLE001 - a broken config must not 500 the catalog
            return {}
        return data if isinstance(data, dict) else {}

    def _catalog_context(self, force: bool = False) -> Any:
        """Build the catalog context wired to this service (IC-3).

        Root, the resolved providers document (both layouts), the project
        config snapshot, both timeouts from the ``model-catalog`` root block,
        the pure registry id resolver and the models.dev loader are injected
        here — :mod:`lib.provider_catalog` itself never reads project files or
        branches on provider names.
        """
        root = Path(self._ctx.root)
        _ensure_scripts_on_path(root)
        from lib import provider_catalog  # type: ignore[import]
        from lib.model_discovery import _positive_float  # type: ignore[import]

        document = self._providers_document()
        block = document.get("model-catalog")
        block = block if isinstance(block, Mapping) else {}
        timeout = _positive_float(
            block.get("http-timeout"), provider_catalog.CATALOG_HTTP_TIMEOUT
        )
        # Resolve the registry id map ONCE per catalog run: the modelsdev
        # adapter calls the resolver per model, and an unbound resolver would
        # re-read model-registry.json + pricing overlay for every entry (F2).
        ids_by_provider = self._registry_model_ids_by_provider()
        return provider_catalog.CatalogContext(
            root=root,
            providers_config=document,
            project_config=self._project_config_snapshot(),
            agent_meta_root=self._ctx.agent_meta_root(),
            timeout=timeout,
            total_budget=_positive_float(
                block.get("total-budget"), provider_catalog.CATALOG_TOTAL_BUDGET_SECONDS
            ),
            force=force,
            resolve_registry_id=lambda slug, raw: self._resolve_registry_model_id(
                slug, raw, ids_by_provider
            ),
            modelsdev_loader=self._catalog_modelsdev_loader(timeout),
        )

    def _catalog_modelsdev_loader(
        self, timeout: float = 30.0
    ) -> Callable[[bool], dict[str, Any] | None]:
        """Return a per-catalog-run memoizing models.dev loader (F4, #1609).

        ``refresh()`` builds every provider catalog in parallel and FOUR
        providers declare a ``modelsdev-slug`` (Claude, Gemini, Opencode,
        Copilot). After :meth:`_invalidate_models_dev_caches` each thread would
        otherwise issue its own ``_load_from_models_dev_api`` request — up to
        four identical API calls per refresh. The memo is scoped to ONE catalog
        context (= one run), not process-wide: the loader's own TTL/SDK cache
        stays authoritative across requests, and the lock serializes the
        threads onto exactly one fetch. Failures are memoized too (``None``), so
        an unreachable network is probed once per run, not once per provider.

        ``timeout`` is the catalog ``http-timeout`` (IC-1 root block) and is
        forwarded to ``_load_from_models_dev_api``/``_load_models_dev_data``.
        """
        memo: dict[bool, dict[str, Any] | None] = {}
        lock = threading.Lock()

        def load(force: bool) -> dict[str, Any] | None:
            key = bool(force)
            with lock:
                if key not in memo:
                    memo[key] = self._modelsdev_loader(key, timeout=timeout)
                return memo[key]

        return load

    def _modelsdev_loader(
        self, force: bool, *, timeout: float = 30.0
    ) -> dict[str, Any] | None:
        """models.dev payload for the catalog adapter (IC-3/RVW2-03).

        ``force=True`` calls the live API loader directly — deliberately NOT
        ``_load_models_dev_data`` — so ``_load_from_sdk_snapshot`` provably
        never runs during a refresh (AC2). A successful forced payload is
        mirrored into the class-level models.dev cache so the elements AFTER a
        refresh (``GET /api/models-dev``, suggestions) keep serving the fresh
        live data instead of a stale SDK snapshot — without a second network
        call (F3). ``force=False`` keeps the documented "SDK primary, API
        fallback" path and routes through the handler seam so unit tests can
        keep monkeypatching ``AdminRequestHandler._load_models_dev_data``.
        ``timeout`` is passed through in both directions. Returns ``None`` when
        the loader yields no payload.
        """
        if force:
            payload = self._load_from_models_dev_api(timeout=timeout)
            if isinstance(payload, dict) and payload:
                cls = self._ctx.handler_cls
                with _MODELS_DEV_CACHE_LOCK:
                    cls._models_dev_cache = payload
                    cls._models_dev_cache_ts = time.time()
                    if hasattr(cls, "_models_dev_error"):
                        delattr(cls, "_models_dev_error")
                return payload
            return None
        payload = (self._ctx.handler or self)._load_models_dev_data(timeout=timeout)
        return payload if isinstance(payload, dict) and payload else None

    @staticmethod
    def _catalog_targets(provider: str | None, configured: list[str]) -> list[str]:
        """Resolve the requested provider filter; unknown -> error.

        Raises :class:`_UnknownProviderError` (``"unknown provider: <name>"``),
        which the routes map to ``400 {"error": ...}`` (IC-3) — never to the
        generic 500 and never by matching message strings (F11).
        """
        if provider is None:
            return list(configured)
        if provider not in configured:
            raise _UnknownProviderError(f"unknown provider: {provider}")
        return [provider]

    def _get_catalog(self, provider: str | None = None) -> dict[str, Any]:
        """Return the ``GET /api/model-catalog`` envelope (AC1).

        ``{"generated_at", "providers": [<ProviderCatalog-as-dict>]}``; every
        provider row carries the full AC1 field set including ``models``,
        ``source_status``, ``live``/``registry_live``/``static_only``.
        """
        root = Path(self._ctx.root)
        _ensure_scripts_on_path(root)
        from lib import provider_catalog  # type: ignore[import]

        ctx = self._catalog_context()
        configured = provider_catalog.configured_providers(ctx.providers_config)
        targets = self._catalog_targets(provider, configured)
        catalogs = provider_catalog.get_all_catalogs(ctx, providers=targets)
        return {
            "generated_at": _utc_now_iso(),
            "providers": [_catalog_dict(catalog) for catalog in catalogs],
        }

    def _catalog_provider(self, provider_name: str) -> dict[str, Any]:
        """Return the full catalog row for one provider (AC1 shape).

        Thin single-provider accessor over :meth:`_get_catalog`; raises
        :class:`_UnknownProviderError` (``"unknown provider: <name>"``) for an
        unconfigured provider. Suggestions and the ``catalog`` response object
        both derive from this row, so UI and dropdown can never disagree.
        """
        envelope = self._get_catalog(provider_name)
        rows = envelope.get("providers") or []
        return rows[0] if rows else {}

    def _refresh_catalog(self, provider: str | None = None) -> dict[str, Any]:
        """Refresh catalogs without a restart and attach the hot-write result.

        Order: validate the provider (unknown ->
        :class:`_UnknownProviderError`), invalidate BOTH models.dev caches,
        force-fetch through :func:`lib.provider_catalog.refresh`, then run the
        opt-in hot-write for every provider that declares a
        ``catalog-write-target``. Adapter failures stay per-provider data
        (HTTP 200, ``error`` on the row).
        """
        root = Path(self._ctx.root)
        _ensure_scripts_on_path(root)
        from lib import provider_catalog  # type: ignore[import]

        ctx = self._catalog_context(force=True)
        configured = provider_catalog.configured_providers(ctx.providers_config)
        self._catalog_targets(provider, configured)  # validates before any cache reset
        self._invalidate_models_dev_caches()
        catalogs = provider_catalog.refresh(provider, ctx) if configured else []
        rows = [_catalog_refresh_row(catalog) for catalog in catalogs]
        self._attach_hotload(rows, catalogs, ctx.providers_config)
        return {"refreshed_at": _utc_now_iso(), "providers": rows}

    def _attach_hotload(
        self,
        rows: list[dict[str, Any]],
        catalogs: list[Any],
        providers_config: Mapping[str, Any],
    ) -> None:
        """Attach the IC-5 hot-write result to refreshed provider rows (AC4).

        Runs for providers that declare ``catalog-write-target``. The single
        project opt-in (``model-catalog-hotload``) is enforced inside the
        writer, so an opted-out project reports ``hotload.enabled == False``
        without any file I/O — and a refresh never fails because of the
        hot-write (``error`` is reported in the object, the route stays 200).
        """
        root = Path(self._ctx.root)
        _ensure_scripts_on_path(root)
        from lib.opencode_model_catalog import (  # type: ignore[import]
            hotload_provider_models,
        )

        providers = providers_config.get("providers")
        providers = providers if isinstance(providers, Mapping) else {}
        project_config = self._project_config_snapshot()
        manager = self._ctx.config_manager
        backup = getattr(manager, "_backup", None) if manager is not None else None
        for row, catalog in zip(rows, catalogs):
            entry = providers.get(catalog.provider)
            if not isinstance(entry, Mapping) or not entry.get("catalog-write-target"):
                continue
            try:
                result = hotload_provider_models(
                    root,
                    catalog.provider,
                    providers_config,
                    [catalog],
                    project_config=project_config,
                    backup=backup,
                )
            except Exception as exc:  # noqa: BLE001 - refresh stays 200
                row["hotload"] = {
                    "enabled": True,
                    "written_ids": [],
                    "skipped_reason": None,
                    "target_file": None,
                    "error": f"hotload-failed: {exc}",
                }
                continue
            row["hotload"] = {
                "enabled": result.enabled,
                "written_ids": list(result.written_ids),
                "skipped_reason": result.skipped_reason,
                "target_file": result.target_file,
                "error": result.error,
            }

    def _suggestions_from_catalog(
        self, provider_name: str, catalog: dict[str, Any] | None = None, *, include_deprecated: bool = False
    ) -> list[dict]:
        """Union model suggestions from the provider catalog (AC3/IC-3).

        Replaces the former single-source contract: for a modelsdev-sourced
        provider the suggestions are the union of models.dev, the runtime probe
        and the configured provider API — that is what the runtime can actually
        execute, and new models must reach every dropdown without a reload.
        ``hidden`` entries are always filtered; deprecated entries are filtered
        unless ``include_deprecated`` is set. ``context_length``/``minimum_plan``
        ride along for the UI.

        A provider whose registry predates the catalog keys (no live source
        configured) keeps the models.dev-only result; an empty return value is
        the caller's signal to fall back to :meth:`_suggestions_from_registry`.

        ``catalog`` sentinel (F5): ``None`` means "not supplied — build it";
        an empty ``{}`` means "the catalog row is unavailable" (unknown
        provider / unreadable registry) and takes the models.dev-only path.
        Callers that already hold the row pass it explicitly; they must pass
        ``{}`` — never ``None`` — for a failed lookup.
        """
        if catalog is None:
            catalog = self._catalog_provider(provider_name)
        sources = catalog.get("sources") or []
        if not (set(sources) & self._LIVE_CATALOG_SOURCES):
            # Legacy registry without `catalog-sources`: keep the previous
            # models.dev-only behaviour instead of surfacing static tier ids as
            # if they were live catalog entries.
            return self._suggestions_from_models_dev(provider_name, include_deprecated=include_deprecated)
        out: list[dict] = []
        seen: set[str] = set()
        for entry in catalog.get("models") or []:
            if not isinstance(entry, Mapping):
                continue
            if entry.get("hidden"):
                continue
            if not include_deprecated and entry.get("deprecated"):
                continue
            model_id = entry.get("id")
            if not model_id or model_id in seen:
                continue
            seen.add(model_id)
            item: dict[str, Any] = {
                "id": model_id,
                "name": entry.get("name") or model_id,
                "provider": entry.get("provider") or "",
                "status": str(entry.get("status") or ("deprecated" if entry.get("deprecated") else "")),
                "deprecated": bool(entry.get("deprecated")),
            }
            if entry.get("context_length") is not None:
                item["context_length"] = entry["context_length"]
            if entry.get("minimum_plan"):
                item["minimum_plan"] = entry["minimum_plan"]
            out.append(item)
        return out

    def _invalidate_models_dev_caches(self) -> None:
        """Drop both models.dev caches atomically (IC-3/RVW-04).

        One module-wide lock guards the class-level cache trio
        (``_models_dev_cache``/``_models_dev_cache_ts``/``_models_dev_error``)
        AND the provider-catalog ``source="modelsdev"`` entries, so a reader
        never observes a half-invalidated state. The refetch runs outside the
        lock; callers (:meth:`_refresh_catalog`,
        ``POST /api/models-dev/refresh``) share this single invalidation path.
        """
        cls = self._ctx.handler_cls
        _ensure_scripts_on_path(Path(self._ctx.root))
        from lib import provider_catalog  # type: ignore[import]

        with _MODELS_DEV_CACHE_LOCK:
            for attr in ("_models_dev_cache", "_models_dev_cache_ts", "_models_dev_error"):
                if hasattr(cls, attr):
                    delattr(cls, attr)
            provider_catalog.clear_cache(source="modelsdev")

    def _ai_providers_path(self) -> Path:
        """Resolve the path to ``config/ai-providers.yaml`` for either layout."""
        return resolve_asset(self._ctx.root, "config", "ai-providers.yaml")
    def _list_providers(self) -> list[dict]:
        """Return the configured AI providers with their model tiers/aliases."""
        path = self._ai_providers_path()
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as fh:
            data = yaml_safe_load(fh) or {}
        providers = data.get("providers") or {}
        if not isinstance(providers, dict):
            return []
        out: list[dict] = []
        for name, conf in providers.items():
            if not isinstance(conf, dict):
                continue
            tiers = conf.get("model-tiers") or {}
            aliases = conf.get("model-aliases") or {}
            if not isinstance(tiers, dict):
                tiers = {}
            if not isinstance(aliases, dict):
                aliases = {}
            out.append({
                "name": name,
                "display_name": conf.get("display-name") or name,
                "has_model_tiers": bool(tiers),
                "model_tiers": tiers,
                "model_aliases": aliases,
            })
        out.sort(key=lambda p: p["name"].lower())
        return out
    def _list_platforms(self) -> list[dict]:
        """Return distinct platform prefixes derived from ``agents/2-platform/``."""
        names: set[str] = {"agent-meta", "generic"}
        known_roles = sorted(
            (r["name"] for r in self._list_roles()),
            key=len,
            reverse=True,
        )
        platform_dir = resolve_asset(self._ctx.root, "agents", "2-platform")
        if platform_dir.is_dir():
            for entry in platform_dir.glob("*.md"):
                stem = entry.stem
                if "-" not in stem:
                    continue
                prefix = None
                for role in known_roles:
                    suffix = f"-{role}"
                    if stem.endswith(suffix) and len(stem) > len(suffix):
                        prefix = stem[: -len(suffix)]
                        break
                if prefix is None:
                    prefix = stem.rsplit("-", 1)[0]
                if prefix:
                    names.add(prefix)
        return [{"name": n} for n in sorted(names, key=str.lower)]
    def _list_roles(self) -> list[dict]:
        """Return the role names declared in ``role-defaults.yaml``."""
        hierarchy = TemplateService(self._ctx).build_agent_hierarchy()
        rolenames = sorted(
            (r.get("name") for r in hierarchy.get("roles") or [] if r.get("name")),
            key=str.lower,
        )
        return [{"name": n} for n in rolenames]

@functools.lru_cache(maxsize=8)
def _read_ui_bundle(path: str, mtime_ns: int, size: int) -> bytes:
    """Cached UI bundle read, keyed by path + mtime + size (auto-invalidating)."""
    return Path(path).read_bytes()


_HELP_ID_RE = re.compile(r"^<!--\s*help-id:\s*(\S+)\s*-->\s*$")


@functools.lru_cache(maxsize=4)
def _parse_help_docs(content: str) -> dict:
    """Parse help-id blocks out of admin-ui-reference.md content.

    Content-keyed cache: the handler re-reads the file per request, but the
    parse only runs again when the text actually changed.
    """
    help_map: dict[str, str] = {}
    current_id = None
    current_text: list[str] = []

    for line in content.splitlines():
        match = _HELP_ID_RE.match(line)
        if match:
            # Save previous block if exists
            if current_id:
                help_map[current_id] = "\n".join(current_text).strip()
            current_id = match.group(1)
            current_text = []
        elif line.startswith(("### ", "## ")):
            # A new heading stops the current block parsing until the next help-id
            if current_id:
                help_map[current_id] = "\n".join(current_text).strip()
                current_id = None
        elif current_id:
            # Skip other HTML comments like <!-- last-updated -->
            if line.startswith("<!--"):
                continue
            current_text.append(line)

    # Catch the last one
    if current_id:
        help_map[current_id] = "\n".join(current_text).strip()

    return help_map


class AdminRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler — dispatches to GET/PUT/POST routes.

    Class-level attributes are populated by :class:`AdminServer` before the
    server starts. They are intentionally shared across requests because the
    handler instance is recreated on every connection.
    """

    config_manager: ConfigManager
    sync_executor: SyncExecutor
    viz_manager: VizManager
    config_watcher: ConfigWatcher
    mode: str
    root: Path
    version: str
    bind_host: str
    bind_port: int

    # ------------------------------------------------------------------ #
    # Logging                                                            #
    # ------------------------------------------------------------------ #

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress default request-log line; keep stderr clean.
        return

    # ------------------------------------------------------------------ #
    # Response helpers                                                   #
    # ------------------------------------------------------------------ #

    def _send_json(self, payload: Any, status: int = 200,
                   extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, text: str, status: int = 200, content_type: str = "text/plain; charset=utf-8") -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _content_length(self) -> int:
        """Validate the request's ``Content-Length`` before any body read.

        Fail-closed (issue #1592): a malformed or negative length raises
        ``ValueError`` (HTTP 400), an oversized or unsupported chunked body
        raises ``PayloadTooLargeError`` (HTTP 413) / ``ValueError`` without
        touching ``rfile``. ``close_connection`` is set so the server does
        not try to parse an unread/ambiguous body as the next request.
        """
        raw = self.headers.get("Content-Length")
        if raw is None or str(raw).strip() == "":
            length = 0
        else:
            try:
                length = int(str(raw).strip())
            except (TypeError, ValueError) as exc:
                self.close_connection = True
                raise ValueError(f"invalid Content-Length header: {raw!r}") from exc
            if length < 0:
                self.close_connection = True
                raise ValueError(f"negative Content-Length header: {length}")
        transfer_encoding = self.headers.get("Transfer-Encoding")
        if transfer_encoding and transfer_encoding.strip().lower() != "identity":
            self.close_connection = True
            raise ValueError(
                f"unsupported Transfer-Encoding: {transfer_encoding!r}"
            )
        if length > MAX_BODY_SIZE:
            # Reject BEFORE calling self.rfile.read(length) — that call would
            # itself allocate/buffer up to `length` bytes, so checking first
            # is what actually bounds memory use (issue #585: an oversized
            # or forged Content-Length must not reach read()).
            self.close_connection = True
            raise PayloadTooLargeError(
                f"request body of {length} bytes exceeds the "
                f"{MAX_BODY_SIZE}-byte limit"
            )
        return length

    def _read_raw_body(self) -> bytes:
        """Read the raw request body only after ``_content_length`` validated it."""
        length = self._content_length()
        if length <= 0:
            return b""
        return self.rfile.read(length) or b""

    def _read_body(self) -> Any:
        raw = self._read_raw_body()
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid JSON body: {exc}") from exc

    # ------------------------------------------------------------------ #
    # Centralized error handling                                         #
    # ------------------------------------------------------------------ #

    def _handle_error(self, exc: Exception, error_code: str = "ERR_INTERNAL") -> tuple[int, dict[str, str]]:
        """Log an unexpected exception with full detail and return a generic,
        client-safe (status, body) pair.

        Raw exception text (absolute file paths, internal variable/function
        names, library-internal details such as ``yaml.YAMLError`` file
        positions) must never reach an HTTP client — it helps an attacker map
        the server's filesystem and architecture (issue #581). Callers pass a
        short, stable ``error_code`` (e.g. ``"ERR_MODEL_FETCH"``) so client-side
        error handling / support requests can still distinguish failure modes
        without any leaked detail.

        Thin wrapper over :func:`_generic_error_response` (issue #572) so the
        handler and the extracted service classes share one implementation.
        """
        return _generic_error_response(exc, error_code)

    # ------------------------------------------------------------------ #
    # Service wiring                                                      #
    # ------------------------------------------------------------------ #

    def _service_context(self) -> ServiceContext:
        """Build a :class:`ServiceContext` that reads this handler's shared
        collaborators live (see ServiceContext for the live-read rationale)."""
        return ServiceContext(self.__class__, self)

    def _audit_service(self) -> AuditService:
        return AuditService(self._service_context())

    def _template_service(self) -> TemplateService:
        return TemplateService(self._service_context())

    def _pipeline_service(self) -> PipelineService:
        return PipelineService(self._service_context())

    def _reflection_service(self) -> ReflectionService:
        return ReflectionService(self._service_context())

    def _models_service(self) -> ModelsService:
        return ModelsService(self._service_context())

    def _routing_service(self) -> "RoutingService":
        return RoutingService(self._service_context())

    # ------------------------------------------------------------------ #
    # CSRF / DNS-rebinding protection                                    #
    # ------------------------------------------------------------------ #

    def _check_token(self) -> None:
        """Verify the admin token when token auth is configured.

        Extracts the token from ``Authorization: Bearer <token>`` only. The
        former ``?token=<token>`` query-parameter carve-out for ``/api/events``
        is gone (audit #1593, decision 2): query parameters leak into
        proxy/reverse-proxy access logs, browser history and ``Referer``
        headers, none of which are under this server's control. The SSE route
        authenticates with the same header, because the shipped client reads
        the stream through ``fetch`` instead of the browser's built-in SSE
        client.

        When no token is configured (AdminRequestHandler.admin_token is None),
        this is a no-op — the server is loopback-only and auth is not required.

        Raises AuthError on mismatch or missing token.

        Thin HTTP wrapper: the verification logic lives in
        :meth:`AuthService.check_token` (issue #572).
        """
        AuthService.check_token(
            expected=self.__class__.admin_token,
            auth_header=self.headers.get("Authorization", ""),
        )

    def _check_origin(self) -> None:
        """Reject mutating requests whose Origin/Host is not in the configured
        allowed-hosts list (default: loopback only).

        - Browser tabs on other origins cannot mutate configs (CSRF defence).
        - Even if a hostile site DNS-rebinds to ``127.0.0.1``, the ``Host``
          header on the forged request will not match the bind ``host:port``,
          so the request is rejected (DNS-rebinding defence).

        See :meth:`AuthService.check_origin` for the full contract (issue #588);
        this is a thin HTTP wrapper that feeds it the per-request headers and the
        class-level server configuration (issue #572).
        """
        AuthService.check_origin(
            origin=self.headers.get("Origin"),
            host=self.headers.get("Host", ""),
            allowed_hosts=self.__class__.allowed_hosts,
            bind_host=self.__class__.bind_host,
            bind_port=self.__class__.bind_port,
        )

    # ------------------------------------------------------------------ #
    # Routing                                                            #
    # ------------------------------------------------------------------ #

    def do_OPTIONS(self) -> None:
        # No cross-origin access is permitted; respond with a minimal 204 and
        # no CORS headers so the browser will not consider this an allowed
        # cross-site preflight.
        self.send_response(204)
        self.send_header("Allow", "GET, PUT, POST, DELETE, OPTIONS")
        self.end_headers()

    def _is_public_get_path(self) -> bool:
        """Return True for GET paths served without token auth.

        The admin UI shell (``/``) and its favicon are static, self-contained
        public assets — they carry no secrets and must load *before* the
        client can present the token login overlay. Every ``/api/*`` endpoint
        remains token-gated (and, for mutations, origin-checked).
        """
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        return path in ("/", "/favicon.png")

    def do_GET(self) -> None:
        try:
            if not self._is_public_get_path():
                self._check_token()
            self._dispatch_get()
        except AuthError as exc:
            self._send_json(
                {"error": "unauthorized", "detail": str(exc)},
                status=401,
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
        except SecurityError as exc:
            self._send_json({"error": "forbidden", "detail": str(exc)}, status=403)
        except FileNotFoundError as exc:
            self._send_json({"error": "not_found", "detail": str(exc)}, status=404)
        except ConnectionError:
            # Client disconnected (covers BrokenPipeError, ConnectionResetError,
            # ConnectionAbortedError / Windows WinError 10053). Writing an error
            # response on a dead socket would raise another exception and cause
            # a confusing double traceback — bail out silently.
            return
        except Exception as exc:  # pragma: no cover  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_INTERNAL")
            self._send_json(body, status=status)

    def do_PUT(self) -> None:
        try:
            self._check_token()
            self._check_origin()
            self._dispatch_put()
        except AuthError as exc:
            self._send_json(
                {"error": "unauthorized", "detail": str(exc)},
                status=401,
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
        except SecurityError as exc:
            self._send_json({"error": "forbidden", "detail": str(exc)}, status=403)
        except PayloadTooLargeError as exc:
            self._send_json({"error": "payload_too_large", "detail": str(exc)}, status=413)
        except SaveRejectedError as exc:
            self._send_json(exc.payload, status=exc.status)
        except ValueError as exc:
            self._send_json({"error": "bad_request", "detail": str(exc)}, status=400)
        except FileNotFoundError as exc:
            self._send_json({"error": "not_found", "detail": str(exc)}, status=404)
        except ConnectionError:
            # See ``do_GET`` — silently bail on dead client socket.
            return
        except Exception as exc:  # pragma: no cover  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_INTERNAL")
            self._send_json(body, status=status)

    def do_POST(self) -> None:
        try:
            self._check_token()
            self._check_origin()
            self._dispatch_post()
        except AuthError as exc:
            self._send_json(
                {"error": "unauthorized", "detail": str(exc)},
                status=401,
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
        except SecurityError as exc:
            self._send_json({"error": "forbidden", "detail": str(exc)}, status=403)
        except PayloadTooLargeError as exc:
            self._send_json({"error": "payload_too_large", "detail": str(exc)}, status=413)
        except SaveRejectedError as exc:
            self._send_json(exc.payload, status=exc.status)
        except ValueError as exc:
            self._send_json({"error": "bad_request", "detail": str(exc)}, status=400)
        except FileNotFoundError as exc:
            self._send_json({"error": "not_found", "detail": str(exc)}, status=404)
        except ConnectionError:
            # See ``do_GET`` — silently bail on dead client socket.
            return
        except Exception as exc:  # pragma: no cover  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_INTERNAL")
            self._send_json(body, status=status)

    def do_DELETE(self) -> None:
        try:
            self._check_token()
            self._check_origin()
            self._dispatch_delete()
        except AuthError as exc:
            self._send_json(
                {"error": "unauthorized", "detail": str(exc)},
                status=401,
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
        except SecurityError as exc:
            self._send_json({"error": "forbidden", "detail": str(exc)}, status=403)
        except SaveRejectedError as exc:
            self._send_json(exc.payload, status=exc.status)
        except ValueError as exc:
            self._send_json({"error": "bad_request", "detail": str(exc)}, status=400)
        except FileNotFoundError as exc:
            self._send_json({"error": "not_found", "detail": str(exc)}, status=404)
        except ConnectionError:
            return
        except Exception as exc:  # pragma: no cover  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_INTERNAL")
            self._send_json(body, status=status)

    # ------------------------------------------------------------------ #
    # GET routes                                                         #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # Route tables                                                        #
    #                                                                     #
    # Each verb maps a normalized path (trailing slash stripped) to a     #
    # self-responding handler-method NAME. Exact matches are resolved     #
    # first, then the ordered prefix table (the path suffix after the     #
    # prefix is passed to the handler). This preserves the exact          #
    # evaluation order of the previous if-chains (issue #572): exact      #
    # routes always win over prefixes, and the only path that matches     #
    # both a prefix and would otherwise be an exact —                     #
    # ``/api/config/submodule-protection`` — is intentionally NOT listed  #
    # as an exact GET route so it keeps resolving through the generic     #
    # ``/api/config/`` reader, exactly as the original chain did.         #
    # Method names are resolved via ``getattr(self, name)`` at call time  #
    # so monkeypatched/overridden instance methods still take effect.     #
    # ------------------------------------------------------------------ #

    _GET_EXACT_ROUTES: ClassVar[dict[str, str]] = {
        "/": "_serve_ui",
        "/favicon.png": "_serve_favicon",
        "/api/health": "_route_get_health",
        "/api/mode": "_route_get_mode",
        "/api/setup/options": "_route_get_setup_options",
        "/api/project": "_route_get_project",
        "/api/schema/project": "_route_get_schema_project",
        "/api/help": "_route_get_help",
        "/api/sync/status": "_route_get_sync_status",
        "/api/sync/state": "_route_get_sync_state",
        "/api/agents/hierarchy": "_route_get_agents_hierarchy",
        "/api/pipelines": "_route_get_pipelines",
        "/api/reflection-pairs": "_route_get_reflection_pairs",
        "/api/agents/templates": "_route_get_agents_templates",
        "/api/events": "_stream_events",
        "/api/subserver-status": "_route_get_subserver_status",
        "/api/providers": "_route_get_providers",
        "/api/platforms": "_route_get_platforms",
        "/api/roles": "_route_get_roles",
        "/api/config-audit": "_route_get_config_audit",
        "/api/consistency-check": "_route_get_consistency_check",
        "/api/external-tools/drift": "_route_get_external_tools_drift",
        "/api/models": "_handle_get_models",
        "/api/models/active": "_handle_get_models_active",
        # Issue #1609 (IC-3): provider-agnostic model catalog (read + refresh).
        "/api/model-catalog": "_handle_get_model_catalog",
        "/api/models-dev": "_handle_get_models_dev",
        "/api/model-source": "_handle_get_model_source",
        "/api/model-sources": "_handle_get_model_sources",
        "/api/model-suggestions": "_handle_get_model_suggestions",
        "/api/ai-providers": "_handle_get_ai_providers",
        "/api/tier-presets": "_handle_get_tier_presets",
        "/api/tier-presets/merged": "_handle_get_tier_presets_merged",
        "/api/model-mapping": "_handle_get_model_mapping",
        "/api/provider-deactivation/status": "_route_get_provider_deactivation_status",
        "/api/backups": "_handle_get_backups",
        "/api/submodule-protection": "_route_get_submodule_protection",
        "/api/environments": "_route_get_environments",
        "/api/environments/scripts": "_route_get_env_scripts",
        # Roadmap PR 5.4 / P27 (E-27): read-only routing model + server-side
        # preview. Both are GETs so they inherit the existing token/origin
        # protection of the admin handler (decision 4: no POST alias).
        "/api/routing/model": "_route_get_routing_model",
        "/api/routing/preview": "_route_get_routing_preview",
        "/api/status-artifacts": "_route_get_status_artifacts",
    }
    _GET_PREFIX_ROUTES: ClassVar[tuple[tuple[str, str], ...]] = (
        ("/api/config/", "_route_get_config"),
        ("/api/pipelines/", "_route_get_single_pipeline"),
        ("/api/reflection-pairs/", "_route_get_single_reflection_pair"),
        ("/api/agent-template/", "_send_template"),
    )

    _PUT_EXACT_ROUTES: ClassVar[dict[str, str]] = {
        # ``/api/submodule-protection`` and ``/api/config/project/section`` are
        # exacts that must beat the generic ``/api/config/`` prefix — exact
        # routes are resolved first, so this ordering is preserved.
        "/api/submodule-protection": "_write_submodule_protection",
        "/api/config/project/section": "_write_project_section",
        "/api/pipelines": "_route_put_pipelines",
        "/api/reflection-pairs": "_route_put_reflection_pairs",
    }
    _PUT_PREFIX_ROUTES: ClassVar[tuple[tuple[str, str], ...]] = (
        ("/api/config/", "_route_put_config"),
        ("/api/agent-template/", "_write_template"),
        ("/api/pipelines/", "_route_put_single_pipeline"),
        ("/api/reflection-pairs/", "_route_put_single_reflection_pair"),
    )

    _POST_EXACT_ROUTES: ClassVar[dict[str, str]] = {
        "/api/routing/preview": "_route_post_routing_preview",
        "/api/routing/select": "_route_post_routing_select",
        "/api/sync/dry-run": "_route_post_sync_dry_run",
        "/api/sync/run": "_route_post_sync_run",
        "/api/setup/config": "_route_post_setup_config",
        "/api/setup/init-sync": "_route_post_setup_init_sync",
        "/api/sync/render-standalone": "_route_post_sync_render_standalone",
        "/api/config-audit/apply": "_route_post_config_audit_apply",
        "/api/models/update": "_handle_post_models_update",
        "/api/models/clear-override": "_handle_post_models_clear_override",
        "/api/models-dev/refresh": "_handle_post_models_dev_refresh",
        "/api/models-dev/import": "_handle_post_models_dev_import",
        # Issue #1609 (IC-3): forced catalog refresh (both models.dev caches
        # atomically cleared, optional opt-in hot-write in the response).
        "/api/model-catalog/refresh": "_handle_post_model_catalog_refresh",
        "/api/model-source": "_handle_post_model_source",
        "/api/model-source/batch": "_handle_post_model_source_batch",
        "/api/model-sources": "_handle_post_model_sources",
        "/api/model-inherit": "_handle_post_model_inherit",
        "/api/models/exclude": "_handle_post_models_exclude",
        "/api/models/disable": "_handle_post_models_disable",
        "/api/models/enable": "_handle_post_models_enable",
        "/api/pricing/update": "_handle_post_pricing_update",
        "/api/pricing/reset": "_handle_post_pricing_reset",
        "/api/ai-providers/update": "_handle_post_ai_providers_update",
        "/api/tier-presets/update": "_handle_post_tier_presets_update",
        "/api/reflection-pairs": "_route_post_reflection_pair",
        "/api/provider-deactivation/deactivate": "_handle_deactivate_providers",
        "/api/provider-deactivation/activate": "_handle_activate_providers",
        "/api/backups/create": "_handle_create_backup",
        "/api/backups/restore": "_handle_restore_backup",
        "/api/roles/cleanup/preview": "_route_post_roles_cleanup_preview",
        "/api/roles/cleanup/apply": "_route_post_roles_cleanup_apply",
        # Issue #1188 (T26): read-only label preview (explain + optional diff).
        "/api/labels/preview": "_route_post_labels_preview",
    }

    _DELETE_PREFIX_ROUTES: ClassVar[tuple[tuple[str, str], ...]] = (
        ("/api/pipelines/", "_route_delete_pipeline"),
        ("/api/reflection-pairs/", "_route_delete_reflection_pair"),
        ("/api/backups/", "_handle_delete_backup"),
        ("/api/environments/", "_route_delete_environment"),
    )

    def _resolve_route(
        self,
        path: str,
        exact: dict[str, str],
        prefixes: tuple[tuple[str, str], ...],
    ) -> Any:
        """Return a zero-argument callable that serves ``path``, or ``None``.

        Exact matches are tried first, then the ordered ``prefixes`` table; a
        prefix handler receives the path suffix (the portion after the prefix)
        as its single positional argument.
        """
        name = exact.get(path)
        if name is not None:
            return getattr(self, name)
        for prefix, handler_name in prefixes:
            if path.startswith(prefix):
                suffix = path[len(prefix):]
                method = getattr(self, handler_name)
                return lambda: method(suffix)
        return None

    def _dispatch_get(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        handler = self._resolve_route(path, self._GET_EXACT_ROUTES, self._GET_PREFIX_ROUTES)
        if handler is None:
            raise FileNotFoundError(path)
        return handler()

    # ------------------------------------------------------------------ #
    # GET route handlers (thin — read/format only, delegate the work)    #
    # ------------------------------------------------------------------ #

    def _serve_favicon(self) -> None:
        favicon_path = resolve_asset(self.root, "docs", "ui", "favicon.png")
        if favicon_path.exists():
            return self._send_bytes(favicon_path.read_bytes(), "image/png")
        self.send_response(404)
        self.end_headers()

    def _route_get_health(self) -> None:
        return self._send_json({
            "status": "ok",
            "version": self.__class__.version,
            "mode": self.__class__.mode,
            # No `root`: the endpoint may be token-free; a pid is enough for
            # the start verification identity check (#1189, IC-10).
            "pid": os.getpid(),
        })

    def _route_get_mode(self) -> None:
        payload: dict = {
            "mode": self.__class__.mode,
            "root": str(self.__class__.root),
            "allowed_keys": sorted(self.__class__.config_manager._allowed_keys().keys()),
            # Computed, not persisted: true while no project.yaml exists yet.
            "setup_required": not _project_config_path(self.__class__.root).exists(),
        }
        # In super_admin mode the project.yaml of the meta-repo is also
        # available as the "target repo" view.  Signal this to the UI so
        # it can render the combined dashboard.
        if self.__class__.mode == "super_admin":
            project_yaml = _project_config_path(self.__class__.root)
            payload["project_admin_available"] = project_yaml.exists()
        return self._send_json(payload)

    def _route_get_project(self) -> None:
        project_data = self.__class__.config_manager.read("project").get("project", {})
        return self._send_json({"project": {
            "name": project_data.get("name", ""),
            "version": project_data.get("version", ""),
            "id-prefix": project_data.get("id-prefix", project_data.get("prefix", ""))
        }})

    def _route_get_config(self, key: str) -> None:
        data = self.__class__.config_manager.read(key)
        return self._send_json(data)

    def _route_get_schema_project(self) -> None:
        schema_path = self._template_service().find_schema_path()
        if not schema_path.exists():
            raise FileNotFoundError("project-config.schema.json")
        self._send_bytes(schema_path.read_bytes(), "application/json; charset=utf-8")

    def _route_get_help(self) -> None:
        return self._send_json(self._get_help_docs())

    def _route_get_sync_status(self) -> None:
        return self._send_json(self.__class__.sync_executor.status())

    def _route_get_sync_state(self) -> None:
        return self._send_sync_result(self.__class__.sync_executor.check())

    def _route_get_agents_hierarchy(self) -> None:
        return self._send_json(self._template_service().build_agent_hierarchy())

    def _route_get_pipelines(self) -> None:
        query = urlparse(self.path).query
        if "help" in (query or "").lower():
            return self._send_json(self._pipeline_service().pipeline_help())
        return self._send_json(self._pipeline_service().read_state())

    def _route_get_single_pipeline(self, name: str) -> None:
        return self._send_json(self._pipeline_service().read_single_pipeline(name))

    def _route_get_reflection_pairs(self) -> None:
        return self._send_json(self._reflection_service().read_reflection_pairs())

    def _route_get_single_reflection_pair(self, pair_id: str) -> None:
        return self._send_json(self._reflection_service().read_reflection_pair(pair_id))

    def _route_get_agents_templates(self) -> None:
        return self._send_json(self._template_service().list_agent_templates())

    def _route_get_subserver_status(self) -> None:
        return self._send_json(self.__class__.viz_manager.status())

    def _route_get_providers(self) -> None:
        return self._send_json(self._models_service()._list_providers())

    def _route_get_platforms(self) -> None:
        return self._send_json(self._models_service()._list_platforms())

    def _route_get_roles(self) -> None:
        return self._send_json(self._models_service()._list_roles())

    def _route_get_config_audit(self) -> None:
        return self._send_json(self._audit_service().run_config_audit())

    def _route_get_consistency_check(self) -> None:
        return self._send_json(self._audit_service().run_consistency_check())

    def _route_get_external_tools_drift(self) -> None:
        return self._send_json(self._audit_service().compute_injection_drift())

    def _route_get_provider_deactivation_status(self) -> None:
        return self._send_json(self._audit_service().deactivation_status())

    def _route_get_routing_model(self) -> None:
        """Effective routing model (framework defaults + project overrides)."""
        from lib.io import SyncError  # type: ignore[import]
        try:
            model = self._routing_service().get_model()
        except SaveRejectedError as exc:
            return self._send_json(exc.payload, status=exc.status)
        except SyncError as exc:
            return self._send_json({"error": "bad_request", "detail": str(exc)}, status=400)
        return self._send_json(model)

    def _route_get_routing_preview(self) -> None:
        """Server-side render preview for ``?provider=<name>`` (no JS duplicate)."""
        provider = ((parse_qs(urlparse(self.path).query).get("provider") or [""])[0] or "").strip()
        if not provider:
            return self._send_json({"error": "provider query param required"}, status=400)
        return self._send_json(self._routing_service().get_preview(provider))

    def _route_post_routing_preview(self) -> None:
        """Preview of an unsaved draft; writes nothing."""
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected JSON body with 'provider' and 'sections'")
        provider, sections = body.get("provider"), body.get("sections", {})
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("'provider' must be a non-empty string")
        if not isinstance(sections, dict):
            raise ValueError("'sections' must be an object")
        foreign = sorted(set(sections) - set(RoutingService.DRAFT_SECTIONS))
        if foreign:
            raise ValueError("section not allowed in a preview draft: " + ", ".join(foreign))
        for name in ("routing-overrides", "routing-extensions"):
            draft = sections.get(name)
            if draft is not None and not isinstance(draft, dict):
                raise ValueError(f"'{name}' must be an object")
        if "quality-pipelines" in sections:
            existing = _as_dict(self.__class__.config_manager.read("project"))
            _assert_no_findings(self._pipeline_service().project_save_errors(
                existing, {**existing, "quality-pipelines": sections["quality-pipelines"]}))
        return self._send_json(
            self._routing_service().get_preview(provider.strip(), sections))

    def _route_post_routing_select(self) -> None:
        """Evaluate a selection over file paths; reads only (IC-11)."""
        body = self._read_body()
        return self._send_json(self._routing_service().select(body))

    def _route_get_status_artifacts(self) -> None:
        """Artifact status report (same payload as ``sync.py --status-artifacts --json``)."""
        from lib.artifact_status import build_report
        ctx = self._service_context()
        config = ctx.config_manager.read("project")
        return self._send_json(build_report(
            config if isinstance(config, dict) else {}, ctx.agent_meta_root(), ctx.root))

    def _route_get_submodule_protection(self) -> None:
        return self._send_json(self._get_submodule_protection_status())

    def _route_get_environments(self) -> None:
        return self._send_json(self._read_environments())

    def _route_get_env_scripts(self) -> None:
        return self._send_json(self._read_env_scripts())

    def _write_submodule_protection(self) -> None:
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected JSON body")

        root = self.__class__.root
        restore_default = body.get("restore_default", False)
        enabled = body.get("enabled", True)
        override_text = body.get("override_text", "")
        # Validate all field types before any mutation/unlink so a rejected
        # request (mapped to HTTP 400) leaves the config and override files
        # untouched.
        if not isinstance(restore_default, bool):
            raise ValueError("restore_default must be a boolean")
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean")
        if not isinstance(override_text, str):
            raise ValueError("override_text must be a string")
        # Validate before any mutation/unlink so a non-writable section never
        # causes a partial write (WP3 / #730).
        self._assert_project_sections_writable(("submodule-protection", "rules"))

        with self._locked_project_config() as manager:
            project_config = manager.read("project")
            if not isinstance(project_config, dict):
                project_config = {}
            # Clean up a stale nested override so only one representation exists.
            rules_cfg = project_config.get("rules")
            if isinstance(rules_cfg, dict):
                rules_cfg.pop("submodule-protection", None)

            if restore_default:
                # Remove from project.yaml
                project_config.pop("submodule-protection", None)
                project_config.pop("submodule_protection", None)
            elif not enabled:
                project_config["submodule-protection"] = False
            else:
                project_config["submodule-protection"] = override_text

            # Persist the config change BEFORE deleting the override files:
            # if the write fails, no override file is lost.
            manager.write("project", project_config)
            if restore_default:
                for p in [
                    root / ".claude" / "rules" / "submodule-protection.md",
                    root / "rules" / "3-project" / "submodule-protection.md",
                    root / ".meta-config" / "submodule-protection.md",
                ]:
                    p.unlink(missing_ok=True)
        return self._send_json({"status": "restored" if restore_default else "saved"})

    # ------------------------------------------------------------------ #
    # DELETE routes                                                      #
    # ------------------------------------------------------------------ #

    def _dispatch_delete(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        handler = self._resolve_route(path, {}, self._DELETE_PREFIX_ROUTES)
        if handler is None:
            raise FileNotFoundError(path)
        self._guard_dry_run(path)
        return handler()

    def _base_hash(self) -> str | None:
        """The ``base_hash`` query parameter; ``None`` when it was not sent."""
        # getattr: handlers driven without a socket may have no request line.
        query = parse_qs(urlparse(getattr(self, "path", "")).query, keep_blank_values=True)
        return query.get("base_hash", [None])[-1]

    @contextlib.contextmanager
    def _locked_project_config(self):
        """Hold the write lock over one whole read-modify-write of project.yaml.

        Yields the config manager; an outdated ``base_hash`` raises HTTP 409.
        Not re-entrant, and send the response only after leaving the block.
        """
        manager = self.__class__.config_manager
        base_hash = self._base_hash()
        with _PROJECT_CONFIG_WRITE_LOCK:
            if base_hash is not None:
                _assert_fresh(manager.resolve_path("project"), base_hash)
            yield manager

    def _save_options(self) -> dict:
        """``base_hash``, ``dry_run`` and ``allow_lossy`` from the query string.

        An unknown flag value is an error: a mistyped ``dry_run`` must not write.
        """
        query = parse_qs(urlparse(getattr(self, "path", "")).query, keep_blank_values=True)
        options: dict[str, Any] = {"base_hash": self._base_hash()}
        for flag in ("dry_run", "allow_lossy"):
            value = query.get(flag, ["0"])[-1].lower()
            if value not in ("0", "1", "false", "true"):
                raise ValueError(f"'{flag}' must be 0 or 1")
            options[flag] = value in ("1", "true")
        return options

    def _reject_dry_run(self) -> None:
        """HTTP 400 for ``dry_run`` on a route that would write anyway (#1853)."""
        query = parse_qs(urlparse(getattr(self, "path", "")).query, keep_blank_values=True)
        if query.get("dry_run", ["0"])[-1].lower() not in ("0", "false"):
            raise ValueError("dry_run is not supported on this route; nothing was written")

    def _guard_base_hash(self, path: str) -> None:
        """HTTP 400 for ``base_hash`` on a route that cannot check it (#1856)."""
        if self._base_hash() is not None and not (
                path in _BASE_HASH_PATHS or path.startswith(_BASE_HASH_PREFIXES)):
            raise ValueError("base_hash is not supported on this route; nothing was written")

    def _guard_dry_run(self, path: str) -> None:
        """Central query guard of all write methods; only the listed paths preview."""
        self._guard_base_hash(path)
        # The section route decides by body, in _write_project_section().
        if path == "/api/config/project/section" or path.startswith(
                ("/api/pipelines", "/api/reflection-pairs")):
            return
        # Outside super_admin the write is refused anyway: keep that HTTP 403.
        key = path.removeprefix("/api/config/")
        if (key != path and key in SUPER_ADMIN_FILES and key not in PROJECT_FILES
                and self.__class__.config_manager.mode != "super_admin"):
            return
        self._reject_dry_run()

    def _route_delete_pipeline(self, name: str) -> None:
        return self._send_json(
            self._pipeline_service().delete_pipeline(name, **self._save_options()))

    def _route_delete_reflection_pair(self, pair_id: str) -> None:
        return self._send_json(
            self._reflection_service().delete_reflection_pair(pair_id, **self._save_options()))

    def _route_delete_environment(self, name: str) -> None:
        try:
            payload = self._delete_environment(name)
        except _ProjectConfigMissingError as exc:
            # 500 with a stable code; ``do_DELETE`` would otherwise answer a
            # 200 error body or leak the generic ERR_INTERNAL code.
            self._send_json(
                {"error": "project_config_missing", "message": str(exc)},
                status=500,
            )
            return
        return self._send_json(payload)

    # ------------------------------------------------------------------ #
    # PUT routes                                                         #
    # ------------------------------------------------------------------ #

    def _dispatch_put(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        handler = self._resolve_route(path, self._PUT_EXACT_ROUTES, self._PUT_PREFIX_ROUTES)
        if handler is None:
            raise FileNotFoundError(path)
        self._guard_dry_run(path)
        return handler()

    def _route_put_config(self, key: str) -> None:
        body = self._read_body()
        if body is None:
            raise ValueError("empty body")
        allow_lossy = False
        if key == "ai-providers" and isinstance(body, dict):
            # REV-R1: ``active-surface`` is a reserved, read-only key and must
            # never be persisted — neither as a top-level sibling of
            # ``providers`` nor as a provider name inside the registry map.
            # Work on shallow copies so the request body is not mutated in
            # place. Validate before any write so a rejected request leaves the
            # file untouched.
            from lib.yaml_roundtrip import ALLOW_LOSSY_KEY

            body = dict(body)
            # issue #847: explicit opt-in for a lossy (comment-dropping) save.
            # Consumed here so it is never persisted as a provider key.
            allow_lossy = body.pop(ALLOW_LOSSY_KEY, False) is True
            body.pop("active-surface", None)
            if isinstance(body.get("providers"), dict):
                providers = dict(body["providers"])
                providers.pop("active-surface", None)
                body["providers"] = providers
            else:
                # Flat (legacy) registry: the body itself is the provider map.
                providers = body
            _validate_surface_versions(providers)
        # Per-project plugin overrides now flow through the plugin-catalog file
        # (config/plugin-catalog.yaml + .meta-config/plugin-catalog.yaml) rather
        # than the retired external-tools-registry project section — validate any
        # permitted-injections here so a bad edit fails at write time (HTTP 400)
        # instead of only surfacing as a SyncError on the next sync.py run.
        if key in ("plugin-catalog", "project-plugin-catalog") and isinstance(body, dict):
            self._validate_permitted_injections_overrides(body.get("plugins", {}))
        if key == "project-plugin-catalog" and isinstance(body, dict):
            # Issue #1523 P0a: the project overlay may not carry the installer
            # surface. Reject at write time (HTTP 400) instead of only failing
            # the next sync — the Admin UI must not be able to write what the
            # schema forbids.
            self._validate_plugin_overlay_overrides(body.get("plugins", body))
        if key == "project":
            if isinstance(body, dict):
                # D14: a caller may explicitly accept a lossy full-dump
                # fallback; consume the flag so it never becomes a section.
                from lib.yaml_roundtrip import ALLOW_LOSSY_KEY

                body = dict(body)
                allow_lossy = body.pop(ALLOW_LOSSY_KEY, False) is True
            with self._locked_project_config() as manager:
                existing = manager.read("project")
                if not isinstance(existing, dict):
                    existing = {}
                # Validate before mutating so a rejected section never leaves a
                # partial write (WP3 / #730). The merge result must be persisted
                # explicitly — it used to be discarded, silently dropping every
                # full-document save while still reporting success.
                self._validate_project_document(body, existing)
                result = manager.write(
                    "project", self._deep_merge(existing, body),
                    allow_lossy=allow_lossy)
        elif key == "role-defaults":
            manager = self.__class__.config_manager
            base_hash = self._base_hash()
            with _ROLE_DEFAULTS_WRITE_LOCK, _PROJECT_CONFIG_WRITE_LOCK:
                # Other modes fall through to the HTTP 403 of write().
                if manager.mode == "super_admin" and base_hash is not None:
                    _assert_fresh(manager.resolve_path(key), base_hash)
                if manager.mode == "super_admin" and isinstance(body, dict):
                    _assert_no_findings(_framework_save_errors(
                        _as_dict(manager.read(key)), body, manager.read("project"),
                        self._agent_meta_root()))
                result = manager.write(key, body, allow_lossy=allow_lossy)
        else:
            result = self.__class__.config_manager.write(
                key, body, allow_lossy=allow_lossy)
        return self._send_json(result)

    def _route_put_pipelines(self) -> None:
        body = self._read_body()
        if not isinstance(body, dict) or "pipelines" not in body:
            raise ValueError("expected JSON body with 'pipelines' field")
        pipelines = body["pipelines"]
        if not isinstance(pipelines, dict):
            raise ValueError("'pipelines' must be an object")
        result = self._pipeline_service().write_pipelines(pipelines, **self._save_options())
        return self._send_json(result)

    def _route_put_single_pipeline(self, name: str) -> None:
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected JSON body with pipeline object")
        result = self._pipeline_service().write_single_pipeline(
            name, body, **self._save_options())
        return self._send_json(result)

    def _route_put_reflection_pairs(self) -> None:
        body = self._read_body()
        if not isinstance(body, dict) or "reflection_pairs" not in body:
            raise ValueError("expected JSON body with 'reflection_pairs' field")
        pairs = body["reflection_pairs"]
        if not isinstance(pairs, list):
            raise ValueError("'reflection_pairs' must be a list")
        result = self._reflection_service().write_reflection_pairs(pairs, **self._save_options())
        return self._send_json(result)

    def _route_put_single_reflection_pair(self, pair_id: str) -> None:
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected JSON body with reflection pair object")
        result = self._reflection_service().write_reflection_pair(
            pair_id, body, **self._save_options())
        return self._send_json(result)

    # ------------------------------------------------------------------ #
    # POST routes                                                        #
    # ------------------------------------------------------------------ #

    def _dispatch_post(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        handler = self._resolve_route(path, self._POST_EXACT_ROUTES, ())
        if handler is None:
            # /api/subserver/{name}/{action}: parametric, with its own whitelist.
            subserver = self._match_subserver_route(path)
            plugin_id = self._match_plugin_test_route(path) if subserver is None else None
            if subserver is not None:
                def handler():
                    return self._handle_subserver_action(*subserver)
            elif plugin_id is not None:
                def handler():
                    return self._send_json(self._audit_service().test_plugin(plugin_id))
            else:
                raise FileNotFoundError(path)
        self._guard_dry_run(path)
        return handler()

    # ------------------------------------------------------------------ #
    # Setup mode (first-time project.yaml creation)                       #
    # ------------------------------------------------------------------ #

    #: Static wizard defaults exposed by ``GET /api/setup/options``. Per-platform
    #: prefill of dod_preset/test_commands (CLI wizard) is intentionally not applied.
    _SETUP_DEFAULTS: ClassVar[dict[str, Any]] = {
        "dod_preset": "standard",
        "git_platform": "GitHub",
        "git_branch": "main",
        "ignore_secrets": True,
    }

    def _route_get_setup_options(self) -> None:
        from lib.providers import load_providers_config
        from lib.setup import DOD_PRESETS, GIT_PLATFORMS

        root = self._agent_meta_root()
        return self._send_json({
            "providers": list(load_providers_config(root).keys()),
            "git_platforms": list(GIT_PLATFORMS),
            "dod_presets": list(DOD_PRESETS),
            "defaults": dict(self._SETUP_DEFAULTS),
        })

    def _route_post_setup_config(self) -> None:
        from lib.setup import _write_config, build_setup_config, validate_setup_answers

        answers = self._read_body()
        if not isinstance(answers, dict):
            return self._send_json(
                {"error": "bad_request", "detail": ["body must be a JSON object"]},
                status=400,
            )
        meta_root = self._agent_meta_root()
        errors = validate_setup_answers(answers, meta_root)
        if errors:
            return self._send_json({"error": "bad_request", "detail": errors}, status=400)
        target = _project_config_path(self.__class__.root)
        if target.exists():
            return self._send_json({"error": "already_configured"}, status=409)
        config = build_setup_config(answers, meta_root)
        # "(default)" in the wizard sends no dod_preset: do not materialise one (U17).
        if not answers.get("dod_preset"):
            config.pop("dod-preset", None)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Write to a private temp file (owner-only via _write_config), then
        # os.link() it to the target: atomic AND create-only (EEXIST -> 409).
        tmp = target.parent / f".project.yaml.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        try:
            fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            # Issue #1355 (defense in depth): hand the descriptor to
            # _write_config instead of closing it and re-opening by path. A
            # symlink swapped in between open and write can then no longer
            # redirect the payload; _write_config owns and closes fd.
            _write_config(tmp, config, fd=fd)
            try:
                # Not between the read and write of a writer that saw no file.
                with _PROJECT_CONFIG_WRITE_LOCK:
                    _publish_create_only(tmp, target)
            except FileExistsError:
                return self._send_json({"error": "already_configured"}, status=409)
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
        return self._send_json({"success": True, "path": str(target)})

    def _send_sync_result(self, result: dict) -> None:
        """Send a ``SyncExecutor`` result, mapping a held lock to HTTP 409.

        ``SyncExecutor`` rejects a second concurrent run with
        ``{"error": "sync_in_progress"}``; every sync-starting route uses this
        helper so the caller learns about the conflict instead of receiving a
        generic 200 with ``success: false``.
        """
        if result.get("error") == SyncExecutor.SYNC_IN_PROGRESS_ERROR:
            return self._send_json(result, status=409)
        return self._send_json(result)

    def _route_post_setup_init_sync(self) -> None:
        if not _project_config_path(self.__class__.root).exists():
            return self._send_json({"error": "setup_required"}, status=409)
        return self._send_sync_result(self.__class__.sync_executor.init_run())

    def _route_post_sync_dry_run(self) -> None:
        return self._send_sync_result(self.__class__.sync_executor.dry_run())

    def _route_post_sync_run(self) -> None:
        return self._send_sync_result(self.__class__.sync_executor.run())

    def _route_post_roles_cleanup_preview(self) -> None:
        """Return the side-effect-free cleanup preview (IC-07).

        The preview subprocess is the IC-06 planning-only mode: it never writes
        an index, never unlinks and never creates a backup. A subprocess/JSON
        failure surfaces as ``500 sync_preview_failed``.
        """
        preview = self.__class__.sync_executor.cleanup_preview()
        if preview.get("error") == SyncExecutor.SYNC_IN_PROGRESS_ERROR:
            return self._send_sync_result(preview)
        if not preview.get("success"):
            return self._send_json(
                {
                    "success": False,
                    "error": preview.get("error", "sync_preview_failed"),
                },
                status=500,
            )
        return self._send_json({
            "success": True,
            "stale": preview.get("stale", []),
            "foreign": preview.get("foreign", []),
            "fingerprint": preview.get("fingerprint", ""),
        })

    def _route_post_roles_cleanup_apply(self) -> None:
        """Confirm an explicit preview and run the backup-first cleanup (IC-07).

        Order is binding (IC-07): ``confirm is not True`` -> 400 first; the
        fingerprint is then compared against a freshly recomputed preview ->
        409 on drift; only then is the real ``sync.py`` run started. OQ-8: that
        run performs the mandatory backup before each unlink. ``deleted`` is
        derived from the same recomputed preview that produced the compared
        fingerprint (F-03) and is emitted only on ``returncode == 0``.
        """
        body = self._read_body()
        if not isinstance(body, dict):
            body = {}
        if body.get("confirm") is not True:
            return self._send_json({"error": "confirmation_required"}, status=400)

        requested_fingerprint = body.get("fingerprint")
        recomputed = self.__class__.sync_executor.cleanup_preview()
        if recomputed.get("error") == SyncExecutor.SYNC_IN_PROGRESS_ERROR:
            return self._send_sync_result(recomputed)
        if not recomputed.get("success"):
            return self._send_json(
                {
                    "error": "sync_preview_failed",
                    "output": recomputed.get("output", ""),
                },
                status=500,
            )
        if requested_fingerprint != recomputed.get("fingerprint"):
            return self._send_json(
                {
                    "error": "preview_stale",
                    "stale": recomputed.get("stale", []),
                },
                status=409,
            )

        result = self.__class__.sync_executor.run()
        if result.get("error") == SyncExecutor.SYNC_IN_PROGRESS_ERROR:
            return self._send_sync_result(result)
        if result.get("returncode") != 0:
            return self._send_json(
                {"error": "sync_failed", "output": result.get("output", "")},
                status=500,
            )
        deleted = [
            entry.get("path")
            for entry in recomputed.get("stale", [])
            if isinstance(entry, dict)
        ]
        return self._send_json({
            "success": True,
            "returncode": result.get("returncode"),
            "output": result.get("output", ""),
            "deleted": deleted,
        })

    def _route_post_labels_preview(self) -> None:
        """Read-only issue-label preview (issue #1188, T26 / AC-21).

        Resolution always happens against the *current* ``project.yaml`` and
        never writes. The response is offline by default:

        * disabled taxonomy -> ``enabled: false``, empty ``explain``, ``diff`` null;
        * enabled, offline  -> ``explain`` lines, ``diff`` null, no transport;
        * ``online: true`` (or ``?online=1``) -> additionally the tracker diff,
          using the same transport as ``--labels``.

        ``IssueConfigError`` (foreign host, missing/adapter token, unparsable
        repository) is answered with HTTP 409 **before** any HTTP call. The
        payload never carries a token or an ``auth.header`` value; sources are
        provenance labels only.
        """
        body = self._read_body()
        body = body if isinstance(body, dict) else {}
        query = parse_qs(urlparse(self.path).query)
        online = body.get("online") is True or str(
            (query.get("online") or [""])[0]).lower() in ("1", "true", "yes")

        self._ensure_lib_on_path()
        from lib.issue_conventions import (  # noqa: PLC0415
            IssueConfigError,
            render_explain,
            resolve_issue_conventions,
        )

        config = self.__class__.config_manager.read("project")
        if not isinstance(config, dict):
            config = {}
        agent_meta_root = self._agent_meta_root()

        try:
            resolved = resolve_issue_conventions(config, agent_meta_root)
        except IssueConfigError as exc:
            return self._send_json({"error": str(exc)}, status=409)

        if not resolved.enabled:
            return self._send_json({
                "success": True,
                "enabled": False,
                "explain": [],
                "diff": None,
            })

        explain = render_explain(resolved)
        if not online:
            return self._send_json({
                "success": True,
                "enabled": True,
                "explain": explain,
                "diff": None,
            })

        from lib.issue_adapters import (  # noqa: PLC0415
            TrackerRequestError,
            TransportError,
            build_desired_labels,
            iter_pages,
            label_diff,
            load_issue_adapters,
            resolve_repository,
            resolve_token,
            select_adapter,
        )

        section = config.get("issue-conventions")
        section = section if isinstance(section, dict) else {}
        try:
            adapters = load_issue_adapters(agent_meta_root, config)
            adapter = select_adapter(
                adapters, str(section.get("adapter") or "inherit"), config)
            identity = resolve_repository(config, resolved)
            # H-7/IC-6: a missing token is a resolve error, raised before the
            # first HTTP call, not an anonymous request.
            resolve_token(adapter, project_root=self.__class__.root)
        except IssueConfigError as exc:
            # Token/host/repository problems are client-visible resolve errors,
            # never an anonymous request with a fallback identity.
            return self._send_json({"error": str(exc)}, status=409)

        desired = build_desired_labels(resolved)
        try:
            actual = iter_pages(
                adapter, identity, _label_transport(),
                project_root=self.__class__.root)
        except IssueConfigError as exc:
            # A late transport-policy error is still a configuration problem.
            return self._send_json({"error": str(exc)}, status=409)
        except (TrackerRequestError, TransportError) as exc:
            return self._send_json({"error": str(exc)}, status=502)
        diff = label_diff(desired, actual, resolved.projection, prune=False)

        return self._send_json({
            "success": True,
            "enabled": True,
            "explain": explain,
            "diff": [self._diff_entry_json(entry, resolved) for entry in diff],
        })

    @staticmethod
    def _diff_entry_json(entry: Any, resolved: Any) -> dict:
        """Serialise one diff row (``name``/``op``/optional ``source``)."""
        payload: dict[str, Any] = {"name": entry.name, "op": entry.op}
        desired = getattr(entry, "desired", None)
        if desired is not None:
            axis = resolved.axes.get(getattr(desired, "axis", ""))
            value = None
            if axis is not None:
                value = axis.values.get(getattr(desired, "value", ""))
            source = getattr(value, "source", "") or getattr(axis, "source", "")
            if source:
                payload["source"] = source
        return payload

    def _route_post_sync_render_standalone(self) -> None:
        return self._send_sync_result(self.__class__.sync_executor.render_standalone())

    def _route_post_config_audit_apply(self) -> None:
        with self._locked_project_config():
            result = self._audit_service().apply_config_audit()
        return self._send_json(result)

    def _route_post_reflection_pair(self) -> None:
        body = self._read_body()
        if not isinstance(body, dict):
            raise ValueError("expected JSON body with reflection pair object")
        for field in ("id", "generator", "critic"):
            value = body.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("id, generator and critic are required")
        pair_id = self._reflection_service().ensure_pair_id(body)
        result = self._reflection_service().write_reflection_pair(
            pair_id, body, **self._save_options())
        return self._send_json(result)

    @staticmethod
    def _match_subserver_route(path: str) -> tuple[str, str] | None:
        """Return ``(name, action)`` if ``path`` matches the subserver control
        route ``/api/subserver/{name}/{action}`` with a whitelisted name and
        action, otherwise ``None``."""
        prefix = "/api/subserver/"
        if not path.startswith(prefix):
            return None
        parts = path[len(prefix):].split("/")
        if len(parts) != 2:
            return None
        name, action = parts
        if name in ("viz", "mcp") and action in ("start", "stop", "restart"):
            return name, action
        return None

    @staticmethod
    def _match_plugin_test_route(path: str) -> str | None:
        """Return the plugin id if path is /api/plugins/<id>/test, else None."""
        prefix, suffix = "/api/plugins/", "/test"
        if not (path.startswith(prefix) and path.endswith(suffix)):
            return None
        plugin_id = path[len(prefix):-len(suffix)]
        return plugin_id or None

    def _handle_subserver_action(self, name: str, action: str) -> None:
        """Dispatch a validated subserver control action to the VizManager and
        return the resulting status."""
        vm = self.__class__.viz_manager
        method = getattr(vm, f"{action}_{name}")
        ok = bool(method())
        return self._send_json({
            "success": ok,
            "service": name,
            "action": action,
            "status": vm.status(),
        })

    def _handle_get_models(self) -> None:
        """Return all registered models with curation + pricing metadata."""
        try:
            models = self._models_service()._collect_models()
            return self._send_json(
                {"models": models, "library": self._models_service().library_info()})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS")
            return self._send_json(body, status=status)

    def _handle_get_models_active(self) -> None:
        """Return only models that are currently active.

        A model is active when it is not blacklisted (always true here, see
        ``_collect_models``) and not in ``curation.disabled``. Tier dropdowns
        and model pickers in the admin UI consume this endpoint so disabled
        ids disappear from selectable options without rebuilding the registry.
        """
        try:
            models = [m for m in self._models_service()._collect_models() if m.get("enabled")]
            return self._send_json({"models": models})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_ACTIVE")
            return self._send_json(body, status=status)

    # ------------------------------------------------------------------ #
    # Models.dev integration (SDK primary, API fallback)                  #
    # ------------------------------------------------------------------ #

    # Negative-cache TTL for a total models.dev load failure (seconds). Keeps
    # an unreachable network from re-attempting a 30 s-timeout fetch on every
    # single request while still retrying soon enough to recover on its own.
    _MODELS_DEV_ERROR_TTL_SECONDS = 60.0

    def _load_models_dev_data(
        self, force_refresh: bool = False, timeout: float = 30.0
    ) -> dict:
        """Delegates to :class:`ModelsService` (issue #572).

        Kept as a real method (not inlined at call sites) because
        ``ModelsService._suggestions_from_models_dev`` routes through
        ``self._ctx.handler`` so unit tests can monkeypatch this exact
        instance method as their models.dev cache/network seam — see
        :attr:`ServiceContext.handler`. ``timeout`` is forwarded unchanged
        (issue #1609: catalog contexts pass their ``ctx.timeout``).
        """
        return self._models_service()._load_models_dev_data(force_refresh, timeout)

    def _handle_get_models_dev(self) -> None:
        try:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            raw_include_values = qs.get("include_deprecated")
            include_deprecated_explicit = (
                raw_include_values is not None and str(raw_include_values[0]).strip() != ""
            )
            service = self._models_service()
            effective = service._effective_model_catalog_config()
            if include_deprecated_explicit:
                raw_include = (raw_include_values[0] or "").strip().lower()
                include_deprecated = raw_include in {"1", "true", "yes", "on"}
            else:
                include_deprecated = bool((effective or {}).get("include_deprecated", False))

            raw = self._load_models_dev_data()
            data = dict(raw)
            providers = service._apply_pricing_overlay(dict(raw.get("providers", {})))

            # Effective config decides which models.dev slugs are enabled.
            enabled_slugs = set(enabled_modelsdev_slugs(effective))

            # Optional: filter to specific providers via ?providers=a,b,c.
            # Applied as a narrowing on top of enabled slugs (never re-enables
            # a disabled source). Applied AFTER the overlay merge so curated
            # providers resolve against the full catalog.
            provider_filter = qs.get('providers', [None])[0]
            requested: set[str] | None = None
            if provider_filter:
                requested = {p.strip() for p in provider_filter.split(',') if p.strip()}

            filtered_payload = filter_modelsdev_payload(
                {"providers": providers},
                include_deprecated=include_deprecated,
                enabled_slugs=enabled_slugs,
            )
            filtered = (filtered_payload or {}).get("providers") if isinstance(filtered_payload, dict) else {}
            if not isinstance(filtered, dict):
                filtered = {}
            if requested:
                filtered = {k: v for k, v in filtered.items() if k in requested}
                data['_filtered'] = True

            # Annotate status/deprecated for UI (copy; never mutate cache).
            annotated_providers: dict[str, Any] = {}
            for slug, node in filtered.items():
                if not isinstance(node, dict):
                    annotated_providers[slug] = node
                    continue
                node_copy = dict(node)
                models = node_copy.get("models")
                if isinstance(models, dict):
                    annotated: dict[str, Any] = {}
                    for mid, entry in models.items():
                        if isinstance(entry, dict):
                            item = dict(entry)
                            item["status"] = model_status(entry)
                            item["deprecated"] = is_deprecated_model(entry)
                            annotated[mid] = item
                        else:
                            annotated[mid] = entry
                    node_copy["models"] = annotated
                elif isinstance(models, list):
                    annotated_list: list[Any] = []
                    for entry in models:
                        if isinstance(entry, dict):
                            item = dict(entry)
                            item["status"] = model_status(entry)
                            item["deprecated"] = is_deprecated_model(entry)
                            annotated_list.append(item)
                        else:
                            annotated_list.append(entry)
                    node_copy["models"] = annotated_list
                annotated_providers[slug] = node_copy
            data['providers'] = annotated_providers
            return self._send_json(data)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_DEV")
            return self._send_json(body, status=status)

    def _handle_post_models_dev_refresh(self) -> None:
        try:
            # Issue #1609 (IC-3/RVW-04): one shared invalidation path. It drops
            # the class-level models.dev caches AND the provider-catalog
            # ``(provider, modelsdev)`` entries atomically, so a catalog refresh
            # never serves a models.dev payload the UI just refreshed around.
            self._models_service()._invalidate_models_dev_caches()
            # force_refresh=True tries the live API BEFORE the local SDK
            # snapshot, so pressing ↻ actually re-fetches even when a stale
            # bundled snapshot exists (the normal load path prefers the
            # snapshot by design — "SDK primary, API fallback").
            return self._send_json(self._models_service()._load_models_dev_data(force_refresh=True))
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_DEV_REFRESH")
            return self._send_json(body, status=status)

    def _handle_post_models_dev_import(self) -> None:
        """Import a model from models.dev into pricing-overlay.yaml."""
        try:
            body = self._read_body()
            if not isinstance(body, dict):
                raise ValueError("expected JSON body")  # noqa: TRY004
            provider_id = body.get("provider", "").strip()
            model_id = body.get("model_id", "").strip()
            input_cost = body.get("input_cost")
            output_cost = body.get("output_cost")
            if not provider_id or not model_id:
                raise ValueError("provider and model_id required")

            pricing_path = self._models_service().resolve_writable_asset("pricing")
            pricing_path.parent.mkdir(parents=True, exist_ok=True)

            pricing = {}
            if pricing_path.exists():
                pricing = yaml_safe_load(pricing_path.read_text(encoding="utf-8")) or {}
            if not isinstance(pricing, dict):
                pricing = {}
            prices = pricing.setdefault("prices", {})
            if not isinstance(prices, dict):
                prices = {}
                pricing["prices"] = prices
            prov = prices.setdefault(provider_id, {})
            if not isinstance(prov, dict):
                prov = {}
                prices[provider_id] = prov
            # Persist the overlay key under the EXACT registry id
            # _collect_models() looks the price up by (per-model resolution,
            # see _resolve_registry_model_id): anthropic's canonical models
            # are bare, its OpenRouter extras are namespaced, and opencode-go
            # is namespaced throughout — a blanket per-provider rule would
            # make imported prices silently invisible in /api/models.
            overlay_key = self._models_service()._resolve_registry_model_id(provider_id, model_id)
            prov[overlay_key] = {"input": float(input_cost) if input_cost is not None else 0.0,
                                 "output": float(output_cost) if output_cost is not None else 0.0}

            # Atomic write with backup. Only back up an EXISTING file —
            # _backup() reads the original, so a first-ever import (no
            # pricing-overlay.yaml yet) would otherwise fail with a 500.
            if pricing_path.exists():
                self.__class__.config_manager._backup(pricing_path)
            tmp_path = _tmp_sibling(pricing_path)
            tmp_path.write_text(
                yaml.dump(pricing, default_flow_style=False, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
            os.replace(tmp_path, pricing_path)
            return self._send_json({"success": True, "provider": provider_id, "model_id": overlay_key})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_DEV_IMPORT")
            return self._send_json(body, status=status)

    def _handle_post_models_update(self) -> None:
        """Run ``sync.py --update-models``; it picks the library target itself."""
        try:
            return self._send_sync_result(
                self.__class__.sync_executor._run(["--update-models"]))
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_UPDATE")
            return self._send_json(body, status=status)

    def _handle_post_models_clear_override(self) -> None:
        """Delete the project-local model registry (a `local` library is re-seeded on sync)."""
        try:
            project_root = Path(self.__class__.root)
            target_file = project_root / ".meta-config" / "generated" / "model-registry.json"
            if target_file.exists():
                target_file.unlink()
            return self._send_json({"success": True})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_CLEAR_OVERRIDE")
            return self._send_json(body, status=status)

    def _read_id_list(self) -> list[str]:
        """Parse the request body and return a deduplicated list of model ids.

        Body shape: ``{"ids": ["model-id-1", ...]}``. Raises ``ValueError``
        on an empty or invalid body so the dispatcher returns HTTP 400.
        """
        raw_bytes = self._read_raw_body()
        if not raw_bytes:
            raise ValueError("empty body")
        raw = raw_bytes.decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON body: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("body must be a JSON object with 'ids' field")  # noqa: TRY004
        ids = data.get("ids")
        if not isinstance(ids, list):
            raise ValueError("'ids' must be a list of strings")  # noqa: TRY004
        seen: set[str] = set()
        result: list[str] = []
        for item in ids:
            if not isinstance(item, str) or not item:
                continue
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        return result

    def _handle_post_models_exclude(self) -> None:
        """Add model ids to the curation blacklist (hard exclusion).

        Blacklisted ids are filtered out during model-registry generation, so
        the next ``sync.py --update-models`` run will drop them entirely. The
        response shape (``{"success": true, "blacklisted_count": N}``) keeps
        backward compatibility with the existing UI while signalling that the
        backing store is the writable ``model-curation.yaml`` (master:
        ``config/``, consumer: ``.meta-config/``).
        """
        try:
            try:
                ids_to_blacklist = self._read_id_list()
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, status=400)

            path, curation = self._models_service()._load_writable_curation()
            blacklist = list(curation.get("blacklist", []))
            existing = set(blacklist)
            added = 0
            for model_id in ids_to_blacklist:
                if model_id not in existing:
                    blacklist.append(model_id)
                    existing.add(model_id)
                    added += 1
            curation["blacklist"] = blacklist
            from lib.curation import save_curation_file  # type: ignore[import]

            save_curation_file(path, curation)

            return self._send_json({
                "success": True,
                "blacklisted_count": added,
                "total": len(blacklist),
            })
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_EXCLUDE")
            return self._send_json(body, status=status)

    def _handle_post_models_disable(self) -> None:
        """Add model ids to the curation ``disabled`` list (soft exclusion).

        Disabled ids stay in the registry (so historical references remain
        resolvable) but are hidden from tier dropdowns and model pickers via
        ``/api/models/active``.
        """
        try:
            try:
                ids_to_disable = self._read_id_list()
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, status=400)

            path, curation = self._models_service()._load_writable_curation()
            disabled = list(curation.get("disabled", []))
            existing = set(disabled)
            added = 0
            for model_id in ids_to_disable:
                if model_id not in existing:
                    disabled.append(model_id)
                    existing.add(model_id)
                    added += 1
            curation["disabled"] = disabled
            from lib.curation import save_curation_file  # type: ignore[import]

            save_curation_file(path, curation)

            return self._send_json({
                "status": "ok",
                "disabled_count": added,
                "total": len(disabled),
            })
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_DISABLE")
            return self._send_json(body, status=status)

    def _handle_post_models_enable(self) -> None:
        """Remove model ids from the curation ``disabled`` list.

        Re-enables previously soft-excluded models. Ids that are not currently
        disabled are silently skipped so the call is idempotent.
        """
        try:
            try:
                ids_to_enable = self._read_id_list()
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, status=400)

            path, curation = self._models_service()._load_writable_curation()
            disabled = list(curation.get("disabled", []))
            to_remove = set(ids_to_enable)
            removed = 0
            new_disabled = []
            for model_id in disabled:
                if model_id in to_remove:
                    removed += 1
                else:
                    new_disabled.append(model_id)
            locked = sorted(
                to_remove & set(self._models_service()._load_curation()["disabled"])
                - set(disabled))
            if locked:
                return self._send_json({
                    "error": "disabled by the framework curation "
                             "(model-library.source: global): " + ", ".join(locked),
                }, status=409)
            curation["disabled"] = new_disabled
            from lib.curation import save_curation_file  # type: ignore[import]

            save_curation_file(path, curation)

            return self._send_json({
                "status": "ok",
                "enabled_count": removed,
                "total": len(new_disabled),
            })
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODELS_ENABLE")
            return self._send_json(body, status=status)

    def _handle_post_pricing_update(self) -> None:
        """Update pricing-overlay.yaml with new prices from UI."""
        try:
            raw = self._read_raw_body()
            if not raw:
                return self._send_json({"error": "Empty body"}, status=400)
            data = json.loads(raw.decode("utf-8"))

            pricing_path = self._models_service().resolve_writable_asset("pricing")

            pricing = {}
            if pricing_path.exists():
                pricing = yaml_safe_load(pricing_path.read_text(encoding="utf-8")) or {}

            if "prices" not in pricing:
                pricing["prices"] = {}

            updates = data.get("updates", [])
            for u in updates:
                provider = u.get("provider")
                model_id = u.get("id")
                input_c = u.get("input_cost")
                output_c = u.get("output_cost")

                if provider not in pricing["prices"]:
                    pricing["prices"][provider] = {}

                if model_id not in pricing["prices"][provider]:
                    pricing["prices"][provider][model_id] = {}

                if input_c is not None:
                    pricing["prices"][provider][model_id]["input"] = float(input_c)
                if output_c is not None:
                    pricing["prices"][provider][model_id]["output"] = float(output_c)

            pricing_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = _tmp_sibling(pricing_path)
            tmp_path.write_text(
                yaml.dump(pricing, default_flow_style=False, sort_keys=False),
                encoding="utf-8",
            )
            os.replace(tmp_path, pricing_path)

            return self._send_json({"success": True})
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except ValueError as exc:
            return self._send_json(
                {"error": "bad_request", "detail": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_PRICING_UPDATE")
            return self._send_json(body, status=status)

    def _handle_post_pricing_reset(self) -> None:
        try:
            raw = self._read_raw_body()
            if not raw:
                return self._send_json({"error": "Empty body"}, status=400)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")

            pricing_path = self._models_service().resolve_writable_asset("pricing")

            removed = False
            if pricing_path.exists():
                pricing = yaml_safe_load(pricing_path.read_text(encoding="utf-8")) or {}
                if isinstance(pricing, dict) and isinstance(pricing.get("prices"), dict):
                    provider = data.get("provider")
                    model_id = data.get("id")
                    provider_prices = pricing["prices"].get(provider)
                    if isinstance(provider_prices, dict) and model_id in provider_prices:
                        del provider_prices[model_id]
                        # Remove provider block if empty or only metadata (_url) remains.
                        if not provider_prices or set(provider_prices) == {"_url"}:
                            del pricing["prices"][provider]
                        self.__class__.config_manager._backup(pricing_path)
                        tmp_path = _tmp_sibling(pricing_path)
                        tmp_path.write_text(
                            yaml.dump(pricing, default_flow_style=False, sort_keys=False),
                            encoding="utf-8",
                        )
                        os.replace(tmp_path, pricing_path)
                        removed = True

            return self._send_json({"success": True, "removed": removed})
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except ValueError as exc:
            return self._send_json(
                {"error": "bad_request", "detail": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_PRICING_RESET")
            return self._send_json(body, status=status)

    # ------------------------------------------------------------------ #
    # Centralized per-provider model-source preference                    #
    # ------------------------------------------------------------------ #

    def _handle_get_model_source(self) -> None:
        """Return the central per-provider model-source map (single source of
        truth for every model dropdown/suggestion in the Admin UI)."""
        try:
            return self._send_json({
                "preferences": self._models_service()._read_model_source_prefs(),
                "default": self._models_service()._default_model_source(),
            })
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_SOURCE")
            return self._send_json(body, status=status)

    def _handle_post_model_source(self) -> None:
        """Set one provider's model source and persist it centrally to
        ``.meta-config/project.yaml`` → ``model-source-preference``.

        Body: ``{"provider": "Opencode", "source": "modelsdev"}``.
        """
        try:
            body = self._read_body()
            if not isinstance(body, dict):
                raise ValueError("expected JSON body")  # noqa: TRY004
            provider = str(body.get("provider", "")).strip()
            source = str(body.get("source", "")).strip()
            if not provider:
                return self._send_json({"error": "provider required"}, status=400)
            if source not in VALID_MODEL_SOURCES:
                return self._send_json(
                    {"error": f"source must be one of {list(VALID_MODEL_SOURCES)}"}, status=400)

            try:
                self._assert_project_sections_writable(("model-source-preference",))
            except ValueError as exc:
                # Non-writable section: explicit 400, no write (ADM-03 / AC-11).
                return self._send_json({"error": str(exc)}, status=400)
            with self._locked_project_config() as manager:
                project = manager.read("project")
                if not isinstance(project, dict):
                    project = {}
                prefs = project.get("model-source-preference")
                if not isinstance(prefs, dict):
                    prefs = {}
                prefs[provider] = source
                project["model-source-preference"] = prefs
                manager.write("project", project)

            return self._send_json({
                "success": True,
                "preferences": {
                    str(k): v for k, v in prefs.items()
                    if isinstance(v, str) and v in VALID_MODEL_SOURCES
                },
            })
        except SaveRejectedError:
            raise  # 409 stale, answered by do_POST
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_SOURCE")
            return self._send_json(body, status=status)

    def _handle_post_model_source_batch(self) -> None:
        """Set the model source for multiple providers in a single write.

        Persists the whole ``model-source-preference`` map in one
        ``config_manager.write`` call, so the Admin UI's "Per provider" row
        can offer a batched Save instead of one POST per dropdown change.

        Body: ``{"preferences": {"Opencode": "modelsdev", "Claude": "registry"}}``.
        """
        try:
            body = self._read_body()
            if not isinstance(body, dict):
                raise ValueError("expected JSON body")  # noqa: TRY004
            incoming = body.get("preferences")
            if not isinstance(incoming, dict) or not incoming:
                return self._send_json({"error": "preferences object required"}, status=400)

            invalid_sources = {
                str(source) for source in incoming.values()
                if source not in VALID_MODEL_SOURCES
            }
            if invalid_sources:
                return self._send_json(
                    {"error": f"source must be one of {list(VALID_MODEL_SOURCES)}"}, status=400)

            try:
                self._assert_project_sections_writable(("model-source-preference",))
            except ValueError as exc:
                # Non-writable section: explicit 400, no write (ADM-03 / AC-11).
                return self._send_json({"error": str(exc)}, status=400)
            with self._locked_project_config() as manager:
                project = manager.read("project")
                if not isinstance(project, dict):
                    project = {}
                prefs = project.get("model-source-preference")
                if not isinstance(prefs, dict):
                    prefs = {}
                for provider, source in incoming.items():
                    prefs[str(provider)] = str(source)
                project["model-source-preference"] = prefs
                manager.write("project", project)

            return self._send_json({
                "success": True,
                "preferences": {
                    str(k): v for k, v in prefs.items()
                    if isinstance(v, str) and v in VALID_MODEL_SOURCES
                },
            })
        except SaveRejectedError:
            raise
        except Exception as exc:
            status, body = self._handle_error(exc, "ERR_MODEL_SOURCE_BATCH")
            return self._send_json(body, status=status)

    def _handle_get_model_sources(self) -> None:
        """Return effective model-catalog source config (framework + project override)."""
        try:
            service = self._models_service()
            warnings: list[str] = []
            effective = service._effective_model_catalog_config(warn=warnings.append)
            project_config = service._project_config_snapshot()
            unknown_sources = service._model_catalog_unknown_sources(project_config)
            agent_meta_root, _project_root, _cfg = service._library_args()
            framework = load_framework_model_sources(agent_meta_root)
            sources = effective.get("sources") if isinstance(effective, dict) else {}
            if not isinstance(sources, dict):
                sources = {}
            enabled_sources = [
                name for name, sdef in sources.items()
                if isinstance(name, str) and isinstance(sdef, dict) and sdef.get("enabled", False)
            ]
            return self._send_json({
                "include_deprecated": bool((effective or {}).get("include_deprecated", False)),
                "enabled_sources": enabled_sources,
                "sources": sources,
                "unknown_sources": unknown_sources,
                "warnings": warnings,
                "defaults": (framework.get("defaults") if isinstance(framework, dict) else {}) or {},
                "framework_sources": (framework.get("sources") if isinstance(framework, dict) else {}) or {},
            })
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_SOURCES")
            return self._send_json(body, status=status)

    def _handle_post_model_sources(self) -> None:
        """Persist project model-catalog source config (model-catalog section)."""
        try:
            body = self._read_body()
            if not isinstance(body, dict):
                return self._send_json({"error": "expected JSON body"}, status=400)
            try:
                self._assert_project_sections_writable(("model-catalog",))
            except ValueError as exc:
                return self._send_json({"error": str(exc)}, status=400)

            service = self._models_service()
            agent_meta_root, _project_root, _cfg = service._library_args()
            framework = load_framework_model_sources(agent_meta_root)
            known = set((framework.get("sources") or {}).keys()) if isinstance(framework, dict) else set()

            warnings: list[str] = []
            unknown_sources: list[str] = []
            seen_unknown: set[str] = set()

            def _mark_unknown(name: str) -> None:
                if name not in seen_unknown:
                    seen_unknown.add(name)
                    unknown_sources.append(name)
                    warnings.append(f"model-catalog: unknown source {name!r} ignored")

            # Only the fields present in the request; merged into the stored block below.
            updates: dict[str, Any] = {}
            drop_overrides = False

            if "include_deprecated" in body:
                val = body.get("include_deprecated")
                if not isinstance(val, bool):
                    return self._send_json({"error": "include_deprecated must be a boolean"}, status=400)
                updates["include_deprecated"] = val

            if "enabled_sources" in body:
                raw_enabled = body.get("enabled_sources")
                if not isinstance(raw_enabled, list):
                    return self._send_json({"error": "enabled_sources must be a list"}, status=400)
                normalized_enabled: list[str] = []
                for item in raw_enabled:
                    if not isinstance(item, str):
                        return self._send_json({"error": "enabled_sources entries must be strings"}, status=400)
                    if item not in known:
                        _mark_unknown(item)
                        continue
                    if item not in normalized_enabled:
                        normalized_enabled.append(item)
                updates["enabled_sources"] = normalized_enabled

            if "source_overrides" in body:
                raw_overrides = body.get("source_overrides")
                if not isinstance(raw_overrides, dict):
                    return self._send_json({"error": "source_overrides must be an object"}, status=400)
                normalized_overrides: dict[str, Any] = {}
                for name, override in raw_overrides.items():
                    if not isinstance(name, str):
                        return self._send_json({"error": "source_overrides keys must be strings"}, status=400)
                    if name not in known:
                        _mark_unknown(name)
                        continue
                    if not isinstance(override, dict):
                        return self._send_json({"error": f"source_overrides.{name} must be an object"}, status=400)
                    normalized_overrides[name] = dict(override)
                if normalized_overrides:
                    updates["source_overrides"] = normalized_overrides
                else:
                    # Request explicitly provided source_overrides but all entries
                    # were unknown/empty; remove stale key instead of keeping old value.
                    drop_overrides = True

            with self._locked_project_config() as manager:
                project = manager.read("project")
                if not isinstance(project, dict):
                    project = {}
                existing_block = project.get("model-catalog")
                # Merge with the existing block so partial POSTs (UI sends only the
                # changed field) do not wipe other model-catalog keys.
                new_block = dict(existing_block) if isinstance(existing_block, dict) else {}
                new_block.update(updates)
                if drop_overrides:
                    new_block.pop("source_overrides", None)
                project["model-catalog"] = new_block
                manager.write("project", project)

            effective = service._effective_model_catalog_config()
            sources = effective.get("sources") if isinstance(effective, dict) else {}
            if not isinstance(sources, dict):
                sources = {}
            enabled_sources = [
                name for name, sdef in sources.items()
                if isinstance(name, str) and isinstance(sdef, dict) and sdef.get("enabled", False)
            ]
            return self._send_json({
                "success": True,
                "include_deprecated": bool((effective or {}).get("include_deprecated", False)),
                "enabled_sources": enabled_sources,
                "sources": sources,
                "unknown_sources": unknown_sources,
                "warnings": warnings,
            })
        except SaveRejectedError:
            raise
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_SOURCES")
            return self._send_json(body, status=status)

    def _handle_post_model_inherit(self) -> None:
        """Toggle main-chat model inheritance for one provider.

        Server-side counterpart of the Models page's second toggle bar
        (next to the Override-All bar): sets or deletes the provider key in
        the project.yaml ``model-inherit-main-chat`` block. When enabled,
        sync.py omits the model field for every agent of that provider so it
        inherits the main chat model at runtime (lib/roles.py::resolve_model
        returns "" and inject_model_field() skips the field).

        Body: ``{"provider": "Opencode", "enabled": true}``. Disabling
        removes the provider key; an empty block is removed entirely.

        Rejects enabling a provider that still has a truthy
        ``model-override-all`` entry with HTTP 409 — the two keys are
        mutually exclusive per provider (same rule the sync-side validation
        in lib/config.py enforces hard-fatal on direct YAML edits).

        Rejects providers missing from the central registry
        (``load_providers_config``, i.e. config/ai-providers.yaml) with
        HTTP 400.
        """
        try:
            body = self._read_body()
            if not isinstance(body, dict):
                return self._send_json({"error": "expected JSON body"}, status=400)
            provider = str(body.get("provider", "")).strip()
            enabled = body.get("enabled")
            if not provider:
                return self._send_json({"error": "provider required"}, status=400)
            if not isinstance(enabled, bool):
                return self._send_json(
                    {"error": "enabled must be true or false"}, status=400)

            # Whitelist against known provider keys (same registry the
            # Models page consumes via config/ai-providers.yaml).
            self._ensure_lib_on_path()
            from lib.providers import load_providers_config

            provider_config = load_providers_config(self._agent_meta_root())
            if not isinstance(provider_config, dict) or provider not in provider_config:
                return self._send_json(
                    {"error": f"unknown provider '{provider}'"}, status=400)

            try:
                self._assert_project_sections_writable(("model-inherit-main-chat",))
            except ValueError as exc:
                # Non-writable section: explicit 400, no write (ADM-03 / AC-11).
                return self._send_json({"error": str(exc)}, status=400)
            with self._locked_project_config() as manager:
                project = manager.read("project")
                if not isinstance(project, dict):
                    project = {}

                override_all = project.get("model-override-all")
                conflict = bool(enabled and isinstance(override_all, dict)
                                and override_all.get(provider))
                if not conflict:
                    inherit = project.get("model-inherit-main-chat")
                    if not isinstance(inherit, dict):
                        inherit = {}
                    if enabled:
                        inherit[provider] = True
                    else:
                        inherit.pop(provider, None)
                    if inherit:
                        project["model-inherit-main-chat"] = inherit
                    else:
                        project.pop("model-inherit-main-chat", None)
                    manager.write("project", project)

            if conflict:
                other = _other_model_block("model-inherit-main-chat")
                return self._send_json(
                    {
                        "error": (
                            f"conflicting model configuration for provider "
                            f"'{provider}': '{other}' and "
                            f"'model-inherit-main-chat' are mutually "
                            f"exclusive per provider — clear the '{other}' "
                            f"entry for '{provider}' first."
                        )
                    },
                    status=409,
                )

            return self._send_json({
                "success": True,
                "provider": provider,
                "enabled": enabled,
                "inherit_main_chat": dict(inherit),
            })
        except SaveRejectedError:
            raise
        except Exception as exc:
            status, body = self._handle_error(exc, "ERR_MODEL_INHERIT")
            return self._send_json(body, status=status)

    def _handle_get_model_suggestions(self) -> None:
        """Return the model suggestions for one provider from its catalog union.

        Issue #1609 (IC-3/AC3) replaces the former single-source contract: for
        a modelsdev-sourced provider the suggestions are the union of
        models.dev, the runtime probe and the configured provider API
        (``_suggestions_from_catalog``), so every model dropdown (Models &
        Pricing per-provider view, Provider Tier Overrides and tier-preset
        datalists) shows the ids the runtime can actually execute. When that
        union is empty the registry suggestions REPLACE the result — a
        fail-over, never a mix of both catalogs in one response.

        Query: ``?provider=<framework provider name>``.
        Response: ``{"provider", "source", "models": [{"id","name","provider",
        "context_length"?, "minimum_plan"?}], "catalog": {"source", "sources",
        "stale", "error"?}}``. ``source`` stays ``"modelsdev"``/``"registry"``
        and always names the effective origin of ``models``; ``catalog``
        reports the catalog state the suggestions were derived from.
        """
        try:
            qs = parse_qs(urlparse(self.path).query)
            provider = (qs.get("provider", [""])[0] or "").strip()
            raw_include_values = qs.get("include_deprecated")
            include_deprecated_explicit = (
                raw_include_values is not None and str(raw_include_values[0]).strip() != ""
            )
            if not provider:
                return self._send_json({"error": "provider query param required"}, status=400)
            service = self._models_service()
            effective = service._effective_model_catalog_config()
            if include_deprecated_explicit:
                raw_include = (raw_include_values[0] or "").strip().lower()
                include_deprecated = raw_include in {"1", "true", "yes", "on"}
            else:
                include_deprecated = bool((effective or {}).get("include_deprecated", False))
            source = service._resolve_model_source(provider)
            catalog_row: dict[str, Any] | None = None
            try:
                catalog_row = service._catalog_provider(provider)
            except _UnknownProviderError:
                # Provider not in the project's ai-providers.yaml: keep the
                # registry answer (the endpoint has always tolerated that) and
                # report why the catalog is unavailable.
                catalog_row = None
            catalog_summary: dict[str, Any] = {
                "source": None,
                "sources": [],
                "stale": False,
            }
            if catalog_row:
                catalog_summary["source"] = catalog_row.get("source")
                catalog_summary["sources"] = list(catalog_row.get("sources") or [])
                catalog_summary["stale"] = bool(catalog_row.get("stale"))
                if catalog_row.get("error"):
                    catalog_summary["error"] = catalog_row["error"]
            else:
                catalog_summary["error"] = f"unknown provider: {provider}"
            # The union/legacy decision lives in ``_suggestions_from_catalog``
            # and is gated on the ACTUAL catalog sources (modelsdev vs. static
            # / runtime / provider-api) — never on an import-time slug facade
            # (F4). An unavailable catalog (empty row) degrades to the
            # models.dev-only path there and falls back to the registry below.
            models: list[dict] = []
            modelsdev_slug = PROVIDER_MODELSDEV_SLUGS.get(provider)
            modelsdev_source_enabled = (
                modelsdev_slug is None
                or modelsdev_slug in set(enabled_modelsdev_slugs(effective))
            )
            if source == "modelsdev" and modelsdev_source_enabled:
                models = service._suggestions_from_catalog(provider, catalog_row or {}, include_deprecated=include_deprecated)
            if not models:
                # Union unavailable (network failure, no catalog entry) or a
                # registry-only provider: serve the registry suggestions.
                source = "registry"
                models = service._suggestions_from_registry(provider)
            return self._send_json(
                {
                    "provider": provider,
                    "source": source,
                    "models": models,
                    "catalog": catalog_summary,
                }
            )
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_SUGGESTIONS")
            return self._send_json(body, status=status)

    def _handle_get_model_catalog(self) -> None:
        """``GET /api/model-catalog[?provider=<Name>]`` (issue #1609, IC-3/AC1).

        Returns ``{"generated_at", "providers": [<ProviderCatalog-as-dict>]}``.
        An unknown ``?provider=`` is a client error: ``400 {"error": "unknown
        provider: <name>"}``. Adapter failures never surface as HTTP errors —
        they stay per-source ``error``/``source_status`` data (AC6).
        """
        try:
            qs = parse_qs(urlparse(self.path).query)
            provider = (qs.get("provider", [""])[0] or "").strip() or None
            return self._send_json(self._models_service()._get_catalog(provider))
        except _UnknownProviderError as exc:
            return self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_CATALOG")
            return self._send_json(body, status=status)

    def _handle_post_model_catalog_refresh(self) -> None:
        """``POST /api/model-catalog/refresh[?provider=<Name>]`` (IC-3/AC2).

        Invalidates both models.dev caches, force-refreshes the catalog without
        a restart, and attaches the opt-in hot-write result per provider.
        Unknown provider -> ``400``; per-provider adapter failures stay ``200``
        with an ``error`` on the row.
        """
        try:
            qs = parse_qs(urlparse(self.path).query)
            provider = (qs.get("provider", [""])[0] or "").strip() or None
            return self._send_json(self._models_service()._refresh_catalog(provider))
        except _UnknownProviderError as exc:
            return self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_CATALOG_REFRESH")
            return self._send_json(body, status=status)

    def _load_providers_registry(self) -> dict:
        """Load the raw provider registry (``config/ai-providers.yaml``).

        Fail-safe: any import/load error degrades to ``{}`` so the project
        channel's :meth:`_validate_project_provider_options` then rejects any
        non-default value (fail-closed, REV-R5) instead of crashing.
        """
        try:
            self._ensure_lib_on_path()
            from lib.providers import load_providers_config
            registry = load_providers_config(self._agent_meta_root())
        except Exception:
            return {}
        return registry if isinstance(registry, dict) else {}

    def _validate_project_provider_options(self, provider_options: Any) -> None:
        """Validate the project channel's ``provider-options`` surface values.

        REV-R4 / SPEC-ADMIN-UI-OPENCODE-SURFACE-AMENDMENT-2026-10-03 §3.2: the
        project editor writes through this channel, so it must be validated
        server-side, not client-side only. For every provider option entry that
        declares ``surface-version`` the allowed set is read from that
        provider's registry ``mcp-config.surface-formats`` via the shared
        :func:`_validate_surface_versions` helper. A provider absent from the
        registry has no format map and may only declare ``v2``. Raises
        ``ValueError`` (mapped to HTTP 400) — callers invoke it *before* any
        write.
        """
        if not isinstance(provider_options, dict):
            raise ValueError(
                "invalid 'provider-options': expected an object, "
                f"got {type(provider_options).__name__}"
            )
        registry = self._load_providers_registry()
        candidates: dict = {}
        for provider, options in provider_options.items():
            if not isinstance(options, dict) or "surface-version" not in options:
                continue
            entry = registry.get(provider)
            mcp_config = (
                entry.get("mcp-config") if isinstance(entry, dict) else None
            )
            candidates[provider] = {
                "surface-version": options.get("surface-version"),
                "mcp-config": mcp_config if isinstance(mcp_config, dict) else {},
            }
        _validate_surface_versions(candidates)

    def _handle_get_ai_providers(self) -> None:
        try:
            path = resolve_asset(self.__class__.root, "config") / "ai-providers.yaml"
            data = {}
            if path.exists():
                data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
            if not isinstance(data, dict):
                data = {}
            providers = data.get("providers", data)
            if not isinstance(providers, dict):
                providers = {}
            # REV-R1/D3: the editable registry object stays raw; the resolved
            # surface is exposed as a separate read-only sibling, computed with
            # the effective project config so what is shown equals what sync
            # generates.
            project_config = self.__class__.config_manager.read("project")
            if not isinstance(project_config, dict):
                project_config = {}
            active_surface: dict = {}
            try:
                self._ensure_lib_on_path()
                from lib.providers import load_providers_config
                resolved = load_providers_config(
                    self._agent_meta_root(), project_config)
                active_surface = _compute_active_surface(resolved)
            except Exception:  # noqa: BLE001 - never break the editable view
                active_surface = {}
            return self._send_json(
                {"providers": providers, "active-surface": active_surface})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_AI_PROVIDERS")
            return self._send_json(body, status=status)

    def _handle_post_ai_providers_update(self) -> None:
        try:
            raw = self._read_raw_body()
            data = json.loads(raw.decode("utf-8")) if raw else {}
            allow_lossy = False
            if isinstance(data, dict):
                # REV-R1: strip the reserved read-only ``active-surface`` key —
                # both as a top-level sibling of ``providers`` and as a provider
                # name inside the registry map (shallow copies — no in-place
                # mutation) — and validate surface versions before yaml.dump; a
                # rejected request writes nothing.
                from lib.yaml_roundtrip import ALLOW_LOSSY_KEY

                data = dict(data)
                # issue #847: explicit opt-in for a lossy (comment-dropping)
                # save — consumed here so it is never persisted.
                allow_lossy = data.pop(ALLOW_LOSSY_KEY, False) is True
                data.pop("active-surface", None)
                if isinstance(data.get("providers"), dict):
                    providers = dict(data["providers"])
                    providers.pop("active-surface", None)
                    data["providers"] = providers
                else:
                    # Flat (legacy) registry: the body is the provider map.
                    providers = data
                try:
                    _validate_surface_versions(providers)
                except ValueError as exc:
                    return self._send_json({"error": str(exc)}, status=400)
            path = resolve_asset(self.__class__.root, "config") / "ai-providers.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            # Preserve block-literal (``|``) style for multi-line values,
            # matching ConfigManager.write / sync.py (issue #717).
            from lib.io import yaml_dump_preserving_multiline

            new_text = yaml_dump_preserving_multiline(
                yaml,
                data,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )
            # issue #847: refuse to silently strip YAML comments/key order
            # (abort by default, warn + proceed on explicit ``allow_lossy``).
            if path.exists():
                from lib.yaml_roundtrip import (
                    YamlRoundTripLoss,
                    assert_roundtrip_preserved,
                )

                try:
                    assert_roundtrip_preserved(
                        path.read_text(encoding="utf-8"),
                        new_text,
                        context=f"config/{path.name}",
                        allow_lossy=allow_lossy,
                    )
                except YamlRoundTripLoss as exc:
                    return self._send_json({"error": str(exc)}, status=400)
            tmp_path = _tmp_sibling(path)
            tmp_path.write_text(new_text, encoding="utf-8")
            os.replace(tmp_path, path)
            # Drop the parse-cache entry so the re-read sees the new document.
            from lib.io import invalidate_yaml_cache

            invalidate_yaml_cache(path)
            return self._send_json({"success": True})
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except ValueError as exc:
            return self._send_json(
                {"error": "bad_request", "detail": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_AI_PROVIDERS_UPDATE")
            return self._send_json(body, status=status)

    def _handle_get_tier_presets(self) -> None:
        try:
            path = resolve_asset(self.__class__.root, "config") / "tier-presets.yaml"
            data = {}
            if path.exists():
                data = yaml_safe_load(path.read_text(encoding="utf-8")) or {}
            return self._send_json(data)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_TIER_PRESETS")
            return self._send_json(body, status=status)

    def _handle_get_tier_presets_merged(self) -> None:
        """Return merged tier presets: global + project-local.

        Each preset carries a ``source`` field (``"global"`` or ``"project"``).
        Project-local presets (from ``.meta-config/project.yaml`` →
        ``tier-presets``) override global ones with the same key. The Admin UI
        uses this endpoint to surface both sets in tier-preset dropdowns and
        the tier-presets matrix view.
        """
        try:
            # 1. Load global tier presets (mirrors _handle_get_tier_presets).
            global_path = resolve_asset(self.__class__.root, "config") / "tier-presets.yaml"
            global_data: dict = {}
            if global_path.exists():
                global_data = yaml_safe_load(global_path.read_text(encoding="utf-8")) or {}

            # 2. Load project-local tier-presets from .meta-config/project.yaml.
            project_data: dict = {}
            try:
                project_cfg = self.__class__.config_manager.read("project") or {}
                if isinstance(project_cfg, dict):
                    raw = project_cfg.get("tier-presets") or {}
                    if isinstance(raw, dict):
                        project_data = raw
            except Exception:  # noqa: BLE001
                project_data = {}

            # 3. Merge — global first, project overrides per-key with source tag.
            merged: dict = {}
            for key, val in (global_data or {}).items():
                if not isinstance(val, dict):
                    continue
                entry = dict(val)
                entry["source"] = "global"
                merged[key] = entry
            for key, val in (project_data or {}).items():
                if not isinstance(val, dict):
                    continue
                entry = dict(val)
                entry["source"] = "project"
                merged[key] = entry

            return self._send_json(merged)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_TIER_PRESETS_MERGED")
            return self._send_json(body, status=status)

    def _handle_post_tier_presets_update(self) -> None:
        try:
            raw = self._read_raw_body()
            data = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(data, dict):
                return self._send_json({"error": "Payload must be a JSON object"}, status=400)
            from lib.yaml_roundtrip import ALLOW_LOSSY_KEY

            data = dict(data)
            # issue #1173: consume the lossy-save opt-in before preset
            # validation so it is neither rejected nor persisted.
            allow_lossy = data.pop(ALLOW_LOSSY_KEY, False) is True
            for preset_id, preset_val in data.items():
                if not isinstance(preset_val, dict) or (
                    "tiers" not in preset_val and "mapping" not in preset_val
                ):
                    return self._send_json(
                        {"error": f"Preset '{preset_id}' must be an object with a 'tiers' or 'mapping' key"},
                        status=400,
                    )
                # Strip synthetic fields added by the merged endpoint before persisting.
                preset_val.pop("source", None)
                providers_block = preset_val.get("providers")
                if isinstance(providers_block, dict):
                    for prov_val in providers_block.values():
                        if isinstance(prov_val, dict):
                            prov_val.pop("source", None)
            path = resolve_asset(self.__class__.root, "config") / "tier-presets.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            from lib.io import yaml_dump_preserving_multiline

            new_text = yaml_dump_preserving_multiline(
                yaml,
                data,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )
            # issue #1173: same diff guard as ai-providers (#847) — PyYAML
            # drops comments, so abort unless ``allow_lossy`` was requested.
            if path.exists():
                from lib.yaml_roundtrip import (
                    YamlRoundTripLoss,
                    assert_roundtrip_preserved,
                )

                try:
                    assert_roundtrip_preserved(
                        path.read_text(encoding="utf-8"),
                        new_text,
                        context=f"config/{path.name}",
                        allow_lossy=allow_lossy,
                    )
                except YamlRoundTripLoss as exc:
                    return self._send_json({"error": str(exc)}, status=400)
            tmp_path = _tmp_sibling(path)
            tmp_path.write_text(new_text, encoding="utf-8")
            os.replace(tmp_path, path)
            # Drop the parse-cache entry so the re-read sees the new document.
            from lib.io import invalidate_yaml_cache

            invalidate_yaml_cache(path)
            return self._send_json({"success": True})
        except PayloadTooLargeError as exc:
            return self._send_json(
                {"error": "payload_too_large", "detail": str(exc)}, status=413)
        except ValueError as exc:
            return self._send_json(
                {"error": "bad_request", "detail": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_TIER_PRESETS_UPDATE")
            return self._send_json(body, status=status)

    def _agent_meta_root(self) -> Path:
        """Resolve the agent-meta framework root for lib helpers.

        Delegates to :meth:`ServiceContext.agent_meta_root` (issue #572) so the
        handler and the extracted services share one resolution.
        """
        return self._service_context().agent_meta_root()

    def _handle_get_model_mapping(self) -> None:
        """Return a matrix of role → resolved model ID for every provider.

        Loads role-defaults.yaml and tier-presets.yaml once, then resolves
        each role × provider combination in memory — no repeated disk I/O.
        """
        try:
            self._ensure_lib_on_path()
            from lib.io import _load_yaml_or_json
            from lib.providers import provider_has_capability, resolve_providers
            from lib.roles import _KNOWN_TIERS, _resolve_tier_to_model, _upgrade_tier

            project_config = self.__class__.config_manager.read("project") or {}
            agent_meta_root = self._agent_meta_root()
            raw_providers_cfg, _ = _load_yaml_or_json(agent_meta_root / "config" / "ai-providers.yaml")
            if not isinstance(raw_providers_cfg, dict):
                raw_providers_cfg = {}
            providers_cfg = raw_providers_cfg.get("providers") or {}
            providers = resolve_providers(project_config, providers_cfg)

            hierarchy = self._template_service().build_agent_hierarchy()
            role_names = [r["name"] for r in hierarchy.get("roles", [])]
            project_roles = project_config.get("roles") or []
            if isinstance(project_roles, list):
                for role in project_roles:
                    if role not in role_names:
                        role_names.append(role)

            # --- Pre-load configs once ---
            role_defaults, _ = _load_yaml_or_json(agent_meta_root / "config" / "role-defaults.yaml")
            if not isinstance(role_defaults, dict):
                role_defaults = {}
            roles_cfg = role_defaults.get("roles") or {}
            global_presets, _ = _load_yaml_or_json(agent_meta_root / "config" / "tier-presets.yaml")
            if not isinstance(global_presets, dict):
                global_presets = {}
            project_presets = project_config.get("tier-presets") or {}

            provider_names = sorted(providers, key=str.lower)
            rows: list[dict] = []
            for role in role_names:
                row: dict = {"name": role, "mappings": {}}
                meta_model = (roles_cfg.get(role) or {}).get("model", "")
                for provider in provider_names:
                    pc = providers_cfg.get(provider) or {}

                    # --- Inline resolve_model (single call per cell, no I/O) ---
                    model_id = ""
                    tier_or_id = ""
                    explicit = False

                    overrides = project_config.get("model-overrides") or {}
                    prov_override = overrides.get(provider, {}) if isinstance(overrides, dict) else {}
                    if isinstance(prov_override, dict) and role in prov_override:
                        tier_or_id = str(prov_override[role])
                        explicit = True
                    elif isinstance(overrides, dict) and role in overrides and not isinstance(overrides[role], dict):
                        if provider_has_capability(pc, "model-overrides-flat"):
                            tier_or_id = str(overrides[role])
                            explicit = True

                    if not tier_or_id:
                        tier_or_id = meta_model

                    if not explicit:
                        tier_overrides = project_config.get("tier-overrides") or {}
                        if role in tier_overrides:
                            tier_or_id = str(tier_overrides[role])

                    if tier_or_id and tier_or_id not in _KNOWN_TIERS:
                        model_id = _resolve_tier_to_model(tier_or_id, provider, pc)
                    else:
                        base_tier = tier_or_id
                        preset_name = project_config.get("tier-preset", "Normal") or "Normal"
                        se_focus = bool(project_config.get("se-focus", False))
                        if preset_name.endswith(" (SE)"):
                            se_focus = True
                            preset_name = preset_name.replace(" (SE)", "")
                        if se_focus and role.startswith("se-"):
                            base_tier = _upgrade_tier(base_tier, 1)

                        presets = project_presets.get(preset_name) if isinstance(project_presets, dict) and preset_name in project_presets else global_presets.get(preset_name) or {}
                        if isinstance(presets, dict) and "tiers" in presets:
                            prov_tiers = (presets.get("providers") or {}).get(provider, {}).get("tiers") or {}
                            direct = prov_tiers.get(base_tier) or presets["tiers"].get(base_tier, "")
                            if direct:
                                pto = project_config.get("provider-tier-overrides") or {}
                                if provider in pto and base_tier in pto[provider]:
                                    model_id = str(pto[provider][base_tier])
                                else:
                                    model_id = direct
                            else:
                                model_id = _resolve_tier_to_model(base_tier, provider, pc)
                        else:
                            preset_matrix = presets.get("mapping") or {}
                            mapped = preset_matrix.get(base_tier, base_tier)
                            pto = project_config.get("provider-tier-overrides") or {}
                            if provider in pto and mapped in pto[provider]:
                                model_id = str(pto[provider][mapped])
                            else:
                                model_id = _resolve_tier_to_model(mapped, provider, pc)

                    source = "explicit-override" if explicit else "role-default"
                    row["mappings"][provider] = {"model_id": model_id or "", "source": source}
                rows.append(row)

            return self._send_json({"providers": provider_names, "roles": rows})
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_MODEL_MAPPING")
            return self._send_json(body, status=status)

    # ------------------------------------------------------------------ #
    # Helpers                                                            #
    # ------------------------------------------------------------------ #

    def _serve_ui(self) -> None:
        ui_path = resolve_asset(self.root, "docs", "ui", "admin-ui.html")
        if not ui_path.exists():
            raise FileNotFoundError("docs/ui/admin-ui.html (UI bundle missing)")
        stat_result = ui_path.stat()
        data = _read_ui_bundle(str(ui_path), stat_result.st_mtime_ns, stat_result.st_size)
        self._send_bytes(data, "text/html; charset=utf-8")

    def _role_defaults_path(self) -> Path:
        """Resolve the path to ``role-defaults.yaml`` for either layout.

        Delegates to :meth:`ServiceContext.role_defaults_path` (issue #572) —
        the single resolver shared with the template/pipeline/reflection code.
        """
        return self._service_context().role_defaults_path()

    def _deep_merge(self, base: Any, override: Any) -> Any:
        """Recursively merge ``override`` into ``base``."""
        if isinstance(base, dict) and isinstance(override, dict):
            result = dict(base)
            for k, v in override.items():
                result[k] = self._deep_merge(result.get(k), v)
            return result
        return override

    def _assert_project_sections_writable(self, sections: Iterable[str]) -> None:
        """Reject writes to non-writable project.yaml sections (WP3 / #730).

        Single validation choke point shared by every project.yaml write path
        (partial section POST, full-document PUT and the fixed-section internal
        writers). Raises ``ValueError`` — mapped to HTTP 400 by ``do_PUT`` /
        ``do_POST`` — *before* any disk write, so a rejected request never
        leaves a partial write.
        """
        rejected = sorted({
            str(s) for s in sections
            if not isinstance(s, str) or s not in PROJECT_WRITABLE_SECTIONS
        })
        if rejected:
            raise ValueError("section not allowed: " + ", ".join(rejected))

    def _assert_project_update_writable(self, updates: Any, existing: Any) -> None:
        """Validate a full-document project.yaml update before mutating.

        ``PUT /api/config/project`` is used by the Admin UI for GET-then-PUT
        round trips, so read-only sections that are present and *unchanged*
        pass through. Any non-writable section whose incoming value would
        change the persisted value is rejected (WP3 / #730) — closing the
        deep-merge bypass while keeping legitimate full-document saves working.
        """
        if not isinstance(updates, dict):
            raise ValueError("expected a JSON object for project config")
        current = existing if isinstance(existing, dict) else {}
        changed_readonly = [
            section for section, value in updates.items()
            if section not in PROJECT_WRITABLE_SECTIONS
            and (section not in current or current[section] != value)
        ]
        self._assert_project_sections_writable(changed_readonly)

    def _validate_project_document(self, body: Any, existing: dict) -> None:
        """Validate a full-document ``project.yaml`` update before writing.

        Shared by the Admin UI (``PUT /api/config/project``) and the fleet
        ``put-config`` handler (AC-53). Raises ``ValueError`` on rejection;
        mutates nothing. Deliberately excludes the model-block guard
        (partial-section path only) and any removed-section check.
        """
        self._assert_project_update_writable(body, existing)
        if isinstance(body, dict):
            # Issue #1523 P0a: a full-document save must not persist a plugin
            # activation/profile the loader would reject on the next sync.
            self._validate_plugin_overlay_guards(body)
            # REV-R4: the project provider-options surface channel is
            # validated server-side before any disk write.
            if "provider-options" in body:
                self._validate_project_provider_options(body.get("provider-options"))
            # IC-01 (2a review fix): reject out-of-enum context-profile
            # values before the merge so a bad full-document save 400s
            # without persisting anything.
            self._guard_context_profile_write(
                "context-profile", body.get("context-profile"))
            self._guard_context_profile_write(
                "provider-overrides", body.get("provider-overrides"))
            # RF5: the full-document save must not smuggle in a
            # test-environments/environments combination that would abort
            # the next sync — check the merge result before writing.
            if "commit" in body:
                self._guard_commit_write(self._deep_merge(existing, body))
            if "test-environments" in body or "environments" in body:
                self._guard_test_environments_config(
                    self._deep_merge(existing, body))
            # OMR-14 (IC-10): a full-document save must not persist an IC-5
            # orchestrator model-routing conflict that would abort the next sync.
            if "orchestrator" in body:
                merged = self._deep_merge(existing, body)
                self._guard_orchestrator_model_routing_write(
                    "orchestrator", merged.get("orchestrator"), merged)
            # Routing write check runs before the schema check so invalid
            # values keep the resolver's routing.* error codes (IC-4).
            if any(section in body for section in self._ROUTING_WRITE_SECTIONS):
                self._guard_routing_overrides_write(
                    existing, self._deep_merge(existing, body))
            merged = self._deep_merge(existing, body)
            self._guard_routing_selection_removal(existing, merged)
            for section in self._PLUGIN_ROUTING_SECTIONS:
                if section in body:
                    self._guard_plugin_routing_write(
                        section, merged.get(section), existing)
            # Issue #1681: validate changed writable sections against the
            # project-config schema before any write.
            self._validate_project_document_schema(body, existing)
            if "quality-pipelines" in body:
                _assert_no_findings(self._pipeline_service().project_save_errors(
                    existing, self._deep_merge(existing, body)))

    def _validate_project_section_schema(self, section: str, data: Any) -> None:
        """Validate a project.yaml section payload against the JSON schema.

        Issue #1681: wrong-typed values (e.g. ``dod-preset: {x: 1}``) must be
        rejected with ``ValueError`` (HTTP 400) *before* any backup or disk
        write. Runtime-only sections absent from the schema get a root type
        check via :data:`_RUNTIME_SECTION_TYPES`. An explicit YAML ``null`` is
        the documented "unset" value (issue #741) and stays allowed.
        """
        # routing-overrides belongs to the resolver alone (grace values that
        # are already stored must stay saveable), see
        # _guard_routing_overrides_write.
        if data is None or section == "routing-overrides":
            return
        schema_path = resolve_asset(
            self.__class__.root, "config", "project-config.schema.json"
        )
        if not schema_path.exists():
            raise ValueError(
                "project-config schema unavailable: config/project-config.schema.json"
            )
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(
                "project-config schema unreadable: config/project-config.schema.json"
            ) from exc
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if not isinstance(properties, dict):
            raise ValueError(
                "project-config schema invalid: missing properties"
            )
        section_schema = properties.get(section)
        if not isinstance(section_schema, dict):
            runtime_types = _RUNTIME_SECTION_TYPES.get(section)
            if runtime_types is not None and not _schema_type_ok(data, runtime_types):
                raise ValueError(
                    f"invalid '{section}': expected "
                    + " or ".join(runtime_types)
                )
            return
        errors = _validate_schema_node(data, section_schema, schema, section)
        if errors:
            raise ValueError(
                f"invalid '{section}': " + "; ".join(errors)
            )

    def _validate_project_document_schema(
        self, body: dict, existing: dict
    ) -> None:
        """Validate merged writable sections of a full-document save (#1681).

        The persisted document is ``_deep_merge(existing, body)``, so nested
        partial updates (e.g. ``{"hooks": {"stop": {}}}`` while the existing
        file holds ``enabled: true``) must be checked after the merge, not as
        the raw body. Unchanged sections (including unchanged read-only ones)
        stay exempt so legacy files can still round-trip.
        """
        if not isinstance(body, dict):
            return
        for section, value in body.items():
            # quality-pipelines: check_pipeline_config() alone decides, it also
            # tolerates stored grace-period values in untouched pipelines.
            if section not in PROJECT_WRITABLE_SECTIONS or section == "quality-pipelines":
                continue
            merged_section = self._deep_merge(existing.get(section), value)
            if existing.get(section) == merged_section:
                continue
            self._validate_project_section_schema(section, merged_section)

    def _write_project_section(self) -> None:
        """Partial update of one top-level section of ``project.yaml``."""
        body = self._read_body()
        allow_lossy = False
        if isinstance(body, dict):
            # D14: consume the explicit lossy opt-in on a shallow copy so it is
            # never interpreted as (or persisted as) a section.
            from lib.yaml_roundtrip import ALLOW_LOSSY_KEY

            body = dict(body)
            allow_lossy = body.pop(ALLOW_LOSSY_KEY, False) is True
        if isinstance(body, dict) and "section" in body and "data" in body:
            section = body["section"]
            data = body["data"]
        elif isinstance(body, dict) and "key" in body and "value" in body:
            section = body["key"]
            data = body["value"]
        else:
            raise ValueError("expected JSON body with 'section' and 'data', or 'key' and 'value'")
        self._assert_project_sections_writable([section])
        if section == "quality-pipelines":
            options = self._save_options()
            options["allow_lossy"] = options["allow_lossy"] or allow_lossy
            return self._send_json(
                self._pipeline_service().write_project_pipelines(data, **options))
        self._reject_dry_run()
        if section == "provider-isolation":
            # ''/None = unset (enabled default). Never persist the empty string;
            # schema allows only "disabled" or an absent key (#1715).
            if data == "" or data is None:
                with self._locked_project_config() as manager:
                    existing = manager.read("project")
                    if not isinstance(existing, dict):
                        existing = {}
                    existing.pop("provider-isolation", None)
                    result = manager.write("project", existing, allow_lossy=allow_lossy)
                return self._send_json(result)
            if data != "disabled":
                raise ValueError(
                    "provider-isolation must be 'disabled' or empty (unset to enable default)")
        if section == "provider-options":
            # REV-R4: the Admin UI writes provider-options through this
            # partial-section route — validate its surface values before any
            # disk write so a bad value is rejected with HTTP 400 and leaves
            # the persisted file untouched.
            self._validate_project_provider_options(data)
        with self._locked_project_config() as manager:
            existing = manager.read("project")
            if not isinstance(existing, dict):
                existing = {}
            self._guard_model_block_write(section, data, existing)
            self._guard_orchestrator_model_routing_write(section, data, existing)
            self._guard_context_profile_write(section, data)
            self._guard_test_environments_write(section, data, existing)
            data = self._guard_release_checklist_write(section, data)
            self._guard_commit_write({section: data})
            if section in ("routing-overrides", "routing-extensions", "project-roles"):
                if data is not None and not isinstance(data, dict):
                    raise ValueError(f"{section}: expected a mapping")
                self._guard_routing_overrides_write(
                    existing, {**existing, section: data})
            self._guard_plugin_routing_write(section, data, existing)
            # Issue #1523 P0a: plugin activation/profile writes from the
            # partial-section route get the same loader contract.
            self._guard_plugin_overlay_write(section, data)
            # Issue #1186 (T18): validate the artifact-location matrix before
            # the disk write so a bad payload is rejected with HTTP 400
            # (ValueError) and leaves project.yaml byte-identical (AC-06).
            self._guard_artifact_locations_write(section, data)
            # SPEC-merge-policy-783 (IC-7): reject invalid merge-policy fields
            # in the ``git`` section before the disk write so project.yaml
            # stays byte-unchanged on HTTP 400.
            self._guard_merge_policy_write(section, data, existing)
            # Issue #1681: schema-validate the final candidate section before
            # any backup or disk write (runs after guards that normalize data).
            self._validate_project_section_schema(section, data)
            self._guard_routing_selection_removal(existing, {**existing, section: data})
            existing[section] = data
            result = manager.write("project", existing, allow_lossy=allow_lossy)
        return self._send_json(result)

    def _framework_plugin_ids(self) -> frozenset:
        """Plugin ids of the framework catalog, before any project overlay.

        SPEC-intent-routing-manifest IC-3: an overlay may give ``routing`` to its
        own plugins, never to a framework plugin. The id set must therefore come
        from the framework catalogue alone — never from a merged view.
        """
        root = self.__class__.root
        _ensure_scripts_on_path(root)
        from lib.plugins import load_plugin_catalog  # type: ignore[import]

        return frozenset(load_plugin_catalog(self._agent_meta_root()))

    def _guard_plugin_overlay_write(self, section: str, data: Any) -> None:
        """Reject an invalid ``plugins``/``plugins-profile`` section (HTTP 400)."""
        if section not in ("plugins", "plugins-profile", "plugin-catalog"):
            return
        root = self.__class__.root
        _ensure_scripts_on_path(root)
        from lib.io import SyncError  # type: ignore[import]
        from lib.plugin_lifecycle import (  # type: ignore[import]
            validate_activation_overlay,
            validate_catalog_overrides,
            validate_plugins_profile,
        )

        try:
            if section == "plugins":
                validate_activation_overlay({section: data})
            elif section == "plugins-profile":
                validate_plugins_profile({section: data})
            elif isinstance(data, dict):
                validate_catalog_overrides(
                    data.get("plugins", data), source="project.yaml: plugin-catalog",
                    framework_ids=self._framework_plugin_ids())
        except SyncError as exc:
            raise ValueError(str(exc)) from exc

    def _guard_commit_write(self, cfg: Any) -> None:
        """Reject an invalid ``commit`` block (HTTP 400) before any disk write."""
        from lib.commit_trailers import commit_violations  # noqa: PLC0415

        errors = commit_violations(cfg)
        if errors:
            raise ValueError("invalid 'commit': " + "; ".join(errors))

    def _guard_merge_policy_write(
        self, section: str, data: Any, existing: dict
    ) -> None:
        """Reject invalid merge-policy writes in the ``git`` section (HTTP 400).

        SPEC-merge-policy-783 (IC-7): reuses the IC-2/IC-6 rules from
        ``lib.merge_policy`` (``merge_policy_violations`` — same enum and
        ``INCOMPATIBLE`` constants, no second copy of the rules here) for the
        resulting ``git`` block. Additionally, every key under
        ``git.provider-overrides`` must name a provider declared in
        ``config/ai-providers.yaml`` (loaded via ``load_providers_config``; no
        provider-name literal in code). Raises ``ValueError`` (mapped to HTTP
        400 by ``do_PUT``/``do_POST``) before any disk write; other sections
        pass through untouched.
        """
        if section != "git":
            return
        _ensure_scripts_on_path(self.__class__.root)
        from lib.merge_policy import merge_policy_violations  # noqa: PLC0415
        from lib.providers import load_providers_config  # noqa: PLC0415

        errors = merge_policy_violations({**existing, "git": data})
        # IC-6 vs IC-7: top-level unknown keys under ``git`` (e.g.
        # ``git.auto_commit``) are a Consistency-ERROR owned by
        # ``check_merge_policy``, not a server write-gate. IC-7 lists only
        # unknown enum values, incompatible combinations and unknown provider
        # keys under ``git.provider-overrides.<p>.<key>`` as HTTP 400 paths.
        errors = [
            msg for msg in errors
            if not (
                msg.startswith("merge-policy.unknown-key: git.")
                and "." not in msg[len("merge-policy.unknown-key: git."):]
            )
        ]
        if not errors and isinstance(data, dict):
            overrides = data.get("provider-overrides")
            if isinstance(overrides, dict):
                known_providers = load_providers_config(
                    self._service_context().agent_meta_root()
                )
                unknown = sorted(
                    str(name) for name in overrides
                    if name not in known_providers
                )
                errors = [
                    f"merge-policy.unknown-key: git.provider-overrides.{name}"
                    for name in unknown
                ]
        if errors:
            raise ValueError("invalid 'git': " + "; ".join(errors))

    _ROUTING_WRITE_SECTIONS = (
        "routing-overrides", "routing-extensions", "project-roles",
    )
    _PLUGIN_ROUTING_SECTIONS = ("plugins", "plugin-catalog")

    def _guard_routing_selection_removal(self, existing: dict, candidate: dict) -> None:
        """Reject removing a used project selection (HTTP 409, AC-61/62).

        Only selections that exist solely in the project's ``routing-extensions``
        count as removed; dropping an extension block of a framework selection
        keeps that selection. Runs inside the project write lock before writing.
        """
        old_ext = _as_dict(existing.get("routing-extensions"))
        new_ext = _as_dict(candidate.get("routing-extensions"))
        old_names = {str(name) for name in _as_dict(old_ext.get("selections"))}
        new_names = {str(name) for name in _as_dict(new_ext.get("selections"))}
        gone = old_names - new_names
        if not gone:
            return
        _ensure_scripts_on_path(self.__class__.root)
        from lib.pipelines import load_quality_pipelines
        from lib.routing_source import load_routing_manifest

        try:
            manifest = load_routing_manifest(self._agent_meta_root())
        except Exception:  # noqa: BLE001 - reported by the routing resolver
            manifest = {}
        framework_names = set(_as_dict(manifest.get("selections")))
        removed = sorted(name for name in gone if name not in framework_names)
        if not removed:
            return
        framework = load_quality_pipelines(str(self._agent_meta_root()))
        _assert_unused({
            f"selection '{name}'": _project_selection_users(framework, candidate, name)
            for name in removed})

    def _guard_routing_overrides_write(self, existing: dict, candidate: dict) -> None:
        """Write check for the project routing sections, shared by both writers.

        Runs only when ``routing-overrides``, ``routing-extensions`` or
        ``project-roles`` changes. A resolver error rejects the save unless the
        stored state already has it and the value at its path is unchanged;
        then every ERROR of the ``admin`` collision surface (IC-9) that the new
        effective model adds is rejected. Raises ``ValueError`` (HTTP 400)
        before any disk write.
        """
        # repr(), not ==: True == 1 would hide a type change.
        changed = next(
            (section for section in self._ROUTING_WRITE_SECTIONS
             if repr(existing.get(section)) != repr(candidate.get(section))),
            None)
        if changed is None:
            return
        _ensure_scripts_on_path(self.__class__.root)
        from lib.config import _normalize_null_blocks, _normalize_routing_format
        from lib.io import SyncError  # type: ignore[import]
        from lib.routing_manifest import routing_write_errors

        states = []
        try:
            for state in (existing, candidate):
                config = copy.deepcopy(state)
                _normalize_null_blocks(config)
                _normalize_routing_format(config)
                active, model = self._routing_service()._resolve(config)
                states.append((config, routing_write_errors(model), model, active))
        except SyncError as exc:
            # A hand-edited value (e.g. orchestrator mode) fails the active set.
            raise ValueError(str(exc)) from exc
        (old, old_errors, old_model, old_active), (
            new, new_errors, new_model, new_active) = states

        def _value(config: Any, path: str) -> str:
            for key in path.split("."):
                config = config.get(key) if isinstance(config, dict) else None
            return repr(config)

        rejected = []
        for error in new_errors:
            path = error.split(": ", 3)[2]
            if error not in old_errors or _value(old, path) != _value(new, path):
                rejected.append(error)
        if rejected:
            raise ValueError(f"invalid '{changed}': " + "; ".join(rejected))

        from lib.consistency import routing_collisions
        root = self._service_context().agent_meta_root()
        stock = routing_collisions.framework_stock(root)
        known = set(_admin_collision_errors(root, old, old_model, old_active, stock))
        introduced = [message for message in _admin_collision_errors(
            root, new, new_model, new_active, stock) if message not in known]
        if introduced:
            pairs = sorted({hint["pair"] for hint in _project_collision_hints(
                root, new, new_model, new_active, stock) if hint["severity"] == "ERROR"})
            detail = "; ".join(introduced)
            if pairs:
                detail += " (" + ", ".join(pairs) + ")"
            raise ValueError(f"invalid '{changed}': {detail}")

    def _guard_artifact_locations_write(self, section: str, data: Any) -> None:
        """Reject an ``artifact-locations`` write that would break sync (HTTP 400).

        AC-06: apply the same structural + semantic validation as the sync-side
        validator (``lib.config._validate_artifact_locations``) using the T4
        resolver helpers, plus ``lib.io.safe_path`` for path containment. Every
        violation is raised as ``ValueError`` — mapped to HTTP 400 by
        ``do_PUT``/``do_POST`` — with the offending *field name* in the message,
        before any disk write. Other sections pass through untouched.

        Note: the plan sketches a single ``artifact_locations.validate_section``
        entry point; T4 ships the individual ``validate_*`` helpers instead, so
        this guard composes them here (the sync validator does the same). The
        mode/parent and SE-critical rules mirror config.py's private constants
        to keep the guard at least as strict as the sync path.
        """
        if section != "artifact-locations":
            return
        if not isinstance(data, dict):
            raise ValueError(
                "invalid 'artifact-locations': expected a mapping, "
                f"got {type(data).__name__}"
            )

        _ensure_scripts_on_path(self.__class__.root)
        from lib import artifact_locations as al  # noqa: PLC0415 - lazy lib import
        from lib.io import safe_path  # noqa: PLC0415 - lazy lib import

        existing = self.__class__.config_manager.read("project")
        if not isinstance(existing, dict):
            existing = {}
        config = dict(existing)
        config["artifact-locations"] = data

        errors: list[str] = []
        raw_classes = data.get("classes") or {}
        if not isinstance(raw_classes, dict):
            raise ValueError(
                "invalid 'artifact-locations.classes': expected a mapping, "
                f"got {type(raw_classes).__name__}"
            )
        classes = raw_classes

        # 1. Structural: reject unknown class keys, naming the offending field.
        for name in sorted(str(key) for key in classes):
            if name not in al.CLASS_REGISTRY:
                errors.append(
                    f"invalid 'artifact-locations.classes.{name}': unknown artifact class"
                )

        valid_names = [
            name for name in classes
            if name in al.CLASS_REGISTRY and isinstance(classes[name], dict)
        ]

        # 2. Structural: kind / naming / path / subdir via the T4 pure helpers.
        for name in valid_names:
            entry = classes[name]
            kind_value = entry.get("kind", ()) or ()
            values = [kind_value] if isinstance(kind_value, str) else kind_value
            for value in values:
                try:
                    al.validate_kind(value, name)
                except al.ArtifactLocationsError as exc:
                    errors.append(exc.message)

            naming = entry.get("naming")
            if naming:
                try:
                    al.validate_naming(naming, name)
                except al.ArtifactLocationsError as exc:
                    errors.append(exc.message)

            path = entry.get("path")
            if path:
                try:
                    al.validate_path(path, name)
                except al.ArtifactLocationsError as exc:
                    errors.append(exc.message)
                else:
                    # Additional containment layer (the resolver uses the same).
                    try:
                        safe_path(self.__class__.root, path)
                    except ValueError as exc:
                        errors.append(
                            f"invalid 'artifact-locations.classes.{name}.path': {exc}"
                        )

            subdir = entry.get("subdir")
            if subdir:
                try:
                    al.validate_subdir(subdir, name)
                except al.ArtifactLocationsError as exc:
                    errors.append(exc.message)

            parent = entry.get("fallback-parent")
            if parent is not None and parent not in al.CLASS_REGISTRY:
                errors.append(
                    f"invalid 'artifact-locations.classes.{name}.fallback-parent': "
                    f"unknown class '{parent}'"
                )

        # 3. Semantic: mode/parent, SE start-critical, preset, scratch alias.
        se_block = config.get("systems-engineering")
        cascade_active = (
            isinstance(se_block, dict) and bool(se_block.get("enabled"))
        ) or bool(config.get("SE_ENABLED"))
        mode_off_exempt = {"se-requirements", "se-decomposition"}
        frontmatter_sink = {"reviews"}
        for name in valid_names:
            if name in mode_off_exempt:
                continue
            entry = classes[name]
            mode = entry.get("mode")
            parent = entry.get("fallback-parent")
            has_sink = cascade_active and name in frontmatter_sink
            if mode == "off" and parent is None and not has_sink:
                errors.append(
                    f"invalid 'artifact-locations.classes.{name}.mode': 'off' "
                    "requires 'fallback-parent' or a frontmatter sink"
                )

        se_requirements = classes.get("se-requirements")
        if (
            cascade_active and isinstance(se_requirements, dict)
            and se_requirements.get("mode") == "off"
        ):
            errors.append(
                "invalid 'artifact-locations.classes.se-requirements.mode': the "
                "cascade cannot start without requirements — 'se-decomposition' "
                "is the allowed alternative"
            )

        preset_name = data.get("preset")
        if preset_name is not None:
            try:
                al.validate_preset(preset_name, al.load_presets(self.__class__.root))
            except al.ArtifactLocationsError as exc:
                errors.append(f"invalid 'artifact-locations.preset': {exc.message}")

        try:
            al.validate_scratch_sources(config, classes)
        except al.ArtifactLocationsError as exc:
            errors.append(exc.message)

        # 4. Semantic: legacy[]/unmanaged[] may not shadow an active class path.
        try:
            matrix = al.resolve_artifact_locations(config, self.__class__.root, None)
        except al.ArtifactLocationsError as exc:
            errors.append(exc.message)
            matrix = None
        if matrix is not None:
            active_paths = {r.path for r in matrix.classes.values() if r.path}
            for key in ("legacy", "unmanaged"):
                entries = data.get(key) or ()
                if not isinstance(entries, (list, tuple)):
                    continue
                for entry in entries:
                    if entry in active_paths:
                        errors.append(
                            f"invalid 'artifact-locations.{key}': '{entry}' "
                            "is also an active class path"
                        )

        if errors:
            # The resolver re-validates paths/scratch; collapse identical messages.
            unique_errors = list(dict.fromkeys(errors))
            raise ValueError(
                "invalid 'artifact-locations': " + "; ".join(unique_errors))

    def _guard_release_checklist_write(self, section: str, data: Any) -> Any:
        """Normalise/validate a ``release-checklist`` write before it is stored.

        Two YAML-1.1 footguns and one hard config error are handled here so an
        Admin-UI save gets the same guarantee as a hand-edited ``project.yaml``:

        1. ``mode: false`` (an unquoted ``off`` parsed as a boolean) is
           normalised to the string ``"off"`` — the safe side, identical to the
           sync-side normalizer.
        2. ``mode: true`` (an unquoted ``on``) is genuine user intent that the
           validator cannot resolve; it is rejected with the "quote the value"
           hint instead of being silently downgraded.
        3. Every payload that would abort the next ``sync.py`` run is rejected
           with ``ValueError`` (mapped to HTTP 400) *before* any disk write.

        The caller's payload is never mutated: the guard works on a deep copy
        and returns the normalised copy. Other sections pass through
        unchanged.
        """
        if section != "release-checklist":
            return data

        from lib.release_checklist import (  # noqa: PLC0415 - lazy lib import
            collect_release_checklist_errors,
            normalize_release_checklist_mode,
        )

        payload = copy.deepcopy(data)
        wrapper = {"release-checklist": payload}
        normalize_release_checklist_mode(wrapper)
        errors = collect_release_checklist_errors(wrapper)
        if errors:
            raise ValueError(
                "invalid 'release-checklist': " + "; ".join(errors)
            )
        return wrapper["release-checklist"]

    def _guard_model_block_write(self, section: str, data: Any, existing: dict) -> None:
        """Reject section writes that would break the next ``sync.py`` run.

        Guards the two mutually exclusive per-provider model blocks
        (``MODEL_EXCLUSIVE_BLOCKS``):

        1. Exclusivity: a write whose resulting block would leave a provider
           truthy-set in BOTH ``model-override-all`` AND
           ``model-inherit-main-chat`` is rejected with ``ValueError``
           (mapped to HTTP 400 by :meth:`do_POST`). resolve_model() returns
           on a truthy override-all entry before inheritance is ever
           consulted, so a both-set provider is a config bug — sync-side it
           aborts with SystemExit(1) (lib/config.py::
           _validate_model_inheritance); here the write itself fails so the
           Admin UI gets the same guarantee as direct YAML edits.
        2. Typing: every ``model-inherit-main-chat`` provider entry must be
           a bool (schema: additionalProperties.type=boolean); non-bool
           values are silently ignored by resolve_model() and hard-fail the
           next sync.

        ``false`` counts as unset; different providers never conflict.
        """
        if section not in MODEL_EXCLUSIVE_BLOCKS:
            return

        if section == "model-inherit-main-chat":
            if not isinstance(data, dict):
                raise ValueError(
                    "invalid 'model-inherit-main-chat': expected a mapping "
                    f"of provider -> true/false, got {type(data).__name__}"
                )
            non_bool = sorted(str(k) for k, v in data.items() if not isinstance(v, bool))
            if non_bool:
                raise ValueError(
                    "invalid 'model-inherit-main-chat' entries (every "
                    f"provider entry must be true/false): {', '.join(non_bool)}"
                )

        other = _other_model_block(section)
        conflicts = find_model_block_conflicts(data, existing.get(other))
        if conflicts:
            quoted = ", ".join(f"'{p}'" for p in sorted(conflicts))
            raise ValueError(
                f"conflicting model configuration for provider(s): {quoted} — "
                f"'{section}' and '{other}' are mutually exclusive per "
                "provider. Clear the conflicting "
                f"'{other}' or '{section}' entry for each listed provider first."
            )

    def _guard_orchestrator_model_routing_write(
        self, section: str, data: Any, existing: dict
    ) -> None:
        """Reject invalid orchestrator routing/delegation config before writes.

        The single load-time owners of the IC-3/IC-5 ERROR codes are
        ``lib.config._validate_model_routing``, ``lib.config._validate_delegation``
        and ``lib.config._validate_max_parallel_agents`` (they abort a sync
        with ``sys.exit(1)``). The admin write paths must give the Admin UI the
        same guarantee *before* persisting, so this guard builds the candidate
        project config and runs those exact validators, translating their
        ``SystemExit`` into ``ValueError`` (mapped to HTTP 400 by
        :meth:`do_POST` / :meth:`do_PUT`) with the captured error text. No rule
        is duplicated here, so the error codes cannot drift from the sync path
        (this includes D10 ``local-delegation.runtime-instructions-invalid`` and
        D11 ``delegation.spawn-limits.*`` / ``max-parallel-agents.invalid``;
        explicit ``null`` values — including top-level ``max-parallel-agents:
        null`` on an un-normalized candidate — are accepted because the
        validators treat ``None`` defensively as absent/unset).

        Effective for:

        * partial ``orchestrator`` section writes (``data`` replaces the
          section),
        * ``orchestrator.provider-overrides`` writes (``section ==
          "provider-overrides"`` replaces that nested block),
        * full-document saves (:meth:`_validate_project_document` passes the
          merged result).

        A missing/non-mapping orchestrator block is left to the schema paths.
        """
        if section not in ("orchestrator", "provider-overrides"):
            return
        base = copy.deepcopy(existing) if isinstance(existing, dict) else {}
        if section == "orchestrator":
            base["orchestrator"] = copy.deepcopy(data)
        else:
            if not isinstance(data, dict):
                return
            orchestrator = base.get("orchestrator")
            orchestrator = (
                copy.deepcopy(orchestrator)
                if isinstance(orchestrator, dict) else {}
            )
            orchestrator["provider-overrides"] = copy.deepcopy(data)
            base["orchestrator"] = orchestrator
        if not isinstance(base.get("orchestrator"), dict):
            return

        _ensure_scripts_on_path(self.__class__.root)
        import contextlib
        import io

        from lib.config import (
            _resolve_active_set,
            _validate_delegation,
            _validate_max_parallel_agents,
            _validate_model_routing,
        )
        from lib.io import SyncError  # type: ignore[import]
        from lib.providers import load_providers_config

        context = self._service_context()
        root = context.agent_meta_root()
        provider_config = load_providers_config(root, base)
        active_set = _resolve_active_set(None, base, root, context.root)
        config_path = Path("project.yaml")

        def _run_validator(validator, fallback, *args) -> str | None:
            captured = io.StringIO()
            try:
                with contextlib.redirect_stderr(captured):
                    validator(*args)
            except SystemExit:
                detail = captured.getvalue().strip()
                detail = detail.replace("ERROR: project.yaml: ", "")
                return detail or fallback
            except SyncError as exc:
                # Catchable validation channel (e.g. max-parallel-agents.invalid):
                # the validator raises SyncError instead of a deep SystemExit and
                # prints no ERROR line, so use the exception text directly. The
                # caller raises ValueError -> HTTP 400 (PR #1774 cluster D).
                return str(exc).strip() or fallback
            return None

        details = [
            detail
            for detail in (
                _run_validator(
                    _validate_model_routing,
                    "model routing conflict",
                    base, config_path, provider_config, active_set,
                ),
                _run_validator(
                    _validate_delegation,
                    "delegation invalid",
                    base, config_path,
                ),
                _run_validator(
                    _validate_max_parallel_agents,
                    "max-parallel-agents invalid",
                    base, config_path,
                ),
            )
            if detail
        ]
        if details:
            raise ValueError(
                "invalid 'orchestrator': " + "\n".join(details)
            )

    def _guard_context_profile_write(self, section: str, data: Any) -> None:
        """Reject context-profile writes that would abort the next sync.

        IC-01: ``context-profile`` (top level) and
        ``provider-overrides.<P>.context-profile`` accept only ``full`` or
        ``compact``. An out-of-enum value is a hard config error — the next
        sync aborts as ``context-profile.invalid`` — so the write itself fails
        with ``ValueError`` (mapped to HTTP 400 by :meth:`do_POST` /
        :meth:`do_PUT`) *before* any disk write, giving the Admin UI the same
        guarantee as direct YAML edits. ``null``/missing counts as unset
        (inherit, issue #741). Non-dict ``provider-overrides`` payloads are
        left to the schema-adjacent paths.
        """
        if section == "context-profile":
            pairs = [("context-profile", data)]
        elif section == "provider-overrides" and isinstance(data, dict):
            pairs = [
                (f"provider-overrides.{provider}.context-profile",
                 entry.get("context-profile"))
                for provider, entry in sorted(data.items(), key=lambda kv: str(kv[0]))
                if isinstance(entry, dict)
            ]
        else:
            return
        _ensure_scripts_on_path(self.__class__.root)
        from lib.context_profile import VALID_PROFILES  # type: ignore[import]

        invalid = [
            f"{location}: {value!r}" for location, value in pairs
            if value is not None and value not in VALID_PROFILES
        ]
        if invalid:
            raise ValueError(
                "context-profile.invalid: " + ", ".join(invalid)
                + f" (allowed: {', '.join(VALID_PROFILES)})")

    def _guard_test_environments_config(self, candidate: dict) -> None:
        """Reject a config that would break the next ``sync.py`` run (RF5).

        ``test-environments`` is a hard config error on the sync side (see
        ``lib.test_environments.validate_test_environments``). The Admin API
        runs the same check *before* any disk write so a bad payload yields
        HTTP 400 instead of being persisted and aborting the next sync.
        ``None``/``{}`` count as "unconfigured" and pass. The shared entry
        point is ``collect_test_environment_errors`` — the guard deliberately
        reuses it rather than duplicating rules.
        """
        _ensure_scripts_on_path(self.__class__.root)
        from lib.test_environments import (  # noqa: PLC0415 - lazy lib import
            collect_test_environment_errors,
        )

        errors = collect_test_environment_errors(candidate)
        if errors:
            raise ValueError(
                "invalid test-environments config: " + "; ".join(errors)
            )

    def _guard_test_environments_write(
        self, section: str, data: Any, existing: dict
    ) -> None:
        """Validate ``test-environments``/``environments`` partial writes (RF5).

        Writes to either section are checked against the *resulting* document,
        not just the payload: deleting an ``environments`` entry that a
        surviving ``test-environments.token-env`` still references must fail
        with HTTP 400, and a ``test-environments: null`` write (delete the
        section) must pass as "unconfigured". Every other section passes
        through untouched, so a pre-existing invalid block cannot block
        unrelated writes.
        """
        if section not in ("test-environments", "environments"):
            return
        if section == "environments" and isinstance(data, dict):
            _ensure_scripts_on_path(self.__class__.root)
            from lib.env import _is_valid_env_name  # noqa: PLC0415
            old = existing.get("environments")
            old = old if isinstance(old, dict) else {}
            bad = [str(k) for k in data if k not in old and not _is_valid_env_name(k)]
            if bad:
                raise ValueError(
                    "invalid environment variable name(s) (letters, digits, "
                    "underscore; must not start with a digit): " + ", ".join(bad)
                )
        self._guard_test_environments_config({**existing, section: data})

    def _validate_plugin_overlay_overrides(self, overrides: dict) -> None:
        """Reject a project plugin-catalog write that carries installer fields.

        Issue #1523 P0a: ``lifecycle``/``install``/``init``/``update``/
        ``uninstall`` are framework-only. Without this guard the Admin UI could
        persist exactly the override the loader rejects, turning the next sync
        into a hard failure (and, once provisioning exists, a code-execution
        surface).
        """
        root = self.__class__.root
        _ensure_scripts_on_path(root)
        from lib.io import SyncError  # type: ignore[import]
        from lib.plugin_lifecycle import validate_catalog_overrides  # type: ignore[import]

        try:
            validate_catalog_overrides(
                overrides, source="project-plugin-catalog",
                framework_ids=self._framework_plugin_ids())
        except SyncError as exc:
            raise ValueError(str(exc)) from exc
        self._guard_plugin_routing_overlay(overrides)

    def _guard_plugin_routing_overlay(self, overrides: dict) -> None:
        """Reject a project plugin-catalog file write with invalid routing (IC-6)."""
        stored = self.__class__.config_manager.read("project")
        stored = stored if isinstance(stored, dict) else {}
        self._reject_new_routing_errors(
            "plugin-catalog", stored,
            {**stored, "plugin-catalog": {"plugins": overrides}})

    def _guard_plugin_routing_write(self, section: str, data: Any, existing: dict) -> None:
        """Validate plugin routing fragments on a plugins/plugin-catalog write."""
        if section not in self._PLUGIN_ROUTING_SECTIONS:
            return
        stored = existing if isinstance(existing, dict) else {}
        self._reject_new_routing_errors(section, stored, {**stored, section: data})

    def _reject_new_routing_errors(self, section: str, stored: dict, candidate: dict) -> None:
        """Reject a plugin overlay write that introduces resolver errors (IC-6).

        Without a framework role registry there is nothing to resolve against
        (the missing framework data is reported by the resolver elsewhere).
        """
        meta_root = self._agent_meta_root()
        if not (Path(meta_root) / "config" / "routing" / "manifest.yaml").is_file():
            return
        _ensure_scripts_on_path(self.__class__.root)
        from lib.io import SyncError  # type: ignore[import]
        from lib.role_config import load_roles_config  # type: ignore[import]
        from lib.routing_manifest import routing_write_errors  # type: ignore[import]

        try:
            roles = load_roles_config(meta_root).get("roles") or {}
        except Exception:  # noqa: BLE001 - no framework data to validate against
            return
        if not isinstance(roles, dict) or not roles:
            return
        service = self._routing_service()
        try:
            _active, baseline = service._resolve(stored)
            _active, model = service._resolve(candidate)
        except SyncError as exc:
            raise ValueError(str(exc)) from exc
        known = set(routing_write_errors(baseline))
        introduced = [error for error in routing_write_errors(model) if error not in known]
        if introduced:
            raise ValueError(f"invalid '{section}': " + "; ".join(introduced))

    def _validate_plugin_overlay_guards(self, body: dict) -> None:
        """Reject a project.yaml write with an invalid plugin profile/overlay.

        Same rules as :func:`lib.plugin_lifecycle` on the sync path — one
        source of truth, so the Admin UI cannot write what the loader rejects.
        """
        root = self.__class__.root
        _ensure_scripts_on_path(root)
        from lib.io import SyncError  # type: ignore[import]
        from lib.plugin_lifecycle import (  # type: ignore[import]
            validate_activation_overlay,
            validate_catalog_overrides,
            validate_plugins_profile,
        )

        inline = body.get("plugin-catalog")
        try:
            validate_plugins_profile(body)
            validate_activation_overlay(body)
            if isinstance(inline, dict):
                validate_catalog_overrides(
                    inline.get("plugins", inline),
                    source="project.yaml: plugin-catalog",
                    framework_ids=self._framework_plugin_ids(),
                )
        except SyncError as exc:
            raise ValueError(str(exc)) from exc

    def _validate_permitted_injections_overrides(self, overrides: dict) -> None:
        """Reject a plugin-override write whose ``permitted-injections`` would
        break the next ``sync.py`` run (schema-invalid kind/name/path combo).

        Without this, a bad edit in the Admin UI (e.g. switching an entry's
        ``kind`` without migrating ``name``/``path``) silently persists to the
        plugin-catalog file and only surfaces as a hard ``SyncError`` the next
        time anything calls ``load_external_tools_registry`` — which is most
        sync operations, not just this panel.
        """
        root = self.__class__.root
        _ensure_scripts_on_path(root)
        from lib.external_tools import (
            _validate_permitted_injections,  # type: ignore[import]
        )
        from lib.io import SyncError  # type: ignore[import]

        for tool_name, override in overrides.items():
            if not isinstance(override, dict) or "permitted-injections" not in override:
                continue
            try:
                _validate_permitted_injections(tool_name, override["permitted-injections"])
            except SyncError as exc:
                raise ValueError(str(exc)) from exc

    def _audit_paths(self) -> list[Path]:
        """Return the set of config/agent files to audit."""
        paths = []
        root = self.__class__.root
        for rel in list(SUPER_ADMIN_FILES.values()) + list(PROJECT_FILES.values()):
            p = root / rel
            if p.exists():
                paths.append(p)
        return paths

    def _ensure_lib_on_path(self) -> None:
        """Ensure ``scripts/lib`` is on ``sys.path`` for imports."""
        lib = self.__class__.root / "scripts" / "lib"
        if str(lib) not in sys.path:
            sys.path.insert(0, str(lib))

    def _get_help_docs(self) -> dict:
        """Parse admin-ui-reference.md and return help-id mapping."""
        ref_path = self.__class__.root / "docs" / "api" / "admin-ui-reference.md"
        if not ref_path.exists():
            return {}

        return _parse_help_docs(ref_path.read_text(encoding="utf-8"))

    def _send_template(self, role: str) -> None:
        """Send a generated agent template as plain text."""
        path = self._template_service().template_path(role)
        if not path.exists():
            raise FileNotFoundError(f"agent template not found: {role}")
        return self._send_bytes(path.read_bytes(), "text/markdown; charset=utf-8")

    def _write_template(self, role: str) -> None:
        """Write an agent template back to disk.

        HTTP glue only — validation and the atomic write live in
        :meth:`TemplateService.write_template` (issue #572).
        """
        body = self._read_body()
        return self._send_json(self._template_service().write_template(role, body))

    def _stream_events(self) -> None:
        """SSE endpoint that streams configuration change events.

        Token-gated like every other ``/api/*`` route — ``Authorization:
        Bearer`` only, no query parameter (audit #1593, decision 2). The admin
        UI reads this stream through ``fetch`` so it can send that header.
        """
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        watcher = self.__class__.config_watcher
        event_queue = watcher.subscribe()
        try:
            while True:
                try:
                    event = event_queue.get(timeout=SSE_HEARTBEAT_SECONDS)
                except queue.Empty:
                    self.wfile.write(b"data: heartbeat\n\n")
                    self.wfile.flush()
                    continue
                if event is None:
                    self.wfile.write(b"data: heartbeat\n\n")
                else:
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            # Client disconnected — end the stream quietly.
            pass
        finally:
            watcher.unsubscribe(event_queue)

    def _get_submodule_protection_status(self) -> dict:
        """Return Submodule Protection status (Framework Default vs Project Override)."""
        root = self.__class__.root
        project_config = self.__class__.config_manager.read("project")

        override_text = None
        is_override = False

        if isinstance(project_config, dict):
            sp_cfg = project_config.get("submodule-protection") or project_config.get("submodule_protection")
            if sp_cfg is not None:
                is_override = True
                if isinstance(sp_cfg, str):
                    override_text = sp_cfg
                elif isinstance(sp_cfg, dict):
                    override_text = sp_cfg.get("text") or sp_cfg.get("content") or json.dumps(sp_cfg, indent=2)
            else:
                rules_cfg = project_config.get("rules", {})
                if isinstance(rules_cfg, dict) and "submodule-protection" in rules_cfg:
                    is_override = True
                    override_text = str(rules_cfg["submodule-protection"])

        if not is_override:
            proj_rule_paths = [
                root / ".claude" / "rules" / "submodule-protection.md",
                root / "rules" / "3-project" / "submodule-protection.md",
                root / ".meta-config" / "submodule-protection.md",
            ]
            for p in proj_rule_paths:
                if p.exists():
                    is_override = True
                    override_text = p.read_text(encoding="utf-8")
                    break

        default_template = resolve_asset(root, "templates", "submodule-protection.template.md")
        default_rule = resolve_asset(root, "rules", "1-generic", "submodule-protection.md")

        default_text = ""
        if default_template.exists():
            default_text = default_template.read_text(encoding="utf-8")
        elif default_rule.exists():
            default_text = default_rule.read_text(encoding="utf-8")

        status_type = "Project Override" if is_override else "Framework Default"
        text = override_text if (is_override and override_text) else default_text

        return {
            "status": status_type,
            "is_override": is_override,
            "text": text,
            "default_text": default_text
        }

    def _read_environments(self) -> dict:
        """Return the environments: section from project.yaml."""
        project_config = self.__class__.config_manager.read("project")
        if not isinstance(project_config, dict):
            return {}
        envs = project_config.get("environments", {})
        return envs if isinstance(envs, dict) else {}

    def _read_env_scripts(self) -> dict:
        """Return the generated env script contents."""
        root = self.__class__.root
        scripts = {}
        for script_file in (".meta-config/env.ps1", ".meta-config/env.sh",
                             ".meta-config/env.unset.ps1", ".meta-config/env.unset.sh"):
            p = root / script_file
            if p.exists():
                scripts[script_file] = p.read_text(encoding="utf-8")
            else:
                scripts[script_file] = None
        return scripts

    def _delete_environment(self, name: str) -> dict:
        """Remove a single env var from the environments section of project.yaml."""
        self._assert_project_sections_writable(("environments",))
        with self._locked_project_config() as manager:
            project_config = manager.read("project")
            if not isinstance(project_config, dict):
                # A missing/unreadable project.yaml is a server-side state problem:
                # raising maps it to HTTP 500 (do_DELETE). Returning an ``error``
                # body here answered 200 and made clients treat the delete as done.
                raise _ProjectConfigMissingError("project config not found")
            envs = project_config.get("environments", {})
            if not isinstance(envs, dict) or name not in envs:
                raise FileNotFoundError(f"environment variable '{name}' not found")
            del envs[name]
            project_config["environments"] = envs
            # Deleting an env var that a surviving ``test-environments.token-env``
            # still references would persist a broken reference and abort the next
            # sync (issue #1089). Validate the resulting document before the write
            # so the request fails with HTTP 400 and the file stays untouched.
            self._guard_test_environments_config(project_config)
            result = manager.write("project", project_config)
        return {"ok": True, "deleted": name, "result": result}

    def _handle_deactivate_providers(self) -> None:
        """Deactivate providers: zip and remove their directories.

        HTTP glue only — the work lives in
        :meth:`AuditService.deactivate_providers` (issue #572).
        """
        body = self._read_body() or {}
        if not isinstance(body, dict):
            raise ValueError("expected JSON body object")
        try:
            providers = _provider_selection(body)
            return self._send_json(self._audit_service().deactivate_providers(providers))
        except _UnknownProviderError as exc:
            # S27: unknown / traversal / wrong-case names and a non-array
            # ``providers`` field are a client error and leave the project
            # untouched — never a 500 and never a partial run.
            return self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_DEACTIVATE_PROVIDERS")
            return self._send_json(body, status=status)

    def _handle_activate_providers(self) -> None:
        """Activate providers: restore from backup zips.

        HTTP glue only — the work lives in
        :meth:`AuditService.activate_providers` (issue #572).
        """
        body = self._read_body() or {}
        if not isinstance(body, dict):
            raise ValueError("expected JSON body object")
        try:
            providers = _provider_selection(body)
            # Reactivation restores project.yaml from the deactivation archive.
            with _PROJECT_CONFIG_WRITE_LOCK:
                result = self._audit_service().activate_providers(providers)
            return self._send_json(result)
        except _UnknownProviderError as exc:
            # S27: see _handle_deactivate_providers.
            return self._send_json({"error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_ACTIVATE_PROVIDERS")
            return self._send_json(body, status=status)

    # ------------------------------------------------------------------ #
    # Backup handlers                                                    #
    # ------------------------------------------------------------------ #

    def _handle_get_backups(self) -> None:
        root = self.__class__.root
        try:
            _ensure_scripts_on_path(root)
            from lib.backup import list_backups  # type: ignore[import]
            from lib.providers import load_providers_config  # type: ignore[import]

            project_config = self.__class__.config_manager.read("project")
            provider_config = load_providers_config(root)
            return self._send_json(list_backups(root, project_config, provider_config))
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_BACKUPS")
            return self._send_json(body, status=status)

    def _handle_create_backup(self) -> None:
        root = self.__class__.root
        body = self._read_body() or {}
        providers = body.get("providers", None)
        label = body.get("label", None)

        try:
            _ensure_scripts_on_path(root)
            from lib.backup import create_backup  # type: ignore[import]
            from lib.log import SyncLog  # type: ignore[import]
            from lib.providers import load_providers_config  # type: ignore[import]

            project_config = self.__class__.config_manager.read("project")
            provider_config = load_providers_config(root)

            log = SyncLog()
            result = create_backup(
                root, providers, provider_config, project_config, log,
                label=label, source_version=self.__class__.version
            )
            return self._send_json(result)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_CREATE_BACKUP")
            return self._send_json(body, status=status)

    def _handle_restore_backup(self) -> None:
        root = self.__class__.root
        body = self._read_body() or {}
        archive_name = body.get("archive_name")
        if not archive_name:
            return self._send_json({"error": "archive_name is required"}, status=400)
        if not _is_bare_backup_name(archive_name):
            return self._send_json(
                {"error": "bad_request", "detail": "invalid archive name"}, status=400
            )

        providers = body.get("providers", None)
        force = body.get("force", False)

        try:
            _ensure_scripts_on_path(root)
            from lib.backup import restore_backup  # type: ignore[import]
            from lib.log import SyncLog  # type: ignore[import]
            from lib.providers import load_providers_config  # type: ignore[import]

            provider_config = load_providers_config(root)

            log = SyncLog()
            # Restore replaces project.yaml: read and write under one lock, so a parallel save cannot change backup.dir in between.
            with _PROJECT_CONFIG_WRITE_LOCK:
                project_config = self.__class__.config_manager.read("project")
                result = restore_backup(
                    root, archive_name, provider_config, project_config, log,
                    providers=providers, force=force
                )
            return self._send_json(result)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_RESTORE_BACKUP")
            return self._send_json(body, status=status)

    def _handle_delete_backup(self, archive_name: str) -> None:
        root = self.__class__.root
        if not archive_name:
            return self._send_json({"error": "archive_name is required"}, status=400)
        if not _is_bare_backup_name(archive_name):
            return self._send_json(
                {"error": "bad_request", "detail": "invalid archive name"}, status=400
            )

        try:
            _ensure_scripts_on_path(root)
            from lib.backup import delete_backup  # type: ignore[import]
            from lib.log import SyncLog  # type: ignore[import]

            project_config = self.__class__.config_manager.read("project")

            log = SyncLog()
            result = delete_backup(root, archive_name, project_config, log)
            return self._send_json(result)
        except Exception as exc:  # noqa: BLE001
            status, body = self._handle_error(exc, "ERR_DELETE_BACKUP")
            return self._send_json(body, status=status)

class _DaemonThreadingHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server that marks request threads as daemons.

    Prevents long-lived SSE connections from blocking process shutdown after
    Ctrl+C — the daemon threads die automatically when the main thread exits.
    """

    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        """Suppress tracebacks for routine client disconnects.

        Browsers routinely open speculative/keep-alive connections and abort
        them mid-read (tab close, navigation, SSE stream torn down) — that
        surfaces here as ConnectionAbortedError/ConnectionResetError/
        BrokenPipeError/TimeoutError raised while socketserver is still
        reading the request line, before a request handler even runs. That
        is expected traffic noise, not a server bug; printing a full
        traceback for every one of them (the default handle_error behavior)
        drowns out real errors. Anything else still gets the normal
        traceback so actual bugs stay visible.
        """
        exc_type = sys.exc_info()[0]
        if exc_type is not None and issubclass(
            exc_type, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, TimeoutError)
        ):
            return
        super().handle_error(request, client_address)


def _local_ips() -> tuple[str, ...]:
    """Best-effort list of non-loopback local IPv4 addresses (stdlib only)."""
    try:
        return tuple(sorted({
            addr for addr in socket.gethostbyname_ex(socket.gethostname())[2]
            if not addr.startswith("127.")
        }))
    except OSError:
        return ()


def _reachable_urls(bind_host: str, port: int, local_ips: tuple[str, ...]) -> list[str]:
    """URLs a browser can actually open for *bind_host* (issue #896).

    A wildcard bind names no reachable address, so it expands to one URL per
    discovered local IP plus loopback. A concrete bind yields exactly one URL.

    Token-free by construction: nothing appends a ``?token=`` parameter to
    these URLs any more (audit #1593) — the operator supplies the token itself.
    """
    if bind_host in WILDCARD_HOSTS:
        urls = [f"http://{ip}:{port}/" for ip in local_ips]
        urls.append(f"http://127.0.0.1:{port}/")
        return list(dict.fromkeys(urls))
    return [f"http://{bind_host}:{port}/"]


def _network_banner(urls: list[str], port: int) -> list[str]:
    """Startup banner lines for network mode (printed by the parent only).

    The token is deliberately absent: no token-bearing deep links and no
    ``Token:`` line (audit #1593). A printed token ends up in shell history,
    terminal scrollback and support logs. The operator supplies the token at
    start and enters it in the UI login overlay; the server only compares it
    in memory. Printed here: reachable URLs, a firewall rule hint and an
    explicit security warning.
    """
    lines = ["  * Reachable URLs (network mode):"]
    for url in urls:
        lines.append(f"    {url}")
    lines.append(
        f"  ! Allow inbound TCP {port} only from trusted networks "
        f"(host firewall / security group)."
    )
    lines.append(
        "  ! Network mode: this Admin UI is reachable from other machines. "
        "Treat the token like a password; use TLS / a reverse proxy and "
        "restrict exposure with --allowed-hosts."
    )
    lines.append(
        "  ! The admin token is never printed and never persisted by the "
        "server — enter it in the UI login overlay (server-side it lives in "
        "process memory only, #1593)."
    )
    lines.append(
        f"  i  Alternative: stay in local mode and tunnel: "
        f"ssh -L {port}:127.0.0.1:{port} user@host"
    )
    return lines


def _is_network_start(args: argparse.Namespace) -> bool:
    """Whether this start exposes the Admin UI beyond loopback (audit #1593).

    ``--mode`` is not the only way to reach the network: ``--host 0.0.0.0``
    (or any non-loopback address) plus an explicit ``--admin-token`` is a
    valid reachable start without ``--mode network``. Keying the banner on the
    mode alone silently degraded that case to the plain local URL line, so the
    bind host is the fallback signal.
    """
    if getattr(args, "mode", None) == "network":
        return True
    host = getattr(args, "host", None)
    return bool(host) and host not in LOOPBACK_HOSTS


def _print_start_urls(host: str, port: int, *, network: bool = False) -> None:
    """Print the plain (token-free) start URL(s) for *host*: *port*.

    ``network=True`` prints the full reachable-URL/firewall/security banner;
    everything else keeps the historic single local URL line.
    """
    if network:
        urls = _reachable_urls(host, port, _local_ips())
        for line in _network_banner(urls, port):
            print(line)
        return
    print(f"  i  URL:  http://{host}:{port}")


def _maybe_create_fleet_client(root: Path) -> Any:
    """Return a fleet client, or ``None`` when Fleet stays disabled (IC-5).

    The token comes from ``fleet.token-file`` only (0600) and leaves the process
    as an ``Authorization`` header; the environment and the URL carry none.
    """
    # Scrub only, never trust: the legacy env token is removed from this process
    # first so no child process inherits it (AC-47); its value is not read (A4).
    if os.environ.pop("AGENT_META_FLEET_TOKEN", None) is not None:
        print("  !  Fleet: AGENT_META_FLEET_TOKEN is deprecated and ignored; "
              "configure fleet.token-file instead", file=sys.stderr)
    try:
        _ensure_scripts_on_path(root)
        from lib import fleet_client  # type: ignore[import]
    except ImportError as exc:
        print(f"  !  Fleet: disabled, lib.fleet_client unavailable ({exc})", file=sys.stderr)
        return None
    settings = None
    try:
        settings = fleet_client.load_fleet_settings(root)
    except fleet_client.FleetConfigError as exc:
        print(f"  !  Fleet: disabled, invalid fleet config ({exc.code})", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001 - Fleet must never stop the server
        print(f"  !  Fleet: disabled, {type(exc).__name__}: {exc}", file=sys.stderr)
    return (
        fleet_client.FleetClient(
            root, settings, write_handlers=_fleet_write_handlers()
        )
        if settings is not None
        else None
    )


def _fleet_start_banner(fleet_client: Any) -> tuple[str, bool]:
    """Start-banner line for a configured client as ``(line, to_stderr)`` (IC-5).

    ``enabled`` is claimed only when a usable token is readable now; a missing,
    empty or non-``0600`` token file is reported as inert on stderr with its
    ``token_missing``/``insecure_token_file`` code, because the client then
    sends nothing (fail closed) even though it is configured.
    """
    state = fleet_client.token_state()
    if state == "ok":
        return f"  i  Fleet:   enabled ({fleet_client.settings.url})", False
    return (f"  !  Fleet:   inert — no readable token at "
            f"{fleet_client.settings.token_file} ({state}); "
            f"it activates when the file is fixed", True)


def _fleet_trigger_sync_handler(args: Mapping[str, Any]) -> dict:
    """Run ``sync.py`` for a fleet ``trigger-sync`` write command (IC-14).

    Invoked by the fleet write worker only after the command was accepted, so
    this handler neither takes a lock nor reports a busy state: the module-wide
    fleet write semaphore is held by the worker for the whole execution (D11,
    AC-39). A parallel Admin-UI sync is deliberately neither detected nor
    rejected (R-16, PA-8), and the ``SyncExecutor`` is called unchanged.
    """
    _ensure_scripts_on_path(AdminRequestHandler.root)
    from lib.redaction import redact_text  # type: ignore[import]

    executor = AdminRequestHandler.sync_executor
    mode = args.get("mode") if isinstance(args, Mapping) else None
    result = executor.dry_run() if mode == "validate" else executor.run()
    if not isinstance(result, Mapping):
        result = {}
    raw_output = result.get("output")
    output = raw_output if isinstance(raw_output, str) else ""
    tail = [redact_text(line)[:2000] for line in output.splitlines()[-50:]]
    raw_code = result.get("returncode")
    exit_code = raw_code if isinstance(raw_code, int) else -1
    if exit_code == 0:
        return {"status": "ok", "result": {"exit_code": 0, "tail": tail}, "error": None}
    return {
        "status": "error",
        "result": {"exit_code": exit_code, "tail": tail},
        "error": {
            "code": "internal_error",
            "message": f"sync.py exited with code {exit_code}",
        },
    }


def _fleet_put_config_handler(args: Mapping[str, Any]) -> dict:
    """Apply a fleet ``put-config`` write command to ``project.yaml`` (IC-15).

    Runs in the write worker after ``accepted``. Every rejection is an
    ``error`` result; nothing is written unless all checks pass. The write
    always uses the round-trip guard, with no remote lossy opt-in (AC-45).
    """
    _ensure_scripts_on_path(AdminRequestHandler.root)
    from lib.fleet_client import (  # type: ignore[import]
        REMOTE_WRITE_ALLOWLIST,
        apply_config_ops,
        config_file_sha256,
    )
    from lib.redaction import redact_text  # type: ignore[import]
    from lib.yaml_roundtrip import YamlRoundTripLoss  # type: ignore[import]

    def _error(code: str, message: str) -> dict:
        return {"status": "error", "result": None,
                "error": {"code": code, "message": redact_text(str(message))[:200]}}

    try:
        config_manager = AdminRequestHandler.config_manager
        path = config_manager.resolve_path("project")
        # The hash check belongs to the write: both under the lock (#1860).
        with _PROJECT_CONFIG_WRITE_LOCK:
            if not path.exists() or not hmac.compare_digest(
                    config_file_sha256(path), str(args.get("base_sha256", ""))):
                return _error("base_hash_mismatch", "project.yaml changed since get-config")
            existing = config_manager.read("project")
            if not isinstance(existing, dict):
                existing = {}
            ops = args.get("ops")
            if ops is None:
                return _error("invalid_args", "missing 'ops'")
            try:
                new = apply_config_ops(existing, ops, REMOTE_WRITE_ALLOWLIST)
            except ValueError as exc:
                return _error("invalid_args", str(exc))
            try:
                handler = AdminRequestHandler.__new__(AdminRequestHandler)
                handler._assert_project_sections_writable(set(existing) - set(new))
                handler._validate_project_document(new, existing)
            except ValueError as exc:
                return _error("invalid_config", str(exc))
            try:
                res = config_manager.write("project", new, roundtrip_guard=True)
            except YamlRoundTripLoss:
                # No remote opt-in: do not forward the UI-oriented resend hint.
                return _error("comments_lost",
                              "Write refused: it would drop comments or change key "
                              "order (file with comments not patchable, comment in a "
                              "changed section, or commented section deleted). "
                              "Edit locally.")
        return {"status": "ok", "result": {"backup": res.get("backup")}, "error": None}
    except Exception as exc:  # noqa: BLE001 - details only to the server log
        print(f"  !  Fleet put-config failed: {type(exc).__name__}", file=sys.stderr)
        return _error("internal_error", "put-config failed")


def _fleet_refresh_models_handler(args: Mapping[str, Any]) -> dict:
    """Refresh the model catalog for a fleet ``refresh-models`` command (IC-6).

    Runs in the fleet write worker after ``accepted``. ``provider`` is a
    framework provider name or ``null`` for every configured provider. The
    response ack result is ``{provider, source, count, error?}``: ``source`` is
    the single catalog source for a provider refresh, the shared source when all
    providers agree, else ``null``. The opt-in hot-write runs inside the same
    service call (IC-5); adapter failures stay data, never an exception.
    """
    _ensure_scripts_on_path(AdminRequestHandler.root)
    from lib.redaction import redact_text  # type: ignore[import]

    provider = args.get("provider") if isinstance(args, Mapping) else None
    if provider is not None and not isinstance(provider, str):
        return {
            "status": "error",
            "result": None,
            "error": {"code": "invalid_args", "message": "provider must be a string or null"},
        }
    try:
        handler = AdminRequestHandler.__new__(AdminRequestHandler)
        payload = handler._models_service()._refresh_catalog(provider)
    except ValueError as exc:
        return {
            "status": "error",
            "result": None,
            "error": {"code": "unknown_provider", "message": redact_text(str(exc))[:200]},
        }
    except Exception as exc:  # noqa: BLE001 - details only to the server log
        print(f"  !  Fleet refresh-models failed: {type(exc).__name__}", file=sys.stderr)
        return {
            "status": "error",
            "result": None,
            "error": {"code": "internal_error", "message": "refresh-models failed"},
        }
    rows = payload.get("providers") if isinstance(payload, Mapping) else None
    rows = rows if isinstance(rows, list) else []
    sources = {row.get("source") for row in rows if isinstance(row, Mapping)}
    sources.discard(None)
    result: dict[str, Any] = {
        "provider": provider,
        "source": next(iter(sources)) if len(sources) == 1 else None,
        "count": sum(
            int(row.get("count") or 0) for row in rows if isinstance(row, Mapping)
        ),
    }
    errors = [
        str(row.get("error")) for row in rows
        if isinstance(row, Mapping) and row.get("error")
    ]
    if errors:
        result["error"] = "; ".join(errors)
    return {"status": "ok", "result": result, "error": None}


def _fleet_write_handlers() -> dict[str, Callable[[Mapping[str, Any]], Mapping[str, Any]]]:
    """Write-command handler table injected into ``FleetClient`` (IC-14, PA-4).

    Phase 4 adds ``put-config`` next to ``trigger-sync``; issue #1609 adds
    ``refresh-models`` (catalog refresh + opt-in hot-write, IC-6).
    """
    return {"trigger-sync": _fleet_trigger_sync_handler,
            "put-config": _fleet_put_config_handler,
            "refresh-models": _fleet_refresh_models_handler}


class AdminServer:
    """Container that owns the HTTP server and optional watcher thread."""

    def __init__(
        self,
        root: Path,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        enable_watcher: bool = False,
        enable_viz: bool = True,
        admin_token: str | None = None,
        admin_token_file: str | None = None,
        allowed_hosts: tuple[str, ...] | None = None,
        mode: str | None = None,
    ) -> None:
        # Load admin-ui config from project.yaml (token, allowed-hosts, bind-host)
        admin_cfg = _load_admin_ui_config(root)
        # CLI args override config file values
        effective_token = _resolve_admin_token(
            cli_token=admin_token,
            config_token=admin_cfg["token"],
            config_token_file=admin_token_file or admin_cfg["token_file"],
        )
        # Issue #896/#1593: network mode always needs a token, but it is never
        # generated or printed — the operator must supply it (CLI/env/config)
        # and enters it in the UI login overlay.
        if mode == "network":
            effective_token = _require_network_token(effective_token)
        # Allowed hosts: CLI > config > default loopback
        effective_allowed_hosts = tuple(allowed_hosts) if allowed_hosts else tuple(admin_cfg["allowed_hosts"])
        # --- Fail-closed: non-loopback requires token ---
        is_loopback = host in LOOPBACK_HOSTS
        if not is_loopback and not effective_token:
            raise ValueError(
                f"refusing to bind on non-loopback host {host!r} without token authentication.\n"
                f"Configure admin-ui.token in .meta-config/project.yaml, set ADMIN_UI_TOKEN "
                f"environment variable, or pass --admin-token."
            )
        if not is_loopback:
            print(f"  * Token auth enabled — binding to {host}:{port}", file=sys.stderr)
            if host in WILDCARD_HOSTS:
                # Mutations are origin-checked: browsers reaching this server by
                # IP or name must be allow-listed or every write fails (#897).
                try:
                    addrs = sorted({a for a in socket.gethostbyname_ex(socket.gethostname())[2]
                                    if not a.startswith("127.")})
                except OSError:
                    addrs = []
                hint = " ".join(addrs) if addrs else "<ip-or-hostname>"
                print(f"  * Wildcard bind: writes from other machines need "
                      f"--allowed-hosts {hint} (or admin-ui.allowed-hosts); "
                      f"include loopback names if needed", file=sys.stderr)
        self.root = root.resolve()
        self.host = host
        self.port = port
        self.mode = detect_mode(self.root)
        _warn_if_world_readable(self.root / ".meta-config" / "project.yaml")
        # Always create the watcher instance so the SSE endpoint can subscribe;
        # the background polling thread is only started when enabled (see start()).
        self.watcher: ConfigWatcher = ConfigWatcher(self.root)
        self.enable_watcher = enable_watcher
        self.enable_viz = enable_viz
        self.viz_manager = VizManager(self.root)

        AdminRequestHandler.config_manager = ConfigManager(self.root, self.mode)
        AdminRequestHandler.sync_executor = SyncExecutor(self.root)
        AdminRequestHandler.viz_manager = self.viz_manager
        AdminRequestHandler.config_watcher = self.watcher
        AdminRequestHandler.mode = self.mode
        AdminRequestHandler.root = self.root
        AdminRequestHandler.version = self._read_version()
        AdminRequestHandler.bind_host = self.host
        AdminRequestHandler.bind_port = self.port
        AdminRequestHandler.allowed_hosts = effective_allowed_hosts
        AdminRequestHandler.admin_token = effective_token

        self.httpd = _DaemonThreadingHTTPServer((self.host, self.port), AdminRequestHandler)
        self.fleet_client = _maybe_create_fleet_client(self.root)

    def _read_version(self) -> str:
        # First try to read agent-meta-version from .meta-config/project.yaml
        config_path = self.root / ".meta-config" / "project.yaml"
        if config_path.exists():
            try:
                _ensure_scripts_on_path(self.root)
                from lib.config import load_config  # type: ignore[import]
                config = load_config(config_path)
                if "agent-meta-version" in config:
                    return str(config["agent-meta-version"])
            except Exception:  # noqa: BLE001, S110
                pass

        # Fallback 1: .agent-meta/VERSION (if used as submodule)
        fallback_file = self.root / ".agent-meta" / "VERSION"
        if fallback_file.exists():
            return fallback_file.read_text(encoding="utf-8").strip()

        # Fallback 2: VERSION in root (if used standalone)
        version_file = self.root / "VERSION"
        if version_file.exists():
            return version_file.read_text(encoding="utf-8").strip()

        return "unknown"

    def start(self) -> None:
        """Run the server (blocking). Honours ``Ctrl+C``."""
        # Foreground and detached starts record the same PID state (#1790);
        # ``status`` treats this file as advisory and probes the socket.
        pid_file = self.root / ADMIN_PID_FILE
        pid_file.parent.mkdir(parents=True, exist_ok=True)
        _write_pid(pid_file, os.getpid())
        if self.enable_watcher:
            self.watcher.start()

        # Start Viz dashboard + MCP server as supervised subprocesses.
        if self.enable_viz:
            self.viz_manager.start_all()

        print("  i  agent-meta Admin UI")
        print(f"  i  Mode:    {self.mode}")
        print(f"  i  Version: {AdminRequestHandler.version}")
        if self.host in WILDCARD_HOSTS:
            urls = _reachable_urls(self.host, self.port, _local_ips())
            print(f"  i  URL:     {' | '.join(urls)}")
        else:
            print(f"  i  URL:     http://{self.host}:{self.port}")
        print(f"  i  Root:    {self.root}")
        if AdminRequestHandler.admin_token:
            print("  i  Auth:    token required — enter it in the UI login overlay "
                  "(never printed, never persisted; #1593)")
        if self.enable_watcher:
            print("  i  Watcher: enabled (.meta-viz/events.jsonl)")
        if not self.enable_viz:
            print("  i  Viz/MCP: disabled (--no-viz)")
        if self.fleet_client:
            line, to_stderr = _fleet_start_banner(self.fleet_client)
            print(line, file=sys.stderr if to_stderr else sys.stdout)
            self.fleet_client.start()
        print("  i  Press Ctrl+C to stop")
        print()

        try:
            self.httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n  i  Server stopped.")
        finally:
            self.httpd.server_close()
            if self.fleet_client:
                self.fleet_client.stop()
            if self.watcher is not None:
                self.watcher.stop()
            if _read_pid(pid_file) == os.getpid():
                pid_file.unlink(missing_ok=True)
            # Sub-servers are intentionally left running — they are detached
            # processes with their own PID-files. Stop them via
            # ``python scripts/admin-server.py stop`` (or ``viz-server.py stop``).


# --------------------------------------------------------------------------- #
# CLI subcommands (start/stop/status) -- detached background mode            #
# --------------------------------------------------------------------------- #
#
# ``start`` launches the Admin UI (and, unless --no-viz, the Viz dashboard +
# MCP server) as a detached background process and returns immediately, so it
# can be driven from a slash-command/skill without blocking the caller.
# A bare invocation with no subcommand keeps the historic behaviour: it runs
# the server in the foreground until Ctrl+C.


def _log_tail(log_file: Path, lines: int = 20) -> list[str]:
    """Last ``lines`` lines of ``log_file`` (empty if unreadable).

    Reads backwards in chunks from the end instead of loading the whole log.
    """
    try:
        with log_file.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            position = handle.tell()
            chunk = b""
            while position > 0 and chunk.count(b"\n") <= lines:
                step = min(8192, position)
                position -= step
                handle.seek(position)
                chunk = handle.read(step) + chunk
    except OSError:
        return []
    return chunk.decode("utf-8", errors="replace").splitlines()[-lines:]


def _admin_start_detached(
    args: argparse.Namespace, network_token: str | None = None,
) -> None:
    """Start the admin server detached and verify the child (#1189, IC-8).

    Order: already-running check, bind pre-flight (deterministic, before any
    spawn), pin env (``TmpSinkError`` aborts before the spawn), spawn, PID file
    immediately, heuristic child verification, success message.

    Issue #896: ``network_token`` (or any CLI token) is transported to the child
    exclusively through the ``ADMIN_UI_TOKEN`` environment variable — never in
    argv (process listings) and never into the child log file. Issue #1593: the
    token is also never printed by the parent (no ``?token=`` URLs, no
    ``Token:`` line); the log tail is redacted before it is echoed.

    Limit (AC-1189-17b): the verification is a heuristic over the child
    lifetime. If a failure only surfaces after the confirm window, this parent
    has already returned; it is then visible through ``status`` and the log,
    NOT as a ``failed to start`` line.
    """
    root = Path(args.root).resolve()
    pid_file = root / ADMIN_PID_FILE
    log_file = root / ADMIN_LOG_FILE
    admin_cfg = _load_admin_ui_config(root)
    # Issue #896: the effective token is the operator-supplied network token
    # when present, otherwise the CLI token. It is passed to the child via env
    # only — argv is visible in `ps` and the log is user-readable.
    effective_token = network_token if network_token is not None else args.admin_token
    # Issue #1593: redaction must use the *resolved* token, not just the CLI/env
    # one — a token-file/config-only start carries no `effective_token` at all
    # and would otherwise echo the log tail unredacted.
    redaction_secret = _resolve_admin_token(
        cli_token=effective_token,
        config_token=admin_cfg["token"],
        config_token_file=admin_cfg["token_file"],
    )

    existing_pid = _read_pid(pid_file)
    if _is_pid_running(existing_pid):
        print(f"  -  Admin UI already running (PID: {existing_pid})")
        _print_start_urls(args.host, args.port, network=_is_network_start(args))
        return

    ok, reason = _probe_port_bindable(args.host, args.port)
    if not ok:
        print(f"  !  cannot bind {args.host}:{args.port}: {reason}")
        print("  i  Port belegt? Anderen --port wählen.")
        sys.exit(1)

    try:
        # Always pin the tmp-sink env for the detached child; the #896 token
        # is transported env-only and never embedded in the pin itself.
        spawn_env = _tmp_sink_env(root)
    except _tmp_sink_error_class(root) as exc:
        print(f"  !  tmp-sink pin unavailable: {exc}")
        print("  i  Reparatur: python scripts/sync.py --validate")
        sys.exit(1)

    pid_file.parent.mkdir(parents=True, exist_ok=True)
    if log_file.exists():
        try:
            log_file.unlink()
        except PermissionError:
            pass

    if effective_token:
        spawn_env = dict(os.environ if spawn_env is None else spawn_env)
        spawn_env["ADMIN_UI_TOKEN"] = effective_token

    # Re-invoke this script with the same flags but no subcommand, so the
    # child runs the historic blocking `serve_forever()` path.
    cmd = [sys.executable, str(Path(__file__).resolve()),
           "--port", str(args.port), "--host", args.host, "--root", str(root)]
    if args.allowed_hosts:
        cmd += ["--allowed-hosts", *args.allowed_hosts]
    if args.watch:
        cmd.append("--watch")
    if args.no_viz:
        cmd.append("--no-viz")

    # The child inherits a duplicate of this FD, so the parent closes its
    # own copy once Popen() returns to avoid a handle leak.
    with open(log_file, "a", encoding="utf-8") as log_fh:
        if sys.platform == "win32":
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0
            proc = subprocess.Popen(
                cmd, stdout=log_fh, stderr=subprocess.STDOUT,
                startupinfo=si, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                cwd=str(root),
                env=spawn_env,
            )
        else:
            proc = subprocess.Popen(
                cmd, stdout=log_fh, stderr=subprocess.STDOUT,
                start_new_session=True, cwd=str(root),
                env=spawn_env,
            )

    # Written at once so status/stop/second start work during verification.
    _write_pid(pid_file, proc.pid)

    # Same token sources/priority as the child (AdminServer.__init__): the
    # child reads admin-ui.token-file itself, so resolve it here too.
    token_configured = redaction_secret is not None
    verified, why = _wait_for_admin(
        proc, args.host, args.port,
        expected_mode=detect_mode(root), token_configured=token_configured,
    )
    if verified:
        print(f"  +  Admin UI started (PID: {proc.pid})")
        print("  i  Child alive after the confirm window; port answers as expected")
        _print_start_urls(args.host, args.port, network=_is_network_start(args))
        print(f"  i  Logs: {log_file}")
        return

    try:
        proc.terminate()
    except OSError:
        pass
    pid_file.unlink(missing_ok=True)
    print(f"  !  Admin UI failed to start ({why}) -- see {log_file}")
    for line in _log_tail(log_file):
        print(f"     | {_redact_secret(line, redaction_secret)}")
    sys.exit(1)


def _admin_stop(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    pid_file = root / ADMIN_PID_FILE
    pid = _read_pid(pid_file)
    # shortcut: no /proc / old pidfile -> that identity part is skipped (as before).
    if pid and _is_pid_running(pid) and not _pid_identity_ok(pid, pid_file, _VIZ_PROC_NAMES):
        print(f"  -  Admin UI: stale pidfile (PID {pid} is a foreign process), not killing")
    elif pid and _is_pid_running(pid):
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"],
                    check=True, capture_output=True,
                )
            else:
                os.kill(pid, 15)
                time.sleep(1)
                if _is_pid_running(pid):
                    if not _pid_identity_ok(pid, pid_file, _VIZ_PROC_NAMES):
                        print(f"  -  Admin UI: PID {pid} changed identity, not killing")
                        pid_file.unlink(missing_ok=True)
                        VizManager(root).stop_all()
                        return
                    os.kill(pid, 9)
            print(f"  -  Admin UI stopped (PID: {pid})")
        except Exception as exc:  # noqa: BLE001
            print(f"  !  Error stopping Admin UI: {exc}")
    else:
        print("  -  Admin UI not running")
    pid_file.unlink(missing_ok=True)

    # Stop the supervised Viz dashboard + MCP server too -- `start` brings
    # all three up together, so `stop` tears all three down together.
    VizManager(root).stop_all()


def _admin_status(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    pid_file = root / ADMIN_PID_FILE
    admin_pid = _read_pid(pid_file)
    admin_listening = _probe_port_listening(args.host, args.port)
    admin_reason = _status_reason(
        pid_file, admin_pid, admin_listening, _VIZ_PROC_NAMES)
    admin_running = admin_listening
    print(f"  Admin UI      (port {args.port}): {'RUNNING' if admin_running else 'STOPPED'}")
    if admin_running:
        if admin_pid and _is_pid_running(admin_pid):
            pid_label = f"PID: {admin_pid}"
        else:
            pid_label = "PID: unknown (no/stale pidfile)"
        if args.host in WILDCARD_HOSTS:
            urls = _reachable_urls(args.host, args.port, _local_ips())
            print(f"    {pid_label}  |  {' | '.join(urls)}")
        else:
            print(f"    {pid_label}  |  http://{args.host}:{args.port}")
    else:
        print(f"    Reason: {admin_reason}")

    status = VizManager(root).status()
    viz = status["viz"]
    mcp = status["mcp"]
    print(f"  Viz dashboard (port {viz['port']}): {'RUNNING' if viz['running'] else 'STOPPED'}")
    if viz["running"]:
        if viz["pid"] and _is_pid_running(viz["pid"]):
            pid_label = f"PID: {viz['pid']}"
        else:
            pid_label = "PID: unknown (no/stale pidfile)"
        print(f"    {pid_label}  |  {viz['url']}")
    else:
        print(f"    Reason: {viz['reason']}")
    print(f"  MCP server    (port {mcp['port']}): {'RUNNING' if mcp['running'] else 'STOPPED'}")
    if mcp["running"]:
        if mcp["pid"] and _is_pid_running(mcp["pid"]):
            pid_label = f"PID: {mcp['pid']}"
        else:
            pid_label = "PID: unknown (no/stale pidfile)"
        print(f"    {pid_label}  |  {mcp['url']}")
    else:
        print(f"    Reason: {mcp['reason']}")


# --------------------------------------------------------------------------- #
# CLI                                                                         #
# --------------------------------------------------------------------------- #


def main() -> None:
    parser = argparse.ArgumentParser(
        description="agent-meta Admin UI Server (zero-dependency stdlib HTTP)",
    )
    parser.add_argument("command", nargs="?", default=None,
                        choices=["start", "stop", "status", "restart"],
                        help="start: launch detached in the background (default when omitted: "
                             "run in the foreground until Ctrl+C). stop: terminate Admin UI + "
                             "Viz + MCP. status: show running state. restart: stop then start.")
    parser.add_argument("--mode", choices=("local", "network"), default=None,
                        help="Start mode (issue #896): 'local' binds loopback with no token "
                             "(default behaviour); 'network' binds all interfaces and prints "
                             "reachable URLs. 'network' requires an explicit admin token "
                             "(--admin-token / ADMIN_UI_TOKEN / admin-ui.token) — the server "
                             "never generates, prints or persists a token (#1593).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"Server port (default: {DEFAULT_PORT})")
    parser.add_argument("--host", default=DEFAULT_HOST,
                        help=f"Bind host address (default: {DEFAULT_HOST}). "
                             f"Non-loopback addresses (e.g., 0.0.0.0) require --admin-token or ADMIN_UI_TOKEN env var.")
    parser.add_argument("--admin-token", default=None,
                        help="Authentication token for remote access. "
                             "REQUIRED when --host is non-loopback or --mode network. "
                             "Equivalent to ADMIN_UI_TOKEN env var or admin-ui.token in project.yaml. "
                             "Never printed, never written to the log, never put into a URL.")
    parser.add_argument("--allowed-hosts", nargs="*", default=None,
                        help="Allowed origin hosts for CORS/DNS-rebinding protection. "
                             "Default: 127.0.0.1 localhost ::1. "
                             "Replaces the default loopback set; "
                             "include loopback names if needed.")
    parser.add_argument("--root", default=".",
                        help="Project root directory (default: current directory)")
    parser.add_argument("--watch", action="store_true",
                        help="Enable filesystem watcher (polls config files every 2s)")
    parser.add_argument(
        "--no-viz",
        dest="no_viz",
        action="store_true",
        help=(
            "Skip starting the Viz dashboard and MCP server as subprocesses. "
            "Useful for lightweight / CI environments where only the Admin UI "
            "itself is needed."
        ),
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"  !  root directory does not exist: {root}", file=sys.stderr)
        sys.exit(1)

    # Issue #896: resolve the bind host from the explicit start mode before any
    # command runs. With --mode unset this is a no-op (historic --host value).
    cfg = _load_admin_ui_config(root)
    try:
        args.host = _resolve_bind_mode(
            mode=args.mode, cli_host=args.host, cfg_bind_host=cfg["bind_host"],
        )
    except ValueError as exc:
        print(f"  !  {exc}", file=sys.stderr)
        sys.exit(1)

    if args.command == "stop":
        _admin_stop(args)
        return
    if args.command == "status":
        _admin_status(args)
        return

    # Issue #896/#1593: network mode requires an explicit token. It is resolved
    # once here so the detached parent and the child share the same value; it is
    # never generated (nothing could deliver a generated token) and never printed.
    network_token = None
    if args.mode == "network":
        try:
            network_token = _require_network_token(
                _resolve_admin_token(
                    args.admin_token, cfg["token"], cfg["token_file"],
                )
            )
        except ValueError as exc:
            print(f"  !  {exc}", file=sys.stderr)
            sys.exit(1)

    if args.command == "start":
        _admin_start_detached(args, network_token=network_token)
        return
    if args.command == "restart":
        _admin_stop(args)
        time.sleep(1)
        _admin_start_detached(args, network_token=network_token)
        return

    try:
        server = AdminServer(
            root,
            host=args.host,
            port=args.port,
            enable_watcher=args.watch,
            enable_viz=not args.no_viz,
            admin_token=network_token or args.admin_token,
            allowed_hosts=tuple(args.allowed_hosts) if args.allowed_hosts else None,
            mode=args.mode,
        )
    except ValueError as exc:
        # Fail-closed guards (e.g. non-loopback bind without a token) are
        # configuration errors: one clear line, no traceback.
        print(f"  !  {exc}", file=sys.stderr)
        sys.exit(1)
    server.start()


if __name__ == "__main__":
    main()
