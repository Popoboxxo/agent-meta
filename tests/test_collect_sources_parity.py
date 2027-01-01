"""Parity + render tests for the central gate ``collect_sources`` (IC-2, S1-T3).

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md``:
- AC-1: on this repository the delegated discovery is **set-equal** to the
  historic flat glob (99 flat templates, minus the ``provider-expert`` wrapper
  and deprecated templates → 98 roles).
- AC-2/AC-5: a domain role is discovered through the gate; on a duplicate stem
  the **flat** file wins, reproducibly.
- AC-4: a domain role is rendered into ``<agents_dir>/<role>.md`` (flat output
  name, D8) plus the generated role table / viz data **without** touching any
  of the 12 call sites (10 files, Anhang A).

The render case is a real ``sync.py --init`` run against a scratch copy of the
framework tree: that keeps the proof end-to-end while leaving this repository
untouched (AC-16: no role file is moved or added here).
"""
from __future__ import annotations

import copy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts.lib.discovery import iter_role_templates
from scripts.lib.frontmatter import WRAPPER_TEMPLATES, collect_sources, is_deprecated_template
from scripts.lib.log import SyncLog
from scripts.lib.providers import registered_provider_names

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GENERIC = Path("agents") / "1-generic"

#: ``collect_sources(`` call sites (spec Anhang A, #820): 12 call sites in 10 files.
_CALL_SITES = {
    "scripts/lib/agent_sync.py": 1,
    "scripts/lib/subagent_permissions.py": 2,
    "scripts/lib/context.py": 1,
    "scripts/lib/viz.py": 1,
    "scripts/lib/meta_optimizer.py": 1,
    "scripts/lib/config.py": 1,
    "scripts/lib/active_set.py": 1,
    "scripts/lib/agents.py": 2,
    "scripts/lib/roles.py": 1,
    "scripts/admin-server.py": 1,
}

_DOMAIN_ROLE = "knowledge-parity-fixture"
_DOMAIN = "knowledge"
_FIXTURE_VERSION = "9.9.9"


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(role: str, version: str = "1.0.0", description: str = "fixture role") -> str:
    return (
        "---\n"
        f"name: {role}\n"
        f'version: "{version}"\n'
        f"description: {description}\n"
        "tools: Read\n"
        "---\n\n"
        f"# {role}\n\nFixture body.\n"
    )


def _fixture_root(root: Path) -> Path:
    """Minimal agent-meta root with one flat and one domain role."""
    generic = root / _GENERIC
    _write(generic / "developer.md", _template("developer"))
    _write(
        generic / _DOMAIN / f"{_DOMAIN_ROLE}.md",
        _template(_DOMAIN_ROLE, version=_FIXTURE_VERSION, description="domain role"),
    )
    return root


def test_historic_flat_expression_is_the_parity_anchor():
    """Documents the expression the delegation must reproduce (AC-1)."""
    generic_dir = _REPO_ROOT / _GENERIC
    flat = {
        f.stem: f
        for f in generic_dir.glob("*.md")
        if not f.name.startswith("_") and f.stem not in WRAPPER_TEMPLATES
    }
    deprecated = {
        role for role, path in flat.items()
        if is_deprecated_template(path.read_text(encoding="utf-8"))
    }
    assert deprecated == set(), (
        "the parity anchor assumes no deprecated flat template today; "
        "extend the expression before adding one"
    )
    assert len(flat) == 98


def test_real_repo_gate_is_set_equal_to_the_historic_expression():
    generic_dir = _REPO_ROOT / _GENERIC
    expected = {
        f.stem: f
        for f in generic_dir.glob("*.md")
        if not f.name.startswith("_") and f.stem not in WRAPPER_TEMPLATES
    }

    overrides, known_ext = collect_sources(_REPO_ROOT, [])

    assert set(overrides) == set(expected)
    assert len(overrides) == 98
    assert known_ext == set()
    for role, path in expected.items():
        assert overrides[role] == path


def test_real_repo_helper_matches_the_gate():
    """``iter_role_templates`` minus wrapper/deprecated == the gate (AC-1)."""
    gate, _ = collect_sources(_REPO_ROOT, [])
    helper = {
        t.role for t in iter_role_templates(_REPO_ROOT)
        if t.role not in WRAPPER_TEMPLATES
        and not is_deprecated_template(t.path.read_text(encoding="utf-8"))
    }
    assert helper == set(gate)


# ---------------------------------------------------------------------------
# Domain discovery through the gate
# ---------------------------------------------------------------------------

def test_domain_role_is_discovered_through_the_gate(tmp_path):
    root = _fixture_root(tmp_path)
    overrides, _ = collect_sources(root, [])

    assert set(overrides) == {"developer", _DOMAIN_ROLE}
    nested = overrides[_DOMAIN_ROLE]
    assert nested == root / _GENERIC / _DOMAIN / f"{_DOMAIN_ROLE}.md"
    assert f'version: "{_FIXTURE_VERSION}"' in nested.read_text(encoding="utf-8")


def test_wrapper_template_stays_base_only_in_domains(tmp_path):
    root = _fixture_root(tmp_path)
    _write(root / _GENERIC / "provider-expert.md", _template("provider-expert"))
    _write(
        root / _GENERIC / _DOMAIN / "provider-expert.md",
        _template("provider-expert"),
    )
    overrides, _ = collect_sources(root, [])
    assert "provider-expert" not in overrides


def test_duplicate_stem_flat_wins_reproducibly(tmp_path):
    root = _fixture_root(tmp_path)
    flat = _write(root / _GENERIC / "developer.md", _template("developer"))
    nested = _write(
        root / _GENERIC / _DOMAIN / "developer.md",
        _template("developer", description="nested duplicate"),
    )

    first, _ = collect_sources(root, [])
    second, _ = collect_sources(root, [])

    assert first["developer"] == flat
    assert second["developer"] == flat
    assert nested.exists()  # the losing file is still reported by the scanner (S4)
    assert first == second


def test_depth_two_role_is_not_gated_but_reported(tmp_path):
    root = _fixture_root(tmp_path)
    _write(root / _GENERIC / "se" / "backend" / "deep.md", _template("deep"))

    log = SyncLog()
    overrides, _ = collect_sources(root, [], log=log)

    assert "deep" not in overrides
    assert any("se/backend" in warning for warning in log.warnings)


def test_call_sites_are_unchanged():
    """AC-4: the 12 consumers keep calling the gate, nobody re-implements it."""
    for rel_path, expected_calls in _CALL_SITES.items():
        text = (_REPO_ROOT / rel_path).read_text(encoding="utf-8")
        assert text.count("collect_sources(") >= expected_calls, rel_path


# ---------------------------------------------------------------------------
# AC-4: render case — a real sync over a scratch framework copy
# ---------------------------------------------------------------------------

def _copy_framework(target: Path) -> Path:
    """Copy the framework tree a sync needs (no ``.git``, no caches)."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ("scripts", "agents", "config", "templates", "snippets", "rules", "commands"):
        shutil.copytree(
            _REPO_ROOT / name,
            target / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    return target


def _add_domain_role(meta_root: Path) -> Path:
    role_file = _write(
        meta_root / _GENERIC / _DOMAIN / f"{_DOMAIN_ROLE}.md",
        _template(_DOMAIN_ROLE, version=_FIXTURE_VERSION, description="domain role"),
    )
    defaults_path = meta_root / "config" / "role-defaults.yaml"
    defaults = yaml.safe_load(defaults_path.read_text(encoding="utf-8"))
    defaults["roles"][_DOMAIN_ROLE] = dict(defaults["roles"]["developer"])
    defaults_path.write_text(
        yaml.safe_dump(defaults, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    manifest_path = meta_root / "config" / "routing" / "manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["roles"][_DOMAIN_ROLE] = copy.deepcopy(manifest["roles"]["developer"])
    manifest_path.write_text(
        yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    return role_file


@pytest.fixture(scope="module")
def rendered_project(tmp_path_factory):
    """Sync one registered provider into a scratch project with a domain role."""
    base = tmp_path_factory.mktemp("collect-parity-render")
    meta_root = _copy_framework(base / "meta")
    _add_domain_role(meta_root)

    provider = registered_provider_names(_REPO_ROOT)[0]  # provider-agnostic: first registry entry
    project = base / "project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        f"ai-providers:\n  - {provider}\n"
        "dod-preset: rapid-prototyping\n"
        # ``knowledge-*`` roles are gated by the knowledge engine (roles.py), so
        # the fixture role of this domain needs the gate on -- the domain folder
        # is orthogonal to activation and must not change it.
        "knowledge-engine:\n  enabled: true\n  domain: internal-docs\n"
        "variables:\n  PROJECT_NAME: parity\n  PROJECT_PREFIX: pa\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [
            sys.executable, str(meta_root / "scripts" / "sync.py"),
            "--config", str(project / ".meta-config" / "project.yaml"), "--init",
        ],
        cwd=project, capture_output=True, text=True, timeout=300,
    )
    return provider, meta_root, project, result


def test_render_case_sync_succeeds(rendered_project):
    provider, _meta_root, _project, result = rendered_project
    assert result.returncode == 0, (
        f"{provider}: sync failed\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}"
    )


def test_render_case_domain_role_gets_a_flat_agent_file(rendered_project):
    """D8: output name stays flat, content comes from the domain template."""
    _provider, _meta_root, project, _result = rendered_project
    targets = [
        p for p in project.rglob(f"agents/{_DOMAIN_ROLE}.md")
        if p.is_file()
    ]
    assert len(targets) == 1, f"expected one agent file, got {targets}"
    text = targets[0].read_text(encoding="utf-8")
    assert f"name: {_DOMAIN_ROLE}" in text
    assert _FIXTURE_VERSION in text


def test_render_case_domain_role_appears_in_the_role_table(rendered_project):
    """context.py path: the role is listed although no consumer was touched.

    Asserted through ``build_agent_table`` on the rendered framework copy: the
    table itself is only written for providers whose context template uses
    ``{{AGENT_TABLE}}``, so asserting the generator (not one provider's file)
    keeps the case provider-agnostic.
    """
    _provider, meta_root, _project, _result = rendered_project

    from scripts.lib.agents import build_agent_table

    table, _unmapped = build_agent_table(
        {"platforms": [], "knowledge-engine": {"enabled": True}}, meta_root
    )
    assert f"| `{_DOMAIN_ROLE}` |" in table


def test_render_case_domain_role_appears_in_viz_data(rendered_project):
    _provider, meta_root, project, _result = rendered_project

    from scripts.lib.viz import build_agent_hierarchy

    hierarchy = build_agent_hierarchy(meta_root, project, {"platforms": [], "ai-providers": []})
    assert _DOMAIN_ROLE in hierarchy
