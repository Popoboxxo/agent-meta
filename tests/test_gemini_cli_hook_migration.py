"""Predecessor hook-surface cleanup on a surface switch (issue #1430, PR C).

Covers ``scripts/lib/hooks.py::_cleanup_predecessor_hook_surface``: when a
project switches ``provider-options.<Provider>.surface-profile``, the managed
hook surface of the previously selected profile -- its registration artifact,
its ``.agent-meta-managed`` indexes and the files those indexes list -- is
removed, and nothing else. Only stems listed in the predecessor's own index are
removed; foreign registrations, files and indexes stay (spec IC-6,
AC-1430-7).

The tests call the helper directly with a synthetic registry slice (profile
names ``gemini-cli`` / ``antigravity``); the end-to-end case against the real
registry belongs to the profile-activation task.

Run: python3 -m pytest tests/test_gemini_cli_hook_migration.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_SCRIPTS_DIR = _TESTS_DIR.parent / "scripts"
for _path in (str(_TESTS_DIR), str(_SCRIPTS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_ac01_render_identity as matrix  # noqa: E402
from lib.hooks import (  # noqa: E402
    GEMINI_CLI_ADAPTER_SCRIPT,
    _cleanup_predecessor_hook_surface,
    _remove_predecessor_surface_files,
)
from lib.io import dry_run_overlay, overlay_snapshot  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_PROVIDER = "Gemini"
_CLI_HOOKS_DIR = ".gemini/hooks"
_CLI_SETTINGS = ".gemini/settings.json"
_AGY_HOOKS_DIR = ".agents/hooks"
_AGY_ARTIFACT = ".agents/hooks.json"
_ANCHOR = "${GEMINI_PROJECT_DIR}"
_MARKER = {"managed": "agent-meta managed -- do not edit manually"}

#: Synthetic registry slice: the block default registers in the Antigravity
#: artifact, `gemini-cli` switches to the CLI settings surface and
#: `antigravity` inherits the block values.
_REGISTRY = {
    _PROVIDER: {
        "settings_file": _CLI_SETTINGS,
        "hooks_dir": _AGY_HOOKS_DIR,
        "hooks_config_file": _AGY_ARTIFACT,
        "hook_protocol": "antigravity-hooks-json",
        "surface-profiles": {
            "gemini-cli": {
                "hook_protocol": "gemini-cli-settings-json",
                "hooks_dir": _CLI_HOOKS_DIR,
                "hooks_config_file": None,
            },
            "antigravity": {"hook_product": "antigravity"},
        },
    }
}

#: The overlaid entry `sync_hooks` would pass as `current_entry` per selection.
_CURRENT = {
    None: {},
    "gemini-cli": {
        "settings_file": _CLI_SETTINGS,
        "hooks_dir": _CLI_HOOKS_DIR,
        "hook_protocol": "gemini-cli-settings-json",
    },
    "antigravity": {
        "settings_file": _CLI_SETTINGS,
        "hooks_dir": _AGY_HOOKS_DIR,
        "hooks_config_file": _AGY_ARTIFACT,
        "hook_protocol": "antigravity-hooks-json",
    },
}


def _select(profile: str | None) -> dict:
    if profile is None:
        return {}
    return {"provider-options": {_PROVIDER: {"surface-profile": profile}}}


def _run(monkeypatch, root: Path, profile: str | None, dry_run: bool = False) -> SyncLog:
    """Call the helper with the synthetic registry.

    The helper imports ``load_providers_config`` locally from ``lib.providers``
    (cycle pattern), so the patch targets that module's binding -- patching
    ``lib.hooks`` would not intercept a local import.
    """
    monkeypatch.setattr(
        "lib.providers.load_providers_config", lambda *args, **kwargs: _REGISTRY
    )
    log = SyncLog()
    _cleanup_predecessor_hook_surface(
        root, root, _PROVIDER, _select(profile), _CURRENT[profile], log, dry_run
    )
    return log


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------

def _write_json(root: Path, rel: str, document) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(document, str):
        path.write_text(document, encoding="utf-8")
    else:
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_index(root: Path, hooks_dir: str, names, subdir: str = "") -> Path:
    directory = root / hooks_dir / subdir if subdir else root / hooks_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / ".agent-meta-managed"
    path.write_text("".join(f"{name}\n" for name in names), encoding="utf-8")
    return path


def _write_script(root: Path, hooks_dir: str, name: str, subdir: str = "") -> Path:
    directory = root / hooks_dir / subdir if subdir else root / hooks_dir
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    return path


def _agy_document(*hook_names: str) -> dict:
    return {**{"_agent-meta": _MARKER}, **{
        name: {"PreToolUse": [{
            "matcher": "*",
            "hooks": [{"type": "command",
                       "command": f"bash ../hooks/antigravity-json-adapter.sh {name}.sh"}],
        }]}
        for name in hook_names
    }}


def _cli_command(filename: str, anchor: bool = False) -> str:
    if anchor:
        return (f'AM_PROJECT_DIR="{_ANCHOR}" bash "{_ANCHOR}"/{_CLI_HOOKS_DIR}/'
                f"{GEMINI_CLI_ADAPTER_SCRIPT} {filename}")
    return f"bash {_CLI_HOOKS_DIR}/{filename}"


def _handler_commands(document: dict, event: str) -> list[str]:
    return [
        handler["command"]
        for entry in document["hooks"].get(event, [])
        for handler in entry.get("hooks", [])
    ]


# ---------------------------------------------------------------------------
# Direction 1: Antigravity -> Gemini CLI
# ---------------------------------------------------------------------------

def test_switching_to_gemini_cli_cleans_antigravity_registration_only(
    tmp_path, monkeypatch
):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    document = _load_json(agy)
    document["user-hook"] = {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "bash ../hooks/user-hook.sh"}]}]}
    agy.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    agy_index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    agy_script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")
    # The current surface's own deployed state must survive untouched.
    cli_index = _write_index(tmp_path, _CLI_HOOKS_DIR, ["orchestrator-guard.sh"])
    cli_script = _write_script(tmp_path, _CLI_HOOKS_DIR, "orchestrator-guard.sh")
    settings = _write_json(tmp_path, _CLI_SETTINGS, {
        "mcpServers": {"playwright": {"command": "npx"}},
        "hooks": {"BeforeTool": [{"hooks": [
            {"type": "command", "command": _cli_command("orchestrator-guard.sh")}]}]},
    })
    settings_before = settings.read_text(encoding="utf-8")

    log = _run(monkeypatch, tmp_path, "gemini-cli")

    document = _load_json(agy)
    assert "orchestrator-guard" not in document
    assert "user-hook" in document
    # Only the predecessor surface: the current surface is untouched.
    assert settings.read_text(encoding="utf-8") == settings_before
    assert cli_index.exists() and cli_script.exists()
    # A foreign registration keeps the predecessor artifact and its index.
    assert agy_index.exists() and agy_script.exists()
    assert not log.warnings, log.warnings


# ---------------------------------------------------------------------------
# Direction 2: Gemini CLI -> Antigravity
# ---------------------------------------------------------------------------

def test_switching_to_antigravity_cleans_gemini_settings_hooks_only(
    tmp_path, monkeypatch
):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    agy_index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    agy_script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")
    agy_before = agy.read_text(encoding="utf-8")
    settings = _write_json(tmp_path, _CLI_SETTINGS, {
        "mcpServers": {"playwright": {"command": "npx"}},
        "hooks": {
            # Mixed entry: one managed handler, one foreign handler.
            "BeforeTool": [{"hooks": [
                {"type": "command",
                 "command": _cli_command("orchestrator-guard.sh", anchor=True)},
                {"type": "command", "command": "bash /opt/user/custom-hook.sh"},
            ]}],
            # Fully managed event: removed entirely.
            "AfterTool": [{"hooks": [
                {"type": "command", "command": _cli_command("repo-containment.sh")}]}],
            # Foreign non-list value: kept untouched, warned about.
            "SessionStart": {"not": "a list"},
        },
    })
    cli_index = _write_index(
        tmp_path, _CLI_HOOKS_DIR, ["orchestrator-guard.sh", "repo-containment.sh"])
    cli_scripts = [
        _write_script(tmp_path, _CLI_HOOKS_DIR, name)
        for name in ("orchestrator-guard.sh", "repo-containment.sh")
    ]

    log = _run(monkeypatch, tmp_path, "antigravity")

    document = _load_json(settings)
    assert document["mcpServers"] == {"playwright": {"command": "npx"}}
    assert "AfterTool" not in document["hooks"]
    assert document["hooks"]["SessionStart"] == {"not": "a list"}
    assert _handler_commands(document, "BeforeTool") == ["bash /opt/user/custom-hook.sh"]
    # The current (Antigravity) surface is never cleaned.
    assert agy.read_text(encoding="utf-8") == agy_before
    assert agy_index.exists() and agy_script.exists()
    # Foreign registrations keep the predecessor index and its scripts.
    assert cli_index.exists() and all(path.exists() for path in cli_scripts)
    assert any("SessionStart" in w and "not a list" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# Foreign content, full deletion, error paths
# ---------------------------------------------------------------------------

def test_foreign_entries_keep_the_artifact_and_its_scripts(tmp_path, monkeypatch):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    document = _load_json(agy)
    document["user-hook"] = {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "bash ../hooks/user-hook.sh"}]}]}
    agy.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    log = _run(monkeypatch, tmp_path, "gemini-cli")

    document = _load_json(agy)
    assert set(document) == {"user-hook"}
    # No managed key remains -- the provenance marker goes with them.
    assert "_agent-meta" not in document
    assert index.exists() and script.exists()
    assert not log.warnings, log.warnings


def test_fully_managed_artifact_is_deleted_with_index_and_scripts(
    tmp_path, monkeypatch
):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    top_index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    top_script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")
    lib_index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["hook_common.sh"], subdir="lib")
    lib_script = _write_script(tmp_path, _AGY_HOOKS_DIR, "hook_common.sh", subdir="lib")
    gates_index = _write_index(
        tmp_path, _AGY_HOOKS_DIR, ["pre-release-check.sh"], subdir="release-gates")
    gates_script = _write_script(
        tmp_path, _AGY_HOOKS_DIR, "pre-release-check.sh", subdir="release-gates")
    # A file that no index lists is project-owned and must survive.
    foreign = _write_script(tmp_path, _AGY_HOOKS_DIR, "user-hook.sh")

    _run(monkeypatch, tmp_path, "gemini-cli")

    assert not agy.exists()
    for path in (top_index, top_script, lib_index, lib_script, gates_index, gates_script):
        assert not path.exists(), path
    assert foreign.exists()
    # Emptied managed subdirectories are removed; the dir with a foreign file stays.
    assert not (tmp_path / _AGY_HOOKS_DIR / "lib").exists()
    assert not (tmp_path / _AGY_HOOKS_DIR / "release-gates").exists()
    assert (tmp_path / _AGY_HOOKS_DIR).is_dir()


def test_index_lines_are_only_unlinked_as_regular_files(tmp_path):
    """`..` passes a bare-name check and a directory entry would abort the
    sync: both are warned about and skipped, the regular file is removed."""
    index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["..", "subdir", "real.sh"])
    subdir = tmp_path / _AGY_HOOKS_DIR / "subdir"
    subdir.mkdir()
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "real.sh")

    log = SyncLog()
    _remove_predecessor_surface_files(tmp_path, _AGY_HOOKS_DIR, log, dry_run=False)

    assert subdir.is_dir()
    assert not script.exists()
    assert not index.exists()
    assert any("'..'" in w and "bare filename" in w for w in log.warnings), log.warnings
    assert any("'subdir'" in w and "regular file" in w for w in log.warnings), log.warnings


def test_missing_predecessor_index_warns_and_deletes_nothing(tmp_path, monkeypatch):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    before = agy.read_text(encoding="utf-8")
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    log = _run(monkeypatch, tmp_path, "gemini-cli")

    assert agy.read_text(encoding="utf-8") == before
    assert script.exists()
    assert any(".agent-meta-managed" in w for w in log.warnings), log.warnings

    # A shared settings.json without a hooks block (MCP/context only) never had
    # a hook registration -- nothing to clean, so no warning either.
    root = tmp_path / "settings-only"
    root.mkdir()
    settings = _write_json(root, _CLI_SETTINGS, {
        "mcpServers": {"playwright": {"command": "npx"}},
        "hooks": {},
    })
    settings_before = settings.read_text(encoding="utf-8")

    log = _run(monkeypatch, root, "antigravity")

    assert settings.read_text(encoding="utf-8") == settings_before
    assert not log.warnings, log.warnings


@pytest.mark.parametrize("content", ["{not valid json\n", "[]\n"])
def test_malformed_predecessor_artifact_warns_and_deletes_nothing(
    tmp_path, monkeypatch, content
):
    artifact = _write_json(tmp_path, _AGY_ARTIFACT, content)
    index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    log = _run(monkeypatch, tmp_path, "gemini-cli")

    assert artifact.read_text(encoding="utf-8") == content
    assert index.exists() and script.exists()
    assert log.warnings


# ---------------------------------------------------------------------------
# Dry run: the would-be state is recorded, the disk stays untouched
# ---------------------------------------------------------------------------

def test_dry_run_reports_without_deleting(tmp_path, monkeypatch):
    # Deletion case: the fully managed Antigravity artifact goes away.
    root = tmp_path / "delete-case"
    root.mkdir()
    agy = _write_json(root, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    index = _write_index(root, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(root, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    with dry_run_overlay() as pending:
        _run(monkeypatch, root, "gemini-cli", dry_run=True)
        writes, removals = overlay_snapshot(pending)

    assert agy.exists() and index.exists() and script.exists()
    assert not writes
    assert {agy.resolve(), index.resolve(), script.resolve()} <= removals

    # Update case: settings.json would lose its hooks block content.
    root = tmp_path / "update-case"
    root.mkdir()
    settings = _write_json(root, _CLI_SETTINGS, {
        "mcpServers": {"playwright": {"command": "npx"}},
        "hooks": {"BeforeTool": [{"hooks": [
            {"type": "command", "command": _cli_command("orchestrator-guard.sh")}]}]},
    })
    index = _write_index(root, _CLI_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(root, _CLI_HOOKS_DIR, "orchestrator-guard.sh")
    before = settings.read_text(encoding="utf-8")

    with dry_run_overlay() as pending:
        _run(monkeypatch, root, "antigravity", dry_run=True)
        writes, removals = overlay_snapshot(pending)

    assert settings.read_text(encoding="utf-8") == before
    assert index.exists() and script.exists()
    pending_settings = json.loads(writes[settings.resolve()])
    assert pending_settings["hooks"] == {}
    assert pending_settings["mcpServers"] == {"playwright": {"command": "npx"}}
    assert {index.resolve(), script.resolve()} <= removals


# ---------------------------------------------------------------------------
# Guard cases
# ---------------------------------------------------------------------------

def test_no_profile_selection_performs_no_cleanup(tmp_path, monkeypatch):
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    before = agy.read_text(encoding="utf-8")
    index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    log = _run(monkeypatch, tmp_path, None)

    assert agy.read_text(encoding="utf-8") == before
    assert index.exists() and script.exists()
    assert not log.actions and not log.warnings


def test_current_artifact_is_never_cleaned(tmp_path, monkeypatch):
    # Under the `antigravity` selection the block default resolves to the same
    # (artifact, hooks_dir) as the current surface -- it must be skipped.
    agy = _write_json(tmp_path, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    before = agy.read_text(encoding="utf-8")
    index = _write_index(tmp_path, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    script = _write_script(tmp_path, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    log = _run(monkeypatch, tmp_path, "antigravity")

    assert agy.read_text(encoding="utf-8") == before
    assert index.exists() and script.exists()
    assert not log.actions and not log.warnings


# ---------------------------------------------------------------------------
# End-to-end: real registry, one real sync
# ---------------------------------------------------------------------------

def test_profile_switch_end_to_end_cleans_antigravity_and_writes_settings(tmp_path):
    """Real registry, one sync: a project carrying the old Antigravity artifact
    and index (block default surface) that now selects gemini-cli gets the
    settings.json registration and loses the predecessor surface (#1430 IC-6,
    AC-1430-7, plan Task 6).
    """
    project = tmp_path / "switch"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        f"ai-providers:\n- {_PROVIDER}\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n"
        f"provider-options:\n  {_PROVIDER}:\n    surface-profile: gemini-cli\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    old_artifact = _write_json(project, _AGY_ARTIFACT, _agy_document("orchestrator-guard"))
    old_index = _write_index(project, _AGY_HOOKS_DIR, ["orchestrator-guard.sh"])
    old_script = _write_script(project, _AGY_HOOKS_DIR, "orchestrator-guard.sh")

    result = matrix._run_sync(project, "--init")

    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    settings = _load_json(project / _CLI_SETTINGS)
    assert any(
        f"{GEMINI_CLI_ADAPTER_SCRIPT} orchestrator-guard.sh" in command
        for command in _handler_commands(settings, "BeforeTool")
    ), settings.get("hooks")
    assert (project / _CLI_HOOKS_DIR / "orchestrator-guard.sh").is_file()
    assert not old_artifact.exists()
    assert not old_index.exists()
    assert not old_script.exists()
