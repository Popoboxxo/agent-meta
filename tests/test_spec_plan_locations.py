"""Legacy spec-location check (#1406) — contract and layout proof.

Covers the check that surfaces spec documents sitting in a known legacy
directory while the spec/plan workflow is switched **off** (AC-1406.1-.6) and
the integration proof that the check runs against the *project* tree, not the
framework checkout (AC-1406.9).

Why the layout test needs two different trees: in agent-meta itself
``agent_meta_root`` and ``project_root`` are the same directory, so a
self-hosted-only test cannot see a wrong-root bug — the finding would appear
either way.
"""
from __future__ import annotations

import importlib.util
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


def _config(seed: bool, specs: str = "docs/specs") -> dict:
    block: dict = {"enabled": seed}
    if specs:
        block["paths"] = {"specs": specs}
    return {"spec-plan-workflow": block}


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
    assert "spec-plan-workflow.paths.specs: docs/specs" in finding.suggestion


def test_no_finding_without_legacy_documents(tmp_path):
    """AC-1406.3: an empty legacy tree stays silent."""
    project = _project(tmp_path)
    (project / "docs" / "specs").mkdir(parents=True)

    assert check_spec_plan_locations(
        project, _config(seed=False), agent_meta_root=_REPO_ROOT,
    ) == []


def test_no_finding_when_the_workflow_is_enabled(tmp_path):
    """AC-1406.4: seed `true` never reports, even with a filled legacy dir."""
    project = _project(tmp_path)
    _fill(project, "docs/superpowers/specs", count=3)

    assert check_spec_plan_locations(
        project, _config(seed=True), agent_meta_root=_REPO_ROOT,
    ) == []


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
