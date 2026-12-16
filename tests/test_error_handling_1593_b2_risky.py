"""Red-first regression tests for the #1593 error-handling batch 2 (WP-E).

Covers the riskier findings: path containment (lifecycle pending file),
cross-process audit rotation locking, hook fail-open hardening and the
``default_agent`` rollback provenance pin.

Every test except the already-fixed rollback pin fails on the pre-fix code
and passes after the fix; legitimate paths stay unchanged.

Run: python -m pytest tests/test_error_handling_1593_b2_risky.py -q
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
_HOOK_LIB_DIR = _REPO_ROOT / "hooks" / "1-generic" / "lib"
_LIFECYCLE_SCRIPT = _SCRIPTS_DIR / "lifecycle_check.py"

if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
if str(_HOOK_LIB_DIR) not in sys.path:
    sys.path.insert(0, str(_HOOK_LIB_DIR))

from lib import fleet_protocol, isolation  # noqa: E402
from lib.log import SyncLog  # noqa: E402


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _call(module, argv, stdin: str = ""):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        rc = module.main(argv, stdin)
    return rc, stdout.getvalue(), stderr.getvalue()


# ---------------------------------------------------------------------------
# 1. isolation.py: default_agent rollback preserves an identical user value
# ---------------------------------------------------------------------------


def test_default_agent_rollback_preserves_identical_user_value():
    """AC-08 pin: a pre-existing equal value is recorded as ``prior`` and
    survives the rollback instead of being deleted."""
    existing = {"default_agent": "orchestrator"}
    log = SyncLog()

    state = isolation._merge_default_agent(
        existing, "orchestrator", {}, False, log
    )
    assert existing["default_agent"] == "orchestrator"
    assert state == {"value": "orchestrator", "prior": "orchestrator"}

    isolation._merge_default_agent(existing, None, state, False, log)
    assert existing["default_agent"] == "orchestrator"


# ---------------------------------------------------------------------------
# 2. lifecycle_check.py: config load error must not exit 0
# ---------------------------------------------------------------------------


def test_lifecycle_config_load_error_exits_nonzero(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "agent-meta.config.json").write_text("{broken json", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(_LIFECYCLE_SCRIPT),
            "on-config-change",
            "--project-root",
            str(root),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1, (result.returncode, result.stderr)
    assert "could not load config" in result.stderr
    assert "Traceback" not in result.stderr


# ---------------------------------------------------------------------------
# 3. lifecycle_check.py: pending_file must stay inside the project root
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_name", ["relative", "absolute"])
def test_write_pending_tasks_rejects_path_outside_root(tmp_path, bad_name):
    module = _load_module(_LIFECYCLE_SCRIPT)
    root = tmp_path / "project"
    root.mkdir()
    if bad_name == "relative":
        target = root / ".." / "escape.md"
        pending_file = "../escape.md"
    else:
        target = tmp_path / "abs-escape.md"
        pending_file = str(target)

    with pytest.raises(ValueError):
        module.write_pending_tasks(
            root, "on-release", [{"agent": "release", "task": "x"}], pending_file
        )
    assert not target.exists()


def test_write_pending_tasks_still_writes_inside_root(tmp_path):
    module = _load_module(_LIFECYCLE_SCRIPT)
    root = tmp_path / "project"
    root.mkdir()

    module.write_pending_tasks(
        root,
        "on-release",
        [{"agent": "release", "task": "ok"}],
        ".claude/pending-tasks.md",
    )

    text = (root / ".claude" / "pending-tasks.md").read_text(encoding="utf-8")
    assert "- [ ] **[release]** ok" in text


# ---------------------------------------------------------------------------
# 4. fleet_protocol.py: audit rotation must not lose concurrent appends
# ---------------------------------------------------------------------------


def _seed_audit_log(path: Path, count: int = 2000) -> None:
    path.write_text(
        "".join(json.dumps({"n": index}) + "\n" for index in range(count)),
        encoding="utf-8",
    )


def test_audit_rotation_keeps_concurrent_append(tmp_path, monkeypatch):
    path = tmp_path / "audit.log"
    _seed_audit_log(path)
    main_audit = fleet_protocol.AuditLog(path, "server")
    other_audit = fleet_protocol.AuditLog(path, "server")

    at_replace = threading.Event()
    release = threading.Event()
    b_done = threading.Event()
    real_replace = os.replace
    first_seen = {"done": False}
    flag_lock = threading.Lock()

    def intercepting_replace(src, dst, **kwargs):
        if Path(dst) == path:
            with flag_lock:
                first = not first_seen["done"]
                first_seen["done"] = True
            if first:
                at_replace.set()
                release.wait(timeout=5.0)
        return real_replace(src, dst, **kwargs)

    monkeypatch.setattr(fleet_protocol.os, "replace", intercepting_replace)

    a_done = threading.Event()

    def writer_a():
        main_audit.append("trigger", outcome="ok", detail="trigger")
        a_done.set()

    def writer_b():
        at_replace.wait(timeout=5.0)
        other_audit.append("other_marker", outcome="ok", detail="must-survive")
        b_done.set()

    thread_a = threading.Thread(target=writer_a)
    thread_a.start()
    assert at_replace.wait(timeout=5.0), "rotation never reached the replace step"

    thread_b = threading.Thread(target=writer_b)
    thread_b.start()
    # Pre-fix: B appends and rotates while A is paused before its replace;
    # A then overwrites B's line.  Post-fix: B blocks on the file lock.
    b_done.wait(timeout=0.4)
    release.set()
    thread_a.join(timeout=5.0)
    thread_b.join(timeout=5.0)
    assert a_done.is_set()
    assert b_done.is_set()

    events = [
        json.loads(line).get("event")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    assert "other_marker" in events


# ---------------------------------------------------------------------------
# 5. hook_guard_artifact.py: non-dict JSON fails open instead of traceback
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("payload", ["[]", '"text"', "42", "null"])
def test_artifact_guard_non_dict_json_fails_open(tmp_path, payload):
    module = _load_module(_HOOK_LIB_DIR / "hook_guard_artifact.py")
    data = tmp_path / "artifact-locations.resolved.json"
    data.write_text(payload, encoding="utf-8")

    rc, stdout, stderr = _call(
        module, [str(data), "docs/x.md", str(tmp_path), ".gitkeep"]
    )

    assert rc == 0
    assert stdout.startswith("FAIL:artifact-path-guard: WARN:")
    assert "fail-open" in stdout
    assert stderr == ""


# ---------------------------------------------------------------------------
# 6. hook_guard_policy.py: ask-enabled read errors are visible on stderr
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", ["missing", "malformed"])
def test_policy_ask_enabled_read_error_warns_on_stderr(tmp_path, case):
    module = _load_module(_HOOK_LIB_DIR / "hook_guard_policy.py")
    config = tmp_path / "project.yaml"
    if case == "malformed":
        config.write_text("orchestrator: [unterminated\n", encoding="utf-8")

    rc, stdout, stderr = _call(module, ["ask-enabled", str(config)])

    assert rc == 0
    assert stdout == "0\n"
    assert "warning" in stderr.lower()
    assert "destructive-ask" in stderr
