"""Tests for the Fleet instance client (F1).

Covers Tasks 23-25 of ``docs/plans/2026-10-23-fleet-server-f1-plan.md``:

* Task 23 — settings, fail-closed validation, certificate pinning, revocation.
* Task 24 — status/health, ``read_last_sync``, ``get-logs`` and ``get-config``.
* Task 25 — the admin-server hook ``_maybe_create_fleet_client`` and the
  environment-token inheritance property (AC-47).

Design notes:

* TLS peers are throwaway self-signed certificates created at runtime with
  ``openssl`` inside ``tmp_path``; the tests skip when ``openssl`` is missing.
  No private key is ever stored in the repository.
* Every server binds ``127.0.0.1`` on port ``0`` and is shut down in a
  ``finally``/fixture teardown; all state lives under ``pytest``'s ``tmp_path``.
* No production data: the tokens and secrets in this module are obviously
  synthetic (``amf_...`` / ``EXAMPLE_...``) and carry no meaning.
* The client is driven directly (``_request``/``_call``/``_heartbeat_loop``)
  wherever a thread would only add timing noise; end-to-end pin/revoke paths
  use the real client over a real (fake-protocol) loopback server.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

# --------------------------------------------------------------------------- #
# Module loading                                                              #
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import fleet_client, fleet_protocol

_ADMIN_SERVER_PATH = SCRIPTS_DIR / "admin-server.py"
_admin_server_module: Any = None

#: Synthetic instance token: ``amf_`` + 32 url-safe characters, no meaning.
TOKEN = "amf_" + "Q7n2v8xK4mP9rT3wY6zA1bC5dE8fG2hJ"
OTHER_TOKEN = "amf_" + "Z1y2X3w4V5u6T7s8R9q0P1o2N3m4L5k6"
SYNC_STATUS_REL = Path(".meta-viz") / "sync-status.json"


def _load_admin_server() -> Any:
    """Load ``admin-server.py`` once (hyphenated file name → importlib)."""
    global _admin_server_module
    if _admin_server_module is None:
        spec = importlib.util.spec_from_file_location(
            "admin_server_fleet_client_tests", _ADMIN_SERVER_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _admin_server_module = module
    return _admin_server_module


# --------------------------------------------------------------------------- #
# Fixtures / helpers                                                          #
# --------------------------------------------------------------------------- #


def _write_project(root: Path, *, fleet_block: Any = ..., extra: Mapping[str, Any] | None = None) -> Path:
    """Write a minimal valid ``.meta-config/project.yaml`` and return its path."""
    config: dict[str, Any] = dict(extra or {})
    if fleet_block is not ...:
        config["fleet"] = fleet_block
    config_path = Path(root) / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return config_path


def _write_token(root: Path, token: str = TOKEN, name: str = "fleet.token") -> Path:
    path = Path(root) / name
    path.write_text(token + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def _write_sync_status(root: Path, payload: Mapping[str, Any]) -> Path:
    path = Path(root) / SYNC_STATUS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _settings(root: Path, *, host: str = "127.0.0.1", port: int = 9,
              use_tls: bool = False,
              fingerprints: tuple[str, ...] = (),
              token_file: Path | None = None,
              allow_remote_write: bool = False,
              heartbeat_interval: int = 30) -> fleet_client.FleetSettings:
    """Build ``FleetSettings`` directly; config-driven paths are covered separately."""
    scheme = "https" if use_tls else "http"
    return fleet_client.FleetSettings(
        url=f"{scheme}://{host}:{port}", host=host, port=port, use_tls=use_tls,
        token_file=token_file, fingerprints=tuple(fingerprints),
        allow_remote_write=allow_remote_write, heartbeat_interval=heartbeat_interval)


def _ensure_state_dir(root: Path) -> None:
    """Create ``.meta-viz``; the client's ``AuditLog`` never creates its parent dir."""
    (Path(root) / ".meta-viz").mkdir(parents=True, exist_ok=True)


def _audit_events(root: Path) -> list[Mapping[str, Any]]:
    path = Path(root) / fleet_client.AUDIT_FILE
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _json_response(status: int, payload: Mapping[str, Any]) -> tuple[int, bytes]:
    return status, json.dumps(payload).encode("utf-8")


def _http_response(status: int, payload: bytes) -> bytes:
    reason = {200: "OK", 401: "Unauthorized", 403: "Forbidden"}.get(status, "Status")
    return (f"HTTP/1.1 {status} {reason}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\n"
            "Connection: close\r\n\r\n").encode("ascii") + payload


class _FakeFleetServer:
    """Minimal loopback HTTP server that records requests and answers a responder."""

    def __init__(self, responder: Callable[[Mapping[str, Any]], tuple[int, bytes]]):
        self._responder = responder
        self._closed = False
        self.requests: list[dict[str, Any]] = []
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(8)
        self._sock.settimeout(0.2)
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, name="test-fleet-fake-server", daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._closed:
            try:
                conn, _ = self._sock.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            try:
                self._handle(conn)
            except (OSError, ValueError):
                pass
            finally:
                conn.close()

    def _handle(self, conn: socket.socket) -> None:
        conn.settimeout(5.0)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf += chunk
        head, _, body = buf.partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1").split("\r\n")
        method, target, _version = lines[0].split(" ", 2)
        headers: dict[str, str] = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        length = int(headers.get("content-length", "0") or 0)
        while len(body) < length:
            chunk = conn.recv(4096)
            if not chunk:
                break
            body += chunk
        record = {"method": method, "target": target, "headers": headers,
                  "body": body.decode("utf-8", "replace"), "raw_head": head}
        self.requests.append(record)
        status, payload = self._responder(record)
        conn.sendall(_http_response(status, payload))

    def close(self) -> None:
        self._closed = True
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=3.0)


def _make_cert(tmp_path: Path, name: str) -> tuple[Path, Path]:
    """Create a throwaway self-signed RSA cert/key pair with ``openssl``."""
    if shutil.which("openssl") is None:
        pytest.skip("openssl is not available; TLS pinning test skipped")
    cert, key = tmp_path / f"{name}.pem", tmp_path / f"{name}.key"
    result = subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
         "-keyout", str(key), "-out", str(cert), "-days", "1", "-subj", "/CN=localhost"],
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        pytest.skip(f"openssl could not create a test certificate: {result.stderr[-200:]}")
    return cert, key


def _cert_fingerprint(cert_path: Path) -> str:
    der = ssl.PEM_cert_to_DER_cert(cert_path.read_text(encoding="ascii"))
    return fleet_protocol.cert_fingerprint(der)


class _CountingTLSServer:
    """TLS server on loopback that counts *application* bytes it receives.

    The TLS handshake itself is not counted — the property under test is that
    no HTTP request byte (in particular no ``Authorization`` header) leaves the
    client before the pin check.
    """

    def __init__(self, cert: Path, key: Path, *, respond: bool):
        self.application_bytes = 0
        self._closed = False
        self._respond = respond
        self._context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._context.load_cert_chain(certfile=str(cert), keyfile=str(key))
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(4)
        self._sock.settimeout(0.2)
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, name="test-fleet-tls-server", daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._closed:
            try:
                raw, _ = self._sock.accept()
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            try:
                self._handle(raw)
            except (OSError, ssl.SSLError, ValueError):
                pass
            finally:
                raw.close()

    def _handle(self, raw: socket.socket) -> None:
        raw.settimeout(5.0)
        with self._context.wrap_socket(raw, server_side=True) as tls:
            buf = b""
            while b"\r\n\r\n" not in buf:
                try:
                    chunk = tls.recv(4096)
                except (ssl.SSLError, OSError):
                    return
                if not chunk:
                    return
                self.application_bytes += len(chunk)
                buf += chunk
            head, _, body = buf.partition(b"\r\n\r\n")
            # Drain the whole request body before answering. Closing a socket
            # that still has unread bytes queued makes the kernel send RST, and
            # the RST destroys the response the client has not read yet -- the
            # cause of the intermittent ``ConnectionResetError`` on
            # ``getresponse()``. Draining also makes ``application_bytes`` the
            # complete request size, header and body.
            length = 0
            for line in head.decode("iso-8859-1").split("\r\n")[1:]:
                name, _, value = line.partition(":")
                if name.strip().lower() == "content-length":
                    length = int(value.strip() or 0)
            while len(body) < length:
                try:
                    chunk = tls.recv(4096)
                except (ssl.SSLError, OSError):
                    return
                if not chunk:
                    return
                body += chunk
                self.application_bytes += len(chunk)
            if self._respond:
                tls.sendall(_http_response(200, b'{"ok": true}'))

    def wait_closed(self) -> None:
        self._closed = True
        try:
            self._sock.close()
        except OSError:
            pass
        self._thread.join(timeout=3.0)


@pytest.fixture()
def fake_server() -> Any:
    """Factory for fake loopback fleet servers; all are closed afterwards."""
    servers: list[_FakeFleetServer] = []

    def factory(responder: Callable[[Mapping[str, Any]], tuple[int, bytes]]) -> _FakeFleetServer:
        server = _FakeFleetServer(responder)
        servers.append(server)
        return server

    yield factory
    for server in servers:
        server.close()


# --------------------------------------------------------------------------- #
# Task 23 — settings, fail-closed validation, pinning, revocation             #
# --------------------------------------------------------------------------- #


def test_http_non_loopback_raises_tls_required(tmp_path: Path) -> None:
    """Plain http is only allowed for loopback; anything else is ``tls_required`` (AC-2)."""
    _write_token(tmp_path)
    _write_project(tmp_path, fleet_block={
        "enabled": True, "url": "http://198.51.100.9:7430", "token-file": "fleet.token"})

    with pytest.raises(fleet_client.FleetConfigError) as excinfo:
        fleet_client.load_fleet_settings(tmp_path)

    assert excinfo.value.code == "tls_required"


def test_https_without_fingerprint_raises(tmp_path: Path) -> None:
    """An https URL without a pin is rejected instead of trusting the PKI (AC-3)."""
    _write_token(tmp_path)
    _write_project(tmp_path, fleet_block={
        "enabled": True, "url": "https://127.0.0.1:7430", "token-file": "fleet.token"})

    with pytest.raises(fleet_client.FleetConfigError) as excinfo:
        fleet_client.load_fleet_settings(tmp_path)

    assert excinfo.value.code == "fingerprint_required"


def test_invalid_fingerprint_code(tmp_path: Path) -> None:
    """Malformed pins (bad format, wrong type, too many entries) fail closed (AC-3)."""
    _write_token(tmp_path)
    good = "sha256:" + "a" * 64
    bad_blocks = [
        {"enabled": True, "url": "https://127.0.0.1:7430", "token-file": "fleet.token",
         "cert-fingerprint": "not-a-fingerprint"},
        {"enabled": True, "url": "https://127.0.0.1:7430", "token-file": "fleet.token",
         "cert-fingerprint": 42},
        {"enabled": True, "url": "https://127.0.0.1:7430", "token-file": "fleet.token",
         "cert-fingerprint": [good, good, good]},
        {"enabled": True, "url": "https://127.0.0.1:7430", "token-file": "fleet.token",
         "cert-fingerprint": [good, 7]},
    ]
    for block in bad_blocks:
        _write_project(tmp_path, fleet_block=block)
        with pytest.raises(fleet_client.FleetConfigError) as excinfo:
            fleet_client.load_fleet_settings(tmp_path)
        assert excinfo.value.code == "invalid_fingerprint", block


def test_group_readable_token_file_raises(tmp_path: Path) -> None:
    """A token file readable by group/other is refused before any request (AC-4)."""
    if os.name == "nt":  # pragma: no cover - mode bits unavailable
        pytest.skip("POSIX permission bits are not enforced on Windows")
    token_file = _write_token(tmp_path)
    os.chmod(token_file, 0o644)
    _write_project(tmp_path, fleet_block={
        "enabled": True, "url": "http://127.0.0.1:7430", "token-file": "fleet.token"})

    with pytest.raises(fleet_client.FleetConfigError) as excinfo:
        fleet_client.load_fleet_settings(tmp_path)

    assert excinfo.value.code == "insecure_token_file"


def test_disabled_or_missing_block_returns_none(tmp_path: Path) -> None:
    """No block, ``enabled: false`` and non-boolean ``enabled`` keep Fleet off (AC-1)."""
    _write_project(tmp_path, extra={"project": {"name": "No Fleet"}})
    assert fleet_client.load_fleet_settings(tmp_path) is None

    for block in ({"enabled": False, "url": "http://127.0.0.1:7430"},
                  {"enabled": "true", "url": "http://127.0.0.1:7430"},
                  {"enabled": 1, "url": "http://127.0.0.1:7430"},
                  "fleet-yes"):
        _write_project(tmp_path, fleet_block=block)
        assert fleet_client.load_fleet_settings(tmp_path) is None, block


def test_pin_mismatch_sends_no_request_bytes(tmp_path: Path) -> None:
    """A pin mismatch closes the socket before the first request byte (AC-7)."""
    server_cert, server_key = _make_cert(tmp_path, "server")
    _unrelated_cert, _unrelated_key = _make_cert(tmp_path, "unrelated")
    pin = _cert_fingerprint(_unrelated_cert)
    token_file = _write_token(tmp_path)
    _ensure_state_dir(tmp_path)

    server = _CountingTLSServer(server_cert, server_key, respond=True)
    try:
        client = fleet_client.FleetClient(
            tmp_path, _settings(tmp_path, port=server.port, use_tls=True,
                                fingerprints=(pin,), token_file=token_file))
        with pytest.raises(fleet_client._Retry) as excinfo:
            client._request("GET", "/v1/poll?wait=25")
    finally:
        server.wait_closed()

    assert excinfo.value.args[0] == "pin_mismatch"
    assert server.application_bytes == 0, "client sent request bytes before the pin check"
    events = [entry for entry in _audit_events(tmp_path) if entry["event"] == "pin_mismatch"]
    assert len(events) == 1
    assert events[0]["outcome"] == "denied"


def test_pin_match_allows_request(tmp_path: Path) -> None:
    """A matching pin lets the request through after the handshake (AC-7)."""
    cert, key = _make_cert(tmp_path, "server")
    token_file = _write_token(tmp_path)

    server = _CountingTLSServer(cert, key, respond=True)
    try:
        client = fleet_client.FleetClient(
            tmp_path, _settings(tmp_path, port=server.port, use_tls=True,
                                fingerprints=(_cert_fingerprint(cert),),
                                token_file=token_file))
        status, data = client._request("POST", "/v1/heartbeat", {"name": "pin-match"})
    finally:
        server.wait_closed()

    assert status == 200
    assert data == {"ok": True}
    assert server.application_bytes > 0
    assert not [entry for entry in _audit_events(tmp_path) if entry["event"] == "pin_mismatch"]


def test_two_fingerprints_rotation(tmp_path: Path) -> None:
    """Two pins allow a rotation overlap window; either match is enough (AC-3)."""
    cert, key = _make_cert(tmp_path, "server")
    _old_cert, _old_key = _make_cert(tmp_path, "old")
    token_file = _write_token(tmp_path)

    server = _CountingTLSServer(cert, key, respond=True)
    try:
        client = fleet_client.FleetClient(
            tmp_path, _settings(tmp_path, port=server.port, use_tls=True,
                                fingerprints=(_cert_fingerprint(_old_cert),
                                              _cert_fingerprint(cert)),
                                token_file=token_file))
        status, _data = client._request("GET", "/v1/poll?wait=1")
    finally:
        server.wait_closed()

    assert status == 200
    assert server.application_bytes > 0


def test_revoked_writes_state_file_and_stops(tmp_path: Path, fake_server: Any) -> None:
    """403 ``instance_revoked`` writes ``fleet-state.json`` and stops the client (AC-12)."""
    token_file = _write_token(tmp_path)
    _ensure_state_dir(tmp_path)
    server = fake_server(lambda record: _json_response(
        403, {"error": {"code": "instance_revoked", "message": "revoked"}}))
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, port=server.port, token_file=token_file))

    with pytest.raises(fleet_client._Halt) as excinfo:
        client._call("POST", "/v1/heartbeat", {})

    assert excinfo.value.args[0] == "revoked"
    state = json.loads((tmp_path / fleet_client.STATE_FILE).read_text(encoding="utf-8"))
    assert state["state"] == "revoked"
    assert state["reason"] == "instance_revoked"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", state["since"])
    assert client._stop.is_set()
    assert [entry for entry in _audit_events(tmp_path) if entry["event"] == "revoke"]


def test_restart_blocked_until_token_mtime_newer(tmp_path: Path, fake_server: Any) -> None:
    """After a revocation the client only restarts once the token file is newer (AC-12)."""
    token_file = _write_token(tmp_path)
    past = time.time() - 3600
    os.utime(token_file, (past, past))
    server = fake_server(lambda record: _json_response(
        403, {"error": {"code": "instance_revoked", "message": "revoked"}}))
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, port=server.port, token_file=token_file))

    with pytest.raises(fleet_client._Halt):
        client._call("POST", "/v1/heartbeat", {})

    client.start()
    assert client._threads == [], "client restarted although the token was not rotated"
    assert not [thread for thread in threading.enumerate()
                if thread.name.startswith("fleet-")]

    server.close()  # keep the restarted threads from re-triggering revocation
    fresh = time.time() + 10
    os.utime(token_file, (fresh, fresh))
    client.start()
    try:
        assert [thread.name for thread in client._threads] == ["fleet-heartbeat", "fleet-poll"]
    finally:
        client.stop()


def test_runtime_disable_sends_deregister(tmp_path: Path, fake_server: Any) -> None:
    """``fleet.enabled`` flipped to false makes the client deregister and stop (AC-13)."""
    token_file = _write_token(tmp_path)
    block = {"enabled": True, "url": "http://127.0.0.1:1", "token-file": "fleet.token"}
    _write_project(tmp_path, fleet_block=block)
    _ensure_state_dir(tmp_path)
    server = fake_server(lambda record: _json_response(200, {"ok": True}))
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, port=server.port, token_file=token_file))

    _write_project(tmp_path, fleet_block=dict(block, enabled=False))
    client._heartbeat_loop()

    assert [record["target"] for record in server.requests] == ["/v1/deregister"]
    assert client._stop.is_set()
    events = [entry for entry in _audit_events(tmp_path) if entry["event"] == "deregister"]
    assert len(events) == 1 and events[0]["outcome"] == "ok"


def test_token_only_in_authorization_header(tmp_path: Path, fake_server: Any) -> None:
    """The token appears only in ``Authorization: Bearer``, never in URL or body (AC-29)."""
    token_file = _write_token(tmp_path)
    server = fake_server(lambda record: _json_response(200, {"ok": True}))
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, port=server.port, token_file=token_file))

    status, _data = client._request("GET", "/v1/poll?wait=25")

    assert status == 200
    record = server.requests[0]
    assert record["headers"]["authorization"] == "Bearer " + TOKEN
    assert TOKEN not in record["target"]
    assert TOKEN not in record["body"]
    assert "token" not in record["target"].lower()


# --------------------------------------------------------------------------- #
# Task 24 — status/health, read_last_sync, get-logs, get-config               #
# --------------------------------------------------------------------------- #


def test_build_status_validates_and_keeps_provider_order(tmp_path: Path) -> None:
    """``build_status`` is a valid ``fleet-status-v1`` body with providers in order (AC-15)."""
    (tmp_path / "agent-meta-version").write_text("9.9.9\n", encoding="utf-8")
    _write_project(tmp_path, fleet_block={"enabled": False}, extra={
        "project": {"name": "Synthetic Fleet Project", "prefix": "sfp"},
        "ai-providers": ["Gemini", "Claude", "Opencode"],
    })
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path, heartbeat_interval=45))

    status = client.build_status()

    assert status["schema"] == "fleet-status-v1"
    assert status["name"] == "Synthetic Fleet Project"
    assert status["prefix"] == "sfp"
    assert status["agent_meta_version"] == "9.9.9"
    assert status["providers"] == ["Gemini", "Claude", "Opencode"]
    assert status["heartbeat_interval"] == 45
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []

    source = (SCRIPTS_DIR / "lib" / "fleet_client.py").read_text(encoding="utf-8")
    for provider in ("Claude", "Gemini", "Opencode"):
        assert f'== "{provider}"' not in source
        assert f"== '{provider}'" not in source


def test_read_last_sync_sync_status_normalizes_timestamp_and_summary(tmp_path: Path) -> None:
    """``sync-status.json`` wins; ISO+offset becomes UTC ``Z``, null summary → "" (AC-16)."""
    _write_sync_status(tmp_path, {
        "last_run_timestamp": "2026-10-23T12:00:00.123456+00:00",
        "last_run_exit_code": 0,
        "last_run_summary": None,
    })

    result = fleet_client.read_last_sync(tmp_path)

    assert result == {"timestamp": "2026-10-23T12:00:00Z", "exit_code": 0,
                      "summary": "", "source": "sync-status"}


def test_read_last_sync_falls_back_to_log_mtime(tmp_path: Path) -> None:
    """Without a status record the ``sync.log`` mtime is used, exit code unknown (AC-16)."""
    (tmp_path / fleet_client.LOG_SOURCES["sync"]).write_text("sync line\n", encoding="utf-8")

    result = fleet_client.read_last_sync(tmp_path)

    assert result is not None
    assert result["source"] == "sync-log-mtime"
    assert result["exit_code"] is None
    assert result["summary"] == ""
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", result["timestamp"])


def test_read_last_sync_none_when_both_missing(tmp_path: Path) -> None:
    """No status file and no sync log means no last-sync record at all (AC-16)."""
    assert fleet_client.read_last_sync(tmp_path) is None


def test_health_rules(tmp_path: Path) -> None:
    """Health is error > degraded > ok with short reasons (IC-7)."""
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    # No project.yaml and no sync record at all: error, both reasons.
    broken = client.build_status()["health"]
    assert broken["state"] == "error"
    assert "project.yaml not loadable" in broken["reasons"]
    assert "no sync record" in broken["reasons"]

    _write_project(tmp_path, extra={"project": {"name": "Health Project"}})

    assert client.build_status()["health"] == {"state": "degraded",
                                               "reasons": ["no sync record"]}

    _write_sync_status(tmp_path, {"last_run_timestamp": "2026-10-23T12:00:00+00:00",
                                  "last_run_exit_code": 0, "last_run_summary": "ok"})
    assert client.build_status()["health"] == {"state": "ok", "reasons": []}

    _write_sync_status(tmp_path, {"last_run_timestamp": "2026-10-23T12:00:00+00:00",
                                  "last_run_exit_code": 7, "last_run_summary": "failed"})
    failed = client.build_status()["health"]
    assert failed["state"] == "error"
    assert "last sync failed with exit code 7" in failed["reasons"]


def test_get_logs_only_allowed_sources_and_lines_range(tmp_path: Path) -> None:
    """``get-logs`` accepts only the two allowlisted sources and 1-200 lines (AC-19)."""
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))
    (tmp_path / fleet_client.LOG_SOURCES["sync"]).write_text(
        "first\nsecond\nthird\n", encoding="utf-8")

    def reject(kind: str, args: Mapping[str, Any], code: str = "invalid_args") -> None:
        ack = client.handle_command({"command_id": "cmd_00000000000000aa",
                                     "type": kind, "args": args})
        assert ack["status"] == "rejected"
        assert ack["error"]["code"] == code

    reject("get-logs", {"source": "../sync.log"})
    reject("get-logs", {"source": ".meta-config/project.yaml"})
    reject("get-logs", {"source": "secrets.local.yaml"})
    reject("get-logs", {"source": "sync", "lines": 0})
    reject("get-logs", {"source": "sync", "lines": 201})
    reject("get-logs", {"source": "sync", "lines": True})
    reject("get-logs", {"source": "sync", "lines": "5"})
    reject("get-logs", {"source": "sync", "lines": 1.5})

    ack = client.handle_command({"command_id": "cmd_00000000000000bb", "type": "get-logs",
                                 "args": {"source": "sync", "lines": 2}})
    assert ack["status"] == "ok"
    assert ack["result"] == {"source": "sync", "lines": ["second", "third"]}
    assert fleet_client.tail_log(tmp_path, "../../etc/passwd", 5) == []


def test_get_logs_redacts_every_line_and_caps_size(tmp_path: Path) -> None:
    """Every log line passes ``redact_text``, is cut at 2000 chars, result ≤ 64 KiB (AC-19)."""
    lines = [f"line {index} bearer {TOKEN} " + "x" * 3000 for index in range(300)]
    (tmp_path / fleet_client.LOG_SOURCES["sync"]).write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    ack = client.handle_command({"command_id": "cmd_00000000000000cc", "type": "get-logs",
                                 "args": {"source": "sync", "lines": 200}})

    assert ack["status"] == "ok"
    rows = ack["result"]["lines"]
    assert 0 < len(rows) <= fleet_client.MAX_LOG_LINES
    for row in rows:
        assert TOKEN not in row
        assert len(row) <= fleet_client.MAX_LOG_LINE
    assert len(json.dumps(ack["result"]).encode("utf-8")) <= fleet_client.MAX_LOGS_RESULT


def test_get_config_only_key_project(tmp_path: Path) -> None:
    """``get-config`` accepts exactly ``key: project`` and rejects everything else (AC-33)."""
    _write_project(tmp_path, extra={"project": {"name": "Key Project"}})
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    for args in ({}, {"key": "fleet"}, {"key": "admin-ui"}, {"key": "project.secrets"},
                 {"key": 1}):
        ack = client.handle_command({"command_id": "cmd_00000000000000dd",
                                     "type": "get-config", "args": args})
        assert ack["status"] == "rejected", args
        assert ack["error"]["code"] == "invalid_args"

    ack = client.handle_command({"command_id": "cmd_00000000000000ee",
                                 "type": "get-config", "args": {"key": "project"}})
    assert ack["status"] == "ok"


def test_get_config_result_is_redacted_and_has_sha256(tmp_path: Path) -> None:
    """The config view is allowlist-redacted and carries the raw-file SHA-256 (AC-35)."""
    config_path = _write_project(tmp_path, extra={
        "project": {"name": "Synthetic Config Project", "prefix": "scp"},
        "admin-ui": {"enabled": True, "port": 8080, "bind-host": "127.0.0.1",
                     "token": "EXAMPLE_ADMIN_SECRET_NOT_REAL"},
        "fleet": {"enabled": True, "url": "http://127.0.0.1:7430"},
    })
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    ack = client.handle_command({"command_id": "cmd_00000000000000ff",
                                 "type": "get-config", "args": {"key": "project"}})

    assert ack["status"] == "ok"
    result = ack["result"]
    assert result["key"] == "project"
    assert re.fullmatch(r"[0-9a-f]{64}", result["sha256"])
    assert result["sha256"] == hashlib.sha256(config_path.read_bytes()).hexdigest()
    assert result["sha256"] == fleet_client.config_file_sha256(config_path)
    view = result["config"]
    assert view["project"]["name"] == "Synthetic Config Project"
    assert view["admin-ui"]["port"] == 8080
    assert view["admin-ui"]["token"] == "[REDACTED]"
    assert view["fleet"]["url"] == "http://127.0.0.1:7430"
    assert "EXAMPLE_ADMIN_SECRET_NOT_REAL" not in json.dumps(result)


def test_no_secrets_local_access() -> None:
    """No Fleet client code path opens ``.meta-config/secrets.local.yaml`` (AC-33)."""
    source = (SCRIPTS_DIR / "lib" / "fleet_client.py").read_text(encoding="utf-8")
    assert "secrets.local" not in source
    assert ".meta-config/secrets" not in source


def test_unknown_and_write_commands_rejected_in_f1(tmp_path: Path) -> None:
    """F1 registers no write handler: unknown and write commands are rejected (IC-4)."""
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    for kind in ("trigger-sync", "put-config", "", None, "Get-Logs"):
        command: dict[str, Any] = {"command_id": "cmd_00000000000000ab", "args": {}}
        if kind is not None:
            command["type"] = kind
        ack = client.handle_command(command)
        assert ack["status"] == "rejected", kind
        assert ack["error"]["code"] == "unknown_command"
    assert client._write_handlers == {}


# --------------------------------------------------------------------------- #
# Task 25 — admin-server hook and env-token inheritance (AC-47)                #
# --------------------------------------------------------------------------- #


def _hook_scenario(root: Path, scenario: str) -> None:
    active_block = {"enabled": True, "url": "http://127.0.0.1:7430",
                    "token-file": "fleet.token"}
    if scenario == "fleet_active":
        _write_token(root)
        _write_project(root, fleet_block=active_block)
    elif scenario == "fleet_disabled":
        _write_token(root)
        _write_project(root, fleet_block=dict(active_block, enabled=False))
    elif scenario == "block_missing":
        _write_project(root, extra={"project": {"name": "Hook No Fleet"}})
    elif scenario == "config_error":
        _write_token(root)
        _write_project(root, fleet_block={"enabled": True, "url": "http://198.51.100.10:7430",
                                          "token-file": "fleet.token"})
    elif scenario == "import_error":
        _write_token(root)
        _write_project(root, fleet_block=active_block)
    else:  # pragma: no cover - guarded by parametrisation
        raise AssertionError(f"unknown scenario {scenario}")


def test_hook_returns_none_without_block_and_starts_no_fleet_thread(tmp_path: Path) -> None:
    """Without a ``fleet`` block the hook stays inert: no client, thread or file (AC-1)."""
    admin_server = _load_admin_server()
    root = tmp_path / "hook-off"
    root.mkdir()
    _write_project(root, extra={"project": {"name": "Inert Hook"}})
    threads_before = {thread.name for thread in threading.enumerate()}

    result = admin_server._maybe_create_fleet_client(root)

    assert result is None
    new_threads = {thread.name for thread in threading.enumerate()} - threads_before
    assert not [name for name in new_threads if name.startswith("fleet-")]
    fleet_files = list((root / ".meta-viz").glob("fleet-*")) if (root / ".meta-viz").exists() else []
    assert fleet_files == []


def test_hook_survives_fleet_config_error(tmp_path: Path, capsys: Any) -> None:
    """A ``FleetConfigError`` degrades Fleet with a stderr line, never the server (AC-2)."""
    admin_server = _load_admin_server()
    root = tmp_path / "hook-invalid"
    root.mkdir()
    _write_token(root)
    _write_project(root, fleet_block={"enabled": True, "url": "http://198.51.100.11:7430",
                                      "token-file": "fleet.token"})

    result = admin_server._maybe_create_fleet_client(root)

    assert result is None
    stderr = capsys.readouterr().err
    assert "Fleet: disabled" in stderr
    assert "tls_required" in stderr


@pytest.mark.parametrize("scenario,expect_client", [
    ("fleet_active", True),
    ("fleet_disabled", False),
    ("block_missing", False),
    ("config_error", False),
    ("import_error", False),
])
def test_hook_scrubs_legacy_env_token_without_trusting_it(
        tmp_path: Path, monkeypatch: Any, capsys: Any,
        scenario: str, expect_client: bool) -> None:
    """``AGENT_META_FLEET_TOKEN`` is scrubbed in every path and never read (AC-47, A4)."""
    admin_server = _load_admin_server()
    root = tmp_path / scenario
    root.mkdir()
    _hook_scenario(root, scenario)
    monkeypatch.setenv("AGENT_META_FLEET_TOKEN", "from-env-EXAMPLE_NOT_A_TOKEN")
    if scenario == "import_error":
        def _raise_import_error(_root: Path) -> None:
            raise ImportError("simulated missing dependency")
        monkeypatch.setattr(admin_server, "_ensure_scripts_on_path", _raise_import_error)

    result = admin_server._maybe_create_fleet_client(root)

    # The value is scrubbed from the process (no child inherits it) but never
    # used as a token: the hook only pops it and warns about the deprecation.
    assert "AGENT_META_FLEET_TOKEN" not in os.environ
    assert "deprecated" in capsys.readouterr().err
    if expect_client:
        assert isinstance(result, fleet_client.FleetClient)
        assert result._token() == TOKEN  # file token, not the env value
        result.stop()
    else:
        assert result is None


def test_env_only_config_disables_fleet(tmp_path: Path, monkeypatch: Any,
                                        capsys: Any) -> None:
    """A block without ``token-file`` fails closed, even with an env token set (IC-5)."""
    admin_server = _load_admin_server()
    root = tmp_path / "env-only"
    root.mkdir()
    _write_project(root, fleet_block={"enabled": True, "url": "http://127.0.0.1:7430"})
    monkeypatch.setenv("AGENT_META_FLEET_TOKEN", TOKEN)

    result = admin_server._maybe_create_fleet_client(root)

    assert result is None
    assert "token_missing" in capsys.readouterr().err


def test_client_starts_without_env_token(tmp_path: Path, monkeypatch: Any) -> None:
    """The documented token-file flow needs no environment variable at all."""
    admin_server = _load_admin_server()
    root = tmp_path / "hook-file"
    root.mkdir()
    _hook_scenario(root, "fleet_active")
    monkeypatch.delenv("AGENT_META_FLEET_TOKEN", raising=False)
    monkeypatch.delenv("AGENT_META_FLEET_ADMIN_TOKEN", raising=False)

    result = admin_server._maybe_create_fleet_client(root)

    assert isinstance(result, fleet_client.FleetClient)
    try:
        assert result.settings.token_file == root / "fleet.token"
        assert result._token() == TOKEN
    finally:
        result.stop()


# --------------------------------------------------------------------------- #
# Task 26 — token outage reporting (review finding 1)                         #
# --------------------------------------------------------------------------- #


def test_missing_token_file_warns_once_and_audits(tmp_path: Path, capsys: Any) -> None:
    """A missing token file stays inert but is reported once per outage (IC-5)."""
    _ensure_state_dir(tmp_path)
    token_file = tmp_path / "fleet.token"
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, token_file=token_file))

    assert client._token() is None
    assert client._token() is None  # still absent: no second line

    stderr = capsys.readouterr().err
    assert stderr.count("token_missing") == 1
    assert str(token_file) in stderr
    events = [event for event in _audit_events(tmp_path)
              if event["event"] == "token_missing"]
    assert len(events) == 1
    assert events[0]["outcome"] == "error"
    assert str(token_file) in events[0]["detail"]

    # The file appears: it is used, and the next outage warns again.
    _write_token(tmp_path)
    assert client._token() == TOKEN
    token_file.unlink()
    assert client._token() is None
    assert capsys.readouterr().err.count("token_missing") == 1


def test_empty_token_file_is_reported_like_missing(tmp_path: Path, capsys: Any) -> None:
    """An empty token file is treated as no token at all, not as a usable one."""
    _ensure_state_dir(tmp_path)
    token_file = tmp_path / "fleet.token"
    token_file.write_text("\n", encoding="utf-8")
    os.chmod(token_file, 0o600)
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, token_file=token_file))

    assert client.token_available() is False
    assert client._token() is None
    assert "token_missing" in capsys.readouterr().err


@pytest.mark.skipif(
    os.name == "nt", reason="POSIX mode bits are not enforced on this platform")
def test_insecure_token_file_warns_once_and_audits_config_invalid(
        tmp_path: Path, capsys: Any) -> None:
    """A 0644 token file fails closed with one stderr note and one audit row."""
    _ensure_state_dir(tmp_path)
    token_file = _write_token(tmp_path)
    os.chmod(token_file, 0o644)
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, token_file=token_file))

    assert client._token() is None
    assert client._token() is None
    stderr = capsys.readouterr().err
    assert stderr.count("config_invalid") == 1
    assert "group/other" in stderr
    events = [event["event"] for event in _audit_events(tmp_path)]
    assert events.count("config_invalid") == 1
    assert "token_missing" not in events


def test_start_banner_claims_enabled_only_with_a_usable_token(
        tmp_path: Path) -> None:
    """The start banner never says ``enabled`` for a configured but inert client."""
    admin_server = _load_admin_server()
    _ensure_state_dir(tmp_path)
    token_file = tmp_path / "fleet.token"
    client = fleet_client.FleetClient(
        tmp_path, _settings(tmp_path, token_file=token_file))

    line, to_stderr = admin_server._fleet_start_banner(client)
    assert to_stderr is True
    assert "enabled" not in line
    assert "inert" in line and "token_missing" in line

    _write_token(tmp_path)
    line, to_stderr = admin_server._fleet_start_banner(client)
    assert to_stderr is False
    assert line.strip().startswith("i  Fleet:   enabled (http://127.0.0.1:9)")

    if os.name != "nt":  # mode bits are not enforced on this platform
        os.chmod(tmp_path / "fleet.token", 0o644)
        line, to_stderr = admin_server._fleet_start_banner(client)
        assert to_stderr is True and "insecure_token_file" in line


def test_diff_does_not_touch_main_or_detached_start() -> None:
    """F1 leaves ``main()`` and ``_admin_start_detached`` free of any Fleet wiring (AC-29)."""
    source = _ADMIN_SERVER_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    targets = {"main", "_admin_start_detached"}
    found: set[str] = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in targets:
            found.add(node.name)
            segment = ast.get_source_segment(source, node) or ""
            assert "fleet" not in segment.lower(), f"{node.name} carries Fleet wiring"

    assert found == targets


# --------------------------------------------------------------------------- #
# Model catalog in the heartbeat and the refresh command (#1609, IC-6)        #
# --------------------------------------------------------------------------- #

_PROVIDERS_DOCUMENT = {
    "model-catalog": {"adapters": {}},
    "providers": {
        "Opencode": {"catalog-sources": ["static"]},
        "Claude": {"catalog-sources": ["static"]},
    },
}


def _write_providers_config(root: Path, *, submodule: bool = False) -> Path:
    """Write a synthetic ``config/ai-providers.yaml`` (top level or ``.agent-meta``)."""
    base = Path(root) / (".agent-meta" if submodule else "") / "config"
    base.mkdir(parents=True, exist_ok=True)
    path = base / "ai-providers.yaml"
    path.write_text(yaml.safe_dump(_PROVIDERS_DOCUMENT, sort_keys=False),
                    encoding="utf-8")
    return path


def _catalog(provider: str, *, count: int = 2, source: str = "modelsdev") -> Any:
    from lib import provider_catalog

    models = [
        provider_catalog.CatalogEntry(
            id=f"{provider}-{index}", raw_id=f"m{index}", name=f"Model {index}",
            provider="ns")
        for index in range(count)
    ]
    return provider_catalog.ProviderCatalog(
        provider=provider, source=source, sources=[source], models=models,
        fetched_at="2026-12-17T10:00:00Z", stale=False, error=None,
        static_only=False, live=True, registry_live=True,
        catalog_version="abc123abc123", source_status=[])


def test_build_status_fills_model_catalog_from_provider_catalog(
        tmp_path: Path, monkeypatch: Any) -> None:
    """``build_status`` adds the catalog summary and stays a valid heartbeat."""
    from lib import provider_catalog

    _write_project(tmp_path, fleet_block={"enabled": False}, extra={
        "project": {"name": "Catalog Fixture", "prefix": "cf"},
        "ai-providers": ["Opencode", "Claude"],
    })
    _write_providers_config(tmp_path)
    seen: dict[str, Any] = {}

    def _fake_get_all_catalogs(ctx: Any, providers: Any = None) -> list[Any]:
        seen["ctx"] = ctx
        seen["providers"] = providers
        return [_catalog("Opencode", count=3), _catalog("Claude", count=1,
                                                        source="static")]

    monkeypatch.setattr(provider_catalog, "get_all_catalogs", _fake_get_all_catalogs)
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert status["model_catalog"] == [
        {"provider": "Opencode", "source": "modelsdev", "count": 3,
         "fetched_at": "2026-12-17T10:00:00Z",
         "catalog_version": "abc123abc123"},
        {"provider": "Claude", "source": "static", "count": 1,
         "fetched_at": "2026-12-17T10:00:00Z",
         "catalog_version": "abc123abc123"},
    ]
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []
    ctx = seen["ctx"]
    assert isinstance(ctx, provider_catalog.CatalogContext)
    assert ctx.root == tmp_path
    assert ctx.force is False
    assert set(ctx.providers_config["providers"]) == {"Opencode", "Claude"}


def test_build_status_reading_providers_config_from_submodule_layout(
        tmp_path: Path, monkeypatch: Any) -> None:
    """The framework config is found under ``.agent-meta`` in consumer projects."""
    from lib import provider_catalog

    _write_project(tmp_path, fleet_block={"enabled": False})
    _write_providers_config(tmp_path, submodule=True)
    monkeypatch.setattr(provider_catalog, "get_all_catalogs",
                        lambda ctx, providers=None: [_catalog("Opencode")])
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert [row["provider"] for row in status["model_catalog"]] == ["Opencode"]


def test_build_status_model_catalog_failure_never_breaks_the_heartbeat(
        tmp_path: Path, monkeypatch: Any) -> None:
    """A raising catalog (or a missing providers registry) leaves ``[]`` behind."""
    from lib import provider_catalog

    _write_project(tmp_path, fleet_block={"enabled": False})
    _write_providers_config(tmp_path)

    def _boom(ctx: Any, providers: Any = None) -> list[Any]:
        raise RuntimeError("catalog exploded")

    monkeypatch.setattr(provider_catalog, "get_all_catalogs", _boom)
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert status["model_catalog"] == []
    assert status["schema"] == "fleet-status-v1"
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []


def test_build_status_without_providers_config_keeps_an_empty_catalog(
        tmp_path: Path, monkeypatch: Any) -> None:
    """No ``ai-providers.yaml`` means no catalog work and no error."""
    from lib import provider_catalog

    _write_project(tmp_path, fleet_block={"enabled": False})
    calls: list[Any] = []
    monkeypatch.setattr(provider_catalog, "get_all_catalogs",
                        lambda ctx, providers=None: calls.append(ctx) or [])
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert status["model_catalog"] == []
    assert calls == []


def test_build_status_caps_model_catalog_at_64_rows(
        tmp_path: Path, monkeypatch: Any) -> None:
    """The heartbeat never carries more than the schema allows (64 items)."""
    from lib import provider_catalog

    _write_project(tmp_path, fleet_block={"enabled": False})
    _write_providers_config(tmp_path)
    monkeypatch.setattr(provider_catalog, "get_all_catalogs",
                        lambda ctx, providers=None: [_catalog(f"P{index}")
                                                     for index in range(70)])
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert len(status["model_catalog"]) == 64
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []


def test_validate_write_args_accepts_refresh_models() -> None:
    """``refresh-models`` takes exactly ``provider``: a string <=64 or null."""
    validate = fleet_client.validate_write_args

    assert validate("refresh-models", {"provider": "Opencode"}) is None
    assert validate("refresh-models", {"provider": None}) is None
    assert validate("refresh-models", {"provider": "p" * 64}) is None

    for args in ({"provider": "p" * 65}, {"provider": 7},
                 {"provider": True}, {"provider": ""},
                 {"provider": "Opencode", "extra": 1}, {}, None, ("provider",)):
        result = validate("refresh-models", args)
        assert result is not None, args
        assert result[0] == "invalid_args", (args, result)


def test_refresh_models_is_a_write_command() -> None:
    assert "refresh-models" in fleet_protocol.WRITE_COMMANDS
    assert "refresh-models" in fleet_protocol.SCHEMAS["fleet-command-v1"][
        "properties"]["type"]["enum"]
    # The other write commands keep their argument contracts.
    assert fleet_client.validate_write_args(
        "trigger-sync", {"mode": "run"}) is None
    assert fleet_client.validate_write_args(
        "trigger-sync", {"mode": "bogus"})[0] == "invalid_args"


def test_put_config_allowlist_covers_model_catalog_hotload() -> None:
    """The opt-in section is remotely writable; never-writable stays untouched."""
    assert "model-catalog-hotload" in fleet_client.REMOTE_WRITE_ALLOWLIST
    assert "model-catalog-hotload" not in fleet_client.REMOTE_NEVER_WRITABLE
    base = {"key": "project", "base_sha256": "a" * 64}

    allowed = dict(base, ops=[{"op": "set", "path": "model-catalog-hotload",
                               "value": True}])
    assert fleet_client.validate_put_config_args(allowed) is None

    blocked = dict(base, ops=[{"op": "set", "path": "fleet.allow-remote-write",
                               "value": True}])
    result = fleet_client.validate_put_config_args(blocked)
    assert result is not None and result[0] == "path_not_writable"


# --------------------------------------------------------------------------- #
# Real models.dev path of the heartbeat summary (RVW3-1609-01)                #
# --------------------------------------------------------------------------- #

_MODELSDEV_DOCUMENT = {
    "model-catalog": {"http-timeout": 2.5, "total-budget": 4.0},
    "providers": {
        "Claude": {"catalog-sources": ["modelsdev"], "modelsdev-slug": "anthropic"},
        "Gemini": {"catalog-sources": ["modelsdev"], "modelsdev-slug": "google"},
        "Copilot": {"catalog-sources": ["modelsdev"],
                    "modelsdev-slug": "github-copilot"},
    },
}

_MODELSDEV_PAYLOAD = {
    "providers": {
        "anthropic": {"models": {
            "claude-fable-5-1": {"id": "claude-fable-5-1", "name": "Fable 5.1"},
            "claude-haiku-9": {"id": "claude-haiku-9", "name": "Haiku 9"}}},
        "google": {"models": {
            "gemini-9-pro": {"id": "gemini-9-pro", "name": "Gemini 9 Pro"}}},
        "github-copilot": {"models": {
            "gpt-9-mini": {"id": "gpt-9-mini", "name": "GPT 9 mini"},
            "gpt-9": {"id": "gpt-9", "name": "GPT 9"},
            "gpt-8": {"id": "gpt-8", "name": "GPT 8"}}},
    }
}


def _write_modelsdev_project(root: Path) -> Path:
    """Synthetic project whose three providers only have a models.dev source."""
    _write_project(root, fleet_block={"enabled": False},
                   extra={"project": {"name": "Models.dev Fixture", "prefix": "md"}})
    base = Path(root) / "config"
    base.mkdir(parents=True, exist_ok=True)
    path = base / "ai-providers.yaml"
    path.write_text(yaml.safe_dump(_MODELSDEV_DOCUMENT, sort_keys=False),
                    encoding="utf-8")
    return path


class _FakeModelsDevResponse:
    """Minimal context-manager stand-in for ``urllib.request.urlopen``."""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> "_FakeModelsDevResponse":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        return None

    def read(self, limit: int = -1) -> bytes:
        return self._raw if limit < 0 else self._raw[:limit]


def _install_modelsdev(monkeypatch: Any, *, payload: Any = None,
                       error: BaseException | None = None) -> list[dict[str, Any]]:
    """Patch ``urllib.request.urlopen`` and record every call's request/timeout."""
    calls: list[dict[str, Any]] = []
    document = _MODELSDEV_PAYLOAD if payload is None else payload

    def _urlopen(request: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append({"url": getattr(request, "full_url", str(request)),
                      "headers": dict(getattr(request, "headers", {})),
                      "timeout": kwargs.get("timeout")})
        if error is not None:
            raise error
        return _FakeModelsDevResponse(document)

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
    return calls


def _reset_modelsdev_cache() -> None:
    """Drop both caches: the process payload and ``provider_catalog``'s 1 h TTL."""
    from lib import provider_catalog

    fleet_client.clear_modelsdev_cache()
    provider_catalog.clear_cache()


def test_catalog_summary_feeds_modelsdev_and_reports_real_counts(
        tmp_path: Path, monkeypatch: Any) -> None:
    """One HTTP call serves all three models.dev providers (RVW3-1609-01)."""
    _write_modelsdev_project(tmp_path)
    calls = _install_modelsdev(monkeypatch)
    _reset_modelsdev_cache()
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert len(calls) == 1, "three providers must share one models.dev request"
    assert calls[0]["url"] == fleet_client.MODELSDEV_API_URL
    assert calls[0]["headers"]["User-agent"] == "agent-meta-fleet"
    assert calls[0]["timeout"] == 2.5, "http-timeout root block is forwarded"
    rows = {row["provider"]: row for row in status["model_catalog"]}
    assert set(rows) == {"Claude", "Gemini", "Copilot"}
    assert rows["Claude"] == {"provider": "Claude", "source": "modelsdev",
                              "count": 2, "fetched_at": rows["Claude"]["fetched_at"],
                              "catalog_version": rows["Claude"]["catalog_version"]}
    assert rows["Gemini"]["source"] == "modelsdev"
    assert rows["Gemini"]["count"] == 1
    assert rows["Copilot"]["source"] == "modelsdev"
    assert rows["Copilot"]["count"] == 3
    assert all("error" not in row for row in rows.values())
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []

    # A second heartbeat inside the TTL reuses the process cache: no new call.
    client.build_status()
    assert len(calls) == 1


def test_catalog_summary_forwards_timeout_budget_and_loader(
        tmp_path: Path, monkeypatch: Any) -> None:
    """The context carries IC-1 timeouts and a callable loader (RVW3-1609-02)."""
    from lib import provider_catalog

    _write_modelsdev_project(tmp_path)
    _install_modelsdev(monkeypatch)
    _reset_modelsdev_cache()
    original = provider_catalog.get_all_catalogs
    seen: dict[str, Any] = {}

    def _capture(ctx: Any, providers: Any = None) -> list[Any]:
        seen["ctx"] = ctx
        return original(ctx, providers)

    monkeypatch.setattr(provider_catalog, "get_all_catalogs", _capture)

    fleet_client._catalog_summary(tmp_path, {})

    ctx = seen["ctx"]
    assert ctx.timeout == 2.5
    assert ctx.total_budget == 4.0
    assert callable(ctx.modelsdev_loader)


def test_modelsdev_loader_force_bypasses_the_process_cache(
        tmp_path: Path, monkeypatch: Any) -> None:
    calls = _install_modelsdev(monkeypatch)
    _reset_modelsdev_cache()

    first = fleet_client.modelsdev_loader(False, timeout=2.5)
    second = fleet_client.modelsdev_loader(False, timeout=2.5)
    forced = fleet_client.modelsdev_loader(True, timeout=2.5)

    assert first == _MODELSDEV_PAYLOAD == second == forced
    assert len(calls) == 2, "only the forced read hits the network again"


def test_catalog_summary_failure_marks_rows_and_keeps_heartbeat_valid(
        tmp_path: Path, monkeypatch: Any) -> None:
    """An unreachable models.dev yields error rows, never an invalid heartbeat."""
    _write_modelsdev_project(tmp_path)
    calls = _install_modelsdev(monkeypatch, error=OSError("network unreachable"))
    _reset_modelsdev_cache()
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert len(calls) == 1, "one failing request serves all three providers"
    rows = {row["provider"]: row for row in status["model_catalog"]}
    assert set(rows) == {"Claude", "Gemini", "Copilot"}
    for row in rows.values():
        assert row["count"] == 0
        assert row["source"] == "modelsdev", "the declared source stays visible"
        assert row["error"].startswith("modelsdev: ")
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []

    # The 60 s failure cache keeps the next heartbeat (and providers) quiet.
    assert fleet_client.modelsdev_loader(False, timeout=2.5) is None
    assert len(calls) == 1
    assert fleet_client.modelsdev_loader(True, timeout=2.5) is None
    assert len(calls) == 2, "force retries even inside the failure cache"


def test_catalog_summary_tolerates_a_malformed_modelsdev_payload(
        tmp_path: Path, monkeypatch: Any) -> None:
    """A payload without ``providers`` is rejected by the loader (no raise)."""
    _write_modelsdev_project(tmp_path)
    calls = _install_modelsdev(monkeypatch, payload={"unexpected": []})
    _reset_modelsdev_cache()
    client = fleet_client.FleetClient(tmp_path, _settings(tmp_path))

    status = client.build_status()

    assert len(calls) == 1
    assert all(row["count"] == 0 for row in status["model_catalog"])
    assert fleet_client.modelsdev_loader(False, timeout=2.5) is None
    assert len(calls) == 1, "the invalid payload is negatively cached"
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []
