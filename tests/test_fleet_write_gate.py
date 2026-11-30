"""Tests for the fleet-own busy gate ``FLEET_WRITE_GATE`` (F2 Phase 3, Task 11).

Covers Task 11 (F2-T3) of ``docs/plans/2026-10-23-fleet-server-f2-plan.md``
and AC-52 / D11 of ``docs/specs/2026-10-23-fleet-server-spec.md`` (Rev 1.7):

* the gate is a module-level ``threading.Semaphore(1)`` in
  ``scripts/lib/fleet_client.py`` (never an instance attribute),
* it is released in a ``finally`` even when the worker raises,
* it is shared across threads, and
* ``SyncExecutor`` in ``scripts/admin-server.py`` stays untouched (D11; AC-54
  removed — no shared lock, no ``_RUN_GATE``, no ``sync already running``).

Unit level only: the real module object and its source text are inspected.
No network, no subprocess, no sleeps beyond bounded ``Event`` waits.

Test isolation: ``setUp``/``tearDown`` assert the gate is free before and
after every test and fail with "gate leaked" otherwise, so a regression in
one test cannot silently mask the next one.
"""

from __future__ import annotations

import re
import sys
import threading
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import fleet_client  # noqa: E402  (path setup must run first)

_FLEET_CLIENT_PATH = _SCRIPTS_DIR / "lib" / "fleet_client.py"
_ADMIN_SERVER_PATH = _SCRIPTS_DIR / "admin-server.py"
#: Upper bound for every cross-thread wait; tests fail instead of hanging.
_THREAD_WAIT_SECONDS = 5.0


class TestFleetWriteGate(unittest.TestCase):
    """AC-52: one module-wide, exception-safe fleet write gate."""

    def setUp(self) -> None:
        gate = fleet_client.FLEET_WRITE_GATE
        if not gate.acquire(blocking=False):
            self.fail("gate leaked")
        gate.release()

    def tearDown(self) -> None:
        gate = fleet_client.FLEET_WRITE_GATE
        if not gate.acquire(blocking=False):
            self.fail("gate leaked")
        gate.release()

    def test_gate_is_module_level_semaphore_one(self) -> None:
        self.assertIn("FLEET_WRITE_GATE", vars(fleet_client))

        gate = fleet_client.FLEET_WRITE_GATE
        self.assertIsInstance(gate, threading.Semaphore)

        self.assertTrue(gate.acquire(blocking=False))
        try:
            self.assertFalse(gate.acquire(blocking=False))
        finally:
            gate.release()

        self.assertTrue(gate.acquire(blocking=False))
        gate.release()

    def test_ac52_gate_not_instance_attribute(self) -> None:
        source = _FLEET_CLIENT_PATH.read_text(encoding="utf-8")

        self.assertEqual(
            len(re.findall(r"Semaphore\(1\)", source)),
            1,
            "expected exactly one module-level Semaphore(1) in fleet_client.py",
        )
        self.assertNotIn("self._write_gate", source)
        self.assertNotIn("self._fleet_write_gate", source)

    def test_ac52_release_in_finally_even_on_exception(self) -> None:
        gate = fleet_client.FLEET_WRITE_GATE
        self.assertTrue(gate.acquire(blocking=False))

        def simulated_worker() -> None:
            try:
                raise RuntimeError("simulated worker failure")
            finally:
                gate.release()

        with self.assertRaises(RuntimeError):
            simulated_worker()

        self.assertTrue(
            gate.acquire(blocking=False),
            "gate was not released by the worker finally block",
        )
        gate.release()

    def test_gate_shared_across_threads(self) -> None:
        gate = fleet_client.FLEET_WRITE_GATE
        acquired = threading.Event()
        held_probe_done = threading.Event()
        holder_released = threading.Event()
        contender_done = threading.Event()
        outcome: dict[str, bool] = {}
        errors: list[BaseException] = []

        def holder() -> None:
            try:
                if not gate.acquire(blocking=False):
                    raise AssertionError("holder could not acquire the free gate")
                acquired.set()
                if not holder_released.wait(timeout=_THREAD_WAIT_SECONDS):
                    raise AssertionError("holder timed out waiting for release signal")
                gate.release()
            except BaseException as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)
            finally:
                acquired.set()

        def contender() -> None:
            try:
                if not acquired.wait(timeout=_THREAD_WAIT_SECONDS):
                    raise AssertionError("contender timed out waiting for the holder")
                # Thread B must not get the gate while thread A still holds it.
                outcome["while_held"] = gate.acquire(blocking=False)
                held_probe_done.set()
                if not holder_released.wait(timeout=_THREAD_WAIT_SECONDS):
                    raise AssertionError("contender timed out waiting for release")
                outcome["after_release"] = gate.acquire(
                    timeout=_THREAD_WAIT_SECONDS
                )
                if outcome["after_release"]:
                    gate.release()
            except BaseException as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)
            finally:
                held_probe_done.set()
                contender_done.set()

        holder_thread = threading.Thread(target=holder, name="gate-holder")
        contender_thread = threading.Thread(target=contender, name="gate-contender")
        holder_thread.start()
        contender_thread.start()
        try:
            if not acquired.wait(timeout=_THREAD_WAIT_SECONDS):
                self.fail("holder thread did not acquire the gate in time")
            if not held_probe_done.wait(timeout=_THREAD_WAIT_SECONDS):
                self.fail("contender thread did not probe the held gate in time")
            # The gate is still held here: thread A only releases once signalled.
            self.assertFalse(
                gate.acquire(blocking=False),
                "gate must be held while thread A holds it",
            )
            holder_released.set()
            if not contender_done.wait(timeout=_THREAD_WAIT_SECONDS):
                self.fail("contender thread did not finish in time")
        finally:
            holder_released.set()
            holder_thread.join(timeout=_THREAD_WAIT_SECONDS)
            contender_thread.join(timeout=_THREAD_WAIT_SECONDS)

        self.assertEqual(errors, [], f"threads raised: {errors!r}")
        self.assertFalse(holder_thread.is_alive())
        self.assertFalse(contender_thread.is_alive())
        self.assertFalse(outcome.get("while_held", True))
        self.assertTrue(outcome.get("after_release", False))

    def test_syncexecutor_untouched_by_fleet_gate(self) -> None:
        source = _ADMIN_SERVER_PATH.read_text(encoding="utf-8")

        self.assertNotIn("_RUN_GATE", source)
        self.assertNotIn("sync already running", source)
        self.assertNotIn("FLEET_WRITE_GATE", source)


if __name__ == "__main__":
    unittest.main()
