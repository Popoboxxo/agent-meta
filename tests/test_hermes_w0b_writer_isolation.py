"""W0b review blockers F1/F2/F3/F5 — writer isolation of the Hermes plugin.

Four defects from the W0b review are pinned here. Each test names the finding
it guards, and the failing state (pre-fix behaviour) is described in the
docstring so a future regression is recognisable:

* **F1 — cross-writer rollback.** ``sync_hermes_plugin()`` runs for every active
  provider. For a non-Hermes provider that declares a ``plugin_dir``
  (Antigravity ``.agents/plugins``, Opencode ``.opencode/plugins``) the writer
  took the "leftover" branch and rolled back ``<plugin_dir>/agent-meta``
  whenever ``.agent-meta-managed`` existed -- deleting another writer's output.
  Fix: the rollback requires an index that proves Hermes ownership
  (``plugin.yaml`` / ``hermes-plugin-manifest.json``).
* **F2 — plugin tree ownership.** The generic writers (``sync_agents_for_provider``,
  routing-details, pipeline-details) wrote ``roles/<role>.md``,
  ``routing-details.md`` and ``pipeline-details/`` into
  ``.hermes/plugins/agent-meta`` even with every plugin flag off. Fix: the
  generic ``agents_dir`` coordinate lives outside the managed plugin tree, so
  that tree only ever carries files the plugin writer itself manages.
* **F3 — ``context_file: null``.** A declared-null context file rendered the
  literal ``None`` into ``{{CONTEXT_FILE}}`` sites.
* **F5 — symlink index entry.** The reconciliation docstring promised that a
  symlink entry is skipped with a warning; the code followed the link instead.

Scope note (unchanged from the W0b tests): nothing here claims a running Hermes
installation loads the plugin (O19, ``[R-O19]``).

Run: ``python3 -m pytest tests/test_hermes_w0b_writer_isolation.py -q``
"""
from __future__ import annotations

import subprocess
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
    PLUGIN_YAML_NAME,
    desired_hermes_plugin_files,
    index_is_hermes_owned,
    sync_hermes_plugin,
)
from lib.log import SyncLog  # noqa: E402

_SYNC = _ROOT / "scripts" / "sync.py"

#: Managed plugin root for the shipped Hermes coordinate.
_HERMES_PLUGIN_ROOT = Path(".hermes") / "plugins" / HERMES_PLUGIN_NAME
#: Generic writer target of the same provider (outside the plugin tree).
_HERMES_AGENTS_DIR = Path(".hermes") / "agents"

_FULL_FLAGS = {
    CAPABILITY_EXPORT: True,
    CAPABILITY_SKILLS: True,
    CAPABILITY_ROUTES: True,
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _config(roles=("developer", "explorer")) -> dict:
    return {
        "agent-meta-version": "2.0.0-beta.17",
        "ai-providers": ["Hermes"],
        "roles": list(roles),
        "variables": {"PROJECT_NAME": "w0b", "PROJECT_PREFIX": "w0"},
    }


def _sync(project_root: Path, capabilities: dict, provider_config: dict,
          provider: str = "Hermes", log: SyncLog | None = None,
          config: dict | None = None) -> SyncLog:
    """Run the Hermes writer the way the sync pipeline calls it."""
    log = log if log is not None else SyncLog()
    config = config or _config()
    active = compute_active_set(config, _ROOT, project_root)
    sync_hermes_plugin(
        project_root, config, provider_config, capabilities, log, False,
        agent_meta_root=_ROOT, active_set=active, provider=provider,
    )
    return log


def _seed_foreign_plugin(project_root: Path, plugin_dir: str) -> Path:
    """A foreign managed plugin directory (``plugin_export`` layout)."""
    plugin = project_root / plugin_dir / HERMES_PLUGIN_NAME
    plugin.mkdir(parents=True)
    (plugin / "plugin.json").write_text('{"name": "agent-meta"}\n', encoding="utf-8")
    (plugin / MANAGED_INDEX_NAME).write_text("plugin.json\n", encoding="utf-8")
    return plugin


def _write_project(project: Path, providers, roles=("developer",)) -> None:
    (project / ".meta-config").mkdir(parents=True, exist_ok=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.17"\n'
        "ai-providers:\n"
        + "".join(f"- {provider}\n" for provider in providers)
        + "dod-preset: rapid-prototyping\n"
        "roles:\n"
        + "".join(f"- {role}\n" for role in roles)
        + "variables:\n  PROJECT_NAME: w0b\n  PROJECT_PREFIX: w0\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)


def _run_sync(project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC),
         "--config", str(project / ".meta-config" / "project.yaml")],
        cwd=project, capture_output=True, text=True, timeout=300,
    )


def _files_under(root: Path) -> set[str]:
    if not root.is_dir():
        return set()
    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# F1 -- a foreign managed plugin directory is never rolled back
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("plugin_dir", [".agents/plugins", ".opencode/plugins"])
def test_foreign_managed_plugin_dir_survives_the_hermes_writer(tmp_path: Path,
                                                              plugin_dir: str):
    """F1: pre-fix this deleted ``<plugin_dir>/agent-meta`` down to nothing.

    The capability dict is the *other* provider's entry: it carries no
    ``hermes-plugin-*`` key, so the writer takes the no-op path -- which must
    not become a rollback of a directory another writer owns.
    """
    plugin = _seed_foreign_plugin(tmp_path, plugin_dir)
    before = _files_under(plugin)

    log = _sync(
        tmp_path,
        capabilities={"antigravity-plugin-export": True},
        provider_config={"plugin_dir": plugin_dir},
        provider="Gemini",
    )

    assert _files_under(plugin) == before, (
        "a foreign managed plugin directory must keep every file"
    )
    assert (plugin / "plugin.json").is_file()
    assert (plugin / MANAGED_INDEX_NAME).read_text(encoding="utf-8") == "plugin.json\n"
    assert not [target for tag, target in log.action_targets if tag == "DELETE"], (
        f"no DELETE action may be recorded for a foreign tree: {log.actions}"
    )


def test_index_ownership_gate_requires_a_hermes_artifact(tmp_path: Path):
    """F1: only a Hermes-only file in the index proves ownership."""
    plugin = _seed_foreign_plugin(tmp_path, ".agents/plugins")
    index = plugin / MANAGED_INDEX_NAME

    assert index_is_hermes_owned(index) is False

    (plugin / PLUGIN_YAML_NAME).write_text("name: agent-meta\n", encoding="utf-8")
    index.write_text(f"{PLUGIN_YAML_NAME}\n", encoding="utf-8")
    assert index_is_hermes_owned(index) is True

    (plugin / PLUGIN_MANIFEST_NAME).write_text("{}\n", encoding="utf-8")
    index.write_text(f"roles/x/SKILL.md\n{PLUGIN_MANIFEST_NAME}\n", encoding="utf-8")
    assert index_is_hermes_owned(index) is True


def test_hermes_leftover_is_rolled_back_when_the_index_proves_ownership(tmp_path: Path):
    """F1 must not disable the documented rollback of an own leftover export."""
    plugin = _HERMES_PLUGIN_ROOT
    root = tmp_path / plugin
    (root / "roles" / "agent-meta-developer").mkdir(parents=True)
    (root / PLUGIN_YAML_NAME).write_text("name: agent-meta\n", encoding="utf-8")
    skill = root / "roles" / "agent-meta-developer" / "SKILL.md"
    skill.write_text("---\nname: agent-meta-developer\n---\n", encoding="utf-8")
    (root / MANAGED_INDEX_NAME).write_text(
        f"{PLUGIN_YAML_NAME}\nroles/agent-meta-developer/SKILL.md\n",
        encoding="utf-8",
    )

    log = _sync(tmp_path, capabilities={}, provider_config={"plugin_dir": ".hermes/plugins"})

    assert not root.exists(), "an owned leftover export is fully rolled back"
    assert (
        "DELETE",
        (plugin / PLUGIN_YAML_NAME).as_posix(),
    ) in log.action_targets


def test_full_sync_leaves_a_foreign_plugin_dir_untouched(tmp_path: Path):
    """F1 end-to-end: the real pipeline runs the writer for every provider."""
    project = tmp_path / "project"
    project.mkdir()
    _write_project(project, providers=["Opencode"])
    plugin = _seed_foreign_plugin(project, ".opencode/plugins")
    before = _files_under(plugin)

    result = _run_sync(project)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert _files_under(plugin) == before, (
        "the Hermes writer must not roll back another writer's plugin tree"
    )


# ---------------------------------------------------------------------------
# F2 -- the managed plugin tree stays writer-private
# ---------------------------------------------------------------------------


def test_full_sync_writes_no_generic_artifact_into_the_plugin_tree(tmp_path: Path):
    """F2 end-to-end: pre-fix ``roles/``, ``routing-details.md`` and
    ``pipeline-details/`` appeared in ``.hermes/plugins/agent-meta`` although
    every plugin flag is off in the shipped registry (opt-in only)."""
    project = tmp_path / "project"
    project.mkdir()
    _write_project(project, providers=["Hermes"], roles=["developer", "explorer"])

    result = _run_sync(project)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert not (project / ".hermes" / "plugins").exists(), (
        "no plugin directory may exist while every hermes-plugin-* flag is off: "
        f"{sorted(_files_under(project / '.hermes' / 'plugins'))}"
    )
    # The generic surface still exists -- just outside the managed tree.
    assert (project / _HERMES_AGENTS_DIR / "developer.md").is_file()
    assert (project / _HERMES_AGENTS_DIR / "explorer.md").is_file()
    assert not (project / _HERMES_PLUGIN_ROOT).exists()


def test_full_sync_is_stable_and_keeps_the_plugin_tree_absent(tmp_path: Path):
    """F2: the second run must not start writing into the plugin tree either."""
    project = tmp_path / "project"
    project.mkdir()
    _write_project(project, providers=["Hermes"])

    _run_sync(project)
    first = _files_under(project / ".hermes")
    second_result = _run_sync(project)

    assert second_result.returncode == 0, second_result.stdout[-2000:]
    assert _files_under(project / ".hermes") == first
    assert not (project / ".hermes" / "plugins").exists()


def test_opt_in_plugin_tree_carries_only_managed_files(tmp_path: Path):
    """F2: with the master flag on, the tree holds exactly the managed export."""
    project = tmp_path / "project"
    project.mkdir()
    _write_project(project, providers=["Hermes"])
    _run_sync(project)

    _sync(project, _FULL_FLAGS, {"plugin_dir": ".hermes/plugins"})

    plugin_root = project / _HERMES_PLUGIN_ROOT
    index = plugin_root / MANAGED_INDEX_NAME
    managed = {
        line.strip() for line in index.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    listed = managed
    on_disk = _files_under(plugin_root) - {MANAGED_INDEX_NAME}
    assert on_disk == listed, (
        "every file in the managed plugin tree must be index-listed "
        f"(unmanaged: {sorted(on_disk - listed)})"
    )
    assert "roles/developer.md" not in on_disk, (
        "the generic per-role markdown must not be duplicated into the plugin tree"
    )


def test_generic_writer_target_stays_outside_the_managed_plugin_tree():
    """F2 data contract: ``agents_dir`` must not sit inside the plugin root."""
    import yaml  # noqa: PLC0415 -- test-local, mirrors the PAL tests

    providers = yaml.safe_load(
        (_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]
    entry = providers["Hermes"]
    plugin_root = Path(entry["plugin_dir"]) / HERMES_PLUGIN_NAME
    agents_dir = Path(entry["agents_dir"])

    assert plugin_root not in agents_dir.parents
    assert agents_dir == _HERMES_AGENTS_DIR


# ---------------------------------------------------------------------------
# F3 -- ``context_file: null`` must not render the literal ``None``
# ---------------------------------------------------------------------------


def test_null_context_file_does_not_render_none(tmp_path: Path):
    """F3 end-to-end: ``CONTEXT_FILE`` came from ``pc.get(key, default)``, so a
    present-but-null value (Hermes declares ``context_file: null``) returned
    ``None`` and rendered ``wc -l None`` into every ``{{CONTEXT_FILE}}`` site."""
    project = tmp_path / "project"
    project.mkdir()
    _write_project(project, providers=["Hermes"], roles=["agent-meta-manager"])

    result = _run_sync(project)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    rendered = (project / _HERMES_AGENTS_DIR / "agent-meta-manager.md").read_text(
        encoding="utf-8",
    )
    assert "None" not in rendered, "a null context_file must not render as None"
    assert "HERMES.md" in rendered, "the provider-neutral fallback name is rendered"


# ---------------------------------------------------------------------------
# F5 -- a symlink index entry is skipped, never followed or deleted
# ---------------------------------------------------------------------------


def test_symlink_index_entry_is_skipped_with_a_warning(tmp_path: Path):
    """F5: the index is data; a link in it is neither followed nor removed.

    Pre-fix ``safe_path`` resolved the entry first, so the link was invisible
    to ``is_symlink()`` and the *target* -- a project-owned file inside the
    plugin tree -- was deleted as if it were the managed artifact.
    """
    root = tmp_path / _HERMES_PLUGIN_ROOT
    (root / "roles").mkdir(parents=True)
    (root / PLUGIN_YAML_NAME).write_text("name: agent-meta\n", encoding="utf-8")
    project_owned = root / "roles" / "project-owned.md"
    project_owned.write_text("project content\n", encoding="utf-8")
    link = root / "roles" / "linked.md"
    link.symlink_to(project_owned.name)
    (root / MANAGED_INDEX_NAME).write_text(
        f"{PLUGIN_YAML_NAME}\nroles/linked.md\n", encoding="utf-8",
    )

    log = _sync(tmp_path, capabilities={}, provider_config={"plugin_dir": ".hermes/plugins"})

    assert link.is_symlink(), "the link itself must survive"
    assert project_owned.read_text(encoding="utf-8") == "project content\n", (
        "a project-owned file reached through an index link is never deleted"
    )
    assert any("symlink" in warning for warning in log.warnings), log.warnings
    assert not (root / PLUGIN_YAML_NAME).exists(), "regular managed files still roll back"


def test_opt_in_writer_does_not_publish_through_an_indexed_symlink(tmp_path: Path):
    """F5: a desired path that exists as a symlink is skipped, never written
    through (contains the generated content in the plugin tree)."""
    outside = tmp_path / "outside.md"
    outside.write_text("foreign\n", encoding="utf-8")

    root = tmp_path / _HERMES_PLUGIN_ROOT
    root.mkdir(parents=True)
    link = root / "plugin.yaml"
    link.symlink_to(outside)

    log = _sync(tmp_path, _FULL_FLAGS, {"plugin_dir": ".hermes/plugins"})

    assert link.is_symlink(), "the containment check must not consume the link"
    assert outside.read_text(encoding="utf-8") == "foreign\n", (
        "a symlinked target must never receive generated content"
    )
    assert any("symlink" in warning for warning in log.warnings), log.warnings


def test_desired_files_are_unchanged_for_the_shipped_coordinate():
    """Sanity: the F2 move does not change the plugin export file set."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        config = _config()
        active = compute_active_set(config, _ROOT, project)
        files = desired_hermes_plugin_files(
            project, config, {"plugin_dir": ".hermes/plugins"}, _FULL_FLAGS,
            agent_meta_root=_ROOT, active_set=active, provider="Hermes",
        )
    assert PLUGIN_YAML_NAME in files
    assert PLUGIN_MANIFEST_NAME in files
    assert not any(path.startswith("roles/developer.md") for path in files)
