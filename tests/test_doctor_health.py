"""Issue #1389: additive read-only ``--health`` mode inside the doctor path.

Four checks with stable ids:

* ``doctor.health.framework-checkout``  - checkout present / submodule initialized
* ``doctor.health.generated-roles``     - roles per active provider vs config
* ``doctor.health.version-drift``       - project-side version vs checkout VERSION
* ``doctor.health.sync-backups``        - age/count of ``*.sync-backup-*`` siblings

Every check always emits exactly one finding (INFO when healthy, ERROR/WARNING
otherwise). The runner is pure read-only: fixtures are plain tmp_path trees and
``run_health`` never writes a file.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_ROOT / "scripts"))

from lib import doctor  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from lib.doctor import report_to_dict, run_health  # noqa: E402

_CHECKOUT_VERSION = (_ROOT / "VERSION").read_text(encoding="utf-8").strip()
_CHECKS = {
    doctor.HEALTH_FRAMEWORK_CHECKOUT,
    doctor.HEALTH_GENERATED_ROLES,
    doctor.HEALTH_VERSION_DRIFT,
    doctor.HEALTH_SYNC_BACKUPS,
    doctor.HEALTH_MODEL_LIBRARY,
}
_BACKUP_STAMP = "20200101-000000"


# ------------------------------------------------------------------ helpers

def _config(**overrides) -> dict:
    config = {"ai-providers": ["Claude"], "agent-meta-version": _CHECKOUT_VERSION}
    config.update(overrides)
    return config


def _write_roles(project: Path, names=("developer", "tester"),
                 rel: str = ".claude/agents") -> Path:
    directory = project / rel
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        (directory / f"{name}.md").write_text("# role\n", encoding="utf-8")
    return directory


@pytest.fixture
def two_roles(monkeypatch):
    """Pin the configured role set to two roles (no template resolution)."""
    from lib import roles as roles_module

    monkeypatch.setattr(roles_module, "resolve_active_roles",
                        lambda *a, **k: ["developer", "tester"])
    return ["developer", "tester"]


def _seed_library(project: Path) -> None:
    from lib.model_library import seed_local_library

    seed_local_library(_ROOT, project)


def _by_check(report) -> dict:
    return {finding.check: finding for finding in report.findings}


# -------------------------------------------------------------- healthy install

def test_healthy_install_emits_one_info_finding_per_check(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project)
    _seed_library(project)

    report = run_health(project, _ROOT, _config())

    assert report.mode == "health" and report.registry_version == 0
    assert {f.check for f in report.findings} == _CHECKS
    assert all(f.severity is Severity.INFO for f in report.findings)
    assert all(f.issue_id for f in report.findings)
    assert doctor.print_doctor_json(report) == 0


# ------------------------------------------------- scenario: missing / empty

def test_missing_provider_dir_is_error(tmp_path, two_roles):
    project = tmp_path / "project"
    project.mkdir()

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_GENERATED_ROLES]

    assert finding.severity is Severity.ERROR
    assert "is missing" in finding.message
    assert doctor.print_doctor_json(report) == 1


def test_empty_provider_dir_is_error(tmp_path, two_roles):
    project = tmp_path / "project"
    (project / ".claude" / "agents").mkdir(parents=True)

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_GENERATED_ROLES]

    assert finding.severity is Severity.ERROR
    assert "is empty" in finding.message


def test_missing_configured_role_is_error(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project, names=("developer",))

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_GENERATED_ROLES]

    assert finding.severity is Severity.ERROR
    assert "1 configured role(s) missing" in finding.message


def test_incomplete_framework_checkout_is_error(tmp_path):
    empty_root = tmp_path / "agent-meta"
    empty_root.mkdir()
    project = tmp_path / "project"
    _write_roles(project)

    report = run_health(project, empty_root, _config())
    finding = _by_check(report)[doctor.HEALTH_FRAMEWORK_CHECKOUT]

    assert finding.severity is Severity.ERROR
    assert "framework checkout is incomplete" in finding.message


def test_declared_but_uninitialized_submodule_is_error(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project)
    (project / ".agent-meta").mkdir()
    (project / ".gitmodules").write_text(
        '[submodule "agent-meta"]\n\tpath = .agent-meta\n'
        "\turl = https://example.invalid/agent-meta.git\n", encoding="utf-8")

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_FRAMEWORK_CHECKOUT]

    assert finding.severity is Severity.ERROR
    assert "declared in .gitmodules but empty" in finding.message


# --------------------------------------------------------------- scenario: old

def test_version_drift_is_error(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project)

    report = run_health(project, _ROOT, _config(**{"agent-meta-version": "0.0.1"}))
    finding = _by_check(report)[doctor.HEALTH_VERSION_DRIFT]

    assert finding.severity is Severity.ERROR
    assert "version drift" in finding.message
    assert doctor.print_doctor_json(report) == 1


def test_submodule_version_takes_precedence(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project)
    sub = project / ".agent-meta"
    sub.mkdir()
    (sub / "VERSION").write_text("0.0.2\n", encoding="utf-8")

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_VERSION_DRIFT]

    assert finding.severity is Severity.ERROR
    assert ".agent-meta/VERSION" in finding.message


def test_ageing_sync_backups_are_warning_only(tmp_path, two_roles):
    project = tmp_path / "project"
    directory = _write_roles(project)
    backup = directory / f"developer.md.sync-backup-{_BACKUP_STAMP}"
    backup.write_text("# old\n", encoding="utf-8")
    old = time.time() - (doctor.HEALTH_BACKUP_MAX_AGE_DAYS + 1) * 86400
    os.utime(backup, (old, old))

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_SYNC_BACKUPS]

    assert finding.severity is Severity.WARNING
    assert "older than" in finding.message
    # WARNING alone keeps the existing doctor exit semantics: 0 without --strict.
    assert doctor.print_doctor_json(report) == 0


def test_crowded_backup_directory_is_warning(tmp_path, two_roles):
    project = tmp_path / "project"
    directory = _write_roles(project)
    for index in range(doctor.HEALTH_BACKUP_MAX_PER_DIR + 1):
        (directory / f"developer.md.sync-backup-20200101-{index:06d}").write_text(
            "x", encoding="utf-8")

    report = run_health(project, _ROOT, _config())
    finding = _by_check(report)[doctor.HEALTH_SYNC_BACKUPS]

    assert finding.severity is Severity.WARNING
    assert "more than" in finding.message


def test_strict_promotes_warning_to_exit_1(tmp_path, two_roles):
    from lib.cli_commands import _doctor_exit_code

    project = tmp_path / "project"
    directory = _write_roles(project)
    backup = directory / f"developer.md.sync-backup-{_BACKUP_STAMP}"
    backup.write_text("# old\n", encoding="utf-8")
    old = time.time() - (doctor.HEALTH_BACKUP_MAX_AGE_DAYS + 1) * 86400
    os.utime(backup, (old, old))

    report = run_health(project, _ROOT, _config())

    assert _doctor_exit_code(report, False) == 0
    assert _doctor_exit_code(report, True) == 1


# ------------------------------------------------------------- json contract

def test_json_report_is_stable_and_documents_schema(tmp_path, two_roles):
    project = tmp_path / "project"
    _write_roles(project)
    _seed_library(project)

    first = report_to_dict(run_health(project, _ROOT, _config()))
    second = report_to_dict(run_health(project, _ROOT, _config()))

    assert first == second  # deterministic
    assert first["summary"]["mode"] == "health"
    assert first["summary"]["schema"] == doctor.SCHEMA_VERSION
    assert first["summary"]["registry_version"] == 0
    assert first["summary"]["total"] == len(_CHECKS)
    assert json.loads(json.dumps(first, sort_keys=True)) == first
    for finding in first["findings"]:
        assert {"severity", "check", "issue_id", "message", "suggestion"} <= set(finding)
