"""Instance-wide sync lock tests for ``scripts/admin-server.py`` (issue #1355).

The admin server runs on a threading HTTP server with a single
``SyncExecutor`` instance per server. Without a lock, two overlapping
sync-starting requests would run ``sync.py`` twice against the same tree and
corrupt each other's generated artefacts. The contract covered here:

* a second run while a sync is in flight is rejected with
  ``{"error": "sync_in_progress"}`` (HTTP 409 on every sync-starting route);
* the slot is released after success, non-zero exit, exception and timeout
  (``finally`` semantics);
* a lock held longer than ``SYNC_LOCK_STALE_SECONDS`` (subprocess timeout +
  grace) is taken over so a crashed run cannot block the UI forever.

``admin-server.py`` is loaded through :mod:`importlib` because the file name
contains a hyphen (the pattern of ``tests/test_admin_server.py``). No test
starts a real ``sync.py``: ``subprocess.run`` is always mocked.
"""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

_spec = importlib.util.spec_from_file_location(
    "admin_server_sync_lock", REPO_ROOT / "scripts" / "admin-server.py"
)
admin_server = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(admin_server)

SyncExecutor = admin_server.SyncExecutor

PROJECT_YAML = "project: {}\n"


def _make_root(tmp: str) -> Path:
    """Build a throwaway project root with config and a stub ``sync.py``."""
    root = Path(tmp)
    (root / "scripts").mkdir()
    (root / "scripts" / "sync.py").write_text("# stub", encoding="utf-8")
    (root / ".meta-config").mkdir()
    (root / ".meta-config" / "project.yaml").write_text(PROJECT_YAML, encoding="utf-8")
    return root


def _ok(stdout: str = "OK") -> mock.Mock:
    """A successful ``subprocess.run`` result."""
    return mock.Mock(returncode=0, stdout=stdout, stderr="")


class TestSyncLockConstants(unittest.TestCase):
    """The stale threshold must stay above the subprocess timeout."""

    def test_timeout_matches_previous_subprocess_timeout(self) -> None:
        self.assertEqual(SyncExecutor.SYNC_TIMEOUT_SECONDS, 300)

    def test_stale_threshold_adds_grace_above_timeout(self) -> None:
        self.assertEqual(
            SyncExecutor.SYNC_LOCK_STALE_SECONDS,
            SyncExecutor.SYNC_TIMEOUT_SECONDS + SyncExecutor.SYNC_LOCK_GRACE_SECONDS,
        )
        self.assertGreater(
            SyncExecutor.SYNC_LOCK_STALE_SECONDS, SyncExecutor.SYNC_TIMEOUT_SECONDS
        )

    def test_error_code_is_stable(self) -> None:
        self.assertEqual(SyncExecutor.SYNC_IN_PROGRESS_ERROR, "sync_in_progress")

    def test_fresh_executor_reports_no_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            self.assertFalse(executor.sync_in_progress)
            self.assertIsNone(executor.lock_age_seconds())


class TestSyncLockConcurrency(unittest.TestCase):
    """Parallel runs: the second caller is rejected, never executed."""

    def test_second_call_while_running_returns_sync_in_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            started = threading.Event()
            release = threading.Event()

            def _blocking_run(*_args: Any, **_kwargs: Any) -> mock.Mock:
                started.set()
                self.assertTrue(release.wait(timeout=10), "blocking stub never released")
                return _ok()

            first: dict = {}

            def _run_first() -> None:
                first["result"] = executor.run()

            with mock.patch.object(
                admin_server.subprocess, "run", side_effect=_blocking_run
            ) as run_mock:
                worker = threading.Thread(target=_run_first)
                worker.start()
                try:
                    self.assertTrue(started.wait(timeout=10), "first sync never started")
                    self.assertTrue(executor.sync_in_progress)

                    second = executor.run()

                    self.assertFalse(second["success"])
                    self.assertEqual(second["error"], "sync_in_progress")
                    self.assertEqual(second["returncode"], -1)
                    # Only the first (still running) run spawned a subprocess.
                    self.assertEqual(run_mock.call_count, 1)
                finally:
                    release.set()
                    worker.join(timeout=10)
            self.assertFalse(worker.is_alive())
            self.assertTrue(first["result"]["success"])
            self.assertFalse(executor.sync_in_progress)

    def test_dry_run_and_init_run_share_the_same_lock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor._acquire_sync_lock())
                try:
                    for call in (executor.run, executor.dry_run, executor.init_run):
                        result = call()
                        self.assertEqual(result["error"], "sync_in_progress")
                        self.assertFalse(result["success"])
                finally:
                    executor._release_sync_lock()
                self.assertTrue(executor.run()["success"])

    def test_cleanup_preview_propagates_lock_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor._acquire_sync_lock())
                try:
                    preview = executor.cleanup_preview()
                finally:
                    executor._release_sync_lock()
            # Must not be downgraded to sync_preview_failed; the route maps this
            # error to 409.
            self.assertEqual(preview["error"], "sync_in_progress")
            self.assertFalse(preview["success"])


class TestSyncLockRelease(unittest.TestCase):
    """The slot is free again after every exit path (``finally`` semantics)."""

    def test_released_after_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor.run()["success"])
            self.assertFalse(executor.sync_in_progress)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor.run()["success"])

    def test_released_after_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            failing = mock.Mock(returncode=1, stdout="", stderr="boom")
            with mock.patch.object(admin_server.subprocess, "run", return_value=failing):
                result = executor.run()
            self.assertFalse(result["success"])
            self.assertNotIn("error", result)
            self.assertFalse(executor.sync_in_progress)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor.run()["success"])

    def test_released_after_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            timeout = subprocess.TimeoutExpired(cmd="sync.py", timeout=300)
            with mock.patch.object(admin_server.subprocess, "run", side_effect=timeout):
                result = executor.run()
            self.assertFalse(result["success"])
            self.assertIn("timed out", result["output"])
            self.assertFalse(executor.sync_in_progress)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor.run()["success"])

    def test_released_after_exception(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            with mock.patch.object(
                admin_server.subprocess, "run", side_effect=RuntimeError("kaboom")
            ):
                result = executor.run()
            self.assertFalse(result["success"])
            self.assertIn("kaboom", result["output"])
            self.assertFalse(executor.sync_in_progress)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                self.assertTrue(executor.run()["success"])

    def test_released_when_status_write_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                with mock.patch.object(
                    executor, "_record_run", side_effect=RuntimeError("disk gone")
                ):
                    with self.assertRaises(RuntimeError):
                        executor.run()
            self.assertFalse(executor.sync_in_progress)


class TestSyncLockStaleRecovery(unittest.TestCase):
    """An abandoned lock (crashed run) is taken over, not held forever."""

    def _age_lock(self, executor: "Any", seconds: float) -> None:
        with executor._lock_guard:
            executor._sync_started_at = executor._clock() - seconds

    def test_stale_lock_is_taken_over(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            self._age_lock(executor, SyncExecutor.SYNC_LOCK_STALE_SECONDS + 30)
            self.assertTrue(executor.sync_in_progress)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()):
                with self.assertLogs("agent_meta.admin_server", level="WARNING") as logs:
                    result = executor.run()
            self.assertTrue(result["success"])
            self.assertFalse(executor.sync_in_progress)
            self.assertTrue(
                any("stale" in line for line in logs.output),
                f"stale takeover not logged: {logs.output}",
            )

    def test_lock_inside_threshold_is_not_taken_over(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            self._age_lock(executor, SyncExecutor.SYNC_LOCK_STALE_SECONDS - 1)
            with mock.patch.object(admin_server.subprocess, "run", return_value=_ok()) as run_mock:
                result = executor.run()
            self.assertEqual(result["error"], "sync_in_progress")
            run_mock.assert_not_called()

    def test_lock_age_seconds_reports_held_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            executor = SyncExecutor(_make_root(tmp))
            self._age_lock(executor, 42)
            age = executor.lock_age_seconds()
            self.assertIsNotNone(age)
            self.assertAlmostEqual(age, 42, delta=1)


class TestSyncLockHttpMapping(unittest.TestCase):
    """Sync-starting routes answer a lost lock race with HTTP 409."""

    def _handler(self, executor: mock.Mock) -> tuple[Any, dict]:
        handler = admin_server.AdminRequestHandler.__new__(
            admin_server.AdminRequestHandler
        )
        raw = json.dumps({}).encode("utf-8")
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        captured: dict = {}

        def _send_json(payload: Any, status: int = 200, **_kwargs: Any) -> None:
            captured["payload"] = payload
            captured["status"] = status

        handler._send_json = _send_json
        previous = getattr(admin_server.AdminRequestHandler, "sync_executor", None)
        admin_server.AdminRequestHandler.sync_executor = executor
        self.addCleanup(
            setattr, admin_server.AdminRequestHandler, "sync_executor", previous
        )
        return handler, captured

    @staticmethod
    def _in_progress() -> dict:
        return {
            "success": False,
            "error": SyncExecutor.SYNC_IN_PROGRESS_ERROR,
            "output": "another sync run is already in progress",
            "returncode": -1,
        }

    def test_sync_run_route_answers_409(self) -> None:
        stub = mock.Mock()
        stub.run.return_value = self._in_progress()
        handler, captured = self._handler(stub)

        handler._route_post_sync_run()

        self.assertEqual(captured["status"], 409)
        self.assertEqual(captured["payload"]["error"], "sync_in_progress")

    def test_sync_dry_run_route_answers_409(self) -> None:
        stub = mock.Mock()
        stub.dry_run.return_value = self._in_progress()
        handler, captured = self._handler(stub)

        handler._route_post_sync_dry_run()

        self.assertEqual(captured["status"], 409)

    def test_setup_init_sync_route_answers_409(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_root(tmp)
            stub = mock.Mock()
            stub.init_run.return_value = self._in_progress()
            handler, captured = self._handler(stub)
            # ``root`` is only annotated on the class (no default); it is set
            # by AdminServer at start-up. Tolerate its absence in tests.
            missing = object()
            previous_root = getattr(
                admin_server.AdminRequestHandler, "root", missing
            )
            admin_server.AdminRequestHandler.root = root
            try:
                handler._route_post_setup_init_sync()
            finally:
                if previous_root is missing:
                    del admin_server.AdminRequestHandler.root
                else:
                    admin_server.AdminRequestHandler.root = previous_root

        self.assertEqual(captured["status"], 409)

    def test_render_standalone_route_answers_409(self) -> None:
        stub = mock.Mock()
        stub.render_standalone.return_value = self._in_progress()
        handler, captured = self._handler(stub)

        handler._route_post_sync_render_standalone()

        self.assertEqual(captured["status"], 409)

    def test_cleanup_preview_route_answers_409(self) -> None:
        stub = mock.Mock()
        stub.cleanup_preview.return_value = self._in_progress()
        handler, captured = self._handler(stub)

        handler._route_post_roles_cleanup_preview()

        self.assertEqual(captured["status"], 409)
        self.assertEqual(captured["payload"]["error"], "sync_in_progress")

    def test_successful_result_stays_200(self) -> None:
        stub = mock.Mock()
        stub.run.return_value = {"success": True, "returncode": 0, "output": "OK"}
        handler, captured = self._handler(stub)

        handler._route_post_sync_run()

        self.assertEqual(captured["status"], 200)


if __name__ == "__main__":
    unittest.main()
