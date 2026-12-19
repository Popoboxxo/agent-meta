"""Cross-reference checks: role-defaults, orchestrator table, CHANGELOG.

Role existence is resolved through :mod:`lib.discovery` (``role_path`` /
``iter_role_templates``, spec #820 IC-1/IC-8) — never by joining
``agents/1-generic/<role>.md`` here. A role in a domain folder
(``agents/1-generic/<domain>/<role>.md``) is therefore found, while the flat
form resolves exactly as before.
"""

import re
from pathlib import Path

from .report import Finding, Severity
from ..discovery import iter_role_templates, role_path
from ..frontmatter import parse_frontmatter_file
from ..io import load_yaml_file


def _parse_frontmatter_yaml(path: Path) -> dict:
    """Parse YAML frontmatter from a markdown file. Returns empty dict on failure.

    Delegates to the canonical ``lib.frontmatter.parse_frontmatter_file``
    (Issue #473) — identical fail-soft contract: ``{}`` on absent frontmatter,
    malformed YAML, unreadable files, or missing PyYAML. Replaces the former
    inline ``content.split('---', 2)`` duplicate.
    """
    return parse_frontmatter_file(path)


def _load_based_on_references(agent_meta_root: Path) -> dict[str, set[str]]:
    """Scan 2-platform overrides for based-on references.

    Returns: {generic_template_stem: set of role_names}
    e.g. {"provider-expert": {"claude-expert", "gemini-expert", ...}}
    """
    from collections import defaultdict
    refs: dict[str, set[str]] = defaultdict(set)
    platform_dir = agent_meta_root / "agents" / "2-platform"
    if not platform_dir.exists():
        return dict(refs)

    # Build role-name → 2-platform-stem mapping by parsing {{PREFIX}} from name field
    for md in sorted(platform_dir.glob("*.md")):
        fm = _parse_frontmatter_yaml(md)
        based_on = fm.get("based-on", "")
        if not based_on or not based_on.startswith("1-generic/"):
            continue
        # Strip version suffix (@1.0.0) and extract stem
        generic_stem = Path(based_on.split("@")[0]).stem

        # Extract role name from the 'name' field (e.g. "{{PREFIX}}claude-expert")
        name_field = fm.get("name", "")
        role = name_field.replace("{{PREFIX}}", "").lstrip("-")
        if not role:
            continue
        refs[generic_stem].add(role)
    return {k: v for k, v in refs.items()}


def get_based_on_role_names(agent_meta_root: Path) -> set[str]:
    """Return the flat set of role names generated via ``based-on`` references.

    Public wrapper around :func:`_load_based_on_references` that collapses the
    ``{generic_stem: {role, ...}}`` mapping into a single set of role names.

    These roles do not have their own ``agents/1-generic/<role>.md`` file —
    they are produced by a 2-platform override extending a multi-instance base
    template (e.g. ``provider-expert.md`` → ``claude-expert``,
    ``gemini-expert``, ...). Callers that check for "role has no template"
    must exclude these names to avoid false-positives.

    Args:
        agent_meta_root: Repository root containing ``agents/2-platform/``.

    Returns:
        Flat set of role names. Empty when no based-on references exist.
    """
    refs = _load_based_on_references(agent_meta_root)
    result: set[str] = set()
    for roles in refs.values():
        result.update(roles)
    return result


def check_role_defaults_coverage(agent_meta_root: Path) -> list[Finding]:
    """Every 1-generic agent (non-workflow) must have an entry in role-defaults.yaml.

    Templates are enumerated by :func:`discovery.iter_role_templates`, so a
    role in a domain folder is covered as well (IC-1/IC-8). Skips base
    templates that are only used via based-on from 2-platform overrides.
    """
    findings = []
    roles_path = agent_meta_root / "config" / "role-defaults.yaml"
    if not roles_path.exists():
        return [Finding(Severity.ERROR, "crossrefs.role-defaults-missing",
                        "config/role-defaults.yaml", "File not found.")]

    role_names = _load_role_names(roles_path)

    # Templates that serve as base for 2-platform overrides (via based-on)
    based_on_refs = _load_based_on_references(agent_meta_root)
    base_template_stems = set(based_on_refs.keys())

    for template in iter_role_templates(agent_meta_root):
        role = template.role
        if role in base_template_stems:
            continue  # base template used by 2-platform overrides
        if role not in role_names:
            findings.append(Finding(
                Severity.ERROR, "crossrefs.role-not-in-role-defaults",
                template.rel_source,
                f"Agent '{role}' has no entry in config/role-defaults.yaml.",
                f"Add a '{role}:' block under 'roles:' in config/role-defaults.yaml.",
            ))
    return findings


def check_orchestrator_table(agent_meta_root: Path) -> list[Finding]:
    """All required/recommended roles in role-defaults must appear in orchestrator agent table."""
    findings = []
    roles_path = agent_meta_root / "config" / "role-defaults.yaml"
    orch_path = role_path(agent_meta_root, "orchestrator")

    if not roles_path.exists() or orch_path is None:
        return findings

    roles_data = _load_roles_with_tiers(roles_path)
    try:
        orch_content = orch_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        # Read-only check: an unreadable template is skipped, never fatal.
        return findings

    # The agent table is generated at sync time from the {{AGENT_DELEGATION_TABLE}}
    # placeholder (see scripts/lib/delegation_table.py), which lists every role from
    # role-defaults.yaml. When the placeholder is still present in the source template
    # the table is not hand-maintained, so per-role literal checks would only produce
    # false positives — skip them.
    if "{{AGENT_DELEGATION_TABLE}}" in orch_content:
        return findings

    for role, tier in roles_data.items():
        if role == "orchestrator":
            continue  # orchestrator doesn't list itself
        if tier not in ("required", "recommended"):
            continue  # optional roles are not required in the table
        # Check if role appears inside any table cell: | ... `role` ... |
        # (roles may share a cell, e.g. "`feature` (komplex) oder `developer`")
        pattern = rf'\|[^|\n]*`{re.escape(role)}`[^|\n]*\|'
        if not re.search(pattern, orch_content):
            findings.append(Finding(
                Severity.WARNING, "crossrefs.orchestrator-table-incomplete",
                "agents/1-generic/orchestrator.md",
                f"Role '{role}' (workflow_tier: {tier}) is not listed in the orchestrator agent table.",
                f"Add a row: | `{role}` | <description> |",
            ))
    return findings


def check_changelog_mentions_new_files(agent_meta_root: Path,
                                        new_files: list[str]) -> list[Finding]:
    """New agent/command files should be mentioned in CHANGELOG.md [Unreleased] section."""
    findings = []
    if not new_files:
        return findings

    changelog_path = agent_meta_root / "CHANGELOG.md"
    if not changelog_path.exists():
        return findings

    try:
        content = changelog_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return findings
    # Only check within the [Unreleased] section
    unreleased_match = re.search(r'## \[Unreleased\](.*?)(?=\n## \[|\Z)', content, re.DOTALL)
    if not unreleased_match:
        # No Unreleased section — warn for each new agent/command
        for f in new_files:
            if _is_agent_or_command(f):
                findings.append(Finding(
                    Severity.WARNING, "crossrefs.changelog-no-unreleased",
                    "CHANGELOG.md",
                    f"New file '{f}' added but CHANGELOG has no [Unreleased] section.",
                    "Add ## [Unreleased] with a description of the new files.",
                ))
        return findings

    unreleased_text = unreleased_match.group(1)
    for f in new_files:
        if not _is_agent_or_command(f):
            continue
        # Check if the filename stem appears in the unreleased section as a
        # whole token -- a plain substring test would accept "foobar" for
        # stem "foo" and silently drop a missing CHANGELOG entry.
        stem = Path(f).stem
        if not _mentions(unreleased_text, stem) and not _mentions(unreleased_text, f):
            findings.append(Finding(
                Severity.WARNING, "crossrefs.changelog-missing-entry",
                "CHANGELOG.md",
                f"New file '{f}' not mentioned in [Unreleased] section.",
                f"Add an entry for '{stem}' in the [Unreleased] changelog section.",
            ))
    return findings


def check_role_defaults_has_generic_source(agent_meta_root: Path) -> list[Finding]:
    """Every role in role-defaults.yaml should have a corresponding 1-generic source file.

    Existence is resolved by :func:`discovery.role_path`, so a role template in
    a domain folder counts as present (IC-1/IC-8). Also accepts roles that have
    a 2-platform override with based-on pointing to an existing 1-generic base
    template (e.g. claude-expert → provider-expert.md).
    """
    findings = []
    roles_path = agent_meta_root / "config" / "role-defaults.yaml"
    if not roles_path.exists():
        return findings

    role_names = _load_role_names(roles_path)

    # Roles covered by 2-platform based-on references (generic_stem → {roles})
    based_on_refs = _load_based_on_references(agent_meta_root)
    covered_roles: set[str] = set()
    for generic_stem, roles in based_on_refs.items():
        if _role_template_exists(agent_meta_root, generic_stem):
            covered_roles.update(roles)

    for role in role_names:
        if not _role_template_exists(agent_meta_root, role) and role not in covered_roles:
            findings.append(Finding(
                Severity.WARNING, "crossrefs.role-defaults-orphan",
                "config/role-defaults.yaml",
                f"Role '{role}' defined in role-defaults.yaml has no agents/1-generic/{role}.md.",
                f"Create agents/1-generic/{role}.md or remove the role entry.",
            ))
    return findings


def check_schema_refs(agent_meta_root: Path) -> list[Finding]:
    """Every "schema_ref" value in an agent source file must point to an existing file.

    Scans every 1-generic template (flat and domain-scoped, via
    :func:`discovery.iter_role_templates`) plus ``agents/2-platform/*.md``
    (NOT generated outputs) for occurrences of `"schema_ref": "<path>"` and
    reports an ERROR for each path that does not resolve under the agent-meta
    root.
    """
    findings: list[Finding] = []
    pattern = re.compile(r'"schema_ref"\s*:\s*"([^"]+)"')

    # ``include_reserved=True`` keeps the historic scan of ``_``-prefixed
    # files (``_reference-agent.md`` documents the envelope); the helper only
    # replaces the flat glob, it does not narrow the file set.
    targets: list[tuple[Path, str]] = [
        (template.path, template.rel_source)
        for template in iter_role_templates(agent_meta_root, include_reserved=True)
    ]
    platform_dir = agent_meta_root / "agents" / "2-platform"
    if platform_dir.exists():
        # 2-platform stays a flat glob: overrides are never domain-scoped.
        for md in sorted(platform_dir.glob("*.md")):
            rel_file = str(md.relative_to(agent_meta_root)).replace("\\", "/")
            targets.append((md, rel_file))

    for md, rel_file in targets:
        try:
            content = md.read_text(encoding="utf-8")
        except OSError:
            continue
        for match in pattern.finditer(content):
            ref = match.group(1)
            # Skip angle-bracket placeholders like "<schema-uri>" — these are
            # documentation examples, not real file paths.
            if ref.startswith("<") and ref.endswith(">"):
                continue
            ref_path = agent_meta_root / ref
            if not ref_path.exists():
                findings.append(Finding(
                    Severity.ERROR, "crossrefs.schema-ref-missing",
                    rel_file,
                    f"schema_ref '{ref}' in {rel_file} does not exist.",
                    f"Create '{ref}' or fix the schema_ref value.",
                ))
    return findings




# ── helpers ───────────────────────────────────────────────────────────────────

def _role_template_exists(agent_meta_root: Path, role: str) -> bool:
    """True when a 1-generic template exists for ``role`` (flat or domain).

    Delegates to :func:`discovery.role_path`. A name outside the role-id
    grammar cannot address a template, so it counts as missing — the caller
    reports it as an orphan instead of the check aborting (the former flat join
    never raised either).
    """
    try:
        return role_path(agent_meta_root, role) is not None
    except ValueError:
        return False


def _load_role_names(roles_path: Path) -> set[str]:
    """Load role names from role-defaults.yaml.

    Canonical single-file loader (Issue #479), fail-soft; the regex fallback
    stays as documented no-PyYAML/malformed-file exception so the checker
    remains usable without PyYAML (same fallback decision as the former
    broad-except implementation — malformed files also fell back to regex).
    """
    data = load_yaml_file(roles_path, on_error="default", default={})
    if not data:
        data = _parse_role_names_regex(roles_path)
    return set(data.get("roles", {}).keys())


def _load_roles_with_tiers(roles_path: Path) -> dict[str, str]:
    """Load ``{role: workflow_tier}`` from role-defaults.yaml.

    Canonical single-file loader (Issue #479), fail-soft: absent/malformed
    file or missing PyYAML yields {} (no regex fallback needed here — the
    former implementation also returned {} in those cases).
    """
    data = load_yaml_file(roles_path, on_error="default", default={})
    return {
        name: (cfg or {}).get("workflow_tier", "")
        for name, cfg in data.get("roles", {}).items()
    }


def _parse_role_names_regex(roles_path: Path) -> dict:
    """Minimal regex fallback to extract role names from role-defaults.yaml."""
    try:
        content = roles_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {"roles": {}}
    names = re.findall(r'^\s{2}(\w[\w-]+):\s*$', content, re.MULTILINE)
    return {"roles": {n: {} for n in names}}


def _mentions(text: str, token: str) -> bool:
    """Whole-token mention: ``foo`` does not match inside ``foobar``."""
    if not token:
        return False
    return re.search(
        rf"(?<![\w.-]){re.escape(token)}(?![\w.-])", text
    ) is not None


#: Artifact roots whose files need a CHANGELOG entry (#1445).
_ARTIFACT_ROOTS = ("agents/", "commands/")


def _is_agent_or_command(filepath: str) -> bool:
    name = filepath.rsplit("/", 1)[-1]
    if name.startswith("."):
        return False  # marker files like .agent-meta-managed
    return filepath.startswith(_ARTIFACT_ROOTS)
