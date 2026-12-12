"""Project-owned rules: declaration resolution and managed artifact (#1349).

Covers plan tasks PRJ-01 (resolution model) and PRJ-04 (materialization). The
project layer is declared in ``project.yaml: rules:`` and materialized as a
managed artifact under ``.claude/3-project/rules/`` (spec
SPEC-project-owned-rules-2026-12-11).
"""

import hashlib
from pathlib import Path

import pytest

from lib import io as io_mod
from lib.log import SyncLog
from lib.rules import (
    PROJECT_RULES_DIR,
    ProjectRule,
    resolve_project_rules,
    sync_project_rules,
)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _rule(name: str, content: str, **options) -> ProjectRule:
    return ProjectRule(name=name, content=content, origin="text", options=options)


def _rules_dir(project_root: Path) -> Path:
    return project_root / PROJECT_RULES_DIR


def _index_entries(project_root: Path) -> set[str]:
    index = _rules_dir(project_root) / ".agent-meta-managed"
    if not index.exists():
        return set()
    return set(index.read_text(encoding="utf-8").split())


def _content_hashes(directory: Path) -> dict[str, str]:
    """SHA-256 per file -- the identity compared across syncs (never mtime)."""
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.iterdir())
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# PRJ-01 -- declaration model and resolution
# ---------------------------------------------------------------------------

def test_resolve_inline_text(tmp_path):
    config = {
        "rules": {
            "house-style": {
                "text": "Every public function gets a docstring.",
                "embed": False,
            },
        },
    }
    rules = resolve_project_rules(config, tmp_path)
    assert [rule.name for rule in rules] == ["house-style"]
    assert rules[0].content == "Every public function gets a docstring.\n"
    assert rules[0].origin == "text"
    assert rules[0].options == {"embed": False}


def test_resolve_source_and_path_alias(tmp_path):
    source = tmp_path / "docs" / "team" / "api-conventions.md"
    _write(source, "# API conventions\n\nUse nouns for resources.\n")

    by_source = resolve_project_rules(
        {"rules": {"api-source": {"source": "docs/team/api-conventions.md"}}}, tmp_path,
    )
    by_path = resolve_project_rules(
        {"rules": {"api-path": {"path": "docs/team/api-conventions.md"}}}, tmp_path,
    )

    expected = source.read_text(encoding="utf-8")
    assert by_source[0].content == expected
    assert by_path[0].content == expected
    assert by_source[0].origin == "source:docs/team/api-conventions.md"
    assert by_path[0].origin == "path:docs/team/api-conventions.md"


def test_resolve_sorted_by_name(tmp_path):
    # YAML mapping order is b, a -- resolution must be name-sorted so two syncs
    # are byte-identical (F-14).
    config = {"rules": {
        "b-rule": {"text": "B\n"},
        "a-rule": {"text": "A\n"},
    }}
    assert [rule.name for rule in resolve_project_rules(config, tmp_path)] == [
        "a-rule", "b-rule",
    ]


def test_resolve_adds_final_newline(tmp_path):
    _write(tmp_path / "docs" / "no-newline.md", "# No newline")

    rules = resolve_project_rules({"rules": {
        "inline": {"text": "No newline"},
        "inline-done": {"text": "Already\n"},
        "from-file": {"source": "docs/no-newline.md"},
    }}, tmp_path)

    by_name = {rule.name: rule.content for rule in rules}
    assert by_name["inline"] == "No newline\n"
    assert by_name["inline-done"] == "Already\n"
    assert by_name["from-file"] == "# No newline\n"


def test_resolve_strips_bom_with_warning(tmp_path, caplog):
    _write(tmp_path / "docs" / "bom.md", "\ufeff# BOM rule\n\nBody.\n")

    with caplog.at_level("WARNING"):
        rules = resolve_project_rules(
            {"rules": {"bom-rule": {"source": "docs/bom.md"}}}, tmp_path,
        )
        # m5: the same rule resolves for every provider/channel in a sync --
        # the warning must be emitted once, not per resolution.
        resolve_project_rules(
            {"rules": {"bom-rule": {"source": "docs/bom.md"}}}, tmp_path,
        )

    assert rules[0].content == "# BOM rule\n\nBody.\n"
    bom_records = [
        record for record in caplog.records
        if record.levelname == "WARNING" and "bom-rule" in record.message
    ]
    assert len(bom_records) == 1, [record.message for record in bom_records]


def test_resolve_unreadable_source_raises_sync_error(tmp_path):
    """m6: a missing/unreadable source is a clean SyncError, not a raw OSError."""
    from lib.io import SyncError

    with pytest.raises(SyncError, match="missing-rule"):
        resolve_project_rules(
            {"rules": {"missing-rule": {"source": "docs/missing.md"}}}, tmp_path,
        )

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "binary.md").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(SyncError, match="binary"):
        resolve_project_rules(
            {"rules": {"binary": {"path": "docs/binary.md"}}}, tmp_path,
        )


# ---------------------------------------------------------------------------
# PRJ-04 -- materialization, managed index, dry-run/check
# ---------------------------------------------------------------------------

def test_materializes_rule_and_index(tmp_path):
    log = SyncLog()
    sync_project_rules(
        tmp_path, [_rule("house-style", "# House style\n\nBody.\n")], log,
        dry_run=False,
    )

    target = _rules_dir(tmp_path) / "house-style.md"
    assert target.read_text(encoding="utf-8") == "# House style\n\nBody.\n"
    assert _index_entries(tmp_path) == {"house-style.md"}
    assert any("house-style.md" in action for action in log.actions)


def test_second_sync_is_hash_identical(tmp_path):
    rules = [
        _rule("api-conventions", "# API\n\nNouns.\n"),
        _rule("house-style", "# House style\n\nBody.\n"),
    ]
    sync_project_rules(tmp_path, rules, SyncLog(), dry_run=False)
    first = _content_hashes(_rules_dir(tmp_path))

    second_log = SyncLog()
    sync_project_rules(tmp_path, rules, second_log, dry_run=False)
    second = _content_hashes(_rules_dir(tmp_path))

    assert second == first, "second sync must reproduce identical content hashes"
    assert second_log.actions == [], "second sync must not rewrite any artifact"


def test_stale_managed_file_removed(tmp_path):
    sync_project_rules(
        tmp_path, [_rule("keep-me", "# Keep\n"), _rule("drop-me", "# Drop\n")],
        SyncLog(), dry_run=False,
    )
    assert (_rules_dir(tmp_path) / "drop-me.md").exists()

    log = SyncLog()
    sync_project_rules(tmp_path, [_rule("keep-me", "# Keep\n")], log, dry_run=False)

    assert not (_rules_dir(tmp_path) / "drop-me.md").exists()
    assert _index_entries(tmp_path) == {"keep-me.md"}
    assert any("DELETE" in action and "drop-me.md" in action for action in log.actions)


def test_foreign_file_untouched_with_warning(tmp_path):
    foreign = _rules_dir(tmp_path) / "notes.md"
    _write(foreign, "# Notes\n")

    log = SyncLog()
    sync_project_rules(tmp_path, [_rule("house-style", "# H\n")], log, dry_run=False)

    assert foreign.read_text(encoding="utf-8") == "# Notes\n"
    assert "notes.md" not in _index_entries(tmp_path)
    assert any("notes.md" in warning for warning in log.warnings)

    # Removing the last declaration ends the keep protection -- the foreign
    # file stays, and the warning says so and names it (AC-21).
    end_log = SyncLog()
    sync_project_rules(tmp_path, [], end_log, dry_run=False)
    assert foreign.exists()
    assert any(
        "notes.md" in warning and "keep" in warning.lower()
        for warning in end_log.warnings
    ), end_log.warnings


def test_dry_run_writes_nothing_but_records_pending(tmp_path):
    with io_mod.dry_run_overlay() as pending:
        log = SyncLog()
        sync_project_rules(
            tmp_path, [_rule("house-style", "# H\n")], log, dry_run=True,
        )
        writes, _removals = io_mod.overlay_snapshot(pending)

    assert not _rules_dir(tmp_path).exists(), "dry run must not write anything"
    target = (_rules_dir(tmp_path) / "house-style.md").resolve()
    index = (_rules_dir(tmp_path) / ".agent-meta-managed").resolve()
    assert writes[target] == "# H\n"
    assert writes[index] == "house-style.md\n"
    assert any("house-style.md" in action for action in log.actions)


def test_check_reports_declaration_without_file(tmp_path):
    # A declaration without a materialized file is drift: the dry-run action
    # line is what makes `sync.py --check` exit 1.
    log = SyncLog()
    sync_project_rules(tmp_path, [_rule("house-style", "# H\n")], log, dry_run=True)
    assert any("house-style.md" in action for action in log.actions)

    # Materialized and unchanged -- no drift.
    sync_project_rules(tmp_path, [_rule("house-style", "# H\n")], SyncLog(), dry_run=False)
    clean_log = SyncLog()
    sync_project_rules(tmp_path, [_rule("house-style", "# H\n")], clean_log, dry_run=True)
    assert not any("house-style.md" in action for action in clean_log.actions)
    assert any("house-style.md" in entry for entry in clean_log.unchanged)

    # Changed declaration -- hash divergence is drift again.
    drift_log = SyncLog()
    sync_project_rules(tmp_path, [_rule("house-style", "# H v2\n")], drift_log, dry_run=True)
    assert any("house-style.md" in action for action in drift_log.actions)
