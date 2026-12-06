"""Regression tests for version bookkeeping (issue #720 part A, reversed by
issue #1390).

The agent-meta checkout is the single source of truth for the deployed
version. ``project.yaml: agent-meta-version`` is an optional expectation/pin:
a divergence must be a visible WARNING naming both values -- never a silent
rewrite of the file.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import yaml

from lib.config import config_field_defaults, fill_defaults
from lib.log import SyncLog
from lib.sync_pipeline import sync_version_bookkeeping


def _agent_meta_root_with_version(tmp_path: Path, version: str) -> Path:
    root = tmp_path / "agent-meta"
    root.mkdir()
    (root / "VERSION").write_text(version + "\n", encoding="utf-8")
    return root


def _project_with_pin(tmp_path: Path, pin: str | None) -> tuple[Path, Path, str]:
    project_root = tmp_path / "project"
    project_root.mkdir()
    config_path = project_root / ".meta-config" / "project.yaml"
    config_path.parent.mkdir(parents=True)
    text = "" if pin is None else f"agent-meta-version: '{pin}'\n"
    text += "project:\n  name: demo\n  prefix: dm\n  short: demo\n"
    config_path.write_text(text, encoding="utf-8")
    return project_root, config_path, text


def test_stale_pin_is_never_rewritten_but_warns(tmp_path):
    """AC-1/AC-2 (#1390): divergence is reported, the file stays byte-identical."""
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, "1.0.0")
    config = yaml.safe_load(original)
    log = SyncLog()

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log, dry_run=False)

    assert config_path.read_bytes() == original.encode("utf-8")
    assert config["agent-meta-version"] == "1.0.0"  # no in-memory mutation either
    assert log.actions == []  # no UPDATE / WOULD-UPDATE
    warnings = "\n".join(log.warnings)
    assert "1.0.0" in warnings  # the pin value
    assert "1.1.0" in warnings  # the checkout value
    assert ".meta-config/project.yaml" in warnings  # where to look
    assert "update the pin" in warnings  # the reachable remedy
    # F6 (#1390): "remove the key" is NOT a durable state -- the same sync
    # auto-fills it back from config_field_defaults(); the message must not
    # advertise a remedy that the next run silently undoes.
    assert "remove" not in warnings.lower()


def test_matching_version_is_a_no_op(tmp_path):
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, "1.1.0")
    config = yaml.safe_load(original)
    log = SyncLog()

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log, dry_run=False)

    assert config_path.read_text(encoding="utf-8") == original  # untouched, byte-identical
    assert log.warnings == []
    assert log.actions == []


def test_dry_run_does_not_write(tmp_path):
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, "1.0.0")
    config = yaml.safe_load(original)
    log = SyncLog()

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log, dry_run=True)

    assert config_path.read_text(encoding="utf-8") == original
    assert config["agent-meta-version"] == "1.0.0"


def test_warning_is_emitted_in_dry_run_too(tmp_path):
    """A warning is not a write, so dry-run must report the divergence as well."""
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, "1.0.0")
    config = yaml.safe_load(original)
    log = SyncLog()

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log, dry_run=True)

    warnings = "\n".join(log.warnings)
    assert "1.0.0" in warnings
    assert "1.1.0" in warnings
    assert config_path.read_text(encoding="utf-8") == original


def test_warning_is_emitted_once_per_sync(tmp_path):
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, "1.0.0")
    config = yaml.safe_load(original)
    log = SyncLog()

    for _ in range(3):
        sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log,
                                 dry_run=False)

    assert len(log.warnings) == 1


def test_missing_pin_does_not_warn(tmp_path):
    """No key means no expectation -- nothing to report."""
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, original = _project_with_pin(tmp_path, None)
    config = yaml.safe_load(original)
    log = SyncLog()

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, config, log, dry_run=False)

    assert config_path.read_text(encoding="utf-8") == original
    assert log.warnings == []


def test_keyless_config_is_auto_filled_and_does_not_warn(tmp_path):
    """F6 (#1390): the pipeline order is auto-fill -> warn.

    A config WITHOUT the key is re-materialised by the plain-sync auto-fill
    (``fill_defaults(..., materialize_presets=False)``, ``config.py``), so
    "delete the key" is not a durable state and the warning must not offer it.
    No warning may fire on the auto-filled value either: it comes from the same
    VERSION file, so pin and checkout agree by construction.
    """
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, _original = _project_with_pin(tmp_path, None)
    log = SyncLog()

    fill_defaults(config_path, agent_meta_root, log, dry_run=False, silent=True,
                  materialize_presets=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert reloaded["agent-meta-version"] == "1.1.0"  # key is back, from VERSION
    assert any("agent-meta-version" in entry for entry in log.actions)  # AUTO-FILL

    sync_version_bookkeeping(agent_meta_root, project_root, config_path, reloaded, log,
                             dry_run=False)

    assert log.warnings == []


def test_remove_the_key_is_undone_by_the_next_auto_fill(tmp_path):
    """F6 evidence: removal is not durable, which is why the text was changed.

    Deleting ``agent-meta-version`` from project.yaml is silently reverted by
    the very next plain sync, so offering it as a remedy would make the
    framework's own advice false.
    """
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "1.1.0")
    project_root, config_path, _original = _project_with_pin(tmp_path, "1.0.0")

    # Operator "resolves" the warning by removing the key ...
    config_path.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n", encoding="utf-8")
    # ... and the next sync puts it straight back.
    fill_defaults(config_path, agent_meta_root, SyncLog(), dry_run=False, silent=True,
                  materialize_presets=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert "agent-meta-version" in reloaded
    assert reloaded["agent-meta-version"] == "1.1.0"


def _version_file_content(root: Path) -> str:
    """Read the single source of truth — never hardcode a version literal."""
    return (root / "VERSION").read_text(encoding="utf-8").strip()


def test_default_version_comes_from_version_file():
    """Issue #731: the fill-defaults value must equal VERSION, not a literal."""
    repo_root = Path(__file__).resolve().parent.parent
    assert config_field_defaults(repo_root)["agent-meta-version"] == _version_file_content(repo_root)


def test_default_version_derives_from_supplied_root(tmp_path):
    agent_meta_root = _agent_meta_root_with_version(tmp_path, "9.9.9")
    expected = _version_file_content(agent_meta_root)
    assert config_field_defaults(agent_meta_root)["agent-meta-version"] == expected


def test_fill_defaults_writes_version_file_content(tmp_path):
    """The `--fill-defaults` write path must persist exactly VERSION."""
    repo_root = Path(__file__).resolve().parent.parent
    expected = _version_file_content(repo_root)
    config_path = tmp_path / "project.yaml"
    config_path.write_text(
        "project:\n  name: demo\n  prefix: dm\n  short: demo\n"
        "ai-providers:\n  - Claude\n",
        encoding="utf-8",
    )

    fill_defaults(config_path, repo_root, SyncLog(), dry_run=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert reloaded["agent-meta-version"] == expected
