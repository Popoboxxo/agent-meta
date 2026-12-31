"""Project-role consistency checks (#958, IC-11) — S4-T1 contract.

Closed finding-ID list:

* ``project-role.stem-collision`` (ERROR)
* ``project-role.metadata-missing`` (ERROR)
* ``project-role.template-missing`` (ERROR)
* ``project-role.invalid-name`` (ERROR)
* ``project-role.name-mismatch`` (ERROR)
* ``project-role.path-escape`` (ERROR)
* ``project-role.based-on-unsupported`` (ERROR)
* ``project-role.project-base-unsupported`` (ERROR)
* ``project-role.legacy-path`` (WARNING)
* ``project-role.inventory`` (INFO)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.consistency.project_roles import (  # noqa: E402
    CHECK_IDS,
    check_project_roles,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.config_audit import (  # noqa: E402
    _template_path_for_role,
    audit_config,
    format_report,
)

_CHECK = _ROOT / "scripts" / "consistency-check.py"
_SYNC = _ROOT / "scripts" / "sync.py"

_EXPECTED_IDS = {
    "project-role.stem-collision",
    "project-role.metadata-missing",
    "project-role.template-missing",
    "project-role.invalid-name",
    "project-role.name-mismatch",
    "project-role.path-escape",
    "project-role.based-on-unsupported",
    "project-role.project-base-unsupported",
    "project-role.legacy-path",
    "project-role.inventory",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(name: str, *, extra: str = "") -> str:
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        f"description: project-local {name}\n"
        f"{extra}"
        "tools: [Read]\n"
        "---\n\n"
        f"# {name}\n\nPROJECT-LOCAL-{name.upper()}\n"
    )


def _project_yaml(declared_yaml: str, *, project_name: str = "fixture") -> str:
    return (
        "project:\n"
        f"  name: {project_name}\n"
        "  prefix: fx\n"
        "  short: fixture\n"
        "ai-providers: [Claude]\n"
        "roles: [developer]\n"
        f"{declared_yaml}"
    )


def _declared(entries: dict[str, str]) -> str:
    if not entries:
        return ""
    lines = ["project-roles:"]
    for role, body in entries.items():
        lines.append(f"  {role}:")
        for line in body.splitlines():
            lines.append(f"    {line}")
    return "\n".join(lines) + "\n"


def _project(tmp_path: Path, **kwargs) -> Path:
    root = tmp_path / "project"
    root.mkdir(parents=True, exist_ok=True)
    _write(
        root / ".meta-config" / "project.yaml",
        _project_yaml(kwargs.pop("declared_yaml", ""), **kwargs),
    )
    return root


def _write_role(root: Path, role: str, text: str | None = None) -> Path:
    return _write(
        root / ".meta-config" / "agents" / f"{role}.md",
        _template(role) if text is None else text,
    )


def _by_check(findings, check: str):
    return [f for f in findings if f.check == check]


def _run_consistency(root: Path, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_CHECK), "--root", str(root), *flags],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=300,
    )


# ---------------------------------------------------------------------------
# Step 1 — framework repository baseline
# ---------------------------------------------------------------------------

def test_closed_finding_id_list():
    assert set(CHECK_IDS) == _EXPECTED_IDS
    assert len(CHECK_IDS) == 10


def test_framework_repo_has_no_project_role_findings():
    assert check_project_roles(_ROOT) == []


# ---------------------------------------------------------------------------
# Step 2 — stem collision (AC-7 validate share)
# ---------------------------------------------------------------------------

def test_stem_collision_is_one_error_naming_both_paths(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"developer": "short_desc: local developer"}),
    )
    _write_role(project, "developer")
    _write(project / "agents" / "1-generic" / "developer.md", _template("developer"))

    findings = _by_check(check_project_roles(project), "project-role.stem-collision")

    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == Severity.ERROR
    assert ".meta-config/agents/developer.md" in finding.message
    assert "agents/1-generic/developer.md" in finding.message


def test_stem_collision_fails_consistency_cli(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"developer": "short_desc: local developer"}),
    )
    _write_role(project, "developer")
    _write(project / "agents" / "1-generic" / "developer.md", _template("developer"))

    result = _run_consistency(project, "--only", "project-role")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "project-role.stem-collision" in result.stdout + result.stderr


def test_stem_collision_fails_sync_validate(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    _write_role(project, "developer")
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n  short: fixture\n"
        "ai-providers: [Claude]\n"
        "roles: [developer]\n"
        + _declared({"developer": "short_desc: local developer"}),
    )

    result = subprocess.run(
        [sys.executable, str(_SYNC), "--config",
         str(project / ".meta-config" / "project.yaml"), "--validate"],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = result.stdout + result.stderr

    assert result.returncode == 1, output
    assert "project-role.stem-collision" in output
    assert ".meta-config/agents/developer.md" in output
    assert "agents/1-generic/developer.md" in output
    assert "Traceback" not in output


# ---------------------------------------------------------------------------
# Step 3 — declaration / identity errors (AC-4, AC-8)
# ---------------------------------------------------------------------------

def test_metadata_missing_names_both_sides(tmp_path: Path):
    project = _project(tmp_path)
    _write_role(project, "ghost")

    findings = _by_check(check_project_roles(project), "project-role.metadata-missing")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert ".meta-config/agents/ghost.md" in findings[0].message
    assert "project-roles.ghost" in findings[0].message


def test_template_missing_names_both_sides(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )

    findings = _by_check(check_project_roles(project), "project-role.template-missing")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "auditor" in findings[0].message
    assert ".meta-config/agents/auditor.md" in findings[0].message
    assert "project-roles" in findings[0].message


def test_name_mismatch_names_frontmatter_and_key(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write(project / ".meta-config" / "agents" / "auditor.md", _template("other"))

    findings = _by_check(check_project_roles(project), "project-role.name-mismatch")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "other" in findings[0].message
    assert "auditor" in findings[0].message
    assert ".meta-config/agents/auditor.md" in findings[0].message
    assert "project-roles.auditor" in findings[0].message


def test_invalid_role_key_is_error(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"Contract/Auditor": "short_desc: bad key"}),
    )

    findings = _by_check(check_project_roles(project), "project-role.invalid-name")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "Contract/Auditor" in findings[0].message


def test_template_path_escape_is_error(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared(
            {"auditor": "short_desc: escapes\ntemplate: ../x.md"}
        ),
    )

    findings = _by_check(check_project_roles(project), "project-role.path-escape")

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert "../x.md" in findings[0].message


# ---------------------------------------------------------------------------
# Step 4 — composition bans (AC-15 finding share)
# ---------------------------------------------------------------------------

def test_based_on_in_project_template_is_unsupported(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write_role(
        project,
        "auditor",
        _template(
            "auditor",
            extra="based-on: \"1-generic/developer.md@1.0.0\"\n",
        ),
    )

    findings = _by_check(
        check_project_roles(project), "project-role.based-on-unsupported"
    )

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert ".meta-config/agents/auditor.md" in findings[0].message
    assert "based-on" in findings[0].message


def test_extends_project_local_file_is_unsupported(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write(project / ".meta-config" / "agents" / "base.md", _template("base"))
    _write_role(
        project,
        "auditor",
        _template(
            "auditor",
            extra="extends: \".meta-config/agents/base.md\"\n",
        ),
    )

    findings = _by_check(
        check_project_roles(project), "project-role.project-base-unsupported"
    )

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    assert ".meta-config/agents/base.md" in findings[0].message
    assert ".meta-config/agents/auditor.md" in findings[0].message


def test_extends_framework_role_is_allowed(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write(project / "agents" / "1-generic" / "developer.md", _template("developer"))
    _write_role(
        project,
        "auditor",
        _template("auditor", extra="extends: \"1-generic/developer.md\"\n"),
    )

    findings = check_project_roles(project)

    assert not _by_check(
        findings, "project-role.project-base-unsupported"
    )


# ---------------------------------------------------------------------------
# Step 5 — legacy path, inventory, strict mode
# ---------------------------------------------------------------------------

def test_legacy_path_warning_and_strict_rc(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write_role(project, "auditor")
    _write(project / ".claude" / "3-project" / "auditor.md", _template("auditor"))
    # Extensions (`-ext.md`) are not legacy role files.
    _write(project / ".claude" / "3-project" / "auditor-ext.md", "extension\n")

    findings = _by_check(check_project_roles(project), "project-role.legacy-path")

    assert len(findings) == 1
    assert findings[0].severity == Severity.WARNING
    assert ".claude/3-project/auditor.md" in findings[0].message
    assert ".meta-config/agents/auditor.md" in findings[0].message

    non_strict = _run_consistency(project, "--only", "project-role")
    assert non_strict.returncode == 0, non_strict.stdout + non_strict.stderr
    strict = _run_consistency(project, "--only", "project-role", "--strict")
    assert strict.returncode == 1, strict.stdout + strict.stderr
    assert "project-role.legacy-path" in strict.stdout + strict.stderr


def test_inventory_is_info_per_project_role_with_enabled_state(tmp_path: Path):
    project = _project(
        tmp_path,
        declared_yaml=_declared({
            "auditor": "short_desc: audits one contract",
            "scribe": "short_desc: writes notes\nenabled: false",
        }),
    )
    _write_role(project, "auditor")
    _write_role(project, "scribe")

    findings = _by_check(check_project_roles(project), "project-role.inventory")

    assert len(findings) == 2
    assert {f.severity for f in findings} == {Severity.INFO}
    by_role = {("auditor" if "auditor" in f.message else "scribe"): f for f in findings}
    assert "auditor" in by_role["auditor"].message
    assert ".meta-config/agents/auditor.md" in by_role["auditor"].message
    assert "enabled=true" in by_role["auditor"].message
    assert "scribe" in by_role["scribe"].message
    assert ".meta-config/agents/scribe.md" in by_role["scribe"].message
    assert "enabled=false" in by_role["scribe"].message


# ---------------------------------------------------------------------------
# S4-T2 -- config audit knows project roles (IC-8, AC-14)
# ---------------------------------------------------------------------------

def _audit_project(tmp_path: Path, *, roles: str = "developer",
                   declared_yaml: str = "") -> Path:
    project = tmp_path / "audit-project"
    project.mkdir(parents=True, exist_ok=True)
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n  short: fixture\n"
        "ai-providers: [Claude]\n"
        f"roles: [{roles}]\n"
        f"{declared_yaml}",
    )
    return project


def test_audit_config_accepts_declared_project_role_without_generic_template(
    tmp_path: Path,
):
    project = _audit_project(
        tmp_path,
        roles="developer, auditor",
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write_role(project, "auditor")

    report = audit_config(_ROOT, project / ".meta-config" / "project.yaml")

    assert report.by_category("roles_without_template") == []


def test_audit_config_without_project_roles_is_unchanged(tmp_path: Path):
    project = _audit_project(tmp_path, roles="developer")

    report = audit_config(_ROOT, project / ".meta-config" / "project.yaml")

    assert report.by_category("project_role_without_metadata") == []
    assert report.by_category("project_role_metadata_without_template") == []
    assert report.by_category("roles_without_template") == []
    text = format_report(report)
    assert "project_role_without_metadata" not in text
    assert "project_role_metadata_without_template" not in text
    assert "Project Role" not in text


def test_audit_config_flags_project_role_file_without_metadata(tmp_path: Path):
    project = _audit_project(tmp_path, roles="developer")
    _write_role(project, "ghost")

    report = audit_config(_ROOT, project / ".meta-config" / "project.yaml")

    issues = report.by_category("project_role_without_metadata")
    assert len(issues) == 1
    assert issues[0].severity == "error"
    text = f"{issues[0].message} {issues[0].detail}"
    assert ".meta-config/agents/ghost.md" in text
    assert "project-roles.ghost" in text
    assert ".meta-config/project.yaml" in text


def test_audit_config_flags_project_role_metadata_without_template(tmp_path: Path):
    project = _audit_project(
        tmp_path,
        roles="developer, auditor",
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )

    report = audit_config(_ROOT, project / ".meta-config" / "project.yaml")

    issues = report.by_category("project_role_metadata_without_template")
    assert len(issues) == 1
    assert issues[0].severity == "error"
    text = f"{issues[0].message} {issues[0].detail}"
    assert "auditor" in text
    assert ".meta-config/agents/auditor.md" in text
    assert "project-roles" in text
    assert ".meta-config/project.yaml" in text


def test_audit_config_accepts_pipeline_referencing_a_project_role(
    tmp_path: Path,
):
    pipeline_yaml = (
        "quality-pipelines:\n"
        "  overrides:\n"
        "    main:\n"
        "      stages:\n"
        "        - agent: auditor\n"
    )
    project = _audit_project(
        tmp_path,
        roles="developer",
        declared_yaml=(
            _declared({"auditor": "short_desc: audits one contract"}) + pipeline_yaml
        ),
    )
    _write_role(project, "auditor")

    report = audit_config(_ROOT, project / ".meta-config" / "project.yaml")

    assert report.by_category("orphaned_pipelines") == []


def test_template_path_for_role_without_project_root_is_framework_only():
    assert (
        _template_path_for_role(_ROOT, "developer")
        == _ROOT / "agents" / "1-generic" / "developer.md"
    )
    assert (
        _template_path_for_role(_ROOT, "ghost")
        == _ROOT / "agents" / "1-generic" / "ghost.md"
    )


def test_template_path_for_role_resolves_project_role_after_framework(tmp_path: Path):
    project = _audit_project(
        tmp_path,
        roles="developer",
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    template = _write_role(project, "auditor")

    found = _template_path_for_role(_ROOT, "auditor", project_root=project)

    assert found == template.resolve()
    # Framework resolution still wins for a role that exists in agents/.
    assert (
        _template_path_for_role(_ROOT, "developer", project_root=project)
        == _ROOT / "agents" / "1-generic" / "developer.md"
    )


def test_audit_config_framework_repo_call_has_no_project_role_categories():
    report = audit_config(_ROOT, _ROOT / ".meta-config" / "project.yaml")

    assert report.by_category("project_role_without_metadata") == []
    assert report.by_category("project_role_metadata_without_template") == []


# ---------------------------------------------------------------------------
# S4-T3 -- doctor seed is fixed (IC-9, AC-14)
# ---------------------------------------------------------------------------

def test_project_role_doctor_seed_is_fixed_and_detector_no_longer_fires(
    tmp_path: Path, monkeypatch
):
    import copy

    import yaml

    from lib import doctor

    registry = yaml.safe_load(
        (_ROOT / "config" / "known-issues.yaml").read_text(encoding="utf-8")
    )
    entry = next(
        e for e in registry["issues"] if e["id"] == "project-role-not-generated"
    )
    assert entry["fixed-in"] is not None

    # Modern project role: declared template under .meta-config/agents plus the
    # rendered agent file -- no legacy .claude/3-project/<role>.md file exists.
    project = _project(
        tmp_path,
        declared_yaml=_declared({"auditor": "short_desc: audits one contract"}),
    )
    _write_role(project, "auditor")
    _write(project / ".claude" / "agents" / "auditor.md", _template("auditor"))
    assert not (project / ".claude" / "3-project" / "auditor.md").exists()

    # Evaluate the detector itself (fixed-in cleared) so the assertion proves
    # the detector has nothing to report, not merely that the runner skips it.
    detector_entry = copy.deepcopy(entry)
    detector_entry["fixed-in"] = None
    monkeypatch.setattr(
        doctor, "load_known_issues", lambda root: ([detector_entry], [])
    )
    report = doctor.run_doctor(project, _ROOT, {"ai-providers": ["Claude"]})
    assert [
        f for f in report.findings if f.issue_id == "project-role-not-generated"
    ] == []

    # With the real entry (fixed-in intact) the runner skips the fixed seed.
    monkeypatch.setattr(
        doctor, "load_known_issues", lambda root: ([copy.deepcopy(entry)], [])
    )
    report = doctor.run_doctor(project, _ROOT, {"ai-providers": ["Claude"]})
    assert [
        f for f in report.findings if f.issue_id == "project-role-not-generated"
    ] == []
    assert ("project-role-not-generated", "fixed-in") in report.skipped


# ---------------------------------------------------------------------------
# S4-T4 -- add-project-role command documentation (IC-9, F-25)
# ---------------------------------------------------------------------------

def test_add_project_role_command_has_no_false_override_promise():
    command = _ROOT / "commands" / "1-generic" / "add-project-role.md"
    text = command.read_text(encoding="utf-8")

    assert "Sync will never overwrite it" not in text


def test_add_project_role_command_documents_two_part_declaration_and_errors():
    command = _ROOT / "commands" / "1-generic" / "add-project-role.md"
    text = command.read_text(encoding="utf-8")

    assert "project-roles:" in text
    assert ".meta-config/agents/<role>.md" in text
    assert "enabled: false" in text
    assert ".claude/3-project/<role>.md" in text
    assert "jsonschema" in text
    for finding_id in _EXPECTED_IDS:
        assert finding_id in text, finding_id


# ---------------------------------------------------------------------------
# S4-T5 -- composition contract (IC-10, AC-15)
# ---------------------------------------------------------------------------

_COMPOSITION_TEMPLATE_TEMPLATE = (
    "---\n"
    "name: auditor\n"
    "version: 1.0.0\n"
    "description: project-local auditor\n"
    "{composition}"
    "---\n\n"
    "# auditor\n\nPROJECT-LOCAL-AUDITOR\n"
)


def _sync_project(tmp_path: Path, *, composition: str) -> Path:
    project = tmp_path / "composition-project"
    project.mkdir(parents=True, exist_ok=True)
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n  short: fixture\n"
        "ai-providers: [Claude]\n"
        "roles: [orchestrator, developer, git]\n"
        + _declared({"auditor": "short_desc: audits one contract"}),
    )
    _write(
        project / ".meta-config" / "agents" / "auditor.md",
        _COMPOSITION_TEMPLATE_TEMPLATE.format(composition=composition),
    )
    return project


def _run_project_sync(project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC)],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _rendered_project_role(project: Path) -> Path:
    from lib.providers import load_providers_config

    entry = load_providers_config(_ROOT)["Claude"]
    ext = entry.get("agent_ext", ".md")
    return project / entry["agents_dir"] / f"auditor{ext}"


def test_project_role_extends_framework_role_inherits_tools(tmp_path: Path):
    project = _sync_project(
        tmp_path, composition='extends: "1-generic/developer.md"\n'
    )

    result = _run_project_sync(project)

    assert result.returncode == 0, result.stderr[-2000:]
    rendered = _rendered_project_role(project)
    assert rendered.is_file(), sorted(
        p.relative_to(project) for p in project.rglob("*") if p.is_file()
    )
    from lib.frontmatter import parse_frontmatter_file

    tools = set(parse_frontmatter_file(rendered).get("tools") or [])
    # TodoWrite is dropped by the Claude provider tool-name-map (__DROP__).
    assert {"Bash", "Read", "Write", "Edit", "Glob", "Grep"} <= tools
    assert "TodoWrite" not in tools


def test_project_role_extends_project_local_base_is_error_and_not_rendered(
    tmp_path: Path,
):
    project = _sync_project(
        tmp_path, composition='extends: ".meta-config/agents/base.md"\n'
    )

    findings = _by_check(
        check_project_roles(project), "project-role.project-base-unsupported"
    )

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    result = _run_project_sync(project)
    assert result.returncode == 0, result.stderr[-2000:]
    assert not _rendered_project_role(project).exists()


def test_project_role_based_on_is_error_and_not_rendered(tmp_path: Path):
    project = _sync_project(
        tmp_path,
        composition='based-on: "1-generic/developer.md@1.0.0"\n',
    )

    findings = _by_check(
        check_project_roles(project), "project-role.based-on-unsupported"
    )

    assert len(findings) == 1
    assert findings[0].severity == Severity.ERROR
    result = _run_project_sync(project)
    assert result.returncode == 0, result.stderr[-2000:]
    assert not _rendered_project_role(project).exists()


_PLATFORM_BASED_ON_PINS = {
    "agent-meta-claude-expert.md": "1-generic/provider-expert.md@1.5.1",
    "agent-meta-continue-expert.md": "1-generic/provider-expert.md@1.5.1",
    "agent-meta-copilot-expert.md": "1-generic/provider-expert.md@1.5.1",
    "agent-meta-developer.md": "1-generic/developer.md@4.11.0",
    "agent-meta-gemini-expert.md": "1-generic/provider-expert.md@1.5.1",
    "agent-meta-mammouth-expert.md": "1-generic/provider-expert.md@1.5.1",
    "agent-meta-opencode-expert.md": "1-generic/provider-expert.md@1.5.1",
    "hacs-code-reviewer.md": "1-generic/code-reviewer.md@1.9.7",
    "hacs-developer.md": "1-generic/developer.md@4.11.0",
    "hacs-devops-engineer.md": "1-generic/devops-engineer.md@1.8.2",
    "hacs-release.md": "1-generic/release.md@1.15.0",
    "hacs-tester.md": "1-generic/tester.md@2.10.6",
    "homeassistant-developer.md": "1-generic/developer.md@4.11.0",
    "homeassistant-documenter.md": "1-generic/documenter.md@1.11.4",
    "homeassistant-log-analyzer.md": "1-generic/log-analyzer.md@1.7.0",
    "sharkord-developer.md": "1-generic/developer.md@4.11.0",
    "sharkord-docker.md": "1-generic/docker.md@1.10.1",
    "sharkord-release.md": "1-generic/release.md@1.15.0",
}


def test_platform_based_on_pins_are_unchanged():
    pins = {}
    for path in sorted((_ROOT / "agents" / "2-platform").glob("*.md")):
        values = [
            line.split(":", 1)[1].strip().strip('"')
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("based-on:")
        ]
        if values:
            assert len(values) == 1, path.name
            pins[path.name] = values[0]

    assert len(pins) == 18
    assert pins == _PLATFORM_BASED_ON_PINS
