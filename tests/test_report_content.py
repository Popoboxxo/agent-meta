"""Report-completeness contract and citation lint (#1278).

Contract source: docs/specs/2026-12-08-report-contract-1278-spec.md,
IC-1278-1/2. Every test drives the public entry point
``check_report_completeness`` on a throw-away project tree.

Run: python3 -m pytest tests/test_report_content.py -q
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from lib.consistency.report import Severity
from lib.consistency.report_content import check_report_completeness

_REPO_ROOT = Path(__file__).resolve().parents[1]

_HEADER_WIP = "> Status: WIP\n"
_HEADER_FINAL = "> Status: ABGESCHLOSSEN\n"
_SECTION = "## Nicht geprüft\n\nKeine Tests ausgeführt.\n"


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _report(root: Path, rel: str, text: str) -> Path:
    return _write(root, f"docs/analysis/{rel}", text)


def _checks(findings) -> list[str]:
    return [finding.check for finding in findings]


def _config(**block) -> dict:
    return {"artifact-locations": block}


# --- completeness -----------------------------------------------------------


def test_missing_status_is_one_completeness_warning_or_error(tmp_path):
    """AC-1278.1: missing status header -> exactly one completeness finding."""
    project = _project(tmp_path)
    _report(project, "a.md", "# Report\n\nBody.\n\n" + _SECTION)

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.completeness"]
    assert findings[0].severity == Severity.WARNING

    ratcheted = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT,
        changed_files={"docs/analysis/a.md"},
    )
    assert _checks(ratcheted) == ["report.completeness"]
    assert ratcheted[0].severity == Severity.ERROR


def test_final_with_pending_marker_is_incomplete_final(tmp_path):
    """AC-1278.2: final status + pending marker -> one incomplete-final only."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n" + _HEADER_FINAL + "\n" + _SECTION + "\n- Item _(pending)_\n",
    )

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.incomplete-final"]
    assert findings[0].severity == Severity.WARNING


def test_wip_with_pending_markers_is_silent(tmp_path):
    """AC-1278.3: a WIP draft with pending markers is not a defect."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n" + _HEADER_WIP + "\n## Ergebnis\n\n_(pending)_\n\n" + _SECTION,
    )

    assert check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT) == []


def test_draft_is_the_documented_wip_alias(tmp_path):
    """IC-1278-1: DRAFT is accepted and treated like WIP (silent)."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n> Status: DRAFT\n\n## Ergebnis\n\n_(pending)_\n\n" + _SECTION,
    )

    assert check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT) == []


def test_missing_required_section_is_completeness(tmp_path):
    """AC-1278.4: valid status but no 'Nicht geprüft' section."""
    project = _project(tmp_path)
    _report(project, "a.md", "# Report\n\n" + _HEADER_WIP + "\nBody.\n")

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.completeness"]
    assert "Nicht geprüft" in findings[0].message


def test_final_with_pending_only_section_is_incomplete_final_not_completeness(tmp_path):
    """AC-1278.5: the section body rule is subsumed by incomplete-final."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n> Status: **ABGESCHLOSSEN** (2026-11-15)\n\n"
        "## Nicht geprüft\n\n_(pending)_\n",
    )

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.incomplete-final"]
    assert findings[0].severity == Severity.WARNING


def test_legacy_and_unmanaged_paths_are_skipped(tmp_path):
    """AC-1278.6: legacy[]/unmanaged[] targets are not reports."""
    project = _project(tmp_path)
    _report(project, "legacy/a.md", "# no status, no section\n")
    _report(project, "unmanaged/b.md", "# no status, no section\n")
    _report(project, "live.md", "# Report\n\n" + _HEADER_WIP + "\n" + _SECTION)

    config = _config(
        legacy=["docs/analysis/legacy/**"],
        unmanaged=["docs/analysis/unmanaged/"],
    )
    findings = check_report_completeness(
        project, config, agent_meta_root=_REPO_ROOT,
    )
    assert findings == []


def test_disabled_matrix_falls_back_with_one_notice(tmp_path, capsys):
    """AC-1278.7: enabled:false -> fallback dirs + exactly one stderr notice."""
    project = _project(tmp_path)
    _report(project, "a.md", "# no status\n")
    _write(project, "custom/analysis/b.md", "# no status\n")

    config = _config(
        enabled=False,
        classes={"analysis": {"path": "custom/analysis"}},
    )
    findings = check_report_completeness(
        project, config, agent_meta_root=_REPO_ROOT,
    )

    assert _checks(findings) == ["report.completeness"]
    assert findings[0].file == "docs/analysis/a.md"
    stderr = capsys.readouterr().err
    assert stderr.count("report-completeness") == 1


def test_resolver_exception_falls_back_too(tmp_path, capsys, monkeypatch):
    """AC-1278.7: a resolver exception is the same fail-open fallback."""
    project = _project(tmp_path)
    _report(project, "a.md", "# no status\n")

    import lib.consistency.report_content as report_content

    def _boom(*_args, **_kwargs):
        raise RuntimeError("broken matrix")

    monkeypatch.setattr(report_content, "resolve_artifact_locations", _boom)
    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)

    assert _checks(findings) == ["report.completeness"]
    assert capsys.readouterr().err.count("report-completeness") == 1


def test_index_readme_and_non_markdown_are_skipped(tmp_path):
    """AC-1278.8: INDEX.md, README.md and non-.md files never count."""
    project = _project(tmp_path)
    _report(project, "INDEX.md", "# not a contract")
    _report(project, "index.md", "# not a contract either")
    _report(project, "README.md", "# not a contract")
    _report(project, "notes.txt", "# not a report")
    _report(project, "ok.md", "# Report\n\n" + _HEADER_WIP + "\n" + _SECTION)

    assert check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT) == []


def test_ratchet_changed_gets_error_unchanged_warning(tmp_path):
    """AC-1278.14: severity follows the changed_files set, per file."""
    project = _project(tmp_path)
    _report(project, "changed.md", "# no status\n")
    _report(project, "existing.md", "# no status\n")

    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT,
        changed_files={"docs/analysis/changed.md"},
    )
    by_file = {finding.file: finding for finding in findings}
    assert by_file["docs/analysis/changed.md"].severity == Severity.ERROR
    assert by_file["docs/analysis/existing.md"].severity == Severity.WARNING


def test_duplicate_status_is_warned_and_first_wins(tmp_path):
    """AC-1278.18: two enum values -> one duplicate-status, first value wins."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n> Status: WIP\n> Status: ABGESCHLOSSEN\n\n"
        "## Ergebnis\n\n_(pending)_\n\n" + _SECTION,
    )

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.duplicate-status"]
    assert "WIP" in findings[0].message
    # first enum value is WIP -> the pending marker is allowed
    assert "report.incomplete-final" not in _checks(findings)


def test_invalid_status_value_is_named(tmp_path):
    """IC-1278-1: a Status: line without an enum value is named as invalid."""
    project = _project(tmp_path)
    _report(project, "a.md", "# Report\n\n> Status: ENTWURF\n\n" + _SECTION)

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.completeness"]
    assert "ENTWURF" in findings[0].message
    assert "invalid status" in findings[0].message


def test_not_verified_heading_is_accepted(tmp_path):
    """IC-1278-1: the English heading variant satisfies the contract."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n" + _HEADER_WIP + "\n## Not verified\n\nNothing.\n",
    )

    assert check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT) == []


def test_unreadable_report_is_one_completeness_finding(tmp_path):
    """AC-1278.19: permission error -> one 'unreadable' finding, no crash."""
    if os.geteuid() == 0:
        pytest.skip("root ignores file permissions")
    project = _project(tmp_path)
    path = _report(project, "a.md", "# Report\n")
    path.chmod(0o000)
    try:
        findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    finally:
        path.chmod(0o644)

    assert _checks(findings) == ["report.completeness"]
    assert "unreadable" in findings[0].message


def test_missing_status_and_section_aggregate_into_one_finding(tmp_path):
    """AC-1278.20: one finding per file and check id, message aggregated."""
    project = _project(tmp_path)
    _report(project, "a.md", "# Report\n\nBody without anything.\n")

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.completeness"]
    assert "status" in findings[0].message
    assert "Nicht geprüft" in findings[0].message


def test_todo_and_tbd_count_as_pending_markers(tmp_path):
    """IC-1278-1: TODO/TBD are recognised pending markers for final reports."""
    project = _project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n" + _HEADER_FINAL + "\n" + _SECTION + "\n- TODO: finish\n",
    )

    findings = check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT)
    assert _checks(findings) == ["report.incomplete-final"]


# --- citation lint ----------------------------------------------------------


def _citation_report(root: Path, *citations: str) -> None:
    lines = "".join(f"- `{citation}`\n" for citation in citations)
    _report(
        root, "a.md",
        "# Report\n\n" + _HEADER_WIP + "\n## Ergebnis\n\n" + lines + "\n" + _SECTION,
    )


def _citation_project(tmp_path: Path) -> Path:
    project = _project(tmp_path)
    _write(project, ".meta-config/project.yaml", "key: value\n" * 100)
    _write(project, "scripts/exists.py", "line\n" * 10)
    return project


def test_citations_are_checked_only_on_request(tmp_path):
    """AC-1278.9/11: opt-in, WARN-only, one finding per check id."""
    project = _citation_project(tmp_path)
    _citation_report(
        project,
        ".meta-config/project.yaml:70",       # valid
        ".meta-config/project.yaml:9999",     # range
        "scripts/gibtsnicht.py:3",            # unresolved
        "project.yaml:10",                    # shorthand, stop
    )

    assert check_report_completeness(project, {}, agent_meta_root=_REPO_ROOT) == []

    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )
    assert sorted(_checks(findings)) == [
        "report.citation-range",
        "report.citation-shorthand",
        "report.citation-unresolved",
    ]
    assert all(finding.severity == Severity.WARNING for finding in findings)


def test_citation_ranges_aggregate_per_file_and_check(tmp_path):
    """IC-1278-2: one finding per file and check id, not one per token."""
    project = _citation_project(tmp_path)
    _citation_report(
        project,
        ".meta-config/project.yaml:9999",
        ".meta-config/project.yaml:0-2",
        "scripts/exists.py:5-3",
    )

    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )
    assert _checks(findings) == ["report.citation-range"]
    assert findings[0].message.startswith("3 citation(s)")


def test_valid_citation_has_no_finding(tmp_path):
    """AC-1278.9: an existing path with a plausible range stays silent."""
    project = _citation_project(tmp_path)
    _citation_report(project, ".meta-config/project.yaml:70")

    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )
    assert findings == []


def test_citations_in_fenced_blocks_are_ignored(tmp_path):
    """AC-1278.10: fenced code blocks are not citations."""
    project = _citation_project(tmp_path)
    _report(
        project, "a.md",
        "# Report\n\n" + _HEADER_WIP + "\n```\nscripts/gibtsnicht.py:3\n```\n\n"
        + _SECTION,
    )

    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )
    assert findings == []


def test_citation_target_is_read_once_per_run(tmp_path, monkeypatch):
    """#1593/B2: one content read per cited file, not per citation token.

    Two reports cite the same target six times in total (valid and invalid
    ranges); the file content must be read exactly once for the whole run.
    """
    project = _citation_project(tmp_path)
    _citation_report(
        project,
        ".meta-config/project.yaml:70",
        ".meta-config/project.yaml:71",
        ".meta-config/project.yaml:9999",
    )
    _report(
        project, "b.md",
        "# Report\n\n" + _HEADER_WIP + "\n## Ergebnis\n\n"
        "- `.meta-config/project.yaml:72`\n"
        "- `.meta-config/project.yaml:0-2`\n"
        "- `.meta-config/project.yaml:5-4`\n\n" + _SECTION,
    )

    target = (project / ".meta-config" / "project.yaml").resolve()
    reads: list[Path] = []
    original = Path.read_text

    def _tracking(self, *args, **kwargs):
        if self.resolve() == target:
            reads.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _tracking)
    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )

    assert len(reads) == 1
    assert set(_checks(findings)) == {"report.citation-range"}


def test_unreadable_citation_target_is_cached_too(tmp_path, monkeypatch):
    """#1593/B2: an unreadable target is read once and stays 'unreadable'."""
    project = _citation_project(tmp_path)
    target = (project / "scripts" / "exists.py").resolve()
    _citation_report(
        project, "scripts/exists.py:1", "scripts/exists.py:2",
    )

    reads: list[Path] = []
    original = Path.read_text

    def _tracking(self, *args, **kwargs):
        if self.resolve() == target:
            reads.append(self)
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _tracking)
    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )

    assert len(reads) == 1
    assert _checks(findings) == ["report.citation-unresolved"]
    assert "2 citation(s)" in findings[0].message


def test_citation_outside_root_is_reported_and_never_read(tmp_path, monkeypatch):
    """AC-1278.16: containment before any read."""
    project = _citation_project(tmp_path)
    outside = (project / "../../outside/file.py").resolve()
    outside.parent.mkdir(parents=True, exist_ok=True)
    outside.write_text("x\n", encoding="utf-8")
    _citation_report(project, "../../outside/file.py:1")

    reads: list[Path] = []
    original = Path.read_text

    def _tracking(self, *args, **kwargs):
        reads.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _tracking)
    findings = check_report_completeness(
        project, {}, agent_meta_root=_REPO_ROOT, check_citations=True,
    )

    assert _checks(findings) == ["report.citation-outside-root"]
    assert outside.resolve() not in [path.resolve() for path in reads]
