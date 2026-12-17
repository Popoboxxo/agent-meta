#!/usr/bin/env python3
"""Best-effort tool-call event logger for the deployed viz-log hook.

Issue #1238c2: importable replacement for the former inline Python heredoc.
Issue #1267: the hook no longer writes the event log itself -- it delegates to
the shared append CLI (``scripts/viz-logger.py --append-event``) with an
explicit project root. Malformed payloads and logging failures remain
fail-open; an unvalidated payload root is ignored (it never selects the write
target on its own, issue #1594).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

# Project-root markers, matching scripts/viz-logger.py::_find_project_root.
_PROJECT_MARKERS = (".meta-config", ".meta-viz", "project.yaml")


def _resolved_dir(value) -> Path | None:
    """Return *value* as an absolute resolved directory, else ``None``."""
    if not isinstance(value, (str, os.PathLike)) or not value:
        return None
    try:
        candidate = Path(value)
        if not candidate.is_absolute():
            return None
        resolved = candidate.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return resolved if resolved.is_dir() else None


def _is_project_root(candidate: Path) -> bool:
    """Return whether *candidate* carries a project-root marker."""
    return any((candidate / marker).exists() for marker in _PROJECT_MARKERS)


def _checkout_anchor() -> Path | None:
    """Resolve the trusted anchor: AM_PROJECT_DIR, else a cwd walk-up."""
    env_root = _resolved_dir(os.environ.get("AM_PROJECT_DIR"))
    if env_root is not None:
        return env_root
    try:
        current = Path.cwd().resolve()
    except OSError:
        return None
    while True:
        if (current / ".meta-config").is_dir():
            return current
        parent = current.parent
        if parent == current:
            return None
        current = parent


def _project_root(data: dict) -> Path | None:
    """Resolve the project root: validated payload override, env anchor, cwd.

    The payload ``project_root`` is untrusted input (issue #1594): it is only
    honoured when it resolves to an existing project directory (with a project
    marker) and does not contradict the adapter-owned anchor. Otherwise the
    adapter root (``AM_PROJECT_DIR``) or the process cwd wins; ``None`` means
    no safe root and the caller skips logging.
    """
    explicit = _resolved_dir(data.get("project_root"))
    if explicit is not None and _is_project_root(explicit):
        anchor = _checkout_anchor()
        if anchor is None or explicit == anchor:
            return explicit
    project_dir = _resolved_dir(os.environ.get("AM_PROJECT_DIR"))
    if project_dir is not None:
        return project_dir
    try:
        return Path.cwd()
    except OSError:
        return None


def _find_append_script() -> Path | None:
    """Locate ``viz-logger.py``: submodule anchor, deployment layout, then cwd."""
    candidates = []
    agent_meta_root = os.environ.get("SOC_AGENT_META_ROOT")
    if agent_meta_root:
        candidates.append(Path(agent_meta_root) / "scripts" / "viz-logger.py")
    # Deployment layout: <root>/<provider root>/hooks/lib/hook_gate_viz_log.py.
    # ``parents[3]`` is guarded: a shallower checkout raises no IndexError and
    # simply contributes no layout candidate (issue #1594).
    try:
        layout_root = Path(__file__).resolve().parents[3]
    except IndexError:
        layout_root = None
    if layout_root is not None:
        candidates.append(layout_root / "scripts" / "viz-logger.py")
    candidates.append(Path.cwd() / ".agent-meta" / "scripts" / "viz-logger.py")
    candidates.append(Path.cwd() / "scripts" / "viz-logger.py")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def main(argv: list[str], stdin: str) -> int:
    """Append one visualization event through the CLI and always return 0."""
    del argv
    try:
        data = json.loads(stdin)
        tool_name = data.get("tool_name", "unknown")
        tool_input = data.get("tool_input", {})

        # Try to extract agent name from working directory or env.
        agent_name = os.environ.get("AGENT_NAME", "system")
        provider = os.environ.get("AGENT_PROVIDER", "unknown")

        script = _find_append_script()
        if script is None:
            return 0

        root = _project_root(data)
        if root is None:
            return 0

        command = [
            sys.executable, str(script), "--append-event",
            "--root", str(root),
            "--event", "tool_call",
            "--agent", agent_name,
            "--provider", provider,
            "--tool", tool_name,
        ]

        # Add command snippet if Bash tool.
        if tool_name == "Bash" and isinstance(tool_input, dict):
            command_preview = tool_input.get("command", "")[:120]
            if command_preview:
                command += ["--payload", json.dumps({"command_preview": command_preview})]

        subprocess.run(command, timeout=5, capture_output=True, check=False)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.read()))
