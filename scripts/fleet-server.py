#!/usr/bin/env python3
"""agent-meta fleet server: registry, enrollment, HTTP(S) API, operator CLI.

Plan tasks 7 to 10 of ``SPEC-FLEET-SERVER-2026-10-23``: registry (IC-8),
enrollment/rotation/revocation (IC-10), operator CLI (IC-6), command broker and
HTTP endpoints (IC-7), TLS transport with connection limits (IC-11/12/13).
Tokens live in the registry only as ``sha256:<hex>`` hashes and are compared
only via ``token_matches`` (A5, AC-49); plaintext leaves the process only
through a private ``--out`` file (0600 from birth, ``O_EXCL``).

Deliberate deviation from the IC-7 route table: an unauthenticated
``GET /healthz`` exists for container health checks. It is the smallest
possible surface -- it reads no registry state, needs no token and works before
any instance enrolls.
"""

from __future__ import annotations

import argparse
import datetime
import functools
import hashlib
import hmac
import io
import json
import os
import secrets
import signal
import ssl
import sys
import threading
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

try:
    import fcntl
except ImportError:  # non-POSIX: only the pid check guards the state dir
    fcntl = None

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import fleet_protocol
from lib.fleet_auth import (FleetAuthError, OidcValidator, build_oidc_validator,
                            load_auth_config, logout_location)
from lib.fleet_protocol import (
    AuditLog, FleetProtocolError, cert_fingerprint, cleanup_private_temps,
    create_private_file, hash_token, new_token, private_temp_path, read_secret_file,
    token_matches,
)
from lib.io import load_yaml_file
from lib.model_catalog import load_framework_model_sources, resolve_model_catalog_config

MAX_INSTANCES = 256             # coupled to the connection limit (IC-11)
RESERVED_SLOTS = 32             # kept free for /api/*, heartbeat, ack, enroll
REGISTRY_SCHEMA, INSTANCES_SCHEMA = "fleet-registry-v1", "fleet-instances-v1"
STATE_DIR_DEFAULT = "~/.agent-meta-fleet"
SERVE_PID_FILE, REGISTRY_FILE = "serve.pid", "registry.json"
SERVE_LOCK_FILE = "serve.lock"
AUDIT_FILE, ADMIN_TOKEN_FILE = "audit.log", "admin.token"
DEFAULT_ENROLL_HOURS, DEFAULT_GRACE_HOURS = 24, 24
DEFAULT_HEARTBEAT_INTERVAL = 30
FLUSH_INTERVAL = 60.0           # heartbeat batching window (IC-8)
LIVENESS_ONLINE_FACTOR, LIVENESS_STALE_FACTOR = 2.5, 10.0
QUEUE_LIMIT, MAX_COMMANDS = 16, 1000                      # broker/transport (IC-11)
QUEUE_TTL, DELIVERED_TTL, ACCEPTED_TTL, RETENTION = 60.0, 60.0, 330.0, 600.0
POLL_MAX_WAIT, POLL_BATCH, DASHBOARD_WAIT = 25.0, 4, 20.0
NONCE_TTL = 60                  # confirmation nonce lifetime in seconds (IC-14)
INSTANCE_BODY_LIMIT, DASHBOARD_BODY_LIMIT = 1 << 20, 64 << 10
REQUEST_DEADLINE, HANDLER_TIMEOUT, PREAUTH_LIMIT = 10.0, 35.0, 8
AUDIT_OK_INTERVAL, AUDIT_OK_KEYS = 900, 1024  # one "auth_oidc ok" line per read identity
TERMINAL_STATES = frozenset({"ok", "error", "rejected", "expired"})
ACK_TRANSITIONS = {"delivered": ("accepted", "ok", "error", "rejected"),
                   "accepted": ("ok", "error")}
COMMAND_KEYS = ("command_id", "instance_id", "type", "state", "result", "error",
                "created_at", "updated_at")
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "connect-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'none'")
LOGGED_OUT_PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent-meta Fleet</title></head><body>
<p>Abgemeldet. Die Sitzung beim Identity-Provider kann weiterbestehen, wenn er keine \
Abmeldung unterstützt.</p>
<p><a href="/">Zur Anmeldung</a></p>
</body></html>
""".encode("utf-8")
ERROR_STATUS = {"invalid_token": 401, "instance_revoked": 403, "enroll_expired": 403,
                "unknown_route": 404, "unknown_instance": 404, "not_enrolled": 409,
                "instance_offline": 409, "schema_invalid": 400, "unknown_command": 400,
                "payload_too_large": 413, "busy": 503, "queue_full": 503,
                "write_reauth_required": 401, "write_disabled": 403,
                "confirmation_required": 428, "command_timeout": 504,
                "insufficient_role": 403, "cross_origin": 403, "jwt_expired": 401,
                "jwt_issuer_mismatch": 401, "jwt_audience_mismatch": 401,
                "internal_error": 500}
stamp_now = fleet_protocol.utc_now_iso
_BUSY_BODY = b'{"error":{"code":"busy","message":"connection limit reached"}}'
_BUSY_RESPONSE = (
    b"HTTP/1.0 503 Service Unavailable\r\nContent-Type: application/json; charset=utf-8\r\n"
    b"Content-Length: " + str(len(_BUSY_BODY)).encode("ascii")
    + b"\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\n"
    b"Connection: close\r\n\r\n" + _BUSY_BODY)


class RegistryError(Exception):
    """Registry/CLI failure carrying a stable ``code`` (maps to exit code 1)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class SecurityRefusal(RuntimeError):
    """Fail-closed refusal that maps to exit code 2 (IC-6)."""


def ensure_state_dir(path: Path) -> None:
    """Create ``path`` with 0700 or refuse an insecure existing dir (IC-8, exit 2)."""
    if path.is_dir():
        if path.stat().st_mode & 0o077:
            raise SecurityRefusal(f"state directory {path} is accessible by group/other; "
                                  f"run: chmod 700 {path}")
        return
    if path.exists():
        raise RegistryError("state_dir_invalid", f"not a directory: {path}")
    try:
        os.mkdir(path, 0o700)
    except FileExistsError:
        ensure_state_dir(path)


def _iso_from_epoch(epoch: float) -> str:
    """Return ``YYYY-MM-DDTHH:MM:SSZ`` for a POSIX timestamp."""
    moment = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(value: object) -> float | None:
    """Parse an ISO-8601 ``Z`` timestamp to a POSIX timestamp, else ``None``."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return parsed.replace(tzinfo=datetime.timezone.utc).timestamp()


def _positive_int(value: object, fallback: int) -> int:
    """Return ``value`` when it is a positive int, else ``fallback``."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return fallback
    return value


class Registry:
    """Authoritative in-memory registry, atomically persisted to ``registry.json`` (IC-8)."""

    def __init__(self, state_dir: Path, audit: AuditLog,
                 clock: Callable[[], float] = time.time) -> None:
        self.state_dir, self.audit, self._clock = Path(state_dir), audit, clock
        self._lock, self._instances, self._last_save = threading.RLock(), {}, 0.0
        ensure_state_dir(self.state_dir)
        cleanup_private_temps(self.state_dir, (REGISTRY_FILE, AUDIT_FILE))
        self._load()

    def issue(self, name: str,
              enroll_hours: int = DEFAULT_ENROLL_HOURS) -> tuple[str, str, str]:
        """Issue a token; returns ``(token, instance_id, deadline)`` (IC-8/IC-10)."""
        cleaned = name.strip()
        if not cleaned:
            raise RegistryError("name_invalid", "instance name must not be empty")
        if enroll_hours <= 0:
            raise RegistryError("invalid_arguments", "--enroll-hours must be positive")
        with self._lock:
            now = self._clock()
            self._expire_due_locked(now)
            if len(self._instances) >= MAX_INSTANCES:
                raise RegistryError("registry_full", f"registry holds {MAX_INSTANCES} instances")
            # a tombstone releases the name: re-activation takes a fresh id (IC-10)
            for existing in self._instances.values():
                if existing.get("state") not in ("revoked", "expired") \
                        and existing.get("name") == cleaned:
                    raise RegistryError("name_conflict",
                                        f"an instance named {cleaned!r} already exists")
            instance_id, token = "inst_" + secrets.token_hex(8), new_token()
            deadline = _iso_from_epoch(now + enroll_hours * 3600)
            self._instances[instance_id] = {
                "name": cleaned, "state": "issued", "token_hash": hash_token(token),
                "pending_token_hash": None, "pending_until": None,
                "issued_at": _iso_from_epoch(now), "enroll_deadline": deadline,
                "enrolled_at": None, "revoked_at": None, "revoked_by": None,
                "last_heartbeat": None, "heartbeat_interval": DEFAULT_HEARTBEAT_INTERVAL,
                "status": None}
            self.audit.append("issue", outcome="ok", instance_id=instance_id, actor="cli",
                              detail=f"name={cleaned} deadline={deadline}")
            self.save(force=True)
            return token, instance_id, deadline

    def authenticate(self, token: str) -> tuple[str, dict[str, Any]]:
        """Resolve a token to ``(instance_id, entry copy)`` or raise (IC-10).

        The first use of a pending rotation token promotes it, dropping the old hash.
        """
        if not token:
            raise RegistryError("invalid_token", "missing token")
        with self._lock:
            self._expire_due_locked(self._clock())
            matched_id, matched_pending = None, False
            for instance_id, entry in self._instances.items():
                if token_matches(token, entry.get("token_hash") or ""):
                    matched_id = instance_id
                    break
                if token_matches(token, entry.get("pending_token_hash") or ""):
                    matched_id, matched_pending = instance_id, True
                    break
            if matched_id is None:
                raise RegistryError("invalid_token", "unknown or invalid token")
            entry = self._instances[matched_id]
            self._require_not_tombstone(entry)  # revoked/expired -> 403 (AC-12)
            if matched_pending:
                entry["token_hash"] = entry.get("pending_token_hash")
                entry["pending_token_hash"] = entry["pending_until"] = None
                self.audit.append("rotate_complete", outcome="ok",
                                  instance_id=matched_id, actor="instance")
                self.save(force=True)
            return matched_id, dict(entry)

    def enroll(self, instance_id: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """Activate an issued instance; idempotent while ``active`` (IC-10)."""
        errors = fleet_protocol.validate_payload("fleet-enroll-v1", body)
        if errors:
            raise RegistryError("schema_invalid", "; ".join(errors))
        reported = str(body.get("name", ""))
        with self._lock:
            now = self._clock()
            entry = self._entry_locked(instance_id)
            self._expire_due_locked(now)
            self._require_not_tombstone(entry)
            detail = "" if entry.get("name") == reported else (
                f"name_mismatch registry={entry.get('name')} reported={reported}")
            if entry.get("state") == "issued":
                entry["state"], entry["enrolled_at"] = "active", _iso_from_epoch(now)
                detail = detail or "first enrollment"
            else:  # idempotent re-enroll: prefix/version only, never the name
                status = entry.get("status")
                if isinstance(status, dict):
                    for key in ("prefix", "agent_meta_version"):
                        status[key] = str(body.get(key, status.get(key, "")))
                detail = detail or "re-enroll"
            self.audit.append("enroll", outcome="ok", instance_id=instance_id,
                              actor="instance", detail=detail)
            self.save(force=True)
            return {"instance_id": instance_id, "server_time": _iso_from_epoch(now),
                    "heartbeat_interval": _positive_int(
                        entry.get("heartbeat_interval"), DEFAULT_HEARTBEAT_INTERVAL),
                    "protocol": fleet_protocol.PROTOCOL_VERSION}

    def heartbeat(self, instance_id: str, status: Mapping[str, Any]) -> None:
        """Store the latest status payload and the server receive time (IC-11)."""
        errors = fleet_protocol.validate_payload("fleet-status-v1", status)
        if errors:
            raise RegistryError("schema_invalid", "; ".join(errors))
        with self._lock:
            now = self._clock()
            entry = self._entry_locked(instance_id)
            self._expire_due_locked(now)
            self._require_not_tombstone(entry)
            if entry.get("state") != "active":
                raise RegistryError("not_enrolled", "instance has not enrolled yet")
            entry["status"], entry["last_heartbeat"] = dict(status), _iso_from_epoch(now)
            entry["heartbeat_interval"] = _positive_int(
                status.get("heartbeat_interval"), DEFAULT_HEARTBEAT_INTERVAL)
            self.save()

    def rotate(self, instance_id: str, grace_hours: int = DEFAULT_GRACE_HOURS,
               immediate: bool = False) -> str:
        """Issue a successor token and return the plaintext exactly once (IC-10)."""
        if grace_hours <= 0:
            raise RegistryError("invalid_arguments", "grace hours must be positive")
        with self._lock:
            now = self._clock()
            entry = self._entry_locked(instance_id)
            self._expire_due_locked(now)
            self._require_not_tombstone(entry)
            token = new_token()
            if immediate:
                entry["token_hash"] = hash_token(token)
                entry["pending_token_hash"] = entry["pending_until"] = None
            else:
                entry["pending_token_hash"] = hash_token(token)
                entry["pending_until"] = _iso_from_epoch(now + grace_hours * 3600)
            detail = "immediate replacement" if immediate else f"grace={grace_hours}h"
            events = ("rotate_start", "rotate_complete") if immediate else ("rotate_start",)
            for event in events:
                self.audit.append(event, outcome="ok", instance_id=instance_id,
                                  actor="cli", detail=detail)
            self.save(force=True)
            return token

    def revoke(self, instance_id: str, by: str) -> None:
        """Revoke an instance, keeping the tombstone and its hash (IC-10, AC-12).

        Deliberate deviation from the IC-8 parenthetical: ``token_hash`` is kept
        (still never plaintext), so the next request of that instance resolves to
        the tombstone and answers 403 ``instance_revoked`` instead of 401.
        """
        with self._lock:
            entry = self._entry_locked(instance_id)
            if entry.get("state") == "revoked":
                self.audit.append("revoke", outcome="rejected", instance_id=instance_id,
                                  actor=by, detail="already revoked")
                return
            entry.update({"state": "revoked", "revoked_by": by,
                          "pending_token_hash": None, "pending_until": None,
                          "revoked_at": _iso_from_epoch(self._clock())})
            self.audit.append("revoke", outcome="ok", instance_id=instance_id, actor=by)
            self.save(force=True)

    def save(self, force: bool = False) -> None:
        """Persist atomically; heartbeat updates are batched unless ``force``."""
        with self._lock:
            now = self._clock()
            if not force and now - self._last_save < FLUSH_INTERVAL:
                return  # heartbeat batching: the next forced write flushes it
            self._write_atomic(json.dumps(
                {"schema": REGISTRY_SCHEMA, "instances": self._instances},
                ensure_ascii=True, indent=2) + "\n")
            self._last_save = now

    def _write_atomic(self, data: str) -> None:
        """Write via a 0600 temp file in the same directory, fsync, replace."""
        target = self.state_dir / REGISTRY_FILE
        temp = private_temp_path(target)
        try:
            with os.fdopen(create_private_file(temp), "w", encoding="utf-8") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
        except BaseException:
            try:
                os.unlink(temp)  # best effort, never masks the original error
            except OSError:
                pass
            raise

    def _load(self) -> None:
        """Load ``registry.json``; a foreign schema is a state error (exit 1)."""
        path = self.state_dir / REGISTRY_FILE
        if not path.is_file():
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RegistryError("registry_invalid", f"cannot read {path}: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema") != REGISTRY_SCHEMA:
            raise RegistryError("registry_schema_invalid",
                                f"{path} is not a {REGISTRY_SCHEMA} document")
        if not isinstance(payload.get("instances"), dict):
            raise RegistryError("registry_invalid", f"{path} has no instances mapping")
        for instance_id, entry in payload["instances"].items():
            if isinstance(entry, dict):
                self._instances[str(instance_id)] = entry

    def liveness(self, entry: Mapping[str, Any], now: float) -> str:
        """Derive ``online|stale|offline|never`` from the receive time (IC-11)."""
        last = _parse_iso(entry.get("last_heartbeat"))
        if last is None:
            return "never"
        interval = _positive_int(entry.get("heartbeat_interval"), DEFAULT_HEARTBEAT_INTERVAL)
        age = now - last
        if age <= LIVENESS_ONLINE_FACTOR * interval:
            return "online"
        return "stale" if age <= LIVENESS_STALE_FACTOR * interval else "offline"

    def _row_locked(self, instance_id: str, entry: Mapping[str, Any],
                    now: float) -> dict[str, Any]:
        status = entry.get("status")
        reported = status.get("name") if isinstance(status, dict) else None
        return {  # name_mismatch is derived, never stored (IC-7)
            "instance_id": instance_id, "name": entry.get("name", ""),
            "name_mismatch": bool(reported) and reported != entry.get("name"),
            "state": entry.get("state", "issued"),
            "liveness": self.liveness(entry, now),
            "last_heartbeat": entry.get("last_heartbeat"), "status": status}

    def instances_view(self) -> dict[str, Any]:
        """Return the ``fleet-instances-v1`` document served to the dashboard."""
        with self._lock:
            now = self._clock()
            self._expire_due_locked(now)
            rows = [self._row_locked(instance_id, entry, now)
                    for instance_id, entry in self._instances.items()]
            rows.sort(key=lambda row: (str(row["name"]), str(row["instance_id"])))
            return {"schema": INSTANCES_SCHEMA, "server_time": _iso_from_epoch(now),
                    "instances": rows}

    def instance_row(self, instance_id: str) -> dict[str, Any]:
        """Return one instance row without building/sorting the whole view."""
        with self._lock:
            now = self._clock()
            self._expire_due_locked(now)
            return self._row_locked(instance_id, self._entry_locked(instance_id), now)

    def _entry_locked(self, instance_id: str) -> dict[str, Any]:
        entry = self._instances.get(instance_id)
        if entry is None:
            raise RegistryError("unknown_instance", f"no instance {instance_id!r}")
        return entry

    def _require_not_tombstone(self, entry: Mapping[str, Any]) -> None:
        state = entry.get("state")
        if state == "revoked":
            raise RegistryError("instance_revoked", "instance has been revoked")
        if state == "expired":
            raise RegistryError("enroll_expired", "enrollment deadline has passed")

    def _expire_due_locked(self, now: float) -> None:
        """Apply deadline transitions and persist them (IC-10).

        Expired and revoked entries keep their ``token_hash``: only with the hash
        can the server answer the next request with 403 (IC-7, AC-12).
        """
        changed = False
        for instance_id, entry in self._instances.items():
            if entry.get("state") == "issued":
                deadline = _parse_iso(entry.get("enroll_deadline"))
                if deadline is not None and now > deadline:
                    entry["state"] = "expired"
                    self.audit.append("expire", outcome="ok", instance_id=instance_id,
                                      actor="server", detail="enrollment deadline passed")
                    changed = True
            pending_until = _parse_iso(entry.get("pending_until"))
            if pending_until is not None and now > pending_until:
                entry["token_hash"] = entry.get("pending_token_hash")
                entry["pending_token_hash"] = entry["pending_until"] = None
                self.audit.append("rotate_complete", outcome="ok",
                                  instance_id=instance_id, actor="server",
                                  detail="grace window expired, old hash discarded")
                changed = True
        if changed:
            self.save(force=True)


# -- command broker and HTTP endpoints (task 9) ---------------------------


def _public_command(command: Mapping[str, Any]) -> dict[str, Any]:
    """Return the dashboard command-state view (IC-7), never the private stamps."""
    return {key: command.get(key) for key in COMMAND_KEYS}


def _wire_command(command: Mapping[str, Any]) -> dict[str, Any]:
    """Return the ``fleet-command-v1`` poll payload; ``issued_at`` is ``created_at``."""
    return {"command_id": command.get("command_id"), "type": command.get("type"),
            "args": command.get("args"), "issued_at": command.get("created_at"),
            "expires_at": command.get("expires_at")}


def _catalog_rows(status: Any) -> list[dict[str, Any]]:
    """Project a heartbeat's ``model_catalog`` onto the summary fields (IC-6).

    The registry stores validated payloads, but a registry.json written by an
    older server is not trusted blindly: unknown shapes are skipped and every
    string is cut to the wire limits, so ``GET /api/model-catalog`` can never
    echo an over-long or non-scalar value back to the dashboard.
    """
    if not isinstance(status, Mapping):
        return []
    reported = status.get("model_catalog")
    if not isinstance(reported, (list, tuple)):
        return []
    rows: list[dict[str, Any]] = []
    for item in reported[:64]:
        if not isinstance(item, Mapping):
            continue
        provider, source = item.get("provider"), item.get("source")
        count = item.get("count")
        fetched_at, version = item.get("fetched_at"), item.get("catalog_version")
        if not all(isinstance(value, str) for value in (provider, source,
                                                        fetched_at, version)):
            continue
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            continue
        row = {"provider": provider[:64], "source": source[:64],
               "count": count, "fetched_at": fetched_at[:200],
               "catalog_version": version[:16]}
        error = item.get("error")
        if isinstance(error, str) and error:
            row["error"] = error[:200]
        rows.append(row)
    return rows


class CommandBroker:
    """In-memory command queue and state machine (IC-7, IC-11); at-most-once."""

    def __init__(self, audit: AuditLog,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.audit, self._clock = audit, clock
        self._lock = threading.RLock()
        self._wake = threading.Condition(self._lock)
        self._commands: dict[str, dict[str, Any]] = {}
        self._queues: dict[str, list[str]] = {}

    def enqueue(self, instance_id: str, command_type: str,
                args: Mapping[str, Any]) -> dict[str, Any]:
        """Queue a command; the 17th pending command raises ``queue_full``."""
        with self._lock:
            now = self._clock()
            self._sweep_locked(now)
            queue = self._queues.setdefault(instance_id, [])
            if len(queue) >= QUEUE_LIMIT:
                raise RegistryError("queue_full", f"queue of {instance_id} is full")
            command_id, stamp = "cmd_" + secrets.token_hex(8), stamp_now()
            self._commands[command_id] = {
                "command_id": command_id, "instance_id": instance_id, "type": command_type,
                "args": dict(args), "state": "queued", "result": None, "error": None,
                "created_at": stamp, "updated_at": stamp,
                "expires_at": _iso_from_epoch(time.time() + QUEUE_TTL),
                "_queued": now, "_delivered": None, "_accepted": None, "_finished": None}
            queue.append(command_id)
            self._wake.notify_all()
            return _public_command(self._commands[command_id])

    def next_for(self, instance_id: str, wait: float,
                 abort: threading.Event | None = None) -> list[dict[str, Any]]:
        """Long-poll up to ``wait`` seconds for up to four queued commands."""
        deadline = self._clock() + wait
        with self._lock:
            while True:
                if abort is not None and abort.is_set():
                    return []
                self._sweep_locked(self._clock())
                taken = self._take_locked(instance_id)
                if taken:
                    self.audit.append("command_delivered", outcome="ok",
                                      instance_id=instance_id, actor="instance",
                                      detail=f"count={len(taken)}")
                    return [_wire_command(self._commands[cid]) for cid in taken]
                remaining = deadline - self._clock()
                if remaining <= 0:
                    return []
                self._wake.wait(min(remaining, 1.0))

    def wake(self) -> None:
        """Release every waiting poll (used when a poll is replaced, AC-22)."""
        with self._lock:
            self._wake.notify_all()

    def ack(self, instance_id: str, body: Mapping[str, Any]) -> None:
        """Apply an instance ack; an illegal transition raises ``schema_invalid``."""
        errors = fleet_protocol.validate_payload("fleet-ack-v1", body)
        if errors:
            raise RegistryError("schema_invalid", "; ".join(errors))
        command_id, status = str(body.get("command_id", "")), str(body.get("status", ""))
        with self._lock:
            command = self._commands.get(command_id)
            if command is None or command["instance_id"] != instance_id:
                raise RegistryError("schema_invalid", "unknown command_id")
            if status not in ACK_TRANSITIONS.get(command["state"], ()):
                raise RegistryError("schema_invalid", f"ack {status!r} not allowed in "
                                    f"state {command['state']!r}")
            now = self._clock()
            command.update({"state": status, "updated_at": stamp_now()})
            if status == "ok":
                command["result"] = body.get("result")
            elif status in ("error", "rejected"):
                command["error"] = body.get("error")
            if status == "accepted":
                command["_accepted"] = now
            else:
                command["_finished"] = now
            self.audit.append("command_rejected" if status == "rejected" else "command_ack",
                              outcome="ok", instance_id=instance_id,
                              command_id=command_id, command=command["type"],
                              actor="instance", detail=status)
            self._wake.notify_all()

    def state(self, command_id: str) -> dict[str, Any] | None:
        """Return the public command state, or ``None`` for an unknown id."""
        with self._lock:
            self._sweep_locked(self._clock())
            command = self._commands.get(command_id)
            return None if command is None else _public_command(command)

    def sweep(self, now: float | None = None) -> None:
        """Expire timed-out commands and enforce the retention cap (IC-11)."""
        with self._lock:
            self._sweep_locked(now)

    def _take_locked(self, instance_id: str) -> list[str]:
        queue, taken = self._queues.get(instance_id) or [], []
        while queue and len(taken) < POLL_BATCH:
            command = self._commands.get(queue.pop(0))
            if command is None or command["state"] != "queued":
                continue
            command.update({"state": "delivered", "_delivered": self._clock(),
                            "updated_at": stamp_now()})
            taken.append(command["command_id"])
        return taken

    def _sweep_locked(self, now: float | None = None) -> None:
        moment = self._clock() if now is None else now
        for command in self._commands.values():
            state, stamp = command["state"], stamp_now()
            if state == "queued" and moment - command["_queued"] > QUEUE_TTL:
                command.update({"state": "expired", "updated_at": stamp, "_finished": moment})
            elif state == "delivered" and moment - command["_delivered"] > DELIVERED_TTL:
                command.update({"state": "expired", "updated_at": stamp, "_finished": moment})
            elif state == "accepted" and moment - command["_accepted"] > ACCEPTED_TTL:
                command.update({"state": "error", "updated_at": stamp, "_finished": moment,
                                "error": {"code": "command_timeout",
                                          "message": "no terminal ack within 330 s"}})
        for command_id, command in list(self._commands.items()):
            finished = command["_finished"]
            if finished is not None and moment - finished > RETENTION:
                del self._commands[command_id]
        excess = len(self._commands) - MAX_COMMANDS
        if excess > 0:  # oldest first; a running command sorts as "now"
            order = sorted(self._commands,
                           key=lambda cid: self._commands[cid]["_finished"] or moment)
            for command_id in order[:excess]:
                del self._commands[command_id]
        # Drop ids of expired/retained commands so they stop counting against
        # QUEUE_LIMIT (the queue only ever holds pending commands).
        for instance_id, queue in self._queues.items():
            self._queues[instance_id] = [
                cid for cid in queue
                if cid in self._commands and self._commands[cid]["state"] == "queued"
            ]


class _HttpError(Exception):
    """Handler-level failure carrying an IC-7 code and its HTTP status."""

    def __init__(self, code: str, message: str, status: int) -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass(frozen=True)
class _Principal:
    """Authenticated /api/* caller: access level 1-3 plus audit-safe metadata."""

    level: int
    actor: str
    roles: tuple[str, ...]
    via_oidc: bool


class _ConfirmRequired(_HttpError):
    """428 refusal that carries the freshly issued nonce in its body (IC-14)."""

    def __init__(self, message: str, confirm_nonce: str) -> None:
        super().__init__("confirmation_required", message, 428)
        self.confirm_nonce = confirm_nonce


def reject_cross_origin(headers: Mapping[str, str]) -> None:
    """CSRF guard for cookie sessions of a proxy; non-browser clients send neither."""
    site, origin = headers.get("Sec-Fetch-Site"), headers.get("Origin")
    if site not in (None, "same-origin", "none") or (
            origin is not None
            and origin.partition("://")[2] != headers.get("Host")):
        raise _HttpError("cross_origin", "cross-origin request refused", 403)


@functools.lru_cache(maxsize=4)
def _read_dashboard(path: str, mtime_ns: int, size: int) -> bytes:
    """Cached dashboard HTML read, keyed by path + mtime + size (auto-invalidating)."""
    return Path(path).read_bytes()


class _DeadlineIO(io.RawIOBase):
    """Raw reader that arms the absolute request deadline before every recv (IC-11)."""

    def __init__(self, sock: Any, deadline: float) -> None:
        self._sock, self._deadline = sock, deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        self._sock.settimeout(max(0.1, self._deadline - time.monotonic()))
        return self._sock.recv_into(buffer)


class FleetHandler(BaseHTTPRequestHandler):
    """HTTP(S) handler for the ten task-9 routes (IC-7, IC-11, IC-13)."""

    protocol_version = "HTTP/1.0"
    server_version, sys_version = "agent-meta-fleet", ""
    timeout = HANDLER_TIMEOUT

    def setup(self) -> None:
        deadline = getattr(getattr(self.server, "_local", None), "deadline", None)
        self.deadline = deadline or time.monotonic() + REQUEST_DEADLINE
        super().setup()
        self.rfile = io.BufferedReader(_DeadlineIO(self.connection, self.deadline))

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802 - http.server naming
        self._dispatch("POST")

    def do_HEAD(self) -> None:  # noqa: N802 - http.server naming
        self._dispatch("HEAD")  # _route answers 405 (no HEAD routes), not 501

    def _dispatch(self, method: str) -> None:
        try:
            self._route(method, urlsplit(self.path).path)
        except _ConfirmRequired as exc:
            self._reply(exc.status, {
                "error": {"code": exc.code, "message": exc.message},
                "confirm_nonce": exc.confirm_nonce, "expires_in": NONCE_TTL})
        except _HttpError as exc:
            self._error(exc.status, exc.code, exc.message)
        except RegistryError as exc:
            self._error(ERROR_STATUS.get(exc.code, 400), exc.code, str(exc))
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # never leak a traceback to a client
            self.log_error("unhandled error: %r", exc)
            self._error(500, "internal_error", "request failed")

    def _route(self, method: str, path: str) -> None:
        if method == "HEAD":
            raise _HttpError("method_not_allowed", "HEAD is not supported", 405)
        if method == "GET" and path == "/favicon.ico":  # no icon, no 404 log noise
            return self._reply(204)
        if path == "/healthz":  # container health check, no auth, no instance data
            if method == "GET":
                return self._reply(200, {"status": "ok"})
            raise _HttpError("unknown_route", f"no route for {method} {path}", 404)
        if path.startswith("/v1/"):
            return self._v1(method, path)
        if path.startswith("/api/"):
            return self._api(method, path)
        if method == "GET" and path == "/":
            return self._dashboard()
        validator = self.server.oidc_validator
        if method == "GET" and validator is not None:
            if path == "/logout":
                return self._reply(302, body=b"", extra=(("Location", logout_location(
                    validator.end_session_endpoint,
                    validator.post_logout_redirect_uri)),))
            if path == "/logged-out":  # reached without a session, after the IdP logout
                return self._reply(200, body=LOGGED_OUT_PAGE,
                                   content_type="text/html; charset=utf-8",
                                   extra=(("Content-Security-Policy", CSP),
                                          ("Referrer-Policy", "no-referrer")))
        raise _HttpError("unknown_route", f"no route for {method} {path}", 404)

    # -- instance routes (bearer instance token only) ----------------------

    def _v1(self, method: str, path: str) -> None:
        if path not in ("/v1/enroll", "/v1/heartbeat", "/v1/poll", "/v1/ack",
                        "/v1/deregister"):
            raise _HttpError("unknown_route", f"no route for {method} {path}", 404)
        instance_id, entry = self._instance()
        if path == "/v1/enroll" and method == "POST":
            body = self._object(INSTANCE_BODY_LIMIT)
            return self._reply(200, self.server.registry.enroll(instance_id, body))
        if entry.get("state") != "active":
            raise _HttpError("not_enrolled", "instance has not enrolled yet", 409)
        if path == "/v1/heartbeat" and method == "POST":
            self.server.registry.heartbeat(instance_id, self._object(INSTANCE_BODY_LIMIT))
            row = self._instance_row(instance_id)
            return self._reply(200, {"server_time": stamp_now(),
                                     "liveness": row["liveness"]})
        if path == "/v1/ack" and method == "POST":
            self.server.broker.ack(instance_id, self._object(INSTANCE_BODY_LIMIT))
            return self._reply(200, {"ok": True})
        if path == "/v1/deregister" and method == "POST":
            reason = str(self._object(INSTANCE_BODY_LIMIT).get("reason", ""))[:200]
            self.server.registry.revoke(instance_id, "instance")
            self.server.audit.append("deregister", outcome="ok", instance_id=instance_id,
                                     actor="instance", detail=reason)
            return self._reply(200, {"state": "revoked"})
        if path == "/v1/poll" and method == "GET":
            return self._poll(instance_id)
        raise _HttpError("unknown_route", f"no route for {method} {path}", 404)

    def _poll(self, instance_id: str) -> None:
        query = parse_qs(urlsplit(self.path).query).get("wait", ["25"])[0]
        ticket = self.server.begin_poll(instance_id)
        if ticket is None:
            raise _HttpError("busy", "no free poll slot", 503)
        try:
            commands = self.server.broker.next_for(instance_id, _poll_wait(query),
                                                   ticket.abort)
        finally:
            self.server.end_poll(ticket)
        if commands:
            return self._reply(200, {"commands": commands})
        self._reply(204)

    # -- dashboard routes (fleet admin token only) -------------------------

    def _api(self, method: str, path: str) -> None:
        if method == "POST":
            reject_cross_origin(self.headers)
        principal = self._api_principal()
        parts = [segment for segment in path.split("/") if segment]
        if method == "GET" and parts == ["api", "instances"]:
            return self._reply(200, self.server.registry.instances_view())
        if method == "GET" and parts == ["api", "model-catalog"]:
            return self._model_catalog(principal)
        if method == "GET" and parts == ["api", "model-sources"]:
            return self._model_sources_get(principal)
        if method == "POST" and parts == ["api", "model-sources"]:
            return self._model_sources_post(principal)
        if method == "GET" and len(parts) == 3 and parts[1] == "instances":
            return self._reply(200, self._instance_row(parts[2]))
        if method == "POST" and len(parts) == 4 and parts[1] == "instances" \
                and parts[3] == "commands":
            return self._command(parts[2], principal)
        if method == "GET" and len(parts) == 3 and parts[1] == "commands":
            state = self.server.broker.state(parts[2])
            if state is None:
                raise _HttpError("unknown_route", f"unknown command {parts[2]}", 404)
            return self._reply(200, state)
        raise _HttpError("unknown_route", f"no route for {method} {path}", 404)

    def _model_catalog(self, principal: _Principal) -> None:
        """``GET /api/model-catalog[?instance=<id>]``: heartbeat summaries (IC-6).

        Fleet aggregates the ``model_catalog`` summaries the instances report;
        it never fetches a provider catalog itself (D4). ``catalog`` is the
        union across instances with the newest ``fetched_at`` per provider
        (capped at the 64 providers the heartbeat schema allows); an explicit
        but empty ``?instance=`` is filtered too and answers 404.
        """
        if principal.level < 2:
            if principal.via_oidc:
                self.server.audit.append(
                    "auth_oidc", outcome="denied", actor="oidc",
                    detail=f"insufficient_role route=/api/model-catalog "
                           f"required=2 level={principal.level}")
            raise _HttpError(
                "insufficient_role",
                f"role level {principal.level} cannot read the model catalog", 403)
        rows = self.server.registry.instances_view()["instances"]
        wanted = parse_qs(urlsplit(self.path).query,
                          keep_blank_values=True).get("instance", [None])[0]
        if wanted is not None:
            rows = [row for row in rows if row["instance_id"] == wanted]
            if not rows:
                raise _HttpError("unknown_instance", f"unknown instance {wanted}", 404)
        instances = [{"instance_id": row["instance_id"],
                      "model_catalog": _catalog_rows(row.get("status"))}
                     for row in rows]
        aggregate: dict[str, dict[str, Any]] = {}
        for instance in instances:
            for row in instance["model_catalog"]:
                seen = aggregate.get(row["provider"])
                if seen is None or row["fetched_at"] > seen["fetched_at"]:
                    aggregate[row["provider"]] = row
        self._reply(200, {"catalog": list(aggregate.values())[:64],
                          "instances": instances, "generated_at": stamp_now()})

    def _model_sources_get(self, principal: _Principal) -> None:
        """``GET /api/model-sources``: effective model-catalog source config (read-only)."""
        if principal.level < 2:
            if principal.via_oidc:
                self.server.audit.append(
                    "auth_oidc", outcome="denied", actor="oidc",
                    detail=f"insufficient_role route=/api/model-sources "
                           f"required=2 level={principal.level}")
            raise _HttpError(
                "insufficient_role",
                f"role level {principal.level} cannot read model sources", 403)
        warnings: list[str] = []
        effective = self.server._effective_model_catalog_config(warnings)
        project_config = self.server._project_config_snapshot()
        framework = load_framework_model_sources(self.server.agent_meta_root)
        unknown_sources = self.server._model_catalog_unknown_sources(project_config, framework)
        sources = effective.get("sources") if isinstance(effective, dict) else {}
        if not isinstance(sources, dict):
            sources = {}
        enabled_sources = [
            name for name, sdef in sources.items()
            if isinstance(name, str) and isinstance(sdef, dict) and sdef.get("enabled", False)
        ]
        self._reply(200, {
            "include_deprecated": bool((effective or {}).get("include_deprecated", False)),
            "enabled_sources": enabled_sources,
            "sources": sources,
            "unknown_sources": unknown_sources,
            "warnings": warnings,
            "defaults": (framework.get("defaults") if isinstance(framework, dict) else {}) or {},
            "framework_sources": (framework.get("sources") if isinstance(framework, dict) else {}) or {},
        })

    def _model_sources_post(self, _principal: _Principal) -> None:
        """``POST /api/model-sources``: read-only in fleet-server."""
        self._reply(501, {
            "error": "model-sources persistence is not supported by fleet-server (read-only); use admin-server /api/model-sources",
            "code": "read_only",
        })

    def _api_principal(self) -> _Principal:
        """Authenticate ``/api/*``: break-glass admin token or OIDC JWT.

        Without an OIDC validator this is exactly the historical admin-token
        check (constant-time compare, aggregated ``auth_failed`` audit). With
        OIDC enabled the static token is only accepted while
        ``auth.break_glass_token`` is true; otherwise a JWT must verify and
        grant at least the viewer level (issue #1518, AC 1/2/8).
        """
        server = self.server
        header = self.headers.get("Authorization", "")
        token = header[7:].strip() if header.startswith("Bearer ") else ""
        admin_ok = bool(token) and hmac.compare_digest(token, server.admin_token)
        validator = server.oidc_validator
        if validator is None:
            if not admin_ok:
                server.audit.aggregate("auth_failed", self.client_address[0])
                raise _HttpError("invalid_token", "invalid admin token", 401)
            return _Principal(level=3, actor="admin-token", roles=("admin",),
                              via_oidc=False)
        if admin_ok and server.break_glass_token:
            return _Principal(level=3, actor="admin-token", roles=("break-glass",),
                              via_oidc=False)
        try:
            claims = validator.verify(token)
        except FleetAuthError as exc:
            if exc.code == "invalid_token":
                server.audit.aggregate("auth_failed", self.client_address[0])
            # Outcome + code only: never the token, never a claim value.
            server.audit.append("auth_oidc", outcome="denied", actor="oidc",
                                detail=exc.code)
            raise _HttpError(exc.code, str(exc), ERROR_STATUS.get(exc.code, 401))
        access = validator.access(claims)
        subject = claims.get("sub")
        subject_hash = (hashlib.sha256(subject.encode("utf-8")).hexdigest()[:12]
                        if isinstance(subject, str) and subject else "-")
        if access.level <= 0:
            server.audit.append("auth_oidc", outcome="denied", actor="oidc",
                                detail=f"insufficient_role sub={subject_hash}")
            raise _HttpError("insufficient_role", "token grants no fleet role", 403)
        # The dashboard polls every 5 s: reads are throttled, every POST is logged.
        if self.command == "POST" or server.audit_ok_due(f"{subject_hash}:{access.level}"):
            server.audit.append(
                "auth_oidc", outcome="ok", actor="oidc",
                detail=f"role={','.join(access.roles) or '-'} "
                       f"level={access.level} sub={subject_hash}")
        return _Principal(level=access.level, actor="oidc", roles=access.roles,
                          via_oidc=True)

    def _command(self, instance_id: str, principal: _Principal) -> None:
        body = self._object(DASHBOARD_BODY_LIMIT)
        command_type = str(body.get("type", ""))
        if command_type not in fleet_protocol.READ_COMMANDS \
                and command_type not in fleet_protocol.WRITE_COMMANDS:
            raise _HttpError("unknown_command", "unknown command type", 400)
        args = body.get("args", {})
        if not isinstance(args, dict):
            raise _HttpError("schema_invalid", "args must be an object", 400)
        # Role ladder: reads need operator (2), writes need admin (3); the
        # break-glass admin token always has level 3.
        required = 3 if command_type in fleet_protocol.WRITE_COMMANDS else 2
        if principal.level < required:
            if principal.via_oidc:
                self.server.audit.append(
                    "auth_oidc", outcome="denied", actor="oidc",
                    detail=f"insufficient_role command={command_type} "
                           f"required={required} level={principal.level}")
            raise _HttpError(
                "insufficient_role",
                f"role level {principal.level} cannot run {command_type}", 403)
        row = self._instance_row(instance_id)
        if command_type in fleet_protocol.WRITE_COMMANDS:
            nonce = body.get("confirm_nonce")
            check_write_gates(self.server, row, command_type, args, self.headers,
                              nonce if isinstance(nonce, str) else None)
        elif row["liveness"] in ("offline", "never"):
            raise _HttpError("instance_offline", f"{instance_id} is {row['liveness']}", 409)
        command = self.server.broker.enqueue(instance_id, command_type, args)
        self.server.audit.append("command_enqueued", outcome="ok", instance_id=instance_id,
                                 command_id=command["command_id"], command=command_type,
                                 actor="dashboard")
        state = self._await(command["command_id"])
        if state is None:
            raise _HttpError("command_timeout", f"no result within {DASHBOARD_WAIT:g} s", 504)
        self._reply(202 if state["state"] == "accepted" else 200, state)

    def _await(self, command_id: str) -> dict[str, Any] | None:
        """Wait up to 20 s for a terminal (or ``accepted``) command state."""
        deadline = time.monotonic() + DASHBOARD_WAIT
        while True:
            state = self.server.broker.state(command_id)
            if state is None:
                return None
            if state["state"] in TERMINAL_STATES or state["state"] == "accepted":
                return state
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.1)

    def _dashboard(self) -> None:
        path = self.server.ui_path
        try:
            stat_result = path.stat()
            body = _read_dashboard(str(path), stat_result.st_mtime_ns,
                                   stat_result.st_size)
        except OSError:
            raise _HttpError("unknown_route", "dashboard is not installed", 404)
        self._reply(200, body=body, content_type="text/html; charset=utf-8",
                    extra=(("Content-Security-Policy", CSP),
                           ("Referrer-Policy", "no-referrer")))

    # -- authentication and helpers ---------------------------------------

    def _instance(self) -> tuple[str, dict[str, Any]]:
        """Authenticate an instance bearer token (``/v1/*`` only, IC-7)."""
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise _HttpError("invalid_token", "missing bearer token", 401)
        try:
            instance_id, entry = self.server.registry.authenticate(header[7:].strip())
        except RegistryError as exc:
            if exc.code == "invalid_token":
                self.server.audit.aggregate("auth_failed", self.client_address[0])
            raise
        self.server.auth_ok(self.client_address[0])
        return instance_id, entry

    def _instance_row(self, instance_id: str) -> dict[str, Any]:
        try:
            return self.server.registry.instance_row(instance_id)
        except RegistryError as exc:
            # Keep the historical response shape for the command/read routes:
            # an unknown instance is answered as an unknown route (404).
            if exc.code == "unknown_instance":
                raise _HttpError(
                    "unknown_route", f"unknown instance {instance_id}", 404)
            raise _HttpError(exc.code, str(exc), ERROR_STATUS.get(exc.code, 404))

    def _object(self, limit: int) -> dict[str, Any]:
        """Read a size-capped JSON object body (413 before reading, AC-24)."""
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except (TypeError, ValueError):
            length = -1
        if length < 0 or length > limit:
            raise _HttpError("payload_too_large", f"body limit is {limit} bytes", 413)
        data = self.rfile.read(length) if length else b""
        if len(data) != length:
            raise _HttpError("schema_invalid", "truncated body", 400)
        try:
            payload = json.loads(data.decode("utf-8")) if data else {}
        except (UnicodeDecodeError, ValueError):
            raise _HttpError("schema_invalid", "body is not valid JSON", 400)
        if not isinstance(payload, dict):
            raise _HttpError("schema_invalid", "body must be a JSON object", 400)
        return payload

    def _reply(self, status: int, payload: Any = None,
               extra: Sequence[tuple[str, str]] = (), body: bytes | None = None,
               content_type: str = "application/json; charset=utf-8") -> None:
        """Send a response with the mandatory task-9 headers (IC-7, IC-13)."""
        if body is None:
            body = b"" if status == 204 else json.dumps(
                payload, ensure_ascii=False).encode("utf-8")
        if self.command == "HEAD":
            body = b""  # HEAD responses never carry a message body
        try:
            self.connection.settimeout(HANDLER_TIMEOUT)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            if body:
                self.wfile.write(body)
            self.wfile.flush()
        except OSError:
            self.close_connection = True

    def _error(self, status: int, code: str, message: str) -> None:
        extra = (("WWW-Authenticate", "Bearer"),) if status == 401 else ()
        self._reply(status, {"error": {"code": code, "message": message}}, extra)


def _poll_wait(value: str) -> float:
    """Clamp the ``wait`` query parameter to the 0-25 s window (IC-7)."""
    try:
        return min(POLL_MAX_WAIT, max(0.0, float(value)))
    except (TypeError, ValueError):
        return POLL_MAX_WAIT


# -- transport (task 10) --------------------------------------------------


class PollTicket:
    """One long-poll; ``abort`` is set when a replacement poll arrives (AC-22)."""

    __slots__ = ("instance_id", "abort", "owns")

    def __init__(self, instance_id: str) -> None:
        self.instance_id, self.owns = instance_id, False
        self.abort = threading.Event()


class FleetHTTPServer(ThreadingHTTPServer):
    """Threading server with connection/poll slots, deadlines and TLS (IC-11)."""

    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address: Any, handler: Any, *, registry: Registry,
                 broker: CommandBroker, admin_token: str, ui_path: Any,
                 ssl_context: ssl.SSLContext | None = None,
                 write_token: str | None = None,
                 oidc_validator: OidcValidator | None = None,
                 break_glass_token: bool = True,
                 agent_meta_root: Path | None = None,
                 project_config_path: Path | None = None) -> None:
        self.registry, self.broker, self.audit = registry, broker, registry.audit
        self.admin_token, self.ui_path = admin_token, Path(ui_path)
        self.write_token = write_token
        # None keeps the historical token-only behaviour (issue #1518, AC 1).
        self.oidc_validator = oidc_validator
        self.break_glass_token = (break_glass_token)
        self.nonces = NonceStore(ttl=NONCE_TTL)
        self.ssl_context = ssl_context
        self.agent_meta_root = Path(agent_meta_root) if agent_meta_root is not None else _SCRIPTS_DIR.parent
        self.project_config_path = Path(project_config_path) if project_config_path is not None else None
        self.connection_slots = threading.BoundedSemaphore(MAX_INSTANCES + RESERVED_SLOTS)
        self.poll_slots = threading.BoundedSemaphore(MAX_INSTANCES)
        self._poll_lock, self._polls = threading.Lock(), {}
        self._preauth_lock, self._preauth = threading.Lock(), {}
        self._audit_ok_lock, self._audit_ok = threading.Lock(), {}
        self._local = threading.local()
        super().__init__(address, handler)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self.connection_slots.acquire(blocking=False):
            self._refuse(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connection_slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        self._local.deadline = time.monotonic() + REQUEST_DEADLINE
        self._local.preauth_ip = None
        try:
            if not self._preauth_open(client_address[0]):
                self.shutdown_request(request)
                return
            if self.ssl_context is not None:
                request = self._handshake(request, client_address[0])
                if request is None:
                    return
            super().process_request_thread(request, client_address)
        finally:
            self._preauth_close()
            self.connection_slots.release()

    def begin_poll(self, instance_id: str) -> PollTicket | None:
        """Take or inherit a poll slot for ``instance_id``; ``None`` means busy."""
        with self._poll_lock:
            previous, ticket = self._polls.get(instance_id), PollTicket(instance_id)
            if previous is not None:
                ticket.owns = previous.owns  # slot handover, no extra acquire
                previous.abort.set()
            else:
                if not self.poll_slots.acquire(blocking=False):
                    return None
                ticket.owns = True
            self._polls[instance_id] = ticket
        self.broker.wake()
        return ticket

    def end_poll(self, ticket: PollTicket) -> None:
        """Release the slot unless a successor poll already took it over."""
        with self._poll_lock:
            if self._polls.get(ticket.instance_id) is not ticket:
                return
            del self._polls[ticket.instance_id]
            if ticket.owns:
                self.poll_slots.release()

    def auth_ok(self, ip: str) -> None:
        """Stop counting this connection against the pre-auth limit (IC-11)."""
        with self._preauth_lock:
            if self._preauth.get(ip):
                self._preauth[ip] -= 1
        self._local.preauth_ip = None

    def audit_ok_due(self, key: str) -> bool:
        """True when ``key`` had no audited success within ``AUDIT_OK_INTERVAL``."""
        now = time.monotonic()
        with self._audit_ok_lock:
            last = self._audit_ok.get(key)
            if last is not None and now - last < AUDIT_OK_INTERVAL:
                return False
            if len(self._audit_ok) >= AUDIT_OK_KEYS:
                self._audit_ok.clear()  # bounded memory; costs a few extra lines
            self._audit_ok[key] = now
            return True

    def _project_config_snapshot(self) -> dict[str, Any]:
        """Read project config YAML as dict, or {} when absent/unusable.

        Read-only: fleet-server never writes project config. When no explicit
        ``project_config_path`` was given, auto-detect
        ``<agent_meta_root>/.meta-config/project.yaml`` if present.
        """
        path = self.project_config_path
        if path is None:
            candidate = self.agent_meta_root / ".meta-config" / "project.yaml"
            path = candidate if candidate.is_file() else None
        if path is None:
            return {}
        try:
            data = load_yaml_file(Path(path))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _effective_model_catalog_config(self, warnings: list[str]) -> dict[str, Any]:
        """Resolve effective model-catalog config (framework + project override)."""
        project_config = self._project_config_snapshot()
        return resolve_model_catalog_config(
            self.agent_meta_root,
            project_config,
            warn=warnings.append,
        )

    def _model_catalog_unknown_sources(
        self, project_config: dict[str, Any], framework: dict[str, Any] | None = None,
    ) -> list[str]:
        """Return unknown source names referenced by project model-catalog config."""
        if not isinstance(project_config, dict):
            return []
        block = project_config.get("model-catalog")  # runtime-reader:model-catalog
        if not isinstance(block, dict):
            return []
        fw = framework if isinstance(framework, dict) else load_framework_model_sources(self.agent_meta_root)
        known = set((fw.get("sources") or {}).keys()) if isinstance(fw, dict) else set()
        unknown: list[str] = []
        seen: set[str] = set()

        def _mark(name: Any) -> None:
            if not isinstance(name, str) or name in known or name in seen:
                return
            seen.add(name)
            unknown.append(name)

        overrides = block.get("source_overrides")
        if isinstance(overrides, dict):
            for name in overrides.keys():
                _mark(name)
        enabled = block.get("enabled_sources")
        if isinstance(enabled, list):
            for name in enabled:
                _mark(name)
        return unknown

    def _handshake(self, request: Any, ip: str) -> Any:
        """Run the TLS handshake in the worker thread inside the 10 s deadline."""
        try:
            request.settimeout(max(0.1, self._local.deadline - time.monotonic()))
            wrapped = self.ssl_context.wrap_socket(request, server_side=True,
                                                   do_handshake_on_connect=False)
            wrapped.do_handshake()
            return wrapped
        except OSError:  # includes ssl.SSLError
            self.audit.aggregate("tls_refused", ip)
            self.shutdown_request(request)
            return None

    def _preauth_open(self, ip: str) -> bool:
        if fleet_protocol.is_loopback(ip):
            return True
        with self._preauth_lock:
            count = self._preauth.get(ip, 0)
            if count >= PREAUTH_LIMIT:
                return False
            self._preauth[ip] = count + 1
        self._local.preauth_ip = ip
        return True

    def _preauth_close(self) -> None:
        ip = getattr(self._local, "preauth_ip", None)
        if ip:
            with self._preauth_lock:
                if self._preauth.get(ip):
                    self._preauth[ip] -= 1
        self._local.preauth_ip = None

    def _refuse(self, request: Any) -> None:
        """Over the connection limit: plain HTTP gets 503, TLS is closed silently."""
        if self.ssl_context is None:
            try:
                request.setblocking(False)
                request.sendall(_BUSY_RESPONSE)
            except OSError:
                pass
        self.shutdown_request(request)


def build_ssl_context(cert: Path, key: Path) -> ssl.SSLContext:
    """Return the fail-closed TLS 1.2+ server context (IC-12); load errors exit 2."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_cert_chain(str(cert), str(key))
    except (OSError, ssl.SSLError, ValueError) as exc:
        raise SecurityRefusal(f"cannot load TLS certificate/key: {exc}") from exc
    return context


# -- CLI (task 8) ---------------------------------------------------------


def mask_control(value: str) -> str:
    """Render every Unicode ``Cc`` character as ``\\xNN`` / ``\\uNNNN`` (IC-6)."""
    rendered: list[str] = []
    for char in str(value):
        if unicodedata.category(char) == "Cc":
            code = ord(char)
            rendered.append("\\x%02x" % code if code <= 0xFF else "\\u%04x" % code)
        else:
            rendered.append(char)
    return "".join(rendered)


def _mask_tree(value: Any) -> Any:
    """Recursively mask control characters in a JSON-like structure."""
    if isinstance(value, str):
        return mask_control(value)
    if isinstance(value, list):
        return [_mask_tree(item) for item in value]
    if isinstance(value, dict):
        return {mask_control(str(key)): _mask_tree(item) for key, item in value.items()}
    return value


def _process_alive(pid: int) -> bool:
    """Best-effort liveness probe; ``PermissionError`` means the pid is alive."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError as exc:
        return isinstance(exc, PermissionError)
    return True


def ensure_no_serve_running(state_dir: Path) -> io.IOBase:
    """Refuse while ``serve`` holds the state directory, else lock it (IC-8).

    The returned handle owns an exclusive flock until it is closed; keep it open
    for as long as the registry is used. The flock also sees a server in another
    PID namespace (``docker run`` against its volume), which the pid cannot.
    """
    state_dir = Path(state_dir)
    try:
        pid = int((state_dir / SERVE_PID_FILE).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pid = None
    # Our own pid is a leftover: a restarted container is PID 1 again.
    if pid is not None and pid != os.getpid() and _process_alive(pid):
        raise RegistryError("serve_running",
                            f"fleet server is running (pid {pid}); stop it first")
    if fcntl is None:
        return io.BytesIO()
    ensure_state_dir(state_dir)
    handle = os.fdopen(os.open(state_dir / SERVE_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600),
                       "r+b")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        handle.close()
        raise RegistryError("serve_running", "state directory is locked by a running "
                            "fleet server or CLI command; stop it first") from exc
    return handle


def ensure_admin_token(state_dir: Path, cli_file: Path | None = None) -> str:
    """Resolve the fleet admin token from file or create it (IC-6).

    Only ``--admin-token-file`` and ``<state-dir>/admin.token`` are read; the
    environment and the request URL never carry the token.

    An explicit ``--admin-token-file`` is authoritative: when it is missing,
    empty or not a private file the call raises instead of silently falling
    back to (or generating) ``<state-dir>/admin.token`` -- otherwise a typo in
    the operator's path would be masked by a freshly generated token that the
    operator never learns.
    """
    state_dir = Path(state_dir)
    if cli_file is not None:
        path = Path(cli_file)
        value = read_secret_file(path)  # FleetProtocolError: fail closed (0600)
        if not value:
            raise RegistryError("admin_token_file_unusable",
                                f"--admin-token-file {path} is missing or empty")
        return value
    path = state_dir / ADMIN_TOKEN_FILE
    if value := read_secret_file(path):
        return value
    token = new_token()
    ensure_state_dir(state_dir)
    with os.fdopen(create_private_file(path), "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    print(f"created fleet admin token: {path}")
    return token


def _state_dir(value: str) -> Path:
    return Path(value).expanduser()


def _open_registry(state_dir: Path) -> Registry:
    return Registry(Path(state_dir), AuditLog(Path(state_dir) / AUDIT_FILE, "server"))


def _prepare_token_file(out: Path) -> int:
    """Validate the ``--out`` target and create it exclusively (0600) up front.

    Called BEFORE the registry mutation: a bad ``--out`` path must abort
    before an instance is registered or rotated, otherwise the only copy of
    the plaintext token is lost (the registry stores hashes only).
    """
    if not out.parent.is_dir():
        raise RegistryError("out_dir_missing", f"directory does not exist: {out.parent}")
    try:
        return create_private_file(out)
    except FileExistsError as exc:
        raise RegistryError("out_exists", f"refusing to overwrite {out}") from exc


def _finish_token_file(fd: int, out: Path, token: str) -> None:
    """Write the token into the pre-created ``--out`` file and fsync it (IC-6)."""
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _cert_fingerprint_from_file(path: Path) -> str:
    """Compute ``sha256:<hex>`` from the first certificate of a PEM file (IC-12)."""
    try:
        der = ssl.PEM_cert_to_DER_cert(path.read_text(encoding="ascii"))
    except (OSError, ValueError) as exc:
        raise RegistryError("invalid_certificate", f"cannot read {path}: {exc}") from exc
    return cert_fingerprint(der)


def cmd_issue_token(args: argparse.Namespace) -> int:
    """Create a registry entry and write the token only to ``--out``."""
    state_dir, out = _state_dir(args.state_dir), Path(args.out).expanduser()
    if out.exists():
        raise RegistryError("out_exists", f"refusing to overwrite {out}")
    fingerprint = _cert_fingerprint_from_file(Path(args.tls_cert).expanduser()) \
        if args.tls_cert else None
    with ensure_no_serve_running(state_dir):
        fd = _prepare_token_file(out)
        try:
            token, instance_id, deadline = _open_registry(state_dir).issue(
                args.name, args.enroll_hours)
        except BaseException:
            os.close(fd)
            out.unlink(missing_ok=True)
            raise
        _finish_token_file(fd, out, token)
        print(f"instance_id: {instance_id}")
        print(f"enroll_deadline: {deadline}")
        print(f"token_file: {out}")
        if fingerprint:
            print(f"fingerprint: {fingerprint}")
        return 0


def cmd_rotate_token(args: argparse.Namespace) -> int:
    """Rotate an instance token; the successor goes only to ``--out``."""
    state_dir, out = _state_dir(args.state_dir), Path(args.out).expanduser()
    if out.exists():
        raise RegistryError("out_exists", f"refusing to overwrite {out}")
    with ensure_no_serve_running(state_dir):
        fd = _prepare_token_file(out)
        try:
            token = _open_registry(state_dir).rotate(
                args.instance, args.grace_hours, bool(args.immediate))
        except BaseException:
            os.close(fd)
            out.unlink(missing_ok=True)
            raise
        _finish_token_file(fd, out, token)
        mode = "immediate" if args.immediate else "grace_hours: %d" % args.grace_hours
        print(f"instance_id: {args.instance}\nrotation: {mode}\ntoken_file: {out}")
        return 0


def cmd_revoke(args: argparse.Namespace) -> int:
    """Revoke an instance; the entry stays as a tombstone."""
    state_dir = _state_dir(args.state_dir)
    with ensure_no_serve_running(state_dir):
        _open_registry(state_dir).revoke(args.instance, "server")
        print(f"revoked: {args.instance}")
        return 0


def _status_text(status: Any, *path: str, fallback: str = "-") -> str:
    """Masked instance-supplied status field at ``path``, else ``fallback``."""
    value: Any = status
    for key in path:
        if not isinstance(value, dict):
            return fallback
        value = value.get(key)
    if isinstance(value, list):
        value = ",".join(str(item) for item in value) or None
    return mask_control(value) if isinstance(value, str) and value else fallback


def _print_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    print("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)).rstrip())
    for row in rows:
        print("  ".join(c.ljust(widths[i]) for i, c in enumerate(row)).rstrip())


def cmd_list(args: argparse.Namespace) -> int:
    """List instances as a masked table or masked JSON (IC-6, AC-50)."""
    masked = _mask_tree(_open_registry(_state_dir(args.state_dir)).instances_view())
    if args.json:
        print(json.dumps(masked, ensure_ascii=True))
        return 0
    rows: list[list[str]] = []
    for item in masked["instances"]:
        name = str(item.get("name", ""))
        if item.get("name_mismatch"):
            name = f"{name} [name mismatch]"
        status = item.get("status")
        rows.append([name, str(item.get("state", "")), str(item.get("liveness", "")),
                     _status_text(status, "agent_meta_version"),
                     _status_text(status, "providers"),
                     _status_text(status, "health", "state")])
    if not rows:
        print("no instances")
        return 0
    _print_table(["NAME", "STATE", "LIVENESS", "VERSION", "PROVIDERS", "HEALTH"], rows)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Run the HTTP(S) fleet server: fail closed, TLS, limits and flush (IC-6/11/12)."""
    state_dir, host = _state_dir(args.state_dir), args.host
    cert = Path(args.tls_cert).expanduser() if args.tls_cert else None
    key = Path(args.tls_key).expanduser() if args.tls_key else None
    if not fleet_protocol.is_loopback(host) and not (cert and key):
        print("refusing to bind on non-loopback host without TLS "
              "(--tls-cert/--tls-key)", file=sys.stderr)
        return 2
    write_token = None
    if args.write_token_file is not None:
        write_token_path = Path(args.write_token_file).expanduser()
        # The operator supplies this file (spec IC-6): no auto-generation.
        if not write_token_path.exists():
            print(f"write token file not found: {write_token_path}", file=sys.stderr)
            return 1
        try:
            write_token = (read_secret_file(write_token_path))
        except FleetProtocolError as exc:
            print(f"error: {exc.code}: {exc}", file=sys.stderr)
            return 2
        if not write_token:
            print(f"write token file is empty: {write_token_path}", file=sys.stderr)
            return 1
    auth_config = None
    if args.config is not None:
        try:
            auth_config = load_auth_config(Path(args.config).expanduser())
        except FleetAuthError as exc:
            print(f"error: {exc.code}: {exc}", file=sys.stderr)
            return 1
    oidc_validator = None
    break_glass_token = True if auth_config is None else auth_config.break_glass_token
    if auth_config is not None and auth_config.oidc.enabled:
        try:
            oidc_validator = build_oidc_validator(auth_config)
        except FleetAuthError as exc:
            print(f"error: {exc.code}: {exc}", file=sys.stderr)
            return 1
        print(f"OIDC enabled: issuer {auth_config.oidc.issuer} "
              f"(break-glass token "
              f"{'accepted' if break_glass_token else 'disabled'})")
        print("OIDC logout: " + (
            mask_control(oidc_validator.end_session_endpoint)
            or "proxy session only (no end_session_endpoint)"))
        if oidc_validator.end_session_error:
            print("warning: OIDC end_session_endpoint discovery failed: "
                  + mask_control(oidc_validator.end_session_error), file=sys.stderr)
    serve_lock = ensure_no_serve_running(state_dir)  # held until shutdown is done
    context = build_ssl_context(cert, key) if cert and key else None
    fingerprint = _cert_fingerprint_from_file(cert) if cert else ""
    audit = AuditLog(state_dir / AUDIT_FILE, "server")
    registry = Registry(state_dir, audit)
    token_file = Path(args.admin_token_file).expanduser() if args.admin_token_file else None
    agent_meta_root = _SCRIPTS_DIR.parent
    project_config_path = Path(args.project_config).expanduser() if args.project_config else None
    server = FleetHTTPServer(
        (host, args.port), FleetHandler, registry=registry, broker=CommandBroker(audit),
        admin_token=(ensure_admin_token(state_dir, token_file)),
        ui_path=_SCRIPTS_DIR.parent / "docs" / "ui" / "fleet-ui.html",
        ssl_context=context, write_token=write_token,
        oidc_validator=oidc_validator, break_glass_token=(break_glass_token),
        agent_meta_root=agent_meta_root, project_config_path=project_config_path)
    pid_file = state_dir / SERVE_PID_FILE
    stop = threading.Event()

    def flush() -> None:
        while not stop.wait(FLUSH_INTERVAL):
            registry.save(force=True)

    # SIGTERM (container stop) shuts down like Ctrl-C; PID 1 would otherwise ignore it.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        try:
            pid_file.unlink()  # stale file: ensure_no_serve_running proved no owner
        except OSError:
            pass
        with os.fdopen(create_private_file(pid_file), "w", encoding="utf-8") as handle:
            handle.write(f"{os.getpid()}\n")
        print(f"fleet server listening on {'https' if context else 'http'}://{host}:"
              f"{server.server_address[1]} (state-dir {state_dir})")
        if fingerprint:
            print(f"fingerprint: {fingerprint}")
        threading.Thread(target=flush, name="fleet-flush", daemon=True).start()
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        registry.save(force=True)
        try:
            pid_file.unlink()
        except OSError:
            pass
        serve_lock.close()
    return 0


def canonical_args_digest(args: Mapping[str, Any]) -> str:
    """Return the sha256 over a deterministic JSON encoding of ``args``."""
    payload = json.dumps(args, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_token_matches(provided: str | None, expected: str | None) -> bool:
    """Constant-time write-token check; empty inputs never match (AC-11)."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _binding_digest(instance_id: str, command_type: str,
                    args: Mapping[str, Any]) -> str:
    """Digest over exactly the triple a nonce is bound to (IC-14)."""
    canonical = json.dumps([instance_id, command_type, canonical_args_digest(args)],
                           separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class NonceStore:
    """Single-use confirmation nonces for write commands (spec IC-14).

    A nonce is bound to ``(instance_id, command_type, canonical_args_digest)``
    and valid for ``ttl`` seconds. It is single-use: any ``consume`` that finds
    the nonce burns it, even when the binding does not match, so a stolen nonce
    cannot be retried with other args. Expired entries are pruned on every
    ``issue``/``consume``; above ``max_entries`` the oldest entry is dropped.
    The store is in-memory and thread-safe; comparisons use
    ``hmac.compare_digest`` (AC-11), never ``==``.
    """

    def __init__(self, ttl: int = 60, max_entries: int = 1024,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        # nonce -> (issued_at, binding_digest); insertion order = age order.
        self._entries: dict[str, tuple[float, str]] = {}

    def _prune(self, now: float) -> None:
        """Drop expired entries; caller holds the lock."""
        expired = [nonce for nonce, (issued, _) in self._entries.items()
                   if now - issued > self._ttl]
        for nonce in expired:
            del self._entries[nonce]

    def issue(self, instance_id: str, command_type: str,
              args: Mapping[str, Any]) -> str:
        """Create and store a fresh nonce for the given binding."""
        nonce = secrets.token_urlsafe(16)
        binding = _binding_digest(instance_id, command_type, args)
        now = self._clock()
        with self._lock:
            self._prune(now)
            while len(self._entries) >= self._max_entries:
                oldest = next(iter(self._entries), None)
                if oldest is None:
                    break
                del self._entries[oldest]
            self._entries[nonce] = (now, binding)
        return nonce

    def consume(self, nonce: str, instance_id: str, command_type: str,
                args: Mapping[str, Any]) -> bool:
        """Burn ``nonce`` and return whether it matched the full binding."""
        if not nonce:
            return False
        binding = _binding_digest(instance_id, command_type, args)
        now = self._clock()
        with self._lock:
            self._prune(now)
            entry = self._entries.pop(nonce, None)
            if entry is None:
                return False
            return hmac.compare_digest(entry[1], binding)


def _header(headers: Mapping[str, str], name: str) -> str | None:
    """Read a header case-insensitively from a mapping or ``HTTPMessage``."""
    value = headers.get(name)
    return value if value is not None else headers.get(name.lower())


def check_write_gates(server: Any, instance_row: Mapping[str, Any], command_type: str,
                      args: Mapping[str, Any], headers: Mapping[str, str],
                      confirm_nonce: str | None) -> None:
    """Enforce the IC-14 write gate chain for one command request.

    Order is binding: write token, instance tombstone state, instance
    ``allow_remote_write``, F1 offline check, then the single-use confirmation
    nonce. Raises ``_HttpError`` (or ``_ConfirmRequired`` carrying the new
    nonce) on refusal; returns ``None`` when the command may be enqueued. Read
    commands never reach this function (AC-40).
    """
    instance_id = str(instance_row["instance_id"])
    if server.write_token is not None:
        if not write_token_matches(_header(headers, "X-Fleet-Write-Token"),
                                   server.write_token):
            server.audit.append("write_gate_denied", outcome="denied",
                                instance_id=instance_id, command=command_type,
                                actor="dashboard", detail="write_reauth_required")
            raise _HttpError("write_reauth_required",
                             "missing or invalid X-Fleet-Write-Token", 401)
    if instance_row.get("state") == "revoked":
        # A revoked instance is a tombstone: it keeps no valid reported
        # ``allow_remote_write``, so without this check the chain would report
        # ``write_disabled`` and hide the real reason (AC-12, IC-10).
        server.audit.append("write_gate_denied", outcome="denied",
                            instance_id=instance_id, command=command_type,
                            actor="dashboard", detail="instance_revoked")
        raise _HttpError("instance_revoked",
                         f"{instance_id} has been revoked", 403)
    status = instance_row.get("status")
    if not (isinstance(status, Mapping) and status.get("allow_remote_write") is True):
        server.audit.append("write_gate_denied", outcome="denied",
                            instance_id=instance_id, command=command_type,
                            actor="dashboard", detail="write_disabled")
        raise _HttpError("write_disabled",
                         "instance has not enabled fleet.allow-remote-write", 403)
    liveness = instance_row.get("liveness")
    if liveness in ("offline", "never"):
        # Before the nonce so a confirmation is never burned on a dead instance.
        raise _HttpError("instance_offline", f"{instance_id} is {liveness}", 409)
    if not confirm_nonce or not server.nonces.consume(
            confirm_nonce, instance_id, command_type, args):
        fresh = server.nonces.issue(instance_id, command_type, args)
        server.audit.append("confirm_issued", outcome="ok", instance_id=instance_id,
                            command=command_type, actor="dashboard",
                            detail="confirmation_required")
        raise _ConfirmRequired("confirm the write command with confirm_nonce", fresh)
    server.audit.append("confirm_used", outcome="ok", instance_id=instance_id,
                        command=command_type, actor="dashboard")


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser; no flag ever accepts a token value (IC-6)."""
    parser = argparse.ArgumentParser(
        prog="fleet-server.py",
        description="agent-meta fleet server: instance registry and enrollment CLI")
    sub = parser.add_subparsers(dest="command")

    def command(name: str, help_text: str, handler: Callable[[Any], int]) -> Any:
        node = sub.add_parser(name, help=help_text)
        node.add_argument("--state-dir", default=STATE_DIR_DEFAULT)
        node.set_defaults(handler=handler)
        return node

    serve = command("serve", "run the fleet server", cmd_serve)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=fleet_protocol.DEFAULT_PORT)
    serve.add_argument("--tls-cert", default=None)
    serve.add_argument("--tls-key", default=None)
    serve.add_argument("--admin-token-file", default=None)
    serve.add_argument("--write-token-file", type=Path, default=None,
                       help="enable write re-auth: write commands require a "
                            "matching X-Fleet-Write-Token header")
    serve.add_argument("--config", default=None,
                       help="project config file (YAML): reads auth.oidc.* and "
                            "auth.break_glass_token; without it OIDC stays off")
    serve.add_argument("--project-config", type=Path, default=None,
                       help="project config YAML for model-catalog source config "
                            "(read-only); defaults to <agent-meta-root>/.meta-config/project.yaml when present")

    issue = command("issue-token", "issue a token for a new instance", cmd_issue_token)
    issue.add_argument("--name", required=True)
    issue.add_argument("--out", required=True)
    issue.add_argument("--enroll-hours", type=int, default=DEFAULT_ENROLL_HOURS)
    issue.add_argument("--tls-cert", default=None)

    rotate = command("rotate-token", "rotate an instance token", cmd_rotate_token)
    rotate.add_argument("--instance", required=True)
    rotate.add_argument("--out", required=True)
    grace = rotate.add_mutually_exclusive_group()
    grace.add_argument("--grace-hours", type=int, default=DEFAULT_GRACE_HOURS)
    grace.add_argument("--immediate", action="store_true")

    revoke = command("revoke", "revoke an instance", cmd_revoke)
    revoke.add_argument("--instance", required=True)

    listing = command("list", "list known instances", cmd_list)
    listing.add_argument("--json", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns 0 ok, 1 usage/state error, 2 security refusal."""
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help(sys.stderr)
        return 1
    try:
        return handler(args)
    except SecurityRefusal as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (RegistryError, FleetProtocolError) as exc:
        print(f"error: {exc.code}: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
