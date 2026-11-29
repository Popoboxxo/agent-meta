"""Read-only framework views for issue-label presets and adapters (#1188, T27).

The two YAML files are exposed through the existing ``SUPER_ADMIN_FILES``
whitelist (GET only) and rendered by slim read-only Admin UI views. The adapter
view must show the auth env *name* only — never ``auth.header``, never a token.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HTML = (REPO_ROOT / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
HELP_REF = (REPO_ROOT / "docs" / "api" / "admin-ui-reference.md").read_text(encoding="utf-8")
_ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"
sys.path.insert(0, str(REPO_ROOT / "scripts"))


def _load_admin_server():
    spec = importlib.util.spec_from_file_location("admin_server", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


def _make_handler(root: Path):
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / "config").mkdir(exist_ok=True)
    for name in ("issue-conventions-presets.yaml", "issue-adapters.yaml"):
        shutil.copy(REPO_ROOT / "config" / name, root / "config" / name)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="project_admin")
    return handler


def _get_config(handler, key):
    captured = {}
    handler._send_json = lambda payload, status=200, extra_headers=None: captured.update(
        payload=payload, status=status)
    handler._route_get_config(key)
    return captured["payload"]


def _view_body(name: str) -> str:
    start = HTML.index(f"async function {name}(")
    end = HTML.index("async function ", start + len(f"async function {name}("))
    return HTML[start:end]


# --------------------------------------------------------------------------- #
# Whitelist and read-only serving                                            #
# --------------------------------------------------------------------------- #


def test_framework_files_are_whitelisted():
    assert admin_server.SUPER_ADMIN_FILES["issue-conventions-presets"] == \
        "config/issue-conventions-presets.yaml"
    assert admin_server.SUPER_ADMIN_FILES["issue-adapters"] == \
        "config/issue-adapters.yaml"


def test_preset_file_served_readonly(tmp_path):
    h = _make_handler(tmp_path)
    payload = _get_config(h, "issue-conventions-presets")
    assert isinstance(payload.get("presets"), dict) and payload["presets"]
    assert isinstance(payload.get("platform"), dict)


def test_adapter_file_served_readonly(tmp_path):
    h = _make_handler(tmp_path)
    payload = _get_config(h, "issue-adapters")
    adapters = payload.get("adapters")
    assert isinstance(adapters, dict) and "github" in adapters
    assert "capabilities" in adapters["github"]


# --------------------------------------------------------------------------- #
# UI views — adapter view must never expose the header                       #
# --------------------------------------------------------------------------- #


def test_adapter_view_never_exposes_token():
    body = _view_body("viewIssueAdapters")
    assert 'api.get("/api/config/issue-adapters")' in body
    assert "auth.env" in body
    assert "auth.header" not in body
    assert "{env:" in body
    assert "base-url" in body and "capabilities" in body


def test_preset_view_is_read_only():
    body = _view_body("viewIssueConventionsPresets")
    assert 'api.get("/api/config/issue-conventions-presets")' in body
    assert "api.put" not in body and "api.post" not in body


def test_framework_routes_registered():
    assert re.search(
        r'router\.register\(\s*"/config/issue-conventions-presets"\s*,\s*'
        r'viewIssueConventionsPresets\s*\)', HTML)
    assert re.search(
        r'router\.register\(\s*"/config/issue-adapters"\s*,\s*viewIssueAdapters\s*\)', HTML)
    assert '"config/issue-conventions-presets": "framework_defaults-issue_conventions_presets"' in HTML
    assert '"config/issue-adapters": "framework_defaults-issue_adapters"' in HTML
    assert 'route: "/config/issue-conventions-presets"' in HTML
    assert 'route: "/config/issue-adapters"' in HTML


# --------------------------------------------------------------------------- #
# Help ids                                                                   #
# --------------------------------------------------------------------------- #


def test_framework_help_ids_present():
    for help_id in (
        "framework_defaults-issue_conventions_presets",
        "framework_defaults-issue_adapters",
    ):
        assert f"<!-- help-id: {help_id} -->" in HELP_REF

    from lib.consistency.docs import check_ui_help_mappings

    messages = [f.message for f in check_ui_help_mappings(REPO_ROOT)]
    for help_id in (
        "framework_defaults-issue_conventions_presets",
        "framework_defaults-issue_adapters",
    ):
        assert [m for m in messages if help_id in m] == []
