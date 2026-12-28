"""Regression: provider-isolation empty value is unset, never persisted as '' (#1715)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ADMIN_SERVER_PATH = _REPO_ROOT / "scripts" / "admin-server.py"


def _load_admin_server():
    spec = importlib.util.spec_from_file_location("admin_server", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _ensure_project_schema(root: Path) -> None:
    dst = root / "config" / "project-config.schema.json"
    if dst.exists():
        return
    src = _REPO_ROOT / "config" / "project-config.schema.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())


def _make_handler(root: Path):
    (root / ".meta-config").mkdir(exist_ok=True)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    _ensure_project_schema(root)
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(root, mode="project_admin")
    return handler


def _write_section(handler, data):
    captured = {}
    handler._read_body = lambda: {"section": "provider-isolation", "data": data}
    handler._send_json = lambda result: captured.update(result=result)
    handler._write_project_section()
    return captured


def test_empty_string_unsets_provider_isolation(tmp_path):
    for initial in ({"provider-isolation": "disabled"}, {"provider-isolation": ""}, {}):
        root = tmp_path / f"case-{len(list(tmp_path.iterdir()))}"
        root.mkdir()
        handler = _make_handler(root)
        if initial:
            handler.config_manager.write("project", dict(initial))
        _write_section(handler, "")
        persisted = handler.config_manager.read("project")
        assert "provider-isolation" not in persisted
        assert "" not in persisted.values()


def test_none_unsets_provider_isolation(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    handler = _make_handler(root)
    handler.config_manager.write("project", {"provider-isolation": "disabled"})
    _write_section(handler, None)
    persisted = handler.config_manager.read("project")
    assert "provider-isolation" not in persisted


def test_disabled_persists_provider_isolation(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    handler = _make_handler(root)
    _write_section(handler, "disabled")
    persisted = handler.config_manager.read("project")
    assert persisted.get("provider-isolation") == "disabled"


def test_invalid_value_rejected_and_state_unchanged(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    handler = _make_handler(root)
    handler.config_manager.write("project", {"provider-isolation": "disabled"})
    handler._read_body = lambda: {"section": "provider-isolation", "data": "enabled"}
    handler._send_json = lambda result: None
    with pytest.raises(ValueError):
        handler._write_project_section()
    persisted = handler.config_manager.read("project")
    assert persisted.get("provider-isolation") == "disabled"
