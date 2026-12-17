"""Contract tests for ``scripts/lib/fleet_protocol.py`` (fleet spec IC-2).

Covers the security-relevant public contract: token hashing/comparison
(AC-11), secret-file mode enforcement and atomic private file creation
(AC-49), audit record shape/mode/redaction and rotation (AC-26), and audit
aggregation of pre-auth events (AC-48).

All secrets are synthetic (``amf_`` + filler, ``EXAMPLE_NOT_A_*`` markers);
no real credentials or PII appear in this module. Time is injected through
:class:`AuditLog`'s ``clock`` parameter, so nothing here waits or sleeps.
"""

from __future__ import annotations

import ast
import inspect
import json
import os
import re
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import fleet_protocol  # noqa: E402  (after sys.path insertion)

_MODULE_PATH = _SCRIPTS_DIR / "lib" / "fleet_protocol.py"
_HEX64 = "0123456789abcdef" * 4
_SYNTHETIC_INSTANCE_ID = "inst_0123456789abcdef0123456789abcdef"
_SYNTHETIC_COMMAND_ID = "cmd_0123456789abcdef"

#: AC-49/AC-26 are POSIX file-mode guarantees; Windows only warns (O-F8).
_POSIX_ONLY = pytest.mark.skipif(
    os.name == "nt", reason="POSIX file modes and symlinks are not enforced here"
)


class _FakeClock:
    """Deterministic monotonic clock for the aggregation window (AC-48)."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _read_audit_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _valid_status() -> dict:
    """A minimal payload that satisfies every ``fleet-status-v1`` constraint."""
    return {
        "schema": "fleet-status-v1",
        "name": "ha-go-gauge",
        "prefix": "ha",
        "agent_meta_version": "2.0.0",
        "last_sync": {
            "timestamp": "2026-10-23T12:00:00Z",
            "exit_code": 0,
            "summary": "sync ok",
            "source": "sync-status",
        },
        "health": {"state": "ok", "reasons": []},
        "providers": ["claude", "opencode"],
        "allow_remote_write": False,
        "heartbeat_interval": 30,
    }


# --------------------------------------------------------------------------- #
# Tokens (AC-11)                                                              #
# --------------------------------------------------------------------------- #


def test_token_roundtrip_and_prefix():
    token = fleet_protocol.new_token()
    assert token.startswith(fleet_protocol.TOKEN_PREFIX)
    assert len(token) > len(fleet_protocol.TOKEN_PREFIX) + 30

    digest = fleet_protocol.hash_token(token)
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
    assert token not in digest  # the storable form never contains the plaintext
    assert fleet_protocol.token_matches(token, digest) is True

    # Fresh tokens are independent: no shared prefix beyond the constant.
    other = fleet_protocol.new_token()
    assert other != token
    assert other.startswith(fleet_protocol.TOKEN_PREFIX)
    assert fleet_protocol.token_matches(other, digest) is False


def test_token_matches_rejects_empty_and_wrong():
    token = fleet_protocol.new_token()
    digest = fleet_protocol.hash_token(token)

    assert fleet_protocol.token_matches("", digest) is False
    assert fleet_protocol.token_matches(token, "") is False
    assert fleet_protocol.token_matches("", "") is False

    wrong_digest = fleet_protocol.hash_token(fleet_protocol.new_token())
    assert fleet_protocol.token_matches(token, wrong_digest) is False

    # The plaintext is not accepted where a hash is expected.
    assert fleet_protocol.token_matches(token, token) is False
    # A malformed/truncated hash is a non-match, never an exception.
    assert fleet_protocol.token_matches(token, "sha256:deadbeef") is False


# --------------------------------------------------------------------------- #
# Fingerprints (IC-2 / A8)                                                    #
# --------------------------------------------------------------------------- #


def test_normalize_fingerprint_variants_and_invalid():
    expected = "sha256:" + _HEX64
    colonised = ":".join(_HEX64[i:i + 2] for i in range(0, len(_HEX64), 2))

    assert fleet_protocol.normalize_fingerprint(_HEX64) == expected
    assert fleet_protocol.normalize_fingerprint(_HEX64.upper()) == expected
    assert fleet_protocol.normalize_fingerprint("sha256:" + _HEX64) == expected
    assert fleet_protocol.normalize_fingerprint("SHA256:" + _HEX64.upper()) == expected
    assert fleet_protocol.normalize_fingerprint(colonised) == expected
    assert fleet_protocol.normalize_fingerprint("SHA256:" + colonised.upper()) == expected
    assert fleet_protocol.normalize_fingerprint(f"  {colonised}  \n") == expected

    invalid_values = (
        "",
        "sha256:",
        _HEX64[:-1],                      # 63 hex chars
        _HEX64 + "0",                     # 65 hex chars
        _HEX64[:-4] + "zzzz",             # non-hex characters
        "sha512:" + _HEX64,               # wrong algorithm prefix
        "not-a-fingerprint",
    )
    for value in invalid_values:
        with pytest.raises(fleet_protocol.FleetProtocolError) as excinfo:
            fleet_protocol.normalize_fingerprint(value)
        assert excinfo.value.code == "invalid_fingerprint"
        assert isinstance(excinfo.value, ValueError)


# --------------------------------------------------------------------------- #
# Secret resolution (IC-2 / AC-49)                                            #
# --------------------------------------------------------------------------- #


def test_resolve_secret_env_beats_file(tmp_path, monkeypatch):
    env_name = "AGENT_META_TEST_FLEET_TOKEN_7F3A"
    token_file = tmp_path / "instance.token"
    token_file.write_text("  from-file-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    token_file.chmod(0o600)
    monkeypatch.setenv(env_name, "  from-env-EXAMPLE_NOT_A_TOKEN  ")

    assert fleet_protocol.resolve_secret(env_name, token_file) == (
        "from-env-EXAMPLE_NOT_A_TOKEN"
    )

    # An empty env value falls through to the file, which is stripped too.
    monkeypatch.setenv(env_name, "")
    assert fleet_protocol.resolve_secret(env_name, token_file) == (
        "from-file-EXAMPLE_NOT_A_TOKEN"
    )

    monkeypatch.delenv(env_name)
    assert fleet_protocol.resolve_secret(env_name, token_file) == (
        "from-file-EXAMPLE_NOT_A_TOKEN"
    )

    # Neither source: no secret, and no exception.
    assert fleet_protocol.resolve_secret(env_name, None) is None
    assert fleet_protocol.resolve_secret(env_name, tmp_path / "absent.token") is None


@pytest.mark.skipif(
    os.name == "nt", reason="POSIX mode bits are not enforced on this platform"
)
@pytest.mark.parametrize("mode", [0o640, 0o604, 0o660, 0o777])
def test_resolve_secret_rejects_group_readable_file(tmp_path, monkeypatch, mode):
    env_name = "AGENT_META_TEST_FLEET_TOKEN_7F3B"
    monkeypatch.delenv(env_name, raising=False)
    token_file = tmp_path / "shared.token"
    token_file.write_text("synthetic-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    os.chmod(token_file, mode)

    with pytest.raises(fleet_protocol.FleetProtocolError) as excinfo:
        fleet_protocol.resolve_secret(env_name, token_file)
    assert excinfo.value.code == "insecure_token_file"

    # Same file, owner-only: the rejection was about the mode, not the content.
    os.chmod(token_file, 0o600)
    assert fleet_protocol.resolve_secret(env_name, token_file) == (
        "synthetic-EXAMPLE_NOT_A_TOKEN"
    )


@_POSIX_ONLY
def test_resolve_secret_rejects_symlink_token_file(tmp_path, monkeypatch):
    env_name = "AGENT_META_TEST_FLEET_TOKEN_7F3C"
    monkeypatch.delenv(env_name, raising=False)
    real = tmp_path / "real.token"
    real.write_text("synthetic-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    real.chmod(0o600)
    link = tmp_path / "link.token"
    link.symlink_to(real)

    with pytest.raises(fleet_protocol.FleetProtocolError) as excinfo:
        fleet_protocol.resolve_secret(env_name, link)
    assert excinfo.value.code == "insecure_token_file"


@_POSIX_ONLY
@pytest.mark.parametrize("kind", ["dir", "fifo"])
def test_resolve_secret_rejects_non_regular_file(tmp_path, monkeypatch, kind):
    env_name = "AGENT_META_TEST_FLEET_TOKEN_7F3D"
    monkeypatch.delenv(env_name, raising=False)
    target = tmp_path / "not-reg.token"
    if kind == "dir":
        target.mkdir()
    else:
        os.mkfifo(target)
        os.chmod(target, 0o600)

    with pytest.raises(fleet_protocol.FleetProtocolError) as excinfo:
        fleet_protocol.resolve_secret(env_name, target)
    assert excinfo.value.code == "insecure_token_file"


def test_resolve_secret_regular_file_unchanged(tmp_path, monkeypatch):
    env_name = "AGENT_META_TEST_FLEET_TOKEN_7F3E"
    monkeypatch.delenv(env_name, raising=False)
    token_file = tmp_path / "regular.token"
    token_file.write_text("  synthetic-EXAMPLE_NOT_A_TOKEN  \n", encoding="utf-8")
    os.chmod(token_file, 0o600)

    assert fleet_protocol.resolve_secret(env_name, token_file) == (
        "synthetic-EXAMPLE_NOT_A_TOKEN"
    )


@_POSIX_ONLY
def test_create_private_file_mode_and_excl(tmp_path):
    target = tmp_path / "admin.token"
    fd = fleet_protocol.create_private_file(target)
    try:
        os.write(fd, b"synthetic-EXAMPLE_NOT_A_TOKEN\n")
    finally:
        os.close(fd)

    mode = target.stat().st_mode & 0o777
    assert mode == 0o600  # set at creation, unaffected by the process umask
    assert target.read_text(encoding="utf-8").strip() == "synthetic-EXAMPLE_NOT_A_TOKEN"

    # O_EXCL: a pre-existing file is an error, never a silent reuse.
    with pytest.raises(FileExistsError):
        fleet_protocol.create_private_file(target)
    assert target.stat().st_mode & 0o777 == 0o600

    # AC-49: no chmod window and no stat-then-open in this module.
    source = inspect.getsource(fleet_protocol)
    assert "os.chmod(" not in source
    assert "os.stat(" not in source
    assert "os.fstat(" in source  # resolve_secret inspects the fd it reads from


@_POSIX_ONLY
def test_cleanup_private_temps_exact_regex_only(tmp_path):
    names = ("registry.json", "audit.log")
    stale = []
    for name in names:
        path = tmp_path / f".{name}.0123456789abcdef.tmp"
        path.write_text("stale", encoding="utf-8")
        stale.append(path)

    directory_match = tmp_path / ".audit.log.ffffffffffffffff.tmp"
    directory_match.mkdir()

    kept = [
        tmp_path / ".registry.json.0123456789ABCDEF.tmp",      # uppercase hex
        tmp_path / ".registry.json.0123456789abcde.tmp",       # 15 hex chars
        tmp_path / ".registry.json.0123456789abcdef0.tmp",     # 17 hex chars
        tmp_path / ".registry.json.0123456789abcdeZ.tmp",      # non-hex char
        tmp_path / ".other.json.0123456789abcdef.tmp",         # not a target name
        tmp_path / "registry.json.0123456789abcdef.tmp",       # missing leading dot
        tmp_path / ".registry.json.0123456789abcdef.tmp.bak",  # extra suffix
    ]
    for path in kept:
        path.write_text("keep", encoding="utf-8")

    # A symlink with a matching name must not let cleanup touch its target.
    target = tmp_path / "target.dat"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / ".registry.json.aaaaaaaaaaaaaaaa.tmp"
    os.symlink(target, link)

    removed = fleet_protocol.cleanup_private_temps(tmp_path, names)

    assert removed == 2
    for path in stale:
        assert not path.exists()
    for path in kept:
        assert path.exists()
    assert directory_match.is_dir()
    assert target.read_text(encoding="utf-8") == "keep"

    # No target names or a missing directory: nothing to do, no exception.
    assert fleet_protocol.cleanup_private_temps(tmp_path, ()) == 0
    assert fleet_protocol.cleanup_private_temps(tmp_path / "absent", names) == 0


# --------------------------------------------------------------------------- #
# Payload validation (IC-7 schemas)                                           #
# --------------------------------------------------------------------------- #


def test_validate_payload_status_ok_and_errors():
    assert set(fleet_protocol.SCHEMAS) == {
        "fleet-enroll-v1",
        "fleet-status-v1",
        "fleet-command-v1",
        "fleet-ack-v1",
        "fleet-instances-v1",
    }

    status = _valid_status()
    assert fleet_protocol.validate_payload("fleet-status-v1", status) == []
    assert fleet_protocol.validate_payload(
        "fleet-status-v1", {**_valid_status(), "last_sync": None}
    ) == []

    missing_health = _valid_status()
    del missing_health["health"]
    errors = fleet_protocol.validate_payload("fleet-status-v1", missing_health)
    assert errors and all(isinstance(item, str) for item in errors)
    assert any("$.health" in item and "required" in item for item in errors)

    bad_enum = _valid_status()
    bad_enum["health"] = {"state": "unknown", "reasons": []}
    errors = fleet_protocol.validate_payload("fleet-status-v1", bad_enum)
    assert any("$.health.state" in item for item in errors)

    too_low = {**_valid_status(), "heartbeat_interval": 5}
    assert any(
        "$.heartbeat_interval" in item and "minimum" in item
        for item in fleet_protocol.validate_payload("fleet-status-v1", too_low)
    )

    # JSON Schema: a boolean is not an integer.
    boolean_interval = {**_valid_status(), "heartbeat_interval": True}
    assert any(
        "$.heartbeat_interval" in item and "integer" in item
        for item in fleet_protocol.validate_payload("fleet-status-v1", boolean_interval)
    )

    too_many_providers = {**_valid_status(), "providers": ["p"] * 33}
    assert any(
        "$.providers" in item and "32" in item
        for item in fleet_protocol.validate_payload("fleet-status-v1", too_many_providers)
    )

    long_name = {**_valid_status(), "name": "n" * 101}
    assert any(
        "$.name" in item and "100" in item
        for item in fleet_protocol.validate_payload("fleet-status-v1", long_name)
    )

    incomplete_sync = _valid_status()
    del incomplete_sync["last_sync"]["source"]
    assert any(
        "$.last_sync.source" in item
        for item in fleet_protocol.validate_payload("fleet-status-v1", incomplete_sync)
    )

    enroll = {
        "name": "ha-go-gauge",
        "prefix": "ha",
        "agent_meta_version": "2.0.0",
    }
    assert fleet_protocol.validate_payload("fleet-enroll-v1", enroll) == []
    assert fleet_protocol.validate_payload(
        "fleet-enroll-v1", {**enroll, "name": "n" * 101}
    ) != []

    command = {
        "command_id": _SYNTHETIC_COMMAND_ID,
        "type": "get-logs",
        "args": {},
        "issued_at": "2026-10-23T12:00:00Z",
        "expires_at": "2026-10-23T12:00:30Z",
    }
    assert fleet_protocol.validate_payload("fleet-command-v1", command) == []
    assert any(
        "$.command_id" in item
        for item in fleet_protocol.validate_payload(
            "fleet-command-v1", {**command, "command_id": "cmd_NOT-A-HEX-ID"}
        )
    )
    assert any(
        "$.type" in item
        for item in fleet_protocol.validate_payload(
            "fleet-command-v1", {**command, "type": "rm-rf"}
        )
    )

    ack = {"command_id": _SYNTHETIC_COMMAND_ID, "status": "ok"}
    assert fleet_protocol.validate_payload("fleet-ack-v1", ack) == []
    assert any(
        "$.status" in item
        for item in fleet_protocol.validate_payload(
            "fleet-ack-v1", {**ack, "status": "maybe"}
        )
    )

    with pytest.raises(fleet_protocol.FleetProtocolError) as excinfo:
        fleet_protocol.validate_payload("fleet-unknown-v1", {})
    assert excinfo.value.code == "schema_invalid"


# --------------------------------------------------------------------------- #
# Audit log (IC-9 / AC-26)                                                    #
# --------------------------------------------------------------------------- #


@_POSIX_ONLY
def test_audit_fields_mode_0600_and_redacted_detail(tmp_path):
    path = tmp_path / "audit.log"
    audit = fleet_protocol.AuditLog(path, "server")
    synthetic_token = "amf_ExampleNotARealToken0123456789abcdefghijk"

    audit.append(
        "command_ack",
        outcome="ok",
        instance_id=_SYNTHETIC_INSTANCE_ID,
        command_id=_SYNTHETIC_COMMAND_ID,
        command="get-logs",
        actor="dashboard",
        detail=f"Authorization: Bearer {synthetic_token}",
    )

    records = _read_audit_lines(path)
    assert len(records) == 1
    record = records[0]
    assert set(record) == {
        "ts",
        "side",
        "event",
        "outcome",
        "instance_id",
        "command_id",
        "command",
        "actor",
        "detail",
    }
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", record["ts"])
    assert record["side"] == "server"
    assert record["event"] == "command_ack"
    assert record["outcome"] == "ok"
    assert record["instance_id"] == _SYNTHETIC_INSTANCE_ID
    assert record["command_id"] == _SYNTHETIC_COMMAND_ID
    assert record["command"] == "get-logs"
    assert record["actor"] == "dashboard"
    assert synthetic_token not in record["detail"]
    assert "***" in record["detail"]
    assert path.stat().st_mode & 0o777 == 0o600

    # Omitted optional fields are written as null, not dropped.
    audit.append("revoke", outcome="ok", instance_id=_SYNTHETIC_INSTANCE_ID)
    second = _read_audit_lines(path)[1]
    assert second["command_id"] is None
    assert second["command"] is None
    assert second["actor"] is None
    assert second["detail"] == ""

    # detail is capped at 200 characters.
    audit.append("command_ack", outcome="error", detail="x" * 500)
    third = _read_audit_lines(path)[2]
    assert len(third["detail"]) == 200

    # A pre-existing file with wider permissions is narrowed on the next write.
    os.chmod(path, 0o644)
    audit.append("deregister", outcome="ok", instance_id=_SYNTHETIC_INSTANCE_ID)
    assert path.stat().st_mode & 0o777 == 0o600

    # Logging is best effort: an unwritable path warns but never raises.
    unwritable = tmp_path / "audit-as-directory"
    unwritable.mkdir()
    fleet_protocol.AuditLog(unwritable, "instance").append(
        "auth_failed", outcome="denied"
    )


@_POSIX_ONLY
def test_audit_rotation_truncates_to_1000(tmp_path):
    path = tmp_path / "audit.log"

    def seed_line(index: int) -> str:
        return json.dumps(
            {
                "ts": "2026-10-23T12:00:00Z",
                "side": "server",
                "event": "expire",
                "outcome": "ok",
                "instance_id": None,
                "command_id": None,
                "command": None,
                "actor": "server",
                "detail": f"n={index}",
            }
        )

    path.write_text(
        "".join(seed_line(index) + "\n" for index in range(2000)), encoding="utf-8"
    )
    audit = fleet_protocol.AuditLog(path, "server")
    audit.append("revoke", outcome="ok", instance_id=_SYNTHETIC_INSTANCE_ID)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1000  # > 2000 lines were cut back to the newest 1000
    assert json.loads(lines[0])["detail"] == "n=1001"
    last = json.loads(lines[-1])
    assert last["event"] == "revoke"
    assert last["instance_id"] == _SYNTHETIC_INSTANCE_ID
    # Rotation is atomic via a private temp file that leaves nothing behind.
    assert list(tmp_path.glob(".audit.log.*.tmp")) == []
    assert path.stat().st_mode & 0o777 == 0o600

    # Boundary: exactly 2000 lines after the write does not trigger rotation.
    boundary = tmp_path / "audit-boundary.log"
    boundary.write_text(
        "".join(seed_line(index) + "\n" for index in range(1999)), encoding="utf-8"
    )
    fleet_protocol.AuditLog(boundary, "server").append(
        "deregister", outcome="ok", instance_id=_SYNTHETIC_INSTANCE_ID
    )
    assert len(boundary.read_text(encoding="utf-8").splitlines()) == 2000


def test_audit_aggregate_one_line_per_minute(tmp_path):
    path = tmp_path / "audit.log"
    clock = _FakeClock()
    audit = fleet_protocol.AuditLog(path, "server", clock=clock)

    # Three pre-auth failures inside the window: first one writes, rest count.
    audit.aggregate("auth_failed", "203.0.113.7")
    audit.aggregate("auth_failed", "203.0.113.7")
    audit.aggregate("auth_failed", "198.51.100.9")

    records = _read_audit_lines(path)
    assert len(records) == 1
    first = records[0]
    assert first["event"] == "auth_failed"
    assert first["outcome"] == "denied"
    assert first["actor"] == "server"
    assert "count=1" in first["detail"]
    assert "203.0.113.7" in first["detail"]

    # Still inside the one-minute window: no additional line.
    clock.advance(30)
    audit.aggregate("auth_failed", "198.51.100.9")
    assert len(_read_audit_lines(path)) == 1

    # Window elapsed: one aggregated line carrying the accumulated count.
    clock.advance(31)
    audit.aggregate("auth_failed", "203.0.113.7")
    records = _read_audit_lines(path)
    assert len(records) == 2
    detail = records[1]["detail"]
    assert "count=4" in detail  # 1 written + 3 accumulated since the first line
    assert "198.51.100.9" in detail
    assert "203.0.113.7" in detail

    # Each event type has its own window and its own line.
    audit.aggregate("tls_refused", "203.0.113.7")
    records = _read_audit_lines(path)
    assert len(records) == 3
    assert records[2]["event"] == "tls_refused"
    assert "count=1" in records[2]["detail"]

    # detail lists at most five source IPs (IC-9 / AC-48).
    cap_path = tmp_path / "audit-cap.log"
    cap_clock = _FakeClock()
    cap = fleet_protocol.AuditLog(cap_path, "server", clock=cap_clock)
    cap.aggregate("tls_refused", "198.51.100.1")
    for index in range(2, 9):
        cap.aggregate("tls_refused", f"198.51.100.{index}")
    cap_clock.advance(61)
    cap.aggregate("tls_refused", "203.0.113.99")

    cap_detail = _read_audit_lines(cap_path)[-1]["detail"]
    assert "count=8" in cap_detail
    listed_ips = re.findall(r"\d{1,3}(?:\.\d{1,3}){3}", cap_detail)
    assert 1 <= len(listed_ips) <= 5

    # Aggregation is an audit detail, not a token: no plaintext token leaks.
    assert "amf_" not in cap_detail


# --------------------------------------------------------------------------- #
# Static security assertions (AC-11)                                          #
# --------------------------------------------------------------------------- #


def test_no_equality_comparison_on_tokens():
    source = _MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    token_name = re.compile(r"(?i)(token|hash)")
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        if not any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
            continue
        for operand in [node.left, *node.comparators]:
            labels = [item.id for item in ast.walk(operand) if isinstance(item, ast.Name)]
            labels += [
                item.attr for item in ast.walk(operand) if isinstance(item, ast.Attribute)
            ]
            if any(token_name.search(label) for label in labels):
                offenders.append(ast.unparse(node))
    assert offenders == [], f"non-constant-time token comparison: {offenders}"

    # Same rule at text level, so a future `if token == x:` line is caught too.
    assert re.search(r"\b\w*(?:token|hash)\w*\s*[=!]=", source) is None
    assert re.search(r"[=!]=\s*\w*(?:token|hash)\w*", source) is None

    # The sanctioned comparison is hmac.compare_digest.
    assert "hmac.compare_digest(" in source
    assert "hmac.compare_digest(hash_token(token), token_hash)" in inspect.getsource(
        fleet_protocol.token_matches
    )


# --------------------------------------------------------------------------- #
# Model catalog on the wire (#1609, spec IC-6)                                #
# --------------------------------------------------------------------------- #

_CATALOG_ITEM = {
    "provider": "Opencode",
    "source": "modelsdev",
    "count": 7,
    "fetched_at": "2026-12-17T10:00:00Z",
    "catalog_version": "abcdef123456",
}


def _status_with_catalog(rows: list[dict]) -> dict:
    return {**_valid_status(), "model_catalog": rows}


def test_write_commands_and_command_enum_include_refresh_models():
    """``refresh-models`` is a write command on the wire and in the schema enum."""
    assert fleet_protocol.WRITE_COMMANDS == frozenset(
        {"trigger-sync", "put-config", "refresh-models"})
    assert "refresh-models" in fleet_protocol.SCHEMAS["fleet-command-v1"][
        "properties"]["type"]["enum"]

    command = {"command_id": _SYNTHETIC_COMMAND_ID, "type": "refresh-models",
               "args": {"provider": None},
               "issued_at": "2026-12-17T10:00:00Z",
               "expires_at": "2026-12-17T10:01:00Z"}
    assert fleet_protocol.validate_payload("fleet-command-v1", command) == []

    unknown = dict(command, type="refresh-model")
    assert any("$.type" in item and "enum" in item
               for item in fleet_protocol.validate_payload("fleet-command-v1", unknown))


def test_status_model_catalog_is_optional_and_field_wise_limited():
    """``model_catalog`` is additive (R-5) with per-field limits (RVW2-07)."""
    assert fleet_protocol.validate_payload("fleet-status-v1", _valid_status()) == []

    one = _status_with_catalog([dict(_CATALOG_ITEM)])
    assert fleet_protocol.validate_payload("fleet-status-v1", one) == []

    full = _status_with_catalog([dict(_CATALOG_ITEM) for _ in range(64)])
    assert fleet_protocol.validate_payload("fleet-status-v1", full) == []
    overloaded = _status_with_catalog([dict(_CATALOG_ITEM) for _ in range(65)])
    assert any("$.model_catalog" in item and "64" in item
               for item in fleet_protocol.validate_payload("fleet-status-v1", overloaded))

    limits = (
        ("provider", "p" * 65, "64"),
        ("source", "s" * 65, "64"),
        ("fetched_at", "t" * 201, "200"),
        ("catalog_version", "c" * 17, "16"),
        ("count", -1, "minimum 0"),
    )
    for field, value, expected in limits:
        item = dict(_CATALOG_ITEM, **{field: value})
        errors = fleet_protocol.validate_payload(
            "fleet-status-v1", _status_with_catalog([item]))
        assert any(f"$.model_catalog[0].{field}" in error and expected in error
                   for error in errors), (field, errors)

    # ``count`` is an integer: bool and float are not accepted.
    for value in (True, 1.5, "7"):
        item = dict(_CATALOG_ITEM, count=value)
        errors = fleet_protocol.validate_payload(
            "fleet-status-v1", _status_with_catalog([item]))
        assert any("$.model_catalog[0].count" in error and "integer" in error
                   for error in errors), (value, errors)

    # An item without the required summary fields is refused.
    partial = {key: value for key, value in _CATALOG_ITEM.items()
               if key != "catalog_version"}
    errors = fleet_protocol.validate_payload(
        "fleet-status-v1", _status_with_catalog([partial]))
    assert any("$.model_catalog[0].catalog_version" in error and "required" in error
               for error in errors)


def test_status_model_catalog_accepts_an_optional_error():
    """A failed source is visible on the wire; ``error`` is optional (RVW3-1609-01)."""
    without = _status_with_catalog([dict(_CATALOG_ITEM)])
    assert fleet_protocol.validate_payload("fleet-status-v1", without) == []

    with_error = _status_with_catalog([
        dict(_CATALOG_ITEM, count=0, error="modelsdev: payload-unavailable")])
    assert fleet_protocol.validate_payload("fleet-status-v1", with_error) == []

    too_long = _status_with_catalog([dict(_CATALOG_ITEM, error="e" * 201)])
    assert any("$.model_catalog[0].error" in item and "200" in item
               for item in fleet_protocol.validate_payload(
                   "fleet-status-v1", too_long))

    not_a_string = _status_with_catalog([dict(_CATALOG_ITEM, error=7)])
    assert any("$.model_catalog[0].error" in item and "string" in item
               for item in fleet_protocol.validate_payload(
                   "fleet-status-v1", not_a_string))
