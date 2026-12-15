"""Issue #1592 (UI-1): accessibility, focus and keyboard pins for admin-ui.html.

The admin UI is a single-file HTML/JS app without a JS test runner. These tests
pin the structural contract of the eight UI-1 fixes (accessible names, focus
retention, keyboard operability, dialog semantics) and parse the embedded
script blocks with ``node --check`` when node is available.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"


def _html() -> str:
    return ADMIN_UI.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


# ---------------------------------------------------------------------------
# Finding 1 — viewProjectRouting table controls need accessible names
# ---------------------------------------------------------------------------


def test_f1_routing_controls_have_aria_labels_with_role_name():
    block = _slice(
        _html(),
        "async function viewProjectRouting()",
        "async function viewProjectReleaseChecklist()",
    )
    for label in ("Addressability", "Size class", "Priority", "Direct dispatch"):
        pattern = r'"aria-label":\s*`' + re.escape(label) + r" — \$\{name\}`"
        assert re.search(pattern, block), f"missing aria-label for {label}"


# ---------------------------------------------------------------------------
# Finding 2 — model filter must not rebuild the whole view (focus loss)
# ---------------------------------------------------------------------------


def test_f2_model_filter_updates_table_body_without_full_render():
    block = _slice(
        _html(),
        "function renderModelsDevTable(parent)",
        "// Data loading",
    )
    assert not re.search(r"state\.filterModel\s*=\s*v;\s*render\(\)", block)
    assert re.search(r"state\.filterModel\s*=\s*v;\s*updateRows\(\)", block)
    assert not re.search(r"state\.filterProvider\s*=\s*v;\s*render\(\)", block)
    assert re.search(
        r"state\.filterProvider\s*=\s*v;\s*syncProviderStrip\(\);\s*updateRows\(\)",
        block,
    )
    assert "const updateRows = () =>" in block


# ---------------------------------------------------------------------------
# Finding 3 — makeToggle uses native buttons with aria-pressed
# ---------------------------------------------------------------------------


def test_f3_make_toggle_uses_native_buttons_with_aria_pressed():
    block = _slice(
        _html(),
        "function makeToggle(",
        "const router = new Router();",
    )
    assert re.search(r'el\("button",\s*\{\s*type:\s*"button"', block)
    assert '"aria-pressed"' in block
    assert ".onclick" not in block
    assert 'role: "group"' in block
    assert "setAttribute(\"aria-pressed\"" in block


# ---------------------------------------------------------------------------
# Finding 4 — DelegationCanvas window-bound drag end + keyboard alternative
# ---------------------------------------------------------------------------


def test_f4_delegation_canvas_window_drag_end_and_keyboard_controls():
    block = _slice(_html(), "class DelegationCanvas", "function buildSidebar()")
    assert 'this.canvas.addEventListener("mouseup"' not in block
    assert re.search(r'window\.addEventListener\("mouseup"', block)
    assert re.search(r'window\.addEventListener\("keydown"', block)
    assert re.search(r'window\.addEventListener\("mousemove"', block)
    assert 'el("button", { type: "button"' in block
    assert '"aria-pressed"' in block
    assert 'ev.key === "Escape"' in block
    assert 'addEventListener("click"' in block
    roles_block = _slice(_html(), "async function viewRoles()", "* Views — Skills registry")
    assert "new DelegationCanvas(canvas, roles, kbdControls)" in roles_block


# ---------------------------------------------------------------------------
# Finding 5 — renderOverridePanel relabels buttons, not generic divs
# ---------------------------------------------------------------------------


def test_f5_override_panel_toggle_relabels_buttons():
    block = _slice(
        _html(),
        "function renderOverridePanel(opts)",
        "async function viewProjectPluginOverrides()",
    )
    assert 'querySelectorAll("div")' not in block
    assert re.search(r'querySelectorAll\("button"\)', block)


# ---------------------------------------------------------------------------
# Finding 6 — Knowledge Engine editor keeps focus (no full re-render)
# ---------------------------------------------------------------------------


def test_f6_knowledge_editor_avoids_focus_losing_full_rerender():
    block = _slice(
        _html(),
        "async function viewProjectKnowledgeEngine()",
        "async function viewExport()",
    )
    assert not re.search(r"ke\.enabled\s*=\s*v;\s*render\(", block)
    assert re.search(r"ke\.enabled\s*=\s*v;\s*\}", block)
    assert not re.search(r"ke\.domain\s*=\s*v;\s*render\(", block)
    assert "updateDomainDesc()" in block
    assert "data-ke-focus" in block
    assert re.search(r'render\("preset"\)', block)
    assert re.search(r'render\("engine"\)', block)


# ---------------------------------------------------------------------------
# Finding 7 — Rules matrix keyboard operable + buffered save (no immediate PUT)
# ---------------------------------------------------------------------------


def test_f7_rules_matrix_keyboard_and_buffered_save():
    matrix_block = _slice(
        _html(),
        "const rulesMatrix = el(",
        "wrap.appendChild(rulesMatrix);",
    )
    assert "api.put(" not in matrix_block
    assert 'section: "rules"' not in matrix_block
    assert re.search(r'el\("button",\s*\{\s*type:\s*"button"', matrix_block)
    assert '"aria-pressed"' in matrix_block
    assert "toggleRuleOverride" in matrix_block
    general_block = _slice(
        _html(),
        "async function viewProjectGeneral()",
        "/* ------------------------- Providers & Platforms",
    )
    assert '["rules", projectRules]' in general_block


# ---------------------------------------------------------------------------
# Finding 8 — modal dialog semantics, focus trap, Escape, focus restore
# ---------------------------------------------------------------------------


def test_f8_modal_dialog_semantics_focus_trap_escape_restore():
    html = _html()
    assert re.search(
        r'<div class="modal"[^>]*role="dialog"[^>]*aria-modal="true"'
        r'[^>]*aria-labelledby="modal-title"',
        html,
    )
    assert '<h2 id="modal-title">' in html
    block = _slice(
        html,
        "function showModal(",
        "// Shared destructive-action confirmation",
    )
    assert "modalReturnFocus" in block
    assert "document.activeElement" in block
    assert re.search(r"\.focus\(\)", block)
    assert 'addEventListener("keydown"' in block
    assert 'ev.key === "Escape"' in block
    assert 'ev.key === "Tab"' in block
    hide_block = _slice(block, "function hideModal()", "document.addEventListener(\"keydown\"")
    assert ".focus()" in hide_block


# ---------------------------------------------------------------------------
# Embedded scripts must parse (node --check) when node is available
# ---------------------------------------------------------------------------


def test_embedded_scripts_parse_with_node(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", _html(), re.S)
    assert len(scripts) >= 2
    for i, source in enumerate(scripts):
        script_file = tmp_path / f"admin_ui_script_{i}.mjs"
        script_file.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [node, "--check", str(script_file)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, f"script {i} failed node --check:\n{proc.stderr}"
