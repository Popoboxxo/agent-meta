"""Process-local AST parse cache shared by the consistency checks (IC-1362-3).

Three checks parse the same Python files independently: ``python_compat``
parses every scanned file once per check (two checks), ``temp_literals`` parses
``scripts/**/*.py`` again and ``config_unknown_keys`` parses
``scripts/admin-server.py`` separately. This module is the single parse entry
point so each file version is parsed at most once per process.

Cache contract (mirrors the YAML cache in ``lib.yaml_cache``):

* Key: ``(str(path.resolve()), st_mtime_ns, st_size, st_ino)`` -- the inode and
  mtime/size catch both ``os.replace`` (new inode) and in-place writes.
* Bounded LRU (``_AST_CACHE_MAX`` = 256 entries) over an ``OrderedDict``,
  guarded by a ``threading.Lock``. The parse itself runs *outside* the lock;
  the lock is never held across I/O.
* Stat failure -> direct uncached parse (the file may be gone or unreadable).
* ``OSError``/``SyntaxError`` -> ``None`` and *nothing* is cached (a second call
  parses again instead of raising or returning a stale tree).
* The result is cached only when the stat fingerprint is unchanged before and
  after the parse (same race handling as ``yaml_cache``).

The returned AST is shared between callers and is **read-only for consumers**:
walk it, never mutate it (IC-1362-3, AC-1362.14).
"""
from __future__ import annotations

import ast
import threading
from collections import OrderedDict
from pathlib import Path

__all__ = ["parse_python", "clear_ast_cache", "ast_cache_info"]

#: LRU bound: ~700 Python files are scanned per consistency run; 256 ASTs keep
#: memory bounded (spec risk R3) while every file of one check round fits.
_AST_CACHE_MAX = 256

#: key -> parsed module AST. Key: (resolved path, mtime_ns, size, ino).
_AST_PARSE_CACHE: "OrderedDict[tuple, ast.AST]" = OrderedDict()

#: Guards every access to the cache structures and the counters.
_AST_CACHE_LOCK = threading.Lock()

#: Test/measurement hook counters: hits, misses (never reset by eviction).
_AST_CACHE_STATS = {"hits": 0, "misses": 0}


def _stat_fingerprint(st) -> tuple:
    """Stat fingerprint of one file version -- the cache key without the path."""
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def _parse_python_file(path: Path) -> ast.AST | None:
    """Read + parse one Python file (no caching). ``None`` on OSError/SyntaxError."""
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError):
        return None


def parse_python(path: Path) -> ast.AST | None:
    """Parse ``path`` once per (path, stat signature) and return the shared AST.

    Returns ``None`` for unreadable files (``OSError``) and syntax errors; both
    are never cached. The returned tree is read-only for consumers.
    """
    path = Path(path)
    try:
        st = path.stat()
        resolved = str(path.resolve())
        fingerprint = _stat_fingerprint(st)
        key = (resolved, *fingerprint)
    except OSError:
        return _parse_python_file(path)
    with _AST_CACHE_LOCK:
        if key in _AST_PARSE_CACHE:
            _AST_PARSE_CACHE.move_to_end(key)
            _AST_CACHE_STATS["hits"] += 1
            return _AST_PARSE_CACHE[key]
        _AST_CACHE_STATS["misses"] += 1
    tree = _parse_python_file(path)  # outside the lock; errors never cached
    if tree is None:
        return None
    # Close the stat-vs-parse race: cache only if the file did not change
    # between the stat that produced ``key`` and the read that produced the
    # tree. On a mismatch the fresh tree is returned uncached.
    try:
        if _stat_fingerprint(path.stat()) != fingerprint:
            return tree
    except OSError:
        return tree  # file vanished/renamed mid-parse -- never cache that
    with _AST_CACHE_LOCK:
        # Drop superseded entries of the same file so stale versions don't
        # fill the LRU (same policy as ``yaml_cache``).
        for old in [k for k in _AST_PARSE_CACHE if k[0] == resolved]:
            del _AST_PARSE_CACHE[old]
        _AST_PARSE_CACHE[key] = tree
        while len(_AST_PARSE_CACHE) > _AST_CACHE_MAX:
            _AST_PARSE_CACHE.popitem(last=False)
    return tree


def clear_ast_cache() -> None:
    """Test-reset hook: empty the cache and the hit/miss counters."""
    with _AST_CACHE_LOCK:
        _AST_PARSE_CACHE.clear()
        for name in _AST_CACHE_STATS:
            _AST_CACHE_STATS[name] = 0


def ast_cache_info() -> tuple[int, int, int]:
    """Return ``(hits, misses, size)`` -- measurement/test hook (IC-1362-3)."""
    with _AST_CACHE_LOCK:
        return (
            _AST_CACHE_STATS["hits"],
            _AST_CACHE_STATS["misses"],
            len(_AST_PARSE_CACHE),
        )
