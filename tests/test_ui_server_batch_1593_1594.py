"""Issue #1593/#1594 UI + server batch (u10, u22, u24, u25, u26, u29, s11, s16, S42).

Focused structural pins for the three dashboards plus small behavioural tests
for the two server fixes. The HTML findings are pinned by slicing the relevant
function and asserting the guard shape — the same pattern used by
``tests/test_error_handling_1593_b2_ui.py``. Every embedded ``<script>`` block
is additionally syntax-checked with ``node --check`` when node is available.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"
FLEET_UI = REPO_ROOT / "docs" / "ui" / "fleet-ui.html"
LIVE_DASHBOARD = REPO_ROOT / "docs" / "ui" / "live-dashboard.html"
ADMIN_SERVER_PATH = REPO_ROOT / "scripts" / "admin-server.py"
FLEET_SERVER_PATH = REPO_ROOT / "scripts" / "fleet-server.py"
VIZ_SERVER_PATH = REPO_ROOT / "scripts" / "viz-server.py"


def _html(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


def _load_admin_server():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("admin_server", ADMIN_SERVER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["admin_server"] = module
    spec.loader.exec_module(module)
    return module


def _run_node(script: str) -> str:
    """Execute ``script`` with node and return stdout (skip when node is absent).

    The UI fixes are plain browser code, so the strongest cheap evidence is to
    execute the *shipped* function text against a stubbed environment instead
    of only grepping for it.
    """
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS behaviour check")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# u29 — live-dashboard: null canvas context must not stall the particle loop
# ---------------------------------------------------------------------------


def test_live_dashboard_particle_loop_resets_raf_on_missing_context():
    block = _slice(_html(LIVE_DASHBOARD), "function animLoop(now)", "// ─")
    # Guard must clear the pending-frame handle before returning, otherwise
    # rafId stays truthy and spawnParticle() never schedules another frame.
    assert re.search(
        r"if \(!pCtx \|\| !pCanvas\) \{ rafId = null; return; \}",
        block,
    ), block
    assert block.index("rafId = null") < block.index("return;")


def test_live_dashboard_anim_loop_is_restartable_after_missing_context():
    """Runs the shipped ``animLoop`` against a null context (red-before: rafId 7)."""
    block = _slice(_html(LIVE_DASHBOARD), "function animLoop(now) {", "function initGraph()")
    script = "\n".join([
        "let pCanvas = { width: 10, height: 10 };",
        "let pCtx = null;",
        "let rafId = 7;",
        "const particles = [];",
        "const cy = null;",
        block,
        "animLoop(0);",
        "console.log(String(rafId));",
    ])
    assert _run_node(script) == "null"


# ---------------------------------------------------------------------------
# u24 / #1593 — fleet-ui: credentials are memory-only (no browser storage)
# ---------------------------------------------------------------------------


def test_fleet_ui_has_no_browser_storage_for_credentials():
    html = _html(FLEET_UI)
    for forbidden in (r"sessionStorage\s*\.", r"localStorage\s*\.",
                      "TOKEN_KEY", "fleet-admin-token", "fleetWriteToken"):
        assert re.search(forbidden, html) is None, f"{forbidden} would persist the token"
    assert "var adminToken = \"\";" in html
    assert "var writeToken = \"\";" in html


def test_fleet_store_helpers_are_memory_only():
    html = _html(FLEET_UI)
    store_token = _slice(html, "function storeToken(token)", "function dropToken()")
    # A memory assignment cannot fail, so no failure return value is needed.
    assert "adminToken = token || \"\";" in store_token
    assert "return true;" in store_token
    assert "setStatus(" not in store_token

    store_write = _slice(html, "function storeWriteToken(token)", "function dropWriteToken()")
    assert "writeToken = token || \"\";" in store_write
    assert "return true;" in store_write
    assert "setStatus(" not in store_write


def test_fleet_save_token_clears_the_input_and_says_memory_only():
    html = _html(FLEET_UI)
    save_token = _slice(html, "function saveToken()", "function clearToken()")
    assert "storeToken(token);" in save_token
    # Empty field reconnects with the in-memory token instead of erroring.
    assert ": getToken();" in save_token
    assert "nodes.tokenInput.value = \"\";" in save_token
    assert "nur im Speicher dieser Seite" in save_token

    save_write = _slice(html, "function saveWriteToken()", "function clearWriteToken()")
    assert "storeWriteToken(token);" in save_write
    # Audit #1593 fix: empty field mirrors saveToken() and keeps the token held
    # in memory instead of silently dropping it.
    assert ": getWriteToken();" in save_write
    assert "nodes.writeTokenInput.value = \"\";" in save_write
    assert "nur im Speicher dieser Seite" in save_write


def test_fleet_save_write_token_falls_back_to_memory():
    """Runs the shipped ``saveWriteToken``: empty field must not drop the token."""
    html = _html(FLEET_UI)
    save_write = _slice(html, "function saveWriteToken()", "function clearWriteToken()")
    script = "\n".join([
        "var writeToken = \"\";",
        "const status = [];",
        "const nodes = { writeTokenInput: { value: \"\" } };",
        "function setStatus(text) { status.push(text); }",
        _slice(html, "function getWriteToken()", "function apiRequest("),
        save_write,
        "storeWriteToken('wt-kept');",
        "saveWriteToken();",
        "const kept = getWriteToken();",
        "const keptStatus = status[status.length - 1];",
        "dropWriteToken();",
        "saveWriteToken();",
        "console.log(JSON.stringify({",
        "  kept: kept,",
        "  keptStatus: keptStatus,",
        "  empty: getWriteToken(),",
        "  lastStatus: status[status.length - 1],",
        "}));",
    ])
    result = json.loads(_run_node(script))
    assert result["kept"] == "wt-kept", result
    assert "nur im Speicher dieser Seite" in result["keptStatus"]
    assert result["empty"] == ""
    assert "darf nicht leer" in result["lastStatus"]


def test_fleet_token_roundtrip_is_memory_only_on_reload():
    """Executes the shipped store/drop helpers: reload == fresh memory."""
    html = _html(FLEET_UI)
    script = "\n".join([
        "var adminToken = \"\";",
        "var writeToken = \"\";",
        _slice(html, "function getToken()", "function authHeaders()"),
        _slice(html, "function getWriteToken()", "function apiRequest("),
        "const before = [getToken(), getWriteToken()];",
        "storeToken(' abc '); storeWriteToken('wt');",
        "const stored = [getToken(), getWriteToken()];",
        "dropToken(); dropWriteToken();",
        "const after = [getToken(), getWriteToken()];",
        "console.log(JSON.stringify({ before, stored, after }));",
    ])
    result = json.loads(_run_node(script))
    assert result == {"before": ["", ""], "stored": [" abc ", "wt"], "after": ["", ""]}


# ---------------------------------------------------------------------------
# u25 — fleet-ui: a failed poll keeps the last good table + error banner
# ---------------------------------------------------------------------------


def test_fleet_list_error_banner_exists():
    html = _html(FLEET_UI)
    assert re.search(
        r'<p id="list-error" class="banner" role="alert" hidden></p>', html)
    assert "listError: document.getElementById(\"list-error\")" in html
    assert re.search(r"\.banner\[hidden\] \{ display: none; \}", html)


def test_fleet_failed_poll_keeps_table_and_shows_banner():
    block = _slice(_html(FLEET_UI), "pollBusy = true;", "function findInstance(")
    # The failure paths must never wipe the table (that is what a missing
    # token does via renderNoToken() before the request is sent).
    assert "renderNoToken()" not in block
    assert "clearChildren(nodes.tableBody)" not in block
    assert block.count("showListError(") == 2  # !res.ok and network rejection
    assert "if (!instances.length) {" in block
    # A successful poll clears the banner before rendering the fresh snapshot.
    assert block.index("clearListError();") < block.index("var doc =")


# ---------------------------------------------------------------------------
# u26 — admin-ui: corrupt help state is clamped to 0/1/2
# ---------------------------------------------------------------------------


def test_admin_help_state_is_clamped_before_use():
    html = _html(ADMIN_UI)
    assert "parseInt(localStorage.getItem('agent-meta-help-state') || '0')" not in html
    block = _slice(html, "let helpState = 0;", "const toggleContainer")
    assert "parseInt(localStorage.getItem('agent-meta-help-state'), 10)" in block
    assert "if (storedHelpState === 1 || storedHelpState === 2) helpState = storedHelpState;" in block
    assert "catch { helpState = 0; }" in block


def test_admin_help_state_clamp_is_behavioural():
    """Executes the shipped init block for corrupt/stale stored values."""
    html = _html(ADMIN_UI)
    start = html.index("let helpState = 0;")
    block = html[start:html.index("const toggleContainer", start)]
    for stored, expected in (
        ("'abc'", "0"),   # corrupt → NaN before the fix (red-before)
        ("null", "0"),
        ("'99'", "0"),    # out of range
        ("'1'", "1"),
        ("'2'", "2"),
    ):
        script = (
            f"const localStorage = {{ getItem: () => {stored} }};\n"
            f"{block}\nconsole.log(String(helpState));"
        )
        assert _run_node(script) == expected, stored


def test_admin_help_state_click_is_clamped_and_storage_safe():
    html = _html(ADMIN_UI)
    block = _slice(html, "const nextState = parseInt(e.target.dataset.state, 10);",
                   "renderHelp();")
    assert "nextState === 1 || nextState === 2 ? nextState : 0" in block
    assert "try { localStorage.setItem(" in block


# ---------------------------------------------------------------------------
# u10 — admin-ui: icon-only buttons need an accessible name
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("snippet", [
    '"aria-label": `Delete environment variable ${name}`, title: `Delete environment variable ${name}`',
    '"aria-label": `Delete test environment ${name}`,',
    '"aria-label": "Refresh models.dev catalog", title: "Refresh models.dev catalog"',
])
def test_admin_icon_only_buttons_have_accessible_names(snippet):
    assert snippet in _html(ADMIN_UI)


def test_admin_icon_only_buttons_stay_icon_only():
    html = _html(ADMIN_UI)
    # The three fixed buttons carry a glyph only — the name comes from
    # aria-label/title, so no visible text was duplicated.
    for anchor, glyph in (
        ('"aria-label": `Delete environment variable ${name}`', '["×"]'),
        ('"aria-label": "Refresh models.dev catalog"', '["↻"]'),
    ):
        line = next(l for l in html.splitlines() if anchor in l)
        assert glyph in line


def test_admin_no_unnamed_icon_only_button_left():
    """Regression sweep (u10): every glyph-only ``el("button")`` is named."""
    html = _html(ADMIN_UI)
    glyph_button = re.compile(r'\},\s*\["([^\w\s]{1,3})"\]\s*\)+')
    unnamed = []
    for match in glyph_button.finditer(html):
        head = html.rfind('el("button"', max(0, match.start() - 900), match.start())
        if head == -1:
            continue  # not an el("button") content array
        attrs = html[head:match.start()]
        if "aria-label" not in attrs and "title" not in attrs:
            unnamed.append((html[:match.start()].count("\n") + 1, match.group(1)))
    assert unnamed == []


# ---------------------------------------------------------------------------
# u22 — admin-ui: tier-mapping inputs need a programmatic name
# ---------------------------------------------------------------------------


def test_admin_tier_mapping_inputs_have_aria_labels():
    html = _html(ADMIN_UI)
    line = next(l for l in html.splitlines() if "class: `tier-input-${t}`" in l)
    assert '"aria-label": `${provDisplayName} ${t} tier model`' in line


# ---------------------------------------------------------------------------
# s16 — fleet-server: timeout message derives from DASHBOARD_WAIT
# ---------------------------------------------------------------------------


def test_fleet_command_timeout_message_derives_from_constant():
    source = FLEET_SERVER_PATH.read_text(encoding="utf-8")
    assert 'f"no result within {DASHBOARD_WAIT:g} s"' in source
    assert "no result within 20 s" not in source
    # Distinct semantics stay separate constants (pinned by their own tests).
    assert "POLL_MAX_WAIT, POLL_BATCH, DASHBOARD_WAIT = 25.0, 4, 20.0" in source


# ---------------------------------------------------------------------------
# s11 — admin-server: missing project config is an HTTP error, not a 200 body
# ---------------------------------------------------------------------------


class _FakeConfigManager:
    def __init__(self, payload):
        self.payload = payload

    def read(self, key):  # noqa: ARG002 - mirror ConfigManager.read
        return self.payload


def _bare_handler(monkeypatch, config_manager):
    admin_server = _load_admin_server()
    cls = admin_server.AdminRequestHandler
    handler = cls.__new__(cls)
    monkeypatch.setattr(cls, "config_manager", config_manager, raising=False)
    replies: list[tuple[dict, int]] = []
    handler._send_json = lambda payload, status=200, extra_headers=None: replies.append(
        (payload, status))
    return admin_server, handler, replies


def test_delete_environment_missing_config_raises(monkeypatch):
    admin_server, handler, replies = _bare_handler(monkeypatch, _FakeConfigManager(None))
    with pytest.raises(admin_server._ProjectConfigMissingError, match="project config not found"):
        handler._delete_environment("FOO")
    assert replies == []


def test_delete_environment_route_reports_500(monkeypatch):
    admin_server, handler, replies = _bare_handler(monkeypatch, _FakeConfigManager(None))
    handler._route_delete_environment("FOO")
    assert replies == [(
        {"error": "project_config_missing", "message": "project config not found"}, 500)]


# ---------------------------------------------------------------------------
# S42 — viz-server: import failure is logged with type/message/location
# ---------------------------------------------------------------------------


def test_viz_server_logs_import_failure_to_stderr(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "viz-server.py").write_text(VIZ_SERVER_PATH.read_text(encoding="utf-8"),
                                           encoding="utf-8")
    (scripts / "admin-server.py").write_text(
        'raise ImportError("synthetic import failure")\n', encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(scripts / "viz-server.py"), "status"],
        capture_output=True, text=True, timeout=60,
    )

    assert proc.returncode != 0
    assert "ImportError" in proc.stderr, proc.stderr
    assert "synthetic import failure" in proc.stderr, proc.stderr
    # Location: the traceback points at the failing module.
    assert "admin-server.py" in proc.stderr
    assert "Traceback (most recent call last)" in proc.stderr


# ---------------------------------------------------------------------------
# Embedded scripts still parse
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", [ADMIN_UI, FLEET_UI, LIVE_DASHBOARD],
                         ids=["admin-ui", "fleet-ui", "live-dashboard"])
def test_embedded_scripts_parse_with_node(path, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", _html(path), re.S)
    assert scripts
    for i, source in enumerate(scripts):
        script_file = tmp_path / f"{path.stem}_script_{i}.js"
        script_file.write_text(source, encoding="utf-8")
        proc = subprocess.run([node, "--check", str(script_file)],
                              capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, f"script {i} failed node --check:\n{proc.stderr}"
