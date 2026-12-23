"""Regression tests for issue #1675.

In a project that uses fewer than all registered providers, a default
``--restore`` restored the archived provider/config successfully but exited
rc=1 because the manifest lists every known provider -- including the ones
with ``backed_up: false`` and no files in the archive. Those unbacked
providers must not become restore failures on a default restore, while an
explicitly selected missing provider still fails.
"""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
sys.path.insert(0, str(_SCRIPTS))

from lib.backup import create_backup, restore_backup  # noqa: E402
from lib.log import SyncLog  # noqa: E402


def _config() -> dict:
    return {"backup": {"dir": ".backup/agent-meta"}}


def _seed_project(root: Path) -> tuple[dict, Path]:
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    agents = root / ".claude" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    agent_file = agents / "developer.md"
    agent_file.write_text("ORIGINAL\n", encoding="utf-8")
    provider_config = {
        "Claude": {"agents_dir": ".claude/agents"},
        "Gemini": {"agents_dir": ".gemini/agents"},
        "Opencode": {"agents_dir": ".opencode/agents"},
        "Codex": {"agents_dir": ".codex/agents"},
    }
    return provider_config, agent_file


def _make_archive(path: Path, manifest: dict, members: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, content in members.items():
            zf.writestr(name, content)


@pytest.mark.parametrize("by_path", [False, True])
def test_default_restore_skips_unbacked_providers(tmp_path, by_path):
    """A 1-provider project backs up/restores without false provider errors."""
    root = tmp_path
    provider_config, agent_file = _seed_project(root)
    log = SyncLog()

    created = create_backup(
        root, None, provider_config, _config(), log,
        source_version="0.0.0-test",
    )
    assert created["success"] is True
    # The manifest really contains all providers with backed_up flags.
    manifest = created["manifest"]
    assert manifest["providers"]["Claude"]["backed_up"] is True
    for missing in ("Gemini", "Opencode", "Codex"):
        assert manifest["providers"][missing]["backed_up"] is False

    agent_file.write_text("CHANGED\n", encoding="utf-8")
    archive_arg = str(root / created["archive"]) if by_path else Path(created["archive"]).name

    result = restore_backup(root, archive_arg, provider_config, _config(), log)

    assert result["success"] is True
    assert "errors" not in result
    assert list(result["provider_results"]) == ["Claude"]
    assert result["provider_results"]["Claude"]["restored"] is True
    assert result["config_restored"] is True
    assert agent_file.read_text(encoding="utf-8") == "ORIGINAL\n"
    assert not any("no files for provider" in str(v) for v in result.values())


def test_default_restore_legacy_manifest_without_backed_up_key(tmp_path):
    """Legacy manifests only have ``exists`` (or neither flag)."""
    root = tmp_path
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    archive = root / "legacy.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/", "exists": True},
            "Gemini": {"directory": ".gemini/", "exists": False},
            "Codex": {"directory": ".codex/"},
        }
    }
    _make_archive(
        archive,
        manifest,
        {
            ".claude/agents/developer.md": "LEGACY\n",
            ".meta-config/project.yaml": "roles: []\n",
        },
    )
    provider_config = {
        "Claude": {"agents_dir": ".claude/agents"},
        "Gemini": {"agents_dir": ".gemini/agents"},
        "Codex": {"agents_dir": ".codex/agents"},
    }

    result = restore_backup(
        root, str(archive), provider_config, _config(), SyncLog(),
    )

    assert result["success"] is True
    assert "errors" not in result
    assert list(result["provider_results"]) == ["Claude"]
    assert result["provider_results"]["Claude"]["restored"] is True
    assert (root / ".claude" / "agents" / "developer.md").read_text(
        encoding="utf-8"
    ) == "LEGACY\n"


def test_default_restore_fails_when_backed_up_provider_missing_from_archive(tmp_path):
    """M1: manifest says backed_up:true but archive has no files -> fail."""
    root = tmp_path
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    archive = root / "damaged.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/", "exists": True, "backed_up": True},
            "Gemini": {"directory": ".gemini/", "exists": False, "backed_up": False},
        },
        "extra_files": [
            {"file": ".meta-config/project.yaml",
             "relative": ".meta-config/project.yaml"},
        ],
    }
    # Archive is incomplete: manifest claims Claude was backed up, but no
    # .claude/ members exist.
    _make_archive(
        archive,
        manifest,
        {".meta-config/project.yaml": "roles: []\n"},
    )

    result = restore_backup(
        root, str(archive),
        provider_config={
            "Claude": {"agents_dir": ".claude/agents"},
            "Gemini": {"agents_dir": ".gemini/agents"},
        },
        config=_config(), log=SyncLog(),
    )

    assert result["success"] is False
    assert result["config_restored"] is True
    assert result["provider_results"]["Claude"]["restored"] is False
    assert any(
        "no files for provider 'Claude'" in e for e in result.get("errors", [])
    )
    assert "Gemini" not in result["provider_results"]


def test_default_restore_fails_when_legacy_backed_up_provider_dir_missing(tmp_path):
    """Legacy exists:true without backed_up key still fails when members vanish."""
    root = tmp_path
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    archive = root / "legacy-damaged.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/", "exists": True},
            "Gemini": {"directory": ".gemini/", "exists": False},
        }
    }
    _make_archive(
        archive,
        manifest,
        {".meta-config/project.yaml": "roles: []\n"},
    )

    result = restore_backup(
        root, str(archive),
        provider_config={
            "Claude": {"agents_dir": ".claude/agents"},
            "Gemini": {"agents_dir": ".gemini/agents"},
        },
        config=_config(), log=SyncLog(),
    )

    assert result["success"] is False
    assert result["provider_results"]["Claude"]["restored"] is False
    assert any(
        "no files for provider 'Claude'" in e for e in result.get("errors", [])
    )
    assert "Gemini" not in result["provider_results"]


def test_explicitly_selected_missing_provider_still_fails(tmp_path):
    """--restore-providers Gemini must still surface the missing provider."""
    root = tmp_path
    provider_config, _agent_file = _seed_project(root)
    log = SyncLog()
    created = create_backup(
        root, None, provider_config, _config(), log,
        source_version="0.0.0-test",
    )

    result = restore_backup(
        root, Path(created["archive"]).name, provider_config, _config(), log,
        providers=["Gemini"],
    )

    assert result["success"] is False
    assert any("no files for provider 'Gemini'" in e for e in result["errors"])


def test_zero_archived_providers_with_config_restore_succeeds(tmp_path):
    """Only extra config files were archived: default restore is still a success."""
    root = tmp_path
    archive = root / "config-only.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/", "exists": False, "backed_up": False},
            "Gemini": {"directory": ".gemini/", "exists": False, "backed_up": False},
        },
        "extra_files": [
            {"file": ".meta-config/project.yaml",
             "relative": ".meta-config/project.yaml"},
        ],
    }
    _make_archive(
        archive,
        manifest,
        {".meta-config/project.yaml": "roles: []\n"},
    )

    result = restore_backup(
        root, str(archive),
        provider_config={
            "Claude": {"agents_dir": ".claude/agents"},
            "Gemini": {"agents_dir": ".gemini/agents"},
        },
        config=_config(), log=SyncLog(),
    )

    assert result["success"] is True
    assert "errors" not in result
    assert result["provider_results"] == {}
    assert result["config_restored"] is True
    assert (root / ".meta-config" / "project.yaml").exists()


def test_cli_restore_exits_zero_for_provider_subset_archive(tmp_path):
    """End-to-end CLI: restore in a 1-provider project must exit rc=0."""
    root = tmp_path
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    backup_dir = root / ".backup" / "agent-meta"
    backup_dir.mkdir(parents=True)
    archive = backup_dir / "subset.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/", "exists": True, "backed_up": True},
            "Gemini": {"directory": ".gemini/", "exists": False, "backed_up": False},
            "Opencode": {"directory": ".opencode/", "exists": False, "backed_up": False},
        },
    }
    _make_archive(
        archive,
        manifest,
        {
            ".claude/agents/developer.md": "CLI RESTORED\n",
            ".meta-config/project.yaml": "roles: []\n",
        },
    )

    proc = subprocess.run(
        [sys.executable, str(_SCRIPTS / "sync.py"), "--restore", archive.name],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no files for provider" not in (proc.stdout + proc.stderr)
    payload, _end = json.JSONDecoder().raw_decode(proc.stdout[proc.stdout.index("{"):])
    assert payload["success"] is True
    assert payload["provider_results"]["Claude"]["restored"] is True
    assert (root / ".claude" / "agents" / "developer.md").read_text(
        encoding="utf-8"
    ) == "CLI RESTORED\n"
