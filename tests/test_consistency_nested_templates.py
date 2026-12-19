"""Tests for the role-discovery consistency module (IC-3, S4-T1, #820).

Covers the four stable finding IDs of ``lib.consistency.discovery``:

* ``discovery.duplicate-role-stem`` — ERROR, one finding per duplicated stem,
  message names **both** ``rel_source`` paths (AC-5).
* ``discovery.unknown-domain-folder`` — ERROR for a folder that is not declared
  in ``config/domains.yaml`` *and* for any folder below a domain folder
  (depth >= 2 is not supported, OQ-3/D1).
* ``discovery.domains-unreadable`` — ERROR when the allowlist is missing,
  unparsable or not a ``domains:`` list (fail-closed, AC-13).
* ``discovery.domain-inventory`` — INFO per domain, only when at least one
  domain folder exists (AC-13); a declared-but-unused domain stays INFO, so
  the check never turns a preparation entry into a failure.

Baseline (AC-13/AC-15): the shipped tree has no domain folder at all, so it
must yield **zero** ``discovery.*`` findings — the check is registered without
changing the current exit code.

Run: python3 -m pytest tests/test_consistency_nested_templates.py -q
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib.consistency.discovery import (  # noqa: E402
    CHECK_DOMAIN_INVENTORY,
    CHECK_DOMAINS_UNREADABLE,
    CHECK_DUPLICATE_ROLE_STEM,
    CHECK_UNKNOWN_DOMAIN_FOLDER,
    check_discovery,
    check_domain_folders,
    check_duplicate_role_stems,
)
from lib.consistency.report import Finding, Severity  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write_allowlist(root: Path, domains: list[str] | str | None) -> Path:
    """Write ``config/domains.yaml``; ``None`` leaves the file absent."""
    path = root / "config" / "domains.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    if domains is None:
        return path
    if isinstance(domains, str):
        path.write_text(domains, encoding="utf-8")
    else:
        body = "".join(f"  - {name}\n" for name in domains)
        path.write_text(f"domains:\n{body}", encoding="utf-8")
    return path


def _write_role(root: Path, rel: str, name: str | None = None) -> Path:
    """Create a role template at ``agents/1-generic/<rel>``."""
    path = root / "agents" / "1-generic" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    stem = name or path.stem
    path.write_text(
        f"---\nname: {stem}\nversion: 1.0.0\n---\n\n# {stem}\n",
        encoding="utf-8",
    )
    return path


def _by_check(findings: list[Finding], check: str) -> list[Finding]:
    return [finding for finding in findings if finding.check == check]


def _errors(findings: list[Finding]) -> list[Finding]:
    return [finding for finding in findings if finding.severity is Severity.ERROR]


def _load_runner():
    """Load ``scripts/consistency-check.py`` (hyphen in the filename)."""
    path = _SCRIPTS / "consistency-check.py"
    spec = importlib.util.spec_from_file_location(
        "consistency_check_discovery_under_test", path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# discovery.duplicate-role-stem (ERROR, AC-5)
# ---------------------------------------------------------------------------

def test_duplicate_stem_across_domains_is_one_error(tmp_path):
    _write_allowlist(tmp_path, ["knowledge", "governance"])
    _write_role(tmp_path, "knowledge/deployer.md")
    _write_role(tmp_path, "governance/deployer.md")

    findings = check_discovery(tmp_path)
    duplicates = _by_check(findings, CHECK_DUPLICATE_ROLE_STEM)

    assert len(duplicates) == 1
    duplicate = duplicates[0]
    assert duplicate.severity is Severity.ERROR
    assert "role stem 'deployer' exists in 2 locations" in duplicate.message
    assert "agents/1-generic/knowledge/deployer.md" in duplicate.message
    assert "agents/1-generic/governance/deployer.md" in duplicate.message
    assert duplicate.suggestion


def test_duplicate_stem_flat_and_domain_is_reported(tmp_path):
    _write_allowlist(tmp_path, ["se"])
    _write_role(tmp_path, "deployer.md")
    _write_role(tmp_path, "se/deployer.md")

    duplicates = _by_check(check_discovery(tmp_path), CHECK_DUPLICATE_ROLE_STEM)

    assert len(duplicates) == 1
    assert "agents/1-generic/deployer.md" in duplicates[0].message
    assert "agents/1-generic/se/deployer.md" in duplicates[0].message


def test_unique_stems_produce_no_duplicate_finding(tmp_path):
    _write_allowlist(tmp_path, ["se"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "se/reviewer.md")

    assert _by_check(check_discovery(tmp_path), CHECK_DUPLICATE_ROLE_STEM) == []


# ---------------------------------------------------------------------------
# discovery.unknown-domain-folder (ERROR)
# ---------------------------------------------------------------------------

def test_undeclared_domain_folder_is_error(tmp_path):
    _write_allowlist(tmp_path, ["se"])
    _write_role(tmp_path, "knowledge/deployer.md")

    unknown = _by_check(check_discovery(tmp_path), CHECK_UNKNOWN_DOMAIN_FOLDER)

    assert len(unknown) == 1
    assert unknown[0].severity is Severity.ERROR
    assert "'knowledge'" in unknown[0].message
    assert "config/domains.yaml" in unknown[0].message
    assert unknown[0].suggestion


def test_invalid_domain_folder_name_is_reported(tmp_path):
    """A folder the role-id grammar cannot address must not vanish silently."""
    _write_allowlist(tmp_path, ["se"])
    _write_role(tmp_path, "Knowledge/deployer.md")

    unknown = _by_check(check_discovery(tmp_path), CHECK_UNKNOWN_DOMAIN_FOLDER)

    assert len(unknown) == 1
    assert "'Knowledge'" in unknown[0].message
    assert "[a-z][a-z0-9-]*" in unknown[0].suggestion


def test_folder_below_a_domain_is_error_max_depth_one(tmp_path):
    _write_allowlist(tmp_path, ["se"])
    _write_role(tmp_path, "se/backend/deployer.md")

    unknown = _by_check(check_discovery(tmp_path), CHECK_UNKNOWN_DOMAIN_FOLDER)

    assert len(unknown) == 1
    assert unknown[0].severity is Severity.ERROR
    assert "agents/1-generic/se/backend" in unknown[0].message
    assert "max depth 1" in unknown[0].message
    assert unknown[0].suggestion


# ---------------------------------------------------------------------------
# discovery.domains-unreadable (ERROR, AC-13 fail-closed)
# ---------------------------------------------------------------------------

def test_missing_allowlist_is_error_and_skips_unknown_folder(tmp_path):
    _write_allowlist(tmp_path, None)
    _write_role(tmp_path, "se/deployer.md")

    findings = check_discovery(tmp_path)
    unreadable = _by_check(findings, CHECK_DOMAINS_UNREADABLE)

    assert len(unreadable) == 1
    assert unreadable[0].severity is Severity.ERROR
    assert "config/domains.yaml" in unreadable[0].file
    assert "config/domains.yaml" in unreadable[0].message
    assert unreadable[0].suggestion
    # Without an allowlist every folder would look "unknown"; one root cause
    # finding is enough, no follow-up noise.
    assert _by_check(findings, CHECK_UNKNOWN_DOMAIN_FOLDER) == []


@pytest.mark.parametrize(
    "content",
    [
        "domains: not-a-list\n",
        "domains:\n  - se\n  - 7\n",
        "- se\n- knowledge\n",
        "domains: [se\n",
    ],
)
def test_broken_allowlist_is_error(tmp_path, content):
    _write_allowlist(tmp_path, content)
    _write_role(tmp_path, "se/deployer.md")

    unreadable = _by_check(check_discovery(tmp_path), CHECK_DOMAINS_UNREADABLE)

    assert len(unreadable) == 1
    assert unreadable[0].severity is Severity.ERROR


# ---------------------------------------------------------------------------
# discovery.domain-inventory (INFO, only with an existing domain folder)
# ---------------------------------------------------------------------------

def test_declared_but_unused_domain_is_info_only(tmp_path):
    _write_allowlist(tmp_path, ["se", "knowledge"])
    _write_role(tmp_path, "se/deployer.md")

    findings = check_discovery(tmp_path)
    inventory = _by_check(findings, CHECK_DOMAIN_INVENTORY)

    assert _errors(findings) == []
    assert {finding.severity for finding in inventory} == {Severity.INFO}
    messages = {finding.message for finding in inventory}
    assert "domain 'se': 1 role(s)" in messages
    assert "domain 'knowledge': 0 role(s)" in messages


def test_no_domain_folder_yields_no_discovery_findings(tmp_path):
    """AC-13/AC-15: declarations without folders are silent."""
    _write_allowlist(tmp_path, ["se", "knowledge"])
    _write_role(tmp_path, "developer.md")

    assert check_discovery(tmp_path) == []


def test_shipped_tree_has_no_discovery_findings():
    """Baseline: the repository has no domain folder yet (rc must stay 0)."""
    assert check_discovery(_REPO_ROOT) == []


# ---------------------------------------------------------------------------
# B21: one role-tree scan per check run
# ---------------------------------------------------------------------------

def test_check_discovery_scans_the_role_tree_once(tmp_path, monkeypatch):
    """B21: the check walks ``agents/1-generic`` once, not three times."""
    from lib import discovery as role_discovery

    calls: list[int] = []
    original = role_discovery._scan

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(role_discovery, "_scan", counting)
    _write_allowlist(tmp_path, ["knowledge"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "knowledge/developer.md")
    _write_role(tmp_path, "notdeclared/deep/role.md", name="role")

    check_discovery(tmp_path)

    assert len(calls) == 1


def test_single_scan_output_matches_the_per_check_scans(tmp_path):
    """B21: reusing one scan must not change a single finding."""
    _write_allowlist(tmp_path, ["knowledge", "orphan"])
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "knowledge/developer.md")
    _write_role(tmp_path, "notdeclared/role.md")
    _write_role(tmp_path, "notdeclared/deep/deep-role.md", name="deep-role")

    combined = check_discovery(tmp_path)
    individual = (
        check_duplicate_role_stems(tmp_path) + check_domain_folders(tmp_path)
    )

    def key(finding: Finding):
        return (finding.check, finding.severity, finding.file, finding.message)

    assert [key(f) for f in combined] == [key(f) for f in individual]


# ---------------------------------------------------------------------------
# Registration (run_checks) and collect_agent_files
# ---------------------------------------------------------------------------

def test_check_registered_in_run_checks(monkeypatch):
    module = _load_runner()
    sentinel = Finding(
        Severity.ERROR,
        CHECK_DUPLICATE_ROLE_STEM,
        "sentinel.md",
        "discovery sentinel",
    )
    monkeypatch.setattr(module, "check_discovery", lambda root: [sentinel])

    assert sentinel in module.run_checks(_REPO_ROOT)


def test_collect_agent_files_includes_domain_roles(tmp_path):
    module = _load_runner()
    _write_role(tmp_path, "developer.md")
    _write_role(tmp_path, "se/deployer.md")
    (tmp_path / "agents" / "2-platform").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agents" / "2-platform" / "developer.md").write_text(
        "---\nname: developer\n---\n", encoding="utf-8"
    )

    files = module.collect_agent_files(tmp_path)
    rels = sorted(path.relative_to(tmp_path).as_posix() for path in files)

    assert rels == [
        "agents/1-generic/developer.md",
        "agents/1-generic/se/deployer.md",
        "agents/2-platform/developer.md",
    ]

    only = module.collect_agent_files(tmp_path, {"agents/1-generic/se/deployer.md"})

    assert [path.relative_to(tmp_path).as_posix() for path in only] == [
        "agents/1-generic/se/deployer.md"
    ]


def test_reserved_files_stay_out_of_collect_agent_files(tmp_path):
    module = _load_runner()
    _write_role(tmp_path, "se/deployer.md")
    (tmp_path / "agents" / "1-generic" / "se" / "_README.md").write_text(
        "# reserved\n", encoding="utf-8"
    )

    rels = [
        path.relative_to(tmp_path).as_posix()
        for path in module.collect_agent_files(tmp_path)
    ]

    assert rels == ["agents/1-generic/se/deployer.md"]
