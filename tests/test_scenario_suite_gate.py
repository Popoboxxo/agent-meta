"""Tests for the built-in ``scenario-suite`` release gate.

A built-in gate is a hard release gate in every release-checklist mode: exit 1
blocks the release. Dev speed profiles must never weaken it.

Run: python -m pytest tests/test_scenario_suite_gate.py -q
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.timeouts import SCRIPT_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GATE_SOURCE = (
    _REPO_ROOT / "hooks" / "1-generic" / "release-gates" / "scenario-suite.sh"
)
_HOOK_COMMON = _REPO_ROOT / "hooks" / "1-generic" / "lib" / "hook_common.sh"
# Deployed copy in THIS repo (the framework releases from its own checkout).
_DEPLOYED_GATE = (
    _REPO_ROOT / ".agents" / "hooks" / "release-gates" / "scenario-suite.sh"
)

_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

_gate_test = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


def _deploy_gate(tmp_path: Path) -> Path:
    """Lay out a minimal deployed hooks/ tree around the gate source."""
    gate_dir = tmp_path / "hooks" / "release-gates"
    lib_dir = tmp_path / "hooks" / "lib"
    gate_dir.mkdir(parents=True)
    lib_dir.mkdir(parents=True)
    shutil.copyfile(_GATE_SOURCE, gate_dir / "scenario-suite.sh")
    shutil.copyfile(_HOOK_COMMON, lib_dir / "hook_common.sh")
    return gate_dir / "scenario-suite.sh"


def _run_gate(gate: Path, project_root: Path, **env_overrides: str):
    env = os.environ.copy()
    env["PROJECT_ROOT"] = str(project_root)
    # An inherited override from the caller's shell must never decide what
    # "no explicit opt-in" means for the test.
    env.pop("PRE_RELEASE_GATE_ENABLED", None)
    env.update(env_overrides)
    return subprocess.run(
        ["bash", str(gate)],
        cwd=project_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=SCRIPT_TIMEOUT,
    )


def test_gate_metadata_declares_manual_opt_in() -> None:
    text = _GATE_SOURCE.read_text(encoding="utf-8")
    assert "# hook: scenario-suite" in text
    assert "# event: Manual" in text
    assert "# enabled_by_default: false" in text
    assert "SCENARIO_PROFILE=release" in text


@_gate_test
def test_gate_is_disabled_without_env_or_config(tmp_path: Path) -> None:
    """No env override, no synced config: the gate must self-skip.

    The raw template still carries the unsubstituted
    ``{{RELEASE_GATE_ENABLED_DEFAULT}}`` placeholder, so this pins the
    header contract (``enabled_by_default: false``) end to end: an
    unconfigured or never-synced copy never runs the full catalog.
    """
    gate = _deploy_gate(tmp_path)
    result = _run_gate(gate, tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[SKIP] scenario-suite: gate disabled" in result.stdout
    assert "[INFO] scenario-suite: full scenario suite" not in result.stdout


def test_config_opt_in_resolves_to_enabled() -> None:
    """Explicit opt-in paths stay intact (preset default off, project on)."""
    from lib.dod import resolve_release_gates

    assert resolve_release_gates({}, _REPO_ROOT).get("scenario-suite") is False
    opted_in = resolve_release_gates(
        {"release-gates": {"scenario-suite": {"enabled": True}}}, _REPO_ROOT
    )
    assert opted_in["scenario-suite"] is True


def test_deployed_gate_bakes_the_disabled_default() -> None:
    """The default in code matches the header for the framework itself.

    ``.agents/hooks/release-gates/scenario-suite.sh`` is this repo's own
    deployed copy; a baked ``true`` there would silently re-enable the full
    catalog for every local release run despite ``enabled_by_default: false``.
    """
    if not _DEPLOYED_GATE.exists():
        pytest.skip("no deployed hook tree in this checkout")
    text = _DEPLOYED_GATE.read_text(encoding="utf-8")
    assert "PRE_RELEASE_GATE_ENABLED:=false" in text
    assert "PRE_RELEASE_GATE_ENABLED:=true" not in text
    assert "# enabled_by_default: false" in text


@_gate_test
def test_disabled_gate_self_skips(tmp_path: Path) -> None:
    gate = _deploy_gate(tmp_path)
    result = _run_gate(gate, tmp_path, PRE_RELEASE_GATE_ENABLED="false")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[SKIP] scenario-suite: gate disabled" in result.stdout


@_gate_test
def test_enabled_gate_skips_when_framework_is_missing(tmp_path: Path) -> None:
    gate = _deploy_gate(tmp_path)
    result = _run_gate(gate, tmp_path, PRE_RELEASE_GATE_ENABLED="true",
                       AGENT_META_ROOT="")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[SKIP] scenario-suite: no agent-meta checkout" in result.stdout


@_gate_test
def test_failing_full_suite_blocks_release_and_uses_release_profile(tmp_path: Path) -> None:
    gate = _deploy_gate(tmp_path)
    framework = tmp_path / "fw"
    (framework / "scripts").mkdir(parents=True)
    (framework / "tests" / "scenarios").mkdir(parents=True)
    (framework / "scripts" / "sync.py").write_text("# stub\n", encoding="utf-8")
    probe = tmp_path / "profile.txt"
    runner = framework / "tests" / "scenarios" / "run.sh"
    runner.write_text(
        '#!/bin/bash\nprintf "%s" "${SCENARIO_PROFILE:-unset}" > "$PROBE"\nexit 7\n',
        encoding="utf-8",
    )
    runner.chmod(0o755)

    result = _run_gate(gate, tmp_path, PRE_RELEASE_GATE_ENABLED="true",
                       AGENT_META_ROOT=str(framework), PROBE=str(probe))

    assert result.returncode == 7, result.stdout + result.stderr
    assert "[FAIL] scenario-suite: full scenario suite failed" in result.stdout
    assert probe.read_text(encoding="utf-8") == "release"
