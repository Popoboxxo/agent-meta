"""#1391: configurable ``*.sync-backup-*`` retention (age/count) + per-file reasons."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import lib.generated_file_drift as drift  # noqa: E402
from lib.generated_file_drift import (  # noqa: E402
    prune_sync_backups,
    select_prunable_sync_backups,
    select_prunable_sync_backups_with_reasons,
)
from lib.log import SyncLog  # noqa: E402
from lib.sync_pipeline import (  # noqa: E402
    SYNC_BACKUP_MAX_AGE_DAYS,
    SYNC_BACKUP_MAX_PER_SOURCE,
    SYNC_BACKUP_MAX_TOTAL_PER_DIR,
    resolve_backup_retention,
)

_FIXED_NOW = datetime(2026, 6, 15, 12, 0, 0)


def _patch_clock(monkeypatch, now: datetime) -> None:
    """Freeze ``generated_file_drift.datetime`` so age boundaries are exact."""

    class _Clock:
        strptime = staticmethod(datetime.strptime)

        @classmethod
        def now(cls):
            return now

    monkeypatch.setattr(drift, "datetime", _Clock)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y%m%d-%H%M%S")


def _backup(target: Path, source: str, moment: datetime, content: str = "x") -> Path:
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{source}.sync-backup-{_stamp(moment)}"
    path.write_text(content, encoding="utf-8")
    return path


def _git_init(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(root), check=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
    (root / ".gitignore").write_text("*.sync-backup-*\n", encoding="utf-8")


# --------------------------------------------------------------------------- age


def test_same_day_backup_survives_age_one_and_needs_strictly_older_for_zero(
    tmp_path, monkeypatch,
):
    """max-age-days: 1 keeps today's backup; 0 only prunes strictly older ones."""
    _patch_clock(monkeypatch, _FIXED_NOW)
    today = _backup(tmp_path, "a.md", _FIXED_NOW)
    older = _backup(tmp_path, "b.md", _FIXED_NOW - timedelta(seconds=1))

    assert select_prunable_sync_backups(
        tmp_path, 3, max_age_days=1) == []
    assert select_prunable_sync_backups(
        tmp_path, 3, max_age_days=0) == [older]
    assert today.exists()
    assert select_prunable_sync_backups_with_reasons(
        tmp_path, 3, max_age_days=0) == [(older, "age")]


def test_unparsable_or_non_backup_names_are_never_selected_nor_deleted(tmp_path):
    (tmp_path / "foo.sync-backup-nonsense").write_text("x", encoding="utf-8")
    (tmp_path / "foo.bak").write_text("x", encoding="utf-8")
    (tmp_path / "foo.md").write_text("x", encoding="utf-8")

    assert select_prunable_sync_backups(tmp_path, 3, max_age_days=0) == []
    deleted = prune_sync_backups(
        tmp_path, tmp_path, SyncLog(), False, max_age_days=0, max_per_source=3)
    assert deleted == []
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "foo.bak", "foo.md", "foo.sync-backup-nonsense"]


# ------------------------------------------------------------------------- count


def test_keep_boundary_exact_and_one_less(tmp_path, monkeypatch):
    """Exactly `keep` newer backups make the oldest prunable; keep-1 does not."""
    _patch_clock(monkeypatch, _FIXED_NOW)
    keep = 2
    stamps = [_FIXED_NOW - timedelta(minutes=n) for n in range(keep + 1, 0, -1)]

    # keep = 2 -> 3 backups exist, the oldest has exactly 2 newer ones.
    for stamp in stamps:
        _backup(tmp_path, "a.md", stamp)
    oldest = tmp_path / f"a.md.sync-backup-{_stamp(stamps[0])}"
    assert select_prunable_sync_backups(tmp_path, keep) == [oldest]

    # Remove one backup -> only keep-1 newer ones remain -> nothing selected.
    (tmp_path / f"a.md.sync-backup-{_stamp(stamps[-1])}").unlink()
    assert select_prunable_sync_backups(tmp_path, keep) == []


def test_mixed_sources_count_independently(tmp_path, monkeypatch):
    _patch_clock(monkeypatch, _FIXED_NOW)
    a1 = _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=4))
    for n in (3, 2, 1):
        _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=n))
    _backup(tmp_path, "b.md", _FIXED_NOW - timedelta(minutes=2))
    _backup(tmp_path, "b.md", _FIXED_NOW - timedelta(minutes=1))

    assert select_prunable_sync_backups(tmp_path, 3) == [a1]
    assert select_prunable_sync_backups_with_reasons(tmp_path, 3) == [(a1, "count")]


# -------------------------------------------------------------------- resolver


def test_resolver_defaults_for_absent_and_invalid_config():
    assert resolve_backup_retention({}) == (
        SYNC_BACKUP_MAX_PER_SOURCE, SYNC_BACKUP_MAX_AGE_DAYS, SYNC_BACKUP_MAX_TOTAL_PER_DIR)
    assert resolve_backup_retention({"sync": "nonsense"}) == (3, 30, 30)
    assert resolve_backup_retention({"sync": {"backup-retention": []}}) == (3, 30, 30)
    assert resolve_backup_retention({"sync": {"backup-retention": {
        "keep": True,              # bool is not an int
        "max-age-days": -1,        # below minimum 0
        "max-total": "abc",        # not coercible
        "unknown-key": 99,         # ignored
    }}}) == (3, 30, 30)


def test_resolver_reads_valid_and_coerced_values():
    assert resolve_backup_retention({"sync": {"backup-retention": {
        "keep": 1, "max-age-days": 0, "max-total": 5}}}) == (1, 0, 5)
    assert resolve_backup_retention({"sync": {"backup-retention": {
        "keep": "2", "max-age-days": "999", "max-total": 1}}}) == (2, 999, 1)


def test_config_override_changes_selection(tmp_path, monkeypatch):
    """keep: 1 + huge max-age + max-total: 1 keeps only the newest backup."""
    _patch_clock(monkeypatch, _FIXED_NOW)
    keep, max_age_days, max_total = resolve_backup_retention(
        {"sync": {"backup-retention": {
            "keep": 1, "max-age-days": 999, "max-total": 1}}})
    assert (keep, max_age_days, max_total) == (1, 999, 1)

    _git_init(tmp_path)
    oldest = _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=3))
    middle = _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=2))
    _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=1))

    selected = select_prunable_sync_backups_with_reasons(
        tmp_path, keep, max_total=max_total, project_root=tmp_path,
        max_age_days=max_age_days)
    # `max-total` caps the number of backups left in the directory (#1195,
    # spec AC-1195-2/3), not the number selected: `keep: 1` already leaves
    # exactly one (the newest), so the cap adds nothing and both older
    # siblings stay per-source count candidates.
    assert selected == [(oldest, "count"), (middle, "count")]
    assert len(list(tmp_path.glob("*.sync-backup-*"))) - len(selected) == 1


# ------------------------------------------------------------------ reason map


def test_reason_mapping_age_count_and_total(tmp_path, monkeypatch):
    _patch_clock(monkeypatch, _FIXED_NOW)

    # count: 4 backups of one source, keep 3, age out of reach.
    counted = _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=40))
    for n in (30, 20, 10):
        _backup(tmp_path, "a.md", _FIXED_NOW - timedelta(minutes=n))
    # age: lone backup older than 30 days.
    aged = _backup(tmp_path, "b.md", _FIXED_NOW - timedelta(days=31))
    # fresh lone backup survives.
    _backup(tmp_path, "c.md", _FIXED_NOW - timedelta(days=1))

    # total needs a git repo that ignores the backups.
    _git_init(tmp_path)
    for n in (5, 4, 3):
        _backup(tmp_path, "d.md", _FIXED_NOW - timedelta(minutes=n * 1000))
    _backup(tmp_path, "e.md", _FIXED_NOW - timedelta(minutes=4000))
    _backup(tmp_path, "e.md", _FIXED_NOW - timedelta(minutes=3000))

    reasons = dict(select_prunable_sync_backups_with_reasons(
        tmp_path, 3, max_total=2, project_root=tmp_path, max_age_days=30))

    assert reasons[counted] == "count"
    assert reasons[aged] == "age"
    assert "total" in reasons.values()
    assert all(reason in {"age", "count", "total"} for reason in reasons.values())
    # path-only wrapper stays a pure view of the same selection.
    assert select_prunable_sync_backups(
        tmp_path, 3, max_total=2, project_root=tmp_path,
        max_age_days=30) == list(reasons)


# ------------------------------------------------------------------------- CLI


_REAL_NOW = datetime.now().replace(microsecond=0)


def _cli_project(root: Path, retention: str = "", count: int = 6) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(root), check=True,
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
    (root / ".gitignore").write_text("*.sync-backup-*\n", encoding="utf-8")
    cfg = root / ".meta-config"
    cfg.mkdir()
    (cfg / "project.yaml").write_text(
        "agent-meta-version: 0.101.0\nai-providers: [Claude]\n"
        "roles: [orchestrator, developer, git]\n"
        "project:\n  name: t\n  prefix: t\n  short: t\n" + retention,
        encoding="utf-8")
    agents = root / ".claude" / "agents"
    for n in range(count, 0, -1):
        _backup(agents, "a.md", _REAL_NOW - timedelta(minutes=n))


def _cli(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"),
         "--config", str(root / ".meta-config" / "project.yaml"),
         "--prune-sync-backups", *extra],
        cwd=str(root), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120)


def _cleanup_preview(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"),
         "--config", str(root / ".meta-config" / "project.yaml"),
         "--cleanup-preview"],
        cwd=str(root), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=120)


def test_cli_dry_run_reports_policy_and_reasons_without_deleting(tmp_path):
    _cli_project(
        tmp_path,
        "sync:\n  backup-retention:\n    keep: 1\n    max-age-days: 999\n"
        "    max-total: 1\n")
    agents = tmp_path / ".claude" / "agents"
    before = sorted(p.name for p in agents.iterdir())

    dry = _cli(tmp_path, "--dry-run")
    assert dry.returncode == 0, dry.stdout + dry.stderr
    payload = json.loads(dry.stdout)

    assert payload["dry_run"] is True
    assert payload["policy"] == {"keep": 1, "max-age-days": 999, "max-total": 1}
    assert len(payload["candidates"]) == 5           # keep: 1 -> newest survives
    assert payload["candidates"] == [item["path"] for item in payload["selection"]]
    assert {item["reason"] for item in payload["selection"]} == {"count"}
    assert sorted(p.name for p in agents.iterdir()) == before


def test_cli_default_policy_is_unchanged(tmp_path):
    _cli_project(tmp_path)
    dry = _cli(tmp_path, "--dry-run")
    assert dry.returncode == 0, dry.stdout + dry.stderr
    payload = json.loads(dry.stdout)
    assert payload["policy"] == {"keep": 3, "max-age-days": 30, "max-total": 30}
    # keep 3 of 6 -> the 3 oldest are count candidates, no age/total involvement.
    assert len(payload["candidates"]) == 3
    assert {item["reason"] for item in payload["selection"]} == {"count"}


def test_cleanup_preview_parity_with_prune_dry_run_under_custom_policy(tmp_path):
    """#1391: `--cleanup-preview` uses `sync.backup-retention`, not the defaults.

    Pins the #1123 parity the docstring promises: with keep=1 the preview must
    list the same two backups the real pruner would remove (default keep=3 would
    list none), i.e. no silently diverging retention policy.
    """
    _cli_project(
        tmp_path,
        "sync:\n  backup-retention:\n    keep: 1\n    max-age-days: 999\n"
        "    max-total: 30\n",
        count=3)
    agents = tmp_path / ".claude" / "agents"
    before = sorted(p.name for p in agents.iterdir())

    dry = _cli(tmp_path, "--dry-run")
    assert dry.returncode == 0, dry.stdout + dry.stderr
    candidates = set(json.loads(dry.stdout)["candidates"])

    preview = _cleanup_preview(tmp_path)
    assert preview.returncode == 0, preview.stdout + preview.stderr
    backups_to_prune: set = set()
    for entry in json.loads(preview.stdout)["providers"]:
        backups_to_prune.update(entry["backups_to_prune"])

    assert backups_to_prune == candidates
    assert len(candidates) == 2  # keep=1 -> newest of the 3 survives
    assert sorted(p.name for p in agents.iterdir()) == before
