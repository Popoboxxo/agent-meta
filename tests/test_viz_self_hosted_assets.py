"""Self-hosted viz front-end assets — no CDN in the generated pages.

The generated viz pages (``docs/ui/agent-graph.html`` and the HTML report of
``scripts/viz-report.py``) used to load Mermaid — and D3 in the report — from
``cdn.jsdelivr.net``/``d3js.org``. That made an internal architecture page
depend on a third-party origin, and the strict CSP had to allow that origin.

Now both libraries are vendored under ``docs/ui/vendor/`` and served locally:

* the pages reference ``vendor/<file>`` relatively,
* the CSP is ``script-src 'self'`` plus the ``sha256`` hash of each inline
  block (no CDN origin, no ``'unsafe-inline'``),
* ``scripts/lib/viz.copy_viz_assets`` places the files beside the generated
  page, and ``viz-report.py`` aliases ``/vendor/`` for the served page.

``docs/ui/vendor/manifest.json`` is the single source of truth for the pinned
versions; this module recomputes every recorded hash from the checked-in bytes.
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = REPO_ROOT / "docs" / "ui"
VENDOR_DIR = UI_DIR / "vendor"
MANIFEST = VENDOR_DIR / "manifest.json"
VIZ_REPORT = REPO_ROOT / "scripts" / "viz-report.py"

SCRIPT_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.S)
CSP_RE = re.compile(
    r'<meta\s+http-equiv="Content-Security-Policy"\s+content="(?P<csp>[^"]*)"\s*/?>'
)
EXTERNAL_ORIGIN_RE = re.compile(r"https?://")


def _load_viz_report():
    spec = importlib.util.spec_from_file_location("viz_report_selfhost", VIZ_REPORT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _agents() -> dict:
    return {
        "orchestrator": {
            "tier": "required",
            "description": "entry",
            "model": "",
            "models_by_provider": {},
            "memory": "",
            "children": ["developer"],
        },
        "developer": {
            "tier": "optional",
            "description": "impl",
            "model": "",
            "models_by_provider": {},
            "memory": "",
            "children": [],
        },
    }


def _events() -> list[dict]:
    return [
        {"ts": "2026-01-01T00:00:00Z", "event": "session_start", "payload": {"task": "t"}},
        {"ts": "2026-01-01T00:00:01Z", "event": "agent_start", "agent": "developer"},
        {"ts": "2026-01-01T00:00:05Z", "event": "agent_end", "agent": "developer",
         "payload": {"status": "done"}},
    ]


def _page() -> str:
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib import viz

    return viz.render_interactive_html(_agents(), {})


def _report() -> str:
    return _load_viz_report().render_html(_events())


def _script_srcs(html: str) -> list[str]:
    return [
        match.group(1)
        for match in re.finditer(r"<script[^>]*\bsrc=\"([^\"]+)\"", html)
    ]


def _inline_hashes(html: str) -> set[str]:
    hashes = set()
    for match in SCRIPT_RE.finditer(html):
        if re.search(r"\bsrc\s*=", match.group("attrs")):
            continue
        digest = hashlib.sha256(match.group("body").encode("utf-8")).digest()
        hashes.add("'sha256-" + base64.b64encode(digest).decode("ascii") + "'")
    return hashes


def _csp(html: str) -> str:
    return CSP_RE.search(html).group("csp")


def _script_src_directive(html: str) -> str:
    return next(
        part for part in _csp(html).split(";") if part.strip().startswith("script-src")
    )


# ---------------------------------------------------------------------------
# Generated interactive page (docs/ui/agent-graph.html)
# ---------------------------------------------------------------------------


def test_interactive_page_loads_only_the_vendored_mermaid():
    srcs = _script_srcs(_page())
    assert srcs == ["vendor/mermaid-10.9.8.min.js"], srcs
    assert (UI_DIR / srcs[0]).is_file(), "the referenced vendor file is missing"


def test_interactive_page_has_no_external_origin_at_all():
    html = _page()
    assert EXTERNAL_ORIGIN_RE.search(html) is None
    assert "cdn.jsdelivr.net" not in html and "unpkg" not in html


def test_interactive_page_csp_allows_self_and_the_inline_hash_only():
    html = _page()
    script_src = _script_src_directive(html)
    assert "'self'" in script_src
    assert set(re.findall(r"'sha256-[^']+'", script_src)) == _inline_hashes(html)
    assert "'unsafe-inline'" not in script_src
    assert "'unsafe-eval'" not in _csp(html)
    assert re.search(r"https?://", _csp(html)) is None
    assert "default-src 'none'" in _csp(html)


def test_interactive_page_keeps_mermaid_strict_without_html_labels():
    html = _page()
    assert "securityLevel: 'strict'" in html
    assert "securityLevel: 'loose'" not in html
    assert "htmlLabels: false" in html
    assert "htmlLabels: true" not in html


def test_checked_in_page_embeds_the_generator_script_verbatim():
    """The committed page must not drift from ``viz.py`` (review R1).

    ``docs/ui/agent-graph.html`` is a checked-in build product. Its inline block
    is the generator's ``INTERACTIVE_PAGE_SCRIPT`` constant, and the CSP hash is
    derived from exactly those bytes — a hand edit on either side fails here.
    """
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib import viz

    html = (UI_DIR / "agent-graph.html").read_text(encoding="utf-8")
    blocks = [m for m in SCRIPT_RE.finditer(html) if "src=" not in m.group("attrs")]
    assert len(blocks) == 1, f"expected one inline block, got {len(blocks)}"
    assert blocks[0].group("body") == viz.INTERACTIVE_PAGE_SCRIPT
    assert _inline_hashes(html) == {viz.inline_script_hash(viz.INTERACTIVE_PAGE_SCRIPT)}
    assert _script_src_directive(html).split() == [
        "script-src", "'self'", viz.inline_script_hash(viz.INTERACTIVE_PAGE_SCRIPT),
    ]


# ---------------------------------------------------------------------------
# HTML report (scripts/viz-report.py)
# ---------------------------------------------------------------------------


def test_report_loads_mermaid_and_d3_from_the_vendor_directory():
    srcs = _script_srcs(_report())
    assert srcs == ["vendor/mermaid-10.9.8.min.js", "vendor/d3-7.9.0.min.js"], srcs
    for src in srcs:
        assert (UI_DIR / src).is_file(), f"{src} is missing on disk"


def test_report_has_no_external_origin_at_all():
    html = _report()
    assert EXTERNAL_ORIGIN_RE.search(html) is None
    assert "cdn.jsdelivr.net" not in html
    assert "d3js.org" not in html


def test_report_csp_allows_self_and_the_inline_hashes_only():
    html = _report()
    script_src = _script_src_directive(html)
    assert "'self'" in script_src
    assert set(re.findall(r"'sha256-[^']+'", script_src)) == _inline_hashes(html)
    assert "'unsafe-inline'" not in script_src
    assert "'unsafe-eval'" not in _csp(html)
    assert re.search(r"https?://", _csp(html)) is None
    assert "default-src 'none'" in _csp(html)


def test_report_keeps_mermaid_strict_without_html_labels():
    html = _report()
    assert "securityLevel: 'strict'" in html
    assert "htmlLabels: false" in html
    assert "htmlLabels: true" not in html


# ---------------------------------------------------------------------------
# Vendored bytes and provenance
# ---------------------------------------------------------------------------


def _format_asset(name: str) -> dict:
    assets = json.loads(MANIFEST.read_text(encoding="utf-8"))["assets"]
    return next(asset for asset in assets if asset["name"] == name)


@pytest.mark.parametrize("name", ["mermaid", "d3"])
def test_manifest_hashes_match_the_vendored_bytes(name):
    asset = _format_asset(name)
    data = (VENDOR_DIR / asset["file"]).read_bytes()
    assert len(data) == asset["bytes"]
    assert hashlib.sha256(data).hexdigest() == asset["sha256"]
    assert "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode("ascii") \
        == asset["sha384"]


def test_every_vendored_asset_is_referenced_and_present():
    assets = json.loads(MANIFEST.read_text(encoding="utf-8"))["assets"]
    referenced = set(_script_srcs(_page())) | set(_script_srcs(_report()))
    for asset in assets:
        assert (VENDOR_DIR / asset["file"]).is_file()
        assert f"vendor/{asset['file']}" in referenced, asset["file"]
        assert asset["version"] in asset["file"], "file name must carry the pinned version"


# ---------------------------------------------------------------------------
# Materialisation and serving
# ---------------------------------------------------------------------------


def test_copy_viz_assets_places_the_builds_and_their_metadata(tmp_path):
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib import viz

    target = tmp_path / "vendor"
    written = viz.copy_viz_assets(target)
    expected = {asset["file"] for asset in viz.load_viz_assets()}
    expected |= set(viz.VIZ_ASSET_METADATA)
    assert {path.name for path in written} == expected
    for path in written:
        assert path.is_file()
    # R2: the licence notice and the re-pinning facts travel with the bytes.
    for name in (viz.VIZ_ASSET_NOTICE, viz.VIZ_ASSET_MANIFEST):
        assert (target / name).read_bytes() == (VENDOR_DIR / name).read_bytes()
    # Idempotent: a second run must not fail or duplicate.
    assert len(viz.copy_viz_assets(target)) == len(written)


def test_copy_viz_assets_fails_before_copying_when_the_notice_is_missing(tmp_path):
    """R2: the bytes never ship without their licence notice."""
    if str(REPO_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib import viz
    from lib.io import SyncError

    source = tmp_path / "src"
    source.mkdir()
    (source / "a.js").write_text("// build\n", encoding="utf-8")
    (source / viz.VIZ_ASSET_MANIFEST).write_text(
        json.dumps({"assets": [{"name": "a", "file": "a.js"}]}), encoding="utf-8")

    target = tmp_path / "vendor"
    with pytest.raises(SyncError, match="NOTICE.txt"):
        viz.copy_viz_assets(target, source)
    assert not target.exists(), "nothing may be copied before the pre-check passes"


def test_write_html_report_copies_the_assets_beside_the_report(tmp_path):
    module = _load_viz_report()
    report_path = tmp_path / "nested" / "report.html"
    module.write_html_report(report_path, module.render_html(_events()))
    html = report_path.read_text(encoding="utf-8")
    for src in _script_srcs(html):
        assert (report_path.parent / src).is_file(), f"{src} not copied next to the report"
    # R2: provenance and attribution are materialised with the report too.
    vendor = report_path.parent / "vendor"
    for name in ("manifest.json", "NOTICE.txt"):
        assert (vendor / name).is_file(), f"{name} missing beside the report"


def test_write_html_report_does_not_write_html_when_the_copy_fails(tmp_path, monkeypatch):
    """R4: a failed asset copy must not leave a broken report behind."""
    module = _load_viz_report()
    if str(REPO_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from lib.io import SyncError

    def _fail(*_args, **_kwargs):
        raise SyncError("vendored assets unreadable")

    monkeypatch.setattr(module, "copy_viz_assets", _fail)
    report_path = tmp_path / "report.html"
    with pytest.raises(SyncError):
        module.write_html_report(report_path, "<!DOCTYPE html><html></html>")
    assert not report_path.exists(), "HTML must not be written before the assets exist"
    assert not (tmp_path / "vendor").exists()


def test_vendored_file_whitelist_warns_when_the_manifest_is_unreadable(monkeypatch):
    """R3: a degraded whitelist is logged, not silently returned."""
    module = _load_viz_report()
    from lib.io import SyncError

    warnings: list[str] = []

    class _Log:
        def warn(self, msg: str) -> None:
            warnings.append(msg)

    def _fail(*_args, **_kwargs):
        raise SyncError("vendored viz assets missing: /nowhere/manifest.json")

    monkeypatch.setattr(module, "load_viz_assets", _fail)
    assert module._vendored_file_whitelist(_Log()) == set()
    assert len(warnings) == 1
    assert "/vendor/" in warnings[0]
    assert "404" in warnings[0]
    assert "manifest.json" in warnings[0]


def test_vendored_file_whitelist_lists_the_manifest_files():
    module = _load_viz_report()
    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))["assets"]
    expected = {asset["file"] for asset in entries}
    assert module._vendored_file_whitelist(_ServerLogStub()) == expected


class _ServerLogStub:
    def warn(self, msg: str) -> None:  # pragma: no cover - only on failure
        raise AssertionError(f"unexpected warning: {msg}")


def test_server_serves_the_vendored_assets_and_nothing_else():
    from _viz_report_server import viz_report_server

    with viz_report_server(REPO_ROOT) as base:
        with urlopen(f"{base}/vendor/mermaid-10.9.8.min.js", timeout=10) as response:
            assert response.status == 200
            assert "javascript" in response.headers["Content-Type"]
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            body = response.read()
        assert body == (VENDOR_DIR / "mermaid-10.9.8.min.js").read_bytes()

        for path in (
            "/vendor/does-not-exist.js",
            "/vendor/../scripts/sync.py",
            "/vendor/%2e%2e/manifest.json",
            "/vendor/manifest.json",
        ):
            with pytest.raises(HTTPError) as excinfo:
                urlopen(f"{base}{path}", timeout=10)
            assert excinfo.value.code == 404, path
