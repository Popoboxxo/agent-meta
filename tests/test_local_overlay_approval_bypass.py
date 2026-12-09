"""AC-1337-16: the approval gate cannot be bypassed via the local overlay.

Binding: ``docs/specs/2026-12-09-approval-delegation-spec.md`` (APPROVED, Rev 3)
and ``docs/specs/2026-12-09-local-config-overlay-spec.md`` (APPROVED, Rev 3).

Issue #1521: PR #1520 claimed AC-1337-16 was untestable because #832 was not
in the tree. It was: #832 merged as #1515 before PR-C's base. This module pins
the contract end to end:

* ``spec-plan-workflow.approval`` is explicitly blocked in the overlay
  (``config._EXPLICITLY_BLOCKED``), so a ``.local`` file cannot flip the mode;
* the ledger writer refuses an APPROVED status in user-only mode;
* the block is load-bearing: with both the explicit block AND the allowlist
  relaxed (mutation, monkeypatched only), the overlay *would* flip the mode to
  delegated and the writer *would* accept APPROVED.

Run: python3 -m pytest tests/test_local_overlay_approval_bypass.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import config as cfg  # noqa: E402
from lib.approval import resolve_approval_mode  # noqa: E402
from lib.config import load_effective_config  # noqa: E402
from lib.plan_ledger import set_plan_status  # noqa: E402

_BASE = """\
project:
  name: demo
  prefix: dm
  short: Demo
spec-plan-workflow:
  enabled: true
  approval:
    mode: user-only
"""

_OVERLAY = """\
spec-plan-workflow:
  approval:
    mode: delegated
"""

_STATUS = "APPROVED (2026-12-09)"


def _project(tmp_path: Path) -> Path:
    cfg_dir = tmp_path / ".meta-config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    config_path = cfg_dir / "project.yaml"
    config_path.write_text(_BASE, encoding="utf-8")
    (cfg_dir / "project.yaml.local").write_text(_OVERLAY, encoding="utf-8")
    return config_path


def test_approval_is_in_the_explicit_overlay_block():
    """The key must stay explicitly blocked -- this is the contract itself."""
    assert "spec-plan-workflow.approval" in cfg._EXPLICITLY_BLOCKED


def test_overlay_cannot_set_delegated_approval(tmp_path, capsys):
    """End-to-end through the real loader: the overlay is hard-rejected."""
    config_path = _project(tmp_path)
    with pytest.raises(SystemExit) as exc:
        load_effective_config(config_path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    # The allowlist gate fires before the explicit block (config.py:962), so the
    # message names the top-level block, not the dotted approval path.
    assert "spec-plan-workflow" in err
    assert "not allowed in a local overlay" in err


def test_writer_refuses_approved_in_user_only_mode(tmp_path):
    """The writer gate: user-only refuses APPROVED, file untouched."""
    plan = tmp_path / "plan.md"
    plan.write_text("> Status: Entwurf\n", encoding="utf-8")
    result = set_plan_status(
        plan, _STATUS, approved_by="user-instruction",
        approval_mode=resolve_approval_mode({"approval": {"mode": "user-only"}}),
    )
    assert not result.ok
    assert "user-only" in result.reason
    assert plan.read_text(encoding="utf-8") == "> Status: Entwurf\n"


def test_writer_accepts_approved_in_delegated_mode(tmp_path):
    """Control: delegated + dated status + approved_by writes exactly one line."""
    plan = tmp_path / "plan.md"
    plan.write_text("> Status: Entwurf\n", encoding="utf-8")
    result = set_plan_status(
        plan, _STATUS, approved_by="user-instruction",
        approval_mode="delegated",
    )
    assert result.ok, result.reason
    text = plan.read_text(encoding="utf-8")
    assert f"> Status: {_STATUS}" in text
    assert text.count("approved-by: user-instruction 2026-12-09") == 1


def test_block_is_load_bearing(tmp_path, monkeypatch):
    """Mutation: relax BOTH guards -> the bypass would be real.

    This is the proof that the explicit block (and not some incidental
    other check) is what protects the gate. The mutation exists only in
    memory; nothing on disk is changed.
    """
    config_path = _project(tmp_path)

    monkeypatch.setattr(cfg, "_EXPLICITLY_BLOCKED", ())
    monkeypatch.setattr(
        cfg, "_local_overlay_allowed_paths",
        lambda schema_path=None: frozenset({"spec-plan-workflow"}),
    )

    effective = load_effective_config(config_path)
    mode = resolve_approval_mode(effective.get("spec-plan-workflow"))
    assert mode == "delegated", (
        "with both guards relaxed the overlay should flip the mode -- "
        "if this fails, the load-bearing claim is wrong"
    )

    plan = tmp_path / "plan.md"
    plan.write_text("> Status: Entwurf\n", encoding="utf-8")
    result = set_plan_status(
        plan, _STATUS, approved_by="user-instruction", approval_mode=mode,
    )
    assert result.ok, result.reason
