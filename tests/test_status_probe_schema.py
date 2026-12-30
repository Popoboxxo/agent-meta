"""Status probe protocol schemas (Issue #1720, IC-9 / AC-STATUS-29).

Pins the contract of ``schemas/status-query.schema.json`` and
``schemas/status-response.schema.json``:

- both exist as valid draft-07 schemas with ``additionalProperties: false``;
- protocol constants, required fields, patterns, enum values, limits
  (``PROBE_FIELDS``, ``PROBE_TEXT_LIMITS``) and the ``progress`` structure;
- valid query/response/error fixtures validate;
- invalid fixtures are rejected (wrong const, unknown fields, overlong
  strings, negative/inconsistent progress, missing status/error branch,
  unknown error value, missing/wrong ``response_contract``,
  ``reply_within_seconds`` outside 1..300, naive ``last_activity``);
- ``format: "date-time"`` is checked with an explicit RFC3339/aware-UTC
  validator because draft-07 ``format`` is annotation-only without a
  registered FormatChecker;
- fixtures contain no secrets or absolute host paths.

Task-8 adds the runtime validators/sanitization/parsing pins for
``scripts/lib/status_probe.py`` (constants, dataclasses, validator parity,
sanitization, parsing and import/AST guards); merge/render pins follow in
task-9.

Run: python3 -m pytest tests/test_status_probe_schema.py -q
"""
from __future__ import annotations

import ast
import inspect
import json
import re
import sys
from dataclasses import FrozenInstanceError, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import status_probe, status_view, status_view_sources  # noqa: E402
from lib.status_view import AgentStatusRow, SourceGap, StatusSnapshot  # noqa: E402

_QUERY_SCHEMA_PATH = REPO_ROOT / "schemas" / "status-query.schema.json"
_RESPONSE_SCHEMA_PATH = REPO_ROOT / "schemas" / "status-response.schema.json"
_STATUS_PROBE_PATH = REPO_ROOT / "scripts" / "lib" / "status_probe.py"

#: Mirrors IC-10 PROBE_FIELDS (schema and runtime share this contract).
_PROBE_FIELDS = [
    "agent",
    "role",
    "task_ref",
    "task",
    "status",
    "progress",
    "last_activity",
    "blocked_reason",
    "result",
]

#: Mirrors IC-10 PROBE_TEXT_LIMITS (schema maxLength == runtime validator limit).
_PROBE_TEXT_LIMITS = {
    "agent": 64,
    "role": 64,
    "task_ref": 128,
    "task": 300,
    "result": 500,
    "blocked_reason": 300,
}

_PROBE_STATUSES = ["pending", "running", "blocked", "done", "failed", "unknown"]
_PROBE_ERROR_KINDS = ["timeout", "invalid", "unavailable"]

_AWARE_TS_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})$"
)


def _jsonschema():
    return pytest.importorskip("jsonschema")


def _load_schema(path: Path) -> dict:
    assert path.is_file(), f"missing schema file: {path.name}"
    return json.loads(path.read_text(encoding="utf-8"))


_AWARE_TS_PARTS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[Tt](\d{2}:\d{2}:\d{2})(?:\.(\d+))?"
    r"(Z|z|[+-]\d{2}:\d{2})$"
)


def _normalize_aware_rfc3339(value: str) -> str:
    match = _AWARE_TS_PARTS_RE.match(value)
    assert match is not None, value
    date, clock, fraction, offset = match.groups()
    if fraction is not None:
        clock = "{}.{}".format(clock, (fraction + "000000")[:6])
    if offset in ("Z", "z"):
        offset = "+00:00"
    return "{}T{}{}".format(date, clock, offset)


def _is_aware_rfc3339(value: object) -> bool:
    """Explicit RFC3339 / aware-UTC validator (draft-07 format is annotation-only)."""
    if not isinstance(value, str) or not _AWARE_TS_RE.match(value):
        return False
    try:
        parsed = datetime.fromisoformat(_normalize_aware_rfc3339(value))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def _errors(schema_path: Path, document: object) -> list[str]:
    """Validate *document* against *schema_path* plus semantic/format checks."""
    jsonschema = _jsonschema()
    schema = _load_schema(schema_path)
    validator = jsonschema.Draft7Validator(schema, format_checker=jsonschema.FormatChecker())
    messages = [error.message for error in validator.iter_errors(document)]
    if schema_path is _RESPONSE_SCHEMA_PATH and isinstance(document, dict):
        last_activity = document.get("last_activity")
        if last_activity is not None and not _is_aware_rfc3339(last_activity):
            messages.append("last_activity must be an aware RFC3339 timestamp")
        progress = document.get("progress")
        if (
            isinstance(progress, dict)
            and isinstance(progress.get("done"), int)
            and not isinstance(progress.get("done"), bool)
            and isinstance(progress.get("total"), int)
            and not isinstance(progress.get("total"), bool)
            and progress["done"] > progress["total"]
        ):
            messages.append("progress done must not exceed total")
    return messages


# --- fixtures ---------------------------------------------------------------


def _valid_query(**extra) -> dict:
    query = {
        "protocol": "status-query-v1",
        "request_id": "SQ-abc12345",
        "reply_within_seconds": 60,
        "response_contract": "status-response-v1",
        "fields": list(_PROBE_FIELDS),
        "requester": "status-command",
    }
    query.update(extra)
    return query


def _valid_response(**extra) -> dict:
    response = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc12345",
        "agent": "developer",
        "role": "developer",
        "task_ref": "PLAN-1#task-7",
        "task": "Implement status probe schemas",
        "status": "running",
        "progress": {"done": 2, "total": 5},
        "last_activity": "2026-12-30T12:00:00Z",
        "blocked_reason": "",
        "result": "schemas written",
    }
    response.update(extra)
    return response


def _valid_error(**extra) -> dict:
    record = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc12345",
        "agent": "developer",
        "error": "timeout",
    }
    record.update(extra)
    return record


_VALID_QUERIES = [
    _valid_query(),
    {
        "protocol": "status-query-v1",
        "request_id": "SQ-abcdef",
        "response_contract": "status-response-v1",
        "fields": ["status"],
    },
]

_VALID_RESPONSES = [
    _valid_response(),
    {
        "protocol": "status-response-v1",
        "request_id": "SQ-abcdef",
        "agent": "developer",
        "status": "unknown",
    },
    _valid_error(),
    _valid_error(error="invalid"),
    _valid_error(error="unavailable"),
]

_INVALID_QUERY_CASES = [
    ("wrong_protocol", _valid_query(protocol="status-query-v2")),
    ("unknown_field", _valid_query(extra="nope")),
    ("missing_response_contract", {k: v for k, v in _valid_query().items()
                                   if k != "response_contract"}),
    ("wrong_response_contract", _valid_query(response_contract="status-response-v2")),
    ("reply_within_seconds_zero", _valid_query(reply_within_seconds=0)),
    ("reply_within_seconds_over_300", _valid_query(reply_within_seconds=301)),
    ("reply_within_seconds_string", _valid_query(reply_within_seconds="60")),
    ("fields_empty", _valid_query(fields=[])),
    ("fields_duplicate", _valid_query(fields=["status", "status"])),
    ("fields_unknown", _valid_query(fields=["bogus"])),
    ("request_id_bad_pattern", _valid_query(request_id="SQ-abc")),
    ("requester_overlong", _valid_query(requester="r" * 65)),
    ("missing_protocol", {k: v for k, v in _valid_query().items() if k != "protocol"}),
    ("missing_request_id", {k: v for k, v in _valid_query().items() if k != "request_id"}),
    ("missing_fields", {k: v for k, v in _valid_query().items() if k != "fields"}),
]

_INVALID_RESPONSE_CASES = [
    ("wrong_protocol", _valid_response(protocol="status-response-v2")),
    ("unknown_field", _valid_response(extra="nope")),
    ("missing_agent", {k: v for k, v in _valid_response().items() if k != "agent"}),
    ("empty_agent", _valid_response(agent="")),
    ("agent_overlong", _valid_response(agent="a" * 65)),
    ("role_overlong", _valid_response(role="r" * 65)),
    ("task_ref_overlong", _valid_response(task_ref="t" * 129)),
    ("task_overlong", _valid_response(task="t" * 301)),
    ("blocked_reason_overlong", _valid_response(blocked_reason="b" * 301)),
    ("result_overlong", _valid_response(result="r" * 501)),
    ("invalid_status", _valid_response(status="stalled")),
    ("missing_status_and_error", {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc12345",
        "agent": "developer",
    }),
    ("error_and_status", _valid_error(status="running")),
    ("error_and_role", _valid_error(role="developer")),
    ("unknown_error", _valid_error(error="exploded")),
    ("negative_progress_done", _valid_response(progress={"done": -1, "total": 5})),
    ("negative_progress_total", _valid_response(progress={"done": 0, "total": -1})),
    ("inconsistent_progress", _valid_response(progress={"done": 6, "total": 5})),
    ("progress_unknown_field", _valid_response(
        progress={"done": 1, "total": 2, "unit": "steps"})),
    ("progress_missing_total", _valid_response(progress={"done": 1})),
    ("naive_last_activity", _valid_response(last_activity="2026-12-30T12:00:00")),
    ("request_id_bad_pattern", _valid_response(request_id="SQ-abc")),
    ("missing_request_id", {k: v for k, v in _valid_response().items()
                            if k != "request_id"}),
]


# --- schema shape -----------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [_QUERY_SCHEMA_PATH, _RESPONSE_SCHEMA_PATH],
    ids=["query", "response"],
)
def test_schema_exists_and_is_draft7(path):
    schema = _load_schema(path)
    assert schema["$schema"].endswith("draft-07/schema#")
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False


def test_schemas_are_valid_draft7():
    jsonschema = _jsonschema()
    for path in (_QUERY_SCHEMA_PATH, _RESPONSE_SCHEMA_PATH):
        jsonschema.Draft7Validator.check_schema(_load_schema(path))


def test_query_schema_shape():
    schema = _load_schema(_QUERY_SCHEMA_PATH)
    assert schema["title"] == "Agent Status Query v1"
    properties = schema["properties"]
    assert properties["protocol"]["const"] == "status-query-v1"
    assert properties["request_id"]["pattern"] == r"^SQ-[A-Za-z0-9-]{6,48}$"
    reply = properties["reply_within_seconds"]
    assert (reply["minimum"], reply["maximum"], reply["default"]) == (1, 300, 60)
    assert properties["response_contract"]["const"] == "status-response-v1"
    fields = properties["fields"]
    assert fields["minItems"] == 1
    assert fields["uniqueItems"] is True
    assert fields["items"]["enum"] == _PROBE_FIELDS
    assert properties["requester"]["maxLength"] == 64
    assert set(schema["required"]) == {
        "protocol", "request_id", "fields", "response_contract",
    }


def test_response_schema_shape():
    schema = _load_schema(_RESPONSE_SCHEMA_PATH)
    assert schema["title"] == "Agent Status Response v1"
    properties = schema["properties"]
    assert properties["protocol"]["const"] == "status-response-v1"
    assert properties["request_id"]["pattern"] == r"^SQ-[A-Za-z0-9-]{6,48}$"
    assert properties["agent"]["minLength"] == 1
    assert properties["status"]["enum"] == _PROBE_STATUSES
    assert "unknown" in properties["status"]["enum"]
    assert properties["error"]["enum"] == _PROBE_ERROR_KINDS
    assert properties["last_activity"]["format"] == "date-time"
    for field, limit in _PROBE_TEXT_LIMITS.items():
        assert properties[field]["maxLength"] == limit, field
    progress = properties["progress"]
    assert progress["additionalProperties"] is False
    assert set(progress["required"]) == {"done", "total"}
    assert progress["properties"]["done"]["minimum"] == 0
    assert progress["properties"]["total"]["minimum"] == 0
    assert set(schema["required"]) == {"protocol", "request_id", "agent"}
    assert "oneOf" in schema or "if" in schema


# --- valid fixtures ---------------------------------------------------------


@pytest.mark.parametrize("query", _VALID_QUERIES, ids=["full", "minimal"])
def test_valid_query_fixtures(query):
    assert _errors(_QUERY_SCHEMA_PATH, query) == []


@pytest.mark.parametrize(
    "response",
    _VALID_RESPONSES,
    ids=["status_full", "status_unknown", "error_timeout",
         "error_invalid", "error_unavailable"],
)
def test_valid_response_fixtures(response):
    assert _errors(_RESPONSE_SCHEMA_PATH, response) == []


# --- invalid fixtures -------------------------------------------------------


@pytest.mark.parametrize(
    "case,document",
    _INVALID_QUERY_CASES,
    ids=[case for case, _doc in _INVALID_QUERY_CASES],
)
def test_invalid_query_rejected(case, document):
    assert _errors(_QUERY_SCHEMA_PATH, document), case


@pytest.mark.parametrize(
    "case,document",
    _INVALID_RESPONSE_CASES,
    ids=[case for case, _doc in _INVALID_RESPONSE_CASES],
)
def test_invalid_response_rejected(case, document):
    assert _errors(_RESPONSE_SCHEMA_PATH, document), case


# --- format / aware-UTC -----------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-30T12:00:00Z",
        "2026-12-30T12:00:00z",
        "2026-12-30T12:00:00+00:00",
        "2026-12-30T12:00:00+02:00",
        "2026-12-30T12:00:00.123Z",
        "2026-12-30T12:00:00.5Z",
        "2026-12-30T12:00:00.123+02:00",
        "2026-12-30T12:00:00.123456Z",
    ],
)
def test_aware_rfc3339_validator_accepts_aware_timestamps(value):
    assert _is_aware_rfc3339(value)


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-30T12:00:00",
        "2026-12-30 12:00:00",
        "not-a-timestamp",
        "",
        None,
    ],
)
def test_aware_rfc3339_validator_rejects_naive_or_invalid(value):
    assert not _is_aware_rfc3339(value)


def test_naive_last_activity_rejected_by_format_check():
    document = _valid_response(last_activity="2026-12-30T12:00:00")
    errors = _errors(_RESPONSE_SCHEMA_PATH, document)
    assert any("last_activity" in message for message in errors), errors


# --- no secrets / host paths in fixtures ------------------------------------

_FORBIDDEN_FIXTURE_TOKENS = (
    "/home/",
    "/Users/",
    "/root/",
    "C:\\",
    "file://",
    "api_key",
    "password",
    "secret",
)

_FORBIDDEN_FIXTURE_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9]{10,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{10,}"),
)


def test_fixtures_have_no_secrets_or_host_paths():
    serialized = json.dumps(
        {"queries": _VALID_QUERIES, "responses": _VALID_RESPONSES},
        ensure_ascii=False,
    )
    for token in _FORBIDDEN_FIXTURE_TOKENS:
        assert token not in serialized, token
    for pattern in _FORBIDDEN_FIXTURE_PATTERNS:
        assert not pattern.search(serialized), pattern.pattern


# ============================================================================
# Task 8: scripts/lib/status_probe.py - constants, dataclasses, validators,
# sanitization and parsing (IC-10, AC-STATUS-29/31/32/35/37)
# ============================================================================

_TASK8_EXPORTS = (
    "PROBE_SOURCE",
    "PROBE_QUERY_PROTOCOL",
    "PROBE_RESPONSE_PROTOCOL",
    "PROBE_DEFAULT_REPLY_WITHIN_SECONDS",
    "PROBE_MAX_REPLY_WITHIN_SECONDS",
    "PROBE_TIME_BUDGET_SECONDS",
    "PROBE_FIELDS",
    "PROBE_TEXT_LIMITS",
    "PROBE_GAP_KINDS",
    "PROBE_ERROR_KINDS",
    "ProbeStatusRow",
    "MergedStatusSnapshot",
    "validate_probe_query",
    "validate_probe_response",
    "sanitize_probe_text",
    "parse_probe_response_texts",
)


def test_probe_module_exists_and_exports_constants():
    assert _STATUS_PROBE_PATH.is_file()
    for name in _TASK8_EXPORTS:
        assert hasattr(status_probe, name), name
    assert status_probe.PROBE_SOURCE == "probe"
    assert status_probe.PROBE_QUERY_PROTOCOL == "status-query-v1"
    assert status_probe.PROBE_RESPONSE_PROTOCOL == "status-response-v1"
    assert status_probe.PROBE_DEFAULT_REPLY_WITHIN_SECONDS == 60
    assert status_probe.PROBE_MAX_REPLY_WITHIN_SECONDS == 300
    assert status_probe.PROBE_TIME_BUDGET_SECONDS == 60
    assert status_probe.PROBE_FIELDS == tuple(_PROBE_FIELDS)
    assert status_probe.PROBE_TEXT_LIMITS == _PROBE_TEXT_LIMITS
    assert status_probe.PROBE_GAP_KINDS == (
        "missing",
        "unavailable",
        "deviation",
        "timeout",
        "invalid",
    )
    assert status_probe.PROBE_ERROR_KINDS == tuple(_PROBE_ERROR_KINDS)
    assert status_probe.PROBE_STATUSES == tuple(_PROBE_STATUSES)
    for name in (
        "validate_probe_query",
        "validate_probe_response",
        "sanitize_probe_text",
        "parse_probe_response_texts",
    ):
        assert callable(getattr(status_probe, name)), name


@pytest.mark.parametrize(
    "name,params",
    [
        ("validate_probe_query", ["obj"]),
        ("validate_probe_response", ["obj"]),
        ("sanitize_probe_text", ["value", "field"]),
        ("parse_probe_response_texts", ["response_texts"]),
    ],
)
def test_probe_validator_signatures(name, params):
    signature = inspect.signature(getattr(status_probe, name))
    assert list(signature.parameters) == params


def test_probe_dataclasses_frozen_and_allowlisted():
    row = status_probe.ProbeStatusRow(agent="developer")
    assert row.role == ""
    assert row.task == ""
    assert row.task_ref == ""
    assert row.status == ""
    assert row.liveness == "unknown"
    assert row.blocked_reason == ""
    assert row.started_at is None
    assert row.last_activity is None
    assert row.result == ""
    assert row.source == ""
    assert row.progress is None
    row_dict = row.to_dict()
    assert "progress" not in row_dict
    assert row_dict == {
        "agent": "developer",
        "role": "",
        "task": "",
        "task_ref": "",
        "status": "",
        "liveness": "unknown",
        "blocked_reason": "",
        "started_at": None,
        "last_activity": None,
        "result": "",
        "source": "",
    }
    with pytest.raises(FrozenInstanceError):
        row.agent = "x"  # type: ignore[misc]

    with_progress = status_probe.ProbeStatusRow(
        agent="developer", status="running", progress=(2, 5), source="probe"
    )
    assert with_progress.to_dict()["progress"] == {"done": 2, "total": 5}
    assert row.progress is None

    field_names = [f.name for f in fields(status_probe.ProbeStatusRow)]
    assert field_names == [
        "agent",
        "role",
        "task",
        "task_ref",
        "status",
        "liveness",
        "blocked_reason",
        "started_at",
        "last_activity",
        "result",
        "source",
        "progress",
    ]

    snapshot = status_probe.MergedStatusSnapshot(generated_at="2026-12-30T12:00:00Z")
    assert snapshot.scope == "current"
    assert snapshot.session_id is None
    assert snapshot.plan_ref == ""
    assert snapshot.rows == ()
    assert snapshot.sources == ()
    assert snapshot.gaps == ()
    snapshot_dict = snapshot.to_dict()
    assert set(snapshot_dict) == {
        "generated_at",
        "scope",
        "session_id",
        "plan_ref",
        "next_task",
        "tasks",
        "steps",
        "rows",
        "sources",
        "gaps",
    }
    assert snapshot_dict["rows"] == []
    assert snapshot_dict["sources"] == {}
    assert snapshot_dict["gaps"] == []
    with pytest.raises(FrozenInstanceError):
        snapshot.scope = "all"  # type: ignore[misc]

    merged = status_probe.MergedStatusSnapshot(
        generated_at="2026-12-30T12:00:00Z",
        rows=(with_progress,),
        sources=(("probe", "ok"),),
        gaps=(SourceGap(source="probe", kind="invalid", message="bad"),),
    )
    merged_dict = merged.to_dict()
    assert merged_dict["rows"][0]["progress"] == {"done": 2, "total": 5}
    assert merged_dict["sources"] == {"probe": "ok"}
    assert merged_dict["gaps"] == [
        {"source": "probe", "kind": "invalid", "message": "bad"}
    ]


# --- validators: valid inputs ------------------------------------------------


@pytest.mark.parametrize("query", _VALID_QUERIES, ids=["full", "minimal"])
def test_validate_probe_query_accepts_valid(query):
    assert status_probe.validate_probe_query(query) is None


@pytest.mark.parametrize(
    "response",
    _VALID_RESPONSES,
    ids=["status_full", "status_unknown", "error_timeout",
         "error_invalid", "error_unavailable"],
)
def test_validate_probe_response_accepts_valid(response):
    assert status_probe.validate_probe_response(response) is None


@pytest.mark.parametrize(
    "response",
    [
        {
            "protocol": "status-response-v1",
            "request_id": "SQ-abcdef",
            "agent": "developer",
            "status": "pending",
        },
        {
            "protocol": "status-response-v1",
            "request_id": "SQ-abcdef",
            "agent": "developer",
            "status": "blocked",
            "blocked_reason": "waiting for upstream",
        },
        {
            "protocol": "status-response-v1",
            "request_id": "SQ-abcdef",
            "agent": "developer",
            "status": "done",
            "result": "all green",
        },
        {
            "protocol": "status-response-v1",
            "request_id": "SQ-abcdef",
            "agent": "developer",
            "status": "failed",
            "progress": {"done": 0, "total": 0},
            "last_activity": "2026-12-30T12:00:00.123+02:00",
        },
    ],
)
def test_validate_probe_response_accepts_extra_valid(response):
    assert status_probe.validate_probe_response(response) is None


# --- validators: invalid schema fixtures ------------------------------------


@pytest.mark.parametrize(
    "case,document",
    _INVALID_QUERY_CASES,
    ids=[case for case, _doc in _INVALID_QUERY_CASES],
)
def test_validate_probe_query_rejects_invalid_schema_cases(case, document):
    reason = status_probe.validate_probe_query(document)
    assert isinstance(reason, str) and reason, case


@pytest.mark.parametrize(
    "case,document",
    _INVALID_RESPONSE_CASES,
    ids=[case for case, _doc in _INVALID_RESPONSE_CASES],
)
def test_validate_probe_response_rejects_invalid_schema_cases(case, document):
    reason = status_probe.validate_probe_response(document)
    assert isinstance(reason, str) and reason, case


# --- validators: extra runtime-only invalid inputs --------------------------


@pytest.mark.parametrize(
    "document",
    [None, [], "query", 42, True, 3.5],
    ids=["none", "list", "str", "int", "bool", "float"],
)
def test_validate_probe_query_rejects_non_objects(document):
    assert status_probe.validate_probe_query(document)


@pytest.mark.parametrize(
    "document",
    [None, [], "response", 42, True, 3.5],
    ids=["none", "list", "str", "int", "bool", "float"],
)
def test_validate_probe_response_rejects_non_objects(document):
    assert status_probe.validate_probe_response(document)


_EXTRA_INVALID_QUERY_CASES = [
    ("reply_bool", _valid_query(reply_within_seconds=True)),
    ("reply_float", _valid_query(reply_within_seconds=60.0)),
    ("fields_string", _valid_query(fields="status")),
    ("fields_non_string_item", _valid_query(fields=["status", 1])),
    ("requester_non_string", _valid_query(requester=123)),
    ("protocol_non_string", _valid_query(protocol=123)),
    ("request_id_non_string", _valid_query(request_id=123)),
]


@pytest.mark.parametrize(
    "case,document",
    _EXTRA_INVALID_QUERY_CASES,
    ids=[case for case, _doc in _EXTRA_INVALID_QUERY_CASES],
)
def test_validate_probe_query_rejects_extra_invalid(case, document):
    assert status_probe.validate_probe_query(document), case


_EXTRA_INVALID_RESPONSE_CASES = [
    ("agent_non_string", _valid_response(agent=123)),
    ("error_non_string", _valid_error(error=123)),
    ("status_non_string", _valid_response(status=123)),
    ("role_non_string", _valid_response(role=123)),
    ("task_ref_non_string", _valid_response(task_ref=123)),
    ("task_non_string", _valid_response(task=123)),
    ("blocked_reason_non_string", _valid_response(blocked_reason=123)),
    ("result_non_string", _valid_response(result=123)),
    ("progress_not_object", _valid_response(progress=[1, 2])),
    ("progress_done_bool", _valid_response(progress={"done": True, "total": 2})),
    ("progress_total_bool", _valid_response(progress={"done": 1, "total": False})),
    ("progress_done_float", _valid_response(progress={"done": 1.0, "total": 2})),
    ("progress_total_float", _valid_response(progress={"done": 1, "total": 2.5})),
    ("last_activity_non_string", _valid_response(last_activity=123)),
    ("last_activity_space_separated",
     _valid_response(last_activity="2026-12-30 12:00:00Z")),
    ("last_activity_bad_calendar",
     _valid_response(last_activity="2026-13-40T12:00:00Z")),
    ("last_activity_bad_offset",
     _valid_response(last_activity="2026-12-30T12:00:00+0200")),
    ("protocol_non_string", _valid_response(protocol=123)),
    ("request_id_non_string", _valid_response(request_id=123)),
]
for _data_field in ("role", "task_ref", "task", "status", "progress",
                    "last_activity", "blocked_reason", "result"):
    if _data_field == "status":
        _EXTRA_INVALID_RESPONSE_CASES.append(
            ("error_with_status", _valid_error(status="running"))
        )
    elif _data_field == "progress":
        _EXTRA_INVALID_RESPONSE_CASES.append(
            ("error_with_progress", _valid_error(progress={"done": 1, "total": 2}))
        )
    elif _data_field == "last_activity":
        _EXTRA_INVALID_RESPONSE_CASES.append(
            ("error_with_last_activity",
             _valid_error(last_activity="2026-12-30T12:00:00Z"))
        )
    else:
        _EXTRA_INVALID_RESPONSE_CASES.append(
            ("error_with_" + _data_field, _valid_error(**{_data_field: "x"}))
        )


@pytest.mark.parametrize(
    "case,document",
    _EXTRA_INVALID_RESPONSE_CASES,
    ids=[case for case, _doc in _EXTRA_INVALID_RESPONSE_CASES],
)
def test_validate_probe_response_rejects_extra_invalid(case, document):
    assert status_probe.validate_probe_response(document), case


def test_validators_never_raise_on_hostile_input():
    weird = [
        None,
        "",
        0,
        1.5,
        True,
        [],
        [None],
        {},
        {"protocol": None},
        {"protocol": "status-query-v1", "request_id": None,
         "fields": [None], "response_contract": None},
        {"protocol": "status-response-v1", "request_id": "SQ-abcdef",
         "agent": "developer", "status": "running",
         "progress": {"done": True, "total": 2}},
        {"protocol": "status-response-v1", "request_id": "SQ-abcdef",
         "agent": "developer", "status": "running",
         "progress": None},
        object(),
    ]
    for obj in weird:
        for validator in (
            status_probe.validate_probe_query,
            status_probe.validate_probe_response,
        ):
            reason = validator(obj)
            assert reason is None or (isinstance(reason, str) and reason)


# --- schema / runtime parity ------------------------------------------------


def test_schema_and_runtime_validators_are_parity():
    _jsonschema()  # skip cleanly if the optional test dependency is absent
    for query in _VALID_QUERIES:
        assert _errors(_QUERY_SCHEMA_PATH, query) == []
        assert status_probe.validate_probe_query(query) is None
    for response in _VALID_RESPONSES:
        assert _errors(_RESPONSE_SCHEMA_PATH, response) == []
        assert status_probe.validate_probe_response(response) is None
    for case, document in _INVALID_QUERY_CASES:
        assert _errors(_QUERY_SCHEMA_PATH, document), case
        assert status_probe.validate_probe_query(document), case
    for case, document in _INVALID_RESPONSE_CASES:
        assert _errors(_RESPONSE_SCHEMA_PATH, document), case
        assert status_probe.validate_probe_response(document), case


def test_schema_and_runtime_reject_overlong_without_truncation():
    _jsonschema()
    for field_name, limit in _PROBE_TEXT_LIMITS.items():
        response = _valid_response(**{field_name: "x" * (limit + 1)})
        assert _errors(_RESPONSE_SCHEMA_PATH, response), field_name
        reason = status_probe.validate_probe_response(response)
        assert reason and "maxLength" in reason, field_name
        assert len(response[field_name]) == limit + 1
    query = _valid_query(requester="r" * 65)
    assert _errors(_QUERY_SCHEMA_PATH, query)
    reason = status_probe.validate_probe_query(query)
    assert reason and "maxLength" in reason
    assert len(query["requester"]) == 65


def test_parse_overlong_record_is_invalid_gap_not_truncated():
    limit = status_probe.PROBE_TEXT_LIMITS["result"]
    response = _valid_response(result="r" * (limit + 1))
    records, gaps = status_probe.parse_probe_response_texts(
        [json.dumps(response)]
    )
    assert records == ()
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.source == "probe"
    assert gap.kind == "invalid"
    assert gap.message.startswith("invalid probe response: ")
    assert "maxLength" in gap.message
    assert len(response["result"]) == limit + 1
    assert all(g.kind != "deviation" for g in gaps)


# --- sanitize_probe_text ----------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [None, 42, True, 3.5, [], {}, object()],
    ids=["none", "int", "bool", "float", "list", "dict", "object"],
)
def test_sanitize_probe_text_non_string_returns_empty_without_gaps(value):
    assert status_probe.sanitize_probe_text(value, "task") == ("", ())


@pytest.mark.parametrize(
    "value",
    [
        "plain text",
        "",
        "running task ref PLANS-1#task-2",
        "progress done/total 2/5",
        "ratio status/23 and 50/50 are not path tokens",
        "see https://example.com/status for details",
        "docs at http://localhost:8080/health",
    ],
)
def test_sanitize_probe_text_keeps_clean_text(value):
    assert status_probe.sanitize_probe_text(value, "task") == (value, ())


@pytest.mark.parametrize(
    "value",
    [
        "C:\\Users\\alice\\project",
        "D:/work/file.txt",
        "see C:\\temp\\x",
        "\\\\server\\share\\file",
        "~/private/notes.txt",
        "see ~/secret",
        "file:///tmp/data",
        "FILE:///etc/passwd",
        "/home/alice/project",
        "/Users/alice/project",
        "/root/.ssh/id_rsa",
        "/etc/passwd",
        "/tmp/anything",
        "open (/var/log/app.log)",
        "list [/opt/data]",
        "{/srv/file}",
        "/status",
        "path=/home/alice/x",
        "a=/etc/passwd",
        "see=/home/alice/project",
        "path:/home/alice/x",
        "dir=/opt/data;",
    ],
)
def test_sanitize_probe_text_drops_host_path_patterns(value):
    sanitized, gaps = status_probe.sanitize_probe_text(value, "task")
    assert sanitized == ""
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.source == "probe"
    assert gap.kind == "deviation"
    assert gap.message == "task dropped: absolute host path"


@pytest.mark.parametrize(
    "value",
    [
        "api_key=abc123",
        "apikey: abc123",
        "API-KEY=abc123",
        "password=hunter2",
        "secret: topsecret",
        "token=abcdef123456",
        "Authorization: Bearer " + "abcdef123456",
        "Authorization: Basic SECRET",
        "authorization: Basic dXNlcjpwYXNz",
        "Proxy-Authorization: Basic Zm9vOmJhcg==",
        "key sk-ABCdef1234567890",
        "ghp_ABCDEFGHIJKLMNOP1234",
        "aws " + "AKIA" + "ABCDEFGHIJKLMNOP",
        "-----BEGIN RSA PRIVATE KEY-----",
    ],
)
def test_sanitize_probe_text_drops_secret_patterns(value):
    sanitized, gaps = status_probe.sanitize_probe_text(value, "result")
    assert sanitized == ""
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.source == "probe"
    assert gap.kind == "deviation"
    assert gap.message == "result dropped: secret pattern"


def test_sanitize_probe_text_never_truncates():
    long_clean = "a" * 5000
    assert status_probe.sanitize_probe_text(long_clean, "result") == (
        long_clean,
        (),
    )
    long_dirty = "a" * 5000 + " /etc/passwd"
    sanitized, gaps = status_probe.sanitize_probe_text(long_dirty, "result")
    assert sanitized == ""
    assert len(gaps) == 1
    assert gaps[0].kind == "deviation"


def test_sanitize_probe_text_uses_field_in_gap_message():
    _sanitized, gaps = status_probe.sanitize_probe_text("/etc/passwd", "blocked_reason")
    assert gaps[0].message == "blocked_reason dropped: absolute host path"


# --- parse_probe_response_texts ---------------------------------------------


def test_parse_probe_response_texts_object():
    response = _valid_response()
    records, gaps = status_probe.parse_probe_response_texts([json.dumps(response)])
    assert records == (response,)
    assert gaps == ()


def test_parse_probe_response_texts_array():
    first = _valid_response()
    second = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abcdef",
        "agent": "tester",
        "status": "unknown",
    }
    records, gaps = status_probe.parse_probe_response_texts(
        [json.dumps([first, second])]
    )
    assert records == (first, second)
    assert gaps == ()


def test_parse_probe_response_texts_array_empty():
    assert status_probe.parse_probe_response_texts(["[]"]) == ((), ())


def test_parse_probe_response_texts_array_invalid_elements():
    valid = _valid_response()
    invalid_record = _valid_response(status="stalled")
    records, gaps = status_probe.parse_probe_response_texts(
        [json.dumps([valid, 42, invalid_record])]
    )
    assert records == (valid,)
    assert len(gaps) == 2
    assert all(gap.kind == "invalid" and gap.source == "probe" for gap in gaps)
    assert all(gap.message.startswith("invalid probe response: ") for gap in gaps)


def test_parse_probe_response_texts_jsonl():
    first = _valid_response()
    error_record = _valid_error(error="timeout")
    text = "\n".join(
        ["", json.dumps(first), "   ", json.dumps(error_record), ""]
    )
    records, gaps = status_probe.parse_probe_response_texts([text])
    assert records == (first, error_record)
    assert gaps == ()


def test_parse_probe_response_texts_jsonl_mixed_invalid_and_unparsable():
    first = _valid_response()
    bad_record = _valid_response(protocol="status-response-v2")
    text = "\n".join(
        [json.dumps(first), "not json", json.dumps(bad_record)]
    )
    records, gaps = status_probe.parse_probe_response_texts([text])
    assert records == (first,)
    assert [gap.kind for gap in gaps] == ["invalid", "invalid"]
    assert gaps[0].message == "invalid probe response: unparsable json"
    assert gaps[1].message.startswith("invalid probe response: ")


@pytest.mark.parametrize(
    "text",
    ["not json", "{broken", "", "   \n  "],
    ids=["prose", "broken_object", "empty", "whitespace"],
)
def test_parse_probe_response_texts_unparseable_gaps(text):
    records, gaps = status_probe.parse_probe_response_texts([text])
    assert records == ()
    assert len(gaps) == 1
    assert gaps[0].source == "probe"
    assert gaps[0].kind == "invalid"
    assert gaps[0].message == "invalid probe response: unparsable json"


@pytest.mark.parametrize(
    "text",
    ["42", '"text"', "null", "[1, 2]"],
    ids=["int", "string", "null", "array_of_scalars"],
)
def test_parse_probe_response_texts_non_object_json(text):
    records, gaps = status_probe.parse_probe_response_texts([text])
    assert records == ()
    assert gaps
    assert all(
        gap.kind == "invalid"
        and gap.message.startswith("invalid probe response: ")
        for gap in gaps
    )


def test_parse_probe_response_texts_invalid_record_reason():
    response = _valid_response(agent="")
    records, gaps = status_probe.parse_probe_response_texts([json.dumps(response)])
    assert records == ()
    assert len(gaps) == 1
    assert gaps[0].kind == "invalid"
    assert gaps[0].message.startswith("invalid probe response: ")
    assert "agent" in gaps[0].message


def test_parse_probe_response_texts_message_matches_ic9_prefix():
    _records, gaps = status_probe.parse_probe_response_texts(["{broken"])
    assert gaps[0].message == "invalid probe response: unparsable json"


def test_parse_probe_response_texts_empty_sequence_and_hostile_inputs():
    assert status_probe.parse_probe_response_texts([]) == ((), ())
    records, gaps = status_probe.parse_probe_response_texts(
        [None, 123, "not json"]
    )
    assert records == ()
    assert len(gaps) == 3
    assert all(gap.kind == "invalid" and gap.source == "probe" for gap in gaps)


def test_parse_probe_response_texts_multiple_objects_and_errors_never_raise():
    first = _valid_response()
    second = _valid_response(agent="tester")
    records, gaps = status_probe.parse_probe_response_texts(
        [json.dumps(first), json.dumps(second), "{broken"]
    )
    assert records == (first, second)
    assert len(gaps) == 1
    assert gaps[0].message == "invalid probe response: unparsable json"


# --- import / AST guards (AC-STATUS-27/32/37) -------------------------------


_FORBIDDEN_PROBE_IMPORT_ROOTS = {
    "socket",
    "urllib",
    "http",
    "subprocess",
    "requests",
    "httpx",
    "aiohttp",
    "ftplib",
    "telnetlib",
    "smtplib",
    "ssl",
}
_FORBIDDEN_PROBE_BUILTIN_CALLS = {
    "eval",
    "exec",
    "compile",
    "__import__",
    "open",
    "input",
}
_FORBIDDEN_PROBE_ATTR_CALLS = {
    "write_atomic",
    "mkdir",
    "makedirs",
    "unlink",
    "rmdir",
    "chmod",
    "system",
    "popen",
    "Popen",
    "check_output",
    "check_call",
    "spawn",
    "fork",
}


def _imported_modules(tree: ast.AST) -> list:
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * (node.level or 0)
            modules.append((node.lineno, prefix + (node.module or "")))
    return modules


def test_status_probe_imports_status_view_one_way():
    tree = ast.parse(_STATUS_PROBE_PATH.read_text(encoding="utf-8"))
    modules = [module for _lineno, module in _imported_modules(tree)]
    assert any(module.endswith("status_view") for module in modules), modules
    for path in sorted((REPO_ROOT / "scripts" / "lib").glob("status_view*.py")):
        source = path.read_text(encoding="utf-8")
        assert "status_probe" not in source, path.name
        view_tree = ast.parse(source)
        for _lineno, module in _imported_modules(view_tree):
            assert "status_probe" not in module, path.name


def test_status_view_facade_has_no_probe_or_side_effect_tokens():
    source = (REPO_ROOT / "scripts" / "lib" / "status_view.py").read_text(
        encoding="utf-8"
    )
    for token in (
        "status_probe",
        "socket",
        "urllib",
        "http",
        "subprocess",
        "write_atomic",
        "mkdir",
    ):
        assert token not in source, token


def test_status_probe_has_no_forbidden_imports_or_calls():
    source = _STATUS_PROBE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for lineno, module in _imported_modules(tree):
        root = module.lstrip(".").split(".")[0]
        assert root not in _FORBIDDEN_PROBE_IMPORT_ROOTS, (lineno, module)
        assert module not in ("io", ".io", "lib.io"), (lineno, module)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            assert func.id not in _FORBIDDEN_PROBE_BUILTIN_CALLS, (
                node.lineno,
                func.id,
            )
        elif isinstance(func, ast.Attribute):
            assert func.attr not in _FORBIDDEN_PROBE_ATTR_CALLS, (
                node.lineno,
                func.attr,
            )


def test_status_probe_has_no_provider_names_or_control_tool_literals():
    source = _STATUS_PROBE_PATH.read_text(encoding="utf-8")
    providers = yaml.safe_load(
        (REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
    assert providers
    for provider_name in providers:
        assert provider_name not in source, provider_name
    for token in (
        "SendMessage",
        "send_message",
        "TaskStop",
        "send_input",
        "close_agent",
        "wait_agent",
        "provider ==",
    ):
        assert token not in source, token


# ============================================================================
# Task 9: merge_probe_results and render_merged_status
# ============================================================================

_TASK9_NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
_TASK9_EXPORTS = ("merge_probe_results", "render_merged_status")


def _probe_response(**extra) -> dict:
    record = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc12345",
        "agent": "developer",
        "status": "running",
    }
    record.update(extra)
    return record


def _probe_texts(*records) -> list[str]:
    return [json.dumps(record) for record in records]


def _artifact_row(**extra) -> AgentStatusRow:
    row = {
        "agent": "developer",
        "status": "running",
        "last_activity": "2026-12-30T11:50:00+00:00",
        "liveness": "alive",
        "source": "checkpoint",
    }
    row.update(extra)
    return AgentStatusRow(**row)


def _snapshot(rows=(), gaps=(), sources=None, plan_ref="") -> StatusSnapshot:
    if sources is None:
        sources = (
            ("checkpoint", "ok"),
            ("progress", "empty"),
            ("ledger", "empty"),
            ("handoff", "empty"),
            ("viz", "empty"),
        )
    return StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id="session-1",
        plan_ref=plan_ref,
        next_task="task-9",
        tasks_done=8,
        tasks_total=17,
        steps_done=3,
        steps_total=5,
        rows=tuple(rows),
        sources=tuple(sources),
        gaps=tuple(gaps),
    )


def _merge(snapshot, response_texts, **kwargs):
    return status_probe.merge_probe_results(
        snapshot,
        response_texts,
        project_root=kwargs.pop("project_root", REPO_ROOT),
        config=kwargs.pop("config", None),
        probe_state=kwargs.pop("probe_state", None),
        now=kwargs.pop("now", _TASK9_NOW),
    )


def _probe_gaps(merged):
    return [gap for gap in merged.gaps if gap.source == "probe"]


def test_task9_exports_and_signatures():
    for name in _TASK9_EXPORTS:
        assert callable(getattr(status_probe, name)), name
    merge_sig = inspect.signature(status_probe.merge_probe_results)
    assert list(merge_sig.parameters) == [
        "snapshot",
        "response_texts",
        "project_root",
        "config",
        "probe_state",
        "now",
    ]
    for name in ("snapshot", "response_texts"):
        assert merge_sig.parameters[name].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    for name in ("project_root", "config", "probe_state", "now"):
        assert merge_sig.parameters[name].kind == inspect.Parameter.KEYWORD_ONLY
    assert merge_sig.parameters["config"].default is None
    assert merge_sig.parameters["probe_state"].default is None
    assert merge_sig.parameters["now"].default is None
    render_sig = inspect.signature(status_probe.render_merged_status)
    assert list(render_sig.parameters) == ["merged", "format", "detail"]
    assert render_sig.parameters["merged"].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert render_sig.parameters["format"].kind == inspect.Parameter.KEYWORD_ONLY
    assert render_sig.parameters["detail"].kind == inspect.Parameter.KEYWORD_ONLY
    assert render_sig.parameters["format"].default == "table"
    assert render_sig.parameters["detail"].default == "normal"


def test_merge_probe_overrides_artifact_and_reports_conflicts():
    snapshot = _snapshot(
        rows=[
            _artifact_row(
                task="artifact task",
                task_ref="PLAN-1#task-7",
                result="artifact result",
                started_at="2026-12-30T11:00:00+00:00",
            )
        ]
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                role="senior-developer",
                task="probe task",
                task_ref="PLAN-1#task-7",
                status="done",
                result="probe result",
            )
        ),
    )
    assert len(merged.rows) == 1
    row = merged.rows[0]
    assert row.role == "senior-developer"
    assert row.task == "probe task"
    assert row.status == "done"
    assert row.result == "probe result"
    assert row.started_at == "2026-12-30T11:00:00+00:00"
    assert row.source == "probe"
    assert row.liveness == "not_applicable"
    assert merged.sources[-1] == ("probe", "ok")
    messages = [gap.message for gap in _probe_gaps(merged)]
    assert "status differs from checkpoint (PLAN-1#task-7); probe value kept" in messages
    assert "result differs from checkpoint (PLAN-1#task-7); probe value kept" in messages
    assert "task differs from checkpoint (PLAN-1#task-7); probe value kept" in messages
    assert all(gap.kind == "deviation" for gap in _probe_gaps(merged))


def test_merge_artifacts_fill_gaps_without_role_gap():
    snapshot = _snapshot(
        rows=[
            _artifact_row(
                task="artifact task",
                task_ref="PLAN-1#task-7",
                result="artifact result",
                started_at="2026-12-30T11:00:00+00:00",
            )
        ]
    )
    merged = _merge(
        snapshot,
        _probe_texts(_probe_response(task_ref="PLAN-1#task-7", status="running")),
    )
    row = merged.rows[0]
    assert row.role == ""
    assert row.task == "artifact task"
    assert row.result == "artifact result"
    assert row.started_at == "2026-12-30T11:00:00+00:00"
    assert row.task_ref == "PLAN-1#task-7"
    assert _probe_gaps(merged) == []
    assert merged.sources[-1] == ("probe", "ok")


def test_merge_unknown_status_is_no_value():
    snapshot = _snapshot(
        rows=[_artifact_row(task_ref="PLAN-1#task-7", status="running")]
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(task_ref="PLAN-1#task-7", status="unknown")
        ),
    )
    row = merged.rows[0]
    assert row.status == "running"
    assert row.liveness == "alive"
    assert _probe_gaps(merged) == []

    empty_snapshot = _snapshot(rows=[_artifact_row(task_ref="PLAN-1#task-8", status="")])
    merged_empty = _merge(
        empty_snapshot,
        _probe_texts(
            _probe_response(task_ref="PLAN-1#task-8", status="unknown")
        ),
    )
    missing = _probe_gaps(merged_empty)
    assert len(missing) == 1
    assert missing[0].kind == "missing"
    assert missing[0].message == "probe returned unknown status for PLAN-1#task-8"

    new_merged = _merge(_snapshot(), _probe_texts(_probe_response(status="unknown")))
    assert len(new_merged.rows) == 1
    assert new_merged.rows[0].status == ""
    assert new_merged.rows[0].liveness == "unknown"
    gaps = _probe_gaps(new_merged)
    assert [gap.kind for gap in gaps] == ["missing"]
    assert gaps[0].message == "probe returned unknown status for developer"


def test_merge_role_optional_and_host_path_and_overlong():
    snapshot = _snapshot(rows=[_artifact_row(task_ref="PLAN-1#task-7")])
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(task_ref="PLAN-1#task-7", role="developer")
        ),
    )
    assert merged.rows[0].role == "developer"
    assert _probe_gaps(merged) == []

    merged_missing = _merge(
        snapshot,
        _probe_texts(_probe_response(task_ref="PLAN-1#task-7")),
    )
    assert merged_missing.rows[0].role == ""
    assert _probe_gaps(merged_missing) == []

    merged_path = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(agent="browser", role="/home/alice/role")
        ),
    )
    assert merged_path.rows[0].role == ""
    gaps = _probe_gaps(merged_path)
    assert any(
        gap.kind == "deviation"
        and gap.message == "role dropped: absolute host path"
        for gap in gaps
    )

    overlong = "r" * (status_probe.PROBE_TEXT_LIMITS["role"] + 1)
    merged_long = _merge(
        _snapshot(rows=[_artifact_row(task_ref="PLAN-1#task-7")]),
        _probe_texts(_probe_response(task_ref="PLAN-1#task-7", role=overlong)),
    )
    assert len(merged_long.rows[0].role) == 0
    long_gaps = _probe_gaps(merged_long)
    assert [gap.kind for gap in long_gaps] == ["invalid"]
    assert "maxLength" in long_gaps[0].message
    assert all(gap.kind != "deviation" for gap in long_gaps)
    assert len(overlong) == status_probe.PROBE_TEXT_LIMITS["role"] + 1


def test_merge_progress_only_in_merged_model_and_render_visibility():
    snapshot = _snapshot(
        rows=[
            _artifact_row(agent="alpha", task_ref="PLAN-1#task-1"),
            _artifact_row(agent="beta", task_ref="PLAN-1#task-2"),
        ]
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                agent="alpha",
                task_ref="PLAN-1#task-1",
                progress={"done": 2, "total": 5},
            )
        ),
    )
    by_agent = {row.agent: row for row in merged.rows}
    assert by_agent["alpha"].progress == (2, 5)
    assert by_agent["beta"].progress is None
    assert by_agent["alpha"].to_dict()["progress"] == {"done": 2, "total": 5}
    assert "progress" not in by_agent["beta"].to_dict()

    json_merged = json.loads(status_probe.render_merged_status(merged, format="json"))
    rows = {row["agent"]: row for row in json_merged["rows"]}
    assert rows["alpha"]["progress"] == {"done": 2, "total": 5}
    assert "progress" not in rows["beta"]

    progress_re = re.compile(r"progress=\d+/\d+")
    for fmt in ("table", "list", "compact"):
        for detail in ("summary", "normal"):
            rendered = status_probe.render_merged_status(
                merged, format=fmt, detail=detail
            )
            assert progress_re.search(rendered) is None, (fmt, detail)
        full = status_probe.render_merged_status(merged, format=fmt, detail="full")
        assert progress_re.findall(full) == ["progress=2/5"], fmt


def test_render_table_keeps_columns_and_full_detail_fields():
    merged = _merge(
        _snapshot(
            rows=[
                _artifact_row(
                    task_ref="PLAN-1#task-7",
                    started_at="2026-12-30T11:00:00+00:00",
                )
            ]
        ),
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-7",
                role="developer",
                progress={"done": 3, "total": 4},
            )
        ),
    )
    rendered = status_probe.render_merged_status(
        merged, format="table", detail="full"
    )
    lines = rendered.splitlines()
    assert "- Scope: current" in lines
    assert "- Session: session-1" in lines
    assert "- generated_at: 2026-12-30T12:00:00+00:00" in lines
    assert "| Agent | Task | Status | Liveness | Last activity | Result |" in lines
    assert "### Row details" in lines
    detail = [line for line in lines if line.startswith("- developer:")]
    assert len(detail) == 1
    assert "role=developer" in detail[0]
    assert "task_ref=PLAN-1#task-7" in detail[0]
    assert "started_at=2026-12-30T11:00:00+00:00" in detail[0]
    assert "source=probe" in detail[0]
    assert "blocked_reason=" in detail[0]
    assert "progress=3/4" in detail[0]


def test_merge_blocked_without_reason_gap_and_artifact_reason_fills():
    merged = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(
                agent="developer",
                task_ref="PLAN-1#task-9",
                status="blocked",
            )
        ),
    )
    row = merged.rows[0]
    assert row.status == "blocked"
    assert row.blocked_reason == ""
    assert row.liveness == "not_applicable"
    gaps = _probe_gaps(merged)
    assert len(gaps) == 1
    assert gaps[0].kind == "missing"
    assert gaps[0].message == "blocked without reason: PLAN-1#task-9"

    merged_agent_label = _merge(
        _snapshot(),
        _probe_texts(_probe_response(agent="developer", status="blocked")),
    )
    gaps_agent = _probe_gaps(merged_agent_label)
    assert [gap.message for gap in gaps_agent] == [
        "blocked without reason: developer"
    ]

    filled = _merge(
        _snapshot(
            rows=[
                _artifact_row(
                    task_ref="PLAN-1#task-9",
                    status="blocked",
                    blocked_reason="waiting for review",
                )
            ]
        ),
        _probe_texts(
            _probe_response(task_ref="PLAN-1#task-9", status="blocked")
        ),
    )
    assert filled.rows[0].blocked_reason == "waiting for review"
    assert _probe_gaps(filled) == []


def test_merge_overlong_field_invalid_gap_no_truncation_no_deviation():
    snapshot = _snapshot(
        rows=[_artifact_row(task_ref="PLAN-1#task-7", result="artifact result")]
    )
    limit = status_probe.PROBE_TEXT_LIMITS["result"]
    overlong = "r" * (limit + 1)
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(task_ref="PLAN-1#task-7", result=overlong)
        ),
    )
    assert len(merged.rows) == 1
    assert merged.rows[0].result == "artifact result"
    assert merged.sources[-1] == ("probe", "unavailable")
    gaps = _probe_gaps(merged)
    assert [gap.kind for gap in gaps] == ["invalid"]
    assert "maxLength" in gaps[0].message
    assert len(overlong) == limit + 1
    assert all(gap.kind != "deviation" for gap in gaps)


def test_merge_sanitization_drops_host_path_and_secret_only():
    merged_path = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(agent="browser", result="/etc/passwd", status="done")
        ),
    )
    row = merged_path.rows[0]
    assert row.status == "done"
    assert row.result == ""
    gaps = _probe_gaps(merged_path)
    assert len(gaps) == 1
    assert gaps[0].kind == "deviation"
    assert gaps[0].message == "result dropped: absolute host path"

    merged_secret = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(agent="browser", blocked_reason="token=abcdef123456")
        ),
    )
    assert merged_secret.rows[0].blocked_reason == ""
    secret_gaps = _probe_gaps(merged_secret)
    assert len(secret_gaps) == 1
    assert secret_gaps[0].kind == "deviation"
    assert secret_gaps[0].message == "blocked_reason dropped: secret pattern"

    clean = "x" * 400
    merged_clean = _merge(
        _snapshot(),
        _probe_texts(_probe_response(agent="browser", result=clean)),
    )
    assert merged_clean.rows[0].result == clean
    assert _probe_gaps(merged_clean) == []


@pytest.mark.parametrize("kind", ["timeout", "invalid", "unavailable"])
def test_merge_error_records_produce_gaps_without_rows(kind):
    merged = _merge(
        _snapshot(),
        _probe_texts(
            {
                "protocol": "status-response-v1",
                "request_id": "SQ-abc12345",
                "agent": "browser",
                "error": kind,
            }
        ),
    )
    assert merged.rows == ()
    assert merged.sources[-1] == ("probe", "unavailable")
    gaps = _probe_gaps(merged)
    assert len(gaps) == 1
    assert gaps[0].kind == kind
    assert gaps[0].message == "probe {} for browser".format(kind)


def test_merge_mixed_valid_and_error_records_keep_artifact_rows():
    existing_gap = SourceGap("ledger", "missing ledger", "missing")
    snapshot = _snapshot(
        rows=[_artifact_row(agent="alpha", task_ref="PLAN-1#task-1")],
        gaps=[existing_gap],
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                agent="alpha",
                task_ref="PLAN-1#task-1",
                status="running",
            ),
            {
                "protocol": "status-response-v1",
                "request_id": "SQ-abc12345",
                "agent": "beta",
                "error": "timeout",
            },
            "{broken",
        ),
    )
    assert [row.agent for row in merged.rows] == ["alpha"]
    assert merged.rows[0].status == "running"
    assert merged.sources[-1] == ("probe", "ok")
    assert merged.gaps[0] == existing_gap
    kinds = sorted(gap.kind for gap in _probe_gaps(merged))
    assert kinds == ["invalid", "timeout"]


@pytest.mark.parametrize(
    "probe_state,expected_state,expected_gap",
    [
        ("empty", "empty", None),
        (
            "unavailable",
            "unavailable",
            "live probe unavailable: no probe tool declared; artefact-only view",
        ),
        (None, "unavailable", "no probe response records"),
    ],
)
def test_merge_probe_state_without_responses(
    probe_state, expected_state, expected_gap
):
    snapshot = _snapshot()
    merged = _merge(snapshot, [], probe_state=probe_state)
    assert merged.sources[-1] == ("probe", expected_state)
    gaps = _probe_gaps(merged)
    if expected_gap is None:
        assert gaps == []
    else:
        assert len(gaps) == 1
        assert gaps[0].kind == "unavailable"
        assert gaps[0].message == expected_gap


def test_merge_unknown_probe_state_behaves_like_none():
    merged = _merge(_snapshot(), [], probe_state="bogus")
    assert merged.sources[-1] == ("probe", "unavailable")
    gaps = _probe_gaps(merged)
    assert [gap.message for gap in gaps] == ["no probe response records"]


def test_merge_unavailable_state_does_not_duplicate_existing_probe_gap():
    merged = _merge(_snapshot(), ["{broken"], probe_state="unavailable")
    gaps = _probe_gaps(merged)
    assert [gap.kind for gap in gaps] == ["invalid"]
    assert all("no probe tool declared" not in gap.message for gap in gaps)


def test_merge_unparseable_only_is_unavailable_with_invalid_gap():
    merged = _merge(_snapshot(), ["not json"])
    assert merged.sources[-1] == ("probe", "unavailable")
    gaps = _probe_gaps(merged)
    assert [gap.kind for gap in gaps] == ["invalid"]
    assert gaps[0].message == "invalid probe response: unparsable json"


def test_merge_liveness_recompute_and_thresholds_f7(monkeypatch):
    snapshot = _snapshot(
        rows=[
            _artifact_row(
                agent="alpha",
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:48:00+00:00",
                liveness="suspect_stalled",
            ),
            _artifact_row(
                agent="beta",
                task_ref="PLAN-1#task-2",
                last_activity="2026-12-30T11:40:00+00:00",
                liveness="suspect_stalled",
            ),
        ]
    )
    calls = []

    def fake_resolve(plan_ref="", **kwargs):
        calls.append((plan_ref, kwargs))
        return 1, 2

    monkeypatch.setattr(status_view, "resolve_liveness_thresholds", fake_resolve)
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                agent="alpha",
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:59:00+00:00",
            ),
            _probe_response(
                agent="beta",
                task_ref="PLAN-1#task-2",
                last_activity="2026-12-30T11:59:00+00:00",
            ),
        ),
    )
    assert calls, "merge must resolve thresholds via status_view"
    assert calls[0][0] == ""
    assert calls[0][1]["project_root"] == REPO_ROOT
    by_agent = {row.agent: row for row in merged.rows}
    assert by_agent["alpha"].liveness == "alive"
    assert by_agent["beta"].liveness == "alive"


def test_merge_liveness_uses_plan_class_and_stall_override(tmp_path):
    plan = tmp_path / "docs" / "plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text("---\nklasse: M\n---\n", encoding="utf-8")
    snapshot = _snapshot(
        rows=[
            _artifact_row(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:35:00+00:00",
                liveness="suspect_stalled",
            )
        ],
        plan_ref="docs/plan.md",
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:35:00+00:00",
            )
        ),
        project_root=tmp_path,
    )
    assert merged.rows[0].liveness == "suspect_stalled"

    override_snapshot = _snapshot(
        rows=[
            _artifact_row(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:48:00+00:00",
                liveness="suspect_stalled",
            )
        ]
    )
    config = {"agent_status": {"liveness": {"stall_after_minutes": 30}}}
    overridden = _merge(
        override_snapshot,
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:48:00+00:00",
            )
        ),
        config=config,
    )
    assert overridden.rows[0].liveness == "alive"


def test_merge_terminal_evidence_only_from_artifact_not_probe():
    snapshot = _snapshot(
        rows=[
            _artifact_row(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:58:00+00:00",
                liveness="dead",
            )
        ]
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-1",
                status="running",
                last_activity="2026-12-30T11:59:30+00:00",
            )
        ),
    )
    row = merged.rows[0]
    assert row.status == "running"
    assert row.liveness == "dead"

    reversed_snapshot = _snapshot(
        rows=[
            _artifact_row(
                task_ref="PLAN-1#task-1",
                last_activity="2026-12-30T11:59:00+00:00",
                liveness="alive",
            )
        ]
    )
    old_activity = _merge(
        reversed_snapshot,
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-1",
                status="running",
                last_activity="2026-12-30T11:00:00+00:00",
            )
        ),
    )
    assert old_activity.rows[0].liveness == "dead"


def test_merge_duplicate_response_first_wins():
    merged = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(agent="developer", status="running"),
            _probe_response(agent="developer", status="done", result="ignored"),
        ),
    )
    assert len(merged.rows) == 1
    assert merged.rows[0].status == "running"
    assert merged.rows[0].result == ""
    gaps = _probe_gaps(merged)
    assert len(gaps) == 1
    assert gaps[0].kind == "deviation"
    assert gaps[0].message == "duplicate probe response ignored"


def test_merge_identity_matching_by_task_ref_then_unique_agent():
    snapshot = _snapshot(
        rows=[
            _artifact_row(agent="developer", task_ref="PLAN-1#task-7"),
            _artifact_row(agent="tester", task_ref=""),
            _artifact_row(agent="dup", task_ref="PLAN-1#task-1"),
            _artifact_row(agent="dup", task_ref="PLAN-1#task-2"),
        ]
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                agent="renamed",
                task_ref="PLAN-1#task-7",
                status="done",
            ),
            _probe_response(
                agent="tester",
                task_ref="PLAN-1#task-9",
                status="done",
            ),
            _probe_response(agent="dup", status="done"),
        ),
    )
    assert len(merged.rows) == 5
    by_ref = {row.task_ref: row for row in merged.rows}
    assert by_ref["PLAN-1#task-7"].agent == "renamed"
    assert by_ref["PLAN-1#task-9"].agent == "tester"
    new_dup = [row for row in merged.rows if row.agent == "dup" and row.source == "probe"]
    assert len(new_dup) == 1
    assert new_dup[0].status == "done"
    agent_gap = [
        gap
        for gap in _probe_gaps(merged)
        if gap.message.startswith("agent differs from checkpoint")
    ]
    assert len(agent_gap) == 1


def test_merge_new_rows_deterministic_order_and_existing_gaps_first():
    existing_gap = SourceGap("checkpoint", "existing", "missing")
    snapshot = _snapshot(
        rows=[
            _artifact_row(agent="zzz", task_ref="PLAN-1#task-1"),
            _artifact_row(agent="aaa", task_ref="PLAN-1#task-2"),
        ],
        gaps=[existing_gap],
    )
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(agent="new-b", task_ref="PLAN-1#task-9"),
            _probe_response(
                agent="new-a",
                task_ref="PLAN-1#task-8",
                status="running",
            ),
            _probe_response(agent="new-a", task_ref="PLAN-1#task-7"),
        ),
    )
    assert [row.agent for row in merged.rows] == ["zzz", "aaa", "new-a", "new-a", "new-b"]
    assert [row.task_ref for row in merged.rows[2:]] == [
        "PLAN-1#task-7",
        "PLAN-1#task-8",
        "PLAN-1#task-9",
    ]
    assert merged.gaps[0] == existing_gap
    assert list(merged.gaps[: len(snapshot.gaps)]) == list(snapshot.gaps)


def test_render_merged_status_all_formats_and_fallbacks():
    snapshot = _snapshot(rows=[_artifact_row(task_ref="PLAN-1#task-7")])
    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                task_ref="PLAN-1#task-7",
                status="done",
                blocked_reason="",
                result="all green",
            )
        ),
    )
    table = status_probe.render_merged_status(merged, format="table", detail="normal")
    assert "- Scope: current" in table
    assert "- Session: session-1" in table
    assert "- generated_at: 2026-12-30T12:00:00+00:00" in table
    assert "| Agent | Task | Status | Liveness | Last activity | Result |" in table
    assert "## Sources" in table
    assert "- probe: ok" in table
    assert "## Gaps" in table

    summary = status_probe.render_merged_status(
        merged, format="table", detail="summary"
    )
    assert "| all green" not in summary
    assert "| — |" in summary

    listed = status_probe.render_merged_status(merged, format="list", detail="normal")
    assert "Agent: developer" in listed
    assert "Status: done" in listed
    assert "Result: all green" in listed

    compact = status_probe.render_merged_status(
        merged, format="compact", detail="normal"
    )
    assert "Scope: current | Session: session-1 | generated_at:" in compact
    assert "developer [done|not_applicable]" in compact
    assert "Sources: checkpoint=ok" in compact
    assert "probe=ok" in compact

    payload = json.loads(
        status_probe.render_merged_status(merged, format="json", detail="full")
    )
    assert set(payload) == {
        "generated_at",
        "scope",
        "session_id",
        "plan_ref",
        "next_task",
        "tasks",
        "steps",
        "rows",
        "sources",
        "gaps",
    }
    assert payload["sources"]["probe"] == "ok"
    assert payload["rows"][0]["status"] == "done"
    assert "host" not in json.dumps(payload)

    fallback = status_probe.render_merged_status(
        merged, format="unknown", detail="unknown"
    )
    assert fallback == status_probe.render_merged_status(
        merged, format="table", detail="normal"
    )
    assert status_probe.render_merged_status(None) == ""
    empty = _snapshot(sources=())
    empty_text = status_probe.render_merged_status(empty, format="compact")
    assert "Sources: none" in empty_text
    assert "Gaps: none" in empty_text


def test_render_and_merge_never_emit_host_paths_except_plan_ref():
    merged = _merge(
        _snapshot(plan_ref="docs/plans/x.md"),
        _probe_texts(
            _probe_response(agent="browser", result="/home/alice/secret.txt")
        ),
    )
    rendered = status_probe.render_merged_status(merged, format="json")
    payload = json.loads(rendered)
    assert payload["plan_ref"] == "docs/plans/x.md"
    assert "/home/alice/secret.txt" not in rendered
    assert "/home/" not in rendered


# --- task-9 guards ----------------------------------------------------------

_STATUS_PROBE_MODULES = sorted(
    (REPO_ROOT / "scripts" / "lib").glob("status_probe*.py")
)


def test_status_probe_modules_import_status_view_one_way_and_under_600_lines():
    assert len(_STATUS_PROBE_MODULES) >= 1
    for path in _STATUS_PROBE_MODULES:
        source = path.read_text(encoding="utf-8")
        assert len(source.splitlines()) < 600, path.name
        tree = ast.parse(source)
        modules = [module for _lineno, module in _imported_modules(tree)]
        assert any(
            module.endswith("status_view")
            or (module in (".", "") and "status_view" in source)
            for module in modules
        ), (path.name, modules)
        for view_path in sorted((REPO_ROOT / "scripts" / "lib").glob("status_view*.py")):
            assert "status_probe" not in view_path.read_text(encoding="utf-8")


def test_status_probe_modules_no_forbidden_imports_calls_or_tokens():
    for path in _STATUS_PROBE_MODULES:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for lineno, module in _imported_modules(tree):
            root = module.lstrip(".").split(".")[0]
            assert root not in _FORBIDDEN_PROBE_IMPORT_ROOTS, (path.name, lineno, module)
            assert module not in ("io", ".io", "lib.io"), (path.name, lineno, module)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                assert func.id not in _FORBIDDEN_PROBE_BUILTIN_CALLS, (
                    path.name,
                    node.lineno,
                    func.id,
                )
            elif isinstance(func, ast.Attribute):
                assert func.attr not in _FORBIDDEN_PROBE_ATTR_CALLS, (
                    path.name,
                    node.lineno,
                    func.attr,
                )
        for token in (
            "collect_status",
            "_PLAN_CLASS_RE",
            "write_atomic",
            "subprocess",
            "SendMessage",
            "TaskStop",
            "send_input",
            "close_agent",
            "wait_agent",
            "provider ==",
        ):
            assert token not in source, (path.name, token)
        if "def merge_probe_results" in source:
            assert "resolve_liveness_thresholds" in source, path.name


def test_status_probe_modules_have_no_provider_names():
    providers = yaml.safe_load(
        (REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
    for path in _STATUS_PROBE_MODULES:
        source = path.read_text(encoding="utf-8")
        for provider_name in providers:
            assert provider_name not in source, (path.name, provider_name)

# --- review-fix regression pins ---------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-30T12:00:00Z",
        "2026-12-30T12:00:00z",
        "2026-12-30T12:00:00.5Z",
        "2026-12-30T12:00:00.123+02:00",
        "2026-12-30T12:00:00.123456Z",
        "2026-12-30t12:00:00.5z",
    ],
)
def test_validate_probe_response_accepts_fractional_aware_timestamps(value):
    response = _valid_response(last_activity=value)
    assert status_probe.validate_probe_response(response) is None


def test_invalid_probe_untrusted_keys_do_not_leak_to_gaps_or_render():
    unknown_path = _valid_response()
    unknown_path["/home/alice/secret"] = "x"
    unknown_drive = _valid_response()
    unknown_drive["C:\\Users\\alice\\secret"] = "x"
    bad_progress = _valid_response(
        progress={"done": 1, "total": 2, "token=SECRETVAL": "x"}
    )
    texts = [
        json.dumps(unknown_path),
        json.dumps(unknown_drive),
        json.dumps(bad_progress),
    ]
    for document in (unknown_path, unknown_drive, bad_progress):
        reason = status_probe.validate_probe_response(document)
        assert reason
        for forbidden in ("/home/", "C:\\", "SECRETVAL", "token="):
            assert forbidden not in reason

    query = _valid_query(fields=["/home/alice/secret"])
    query_reason = status_probe.validate_probe_query(query)
    assert query_reason
    for forbidden in ("/home/", "C:\\", "SECRETVAL", "token="):
        assert forbidden not in query_reason

    merged = _merge(_snapshot(), texts)
    gaps = _probe_gaps(merged)
    assert len(gaps) == 3
    assert all(gap.kind == "invalid" for gap in gaps)
    forbidden = ("/home/", "C:\\", "SECRETVAL", "token=")
    for gap in merged.gaps:
        for token in forbidden:
            assert token not in gap.message, (token, gap.message)
    for fmt in ("table", "list", "compact", "json"):
        for detail in ("summary", "normal", "full"):
            rendered = status_probe.render_merged_status(
                merged, format=fmt, detail=detail
            )
            for token in forbidden:
                assert token not in rendered, (fmt, detail, token, rendered)


def test_sanitizer_blocks_paths_after_equals_and_auth_basic_in_merge_and_render():
    merged = _merge(
        _snapshot(),
        _probe_texts(
            _probe_response(
                agent="path=/home/alice/agent",
                task="a=/etc/passwd",
                result="Authorization: Basic SECRET",
                blocked_reason="see=/home/alice/blocked",
            )
        ),
    )
    forbidden = (
        "/home/alice",
        "/etc/passwd",
        "SECRET",
        "path=",
        "Authorization",
        "see=",
    )
    for row in merged.rows:
        row_text = json.dumps(row.to_dict())
        for token in forbidden:
            assert token not in row_text, (token, row_text)
    for gap in merged.gaps:
        for token in forbidden:
            assert token not in gap.message, (token, gap.message)
    for fmt in ("table", "list", "compact", "json"):
        for detail in ("summary", "normal", "full"):
            rendered = status_probe.render_merged_status(
                merged, format=fmt, detail=detail
            )
            for token in forbidden:
                assert token not in rendered, (fmt, detail, token, rendered)


def test_error_branch_agent_path_after_equals_does_not_leak_gap():
    record = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc12345",
        "agent": "path=/home/alice/a",
        "error": "timeout",
    }
    merged = _merge(_snapshot(), _probe_texts(record))
    gaps = _probe_gaps(merged)
    assert any(gap.message == "probe timeout for unknown" for gap in gaps)
    for gap in merged.gaps:
        assert "/home/alice" not in gap.message
        assert "path=" not in gap.message
    for fmt in ("table", "list", "compact", "json"):
        rendered = status_probe.render_merged_status(merged, format=fmt)
        assert "/home/alice" not in rendered


def test_merge_gap_labels_redact_artifact_paths_and_secrets():
    path_snapshot = _snapshot(
        rows=[
            _artifact_row(
                agent="developer",
                task_ref="/home/alice/ref",
                task="old task",
                status="",
            )
        ]
    )
    merged = _merge(
        path_snapshot,
        _probe_texts(
            _probe_response(
                agent="developer",
                task_ref="",
                task="new task",
                status="unknown",
            )
        ),
    )
    assert any("<path>" in gap.message for gap in _probe_gaps(merged))
    for gap in merged.gaps:
        assert "/home/alice" not in gap.message

    secret_snapshot = _snapshot(
        rows=[
            _artifact_row(
                agent="developer",
                task_ref="Authorization: Basic SECRET",
                task="old task",
            )
        ]
    )
    merged_secret = _merge(
        secret_snapshot,
        _probe_texts(
            _probe_response(agent="developer", task_ref="", task="new task")
        ),
    )
    for gap in merged_secret.gaps:
        assert "SECRET" not in gap.message
        assert "Authorization" not in gap.message

    blocked_snapshot = _snapshot(
        rows=[
            _artifact_row(
                agent="developer",
                task_ref="/home/alice/blocked",
                status="running",
            )
        ]
    )
    merged_blocked = _merge(
        blocked_snapshot,
        _probe_texts(
            _probe_response(
                agent="developer",
                task_ref="",
                status="blocked",
                blocked_reason="",
            )
        ),
    )
    blocked_gaps = [
        gap
        for gap in _probe_gaps(merged_blocked)
        if gap.message.startswith("blocked without reason:")
    ]
    assert len(blocked_gaps) == 1
    assert "/home/alice" not in blocked_gaps[0].message
    assert "<path>" in blocked_gaps[0].message


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("2026-12-30T12:00:00.5Z", "2026-12-30T12:00:00.500000+00:00"),
        ("2026-12-30t12:00:00.5z", "2026-12-30T12:00:00.500000+00:00"),
        ("2026-12-30T12:00:00.123+02:00", "2026-12-30T12:00:00.123000+02:00"),
        ("2026-12-30T12:00:00Z", "2026-12-30T12:00:00+00:00"),
        ("not a timestamp", "not a timestamp"),
    ],
)
def test_normalize_iso_text_fractional_and_lowercase(raw, expected):
    assert status_view_sources._normalize_iso_text(raw) == expected


def test_parse_time_accepts_fractional_and_lowercase_artifact_timestamps():
    assert status_view._parse_time("2026-12-30T12:00:00.5Z") == datetime(
        2026, 12, 30, 12, 0, 0, 500000, tzinfo=timezone.utc
    )
    assert status_view._parse_time("2026-12-30t12:00:00.5z") == datetime(
        2026, 12, 30, 12, 0, 0, 500000, tzinfo=timezone.utc
    )


def test_status_snapshot_terminal_evidence_is_artifact_only_metadata():
    base = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        rows=(_artifact_row(),),
        gaps=(),
    )
    with_evidence = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        rows=(_artifact_row(),),
        gaps=(),
        _terminal_evidence=(("PLAN-1#task-1", "developer"),),
    )
    assert base == with_evidence
    assert "_terminal_evidence" not in base.to_dict()
    assert "_terminal_evidence" not in repr(with_evidence)


def test_merge_terminal_evidence_survives_old_artifact_activity(tmp_path):
    from lib.checkpoint import Checkpoint
    from lib.status_view import collect_status

    now = _TASK9_NOW
    old_cp = (now - timedelta(minutes=40)).timestamp()
    checkpoint = Checkpoint(
        task_id="task-1",
        agent="developer",
        task_description="Task task-1",
        status="running",
        timestamp=old_cp,
        plan_id="PLAN-1",
        task_ref="PLAN-1#task-1",
    )
    ckpt_dir = tmp_path / ".meta-viz" / "checkpoints"
    ckpt_dir.mkdir(parents=True)
    (ckpt_dir / "s1.json").write_text(
        json.dumps(
            {
                "session_id": "s1",
                "checkpoints": [checkpoint.to_dict()],
                "updated_at": old_cp,
                "created_at": old_cp,
            }
        ),
        encoding="utf-8",
    )
    events = [
        {
            "ts": (now - timedelta(minutes=30)).isoformat(),
            "event": "agent_end",
            "agent": "developer",
            "status": "error",
        }
    ]
    viz_dir = tmp_path / ".meta-viz"
    (viz_dir / "events-s1.jsonl").write_text(
        "\n".join(json.dumps(event) for event in events) + "\n",
        encoding="utf-8",
    )
    snapshot = collect_status(tmp_path, session_id="s1", now=now)
    assert len(snapshot.rows) == 1
    artifact_row = snapshot.rows[0]
    assert artifact_row.liveness == "dead"
    assert artifact_row.last_activity == "2026-12-30T11:30:00+00:00"
    assert ("PLAN-1#task-1", "developer") in snapshot._terminal_evidence

    merged = _merge(
        snapshot,
        _probe_texts(
            _probe_response(
                agent="developer",
                task_ref="PLAN-1#task-1",
                status="running",
                last_activity="2026-12-30T11:59:30+00:00",
            )
        ),
        project_root=tmp_path,
    )
    assert merged.rows[0].status == "running"
    assert merged.rows[0].liveness == "dead"


@pytest.mark.parametrize("fmt", ["table", "list", "compact", "json"])
@pytest.mark.parametrize("detail", ["summary", "normal", "full"])
def test_merged_render_parity_with_status_view_without_probe_extras(fmt, detail):
    gap = SourceGap("checkpoint", "sample gap", "deviation")
    rows = [
        AgentStatusRow(
            agent="alpha",
            role="",
            task="First task",
            task_ref="PLAN-1#task-1",
            status="running",
            liveness="alive",
            blocked_reason="",
            started_at="2026-12-30T11:00:00+00:00",
            last_activity="2026-12-30T11:58:00+00:00",
            result="in progress",
            source="checkpoint",
        ),
        AgentStatusRow(
            agent="beta",
            role="",
            task="Second task",
            task_ref="PLAN-1#task-2",
            status="blocked",
            liveness="not_applicable",
            blocked_reason="waiting for review",
            started_at=None,
            last_activity="2026-12-30T11:45:00+00:00",
            result="",
            source="progress",
        ),
    ]
    sources = (("checkpoint", "ok"), ("progress", "ok"), ("ledger", "empty"))
    snapshot = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id="session-1",
        plan_ref="docs/plans/x.md",
        next_task="task-2",
        tasks_done=1,
        tasks_total=2,
        steps_done=2,
        steps_total=5,
        rows=tuple(rows),
        sources=sources,
        gaps=(gap,),
    )
    merged = status_probe.MergedStatusSnapshot(
        generated_at=snapshot.generated_at,
        scope=snapshot.scope,
        session_id=snapshot.session_id,
        plan_ref=snapshot.plan_ref,
        next_task=snapshot.next_task,
        tasks_done=snapshot.tasks_done,
        tasks_total=snapshot.tasks_total,
        steps_done=snapshot.steps_done,
        steps_total=snapshot.steps_total,
        rows=tuple(
            status_probe.ProbeStatusRow(
                agent=row.agent,
                role=row.role,
                task=row.task,
                task_ref=row.task_ref,
                status=row.status,
                liveness=row.liveness,
                blocked_reason=row.blocked_reason,
                started_at=row.started_at,
                last_activity=row.last_activity,
                result=row.result,
                source=row.source,
            )
            for row in rows
        ),
        sources=sources,
        gaps=(gap,),
    )
    assert status_probe.render_merged_status(
        merged, format=fmt, detail=detail
    ) == status_view.render_status(snapshot, format=fmt, detail=detail)
