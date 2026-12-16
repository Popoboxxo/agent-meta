"""Template audit evidence checks and template-kind registration (IC-6, #885).

Covers the corpus digest inventory helper, the three evidence checks
(``templates.audit-evidence-missing`` / ``-stale`` / ``-unreadable``) and the
artifact-kind registration for ``template`` (AC-11, AC-12).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.artifact_locations import (  # noqa: E402
    ALL_KINDS,
    CLASS_REGISTRY,
    ArtifactLocationsError,
    validate_kind,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.consistency.template_audit_evidence import (  # noqa: E402
    CHECK_ID_MISSING,
    CHECK_ID_STALE,
    CHECK_ID_UNREADABLE,
    check_template_audit_evidence,
)
from lib.discovery import corpus_digest  # noqa: E402

_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _fixture_root(tmp_path: Path, roles: tuple[str, ...] = ("alpha-role",)) -> Path:
    root = tmp_path / "repo"
    generic = root / "agents" / "1-generic"
    generic.mkdir(parents=True)
    for role in roles:
        (generic / f"{role}.md").write_text(
            f"---\nname: template-{role}\nversion: \"1.0.0\"\n---\n# {role}\n",
            encoding="utf-8",
        )
    return root


def _evidence_block(corpus: str, templates: int, roles: int, date: str) -> str:
    return (
        f"<!-- template-audit: corpus={corpus} templates={templates} "
        f"roles={roles} date={date} auditor=template-auditor -->\n"
    )


def _write_evidence(root: Path, name: str, content: str) -> Path:
    audits = root / "docs" / "audits"
    audits.mkdir(parents=True, exist_ok=True)
    path = audits / name
    path.write_text(content, encoding="utf-8")
    return path


def _ids(findings) -> list[str]:
    return [f.check for f in findings]


def test_corpus_digest_is_deterministic_and_name_based(tmp_path):
    root = _fixture_root(tmp_path, ("alpha-role", "beta-role"))
    first = corpus_digest(root)
    second = corpus_digest(root)
    assert first == second
    digest, templates, roles = first
    assert digest.startswith("sha256:")
    assert len(digest) == len("sha256:") + 64
    assert (templates, roles) == (2, 2)

    # Content-only change keeps the inventory digest stable (Q4/D5).
    (root / "agents" / "1-generic" / "alpha-role.md").write_text(
        "changed body only\n", encoding="utf-8"
    )
    assert corpus_digest(root) == first

    # Renaming a template changes the digest and the counts.
    (root / "agents" / "1-generic" / "beta-role.md").rename(
        root / "agents" / "1-generic" / "gamma-role.md"
    )
    renamed = corpus_digest(root)
    assert renamed[0] != digest
    assert renamed[1:] == (2, 2)


def test_missing_evidence_without_docs_dir_is_one_missing(tmp_path):
    root = _fixture_root(tmp_path)
    assert not (root / "docs" / "audits").exists()
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_MISSING]
    assert findings[0].severity == Severity.WARNING


def test_missing_evidence_with_empty_docs_dir_is_one_missing(tmp_path):
    root = _fixture_root(tmp_path)
    (root / "docs" / "audits").mkdir(parents=True)
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_MISSING]
    assert findings[0].severity == Severity.WARNING


def test_stale_corpus_is_one_stale_warning(tmp_path):
    root = _fixture_root(tmp_path)
    _write_evidence(
        root,
        "template-2026-12-14-old.md",
        _evidence_block("sha256:" + "0" * 64, 1, 1, "2026-12-14"),
    )
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_STALE]
    assert findings[0].severity == Severity.WARNING


def test_current_corpus_is_clean(tmp_path):
    root = _fixture_root(tmp_path)
    digest, templates, roles = corpus_digest(root)
    _write_evidence(
        root,
        "template-2026-12-14-fresh.md",
        _evidence_block(digest, templates, roles, "2026-12-14"),
    )
    assert check_template_audit_evidence(root) == []


def test_youngest_valid_block_decides(tmp_path):
    root = _fixture_root(tmp_path)
    digest, templates, roles = corpus_digest(root)
    _write_evidence(
        root,
        "template-2026-12-01-old.md",
        _evidence_block("sha256:" + "1" * 64, 1, 1, "2026-12-01"),
    )
    _write_evidence(
        root,
        "template-2026-12-14-new.md",
        _evidence_block(digest, templates, roles, "2026-12-14"),
    )
    assert check_template_audit_evidence(root) == []

    # Newest stale, older fresh -> the youngest decides (stale).
    _write_evidence(
        root,
        "template-2026-12-15-newest.md",
        _evidence_block("sha256:" + "2" * 64, 1, 1, "2026-12-15"),
    )
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_STALE]


def test_broken_block_is_one_unreadable_warning(tmp_path):
    root = _fixture_root(tmp_path)
    _write_evidence(
        root,
        "template-2026-12-14-broken.md",
        "<!-- template-audit: corpus=not-a-digest date=oops -->\n",
    )
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_UNREADABLE]
    assert findings[0].severity == Severity.WARNING


def test_block_without_templates_and_roles_is_unreadable(tmp_path):
    root = _fixture_root(tmp_path)
    digest, _, _ = corpus_digest(root)
    _write_evidence(
        root,
        "template-2026-12-14-incomplete.md",
        _evidence_block(digest, 0, 0, "2026-12-14").replace(
            " templates=0 roles=0", ""
        ),
    )
    findings = check_template_audit_evidence(root)
    assert _ids(findings) == [CHECK_ID_UNREADABLE]
    assert findings[0].severity == Severity.WARNING


def test_template_kind_is_registered_and_class_count_unchanged():
    assert len(ALL_KINDS) == 21
    assert "template" in ALL_KINDS
    assert len(CLASS_REGISTRY) == 23
    assert "template" in CLASS_REGISTRY["audits"].kinds
    assert validate_kind("template", "audits") == "template"
    with pytest.raises(ArtifactLocationsError) as exc:
        validate_kind("template", "reviews")
    assert exc.value.code == "artifact-locations.kind-invalid"


def test_schema_accepts_template_kind_in_audits_class():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    assert "template" in schema["$defs"]["artifactKind"]["enum"]
    config = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
        "artifact-locations": {"classes": {"audits": {"kind": ["template"]}}},
    }
    jsonschema.validate(config, schema)
