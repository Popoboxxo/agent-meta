"""Tests for the Fleet write worker and the ``trigger-sync`` handler (F2 Phase 3).

Covers Task 10 (F2-T2) of ``docs/plans/2026-10-23-fleet-server-f2-plan.md`` and
AC-37, AC-39, AC-46, AC-52 plus IC-4 of
``docs/specs/2026-10-23-fleet-server-spec.md`` (Rev 1.7, APPROVED):

* the authoritative per-write gate is re-read from ``project.yaml`` and fails
  closed (AC-37, AC-46),
* a write is acknowledged ``accepted`` before exactly one terminal ack
  ``ok|error`` arrives (AC-39),
* the module-wide ``FLEET_WRITE_GATE`` produces ``busy`` only while a fleet
  write is actually running, and is released on every exit path (AC-39,
  AC-52),
* ``command_id`` dedupe and arg checks run before the gate is acquired, so a
  rejection never leaks the gate (IC-4, AC-52),
* the instance never evaluates ``expires_at`` (AC-52), and
* ``admin-server._fleet_trigger_sync_handler`` truncates to 50 redacted tail
  lines, reports only ``ok``/``error`` (never ``busy``) and is registered in
  ``_fleet_write_handlers`` (AC-39, R-16).

Design notes:

* No network and no subprocess: ``FleetClient._post_ack`` and ``_call`` are
  stubbed, and the admin handler's ``SyncExecutor`` is a synthetic stub. Only
  ``fleet_client``'s own ``fleet-write`` loop thread runs.
* All state lives in a per-test ``tempfile.TemporaryDirectory``.
* ``FLEET_WRITE_GATE`` is module-wide. Every test leaves it free; ``tearDown``
  fails with "gate leaked" otherwise and restores the invariant for the next
  test even when the test itself failed.
* Wait bounds are ``threading.Event``/``Condition`` waits of at most 5 s, never
  fixed sleeps.
* No production data: fixture config and log lines are synthetic.
"""

from __future__ import annotations

import importlib.util
import inspect
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Mapping
from unittest import mock

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import fleet_client  # noqa: E402  (path setup must run first)

_FLEET_CLIENT_PATH = _SCRIPTS_DIR / "lib" / "fleet_client.py"
_ADMIN_SERVER_PATH = _SCRIPTS_DIR / "admin-server.py"
#: Upper bound for every cross-thread wait; tests fail instead of hanging.
_THREAD_WAIT_SECONDS = 5.0
#: Sentinels: distinguish "class attribute never set" from "set to None".
_MISSING = object()
_ADMIN_SERVER_MODULE: Any = None

#: Fixed, obviously synthetic command ids in the required ``cmd_`` + 16 hex shape.
_CID_A = "cmd_00000000000000a1"
_CID_B = "cmd_00000000000000b2"
_CID_C = "cmd_00000000000000c3"


# --------------------------------------------------------------------------- #
# Module loading                                                              #
# --------------------------------------------------------------------------- #


def _load_admin_server() -> Any:
    """Load ``admin-server.py`` once (hyphenated file name -> importlib)."""
    global _ADMIN_SERVER_MODULE
    if _ADMIN_SERVER_MODULE is None:
        spec = importlib.util.spec_from_file_location(
            "admin_server_fleet_write_tests", _ADMIN_SERVER_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _ADMIN_SERVER_MODULE = module
    return _ADMIN_SERVER_MODULE


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


def _write_config(root: Path, allow_write: bool) -> None:
    """Write a synthetic ``.meta-config/project.yaml`` with the fleet block."""
    config_dir = root / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    document = {
        "project": {"name": "fixture-alpha", "prefix": "fx"},
        "agent-meta-version": "2.0.0",
        "fleet": {
            "enabled": True,
            "url": "http://127.0.0.1:7430",
            "allow-remote-write": bool(allow_write),
            "heartbeat-interval": 60,
            "token-file": ".meta-viz/fleet.token",
        },
    }
    (config_dir / "project.yaml").write_text(
        yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def _make_client(root: Path, allow_write: bool,
                 handlers: Mapping[str, Any]) -> fleet_client.FleetClient:
    """Build a client for ``root``; the write gate decides at handle time."""
    _write_config(root, allow_write)
    (root / ".meta-viz").mkdir(parents=True, exist_ok=True, mode=0o700)
    token_path = root / ".meta-viz" / "fleet.token"
    token_path.write_text("synthetic-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    os.chmod(token_path, 0o600)
    settings = fleet_client.load_fleet_settings(root)
    assert settings is not None, "fixture project.yaml must enable fleet"
    return fleet_client.FleetClient(root, settings, write_handlers=dict(handlers))


def _command(command_id: str, type: str, args: Mapping[str, Any]) -> dict[str, Any]:
    """One ``fleet-command-v1`` write command body."""
    return {"command_id": command_id, "type": type, "args": dict(args)}


class _AckRecorder:
    """Capture ack bodies in send order and signal terminal acks."""

    _TERMINAL = ("ok", "error")

    def __init__(self, client: fleet_client.FleetClient) -> None:
        self.acks: list[dict[str, Any]] = []
        self._client = client
        self._cond = threading.Condition()

    def post(self, command_id: str, body: Mapping[str, Any]) -> None:
        """Stand-in for ``FleetClient._post_ack``: record, then real hook."""
        with self._cond:
            self.acks.append(dict(body))
            self._cond.notify_all()
        # Real post-send hook (PA-3): without it the worker waits 25 s.
        self._client._ack_posted(body)

    def statuses(self) -> list[str]:
        with self._cond:
            return [str(ack.get("status")) for ack in self.acks]

    def wait_terminal(self, count: int = 1, timeout: float = _THREAD_WAIT_SECONDS) -> bool:
        """Wait until at least ``count`` terminal acks (``ok``/``error``) arrived."""
        def reached() -> bool:
            return sum(1 for ack in self.acks if ack.get("status") in self._TERMINAL) >= count
        with self._cond:
            return self._cond.wait_for(reached, timeout)


class _StubExecutor:
    """Synthetic ``SyncExecutor``: records calls, returns canned output."""

    def __init__(self, output: str, returncode: int) -> None:
        self.output, self.returncode = output, returncode
        self.calls: list[str] = []

    def dry_run(self) -> dict[str, Any]:
        self.calls.append("dry_run")
        return {"output": self.output, "returncode": self.returncode}

    def run(self) -> dict[str, Any]:
        self.calls.append("run")
        return {"output": self.output, "returncode": self.returncode}


class _CountingGate:
    """Delegate to the real semaphore while counting acquire/release calls."""

    def __init__(self, inner: threading.Semaphore) -> None:
        self._inner, self.acquires, self.releases = inner, 0, 0
        self._lock = threading.Lock()

    def acquire(self, blocking: bool = True, timeout: float | None = None) -> bool:
        with self._lock:
            self.acquires += 1
        return self._inner.acquire(blocking=blocking)

    def release(self) -> None:
        with self._lock:
            self.releases += 1
        self._inner.release()


# --------------------------------------------------------------------------- #
# Write worker                                                                #
# --------------------------------------------------------------------------- #


class TestWriteWorker(unittest.TestCase):
    """AC-37/AC-39/AC-46/AC-52: gated, serialized, at-most-once fleet writes."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="fleet-write-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self._clients: list[fleet_client.FleetClient] = []
        self._blockers: list[threading.Event] = []
        self._admin_saved: dict[str, Any] = {}
        self._path_snapshot = list(sys.path)
        gate = fleet_client.FLEET_WRITE_GATE
        if not gate.acquire(blocking=False):
            self.fail("gate leaked")
        gate.release()  # probe only: the test itself must start with a free gate

    def tearDown(self) -> None:
        for event in self._blockers:
            event.set()
        for client in self._clients:
            client.stop()
        for name, value in self._admin_saved.items():
            handler_cls = _load_admin_server().AdminRequestHandler
            if value is _MISSING:
                if hasattr(handler_cls, name):
                    delattr(handler_cls, name)
            else:
                setattr(handler_cls, name, value)
        sys.path[:] = self._path_snapshot
        # Clean the module-wide gate even when the test failed, then report.
        self.assertFalse(self._release_leaked_gate(), "gate leaked")

    # -- helpers ---------------------------------------------------------- #

    def _wait_gate_free(self, timeout: float = _THREAD_WAIT_SECONDS) -> bool:
        """Wait (bounded) until the gate is free; leaves it free."""
        gate = fleet_client.FLEET_WRITE_GATE
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if gate.acquire(blocking=False):
                gate.release()
                return True
            time.sleep(0.005)
        return False

    def _release_leaked_gate(self) -> bool:
        """True when the gate leaked; releases once so later tests can run."""
        gate = fleet_client.FLEET_WRITE_GATE
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if gate.acquire(blocking=False):
                gate.release()
                return False
            time.sleep(0.005)
        gate.release()  # restore the invariant for the next test
        return True

    def _client(self, allow_write: bool = True,
                handlers: Mapping[str, Any] | None = None) -> tuple[Any, _AckRecorder]:
        """Client with a stubbed ``_post_ack`` and a running ``fleet-write`` loop."""
        client = _make_client(self.root, allow_write, handlers or {})
        recorder = _AckRecorder(client)
        patcher = mock.patch.object(client, "_post_ack", new=recorder.post)
        patcher.start()
        self.addCleanup(patcher.stop)
        thread = threading.Thread(target=client._write_loop, name="fleet-write-test",
                                  daemon=True)
        client._threads.append(thread)
        thread.start()
        self._clients.append(client)
        return client, recorder

    def _deliver(self, client: fleet_client.FleetClient,
                 command: Mapping[str, Any]) -> dict[str, Any]:
        """One poll-loop iteration: run the command, then post its ack."""
        ack = client.handle_command(command)
        client._post_ack(str(command.get("command_id", "")), ack)
        return ack

    def _install_executor(self, executor: Any) -> None:
        admin = _load_admin_server()
        handler_cls = admin.AdminRequestHandler
        for name in ("root", "sync_executor"):
            if name not in self._admin_saved:
                self._admin_saved[name] = getattr(handler_cls, name, _MISSING)
        handler_cls.root = self.root
        handler_cls.sync_executor = executor

    def _blocking_handler(self, entered: threading.Event,
                          release: threading.Event) -> Any:
        """Handler that signals entry and blocks until ``release`` is set."""
        def handler(_args: Mapping[str, Any]) -> dict[str, Any]:
            entered.set()
            if not release.wait(_THREAD_WAIT_SECONDS):
                raise RuntimeError("blocker timeout")
            return {"status": "ok", "result": {"exit_code": 0, "tail": []}}
        return handler

    def _good_handler(self) -> Any:
        def handler(_args: Mapping[str, Any]) -> dict[str, Any]:
            return {"status": "ok", "result": {"exit_code": 0, "tail": ["sync ok"]}}
        return handler

    # -- AC-37 / AC-46: authoritative local gate -------------------------- #

    def test_ac37_remote_write_disabled_rejects_without_subprocess(self) -> None:
        handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
        client, recorder = self._client(allow_write=False,
                                        handlers={"trigger-sync": handler})
        with mock.patch.object(client, "_call",
                               side_effect=AssertionError("no server contact expected")):
            ack = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"]["code"], "remote_write_disabled")
        handler.assert_not_called()
        self.assertEqual(recorder.statuses(), ["rejected"])
        audit = (self.root / ".meta-viz" / "fleet-audit.log").read_text(encoding="utf-8")
        self.assertIn("write_gate_denied", audit)
        self.assertIn("remote_write_disabled", audit)
        # The gate was never acquired by a rejected command.
        gate = fleet_client.FLEET_WRITE_GATE
        self.assertTrue(gate.acquire(blocking=False))
        gate.release()

    def test_ac37_server_precheck_bypassed(self) -> None:
        handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
        client, recorder = self._client(handlers={"trigger-sync": handler})
        with mock.patch.object(client, "_call",
                               side_effect=AssertionError("instance decides, not the server")):
            ack = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "run"}))
        self.assertEqual(ack["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1), "no terminal ack")
        self.assertEqual(recorder.statuses(), ["accepted", "ok"])
        handler.assert_called_once_with({"mode": "run"})

    def test_ac46_flag_flip_without_restart(self) -> None:
        handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
        client, recorder = self._client(handlers={"trigger-sync": handler})
        first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(first["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1))
        self.assertTrue(self._wait_gate_free(), "gate still held after the first write")
        # Flip the flag off: the next write is rejected without a restart.
        _write_config(self.root, allow_write=False)
        second = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(second["status"], "rejected")
        self.assertEqual(second["error"]["code"], "remote_write_disabled")
        # Flip it back on: writes are accepted again.
        _write_config(self.root, allow_write=True)
        third = self._deliver(client, _command(_CID_C, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(third["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(2))
        self.assertEqual(handler.call_count, 2)

    # -- AC-39: ack order and truncation ---------------------------------- #

    def test_ac39_accepted_then_terminal_ack(self) -> None:
        output = "\n".join(f"line {index:02d} sync detail" for index in range(1, 61))
        executor = _StubExecutor(output=output, returncode=0)
        self._install_executor(executor)
        admin = _load_admin_server()
        handler = admin._fleet_trigger_sync_handler
        client, recorder = self._client(handlers={"trigger-sync": handler})
        ack = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(ack["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1), "no terminal ack")
        self.assertEqual(recorder.statuses(), ["accepted", "ok"])
        terminal = recorder.acks[-1]
        self.assertEqual(terminal["result"]["exit_code"], 0)
        self.assertLessEqual(len(terminal["result"]["tail"]), 50)
        self.assertEqual(len(terminal["result"]["tail"]), 50)
        self.assertEqual(executor.calls, ["dry_run"])

    def test_ac39_second_write_busy_while_running(self) -> None:
        entered, release = threading.Event(), threading.Event()
        self._blockers.append(release)
        handler = self._blocking_handler(entered, release)
        client, recorder = self._client(handlers={"trigger-sync": handler})
        try:
            first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "run"}))
            self.assertEqual(first["status"], "accepted")
            self.assertTrue(entered.wait(_THREAD_WAIT_SECONDS), "handler never started")
            second = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "run"}))
            self.assertEqual(second["status"], "rejected")
            self.assertEqual(second["error"]["code"], "busy")
        finally:
            release.set()
        self.assertTrue(recorder.wait_terminal(1))
        self.assertEqual(recorder.statuses(), ["accepted", "rejected", "ok"])

    # -- AC-52: poll stays responsive, gate released ---------------------- #

    def test_ac52_read_answered_while_write_runs(self) -> None:
        entered, release = threading.Event(), threading.Event()
        self._blockers.append(release)
        handler = self._blocking_handler(entered, release)
        client, recorder = self._client(handlers={"trigger-sync": handler})
        try:
            accepted = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "run"}))
            self.assertEqual(accepted["status"], "accepted")
            self.assertTrue(entered.wait(_THREAD_WAIT_SECONDS), "handler never started")
            read = self._deliver(client, _command(_CID_B, "get-logs",
                                                  {"source": "sync", "lines": 5}))
            self.assertEqual(read["status"], "ok")
            self.assertEqual(read["result"]["source"], "sync")
        finally:
            release.set()
        self.assertTrue(recorder.wait_terminal(2),
                        "the blocked write never reached its terminal ack")

    def test_ac52_gate_released_after_terminal_ack(self) -> None:
        client, recorder = self._client(handlers={"trigger-sync": self._good_handler()})
        first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(first["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1))
        self.assertTrue(self._wait_gate_free(), "gate still held after terminal ack")
        second = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(second["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(2))
        self.assertNotIn("busy", recorder.statuses())

    def test_ac52_gate_released_when_handler_raises(self) -> None:
        def raising(_args: Mapping[str, Any]) -> dict[str, Any]:
            raise RuntimeError("synthetic handler failure")

        client, recorder = self._client(handlers={"trigger-sync": raising})
        first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "run"}))
        self.assertEqual(first["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1))
        terminal = recorder.acks[-1]
        self.assertEqual(terminal["status"], "error")
        self.assertEqual(terminal["error"]["code"], "internal_error")
        self.assertTrue(self._wait_gate_free(), "gate leaked after a raising handler")
        client._write_handlers["trigger-sync"] = self._good_handler()
        second = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(second["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(2))

    def test_ac52_duplicate_command_id_rejected(self) -> None:
        handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
        client, recorder = self._client(handlers={"trigger-sync": handler})
        first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(first["status"], "accepted")
        self.assertTrue(recorder.wait_terminal(1))
        duplicate = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(duplicate["status"], "rejected")
        self.assertEqual(duplicate["error"]["code"], "duplicate_command")
        self.assertEqual(handler.call_count, 1)

    def test_rejected_does_not_leak_gate(self) -> None:
        client, recorder = self._client(handlers={"trigger-sync": self._good_handler()})
        invalid = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "bogus"}))
        self.assertEqual(invalid["status"], "rejected")
        self.assertEqual(invalid["error"]["code"], "invalid_args")
        duplicate = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "bogus"}))
        self.assertEqual(duplicate["status"], "rejected")
        self.assertEqual(duplicate["error"]["code"], "duplicate_command")
        valid = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "validate"}))
        self.assertEqual(valid["status"], "accepted", "a rejection leaked the gate")
        self.assertTrue(recorder.wait_terminal(1))
        self.assertNotIn("busy", recorder.statuses())

    def test_ac52_expires_at_ignored(self) -> None:
        client, recorder = self._client(handlers={"trigger-sync": self._good_handler()})
        command = _command(_CID_A, "trigger-sync", {"mode": "validate"})
        command["expires_at"] = "2020-01-01T00:00:00Z"  # long past, must be ignored
        ack = self._deliver(client, command)
        self.assertEqual(ack["status"], "accepted", "expires_at must not be evaluated")
        self.assertTrue(recorder.wait_terminal(1))
        self.assertEqual(recorder.statuses(), ["accepted", "ok"])

    # -- source-level invariants ------------------------------------------ #

    def test_ac52_no_expires_at_logic(self) -> None:
        source = _FLEET_CLIENT_PATH.read_text(encoding="utf-8")
        self.assertNotRegex(source, r"expires_at\s*[<>]")
        for line in source.splitlines():
            if "expires_at" not in line:
                continue
            self.assertNotIn("datetime", line)
            self.assertNotRegex(line, r"expires_at\s*[<>=!]")

    def test_ac39_acquire_nonblocking_release_in_finally(self) -> None:
        source = _FLEET_CLIENT_PATH.read_text(encoding="utf-8")
        acquires = re.findall(r"FLEET_WRITE_GATE\.acquire\(blocking=False\)", source)
        self.assertEqual(len(acquires), 1, "the poll path acquires the gate exactly once")
        self.assertEqual(source.count("FLEET_WRITE_GATE.release()"), 2,
                         "release only on the enqueue-error path and in the worker")
        worker = inspect.getsource(fleet_client.FleetClient._write_loop)
        self.assertIn("finally:", worker)
        self.assertIn("FLEET_WRITE_GATE.release()", worker)
        self.assertLess(worker.index("self._post_ack("),
                        worker.index("FLEET_WRITE_GATE.release()"),
                        "the gate is released only after the terminal ack")

    def test_ac39_acquire_after_dedupe_and_arg_checks(self) -> None:
        handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
        client, recorder = self._client(handlers={"trigger-sync": handler})
        counting = _CountingGate(fleet_client.FLEET_WRITE_GATE)
        with mock.patch.object(fleet_client, "FLEET_WRITE_GATE", counting):
            first = self._deliver(client, _command(_CID_A, "trigger-sync", {"mode": "validate"}))
            self.assertEqual(first["status"], "accepted")
            self.assertTrue(recorder.wait_terminal(1))
            self.assertEqual(counting.acquires, 1)
            duplicate = self._deliver(client, _command(_CID_A, "trigger-sync",
                                                       {"mode": "validate"}))
            self.assertEqual(duplicate["error"]["code"], "duplicate_command")
            invalid = self._deliver(client, _command(_CID_B, "trigger-sync", {"mode": "bogus"}))
            self.assertEqual(invalid["error"]["code"], "invalid_args")
            self.assertEqual(counting.acquires, 1,
                             "duplicate/invalid commands must not acquire the gate")
        # Source order: gate acquisition is the last of the four poll-path steps.
        poll_path = inspect.getsource(
            fleet_client.FleetClient._handle_write_command)
        markers = ["self._load_write_allowed()",
                   "self._register_command_id(command_id)",
                   "validate_write_args(",
                   "FLEET_WRITE_GATE.acquire(blocking=False)"]
        positions = [poll_path.find(marker) for marker in markers]
        self.assertNotIn(-1, positions, "poll-path marker missing")
        self.assertEqual(positions, sorted(positions),
                         "gate acquisition must follow gate, dedupe and arg checks")


# --------------------------------------------------------------------------- #
# trigger-sync handler                                                        #
# --------------------------------------------------------------------------- #


class TestTriggerSyncHandler(unittest.TestCase):
    """AC-39 / R-16: the injected handler runs sync.py unchanged, never busy."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="fleet-trigger-sync-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self._admin_saved: dict[str, Any] = {}
        self._path_snapshot = list(sys.path)
        self.admin = _load_admin_server()

    def tearDown(self) -> None:
        handler_cls = self.admin.AdminRequestHandler
        for name, value in self._admin_saved.items():
            if value is _MISSING:
                if hasattr(handler_cls, name):
                    delattr(handler_cls, name)
            else:
                setattr(handler_cls, name, value)
        sys.path[:] = self._path_snapshot

    def _install_executor(self, executor: Any) -> None:
        handler_cls = self.admin.AdminRequestHandler
        for name in ("root", "sync_executor"):
            if name not in self._admin_saved:
                self._admin_saved[name] = getattr(handler_cls, name, _MISSING)
        handler_cls.root = self.root
        handler_cls.sync_executor = executor

    def test_handler_validate_and_run(self) -> None:
        lines = [f"step {index:02d} generating agent files" for index in range(1, 61)]
        lines[19] = "export GITHUB_TOKEN=ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        executor = _StubExecutor(output="\n".join(lines), returncode=0)
        self._install_executor(executor)
        handler = self.admin._fleet_trigger_sync_handler

        validate = handler({"mode": "validate"})
        self.assertEqual(validate["status"], "ok")
        self.assertEqual(validate["result"]["exit_code"], 0)
        self.assertEqual(executor.calls, ["dry_run"], "validate runs the executor once")
        tail = validate["result"]["tail"]
        self.assertEqual(len(tail), 50, "tail is capped at 50 lines")
        self.assertEqual(tail[0], lines[10])
        joined = "\n".join(tail)
        self.assertNotIn("ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6", joined)
        self.assertIn("ghp_***", joined)

        executor.calls.clear()
        run = handler({"mode": "run"})
        self.assertEqual(run["status"], "ok")
        self.assertEqual(run["result"]["exit_code"], 0)
        self.assertEqual(executor.calls, ["run"], "run runs the executor once")

    def test_handler_nonzero_exit_is_internal_error(self) -> None:
        lines = [f"warning line {index:02d}" for index in range(1, 61)]
        executor = _StubExecutor(output="\n".join(lines), returncode=2)
        self._install_executor(executor)
        result = self.admin._fleet_trigger_sync_handler({"mode": "run"})
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "internal_error")
        self.assertIn("exit", result["error"]["message"])
        self.assertEqual(result["result"]["exit_code"], 2)
        self.assertEqual(len(result["result"]["tail"]), 50)
        self.assertNotIn("busy", result)
        self.assertEqual(executor.calls, ["run"])

    def test_write_handlers_table_contains_trigger_sync(self) -> None:
        handlers = self.admin._fleet_write_handlers()
        self.assertIn("trigger-sync", handlers)
        self.assertIs(handlers["trigger-sync"], self.admin._fleet_trigger_sync_handler)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
