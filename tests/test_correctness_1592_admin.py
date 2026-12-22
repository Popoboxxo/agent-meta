"""Regression tests for issue #1592 correctness cluster, WP1.

Covers:
  * C24 — ``_publish_create_only`` fallback must remove a partial target on a
    write failure instead of leaving a truncated file behind.
  * C25 — ``ModelsService._collect_models`` must not raise/500 on a corrupt
    model registry or pricing overlay.
  * C26 — concurrent ``project.yaml`` read-modify-write requests must not lose
    updates (``_route_put_config`` / ``_write_project_section``).
  * C10 — ``mcp.sync_secrets_template`` writes ``secrets.local.yaml``
    atomically (``write_atomic(..., private=True)``) and never truncates the
    original on a write failure.
"""

from __future__ import annotations

import errno
import importlib.util
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
import yaml

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))


def _load_admin_server():
    """Load ``admin-server.py`` under a dedicated module name for this file."""
    spec = importlib.util.spec_from_file_location("admin_server_wp1_1592", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_wp1_1592"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


# --------------------------------------------------------------------------- #
# C24 — _publish_create_only
# --------------------------------------------------------------------------- #


def test_publish_create_only_removes_partial_target_on_write_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path / "source.tmp"
    tmp.write_bytes(b"payload")
    target = tmp_path / "target.yaml"

    def _no_link(src: Any, dst: Any) -> None:
        raise OSError(errno.EPERM, "hard links not supported")

    real_fdopen = os.fdopen

    class _FailingFh:
        def __init__(self, fh: Any) -> None:
            self._fh = fh

        def __enter__(self) -> "_FailingFh":
            return self

        def __exit__(self, *exc: Any) -> bool:
            self._fh.close()
            return False

        def write(self, data: bytes) -> int:
            raise OSError(errno.ENOSPC, "no space left on device")

    monkeypatch.setattr(admin_server.os, "link", _no_link)
    monkeypatch.setattr(
        admin_server.os, "fdopen", lambda fd, mode: _FailingFh(real_fdopen(fd, mode))
    )

    with pytest.raises(OSError):
        admin_server._publish_create_only(tmp, target)

    assert not target.exists(), "partial target file left behind after failed write"


# --------------------------------------------------------------------------- #
# C25 — ModelsService._collect_models resilience
# --------------------------------------------------------------------------- #


def _make_models_handler(root: Path) -> Any:
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin"
    )
    return handler


def test_collect_models_corrupt_registry_returns_empty_without_raising(
    tmp_path: Path,
) -> None:
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    generated = tmp_path / "config" / "generated"
    generated.mkdir(parents=True)
    (generated / "model-registry.json").write_text("{not valid json", encoding="utf-8")

    handler = _make_models_handler(tmp_path)
    models = handler._models_service()._collect_models()
    assert models == []

    captured: dict[str, Any] = {}

    def _send_json(payload: Any, status: int = 200) -> Any:
        captured["payload"] = payload
        captured["status"] = status
        return None

    handler._send_json = _send_json
    handler._handle_get_models()
    assert captured["status"] == 200
    assert captured["payload"] == {"models": []}


def test_collect_models_corrupt_pricing_overlay_keeps_registry_models(
    tmp_path: Path,
) -> None:
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    config_dir = tmp_path / "config"
    generated = config_dir / "generated"
    generated.mkdir(parents=True)
    (generated / "model-registry.json").write_text(
        json.dumps({"models": [
            {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6",
             "provider": "anthropic", "input_cost_api": 3.0, "output_cost_api": 15.0},
        ]}),
        encoding="utf-8",
    )
    (config_dir / "pricing-overlay.yaml").write_text(
        "prices: [unclosed\n", encoding="utf-8"
    )

    handler = _make_models_handler(tmp_path)
    models = handler._models_service()._collect_models()
    assert [m["id"] for m in models] == ["claude-sonnet-4-6"]
    assert models[0]["input_cost"] == 3.0
    assert models[0]["output_cost"] == 15.0
    assert models[0]["input_source"] == "API"


def test_collect_models_corrupt_override_registry_falls_back_to_framework_registry(
    tmp_path: Path,
) -> None:
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    generated = tmp_path / "config" / "generated"
    generated.mkdir(parents=True)
    (generated / "model-registry.json").write_text(
        json.dumps({"models": [
            {"id": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6",
             "provider": "anthropic", "input_cost_api": 3.0, "output_cost_api": 15.0},
        ]}),
        encoding="utf-8",
    )
    override_dir = tmp_path / ".meta-config" / "generated"
    override_dir.mkdir(parents=True)
    (override_dir / "model-registry.json").write_text("not-json", encoding="utf-8")

    handler = _make_models_handler(tmp_path)
    models = handler._models_service()._collect_models()
    assert [m["id"] for m in models] == ["claude-sonnet-4-6"]


# --------------------------------------------------------------------------- #
# C26 — concurrent project.yaml read-modify-write
# --------------------------------------------------------------------------- #


class _BlockingConfigManager(admin_server.ConfigManager):
    """ConfigManager whose ``read('project')`` waits for a second reader.

    Under the process-wide write lock only one thread ever reaches the barrier,
    so the wait times out and the first writer completes before the second
    reads. Without the lock both threads read the same stale state and one
    update is lost.
    """

    def __init__(self, root: Path) -> None:
        super().__init__(root, mode="project_admin")
        self._barrier = threading.Barrier(2)

    def read(self, key: str) -> dict:
        data = super().read(key)
        if key == "project":
            try:
                self._barrier.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
        return data


def _run_two_writers(
    root: Path,
    bodies: list[dict[str, Any]],
    route: str,
) -> tuple[list[BaseException], dict]:
    manager = _BlockingConfigManager(root)
    schema_dst = root / "config" / "project-config.schema.json"
    if not schema_dst.exists():
        schema_dst.parent.mkdir(parents=True, exist_ok=True)
        schema_dst.write_bytes(
            (Path(__file__).resolve().parent.parent
             / "config" / "project-config.schema.json").read_bytes()
        )
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = manager
    errors: list[BaseException] = []
    start = threading.Barrier(2)

    def _worker(body: dict[str, Any]) -> None:
        try:
            handler = admin_server.AdminRequestHandler.__new__(
                admin_server.AdminRequestHandler
            )
            handler._read_body = lambda b=body: b
            handler._send_json = lambda *a, **k: None
            start.wait(timeout=5)
            if route == "put_config":
                handler._route_put_config("project")
            else:
                handler._write_project_section()
        except BaseException as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(b,)) for b in bodies]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in threads), "writer thread did not finish"
    return errors, manager.read("project")


def test_put_config_concurrent_project_writes_keep_both_updates(
    tmp_path: Path,
) -> None:
    (tmp_path / ".meta-config").mkdir()
    errors, persisted = _run_two_writers(
        tmp_path,
        [{"viz": {"enabled": True}}, {"backup": {"b": 2}}],
        "put_config",
    )
    assert errors == []
    assert persisted.get("viz") == {"enabled": True}, persisted
    assert persisted.get("backup") == {"b": 2}, persisted


def test_write_project_section_concurrent_writes_keep_both_updates(
    tmp_path: Path,
) -> None:
    (tmp_path / ".meta-config").mkdir()
    errors, persisted = _run_two_writers(
        tmp_path,
        [
            {"section": "viz", "data": {"enabled": True}},
            {"section": "backup", "data": {"b": 2}},
        ],
        "write_section",
    )
    assert errors == []
    assert persisted.get("viz") == {"enabled": True}, persisted
    assert persisted.get("backup") == {"b": 2}, persisted


# --------------------------------------------------------------------------- #
# C10 — mcp.sync_secrets_template atomic write
# --------------------------------------------------------------------------- #


def test_sync_secrets_template_uses_private_atomic_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lib import io as lib_io
    from lib.log import SyncLog
    from lib import mcp as mcp_mod

    secrets_path = tmp_path / ".meta-config" / "secrets.local.yaml"
    secrets_path.parent.mkdir(parents=True)
    secrets_path.write_text("OLD_KEY: keep-me\n", encoding="utf-8")

    calls: list[dict[str, Any]] = []
    real_write_atomic = lib_io.write_atomic

    def _spy(path: Path, content: str, mode: str = "w", *, private: bool = False) -> None:
        calls.append({"path": Path(path), "content": content, "private": private})
        real_write_atomic(path, content, mode=mode, private=private)

    monkeypatch.setattr(mcp_mod, "_required_secrets_by_server",
                        lambda *a, **k: {"srv": ["NEW_KEY"]})
    monkeypatch.setattr(mcp_mod, "write_atomic", _spy, raising=False)

    log = SyncLog()
    mcp_mod.sync_secrets_template(tmp_path, tmp_path, {}, log, dry_run=False)

    assert len(calls) == 1, "sync_secrets_template must write via write_atomic"
    assert calls[0]["private"] is True
    assert calls[0]["path"] == secrets_path
    result = yaml.safe_load(secrets_path.read_text(encoding="utf-8"))
    assert result["OLD_KEY"] == "keep-me"
    assert result["NEW_KEY"] == ""


def test_sync_secrets_template_write_failure_preserves_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lib.log import SyncLog
    from lib import mcp as mcp_mod

    secrets_path = tmp_path / ".meta-config" / "secrets.local.yaml"
    secrets_path.parent.mkdir(parents=True)
    original = "OLD_KEY: keep-me\n"
    secrets_path.write_text(original, encoding="utf-8")

    def _failing_write_atomic(*a: Any, **k: Any) -> None:
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(mcp_mod, "_required_secrets_by_server",
                        lambda *a, **k: {"srv": ["NEW_KEY"]})
    monkeypatch.setattr(mcp_mod, "write_atomic", _failing_write_atomic, raising=False)

    log = SyncLog()
    with pytest.raises(OSError):
        mcp_mod.sync_secrets_template(tmp_path, tmp_path, {}, log, dry_run=False)

    assert secrets_path.read_text(encoding="utf-8") == original


def test_sync_secrets_template_concurrent_updates_keep_both_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lib import io as lib_io
    from lib.log import SyncLog
    from lib import mcp as mcp_mod

    secrets_path = tmp_path / ".meta-config" / "secrets.local.yaml"
    secrets_path.parent.mkdir(parents=True)
    secrets_path.write_text("OLD_KEY: keep-me\n", encoding="utf-8")

    real_load = mcp_mod._load_yaml_or_json
    barrier = threading.Barrier(2)

    def _blocking_load(path: Path):
        data = real_load(path)
        try:
            barrier.wait(timeout=0.5)
        except threading.BrokenBarrierError:
            pass
        return data

    key_by_thread = {"T1": "KEY_A", "T2": "KEY_B"}
    errors: list[BaseException] = []

    def _required(*a: Any, **k: Any) -> dict[str, list[str]]:
        return {"srv": [key_by_thread[threading.current_thread().name]]}

    monkeypatch.setattr(mcp_mod, "_required_secrets_by_server", _required)
    monkeypatch.setattr(mcp_mod, "_load_yaml_or_json", _blocking_load)
    monkeypatch.setattr(mcp_mod, "write_atomic", lib_io.write_atomic, raising=False)

    def _worker() -> None:
        try:
            mcp_mod.sync_secrets_template(tmp_path, tmp_path, {}, SyncLog(), dry_run=False)
        except BaseException as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)

    threads = [
        threading.Thread(target=_worker, name="T1"),
        threading.Thread(target=_worker, name="T2"),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert not any(t.is_alive() for t in threads), "sync thread did not finish"
    assert errors == []
    result = yaml.safe_load(secrets_path.read_text(encoding="utf-8"))
    assert result["OLD_KEY"] == "keep-me"
    assert result["KEY_A"] == ""
    assert result["KEY_B"] == ""
