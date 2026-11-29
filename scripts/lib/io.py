"""I/O helpers for loading YAML/JSON config files."""
from __future__ import annotations

import copy as _copy
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, TypeVar


class SyncError(Exception):
    """Fatal sync error — sync cannot continue safely."""


class SyncConfigError(SyncError):
    """Invalid framework configuration (e.g. a malformed ``enabled-when``)."""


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


def _select_safe_loader(yaml_module: Any) -> type:
    """Return libyaml-backed ``CSafeLoader`` if available, else ``SafeLoader``."""
    return getattr(yaml_module, "CSafeLoader", yaml_module.SafeLoader)


try:
    import yaml as _yaml
    _YAML_AVAILABLE = True
    # Single definition of the loader for every ``scripts/lib`` caller.
    _SAFE_LOADER = _select_safe_loader(_yaml)
except ImportError:
    _YAML_AVAILABLE = False
    _SAFE_LOADER = None


def yaml_safe_load(stream: Any) -> Any:
    """``yaml.safe_load`` equivalent using the fastest available safe loader.

    Same semantics as ``yaml.safe_load`` (``None`` for an empty document,
    ``yaml.YAMLError`` on malformed input). Error *types* and
    ``problem_mark`` line/column are the contract; ``str(exc)`` text may
    differ between libyaml and the pure-Python scanner.
    """
    if not _YAML_AVAILABLE:
        raise SyncError("PyYAML not installed — install it with: pip install pyyaml")
    return _yaml.load(stream, Loader=_SAFE_LOADER)  # noqa: S506 - safe loader


# Single process-local LRU parse cache for YAML *file* documents. It sits
# UNDER the three file loaders (`_load_yaml_or_json`, `load_yaml_file`,
# `load_yaml_cached`) and stores only the raw parse result (the "master").
# Key: (resolved path, st_mtime_ns, st_size, st_ino, st_ctime_ns). `write_atomic`
# replaces the file via os.replace (new inode), in-place writers must call
# `invalidate_yaml_cache` (mtime/ctime of an in-place write in the same kernel
# tick are indistinguishable). Parse errors and missing files are never cached.
# A parse is stored only if the fingerprint is identical before and after the
# parse (Issue #1363, item 3).
_YAML_CACHE_MAX = 128
_YAML_PARSE_CACHE: "OrderedDict[tuple, Any]" = OrderedDict()
# Files that must never be retained in memory (long-running admin server).
_YAML_CACHE_EXCLUDE_BASENAMES = frozenset({"secrets.local.yaml"})
# Test hook: when True, `_yaml_cache_masters` can compare masters to a snapshot
# taken at fill time (repr cost only paid when enabled).
_YAML_SNAPSHOT_MASTERS = False
_YAML_CACHE_SNAPSHOTS: dict = {}
# Gate-report counters (hits/misses/evictions); cheap integer increments.
_YAML_CACHE_STATS = {"hits": 0, "misses": 0, "evictions": 0}
# Guards every access to the three structures above: ThreadingHTTPServer
# (admin-server) reads the cache from several threads. The parse itself runs
# outside the lock; the lock is never held across I/O.
_YAML_CACHE_LOCK = threading.Lock()


def _parse_yaml_file(path: Path) -> Any:
    """Read + parse one YAML file (no caching). Raises OSError / YAMLError."""
    with path.open(encoding="utf-8") as f:
        return yaml_safe_load(f)


def _yaml_stat_fingerprint(st: os.stat_result) -> tuple:
    """Stat fingerprint of one file version — the cache key without the path.

    ``st_ino``/``st_ctime_ns`` catch ``write_atomic``'s ``os.replace`` (new
    inode), ``st_mtime_ns``/``st_size`` catch in-place writes. The same
    fingerprint is taken before and after the parse (Issue #1363, item 3) so
    a file changing under the reader is detectable.
    """
    return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)


def _parse_yaml_cached(path: Path) -> Any:
    """Parse ``path`` once per (path, stat signature) and return the MASTER.

    The returned object is shared: callers must ``copy.deepcopy`` it unless
    they treat it as read-only. ``OSError`` on stat and excluded basenames
    (``secrets.local.yaml``) fall back to a plain uncached parse. The result is
    only cached when the file's stat fingerprint is unchanged before and after
    the parse (Issue #1363, item 3).
    """
    path = Path(path)
    if path.name in _YAML_CACHE_EXCLUDE_BASENAMES:
        return _parse_yaml_file(path)
    try:
        st = path.stat()
        resolved = str(path.resolve())
        fingerprint = _yaml_stat_fingerprint(st)
        key = (resolved, *fingerprint)
    except OSError:
        return _parse_yaml_file(path)
    with _YAML_CACHE_LOCK:
        if key in _YAML_PARSE_CACHE:
            _YAML_PARSE_CACHE.move_to_end(key)
            _YAML_CACHE_STATS["hits"] += 1
            return _YAML_PARSE_CACHE[key]
        _YAML_CACHE_STATS["misses"] += 1
    value = _parse_yaml_file(path)  # outside the lock; errors never cached
    # Close the stat-vs-parse race (Issue #1363, item 3): opening/reading the
    # file is separate from the stat that produced ``key``, so the file can
    # change in between (in-place write, atomic replace). Caching the parse
    # under the *stale* signature would hand that content out again whenever
    # the signature matches later on. So re-stat after the parse and cache
    # only if the fingerprint is unchanged. On a mismatch the freshly parsed
    # value is returned uncached — deliberately no retry loop: a retry only
    # narrows the window without closing it and would cost a second full read
    # per miss, whereas one extra stat per *parse* (never per cache hit) keeps
    # hit rate and API unchanged.
    try:
        if _yaml_stat_fingerprint(path.stat()) != fingerprint:
            return value
    except OSError:
        return value  # file vanished/renamed mid-parse — never cache that
    with _YAML_CACHE_LOCK:
        # Drop superseded entries of the same file so stale versions don't fill the LRU.
        for old in [k for k in _YAML_PARSE_CACHE if k[0] == resolved]:
            del _YAML_PARSE_CACHE[old]
            _YAML_CACHE_SNAPSHOTS.pop(old, None)
        _YAML_PARSE_CACHE[key] = value
        if _YAML_SNAPSHOT_MASTERS:
            _YAML_CACHE_SNAPSHOTS[key] = repr(value)
        while len(_YAML_PARSE_CACHE) > _YAML_CACHE_MAX:
            evicted, _ = _YAML_PARSE_CACHE.popitem(last=False)
            _YAML_CACHE_SNAPSHOTS.pop(evicted, None)
            _YAML_CACHE_STATS["evictions"] += 1
    return value


def invalidate_yaml_cache(path: "Path | str") -> None:
    """Drop every cached parse of ``path`` (idempotent, never raises).

    Call after any in-place write (no ``write_atomic``) of a file that may be
    read through the YAML loaders in the same process. ``write_atomic`` calls
    it itself.
    """
    try:
        resolved = str(Path(path).resolve())
        with _YAML_CACHE_LOCK:
            for key in [k for k in _YAML_PARSE_CACHE if k[0] == resolved]:
                del _YAML_PARSE_CACHE[key]
                _YAML_CACHE_SNAPSHOTS.pop(key, None)
    except Exception:  # noqa: BLE001 - helper must never break a writer
        pass


def _clear_yaml_cache() -> None:
    """Test-reset hook: empty the parse cache, snapshots and counters."""
    with _YAML_CACHE_LOCK:
        _YAML_PARSE_CACHE.clear()
        _YAML_CACHE_SNAPSHOTS.clear()
        for k in _YAML_CACHE_STATS:
            _YAML_CACHE_STATS[k] = 0


def _yaml_cache_masters() -> list:
    """Test hook: ``[(key, snapshot_repr_or_None, master)]`` of cached masters."""
    with _YAML_CACHE_LOCK:
        return [(k, _YAML_CACHE_SNAPSHOTS.get(k), v) for k, v in _YAML_PARSE_CACHE.items()]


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


def _yaml_error_location(exc: Exception) -> str:
    """Format a ``(line X, col Y)`` suffix from a PyYAML error's problem_mark.

    Mirrors the location information config.py::load_config puts into its
    messages — single-file loaders raise SyncError with the same context
    (Issue #479).
    """
    mark = getattr(exc, "problem_mark", None)
    if mark is None:
        return ""
    return f" (line {mark.line + 1}, col {mark.column + 1})"


_DefaultT = TypeVar("_DefaultT")


def _validate_on_error(on_error: str) -> None:
    """Validate the ``on_error`` mode shared by load_yaml_file/load_json_file."""
    if on_error not in ("raise", "default", "warn"):
        raise ValueError(
            f"on_error must be 'raise', 'default' or 'warn', got {on_error!r}"
        )


def _loader_fail(
    on_error: str,
    message: str,
    default: Any,
    log: "SyncLog | None",  # noqa: F821
) -> Any:
    """Shared failure handler for the single-file loaders (Issue #479).

    ``"raise"`` raises SyncError with the given message; ``"warn"`` emits
    ``log.warning`` (ValueError when no log was supplied); every mode
    returns ``default`` — silently for ``"default"``, after the warning for
    ``"warn"``.
    """
    if on_error == "raise":
        raise SyncError(message)
    if on_error == "warn":
        if log is None:
            raise ValueError('on_error="warn" requires a log instance')
        log.warning(message)
    return default


def load_yaml_file(
    path: Path,
    *,
    on_error: str = "raise",
    default: "dict | _DefaultT | None" = None,
    log: "SyncLog | None" = None,  # noqa: F821
    copy: bool = True,
) -> "dict | _DefaultT | None":
    """Load a single known-path YAML file into a dict (Issue #479).

    Companion to `_load_yaml_or_json` (multi-path YAML-or-JSON dispatch —
    kept unchanged for its 15+ callers): this loader is for single files at
    a known path with a well-defined, caller-chosen failure behavior,
    replacing the ~7 hand-rolled per-module YAML loaders.

    Failure handling (``on_error``) applies to unreadable files (OSError),
    malformed YAML (``yaml.YAMLError``), non-mapping top-level documents, and
    missing PyYAML — chosen per call site:

    - ``"raise"``   — SyncError with file + ``problem_mark`` location
                      (fail-closed; config-audit style).
    - ``"default"`` — return ``default`` silently (optional-file semantics).
    - ``"warn"``    — ``log.warning`` + return ``default``.

    Missing file is never an error in any mode: ``default`` is returned
    (mirrors `_load_yaml_or_json`'s missing-file contract and the
    ``if not path.exists(): return {}`` guards of the replaced loaders).
    An *empty* YAML document (parses to ``None``) yields ``{}`` in every
    mode — it mirrors the ``yaml.safe_load(f) or {}`` idiom of the replaced
    loaders, independently of ``default``.

    Args:
        path: YAML file to load.
        on_error: One of ``"raise"``, ``"default"``, ``"warn"``.
        default: Failure/missing-file fallback, returned exactly as passed
            (pass ``{}`` for the common empty-dict case; pass ``None`` to use
            None as a failure sentinel).
        log: SyncLog for ``on_error="warn"`` (ignored otherwise).
        copy: ``True`` (default) returns a private deep copy of the cached
            parse; ``False`` returns the shared cache master (read-only!).

    Returns:
        Parsed mapping, ``{}`` for an empty document, or ``default``.
    """
    _validate_on_error(on_error)
    if not path.exists():
        return default
    if not _YAML_AVAILABLE:
        return _loader_fail(
            on_error,
            f"PyYAML not installed, cannot load {path} — install it with: pip install pyyaml",
            default,
            log,
        )
    try:
        data = _parse_yaml_cached(path)
    except OSError as exc:
        return _loader_fail(on_error, f"Cannot read YAML file '{path}': {exc}", default, log)
    except _yaml.YAMLError as exc:
        return _loader_fail(
            on_error,
            f"Invalid YAML in '{path}'{_yaml_error_location(exc)}: {exc}",
            default,
            log,
        )
    if data is None:
        return {}
    if not isinstance(data, dict):
        return _loader_fail(
            on_error,
            f"Invalid YAML config '{path}': expected a mapping at the top "
            f"level, got {type(data).__name__}.",
            default,
            log,
        )
    return _copy.deepcopy(data) if copy else data


def load_yaml_cached(path: Path, *, on_error: str = "raise", default=None):
    """Like `load_yaml_file`, but returns the shared cache master (read-only).

    Same ``on_error`` / missing-file contract as `load_yaml_file`. A missing
    file is never cached (so a file created later in the same process is still
    picked up). Callers must treat the returned mapping as read-only: every
    call with an unchanged non-empty file returns the same object. Callers that
    pass the result on to code that may mutate it use
    ``load_yaml_file(..., copy=True)`` instead.
    """
    return load_yaml_file(Path(path), on_error=on_error, default=default, copy=False)


def load_json_file(
    path: Path,
    *,
    on_error: str = "raise",
    default: "dict | list | _DefaultT | None" = None,
    log: "SyncLog | None" = None,  # noqa: F821
) -> "dict | list | _DefaultT | None":
    """Load a single known-path JSON file (Issue #479).

    Same ``on_error`` contract as `load_yaml_file` (missing file → ``default``,
    ``"raise"``/``"default"``/``"warn"`` for OSError/JSONDecodeError). Unlike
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


def read_json_lenient(path: Path) -> dict | None:
    """Read a JSON file, tolerating JSONC-style // comments, trailing commas and a BOM.

    Settings files like opencode.json(c) are JSONC: full-line and inline
    // comments plus trailing commas left behind after commenting out entries.
    Returns None when the file cannot be parsed even after cleanup.
    """
    text = path.read_text(encoding="utf-8-sig")
    stripped = strip_jsonc_comments(text)
    stripped = re.sub(r',\s*([}\]])', r'\1', stripped)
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
        invalidate_yaml_cache(path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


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
    def _str_presenter(dumper, value):
        style = "|" if "\n" in value else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)

    dumper_cls = type("_MultilineSafeDumper", (yaml_module.Dumper,), {})
    dumper_cls.add_representer(str, _str_presenter)
    return yaml_module.dump(data, stream, Dumper=dumper_cls, **kwargs)


def _write_yaml(path: Path, data: dict, *, private: bool = False) -> None:
    """Write data as YAML with consistent formatting (``private`` -> 0600)."""
    write_atomic(path, yaml_dump_preserving_multiline(
        _yaml, data, allow_unicode=True, default_flow_style=False, sort_keys=False, indent=2),
        private=private)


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
    log: "SyncLog",  # noqa: F821
    rel_label: str,
    force: bool = False,
    allow_secrets: bool = False,
    config: dict | None = None,
    dry_run: bool = False,
    verify_gitignored: bool = False,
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

    Returns True when the file was written, False when skipped as unchanged.
    """
    if not force and is_unchanged(path, content):
        return False
    if dry_run:
        # Change detected but do not touch the filesystem (or scan secrets —
        # dry-run must never fail on secrets it would not write).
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


def _warn_if_not_gitignored(path: Path, rel_label: str, log: "SyncLog") -> None:  # noqa: F821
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
    cache_key = str(path.parent)
    if cache_key not in _gitignored_dir_cache:
        # Probe the file's directory even when it does not exist yet:
        # `git check-ignore` matches ignore patterns on the path name. A
        # positively-ignored directory ignores every child as well (git cannot
        # re-include a file below an excluded directory), so one probe answers
        # for all files beneath it.
        probe = run_git_check_ignore(str(path.parent), cwd, "-q")
        _gitignored_dir_cache[cache_key] = probe is not None and probe.returncode == 0
    if _gitignored_dir_cache[cache_key]:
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
