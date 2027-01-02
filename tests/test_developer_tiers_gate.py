"""AC A8 — ``developer_tiers``-Gate und die ``principal-developer``-Komplemente.

Der Resolver (``resolve_activation_gates``) und die Routing-Menge
(``get_routing_rules``) müssen zwei Zustände kongruent abbilden:

- aktive Gruppe (``config["roles"]`` enthält junior + senior, ``mode: all``):
  ``principal-developer`` liegt in ``target_agents`` **und** im ``name_index``
  (``addressability: name_only`` mit Begründung), erhält aber als ``name_only``-
  Rolle keine Keyword-/Example-Regel.
- inaktive Gruppe (Default ``false``): ``principal-developer`` fehlt in beiden
  Mengen — deckungsgleich mit dem bestehenden ``principal``-Gate-Fall in
  ``tests/test_routing_tool_definitions.py::test_get_routing_rules_includes_role_metadata``.

Dieselbe Komplement-Aussage wird für ``junior-developer`` (ebenfalls in den
``role_patterns`` der Gruppe) mitgeprüft, damit das Gate beide Richtungen
explizit belegt.
"""
from __future__ import annotations

from pathlib import Path

from scripts.lib.delegation_table import get_routing_rules
from scripts.lib.roles import resolve_activation_gates

_AGENT_META_ROOT = Path(".")

_ACTIVE_TIER_CONFIG = {
    "roles": ["junior-developer", "senior-developer", "principal-developer"]
}
_TIER_MEMBERS = ("junior-developer", "principal-developer")


def _assert_developer_tiers_state(config: dict, *, enabled: bool) -> None:
    """Assert the ``developer_tiers`` gate and its routing complement.

    ``config`` is the project config fed to both the resolver and the routing
    builder; ``enabled`` is the expected effective state of the group.
    """
    gates = resolve_activation_gates(_AGENT_META_ROOT, config)
    assert gates["developer_tiers"]["enabled"] is enabled

    rules = get_routing_rules(_AGENT_META_ROOT, config, {})
    target_agents = rules["target_agents"]
    index_agents = [entry["agent"] for entry in rules["name_index"]]

    for role in _TIER_MEMBERS:
        assert (role in target_agents) is enabled, role
        assert (role in index_agents) is enabled, role

    if not enabled:
        return

    entry = next(e for e in rules["name_index"] if e["agent"] == "principal-developer")
    assert entry["addressability"] == "name_only"
    assert entry["name_only_reason"].strip()
    assert not [r for r in rules["rules"] if r["agent"] == "principal-developer"]


def test_developer_tiers_active_includes_principal_developer_as_name_only():
    """Active group: principal is a target/name_index entry but has no rule row."""
    _assert_developer_tiers_state(_ACTIVE_TIER_CONFIG, enabled=True)


def test_developer_tiers_inactive_excludes_principal_developer():
    """Default (inactive) group: principal is absent from targets and name_index."""
    _assert_developer_tiers_state({}, enabled=False)


# --- IC-18 no. 5 / AC-48: tier chain in the rendered prose -------------------

import pytest  # noqa: E402

from tests.active_set_render import (  # noqa: E402
    REPO_ROOT,
    default_config,
    fixture_config,
    section,
    synced_project,
    tiers_on_config,
)
from scripts.lib.routing_manifest import framework_routing_model  # noqa: E402
from scripts.lib.routing_selection import render_matrix  # noqa: E402

_LINE = "`rating: size="

_TIER_ROLES = ("junior-developer", "senior-developer", "principal-developer")
_SECTION4_FIXTURE = (
    REPO_ROOT / "tests" / "fixtures" / "developer-tiers" / "orchestrator-section4-tiers-on.md"
)


@pytest.fixture(scope="module")
def tier_projects(tmp_path_factory):
    return {
        "off-default": synced_project(tmp_path_factory, default_config()),
        "off-p10": synced_project(tmp_path_factory, fixture_config("p10")),
        "on": synced_project(tmp_path_factory, tiers_on_config()),
    }


def _agent(project, role: str) -> str:
    return (project / ".claude" / "agents" / f"{role}.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["off-default", "off-p10"])
def test_tiers_off_orchestrator_names_no_tier_role(tier_projects, name):
    text = _agent(tier_projects[name], "orchestrator")
    leaked = [role for role in _TIER_ROLES if role in text]
    assert leaked == [], f"{name}: orchestrator references inactive tiers {leaked}"


@pytest.mark.parametrize("name", ["off-default", "off-p10"])
def test_tiers_off_developer_names_no_tier_role(tier_projects, name):
    text = _agent(tier_projects[name], "developer")
    leaked = [tier for tier in _TIER_ROLES if tier in text]
    assert leaked == [], f"{name}/developer: references inactive tiers {leaked}"


@pytest.mark.parametrize("name", ["off-default", "off-p10"])
def test_tiers_off_planner_maps_steps_without_tier_roles(tier_projects, name):
    text = _agent(tier_projects[name], "planner")
    # Step mapping and the delegation pattern are gated; the output-guard example
    # ("e.g., `senior-developer`") is a pinned mention (OG-PASS-PLANNER golden).
    assert "(`developer`, `tester`, `requirements`, ...)" in text
    assert "Consistent with the `developer` delegation pattern" in text
    lines = [line for line in text.splitlines() if "senior-developer" in line]
    assert lines == ["  write-out to a write-capable role (e.g., `senior-developer`) via the"]


def test_tiers_off_section4_routes_to_developer(tier_projects):
    text = section(_agent(tier_projects["off-default"], "orchestrator"),
                   "## 4. Developer tier selection", "## 5. ")
    assert "`developer`" in text
    assert "ESCALATE-Card intake" in text


def test_tiers_on_section4_is_byte_identical_to_pre_change(tier_projects):
    text = section(_agent(tier_projects["on"], "orchestrator"),
                   "## 4. Developer tier selection", "## 5. ")
    assert text == _SECTION4_FIXTURE.read_text(encoding="utf-8")


def test_p10_orchestrator_names_no_inactive_concept_role(tier_projects):
    text = _agent(tier_projects["off-p10"], "orchestrator")
    for role in ("concept-specifier", "concept-reviewer", "concept-architect"):
        assert f"`{role}`" not in text, role

def test_tiers_on_orchestrator_shows_the_manifest_matrix_once(tier_projects):
    text = _agent(tier_projects["on"], "orchestrator")
    assert text.count(render_matrix(framework_routing_model(REPO_ROOT))) == 1
    assert text.count(_LINE) == 1 and text.count("_rating.md") == 1
    assert "≤3 files" not in text and "plan-driven.allowed_agents" not in text


@pytest.mark.parametrize("name", ["off-default", "off-p10"])
def test_tiers_off_orchestrator_has_no_rating(tier_projects, name):
    text = _agent(tier_projects[name], "orchestrator")
    assert "every implementation task goes to `developer`" in text
    assert _LINE not in text and "_rating.md" not in text


def test_junior_and_senior_read_the_same_criteria(tier_projects):
    scale = framework_routing_model(REPO_ROOT).complexity
    junior, senior = (_agent(tier_projects["on"], role) for role in ("junior-developer", "senior-developer"))
    raised = {c["ask"] for name in ("C3", "C4") for c in scale["levels"][name]["criteria"]}
    lower = {c["ask"] for name in ("C1", "C2") for c in scale["levels"][name]["criteria"]}
    for text in (junior, senior):
        assert all(text.count(ask) == 1 for ask in raised)
        assert not any(ask in text for ask in lower)
    assert "no version changes" not in junior and "| API/Schema | no changes |" not in junior


def test_rating_file_is_written_next_to_the_selections(tier_projects):
    for project in tier_projects.values():
        found = list(project.rglob("_rating.md"))
        assert len(found) == 1 and (found[0].parent / "_selections.md").is_file()


def test_provider_without_detail_files_gets_short_texts(tmp_path_factory):
    from scripts.lib.providers import load_providers_config
    levels = framework_routing_model(REPO_ROOT).complexity["levels"]
    for provider in load_providers_config(REPO_ROOT):
        project = synced_project(tmp_path_factory, tiers_on_config(), [provider])
        has_file = any(project.rglob("_rating.md"))
        prompts = [path.read_text(encoding="utf-8") for path in project.rglob("*orchestrator*")
                   if path.is_file() and path.suffix in (".md", ".toml")]
        for text in (text for text in prompts if "Developer tier selection" in text):
            assert text.count(_LINE) == text.count("_rating.md") == (1 if has_file else 0), provider
            for name in ("C3", "C4"):
                assert (f"{name}: {levels[name]['short']}" in text) is not has_file, provider


def test_bug_analysis_reports_the_cause():
    text = (REPO_ROOT / "agents/1-generic/bug-feature-analyzer.md").read_text(encoding="utf-8")
    assert "ROOT_CAUSE:" in text.split("<output_contract>")[1]


def test_no_tier_mapping_outside_the_manifest():
    """AC-38: sizes, file counts and classes are mapped to developers only in the manifest."""
    import re
    role = r"(junior|senior|principal)-developer"
    for path in sorted([*(REPO_ROOT / "agents").rglob("*.md"), REPO_ROOT / "config" / "role-defaults.yaml",
                        REPO_ROOT / "rules" / "1-generic" / "spec-plan-workflow.md"]):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(role, line) and re.search(r"[≤<>] ?\d+ (files|Dateien)|\bC[1-4]\b|TASK_SIZE_", line):
                assert "se-" in line or "SE-" in line, f"{path}:{number}: {line.strip()[:120]}"
