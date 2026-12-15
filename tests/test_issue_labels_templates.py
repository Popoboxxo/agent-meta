"""Optional tracker templates per platform capability (Issue #1188, T30, D12/K-15).

Covers the switch semantics (``off`` / ``scaffold`` / ``manage`` / ``force``),
the capability gating (``issue-forms`` / ``issue-templates``), token freedom and
the drift registration (D11/K-14) through the real ``capture_generated_file_hashes``
/ ``scan_generated_file_drift`` pair.

The three families come from the real adapter registry (``config/issue-adapters.yaml``)
plus the real presets, so the tests exercise the production derivation instead of a
hand-built fake: GitHub carries ``issue-forms`` (``.github/ISSUE_TEMPLATE/<type>.yml``),
GitLab and Gitea carry ``issue-templates`` (``.gitlab/issue_templates/<type>.md`` /
``.gitea/ISSUE_TEMPLATE/<type>.md``). Only the resolved adapter is materialised -- a
project has exactly one tracker.

Run: python -m pytest tests/test_issue_labels_templates.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.generated_file_drift import (  # noqa: E402
    capture_generated_file_hashes,
    scan_generated_file_drift,
)
from lib.issue_conventions import (  # noqa: E402
    GENERATED_MARKER,
    carries_generated_marker,
    issue_template_targets,
    render_issue_template,
    resolve_issue_conventions,
    write_issue_templates,
)
from lib.log import SyncLog  # noqa: E402

GITHUB_REL = ".github/ISSUE_TEMPLATE/bug.yml"
GITLAB_REL = ".gitlab/issue_templates/bug.md"


def _config(adapter: str = "github", mode: str = None, force: bool = False) -> dict:
    """Minimal enabled taxonomy; ``templates`` only when a mode is requested."""
    section = {
        "enabled": True,
        "preset": "default",
        "adapter": adapter,
        "repository": {"owner": "owner", "repo": "repo"},
        "defaults": {"separator": {"single": "/", "multi": "-"}},
    }
    if mode is not None:
        section["templates"] = {"mode": mode, "force": force}
    return {
        "issue-conventions": section,
        "git": {"platform": adapter},
        "ai-providers": ["test"],
    }


def _resolved(config: dict):
    return resolve_issue_conventions(config, REPO_ROOT)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return root


def _write(project: Path, config: dict, mode: str, *, force: bool = False,
           dry_run: bool = False) -> list:
    resolved = _resolved(config)
    return write_issue_templates(
        project, resolved, agent_meta_root=REPO_ROOT, config=config,
        dry_run=dry_run, force=force, log=SyncLog())


# ---------------------------------------------------------------------------
# Switch semantics (D12 / K-15)
# ---------------------------------------------------------------------------

def test_off_writes_nothing(project):
    # No ``templates`` key at all: the default is ``off``.
    config = _config("github")

    assert _resolved(config).templates == {"mode": "off", "force": False}
    assert _write(project, config, "off") == []
    assert list(project.rglob("*.yml")) == []
    assert not (project / ".github").exists()


def test_sync_stage_default_enabled_creates_templates(project):
    """#1211: the template stage uses the enabled default when the section is absent."""
    from lib import cli_commands

    config = {
        "variables": {"GIT_PLATFORM": "GitHub"},
        "issue-conventions": {"templates": {"mode": "scaffold"}},
    }
    cli_commands._sync_issue_templates(
        REPO_ROOT, project, config, dry_run=False, log=SyncLog())

    assert (project / GITHUB_REL).is_file()


def test_sync_stage_skips_explicit_opt_out(project):
    from lib import cli_commands

    config = {
        "issue-conventions": {
            "enabled": False, "templates": {"mode": "scaffold"},
        },
    }
    cli_commands._sync_issue_templates(
        REPO_ROOT, project, config, dry_run=False, log=SyncLog())

    assert not (project / GITHUB_REL).exists()


def test_scaffold_creates_missing_only(project):
    handwritten = project / GITHUB_REL
    handwritten.parent.mkdir(parents=True)
    handwritten.write_text("# handgeschrieben\nname: bug\n", encoding="utf-8")

    written = _write(project, _config("github", "scaffold"), "scaffold")

    assert handwritten.read_text(encoding="utf-8") == "# handgeschrieben\nname: bug\n"
    assert not list(handwritten.parent.glob("bug.yml.sync-backup-*"))
    assert GITHUB_REL not in written
    created = project / ".github" / "ISSUE_TEMPLATE" / "feature.yml"
    assert created.is_file()
    assert carries_generated_marker(created.read_text(encoding="utf-8"))


def test_manage_updates_marker_file(project):
    path = project / GITLAB_REL
    path.parent.mkdir(parents=True)
    path.write_text(GENERATED_MARKER + "\n\nstale\n", encoding="utf-8")
    config = _config("gitlab", "manage")

    written = _write(project, config, "manage")

    assert GITLAB_REL in written
    assert path.read_text(encoding="utf-8") == render_issue_template(
        next(t for t in issue_template_targets(REPO_ROOT, config)
             if t["rel_path"] == GITLAB_REL),
        _resolved(config))


def test_manage_skips_unmarked_file(project):
    path = project / GITHUB_REL
    path.parent.mkdir(parents=True)
    path.write_text("# handgeschrieben\nname: bug\n", encoding="utf-8")
    config = _config("github", "manage")
    log = SyncLog()

    written = write_issue_templates(
        project, _resolved(config), agent_meta_root=REPO_ROOT, config=config,
        dry_run=False, force=False, log=log)

    assert GITHUB_REL not in written
    assert path.read_text(encoding="utf-8") == "# handgeschrieben\nname: bug\n"
    assert any("without the generated marker" in warning for warning in log.warnings)


def test_force_overwrites_unmarked_file(project):
    path = project / GITHUB_REL
    path.parent.mkdir(parents=True)
    path.write_text("# handgeschrieben\nname: bug\n", encoding="utf-8")
    config = _config("github", "manage", force=True)

    written = _write(project, config, "manage", force=True)

    assert GITHUB_REL in written
    assert carries_generated_marker(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Capability gating and content (AC-3 / AC-6)
# ---------------------------------------------------------------------------

def test_creates_only_capable_families(project):
    # gitlab carries ``issue-templates`` only -- no GitHub Issue Form is written.
    config = _config("gitlab", "manage")

    targets = issue_template_targets(REPO_ROOT, config)
    written = _write(project, config, "manage")

    assert targets and all(t["rel_path"].startswith(".gitlab/") for t in targets)
    assert written and all(rel.startswith(".gitlab/") for rel in written)
    assert not (project / ".github" / "ISSUE_TEMPLATE").exists()
    assert not (project / ".gitea").exists()


def test_no_token_in_templates(project):
    for adapter, rel in (("github", GITHUB_REL), ("gitlab", GITLAB_REL)):
        config = _config(adapter, "scaffold")
        target = next(t for t in issue_template_targets(REPO_ROOT, config)
                      if t["rel_path"] == rel)
        content = render_issue_template(target, _resolved(config))

        assert content.startswith(("<!-- generated", "# generated"))
        lowered = content.lower()
        for forbidden in ("token", "secret", "authorization", "private-token",
                          "bearer"):
            assert forbidden not in lowered


# ---------------------------------------------------------------------------
# Drift registration (D11 / K-14)
# ---------------------------------------------------------------------------

def test_templates_are_registered_in_generated_file_hashes(project):
    config = _config("github", "manage")
    written = _write(project, config, "manage")
    assert written

    capture_generated_file_hashes(
        REPO_ROOT, project, config, {"test": {}}, dry_run=False)
    store = json.loads(
        (project / ".meta-config" / "generated-file-hashes.json").read_text(
            encoding="utf-8"))

    for rel_path in written:
        assert rel_path in store["hashes"]

    # A manual edit of a registered template is reported as drift.
    edited = project / GITHUB_REL
    edited.write_text(edited.read_text(encoding="utf-8") + "\nmanual edit\n",
                      encoding="utf-8")
    findings = scan_generated_file_drift(REPO_ROOT, project, config, {"test": {}})

    matching = [f for f in findings if f["path"] == GITHUB_REL]
    assert len(matching) == 1
    assert matching[0]["provider"] == "issue-templates"
