"""IC-7: ``--progress-report`` / ``--progress-update`` CLI wiring.

Pins the CLI contract of the progress store (AC-1357.10 CLI gate, AC-1357.11
exit-code layering and mode exclusivity, AC-1357.12 orchestrator simulation,
AC-1357.17 containment and scope precedence):

* ``2`` = argparse/validator (mode conflict),
* ``1`` = handler input validation (missing/invalid flags, scope, plan),
* ``0`` = run, including fail-soft warnings.

The handler context is a ``SimpleNamespace`` (the production ``_SyncContext``
carries the same attributes), the parser comes from ``sync``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import sync  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.plan_identity import derive_plan_id  # noqa: E402
from lib.progress import scope_file  # noqa: E402
from sync import (  # noqa: E402
    _build_arg_parser,
    _handle_progress_report,
    _handle_progress_update,
    _validate_progress_flags,
)

_PLAN_TEXT = """# Demo Implementation Plan

### Task 1: Alpha
- [x] a
- [x] b
- [x] c
- [x] d

### Task 2: Beta
- [x] a
- [x] b
- [ ] c
- [ ] d

### Task 3: Gamma
- [ ] a
- [ ] b
"""


def _plan(tmp_path: Path, text: str = _PLAN_TEXT, name: str = "2026-12-09-demo-plan.md") -> Path:
    path = tmp_path / "docs" / "plans" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _args(**overrides) -> SimpleNamespace:
    values = {
        "progress_report": None,
        "progress_update": False,
        "style": None,
        "percent": None,
        "step": None,
        "total": None,
        "unit": None,
        "title": None,
        "phase": None,
        "system_scope": None,
        "impact": None,
        "details": None,
        "artifact": None,
        "eta": None,
        "session_id": None,
        "plan": None,
        "plan_id": None,
        "task": None,
        "agent": None,
        "status": None,
        "checkpoint": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _ctx(tmp_path: Path, **overrides) -> SimpleNamespace:
    return SimpleNamespace(
        args=_args(**overrides),
        project_root=tmp_path,
        config={},
        log=SyncLog(),
        agent_meta_root=REPO_ROOT,
    )


def _store_path(tmp_path: Path, scope: str) -> Path:
    return scope_file(tmp_path, scope, config={})


def _stored_events(tmp_path: Path, scope: str) -> dict:
    path = _store_path(tmp_path, scope)
    assert path.exists(), f"store file {path} must exist"
    return json.loads(path.read_text(encoding="utf-8"))["events"]


def _run(handler, ctx) -> int:
    with pytest.raises(SystemExit) as exc:
        handler(ctx)
    return int(exc.value.code or 0)


# --- AC-1357.11 / AC-1357.12: report ------------------------------------------


def test_progress_report_without_plan_or_store_is_empty_exit0(tmp_path, capsys):
    assert _run(_handle_progress_report, _ctx(tmp_path, progress_report="")) == 0
    captured = capsys.readouterr()
    assert captured.out == ""


def test_progress_report_missing_plan_exits_1(tmp_path):
    ctx = _ctx(tmp_path, progress_report="docs/plans/missing.md")
    assert _run(_handle_progress_report, ctx) == 1


def test_progress_report_merges_plan_and_store(tmp_path, capsys):
    plan = _plan(tmp_path)
    plan_id = derive_plan_id(plan)

    # (a) plan only -> 60 % (6/10) over three rows
    assert _run(_handle_progress_report, _ctx(tmp_path, progress_report=str(plan))) == 0
    out_a = capsys.readouterr().out
    assert "**Progress: 60% (6/10)**" in out_a
    assert out_a.count("\n| ") >= 3
    for task in ("Alpha", "Beta", "Gamma"):
        assert task in out_a

    # (b) explicit event for task-2 after the projection
    update_ctx = _ctx(
        tmp_path,
        progress_update=True,
        task=["task-2"],
        plan_id=plan_id,
        step=3,
        total=4,
        system_scope="Auth subsystem",
        agent="developer",
    )
    assert _run(_handle_progress_update, update_ctx) == 0

    # (c) report again -> 70 % (7/10), task-2 at 75 %
    assert _run(_handle_progress_report, _ctx(tmp_path, progress_report=str(plan))) == 0
    out_c = capsys.readouterr().out
    assert "**Progress: 70% (7/10)**" in out_c
    # the explicit event replaces the projection completely (documented behaviour)
    task2_row = next(
        line for line in out_c.splitlines() if line.startswith("| ") and "task-2" in line
    )
    assert "75%" in task2_row


def test_progress_report_corrupt_store_falls_back_to_plan_exit0(tmp_path, capsys):
    plan = _plan(tmp_path)
    store = _store_path(tmp_path, "s1")
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("{not valid json", encoding="utf-8")

    ctx = _ctx(tmp_path, progress_report=str(plan), session_id="s1")
    assert _run(_handle_progress_report, ctx) == 0
    captured = capsys.readouterr()
    assert "**Progress: 60% (6/10)**" in captured.out
    assert "Traceback" not in captured.err


def test_progress_report_style_off_or_enabled_false_prints_nothing_exit0(tmp_path, capsys):
    plan = _plan(tmp_path)

    off_ctx = _ctx(tmp_path, progress_report=str(plan), style="off")
    assert _run(_handle_progress_report, off_ctx) == 0
    assert capsys.readouterr().out == ""

    disabled = _ctx(tmp_path, progress_report=str(plan))
    disabled.config = {"progress": {"display": {"enabled": False}}}
    assert _run(_handle_progress_report, disabled) == 0
    assert capsys.readouterr().out == ""


# --- AC-1357.11 / AC-1357.17: update ------------------------------------------


def test_progress_update_writes_and_aliases_status(tmp_path, monkeypatch):
    calls = []
    real = sync.resolve_progress_paths

    def _counted(project_root, config=None):
        calls.append(project_root)
        return real(project_root, config)

    monkeypatch.setattr(sync, "resolve_progress_paths", _counted)

    ctx = _ctx(
        tmp_path,
        progress_update=True,
        task=["task-1"],
        session_id="s1",
        status="in_progress",
        percent=40,
        system_scope="Auth",
    )
    assert _run(_handle_progress_update, ctx) == 0
    assert len(calls) == 1

    events = _stored_events(tmp_path, "s1")
    event = events["task-1"]
    assert event["status"] == "running"
    assert event["percent"] == 40
    assert event["scope"] == "Auth"
    assert event["source"] == "explicit"


def test_progress_update_requires_task(tmp_path):
    ctx = _ctx(tmp_path, progress_update=True, task=None, session_id="s1")
    assert _run(_handle_progress_update, ctx) == 1
    assert not _store_path(tmp_path, "s1").exists()


def test_progress_update_requires_scope(tmp_path):
    ctx = _ctx(tmp_path, progress_update=True, task=["task-1"])
    assert _run(_handle_progress_update, ctx) == 1
    assert not _store_path(tmp_path, "s1").exists()
    assert not _store_path(tmp_path, "task-1").exists()


def test_progress_update_rejects_unknown_status(tmp_path):
    ctx = _ctx(
        tmp_path, progress_update=True, task=["task-1"], session_id="s1", status="bogus"
    )
    assert _run(_handle_progress_update, ctx) == 1
    assert not _store_path(tmp_path, "s1").exists()


def test_progress_update_rejects_invalid_percent(tmp_path):
    ctx = _ctx(
        tmp_path, progress_update=True, task=["task-1"], session_id="s1", percent=150
    )
    assert _run(_handle_progress_update, ctx) == 1
    assert not _store_path(tmp_path, "s1").exists()


def test_progress_update_plan_id_wins_over_plan(tmp_path):
    plan = _plan(tmp_path, text="> plan-id: p-from-file\n\n" + _PLAN_TEXT)
    ctx = _ctx(
        tmp_path,
        progress_update=True,
        task=["task-1"],
        plan=str(plan),
        plan_id="explicit-id",
    )
    assert _run(_handle_progress_update, ctx) == 0
    assert _store_path(tmp_path, "explicit-id").exists()
    assert not _store_path(tmp_path, "p-from-file").exists()


def test_progress_update_plan_outside_root_exits_1(tmp_path):
    outside = tmp_path.parent / "outside-plan.md"
    outside.write_text(_PLAN_TEXT, encoding="utf-8")

    update_ctx = _ctx(
        tmp_path, progress_update=True, task=["task-1"], plan=str(outside)
    )
    assert _run(_handle_progress_update, update_ctx) == 1

    report_ctx = _ctx(tmp_path, progress_report=str(outside))
    assert _run(_handle_progress_report, report_ctx) == 1


# --- AC-1357.11: mode exclusivity (Exit 2) -------------------------------------


def test_mode_exclusivity_update_plus_checkpoint_exits_2():
    parser = _build_arg_parser()
    args = parser.parse_args(["--progress-update", "--checkpoint"])
    with pytest.raises(SystemExit) as exc:
        _validate_progress_flags(parser, args)
    assert exc.value.code == 2


def test_mode_exclusivity_report_plus_update_exits_2():
    parser = _build_arg_parser()
    args = parser.parse_args(["--progress-report", "--progress-update"])
    with pytest.raises(SystemExit) as exc:
        _validate_progress_flags(parser, args)
    assert exc.value.code == 2


# --- AC-1357.15: documentation pins -------------------------------------------


def test_progress_report_documented_in_lazy_rule_and_cli_reference():
    rule = (REPO_ROOT / "rules" / "1-generic" / "plan-ledger.md").read_text(encoding="utf-8")
    cli_reference = (REPO_ROOT / "docs" / "api" / "cli-reference.md").read_text(encoding="utf-8")
    orchestrator = (REPO_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )

    for text in (rule, cli_reference):
        assert "--progress-report" in text
        assert "--progress-update" in text

    # the progress store is display/projection, never a recovery source
    # (whitespace-normalized: the rule is hard-wrapped)
    rule_flat = " ".join(rule.split())
    assert "Anzeige/Projektion" in rule_flat
    assert "keine Recovery-Quelle" in rule_flat

    # no progress guidance in the always-on orchestrator context (32-KiB cap)
    assert "--progress-report" not in orchestrator
    assert "--progress-update" not in orchestrator
