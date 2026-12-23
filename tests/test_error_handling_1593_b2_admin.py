"""Error-handling cluster #1593, batch 2, WP-A: ``scripts/admin-server.py``.

One regression test per finding of the WP-A assignment (red-first against the
pre-fix code):

1. ``SyncExecutor.status`` / ``_has_pending_tasks`` crash on undecodable
   UTF-8 status or pending-tasks files.
2. ``ModelsService._provider_model_tiers`` raises on unreadable / malformed
   ``ai-providers.yaml``.
3. ``_write_submodule_protection`` deletes override files before the config
   write and accepts mistyped fields.
4. ``VizManager._start`` propagates ``OSError`` from ``subprocess.Popen``.
5. ``_load_viz_config`` does not catch the ``SystemExit`` raised by
   ``lib.config.load_config``.
6. ``_load_admin_ui_config`` silently discards admin-ui config on a parse
   error (no log/message).
7. Every ``__allow_lossy__`` consumer uses ``bool(...)`` so a string
   ``"false"`` opts into a lossy save.
8. ``_handle_deactivate_providers`` / ``_handle_activate_providers`` call
   ``body.get`` on a non-dict JSON body before the try block (500 instead of
   400).
9. ``ConfigWatcher.subscribe`` creates an unbounded queue (``queue.Full`` is
   dead code).
"""

from __future__ import annotations

import importlib.util
import json
import logging
import sys
from pathlib import Path
from typing import Any

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ADMIN_SERVER_PATH = _PROJECT_ROOT / "scripts" / "admin-server.py"
if str(_PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))


def _load_admin_server():
    """Load ``admin-server.py`` under a dedicated module name for this file."""
    spec = importlib.util.spec_from_file_location(
        "admin_server_wp_a_1593", _ADMIN_SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_wp_a_1593"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _bare_handler(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    body: Any,
    *,
    mode: str = "project_admin",
):
    """Build a bare handler wired to ``root`` with stubbed body/JSON output."""
    root.mkdir(parents=True, exist_ok=True)
    schema_dst = root / "config" / "project-config.schema.json"
    if not schema_dst.exists():
        schema_dst.parent.mkdir(parents=True, exist_ok=True)
        schema_dst.write_bytes(
            (Path(__file__).resolve().parent.parent
             / "config" / "project-config.schema.json").read_bytes()
        )
    cls = admin_server.AdminRequestHandler
    handler = cls.__new__(cls)
    monkeypatch.setattr(cls, "root", root, raising=False)
    monkeypatch.setattr(
        cls, "config_manager", admin_server.ConfigManager(root, mode=mode),
        raising=False,
    )
    handler._read_body = lambda: body  # type: ignore[method-assign]
    replies: list[tuple[Any, int]] = []
    handler._send_json = (  # type: ignore[method-assign]
        lambda payload, status=200: replies.append((payload, status))
    )
    return handler, replies


# --------------------------------------------------------------------------- #
# 1 — SyncExecutor.status: undecodable status / pending-tasks files            #
# --------------------------------------------------------------------------- #


def test_status_ignores_undecodable_status_and_pending_files(tmp_path: Path) -> None:
    viz_dir = tmp_path / ".meta-viz"
    viz_dir.mkdir()
    (viz_dir / "sync-status.json").write_bytes(b"\xff\xfe not utf-8")
    pending = tmp_path / ".claude" / "pending-tasks.md"
    pending.parent.mkdir(parents=True)
    pending.write_bytes(b"\xff\xfe - [ ] broken")

    status = admin_server.SyncExecutor(tmp_path).status()

    assert status["last_run_timestamp"] is None
    assert status["last_run_exit_code"] is None
    assert status["last_run_summary"] is None
    assert status["pending_tasks_present"] is False


# --------------------------------------------------------------------------- #
# 2 — ModelsService._provider_model_tiers: unreadable / malformed YAML         #
# --------------------------------------------------------------------------- #


def test_provider_model_tiers_degrades_on_unreadable_yaml(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    provider_path = config_dir / "ai-providers.yaml"

    handler, _ = _bare_handler(monkeypatch, tmp_path, None, mode="super_admin")
    service = handler._models_service()

    provider_path.write_text("providers: [unclosed\n", encoding="utf-8")
    assert service._provider_model_tiers("Claude") == {}

    # A non-mapping YAML document must also degrade to {} instead of raising.
    provider_path.write_text("- just\n- a list\n", encoding="utf-8")
    assert service._provider_model_tiers("Claude") == {}

    # Legitimate path stays intact.
    provider_path.write_text(
        "providers:\n"
        "  Claude:\n"
        "    model-tiers:\n"
        "      senior: opus\n",
        encoding="utf-8",
    )
    assert service._provider_model_tiers("Claude") == {"senior": "opus"}


# --------------------------------------------------------------------------- #
# 3 — _write_submodule_protection: validate first, write before unlink         #
# --------------------------------------------------------------------------- #


_OVERRIDE_RELPATHS = (
    Path(".claude") / "rules" / "submodule-protection.md",
    Path("rules") / "3-project" / "submodule-protection.md",
    Path(".meta-config") / "submodule-protection.md",
)


def _seed_override_files(root: Path) -> list[Path]:
    paths = []
    for rel in _OVERRIDE_RELPATHS:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("project override", encoding="utf-8")
        paths.append(path)
    return paths


def test_restore_preserves_override_files_when_config_write_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "proj"
    paths = _seed_override_files(root)
    handler, _ = _bare_handler(
        monkeypatch, root, {"restore_default": True}, mode="project_admin"
    )

    def failing_write(*args: Any, **kwargs: Any) -> dict:
        raise OSError("disk full")

    monkeypatch.setattr(
        admin_server.AdminRequestHandler.config_manager, "write", failing_write
    )

    with pytest.raises(OSError):
        handler._write_submodule_protection()

    assert all(path.exists() for path in paths), (
        "override files were deleted before the config write failed"
    )


def test_restore_rejects_mistyped_fields_before_mutation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "proj"
    paths = _seed_override_files(root)

    handler, replies = _bare_handler(
        monkeypatch,
        root,
        {"restore_default": "false", "enabled": True, "override_text": "x"},
        mode="project_admin",
    )
    with pytest.raises(ValueError):
        handler._write_submodule_protection()
    assert all(path.exists() for path in paths)
    assert replies == []

    handler2, replies2 = _bare_handler(
        monkeypatch,
        root,
        {"enabled": True, "override_text": 123},
        mode="project_admin",
    )
    with pytest.raises(ValueError):
        handler2._write_submodule_protection()
    assert all(path.exists() for path in paths)
    assert replies2 == []


def test_restore_success_still_removes_override_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "proj"
    paths = _seed_override_files(root)
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / ".meta-config" / "project.yaml").write_text(
        "submodule-protection: old override\n", encoding="utf-8"
    )

    handler, replies = _bare_handler(
        monkeypatch, root, {"restore_default": True}, mode="project_admin"
    )
    handler._write_submodule_protection()

    assert replies[-1] == ({"status": "restored"}, 200)
    assert not any(path.exists() for path in paths)
    saved = admin_server.AdminRequestHandler.config_manager.read("project")
    assert "submodule-protection" not in saved


# --------------------------------------------------------------------------- #
# 4 — VizManager._start: OSError from Popen                                     #
# --------------------------------------------------------------------------- #


def test_viz_manager_start_popen_oserror_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: None)

    def failing_popen(*args: Any, **kwargs: Any) -> Any:
        raise OSError("exec format error")

    monkeypatch.setattr(admin_server.subprocess, "Popen", failing_popen)
    pid_file = tmp_path / ".meta-viz" / "viz.pid"

    ok = admin_server.VizManager(tmp_path)._start(
        ["x"], pid_file, tmp_path / ".meta-viz" / "viz.log", "Viz"
    )

    assert ok is False
    assert not pid_file.exists()
    out = capsys.readouterr().out
    assert "Viz not started:" in out
    assert "exec format error" in out


# --------------------------------------------------------------------------- #
# 5 — _load_viz_config: SystemExit from lib.config.load_config                  #
# --------------------------------------------------------------------------- #


def test_load_viz_config_catches_system_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "viz: {}\n", encoding="utf-8"
    )
    import lib.config as lib_config

    def abort(path: Any) -> dict:
        raise SystemExit(1)

    monkeypatch.setattr(lib_config, "load_config", abort)

    assert admin_server._load_viz_config(tmp_path) == admin_server._viz_defaults()


# --------------------------------------------------------------------------- #
# 6 — _load_admin_ui_config: parse error must not be silently swallowed         #
# --------------------------------------------------------------------------- #


def test_load_admin_ui_config_logs_warning_on_parse_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "project.yaml").write_text("admin-ui:\n  token: x\n", encoding="utf-8")
    import lib.config as lib_config

    def fail(path: Any) -> dict:
        raise ValueError("malformed project.yaml")

    monkeypatch.setattr(lib_config, "load_config", fail)

    with caplog.at_level(logging.WARNING, logger=admin_server.logger.name):
        result = admin_server._load_admin_ui_config(tmp_path)

    assert result["bind_host"] == admin_server.DEFAULT_HOST
    assert result["token"] is None
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == admin_server.logger.name
    ]
    assert any(
        "admin-ui" in message.lower() and "falling back" in message.lower()
        for message in messages
    ), messages


# --------------------------------------------------------------------------- #
# 7 — __allow_lossy__ must be a strict boolean (not bool("false"))              #
# --------------------------------------------------------------------------- #


def test_lossy_opt_in_requires_boolean_true(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from lib.yaml_roundtrip import ALLOW_LOSSY_KEY
    import lib.yaml_roundtrip as yaml_roundtrip

    recorded: list[tuple[str, bool]] = []

    def fake_write(self: Any, key: str, data: Any, *, allow_lossy: bool = False,
                   roundtrip_guard: bool = False) -> dict:
        recorded.append((f"write:{key}", allow_lossy))
        return {"ok": True}

    def fake_guard(original_text: str, new_text: str, *, context: str = "",
                   allow_lossy: bool = False) -> None:
        recorded.append(("guard", allow_lossy))
        return None

    monkeypatch.setattr(admin_server.ConfigManager, "write", fake_write)
    monkeypatch.setattr(
        yaml_roundtrip, "assert_roundtrip_preserved", fake_guard
    )

    root = tmp_path / "proj"
    config_dir = root / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "ai-providers.yaml").write_text(
        "providers: {}\n", encoding="utf-8"
    )
    (config_dir / "tier-presets.yaml").write_text(
        "Normal:\n  tiers:\n    junior: haiku\n", encoding="utf-8"
    )

    # PUT /api/config/ai-providers
    handler, _ = _bare_handler(
        monkeypatch, root,
        {"providers": {}, ALLOW_LOSSY_KEY: "false"},
        mode="super_admin",
    )
    handler._route_put_config("ai-providers")

    # PUT /api/config/project
    handler, _ = _bare_handler(
        monkeypatch, root,
        {"dod-preset": "rapid-prototyping", ALLOW_LOSSY_KEY: "false"},
        mode="super_admin",
    )
    handler._route_put_config("project")

    # PUT /api/config/project/section
    handler, _ = _bare_handler(
        monkeypatch, root,
        {
            "section": "dod-preset",
            "data": "rapid-prototyping",
            ALLOW_LOSSY_KEY: "false",
        },
        mode="super_admin",
    )
    handler._write_project_section()

    # POST /api/ai-providers/update
    handler, replies = _bare_handler(
        monkeypatch, root, None, mode="super_admin"
    )
    raw = json.dumps(
        {"providers": {}, ALLOW_LOSSY_KEY: "false"}
    ).encode("utf-8")
    handler._read_raw_body = lambda: raw  # type: ignore[method-assign]
    handler._handle_post_ai_providers_update()
    assert replies[-1][1] == 200

    # POST /api/tier-presets/update
    handler, replies = _bare_handler(
        monkeypatch, root, None, mode="super_admin"
    )
    raw = json.dumps(
        {"Normal": {"tiers": {"junior": "haiku"}}, ALLOW_LOSSY_KEY: "false"}
    ).encode("utf-8")
    handler._read_raw_body = lambda: raw  # type: ignore[method-assign]
    handler._handle_post_tier_presets_update()
    assert replies[-1][1] == 200

    assert len(recorded) == 5, recorded
    assert sum(1 for name, _ in recorded if name.startswith("write:")) == 3
    assert sum(1 for name, _ in recorded if name == "guard") == 2
    assert all(flag is False for _, flag in recorded), recorded


# --------------------------------------------------------------------------- #
# 8 — provider (de)activation handlers: non-dict body -> ValueError (400)      #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "method_name",
    ["_handle_deactivate_providers", "_handle_activate_providers"],
)
def test_provider_toggle_rejects_non_object_body_with_value_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method_name: str
) -> None:
    handler, replies = _bare_handler(monkeypatch, tmp_path, ["Claude"])
    with pytest.raises(ValueError):
        getattr(handler, method_name)()
    assert replies == []


# --------------------------------------------------------------------------- #
# 9 — ConfigWatcher: bounded SSE subscriber queue + overflow handling          #
# --------------------------------------------------------------------------- #


def test_config_watcher_subscribe_queue_is_bounded_and_drops_oldest(
    tmp_path: Path,
) -> None:
    watcher = admin_server.ConfigWatcher(tmp_path)
    event_queue = watcher.subscribe()
    assert event_queue.maxsize > 0, "SSE subscriber queue must be bounded"

    for index in range(event_queue.maxsize):
        event_queue.put_nowait({"filler": index})

    watcher._emit("config-modified", tmp_path / ".meta-config" / "project.yaml")

    assert event_queue.qsize() == event_queue.maxsize
    items = [event_queue.get_nowait() for _ in range(event_queue.qsize())]
    assert items[-1]["event"] == "config_change"
    assert items[-1]["payload"]["type"] == "config-modified"
    assert items[0] != {"filler": 0}, "oldest queued event should be dropped"
