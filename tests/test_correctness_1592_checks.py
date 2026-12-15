"""Regression tests for issue #1592 correctness cluster, work package WP2.

Covers five fail-soft / robustness findings:
- C5  ``doctor_registry``: wrong YAML value types produce error strings, never raise.
- C15 ``rule_index``: stale-file cleanup tolerates a path outside ``project_root``.
- C31 ``hook_gate_artifact_freshness``: directory-only glob matches do not crash.
- C33 ``foreign_frontmatter_keys``: agent path outside ``project_root`` does not raise.
- C34 ``hook_target``: unreadable/missing hook source is skipped, never raises.

Run: python3 -m pytest tests/test_correctness_1592_checks.py -q
"""
from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import rule_index as ri  # noqa: E402
from lib.consistency import foreign_frontmatter_keys as ffk  # noqa: E402
from lib.consistency import hook_target as hook_target_mod  # noqa: E402
from lib.doctor_registry import load_validation_context, validate_entry  # noqa: E402


# ----------------------------------------------------------------- C5


def _sample_entry() -> dict:
    doc = yaml.safe_load(
        (_REPO_ROOT / "config" / "known-issues.yaml").read_text(encoding="utf-8"))
    return copy.deepcopy(
        next(e for e in doc["issues"] if e["id"] == "context-soft-cap-bytes"))


@pytest.fixture(scope="module")
def doctor_ctx():
    return load_validation_context(_REPO_ROOT)


@pytest.mark.parametrize("mutate", [
    pytest.param(
        lambda e: e["applies_to"].append({"capability": 5, "op": "present"}),
        id="int-capability",
    ),
    pytest.param(
        lambda e: e.__setitem__(
            "detector", {"kind": "regex", "pattern": 5, "expect": "match"}),
        id="int-regex-pattern",
    ),
    pytest.param(
        lambda e: e.__setitem__("severity", []),
        id="unhashable-severity",
    ),
])
def test_c5_validator_reports_wrong_types_instead_of_raising(doctor_ctx, mutate):
    entry = _sample_entry()
    mutate(entry)
    errors = validate_entry(entry, doctor_ctx)
    assert errors, "wrong value types must be reported as validation errors"


# ----------------------------------------------------------------- C15


class _LogRecorder:
    def __init__(self):
        self.actions = []
        self.warnings = []

    def action(self, tag, target, source):
        self.actions.append((tag, target, source))

    def warning(self, message):
        self.warnings.append(message)


def test_c15_cleanup_stale_file_outside_project_root_does_not_raise(tmp_path):
    project_root = tmp_path / "project"
    project_root.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    stale = target / "old.md"
    stale.write_text("stale\n", encoding="utf-8")
    log = _LogRecorder()

    backups = ri.cleanup_stale_managed_files(
        target, project_root, {"old.md"}, set(), log,
        dry_run=False, reason="retired", backup=False,
    )

    assert backups == []
    assert not stale.exists()
    assert log.actions == [("DELETE", str(stale.resolve()), "retired")]


# ----------------------------------------------------------------- C31


def _load_hook_module(filename: str):
    path = _REPO_ROOT / "hooks" / "1-generic" / "lib" / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_c31_directory_only_glob_matches_do_not_raise(tmp_path):
    module = _load_hook_module("hook_gate_artifact_freshness.py")
    source = tmp_path / "source.txt"
    source.write_text("src", encoding="utf-8")
    (tmp_path / "build-dir-only").mkdir()
    config = tmp_path / "generated-artifacts.yaml"
    config.write_text(
        "artifacts:\n"
        f"  - source: {source}\n"
        f"    generated: {tmp_path / 'build-dir*'}\n",
        encoding="utf-8",
    )

    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        rc = module.main([str(config), "gate"], "")

    out = stdout.getvalue()
    assert rc == 1
    assert "generated artifact missing" in out


# ----------------------------------------------------------------- C33


def test_c33_agent_outside_project_root_does_not_raise(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    agent = outside / "dev.md"
    agent.write_text("---\nname: dev\nfuture_key: x\n---\n\nBody.\n", encoding="utf-8")

    entry = {"agent-transform": {"validate-allowed-keys": ["name"]}}
    monkeypatch.setattr(
        ffk, "load_providers_config", lambda *args, **kwargs: {"Claude": entry})
    monkeypatch.setattr(
        ffk, "_active_providers", lambda config, registry: ["Claude"])
    monkeypatch.setattr(ffk, "_agents_dir", lambda entry: str(outside))

    findings = ffk.check_foreign_frontmatter_keys(project, {}, tmp_path)

    assert len(findings) == 1
    assert findings[0].file == str(agent)


# ----------------------------------------------------------------- C34


def test_c34_unreadable_hook_source_is_skipped(tmp_path, monkeypatch):
    missing = tmp_path / "missing.sh"
    binary = tmp_path / "binary.sh"
    binary.write_bytes(b"\xff\xfe\x00 not utf-8")
    good = tmp_path / "good.sh"
    good.write_text(
        "#!/bin/bash\n# hook: good\n# event: PreToolUse\nexit 0\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        hook_target_mod,
        "collect_hook_sources",
        lambda root, platforms: [
            (missing, "missing.sh"),
            (binary, "binary.sh"),
            (good, "good.sh"),
        ],
    )

    canonical = hook_target_mod._canonical_runtime_events(tmp_path, [])

    assert canonical == {"PreToolUse"}
