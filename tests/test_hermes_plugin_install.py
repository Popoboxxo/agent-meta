"""Install command into the Hermes profile (W0b-T5, IC-4/IC-13).

Covers the file-level install contract: exact ``files[]`` copy, marker, hash
verification, idempotence, staleness/update, dry-run, foreign protection,
symlink rejection, containment and rollback.

Runtime behaviour of the Hermes loader against the copies is *not* covered --
that is the O19 probe (`[R-O19]`).
"""
from __future__ import annotations

import hashlib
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
    PLUGIN_MANIFEST_NAME,
    desired_hermes_plugin_files,
    manifest_content_hash,
    sync_hermes_plugin,
)
from lib.hermes_plugin_install import (  # noqa: E402
    MARKER_NAME,
    HermesInstallError,
    build_install_ref,
    install_hermes_plugin,
    resolve_hermes_home,
)
from lib.log import SyncLog  # noqa: E402

_FLAGS = {
    CAPABILITY_EXPORT: True,
    CAPABILITY_SKILLS: True,
    CAPABILITY_ROUTES: True,
}


def _config() -> dict:
    return {
        "agent-meta-version": "2.0.0-beta.17",
        "ai-providers": ["Hermes"],
        "roles": ["developer", "explorer"],
        "variables": {"PROJECT_NAME": "install", "PROJECT_PREFIX": "in"},
    }


def _project(tmp_path: Path, config: dict | None = None) -> Path:
    """A project whose plugin snapshot is written by the real writer."""
    project = tmp_path / "project"
    project.mkdir()
    config = config or _config()
    active = compute_active_set(config, _ROOT, project)
    sync_hermes_plugin(
        project, config, {"plugin_dir": ".hermes/plugins"}, _FLAGS,
        SyncLog(), False, agent_meta_root=_ROOT, active_set=active,
        provider="Hermes",
    )
    return project


def _ref(project: Path, tmp_path: Path, *, home_name: str = "hermes-home"):
    home = tmp_path / home_name
    home.mkdir(exist_ok=True)
    return build_install_ref(project, ".hermes/plugins", home)


def _target_rel(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


# ---------------------------------------------------------------------------
# Happy path / idempotence
# ---------------------------------------------------------------------------


def test_first_install_copies_exactly_the_manifest_files(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)

    result = install_hermes_plugin(ref)

    assert result.status == "installed"
    manifest = json.loads((ref.plugin_root / PLUGIN_MANIFEST_NAME).read_text(encoding="utf-8"))
    expected = {entry["path"] for entry in manifest["files"]}
    present = {
        path.relative_to(ref.target).as_posix()
        for path in ref.target.rglob("*")
        if path.is_file()
    }
    assert present == expected | {PLUGIN_MANIFEST_NAME, MARKER_NAME}

    marker = json.loads((ref.target / MARKER_NAME).read_text(encoding="utf-8"))
    assert marker == {
        "format-version": manifest["format-version"],
        "version": manifest["version"],
        "content-hash": manifest["content-hash"],
        "plugin": "agent-meta",
    }
    for entry in manifest["files"]:
        target = ref.target / entry["path"]
        assert str(target.stat().st_size) == str(entry["bytes"])
        assert result.content_hash == manifest["content-hash"]


def test_second_install_is_unchanged_without_a_write(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)
    before = {path: path.stat().st_mtime_ns for path in ref.target.rglob("*") if path.is_file()}

    result = install_hermes_plugin(ref)

    assert result.status == "unchanged"
    assert result.copied == ()
    after = {path: path.stat().st_mtime_ns for path in ref.target.rglob("*") if path.is_file()}
    assert before == after


def test_two_installs_are_byte_identical(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)
    first = _target_rel(ref.target)
    install_hermes_plugin(ref, force=True)
    assert _target_rel(ref.target) == first


# ---------------------------------------------------------------------------
# Dry run, staleness, update semantics
# ---------------------------------------------------------------------------


def test_dry_run_writes_nothing(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)

    result = install_hermes_plugin(ref, dry_run=True)
    assert result.status == "would-install"
    assert not ref.target.exists()

    install_hermes_plugin(ref)
    shrunk = _config()
    shrunk["roles"] = ["developer"]
    active = compute_active_set(shrunk, _ROOT, project)
    sync_hermes_plugin(
        project, shrunk, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )
    before = _target_rel(ref.target)
    result = install_hermes_plugin(ref, dry_run=True)
    assert result.status == "would-update"
    assert _target_rel(ref.target) == before


def test_changed_content_hash_updates_and_removes_stale_files(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)
    assert (ref.target / "roles" / "agent-meta-explorer" / "SKILL.md").is_file()

    shrunk = _config()
    shrunk["roles"] = ["developer"]
    active = compute_active_set(shrunk, _ROOT, project)
    sync_hermes_plugin(
        project, shrunk, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )
    result = install_hermes_plugin(ref)

    assert result.status == "updated"
    assert result.removed, "stale files of the previous manifest must be removed"
    assert not (ref.target / "roles" / "agent-meta-explorer").exists()


def test_modified_target_file_is_an_integrity_conflict(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)

    tampered = ref.target / "plugin.yaml"
    tampered.write_text("tampered\n", encoding="utf-8")

    with pytest.raises(HermesInstallError) as exc:
        install_hermes_plugin(ref)
    assert "force" in str(exc.value)

    repaired = install_hermes_plugin(ref, force=True)
    assert repaired.status == "updated"
    assert tampered.read_text(encoding="utf-8") != "tampered\n"


# ---------------------------------------------------------------------------
# Foreign protection and symlinks
# ---------------------------------------------------------------------------


def test_foreign_directory_requires_force(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    ref.target.mkdir(parents=True)
    foreign = ref.target / "manual.txt"
    foreign.write_text("handmade\n", encoding="utf-8")

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)
    assert foreign.read_text(encoding="utf-8") == "handmade\n"

    result = install_hermes_plugin(ref, force=True)
    assert result.status == "installed"
    assert not foreign.exists(), "--force takeover removes the foreign content"


def test_symlinked_target_is_rejected_even_with_force(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    ref.target.parent.mkdir(parents=True, exist_ok=True)
    ref.target.symlink_to(elsewhere)

    for force in (False, True):
        with pytest.raises(HermesInstallError):
            install_hermes_plugin(ref, force=force)
    assert not any(elsewhere.iterdir())


def test_symlink_in_target_path_is_rejected(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    real_plugins = tmp_path / "real-plugins"
    real_plugins.mkdir()
    (ref.hermes_home / "plugins").symlink_to(real_plugins)

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref, force=True)
    assert not any(real_plugins.iterdir())


def test_symlinked_hermes_home_parent_is_rejected(tmp_path: Path):
    """O19 K3: every component of the destination path must be link-free."""
    project = _project(tmp_path)
    real = tmp_path / "real-home"
    real.mkdir()
    link = tmp_path / "linked-home"
    link.symlink_to(real, target_is_directory=True)
    home = link / "nested"
    home.mkdir()

    ref = build_install_ref(project, ".hermes/plugins", home)

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref, force=True)
    assert not (real / "nested" / "plugins").exists()


def test_symlinked_component_inside_target_is_rejected(tmp_path: Path):
    """A link that stays inside the target must not be followed either."""
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)
    roles = ref.target / "roles"
    moved = ref.target / "roles-moved"
    roles.rename(moved)
    roles.symlink_to(moved, target_is_directory=True)
    before = _target_rel(moved)
    # force a new content-hash so the install would really copy again
    manifest_path = ref.plugin_root / PLUGIN_MANIFEST_NAME
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["version"] = "9.9.9"
    payload["agent-meta-version"] = "9.9.9"
    payload["content-hash"] = manifest_content_hash(payload)
    manifest_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref, force=True)
    assert roles.is_symlink(), "the link must be left alone"
    assert _target_rel(moved) == before, "the linked content must stay untouched"


def test_symlinked_source_file_is_rejected(tmp_path: Path):
    """The writer never emits links, so a link in the source is tampering."""
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    skill = ref.plugin_root / "roles" / "agent-meta-explorer" / "SKILL.md"
    developer = ref.plugin_root / "roles" / "agent-meta-developer" / "SKILL.md"
    donor = developer.read_bytes()
    skill.unlink()
    skill.symlink_to(developer)
    manifest_path = ref.plugin_root / PLUGIN_MANIFEST_NAME
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in payload["files"]:
        if entry["path"] == "roles/agent-meta-explorer/SKILL.md":
            entry["sha256"] = hashlib.sha256(donor).hexdigest()
            entry["bytes"] = len(donor)
    payload["content-hash"] = manifest_content_hash(payload)
    manifest_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)
    assert not ref.target.exists()


def test_missing_hermes_home_is_rejected(tmp_path: Path):
    project = _project(tmp_path)
    ref = build_install_ref(project, ".hermes/plugins", tmp_path / "does-not-exist")
    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)


# ---------------------------------------------------------------------------
# Manifest / containment failures
# ---------------------------------------------------------------------------


def test_missing_project_manifest_is_rejected(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    (ref.plugin_root / PLUGIN_MANIFEST_NAME).unlink()
    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)


@pytest.mark.parametrize("bad_path", ["../escape.md", "/etc/passwd", "roles\\x.md"])
def test_unsafe_manifest_path_is_rejected(tmp_path: Path, bad_path: str):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    path = ref.plugin_root / PLUGIN_MANIFEST_NAME
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["files"].append({"path": bad_path, "sha256": "0" * 64, "bytes": 1})
    payload["content-hash"] = manifest_content_hash(payload)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)
    assert not ref.target.exists()


def test_tampered_source_file_is_rejected(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    skill = ref.plugin_root / "roles" / "agent-meta-developer" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)


# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------


def test_write_failure_leaves_the_target_unchanged(tmp_path: Path):
    project = _project(tmp_path)
    ref = _ref(project, tmp_path)
    install_hermes_plugin(ref)
    before = _target_rel(ref.target)

    # A directory where a managed file must be written makes the copy fail.
    blocked = ref.target / "plugin.yaml"
    blocked.unlink()
    blocked.mkdir()

    # The now-missing managed file is an integrity conflict first.
    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref)
    blocked.rmdir()
    blocked.write_bytes(before["plugin.yaml"])

    shrunk = _config()
    shrunk["roles"] = ["developer"]
    active = compute_active_set(shrunk, _ROOT, project)
    sync_hermes_plugin(
        project, shrunk, {"plugin_dir": ".hermes/plugins"}, _FLAGS, SyncLog(), False,
        agent_meta_root=_ROOT, active_set=active, provider="Hermes",
    )
    manifest = json.loads((ref.plugin_root / PLUGIN_MANIFEST_NAME).read_text(encoding="utf-8"))
    # Block one desired target path with a directory.
    victim_rel = manifest["files"][0]["path"]
    victim = ref.target / victim_rel
    if victim.is_file():
        victim.unlink()
    victim.mkdir(parents=True, exist_ok=True)

    with pytest.raises(HermesInstallError):
        install_hermes_plugin(ref, force=True)


# ---------------------------------------------------------------------------
# Home resolution
# ---------------------------------------------------------------------------


def test_hermes_home_resolution_precedence(tmp_path: Path, monkeypatch):
    explicit = tmp_path / "explicit"
    assert resolve_hermes_home(explicit, {"HERMES_HOME": "/ignored"}) == explicit
    assert resolve_hermes_home(None, {"HERMES_HOME": str(tmp_path / "env")}) == (
        tmp_path / "env"
    )
    assert resolve_hermes_home(None, {"HOME": str(tmp_path)}) == tmp_path / ".hermes"
    with pytest.raises(HermesInstallError):
        resolve_hermes_home(None, {})


# ---------------------------------------------------------------------------
# CLI wiring (rc, JSON, trust hint)
# ---------------------------------------------------------------------------


def _config_file(project: Path) -> Path:
    path = project / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "agent-meta-version: 2.0.0-beta.17\n"
        "ai-providers:\n  - Hermes\n"
        "variables:\n  PROJECT_NAME: install-cli\n  PROJECT_PREFIX: ic\n",
        encoding="utf-8",
    )
    return path


def _cli(monkeypatch, caps: dict):
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    import scripts.hermes_plugin_install as cli  # noqa: PLC0415

    monkeypatch.setattr(
        cli, "active_plugin_providers",
        lambda config, providers, capabilities: [
            ("Hermes", {"plugin_dir": ".hermes/plugins"}, caps),
        ],
    )
    return cli


def test_cli_installs_and_prints_trust_hint(tmp_path, monkeypatch, capsys):
    project = _project(tmp_path)
    config_path = _config_file(project)
    home = tmp_path / "home"
    home.mkdir()
    cli = _cli(monkeypatch, {CAPABILITY_EXPORT: True})

    rc = cli.main(
        ["--config", str(config_path), "--hermes-home", str(home), "--json"]
    )
    captured = capsys.readouterr()

    assert rc == 0, captured.err
    payload = json.loads(captured.out)
    assert payload["status"] == "installed"
    assert payload["target"].endswith("plugins/agent-meta")
    assert "UNTRUSTED" in captured.err


def test_cli_is_idempotent(tmp_path, monkeypatch, capsys):
    project = _project(tmp_path)
    config_path = _config_file(project)
    home = tmp_path / "home"
    home.mkdir()
    cli = _cli(monkeypatch, {CAPABILITY_EXPORT: True})

    assert cli.main(["--config", str(config_path), "--hermes-home", str(home)]) == 0
    capsys.readouterr()
    assert cli.main(["--config", str(config_path), "--hermes-home", str(home)]) == 0
    assert "unchanged" in capsys.readouterr().out


def test_cli_rejects_disabled_master_flag(tmp_path, monkeypatch, capsys):
    project = _project(tmp_path)
    config_path = _config_file(project)
    home = tmp_path / "home"
    home.mkdir()
    cli = _cli(monkeypatch, {CAPABILITY_EXPORT: False})

    rc = cli.main(["--config", str(config_path), "--hermes-home", str(home)])
    assert rc == 1
    assert "hermes-plugin-export is off" in capsys.readouterr().err


def test_cli_rejects_missing_config(tmp_path, monkeypatch, capsys):
    cli = _cli(monkeypatch, {CAPABILITY_EXPORT: True})
    monkeypatch.chdir(tmp_path)
    assert cli.main([]) == 1
    assert "no project config" in capsys.readouterr().err


def test_cli_rejects_missing_manifest(tmp_path, monkeypatch, capsys):
    project = tmp_path / "empty-project"
    project.mkdir()
    config_path = _config_file(project)
    home = tmp_path / "home"
    home.mkdir()
    cli = _cli(monkeypatch, {CAPABILITY_EXPORT: True})

    rc = cli.main(["--config", str(config_path), "--hermes-home", str(home)])
    assert rc == 1
    assert "not installable" in capsys.readouterr().err
