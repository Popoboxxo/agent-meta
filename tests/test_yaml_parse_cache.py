"""T3 / C2: single process-local LRU YAML parse cache (``lib.yaml_cache``).

Covers AC 5 (one parse per file and process), AC 6 (deepcopy, identity,
error-text parity, master unchanged), AC 7 (staleness, invalidation,
secrets exclusion, LRU bound, single cache name).

State MOVED to ``lib.yaml_cache`` (Issue #1358): the cache internals and the
``yaml_safe_load`` they call live there. ``lib.io`` re-exports the production
names, so *reads* through ``lib_io`` still see the same objects; a
``monkeypatch`` of a module global must target the defining module
(``lib_yaml_cache``) to be seen by the cache code. Test hooks live in
``lib_yaml_cache._testing`` (Issue #1360) — ``lib.io`` does not expose them.
"""
from __future__ import annotations

import ast
import importlib.util
import io as stdio
import json
import os
import stat
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import io as lib_io  # noqa: E402
from lib import yaml_cache as lib_yaml_cache  # noqa: E402
from lib.io import (  # noqa: E402
    SyncError,
    _load_yaml_or_json,
    invalidate_yaml_cache,
    load_yaml_cached,
    load_yaml_file,
    write_atomic,
)


@pytest.fixture
def parse_log(monkeypatch):
    """Record the file name of every ``yaml_safe_load`` call on a file stream."""
    names = []
    real = lib_io.yaml_safe_load

    def spy(stream):
        names.append(getattr(stream, "name", None))
        return real(stream)

    monkeypatch.setattr(lib_yaml_cache, "yaml_safe_load", spy)
    return names


def _cached(path) -> list:
    return [k for k in lib_io._YAML_PARSE_CACHE if k[0] == str(Path(path).resolve())]


def _count(names, path) -> int:
    return sum(1 for n in names if n is not None and Path(n) == Path(path))


# --- AC 5 -------------------------------------------------------------------

def test_cache_is_empty_at_test_start():
    assert len(lib_io._YAML_PARSE_CACHE) == 0


@pytest.mark.parametrize(
    "loader",
    [
        lambda p: _load_yaml_or_json(p),
        lambda p: load_yaml_file(p),
        lambda p: load_yaml_cached(p),
    ],
    ids=["_load_yaml_or_json", "load_yaml_file", "load_yaml_cached"],
)
def test_five_calls_one_parse(tmp_path, parse_log, loader):
    path = tmp_path / "doc.yaml"
    path.write_text("a: 1\nb: [1, 2]\n", encoding="utf-8")
    for _ in range(5):
        loader(path)
    assert _count(parse_log, path) == 1


def test_loaders_share_one_parse(tmp_path, parse_log):
    path = tmp_path / "shared.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    _load_yaml_or_json(path)
    load_yaml_file(path)
    load_yaml_cached(path)
    assert _count(parse_log, path) == 1


def test_hot_paths_parse_framework_files_once(parse_log):
    from lib import dod, providers, registry_query, rules

    for _ in range(5):
        dod.load_dod_presets(_REPO_ROOT)
        dod._load_spec_plan_group(_REPO_ROOT)
        registry_query.load_plugin_catalog(_REPO_ROOT)
        rules.load_rules_presets(_REPO_ROOT)
        providers.load_providers_config(_REPO_ROOT)
    for rel in (
        "config/dod-presets.yaml",
        "config/spec-plan-groups.yaml",
        "config/plugin-catalog.yaml",
        "config/rules-presets.yaml",
        "config/ai-providers.yaml",
    ):
        path = _REPO_ROOT / rel
        if path.exists():
            assert _count(parse_log, path) <= 1, rel
    assert _count(parse_log, _REPO_ROOT / "config/ai-providers.yaml") == 1
    assert _count(parse_log, _REPO_ROOT / "config/dod-presets.yaml") == 1


# --- AC 6 -------------------------------------------------------------------

def test_mutating_first_result_does_not_affect_second(tmp_path):
    path = tmp_path / "m.yaml"
    path.write_text("a:\n  b: [1, 2]\n", encoding="utf-8")
    first, _ = _load_yaml_or_json(path)
    first["a"]["b"].append(99)
    first["x"] = 1
    second, _ = _load_yaml_or_json(path)
    assert second == {"a": {"b": [1, 2]}}
    third = load_yaml_file(path)
    third["a"]["b"].clear()
    assert load_yaml_file(path) == {"a": {"b": [1, 2]}}


def test_load_providers_config_mutation_isolated():
    from lib.providers import load_providers_config

    first = load_providers_config(_REPO_ROOT)
    keys = list(first)
    first.clear()
    assert list(load_providers_config(_REPO_ROOT)) == keys


def test_load_yaml_cached_identity_and_copy_flag(tmp_path):
    path = tmp_path / "id.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    assert load_yaml_cached(path) is load_yaml_cached(path)
    assert load_yaml_file(path, copy=False) is load_yaml_cached(path)
    assert load_yaml_file(path) is not load_yaml_cached(path)
    assert load_yaml_file(path) == load_yaml_cached(path)


def test_empty_document_equality_only(tmp_path):
    path = tmp_path / "empty.yaml"
    path.write_text("", encoding="utf-8")
    assert load_yaml_cached(path) == {}
    assert load_yaml_file(path) == {}
    assert _load_yaml_or_json(path)[0] == {}
    first = load_yaml_file(path)
    first["x"] = 1
    assert load_yaml_file(path) == {}


def test_error_texts_unchanged_and_errors_not_cached(tmp_path, parse_log):
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: [1, 2\nb: 3\n", encoding="utf-8")
    for _ in range(2):
        with pytest.raises(SyncError) as e1:
            _load_yaml_or_json(bad)
        assert str(e1.value).startswith(f"Invalid YAML in '{bad}': ")
        assert "(line " not in str(e1.value).split(": ", 1)[0]
        with pytest.raises(SyncError) as e2:
            load_yaml_file(bad)
        assert str(e2.value).startswith(f"Invalid YAML in '{bad}' (line ")
    assert _count(parse_log, bad) == 4  # every attempt parses, nothing cached
    assert len(lib_io._YAML_PARSE_CACHE) == 0

    listing = tmp_path / "list.yaml"
    listing.write_text("- 1\n- 2\n", encoding="utf-8")
    with pytest.raises(SyncError, match="expected a mapping at the top level, got list"):
        _load_yaml_or_json(listing)
    with pytest.raises(SyncError, match="expected a mapping at the top level, got list"):
        load_yaml_file(listing)
    # Cached master is the list; every call still validates.
    with pytest.raises(SyncError, match="got list"):
        load_yaml_file(listing)


def test_missing_file_not_cached(tmp_path):
    path = tmp_path / "later.yaml"
    assert load_yaml_cached(path, default={"d": 1}) == {"d": 1}
    path.write_text("a: 1\n", encoding="utf-8")
    assert load_yaml_cached(path, default={"d": 1}) == {"a": 1}


def test_reflection_overrides_returns_copy(tmp_path):
    from lib.reflection import load_project_overrides

    cfg = tmp_path / "project.yaml"
    cfg.write_text(
        "reflection-pairs:\n  overrides:\n    p1:\n      nested: {k: [1]}\n",
        encoding="utf-8",
    )
    result = load_project_overrides(str(cfg))
    snapshot = repr(lib_io._parse_yaml_cached(cfg))
    result["p1"]["nested"]["k"].append(2)
    result["p1"]["new"] = True
    assert repr(lib_io._parse_yaml_cached(cfg)) == snapshot


def test_masters_unchanged_after_in_process_sync(tmp_path, monkeypatch):
    """AC 6d: no consumer mutates a cached master during a 2-provider sync."""
    import sync

    project = tmp_path / "proj"
    (project / ".meta-config").mkdir(parents=True)
    cfg = project / ".meta-config" / "project.yaml"
    cfg.write_text(
        "agent-meta-version: 0.101.0\n"
        "ai-providers: [Claude, Gemini]\n"
        "dod-preset: standard\n"
        "platforms: []\n"
        "roles: [orchestrator, developer, git, tester, documenter]\n"
        "project: {name: cache-test, prefix: ct, short: cache}\n"
        "variables: {PROJECT_NAME: cache-test, AGENT_META_REPO: example/agent-meta}\n",
        encoding="utf-8",
    )
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=str(project), check=True,
                   capture_output=True)
    monkeypatch.chdir(project)
    monkeypatch.setattr(lib_yaml_cache._testing, "snapshot_masters", True)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--config", str(cfg), "--init"])
    try:
        sync.main()
    except SystemExit as exc:
        assert exc.code in (0, None)
    masters = lib_yaml_cache._testing.cache_masters()
    assert masters, "sync populated no cache entries"
    assert len({key[0] for key, _, _ in masters}) > 5
    for key, snapshot, master in masters:
        assert snapshot is not None, key
        assert repr(master) == snapshot, f"cached master mutated: {key[0]}"


def test_load_provider_capabilities_returns_isolated_copy():
    """Issue #1359: the stat-cached master must not leak into caller mutations."""
    from lib.providers import load_provider_capabilities

    caps = load_provider_capabilities(_REPO_ROOT)
    assert caps
    provider = next(iter(caps))
    caps[provider]["mutated-by-test"] = True
    caps["injected-provider"] = {}

    second = load_provider_capabilities(_REPO_ROOT)
    assert "injected-provider" not in second
    assert "mutated-by-test" not in second[provider]


# --- AC 7 -------------------------------------------------------------------

def test_change_with_new_size_is_seen(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    assert load_yaml_file(path) == {"a": 1}
    path.write_text("a: 12\n", encoding="utf-8")
    assert load_yaml_file(path) == {"a": 12}


def test_same_size_same_mtime_via_write_atomic_is_seen(tmp_path, monkeypatch):
    path = tmp_path / "s.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    ns = path.stat().st_mtime_ns
    assert load_yaml_file(path) == {"a": 1}
    # Disable the internal invalidation: detection must come from the stat
    # key (new inode from os.replace together with the changed ctime).
    monkeypatch.setattr(lib_io, "invalidate_yaml_cache", lambda p: None)
    write_atomic(path, "a: 2\n")
    os.utime(path, ns=(ns, ns))
    assert path.stat().st_mtime_ns == ns
    assert load_yaml_file(path) == {"a": 2}


def test_in_place_write_with_helper_is_seen(tmp_path):
    path = tmp_path / "ip.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    ns = path.stat().st_mtime_ns
    assert load_yaml_file(path) == {"a": 1}
    with path.open("w", encoding="utf-8") as fh:
        fh.write("a: 2\n")
    os.utime(path, ns=(ns, ns))
    invalidate_yaml_cache(path)
    assert not _cached(path)
    assert load_yaml_file(path) == {"a": 2}


def test_write_atomic_invalidates_internally(tmp_path):
    path = tmp_path / "wa.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    ns = path.stat().st_mtime_ns
    assert load_yaml_file(path) == {"a": 1}
    assert _cached(path)
    write_atomic(path, "a: 2\n")
    assert not _cached(path)  # dropped by write_atomic itself
    os.utime(path, ns=(ns, ns))
    assert load_yaml_file(path) == {"a": 2}


def test_invalidate_is_idempotent_and_never_raises(tmp_path):
    invalidate_yaml_cache(tmp_path / "nope.yaml")
    invalidate_yaml_cache(tmp_path / "nope.yaml")
    invalidate_yaml_cache("\0bad")
    path = tmp_path / "i.yaml"
    path.write_text("a: 1\n", encoding="utf-8")
    load_yaml_file(path)
    invalidate_yaml_cache(str(path))
    assert not _cached(path)
    invalidate_yaml_cache(path)


def test_secrets_local_yaml_is_not_cached(tmp_path, parse_log):
    """#1594: the secret store is excluded by PATH (`.meta-config/<name>`)."""
    cfg_dir = tmp_path / ".meta-config"
    cfg_dir.mkdir()
    path = cfg_dir / "secrets.local.yaml"
    path.write_text("token: abc\n", encoding="utf-8")
    assert load_yaml_file(path) == {"token": "abc"}
    assert load_yaml_file(path) == {"token": "abc"}
    assert _load_yaml_or_json(path)[0] == {"token": "abc"}
    assert _count(parse_log, path) == 3
    assert len(lib_io._YAML_PARSE_CACHE) == 0

    # Same basename outside a config directory is an ordinary document: a name
    # alone is not evidence of a secret, so it IS cached.
    fixture = tmp_path / "tests" / "fixtures" / "secrets.local.yaml"
    fixture.parent.mkdir(parents=True)
    fixture.write_text("token: abc\n", encoding="utf-8")
    load_yaml_file(fixture)
    load_yaml_file(fixture)
    assert _count(parse_log, fixture) == 1
    assert _cached(fixture)


def test_lru_bound_evicts_oldest_without_error(tmp_path):
    paths = []
    for i in range(lib_io._YAML_CACHE_MAX + 10):
        p = tmp_path / f"f{i}.yaml"
        p.write_text(f"i: {i}\n", encoding="utf-8")
        paths.append(p)
        assert load_yaml_file(p) == {"i": i}
    assert len(lib_io._YAML_PARSE_CACHE) == lib_io._YAML_CACHE_MAX
    cached = {k[0] for k in lib_io._YAML_PARSE_CACHE}
    assert str(paths[0].resolve()) not in cached
    assert str(paths[-1].resolve()) in cached
    assert lib_yaml_cache._testing.stats["evictions"] == 10


def test_old_cache_name_is_gone():
    assert not hasattr(lib_io, "_YAML_CACHE")
    for rel in ("scripts/lib", "tests"):
        for path in (_REPO_ROOT / rel).rglob("*.py"):
            if path == Path(__file__).resolve():
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                name = getattr(node, "id", None) or getattr(node, "attr", None)
                assert name != "_YAML_CACHE", f"{path}: {name}"


# --- admin-server handlers (B-1) ---------------------------------------------

def _admin_server():
    mod = sys.modules.get("admin_server")
    if mod is None:
        spec = importlib.util.spec_from_file_location(
            "admin_server", _REPO_ROOT / "scripts" / "admin-server.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["admin_server"] = mod
        spec.loader.exec_module(mod)
    return mod


def _post(admin_server, root: Path, handler_name: str, payload: dict) -> dict:
    (root / ".meta-config").mkdir(exist_ok=True)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="super_admin")
    raw = json.dumps(payload).encode("utf-8")
    handler.headers = {"Content-Length": str(len(raw))}
    handler.rfile = stdio.BytesIO(raw)
    captured: dict = {}
    handler._send_json = lambda result, status=200: captured.update(
        result=result, status=status)
    getattr(handler, handler_name)()
    return captured


def test_admin_tier_presets_post_then_get_sees_new_state(tmp_path):
    admin_server = _admin_server()
    path = tmp_path / "config" / "tier-presets.yaml"
    path.parent.mkdir()
    path.write_text("Normal:\n  tiers:\n    junior: haiku\n", encoding="utf-8")
    ns = path.stat().st_mtime_ns
    assert _load_yaml_or_json(path)[0]["Normal"]["tiers"]["junior"] == "haiku"
    result = _post(admin_server, tmp_path, "_handle_post_tier_presets_update",
                   {"Normal": {"tiers": {"junior": "opusx"}}, "__allow_lossy__": True})
    assert result["status"] == 200
    assert not _cached(path)  # handler invalidated after the in-place write
    os.utime(path, ns=(ns, ns))  # same mtime tick as before the write
    assert _load_yaml_or_json(path)[0]["Normal"]["tiers"]["junior"] == "opusx"


def test_admin_ai_providers_post_then_get_sees_new_state(tmp_path):
    admin_server = _admin_server()
    path = tmp_path / "config" / "ai-providers.yaml"
    path.parent.mkdir()
    path.write_text("providers:\n  Alpha:\n    cli_file: AAAA.md\n", encoding="utf-8")
    ns = path.stat().st_mtime_ns
    assert _load_yaml_or_json(path)[0]["providers"]["Alpha"]["cli_file"] == "AAAA.md"
    result = _post(admin_server, tmp_path, "_handle_post_ai_providers_update",
                   {"providers": {"Alpha": {"cli_file": "BBBB.md"}}, "__allow_lossy__": True})
    assert result["status"] == 200
    assert not _cached(path)  # handler invalidated after the in-place write
    os.utime(path, ns=(ns, ns))
    assert _load_yaml_or_json(path)[0]["providers"]["Alpha"]["cli_file"] == "BBBB.md"


@pytest.mark.parametrize("handler_name,rel,payload", [
    ("_handle_post_tier_presets_update", "config/tier-presets.yaml",
     {"Normal": {"tiers": {"junior": "opusx"}}, "__allow_lossy__": True}),
    ("_handle_post_ai_providers_update", "config/ai-providers.yaml",
     {"providers": {"Alpha": {"cli_file": "BBBB.md"}}, "__allow_lossy__": True}),
])
def test_admin_handlers_call_invalidate_helper(tmp_path, monkeypatch, handler_name, rel, payload):
    admin_server = _admin_server()
    path = tmp_path / rel
    path.parent.mkdir()
    path.write_text("Normal:\n  tiers:\n    junior: haiku\n"
                    if "tier" in rel else
                    "providers:\n  Alpha:\n    cli_file: AAAA.md\n", encoding="utf-8")
    calls = []
    real = lib_io.invalidate_yaml_cache

    def spy(p):
        calls.append(Path(p))
        return real(p)

    monkeypatch.setattr(lib_io, "invalidate_yaml_cache", spy)
    result = _post(admin_server, tmp_path, handler_name, payload)
    assert result["status"] == 200
    assert path in calls


def test_concurrent_load_invalidate_evict_is_thread_safe(tmp_path, monkeypatch):
    import threading

    monkeypatch.setattr(lib_yaml_cache, "_YAML_CACHE_MAX", 4)
    paths = []
    for i in range(12):
        p = tmp_path / f"t{i}.yaml"
        p.write_text(f"i: {i}\n", encoding="utf-8")
        paths.append(p)
    errors = []

    def worker(seed):
        try:
            for n in range(150):
                p = paths[(seed + n) % len(paths)]
                assert load_yaml_cached(p) == {"i": paths.index(p)}
                if n % 3 == 0:
                    invalidate_yaml_cache(p)
                if n % 50 == 0:
                    lib_yaml_cache._testing.cache_masters()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(s,)) for s in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert len(lib_io._YAML_PARSE_CACHE) <= 4


def test_parse_race_stat_change_after_read_is_not_cached(tmp_path, monkeypatch, parse_log):
    """#1363/3: a parse whose file signature changed mid-read is never stored.

    ``_parse_yaml_cached`` stats the file, then reads+parses it in a separate
    syscall. Here the stat right after the parse reports a changed size/mtime
    — i.e. the file changed under the reader. The parse must not be cached
    under the stale signature, and an honest reload afterwards must serve the
    current file.
    """
    path = tmp_path / "race.yaml"
    path.write_text("v: 1\n", encoding="utf-8")
    real_stat = os.stat
    real_parse = lib_yaml_cache._parse_yaml_file
    parsed = {"done": False}
    faked = {"on": True}

    def parse_spy(p):
        value = real_parse(p)
        parsed["done"] = True
        return value

    def flaky_stat(p, *args, **kwargs):
        st = real_stat(p, *args, **kwargs)
        # Only the target path, and only once the read has already happened:
        # independent of how many stats resolve()/pathlib issue on the way.
        if faked["on"] and parsed["done"] and os.fspath(p) == str(path):
            fields = list(st)
            fields[stat.ST_SIZE] = st.st_size + 1
            fields[stat.ST_MTIME] = st.st_mtime + 1
            return os.stat_result(fields)
        return st

    monkeypatch.setattr(lib_yaml_cache, "_parse_yaml_file", parse_spy)
    # Patch Path.stat, not os.stat: on 3.9 pathlib binds the real os.stat into
    # its accessor at import time, so an os.stat patch never reaches
    # Path.stat() and the race under test would silently not happen (the parse
    # would be cached and the assertion below would fail on the 3.9 leg).
    monkeypatch.setattr(Path, "stat", flaky_stat)
    assert load_yaml_cached(path) == {"v": 1}
    assert not _cached(path)  # stale parse was discarded, not stored

    faked["on"] = False  # honest stats again: the next load may cache
    assert load_yaml_cached(path) == {"v": 1}
    assert _cached(path)
    assert _count(parse_log, path) == 2  # second call really re-parsed


def test_backup_restore_invalidates_cached_project_yaml(tmp_path):
    from lib.backup import create_backup, restore_backup
    from lib.log import SyncLog

    root = tmp_path
    cfg = root / ".meta-config" / "project.yaml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("a: 1\n", encoding="utf-8")
    agents = root / ".claude" / "agents"
    agents.mkdir(parents=True)
    (agents / "developer.md").write_text("X\n", encoding="utf-8")
    provider_config = {"Claude": {"agents_dir": ".claude/agents"}}
    config = {"backup": {"dir": ".backup/agent-meta"}}
    log = SyncLog()
    created = create_backup(root, ["Claude"], provider_config, config, log,
                            source_version="0.0.0-test")
    assert created["success"] is True

    cfg.write_text("a: 2\n", encoding="utf-8")  # same size, in place
    ns = cfg.stat().st_mtime_ns
    assert load_yaml_file(cfg) == {"a": 2}
    assert _cached(cfg)

    result = restore_backup(root, Path(created["archive"]).name,
                            provider_config, config, log)
    assert result["success"] is True and result["config_restored"] is True
    assert not _cached(cfg)  # dropped by the restore path
    os.utime(cfg, ns=(ns, ns))
    assert load_yaml_file(cfg) == {"a": 1}
