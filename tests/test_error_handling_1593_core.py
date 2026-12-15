"""Issue #1593 — WP-E: riskier / behaviour-changing error-handling findings.

One red→green test per finding (1–19) for the core modules:
path containment, locks, deletion logic and caches.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import stat
import sys
import threading
import time
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
for _path in (str(_REPO_ROOT), str(_SCRIPTS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib.log import SyncLog  # noqa: E402


def _load_run_cascade():
    spec = importlib.util.spec_from_file_location(
        "run_cascade_1593", _REPO_ROOT / "scripts" / "run-cascade.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# 1 — rules.py:2373 speech-mode path traversal
# ---------------------------------------------------------------------------

def test_01_speech_mode_path_traversal_rejected(tmp_path):
    from lib import rules

    agent_meta = tmp_path / "agent-meta"
    (agent_meta / "speech").mkdir(parents=True)
    (agent_meta / "evil.md").write_text("# evil\n", encoding="utf-8")
    (agent_meta / "speech" / "short.md").write_text("# short\n", encoding="utf-8")

    log = SyncLog()
    assert rules.load_speech_rule_text(agent_meta, {"speech-mode": "../evil"}, log) is None
    assert log.warnings

    # Legitimate mode still works.
    assert rules.load_speech_rule_text(
        agent_meta, {"speech-mode": "short"}, SyncLog()
    ) == "# short\n"

    project = tmp_path / "project"
    project.mkdir()
    sync_log = SyncLog()
    rules.sync_speech_mode(
        agent_meta, project, {"speech-mode": "../evil"}, sync_log, dry_run=False
    )
    assert not (project / ".claude" / "rules" / "speech-mode.md").exists()


# ---------------------------------------------------------------------------
# 2 — rules.py:2435 managed index write atomic + fail-soft
# ---------------------------------------------------------------------------

def test_02_speech_managed_index_write_atomic_fail_soft(tmp_path, monkeypatch):
    from lib import rules

    agent_meta = tmp_path / "agent-meta"
    (agent_meta / "speech").mkdir(parents=True)
    (agent_meta / "speech" / "short.md").write_text("# short\n", encoding="utf-8")
    project = tmp_path / "project"
    rules_dir = project / ".claude" / "rules"
    rules_dir.mkdir(parents=True)

    calls = []

    def boom(path, content, *args, **kwargs):
        calls.append(Path(path))
        raise OSError("disk full")

    monkeypatch.setattr(rules, "write_atomic", boom)

    log = SyncLog()
    rules.sync_speech_mode(
        agent_meta, project, {"speech-mode": "short"}, log, dry_run=False
    )
    assert any("managed index" in w or "sync" in w for w in log.warnings)
    assert calls and calls[0].name == ".agent-meta-managed"

    # Removal branch ("full") must also be fail-soft.
    (rules_dir / "speech-mode.md").write_text("# old\n", encoding="utf-8")
    (rules_dir / ".agent-meta-managed").write_text("speech-mode.md\n", encoding="utf-8")
    calls.clear()
    log_full = SyncLog()
    rules.sync_speech_mode(
        agent_meta, project, {"speech-mode": "full"}, log_full, dry_run=False
    )
    assert calls and calls[0].name == ".agent-meta-managed"


# ---------------------------------------------------------------------------
# 3 — viz.py:773 session_id unchecked in filename
# ---------------------------------------------------------------------------

def test_03_viz_event_log_session_id_contained(tmp_path):
    from lib.viz import append_event, get_event_log_path, get_viz_dir

    path = get_event_log_path(tmp_path, "../../escape")
    assert path.parent == get_viz_dir(tmp_path)
    assert path.name.startswith("events-")
    assert path.name.endswith(".jsonl")
    assert "/" not in path.name and "\\" not in path.name
    assert ".." not in path.name

    assert append_event(
        tmp_path, {"event": "probe"}, session_id="../../escape"
    ) is True
    assert list(get_viz_dir(tmp_path).glob("events-*.jsonl"))
    assert not (tmp_path / "escape.jsonl").exists()


# ---------------------------------------------------------------------------
# 4 — viz.py:918 lock-free append vs. rotation
# ---------------------------------------------------------------------------

def test_04_viz_lockfree_append_survives_concurrent_rotation(tmp_path, monkeypatch):
    from lib import viz

    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_text("old\n", encoding="utf-8")
    lock = viz_dir / "events.lock"
    lock.write_text("held", encoding="utf-8")
    monkeypatch.setattr(viz.time, "sleep", lambda _seconds: None)

    real_write = viz.os.write
    rotated = {"done": False}

    def rotating_write(fd, data):
        written = real_write(fd, data)
        if not rotated["done"]:
            rotated["done"] = True
            archive = viz_dir / "archive" / "events.jsonl.rot"
            archive.parent.mkdir(parents=True, exist_ok=True)
            viz.os.replace(legacy, archive)
        return written

    monkeypatch.setattr(viz.os, "write", rotating_write)

    assert viz.append_event(tmp_path, {"event": "probe", "agent": "a"}) is True
    assert legacy.exists()
    events = [
        json.loads(line)
        for line in legacy.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert any(ev.get("event") == "probe" for ev in events)


def test_04b_viz_cleanup_rotates_only_under_lock(tmp_path, monkeypatch):
    from lib import viz

    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    legacy = viz_dir / "events.jsonl"
    legacy.write_bytes(b"x" * 100)
    lock = viz_dir / "events.lock"
    lock.write_text("held", encoding="utf-8")
    monkeypatch.setattr(viz, "LEGACY_MAX_BYTES", 10)
    monkeypatch.setattr(viz.time, "sleep", lambda _seconds: None)

    viz.cleanup_old_sessions(tmp_path)

    assert legacy.exists()
    assert not (viz_dir / "archive").exists()


# ---------------------------------------------------------------------------
# 5 — run-cascade.py:413 negative --max-age deletes all sessions
# ---------------------------------------------------------------------------

def test_05_run_cascade_negative_max_age_keeps_sessions(tmp_path, monkeypatch):
    mod = _load_run_cascade()
    monkeypatch.chdir(tmp_path)
    root = tmp_path / ".se-cascade"
    session = root / "old-session"
    session.mkdir(parents=True)
    old = time.time() - 30 * 86400
    os.utime(session, (old, old))

    mod._clean_old_sessions(-1)
    assert session.exists()

    try:
        rc = mod.main(["--clean-old", "--max-age", "-1"])
    except SystemExit as exc:
        rc = exc.code
    assert rc not in (0, None)
    assert session.exists()


# ---------------------------------------------------------------------------
# 6 — run-cascade.py:322 session id unchecked in path
# ---------------------------------------------------------------------------

def test_06_run_cascade_session_id_traversal_rejected(tmp_path, monkeypatch):
    mod = _load_run_cascade()
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".se-cascade").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "session.json").write_text(
        json.dumps({"session_id": "outside", "initial_input": "x"}),
        encoding="utf-8",
    )

    with pytest.raises(SystemExit):
        mod._session_status("../outside")
    with pytest.raises(SystemExit):
        mod._resume_session("../outside")
    assert not (outside / "prompts").exists()


# ---------------------------------------------------------------------------
# 7 — checkpoint.py:517 session JSON RMW without lock
# ---------------------------------------------------------------------------

def test_07_checkpoint_save_concurrent_no_lost_update(tmp_path, monkeypatch):
    from lib import checkpoint as checkpoint_mod
    from lib.checkpoint import Checkpoint, CheckpointStore

    real_load = checkpoint_mod.load_json_document

    def slow_load(path, default=None):
        value = real_load(path, default=default)
        time.sleep(0.25)
        return value

    monkeypatch.setattr(checkpoint_mod, "load_json_document", slow_load)
    store = CheckpointStore(project_root=tmp_path)
    errors = []

    def worker(task_id):
        try:
            store.save_checkpoint(
                "sess",
                Checkpoint(
                    task_id=task_id,
                    agent="developer",
                    task_description=f"task {task_id}",
                    status="completed",
                ),
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("t1",))
    t2 = threading.Thread(target=worker, args=("t2",))
    t1.start()
    time.sleep(0.03)
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert not errors
    data = store.load_session("sess")
    assert data is not None
    task_ids = {cp["task_id"] for cp in data.get("checkpoints", [])}
    assert task_ids == {"t1", "t2"}


# ---------------------------------------------------------------------------
# 8 — checkpoint.py:591 non-dict session JSON breaks fail-soft
# ---------------------------------------------------------------------------

def test_08_checkpoint_non_dict_session_fail_soft(tmp_path):
    from lib.checkpoint import CheckpointStore

    store = CheckpointStore(project_root=tmp_path)
    store.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    (store.checkpoint_dir / "sess.json").write_text(
        '[1, 2, 3]', encoding="utf-8"
    )

    assert store.get_last_checkpoint("sess") is None
    assert store.get_completed_steps("sess") == []
    assert store.get_checkpoint_for_task("sess", "plan#task") is None
    assert store.find_sessions_for_plan("plan") == []
    assert store.cleanup_old_sessions() == 0


# ---------------------------------------------------------------------------
# 9 — progress.py:288 safe_scope_id truncation collision
# ---------------------------------------------------------------------------

def test_09_progress_safe_scope_id_hash_suffix(tmp_path):
    from lib import progress

    base = "x" * 100
    a = progress.safe_scope_id(base + "a")
    b = progress.safe_scope_id(base + "b")

    assert len(a) <= progress.MAX_SCOPE_ID_CHARS
    assert len(b) <= progress.MAX_SCOPE_ID_CHARS
    assert a != b
    assert progress.safe_scope_id("short-id") == "short-id"


# ---------------------------------------------------------------------------
# 10 — progress.py:484 stale lock expiry without ownership token
# ---------------------------------------------------------------------------

def test_10_progress_lock_ownership_token(tmp_path):
    from lib import progress

    lock = tmp_path / "runs" / "s1.json.lock"
    lock.parent.mkdir(parents=True)

    token = progress._acquire_lock(lock)
    assert isinstance(token, str) and token

    # Another owner replaced the lock after stale expiry; our release must
    # not unlink someone else's lock.
    lock.write_text("other-owner", encoding="utf-8")
    progress._release_lock(lock, token)
    assert lock.exists()
    assert lock.read_text(encoding="utf-8") == "other-owner"

    lock.unlink()
    token2 = progress._acquire_lock(lock)
    assert isinstance(token2, str) and token2
    progress._release_lock(lock, token2)
    assert not lock.exists()


# ---------------------------------------------------------------------------
# 11 — plugin_export.py:126 unreadable managed index aborts sync
# ---------------------------------------------------------------------------

def test_11_plugin_export_unreadable_index_fail_soft(tmp_path):
    from lib.log import SyncLog
    from lib.plugin_export import (
        CAPABILITY_PLUGIN_EXPORT,
        MANAGED_INDEX_NAME,
        plugin_name,
        sync_plugin_export,
    )

    config = {"project": {"name": "Demo Project"}, "variables": {}}
    caps = {CAPABILITY_PLUGIN_EXPORT: True}
    pc = {"plugin_dir": ".agents/plugins"}

    sync_plugin_export(
        tmp_path, config, pc, caps, SyncLog(), dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )
    plugin_dir = tmp_path / ".agents" / "plugins" / plugin_name(config)
    (plugin_dir / MANAGED_INDEX_NAME).write_bytes(b"\xff\xfe\n")

    log = SyncLog()
    sync_plugin_export(
        tmp_path, config, pc, caps, log, dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )
    assert any("managed index" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# 12 — plugin_export.py:171 prune removes pre-existing project-owned dirs
# ---------------------------------------------------------------------------

def test_12_plugin_export_prune_only_removed_chain(tmp_path):
    from lib.plugin_export import _prune_empty_parents

    plugin = tmp_path / "plugin"
    project_empty = plugin / "keep-empty"
    project_empty.mkdir(parents=True)

    pruned = _prune_empty_parents(
        project_empty, tmp_path, dry_run=False, planned_removals=frozenset()
    )
    assert pruned == []
    assert project_empty.is_dir()


# ---------------------------------------------------------------------------
# 13 — platform.py:81 missing defaults file drops project overrides
# ---------------------------------------------------------------------------

def test_13_platform_overrides_survive_missing_defaults(tmp_path):
    from lib.platform import load_platform_config

    agent_meta = tmp_path / "agent-meta"
    (agent_meta / "platform-configs").mkdir(parents=True)
    project = tmp_path / "project"
    (project / ".claude").mkdir(parents=True)
    (project / ".claude" / "platform-config.yaml").write_text(
        "platform:\n  hacs:\n    integration_repo_url: https://example.invalid/repo\n",
        encoding="utf-8",
    )

    log = SyncLog()
    flat = load_platform_config(agent_meta, project, ["hacs"], log)

    assert flat["platform.hacs.integration_repo_url"] == "https://example.invalid/repo"
    assert log.errors == []


# ---------------------------------------------------------------------------
# 14 — platform.py:218 YAML error in cached defaults path is silent
# ---------------------------------------------------------------------------

def test_14_platform_cached_invalid_yaml_warns(tmp_path):
    from lib.platform import resolve_platform_defaults

    config_dir = tmp_path / "platform-configs"
    config_dir.mkdir()
    (config_dir / "broken.defaults.yaml").write_text(
        "variables: [unclosed\n", encoding="utf-8"
    )
    log = SyncLog()
    result = resolve_platform_defaults(["broken"], config_dir, log)

    assert result == {"dod-preset": None, "conventions-preset": None, "variables": {}}
    assert log.warnings
    assert any("broken" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# 15 — skills.py:34 chmod overwrites file mode in rmtree handler
# ---------------------------------------------------------------------------

def test_15_skills_rmtree_chmod_preserves_mode(tmp_path, monkeypatch):
    from lib import skills

    target = tmp_path / "readonly.txt"
    target.write_text("x", encoding="utf-8")
    target.chmod(0o444)
    observed = []

    def fake_rmtree(path, onerror=None):
        def fake_func(p):
            observed.append(stat.S_IMODE(os.stat(p).st_mode))

        onerror(fake_func, target, None)

    monkeypatch.setattr(shutil, "rmtree", fake_rmtree)
    skills._rmtree_force(tmp_path / "unused")

    assert observed == [0o644]


# ---------------------------------------------------------------------------
# 16 — skills.py:543 entry_file/source_rel unvalidated join
# ---------------------------------------------------------------------------

def test_16_skills_registry_path_traversal_skipped(tmp_path, monkeypatch):
    from lib import skills as skills_mod

    monkeypatch.setattr(skills_mod, "ensure_skill_repo", lambda *a, **k: None)
    monkeypatch.setattr(skills_mod, "get_skill_commit", lambda *a, **k: "abc1234")

    agent_meta = tmp_path / "agent-meta"
    (agent_meta / "config").mkdir(parents=True)
    (agent_meta / "agents" / "0-external").mkdir(parents=True)
    (agent_meta / "agents" / "0-external" / "_skill-wrapper.md").write_text(
        (_REPO_ROOT / "agents" / "0-external" / "_skill-wrapper.md").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )

    cases = [
        ("entry-case", "skills/fake", "../secret.md"),
        ("source-case", "../outside", "SKILL.md"),
    ]
    for name, source, entry in cases:
        case_root = tmp_path / name
        meta = case_root / "agent-meta"
        shutil.copytree(agent_meta, meta)
        (meta / "config" / "skills-registry.yaml").write_text(
            "repos:\n"
            "  fake-repo:\n"
            "    repo: https://example.invalid/fake\n"
            "    local_path: external/fake-repo\n"
            "skills:\n"
            f"  {name}-skill:\n"
            "    approved: true\n"
            "    enabled-by-default: true\n"
            "    repo: fake-repo\n"
            f"    source: {source}\n"
            f"    entry: {entry}\n"
            f"    role: {name}-role\n",
            encoding="utf-8",
        )
        project = case_root / "project"
        repo_dir = project / "external" / "fake-repo"
        (repo_dir / "skills" / "fake").mkdir(parents=True)
        (repo_dir / "secret.md").write_text("SECRET\n", encoding="utf-8")
        outside_dir = project / "external" / "outside"
        outside_dir.mkdir(parents=True)
        (outside_dir / "SKILL.md").write_text("OUTSIDE\n", encoding="utf-8")
        if name == "entry-case":
            (repo_dir / "skills" / "fake" / "SKILL.md").write_text(
                "normal\n", encoding="utf-8"
            )
        else:
            # Make the traversed source path resolvable for the old code.
            (repo_dir / "skills" / "fake" / "SKILL.md").write_text(
                "normal\n", encoding="utf-8"
            )

        provider_config = {
            "Claude": {"agents_dir": ".claude/agents", "skills_dir": ".claude/skills"}
        }
        log = SyncLog()
        skills_mod.sync_external_skills_for_provider(
            meta, project, {}, {}, log, dry_run=False,
            provider="Claude", provider_config=provider_config,
        )
        assert not (project / ".claude" / "skills" / "secret.md").exists()
        assert not (project / ".claude" / "agents" / f"{name}-role.md").exists()
        assert any("unsafe" in w or "skipped" in w or "traversal" in w.lower()
                   for w in log.warnings), log.warnings


# ---------------------------------------------------------------------------
# 17 — standalone.py:95 import-time file read
# ---------------------------------------------------------------------------

def test_17_standalone_status_block_lazy_missing_fail_soft(tmp_path, monkeypatch):
    from lib import standalone

    missing = tmp_path / "missing-status-table.md"
    assert standalone._load_status_table_block(missing) == ""

    monkeypatch.setattr(standalone, "_STATUS_TABLE_SNIPPET", missing)
    variables = standalone._standalone_variables(_REPO_ROOT)
    assert variables["STATUS_TABLE_BLOCK"] == ""


# ---------------------------------------------------------------------------
# 18 — standalone.py:677 stale cleanup deletes foreign *.md
# ---------------------------------------------------------------------------

def _write_role_template(path: Path, name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {name}\ndescription: \"Desc.\"\n---\n\nBody of the role.\n",
        encoding="utf-8",
    )


def test_18_standalone_stale_cleanup_preserves_foreign_md(tmp_path):
    from lib.standalone import write_standalone_files

    root = tmp_path / "agent-meta"
    _write_role_template(root / "agents" / "1-generic" / "developer.md", "developer")
    write_standalone_files(root)
    agents_dir = root / "standalone" / "agents"

    foreign = agents_dir / "my-notes.md"
    foreign.write_text("# My own notes\n\nhand written\n", encoding="utf-8")
    stale = agents_dir / "old-role.md"
    stale.write_text(
        "# Old Role — Standalone Persona\n\n"
        "> Generated from [agent-meta](https://github.com/Popoboxxo/agent-meta) "
        "v0 (role: `old-role`)\n",
        encoding="utf-8",
    )

    result = write_standalone_files(root)

    assert foreign.exists()
    assert foreign.read_text(encoding="utf-8") == "# My own notes\n\nhand written\n"
    assert not stale.exists()
    assert "standalone/agents/old-role.md" in result["removed"]


# ---------------------------------------------------------------------------
# 19 — standalone.py:685 non-atomic writes / missing parent mkdir
# ---------------------------------------------------------------------------

def test_19_standalone_writes_atomic(tmp_path, monkeypatch):
    from lib import standalone

    root = tmp_path / "agent-meta"
    _write_role_template(root / "agents" / "1-generic" / "developer.md", "developer")

    real_write_atomic = standalone.write_atomic
    written = []

    def record(path, content, *args, **kwargs):
        written.append(Path(path))
        return real_write_atomic(path, content, *args, **kwargs)

    monkeypatch.setattr(standalone, "write_atomic", record)

    standalone.write_standalone_files(root)

    names = {path.name for path in written}
    assert "developer.md" in names
    assert "README.md" in names
