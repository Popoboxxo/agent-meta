"""Security regression tests for issue #1592 work package 3.

Covers:
* bounded request-body reads on every admin-server POST/PUT path (413/400
  before any unbounded ``rfile.read``),
* unreadable admin-ui token-file handling (warning + fail-closed preserved).
"""

from __future__ import annotations

import importlib.util
import json
import socket
import sys
import threading
from pathlib import Path
from unittest import mock

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _REPO_ROOT / "scripts" / "admin-server.py"
_SCRIPTS_DIR = str(_REPO_ROOT / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def _load_admin_server():
    spec = importlib.util.spec_from_file_location("admin_server_1592", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_1592"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


class _ExplodingRfile:
    def read(self, _n: int = -1) -> bytes:
        raise AssertionError("rfile.read() must not be called for rejected bodies")


def _bare_handler(content_length: str | None = None) -> tuple[object, dict]:
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    handler.headers = {} if content_length is None else {"Content-Length": content_length}
    handler.rfile = _ExplodingRfile()
    captured: dict = {}

    def _send_json(payload, status=200, **kwargs):  # noqa: ANN001
        captured["payload"] = payload
        captured["status"] = status

    handler._send_json = _send_json
    return handler, captured


# --------------------------------------------------------------------------- #
# Body size limits on all raw body-reading paths                              #
# --------------------------------------------------------------------------- #


_RAW_BODY_HANDLERS = [
    "_handle_post_models_exclude",
    "_handle_post_models_disable",
    "_handle_post_models_enable",
    "_handle_post_pricing_update",
    "_handle_post_pricing_reset",
    "_handle_post_ai_providers_update",
    "_handle_post_tier_presets_update",
]


@pytest.mark.parametrize("method_name", _RAW_BODY_HANDLERS)
def test_oversized_content_length_rejected_without_read(method_name: str) -> None:
    handler, captured = _bare_handler(str(10**9))
    getattr(handler, method_name)()
    assert captured["status"] == 413
    assert captured["payload"]["error"] == "payload_too_large"


def test_read_id_list_rejects_oversized_before_read() -> None:
    handler, _captured = _bare_handler(str(admin_server.MAX_BODY_SIZE + 1))
    with pytest.raises(admin_server.PayloadTooLargeError):
        handler._read_id_list()


def test_read_body_rejects_negative_content_length() -> None:
    handler, _captured = _bare_handler("-5")
    with pytest.raises(ValueError, match="negative Content-Length"):
        handler._read_body()


@pytest.mark.parametrize("method_name", _RAW_BODY_HANDLERS)
def test_invalid_content_length_returns_400(method_name: str) -> None:
    handler, captured = _bare_handler("not-a-number")
    getattr(handler, method_name)()
    assert captured["status"] == 400


def test_read_body_rejects_invalid_content_length() -> None:
    handler, _captured = _bare_handler("not-a-number")
    with pytest.raises(ValueError, match="invalid Content-Length"):
        handler._read_body()


def test_chunked_transfer_encoding_rejected_before_read() -> None:
    handler, _captured = _bare_handler(None)
    handler.headers = {"Transfer-Encoding": "chunked"}
    with pytest.raises(ValueError, match="Transfer-Encoding"):
        handler._read_body()


# --------------------------------------------------------------------------- #
# Real loopback HTTP exchange                                                 #
# --------------------------------------------------------------------------- #


@pytest.fixture
def sockets_ok(request):
    try:
        request.getfixturevalue("socket_enabled")
    except pytest.FixtureLookupError:
        pass


@pytest.fixture
def running_admin_server(tmp_path: Path, sockets_ok):
    root = tmp_path / "project"
    (root / "config").mkdir(parents=True)
    (root / ".meta-config").mkdir(parents=True)
    handler_cls = type(
        "TestAdminHandler1592",
        (admin_server.AdminRequestHandler,),
        {
            "root": root,
            "config_manager": admin_server.ConfigManager(root, mode="project_admin"),
            "sync_executor": mock.Mock(),
            "admin_token": None,
            "allowed_hosts": tuple(admin_server.DEFAULT_ALLOWED_HOSTS),
            "bind_host": "127.0.0.1",
            "bind_port": 0,
            "version": "test",
            "mode": "project_admin",
        },
    )
    server = admin_server._DaemonThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    handler_cls.bind_port = server.server_address[1]
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    try:
        yield server, handler_cls.bind_port, root
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _raw_exchange(server, request_bytes: bytes, *, timeout: float = 4.0) -> bytes:
    with socket.create_connection(
        ("127.0.0.1", server.server_address[1]), timeout=timeout
    ) as sock:
        sock.sendall(request_bytes)
        sock.settimeout(timeout)
        chunks = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


def test_socket_oversized_content_length_returns_413_without_body(
    running_admin_server,
) -> None:
    server, port, _root = running_admin_server
    request = (
        f"POST /api/pricing/update HTTP/1.0\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        f"Content-Length: 1000000000\r\n\r\n"
    ).encode("ascii")
    reply = _raw_exchange(server, request, timeout=4.0)
    assert reply.startswith(b"HTTP/1.0 413"), reply[:80]
    assert b"payload_too_large" in reply


def test_socket_invalid_content_length_returns_400(running_admin_server) -> None:
    server, port, _root = running_admin_server
    request = (
        f"POST /api/pricing/update HTTP/1.0\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        f"Content-Length: garbage\r\n\r\n"
    ).encode("ascii")
    reply = _raw_exchange(server, request, timeout=4.0)
    assert reply.startswith(b"HTTP/1.0 400"), reply[:80]
    assert b"bad_request" in reply


def test_socket_legit_small_body_still_succeeds(running_admin_server) -> None:
    server, port, root = running_admin_server
    body = json.dumps({"ids": ["model-a"]}).encode("utf-8")
    request = (
        f"POST /api/models/exclude HTTP/1.0\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        f"Content-Length: {len(body)}\r\n\r\n"
    ).encode("ascii") + body
    reply = _raw_exchange(server, request, timeout=4.0)
    assert reply.startswith(b"HTTP/1.0 200"), reply[:80]
    assert b'"blacklisted_count": 1' in reply
    assert (root / "config" / "model-curation.yaml").exists()


# --------------------------------------------------------------------------- #
# Token-file error handling (fail-closed preserved)                           #
# --------------------------------------------------------------------------- #


def test_unreadable_token_file_warns_and_returns_none(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist.token"
    with mock.patch.object(admin_server.logger, "warning") as warn:
        result = admin_server._resolve_admin_token(
            cli_token=None,
            config_token=None,
            config_token_file=str(missing),
            env_var_name="ADMIN_UI_TOKEN_1592_ABSENT",
        )
    assert result is None
    warn.assert_called_once()
    assert str(missing) in str(warn.call_args)


def _admin_cfg_with_missing_token_file(tmp_path: Path) -> dict:
    return {
        "bind_host": "127.0.0.1",
        "token": None,
        "token_file": str(tmp_path / "missing.token"),
        "allowed_hosts": list(admin_server.DEFAULT_ALLOWED_HOSTS),
        "enabled": True,
        "port": 7420,
    }


@pytest.fixture
def admin_server_root(tmp_path: Path, monkeypatch):
    # AdminServer.__init__ writes class-level handler state; restore it so
    # these tests cannot leak configuration into later tests.
    cls = admin_server.AdminRequestHandler
    for attr in (
        "config_manager", "sync_executor", "viz_manager", "config_watcher",
        "mode", "root", "version", "bind_host", "bind_port",
        "allowed_hosts", "admin_token",
    ):
        if attr in cls.__dict__:
            monkeypatch.setattr(cls, attr, cls.__dict__[attr])
        else:
            monkeypatch.setattr(cls, attr, None, raising=False)
    root = tmp_path / "root"
    (root / "agents" / "1-generic").mkdir(parents=True)
    return root


def test_non_loopback_bind_with_unreadable_token_file_fails_closed(
    admin_server_root: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("ADMIN_UI_TOKEN", raising=False)
    monkeypatch.setattr(
        admin_server,
        "_load_admin_ui_config",
        lambda _root: _admin_cfg_with_missing_token_file(tmp_path),
    )
    monkeypatch.setattr(admin_server.AdminRequestHandler, "admin_token", None, raising=False)
    with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer"):
        with pytest.raises(ValueError, match="refusing to bind on non-loopback"):
            admin_server.AdminServer(admin_server_root, host="0.0.0.0", port=0)


def test_network_mode_with_unreadable_token_file_fails_closed(
    admin_server_root: Path, tmp_path: Path, monkeypatch
) -> None:
    # Audit #1593: the missing token is no longer replaced by a generated one —
    # a generated token could only be delivered by printing it.
    monkeypatch.delenv("ADMIN_UI_TOKEN", raising=False)
    monkeypatch.setattr(
        admin_server,
        "_load_admin_ui_config",
        lambda _root: _admin_cfg_with_missing_token_file(tmp_path),
    )
    monkeypatch.setattr(admin_server.AdminRequestHandler, "admin_token", None, raising=False)
    with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer"):
        with pytest.raises(ValueError, match="explicit admin token"):
            admin_server.AdminServer(
                admin_server_root, host="0.0.0.0", port=0, mode="network"
            )


def test_loopback_with_unreadable_token_file_stays_local(
    admin_server_root: Path, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.delenv("ADMIN_UI_TOKEN", raising=False)
    monkeypatch.setattr(
        admin_server,
        "_load_admin_ui_config",
        lambda _root: _admin_cfg_with_missing_token_file(tmp_path),
    )
    monkeypatch.setattr(admin_server.AdminRequestHandler, "admin_token", None, raising=False)
    with mock.patch.object(admin_server, "_DaemonThreadingHTTPServer"):
        admin_server.AdminServer(admin_server_root, host="127.0.0.1", port=0)
    assert admin_server.AdminRequestHandler.admin_token is None
