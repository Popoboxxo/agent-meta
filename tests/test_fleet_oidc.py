"""Server integration tests for the fleet OIDC auth path (issue #1518).

Starts the real ``FleetHTTPServer`` in-process on an ephemeral loopback port and
drives it over HTTP. Tokens are signed locally with a test-only RSA key
(``tests/_fleet_auth_helpers.py``); the JWKS is a static document, so no live
Zitadel instance, no network and no third-party crypto library are involved.

The live-Zitadel acceptance (real issuer/JWKS/trust store for the IP-SAN
certificate) is external and deliberately not faked here.
"""

from __future__ import annotations

import contextlib
import http.client
import importlib.util
import json
import sys
import threading
import time
import types
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lib import fleet_auth  # noqa: E402

from tests._fleet_auth_helpers import (  # noqa: E402
    AUDIENCE,
    ISSUER,
    ROLE_CLAIM,
    TEST_KEY,
    jwk,
    make_jwks,
    make_jwt,
)

_FLEET_SERVER_PATH = SCRIPTS_DIR / "fleet-server.py"


def _load_fleet_server() -> Any:
    """Load ``fleet-server.py`` under a private name (hyphen in the filename)."""
    spec = importlib.util.spec_from_file_location("fleet_server_oidc_tests",
                                                  _FLEET_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fleet_server_oidc_tests"] = module
    spec.loader.exec_module(module)
    return module


fleet_server = _load_fleet_server()

LOOPBACK = "127.0.0.1"
SERVER_UI = REPO_ROOT / "docs" / "ui" / "fleet-ui.html"
NAME, PREFIX, VERSION = "am-oidc", "am", "2.0.0-beta.13"
STATUS = {"schema": "fleet-status-v1", "name": NAME, "prefix": PREFIX,
          "agent_meta_version": VERSION, "last_sync": None,
          "health": {"state": "ok", "reasons": []}, "providers": ["Claude"],
          "allow_remote_write": True, "heartbeat_interval": 30}
_UNSET = object()


# --------------------------------------------------------------------------- #
# Helpers                                                                     #
# --------------------------------------------------------------------------- #


def _registry(state_dir: Path) -> Any:
    audit = fleet_server.AuditLog(state_dir / "audit.log", "server")
    return fleet_server.Registry(state_dir, audit)


def _validator(*, refresh: Any = None) -> Any:
    return fleet_auth.OidcValidator(
        ISSUER, AUDIENCE, make_jwks(jwk(TEST_KEY)), refresh=refresh)


def _jwt(*roles: str, key: dict = TEST_KEY, kid: str = "test-kid",
         **claim_overrides: Any) -> str:
    now = time.time()
    payload: dict[str, Any] = {
        "iss": ISSUER, "aud": AUDIENCE, "sub": "user-42",
        "exp": now + 300, "iat": now - 30,
        ROLE_CLAIM: {role: {"agent-meta": "agent-meta"} for role in roles},
    }
    payload.update(claim_overrides)
    return make_jwt(payload, key=key, kid=kid)


@contextlib.contextmanager
def _running_server(tmp_path: Path, *, validator: Any = _UNSET,
                    break_glass: bool = True,
                    registry: Any = None) -> Any:
    """Start a real server; ``validator=_UNSET`` keeps OIDC disabled."""
    registry = registry if registry is not None else _registry(tmp_path / "state")
    admin_token = fleet_server.new_token()
    server = fleet_server.FleetHTTPServer(
        (LOOPBACK, 0), fleet_server.FleetHandler, registry=registry,
        broker=fleet_server.CommandBroker(registry.audit),
        admin_token=admin_token, ui_path=SERVER_UI,
        oidc_validator=None if validator is _UNSET else validator,
        break_glass_token=break_glass)
    thread = threading.Thread(target=server.serve_forever,
                              kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield server, admin_token, registry
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _http(server: Any, method: str, path: str, *, token: str | None = None,
          body: Any = None,
          timeout: float = 6.0) -> tuple[int, dict, bytes]:
    """Send one request and return ``(status, lowercase headers, raw body)``."""
    connection = http.client.HTTPConnection(
        LOOPBACK, server.server_address[1], timeout=timeout)
    payload = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload else {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    try:
        connection.request(method, path, body=payload, headers=headers)
        response = connection.getresponse()
        return (response.status,
                {name.lower(): value for name, value in response.getheaders()},
                response.read())
    finally:
        connection.close()


def _error_code(raw: bytes) -> str:
    return json.loads(raw.decode("utf-8"))["error"]["code"]


def _audit_records(registry: Any) -> list[dict]:
    path = registry.state_dir / "audit.log"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _enrolled_registry(state_dir: Path) -> Any:
    registry = _registry(state_dir)
    _token, instance_id, _deadline = registry.issue(NAME)
    registry.enroll(instance_id, {"name": NAME, "prefix": PREFIX,
                                  "agent_meta_version": VERSION})
    registry.heartbeat(instance_id, dict(STATUS))
    registry.instance_id = instance_id  # test accessor
    return registry


# --------------------------------------------------------------------------- #
# AC 1 / AC 8: OIDC disabled keeps the historical token-only behaviour        #
# --------------------------------------------------------------------------- #


def test_oidc_disabled_keeps_token_only_behaviour(tmp_path: Path) -> None:
    with _running_server(tmp_path) as (server, admin_token, _registry_obj):
        status, _headers, _raw = _http(server, "GET", "/api/instances",
                                      token=admin_token)
        assert status == 200
        # A perfectly valid JWT grants nothing while OIDC is off.
        status, headers, raw = _http(server, "GET", "/api/instances",
                                    token=_jwt("fleet-admin"))
        assert status == 401
        assert headers.get("www-authenticate") == "Bearer"
        assert _error_code(raw) == "invalid_token"
        # Dashboard HTML stays public, /v1/* stays on instance tokens.
        assert _http(server, "GET", "/")[0] == 200
        assert _http(server, "GET", "/v1/poll")[0] == 401


# --------------------------------------------------------------------------- #
# AC 2: a fleet-admin JWT can do everything the admin token can               #
# --------------------------------------------------------------------------- #


def test_admin_jwt_equals_admin_token(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, admin_token, _):
        for request in (("GET", "/api/instances", None),):
            method, path, body = request
            token_status, token_headers, token_raw = _http(
                server, method, path, token=admin_token, body=body)
            jwt_status, jwt_headers, jwt_raw = _http(
                server, method, path, token=_jwt("fleet-admin"), body=body)
            assert token_status == jwt_status == 200
            # /api/instances carries a wall-clock server_time, so two
            # sequential requests can straddle a second boundary. Compare the
            # parsed bodies without that volatile field.
            token_body = json.loads(token_raw)
            jwt_body = json.loads(jwt_raw)
            token_body.pop("server_time", None)
            jwt_body.pop("server_time", None)
            assert token_body == jwt_body
            del token_headers, jwt_headers
        # Same error for a write command against an unknown instance: the JWT
        # passed exactly the same authorization points as the admin token.
        command = {"type": "trigger-sync", "args": {}}
        token_status, _h, token_raw = _http(
            server, "POST", "/api/instances/inst_missing/commands",
            token=admin_token, body=command)
        jwt_status, _h, jwt_raw = _http(
            server, "POST", "/api/instances/inst_missing/commands",
            token=_jwt("fleet-admin"), body=command)
        assert token_status == jwt_status == 404
        assert _error_code(token_raw) == _error_code(jwt_raw) == "unknown_route"


# --------------------------------------------------------------------------- #
# AC 3: role ladder on reads and commands                                     #
# --------------------------------------------------------------------------- #


def test_viewer_reads_get_but_no_commands(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, _):
        viewer = _jwt("fleet-viewer")
        assert _http(server, "GET", "/api/instances", token=viewer)[0] == 200
        # GET reads are open to every level; the command route is not.
        assert _http(server, "GET", "/api/commands/cmd_unknown", token=viewer)[0] == 404
        for command in ({"type": "get-logs", "args": {}},
                        {"type": "trigger-sync", "args": {}}):
            status, _headers, raw = _http(
                server, "POST", "/api/instances/inst_x/commands",
                token=viewer, body=command)
            assert status == 403, command
            assert _error_code(raw) == "insufficient_role"


def test_operator_runs_reads_but_not_writes(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, _):
        operator = _jwt("fleet-operator")
        status, _headers, raw = _http(
            server, "POST", "/api/instances/inst_missing/commands",
            token=operator, body={"type": "get-logs", "args": {}})
        assert status == 404 and _error_code(raw) == "unknown_route"
        status, _headers, raw = _http(
            server, "POST", "/api/instances/inst_missing/commands",
            token=operator, body={"type": "trigger-sync", "args": {}})
        assert status == 403 and _error_code(raw) == "insufficient_role"


def test_admin_jwt_passes_the_write_gate_chain(tmp_path: Path) -> None:
    registry = _enrolled_registry(tmp_path / "state")
    with _running_server(tmp_path, validator=_validator(),
                         registry=registry) as (server, admin_token, _):
        command = {"type": "trigger-sync", "args": {}}
        path = f"/api/instances/{registry.instance_id}/commands"
        for token in (_jwt("fleet-admin"), admin_token):
            status, _headers, raw = _http(server, "POST", path,
                                         token=token, body=command)
            assert status == 428, "the write gate must demand a nonce"
            assert _error_code(raw) == "confirmation_required"


def test_unknown_role_gets_403_insufficient_role(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, _):
        status, _headers, raw = _http(server, "GET", "/api/instances",
                                     token=_jwt("some-other-role"))
        assert status == 403
        assert _error_code(raw) == "insufficient_role"


# --------------------------------------------------------------------------- #
# AC 4: distinct error codes for expired / wrong audience / wrong issuer     #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("overrides,code", [
    ({"exp": time.time() - 300}, "jwt_expired"),
    ({"aud": "another-client"}, "jwt_audience_mismatch"),
    ({"iss": "https://evil.test"}, "jwt_issuer_mismatch"),
])
def test_jwt_errors_have_distinct_codes(tmp_path: Path, overrides: dict,
                                       code: str) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, _):
        status, headers, raw = _http(server, "GET", "/api/instances",
                                    token=_jwt("fleet-admin", **overrides))
        assert status == 401
        assert headers.get("www-authenticate") == "Bearer"
        assert _error_code(raw) == code


def test_garbage_token_is_invalid_token(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, _):
        for token in ("", "not-a-jwt", "a.b.c"):
            status, _headers, raw = _http(server, "GET", "/api/instances",
                                         token=token)
            assert status == 401
            assert _error_code(raw) == "invalid_token"


# --------------------------------------------------------------------------- #
# AC 5: unknown kid -> exactly one refresh, then reject                       #
# --------------------------------------------------------------------------- #


def test_unknown_kid_refreshes_jwks_exactly_once(tmp_path: Path) -> None:
    calls: list[int] = []

    def refresh() -> dict:
        calls.append(1)
        return make_jwks(jwk(TEST_KEY))

    with _running_server(tmp_path, validator=_validator(refresh=refresh)) as (
            server, _token, _):
        status, _headers, raw = _http(server, "GET", "/api/instances",
                                     token=_jwt("fleet-admin", kid="rotated-kid"))
        assert status == 401
        assert _error_code(raw) == "invalid_token"
        assert calls == [1]


# --------------------------------------------------------------------------- #
# AC 6: audit carries no token and no claim dump                              #
# --------------------------------------------------------------------------- #


def test_audit_has_no_token_and_no_claims(tmp_path: Path) -> None:
    tokens = {
        "ok": _jwt("fleet-viewer"),
        "expired": _jwt("fleet-admin", exp=time.time() - 300),
        "audience": _jwt("fleet-admin", aud="another-client"),
        "issuer": _jwt("fleet-admin", iss="https://evil.test"),
        "garbage": "not-a-jwt",
        "no-role": _jwt(),
    }
    with _running_server(tmp_path, validator=_validator()) as (server, _token, registry):
        for token in tokens.values():
            _http(server, "GET", "/api/instances", token=token)
        text = (registry.state_dir / "audit.log").read_text(encoding="utf-8")
        for token in tokens.values():
            assert token not in text
        assert "user-42" not in text, "the subject claim must not be logged raw"
        assert '"agent-meta"' not in text, "role-claim values must not be logged"
        assert "eyJ" not in text, "no JWT segment may reach the audit log"
        records = [record for record in _audit_records(registry)
                   if record.get("event") == "auth_oidc"]
        assert {record["outcome"] for record in records} == {"ok", "denied"}
        for record in records:
            assert set(record) == {"ts", "side", "event", "outcome", "instance_id",
                                   "command_id", "command", "actor", "detail"}
            assert record["instance_id"] is None and record["command_id"] is None
            assert "claims" not in record["detail"]


def _ok_records(registry: Any) -> list[dict]:
    return [record for record in _audit_records(registry)
            if record["event"] == "auth_oidc" and record["outcome"] == "ok"]


def test_successful_reads_are_audited_once_but_every_post(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, _token, registry):
        admin = _jwt("fleet-admin")
        for _ in range(5):
            _http(server, "GET", "/api/instances", token=admin)
        for _ in range(2):
            _http(server, "POST", "/api/instances/x/commands", token=admin,
                  body={"type": "get-logs"})
        assert len(_ok_records(registry)) == 3
        # Another subject or level is a new identity and gets its own line.
        _http(server, "GET", "/api/instances", token=_jwt("fleet-admin", sub="other"))
        _http(server, "GET", "/api/instances", token=_jwt("fleet-viewer"))
        assert len(_ok_records(registry)) == 5


def test_audit_ok_is_due_again_after_the_interval(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _running_server(tmp_path) as (server, _token, _registry_obj):
        now = [1000.0]
        monkeypatch.setattr(fleet_server, "time",
                            types.SimpleNamespace(monotonic=lambda: now[0]))
        assert server.audit_ok_due("a:3")
        now[0] += fleet_server.AUDIT_OK_INTERVAL - 1
        assert not server.audit_ok_due("a:3")
        now[0] += 1
        assert server.audit_ok_due("a:3")
        monkeypatch.undo()


# --------------------------------------------------------------------------- #
# Break-glass semantics                                                      #
# --------------------------------------------------------------------------- #


def test_break_glass_token_can_be_disabled(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator(),
                         break_glass=False) as (server, admin_token, _):
        status, _headers, raw = _http(server, "GET", "/api/instances",
                                     token=admin_token)
        assert status == 401 and _error_code(raw) == "invalid_token"
        assert _http(server, "GET", "/api/instances",
                     token=_jwt("fleet-admin"))[0] == 200


def test_break_glass_token_is_default(tmp_path: Path) -> None:
    with _running_server(tmp_path, validator=_validator()) as (server, admin_token, _):
        assert _http(server, "GET", "/api/instances", token=admin_token)[0] == 200


# --------------------------------------------------------------------------- #
# serve --config wiring                                                      #
# --------------------------------------------------------------------------- #


def test_serve_with_enabled_oidc_missing_issuer_exits_1(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "project.yaml"
    config.write_text("auth:\n  oidc:\n    enabled: true\n", encoding="utf-8")
    state_dir = tmp_path / "state"
    assert fleet_server.main(["serve", "--state-dir", str(state_dir),
                              "--port", "0",
                              "--config", str(config)]) == 1
    err = capsys.readouterr().err
    assert "config_invalid" in err and "issuer" in err
    assert not state_dir.exists(), "config refusal must precede state creation"


def test_serve_with_invalid_auth_config_exits_1(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "project.yaml"
    config.write_text("auth:\n  oidc:\n    enabled: 'yes'\n", encoding="utf-8")
    assert fleet_server.main(["serve", "--state-dir", str(tmp_path / "state"),
                              "--port", "0", "--config", str(config)]) == 1
    assert "config_invalid" in capsys.readouterr().err


def test_serve_warns_masked_when_logout_discovery_fails(
        tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    validator = _validator()
    validator.end_session_error = "idp\x1bdown"

    def stop(_state_dir: Path) -> None:
        raise SystemExit(0)  # stop before binding

    monkeypatch.setattr(fleet_server, "build_oidc_validator", lambda _c: validator)
    monkeypatch.setattr(fleet_server, "ensure_no_serve_running", stop)
    config = tmp_path / "project.yaml"
    config.write_text("auth:\n  oidc:\n    enabled: true\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        fleet_server.main(["serve", "--state-dir", str(tmp_path / "state"),
                           "--port", "0", "--config", str(config)])
    assert ("end_session_endpoint discovery failed: idp\\x1bdown"
            in capsys.readouterr().err)


def test_serve_without_config_flag_keeps_oidc_off(tmp_path: Path) -> None:
    # The parser default is None; only an explicit --config reads auth.
    args = fleet_server.build_parser().parse_args(["serve"])
    assert args.config is None
