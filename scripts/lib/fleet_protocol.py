"""Shared fleet-wire primitives: tokens, fingerprints, secret files (F1, IC-2).

Imported by the fleet server and the fleet client (A7). Stdlib only, Python 3.9
floor (AC-30). Token handling follows A5: the wire carries the plaintext token,
storage and comparison only ever see ``sha256:<hex>``.

Secrets are transported only in an HTTP header or as a ``0600`` token file:
neither this module nor its callers read a token from the environment or a URL.

Deliberate omissions in this module (AC-11, AC-49): no plain equality check on
secrets, no chmod window after file creation, no stat-before-open on token files.
"""

from __future__ import annotations

import contextlib
import datetime
import errno
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

try:
    import fcntl
except ImportError:  # non-POSIX: fall back to the in-process lock only
    fcntl = None  # type: ignore[assignment]

from .redaction import redact_text

PROTOCOL_VERSION: str = "v1"
TOKEN_PREFIX: str = "amf_"
DEFAULT_PORT: int = 7430
LOOPBACK_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
READ_COMMANDS: frozenset[str] = frozenset({"get-logs", "get-config"})
WRITE_COMMANDS: frozenset[str] = frozenset(
    {"trigger-sync", "put-config", "refresh-models"})

_SHA256_PREFIX = "sha256:"
_HEX64_RE = re.compile(r"[0-9a-f]{64}")
# Group + other permission bits: any of them on a token file is insecure (AC-4).
_FOREIGN_BITS = 0o077


class FleetProtocolError(ValueError):
    """Protocol violation carrying a stable ``code`` (IC-7 error table)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def new_token() -> str:
    """Return a fresh instance token: ``amf_`` + 256 bits of entropy (A5)."""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return the storable token hash; the registry never holds plaintext (A5)."""
    return _SHA256_PREFIX + hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(token: str, token_hash: str) -> bool:
    """Constant-time token check; empty inputs never match (AC-11)."""
    if not token or not token_hash:
        return False
    return hmac.compare_digest(hash_token(token), token_hash)


def normalize_fingerprint(value: str) -> str:
    """Normalize a SHA-256 certificate fingerprint to ``sha256:<64 lowercase hex>``.

    Accepts optional case-insensitive ``sha256:`` prefix and any ``:`` separators
    (A8); anything else raises ``FleetProtocolError("invalid_fingerprint")``.
    """
    cleaned = value.strip()
    if cleaned[: len(_SHA256_PREFIX)].lower() == _SHA256_PREFIX:
        cleaned = cleaned[len(_SHA256_PREFIX):]
    cleaned = cleaned.replace(":", "").lower()
    if _HEX64_RE.fullmatch(cleaned) is None:
        raise FleetProtocolError(
            "invalid_fingerprint", f"not a SHA-256 fingerprint: {value!r}"
        )
    return _SHA256_PREFIX + cleaned


def cert_fingerprint(der: bytes) -> str:
    """Return ``sha256:<hex>`` over the DER bytes of a leaf certificate."""
    return _SHA256_PREFIX + hashlib.sha256(der).hexdigest()


def is_loopback(host: str) -> bool:
    """True only for an exact member of ``LOOPBACK_HOSTS`` (fail closed, D6)."""
    return host in LOOPBACK_HOSTS


def read_secret_file(token_file: Path | None) -> str | None:
    """Read a secret from ``token_file``; ``None`` when the path is absent (A4).

    The only accepted transports are an HTTP header and this file: the process
    environment and the request URL are never consulted for a token.

    The token file is opened first and inspected with ``os.fstat`` on that same
    descriptor, so mode check and read see one inode (AC-49: no stat-then-open).
    The open refuses symlinks (``O_NOFOLLOW``) and blocks on nothing
    (``O_NONBLOCK``); a non-regular file is rejected before reading.
    POSIX group/other bits raise ``insecure_token_file``; Windows only warns (O-F8).
    """
    if token_file is None:
        return None
    flags = os.O_RDONLY
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(os.fspath(token_file), flags)
    except FileNotFoundError:
        return None
    except OSError as exc:
        if getattr(errno, "ELOOP", None) is not None and exc.errno == errno.ELOOP:
            raise FleetProtocolError(
                "insecure_token_file",
                f"token file {token_file} is a symlink",
            ) from None
        raise
    try:
        st_mode = os.fstat(fd).st_mode
        if not stat.S_ISREG(st_mode):
            raise FleetProtocolError(
                "insecure_token_file",
                f"token file {token_file} is not a regular file",
            )
        if st_mode & _FOREIGN_BITS:
            if os.name == "nt":
                _warn(
                    f"warning: token file {token_file} is accessible by group/other; "
                    "permission enforcement is unavailable on this platform"
                )
            else:
                raise FleetProtocolError(
                    "insecure_token_file",
                    f"token file {token_file} is accessible by group/other",
                )
        chunks = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
    finally:
        os.close(fd)
    return b"".join(chunks).decode("utf-8", "replace").strip()


def create_private_file(path: Path) -> int:
    """Create ``path`` exclusively with mode 0600 from birth; returns the fd (AC-49).

    ``O_EXCL`` makes a pre-existing file an error instead of a silent reuse, and
    mode 0600 applies at creation, so no later ``chmod`` window exists.
    """
    return os.open(os.fspath(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)


def private_temp_path(target: Path) -> Path:
    """Return a unique sibling temp path for an atomic ``os.replace`` (AC-49)."""
    return target.parent / f".{target.name}.{secrets.token_hex(8)}.tmp"


def cleanup_private_temps(directory: Path, names: Sequence[str]) -> int:
    """Delete stale ``.<name>.<16 hex>.tmp`` files; return how many were removed.

    Only an exact regex match per target name qualifies, so no unrelated file in
    the state directory can be hit (AC-49). Errors are ignored (best effort).
    """
    patterns = [
        re.compile(r"^\." + re.escape(name) + r"\.[0-9a-f]{16}\.tmp$")
        for name in names
    ]
    if not patterns:
        return 0
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return 0
    removed = 0
    for entry in entries:
        if not any(pattern.match(entry.name) for pattern in patterns):
            continue
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
            os.unlink(entry.path)
        except OSError:
            continue
        removed += 1
    return removed


def utc_now_iso() -> str:
    """Return the current UTC time as ``YYYY-MM-DDTHH:MM:SSZ``."""
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def _warn(message: str) -> None:
    """Best-effort stderr warning; never raises."""
    try:
        print(message, file=sys.stderr)
    except Exception:  # pragma: no cover - stderr replacement in exotic hosts
        pass


# Wire schemas, verbatim from spec IC-7 (JSON-Schema subset, IC-2).
_SCHEMA_JSON = """
[{"$id": "fleet-enroll-v1", "type": "object", "required": ["name", "prefix", "agent_meta_version"], "properties": {"name": {"type": "string", "maxLength": 100}, "prefix": {"type": "string", "maxLength": 20}, "agent_meta_version": {"type": "string", "maxLength": 40}}},
 {"$id": "fleet-status-v1", "type": "object", "required": ["schema", "name", "prefix", "agent_meta_version", "last_sync", "health", "providers", "allow_remote_write", "heartbeat_interval"], "properties": {"schema": {"enum": ["fleet-status-v1"]}, "name": {"type": "string", "maxLength": 100}, "prefix": {"type": "string", "maxLength": 20}, "agent_meta_version": {"type": "string", "maxLength": 40}, "last_sync": {"type": ["object", "null"], "required": ["timestamp", "exit_code", "summary", "source"], "properties": {"timestamp": {"type": "string"}, "exit_code": {"type": ["integer", "null"]}, "summary": {"type": "string", "maxLength": 200}, "source": {"enum": ["sync-status", "sync-log-mtime"]}}}, "health": {"type": "object", "required": ["state", "reasons"], "properties": {"state": {"enum": ["ok", "degraded", "error"]}, "reasons": {"type": "array", "maxItems": 10, "items": {"type": "string", "maxLength": 200}}}}, "providers": {"type": "array", "maxItems": 32, "items": {"type": "string", "maxLength": 64}}, "allow_remote_write": {"type": "boolean"}, "heartbeat_interval": {"type": "integer", "minimum": 10, "maximum": 300}, "model_catalog": {"type": "array", "maxItems": 64, "items": {"type": "object", "required": ["provider", "source", "count", "fetched_at", "catalog_version"], "properties": {"provider": {"type": "string", "maxLength": 64}, "source": {"type": "string", "maxLength": 64}, "count": {"type": "integer", "minimum": 0}, "fetched_at": {"type": "string", "maxLength": 200}, "catalog_version": {"type": "string", "maxLength": 16}, "error": {"type": "string", "maxLength": 200}}}}}},
 {"$id": "fleet-command-v1", "type": "object", "required": ["command_id", "type", "args", "issued_at", "expires_at"], "properties": {"command_id": {"type": "string", "pattern": "^cmd_[0-9a-f]{16}$"}, "type": {"enum": ["get-logs", "get-config", "trigger-sync", "put-config", "refresh-models"]}, "args": {"type": "object"}, "issued_at": {"type": "string"}, "expires_at": {"type": "string"}}},
 {"$id": "fleet-ack-v1", "type": "object", "required": ["command_id", "status"], "properties": {"command_id": {"type": "string"}, "status": {"enum": ["accepted", "ok", "error", "rejected"]}, "result": {"type": ["object", "null"]}, "error": {"type": ["object", "null"], "required": ["code", "message"]}}},
 {"$id": "fleet-instances-v1", "type": "object", "required": ["schema", "server_time", "instances"], "properties": {"schema": {"enum": ["fleet-instances-v1"]}, "server_time": {"type": "string"}, "instances": {"type": "array", "maxItems": 256, "items": {"type": "object", "required": ["instance_id", "name", "name_mismatch", "state", "liveness", "last_heartbeat", "status"], "properties": {"instance_id": {"type": "string"}, "name": {"type": "string"}, "name_mismatch": {"type": "boolean"}, "state": {"enum": ["issued", "active", "revoked", "expired"]}, "liveness": {"enum": ["online", "stale", "offline", "never"]}, "last_heartbeat": {"type": ["string", "null"]}, "status": {"type": ["object", "null"]}}}}}}
]
"""

SCHEMAS: dict[str, dict] = {
    schema["$id"]: schema for schema in json.loads(_SCHEMA_JSON)
}

_TYPE_CHECKS: dict[str, object] = {"object": dict, "array": list, "string": str,
                                   "boolean": bool, "null": type(None),
                                   "integer": int, "number": (int, float)}


def _type_ok(value: object, name: str) -> bool:
    if name in ("integer", "number") and isinstance(value, bool):
        return False  # JSON Schema: bool is not a number
    return isinstance(value, _TYPE_CHECKS[name])


def _validate(schema: dict, obj: object, path: str) -> list[str]:
    """Recursive subset validator; errors name the field path."""
    errors: list[str] = []
    names = schema.get("type")
    if names is not None:
        allowed = names if isinstance(names, list) else [names]
        if not any(_type_ok(obj, name) for name in allowed):
            return [f"{path}: expected {'|'.join(allowed)}"]
    if "enum" in schema and obj not in schema["enum"]:
        errors.append(f"{path}: value not in enum {schema['enum']}")
    if isinstance(obj, str):
        if "maxLength" in schema and len(obj) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], obj) is None:
            errors.append(f"{path}: does not match {schema['pattern']}")
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and obj > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    elif isinstance(obj, list):
        if "maxItems" in schema and len(obj) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("items"):
            for index, item in enumerate(obj):
                errors.extend(_validate(schema["items"], item, f"{path}[{index}]"))
    elif isinstance(obj, dict):
        for name in schema.get("required", ()):
            if name not in obj:
                errors.append(f"{path}.{name}: required")
        for name, sub in schema.get("properties", {}).items():
            if name in obj:
                errors.extend(_validate(sub, obj[name], f"{path}.{name}"))
    return errors



def validate_payload(schema: str, obj: object) -> list[str]:
    """Validate ``obj`` against ``SCHEMAS[schema]``; empty list = valid (AC-24)."""
    definition = SCHEMAS.get(schema)
    if definition is None:
        raise FleetProtocolError("schema_invalid", f"unknown schema: {schema}")
    return _validate(definition, obj, "$")


AUDIT_EVENTS: frozenset[str] = frozenset({
    "issue", "enroll", "rotate_start", "rotate_complete", "revoke", "deregister",
    "expire", "auth_failed", "auth_oidc", "pin_mismatch", "tls_refused",
    "config_invalid", "token_missing", "command_enqueued", "command_delivered",
    "command_ack",
    "command_rejected", "write_gate_denied", "confirm_issued", "confirm_used",
})
_ROTATE_ABOVE: int = 2000
_ROTATE_KEEP: int = 1000
_AGGREGATE_WINDOW: float = 60.0


class AuditLog:
    """Append-only JSONL audit log: 0600, rotation, DoS-safe aggregation (IC-9)."""

    def __init__(self, path: Path, side: str,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.path, self.side, self._clock = Path(path), side, clock
        self._lock, self._warned = threading.Lock(), False
        self._counts: dict[str, int] = {}
        self._ips: dict[str, Counter] = {}
        self._window: dict[str, float] = {}

    def append(self, event: str, *, outcome: str, instance_id: str | None = None,
               command_id: str | None = None, command: str | None = None,
               actor: str | None = None, detail: str = "") -> None:
        """Append one JSONL record; never raises (single stderr warning on failure)."""
        try:
            record = {"ts": utc_now_iso(), "side": self.side, "event": event,
                      "outcome": outcome, "instance_id": instance_id,
                      "command_id": command_id, "command": command,
                      "actor": actor, "detail": redact_text(detail)[:200]}
            with self._lock:
                self._write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as exc:  # best effort, like hook_audit_log_append
            self._fail(exc)

    def aggregate(self, event: str, source_ip: str) -> None:
        """Count a pre-auth event; write at most one aggregated line per minute."""
        try:
            with self._lock:
                self._counts[event] = self._counts.get(event, 0) + 1
                self._ips.setdefault(event, Counter())[source_ip] += 1
                now = self._clock()
                last = self._window.get(event)
                if last is not None and now - last < _AGGREGATE_WINDOW:
                    return
                self._window[event] = now
                count, ips = self._counts.pop(event), self._ips.pop(event)
            top = ", ".join(ip for ip, _ in ips.most_common(5))
            self.append(event, outcome="denied", detail=f"count={count} ips={top}",
                        actor="server" if self.side == "server" else "instance")
        except Exception as exc:
            self._fail(exc)

    @contextlib.contextmanager
    def _process_lock(self) -> Iterator[None]:
        """Serialize append+rotation across processes via a sibling lock file.

        Locking the log inode itself is not enough: rotation replaces that
        inode, so a waiter would append to the old unlinked file.  The lock
        file is stable for the lifetime of ``self.path``.
        """
        if fcntl is None:
            yield
            return
        lock_path = self.path.with_name(self.path.name + ".lock")
        fd = os.open(os.fspath(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            try:
                os.fchmod(fd, 0o600)
            except OSError:
                pass
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _write(self, line: str) -> None:
        with self._process_lock():
            fd = os.open(os.fspath(self.path),
                         os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
            try:
                os.fchmod(fd, 0o600)  # covers pre-existing files; mode set at creation
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
            self._rotate_if_needed()

    def _rotate_if_needed(self) -> None:
        with open(self.path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
        if len(lines) <= _ROTATE_ABOVE:
            return
        temp = private_temp_path(self.path)
        try:
            fd = create_private_file(temp)
            try:
                os.write(fd, "".join(lines[-_ROTATE_KEEP:]).encode("utf-8"))
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(temp, self.path)
        except BaseException:
            try: os.unlink(temp)  # best effort
            except OSError: pass
            raise

    def _fail(self, exc: BaseException) -> None:
        if not self._warned:
            self._warned = True
            _warn(f"warning: fleet audit log {self.path}: {exc}")
