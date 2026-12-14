"""Domain-subfolder coverage for the three path-based consistency scanners (IC-8).

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-8 / AC-11, issue
#1573 inside the #820 framing. The three scanners below used to resolve role
templates with a flat path or a flat glob, so a template in
``agents/1-generic/<domain>/<role>.md`` was **silently** skipped — a
false-negative that looks like a green run:

* ``provider_literals`` — the scan globs were ``agents/1-generic/*.md`` only.
* ``issue_labels`` — ``_FRAMEWORK_ROOT / "agents/1-generic" / f"{role}.md"``.
* ``project_context_injection`` — same path build, plus a flat artifact glob.

Each scanner has a red/green pair here: the nested template carries a violation
and the check must report it (before the fix: no finding at all). A flat
counterpart per scanner pins that the fix did not narrow the existing scope, and
the artifact cases pin that rendered output (flat by contract, AC-9) is still
inspected for roles without a generic template (``{{PREFIX}}``-generated
2-platform roles).

The last section is the actual #1573 protection: a meta guard that fails when a
new flat role glob appears under ``scripts/lib/consistency/``.

Run: python3 -m pytest tests/test_consistency_scanners_nested.py -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency import (  # noqa: E402
    issue_labels,
    project_context_injection,
    provider_literals,
)
from lib.consistency.report import Severity  # noqa: E402

_CONSISTENCY_DIR = _SCRIPTS / "lib" / "consistency"

_PROVIDERS = {
    "Claude": {"agents_dir": ".claude/agents", "context_file": "CLAUDE.md"},
}
_AGENTS_DIR = ".claude/agents"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_role(root: Path, rel: str, body: str) -> Path:
    """Create a role template under ``agents/1-generic/<rel>``."""
    return _write(root / "agents" / "1-generic" / rel, body)


def _write_role_registry(root: Path, roles: list[str]) -> Path:
    """Write a minimal ``config/role-defaults.yaml`` role registry.

    ``resolve_project_context_scope`` validates configured role names against
    the registry of the framework root, so a fixture role must be registered
    there before the whitelist/orchestrator branch can resolve it.
    """
    body = "".join(f"  {role}:\n    workflow_tier: required\n" for role in roles)
    return _write(root / "config" / "role-defaults.yaml", f"roles:\n{body}")


def _write_provider_config(root: Path) -> None:
    _write(
        root / "config" / "ai-providers.yaml",
        "providers:\n"
        "  Claude:\n"
        "    agents_dir: .claude/agents\n"
        "    context_file: CLAUDE.md\n",
    )


def _by_check(findings, check: str) -> list:
    return [finding for finding in findings if finding.check == check]


# ---------------------------------------------------------------------------
# provider_literals — the scan set comes from the discovery helper
# ---------------------------------------------------------------------------

def test_provider_literal_in_domain_template_is_reported(tmp_path):
    """Red before IC-8: the nested template was outside ``_SCAN_GLOBS``."""
    _write_provider_config(tmp_path)
    _write_role(
        tmp_path,
        "knowledge/deployer.md",
        "---\nname: deployer\n---\n\nDelegate to Claude for the review.\n",
    )

    findings = provider_literals.check_provider_literal(tmp_path)

    assert len(findings) == 1
    assert findings[0].severity is Severity.ERROR
    assert findings[0].check == provider_literals.CHECK_ID
    assert findings[0].file == "agents/1-generic/knowledge/deployer.md"
    assert "Claude" in findings[0].message


def test_provider_literal_in_flat_template_is_still_reported(tmp_path):
    """No narrowing: the flat scope stays in place."""
    _write_provider_config(tmp_path)
    _write_role(tmp_path, "developer.md", "Delegate to Claude.\n")

    findings = provider_literals.check_provider_literal(tmp_path)

    assert [finding.file for finding in findings] == ["agents/1-generic/developer.md"]


def test_reserved_reference_files_stay_in_scope(tmp_path):
    """``_``-prefixed resources were scanned by the old glob and must stay so."""
    _write_provider_config(tmp_path)
    _write_role(tmp_path, "_reference-agent.md", "Reference for Claude.\n")

    findings = provider_literals.check_provider_literal(tmp_path)

    assert [finding.file for finding in findings] == [
        "agents/1-generic/_reference-agent.md"
    ]


def test_provider_literal_allow_list_matches_nested_rel_source(tmp_path):
    """The allow list keeps working because it is compared against ``rel_source``."""
    _write_provider_config(tmp_path)
    _write(tmp_path / "config" / "active-set-references.yaml",
           "provider_literal_allow:\n  - 'agents/1-generic/knowledge/*.md'\n")
    _write_role(tmp_path, "knowledge/deployer.md", "Delegate to Claude.\n")

    assert provider_literals.check_provider_literal(tmp_path) == []


# ---------------------------------------------------------------------------
# issue_labels — rule 5 (placeholder) and rule 4 (literal) resolve nested roles
# ---------------------------------------------------------------------------

def test_issue_label_placeholder_rule_resolves_domain_template(tmp_path, monkeypatch):
    """Red before IC-8: the flat path missed ``knowledge/feedback.md``."""
    monkeypatch.setattr(issue_labels, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "knowledge/feedback.md", "# feedback without placeholders\n")

    findings = issue_labels._placeholder_findings()

    assert len(findings) == 1
    assert findings[0].check == "issue-labels.role-placeholder-missing"
    assert findings[0].file == "agents/1-generic/knowledge/feedback.md"
    assert "{{ISSUE_TAXONOMY_TABLE}}" in findings[0].message


def test_issue_label_placeholder_rule_is_silent_for_complete_nested_role(
    tmp_path, monkeypatch,
):
    """No false positive: a complete nested template yields no finding."""
    monkeypatch.setattr(issue_labels, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(
        tmp_path,
        "knowledge/feedback.md",
        "# feedback\n\n{{ISSUE_TAXONOMY_TABLE}}\n",
    )

    assert issue_labels._placeholder_findings() == []


def test_issue_label_placeholder_rule_keeps_flat_message(tmp_path, monkeypatch):
    """The flat message path stays ``agents/1-generic/<role>.md`` (no drift)."""
    monkeypatch.setattr(issue_labels, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "feedback.md", "# feedback\n")

    findings = issue_labels._placeholder_findings()

    assert [finding.file for finding in findings] == ["agents/1-generic/feedback.md"]


def test_issue_label_literal_rule_resolves_domain_template(tmp_path, monkeypatch):
    """Rule 4 sees a hardcoded label literal in a nested role template."""
    from lib.issue_conventions import resolve_issue_conventions

    config = {"issue-conventions": {"enabled": True, "adapter": "github"}}
    resolved = resolve_issue_conventions(config, _REPO_ROOT)
    labels, values = issue_labels._active_label_candidates(resolved)
    literal = next(iter(labels or values), None)
    assert literal, "the default taxonomy must expose at least one label literal"

    monkeypatch.setattr(issue_labels, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "knowledge/feedback.md", f"Apply `{literal}` here.\n")

    findings = issue_labels._literal_findings(resolved)

    assert [finding.file for finding in findings] == [
        "agents/1-generic/knowledge/feedback.md"
    ]
    assert findings[0].check == "issue-labels.template-literal"


# ---------------------------------------------------------------------------
# project_context_injection — template resolution and artifact enumeration
# ---------------------------------------------------------------------------

def _pc_config(section: dict) -> dict:
    return {
        "ai-providers": ["Claude"],
        "project-context-injection": section,
    }


def test_whitelist_role_with_nested_template_without_placeholder_warns(
    tmp_path, monkeypatch,
):
    """Red before IC-8: the missing flat file made ``_has_placeholder`` lie."""
    monkeypatch.setattr(project_context_injection, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "knowledge/deployer.md", "# deployer without placeholder\n")
    _write_role_registry(tmp_path, ["deployer"])

    findings = project_context_injection.check_project_context_injection(
        tmp_path,
        config=_pc_config({"mode": "core+whitelist", "whitelist": ["deployer"]}),
        provider_config=_PROVIDERS,
    )

    hits = _by_check(findings, "project-context-injection.whitelist-no-effect")
    assert len(hits) == 1
    assert hits[0].severity is Severity.WARNING
    assert hits[0].file == "agents/1-generic/knowledge/deployer.md"
    assert "{{PROJECT_CONTEXT}}" in hits[0].message


def test_whitelist_role_with_nested_template_placeholder_is_silent(
    tmp_path, monkeypatch,
):
    """No false positive for a nested template that carries the placeholder."""
    monkeypatch.setattr(project_context_injection, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(
        tmp_path,
        "knowledge/deployer.md",
        "# deployer\n\n{{PROJECT_CONTEXT}}\n",
    )

    findings = project_context_injection.check_project_context_injection(
        tmp_path,
        config=_pc_config({"mode": "core+whitelist", "whitelist": ["deployer"]}),
        provider_config=_PROVIDERS,
    )

    assert _by_check(findings, "project-context-injection.whitelist-no-effect") == []


def test_orchestrator_role_with_nested_template_without_placeholder_warns(
    tmp_path, monkeypatch,
):
    """The orchestrator-role branch resolves through the same helper."""
    monkeypatch.setattr(project_context_injection, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "se/planner.md", "# planner without placeholder\n")
    _write_role_registry(tmp_path, ["planner"])

    findings = project_context_injection.check_project_context_injection(
        tmp_path,
        config=_pc_config({"orchestrator-roles": ["planner"]}),
        provider_config=_PROVIDERS,
    )

    hits = _by_check(findings, "project-context-injection.orchestrator-role-no-template")
    assert len(hits) == 1
    assert hits[0].file == "agents/1-generic/se/planner.md"


def test_rendered_artifact_in_domain_folder_is_checked(tmp_path, monkeypatch):
    """A domain-mirrored artifact must not be skipped by a flat artifact glob."""
    monkeypatch.setattr(project_context_injection, "_FRAMEWORK_ROOT", tmp_path)
    _write_role(tmp_path, "knowledge/deployer.md", "# deployer\n\n{{PROJECT_CONTEXT}}\n")
    _write(
        tmp_path / _AGENTS_DIR / "knowledge" / "deployer.md",
        "body without pointer\n",
    )

    findings = project_context_injection.check_project_context_injection(
        tmp_path, config=_pc_config({"mode": "core"}), provider_config=_PROVIDERS
    )

    hits = _by_check(findings, "project-context-injection.pointer-missing")
    assert [finding.file for finding in hits] == [
        f"{_AGENTS_DIR}/knowledge/deployer.md"
    ]


def test_rendered_artifact_without_generic_template_is_still_checked(tmp_path, monkeypatch):
    """``{{PREFIX}}``-generated roles have no 1-generic template of their own.

    The artifact list therefore stays directory-driven: a template-only list
    would drop every ``based-on`` product (``hacs-developer`` and friends).
    """
    monkeypatch.setattr(project_context_injection, "_FRAMEWORK_ROOT", tmp_path)
    _write(
        tmp_path / _AGENTS_DIR / "hacs-developer.md",
        "body without pointer\n",
    )

    findings = project_context_injection.check_project_context_injection(
        tmp_path, config=_pc_config({"mode": "core"}), provider_config=_PROVIDERS
    )

    hits = _by_check(findings, "project-context-injection.pointer-missing")
    assert [finding.file for finding in hits] == [f"{_AGENTS_DIR}/hacs-developer.md"]


# ---------------------------------------------------------------------------
# Meta guard (#1573): no new flat role glob under scripts/lib/consistency/
# ---------------------------------------------------------------------------

#: Documented exceptions: a role glob is allowed here (with the reason).
_GLOB_ALLOW = {
    # The single source of role discovery owns the tree walk (iterdir-based);
    # it may name the role root because it *is* the role root resolver.
    "discovery.py": "role discovery itself (single source, IC-1/IC-2)",
}

#: One quoted literal that names the generic role directory.
_ROLE_PATH_LITERAL = re.compile(r"""["']([^"'\n]*1-generic[^"'\n]*)["']""")

#: The three scanners must resolve roles through the helper, never by path build.
_SCANNER_MODULES = ("provider_literals.py", "issue_labels.py",
                    "project_context_injection.py")


def _flat_role_globs() -> dict:
    """``{filename: [offending literals]}`` for role globs in the scanners."""
    offenders: dict = {}
    for path in sorted(_CONSISTENCY_DIR.glob("*.py")):
        if path.name in _GLOB_ALLOW:
            continue
        hits = [
            literal
            for literal in _ROLE_PATH_LITERAL.findall(path.read_text(encoding="utf-8"))
            if "*" in literal or "?" in literal
        ]
        if hits:
            offenders[path.name] = hits
    return offenders


def test_no_flat_role_glob_in_consistency_modules():
    """A glob that names ``1-generic`` is a new silent false-negative (#1573)."""
    assert _flat_role_globs() == {}


def test_scanners_resolve_roles_through_the_discovery_helper():
    """Each scanner imports the helper instead of rebuilding a template path."""
    for name in _SCANNER_MODULES:
        source = (_CONSISTENCY_DIR / name).read_text(encoding="utf-8")
        assert ("role_path" in source) or ("iter_role_templates" in source), name


def test_scanners_do_not_glob_the_generic_tree():
    """No scanner builds its own role glob (the historic bug class)."""
    for name in _SCANNER_MODULES:
        source = (_CONSISTENCY_DIR / name).read_text(encoding="utf-8")
        assert "iter_role_templates" in source or "role_path" in source, name
        for line in source.splitlines():
            if ".glob(" in line or ".rglob(" in line:
                assert "1-generic" not in line, f"{name}: {line.strip()}"


@pytest.mark.parametrize("name", sorted(_GLOB_ALLOW))
def test_allow_listed_module_exists(name):
    """The allow list must name a real module (no dead exceptions)."""
    assert (_CONSISTENCY_DIR / name).is_file()
