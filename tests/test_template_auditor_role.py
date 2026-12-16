"""Text guard for the template-auditor role template (IC-7, #885).

Pure text checks: the three refuted gap sentences are gone, the measured
remaining limits are named, the size checks and the audit evidence path are
referenced through the matrix placeholder, and every check id the role names
exists in code or in the coverage-matrix guide.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.artifact_locations import check_artifact_locations  # noqa: E402

ROLE_PATH = _REPO_ROOT / "agents" / "1-generic" / "template-auditor.md"
CONSISTENCY_DIR = _REPO_ROOT / "scripts" / "lib" / "consistency"
GUIDE_PATH = _REPO_ROOT / "docs" / "guides" / "features" / "consistency-check.md"

REFUTED_GAPS = (
    "Plattform-Schicht ist ungeprüft",
    "_HANDOFF_RE` erfasst keine deutschen Imperative",
    "Whitelist automatisch erlaubt",
)
FILE_EXTENSIONS = (".md", ".py", ".yaml", ".yml", ".json", ".toml", ".sh", ".log")
ID_RE = re.compile(r"(?<![A-Za-z0-9_/.-])([a-z][a-z-]*\.[a-z][a-z-]*)(?![A-Za-z0-9_/-])")
QUOTED_RE = re.compile(r"[\"']([a-z][a-z-]*\.[a-z][a-z-]*)[\"']")


def _text() -> str:
    return ROLE_PATH.read_text(encoding="utf-8")


def _section(number: int) -> str:
    pattern = rf"^## {number}\..*?(?=^## |\Z)"
    match = re.search(pattern, _text(), re.MULTILINE | re.DOTALL)
    assert match, f"role section ## {number}. not found"
    return match.group(0)


def _known_check_ids() -> set[str]:
    known: set[str] = set()
    for path in CONSISTENCY_DIR.glob("*.py"):
        known.update(QUOTED_RE.findall(path.read_text(encoding="utf-8")))
    known.update(QUOTED_RE.findall(GUIDE_PATH.read_text(encoding="utf-8")))
    known.update(re.findall(r"`([a-z][a-z-]*\.[a-z][a-z-]*)`", GUIDE_PATH.read_text(encoding="utf-8")))
    return known


def test_refuted_gap_sentences_are_gone():
    text = _text()
    for sentence in REFUTED_GAPS:
        assert sentence not in text, f"refuted gap sentence still present: {sentence}"


def test_section_4_names_measured_remaining_limits_and_dispatch_phrases():
    section = _section(4)
    for term in ("report-only", "fail-soft", "RUNTIME_EXEMPT"):
        assert term in section, f"§4 missing measured limit: {term}"
    for phrase in ("delegier", "beauftrag", "übergib", "weise"):
        assert phrase in section, f"§4 missing German dispatch phrase: {phrase}"
    assert "_SCOPE_GLOBS" in section
    assert "config/active-set-references.yaml" in section
    assert "docs/guides/features/consistency-check.md" in section


def test_section_3_9_references_both_size_checks():
    section = _section(3)
    row = next(
        (line for line in section.splitlines() if "| 3.9 |" in line),
        None,
    )
    assert row, "§3.9 row not found"
    assert "templates.size-lines" in row
    assert "templates.size-bytes" in row
    assert "Schwelle dort, nicht hier" in row


def test_section_2_names_gate_and_evidence_location_placeholder():
    section = _section(2)
    assert "consistency-check.py" in section
    assert "{{ARTIFACT_AUDITS_DIR}}/template-<YYYY-MM-DD>-<topic>.md" in section
    assert "kind: template" in section
    assert "template-audit" in section


def test_section_6_uses_canonical_three_part_report_sentence():
    section = _section(6)
    assert "{{ARTIFACT_AUDITS_DIR}}/template-<YYYY-MM-DD>-<topic>.md" in section
    assert "kind: template" in section
    assert "return path only" in section
    assert "{{TMP_SINK_PATH}}/" in section


def test_section_4_has_no_matrix_copy():
    section = _section(4)
    assert "| `templates." not in section
    assert "| Check-ID |" not in section


def test_every_named_check_id_exists_in_code_or_guide():
    known = _known_check_ids()
    text = _text()
    candidates = {
        token
        for token in ID_RE.findall(text)
        if "/" not in token and not token.endswith(FILE_EXTENSIONS)
    }
    unknown = sorted(candidates - known)
    assert not unknown, f"unknown check ids in role template: {unknown}"


def test_role_has_no_literal_docs_audits_write_path(tmp_path):
    findings = check_artifact_locations(_REPO_ROOT, tmp_path, {})
    offenders = [
        finding for finding in findings
        if finding.check == "artifact-locations.literal-path"
        and finding.file == "agents/1-generic/template-auditor.md"
    ]
    assert not offenders, f"literal audit path in role: {offenders}"
