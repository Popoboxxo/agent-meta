"""W0b closure: idempotence, profile sentinel and the import boundary (W0b-T8).

Three integration proofs:

* **Idempotence (AC-18):** two writer runs and two install runs over the same
  input are byte-identical, the manifest ``content-hash`` is stable and the
  index/marker files do not change.
* **Rollback (AC-18):** removing a role or a component flag rolls the affected
  managed files back on the next writer/install run.
* **Boundary (AC-13):** a real ``sync.py`` run (``--init`` and ``--check``) with
  ``HERMES_HOME`` pointing at a sentinel home leaves that home untouched, and
  ``hermes_plugin.py`` / ``sync_pipeline.py`` / ``cli_commands.py`` never import
  the install command.

Golden contract: the plugin writer renders personas through
``render_standalone_agent`` and writes only below
``<project>/.hermes/plugins/agent-meta`` -- ``standalone/agents/**``,
``agents/**`` and ``tests/fixtures/**`` are never a write target of this wave
(the byte-equality of the plugin persona to the standalone rendering is pinned
in ``test_hermes_plugin_export.py``).

Runtime behaviour of a running Hermes installation is NOT covered here -- that
is the O19 probe (`[R-O19]`).
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.active_set import compute_active_set  # noqa: E402
from lib.hermes_plugin import (  # noqa: E402
    CAPABILITY_EXPORT,
    CAPABILITY_ROUTES,
    CAPABILITY_RULES,
    CAPABILITY_SKILLS,
    MANAGED_INDEX_NAME,
    PLUGIN_MANIFEST_NAME,
    desired_hermes_plugin_files,
    sync_hermes_plugin,
)
from lib.hermes_plugin_install import (  # noqa: E402
    MARKER_NAME,
    build_install_ref,
    install_hermes_plugin,
)
from lib.log import SyncLog  # noqa: E402

_PLUGIN_ROOT_REL = Path(".hermes") / "plugins" / "agent-meta"
_FLAGS = {
    CAPABILITY_EXPORT: True,
    CAPABILITY_SKILLS: True,
    CAPABILITY_ROUTES: True,
    CAPABILITY_RULES: True,
}


def _config(roles=("developer", "explorer")) -> dict:
    return {
        "agent-meta-version": "2.0.0-beta.17",
        "ai-providers": ["Hermes"],
        "roles": list(roles),
        "variables": {"PROJECT_NAME": "determinism", "PROJECT_PREFIX": "dt"},
    }


def _project(tmp_path: Path, config: dict | None = None) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    config = config or _config()
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, project),
        provider="Hermes",
    )
    return project


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "hermes-home"
    home.mkdir()
    return home


# ---------------------------------------------------------------------------
# Idempotence
# ---------------------------------------------------------------------------


def test_double_sync_and_double_install_are_byte_identical(tmp_path: Path):
    project = _project(tmp_path)
    home = _home(tmp_path)
    ref = build_install_ref(project, ".hermes/plugins", home)

    install_hermes_plugin(ref)
    project_first = _snapshot(project / _PLUGIN_ROOT_REL)
    profile_first = _snapshot(ref.target)

    config = _config()
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, project),
        provider="Hermes",
    )
    install_hermes_plugin(ref)

    assert _snapshot(project / _PLUGIN_ROOT_REL) == project_first
    assert _snapshot(ref.target) == profile_first


def test_content_hash_is_stable_and_index_marker_do_not_change(tmp_path: Path):
    project = _project(tmp_path)
    home = _home(tmp_path)
    ref = build_install_ref(project, ".hermes/plugins", home)
    install_hermes_plugin(ref)

    manifest_path = project / _PLUGIN_ROOT_REL / PLUGIN_MANIFEST_NAME
    index_path = project / _PLUGIN_ROOT_REL / MANAGED_INDEX_NAME
    marker_path = ref.target / MARKER_NAME
    before = (
        json.loads(manifest_path.read_text(encoding="utf-8"))["content-hash"],
        index_path.read_bytes(),
        marker_path.read_bytes(),
    )

    config = _config()
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, project),
        provider="Hermes",
    )
    install_hermes_plugin(ref)

    after = (
        json.loads(manifest_path.read_text(encoding="utf-8"))["content-hash"],
        index_path.read_bytes(),
        marker_path.read_bytes(),
    )
    assert before == after


# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------


def test_role_removal_rolls_back_project_and_profile(tmp_path: Path):
    project = _project(tmp_path)
    home = _home(tmp_path)
    ref = build_install_ref(project, ".hermes/plugins", home)
    install_hermes_plugin(ref)
    assert (ref.target / "roles" / "agent-meta-explorer").is_dir()

    shrunk = _config(roles=("developer",))
    sync_hermes_plugin(
        project, shrunk, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(shrunk, _ROOT, project),
        provider="Hermes",
    )
    result = install_hermes_plugin(ref)

    assert result.status == "updated"
    assert not (project / _PLUGIN_ROOT_REL / "roles" / "agent-meta-explorer").exists()
    assert not (ref.target / "roles" / "agent-meta-explorer").exists()


def test_component_flag_removal_rolls_back_references(tmp_path: Path):
    project = _project(tmp_path)
    assert (project / _PLUGIN_ROOT_REL / "references" / "rules").is_dir()

    without_rules = {key: value for key, value in _FLAGS.items() if key != CAPABILITY_RULES}
    config = _config()
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, without_rules, SyncLog(), False,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, project),
        provider="Hermes",
    )
    assert not (project / _PLUGIN_ROOT_REL / "references" / "rules").exists()


# ---------------------------------------------------------------------------
# Profile sentinel + import boundary (AC-13)
# ---------------------------------------------------------------------------


def _run_sync(project: Path, hermes_home: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable, str(_ROOT / "scripts" / "sync.py"),
            "--config", str(project / ".meta-config" / "project.yaml"),
            *extra,
        ],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=900,
        env={**os.environ, "HERMES_HOME": str(hermes_home)},
    )


def test_sync_leaves_the_hermes_home_sentinel_untouched(tmp_path: Path):
    project = tmp_path / "project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        yaml.safe_dump(
            {
                "agent-meta-version": "2.0.0-beta.17",
                "ai-providers": ["Hermes"],
                "roles": ["developer"],
                "dod-preset": "rapid-prototyping",
                "variables": {"PROJECT_NAME": "sentinel", "PROJECT_PREFIX": "sn"},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)

    home = _home(tmp_path)
    sentinel = home / "SENTINEL.txt"
    sentinel.write_text("do not touch\n", encoding="utf-8")
    before = _snapshot(home)

    init = _run_sync(project, home, "--init")
    assert init.returncode == 0, init.stdout[-1500:] + init.stderr[-1500:]
    check = _run_sync(project, home, "--check")
    assert check.returncode == 0, check.stdout[-1500:] + check.stderr[-1500:]

    assert _snapshot(home) == before, "sync.py must never write into $HERMES_HOME"


@pytest.mark.parametrize(
    "module",
    ["lib/hermes_plugin.py", "lib/sync_pipeline.py", "lib/cli_commands.py"],
)
def test_sync_modules_do_not_import_the_install_command(module: str):
    source = (_SCRIPTS / module).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
            imported.update(alias.name for alias in node.names)
    assert not any("hermes_plugin_install" in name for name in imported), (module, imported)


def test_install_module_is_the_only_profile_writer():
    """Only the install library names the Hermes home env constant in code.

    Prose mentions of ``$HERMES_HOME`` are allowed (they document the
    boundary); a code-level string constant ``"HERMES_HOME"`` is the read/write
    hook and must live in the install library alone.
    """
    owners: list[str] = []
    for path in sorted((_SCRIPTS / "lib").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "HERMES_HOME":
                owners.append(path.name)
                break
    assert owners == ["hermes_plugin_install.py"], owners


def test_writer_desired_paths_stay_inside_the_plugin_root(tmp_path: Path):
    config = _config()
    desired = desired_hermes_plugin_files(
        tmp_path, config, {"plugin_dir": ".hermes/plugins"}, _FLAGS,
        agent_meta_root=_ROOT,
        active_set=compute_active_set(config, _ROOT, tmp_path),
        provider="Hermes",
    )
    for path in desired:
        assert not path.startswith("/") and ".." not in path.split("/"), path
        assert not path.startswith(("standalone/", "agents/", "tests/")), path
