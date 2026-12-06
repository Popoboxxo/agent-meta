"""Tests for ``lib.skill_channel.write_skill_channel_text`` (IC-6, #1427).

The shared-skills renderer (``rules.render_skill_channel_bodies``) produces the
*final* SKILL.md text including the YAML frontmatter, so the writer must not
wrap it a second time. ``write_skill_channel_text`` is that thin writer: the
write / log body of ``write_skill_channel_rule`` extracted verbatim.

Contract pinned here:

* byte-identical files for the same stem/content as ``write_skill_channel_rule``
  (no double frontmatter),
* byte-identical log lines (``WRITE`` / ``[SAME]``) in the same order,
* dry-run touches nothing,
* ``safe_path`` still rejects a stem that escapes the target directory.
"""
from __future__ import annotations

import pytest

from scripts.lib.log import SyncLog
from scripts.lib.skill_channel import (
    build_skill_frontmatter,
    write_skill_channel_rule,
    write_skill_channel_text,
)

_STEM = "sync-interface"
_BODY = "# Sync Interface\n\nBody paragraph one.\n"
_OPTS = {"skill-description": "Use when syncing."}
# The final file content both writers must land: frontmatter + unmodified body.
_TEXT = build_skill_frontmatter(_STEM, _OPTS["skill-description"], _BODY)


def _log_lines(log: SyncLog) -> list[str]:
    """Every write-related log line, in emission order."""
    return list(log.actions) + list(log.unchanged)


def test_write_skill_channel_text_matches_write_skill_channel_rule_bytes(tmp_path):
    project_root = tmp_path / "project"
    rule_dir = project_root / ".alpha" / "skills"
    text_dir = project_root / ".beta" / "skills"

    write_skill_channel_rule(
        _STEM, _BODY, _OPTS, rule_dir, project_root, SyncLog(), False,
        "rules/1-generic/sync-interface.md",
    )
    write_skill_channel_text(
        _STEM, _TEXT, text_dir, project_root, SyncLog(), False,
        "rules/1-generic/sync-interface.md",
    )

    from_rule = (rule_dir / _STEM / "SKILL.md").read_bytes()
    from_text = (text_dir / _STEM / "SKILL.md").read_bytes()
    assert from_rule == from_text
    # The frontmatter is not wrapped twice (that would break every SKILL.md).
    assert from_text.decode("utf-8") == _TEXT


def test_write_skill_channel_text_log_lines_are_identical(tmp_path):
    project_root = tmp_path / "project"
    # Same-length roots: the log pads the target column, so the rendered lines
    # are directly comparable apart from the root segment.
    rule_dir = project_root / ".rule" / "skills"
    text_dir = project_root / ".text" / "skills"
    label = "rules/1-generic/sync-interface.md"

    rule_log = SyncLog()
    write_skill_channel_rule(_STEM, _BODY, _OPTS, rule_dir, project_root,
                             rule_log, False, label)
    write_skill_channel_rule(_STEM, _BODY, _OPTS, rule_dir, project_root,
                             rule_log, False, label)  # second pass: unchanged

    text_log = SyncLog()
    write_skill_channel_text(_STEM, _TEXT, text_dir, project_root, text_log,
                             False, label)
    write_skill_channel_text(_STEM, _TEXT, text_dir, project_root, text_log,
                             False, label)  # second pass: unchanged

    assert [line.replace(".text/", ".rule/") for line in _log_lines(text_log)] \
        == _log_lines(rule_log)
    assert len(rule_log.actions) == 1 and len(rule_log.unchanged) == 1
    assert len(text_log.actions) == 1 and len(text_log.unchanged) == 1


def test_write_skill_channel_text_dry_run_writes_nothing(tmp_path):
    project_root = tmp_path / "project"
    skills_dir = project_root / ".alpha" / "skills"

    write_skill_channel_text(
        _STEM, _TEXT, skills_dir, project_root, SyncLog(), True,
        "rules/1-generic/sync-interface.md",
    )

    assert not (skills_dir / _STEM / "SKILL.md").exists()
    assert not skills_dir.exists()


def test_write_skill_channel_text_rejects_escaping_stem(tmp_path):
    project_root = tmp_path / "project"
    skills_dir = project_root / ".alpha" / "skills"

    with pytest.raises(ValueError, match="Path traversal detected"):
        write_skill_channel_text(
            "../../escape", _TEXT, skills_dir, project_root, SyncLog(), False,
            "rules/1-generic/sync-interface.md",
        )
    assert not (project_root / "escape").exists()
