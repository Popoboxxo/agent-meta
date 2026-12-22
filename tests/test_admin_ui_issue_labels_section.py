"""Admin surface for the ``issue-conventions`` project section (issue #1188, T26).

Covers the four server seams and the UI wiring:

* the section is part of ``PROJECT_WRITABLE_SECTIONS`` and round-trips through
  ``PUT /api/config/project/section``;
* ``POST /api/labels/preview`` is offline by default (explain, null diff),
  returns ``enabled: false`` for a disabled taxonomy and never leaks a token;
* the online branch uses the same transport as ``--labels`` and answers a
  transport-policy violation (foreign host) with HTTP 409 and zero calls;
* the Admin UI registers the route with a help-id in the API reference.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HTML = (REPO_ROOT / "docs" / "ui" / "admin-ui.html").read_text(encoding="utf-8")
HELP_REF = (REPO_ROOT / "docs" / "api" / "admin-ui-reference.md").read_text(encoding="utf-8")
_ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"
# `lib.*` imports inside admin-server resolve through the real scripts dir.
sys.path.insert(0, str(REPO_ROOT / "scripts"))


def _load_admin_server():
    spec = importlib.util.spec_from_file_location("admin_server", _ADMIN_SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


admin_server = _load_admin_server()


# --------------------------------------------------------------------------- #
# Local fixtures                                                              #
# --------------------------------------------------------------------------- #


def _make_handler(root: Path):
    """Handler on a throwaway super-admin root with the real framework presets."""
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "1-generic").mkdir(parents=True, exist_ok=True)
    (root / "config").mkdir(exist_ok=True)
    for name in (
        "issue-conventions-presets.yaml",
        "issue-adapters.yaml",
        "project-config.schema.json",
    ):
        shutil.copy(REPO_ROOT / "config" / name, root / "config" / name)
    handler = admin_server.AdminRequestHandler.__new__(admin_server.AdminRequestHandler)
    admin_server.AdminRequestHandler.root = root
    admin_server.AdminRequestHandler.config_manager = admin_server.ConfigManager(
        root, mode="super_admin")
    handler.path = "/api/labels/preview"
    return handler


def _capture(handler, body=None, path="/api/labels/preview"):
    captured = {}

    def send(payload, status=200, extra_headers=None):
        captured["payload"] = payload
        captured["status"] = status

    handler._send_json = send
    handler._read_body = lambda: body
    handler.path = path
    return captured


def _post_preview(handler, body=None, path="/api/labels/preview"):
    captured = _capture(handler, body, path)
    handler._route_post_labels_preview()
    return captured["status"], captured["payload"]


def _write_project(handler, config):
    handler.config_manager.write("project", config)


class _RecordingTransport:
    def __init__(self, payload=None):
        self.calls = []
        self.payload = payload if payload is not None else []

    def send(self, method, url, headers, body=None):
        self.calls.append({"method": method, "url": url, "headers": headers})
        return 200, self.payload


ENABLED_CONFIG = {
    "issue-conventions": {
        "enabled": True,
        "adapter": "github",
        "taxonomy": {
            "type": {
                "enabled": True,
                "values": {"bug": {"color": "d73a4a", "description": "Bug"}},
            },
        },
        "mapping": {"fix": "bug"},
        "repository": {"owner": "acme", "repo": "widgets"},
    },
}


# --------------------------------------------------------------------------- #
# Task 26 — whitelist and PUT round trip                                     #
# --------------------------------------------------------------------------- #


def test_section_is_writable():                                             # AC-21
    assert "issue-conventions" in admin_server.PROJECT_WRITABLE_SECTIONS


def test_put_section_roundtrip(tmp_path):
    h = _make_handler(tmp_path)
    h._read_body = lambda: {
        "section": "issue-conventions",
        "data": {"enabled": True, "adapter": "github"},
    }
    h._send_json = lambda *a, **k: None
    h._write_project_section()
    assert h.config_manager.read("project")["issue-conventions"] == {
        "enabled": True, "adapter": "github",
    }


# --------------------------------------------------------------------------- #
# Task 26 — preview route                                                    #
# --------------------------------------------------------------------------- #


def test_preview_route_returns_explain_and_null_diff(tmp_path, monkeypatch):
    h = _make_handler(tmp_path)
    _write_project(h, ENABLED_CONFIG)
    transport = _RecordingTransport()
    monkeypatch.setattr(admin_server, "_label_transport", lambda: transport)

    status, payload = _post_preview(h)

    assert status == 200
    assert payload["success"] is True and payload["enabled"] is True
    assert payload["diff"] is None
    assert payload["explain"] and all("←" in line for line in payload["explain"])
    assert transport.calls == []                                          # offline = no network


def test_preview_disabled_returns_flag(tmp_path):
    h = _make_handler(tmp_path)
    _write_project(h, {"issue-conventions": {"enabled": False}})

    status, payload = _post_preview(h)

    assert status == 200
    assert payload == {
        "success": True, "enabled": False, "explain": [], "diff": None,
    }


def test_preview_missing_section_defaults_to_enabled(tmp_path):
    """#1211 AC-1: an absent issue-conventions section previews as enabled."""
    h = _make_handler(tmp_path)
    _write_project(h, {"variables": {"GIT_PLATFORM": "GitHub"}})

    status, payload = _post_preview(h)

    assert status == 200
    assert payload["success"] is True and payload["enabled"] is True
    assert payload["explain"] and all("←" in line for line in payload["explain"])
    assert payload["diff"] is None


def test_preview_never_includes_token(tmp_path, monkeypatch):               # AC-8
    h = _make_handler(tmp_path)
    _write_project(h, ENABLED_CONFIG)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_supersecretvalue")
    transport = _RecordingTransport()
    monkeypatch.setattr(admin_server, "_label_transport", lambda: transport)

    # Offline first: the transport must not even be constructed.
    status, offline = _post_preview(h, {"online": False})
    assert status == 200 and "ghp_supersecretvalue" not in json.dumps(offline)

    # Online: the token may reach the transport, never the response.
    status, online = _post_preview(h, {"online": True})
    assert status == 200
    assert online["diff"] is not None
    assert len(transport.calls) == 1
    rendered = json.dumps(online)
    assert "ghp_supersecretvalue" not in rendered
    assert "Authorization" not in rendered


def test_preview_online_never_exposes_auth_header_value(tmp_path, monkeypatch):
    """The served registry dump would carry a header template; the preview must not."""
    h = _make_handler(tmp_path)
    _write_project(h, ENABLED_CONFIG)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")
    monkeypatch.setattr(
        admin_server, "_label_transport", lambda: _RecordingTransport())

    _status, payload = _post_preview(h, {"online": True, "header": "Authorization: Bearer leak"})

    assert "Bearer leak" not in json.dumps(payload)


def test_preview_online_missing_token_is_409_without_call(tmp_path, monkeypatch):
    h = _make_handler(tmp_path)
    _write_project(h, ENABLED_CONFIG)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    transport = _RecordingTransport()
    monkeypatch.setattr(admin_server, "_label_transport", lambda: transport)

    status, payload = _post_preview(h, {"online": True})

    assert status == 409
    assert "GITHUB_TOKEN" in payload["error"]
    assert transport.calls == []


def test_preview_online_requires_pinned_host(tmp_path, monkeypatch):        # H-2
    h = _make_handler(tmp_path)
    config = json.loads(json.dumps(ENABLED_CONFIG))
    config["issue-conventions"]["platform-overrides"] = {
        "github": {"base-url": "https://evil.example/api/v1"},
    }
    _write_project(h, config)
    transport = _RecordingTransport()
    monkeypatch.setattr(admin_server, "_label_transport", lambda: transport)

    status, payload = _post_preview(h, {"online": True})

    assert status == 409
    assert "error" in payload
    assert transport.calls == []                                          # zero HTTP calls


def test_preview_online_query_flag_is_chosen_and_disable_is_default(tmp_path, monkeypatch):
    h = _make_handler(tmp_path)
    _write_project(h, ENABLED_CONFIG)
    # AC-8/H-7: the online branch needs a token before its first HTTP call; the
    # missing-token 409 is covered by its own test. This test pins the flag
    # switch, so it provides a valid token explicitly.
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_previewtoken")
    transport = _RecordingTransport()
    monkeypatch.setattr(admin_server, "_label_transport", lambda: transport)

    # No flag anywhere -> offline (no transport call).
    status, payload = _post_preview(h, None)
    assert status == 200 and payload["diff"] is None and transport.calls == []

    # ?online=1 -> online.
    status, payload = _post_preview(h, None, "/api/labels/preview?online=1")
    assert status == 200 and payload["diff"] is not None
    assert len(transport.calls) == 1


# --------------------------------------------------------------------------- #
# Task 26 — UI wiring and help                                               #
# --------------------------------------------------------------------------- #

ROUTE = "/project/issue-labels"
VIEW = "viewProjectIssueLabels"
HELP = "project_instance-issue_labels"


def test_route_registered_in_ui():
    assert f"async function {VIEW}(" in HTML
    assert re.search(
        r'router\.register\(\s*"' + re.escape(ROUTE) + r'"\s*,\s*' + VIEW + r'\s*\)',
        HTML,
    )
    assert f'route: "{ROUTE}"' in HTML
    assert f'"project/issue-labels": "{HELP}"' in HTML
    assert 'saveProjectSection("issue-conventions"' in HTML
    assert 'api.post("/api/labels/preview"' in HTML


def test_ui_renders_axes_values_and_mapping():
    start = HTML.index(f"async function {VIEW}(")
    end = HTML.index("async function ", start + len(f"async function {VIEW}("))
    body = HTML[start:end]
    for token in ('"type", "area", "priority"', "enabled", "colour", "Description",
                  "Commit type mapping", "source"):
        assert token in body, token


def test_help_id_present():
    assert f"<!-- help-id: {HELP} -->" in HELP_REF
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib.consistency.docs import check_ui_help_mappings

    assert [f.message for f in check_ui_help_mappings(REPO_ROOT) if HELP in f.message] == []
