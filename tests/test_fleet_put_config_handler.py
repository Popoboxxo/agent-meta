"""Tests for the fleet ``put-config`` handler and Admin-UI parity (F2 Phase 4).

Covers Task 19 (F2-T5) of ``docs/plans/2026-10-23-fleet-server-f2-plan.md`` and
AC-41, AC-42, AC-43, AC-44, AC-45, AC-53 of
``docs/specs/2026-10-23-fleet-server-spec.md`` (Rev 1.7):

* ``TestPutConfigHandler``: end-to-end through ``FleetClient.handle_command``
  (gate chain -> ``accepted`` -> write worker -> terminal ack) against a real
  ``admin-server._fleet_put_config_handler`` and a throw-away project root,
* ``TestAdminUiParity``: both write paths share ``_validate_project_document``,
* ``TestConfigManagerRoundtripGuard``: the keyword-only ``roundtrip_guard`` of
  ``ConfigManager.write`` (Admin-UI behaviour stays unchanged).

Design notes: no network, no subprocess; ``FleetClient._post_ack`` is stubbed.
Every wait is an event/condition wait of at most 5 s. ``FLEET_WRITE_GATE`` is
module-wide; ``tearDown`` fails with "gate leaked" if a test left it taken.
All fixture data is synthetic.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import inspect
import os
import re
import stat
import sys
import tempfile
import textwrap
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
from lib.redaction import REDACTED  # noqa: E402
from lib.yaml_roundtrip import YamlRoundTripLoss  # noqa: E402

_ADMIN_SERVER_PATH = _SCRIPTS_DIR / "admin-server.py"
_FLEET_CLIENT_PATH = _SCRIPTS_DIR / "lib" / "fleet_client.py"
_WAIT = 5.0
_MISSING = object()
_ADMIN_MODULE: Any = None

#: Required ``cmd_`` + 16 hex shape; a counter keeps ids unique per test.
_CID = "cmd_{:016x}"

_PLAIN_DOC: dict = {
    "dod-preset": "standard",
    "model-overrides": {"developer": "balanced"},
    "max-parallel-agents": 2,
    "fleet": {"enabled": True, "url": "http://127.0.0.1:7430",
              "allow-remote-write": True, "heartbeat-interval": 60,
              "token-file": ".meta-viz/fleet.token"},
    "admin-ui": {"token": "synthetic-admin-token"},
}

#: Hand-authored comments, all at column 0 above a top-level key: a segment
#: patch of ``model-overrides`` keeps every comment and the key order (AC-45).
_PATCHABLE_TEXT = """\
# Project configuration (hand-authored)
dod-preset: standard
# parallelism cap
max-parallel-agents: 2
# per-role model pins
model-overrides:
  developer: balanced
fleet:
  enabled: true
  url: http://127.0.0.1:7430
  allow-remote-write: true
  heartbeat-interval: 60
  token-file: .meta-viz/fleet.token
admin-ui:
  token: synthetic-admin-token
"""

#: Patchable, but the section that gets changed carries an indented comment and
#: an inline comment: re-rendering it would lose them (AC-45, T18).
_INLINE_COMMENT_TEXT = """\
# Project configuration (hand-authored)
dod-preset: standard
max-parallel-agents: 2
model-overrides:
  # pinned for cost reasons
  developer: balanced  # keep cheap
fleet:
  enabled: true
  url: http://127.0.0.1:7430
  allow-remote-write: true
  heartbeat-interval: 60
  token-file: .meta-viz/fleet.token
admin-ui:
  token: synthetic-admin-token
"""

#: An anchor/alias makes the document unpatchable; the full-dump fallback would
#: drop the comment, so the round-trip guard must abort (AC-45).
_NON_PATCHABLE_TEXT = """\
# Project configuration (hand-authored)
dod-preset: standard
shared: &shared
  a: 1
shared-copy: *shared
max-parallel-agents: 2
model-overrides:
  developer: balanced
fleet:
  enabled: true
  url: http://127.0.0.1:7430
  allow-remote-write: true
  heartbeat-interval: 60
  token-file: .meta-viz/fleet.token
admin-ui:
  token: synthetic-admin-token
"""


def _load_admin_server() -> Any:
    """Load ``admin-server.py`` once (hyphenated file name -> importlib)."""
    global _ADMIN_MODULE
    if _ADMIN_MODULE is None:
        spec = importlib.util.spec_from_file_location(
            "admin_server_put_config_handler_tests", _ADMIN_SERVER_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _ADMIN_MODULE = module
    return _ADMIN_MODULE


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _set(path: str, value: Any = "max") -> dict:
    return {"op": "set", "path": path, "value": value}


def _delete(path: str) -> dict:
    return {"op": "delete", "path": path}


class _AckRecorder:
    """Capture ack bodies in send order and signal terminal acks."""

    def __init__(self, client: fleet_client.FleetClient) -> None:
        self.acks: list[dict[str, Any]] = []
        self._client = client
        self._cond = threading.Condition()

    def post(self, command_id: str, body: Mapping[str, Any]) -> None:
        with self._cond:
            self.acks.append(dict(body))
            self._cond.notify_all()
        self._client._ack_posted(body)  # PA-3: otherwise the worker waits 25 s

    def wait_terminal(self, count: int = 1) -> bool:
        def reached() -> bool:
            return sum(1 for a in self.acks if a.get("status") in ("ok", "error")) >= count
        with self._cond:
            return self._cond.wait_for(reached, _WAIT)

    def statuses(self) -> list[str]:
        with self._cond:
            return [str(a.get("status")) for a in self.acks]


class _RootCase(unittest.TestCase):
    """Throw-away project root with a real ``AdminRequestHandler`` context."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="fleet-put-config-test-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self._counter = 0
        self._clients: list[fleet_client.FleetClient] = []
        self._saved: dict[str, Any] = {}
        self._path_snapshot = list(sys.path)
        gate = fleet_client.FLEET_WRITE_GATE
        if not gate.acquire(blocking=False):
            self.fail("gate leaked")
        gate.release()

    def tearDown(self) -> None:
        for client in self._clients:
            client.stop()
        cls = _load_admin_server().AdminRequestHandler
        for name, value in self._saved.items():
            if value is _MISSING:
                if name in cls.__dict__:
                    delattr(cls, name)
            else:
                setattr(cls, name, value)
        sys.path[:] = self._path_snapshot
        gate = fleet_client.FLEET_WRITE_GATE
        leaked = not gate.acquire(blocking=False)
        if not leaked:
            gate.release()
        else:
            gate.release()  # restore the invariant for the next test
        self.assertFalse(leaked, "gate leaked")

    # -- fixtures ---------------------------------------------------------- #

    @property
    def project_path(self) -> Path:
        return self.root / ".meta-config" / "project.yaml"

    def make_root(self, kind: str = "plain") -> Path:
        """Write ``project.yaml`` (plain | patchable | non-patchable) and wire the handler."""
        config_dir = self.root / ".meta-config"
        config_dir.mkdir(parents=True, exist_ok=True)
        if kind == "plain":
            text = yaml.safe_dump(_PLAIN_DOC, sort_keys=False)
        elif kind == "patchable":
            text = _PATCHABLE_TEXT
        elif kind == "inline-comment":
            text = _INLINE_COMMENT_TEXT
        else:
            text = _NON_PATCHABLE_TEXT
        self.project_path.write_text(text, encoding="utf-8")
        os.chmod(self.project_path, 0o600)
        schema_dst = self.root / "config" / "project-config.schema.json"
        if not schema_dst.exists():
            schema_dst.parent.mkdir(parents=True, exist_ok=True)
            schema_dst.write_bytes(
                (_PROJECT_ROOT / "config" / "project-config.schema.json").read_bytes()
            )
        admin = _load_admin_server()
        cls = admin.AdminRequestHandler
        for name in ("root", "config_manager"):
            if name not in self._saved:
                self._saved[name] = cls.__dict__.get(name, _MISSING)
        cls.root = self.root
        cls.config_manager = admin.ConfigManager(self.root, "project_admin")
        return self.project_path

    def backups(self) -> list[str]:
        return sorted(p.name for p in self.project_path.parent.glob("project.yaml.bak.*"))

    def tmp_files(self) -> list[str]:
        return sorted(p.name for p in self.project_path.parent.glob("*.tmp"))

    # -- end-to-end driving ------------------------------------------------ #

    def client(self, handlers: Mapping[str, Any] | None = None
               ) -> tuple[fleet_client.FleetClient, _AckRecorder]:
        (self.root / ".meta-viz").mkdir(parents=True, exist_ok=True, mode=0o700)
        token_path = self.root / ".meta-viz" / "fleet.token"
        if not token_path.exists():
            token_path.write_text("synthetic-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
            os.chmod(token_path, 0o600)
        settings = fleet_client.load_fleet_settings(self.root)
        assert settings is not None, "fixture project.yaml must enable fleet"
        if handlers is None:
            handlers = {"put-config": _load_admin_server()._fleet_put_config_handler}
        client = fleet_client.FleetClient(self.root, settings, write_handlers=dict(handlers))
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

    def next_id(self) -> str:
        self._counter += 1
        return _CID.format(self._counter)

    def deliver(self, client: fleet_client.FleetClient, ops: list, *,
                base: str | None = None, key: str = "project") -> dict:
        """One poll iteration: handle the command and post its first ack."""
        command_id = self.next_id()
        args = {"key": key,
                "base_sha256": base if base is not None else _sha(self.project_path),
                "ops": ops}
        command = {"command_id": command_id, "type": "put-config", "args": args}
        ack = client.handle_command(command)
        client._post_ack(command_id, ack)
        return ack

    def run_put(self, ops: list, *, base: str | None = None) -> tuple[dict, dict]:
        """Deliver one command; return ``(first ack, terminal ack)`` (accepted only)."""
        client, recorder = self.client()
        first = self.deliver(client, ops, base=base)
        self.assertEqual(first["status"], "accepted", first)
        self.assertTrue(recorder.wait_terminal(1), "no terminal ack")
        statuses = recorder.statuses()
        self.assertEqual(len(statuses), 2, statuses)
        self.assertEqual(statuses[0], "accepted")
        self.assertIn(statuses[1], ("ok", "error"))
        return first, recorder.acks[-1]

    def wait_audit(self, needle: str, timeout: float = _WAIT) -> bool:
        """Poll the instance audit log until ``needle`` appears (bounded)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if needle in self.audit():
                    return True
            except OSError:
                pass
            time.sleep(0.02)
        return False

    def audit(self) -> str:
        return (self.root / ".meta-viz" / "fleet-audit.log").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# Handler (end-to-end)                                                        #
# --------------------------------------------------------------------------- #


class TestPutConfigHandler(_RootCase):
    """AC-41..AC-45: gate chain, validation and write behaviour of ``put-config``."""

    def test_ac42_base_hash_mismatch_no_write(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        _first, terminal = self.run_put([_set("model-overrides.developer")], base="0" * 64)
        self.assertEqual(terminal["status"], "error")
        self.assertEqual(terminal["error"]["code"], "base_hash_mismatch")
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(self.backups(), [])

    def test_ac44_valid_write_backup_mode_audit(self) -> None:
        self.make_root("plain")
        _first, terminal = self.run_put([_set("model-overrides.developer", "max")])
        self.assertEqual(terminal["status"], "ok", terminal)
        result = terminal["result"]
        self.assertEqual(set(result), {"backup"})
        self.assertIsInstance(result["backup"], str)
        self.assertNotIn("/", result["backup"])
        self.assertTrue((self.project_path.parent / result["backup"]).is_file())
        self.assertNotIn("comments_lost", result)
        self.assertEqual(stat.S_IMODE(self.project_path.stat().st_mode), 0o600)
        written = yaml.safe_load(self.project_path.read_text(encoding="utf-8"))
        self.assertEqual(written["model-overrides"], {"developer": "max"})
        # The worker posts the terminal ack before it appends the audit line
        # and releases the gate, so poll (bounded) instead of reading at once.
        self.assertTrue(self.wait_audit("command_ack"), "no command_ack audit line")

    def test_ac44_fleet_never_passes_allow_lossy(self) -> None:
        self.assertNotIn("allow_lossy", _FLEET_CLIENT_PATH.read_text(encoding="utf-8"))
        handler_src = textwrap.dedent(
            inspect.getsource(_load_admin_server()._fleet_put_config_handler))
        # The handler (docstring included) must not mention the opt-out at all;
        # the AST check below additionally covers keyword, name and attribute.
        self.assertNotIn("allow_lossy", handler_src)
        self.assertNotIn("ALLOW_LOSSY_KEY", handler_src)
        tree = ast.parse(handler_src)
        func = tree.body[0]
        docstring = ast.get_docstring(func, clean=False)
        doc_node = func.body[0].value if docstring is not None else None
        used: set[str] = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and node is not doc_node):
                used.add(node.value)  # string literals outside the docstring
            if isinstance(node, ast.keyword) and node.arg:
                used.add(node.arg)
            elif isinstance(node, ast.Name):
                used.add(node.id)
            elif isinstance(node, ast.Attribute):
                used.add(node.attr)
        self.assertNotIn("allow_lossy", used)
        self.assertNotIn("ALLOW_LOSSY_KEY", used)
        self.assertEqual(handler_src.count("roundtrip_guard=True"), 1)

    def test_ac45_non_patchable_file_aborts_comments_lost(self) -> None:
        self.make_root("non-patchable")
        before_bytes = self.project_path.read_bytes()
        before_sha = _sha(self.project_path)
        before_backups = self.backups()
        _first, terminal = self.run_put(
            [_set("model-overrides.developer", "max")], base=before_sha)
        self.assertEqual(terminal["status"], "error")
        self.assertEqual(terminal["error"]["code"], "comments_lost")
        message = terminal["error"]["message"]
        self.assertNotIn("allow", message.lower())
        self.assertNotIn("__", message)
        self.assertLessEqual(len(message), 200)
        self.assertNotIn("not patchable without losing comments", message)
        for needle in ("comments", "key order", "Edit locally"):
            self.assertIn(needle, message)
        self.assertEqual(_sha(self.project_path), before_sha)
        self.assertEqual(self.project_path.read_bytes(), before_bytes)
        self.assertEqual(self.backups(), before_backups)
        self.assertEqual(self.tmp_files(), [])

    def test_ac45_comment_inside_changed_section_aborts_comments_lost(self) -> None:
        self.make_root("inline-comment")
        before_bytes = self.project_path.read_bytes()
        before_sha = _sha(self.project_path)
        before_backups = self.backups()
        _first, terminal = self.run_put(
            [_set("model-overrides.developer", "max")], base=before_sha)
        self.assertEqual(terminal["status"], "error", terminal)
        self.assertEqual(terminal["error"]["code"], "comments_lost")
        self.assertIn("comment in a changed section", terminal["error"]["message"])
        self.assertEqual(_sha(self.project_path), before_sha)
        self.assertEqual(self.project_path.read_bytes(), before_bytes)
        self.assertEqual(self.backups(), before_backups)
        self.assertEqual(self.tmp_files(), [])

    def test_r20_backup_mode_0600_under_permissive_umask(self) -> None:
        self.make_root("patchable")
        old = os.umask(0o000)
        try:
            _first, terminal = self.run_put([_set("model-overrides.developer", "max")])
        finally:
            os.umask(old)
        self.assertEqual(terminal["status"], "ok", terminal)
        backup = self.project_path.parent / terminal["result"]["backup"]
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)

    def test_ac45_patchable_commented_file_writes_comment_preserving(self) -> None:
        self.make_root("patchable")
        _first, terminal = self.run_put([_set("model-overrides.developer", "max")])
        self.assertEqual(terminal["status"], "ok", terminal)
        text = self.project_path.read_text(encoding="utf-8")
        for comment in ("# Project configuration (hand-authored)",
                        "# parallelism cap", "# per-role model pins"):
            self.assertIn(comment, text)
        keys = re.findall(r"^([A-Za-z][\w-]*):", text, flags=re.MULTILINE)
        self.assertEqual(keys, ["dod-preset", "max-parallel-agents", "model-overrides",
                                "fleet", "admin-ui"])
        self.assertEqual(yaml.safe_load(text)["model-overrides"], {"developer": "max"})
        backup = terminal["result"]["backup"]
        self.assertTrue((self.project_path.parent / backup).is_file())
        self.assertEqual((self.project_path.parent / backup).read_text(encoding="utf-8"),
                         _PATCHABLE_TEXT)

    def test_ac41_path_not_writable_before_accepted(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        client, recorder = self.client()
        ack = self.deliver(client, [_set("not-listed.key")])
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"]["code"], "path_not_writable")
        self.assertEqual(self.project_path.read_bytes(), before)
        # Gate-leak check (Review-Minor 2): the next valid write is accepted, not busy.
        second = self.deliver(client, [_set("model-overrides.developer", "powerful")])
        self.assertEqual(second["status"], "accepted", second)
        self.assertTrue(recorder.wait_terminal(1), "no terminal ack")
        self.assertEqual(recorder.acks[-1]["status"], "ok")

    def test_ac43_redacted_value_before_accepted(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        client, recorder = self.client()
        ack = self.deliver(client, [_set("model-overrides.developer", REDACTED)])
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"]["code"], "redacted_value")
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(recorder.statuses(), ["rejected"])

    def test_apply_failure_is_error_invalid_args_after_accepted(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        _first, terminal = self.run_put([_delete("model-overrides.nonexistent")])
        self.assertEqual(terminal["status"], "error")
        self.assertEqual(terminal["error"]["code"], "invalid_args")
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(self.backups(), [])

    def test_fleet_block_never_writable(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        client, _recorder = self.client()
        for path in ("fleet.allow-remote-write", "fleet.enabled", "fleet"):
            with self.subTest(path=path):
                ack = self.deliver(client, [_set(path, False)])
                self.assertEqual(ack["status"], "rejected")
                self.assertEqual(ack["error"]["code"], "path_not_writable")
        self.assertEqual(self.project_path.read_bytes(), before)

    def test_admin_ui_token_never_returned_or_written(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        client, _recorder = self.client()
        ack = self.deliver(client, [_set("admin-ui.token", "attacker")])
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"]["code"], "path_not_writable")
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertNotIn("synthetic-admin-token", repr(ack))


# --------------------------------------------------------------------------- #
# Admin-UI parity                                                             #
# --------------------------------------------------------------------------- #


def _method_source(name: str) -> str:
    return inspect.getsource(getattr(_load_admin_server().AdminRequestHandler, name))


class TestAdminUiParity(_RootCase):
    """AC-53: Admin-UI and fleet ``put-config`` share ``_validate_project_document``."""

    def _handler(self, args: Mapping[str, Any]) -> dict:
        return _load_admin_server()._fleet_put_config_handler(args)

    def _args(self, ops: list, base: str | None = None) -> dict:
        return {"key": "project",
                "base_sha256": base if base is not None else _sha(self.project_path),
                "ops": ops}

    def test_ac53_validate_project_document_called_by_both_paths(self) -> None:
        self.assertIn("_validate_project_document(", _method_source("_route_put_config"))
        fleet_src = inspect.getsource(_load_admin_server()._fleet_put_config_handler)
        self.assertIn("_validate_project_document(", fleet_src)
        body = _method_source("_validate_project_document")
        self.assertEqual(body.count("self._assert_project_update_writable("), 1)
        self.assertEqual(body.count("self._validate_project_provider_options("), 1)
        self.assertEqual(body.count("self._guard_context_profile_write("), 2)
        self.assertEqual(body.count("self._guard_commit_write("), 1)
        self.assertEqual(body.count("self._guard_test_environments_config("), 1)
        self.assertNotIn("_guard_model_block_write", body)
        self.assertNotIn("_guard_model_block_write", fleet_src)

    def test_ac53_case_a_max_parallel_agents_set(self) -> None:
        # Allowlisted but not in PROJECT_WRITABLE_SECTIONS (spec IC-15, O-F3).
        self.make_root("plain")
        before = self.project_path.read_bytes()
        result = self._handler(self._args([_set("max-parallel-agents", 4)]))
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(result["error"]["code"], "invalid_config")
        self.assertIn("section not allowed", result["error"]["message"])
        self.assertEqual(self.project_path.read_bytes(), before)

    def test_ac53_case_b_context_profile_with_extended_allowlist(self) -> None:
        self.make_root("plain")
        client, _recorder = self.client()
        ack = self.deliver(client, [_set("context-profile", "full")])
        self.assertEqual(ack["status"], "rejected")
        self.assertEqual(ack["error"]["code"], "path_not_writable")
        extended = tuple(fleet_client.REMOTE_WRITE_ALLOWLIST) + ("context-profile",)
        with mock.patch.object(fleet_client, "REMOTE_WRITE_ALLOWLIST", extended):
            before = self.project_path.read_bytes()
            bad = self._handler(self._args([_set("context-profile", "huge")]))
            self.assertEqual(self.project_path.read_bytes(), before)
            ok = self._handler(self._args([_set("context-profile", "compact")]))
        self.assertEqual(ok["status"], "ok", ok)
        self.assertEqual(bad["status"], "error")
        self.assertEqual(bad["error"]["code"], "invalid_config")
        self.assertIn("context-profile.invalid", bad["error"]["message"])

    def test_ac53_case_c_delete_max_parallel_agents(self) -> None:
        self.make_root("plain")
        before = self.project_path.read_bytes()
        result = self._handler(self._args([_delete("max-parallel-agents")]))
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(result["error"]["code"], "invalid_config")
        self.assertIn("section not allowed: max-parallel-agents",
                      result["error"]["message"])
        self.assertEqual(self.project_path.read_bytes(), before)

    def test_ac53_delete_allowed_section_is_written(self) -> None:
        self.make_root("plain")
        result = self._handler(self._args([_delete("model-overrides.developer")]))
        self.assertEqual(result["status"], "ok", result)
        written = yaml.safe_load(self.project_path.read_text(encoding="utf-8"))
        self.assertNotIn("developer", written["model-overrides"])

    def test_ac53_extra_guards_effective(self) -> None:
        # ``commit``: allowlist extension alone suffices (not in the blocklist).
        self.make_root("plain")
        before, sha = self.project_path.read_bytes(), _sha(self.project_path)
        extended = tuple(fleet_client.REMOTE_WRITE_ALLOWLIST) + ("commit",)
        with mock.patch.object(fleet_client, "REMOTE_WRITE_ALLOWLIST", extended):
            result = self._handler(self._args([_set("commit", {"bogus-key": 1})]))
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(result["error"]["code"], "invalid_config")
        self.assertIn("invalid 'commit'", result["error"]["message"])
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(_sha(self.project_path), sha)

        # ``environments`` is blocklisted (blocklist wins): lift it as well so
        # that the guard, not ``apply_config_ops``, is what rejects the write.
        document = dict(_PLAIN_DOC)
        document["test-environments"] = {"dev": {"token-env": "FOO_TOKEN"}}
        self.project_path.write_text(yaml.safe_dump(document, sort_keys=False),
                                     encoding="utf-8")
        before, sha = self.project_path.read_bytes(), _sha(self.project_path)
        extended = tuple(fleet_client.REMOTE_WRITE_ALLOWLIST) + ("environments",)
        never = tuple(k for k in fleet_client.REMOTE_NEVER_WRITABLE if k != "environments")
        with mock.patch.object(fleet_client, "REMOTE_WRITE_ALLOWLIST", extended), \
                mock.patch.object(fleet_client, "REMOTE_NEVER_WRITABLE", never):
            result = self._handler(self._args(
                [_set("environments", {"FOO_TOKEN": {"secret": False}})]))
        self.assertEqual(result["status"], "error", result)
        self.assertEqual(result["error"]["code"], "invalid_config")
        self.assertIn("test-environments", result["error"]["message"])
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(_sha(self.project_path), sha)

    def test_ac53_deletion_check_lives_in_fleet_handler(self) -> None:
        fleet_src = inspect.getsource(_load_admin_server()._fleet_put_config_handler)
        self.assertIn("_assert_project_sections_writable(set(existing) - set(new))",
                      fleet_src)
        self.assertNotIn("_assert_project_sections_writable(",
                         _method_source("_validate_project_document"))

    def test_admin_ui_put_project_unchanged(self) -> None:
        self.make_root("patchable")
        handler = _load_admin_server().AdminRequestHandler.__new__(
            _load_admin_server().AdminRequestHandler)
        sent: list[Any] = []

        def route(body: Any) -> None:
            with mock.patch.object(handler, "_read_body", return_value=body), \
                    mock.patch.object(handler, "_send_json", side_effect=sent.append):
                handler._route_put_config("project")

        # Valid full-document save: deep-merged, written, comments kept (patch path).
        route({"model-overrides": {"developer": "fast"}})
        self.assertEqual(sent[-1]["status"], "saved")
        self.assertEqual(sent[-1]["key"], "project")
        text = self.project_path.read_text(encoding="utf-8")
        self.assertIn("# per-role model pins", text)
        self.assertEqual(yaml.safe_load(text)["model-overrides"], {"developer": "fast"})
        # A changed read-only section is still rejected with the historic message.
        before = self.project_path.read_bytes()
        with self.assertRaises(ValueError) as ctx:
            route({"fleet": {"enabled": False}})
        self.assertEqual(str(ctx.exception), "section not allowed: fleet")
        # Empty body and non-mapping body keep their historic errors.
        with self.assertRaises(ValueError) as ctx:
            route(None)
        self.assertEqual(str(ctx.exception), "empty body")
        with self.assertRaises(ValueError) as ctx:
            route(["not", "an", "object"])
        self.assertEqual(str(ctx.exception), "expected a JSON object for project config")
        self.assertEqual(self.project_path.read_bytes(), before)


# --------------------------------------------------------------------------- #
# ConfigManager round-trip guard                                              #
# --------------------------------------------------------------------------- #


class TestConfigManagerRoundtripGuard(_RootCase):
    """AC-44/AC-45: keyword-only ``roundtrip_guard`` on ``ConfigManager.write``."""

    def setUp(self) -> None:
        super().setUp()
        self.admin = _load_admin_server()

    def _manager(self, kind: str) -> Any:
        self.make_root(kind)
        return self.admin.ConfigManager(self.root, "project_admin")

    @staticmethod
    def _changed(doc: Any) -> dict:
        data = dict(doc)
        data["model-overrides"] = {"developer": "powerful"}
        return data

    def test_roundtrip_guard_aborts_non_patchable_file(self) -> None:
        mgr = self._manager("non-patchable")
        before, backups = self.project_path.read_bytes(), self.backups()
        data = self._changed(mgr.read("project"))
        with self.assertRaises(YamlRoundTripLoss):
            mgr.write("project", data, roundtrip_guard=True)
        self.assertEqual(self.project_path.read_bytes(), before)
        self.assertEqual(self.backups(), backups)
        self.assertEqual(self.tmp_files(), [])

    def test_roundtrip_guard_writes_patchable_commented_file(self) -> None:
        mgr = self._manager("patchable")
        data = self._changed(mgr.read("project"))
        res = mgr.write("project", data, roundtrip_guard=True)
        text = self.project_path.read_text(encoding="utf-8")
        self.assertIn("# parallelism cap", text)
        self.assertIn("# per-role model pins", text)
        self.assertEqual(re.findall(r"^([A-Za-z][\w-]*):", text, flags=re.MULTILINE),
                         ["dod-preset", "max-parallel-agents", "model-overrides",
                          "fleet", "admin-ui"])
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(res["backup"], self.backups()[0])
        self.assertEqual(stat.S_IMODE(self.project_path.stat().st_mode), 0o600)

    def test_roundtrip_guard_allows_comment_free_file(self) -> None:
        mgr = self._manager("plain")
        res = mgr.write("project", self._changed(mgr.read("project")), roundtrip_guard=True)
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual(res["backup"], self.backups()[0])
        self.assertEqual(stat.S_IMODE(self.project_path.stat().st_mode), 0o600)
        self.assertEqual(yaml.safe_load(self.project_path.read_text(encoding="utf-8"))
                         ["model-overrides"], {"developer": "powerful"})

    def test_r20_config_manager_backup_mode_0600_under_permissive_umask(self) -> None:
        mgr = self._manager("plain")
        old = os.umask(0o000)
        try:
            res = mgr.write("project", self._changed(mgr.read("project")))
        finally:
            os.umask(old)
        backup = self.project_path.parent / res["backup"]
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)

    def test_r20_backup_written_completely_when_fchmod_fails(self) -> None:
        for exc in (OSError("no fchmod"), AttributeError("no fchmod")):
            with self.subTest(exc=type(exc).__name__):
                mgr = self._manager("plain")
                original = self.project_path.read_bytes()
                with mock.patch.object(os, "fchmod", side_effect=exc):
                    res = mgr.write("project", self._changed(mgr.read("project")))
                backup = self.project_path.parent / res["backup"]
                self.assertEqual(backup.read_bytes(), original)

    def test_default_write_unchanged_for_commented_project(self) -> None:
        # Admin UI default path: a patchable commented file is written as before;
        # a non-patchable one still aborts with YamlRoundTripLoss (asserted below)
        # and only allow_lossy=True opts out.
        mgr = self._manager("patchable")
        mgr.write("project", self._changed(mgr.read("project")))
        text = self.project_path.read_text(encoding="utf-8")
        self.assertIn("# parallelism cap", text)
        self.assertEqual(len(self.backups()), 1)
        # Non-patchable commented file: default path keeps the historic abort,
        # allow_lossy=True remains the opt-out.
        mgr = self._manager("non-patchable")
        data = self._changed(mgr.read("project"))
        with self.assertRaises(YamlRoundTripLoss):
            mgr.write("project", data)
        mgr.write("project", data, allow_lossy=True)
        self.assertEqual(yaml.safe_load(self.project_path.read_text(encoding="utf-8"))
                         ["model-overrides"], {"developer": "powerful"})

    def test_ai_providers_guard_unchanged(self) -> None:
        self.make_root("plain")
        mgr = self.admin.ConfigManager(self.root, "super_admin")
        path = mgr.resolve_path("ai-providers")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# hand-authored\nproviders:\n  claude:\n    enabled: true\n",
                        encoding="utf-8")
        data = {"providers": {"claude": {"enabled": False}}}
        before = path.read_bytes()
        with self.assertRaises(YamlRoundTripLoss):  # guard without the new parameter
            mgr.write("ai-providers", data)
        self.assertEqual(path.read_bytes(), before)
        mgr.write("ai-providers", data, allow_lossy=True)  # opt-out still works
        self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8")), data)

    def test_roundtrip_guard_is_keyword_only(self) -> None:
        mgr = self._manager("plain")
        with self.assertRaises(TypeError):
            mgr.write("project", dict(_PLAIN_DOC), False, True)


if __name__ == "__main__":
    unittest.main()
