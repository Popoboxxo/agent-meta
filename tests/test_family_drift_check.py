"""IC-8: ``--check`` reports family contract drift (#877).

Covers AC-17: with an unchanged checkout/pin, ``sync.py --check`` exits 0 when
every family contract artifact is current and exits 1 with a report naming the
pending materialization when a managed data file is missing or modified, or
when a managed artifact became stale (canon file removed). Also pins the
stage-6 abort path (AC-15): an invalid contract raises ``family.contract-invalid``
and the sync exits non-zero without partial family output.

Run: python3 -m pytest tests/test_family_drift_check.py -q --basetemp=/var/tmp/agent-meta-pytest
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_PY = REPO_ROOT / "scripts" / "sync.py"
VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()

CANON = "https://github.com/org/ha-gauge-canon"
CHECKOUT = "external/ha-gauge-canon"
FAMILY_DIR = Path(".meta-config") / "family"
JSON_NAME = "ha-gauge-entities.json"
SIDECAR_NAME = "ha-gauge-entities.meta.yaml"
CONTRACT_YAML = (
    "version: 2\n"
    "entities:\n"
    "  alpha:\n"
    '    unit: "\u00b0C"\n'
)


# ---------------------------------------------------------------------------
# Fixture project: a member repo with a real (local) pinned canon checkout
# ---------------------------------------------------------------------------


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "git", "-c", "user.email=family-test@example.com",
            "-c", "user.name=family-test", *args,
        ],
        cwd=cwd, capture_output=True, text=True, check=True,
    )


def _canon_pin(project_root: Path) -> str:
    """Create the pinned canon checkout as a real git repo; return its HEAD."""
    canon = project_root / CHECKOUT
    canon.mkdir(parents=True)
    _write(
        canon / "family.yaml",
        f"family: ha-gauge\ncanon: {CANON}\nmembers: [family-fixture]\n",
    )
    _write(canon / "contracts" / "entities.yaml", CONTRACT_YAML)
    _git(canon, "init", "-q")
    _git(canon, "add", "-A")
    _git(canon, "commit", "-qm", "canon")
    return _git(canon, "rev-parse", "HEAD").stdout.strip()


def _project_yaml(project_root: Path, pin: str) -> Path:
    lines = [
        f"agent-meta-version: {VERSION}",
        "ai-providers: [Claude]",
        "dod-preset: rapid-prototyping",
        "roles:",
        "- orchestrator",
        "- developer",
        "- git",
        "project:",
        "  name: family-fixture",
        "  prefix: ff",
        "  short: family-fixture",
        "variables:",
        "  PROJECT_NAME: family-fixture",
        "  PROJECT_DESCRIPTION: Family stage-six fixture.",
        "  PROJECT_GOAL: Prove family drift and idempotence.",
        "  GIT_PLATFORM: GitHub",
        "  GIT_REMOTE_URL: https://github.com/example/family-fixture",
        "  GIT_MAIN_BRANCH: main",
        "rules-preset: default",
        "speech-mode: full",
        "tier-preset: Normal",
        "max-parallel-agents: 2",
        "conventions-preset: default",
        "family:",
        "  slug: ha-gauge",
        f"  canon: {CANON}",
        "  member: family-fixture",
        f"  checkout: {CHECKOUT}",
        f"  pinned_commit: {pin}",
        "  classes: [rules, snippets, contracts]",
    ]
    return _write(
        project_root / ".meta-config" / "project.yaml",
        "\n".join(lines) + "\n",
    )


def _family_project(tmp_path: Path) -> Path:
    project_root = tmp_path / "project"
    project_root.mkdir()
    _project_yaml(project_root, _canon_pin(project_root))
    return project_root


def _run_sync(project_root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable, str(SYNC_PY),
            "--config", str(project_root / ".meta-config" / "project.yaml"),
            *extra,
        ],
        capture_output=True, text=True, cwd=str(project_root),
        timeout=180, check=False,
    )


# ---------------------------------------------------------------------------
# AC-17: --check is clean on current state, dirty on missing/modified/stale
# ---------------------------------------------------------------------------


def test_check_is_clean_after_materializing_sync(tmp_path):
    project_root = _family_project(tmp_path)

    first = _run_sync(project_root)
    assert first.returncode == 0, first.stderr
    assert (project_root / FAMILY_DIR / JSON_NAME).is_file()
    assert (project_root / FAMILY_DIR / SIDECAR_NAME).is_file()

    check = _run_sync(project_root, "--check")
    assert check.returncode == 0, check.stdout + check.stderr
    assert "up to date" in check.stdout


def test_check_reports_missing_and_modified_contract_json(tmp_path):
    project_root = _family_project(tmp_path)
    assert _run_sync(project_root).returncode == 0
    data_file = project_root / FAMILY_DIR / JSON_NAME

    data_file.unlink()
    missing = _run_sync(project_root, "--check")
    assert missing.returncode == 1, missing.stdout + missing.stderr
    assert JSON_NAME in missing.stdout
    assert "out of sync" in missing.stderr
    assert not data_file.exists(), "--check must never write"

    assert _run_sync(project_root).returncode == 0
    data_file.write_text('{\n  "version": 99\n}\n', encoding="utf-8")
    modified = _run_sync(project_root, "--check")
    assert modified.returncode == 1, modified.stdout + modified.stderr
    assert JSON_NAME in modified.stdout
    assert "out of sync" in modified.stderr


def test_check_reports_stale_removal(tmp_path):
    project_root = _family_project(tmp_path)
    assert _run_sync(project_root).returncode == 0
    (project_root / CHECKOUT / "contracts" / "entities.yaml").unlink()

    stale = _run_sync(project_root, "--check")

    assert stale.returncode == 1, stale.stdout + stale.stderr
    assert "DELETE" in stale.stdout
    assert JSON_NAME in stale.stdout
    # The dry run modelled the removal -- it must not have executed it.
    assert (project_root / FAMILY_DIR / JSON_NAME).exists()
    assert (project_root / FAMILY_DIR / SIDECAR_NAME).exists()


# ---------------------------------------------------------------------------
# AC-15: an invalid contract aborts the stage (FamilyError -> SyncError)
# ---------------------------------------------------------------------------


def test_invalid_contract_aborts_the_sync_without_partial_output(tmp_path):
    project_root = _family_project(tmp_path)
    _write(
        project_root / CHECKOUT / "contracts" / "entities.yaml",
        "entities: [unclosed\n",
    )

    result = _run_sync(project_root)

    assert result.returncode != 0
    assert "family.contract-invalid" in result.stderr
    assert not (project_root / FAMILY_DIR).exists(), "no partial family output"
