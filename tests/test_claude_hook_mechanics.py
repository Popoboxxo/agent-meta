"""Claude-mechanics capabilities for hooks and permissions (issue #1533).

Covers the four opt-in mechanics:

* ``hook-pre-compact`` -- register the ``PreCompact`` event
  (``hooks/1-generic/pre-compact-checkpoint.sh``): a checkpoint is written
  before compaction and exit code 2 can block it.
* ``hook-config-change`` -- register the ``ConfigChange`` decision event
  (``hooks/1-generic/config-change-guard.sh``): blocks the settings reload
  when a project settings edit removes every managed guard registration.
* ``hook-exec-args-form`` -- emit handlers as ``command`` + ``args`` (exec
  form), so a path placeholder needs no quoting, instead of one shell string.
* ``permissions-block-writes-outside-working-directories`` -- additively
  merge ``permissions.blockWritesOutsideWorkingDirectories: true`` into the
  provider settings file (Write/Edit/NotebookEdit only, never shell commands).

Contract under test:

1. Data invariant: every registered provider declares all four flags as
   booleans, default ``false``; the header records both doc URLs and the
   retrieval date (2026-11-30).
2. Generator: with all flags off the registration artifact is unchanged (no
   ``PreCompact``/``ConfigChange`` key, string-form commands only, no
   permission key); each flag on adds exactly its mechanic.
3. Scripts: PreCompact writes the checkpoint and only blocks on request;
   ConfigChange blocks only the narrow self-disable case and fails open on
   every unknown shape.
4. Exec form: writer shape, parser roundtrip, idempotent re-sync and a run in
   a project path containing spaces.

Run: python3 -m pytest tests/test_claude_hook_mechanics.py -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.capability_docs import assert_flag_documented

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.hooks import (  # noqa: E402
    _hook_settings_handler,
    parse_hook_handler,
    sync_hooks,
)
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.settings_flags import (  # noqa: E402
    BLOCK_WRITES_KEY,
    STATUS_SKIPPED,
    STATUS_WARNED,
    STATUS_WRITTEN,
    sync_permission_flags,
)

_BASH = shutil.which("bash") or "bash"
_HOOKS = _REPO_ROOT / "hooks" / "1-generic"
_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"

#: All four flags of this issue, default off.
_FLAGS = (
    "hook-pre-compact",
    "hook-config-change",
    "hook-exec-args-form",
    "permissions-block-writes-outside-working-directories",
)

_QUOTED = (
    'AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash '
    '"${CLAUDE_PROJECT_DIR}"/.claude/hooks/'
)

pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin"), reason="requires bash"
)


# --- helpers ---------------------------------------------------------------


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


def _sync(
    project_root: Path,
    caps: dict,
    hooks_cfg: dict | None = None,
    provider: str = "Claude",
) -> SyncLog:
    log = SyncLog()
    config = {"platforms": [], "hooks": hooks_cfg or {}}
    sync_hooks(
        _REPO_ROOT,
        project_root,
        config,
        log,
        dry_run=False,
        provider=provider,
        provider_config=load_providers_config(_REPO_ROOT),
        provider_capabilities=caps,
    )
    return log


def _settings(project_root: Path) -> dict:
    return json.loads(
        (project_root / ".claude" / "settings.json").read_text(encoding="utf-8")
    )


def _handlers(settings: dict) -> list[dict]:
    return [
        handler
        for entries in settings.get("hooks", {}).values()
        for entry in entries
        for handler in entry.get("hooks", [])
    ]


def _handler_for(settings: dict, filename: str) -> dict:
    matches = [
        handler for handler in _handlers(settings)
        if filename in json.dumps(handler)
    ]
    assert len(matches) == 1, (filename, matches)
    return matches[0]


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text("name: demo\n", encoding="utf-8")
    return root


def _deploy(root: Path, *names: str, hooks_subdir: str = ".claude/hooks") -> Path:
    """Deploy hook scripts like sync.py (render the provider placeholders)."""
    target = root / hooks_subdir
    (target / "lib").mkdir(parents=True, exist_ok=True)
    shutil.copy(
        _HOOKS / "lib" / "hook_common.sh", target / "lib" / "hook_common.sh"
    )
    shutil.copy(
        _HOOKS / "lib" / "hook_precompact_checkpoint.py",
        target / "lib" / "hook_precompact_checkpoint.py",
    )
    for name in names:
        text = (_HOOKS / name).read_text(encoding="utf-8")
        text = text.replace("{{PENDING_TASKS_FILE}}", ".claude/pending-tasks.md")
        text = text.replace("{{EXTENSION_DIR}}", ".claude/3-project")
        (target / name).write_text(text, encoding="utf-8")
    return target


def _env(**extra: str) -> dict:
    env = dict(os.environ)
    for key in (
        "AM_PROJECT_DIR",
        "AM_PRECOMPACT_CHECKPOINT_DIR",
        "AM_PRECOMPACT_BLOCK_ON_FAILURE",
    ):
        env.pop(key, None)
    env.update(extra)
    return env


def _run(
    script: Path, payload: dict, cwd: Path, env: dict, timeout: int = 60
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_BASH, str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(cwd),
        env=env,
        timeout=timeout,
    )


# --- 1. data invariant ------------------------------------------------------


def test_every_provider_declares_all_mechanics_flags():
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        for flag in _FLAGS:
            assert flag in caps, f"{name}: missing {flag}"
            assert isinstance(caps[flag], bool), f"{name}.{flag} must be a bool"
            assert caps[flag] is False, (
                f"{name}.{flag} must default to false (opt-in, #1533)"
            )


def test_flags_document_doc_urls_and_retrieval_date():
    """AC-1533-1: every new flag records its doc URL and retrieval date."""
    header = _CAPABILITIES.read_text(encoding="utf-8").split("capabilities:", 1)[0]
    for flag in _FLAGS:
        urls = ("https://code.claude.com/docs/en/hooks",)
        if flag == "permissions-block-writes-outside-working-directories":
            urls += ("https://code.claude.com/docs/en/permissions",)
        assert_flag_documented(header, flag, urls)


# --- 2. generator ----------------------------------------------------------


def test_default_output_is_unchanged(tmp_path):
    """AC-1533-2: all flags off -> no new event, no args form, no permission."""
    _sync(tmp_path, caps={})

    settings = _settings(tmp_path)
    assert "PreCompact" not in settings.get("hooks", {})
    assert "ConfigChange" not in settings.get("hooks", {})
    handlers = _handlers(settings)
    assert handlers, "sanity: default hooks must be registered"
    assert all("args" not in handler for handler in handlers)
    assert all(str(handler.get("command", "")).startswith(_QUOTED) for handler in handlers)
    assert BLOCK_WRITES_KEY.split(".")[1] not in settings.get("permissions", {})


def test_non_bool_flag_never_enables(tmp_path):
    _sync(
        tmp_path,
        caps={flag: "true" for flag in _FLAGS},
        hooks_cfg={
            "pre-compact-checkpoint": {"enabled": True},
            "config-change-guard": {"enabled": True},
        },
    )

    settings = _settings(tmp_path)
    assert "PreCompact" not in settings.get("hooks", {})
    assert "ConfigChange" not in settings.get("hooks", {})
    assert all("args" not in handler for handler in _handlers(settings))


def test_pre_compact_registration_is_capability_driven(tmp_path):
    _sync(
        tmp_path,
        caps={"hook-pre-compact": True},
        hooks_cfg={"pre-compact-checkpoint": {"enabled": True}},
    )

    entries = _settings(tmp_path)["hooks"].get("PreCompact", [])
    assert entries, "the opted-in PreCompact registration is missing"
    assert "pre-compact-checkpoint.sh" in json.dumps(entries)
    # Other events stay untouched.
    assert "ConfigChange" not in _settings(tmp_path)["hooks"]


def test_pre_compact_not_registered_without_capability(tmp_path):
    _sync(
        tmp_path,
        caps={},
        hooks_cfg={"pre-compact-checkpoint": {"enabled": True}},
    )
    assert "PreCompact" not in _settings(tmp_path).get("hooks", {})


def test_config_change_registration_is_capability_driven(tmp_path):
    _sync(
        tmp_path,
        caps={"hook-config-change": True},
        hooks_cfg={"config-change-guard": {"enabled": True}},
    )

    entries = _settings(tmp_path)["hooks"].get("ConfigChange", [])
    assert entries, "the opted-in ConfigChange registration is missing"
    assert entries[0]["matcher"] == "project_settings"
    assert "config-change-guard.sh" in json.dumps(entries)


# --- 3. exec args form -----------------------------------------------------


def test_exec_args_form_writer_shape():
    handler = _hook_settings_handler(
        "x.sh", ".claude/hooks", "${CLAUDE_PROJECT_DIR}", exec_args_form=True
    )
    assert handler == {
        "type": "command",
        "command": "env",
        "args": [
            "AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR}",
            "bash",
            "${CLAUDE_PROJECT_DIR}/.claude/hooks/x.sh",
        ],
    }


def test_exec_args_form_without_anchor():
    handler = _hook_settings_handler(
        "x.sh", ".claude/hooks", "", exec_args_form=True
    )
    assert handler == {
        "type": "command",
        "command": "bash",
        "args": [".claude/hooks/x.sh"],
    }


def test_exec_args_form_registration_is_capability_driven(tmp_path):
    _sync(tmp_path, caps={"hook-exec-args-form": True})

    settings = _settings(tmp_path)
    handler = _handler_for(settings, "orchestrator-guard.sh")
    assert handler == {
        "type": "command",
        "command": "env",
        "args": [
            "AM_PROJECT_DIR=${CLAUDE_PROJECT_DIR}",
            "bash",
            "${CLAUDE_PROJECT_DIR}/.claude/hooks/orchestrator-guard.sh",
        ],
    }
    assert all("args" in h for h in _handlers(settings))


def test_exec_args_form_resync_is_idempotent(tmp_path):
    _sync(tmp_path, caps={"hook-exec-args-form": True})
    first = _handlers(_settings(tmp_path))

    log = _sync(tmp_path, caps={"hook-exec-args-form": True})
    second = _handlers(_settings(tmp_path))

    assert len(second) == len(first), "exec-form entries were duplicated"
    assert second == first
    assert "[SAME]   .claude/settings.json" in log.unchanged


def test_exec_args_form_roundtrips_through_parser():
    for anchor in ("${CLAUDE_PROJECT_DIR}", ""):
        handler = _hook_settings_handler(
            "my-hook.sh", ".testprov/hooks", anchor, exec_args_form=True
        )
        assert parse_hook_handler(handler, ".testprov/hooks") == "my-hook.sh"


def test_exec_adapter_form_roundtrips_through_parser():
    handler = _hook_settings_handler(
        "gemini-cli-json-adapter.sh orchestrator-guard.sh",
        ".gemini/hooks",
        "${GEMINI_PROJECT_DIR}",
        exec_args_form=True,
    )
    assert parse_hook_handler(handler, ".gemini/hooks") == "orchestrator-guard.sh"


def test_exec_args_form_runs_in_project_path_with_spaces(tmp_path):
    """Exec form passes the path as ONE argument -- no quoting needed."""
    project = tmp_path / "my project dir"
    hooks = project / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "probe.sh").write_text(
        '#!/bin/bash\nprintf "%s" "${AM_PROJECT_DIR:-}"\n', encoding="utf-8"
    )
    handler = _hook_settings_handler(
        "probe.sh", ".claude/hooks", "${CLAUDE_PROJECT_DIR}", exec_args_form=True
    )
    # The harness substitutes the documented path placeholder as a plain string
    # (exec form never goes through a shell).
    argv = [
        token.replace("${CLAUDE_PROJECT_DIR}", str(project))
        for token in [handler["command"], *handler["args"]]
    ]
    result = subprocess.run(
        argv,
        env={"PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(project)},
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == str(project)


# --- 4. permission merge ---------------------------------------------------


def _write_settings(root: Path, document) -> Path:
    path = root / ".claude" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return path


def test_permission_flag_off_writes_nothing(tmp_path):
    status = sync_permission_flags(
        tmp_path, {"settings_file": ".claude/settings.json"}, {}, SyncLog(), False
    )
    assert status == STATUS_SKIPPED
    assert not (tmp_path / ".claude" / "settings.json").exists()


def test_permission_flag_merges_additively(tmp_path):
    path = _write_settings(
        tmp_path, {"permissions": {"deny": ["Bash(rm -rf:*)"]}}
    )
    status = sync_permission_flags(
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
        SyncLog(),
        False,
    )
    assert status == STATUS_WRITTEN
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["permissions"]["blockWritesOutsideWorkingDirectories"] is True
    # The user's own permission content is preserved.
    assert document["permissions"]["deny"] == ["Bash(rm -rf:*)"]


def test_permission_flag_preserves_user_value(tmp_path):
    path = _write_settings(
        tmp_path, {"permissions": {"blockWritesOutsideWorkingDirectories": False}}
    )
    before = path.read_text(encoding="utf-8")

    status = sync_permission_flags(
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
        SyncLog(),
        False,
    )
    assert status == STATUS_SKIPPED
    assert path.read_text(encoding="utf-8") == before


def test_permission_flag_warns_on_non_object_permissions(tmp_path):
    path = _write_settings(tmp_path, {"permissions": []})
    before = path.read_text(encoding="utf-8")

    status = sync_permission_flags(
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
        SyncLog(),
        False,
    )
    assert status == STATUS_WARNED
    assert path.read_text(encoding="utf-8") == before


def test_permission_flag_second_run_is_idempotent(tmp_path):
    _write_settings(tmp_path, {"permissions": {"deny": ["Bash(rm -rf:*)"]}})
    args = (
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
    )
    assert sync_permission_flags(*args, SyncLog(), False) == STATUS_WRITTEN
    path = tmp_path / ".claude" / "settings.json"
    content = path.read_text(encoding="utf-8")

    assert sync_permission_flags(*args, SyncLog(), False) == STATUS_SKIPPED
    assert path.read_text(encoding="utf-8") == content


def test_permission_flag_dry_run_writes_nothing(tmp_path):
    path = _write_settings(tmp_path, {"permissions": {}})
    before = path.read_text(encoding="utf-8")

    status = sync_permission_flags(
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
        SyncLog(),
        True,
    )
    assert status == STATUS_WRITTEN
    assert path.read_text(encoding="utf-8") == before


def test_permission_flag_warns_on_invalid_json(tmp_path):
    path = tmp_path / ".claude" / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not valid json", encoding="utf-8")

    status = sync_permission_flags(
        tmp_path,
        {"settings_file": ".claude/settings.json"},
        {"permissions-block-writes-outside-working-directories": True},
        SyncLog(),
        False,
    )
    assert status == STATUS_WARNED
    assert path.read_text(encoding="utf-8") == "{not valid json"


# --- 5. PreCompact script --------------------------------------------------


def test_pre_compact_writes_the_checkpoint(tmp_path):
    root = _project(tmp_path)
    (root / ".claude").mkdir()
    (root / ".claude" / "pending-tasks.md").write_text(
        "- [ ] fix the thing\n", encoding="utf-8"
    )
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    payload = {
        "hook_event_name": "PreCompact",
        "session_id": "abc-123",
        "trigger": "auto",
        "cwd": str(root),
        "transcript_path": "/tmp/transcript.jsonl",
        "custom_instructions": None,
    }
    result = _run(script, payload, root, _env(AM_PROJECT_DIR=str(root)))
    assert result.returncode == 0, result.stderr

    document = json.loads(
        (root / ".meta-viz" / "checkpoints" / "pre-compact" / "abc-123.json")
        .read_text(encoding="utf-8")
    )
    assert document["schema"] == "pre-compact-checkpoint-v1"
    assert document["session_id"] == "abc-123"
    assert document["trigger"] == "auto"
    assert document["transcript_path"] == "/tmp/transcript.jsonl"
    assert "- [ ] fix the thing" in document["pending_tasks"]


def test_pre_compact_custom_instructions_are_capped(tmp_path):
    root = _project(tmp_path)
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    payload = {
        "hook_event_name": "PreCompact",
        "session_id": "big",
        "custom_instructions": "x" * 25000,
    }
    result = _run(script, payload, root, _env(AM_PROJECT_DIR=str(root)))
    assert result.returncode == 0, result.stderr

    document = json.loads(
        (root / ".meta-viz" / "checkpoints" / "pre-compact" / "big.json")
        .read_text(encoding="utf-8")
    )
    assert len(document["custom_instructions"]) < 25000
    assert "truncated" in document["custom_instructions"]


def test_pre_compact_checkpoint_is_invisible_to_the_checkpoint_store(tmp_path):
    """The checkpoint lives in a subdirectory: the store's session glob never
    sees it, so list_sessions() does not list it as a session and
    cleanup_old_sessions() cannot delete it (review finding)."""
    from lib.checkpoint import CheckpointStore

    root = _project(tmp_path)
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    payload = {"hook_event_name": "PreCompact", "session_id": "abc-123"}
    assert _run(script, payload, root, _env(AM_PROJECT_DIR=str(root))).returncode == 0
    checkpoint = root / ".meta-viz" / "checkpoints" / "pre-compact" / "abc-123.json"
    assert checkpoint.is_file()

    store = CheckpointStore(project_root=root)
    assert store.list_sessions() == []
    assert store.cleanup_old_sessions(max_age_seconds=0) == 0
    assert checkpoint.is_file()


def test_pre_compact_blocks_only_on_request(tmp_path):
    root = _project(tmp_path)
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    # A file in the checkpoint dir's place makes the write fail.
    (root / ".meta-viz").mkdir()
    (root / ".meta-viz" / "checkpoints").write_text("not a directory", encoding="utf-8")
    payload = {"hook_event_name": "PreCompact", "session_id": "s", "trigger": "manual"}

    allowed = _run(script, payload, root, _env(AM_PROJECT_DIR=str(root)))
    assert allowed.returncode == 0
    assert "pre-compact-checkpoint" in allowed.stderr

    blocked = _run(
        script,
        payload,
        root,
        _env(AM_PROJECT_DIR=str(root), AM_PRECOMPACT_BLOCK_ON_FAILURE="1"),
    )
    assert blocked.returncode == 2
    assert "blocking compaction" in blocked.stderr


def test_pre_compact_ignores_foreign_events(tmp_path):
    root = _project(tmp_path)
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    result = _run(
        script,
        {"hook_event_name": "PostToolUse", "session_id": "s"},
        root,
        _env(AM_PROJECT_DIR=str(root)),
    )
    assert result.returncode == 0
    assert not (root / ".meta-viz").exists()


def _stdin_ignoring_interpreter(tmp_path: Path) -> Path:
    """A python3 stand-in that answers with rc 0 without reading stdin.

    Exactly what a wrapper/shim interpreter does when it never drains the
    payload -- the case in which the feeder's EPIPE used to decide the verdict.
    """
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    shim = bin_dir / "python3"
    shim.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    shim.chmod(0o700)
    return bin_dir


def test_pre_compact_verdict_comes_from_the_writer_not_the_feeder(tmp_path):
    """#1594: `set -o pipefail` made the FEEDER's status the checkpoint verdict.

    A writer that exits 0 without draining stdin let `printf` hit EPIPE, `$?`
    became 141 and the hook reported "could not be written (rc=141)" -- with
    AM_PRECOMPACT_BLOCK_ON_FAILURE=1 that blocked compaction even though the
    writer succeeded. `${PIPESTATUS[1]}` is the writer's own status.
    """
    root = _project(tmp_path)
    script = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    payload = {
        "hook_event_name": "PreCompact",
        "session_id": "big",
        # Larger than a pipe buffer, so the undrained stdin really closes.
        "custom_instructions": "x" * 300000,
    }
    env = _env(
        AM_PROJECT_DIR=str(root),
        PATH=str(_stdin_ignoring_interpreter(tmp_path)) + os.pathsep + os.environ["PATH"],
    )
    result = _run(script, payload, root, env)
    assert result.returncode == 0
    assert "could not be written" not in result.stderr

    blocking = _run(script, payload, root, dict(env, AM_PRECOMPACT_BLOCK_ON_FAILURE="1"))
    assert blocking.returncode == 0
    assert "blocking compaction" not in blocking.stderr


# --- 6. ConfigChange script ------------------------------------------------


def _deploy_guard(root: Path, index: str) -> tuple[Path, Path]:
    hooks = _deploy(root, "config-change-guard.sh")
    (hooks / ".agent-meta-managed").write_text(index, encoding="utf-8")
    settings_path = root / ".claude" / "settings.json"
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    return hooks / "config-change-guard.sh", settings_path


def _guard_payload(settings_path: Path, root: Path, source="project_settings") -> dict:
    return {
        "hook_event_name": "ConfigChange",
        "source": source,
        "file_path": str(settings_path),
        "cwd": str(root),
        "session_id": "abc",
    }


def _run_guard(script: Path, payload: dict, root: Path):
    return _run(script, payload, root, _env(AM_PROJECT_DIR=str(root)))


def test_config_change_allows_when_a_guard_is_still_registered(tmp_path):
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    settings_path.write_text(json.dumps({"hooks": {"PreToolUse": [
        {"hooks": [{"type": "command",
                    "command": "bash .claude/hooks/repo-containment.sh"}]}
    ]}}), encoding="utf-8")

    result = _run_guard(script, _guard_payload(settings_path, root), root)
    assert result.returncode == 0, result.stderr


def test_config_change_blocks_when_all_guards_are_removed(tmp_path):
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\norchestrator-guard.sh\n"
    )
    settings_path.write_text(json.dumps({"hooks": {"PreToolUse": [
        {"hooks": [{"type": "command", "command": "bash .claude/hooks/other.sh"}]}
    ]}}), encoding="utf-8")

    result = _run_guard(script, _guard_payload(settings_path, root), root)
    assert result.returncode == 2
    assert "config-change-guard" in result.stderr


def test_config_change_fails_open_on_unknown_shapes(tmp_path):
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    guards_gone = json.dumps({"hooks": {"PreToolUse": []}})

    cases = [
        # policy settings can never be blocked
        (_guard_payload(settings_path, root, source="policy_settings"), guards_gone),
        # user settings are not this project's guards
        (_guard_payload(settings_path, root, source="user_settings"), guards_gone),
        # malformed JSON
        (_guard_payload(settings_path, root), "{not json"),
        # no hooks section at all: a miss, never a false positive
        (_guard_payload(settings_path, root), json.dumps({"permissions": {}})),
    ]
    for payload, content in cases:
        settings_path.write_text(content, encoding="utf-8")
        result = _run_guard(script, payload, root)
        assert result.returncode == 0, (payload, content, result.stderr)


def test_config_change_without_managed_guards_allows(tmp_path):
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(root, "config-change-guard.sh\n")
    settings_path.write_text(json.dumps({"hooks": {}}), encoding="utf-8")

    result = _run_guard(script, _guard_payload(settings_path, root), root)
    assert result.returncode == 0, result.stderr


def test_relative_payload_cwd_outside_a_project_terminates(tmp_path):
    """Review finding: the root walk-up must terminate for cwd "." outside a
    project (it used to loop forever: dirname(".") is ".")."""
    root = _project(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    checkpoint_dir = tmp_path / "checkpoints"

    precompact = _deploy(root, "pre-compact-checkpoint.sh") / "pre-compact-checkpoint.sh"
    result = _run(
        precompact,
        {"hook_event_name": "PreCompact", "session_id": "rel", "cwd": "."},
        elsewhere,
        _env(AM_PRECOMPACT_CHECKPOINT_DIR=str(checkpoint_dir)),
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert (checkpoint_dir / "rel.json").is_file()

    script, settings_path = _deploy_guard(root, "config-change-guard.sh\n")
    settings_path.write_text(json.dumps({"hooks": {}}), encoding="utf-8")
    payload = {
        "hook_event_name": "ConfigChange",
        "source": "project_settings",
        "file_path": str(settings_path),
        "cwd": ".",
    }
    result = _run(script, payload, elsewhere, _env(), timeout=10)
    assert result.returncode == 0, result.stderr


# --- #1594: containment is decided on realpath, not a string prefix ------


def _guards_removed_settings() -> str:
    return json.dumps({"hooks": {"PreToolUse": [
        {"hooks": [{"type": "command", "command": "bash .claude/hooks/other.sh"}]}
    ]}})


def test_config_change_ignores_a_dotdot_escape(tmp_path):
    """``<root>/../outside/settings.json`` passes a prefix test but is foreign."""
    root = _project(tmp_path)
    script, _settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "settings.json"
    target.write_text(_guards_removed_settings(), encoding="utf-8")

    payload = _guard_payload(target, root)
    payload["file_path"] = str(root) + "/../outside/settings.json"

    result = _run_guard(script, payload, root)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(os.name == "nt", reason="symlink semantics differ on Windows")
def test_config_change_ignores_a_symlinked_directory_escape(tmp_path):
    root = _project(tmp_path)
    script, _settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "settings.json").write_text(
        _guards_removed_settings(), encoding="utf-8"
    )
    os.symlink(outside, root / "escape")

    payload = _guard_payload(outside / "settings.json", root)
    payload["file_path"] = str(root / "escape" / "settings.json")

    result = _run_guard(script, payload, root)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(os.name == "nt", reason="symlink semantics differ on Windows")
def test_config_change_never_reads_a_symlinked_settings_file(tmp_path):
    """A settings file that is itself a link is not read (O_NOFOLLOW)."""
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    outside = tmp_path / "outside.json"
    outside.write_text(_guards_removed_settings(), encoding="utf-8")
    os.symlink(outside, settings_path)

    result = _run_guard(script, _guard_payload(settings_path, root), root)

    assert result.returncode == 0, result.stderr
    assert outside.read_text(encoding="utf-8") == _guards_removed_settings()


def test_config_change_still_blocks_a_contained_path_with_dot_segments(tmp_path):
    """Normalization must not weaken the guard for real project paths."""
    root = _project(tmp_path)
    script, settings_path = _deploy_guard(
        root, "config-change-guard.sh\nrepo-containment.sh\n"
    )
    settings_path.write_text(_guards_removed_settings(), encoding="utf-8")

    payload = _guard_payload(settings_path, root)
    payload["file_path"] = str(root) + "/.claude/./settings.json"

    result = _run_guard(script, payload, root)
    assert result.returncode == 2
    assert "config-change-guard" in result.stderr
