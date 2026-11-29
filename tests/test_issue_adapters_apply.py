"""Apply engine, partial failure, auth abort and single-axis (Issue #1188, T18).

Covers AC-18 (a failing label does not stop the others, nothing is rolled back and
nothing is deleted), AC-19 (``401``/``403`` abort after the first call) and AC-7
(the single-axis decision is capability-driven, never adapter-driven), plus the
retry policy of D14/K-17 as seen from the apply layer: no retry for ``5xx`` or a
timeout, exactly one retry for ``429``.

No test opens a socket and no test sleeps: every exchange goes through
``FakeTransport`` and its injected ``FakeSleep``. The diff is a hand-made
``DiffEntry`` list — T17 owns the diff, this file owns the apply.

Run: python -m pytest tests/test_issue_adapters_apply.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    INFO_PRUNE_NEEDS_MANIFEST,
    ApplyEntry,
    ApplyResult,
    CreatePolicy,
    DesiredLabel,
    DiffEntry,
    RepositoryIdentity,
    TransportError,
    apply_labels,
    build_desired_labels,
    creation_policy,
    enforce_single_axis,
    label_diff,
    label_digest,
    load_issue_adapters,
    render_apply_table,
    select_adapter,
)
from lib.issue_conventions import (  # noqa: E402
    ResolvedTaxonomy,
    render_creation_policy,
    render_label_map,
    resolve_issue_conventions,
)

IDENTITY = RepositoryIdentity(
    owner="owner", repo="repo", project_id="owner%2Frepo", host="github.com"
)
TOKEN = "ghp_testtoken0123456789"

COLOR = "d73a4a"


# ---------------------------------------------------------------------------
# Fakes: responses are queued, the sleep is recorded
# ---------------------------------------------------------------------------

class FakeSleep:
    """Records the requested delay; never sleeps."""

    def __init__(self):
        self.waits = []

    def __call__(self, seconds):
        self.waits.append(seconds)


class FakeTransport:
    """In-process transport with an exact response queue.

    A response is ``(status, payload)``, a mapping with
    ``status``/``payload``/``headers``, or an exception instance to raise.
    Running out of queued responses is a test bug and fails loudly.
    """

    def __init__(self, *responses, sleep=None):
        self._responses = list(responses)
        self.calls = []
        self.last_headers = {}
        self.sleep = sleep if sleep is not None else FakeSleep()

    def send(self, method, url, headers, body=None):
        self.calls.append(
            {"method": method, "url": url, "headers": dict(headers), "body": body}
        )
        if not self._responses:
            raise AssertionError(f"unexpected extra request to {url!r}")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, dict):
            self.last_headers = dict(response.get("headers") or {})
            return int(response.get("status", 200)), response.get("payload")
        status, payload = response
        self.last_headers = {}
        return status, payload


# ---------------------------------------------------------------------------
# Adapters: the real registry, selected by id
# ---------------------------------------------------------------------------

@pytest.fixture
def adapters():
    return load_issue_adapters(REPO_ROOT)


@pytest.fixture
def github(adapters, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    return select_adapter(adapters, "github")


@pytest.fixture
def gitlab(adapters, monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN", TOKEN)
    return select_adapter(adapters, "gitlab")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _desired(name: str) -> DesiredLabel:
    return DesiredLabel(
        name=name,
        color=COLOR,
        description=name,
        axis=name.split("/")[0].split("::")[0],
        value="value",
        digest=label_digest(name, COLOR, name),
    )


def _creates(*names: str) -> list:
    return [DiffEntry("create", name, desired=_desired(name)) for name in names]


def _statuses(result: ApplyResult) -> list:
    return [entry.status for entry in result.entries]


def _names(result: ApplyResult) -> list:
    return [entry.name for entry in result.entries]


def _methods(fake: FakeTransport) -> list:
    return [call["method"] for call in fake.calls]


def _paths(fake: FakeTransport) -> list:
    return [urlsplit(call["url"]).path for call in fake.calls]


def _hits(fake: FakeTransport) -> int:
    return len(fake.calls)


# ---------------------------------------------------------------------------
# Partial failure (AC-18)
# ---------------------------------------------------------------------------

def test_partial_failure_keeps_other_labels(github):
    diff = _creates("type/a", "type/b", "type/c", "type/d", "type/e")
    fake = FakeTransport(
        (201, {"name": "type/a"}),
        (201, {"name": "type/b"}),
        (500, {"message": "boom"}),
        (201, {"name": "type/d"}),
        (201, {"name": "type/e"}),
    )

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 5
    assert _statuses(result) == [
        "created",
        "created",
        "failed",
        "created",
        "created",
    ]
    assert _names(result) == ["type/a", "type/b", "type/c", "type/d", "type/e"]
    assert result.failed == 1
    assert result.aborted is False
    assert result.exit_code == 1
    # No rollback and never a delete: the failed label simply stays unapplied.
    assert [entry for entry in result.entries if entry.status == "failed"] == [
        ApplyEntry("create", "type/c", "failed", "HTTP 500")
    ]
    assert "DELETE" not in _methods(fake)
    table = render_apply_table(result)
    assert "created type/a" in table
    assert "failed type/c: HTTP 500" in table


# ---------------------------------------------------------------------------
# Auth abort (AC-19)
# ---------------------------------------------------------------------------

def test_401_aborts_after_first_call(github):
    diff = _creates("type/a", "type/b", "type/c")
    fake = FakeTransport((401, {"message": "bad credentials"}))

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 1
    assert result.aborted is True
    assert result.failed == 1
    assert result.exit_code == 1
    assert _statuses(result) == ["failed"]
    assert _names(result) == ["type/a"]


def test_403_aborts_like_401(github):
    diff = _creates("type/a", "type/b", "type/c")
    fake = FakeTransport((403, {"message": "forbidden"}))

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 1
    assert result.aborted is True
    assert result.exit_code == 1
    assert render_apply_table(result) == ["failed type/a: HTTP 403"]


# ---------------------------------------------------------------------------
# Single-axis rule (AC-7)
# ---------------------------------------------------------------------------

def test_single_axis_scoped_replaces_second_type(gitlab):
    assert "scoped-labels" in gitlab.capabilities
    labels = ["type::bug", "type::feature", "area::core"]

    outcome = enforce_single_axis(gitlab, labels)

    assert outcome.decision == "replace"
    assert [name for name in outcome.labels if name.startswith("type::")] == [
        "type::bug"
    ]
    assert "area::core" in outcome.labels
    assert "type::feature" in outcome.message
    assert outcome.reason == "scoped-labels"


def test_single_axis_unscoped_refuses(github):
    assert "scoped-labels" not in github.capabilities
    labels = ["type/bug", "type/feature"]

    outcome = enforce_single_axis(github, labels, mode="error")

    assert outcome.decision == "refuse"
    # Nothing is dropped on a refusal: the caller renders what conflicts.
    assert outcome.labels == ("type/bug", "type/feature")
    assert "type/feature" in outcome.message


def test_single_axis_warn_mode_only_warns(github):
    labels = ["type/bug", "type/feature"]

    warn = enforce_single_axis(github, labels, mode="warn")
    assert warn.decision == "allow"
    assert warn.labels == tuple(labels)
    assert warn.message.startswith("warning:")

    off = enforce_single_axis(github, labels, mode="off")
    assert off.decision == "allow"
    assert off.labels == tuple(labels)
    assert off.message == ""

    clean = enforce_single_axis(github, ["type/bug", "area/core"], mode="error")
    assert clean.decision == "allow"
    assert clean.message == ""


# ---------------------------------------------------------------------------
# Retry policy as seen from the apply layer (D14 / K-17)
# ---------------------------------------------------------------------------

def test_no_retry_for_500(github):
    diff = _creates("type/a")
    fake = FakeTransport((500, {"message": "boom"}))

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 1
    assert result.failed == 1
    assert result.exit_code == 1
    assert _statuses(result) == ["failed"]


def test_no_retry_for_timeout(github):
    diff = _creates("type/a")
    fake = FakeTransport(TransportError("timed out after 15s"))

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 1
    assert result.failed == 1
    assert result.exit_code == 1
    assert _statuses(result) == ["failed"]
    assert "timed out" in render_apply_table(result)[0]


def test_retry_once_on_429_with_retry_after(github):
    diff = _creates("type/a")
    fake = FakeTransport(
        {"status": 429, "payload": {}, "headers": {"Retry-After": "2"}},
        (201, {"name": "type/a"}),
    )

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 2
    # Both exchanges address the same label — the retry is not a second label.
    assert _paths(fake)[0] == _paths(fake)[1]
    assert _statuses(result) == ["created"]
    assert result.exit_code == 0
    # The wait comes from Retry-After and is never slept through (D14).
    assert fake.sleep.waits == [2.0]


def test_429_twice_fails_after_single_retry(github):
    diff = _creates("type/a", "type/b")
    fake = FakeTransport(
        {"status": 429, "payload": {}, "headers": {"Retry-After": "1"}},
        {"status": 429, "payload": {}, "headers": {"Retry-After": "1"}},
        (201, {"name": "type/b"}),
    )

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    # Two calls for the failing label (initial + the single retry), then the next
    # label is still processed: the retry budget is per request, not per run.
    assert _hits(fake) == 3
    assert _paths(fake)[0] == _paths(fake)[1]
    assert _statuses(result) == ["failed", "created"]
    assert render_apply_table(result)[0].startswith("failed type/a: HTTP 429")
    assert result.failed == 1
    assert result.aborted is False
    assert result.exit_code == 1


def test_retry_still_aborts_on_401_after_retry(github):
    diff = _creates("type/a", "type/b")
    fake = FakeTransport(
        {"status": 429, "payload": {}, "headers": {"Retry-After": "1"}},
        (401, {"message": "bad credentials"}),
        (201, {"name": "type/b"}),
    )

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 2
    assert _statuses(result) == ["failed"]
    assert result.aborted is True
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Result table
# ---------------------------------------------------------------------------

def test_result_table_is_stable():
    result = ApplyResult(
        entries=(
            ApplyEntry("create", "type/bug", "created"),
            ApplyEntry("update", "area/core", "updated"),
            ApplyEntry("create", "area/infra", "failed", "HTTP 500"),
            ApplyEntry("no-op", "type/feature", "no-op"),
            ApplyEntry("delete", "legacy-label", "deleted"),
        ),
        failed=1,
        aborted=False,
        exit_code=1,
    )

    expected = [
        "created type/bug",
        "updated area/core",
        "failed area/infra: HTTP 500",
        "no-op type/feature",
        "deleted legacy-label",
    ]
    assert render_apply_table(result) == expected
    assert render_apply_table(result) == expected


def test_unchanged_labels_render_as_noop_not_skipped(github):
    """An unchanged run says ``no-op`` — it never reads ``skipped ...: no change``.

    The diff op is the status of a ``no-op`` row (regression: it used to fall
    through the operation lookup and render as a skipped row with the filler
    reason ``no change``).
    """
    names = ("type/bug", "type/feature")
    diff = [
        DiffEntry("no-op", name, desired=_desired(name),
                  actual={"name": name, "color": COLOR, "description": name})
        for name in names
    ]
    fake = FakeTransport()  # any request is a test bug

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 0
    assert _statuses(result) == ["no-op", "no-op"]
    assert result.exit_code == 0
    table = render_apply_table(result)
    assert table == ["no-op type/bug", "no-op type/feature"]
    assert not any(row.startswith("skipped") for row in table)
    assert "no change" not in "\n".join(table)


def test_global_prune_info_renders_without_name_field(github):
    """``prune-needs-manifest`` is global: one ``info:`` line, no empty-name row."""
    diff = [DiffEntry("no-op", "", info=(INFO_PRUNE_NEEDS_MANIFEST,))]
    fake = FakeTransport()

    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _hits(fake) == 0
    assert result.entries == ()
    assert result.exit_code == 0
    assert render_apply_table(result) == ["info: prune-needs-manifest"]


# ---------------------------------------------------------------------------
# Missing-label policy (T19, AC-17)
# ---------------------------------------------------------------------------

def _resolved(mode: str) -> ResolvedTaxonomy:
    return ResolvedTaxonomy(
        enabled=True,
        create_policy=mode,
        mapping={"fix": "bug"},
    )


def test_policy_warn_and_omit_is_default():
    expected = CreatePolicy(
        pre_sync=False, omit_on_missing=True, abort_on_missing=False
    )

    assert creation_policy("warn-and-omit") == expected
    assert creation_policy(None) == expected
    assert creation_policy("") == expected
    # Unknown values never fail hard and never silently promote to another mode.
    assert creation_policy("no-such-mode") == expected


def test_policy_create_runs_sync_first():
    policy = creation_policy("create")

    assert policy.pre_sync is True
    assert policy.omit_on_missing is False
    assert policy.abort_on_missing is False

    rendered = render_creation_policy(_resolved("create"))
    assert "sync.py --labels --apply" in rendered
    # Only the sync-first mode names the command; the other two never do.
    assert "sync.py --labels --apply" not in render_creation_policy(
        _resolved("warn-and-omit"))
    assert "sync.py --labels --apply" not in render_creation_policy(
        _resolved("fail"))


def test_policy_fail_aborts():
    policy = creation_policy("fail")

    assert policy.abort_on_missing is True
    assert policy.omit_on_missing is False
    assert policy.pre_sync is False
    assert "abort" in render_creation_policy(_resolved("fail"))


def test_rendered_block_names_all_three_modes():
    resolved = _resolved("create")
    block = render_creation_policy(resolved)

    for mode in ("warn-and-omit", "create", "fail"):
        assert f"`{mode}`" in block

    label_map = render_label_map(resolved)
    assert block in label_map
    # Appended after the existing lines, order untouched.
    single_rule = "- Apply exactly one value per single-cardinality axis per issue."
    missing_rule = "- Missing label on create:"
    assert label_map.index(single_rule) < label_map.index(missing_rule)
    assert label_map.index(missing_rule) < label_map.index(block)

    # No seventh template variable: disabled mode stays byte-identical.
    disabled = ResolvedTaxonomy(enabled=False)
    assert render_label_map(disabled) == ""
    assert render_creation_policy(disabled) == ""


# ---------------------------------------------------------------------------
# Idempotency: the second apply is a pure no-op run (T20, AC-4)
# ---------------------------------------------------------------------------

_TRACKER_YAML = """\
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
"""

_PRESETS_YAML = """\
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
      area:
        enabled: false
        cardinality: multi
        values:
          core:
            color: "c5def5"
            description: "Core"
    mapping:
      fix: bug
"""


def _tmp_root(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "issue-adapters.yaml").write_text(_TRACKER_YAML, encoding="utf-8")
    (config_dir / "issue-conventions-presets.yaml").write_text(
        _PRESETS_YAML, encoding="utf-8")
    return tmp_path


class StatefulTransport:
    """In-memory tracker: ``create`` stores the label, ``list`` returns it.

    The important property for AC-4: the read path reflects every write, so the
    second diff is computed against the tracker's real state, not against a
    hand-written fixture.
    """

    def __init__(self):
        self.labels = {}
        self.calls = []
        self.writes = 0
        self.last_headers = {}

    def labels_list(self) -> list:
        return [dict(item) for item in self.labels.values()]

    def send(self, method, url, headers, body=None):
        self.calls.append({"method": method, "url": url})
        path = urlsplit(url).path
        if method == "GET" and path.endswith("/labels"):
            return 200, self.labels_list()
        if method == "POST" and path.endswith("/labels"):
            self.writes += 1
            raw = body.decode("utf-8") if isinstance(body, bytes) else body
            payload = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
            name = str(payload["name"])
            self.labels[name] = {
                "name": name,
                "color": str(payload.get("color") or ""),
                "description": str(payload.get("description") or ""),
            }
            return 201, dict(self.labels[name])
        raise AssertionError(f"unexpected {method} {path}")


def test_second_apply_is_all_noop(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    root = _tmp_root(tmp_path)
    config = {
        "issue-conventions": {
            "enabled": True,
            "adapter": "github",
            "taxonomy": {"type": {"enabled": True}, "area": {"enabled": False}},
        },
        "git": {"platform": "github"},
    }
    resolved = resolve_issue_conventions(config, root)
    adapter = select_adapter(load_issue_adapters(root), "github")
    tracker = StatefulTransport()

    desired = build_desired_labels(resolved)
    first_diff = label_diff(desired, tracker.labels_list(), resolved.projection)
    first = apply_labels(adapter, IDENTITY, first_diff, transport=tracker)

    assert [entry.op for entry in first_diff] == ["create"] * len(desired)
    assert _statuses(first) == ["created"] * len(desired)
    assert first.exit_code == 0
    assert tracker.writes == len(desired)
    assert set(tracker.labels) == set(desired)

    second_diff = label_diff(
        build_desired_labels(resolved), tracker.labels_list(), resolved.projection
    )
    assert [entry.op for entry in second_diff] == ["no-op"] * len(desired)

    writes_before = tracker.writes
    second = apply_labels(adapter, IDENTITY, second_diff, transport=tracker)

    assert tracker.writes == writes_before  # not a single write call
    assert [entry.op for entry in second.entries] == ["no-op"] * len(desired)
    assert set(_statuses(second)) == {"no-op"}
    assert all(not row.startswith("skipped") for row in render_apply_table(second))
    assert second.failed == 0
    assert second.aborted is False
    assert second.exit_code == 0


# ---------------------------------------------------------------------------
# Colour drift reaches the apply layer (T17 -> T18 hand-off, IC-5)
# ---------------------------------------------------------------------------

def test_colour_only_drift_is_update_and_apply_writes_desired_colour(github):
    """A colour-only drift must be ``update`` in the diff and reach the body.

    The tracker returns the colour without ``#`` and in any case, so the
    comparison is prefix- and case-insensitive (same colour -> ``no-op``); a
    genuinely different colour must not be swallowed as ``no-op``, because the
    apply engine derives its writes from the diff and would otherwise never
    correct the colour of an existing label.
    """
    desired = {"type/bug": _desired("type/bug")}

    same_colour = [
        {"name": "type/bug", "color": "#D73A4A", "description": "type/bug"}
    ]
    assert [entry.op for entry in label_diff(desired, same_colour, None)] == ["no-op"]

    drifted = [
        {"name": "type/bug", "color": "000000", "description": "type/bug"}
    ]
    diff = label_diff(desired, drifted, None)
    assert [entry.op for entry in diff] == ["update"]

    fake = FakeTransport((200, {"name": "type/bug"}))
    result = apply_labels(github, IDENTITY, diff, transport=fake)

    assert _methods(fake) == ["PATCH"]
    body = fake.calls[0]["body"]
    payload = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    assert payload["color"] == COLOR
    assert _statuses(result) == ["updated"]
