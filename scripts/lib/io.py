"""I/O helpers for loading YAML/JSON config files and writing them atomically.

Module layout (Issue #1358 split): the YAML loader and its parse cache live
in the leaf module ``lib.yaml_cache``; the domain error types live in the leaf
module ``lib.errors``. This module imports both and *re-exports the moved
production names* (public loader API and the cache internals tests read), so
the 100+ existing ``from .io import SyncError / load_yaml_file /
invalidate_yaml_cache`` call sites keep working without touching them.

The test-only hooks of the cache (``clear_cache``, ``cache_masters``,
``stats``, ``snapshot_masters``, ``snapshots``) live in
``lib.yaml_cache._testing`` and are deliberately NOT re-exported here
(Issue #1360).

Import direction is strictly one-way (guarded by
``tests/test_import_acyclicity.py`` and ``tests/test_yaml_cache_module.py``)::

    lib.errors <- lib.yaml_cache <- lib.io

``lib.yaml_cache`` imports nothing from ``lib.io`` — neither at module level
nor lazily. That is also why ``SyncError``/``SyncConfigError`` were moved out
of this module into ``lib.errors`` instead of staying here and being imported
lazily by ``yaml_cache``: a back-import from the cache module into ``io``
would be exactly the cycle this split must avoid, and a cache module is the
wrong home for domain errors anyway.
"""
from __future__ import annotations

import contextlib
import copy as _copy
import hashlib
import json
import os
import stat
import subprocess
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import SyncConfigError, SyncError
from .yaml_cache import (  # noqa: F401 - re-exported for existing callers
    _SAFE_LOADER,
    _YAML_AVAILABLE,
    _YAML_CACHE_EXCLUDE_BASENAMES,
    _YAML_CACHE_EXCLUDE_DIR_NAMES,
    _YAML_CACHE_LOCK,
    _YAML_CACHE_MAX,
    _YAML_PARSE_CACHE,
    _DefaultT,
    _loader_fail,
    _parse_yaml_cached,
    _parse_yaml_file,
    _select_safe_loader,
    _validate_on_error,
    _yaml,
    _yaml_error_location,
    _yaml_stat_fingerprint,
    invalidate_yaml_cache,
    load_yaml_cached,
    load_yaml_file,
    yaml_safe_load,
)

if TYPE_CHECKING:
    from .log import SyncLog

__all__ = [
    # Domain errors (defined in lib.errors, re-exported here).
    "SyncError",
    "SyncConfigError",
    # YAML loading + parse cache (defined in lib.yaml_cache).
    "yaml_safe_load",
    "load_yaml_file",
    "load_yaml_cached",
    "invalidate_yaml_cache",
    # JSON loading and file writing (defined here).
    "load_json_file",
    "write_atomic",
    "write_checked",
    "strip_jsonc_comments",
    "strip_trailing_commas",
    "read_json_lenient",
    "content_hash",
    "is_unchanged",
    # Dry-run measurement overlay (#1475).
    "dry_run_overlay",
    "dry_run_pending_json",
    "dry_run_pending_removal",
    "dry_run_pending_text",
    "dry_run_pending_writes",
    "is_absent_ignored_target",
    "pending_json",
    "pending_text",
    "record_pending",
    "record_pending_removal",
    "yaml_document_text",
]


# ---------------------------------------------------------------------------
# Dry-run overlay: would-be file state (#1475)
# ---------------------------------------------------------------------------
#: The *would-be file state* of a dry run: the content it would write and the
#: paths it would remove. ``write_checked`` records writes instead of touching
#: the filesystem, because a caller may have to compute "what would the
#: generated state be" without writing -- the rebaseline helper's check-only
#: sync measurement needs exactly that for the two hash sidecars, whose own
#: capture stages are no-ops in dry-run mode.
#:
#: Modelling writes *only* is not enough (it was the design flaw behind #1475):
#:
#: * sequential read-modify-write loops (``context.py``'s per-provider
#:   ``_record_static_hash``) must see their own earlier write, or every call
#:   rebuilds the payload from the unchanged on-disk baseline and only the last
#:   entry survives ("last write wins" per path);
#: * files the run would CREATE are invisible unless the enumeration unions the
#:   pending writes with the on-disk managed index;
#: * files the run would DELETE are invisible unless removals are recorded;
#: * a delta built from a partial "would-be" set against a full baseline reports
#:   the missing part as deletion.
#:
#: Scope: only a caller that explicitly opens :func:`dry_run_overlay` sees the
#: recorded state, and the state is process-global by necessity -- the sync
#: pipeline is a single process with many writer modules holding their own
#: ``from .io import write_checked`` binding. ``dry_run_overlay`` saves the
#: previous state and restores it on exit, so a *nested* overlay is fully
#: isolated from its enclosing one (inner recordings never reach the outer
#: state) and the enclosing state becomes active again afterwards. Two
#: genuinely interleaved overlays in one process would each see only whichever
#: state was installed most recently -- the framework never does that (the sync
#: pipeline is strictly sequential), and no caller relies on sharing. The
#: would-be file state is per-run state, never a cache: nothing outside the
#: ``with`` block reads it.
class _DryRunState:
    """Would-be file state of one dry run: ``writes`` and ``removals``."""

    __slots__ = ("writes", "removals")

    def __init__(self) -> None:
        self.writes: dict[Path, str] = {}
        self.removals: set[Path] = set()


_DRY_RUN_STATE: "_DryRunState | None" = None


@contextlib.contextmanager
def dry_run_overlay():
    """Collect the would-be file state of a dry run, for the duration of a block.

    Usage::

        with dry_run_overlay() as pending:
            run_the_dry_run()
        changed = pending_text(pending, some_path) != on_disk_text

    Recording happens in :func:`write_checked` for ``dry_run=True`` calls and in
    :func:`record_pending` / :func:`record_pending_removal` for writers that
    bypass it. The overlay never changes what a dry run does -- it only observes
    the state that would otherwise be discarded. The state installed before this
    block is saved and restored on exit: nothing recorded inside reaches the
    enclosing overlay, and the enclosing state is active again afterwards.
    """
    global _DRY_RUN_STATE
    previous = _DRY_RUN_STATE
    state = _DryRunState()
    _DRY_RUN_STATE = state
    try:
        yield state
    finally:
        _DRY_RUN_STATE = previous


def _resolve_overlay_key(path) -> Path | None:
    """Absolute, symlink-resolved key for the overlay (``None`` on failure)."""
    try:
        return Path(path).resolve()
    except OSError:  # pragma: no cover - defensive, e.g. unmountable paths
        return None


def _overlay_writes(pending) -> dict[Path, str]:
    """The write mapping of an overlay state (a plain dict is accepted too)."""
    writes = getattr(pending, "writes", None)
    return writes if isinstance(writes, dict) else (pending or {})


def _overlay_removals(pending) -> set:
    removals = getattr(pending, "removals", None)
    return removals if isinstance(removals, set) else set()


def record_pending(path, content) -> None:
    """Record the content a dry run *would* write to *path* (no-op otherwise).

    A removal recorded earlier for the same path is superseded: the pipeline
    would end with the file present.
    """
    if _DRY_RUN_STATE is None or not isinstance(content, str):
        return
    key = _resolve_overlay_key(path)
    if key is None:
        return
    _DRY_RUN_STATE.removals.discard(key)
    _DRY_RUN_STATE.writes[key] = content


def record_pending_removal(path) -> None:
    """Record that a dry run *would* remove *path* (no-op outside an overlay).

    Supersedes an earlier pending write for the same path: the run would end
    with the file gone.
    """
    if _DRY_RUN_STATE is None:
        return
    key = _resolve_overlay_key(path)
    if key is None:
        return
    _DRY_RUN_STATE.writes.pop(key, None)
    _DRY_RUN_STATE.removals.add(key)


def pending_text(pending, path) -> str | None:
    """The text *pending* holds for *path* (``None`` when not recorded/removed)."""
    writes = _overlay_writes(pending)
    if not writes:
        return None
    key = _resolve_overlay_key(path)
    return None if key is None else writes.get(key)


def overlay_snapshot(pending) -> tuple[dict[Path, str], set]:
    """``(writes, removals)`` of an overlay state, as plain copies.

    Public read access for consumers that only *observe* an overlay (the
    coverage invariant of #1475): passing the state around already requires
    knowing its two attributes, so a public snapshot is the honest interface --
    a plain ``{Path: text}`` mapping is accepted too (``removals`` is empty
    then), mirroring :func:`pending_text`.
    """
    return dict(_overlay_writes(pending)), set(_overlay_removals(pending))


def dry_run_pending_text(path) -> str | None:
    """The content the active :class:`dry_run_overlay` would write to *path*."""
    return pending_text(_DRY_RUN_STATE, path)


def dry_run_pending_removal(path) -> bool:
    """True when the active overlay records *path* as would-be removed."""
    removals = _overlay_removals(_DRY_RUN_STATE)
    if not removals:
        return False
    key = _resolve_overlay_key(path)
    return key is not None and key in removals


def dry_run_pending_writes() -> dict[Path, str]:
    """The would-be writes of the active overlay (empty without an overlay)."""
    return dict(_overlay_writes(_DRY_RUN_STATE))


def pending_json(pending, path) -> dict | None:
    """The JSON payload *pending* holds for *path*; ``None`` when absent/invalid.

    Lets a hash-sidecar reader prefer the would-be payload while a dry run is
    being measured (#1475) without duplicating the overlaid-JSON plumbing.
    """
    text = pending_text(pending, path)
    if not isinstance(text, str):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def dry_run_pending_json(path) -> dict | None:
    """The JSON payload the active dry-run overlay would write to *path*."""
    return pending_json(_DRY_RUN_STATE, path)


def _normalize_enabled_config(raw) -> dict:
    """Normalize a project activation config to dict format.

    Accepts both the flat list shorthand ['name-a', 'name-b'] (alias for
    {'name-a': {'enabled': True}, 'name-b': {'enabled': True}}) and the
    canonical dict form {'name': {'enabled': True|False, ...}}. Shared by
    every registry with this activation shape (external-skills, external-
    tools, ...) — previously duplicated verbatim in each.
    """
    if isinstance(raw, list):
        return {name: {"enabled": True} for name in raw}
    if isinstance(raw, dict):
        return raw
    return {}


def _deep_merge(dict1: dict, dict2: dict) -> dict:
    """Recursively merge dict2 into dict1. Mutates and returns dict1.

    Shared by every registry loader that layers project overrides onto a
    framework default (mcp.py, external_tools.py, ...) — previously
    duplicated verbatim in each.
    """
    for k, v in dict2.items():
        if isinstance(v, dict) and k in dict1 and isinstance(dict1[k], dict):
            _deep_merge(dict1[k], v)
        else:
            dict1[k] = v
    return dict1


def _load_yaml_or_json(*paths: Path) -> tuple[dict, Path]:
    """Load the first existing file from paths (YAML or JSON). Returns (data, used_path).

    Accepts 1..N paths tried in order — first existing file wins.
    Preferred path (for "not found" return) is always paths[0].
    """
    preferred = paths[0]
    for path in paths:
        if not path.exists():
            continue
        if path.suffix.lower() in (".yaml", ".yml"):
            if not _YAML_AVAILABLE:
                print(f"WARNING: PyYAML not installed, skipping {path.name}.", file=sys.stderr)
                continue
            try:
                data = _parse_yaml_cached(path)
            except _yaml.YAMLError as exc:
                raise SyncError(f"Invalid YAML in '{path}': {exc}") from exc
            from_master = True
        else:
            from_master = False
            try:
                with path.open(encoding="utf-8") as f:
                    data = json.load(f)
            except json.JSONDecodeError as exc:
                raise SyncError(f"Invalid JSON in '{path}': {exc}") from exc
        # Every caller immediately does data.get(...) — a top-level list or
        # scalar would blow up there with an opaque AttributeError instead.
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise SyncError(
                f"Invalid config '{path}': expected a mapping at the top level, "
                f"got {type(data).__name__}."
            )
        # Callers mutate the result: never hand out the shared cache master.
        return (_copy.deepcopy(data) if from_master else data), path
    return {}, preferred  # none found — return empty + preferred path


def load_json_file(
    path: Path,
    *,
    on_error: str = "raise",
    default: "dict | list | _DefaultT | None" = None,
    log: SyncLog | None = None,
) -> "dict | list | _DefaultT | None":
    """Load a single known-path JSON file (Issue #479).

    Same ``on_error`` contract as `load_yaml_file` (missing file → ``default``,
    ``"raise"``/``"default"``/``"warn"`` for OSError/UnicodeDecodeError/
    JSONDecodeError). Unlike
    the YAML loader there is no mapping check — JSON lists/scalars are
    legitimate documents and are returned as-is. An empty file raises
    JSONDecodeError (JSON has no empty-document concept).

    Args:
        path: JSON file to load.
        on_error: One of ``"raise"``, ``"default"``, ``"warn"``.
        default: Failure/missing-file fallback, returned exactly as passed.
        log: SyncLog for ``on_error="warn"`` (ignored otherwise).

    Returns:
        Parsed JSON document, or ``default``.
    """
    _validate_on_error(on_error)
    if not path.exists():
        return default
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except OSError as exc:
        return _loader_fail(on_error, f"Cannot read JSON file '{path}': {exc}", default, log)
    except UnicodeDecodeError as exc:
        return _loader_fail(
            on_error,
            f"Cannot decode JSON file '{path}' as UTF-8: {exc}",
            default,
            log,
        )
    except json.JSONDecodeError as exc:
        return _loader_fail(
            on_error,
            f"Invalid JSON in '{path}' (line {exc.lineno}, col {exc.colno}): {exc.msg}",
            default,
            log,
        )


def strip_jsonc_comments(text: str) -> str:
    """Remove // line comments from JSONC text without touching string values.

    A regex cannot do this safely: a string value may legitimately contain
    ``//`` (a URL, a regex, a path), and a quote-excluding pattern truncates
    the line instead — silently corrupting the document (issue #474). This
    walks the text once, tracking whether the cursor is inside a quoted
    string, and only strips ``//`` runs found outside one.
    """
    out: list[str] = []
    in_string = False
    escape = False
    i = 0
    length = len(text)
    while i < length:
        char = text[i]
        if escape:
            out.append(char)
            escape = False
        elif char == "\\":
            out.append(char)
            escape = in_string  # backslash only escapes inside a string
        elif char == '"':
            out.append(char)
            in_string = not in_string
        elif not in_string and char == "/" and i + 1 < length and text[i + 1] == "/":
            # Drop everything up to (but not including) the line break, so
            # line structure — and therefore JSON error line numbers — survive.
            while i < length and text[i] != "\n":
                i += 1
            continue
        else:
            out.append(char)
        i += 1
    return "".join(out)


def strip_trailing_commas(text: str) -> str:
    """Remove trailing commas before ``}`` / ``]`` without touching string values.

    A regex cannot do this safely: a string value may legitimately contain
    ``",}"`` (e.g. a JSON fragment stored as a string), and a text-wide
    ``,\\s*([}\\]])`` substitution silently deletes that comma and corrupts the
    document (#1593). This walks the text once, tracking whether the cursor is
    inside a quoted string, and only drops a comma found outside one when the
    next non-whitespace character closes an object or array.
    """
    out: list[str] = []
    in_string = False
    escape = False
    i = 0
    length = len(text)
    while i < length:
        char = text[i]
        if escape:
            out.append(char)
            escape = False
        elif char == "\\":
            out.append(char)
            escape = in_string  # backslash only escapes inside a string
        elif char == '"':
            out.append(char)
            in_string = not in_string
        elif not in_string and char == ",":
            j = i + 1
            while j < length and text[j] in " \t\r\n":
                j += 1
            if not (j < length and text[j] in "}]"):
                out.append(char)
        else:
            out.append(char)
        i += 1
    return "".join(out)


def read_json_lenient(path: Path) -> dict | list | str | int | float | bool | None:
    """Read a JSON file, tolerating JSONC-style // comments, trailing commas and a BOM.

    Settings files like opencode.json(c) are JSONC: full-line and inline
    // comments plus trailing commas left behind after commenting out entries.
    Returns None when the file cannot be parsed even after cleanup.
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    stripped = strip_jsonc_comments(text)
    stripped = strip_trailing_commas(stripped)
    try:
        return json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        return None


#: Warn-once state for the test-only fsync opt-out (C5); reset per test by an
#: autouse fixture in ``tests/conftest.py``. The lock makes "exactly one line
#: per process" hold across threads (admin-server uses ThreadingHTTPServer).
_FSYNC_WARNED = False
_FSYNC_WARN_LOCK = threading.Lock()


def _fsync_enabled() -> bool:
    """False only for the exact env value ``AGENT_META_FSYNC=0`` (read per call).

    On the first skipped fsync per process one ``[perf]`` stderr line is
    emitted, so an accidental opt-out in a non-test run is visible.
    """
    global _FSYNC_WARNED
    if os.environ.get("AGENT_META_FSYNC") != "0":
        return True
    with _FSYNC_WARN_LOCK:
        if not _FSYNC_WARNED:
            _FSYNC_WARNED = True
            sys.stderr.write("[perf] fsync disabled via AGENT_META_FSYNC=0\n")
    return False


def write_atomic(path: Path, content: str, mode: str = "w", *, private: bool = False) -> None:
    """Write content to path atomically via temp file + os.replace() (#573).

    A plain ``path.write_text()`` truncates the target file in place — a
    process crash/kill/OS-interrupt mid-write leaves a corrupted (partial or
    empty) file behind. This writes to a temp file in the same directory
    (guaranteeing the same filesystem, required for ``os.replace`` to be
    atomic) and only swaps it into place once the write has fully
    succeeded and been flushed (``os.fsync``) to disk. Durability is the
    default. The test-only opt-out ``AGENT_META_FSYNC=0`` (exact value) skips
    the fsync -- never set it outside tests/scenarios; atomicity
    (``os.replace``) is preserved either way. On any failure the original file
    is left untouched and the temp file is cleaned up.

    No newline translation is applied to text output: it is opened with
    ``newline="\\n"``, so a literal ``\\n`` in ``content`` is written as a
    single LF byte instead of being translated to ``os.linesep`` during
    encoding. Callers are responsible for supplying LF-normalised content;
    any ``\\r\\n``/``\\r`` already present in ``content`` is passed through
    verbatim. This prevents the Windows failure mode where in text mode Python
    otherwise translates ``\\n`` to ``os.linesep``, so every synced file
    (deployed hook scripts in particular) would land with CRLF and fail at
    runtime with ``$'\\r': command not found``. The binary branch
    (``mode="wb"``) is untouched and writes ``bytes`` verbatim.

    mode: "w" (text, default) or "wb" (binary).

    File mode (#1155): an existing target keeps its permission bits (an
    0755 hook stays executable); a new file gets ``0o666 & ~umask`` like a
    plain ``open()``. ``private=True`` always yields ``0o600`` — use it for
    files that may carry secrets (env scripts, local provider configs).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    binary = "b" in mode
    try:
        keep_mode = None if private else stat.S_IMODE(os.stat(path).st_mode)
    except OSError:
        keep_mode = None
    # os.open applies the umask itself (no racy os.umask() probe); flags
    # mirror tempfile.mkstemp (exclusive, no symlink follow, binary on Windows).
    flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL
             | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    tmp_name = str(path.parent / f".{path.name}.{os.urandom(8).hex()}.tmp")
    fd = os.open(tmp_name, flags, 0o600 if private else 0o666)
    open_kwargs = {} if binary else {"encoding": "utf-8", "newline": "\n"}
    try:
        with os.fdopen(fd, "wb" if binary else "w", **open_kwargs) as f:
            f.write(content)
            f.flush()
            if _fsync_enabled():
                os.fsync(f.fileno())
        if keep_mode is not None:
            os.chmod(tmp_name, keep_mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    # Cache invalidation runs AFTER the atomic swap and OUTSIDE the write
    # try/except (#1594): the write already succeeded, so a cache failure must
    # neither be reported as a write error nor trigger the temp-file cleanup
    # path for a file that no longer exists. ``invalidate_yaml_cache`` is
    # documented as never raising; this guard only covers a replaced/broken
    # implementation (tests monkeypatch it).
    #
    # Module-global lookup on purpose (a re-exported name, not a captured
    # local): tests monkeypatch ``lib_io.invalidate_yaml_cache`` and expect
    # ``write_atomic`` to honour it (e.g. to prove the stat key alone
    # detects a replaced file). Keep the indirection — Issue #1358.
    try:
        invalidate_yaml_cache(path)
    except Exception:  # noqa: BLE001 - cache is best-effort, the file is on disk
        pass


def _str_presenter(dumper, value):
    """Force block-literal style for multi-line strings (issue #717)."""
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


#: One dumper subclass per yaml module: the class is immutable after setup, so
#: re-creating it on every dump was pure overhead (ID 139).
_MULTILINE_DUMPER_CACHE: dict[object, type] = {}


def _multiline_safe_dumper(yaml_module) -> type:
    """The ``_MultilineSafeDumper`` subclass for *yaml_module*, built once."""
    dumper_cls = _MULTILINE_DUMPER_CACHE.get(yaml_module)
    if dumper_cls is None:
        dumper_cls = type("_MultilineSafeDumper", (yaml_module.Dumper,), {})
        dumper_cls.add_representer(str, _str_presenter)
        _MULTILINE_DUMPER_CACHE[yaml_module] = dumper_cls
    return dumper_cls


def yaml_dump_preserving_multiline(yaml_module, data: dict, stream=None, **kwargs):
    r"""Dump `data` to YAML, forcing block-literal (`|`) style for any string
    value containing an embedded newline (issue #717).

    PyYAML's default emitter represents a multi-line Python string using
    single-quoted/folded flow style unless told otherwise. Folded style
    collapses a single embedded ``\n`` to a space on re-parse (YAML
    line-folding, spec-conformant) -- so a hand-authored
    ``variables.SYSTEM_DEPENDENCIES: |`` block survives its FIRST write, but
    any later full-file re-dump (``fill_defaults()``, ``--audit-config
    --apply``, provider deactivation, the ``--setup`` wizard) silently merges
    single-``\n``-separated list items onto one line. Only a value with TWO
    consecutive newlines (a blank line) survived before this fix, by
    accident of the folding rule collapsing exactly one break.

    Registering this representer once, here, fixes the round-trip for every
    current and future multi-line project.yaml variable -- not a per-field
    patch on just SYSTEM_DEPENDENCIES/EXTRA_DONTS.
    """
    return yaml_module.dump(data, stream, Dumper=_multiline_safe_dumper(yaml_module), **kwargs)


def yaml_document_text(data: dict) -> str:
    """The exact text :func:`_write_yaml` would persist for *data*.

    Factored out so a dry-run measuring caller can record the would-be content
    byte-identically (#1475) instead of re-implementing the serialisation.
    """
    return yaml_dump_preserving_multiline(
        _yaml, data, allow_unicode=True, default_flow_style=False,
        sort_keys=False, indent=2)


def _write_yaml(path: Path, data: dict, *, private: bool = False) -> None:
    """Write data as YAML with consistent formatting (``private`` -> 0600)."""
    write_atomic(path, yaml_document_text(data), private=private)


def content_hash(text: str) -> str:
    """Return a short SHA-256 hex digest of text (first 16 chars)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def is_unchanged(path: Path, new_content: str) -> bool:
    """Return True when path exists and already contains new_content.

    The file is read with ``newline=""`` so no universal-newline translation
    is applied: a CRLF file must NOT compare equal to LF content. Without
    this, newline drift (e.g. a hook deployed as CRLF by a non-LF platform)
    is silently treated as unchanged and never corrected by ``write_checked``.

    ``newline=""`` is passed through ``Path.open`` instead of
    ``Path.read_text(newline=...)`` because the latter only gained the
    argument in a later Python version; the supported floor here is 3.9.
    """
    if not path.exists():
        return False
    with path.open("r", encoding="utf-8", newline="") as f:
        return f.read() == new_content


def write_checked(
    path: Path,
    content: str,
    log: SyncLog,
    rel_label: str,
    force: bool = False,
    allow_secrets: bool = False,
    config: dict | None = None,
    dry_run: bool = False,
    verify_gitignored: bool = False,
    tolerate_unreadable: bool = False,
) -> bool:
    """Write content to path unless it is already identical (incremental sync).

    Scans for potential secrets before writing.
    - allow_secrets=False (default): raises SyncError when a secret is detected.
      Use this for committed files — secrets must never land in version control.
    - allow_secrets=True: emits a warning only (use for gitignored local files).

    Set allow-committed-secrets: true in project.yaml to override for a project
    (not recommended — prefer ${ENV_VAR} references in committed configs). Note
    this reuses allow_secrets=True for a *committed* file, which is why the
    gitignore verification below is a separate, explicitly opted-in flag
    rather than being implied by allow_secrets — the two "allow_secrets=True"
    call sites mean different things (genuinely-local file vs. an explicit
    committed-secrets override).

    config: optional project config dict — extends secret detection with
            security.secret-patterns from project.yaml.

    dry_run: when True, perform only the change detection — skip the secret
             scan and the actual write. Returns True when the file *would* be
             written (content differs / missing), False when unchanged. This
             lets callers report accurate action/skip counts in dry-run mode
             (used by ``sync.py --dry-run --check`` for CI).

    verify_gitignored: when True, warn (never block) if `path` is not actually
             covered by .gitignore (#586) — use for files that are genuinely
             expected to be local-only (e.g. secrets.local.yaml-derived
             provider configs), not for the allow-committed-secrets override
             above.

    tolerate_unreadable: treat an unreadable or non-UTF-8 target as changed
             instead of raising. Only for callers that have already guarded a
             user's file (agents, commands): it lets the write replace it.

    Returns True when the file was written, False when skipped as unchanged.
    """
    if not force:
        try:
            if is_unchanged(path, content):
                return False
        except (OSError, UnicodeDecodeError):
            if not tolerate_unreadable:
                raise
    if dry_run:
        # Change detected but do not touch the filesystem (or scan secrets —
        # dry-run must never fail on secrets it would not write).
        # #1475: a caller may be measuring the would-be generated state (the
        # rebaseline check-only sync). Record the computed content FIRST, so the
        # measurement also covers a target that is absent because its root is
        # gitignored; the early return below still keeps `--check` free of the
        # false drift that absence would otherwise cause (#752). Recording
        # changes nothing about this (still write-free) dry run.
        record_pending(path, content)
        if not path.exists() and _is_gitignored_target(path):
            # Legitimately absent: the target root is gitignored, so a fresh
            # checkout (or CI clone) simply has no such generated file.
            # Counting it as drift would make `sync.py --check` fail on every
            # clean checkout (#752). Callers log this as a skip, not a write.
            return False
        return True
    from .secrets import scan_for_secrets
    findings = scan_for_secrets(content, config=config)
    if findings:
        if not allow_secrets:
            raise SyncError(
                f"Secret detected in committed file '{rel_label}': "
                + ", ".join(findings)
                + "\n  Use allow-committed-secrets: true in project.yaml to bypass (not recommended)."
            )
        for finding in findings:
            log.warning(f"potential secret in {rel_label}: {finding} — verify before committing")
    if verify_gitignored:
        # Informational only (#586): never blocks the write, since this is
        # not a security boundary, just an early warning for a misconfigured
        # provider ignore-file.
        _warn_if_not_gitignored(path, rel_label, log)
    # Local-only (gitignored) files may carry secrets: keep them owner-only.
    write_atomic(path, content, private=verify_gitignored)
    return True


def run_git_check_ignore(
    target: str, cwd: str, *flags: str
) -> "subprocess.CompletedProcess | None":
    """Run ``git check-ignore <flags> <target>`` in `cwd`, capturing output.

    Returns the CompletedProcess, or None if git could not be run at all (not
    installed, not a repo, timeout). Callers interpret the return code
    themselves: 0 = ignored, 1 = not ignored, >1 = git error. Central place
    for the subprocess + error handling so both the write-time gitignore
    warning here and lib/gitignore.py's shadow-root probe share one
    implementation (#713).
    """
    try:
        return subprocess.run(  # noqa: S603
            ["git", "check-ignore", *flags, target],
            cwd=cwd,
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _warn_if_not_gitignored(path: Path, rel_label: str, log: SyncLog) -> None:
    """Warn when a file expected to be gitignored is not actually ignored (#586).

    Fail-safe: any problem running git (not installed, not a repo, timeout)
    is silently ignored — this check is informational, never a hard gate.
    """
    cwd = str(path.parent) if path.parent.exists() else str(Path.cwd())
    result = run_git_check_ignore(str(path), cwd, "-q")
    if result is None:
        return
    if result.returncode == 1:
        # 0 = ignored, 1 = not ignored, >1 = git error (no repo, bad options, ...)
        log.warning(
            f"{rel_label} looks like a local secrets file but is not covered by "
            ".gitignore — verify it is excluded from version control."
        )


# Memoized per-directory gitignore probes for one process run: maps a probed
# directory (absolute path string) to whether git positively confirmed it as
# ignored. One probe per directory answers for every generated file below it,
# so a fresh checkout does not spawn one `git check-ignore` per agent file
# (#752). Cleared implicitly on process exit — sync runs are single-shot.
_gitignored_dir_cache: dict[str, bool] = {}


def clear_gitignore_cache() -> None:
    """Reset the per-directory gitignore probe cache.

    Sync is normally a single-shot process, but long-lived callers (e.g. the
    admin server) may run multiple syncs; clearing at the start of a run keeps
    a stale ignore decision from surviving a `.gitignore` change (#752).
    """
    _gitignored_dir_cache.clear()


def _git_probe_cwd(path: Path) -> str:
    """Return the closest existing ancestor of `path` to use as git cwd.

    The file (and its parent directories) may not exist yet on a fresh
    checkout, so walk up to the first existing directory. Probing from inside
    the target repository is required: `git check-ignore` on a path outside the
    current repository fails with rc 128 instead of matching ignore rules.
    """
    anchor = path.parent
    while not anchor.exists() and anchor != anchor.parent:
        anchor = anchor.parent
    return str(anchor) if anchor.exists() else str(Path.cwd())


def _is_gitignored_target(path: Path) -> bool:
    """Return True only when git positively confirms `path` is ignored.

    Used by ``write_checked``'s dry-run branch to tell a target that is
    legitimately absent (its provider root is gitignored, so a fresh checkout
    simply has no such file) from genuine drift (a missing *committed* file,
    whose directory is not ignored).

    Fail-open: any problem running git (not installed, not a repo, timeout,
    unexpected return code) yields False, preserving the previous "missing file
    would be written" behaviour for non-git projects. Only rc 0 counts.
    """
    cwd = _git_probe_cwd(path)
    # Resolve once: the same directory reached as a relative path or through
    # '..' must share one cache entry (ID 140).
    cache_key = str(path.parent.resolve())
    if cache_key not in _gitignored_dir_cache:
        # Probe the file's directory even when it does not exist yet:
        # `git check-ignore` matches ignore patterns on the path name. A
        # positively-ignored directory ignores every child as well (git cannot
        # re-include a file below an excluded directory), so one probe answers
        # for all files beneath it.
        probe = run_git_check_ignore(str(path.parent), cwd, "-q")
        # Cache only a definitive git answer: a failed probe (git missing,
        # timeout, unexpected rc) must be retried for the next file instead of
        # sticking as "not ignored" for the whole process (ID 140).
        if probe is not None and probe.returncode in (0, 1):
            _gitignored_dir_cache[cache_key] = probe.returncode == 0
    if _gitignored_dir_cache.get(cache_key):
        return True
    # The directory itself is not ignored — a file-specific rule may still
    # match the individual path (e.g. `settings.local.json`).
    result = run_git_check_ignore(str(path), cwd, "-q")
    return result is not None and result.returncode == 0


def is_absent_gitignored_target(path: Path, dry_run: bool) -> bool:
    """Return True when a generated target should be skipped in dry-run mode.

    A target that does not exist because its root is gitignored (fresh
    checkout / CI clone) is not drift: ``--check``/``--dry-run`` must not report
    it as a pending action (#752). Direct writers that bypass ``write_checked``
    call this before logging their INIT/UPDATE action.

    Real runs (``dry_run=False``) are deliberately unaffected, so ``sync.py``
    still creates the file on a fresh checkout. Fail-open when git cannot
    confirm the ignore rule.
    """
    return dry_run and not path.exists() and _is_gitignored_target(path)


def is_absent_ignored_target(path: Path) -> bool:
    """True when *path* is absent AND git positively confirms it is ignored.

    Mode-independent form of :func:`is_absent_gitignored_target` for callers
    that compare *would-be* state against *stored* state rather than deciding
    whether a dry run should skip a write (#1475/B3). A stored hash whose
    target is absent from this checkout but gitignored was never deleted by the
    run -- a fresh ``git archive`` clone, CI runner or submodule checkout simply
    does not carry the generated tree (#752 sequel).
    """
    try:
        if path.exists():
            return False
    except OSError:  # pragma: no cover - unreadable path is "not ignorable"
        return False
    return _is_gitignored_target(path)


def safe_path(base: Path, *parts: str) -> Path:
    """Join base with parts and validate the result stays within base.

    Raises ValueError if the resolved path escapes the base directory.
    This prevents path traversal via malicious config values (e.g. prefix='../../evil').
    """
    path = base.joinpath(*parts).resolve()
    base_resolved = base.resolve()
    try:
        path.relative_to(base_resolved)
    except ValueError:
        raise ValueError(
            f"Path traversal detected: attempted to write outside project root. "
            f"Resolved path: {path}, base: {base_resolved}"
        )
    return path


def has_symlink_component(base: Path, rel: str) -> bool:
    """True when ``base/rel`` or a parent below *base* is a symlink.

    Works on the unresolved path: :func:`safe_path` follows links, so a check on
    its result can never see one.
    """
    path = Path(base)
    for part in Path(rel).parts:
        path = path / part
        if path.is_symlink():
            return True
    return False


def safe_delete_path(base: Path, *parts: str) -> Path:
    """Resolve a destructive target strictly inside *base*.

    Same containment check as :func:`safe_path` (rejects absolute paths,
    ``..`` components and symlink escapes), and additionally refuses the base
    root itself so a recursive delete can never remove the whole project.
    Raises ValueError on any containment violation.
    """
    path = safe_path(base, *parts)
    base_resolved = base.resolve()
    if path == base_resolved:
        raise ValueError(
            f"Refusing to delete project root: {path}"
        )
    return path
