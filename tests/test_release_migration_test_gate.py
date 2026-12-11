"""Regression tests for hooks/2-platform/release-gates/hacs-release-migration-test-gate.sh.

The gate is a HACS-platform release gate (#1106 E): when ``manifest.VERSION``
differs from the last git tag (a release is being prepared) and the
integration defines an ``async_migrate_entry`` handler, the project's tests
must reference the migration entry points. Otherwise the release is blocked.

The gate is a bash script deployed into ``<hooks_dir>/release-gates/`` next to
``<hooks_dir>/lib/hook_common.sh``; these tests reproduce that layout in a
temp dir and invoke the gate as a real subprocess.

Run: python -m pytest tests/test_release_migration_test_gate.py -v
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parent.parent
_GATE_SOURCE = (
    _REPO_ROOT / "hooks" / "2-platform" / "release-gates"
    / "hacs-release-migration-test-gate.sh"
)
_HOOK_LIB = _REPO_ROOT / "hooks" / "1-generic" / "lib" / "hook_common.sh"

_BASH = shutil.which("bash") or "bash"

pytestmark = pytest.mark.skipif(
    sys.platform not in ("win32", "linux", "darwin"), reason="requires bash"
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True,
        check=True, timeout=SCRIPT_TIMEOUT,
    )


@pytest.fixture
def project(tmp_path):
    """Temp project with the deployed hook layout, a manifest and a git repo."""
    hooks = tmp_path / "hooks"
    (hooks / "release-gates").mkdir(parents=True)
    (hooks / "lib").mkdir()
    shutil.copy(_GATE_SOURCE, hooks / "release-gates" / "release-migration-test-gate.sh")
    shutil.copy(_HOOK_LIB, hooks / "lib" / "hook_common.sh")

    component = tmp_path / "custom_components" / "demo"
    component.mkdir(parents=True)
    (component / "manifest.json").write_text(
        '{\n  "domain": "demo",\n  "version": "1.0.0"\n}\n', encoding="utf-8"
    )
    (component / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "tests").mkdir()

    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "init")
    _git(tmp_path, "tag", "v1.0.0")
    return tmp_path


def _run_gate(project: Path, *, enabled: bool = True) -> subprocess.CompletedProcess:
    env = {"PROJECT_ROOT": str(project), "PATH": "/usr/bin:/bin:/usr/local/bin"}
    if enabled:
        env["PRE_RELEASE_GATE_ENABLED"] = "true"
    return subprocess.run(
        [_BASH, str(project / "hooks" / "release-gates" / "release-migration-test-gate.sh")],
        capture_output=True,
        text=True,
        cwd=str(project),
        env=env,
        timeout=SCRIPT_TIMEOUT,
    )


def _set_version(project: Path, version: str) -> None:
    (project / "custom_components" / "demo" / "manifest.json").write_text(
        '{\n  "domain": "demo",\n  "version": "%s"\n}\n' % version, encoding="utf-8"
    )


def _add_migration_handler(project: Path) -> None:
    (project / "custom_components" / "demo" / "__init__.py").write_text(
        "async def async_migrate_entry(hass, entry):\n    return True\n",
        encoding="utf-8",
    )


def _add_migration_test(project: Path) -> None:
    (project / "tests" / "test_migration.py").write_text(
        "async def test_migration():\n    # asserts er.async_migrate_entries was awaited\n"
        "    assert True\n",
        encoding="utf-8",
    )


def test_disabled_by_default_is_a_noop(project):
    _set_version(project, "2.0.0")
    _add_migration_handler(project)

    result = _run_gate(project, enabled=False)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[SKIP]" in result.stdout


def test_version_matches_last_tag_passes(project):
    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[PASS]" in result.stdout


def test_version_bump_without_migration_handler_passes(project):
    _set_version(project, "2.0.0")

    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "no async_migrate_entry handler" in result.stdout


def test_version_bump_with_migration_without_test_fails(project):
    _set_version(project, "2.0.0")
    _add_migration_handler(project)

    result = _run_gate(project)

    assert result.returncode == 1, result.stdout + result.stderr
    assert "[FAIL]" in result.stdout
    assert "async_migrate_entry" in result.stdout


def test_version_bump_with_migration_and_test_passes(project):
    _set_version(project, "2.0.0")
    _add_migration_handler(project)
    _add_migration_test(project)

    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "migration test found" in result.stdout


def test_migration_test_in_component_test_dir_is_found(project):
    _set_version(project, "2.0.0")
    _add_migration_handler(project)
    component_tests = project / "custom_components" / "demo" / "tests"
    component_tests.mkdir()
    (component_tests / "test_migrate.py").write_text(
        "def test_migrate_entry():\n    assert async_migrate_entry\n", encoding="utf-8"
    )

    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr


def test_no_tag_skips(project):
    _set_version(project, "2.0.0")
    _add_migration_handler(project)
    _git(project, "tag", "-d", "v1.0.0")

    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "no git tag" in result.stdout


def test_not_a_git_checkout_skips(tmp_path):
    hooks = tmp_path / "hooks"
    (hooks / "release-gates").mkdir(parents=True)
    (hooks / "lib").mkdir()
    shutil.copy(_GATE_SOURCE, hooks / "release-gates" / "release-migration-test-gate.sh")
    shutil.copy(_HOOK_LIB, hooks / "lib" / "hook_common.sh")
    component = tmp_path / "custom_components" / "demo"
    component.mkdir(parents=True)
    (component / "manifest.json").write_text('{"version": "2.0.0"}\n', encoding="utf-8")
    (component / "__init__.py").write_text(
        "async def async_migrate_entry(hass, entry):\n    return True\n", encoding="utf-8"
    )

    result = _run_gate(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "not a git checkout" in result.stdout


def test_no_manifest_skips(project):
    (project / "custom_components" / "demo" / "manifest.json").unlink()

    result = _run_gate(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "no custom_components" in result.stdout
