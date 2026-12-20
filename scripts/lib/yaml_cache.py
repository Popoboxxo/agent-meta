"""YAML loading + process-local parse cache for ``scripts/lib`` (leaf module).

Extracted from ``lib.io`` (Issue #1358, step 1 of the io split) so the YAML
loader/cache has one owner instead of sharing a module with JSON, atomic
writes and secret scanning.

Import direction (hard rule, guarded by ``tests/test_yaml_cache_module.py``
and ``tests/test_import_acyclicity.py``)::

    lib.errors  <-  lib.yaml_cache  <-  lib.io

``yaml_cache`` imports *nothing* from ``lib.io`` — not at module level and not
lazily. ``lib.io`` re-exports the public loader names of this module so
existing ``from .io import load_yaml_file`` call sites keep working.

Test hooks (cache reset, master snapshots, hit/miss/eviction counters) live in
the single ``_testing`` namespace object (Issue #1360) instead of being
sprinkled across module globals. ``_testing`` is **test-only**: it is not part
of the production API and ``lib.io`` deliberately does NOT re-export it. Use
``lib.yaml_cache._testing.<hook>``.

Error-class origin: ``SyncError``/``SyncConfigError`` live in the leaf
``lib.errors`` (imported by both this module and ``lib.io``), NOT in
``lib.io``. Keeping them in ``io`` and importing them lazily here would be a
cycle; keeping them in a cache module would mix domain errors into caching
concerns. See ``scripts/lib/errors.py``.
"""
from __future__ import annotations

import copy as _copy
import logging
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, TypeVar

from .errors import SyncError

_LOGGER = logging.getLogger(__name__)

__all__ = [
    "SyncError",
    "yaml_safe_load",
    "load_yaml_file",
    "load_yaml_cached",
    "invalidate_yaml_cache",
]


def _select_safe_loader(yaml_module: Any) -> type:
    """Return libyaml-backed ``CSafeLoader`` if available, else ``SafeLoader``."""
    return getattr(yaml_module, "CSafeLoader", yaml_module.SafeLoader)


try:
    import yaml as _yaml
    _YAML_AVAILABLE = True
    # Single definition of the loader for every ``scripts/lib`` caller.
    _SAFE_LOADER = _select_safe_loader(_yaml)
except ImportError:  # pragma: no cover - PyYAML is a runtime dependency
    _yaml = None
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
# Secret-store exclusion, decided by **path**, never by the bare basename
# (Issue #1594: "secret exclusion only by basename"). A document is the project
# secret store when its *file name* (:data:`_YAML_CACHE_EXCLUDE_BASENAMES`) sits
# **inside** a config directory (:data:`_YAML_CACHE_EXCLUDE_DIR_NAMES`), i.e.
# ``.meta-config/secrets.local.yaml``. Consequences, both intended:
#
# * a fixture that merely *shares* the name (``tests/fixtures/secrets.local.yaml``)
#   is cached like any other document — a name alone is not evidence of a secret;
# * ``.meta-config/project.yaml`` stays cacheable: the admin server already holds
#   its token in memory for auth, so excluding it would protect nothing and cost
#   a full YAML parse per read in the long-running server.
_YAML_CACHE_EXCLUDE_BASENAMES = frozenset({"secrets.local.yaml"})
_YAML_CACHE_EXCLUDE_DIR_NAMES = frozenset({".meta-config"})
# Guards every access to the cache structures: ThreadingHTTPServer
# (admin-server) reads the cache from several threads. The parse itself runs
# outside the lock; the lock is never held across I/O.
_YAML_CACHE_LOCK = threading.Lock()


class _TestingHooks:
    """Test-only hooks for the YAML parse cache (Issue #1360).

    Deliberately one namespace instead of module-level globals, so the test
    surface is obvious and ``lib.io`` cannot accidentally re-export it. Not
    part of the production API — production code only increments ``stats`` and
    reads ``snapshot_masters``/``snapshots`` from the cache code below.

    Attributes:
        snapshot_masters: When true, cache fills store ``repr(master)`` in
            ``snapshots`` so ``cache_masters()`` can detect mutation (repr cost
            is only paid while enabled).
        snapshots: ``{cache_key: repr(master)}`` bookkeeping, internal.
        stats: ``{"hits": int, "misses": int, "evictions": int}``.
    """

    def __init__(self) -> None:
        self.snapshot_masters: bool = False
        self.snapshots: dict = {}
        self.stats = {"hits": 0, "misses": 0, "evictions": 0}

    def clear_cache(self) -> None:
        """Test-reset hook: empty the parse cache, snapshots and counters."""
        with _YAML_CACHE_LOCK:
            _YAML_PARSE_CACHE.clear()
            self.snapshots.clear()
            for k in self.stats:
                self.stats[k] = 0

    def cache_masters(self) -> list:
        """Test hook: ``[(key, snapshot_repr_or_None, master)]`` of cached masters."""
        with _YAML_CACHE_LOCK:
            return [
                (k, self.snapshots.get(k), v) for k, v in _YAML_PARSE_CACHE.items()
            ]


_testing = _TestingHooks()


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


def _is_excluded_from_cache(path: Path) -> bool:
    """True when *path* is the project secret store (never cached).

    Path-based on purpose (Issue #1594): the decision needs a secret **file name
    inside** a config directory of the resolved path, so

    * a fixture reusing the basename (``tests/fixtures/secrets.local.yaml``) is
      cached normally,
    * a symlink cannot hide the secret location — the given path is checked as
      well as the resolved one, and
    * the basename is checked **before** any ``resolve()``: an ordinary
      document (neither a secret name nor a symlink) has no way to become the
      secret store, so the hot read path pays no syscall chain (review finding
      F-7).
    """
    if path.name not in _YAML_CACHE_EXCLUDE_BASENAMES and not path.is_symlink():
        return False
    candidates: tuple[Path, ...] = (path,)
    try:
        candidates = tuple({path, path.resolve()})
    except OSError:  # pragma: no cover - resolve is best-effort here
        pass
    for candidate in candidates:
        if candidate.name not in _YAML_CACHE_EXCLUDE_BASENAMES:
            continue
        if candidate.parent.name in _YAML_CACHE_EXCLUDE_DIR_NAMES:
            return True
    return False


def _parse_yaml_cached(path: Path) -> Any:
    """Parse ``path`` once per (path, stat signature) and return the MASTER.

    The returned object is shared: callers must ``copy.deepcopy`` it unless
    they treat it as read-only. ``OSError`` on stat and the project secret store
    (``.meta-config/secrets.local.yaml``, see :func:`_is_excluded_from_cache`)
    fall back to a plain uncached parse. The result is only cached when the
    file's stat fingerprint is unchanged before and after the parse
    (Issue #1363, item 3).
    """
    path = Path(path)
    if _is_excluded_from_cache(path):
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
            _testing.stats["hits"] += 1
            return _YAML_PARSE_CACHE[key]
        _testing.stats["misses"] += 1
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
            _testing.snapshots.pop(old, None)
        _YAML_PARSE_CACHE[key] = value
        if _testing.snapshot_masters:
            _testing.snapshots[key] = repr(value)
        while len(_YAML_PARSE_CACHE) > _YAML_CACHE_MAX:
            evicted, _ = _YAML_PARSE_CACHE.popitem(last=False)
            _testing.snapshots.pop(evicted, None)
            _testing.stats["evictions"] += 1
    return value


def invalidate_yaml_cache(path: "Path | str") -> None:
    """Drop every cached parse of ``path`` (idempotent, never raises).

    Call after any in-place write (no ``write_atomic``) of a file that may be
    read through the YAML loaders in the same process. ``io.write_atomic``
    calls it itself.
    """
    try:
        resolved = str(Path(path).resolve())
        with _YAML_CACHE_LOCK:
            for key in [k for k in _YAML_PARSE_CACHE if k[0] == resolved]:
                del _YAML_PARSE_CACHE[key]
                _testing.snapshots.pop(key, None)
    except Exception:  # noqa: BLE001 - helper must never break a writer
        pass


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
    ``log.warning`` (the module logger when no log was supplied); every mode
    returns ``default`` — silently for ``"default"``, after the warning for
    ``"warn"``.
    """
    if on_error == "raise":
        raise SyncError(message)
    if on_error == "warn":
        if log is None:
            _LOGGER.warning(message)
        else:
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

    Companion to `io._load_yaml_or_json` (multi-path YAML-or-JSON dispatch —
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
    (mirrors `io._load_yaml_or_json`'s missing-file contract and the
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
