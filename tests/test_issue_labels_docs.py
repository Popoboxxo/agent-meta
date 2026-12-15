"""Generated ``docs/issue-labels.md`` (Issue #1188, T25, AC-22 / IC-7 / D11).

Covers the renderer (every active value with its projected label, inactive axes
marked as disabled, the D15 "Nicht Teil der Taxonomie" section, no token), the
five writer cases (disabled no-op, handwritten-file guard, force, marker update,
dry-run) and the drift registration (capture -> scan -> overwrite + backup).

The last three tests drive the real pipeline pieces directly -- the writer,
``capture_generated_file_hashes``, ``scan_generated_file_drift`` and
``backup_drifted_files`` -- against a throwaway project under ``tmp_path``; no
full ``sync.py`` subprocess and no network are involved.

Run: python -m pytest tests/test_issue_labels_docs.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.generated_file_drift import (  # noqa: E402
    ISSUE_LABELS_DOC_REL,
    backup_drifted_files,
    capture_generated_file_hashes,
    scan_generated_file_drift,
)
from lib.issue_conventions import (  # noqa: E402
    GENERATED_MARKER,
    TRIAGE_LABELS,
    project_label,
    render_issue_labels_doc,
    resolve_issue_conventions,
    write_issue_labels_doc,
)
from lib.log import SyncLog  # noqa: E402


def _config() -> dict:
    """Synthetic, enabled taxonomy: ``type`` and ``priority`` active, ``area`` off."""
    return {
        "issue-conventions": {
            "enabled": True,
            "preset": "default",
            "adapter": "gitlab",
            "repository": {"owner": "owner", "repo": "repo"},
            "defaults": {"separator": {"single": "/", "multi": "-"}},
        },
        "git": {"platform": "gitlab"},
        "ai-providers": ["test"],
        "drift-detection": {"enabled": True},
    }


def _provider_config() -> dict:
    return {"test": {}}


@pytest.fixture
def resolved():
    return resolve_issue_conventions(_config(), REPO_ROOT)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return root


def _doc_path(project: Path) -> Path:
    return project / ISSUE_LABELS_DOC_REL


# ---------------------------------------------------------------------------
# Renderer (AC-22, D15)
# ---------------------------------------------------------------------------

def test_doc_contains_every_active_value(resolved):
    doc = render_issue_labels_doc(resolved, "demo")
    for axis in resolved.active_axes():
        for name in sorted(axis.values):
            label = project_label(axis, name, resolved.projection)
            assert f"`{label}`" in doc
            assert f"`{name}`" in doc


def test_doc_marks_inactive_axes(resolved):
    doc = render_issue_labels_doc(resolved, "demo")
    assert "`area`" in doc
    assert "deaktiviert" in doc


def test_doc_lists_triage_labels_under_non_taxonomy(resolved):
    doc = render_issue_labels_doc(resolved, "demo")
    assert "## Nicht Teil der Taxonomie" in doc
    for label in TRIAGE_LABELS:
        assert f"`{label}`" in doc
    assert "status labels" in doc


def test_no_token_in_doc(resolved):
    doc = render_issue_labels_doc(resolved, "demo")
    assert GENERATED_MARKER in doc
    lowered = doc.lower()
    assert "token" not in lowered
    assert "secret" not in lowered
    assert "authorization" not in lowered


# ---------------------------------------------------------------------------
# Writer (IC-7)
# ---------------------------------------------------------------------------

def test_disabled_writes_nothing(project):
    from lib.issue_conventions import ResolvedTaxonomy

    log = SyncLog()
    written = write_issue_labels_doc(
        project, ResolvedTaxonomy(enabled=False), dry_run=False, force=True, log=log)
    assert written is False
    assert not _doc_path(project).exists()


def test_sync_stage_writes_doc_without_section(project):
    """#1211: the sync stage uses the enabled default when the section is absent."""
    from lib import cli_commands

    log = SyncLog()
    cli_commands._sync_issue_labels_doc(
        REPO_ROOT, project, {"variables": {"GIT_PLATFORM": "GitHub"}},
        dry_run=False, log=log)

    assert _doc_path(project).is_file()
    assert GENERATED_MARKER in _doc_path(project).read_text(encoding="utf-8")


def test_sync_stage_skips_explicit_opt_out(project):
    from lib import cli_commands

    log = SyncLog()
    cli_commands._sync_issue_labels_doc(
        REPO_ROOT, project, {"issue-conventions": {"enabled": False}},
        dry_run=False, log=log)

    assert not _doc_path(project).exists()


def test_handwritten_file_is_not_overwritten(project, resolved):
    path = _doc_path(project)
    path.parent.mkdir(parents=True)
    path.write_text("# handwritten, no marker\n", encoding="utf-8")
    log = SyncLog()

    written = write_issue_labels_doc(
        project, resolved, dry_run=False, force=False, log=log)

    assert written is False
    assert path.read_text(encoding="utf-8") == "# handwritten, no marker\n"
    assert any("without the generated marker" in warning for warning in log.warnings)


def test_force_overwrites(project, resolved):
    path = _doc_path(project)
    path.parent.mkdir(parents=True)
    path.write_text("# handwritten, no marker\n", encoding="utf-8")
    log = SyncLog()

    written = write_issue_labels_doc(
        project, resolved, dry_run=False, force=True, log=log)

    assert written is True
    assert GENERATED_MARKER in path.read_text(encoding="utf-8")


def test_marker_required_for_update(project, resolved):
    path = _doc_path(project)
    path.parent.mkdir(parents=True)
    path.write_text(GENERATED_MARKER + "\n\nstale\n", encoding="utf-8")
    log = SyncLog()

    written = write_issue_labels_doc(
        project, resolved, dry_run=False, force=False, log=log)

    assert written is True
    assert path.read_text(encoding="utf-8") == render_issue_labels_doc(
        resolved, path.parent.parent.name)


def test_dry_run_writes_nothing(project, resolved):
    log = SyncLog()

    written = write_issue_labels_doc(
        project, resolved, dry_run=True, force=False, log=log)

    assert written is False
    assert not _doc_path(project).exists()


# ---------------------------------------------------------------------------
# Drift registration (D11 / K-14)
# ---------------------------------------------------------------------------

def _sync_doc(project: Path, resolved) -> None:
    """Write the doc through the writer, then capture the baseline."""
    assert write_issue_labels_doc(
        project, resolved, dry_run=False, force=False, log=SyncLog()) is True
    capture_generated_file_hashes(
        REPO_ROOT, project, _config(), _provider_config(), dry_run=False)


def test_doc_is_registered_in_generated_file_hashes(project, resolved):
    _sync_doc(project, resolved)

    store = json.loads(
        (project / ".meta-config" / "generated-file-hashes.json").read_text(
            encoding="utf-8"))

    assert ISSUE_LABELS_DOC_REL in store["hashes"]


def test_manual_edit_is_detected_as_drift(project, resolved):
    _sync_doc(project, resolved)
    _doc_path(project).write_text(
        _doc_path(project).read_text(encoding="utf-8") + "\nmanual edit\n",
        encoding="utf-8")

    findings = scan_generated_file_drift(
        REPO_ROOT, project, _config(), _provider_config())

    matching = [f for f in findings if f["path"] == ISSUE_LABELS_DOC_REL]
    assert len(matching) == 1
    assert matching[0]["provider"] == "issue-labels"


def test_manual_edit_is_overwritten_with_backup(project, resolved):
    _sync_doc(project, resolved)
    doc = _doc_path(project)
    doc.write_text(doc.read_text(encoding="utf-8") + "\nmanual edit\n",
                   encoding="utf-8")
    findings = scan_generated_file_drift(
        REPO_ROOT, project, _config(), _provider_config())
    assert findings

    # The writer regenerates the file before the drift resolve backs it up.
    assert write_issue_labels_doc(
        project, resolved, dry_run=False, force=False, log=SyncLog()) is True
    log = SyncLog()
    backups = backup_drifted_files(findings, project, log)

    assert backups
    siblings = sorted(doc.parent.glob("issue-labels.md.sync-backup-*"))
    assert siblings, "expected a .sync-backup-* sibling of the edited doc"
