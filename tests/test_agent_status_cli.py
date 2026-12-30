"""Issue #1720 task-6: ``sync.py --agent-status`` CLI contract (Rev. 4 pur).

Pins IC-3 / AC-STATUS-14/15/16/27/37 for the artefact-only status CLI:

* output equals ``render_status``; CLI flags override config values;
* ``enabled: false`` -> empty stdout, exit 0; findings on stderr;
* ``--format json`` is exactly one parseable JSON object without banners;
* M-2: no config -> no setup wizard/prompts/writes, documented defaults plus
  one ``SourceGap(source="config", kind="missing")``;
* scope handling (``--session``/``--all``/default current);
* exit 2 for every mode/early/global/modifier conflict, stray scope flags,
  ``--session`` + ``--all`` and invalid choices;
* ``--config``/``--no-local-config``/``--harness`` allowed, inert companions
  accepted, the four existing-validator flags rejected;
* validator ordering before ``--scan-staged``/``_build_context``;
* exit 1 for unsafe session values and config load errors, exit 3 for a
  missing framework checkout;
* M1 self-host read-only proof (no schema write, no banner on stdout);
* no probe symbols/sources/fields, no provider literals, no provider branching.

Run: python3 -m pytest tests/test_agent_status_cli.py -q
"""
from __future__ import annotations

import ast
import inspect
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import sync  # noqa: E402
from lib.checkpoint import Checkpoint  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.status_view import (  # noqa: E402
    SOURCES,
    SourceGap,
    StatusSnapshot,
    render_status,
)

_SYNC_PY = _REPO_ROOT / "scripts" / "sync.py"

_MINIMAL_CONFIG = (
    "ai-providers: [Claude]\n"
    "dod-preset: rapid-prototyping\n"
    "roles: [developer]\n"
    "project: {name: agent-status-cli, prefix: asc, short: asc}\n"
    "variables: {PROJECT_NAME: agent-status-cli}\n"
)

_MODE_FLAG_ARGS = [
    ["--fill-defaults"],
    ["--audit-config"],
    ["--labels"],
    ["--only-variables"],
    ["--regenerate-managed-blocks"],
    ["--check-managed-blocks"],
    ["--cleanup-preview"],
    ["--status-artifacts"],
    ["--migrate-artifact-aliases"],
    ["--context-report"],
    ["--optimize-config"],
    ["--apply-config-patch", "proposal.json"],
    ["--health"],
    ["--doctor"],
    ["--create-ext", "developer"],
    ["--update-ext"],
    ["--create-rule", "demo"],
    ["--create-hook", "demo"],
    ["--create-command", "demo"],
    ["--create-pr-template", "demo"],
    ["--pr-template-status"],
    ["--pr-template-diff", "demo"],
    ["--viz-only"],
    ["--viz-cleanup"],
    ["--deactivation-status"],
    ["--deactivate-providers"],
    ["--activate-providers"],
    ["--backup"],
    ["--restore", "backup.zip"],
    ["--list-backups"],
    ["--delete-backup", "backup.zip"],
    ["--prune-backups"],
    ["--prune-sync-backups"],
    ["--validate"],
    ["--validate-config-only"],
    ["--validate-se"],
    ["--validate-spec-plan"],
    ["--check-commit-msg", "msg.txt"],
    ["--rehydrate"],
    ["--checkpoint"],
    ["--progress-report"],
    ["--progress-update"],
    ["--update-plan-ledger"],
]

_EARLY_GLOBAL_ARG_LISTS = [
    ["--clear-cache"],
    ["--test-plugin", "demo"],
    ["--update-models"],
    ["--adopt-upstream"],
    ["--render-standalone"],
    ["--admin-only"],
    ["--admin"],
    ["--add-skill", "https://example.invalid/skill.git"],
    ["--setup"],
    ["--scan-staged"],
    ["--hash-report", "report.json"],
    ["--init"],
    ["--check"],
    ["--dry-run"],
    ["--json"],
    ["--fail-on-p0"],
    ["--viz"],
    ["--viz-mode", "static"],
    ["--doctor"],
    ["--health"],
]

_INERT_ARG_LISTS = [
    ["--write"],
    ["--apply"],
    ["--task", "task-1"],
    ["--open"],
    ["--status", "completed"],
    ["--plan", "docs/plans/demo.md"],
    ["--plan-id", "demo"],
    ["--session-id", "s1"],
    ["--style", "off"],
    ["--percent", "50"],
    ["--step", "1"],
    ["--total", "2"],
    ["--unit", "u"],
    ["--title", "t"],
    ["--phase", "p"],
    ["--system-scope", "s"],
    ["--impact", "i"],
    ["--details", "d"],
    ["--artifact", "a"],
    ["--eta", "e"],
    ["--approved-by", "user-instruction"],
    ["--summary", "s"],
    ["--next-step", "n"],
    ["--description", "d"],
    ["--agent", "a"],
    ["--profile", "compact"],
    ["--skill-name", "n"],
    ["--source", "s"],
    ["--role", "r"],
    ["--entry", "e"],
    ["--backup-label", "l"],
    ["--restore-providers", "Claude"],
    ["--force"],
    ["--force-user-files"],
    ["--explain"],
    ["--admin-port", "7421"],
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_config(root: Path, extra: str = "") -> Path:
    meta = root / ".meta-config"
    meta.mkdir(parents=True, exist_ok=True)
    config = meta / "project.yaml"
    config.write_text(_MINIMAL_CONFIG + extra, encoding="utf-8")
    return config


def _project(tmp_path: Path, extra: str = "") -> Path:
    root = tmp_path / "project"
    _write_config(root, extra)
    return root


def _clean_env() -> dict:
    env = dict(os.environ)
    env.pop("AGENT_META_HARNESS", None)
    env.pop("AGENT_META_HARNESS_ROOT", None)
    return env


def _run_cli(
    cwd: Path,
    *flags: str,
    config: Path | None = None,
    stdin=None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(_SYNC_PY)]
    if config is not None:
        cmd += ["--config", str(config)]
    cmd += list(flags)
    run_kwargs = {}
    if input_text is not None:
        run_kwargs["input"] = input_text
    else:
        run_kwargs["stdin"] = stdin if stdin is not None else subprocess.DEVNULL
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=_clean_env(),
        timeout=120,
        **run_kwargs,
    )


def _written_session(
    root: Path,
    sid: str,
    *,
    agent: str,
    task_id: str,
    status: str,
    minutes_ago: float,
    updated_minutes_ago: float,
) -> None:
    now = datetime.now(timezone.utc)
    cp = Checkpoint(
        task_id=task_id,
        agent=agent,
        task_description="Task " + task_id,
        status=status,
        timestamp=(now - timedelta(minutes=minutes_ago)).timestamp(),
    ).to_dict()
    directory = root / ".meta-viz" / "checkpoints"
    directory.mkdir(parents=True, exist_ok=True)
    data = {
        "session_id": sid,
        "created_at": (now - timedelta(minutes=updated_minutes_ago + 5)).timestamp(),
        "updated_at": (now - timedelta(minutes=updated_minutes_ago)).timestamp(),
        "checkpoints": [cp],
    }
    (directory / f"{sid}.json").write_text(json.dumps(data), encoding="utf-8")


def _handler_ctx(tmp_path: Path, *flags: str, config=None, config_path=None):
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--agent-status", *flags])
    if config_path is None:
        config_path = tmp_path / ".meta-config" / "project.yaml"
    return SimpleNamespace(
        args=args,
        log=SyncLog(),
        agent_meta_root=_REPO_ROOT,
        project_root=tmp_path,
        config={} if config is None else config,
        config_path=Path(config_path),
        variables={},
        platforms=[],
        source_version="test",
        viz_cfg={},
        harness=None,
    )


def _run_handler(ctx) -> int:
    with pytest.raises(SystemExit) as exc:
        sync._handle_agent_status(ctx)
    return int(exc.value.code or 0)


def _merge_handler_ctx(tmp_path: Path, *flags: str, config=None, config_path=None):
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--status-probe-merge", *flags])
    if config_path is None:
        config_path = tmp_path / ".meta-config" / "project.yaml"
    return SimpleNamespace(
        args=args,
        log=SyncLog(),
        agent_meta_root=_REPO_ROOT,
        project_root=tmp_path,
        config={} if config is None else config,
        config_path=Path(config_path),
        variables={},
        platforms=[],
        source_version="test",
        viz_cfg={},
        harness=None,
    )


def _run_merge_handler(ctx) -> int:
    with pytest.raises(SystemExit) as exc:
        sync._handle_status_probe_merge(ctx)
    return int(exc.value.code or 0)


def _probe_record(agent: str = "dev", task_ref: str = "task-1", **extra) -> dict:
    record = {
        "protocol": "status-response-v1",
        "request_id": "SQ-abc123",
        "agent": agent,
        "task_ref": task_ref,
        "status": "done",
        "last_activity": "2026-12-30T12:00:00Z",
    }
    record.update(extra)
    return record


def _validate(parser, argv: list[str]):
    """Run the production validator chain in ``main()`` order."""
    args = parser.parse_args(argv)
    sync._validate_doctor_flags(parser, args)
    sync._validate_optimize_flags(parser, args)
    sync._validate_apply_flags(parser, args)
    sync._validate_managed_block_flags(parser, args)
    sync._validate_progress_flags(parser, args)
    sync._validate_update_models_flags(parser, args)
    sync._validate_agent_status_flags(parser, args)
    sync._normalize_check_dry_run(args)
    sync._validate_hash_report_flags(parser, args)
    return args


@pytest.fixture(autouse=True)
def _no_ambient_harness(monkeypatch):
    monkeypatch.delenv("AGENT_META_HARNESS", raising=False)
    monkeypatch.delenv("AGENT_META_HARNESS_ROOT", raising=False)


# ---------------------------------------------------------------------------
# Output contract
# ---------------------------------------------------------------------------

def test_handler_output_equals_render_status_with_flag_overrides(tmp_path, monkeypatch, capsys):
    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id="s1",
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    calls = []

    def fake_collect(project_root, config, *, session_id=None, scope="current", now=None):
        calls.append((project_root, config, session_id, scope))
        return fixed

    monkeypatch.setattr(sync, "collect_status", fake_collect)
    config = {"agent_status": {"format": "table", "detail": "summary"}}
    ctx = _handler_ctx(
        tmp_path, "--format", "json", "--detail", "full", "--session", "s1",
        config=config, config_path=tmp_path / "exists.yaml",
    )
    assert _run_handler(ctx) == 0
    out = capsys.readouterr().out
    assert out == render_status(fixed, format="json", detail="full") + "\n"
    assert calls == [(tmp_path, config, "s1", "current")]
    assert ctx.read_only is True
    assert ctx.mode == "agent-status"
    assert ctx.args.format == "json"
    assert ctx.args.detail == "full"
    assert ctx.args.session == "s1"


def test_config_format_and_detail_apply_without_flags(tmp_path, monkeypatch, capsys):
    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id=None,
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    monkeypatch.setattr(sync, "collect_status", lambda *a, **k: fixed)
    config = {"agent_status": {"format": "compact", "detail": "summary"}}
    ctx = _handler_ctx(
        tmp_path, config=config, config_path=tmp_path / "exists.yaml",
    )
    assert _run_handler(ctx) == 0
    out = capsys.readouterr().out
    assert out == render_status(fixed, format="compact", detail="summary") + "\n"


def test_enabled_false_prints_nothing_and_exits_0(tmp_path):
    project = _project(tmp_path, "\nagent_status:\n  enabled: false\n")
    result = _run_cli(
        project, "--agent-status",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


def test_config_findings_go_to_stderr_not_stdout(tmp_path):
    project = _project(
        tmp_path,
        "\nagent_status:\n  format: bogus\n  cadence: nope\n",
    )
    result = _run_cli(
        project, "--agent-status", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    assert "agent_status.format" in result.stderr
    assert "using table" in result.stderr
    assert "agent_status.format" not in result.stdout


def test_json_output_is_one_parseable_object_without_banner(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--agent-status", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    assert "generated_at" in data
    assert data["rows"] == []
    assert "DRY-RUN" not in result.stdout
    assert "auto-detected" not in result.stdout
    # Empty/missing sources are still a successful report (Exit 0).
    assert any(
        gap["source"] == "checkpoint" and gap["kind"] == "missing"
        for gap in data["gaps"]
    ) or data["sources"]


def test_artefact_json_has_no_progress_row_field_or_probe_source(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "s1", agent="dev", task_id="task-1", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    result = _run_cli(
        project, "--agent-status", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert "probe" not in {key.lower() for key in data["sources"]}
    assert set(data["sources"]) == set(SOURCES)
    for row in data["rows"]:
        assert "progress" not in row
        assert all("probe" not in key.lower() for key in row)
    assert "probe" not in data


# ---------------------------------------------------------------------------
# M-2: no config, no setup wizard, defaults + config gap
# ---------------------------------------------------------------------------

def test_missing_config_skips_wizard_and_returns_defaults_with_config_gap(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    result = _run_cli(
        empty, "--agent-status", "--format", "json",
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    config_gaps = [
        gap for gap in data["gaps"]
        if gap["source"] == "config"
        and gap["kind"] == "missing"
        and gap["message"] == "no project config; using documented defaults"
    ]
    assert config_gaps
    assert "Setup-Wizard" not in result.stderr
    assert "Setup-Wizard" not in result.stdout
    assert "DRY-RUN" not in result.stdout
    assert list(empty.iterdir()) == []


def test_build_context_allow_setup_false_returns_minimal_context(tmp_path, monkeypatch):
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--agent-status"])
    args.dry_run = True
    monkeypatch.chdir(tmp_path)

    def boom(*_a, **_kw):
        raise AssertionError("setup wizard must not run")

    monkeypatch.setattr("lib.setup.run_setup_wizard", boom, raising=False)
    log = SyncLog()
    ctx = sync._build_context(args, _REPO_ROOT, log, allow_setup=False)
    assert ctx is not None
    assert ctx.config == {}
    assert ctx.project_root == Path.cwd()
    assert ctx.config_path == Path.cwd() / ".meta-config" / "project.yaml"
    assert ctx.variables == {}
    assert ctx.platforms == []
    assert ctx.viz_cfg == {}
    assert ctx.source_version
    assert ctx.harness is None
    assert ctx.args is args
    assert ctx.log is log
    assert ctx.agent_meta_root == _REPO_ROOT


def test_build_context_allow_setup_default_runs_wizard_without_config(
    tmp_path, monkeypatch
):
    """Without --config the default allow_setup=True path invokes the wizard."""
    parser = sync._build_arg_parser()
    args = parser.parse_args([])
    args.dry_run = True
    monkeypatch.chdir(tmp_path)
    calls = []

    def fake_wizard(*a, **kw):
        calls.append((a, kw))

    import lib.setup as setup_module

    monkeypatch.setattr(setup_module, "run_setup_wizard", fake_wizard)
    ctx = sync._build_context(args, _REPO_ROOT, SyncLog())
    assert ctx is None
    assert len(calls) == 1


# ---------------------------------------------------------------------------
# Session scoping
# ---------------------------------------------------------------------------

def test_default_scope_is_newest_session(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "old", agent="old-agent", task_id="task-1", status="running",
        minutes_ago=20, updated_minutes_ago=10,
    )
    _written_session(
        project, "new", agent="new-agent", task_id="task-2", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    result = _run_cli(
        project, "--agent-status", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["scope"] == "current"
    assert data["session_id"] == "new"
    agents = {row["agent"] for row in data["rows"]}
    assert "new-agent" in agents
    assert "old-agent" not in agents


def test_session_flag_reads_only_named_session(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "old", agent="old-agent", task_id="task-1", status="running",
        minutes_ago=20, updated_minutes_ago=10,
    )
    _written_session(
        project, "new", agent="new-agent", task_id="task-2", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    result = _run_cli(
        project, "--agent-status", "--session", "old", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["scope"] == "current"
    assert data["session_id"] == "old"
    assert {row["agent"] for row in data["rows"]} == {"old-agent"}


def test_all_flag_aggregates_all_sessions(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "old", agent="old-agent", task_id="task-1", status="running",
        minutes_ago=20, updated_minutes_ago=10,
    )
    _written_session(
        project, "new", agent="new-agent", task_id="task-2", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    result = _run_cli(
        project, "--agent-status", "--all", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["scope"] == "all"
    assert data["session_id"] is None
    agents = {row["agent"] for row in data["rows"]}
    assert {"old-agent", "new-agent"} <= agents


# ---------------------------------------------------------------------------
# Validator: mode exclusivity, early/global/modifier flags, stray flags
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("extra", _MODE_FLAG_ARGS, ids=lambda e: e[0])
def test_mode_flag_conflicts_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize("extra", _EARLY_GLOBAL_ARG_LISTS, ids=lambda e: e[0])
def test_early_global_modifier_flags_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "extra",
    [
        ["--include-semantic"],
        ["--accept", "c1"],
        ["--accept-runtime", "c1"],
        ["--preview", "preview.json"],
    ],
    ids=["include-semantic", "accept", "accept-runtime", "preview"],
)
def test_four_existing_validated_flags_without_parent_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", *extra])
    assert exc.value.code == 2


def test_conflict_diagnostic_names_flag_via_handler_flag_name(capsys):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", "--audit-config"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "--audit-config" in err
    assert "--agent-status" in err


@pytest.mark.parametrize(
    "extra",
    [["--session", "s1"], ["--all"], ["--format", "json"], ["--detail", "full"]],
    ids=["session", "all", "format", "detail"],
)
def test_stray_scope_flags_without_mode_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        sync._validate_agent_status_flags(parser, parser.parse_args(extra))
    assert exc.value.code == 2


def test_session_plus_all_exit_2():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        sync._validate_agent_status_flags(
            parser,
            parser.parse_args(["--agent-status", "--session", "s1", "--all"]),
        )
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "extra",
    [["--format", "xml"], ["--detail", "verbose"]],
    ids=["format", "detail"],
)
def test_invalid_choices_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--agent-status", *extra])
    assert exc.value.code == 2


def test_detail_and_details_are_distinct_and_ambiguous_prefix_exit_2():
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--agent-status", "--detail", "full"])
    assert args.detail == "full"
    assert args.details is None

    args = parser.parse_args(["--agent-status", "--details", "note"])
    assert args.details == "note"
    assert args.detail is None

    for ambiguous in ("--detai", "--det"):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(["--agent-status", ambiguous, "full"])
        assert exc.value.code == 2


def test_allowed_flags_pass_validator():
    parser = sync._build_arg_parser()
    args = _validate(
        parser,
        [
            "--agent-status",
            "--config", "x.yaml",
            "--no-local-config",
            "--harness", "claude",
        ],
    )
    assert args.agent_status is True
    assert args.no_local_config is True
    assert args.harness == "claude"


@pytest.mark.parametrize("extra", _INERT_ARG_LISTS, ids=lambda e: e[0])
def test_inert_companion_flags_are_allowed(extra):
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--agent-status", *extra])
    # Must not raise.
    sync._validate_agent_status_flags(parser, args)


def test_inert_flags_do_not_change_cli_result(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project,
        "--agent-status", "--format", "json",
        "--details", "ignored", "--summary", "ignored", "--profile", "compact",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert isinstance(json.loads(result.stdout), dict)


# ---------------------------------------------------------------------------
# Allowed flags / ordering / exit codes
# ---------------------------------------------------------------------------

def test_no_local_config_flag_is_allowed(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--agent-status", "--no-local-config", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert isinstance(json.loads(result.stdout), dict)


def test_invalid_harness_guard_error_exits_1(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--agent-status", "--harness", "does-not-exist",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


def test_validator_runs_before_scan_staged_and_build_context(monkeypatch):
    parser = sync._build_arg_parser()

    def must_not_run(*_a, **_kw):
        raise AssertionError("early exit/context reached before validator")

    monkeypatch.setattr(sync, "handle_scan_staged", must_not_run)
    monkeypatch.setattr(sync, "_build_context", must_not_run)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--agent-status", "--scan-staged"])
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == 2


def test_validator_runs_before_build_context_for_hash_report(monkeypatch):
    def must_not_run(*_a, **_kw):
        raise AssertionError("_build_context reached before validator")

    monkeypatch.setattr(sync, "_build_context", must_not_run)
    monkeypatch.setattr(
        sys, "argv",
        ["sync.py", "--agent-status", "--hash-report", "report.json"],
    )
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "sid",
    ["../evil", "a/b", "a\\b", "/absolute", "..", ""],
    ids=["dotdot", "slash", "backslash", "absolute", "dotdot-only", "empty"],
)
def test_unsafe_session_value_exits_1_without_traceback(tmp_path, sid):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--agent-status", "--session", sid, "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert "session" in result.stderr.lower()


def test_config_load_error_exits_1_without_traceback(tmp_path):
    project = tmp_path / "project"
    config = _write_config(project, "\nmax-parallel-agents: 0\n")
    result = _run_cli(project, "--agent-status", config=config)
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
    assert "max-parallel-agents.invalid" in result.stderr


def test_missing_framework_checkout_exits_3(tmp_path, monkeypatch, capsys):
    project = tmp_path / "consumer"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "project: {name: consumer, prefix: co}\n", encoding="utf-8"
    )
    (project / ".git").mkdir()
    (project / ".gitmodules").write_text(
        '[submodule ".agent-meta"]\n\tpath = .agent-meta\n'
        "\turl = https://example.invalid/agent-meta.git\n",
        encoding="utf-8",
    )
    root = project / ".agent-meta"
    root.mkdir()
    monkeypatch.setattr(sync, "find_agent_meta_root", lambda _script: root)
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["sync.py", "--agent-status"])

    def must_not_run(*_a, **_kw):
        raise AssertionError("_build_context reached before checkout guard")

    monkeypatch.setattr(sync, "_build_context", must_not_run)
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == sync.EXIT_FRAMEWORK_CHECKOUT_MISSING == 3
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "framework root '.agent-meta' is not a git checkout" in captured.err


# ---------------------------------------------------------------------------
# M1: self-host read-only fixture with deviant schema enum
# ---------------------------------------------------------------------------

_AGENT_META_PARTS = (
    "agents", "commands", "config", "hooks", "rules", "schemas", "scripts",
    "snippets", "speech", "templates", "platform-configs", "VERSION",
)


def _copy_agent_meta(dst: Path) -> Path:
    dst.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for part in _AGENT_META_PARTS:
        src = _REPO_ROOT / part
        if src.is_dir():
            shutil.copytree(src, dst / part, ignore=ignore)
        else:
            shutil.copy2(src, dst / part)
    return dst


def test_self_host_fixture_no_schema_write_no_banner_json_pure(tmp_path):
    meta = _copy_agent_meta(tmp_path / "self-host")
    schema_path = meta / "config" / "project-config.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema["properties"]["roles"]["items"]["enum"] = ["__deviant_only__"]
    schema["properties"]["roles"]["items"]["$comment"] = "deviant enum"
    schema_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    schema_before = schema_path.read_bytes()

    _write_config(meta, "\nagent_status:\n  format: table\n")
    before = sorted(str(p.relative_to(meta)) for p in meta.rglob("*") if p.is_file())

    result = _run_cli(meta, "--agent-status", "--format", "json")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    assert "auto-detected" not in result.stdout
    assert "DRY-RUN" not in result.stdout
    assert "auto-detected config" in result.stderr
    assert schema_path.read_bytes() == schema_before
    after = sorted(str(p.relative_to(meta)) for p in meta.rglob("*") if p.is_file())
    assert after == before


# ---------------------------------------------------------------------------
# Structural / separation guards
# ---------------------------------------------------------------------------

def test_parser_flags_and_stdout_clean_registration():
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--agent-status"])
    assert args.agent_status is True
    assert args.session is None
    assert args.status_all is False
    assert args.format is None
    assert args.detail is None

    assert "agent_status" in sync._STDOUT_CLEAN_MODES
    handlers = [handler for _predicate, handler in sync._MODE_HANDLERS]
    assert sync._handle_agent_status in handlers
    assert sync._handler_flag_name(sync._handle_agent_status) == "--agent-status"


def test_agent_status_handler_has_no_probe_symbols_or_provider_literals():
    source = inspect.getsource(sync._handle_agent_status)
    lowered = source.lower()
    for forbidden in (
        "status_probe", "merge_probe_results", "mergedstatussnapshot",
        "probe_", "--probe-response", "--probe-state", "socket", "urllib",
        "http", "subprocess",
    ):
        assert forbidden not in lowered, forbidden
    for provider in (
        "Claude", "Gemini", "Opencode", "Continue", "Copilot", "Mammouth",
        "ZCode", "Codex", "KimiCode", "Hermes",
    ):
        assert provider.lower() not in lowered, provider
    assert "provider ==" not in source


def test_validator_and_merge_handler_have_no_forbidden_modules_or_provider_literals():
    source = (
        inspect.getsource(sync._validate_agent_status_flags)
        + "\n"
        + inspect.getsource(sync._handle_status_probe_merge)
    )
    lowered = source.lower()
    for forbidden in (
        "socket", "urllib", "http", "subprocess", "sendmessage", "send_message",
        "taskstop", "send_input", "close_agent", "wait_agent",
    ):
        assert forbidden not in lowered, forbidden
    for provider in (
        "Claude", "Gemini", "Opencode", "Continue", "Copilot", "Mammouth",
        "ZCode", "Codex", "KimiCode", "Hermes",
    ):
        assert provider not in source, provider
    assert "provider ==" not in source


def test_handler_and_validator_ast_have_no_forbidden_calls():
    for func in (sync._handle_agent_status, sync._validate_agent_status_flags):
        tree = ast.parse(inspect.getsource(func))
        names = {
            node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
        } | {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
        }
        for forbidden in (
            "write_atomic", "mkdir", "subprocess", "socket", "urlopen",
            "merge_probe_results", "Popen",
        ):
            assert forbidden not in names, forbidden


def test_merge_handler_ast_has_no_forbidden_calls():
    tree = ast.parse(inspect.getsource(sync._handle_status_probe_merge))
    names = {
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
    } | {
        node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
    }
    for forbidden in (
        "write_atomic", "mkdir", "subprocess", "socket", "urlopen", "Popen",
        "send_message", "SendMessage", "TaskStop", "send_input", "close_agent",
        "wait_agent", "eval", "exec", "compile", "open",
    ):
        assert forbidden not in names, forbidden


def test_status_probe_module_has_no_messaging_network_subprocess_or_writes():
    source = (_SCRIPTS / "lib" / "status_probe.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                assert root not in {
                    "socket", "urllib", "http", "subprocess", "requests",
                    "httpx", "aiohttp",
                }, alias.name
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").lstrip(".").split(".")[0]
            assert root not in {
                "socket", "urllib", "http", "subprocess", "requests",
                "httpx", "aiohttp",
            }, node.module
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                assert func.id not in {"eval", "exec", "compile", "__import__", "open", "input"}
            elif isinstance(func, ast.Attribute):
                assert func.attr not in {
                    "write_atomic", "mkdir", "unlink", "Popen",
                }
    lowered = source.lower()
    for forbidden in (
        "sendmessage", "send_message", "taskstop", "send_input", "close_agent",
        "wait_agent", "provider ==",
    ):
        assert forbidden not in lowered, forbidden
    for provider in (
        "Claude", "Gemini", "Opencode", "Continue", "Copilot", "Mammouth",
        "ZCode", "Codex", "KimiCode", "Hermes",
    ):
        assert provider not in source, provider


# ---------------------------------------------------------------------------
# Task-12: --status-probe-merge (IC-3/IC-9/IC-10, F5, I4)
# ---------------------------------------------------------------------------

def test_merge_parser_flags_and_registrations():
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--status-probe-merge"])
    assert args.status_probe_merge is True
    assert args.probe_response is None
    assert args.probe_state is None

    args = parser.parse_args(
        ["--status-probe-merge", "--probe-response", "a.jsonl",
         "--probe-response", "-", "--probe-state", "empty"]
    )
    assert args.probe_response == ["a.jsonl", "-"]
    assert args.probe_state == "empty"

    assert "agent_status" in sync._STDOUT_CLEAN_MODES
    assert "status_probe_merge" in sync._STDOUT_CLEAN_MODES
    handlers = [handler for _predicate, handler in sync._MODE_HANDLERS]
    assert sync._handle_agent_status in handlers
    assert sync._handle_status_probe_merge in handlers
    assert sync._handler_flag_name(sync._handle_status_probe_merge) == "--status-probe-merge"


def test_merge_handler_output_equals_render_merged_status_with_overrides(
    tmp_path, monkeypatch, capsys
):
    from lib.status_probe import MergedStatusSnapshot

    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id="s1",
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    merged = MergedStatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id="s1",
        sources=tuple((source, "empty") for source in SOURCES) + (("probe", "unavailable"),),
    )
    calls = []

    def fake_collect(project_root, config, *, session_id=None, scope="current", now=None):
        calls.append(("collect", project_root, config, session_id, scope))
        return fixed

    def fake_merge(snapshot, response_texts, *, project_root, config=None,
                   probe_state=None, now=None):
        calls.append(("merge", snapshot, tuple(response_texts), project_root,
                      config, probe_state))
        return merged

    def fake_render(value, *, format="table", detail="normal"):
        calls.append(("render", value, format, detail))
        return "MERGED-OUTPUT"

    monkeypatch.setattr(sync, "collect_status", fake_collect)
    import lib.status_probe as status_probe
    monkeypatch.setattr(status_probe, "merge_probe_results", fake_merge)
    monkeypatch.setattr(status_probe, "render_merged_status", fake_render)

    resp = tmp_path / "resp.jsonl"
    resp.write_text('{"protocol":"status-response-v1"}\n', encoding="utf-8")
    config = {"agent_status": {"format": "table", "detail": "summary"}}
    ctx = _merge_handler_ctx(
        tmp_path, "--format", "json", "--detail", "full",
        "--probe-response", str(resp),
        config=config, config_path=tmp_path / "exists.yaml",
    )
    assert _run_merge_handler(ctx) == 0
    out = capsys.readouterr().out
    assert out == "MERGED-OUTPUT\n"
    assert ctx.read_only is True
    assert ctx.mode == "status-probe-merge"
    assert calls[0] == ("collect", tmp_path, config, None, "current")
    assert calls[1][0] == "merge"
    assert calls[1][2] == ('{"protocol":"status-response-v1"}\n',)
    assert calls[1][3] == tmp_path
    assert calls[1][4] == config
    assert calls[1][5] is None
    assert calls[2] == ("render", merged, "json", "full")


@pytest.mark.parametrize(
    "extra,expected_scope,expected_session",
    [
        ([], "current", None),
        (["--session", "s1"], "current", "s1"),
        (["--all"], "all", None),
    ],
    ids=["default", "session", "all"],
)
def test_merge_handler_scope_passes_to_collect(
    tmp_path, monkeypatch, extra, expected_scope, expected_session
):
    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    calls = []

    def fake_collect(project_root, config, *, session_id=None, scope="current", now=None):
        calls.append((session_id, scope))
        return fixed

    monkeypatch.setattr(sync, "collect_status", fake_collect)
    import lib.status_probe as status_probe
    monkeypatch.setattr(status_probe, "merge_probe_results",
                        lambda *a, **k: status_probe.MergedStatusSnapshot(
                            generated_at="2026-12-30T12:00:00+00:00"))
    monkeypatch.setattr(status_probe, "render_merged_status",
                        lambda *a, **k: "OUT")
    ctx = _merge_handler_ctx(tmp_path, *extra, config={}, config_path=tmp_path / "exists.yaml")
    assert _run_merge_handler(ctx) == 0
    assert calls == [(expected_session, expected_scope)]


def test_merge_handler_adds_config_missing_gap_before_merge(
    tmp_path, monkeypatch, capsys
):
    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    captured = {}

    def fake_merge(snapshot, response_texts, *, project_root, config=None,
                   probe_state=None, now=None):
        captured["snapshot"] = snapshot
        captured["response_texts"] = tuple(response_texts)
        captured["probe_state"] = probe_state
        captured["project_root"] = project_root
        return object()

    monkeypatch.setattr(sync, "collect_status", lambda *a, **k: fixed)
    import lib.status_probe as status_probe
    monkeypatch.setattr(status_probe, "merge_probe_results", fake_merge)
    monkeypatch.setattr(status_probe, "render_merged_status",
                        lambda *a, **k: "RENDERED")
    ctx = _merge_handler_ctx(
        tmp_path, "--probe-state", "unavailable",
        config={}, config_path=tmp_path / "missing.yaml",
    )
    assert _run_merge_handler(ctx) == 0
    assert capsys.readouterr().out == "RENDERED\n"
    assert captured["response_texts"] == ()
    assert captured["probe_state"] == "unavailable"
    assert captured["project_root"] == tmp_path
    gaps = captured["snapshot"].gaps
    assert any(
        gap.source == "config" and gap.kind == "missing"
        and gap.message == "no project config; using documented defaults"
        for gap in gaps
    )


def test_merge_enabled_false_skips_probe_io_and_collect(tmp_path, monkeypatch, capsys):
    ctx = _merge_handler_ctx(
        tmp_path, "--probe-response", str(tmp_path / "missing.jsonl"),
        config={"agent_status": {"enabled": False}},
        config_path=tmp_path / "exists.yaml",
    )

    def boom(*_a, **_kw):
        raise AssertionError("no probe I/O or collect_status on disabled status")

    monkeypatch.setattr(sync, "collect_status", boom)
    monkeypatch.setattr(Path, "read_bytes", boom)
    assert _run_merge_handler(ctx) == 0
    captured = capsys.readouterr()
    assert captured.out == ""


def test_merge_enabled_false_cli_with_unreadable_file_exits_0(tmp_path):
    project = _project(tmp_path, "\nagent_status:\n  enabled: false\n")
    result = _run_cli(
        project, "--status-probe-merge",
        "--probe-response", str(tmp_path / "does-not-exist.jsonl"),
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


def test_merge_unreadable_probe_file_exits_1_before_collect(
    tmp_path, monkeypatch, capsys
):
    ctx = _merge_handler_ctx(
        tmp_path, "--probe-response", str(tmp_path / "missing.jsonl"),
        config={}, config_path=tmp_path / "exists.yaml",
    )
    monkeypatch.setattr(
        sync, "collect_status",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("collect_status must not run before probe input")
        ),
    )
    assert _run_merge_handler(ctx) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err


def test_merge_invalid_utf8_probe_file_exits_1_before_collect(
    tmp_path, monkeypatch, capsys
):
    bad = tmp_path / "bad.jsonl"
    bad.write_bytes(b"\xff\xfe\xfa")
    ctx = _merge_handler_ctx(
        tmp_path, "--probe-response", str(bad),
        config={}, config_path=tmp_path / "exists.yaml",
    )
    monkeypatch.setattr(
        sync, "collect_status",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("collect_status must not run before probe input")
        ),
    )
    assert _run_merge_handler(ctx) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err


def test_merge_invalid_utf8_probe_file_cli_exits_1(tmp_path):
    project = _project(tmp_path)
    bad = tmp_path / "bad.jsonl"
    bad.write_bytes(b"\xff\xfe\xfa")
    result = _run_cli(
        project, "--status-probe-merge", "--probe-response", str(bad),
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


def test_merge_probe_response_from_file_overrides_and_marks_probe_ok(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "s1", agent="dev", task_id="task-1", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    resp = tmp_path / "resp.jsonl"
    resp.write_text(
        json.dumps(_probe_record(status="done", result="finished")) + "\n",
        encoding="utf-8",
    )
    result = _run_cli(
        project, "--status-probe-merge", "--probe-response", str(resp),
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "ok"
    rows = [row for row in data["rows"] if row["agent"] == "dev"]
    assert rows and rows[0]["status"] == "done"
    assert rows[0]["source"] == "probe"
    assert any(
        gap["source"] == "probe" and gap["kind"] == "deviation"
        for gap in data["gaps"]
    )


def test_merge_probe_response_from_stdin(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "s1", agent="dev", task_id="task-1", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    result = _run_cli(
        project, "--status-probe-merge", "--probe-response", "-",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
        input_text=json.dumps(_probe_record()),
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "ok"
    assert any(row["agent"] == "dev" and row["source"] == "probe" for row in data["rows"])


def test_merge_multiple_probe_response_files(tmp_path):
    project = _project(tmp_path)
    _written_session(
        project, "s1", agent="dev", task_id="task-1", status="running",
        minutes_ago=1, updated_minutes_ago=0,
    )
    first = tmp_path / "first.jsonl"
    first.write_text(json.dumps(_probe_record(agent="dev")), encoding="utf-8")
    second = tmp_path / "second.jsonl"
    second.write_text(
        json.dumps(_probe_record(agent="probe-agent", task_ref="task-9")),
        encoding="utf-8",
    )
    result = _run_cli(
        project, "--status-probe-merge",
        "--probe-response", str(first),
        "--probe-response", str(second),
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "ok"
    agents = [row["agent"] for row in data["rows"]]
    assert "dev" in agents
    assert "probe-agent" in agents
    # Existing rows stay first, new probe rows are appended deterministically.
    assert agents.index("dev") < agents.index("probe-agent")


def test_merge_mixed_stdin_and_file_probe_responses(tmp_path):
    project = _project(tmp_path)
    file_resp = tmp_path / "file.jsonl"
    file_resp.write_text(json.dumps(_probe_record(agent="dev")), encoding="utf-8")
    result = _run_cli(
        project, "--status-probe-merge",
        "--probe-response", str(file_resp),
        "--probe-response", "-",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
        input_text=json.dumps(_probe_record(agent="stdin-agent", task_ref="task-7")),
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "ok"
    agents = {row["agent"] for row in data["rows"]}
    assert {"dev", "stdin-agent"} <= agents


@pytest.mark.parametrize("source", ["file", "stdin"], ids=["file", "stdin"])
def test_merge_empty_probe_response_is_unavailable_with_gap(tmp_path, source):
    project = _project(tmp_path)
    if source == "file":
        empty = tmp_path / "empty.jsonl"
        empty.write_text("", encoding="utf-8")
        result = _run_cli(
            project, "--status-probe-merge", "--probe-response", str(empty),
            "--format", "json",
            config=project / ".meta-config" / "project.yaml",
        )
    else:
        result = _run_cli(
            project, "--status-probe-merge", "--probe-response", "-",
            "--format", "json",
            config=project / ".meta-config" / "project.yaml",
            input_text="",
        )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "unavailable"
    probe_gaps = [gap for gap in data["gaps"] if gap["source"] == "probe"]
    assert probe_gaps
    assert probe_gaps[0]["kind"] == "unavailable"


def test_merge_probe_state_unavailable_gap_text_and_exit_0(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "unavailable",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "unavailable"
    probe_gaps = [gap for gap in data["gaps"] if gap["source"] == "probe"]
    assert len(probe_gaps) == 1
    assert probe_gaps[0]["kind"] == "unavailable"
    assert "no probe tool declared" in probe_gaps[0]["message"]
    assert "artefact-only view" in probe_gaps[0]["message"]


def test_merge_probe_state_empty_no_gap(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "empty"
    assert not [gap for gap in data["gaps"] if gap["source"] == "probe"]


@pytest.mark.parametrize(
    "text,expected_kind",
    [
        ('{"protocol":"status-response-v1","request_id":"SQ-abc123",'
         '"agent":"dev","error":"timeout"}', "timeout"),
        ("{broken", "invalid"),
        ('{"protocol":"status-response-v1","request_id":"SQ-abc123",'
         '"agent":"dev","error":"unavailable"}', "unavailable"),
    ],
    ids=["timeout", "unparseable", "unavailable"],
)
def test_merge_probe_errors_render_gaps_and_exit_0(tmp_path, text, expected_kind):
    project = _project(tmp_path)
    resp = tmp_path / "resp.jsonl"
    resp.write_text(text, encoding="utf-8")
    result = _run_cli(
        project, "--status-probe-merge", "--probe-response", str(resp),
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    probe_gaps = [gap for gap in data["gaps"] if gap["source"] == "probe"]
    assert any(gap["kind"] == expected_kind for gap in probe_gaps)


def test_merge_without_probe_flags_is_unavailable_with_gap(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["sources"]["probe"] == "unavailable"
    probe_gaps = [gap for gap in data["gaps"] if gap["source"] == "probe"]
    assert any(gap["kind"] == "unavailable" for gap in probe_gaps)


def test_merge_config_disable_stdout_empty(tmp_path):
    project = _project(tmp_path, "\nagent_status:\n  enabled: false\n")
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "unavailable",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert "Traceback" not in result.stderr


def test_merge_config_findings_go_to_stderr_not_stdout(tmp_path):
    project = _project(
        tmp_path, "\nagent_status:\n  format: bogus\n  cadence: nope\n",
    )
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    assert "agent_status.format" in result.stderr
    assert "agent_status.format" not in result.stdout


def test_merge_json_is_pure_object_with_probe_source(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty",
        "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert "DRY-RUN" not in result.stdout
    assert "auto-detected" not in result.stdout
    assert "probe" in data["sources"]


def test_merge_missing_config_skips_wizard_and_returns_config_and_probe_gaps(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    result = _run_cli(
        empty, "--status-probe-merge", "--probe-state", "unavailable",
        "--format", "json",
        stdin=subprocess.DEVNULL,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert any(
        gap["source"] == "config" and gap["kind"] == "missing"
        and gap["message"] == "no project config; using documented defaults"
        for gap in data["gaps"]
    )
    assert data["sources"]["probe"] == "unavailable"
    assert "Setup-Wizard" not in result.stderr
    assert "Setup-Wizard" not in result.stdout
    assert "DRY-RUN" not in result.stdout
    assert list(empty.iterdir()) == []


def test_merge_unsafe_session_value_exits_1_without_traceback(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--session", "../evil",
        "--probe-state", "empty", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert "session" in result.stderr.lower()


def test_merge_config_load_error_exits_1_without_traceback(tmp_path):
    project = tmp_path / "project"
    config = _write_config(project, "\nmax-parallel-agents: 0\n")
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty", config=config,
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
    assert "max-parallel-agents.invalid" in result.stderr


def test_merge_allowed_flags_pass_validator():
    parser = sync._build_arg_parser()
    args = _validate(
        parser,
        [
            "--status-probe-merge",
            "--config", "x.yaml",
            "--no-local-config",
            "--harness", "claude",
            "--probe-response", "resp.jsonl",
            "--probe-response", "-",
        ],
    )
    assert args.status_probe_merge is True
    assert args.probe_response == ["resp.jsonl", "-"]
    assert args.probe_state is None

    args = _validate(
        parser,
        [
            "--status-probe-merge",
            "--config", "x.yaml",
            "--no-local-config",
            "--harness", "claude",
            "--probe-state", "empty",
        ],
    )
    assert args.status_probe_merge is True
    assert args.probe_state == "empty"


def test_merge_no_local_config_flag_is_allowed(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty",
        "--no-local-config", "--format", "json",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["sources"]["probe"] == "empty"


def test_merge_invalid_harness_guard_error_exits_1(tmp_path):
    project = _project(tmp_path)
    result = _run_cli(
        project, "--status-probe-merge", "--probe-state", "empty",
        "--harness", "does-not-exist",
        config=project / ".meta-config" / "project.yaml",
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("extra", _MODE_FLAG_ARGS, ids=lambda e: e[0])
def test_merge_mode_flag_conflicts_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--status-probe-merge", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize("extra", _EARLY_GLOBAL_ARG_LISTS, ids=lambda e: e[0])
def test_merge_early_global_modifier_flags_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--status-probe-merge", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "extra",
    [
        ["--include-semantic"],
        ["--accept", "c1"],
        ["--accept-runtime", "c1"],
        ["--preview", "preview.json"],
    ],
    ids=["include-semantic", "accept", "accept-runtime", "preview"],
)
def test_merge_four_existing_validated_flags_without_parent_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--status-probe-merge", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize("extra", _INERT_ARG_LISTS, ids=lambda e: e[0])
def test_merge_inert_companion_flags_are_allowed(extra):
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--status-probe-merge", *extra])
    # Must not raise.
    sync._validate_agent_status_flags(parser, args)


def test_agent_status_and_merge_are_mutually_exclusive():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", "--status-probe-merge"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "extra",
    [
        ["--probe-response", "resp.jsonl"],
        ["--probe-response", "-"],
        ["--probe-state", "empty"],
        ["--probe-state", "unavailable"],
    ],
    ids=["response-path", "response-stdin", "state-empty", "state-unavailable"],
)
def test_agent_status_with_probe_flags_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(parser, ["--agent-status", *extra])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "extra",
    [["--probe-response", "resp.jsonl"], ["--probe-state", "empty"]],
    ids=["probe-response", "probe-state"],
)
def test_stray_probe_flags_without_mode_exit_2(extra):
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        sync._validate_agent_status_flags(parser, parser.parse_args(extra))
    assert exc.value.code == 2


def test_merge_probe_response_plus_probe_state_exit_2():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(
            parser,
            ["--status-probe-merge", "--probe-response", "r.jsonl",
             "--probe-state", "empty"],
        )
    assert exc.value.code == 2


def test_merge_stdin_probe_response_twice_exit_2():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(
            parser,
            ["--status-probe-merge", "--probe-response", "-",
             "--probe-response", "-"],
        )
    assert exc.value.code == 2


def test_merge_invalid_probe_state_choice_exit_2():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--status-probe-merge", "--probe-state", "bogus"])
    assert exc.value.code == 2


def test_merge_session_plus_all_exit_2():
    parser = sync._build_arg_parser()
    with pytest.raises(SystemExit) as exc:
        _validate(
            parser,
            ["--status-probe-merge", "--session", "s1", "--all"],
        )
    assert exc.value.code == 2


def test_merge_detail_and_details_are_distinct_and_ambiguous_prefix_exit_2():
    parser = sync._build_arg_parser()
    args = parser.parse_args(["--status-probe-merge", "--detail", "full"])
    assert args.detail == "full"
    assert args.details is None

    args = parser.parse_args(["--status-probe-merge", "--details", "note"])
    assert args.details == "note"
    assert args.detail is None

    for ambiguous in ("--detai", "--det"):
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(["--status-probe-merge", ambiguous, "full"])
        assert exc.value.code == 2


@pytest.mark.parametrize("fmt", ["table", "json"])
def test_agent_status_output_byte_identical_without_probe_flags(
    tmp_path, monkeypatch, capsys, fmt
):
    fixed = StatusSnapshot(
        generated_at="2026-12-30T12:00:00+00:00",
        scope="current",
        session_id=None,
        rows=(),
        sources=tuple((source, "empty") for source in SOURCES),
    )
    monkeypatch.setattr(sync, "collect_status", lambda *a, **k: fixed)
    ctx = _handler_ctx(
        tmp_path, "--format", fmt,
        config={"agent_status": {}}, config_path=tmp_path / "exists.yaml",
    )
    assert _run_handler(ctx) == 0
    assert capsys.readouterr().out == render_status(fixed, format=fmt, detail="normal") + "\n"


@pytest.mark.parametrize(
    "mode_args",
    [["--agent-status"], ["--status-probe-merge"]],
    ids=["agent-status", "status-probe-merge"],
)
def test_main_build_context_allow_setup_false_for_both_status_modes(
    tmp_path, monkeypatch, mode_args
):
    captured = {}

    class _Stop(Exception):
        pass

    def fake_build(args, agent_meta_root, log, **kwargs):
        captured["kwargs"] = kwargs
        raise _Stop()

    monkeypatch.setattr(sync, "_build_context", fake_build)
    monkeypatch.setattr(sync, "framework_checkout_problem", lambda *a, **k: None)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["sync.py", *mode_args])
    with pytest.raises(_Stop):
        sync.main()
    assert captured["kwargs"] == {"allow_setup": False}


def test_merge_validator_runs_before_scan_staged_and_build_context(monkeypatch):
    parser = sync._build_arg_parser()

    def must_not_run(*_a, **_kw):
        raise AssertionError("early exit/context reached before validator")

    monkeypatch.setattr(sync, "handle_scan_staged", must_not_run)
    monkeypatch.setattr(sync, "_build_context", must_not_run)
    monkeypatch.setattr(
        sys, "argv", ["sync.py", "--status-probe-merge", "--scan-staged"]
    )
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == 2


def test_merge_missing_framework_checkout_exits_3(tmp_path, monkeypatch, capsys):
    project = tmp_path / "consumer"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "project: {name: consumer, prefix: co}\n", encoding="utf-8"
    )
    (project / ".git").mkdir()
    (project / ".gitmodules").write_text(
        '[submodule ".agent-meta"]\n\tpath = .agent-meta\n'
        "\turl = https://example.invalid/agent-meta.git\n",
        encoding="utf-8",
    )
    root = project / ".agent-meta"
    root.mkdir()
    monkeypatch.setattr(sync, "find_agent_meta_root", lambda _script: root)
    monkeypatch.chdir(project)
    monkeypatch.setattr(
        sys, "argv", ["sync.py", "--status-probe-merge", "--probe-state", "empty"]
    )

    def must_not_run(*_a, **_kw):
        raise AssertionError("_build_context reached before checkout guard")

    monkeypatch.setattr(sync, "_build_context", must_not_run)
    with pytest.raises(SystemExit) as exc:
        sync.main()
    assert exc.value.code == sync.EXIT_FRAMEWORK_CHECKOUT_MISSING == 3
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "framework root '.agent-meta' is not a git checkout" in captured.err


def test_self_host_fixture_merge_mode_no_schema_write_no_banner_json_pure(tmp_path):
    meta = _copy_agent_meta(tmp_path / "self-host")
    schema_path = meta / "config" / "project-config.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema["properties"]["roles"]["items"]["enum"] = ["__deviant_only__"]
    schema_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    schema_before = schema_path.read_bytes()

    _write_config(meta, "\nagent_status:\n  format: table\n")
    before = sorted(str(p.relative_to(meta)) for p in meta.rglob("*") if p.is_file())

    result = _run_cli(
        meta, "--status-probe-merge", "--probe-state", "empty", "--format", "json"
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    assert data["sources"]["probe"] == "empty"
    assert "auto-detected" not in result.stdout
    assert "DRY-RUN" not in result.stdout
    assert "auto-detected config" in result.stderr
    assert schema_path.read_bytes() == schema_before
    after = sorted(str(p.relative_to(meta)) for p in meta.rglob("*") if p.is_file())
    assert after == before
