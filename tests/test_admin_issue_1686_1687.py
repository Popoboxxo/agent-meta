"""Issues #1686 / #1687: decision-free admin fixes."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_admin_routing_api import _make_handler, admin_server  # noqa: E402

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))


def test_routing_preview_without_provider_is_400(tmp_path):
    handler, cap = _make_handler(tmp_path)
    handler.path = "/api/routing/preview"
    handler._route_get_routing_preview()
    assert cap["status"] == 400
    assert "provider" in cap["payload"]["error"]


def test_status_artifacts_route_registered():
    routes = admin_server.AdminRequestHandler._GET_EXACT_ROUTES
    assert routes["/api/status-artifacts"] == "_route_get_status_artifacts"
    assert hasattr(admin_server.AdminRequestHandler, "_route_get_status_artifacts")


def test_environments_invalid_name_rejected(tmp_path):
    handler, _ = _make_handler(tmp_path)
    with pytest.raises(ValueError, match="invalid environment variable"):
        handler._guard_test_environments_write("environments", {"BAD-NAME": {}}, {})
    handler._guard_test_environments_write("environments", {"GOOD_NAME": {}}, {})


_UI = (_ROOT / "docs/ui/admin-ui.html").read_text(encoding="utf-8")


def test_raw_yaml_text_matches_merge_semantics():
    # U3: PUT deep-merges and keeps read-only sections; the text must say so.
    assert "Saving replaces the entire file" not in _UI
    assert "Saving deep-merges into the file" in _UI
    assert "read-only in the Admin UI" in _UI


def test_backup_label_uses_in_page_dialog():
    # U12: no window.prompt() for the backup label.
    assert 'prompt("Optional label for backup:")' not in _UI
    assert 'await promptDialog("Create backup"' in _UI


def test_dry_run_shows_progress_dialog():
    # U14: closable progress dialog while the dry-run runs.
    assert 'showModal("Dry-run running"' in _UI


def test_live_events_reports_stream_status():
    # U15: connected / reconnecting / closed replace the permanent placeholder.
    assert "streamEvents(path, onEvent, onStatus = () => {})" in _UI
    for state in ('onStatus("connected")', 'onStatus("reconnecting")', 'onStatus("closed")'):
        assert state in _UI


def test_system_audit_demotes_embedded_h1():
    # U16: the embedded Config Audit H1 becomes an H2.
    assert 'auditH1.replaceWith(el("h2"' in _UI
