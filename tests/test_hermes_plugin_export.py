"""Managed Hermes plugin writer (issue #800, W0b-T3, IC-2/IC-3/IC-6/IC-12/IC-13).

Covers the project-side writer only: the desired file set, the JSON manifest
contract, role skills from the ActiveSet, and the managed reconciliation
(index, prune, rollback, dry-run, project-file protection, containment).

Runtime claims are out of scope: nothing here asserts that a running Hermes
installation loads the plugin (that is the O19 probe, ``[R-O19]``). The tests
use the real repo as ``agent_meta_root`` with a two-role allowlist, so the
rendered personas are the production rendering, not a mock.

Run: ``python3 -m pytest tests/test_hermes_plugin_export.py -q``
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.active_set import compute_active_set  # noqa: E402
from lib.hermes_plugin import (  # noqa: E402
    CAPABILITY_EXPORT,
    CAPABILITY_ROUTES,
    CAPABILITY_SKILLS,
    HERMES_PLUGIN_NAME,
    MANAGED_INDEX_NAME,
    PLUGIN_MANIFEST_NAME,
    desired_hermes_plugin_files,
    manifest_content_hash,
    sync_hermes_plugin,
)
from lib.log import SyncLog  # noqa: E402
from lib.standalone import render_standalone_agent  # noqa: E402

PLUGIN_ROOT = Path(".hermes") / "plugins" / HERMES_PLUGIN_NAME
PROVIDER_CONFIG = {"plugin_dir": ".hermes/plugins"}

_FULL_FLAGS = {
    CAPABILITY_EXPORT: True,
    CAPABILITY_SKILLS: True,
    CAPABILITY_ROUTES: True,
}


def _config(roles=("developer", "explorer")) -> dict:
    return {
        "agent-meta-version": "2.0.0-beta.17",
        "ai-providers": ["Hermes"],
        "roles": list(roles),
        "variables": {"PROJECT_NAME": "hermes-plugin", "PROJECT_PREFIX": "hp"},
    }


def _active_set(config: dict, project_root: Path):
    return compute_active_set(config, _ROOT, project_root)


def _desired(project_root: Path, config: dict, capabilities: dict, active):
    return desired_hermes_plugin_files(
        project_root, config, PROVIDER_CONFIG, capabilities,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )


def _sync(project_root: Path, config: dict, capabilities: dict, active,
          log: SyncLog | None = None, dry_run: bool = False) -> SyncLog:
    log = log if log is not None else SyncLog()
    sync_hermes_plugin(
        project_root, config, PROVIDER_CONFIG, capabilities, log, dry_run,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )
    return log


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    return root


# ---------------------------------------------------------------------------
# (a) opt-in and file set
# ---------------------------------------------------------------------------


def test_master_flag_off_yields_no_files(project: Path):
    config = _config()
    active = _active_set(config, project)
    assert _desired(project, config, {}, active) == {}

    _sync(project, config, {}, active)
    assert not (project / ".hermes").exists(), (
        "a default run must not create the plugin directory (AC-1)"
    )


def test_master_flag_on_yields_the_documented_file_set(project: Path):
    config = _config()
    active = _active_set(config, project)
    files = _desired(project, config, _FULL_FLAGS, active)

    expected = {
        "plugin.yaml",
        "__init__.py",
        PLUGIN_MANIFEST_NAME,
        "roles/agent-meta-developer/SKILL.md",
        "roles/agent-meta-developer/references/persona.md",
        "roles/agent-meta-explorer/SKILL.md",
        "roles/agent-meta-explorer/references/persona.md",
    }
    assert set(files) == expected
    _sync(project, config, _FULL_FLAGS, active)
    on_disk = {
        path.relative_to(project / PLUGIN_ROOT).as_posix()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    assert on_disk == expected | {MANAGED_INDEX_NAME}


def test_plugin_yaml_is_minimal(project: Path):
    config = _config()
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    text = files["plugin.yaml"].decode("utf-8")
    keys = [line.split(":", 1)[0] for line in text.splitlines() if line.strip()]
    assert keys == [
        "name", "version", "description", "manifest_version", "requires_hermes",
    ]
    assert 'name: agent-meta' in text
    assert 'manifest_version: 2' in text
    assert 'requires_hermes: ">=0.23.6"' in text
    # O19 K7: ``plugin_dir`` is not a Hermes manifest key -- it belongs to
    # ``config/ai-providers.yaml`` only and is ignored (and warned about) by
    # Hermes if it appears in ``plugin.yaml``.
    assert "plugin_dir" not in text


def test_manifest_contract(project: Path):
    config = _config()
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])

    assert manifest["format"] == "agent-meta-hermes-plugin"
    assert manifest["format-version"] == "1.0.0"
    assert manifest["name"] == "agent-meta"
    assert manifest["requires_hermes"] == ">=0.23.6"
    assert manifest["version"] == manifest["agent-meta-version"]
    assert "generated-at" not in manifest, (
        "no timestamp: two syncs must be byte-identical (AC-18)"
    )
    assert manifest["content-hash"] == manifest_content_hash(manifest)
    assert manifest["commands"] == []
    assert manifest["rules"] == []
    assert manifest["hooks"] == []
    assert manifest["mcp"] == []
    assert manifest["project-config"] is None
    assert manifest["flags"] == {
        "skills": True,
        "routes": True,
        "rules": False,
        "hooks": False,
        "mcp": False,
        "project-config": False,
        "commands": False,
        "dashboard": False,
    }

    listed = [entry["path"] for entry in manifest["files"]]
    assert listed == sorted(listed), "files[] must be sorted by path"
    assert PLUGIN_MANIFEST_NAME not in listed, "the manifest never lists itself"
    assert set(listed) == set(files) - {PLUGIN_MANIFEST_NAME}
    for entry in manifest["files"]:
        content = files[entry["path"]]
        assert entry["bytes"] == len(content)
        assert len(entry["sha256"]) == 64

    assert [route["role"] for route in manifest["routes"]] == ["developer", "explorer"]
    assert [skill["name"] for skill in manifest["skills"]] == [
        "agent-meta-developer", "agent-meta-explorer",
    ]
    for route in manifest["routes"]:
        assert route["tier"] in {"nano", "fast", "balanced", "powerful", "max"}


def test_route_tier_is_model_range_clamped(project: Path):
    """A narrow ``model_range`` bracket clamps the abstract route tier."""
    config = _config()
    # The bracket is looked up by the role's size class; the project routing
    # block is the documented override point (role-defaults declares none for
    # `developer`).
    config["routing"] = {"roles": {"developer": {"size_class": "S"}}}
    config["model_range"] = {
        "S": {"min": "nano", "max": "fast"},
        "M": {"min": "nano", "max": "fast"},
        "L": {"min": "nano", "max": "fast"},
        "XL": {"min": "nano", "max": "fast"},
    }
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    assert {route["tier"] for route in manifest["routes"]} <= {"nano", "fast"}


def test_tier_override_wins_over_the_clamp(project: Path):
    config = _config()
    config["model_range"] = {"S": {"min": "nano", "max": "fast"}}
    config["tier-overrides"] = {"developer": "max"}
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    tiers = {route["role"]: route["tier"] for route in manifest["routes"]}
    assert tiers["developer"] == "max"


def test_runtime_tier_mapping_is_not_exported_as_model_id(project: Path):
    config = _config()
    config["delegation"] = {
        "backends": {
            "agent-meta": {
                "tiers": {
                    "balanced": {"model": "vendor-secret-model-9", "provider": "acme"},
                },
            },
        },
    }
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    for path, content in files.items():
        if path.endswith((".json", ".md", ".yaml", ".py")):
            assert "vendor-secret-model-9" not in content.decode("utf-8", "ignore"), path


def test_unknown_role_tier_is_a_loud_error(project: Path):
    from lib.hermes_plugin import resolve_hermes_route_tier
    from lib.errors import SyncError

    with pytest.raises(SyncError):
        resolve_hermes_route_tier("no-such-role", _config(), _ROOT, provider="Hermes")


# ---------------------------------------------------------------------------
# (b) skills and ActiveSet
# ---------------------------------------------------------------------------


def test_skill_frontmatter_and_persona_dual_render(project: Path):
    config = _config()
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    skill = files["roles/agent-meta-developer/SKILL.md"].decode("utf-8")
    assert skill.startswith("---\n")
    assert 'name: "agent-meta-developer"' in skill
    assert "metadata:" in skill
    assert "  hermes:" in skill
    assert "references/persona.md" in skill

    persona = files["roles/agent-meta-developer/references/persona.md"].decode("utf-8")
    standalone = render_standalone_agent("developer", _ROOT)
    assert persona.startswith(standalone.rstrip()), (
        "plugin persona is derived from the standalone rendering (#1706 adds project context)"
    )
    assert "## Project context (agent-meta)" in persona
    assert "- Project: hermes-plugin" in persona
    assert "- Prefix: hp" in persona
    assert "Do not assume or invent secrets" in persona


def test_inactive_role_is_neither_skill_nor_route(project: Path):
    config = _config(roles=("developer",))
    active = _active_set(config, project)
    files = _desired(project, config, _FULL_FLAGS, active)
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    assert [route["role"] for route in manifest["routes"]] == ["developer"]
    assert [skill["role"] for skill in manifest["skills"]] == ["developer"]
    assert not any("agent-meta-explorer" in path for path in files)


def test_skill_flag_off_drops_skills_but_keeps_plugin(project: Path):
    config = _config()
    capabilities = {CAPABILITY_EXPORT: True, CAPABILITY_ROUTES: True}
    files = _desired(project, config, capabilities, _active_set(config, project))
    manifest = json.loads(files[PLUGIN_MANIFEST_NAME])
    assert manifest["skills"] == []
    assert not any(path.startswith("roles/") for path in files)
    assert manifest["flags"]["skills"] is False


def test_component_flag_without_master_is_inert(project: Path):
    config = _config()
    active = _active_set(config, project)
    capabilities = {CAPABILITY_SKILLS: True}
    assert _desired(project, config, capabilities, active) == {}
    log = _sync(project, config, capabilities, active)
    assert any("hermes-plugin-export is off" in line for line in log.warnings), log.warnings
    assert not (project / ".hermes").exists()


# ---------------------------------------------------------------------------
# (c) reconciliation: idempotence, prune, rollback, dry-run
# ---------------------------------------------------------------------------


def test_second_run_is_byte_identical(project: Path):
    config = _config()
    active = _active_set(config, project)
    _sync(project, config, _FULL_FLAGS, active)
    snapshot = {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    log = _sync(project, config, _FULL_FLAGS, active)
    after = {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    assert snapshot == after
    assert not [tag for tag, _ in log.action_targets if tag == "CREATE"]
    assert not [tag for tag, _ in log.action_targets if tag == "UPDATE"]


def test_managed_index_lists_exactly_the_managed_files(project: Path):
    config = _config()
    _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    index = project / PLUGIN_ROOT / MANAGED_INDEX_NAME
    entries = [line for line in index.read_text(encoding="utf-8").splitlines() if line]
    assert entries == sorted(entries)
    assert PLUGIN_MANIFEST_NAME in entries
    assert "roles/agent-meta-developer/SKILL.md" in entries
    on_disk = {
        path.relative_to(project / PLUGIN_ROOT).as_posix()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    assert set(entries) == on_disk - {MANAGED_INDEX_NAME}


def test_removed_role_file_is_deleted_and_directories_pruned(project: Path):
    config = _config()
    _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    explorer_dir = project / PLUGIN_ROOT / "roles" / "agent-meta-explorer"
    assert explorer_dir.is_dir()

    shrunk = _config(roles=("developer",))
    log = _sync(project, shrunk, _FULL_FLAGS, _active_set(shrunk, project))
    assert not explorer_dir.exists(), "the removed role's directory must be pruned"
    assert any(tag == "DELETE" for tag, _ in log.action_targets)


def test_project_owned_file_is_never_overwritten(project: Path):
    config = _config()
    _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    owned = project / PLUGIN_ROOT / "roles" / "agent-meta-developer" / "NOTES.md"
    owned.write_text("project-owned\n", encoding="utf-8")

    log = _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    assert owned.read_text(encoding="utf-8") == "project-owned\n"
    assert any("not managed by agent-meta" in line for line in log.warnings)


def test_project_owned_file_blocks_managed_write(project: Path):
    """A desired path that exists unmanaged is left untouched, with a warning."""
    config = _config()
    target = project / PLUGIN_ROOT / "plugin.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("handwritten\n", encoding="utf-8")

    log = _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    assert target.read_text(encoding="utf-8") == "handwritten\n"
    assert any("not managed by agent-meta" in line for line in log.warnings)


def test_dry_run_writes_and_deletes_nothing(project: Path):
    config = _config()
    active = _active_set(config, project)
    log = _sync(project, config, _FULL_FLAGS, active, dry_run=True)
    assert not (project / ".hermes").exists()
    assert any(tag == "CREATE" for tag, _ in log.action_targets), (
        "a dry run reports what it would create"
    )

    _sync(project, config, _FULL_FLAGS, active)
    snapshot = {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    shrunk = _config(roles=("developer",))
    _sync(project, shrunk, _FULL_FLAGS, _active_set(shrunk, project), dry_run=True)
    after = {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in (project / PLUGIN_ROOT).rglob("*")
        if path.is_file()
    }
    assert snapshot == after, "a dry run must not delete managed files"


def test_master_flag_off_rolls_back_and_is_a_noop_afterwards(project: Path):
    config = _config()
    _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    assert (project / PLUGIN_ROOT).is_dir()

    log = _sync(project, config, {CAPABILITY_EXPORT: False}, _active_set(config, project))
    assert not (project / PLUGIN_ROOT).exists(), (
        "rollback removes the managed plugin root and its index"
    )
    assert any(tag == "DELETE" for tag, _ in log.action_targets)

    again = _sync(project, config, {CAPABILITY_EXPORT: False}, _active_set(config, project))
    assert again.action_targets == [], "the second off-run is a no-op"


def test_managed_index_traversal_entry_is_skipped(project: Path):
    config = _config()
    _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    index = project / PLUGIN_ROOT / MANAGED_INDEX_NAME
    index.write_text(
        index.read_text(encoding="utf-8") + "../escape.md\n",
        encoding="utf-8",
    )
    log = _sync(project, config, _FULL_FLAGS, _active_set(config, project))
    assert not (project / ".hermes" / "plugins" / "escape.md").exists()
    assert any("escapes" in line for line in log.warnings), log.warnings


def test_plugin_dir_escape_is_rejected(project: Path):
    config = _config()
    log = SyncLog()
    sync_hermes_plugin(
        project, config, {"plugin_dir": "../outside"}, _FULL_FLAGS, log, False,
        agent_meta_root=_ROOT, active_set=_active_set(config, project),
        provider="Hermes",
    )
    assert any("unsafe plugin_dir" in line for line in log.warnings), log.warnings
    assert not (project.parent / "outside").exists()


def test_no_active_set_writes_nothing(project: Path):
    config = _config()
    log = SyncLog()
    sync_hermes_plugin(
        project, config, PROVIDER_CONFIG, _FULL_FLAGS, log, False,
        agent_meta_root=_ROOT, active_set=None, provider="Hermes",
    )
    assert any("no ActiveSet" in line for line in log.warnings), log.warnings
    assert not (project / ".hermes").exists()


# ---------------------------------------------------------------------------
# (d) generated shell is real code
# ---------------------------------------------------------------------------


def test_generated_shell_compiles(project: Path, tmp_path: Path):
    import py_compile

    config = _config()
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    shell = tmp_path / "__init__.py"
    shell.write_bytes(files["__init__.py"])
    py_compile.compile(str(shell), doraise=True)


def test_generated_files_contain_no_model_ids(project: Path):
    import re

    config = _config()
    files = _desired(project, config, _FULL_FLAGS, _active_set(config, project))
    pattern = re.compile(r"\b(claude|gpt|gemini|glm|kimi|sonnet|opus|haiku)[- ]?\d", re.I)
    for path, content in files.items():
        if not path.endswith((".json", ".md", ".yaml")):
            continue
        assert not pattern.search(content.decode("utf-8")), path


def test_removed_capability_entry_rolls_back_a_leftover_export(project: Path):
    """Losing the whole capability entry must not leave stale managed files."""
    config = _config()
    active = _active_set(config, project)
    _sync(project, config, _FULL_FLAGS, active)
    assert (project / PLUGIN_ROOT).is_dir()

    log = _sync(project, config, {}, active)
    assert not (project / PLUGIN_ROOT).exists()
    assert any(tag == "DELETE" for tag, _ in log.action_targets)
