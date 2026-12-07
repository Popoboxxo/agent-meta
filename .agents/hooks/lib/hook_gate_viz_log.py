#!/usr/bin/env python3
"""Best-effort tool-call event logger for the deployed viz-log hook.

Issue #1238c2: importable replacement for the former inline Python heredoc.
Issue #1267: the hook no longer writes the event log itself -- it delegates to
the shared append CLI (``scripts/viz-logger.py --append-event``) with an
explicit project root. Malformed payloads and logging failures remain
fail-open.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def _project_root(data: dict) -> Path:
    """Resolve the project root: payload override, env anchor, then cwd."""
    explicit = data.get("project_root")
    if explicit:
        return Path(explicit)
    project_dir = os.environ.get("AM_PROJECT_DIR")
    if project_dir:
        return Path(project_dir)
    return Path.cwd()


def _find_append_script() -> Path | None:
    """Locate ``viz-logger.py``: submodule anchor, deployment layout, then cwd."""
    candidates = []
    agent_meta_root = os.environ.get("SOC_AGENT_META_ROOT")
    if agent_meta_root:
        candidates.append(Path(agent_meta_root) / "scripts" / "viz-logger.py")
    # Deployment layout: <root>/.claude/hooks/lib/hook_gate_viz_log.py.
    candidates.append(Path(__file__).resolve().parents[3] / "scripts" / "viz-logger.py")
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

        command = [
            sys.executable, str(script), "--append-event",
            "--root", str(_project_root(data)),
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
