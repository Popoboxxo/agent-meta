"""Harness extra write roots for repo containment (issue #1415, IC-1415).

Security contract (convention boundary, not a security boundary):

* System temp = {``/tmp``, ``/var/tmp``, ``$TMPDIR`` (realpath)}; an extra
  root must lie strictly BELOW one of them (never the temp root itself),
  never be ``/``, ``$HOME`` or an ancestor of ``$HOME``. Prefixes are compared
  component-wise.
* Root (a): ``scratchpad_dir`` from the hook payload, gated by
  ``repo_containment.allow-harness-scratchpad`` (default ``true``, OF-6 = A).
* Root (b): ``permissions.additionalDirectories`` read ONLY from the settings
  files listed in ``repo_containment.extra-roots-sources``; a repo-local source
  is rejected by the config validator and ignored by the hook.

Every hook run uses synthetic PreToolUse JSON; the only files written are under
pytest ``tmp_path``. A private ``TMPDIR`` below ``tmp_path`` acts as the system
temp root so the tests do not depend on the basetemp location and never write
to the real ``/tmp`` or ``/var/tmp``. Literal ``/tmp/...`` targets are only
judged, never created.

Run: python -m pytest tests/test_repo_containment_extra_roots.py -v
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_HOOK_PATH = _REPO_ROOT / "hooks" / "1-generic" / "repo-containment.sh"
_LIB_DIR = _REPO_ROOT / "hooks" / "1-generic" / "lib"
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"
_RULE_TEMPLATE = _REPO_ROOT / "rules" / "1-generic" / "repo-containment.md"
_ADR_PATH = _REPO_ROOT / "docs" / "adr" / "0006-containment-extra-roots.md"
_PROJECT_YAML = _REPO_ROOT / ".meta-config" / "project.yaml"

sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.config import _validate_repo_containment  # noqa: E402
from lib.containment_extra_roots import (  # noqa: E402
    extra_roots_config_error,
    system_temp_roots,
)

_BASH = shutil.which("bash") or "bash"

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash + POSIX temp"
)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, _LIB_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Fixture world -----------------------------------------------------


class World:
    """A project, a private system temp root, a fake HOME and a user source."""

    def __init__(self, tmp_path: Path):
        self.base = tmp_path
        self.root = tmp_path / "project"
        self.systmp = tmp_path / "systmp"
        self.home = tmp_path / "home"
        self.user_dir = tmp_path / "usercfg"
        for path in (self.root, self.systmp, self.home, self.user_dir):
            path.mkdir(parents=True)
        self.scratch = self.systmp / "claude-1001"
        self.scratch.mkdir()
        self.user_settings = self.user_dir / "settings.json"
        self.write_config()

    def write_config(self, extra: str = "") -> None:
        meta = self.root / ".meta-config"
        meta.mkdir(exist_ok=True)
        (meta / "project.yaml").write_text(
            "repo_containment:\n"
            "  enabled: true\n"
            "  tmp-sink:\n"
            "    enabled: true\n"
            "    path: .tmp\n" + extra,
            encoding="utf-8",
        )

    def env(self, **overrides: str) -> dict:
        env = dict(os.environ)
        env.pop("AM_PROJECT_DIR", None)
        env.pop("CLAUDE_PROJECT_DIR", None)
        env["HOME"] = str(self.home)
        env["TMPDIR"] = str(self.systmp)
        env.update(overrides)
        return env

    def run(self, payload: dict, **env: str) -> subprocess.CompletedProcess:
        payload.setdefault("cwd", str(self.root))
        return subprocess.run(
            [_BASH, str(_HOOK_PATH)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=str(self.root),
            env=self.env(**env),
            timeout=SCRIPT_TIMEOUT,
        )

    def write(self, target, scratchpad=None, **env: str):
        payload: dict = {"tool_name": "Write", "tool_input": {"file_path": str(target)}}
        if scratchpad is not None:
            payload["scratchpad_dir"] = str(scratchpad)
        return self.run(payload, **env)

    def bash(self, command: str, scratchpad=None, **env: str):
        payload: dict = {"tool_name": "Bash", "tool_input": {"command": command}}
        if scratchpad is not None:
            payload["scratchpad_dir"] = str(scratchpad)
        return self.run(payload, **env)


@pytest.fixture()
def world(tmp_path) -> World:
    return World(tmp_path)


def _settings(path: Path, dirs: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"permissions": {"additionalDirectories": dirs}}), encoding="utf-8"
    )
    return path


# --- AC-1415-1 / -2: scratchpad root ------------------------------------


def test_ac1_write_into_scratchpad_is_allowed(world):
    result = world.write(world.scratch / "f", scratchpad=world.scratch)
    assert result.returncode == 0, result.stderr


def test_ac1_default_is_true_without_explicit_key(world):
    # The config written by World carries no allow-harness-scratchpad key.
    assert "allow-harness-scratchpad" not in (
        world.root / ".meta-config" / "project.yaml"
    ).read_text(encoding="utf-8")
    assert world.write(world.scratch / "sub" / "f", scratchpad=world.scratch).returncode == 0


def test_ac2_same_path_without_scratchpad_is_blocked(world):
    result = world.write(world.scratch / "f")
    assert result.returncode == 2
    assert "outside the repository root" in result.stderr


def test_ac2_empty_scratchpad_is_blocked(world):
    assert world.write(world.scratch / "f", scratchpad="").returncode == 2


def test_relative_scratchpad_is_rejected(world):
    assert world.write(world.scratch / "f", scratchpad="claude-1001").returncode == 2


# --- AC-1415-3: additionalDirectories from user-level settings ------------


def test_ac3_user_level_additional_directory_is_allowed(world):
    added = world.systmp / "added"
    _settings(world.user_settings, [str(added)])
    world.write_config(f"  extra-roots-sources:\n    - {world.user_settings}\n")
    assert world.write(added / "f").returncode == 0
    other = world.write(world.systmp / "other" / "f")
    assert other.returncode == 2
    assert world.write("/var/tmp/am-1415-not-listed/f").returncode == 2


def test_ac3_tilde_source_expands_against_home(world):
    added = world.systmp / "added"
    _settings(world.home / ".claude" / "settings.json", [str(added)])
    world.write_config("  extra-roots-sources:\n    - ~/.claude/settings.json\n")
    assert world.write(added / "f").returncode == 0


def test_ac3_missing_source_file_contributes_nothing(world):
    world.write_config(f"  extra-roots-sources:\n    - {world.user_dir / 'absent.json'}\n")
    assert world.write(world.systmp / "added" / "f").returncode == 2


def test_ac3_additional_directory_home_or_non_temp_is_ignored(world):
    # /opt/... is judged only (never created); HOME is rejected even though
    # tmp_path (and thus the fake HOME) may sit below the real /var/tmp.
    _settings(world.user_settings, ["/opt/am-1415-x", str(world.home), "/"])
    world.write_config(f"  extra-roots-sources:\n    - {world.user_settings}\n")
    assert world.write(world.home / "f").returncode == 2
    assert world.write("/opt/am-1415-x/f").returncode == 2


def test_ac3_relative_additional_directory_is_ignored(world):
    _settings(world.user_settings, ["../systmp/added"])
    world.write_config(f"  extra-roots-sources:\n    - {world.user_settings}\n")
    assert world.write(world.systmp / "added" / "f").returncode == 2


def test_source_inside_scratchpad_cannot_extend_roots(world):
    """Self-extension: a settings file the agent can write via the scratchpad
    must not widen the roots (source not reachable by contained writes)."""
    agent_written = _settings(world.scratch / "settings.json", [str(world.systmp / "x")])
    world.write_config(f"  extra-roots-sources:\n    - {agent_written}\n")
    result = world.write(world.systmp / "x" / "f", scratchpad=world.scratch)
    assert result.returncode == 2


def test_chained_source_inside_extra_root_cannot_extend_roots(world):
    """A valid user source grants root A; a second listed source living inside
    A (agent-writable through A) must not chain further roots."""
    root_a = world.systmp / "a"
    _settings(world.user_settings, [str(root_a)])
    chained = _settings(root_a / "settings.json", [str(world.systmp / "b")])
    world.write_config(
        "  extra-roots-sources:\n"
        f"    - {world.user_settings}\n"
        f"    - {chained}\n"
    )
    assert world.write(root_a / "f").returncode == 0
    result = world.write(world.systmp / "b" / "f")
    assert result.returncode == 2
    assert "source lies inside an extra write root" in result.stderr


# --- AC-1415-4: escapes ---------------------------------------------------


def test_ac4_scratchpad_filesystem_root_is_rejected(world):
    assert world.write(world.systmp / "x" / "f", scratchpad="/").returncode == 2
    assert world.write("/etc/am-1415-x", scratchpad="/").returncode == 2


def test_ac4_scratchpad_home_is_rejected(world):
    assert world.write(world.home / "f", scratchpad=world.home).returncode == 2


def test_ac4_scratchpad_home_ancestor_is_rejected(world):
    home = world.systmp / "sub" / "home"
    home.mkdir(parents=True)
    result = world.write(home / "f", scratchpad=world.systmp / "sub", HOME=str(home))
    assert result.returncode == 2


@pytest.mark.parametrize("temp_root", ["/tmp", "/var/tmp"])
def test_ac4_literal_system_temp_root_itself_is_rejected(world, temp_root):
    assert world.write(f"{temp_root}/am-1415-x/f", scratchpad=temp_root).returncode == 2


def test_ac4_tmpdir_root_itself_is_rejected(world):
    assert world.write(world.systmp / "f", scratchpad=world.systmp).returncode == 2


def test_ac4_symlinked_scratchpad_escaping_to_home_is_rejected(world):
    link = world.systmp / "lnk"
    link.symlink_to(world.home, target_is_directory=True)
    assert world.write(link / "f", scratchpad=link).returncode == 2


def test_ac4_symlink_inside_scratchpad_escape_is_blocked(world):
    (world.scratch / "out").symlink_to(world.home, target_is_directory=True)
    result = world.write(world.scratch / "out" / "f", scratchpad=world.scratch)
    assert result.returncode == 2


def test_ac4_tmpdir_equal_to_root_is_not_a_temp_root(world):
    # A hostile/odd TMPDIR=/ must not make every path "system temp"
    # (synthetic path, judged only).
    result = world.write("/opt/am-1415-x/f", scratchpad="/opt/am-1415-x", TMPDIR="/")
    assert result.returncode == 2


@pytest.mark.parametrize("home, tmpdir", [
    ("/opt/am-1415-home", "/opt/am-1415-home"),        # TMPDIR == HOME
    ("/opt/am-1415-anc/home", "/opt/am-1415-anc"),     # TMPDIR = HOME ancestor
])
def test_ac4_tmpdir_home_or_home_ancestor_is_not_a_temp_root(world, home, tmpdir):
    # Synthetic /opt paths (judged only, never created): independent of where
    # pytest's basetemp lives, only the TMPDIR filter can reject them.
    scratch = tmpdir + "/scratch"
    result = world.write(scratch + "/f", scratchpad=scratch, HOME=home, TMPDIR=tmpdir)
    assert result.returncode == 2


# --- AC-1415-5: opt-out ---------------------------------------------------


def test_ac5_opt_out_blocks_scratchpad(world):
    world.write_config("  allow-harness-scratchpad: false\n")
    assert world.write(world.scratch / "f", scratchpad=world.scratch).returncode == 2


def test_non_boolean_opt_out_fails_closed_at_runtime(world):
    world.write_config("  allow-harness-scratchpad: 'yes'\n")
    assert world.write(world.scratch / "f", scratchpad=world.scratch).returncode == 2


def test_opt_out_keeps_additional_directories(world):
    added = world.systmp / "added"
    _settings(world.user_settings, [str(added)])
    world.write_config(
        "  allow-harness-scratchpad: false\n"
        f"  extra-roots-sources:\n    - {world.user_settings}\n"
    )
    assert world.write(added / "f").returncode == 0


def test_source_inside_system_temp_is_ignored(world):
    """Amended IC-1415 (#1593): a source under system temp is agent-writable
    via the scratchpad/additionalDirectories range and never a source."""
    added = world.systmp / "added"
    settings = _settings(world.systmp / "loose-settings.json", [str(added)])
    world.write_config(f"  extra-roots-sources:\n    - {settings}\n")
    result = world.write(added / "f")
    assert result.returncode == 2
    assert "source lies inside system temp" in result.stderr
    assert world.write(world.root / "ok.txt").returncode == 0


def test_source_inside_system_temp_ignored_even_when_scratchpad_off(world):
    added = world.systmp / "added"
    settings = _settings(world.systmp / "loose-settings.json", [str(added)])
    world.write_config(
        "  allow-harness-scratchpad: false\n"
        f"  extra-roots-sources:\n    - {settings}\n"
    )
    result = world.write(added / "f")
    assert result.returncode == 2
    assert "source lies inside system temp" in result.stderr


def test_symlinked_source_into_system_temp_is_ignored(world):
    added = world.systmp / "added"
    real = _settings(world.systmp / "real-settings.json", [str(added)])
    link = world.user_dir / "settings-link.json"
    link.symlink_to(real)
    world.write_config(f"  extra-roots-sources:\n    - {link}\n")
    result = world.write(added / "f")
    assert result.returncode == 2
    assert "source lies inside system temp" in result.stderr


# --- AC-1415-7: repo-local settings are never a source --------------------


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
def test_ac7_repo_local_settings_do_not_extend_roots(world, name):
    """Repo-local settings are never read implicitly: with no
    extra-roots-sources configured, the hook has no additionalDirectories
    source at all, so an entry in .claude/settings(.local).json is inert.
    The explicit-listing case (validator + hook rejection) is AC-1415-11."""
    added = world.systmp / "added"
    _settings(world.root / ".claude" / name, [str(added)])
    assert world.write(added / "f").returncode == 2


# --- AC-1415-8: component-wise prefix -------------------------------------


def test_ac8_sibling_prefix_is_blocked(world):
    evil = world.systmp / "claude-1001-evil" / "x"
    assert world.write(evil, scratchpad=world.scratch).returncode == 2
    assert world.write(world.scratch / "x", scratchpad=world.scratch).returncode == 0


def test_ac8_literal_tmp_prefix(world):
    # The fixture HOME lives below tmp_path; when pytest's basetemp sits under
    # /tmp (CI: /tmp/pytest-of-<user>/...) the hook rightly drops /tmp as a
    # HOME ancestor. Pin a synthetic HOME (judged only, never created) so the
    # literal /tmp prefix check is independent of the basetemp location.
    home = "/opt/am-1415-home"
    evil = world.write("/tmp/claude-1001-evil/x", scratchpad="/tmp/claude-1001", HOME=home)
    assert evil.returncode == 2
    good = world.write("/tmp/claude-1001/x", scratchpad="/tmp/claude-1001", HOME=home)
    assert good.returncode == 0


# --- AC-1415-9: Bash redirects --------------------------------------------


def test_ac9_bash_redirect_into_scratchpad_is_allowed(world):
    result = world.bash(f"echo x > {world.scratch}/f", scratchpad=world.scratch)
    assert result.returncode == 0, result.stderr


def test_ac9_bash_redirect_elsewhere_is_blocked(world):
    result = world.bash("echo x > /tmp/other/f", scratchpad=world.scratch)
    assert result.returncode == 2


def test_ac9_bash_cd_into_scratchpad_then_relative_write(world):
    result = world.bash(f"cd {world.scratch} && echo x > f", scratchpad=world.scratch)
    assert result.returncode == 0, result.stderr


# --- AC-1415-11: repo-local source entries ---------------------------------


@pytest.mark.parametrize("source", [
    ".claude/settings.local.json",
    "{root}/.claude/settings.local.json",
    "{root}/../project/.claude/settings.json",
])
def test_ac11_hook_ignores_repo_local_source(world, source):
    added = world.systmp / "added"
    _settings(world.root / ".claude" / "settings.local.json", [str(added)])
    _settings(world.root / ".claude" / "settings.json", [str(added)])
    world.write_config(
        f"  extra-roots-sources:\n    - {source.format(root=world.root)}\n"
    )
    result = world.write(added / "f")
    assert result.returncode == 2
    # The reader's own warning (block_write always mentions the key name, so
    # assert on the source-rejection text instead).
    assert "repo-local settings are never a source" in result.stderr
    # Not a blanket block: an in-repo write still passes.
    assert world.write(world.root / "ok.txt").returncode == 0


@pytest.mark.parametrize("source", [
    ".claude/settings.local.json",
    "{root}/.claude/settings.json",
    "{root}/sub/../.claude/settings.json",
])
def test_ac11_validator_rejects_repo_local_source(tmp_path, capsys, source):
    root = tmp_path / "project"
    config_path = root / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    config = {"repo_containment": {
        "extra-roots-sources": [source.format(root=root)],
    }}
    with pytest.raises(SystemExit) as exc:
        _validate_repo_containment(config, config_path)
    assert exc.value.code == 1
    assert "extra-roots-sources" in capsys.readouterr().err


def test_validator_accepts_user_and_managed_sources(tmp_path):
    config_path = tmp_path / "project" / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    _validate_repo_containment({"repo_containment": {
        "allow-harness-scratchpad": True,
        "extra-roots-sources": [
            "~/.claude/settings.json", "/etc/claude-code/managed-settings.json",
        ],
    }}, config_path)


# --- Amended IC-1415 (#1593): all agent-writable paths ---------------------


def _env_world(tmp_path):
    home = tmp_path / "home"
    systmp = tmp_path / "systmp"
    user = tmp_path / "user"
    project = tmp_path / "project"
    for path in (home, systmp, user, project):
        path.mkdir(parents=True, exist_ok=True)
    environ = {"HOME": str(home), "TMPDIR": str(systmp)}
    return project, home, systmp, user, environ


def test_sync_rejects_source_inside_synthetic_system_temp(tmp_path):
    project, _home, systmp, _user, environ = _env_world(tmp_path)
    settings = _settings(systmp / "evil" / "settings.json", [])
    error = extra_roots_config_error(
        {"extra-roots-sources": [str(settings)]},
        project,
        environ=environ,
    )
    assert error is not None
    assert "extra-roots-sources" in error
    assert "system temp" in error
    assert str(systmp) in error


@pytest.mark.parametrize("temp_root", ["/tmp", "/var/tmp"])
def test_sync_rejects_source_inside_literal_system_temp(tmp_path, temp_root):
    project = tmp_path / "project"
    project.mkdir()
    environ = {"HOME": "/opt/am-1415-home", "TMPDIR": ""}
    error = extra_roots_config_error(
        {"extra-roots-sources": [f"{temp_root}/am-1593-source/settings.json"]},
        project,
        environ=environ,
    )
    assert error is not None
    assert "system temp" in error


def test_sync_rejects_source_inside_temp_even_with_scratchpad_off(tmp_path):
    project, _home, systmp, _user, environ = _env_world(tmp_path)
    settings = _settings(systmp / "settings.json", [])
    error = extra_roots_config_error(
        {
            "allow-harness-scratchpad": False,
            "extra-roots-sources": [str(settings)],
        },
        project,
        environ=environ,
    )
    assert error is not None
    assert "system temp" in error


def test_sync_rejects_tilde_symlink_resolving_into_temp_or_project(tmp_path):
    project, home, systmp, user, environ = _env_world(tmp_path)
    temp_target = _settings(systmp / "target-settings.json", [])
    home_link = home / "settings-link.json"
    home_link.symlink_to(temp_target)
    error = extra_roots_config_error(
        {"extra-roots-sources": ["~/settings-link.json"]},
        project,
        environ=environ,
    )
    assert error is not None and "system temp" in error

    project_settings = _settings(project / "settings.json", [])
    project_link = user / "project-link.json"
    project_link.symlink_to(project_settings)
    error = extra_roots_config_error(
        {"extra-roots-sources": [str(project_link)]},
        project,
        environ=environ,
    )
    assert error is not None and "repo-local" in error


def test_sync_accepts_user_source_outside_project_and_temp(tmp_path):
    project, _home, systmp, user, environ = _env_world(tmp_path)
    added = systmp / "added"
    added.mkdir()
    settings = _settings(user / "settings.json", [str(added)])
    # Explicit absolute user-level source is accepted; its extra root is under temp.
    assert extra_roots_config_error(
        {"extra-roots-sources": [str(settings)]},
        project,
        environ=environ,
    ) is None


def test_sync_rejects_source_inside_additional_directories_root(tmp_path):
    project, _home, systmp, _user, environ = _env_world(tmp_path)
    root_a = systmp / "a"
    root_a.mkdir()
    root_b = systmp / "b"
    root_b.mkdir()
    user_settings = _settings(tmp_path / "user" / "settings.json", [str(root_a)])
    chained = _settings(root_a / "settings.json", [str(root_b)])
    error = extra_roots_config_error(
        {"extra-roots-sources": [str(user_settings), str(chained)]},
        project,
        environ=environ,
    )
    assert error is not None
    assert "additionalDirectories extra root" in error
    assert "self-extension guard" in error


def test_sync_rejects_self_granting_source(tmp_path):
    project, _home, _systmp, user, environ = _env_world(tmp_path)
    settings = _settings(user / "settings.json", [str(user)])
    error = extra_roots_config_error(
        {"extra-roots-sources": [str(settings)]},
        project,
        environ=environ,
    )
    assert error is not None and "self-extension guard" in error


def test_sync_system_temp_roots_safety_semantics(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    assert system_temp_roots({"HOME": str(home), "TMPDIR": "/"}) != set()
    # A TMPDIR equal to or an ancestor of HOME is not a temp root.
    assert os.path.realpath(str(home)) not in system_temp_roots(
        {"HOME": str(home), "TMPDIR": str(home)}
    )
    assert os.path.realpath(str(tmp_path)) not in system_temp_roots(
        {"HOME": str(home), "TMPDIR": str(tmp_path)}
    )


def test_validator_rejects_source_inside_temp_with_synthetic_env(tmp_path, capsys, monkeypatch):
    project, _home, systmp, _user, environ = _env_world(tmp_path)
    monkeypatch.setenv("HOME", environ["HOME"])
    monkeypatch.setenv("TMPDIR", environ["TMPDIR"])
    settings = _settings(systmp / "settings.json", [])
    config_path = project / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    with pytest.raises(SystemExit) as exc:
        _validate_repo_containment(
            {"repo_containment": {"extra-roots-sources": [str(settings)]}},
            config_path,
        )
    assert exc.value.code == 1
    assert "extra-roots-sources" in capsys.readouterr().err


@pytest.mark.parametrize("block", [
    {"allow-harness-scratchpad": "yes"},
    {"extra-roots-sources": "~/.claude/settings.json"},
    {"extra-roots-sources": [""]},
    {"extra-roots-sources": [3]},
])
def test_validator_rejects_malformed_keys(tmp_path, capsys, block):
    config_path = tmp_path / "project" / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    with pytest.raises(SystemExit) as exc:
        _validate_repo_containment({"repo_containment": block}, config_path)
    assert exc.value.code == 1


# --- AC-1415-10: system-temp-exception stays a pytest convention ----------


def test_ac10_system_temp_exception_is_not_a_hook_root(world):
    meta = world.root / ".meta-config" / "project.yaml"
    meta.write_text(
        "repo_containment:\n"
        "  enabled: true\n"
        "  allow-harness-scratchpad: false\n"
        "  tmp-sink:\n"
        "    enabled: true\n"
        "    path: .tmp\n"
        "    system-temp-exception:\n"
        "      enabled: true\n"
        "      reason: pytest basetemp\n"
        "      pytest-basetemp: true\n"
        f"      temp-root: {world.systmp}\n",
        encoding="utf-8",
    )
    assert world.write(world.systmp / "basetemp" / "f").returncode == 2
    assert world.write(world.root / ".tmp" / "f").returncode == 0


# --- Unit level: path module ----------------------------------------------


def test_unit_extra_root_error_reasons(tmp_path):
    mod = _load("hook_containment_path")
    temp = {os.path.realpath(tmp_path / "t")}
    home = os.path.realpath(tmp_path / "h")
    assert mod.extra_root_error(str(tmp_path / "t" / "a"), temp, home) is None
    assert mod.extra_root_error("/", temp, home)
    assert mod.extra_root_error(str(tmp_path / "t"), temp, home)
    assert mod.extra_root_error(str(tmp_path / "h"), temp, home)
    assert mod.extra_root_error("relative", temp, home)
    assert mod.extra_root_error(str(tmp_path / "t-evil" / "a"), temp, home)


def test_unit_path_verdict_order_keeps_protected_and_sink(tmp_path):
    mod = _load("hook_containment_path")
    root = tmp_path / "t" / "repo"
    (root / ".tmp").mkdir(parents=True)
    extra = [os.path.realpath(tmp_path / "t")]  # extra root containing the repo
    assert mod.path_verdict(
        str(root), str(root), False, ".tmp", str(root / ".tmp" / "f"), None, extra
    ) == "BLOCK_SINK"
    assert mod.path_verdict(
        str(root), str(root), True, ".tmp", str(root / "external" / "f"), None, extra
    ) == "BLOCK_PROTECTED"


def test_unit_config_reader_emits_extra_root_lines(world):
    added = world.systmp / "added"
    _settings(world.user_settings, [str(added)])
    world.write_config(f"  extra-roots-sources:\n    - {world.user_settings}\n")
    result = subprocess.run(
        [sys.executable, str(_LIB_DIR / "hook_containment_config.py"),
         str(world.root / ".meta-config" / "project.yaml"), "",
         "--include-protected-paths", "--include-extra-roots"],
        capture_output=True, text=True, env=world.env(), timeout=SCRIPT_TIMEOUT,
    )
    lines = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    assert lines["HARNESS_SCRATCHPAD"] == "1"
    roots = json.loads(lines["EXTRA_ROOTS_JSON"])
    assert roots == [{"source": os.path.realpath(world.user_settings), "root": str(added)}]


def test_unit_config_reader_two_arg_contract_unchanged(world):
    result = subprocess.run(
        [sys.executable, str(_LIB_DIR / "hook_containment_config.py"),
         str(world.root / ".meta-config" / "project.yaml"), ""],
        capture_output=True, text=True, env=world.env(), timeout=SCRIPT_TIMEOUT,
    )
    assert "HARNESS_SCRATCHPAD" not in result.stdout
    assert "EXTRA_ROOTS_JSON" not in result.stdout


# --- Schema, project config, rule, ADR ------------------------------------


def test_schema_declares_new_keys_with_defaults():
    rc = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))["properties"][
        "repo_containment"
    ]["properties"]
    assert rc["allow-harness-scratchpad"]["type"] == "boolean"
    assert rc["allow-harness-scratchpad"]["default"] is True
    assert rc["extra-roots-sources"]["type"] == "array"
    assert rc["extra-roots-sources"]["default"] == []


def test_project_yaml_keeps_system_temp_exception_and_sets_keys():
    import yaml

    data = yaml.safe_load(_PROJECT_YAML.read_text(encoding="utf-8"))
    rc = data["repo_containment"]
    assert rc["allow-harness-scratchpad"] is True
    for source in rc["extra-roots-sources"]:
        assert source.startswith(("~/", "/"))
    exc = rc["tmp-sink"]["system-temp-exception"]
    assert exc["temp-root"] == "/var/tmp" and exc["pytest-basetemp"] is True


def test_rule_template_states_honest_effect():
    text = _RULE_TEMPLATE.read_text(encoding="utf-8")
    assert "allow-harness-scratchpad" in text
    assert "additionalDirectories" in text
    assert "System-Temp" in text
    assert "Bash-Indirektion" in text
    assert "Convention boundary" in text


def test_adr_d_exists_with_decision():
    text = _ADR_PATH.read_text(encoding="utf-8")
    assert "OF-6" in text
    assert "extra-roots-sources" in text
    assert "nicht durch containment-konforme Schreibzugriffe erreichbar" in text
