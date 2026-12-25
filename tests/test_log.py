"""Tests for the ``SyncLog`` collector (``scripts/lib/log.py``).

Run: python -m pytest tests/test_log.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog  # noqa: E402


def test_note_deduplicates_identical_entries():
    """#832: one run loads the config several times; an identical note is kept once."""
    log = SyncLog()
    log.note("local-config", "loaded /p/project.yaml.local (keys: variables)")
    log.note("local-config", "loaded /p/project.yaml.local (keys: variables)")
    log.note("local-config", "ignored /p/project.yaml.local due to --no-local-config")
    log.note("local-config", "ignored /p/project.yaml.local due to --no-local-config")

    lines = [line for line in log.infos if "local-config" in line]
    assert len(lines) == 2
    assert lines[0].endswith("(loaded /p/project.yaml.local (keys: variables))")
    assert lines[1].endswith("(ignored /p/project.yaml.local due to --no-local-config)")


def test_note_keeps_first_position_and_distinct_reasons():
    log = SyncLog()
    log.note("a", "first")
    log.note("b", "other")
    log.note("a", "first")
    assert len(log.infos) == 2
    assert log.infos[0].startswith("[INFO]   a")
    assert log.infos[1].startswith("[INFO]   b")


def test_write_without_persist_keeps_the_previous_log_file(tmp_path, capsys):
    """Read-only modes print their log but must not replace sync.log."""
    path = tmp_path / "sync.log"
    path.write_text("last real sync\n", encoding="utf-8")

    SyncLog().write(path, "c.yaml", "1.0.0", "validate", [], False, persist=False)

    assert path.read_text(encoding="utf-8") == "last real sync\n"
    assert "Mode:      validate" in capsys.readouterr().out
