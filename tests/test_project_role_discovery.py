"""Project-local role discovery and declaration contract (#958, IC-1/IC-3).

Spec ``docs/specs/2026-12-14-project-roles-958-spec.md``:
- IC-1: ``iter_project_role_templates`` — flat second role source under
  ``.meta-config/agents/``, issues instead of silent omission.
- IC-3: ``project-roles:`` declaration block (loader + pure validation).

Section "Discovery" belongs to S1-T1, section "Deklaration" to S1-T2.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.discovery import (  # noqa: E402
    PROJECT_ROLE_KEY_RE,
    PROJECT_ROLES_RELPATH,
    ProjectRoleError,
    ProjectRoleIssue,
    ProjectRoleTemplate,
    iter_project_role_templates,
)
from lib.log import SyncLog  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _role_template(name: str, version: str = "1.0.0") -> str:
    return (
        "---\n"
        f"name: {name}\n"
        f"version: {version}\n"
        "description: project-local test role\n"
        "tools: Read\n"
        "---\n\n"
        f"# {name}\n"
    )


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    """Empty project root (no ``.meta-config/agents/`` yet)."""
    root = tmp_path / "project"
    root.mkdir()
    return root


def _kinds(issues: list[ProjectRoleIssue]) -> list[str]:
    return [issue.kind for issue in issues]


# ---------------------------------------------------------------------------
# Discovery (IC-1, S1-T1)
# ---------------------------------------------------------------------------

def test_discovery_constants():
    assert PROJECT_ROLES_RELPATH == ".meta-config/agents"
    assert PROJECT_ROLE_KEY_RE.fullmatch("auditor")
    assert PROJECT_ROLE_KEY_RE.fullmatch("contract-auditor")
    for invalid in ("Auditor", "Contract/Auditor", "auditor_x", " auditor", ""):
        assert not PROJECT_ROLE_KEY_RE.fullmatch(invalid), invalid


def test_discovers_exactly_one_flat_project_role(project: Path):
    _write(project / ".meta-config" / "agents" / "auditor.md", _role_template("auditor"))
    _write(project / ".meta-config" / "agents" / "_note.md", "# resource, not a role\n")
    _write(project / ".meta-config" / "agents" / "auditor-ext.md", "# extension contract\n")
    _write(project / ".meta-config" / "agents" / "sub" / "other.md", _role_template("other"))

    declared = {"auditor": {"short_desc": "audits one contract"}}
    templates, issues = iter_project_role_templates(project, declared=declared)

    assert issues == []
    assert len(templates) == 1
    template = templates[0]
    assert isinstance(template, ProjectRoleTemplate)
    assert template.role == "auditor"
    assert template.declared is True
    assert template.rel_source == ".meta-config/agents/auditor.md"
    assert template.path == (project / ".meta-config" / "agents" / "auditor.md").resolve()


def test_discovery_is_deterministic_across_two_runs(project: Path):
    for name in ("zulu", "alpha", "mike"):
        _write(project / ".meta-config" / "agents" / f"{name}.md", _role_template(name))
    declared = {name: {"short_desc": name} for name in ("alpha", "mike", "zulu")}

    first, _ = iter_project_role_templates(project, declared=declared)
    second, _ = iter_project_role_templates(project, declared=declared)

    assert [t.rel_source for t in first] == [
        ".meta-config/agents/alpha.md",
        ".meta-config/agents/mike.md",
        ".meta-config/agents/zulu.md",
    ]
    assert first == second


def test_missing_project_role_directory_is_a_noop(project: Path):
    templates, issues = iter_project_role_templates(project, declared={})

    assert templates == []
    assert issues == []


def test_unreadable_project_role_directory_raises(project: Path):
    if os.geteuid() == 0:  # pragma: no cover - root ignores mode bits
        pytest.skip("mode bits are not enforced for root")
    roles_dir = project / ".meta-config" / "agents"
    roles_dir.mkdir(parents=True)
    roles_dir.chmod(0o000)
    try:
        with pytest.raises(ProjectRoleError) as excinfo:
            iter_project_role_templates(project, declared={})
        assert str(roles_dir) in str(excinfo.value)
    finally:
        roles_dir.chmod(0o755)


def test_symlinked_template_is_skipped_and_warned_once(project: Path):
    target = _write(project / "notes" / "linked-target.md", _role_template("linked"))
    roles_dir = project / ".meta-config" / "agents"
    roles_dir.mkdir(parents=True)
    (roles_dir / "linked.md").symlink_to(target)

    log = SyncLog()
    templates, issues = iter_project_role_templates(project, declared={}, log=log)
    again, _ = iter_project_role_templates(project, declared={}, log=log)

    assert templates == [] and again == []
    assert issues == []
    assert len(log.warnings) == 1
    assert "symlink" in log.warnings[0].lower()


def test_template_override_escape_is_an_issue_without_template(project: Path):
    declared = {"auditor": {"short_desc": "x", "template": "../../etc/passwd.md"}}

    templates, issues = iter_project_role_templates(project, declared=declared)

    assert templates == []
    assert _kinds(issues) == ["path-escape"]
    assert issues[0].role == "auditor"
    assert "../../etc/passwd.md" in issues[0].detail


def test_symlink_escaping_project_root_is_a_path_escape(project: Path, tmp_path: Path):
    secret = _write(tmp_path / "secret.md", _role_template("auditor"))
    roles_dir = project / ".meta-config" / "agents"
    roles_dir.mkdir(parents=True)
    (roles_dir / "auditor.md").symlink_to(secret)

    templates, issues = iter_project_role_templates(
        project, declared={"auditor": {"short_desc": "x"}}
    )

    assert templates == []
    assert _kinds(issues) == ["path-escape"]
    assert issues[0].role == "auditor"


def test_template_override_reads_the_declared_path(project: Path):
    _write(project / "contracts" / "auditor-v2.md", _role_template("auditor"))
    declared = {
        "auditor": {"short_desc": "x", "template": "contracts/auditor-v2.md"},
    }

    templates, issues = iter_project_role_templates(project, declared=declared)

    assert issues == []
    assert len(templates) == 1
    assert templates[0].role == "auditor"
    assert templates[0].declared is True
    assert templates[0].rel_source == "contracts/auditor-v2.md"
    assert templates[0].path == (project / "contracts" / "auditor-v2.md").resolve()


def test_metadata_missing_for_file_without_entry(project: Path):
    _write(project / ".meta-config" / "agents" / "undocumented.md",
           _role_template("undocumented"))

    templates, issues = iter_project_role_templates(project, declared={})

    assert templates == []
    assert _kinds(issues) == ["metadata-missing"]
    assert issues[0].role == "undocumented"
    assert ".meta-config/agents/undocumented.md" in issues[0].detail
    assert "project-roles" in issues[0].detail


def test_template_missing_for_entry_without_file(project: Path):
    declared = {"auditor": {"short_desc": "x"}}

    templates, issues = iter_project_role_templates(project, declared=declared)

    assert templates == []
    assert _kinds(issues) == ["template-missing"]
    assert issues[0].role == "auditor"
    assert ".meta-config/agents/auditor.md" in issues[0].detail
    assert "project-roles" in issues[0].detail


def test_name_mismatch_between_frontmatter_and_key(project: Path):
    _write(project / ".meta-config" / "agents" / "auditor.md", _role_template("other"))

    templates, issues = iter_project_role_templates(
        project, declared={"auditor": {"short_desc": "x"}}
    )

    assert templates == []
    assert _kinds(issues) == ["name-mismatch"]
    assert issues[0].role == "auditor"
    assert "auditor" in issues[0].detail and "other" in issues[0].detail


def test_invalid_declaration_name_is_reported(project: Path):
    templates, issues = iter_project_role_templates(
        project, declared={"Contract/Auditor": {"short_desc": "x"}}
    )

    assert templates == []
    assert _kinds(issues) == ["invalid-name"]
    assert issues[0].role == "Contract/Auditor"


def test_legacy_path_is_reported_but_not_read(project: Path):
    _write(project / ".meta-config" / "agents" / "auditor.md", _role_template("auditor"))
    _write(project / ".claude" / "3-project" / "auditor.md", _role_template("auditor"))

    templates, issues = iter_project_role_templates(
        project, declared={"auditor": {"short_desc": "x"}}
    )

    assert [t.rel_source for t in templates] == [".meta-config/agents/auditor.md"]
    assert _kinds(issues) == ["legacy-path"]
    assert issues[0].role == "auditor"
    assert ".claude/3-project/auditor.md" in issues[0].detail
