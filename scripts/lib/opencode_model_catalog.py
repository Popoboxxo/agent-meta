"""OpenCode model catalog writer: runtime probe, format guard, hot-load (#1609).

IC-5 contract. Two jobs:

1. :func:`probe_runtime` — read the runtime catalog (``opencode models`` CLI,
   fallback: the project settings file), never raising.
2. :func:`hotload_provider_models` — write missing catalog models into the
   already-existing ``providers.<namespace>.models`` blocks of the project
   ``opencode.json(c)``, strictly opt-in via
   ``.meta-config/project.yaml: model-catalog-hotload: true``.

Design guards:

* **No dotted paths.** ``raw_id`` is *one* JSON key, even when it contains
  ``.``, ``/`` or ``:`` (``commandcode/agent.v2:beta`` →
  ``providers.commandcode.models["agent.v2:beta"]``). The helpers therefore
  touch the document directly; ``opencode_v2_config``'s ``_get_path``/
  ``_set_path``/``_delete_path`` never see a model pointer. Managed state keys
  are JSON pointers (``~`` → ``~0``, ``/`` → ``~1``).
* **Format guard, never a rewrite.** Only canonical JSON (byte-identical to
  the managed writer's serializer) is written. BOM, JSONC comments, trailing
  commas and any other formatting are documented skips.
* **Additive only.** Nothing is removed or reformatted (D7); a rollback is
  manual.
* **Default off.** Without the opt-in there is no file I/O at all.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from . import isolation
from .errors import SyncError
from .io import read_json_lenient, strip_jsonc_comments, write_checked
from .log import SyncLog
from .opencode_v2_config import build_managed_keys, opencode_state_path
from .provider_catalog import CatalogEntry, ProviderCatalog

#: CLI probed for the runtime catalog (P3; only stdout is read).
RUNTIME_COMMAND = "opencode"
#: Default subprocess timeout in seconds (P3).
RUNTIME_PROBE_TIMEOUT = 5.0
#: ``catalog-write-target`` prefix (IC-5 grammar).
WRITE_TARGET_PREFIX = "providers-models"
#: Managed-state namespace for the injected model keys (IC-5 step 9).
STATE_NAMESPACE = "model_catalog"

_JSON_SUFFIXES = (".json", ".jsonc")


class _Absent:
    """Sentinel for "key is not present" (mirrors the managed-writer sentinel)."""

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return "ABSENT"


_ABSENT = _Absent()


@dataclass
class RuntimeProbeResult:
    """Runtime catalog probe outcome (IC-5)."""

    models: list[tuple[str, str]] = field(default_factory=list)  # (namespace, raw)
    origin: str = "none"  # "cli" | "project-file" | "none"
    error: str | None = None


@dataclass
class HotloadResult:
    """Hot-write outcome (IC-5); every error string is ``"<code>: <message>"``."""

    enabled: bool
    provider: str
    written_ids: list[str] = field(default_factory=list)
    skipped_reason: str | None = None
    target_file: str | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# Provider entry resolution
# ---------------------------------------------------------------------------


def _provider_entry(
    provider_config: Mapping[str, Any], provider: str | None = None
) -> Mapping[str, Any]:
    """Return the provider entry for a bare entry or a provider registry.

    Callers pass either the already-resolved ``providers.<Name>`` block or the
    whole registry document (``{"providers": {<Name>: {...}}}``). When the
    framework provider name is known it resolves the named entry; a
    single-provider registry resolves without it. Anything else degrades to the
    document itself (the relevant keys are then simply absent and the writer
    reports a skip).
    """
    if not isinstance(provider_config, Mapping):
        return {}
    if provider:
        named = provider_config.get(provider)
        if isinstance(named, Mapping):
            return named
        providers = provider_config.get("providers")
        if isinstance(providers, Mapping):
            nested = providers.get(provider)
            if isinstance(nested, Mapping):
                return nested
    if "settings_file" in provider_config or "mcp-config" in provider_config:
        return provider_config
    providers = provider_config.get("providers")
    if isinstance(providers, Mapping) and len(providers) == 1:
        entry = next(iter(providers.values()))
        if isinstance(entry, Mapping):
            return entry
    return provider_config


def _json_settings_relpath(
    provider_config: Mapping[str, Any], provider: str | None = None
) -> str | None:
    """Return the project-relative JSON/JSONC settings path, or ``None``.

    ``settings_file`` wins when it ends in ``.json``/``.jsonc``; a name without
    any suffix is treated as JSONC (``opencode`` → ``opencode.jsonc``). Every
    other format falls back to ``mcp-config.committed-file`` with a JSON
    suffix. No file I/O — existence is checked by the caller.
    """
    entry = _provider_entry(provider_config, provider)
    settings_file = entry.get("settings_file")
    if isinstance(settings_file, str) and settings_file.strip():
        candidate = settings_file.strip()
        suffix = Path(candidate).suffix.lower()
        if suffix in _JSON_SUFFIXES:
            return candidate
        if suffix == "":
            return f"{candidate}.jsonc"
    mcp_config = entry.get("mcp-config")
    if isinstance(mcp_config, Mapping):
        committed = mcp_config.get("committed-file")
        if isinstance(committed, str) and committed.strip():
            candidate = committed.strip()
            if Path(candidate).suffix.lower() in _JSON_SUFFIXES:
                return candidate
    return None


def resolve_settings_target(
    project_root: Path,
    provider_config: Mapping[str, Any],
    *,
    provider: str | None = None,
) -> Path | None:
    """Return the existing project settings file, or ``None``.

    ``None`` covers both "no JSON target declared" and "declared but absent";
    :func:`hotload_provider_models` distinguishes the two for its skip codes.
    ``provider`` resolves the entry out of a full registry document (optional;
    a bare entry needs no name).
    """
    relpath = _json_settings_relpath(provider_config, provider)
    if relpath is None:
        return None
    path = Path(project_root) / relpath
    return path if path.exists() else None


# ---------------------------------------------------------------------------
# Runtime probe (P3)
# ---------------------------------------------------------------------------


def probe_runtime(
    project_root: Path,
    provider_config: Mapping[str, Any],
    *,
    timeout: float = RUNTIME_PROBE_TIMEOUT,
    command: str | None = None,
) -> RuntimeProbeResult:
    """Probe the runtime catalog: CLI first, project file second, never raise.

    ``opencode models`` is parsed line-wise and split at the **first** ``/``
    (P3). Unparseable/empty lines are skipped. Without a usable CLI the
    project settings file (``providers.<ns>.models``) is read; without both
    the result is ``origin="none"`` with ``error="no runtime catalog"``.

    ``command`` is the runtime CLI name from the adapter configuration
    (``model-catalog.adapters.<id>.command``); ``None`` means the default
    :data:`RUNTIME_COMMAND`.
    """
    models = _probe_cli_models(Path(project_root), timeout, command)
    if models:
        return RuntimeProbeResult(models=models, origin="cli", error=None)
    file_models = _probe_project_file(Path(project_root), provider_config)
    if file_models:
        return RuntimeProbeResult(models=file_models, origin="project-file", error=None)
    return RuntimeProbeResult(models=[], origin="none", error="no runtime catalog")


def _tmp_env_or_none(project_root: Path) -> dict[str, str] | None:
    """Pin the child process temp vars to the project sink (AC-21/IC-18).

    Best effort: a missing/disabled/unreadable tmp-sink configuration yields
    ``None`` (the probe then inherits the parent environment). The helper name
    deliberately carries the ``tmp_env`` token — the consistency check resolves
    the pin through it.
    """
    try:
        from .config import load_config
        from .tmp_paths import resolve_tmp_paths, tmp_env

        config_path = project_root / ".meta-config" / "project.yaml"
        config = load_config(config_path) if config_path.exists() else {}
        return tmp_env(resolve_tmp_paths(project_root, config), dict(os.environ))
    except Exception:  # noqa: BLE001 - probe must never fail on env setup
        return None


def _probe_cli_models(
    project_root: Path, timeout: float, command: str | None = None
) -> list[tuple[str, str]]:
    """Run ``<command> models``; return parsed ``(namespace, raw)`` pairs."""
    command_name = (command or RUNTIME_COMMAND).strip() or RUNTIME_COMMAND
    executable = shutil.which(command_name)
    if not executable:
        return []
    env = _tmp_env_or_none(project_root)
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [executable, "models"],
            timeout=timeout,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if completed.returncode != 0:
        return []
    return _parse_runtime_lines(completed.stdout or "")


def _parse_runtime_lines(text: str) -> list[tuple[str, str]]:
    """Parse ``<namespace>/<raw>`` lines, skipping anything unparseable (P3)."""
    models: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in text.splitlines():
        if not line or any(char.isspace() for char in line):
            continue  # empty or leading/inline whitespace → not a model line
        if "/" not in line:
            continue
        namespace, raw_id = line.split("/", 1)
        if not namespace or not raw_id:
            continue
        key = (namespace, raw_id)
        if key in seen:
            continue
        seen.add(key)
        models.append(key)
    return models


def _probe_project_file(
    project_root: Path, provider_config: Mapping[str, Any]
) -> list[tuple[str, str]]:
    """Read ``providers.<ns>.models`` keys from the project settings file."""
    path = resolve_settings_target(project_root, provider_config)
    if path is None:
        return []
    document = read_json_lenient(path)
    if not isinstance(document, Mapping):
        return []
    providers = document.get("providers")
    if not isinstance(providers, Mapping):
        return []
    models: list[tuple[str, str]] = []
    for namespace, block in providers.items():
        if not isinstance(block, Mapping):
            continue
        models_block = block.get("models")
        if not isinstance(models_block, Mapping):
            continue
        for raw_id in models_block.keys():
            models.append((str(namespace), str(raw_id)))
    return models


# ---------------------------------------------------------------------------
# JSON-pointer helpers (never dotted paths)
# ---------------------------------------------------------------------------


def _pointer_escape(token: str) -> str:
    """Escape one JSON-pointer token (RFC 6901: ``~`` → ``~0``, ``/`` → ``~1``)."""
    return str(token).replace("~", "~0").replace("/", "~1")


def _model_pointer(namespace: str, raw_id: str) -> str:
    """Return the managed-state key for one injected model."""
    return f"/providers/{_pointer_escape(namespace)}/models/{_pointer_escape(raw_id)}"


def _get_model_pointer(
    document: Mapping[str, Any], namespace: str, raw_id: str
) -> object:
    """Return the model object at ``providers.<ns>.models.<raw>`` or ``_ABSENT``."""
    providers = document.get("providers")
    if not isinstance(providers, Mapping):
        return _ABSENT
    block = providers.get(namespace)
    if not isinstance(block, Mapping):
        return _ABSENT
    models = block.get("models")
    if not isinstance(models, Mapping):
        return _ABSENT
    return models.get(raw_id, _ABSENT)


def _set_model_pointer(
    document: dict, namespace: str, raw_id: str, value: object
) -> bool:
    """Set ``providers.<ns>.models.<raw>`` where ``raw_id`` is ONE key.

    Returns ``False`` (document untouched) when the provider block or the
    models container is not an object: that shape is user data and replacing it
    to reach a model key would destroy it. A missing ``models`` container inside
    an existing provider block is created (the block is the write precondition).
    """
    providers = document.get("providers")
    if not isinstance(providers, dict):
        return False
    block = providers.get(namespace)
    if not isinstance(block, dict):
        return False
    models = block.get("models")
    if models is None:
        models = block["models"] = {}
    if not isinstance(models, dict):
        return False
    models[raw_id] = value
    return True


# ---------------------------------------------------------------------------
# Write target grammar (IC-5)
# ---------------------------------------------------------------------------


def _parse_write_targets(
    provider_config: Mapping[str, Any], provider: str | None = None
) -> tuple[list[str | None], str | None]:
    """Parse ``catalog-write-target`` into namespace selectors.

    ``None`` is the "all ``catalog-namespaces``" selector; a string is one
    allowlist entry. Accepts a YAML list or one comma-separated string. Returns
    ``(selectors, invalid_token)``; an invalid token skips the whole run.
    """
    raw = _provider_entry(provider_config, provider).get("catalog-write-target")
    tokens: list[str] = []
    if isinstance(raw, str):
        tokens = [token.strip() for token in raw.split(",")]
    elif isinstance(raw, (list, tuple)):
        for token in raw:
            if not isinstance(token, str):
                return [], str(token)
            tokens.append(token.strip())
    elif raw is None:
        return [], None
    else:
        return [], str(raw)

    selectors: list[str | None] = []
    for token in tokens:
        if not token:
            continue
        if token == WRITE_TARGET_PREFIX:
            selectors.append(None)
            continue
        if token.startswith(f"{WRITE_TARGET_PREFIX}:"):
            namespace = token.split(":", 1)[1].strip()
            if namespace:
                selectors.append(namespace)
                continue
        return [], token
    return selectors, None


def _target_namespaces(
    selectors: Sequence[str | None],
    provider_config: Mapping[str, Any],
    provider: str | None = None,
) -> tuple[list[str], list[str]]:
    """Resolve selectors into namespace order plus skip reasons.

    ``None`` selects every ``catalog-namespaces`` entry; allowlist entries are
    intersected in ``catalog-namespaces`` order (first occurrence). An
    allowlisted namespace that is not configured is a skip, never a write.
    """
    raw = _provider_entry(provider_config, provider).get("catalog-namespaces")
    configured: list[str] = []
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, str) and item and item not in configured:
                configured.append(item)

    if not selectors:
        return list(configured), []
    if any(selector is None for selector in selectors):
        return list(configured), []

    allowlist = [selector for selector in selectors if selector is not None]
    skips = [
        f"namespace not configured: {namespace}"
        for namespace in allowlist
        if namespace not in configured
    ]
    namespaces = [namespace for namespace in configured if namespace in allowlist]
    return namespaces, skips


# ---------------------------------------------------------------------------
# Model object (P2)
# ---------------------------------------------------------------------------


def _model_value(
    *,
    name: str,
    context_length: int | None,
    output_limit: int | None,
    input_cost: float | None,
    output_cost: float | None,
) -> dict[str, Any]:
    """Build the OpenCode model object (P2/OQ-2).

    ``{"name": <display name>}`` is always valid. ``limit`` requires **both**
    ``context`` and ``output``; ``cost`` requires **both** ``input`` and
    ``output``. A missing partner drops the block.
    """
    value: dict[str, Any] = {"name": name}
    if context_length is not None and output_limit is not None:
        value["limit"] = {"context": context_length, "output": output_limit}
    if input_cost is not None and output_cost is not None:
        value["cost"] = {"input": input_cost, "output": output_cost}
    return value


def _entry_value(entry: CatalogEntry) -> dict[str, Any]:
    """P2 value for one catalog entry (``CatalogEntry`` carries no output limit)."""
    return _model_value(
        name=entry.name or entry.raw_id,
        context_length=entry.context_length,
        output_limit=None,
        input_cost=entry.input_cost,
        output_cost=entry.output_cost,
    )


# ---------------------------------------------------------------------------
# Format guard (IC-5 step 6)
# ---------------------------------------------------------------------------


def _format_guard(
    text: str, document: Mapping[str, Any] | None
) -> tuple[str | None, str | None]:
    """Return ``(canonical_content, skip_reason)`` for the current file text.

    Order is binding (IC-5 table): unparseable → BOM → JSONC comments →
    trailing comma → non-canonical. ``canonical_content`` is the serializer
    output used for the byte-identical write.
    """
    if document is None:
        return None, "unparseable settings file"
    if text.startswith("\ufeff"):
        return None, "bom-present"
    if strip_jsonc_comments(text) != text:
        return None, "jsonc-comments-present"
    if re.search(r",\s*[}\]]", text):
        return None, "trailing-comma-present"
    canonical = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if canonical != text:
        return None, "formatting-not-canonical"
    return canonical, None


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------


def _state_path(project_root: Path, provider_config: Mapping[str, Any]) -> Path:
    """Owner state file, routed through ``safe_path`` (never outside the root)."""
    owner_path = opencode_state_path(project_root, _provider_entry(provider_config))
    return isolation.safe_path(project_root, str(owner_path.relative_to(project_root)))


def _read_catalog_state(state_path: Path) -> dict[str, Any]:
    """Read the ``model_catalog`` namespace of the shared state file."""
    if not state_path.exists():
        return {}
    data = read_json_lenient(state_path)
    if not isinstance(data, Mapping):
        return {}
    namespace = data.get(STATE_NAMESPACE)
    return dict(namespace) if isinstance(namespace, Mapping) else {}


# ---------------------------------------------------------------------------
# Hot-load
# ---------------------------------------------------------------------------


def _add_skip(skips: list[str], reason: str) -> None:
    """Append a skip reason once (stable order, no duplicates)."""
    if reason not in skips:
        skips.append(reason)


def _result(
    provider: str,
    *,
    written_ids: list[str] | None = None,
    skipped_reason: str | None = None,
    target_file: str | None = None,
    error: str | None = None,
) -> HotloadResult:
    """Build an enabled ``HotloadResult`` with the shared skip/error grammar."""
    return HotloadResult(
        enabled=True,
        provider=provider,
        written_ids=list(written_ids or []),
        skipped_reason=skipped_reason,
        target_file=target_file,
        error=error,
    )


def hotload_provider_models(
    project_root: Path,
    provider: str,
    provider_config: Mapping[str, Any],
    catalogs: Sequence[ProviderCatalog],
    *,
    project_config: Mapping[str, Any] | None = None,
    log: SyncLog | None = None,
    backup: Callable[[Path], str] | None = None,
) -> HotloadResult:
    """Inject missing catalog models into ``providers.<ns>.models`` (IC-5).

    Opt-in gate first: without ``model-catalog-hotload: true`` the result is
    ``enabled=False`` and no file is touched. Otherwise the target file, the
    format guard, the project-option ownership and the existing provider blocks
    are checked; only missing ids are added, in one ``write_checked`` call.
    """
    if not isinstance(project_config, Mapping) or project_config.get(
        "model-catalog-hotload"
    ) is not True:
        return HotloadResult(enabled=False, provider=provider, written_ids=[])

    entry = _provider_entry(provider_config, provider)

    # Step 2/3: write target + namespace set.
    selectors, invalid = _parse_write_targets(entry, provider)
    if invalid is not None:
        return _result(provider, skipped_reason=f"invalid write target: {invalid}")
    if not selectors:
        return _result(provider, skipped_reason="no write target declared")
    namespaces, skips = _target_namespaces(selectors, entry, provider)
    if not namespaces:
        return _result(provider, skipped_reason="; ".join(skips) or None)

    catalog = next(
        (item for item in catalogs if item.provider == provider), None
    )
    if catalog is None:
        skips.append(f"no-catalog: {provider}")
        return _result(provider, skipped_reason="; ".join(skips))

    # Step 5/6: target resolution + format guard (read-only until the write).
    relpath = _json_settings_relpath(entry)
    if relpath is None:
        return _result(provider, skipped_reason="unsupported settings format")
    target = Path(project_root) / relpath
    if not target.exists():
        return _result(
            provider,
            skipped_reason="; ".join(skips + ["no settings file"]),
            target_file=relpath,
        )
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return _result(
            provider, skipped_reason="unparseable settings file", target_file=relpath
        )
    document = read_json_lenient(target)
    if not isinstance(document, dict):
        return _result(
            provider, skipped_reason="unparseable settings file", target_file=relpath
        )
    canonical, guard_skip = _format_guard(text, document)
    if guard_skip is not None:
        return _result(
            provider,
            skipped_reason="; ".join(skips + [guard_skip]),
            target_file=relpath,
        )

    # Step 7: a project option owning the whole provider block wins.
    managed = build_managed_keys(
        dict(project_config), provider, entry, Path(project_root)
    )
    providers = document.get("providers")
    providers = providers if isinstance(providers, dict) else {}
    writable: list[str] = []
    for namespace in namespaces:
        owned = any(
            path == f"providers.{namespace}"
            or path.startswith(f"providers.{namespace}.")
            for path in managed
        )
        if owned:
            _add_skip(skips, "provider-owned-by-project-option")
            continue
        # Step 4: only existing provider blocks are written.
        if not isinstance(providers.get(namespace), dict):
            _add_skip(skips, f"provider-block-missing: {namespace}")
            continue
        writable.append(namespace)

    pending: list[tuple[str, CatalogEntry, dict[str, Any]]] = []
    for namespace in writable:
        models_block = providers[namespace].get("models")
        models_block = models_block if isinstance(models_block, dict) else {}
        for catalog_entry in catalog.models:
            if catalog_entry.provider != namespace:
                continue
            if catalog_entry.hidden or catalog_entry.deprecated:
                continue
            if catalog_entry.raw_id in models_block:
                continue
            pending.append((namespace, catalog_entry, _entry_value(catalog_entry)))

    # Step 8: ids the runtime already serves are not injected either.
    runtime_keys: set[tuple[str, str]] = set()
    if pending:
        probe = probe_runtime(
            Path(project_root),
            entry,
            timeout=RUNTIME_PROBE_TIMEOUT,
        )
        if probe.origin == "cli":
            runtime_keys = set(probe.models)
    pending = [
        item for item in pending if (item[0], item[1].raw_id) not in runtime_keys
    ]

    if not pending:
        return _result(
            provider,
            skipped_reason="; ".join(skips) or None,
            target_file=relpath,
        )

    written_ids: list[str] = []
    state_updates: dict[str, Any] = {}
    for namespace, catalog_entry, value in pending:
        if not _set_model_pointer(document, namespace, catalog_entry.raw_id, value):
            continue
        written_ids.append(catalog_entry.id)
        state_updates[_model_pointer(namespace, catalog_entry.raw_id)] = {
            "value": value,
            "prior": None,
            "prior_absent": True,
            "id": catalog_entry.id,
        }

    if not written_ids:
        return _result(
            provider,
            skipped_reason="; ".join(skips) or "model-block-not-object",
            target_file=relpath,
        )

    content = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    try:
        if backup is not None:
            backup(target)
        write_checked(
            target,
            content,
            log or SyncLog(),
            relpath,
            allow_secrets=bool(project_config.get("allow-committed-secrets", False)),
            config=dict(project_config),
        )
    except SyncError as exc:
        return _result(
            provider,
            skipped_reason="; ".join(skips) or None,
            target_file=relpath,
            error=f"secret-scan-failed: {exc}",
        )
    except OSError as exc:
        return _result(
            provider,
            skipped_reason="; ".join(skips) or None,
            target_file=relpath,
            error=f"write-failed: {exc}",
        )

    state_path = _state_path(Path(project_root), entry)
    state = _read_catalog_state(state_path)
    state.update(state_updates)
    try:
        isolation._write_state(state_path, state, False, STATE_NAMESPACE)
    except OSError as exc:  # bookkeeping only — the model keys are written
        (log or SyncLog()).warning(
            f"model-catalog state not written ({state_path.name}): {exc}"
        )

    return _result(
        provider,
        written_ids=written_ids,
        skipped_reason="; ".join(skips) or None,
        target_file=relpath,
    )
