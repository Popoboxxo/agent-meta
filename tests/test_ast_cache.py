"""Shared AST parse cache (IC-1362-3, AC-1362.11-14).

The three consistency checks that parse Python files must share one parse per
file version: ``python_compat`` runs two checks over the same paths and
``temp_literals``/``config_unknown_keys`` parse the same tree again. Counters
come from ``ast_cache_info()``; the autouse reset lives in ``tests/conftest.py``.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.ast_cache import ast_cache_info, parse_python  # noqa: E402
from lib.consistency.python_compat import (  # noqa: E402
    check_fstring_backslash_hazard,
    check_py39_union_syntax,
)
from lib.consistency.temp_literals import check_temp_literals  # noqa: E402

_N = 5


def _make_fixture_root(root: Path, count: int = _N) -> list[Path]:
    """Create ``count`` Python files exclusively under ``<root>/scripts/lib/``."""
    lib_dir = root / "scripts" / "lib"
    lib_dir.mkdir(parents=True)
    files = []
    for index in range(count):
        path = lib_dir / f"module_{index}.py"
        path.write_text(
            f'"""Fixture module {index}."""\n\n\n'
            f"def f{index}(value: int) -> int:\n"
            f"    return value\n\n\n"
            f"LABEL_{index} = f\"value={{1 + 1}}\"\n",
            encoding="utf-8",
        )
        files.append(path)
    return files


# --- AC-1362.11 -------------------------------------------------------------

def test_checks_share_one_parse_per_file(tmp_path):
    _make_fixture_root(tmp_path)

    def delta(before: tuple[int, int, int], after: tuple[int, int, int]) -> tuple[int, int, int]:
        return tuple(a - b for a, b in zip(after, before))

    start = ast_cache_info()
    check_py39_union_syntax(tmp_path)
    after_union = ast_cache_info()
    assert delta(start, after_union) == (0, _N, _N), "check 1: N misses, N entries"

    check_fstring_backslash_hazard(tmp_path)
    after_fstring = ast_cache_info()
    assert delta(after_union, after_fstring) == (_N, 0, 0), "check 2: N hits"

    check_temp_literals(tmp_path, tmp_path, {})
    after_temp = ast_cache_info()
    assert delta(after_fstring, after_temp) == (_N, 0, 0), "temp_literals: N hits"

    assert ast_cache_info() == (2 * _N, _N, _N), "every file parsed exactly once"


# --- AC-1362.12 -------------------------------------------------------------

def test_content_change_is_not_a_stale_hit(tmp_path):
    path = tmp_path / "module.py"
    path.write_text("x = 1\n", encoding="utf-8")
    first = parse_python(path)
    assert first is not None

    path.write_text("x = 2 + 3\n", encoding="utf-8")
    second = parse_python(path)

    assert second is not None
    assert ast.dump(first) != ast.dump(second), "changed content must not hit"
    hits, misses, size = ast_cache_info()
    assert (hits, misses, size) == (0, 2, 1)


# --- AC-1362.13 -------------------------------------------------------------

def test_syntax_error_is_not_cached(tmp_path):
    path = tmp_path / "broken.py"
    path.write_text("def broken(:\n", encoding="utf-8")

    assert parse_python(path) is None
    assert parse_python(path) is None

    hits, misses, size = ast_cache_info()
    assert (hits, misses, size) == (0, 2, 0), "errors are never cached"


# --- AC-1362.14 -------------------------------------------------------------

def test_consumers_do_not_mutate_cached_ast(tmp_path):
    (path,) = _make_fixture_root(tmp_path, count=1)
    tree = parse_python(path)
    assert tree is not None
    before = ast.dump(tree)

    check_py39_union_syntax(tmp_path)
    check_fstring_backslash_hazard(tmp_path)
    check_temp_literals(tmp_path, tmp_path, {})

    cached = parse_python(path)
    assert cached is tree, "consumers must reuse the cached tree"
    assert ast.dump(cached) == before, "walking must not mutate the AST"
