"""Plugin lifecycle schema and project-overlay allowlist (Issue #1523, P0a).

P0a closes the security-critical part of the plugin-lifecycle design *before*
any installer exists (issue #1523 §17.8: "Solange Overrides ``lifecycle`` setzen
dürfen, ist jede weitere Stufe ein Risiko"):

* a **framework** catalog entry may carry a ``lifecycle:`` block (mode, trust,
  scope, adapter, version, source, checksum, ``install``/``init``/``update``/
  ``verify``/``health``, ``stack``, ``requires``). The block is validated for
  allowed keys, value types and enum values.
* a **project** may only *activate* plugins: the ``plugins:`` block accepts
  ``enabled``, ``params``, ``version``, ``secrets-ref`` and ``description``.
  Any other key is rejected with ``PLUGIN_OVERRIDE_FORBIDDEN``.
* a project catalog overlay (``.meta-config/plugin-catalog.yaml`` and the inline
  ``plugin-catalog`` block) may never supply the installer surface
  (``lifecycle``, ``install``, ``init``, ``update``, ``uninstall``) — that is
  exactly where a reviewed project PR would turn into code execution.
* ``plugins-profile`` must name a known profile. An unknown value is a sync
  error (``PLUGIN_PROFILE_UNKNOWN``), never a silent fallback to the default
  profile. A missing key keeps today's behaviour: nothing is activated
  implicitly, no provider artefact changes.

Everything in this module is pure data validation: no network, no installation,
no writes. The resolver (profiles → ``plugins.resolved.yaml``) is P0b and the
provisioning backend is P0d; this module is their shared schema contract.

Note on scope: the stricter overlay restrictions from the spec (``connection``
and ``tools`` may not be overridden either, issue #1523 §5) are *not* enforced
here yet — projects define their own MCP servers/tools through the same file
today, so rejecting those keys would break existing project configs
(bestandsschutz, §17.1). P0a locks the *new* installer surface, which never
existed before and therefore has no compatibility burden.
"""
from __future__ import annotations

from typing import Collection

from .io import SyncConfigError

#: Project-config key that picks a curated plugin profile (P0b materialises the
#: profiles themselves). Must stay in sync with ``config/project-config.schema.json``.
PLUGIN_PROFILE_KEY = "plugins-profile"
PLUGIN_PROFILE_IDS = ("minimal", "standard", "full")

#: Role id and model tier reserved for the plugin-lifecycle role (issue #1523
#: §7). The role itself is registered in P0c; this constant is the single
#: source of truth for its tier so the registration cannot silently pick
#: another model.
PLUGIN_LIFECYCLE_ROLE = "plugin-lifecycle-manager"
PLUGIN_LIFECYCLE_ROLE_TIER = "fast"

#: Fields a project may set on one plugin in the unified ``plugins:`` block.
ACTIVATION_ALLOWED_KEYS = frozenset({
    "enabled",
    "params",
    "version",
    "secrets-ref",
    "description",
})

#: Installer fields that are framework-only. A project overlay (file or inline)
#: must never carry them (issue #1523 §5/§12).
CATALOG_OVERRIDE_FORBIDDEN_KEYS = frozenset({
    "lifecycle",
    "install",
    "init",
    "update",
    "uninstall",
})

#: Framework catalog ``lifecycle:`` schema.
LIFECYCLE_KEYS = frozenset({
    "mode",
    "trust",
    "scope",
    "adapter",
    "version",
    "source",
    "checksum",
    "install",
    "init",
    "update",
    "verify",
    "health",
    "stack",
    "requires",
    "backup-before-upgrade",
    "migration-check",
})
LIFECYCLE_MODES = frozenset({"none", "managed", "project-initialized", "remote"})
LIFECYCLE_TRUST_LEVELS = frozenset({"verified", "community", "unverified"})
LIFECYCLE_SCOPES = frozenset({"project", "user", "system"})
LIFECYCLE_ADAPTERS = frozenset({
    "none",
    "repo-script",
    "uv-tool",
    "venv-tool",
    "npm",
    "github-release",
    "exec",
    "provider-plugin",
    "agent-plugin",
    "docker-compose",
})

_INSTALL_KEYS = frozenset({
    "adapter", "source", "package", "version", "pin", "extras",
    "argv", "checksum", "url", "asset",
})
_INIT_KEYS = frozenset({
    "adapter", "argv", "scope", "fingerprint", "config", "idempotent",
})
_VERIFY_KEYS = frozenset({"adapter", "argv", "expect", "timeout"})
_HEALTH_KEYS = frozenset({"adapter", "url", "timeout", "mode", "timeout-seconds"})
_STACK_KEYS = frozenset({
    "id", "adapter", "version", "source", "package", "compose", "image",
    "config", "requires", "connection-ref", "backup-before-upgrade",
    "migration-check", "health", "init", "verify",
})


# ---------------------------------------------------------------------------
# Error helpers — every message starts with its machine-readable code so the
# sync log, CI and the Admin UI can match on it.
# ---------------------------------------------------------------------------

def _fail(code: str, message: str) -> None:
    raise SyncConfigError(f"{code}: {message}")


def _require_mapping(value: object, code: str, path: str) -> dict:
    if not isinstance(value, dict):
        _fail(code, f"{path} must be a mapping, got {type(value).__name__}")
    return value


def _require_allowed_keys(value: dict, allowed: frozenset[str], code: str, path: str) -> None:
    unknown = sorted(str(key) for key in set(value) - allowed)
    if unknown:
        _fail(code, f"{path}: unknown key(s) {unknown}; allowed: {sorted(allowed)}")


def _require_string(value: object, code: str, path: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        _fail(code, f"{path} must be a {'string' if allow_empty else 'non-empty string'}, "
                   f"got {value!r}")


def _require_bool(value: object, code: str, path: str) -> None:
    if not isinstance(value, bool):
        _fail(code, f"{path} must be a boolean, got {value!r}")


def _require_enum(value: object, allowed: frozenset[str], code: str, path: str) -> None:
    if not isinstance(value, str) or value not in allowed:
        _fail(code, f"{path} must be one of {sorted(allowed)}, got {value!r}")


def _require_string_list(value: object, code: str, path: str) -> None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        _fail(code, f"{path} must be a list of strings, got {value!r}")


# ---------------------------------------------------------------------------
# Project profile
# ---------------------------------------------------------------------------

def validate_plugins_profile(config: dict | None) -> str | None:
    """Validate ``plugins-profile`` in a project config.

    Returns the profile id, or ``None`` when the key is absent. Absence means
    "no profile resolution" — today's behaviour — and is deliberately *not*
    replaced by a default here (issue #1523 §17.3/4: the default profile must
    never apply retroactively).
    """
    if not isinstance(config, dict) or PLUGIN_PROFILE_KEY not in config:
        return None
    value = config[PLUGIN_PROFILE_KEY]
    if not isinstance(value, str) or not value.strip():
        _fail("PLUGIN_PROFILE_INVALID",
              f"'{PLUGIN_PROFILE_KEY}' must be a non-empty string, got {value!r}")
    if value not in PLUGIN_PROFILE_IDS:
        _fail("PLUGIN_PROFILE_UNKNOWN",
              f"'{PLUGIN_PROFILE_KEY}: {value}' is not a known profile; "
              f"valid: {', '.join(PLUGIN_PROFILE_IDS)}")
    return value


# ---------------------------------------------------------------------------
# Project activation overlay (``plugins:``)
# ---------------------------------------------------------------------------

def validate_activation_overlay(config: dict | None) -> None:
    """Validate the unified ``plugins:`` block of a project config.

    Only :data:`ACTIVATION_ALLOWED_KEYS` are accepted. The block is the single
    place where a project chooses plugins, so it must never grow an installer
    surface (``lifecycle``, ``connection``, ``tools``, …).
    """
    if not isinstance(config, dict):
        return
    plugins = config.get("plugins")
    if plugins is None:
        return
    if isinstance(plugins, list):
        if not all(isinstance(item, str) for item in plugins):
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  "'plugins' list entries must be plugin ids (strings)")
        return
    if not isinstance(plugins, dict):
        _fail("PLUGIN_OVERRIDE_FORBIDDEN",
              f"'plugins' must be a mapping or a list, got {type(plugins).__name__}")

    for plugin_id, override in plugins.items():
        path = f"plugins.{plugin_id}"
        if not isinstance(override, dict):
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  f"{path} must be a mapping with allowed keys "
                  f"{sorted(ACTIVATION_ALLOWED_KEYS)}, got {type(override).__name__}")
        forbidden = sorted(str(key) for key in set(override) - ACTIVATION_ALLOWED_KEYS)
        if forbidden:
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  f"{path}: key(s) {forbidden} are not allowed in a project plugin "
                  f"activation; allowed: {sorted(ACTIVATION_ALLOWED_KEYS)}")
        if "enabled" in override:
            _require_bool(override["enabled"], "PLUGIN_OVERRIDE_FORBIDDEN",
                          f"{path}.enabled")
        if "params" in override:
            _require_mapping(override["params"], "PLUGIN_OVERRIDE_FORBIDDEN",
                             f"{path}.params")
        if "version" in override:
            _require_string(override["version"], "PLUGIN_OVERRIDE_FORBIDDEN",
                            f"{path}.version")
        if "secrets-ref" in override:
            _require_string(override["secrets-ref"], "PLUGIN_OVERRIDE_FORBIDDEN",
                            f"{path}.secrets-ref")
        if "description" in override:
            _require_string(override["description"], "PLUGIN_OVERRIDE_FORBIDDEN",
                            f"{path}.description", allow_empty=True)


# ---------------------------------------------------------------------------
# Project catalog overlay (``.meta-config/plugin-catalog.yaml`` + inline)
# ---------------------------------------------------------------------------

def validate_catalog_overrides(
    overrides: object, *, source: str, framework_ids: Collection[str]
) -> None:
    """Reject installer fields in a project catalog overlay.

    ``overrides`` is the ``{plugin_id: partial-definition}`` map of one project
    layer (file or inline). Non-mapping values are ignored: they are not an
    override and other validators own their shape.

    ``framework_ids`` are the plugin ids of the framework catalog, taken before
    any overlay is merged. A project may give its own plugins a ``routing``
    fragment, but never one of a framework plugin (IC-3): a framework plugin's
    routing is changed through ``routing-overrides``.
    """
    if not isinstance(overrides, dict):
        return
    for plugin_id, override in overrides.items():
        if not isinstance(override, dict):
            continue
        forbidden = sorted(str(key) for key in set(override) & CATALOG_OVERRIDE_FORBIDDEN_KEYS)
        if forbidden:
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  f"{source}: plugin '{plugin_id}' sets framework-only key(s) "
                  f"{forbidden}; a project overlay may only activate plugins "
                  f"(allowed: enabled, params, version, secrets-ref, description)")
        if "routing" in override and plugin_id in framework_ids:
            _fail("PLUGIN_OVERRIDE_FORBIDDEN",
                  f"{source}: plugin '{plugin_id}' sets 'routing'; use routing-overrides to "
                  "change the routing of a framework plugin")
        if "enabled-by-default" in override:
            _require_bool(override["enabled-by-default"], "PLUGIN_OVERRIDE_FORBIDDEN",
                          f"{source}: plugins.{plugin_id}.enabled-by-default")
        if "description" in override:
            _require_string(override["description"], "PLUGIN_OVERRIDE_FORBIDDEN",
                            f"{source}: plugins.{plugin_id}.description", allow_empty=True)


# ---------------------------------------------------------------------------
# Framework lifecycle blocks
# ---------------------------------------------------------------------------

def _validate_install_block(block: object, path: str) -> None:
    block = _require_mapping(block, "PLUGIN_LIFECYCLE_INVALID", path)
    _require_allowed_keys(block, _INSTALL_KEYS, "PLUGIN_LIFECYCLE_INVALID", path)
    if "adapter" in block:
        _require_enum(block["adapter"], LIFECYCLE_ADAPTERS, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.adapter")
    for key in ("source", "package", "version", "pin", "checksum", "url", "asset"):
        if key in block:
            _require_string(block[key], "PLUGIN_LIFECYCLE_INVALID", f"{path}.{key}")
    if "argv" in block:
        _require_string_list(block["argv"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.argv")
    if "extras" in block:
        extras = block["extras"]
        if isinstance(extras, str):
            pass
        else:
            _require_string_list(extras, "PLUGIN_LIFECYCLE_INVALID", f"{path}.extras")


def _validate_init_block(block: object, path: str) -> None:
    block = _require_mapping(block, "PLUGIN_LIFECYCLE_INVALID", path)
    _require_allowed_keys(block, _INIT_KEYS, "PLUGIN_LIFECYCLE_INVALID", path)
    if "adapter" in block:
        _require_enum(block["adapter"], LIFECYCLE_ADAPTERS, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.adapter")
    if "scope" in block:
        _require_enum(block["scope"], LIFECYCLE_SCOPES, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.scope")
    if "argv" in block:
        _require_string_list(block["argv"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.argv")
    if "config" in block:
        _require_string(block["config"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.config")
    if "idempotent" in block:
        _require_bool(block["idempotent"], "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.idempotent")
    if "fingerprint" in block:
        fingerprint = block["fingerprint"]
        if isinstance(fingerprint, str):
            _require_string(fingerprint, "PLUGIN_LIFECYCLE_INVALID",
                            f"{path}.fingerprint")
        else:
            _require_string_list(fingerprint, "PLUGIN_LIFECYCLE_INVALID",
                                 f"{path}.fingerprint")


def _validate_verify_block(block: object, path: str) -> None:
    block = _require_mapping(block, "PLUGIN_LIFECYCLE_INVALID", path)
    _require_allowed_keys(block, _VERIFY_KEYS, "PLUGIN_LIFECYCLE_INVALID", path)
    if "adapter" in block:
        _require_enum(block["adapter"], LIFECYCLE_ADAPTERS, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.adapter")
    if "argv" in block:
        _require_string_list(block["argv"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.argv")
    if "expect" in block:
        _require_string(block["expect"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.expect")
    if "timeout" in block and not isinstance(block["timeout"], int):
        _fail("PLUGIN_LIFECYCLE_INVALID", f"{path}.timeout must be an integer")


def _validate_health_block(block: object, path: str) -> None:
    block = _require_mapping(block, "PLUGIN_LIFECYCLE_INVALID", path)
    _require_allowed_keys(block, _HEALTH_KEYS, "PLUGIN_LIFECYCLE_INVALID", path)
    if "adapter" in block:
        _require_string(block["adapter"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.adapter")
    if "url" in block:
        _require_string(block["url"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.url")
    if "mode" in block:
        _require_string(block["mode"], "PLUGIN_LIFECYCLE_INVALID", f"{path}.mode")
    for key in ("timeout", "timeout-seconds"):
        if key in block and not isinstance(block[key], (int, float)):
            _fail("PLUGIN_LIFECYCLE_INVALID", f"{path}.{key} must be a number")


def _validate_lifecycle_block(plugin_id: str, lifecycle: object) -> None:
    path = f"{plugin_id}.lifecycle"
    lifecycle = _require_mapping(lifecycle, "PLUGIN_LIFECYCLE_INVALID", path)
    _require_allowed_keys(lifecycle, LIFECYCLE_KEYS, "PLUGIN_LIFECYCLE_INVALID", path)

    if "mode" in lifecycle:
        _require_enum(lifecycle["mode"], LIFECYCLE_MODES, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.mode")
    if "trust" in lifecycle:
        _require_enum(lifecycle["trust"], LIFECYCLE_TRUST_LEVELS,
                      "PLUGIN_LIFECYCLE_INVALID", f"{path}.trust")
    if "scope" in lifecycle:
        _require_enum(lifecycle["scope"], LIFECYCLE_SCOPES, "PLUGIN_LIFECYCLE_INVALID",
                      f"{path}.scope")
    if "adapter" in lifecycle:
        _require_enum(lifecycle["adapter"], LIFECYCLE_ADAPTERS,
                      "PLUGIN_LIFECYCLE_INVALID", f"{path}.adapter")
    for key in ("version", "source", "checksum"):
        if key in lifecycle:
            _require_string(lifecycle[key], "PLUGIN_LIFECYCLE_INVALID", f"{path}.{key}")
    for key in ("backup-before-upgrade", "migration-check"):
        if key in lifecycle:
            _require_bool(lifecycle[key], "PLUGIN_LIFECYCLE_INVALID", f"{path}.{key}")

    if "install" in lifecycle:
        _validate_install_block(lifecycle["install"], f"{path}.install")
    if "update" in lifecycle:
        _validate_install_block(lifecycle["update"], f"{path}.update")
    if "init" in lifecycle:
        _validate_init_block(lifecycle["init"], f"{path}.init")
    if "verify" in lifecycle:
        _validate_verify_block(lifecycle["verify"], f"{path}.verify")
    if "health" in lifecycle:
        _validate_health_block(lifecycle["health"], f"{path}.health")

    if "requires" in lifecycle:
        requires = lifecycle["requires"]
        if not isinstance(requires, (dict, list)):
            _fail("PLUGIN_LIFECYCLE_INVALID",
                  f"{path}.requires must be a mapping or a list, "
                  f"got {type(requires).__name__}")
        if isinstance(requires, list):
            _require_string_list(requires, "PLUGIN_LIFECYCLE_INVALID",
                                 f"{path}.requires")

    if "stack" in lifecycle:
        stack = lifecycle["stack"]
        if not isinstance(stack, list):
            _fail("PLUGIN_LIFECYCLE_INVALID",
                  f"{path}.stack must be a list, got {type(stack).__name__}")
        for index, component in enumerate(stack):
            component_path = f"{path}.stack[{index}]"
            component = _require_mapping(component, "PLUGIN_LIFECYCLE_INVALID",
                                         component_path)
            _require_allowed_keys(component, _STACK_KEYS, "PLUGIN_LIFECYCLE_INVALID",
                                  component_path)
            _require_string(component.get("id"), "PLUGIN_LIFECYCLE_INVALID",
                            f"{component_path}.id")
            if "adapter" in component:
                _require_enum(component["adapter"], LIFECYCLE_ADAPTERS,
                              "PLUGIN_LIFECYCLE_INVALID", f"{component_path}.adapter")
            for key in ("version", "source", "package", "compose", "image",
                        "config", "connection-ref"):
                if key in component:
                    _require_string(component[key], "PLUGIN_LIFECYCLE_INVALID",
                                    f"{component_path}.{key}")
            for key in ("backup-before-upgrade", "migration-check"):
                if key in component:
                    _require_bool(component[key], "PLUGIN_LIFECYCLE_INVALID",
                                  f"{component_path}.{key}")
            if "health" in component:
                _validate_health_block(component["health"], f"{component_path}.health")
            if "init" in component:
                _validate_init_block(component["init"], f"{component_path}.init")
            if "verify" in component:
                _validate_verify_block(component["verify"], f"{component_path}.verify")


def validate_catalog_lifecycle(catalog: dict) -> None:
    """Validate every ``lifecycle:`` block of a framework plugin catalog.

    Only the framework catalog is passed in — project overlays are checked
    against :data:`CATALOG_OVERRIDE_FORBIDDEN_KEYS` before they are merged, so
    a lifecycle block here always has framework provenance.
    """
    if not isinstance(catalog, dict):
        return
    for plugin_id, entry in catalog.items():
        if isinstance(entry, dict) and "lifecycle" in entry:
            _validate_lifecycle_block(str(plugin_id), entry["lifecycle"])
