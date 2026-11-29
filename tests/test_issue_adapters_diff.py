"""Diff engine and manifest-based prune (Issue #1188, T17, AC-10 / IC-5 / IC-8).

Covers the desired set (enabled axes only), the create/update/no-op comparison,
the prune rule ``(manifest ∖ desired) ∖ labels(inactive axes)`` plus
``prune_allow``, the "our own prefix is no delete reason" rule (RVW-1188-04) and
the v1 rename contract (K-13/D10: info only, never ``update.new_name``, never a
``rename`` row).

No test opens a socket: the "actual" set is the already-paginated ``list``
payload, exactly what T16's ``iter_pages`` returns.

Run: python -m pytest tests/test_issue_adapters_diff.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    DiffEntry,
    RepositoryIdentity,
    active_prefixes,
    build_desired_labels,
    inactive_prefixes,
    label_diff,
    load_issue_adapters,
    normalize_color,
    owned_prefixes,
    prune_candidates,
    request,
    select_adapter,
)
from lib.issue_conventions import (  # noqa: E402
    render_taxonomy_table,
    resolve_issue_conventions,
)

_ADAPTERS = """\
adapters:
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
          color: "{color}"
          description: "{description}"
      delete:
        method: DELETE
        path: "/repos/{owner}/{repo}/labels/{name}"
    capabilities: [labels]

  # Same taxonomy, opposite colour prefix: the adapter body template owns the
  # '#' so ``DesiredLabel.color`` has to stay raw (T19 regression guard).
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
      allowed-pattern: "^[a-z0-9][a-z0-9:_-]*$"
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
          color: "#{color}"
          description: "{description}"
      delete:
        method: DELETE
        path: "/projects/{project_id}/labels/{name}"
    capabilities: [labels, scoped-labels]
"""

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
          improvement:
            color: "a2eeef"
            description: "Improvement"
      area:
        enabled: false
        cardinality: multi
        values:
          core:
            color: "c5def5"
            description: "Core"
    mapping:
      fix: bug

  # Same content, but the colour carries the '#' and upper case — the latent
  # trap: the adapter body template adds the prefix itself, so the desired set
  # must normalise (regression guard for the '##d73a4a' update loop).
  prefixed:
    taxonomy:
      type:
        enabled: true
        cardinality: single
        values:
          bug:
            color: "#D73A4A"
            description: "Bug"
          feature:
            color: "#0E8A16"
            description: "Feature"
          improvement:
            color: "#A2EEEF"
            description: "Improvement"
      area:
        enabled: false
        cardinality: multi
        values:
          core:
            color: "#C5DEF5"
            description: "Core"
    mapping:
      fix: bug
"""


def _root(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "issue-conventions-presets.yaml").write_text(
        _PRESETS, encoding="utf-8")
    (config_dir / "issue-adapters.yaml").write_text(_ADAPTERS, encoding="utf-8")
    return tmp_path


def _config() -> dict:
    return {
        "issue-conventions": {
            "enabled": True,
            "adapter": "github",
            "taxonomy": {"type": {"enabled": True}, "area": {"enabled": False}},
        },
        "git": {"platform": "github"},
    }


@pytest.fixture()
def resolved(tmp_path):
    return resolve_issue_conventions(_config(), _root(tmp_path))


def _actual(*entries: dict) -> list:
    return list(entries)


def _diff(resolved, actual, **kwargs):
    return label_diff(
        build_desired_labels(resolved),
        actual,
        resolved.projection,
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
        **kwargs,
    )


def _ops(entries) -> list:
    return [(entry.op, entry.name) for entry in entries]


def _infos(entries) -> list:
    return [message for entry in entries for message in entry.info]


def _lines(entries) -> list:
    return [f"{entry.op} {entry.name}".strip() for entry in entries]


# ---------------------------------------------------------------------------
# Desired set and the three basic operations
# ---------------------------------------------------------------------------

def test_desired_set_holds_enabled_axes_only(resolved):
    desired = build_desired_labels(resolved)
    assert list(desired) == ["type/bug", "type/feature", "type/improvement"]
    assert all(label.name.startswith("type/") for label in desired.values())
    assert desired["type/bug"].color == "d73a4a"
    assert desired["type/bug"].description == "Bug"
    assert desired["type/bug"].digest.startswith("sha256:")
    assert desired["type/bug"].axis == "type"
    assert desired["type/bug"].value == "bug"


def test_create_update_noop(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "#d73a4a", "description": "Bug"},
        {"name": "type/feature", "color": "000000", "description": "Feature"},
    )
    entries = _diff(resolved, actual, prune=False)
    assert _ops(entries) == [
        ("no-op", "type/bug"),
        ("update", "type/feature"),
        ("create", "type/improvement"),
    ]
    by_name = {entry.name: entry for entry in entries}
    assert by_name["type/improvement"].desired is not None
    assert by_name["type/feature"].actual["color"] == "000000"
    assert by_name["type/bug"].info == ()


def test_colour_comparison_is_case_insensitive_and_ignores_hash(resolved):
    assert normalize_color("#D73A4A") == normalize_color("d73a4a")
    actual = _actual(
        {"name": "type/bug", "color": "D73A4A", "description": "Bug"},
        {"name": "type/feature", "color": "#0E8A16", "description": "Feature"},
        {"name": "type/improvement", "color": "a2eeef", "description": "Improvement"},
    )
    assert [entry.op for entry in _diff(resolved, actual, prune=False)] == [
        "no-op", "no-op", "no-op",
    ]


def test_description_difference_is_an_update(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "bug"},
    )
    entries = _diff(resolved, actual, prune=False)
    assert ("update", "type/bug") in _ops(entries)


# ---------------------------------------------------------------------------
# Prune (AC-10, IC-5)
# ---------------------------------------------------------------------------

def test_prune_default_false(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    entries = _diff(
        resolved,
        actual,
        prune=False,
        manifest={"legacy-label": "sha256:old"},
        prune_allow=["legacy-label"],
    )
    assert "delete" not in [entry.op for entry in entries]
    assert _infos(entries) == []


def test_prune_true_manifest_entry_deletes(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    entries = _diff(
        resolved, actual, prune=True, manifest={"legacy-label": "sha256:old"}
    )
    deletes = [entry for entry in entries if entry.op == "delete"]
    assert [entry.name for entry in deletes] == ["legacy-label"]
    assert deletes[0].actual["description"] == "old"


def test_prune_true_prune_allow_deletes(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    deletes, infos = prune_candidates(
        actual,
        build_desired_labels(resolved),
        None,
        ["legacy-label"],
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
    )
    assert [entry.name for entry in deletes] == ["legacy-label"]
    assert infos == []


def test_prune_never_deletes_foreign_label_inside_prefix(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "type/needs-design", "color": "ededed", "description": "human"},
    )
    entries = _diff(
        resolved, actual, prune=True, manifest={"legacy-label": "sha256:old"}
    )
    assert "type/needs-design" not in [
        entry.name for entry in entries if entry.op == "delete"
    ]
    assert "prune-candidate-unowned type/needs-design" in _infos(entries)


def test_prune_without_manifest_and_allow_deletes_nothing(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    entries = _diff(resolved, actual, prune=True, manifest=None, prune_allow=[])
    assert "delete" not in [entry.op for entry in entries]
    assert _infos(entries) == ["prune-needs-manifest"]


def test_prune_allow_does_not_bypass_prune_false(resolved):
    actual = _actual(
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    entries = _diff(
        resolved, actual, prune=False, prune_allow=["legacy-label"]
    )
    assert "delete" not in [entry.op for entry in entries]
    assert _infos(entries) == []


def test_disabled_axis_labels_never_deleted(resolved):
    assert "area/" in inactive_prefixes(resolved)
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "area/core", "color": "c5def5", "description": "Core"},
    )
    entries = _diff(
        resolved,
        actual,
        prune=True,
        manifest={"area/core": "sha256:core", "legacy-label": "sha256:old"},
    )
    assert "area/core" not in [entry.name for entry in entries
                              if entry.op == "delete"]
    assert "area/core" not in build_desired_labels(resolved)


def test_candidate_set_is_manifest_minus_desired_minus_inactive(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "area/core", "color": "c5def5", "description": "Core"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    deletes, _ = prune_candidates(
        actual,
        build_desired_labels(resolved),
        {"type/bug": "sha256:bug", "area/core": "sha256:core",
         "legacy-label": "sha256:old"},
        [],
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
    )
    assert [entry.name for entry in deletes] == ["legacy-label"]


# ---------------------------------------------------------------------------
# Rename contract (K-13/D10): info only, never an operation
# ---------------------------------------------------------------------------

def test_new_value_creates_and_reports_rename_candidate(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
    )
    desired = build_desired_labels(resolved)
    desired.pop("type/bug")
    entries = label_diff(
        desired,
        actual,
        resolved.projection,
        prune=True,
        manifest={"type/bug": "sha256:bug"},
        prune_allow=[],
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
    )
    assert ("create", "type/feature") in _ops(entries)
    assert "rename-candidate type/bug" in _infos(entries)
    assert "delete" not in [entry.op for entry in entries]


def test_no_rename_call_in_v1(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
    )
    desired = build_desired_labels(resolved)
    desired.pop("type/bug")
    entries = label_diff(
        desired, actual, resolved.projection, prune=True,
        manifest={"type/bug": "sha256:bug"},
    )
    old = [entry for entry in entries if entry.name == "type/bug"]
    assert [entry.op for entry in old] == ["no-op"]
    assert old[0].info == ("rename-candidate type/bug",)
    assert not hasattr(DiffEntry, "new_name")
    assert all(entry.op != "update" for entry in entries if entry.name == "type/bug")


def test_old_value_leaves_desired_set_but_stays_in_tracker(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "type/feature", "color": "0e8a16", "description": "Feature"},
        {"name": "type/improvement", "color": "a2eeef", "description": "Improvement"},
    )
    desired = build_desired_labels(resolved)
    desired.pop("type/bug")
    entries = label_diff(
        desired, actual, resolved.projection, prune=False,
        manifest={"type/bug": "sha256:bug"},
    )
    assert "type/bug" not in desired
    old = [entry for entry in entries if entry.name == "type/bug"]
    assert [entry.op for entry in old] == ["no-op"]
    # The tracker entry is untouched: no update, no delete, only the info.
    assert _infos(entries) == ["rename-candidate type/bug"]


def test_rename_line_is_never_emitted_in_v1(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
    )
    desired = build_desired_labels(resolved)
    desired.pop("type/bug")
    lines = _lines(label_diff(
        desired, actual, resolved.projection, prune=True,
        manifest={"type/bug": "sha256:bug"},
    ))
    assert not any(line.startswith("rename ") for line in lines)
    assert not any("->" in line for line in lines)
    with pytest.raises(ValueError):
        DiffEntry("rename", "type/bug")


# ---------------------------------------------------------------------------
# Read-only path and prefix classification
# ---------------------------------------------------------------------------

def test_check_never_emits_delete(resolved):
    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "legacy-label", "color": "ededed", "description": "old"},
    )
    entries = _diff(
        resolved,
        actual,
        prune=False,
        manifest={"legacy-label": "sha256:old"},
        prune_allow=["legacy-label"],
    )
    assert [entry.op for entry in entries if entry.op == "delete"] == []


def test_owned_prefixes_are_classification_only(resolved):
    prefixes = owned_prefixes(resolved.projection)
    assert prefixes == ("/",)
    # Classification never yields a candidate on its own: the prefix set is not
    # part of the prune formula (RVW-1188-04).
    actual = _actual({"name": "type/needs-design", "color": "ededed",
                      "description": "human"})
    deletes, infos = prune_candidates(
        actual, {}, {"legacy-label": "sha256:old"}, [],
        inactive_prefixes=inactive_prefixes(resolved),
        active_prefixes=active_prefixes(resolved),
    )
    assert deletes == []
    assert [message for entry in infos for message in entry.info] == [
        "prune-candidate-unowned type/needs-design",
    ]


# ---------------------------------------------------------------------------
# Raw colour vs adapter body prefix (STEP 0 correction, T19 regression guard)
# ---------------------------------------------------------------------------

class _Recorder:
    """Transport that records the exchange and answers one ``201``."""

    def __init__(self):
        self.calls = []
        self.last_headers = {}

    def send(self, method, url, headers, body=None):
        self.calls.append({"method": method, "url": url, "body": body})
        return 201, {"name": "type::bug"}


def test_desired_colour_is_raw_so_body_templates_add_the_prefix(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-test-token")
    root = _root(tmp_path)
    config = _config()
    config["issue-conventions"]["adapter"] = "gitlab"
    config["git"]["platform"] = "gitlab"
    resolved = resolve_issue_conventions(config, root)

    desired = build_desired_labels(resolved)
    label = desired["type::bug"]
    # The raw hex value, NOT the '#{color}' rendering of the adapter.
    assert label.color == "d73a4a"
    assert "#" not in label.color

    adapter = select_adapter(load_issue_adapters(root), "gitlab")
    identity = RepositoryIdentity(
        owner="owner", repo="repo", project_id="owner%2Frepo", host="gitlab.com"
    )
    fake = _Recorder()
    request(
        adapter,
        identity,
        "create",
        transport=fake,
        name=label.name,
        color=label.color,
        description=label.description,
    )

    body = json.loads(fake.calls[0]["body"].decode("utf-8"))
    # Exactly one prefix, added by the body template itself.
    assert body["color"] == "#d73a4a"
    assert body["color"].count("#") == 1
    assert body["name"] == "type::bug"


# ---------------------------------------------------------------------------
# Pre-prefixed / upper-case preset colours (latent '##d73a4a' update loop)
# ---------------------------------------------------------------------------

def test_prefixed_colour_preset_is_a_noop_against_plain_tracker(tmp_path):
    """``color: "#D73A4A"`` in a preset must not cause a permanent update loop."""
    config = _config()
    config["issue-conventions"]["preset"] = "prefixed"
    resolved = resolve_issue_conventions(config, _root(tmp_path))

    desired = build_desired_labels(resolved)
    assert desired["type/bug"].color == "d73a4a"

    actual = _actual(
        {"name": "type/bug", "color": "d73a4a", "description": "Bug"},
        {"name": "type/feature", "color": "0e8a16", "description": "Feature"},
        {"name": "type/improvement", "color": "a2eeef", "description": "Improvement"},
    )
    assert [entry.op for entry in _diff(resolved, actual, prune=False)] == [
        "no-op", "no-op", "no-op",
    ]


def test_prefixed_colour_preset_renders_exactly_one_prefix(
    tmp_path, monkeypatch
):
    """Body template and explain table each emit exactly one '#'."""
    monkeypatch.setenv("GITLAB_TOKEN", "glpat-test-token")
    root = _root(tmp_path)
    config = _config()
    config["issue-conventions"]["adapter"] = "gitlab"
    config["issue-conventions"]["preset"] = "prefixed"
    config["git"]["platform"] = "gitlab"
    resolved = resolve_issue_conventions(config, root)

    label = build_desired_labels(resolved)["type::bug"]
    assert label.color == "d73a4a"

    adapter = select_adapter(load_issue_adapters(root), "gitlab")
    identity = RepositoryIdentity(
        owner="owner", repo="repo", project_id="owner%2Frepo", host="gitlab.com"
    )
    fake = _Recorder()
    request(
        adapter,
        identity,
        "create",
        transport=fake,
        name=label.name,
        color=label.color,
        description=label.description,
    )
    body = json.loads(fake.calls[0]["body"].decode("utf-8"))
    assert body["color"] == "#d73a4a"
    assert body["color"].count("#") == 1

    table = render_taxonomy_table(resolved)
    assert "`#d73a4a`" in table
    assert "##" not in table
