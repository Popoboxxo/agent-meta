"""``based-on:`` subpath contract and path resolution in ``config_audit`` (#820).

Covers spec IC-4 (regex with an optional ``<domain>/`` segment, no silent skip
for unresolvable pins) and IC-8 (``config_audit`` resolves templates through
the discovery helper instead of its own flat ``*.md`` glob).

Spec: ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-4, IC-8.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.lib.config_audit import (  # noqa: E402
    _BASED_ON_RE,
    _stem_of,
    audit_config,
)
from scripts.lib.frontmatter import parse_frontmatter_file  # noqa: E402

#: The pre-#820 regex, kept verbatim as the backward-compatibility oracle: a
#: flat pin must produce the identical stem/version through the new contract.
_LEGACY_BASED_ON_RE = re.compile(
    r"^1-generic/(?P<stem>[A-Za-z0-9_-]+)\.md@(?P<version>[\w.\-]+)$"
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _template(version: str = "1.0.0") -> str:
    return (
        f'---\nname: template\nversion: "{version}"\n'
        'description: "role."\n---\n\n# role\n'
    )


def _override(root: Path, name: str, pin: str) -> None:
    _write(
        root / "agents" / "2-platform" / f"{name}.md",
        "---\n"
        f"name: {name}\n"
        'version: "1.0.0"\n'
        f'description: "{name} override (test)."\n'
        f'based-on: "{pin}"\n'
        "---\n\n# override\n",
    )


@pytest.fixture()
def meta_root(tmp_path: Path) -> Path:
    """Minimal agent-meta root with a flat and a domain-scoped template."""
    _write(tmp_path / "agents" / "1-generic" / "developer.md", _template("4.9.1"))
    _write(
        tmp_path / "agents" / "1-generic" / "knowledge" / "knowledge-ingestor.md",
        _template("4.0.0"),
    )
    _write(
        tmp_path / "config" / "role-defaults.yaml",
        "roles:\n  developer:\n    model: powerful\n",
    )
    return tmp_path


def _config_path(root: Path, body: str) -> Path:
    path = root / ".meta-config" / "project.yaml"
    _write(path, body)
    return path


# ---------------------------------------------------------------------------
# IC-4: regex contract
# ---------------------------------------------------------------------------

def test_regex_matches_domain_subpath() -> None:
    match = _BASED_ON_RE.match("1-generic/knowledge/knowledge-ingestor.md@2.1.0")
    assert match is not None
    assert match.group("path") == "knowledge/knowledge-ingestor"
    assert match.group("version") == "2.1.0"
    assert _stem_of(match) == "knowledge-ingestor"


def test_regex_matches_flat_form() -> None:
    match = _BASED_ON_RE.match("1-generic/developer.md@4.9.1")
    assert match is not None
    assert match.group("path") == "developer"
    assert match.group("version") == "4.9.1"
    assert _stem_of(match) == "developer"


def test_regex_rejects_second_domain_level() -> None:
    assert _BASED_ON_RE.match("1-generic/se/backend/deep.md@1.0.0") is None


def test_every_shipped_flat_pin_matches_identically() -> None:
    """All 18 shipped pins stay byte-compatible (AC-6, IC-4)."""
    pins: list[tuple[str, str]] = []
    for path in sorted((_ROOT / "agents" / "2-platform").glob("*.md")):
        pin = parse_frontmatter_file(path).get("based-on")
        if isinstance(pin, str) and pin:
            pins.append((path.name, pin))
    assert len(pins) == 18, [name for name, _ in pins]

    for name, pin in pins:
        legacy = _LEGACY_BASED_ON_RE.match(pin)
        assert legacy is not None, f"{name}: legacy regex no longer matches {pin!r}"
        current = _BASED_ON_RE.match(pin)
        assert current is not None, f"{name}: new regex rejects flat pin {pin!r}"
        assert _stem_of(current) == legacy.group("stem"), name
        assert current.group("version") == legacy.group("version"), name


# ---------------------------------------------------------------------------
# IC-4: resolution of a subpath pin
# ---------------------------------------------------------------------------

def test_stale_check_resolves_domain_subpath_pin(meta_root: Path) -> None:
    _override(
        meta_root, "acme-knowledge-ingestor",
        "1-generic/knowledge/knowledge-ingestor.md@2.0.0",
    )
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))

    stale = report.by_category("stale_platform_overrides")
    assert len(stale) == 1
    assert stale[0].role == "acme-knowledge-ingestor"
    assert stale[0].severity == "warning"
    assert "knowledge-ingestor" in stale[0].message
    assert "2 major version(s) behind" in stale[0].message
    assert report.by_category("based-on.unresolved") == []
    assert report.by_category("based-on.invalid") == []


def test_current_domain_subpath_pin_is_not_stale(meta_root: Path) -> None:
    _override(
        meta_root, "acme-knowledge-ingestor",
        "1-generic/knowledge/knowledge-ingestor.md@4.0.0",
    )
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    assert report.by_category("stale_platform_overrides") == []
    assert report.by_category("based-on.unresolved") == []


def test_unresolved_subpath_pin_is_reported_not_skipped(meta_root: Path) -> None:
    pin = "1-generic/knowledge/gone.md@1.0.0"
    _override(meta_root, "acme-ghost", pin)
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))

    unresolved = report.by_category("based-on.unresolved")
    assert len(unresolved) == 1
    assert unresolved[0].severity == "warning"
    assert unresolved[0].role == "acme-ghost"
    assert pin in unresolved[0].message
    expected = meta_root / "agents" / "1-generic" / "knowledge" / "gone.md"
    assert str(expected) in unresolved[0].message
    # A missing base is its own category -- not a stale-pin finding.
    assert report.by_category("stale_platform_overrides") == []


def test_unresolved_flat_pin_is_reported_not_skipped(meta_root: Path) -> None:
    _override(meta_root, "acme-ghost", "1-generic/gone-flat.md@1.0.0")
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    unresolved = report.by_category("based-on.unresolved")
    assert len(unresolved) == 1
    assert "gone-flat" in unresolved[0].message


@pytest.mark.parametrize(
    "pin",
    [
        "developer.md@1.0.0",          # missing the ``1-generic/`` prefix
        "1-generic/developer.md",      # missing the ``@<version>`` pin
    ],
)
def test_malformed_pin_is_reported_as_invalid(meta_root: Path, pin: str) -> None:
    _override(meta_root, "acme-malformed", pin)
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))

    invalid = report.by_category("based-on.invalid")
    assert len(invalid) == 1
    assert invalid[0].severity == "warning"
    assert pin in invalid[0].message
    assert report.by_category("stale_platform_overrides") == []
    assert report.by_category("based-on.unresolved") == []


def test_pin_findings_are_not_errors(meta_root: Path) -> None:
    """A pin is not a role defect: WARNING keeps ``--validate`` rc-neutral."""
    _override(meta_root, "acme-ghost", "1-generic/knowledge/gone.md@1.0.0")
    _override(meta_root, "acme-malformed", "developer.md@1.0.0")
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    assert report.errors == []


def test_both_readers_accept_the_same_subpath_pin(meta_root: Path) -> None:
    """IC-4: ``config_audit`` and ``consistency.frontmatter`` agree on a pin."""
    from scripts.lib.consistency.frontmatter import check_based_on_stale

    _override(
        meta_root, "acme-knowledge-ingestor",
        "1-generic/knowledge/knowledge-ingestor.md@2.0.0",
    )

    # Reader 1: config_audit resolves the subpath and reports major drift.
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    assert report.by_category("based-on.unresolved") == []
    assert len(report.by_category("stale_platform_overrides")) == 1

    # Reader 2: the consistency scanner resolves the same pin to the same file
    # and compares the pinned version as an exact string (ERROR).
    findings = check_based_on_stale(meta_root)
    assert [finding.check for finding in findings] == ["frontmatter.based-on-stale"]
    assert "knowledge/knowledge-ingestor" in findings[0].message


# ---------------------------------------------------------------------------
# IC-8: domain roles are resolved/seen by the audit
# ---------------------------------------------------------------------------

def test_domain_role_is_not_reported_as_missing_template(meta_root: Path) -> None:
    report = audit_config(
        meta_root,
        _config_path(meta_root, "roles:\n  - developer\n  - knowledge-ingestor\n"),
    )
    assert report.by_category("roles_without_template") == []
    assert report.by_category("deprecated_roles") == []


def test_domain_template_is_seen_by_inventory_check(meta_root: Path) -> None:
    """A domain role without a role-defaults entry must surface (not vanish)."""
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    flagged = {issue.role for issue in report.by_category("templates_without_default")}
    assert flagged == {"knowledge-ingestor"}


def test_domain_template_is_scanned_for_integrity_findings(meta_root: Path) -> None:
    _write(
        meta_root / "agents" / "1-generic" / "knowledge" / "knowledge-ingestor.md",
        _template("4.0.0") + "<persona>\ntext\n</persona>\n</output>\n",
    )
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    unpaired = report.by_category("unpaired_closing_tags")
    assert len(unpaired) == 1
    assert unpaired[0].role == "knowledge-ingestor"


def test_domain_role_defaults_entry_resolves(meta_root: Path) -> None:
    """A role-defaults entry backed by a domain template is not framework drift."""
    _write(
        meta_root / "config" / "role-defaults.yaml",
        "roles:\n  developer:\n    model: powerful\n"
        "  knowledge-ingestor:\n    model: fast\n",
    )
    report = audit_config(meta_root, _config_path(meta_root, "roles:\n  - developer\n"))
    assert report.by_category("role_defaults_without_template") == []
    assert report.by_category("templates_without_default") == []
