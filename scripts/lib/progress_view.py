"""Read-only live-progress view for the checkpoint store (issue #1279).

The progress *event* store (:mod:`lib.progress`) has its own read side in
``sync.py --progress-report``. This module adds the second read side the
issue asks for: the :class:`~lib.checkpoint.CheckpointStore` session state
under ``progress.checkpoint-dir`` -- and, only when no session yields a valid
checkpoint, the human-readable ``progress.dir/current.md`` file as a verbatim
fallback.

Read-only by construction: nothing here writes, resumes, dispatches or parses
worker content. ``current.md`` is never parsed -- it is a human channel, shown
bounded and verbatim -- while the session JSON is read through the public
store API.
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import List, Optional

from .checkpoint import Checkpoint, CheckpointStore, iter_valid_checkpoints

# A Tier-B progress file is an append log capped at 200 KB; show only the
# newest tail (plus a small head so a Tier-A snapshot keeps its header).
_MAX_PROGRESS_FILE_BYTES = 8192
_PROGRESS_FILE_HEAD_BYTES = 2048


def _cell(value: object) -> str:
    """One markdown table cell: single line, escaped pipe, no code-span break."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    text = text.replace("|", "\\|").replace("`", "'")
    return text.strip() or "—"


def _display_path(project_root: Path, path: Path) -> str:
    """Show ``path`` relative to the project root when it is inside it."""
    try:
        return path.resolve().relative_to(Path(project_root).resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def _latest_per_task(checkpoints: List[Checkpoint]) -> List[Checkpoint]:
    """One checkpoint per task identity, keeping the newest by timestamp."""
    latest = {}
    for checkpoint in checkpoints:
        key = checkpoint.task_ref or checkpoint.task_id
        previous = latest.get(key)
        if previous is None or (checkpoint.timestamp or 0) >= (previous.timestamp or 0):
            latest[key] = checkpoint
    return list(latest.values())


def _session_rows(store: CheckpointStore, session_id: Optional[str]) -> list:
    """``(updated_at, session_id, latest, completed, total)`` rows, newest first."""
    sessions = [session_id] if session_id else store.list_sessions()
    rows = []
    for current in sessions:
        session = store.load_session(current)
        if not session:
            continue
        tasks = _latest_per_task(iter_valid_checkpoints(session.get("checkpoints")))
        if not tasks:
            continue
        latest = max(tasks, key=lambda cp: cp.timestamp or 0)
        completed = sum(1 for cp in tasks if cp.status == "completed")
        updated = session.get("updated_at")
        if isinstance(updated, bool) or not isinstance(updated, (int, float)):
            updated = latest.timestamp or 0
        try:
            updated_value = float(updated)
        except (TypeError, ValueError, OverflowError):
            updated_value = 0.0
        if not math.isfinite(updated_value):
            updated_value = 0.0
        rows.append((updated_value, current, latest, completed, len(tasks)))
    rows.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return rows


def _render_sessions(
    project_root: Path, store: CheckpointStore, rows: list,
) -> str:
    """The session overview table (one row per checkpoint session)."""
    lines = [
        "## Checkpoint sessions",
        "",
        (
            "Read-only view of the checkpoint store at `{}`; resume with "
            "`--rehydrate`."
        ).format(_display_path(project_root, store.checkpoint_dir)),
        "",
        "| Session | Updated | Agent | Task | Status | Done | Next step |",
        "|---------|---------|-------|------|--------|------|-----------|",
    ]
    for updated, session_id, latest, completed, total in rows:
        lines.append(
            "| `{sid}` | {updated} | `{agent}` | {task} | `{status}` | {done}/{total} | {next} |".format(
                sid=_cell(session_id),
                updated=_time_text(updated),
                agent=_cell(latest.agent),
                task=_cell(latest.task_description),
                status=_cell(latest.status),
                done=completed,
                total=total,
                next=_cell(latest.next_step),
            )
        )
    return "\n".join(lines)


def _time_text(timestamp: object) -> str:
    """Local ``YYYY-MM-DD HH:MM:SS`` for an epoch timestamp; corrupt -> ``—``."""
    if not timestamp:
        return "—"
    try:
        value = float(timestamp)
    except (TypeError, ValueError, OverflowError):
        return "—"
    if not math.isfinite(value):
        return "—"
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value))
    except (OverflowError, OSError, ValueError):
        return "—"


def _bounded(text: str) -> str:
    """Cap ``text`` to the byte budget, keeping head and newest tail."""
    encoded = text.encode("utf-8")
    if len(encoded) <= _MAX_PROGRESS_FILE_BYTES:
        return text
    head = encoded[:_PROGRESS_FILE_HEAD_BYTES].decode("utf-8", "ignore")
    tail = encoded[-(_MAX_PROGRESS_FILE_BYTES - _PROGRESS_FILE_HEAD_BYTES):].decode(
        "utf-8", "ignore"
    )
    return head + "\n… (truncated) …\n" + tail


def _render_progress_file(project_root: Path, store: CheckpointStore) -> str:
    """Verbatim, bounded fallback view of ``current.md`` (human channel)."""
    path = store.progress_dir / "current.md"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    if not text.strip():
        return ""
    return "\n".join([
        "## Progress file (`{}`)".format(_display_path(project_root, path)),
        "",
        (
            "Human-readable live channel (no code parses it); shown because no "
            "checkpoint session exists."
        ),
        "",
        _bounded(text).rstrip(),
    ])


def render_checkpoint_progress(
    project_root: Path,
    *,
    session_id: Optional[str] = None,
    config: Optional[dict] = None,
    agent_meta_root: Optional[Path] = None,
) -> str:
    """Render the checkpoint store state as read-only Markdown (or ``""``).

    With ``session_id`` only that session is shown, otherwise every session
    file under the resolved checkpoint directory, newest ``updated_at`` first.
    Per session the table shows the newest task plus the completed/total task
    counter (one entry per task identity). Without ``session_id`` and when no
    session file yields a valid checkpoint (missing, corrupt or empty), the
    human-readable ``current.md`` is shown verbatim as a fallback; an
    explicitly requested session never falls back to it. Never raises for a
    missing/corrupt store: the store loaders are fail-soft.
    """
    root = Path(project_root)
    store = CheckpointStore.from_config(root, config, agent_meta_root=agent_meta_root)
    rows = _session_rows(store, session_id)
    if rows:
        return _render_sessions(root, store, rows)
    if session_id:
        return ""  # an explicitly requested session has no checkpoints
    return _render_progress_file(root, store)
