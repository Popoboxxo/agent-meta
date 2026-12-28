"""Issue #1592 UI-2: fleet-ui polling focus + live-dashboard confirm dialog.

* fleet-ui.html: 5s polling must not rebuild the table when the payload is
  unchanged (signature comparison keeps focus on the clicked row button).
* live-dashboard.html: clear-log confirm overlay must be a real dialog
  (role/aria attributes, focus on open, Escape to close, focus restore).
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FLEET_UI = REPO_ROOT / "docs" / "ui" / "fleet-ui.html"
LIVE_DASHBOARD = REPO_ROOT / "docs" / "ui" / "live-dashboard.html"


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


# ---------------------------------------------------------------------------
# fleet-ui: polling re-render only on changed payload
# ---------------------------------------------------------------------------


def test_fleet_polling_skips_rerender_for_unchanged_payload():
    html = FLEET_UI.read_text(encoding="utf-8")
    assert re.search(r"var\s+lastInstancesSignature\s*=\s*null;", html)
    block = _slice(html, "function refreshInstances()", "function findInstance(")
    assert re.search(r"var\s+signature\s*=\s*JSON\.stringify\(instances\);", block)
    assert re.search(
        r"if\s*\(\s*signature\s*!==\s*lastInstancesSignature\s*\)\s*\{"
        r"[^}]*lastInstancesSignature\s*=\s*signature;"
        r"[^}]*renderTable\(doc\);",
        block,
    )
    # renderTable only invoked inside the signature guard
    assert block.count("renderTable(doc)") == 1


def test_fleet_render_no_token_resets_signature():
    html = FLEET_UI.read_text(encoding="utf-8")
    block = _slice(html, "function renderNoToken()", "function cellText(")
    assert re.search(r"lastInstancesSignature\s*=\s*null;", block)


# ---------------------------------------------------------------------------
# live-dashboard: confirm overlay as accessible dialog
# ---------------------------------------------------------------------------


def test_live_confirm_overlay_has_dialog_aria_attributes():
    html = LIVE_DASHBOARD.read_text(encoding="utf-8")
    block = _slice(html, '<div id="confirm-overlay">', "<script>")
    assert re.search(r'<div id="confirm-box"[^>]*\brole="dialog"', block)
    assert re.search(r'<div id="confirm-box"[^>]*\baria-modal="true"', block)
    assert re.search(r'<div id="confirm-box"[^>]*\baria-labelledby="confirm-title"', block)
    assert re.search(r'<div id="confirm-box"[^>]*\baria-describedby="confirm-desc"', block)
    assert re.search(r'<h2 id="confirm-title">', block)
    assert re.search(r'<p id="confirm-desc">', block)


def test_live_confirm_dialog_manages_focus_and_escape():
    html = LIVE_DASHBOARD.read_text(encoding="utf-8")
    assert re.search(r"let\s+confirmReturnFocus\s*=\s*null;", html)
    block = _slice(html, "function showConfirm()", "async function clearLog()")
    assert re.search(r"confirmReturnFocus\s*=\s*document\.activeElement;", block)
    assert re.search(r"document\.getElementById\('confirm-cancel'\)\.focus\(\);", block)
    assert re.search(
        r"addEventListener\('keydown',\s*e\s*=>\s*\{"
        r"[\s\S]*?e\.key\s*!==\s*'Escape'"
        r"[\s\S]*?hideConfirm\(\);",
        block,
    )
    assert re.search(r"confirmReturnFocus\.focus\(\);", block)


def test_fleet_polling_stops_on_401_until_token_saved():
    # issue #1691: a 401 pauses polling; saving a new token re-enables it
    html = (Path(__file__).resolve().parent.parent / "docs/ui/fleet-ui.html").read_text(encoding="utf-8")
    assert "pollBusy || authFailed" in html
    assert "res.status === 401" in html and "authFailed = true;" in html
    assert "authFailed = false;" in html


def test_fleet_ui_supports_proxy_sessions():
    html = FLEET_UI.read_text(encoding="utf-8")
    assert 'href="/logout"' in html
    assert "var proxyMode = false;" in html
    assert html.count("!getToken() && !proxyMode") == 3
    assert 'if (getToken()) { headers["Authorization"]' in html
    # Both failure texts (reads and write commands) name the expired session.
    assert html.count("proxyMode && !getToken()) {") == 2


def test_fleet_ui_keeps_logout_for_proxy_session_without_role():
    html = FLEET_UI.read_text(encoding="utf-8")
    probe = _slice(html, "// Behind an auth proxy", "window.setInterval")
    assert 'res.status === 403 && errorField(res.payload, "code") === "insufficient_role"' in probe
    assert "Angemeldet, aber ohne Fleet-Rolle." in probe
    clear = _slice(html, "function clearToken()", "function saveWriteToken()")
    assert re.search(
        r"if \(proxyMode\) \{\s*refreshInstances\(\);\s*loadModelSourcesConfig\(\)\.then\(function \(\) \{ loadModelCatalogs\(\); \}\);",
        clear,
    )
