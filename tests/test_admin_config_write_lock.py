"""Admin-server config writes: one lock per read-modify-write cycle (#1860) and
``base_hash`` on every write route (#1856).

The concurrency tests hold one request between its read and its write and let a
second one run until it either finishes or is seen waiting for the lock. No
sleeps; every wait has a timeout, so a deadlock fails instead of hanging.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import shutil
import sys
import threading
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import lib.backup  # noqa: E402
import lib.config_audit  # noqa: E402
import lib.config_audit_apply  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402


def _load_admin_server():
    spec = importlib.util.spec_from_file_location(
        "admin_server_config_write_lock", REPO_ROOT / "scripts" / "admin-server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_config_write_lock"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()
HANDLER = admin_server.AdminRequestHandler

TIMEOUT = 10
STALE = "0" * 64
SECTION_URL = "/api/config/project/section"
PIPELINES = {"custom-pipelines": {"mine": {"stages": [
    {"id": "s", "agent": "developer", "task": "t"}]}}}
PIPELINE_SAVE = ("PUT", SECTION_URL, {"section": "quality-pipelines", "data": PIPELINES})
PROJECT_TEXT = """project:
  name: demo
environments:
  FOO: bar
"""


def call(method: str, path: str, body=None) -> tuple:
    """Drive do_PUT/do_POST/do_DELETE without sockets."""
    handler, reply = HANDLER.__new__(HANDLER), {}
    handler.path = path
    handler._check_token = handler._check_origin = lambda: None
    handler._send_json = lambda payload, status=200, **_kw: reply.update(
        payload=payload, status=status)
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    handler.headers = {"Content-Length": str(len(raw))}
    handler.rfile = io.BytesIO(raw)
    getattr(handler, f"do_{method}")()
    return reply["status"], reply["payload"]


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(REPO_ROOT / "config", tmp_path / "config")
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(PROJECT_TEXT, encoding="utf-8")
    monkeypatch.setattr(HANDLER, "root", tmp_path, raising=False)
    monkeypatch.setattr(HANDLER, "mode", "super_admin", raising=False)
    monkeypatch.setattr(HANDLER, "version", "0.0.0", raising=False)
    monkeypatch.setattr(HANDLER, "config_manager",
                        admin_server.ConfigManager(tmp_path, mode="super_admin"), raising=False)
    return tmp_path


def project_path(root: Path) -> Path:
    return root / ".meta-config" / "project.yaml"


def project(root: Path) -> dict:
    return yaml.safe_load(project_path(root).read_text(encoding="utf-8"))


def snapshot(root: Path) -> dict:
    return {str(p): p.read_bytes() for d in ("config", ".meta-config")
            for p in (root / d).rglob("*") if p.is_file()}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# #1860: no lost update                                                       #
# --------------------------------------------------------------------------- #


class WatchedLock:
    """A lock that reports the first contender and fails instead of deadlocking."""

    def __init__(self, progress: threading.Event) -> None:
        self._lock = threading.Lock()
        self._progress = progress

    def __enter__(self):
        if not self._lock.acquire(blocking=False):
            self._progress.set()
            assert self._lock.acquire(timeout=TIMEOUT), "deadlock on a config write lock"

    def __exit__(self, *_exc):
        self._lock.release()


def race(monkeypatch, pause_owner, pause_name: str, first, second) -> tuple:
    """Run ``first``, hold it at ``pause_owner.pause_name`` and run ``second`` meanwhile."""
    paused, release, progress = threading.Event(), threading.Event(), threading.Event()
    for name in ("_PROJECT_CONFIG_WRITE_LOCK", "_ROLE_DEFAULTS_WRITE_LOCK"):
        monkeypatch.setattr(admin_server, name, WatchedLock(progress))
    original = getattr(pause_owner, pause_name)

    def _pausing(*args, **kwargs):
        if threading.current_thread().name == "first" and not paused.is_set():
            paused.set()
            assert release.wait(TIMEOUT), "paused writer was never released"
        return original(*args, **kwargs)

    monkeypatch.setattr(pause_owner, pause_name, _pausing)
    results: dict = {}

    def _run(key, action):
        try:
            results[key] = action()
        finally:
            if key == "second":
                progress.set()

    threads = [threading.Thread(target=_run, args=(key, action), name=key, daemon=True)
               for key, action in (("first", first), ("second", second))]
    threads[0].start()
    assert paused.wait(TIMEOUT), f"first request never reached {pause_name}: {results}"
    threads[1].start()
    assert progress.wait(TIMEOUT), "second request neither finished nor waited for the lock"
    release.set()
    for thread in threads:
        thread.join(TIMEOUT)
        assert not thread.is_alive(), "deadlock"
    return results["first"], results["second"]


def _fleet_put_config(root: Path) -> tuple:
    result = admin_server._fleet_put_config_handler({
        "key": "project", "base_sha256": _sha(project_path(root)),
        "ops": [{"op": "set", "path": "speech-mode", "value": "short"}]})
    return (200 if result["status"] == "ok" else 500), result


def _request(method: str, path: str, body=None):
    return lambda _root: call(method, path, body)


def _section(name: str, data):
    return _request("PUT", SECTION_URL, {"section": name, "data": data})


#: (request, config_manager-style check that its update survived)
WRITERS = {
    "put-config-document": (
        _request("PUT", "/api/config/project", {"speech-mode": "short"}),
        lambda cfg: cfg["speech-mode"] == "short"),
    "section": (_section("speech-mode", "short"), lambda cfg: cfg["speech-mode"] == "short"),
    "section-provider-isolation-unset": (
        _section("provider-isolation", ""), lambda cfg: "provider-isolation" not in cfg),
    "submodule-protection": (
        _request("PUT", "/api/submodule-protection", {"enabled": True, "override_text": "x"}),
        lambda cfg: cfg["submodule-protection"] == "x"),
    "submodule-protection-restore": (
        _request("PUT", "/api/submodule-protection", {"restore_default": True}),
        lambda cfg: "submodule-protection" not in cfg),
    "model-source": (
        _request("POST", "/api/model-source", {"provider": "Claude", "source": "registry"}),
        lambda cfg: cfg["model-source-preference"] == {"Claude": "registry"}),
    "model-source-batch": (
        _request("POST", "/api/model-source/batch", {"preferences": {"Claude": "registry"}}),
        lambda cfg: cfg["model-source-preference"] == {"Claude": "registry"}),
    "model-sources": (
        _request("POST", "/api/model-sources", {"include_deprecated": True}),
        lambda cfg: cfg["model-catalog"] == {"include_deprecated": True}),
    "model-inherit": (
        _request("POST", "/api/model-inherit", {"provider": "Claude", "enabled": True}),
        lambda cfg: cfg["model-inherit-main-chat"] == {"Claude": True}),
    "delete-environment": (
        _request("DELETE", "/api/environments/FOO"),
        lambda cfg: "FOO" not in cfg["environments"]),
    "fleet-put-config": (_fleet_put_config, lambda cfg: cfg["speech-mode"] == "short"),
}


@pytest.mark.parametrize("writer", sorted(WRITERS))
def test_parallel_pipeline_save_is_not_lost(root: Path, monkeypatch, writer: str):
    request, survived = WRITERS[writer]
    first, second = race(monkeypatch, admin_server.ConfigManager, "write",
                         lambda: request(root), lambda: call(*PIPELINE_SAVE))
    assert (first[0], second[0]) == (200, 200), (first, second)
    assert survived(project(root))
    assert project(root)["quality-pipelines"] == PIPELINES


def test_config_audit_apply_does_not_lose_a_pipeline_save(root: Path, monkeypatch):
    project_path(root).write_text(PROJECT_TEXT + "roles:\n  - gone\n", encoding="utf-8")
    report = lib.config_audit.AuditReport()
    monkeypatch.setattr(lib.config_audit, "audit_config", lambda *_a: report)
    monkeypatch.setattr(type(report), "deprecated_roles",
                        property(lambda _self: ["gone"]), raising=False)
    first, second = race(
        monkeypatch, lib.config_audit_apply, "write_atomic",
        lambda: call("POST", "/api/config-audit/apply"), lambda: call(*PIPELINE_SAVE))
    assert (first[0], second[0]) == (200, 200), (first, second)
    assert project(root).get("roles") is None
    assert project(root)["quality-pipelines"] == PIPELINES


def _backup(root: Path, backup_dir: str | None = None) -> str:
    """Archive the current project.yaml (plus .claude/) and then change it."""
    (root / ".claude").mkdir()
    (root / ".claude" / "x.md").write_text("x", encoding="utf-8")
    providers = load_providers_config(root)
    if backup_dir:
        archive = lib.backup.backup_provider_dir(
            root, "Claude", providers, {}, SyncLog(), backup_dir_name=backup_dir).name
    else:
        archive = Path(lib.backup.create_backup(
            root, ["Claude"], providers, {}, SyncLog())["archive"]).name
    project_path(root).write_text(PROJECT_TEXT + "speech-mode: full\n", encoding="utf-8")
    return archive


@pytest.mark.parametrize("route", ["restore", "activate"])
def test_restore_waits_for_a_running_writer(root: Path, monkeypatch, route: str):
    """Restore overwrites project.yaml: a writer that read before it must not write after it."""
    if route == "restore":
        archive = _backup(root)
        restore = ("POST", "/api/backups/restore", {"archive_name": archive})
    else:
        _backup(root, ".backup/provider-deactivation")
        restore = ("POST", "/api/provider-deactivation/activate", {"providers": ["Claude"]})
    first, second = race(monkeypatch, admin_server.ConfigManager, "write",
                         lambda: call(*PIPELINE_SAVE), lambda: call(*restore))
    assert (first[0], second[0]) == (200, 200), (first, second)
    assert project_path(root).read_text(encoding="utf-8") == PROJECT_TEXT


def test_restore_reads_project_config_under_the_lock(root: Path, monkeypatch):
    """The archive lookup must use the config read under the lock (no read before it)."""
    archive = _backup(root)
    locked_at_read: list = []
    original_read = admin_server.ConfigManager.read

    def _recording_read(self, key):
        if key == "project":
            locked_at_read.append(admin_server._PROJECT_CONFIG_WRITE_LOCK.locked())
        return original_read(self, key)

    monkeypatch.setattr(admin_server.ConfigManager, "read", _recording_read)
    status, _body = call("POST", "/api/backups/restore", {"archive_name": archive})
    assert status == 200
    assert locked_at_read and all(locked_at_read), locked_at_read


def test_setup_config_does_not_get_overwritten(root: Path, monkeypatch):
    """A writer that saw no project.yaml must not replace the one setup creates."""
    project_path(root).unlink()
    first, second = race(
        monkeypatch, admin_server.ConfigManager, "write", lambda: call(*PIPELINE_SAVE),
        lambda: call("POST", "/api/setup/config", {
            "name": "demo", "prefix": "dm", "providers": ["Claude"], "git_platform": "GitHub"}))
    assert (first[0], second[0]) == (200, 409), (first, second)


# --------------------------------------------------------------------------- #
# #1856: base_hash                                                            #
# --------------------------------------------------------------------------- #

PAIR = {"id": "p", "generator": "developer", "critic": "code-reviewer", "max_iterations": 1}

#: Routes that honour base_hash: (method, path, body, file the hash belongs to)
HONOURING = {
    "put-config-document": ("PUT", "/api/config/project", {"speech-mode": "short"}, "project"),
    "put-role-defaults": ("PUT", "/api/config/role-defaults", None, "framework"),
    "section": ("PUT", SECTION_URL, {"section": "speech-mode", "data": "short"}, "project"),
    "section-pipelines": (*PIPELINE_SAVE, "project"),
    "section-provider-isolation-unset": (
        "PUT", SECTION_URL, {"section": "provider-isolation", "data": ""}, "project"),
    "submodule-protection": ("PUT", "/api/submodule-protection", {"enabled": False}, "project"),
    "model-source": ("POST", "/api/model-source",
                     {"provider": "Claude", "source": "registry"}, "project"),
    "model-source-batch": ("POST", "/api/model-source/batch",
                           {"preferences": {"Claude": "registry"}}, "project"),
    "model-sources": ("POST", "/api/model-sources", {"include_deprecated": True}, "project"),
    "model-inherit": ("POST", "/api/model-inherit",
                      {"provider": "Claude", "enabled": True}, "project"),
    "delete-environment": ("DELETE", "/api/environments/FOO", None, "project"),
    "config-audit-apply": ("POST", "/api/config-audit/apply", None, "project"),
    "put-pipelines": ("PUT", "/api/pipelines/mine", PIPELINES["custom-pipelines"]["mine"],
                      "framework"),
    "post-reflection-pair": ("POST", "/api/reflection-pairs", PAIR, "framework"),
    "put-reflection-pair": ("PUT", "/api/reflection-pairs/p", PAIR, "framework"),
}


@pytest.mark.parametrize("name", sorted(HONOURING))
def test_stale_base_hash_is_409_and_nothing_changes(root: Path, name: str):
    method, path, body, target = HONOURING[name]
    file = project_path(root) if target == "project" else root / "config" / "role-defaults.yaml"
    if name == "put-role-defaults":
        body = yaml.safe_load(file.read_text(encoding="utf-8"))
    before = snapshot(root)
    status, reply = call(method, f"{path}?base_hash={STALE}", body)
    assert (status, reply.get("error")) == (409, "stale"), reply
    assert snapshot(root) == before

    status, reply = call(method, f"{path}?base_hash={_sha(file)}&allow_lossy=1", body)
    assert status == 200, reply


def _write_routes() -> list:
    routes = [("PUT", p) for p in HANDLER._PUT_EXACT_ROUTES]
    routes += [("PUT", p + "x") for p, _ in HANDLER._PUT_PREFIX_ROUTES]
    routes += [("POST", p) for p in HANDLER._POST_EXACT_ROUTES]
    routes += [("DELETE", p + "x") for p, _ in HANDLER._DELETE_PREFIX_ROUTES]
    return routes


HONOURED_PATHS = {(m, p) for m, p, _b, _t in HONOURING.values()} | {
    ("PUT", "/api/pipelines"), ("PUT", "/api/reflection-pairs"),
    ("PUT", "/api/pipelines/x"), ("PUT", "/api/reflection-pairs/x"),
    ("DELETE", "/api/pipelines/x"), ("DELETE", "/api/reflection-pairs/x"),
    ("DELETE", "/api/environments/x")}


@pytest.mark.parametrize(
    "method,path", [r for r in _write_routes() if r not in HONOURED_PATHS])
def test_route_without_base_hash_support_rejects_it(root: Path, method: str, path: str):
    before = snapshot(root)
    status, reply = call(method, f"{path}?base_hash={STALE}", {})
    assert status == 400 and "base_hash is not supported" in reply["detail"], (status, reply)
    assert snapshot(root) == before
