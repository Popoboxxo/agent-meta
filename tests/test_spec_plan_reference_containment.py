"""Path-traversal hardening for spec/plan references (#1593).

A ``**Spec:**`` value and a task's ``Files:`` entries are document text and
therefore untrusted: the validator must confine every reference to the project
root. An absolute path, a ``..`` escape or a symlink that resolves outside is
reported as a finding and never opened (the old code resolved ``project_root /
ref`` and probed/read it, turning the validator into a filesystem oracle).

Run: python -m pytest tests/test_spec_plan_reference_containment.py -v
"""
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency import spec_plan  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from lib.consistency.spec_plan import (  # noqa: E402
    _check_approval_markers,
    _check_traceability,
    _contained_reference,
    _test_mapping_haystack,
)
from lib.orchestration import FanoutTask  # noqa: E402


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / "docs" / "specs").mkdir(parents=True)
    (root / "docs" / "plans").mkdir(parents=True)
    return root


# --- _contained_reference matrix ----------------------------------------


def test_relative_reference_inside_the_root_is_resolved(tmp_path):
    root = _project(tmp_path)
    spec = root / "docs" / "specs" / "2026-01-01-x-spec.md"
    spec.write_text("Status: APPROVED\n", encoding="utf-8")

    resolved, rejection = _contained_reference(root, "docs/specs/2026-01-01-x-spec.md")

    assert rejection is None
    assert resolved == spec.resolve()


def test_missing_relative_reference_still_resolves(tmp_path):
    """A plain typo stays "does not exist" -- containment is not existence."""
    root = _project(tmp_path)
    resolved, rejection = _contained_reference(root, "docs/specs/typo-spec.md")
    assert rejection is None
    assert resolved is not None and not resolved.exists()


@pytest.mark.parametrize(
    ("ref", "reason"),
    [
        ("", "empty reference"),
        ("   ", "empty reference"),
        ("/etc/passwd", "absolute path"),
        ("C:\\Windows\\win.ini", "absolute path"),
        ("//server/share/settings.json", "absolute path"),
        ("docs/../../outside-spec.md", "resolves outside the project root"),
        ("../../../etc/passwd", "resolves outside the project root"),
    ],
)
def test_escaping_or_absolute_reference_is_rejected(tmp_path, ref, reason):
    root = _project(tmp_path)
    resolved, rejection = _contained_reference(root, ref)
    assert resolved is None
    assert rejection == reason


@pytest.mark.skipif(os.name == "nt", reason="symlink semantics differ on Windows")
def test_symlink_escaping_the_root_is_rejected(tmp_path):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret-spec.md").write_text("Status: APPROVED\n", encoding="utf-8")
    os.symlink(outside, root / "linked")

    resolved, rejection = _contained_reference(root, "linked/secret-spec.md")

    assert resolved is None
    assert rejection == "resolves outside the project root"


# --- _check_traceability ------------------------------------------------


def _plan_with_ref(root: Path, ref: str) -> tuple[Path, dict, list]:
    plan = root / "docs" / "plans" / "2026-01-01-x-plan.md"
    text = f"# Plan\n\n**Spec:** {ref}\n\n### Task 1: Do it\n"
    plan.write_text(text, encoding="utf-8")
    return plan, {plan: text}, []


def test_traceability_reports_an_absolute_spec_reference(tmp_path):
    root = _project(tmp_path)
    plan, texts, findings = _plan_with_ref(root, "/etc/passwd")

    _check_traceability(root, [], [plan], texts, False, findings)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.check == "spec_plan_traceability"
    assert "not a project-relative path (absolute path)" in finding.message


def test_traceability_reports_a_dotdot_escape(tmp_path):
    root = _project(tmp_path)
    plan, texts, findings = _plan_with_ref(root, "../../outside-spec.md")

    _check_traceability(root, [], [plan], texts, False, findings)

    assert len(findings) == 1
    assert "resolves outside the project root" in findings[0].message


def test_traceability_keeps_the_missing_file_message_for_relative_refs(tmp_path):
    root = _project(tmp_path)
    plan, texts, findings = _plan_with_ref(root, "docs/specs/typo-spec.md")

    _check_traceability(root, [], [plan], texts, False, findings)

    assert len(findings) == 1
    assert findings[0].message == "referenced spec 'docs/specs/typo-spec.md' does not exist"


def test_traceability_accepts_a_contained_reference(tmp_path):
    root = _project(tmp_path)
    spec = root / "docs" / "specs" / "2026-01-01-x-spec.md"
    spec.write_text("Status: APPROVED\n", encoding="utf-8")
    plan, texts, findings = _plan_with_ref(root, "docs/specs/2026-01-01-x-spec.md")
    texts[spec] = spec.read_text(encoding="utf-8")

    _check_traceability(root, [spec], [plan], texts, False, findings)

    assert findings == []


# --- _check_approval_markers -------------------------------------------


def test_approval_markers_never_read_outside_the_root(tmp_path, monkeypatch):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "spec.md").write_text("Status: APPROVED\n", encoding="utf-8")
    plan, texts, findings = _plan_with_ref(root, "../outside/spec.md")

    reads: list[Path] = []
    monkeypatch.setattr(spec_plan, "_read_optional", lambda p: reads.append(p))

    _check_approval_markers(root, [plan], texts, findings)

    assert reads == []
    assert findings == []


def test_approval_markers_still_flag_an_unapproved_contained_spec(tmp_path):
    root = _project(tmp_path)
    spec = root / "docs" / "specs" / "2026-01-01-x-spec.md"
    spec.write_text("Status: DRAFT\n", encoding="utf-8")
    plan, texts, findings = _plan_with_ref(root, "docs/specs/2026-01-01-x-spec.md")

    _check_approval_markers(root, [plan], texts, findings)

    assert len(findings) == 1
    assert findings[0].check == "spec_plan_approval_marker"
    assert findings[0].severity == Severity.ERROR


# --- _test_mapping_haystack --------------------------------------------


def test_test_mapping_never_reads_a_files_entry_outside_the_root(tmp_path, monkeypatch):
    root = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "test_leak.py").write_text("def test_leak():\n    pass\n", encoding="utf-8")
    task = FanoutTask(
        task_id="task-1",
        target_agent="developer",
        prompt="Do it",
        files_touched=("../outside/test_leak.py",),
    )

    reads: list[Path] = []
    monkeypatch.setattr(spec_plan, "_read_optional", lambda p: reads.append(p))

    haystack = _test_mapping_haystack(root, "", [task])

    assert reads == []
    assert "test_leak" not in haystack
