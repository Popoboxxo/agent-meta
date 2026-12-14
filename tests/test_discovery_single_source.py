"""Single-source role discovery guard (IC-8/AC-14) and crossref resolution.

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-1/IC-8, plan
task S4-T3 (#820).

Two contracts are pinned here:

* ``lib.consistency.crossrefs`` resolves role existence through
  :mod:`lib.discovery` (``role_path``/``iter_role_templates``). A role that
  lives in a domain folder is therefore found. Before this pin the flat
  ``agents/1-generic/<role>.md`` join reported such a role as an orphan (false
  positive) and a domain template without a ``role-defaults`` entry stayed
  invisible (false negative).
* No module owns its own role discovery (AC-14). The guard reads the modules
  named in the IC-8 table and rejects a ``1-generic`` glob or a
  ``1-generic/<role>.md`` path build outside the documented allowlist.

Allowlist (``_ALLOWED``) — every entry is a reviewed decision:

* ``scripts/lib/discovery.py`` — the single source of role discovery (IC-1).
* ``config_audit`` — a flat candidate is still composed *after* ``role_path``
  returned ``None`` (or raised for an invalid role id). That is the finding
  detail / ``.exists()`` check, not a second discovery; the lookup itself goes
  through the helper.

An exemption is granted per rule kind and only while that kind actually occurs:
a module whose offense was migrated away keeps no residual allowlist entry, so
the guard cannot silently drift into exempting a cleaned-up module.

Every other module of the table is guarded strictly: a ``1-generic`` glob, a
``1-generic/<role>.md`` path build or an f-string of that shape is an offense.
Path components imported from the helper (``AGENTS_DIR``/``GENERIC_DIR``) count
as ``1-generic`` too, so an indirect build cannot slip through.

Run: python3 -m pytest tests/test_discovery_single_source.py -q
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.config_audit import audit_config  # noqa: E402
from lib.consistency.crossrefs import (  # noqa: E402
    check_role_defaults_coverage,
    check_role_defaults_has_generic_source,
    check_schema_refs,
)

# ---------------------------------------------------------------------------
# IC-8 module table and its allowlist partition
# ---------------------------------------------------------------------------

#: The eight files named in the IC-8 table of the #820 spec.
_IC8_TABLE = (
    "scripts/lib/consistency/provider_literals.py",
    "scripts/lib/consistency/issue_labels.py",
    "scripts/lib/consistency/project_context_injection.py",
    "scripts/lib/consistency/crossrefs.py",
    "scripts/consistency-check.py",
    "scripts/lib/config_audit.py",
    "scripts/lib/standalone.py",
    "scripts/lib/discovery.py",
)

#: Modules this guard checks strictly: they must not enumerate or path-build
#: ``agents/1-generic`` themselves.
_GUARDED = (
    "scripts/lib/consistency/provider_literals.py",
    "scripts/lib/consistency/issue_labels.py",
    "scripts/lib/consistency/project_context_injection.py",
    "scripts/lib/consistency/crossrefs.py",
    "scripts/consistency-check.py",
    "scripts/lib/config_audit.py",
    "scripts/lib/standalone.py",
)

#: Reason shared by the documented flat-candidate fallbacks: the lookup itself
#: uses ``role_path``; the composed path only names an unresolvable role in a
#: finding or answers ``.exists()``.
_FALLBACK_REASON = (
    "flat candidate composed only after role_path() returned None (or for a "
    "relative_to failure): the finding detail / .exists() path, not a second "
    "discovery"
)

#: ``module -> (skipped rule kinds, reviewed reason)``.
_ALLOWED: dict[str, tuple[tuple[str, ...], str]] = {
    "scripts/lib/discovery.py": (
        ("join",),
        "IC-1: discovery.py is the single source of role discovery for the "
        "whole framework — it composes the flat and the one-domain candidate "
        "itself",
    ),
    "scripts/lib/config_audit.py": (("join",), _FALLBACK_REASON),
}

_GENERIC = "1-generic"
_GLOB_LITERAL = re.compile(r"1-generic/\*")

#: Path components the discovery helper exports. A module that composes them
#: builds an ``agents/1-generic`` path without repeating the literal.
_DISCOVERY_COMPONENTS = frozenset({"AGENTS_DIR", "GENERIC_DIR"})


# ---------------------------------------------------------------------------
# Detector: a module that discovers roles on its own
# ---------------------------------------------------------------------------

def _module_bindings(tree: ast.Module) -> dict[str, str]:
    """Map every assigned name to the unparsed source of its value.

    Resolution is textual on purpose: the guard must work without importing
    the module, so ``agents_dir = root / "agents" / "1-generic"`` is enough to
    recognise a later ``agents_dir.glob("*.md")`` as a role glob.
    """
    bindings: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            value = ast.unparse(node.value)
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bindings[target.id] = value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            if isinstance(node.target, ast.Name):
                bindings[node.target.id] = ast.unparse(node.value)
    return bindings


def _discovery_component_names(tree: ast.Module) -> set[str]:
    """Names imported from the helper that are path components of a role dir."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith(
            "discovery"
        ):
            for alias in node.names:
                if alias.name in _DISCOVERY_COMPONENTS:
                    names.add(alias.asname or alias.name)
    return names


def _generic_bindings(tree: ast.Module) -> dict[str, bool]:
    """Map every assigned name to "this assignment builds a 1-generic path".

    Resolution is textual on purpose: the guard must work without importing
    the module. ``agents_dir = root / "agents" / "1-generic"`` marks
    ``agents_dir``; a later binding that references a marked name (or a path
    component imported from the helper) is marked transitively, so
    ``_TEMPLATE_DIR = f"{AGENTS_DIR}/{GENERIC_DIR}"`` counts too.
    """
    raw = _module_bindings(tree)
    components = _discovery_component_names(tree)
    flagged = {
        name: _GENERIC in text
        or any(re.search(rf"\b{re.escape(c)}\b", text) for c in components)
        for name, text in raw.items()
    }
    for _ in range(3):  # AGENTS_DIR/GENERIC_DIR -> _TEMPLATE_DIR -> use site
        changed = False
        for name, text in raw.items():
            if flagged[name]:
                continue
            if any(
                other_flagged and re.search(rf"\b{re.escape(other)}\b", text)
                for other, other_flagged in flagged.items()
            ):
                flagged[name] = True
                changed = True
        if not changed:
            break
    return flagged


def _touches_generic(node: ast.AST, flagged: dict[str, bool]) -> bool:
    """True when ``node`` mentions ``1-generic`` itself or via a binding."""
    if _GENERIC in ast.unparse(node):
        return True
    return any(
        isinstance(child, ast.Name) and flagged.get(child.id, False)
        for child in ast.walk(node)
    )


def _docstring_nodes(tree: ast.Module) -> set[int]:
    """Ids of string constants that are docstrings (prose, not a pattern)."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            body = getattr(node, "body", [])
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
            ):
                ids.add(id(body[0].value))
    return ids


def _value_join_nodes(tree: ast.Module) -> set[int]:
    """Ids of f-strings used as a value (assignment or return), not as a label.

    A diagnostic label passed straight into a call
    (``substitute(..., f"1-generic/{role}.md (standalone)", ...)``) is not a
    path build and must not be reported.
    """
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(
            node.value, ast.JoinedStr
        ):
            ids.add(id(node.value))
        if isinstance(node, ast.Return) and isinstance(node.value, ast.JoinedStr):
            ids.add(id(node.value))
    return ids


def _is_glob_call(node: ast.Call) -> bool:
    return isinstance(node.func, ast.Attribute) and node.func.attr in {"glob", "rglob"}


def _offenses_in(path: Path, allowed: tuple[str, ...] = ()) -> list[str]:
    """Return one ``"<kind>: <source> (line N)"`` message per offense."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    flagged = _generic_bindings(tree)
    docstrings = _docstring_nodes(tree)
    value_joins = _value_join_nodes(tree)
    offenses: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            if id(node) in docstrings or not isinstance(node.value, str):
                continue
            if _GLOB_LITERAL.search(node.value):
                offenses.append(
                    f"glob: pattern literal {node.value!r} (line {node.lineno})"
                )
        elif isinstance(node, ast.Call) and _is_glob_call(node):
            if _touches_generic(node, flagged):
                offenses.append(f"glob: {ast.unparse(node)} (line {node.lineno})")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            text = ast.unparse(node)
            if ".md" in text and _touches_generic(node, flagged):
                offenses.append(f"join: {text} (line {node.lineno})")
        elif isinstance(node, ast.JoinedStr) and id(node) in value_joins:
            text = ast.unparse(node)
            if ".md" in text and _touches_generic(node, flagged):
                offenses.append(f"join: {text} (line {node.lineno})")
    return [o for o in offenses if o.split(":", 1)[0] not in allowed]


def _own_role_discovery(relative: str) -> list[str]:
    """Offenses in an IC-8 module, with its reviewed allowlist applied."""
    allowed, _ = _ALLOWED.get(relative, ((), ""))
    return _offenses_in(_REPO_ROOT / relative, allowed)


# ---------------------------------------------------------------------------
# Guard tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("relative", _GUARDED)
def test_module_has_no_own_role_discovery(relative):
    """AC-14: the module asks ``lib.discovery`` instead of globbing itself."""
    assert _own_role_discovery(relative) == []


def test_crossrefs_has_no_flat_role_resolution():
    """The module this task migrated: no glob, no ``1-generic/<role>.md`` join."""
    source = (_REPO_ROOT / "scripts/lib/consistency/crossrefs.py").read_text(
        encoding="utf-8"
    )

    assert "from ..discovery import iter_role_templates, role_path" in source
    assert _own_role_discovery("scripts/lib/consistency/crossrefs.py") == []


def test_guard_partitions_the_ic8_table():
    """Every IC-8 module is either guarded or allowlisted — none is unclassified."""
    classified = set(_GUARDED) | set(_ALLOWED)

    assert classified == set(_IC8_TABLE)
    # An allowlisted module stays guarded: only the named rule kinds are
    # skipped, every other discovery form in it is still an offense.
    assert set(_ALLOWED) <= set(_IC8_TABLE)


@pytest.mark.parametrize("relative", _IC8_TABLE)
def test_ic8_module_exists(relative):
    assert (_REPO_ROOT / relative).is_file()


def test_allowlist_entries_carry_a_reason():
    """An allowlist entry without a reviewed reason is not an exception."""
    for relative, (kinds, reason) in _ALLOWED.items():
        assert kinds, relative
        assert len(reason) > 40, relative
        assert set(kinds) <= {"glob", "join"}, relative


def test_no_allowlist_exception_is_dead():
    """Every skipped rule kind must still occur in the module it was granted for.

    An exemption that outlives its offense is a silent weakening: the module
    stays outside the contract although it no longer needs to be. A migrated
    module therefore loses its allowlist entry, not just its reason.
    """
    for relative, (kinds, _) in _ALLOWED.items():
        live = {o.split(":", 1)[0] for o in _offenses_in(_REPO_ROOT / relative)}

        assert set(kinds) <= live, (
            f"{relative}: allowlisted kinds {sorted(kinds)} but the module now "
            f"only has {sorted(live)} — drop the stale exemption"
        )


def test_detector_flags_a_flat_role_glob_and_join(tmp_path):
    """The detector must still see the form this task removed."""
    offender = tmp_path / "offender.py"
    offender.write_text(
        '"""Docstring may mention agents/1-generic/*.md without an offense."""\n'
        "from pathlib import Path\n"
        "\n"
        "\n"
        "def coverage(agent_meta_root: Path) -> list[str]:\n"
        '    agents_dir = agent_meta_root / "agents" / "1-generic"\n'
        '    return sorted(str(p) for p in agents_dir.glob("*.md"))\n'
        "\n"
        "\n"
        "def orphan(agent_meta_root: Path, role: str) -> Path:\n"
        '    agents_dir = agent_meta_root / "agents" / "1-generic"\n'
        '    return agents_dir / f"{role}.md"\n',
        encoding="utf-8",
    )

    offenses = _offenses_in(offender)

    assert sorted(o.split(":", 1)[0] for o in offenses) == ["glob", "join"]


def test_detector_accepts_the_helper_form(tmp_path):
    """A module that asks the helper is clean."""
    clean = tmp_path / "clean.py"
    clean.write_text(
        "from pathlib import Path\n"
        "\n"
        "from lib.discovery import iter_role_templates, role_path\n"
        "\n"
        "\n"
        "def exists(agent_meta_root: Path, role: str) -> bool:\n"
        "    return role_path(agent_meta_root, role) is not None\n"
        "\n"
        "\n"
        "def roles(agent_meta_root: Path) -> list[str]:\n"
        "    return [t.rel_source for t in iter_role_templates(agent_meta_root)]\n",
        encoding="utf-8",
    )

    assert _offenses_in(clean) == []


# ---------------------------------------------------------------------------
# Fixtures for the crossref checks
# ---------------------------------------------------------------------------

def _write_role_defaults(root: Path, roles: list[str]) -> Path:
    """Write a minimal ``config/role-defaults.yaml`` with ``roles``."""
    path = root / "config" / "role-defaults.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"  {role}:\n    workflow_tier: required\n" for role in roles)
    path.write_text(f"roles:\n{body}", encoding="utf-8")
    return path


def _write_role(root: Path, rel: str) -> Path:
    """Create a role template at ``agents/1-generic/<rel>``."""
    path = root / "agents" / "1-generic" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {path.stem}\nversion: 1.0.0\n---\n\n# {path.stem}\n",
        encoding="utf-8",
    )
    return path


# ---------------------------------------------------------------------------
# crossrefs: role-defaults coverage (flat role without an entry)
# ---------------------------------------------------------------------------

def test_flat_role_without_default_entry_is_reported(tmp_path):
    """Unchanged behavior: the flat case keeps file, message and suggestion."""
    _write_role_defaults(tmp_path, ["developer"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "deployer.md")

    findings = check_role_defaults_coverage(tmp_path)

    assert [(f.check, f.file, f.message, f.suggestion) for f in findings] == [
        (
            "crossrefs.role-not-in-role-defaults",
            "agents/1-generic/deployer.md",
            "Agent 'deployer' has no entry in config/role-defaults.yaml.",
            "Add a 'deployer:' block under 'roles:' in config/role-defaults.yaml.",
        )
    ]


def test_domain_role_without_default_entry_is_reported(tmp_path):
    """IC-1/IC-8: a domain template is a role, so the gap must be visible."""
    _write_role_defaults(tmp_path, ["developer"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "knowledge/knowledge-ingestor.md")

    findings = check_role_defaults_coverage(tmp_path)

    assert [f.check for f in findings] == ["crossrefs.role-not-in-role-defaults"]
    assert findings[0].file == "agents/1-generic/knowledge/knowledge-ingestor.md"
    assert "knowledge-ingestor" in findings[0].message


# ---------------------------------------------------------------------------
# crossrefs: orphan check (role-defaults entry without a template)
# ---------------------------------------------------------------------------

def test_flat_orphan_message_is_unchanged(tmp_path):
    """Unchanged behavior: a role with no template anywhere stays a warning."""
    _write_role_defaults(tmp_path, ["ghost"])
    _write_role(tmp_path, "developer.md")

    findings = check_role_defaults_has_generic_source(tmp_path)

    assert [(f.check, f.file, f.message, f.suggestion) for f in findings] == [
        (
            "crossrefs.role-defaults-orphan",
            "config/role-defaults.yaml",
            "Role 'ghost' defined in role-defaults.yaml has no "
            "agents/1-generic/ghost.md.",
            "Create agents/1-generic/ghost.md or remove the role entry.",
        )
    ]


def test_domain_role_with_default_entry_is_not_an_orphan(tmp_path):
    """False positive fixed: the template lives in a domain folder."""
    _write_role_defaults(tmp_path, ["developer", "knowledge-ingestor"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "knowledge/knowledge-ingestor.md")

    assert check_role_defaults_has_generic_source(tmp_path) == []


def test_domain_based_on_base_template_is_not_an_orphan(tmp_path):
    """The ``based-on`` exemption also resolves through the helper."""
    _write_role_defaults(tmp_path, ["provider-expert", "claude-expert"])
    _write_role(tmp_path, "se/provider-expert.md")
    platform = tmp_path / "agents" / "2-platform" / "claude-expert.md"
    platform.parent.mkdir(parents=True, exist_ok=True)
    platform.write_text(
        "---\n"
        "name: '{{PREFIX}}claude-expert'\n"
        "based-on: 1-generic/se/provider-expert.md@1.0.0\n"
        "---\n\n# claude-expert\n",
        encoding="utf-8",
    )

    assert check_role_defaults_has_generic_source(tmp_path) == []


# ---------------------------------------------------------------------------
# crossrefs: schema_ref scan (flat glob -> helper)
# ---------------------------------------------------------------------------

def test_schema_ref_in_a_domain_template_is_scanned(tmp_path):
    """IC-8: a domain template is scanned, so a broken ref is an ERROR."""
    _write_role(tmp_path, "developer.md")
    domain_role = _write_role(tmp_path, "knowledge/knowledge-ingestor.md")
    domain_role.write_text(
        domain_role.read_text(encoding="utf-8")
        + '\n```json\n{"schema_ref": "schemas/does-not-exist.json"}\n```\n',
        encoding="utf-8",
    )

    findings = check_schema_refs(tmp_path)

    assert [f.check for f in findings] == ["crossrefs.schema-ref-missing"]
    assert findings[0].file == "agents/1-generic/knowledge/knowledge-ingestor.md"
    assert findings[0].severity.value == "ERROR"


def test_schema_ref_to_a_domain_template_is_found(tmp_path):
    """A ref that names a domain role path resolves (no finding)."""
    _write_role(tmp_path, "knowledge/knowledge-ingestor.md")
    flat_role = _write_role(tmp_path, "developer.md")
    flat_role.write_text(
        flat_role.read_text(encoding="utf-8")
        + '\n```json\n{"schema_ref": '
        '"agents/1-generic/knowledge/knowledge-ingestor.md"}\n```\n',
        encoding="utf-8",
    )

    assert check_schema_refs(tmp_path) == []


# ---------------------------------------------------------------------------
# config_audit: the same domain role has no project-level gap
# ---------------------------------------------------------------------------

def test_domain_role_has_no_config_audit_gap(tmp_path):
    """Plan S4-T3 step 3: neither ``roles_without_template`` nor its reverse."""
    _write_role_defaults(tmp_path, ["knowledge-ingestor"])
    _write_role(tmp_path, "knowledge/knowledge-ingestor.md")
    project = tmp_path / ".meta-config" / "project.yaml"
    project.parent.mkdir(parents=True, exist_ok=True)
    project.write_text("roles:\n  - knowledge-ingestor\n", encoding="utf-8")

    report = audit_config(tmp_path, project)

    assert report.by_category("roles_without_template") == []
    assert report.by_category("role_defaults_without_template") == []
