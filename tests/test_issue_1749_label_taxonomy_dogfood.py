"""Dogfooding the framework issue-label taxonomy (#1749).

Two contracts are pinned here:

* ``.github/workflows/validate.yml`` runs ``sync.py --labels --check`` as a CI
  drift gate, passes ``GITHUB_TOKEN`` and grants the ``validate`` job the
  ``issues: read`` permission the tracker list call needs.
* ``.meta-config/project.yaml`` declares the explicit ``issue-conventions``
  section for this repo with the framework default taxonomy and no pruning.

Run: python3 -m pytest tests/test_issue_1749_label_taxonomy_dogfood.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_conventions import resolve_issue_conventions  # noqa: E402

_VALIDATE_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "validate.yml"
_PROJECT_YAML = REPO_ROOT / ".meta-config" / "project.yaml"


def _validate_workflow() -> dict:
    return yaml.safe_load(_VALIDATE_WORKFLOW.read_text(encoding="utf-8"))


def _project_config() -> dict:
    return yaml.safe_load(_PROJECT_YAML.read_text(encoding="utf-8"))


def test_validate_job_runs_labels_check_gate():
    job = _validate_workflow()["jobs"]["validate"]
    steps = [s for s in job["steps"] if "--labels --check" in str(s.get("run", ""))]
    assert len(steps) == 1
    step = steps[0]
    assert "scripts/sync.py" in step["run"]
    assert "GITHUB_TOKEN" in step.get("env", {})


def test_validate_job_grants_issues_read():
    workflow = _validate_workflow()
    permissions = workflow["jobs"]["validate"].get("permissions")
    assert permissions == {"contents": "read", "issues": "read"}
    assert workflow["permissions"] == {"contents": "read"}


def test_project_yaml_dogfoods_default_issue_conventions():
    section = _project_config()["issue-conventions"]
    assert section["enabled"] is True
    assert section["preset"] == "default"
    assert section["adapter"] == "inherit"
    assert section["create"]["on-missing-label"] == "warn-and-omit"
    assert section["sync"]["prune"] is False


def test_project_yaml_resolves_framework_default_taxonomy():
    resolved = resolve_issue_conventions(_project_config(), REPO_ROOT)
    assert resolved.enabled is True
    assert resolved.create_policy == "warn-and-omit"
    axes = resolved.axes
    assert axes["type"].enabled and axes["type"].cardinality == "single"
    assert axes["priority"].enabled and axes["priority"].cardinality == "single"
    assert not axes["area"].enabled
