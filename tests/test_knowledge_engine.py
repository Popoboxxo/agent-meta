"""Tests for scripts/lib/knowledge.py — Knowledge Engine Phase A scaffolding helpers."""
import json
import os
import shutil
from pathlib import Path

import pytest

from scripts.lib.delegation_table import get_active_agents_data
from scripts.lib.knowledge import (
    DOMAIN_CONCEPT_TYPES,
    generate_initial_index,
    generate_initial_log,
    generate_schema,
)

from tests.timeouts import SYNC_VALIDATE_TIMEOUT

_AGENT_META_ROOT = Path(__file__).resolve().parent.parent

# --- repo-copy helpers ------------------------------------------------------
#
# `test_self_hosting_sync_with_knowledge_engine_enabled` copies the whole repo.
# That copy used to grow without bound and took the host disk down twice
# (16 GB / 432,138 entries on 2026-09-20; 13 GB in /var/tmp on 2026-09-19):
#
#   1. pytest's basetemp may live INSIDE the repo (e.g. `--basetemp=.tmp/pyt`).
#      The copy destination then sits inside the copied tree, so `copytree`
#      copies its own output back into itself — unbounded recursion.
#   2. `shutil.copytree` defaults to `symlinks=False`, which *follows* symlinks.
#      pytest maintains `<basetemp>/pytest-current` -> `pytest-<n>`, so the
#      clone ended up holding a self-referential symlink chain.
#
# Fix, in order of importance:
#   * never copy `.tmp` (the sanctioned scratch sink, inside the copy root),
#     plus the other local-only trees (`.venv`, `graphify-out`, `.opencode`, ...);
#   * copy symlinks as symlinks (`symlinks=True`);
#   * fail loud when the destination would land inside a copied subtree.
_COPY_IGNORE = (
    ".git",
    "__pycache__",
    "*.pyc",
    ".superpowers",
    "external",
    ".tmp",
    ".venv",
    ".pytest_cache",
    "node_modules",
    "graphify-out",
    ".opencode",
)

#: Top-level entries the copy skips on purpose — used by the fail-loud guard.
_COPY_IGNORED_TOP_LEVEL = frozenset(
    name for name in _COPY_IGNORE if not name.startswith("*") and "/" not in name
)


def _is_within(path, root):
    """Python 3.8-compatible stand-in for ``Path.is_relative_to`` (3.9+)."""
    path = Path(path).resolve()
    root = Path(root).resolve()
    return path == root or root in path.parents


def _assert_copy_dest_is_safe(src, dest):
    """Fail loud if ``dest`` would be copied back into itself.

    A destination under an ignored top-level entry (``.tmp``) is safe, because
    that subtree is never copied. Anything else inside the source is not.

    Deliberately ``raise`` instead of a bare ``assert``: ``python -O`` strips
    assertions, which would turn this guard into a silent fail-open.
    """
    if not _is_within(dest, src):
        return
    rel = Path(dest).resolve().relative_to(Path(src).resolve())
    if not rel.parts or rel.parts[0] not in _COPY_IGNORED_TOP_LEVEL:
        raise AssertionError(
            f"refusing to copy {src} into {dest}: the destination is inside the "
            f"copied source tree but not under an ignored path, so copytree "
            f"would recurse without bound. Put pytest's basetemp outside the "
            f"repo (e.g. --basetemp=\"<PYTEST_BASETEMP>\", the value sync.py "
            f"resolves) or under one of "
            f"{sorted(_COPY_IGNORED_TOP_LEVEL)}."
        )


def _copy_repo_tree(src, dest):
    """Copy a repo tree for self-hosting tests; never follows symlinks."""
    _assert_copy_dest_is_safe(src, dest)
    shutil.copytree(
        src, dest,
        ignore=shutil.ignore_patterns(*_COPY_IGNORE),
        symlinks=True,
    )
    return dest


# ---------------------------------------------------------------------------
# DOMAIN_CONCEPT_TYPES
# ---------------------------------------------------------------------------

def test_domain_concept_types_has_all_domains():
    assert set(DOMAIN_CONCEPT_TYPES.keys()) == {
        "research", "personal", "business", "book", "internal-docs", "technical", "custom",
    }


def test_domain_concept_types_values_are_nonempty_lists():
    for types in DOMAIN_CONCEPT_TYPES.values():
        assert isinstance(types, list)
        assert len(types) >= 1
        for t in types:
            assert isinstance(t, str)


# ---------------------------------------------------------------------------
# generate_schema() — one case per domain
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("domain", ["research", "personal", "business", "book", "internal-docs", "custom"])
def test_generate_schema_renders_domain_and_concept_types(domain):
    rendered = generate_schema(domain, "my-bundle", _AGENT_META_ROOT)
    assert domain in rendered
    for concept_type in DOMAIN_CONCEPT_TYPES[domain]:
        assert f"- {concept_type}" in rendered
    assert "{{KNOWLEDGE_DOMAIN}}" not in rendered
    assert "{{KNOWLEDGE_CONCEPT_TYPES}}" not in rendered
    assert "my-bundle" in rendered
    assert "{{KNOWLEDGE_BUNDLE_PATH}}" not in rendered


def test_generate_schema_unknown_domain_raises_value_error():
    with pytest.raises(ValueError, match="Unknown knowledge-engine domain"):
        generate_schema("nonexistent-domain", "knowledge", _AGENT_META_ROOT)


# ---------------------------------------------------------------------------
# generate_initial_index() / generate_initial_log()
# ---------------------------------------------------------------------------

def test_generate_initial_index_has_expected_sections():
    content = generate_initial_index()
    assert "# Knowledge Index" in content
    assert "## Concepts" in content
    assert "## Entities" in content
    assert "## Topics" in content


def test_generate_initial_log_has_expected_sections():
    content = generate_initial_log()
    assert "# Knowledge Log" in content
    assert "## Format" in content
    assert "## Entries" in content


# ---------------------------------------------------------------------------
# _is_role_enabled() — knowledge- prefix branch
# ---------------------------------------------------------------------------

from scripts.lib.frontmatter import _is_role_enabled


def test_knowledge_role_enabled_when_config_true():
    config = {"knowledge-engine": {"enabled": True}}
    assert _is_role_enabled("knowledge-curator", config, _AGENT_META_ROOT) is True


def test_knowledge_role_disabled_when_config_false():
    config = {"knowledge-engine": {"enabled": False}}
    assert _is_role_enabled("knowledge-curator", config, _AGENT_META_ROOT) is False


def test_knowledge_role_disabled_when_config_missing():
    assert _is_role_enabled("knowledge-curator", {}, _AGENT_META_ROOT) is False


def test_knowledge_role_disabled_when_block_present_but_empty():
    assert _is_role_enabled(
        "knowledge-curator", {"knowledge-engine": {}}, _AGENT_META_ROOT
    ) is False


def test_se_role_defaults_to_disabled_from_activation_group():
    """SE follows activation_groups.se.default: false when config is absent."""
    assert _is_role_enabled("se-architect", {}, _AGENT_META_ROOT) is False


def test_non_prefixed_role_always_enabled():
    """Regression: roles without se-/knowledge- prefix are unaffected."""
    assert _is_role_enabled(
        "developer", {"knowledge-engine": {"enabled": False}}, _AGENT_META_ROOT
    ) is True


# ---------------------------------------------------------------------------
# build_variables() — KNOWLEDGE_* injection
# ---------------------------------------------------------------------------

from scripts.lib.config import build_variables

_TEST_REPO_ROOT = Path(__file__).resolve().parent.parent


def _minimal_config(**overrides) -> dict:
    config = {
        "project": {"name": "test-proj", "prefix": "tp", "short": "test-proj"},
        "ai-providers": ["Claude"],
    }
    config.update(overrides)
    return config


def test_build_variables_knowledge_defaults_when_block_absent():
    variables, _ = build_variables(_minimal_config(), _AGENT_META_ROOT)
    assert variables["KNOWLEDGE_ENGINE_ENABLED"] == "false"
    assert variables["KNOWLEDGE_DOMAIN"] == "research"
    assert variables["KNOWLEDGE_BUNDLE_PATH"] == "knowledge"


def test_build_variables_knowledge_enabled_true():
    config = _minimal_config(**{
        "knowledge-engine": {"enabled": True, "domain": "personal", "bundle-path": "kb"},
    })
    variables, _ = build_variables(config, _AGENT_META_ROOT)
    assert variables["KNOWLEDGE_ENGINE_ENABLED"] == "true"
    assert variables["KNOWLEDGE_DOMAIN"] == "personal"
    assert variables["KNOWLEDGE_BUNDLE_PATH"] == "kb"


# ---------------------------------------------------------------------------
# config/project-config.schema.json — knowledge-engine property
# ---------------------------------------------------------------------------

def test_schema_has_knowledge_engine_property():
    schema_path = _AGENT_META_ROOT / "config" / "project-config.schema.json"
    with schema_path.open(encoding="utf-8") as f:
        schema = json.load(f)
    ke_schema = schema["properties"]["knowledge-engine"]
    assert ke_schema["type"] == "object"
    assert ke_schema["properties"]["enabled"]["type"] == "boolean"
    assert ke_schema["properties"]["enabled"]["default"] is False
    assert set(ke_schema["properties"]["domain"]["enum"]) == set(DOMAIN_CONCEPT_TYPES.keys())
    assert ke_schema["properties"]["bundle-path"]["type"] == "string"


def test_self_hosting_project_yaml_has_knowledge_engine_block():
    import yaml
    project_yaml_path = _AGENT_META_ROOT / ".meta-config" / "project.yaml"
    with project_yaml_path.open(encoding="utf-8") as f:
        project_config = yaml.safe_load(f)
    assert project_config["knowledge-engine"]["enabled"] is True
    assert project_config["knowledge-engine"]["domain"] in DOMAIN_CONCEPT_TYPES


def test_build_variables_knowledge_derived_paths():
    config = _minimal_config(**{
        "knowledge-engine": {"enabled": True, "domain": "research", "bundle-path": "kb"},
    })
    variables, _ = build_variables(config, _AGENT_META_ROOT)
    assert variables["KNOWLEDGE_SCHEMA_PATH"] == "kb/schema.md"
    assert variables["KNOWLEDGE_WIKI_DIR"] == "kb/wiki"
    assert variables["KNOWLEDGE_SOURCES_DIR"] == "kb/sources"


def test_build_variables_knowledge_derived_paths_default_bundle():
    variables, _ = build_variables(_minimal_config(), _AGENT_META_ROOT)
    assert variables["KNOWLEDGE_SCHEMA_PATH"] == "knowledge/schema.md"
    assert variables["KNOWLEDGE_WIKI_DIR"] == "knowledge/wiki"
    assert variables["KNOWLEDGE_SOURCES_DIR"] == "knowledge/sources"


# ---------------------------------------------------------------------------
# config/role-defaults.yaml — 7 knowledge-* roles
# ---------------------------------------------------------------------------

from scripts.lib.roles import load_roles_config


def test_role_defaults_has_seven_knowledge_roles():
    roles_cfg = load_roles_config(_AGENT_META_ROOT)
    roles = roles_cfg["roles"]
    expected = {
        "knowledge-curator", "knowledge-ingestor", "knowledge-querier",
        "knowledge-linter", "knowledge-indexer", "knowledge-gardener", "knowledge-migrator",
    }
    assert expected.issubset(roles.keys())
    for name in expected:
        assert roles[name]["group"] == "knowledge"
        assert roles[name]["workflow_tier"] == "optional"
        assert "conditional" not in roles[name]


def test_knowledge_indexer_has_routing_keywords():
    from scripts.lib.routing_source import load_routed_roles

    indexer = load_routed_roles(_AGENT_META_ROOT)["knowledge-indexer"]
    keywords = indexer["routing"]["triggers"]
    assert "Index aktualisieren" in keywords
    assert indexer["routing"]["orchestrator_only"] is True


def test_knowledge_roles_pass_schema_validation():
    import sys
    import subprocess
    # Hang guard only: --validate runs the repo-wide consistency suite
    # (see tests/timeouts.py for why 60 s was not enough on CI).
    result = subprocess.run(  # noqa: PLW1510
        [sys.executable, str(_AGENT_META_ROOT / "scripts" / "sync.py"), "--dry-run", "--validate"],
        cwd=_AGENT_META_ROOT, capture_output=True, text=True,
        timeout=SYNC_VALIDATE_TIMEOUT,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# ---------------------------------------------------------------------------
# delegation_table.py — knowledge-* gating in routing tables
# ---------------------------------------------------------------------------

def test_delegation_table_omits_knowledge_roles_when_disabled():
    variables = {"SE_ENABLED": "false", "VALIDATOR_ENABLED": "false", "KNOWLEDGE_ENGINE_ENABLED": "false"}
    table = get_active_agents_data(_AGENT_META_ROOT, {}, variables)
    assert "knowledge-curator" not in [a['name'] for a in table]
    assert "knowledge-migrator" not in [a['name'] for a in table]


def test_delegation_table_includes_knowledge_roles_when_enabled():
    variables = {"SE_ENABLED": "false", "VALIDATOR_ENABLED": "false", "KNOWLEDGE_ENGINE_ENABLED": "true"}
    table = get_active_agents_data(
        _AGENT_META_ROOT,
        {"knowledge-engine": {"enabled": True}},
        variables,
    )
    for role in ["knowledge-curator", "knowledge-ingestor", "knowledge-querier",
                 "knowledge-linter", "knowledge-indexer", "knowledge-gardener", "knowledge-migrator"]:
        assert role in [a['name'] for a in table]


def test_documenter_template_has_knowledge_engine_conditional_block():
    content = (_AGENT_META_ROOT / "agents" / "1-generic" / "documenter.md").read_text(encoding="utf-8")
    assert "{{#if KNOWLEDGE_ENGINE_ENABLED}}" in content
    assert "## Knowledge Engine Dokumentation" in content
    assert "{{KNOWLEDGE_SCHEMA_PATH}}" in content
    assert "NICHT bearbeiten — gehört dem knowledge-curator" in content


def test_knowledge_curator_template_exists_and_has_required_frontmatter():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-curator.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-curator")
    assert "tools:" in content
    assert "- Read" in content
    assert "- Write" in content
    assert "- Agent" in content
    assert "- TodoWrite" in content
    assert "{{KNOWLEDGE_SCHEMA_PATH}}" in content
    assert "{{#if KNOWLEDGE_ENGINE_ENABLED}}" in content


def test_knowledge_ingestor_template_exists_and_documents_okf_frontmatter():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-ingestor.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-ingestor")
    assert "type: <Entity|Concept|Topic|Source Summary" in content
    assert "10-15 Dateien" in content
    assert "knowledge-indexer" in content


def test_knowledge_querier_template_exists_and_forbids_rewriting_pages():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-querier.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-querier")
    assert "Index-First" in content
    assert "schreibt KEINE bestehenden Wiki-Seiten um" in content or "KEINE bestehenden Wiki-Seiten" in content


def test_knowledge_linter_template_exists_and_has_ten_checks():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-linter.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-linter")
    for check in [
        "Widersprüche", "Veraltete Claims", "Orphan-Seiten", "Fehlende Concepts",
        "Kaputte Cross-References", "Datenlücken", "Fehlendes `type`-Frontmatter",
        "Fehlende recommended Frontmatter", "veraltet", "Inkonsistenzen",
    ]:
        assert check in content, f"missing check reference: {check}"


def test_knowledge_indexer_template_exists_and_documents_log_format():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-indexer.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-indexer")
    assert "## \\[YYYY-MM-DD\\]" in content or "## [YYYY-MM-DD]" in content
    assert "Append-only" in content


def test_knowledge_gardener_template_exists_and_forbids_content_changes():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-gardener.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-gardener")
    assert "KEINE inhaltliche Substanz" in content or "keine inhaltliche Substanz" in content
    assert "Tag-Harmonisierung" in content


def test_knowledge_migrator_template_exists_and_has_hard_constraints():
    path = _AGENT_META_ROOT / "agents" / "1-generic" / "knowledge-migrator.md"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\nname: template-knowledge-migrator")
    # Task 1.42 (IC-15 Nr. 23): the hard-constraint table no longer names provider
    # literals (AC-73), so the protected-file references are asserted in their
    # provider-agnostic form that renders to the active provider's paths:
    # {{CONTEXT_FILE}} covers CLAUDE.md / AGENTS.md, and the provider config dirs
    # are referenced generically.
    for protected in [
        "docs/CODEBASE_OVERVIEW.md", "docs/REQUIREMENTS.md",
        "{{CONTEXT_FILE}}", "Provider config directories",
        "VERSION", "LICENSE", "CHANGELOG.md",
    ]:
        assert protected in content, f"missing protected-file reference: {protected}"
    assert "NIEMALS migrieren" in content or "NIEMALS anfassen" in content
    assert "kopiert immer, verschiebt nie" in content or "KOPIERE (nicht verschiebe" in content
    assert "expliziten Freigabe" in content or "expliziter Freigabe" in content or "User-Freigabe" in content


# ---------------------------------------------------------------------------
# Full self-hosting integration — sync.py end-to-end with knowledge-engine on
# ---------------------------------------------------------------------------

def test_schema_knowledge_engine_has_phase_c_properties():
    import json
    from pathlib import Path
    schema_path = Path(__file__).parent.parent / "config" / "project-config.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    ke_props = schema["properties"]["knowledge-engine"]["properties"]
    for field in ("sources-dir", "wiki-dir", "schema-language", "okf", "operations", "migration", "search"):
        assert field in ke_props, f"missing knowledge-engine.{field}"
    assert ke_props["okf"]["additionalProperties"] is False
    assert ke_props["operations"]["additionalProperties"] is False
    assert ke_props["operations"]["properties"]["ingest"]["additionalProperties"] is False
    assert ke_props["operations"]["properties"]["query"]["additionalProperties"] is False
    assert ke_props["operations"]["properties"]["lint"]["additionalProperties"] is False
    assert ke_props["migration"]["additionalProperties"] is False
    assert ke_props["migration"]["properties"]["preserve-originals"]["default"] is True
    assert ke_props["migration"]["properties"]["auto-detect-sources"]["default"] is False
    assert ke_props["migration"]["properties"]["clean-duplicates"]["default"] is False
    assert ke_props["search"]["additionalProperties"] is False


def test_self_hosting_sync_with_knowledge_engine_enabled(tmp_path):
    import subprocess

    import yaml

    # Copy the whole repo into a temp dir so we don't mutate the real working tree.
    # `_copy_repo_tree` never copies `.tmp` and never follows symlinks — see the
    # module-level helpers for why both are mandatory.
    dest = tmp_path / "agent-meta-copy"
    _copy_repo_tree(_AGENT_META_ROOT, dest)

    project_yaml_path = dest / ".meta-config" / "project.yaml"
    with project_yaml_path.open(encoding="utf-8") as f:
        project_config = yaml.safe_load(f)
    project_config["knowledge-engine"]["enabled"] = True
    with project_yaml_path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(project_config, f, allow_unicode=True, sort_keys=False)

    # No importable top-level entry point exists in scripts/sync.py (main() reads
    # sys.argv via argparse) — run the real CLI as a subprocess, per the fallback
    # described in the task brief.
    import sys
    result = subprocess.run(  # noqa: PLW1510
        [sys.executable, str(dest / "scripts" / "sync.py")],
        cwd=dest, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    claude_md = (dest / "CLAUDE.md").read_text(encoding="utf-8")
    assert "## Knowledge Engine" in claude_md
    for role in ["knowledge-curator", "knowledge-ingestor", "knowledge-querier",
                 "knowledge-linter", "knowledge-gardener", "knowledge-migrator"]:
        assert f"`{role}`" in claude_md

    for role in ["knowledge-curator", "knowledge-ingestor", "knowledge-querier",
                 "knowledge-linter", "knowledge-indexer", "knowledge-gardener", "knowledge-migrator"]:
        assert (dest / ".claude" / "agents" / f"{role}.md").exists(), f"{role} not generated"


# --- regression: a pytest basetemp must never leak into the repo copy --------

def test_repo_copy_never_leaks_in_repo_basetemp(tmp_path):
    """Regression for the unbounded `.tmp` recursion (2026-09-19/20 incident).

    Reproduces the shape of an in-repo pytest basetemp: a `.tmp/` subtree
    holding `pytest-of-<user>/pytest-<n>/` plus a `pytest-current` symlink.
    The copy destination is kept *outside* the source tree on purpose, so a
    regression fails with an assertion instead of eating the host disk.
    """
    # Fail fast if `.tmp` ever drops out of the ignore set — the copy below
    # would then recurse without bound, which is exactly the incident.
    assert ".tmp" in _COPY_IGNORE
    assert ".tmp" in _COPY_IGNORED_TOP_LEVEL

    src = tmp_path / "src"
    pytest_dir = src / ".tmp" / "pyt" / "pytest-of-x" / "pytest-0" / "test_self_hosting0"
    pytest_dir.mkdir(parents=True)
    (pytest_dir / "scratch.bin").write_bytes(b"x" * 512)
    # pytest's own `pytest-current` pointer — self-referential on purpose.
    (pytest_dir / "pytest-current").symlink_to(pytest_dir, target_is_directory=True)
    (src / "marker.txt").write_text("keep me", encoding="utf-8")

    # A symlink pointing *outside* the source tree: it must be copied as a
    # symlink, never dereferenced. (A self-referential one would hang the test
    # if `symlinks` regressed, so this is the safe probe for that behaviour.)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "payload.txt").write_text("outside", encoding="utf-8")
    (src / "link_outside").symlink_to(outside, target_is_directory=True)

    dest = tmp_path / "clone"
    _copy_repo_tree(src, dest)

    assert (dest / "marker.txt").read_text(encoding="utf-8") == "keep me"
    assert not (dest / ".tmp").exists(), "in-repo basetemp leaked into the copy"
    assert (dest / "link_outside").is_symlink(), "symlinks must not be followed"

    leaked = []
    for root, dirs, files in os.walk(dest, followlinks=False):
        for name in dirs + files:
            if name == "pytest-current" or name.startswith("pytest-of-"):
                leaked.append(os.path.join(root, name))
    assert leaked == [], f"pytest basetemp artifacts leaked into the copy: {leaked}"


def test_repo_copy_fails_loud_when_dest_inside_copied_tree(tmp_path):
    """A destination inside a *copied* subtree must abort, not recurse."""
    src = tmp_path / "src"
    (src / "build").mkdir(parents=True)
    (src / "marker.txt").write_text("x", encoding="utf-8")

    with pytest.raises(AssertionError, match="recurse without bound"):
        _copy_repo_tree(src, src / "build" / "agent-meta-copy")


def test_repo_copy_allows_dest_under_ignored_tmp(tmp_path):
    """An in-repo basetemp under the ignored `.tmp` sink is allowed."""
    src = tmp_path / "src"
    (src / ".tmp").mkdir(parents=True)

    # Must not raise: `.tmp` is never copied, so no recursion is possible.
    _assert_copy_dest_is_safe(src, src / ".tmp" / "pytest-of-x" / "clone")


# ---------------------------------------------------------------------------
# admin-server.py — allowed section set includes knowledge-engine
# ---------------------------------------------------------------------------

def test_admin_server_allows_knowledge_engine_section_write():
    import ast
    from pathlib import Path
    source = Path(__file__).parent.parent / "scripts" / "admin-server.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    found = False
    for node in ast.walk(tree):
        # The writable-section allow-set is a module-level constant (issue
        # #730 / WP3); _write_project_section validates against it instead of
        # holding the literal inline.
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "PROJECT_WRITABLE_SECTIONS":
            found = "knowledge-engine" in ast.dump(node.value)
            break
    assert found, "'knowledge-engine' not found in PROJECT_WRITABLE_SECTIONS"


# ---------------------------------------------------------------------------
# admin-ui.html — routing for /project/knowledge-engine
# ---------------------------------------------------------------------------

def test_admin_ui_has_knowledge_engine_route():
    from pathlib import Path
    html = (Path(__file__).parent.parent / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
    assert '{ route: "/project/knowledge-engine", label: "Knowledge Engine", icon: "🧠" }' in html
    assert 'router.register("/project/knowledge-engine", viewProjectKnowledgeEngine);' in html


# ---------------------------------------------------------------------------
# admin-ui.html — viewProjectKnowledgeEngine() view function (Task 4)
# ---------------------------------------------------------------------------

def test_admin_ui_has_view_project_knowledge_engine_function():
    from pathlib import Path
    html = (Path(__file__).parent.parent / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
    assert "async function viewProjectKnowledgeEngine()" in html
    assert 'const PRESETS = {' in html
    for preset_name in ("research", "personal", "business", "book", "internal-docs", "custom"):
        assert f'{preset_name}: {{' in html or f'"{preset_name}": {{' in html
    assert 'saveProjectSection("knowledge-engine", ke, status)' in html
    assert '"project/knowledge-engine": "project_instance-knowledge_engine",' in html


# ---------------------------------------------------------------------------
# Task 12 — Plan/Spec concept types + okf.auto-index/auto-log semantics
# ---------------------------------------------------------------------------

import sys  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))


def test_internal_docs_contains_plan_and_spec():
    from lib.knowledge import DOMAIN_CONCEPT_TYPES
    types = DOMAIN_CONCEPT_TYPES["internal-docs"]
    assert "plan" in types
    assert "spec" in types


def test_gitkeep_subdirs_contain_plans_and_specs():
    from lib.knowledge import _KNOWLEDGE_GITKEEP_SUBDIRS
    rel = {p.as_posix() for p in _KNOWLEDGE_GITKEEP_SUBDIRS}
    assert "wiki/plans" in rel
    assert "wiki/specs" in rel


def test_auto_flags_false_keep_scaffolded_files(tmp_path):
    from lib.knowledge import sync_knowledge_engine
    from lib.log import SyncLog
    log = SyncLog()
    config = {
        "knowledge-engine": {
            "enabled": True, "domain": "internal-docs", "bundle-path": "knowledge",
            "okf": {"auto-index": False, "auto-log": False},
        }
    }
    sync_knowledge_engine(REPO_ROOT, tmp_path, config, log, dry_run=False)
    # Dateien bleiben nutzbar (weiterhin gescaffoldet) ...
    assert (tmp_path / "knowledge" / "wiki" / "index.md").exists()
    assert (tmp_path / "knowledge" / "wiki" / "log.md").exists()
    # ... aber die automatische Pflege ist aus -> agent-driven.
    infos = " ".join(log.infos)
    assert "agent-driven" in infos


def test_auto_flags_true_keep_scaffolded_files_without_agent_driven_note(tmp_path):
    from lib.knowledge import sync_knowledge_engine
    from lib.log import SyncLog
    log = SyncLog()
    config = {
        "knowledge-engine": {
            "enabled": True, "domain": "internal-docs", "bundle-path": "knowledge",
            "okf": {"auto-index": True, "auto-log": True},
        }
    }
    sync_knowledge_engine(REPO_ROOT, tmp_path, config, log, dry_run=False)
    # Dateien werden auch im true-Fall gescaffoldet ...
    assert (tmp_path / "knowledge" / "wiki" / "index.md").exists()
    assert (tmp_path / "knowledge" / "wiki" / "log.md").exists()
    # ... aber die agent-driven-Notiz wird nur bei auto-*: false emittiert.
    infos = " ".join(log.infos)
    assert "agent-driven" not in infos
