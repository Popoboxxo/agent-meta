"""Domain error types for the framework (leaf module).

Why this module exists
----------------------
``SyncError`` / ``SyncConfigError`` used to live in ``lib.io`` together with
the YAML cache. Splitting the cache into ``lib.yaml_cache`` (Issue #1358)
would have forced a cycle: ``yaml_cache`` needs the error type, ``io`` needs
``yaml_cache``. Importing the classes lazily from ``io`` in ``yaml_cache``
would have been exactly that cycle (and would break
``tests/test_import_acyclicity.py``).

Instead both modules import from this leaf: ``errors`` imports nothing from
``lib``, so ``errors <- yaml_cache <- io`` is a strict direction and the
import graph stays acyclic. ``lib.io`` re-exports both names, so the 100+
existing ``from .io import SyncError`` call sites are unchanged.

Use ``lib.errors`` for new code that only needs the exception types.
"""
from __future__ import annotations


class SyncError(Exception):
    """Fatal sync error — sync cannot continue safely."""


class SyncConfigError(SyncError):
    """Invalid framework configuration (e.g. a malformed ``enabled-when``)."""
