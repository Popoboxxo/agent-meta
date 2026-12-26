"""Containment regression tests for issue #1592 security work package 1.

Write/delete sinks that derive paths from provider configuration or project
context must stay inside the project root (fail-closed on absolute paths,
``..`` components and symlink escapes):

* ``lib.context._sync_continue_context`` -- context + settings file writes
* ``lib.deactivation.remove_provider_dir`` -- provider-root ``rmtree``
* ``lib.sync_pipeline._sync_stage_legacy_cleanup`` -- legacy deletes
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import lib.sync_pipeline as sync_pipeline  # noqa: E402
from lib.context import _sync_continue_context  # noqa: E402
from lib.deactivation import remove_provider_dir  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_CONTINUE_TEMPLATE = "templates/configs/CONTINUE.project-template.md"
_VARS = {"PROJECT_NAME": "p", "PROJECT_CONTEXT": "ctx"}
_ACTIVE_SET = frozenset()


def _project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    return root, outside


def _symlink_dir(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")


def _run_continue(root: Path, pc: dict, log: SyncLog | None = None) -> SyncLog:
    log = log or SyncLog()
    _sync_continue_context(
        root, root, {}, dict(_VARS), log, dry_run=False, provider="Continue",
        provider_config={"Continue": pc}, active_set=_ACTIVE_SET,
    )
    return log


def _run_legacy_cleanup(
    root: Path, provider_config: dict, providers: list | None = None,
) -> SyncLog:
    log = SyncLog()
    sync_pipeline._sync_stage_legacy_cleanup(
        root, {}, provider_config, providers or [], argparse.Namespace(dry_run=False),
        log,
    )
    return log


# ---------------------------------------------------------------------------
# 1. context.py -- _sync_continue_context writes
# ---------------------------------------------------------------------------


def test_continue_context_traversal_write_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    pc = {
        "context_file": "../outside/project-context.md",
        "context_template": _CONTINUE_TEMPLATE,
    }
    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, pc)
    assert not (outside / "project-context.md").exists()


def test_continue_context_absolute_write_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    target = outside / "absolute-context.md"
    pc = {
        "context_file": str(target),
        "context_template": _CONTINUE_TEMPLATE,
    }
    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, pc)
    assert not target.exists()


def test_continue_context_symlink_escape_write_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    _symlink_dir(root / ".continue", outside)
    pc = {
        "context_file": ".continue/rules/project-context.md",
        "context_template": _CONTINUE_TEMPLATE,
    }
    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, pc)
    assert not (outside / "rules" / "project-context.md").exists()


def test_continue_settings_traversal_write_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, {"settings_file": "../outside/config.yaml"})
    assert not (outside / "config.yaml").exists()


def test_continue_settings_absolute_write_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    target = outside / "absolute-config.yaml"
    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, {"settings_file": str(target)})
    assert not target.exists()


def test_continue_settings_symlink_escape_update_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    outside_settings = outside / "config.yaml"
    outside_settings.write_text("# user config\n", encoding="utf-8")
    _symlink_dir(root / ".continue", outside)

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_continue(root, {"settings_file": ".continue/config.yaml"})

    assert outside_settings.read_text(encoding="utf-8") == "# user config\n"


def test_continue_context_legitimate_paths_still_written(tmp_path):
    root, outside = _project(tmp_path)
    pc = {
        "context_file": ".continue/rules/project-context.md",
        "context_template": _CONTINUE_TEMPLATE,
        "settings_file": ".continue/config.yaml",
    }
    log = _run_continue(root, pc)

    assert (root / ".continue" / "rules" / "project-context.md").exists()
    assert (root / ".continue" / "config.yaml").exists()
    assert len(log.actions) == 2
    assert not any(outside.iterdir())


# ---------------------------------------------------------------------------
# 2. deactivation.py -- remove_provider_dir rmtree
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "agents_dir",
    ["../outside/agents", "a/../../outside/agents"],
)
def test_deactivation_traversal_does_not_delete_outside(tmp_path, agents_dir):
    root, outside = _project(tmp_path)
    outside_agents = outside / "agents"
    outside_agents.mkdir()
    sentinel = outside_agents / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    log = SyncLog()

    removed = remove_provider_dir(
        root, "Evil", {"Evil": {"agents_dir": agents_dir}}, log, False, config={},
    )

    assert removed is False
    assert sentinel.exists()
    assert log.errors


def test_deactivation_absolute_agents_dir_does_not_delete_outside(tmp_path):
    root, outside = _project(tmp_path)
    outside_agents = outside / "agents"
    outside_agents.mkdir()
    sentinel = outside_agents / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    log = SyncLog()

    removed = remove_provider_dir(
        root, "Evil", {"Evil": {"agents_dir": str(outside_agents)}}, log, False,
        config={},
    )

    assert removed is False
    assert sentinel.exists()
    assert log.errors


def test_deactivation_symlink_escape_does_not_delete_outside(tmp_path):
    root, outside = _project(tmp_path)
    outside_inner = outside / "inner"
    (outside_inner / "agents").mkdir(parents=True)
    sentinel = outside_inner / "agents" / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    _symlink_dir(root / "link", outside)
    log = SyncLog()

    removed = remove_provider_dir(
        root, "Evil", {"Evil": {"agents_dir": "link/inner/agents"}}, log, False,
        config={},
    )

    assert removed is False
    assert sentinel.exists()
    assert log.errors
    assert any("Path traversal detected" in entry for entry in log.errors)


def test_deactivation_legitimate_provider_dir_still_removed(tmp_path):
    root, outside = _project(tmp_path)
    agents_dir = root / ".probe" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "role.md").write_text("agent\n", encoding="utf-8")
    log = SyncLog()

    removed = remove_provider_dir(
        root, "Probe", {"Probe": {"agents_dir": ".probe/agents"}}, log, False,
        config={},
    )

    assert removed is True
    assert not (root / ".probe").exists()
    assert not any(outside.iterdir())


# ---------------------------------------------------------------------------
# 3. sync_pipeline.py -- _sync_stage_legacy_cleanup rmtree/unlink
# ---------------------------------------------------------------------------


def test_legacy_cleanup_traversal_agents_dir_does_not_delete_outside(tmp_path):
    root, outside = _project(tmp_path)
    outside_agents = outside / "agents"
    outside_agents.mkdir()
    sentinel = outside_agents / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    pc = {"Evil": {"agents_dir": "../outside/agents"}}

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_legacy_cleanup(root, pc)

    assert sentinel.exists()


def test_legacy_cleanup_absolute_agents_dir_is_blocked(tmp_path):
    root, outside = _project(tmp_path)
    outside_agents = outside / "agents"
    outside_agents.mkdir()
    sentinel = outside_agents / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    pc = {"Evil": {"agents_dir": str(outside_agents)}}

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_legacy_cleanup(root, pc)

    assert sentinel.exists()


def test_legacy_cleanup_symlink_context_file_does_not_unlink_outside(tmp_path):
    root, outside = _project(tmp_path)
    outside_ctx = outside / "EVIL.md"
    outside_ctx.write_text("keep\n", encoding="utf-8")
    _symlink_dir(root / ".evil", outside)
    pc = {"Evil": {"agents_dir": ".evil/agents", "context_file": ".evil/EVIL.md"}}

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_legacy_cleanup(root, pc)

    assert outside_ctx.exists()


def test_legacy_cleanup_traversal_isolation_dir_does_not_delete_outside(tmp_path):
    root, outside = _project(tmp_path)
    outside_empty = outside / "empty"
    outside_empty.mkdir()
    pc = {
        "Evil": {
            "agents_dir": ".evil/agents",
            "context_file": "EVIL.md",
            "isolation-dirs": ["../outside/empty/"],
        }
    }

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_legacy_cleanup(root, pc)

    assert outside_empty.exists()


def test_legacy_cleanup_blocks_before_any_provider_mutation(tmp_path):
    root, outside = _project(tmp_path)
    root_agents = root / ".evil" / "agents"
    root_agents.mkdir(parents=True)
    sentinel = root_agents / "role.md"
    sentinel.write_text("agent\n", encoding="utf-8")
    outside_empty = outside / "empty"
    outside_empty.mkdir()
    pc = {
        "Evil": {
            "agents_dir": ".evil/agents",
            "context_file": "EVIL.md",
            "isolation-dirs": ["../outside/empty/"],
        }
    }

    with pytest.raises(ValueError, match="Path traversal detected"):
        _run_legacy_cleanup(root, pc)

    assert sentinel.exists()
    assert outside_empty.exists()


def test_legacy_cleanup_refuses_project_root_delete(tmp_path):
    root, _outside = _project(tmp_path)
    sentinel = root / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    pc = {"Evil": {"agents_dir": "."}}

    with pytest.raises(ValueError, match="project root"):
        _run_legacy_cleanup(root, pc)

    assert sentinel.exists()


def test_legacy_cleanup_legitimate_provider_still_removed(tmp_path):
    root, outside = _project(tmp_path)
    (root / ".old" / "agents").mkdir(parents=True)
    generated = "---\ngenerated-from: 1-generic/role.md@1.0.0\n---\n"
    (root / ".old" / "agents" / "role.md").write_text(generated, encoding="utf-8")
    (root / "OLD.md").write_text("context\n", encoding="utf-8")
    pc = {
        "Old": {
            "agents_dir": ".old/agents",
            "context_file": "OLD.md",
            "isolation-dirs": [".old/"],
        }
    }

    _run_legacy_cleanup(root, pc)

    # #1742: generated agents go backup-first, the context file needs consent.
    remaining = list((root / ".old" / "agents").iterdir())
    assert len(remaining) == 1
    assert remaining[0].name.startswith("role.md.sync-backup-")
    assert remaining[0].read_text(encoding="utf-8") == generated
    assert (root / "OLD.md").read_text(encoding="utf-8") == "context\n"
    assert not any(outside.iterdir())
