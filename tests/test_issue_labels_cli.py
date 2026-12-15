"""CLI contract of ``sync.py --labels`` (Issue #1188, T21, IC-4 / K-16).

Covers the four documented invocations (§4.6) and their exit codes:

* ``--labels``         dry-run diff, writes nothing, exit 0 (AC-4)
* ``--labels --check`` read-only drift gate, exit 1 on drift, 0 when clean (AC-5)
* ``--labels --apply`` writes the labels plus the state manifest, exit 0/1
* ``--labels --explain`` resolved value + source, no tracker request

Plus the resolve phase (``enabled: false`` -> exit 0, config errors -> exit 2
with zero HTTP calls) and the commit-ownership rule D13/K-16: the handler never
calls ``git`` and prints the written manifest as the last table row.

No test opens a socket and no test sleeps: the HTTP transport is injected via
``monkeypatch.setattr(cli_commands, "_label_transport", lambda: fake)`` and the
fake tracker is a stateful in-process stub. The token comes from a monkeypatched
``GITLAB_TOKEN``; no real credential is needed.

Run: python -m pytest tests/test_issue_labels_cli.py -q
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import cli_commands  # noqa: E402
from lib.cli_commands import _handle_labels  # noqa: E402
from lib.issue_adapters import (  # noqa: E402
    STATE_REL_PATH,
    build_desired_labels,
)
from lib.issue_conventions import resolve_issue_conventions  # noqa: E402
from lib.log import SyncLog  # noqa: E402

TOKEN = "glpat_testtoken0123456789"

#: Two axes / three values -> three desired labels (dry-run needs create,
#: update and no-op in one run).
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
      priority:
        enabled: true
        cardinality: single
        values:
          P2:
            color: "fbca04"
            description: "Planned"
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
        single: "::"
        multi: "-"
      color-format: "#{color}"
      label-case: lower
      max-length: 50
      allowed-pattern: "^[a-z0-9][a-z0-9:_/-]*$"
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
      delete:
        method: DELETE
        path: "/projects/{project_id}/labels/{name}"
    capabilities: [labels, scoped-labels, issue-templates]
"""

#: Appended registry entries for the defect-fix tests: an adapter that addresses
#: labels numerically (``ids`` + ``{id}`` in the write paths) and one that does
#: not. Both mirror ``config/issue-adapters.yaml``.
_GITEA_ADAPTER = """\
  gitea:
    kind: http
    auth:
      env: GITEA_TOKEN
      header: "Authorization: token {token}"
    base-url: "{GITEA_URL}/api/v1"
    defaults:
      separator:
        single: "/"
        multi: "/"
      color-format: "#{color}"
    pagination:
      param: page
      size-param: limit
      size: 50
    ids:
      op: list
      key: "id"
    api:
      list:
        method: GET
        path: "/repos/{owner}/{repo}/labels"
      create:
        method: POST
        path: "/repos/{owner}/{repo}/labels"
        body:
          name: "{name}"
          color: "#{color}"
          description: "{description}"
      update:
        method: PATCH
        path: "/repos/{owner}/{repo}/labels/{id}"
      delete:
        method: DELETE
        path: "/repos/{owner}/{repo}/labels/{id}"
    capabilities: [labels]
"""

_GITHUB_ADAPTER = """\
  github:
    kind: http
    auth:
      env: GITHUB_TOKEN
      header: "Authorization: Bearer {token}"
    base-url: "https://api.github.com"
    defaults:
      separator:
        single: "/"
        multi: "/"
      color-format: "{color}"
      label-case: lower
      max-length: 50
      allowed-pattern: "^[a-z0-9][a-z0-9/_-]*$"
    pagination:
      param: page
      size-param: per_page
      size: 100
    api:
      list:
        method: GET
        path: "/repos/{owner}/{repo}/labels"
      create:
        method: POST
        path: "/repos/{owner}/{repo}/labels"
        body:
          name: "{name}"
          color: "{color}"
          description: "{description}"
      update:
        method: PATCH
        path: "/repos/{owner}/{repo}/labels/{name}"
        body:
          new_name: "{name}"
          color: "{color}"
          description: "{description}"
      delete:
        method: DELETE
        path: "/repos/{owner}/{repo}/labels/{name}"
    capabilities: [labels]
"""


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

class FakeTracker:
    """Stateful in-process tracker.

    ``GET`` returns the current label list and counts as a ``list`` call; a
    write mutates the list so a second run is a true no-op. Every write is
    recorded so a test can assert "wrote nothing".
    """

    def __init__(self, labels=None):
        self.labels = [dict(label) for label in (labels or [])]
        self.list_calls = 0
        self.writes = []
        self.last_headers = {}
        self.sleep = lambda seconds: None

    def send(self, method, url, headers, body=None):
        method = method.upper()
        if method == "GET":
            self.list_calls += 1
            return 200, [dict(label) for label in self.labels]
        payload = json.loads(body.decode("utf-8")) if body else {}
        self.writes.append({"method": method, "url": url, "body": payload})
        if method == "POST":
            self.labels.append({
                "name": payload.get("name", ""),
                "color": payload.get("color", ""),
                "description": payload.get("description", ""),
            })
            return 201, payload
        name = unquote(url.rsplit("/", 1)[-1])
        if method in ("PUT", "PATCH"):
            for label in self.labels:
                if label["name"] == name:
                    label["name"] = payload.get("new_name", name)
                    label["color"] = payload.get("color", label["color"])
                    label["description"] = payload.get(
                        "description", label["description"])
                    break
            return 200, payload
        if method == "DELETE":
            self.labels = [x for x in self.labels if x["name"] != name]
            return 204, None
        raise AssertionError(f"unexpected method {method!r}")


class _Ctx:
    """Minimal stand-in for ``_SyncContext`` (handler reads these attributes)."""

    def __init__(self, *, config, agent_meta_root, project_root, **flags):
        defaults = {"labels": True, "apply": False, "check": False,
                    "explain": False, "dry_run": False}
        defaults.update(flags)
        self.args = argparse.Namespace(**defaults)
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


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def roots(tmp_path, monkeypatch):
    """A throwaway agent-meta root (presets + one adapter) and a project root."""
    agent_meta_root = tmp_path / "agent-meta"
    config_dir = agent_meta_root / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "issue-conventions-presets.yaml").write_text(
        _PRESETS, encoding="utf-8")
    (config_dir / "issue-adapters.yaml").write_text(_ADAPTERS, encoding="utf-8")
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setenv("GITLAB_TOKEN", TOKEN)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("CI_PROJECT_PATH", raising=False)
    return agent_meta_root, project_root


def _config(**section) -> dict:
    section.setdefault("enabled", True)
    section.setdefault("repository", {"owner": "owner", "repo": "repo"})
    return {"issue-conventions": section, "git": {"platform": "gitlab"}}


def _desired(root: Path, config: dict) -> dict:
    """The desired set of the fixture taxonomy, via the production resolver."""
    return build_desired_labels(resolve_issue_conventions(config, root))


def _actual_from(desired: dict) -> list:
    return [
        {"name": label.name, "color": label.color,
         "description": label.description}
        for label in desired.values()
    ]


def _run(ctx: _Ctx) -> int:
    with pytest.raises(SystemExit) as exc:
        _handle_labels(ctx)
    code = exc.value.code
    return 0 if code is None else code


def _no_transport(monkeypatch):
    """Make transport construction fail loudly: proves the call never happens."""

    def _boom():
        raise AssertionError("no transport may be built on this path")

    monkeypatch.setattr(cli_commands, "_label_transport", _boom)


def _install(monkeypatch, tracker):
    monkeypatch.setattr(cli_commands, "_label_transport", lambda: tracker)


def _extend_registry(agent_meta_root: Path, *blocks: str) -> None:
    """Append adapter blocks to the throwaway registry of the ``roots`` fixture."""
    path = Path(agent_meta_root) / "config" / "issue-adapters.yaml"
    path.write_text(
        path.read_text(encoding="utf-8") + "".join(blocks), encoding="utf-8")


# ---------------------------------------------------------------------------
# Dry run (AC-4)
# ---------------------------------------------------------------------------

def test_dry_run_writes_nothing(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root)

    assert _run(ctx) == 0
    assert tracker.list_calls == 1
    assert tracker.writes == []
    assert not (project_root / STATE_REL_PATH).exists()
    assert ctx.read_only is True
    assert ctx.mode == "labels"
    out = capsys.readouterr().out
    assert "create type::bug" in out


def test_output_lines_are_create_update_noop(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    desired = _desired(agent_meta_root, _config())
    actual = _actual_from(desired)
    labels = [label["name"] for label in actual]
    # one matching label (no-op), one drifted colour (update), one missing (create)
    actual[0]["color"] = "000000"
    drifted = actual[0]["name"]
    missing = labels[-1]
    assert missing != drifted  # dropping must not discard the drifted row
    actual = [label for label in actual if label["name"] != missing]
    _install(monkeypatch, FakeTracker(actual))
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root)

    assert _run(ctx) == 0
    out_lines = [line for line in capsys.readouterr().out.splitlines() if line]
    diff_lines = [line for line in out_lines if not line.startswith("summary:")]
    assert len(diff_lines) == len(labels)
    assert all(line.split(" ", 1)[0] in {"create", "update", "no-op"}
               for line in diff_lines)
    ops = {line.split(" ", 1)[0] for line in diff_lines}
    assert ops == {"create", "update", "no-op"}
    assert out_lines[-1].startswith("summary: ")


# ---------------------------------------------------------------------------
# Apply (AC-4 / K-16)
# ---------------------------------------------------------------------------

def test_apply_creates_labels(roots, monkeypatch):
    agent_meta_root, project_root = roots
    config = _config()
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    assert sorted(label["name"] for label in tracker.labels) == sorted(
        _desired(agent_meta_root, config))
    assert all(write["method"] == "POST" for write in tracker.writes)
    assert (project_root / STATE_REL_PATH).exists()


def test_second_run_noop(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    config = _config()
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    first = _Ctx(config=config, agent_meta_root=agent_meta_root,
                 project_root=project_root, **{"apply": True})
    assert _run(first) == 0
    writes_after_first = len(tracker.writes)
    capsys.readouterr()  # drop the first run's output

    second = _Ctx(config=config, agent_meta_root=agent_meta_root,
                  project_root=project_root, **{"apply": True})
    assert _run(second) == 0
    assert len(tracker.writes) == writes_after_first
    out = capsys.readouterr().out
    assert "created " not in out
    assert "skipped " not in out
    assert out.count("no-op ") == len(_desired(agent_meta_root, config))
    assert "no change" not in out


def test_prune_without_manifest_prints_one_named_global_info(roots, monkeypatch,
                                                             capsys):
    """Prune without a manifest warns once — never as an empty-name row.

    Regression: the global ``prune-needs-manifest`` info entry has no label, and
    used to render as ``skipped : prune-needs-manifest``.
    """
    agent_meta_root, project_root = roots
    config = _config()
    config["issue-conventions"]["sync"] = {"prune": True}
    tracker = FakeTracker(_actual_from(_desired(agent_meta_root, config)))
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()

    assert lines.count("info: prune-needs-manifest") == 1
    assert "skipped :" not in out
    assert not any(line.startswith("skipped") for line in lines)
    # No empty-name row: every non-summary, non-info row starts with an op and a
    # non-empty label name.
    for line in lines:
        head = line.split(" ", 1)[0]
        if head in {"created", "updated", "deleted", "failed", "no-op", "skipped"}:
            assert line.split(" ", 1)[1].strip(), line
    assert tracker.writes == []



def test_apply_writes_manifest_and_check_does_not(roots, monkeypatch):
    agent_meta_root, project_root = roots
    config = _config()
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    apply_ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
                     project_root=project_root, **{"apply": True})
    assert _run(apply_ctx) == 0
    manifest = project_root / STATE_REL_PATH
    written = manifest.read_bytes()
    assert written

    check_ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
                     project_root=project_root, **{"check": True})
    assert _run(check_ctx) == 0
    assert manifest.read_bytes() == written


def test_apply_prints_manifest_path_in_result_table(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    _install(monkeypatch, FakeTracker())
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    out_lines = [line for line in capsys.readouterr().out.splitlines() if line]
    assert out_lines[-1] == "wrote .meta-config/issue-labels-state.json"


def test_cli_never_invokes_git(roots, monkeypatch):
    agent_meta_root, project_root = roots
    _install(monkeypatch, FakeTracker())

    def _forbidden(*args, **kwargs):
        raise AssertionError("the --labels path must never invoke git")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, _forbidden)

    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})
    assert _run(ctx) == 0


# ---------------------------------------------------------------------------
# Check (AC-5)
# ---------------------------------------------------------------------------

def test_check_exits_1_on_drift(roots, monkeypatch):
    agent_meta_root, project_root = roots
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root, **{"check": True})

    assert _run(ctx) == 1
    assert tracker.writes == []
    assert not (project_root / STATE_REL_PATH).exists()


def test_check_exits_0_when_clean(roots, monkeypatch):
    agent_meta_root, project_root = roots
    config = _config()
    tracker = FakeTracker(_actual_from(_desired(agent_meta_root, config)))
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"check": True})

    assert _run(ctx) == 0
    assert tracker.writes == []


def test_check_never_emits_delete(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    config = _config()
    config["issue-conventions"]["sync"] = {"prune": True}
    stale = [{"name": "type::maintenance", "color": "fef2c0",
              "description": "stale"}]
    tracker = FakeTracker(_actual_from(_desired(agent_meta_root, config)) + stale)
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"check": True})

    _run(ctx)
    out = capsys.readouterr().out
    assert "delete " not in out
    assert tracker.writes == []


# ---------------------------------------------------------------------------
# Explain
# ---------------------------------------------------------------------------

def test_explain_exits_0(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    _no_transport(monkeypatch)
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root, **{"explain": True})

    assert _run(ctx) == 0
    out = capsys.readouterr().out
    assert "type/bug ← " in out
    assert "separator ← " in out
    assert "create " not in out


def test_explain_with_check_prints_explain_first(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    config = _config()
    _install(monkeypatch, FakeTracker(_actual_from(_desired(agent_meta_root, config))))
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"explain": True, "check": True})

    assert _run(ctx) == 0
    out_lines = [line for line in capsys.readouterr().out.splitlines() if line]
    first_diff = next(i for i, line in enumerate(out_lines)
                      if line.startswith(("create ", "update ", "no-op ")))
    assert all("←" in line for line in out_lines[:first_diff])


# ---------------------------------------------------------------------------
# Resolve phase: zero HTTP on every error / disabled path
# ---------------------------------------------------------------------------

def test_apply_and_check_is_usage_error(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    _no_transport(monkeypatch)
    ctx = _Ctx(config=_config(), agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True, "check": True})

    assert _run(ctx) == 2
    assert "mutually exclusive" in capsys.readouterr().err


def test_resolve_error_exits_2_without_http(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    _no_transport(monkeypatch)
    config = {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}}
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root)

    assert _run(ctx) == 2
    assert "Cannot determine the tracker repository" in capsys.readouterr().err


def test_transport_policy_violation_exits_2_without_http(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    config = _config(**{"platform-overrides": {
        "gitlab": {"base-url": "https://evil.example.com/api/v4"},
    }})
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root)

    assert _run(ctx) == 2
    assert tracker.list_calls == 0
    assert "pinned" in capsys.readouterr().err


def test_disabled_section_is_silent_exit_0_without_http(roots, monkeypatch, capsys):
    agent_meta_root, project_root = roots
    _no_transport(monkeypatch)
    ctx = _Ctx(config={"issue-conventions": {"enabled": False},
                       "git": {"platform": "gitlab"}},
               agent_meta_root=agent_meta_root, project_root=project_root)

    assert _run(ctx) == 0
    assert capsys.readouterr().out.strip() == (
        "issue-conventions disabled: nothing to do")


def test_absent_section_defaults_to_enabled_without_http(
        roots, monkeypatch, capsys):
    """#1211 AC-1: a missing section is enabled and reaches the resolve phase."""
    agent_meta_root, project_root = roots
    _no_transport(monkeypatch)
    ctx = _Ctx(config={"git": {"platform": "gitlab"}},
               agent_meta_root=agent_meta_root, project_root=project_root)

    assert _run(ctx) == 2
    assert "Cannot determine the tracker repository" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Defect fixes: prune config level and the numeric id map on --apply
# ---------------------------------------------------------------------------

def test_prune_reads_issue_conventions_sync_block(roots, monkeypatch, capsys):
    """``prune``/``prune-allow`` live under ``issue-conventions.sync`` (schema).

    ``delete`` is projected only under ``--apply`` (IC-5: ``--check``/dry-run is
    read-only by construction), so the delete row is observed on the apply path.
    """
    agent_meta_root, project_root = roots
    config = _config(sync={"prune": True, "prune-allow": ["legacy-label"]})
    tracker = FakeTracker(
        _actual_from(_desired(agent_meta_root, config))
        + [{"name": "legacy-label", "color": "ededed",
            "description": "Legacy"}])
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    deletes = [
        unquote(write["url"].rsplit("/", 1)[-1])
        for write in tracker.writes if write["method"] == "DELETE"
    ]
    assert deletes == ["legacy-label"]
    out = capsys.readouterr().out
    assert "deleted legacy-label" in out
    assert "legacy-label" not in [label["name"] for label in tracker.labels]

    # Negative: a top-level ``sync`` key is not part of the schema and must not
    # activate prune (and the allow list must stay empty).
    capsys.readouterr()
    plain = _config()
    plain["sync"] = {"prune": True, "prune-allow": ["legacy-label"]}
    assert "sync" not in plain["issue-conventions"]
    legacy_tracker = FakeTracker(
        _actual_from(_desired(agent_meta_root, plain))
        + [{"name": "legacy-label", "color": "ededed",
            "description": "Legacy"}])
    _install(monkeypatch, legacy_tracker)
    negative = _Ctx(config=plain, agent_meta_root=agent_meta_root,
                    project_root=project_root, **{"apply": True})

    assert _run(negative) == 0
    assert [w for w in legacy_tracker.writes if w["method"] == "DELETE"] == []
    out = capsys.readouterr().out
    assert "deleted " not in out
    assert "legacy-label" in [label["name"] for label in legacy_tracker.labels]


def test_apply_passes_numeric_id_map_for_id_adapters(roots, monkeypatch, capsys):
    """An adapter with ``ids`` addresses the update by id, never by name."""
    agent_meta_root, project_root = roots
    _extend_registry(agent_meta_root, _GITEA_ADAPTER)
    monkeypatch.setenv("GITEA_URL", "https://codeberg.org")
    monkeypatch.setenv("GITEA_TOKEN", "gitea_testtoken0123456789")
    config = _config(adapter="gitea")
    desired = _desired(agent_meta_root, config)
    assert "type/bug" in desired

    actual = []
    for index, name in enumerate(sorted(desired), start=50):
        label = desired[name]
        actual.append({"name": name, "id": index,
                       "color": label.color, "description": label.description})
    bug = next(entry for entry in actual if entry["name"] == "type/bug")
    bug["id"] = 42
    bug["color"] = "#000000"  # drifted colour -> one update by id

    tracker = FakeTracker(actual)
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    updates = [write for write in tracker.writes if write["method"] == "PATCH"]
    assert len(updates) == 1
    assert "/labels/42" in updates[0]["url"]
    assert "type%2Fbug" not in updates[0]["url"]
    assert "updated type/bug" in capsys.readouterr().out


def test_apply_makes_no_extra_list_for_adapters_without_ids(roots, monkeypatch):
    """Without ``ids`` no name→id map is resolved: still exactly one ``list``."""
    agent_meta_root, project_root = roots
    _extend_registry(agent_meta_root, _GITHUB_ADAPTER)
    monkeypatch.setenv("GITHUB_TOKEN", "gh_testtoken0123456789")
    config = _config(adapter="github")
    tracker = FakeTracker()
    _install(monkeypatch, tracker)
    ctx = _Ctx(config=config, agent_meta_root=agent_meta_root,
               project_root=project_root, **{"apply": True})

    assert _run(ctx) == 0
    assert tracker.list_calls == 1
    assert all(write["method"] == "POST" for write in tracker.writes)


# ---------------------------------------------------------------------------
# CLI surface (F-3)
# ---------------------------------------------------------------------------

def test_help_distinguishes_label_and_labels():
    from sync import _build_arg_parser

    parser = _build_arg_parser()
    helps = {}
    for action in parser._actions:
        for option in action.option_strings:
            helps[option] = action.help or ""

    assert "--labels" in helps and "--explain" in helps
    assert "--backup-label" in helps and "--label" in helps
    assert helps["--labels"] != helps["--backup-label"]
    assert "taxonomy" in helps["--labels"]
    assert "backup" in helps["--backup-label"].lower()
    text = parser.format_help()
    for flag in ("--labels", "--explain", "--backup-label"):
        assert flag in text


# ---------------------------------------------------------------------------
# Documentation obligation (T22, AC-5)
# ---------------------------------------------------------------------------

def test_cli_reference_lists_labels_flags():
    doc = (REPO_ROOT / "docs" / "api" / "cli-reference.md").read_text(encoding="utf-8")

    # Bare flag presence (the ``docs.cli_reference`` gate).
    assert "`--labels`" in doc
    assert "`--explain`" in doc

    # A ``--labels`` row must describe the taxonomy, not merely name the flag.
    labels_lines = [line for line in doc.splitlines() if "`--labels`" in line]
    assert any("taxonomy" in line.lower() for line in labels_lines)

    # The F-3 distinction from the deprecated backup alias is documented too.
    assert "`--label`" in doc and "--backup-label" in doc
