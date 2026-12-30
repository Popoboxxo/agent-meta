#!/usr/bin/env python3
"""Generate the role rosters embedded in the hand-maintained guides.

Issue #1751: the role tables in ``docs/guides/framework-reference.md`` and
``docs/guides/setup/instantiate-project.md`` were maintained by hand and drifted
from ``agents/1-generic`` + ``config/role-defaults.yaml``. This generator derives
both tables from the single role discovery (``lib.discovery``) so the lists
cannot drift again.

Usage:
    python3 scripts/gen_role_catalog.py            # write generated blocks
    python3 scripts/gen_role_catalog.py --check    # exit 1 when stale
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    import yaml  # type: ignore[import]
except ImportError:  # pragma: no cover - PyYAML is a documented dependency
    print("PyYAML is required (pip install pyyaml).", file=sys.stderr)
    sys.exit(1)

from scripts.lib.discovery import iter_role_templates
from scripts.lib.frontmatter import parse_frontmatter_file

FRAMEWORK_REF = _REPO_ROOT / "docs" / "guides" / "framework-reference.md"
INSTANTIATE = _REPO_ROOT / "docs" / "guides" / "setup" / "instantiate-project.md"
FRAMEWORK_BEGIN = "<!-- BEGIN GENERATED ROLE CATALOG -->"
FRAMEWORK_END = "<!-- END GENERATED ROLE CATALOG -->"
INSTANTIATE_BEGIN = "<!-- BEGIN GENERATED AGENT TABLE -->"
INSTANTIATE_END = "<!-- END GENERATED AGENT TABLE -->"

#: Pseudo-template used only as a wrapper base by the platform *-expert roles.
_EXCLUDED_TEMPLATES = frozenset({"provider-expert"})


def _load_role_defaults(root: Path) -> dict:
    path = root / "config" / "role-defaults.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    roles = data.get("roles") if isinstance(data, dict) else None
    return roles if isinstance(roles, dict) else {}


def _clean(text: object, limit: int = 90) -> str:
    value = " ".join(str(text or "").split()).replace("|", "\\|")
    if len(value) > limit:
        value = value[: limit - 3].rstrip() + "..."
    return value


def _version_from_based_on(frontmatter: dict) -> str:
    based_on = str(frontmatter.get("based-on") or "")
    if "@" in based_on:
        return based_on.rsplit("@", 1)[1]
    return str(frontmatter.get("version") or "")


def _find_platform_source(root: Path, role: str) -> Path | None:
    candidates = sorted((root / "agents" / "2-platform").glob(f"*-{role}.md"))
    return candidates[0] if candidates else None


def _entry(root: Path, role: str, source: Path, version: str, defaults: dict) -> dict:
    info = defaults.get(role) or {}
    description = info.get("short_desc") or info.get("description") or ""
    return {
        "role": role,
        "tier": str(info.get("model") or ""),
        "version": str(version or ""),
        "description": _clean(description),
        "source": source.relative_to(root).as_posix(),
    }


def collect_role_catalog(root: Path | None = None) -> list[dict]:
    """Return every active role from templates + role defaults, sorted by name."""
    root = (root or _REPO_ROOT).resolve()
    defaults = _load_role_defaults(root)
    entries: dict[str, dict] = {}
    for template in iter_role_templates(root):
        if template.role in _EXCLUDED_TEMPLATES:
            continue
        fm = parse_frontmatter_file(template.path)
        entries[template.role] = _entry(
            root,
            template.role,
            template.path,
            str(fm.get("version") or ""),
            defaults,
        )
    for role, info in defaults.items():
        if role in entries or role in _EXCLUDED_TEMPLATES:
            continue
        source = _find_platform_source(root, role)
        if source is None:
            continue
        fm = parse_frontmatter_file(source)
        version = _version_from_based_on(fm)
        if not version and isinstance(info, dict):
            version = str(fm.get("version") or "")
        entries[role] = _entry(root, role, source, version, defaults)
    return [entries[name] for name in sorted(entries)]


def render_framework_roster(catalog: list[dict]) -> str:
    generic = [e for e in catalog if not e["role"].startswith("se-")]
    se_roles = [e for e in catalog if e["role"].startswith("se-")]
    lines = [f"### Generische Agenten ({len(generic)})", "",
             "| Agent | Tier | Version | Beschreibung |",
             "|-------|------|---------|--------------|"]
    lines.extend(
        f"| **{e['role']}** | {e['tier']} | {e['version']} | {e['description']} |"
        for e in generic
    )
    lines.extend(["", f"### Systems-Engineering-Kaskade (Legacy SE-Modus) ({len(se_roles)})", "",
                  "| Agent | Tier | Version | Beschreibung |",
                  "|-------|------|---------|--------------|"])
    lines.extend(
        f"| **{e['role']}** | {e['tier']} | {e['version']} | {e['description']} |"
        for e in se_roles
    )
    return "\n".join(lines) + "\n"


def render_instantiate_table(catalog: list[dict]) -> str:
    lines = [
        "| Agent-Datei | Quelle | Beschreibung |",
        "|-------------|--------|--------------|",
    ]
    lines.extend(
        f"| `.claude/agents/{e['role']}.md` | `{e['source']}` | {e['description']} |"
        for e in catalog
    )
    return "\n".join(lines) + "\n"


def _replace_block(text: str, begin: str, end: str, block: str) -> str:
    start = text.index(begin)
    stop = text.index(end, start) + len(end)
    return f"{text[:start]}{begin}\n{block.rstrip()}\n{end}{text[stop:]}"


def render_docs(root: Path | None = None) -> dict[Path, str]:
    """Return ``{path: new_content}`` for the generated guide blocks."""
    root = (root or _REPO_ROOT).resolve()
    catalog = collect_role_catalog(root)
    framework_text = (root / "docs" / "guides" / "framework-reference.md").read_text(encoding="utf-8")
    instantiate_text = (root / "docs" / "guides" / "setup" / "instantiate-project.md").read_text(encoding="utf-8")
    return {
        root / "docs" / "guides" / "framework-reference.md": _replace_block(
            framework_text, FRAMEWORK_BEGIN, FRAMEWORK_END, render_framework_roster(catalog)
        ),
        root / "docs" / "guides" / "setup" / "instantiate-project.md": _replace_block(
            instantiate_text, INSTANTIATE_BEGIN, INSTANTIATE_END, render_instantiate_table(catalog)
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 when generated blocks are stale")
    args = parser.parse_args(argv)
    rendered = render_docs()
    stale = []
    for path, content in rendered.items():
        current = path.read_text(encoding="utf-8")
        if current != content:
            stale.append(path)
            if not args.check:
                path.write_text(content, encoding="utf-8")
    if args.check:
        for path in stale:
            print(f"stale: {path.relative_to(_REPO_ROOT)}", file=sys.stderr)
        return 1 if stale else 0
    for path in stale:
        print(f"updated: {path.relative_to(_REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
