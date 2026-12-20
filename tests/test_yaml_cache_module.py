"""Module boundary of the YAML split (Issue #1358).

Pins the contract of step 1 of the ``lib.io`` split:

- ``lib.yaml_cache`` is a leaf: importing it does not import ``lib.io`` and it
  contains no ``io`` import (neither top-level nor lazy) — otherwise
  ``tests/test_import_acyclicity.py`` would be broken by a cycle.
- ``SyncError``/``SyncConfigError`` have exactly one origin, the leaf
  ``lib.errors``, imported by both ``lib.yaml_cache`` and ``lib.io``.
- ``lib.io`` re-exports every moved production name, so the 100+ existing
  ``from .io import ...`` call sites keep working unchanged (identity, not
  just equality).
- Test hooks (cache reset, master snapshots, counters) live in the single
  ``lib.yaml_cache._testing`` namespace (Issue #1360) and are NOT re-exported
  by ``lib.io``.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
_LIB_DIR = _SCRIPTS_DIR / "lib"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import errors as lib_errors  # noqa: E402
from lib import io as lib_io  # noqa: E402
from lib import yaml_cache as lib_yaml_cache  # noqa: E402

# Names ``lib.io`` must keep exporting after the split. Mix of public API and
# private state that tests/consumers reach through ``lib.io``.
_REEXPORTED_NAMES = (
    "SyncError",
    "SyncConfigError",
    "yaml_safe_load",
    "load_yaml_file",
    "load_yaml_cached",
    "invalidate_yaml_cache",
    "_parse_yaml_cached",
    "_select_safe_loader",
    "_YAML_AVAILABLE",
    "_SAFE_LOADER",
    "_YAML_PARSE_CACHE",
    "_YAML_CACHE_MAX",
    "_YAML_CACHE_EXCLUDE_BASENAMES",
    "_YAML_CACHE_EXCLUDE_DIR_NAMES",
    "_validate_on_error",
    "_loader_fail",
    "_yaml_error_location",
)

# Test hooks moved into ``lib.yaml_cache._testing`` (Issue #1360): neither the
# owning module nor ``lib.io`` may expose them as module-level names anymore.
_MOVED_TEST_HOOKS = (
    "_YAML_CACHE_STATS",
    "_YAML_SNAPSHOT_MASTERS",
    "_YAML_CACHE_SNAPSHOTS",
    "_clear_yaml_cache",
    "_yaml_cache_masters",
)


def test_yaml_cache_imports_without_importing_io():
    """A leaf module: ``import lib.yaml_cache`` must not drag ``lib.io`` in."""
    code = (
        "import sys\n"
        f"sys.path.insert(0, {str(_SCRIPTS_DIR)!r})\n"
        "import lib.yaml_cache\n"
        "assert 'lib.io' not in sys.modules, sorted(sys.modules)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_sync_errors_have_one_origin():
    assert lib_io.SyncError is lib_errors.SyncError
    assert lib_yaml_cache.SyncError is lib_errors.SyncError
    assert lib_io.SyncConfigError is lib_errors.SyncConfigError
    assert issubclass(lib_errors.SyncConfigError, lib_errors.SyncError)


@pytest.mark.parametrize("name", _REEXPORTED_NAMES)
def test_io_reexports_moved_name(name):
    assert hasattr(lib_io, name), f"lib.io lost the re-export of {name!r}"


def test_io_reexports_are_the_same_objects():
    """Re-export = alias, not a copy: patching/reading must hit the owner."""
    for name in (
        "_YAML_PARSE_CACHE",
        "_YAML_CACHE_LOCK",
        "_YAML_CACHE_EXCLUDE_BASENAMES",
        "_YAML_CACHE_EXCLUDE_DIR_NAMES",
    ):
        assert getattr(lib_io, name) is getattr(lib_yaml_cache, name), name
    # ``SyncConfigError`` is re-exported by ``lib.io`` from ``lib.errors`` and
    # is intentionally NOT imported by ``yaml_cache`` (a cache module has no
    # use for config errors); its origin is pinned above.
    assert lib_io.SyncError is lib_yaml_cache.SyncError
    for name in (
        "yaml_safe_load",
        "load_yaml_file",
        "load_yaml_cached",
        "invalidate_yaml_cache",
        "_parse_yaml_cached",
        "_select_safe_loader",
        "_validate_on_error",
        "_loader_fail",
        "_yaml_error_location",
    ):
        assert getattr(lib_io, name) is getattr(lib_yaml_cache, name), name


@pytest.mark.parametrize("name", _MOVED_TEST_HOOKS)
def test_test_hooks_are_no_longer_module_level(name):
    """Issue #1360: the hooks live in ``_testing`` only — not on either module."""
    assert not hasattr(lib_yaml_cache, name), name
    assert not hasattr(lib_io, name), f"lib.io still exposes {name!r}"


def test_testing_namespace_is_the_only_hook_surface():
    """``lib.yaml_cache._testing`` provides the hooks; ``lib.io`` exposes none."""
    testing = lib_yaml_cache._testing
    assert isinstance(testing.snapshot_masters, bool)
    assert isinstance(testing.snapshots, dict)
    assert isinstance(testing.stats, dict)
    assert set(testing.stats) == {"hits", "misses", "evictions"}
    assert all(isinstance(v, int) for v in testing.stats.values())
    assert callable(testing.clear_cache)
    assert callable(testing.cache_masters)
    assert not hasattr(lib_io, "_testing")


def _imported_module_names(path: Path) -> set[str]:
    """Every module name imported anywhere in ``path`` (top-level or lazy)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module or "")
            found |= {alias.name for alias in node.names}
    return found


def test_yaml_cache_has_no_io_import_at_all():
    """No ``from .io import`` / ``import lib.io`` — not even lazily."""
    imported = _imported_module_names(_LIB_DIR / "yaml_cache.py")
    offenders = {
        name for name in imported
        if name in {"io", "lib", "lib.io"} or name.startswith("lib.io.")
        or name.endswith(".io")
    }
    assert offenders == set()


def test_yaml_cache_top_level_lib_imports_are_leaf_only():
    """``yaml_cache`` may depend on ``lib.errors`` and nothing else in ``lib``."""
    tree = ast.parse((_LIB_DIR / "yaml_cache.py").read_text(encoding="utf-8"))
    lib_imports: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            if node.level > 0:
                lib_imports.add("lib." + (node.module or ""))
            elif (node.module or "").startswith("lib"):
                lib_imports.add(node.module or "")
    assert lib_imports <= {"lib.errors"}, lib_imports


def test_errors_module_is_a_leaf():
    """No ``lib.*`` import at all — so ``errors`` can be imported by anyone."""
    imported = _imported_module_names(_LIB_DIR / "errors.py")
    assert {n for n in imported if n == "lib" or n.startswith("lib.")} == set()
    assert "io" not in imported
