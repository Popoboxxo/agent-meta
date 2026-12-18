"""IC-6/IC-8: family sync idempotence, pin stability and rollback (#877).

Covers AC-16 (a pin bump with the same normalized data keeps the ``.json``
data artifact byte-equal while the sidecar updates ``family-source``/``pin``;
removing the key removes every managed family artifact and leaves foreign
files untouched with a WARN), AC-17 (a sync without the key does not touch an
existing family directory) and AC-18 (two syncs with the same pin are
byte-identical: rule output, snippet variable, contract JSON, sidecar and
managed index).

Run: python3 -m pytest tests/test_family_sync_idempotence.py -q --basetemp=/var/tmp/agent-meta-pytest
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import yaml
from lib.config import build_variables

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_PY = REPO_ROOT / "scripts" / "sync.py"
VERSION = (REPO_ROOT / "VERSION").read_text(encoding="utf-8").strip()

CANON = "https://github.com/org/ha-gauge-canon"
CHECKOUT = "external/ha-gauge-canon"
FAMILY_DIR = Path(".meta-config") / "family"
INDEX_NAME = ".agent-meta-managed"
JSON_NAME = "ha-gauge-entities.json"
SIDECAR_NAME = "ha-gauge-entities.meta.yaml"
RULE_NAME = "ha-gauge-entity-naming.md"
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
    _write(
        canon / "rules" / "entity-naming.md",
        "---\ntitle: entity naming\n---\n\n# Entity naming\n\nUse entity_id.\n",
    )
    _write(
        canon / "snippets" / "entity-naming.md",
        "---\nsnippet: entity-naming\nlanguage: markdown\n---\n\n"
        "Use entity_id, never the entity name.\n",
    )
    _git(canon, "init", "-q")
    _git(canon, "add", "-A")
    _git(canon, "commit", "-qm", "canon")
    return _git(canon, "rev-parse", "HEAD").stdout.strip()


def _project_yaml(project_root: Path, pin: str | None, *, family: bool = True) -> Path:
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
    ]
    if family:
        lines += [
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
# Byte-identity helpers (content, never mtime)
# ---------------------------------------------------------------------------


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _family_hashes(project_root: Path) -> dict[str, str]:
    family_dir = project_root / FAMILY_DIR
    return {
        path.name: _sha(path)
        for path in sorted(family_dir.iterdir())
        if path.is_file()
    }


def _family_variables(project_root: Path) -> dict[str, str]:
    config = yaml.safe_load(
        (project_root / ".meta-config" / "project.yaml").read_text(encoding="utf-8")
    )
    variables, _warnings = build_variables(config, REPO_ROOT, project_root)
    return {
        key: value for key, value in variables.items() if key.startswith("FAMILY_")
    }


def _write_targets(stdout: str) -> list[str]:
    return [
        line for line in stdout.splitlines()
        if line.startswith("[WRITE")
    ]


# ---------------------------------------------------------------------------
# AC-18: two syncs with the same pin are byte-identical
# ---------------------------------------------------------------------------


def test_two_syncs_produce_byte_identical_family_artifacts(tmp_path):
    project_root = _family_project(tmp_path)
    rule_path = project_root / ".claude" / "rules" / RULE_NAME

    first = _run_sync(project_root)
    assert first.returncode == 0, first.stderr
    assert rule_path.is_file(), "family rule output missing"
    first_state = {
        "rule": _sha(rule_path),
        "contracts": _family_hashes(project_root),
        "variables": _family_variables(project_root),
    }
    assert JSON_NAME in first_state["contracts"]
    assert SIDECAR_NAME in first_state["contracts"]
    assert INDEX_NAME in first_state["contracts"]
    assert "FAMILY_ENTITY_NAMING_BLOCK" in first_state["variables"]

    second = _run_sync(project_root)
    assert second.returncode == 0, second.stderr
    second_state = {
        "rule": _sha(rule_path),
        "contracts": _family_hashes(project_root),
        "variables": _family_variables(project_root),
    }

    assert second_state == first_state
    writes = _write_targets(second.stdout)
    assert not any(RULE_NAME in line for line in writes), writes
    assert not any(str(FAMILY_DIR) in line for line in writes), writes


# ---------------------------------------------------------------------------
# AC-16: pin bump with the same data leaves the data artifact byte-equal
# ---------------------------------------------------------------------------


def test_pin_bump_with_same_data_keeps_json_and_updates_sidecar(tmp_path):
    project_root = _family_project(tmp_path)
    assert _run_sync(project_root).returncode == 0
    json_path = project_root / FAMILY_DIR / JSON_NAME
    sidecar_path = project_root / FAMILY_DIR / SIDECAR_NAME
    old_json = json_path.read_bytes()
    old_sidecar = yaml.safe_load(sidecar_path.read_text(encoding="utf-8"))

    canon = project_root / CHECKOUT
    _git(canon, "commit", "-q", "--allow-empty", "-m", "pin bump")
    new_pin = _git(canon, "rev-parse", "HEAD").stdout.strip()
    assert new_pin != old_sidecar["pin"]
    config_path = project_root / ".meta-config" / "project.yaml"
    config_path.write_text(
        config_path.read_text(encoding="utf-8").replace(
            old_sidecar["pin"], new_pin,
        ),
        encoding="utf-8",
    )

    result = _run_sync(project_root)

    assert result.returncode == 0, result.stderr
    assert json_path.read_bytes() == old_json, (
        "a pin bump with identical normalized data must not rewrite the data artifact"
    )
    new_sidecar = yaml.safe_load(sidecar_path.read_text(encoding="utf-8"))
    assert new_sidecar["pin"] == new_pin
    assert new_sidecar["family-source"] == f"ha-gauge@{CANON}@{new_pin}"
    assert new_sidecar["sha256"] == old_sidecar["sha256"]
    assert new_sidecar["source"] == old_sidecar["source"]


# ---------------------------------------------------------------------------
# AC-16: key removal rolls back managed files, keeps foreign files (WARN)
# ---------------------------------------------------------------------------


def test_removing_the_key_deletes_managed_family_files_and_keeps_foreign(tmp_path):
    project_root = _family_project(tmp_path)
    assert _run_sync(project_root).returncode == 0
    family_dir = project_root / FAMILY_DIR
    foreign = family_dir / "notes.json"
    foreign.write_text('{"mine": true}\n', encoding="utf-8")

    _project_yaml(project_root, None, family=False)
    result = _run_sync(project_root)

    assert result.returncode == 0, result.stderr
    assert not (family_dir / JSON_NAME).exists()
    assert not (family_dir / SIDECAR_NAME).exists()
    assert foreign.read_text(encoding="utf-8") == '{"mine": true}\n'
    assert "notes.json" in result.stderr
    assert "foreign file(s)" in result.stderr
    index = family_dir / INDEX_NAME
    assert index.read_text(encoding="utf-8") == ""


# ---------------------------------------------------------------------------
# AC-17: a sync without the key does not touch an existing family directory
# ---------------------------------------------------------------------------


def test_sync_without_key_leaves_family_dir_untouched(tmp_path):
    project_root = _family_project(tmp_path)
    assert _run_sync(project_root).returncode == 0
    family_dir = project_root / FAMILY_DIR
    (family_dir / "notes.json").write_text("{}\n", encoding="utf-8")
    _project_yaml(project_root, None, family=False)
    assert _run_sync(project_root).returncode == 0
    before = _family_hashes(project_root)

    result = _run_sync(project_root)

    assert result.returncode == 0, result.stderr
    assert _family_hashes(project_root) == before
