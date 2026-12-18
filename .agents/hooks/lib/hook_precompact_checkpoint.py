#!/usr/bin/env python3
"""Write one resume checkpoint before context compaction (issue #1533).

Extracted from the inline heredoc of ``hooks/1-generic/pre-compact-checkpoint.sh``
(review finding): the shell hook only resolves the project root and the target
path, this module snapshots the PreCompact payload, the provider pending-tasks
file and the current progress file into one atomic JSON document.

Contract
--------
* ``main(argv)``: ``argv = [<target>, <project-root>, <pending-tasks-rel>]``,
  the hook payload is read from stdin. Returns 0 on success, 1 when the target
  cannot be written (the shell hook decides whether that only warns or blocks
  compaction).
* A malformed payload is an empty payload; unreadable files are ``null`` --
  a checkpoint must never crash the hook.
* Every free-form text is capped at :data:`LIMIT` characters; the truncation
  note makes the cut visible to the agent reading the checkpoint.
* Stdlib only. The shell shim resolves the interpreter through the shared
  ``hook_python_bin`` helper, so there is a single Python resolution (#1238).
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
from typing import List, Optional

#: Cap for every free-form text field (payload instructions, file contents).
LIMIT = 20000

#: Marker appended to a capped value so the cut is visible.
TRUNCATION_NOTE = "\n\n[... truncated by the pre-compact-checkpoint hook ...]"

#: Schema id of the checkpoint document.
SCHEMA = "pre-compact-checkpoint-v1"

#: Machine-read progress file (see scripts/lib/checkpoint.py).
PROGRESS_REL = ".meta-viz/progress/current.md"


def parse_payload(raw: str) -> dict:
    """The hook payload as a dict; malformed or non-object input -> ``{}``."""
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        payload = {}
    return payload if isinstance(payload, dict) else {}


def read_capped(project_root: str, rel_path: str) -> Optional[str]:
    """Text of ``<project>/<rel_path>``, capped, or None when unreadable."""
    path = os.path.join(project_root, rel_path)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(LIMIT + 1)
    except OSError:
        return None
    if len(text) > LIMIT:
        return text[:LIMIT] + TRUNCATION_NOTE
    return text


def cap_value(value):
    """Cap a free-form payload value (``custom_instructions``) like reads.

    Non-string values are capped by their JSON form: a short value keeps its
    type, an oversized one becomes the capped text (issue #1593).
    """
    if isinstance(value, str):
        return value if len(value) <= LIMIT else value[:LIMIT] + TRUNCATION_NOTE
    if value is None:
        return value
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if len(rendered) <= LIMIT:
        return value
    return rendered[:LIMIT] + TRUNCATION_NOTE


def build_document(payload: dict, project_root: str, pending_rel: str) -> dict:
    """The checkpoint document for one PreCompact payload."""
    return {
        "schema": SCHEMA,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "session_id": payload.get("session_id"),
        "trigger": payload.get("trigger"),
        "cwd": payload.get("cwd"),
        "transcript_path": payload.get("transcript_path"),
        "custom_instructions": cap_value(payload.get("custom_instructions")),
        "pending_tasks_file": pending_rel,
        "pending_tasks": read_capped(project_root, pending_rel),
        "progress_file": PROGRESS_REL,
        "progress": read_capped(project_root, PROGRESS_REL),
    }


def write_document(target: str, document: dict) -> None:
    """Atomically replace *target* (temp file in the same directory)."""
    fd, tmp = tempfile.mkstemp(
        dir=os.path.dirname(target), prefix=".pre-compact-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fd = -1  # the file object owns the descriptor from here on
            json.dump(document, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, target)
    except BaseException:
        # Any failure (not just OSError) must not leave the temp file behind;
        # close the descriptor only when fdopen never took it over.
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


def main(argv: List[str], stdin: str) -> int:
    """CLI entry point: target/project-root/pending-rel in ``argv``."""
    if len(argv) < 3:
        return 1
    target, project_root, pending_rel = argv[0], argv[1], argv[2]
    document = build_document(parse_payload(stdin), project_root, pending_rel)
    try:
        write_document(target, document)
    except OSError as exc:
        sys.stderr.write(f"write failed: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    # Invalid UTF-8 in the payload must not crash the checkpoint (issue #1593).
    sys.exit(main(sys.argv[1:],
                  sys.stdin.buffer.read().decode("utf-8", errors="replace")))
