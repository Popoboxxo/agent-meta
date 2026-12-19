"""Issue #1592 security package 4: path traversal + XSS regressions.

Covers:
* ``scripts/viz-report.py`` static asset handler escaping the docs roots
  (``..``, percent-encoded traversal, absolute-looking paths, symlinks).
* ``render_html`` escaping event-derived values (session name, agent names,
  status, Mermaid block) and escaping D3 tooltip HTML.
* ``docs/ui/admin-ui.html`` ``mdToHtml`` escaping markdown before rendering the
  small allowed subset (``<p>``, ``<strong>``, ``<code>``).
"""
from __future__ import annotations

import http.client
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _viz_report_server import viz_report_server  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
VIZ_REPORT = REPO_ROOT / "scripts" / "viz-report.py"
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"
LIVE_DASHBOARD = REPO_ROOT / "docs" / "ui" / "live-dashboard.html"


def _load_viz_report():
    spec = importlib.util.spec_from_file_location("viz_report_security_1592", VIZ_REPORT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _raw_get(base_url: str, raw_path: str) -> tuple[int, str]:
    """Send *raw_path* verbatim (no client-side ``..`` normalisation)."""
    host_port = base_url.removeprefix("http://")
    host, port = host_port.rsplit(":", 1)
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
    try:
        conn.request("GET", raw_path)
        resp = conn.getresponse()
        return resp.status, resp.read().decode("utf-8", "replace")
    finally:
        conn.close()


def _node_eval(js: str) -> str:
    node = shutil.which("node")
    assert node is not None, "node required for this behavioural assertion"
    proc = subprocess.run(
        [node, "-e", js], capture_output=True, text=True, timeout=20, check=True,
    )
    return proc.stdout


def _extract_js_snippet(html: str, start_marker: str, end_marker: str) -> str:
    assert start_marker in html, f"missing marker: {start_marker}"
    start = html.index(start_marker)
    end = html.index(end_marker, start)
    return html[start:end]


@pytest.mark.enable_socket
def test_viz_static_handler_rejects_traversal_and_symlink_escape(tmp_path):
    secret = "TOP-SECRET-1592"
    (tmp_path / "secret.txt").write_text(secret, encoding="utf-8")
    docs = tmp_path / "docs"
    (docs / "ui").mkdir(parents=True)
    (docs / "ui" / "hello.txt").write_text("legit-doc", encoding="utf-8")
    (docs / "escape.txt").symlink_to(tmp_path / "secret.txt")
    (docs / "escape-dir").symlink_to(tmp_path)

    escape_paths = [
        "/../secret.txt",
        "/%2e%2e/secret.txt",
        "/ui/../../secret.txt",
        "/..%2fsecret.txt",
        "/%2e%2e%2fsecret.txt",
        "/escape.txt",
        "/escape-dir/secret.txt",
        str(tmp_path / "secret.txt"),
        "/" + str(tmp_path / "secret.txt"),
        "/../secret.txt?window=all",
    ]
    with viz_report_server(tmp_path) as base:
        for raw_path in escape_paths:
            status, body = _raw_get(base, raw_path)
            assert secret not in body, f"leaked secret via {raw_path!r}"
            assert status in (403, 404), (raw_path, status, body[:120])

        # Requesting a directory must not list/serve it.
        status, body = _raw_get(base, "/ui")
        assert status in (403, 404), (status, body[:120])

        status, body = _raw_get(base, "/ui/hello.txt")
        assert status == 200
        assert body == "legit-doc"


def test_render_html_escapes_event_derived_html_and_script_data():
    mod = _load_viz_report()
    img_payload = "<img src=x onerror=alert(1)>"
    agent_payload = "evil</script><script>alert(1)</script>"
    status_payload = '" onmouseover="alert(1)'
    events = [
        {"ts": "2026-01-01T00:00:00Z", "event": "session_start",
         "payload": {"task": img_payload}},
        {"ts": "2026-01-01T00:00:01Z", "event": "agent_start",
         "agent": agent_payload},
        {"ts": "2026-01-01T00:00:02Z", "event": "agent_end",
         "agent": agent_payload, "status": status_payload},
        {"ts": "2026-01-01T00:00:03Z", "event": "log",
         "agent": "dev", "payload": {"level": "info", "message": img_payload}},
    ]
    out = mod.render_html(events)

    # Session name, agent card, timeline and Mermaid block.
    assert img_payload not in out
    assert "&lt;img src=x onerror=alert(1)&gt;" in out
    assert agent_payload not in out
    assert "</script><script>" not in out
    assert "\\u003c/script\\u003e" in out
    # Escaped status is not allowed to break out of an attribute.
    assert status_payload not in out

    # D3 tooltip must route both dynamic values through escapeHtml.
    assert re.search(r"escapeHtml\(d\.id\)", out), "tooltip id not escaped"
    assert re.search(r"escapeHtml\(d\.status\)", out), "tooltip status not escaped"
    assert "const escapeHtml" in out


def test_render_html_escape_html_helper_behaviour():
    mod = _load_viz_report()
    events = [
        {"ts": "2026-01-01T00:00:00Z", "event": "session_start",
         "payload": {"task": "t"}},
    ]
    out = mod.render_html(events)
    match = re.search(r"const escapeHtml = .*;\n", out)
    assert match, "escapeHtml helper missing from render_html output"
    payload = "\" onmouseover=alert(1) <img src=x onerror=alert(1)>"
    js = match.group(0) + f"console.log(escapeHtml({json.dumps(payload)}));"
    escaped = _node_eval(js).strip()
    assert "<img" not in escaped
    assert "&lt;img" in escaped
    assert "&quot;" in escaped


def test_admin_ui_mdToHtml_escapes_before_markdown_lite():
    html = ADMIN_UI.read_text(encoding="utf-8")
    assert "function escapeHtml(" in html, "admin-ui escapeHtml helper missing"
    snippet = _extract_js_snippet(html, "function escapeHtml", "function scheduleRenderHelp")
    assert "escapeHtml(" in snippet.split("function mdToHtml", 1)[1]

    node = shutil.which("node")
    if node is None:
        # Static fallback: no raw markdown interpolation into HTML remains.
        assert "<p>${inline(p)}</p>" in snippet or "<p>${escaped}" in snippet
        return

    payloads = [
        "<img src=x onerror=alert(1)>",
        "<script>alert(1)</script>",
        '" onmouseover="alert(1)',
        "[click](javascript:alert(1))",
        "**bold** and `code`",
        "para one\n\npara two",
    ]
    js = snippet + (
        "\nconst input = " + json.dumps(payloads) + ";\n"
        "process.stdout.write(JSON.stringify(input.map(mdToHtml)));\n"
    )
    results = json.loads(_node_eval(js))

    for rendered in results[:4]:
        assert "<img" not in rendered
        assert "<script" not in rendered
        assert "onerror" not in rendered.replace("&lt;img src=x onerror=alert(1)&gt;", "")
        assert "<a" not in rendered and "href=" not in rendered
        assert rendered.startswith("<p>") and rendered.endswith("</p>")

    assert "&lt;img src=x onerror=alert(1)&gt;" in results[0]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in results[1]
    assert "&quot; onmouseover=&quot;alert(1)" in results[2]

    # Legitimate Markdown subset keeps rendering.
    assert "<strong>bold</strong>" in results[4]
    assert "<code>code</code>" in results[4]
    assert results[5] == "<p>para one</p><p>para two</p>"


def test_live_dashboard_escapes_agent_status_and_timeline_icon():
    html = LIVE_DASHBOARD.read_text(encoding="utf-8")
    # #1593/#1594 (security decision 2): the agent card is built from DOM nodes,
    # so the server-provided status never reaches markup. It is allow-listed and
    # written with textContent instead of being interpolated into innerHTML.
    assert "normalizeStatus(info.status)" in html
    assert "esc(status)" not in html
    assert "card.innerHTML" not in html
    # Timeline rows still build markup, so their server data stays escaped.
    assert "esc(t.icon)" in html
    assert "esc(t.msg)" in html
