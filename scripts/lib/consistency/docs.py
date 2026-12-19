"""Documentation and UI cross-reference consistency checks."""

import ast
import re
from pathlib import Path
from typing import Optional

from .report import Finding, Severity

#: Option string of a documented long flag in cli-reference.md.
#: The description part is restricted to a single line: with a plain ``[^`]*``
#: a stray opening backtick in the reference would swallow every following
#: line (and with it the real flag entries) up to the next backtick.
_DOC_FLAG = re.compile(r"`(--[a-zA-Z0-9-]+)[^`\n]*`")

#: Same token shape as ``_DOC_FLAG`` group 1, so both sides agree on what a
#: long option looks like. An argparse string such as ``--foo_bar`` or
#: ``--x.y`` can never be matched by the documentation side and would surface
#: as a permanent, unfixable "not documented" ERROR.
_LONG_FLAG = re.compile(r"--[a-zA-Z0-9-]+")


def _flags_by_ast(source: str) -> Optional[set[str]]:
    """Long option strings of every ``<obj>.add_argument(...)`` call, else ``None``.

    Walking the AST sees the real call arguments independently of line breaks,
    so ``parser.add_argument(`` on one line and ``"--config",`` on the next is
    detected (a line-wise regex missed it). It also ignores the two false
    positives a line scan produces: a commented-out call and a quoted
    ``--flag`` that happens to share a line with an ``add_argument(`` mention.

    ``None`` means the module could not be parsed; the caller then falls back
    to the conservative line scan instead of silently reporting nothing.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    flags: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "add_argument"):
            continue
        for arg in node.args:
            # Only long options: the doc side matches `--flag` tokens, and a
            # short "-x" would otherwise become a new undocumented finding.
            # ``fullmatch`` enforces the same token shape as ``_DOC_FLAG``;
            # without it a ``--foo_bar``/``--x.y`` argument is collected here
            # but can never be matched in the reference.
            if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                continue
            if _LONG_FLAG.fullmatch(arg.value):
                flags.add(arg.value)
    return flags


def _flags_by_line(source: str) -> set[str]:
    """Fallback for unparseable sources: the original line-wise scan."""
    flags: set[str] = set()
    for line in source.splitlines():
        if "parser.add_argument(" in line:
            flags.update(re.findall(r'["\'](--[a-zA-Z0-9-]+)["\']', line))
    return flags


def check_sync_cli_docs(root: Path) -> list[Finding]:
    """Check that all argparse arguments in sync.py are documented in cli-reference.md."""
    findings = []
    sync_py = root / "scripts" / "sync.py"
    cli_ref = root / "docs" / "api" / "cli-reference.md"
    
    if not sync_py.exists() or not cli_ref.exists():
        return findings

    # Extract flags from sync.py (AST first, line scan only as a fallback)
    sync_content = sync_py.read_text(encoding="utf-8")
    flags = _flags_by_ast(sync_content)
    if flags is None:
        flags = _flags_by_line(sync_content)
            
    # Extract documented flags from cli-reference.md
    ref_content = cli_ref.read_text(encoding="utf-8")
    doc_flags = set(_DOC_FLAG.findall(ref_content))

    for flag in flags:
        if flag not in doc_flags and flag not in ("--help",):
            findings.append(Finding(
                severity=Severity.ERROR,
                check="docs.cli_reference",
                file="docs/api/cli-reference.md",
                message=f"CLI argument '{flag}' is not documented in cli-reference.md",
                suggestion=f"Add an entry for `{flag}` in the appropriate table."
            ))
            
    return findings


def _extract_object_body(source: str, marker: str) -> Optional[str]:
    """Inner text of the first brace-balanced ``{...}`` after *marker*.

    A regex ``\\{([^}]+)\\}`` stops at the first closing brace, so a nested
    object inside the literal would truncate the body (and then fail the
    trailing ``};`` match). Scanning the brace depth keeps nested entries
    intact; ``None`` means the literal is missing or unbalanced.
    """
    start = source.find(marker)
    if start < 0:
        return None
    opening = source.find("{", start + len(marker))
    if opening < 0:
        return None
    depth = 0
    for index in range(opening, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:index]
    return None


def check_ui_help_mappings(root: Path) -> list[Finding]:
    """Check that all routes in admin-ui.html routeMap have a valid help-id in admin-ui-reference.md."""
    findings = []
    admin_ui = root / "docs" / "ui" / "admin-ui.html"
    help_ref = root / "docs" / "api" / "admin-ui-reference.md"
    
    if not admin_ui.exists() or not help_ref.exists():
        return findings
        
    ui_content = admin_ui.read_text(encoding="utf-8")
    ref_content = help_ref.read_text(encoding="utf-8")
    
    # Parse routeMap from admin-ui.html (brace-balanced, nested objects included)
    route_map_body = _extract_object_body(ui_content, "const routeMap =")
    if route_map_body is None:
        findings.append(Finding(
            severity=Severity.ERROR,
            check="docs.ui_help_mappings",
            file="docs/ui/admin-ui.html",
            message="Could not parse 'routeMap' from admin-ui.html",
            suggestion="Ensure routeMap is a valid JS object literal."
        ))
        return findings
        
    # Extract help IDs expected by UI
    expected_help_ids = set()
    for line in route_map_body.splitlines():
        line = line.strip()
        if not line or line.startswith("//"): continue
        match = re.search(r'["\']([^"\']+)["\']\s*:\s*["\']([^"\']+)["\']', line)
        if match:
            expected_help_ids.add(match.group(2))
            
    # Extract available help IDs from Markdown
    available_help_ids = set()
    for line in ref_content.splitlines():
        if line.startswith("<!-- help-id: "):
            help_id = line.replace("<!-- help-id: ", "").replace(" -->", "").strip()
            available_help_ids.add(help_id)
            
    for help_id in expected_help_ids:
        if help_id not in available_help_ids:
            findings.append(Finding(
                severity=Severity.ERROR,
                check="docs.ui_help_mappings",
                file="docs/api/admin-ui-reference.md",
                message=f"UI route expects help-id '{help_id}', but it is missing in the documentation.",
                suggestion=f"Add `<!-- help-id: {help_id} -->` to admin-ui-reference.md."
            ))
            
    return findings


_PLAN_SECTION_PATTERNS = [
    re.compile(r'(?im)^#{1,6}\s*(?:Implementation\s+)?Plan\b'),
    re.compile(r'(?im)^#{1,6}\s*Step-by-Step\b'),
    re.compile(r'(?im)^#{1,6}\s*Step\s+\d+\s'),
    re.compile(r'(?m)^\s*pipeline_stages:\s*$'),
]


def check_requirements_no_plan_sections(root: Path) -> list[Finding]:
    """Check that docs/REQUIREMENTS.md carries no implementation-plan chapter.

    Fix for issue #677: REQUIREMENTS.md captures WHAT is needed, never
    HOW/WHEN it gets implemented. Ordered-step / agent-assignment /
    effort-estimate chapters (and the `pipeline_stages:` frontmatter field
    used by plan docs, see agents/1-generic/planner.md) belong to a separate
    document owned by `planner` (plan-<topic>.md or
    knowledge/wiki/plans/<topic>.md) -- see "Boundary to `planner`" in
    agents/1-generic/requirements.md. This was previously only a prose
    convention with nothing enforcing it structurally.
    """
    findings = []
    req_md = root / "docs" / "REQUIREMENTS.md"
    if not req_md.exists():
        return findings

    content = req_md.read_text(encoding="utf-8")
    for pattern in _PLAN_SECTION_PATTERNS:
        match = pattern.search(content)
        if match:
            line_no = content.count("\n", 0, match.start()) + 1
            findings.append(Finding(
                severity=Severity.WARNING,
                check="docs.requirements_no_plan_sections",
                file="docs/REQUIREMENTS.md",
                message=(
                    f"REQUIREMENTS.md:{line_no} looks like an implementation-plan "
                    f"chapter: {match.group(0).strip()!r}"
                ),
                suggestion=(
                    "Move implementation plans to a separate document owned by "
                    "`planner` (plan-<topic>.md or knowledge/wiki/plans/<topic>.md) "
                    "-- see 'Boundary to `planner`' in agents/1-generic/requirements.md."
                ),
            ))
            break  # one finding is enough signal, avoid duplicate noise per file

    return findings


def _linked_in(rel_path: str, text: str) -> bool:
    """True when *text* carries a markdown link whose target is *rel_path*.

    A plain substring test would also accept a bare mention in prose, so a
    document that is no longer linked would stay silent.
    """
    target = re.escape(rel_path)
    return re.search(rf"\]\(\s*<?(?:\./)?{target}(?:[#)\s>])", text) is not None


def check_readme_docs_index(root: Path) -> list[Finding]:
    """Check that all markdown files in docs/api/ are linked in README.md."""
    findings = []
    readme = root / "README.md"
    docs_api_dir = root / "docs" / "api"
    
    if not readme.exists() or not docs_api_dir.exists():
        return findings
        
    readme_content = readme.read_text(encoding="utf-8")
    
    for md_file in docs_api_dir.glob("*.md"):
        rel_path = f"docs/api/{md_file.name}"
        if not _linked_in(rel_path, readme_content):
            findings.append(Finding(
                severity=Severity.ERROR,
                check="docs.readme_index",
                file="README.md",
                message=f"File '{rel_path}' is not linked in README.md",
                suggestion=f"Add a link to `[{md_file.stem}]({rel_path})` in the Documentation Index section."
            ))
            
    return findings
