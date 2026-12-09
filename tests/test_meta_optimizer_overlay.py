"""Optimizer x local config overlay (issue #832, spec IC-7 / AC-20..22).

The optimizer binds a proposal to the raw ``project.yaml`` text AND the local
overlay: ``local_overlay_sha256`` is recorded, shadowed candidates are dropped
with reason ``overlay-shadowed``, a changed overlay invalidates the proposal
and an accepted shadowed ID is rejected on apply. ``--no-local-config`` turns
the binding off.

Every real case drives a full render, so the runs are grouped behind
module-scoped fixtures to keep the number of ``sync.py`` invocations low.

Run: python -m pytest tests/test_meta_optimizer_overlay.py -q
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SYNC = _REPO_ROOT / "scripts" / "sync.py"
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import meta_optimizer as mo  # noqa: E402
from lib.config import read_version  # noqa: E402

_SINK_SUBDIR = ("scratch", "out", "meta-optimizer")
_RUN_TIMEOUT = 900
_TARGET_ID = "OPT-no-effect:variables.PROJECT_PREFIX"

_CONFIG_TEXT = (
    'agent-meta-version: "' + read_version(_REPO_ROOT) + '"\n'
    "ai-providers:\n"
    "- Claude\n"
    "dod-preset: rapid-prototyping\n"
    "repo_containment:\n"
    "  tmp-sink:\n"
    "    enabled: true\n"
    "    path: scratch/out\n"
    "variables:\n"
    "  PROJECT_NAME: optimizeroverlay\n"
    "  PROJECT_PREFIX: op\n"
    "  UNUSED_SMALL: deadsmall\n"
)
_OVERLAY_TEXT = "variables:\n  PROJECT_PREFIX: local\n  UNUSED_SMALL: shadowed\n"


# --- pure helpers -----------------------------------------------------------

def test_overlay_shadows_matrix():
    overlay = {"variables": {"X": None, "M": {"leaf": 1}, "S": "scalar",
                             "L": [1, 2]}}
    # exact path present -- even with a null value
    assert mo._overlay_shadows("variables.X", overlay) is True
    # ancestor replaced by a scalar / list
    assert mo._overlay_shadows("variables.S.child", overlay) is True
    assert mo._overlay_shadows("variables.L.0", overlay) is True
    # ancestor is a mapping without the leaf -> not shadowed
    assert mo._overlay_shadows("variables.M.other", overlay) is False
    # unrelated path
    assert mo._overlay_shadows("dod-preset", overlay) is False


def test_local_overlay_sha256_absent_and_json_base(tmp_path):
    yaml_path = tmp_path / "project.yaml"
    yaml_path.write_text("a: 1\n", encoding="utf-8")
    assert mo.local_overlay_sha256(yaml_path) is None
    overlay = Path(str(yaml_path) + ".local")
    overlay.write_text("variables: {}\n", encoding="utf-8")
    assert mo.local_overlay_sha256(yaml_path) == hashlib.sha256(
        overlay.read_bytes()).hexdigest()
    json_path = tmp_path / "project.json"
    json_path.write_text("{}", encoding="utf-8")
    Path(str(json_path) + ".local").write_text("a: 1\n", encoding="utf-8")
    assert mo.local_overlay_sha256(json_path) is None


# --- real runs --------------------------------------------------------------

def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_SYNC), "--config", ".meta-config/project.yaml", *args],
        cwd=str(root), capture_output=True, text=True, timeout=_RUN_TIMEOUT,
    )


def _latest_run(root: Path) -> Path:
    base = root.joinpath(*_SINK_SUBDIR)
    runs = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
    assert runs, "no optimizer run directory"
    return runs[-1]


def _init_project(root: Path) -> Path:
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    config_path = root / ".meta-config" / "project.yaml"
    config_path.write_text(_CONFIG_TEXT, encoding="utf-8")
    (root / ".meta-config" / "project.yaml.local").write_text(_OVERLAY_TEXT,
                                                              encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=str(root), check=True)
    return config_path


@pytest.fixture(scope="module")
def proposed(tmp_path_factory):
    """One real proposal run with a shadowing overlay; reused by the apply cases."""
    root = tmp_path_factory.mktemp("mo-overlay")
    _init_project(root)
    result = _run(root, "--optimize-config", "--json")
    assert result.returncode == 0, result.stderr[-2500:]
    run_dir = _latest_run(root)
    proposal = json.loads((run_dir / "proposal.json").read_text(encoding="utf-8"))
    return {"root": root, "run_dir": run_dir, "proposal": proposal,
            "proposal_path": run_dir / "proposal.json"}


def test_proposal_binds_overlay_and_drops_shadowed(proposed):
    """AC-20 (hash) + AC-21 (drop): the proposal sees base and overlay."""
    proposal = proposed["proposal"]
    overlay = proposed["root"] / ".meta-config" / "project.yaml.local"
    assert proposal["local_overlay_sha256"] == hashlib.sha256(
        overlay.read_bytes()).hexdigest()
    assert _TARGET_ID not in [c["id"] for c in proposal["candidates"]]
    assert [_TARGET_ID, "overlay-shadowed"] in proposal["dropped"]


def test_apply_rejects_shadowed_candidate(proposed):
    """AC-21: accepting a shadowed ID is rejected as ``overlay-shadowed``."""
    result = _run(
        proposed["root"], "--apply-config-patch", str(proposed["proposal_path"]),
        "--accept", _TARGET_ID, "--dry-run", "--json")
    assert result.returncode == 1, result.stdout[-1500:] + result.stderr[-2500:]
    report = json.loads(result.stdout)
    assert [_TARGET_ID, "overlay-shadowed"] in report["rejected"]


def test_apply_rejects_changed_overlay(proposed):
    """AC-20: a changed overlay invalidates the proposal (nothing written)."""
    root = proposed["root"]
    overlay = root / ".meta-config" / "project.yaml.local"
    original = overlay.read_bytes()
    accepted = _TARGET_ID
    try:
        overlay.write_text(_OVERLAY_TEXT + "max-parallel-agents: 3\n", encoding="utf-8")
        result = _run(
            root, "--apply-config-patch", str(proposed["proposal_path"]),
            "--accept", accepted, "--dry-run", "--json")
    finally:
        overlay.write_bytes(original)
    assert result.returncode == 1, result.stdout[-1500:] + result.stderr[-2500:]
    report = json.loads(result.stdout)
    assert report["code"] == "meta-optimizer.stale-proposal"
    assert any("local overlay changed" in err for err in report["errors"])


@pytest.fixture(scope="module")
def no_local(tmp_path_factory):
    """AC-22: one real run with --no-local-config."""
    root = tmp_path_factory.mktemp("mo-overlay-nolocal")
    _init_project(root)
    result = _run(root, "--optimize-config", "--json", "--no-local-config")
    assert result.returncode == 0, result.stderr[-2500:]
    run_dir = _latest_run(root)
    return json.loads((run_dir / "proposal.json").read_text(encoding="utf-8"))


def test_no_local_config_unbinds_overlay(no_local):
    assert no_local["local_overlay_sha256"] is None
    assert no_local["dropped"] == []
