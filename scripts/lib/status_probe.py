"""Read-only live probe protocol for ``/status`` (issue #1720, IC-10).

Owns the probe protocol constants, runtime validators, sanitization and
response parsing for pre-delivered answer texts. Pure Python (stdlib only):
no network, no process execution, no writes and no provider names. Imports
``status_view`` one-way; ``status_view`` never imports this module.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .progress import STATUSES
from .status_view import _PATH_TOKEN_RE, SourceGap, _parse_time, _redact

PROBE_SOURCE = "probe"
PROBE_QUERY_PROTOCOL = "status-query-v1"
PROBE_RESPONSE_PROTOCOL = "status-response-v1"
PROBE_DEFAULT_REPLY_WITHIN_SECONDS = 60
PROBE_MAX_REPLY_WITHIN_SECONDS = 300
PROBE_TIME_BUDGET_SECONDS = 60
PROBE_FIELDS = (
    "agent",
    "role",
    "task_ref",
    "task",
    "status",
    "progress",
    "last_activity",
    "blocked_reason",
    "result",
)
#: Schema/validation limits (maxLength); overlong values are invalid, never truncated.
PROBE_TEXT_LIMITS = {
    "agent": 64,
    "role": 64,
    "task_ref": 128,
    "task": 300,
    "result": 500,
    "blocked_reason": 300,
}
PROBE_GAP_KINDS = ("missing", "unavailable", "deviation", "timeout", "invalid")
PROBE_ERROR_KINDS = ("timeout", "invalid", "unavailable")
PROBE_STATUSES = tuple(STATUSES) + ("unknown",)

_REQUEST_ID_RE = re.compile(r"^SQ-[A-Za-z0-9-]{6,48}$")
_AWARE_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})$"
)

_QUERY_FIELDS = frozenset({
    "protocol",
    "request_id",
    "reply_within_seconds",
    "fields",
    "requester",
    "response_contract",
})
_QUERY_REQUIRED = ("protocol", "request_id", "fields", "response_contract")
_RESPONSE_FIELDS = frozenset({
    "protocol",
    "request_id",
    "agent",
    "error",
    "role",
    "task_ref",
    "task",
    "status",
    "progress",
    "last_activity",
    "blocked_reason",
    "result",
})
_RESPONSE_REQUIRED = ("protocol", "request_id", "agent")
_RESPONSE_DATA_FIELDS = (
    "role",
    "task_ref",
    "task",
    "status",
    "progress",
    "last_activity",
    "blocked_reason",
    "result",
)
_RESPONSE_TEXT_FIELDS = ("role", "task_ref", "task", "blocked_reason", "result")

_HOST_PATH_PATTERNS = (
    re.compile(r"(?<![\w])[A-Za-z]:[\\/]"),
    re.compile(r"\\\\[^\s]+"),
    re.compile(r"(?<![\w])~[\\/]"),
    re.compile(r"file://", re.IGNORECASE),
    _PATH_TOKEN_RE,
)
_SECRET_PATTERNS = (
    re.compile(
        r"(?i)\b(?:api[_-]?key|apikey|secret|password|passwd|token|credential)"
        r"\s*[:=]\s*\S+"
    ),
    re.compile(r"(?i)\b(?:proxy[-_])?authorization\s*[:=]\s*\S+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{8,}"),
    re.compile(r"\bAKIA[0-9A-Z]{12,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)


@dataclass(frozen=True)
class ProbeStatusRow:
    agent: str
    role: str = ""
    task: str = ""
    task_ref: str = ""
    status: str = ""
    liveness: str = "unknown"
    blocked_reason: str = ""
    started_at: Optional[str] = None
    last_activity: Optional[str] = None
    result: str = ""
    source: str = ""
    progress: Optional[Tuple[int, int]] = None

    def to_dict(self) -> dict:
        data = {
            "agent": self.agent,
            "role": self.role,
            "task": self.task,
            "task_ref": self.task_ref,
            "status": self.status,
            "liveness": self.liveness,
            "blocked_reason": self.blocked_reason,
            "started_at": self.started_at,
            "last_activity": self.last_activity,
            "result": self.result,
            "source": self.source,
        }
        if self.progress is not None:
            data["progress"] = {
                "done": self.progress[0],
                "total": self.progress[1],
            }
        return data


@dataclass(frozen=True)
class MergedStatusSnapshot:
    generated_at: str
    scope: str = "current"
    session_id: Optional[str] = None
    plan_ref: str = ""
    next_task: str = ""
    tasks_done: int = 0
    tasks_total: int = 0
    steps_done: int = 0
    steps_total: int = 0
    rows: Tuple[ProbeStatusRow, ...] = ()
    sources: Tuple[Tuple[str, str], ...] = ()
    gaps: Tuple[SourceGap, ...] = ()

    def to_dict(self) -> dict:
        return {
            "generated_at": self.generated_at,
            "scope": self.scope,
            "session_id": self.session_id,
            "plan_ref": self.plan_ref,
            "next_task": self.next_task,
            "tasks": {"done": self.tasks_done, "total": self.tasks_total},
            "steps": {"done": self.steps_done, "total": self.steps_total},
            "rows": [row.to_dict() for row in self.rows],
            "sources": {source: state for source, state in self.sources},
            "gaps": [gap.to_dict() for gap in self.gaps],
        }


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _string_error(
    value: object,
    field: str,
    *,
    allow_empty: bool = True,
    limit: Optional[int] = None,
) -> Optional[str]:
    if not isinstance(value, str):
        return "{} must be a string".format(field)
    if not allow_empty and not value:
        return "{} must not be empty".format(field)
    if limit is not None and len(value) > limit:
        return "{} exceeds maxLength ({})".format(field, limit)
    return None


def _aware_timestamp_error(value: object, field: str) -> Optional[str]:
    if not isinstance(value, str):
        return "{} must be a string".format(field)
    if _AWARE_TIMESTAMP_RE.match(value) is None:
        return "{} must be an aware ISO-8601 timestamp".format(field)
    parsed = _parse_time(value)
    if parsed is None or parsed.tzinfo is None or parsed.utcoffset() is None:
        return "{} must be an aware ISO-8601 timestamp".format(field)
    return None


def validate_probe_query(obj: object) -> Optional[str]:
    """Return ``None`` for a valid ``status-query-v1`` object, else a reason."""
    try:
        if not isinstance(obj, dict):
            return "query must be a JSON object"
        for key in obj:
            if not isinstance(key, str) or key not in _QUERY_FIELDS:
                return "unknown field"
        for key in _QUERY_REQUIRED:
            if key not in obj:
                return "missing required field {}".format(key)
        if obj.get("protocol") != PROBE_QUERY_PROTOCOL:
            return "invalid protocol"
        request_id = obj.get("request_id")
        if not isinstance(request_id, str):
            return "request_id must be a string"
        if _REQUEST_ID_RE.fullmatch(request_id) is None:
            return "request_id has invalid pattern"
        if "reply_within_seconds" in obj:
            reply = obj["reply_within_seconds"]
            if not _is_int(reply):
                return "reply_within_seconds must be an integer"
            if reply < 1 or reply > PROBE_MAX_REPLY_WITHIN_SECONDS:
                return "reply_within_seconds out of range 1..{}".format(
                    PROBE_MAX_REPLY_WITHIN_SECONDS
                )
        fields = obj.get("fields")
        if not isinstance(fields, list):
            return "fields must be an array"
        if not fields:
            return "fields must not be empty"
        seen = set()
        for item in fields:
            if not isinstance(item, str):
                return "fields items must be strings"
            if item not in PROBE_FIELDS:
                return "unknown field in fields"
            if item in seen:
                return "fields must be unique"
            seen.add(item)
        if "requester" in obj:
            error = _string_error(obj["requester"], "requester", limit=64)
            if error:
                return error
        if obj.get("response_contract") != PROBE_RESPONSE_PROTOCOL:
            return "invalid response_contract"
        return None
    except Exception:
        return "invalid query"


def validate_probe_response(obj: object) -> Optional[str]:
    """Return ``None`` for a valid ``status-response-v1`` object, else a reason."""
    try:
        if not isinstance(obj, dict):
            return "response must be a JSON object"
        for key in obj:
            if not isinstance(key, str) or key not in _RESPONSE_FIELDS:
                return "unknown field"
        for key in _RESPONSE_REQUIRED:
            if key not in obj:
                return "missing required field {}".format(key)
        if obj.get("protocol") != PROBE_RESPONSE_PROTOCOL:
            return "invalid protocol"
        request_id = obj.get("request_id")
        if not isinstance(request_id, str):
            return "request_id must be a string"
        if _REQUEST_ID_RE.fullmatch(request_id) is None:
            return "request_id has invalid pattern"
        error = _string_error(
            obj.get("agent"),
            "agent",
            allow_empty=False,
            limit=PROBE_TEXT_LIMITS["agent"],
        )
        if error:
            return error
        if "error" in obj:
            kind = obj["error"]
            if not isinstance(kind, str) or kind not in PROBE_ERROR_KINDS:
                return "invalid error"
            for field in _RESPONSE_DATA_FIELDS:
                if field in obj:
                    return "error branch forbids field {}".format(field)
            return None
        if "status" not in obj:
            return "missing status or error"
        status = obj["status"]
        if not isinstance(status, str) or status not in PROBE_STATUSES:
            return "invalid status"
        for field in _RESPONSE_TEXT_FIELDS:
            if field in obj:
                error = _string_error(
                    obj[field], field, limit=PROBE_TEXT_LIMITS[field]
                )
                if error:
                    return error
        if "progress" in obj:
            progress = obj["progress"]
            if not isinstance(progress, dict):
                return "progress must be an object"
            for key in progress:
                if not isinstance(key, str) or key not in ("done", "total"):
                    return "unknown progress field"
            if "done" not in progress or "total" not in progress:
                return "progress requires done and total"
            done = progress.get("done")
            total = progress.get("total")
            if not _is_int(done) or not _is_int(total):
                return "progress values must be integers"
            if done < 0 or total < 0:
                return "progress values must not be negative"
            if done > total:
                return "progress done exceeds total"
        if "last_activity" in obj:
            error = _aware_timestamp_error(obj["last_activity"], "last_activity")
            if error:
                return error
        return None
    except Exception:
        return "invalid response"


def sanitize_probe_text(
    value: object, field: str
) -> Tuple[str, Tuple[SourceGap, ...]]:
    """Best-effort redaction of host paths and secrets; no length truncation."""
    try:
        if not isinstance(value, str):
            return "", ()
        if not value:
            return value, ()
        label = field if isinstance(field, str) and field else "field"
        for pattern in _HOST_PATH_PATTERNS:
            if pattern.search(value):
                return "", (
                    SourceGap(
                        source=PROBE_SOURCE,
                        message="{} dropped: absolute host path".format(label),
                        kind="deviation",
                    ),
                )
        for pattern in _SECRET_PATTERNS:
            if pattern.search(value):
                return "", (
                    SourceGap(
                        source=PROBE_SOURCE,
                        message="{} dropped: secret pattern".format(label),
                        kind="deviation",
                    ),
                )
        return value, ()
    except Exception:
        return "", ()


def _safe_invalid_reason(reason: object) -> str:
    if not isinstance(reason, str) or not reason.strip():
        return "invalid response"
    for pattern in _HOST_PATH_PATTERNS + _SECRET_PATTERNS:
        if pattern.search(reason):
            return "invalid response"
    return _redact(reason, 160)


def _invalid_gap(reason: str) -> SourceGap:
    return SourceGap(
        source=PROBE_SOURCE,
        message="invalid probe response: {}".format(_safe_invalid_reason(reason)),
        kind="invalid",
    )


def _collect_document(
    document: object, records: List[dict], gaps: List[SourceGap]
) -> None:
    if isinstance(document, dict):
        reason = validate_probe_response(document)
        if reason is None:
            records.append(document)
        else:
            gaps.append(_invalid_gap(reason))
        return
    if isinstance(document, list):
        for item in document:
            if isinstance(item, dict):
                reason = validate_probe_response(item)
                if reason is None:
                    records.append(item)
                else:
                    gaps.append(_invalid_gap(reason))
            else:
                gaps.append(_invalid_gap("expected object"))
        return
    gaps.append(_invalid_gap("expected object"))


def parse_probe_response_texts(
    response_texts: Sequence[str],
) -> Tuple[Tuple[dict, ...], Tuple[SourceGap, ...]]:
    """Parse pre-delivered probe answer texts into valid records plus gaps.

    Accepts a JSON object, a JSON array of objects or JSONL per text. Never
    raises for user data: unparseable or invalid segments become ``invalid``
    gaps.
    """
    records: List[dict] = []
    gaps: List[SourceGap] = []
    try:
        if response_texts is None:
            return (), ()
        if isinstance(response_texts, str):
            texts = [response_texts]
        elif isinstance(response_texts, (bytes, bytearray)):
            return (), (_invalid_gap("expected text"),)
        else:
            try:
                texts = list(response_texts)
            except TypeError:
                return (), (_invalid_gap("expected response texts"),)
        for text in texts:
            if not isinstance(text, str):
                gaps.append(_invalid_gap("expected text"))
                continue
            stripped = text.strip()
            if not stripped:
                gaps.append(_invalid_gap("unparsable json"))
                continue
            try:
                parsed = json.loads(stripped)
            except (ValueError, TypeError):
                parsed = None
                whole_ok = False
            else:
                whole_ok = True
            if whole_ok:
                _collect_document(parsed, records, gaps)
                continue
            lines = [line.strip() for line in stripped.splitlines()]
            non_blank = [line for line in lines if line]
            if not non_blank:
                gaps.append(_invalid_gap("unparsable json"))
                continue
            for line in non_blank:
                try:
                    item = json.loads(line)
                except (ValueError, TypeError):
                    gaps.append(_invalid_gap("unparsable json"))
                    continue
                _collect_document(item, records, gaps)
    except Exception:
        gaps.append(_invalid_gap("unparsable json"))
    return tuple(records), tuple(gaps)


from .status_probe_merge import merge_probe_results  # noqa: E402
from .status_probe_render import render_merged_status  # noqa: E402
