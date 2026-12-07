"""ReqogniLoom setup-guide consistency (PR A — IC-10 items 1–4 and 6).

The guide, the plugin catalog and the secrets template must agree on the
canonical activation contract:

1. the variables named in the guide's code blocks == the catalog ``secrets``,
2. the three former identity variables appear nowhere under ``docs/``,
   ``rules/``, ``templates/`` or ``config/`` (``CHANGELOG.md`` is history),
3. the guide names ``X-API-Key`` and the ``reqlo_`` prefix, never
   ``Authorization: Bearer`` or an ``rf_`` key,
4. the guide names the ``/mcp/sse/`` endpoint,
6. the secrets template carries a ReqogniLoom section with exactly the two
   canonical names.

Item 5 (domain table) belongs to PR B and is deliberately absent here.
A negative test mutates a copy and expects ERROR, so the checks are proven
capable of failing (AC-4).

Run: python3 -m pytest tests/test_reqogniloom_setup_guide_consistency.py -q
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE = REPO_ROOT / "docs" / "guides" / "mcp" / "reqogniloom-setup.md"
CATALOG = REPO_ROOT / "config" / "plugin-catalog.yaml"
TEMPLATE = REPO_ROOT / "templates" / "configs" / "mcp-secrets.local-template.yaml"

FORBIDDEN_IDENTITY_VARS = (
    "MCP_REQOGNILOOM_PROJECT_ID",
    "MCP_REQOGNILOOM_USER_ID",
    "MCP_REQOGNILOOM_WORKSPACE_ID",
)
SCAN_DIRS = ("docs", "rules", "templates", "config")
HISTORY_FILES = {"CHANGELOG.md"}

_CODE_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_ASSIGNMENT_RE = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]{2,})\s*[:=]")
_TEMPLATE_SECTION_RE = re.compile(r"^#\s*──\s*ReqogniLoom\b")
_TEMPLATE_KEY_RE = re.compile(r"^([A-Z][A-Z0-9_]+):")


def _catalog_secrets() -> set[str]:
    import yaml

    catalog = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    return set(catalog["plugins"]["reqogniloom"]["secrets"])


def _code_block_variables(text: str) -> set[str]:
    """Variable names assigned in fenced code blocks (YAML keys, exports)."""
    names: set[str] = set()
    for block in _CODE_BLOCK_RE.findall(text):
        for line in block.splitlines():
            match = _ASSIGNMENT_RE.match(line)
            if match:
                names.add(match.group(1))
    return names


def _reqogniloom_template_keys(text: str) -> list[str]:
    """Keys inside the template's ReqogniLoom section, in file order."""
    keys: list[str] = []
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if _TEMPLATE_SECTION_RE.match(stripped):
            in_section = True
            continue
        if not in_section:
            continue
        if stripped.startswith("# ── "):
            break
        match = _TEMPLATE_KEY_RE.match(stripped)
        if match:
            keys.append(match.group(1))
    return keys


def _forbidden_hits(scan_root: Path) -> list[str]:
    hits: list[str] = []
    for directory in SCAN_DIRS:
        base = scan_root / directory
        if not base.is_dir():
            continue
        for path in base.rglob("*.md"):
            if path.name in HISTORY_FILES or "knowledge/sources" in path.as_posix():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for name in FORBIDDEN_IDENTITY_VARS:
                if name in text:
                    hits.append(f"{path.relative_to(scan_root).as_posix()}: {name}")
        for path in base.rglob("*.yaml"):
            text = path.read_text(encoding="utf-8", errors="replace")
            for name in FORBIDDEN_IDENTITY_VARS:
                if name in text:
                    hits.append(f"{path.relative_to(scan_root).as_posix()}: {name}")
    return hits


def check_guide(
    guide_text: str,
    catalog_secrets: set[str],
    template_text: str,
    scan_root: Path | None = None,
) -> list[str]:
    """Return ``['ERROR: ...']`` findings; an empty list means consistent."""
    findings: list[str] = []

    # IC-10.1 — code-block variables == catalog secrets.
    named = _code_block_variables(guide_text)
    missing = sorted(catalog_secrets - named)
    extra = sorted(named - catalog_secrets)
    if missing:
        findings.append(
            "ERROR: guide code block is missing catalog secret(s): "
            + ", ".join(missing)
        )
    if extra:
        findings.append(
            "ERROR: guide code block names variable(s) not in catalog secrets: "
            + ", ".join(extra)
        )

    # IC-10.2 — forbidden identity variables outside history.
    if scan_root is not None:
        hits = _forbidden_hits(scan_root)
        if hits:
            findings.append(
                "ERROR: forbidden identity variable(s) present: "
                + "; ".join(hits)
            )

    # IC-10.3 — auth header and key prefix.
    if "X-API-Key" not in guide_text:
        findings.append("ERROR: guide does not name the X-API-Key header")
    if "Authorization: Bearer" in guide_text:
        findings.append(
            "ERROR: guide still documents 'Authorization: Bearer'"
        )
    if "reqlo_" not in guide_text:
        findings.append("ERROR: guide does not name the reqlo_ key prefix")
    if re.search(r"\brf_", guide_text):
        findings.append("ERROR: guide names an rf_ key prefix")

    # IC-10.4 — SSE endpoint.
    if "/mcp/sse/" not in guide_text:
        findings.append("ERROR: guide does not name the /mcp/sse/ endpoint")
    if re.search(r"/mcp/(?!sse/)", guide_text):
        findings.append(
            "ERROR: guide presents /mcp/ alone as the SSE endpoint"
        )

    # IC-10.6 — secrets template section with exactly the two names.
    keys = _reqogniloom_template_keys(template_text)
    if set(keys) != catalog_secrets or len(keys) != len(set(keys)):
        findings.append(
            "ERROR: secrets template ReqogniLoom section must contain exactly "
            + ", ".join(sorted(catalog_secrets))
            + f" (found: {', '.join(keys) or 'none'})"
        )
    return findings


def test_guide_code_blocks_match_catalog_secrets():
    findings = check_guide(
        GUIDE.read_text(encoding="utf-8"),
        _catalog_secrets(),
        TEMPLATE.read_text(encoding="utf-8"),
        scan_root=REPO_ROOT,
    )
    assert findings == []


def test_forbidden_identity_variables_are_gone():
    assert _forbidden_hits(REPO_ROOT) == []


def test_template_section_has_exactly_the_two_names():
    keys = _reqogniloom_template_keys(TEMPLATE.read_text(encoding="utf-8"))
    assert set(keys) == _catalog_secrets()
    assert len(keys) == 2


def test_negative_missing_variable_is_an_error():
    guide = GUIDE.read_text(encoding="utf-8")
    mutated = guide.replace('REQOGNILOOM_API_KEY: "reqlo_<workspace-key>"\n', "", 1)
    mutated = mutated.replace(
        'export REQOGNILOOM_API_KEY="reqlo_<workspace-key>"\n', "", 1
    )
    assert mutated != guide
    findings = check_guide(
        mutated, _catalog_secrets(), TEMPLATE.read_text(encoding="utf-8"),
    )
    assert any(
        finding.startswith("ERROR") and "REQOGNILOOM_API_KEY" in finding
        for finding in findings
    ), findings


def test_negative_wrong_auth_header_is_an_error():
    guide = GUIDE.read_text(encoding="utf-8")
    mutated = guide.replace(
        "Der MCP-Server von ReqogniLoom akzeptiert genau **eine** Credential im Header `X-API-Key`.",
        "Der MCP-Server von ReqogniLoom akzeptiert `Authorization: Bearer`.",
        1,
    )
    assert mutated != guide
    findings = check_guide(
        mutated, _catalog_secrets(), TEMPLATE.read_text(encoding="utf-8"),
    )
    assert any("Authorization: Bearer" in finding for finding in findings)


def test_negative_mutated_template_is_an_error():
    template = TEMPLATE.read_text(encoding="utf-8")
    mutated = template.replace('REQOGNILOOM_API_KEY: ""\n', "", 1)
    assert mutated != template
    findings = check_guide(
        GUIDE.read_text(encoding="utf-8"), _catalog_secrets(), mutated,
    )
    assert any(
        finding.startswith("ERROR") and "secrets template" in finding
        for finding in findings
    ), findings
