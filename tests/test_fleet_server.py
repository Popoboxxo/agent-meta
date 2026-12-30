"""Security tests for the fleet server registry and CLI (``scripts/fleet-server.py``).

Task 26 of ``docs/plans/2026-10-23-fleet-server-f1-plan.md``: token issuance,
rotation, enrollment, file modes, control-character masking and secret-file
hygiene (spec IC-6/IC-8/IC-10, AC-8/9/10/14/25/27/29/49/50).

The module is loaded via :mod:`importlib` because the file name contains a
hyphen, which prevents ``import scripts.fleet_server``; the pattern mirrors
``tests/test_admin_server.py``. ``<repo>/scripts`` is put on ``sys.path``
*before* loading so the module's ``from lib import fleet_protocol`` resolves.

Clock injection: ``Registry(state_dir, audit, clock=...)`` accepts a callable,
so deadlines, grace windows and batching are driven without sleeping.

Deliberate deviation covered here: ``Registry.revoke`` keeps ``token_hash``
(nulls only the pending fields) so a revoked token still resolves to the
tombstone and answers ``403 instance_revoked`` (AC-12) instead of ``401``.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import http.client
import importlib.util
import inspect
import json
import os
import re
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

# --------------------------------------------------------------------------- #
# Module loading                                                              #
# --------------------------------------------------------------------------- #

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_FLEET_SERVER_PATH = _PROJECT_ROOT / "scripts" / "fleet-server.py"
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))


def _load_fleet_server() -> Any:
    """Load ``fleet-server.py`` as the module ``fleet_server``."""
    spec = importlib.util.spec_from_file_location("fleet_server", _FLEET_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fleet_server"] = module
    spec.loader.exec_module(module)
    return module


fleet_server = _load_fleet_server()

# Synthetic base time: 2027-01-01T00:00:00Z. All deadlines are derived from it,
# so no test depends on the wall clock.
BASE_EPOCH: float = datetime.datetime(
    2027, 1, 1, tzinfo=datetime.timezone.utc).timestamp()

TOKEN_LINE_RE = re.compile(r"^amf_[A-Za-z0-9_-]{43}$")
HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
TEMP_NAME_RE = re.compile(r"^\..+\.[0-9a-f]{16}\.tmp$")
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

NAME = "ha-go-gauge"
PREFIX = "hg"
VERSION = "2.0.0-beta.2"

ENROLL_BODY = {"name": NAME, "prefix": PREFIX, "agent_meta_version": VERSION}


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


class Clock:
    """Controllable ``time.time`` replacement for the registry."""

    def __init__(self, value: float = BASE_EPOCH) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def _audit(state_dir: Path) -> Any:
    return fleet_server.AuditLog(state_dir / "audit.log", "server")


def _registry(state_dir: Path, clock: Clock | None = None) -> Any:
    audit = _audit(state_dir)
    if clock is None:
        return fleet_server.Registry(state_dir, audit)
    return fleet_server.Registry(state_dir, audit, clock=clock)


def _parse_iso(value: str) -> datetime.datetime:
    return datetime.datetime.strptime(value, ISO_FORMAT).replace(
        tzinfo=datetime.timezone.utc)


def _saved_registry(state_dir: Path) -> dict:
    return json.loads((state_dir / "registry.json").read_text(encoding="utf-8"))


def _saved_entry(state_dir: Path, instance_id: str) -> dict:
    return _saved_registry(state_dir)["instances"][instance_id]


def _status_payload(*, version: str = VERSION,
                    providers: list[str] | None = None,
                    name: str = NAME) -> dict:
    """Valid ``fleet-status-v1`` payload with realistic provider shapes."""
    return {
        "schema": "fleet-status-v1",
        "name": name,
        "prefix": PREFIX,
        "agent_meta_version": version,
        "last_sync": None,
        "health": {"state": "ok", "reasons": []},
        "providers": ["Claude", "OpenCode", "Gemini"] if providers is None else providers,
        "allow_remote_write": False,
        "heartbeat_interval": 30,
    }


def _seed_instance_with_status(state_dir: Path, **status_kwargs: Any) -> str:
    """Create, enroll and heartbeat one instance, then force-persist it."""
    registry = _registry(state_dir)
    _token, instance_id, _deadline = registry.issue(NAME)
    registry.enroll(instance_id, dict(ENROLL_BODY))
    registry.heartbeat(instance_id, _status_payload(**status_kwargs))
    registry.save(force=True)  # heartbeat writes are batched otherwise
    return instance_id


# --------------------------------------------------------------------------- #
# issue-token (AC-8, IC-6)                                                    #
# --------------------------------------------------------------------------- #


def test_issue_token_writes_only_to_out_mode_0600_and_refuses_existing(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_dir, out = tmp_path / "state", tmp_path / "ha-go-gauge.token"
    argv = ["issue-token", "--name", NAME, "--out", str(out),
            "--state-dir", str(state_dir)]

    assert fleet_server.main(argv) == 0
    issued = capsys.readouterr()

    token = out.read_text(encoding="utf-8").strip()
    assert TOKEN_LINE_RE.match(token), "token file must hold one amf_ token per line"
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert token not in issued.out
    assert token not in issued.err
    assert token not in (state_dir / "registry.json").read_text(encoding="utf-8")
    assert token not in (state_dir / "audit.log").read_text(encoding="utf-8")
    # Nothing else was written next to --out (the state dir is the only other sink).
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ha-go-gauge.token", "state"]

    before = _saved_registry(state_dir)
    assert fleet_server.main(argv) == 1
    refused = capsys.readouterr()
    assert "out_exists" in refused.err
    assert out.read_text(encoding="utf-8").strip() == token, "existing file must stay intact"
    assert set(_saved_registry(state_dir)["instances"]) == set(before["instances"]), \
        "a refused --out must not create a registry entry"


def test_issue_token_registry_has_single_hash_and_24h_deadline(
        tmp_path: Path) -> None:
    state_dir, out = tmp_path / "state", tmp_path / "am-ci.token"
    assert fleet_server.main(["issue-token", "--name", "am-ci", "--out", str(out),
                              "--state-dir", str(state_dir)]) == 0

    payload = _saved_registry(state_dir)
    assert payload["schema"] == "fleet-registry-v1"
    assert len(payload["instances"]) == 1
    instance_id, entry = next(iter(payload["instances"].items()))

    assert re.fullmatch(r"inst_[0-9a-f]{16}", instance_id)
    assert entry["state"] == "issued"
    assert entry["name"] == "am-ci"
    assert entry["pending_token_hash"] is None
    assert entry["pending_until"] is None
    assert HASH_RE.match(entry["token_hash"]), "registry must hold sha256:<64 hex>"

    token = out.read_text(encoding="utf-8").strip()
    assert entry["token_hash"] == fleet_server.hash_token(token)
    hashes = [value for value in payload["instances"][instance_id].values()
              if isinstance(value, str) and value.startswith("sha256:")]
    assert hashes == [entry["token_hash"]], "exactly one token hash per instance"

    issued_at, deadline = _parse_iso(entry["issued_at"]), _parse_iso(entry["enroll_deadline"])
    assert deadline == issued_at + datetime.timedelta(hours=24)


# --------------------------------------------------------------------------- #
# Registry file modes (AC-25, IC-8)                                           #
# --------------------------------------------------------------------------- #


def test_registry_mode_0600_dir_0700_no_plaintext_token(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    registry = _registry(state_dir)
    token, instance_id, _deadline = registry.issue(NAME)

    assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700
    registry_path = state_dir / "registry.json"
    assert stat.S_IMODE(registry_path.stat().st_mode) == 0o600

    text = registry_path.read_text(encoding="utf-8")
    assert token not in text
    assert fleet_server.hash_token(token) in text
    assert instance_id in text
    # Atomic replace: no temp sibling survives a successful write.
    assert [p.name for p in state_dir.iterdir() if p.name.endswith(".tmp")] == []


# --------------------------------------------------------------------------- #
# Enrollment (AC-9, AC-10, IC-10)                                             #
# --------------------------------------------------------------------------- #


def test_enroll_idempotent_same_instance_id(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    clock = Clock()
    registry = _registry(state_dir, clock)
    _token, instance_id, _deadline = registry.issue(NAME)

    first = registry.enroll(instance_id, dict(ENROLL_BODY))
    assert first["instance_id"] == instance_id
    assert first["protocol"] == "v1"
    assert first["heartbeat_interval"] == fleet_server.DEFAULT_HEARTBEAT_INTERVAL
    enrolled_at = _saved_entry(state_dir, instance_id)["enrolled_at"]

    clock.advance(3600)
    second = registry.enroll(instance_id, {"name": "renamed-by-instance", "prefix": "hg2",
                                          "agent_meta_version": "2.0.1"})
    assert second["instance_id"] == instance_id, "re-enroll must keep the instance_id"

    saved = _saved_entry(state_dir, instance_id)
    assert saved["state"] == "active"
    assert saved["name"] == NAME, "the registry name stays server-authoritative"
    assert saved["enrolled_at"] == enrolled_at, "re-enroll must not restamp enrolled_at"
    assert len(_saved_registry(state_dir)["instances"]) == 1


def test_enroll_after_deadline_expired(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    clock = Clock()
    registry = _registry(state_dir, clock)
    token, instance_id, deadline = registry.issue(NAME, enroll_hours=24)
    assert _parse_iso(deadline) == _parse_iso(
        _saved_entry(state_dir, instance_id)["enroll_deadline"])

    clock.advance(24 * 3600 + 1)
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        registry.enroll(instance_id, dict(ENROLL_BODY))
    assert excinfo.value.code == "enroll_expired"

    saved = _saved_entry(state_dir, instance_id)
    assert saved["state"] == "expired"
    # Tombstone keeps the hash (deviation: no null token_hash) so a later request
    # can be answered with 403 instead of 401.
    assert saved["token_hash"] == fleet_server.hash_token(token)


# --------------------------------------------------------------------------- #
# Rotation (AC-14, IC-10)                                                     #
# --------------------------------------------------------------------------- #


def test_rotation_old_and_new_valid_until_first_use(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    clock = Clock()
    registry = _registry(state_dir, clock)
    token, instance_id, _deadline = registry.issue(NAME)
    registry.enroll(instance_id, dict(ENROLL_BODY))

    successor = registry.rotate(instance_id, grace_hours=24)
    assert successor != token
    assert TOKEN_LINE_RE.match(successor)

    # During the grace window both tokens resolve to the same instance.
    assert registry.authenticate(token)[0] == instance_id
    assert registry.authenticate(successor)[0] == instance_id

    # First use of the successor promotes it and drops the old hash.
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        registry.authenticate(token)
    assert excinfo.value.code == "invalid_token"
    assert registry.authenticate(successor)[0] == instance_id

    saved = _saved_entry(state_dir, instance_id)
    assert saved["token_hash"] == fleet_server.hash_token(successor)
    assert saved["pending_token_hash"] is None
    assert saved["pending_until"] is None
    assert saved["name"] == NAME


def test_rotation_grace_expiry_and_immediate(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    clock = Clock()
    registry = _registry(state_dir, clock)

    token, instance_id, _deadline = registry.issue(NAME)
    registry.enroll(instance_id, dict(ENROLL_BODY))
    successor = registry.rotate(instance_id, grace_hours=2)

    clock.advance(2 * 3600 + 1)
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        registry.authenticate(token)  # triggers the grace expiry transition
    assert excinfo.value.code == "invalid_token"
    assert registry.authenticate(successor)[0] == instance_id
    saved = _saved_entry(state_dir, instance_id)
    assert saved["token_hash"] == fleet_server.hash_token(successor)
    assert saved["pending_token_hash"] is None

    # --immediate replaces the hash without a grace window, same instance id.
    old_token, second_id, _deadline = registry.issue("am-ci")
    registry.enroll(second_id, {"name": "am-ci", "prefix": "am",
                                "agent_meta_version": VERSION})
    replacement = registry.rotate(second_id, immediate=True)
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        registry.authenticate(old_token)
    assert excinfo.value.code == "invalid_token"
    assert registry.authenticate(replacement)[0] == second_id
    assert replacement != old_token
    assert _saved_entry(state_dir, second_id)["pending_token_hash"] is None


# --------------------------------------------------------------------------- #
# State directory contents (AC-27, IC-6, IC-8)                                #
# --------------------------------------------------------------------------- #


def test_state_dir_contains_all_server_files(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_dir, out = tmp_path / "state", tmp_path / "am-ci.token"
    assert fleet_server.main(["issue-token", "--name", "am-ci", "--out", str(out),
                              "--state-dir", str(state_dir)]) == 0
    admin_token = fleet_server.ensure_admin_token(state_dir)
    announcement = capsys.readouterr()

    assert TOKEN_LINE_RE.match(admin_token)
    assert admin_token not in announcement.out, "only the path is announced, never the token"
    assert admin_token not in announcement.err

    expected = {"registry.json", "audit.log", "admin.token"}
    assert expected <= {p.name for p in state_dir.iterdir()}
    # Files that must never carry the admin token in clear text (AC-27, IC-8).
    token_free = {"registry.json", "audit.log"}
    for name in sorted(expected):
        path = state_dir / name
        assert path.is_file(), f"{name} must live under --state-dir"
        assert path.parent == state_dir
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        if name in token_free:
            assert admin_token not in path.read_text(encoding="utf-8")
    # ``admin.token`` is the one file that holds the token by definition: it is
    # read as a secret, so only its 0600 mode (asserted above) is under test.
    stored = (state_dir / "admin.token").read_text(encoding="utf-8").strip()
    assert stored == admin_token

    # serve.pid is the fourth server file and is addressed relative to --state-dir.
    assert fleet_server.SERVE_PID_FILE == "serve.pid"
    source = inspect.getsource(fleet_server.cmd_serve)
    assert "pid_file = state_dir / SERVE_PID_FILE" in source
    # The state dir is the only sink next to the token file.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["am-ci.token", "state"]


def test_admin_token_ignores_environment(
        tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A legacy env token is never read: the 0600 state file is authoritative."""
    monkeypatch.setenv("AGENT_META_FLEET_ADMIN_TOKEN",
                       "from-env-EXAMPLE_NOT_A_TOKEN")
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)

    token = fleet_server.ensure_admin_token(state_dir)

    assert token != "from-env-EXAMPLE_NOT_A_TOKEN"
    assert (state_dir / "admin.token").read_text(encoding="utf-8").strip() == token
    assert token not in capsys.readouterr().out


def test_admin_token_file_argument_wins(tmp_path: Path) -> None:
    """``--admin-token-file`` (0600) supplies the token; no state file is created."""
    state_dir, supplied = tmp_path / "state", tmp_path / "operator.token"
    fleet_server.ensure_state_dir(state_dir)
    supplied.write_text("  supplied-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    supplied.chmod(0o600)

    assert fleet_server.ensure_admin_token(state_dir, supplied) == (
        "supplied-EXAMPLE_NOT_A_TOKEN"
    )
    assert not (state_dir / "admin.token").exists()


@pytest.mark.parametrize("payload", [None, "\n", "   \n"])
def test_admin_token_file_argument_never_falls_back(tmp_path: Path,
                                                    payload: str | None) -> None:
    """An explicit ``--admin-token-file`` is authoritative: missing/empty fails closed.

    Without this, a typo in the operator's path was masked by the generated
    ``<state-dir>/admin.token``: the server came up with a token the operator
    never learned, and the failure stayed invisible.
    """
    state_dir, supplied = tmp_path / "state", tmp_path / "operator.token"
    fleet_server.ensure_state_dir(state_dir)
    state_token = state_dir / "admin.token"
    state_token.write_text("state-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    state_token.chmod(0o600)
    if payload is not None:
        supplied.write_text(payload, encoding="utf-8")
        supplied.chmod(0o600)

    with pytest.raises(fleet_server.RegistryError) as excinfo:
        fleet_server.ensure_admin_token(state_dir, supplied)

    assert excinfo.value.code == "admin_token_file_unusable"
    # No fallback, no generation: the state token is neither used nor replaced.
    assert state_token.read_text(encoding="utf-8").strip() == "state-EXAMPLE_NOT_A_TOKEN"


def test_stored_own_pid_is_stale_but_another_live_pid_blocks(tmp_path: Path) -> None:
    """A restarted container reuses its pid; only a different live process owns the lock."""
    pid_file = tmp_path / fleet_server.SERVE_PID_FILE
    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
    fleet_server.ensure_no_serve_running(tmp_path)

    pid_file.write_text(f"{os.getppid()}\n", encoding="utf-8")
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        fleet_server.ensure_no_serve_running(tmp_path)
    assert excinfo.value.code == "serve_running"


def test_held_state_lock_blocks_even_with_own_pid(tmp_path: Path) -> None:
    """A server in another PID namespace is seen through the flock, not the pid."""
    state_dir = tmp_path / "state"
    holder = fleet_server.ensure_no_serve_running(state_dir)
    (state_dir / fleet_server.SERVE_PID_FILE).write_text(f"{os.getpid()}\n",
                                                        encoding="utf-8")

    with pytest.raises(fleet_server.RegistryError) as excinfo:
        fleet_server.ensure_no_serve_running(state_dir)
    assert excinfo.value.code == "serve_running"
    assert fleet_server.main(["revoke", "--instance", "x",
                              "--state-dir", str(state_dir)]) == 1

    holder.close()
    fleet_server.ensure_no_serve_running(state_dir).close()


def test_sigterm_shuts_serve_down_cleanly(tmp_path: Path) -> None:
    """SIGTERM runs the same shutdown as SIGINT: exit 0 and no ``serve.pid`` left."""
    state_dir = tmp_path / "state"
    proc = subprocess.Popen(
        [sys.executable, "-u", str(_FLEET_SERVER_PATH), "serve", "--port", "0",
         "--state-dir", str(state_dir)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    watchdog = threading.Timer(30, proc.kill)  # bounds the blocking read below
    watchdog.start()
    try:
        assert proc.stdout is not None
        assert any("listening on" in line for line in iter(proc.stdout.readline, ""))
        assert (state_dir / fleet_server.SERVE_PID_FILE).is_file()
        proc.terminate()
        assert proc.wait(timeout=20) == 0
        assert not (state_dir / fleet_server.SERVE_PID_FILE).exists()
    finally:
        watchdog.cancel()
        proc.kill()
        proc.wait()


def test_serve_exits_one_without_a_usable_admin_token_file(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """``serve --admin-token-file`` on a missing file ends with Exit 1 and no token."""
    state_dir, supplied = tmp_path / "state", tmp_path / "absent.token"

    code = fleet_server.main(["serve", "--state-dir", str(state_dir), "--port", "0",
                              "--admin-token-file", str(supplied)])

    assert code == 1
    stderr = capsys.readouterr().err
    assert "admin_token_file_unusable" in stderr
    assert str(supplied) in stderr
    assert not (state_dir / "admin.token").exists()


# --------------------------------------------------------------------------- #
# CLI surface (AC-29, IC-6)                                                   #
# --------------------------------------------------------------------------- #


def test_no_cli_flag_accepts_token_value(tmp_path: Path) -> None:
    parser = fleet_server.build_parser()
    subparsers = [action for action in parser._actions
                  if isinstance(action, argparse._SubParsersAction)]
    assert len(subparsers) == 1
    subcommands = subparsers[0].choices
    assert set(subcommands) == {"serve", "issue-token", "rotate-token", "revoke", "list"}

    path_flags = {"--admin-token-file", "--write-token-file"}
    for name, subparser in subcommands.items():
        for action in subparser._actions:
            for flag in action.option_strings:
                if "token" in flag:
                    assert flag in path_flags, f"{name} {flag} must not take a token value"
            assert "token" not in action.dest or action.dest in {
                "admin_token_file", "write_token_file"}

    out = tmp_path / "am-ci.token"
    with pytest.raises(SystemExit) as excinfo:
        fleet_server.main(["issue-token", "--name", "am-ci", "--out", str(out),
                           "--token", "amf_not_a_real_secret"])
    assert excinfo.value.code == 2, "argparse must reject an unknown token flag"
    assert not out.exists()

    for name in sorted(subcommands):
        with pytest.raises(SystemExit) as excinfo:
            fleet_server.main([name, "--token", "amf_not_a_real_secret"])
        assert excinfo.value.code == 2


# --------------------------------------------------------------------------- #
# Control-character masking (AC-50, IC-6)                                     #
# --------------------------------------------------------------------------- #


def test_list_masks_control_characters(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_dir = tmp_path / "state"
    escape = "\x1b[31m"
    _seed_instance_with_status(
        state_dir,
        version="2.0.0" + escape,
        providers=["Claude" + escape + "0m", "OpenCode"])

    assert fleet_server.mask_control(escape) == "\\x1b[31m"
    assert fleet_server.main(["list", "--state-dir", str(state_dir)]) == 0
    output = capsys.readouterr().out

    assert "\x1b" not in output, "an ESC byte must never reach the terminal"
    assert "\\x1b[31m" in output
    assert "\\x1b[31m0m" in output
    assert NAME in output


def test_list_json_is_ascii(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_dir = tmp_path / "state"
    escape = "\x1b[31m"
    version = "2.0.0-\u00fcn\u00ef\u00e7ode" + escape
    _seed_instance_with_status(state_dir, version=version,
                               providers=["Claude" + escape + "0m"])

    assert fleet_server.main(["list", "--json", "--state-dir", str(state_dir)]) == 0
    output = capsys.readouterr().out

    output.encode("ascii")  # raises UnicodeEncodeError if anything non-ASCII slipped out
    assert "\x1b" not in output
    assert "\\u00fc" in output, "json.dumps(ensure_ascii=True) must escape non-ASCII"

    payload = json.loads(output)
    assert payload["schema"] == "fleet-instances-v1"
    row = payload["instances"][0]
    assert row["name"] == NAME
    assert row["status"]["agent_meta_version"] == version.replace(escape, "\\x1b[31m")
    assert row["status"]["providers"][0] == "Claude\\x1b[31m0m"


# --------------------------------------------------------------------------- #
# Stale temp files (AC-49, IC-8)                                              #
# --------------------------------------------------------------------------- #


def test_stale_temp_file_does_not_block_write(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    state_dir.mkdir(mode=0o700)
    os.chmod(state_dir, 0o700)  # umask-independent 0700, required by ensure_state_dir

    stale = [state_dir / ".registry.json.0a1b2c3d4e5f6071.tmp",
             state_dir / ".audit.log.11223344aabbccdd.tmp"]
    unrelated = state_dir / ".registry.json.notatemp.tmp"
    for path in [*stale, unrelated]:
        assert TEMP_NAME_RE.match(path.name) or path is unrelated
        with os.fdopen(fleet_server.create_private_file(path), "w", encoding="utf-8") as handle:
            handle.write("stale leftovers from a crashed run\n")
    assert stat.S_IMODE(stale[0].stat().st_mode) == 0o600

    registry = _registry(state_dir)  # start-up cleanup runs in the constructor
    for path in stale:
        assert not path.exists(), f"{path.name} must be removed at start-up"
    assert unrelated.exists(), "only exact .<name>.<16 hex>.tmp matches may be deleted"

    _token, instance_id, _deadline = registry.issue(NAME)
    assert instance_id in _saved_registry(state_dir)["instances"]
    registry.enroll(instance_id, dict(ENROLL_BODY))
    assert _saved_entry(state_dir, instance_id)["state"] == "active"

    # Fresh temp names are unique, so a leftover can never collide with the next write.
    names = {fleet_server.private_temp_path(state_dir / "registry.json").name
             for _ in range(4)}
    assert len(names) == 4
    assert all(TEMP_NAME_RE.match(name) for name in names)
    assert not [p for p in state_dir.iterdir() if p.name.endswith(".tmp")
                and p != unrelated]


# --------------------------------------------------------------------------- #
# Task 27: HTTP transport, TLS, limits, dashboard (IC-7/IC-11/IC-12/IC-13)     #
# --------------------------------------------------------------------------- #
#
# Every server binds 127.0.0.1:0 and is shut down in a ``finally``. Long
# durations (60 s queue/delivery TTL, 330 s accepted TTL) run on the injected
# ``Clock``; only the slowloris/deadline tests wait for the real 10 s bound.

SERVER_UI = _PROJECT_ROOT / "docs" / "ui" / "fleet-ui.html"
LOOPBACK = "127.0.0.1"


def _iso(epoch: float) -> str:
    """Render a POSIX timestamp the way the registry stores it."""
    return datetime.datetime.fromtimestamp(
        epoch, datetime.timezone.utc).strftime(ISO_FORMAT)


def _tls_cert(tmp_path: Path) -> tuple[Path, Path]:
    """Generate a throwaway self-signed cert/key pair, never committed."""
    binary = shutil.which("openssl")
    if binary is None:
        pytest.skip("openssl is not installed; a TLS fixture cannot be generated")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        [binary, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
         "-keyout", str(key), "-out", str(cert), "-days", "1",
         "-subj", "/CN=localhost"],
        check=True, capture_output=True, timeout=120)
    assert cert.is_file() and key.is_file()
    return cert, key


def _client_tls_context() -> ssl.SSLContext:
    """Accept the self-signed test certificate; pinning is a client concern."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


@contextlib.contextmanager
def _running_server(tmp_path: Path, *, registry: Any = None,
                    admin_token: str | None = None,
                    cert_pair: tuple[Path, Path] | None = None,
                    oidc_validator: Any = None,
                    agent_meta_root: Path | None = None,
                    project_config_path: Path | None = None) -> Any:
    """Start a ``FleetHTTPServer`` on an ephemeral loopback port."""
    if registry is None:
        registry = _registry(tmp_path / "state")
    ssl_context = None
    if cert_pair is not None:
        ssl_context = fleet_server.build_ssl_context(*cert_pair)
    token = admin_token or fleet_server.new_token()
    server = fleet_server.FleetHTTPServer(
        (LOOPBACK, 0), fleet_server.FleetHandler, registry=registry,
        broker=fleet_server.CommandBroker(registry.audit), admin_token=token,
        ui_path=SERVER_UI, ssl_context=ssl_context,
        oidc_validator=oidc_validator,
        agent_meta_root=agent_meta_root, project_config_path=project_config_path)
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield server, token
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _http(server: Any, method: str, path: str, *, token: str | None = None,
          body: Any = None, headers: dict[str, str] | None = None,
          timeout: float = 6.0, tls: bool = False) -> tuple[int, dict, bytes]:
    """Send one request and return ``(status, lowercase headers, raw body)``."""
    port = server.server_address[1]
    if tls:
        connection: Any = http.client.HTTPSConnection(
            LOOPBACK, port, timeout=timeout, context=_client_tls_context())
    else:
        connection = http.client.HTTPConnection(LOOPBACK, port, timeout=timeout)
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


def _raw_exchange(server: Any, request_bytes: bytes, *,
                  timeout: float = 5.0) -> bytes:
    """Send raw bytes and read until the server closes the connection."""
    with socket.create_connection((LOOPBACK, server.server_address[1]),
                                  timeout=timeout) as sock:
        sock.sendall(request_bytes)
        sock.settimeout(timeout)
        chunks = []
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks)


def _error_code(raw: bytes) -> str:
    """Extract ``error.code`` from a JSON error body."""
    return json.loads(raw.decode("utf-8"))["error"]["code"]


def _acquire_all_slots(semaphore: Any, total: int, *,
                       timeout: float = 10.0) -> int:
    """Acquire up to ``total`` slots, retrying while handler threads release.

    A slot is released in the server's request thread, i.e. a few milliseconds
    *after* the client has read the response and closed its socket. Acquiring
    once therefore races with a preceding request and can observe one slot
    short. Retrying until the full set is free makes the count deterministic;
    whatever is still unavailable after ``timeout`` is returned, so the caller's
    assertion reports the real number instead of a timing artefact.
    """
    deadline = time.monotonic() + timeout
    while True:
        held = 0
        while held < total and semaphore.acquire(blocking=False):
            held += 1
        if held == total or time.monotonic() >= deadline:
            return held
        for _ in range(held):
            semaphore.release()
        time.sleep(0.01)


def _enrolled_registry(state_dir: Path, clock: Clock | None = None) -> Any:
    """Registry holding one active instance; returns the registry."""
    registry = _registry(state_dir, clock)
    token, instance_id, _deadline = registry.issue(NAME)
    registry.enroll(instance_id, dict(ENROLL_BODY))
    registry.token, registry.instance_id = token, instance_id  # test accessors
    return registry


# --------------------------------------------------------------------------- #
# Fail closed: non-loopback bind without TLS (AC-5, IC-6/IC-12)                #
# --------------------------------------------------------------------------- #


def test_serve_non_loopback_without_tls_exits_2_before_bind(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    state_dir = tmp_path / "state"
    assert fleet_server.main(["serve", "--host", "0.0.0.0", "--port", "0",
                              "--state-dir", str(state_dir)]) == 2
    assert "refusing to bind" in capsys.readouterr().err
    assert not state_dir.exists(), "the refusal must precede any state/bind work"

    # A lone --tls-cert is not enough: the pair is required (fail closed).
    assert fleet_server.main(["serve", "--host", "0.0.0.0", "--port", "0",
                              "--tls-cert", str(tmp_path / "cert.pem"),
                              "--state-dir", str(state_dir)]) == 2
    assert not state_dir.exists()

    # Loopback stays allowed without TLS (local test / reverse proxy).
    assert fleet_server.fleet_protocol.is_loopback("0.0.0.0") is False
    assert fleet_server.fleet_protocol.is_loopback("127.0.0.1") is True


# --------------------------------------------------------------------------- #
# TLS floor (AC-6, IC-12)                                                      #
# --------------------------------------------------------------------------- #


def test_tls_min_version_1_2(tmp_path: Path) -> None:
    cert, key = _tls_cert(tmp_path)
    context = fleet_server.build_ssl_context(cert, key)
    assert isinstance(context, ssl.SSLContext)
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2

    with pytest.raises(fleet_server.SecurityRefusal):
        fleet_server.build_ssl_context(tmp_path / "missing.pem",
                                       tmp_path / "missing.key")

    with _running_server(tmp_path, cert_pair=(cert, key)) as (server, _token):
        status, _headers, raw = _http(server, "GET", "/healthz", tls=True)
        assert status == 200
        assert json.loads(raw) == {"status": "ok"}

        legacy = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        legacy.check_hostname = False
        legacy.verify_mode = ssl.CERT_NONE
        legacy.maximum_version = ssl.TLSVersion.TLSv1_1
        with socket.create_connection(
                (LOOPBACK, server.server_address[1]), timeout=5) as raw_sock:
            # Local OpenSSL may reject TLS<1.2 before the handshake starts; either
            # way the connection must never complete.
            with pytest.raises((ssl.SSLError, ConnectionResetError, ValueError)):
                legacy.wrap_socket(raw_sock)


# --------------------------------------------------------------------------- #
# Slowloris: silent client cannot block accept() and is dropped (AC-17, IC-11) #
# --------------------------------------------------------------------------- #


def test_silent_client_does_not_block_and_is_dropped_within_10s(
        tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, _token):
        silent = socket.create_connection((LOOPBACK, server.server_address[1]),
                                         timeout=15)
        try:
            started = time.monotonic()
            status, _headers, _raw = _http(server, "GET", "/healthz", timeout=3)
            assert status == 200, "a silent client must not block the main thread"
            assert time.monotonic() - started < 3

            silent.settimeout(13)
            try:
                data = silent.recv(16)
            except ConnectionResetError:
                data = b""
            elapsed = time.monotonic() - started
            assert data == b"", "the server closes a silent connection without a reply"
            assert elapsed <= 12, f"silent client still open after {elapsed:.1f}s"
        finally:
            silent.close()


# --------------------------------------------------------------------------- #
# Authentication surface (AC-11, AC-13, IC-7)                                  #
# --------------------------------------------------------------------------- #


def test_invalid_token_401_with_www_authenticate(tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, _admin_token):
        for token in (None, "", "amf_" + "A" * 43):
            status, headers, raw = _http(server, "GET", "/api/instances",
                                         token=token)
            assert status == 401
            assert headers.get("www-authenticate") == "Bearer"
            assert _error_code(raw) == "invalid_token"
            if token:
                assert token not in raw.decode("utf-8")

        for path in ("/v1/poll", "/v1/enroll", "/v1/heartbeat"):
            status, headers, raw = _http(server, "GET", path, token="amf_bogus")
            assert status == 401, path
            assert headers.get("www-authenticate") == "Bearer"


def test_admin_token_on_v1_and_instance_token_on_api_rejected(
        tmp_path: Path) -> None:
    registry = _enrolled_registry(tmp_path / "state")
    instance_token, instance_id = registry.token, registry.instance_id
    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        assert admin_token != instance_token

        status, headers, raw = _http(server, "GET", "/v1/poll?wait=0",
                                     token=admin_token)
        assert status == 401, "the fleet admin token must not open /v1/*"
        assert _error_code(raw) == "invalid_token"
        assert headers.get("www-authenticate") == "Bearer"

        status, _headers, raw = _http(server, "GET", "/api/instances",
                                      token=instance_token)
        assert status == 401, "an instance token must not open /api/*"
        assert _error_code(raw) == "invalid_token"

        # Control: each token works on its own surface.
        assert _http(server, "GET", "/api/instances", token=admin_token)[0] == 200
        assert _http(server, "GET", "/v1/poll?wait=0",
                     token=instance_token)[0] == 204


def test_root_is_public_with_csp_nosniff_referrer_headers(
        tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, _admin_token):
        status, headers, raw = _http(server, "GET", "/")
        assert status == 200
        assert headers["content-type"] == "text/html; charset=utf-8"
        assert headers["content-security-policy"] == fleet_server.CSP
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["cache-control"] == "no-store"
        assert raw == SERVER_UI.read_bytes()
        for directive in ("default-src 'none'", "frame-ancestors 'none'",
                          "connect-src 'self'"):
            assert directive in headers["content-security-policy"]


def test_revoked_instance_gets_403(tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    registry = _enrolled_registry(state_dir)
    token, instance_id = registry.token, registry.instance_id

    with _running_server(tmp_path, registry=registry) as (server, _admin):
        assert _http(server, "GET", "/v1/poll?wait=0", token=token)[0] == 204

        registry.revoke(instance_id, "server")

        status, _headers, raw = _http(server, "GET", "/v1/poll?wait=0",
                                      token=token)
        assert status == 403, "a revoked token must answer 403, not 401 (AC-12)"
        assert _error_code(raw) == "instance_revoked"

        status, _headers, raw = _http(
            server, "POST", "/v1/heartbeat", token=token,
            body=_status_payload())
        assert status == 403
        assert _error_code(raw) == "instance_revoked"

    # Deviation honoured: the tombstone keeps the hash so the 403 stays derivable.
    saved = _saved_entry(state_dir, instance_id)
    assert saved["state"] == "revoked"
    assert saved["token_hash"] == fleet_server.hash_token(token)


# --------------------------------------------------------------------------- #
# Liveness thresholds (AC-18, IC-11)                                           #
# --------------------------------------------------------------------------- #


def test_liveness_thresholds_online_stale_offline_never(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    assert fleet_server.LIVENESS_ONLINE_FACTOR == 2.5
    assert fleet_server.LIVENESS_STALE_FACTOR == 10.0

    assert registry.liveness({"last_heartbeat": None}, BASE_EPOCH) == "never"
    assert registry.liveness({}, BASE_EPOCH) == "never"

    entry = {"last_heartbeat": _iso(BASE_EPOCH), "heartbeat_interval": 30}
    cases = ((0.0, "online"), (75.0, "online"), (75.5, "stale"),
             (300.0, "stale"), (300.5, "offline"), (10 ** 6, "offline"))
    for age, expected in cases:
        assert registry.liveness(entry, BASE_EPOCH + age) == expected, age

    # The thresholds scale with the reported heartbeat interval.
    fast = {"last_heartbeat": _iso(BASE_EPOCH), "heartbeat_interval": 10}
    for age, expected in ((25.0, "online"), (25.5, "stale"),
                          (100.0, "stale"), (100.5, "offline")):
        assert registry.liveness(fast, BASE_EPOCH + age) == expected, age

    # End to end through the dashboard view (server receive time only).
    clock = Clock()
    live = _registry(tmp_path / "live", clock)
    _token, instance_id, _deadline = live.issue(NAME)
    live.enroll(instance_id, dict(ENROLL_BODY))
    live.heartbeat(instance_id, _status_payload())
    row = live.instances_view()["instances"][0]
    assert (row["liveness"], row["last_heartbeat"]) == ("online", _iso(BASE_EPOCH))
    clock.advance(76)
    assert live.instances_view()["instances"][0]["liveness"] == "stale"
    clock.advance(226)  # 302 s after the heartbeat
    assert live.instances_view()["instances"][0]["liveness"] == "offline"


# --------------------------------------------------------------------------- #
# Connection limit and reserved slots (AC-21, AC-23, IC-11)                    #
# --------------------------------------------------------------------------- #


def test_connection_limit_288_plain_http_503_and_tls_close_without_bytes(
        tmp_path: Path) -> None:
    cert, key = _tls_cert(tmp_path)  # skips early when openssl is missing
    assert fleet_server.MAX_INSTANCES + fleet_server.RESERVED_SLOTS == 288

    with _running_server(tmp_path) as (server, _admin_token):
        held = 0
        try:
            for _ in range(288):
                assert server.connection_slots.acquire(blocking=False), held
                held += 1
            reply = _raw_exchange(server, b"GET /healthz HTTP/1.0\r\n\r\n",
                                  timeout=3)
            assert reply.startswith(b"HTTP/1.0 503"), reply[:60]
            assert b'"busy"' in reply
        finally:
            for _ in range(held):
                server.connection_slots.release()
        assert _http(server, "GET", "/healthz")[0] == 200, "slots must come back"

    tls_registry = _registry(tmp_path / "tls-state")
    with _running_server(tmp_path, registry=tls_registry,
                         cert_pair=(cert, key)) as (server, _admin_token):
        held = 0
        try:
            for _ in range(288):
                assert server.connection_slots.acquire(blocking=False), held
                held += 1
            with socket.create_connection(
                    (LOOPBACK, server.server_address[1]), timeout=5) as sock:
                sock.settimeout(5)
                try:
                    received = sock.recv(16)
                except ConnectionResetError:
                    received = b""
            assert received == b"", "over the limit TLS closes without any bytes"
        finally:
            for _ in range(held):
                server.connection_slots.release()


def test_reserved_slots_keep_api_available_with_256_polls(
        tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, admin_token):
        drained = 0
        try:
            for _ in range(fleet_server.MAX_INSTANCES):
                assert server.poll_slots.acquire(blocking=False), drained
                drained += 1
            # A new poll without a free poll slot is refused from the worker.
            assert server.begin_poll("inst_00000000000000ff") is None
            # 32 connection slots stay reserved for /api/*, heartbeat and ack.
            status, _headers, raw = _http(server, "GET", "/api/instances",
                                          token=admin_token)
            assert status == 200
            assert json.loads(raw)["schema"] == "fleet-instances-v1"
        finally:
            for _ in range(drained):
                server.poll_slots.release()

        held = 0
        try:
            # Slots are released in the handler thread, a moment after the
            # client read the response, so wait for the full set instead of
            # racing the request above.
            total = fleet_server.MAX_INSTANCES + fleet_server.RESERVED_SLOTS
            held = _acquire_all_slots(server.connection_slots, total)
            assert held == total == 288, (
                f"only {held} of {total} connection slots are free; "
                "a connection slot was never released")
            assert server.connection_slots.acquire(blocking=False) is False
        finally:
            for _ in range(held):
                server.connection_slots.release()


# --------------------------------------------------------------------------- #
# Long-poll (AC-22, IC-11)                                                     #
# --------------------------------------------------------------------------- #


def test_poll_returns_204_after_wait(tmp_path: Path) -> None:
    registry = _enrolled_registry(tmp_path / "state")
    token, instance_id = registry.token, registry.instance_id

    assert fleet_server.POLL_MAX_WAIT == 25.0
    assert fleet_server._poll_wait("99") == 25.0
    assert fleet_server._poll_wait("2.5") == 2.5
    assert fleet_server._poll_wait("nonsense") == 25.0
    assert fleet_server._poll_wait("-5") == 0.0

    with _running_server(tmp_path, registry=registry) as (server, _admin):
        started = time.monotonic()
        status, _headers, raw = _http(server, "GET", "/v1/poll?wait=1",
                                      token=token, timeout=10)
        elapsed = time.monotonic() - started
        assert status == 204 and raw == b""
        assert 0.9 <= elapsed <= 5, f"wait=1 returned after {elapsed:.2f}s"

        command = server.broker.enqueue(instance_id, "get-logs",
                                        {"source": "sync", "lines": 10})
        status, _headers, raw = _http(server, "GET", "/v1/poll?wait=0",
                                      token=token)
        assert status == 200
        commands = json.loads(raw)["commands"]
        assert [item["command_id"] for item in commands] == [command["command_id"]]
        assert commands[0]["type"] == "get-logs"
        assert commands[0]["expires_at"]


def test_second_poll_takes_over_slot_without_busy(tmp_path: Path) -> None:
    registry = _enrolled_registry(tmp_path / "state")
    token, instance_id = registry.token, registry.instance_id

    with _running_server(tmp_path, registry=registry) as (server, _admin):
        first: dict[str, int] = {}

        def poll() -> None:
            first["status"] = _http(server, "GET", "/v1/poll?wait=25",
                                    token=token, timeout=30)[0]

        worker = threading.Thread(target=poll, daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 3
            while not server._polls and time.monotonic() < deadline:
                time.sleep(0.02)
            assert instance_id in server._polls, "the first poll holds the slot"

            started = time.monotonic()
            status, _headers, _raw = _http(server, "GET", "/v1/poll?wait=0",
                                           token=token, timeout=10)
            assert status == 204, "a replacement poll ends the old one with 204"
            assert time.monotonic() - started < 3, "no 503 busy for the same instance"
        finally:
            worker.join(timeout=10)
        assert not worker.is_alive()
        assert first["status"] == 204
        assert server._polls == {}
        assert server.poll_slots.acquire(blocking=False) is True, "no slot leak"
        server.poll_slots.release()
        assert _http(server, "GET", "/v1/poll?wait=0", token=token)[0] == 204


# --------------------------------------------------------------------------- #
# Command queue and TTLs (AC-24, AC-28, IC-11)                                 #
# --------------------------------------------------------------------------- #


def test_queue_full_503_on_17th_command(tmp_path: Path) -> None:
    instance_id = "inst_00000000000000a1"
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)  # audit parent must exist
    broker = fleet_server.CommandBroker(fleet_server.AuditLog(
        state_dir / "audit.log", "server"), clock=Clock())

    assert fleet_server.QUEUE_LIMIT == 16
    assert fleet_server.ERROR_STATUS["queue_full"] == 503
    for index in range(fleet_server.QUEUE_LIMIT):
        broker.enqueue(instance_id, "get-logs", {"source": "sync",
                                                 "lines": index + 1})
    with pytest.raises(fleet_server.RegistryError) as excinfo:
        broker.enqueue(instance_id, "get-logs", {"source": "sync", "lines": 1})
    assert excinfo.value.code == "queue_full"

    # A delivery frees capacity again (at most four commands per poll).
    assert len(broker.next_for(instance_id, 0)) == fleet_server.POLL_BATCH == 4
    broker.enqueue(instance_id, "get-config", {"key": "project"})


def test_queued_and_delivered_commands_expire_after_60s(tmp_path: Path) -> None:
    instance_id = "inst_00000000000000a2"
    clock = Clock()
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)
    broker = fleet_server.CommandBroker(
        fleet_server.AuditLog(state_dir / "audit.log", "server"), clock=clock)

    assert fleet_server.QUEUE_TTL == 60.0
    assert fleet_server.DELIVERED_TTL == 60.0

    queued = broker.enqueue(instance_id, "get-logs",
                            {"source": "sync", "lines": 5})
    assert broker.state(queued["command_id"])["state"] == "queued"
    clock.advance(fleet_server.QUEUE_TTL + 1)
    assert broker.state(queued["command_id"])["state"] == "expired"

    delivered = broker.enqueue(instance_id, "get-logs",
                               {"source": "sync", "lines": 5})
    wire = broker.next_for(instance_id, 0)
    assert [item["command_id"] for item in wire] == [delivered["command_id"]]
    assert broker.state(delivered["command_id"])["state"] == "delivered"
    clock.advance(fleet_server.DELIVERED_TTL + 1)
    assert broker.state(delivered["command_id"])["state"] == "expired"


def test_rejected_ack_persists_error_object(tmp_path: Path) -> None:
    instance_id = "inst_00000000000000a4"
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)
    broker = fleet_server.CommandBroker(
        fleet_server.AuditLog(state_dir / "audit.log", "server"))

    command = broker.enqueue(instance_id, "get-logs", {"source": "sync", "lines": 5})
    broker.next_for(instance_id, 0)
    rejection = {"code": "invalid_args", "message": "lines must be 1-200"}
    broker.ack(instance_id, {"command_id": command["command_id"],
                             "status": "rejected", "error": rejection})

    state = broker.state(command["command_id"])
    assert state["state"] == "rejected"
    assert state["result"] is None
    assert state["error"] == rejection


def test_accepted_without_terminal_ack_becomes_command_timeout_after_330s(
        tmp_path: Path) -> None:
    instance_id = "inst_00000000000000a3"
    clock = Clock()
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)
    broker = fleet_server.CommandBroker(
        fleet_server.AuditLog(state_dir / "audit.log", "server"), clock=clock)

    assert fleet_server.ACCEPTED_TTL == 330.0
    assert fleet_server.DASHBOARD_WAIT == 20.0
    assert fleet_server.ERROR_STATUS["command_timeout"] == 504

    command = broker.enqueue(instance_id, "trigger-sync", {"mode": "run"})
    broker.next_for(instance_id, 0)
    broker.ack(instance_id, {"command_id": command["command_id"],
                             "status": "accepted"})
    assert broker.state(command["command_id"])["state"] == "accepted"

    clock.advance(fleet_server.ACCEPTED_TTL)  # exactly 330 s: still accepted
    assert broker.state(command["command_id"])["state"] == "accepted"

    clock.advance(1)
    state = broker.state(command["command_id"])
    assert state["state"] == "error"
    assert state["error"]["code"] == "command_timeout"
    assert state["result"] is None


# --------------------------------------------------------------------------- #
# Body limits (AC-24, IC-11)                                                   #
# --------------------------------------------------------------------------- #


def test_body_limits_413_without_reading_body(tmp_path: Path) -> None:
    assert fleet_server.INSTANCE_BODY_LIMIT == 1 << 20
    assert fleet_server.DASHBOARD_BODY_LIMIT == 64 << 10

    registry = _registry(tmp_path / "state")
    token, instance_id, _deadline = registry.issue(NAME)
    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        oversized = fleet_server.INSTANCE_BODY_LIMIT + 1
        started = time.monotonic()
        reply = _raw_exchange(
            server,
            (f"POST /v1/enroll HTTP/1.0\r\nHost: {LOOPBACK}\r\n"
             f"Authorization: Bearer {token}\r\n"
             f"Content-Length: {oversized}\r\n\r\n").encode("ascii"),
            timeout=4)
        assert reply.startswith(b"HTTP/1.0 413"), reply[:60]
        assert b"payload_too_large" in reply
        assert time.monotonic() - started < 3, "the body must not be read"

        reply = _raw_exchange(
            server,
            (f"POST /v1/enroll HTTP/1.0\r\nHost: {LOOPBACK}\r\n"
             f"Authorization: Bearer {token}\r\n\r\n").encode("ascii"),
            timeout=4)
        assert reply.startswith(b"HTTP/1.0 413"), "missing Content-Length is 413"
        assert b"payload_too_large" in reply

        reply = _raw_exchange(
            server,
            (f"POST /api/instances/{instance_id}/commands HTTP/1.0\r\n"
             f"Host: {LOOPBACK}\r\nAuthorization: Bearer {admin_token}\r\n"
             f"Content-Length: {fleet_server.DASHBOARD_BODY_LIMIT + 1}\r\n\r\n"
             ).encode("ascii"),
            timeout=4)
        assert reply.startswith(b"HTTP/1.0 413")
        assert b"payload_too_large" in reply


# --------------------------------------------------------------------------- #
# Audit flood protection (AC-48, IC-9)                                         #
# --------------------------------------------------------------------------- #


def test_auth_failed_and_tls_refused_are_aggregated_to_one_line_each(
        tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    fleet_server.ensure_state_dir(state_dir)
    clock = Clock()
    audit = fleet_server.AuditLog(state_dir / "audit.log", "server", clock=clock)
    path = state_dir / "audit.log"

    # A flood inside one minute window is one line, not one line per event.
    for _ in range(20):
        audit.aggregate("auth_failed", "198.51.100.23")
    lines = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    assert [line["event"] for line in lines] == ["auth_failed"]
    assert "ips=198.51.100.23" in lines[0]["detail"]

    # After the window a new line folds in the events counted meanwhile (20+1).
    clock.advance(60)
    audit.aggregate("auth_failed", "198.51.100.23")
    lines = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    assert len(lines) == 2, "at most one aggregated line per minute"
    assert "count=20" in lines[1]["detail"]

    # The same contract holds per event kind for tls_refused.
    for _ in range(3):
        audit.aggregate("tls_refused", "198.51.100.24")
    clock.advance(60)
    audit.aggregate("tls_refused", "198.51.100.24")
    lines = [json.loads(line) for line in path.read_text("utf-8").splitlines()]
    tls_lines = [line for line in lines if line["event"] == "tls_refused"]
    assert len(tls_lines) == 2
    assert "count=3" in tls_lines[1]["detail"]

    # End to end: three rejected admin requests produce a single audit line.
    live_dir = tmp_path / "live"
    live_dir.mkdir()
    with _running_server(live_dir) as (server, _admin_token):
        for _ in range(3):
            assert _http(server, "GET", "/api/instances")[0] == 401
    live = [json.loads(line) for line in
            (live_dir / "state" / "audit.log").read_text("utf-8").splitlines()]
    failed = [line for line in live if line["event"] == "auth_failed"]
    assert len(failed) == 1, "three 401s stay a single audit line"
    assert "ips=127.0.0.1" in failed[0]["detail"]


# --------------------------------------------------------------------------- #
# Server-authoritative name (AC-13, AC-28, IC-7)                               #
# --------------------------------------------------------------------------- #


def test_name_is_registry_authoritative_and_name_mismatch_flag(
        tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    registry = _registry(state_dir)
    _token, instance_id, _deadline = registry.issue(NAME)

    registry.enroll(instance_id, {"name": "renamed-by-instance", "prefix": PREFIX,
                                  "agent_meta_version": VERSION})
    row = registry.instances_view()["instances"][0]
    assert row["name"] == NAME
    assert row["name_mismatch"] is False, "no status, so no mismatch yet"
    assert row["status"] is None

    registry.heartbeat(instance_id, _status_payload(name="renamed-by-instance"))
    registry.save(force=True)
    row = registry.instances_view()["instances"][0]
    assert row["name"] == NAME, "the registry name is authoritative"
    assert row["name_mismatch"] is True
    assert row["status"]["name"] == "renamed-by-instance"

    saved = _saved_entry(state_dir, instance_id)
    assert saved["name"] == NAME
    assert saved["status"]["name"] == "renamed-by-instance"
    assert "name_mismatch" not in saved, "the flag is derived, never stored"

    # A re-enroll with yet another name still cannot move the registry name.
    registry.enroll(instance_id, {"name": "third-name", "prefix": PREFIX,
                                  "agent_meta_version": VERSION})
    assert _saved_entry(state_dir, instance_id)["name"] == NAME


# --------------------------------------------------------------------------- #
# Absolute request deadline (AC-17, IC-11)                                     #
# --------------------------------------------------------------------------- #


def test_slow_header_client_dropped_after_10s_total_deadline(
        tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, _admin_token):
        sock = socket.create_connection((LOOPBACK, server.server_address[1]),
                                        timeout=5)
        try:
            sock.sendall(b"GET / HTTP/1.0\r\nX-Slow: a")
            sock.settimeout(0.5)  # poll for the close while trickling header bytes
            started = time.monotonic()
            closed_at: float | None = None
            while time.monotonic() - started < 14:
                try:
                    sock.sendall(b"a")  # keep trickling one header byte
                except OSError:
                    closed_at = time.monotonic() - started
                    break
                try:
                    if sock.recv(64) == b"":
                        closed_at = time.monotonic() - started
                        break
                except socket.timeout:
                    pass
                except ConnectionResetError:
                    closed_at = time.monotonic() - started
                    break
                time.sleep(0.25)
        finally:
            sock.close()

        assert closed_at is not None, "a trickling header client must be dropped"
        assert closed_at <= 12, f"dropped after {closed_at:.1f}s, deadline is 10 s"


# --------------------------------------------------------------------------- #
# Pre-auth connections per source IP (AC-17, IC-11)                            #
# --------------------------------------------------------------------------- #


def test_ninth_pre_auth_connection_per_ip_rejected(tmp_path: Path) -> None:
    assert fleet_server.PREAUTH_LIMIT == 8
    peer = "203.0.113.7"
    assert fleet_server.fleet_protocol.is_loopback(peer) is False

    with _running_server(tmp_path) as (server, _admin_token):
        for attempt in range(fleet_server.PREAUTH_LIMIT):
            assert server._preauth_open(peer) is True, attempt
        assert server._preauth[peer] == fleet_server.PREAUTH_LIMIT
        assert server._preauth_open(peer) is False, "the ninth connection is refused"

        # A successful authentication stops counting the connection.
        server.auth_ok(peer)
        assert server._preauth[peer] == fleet_server.PREAUTH_LIMIT - 1
        assert server._preauth_open(peer) is True

        # Loopback peers are exempt (reverse-proxy topology).
        for _ in range(20):
            assert server._preauth_open(LOOPBACK) is True
        assert LOOPBACK not in server._preauth
        server._preauth.clear()


@pytest.mark.skip(reason="loopback peers are exempt from the pre-auth limit "
                         "(IC-11) and this host cannot originate a non-loopback "
                         "source address; the counter is covered directly in "
                         "test_ninth_pre_auth_connection_per_ip_rejected")
def test_ninth_pre_auth_connection_per_ip_rejected_over_socket(
        tmp_path: Path) -> None:
    """Socket-level variant, kept as documentation of the untested path."""
    with _running_server(tmp_path) as (server, _admin_token):
        port = server.server_address[1]
        sockets = []
        try:
            for _ in range(fleet_server.PREAUTH_LIMIT + 1):
                sockets.append(socket.create_connection((LOOPBACK, port),
                                                        timeout=3))
        finally:
            for opened in sockets:
                opened.close()


# --------------------------------------------------------------------------- #
# Dashboard source hygiene (AC-28/AC-50, IC-13)                                #
# --------------------------------------------------------------------------- #


def test_fleet_ui_has_no_dom_html_injection_or_eval() -> None:
    source = SERVER_UI.read_text(encoding="utf-8")

    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML",
                      "eval(", "new Function", "document.write"):
        assert forbidden not in source, f"{forbidden} allows HTML injection"
    assert "textContent" in source
    assert "createElement" in source
    assert "function displaySafe(" in source
    assert "CONTROL_CHARS" in source
    assert re.search(r"sessionStorage\s*\.", source) is None, "credentials are memory-only (#1593)"
    assert re.search(r"localStorage\s*\.", source) is None, "credentials are memory-only (#1593)"
    assert "var adminToken = \"\";" in source
    assert 'headers["Authorization"] = "Bearer "' in source, "token only in a header"

    # No external resources: the CSP forbids them and the file has no URLs.
    assert re.search(r"(src|href)\s*=\s*[\"']https?://", source) is None
    assert "script-src 'unsafe-inline'" in fleet_server.CSP
    assert "connect-src 'self'" in fleet_server.CSP


# --------------------------------------------------------------------------- #
# Command type dispatch (AC-21, IC-14)                                         #
# --------------------------------------------------------------------------- #


def test_unknown_command_type_rejected(tmp_path: Path) -> None:
    # F2 Phase 3 moved the write types past the type check: ``trigger-sync`` and
    # ``put-config`` are known command types now and are refused by the write
    # gate (403 write_disabled for an instance with allow_remote_write false)
    # instead of answering 400 unknown_command. #1609 adds ``refresh-models``
    # to the same write set, so it takes the identical gate branch.
    registry = _enrolled_registry(tmp_path / "state")
    instance_id = registry.instance_id
    registry.heartbeat(instance_id, _status_payload())
    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        assert _http(server, "GET", f"/api/instances/{instance_id}",
                     token=admin_token)[0] == 200

        for command_type in ("trigger-sync", "put-config", "refresh-models"):
            status, _headers, raw = _http(
                server, "POST", f"/api/instances/{instance_id}/commands",
                token=admin_token,
                body={"type": command_type, "args": {"mode": "run"}})
            assert status == 403, command_type
            assert _error_code(raw) == "write_disabled"

        status, _headers, raw = _http(
            server, "POST", f"/api/instances/{instance_id}/commands",
            token=admin_token, body={"type": "terminate", "args": {}})
        assert status == 400
        assert _error_code(raw) == "unknown_command"

    assert fleet_server.fleet_protocol.WRITE_COMMANDS == frozenset(
        {"trigger-sync", "put-config", "refresh-models"})
    assert fleet_server.fleet_protocol.READ_COMMANDS.isdisjoint(
        fleet_server.fleet_protocol.WRITE_COMMANDS)
    audit = (tmp_path / "state" / "audit.log").read_text("utf-8")
    # Both write types were refused by the same gate branch, and the audit
    # names the reason (#1407): a denial without a ``detail`` is not actionable.
    denials = [record for record in
               (json.loads(line) for line in audit.splitlines() if line.strip())
               if record["event"] == "write_gate_denied"]
    assert {record["command"] for record in denials} == {
        "trigger-sync", "put-config", "refresh-models"}
    assert {record["detail"] for record in denials} == {"write_disabled"}
    assert "command_enqueued" not in audit, "a rejected command is never queued"


def test_head_returns_405_and_favicon_204(tmp_path: Path) -> None:
    # issue #1691: HEAD must not hit http.server's default 501; favicon is quiet
    with _running_server(tmp_path) as (server, _token):
        assert _http(server, "HEAD", "/")[0] == 405
        status, _headers, raw = _http(server, "GET", "/favicon.ico")
        assert (status, raw) == (204, b"")


def test_head_response_carries_no_body(tmp_path: Path) -> None:
    # issue #1691: a HEAD reply must not send a message body after the headers
    with _running_server(tmp_path) as (server, _token):
        reply = _raw_exchange(server, b"HEAD / HTTP/1.0\r\n\r\n", timeout=5.0)
    head, separator, body = reply.partition(b"\r\n\r\n")
    assert separator, "missing header terminator in HEAD reply"
    assert head.startswith(b"HTTP/1.0 405 "), head[:40]
    assert body == b"", f"HEAD reply leaked a body: {body!r}"


@pytest.mark.parametrize("headers,blocked", [
    ({"Sec-Fetch-Site": "cross-site"}, True),
    ({"Sec-Fetch-Site": "same-site"}, True),
    ({"Origin": "https://evil.example"}, True),
    ({"Origin": "null"}, True),
    ({"Origin": "http://["}, True),
    ({"Sec-Fetch-Site": "same-origin", "Origin": "https://fleet.test:7430",
      "Host": "fleet.test:7430"}, False),
    ({"Sec-Fetch-Site": "none"}, False),
    ({}, False),
])
def test_cross_origin_post_is_refused(tmp_path: Path, headers: dict,
                                      blocked: bool) -> None:
    with _running_server(tmp_path) as (server, token):
        status, _headers, raw = _http(
            server, "POST", "/api/instances/x/commands", token=token,
            body={"type": "get-logs"}, headers=headers)
    # Not blocked: the request reaches the command route (unknown instance).
    assert (status, _error_code(raw)) == (
        (403, "cross_origin") if blocked else (404, "unknown_route"))


def test_cross_origin_get_is_not_blocked(tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, token):
        assert _http(server, "GET", "/api/instances", token=token,
                     headers={"Sec-Fetch-Site": "cross-site"})[0] == 200


def test_logout_routes(tmp_path: Path) -> None:
    fleet_auth = sys.modules["lib.fleet_auth"]
    validator = fleet_auth.OidcValidator("https://idp.test", "fleet", {"keys": []})
    validator.end_session_endpoint = "https://idp.test/end"
    validator.post_logout_redirect_uri = "https://fleet.test/logged-out"
    with _running_server(tmp_path, oidc_validator=validator) as (server, _token):
        status, headers, _raw = _http(server, "GET", "/logout")
        assert status == 302
        assert headers["location"] == fleet_auth.logout_location(
            "https://idp.test/end", "https://fleet.test/logged-out")
        assert headers["cache-control"] == "no-store"
        # The IdP may append a query (e.g. state) to the registered URI.
        status, headers, raw = _http(server, "GET", "/logged-out?state=x")
        assert status == 200 and headers["content-type"].startswith("text/html")
        assert "Abgemeldet" in raw.decode("utf-8") and b"<script" not in raw
        assert _http(server, "POST", "/logout", body={})[0] == 404
    with _running_server(tmp_path) as (server, _token):
        assert _http(server, "GET", "/logout")[0] == 404
        assert _http(server, "GET", "/logged-out")[0] == 404


# --------------------------------------------------------------------------- #
# Model sources (read-only in fleet-server, issue PR2 7.4/7.5/7.6)            #
# --------------------------------------------------------------------------- #


def _model_sources_root(tmp_path: Path) -> Path:
    root = tmp_path / "agent-meta-root"
    cfg = root / "config"
    cfg.mkdir(parents=True)
    (cfg / "model-sources.yaml").write_text(
        "version: 1\n"
        "defaults:\n"
        "  include_deprecated: false\n"
        "sources:\n"
        "  opencode-go:\n"
        "    label: OpenCode Go (models.dev)\n"
        "    kind: modelsdev\n"
        "    modelsdev_slug: opencode-go\n"
        "    enabled: true\n"
        "  commandcode:\n"
        "    label: CommandCode (models.dev, nur Modell-Quelle)\n"
        "    kind: modelsdev\n"
        "    modelsdev_slug: commandcode\n"
        "    enabled: false\n"
        "    provider: null\n",
        encoding="utf-8",
    )
    return root


def test_model_sources_get_returns_effective_config(tmp_path: Path) -> None:
    root = _model_sources_root(tmp_path)
    project_cfg = tmp_path / "project.yaml"
    project_cfg.write_text(
        "model-catalog:\n"
        "  include_deprecated: true\n"
        "  enabled_sources:\n"
        "    - opencode-go\n"
        "    - commandcode\n"
        "    - unknown-source\n",
        encoding="utf-8",
    )
    with _running_server(tmp_path, agent_meta_root=root,
                         project_config_path=project_cfg) as (server, admin_token):
        status, headers, raw = _http(server, "GET", "/api/model-sources",
                                     token=admin_token)
        assert status == 200
        assert headers["content-type"].startswith("application/json")
        body = json.loads(raw)
        # expected keys (same semantics as admin-server)
        assert set(body.keys()) == {
            "include_deprecated", "enabled_sources", "sources",
            "unknown_sources", "warnings", "defaults", "framework_sources",
        }
        assert body["include_deprecated"] is True
        assert body["enabled_sources"] == ["opencode-go", "commandcode"]
        assert body["unknown_sources"] == ["unknown-source"]
        assert any("unknown-source" in w for w in body["warnings"])
        # effective sources reflect project override
        assert body["sources"]["commandcode"]["enabled"] is True
        assert body["sources"]["opencode-go"]["enabled"] is True
        # framework defaults/sources exposed
        assert body["defaults"]["include_deprecated"] is False
        assert body["framework_sources"]["commandcode"]["enabled"] is False
        assert body["framework_sources"]["opencode-go"]["enabled"] is True

        # no collision with /api/model-catalog
        status_mc, _h, raw_mc = _http(server, "GET", "/api/model-catalog",
                                      token=admin_token)
        assert status_mc == 200
        mc = json.loads(raw_mc)
        assert "catalog" in mc and "instances" in mc
        assert "enabled_sources" not in mc


def test_model_sources_get_defaults_without_project_config(tmp_path: Path) -> None:
    root = _model_sources_root(tmp_path)
    with _running_server(tmp_path, agent_meta_root=root) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", "/api/model-sources",
                                      token=admin_token)
        assert status == 200
        body = json.loads(raw)
        assert body["include_deprecated"] is False
        assert body["enabled_sources"] == ["opencode-go"]
        assert body["sources"]["commandcode"]["enabled"] is False
        assert body["unknown_sources"] == []
        assert body["warnings"] == []


def test_model_sources_post_is_read_only(tmp_path: Path) -> None:
    root = _model_sources_root(tmp_path)
    with _running_server(tmp_path, agent_meta_root=root) as (server, admin_token):
        status, headers, raw = _http(server, "POST", "/api/model-sources",
                                     token=admin_token,
                                     body={"include_deprecated": True})
        assert status == 501
        assert headers["content-type"].startswith("application/json")
        body = json.loads(raw)
        assert body["code"] == "read_only"
        assert "read-only" in body["error"]
        assert "admin-server" in body["error"]
