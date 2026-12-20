"""Fleet instance client — settings, pinned transport, heartbeat, poll, read and
write handlers (F1 + F2 Phase 3).

Failure-closed configuration (:class:`FleetSettings`, :class:`FleetConfigError`,
:func:`load_fleet_settings`) plus :class:`FleetClient` with pinned TLS transport,
enroll, heartbeat, long-poll, the read handlers ``get-logs``/``get-config`` and
the write worker ``fleet-write`` (one fleet-triggered write at a time, behind
the module-wide ``FLEET_WRITE_GATE``, IC-4/IC-14).

Token transport (A4): ``fleet.token-file`` is the only source, read as a
``0600`` file and sent as an ``Authorization: Bearer`` header. Neither the
environment nor the URL carries a token; a missing or empty token file disables
Fleet with ``token_missing`` (fail closed) and is reported once -- stderr plus
one audit row per outage -- instead of failing silently. Write commands run only
when handlers are
injected, never on the poll thread; config errors never abort the admin server
(AC-2, R-9) — they surface as :class:`FleetConfigError`.
"""

from __future__ import annotations

import collections
import copy
import datetime
import hashlib
import hmac
import http.client
import json
import os
import queue
import random
import re
import ssl
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import fleet_protocol
from .config import load_config
from .redaction import contains_redaction_marker, redact_config, redact_text

STATE_FILE: str = ".meta-viz/fleet-state.json"  # revocation kill switch (IC-4)
AUDIT_FILE: str = ".meta-viz/fleet-audit.log"  # client-side JSONL audit (IC-9)
SYNC_STATUS_FILE: str = ".meta-viz/sync-status.json"  # last-run record (K7, AC-16)
#: Fixed ``get-logs`` source allowlist; nothing else is ever tailed (IC-4, K3).
LOG_SOURCES: Mapping[str, str] = {"sync": "sync.log",
                                  "admin-server": ".meta-viz/admin-server.log"}
CONFIG_RELATIVE_PATH: tuple[str, ...] = (".meta-config", "project.yaml")
DEFAULT_HEARTBEAT_INTERVAL, MIN_HEARTBEAT_INTERVAL, MAX_HEARTBEAT_INTERVAL = 30, 10, 300
MAX_FINGERPRINTS: int = 2
REQUEST_TIMEOUT: float = 35.0
POLL_WAIT: int = 25
BACKOFF_MIN, BACKOFF_MAX = 5.0, 300.0  # 5 s → 300 s (IC-4)
BACKOFF_FACTOR, BACKOFF_JITTER = 2.0, 0.2
REVOKED_CODES: tuple[str, ...] = ("instance_revoked", "enroll_expired")
#: IC-4/IC-7 limits: tail window, per-line cut, line bounds, ack-result caps.
MAX_TAIL_BYTES, MAX_LOG_LINE = 64 * 1024, 2000
DEFAULT_LOG_LINES, MAX_LOG_LINES = 100, 200
MAX_LOGS_RESULT, MAX_CONFIG_RESULT, MAX_REASONS = 64 * 1024, 512 * 1024, 10
#: ``fleet-status-v1.model_catalog`` cap (spec IC-6, #1609): one summary row
#: per provider, field limits are enforced by the wire schema itself.
MODEL_CATALOG_MAX_ITEMS: int = 64
#: models.dev catalog source for the heartbeat summary (IC-6, RVW3-1609-01).
#: The fleet client feeds ``provider_catalog``'s ``modelsdev`` adapter itself:
#: without a loader that adapter is "not registered" and every live model of
#: Claude/Gemini/Copilot would report an empty ``source`` and ``count: 0``.
MODELSDEV_API_URL: str = "https://models.dev/api.json"
MODELSDEV_USER_AGENT: str = "agent-meta-fleet"
MODELSDEV_TTL_SECONDS: float = 3600.0
#: Negative cache for a failed fetch: three parallel providers must not turn
#: one unreachable endpoint into three requests per heartbeat.
MODELSDEV_ERROR_TTL_SECONDS: float = 60.0
MODELSDEV_MAX_BYTES: int = 32 * 1024 * 1024

WriteHandler = Callable[[Mapping[str, Any]], Mapping[str, Any]]
#: Fleet-own busy gate (D11, IC-4, AC-39, AC-52). Module-wide on purpose: one
#: fleet-triggered write at a time across all FleetClient instances in this
#: process, and it survives a FleetClient restart. Admin-UI syncs do not take
#: this gate -- parallel admin-UI and fleet syncs are accepted risk R-16.
FLEET_WRITE_GATE: threading.Semaphore = threading.Semaphore(1)
#: Write-path limits (F2, IC-4/IC-14): a single hand-off slot, in-memory
#: ``command_id`` dedupe depth, the PA-3 fallback wait for the ``accepted``
#: ack before the worker runs a handler, and the error-message cut length.
WRITE_QUEUE_SIZE, WRITE_DEDUPE_LIMIT = 1, 256
WRITE_ACCEPT_WAIT: float = 25.0
#: Slice of ``WRITE_ACCEPT_WAIT``: the wait is polled in these steps so a
#: ``stop()`` is honoured instead of blocking the worker for the full timeout.
WRITE_ACCEPT_SLICE: float = 0.5
MAX_WRITE_ERROR_MESSAGE: int = 500
#: ``put-config`` allowlist (O-F3-Default) and the never-writable sections
#: (AC-41); the blocklist wins over any allowlist, even an extended one.
REMOTE_WRITE_ALLOWLIST: tuple[str, ...] = (
    "dod-preset", "rules-preset", "conventions-preset", "tier-preset", "speech-mode",
    "max-parallel-agents", "ai-providers", "platforms", "roles", "model-overrides",
    "model-catalog-hotload")
REMOTE_NEVER_WRITABLE: tuple[str, ...] = (
    "fleet", "admin-ui", "hooks", "repo_containment", "variables", "mcp-servers",
    "mcp-registry", "plugins", "environments", "allow-committed-secrets",
    "provider-isolation", "provider-isolation-exceptions", "auth")
MAX_CONFIG_OPS: int = 20
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_OP_PATH_RE = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$")
_DEFAULT_PORTS = {"http": 80, "https": 443}  # when the URL carries no port
KNOWN_KEYS = frozenset({"enabled", "url", "token-file", "cert-fingerprint",
                        "allow-remote-write", "heartbeat-interval"})
ERR_TLS_REQUIRED, ERR_FINGERPRINT_REQUIRED = "tls_required", "fingerprint_required"
ERR_INVALID_URL, ERR_INVALID_INTERVAL = "invalid_url", "invalid_interval"
ERR_TOKEN_MISSING, ERR_INSECURE_TOKEN_FILE = "token_missing", "insecure_token_file"
ERR_INVALID_FINGERPRINT = "invalid_fingerprint"


class FleetConfigError(ValueError):
    """Invalid ``fleet.*`` configuration with a stable ``code``; disables Fleet (AC-2)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class FleetSettings:
    """Validated, immutable fleet settings; ``fingerprints`` empty only for loopback-http."""

    url: str
    host: str
    port: int
    use_tls: bool
    token_file: Path
    fingerprints: tuple[str, ...]
    allow_remote_write: bool
    heartbeat_interval: int

def load_fleet_settings(root: Path) -> FleetSettings | None:
    """Validated settings for ``root``, or ``None`` when the ``fleet`` block is absent,
    not a mapping or not ``enabled: true`` (AC-1); other defects raise.

    ``fleet.token-file`` is mandatory: the client accepts no token from the
    environment or the URL, so a block without it fails closed (IC-5)."""
    config_path = Path(root).joinpath(*CONFIG_RELATIVE_PATH)
    if not config_path.is_file(): return None
    config = load_config(config_path)
    if not isinstance(config, Mapping):
        _warn(f"fleet: {config_path} does not contain a mapping; fleet disabled")
        return None
    raw_block = config.get("fleet")
    if not isinstance(raw_block, Mapping):
        if raw_block is not None:
            _warn("fleet: expected a mapping under 'fleet' in "
                  f"{config_path}, got {type(raw_block).__name__}; fleet disabled")
        return None
    if unknown := sorted(str(key) for key in raw_block if key not in KNOWN_KEYS):
        _warn(f"fleet: unknown key(s) in {config_path} under 'fleet': " + ", ".join(unknown))
    if raw_block.get("enabled") is not True: return None  # strict: "yes"/"1" never enable
    url, host, port, use_tls = _parse_url(raw_block.get("url"))
    if not use_tls and not fleet_protocol.is_loopback(host):
        raise FleetConfigError(ERR_TLS_REQUIRED, f"plain http is allowed only for loopback hosts; "
                               f"got {url!r} (configure https with fleet.cert-fingerprint)")
    fingerprints = _parse_fingerprints(raw_block.get("cert-fingerprint"))
    if use_tls and not fingerprints:
        raise FleetConfigError(ERR_FINGERPRINT_REQUIRED, f"https URL {url!r} requires fleet.cert-fingerprint (A8)")
    heartbeat_interval = _parse_interval(raw_block.get("heartbeat-interval"))
    token_file = _resolve_token_file(raw_block.get("token-file"), Path(root))
    if token_file is None:
        raise FleetConfigError(ERR_TOKEN_MISSING, "no fleet token: set fleet.token-file to a "
                               "0600 token file (no token is accepted from the environment, "
                               "the URL, project.yaml or the command line)")
    _check_token_file_mode(token_file)
    return FleetSettings(url=url, host=host, port=port, use_tls=use_tls,
                         token_file=token_file, fingerprints=fingerprints,
                         allow_remote_write=raw_block.get("allow-remote-write") is True,
                         heartbeat_interval=heartbeat_interval)

def _parse_url(value: Any) -> tuple[str, str, int, bool]:
    """Split and validate ``fleet.url``; returns url, host, port, use_tls (IC-1)."""
    raw = value.strip() if isinstance(value, str) else ""
    if not raw: raise FleetConfigError(ERR_INVALID_URL, "fleet.url is required and must be a string")
    parts = urlsplit(raw)
    reason = ""
    if parts.scheme not in _DEFAULT_PORTS: reason = "must start with http:// or https://"
    elif parts.path or parts.query or parts.fragment: reason = "must not carry a path, query or fragment"
    elif parts.username is not None or parts.password is not None or "@" in parts.netloc:
        reason = "must not embed credentials"
    elif not parts.hostname: reason = "has no host"
    if reason: raise FleetConfigError(ERR_INVALID_URL, f"fleet.url {reason}: {raw!r}")
    try: port = parts.port
    except ValueError: raise FleetConfigError(ERR_INVALID_URL, f"fleet.url has an invalid port: {raw!r}")
    port = _DEFAULT_PORTS[parts.scheme] if port is None else port
    return f"{parts.scheme}://{parts.netloc}", parts.hostname or "", port, parts.scheme == "https"

def _parse_fingerprints(value: Any) -> tuple[str, ...]:
    """Normalize ``fleet.cert-fingerprint``; malformed input fails closed (A8, AC-3)."""
    if value is None: return ()
    if isinstance(value, (list, tuple)): raw_items = list(value)
    elif isinstance(value, str): raw_items = [value]
    else: raise FleetConfigError(ERR_INVALID_FINGERPRINT, "fleet.cert-fingerprint must be a string or a "
                                f"list of at most {MAX_FINGERPRINTS} strings, got {type(value).__name__}")
    if len(raw_items) > MAX_FINGERPRINTS:
        raise FleetConfigError(ERR_INVALID_FINGERPRINT,
                               f"fleet.cert-fingerprint allows at most {MAX_FINGERPRINTS} entries")
    normalized: list[str] = []
    for item in raw_items:
        if not isinstance(item, str): raise FleetConfigError(ERR_INVALID_FINGERPRINT, "fleet.cert-fingerprint "
                                                            f"entries must be strings, got {type(item).__name__}")
        try: fingerprint = fleet_protocol.normalize_fingerprint(item)
        except fleet_protocol.FleetProtocolError as exc: raise FleetConfigError(ERR_INVALID_FINGERPRINT, str(exc))
        if fingerprint not in normalized: normalized.append(fingerprint)
    return tuple(normalized)

def _parse_interval(value: Any) -> int:
    """Validate ``fleet.heartbeat-interval``: int in 10..300, default 30 (IC-1)."""
    if value is None: return DEFAULT_HEARTBEAT_INTERVAL
    # bool is an int subclass but never a valid interval.
    if isinstance(value, bool) or not isinstance(value, int):
        raise FleetConfigError(ERR_INVALID_INTERVAL, "fleet.heartbeat-interval must be an integer "
                               f"number of seconds, got {type(value).__name__}")
    if not MIN_HEARTBEAT_INTERVAL <= value <= MAX_HEARTBEAT_INTERVAL:
        raise FleetConfigError(ERR_INVALID_INTERVAL, f"fleet.heartbeat-interval must be "
                               f"{MIN_HEARTBEAT_INTERVAL}-{MAX_HEARTBEAT_INTERVAL} seconds, got {value}")
    return value

def _resolve_token_file(value: Any, root: Path) -> Path | None:
    """Resolve ``fleet.token-file`` (root-relative, absolute or ``~`` expanded)."""
    if value is None: return None
    if not isinstance(value, str):
        raise FleetConfigError(ERR_TOKEN_MISSING, "fleet.token-file must be a path string, "
                               f"got {type(value).__name__}; no fleet token available")
    raw = value.strip()
    if not raw: return None
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else root / candidate

def _check_token_file_mode(token_file: Path) -> None:
    """Enforce POSIX group/other bits via ``read_secret_file`` (AC-4, AC-49)."""
    if not token_file.exists(): return
    try: fleet_protocol.read_secret_file(token_file)
    except fleet_protocol.FleetProtocolError as exc: raise FleetConfigError(ERR_INSECURE_TOKEN_FILE, str(exc))
    except OSError as exc: raise FleetConfigError(ERR_TOKEN_MISSING, f"cannot read token file {token_file}: {exc}")

def _warn(message: str) -> None:
    """Best-effort stderr warning; never raises."""
    try:
        print(message, file=sys.stderr)
    except Exception:  # pragma: no cover - stderr replacement in exotic hosts
        pass


class _Halt(Exception):
    """Paused or terminal client state; ``args[0]`` is the reason."""


class _Retry(Exception):
    """Transient failure: back off and retry (IC-4)."""


class _Reject(Exception):
    """Command-level ack error: ``code`` plus ack ``status`` (rejected or error)."""
    def __init__(self, code: str, message: str, status: str = "rejected") -> None:
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass
class _WriteJob:
    """One accepted write command handed from the poll thread to ``fleet-write``."""

    command_id: str
    type: str
    args: Mapping[str, Any]
    #: Set by the poll thread once the ``accepted`` ack was posted (or its send
    #: failed); the worker waits on it so the terminal ack can never overtake it.
    accepted_sent: threading.Event


class FleetClient:
    """Pinned, push-only client (F1, IC-4): ``fleet-heartbeat`` (enroll, then one
    heartbeat per interval), ``fleet-poll`` (read commands) and -- only with
    injected write handlers (F2) -- ``fleet-write`` for serialized writes."""

    def __init__(self, root: Path, settings: FleetSettings, *,
                 write_handlers: Mapping[str, WriteHandler] | None = None,
                 audit: fleet_protocol.AuditLog | None = None) -> None:
        self.root, self.settings = Path(root), settings
        self._write_handlers = dict(write_handlers or {})
        self._audit = audit or fleet_protocol.AuditLog(self.root / AUDIT_FILE, "instance")
        self._stop, self._lock = threading.Event(), threading.Lock()
        self._threads: list[threading.Thread] = []
        self._token_cache: tuple[float, str | None] | None = None
        self._paused_mtime: float | None = None
        self._token_lock = threading.Lock()
        #: Edge-triggered: one warning + audit row per outage, not one per request.
        self._token_outage_noted = False
        self._catalog_warned = False  # one stderr note for a broken catalog
        # F2 write path: one hand-off slot, a bounded in-memory dedupe cache and
        # the command_id -> job map used to signal the ``accepted`` ack (IC-4).
        self._write_queue: queue.Queue = queue.Queue(maxsize=WRITE_QUEUE_SIZE)
        self._seen_commands: collections.OrderedDict = collections.OrderedDict()
        self._seen_lock, self._jobs_lock = threading.Lock(), threading.Lock()
        self._jobs: dict[str, _WriteJob] = {}
    def start(self) -> None:
        """Start the daemon threads; idempotent, fail-closed on revocation."""
        with self._lock:
            if self._threads: return
            (self.root / ".meta-viz").mkdir(parents=True, exist_ok=True, mode=0o700)
            fleet_protocol.cleanup_private_temps(
                self.root / ".meta-viz", ("fleet-state.json", "fleet-audit.log"))
            since, mtime = _revoked_since(self.root), self._token_mtime()
            if since is not None and (mtime is None or mtime <= since):
                _warn(f"fleet: {STATE_FILE} mentions a revocation; not starting")
                return
            self._stop.clear()
            loops = [("fleet-heartbeat", self._heartbeat_loop), ("fleet-poll", self._poll_loop)]
            if self._write_handlers:  # no write handler, no write thread (F1 behaviour)
                loops.append(("fleet-write", self._write_loop))
            for name, loop in loops:
                thread = threading.Thread(target=loop, name=name, daemon=True)
                self._threads.append(thread)
                thread.start()
    def stop(self, *, deregister: bool = False) -> None:
        """Stop the daemon threads (bounded join); optionally revoke instance-side."""
        if deregister: self._deregister()
        with self._lock:
            threads, self._threads = list(self._threads), []
        self._stop.set()
        for thread in threads:
            if thread is not threading.current_thread():
                thread.join(timeout=1)
    def _token_mtime(self) -> float | None:
        try:
            return self.settings.token_file.stat().st_mtime
        except OSError:
            return None
    def _token(self) -> str | None:
        """Token file re-read on mtime change; never the environment (A4).

        A missing, empty or unusable token file yields ``None`` and one note per
        outage (stderr + audit row), not one per request: an inert Fleet must
        not look healthy, and the poll loop must not flood the log with it.
        """
        token_file = self.settings.token_file
        mtime = self._token_mtime()
        if self._token_cache is not None and self._token_cache[0] == mtime:
            return self._token_cache[1]
        try: token = fleet_protocol.read_secret_file(token_file) or None
        except fleet_protocol.FleetProtocolError as exc:
            self._note_token_outage("config_invalid",
                                    f"token file {token_file} is unusable: {exc}")
            return None
        if token is None:
            self._note_token_outage("token_missing",
                                    f"token file {token_file} is missing or empty")
        else:
            self._token_outage_noted = False  # next outage is reported again
        if mtime is not None: self._token_cache = (mtime, token)
        return token
    def _note_token_outage(self, event: str, note: str) -> None:
        """Emit the token-outage warning and audit row at most once (IC-5)."""
        with self._token_lock:
            if self._token_outage_noted: return
            self._token_outage_noted = True
        _warn(f"fleet: {note}; Fleet stays inert ({event})")
        self._audit.append(event, outcome="error", actor="instance", detail=note)
    def token_state(self) -> str:
        """``"ok"``, ``"token_missing"`` or ``"insecure_token_file"`` (banner, IC-5).

        Read-only probe without warning or audit: the rate-limited note belongs
        to the request path (:meth:`_token`), so the banner never turns a
        transient read into a log line.
        """
        try:
            token = fleet_protocol.read_secret_file(self.settings.token_file)
        except fleet_protocol.FleetProtocolError as exc:
            return exc.code
        except OSError:
            return ERR_TOKEN_MISSING
        return "ok" if token else ERR_TOKEN_MISSING
    def token_available(self) -> bool:
        """True when a usable token is readable right now (start banner, IC-5)."""
        return self.token_state() == "ok"
    def _request(self, method: str, path: str,
                 body: Mapping[str, Any] | None = None) -> tuple[int, dict | None]:
        """One pinned connection per request, no keep-alive (IC-4, IC-12)."""
        token = self._token()
        if token is None: raise _Halt("token_missing")
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        host, port = self.settings.host, self.settings.port
        if self.settings.use_tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.minimum_version, context.check_hostname = ssl.TLSVersion.TLSv1_2, False
            context.verify_mode = ssl.CERT_NONE  # trust comes from pinning alone (A8)
            conn: Any = http.client.HTTPSConnection(host, port, context=context, timeout=REQUEST_TIMEOUT)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=REQUEST_TIMEOUT)
        try:
            conn.connect()
            # Pin check after connect and before any request byte (AC-7).
            if self.settings.use_tls and not self._pin_matches(conn): raise _Retry("pin_mismatch")
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            status, raw = response.status, response.read()
        finally:
            conn.close()
        try: data = json.loads(raw.decode("utf-8", "replace"))
        except ValueError: data = None
        return status, data if isinstance(data, dict) else None
    def _pin_matches(self, conn: Any) -> bool:
        """Compare the peer leaf DER with the pins; audit and fail closed (A8)."""
        actual = fleet_protocol.cert_fingerprint(conn.sock.getpeercert(binary_form=True) or b"")
        if any(hmac.compare_digest(actual, pin) for pin in self.settings.fingerprints):
            return True
        self._audit.append("pin_mismatch", outcome="denied", detail=f"peer {actual} matches no pin")
        return False
    def _call(self, method: str, path: str,
              body: Mapping[str, Any] | None = None) -> dict | None:
        """One request with the IC-4 error paths translated into control flow."""
        self._check_pause()
        try:
            status, data = self._request(method, path, body)
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            raise _Retry(f"{type(exc).__name__}: {exc}")
        error = data.get("error") if isinstance(data, Mapping) else None
        code = error.get("code") if isinstance(error, Mapping) else None
        code = code if isinstance(code, str) else ""
        if 200 <= status < 300: return data
        if status == 401:
            self._pause()
            raise _Halt("paused")
        if status == 403 and code in REVOKED_CODES:
            _write_state(self.root, code)
            self._audit.append("revoke", outcome="error", actor="server", detail=code)
            self._stop.set()
            raise _Halt("revoked")
        raise _Retry(f"http {status} {code}".strip())
    def _check_pause(self) -> None:
        """Block every request while a 401 pause is still in effect (IC-4)."""
        if self._paused_mtime is None: return
        if (mtime := self._token_mtime()) is None or mtime <= self._paused_mtime:
            raise _Halt("paused")
        self._paused_mtime = None
    def _pause(self) -> None:
        """401: audit ``auth_failed`` once, then wait for a token change (IC-4)."""
        if self._paused_mtime is not None: return
        mtime = self._token_mtime()
        self._paused_mtime = 0.0 if mtime is None else mtime
        self._audit.append("auth_failed", outcome="denied",
                           detail="token rejected; waiting for a token file change")
    def _heartbeat_loop(self) -> None:
        """Enroll once, then reload ``project.yaml`` and post one heartbeat."""
        attempt, enrolled = 0, False
        while not self._stop.is_set():
            wait = float(self.settings.heartbeat_interval)
            try:
                if not self._fleet_enabled():
                    self._deregister()
                    return
                if enrolled:
                    self._call("POST", "/v1/heartbeat", self.build_status())
                else:
                    status = self.build_status()
                    self._call("POST", "/v1/enroll", {"name": status["name"], "prefix": status["prefix"],
                                                      "agent_meta_version": status["agent_meta_version"]})
                    enrolled = True
                attempt = 0
            except _Halt as halt:
                if halt.args[0] == "revoked": return
            except Exception as exc:  # transient or unexpected: back off, stay alive
                attempt += 1
                wait = self._backoff(attempt)
                if not isinstance(exc, _Retry): _warn(f"fleet: heartbeat cycle failed: {exc}")
            if self._stop.wait(wait): return
    def _poll_loop(self) -> None:
        """Long-poll for read commands, run them and ack each one (IC-4)."""
        attempt = 0
        while not self._stop.is_set():
            try:
                data = self._call("GET", f"/v1/poll?wait={POLL_WAIT}")
                attempt = 0
                for command in (data or {}).get("commands") or ():
                    if self._stop.is_set(): return
                    if isinstance(command, Mapping):
                        ack = self.handle_command(command)
                        try:
                            self._post_ack(str(command.get("command_id", "")), ack)
                        finally:
                            # Fallback hook (PA-3): the write worker only runs a
                            # handler once it saw the ``accepted`` ack, and the
                            # send above swallows failures -- without this call it
                            # would wait the full WRITE_ACCEPT_WAIT (25 s) timeout.
                            self._ack_posted(ack)
                continue
            except _Halt as halt:
                if halt.args[0] == "revoked": return
                wait = float(self.settings.heartbeat_interval)
            except Exception as exc:  # transient or unexpected: back off, stay alive
                attempt += 1
                wait = self._backoff(attempt)
                if not isinstance(exc, _Retry): _warn(f"fleet: poll cycle failed: {exc}")
            if self._stop.wait(wait): return
    def _post_ack(self, command_id: str, body: Mapping[str, Any]) -> None:
        try:
            self._call("POST", "/v1/ack", dict(body, command_id=command_id))
        except (_Halt, _Retry):
            return
    def _deregister(self) -> None:
        try:
            self._call("POST", "/v1/deregister", {"reason": "fleet disabled in config"})
            outcome = "ok"
        except (_Halt, _Retry):
            outcome = "error"
        self._audit.append("deregister", outcome=outcome, actor="instance")
        self._stop.set()
    def _fleet_enabled(self) -> bool:
        config = _config(self.root)
        if not config: return True  # an unreadable config never revokes a healthy instance
        block = config.get("fleet")
        block = block if isinstance(block, Mapping) else {}
        return block.get("enabled") is True
    def _load_write_allowed(self) -> bool:
        """Authoritative write gate, re-read from ``project.yaml`` per write (IC-14).

        Fails closed: a read/parse error, a non-mapping document or a missing
        ``fleet`` block all yield ``False`` (AC-46). Deliberately does NOT use
        ``_fleet_enabled()``: it is cached and returns ``True`` for an
        unreadable config.
        """
        config = _config(self.root)
        if config is None: return False
        block = config.get("fleet")
        if not isinstance(block, Mapping): return False
        return block.get("enabled") is True and block.get("allow-remote-write") is True
    def _register_command_id(self, command_id: str) -> bool:
        """Remember ``command_id`` in a bounded LRU; ``True`` only for a new one."""
        with self._seen_lock:
            known = command_id in self._seen_commands
            self._seen_commands[command_id] = True
            self._seen_commands.move_to_end(command_id)
            while len(self._seen_commands) > WRITE_DEDUPE_LIMIT:
                self._seen_commands.popitem(last=False)
        return not known
    def _forget_command_id(self, command_id: str) -> None:
        """Drop a dedupe entry again: a ``busy``-rejected command never ran.

        Without this the retry of the same command would be rejected as a
        duplicate even though the gate rejection means it was never executed.
        """
        with self._seen_lock:
            self._seen_commands.pop(command_id, None)
    def _handle_write_command(self, command: Mapping[str, Any]) -> dict[str, Any]:
        """Poll-thread part of a write command: gates, dedupe, args, then enqueue."""
        command_id = str(command.get("command_id", ""))
        kind = command.get("type")
        if not isinstance(kind, str) or kind not in self._write_handlers:
            return self._reject_write(command_id, kind, "unknown_command", "unsupported command")
        if not self._load_write_allowed():
            self._audit.append("write_gate_denied", outcome="denied", command_id=command_id,
                               command=str(kind), actor="instance",
                               detail="remote_write_disabled")
            return self._reject_write(command_id, kind, "remote_write_disabled",
                                      "remote writes are disabled by local configuration")
        if not self._register_command_id(command_id):
            return self._reject_write(command_id, kind, "duplicate_command",
                                      "command_id was already seen")
        invalid = validate_write_args(kind, command.get("args"))
        if invalid is not None:
            return self._reject_write(command_id, kind, invalid[0], invalid[1])
        raw_args = command.get("args")
        job = _WriteJob(command_id, kind,
                        raw_args if isinstance(raw_args, Mapping) else {}, threading.Event())
        # The only busy source (D11/IC-4): held until the worker sent its
        # terminal ack, so a queue that is already drained still reports busy.
        if not FLEET_WRITE_GATE.acquire(blocking=False):
            self._forget_command_id(command_id)
            return self._reject_write(command_id, kind, "busy", "a fleet write is already running")
        with self._jobs_lock:
            self._jobs[command_id] = job
        try:
            self._write_queue.put_nowait(job)  # cannot be full: only the gate holder enqueues
        except BaseException:  # never leave the gate held on an enqueue failure
            with self._jobs_lock:
                self._jobs.pop(command_id, None)
            FLEET_WRITE_GATE.release()
            raise
        return _ack(command_id, "accepted")
    def _reject_write(self, command_id: str, kind: Any, code: str, message: str) -> dict[str, Any]:
        """Audit and return a ``rejected`` ack; used only before ``accepted``."""
        self._audit.append("command_rejected", outcome="rejected", command_id=command_id,
                           command=str(kind), actor="instance", detail=code)
        return _ack(command_id, "rejected", error=(code, message))
    def _ack_posted(self, ack: Mapping[str, Any]) -> None:
        """Post-send hook: release the worker once the ``accepted`` ack is out."""
        if not isinstance(ack, Mapping) or ack.get("status") != "accepted": return
        with self._jobs_lock:
            job = self._jobs.get(str(ack.get("command_id", "")))
        if job is not None: job.accepted_sent.set()
    def _wait_accepted(self, job: "_WriteJob") -> bool:
        """Wait for the ``accepted`` ack in stop-aware slices (PA-3 fallback).

        Returns ``False`` when ``stop()`` was requested before the ack: the
        handler is then never started during shutdown. A full timeout still
        returns ``True`` (the PA-3 fallback runs the handler without the ack).
        """
        deadline = time.monotonic() + WRITE_ACCEPT_WAIT
        while not job.accepted_sent.is_set():
            if self._stop.is_set(): return False
            remaining = deadline - time.monotonic()
            if remaining <= 0: return True
            job.accepted_sent.wait(min(WRITE_ACCEPT_SLICE, remaining))
        return True
    def _write_loop(self) -> None:
        """Run accepted write jobs one at a time and ack each with a terminal state."""
        while not self._stop.is_set():
            try:
                job = self._write_queue.get(timeout=1)
            except queue.Empty:
                continue
            try:
                if not self._wait_accepted(job):
                    continue  # stopping: never start a handler after stop()
                body = self._run_write_job(job)
                self._post_ack(job.command_id, body)
                error = body.get("error")
                self._audit.append("command_ack", outcome=str(body.get("status")),
                                   command_id=job.command_id, command=job.type,
                                   actor="instance",
                                   detail=error.get("code", "") if isinstance(error, Mapping) else "")
            finally:
                with self._jobs_lock:
                    self._jobs.pop(job.command_id, None)
                # The gate is released only here (or on the enqueue error path),
                # even when the handler or the ack send failed (IC-4, AC-52).
                FLEET_WRITE_GATE.release()
    def _run_write_job(self, job: _WriteJob) -> dict[str, Any]:
        """Call the injected handler and normalize its result into an ack body."""
        handler = self._write_handlers.get(job.type)
        if handler is None: return _write_failure(job.command_id, "internal_error", "write handler vanished")
        try:
            return _write_result(job.command_id, handler(job.args))
        except Exception as exc:  # never leak a traceback or a secret into an ack/log
            detail = redact_text(f"{type(exc).__name__}: {exc}")[:MAX_WRITE_ERROR_MESSAGE]
            _warn(f"fleet: write command {job.command_id} failed: {detail}")
            return _write_failure(job.command_id, "internal_error", detail)
    def _backoff(self, attempt: int) -> float:
        base = min(BACKOFF_MAX, BACKOFF_MIN * BACKOFF_FACTOR ** max(0, attempt))
        jitter = base * BACKOFF_JITTER
        return max(BACKOFF_MIN, min(BACKOFF_MAX, base + random.uniform(-jitter, jitter)))
    def build_status(self) -> dict[str, Any]:
        """Full ``fleet-status-v1`` body: project, providers, last sync, health (IC-7)."""
        loaded = _config(self.root)
        config = loaded or {}
        project = config.get("project")
        project = project if isinstance(project, Mapping) else {}
        block = config.get("fleet")
        block = block if isinstance(block, Mapping) else {}
        providers = config.get("ai-providers")
        last_sync = read_last_sync(self.root)
        status = {"schema": "fleet-status-v1",
                  "name": str(project.get("name") or "")[:100],
                  "prefix": str(project.get("prefix") or "")[:20],
                  "agent_meta_version": _version(self.root),
                  "providers": [str(p)[:64] for p in providers[:32]]
                  if isinstance(providers, (list, tuple)) else [],
                  "last_sync": last_sync,
                  "health": _health(loaded, last_sync),
                  "allow_remote_write": block.get("allow-remote-write") is True,
                  "heartbeat_interval": self.settings.heartbeat_interval}
        # Additive catalog summary (#1609, IC-6): a broken/slow catalog must
        # never break the heartbeat, so the whole call fails soft to ``[]``.
        try:
            status["model_catalog"] = _catalog_summary(self.root, config)
        except Exception as exc:  # noqa: BLE001 - heartbeat stays alive
            if not self._catalog_warned:
                self._catalog_warned = True
                _warn(f"fleet: model catalog summary unavailable: {exc}")
            status["model_catalog"] = []
        return status

    def handle_command(self, command: Mapping[str, Any]) -> dict[str, Any]:
        """Run one command (read inline, write via the worker) and return the ack body."""
        command_id = str(command.get("command_id", ""))
        kind = command.get("type")
        if isinstance(kind, str) and kind in fleet_protocol.WRITE_COMMANDS:
            return self._handle_write_command(command)
        args = command.get("args")
        args = args if isinstance(args, Mapping) else {}
        handler = _READ_HANDLERS.get(kind) if isinstance(kind, str) else None
        if handler is None: return _ack(command_id, "rejected", error=("unknown_command", "unsupported command"))
        try:
            return _ack(command_id, "ok", result=handler(self, args))
        except _Reject as exc:
            return _ack(command_id, exc.status, error=(exc.code, exc.message))
        except Exception as exc:  # never leak a traceback into an ack
            _warn(f"fleet: command {command_id} failed: {exc}")
            return _ack(command_id, "error", error=("internal_error", "command failed"))
    def _handle_get_logs(self, args: Mapping[str, Any]) -> dict[str, Any]:
        """``get-logs``: allowlisted source, 1-200 lines, result <= 64 KiB (IC-4)."""
        source = args.get("source")
        if not isinstance(source, str) or source not in LOG_SOURCES:
            raise _Reject("invalid_args", "source must be one of: " + ", ".join(sorted(LOG_SOURCES)))
        lines = args.get("lines", DEFAULT_LOG_LINES)
        if isinstance(lines, bool) or not isinstance(lines, int) or not 1 <= lines <= MAX_LOG_LINES:
            raise _Reject("invalid_args", f"lines must be an integer 1-{MAX_LOG_LINES}")
        rows = tail_log(self.root, source, lines)
        low, high = 0, len(rows)  # widest suffix of newest lines that still fits
        while low < high:
            mid = (low + high + 1) // 2
            if _json_size({"source": source, "lines": rows[len(rows) - mid:]}) <= MAX_LOGS_RESULT:
                low = mid
            else: high = mid - 1
        return {"source": source, "lines": rows[len(rows) - low:]}
    def _handle_get_config(self, args: Mapping[str, Any]) -> dict[str, Any]:
        """``get-config``: only ``key: project``, allowlist-redacted, hashed (IC-3).

        Deliberately reads the BASE ``project.yaml`` (``load_config``): the
        machine-local overlay never leaves its machine, and ``sha256`` is the
        hash of the base file's raw bytes.
        """
        key = args.get("key")
        if not isinstance(key, str) or key != "project": raise _Reject("invalid_args", "key must be 'project'")
        path = self.root.joinpath(*CONFIG_RELATIVE_PATH)
        try: sha256, config = config_file_sha256(path), load_config(path)
        except (SystemExit, Exception):  # unreadable or invalid project.yaml
            raise _Reject("internal_error", "project.yaml is not loadable", "error")
        result = {"key": "project", "sha256": sha256,
                  "config": redact_config(config if isinstance(config, Mapping) else {})}
        if _json_size(result) > MAX_CONFIG_RESULT:
            raise _Reject("internal_error", "config view exceeds 512 KiB", "error")
        return result

def config_file_sha256(path: Path) -> str:
    """SHA-256 (64 lowercase hex) of the raw file bytes on disk (IC-4, IC-15)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read_last_sync(root: Path) -> dict[str, Any] | None:
    """Last sync from ``sync-status.json``, else ``sync.log`` mtime, else ``None`` (AC-16)."""
    root = Path(root)
    try: data = json.loads((root / SYNC_STATUS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError): data = None
    timestamp = _parse_iso(data.get("last_run_timestamp")) if isinstance(data, Mapping) else None
    if timestamp is not None:
        exit_code, summary = data.get("last_run_exit_code"), data.get("last_run_summary")
        return {"timestamp": timestamp,
                "exit_code": exit_code if isinstance(exit_code, int) and not isinstance(exit_code, bool) else None,
                "summary": redact_text(summary if isinstance(summary, str) else "")[:200],
                "source": "sync-status"}
    try: mtime = (root / LOG_SOURCES["sync"]).stat().st_mtime
    except OSError: return None
    stamp = datetime.datetime.fromtimestamp(mtime, datetime.timezone.utc)
    return {"timestamp": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"), "exit_code": None,
            "summary": "", "source": "sync-log-mtime"}

def tail_log(root: Path, source: str, lines: int) -> list[str]:
    """Return up to ``lines`` redacted lines from the last 64 KiB of a log source."""
    relative = LOG_SOURCES.get(source)
    if relative is None: return []
    try:
        with (Path(root) / relative).open("rb") as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - MAX_TAIL_BYTES))
            chunk = handle.read()
    except OSError:
        return []
    rows = chunk.decode("utf-8", "replace").splitlines()[-max(1, lines):]
    return [redact_text(row[:MAX_LOG_LINE]) for row in rows]

def _parse_iso(value: Any) -> str | None:
    """Normalize an ISO timestamp to UTC ``YYYY-MM-DDTHH:MM:SSZ`` (AC-16)."""
    if not isinstance(value, str): return None
    try:
        stamp = datetime.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=datetime.timezone.utc)
    return stamp.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _health(config: Mapping[str, Any] | None, last_sync: Any) -> dict[str, Any]:
    """IC-7 health rule: error > degraded > ok, with short redacted reasons."""
    exit_code = last_sync.get("exit_code") if isinstance(last_sync, Mapping) else None
    reasons = ["project.yaml not loadable"] if config is None else []
    if last_sync is None: reasons.append("no sync record")
    elif exit_code is None: reasons.append("last sync exit code unknown")
    elif exit_code != 0: reasons.append(f"last sync failed with exit code {exit_code}")
    if config is None or exit_code not in (None, 0): state = "error"
    elif last_sync is None or exit_code is None: state = "degraded"
    else: state = "ok"
    return {"state": state,
            "reasons": [redact_text(reason)[:200] for reason in reasons[:MAX_REASONS]]}

def _version(root: Path) -> str:
    """``agent-meta-version``, then ``.agent-meta/VERSION``, then ``VERSION``."""
    for relative in ("agent-meta-version", ".agent-meta/VERSION", "VERSION"):
        try: version = (Path(root) / relative).read_text(encoding="utf-8").strip()[:40]
        except OSError: continue
        if version: return version
    return "unknown"

def _providers_registry(root: Path) -> Mapping[str, Any]:
    """Return ``config/ai-providers.yaml`` for both checkout layouts ({} when absent).

    Mirrors the framework asset resolution: a top-level checkout keeps the
    registry at ``<root>/config``, a consumer project embeds agent-meta as a
    submodule at ``<root>/.agent-meta/config``. Never raises: an unreadable or
    malformed registry just means "no catalog" for this heartbeat.
    """
    for base in (Path(root), Path(root) / ".agent-meta"):
        data = _load_yaml(base / "config" / "ai-providers.yaml")
        if isinstance(data, Mapping) and data: return data
    return {}

def _load_yaml(path: Path) -> Any:
    """Read one YAML document through the shared loader; ``None`` when absent."""
    from .io import load_yaml_file
    return load_yaml_file(path, on_error="default", default=None)

def _positive_float(value: Any, fallback: float) -> float:
    """Return a positive number from config, else ``fallback`` (bool is not a number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)): return fallback
    number = float(value)
    return number if number > 0 else fallback

#: Process cache for the models.dev payload: ``{"payload", "fetched_at"}``.
#: The lock is held across the fetch on purpose: three or four providers ask
#: the same loader from parallel catalog threads, and a single request must
#: serve all of them (no thundering herd on models.dev, no partial payloads).
MODELSDEV_CACHE: dict[str, Any] = {"payload": None, "fetched_at": 0.0, "failed_at": 0.0}
_MODELSDEV_LOCK = threading.Lock()

def clear_modelsdev_cache() -> None:
    """Drop the process-wide models.dev payload (tests, explicit refresh)."""
    with _MODELSDEV_LOCK:
        MODELSDEV_CACHE["payload"] = None
        MODELSDEV_CACHE["fetched_at"] = 0.0
        MODELSDEV_CACHE["failed_at"] = 0.0

def modelsdev_loader(force: bool, *, timeout: float) -> Mapping[str, Any] | None:
    """models.dev payload for ``provider_catalog``'s ``modelsdev`` adapter (IC-6).

    ``force=True`` skips both the 1 h payload cache and the 60 s failure cache
    and refetches. Every failure (network, HTTP status, malformed JSON,
    unexpected shape) returns ``None``; the adapter then reports
    ``modelsdev: payload-unavailable`` per provider and the heartbeat stays
    valid. The timeout comes from the ``model-catalog.http-timeout`` root
    block (IC-1).
    """
    with _MODELSDEV_LOCK:
        now = time.monotonic()
        cached = MODELSDEV_CACHE["payload"]
        if not force:
            fresh = now - float(MODELSDEV_CACHE["fetched_at"]) < MODELSDEV_TTL_SECONDS
            if isinstance(cached, Mapping) and fresh: return cached
            failed_recently = now - float(MODELSDEV_CACHE["failed_at"]) < MODELSDEV_ERROR_TTL_SECONDS
            if not isinstance(cached, Mapping) and failed_recently: return None
        payload = _fetch_modelsdev(timeout)
        if isinstance(payload, Mapping):
            MODELSDEV_CACHE["payload"] = payload
            MODELSDEV_CACHE["fetched_at"] = time.monotonic()
            MODELSDEV_CACHE["failed_at"] = 0.0
            return payload
        MODELSDEV_CACHE["failed_at"] = time.monotonic()
        return None

def _fetch_modelsdev(timeout: float) -> Mapping[str, Any] | None:
    """One ``GET https://models.dev/api.json``; ``None`` on any failure."""
    request = urllib.request.Request(
        MODELSDEV_API_URL, headers={"User-Agent": MODELSDEV_USER_AGENT,
                                    "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MODELSDEV_MAX_BYTES)
    except Exception:  # noqa: BLE001 - URL/HTTP/timeout/socket: no payload, no raise
        return None
    try: payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError): return None
    if isinstance(payload, Mapping) and isinstance(payload.get("providers"), Mapping):
        return payload
    return None

def _catalog_summary(root: Path, project_config: Any) -> list[dict[str, Any]]:
    """One ``fleet-status-v1.model_catalog`` row per configured provider (IC-6).

    Root, the providers document, both timeouts from the ``model-catalog``
    root block and the models.dev loader are wired here — the library itself
    never reads project files or branches on provider names. The fleet server
    aggregates these summaries; it never fetches a provider catalog (D4).
    Fails soft: the caller wraps this in ``try/except``.
    """
    from . import provider_catalog
    providers_config = _providers_registry(root)
    if not provider_catalog.configured_providers(providers_config): return []
    project = dict(project_config) if isinstance(project_config, Mapping) else {}
    block = providers_config.get("model-catalog")
    block = block if isinstance(block, Mapping) else {}
    timeout = _positive_float(block.get("http-timeout"), provider_catalog.CATALOG_HTTP_TIMEOUT)
    budget = _positive_float(block.get("total-budget"),
                             provider_catalog.CATALOG_TOTAL_BUDGET_SECONDS)
    ctx = provider_catalog.CatalogContext(
        root=Path(root), providers_config=providers_config, project_config=project,
        timeout=timeout, total_budget=budget,
        modelsdev_loader=lambda force: modelsdev_loader(force, timeout=timeout))
    catalogs = provider_catalog.get_all_catalogs(ctx)
    return [_catalog_row(catalog) for catalog in catalogs][:MODEL_CATALOG_MAX_ITEMS]

def _catalog_row(catalog: Any) -> dict[str, Any]:
    """Project a ``ProviderCatalog`` onto the wire summary (field limits applied)."""
    row = {"provider": str(catalog.provider)[:64],
           "source": str(catalog.source)[:64],
           "count": len(catalog.models),
           "fetched_at": str(catalog.fetched_at)[:200],
           "catalog_version": str(catalog.catalog_version)[:16]}
    error = catalog.error
    if isinstance(error, str) and error: row["error"] = error[:200]
    return row

def _ack(command_id: str, status: str, *, result: Any = None,
         error: tuple[str, str] | None = None) -> dict[str, Any]:
    """Build the ``fleet-ack-v1`` body (IC-7); ``error`` wins over ``result``."""
    body: dict[str, Any] = {"command_id": command_id, "status": status}
    if error is not None: body["error"] = {"code": error[0], "message": error[1]}
    elif result is not None: body["result"] = result
    return body

def _json_size(value: Any) -> int:
    """Serialized body size exactly as ``_request`` sends it (IC-7 caps)."""
    return len(json.dumps(value).encode("utf-8"))

def _path_writable(path: str, allowlist: Sequence[str]) -> bool:
    """True if ``path`` is outside the blocklist and inside the allowlist (AC-41)."""
    first = path.split(".", 1)[0]
    if first in REMOTE_NEVER_WRITABLE or path in REMOTE_NEVER_WRITABLE:
        return False
    return any(path == entry or path.startswith(entry + ".") for entry in allowlist)

def validate_put_config_args(args: Any, allowlist: Sequence[str] = REMOTE_WRITE_ALLOWLIST
                             ) -> tuple[str, str] | None:
    """Poll-thread check for ``put-config`` args: form, then paths, then values."""
    bad = "args must be an object with exactly the keys key, base_sha256, ops"
    if not isinstance(args, Mapping) or set(args.keys()) != {"key", "base_sha256", "ops"}:
        return ("invalid_args", bad)
    base = args["base_sha256"]
    if args["key"] != "project":
        return ("invalid_args", "key must be 'project'")
    if not isinstance(base, str) or not _SHA256_RE.fullmatch(base):
        return ("invalid_args", "base_sha256 must be 64 lowercase hex characters")
    ops = args["ops"]
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_CONFIG_OPS:
        return ("invalid_args", f"ops must be a list of 1 to {MAX_CONFIG_OPS} entries")
    for op in ops:
        if not isinstance(op, Mapping):
            return ("invalid_args", "each op must be an object")
        kind, path = op.get("op"), op.get("path")
        if kind not in ("set", "delete"):
            return ("invalid_args", "op must be 'set' or 'delete'")
        if not isinstance(path, str) or not _OP_PATH_RE.fullmatch(path):
            return ("invalid_args", "op path must be dot-separated plain keys")
        expected = {"op", "path", "value"} if kind == "set" else {"op", "path"}
        if set(op.keys()) != expected:
            return ("invalid_args", f"op '{kind}' must have exactly the keys {sorted(expected)}")
    for op in ops:
        if not _path_writable(op["path"], allowlist):
            return ("path_not_writable", f"path is not remotely writable: {op['path']}")
    for op in ops:
        if op["op"] == "set" and contains_redaction_marker(op["value"]):
            return ("redacted_value", "value contains a redaction marker")
    return None

def apply_config_ops(current: Mapping[str, Any], ops: Sequence[Mapping[str, Any]],
                     allowlist: Sequence[str]) -> dict[str, Any]:
    """Apply ``set``/``delete`` ops to a deep copy of ``current`` (pure, sequential).

    Raises ``ValueError`` for paths outside the allowlist, non-mapping
    intermediate nodes or a ``delete`` of a missing path.
    """
    result = copy.deepcopy(dict(current))
    for op in ops:
        path = str(op.get("path", ""))
        if not _path_writable(path, allowlist):
            raise ValueError(f"path not writable: {path}")
        *parents, leaf = path.split(".")
        node: Any = result
        for part in parents:
            child = node.get(part) if isinstance(node, dict) else None
            if op.get("op") == "set" and child is None:
                # A missing *and* an empty (``null``) section are both "no
                # intermediate node yet": ``set`` creates the mapping.
                child = {}
                node[part] = child
            elif child is None:  # delete: the path has to exist
                raise ValueError(f"path does not exist: {path}")
            if not isinstance(child, dict):
                raise ValueError(f"path segment is not a mapping: {part}")
            node = child
        if op.get("op") == "set":
            node[leaf] = copy.deepcopy(op.get("value"))
        elif op.get("op") == "delete":
            if leaf not in node:
                raise ValueError(f"path does not exist: {path}")
            del node[leaf]
        else:
            raise ValueError(f"unsupported op: {op.get('op')}")
    return result

def validate_refresh_models_args(args: Any) -> tuple[str, str] | None:
    """Poll-thread check for ``refresh-models`` args (#1609, IC-6).

    Exactly one key: ``provider`` is a framework provider name (``str``, at
    most 64 characters) or ``null`` for "every configured provider".
    """
    bad = "args must be an object with exactly the key 'provider'"
    if not isinstance(args, Mapping) or set(args.keys()) != {"provider"}:
        return ("invalid_args", bad)
    provider = args["provider"]
    if provider is None:
        return None
    if not isinstance(provider, str):
        return ("invalid_args", "provider must be a string or null")
    if not 1 <= len(provider) <= 64:
        return ("invalid_args", "provider must be 1 to 64 characters")
    return None

def validate_write_args(command_type: str, args: Any) -> tuple[str, str] | None:
    """Pure pre-flight check for a write command's args (IC-4, IC-14).

    Returns ``None`` when the args are valid, else ``(code, message)`` for a
    ``rejected`` ack. Known types: ``trigger-sync``, ``put-config`` and
    ``refresh-models``.
    """
    if command_type == "put-config":
        return validate_put_config_args(args)
    if command_type == "refresh-models":
        return validate_refresh_models_args(args)
    if command_type != "trigger-sync":
        return ("unknown_command", f"unsupported write command: {command_type}")
    if not isinstance(args, Mapping):
        return ("invalid_args", "args must be an object with exactly the key 'mode'")
    if set(args.keys()) != {"mode"}:
        return ("invalid_args", "args must contain exactly the key 'mode'")
    if args.get("mode") not in ("validate", "run"):
        return ("invalid_args", "mode must be 'validate' or 'run'")
    return None

def _write_result(command_id: str, raw: Any) -> dict[str, Any]:
    """Normalize a handler result into a terminal ack; bad shapes fail closed."""
    if not isinstance(raw, Mapping):
        return _write_failure(command_id, "internal_error", "write handler returned no mapping")
    status, result, error = raw.get("status"), raw.get("result"), raw.get("error")
    if status == "ok":
        if result is not None and not isinstance(result, Mapping):
            return _write_failure(command_id, "internal_error", "write handler result is not a mapping")
        return _ack(command_id, "ok", result=result)
    if status == "error":
        if not isinstance(error, Mapping):
            return _write_failure(command_id, "internal_error", "write handler returned no error")
        code = error.get("code")
        code = code if isinstance(code, str) and code else "internal_error"
        message = error.get("message")
        return _write_failure(command_id, code, message if isinstance(message, str) else code)
    return _write_failure(command_id, "internal_error", "invalid write handler result shape")

def _write_failure(command_id: str, code: str, message: str) -> dict[str, Any]:
    """Terminal ``error`` ack with a redacted, truncated message (IC-4)."""
    return _ack(command_id, "error",
                error=(code, redact_text(message)[:MAX_WRITE_ERROR_MESSAGE]))


#: Read-command dispatch table; ``get-config`` is the single Phase-2 entry (IC-4).
_READ_HANDLERS: Mapping[str, Any] = {"get-logs": FleetClient._handle_get_logs,
                                     "get-config": FleetClient._handle_get_config}

def _config(root: Path) -> Mapping[str, Any] | None:
    """``project.yaml`` as a mapping, or ``None`` when missing, unreadable or invalid."""
    try: config = load_config(Path(root).joinpath(*CONFIG_RELATIVE_PATH))
    except (SystemExit, Exception): return None
    return config if isinstance(config, Mapping) else None

def _write_state(root: Path, reason: str) -> None:
    target = root / STATE_FILE
    temp = fleet_protocol.private_temp_path(target)
    record = {"state": "revoked", "since": fleet_protocol.utc_now_iso(), "reason": reason}
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd = fleet_protocol.create_private_file(temp)
        try: os.write(fd, json.dumps(record).encode("utf-8")); os.fsync(fd)
        finally: os.close(fd)
        os.replace(temp, target)
    except OSError as exc:
        _warn(f"fleet: cannot write {target}: {exc}")
        try: os.unlink(temp)
        except OSError: pass

def _revoked_since(root: Path) -> float | None:
    try: data = json.loads((root / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError): return None
    since = data.get("since") if isinstance(data, Mapping) else None
    if not isinstance(data, Mapping) or data.get("state") != "revoked" or not isinstance(since, str):
        return None
    try: stamp = datetime.datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError: return None
    return stamp.replace(tzinfo=datetime.timezone.utc).timestamp()
