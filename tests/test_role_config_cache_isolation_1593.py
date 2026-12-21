"""Regression tests for issue #1593-C14: shared mutable role-config cache.

``load_roles_config`` was an ``lru_cache`` that returned the cached dict itself.
Any caller that mutated the result (adding a role, editing a nested entry)
poisoned the cache for the rest of the process — every later caller saw the
mutation. The loader now caches internally and hands out a fresh copy.
"""

from pathlib import Path

import yaml

from scripts.lib import role_config

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _reset_cache() -> None:
    role_config.load_roles_config.cache_clear()


def test_mutating_the_returned_roles_mapping_does_not_leak():
    _reset_cache()
    first = role_config.load_roles_config(_REPO_ROOT)
    assert first["roles"], "fixture must contain roles"
    victim = next(iter(first["roles"]))
    first["roles"].clear()
    first["roles"]["ghost-role"] = {"model": "ghost"}

    second = role_config.load_roles_config(_REPO_ROOT)
    assert victim in second["roles"]
    assert "ghost-role" not in second["roles"]


def test_mutating_a_nested_role_entry_does_not_leak():
    _reset_cache()
    first = role_config.load_roles_config(_REPO_ROOT)
    role = sorted(first["roles"])[0]
    first["roles"][role]["injected-key"] = "poison"

    second = role_config.load_roles_config(_REPO_ROOT)
    assert "injected-key" not in second["roles"][role]


def test_each_call_returns_a_distinct_object_but_the_cache_is_used():
    _reset_cache()
    first = role_config.load_roles_config(_REPO_ROOT)
    second = role_config.load_roles_config(_REPO_ROOT)
    assert first is not second
    assert first["roles"] is not second["roles"]
    assert first == second
    # Second call was a cache hit: the copy is handed out, the parse is not repeated.
    assert role_config.load_roles_config.cache_info().hits >= 1


def test_cache_clear_is_still_exposed_on_the_public_name():
    _reset_cache()
    role_config.load_roles_config(_REPO_ROOT)
    assert role_config.load_roles_config.cache_info().currsize == 1
    role_config.load_roles_config.cache_clear()
    assert role_config.load_roles_config.cache_info().currsize == 0


def test_legacy_fallback_and_empty_config_still_work(tmp_path):
    _reset_cache()
    empty = role_config.load_roles_config(tmp_path)
    assert empty["roles"] == {}
    assert empty["activation_groups"] == {}


def test_readonly_accessor_shares_the_cache_without_copying():
    """Hot read-only paths skip the copy — and are therefore shared."""
    _reset_cache()
    first = role_config.roles_config_readonly(_REPO_ROOT)
    second = role_config.roles_config_readonly(_REPO_ROOT)
    assert first is second  # documented contract: never mutate this object
    # The public loader stays isolated from it.
    third = role_config.load_roles_config(_REPO_ROOT)
    assert third is not first
    assert third == first


def test_identity_role_map_reflects_the_file_without_mutating_it():
    _reset_cache()
    role_map = role_config.build_role_map(_REPO_ROOT)
    assert role_map and all(name == value for name, value in role_map.items())
    raw = yaml.safe_load((_REPO_ROOT / "config/role-defaults.yaml").read_text(encoding="utf-8"))
    assert set(role_map) == {key for key in raw["roles"] if not key.startswith("_")}


def test_auto_commit_role_entry_is_a_copy_of_the_shared_registry():
    """`auto_commit._role_defaults_entry` must not leak the shared cache entry.

    #1004 part F resolves `read_only_bash`/`report_write_only` from the shared
    read-only registry. Handing the nested entry out by reference would let any
    caller poison the cache for every later reader (#1593-C14) — a shallow copy
    keeps the lookup free of a full registry copy without the mutation hazard.
    """
    from scripts.lib import auto_commit

    _reset_cache()
    shared = role_config.roles_config_readonly(_REPO_ROOT)["roles"]
    role = "planner"
    assert role in shared, "fixture must declare the planner role"

    entry = auto_commit._role_defaults_entry(role, _REPO_ROOT)
    entry["injected-key"] = "poison"
    entry["read_only_bash"] = False

    assert "injected-key" not in shared[role], "entry leaked the shared cache"
    assert shared[role]["read_only_bash"] is True
    # The predicates still read the unpoisoned data.
    assert auto_commit.is_read_only_bash(role, _REPO_ROOT) is True
