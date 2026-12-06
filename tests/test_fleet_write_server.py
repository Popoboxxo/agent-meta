"""Server-side tests for the fleet remote-write gates (F2 Phase 3, Task 9).

Spec ``SPEC-FLEET-SERVER-2026-10-23`` Rev. 1.7: AC-38 (confirmation nonce),
AC-40 (write token), AC-55 (write-token redaction), IC-14 (gate order), PA-7
(``rejected`` is a terminal state and therefore HTTP 200).

The server is exercised as a real ``serve`` subprocess on an ephemeral loopback
port (no fixed port, no network beyond ``127.0.0.1``). All state lives under
``tempfile.TemporaryDirectory()``. Bounded waits only: readiness polling has a
deadline, the fake instance poller stops on a ``threading.Event`` and the
sequence expires via a stubbed ``NonceStore`` clock instead of sleeping.

``scripts/fleet-server.py`` is also loaded in-process via :mod:`importlib`
(the file name contains a hyphen) solely for ``NonceStore`` unit tests; the
module is registered under a private name so it cannot collide with
``tests/test_fleet_server.py``.
"""

from __future__ import annotations

import http.client
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_FLEET_SERVER = _PROJECT_ROOT / "scripts" / "fleet-server.py"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))

from lib import redaction  # noqa: E402  (needs scripts/ on sys.path)


def _load_fleet_server() -> Any:
    """Load ``fleet-server.py`` under a private module name."""
    spec = importlib.util.spec_from_file_location("fleet_server_write_tests",
                                                  _FLEET_SERVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fleet_server_write_tests"] = module
    spec.loader.exec_module(module)
    return module


fleet_server = _load_fleet_server()

HOST = "127.0.0.1"
NAME = "am-fleet-write"
PREFIX = "am"
VERSION = "2.4.0"
READY_TIMEOUT, PROCESS_TIMEOUT = 15.0, 10.0
LOOPBACK = HOST

# Synthetic, clearly invalid credentials only -- never production values.
SYNTHETIC_WRITE_TOKEN = "wt_" + secrets.token_urlsafe(32)

#: Valid ``put-config`` args (issue #1407): the gate chain runs before the
#: instance-side argument validation, but a valid shape keeps the tests honest.
_PUT_CONFIG_ARGS = {
    "key": "project",
    "base_sha256": "a" * 64,
    "ops": [{"op": "set", "path": "dod-preset", "value": "rapid-prototyping"}],
}


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


class _Clock:
    """Controllable monotonic clock for ``NonceStore`` (no real waiting)."""

    def __init__(self, value: float = 1_000.0) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def _free_port() -> int:
    """Ask the kernel for an ephemeral loopback port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def _cli(*args: str, timeout: float = 30.0) -> subprocess.CompletedProcess:
    """Run one fleet-server CLI command and return the completed process."""
    return subprocess.run([sys.executable, str(_FLEET_SERVER), *args],
                          capture_output=True, text=True, timeout=timeout)


def _status_payload(*, allow_remote_write: bool,
                    heartbeat_interval: int = 30) -> dict:
    """Valid ``fleet-status-v1`` payload; only the write flag varies."""
    return {
        "schema": "fleet-status-v1",
        "name": NAME,
        "prefix": PREFIX,
        "agent_meta_version": VERSION,
        "last_sync": None,
        "health": {"state": "ok", "reasons": []},
        "providers": ["Claude", "OpenCode"],
        "allow_remote_write": allow_remote_write,
        "heartbeat_interval": heartbeat_interval,
    }


def _decode(raw: bytes) -> dict:
    return json.loads(raw.decode("utf-8"))


def _error_code(raw: bytes) -> str:
    return _decode(raw)["error"]["code"]


class _WriteServer:
    """A ``serve`` subprocess plus one enrolled instance on a free port."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.state_dir = self.root / "state"
        self.log_path = self.root / "server.log"

        self.write_token = SYNTHETIC_WRITE_TOKEN
        self.write_token_file = self.root / "write.token"
        self._write_private(self.write_token_file, self.write_token)

        self.token_file = self.root / "t1.token"
        issued = _cli("issue-token", "--name", NAME,
                      "--out", str(self.token_file),
                      "--state-dir", str(self.state_dir))
        if issued.returncode != 0:
            raise RuntimeError(f"issue-token failed: {issued.stderr.strip()}")
        self.instance_token = self.token_file.read_text(encoding="utf-8").strip()
        self.instance_id = self._first_instance_id()

        self.port = _free_port()
        self.proc: subprocess.Popen | None = None
        self._log_handle: Any = None
        self.admin_token = ""
        self._poller: threading.Thread | None = None
        self._poll_stop: threading.Event | None = None
        self._start()

    # -- lifecycle ------------------------------------------------------- #

    def _write_private(self, path: Path, value: str) -> None:
        fd = os.open(os.fspath(path),
                     os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(value + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def _first_instance_id(self) -> str:
        listing = _cli("list", "--json", "--state-dir", str(self.state_dir))
        if listing.returncode != 0:
            raise RuntimeError(f"list failed: {listing.stderr.strip()}")
        payload = json.loads(listing.stdout)
        instances = payload["instances"]
        if len(instances) != 1:
            raise RuntimeError(f"expected one instance, got {len(instances)}")
        return str(instances[0]["instance_id"])

    def _start(self) -> None:
        self.port = _free_port()
        self._log_handle = open(self.log_path, "a", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, str(_FLEET_SERVER), "serve",
             "--host", HOST, "--port", str(self.port),
             "--state-dir", str(self.state_dir),
             "--write-token-file", str(self.write_token_file)],
            stdout=self._log_handle, stderr=subprocess.STDOUT)
        self._wait_ready()
        self.admin_token = (
            self.state_dir / "admin.token").read_text(encoding="utf-8").strip()

    def _wait_ready(self) -> None:
        """Poll ``GET /healthz`` until ready; bounded, never unbounded."""
        admin_file = self.state_dir / "admin.token"
        deadline = time.monotonic() + READY_TIMEOUT
        while time.monotonic() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                raise RuntimeError(
                    f"server exited early ({self.proc.returncode}):\n"
                    f"{self.log_tail()}")
            try:
                status, _headers, raw = self._request("GET", "/healthz",
                                                      auth=None, timeout=2.0)
            except OSError:
                status = -1
            if status == 200 and _decode(raw) == {"status": "ok"} \
                    and admin_file.exists():
                return
            time.sleep(0.05)
        raise RuntimeError(f"server did not become ready:\n{self.log_tail()}")

    def _stop(self) -> None:
        self._stop_poller()
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=PROCESS_TIMEOUT)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=PROCESS_TIMEOUT)
        self.proc = None
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None

    def close(self) -> None:
        self._stop()
        self._tmp.cleanup()

    def log_tail(self, limit: int = 40) -> str:
        try:
            lines = self.log_path.read_text(encoding="utf-8",
                                            errors="replace").splitlines()
        except OSError:
            return "<no server log>"
        return "\n".join(lines[-limit:])

    def revoke_and_restart(self) -> None:
        """Revoke the instance while the server is stopped, then start again."""
        self._stop()
        revoked = _cli("revoke", "--instance", self.instance_id,
                       "--state-dir", str(self.state_dir))
        if revoked.returncode != 0:
            raise RuntimeError(f"revoke failed: {revoked.stderr.strip()}")
        self._start()

    # -- HTTP ------------------------------------------------------------ #

    def _request(self, method: str, path: str, *, body: Any = None,
                 auth: str | None = "__admin__", headers: dict[str, str] | None = None,
                 timeout: float = 30.0) -> tuple[int, dict[str, str], bytes]:
        token = self.admin_token if auth == "__admin__" else auth
        connection = http.client.HTTPConnection(LOOPBACK, self.port, timeout=timeout)
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request_headers = {"Content-Type": "application/json"} if payload else {}
        request_headers.update(headers or {})
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        try:
            connection.request(method, path, body=payload, headers=request_headers)
            response = connection.getresponse()
            raw = response.read()
            return (response.status,
                    {name.lower(): value for name, value in response.getheaders()},
                    raw)
        finally:
            connection.close()

    # -- instance flow --------------------------------------------------- #

    def enroll(self, *, allow_remote_write: bool) -> None:
        status, _headers, raw = self._request(
            "POST", "/v1/enroll", body={"name": NAME, "prefix": PREFIX,
                                        "agent_meta_version": VERSION},
            auth=self.instance_token)
        if status != 200:
            raise RuntimeError(f"enroll failed: {status} {raw!r}")
        self.heartbeat(allow_remote_write=allow_remote_write)

    def heartbeat(self, *, allow_remote_write: bool) -> None:
        status, _headers, raw = self._request(
            "POST", "/v1/heartbeat", body=_status_payload(
                allow_remote_write=allow_remote_write),
            auth=self.instance_token)
        if status != 200:
            raise RuntimeError(f"heartbeat failed: {status} {raw!r}")

    def command(self, command_type: str, args: dict | None = None, *,
                write_token: str | None = None, nonce: str | None = None,
                auth: str | None = "__admin__") -> tuple[int, dict[str, str], bytes]:
        headers: dict[str, str] = {}
        if write_token is not None:
            headers["X-Fleet-Write-Token"] = write_token
        body: dict[str, Any] = {"type": command_type, "args": args or {}}
        if nonce is not None:
            body["confirm_nonce"] = nonce
        return self._request("POST",
                             f"/api/instances/{self.instance_id}/commands",
                             body=body, auth=auth, headers=headers)

    # -- fake instance poller -------------------------------------------- #

    def start_poller(self, ack_status: str = "accepted",
                     result: dict | None = None,
                     error: dict | None = None) -> None:
        """Ack every delivered command once; no model, no production consumer."""
        if self._poller is not None:
            return
        stop = threading.Event()
        self._poll_stop = stop

        def loop() -> None:
            while not stop.is_set():
                try:
                    status, _headers, raw = self._request(
                        "GET", "/v1/poll?wait=0", auth=self.instance_token,
                        timeout=5.0)
                    if status == 200:
                        for command in _decode(raw)["commands"]:
                            ack: dict[str, Any] = {
                                "command_id": command["command_id"],
                                "status": ack_status}
                            if result is not None:
                                ack["result"] = result
                            if error is not None:
                                ack["error"] = error
                            self._request("POST", "/v1/ack", body=ack,
                                          auth=self.instance_token, timeout=5.0)
                except (OSError, http.client.HTTPException):
                    pass
                stop.wait(0.02)

        thread = threading.Thread(target=loop, name="fake-fleet-poller",
                                  daemon=True)
        thread.start()
        self._poller = thread

    def _stop_poller(self) -> None:
        if self._poll_stop is not None:
            self._poll_stop.set()
        if self._poller is not None:
            self._poller.join(timeout=5.0)
        self._poller, self._poll_stop = None, None


# --------------------------------------------------------------------------- #
# NonceStore unit tests (AC-38, IC-14)                                        #
# --------------------------------------------------------------------------- #


class TestNonceStore(unittest.TestCase):
    """``NonceStore`` semantics without a running server or real waiting."""

    INSTANCE = "inst_0123456789abcdef"
    COMMAND = "trigger-sync"

    def test_ac38_nonce_expires_after_60s(self) -> None:
        clock = _Clock(1_000.0)
        store = fleet_server.NonceStore(ttl=60, clock=clock)
        args = {"mode": "run"}

        # Boundary: exactly 60 s is still valid ("60 s gültig").
        on_boundary = store.issue(self.INSTANCE, self.COMMAND, args)
        clock.advance(60.0)
        self.assertTrue(store.consume(on_boundary, self.INSTANCE,
                                      self.COMMAND, args))

        # One tick past the TTL the nonce is pruned and cannot be used.
        late = store.issue(self.INSTANCE, self.COMMAND, args)
        clock.advance(60.5)
        self.assertFalse(store.consume(late, self.INSTANCE,
                                       self.COMMAND, args))

    def test_ac38_nonce_bound_to_args(self) -> None:
        clock = _Clock(2_000.0)
        store = fleet_server.NonceStore(ttl=60, clock=clock)
        nonce = store.issue(self.INSTANCE, self.COMMAND, {"mode": "run"})

        # Different args: no match, and the nonce is burned in the attempt.
        self.assertFalse(store.consume(nonce, self.INSTANCE, self.COMMAND,
                                       {"mode": "validate"}))
        self.assertFalse(store.consume(nonce, self.INSTANCE, self.COMMAND,
                                       {"mode": "run"}))

    def test_ac38_nonce_bound_to_instance_and_type(self) -> None:
        clock = _Clock(3_000.0)
        store = fleet_server.NonceStore(ttl=60, clock=clock)
        args = {"mode": "run"}
        nonce = store.issue(self.INSTANCE, self.COMMAND, args)

        self.assertFalse(store.consume(nonce, "inst_0000000000000000",
                                       self.COMMAND, args))
        # Burned by the failed binding check: the original triple fails too.
        self.assertFalse(store.consume(nonce, self.INSTANCE, "put-config", args))


# --------------------------------------------------------------------------- #
# Server write gates (AC-38, AC-40, IC-14, PA-7)                              #
# --------------------------------------------------------------------------- #


class TestServerWriteGates(unittest.TestCase):
    """End-to-end gate chain against a real ``serve`` subprocess."""

    def setUp(self) -> None:
        self.server = _WriteServer()
        self.addCleanup(self.server.close)

    def _audit_text(self) -> str:
        return (self.server.state_dir / "audit.log").read_text(encoding="utf-8")

    def _gate_denials(self, command: str) -> list[dict]:
        """``write_gate_denied`` audit records for *command* (JSONL)."""
        return [record for record in
                (json.loads(line) for line in self._audit_text().splitlines()
                 if line.strip())
                if record["event"] == "write_gate_denied"
                and record["command"] == command]

    def _confirm_nonce(self, command_type: str = "trigger-sync",
                       args: dict | None = None) -> str:
        status, _headers, raw = self.server.command(
            command_type, args, write_token=self.server.write_token)
        self.assertEqual(status, 428, raw)
        payload = _decode(raw)
        self.assertEqual(payload["error"]["code"], "confirmation_required")
        return str(payload["confirm_nonce"])

    def test_ac38_missing_nonce_returns_428_with_nonce(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)

        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token)

        self.assertEqual(status, 428, raw)
        payload = _decode(raw)
        self.assertEqual(payload["error"]["code"], "confirmation_required")
        self.assertEqual(payload["expires_in"], 60)
        self.assertIsInstance(payload["confirm_nonce"], str)
        self.assertGreaterEqual(len(payload["confirm_nonce"]), 16)

        # Nothing was queued by a nonce-less request.
        audit = (server.state_dir / "audit.log").read_text(encoding="utf-8")
        self.assertNotIn("command_enqueued", audit)

    def test_ac38_nonce_single_use(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)
        args = {"mode": "validate"}
        nonce = self._confirm_nonce(args=args)

        server.start_poller(ack_status="accepted")
        status, _headers, raw = server.command(
            "trigger-sync", args, write_token=server.write_token, nonce=nonce)
        self.assertEqual(status, 202, raw)
        self.assertEqual(_decode(raw)["state"], "accepted")

        # The same nonce a second time is refused and a fresh one is issued.
        status, _headers, raw = server.command(
            "trigger-sync", args, write_token=server.write_token, nonce=nonce)
        self.assertEqual(status, 428, raw)
        self.assertEqual(_decode(raw)["error"]["code"], "confirmation_required")
        self.assertNotEqual(_decode(raw)["confirm_nonce"], nonce)

    def test_ac40_write_token_required(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)

        status, headers, raw = server.command("trigger-sync", {"mode": "run"})
        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "write_reauth_required")
        self.assertEqual(headers.get("www-authenticate"), "Bearer")

        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"}, write_token="wt_wrong_value")
        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "write_reauth_required")

        # A valid token gets past the auth gate: the next gate is the nonce.
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token)
        self.assertEqual(status, 428, raw)
        self.assertEqual(_error_code(raw), "confirmation_required")

    def test_ac40_read_command_not_gated(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)
        server.start_poller(ack_status="ok",
                            result={"source": "sync.log", "lines": []})

        # No X-Fleet-Write-Token header: read commands are not gated (AC-40).
        status, _headers, raw = server.command(
            "get-logs", {"source": "sync.log", "lines": 20})
        self.assertEqual(status, 200, raw)
        self.assertEqual(_decode(raw)["state"], "ok")

    def test_write_disabled_instance_403(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=False)

        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token)
        self.assertEqual(status, 403, raw)
        self.assertEqual(_error_code(raw), "write_disabled")
        self.assertNotIn("confirm_nonce", _decode(raw),
                         "the nonce gate must not run before write_disabled")

    def test_write_gate_order(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=False)

        # 1. Write token runs before the instance flag: no token -> 401.
        status, _headers, raw = server.command("trigger-sync", {"mode": "run"})
        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "write_reauth_required")

        # 2. With a valid token, the disabled instance is refused before the
        #    nonce gate (no confirm_nonce in the 403 body).
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token)
        self.assertEqual(status, 403, raw)
        self.assertEqual(_error_code(raw), "write_disabled")
        self.assertNotIn("confirm_nonce", _decode(raw))

        # 3. Only with the flag on does the request reach the nonce gate.
        server.heartbeat(allow_remote_write=True)
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token)
        self.assertEqual(status, 428, raw)
        self.assertEqual(_error_code(raw), "confirmation_required")

    def test_write_gate_denied_put_config_missing_write_token(self) -> None:
        """put-config, 401 branch: the missing write token is audited."""
        server = self.server
        server.enroll(allow_remote_write=True)

        status, _headers, raw = server.command("put-config", _PUT_CONFIG_ARGS)

        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "write_reauth_required")
        denials = self._gate_denials("put-config")
        self.assertEqual(len(denials), 1, denials)
        self.assertEqual(denials[0]["outcome"], "denied")
        self.assertEqual(denials[0]["detail"], "write_reauth_required")
        self.assertNotIn("command_enqueued", self._audit_text())

    def test_write_gate_denied_put_config_write_disabled(self) -> None:
        """put-config, 403 ``write_disabled``: audited detail, empty broker.

        Extends ``tests/test_fleet_server.py:1373-1379``, which already covers
        the 403 for ``put-config`` but neither the audit ``detail`` nor the
        broker state.
        """
        server = self.server
        server.enroll(allow_remote_write=False)

        status, _headers, raw = server.command(
            "put-config", _PUT_CONFIG_ARGS, write_token=server.write_token)

        self.assertEqual(status, 403, raw)
        self.assertEqual(_error_code(raw), "write_disabled")
        self.assertNotIn("confirm_nonce", _decode(raw),
                         "the nonce gate must not run before write_disabled")
        denials = self._gate_denials("put-config")
        self.assertEqual(len(denials), 1, denials)
        self.assertEqual(denials[0]["detail"], "write_disabled")
        self.assertNotIn("command_enqueued", self._audit_text())

    def test_write_gate_denied_put_config_revoked(self) -> None:
        """put-config, 403 ``instance_revoked``: audited detail, empty broker."""
        server = self.server
        server.enroll(allow_remote_write=True)
        server.revoke_and_restart()

        status, _headers, raw = server.command(
            "put-config", _PUT_CONFIG_ARGS, write_token=server.write_token)

        self.assertEqual(status, 403, raw)
        self.assertEqual(_error_code(raw), "instance_revoked")
        denials = self._gate_denials("put-config")
        self.assertEqual(len(denials), 1, denials)
        self.assertEqual(denials[0]["detail"], "instance_revoked")
        self.assertNotIn("command_enqueued", self._audit_text())

    def test_rejected_ack_maps_to_http_200(self) -> None:
        """PA-7: ``rejected`` is terminal, so the dashboard POST answers 200."""
        server = self.server
        server.enroll(allow_remote_write=True)
        nonce = self._confirm_nonce(args={"mode": "run"})

        server.start_poller(
            ack_status="rejected",
            error={"code": "remote_write_disabled",
                   "message": "instance refused the write"})
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"},
            write_token=server.write_token, nonce=nonce)

        self.assertEqual(status, 200, raw)
        payload = _decode(raw)
        self.assertEqual(payload["state"], "rejected")
        self.assertEqual(payload["error"]["code"], "remote_write_disabled")

    def test_audit_events_no_secrets(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)

        # write_gate_denied from the missing write token.
        status, _headers, _raw = server.command("trigger-sync", {"mode": "run"})
        self.assertEqual(status, 401)

        # confirm_issued from the nonce-less request, confirm_used after it.
        nonce = self._confirm_nonce(args={"mode": "validate"})
        server.start_poller(ack_status="accepted")
        status, _headers, _raw = server.command(
            "trigger-sync", {"mode": "validate"},
            write_token=server.write_token, nonce=nonce)
        self.assertEqual(status, 202)

        audit = (server.state_dir / "audit.log").read_text(encoding="utf-8")
        for event in ("write_gate_denied", "confirm_issued", "confirm_used"):
            self.assertIn(event, audit)
        self.assertNotIn(server.write_token, audit,
                         "the write token must never reach the audit log")
        self.assertNotIn(nonce, audit,
                         "the confirmation nonce must never reach the audit log")

    def test_admin_token_still_required(self) -> None:
        server = self.server
        server.enroll(allow_remote_write=True)

        # An instance token is not an admin token (token separation).
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"}, auth=server.instance_token)
        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "invalid_token")

        status, _headers, raw = server._request(
            "GET", "/api/instances", auth=server.instance_token)
        self.assertEqual(status, 401, raw)
        self.assertEqual(_error_code(raw), "invalid_token")

        # The admin token still works on the same route.
        status, _headers, _raw = server._request("GET", "/api/instances")
        self.assertEqual(status, 200)

    def test_revoked_instance_command_rejected(self) -> None:
        """A revoked instance is a tombstone; commands never reach it (AC-12).

        ``_instance_row`` returns revoked tombstones, which keep their last
        heartbeat and therefore still look ``online``, so the write gate chain
        must refuse them explicitly: it answers 403 ``instance_revoked`` (not
        428 ``confirmation_required``) and the command is never queued. The
        instance authentication on ``/v1/*`` refuses the revoked token with the
        same code, so no command can be delivered either way.
        """
        server = self.server
        server.enroll(allow_remote_write=True)
        server.revoke_and_restart()

        # 1. The dashboard view keeps the revoked instance as a tombstone.
        status, _headers, raw = server._request("GET", "/api/instances")
        self.assertEqual(status, 200, raw)
        rows = {row["instance_id"]: row
                for row in _decode(raw)["instances"]}
        self.assertIn(server.instance_id, rows)
        self.assertEqual(rows[server.instance_id]["state"], "revoked")

        # 2. The write POST is refused by the tombstone check, never queued.
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "validate"},
            write_token=server.write_token)
        self.assertNotEqual(status, 202, "a write must never be accepted")
        payload = _decode(raw)
        self.assertFalse(status == 200 and payload.get("state") == "ok",
                         "a write must never reach a terminal ok")
        self.assertEqual(status, 403, raw)
        self.assertEqual(payload["error"]["code"], "instance_revoked")
        audit = (server.state_dir / "audit.log").read_text(encoding="utf-8")
        self.assertNotIn("command_enqueued", audit,
                         "the refused write must never be queued")

        # 3. The actual F1 contract: the revoked token cannot poll at all.
        status, _headers, raw = server._request(
            "GET", "/v1/poll?wait=0", auth=server.instance_token)
        self.assertEqual(status, 403, raw)
        self.assertEqual(_error_code(raw), "instance_revoked")


# --------------------------------------------------------------------------- #
# Write-token redaction (AC-55)                                               #
# --------------------------------------------------------------------------- #


class TestWriteTokenRedaction(unittest.TestCase):
    """AC-55: the ``X-Fleet-Write-Token`` value never survives a log path."""

    def test_ac55_write_token_redacted(self) -> None:
        token = "wt_" + secrets.token_urlsafe(32)

        forms = (
            f"X-Fleet-Write-Token: {token}",
            f"x-fleet-write-token={token}",
            f"X-FLEET-WRITE-TOKEN: {token}",
        )
        for form in forms:
            redacted = redaction.redact_text(form)
            self.assertNotIn(token, redacted, f"unredacted: {form!r}")
            self.assertIn("X-Fleet-Write-Token: [REDACTED]", redacted)

        # A realistic proxy/instance log line keeps its context, loses the value.
        line = f"GET /api/instances/x/commands x-fleet-write-token={token} 202"
        redacted = redaction.redact_text(line)
        self.assertNotIn(token, redacted)
        self.assertIn("GET /api/instances/x/commands", redacted)

        # No server audit or stderr/tail path contains the real token either.
        server = _WriteServer()
        self.addCleanup(server.close)
        server.enroll(allow_remote_write=True)
        status, _headers, raw = server.command(
            "trigger-sync", {"mode": "run"}, write_token=server.write_token)
        self.assertEqual(status, 428, raw)

        audit = (server.state_dir / "audit.log").read_text(encoding="utf-8")
        self.assertNotIn(server.write_token, audit)
        self.assertNotIn(server.write_token, server.log_tail(limit=200))


if __name__ == "__main__":  # pragma: no cover - manual invocation only
    unittest.main()
