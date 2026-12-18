"""Format helpers for the doctor detectors (IC-21, IC-22, Task 0d.2).

Pure stdlib helpers: a TOML subset parser (Q21), a JSON-schema subset
validator (Q22), the 120-character ``quoted`` clip, the version ordering used
for ``fixed-in`` and, since #1461, the single source of the skip-severity
summary and skip detail lines (text and JSON render from the same helpers).
No file writes, no provider knowledge.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

QUOTED_MAX = 120
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
_INT = re.compile(r"[+-]?\d[\d_]*")


def clip(text, limit: int = QUOTED_MAX) -> str:
    """Collapse control characters and cut *text* to at most *limit* chars."""
    flat = _CONTROL.sub(" ", str(text)).strip()
    if len(flat) <= limit:
        return flat
    if limit <= 3:  # no room for the ellipsis: hard-cut, never exceed the limit
        return flat[: max(limit, 0)]
    return flat[: limit - 3] + "..."


# ----------------------------------------------------------------- skip detail
# Issue #1461: a skipped check is exit-neutral (Q1) but must stay visible. The
# canonical record, its collector and both renderings live here so text and JSON
# cannot drift apart.
SKIP_SEVERITY_BUCKETS = ("ERROR", "WARNING", "INFO")
_SKIP_RANK = {name: rank for rank, name in enumerate(SKIP_SEVERITY_BUCKETS)}


@dataclass(frozen=True)
class SkippedCheck:
    """One skipped check (issue #1461, IC-A1).

    ``severity`` is a severity class: the registry declaration
    (``severity_source="registry"``) or the runtime value for synthetic checks.
    Information only -- no skip changes the exit code (Q1), hence no
    ``strict_fails``. ``provider`` is the first provider the skip was observed
    for; ``""`` is provider-independent.
    """

    issue_id: str
    reason: str            # predicate | fixed-in | detector-unavailable | registry-invalid
    severity: str          # ERROR | WARNING | INFO (severity class of the skip)
    severity_source: str   # "registry" (declared entry) | "runtime" (synthetic check)
    provider: str = ""     # best known provider; "" = provider-independent


def severity_class(value) -> str:
    """Normalise a declared severity to one of the three classes (else ``INFO``).

    Registry severities are validated to ``{ERROR, WARNING, INFO}``
    (``doctor_registry``); the fallback covers unvalidated test fixtures only.
    """
    declared = str(value or "").upper()
    return declared if declared in SKIP_SEVERITY_BUCKETS else "INFO"


# Runtime skips carry a synthesised class: the environment decided them, the
# registry entry names no severity for that situation (IC-A1).
RUNTIME_SKIP_SEVERITY = {"detector-unavailable": "INFO", "registry-invalid": "ERROR"}


def record_skip(detail: dict, issue_id: str, reason: str, *, entry=None,
                provider: str = "") -> None:
    """Canonical skip collector: first hit for ``(issue_id, reason)`` wins (IC-A1).

    Runtime reasons take their class from :data:`RUNTIME_SKIP_SEVERITY`; every
    other reason is a registry decision and takes the entry's declared severity.
    """
    runtime = RUNTIME_SKIP_SEVERITY.get(reason)
    severity = runtime or severity_class((entry or {}).get("severity"))
    detail.setdefault(
        (issue_id, reason),
        SkippedCheck(issue_id=issue_id, reason=reason, severity=severity,
                     severity_source="runtime" if runtime else "registry",
                     provider=provider))


def skipped_projection(skipped_detail) -> tuple:
    """``summary.skipped``: the ``(issue_id, reason)`` projection, sorted."""
    return tuple((s.issue_id, s.reason) for s in skipped_detail or ())


def skipped_detail_tuple(detail: dict) -> tuple:
    """Sorted ``SkippedCheck`` tuple; ``skipped`` is its ``(id, reason)`` projection."""
    return tuple(sorted(detail.values(), key=lambda s: (s.issue_id, s.reason)))


def skipped_severity_counts(skipped_detail) -> dict:
    """Count skips per severity class: exactly the three buckets (IC-A3).

    No fourth bucket: registry severities are validated and runtime classes are
    constants, so ``sum(counts) == len(skipped_detail)`` always holds.
    """
    items = tuple(skipped_detail or ())
    return {name: sum(1 for s in items if s.severity == name) for name in SKIP_SEVERITY_BUCKETS}


def skipped_detail_json(skipped_detail) -> list:
    """``summary.skipped_detail``: five fields per skip, no extra keys (IC-A3)."""
    return [{
        "issue_id": s.issue_id, "reason": s.reason, "severity": s.severity,
        "severity_source": s.severity_source, "provider": s.provider,
    } for s in skipped_detail or ()]


def skipped_summary_segment(total: int, by_severity) -> str:
    """``skipped <total> (ERROR a, WARNING b, INFO c)`` -- printed even at zero."""
    counts = by_severity or {}
    detail = ", ".join(
        "{} {}".format(name, int(counts.get(name, 0))) for name in SKIP_SEVERITY_BUCKETS)
    return "skipped {} ({})".format(int(total), detail)


def skip_detail_line(skip) -> str:
    """One skip line, severity padded to 7 like the finding lines (IC-A4)."""
    return "  skipped {:<7} {} ({})".format(skip.severity, skip.issue_id, skip.reason)


def skip_detail_lines(skipped_detail) -> list:
    """Skip detail lines: severity descending, then ``issue_id``, then ``reason``."""
    unknown = len(_SKIP_RANK)
    ordered = sorted(
        skipped_detail or (),
        key=lambda s: (_SKIP_RANK.get(s.severity, unknown), s.issue_id, s.reason))
    return [skip_detail_line(skip) for skip in ordered]


# ------------------------------------------------------------------ versions

def _prerelease_key(pre: str) -> tuple:
    """Tokenised prerelease: numeric tokens compare numerically (rc2 < rc10).

    Each token is ``(0, int)`` for a digit run and ``(1, str)`` for text, so the
    two kinds never compare against each other and numeric identifiers sort
    before alphanumeric ones (semver precedence).
    """
    return tuple(
        (0, int(token)) if token.isdigit() else (1, token)
        for token in re.split(r"(\d+)", pre) if token
    )


def version_key(version: str) -> tuple:
    """Orderable key: numeric parts, a release sorts after its prerelease."""
    text = str(version or "").strip().lstrip("v")
    core, _, pre = text.partition("-")
    nums = tuple(int(p) for p in re.findall(r"\d+", core))
    return nums, 0 if pre else 1, _prerelease_key(pre)


# ---------------------------------------------------------------- TOML subset

class TomlUnsupported(ValueError):
    """The text uses TOML syntax outside the supported subset."""


def _strip_comment(line: str) -> str:
    quote = ""
    for i, ch in enumerate(line):
        if quote:
            if ch == quote and line[i - 1] != "\\":
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i]
    return line


def _split_top(text: str, sep: str) -> list:
    parts, depth, quote, cur = [], 0, "", []
    escaped = False
    for ch in text:
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    parts.append("".join(cur))
    return parts


def _split_key(text: str) -> list:
    keys = []
    for part in _split_top(text.strip(), "."):
        part = part.strip()
        if _BARE_KEY.fullmatch(part):
            keys.append(part)
        elif len(part) >= 2 and part[0] == part[-1] and part[0] in "\"'":
            keys.append(part[1:-1])
        else:
            raise TomlUnsupported("unsupported key syntax")
    return keys


def _parse_value(text: str):
    text = text.strip()
    if text in ("true", "false"):
        return text == "true"
    if text.startswith(('"""', "'''")):
        raise TomlUnsupported("multi-line strings are unsupported")
    if text.startswith("{") and text.endswith("}"):
        table: dict = {}
        for item in [p for p in _split_top(text[1:-1], ",") if p.strip()]:
            key, sep, value = item.partition("=")
            if not sep:
                raise TomlUnsupported("expected key = value in inline table")
            keys = _split_key(key)
            _descend(table, keys[:-1])[keys[-1]] = _parse_value(value)
        return table
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        try:
            return json.loads(text)
        except ValueError as exc:
            raise TomlUnsupported("invalid string value") from exc
    if text.startswith("'") and text.endswith("'") and len(text) >= 2:
        return text[1:-1]
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        items = [p for p in _split_top(inner, ",") if p.strip()]
        return [_parse_value(p) for p in items]
    if _INT.fullmatch(text):
        return int(text.replace("_", ""))
    try:
        return float(text)
    except ValueError as exc:
        raise TomlUnsupported("unsupported value syntax") from exc


def _descend(root: dict, keys: list) -> dict:
    node = root
    for key in keys:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise TomlUnsupported("key redefined")
    return node


def _depth(text: str) -> int:
    depth, quote = 0, ""
    for ch in text:
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
    return depth


def parse_toml_subset(text: str) -> dict:
    """Parse tables, dotted keys, scalars, arrays and inline tables.

    Arrays of tables and multi-line strings are outside the subset.
    """
    root: dict = {}
    current = root
    lines = iter(text.splitlines())
    for raw in lines:
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("[["):
            raise TomlUnsupported("arrays of tables are unsupported")
        if line.startswith("["):
            current = _descend(root, _split_key(line[1:-1] if line.endswith("]") else ""))
            continue
        key, sep, value = line.partition("=")
        if not sep:
            raise TomlUnsupported("expected key = value")
        while _depth(value) > 0:   # multi-line array / inline table
            nxt = next(lines, None)
            if nxt is None:
                raise TomlUnsupported("unterminated value")
            value += " " + _strip_comment(nxt).strip()
        keys = _split_key(key)
        _descend(current, keys[:-1])[keys[-1]] = _parse_value(value)
    return root


def toml_loads_and_error() -> tuple:
    """Return ``(loads, decode_error)``: tomllib, else tomli, else the subset.

    The subset's :class:`TomlUnsupported` is a ``ValueError``; it may also
    reject valid TOML outside the subset (arrays of tables, multi-line
    strings) — acceptable on Python < 3.11 without tomli (#1154).
    """
    for name in ("tomllib", "tomli"):
        try:
            mod = __import__(name)
        except ImportError:
            continue
        return mod.loads, mod.TOMLDecodeError
    return parse_toml_subset, ValueError


def parse_toml(text: str) -> dict:
    """Parse via :func:`toml_loads_and_error` (tomllib -> tomli -> subset).

    Every path raises :class:`TomlUnsupported` with a fixed, content-free
    message (artifact text must never reach finding text).
    """
    loads, _decode_error = toml_loads_and_error()
    try:
        return loads(text)
    except TomlUnsupported:
        raise
    except ValueError as exc:  # tomllib/tomli TOMLDecodeError subclasses ValueError
        raise TomlUnsupported("invalid TOML") from exc


# ------------------------------------------------------------ JSON-schema subset

_TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "null": type(None),
}


def _type_ok(value, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, _TYPES.get(name, ()))


def validate_schema_subset(instance, schema: dict, path: str = "") -> list:
    """Validate type / required / properties / additionalProperties:false / enum."""
    errors: list = []
    where = path or "(root)"
    wanted = schema.get("type")
    if wanted is not None:
        names = wanted if isinstance(wanted, list) else [wanted]
        if not any(_type_ok(instance, n) for n in names):
            errors.append(f"{where}: unexpected type")
            return errors
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{where}: value not in enum")
    if isinstance(instance, dict):
        for name in schema.get("required") or []:
            if name not in instance:
                errors.append(f"{where}: missing required property {name}")
        props = schema.get("properties") or {}
        for name, sub in props.items():
            if name in instance and isinstance(sub, dict):
                errors.extend(validate_schema_subset(
                    instance[name], sub, f"{path}.{name}" if path else name))
        if schema.get("additionalProperties") is False:
            for name in sorted(set(instance) - set(props), key=str):
                errors.append(f"{where}: unexpected property {name}")
    return errors


def schema_from_capability_value(value) -> dict:
    """Derive the schema from a capability value (Interpretation, IC-21 / 0d.1 Nachzug 10).

    A list of field names (or a mapping keyed by field name) becomes
    ``properties`` + ``additionalProperties: false``.
    """
    if isinstance(value, dict):
        value = list(value)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError("capability value is not a list of field names")
    return {
        "type": "object",
        "properties": {name: {} for name in value},
        "additionalProperties": False,
    }


# ------------------------------------------------------------- report output
# Lives here (not in doctor.py) since #1593: the report serialisation is a
# format concern shared by text and JSON, and doctor.py is at its 600-line
# module budget.

#: Machine schema name of the doctor JSON report.
SCHEMA_VERSION = "doctor-findings-v1"


def report_to_dict(report) -> dict:
    """JSON-serialisable form of a ``DoctorReport`` (doctor-findings-v1).

    Fields: top-level ``findings`` and ``summary`` (``total``/``errors``/``warnings``/
    ``infos``, ``registry_version``, ``agent_meta_version``, ``mode``, ``schema``).
    Additive since #1461: ``skipped_detail`` + ``skipped_by_severity`` (exit-neutral).
    Additive since #1593: ``active_set_warnings``.
    """
    findings = [{
        "severity": f.severity.value, "check": f.check, "file": f.file,
        "message": f.message, "suggestion": f.suggestion, "issue_id": f.issue_id,
        "provider": f.provider, "verified_state": f.verified_state,
        "evidence": f.evidence, "fix_owner": f.fix_owner, "quoted": f.quoted,
        "ref_check": f.ref_check, "severity_registry": f.severity_registry,
        "severity_effective": f.severity.value,
    } for f in report.findings]
    count = lambda sev: sum(  # noqa: E731
        1 for f in report.findings if getattr(f.severity, "value", f.severity) == sev)
    return {
        "findings": findings,
        "summary": {
            "total": len(findings), "errors": count("ERROR"),
            "warnings": count("WARNING"), "infos": count("INFO"),
            "registry_version": report.registry_version,
            "agent_meta_version": report.agent_meta_version,
            "mode": report.mode,
            "schema": SCHEMA_VERSION,
            "skipped": [{"issue_id": i, "reason": r} for i, r in report.skipped],
            "skipped_detail": skipped_detail_json(report.skipped_detail),
            "skipped_by_severity": skipped_severity_counts(report.skipped_detail),
            # Additive (issue #1593): active-set warnings are no longer
            # discarded in the runner; they are exit-neutral like skips.
            "active_set_warnings": list(report.warnings),
            "severity": [{
                "issue_id": f["issue_id"], "provider": f["provider"], "file": f["file"],
                "severity_registry": f["severity_registry"],
                "severity_effective": f["severity_effective"],
            } for f in findings],
        },
    }


def print_doctor_json(report) -> int:
    """Print the deterministic JSON report; exit code 1 if an effective ERROR exists.

    The return value is deliberately **not** an exit source (ADR-3, #1461): the only
    caller discards it and ``_doctor_exit_code`` (strict-aware) decides.
    """
    data = report_to_dict(report)
    print(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    return 1 if data["summary"]["errors"] else 0
