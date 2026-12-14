"""Opt-in Antigravity plugin export (issue #1535).

The documented workspace plugin is a directory under ``.agents/plugins/``
defined by a ``plugin.json`` manifest (https://antigravity.google/docs/plugins,
retrieved 2026-11-30). The exporter is capability-gated
(``antigravity-plugin-export``, default off) and managed like every other
artifact:

* default: no plugin directory is created (byte-identical output);
* opt-in: a managed manifest with only documented keys is written, idempotent;
* rollback: turning the flag off removes the managed files but preserves
  project-owned files in the same directory;
* strict reading: only a real bool ``true`` opts in.

Run: python3 -m pytest tests/test_antigravity_plugin_export.py -v
"""
from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.log import SyncLog  # noqa: E402
from lib.plugin_export import (  # noqa: E402
    CAPABILITY_PLUGIN_EXPORT,
    CAPABILITY_PLUGIN_MCP,
    CAPABILITY_PLUGIN_SKILLS,
    MANAGED_INDEX_NAME,
    MANIFEST_NAME,
    PLUGIN_MCP_NAME,
    PLUGIN_SCHEMA_URL,
    PLUGIN_SKILLS_DIR,
    plugin_name,
    sync_plugin_export,
)

_PC = {"plugin_dir": ".agents/plugins"}
_SKILLS_PC = {**_PC, "skills_dir": ".gemini/skills"}
_SKILLS_CAPS = {CAPABILITY_PLUGIN_EXPORT: True, CAPABILITY_PLUGIN_SKILLS: True}
_MCP_PC = {**_PC, "mcp-config": {"committed-file": ".mcp.json"}}
_MCP_CAPS = {CAPABILITY_PLUGIN_EXPORT: True, CAPABILITY_PLUGIN_MCP: True}
_MCP_SERVERS = {
    "zeta": {"command": "zeta-server", "args": ["--flag"]},
    "alpha": {"command": "alpha-server", "env": {"LABEL": "Über"}},
}
_CONFIG = {
    "project": {"name": "Demo Project"},
    "variables": {"PROJECT_DESCRIPTION": "demo customizations"},
}


def _sync(project_root: Path, caps: dict, config: dict | None = None,
          pc: dict | None = None, log: SyncLog | None = None) -> SyncLog:
    log = log or SyncLog()
    sync_plugin_export(
        project_root, config if config is not None else _CONFIG,
        pc if pc is not None else _PC, caps, log, dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )
    return log


def _plugin_dir(project_root: Path) -> Path:
    return project_root / ".agents" / "plugins" / plugin_name(_CONFIG)


def test_default_writes_nothing(tmp_path):
    """AC-1535-2: without opt-in no plugin directory appears."""
    _sync(tmp_path, caps={})

    assert not (tmp_path / ".agents" / "plugins").exists()


@pytest.mark.parametrize("value", [None, 0, 1, "true", "True", "yes", [], {}])
def test_non_bool_flag_never_enables(tmp_path, value):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: value})

    assert not (tmp_path / ".agents" / "plugins").exists()


def test_opt_in_writes_the_documented_manifest(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    manifest_path = _plugin_dir(tmp_path) / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["$schema"] == PLUGIN_SCHEMA_URL
    assert manifest["name"] == "demo-project"
    assert manifest["displayName"] == "Demo Project"
    assert manifest["description"] == "demo customizations"
    assert manifest["version"] == (
        (_REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    )
    # Only documented manifest keys -- no invented fields.
    assert set(manifest) <= {
        "$schema", "name", "displayName", "version", "description",
        "logo", "suggestedPrompts",
    }
    index = _plugin_dir(tmp_path) / MANAGED_INDEX_NAME
    assert index.read_text(encoding="utf-8").split() == [MANIFEST_NAME]


def test_export_is_idempotent(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    manifest_path = _plugin_dir(tmp_path) / MANIFEST_NAME
    before = manifest_path.read_bytes()

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    assert manifest_path.read_bytes() == before
    assert log.actions == []


def test_rollback_removes_managed_files_and_keeps_project_owned(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    owned = plugin_dir / "my-extra-notes.md"
    owned.write_text("project-owned\n", encoding="utf-8")

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not (plugin_dir / MANIFEST_NAME).exists()
    assert not (plugin_dir / MANAGED_INDEX_NAME).exists()
    assert owned.read_text(encoding="utf-8") == "project-owned\n"


def test_rollback_removes_an_otherwise_empty_directory(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not _plugin_dir(tmp_path).exists()


def test_rollback_keeps_agents_plugins_root(tmp_path):
    """F-12: the prune stops at plugin_dir.parent (containment boundary)."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not _plugin_dir(tmp_path).exists()
    plugins_root = tmp_path / ".agents" / "plugins"
    assert plugins_root.is_dir()
    assert list(plugins_root.iterdir()) == []
    assert (tmp_path / ".agents").is_dir()


def test_missing_agent_meta_root_warns_and_keeps_previous_export(tmp_path):
    """F-10/R-3: no reconcile without agent_meta_root -- nothing is removed."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    manifest_path = plugin_dir / MANIFEST_NAME
    index_path = plugin_dir / MANAGED_INDEX_NAME
    manifest_before = manifest_path.read_bytes()
    index_before = index_path.read_bytes()

    log = SyncLog()
    sync_plugin_export(
        tmp_path, _CONFIG, _PC, {CAPABILITY_PLUGIN_EXPORT: True},
        log, dry_run=False, agent_meta_root=None,
    )

    assert any("no agent-meta root" in warning for warning in log.warnings)
    assert manifest_path.read_bytes() == manifest_before
    assert index_path.read_bytes() == index_before
    assert log.actions == []


def test_rollback_never_deletes_outside_the_plugin_dir(tmp_path):
    """Index entries are data: a traversal or absolute path must not delete."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    relative_victim = tmp_path / "relative-victim.txt"
    relative_victim.write_text("keep\n", encoding="utf-8")
    absolute_victim = tmp_path / "absolute-victim.txt"
    absolute_victim.write_text("keep\n", encoding="utf-8")
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"../../../relative-victim.txt\n{absolute_victim}\n", encoding="utf-8",
    )

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert relative_victim.read_text(encoding="utf-8") == "keep\n"
    assert absolute_victim.read_text(encoding="utf-8") == "keep\n"
    assert len(log.warnings) == 2
    assert all("escapes" in warning for warning in log.warnings)


def test_rollback_skips_non_file_index_entries(tmp_path):
    """A directory named by the index is skipped instead of crashing unlink()."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    nested = plugin_dir / "nested-dir"
    nested.mkdir()
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"{MANIFEST_NAME}\nnested-dir\n", encoding="utf-8",
    )

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert nested.is_dir()
    assert not (plugin_dir / MANIFEST_NAME).exists()


def test_project_owned_manifest_is_never_overwritten(tmp_path):
    """A plugin.json without a managed index is hand-authored -- left alone."""
    plugin_dir = _plugin_dir(tmp_path)
    plugin_dir.mkdir(parents=True)
    manifest_path = plugin_dir / MANIFEST_NAME
    manifest_path.write_text('{"name": "hand-made"}\n', encoding="utf-8")

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    assert manifest_path.read_text(encoding="utf-8") == '{"name": "hand-made"}\n'
    assert not (plugin_dir / MANAGED_INDEX_NAME).exists()
    assert len(log.warnings) == 1
    assert "not managed" in log.warnings[0]


def test_unsafe_plugin_dir_is_refused(tmp_path):
    """A plugin_dir escaping the project root writes nothing (safe_path)."""
    project_root = tmp_path / "project"
    project_root.mkdir()

    log = _sync(project_root, caps={CAPABILITY_PLUGIN_EXPORT: True},
                pc={"plugin_dir": "../escape"})

    assert not (tmp_path / "escape").exists()
    assert len(log.warnings) == 1
    assert "unsafe plugin_dir" in log.warnings[0]


def test_rollback_is_idempotent(tmp_path):
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert log.actions == []


def test_no_plugin_dir_is_a_no_op(tmp_path):
    """A surface without the documented plugin directory writes nothing."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc={})

    assert not (tmp_path / ".agents" / "plugins").exists()


def test_dry_run_logs_actions_but_writes_nothing(tmp_path):
    """A dry run reports CREATE/DELETE but touches neither file nor index."""
    log = SyncLog()
    sync_plugin_export(
        tmp_path, _CONFIG, _PC, {CAPABILITY_PLUGIN_EXPORT: True},
        log, dry_run=True, agent_meta_root=_REPO_ROOT,
    )

    assert any("[CREATE" in action for action in log.actions)
    assert not (tmp_path / ".agents").exists()

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    manifest_path = plugin_dir / MANIFEST_NAME
    index_path = plugin_dir / MANAGED_INDEX_NAME
    manifest_before = manifest_path.read_bytes()
    index_before = index_path.read_bytes()

    log = SyncLog()
    sync_plugin_export(
        tmp_path, _CONFIG, _PC, {CAPABILITY_PLUGIN_EXPORT: False},
        log, dry_run=True, agent_meta_root=_REPO_ROOT,
    )

    assert any("[DELETE" in action for action in log.actions)
    assert manifest_path.read_bytes() == manifest_before
    assert index_path.read_bytes() == index_before


def test_index_lists_every_managed_file(tmp_path):
    """The index is the exact newline-separated set of managed files."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    index_path = _plugin_dir(tmp_path) / MANAGED_INDEX_NAME

    assert index_path.read_text(encoding="utf-8") == f"{MANIFEST_NAME}\n"

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    # A second run rewrites the same set -- no duplicated line.
    assert index_path.read_text(encoding="utf-8") == f"{MANIFEST_NAME}\n"


def test_rollback_prunes_only_managed_parent_chains(tmp_path):
    """Only parent chains of removed managed files are pruned, never foreign dirs."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    nested = plugin_dir / "skills" / "demo" / "SKILL.md"
    nested.parent.mkdir(parents=True)
    nested.write_text("skill body\n", encoding="utf-8")
    foreign_empty = plugin_dir / "keep-empty"
    foreign_empty.mkdir()
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"{MANIFEST_NAME}\nskills/demo/SKILL.md\n", encoding="utf-8",
    )

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not (plugin_dir / "skills").exists()
    assert foreign_empty.is_dir()
    assert not (plugin_dir / MANIFEST_NAME).exists()
    assert not (plugin_dir / MANAGED_INDEX_NAME).exists()


# --- skills component (PE-03) ---------------------------------------------


def _write_multi_file_skill(project_root: Path, name: str = "demo-skill") -> Path:
    """A skill with a nested script, a reference and a SKILL.md."""
    skill = project_root / ".gemini" / "skills" / name
    (skill / "scripts").mkdir(parents=True)
    (skill / "references").mkdir()
    (skill / "SKILL.md").write_text("# demo skill\n", encoding="utf-8")
    (skill / "scripts" / "run.sh").write_text(
        "#!/bin/sh\necho hi\n", encoding="utf-8",
    )
    (skill / "references" / "x.md").write_text("reference\n", encoding="utf-8")
    return skill


def _skill_target(project_root: Path, name: str = "demo-skill") -> Path:
    return _plugin_dir(project_root) / PLUGIN_SKILLS_DIR / name


def test_skills_flag_off_bundles_nothing(tmp_path):
    """(a) Default: the export writes the manifest only, never skills/."""
    _write_multi_file_skill(tmp_path)

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc=_SKILLS_PC)

    plugin_dir = _plugin_dir(tmp_path)
    assert not (plugin_dir / PLUGIN_SKILLS_DIR).exists()
    assert (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ) == f"{MANIFEST_NAME}\n"


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_non_bool_skills_flag_never_bundles(tmp_path, value):
    """(strict) Only a real bool true opts the skills bundle in."""
    _write_multi_file_skill(tmp_path)

    _sync(
        tmp_path,
        caps={CAPABILITY_PLUGIN_EXPORT: True, CAPABILITY_PLUGIN_SKILLS: value},
        pc=_SKILLS_PC,
    )

    assert not (_plugin_dir(tmp_path) / PLUGIN_SKILLS_DIR).exists()


def test_skills_bundle_copies_multi_file_skill(tmp_path):
    """(b)+(c) Every skill file is copied and indexed, multi-file included."""
    skill = _write_multi_file_skill(tmp_path)

    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    target = _skill_target(tmp_path)
    for rel in ("SKILL.md", "scripts/run.sh", "references/x.md"):
        assert (target / rel).read_bytes() == (skill / rel).read_bytes()
    index = (_plugin_dir(tmp_path) / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert index == sorted([
        MANIFEST_NAME,
        f"{PLUGIN_SKILLS_DIR}/demo-skill/SKILL.md",
        f"{PLUGIN_SKILLS_DIR}/demo-skill/references/x.md",
        f"{PLUGIN_SKILLS_DIR}/demo-skill/scripts/run.sh",
    ])


def test_skills_bundle_skips_managed_index(tmp_path):
    """The workspace provenance index is not skill payload."""
    _write_multi_file_skill(tmp_path)
    index_file = tmp_path / ".gemini" / "skills" / MANAGED_INDEX_NAME
    index_file.write_text("something\n", encoding="utf-8")

    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    plugin_dir = _plugin_dir(tmp_path)
    assert not (plugin_dir / PLUGIN_SKILLS_DIR / MANAGED_INDEX_NAME).exists()
    index = (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert all(not line.endswith(MANAGED_INDEX_NAME) for line in index)
    assert f"{PLUGIN_SKILLS_DIR}/demo-skill/SKILL.md" in index


def test_skills_bundle_is_idempotent(tmp_path):
    """(d) A second run with unchanged sources has no actions."""
    _write_multi_file_skill(tmp_path)
    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    assert log.actions == []


def test_skills_partial_rollback_keeps_manifest(tmp_path):
    """(e) Turning skills off removes skills/ only: manifest stays indexed."""
    _write_multi_file_skill(tmp_path)
    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc=_SKILLS_PC)

    plugin_dir = _plugin_dir(tmp_path)
    assert (plugin_dir / MANIFEST_NAME).is_file()
    assert not (plugin_dir / PLUGIN_SKILLS_DIR).exists()
    assert (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ) == f"{MANIFEST_NAME}\n"


def test_skills_flag_without_export_warns_and_rolls_back(tmp_path):
    """(f) Skills without the export flag warn and roll the export back."""
    _write_multi_file_skill(tmp_path)
    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    log = _sync(
        tmp_path, caps={CAPABILITY_PLUGIN_SKILLS: True}, pc=_SKILLS_PC,
    )

    assert not _plugin_dir(tmp_path).exists()
    assert len(log.warnings) == 1
    assert CAPABILITY_PLUGIN_SKILLS in log.warnings[0]
    assert CAPABILITY_PLUGIN_EXPORT in log.warnings[0]


@pytest.mark.parametrize("pc", [_PC, {**_PC, "skills_dir": ""}])
def test_skills_bundle_without_skills_dir_is_silent(tmp_path, pc):
    """(g) Missing or empty skills_dir: no skills/, no warning."""
    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=pc)

    assert not (_plugin_dir(tmp_path) / PLUGIN_SKILLS_DIR).exists()
    assert log.warnings == []


def test_skills_bundle_copies_binary_and_exec_bit(tmp_path):
    """(h)+(i) Binary content is byte-exact and the exec bit survives."""
    skill = tmp_path / ".gemini" / "skills" / "tool-skill"
    skill.mkdir(parents=True)
    blob = bytes(range(256))
    (skill / "asset.bin").write_bytes(blob)
    script = skill / "run.sh"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)

    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    target = _skill_target(tmp_path, "tool-skill")
    assert (target / "asset.bin").read_bytes() == blob
    assert stat.S_IMODE((target / "run.sh").stat().st_mode) == 0o755


def test_skills_bundle_skips_symlink(tmp_path):
    """(j) A symlink is skipped with a warning, its target is not copied."""
    skill = tmp_path / ".gemini" / "skills" / "link-skill"
    skill.mkdir(parents=True)
    real = skill / "real.txt"
    real.write_text("real\n", encoding="utf-8")
    (skill / "link.txt").symlink_to(real)

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    target = _skill_target(tmp_path, "link-skill")
    assert (target / "real.txt").is_file()
    assert not (target / "link.txt").exists()
    assert any("symlink" in warning for warning in log.warnings)


# --- MCP component (PE-04) ------------------------------------------------


def _write_mcp_source(project_root: Path, content, name: str = ".mcp.json") -> Path:
    """The committed MCP file as the provider writes it (JSON or raw text)."""
    path = project_root / name
    text = content if isinstance(content, str) else json.dumps(content, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def _mcp_target(project_root: Path) -> Path:
    return _plugin_dir(project_root) / PLUGIN_MCP_NAME


def test_mcp_flag_off_bundles_nothing(tmp_path):
    """(a) Default: the export writes the manifest only, never mcp_config.json."""
    _write_mcp_source(tmp_path, {"mcpServers": _MCP_SERVERS})

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc=_MCP_PC)

    plugin_dir = _plugin_dir(tmp_path)
    assert not (plugin_dir / PLUGIN_MCP_NAME).exists()
    assert (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ) == f"{MANIFEST_NAME}\n"


def test_mcp_bundle_writes_only_mcp_servers(tmp_path):
    """(b) Only the top-level mcpServers dict is exported, deterministically."""
    _write_mcp_source(
        tmp_path,
        {"mcpServers": _MCP_SERVERS, "theme": "dark", "mcpTimeout": 30},
    )

    _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    text = _mcp_target(tmp_path).read_text(encoding="utf-8")
    assert text == (
        json.dumps(
            {"mcpServers": _MCP_SERVERS},
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n"
    )
    assert "Über" in text  # ensure_ascii=False keeps the umlaut
    assert text.index('"alpha"') < text.index('"zeta"')  # sort_keys
    assert set(json.loads(text)) == {"mcpServers"}  # no settings keys
    index = (_plugin_dir(tmp_path) / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert index == sorted([MANIFEST_NAME, PLUGIN_MCP_NAME])


def test_mcp_bundle_is_idempotent(tmp_path):
    """(c) A second run with an unchanged source has no actions."""
    _write_mcp_source(tmp_path, {"mcpServers": _MCP_SERVERS})
    _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)
    before = _mcp_target(tmp_path).read_bytes()

    log = _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    assert _mcp_target(tmp_path).read_bytes() == before
    assert log.actions == []


def test_mcp_partial_rollback_keeps_manifest(tmp_path):
    """(d) Turning MCP off removes only mcp_config.json: manifest stays indexed."""
    _write_mcp_source(tmp_path, {"mcpServers": _MCP_SERVERS})
    _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True}, pc=_MCP_PC)

    plugin_dir = _plugin_dir(tmp_path)
    assert (plugin_dir / MANIFEST_NAME).is_file()
    assert not (plugin_dir / PLUGIN_MCP_NAME).exists()
    assert (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ) == f"{MANIFEST_NAME}\n"


def test_mcp_bundle_missing_source_warns(tmp_path):
    """(e) A configured but absent committed file warns and writes nothing."""
    log = _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    assert not _mcp_target(tmp_path).exists()
    assert len(log.warnings) == 1
    assert ".mcp.json" in log.warnings[0]


@pytest.mark.parametrize(
    "pc",
    [
        _PC,
        {**_PC, "mcp-config": {}},
        {**_PC, "mcp-config": {"committed-file": ""}},
    ],
)
def test_mcp_bundle_without_source_option_is_silent(tmp_path, pc):
    """No committed-file option: no mcp_config.json and no warning."""
    log = _sync(tmp_path, caps=_MCP_CAPS, pc=pc)

    assert not _mcp_target(tmp_path).exists()
    assert log.warnings == []


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        {"other": 1},
        {"mcpServers": ["not", "a", "dict"]},
        [],
    ],
)
def test_mcp_bundle_invalid_json_warns(tmp_path, content):
    """(f) Invalid JSON or no mcpServers object: warning, no file, no traceback."""
    _write_mcp_source(tmp_path, content)

    log = _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    assert not _mcp_target(tmp_path).exists()
    assert len(log.warnings) == 1


def test_mcp_bundle_empty_servers_writes_nothing(tmp_path):
    """(h) An empty mcpServers dict never writes an empty plugin artifact."""
    _write_mcp_source(tmp_path, {"mcpServers": {}})

    log = _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    assert not _mcp_target(tmp_path).exists()
    assert len(log.warnings) == 1
    assert "mcpServers" in log.warnings[0]


def test_project_owned_mcp_file_is_never_overwritten(tmp_path):
    """(g) mcp_config.json without a managed index is hand-authored -- left alone."""
    _write_mcp_source(tmp_path, {"mcpServers": _MCP_SERVERS})
    plugin_dir = _plugin_dir(tmp_path)
    plugin_dir.mkdir(parents=True)
    owned = plugin_dir / PLUGIN_MCP_NAME
    owned.write_text('{"mcpServers": {"hand": {}}}\n', encoding="utf-8")

    log = _sync(tmp_path, caps=_MCP_CAPS, pc=_MCP_PC)

    assert owned.read_text(encoding="utf-8") == '{"mcpServers": {"hand": {}}}\n'
    assert (plugin_dir / MANIFEST_NAME).is_file()
    assert len(log.warnings) == 1
    assert "not managed" in log.warnings[0]
    index = (plugin_dir / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert index == [MANIFEST_NAME]


@pytest.mark.parametrize("value", [None, 0, 1, "true", "True", "yes", [], {}])
def test_non_bool_mcp_flag_never_bundles(tmp_path, value):
    """(strict) Only a real bool true opts the MCP bundle in."""
    _write_mcp_source(tmp_path, {"mcpServers": _MCP_SERVERS})

    _sync(
        tmp_path,
        caps={CAPABILITY_PLUGIN_EXPORT: True, CAPABILITY_PLUGIN_MCP: value},
        pc=_MCP_PC,
    )

    assert not _mcp_target(tmp_path).exists()


def test_project_owned_skill_file_is_never_overwritten(tmp_path):
    """A skill file without a managed index entry is hand-authored -- left alone."""
    _write_multi_file_skill(tmp_path)
    target = _skill_target(tmp_path) / "SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_text("hand-made\n", encoding="utf-8")

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    assert target.read_text(encoding="utf-8") == "hand-made\n"
    assert len(log.warnings) == 1
    assert "not managed" in log.warnings[0]
    index = (_plugin_dir(tmp_path) / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert f"{PLUGIN_SKILLS_DIR}/demo-skill/SKILL.md" not in index
    assert f"{PLUGIN_SKILLS_DIR}/demo-skill/scripts/run.sh" in index


@pytest.mark.parametrize("name", [" leading.md", "trailing.md ", "line\nbreak.md"])
def test_skills_bundle_skips_names_that_cannot_round_trip(tmp_path, name):
    """A name the line-based index cannot represent is skipped with a warning."""
    skill = tmp_path / ".gemini" / "skills" / "odd-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# ok\n", encoding="utf-8")
    (skill / name).write_text("odd\n", encoding="utf-8")

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    target = _skill_target(tmp_path, "odd-skill")
    assert (target / "SKILL.md").is_file()
    assert not (target / name).exists()
    assert any("round-trip" in warning for warning in log.warnings)
    index = (_plugin_dir(tmp_path) / MANAGED_INDEX_NAME).read_text(
        encoding="utf-8",
    ).splitlines()
    assert all(line == line.strip() for line in index)


def test_skills_bundle_propagates_a_mode_only_change(tmp_path):
    """Bytes unchanged but the source exec bit differs -- chmod, one action."""
    skill = tmp_path / ".gemini" / "skills" / "tool-skill"
    skill.mkdir(parents=True)
    script = skill / "run.sh"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)
    _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)
    target = _skill_target(tmp_path, "tool-skill") / "run.sh"
    target.chmod(0o644)

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    assert stat.S_IMODE(target.stat().st_mode) == 0o755
    assert any("mode" in action for action in log.actions)


def test_symlinked_desired_path_is_skipped(tmp_path):
    """A project-owned symlink at a desired path warns and skips, never aborts."""
    _write_multi_file_skill(tmp_path)
    plugin_dir = _plugin_dir(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (plugin_dir / PLUGIN_SKILLS_DIR).mkdir(parents=True)
    (plugin_dir / PLUGIN_SKILLS_DIR / "demo-skill").symlink_to(
        outside, target_is_directory=True,
    )

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    assert not (outside / "SKILL.md").exists()
    assert any("escapes" in warning for warning in log.warnings)
    assert (plugin_dir / MANIFEST_NAME).is_file()


def test_directory_at_a_desired_path_warns_instead_of_crashing(tmp_path):
    """A directory where a desired file belongs is a warning, not a traceback."""
    plugin_dir = _plugin_dir(tmp_path)
    (plugin_dir / MANIFEST_NAME).mkdir(parents=True)
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"{MANIFEST_NAME}\n", encoding="utf-8",
    )

    log = _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})

    assert (plugin_dir / MANIFEST_NAME).is_dir()
    assert any("cannot write" in warning for warning in log.warnings)


def test_file_where_a_parent_directory_belongs_warns(tmp_path):
    """A file blocking a desired parent directory skips that file, no crash."""
    _write_multi_file_skill(tmp_path)
    plugin_dir = _plugin_dir(tmp_path)
    plugin_dir.mkdir(parents=True)
    blocker = plugin_dir / PLUGIN_SKILLS_DIR
    blocker.write_text("blocker\n", encoding="utf-8")

    log = _sync(tmp_path, caps=_SKILLS_CAPS, pc=_SKILLS_PC)

    assert blocker.read_text(encoding="utf-8") == "blocker\n"
    assert any("cannot write" in warning for warning in log.warnings)
    assert (plugin_dir / MANIFEST_NAME).is_file()


def test_dry_run_logs_index_removal_and_directory_prune(tmp_path):
    """A dry-run rollback reports the index removal and the prune it would do."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    index_path = plugin_dir / MANAGED_INDEX_NAME
    manifest_before = (plugin_dir / MANIFEST_NAME).read_bytes()
    index_before = index_path.read_bytes()

    log = SyncLog()
    sync_plugin_export(
        tmp_path, _CONFIG, _PC, {CAPABILITY_PLUGIN_EXPORT: False},
        log, dry_run=True, agent_meta_root=_REPO_ROOT,
    )

    assert index_path.read_bytes() == index_before
    assert (plugin_dir / MANIFEST_NAME).read_bytes() == manifest_before
    targets = [target for _, target in log.action_targets]
    assert any(MANAGED_INDEX_NAME in target for target in targets)
    assert str(plugin_dir.relative_to(tmp_path)) in targets


def test_prune_stops_at_a_non_empty_parent(tmp_path):
    """A parent still holding a project-owned file stops the prune walk."""
    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: True})
    plugin_dir = _plugin_dir(tmp_path)
    nested = plugin_dir / "skills" / "demo" / "SKILL.md"
    nested.parent.mkdir(parents=True)
    nested.write_text("skill body\n", encoding="utf-8")
    kept = nested.parent / "project-owned.txt"
    kept.write_text("keep\n", encoding="utf-8")
    (plugin_dir / MANAGED_INDEX_NAME).write_text(
        f"{MANIFEST_NAME}\nskills/demo/SKILL.md\n", encoding="utf-8",
    )

    _sync(tmp_path, caps={CAPABILITY_PLUGIN_EXPORT: False})

    assert not nested.exists()
    assert kept.read_text(encoding="utf-8") == "keep\n"
    assert (plugin_dir / "skills" / "demo").is_dir()


@pytest.mark.parametrize(
    "module_name",
    ["sync_pipeline.py", "cli_commands.py"],
)
def test_plugin_export_runs_after_every_skills_writer(module_name):
    """Source order pins the export after sync_external_skills_for_provider.

    The plugin bundles the skills tree, so it must run last -- after every
    writer that can write a provider's skills_dir (production and the
    test-repo mirror).
    """
    source = (_REPO_ROOT / "scripts" / "lib" / module_name).read_text(
        encoding="utf-8",
    )

    skills_at = source.index("sync_external_skills_for_provider(")
    plugin_at = source.index("sync_plugin_export(")
    assert skills_at < plugin_at

