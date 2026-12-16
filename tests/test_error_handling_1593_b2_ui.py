"""Issue #1593 Batch 2, WP-F: UI error-handling findings in admin/fleet UI.

Structural pins for the five error-handling fixes in docs/ui/admin-ui.html
and docs/ui/fleet-ui.html. Also syntax-checks every embedded <script> block
with ``node --check`` when node is available.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN_UI = REPO_ROOT / "docs" / "ui" / "admin-ui.html"
FLEET_UI = REPO_ROOT / "docs" / "ui" / "fleet-ui.html"


def _html(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    return text[i:j]


# ---------------------------------------------------------------------------
# Finding 1 — loadProject must not mask errors as {}
# ---------------------------------------------------------------------------


def test_load_project_surfaces_error_instead_of_returning_empty_object():
    block = _slice(
        _html(ADMIN_UI),
        "async function loadProject()",
        "/** Save one top-level section",
    )
    assert "catch (err)" in block
    assert "toast(`Failed to load project config: ${err.message}`, \"error\")" in block
    assert "throw err;" in block
    assert "return {}" not in block


# ---------------------------------------------------------------------------
# Finding 2 — saveProjectSections reports partial failure and rethrows
# ---------------------------------------------------------------------------


def test_save_project_sections_reports_partial_progress_on_failure():
    block = _slice(
        _html(ADMIN_UI),
        "async function saveProjectSections(",
        "/* ====",
    )
    assert "catch (err)" in block
    assert "saved.length" in block and "entries.length" in block
    assert "toast(msg, \"error\")" in block
    assert "var(--accent-red)" in block
    assert "throw err;" in block
    # Success toast stays after the loop (only when every section saved).
    assert block.index("await saveProjectSection(") < block.index('"All sections saved"')


# ---------------------------------------------------------------------------
# Finding 3 — clipboard copy promise must have a catch handler
# ---------------------------------------------------------------------------


def test_clipboard_copy_failure_is_surfaced():
    html = _html(ADMIN_UI)
    start = html.index('navigator.clipboard.writeText(scripts[active] || "")')
    block = html[start - 200:start + 500]
    assert re.search(
        r"navigator\.clipboard\.writeText\(scripts\[active\] \|\| \"\"\)"
        r"\.then\(\(\) => toast\(\"Copied!\", \"success\"\)\)\s*"
        r"\.catch\(\(err\) => toast\(`Copy failed: \$\{err\.message \|\| err\}`, \"error\"\)\);",
        block,
    )


# ---------------------------------------------------------------------------
# Finding 4 — confirmDestructive awaits onConfirm with try/catch
# ---------------------------------------------------------------------------


def test_confirm_destructive_surfaces_on_confirm_rejection():
    block = _slice(
        _html(ADMIN_UI),
        "function confirmDestructive(",
        'document.getElementById("modal-close")',
    )
    assert "await onConfirm();" in block
    assert "catch (err)" in block
    assert "toast(`Action failed: ${err.message || err}`, \"error\")" in block


# ---------------------------------------------------------------------------
# Finding 5 — fleet-ui detailBusy must not silently swallow clicks
# ---------------------------------------------------------------------------


def test_fleet_detail_busy_gives_feedback_and_disables_buttons():
    html = _html(FLEET_UI)
    assert re.search(r"function setDetailBusy\(busy\)\s*\{", html)
    helper = _slice(html, "function setDetailBusy(busy)", "function loadLogs()")
    assert "nodes.logsLoad.disabled = busy;" in helper
    assert "nodes.configLoad.disabled = busy;" in helper
    assert "detailBusy = busy;" in helper

    block = _slice(html, "function loadLogs()", "function setSyncOutput(")
    assert "if (!selectedId || detailBusy)" not in block
    assert "setDetailBusy(true)" in block
    assert "setDetailBusy(false)" in block
    assert block.count("Bitte warten") >= 2
    assert "Keine Instanz ausgewählt." in block


# ---------------------------------------------------------------------------
# Embedded scripts parse with node --check
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", [ADMIN_UI, FLEET_UI], ids=["admin-ui", "fleet-ui"])
def test_embedded_scripts_parse_with_node(path, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", _html(path), re.S)
    assert scripts
    for i, source in enumerate(scripts):
        script_file = tmp_path / f"{path.stem}_script_{i}.js"
        script_file.write_text(source, encoding="utf-8")
        proc = subprocess.run(
            [node, "--check", str(script_file)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, f"script {i} failed node --check:\n{proc.stderr}"
