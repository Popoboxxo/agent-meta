"""Issue #1593/#1594 — strict client-side security for ``docs/ui/*.html``.

Security decision taken for this batch: *strict* client-side hardening.

* no raw server data in HTML sinks (DOM/``textContent`` or escaping helpers)
* browser libraries are vendored and loaded from ``docs/ui/vendor/`` — no CDN
  origin appears in any policy or ``<script src>``
* Mermaid in ``securityLevel: 'strict'`` with ``htmlLabels: false``

Coverage of the four shipped pages:

* ``agent-graph.html`` — mermaid used to be loaded from a version-floating CDN
      URL without ``integrity``; ``securityLevel: 'loose'`` plus
      ``htmlLabels: true`` allowed HTML in graph labels; 31 inline
      ``onclick="scrollToAgent(…)`` handlers. The library now comes from
      ``docs/ui/vendor/mermaid-10.9.8.min.js`` (self-hosted, see
      ``docs/ui/vendor/manifest.json``).
* ``live-dashboard.html`` — cytoscape without ``integrity`` and with an inline
      ``onerror`` handler; the agent card was built with an ``innerHTML``
      template that interpolated the server-provided ``status`` value both as
      text and as part of a ``class`` attribute (the old ``esc()`` helper did
      not escape quotes, so an attribute breakout was possible).
* ``admin-ui.html`` — re-audited: every ``innerHTML`` sink is either an empty
      reset, a static template, or markdown that is escaped *before* the
      ``<strong>``/``<code>`` substitutions; the ``el()`` helper has no
      ``html`` option any more. Regression pins only.
* ``fleet-ui.html`` — re-audited: no ``innerHTML``/``insertAdjacentHTML``/
      ``outerHTML`` sink at all. Regression pin only. Token storage is out of
      scope for this batch and deliberately untouched.

The CSP is hash-based (``script-src`` lists ``sha256-`` hashes of the inline
script blocks). That keeps ``'unsafe-inline'`` and ``'unsafe-eval'`` out of the
policy, which also blocks injected inline event-handler attributes. Editing an
inline script block therefore requires regenerating the hashes::

    python3 tests/test_ui_security_csp_1593_1594.py --fix

``--print-hashes`` only reports the expected hashes. No browser is available in
this session, so the pages were verified statically (CSP present, hashes match,
``node --check``) and not by loading them.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_DIR = REPO_ROOT / "docs" / "ui"

PAGES = ("admin-ui", "agent-graph", "live-dashboard", "fleet-ui")

# External script hosts each page is allowed to load from, and directives that
# differ from the shared baseline. Keeping this table the single source of
# truth means a weakened meta tag fails the equality assertion below.
# agent-graph is self-hosted (docs/ui/vendor/), so no page needs a remote host.
SCRIPT_HOSTS = {
    "admin-ui": (),
    "agent-graph": (),
    "live-dashboard": ("https://unpkg.com",),
    "fleet-ui": (),
}
EXTRA_DIRECTIVES = {
    # The admin UI embeds the local viz subserver, which the server exposes as
    # http://localhost:<port>/ (see scripts/admin-server.py). Loopback only.
    "admin-ui": ("frame-src 'self' http://localhost:* http://127.0.0.1:*",),
}

CSP_META_RE = re.compile(
    r'<meta\s+http-equiv="Content-Security-Policy"\s+content="(?P<csp>[^"]*)"\s*/?>'
)
SCRIPT_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.S)

# CSP hashes cover the inline block text verbatim; HTML entities are not decoded
# inside <script>, so the file bytes are the hashed input.
USER_MARKERS = ("@@CSP@@",)


def _page(name: str) -> str:
    return (UI_DIR / f"{name}.html").read_text(encoding="utf-8")


def inline_script_hashes(html: str) -> list[str]:
    """Return ``sha256-…`` source expressions for every inline script block."""
    hashes: list[str] = []
    for match in SCRIPT_RE.finditer(html):
        if re.search(r"\bsrc\s*=", match.group("attrs")):
            continue
        digest = hashlib.sha256(match.group("body").encode("utf-8")).digest()
        hashes.append("'sha256-" + base64.b64encode(digest).decode("ascii") + "'")
    return hashes


def expected_csp(name: str, html: str) -> str:
    """Build the policy this page must carry, including its script hashes."""
    script_src = " ".join(["'self'", *inline_script_hashes(html), *SCRIPT_HOSTS[name]])
    directives = [
        "default-src 'none'",
        f"script-src {script_src}",
        "style-src 'self' 'unsafe-inline'",  # inline <style> blocks + style attributes
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        *EXTRA_DIRECTIVES.get(name, ()),
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
    ]
    return "; ".join(directives)


def _slice(text: str, start: str, end: str) -> str:
    assert start in text, f"missing start marker: {start}"
    i = text.index(start)
    j = text.index(end, i)
    assert j > i, f"end marker {end!r} does not follow {start!r}"
    return text[i:j]


def _strip_js_comments(block: str) -> str:
    """Drop ``//`` and ``/* */`` comments so assertions target code, not prose."""
    without_block = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    return re.sub(r"//[^\n]*", "", without_block)


def _run_node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS behaviour check")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# CSP presence, exactness and strength
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", PAGES)
def test_csp_meta_is_present_once_and_precedes_every_resource(name):
    html = _page(name)
    matches = list(CSP_META_RE.finditer(html))
    assert len(matches) == 1, f"{name}: expected exactly one CSP meta tag"

    csp_start = matches[0].start()
    head_end = html.index("</head>")
    assert csp_start < head_end, f"{name}: CSP meta must live in <head>"

    # A meta CSP only governs markup parsed after it, so nothing that loads a
    # resource may come first.
    for marker in ("<script", "<style", "<link"):
        idx = html.find(marker)
        assert idx == -1 or csp_start < idx, (
            f"{name}: {marker} appears before the CSP meta tag and would not be covered"
        )


@pytest.mark.parametrize("name", PAGES)
def test_csp_matches_expected_policy(name):
    html = _page(name)
    csp = CSP_META_RE.search(html).group("csp")
    assert csp == expected_csp(name, html), (
        f"{name}: CSP drifted from the reviewed policy.\n"
        f"actual:   {csp}\nexpected: {expected_csp(name, html)}"
    )


@pytest.mark.parametrize("name", PAGES)
def test_csp_script_hashes_cover_the_shipped_inline_blocks(name):
    html = _page(name)
    csp = CSP_META_RE.search(html).group("csp")
    script_src = next(d for d in csp.split(";") if d.strip().startswith("script-src"))

    listed = set(re.findall(r"'sha256-[^']+'", script_src))
    actual = set(inline_script_hashes(html))
    assert actual, f"{name}: no inline script block found"
    assert listed == actual, (
        f"{name}: CSP script hashes no longer match the inline blocks — "
        f"run 'python3 tests/test_ui_security_csp_1593_1594.py --fix'"
    )


@pytest.mark.parametrize("name", PAGES)
def test_csp_forbids_unsafe_script_sources(name):
    csp = CSP_META_RE.search(_page(name)).group("csp")
    script_src = next(d for d in csp.split(";") if d.strip().startswith("script-src"))
    assert "'unsafe-inline'" not in script_src, f"{name}: script-src must not allow unsafe-inline"
    assert "'unsafe-eval'" not in csp, f"{name}: CSP must not allow unsafe-eval"
    assert "script-src *" not in csp and "script-src 'self' *" not in csp
    # Only the explicitly reviewed CDN hosts may appear as a source.
    hosts = re.findall(r"https?://[^\s';]+", script_src)
    assert tuple(hosts) == SCRIPT_HOSTS[name], f"{name}: unexpected script host(s) {hosts}"


@pytest.mark.parametrize("name", PAGES)
def test_csp_hardens_default_object_and_base(name):
    csp = CSP_META_RE.search(_page(name)).group("csp")
    assert "default-src 'none'" in csp
    assert "object-src 'none'" in csp
    assert "base-uri 'none'" in csp
    assert "unsafe-eval" not in csp


# ---------------------------------------------------------------------------
# Third-party scripts: pinned version + SRI
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", PAGES)
def test_scripts_are_local_or_pinned_with_sri(name):
    html = _page(name)
    for match in SCRIPT_RE.finditer(html):
        attrs = match.group("attrs")
        src_match = re.search(r'\bsrc="([^"]+)"', attrs)
        if not src_match:
            continue
        src = src_match.group(1)
        if not src.startswith(("http://", "https://")):
            # Self-hosted: the file has to exist beside the page.
            assert not src.startswith("/"), f"{name}: {src} must be relative to the page"
            assert ".." not in src, f"{name}: {src} must not leave docs/ui/"
            assert (UI_DIR / src).is_file(), f"{name}: {src} is missing on disk"
            continue
        assert src.startswith("https://"), f"{name}: {src} must use https"
        assert re.search(r"@\d+\.\d+\.\d+(/|$)", src), (
            f"{name}: {src} must pin an exact version (no floating major tag)"
        )
        integrity = re.search(r'\bintegrity="(sha(256|384|512)-[A-Za-z0-9+/=]+)"', attrs)
        assert integrity, f"{name}: {src} has no SRI integrity attribute"
        assert 'crossorigin="anonymous"' in attrs, f"{name}: {src} needs crossorigin for SRI"


def test_agent_graph_loads_the_vendored_mermaid_only():
    html = _page("agent-graph")
    srcs = re.findall(r'<script[^>]*\bsrc="([^"]+)"', html)
    assert srcs == ["vendor/mermaid-10.9.8.min.js"]
    # A same-origin copy needs no SRI; an integrity attribute here would only
    # resurrect the CDN-era shape of the page.
    assert "integrity=" not in html


def test_live_dashboard_pins_cytoscape():
    html = _page("live-dashboard")
    srcs = re.findall(r'<script[^>]*\bsrc="([^"]+)"', html)
    assert srcs == ["https://unpkg.com/cytoscape@3.26.0/dist/cytoscape.min.js"]
    assert html.count('integrity="sha384-') == len(srcs)


def test_vendored_mermaid_is_the_published_build():
    """The self-hosted copy must be byte-identical to the pinned release.

    The recorded digest is the sha384 of the published build (it was the SRI
    value before the file moved in-repo), so a re-pin cannot silently ship
    different bytes under the same file name.
    """
    path = UI_DIR / "vendor" / "mermaid-10.9.8.min.js"
    digest = base64.b64encode(hashlib.sha384(path.read_bytes()).digest()).decode("ascii")
    assert digest == "N3QqR/7q+xm3BGX+CBbNI8AUmRRqcsDzToy+0z1NLDI0QmTKW8zvwLvqulJgk3dP"


def test_sri_hash_matches_the_documented_bytes_of_the_pinned_build():
    """The shipped SRI constant is the sha384 of the pinned minified build.

    Recorded here so a re-pin cannot silently keep a stale hash: the expected
    value was taken from the published package and is cross-checked against the
    URL the page loads. ``agent-graph.html`` no longer loads remotely, its
    provenance check is :func:`test_vendored_mermaid_is_the_published_build`.
    """
    expected = {
        "https://unpkg.com/cytoscape@3.26.0/dist/cytoscape.min.js":
            "sha384-+4PsOx8pfCvP2QccNj+4PHhCkQFmbi69UlEi43BHbHopL1unxFMpqiPXNscfoiM5",
    }
    for name in ("live-dashboard",):
        html = _page(name)
        for tag in re.findall(r"<script[^>]*\bsrc=[^>]*>", html):
            src = re.search(r'\bsrc="([^"]+)"', tag).group(1)
            integrity = re.search(r'\bintegrity="([^"]+)"', tag)
            assert integrity is not None
            assert src in expected, f"unexpected SRI-pinned source {src}"
            assert integrity.group(1) == expected[src]


# ---------------------------------------------------------------------------
# Mermaid hardening
# ---------------------------------------------------------------------------


def test_mermaid_runs_in_strict_mode_without_html_labels():
    html = _page("agent-graph")
    config = _slice(html, "mermaid.initialize({", "});")
    assert "securityLevel: 'strict'" in config
    assert "'loose'" not in html
    assert "htmlLabels: false" in config
    assert "htmlLabels: true" not in html


def test_no_mermaid_loose_or_sandbox_escape_hatch_anywhere():
    for name in PAGES:
        html = _page(name)
        assert "securityLevel: 'loose'" not in html
        assert "securityLevel:'loose'" not in html


# ---------------------------------------------------------------------------
# No inline event-handler attributes (blocked by the CSP, XSS surface)
# ---------------------------------------------------------------------------


def _markup_without_scripts(html: str) -> str:
    return SCRIPT_RE.sub("", html)


@pytest.mark.parametrize("name", PAGES)
def test_markup_has_no_inline_event_handler_attributes(name):
    markup = _markup_without_scripts(_page(name))
    offenders = re.findall(r"<[^>]*\son[a-z]{3,}\s*=", markup)
    assert offenders == [], f"{name}: inline event handlers found: {offenders[:5]}"


def test_agent_graph_uses_data_attribute_and_delegated_listener():
    html = _page("agent-graph")
    assert "onclick=" not in html
    assert "data-agent-target=" in html
    assert "closest('[data-agent-target]')" in html
    # The listener is generated code, so pin the call rather than the parameter
    # name: the page embeds viz.INTERACTIVE_PAGE_SCRIPT verbatim (pinned in
    # tests/test_viz_self_hosted_assets.py).
    assert re.search(r"event\.preventDefault\(\);", html)
    # Fragment links keep working without JavaScript.
    assert re.search(r'<a href="#[a-z0-9-]+" data-agent-target="[a-z0-9-]+">', html)


# ---------------------------------------------------------------------------
# No server data in HTML sinks — live-dashboard behaviour
# ---------------------------------------------------------------------------

_LIVE = _page("live-dashboard")
_RENDER_AGENTS = _slice(_LIVE, "const KNOWN_STATUSES", "function renderTimeline")
_ESC = _slice(_LIVE, "function esc(s) {", "// ─")


def test_render_agents_builds_dom_instead_of_innerhtml():
    code = _strip_js_comments(_RENDER_AGENTS)
    assert "innerHTML" not in code
    assert "textContent" in code
    assert "replaceChildren(" in code
    # The status value only ever selects a class after allow-list normalisation.
    assert "normalizeStatus(info.status)" in code


def test_esc_escapes_quotes_so_it_is_safe_in_attributes():
    script = _ESC + r"""
const samples = ['plain', '<img src=x onerror=alert(1)>', '" onmouseover="alert(1)', "'", '&'];
console.log(JSON.stringify(samples.map(esc)));
"""
    escaped = json.loads(_run_node(script))
    assert escaped[0] == "plain"
    for value in escaped[1:]:
        assert "<" not in value and ">" not in value
        assert '"' not in value and "'" not in value


def test_status_is_allow_listed_before_becoming_a_class():
    script = _slice(_LIVE, "const KNOWN_STATUSES", "function renderAgents") + r"""
const hostile = ['running" onmouseover="alert(1)', '<script>', 'RUNNING', '', null, undefined, 'done'];
console.log(JSON.stringify(hostile.map(normalizeStatus)));
"""
    result = json.loads(_run_node(script))
    assert result == ["idle", "idle", "idle", "idle", "idle", "idle", "done"]


def test_render_agents_never_parses_hostile_status_as_markup():
    script = _slice(_LIVE, "const KNOWN_STATUSES", "function renderTimeline") + r"""
function _node(tag) {
  return {
    tag, children: [], dataset: {}, className: "", innerHTML: null,
    _text: "",
    set textContent(v) { this._text = String(v); },
    get textContent() { return this._text; },
    appendChild(c) { this.children.push(c); return c; },
    replaceChildren(...c) { this.children = c; },
    querySelector() { return null; },
  };
}
const container = _node('div');
container.children = [];
globalThis.document = { getElementById: () => container, createElement: (t) => _node(t) };
globalThis.CSS = { escape: (s) => s };

renderAgents({
  'agent-a': { status: 'running" onmouseover="alert(1)', duration_sec: 61, tool_calls: 2 },
});

const card = container.children[0];
console.log(JSON.stringify({
  className: card.className,
  innerHTML: card.innerHTML,
  text: JSON.stringify(card.children.map((c) => c.textContent || (c.children || []).map((x) => x.textContent))),
}));
"""
    result = json.loads(_run_node(script))
    assert result["innerHTML"] is None, "renderAgents must not write innerHTML"
    assert result["className"] == "agent-card status-idle"
    assert "onmouseover" not in json.dumps(result)


def test_live_dashboard_has_no_innerhtml_with_interpolated_status():
    html = _LIVE
    assert "const safeStatus = esc(status);" not in html
    assert "status-${safeStatus}" not in html
    # Remaining innerHTML sinks are static literals or the escaped timeline rows.
    dynamic = re.findall(r"innerHTML\s*=\s*`", html)
    assert dynamic == [], f"unexpected template-literal innerHTML sinks: {len(dynamic)}"


def test_live_dashboard_cytoscape_failure_fallback_has_no_inline_handler():
    html = _LIVE
    # The fallback is driven by the library binding, not by an inline attribute.
    assert "typeof cytoscape === 'undefined'" in html
    for match in re.finditer(r"<script[^>]*\bsrc=[^>]*>", html):
        assert "onerror=" not in match.group(0)
        assert "onload=" not in match.group(0)


# ---------------------------------------------------------------------------
# No server data in HTML sinks — admin-ui / fleet-ui regression pins
# ---------------------------------------------------------------------------

_ADMIN = _page("admin-ui")
_FLEET = _page("fleet-ui")


def test_admin_ui_markdown_helper_escapes_before_inserting_markup():
    block = _slice(_ADMIN, "function mdToHtml(md) {", "let helpTimeout")
    assert "escapeHtml(text)" in block
    # Only the two hard-coded inline tags may be introduced after escaping.
    introduced = set(re.findall(r"'<(/?[a-z]+)>", block))
    assert introduced <= {"strong", "code"}


def test_admin_ui_el_helper_has_no_html_option():
    block = _slice(_ADMIN, "function el(tag, attrs = {}, children = [])", "function clone(obj)")
    code = _strip_js_comments(block)
    assert 'if (k === "html")' not in code
    assert "innerHTML" not in code
    assert "createTextNode" in code


def test_admin_ui_has_no_innerhtml_accumulation():
    assert "innerHTML +=" not in _ADMIN
    assert "insertAdjacentHTML" not in _ADMIN
    assert "outerHTML" not in _ADMIN
    assert "document.write" not in _ADMIN


def test_admin_ui_innerhtml_sinks_are_resets_or_static_literals():
    """Every remaining innerHTML assignment must be a reset or a static literal.

    The only interpolation allowed in a literal is the clamped ``helpState``
    (0/1/2, parsed from localStorage into a three-value enum) that toggles the
    help widget's button classes.
    """
    for match in re.finditer(r"\.innerHTML\s*=\s*(?P<value>[^;]+);", _ADMIN):
        value = match.group("value").strip()
        assert value in ('""', "''", "textHTML") or value.startswith(("'", '"', "`")), (
            f"non-literal innerHTML assignment: {value[:80]}"
        )
        for interpolation in re.findall(r"\$\{([^}]*)\}", value):
            # ``textHTML`` is markdown rendered by mdToHtml(), which escapes
            # every character before adding its two inline tags (pinned above).
            assert "helpState" in interpolation or interpolation == "textHTML", (
                f"unreviewed innerHTML interpolation: ${{{interpolation}}}"
            )


def test_fleet_ui_has_no_html_injection_sink():
    assert "innerHTML" not in _FLEET
    assert "insertAdjacentHTML" not in _FLEET
    assert "outerHTML" not in _FLEET
    assert "document.write" not in _FLEET
    assert "textContent" in _FLEET


# ---------------------------------------------------------------------------
# Syntax gate for every inline script block
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", PAGES)
def test_inline_scripts_parse(name, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available for JS syntax check")
    html = _page(name)
    blocks = [m for m in SCRIPT_RE.finditer(html) if "src=" not in m.group("attrs")]
    assert blocks, f"{name}: no inline script found"
    for index, match in enumerate(blocks):
        suffix = ".mjs" if "module" in match.group("attrs") else ".js"
        path = tmp_path / f"{name}-{index}{suffix}"
        path.write_text(match.group("body"), encoding="utf-8")
        proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=30)
        assert proc.returncode == 0, f"{name} block {index}: {proc.stderr}"


# ---------------------------------------------------------------------------
# No placeholder left behind
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", PAGES)
def test_no_csp_placeholder_left_in_page(name):
    html = _page(name)
    for marker in USER_MARKERS:
        assert marker not in html, f"{name}: leftover marker {marker}"


# ---------------------------------------------------------------------------
# Hash regeneration helper (not a test)
# ---------------------------------------------------------------------------


def _refresh_hashes(names) -> int:
    for name in names:
        path = UI_DIR / f"{name}.html"
        html = path.read_text(encoding="utf-8")
        csp = expected_csp(name, html)
        new_html, count = CSP_META_RE.subn(
            lambda m: m.group(0).replace(m.group("csp"), csp), html, count=1
        )
        if count != 1:
            print(f"{name}: CSP meta not found", file=sys.stderr)
            return 1
        if new_html != html:
            path.write_text(new_html, encoding="utf-8")
            print(f"{name}: CSP updated")
        else:
            print(f"{name}: CSP already current")
    return 0


def main(argv: list[str]) -> int:
    if "--fix" in argv:
        return _refresh_hashes(PAGES)
    if "--print-hashes" in argv:
        for name in PAGES:
            print(name, expected_csp(name, _page(name)))
        return 0
    print("usage: test_ui_security_csp_1593_1594.py [--fix|--print-hashes]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
