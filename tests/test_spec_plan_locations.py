"""Legacy spec/plan-location check (#1406, #1510) — contract and layout proof.

Covers the check that surfaces spec **and plan** documents sitting in a known
legacy directory: WARNING while the spec/plan workflow is switched **off**
(AC-1406.1-.6), INFO once it is active (#1510 AC-8/AC-9), with the canonical
path taken from the artifact-locations matrix (AC-11). Also pins the sync
report channel (#1510 AC-12) and the integration proof that the check runs
against the *project* tree, not the framework checkout (AC-1406.9).

Why the layout test needs two different trees: in agent-meta itself
``agent_meta_root`` and ``project_root`` are the same directory, so a
self-hosted-only test cannot see a wrong-root bug — the finding would appear
either way.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

from lib.consistency.report import Severity
from lib.consistency.spec_plan import check_spec_plan_locations

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CHECK_ID = "spec_plan_legacy_location"


def _write_config(project_root: Path) -> None:
    (project_root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (project_root / ".meta-config" / "project.yaml").write_text(
        "project:\n  name: fixture\n", encoding="utf-8",
    )


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir(parents=True, exist_ok=True)
    _write_config(root)
    return root


def _fill(root: Path, *rel_dirs: str, count: int = 1) -> None:
    for rel_dir in rel_dirs:
        directory = root / rel_dir
        directory.mkdir(parents=True, exist_ok=True)
        for index in range(count):
            (directory / f"2026-01-0{index + 1}-doc-{index + 1}-spec.md").write_text(
                "# spec\n", encoding="utf-8",
            )


def _config(
    seed: bool, *, specs: str | None = None, plans: str | None = None,
) -> dict:
    """Consumer config with the canonical paths declared in the matrix."""
    config: dict = {"spec-plan-workflow": {"enabled": seed}}
    classes: dict = {}
    if specs:
        classes["specs"] = {"path": specs}
    if plans:
        classes["plans"] = {"path": plans}
    if classes:
        config["artifact-locations"] = {"classes": classes}
    return config


# --- contract cases ---------------------------------------------------------


def test_reports_a_legacy_spec_with_count_and_canonical_path(tmp_path):
    """AC-1406.1: one finding per filled legacy candidate, with the hint."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs")

    findings = check_spec_plan_locations(
        project, _config(seed=False), agent_meta_root=_REPO_ROOT,
    )

    assert len(findings) == 1
    finding = findings[0]
    assert finding.check == _CHECK_ID
    assert finding.severity == Severity.WARNING
    assert finding.file == "docs/superpowers/specs"
    assert "1 spec document(s)" in finding.message
    assert "docs/superpowers/specs" in finding.message
    assert "docs/specs" in finding.message
    assert "artifact-locations.classes.specs.path: docs/specs" in finding.suggestion
    assert "never adopted automatically" in finding.suggestion


def test_no_finding_without_legacy_documents(tmp_path):
    """AC-1406.3: an empty legacy tree stays silent."""
    project = _project(tmp_path)
    (project / "docs" / "specs").mkdir(parents=True)

    assert check_spec_plan_locations(
        project, _config(seed=False), agent_meta_root=_REPO_ROOT,
    ) == []


def test_enabled_workflow_reports_info_not_warning(tmp_path):
    """AC-1406.4 widened (#1510 AC-9): seed `true` reports INFO, never WARNING."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs", count=3)

    findings = check_spec_plan_locations(
        project, _config(seed=True), agent_meta_root=_REPO_ROOT,
    )

    assert len(findings) == 1
    assert findings[0].severity is Severity.INFO
    assert "3 spec document(s)" in findings[0].message


def test_no_finding_when_canonical_is_the_legacy_path(tmp_path):
    """AC-1406.6: adopting a legacy path as canonical is idempotent."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs")

    assert check_spec_plan_locations(
        project,
        _config(seed=False, specs="docs/superpowers/specs"),
        agent_meta_root=_REPO_ROOT,
    ) == []


def test_missing_config_is_fail_soft(tmp_path):
    """AC-1406.5: no config means no established state, hence no finding."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs")

    assert check_spec_plan_locations(project, None, agent_meta_root=_REPO_ROOT) == []


def test_unreadable_directory_is_fail_soft(tmp_path, monkeypatch):
    """AC-1406.5: an unreadable directory raises nothing and reports nothing."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs")

    def _denied(*_args, **_kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "glob", _denied)

    assert check_spec_plan_locations(
        project, _config(seed=False), agent_meta_root=_REPO_ROOT,
    ) == []


def test_two_filled_candidates_yield_two_findings(tmp_path):
    """Review M5: one finding per candidate, not one global finding."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs", "docs/specifications")

    findings = check_spec_plan_locations(
        project, _config(seed=False), agent_meta_root=_REPO_ROOT,
    )

    assert [finding.file for finding in findings] == [
        "docs/superpowers/specs", "docs/specifications",
    ]
    assert all(finding.check == _CHECK_ID for finding in findings)


def test_plans_are_reported_with_their_own_canonical_path(tmp_path):
    """AC-8: specs AND plans, each with its matrix canonical path, WARNING."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs", "docs/superpowers/plans")

    findings = check_spec_plan_locations(
        project,
        _config(seed=False, specs="consumer/specs", plans="consumer/plans"),
        agent_meta_root=_REPO_ROOT,
    )

    assert len(findings) == 2
    assert all(finding.check == _CHECK_ID for finding in findings)
    assert all(finding.severity is Severity.WARNING for finding in findings)
    by_file = {finding.file: finding for finding in findings}
    assert "1 spec document(s)" in by_file["docs/superpowers/specs"].message
    assert "consumer/specs" in by_file["docs/superpowers/specs"].message
    assert "1 plan document(s)" in by_file["docs/superpowers/plans"].message
    assert "consumer/plans" in by_file["docs/superpowers/plans"].message


def test_invalid_matrix_preset_is_fail_soft(tmp_path):
    """AC-11: ArtifactLocationsError yields [] without an exception."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs")
    config = _config(seed=False)
    config["artifact-locations"] = {"preset": "does-not-exist"}

    assert check_spec_plan_locations(
        project, config, agent_meta_root=_REPO_ROOT,
    ) == []


# --- AC-12: the sync report channel ------------------------------------------


def _report_config() -> dict:
    return {
        "spec-plan-workflow": {"enabled": True},
        "artifact-locations": {
            "classes": {
                "specs": {"path": "consumer/specs"},
                "plans": {"path": "consumer/plans"},
            },
        },
    }


def _findings():
    from lib.consistency.report import Finding

    return [
        Finding(
            Severity.WARNING, _CHECK_ID, "docs/superpowers/specs",
            "1 spec document(s) in 'docs/superpowers/specs'; canonical is "
            "'consumer/specs'",
            suggestion="set artifact-locations.classes.specs.path: consumer/specs",
        ),
        Finding(
            Severity.INFO, _CHECK_ID, "docs/superpowers/plans",
            "1 plan document(s) in 'docs/superpowers/plans'; canonical is "
            "'consumer/plans'",
            suggestion="set artifact-locations.classes.plans.path: consumer/plans",
        ),
    ]


def test_sync_report_routes_warning_and_info(tmp_path, monkeypatch):
    """AC-12: WARNING -> log.warn, INFO -> log.note, canonical line in both."""
    import lib.consistency.spec_plan as spec_plan_mod
    from lib import sync_pipeline
    from lib.log import SyncLog

    monkeypatch.setattr(
        spec_plan_mod, "check_spec_plan_locations", lambda *a, **k: _findings(),
    )
    log = SyncLog()
    sync_pipeline._report_spec_plan_locations(
        _REPO_ROOT, tmp_path, _report_config(), log,
    )

    assert any("canonical specs dir is consumer/specs" in info for info in log.infos)
    assert any("canonical plans dir is consumer/plans" in info for info in log.infos)
    assert any("spec document(s)" in warning for warning in log.warnings)
    assert any("plan document(s)" in info for info in log.infos)
    assert not any("plan document(s)" in warning for warning in log.warnings)


def test_sync_report_never_breaks_sync_on_a_raising_check(tmp_path, monkeypatch):
    """AC-12: a throwing check is swallowed into the debug channel."""
    import lib.consistency.spec_plan as spec_plan_mod
    from lib import sync_pipeline
    from lib.log import SyncLog

    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(spec_plan_mod, "check_spec_plan_locations", _boom)
    log = SyncLog()
    sync_pipeline._report_spec_plan_locations(
        _REPO_ROOT, tmp_path, _report_config(), log,
    )

    assert any("location check skipped" in entry for entry in log.debugs)


# --- AC-1406.9: the project tree reaches the check --------------------------


def _load_runner():
    runner_path = _REPO_ROOT / "scripts" / "consistency-check.py"
    spec = importlib.util.spec_from_file_location(
        "_spec_plan_locations_runner", runner_path,
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_run_checks_scans_the_project_root_not_the_framework_root(tmp_path):
    """AC-1406.9: two distinct trees — only the project one holds the docs.

    In agent-meta itself both roots are the same directory, so this is the
    only shape that can catch a check wired to the framework checkout
    (``<project>/.agent-meta`` in a submodule layout).
    """
    framework_root = tmp_path / "framework"
    framework_root.mkdir()
    project_root = tmp_path / "consumer"
    project_root.mkdir()
    _write_config(project_root)
    _fill(project_root, "docs/superpowers/specs")

    module = _load_runner()
    config = _config(seed=False)

    with_project = module.run_checks(
        framework_root, project_root=project_root, config=config,
    )
    without_project = module.run_checks(framework_root)

    assert [f.file for f in with_project if f.check == _CHECK_ID] == [
        "docs/superpowers/specs",
    ]
    assert [f for f in without_project if f.check == _CHECK_ID] == []


# --- AC-6/AC-7 (#1510): one plan location ------------------------------------

_WRITE_CUE_RE = re.compile(
    r"\b(?:write|writes|writing|persist|persists|create|creates|save|saves|"
    r"schreibe|schreibt|erstelle|erstellt|anlegen|anlegt|fortschreiben)\b",
    re.IGNORECASE,
)


def _planner_text() -> str:
    return (_REPO_ROOT / "agents" / "1-generic" / "planner.md").read_text(
        encoding="utf-8",
    )


def test_planner_has_exactly_one_persistence_target():
    """AC-6a/b: one `**Persisted to:**` path and one Write target."""
    text = _planner_text()
    persisted = [
        line for line in text.splitlines() if line.startswith("**Persisted to:**")
    ]
    assert len(persisted) == 1
    target = "{{ARTIFACT_PLANS_DIR}}/plan-<YYYY-MM-DD>-<topic>.md"
    assert persisted[0].count(target) == 1
    assert "knowledge/wiki/plans" not in persisted[0]

    write_bullets = [
        line for line in text.splitlines() if line.startswith("- **Write**")
    ]
    assert len(write_bullets) == 1
    assert write_bullets[0].count("{{ARTIFACT_PLANS_DIR}}") == 1
    assert "Knowledge-Wiki" not in write_bullets[0]


def test_knowledge_plan_pages_are_legacy_only():
    """AC-6c: exactly one marked Bestand/Nicht-Ziel sentence, never a write cue."""
    lines = [
        line for line in _planner_text().splitlines()
        if "knowledge/wiki/plans/" in line
    ]
    assert len(lines) == 1
    line = lines[0]
    assert "Bestand" in line and "kein Ziel" in line
    assert not _WRITE_CUE_RE.search(line), line


def test_rendered_planner_keeps_one_persisted_path(tmp_path):
    """AC-6: the rendered source has the same single target."""
    from tests.test_spec_plan_path_rendering import _config, _render

    rendered = _render("planner", _config(), tmp_path)
    persisted = [
        line for line in rendered.splitlines() if line.startswith("**Persisted to:**")
    ]
    assert persisted == ["**Persisted to:** docs/plans/plan-<YYYY-MM-DD>-<topic>.md"]


def test_requirements_references_only_the_canonical_plan_dir():
    """AC-7: no knowledge/wiki/plans alternative in the requirements plan ref."""
    text = (_REPO_ROOT / "agents" / "1-generic" / "requirements.md").read_text(
        encoding="utf-8",
    )
    assert "{{ARTIFACT_PLANS_DIR}}/plan-" in text
    assert "knowledge/wiki/plans" not in text
