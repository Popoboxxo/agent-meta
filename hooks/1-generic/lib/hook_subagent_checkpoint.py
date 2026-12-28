#!/usr/bin/env python3
"""Auto-write orchestration checkpoints on subagent dispatch/hand-back (#1743).

Called by ``hooks/1-generic/subagent-checkpoint.sh``. The hook runs on
``PostToolUse`` for dispatch tools (Agent/Task/subagent) and on
``SubagentStop`` (extra event). It records a checkpoint through the existing
``scripts/lib/checkpoint_record.record_checkpoint`` writer so the resume path
(``--rehydrate`` / ``CheckpointStore``) sees real entries without the
orchestrator prompt spending tokens or having shell access.

Contract
--------
* ``main(argv, stdin)``: ``argv = [<project-root>]``, payload JSON on stdin.
  Returns 0 always from the CLI wrapper (the shell hook also fails open).
* ``PostToolUse`` on a dispatch tool -> one ``in_progress`` entry.
* ``SubagentStop`` -> one ``completed`` (or ``failed`` when the report says so)
  entry with a truncated report summary.
* Both events share the same ``task_id`` when the SubagentStop can consume the
  pending dispatch mapping written by PostToolUse (FIFO per session). When no
  mapping exists, the task id falls back to a deterministic id derived from the
  available payload fields.
* Mapping is best-effort state under ``<project-root>/.meta-viz/progress/``; it
  is never a correctness source of truth and never blocks/raises.
* Stdlib only (plus ``scripts/lib`` imports resolved from the project root).
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DISPATCH_TOOLS = {"agent", "task", "subagent"}
MAPPING_REL = Path(".meta-viz") / "progress" / "dispatch-map.json"
MAPPING_LIMIT = 200  # max pending entries per session (bounds growth)
DESC_LIMIT = 200
SUMMARY_LIMIT = 500
TASK_ID_LIMIT = 120

_STATUS_RE = re.compile(
    r"STATUS[^A-Za-z0-9]{0,5}(done|partial|failed|blocked|escalate)",
    re.IGNORECASE,
)


def parse_payload(raw: str) -> Dict[str, Any]:
    """Return the payload as a dict; malformed/non-object -> {}."""
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        payload = {}
    return payload if isinstance(payload, dict) else {}


def _clean_text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    # collapse whitespace/control-ish newlines into single spaces for summaries
    text = " ".join(value.replace("\r", "\n").split())
    if len(text) > limit:
        return text[: max(0, limit - 3)].rstrip() + "..."
    return text


def _first_line(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    line = value.replace("\r", "\n").split("\n", 1)[0]
    return _clean_text(line, limit)


def _sanitize_id(value: Any, fallback: str) -> str:
    raw = value if isinstance(value, str) and value.strip() else fallback
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", raw).strip("._-")
    if not cleaned:
        cleaned = "dispatch"
    return cleaned[:TASK_ID_LIMIT]


def _session_id(payload: Dict[str, Any]) -> str:
    sid = payload.get("session_id")
    if isinstance(sid, str) and sid.strip():
        return _sanitize_id(sid, "unknown-session")
    return "unknown-session"


def _tool_name(payload: Dict[str, Any]) -> str:
    name = payload.get("tool_name")
    return name.strip().lower() if isinstance(name, str) else ""


def _tool_input(payload: Dict[str, Any]) -> Dict[str, Any]:
    value = payload.get("tool_input")
    return value if isinstance(value, dict) else {}


def _is_dispatch_posttooluse(payload: Dict[str, Any]) -> bool:
    if payload.get("hook_event_name") != "PostToolUse":
        return False
    return _tool_name(payload) in DISPATCH_TOOLS


def _is_subagent_stop(payload: Dict[str, Any]) -> bool:
    return payload.get("hook_event_name") == "SubagentStop"


def _dispatch_agent(payload: Dict[str, Any]) -> str:
    ti = _tool_input(payload)
    for key in ("subagent_type", "agent", "agent_type"):
        value = ti.get(key)
        if isinstance(value, str) and value.strip():
            return _clean_text(value.strip(), 80)
    # Some payloads may carry agent_type at top level.
    value = payload.get("agent_type")
    if isinstance(value, str) and value.strip():
        return _clean_text(value.strip(), 80)
    return "subagent"


def _dispatch_description(payload: Dict[str, Any]) -> str:
    ti = _tool_input(payload)
    desc = _first_line(ti.get("description"), DESC_LIMIT)
    if desc:
        return desc
    return _first_line(ti.get("prompt"), DESC_LIMIT)


def _dispatch_task_id(payload: Dict[str, Any]) -> str:
    tool_use_id = payload.get("tool_use_id")
    if isinstance(tool_use_id, str) and tool_use_id.strip():
        return "dispatch-" + _sanitize_id(tool_use_id, "unknown")
    # Fallback: deterministic-ish from available fields.
    base = "|".join(
        [
            _session_id(payload),
            _dispatch_agent(payload),
            _dispatch_description(payload),
            str(payload.get("tool_name") or ""),
        ]
    )
    return "dispatch-" + _sanitize_id(str(abs(hash(base))), "fallback")


def _mapping_path(project_root: Path) -> Path:
    return project_root / MAPPING_REL


def _load_mapping(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return {"sessions": {}}
    try:
        data = json.loads(raw)
    except ValueError:
        return {"sessions": {}}
    if not isinstance(data, dict):
        return {"sessions": {}}
    sessions = data.get("sessions")
    if not isinstance(sessions, dict):
        data["sessions"] = {}
    return data


def _write_mapping(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".dispatch-map-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fd = -1
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _push_mapping(project_root: Path, session_id: str, entry: Dict[str, Any]) -> None:
    path = _mapping_path(project_root)
    data = _load_mapping(path)
    sessions = data.setdefault("sessions", {})
    if not isinstance(sessions, dict):
        sessions = {}
        data["sessions"] = sessions
    bucket = sessions.setdefault(session_id, {})
    if not isinstance(bucket, dict):
        bucket = {}
        sessions[session_id] = bucket
    pending = bucket.setdefault("pending", [])
    if not isinstance(pending, list):
        pending = []
        bucket["pending"] = pending
    pending.append(entry)
    if len(pending) > MAPPING_LIMIT:
        del pending[: len(pending) - MAPPING_LIMIT]
    _write_mapping(path, data)


def _pop_mapping(project_root: Path, session_id: str, agent_type: str) -> Optional[Dict[str, Any]]:
    path = _mapping_path(project_root)
    data = _load_mapping(path)
    sessions = data.get("sessions")
    if not isinstance(sessions, dict):
        return None
    bucket = sessions.get(session_id)
    if not isinstance(bucket, dict):
        return None
    pending = bucket.get("pending")
    if not isinstance(pending, list) or not pending:
        return None
    # Prefer first entry matching agent_type (defensive for interleaving), else FIFO.
    idx = 0
    if agent_type:
        for i, item in enumerate(pending):
            if isinstance(item, dict) and str(item.get("agent") or "") == agent_type:
                idx = i
                break
    item = pending.pop(idx)
    if not pending:
        # keep bucket tidy but leave session key harmlessly; small file.
        bucket["pending"] = []
    _write_mapping(path, data)
    return item if isinstance(item, dict) else None


def _stop_status(last_message: Any) -> str:
    if not isinstance(last_message, str) or not last_message.strip():
        return "completed"
    m = _STATUS_RE.search(last_message)
    if not m:
        return "completed"
    value = m.group(1).lower()
    if value in ("failed", "blocked", "escalate"):
        return "failed"
    return "completed"


def _stop_summary(last_message: Any) -> str:
    if not isinstance(last_message, str):
        return ""
    # Prefer a STATUS-bearing tail but keep it short; fall back to tail of message.
    text = last_message.strip()
    if not text:
        return ""
    # Take the last meaningful chunk so STATUS/result is usually present.
    tail = text[-SUMMARY_LIMIT:]
    return _clean_text(tail, SUMMARY_LIMIT)


def _candidate_scripts_dirs(project_root: Path) -> List[Path]:
    """Return plausible locations of the agent-meta scripts/ dir."""
    candidates = [
        project_root / "scripts",
        project_root / ".agent-meta" / "scripts",
        project_root / "external" / "agent-meta" / "scripts",
    ]
    # The hook may run from a deployed location inside the project; also try to
    # resolve relative to this file (hooks/1-generic/lib -> repo root).
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "scripts" / "lib" / "checkpoint_record.py").is_file():
            candidates.append(parent / "scripts")
            break
    # Dedup while preserving order.
    seen = set()
    out = []
    for c in candidates:
        key = str(c)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def _resolve_scripts_dir(project_root: Path) -> Optional[Path]:
    for scripts_dir in _candidate_scripts_dirs(project_root):
        if (scripts_dir / "lib" / "checkpoint_record.py").is_file():
            return scripts_dir
    return None


def _load_record_checkpoint(project_root: Path):
    """Import record_checkpoint from the project's / agent-meta scripts/lib."""
    scripts_dir = _resolve_scripts_dir(project_root)
    if scripts_dir is None:
        raise ImportError("checkpoint_record not found")
    scripts_dir_str = str(scripts_dir)
    if scripts_dir_str not in sys.path:
        sys.path.insert(0, scripts_dir_str)
    from lib.checkpoint_record import record_checkpoint  # type: ignore

    return record_checkpoint, scripts_dir


def _load_project_config(project_root: Path, scripts_dir: Path) -> Optional[Dict[str, Any]]:
    """Load project config when available (best effort)."""
    try:
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        from lib.io import _load_yaml_or_json  # type: ignore
    except Exception:
        return None
    for rel in (".meta-config/project.yaml", ".meta-config/project.yml", ".meta-config/project.json"):
        p = project_root / rel
        if not p.is_file():
            continue
        try:
            config, _ = _load_yaml_or_json(p)
            return config if isinstance(config, dict) else None
        except Exception:
            return None
    return None


def handle_payload(project_root: Path, payload: Dict[str, Any]) -> Optional[str]:
    """Handle one hook payload. Returns a short action label or None."""
    if _is_dispatch_posttooluse(payload):
        session_id = _session_id(payload)
        task_id = _dispatch_task_id(payload)
        agent = _dispatch_agent(payload)
        description = _dispatch_description(payload)
        # Persist mapping first? No: better to write checkpoint even if mapping fails.
        try:
            _push_mapping(
                project_root,
                session_id,
                {
                    "task_id": task_id,
                    "agent": agent,
                    "description": description,
                    "ts": time.time(),
                },
            )
        except OSError:
            pass
        record_checkpoint, scripts_dir = _load_record_checkpoint(project_root)
        config = _load_project_config(project_root, scripts_dir)
        agent_meta_root = scripts_dir.parent
        code = record_checkpoint(
            project_root,
            config,
            None,
            session_id=session_id,
            task_id=task_id,
            agent=agent,
            status="in_progress",
            task_description=description,
            agent_meta_root=agent_meta_root,
        )
        return "posttooluse" if code == 0 else "posttooluse-error"

    if _is_subagent_stop(payload):
        session_id = _session_id(payload)
        agent_type = ""
        raw_agent = payload.get("agent_type")
        if isinstance(raw_agent, str):
            agent_type = _clean_text(raw_agent.strip(), 80)
        agent_id = payload.get("agent_id")
        mapped = None
        try:
            mapped = _pop_mapping(project_root, session_id, agent_type)
        except OSError:
            mapped = None
        task_id = None
        description = ""
        if isinstance(mapped, dict):
            mapped_task = mapped.get("task_id")
            if isinstance(mapped_task, str) and mapped_task.strip():
                task_id = _sanitize_id(mapped_task, "dispatch-unknown")
            mapped_desc = mapped.get("description")
            if isinstance(mapped_desc, str):
                description = _clean_text(mapped_desc, DESC_LIMIT)
            if not agent_type:
                mapped_agent = mapped.get("agent")
                if isinstance(mapped_agent, str) and mapped_agent.strip():
                    agent_type = _clean_text(mapped_agent.strip(), 80)
        if not task_id:
            if isinstance(agent_id, str) and agent_id.strip():
                task_id = "dispatch-" + _sanitize_id(agent_id, "unknown")
            else:
                task_id = "dispatch-" + _sanitize_id(session_id + "-stop", "unknown")
        agent = agent_type or "subagent"
        last_message = payload.get("last_assistant_message")
        status = _stop_status(last_message)
        summary = _stop_summary(last_message)
        record_checkpoint, scripts_dir = _load_record_checkpoint(project_root)
        config = _load_project_config(project_root, scripts_dir)
        agent_meta_root = scripts_dir.parent
        code = record_checkpoint(
            project_root,
            config,
            None,
            session_id=session_id,
            task_id=task_id,
            agent=agent,
            status=status,
            task_description=description,
            status_summary=summary,
            agent_meta_root=agent_meta_root,
        )
        return "subagentstop" if code == 0 else "subagentstop-error"

    return None


def main(argv: List[str], stdin: str) -> int:
    if not argv:
        return 1
    project_root = Path(argv[0])
    payload = parse_payload(stdin)
    try:
        handle_payload(project_root, payload)
    except Exception:
        # Never break the hook caller.
        return 1
    return 0


if __name__ == "__main__":
    try:
        _raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    except Exception:
        _raw = ""
    try:
        _rc = main(sys.argv[1:], _raw)
    except Exception:
        _rc = 1
    raise SystemExit(_rc)
