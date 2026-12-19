"""Consistency check ``issue-label-taxonomy`` (issue #1188, T23/T24).

One module, six check IDs, two contexts (spec §4.7, K-5/Q6):

* offline rules 4-6 run inside ``--validate`` via ``run_checks`` (no tracker,
  no network);
* online rules 1-3 require a duck-typed tracker and run from
  ``sync.py --labels`` (``_handle_labels``).

Every network-capable entry point is guarded by a ``urlopen`` probe that raises,
so a regression that opens a socket fails the test instead of dialing out.

Run: python3 -m pytest tests/test_issue_labels_consistency.py -q
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
import urllib.request
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib import cli_commands  # noqa: E402
from lib.cli_commands import _handle_labels  # noqa: E402
from lib.consistency import issue_labels  # noqa: E402
from lib.consistency.issue_labels import (  # noqa: E402
    OFFLINE_CHECK_IDS,
    ONLINE_CHECK_IDS,
    check_issue_labels,
)
from lib.consistency.report import Severity  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_TRACKER_MISSING = "issue-labels.tracker-missing"
_TRACKER_UNKNOWN = "issue-labels.tracker-unknown"
_TRACKER_DRIFT = "issue-labels.tracker-metadata-drift"
_TEMPLATE_LITERAL = "issue-labels.template-literal"
_PLACEHOLDER = "issue-labels.role-placeholder-missing"
_CARDINALITY = "issue-labels.cardinality"

_PRESETS = """\
presets:
  default:
    taxonomy:
      type:
        enabled: true
        cardinality: single
        values:
          bug:
            color: "d73a4a"
            description: "Bug"
          feature:
            color: "0e8a16"
            description: "Feature"
    mapping:
      fix: bug
"""

_ADAPTERS = """\
adapters:
  gitlab:
    kind: http
    auth:
      env: GITLAB_TOKEN
      header: "PRIVATE-TOKEN: {token}"
    base-url: "https://gitlab.com/api/v4"
    defaults:
      separator:
        single: "/"
        multi: "-"
      color-format: "#{color}"
      label-case: lower
      max-length: 50
      allowed-pattern: "^[a-z0-9][a-z0-9:/_-]*$"
    pagination:
      param: page
      size-param: per_page
      size: 100
    api:
      list:
        method: GET
        path: "/projects/{project_id}/labels"
      create:
        method: POST
        path: "/projects/{project_id}/labels"
        body:
          name: "{name}"
          color: "#{color}"
          description: "{description}"
      update:
        method: PUT
        path: "/projects/{project_id}/labels/{name}"
        body:
          new_name: "{name}"
          color: "#{color}"
          description: "{description}"
    capabilities: [labels]
"""

_VALID_TEMPLATES = {
    "feedback": "{{ISSUE_TAXONOMY_TABLE}}\n",
    "meta-feedback": "{{ISSUE_TAXONOMY_TABLE}}\n{{ISSUE_LABEL_MAP}}\n",
    "bug-feature-analyzer": "{{ISSUE_TAXONOMY_TABLE}}\n{{ISSUE_TRIAGE_LABELS}}\n",
    "git": (
        "{{ISSUE_TAXONOMY_TABLE}}\n{{ISSUE_TITLE_FORMAT}}\n"
        "{{ISSUE_LABEL_MAP}}\n{{ISSUE_CLOSING_KEYWORDS}}\n"
    ),
}


class _Tracker:
    """Minimal duck-typed tracker: the already-fetched ``list`` payload."""

    def __init__(self, labels=None, source=""):
        self._labels = [dict(entry) for entry in (labels or [])]
        self.source = source

    def labels(self):
        return self._labels


class _Ctx:
    """Minimal stand-in for ``_SyncContext`` (the handler reads these)."""

    def __init__(self, *, config, agent_meta_root, project_root):
        self.args = argparse.Namespace(labels=True, apply=False, check=False,
                                       explain=False, dry_run=False)
        self.log = SyncLog()
        self.agent_meta_root = Path(agent_meta_root)
        self.project_root = Path(project_root)
        self.config = config
        self.config_path = Path(project_root) / ".meta-config" / "project.yaml"
        self.variables = {}
        self.platforms = []
        self.source_version = "0.0.0"
        self.viz_cfg = {}
        self.harness = None
        self.active_set = None
        self.mode = None
        self.read_only = False


class _FakeTransport:
    """One ``list`` answer, no writes, no socket."""

    def __init__(self, labels):
        self._labels = [dict(entry) for entry in labels]
        self.list_calls = 0
        self.last_headers = {}
        self.sleep = lambda seconds: None

    def send(self, method, url, headers, body=None):
        self.list_calls += 1
        assert method.upper() == "GET"
        return 200, [dict(entry) for entry in self._labels]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def framework(tmp_path, monkeypatch):
    """A throwaway framework root (presets, adapters, four role templates)."""
    root = tmp_path / "framework"
    config = root / "config"
    config.mkdir(parents=True)
    (config / "issue-conventions-presets.yaml").write_text(
        _PRESETS, encoding="utf-8")
    (config / "issue-adapters.yaml").write_text(_ADAPTERS, encoding="utf-8")
    templates = root / "agents" / "1-generic"
    templates.mkdir(parents=True)
    for role, content in _VALID_TEMPLATES.items():
        (templates / f"{role}.md").write_text(content, encoding="utf-8")
    monkeypatch.setattr(issue_labels, "_FRAMEWORK_ROOT", root)
    return root


@pytest.fixture
def project(tmp_path):
    """A project root with the section enabled; nothing else is required."""
    root = tmp_path / "project"
    root.mkdir()
    return root


def _config(**section) -> dict:
    section.setdefault("enabled", True)
    section.setdefault("repository", {"owner": "owner", "repo": "repo"})
    return {"issue-conventions": section, "git": {"platform": "gitlab"}}


def _write_template(framework: Path, role: str, content: str) -> None:
    (framework / "agents" / "1-generic" / f"{role}.md").write_text(
        content, encoding="utf-8")


def _ids(findings) -> set:
    return {finding.check for finding in findings}


def _by_id(findings, check):
    return [finding for finding in findings if finding.check == check]


# ---------------------------------------------------------------------------
# Rule 1 — tracker-missing (INFO)
# ---------------------------------------------------------------------------

def test_tracker_missing_is_info(framework, project):
    findings = check_issue_labels(
        project, _config(), tracker=_Tracker([]))

    hits = _by_id(findings, _TRACKER_MISSING)
    assert {f.message.split("'")[1] for f in hits} == {"type/bug", "type/feature"}
    assert all(f.severity == Severity.INFO for f in hits)


# ---------------------------------------------------------------------------
# Rule 2 — tracker-unknown (WARNING, classification via axis prefixes)
# ---------------------------------------------------------------------------

def test_tracker_unknown_is_warning_in_our_namespace(framework, project):
    findings = check_issue_labels(
        project,
        _config(),
        tracker=_Tracker([
            {"name": "type/bug", "color": "#d73a4a", "description": "Bug"},
            {"name": "type/feature", "color": "#0e8a16",
             "description": "Feature"},
            {"name": "type/legacy", "color": "#cccccc",
             "description": "left over"},
            {"name": "triage", "color": "#eeeeee", "description": "status"},
            {"name": "human-owned", "color": "#eeeeee", "description": "mine"},
        ]),
    )

    hits = _by_id(findings, _TRACKER_UNKNOWN)
    assert [f.message.split("'")[1] for f in hits] == ["type/legacy"]
    assert hits[0].severity == Severity.WARNING
    # Classification only: the message must never authorise a removal.
    assert "never removed automatically" in hits[0].message
    assert "delete" not in hits[0].message.lower()


# ---------------------------------------------------------------------------
# Rule 3 — tracker-metadata-drift (WARNING with the resolved source)
# ---------------------------------------------------------------------------

def test_tracker_metadata_drift_names_resolved_source(framework, project):
    findings = check_issue_labels(
        project,
        _config(),
        tracker=_Tracker([
            {"name": "type/bug", "color": "#000000", "description": "Bug"},
            {"name": "type/feature", "color": "#0e8a16",
             "description": "Feature"},
        ]),
    )

    hits = _by_id(findings, _TRACKER_DRIFT)
    assert len(hits) == 1
    assert hits[0].severity == Severity.WARNING
    assert "type/bug" in hits[0].message
    assert "source: preset:default" in hits[0].message


# ---------------------------------------------------------------------------
# Rule 4 — template-literal (ERROR)
# ---------------------------------------------------------------------------

def test_template_literal_is_error(framework, project):
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nApply `type/bug` here.\n")

    findings = check_issue_labels(project, _config())

    hits = _by_id(findings, _TEMPLATE_LITERAL)
    assert len(hits) == 1
    assert hits[0].severity == Severity.ERROR
    assert "type/bug" in hits[0].message
    assert hits[0].file == "agents/1-generic/feedback.md"


def test_template_literal_ignores_triage_labels(framework, project):
    """D15: triage labels arrive through the placeholder, never as a literal."""
    _write_template(framework, "bug-feature-analyzer",
                    "{{ISSUE_TAXONOMY_TABLE}}\n{{ISSUE_TRIAGE_LABELS}}\n"
                    "Apply `triage` and `needs-info`.\n")

    findings = check_issue_labels(project, _config())

    assert _by_id(findings, _TEMPLATE_LITERAL) == []


# ---------------------------------------------------------------------------
# Rule 5 — role-placeholder-missing (ERROR)
# ---------------------------------------------------------------------------

def test_role_placeholder_missing_is_error(framework, project):
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")

    findings = check_issue_labels(project, _config())

    hits = _by_id(findings, _PLACEHOLDER)
    assert len(hits) == 1
    assert hits[0].severity == Severity.ERROR
    assert "{{ISSUE_LABEL_MAP}}" in hits[0].message
    assert hits[0].file == "agents/1-generic/meta-feedback.md"


# ---------------------------------------------------------------------------
# Rule 6 — cardinality (ERROR)
# ---------------------------------------------------------------------------

def test_cardinality_is_error(framework, project):
    config = _config(taxonomy={"area": {"enabled": True}})

    findings = check_issue_labels(project, config)

    hits = _by_id(findings, _CARDINALITY)
    assert len(hits) == 1
    assert hits[0].severity == Severity.ERROR
    assert "area" in hits[0].message


# ---------------------------------------------------------------------------
# Silence / context split
# ---------------------------------------------------------------------------

def test_silent_when_disabled(framework, project):
    config = _config(enabled=False)

    assert check_issue_labels(project, config) == []
    assert check_issue_labels(project, config, tracker=_Tracker([])) == []
    assert check_issue_labels(
        project, {"issue-conventions": {"enabled": False},
                  "git": {"platform": "gitlab"}}) == []


def test_absent_section_defaults_to_enabled(framework, project):
    """#1211 AC-1: a missing section activates the offline checks."""
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")

    findings = check_issue_labels(project, {"git": {"platform": "gitlab"}})

    assert _TEMPLATE_LITERAL in _ids(findings)


def test_offline_rules_never_call_transport(framework, project, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("the offline path must never open a socket")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    config = _config(taxonomy={"area": {"enabled": True}})

    findings = check_issue_labels(project, config)

    assert _ids(findings) == set(OFFLINE_CHECK_IDS)
    assert not (_ids(findings) & set(ONLINE_CHECK_IDS))


def test_online_rules_require_tracker_argument(framework, project):
    # One violation per offline rule so the assertion below can observe that
    # all three offline IDs survive when a tracker is added (rules 4-6).
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    config = _config(taxonomy={"area": {"enabled": True}})

    offline = check_issue_labels(project, config)
    online = check_issue_labels(project, config, tracker=_Tracker([]))

    # Without a tracker the three online IDs never appear ...
    assert not (_ids(offline) & set(ONLINE_CHECK_IDS))
    # ... with one, the online rules contribute (rule 1 fires for both labels).
    assert _ids(online) - _ids(offline) == {_TRACKER_MISSING}
    assert set(OFFLINE_CHECK_IDS) <= _ids(online)



def test_all_six_rule_ids_reported_with_tracker(framework, project):
    """AC-5: one module reports all six IDs once a tracker is supplied."""
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    config = _config(taxonomy={"area": {"enabled": True}})
    tracker = _Tracker([
        {"name": "type/bug", "color": "#000000", "description": "Bug"},
        {"name": "type/legacy", "color": "#cccccc", "description": "left over"},
    ])

    findings = check_issue_labels(project, config, tracker=tracker)

    assert _ids(findings) == {
        _TRACKER_MISSING, _TRACKER_UNKNOWN, _TRACKER_DRIFT,
        _TEMPLATE_LITERAL, _PLACEHOLDER, _CARDINALITY,
    }


# ---------------------------------------------------------------------------
# T24 — registration and offline/online split in the real entry points
# ---------------------------------------------------------------------------

def _load_consistency_check_module():
    path = _SCRIPTS / "consistency-check.py"
    spec = importlib.util.spec_from_file_location(
        "consistency_check_issue_labels_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _project_with_config(root: Path, config_text: str) -> Path:
    meta = root / ".meta-config"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "project.yaml").write_text(config_text, encoding="utf-8")
    return root


_PROJECT_YAML = """\
project:
  name: probe
  prefix: pr
  short: probe
issue-conventions:
  enabled: true
  repository:
    owner: owner
    repo: repo
  taxonomy:
    area:
      enabled: true
git:
  platform: gitlab
"""


def test_run_checks_includes_offline_rules(framework, tmp_path):
    # One violation per offline rule: without a finding the ID cannot appear.
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    module = _load_consistency_check_module()
    root = _project_with_config(tmp_path / "proj", _PROJECT_YAML)

    findings = module.run_checks(root)
    ids = _ids(findings)

    assert set(OFFLINE_CHECK_IDS) <= ids
    assert not (ids & set(ONLINE_CHECK_IDS))


def test_validate_does_not_report_online_ids(framework, tmp_path):
    module = _load_consistency_check_module()
    root = _project_with_config(tmp_path / "proj", _PROJECT_YAML)

    findings = module.run_checks(root)

    assert not (_ids(findings) & set(ONLINE_CHECK_IDS))


def test_validate_never_opens_network(framework, tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("--validate must never open a socket (K-5)")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    # One violation per offline rule: the check must produce offline findings
    # without ever opening a socket.
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    module = _load_consistency_check_module()
    root = _project_with_config(tmp_path / "proj", _PROJECT_YAML)

    findings = module.run_checks(root)  # must not raise

    assert set(OFFLINE_CHECK_IDS) <= _ids(findings)
    assert not (_ids(findings) & set(ONLINE_CHECK_IDS))


def test_labels_check_reports_all_six(framework, project, monkeypatch, capsys):
    """``_handle_labels`` runs the same module with a tracker over ``actual``."""
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nHardcoded `type/bug`.\n")
    _write_template(framework, "meta-feedback", "{{ISSUE_TAXONOMY_TABLE}}\n")
    config = _config(taxonomy={"area": {"enabled": True}})
    transport = _FakeTransport([
        {"name": "type/bug", "color": "#000000", "description": "Bug"},
        {"name": "type/legacy", "color": "#cccccc", "description": "left over"},
    ])
    monkeypatch.setenv("GITLAB_TOKEN", "glpat_testtoken0123456789")
    monkeypatch.setattr(cli_commands, "_label_transport", lambda: transport)
    ctx = _Ctx(config=config, agent_meta_root=framework, project_root=project)

    with pytest.raises(SystemExit) as exc:
        _handle_labels(ctx)
    assert (exc.value.code or 0) == 0

    err = capsys.readouterr().err
    for check in (
        _TRACKER_MISSING, _TRACKER_UNKNOWN, _TRACKER_DRIFT,
        _TEMPLATE_LITERAL, _PLACEHOLDER, _CARDINALITY,
    ):
        assert check in err
    assert transport.list_calls == 1  # no extra list request for the check


# ---------------------------------------------------------------------------
# Rule 4 — bare axis values are prose, not label literals (#1594 B17)
# ---------------------------------------------------------------------------

# Two axes whose values are ordinary English words. ``high`` exists on both,
# which is exactly the shape that produced a false-positive ERROR: a role
# template legitimately writes `high`/`critical` in prose.
_WORD_VALUED_TAXONOMY = {
    "priority": {
        "enabled": True,
        "cardinality": "single",
        "values": {"high": {"color": "d93f0b"}, "low": {"color": "0e8a16"}},
    },
    "severity": {
        "enabled": True,
        "cardinality": "single",
        "values": {"critical": {"color": "b60205"},
                   "high": {"color": "fbca04"}},
    },
}


def test_bare_axis_values_are_not_label_literals(framework, project):
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\n"
                    "Escalate `critical` findings; `high` impact needs the "
                    "`severity` axis.\n")

    findings = check_issue_labels(project, _config(taxonomy=_WORD_VALUED_TAXONOMY))

    assert _by_id(findings, _TEMPLATE_LITERAL) == []


def test_projected_label_of_a_word_valued_axis_is_still_an_error(framework, project):
    _write_template(framework, "feedback",
                    "{{ISSUE_TAXONOMY_TABLE}}\nApply `severity/critical`.\n")

    findings = check_issue_labels(project, _config(taxonomy=_WORD_VALUED_TAXONOMY))

    hits = _by_id(findings, _TEMPLATE_LITERAL)
    assert len(hits) == 1
    assert hits[0].severity == Severity.ERROR
    assert "severity/critical" in hits[0].message
