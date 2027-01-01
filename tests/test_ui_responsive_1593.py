"""Issue #1593 (#341, #344) + #1594 (#335) — responsive admin UI & language pins.

Structural assertions for the admin UI fixes in ``docs/ui/admin-ui.html``:
the document language is German, the fixed 240px grid and global
``overflow: hidden`` are gone in favour of a responsive layout with breakpoints
at 900px and 600px, inline fixed grids collapse through CSS classes, wide
content scrolls horizontally instead of clipping, and embedded scripts still
parse with ``node --check``.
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


def _css(html: str) -> str:
    start = html.index("<style>")
    end = html.index("</style>", start)
    return html[start:end]


def _rule(css: str, selector: str) -> str:
    """Return the declaration body of the first exact ``selector { ... }``."""
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css, re.S)
    assert match, f"CSS rule not found: {selector}"
    return match.group(1)


def _media_block(css: str, query: str) -> str:
    """Return the balanced body of ``@media (<query>) { ... }``."""
    marker = f"@media ({query}) {{"
    assert marker in css, f"missing media query: {marker}"
    start = css.index(marker) + len(marker)
    depth = 1
    i = start
    while i < len(css) and depth:
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
        i += 1
    assert depth == 0, f"unbalanced braces in {marker}"
    return css[start:i - 1]


# ---------------------------------------------------------------------------
# #1594 / 335 — document language
# ---------------------------------------------------------------------------


def test_html_lang_is_german():
    html = _html()
    assert re.search(r'<html\s+lang="de"\s*>', html)
    assert '<html lang="en">' not in html


# ---------------------------------------------------------------------------
# #1593 / 341 + 344 — layout no longer pins viewport clipping
# ---------------------------------------------------------------------------


def test_no_global_overflow_hidden_and_min_height_layout():
    css = _css(_html())
    html_body = _rule(css, "html, body")
    assert "overflow: hidden" not in html_body
    assert "overflow" not in html_body
    assert "min-height: 100" in html_body

    app = _rule(css, "#app")
    assert "min-height: 100vh" in app
    assert "grid-template-columns: 240px minmax(0, 1fr)" in app
    assert not re.search(r"(?<!min-)height:\s*100vh", app)

    sidebar = _rule(css, "#sidebar")
    assert "position: sticky" in sidebar
    assert "top: 0" in sidebar
    assert "overflow-y: auto" in sidebar

    content = _rule(css, "#content")
    assert "overflow-x: auto" in content
    assert "min-width: 0" in content


def test_responsive_media_queries_exist_and_collapse_layout():
    css = _css(_html())
    media_900 = _media_block(css, "max-width: 900px")
    media_600 = _media_block(css, "max-width: 600px")

    # 900px: single-column app, sidebar becomes a wrapped top bar.
    assert "#app" in media_900
    assert "grid-template-columns: minmax(0, 1fr)" in media_900
    assert "#sidebar" in media_900
    assert "flex-wrap: wrap" in media_900
    assert ".split-pane" in media_900
    assert ".grid-routing" in media_900

    # 600px: tighter padding, single-column panels, wrapped field rows,
    # modal and toast widths constrained to the viewport.
    assert "#content" in media_600 and "padding" in media_600
    assert ".panel-grid" in media_600
    assert "grid-template-columns: minmax(0, 1fr)" in media_600
    assert ".field-row" in media_600
    assert ".grid-two-col" in media_600
    assert ".grid-provider-cards" in media_600
    assert ".modal" in media_600 and "100vw" in media_600
    assert "#toast-container" in media_600 and "max-width" in media_600


def test_inline_fixed_grids_replaced_by_responsive_classes():
    html = _html()
    css = _css(html)

    two_col = _rule(css, ".grid-two-col")
    assert "repeat(auto-fit, minmax(min(320px, 100%), 1fr))" in two_col
    routing = _rule(css, ".grid-routing")
    assert "minmax(0, 3fr)" in routing and "minmax(280px, 2fr)" in routing
    provider = _rule(css, ".grid-provider-cards")
    assert "repeat(auto-fill, minmax(min(320px, 100%), 1fr))" in provider

    # JS uses the classes; no fixed inline grid templates remain.
    assert '"panel grid-two-col"' in html
    assert '"panel grid-routing"' in html
    assert '"grid-provider-cards"' in html
    assert "grid-template-columns:1fr 1fr" not in html
    assert "minmax(320px, 1fr)" not in html
    assert "grid-template-columns:minmax(0,3fr)" not in html


def test_routing_columns_scroll_instead_of_overlapping():      # #1878
    rule = _rule(_css(_html()), ".grid-routing > *")
    assert "min-width: 0" in rule
    assert "overflow-x: auto" in rule


def test_collapse_and_overflow_rules_for_narrow_viewports():
    html = _html()
    css = _css(html)
    media_900 = _media_block(css, "max-width: 900px")
    media_600 = _media_block(css, "max-width: 600px")

    split_pane = _rule(css, ".split-pane")
    assert "220px minmax(0, 1fr)" in split_pane
    assert "grid-template-columns: minmax(0, 1fr)" in media_900

    panel = _rule(css, ".panel")
    assert "overflow-x: auto" in panel
    assert "min-width: 0" in panel

    field_row = _rule(css, ".field-row")
    assert "flex-wrap: wrap" in field_row
    label = _rule(css, ".field-row .field-label")
    assert "min-width: min(160px, 100%)" in label

    # L349: the inert SE-depth slider (and its rules) is gone.
    assert ".se-depth-config" not in css

    panel_grid = _rule(css, ".panel-grid")
    assert "minmax(min(220px, 100%), 1fr)" in panel_grid
    assert ".panel-grid" in media_600

    # Injected help tooltip clamps to the viewport width.
    assert "max-width: calc(100vw - 48px)" in html
    assert "width: min(400px, calc(100vw - 48px))" in html
    assert "width: min(320px, calc(100vw - 48px))" in html


# ---------------------------------------------------------------------------
# Embedded scripts still parse with node --check
# ---------------------------------------------------------------------------


def test_embedded_scripts_parse_with_node(tmp_path: Path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", _html(), re.S)
    assert scripts
    for i, source in enumerate(scripts):
        script_file = tmp_path / f"admin_ui_script_{i}.js"
        script_file.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [node, "--check", str(script_file)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, f"script {i} failed node --check:\n{proc.stderr}"
