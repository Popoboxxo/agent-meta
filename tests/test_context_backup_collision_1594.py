"""Regression tests for issue #1594-30: context backups collided within one second.

``_backup_context_file`` built its sibling name from
``datetime.now().strftime("%Y%m%d-%H%M%S")`` only. Two syncs (or two files
streamed in the same second) wrote the same ``.sync-backup-<stamp>`` name, so
the second backup silently overwrote the first one's content. The stamp is now
advanced second by second until a name is free — mirroring
``generated_file_drift.backup_user_original`` — which keeps the suffix a valid
``YYYYmmdd-HHMMSS`` stamp for the prune/drift regexes.
"""

from pathlib import Path

from scripts.lib.context import _backup_context_file, _free_backup_stamp
from scripts.lib.generated_file_drift import (
    _sync_backup_source,
    _sync_backup_timestamp,
    select_prunable_sync_backups,
)
from scripts.lib.log import SyncLog


def _backup(target: Path, content: str) -> None:
    _backup_context_file(target, content, "CLAUDE.md", SyncLog(), dry_run=False)


def test_two_backups_in_the_same_second_are_both_kept(tmp_path):
    target = tmp_path / "CLAUDE.md"
    target.write_text("current\n", encoding="utf-8")

    _backup(target, "first version\n")
    _backup(target, "second version\n")

    backups = sorted(tmp_path.glob("CLAUDE.md.sync-backup-*"))
    assert len(backups) == 2, [b.name for b in backups]
    assert sorted(b.read_text(encoding="utf-8") for b in backups) == [
        "first version\n",
        "second version\n",
    ]


def test_advanced_stamp_stays_a_valid_retention_stamp(tmp_path):
    """The prune/drift parsers must still recognize the advanced name."""
    target = tmp_path / "CLAUDE.md"
    target.write_text("current\n", encoding="utf-8")

    _backup(target, "first version\n")
    _backup(target, "second version\n")

    stamps = []
    for backup in sorted(tmp_path.glob("CLAUDE.md.sync-backup-*")):
        parsed = _sync_backup_timestamp(backup.name)
        assert parsed is not None, backup.name
        assert _sync_backup_source(backup.name) == "CLAUDE.md"
        stamps.append(parsed)
    assert len(set(stamps)) == 2, "collision must advance the stamp, not repeat it"
    # Distinct stamps one second apart keep the ordering the prune relies on.
    stamps.sort()
    assert (stamps[1] - stamps[0]).total_seconds() == 1


def test_identical_content_reuses_the_existing_backup(tmp_path):
    """Same bytes already backed up -> no extra sibling is created."""
    target = tmp_path / "CLAUDE.md"
    target.write_text("current\n", encoding="utf-8")

    _backup(target, "same\n")
    _backup(target, "same\n")

    assert len(list(tmp_path.glob("CLAUDE.md.sync-backup-*"))) == 1


def test_prune_selection_sees_both_collision_backups(tmp_path):
    target = tmp_path / "CLAUDE.md"
    target.write_text("current\n", encoding="utf-8")
    _backup(target, "first version\n")
    _backup(target, "second version\n")

    # max_per_source=1 keeps the newest and selects the older one for removal.
    prunable = select_prunable_sync_backups(tmp_path, max_per_source=1)
    assert len(prunable) == 1
    assert prunable[0].read_text(encoding="utf-8") == "first version\n"


def test_free_stamp_reports_exhaustion(tmp_path, monkeypatch):
    """A full collision window returns the last stamp and flags exhaustion."""
    import scripts.lib.context as context

    target = tmp_path / "CLAUDE.md"
    target.write_text("current\n", encoding="utf-8")
    monkeypatch.setattr(context, "_BACKUP_COLLISION_ATTEMPTS", 2)
    for offset in range(2):
        _backup(target, f"content {offset}\n")

    stamp, exhausted = _free_backup_stamp(target, "brand new\n")
    assert exhausted is True
    assert stamp  # still a usable stamp — the caller overwrites the last one
