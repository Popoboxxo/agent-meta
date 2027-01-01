"""E-23 / PR 4.1: lazy routing detail file (E6, AC-R4).

The compact always-on block carries intent flags only; the full fields
(intents, all examples, priority, size_class, contracts) live in a single
on-demand ``routing-details.md`` referenced by exactly one pointer line.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from scripts.lib.intent_routing import render_routing_detail, routing_detail_pointer
from tests.active_set_render import _prepare, default_config

_PLUGINS = ["graphify", "playwright"]
_OVERRIDE_ROLES = {
    "developer": {"addressability": "name_only", "name_only_reason": "Nur ueber das Team"},
    "tester": {"priority": 70},
}
_PROJECT_ROLE = {
    "short_desc": "checks contracts",
    "model": "balanced",
    "description": "checks contracts",
    "routing": {
        "schema": 1,
        "addressability": "keyword",
        "triggers": ["Vertragsprüfung", "Contract Review"],
        "examples": ["Prüfe den Vertrag auf Lücken."],
    },
    "handoff": {"output_contract": "contract-report"},
}
_SKILL = "reqogniloom-change-manager"


def _seed_fragments(project: Path) -> None:
    """Project role template and a local stand-in for the skill repo (offline)."""
    agents = project / ".meta-config" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "auditor.md").write_text(
        "---\nname: auditor\nversion: 1.0.0\ndescription: project-local auditor\n"
        "tools: Read\n---\n\n# auditor\n",
        encoding="utf-8")
    entry = project / "external" / "ReqogniLoom" / "docs" / "agent-templates" / "change-manager.md"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text("# Change Manager\n\nChange requests.\n", encoding="utf-8")


def _synced_check(project):
    """Sync a default project; return its ``--check`` runner."""
    argv = _prepare(project, default_config(), None)

    def run(*extra):
        return subprocess.run(
            [*argv, *extra], cwd=project, capture_output=True, text=True, timeout=900)

    for extra in ((), ("--check",)):
        result = run(*extra)
        assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    return lambda: run("--check")


def test_stale_routing_details_fails_check(tmp_path):
    run_check = _synced_check(tmp_path)
    detail = tmp_path / ".claude" / "routing-details.md"
    detail.write_text(detail.read_text(encoding="utf-8") + "stale\n", encoding="utf-8")
    result = run_check()
    assert result.returncode == 1
    assert "out of sync" in result.stderr
    assert detail.read_text(encoding="utf-8").endswith("stale\n")


def test_size_class_only_change_fails_check(tmp_path):
    """No model_range: the detail file is the only artefact carrying size_class."""
    run_check = _synced_check(tmp_path)
    path = tmp_path / ".meta-config" / "project.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))   # sync auto-filled it
    config["routing-overrides"] = {"roles": {"tester": {"size_class": "XL"}}}
    path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    result = run_check()
    assert result.returncode == 1
    assert "1 file(s) out of sync" in result.stderr


def test_detail_doc_contains_all_deferred_fields():
    rules = [{
        "agent": "developer",
        "intents": ["implement", "fix"],
        "size_class": "M",
        "priority": 2,
        "keywords": ["Bugfix", "Refactoring"],
        "examples": ["Implementiere Feature X.", "Fixe Bug in cache.py."],
        "output_contract": "dev-result-v1",
        "input_contracts": ["task-spec-v1"],
    }]
    doc = render_routing_detail(rules)
    assert "## developer" in doc
    assert "implement, fix" in doc
    assert "| M |" in doc
    assert "p2" in doc
    assert "Implementiere Feature X." in doc
    assert "Fixe Bug in cache.py." in doc
    assert "dev-result-v1" in doc
    assert "task-spec-v1" in doc


def test_detail_rows_for_not_for_sources_and_orchestrator_only():
    from types import SimpleNamespace

    rule = {
        "agent": "developer",
        "intents": ["fix"],
        "size_class": "M",
        "keywords": ["Bugfix"],
        "examples": ["Fixe X."],
        "orchestrator_only": True,
        "not_for": [{"when": "Bug nur melden", "delegate_to": "feedback"}],
    }
    plain = render_routing_detail(
        [{**rule, "orchestrator_only": False, "not_for": []}],
        model=SimpleNamespace(roles={}, sources={"developer.triggers": "framework"}),
    )
    assert "| not_for | — |" in plain
    assert "| orchestrator_only | false |" in plain
    assert "| sources | triggers: framework |" in plain

    doc = render_routing_detail(
        [rule],
        model=SimpleNamespace(
            roles={},
            sources={"developer.triggers": "framework", "developer.not_for": "override"},
        ),
    )
    assert "| not_for | Bug nur melden > feedback |" in doc
    assert "| orchestrator_only | true |" in doc
    assert "| sources | not_for: override, triggers: framework |" in doc


def test_detail_shows_plugin_source_and_skill_role_row():
    """AC-18/AC-17: plugin provenance and a skill role appear in the detail file."""
    from types import SimpleNamespace

    rules = [
        {"agent": "e2e-tester", "keywords": ["E2E", "Playwright"],
         "examples": ["Prüfe den Login im Browser."]},
        {"agent": "home-organization-specialist", "keywords": ["Gridfinity"],
         "examples": ["Plane ein Raster."]},
    ]
    doc = render_routing_detail(rules, model=SimpleNamespace(
        roles={},
        sources={"e2e-tester.triggers": "framework, plugin:playwright",
                 "home-organization-specialist.triggers": "skill:home-organization"},
    ))
    assert "## home-organization-specialist" in doc
    assert "| sources | triggers: framework, plugin:playwright |" in doc
    assert "| sources | triggers: skill:home-organization |" in doc


def test_detail_pointer_is_single_provider_agnostic_line():
    # The path is derived from the provider's agents_dir (data), never a
    # hardcoded provider name in the template.
    line = routing_detail_pointer("generic/agents")
    assert line.count("\n") == 0
    assert "generic/routing-details.md" in line
    assert "Read" in line
    assert ".claude" not in line


# --- stage 1a acceptance: real syncs (AC-6, AC-8, AC-9) ----------------------
# One module-scoped set of syncs; every test below reads these trees only.

def _sync(project: Path, config: dict) -> None:
    argv = _prepare(project, config, ["Claude", "Opencode"])
    result = subprocess.run(argv, cwd=project, capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]


# sync.log is a run journal (timestamps, skip counts, absolute paths), not output.
def _tree(root: Path, skip: tuple = (".git", ".meta-config", "sync.log")) -> dict:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and not set(p.relative_to(root).parts) & set(skip)}


@pytest.fixture(scope="module")
def stage1a_trees(tmp_path_factory):
    base = tmp_path_factory.mktemp("stage1a")
    plain = default_config()
    plain["plugins"] = list(_PLUGINS)
    reversed_plugins = dict(plain, plugins=list(reversed(_PLUGINS)))
    override = dict(
        plain,
        **{"routing-overrides": {"roles": _OVERRIDE_ROLES}},
        **{"project-roles": {"auditor": _PROJECT_ROLE}},
        **{"external-skills": {_SKILL: {"enabled": True}}},
    )
    trees = {}
    for name, config in (("plain", plain), ("reversed", reversed_plugins), ("override", override)):
        project = base / name
        project.mkdir()
        if name == "override":
            _seed_fragments(project)
        _sync(project, config)
        trees[name] = _tree(project)
    # AC-6 "two syncs": the same input again in the same project directory.
    _sync(base / "plain", plain)
    trees["plain_again"] = _tree(base / "plain")
    return trees


def test_two_syncs_with_the_same_input_are_byte_identical(stage1a_trees):
    assert stage1a_trees["plain_again"] == stage1a_trees["plain"]
    assert len(stage1a_trees["plain"]) > 10


def test_reversed_plugin_order_renders_the_same_bytes(stage1a_trees):
    plain, reversed_order = stage1a_trees["plain"], stage1a_trees["reversed"]
    assert reversed_order == plain


def test_override_does_not_change_dispatcher_or_allowlist_in_plugin(stage1a_trees):
    plain, override = stage1a_trees["plain"], stage1a_trees["override"]
    markers = ("export const AGENT_ALLOWLIST", "export const DISPATCHER_ROLES")
    plugin_files = [path for path, body in plain.items()
                    if any(m.encode() in body for m in markers)]
    assert plugin_files, "no runtime-gate plugin was generated for the opencode provider"
    for path in plugin_files:
        lines = [line for line in plain[path].splitlines() if any(m.encode() in line for m in markers)]
        assert len(lines) == 2, path
        override_lines = [line for line in override[path].splitlines()
                          if any(m.encode() in line for m in markers)]
        assert override_lines == lines, path
    # Non-vacuous: the override really reached the generated output.
    assert override != plain


def test_override_leaves_entry_files_byte_identical(stage1a_trees):
    plain, override = stage1a_trees["plain"], stage1a_trees["override"]
    entry_files = [path for path in ("CLAUDE.md", "AGENTS.md") if path in plain]
    assert entry_files == ["CLAUDE.md", "AGENTS.md"]
    for path in entry_files:
        assert override[path] == plain[path], path
