"""Issue #1766: standard variables without a template consumer are silent no-ops.

Acceptance:
* every framework-standard variable is either consumed by a template / runtime
  reader or explicitly marked as unreferenced;
* setting an unreferenced variable in project.yaml produces an actionable
  WARNING (never an ERROR) from the consistency suite / ``--validate``.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency import placeholders as ph  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402

CHECK = "placeholders.unreferenced"
REGISTRY_CHECK = "placeholders.unreferenced-registry"

# Variables named in the issue (plus the docker-volume sibling VOLUME_NAME).
ISSUE_VARIABLES = {
    "APP_URL", "APP_USER", "APT_PACKAGES", "BASE_IMAGE", "BINARY_NAME",
    "BINARY_URL", "CODE_QUALITY_RULES", "DEFAULT_TEST_COMMAND", "E2E_ENV_VARS",
    "E2E_TEST_COMMAND", "INSTALL_COMMAND", "LOCKFILE", "PORT",
    "SMOKE_TEST_COMMAND", "STARTUP_CREDENTIALS", "TEST_APT_PACKAGES",
    "TEST_BASE_IMAGE", "TEST_BINARY_INSTALL", "VOLUME_NAME",
}


def _load_runner():
    path = _ROOT / "scripts" / "consistency-check.py"
    spec = importlib.util.spec_from_file_location("_cc_issue_1766", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_issue_variable_is_marked_unreferenced():
    missing = sorted(ISSUE_VARIABLES - set(ph._UNREFERENCED_STD_VARS))
    assert missing == []


def test_marked_variables_are_registered_builtins_and_really_unreferenced():
    assert set(ph._UNREFERENCED_STD_VARS) <= ph._BUILTIN_VARS
    refs = ph.referenced_variables(_ROOT)
    still_marked = sorted(set(ph._UNREFERENCED_STD_VARS) & refs)
    assert still_marked == []


def test_current_framework_registry_is_consistent():
    assert ph.check_unreferenced_std_vars(_ROOT) == []


def test_setting_a_noop_variable_emits_an_actionable_warning(tmp_path):
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "developer.md").write_text(
        "Rules: {{CODE_CONVENTIONS}}\n", encoding="utf-8")
    cfg = {"variables": {
        "CODE_CONVENTIONS": "- no magic numbers",
        "APP_URL": "https://secret.example.invalid",
        "CODE_QUALITY_RULES": "- keep it simple",
        "EMPTY_VALUE": None,
    }}

    findings = ph.check_unreferenced_variables(tmp_path, cfg)

    assert [f.severity for f in findings] == [Severity.WARNING, Severity.WARNING]
    assert all(f.check == CHECK for f in findings)
    by_key = {
        re.search(r"variables\.([A-Za-z0-9_]+)", f.message).group(1): f
        for f in findings
    }
    assert set(by_key) == {"APP_URL", "CODE_QUALITY_RULES"}
    for key, finding in by_key.items():
        assert f"variables.{key}" in finding.message
        assert "no template" in finding.message.lower()
        assert str(len(cfg["variables"][key])) in finding.message
        assert cfg["variables"][key] not in finding.message
        assert finding.suggestion


def test_consumed_runtime_and_hook_variables_do_not_warn(tmp_path):
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "developer.md").write_text(
        "Use {{CODE_CONVENTIONS}}.\n", encoding="utf-8")
    (tmp_path / "hooks" / "1-generic").mkdir(parents=True)
    (tmp_path / "hooks" / "1-generic" / "hook.sh").write_text(
        "echo {{APP_URL}}\n", encoding="utf-8")
    (tmp_path / "config").mkdir(parents=True)
    (tmp_path / "config" / "runtime-config-readers.yaml").write_text(
        "registry-version: 1\nreaders:\n  - key: variables.TEST_TIMEOUT\n"
        "    reader: hooks/1-generic/hook.sh\n",
        encoding="utf-8",
    )
    cfg = {"variables": {
        "CODE_CONVENTIONS": "rules",
        "APP_URL": "http://localhost",
        "TEST_TIMEOUT": "60",
    }}

    assert ph.check_unreferenced_variables(tmp_path, cfg) == []


def test_escaped_example_is_not_a_consumer(tmp_path):
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "developer.md").write_text(
        "Example placeholder: {{%APP_URL%}}\n", encoding="utf-8")

    findings = ph.check_unreferenced_variables(
        tmp_path, {"variables": {"APP_URL": "http://localhost"}})

    assert len(findings) == 1
    assert "variables.APP_URL" in findings[0].message


def test_project_role_template_counts_as_consumer(tmp_path):
    (tmp_path / "agents").mkdir(parents=True)
    project = tmp_path / "project"
    (project / ".meta-config" / "agents").mkdir(parents=True)
    (project / ".meta-config" / "agents" / "custom.md").write_text(
        "Use {{CUSTOM_VAR}}.\n", encoding="utf-8")

    findings = ph.check_unreferenced_variables(
        tmp_path, {"variables": {"CUSTOM_VAR": "value"}}, project_root=project)

    assert findings == []


def test_registry_entry_that_becomes_consumed_is_an_error(tmp_path):
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "developer.md").write_text(
        "Now uses {{APP_URL}}.\n", encoding="utf-8")

    findings = ph.check_unreferenced_std_vars(tmp_path)

    hits = [f for f in findings if "APP_URL" in f.message]
    assert len(hits) == 1
    assert hits[0].severity is Severity.ERROR
    assert hits[0].check == REGISTRY_CHECK


def test_consistency_runner_reports_noop_variables():
    runner = _load_runner()
    findings = runner.run_checks(_ROOT)
    hits = [f for f in findings
            if f.check == CHECK and "variables.CODE_QUALITY_RULES" in f.message]
    assert len(hits) == 1
    assert hits[0].severity is Severity.WARNING


def test_configured_variable_is_loaded_from_the_project_root_config(tmp_path):
    project = tmp_path / "project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "variables:\n  APP_URL: http://localhost\n", encoding="utf-8")

    findings = ph.check_unreferenced_variables(
        tmp_path, config=None, project_root=project)

    assert len(findings) == 1
    assert findings[0].check == CHECK
    assert findings[0].severity is Severity.WARNING
    assert "variables.APP_URL" in findings[0].message


def test_example_config_marks_the_deprecated_variable():
    schema = yaml.safe_load(
        (_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
    # schema is JSON but valid YAML; use json if available is not required
    prop = schema["properties"]["variables"]["properties"]["CODE_QUALITY_RULES"]
    assert prop.get("deprecated") is True
