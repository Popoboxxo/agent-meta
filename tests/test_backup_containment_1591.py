"""Containment regression tests for issue #1591 (Finding 1).

Manifest-supplied paths (provider ``directory``, ``extra_files[].relative``)
and zip member names come from an untrusted archive. Before the fix
``restore_backup`` joined them onto ``project_root`` without checking for
absolute paths, ``..`` components or symlink escapes -- a crafted manifest
could make ``--force`` delete arbitrary directories via ``shutil.rmtree`` or
write files outside the project root.
"""

import json
import sys
import zipfile
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import lib.backup as backup_lib  # noqa: E402
from lib.backup import create_backup, restore_backup  # noqa: E402
from lib.log import SyncLog  # noqa: E402

# Resolve at runtime so the pre-fix module still imports and fails behaviorally.
BackupPathError = getattr(backup_lib, "BackupPathError", ValueError)


def _make_archive(
    archive_path: Path,
    manifest: dict,
    members: dict[str, str],
) -> None:
    with zipfile.ZipFile(archive_path, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, content in members.items():
            zf.writestr(name, content)


def _project(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "project"
    root.mkdir()
    (root / ".meta-config").mkdir()
    (root / ".meta-config" / "project.yaml").write_text("roles: []\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    return root, outside


def _config() -> dict:
    return {"backup": {"dir": ".backup/agent-meta"}}


def _restore(root: Path, archive_path: Path, **kwargs):
    return restore_backup(
        root,
        str(archive_path),
        provider_config={},
        config=_config(),
        log=SyncLog(),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Unit checks for the validators
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "a\x00b",
        "/tmp/absolute",
        "\\tmp\\absolute",
        "C:/windows",
        "..",
        "../x",
        "a/../../x",
        "a\\..\\..\\x",
        "%2e%2e/x",
        "a/%2e%2e/%2e%2e/x",
        "./",
        ".",
    ],
)
def test_normalize_relative_path_rejects_unsafe_values(bad):
    with pytest.raises(BackupPathError):
        backup_lib._normalize_relative_path(bad, field="test")


def test_normalize_relative_path_accepts_normal_paths():
    assert backup_lib._normalize_relative_path(".claude/agents/developer.md", field="t") == (
        ".claude/agents/developer.md"
    )
    assert backup_lib._normalize_relative_path(".claude\\agents\\developer.md", field="t") == (
        ".claude/agents/developer.md"
    )


def test_guard_rmtree_target_rejects_root_and_outside(tmp_path):
    root, outside = _project(tmp_path)
    with pytest.raises(BackupPathError):
        backup_lib._guard_rmtree_target(root, root)
    with pytest.raises(BackupPathError):
        backup_lib._guard_rmtree_target(root, outside)


# ---------------------------------------------------------------------------
# Manifest directory escapes -- fail closed before rmtree
# ---------------------------------------------------------------------------

def test_manifest_absolute_directory_does_not_delete_outside(tmp_path):
    root, outside = _project(tmp_path)
    sentinel = outside / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    archive = tmp_path / "abs.zip"
    manifest = {"providers": {"Claude": {"directory": str(outside)}}}
    _make_archive(archive, manifest, {str(outside).lstrip("/") + "/sentinel.txt": "x"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe" in result["error"]
    assert sentinel.exists()


@pytest.mark.parametrize(
    "directory,member_prefix",
    [
        ("../outside", "../outside/sentinel.txt"),
        ("a/../../outside", "a/../../outside/sentinel.txt"),
    ],
)
def test_manifest_traversal_directory_does_not_delete_outside(
    tmp_path, directory, member_prefix
):
    root, outside = _project(tmp_path)
    sentinel = outside / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    archive = tmp_path / "trav.zip"
    manifest = {"providers": {"Claude": {"directory": directory}}}
    _make_archive(archive, manifest, {member_prefix: "x"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe" in result["error"]
    assert sentinel.exists()


def test_manifest_root_directory_is_rejected(tmp_path):
    root, _outside = _project(tmp_path)
    marker = root / ".meta-config" / "project.yaml"
    archive = tmp_path / "root.zip"
    manifest = {"providers": {"Claude": {"directory": "./"}}}
    _make_archive(archive, manifest, {".claude/agents/developer.md": "ok\n"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe" in result["error"]
    assert marker.exists()


def test_manifest_symlink_escape_does_not_write_outside(tmp_path):
    root, outside = _project(tmp_path)
    (root / "linked").symlink_to(outside, target_is_directory=True)
    archive = tmp_path / "symlink.zip"
    manifest = {"providers": {"Claude": {"directory": "linked/"}}}
    _make_archive(archive, manifest, {"linked/pwned.txt": "evil"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe" in result["error"]
    assert not (outside / "pwned.txt").exists()


def test_unsafe_manifest_aborts_before_any_provider_mutation(tmp_path):
    root, outside = _project(tmp_path)
    agent = root / ".claude" / "agents" / "developer.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("CHANGED\n", encoding="utf-8")
    sentinel = outside / "sentinel.txt"
    sentinel.write_text("keep\n", encoding="utf-8")

    archive = tmp_path / "mixed.zip"
    manifest = {
        "providers": {
            "Claude": {"directory": ".claude/"},
            "Evil": {"directory": "../outside"},
        }
    }
    _make_archive(
        archive,
        manifest,
        {
            ".claude/agents/developer.md": "ORIGINAL\n",
            "../outside/sentinel.txt": "x",
        },
    )

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe" in result["error"]
    assert agent.read_text(encoding="utf-8") == "CHANGED\n"
    assert sentinel.exists()


# ---------------------------------------------------------------------------
# Archive member escapes
# ---------------------------------------------------------------------------

def test_archive_member_traversal_is_rejected(tmp_path):
    root, outside = _project(tmp_path)
    archive = tmp_path / "member.zip"
    manifest = {"providers": {"Claude": {"directory": ".claude/"}}}
    _make_archive(
        archive,
        manifest,
        {
            ".claude/agents/developer.md": "ok\n",
            "../outside/escape.txt": "evil",
        },
    )

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe archive path" in result["error"]
    assert not (outside / "escape.txt").exists()
    assert not (root / ".claude").exists()


# ---------------------------------------------------------------------------
# extra_files escapes
# ---------------------------------------------------------------------------

def test_extra_files_absolute_relative_is_rejected(tmp_path):
    root, outside = _project(tmp_path)
    archive = tmp_path / "extra-abs.zip"
    manifest = {
        "providers": {},
        "extra_files": [{"file": "evil.txt", "relative": str(outside / "pwned.txt")}],
    }
    _make_archive(archive, manifest, {"evil.txt": "evil"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe manifest path" in result["error"]
    assert not (outside / "pwned.txt").exists()


@pytest.mark.parametrize("relative", ["../pwned.txt", "a/../../pwned.txt"])
def test_extra_files_traversal_relative_is_rejected(tmp_path, relative):
    root, _outside = _project(tmp_path)
    archive = tmp_path / "extra-trav.zip"
    manifest = {
        "providers": {},
        "extra_files": [{"file": "evil.txt", "relative": relative}],
    }
    _make_archive(archive, manifest, {"evil.txt": "evil"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe manifest path" in result["error"]
    assert not (tmp_path / "pwned.txt").exists()
    assert not (root.parent / "pwned.txt").exists()


def test_extra_files_symlink_escape_is_rejected(tmp_path):
    root, outside = _project(tmp_path)
    (root / "linked").symlink_to(outside, target_is_directory=True)
    archive = tmp_path / "extra-symlink.zip"
    manifest = {
        "providers": {},
        "extra_files": [{"file": "evil.txt", "relative": "linked/pwned.txt"}],
    }
    _make_archive(archive, manifest, {"evil.txt": "evil"})

    result = _restore(root, archive, force=True)

    assert result["success"] is False
    assert "unsafe manifest path" in result["error"]
    assert not (outside / "pwned.txt").exists()


# ---------------------------------------------------------------------------
# Positive case -- normal manifest restore still works
# ---------------------------------------------------------------------------

def test_normal_restore_still_works(tmp_path):
    root, _outside = _project(tmp_path)
    agents = root / ".claude" / "agents"
    agents.mkdir(parents=True)
    (agents / "developer.md").write_text("ORIGINAL\n", encoding="utf-8")
    provider_config = {"Claude": {"agents_dir": ".claude/agents"}}
    log = SyncLog()

    created = create_backup(
        root, ["Claude"], provider_config, _config(), log,
        source_version="0.0.0-test",
    )
    assert created["success"] is True

    (agents / "developer.md").write_text("CHANGED\n", encoding="utf-8")
    result = restore_backup(
        root,
        Path(created["archive"]).name,
        provider_config,
        _config(),
        log,
        force=True,
    )

    assert result["success"] is True
    assert result["provider_results"]["Claude"]["restored"] is True
    assert (agents / "developer.md").read_text(encoding="utf-8") == "ORIGINAL\n"
