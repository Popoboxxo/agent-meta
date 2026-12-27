"""Cluster D (PR #1774, shard2): ``max-parallel-agents`` validation channel.

Pins the boundary between in-process/library validation and the CLI edge for
an invalid top-level ``max-parallel-agents`` value (e.g. the string
``"not-an-int"``):

* library callers (``_validate_config`` / ``_validate_max_parallel_agents``)
  get a catchable ``SyncError`` — never a deep ``SystemExit``. ``SystemExit``
  is a ``BaseException`` (not ``Exception``), so it kills in-process pytest and
  the admin candidate-config guard instead of being collected/translated;
* the CLI load boundary still finishes with an ``ERROR`` line and exit code 1
  via the top-level handler (the historical load-time contract is preserved).

The F1 warning-dedup behavior itself lives in
``test_p10_orchestration_checks.py``; this module covers only the error
channel and the CLI-vs-library boundary. Read-only ``--validate`` is the only
subprocess form used (no sync generation/writes).
"""
from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _config_module():
    return importlib.import_module("lib.config")


def test_in_process_validation_raises_catchable_not_systemexit(tmp_path):
    """Library call: normal validation exception, no deep SystemExit."""
    cfg = _config_module()
    config_path = tmp_path / "project.yaml"
    config_path.write_text("", encoding="utf-8")
    bad = {"max-parallel-agents": "not-an-int"}

    # Direct validator: catchable SyncError carrying the existing code.
    with pytest.raises(cfg.SyncError) as excinfo:
        cfg._validate_max_parallel_agents(bad, config_path)
    assert "max-parallel-agents.invalid" in str(excinfo.value)

    # The full in-process validation path uses the same catchable channel.
    # SystemExit is a BaseException, disjoint from SyncError, so the
    # pytest.raises(SyncError) above/below fails loudly on the old deep exit
    # instead of silently passing.
    with pytest.raises(cfg.SyncError):
        cfg._validate_config(bad, config_path)


def test_cli_boundary_still_exits_1_with_error(tmp_path):
    """CLI load-time validation keeps ERROR + rc 1 via the top-level handler."""
    cfg_file = tmp_path / "project.yaml"
    cfg_file.write_text(
        "project:\n"
        "  prefix: tp\n"
        "  short: Test\n"
        "  name: Test Project\n"
        'max-parallel-agents: "not-an-int"\n',
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "sync.py"),
            "--validate",
            "--config",
            str(cfg_file),
            "--no-local-config",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 1, proc.stderr
    assert "ERROR" in proc.stderr
    assert "max-parallel-agents.invalid" in proc.stderr
