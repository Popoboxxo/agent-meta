"""T11 (#1479): event-source badge and empty-state reason in the dashboard.

AC-1479.10: ``#source-badge`` and ``#empty-reason`` exist, are fed from
``state.source`` and are updated before ``if (!hasData) return;`` — otherwise
they are dead exactly in the reported case (empty graph).
AC-1479.11: one DOM test covers both degraded cases, so a JS no-op cannot pass.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _viz_report_server import (  # noqa: E402
    REPO_ROOT,
    http_text,
    link_repo_docs,
    viz_report_server,
    write_source_artefact,
)

_HTML = REPO_ROOT / "docs" / "ui" / "live-dashboard.html"

_HAS_DATA_EXIT = "if (!hasData) return;"


def test_t11_dashboard_markup_order():
    """AC-1479.10: both IDs, read from ``state.source``, updated before the exit."""
    html = _HTML.read_text(encoding="utf-8")

    assert 'id="source-badge"' in html
    assert 'id="empty-reason"' in html
    assert "state.source" in html

    has_data_exit = html.index(_HAS_DATA_EXIT)
    # The update call — not just the helper definition — sits before the return.
    assert html.index("renderSource(state.source)") < has_data_exit
    assert html.index("document.getElementById('source-badge')") < has_data_exit
    assert html.index("document.getElementById('empty-reason')") < has_data_exit

    # D3: the marker belongs to the degraded row only.
    assert html.count("eingeschränkt") == 1
    # A degraded hook resolves to `effective: "mcp"` — the degraded branch must
    # therefore precede the mcp branch, or AC-1479.11's positive case would lie.
    assert html.index("else if (src.degraded)") < html.index("else if (eff === 'mcp')")
    # Resolved value first, configuration only as fallback for elided stubs.
    assert html.index("const eff = src.effective || src.configured;") < has_data_exit

    # All five spec rows are present verbatim.
    for badge in (
        "Quelle: unbekannt",
        "Quelle: hook (eingeschränkt)",
        "Quelle: hook",
        "Quelle: mcp (best-effort)",
        "Quelle: none",
    ):
        assert badge in html
    for reason in (
        "Quelle nicht aufgelöst — Viz nicht aktiv oder noch kein Sync",
        "Kein aktiver Provider mit verifiziertem Hook-Protokoll — Events kommen "
        "nur über `log_viz_event`/CLI",
        "Noch keine Events",
        "Events entstehen nur, wenn der Agent `log_viz_event` aufruft",
        "Event-Erfassung per Konfiguration deaktiviert",
    ):
        assert reason in html


def test_t11_dashboard_served_markup(tmp_path):
    """AC-1479.10: the HTML served by ``/`` carries both fixed IDs."""
    link_repo_docs(tmp_path)
    with viz_report_server(tmp_path) as base:
        status, body = http_text(f"{base}/")
    assert status == 200
    assert 'id="source-badge"' in body
    assert 'id="empty-reason"' in body


@pytest.mark.enable_socket
def test_t11_dashboard_source_states(tmp_path):
    """AC-1479.11: degraded badge, then empty-but-healthy reason in one run."""
    sync_api = pytest.importorskip("playwright.sync_api")
    link_repo_docs(tmp_path)
    with viz_report_server(tmp_path) as base:
        write_source_artefact(
            tmp_path,
            configured="hook",
            effective="mcp",
            degraded=True,
            reason="provider-without-hook-protocol",
        )
        with sync_api.sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch()
            except Exception as exc:  # noqa: BLE001 - browser binary not installed
                pytest.skip(f"chromium unavailable: {exc}")
            try:
                page = browser.new_page()
                page.goto(f"{base}/")
                page.wait_for_function(
                    "document.getElementById('source-badge')"
                    ".textContent.includes('eingeschränkt')",
                    timeout=20000,
                )
                assert "eingeschränkt" in page.locator("#source-badge").inner_text()
                assert "Noch keine Events" not in page.locator("#empty-reason").inner_text()

                # Positive case: same empty graph, resolved hook, not degraded.
                write_source_artefact(
                    tmp_path, configured="hook", effective="hook", degraded=False,
                )
                page.reload()
                page.wait_for_function(
                    "document.getElementById('source-badge')"
                    ".textContent.trim() === 'Quelle: hook'",
                    timeout=20000,
                )
                assert page.locator("#source-badge").is_visible()
                assert not page.locator("#source-badge").inner_text().count("eingeschränkt")
                assert "Noch keine Events" in page.locator("#empty-reason").inner_text()
            finally:
                browser.close()
