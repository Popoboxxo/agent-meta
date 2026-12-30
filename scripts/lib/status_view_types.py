"""Read-only artefact status view types, config and liveness (issue #1720).

Constants, frozen dataclasses, fail-soft config resolution, status vocabulary
normalisation, liveness classification and threshold resolution (IC-1/IC-2).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from .progress import STATUSES, STATUS_ALIASES


FORMATS = ("table", "list", "compact", "json")
CONFIG_FORMATS = ("table", "list", "compact")
DETAILS = ("summary", "normal", "full")
CADENCES = ("on_demand", "event", "interval")
LIVENESS_STATES = ("alive", "suspect_stalled", "dead", "unknown", "not_applicable")
SOURCES = ("checkpoint", "progress", "ledger", "handoff", "viz")
GAP_KINDS = ("missing", "unavailable", "deviation")

_PLAN_CLASS_RE = re.compile(
    r"(?im)^[ \t]*(?:klasse|class)[ \t]*:[ \t]*[\"']?[ \t]*([SMLX]+)\b"
)
_CLASS_THRESHOLDS = {
    "S": (10, 15),
    "M": (20, 30),
    "L": (60, 90),
    "XL": (60, 90),
}
_DEFAULT_THRESHOLDS = (10, 15)
_TERMINAL_STATUSES = ("pending", "blocked", "done", "failed")
_MIN_DT = datetime.min.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class SourceGap:
    source: str
    message: str
    kind: str = "missing"

    def to_dict(self) -> dict:
        return {"source": self.source, "message": self.message, "kind": self.kind}


@dataclass(frozen=True)
class AgentStatusRow:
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

    def to_dict(self) -> dict:
        return {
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


@dataclass(frozen=True)
class StatusSnapshot:
    generated_at: str
    scope: str = "current"
    session_id: Optional[str] = None
    plan_ref: str = ""
    next_task: str = ""
    tasks_done: int = 0
    tasks_total: int = 0
    steps_done: int = 0
    steps_total: int = 0
    rows: Tuple[AgentStatusRow, ...] = ()
    sources: Tuple[Tuple[str, str], ...] = ()
    gaps: Tuple[SourceGap, ...] = ()
    # Artifact-only, non-serialized metadata; excluded from repr/equality.
    _terminal_evidence: Tuple[Tuple[str, str], ...] = field(
        default=(), repr=False, compare=False
    )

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


@dataclass(frozen=True)
class AgentStatusConfig:
    enabled: bool = True
    cadence: str = "on_demand"
    interval_seconds: int = 60
    format: str = "table"
    detail: str = "normal"
    liveness_enabled: bool = True
    stall_after_minutes: Optional[int] = None
    findings: Tuple[str, ...] = ()


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _default_text(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    return str(value)


def _finding(key: str, problem: str, default: object) -> str:
    return "agent_status.{}: {}; using {}".format(
        key, problem, _default_text(default)
    )


def resolve_agent_status_config(config: object = None) -> AgentStatusConfig:
    """Fail-soft normalisation of the ``agent_status`` config block."""
    try:
        defaults = AgentStatusConfig()
        if config is None:
            return defaults
        if not isinstance(config, dict):
            return AgentStatusConfig(
                findings=("agent_status: expected mapping; using defaults",)
            )
        if "agent_status" not in config:
            return defaults
        block = config.get("agent_status")
        if not isinstance(block, dict):
            return AgentStatusConfig(
                findings=("agent_status: expected mapping; using defaults",)
            )
        findings: List[str] = []

        enabled = defaults.enabled
        raw = block.get("enabled", defaults.enabled)
        if isinstance(raw, bool):
            enabled = raw
        else:
            findings.append(
                _finding("enabled", "expected boolean", defaults.enabled)
            )

        cadence = defaults.cadence
        raw = block.get("cadence", defaults.cadence)
        if isinstance(raw, str) and raw in CADENCES:
            cadence = raw
        else:
            findings.append(
                _finding("cadence", "invalid value {}".format(_quoted(raw)),
                         defaults.cadence)
            )

        interval = defaults.interval_seconds
        raw = block.get("interval_seconds", defaults.interval_seconds)
        if _is_int(raw) and raw >= 0:
            interval = raw
        else:
            findings.append(
                _finding("interval_seconds", "expected integer >= 0",
                         defaults.interval_seconds)
            )

        fmt = defaults.format
        raw = block.get("format", defaults.format)
        if isinstance(raw, str) and raw in CONFIG_FORMATS:
            fmt = raw
        else:
            findings.append(
                _finding("format", "invalid value {}".format(_quoted(raw)),
                         defaults.format)
            )

        detail = defaults.detail
        raw = block.get("detail", defaults.detail)
        if isinstance(raw, str) and raw in DETAILS:
            detail = raw
        else:
            findings.append(
                _finding("detail", "invalid value {}".format(_quoted(raw)),
                         defaults.detail)
            )

        liveness_enabled = defaults.liveness_enabled
        stall: Optional[int] = defaults.stall_after_minutes
        if "liveness" in block:
            liveness = block.get("liveness")
            if not isinstance(liveness, dict):
                findings.append(
                    _finding("liveness", "expected mapping", "defaults")
                )
            else:
                raw = liveness.get("enabled", defaults.liveness_enabled)
                if isinstance(raw, bool):
                    liveness_enabled = raw
                else:
                    findings.append(
                        _finding("liveness.enabled", "expected boolean",
                                 defaults.liveness_enabled)
                    )
                raw = liveness.get("stall_after_minutes", None)
                if raw is None:
                    stall = None
                elif _is_int(raw) and raw > 0:
                    stall = raw
                else:
                    findings.append(
                        _finding("liveness.stall_after_minutes",
                                 "expected positive integer or null", None)
                    )
        return AgentStatusConfig(
            enabled=enabled,
            cadence=cadence,
            interval_seconds=interval,
            format=fmt,
            detail=detail,
            liveness_enabled=liveness_enabled,
            stall_after_minutes=stall,
            findings=tuple(findings),
        )
    except Exception:  # fail-soft by contract
        return AgentStatusConfig(
            findings=("agent_status: invalid config; using defaults",)
        )


def _quoted(value: object) -> str:
    if isinstance(value, str):
        return repr(value)
    return type(value).__name__


def normalize_agent_status(raw: object) -> Optional[str]:
    """Normalise to :data:`STATUSES`; unknown/empty values return ``None``."""
    if not isinstance(raw, str):
        return None
    value = raw.strip().lower().replace("-", "_")
    value = STATUS_ALIASES.get(value, value)
    return value if value in STATUSES else None


def _aware_dt(value: object) -> Optional[datetime]:
    if not isinstance(value, datetime):
        return None
    try:
        if value.tzinfo is None or value.utcoffset() is None:
            return None
        return value.astimezone(timezone.utc)
    except Exception:
        return None


def classify_liveness(
    status: Optional[str],
    last_activity: Optional[datetime],
    *,
    now: datetime,
    threshold_minutes: int,
    dead_after_minutes: Optional[int] = None,
    terminal_signaled: bool = False,
    liveness_enabled: bool = True,
) -> str:
    """Authoritative liveness evaluation order (spec IC-2, M-3)."""
    try:
        if liveness_enabled is False:
            return "not_applicable"
        normalized = normalize_agent_status(status)
        if normalized in _TERMINAL_STATUSES:
            return "not_applicable"
        if normalized is None:
            return "unknown"
        if terminal_signaled is True:
            return "dead"
        if not _is_int(threshold_minutes) or threshold_minutes <= 0:
            return "unknown"
        activity = _aware_dt(last_activity)
        current = _aware_dt(now)
        if activity is None or current is None:
            return "unknown"
        age_minutes = (current - activity).total_seconds() / 60.0
        if (
            _is_int(dead_after_minutes)
            and dead_after_minutes > 0
            and age_minutes > dead_after_minutes
        ):
            return "dead"
        if age_minutes > threshold_minutes:
            return "suspect_stalled"
        return "alive"
    except Exception:
        return "unknown"


def _class_token_from_text(text: object) -> Optional[str]:
    if not isinstance(text, str):
        return None
    match = _PLAN_CLASS_RE.search(text)
    if match is None:
        return None
    return match.group(1).strip().upper()


def _explicit_class_token(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    match = re.match(r"[\"']?[ \t]*([A-Za-z]+)\b", text)
    if match is not None:
        return match.group(1).upper()
    return text.upper()


def _plan_token_from_file(
    plan_ref: object, project_root: object
) -> Optional[str]:
    if not isinstance(plan_ref, str) or not plan_ref.strip():
        return None
    if project_root is None:
        return None
    try:
        root = Path(project_root).resolve()
        candidate = Path(plan_ref)
        if candidate.is_absolute():
            return None
        resolved = (root / candidate).resolve()
        resolved.relative_to(root)
        if not resolved.is_file():
            return None
        text = resolved.read_text(encoding="utf-8")
        return _class_token_from_text(text)
    except Exception:
        return None


def _stall_override(config: object) -> Optional[int]:
    try:
        if isinstance(config, AgentStatusConfig):
            value = config.stall_after_minutes
        elif isinstance(config, dict):
            block = config.get("agent_status")
            if isinstance(block, dict):
                liveness = block.get("liveness")
            else:
                liveness = config.get("liveness")
            if not isinstance(liveness, dict):
                return None
            value = liveness.get("stall_after_minutes")
        else:
            return None
        if _is_int(value) and value > 0:
            return value
        return None
    except Exception:
        return None


def resolve_liveness_thresholds(
    plan_ref: str = "",
    *,
    project_root: Optional[Path] = None,
    config: Optional[dict] = None,
    plan_text: Optional[str] = None,
    task_class_token: Optional[str] = None,
) -> Tuple[int, int]:
    """Resolve ``(threshold_minutes, dead_after_minutes)`` fail-soft (F7)."""
    try:
        class_key = _explicit_class_token(task_class_token)
        if class_key is None and plan_text is not None:
            class_key = _class_token_from_text(plan_text)
        if class_key is None:
            class_key = _plan_token_from_file(plan_ref, project_root)
        threshold, dead_after = _CLASS_THRESHOLDS.get(
            class_key or "", _DEFAULT_THRESHOLDS
        )
        override = _stall_override(config)
        if override is not None:
            threshold = override
        return threshold, dead_after
    except Exception:
        return _DEFAULT_THRESHOLDS

