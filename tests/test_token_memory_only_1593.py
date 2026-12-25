"""Issue #1593 (decision 2) — the admin token is memory-only.

Pins the strict contract: the token is never generated, never printed (stdout/
stderr/banner), never embedded in a start URL and never echoed from a log tail.
It exists in the server process and in the browser tab's JS memory only:
``docs/ui/admin-ui.html`` keeps it in module scope (no browser storage, no
cookie, no token-bearing URL, no deep-link ingest) and reads the SSE stream
through ``fetch`` so the ``Authorization`` header works there too.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"
FLEET_SERVER_PATH = REPO_ROOT / "scripts" / "fleet-server.py"
FLEET_UI = REPO_ROOT / "docs" / "ui" / "fleet-ui.html"
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"


def _load_admin_server():
    sys.path.insert(0, str(ADMIN_SERVER_PATH.parent))
    spec = importlib.util.spec_from_file_location("admin_server_1593", ADMIN_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server_1593"] = module
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- #
# Fail-closed start: network mode needs an operator-supplied token             #
# --------------------------------------------------------------------------- #


def _run_admin(args: list[str], tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.pop("ADMIN_UI_TOKEN", None)  # an inherited token would mask the failure
    return subprocess.run(
        [sys.executable, str(ADMIN_SERVER_PATH), *args, "--root", str(tmp_path)],
        capture_output=True, text=True, timeout=60, env=env, cwd=str(REPO_ROOT),
    )


def test_network_mode_without_token_fails_closed_without_leaking(tmp_path):
    proc = _run_admin(["--mode", "network", "--no-viz"], tmp_path)
    assert proc.returncode != 0
    assert "requires an explicit admin token" in proc.stderr, proc.stderr
    combined = proc.stdout + proc.stderr
    assert "token=" not in combined, "no token-bearing deep link may be printed"
    assert "Token:" not in combined, "the banner must not print a token"


def test_network_mode_help_documents_explicit_token_requirement():
    proc = _run_admin(["--help"], Path.cwd())
    assert proc.returncode == 0
    help_text = " ".join(proc.stdout.split())
    assert "--mode" in help_text
    assert "never generates, prints or persists a token" in help_text


# --------------------------------------------------------------------------- #
# No token in generated output or start URLs                                  #
# --------------------------------------------------------------------------- #


def test_require_network_token_never_generates_a_secret():
    admin_server = _load_admin_server()
    with mock.patch.object(admin_server.secrets, "token_urlsafe") as generator:
        with pytest.raises(ValueError):
            admin_server._require_network_token(None)
    generator.assert_not_called()


def test_network_banner_and_start_urls_are_token_free(capsys):
    admin_server = _load_admin_server()
    urls = admin_server._reachable_urls("0.0.0.0", 7420, ("192.168.1.5",))
    banner = "\n".join(admin_server._network_banner(urls, 7420))
    admin_server._print_start_urls("0.0.0.0", 7420, network=True)
    printed = capsys.readouterr().out

    assert "http://192.168.1.5:7420/" in banner
    assert "http://127.0.0.1:7420/" in printed
    for text in (banner, printed):
        assert "token=" not in text
        assert "Token:" not in text
        assert "login overlay" in text


def test_server_start_does_not_print_a_configured_token(tmp_path, capsys):
    admin_server = _load_admin_server()
    token = "configured-token-1593"
    server = admin_server.AdminServer(
        tmp_path, host="127.0.0.1", port=7420,
        admin_token=token, enable_watcher=False, enable_viz=False,
    )
    server.httpd = mock.Mock()
    server.start()
    out = capsys.readouterr().out
    assert token not in out
    assert "token=" not in out
    assert "never printed" in out


def test_admin_server_source_has_no_token_printf():
    source = ADMIN_SERVER_PATH.read_text(encoding="utf-8")
    # No f-string may interpolate the token into output or a URL.
    assert re.search(r"\{token\}", source) is None
    assert re.search(r"\btoken=\{", source) is None
    assert "{admin_token}" not in source


# --------------------------------------------------------------------------- #
# Log-tail echo is redacted (defence in depth)                                #
# --------------------------------------------------------------------------- #


def test_failed_start_log_tail_is_redacted(tmp_path, monkeypatch, capsys):
    admin_server = _load_admin_server()
    token = "leaked-through-log-1593"
    args = argparse.Namespace(
        root=str(tmp_path), host="127.0.0.1", port=7421, admin_token=token,
        allowed_hosts=None, watch=False, no_viz=True, mode=None,
    )

    def fake_popen(_cmd, **kw):
        kw["stdout"].write(f"  debug: ADMIN_UI_TOKEN={token}\n")
        kw["stdout"].flush()
        return mock.Mock(pid=4242, terminate=mock.Mock())

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: {"PATH": "/x"})
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda host, port: (True, ""))
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: None)
    monkeypatch.setattr(admin_server, "_wait_for_admin", lambda *a, **k: (False, "timeout"))

    with pytest.raises(SystemExit) as excinfo:
        admin_server._admin_start_detached(args, network_token=token)
    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    assert token not in out
    assert "***" in out


# --------------------------------------------------------------------------- #
# Banner trigger: non-loopback bind without `--mode` is a network start       #
# --------------------------------------------------------------------------- #


def test_is_network_start_uses_mode_or_bind_host():
    admin_server = _load_admin_server()

    def args(**kw):
        base = {"mode": None, "host": "127.0.0.1"}
        base.update(kw)
        return argparse.Namespace(**base)

    assert admin_server._is_network_start(args(host="0.0.0.0")) is True
    assert admin_server._is_network_start(args(host="10.0.0.2")) is True
    assert admin_server._is_network_start(args(mode="network")) is True
    assert admin_server._is_network_start(args()) is False
    assert admin_server._is_network_start(args(host="localhost")) is False
    assert admin_server._is_network_start(args(host="::1")) is False


def test_host_token_start_without_mode_prints_reachable_urls(
    tmp_path, monkeypatch, capsys,
):
    """`--host 0.0.0.0 --admin-token …` must not fall back to the local URL."""
    admin_server = _load_admin_server()
    token = "host-only-token-1593"
    args = argparse.Namespace(
        root=str(tmp_path), host="0.0.0.0", port=7421, admin_token=token,
        allowed_hosts=None, watch=False, no_viz=True, mode=None,
    )

    def fake_popen(_cmd, **kw):
        kw["stdout"].write("  i  child started\n")
        kw["stdout"].flush()
        return mock.Mock(pid=4242, poll=lambda: None, terminate=mock.Mock())

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: {"PATH": "/x"})
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda host, port: (True, ""))
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: None)
    monkeypatch.setattr(admin_server, "_wait_for_admin", lambda *a, **k: (True, ""))
    monkeypatch.setattr(admin_server, "_local_ips", lambda: ("192.168.1.5",))

    admin_server._admin_start_detached(args)
    out = capsys.readouterr().out
    assert "Reachable URLs (network mode)" in out
    assert "http://192.168.1.5:7421/" in out
    assert "Allow inbound TCP 7421" in out
    assert token not in out


def test_loopback_start_without_mode_keeps_plain_url(tmp_path, monkeypatch, capsys):
    admin_server = _load_admin_server()
    args = argparse.Namespace(
        root=str(tmp_path), host="127.0.0.1", port=7421, admin_token=None,
        allowed_hosts=None, watch=False, no_viz=True, mode=None,
    )

    def fake_popen(_cmd, **kw):
        kw["stdout"].write("  i  child started\n")
        kw["stdout"].flush()
        return mock.Mock(pid=4242, poll=lambda: None, terminate=mock.Mock())

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: {"PATH": "/x"})
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda host, port: (True, ""))
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: None)
    monkeypatch.setattr(admin_server, "_wait_for_admin", lambda *a, **k: (True, ""))
    monkeypatch.setattr(admin_server, "_local_ips", lambda: ("192.168.1.5",))

    admin_server._admin_start_detached(args)
    out = capsys.readouterr().out
    assert "Reachable URLs" not in out
    assert "i  URL:  http://127.0.0.1:7421" in out


def test_token_file_only_start_redacts_log_tail(tmp_path, monkeypatch, capsys):
    """No CLI/env token: the redaction secret must still be the file's token."""
    admin_server = _load_admin_server()
    secret = "from-token-file-only-1593"
    token_file = tmp_path / "admin-token"
    token_file.write_text(secret + "\n", encoding="utf-8")
    monkeypatch.setattr(admin_server, "_load_admin_ui_config", lambda root: {
        "bind_host": "127.0.0.1", "token": None, "token_file": str(token_file),
        "allowed_hosts": list(admin_server.DEFAULT_ALLOWED_HOSTS),
        "enabled": True, "port": 7420,
    })
    args = argparse.Namespace(
        root=str(tmp_path), host="127.0.0.1", port=7421, admin_token=None,
        allowed_hosts=None, watch=False, no_viz=True, mode=None,
    )

    def fake_popen(_cmd, **kw):
        kw["stdout"].write(f"  debug: token from config file = {secret}\n")
        kw["stdout"].flush()
        return mock.Mock(pid=4242, terminate=mock.Mock())

    monkeypatch.setattr(admin_server.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(admin_server, "_tmp_sink_env", lambda root, base=None: {"PATH": "/x"})
    monkeypatch.setattr(admin_server, "_probe_port_bindable", lambda host, port: (True, ""))
    monkeypatch.setattr(admin_server, "_pid_starttime", lambda pid: None)
    monkeypatch.setattr(admin_server, "_wait_for_admin", lambda *a, **k: (False, "timeout"))

    with pytest.raises(SystemExit) as excinfo:
        admin_server._admin_start_detached(args)
    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    assert secret not in out
    assert "***" in out


# --------------------------------------------------------------------------- #
# fleet-ui: nothing but JS memory holds a credential                          #
# --------------------------------------------------------------------------- #


def test_fleet_ui_has_no_credential_persistence():
    html = FLEET_UI.read_text(encoding="utf-8")
    for forbidden in (
        r"sessionStorage\s*\.", r"localStorage\s*\.", "document.cookie",
        "TOKEN_KEY", "fleet-admin-token", "fleetWriteToken",
    ):
        assert re.search(forbidden, html) is None, f"{forbidden!r} would persist a credential"
    assert html.count("window.location.search") == 0
    # The only token transport left is the Authorization / write-token header.
    assert 'headers["Authorization"] = "Bearer " + getToken();' in html
    assert 'headers["X-Fleet-Write-Token"] = getWriteToken();' in html


# --------------------------------------------------------------------------- #
# fleet-server: no token printed anywhere (already redacted, pinned)          #
# --------------------------------------------------------------------------- #


def test_fleet_server_never_prints_a_token_value():
    source = FLEET_SERVER_PATH.read_text(encoding="utf-8")
    # Only paths/codes are printed — never a secret value.
    for line in source.splitlines():
        if "print(" not in line:
            continue
        assert "{admin_token}" not in line
        assert "{write_token}" not in line
    assert 'print(f"created fleet admin token: {path}")' in source
    # No CLI flag accepts a plaintext token (IC-6).
    assert "--admin-token " not in source
    assert "add_argument(\"--admin-token\"" not in source


# --------------------------------------------------------------------------- #
# admin-ui: the token lives in the tab's JS memory only                       #
# --------------------------------------------------------------------------- #

_AUTH_MODULE_START = "let adminToken = null;"
_AUTH_MODULE_END = "// POST tier presets; on the server's lossy-save refusal"
_TOKEN_HELPERS_END = "// --- Token prompt overlay"


def _admin_html() -> str:
    return ADMIN_UI.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i)
    assert j > i, f"{end!r} does not follow {start!r}"
    return text[i:j]


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS behaviour check")
    proc = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=60,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_admin_ui_never_persists_or_urls_the_token():
    html = _admin_html()
    for forbidden in (
        "agent-meta-admin-token",
        "TOKEN_STORAGE_KEY",
        "ingestUrlToken",
        "document.cookie",
        "window.location.search",
        "new EventSource",
        "?token=",
    ):
        assert forbidden not in html, f"{forbidden!r} would leak or persist the admin token"


def test_admin_ui_token_transport_section_uses_no_storage_api():
    section = _slice(
        _admin_html(),
        " * Admin token transport (remote auth)",
        "* API client",
    )
    for forbidden in (r"sessionStorage\s*\.", r"localStorage\s*\."):
        assert re.search(forbidden, section) is None, (
            f"{forbidden!r} would persist the token; JS memory only"
        )


def test_admin_ui_token_helpers_are_memory_only():
    html = _admin_html()
    assert _AUTH_MODULE_START in html
    assert "function getToken() { return adminToken; }" in html
    assert "function setToken(token) { adminToken = token || null; }" in html
    assert "Storage" not in _slice(html, _AUTH_MODULE_START, _TOKEN_HELPERS_END)
    # The login overlay tells the user the token dies with the page.
    assert "kept in this tab's memory only" in html


def test_admin_ui_reload_drops_the_token():
    """A reload re-evaluates the module: the token starts out absent."""
    helpers = _slice(_admin_html(), _AUTH_MODULE_START, _TOKEN_HELPERS_END)
    result = _run_node("\n".join([
        helpers,
        "const out = { initial: getToken() };",
        "setToken('tok-123');",
        "out.afterSet = getToken();",
        "setToken(null);",
        "out.afterClear = getToken();",
        "console.log(JSON.stringify(out));",
    ]))
    assert result == {"initial": None, "afterSet": "tok-123", "afterClear": None}


def test_admin_ui_auth_fetch_injects_bearer_from_memory():
    html = _admin_html()
    assert "const existingToken = getToken();" in html
    assert 'opts.headers.set("Authorization", "Bearer " + existingToken);' in html
    # The prompt retries with the freshly entered token and remembers it only
    # after the server accepted it.
    assert 'opts.headers.set("Authorization", "Bearer " + newToken);' in html
    assert "setToken(newToken);" in html


def test_admin_ui_help_script_waits_for_the_memory_token_bridge():
    html = _admin_html()
    assert "window.adminUiAuthFetch = authFetch;" in html
    block = _slice(html, "// --- 3-State Help System ---", "const helpDocs")
    assert "window.adminUiAuthFetch" in block
    assert "adminFetch('/api/help'" in html
    assert "sessionStorage" not in block
    assert "window.location.search" not in block


def _auth_harness(html: str) -> str:
    """Evaluate the shipped token transport + API client in Node.

    ``window`` is the global object, ``toast`` is captured by the caller.
    """
    return "\n".join([
        "globalThis.window = globalThis;",
        _slice(html, _AUTH_MODULE_START, _AUTH_MODULE_END),
    ])


def test_admin_ui_stream_events_uses_the_authorization_header():
    """The SSE reader sends the header (never a URL token) and parses frames."""
    script = "\n".join([
        "const toasts = [];",
        "function toast(msg, kind) { toasts.push([msg, kind]); }",
        _auth_harness(_admin_html()),
        r"""
const calls = [];
function sseResponse(chunks) {
  let i = 0;
  const body = new ReadableStream({
    pull(controller) {
      if (i < chunks.length) controller.enqueue(new TextEncoder().encode(chunks[i++]));
      else controller.close();
    },
  });
  return { ok: true, status: 200, body, json: async () => ({}) };
}
globalThis.fetch = async (url, options = {}) => {
  calls.push({
    url,
    authorization: new Headers(options.headers || {}).get("Authorization") || null,
  });
  return sseResponse([
    'data: {"type":"changed"}\n\n',
    ': keep-alive comment\n\n',
    'data: heartbeat\n\n',
  ]);
};
setToken("tok-123");
const api = new API();
const events = [];
let timer;
await new Promise((resolve) => {
  timer = setTimeout(resolve, 5000);
  globalThis.__stream = api.streamEvents("/api/events", (event) => {
    events.push(event);
    if (events.length === 2) resolve();
  });
});
clearTimeout(timer);
globalThis.__stream.close();
console.log(JSON.stringify({ calls, events, toasts }));
""",
    ])
    result = _run_node(script)
    assert result["calls"] == [{"url": "/api/events", "authorization": "Bearer tok-123"}]
    # JSON events are parsed, heartbeats keep the previous raw fallback, SSE
    # comment lines are ignored.
    assert result["events"] == [{"type": "changed"}, {"raw": "heartbeat"}]


def test_admin_ui_stream_events_warns_after_three_failed_attempts():
    script = "\n".join([
        "const toasts = [];",
        "function toast(msg, kind) { toasts.push([msg, kind]); }",
        _auth_harness(_admin_html()),
        r"""
// Run the reconnect timer immediately; the 4th attempt never settles.
globalThis.setTimeout = (fn) => { Promise.resolve().then(fn); return 0; };
globalThis.clearTimeout = () => {};
let attempts = 0;
globalThis.fetch = async () => {
  attempts += 1;
  if (attempts <= 3) throw new Error("network down");
  return new Promise(() => {});
};
setToken("tok-123");
const api = new API();
const stream = api.streamEvents("/api/events", () => {});
let guard = 0;
while (attempts < 4 && guard < 1000) { await null; guard += 1; }
stream.close();
console.log(JSON.stringify({ attempts, toasts }));
""",
    ])
    result = _run_node(script)
    assert result["attempts"] == 4, "the reader must retry after transient errors"
    assert result["toasts"] == [["Live event stream reconnecting…", "warning"]]


def test_admin_ui_stream_events_gives_up_on_auth_failure():
    script = "\n".join([
        "const toasts = [];",
        "function toast(msg, kind) { toasts.push([msg, kind]); }",
        _auth_harness(_admin_html()),
        r"""
let attempts = 0;
globalThis.fetch = async () => {
  attempts += 1;
  return {
    ok: false, status: 403, body: null,
    json: async () => ({ error: "forbidden" }),
  };
};
setToken("tok-123");
const api = new API();
const stream = api.streamEvents("/api/events", () => {});
let guard = 0;
while (!toasts.length && guard < 1000) { await null; guard += 1; }
stream.close();
console.log(JSON.stringify({ attempts, toasts }));
""",
    ])
    result = _run_node(script)
    assert result["attempts"] == 1, "an auth failure is terminal, not retried"
    assert result["toasts"] == [["Live event stream closed by server", "error"]]
