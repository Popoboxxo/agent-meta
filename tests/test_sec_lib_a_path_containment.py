"""Red-first tests for lib security decision 1: strict fail-closed containment.

Every resolver that turns configured data into a filesystem read must refuse a
path that is absolute, carries ``..`` or escapes the project root through a
symlink — it reports a finding instead of reading. These tests pin that
behavior per module (artifact_validate, doctor_detectors, context_size,
se_cascade, progress_paths, checkpoint store, tmp_paths) and the already-fixed
issue-adapter path validation (query/fragment).

Root shape is part of the contract: a relative or symlinked project root must
produce the same targets and findings as an absolute one (no ``ValueError``,
no silent empty list), an in-root symlink stays a valid target, and an
artifact that cannot be checked is reported instead of dropped.

Run: python3 -m pytest tests/test_sec_lib_a_path_containment.py -q
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import artifact_validate, tmp_paths  # noqa: E402
from lib.checkpoint import Checkpoint, CheckpointPathError, CheckpointStore  # noqa: E402
from lib.consistency import context_size, se_cascade  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from lib.doctor_detectors import (  # noqa: E402
    DetectorSkipped,
    detect_path_exists,
    detect_regex,
    target_files,
)
from lib.doctor_predicates import Env  # noqa: E402
from lib.issue_adapters import IssueConfigError, _check_api_paths  # noqa: E402
from lib.path_guard import (  # noqa: E402
    contained_path,
    is_inside,
    lexical_error,
    real_root,
    resolve_contained,
)
from lib.progress import ProgressEvent, merge_progress, read_progress  # noqa: E402

_MANAGED = "<!-- agent-meta:managed-begin -->\n"


class _Log:
    """Minimal log stand-in: records warnings, ignores everything else."""

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def warning(self, message: str) -> None:
        self.warnings.append(message)


def _env(root: Path, config: dict | None = None,
         caps: dict | None = None) -> Env:
    """Provider-independent doctor env for detector-level tests."""
    return Env(
        project_root=root,
        agent_meta_root=root,
        config=config or {},
        active_set=None,
        caps_map={},
        caps=caps or {},
        provider_config={},
        providers=(),
    )


@pytest.fixture()
def project(tmp_path):
    """A project root with one sibling directory outside the repository."""
    root = tmp_path / "project"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    return root, outside


# --------------------------------------------------------------- path_guard

@pytest.mark.parametrize("value", [
    "/etc/passwd",
    "../secret.md",
    "a/../../b",
    "C:secret",
    "//server/share",
    "",
    "   ",
    None,
])
def test_lexical_error_rejects_non_repo_relative(value):
    assert lexical_error(value) is not None


@pytest.mark.parametrize("value", ["CLAUDE.md", ".meta-config/project.yaml", "docs/se/L1/x.md"])
def test_lexical_error_accepts_repo_relative(value):
    assert lexical_error(value) is None


def test_resolve_contained_rejects_symlink_escape(project):
    root, outside = project
    (outside / "secret.json").write_text("{}", encoding="utf-8")
    os.symlink(outside, root / "link")
    path, error = resolve_contained(root, "link/secret.json")
    assert path is None
    assert "outside the project root" in error
    assert contained_path(root, "link/secret.json") is None


def test_resolve_contained_accepts_in_root_path(project):
    root, _outside = project
    path, error = resolve_contained(root, "CLAUDE.md")
    assert error is None
    assert path == (root / "CLAUDE.md").resolve()


def test_real_root_canonicalizes_relative_and_symlinked_roots(project, monkeypatch):
    root, _outside = project
    (root / "docs").mkdir()
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)

    assert real_root(Path(root.name)) == root.resolve()
    assert real_root(link) == root.resolve()


def test_is_inside_allows_in_root_symlink(project):
    """An in-root link is a valid target; only a link out of the root escapes."""
    root, outside = project
    (root / "real").mkdir()
    (root / "real" / "file.md").write_text("x\n", encoding="utf-8")
    os.symlink(root / "real", root / "link")
    os.symlink(outside, root / "escape")

    assert is_inside(root, root / "link" / "file.md") is True
    assert is_inside(root, root / "escape") is False
    assert is_inside(root, root / "real" / "file.md") is True


def test_is_inside_accepts_relative_and_symlinked_root(project, monkeypatch):
    root, _outside = project
    (root / "docs").mkdir()
    monkeypatch.chdir(root.parent)
    os.symlink(root, root.parent / "project-link")

    assert is_inside(Path(root.name), root / "docs") is True
    assert is_inside(root.parent / "project-link", root / "docs") is True
    assert is_inside(Path(root.name), root.parent / "elsewhere") is False


# ------------------------------------------------------- artifact_validate

@pytest.mark.parametrize("declared", ["../outside.json", "{outside}"])
def test_validate_mcp_document_refuses_external_file(project, declared):
    root, outside = project
    secret = outside / "outside.json"
    secret.write_text("NOT VALID JSON", encoding="utf-8")
    value = str(secret) if declared == "{outside}" else declared

    findings = artifact_validate.validate_mcp_document(
        {"committed-file": value, "format": "opencode-json"}, root
    )

    assert len(findings) == 1
    assert findings[0].severity is Severity.ERROR
    assert "refusing to read" in findings[0].message
    # The external document was not parsed: no "invalid JSON" finding leaks in.
    assert "invalid JSON" not in findings[0].message


def test_validate_mcp_document_refuses_symlinked_document(project):
    root, outside = project
    (outside / "secret.json").write_text("NOT VALID JSON", encoding="utf-8")
    os.symlink(outside / "secret.json", root / "mcp.json")

    findings = artifact_validate.validate_mcp_document(
        {"committed-file": "mcp.json", "format": "opencode-json"}, root
    )

    assert len(findings) == 1
    assert "refusing to read" in findings[0].message


def test_validate_mcp_document_still_validates_in_root_document(project):
    root, _outside = project
    (root / "opencode.json").write_text('{"mcp": {"servers": {}}}', encoding="utf-8")
    assert artifact_validate.validate_mcp_document(
        {"committed-file": "opencode.json", "format": "opencode-json"}, root
    ) == []


# ------------------------------------------------------- doctor_detectors

def test_target_files_refuses_traversal_and_absolute(project):
    root, outside = project
    (outside / "outside_doctor.md").write_text("SECRET\n", encoding="utf-8")
    env = _env(root)

    assert target_files({"path": "../outside/outside_doctor.md", "artifact": "x"}, env) == []
    assert target_files({"path": str(outside / "outside_doctor.md"), "artifact": "x"}, env) == []


def test_target_files_refuses_symlinked_directory(project):
    root, outside = project
    (outside / "secret.md").write_text("SECRET\n", encoding="utf-8")
    os.symlink(outside, root / "rules")

    assert target_files({"path": "rules", "artifact": "x"}, env=_env(root)) == []


@pytest.mark.parametrize("root_kind", ["relative", "symlinked"])
def test_target_files_resolves_relative_and_symlinked_root(project, monkeypatch,
                                                           root_kind):
    """A relative/symlinked root must yield its in-root targets, not ``[]``."""
    root, _outside = project
    (root / "rules").mkdir()
    (root / "rules" / "rule.md").write_text("x\n", encoding="utf-8")
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)
    project_root = Path(root.name) if root_kind == "relative" else link

    by_path = target_files({"path": "rules", "artifact": "x"}, _env(project_root))
    by_caps = target_files({"artifact": "rules_dir"},
                           _env(project_root, caps={"rules_dir": "rules"}))

    assert [p.name for p in by_path] == ["rule.md"]
    assert [p.name for p in by_caps] == ["rule.md"]


@pytest.mark.parametrize("root_kind", ["relative", "symlinked"])
def test_target_files_allows_in_root_symlinked_directory(project, monkeypatch,
                                                         root_kind):
    """An in-root link is a valid target: no silent empty list (F7 #4)."""
    root, _outside = project
    (root / "real-rules").mkdir()
    (root / "real-rules" / "rule.md").write_text("x\n", encoding="utf-8")
    os.symlink(root / "real-rules", root / "rules")
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)
    project_root = Path(root.name) if root_kind == "relative" else link

    assert [p.name for p in target_files({"path": "rules", "artifact": "x"},
                                         _env(project_root))] == ["rule.md"]


@pytest.mark.parametrize("root_kind", ["relative", "symlinked"])
def test_detect_path_exists_glob_matches_relative_and_symlinked_root(
    project, monkeypatch, root_kind
):
    root, _outside = project
    (root / "rules").mkdir()
    (root / "rules" / "rule.md").write_text("x\n", encoding="utf-8")
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)
    project_root = Path(root.name) if root_kind == "relative" else link

    hits = detect_path_exists(
        {"expect": "present", "glob": "rules/*.md"},
        _env(project_root),
        {"artifact": "x"},
    )

    assert [hit.file for hit in hits] == ["rules/rule.md"]


def test_detect_regex_never_reads_outside(project):
    root, outside = project
    (outside / "outside_doctor.md").write_text("SECRET TOKEN\n", encoding="utf-8")

    hits = detect_regex(
        {"pattern": "SECRET", "expect": "match", "path": "../outside/outside_doctor.md"},
        _env(root),
        {"artifact": "x"},
    )

    assert hits == []


def test_detect_path_exists_reports_uncontained_declaration(project):
    root, outside = project
    (outside / "outside_doctor.md").write_text("x", encoding="utf-8")

    hits = detect_path_exists(
        {"expect": "absent", "path": "../outside/outside_doctor.md"},
        _env(root),
        {"artifact": "x"},
    )

    assert [hit.file for hit in hits] == ["../outside/outside_doctor.md"]


def test_detect_path_exists_reports_uncontained_glob(project):
    root, _outside = project

    hits = detect_path_exists(
        {"expect": "present", "glob": "../outside/*.md"}, _env(root), {"artifact": "x"}
    )

    assert [hit.file for hit in hits] == ["../outside/*.md"]


def test_blank_pattern_from_config_is_skipped_not_always_matching(project):
    root, _outside = project
    (root / "context.md").write_text("anything at all\n", encoding="utf-8")
    env = _env(root, {"context_file": {"managed_begin": "   \n\t\n"}})

    with pytest.raises(DetectorSkipped):
        detect_regex(
            {"pattern_from_config": "context_file.managed_begin", "expect": "match"},
            env,
            {"artifact": "x", "path": "context.md"},
        )


# ---------------------------------------------------------- context_size

@pytest.mark.parametrize("declared", ["../outside.md", "{outside}"])
def test_context_size_reports_external_path_without_reading(project, declared):
    root, outside = project
    target = outside / "outside.md"
    target.write_text(_MANAGED + "\n".join(f"line {i}" for i in range(400)) + "\n",
                      encoding="utf-8")
    rel = str(target) if declared == "{outside}" else declared

    findings = context_size.check_context_file_size(
        root,
        config={"context_file": {"max_lines": 10}},
        provider_config={"P": {"context_file": rel}},
    )

    assert len(findings) == 1
    assert findings[0].severity is Severity.WARNING
    assert "not read" in findings[0].message
    assert "lines" not in findings[0].message


def test_context_size_reports_symlink_escape(project):
    root, outside = project
    (outside / "outside.md").write_text(_MANAGED + "line\n", encoding="utf-8")
    os.symlink(outside / "outside.md", root / "CLAUDE.md")

    findings = context_size.check_context_file_size(
        root,
        config={"context_file": {"max_lines": 10}},
        provider_config={"P": {"context_file": "CLAUDE.md"}},
    )

    assert len(findings) == 1
    assert "not read" in findings[0].message


def test_context_size_ignores_in_root_file(project):
    root, _outside = project
    (root / "CLAUDE.md").write_text(_MANAGED + "line\n", encoding="utf-8")

    assert context_size.check_context_file_size(
        root,
        config={"context_file": {"max_lines": 10}},
        provider_config={"P": {"context_file": "CLAUDE.md"}},
    ) == []


# -------------------------------------------------------------- se_cascade

def test_se_cascade_reports_escaping_root_and_never_scans(project):
    root, outside = project
    (outside / "L1").mkdir()
    (outside / "L1" / "REQ-L1-001_Bad_v2.md").write_text(
        "---\ntype: REQ\n---\nbody\n", encoding="utf-8"
    )
    config = {"se-export": {"output_dir": "../outside"}}

    findings = se_cascade.run_se_cascade_checks(root, config)

    assert len(findings) == 1
    assert findings[0].check == "se-cascade.se-root-uncontained"
    assert findings[0].severity is Severity.ERROR
    assert se_cascade.has_se_artifacts(root, config) is False


def test_se_cascade_reports_symlinked_root(project):
    root, outside = project
    (outside / "L1").mkdir()
    (outside / "L1" / "REQ-L1-001_x.md").write_text("---\ntype: REQ\n---\n", encoding="utf-8")
    os.symlink(outside, root / "se")

    findings = se_cascade.run_se_cascade_checks(root, {"se-export": {"output_dir": "se"}})

    assert [f.check for f in findings] == ["se-cascade.se-root-uncontained"]


def test_se_cascade_scans_in_root_root(project):
    root, _outside = project
    (root / "docs" / "se" / "L1").mkdir(parents=True)
    (root / "docs" / "se" / "L1" / "REQ-L1-001_x.md").write_text(
        "---\ntype: REQ\nimplementation_state: implemented\ntest_status: covered\n"
        "review_state: approved\n---\n", encoding="utf-8"
    )

    findings = se_cascade.run_se_cascade_checks(root)

    assert "se-cascade.se-root-uncontained" not in {f.check for f in findings}


@pytest.mark.parametrize("root_kind", ["relative", "symlinked"])
def test_se_cascade_scans_relative_and_symlinked_root(project, monkeypatch,
                                                      root_kind):
    """F1: no ``ValueError`` and the same findings for every root form."""
    root, _outside = project
    (root / "docs" / "se" / "L1").mkdir(parents=True)
    (root / "docs" / "se" / "L1" / "REQ-L1-001_bad_v2.md").write_text(
        "---\ntype: REQ\n---\n", encoding="utf-8"
    )
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)
    project_root = Path(root.name) if root_kind == "relative" else link

    findings = se_cascade.run_se_cascade_checks(project_root)

    checks = {f.check for f in findings}
    assert "se-cascade.version-suffix-banned" in checks
    assert "se-cascade.req-frontmatter-missing-required" in checks
    # Labels stay project-relative and canonical, never absolute.
    assert {f.file for f in findings} == {"docs/se/L1/REQ-L1-001_bad_v2.md"}
    assert se_cascade.has_se_artifacts(project_root) is True


def test_se_cascade_reports_undecodable_artifact(project):
    """F4: an undecodable artifact is a warning, not a silent ``continue``."""
    root, _outside = project
    (root / "docs" / "se" / "L1").mkdir(parents=True)
    (root / "docs" / "se" / "L1" / "REQ-L1-001_bin.md").write_bytes(
        b"---\ntype: REQ\n\xff\xfe\n---\n"
    )

    findings = se_cascade.run_se_cascade_checks(root)

    assert [f.check for f in findings] == ["se-cascade.artifact-unreadable"]
    assert findings[0].severity is Severity.WARNING
    assert findings[0].file == "docs/se/L1/REQ-L1-001_bin.md"


def test_se_cascade_reports_escaping_artifact_symlink(project):
    """A symlinked artifact out of the checkout is refused *and* reported."""
    root, outside = project
    (root / "docs" / "se" / "L1").mkdir(parents=True)
    (outside / "REQ-L1-001_ext.md").write_text(
        "---\ntype: ADR\nstatus: bogus\n---\n", encoding="utf-8"
    )
    os.symlink(outside / "REQ-L1-001_ext.md",
               root / "docs" / "se" / "L1" / "REQ-L1-001_ext.md")

    findings = se_cascade.run_se_cascade_checks(root)

    assert [f.check for f in findings] == ["se-cascade.artifact-uncontained"]
    assert findings[0].severity is Severity.WARNING
    assert findings[0].file == "docs/se/L1/REQ-L1-001_ext.md"


# --------------------------------------------------------------- tmp_paths

@pytest.mark.parametrize("raw", ["../../evil", "..", "a/b:c d", "..\\..\\evil"])
def test_user_segment_is_sanitized(monkeypatch, raw):
    monkeypatch.setenv("USER", raw)
    monkeypatch.delenv("USERNAME", raising=False)

    segment = tmp_paths._current_user()

    assert "/" not in segment and "\\" not in segment and ":" not in segment
    assert ".." not in segment
    assert segment


def test_basetemp_stays_inside_temp_root(monkeypatch):
    monkeypatch.setenv("USER", "../../evil")
    monkeypatch.delenv("USERNAME", raising=False)

    value = tmp_paths._system_temp_basetemp("/tmp/scratch")
    temp_root = os.path.realpath("/tmp/scratch")

    assert os.path.commonpath([temp_root, os.path.realpath(value)]) == temp_root


def test_user_falls_back_when_getpass_fails(monkeypatch):
    for key in ("USER", "USERNAME"):
        monkeypatch.delenv(key, raising=False)

    def _boom():
        raise OSError("no passwd entry")

    monkeypatch.setattr(tmp_paths.getpass, "getuser", _boom)
    assert tmp_paths._current_user() == "user"


# ---------------------------------------------------------- progress_paths

def test_merge_progress_refuses_symlinked_progress_dir(project):
    root, outside = project
    os.symlink(outside, root / ".meta-viz")
    log = _Log()

    written = merge_progress(
        root, [ProgressEvent(task_id="task-1", percent=50)], scope_id="s1", config={}, log=log
    )

    assert written == 0
    assert "progress: unsafe progress dir" in log.warnings
    assert list(outside.rglob("*.json")) == []


def test_read_progress_refuses_symlinked_progress_dir(project):
    root, outside = project
    assert merge_progress(
        root, [ProgressEvent(task_id="task-1", percent=50)], scope_id="s1", config={}
    ) == 1
    # Move the (valid) store out of the repo and swap the directory for a link.
    (root / ".meta-viz").rename(outside / "meta-viz")
    os.symlink(outside / "meta-viz", root / ".meta-viz")
    assert (outside / "meta-viz" / "progress" / "runs" / "s1.json").is_file()

    assert read_progress(root, scope_id="s1", config={}) == []


def test_merge_progress_writes_in_root_directory(project):
    root, _outside = project
    log = _Log()

    written = merge_progress(
        root, [ProgressEvent(task_id="task-1", percent=50)], scope_id="s1", config={}, log=log
    )

    assert written == 1
    assert (root / ".meta-viz" / "progress" / "runs" / "s1.json").is_file()


# --------------------------------------------------------------- checkpoint

def _checkpoint() -> Checkpoint:
    return Checkpoint("t1", "developer", "do x", "in_progress")


def test_checkpoint_store_refuses_swapped_meta_viz(project):
    """F3: writing through a swapped ``.meta-viz`` link must fail closed."""
    root, outside = project
    os.symlink(outside, root / ".meta-viz")
    store = CheckpointStore(project_root=root)

    with pytest.raises(CheckpointPathError):
        store.save_checkpoint("s1", _checkpoint())

    assert list(outside.rglob("*")) == []

    # A second store that only reads is refused as well.
    with pytest.raises(CheckpointPathError):
        store.load_session("s1")


def test_checkpoint_store_list_and_cleanup_refuse_swapped_meta_viz(project):
    """F3: listing and cleaning through a swapped ``.meta-viz`` must fail closed."""
    root, outside = project
    checkpoints_dir = outside / "checkpoints"
    checkpoints_dir.mkdir()
    victim = checkpoints_dir / "victim.json"
    victim_content = (
        '{"session_id": "victim", "created_at": 1, "updated_at": 1, '
        '"checkpoints": []}'
    )
    victim.write_text(victim_content, encoding="utf-8")
    os.symlink(outside, root / ".meta-viz")
    store = CheckpointStore(project_root=root)

    with pytest.raises(CheckpointPathError):
        store.list_sessions()
    with pytest.raises(CheckpointPathError):
        store.cleanup_old_sessions(max_age_seconds=-1)

    assert victim.is_file()
    assert victim.read_text(encoding="utf-8") == victim_content


def test_checkpoint_list_and_cleanup_legitimate_sessions(tmp_path):
    """Legitimate in-root sessions are still listed and cleaned by age."""
    store = CheckpointStore(project_root=tmp_path)
    store.save_checkpoint("old", _checkpoint())
    store.save_checkpoint("fresh", _checkpoint())

    assert sorted(store.list_sessions()) == ["fresh", "old"]

    old_path = store.checkpoint_dir / "old.json"
    data = json.loads(old_path.read_text(encoding="utf-8"))
    data["updated_at"] = time.time() - 3600
    old_path.write_text(json.dumps(data), encoding="utf-8")

    deleted = store.cleanup_old_sessions(max_age_seconds=60)
    assert deleted == 1
    assert not old_path.exists()
    assert (store.checkpoint_dir / "fresh.json").is_file()
    assert store.list_sessions() == ["fresh"]


@pytest.mark.parametrize("root_kind", ["relative", "symlinked"])
def test_checkpoint_store_writes_under_relative_and_symlinked_root(
    project, monkeypatch, root_kind
):
    """The use-time guard resolves the anchor, so a valid root still writes."""
    root, _outside = project
    monkeypatch.chdir(root.parent)
    link = root.parent / "project-link"
    os.symlink(root, link)
    project_root = Path(root.name) if root_kind == "relative" else link

    CheckpointStore(project_root=project_root).save_checkpoint("s1", _checkpoint())

    assert (root / ".meta-viz" / "checkpoints" / "s1.json").is_file()
    assert (root / ".meta-viz" / "progress" / "current.md").is_file()


# ---------------------------------------------------------- issue_adapters

@pytest.mark.parametrize("bad", ["/repos/x?state=all", "/repos/x#frag", "/repos/x?y#z"])
def test_api_path_rejects_query_and_fragment(bad):
    with pytest.raises(IssueConfigError, match="query string or fragment"):
        _check_api_paths("a", {"op": {"path": bad}})


@pytest.mark.parametrize("bad", ["repos/x", "//repos/x", "/../x"])
def test_api_path_requires_repo_relative_path(bad):
    with pytest.raises(IssueConfigError):
        _check_api_paths("a", {"op": {"path": bad}})


def test_api_path_accepts_relative_path():
    assert _check_api_paths("a", {"op": {"path": "/repos/{owner}/{repo}/issues"}}) is None
