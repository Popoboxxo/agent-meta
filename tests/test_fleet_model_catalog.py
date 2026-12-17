"""Fleet model-catalog route and refresh command (#1609, spec IC-6).

Covers AC7 of ``docs/specs/2026-12-17-model-catalog-hotload-1609-spec.md``
(Rev. 3):

* ``GET /api/model-catalog[?instance=<id>]`` answers
  ``{catalog, instances, generated_at}`` from the heartbeats the fleet server
  already holds, filters by instance and answers ``404 unknown_instance`` for
  an unknown id (the fleet never fetches provider catalogs itself, D4).
* the route requires viewer level 2 (dashboard token or OIDC), the write
  command ``refresh-models`` requires admin level 3.
* the ``refresh-models`` gate chain runs in the binding order
  role → write token → tombstone → ``write_disabled`` → ``instance_offline``
  → ``confirmation_required`` (fresh nonce in the 428 body).
* a confirmed command is delivered through ``/v1/poll``, acknowledged with
  ``accepted`` and closed with a terminal ``ok`` ack through ``/v1/ack``.

Design notes: every server binds ``127.0.0.1:0`` and shuts down in a
``finally``; all payloads are synthetic fixtures (no production data), no
network access beyond loopback, no provider catalog is fetched here.
"""

from __future__ import annotations

import datetime
import json
import threading
import time
from pathlib import Path
from typing import Any

from tests.test_fleet_server import (  # noqa: E402 - helper reuse, no fixtures
    Clock,
    ENROLL_BODY,
    NAME,
    _error_code,
    _http,
    _registry,
    _running_server,
    _status_payload,
)

LOOPBACK_WAIT_SECONDS = 5.0
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

CATALOG_ROW = {
    "provider": "Opencode",
    "source": "modelsdev",
    "count": 7,
    "fetched_at": "2026-12-17T10:00:00Z",
    "catalog_version": "abcdef123456",
}
REFRESH_BODY = {"type": "refresh-models", "args": {"provider": "Opencode"}}


# --------------------------------------------------------------------------- #
# Fixtures                                                                    #
# --------------------------------------------------------------------------- #


def _status(*, allow_write: bool = False, catalog: Any = ...,
            name: str = NAME) -> dict:
    """A ``fleet-status-v1`` heartbeat body, optionally with a catalog summary."""
    payload = _status_payload(name=name)
    payload["allow_remote_write"] = allow_write
    if catalog is not ...:
        payload["model_catalog"] = catalog
    return payload


def _make_instance(registry: Any, *, allow_write: bool = True,
                   catalog: Any = ..., name: str = NAME) -> tuple[str, str]:
    """Create, enroll and heartbeat one instance; returns ``(token, instance_id)``."""
    token, instance_id, _deadline = registry.issue(name)
    registry.enroll(instance_id, dict(ENROLL_BODY, name=name))
    registry.heartbeat(instance_id, _status(allow_write=allow_write,
                                            catalog=catalog, name=name))
    return token, instance_id


def _install_fake_oidc(server: Any, *, level: int) -> None:
    """Replace the OIDC validator with a stub granting exactly ``level``."""
    from lib.fleet_auth import Access

    class _Validator:
        def verify(self, token: str) -> dict:
            return {"sub": f"fixture-subject-{token}"}

        def access(self, claims: Any) -> Any:
            return Access(level=level, roles=("viewer",))

    server.oidc_validator = _Validator()
    server.break_glass_token = False


# --------------------------------------------------------------------------- #
# HTTP helpers                                                                #
# --------------------------------------------------------------------------- #


def _commands_path(instance_id: str) -> str:
    return f"/api/instances/{instance_id}/commands"


def _post_command(server: Any, admin_token: str, instance_id: str, body: Any, *,
                  headers: dict[str, str] | None = None) -> tuple[int, dict, bytes]:
    return _http(server, "POST", _commands_path(instance_id), token=admin_token,
                 body=body, headers=headers)


def _poll_command(server: Any, instance_token: str, *,
                  timeout: float = LOOPBACK_WAIT_SECONDS) -> dict:
    """Long-poll until the pending command is delivered, then ack ``accepted``."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, _headers, raw = _http(server, "GET", "/v1/poll?wait=1",
                                      token=instance_token)
        if status == 200:
            commands = json.loads(raw).get("commands") or []
            if commands:
                command = commands[0]
                ack = {"command_id": command["command_id"], "status": "accepted"}
                assert _http(server, "POST", "/v1/ack", token=instance_token,
                             body=ack)[0] == 200
                return command
        elif status != 204:
            raise AssertionError(f"unexpected poll answer {status}: {raw[:200]!r}")
    raise AssertionError("the command was never delivered over /v1/poll")


def _run_confirmed_command(server: Any, admin_token: str, instance_token: str,
                           instance_id: str, body: dict, *,
                           result: dict | None = None) -> tuple[int, dict, dict]:
    """Drive one write command through the full gate chain and both acks.

    Returns ``(dashboard_status, dashboard_body, delivered_command)``.
    """
    status, _headers, raw = _post_command(server, admin_token, instance_id, body)
    assert status == 428, (status, raw)  # a fresh nonce is always required first
    nonce = json.loads(raw)["confirm_nonce"]
    confirmed = dict(body, confirm_nonce=nonce)

    outcome: dict[str, Any] = {}

    def _post() -> None:
        outcome["response"] = _post_command(server, admin_token, instance_id,
                                            confirmed)

    worker = threading.Thread(target=_post, daemon=True)
    worker.start()
    try:
        command = _poll_command(server, instance_token)
        worker.join(timeout=LOOPBACK_WAIT_SECONDS)
        assert not worker.is_alive(), "the dashboard request did not return"
        dashboard_status, _headers, raw = outcome["response"]
        final = {"command_id": command["command_id"], "status": "ok",
                 "result": result if result is not None else {}}
        assert _http(server, "POST", "/v1/ack", token=instance_token,
                     body=final)[0] == 200
    finally:
        worker.join(timeout=LOOPBACK_WAIT_SECONDS)
    return dashboard_status, json.loads(raw), command


# --------------------------------------------------------------------------- #
# GET /api/model-catalog                                                      #
# --------------------------------------------------------------------------- #


def test_model_catalog_route_aggregates_heartbeat_summaries(tmp_path: Path) -> None:
    """``catalog`` + ``instances`` come from the stored heartbeats, no provider fetch."""
    registry = _registry(tmp_path / "state", Clock())
    _token_a, id_a = _make_instance(registry, catalog=[dict(CATALOG_ROW)])
    _token_b, id_b = _make_instance(
        registry, name="second-gauge",
        catalog=[dict(CATALOG_ROW, provider="Claude", source="static", count=1)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, headers, raw = _http(server, "GET", "/api/model-catalog",
                                     token=admin_token)

    assert status == 200
    assert headers["content-type"] == "application/json; charset=utf-8"
    body = json.loads(raw)
    assert set(body) == {"catalog", "instances", "generated_at"}
    datetime.datetime.strptime(body["generated_at"], ISO_FORMAT)
    assert {row["instance_id"] for row in body["instances"]} == {id_a, id_b}
    by_instance = {row["instance_id"]: row["model_catalog"]
                   for row in body["instances"]}
    assert by_instance[id_a] == [dict(CATALOG_ROW)]
    assert by_instance[id_b] == [dict(CATALOG_ROW, provider="Claude",
                                      source="static", count=1)]
    providers = {row["provider"]: row for row in body["catalog"]}
    assert set(providers) == {"Opencode", "Claude"}
    assert providers["Opencode"] == CATALOG_ROW
    assert all(set(row) == {"provider", "source", "count", "fetched_at",
                            "catalog_version"} for row in body["catalog"])


def test_model_catalog_route_filters_by_instance_and_404s_unknown(
        tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token_a, _id_a = _make_instance(registry, catalog=[dict(CATALOG_ROW)])
    _token_b, id_b = _make_instance(registry, name="second-gauge",
                                    catalog=[dict(CATALOG_ROW, provider="Claude")])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(
            server, "GET", f"/api/model-catalog?instance={id_b}", token=admin_token)
        assert status == 200
        body = json.loads(raw)
        assert [row["instance_id"] for row in body["instances"]] == [id_b]
        assert [row["provider"] for row in body["catalog"]] == ["Claude"]

        status, _headers, raw = _http(
            server, "GET", "/api/model-catalog?instance=inst_00000000000000aa",
            token=admin_token)
        assert status == 404
        assert _error_code(raw) == "unknown_instance"

        # An explicit but empty filter is unknown too, never "list everything".
        status, _headers, raw = _http(server, "GET", "/api/model-catalog?instance=",
                                      token=admin_token)
        assert status == 404
        assert _error_code(raw) == "unknown_instance"


def test_model_catalog_route_keeps_newest_summary_per_provider(
        tmp_path: Path) -> None:
    """Two instances reporting one provider: the newer ``fetched_at`` wins."""
    registry = _registry(tmp_path / "state", Clock())
    _token_a, _id_a = _make_instance(
        registry, name="a-gauge",
        catalog=[dict(CATALOG_ROW, count=2, fetched_at="2026-12-17T09:00:00Z")])
    _token_b, _id_b = _make_instance(
        registry, name="b-gauge",
        catalog=[dict(CATALOG_ROW, count=9, fetched_at="2026-12-17T11:00:00Z")])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", "/api/model-catalog",
                                      token=admin_token)

    assert status == 200
    assert json.loads(raw)["catalog"] == [
        dict(CATALOG_ROW, count=9, fetched_at="2026-12-17T11:00:00Z")]


def test_model_catalog_route_defaults_missing_summary_to_empty_list(
        tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry)  # no model_catalog key

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", "/api/model-catalog",
                                      token=admin_token)

    assert status == 200
    body = json.loads(raw)
    assert body["instances"] == [{"instance_id": instance_id, "model_catalog": []}]
    assert body["catalog"] == []


def test_model_catalog_route_requires_viewer_level_two(tmp_path: Path) -> None:
    """OIDC level 1 is refused, level 2 reads the route (issue #1518 ladder)."""
    registry = _registry(tmp_path / "state", Clock())
    _token, _instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, _admin_token):
        _install_fake_oidc(server, level=1)
        status, _headers, raw = _http(server, "GET", "/api/model-catalog",
                                      token="opaque-jwt")
        assert status == 403
        assert _error_code(raw) == "insufficient_role"

        _install_fake_oidc(server, level=2)
        assert _http(server, "GET", "/api/model-catalog",
                     token="opaque-jwt")[0] == 200


# --------------------------------------------------------------------------- #
# POST /api/instances/<id>/commands with type refresh-models                  #
# --------------------------------------------------------------------------- #


def test_refresh_models_requires_admin_level_three(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, _admin_token):
        _install_fake_oidc(server, level=2)
        status, _headers, raw = _post_command(server, "opaque-jwt", instance_id,
                                              REFRESH_BODY)
        assert status == 403
        assert _error_code(raw) == "insufficient_role"


def test_refresh_models_gate_write_token_comes_before_the_rest(
        tmp_path: Path) -> None:
    """A configured write token is required (401) even when writes are disabled."""
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, allow_write=False,
                                         catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        server.write_token = "fixture-write-token"
        status, _headers, raw = _post_command(server, admin_token, instance_id,
                                              REFRESH_BODY)
        assert status == 401
        assert _error_code(raw) == "write_reauth_required"

        status, _headers, raw = _post_command(
            server, admin_token, instance_id, REFRESH_BODY,
            headers={"X-Fleet-Write-Token": "fixture-write-token"})
        assert status == 403
        assert _error_code(raw) == "write_disabled"


def test_refresh_models_gate_instance_revoked(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])
    registry.revoke(instance_id, "server")

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _post_command(server, admin_token, instance_id,
                                              REFRESH_BODY)
    assert status == 403
    assert _error_code(raw) == "instance_revoked"


def test_refresh_models_gate_write_disabled_and_instance_offline(
        tmp_path: Path) -> None:
    clock = Clock()
    registry = _registry(tmp_path / "state", clock)
    _token, instance_id = _make_instance(registry, allow_write=False,
                                         catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _post_command(server, admin_token, instance_id,
                                              REFRESH_BODY)
        assert status == 403
        assert _error_code(raw) == "write_disabled"

        registry.heartbeat(instance_id, _status(allow_write=True,
                                                catalog=[dict(CATALOG_ROW)]))
        clock.advance(10_000)  # far beyond 10 x the heartbeat interval
        status, _headers, raw = _post_command(server, admin_token, instance_id,
                                              REFRESH_BODY)
        assert status == 409
        assert _error_code(raw) == "instance_offline"


def test_refresh_models_requires_a_fresh_confirmation_nonce(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _post_command(server, admin_token, instance_id,
                                              REFRESH_BODY)
        assert status == 428
        body = json.loads(raw)
        assert body["error"]["code"] == "confirmation_required"
        assert isinstance(body["confirm_nonce"], str) and body["confirm_nonce"]
        assert body["expires_in"] > 0

        # A wrong nonce issues a fresh one instead of enqueueing anything.
        status, _headers, raw = _post_command(
            server, admin_token, instance_id,
            dict(REFRESH_BODY, confirm_nonce="not-the-nonce"))
        assert status == 428
        assert json.loads(raw)["confirm_nonce"] != body["confirm_nonce"]


def test_refresh_models_confirmed_command_is_delivered_and_acked(
        tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    instance_token, instance_id = _make_instance(
        registry, catalog=[dict(CATALOG_ROW)])
    ack_result = {"provider": "Opencode", "source": "modelsdev", "count": 7,
                  "error": None}

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, body, command = _run_confirmed_command(
            server, admin_token, instance_token, instance_id, REFRESH_BODY,
            result=ack_result)

    assert status == 202
    assert body["type"] == "refresh-models"
    assert body["state"] == "accepted"
    assert command["type"] == "refresh-models"
    assert command["args"] == {"provider": "Opencode"}
    assert set(command) == {"command_id", "type", "args", "issued_at", "expires_at"}


def test_refresh_models_accepts_a_null_provider(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    instance_token, instance_id = _make_instance(
        registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        _status_code, _body, command = _run_confirmed_command(
            server, admin_token, instance_token, instance_id,
            {"type": "refresh-models", "args": {"provider": None}})

    assert command["args"] == {"provider": None}


def test_unknown_command_type_stays_a_400(tmp_path: Path) -> None:
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _post_command(
            server, admin_token, instance_id,
            {"type": "refresh-model", "args": {"provider": None}})
    assert status == 400
    assert _error_code(raw) == "unknown_command"


def test_instance_row_keeps_the_catalog_summary(tmp_path: Path) -> None:
    """The additive field does not disturb the existing instance route."""
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", f"/api/instances/{instance_id}",
                                      token=admin_token)

    assert status == 200
    row = json.loads(raw)
    assert row["status"]["model_catalog"] == [dict(CATALOG_ROW)]
    assert row["liveness"] == "online"


# --------------------------------------------------------------------------- #
# Error summaries on the route (RVW3-1609-01)                                 #
# --------------------------------------------------------------------------- #


def _seed_catalog(registry: Any, instance_id: str, catalog: list[dict]) -> None:
    """Overwrite the stored summary directly.

    Heartbeats are schema-validated, so an over-long or non-scalar ``error``
    cannot arrive over the wire today. The route still has to survive a
    ``registry.json`` written before that field existed — exactly this state.
    """
    registry._instances[instance_id]["status"]["model_catalog"] = catalog


def test_model_catalog_route_passes_the_optional_error_through(
        tmp_path: Path) -> None:
    """A source failure reported by the instance stays visible (and is capped)."""
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])
    _seed_catalog(registry, instance_id, [
        dict(CATALOG_ROW, count=0, error="modelsdev: payload-unavailable"),
        dict(CATALOG_ROW, provider="Claude", count=0, error="e" * 500),
    ])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", "/api/model-catalog",
                                      token=admin_token)

    assert status == 200
    rows = {row["provider"]: row
            for row in json.loads(raw)["instances"][0]["model_catalog"]}
    assert rows["Opencode"]["error"] == "modelsdev: payload-unavailable"
    assert rows["Claude"]["error"] == "e" * 200


def test_model_catalog_route_drops_a_non_string_error(tmp_path: Path) -> None:
    """A tampered registry entry cannot smuggle a non-scalar into the route."""
    registry = _registry(tmp_path / "state", Clock())
    _token, instance_id = _make_instance(registry, catalog=[dict(CATALOG_ROW)])
    _seed_catalog(registry, instance_id, [
        dict(CATALOG_ROW, error={"code": "modelsdev"})])

    with _running_server(tmp_path, registry=registry) as (server, admin_token):
        status, _headers, raw = _http(server, "GET", "/api/model-catalog",
                                      token=admin_token)

    assert status == 200
    row = json.loads(raw)["instances"][0]["model_catalog"][0]
    assert "error" not in row
    assert row == CATALOG_ROW
