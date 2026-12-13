"""CI workflow naming convention and approval-gate table (issue #1562)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import ci_workflows as cw  # noqa: E402
from lib.conventions import resolve_conventions  # noqa: E402

_NAMING = {
    "enabled": True,
    "separator": " - ",
    "prefixes": ["Check", "Release"],
    "meaning": {"Check": "validates", "Release": "ships"},
    "allowlist": {},
}


def _workflow(path: Path, name: str | None, on: dict | None = None) -> Path:
    doc: dict = {"on": on or {"push": {"branches": ["main"]}}, "jobs": {}}
    if name is not None:
        doc["name"] = name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def test_name_pattern_accepts_vocabulary_prefix(tmp_path):
    pattern = cw.name_pattern(_NAMING)
    assert pattern.match("Check - Playwright E2E")
    assert pattern.match("Release - Docker Publish")
    assert not pattern.match("Check Playwright")       # separator missing
    assert not pattern.match("Check -")                # nothing after separator
    assert not pattern.match("Deploy - Staging")       # prefix outside vocabulary
    assert not pattern.match("check - lowercase")


def test_config_violations_are_loud():
    assert cw.config_violations(_NAMING) == []
    assert cw.config_violations({"enabled": True, "prefixes": []})
    assert cw.config_violations({"prefixes": ["Check", "Check"]})
    assert cw.config_violations({"prefixes": ["Check"], "separator": ""})
    assert cw.config_violations({"prefixes": ["Check"], "allowlist": []})


def test_violating_workflow_must_be_allowlisted_with_reason(tmp_path):
    _workflow(tmp_path / ".github" / "workflows" / "bad.yml", "Deploy Prod")
    workflows = cw.collect_workflows(tmp_path)
    errors = cw.naming_violations(workflows, _NAMING)
    assert len(errors) == 1 and "bad.yml" in errors[0]

    allowlisted = dict(_NAMING, allowlist={"bad.yml": "legacy name, tracked in #1"})
    assert cw.naming_violations(workflows, allowlisted) == []


def test_allowlist_entry_needs_reason_and_existing_file(tmp_path):
    _workflow(tmp_path / ".github" / "workflows" / "ok.yml", "Check - Fine")
    workflows = cw.collect_workflows(tmp_path)
    errors = cw.naming_violations(
        workflows, dict(_NAMING, allowlist={"ok.yml": "  ", "gone.yml": "why"}))
    assert any("ok.yml: allowlist entry needs a reason" in e for e in errors)
    assert any("gone.yml: allowlisted but no such workflow" in e for e in errors)


def test_missing_name_and_unreadable_yaml_are_errors(tmp_path):
    directory = tmp_path / ".github" / "workflows"
    directory.mkdir(parents=True)
    _workflow(directory / "nameless.yml", None)
    (directory / "broken.yml").write_text("on: [", encoding="utf-8")
    errors = cw.naming_violations(cw.collect_workflows(tmp_path), _NAMING)
    assert any("nameless.yml: missing workflow 'name:'" in e for e in errors)
    assert any("broken.yml: unreadable workflow" in e for e in errors)


def test_triggers_distinguish_tag_push_schedule_and_dispatch():
    triggers = cw.classify_triggers({
        "push": {"tags": ["v*"]},
        "workflow_dispatch": None,
        "schedule": [{"cron": "0 3 * * *"}],
    })
    assert "tag:v*" in triggers
    assert "workflow_dispatch" in triggers
    assert "schedule" in triggers
    assert cw.classify_triggers({"push": {"branches": ["main"]}}) == ["push:main"]


def test_environment_is_inventoried_per_job(tmp_path):
    path = tmp_path / "wf.yml"
    path.write_text(yaml.safe_dump({
        "name": "Release - Publish",
        "on": {"push": {"tags": ["v*"]}},
        "jobs": {
            "publish": {"environment": "release", "runs-on": "ubuntu-latest"},
            "deploy": {"environment": {"name": "production"}},
            "check": {"runs-on": "ubuntu-latest"},
        },
    }), encoding="utf-8")
    workflow = cw.parse_workflow(path)
    assert workflow["environments"] == ["deploy: production", "publish: release"]
    table = cw.render_gate_table([workflow], _NAMING)
    assert "Repository Settings" in table
    assert "tag:v*" in table


def test_project_override_does_not_break_convention_resolution():
    # Issue #1562: conventions.ci is a non-rendered domain -- it must not
    # trigger the one-role invariant of the rendered domains.
    config = {"conventions": {"ci": {"workflow_naming": {"enabled": True}}}}
    resolved = resolve_conventions(config, _REPO_ROOT)
    assert resolved["ci"]["workflow_naming"]["enabled"] is True


def _cli(tmp_path: Path, argv: list[str]) -> int:
    from scripts.ci_workflow_conventions import main  # noqa: PLC0415
    return main(argv)


def _project(tmp_path: Path, enabled: bool, allowlist: dict | None = None) -> Path:
    directory = tmp_path / ".github" / "workflows"
    directory.mkdir(parents=True, exist_ok=True)
    _workflow(directory / "bad.yml", "Deploy Prod")
    config = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "conventions": {"ci": {"workflow_naming": {
            "enabled": enabled,
            "allowlist": allowlist or {},
        }}},
    }
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_cli_check_is_opt_in_and_detects_drift(tmp_path):
    _project(tmp_path, enabled=False)
    assert _cli(tmp_path, ["--check", "--root", str(tmp_path)]) == 0

    _project(tmp_path, enabled=True)
    assert _cli(tmp_path, ["--check", "--root", str(tmp_path)]) == 1

    assert _cli(tmp_path, ["--write", "--root", str(tmp_path)]) == 0
    table = tmp_path / "docs" / "CI_GATES.md"
    assert table.is_file()
    # Naming violation still fails, but the table itself is now current.
    assert _cli(tmp_path, ["--check", "--root", str(tmp_path)]) == 1

    _project(tmp_path, enabled=True, allowlist={"bad.yml": "legacy, tracked in #1"})
    assert _cli(tmp_path, ["--check", "--root", str(tmp_path)]) == 0

    table.write_text("stale\n", encoding="utf-8")
    assert _cli(tmp_path, ["--check", "--root", str(tmp_path)]) == 1


def test_repo_dogfoods_the_convention():
    config = yaml.safe_load(
        (_REPO_ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
    naming = cw.resolve_ci_naming(config, _REPO_ROOT)
    assert cw.naming_enabled(naming)
    workflows = cw.collect_workflows(_REPO_ROOT)
    assert workflows
    assert cw.naming_violations(workflows, naming) == []
    table = (_REPO_ROOT / "docs" / "CI_GATES.md").read_text(encoding="utf-8")
    assert table == cw.render_gate_table(workflows, naming)
