"""Consistency checks specific to commands/*.md files."""
from __future__ import annotations

import re
from pathlib import Path

from .report import Finding, Severity
from ..frontmatter import _fm_inner, split_frontmatter


def check_command_frontmatter(path: Path, content: str, agent_meta_root: Path) -> list[Finding]:
    """Validate frontmatter fields required for command files."""
    findings = []
    rel = _rel(path, agent_meta_root)

    fm_raw = _extract_frontmatter_raw(content)
    if fm_raw is None:
        findings.append(Finding(
            Severity.ERROR, "commands.frontmatter-missing", rel,
            "Command file has no YAML frontmatter.",
            "Add --- block with at least: description, allowed-tools.",
        ))
        return findings

    fm = _parse_frontmatter(fm_raw)

    # description: required
    description = fm.get("description", "")
    if not isinstance(description, str):
        findings.append(Finding(
            Severity.ERROR, "commands.description-not-string", rel,
            f"Command frontmatter 'description:' must be a string, got "
            f"{type(description).__name__}.",
            "Use: description: What this command does",
        ))
    elif not description.strip():
        findings.append(Finding(
            Severity.ERROR, "commands.description-missing", rel,
            "Command frontmatter has no 'description:' field.",
            "Add: description: What this command does",
        ))

    # allowed-tools: required + must be a list
    allowed_tools = fm.get("allowed-tools")
    if allowed_tools is None:
        findings.append(Finding(
            Severity.WARNING, "commands.allowed-tools-missing", rel,
            "Command frontmatter has no 'allowed-tools:' field.",
            "Add: allowed-tools: [\"Bash\", \"Read\"]",
        ))
    elif isinstance(allowed_tools, str):
        # Common mistake: allowed-tools: "Bash" instead of ["Bash"]
        findings.append(Finding(
            Severity.ERROR, "commands.allowed-tools-not-list", rel,
            f"'allowed-tools' must be a JSON/YAML array, got string: {allowed_tools!r}",
            "Use: allowed-tools: [\"Bash\", \"Read\"]",
        ))

    # requires_roles (IC-18 no. 9, Q26): optional generator directive; when
    # present it must be a list of roles defined in config/role-defaults.yaml.
    findings.extend(_check_requires_roles(content, rel, agent_meta_root))

    # argument-hint: recommended
    if "argument-hint" not in fm:
        findings.append(Finding(
            Severity.INFO, "commands.argument-hint-missing", rel,
            "Command has no 'argument-hint:' field.",
            "Add: argument-hint: \"[optional args]\" to improve UX.",
        ))

    # body must reference $ARGUMENTS if argument-hint suggests args
    hint = fm.get("argument-hint", "")
    body = content[content.index("---", 3) + 3:].strip() if content.count("---") >= 2 else content
    if hint and "[" in hint and "$ARGUMENTS" not in body:
        findings.append(Finding(
            Severity.WARNING, "commands.arguments-not-used", rel,
            "Command has argument-hint but body does not reference $ARGUMENTS.",
            "Add $ARGUMENTS to the command body to pass user arguments to the agent.",
        ))

    return findings


def check_duplicate_commands(agent_meta_root: Path) -> list[Finding]:
    """Detect commands with overlapping purpose (same delegation target + type)."""
    findings = []
    commands_dir = agent_meta_root / "commands"
    if not commands_dir.exists():
        return findings

    # Collect all command files across layers
    cmd_files: list[Path] = []
    for layer in ("1-generic", "2-platform", "0-external"):
        layer_dir = commands_dir / layer
        if layer_dir.exists():
            cmd_files.extend(layer_dir.glob("*.md"))

    # Build map: stem -> files (duplicates across layers are intentional overrides, same layer = problem)
    by_layer_stem: dict[str, list[Path]] = {}
    for f in cmd_files:
        layer = f.parent.name
        key = f"{layer}/{f.stem}"
        by_layer_stem.setdefault(key, []).append(f)

    for key, files in by_layer_stem.items():
        if len(files) > 1:
            findings.append(Finding(
                Severity.WARNING, "commands.duplicate-in-layer",
                str(files[0].relative_to(agent_meta_root)).replace("\\", "/"),
                f"Multiple command files with same name in same layer: {[str(f.name) for f in files]}",
            ))

    return findings


def _check_requires_roles(content: str, rel: str, agent_meta_root: Path) -> list[Finding]:
    """``commands.requires-roles-invalid`` for a malformed or unknown ``requires_roles``.

    Parses with the generator's own ``command_required_roles`` so check and sync
    agree on flow/block style and on what is malformed.
    """
    from ..commands import command_required_roles
    from ..io import SyncError
    from ..roles import load_roles_config

    try:
        value = command_required_roles(content)
    except SyncError as exc:
        return [Finding(
            Severity.ERROR, "commands.requires-roles-invalid", rel, str(exc),
            "Use: requires_roles: [documenter]",
        )]
    known = set((load_roles_config(agent_meta_root).get("roles") or {}).keys())
    unknown = sorted(set(value) - known)
    if not unknown:
        return []
    return [Finding(
        Severity.ERROR, "commands.requires-roles-invalid", rel,
        f"'requires_roles' names roles not defined in config/role-defaults.yaml: {unknown}",
        "Fix the role names or remove them from requires_roles.",
    )]


# ── helpers ───────────────────────────────────────────────────────────────────

def _extract_frontmatter_raw(content: str) -> str | None:
    """Extract the raw inner YAML of a command file's frontmatter block.

    Boundary detection delegates to the canonical ``lib.frontmatter``
    splitter (Issue #473) — replaces the former inline regex duplicate.
    Returns None when the content has no frontmatter block.

    A strict opening-fence precheck emulates the old inline regex exactly
    (``^---\\s*\\n(.*?)\\n---``): the canonical splitter is more lenient on
    both ends (any ``---``-suffixed opening fence; the fence's own
    terminator newline doubling as the adjacent closing fence's separator,
    so a bare ``---\\n---`` block would parse as empty instead of reporting
    missing). ``[^\\S\\n]*`` (not ``\\s*``) keeps the prefix minimal so a
    blank line between the fences stays available as the closing fence's
    separator — same rationale as consistency/frontmatter.py (Issue #473).
    Kept as a raw-text view (not ``parse_frontmatter_text``) because the
    line-based fallback in `_parse_frontmatter` must stay reachable for
    *malformed* YAML too — see its docstring.
    """
    opening = re.match(r"^---[^\S\n]*\n", content)
    if opening is None or content.find("\n---", opening.end()) == -1:
        return None
    fm_block, _ = split_frontmatter(content)
    return _fm_inner(fm_block)


def _parse_frontmatter(raw: str) -> dict:
    """Parse command-file frontmatter YAML. Fail-soft: returns a dict even
    for unparseable input.

    Deliberately NOT a plain ``parse_frontmatter_text`` call (Issue #473):
    the canonical fail-soft parse swallows malformed YAML as ``{}``, while
    this checker historically salvaged whatever simple ``key: value`` lines
    it could from broken frontmatter — keeping that behavior preserves the
    exact findings (e.g. a malformed block that still carries a valid
    ``description:`` line must not start reporting description-missing).
    Two documented exceptions to the canonical parse remain:

    * with PyYAML available, malformed YAML falls back to the line parser
      below (not to ``{}``);
    * without PyYAML the line parser (including JSON-array values) keeps
      the consistency checker working — PyYAML is an optional dependency.
    """
    try:
        from ..io import yaml_safe_load
        return yaml_safe_load(raw) or {}
    except Exception:  # noqa: BLE001 -- SyncError (no PyYAML) or YAMLError:
        return _parse_frontmatter_lines(raw)


def _parse_frontmatter_lines(raw: str) -> dict:
    """Line-based fallback frontmatter parser (no PyYAML / malformed YAML).

    Also understands JSON-array values (``allowed-tools: ["Bash", "Read"]``)
    that the simple regex line parser would otherwise keep as strings.
    """
    result = {}
    for line in raw.splitlines():
        m = re.match(r'^([\w-]+):\s*(.*)$', line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            # Try to detect JSON array
            if val.startswith("["):
                try:
                    import json
                    result[key] = json.loads(val)
                    continue
                except Exception:  # noqa: BLE001, S110
                    pass
            result[key] = val.strip('"').strip("'")
    return result


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)
