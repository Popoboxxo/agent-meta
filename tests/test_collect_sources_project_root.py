"""Second read root in the central gate ``collect_sources`` (#958, IC-2).

Spec ``docs/specs/2026-12-14-project-roles-958-spec.md``:
- AC-1: a project without ``project-roles:`` and without
  ``.meta-config/agents/`` produces the identical overrides map.
- AC-5: the two new parameters are keyword-only with default ``None``; only
  the allowed modules (``agent_sync.py`` render path, ``config.py`` strict /
  variable path, ``agents.py`` table and ``subagent_permissions.py`` scan)
  pass ``project_root=``.
- AC-7: collision drop (S1-T4) — a project role never overrides a framework
  stem and the error names both paths.
- AC-8: one-sided declarations are not rendered.

Section S1-T3 covers (a)/(b)/(c) and the project case; S1-T4 adds the
collision and deprecation-order cases.
"""
from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.frontmatter import PLATFORM_DIR, collect_sources  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_ALLOWED_PROJECT_ROOT_CALLS = frozenset({
    "scripts/lib/agent_sync.py",
    "scripts/lib/config.py",
    "scripts/lib/agents.py",
    "scripts/lib/subagent_permissions.py",
})


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(name: str, *, deprecated: bool = False) -> str:
    dep = "deprecated: true\n" if deprecated else ""
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        "description: fixture role\n"
        "tools: Read\n"
        f"{dep}"
        "---\n\n"
        f"# {name}\n"
    )


def _project_with_role(
    tmp_path: Path,
    role: str = "auditor",
    *,
    deprecated: bool = False,
    extra_roles: tuple[str, ...] = (),
) -> Path:
    project = tmp_path / "project"
    _write(
        project / ".meta-config" / "agents" / f"{role}.md",
        _template(role, deprecated=deprecated),
    )
    for extra in extra_roles:
        _write(
            project / ".meta-config" / "agents" / f"{extra}.md",
            _template(extra),
        )
    entries = "\n".join(
        f"  {name}:\n    short_desc: {name}"
        for name in (role, *extra_roles)
    )
    _write(
        project / ".meta-config" / "project.yaml",
        f"project:\n  name: fixture\n  prefix: fx\nproject-roles:\n{entries}\n",
    )
    return project


# ---------------------------------------------------------------------------
# S1-T3 — AC-1, AC-5, project case
# ---------------------------------------------------------------------------

def test_project_without_key_or_dir_gives_identical_map(tmp_path: Path):
    project = tmp_path / "empty-project"
    project.mkdir()
    (project / ".meta-config").mkdir()
    _write(project / ".meta-config" / "project.yaml", "project:\n  name: plain\n")

    baseline, baseline_ext = collect_sources(_ROOT, [])
    with_project, project_ext = collect_sources(_ROOT, [], project_root=project)

    assert with_project == baseline
    assert project_ext == baseline_ext


def test_collect_sources_signature_has_keyword_only_project_params():
    sig = inspect.signature(collect_sources)
    params = sig.parameters
    for name in ("project_root", "project_roles"):
        assert name in params, name
        param = params[name]
        assert param.kind is inspect.Parameter.KEYWORD_ONLY, name
        assert param.default is None, name
    # Positional API stays: agent_meta_root, platforms, log.
    assert list(params)[:3] == ["agent_meta_root", "platforms", "log"]
    assert params["log"].default is None


def test_project_root_is_passed_only_by_the_allowed_modules():
    import ast

    offenders = []
    for path in sorted((_ROOT / "scripts").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = (
                func.id if isinstance(func, ast.Name)
                else func.attr if isinstance(func, ast.Attribute)
                else None
            )
            if name != "collect_sources":
                continue
            keyword_names = {kw.arg for kw in node.keywords}
            if not keyword_names & {"project_root", "project_roles"}:
                continue
            rel = path.relative_to(_ROOT).as_posix()
            if rel not in _ALLOWED_PROJECT_ROOT_CALLS:
                offenders.append(rel)
    assert offenders == [], offenders


def test_project_role_is_added_from_the_project_root(tmp_path: Path):
    project = _project_with_role(tmp_path, "auditor")

    overrides, _ = collect_sources(_ROOT, [], project_root=project)

    assert "auditor" in overrides
    source = overrides["auditor"]
    assert source == (project / ".meta-config" / "agents" / "auditor.md").resolve()
    assert not str(source).startswith(str(_ROOT.resolve()))


def test_project_role_without_declaration_is_not_rendered(tmp_path: Path):
    project = _project_with_role(tmp_path, "auditor", extra_roles=("ghost",))
    # Remove just the declaration entry for "ghost" while keeping the file.
    project_yaml = project / ".meta-config" / "project.yaml"
    project_yaml.write_text(
        "project:\n  name: fixture\n  prefix: fx\n"
        "project-roles:\n  auditor:\n    short_desc: auditor\n",
        encoding="utf-8",
    )

    overrides, _ = collect_sources(_ROOT, [], project_root=project)

    assert "auditor" in overrides
    assert "ghost" not in overrides


def test_deprecated_project_template_removes_the_role(tmp_path: Path):
    project = _project_with_role(tmp_path, "auditor", deprecated=True)

    overrides, _ = collect_sources(_ROOT, [], project_root=project)

    assert "auditor" not in overrides


def test_explicit_project_roles_argument_avoids_the_loader(tmp_path: Path):
    project = tmp_path / "project"
    _write(project / ".meta-config" / "agents" / "auditor.md", _template("auditor"))

    overrides, _ = collect_sources(
        _ROOT, [],
        project_root=project,
        project_roles={"auditor": {"short_desc": "explicit"}},
    )

    assert "auditor" in overrides


# ---------------------------------------------------------------------------
# S1-T4 — AC-7 (collision drop), AC-8, deprecation order
# ---------------------------------------------------------------------------

def _framework_developer_path() -> Path:
    return _ROOT / "agents" / "1-generic" / "developer.md"


def test_project_role_with_framework_stem_is_dropped(tmp_path: Path):
    project = _project_with_role(tmp_path, "developer", extra_roles=("auditor",))
    log = SyncLog()

    overrides, _ = collect_sources(_ROOT, [], log=log, project_root=project)

    assert overrides["developer"] == _framework_developer_path()
    project_path = (project / ".meta-config" / "agents" / "developer.md").resolve()
    assert project_path not in overrides.values()
    # No abort: the second, non-colliding project role is still rendered.
    assert "auditor" in overrides
    errors = [line for line in log.errors if "project-role" in line]
    assert len(errors) == 1, log.errors
    assert "agents/1-generic/developer.md" in errors[0]
    assert ".meta-config/agents/developer.md" in errors[0]


def test_extension_signal_collision_is_dropped(tmp_path: Path):
    meta = tmp_path / "meta"
    _write(meta / "agents" / "3-project" / "auditor-ext.md", _template("auditor-ext"))
    project = _project_with_role(tmp_path, "auditor")
    log = SyncLog()

    overrides, known_ext = collect_sources(
        meta, [], log=log, project_root=project
    )

    assert known_ext == {"auditor"}
    assert "auditor" not in overrides
    errors = [line for line in log.errors if "project-role" in line]
    assert len(errors) == 1, log.errors
    assert ".meta-config/agents/auditor.md" in errors[0]


def test_deprecated_project_template_with_framework_stem_is_not_a_collision(
    tmp_path: Path,
):
    project = _project_with_role(tmp_path, "developer", deprecated=True)
    log = SyncLog()

    overrides, _ = collect_sources(_ROOT, [], log=log, project_root=project)

    assert overrides["developer"] == _framework_developer_path()
    assert log.errors == []
