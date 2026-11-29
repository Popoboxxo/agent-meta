"""T28: the one full end-to-end label-sync scenario for issue #1188 (P5).

One scratch project under ``.tmp/scenario-labels-1188/`` is driven through the
real CLI handler (``cli_commands._handle_labels``) against a **real**
``UrllibTransport`` whose requests land on an in-process stdlib ``http.server``
tracker bound to ``127.0.0.1:0`` (the H-1 loopback exception). Every phase of
the plan's "Der eine volle Szenarientest" (T28, steps 1-11) is one test; each
test rebuilds a clean scenario, so no test depends on execution order.

Phases (plan T28):

* a — ``--labels`` dry run: only paginated ``list``, no write, unencoded output
* b — ``--labels --apply``: creates, table, manifest
* c — ``--labels --check``: exit 0, manifest byte-identical
* d — drift: changed colour in the mock -> ``--check`` exit 1
* e — prune: foreign ``type/needs-design`` stays, a manifest label is deleted
* f — rename (D10): ``create <new>``, old label stays, no PATCH/new_name
* g — second ``--apply``: idempotent, zero writes
* h — partial failure (third create 500) and 401 abort (one call)

Additional guarantees: ``list`` is exactly one paginated operation per run,
``type/bug``/``area/core`` travel percent-encoded on write paths and unencoded
in the CLI output, the token never appears in any output/manifest/doc, and
``docs/issue-labels.md`` carries every active value.

No real network beyond loopback, no real token (dummy value from the
environment), no access outside the sanctioned scratch root.

Run: python3 -m pytest tests/test_issue_labels_scenario_1188.py -q
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from unittest import mock

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS = _REPO_ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from lib import cli_commands  # noqa: E402
from lib.issue_adapters import (  # noqa: E402
    STATE_REL_PATH,
    UrllibTransport,
    build_desired_labels,
    label_digest,
    load_state,
    save_state,
)
from lib.issue_conventions import (  # noqa: E402
    GENERATED_MARKER,
    ISSUE_LABELS_DOC_REL,
    render_issue_labels_doc,
    resolve_issue_conventions,
    write_issue_labels_doc,
)
from lib.log import SyncLog  # noqa: E402

REPO_KEY = "acme/demo"
ADAPTER_ID = "scenario"
TOKEN_ENV = "SCENARIO_TOKEN"
#: Dummy value: distinctive enough to grep for leaks, never a real credential.
TOKEN_VALUE = "scenario-dummy-token-0123456789"

SCRATCH = _REPO_ROOT / ".tmp" / "scenario-labels-1188"
_PRESETS_SOURCE = _REPO_ROOT / "config" / "issue-conventions-presets.yaml"

#: Seed of the mock tracker: enough entries for a two-page ``list`` at
#: ``size: 3``. ``type/needs-design`` is the foreign label *inside* our prefix
#: (must never be deleted); the other three are plain human labels.
_SEED_LABELS = (
    {"name": "type/needs-design", "color": "fbca04",
     "description": "Human triage label"},
    {"name": "documentation", "color": "0075ca",
     "description": "Unscoped human label"},
    {"name": "good first issue", "color": "7057ff",
     "description": "Unscoped human label"},
    {"name": "help wanted", "color": "008672",
     "description": "Unscoped human label"},
)


def _adapter_yaml(port: int) -> str:
    """The scenario adapter fixture (real API shape, loopback base URL)."""
    return f"""\
adapters:
  {ADAPTER_ID}:
    kind: http
    auth:
      env: {TOKEN_ENV}
      header: "Authorization: Bearer {{token}}"
    base-url: "http://127.0.0.1:{port}/api/v1"
    defaults:
      separator:
        single: "/"
        multi: "/"
      color-format: "#{{color}}"
      label-case: lower
      max-length: 50
      allowed-pattern: "^[a-z0-9][a-z0-9/_-]*$"
    pagination:
      param: page
      size-param: per_page
      size: 3
    api:
      list:
        method: GET
        path: "/repos/{{owner}}/{{repo}}/labels"
      create:
        method: POST
        path: "/repos/{{owner}}/{{repo}}/labels"
        body:
          name: "{{name}}"
          color: "{{color}}"
          description: "{{description}}"
      update:
        method: PATCH
        path: "/repos/{{owner}}/{{repo}}/labels/{{name}}"
        body:
          name: "{{name}}"
          color: "{{color}}"
          description: "{{description}}"
      delete:
        method: DELETE
        path: "/repos/{{owner}}/{{repo}}/labels/{{name}}"
    capabilities: [labels, issue-labels]
"""


def _base_config(*, type_values=None) -> dict:
    """The scratch ``.meta-config/project.yaml`` content (D9: no remote URL)."""
    taxonomy = {
        "priority": {"enabled": False},
        "area": {
            "enabled": True,
            "values": {
                "core": {"color": "c5def5", "description": "Core runtime"},
                "ui": {"color": "bfdadc", "description": "User interface"},
            },
        },
    }
    if type_values:
        taxonomy["type"] = {"values": type_values}
    return {
        "issue-conventions": {
            "enabled": True,
            "preset": "default",
            "adapter": ADAPTER_ID,
            "repository": {"owner": "acme", "repo": "demo"},
            "taxonomy": taxonomy,
            "sync": {"prune": True, "prune-allow": []},
        },
    }


# ---------------------------------------------------------------------------
# In-process mock tracker (stdlib http.server)
# ---------------------------------------------------------------------------

class _MockTracker:
    """Stateful HTTP tracker with pagination, failure modes and a request log."""

    def __init__(self):
        self.labels = [dict(label) for label in _SEED_LABELS]
        self.requests: list[dict] = []
        self.create_attempts = 0
        #: Answer the n-th create with HTTP 500 (None = never).
        self.fail_create_at: int | None = None
        #: Answer every write with HTTP 401 (abort path).
        self.auth_writes = False
        self.port = 0
        self._lock = threading.Lock()

    # -- state helpers -----------------------------------------------------

    def reset_labels(self, labels=()):
        with self._lock:
            self.labels = [dict(label) for label in labels]
            self.create_attempts = 0

    def add_label(self, name: str, color: str, description: str):
        with self._lock:
            self.labels.append(
                {"name": name, "color": color, "description": description})

    def set_color(self, name: str, color: str):
        with self._lock:
            for label in self.labels:
                if label["name"] == name:
                    label["color"] = color
                    return
        raise AssertionError(f"mock has no label {name!r}")

    def label_names(self) -> set[str]:
        with self._lock:
            return {label["name"] for label in self.labels}

    def colour_of(self, name: str) -> str:
        return self._entry(name)["color"]

    def description_of(self, name: str) -> str:
        return self._entry(name)["description"]

    def _entry(self, name: str) -> dict:
        with self._lock:
            for label in self.labels:
                if label["name"] == name:
                    return dict(label)
        raise AssertionError(f"mock has no label {name!r}")

    # -- HTTP -------------------------------------------------------------

    def handle(self, method, path, query, raw_body, authorization):
        body = json.loads(raw_body.decode("utf-8")) if raw_body else None
        with self._lock:
            self.requests.append({
                "method": method,
                "path": path,
                "query": {key: list(values) for key, values in query.items()},
                "body": body,
                "authorization": authorization,
            })
            if method == "GET" and path.endswith("/labels"):
                return self._list(query)
            if method == "POST" and path.endswith("/labels"):
                return self._create(body)
            name = unquote(path.rsplit("/", 1)[-1])
            if method in ("PATCH", "PUT"):
                return self._update(name, body)
            if method == "DELETE":
                return self._delete(name)
            return 404, {"message": f"unsupported {method} {path}"}

    def _list(self, query):
        page = int(query.get("page", ["1"])[0])
        size = int(query.get("per_page", ["3"])[0])
        entries = sorted(
            (dict(label) for label in self.labels), key=lambda item: item["name"])
        start = (page - 1) * size
        return 200, entries[start:start + size]

    def _create(self, body):
        self.create_attempts += 1
        if self.auth_writes:
            return 401, {"message": "unauthorized"}
        if self.fail_create_at is not None and \
                self.create_attempts == self.fail_create_at:
            return 500, {"message": "tracker exploded"}
        label = {
            "name": (body or {}).get("name", ""),
            "color": (body or {}).get("color", ""),
            "description": (body or {}).get("description", ""),
        }
        self.labels.append(label)
        return 201, label

    def _update(self, name, body):
        if self.auth_writes:
            return 401, {"message": "unauthorized"}
        for label in self.labels:
            if label["name"] != name:
                continue
            if body and body.get("new_name") not in (None, "", name):
                label["name"] = body["new_name"]
            label["color"] = (body or {}).get("color", label["color"])
            label["description"] = (body or {}).get(
                "description", label["description"])
            return 200, label
        return 404, {"message": "not found"}

    def _delete(self, name):
        if self.auth_writes:
            return 401, {"message": "unauthorized"}
        for index, label in enumerate(self.labels):
            if label["name"] == name:
                del self.labels[index]
                return 204, None
        return 404, {"message": "not found"}


def _handler_for(tracker: _MockTracker):
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib naming
            self._dispatch("GET")

        def do_POST(self):  # noqa: N802
            self._dispatch("POST")

        def do_PATCH(self):  # noqa: N802
            self._dispatch("PATCH")

        def do_PUT(self):  # noqa: N802
            self._dispatch("PUT")

        def do_DELETE(self):  # noqa: N802
            self._dispatch("DELETE")

        def _dispatch(self, method: str) -> None:
            parsed = urlsplit(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            status, payload = tracker.handle(
                method,
                parsed.path,
                parse_qs(parsed.query),
                raw,
                self.headers.get("Authorization") or "",
            )
            body = b"" if payload is None else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            if payload is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, *args):  # keep the test output clean
            return

    return _Handler


# ---------------------------------------------------------------------------
# CLI harness
# ---------------------------------------------------------------------------

class _Ctx:
    """Minimal stand-in for ``_SyncContext`` (same shape as the CLI tests)."""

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


@dataclass(frozen=True)
class _RunResult:
    code: int
    out: str
    err: str
    requests: tuple

    @property
    def text(self) -> str:
        return self.out + self.err

    @property
    def writes(self) -> tuple:
        return tuple(
            request for request in self.requests
            if request["method"] in ("POST", "PATCH", "PUT", "DELETE")
        )


class _Scenario:
    """Scratch framework + project root, mock tracker and the real CLI handler."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.framework = self.root / "framework"
        self.project = self.root / "project"
        self.mock = _MockTracker()
        self.config = _base_config()
        self._server = None
        self._thread = None
        self._patches = []

    # -- lifecycle ---------------------------------------------------------

    def __enter__(self) -> "_Scenario":
        self.framework.mkdir(parents=True, exist_ok=True)
        (self.framework / "config").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(
            _PRESETS_SOURCE,
            self.framework / "config" / "issue-conventions-presets.yaml",
        )
        (self.project / ".meta-config").mkdir(parents=True, exist_ok=True)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for(self.mock))
        self._server.daemon_threads = True
        self.mock.port = int(self._server.server_address[1])
        (self.framework / "config" / "issue-adapters.yaml").write_text(
            _adapter_yaml(self.mock.port), encoding="utf-8")
        self.save_config(self.config)

        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self._thread.start()

        self._patches = [
            mock.patch.object(
                cli_commands, "_label_transport", lambda: UrllibTransport()),
            mock.patch.dict(os.environ, {TOKEN_ENV: TOKEN_VALUE}),
        ]
        for patch in self._patches:
            patch.start()
        return self

    def __exit__(self, *exc_info) -> bool:
        for patch in reversed(self._patches):
            patch.stop()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=10)
        shutil.rmtree(self.root, ignore_errors=True)
        return False

    # -- configuration -----------------------------------------------------

    def save_config(self, config: dict) -> None:
        self.config = config
        target = self.project / ".meta-config" / "project.yaml"
        target.write_text(
            yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    def load_config(self) -> dict:
        target = self.project / ".meta-config" / "project.yaml"
        return yaml.safe_load(target.read_text(encoding="utf-8"))

    # -- CLI ---------------------------------------------------------------

    def run(self, **flags) -> _RunResult:
        ctx = _Ctx(
            config=self.load_config(),
            agent_meta_root=self.framework,
            project_root=self.project,
            **flags,
        )
        out, err = io.StringIO(), io.StringIO()
        start = len(self.mock.requests)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                cli_commands._handle_labels(ctx)
                code = 0
            except SystemExit as exc:  # the handler's only exit path
                code = 0 if exc.code is None else int(exc.code)
        return _RunResult(
            code=code,
            out=out.getvalue(),
            err=err.getvalue(),
            requests=tuple(self.mock.requests[start:]),
        )


@pytest.fixture
def scenario():
    """Clean scratch root and in-process tracker, removed again afterwards."""
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.parent.mkdir(parents=True, exist_ok=True)
    instance = _Scenario(SCRATCH)
    instance.__enter__()
    try:
        yield instance
    finally:
        instance.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _list_pages(requests) -> list[int]:
    """Page numbers of the ``list`` requests of one run, in request order."""
    return [
        int(request["query"].get("page", ["1"])[0])
        for request in requests
        if request["method"] == "GET" and request["path"].endswith("/labels")
    ]


def _assert_one_paginated_list(requests) -> list[int]:
    """Exactly one ``list`` operation, read page by page without gaps."""
    pages = _list_pages(requests)
    assert pages, "the run issued no list request"
    assert pages.count(1) == 1, f"more than one list operation: {pages}"
    assert pages == list(range(1, len(pages) + 1)), f"non-sequential pages: {pages}"
    for request in requests:
        if request["method"] == "GET":
            assert request["path"].endswith("/labels")
            assert request["query"].get("per_page") == ["3"]
    return pages


def _desired_names(resolved) -> list[str]:
    return sorted(build_desired_labels(resolved))


def _record_manifest_label(scenario, name, color, description):
    """Simulate an earlier successful run that recorded *name* in the manifest."""
    state = load_state(scenario.project)
    save_state(
        scenario.project,
        state,
        applied_names={name: label_digest(name, color, description)},
        adapter_id=ADAPTER_ID,
        repo_key=REPO_KEY,
    )


def _manifest_path(scenario) -> Path:
    return scenario.project / STATE_REL_PATH


def _assert_no_token(*texts: str) -> None:
    for text in texts:
        assert TOKEN_VALUE not in text, "the tracker token leaked into an artifact"


# ---------------------------------------------------------------------------
# Phase a: dry run
# ---------------------------------------------------------------------------

def test_phase_a_dry_run_only_lists_and_prints_unencoded_names(scenario):
    result = scenario.run()

    assert result.code == 0
    assert result.writes == ()
    assert _assert_one_paginated_list(result.requests) == [1, 2]
    assert not _manifest_path(scenario).exists()
    assert "create type/bug" in result.out
    assert "create area/core" in result.out
    assert "type%2Fbug" not in result.text
    assert "area%2Fcore" not in result.text
    assert "summary: 9 create, 0 update, 0 no-op" in result.out
    _assert_no_token(result.text)


# ---------------------------------------------------------------------------
# Phase b: apply
# ---------------------------------------------------------------------------

def test_phase_b_apply_creates_labels_table_and_manifest(scenario):
    result = scenario.run(apply=True)

    assert result.code == 0
    expected = _desired_names(
        resolve_issue_conventions(scenario.load_config(), scenario.framework))
    assert expected == sorted([
        "area/core", "area/ui",
        "type/bug", "type/documentation", "type/feature", "type/improvement",
        "type/maintenance", "type/question", "type/security",
    ])

    creates = [request for request in result.writes if request["method"] == "POST"]
    # Create is a collection POST (real API shape): the name travels in the body.
    assert len(creates) == len(expected)
    assert all(
        request["path"] == "/api/v1/repos/acme/demo/labels"
        for request in creates
    )
    assert {request["body"]["name"] for request in creates} == set(expected)

    assert "apply acme/demo" in result.out
    assert "created type/bug" in result.out
    assert "created area/core" in result.out
    # 9 creates; the safe-default ``prune-needs-manifest`` hint is a global
    # note, not a row (no manifest exists yet on the very first apply, so prune
    # deletes nothing).
    assert "info: prune-needs-manifest" in result.out
    assert "summary: 9 row(s), 0 failed" in result.out
    assert "wrote .meta-config/issue-labels-state.json" in result.out
    assert "type%2Fbug" not in result.text

    manifest = _manifest_path(scenario)
    assert manifest.exists()
    manifest_text = manifest.read_text(encoding="utf-8")
    assert "type/bug" in manifest_text
    assert "area/core" in manifest_text
    assert "type%2Fbug" not in manifest_text
    _assert_no_token(result.text, manifest_text)

    # The dummy token really travelled in the auth header (positive control).
    assert any(
        request["authorization"] == f"Bearer {TOKEN_VALUE}"
        for request in result.requests
    )


def test_write_paths_percent_encode_slash_labels_and_output_stays_plain(scenario):
    assert scenario.run(apply=True).code == 0
    scenario.mock.set_color("type/bug", "000000")
    scenario.mock.set_color("area/core", "111111")

    result = scenario.run(apply=True)

    assert result.code == 0
    patches = [
        request["path"] for request in result.writes
        if request["method"] == "PATCH"
    ]
    assert any(path.endswith("/labels/type%2Fbug") for path in patches)
    assert any(path.endswith("/labels/area%2Fcore") for path in patches)
    assert "updated type/bug" in result.out
    assert "updated area/core" in result.out
    assert "type%2Fbug" not in result.text
    assert "area%2Fcore" not in result.text
    assert _assert_one_paginated_list(result.requests)[0] == 1


# ---------------------------------------------------------------------------
# Generated documentation (AC-22)
# ---------------------------------------------------------------------------

def test_generated_doc_carries_every_active_value_and_no_token(scenario):
    assert scenario.run(apply=True).code == 0
    resolved = resolve_issue_conventions(
        scenario.load_config(), scenario.framework)
    target = scenario.project / ISSUE_LABELS_DOC_REL
    target.parent.mkdir(parents=True, exist_ok=True)

    assert write_issue_labels_doc(
        scenario.project, resolved, dry_run=False, force=False, log=SyncLog()
    ) is True

    document = target.read_text(encoding="utf-8")
    assert document == render_issue_labels_doc(resolved, "project")
    assert GENERATED_MARKER in document
    for name in _desired_names(resolved):
        assert f"`{name}`" in document
    assert "type%2Fbug" not in document
    _assert_no_token(document)


# ---------------------------------------------------------------------------
# Phase c: check is clean
# ---------------------------------------------------------------------------

def test_phase_c_check_is_clean_and_leaves_manifest_byte_identical(scenario):
    assert scenario.run(apply=True).code == 0
    manifest = _manifest_path(scenario)
    before = manifest.read_bytes()

    result = scenario.run(check=True)

    assert result.code == 0
    assert result.writes == ()
    assert _assert_one_paginated_list(result.requests) == [1, 2, 3, 4, 5]
    assert "create " not in result.out
    assert "update " not in result.out
    assert "summary: 0 create, 0 update, 9 no-op" in result.out
    assert manifest.read_bytes() == before
    _assert_no_token(result.text)


# ---------------------------------------------------------------------------
# Phase d: drift
# ---------------------------------------------------------------------------

def test_phase_d_check_exits_1_after_a_colour_drift(scenario):
    assert scenario.run(apply=True).code == 0
    manifest = _manifest_path(scenario)
    before = manifest.read_bytes()
    scenario.mock.set_color("type/bug", "000000")

    result = scenario.run(check=True)

    assert result.code == 1
    assert result.writes == ()
    assert "update type/bug" in result.out
    assert manifest.read_bytes() == before
    _assert_no_token(result.text)


# ---------------------------------------------------------------------------
# Phase e: prune
# ---------------------------------------------------------------------------

def test_phase_e_prune_deletes_manifest_label_and_keeps_foreign_prefix_label(scenario):
    assert scenario.run(apply=True).code == 0
    # A label an earlier run recorded in the manifest, still on the tracker.
    _record_manifest_label(scenario, "legacy-label", "ededed", "Legacy label")
    scenario.mock.add_label("legacy-label", "ededed", "Legacy label")

    result = scenario.run(apply=True)

    assert result.code == 0
    deletes = [
        request["path"] for request in result.writes
        if request["method"] == "DELETE"
    ]
    assert deletes == ["/api/v1/repos/acme/demo/labels/legacy-label"]
    assert "deleted legacy-label" in result.out

    names = scenario.mock.label_names()
    assert "legacy-label" not in names
    # The foreign label INSIDE our prefix is classified, never deleted.
    assert "type/needs-design" in names
    assert "prune-candidate-unowned type/needs-design" in result.out
    assert not any("needs-design" in path for path in deletes)
    _assert_no_token(result.text)


# ---------------------------------------------------------------------------
# Phase f: rename (D10)
# ---------------------------------------------------------------------------

def test_phase_f_rename_creates_new_value_and_never_renames_in_place(scenario):
    scenario.save_config(_base_config(type_values={
        "obsolete": {"color": "5319e7", "description": "Retired value"},
    }))
    first = scenario.run(apply=True)
    assert first.code == 0
    assert "type/obsolete" in scenario.mock.label_names()
    obsolete_colour = scenario.mock.colour_of("type/obsolete")
    obsolete_description = scenario.mock.description_of("type/obsolete")

    scenario.save_config(_base_config(type_values={
        "chore": {"color": "fef2c0", "description": "Chore / tech debt"},
    }))

    check = scenario.run(check=True)
    assert check.code == 1
    assert check.writes == ()
    assert "create type/chore" in check.out
    assert "info: rename-candidate type/obsolete" in check.out

    applied = scenario.run(apply=True)
    assert applied.code == 0
    assert "created type/chore" in applied.out
    # D10: no rename in v1 — reported, never written.
    assert "rename-candidate type/obsolete" in applied.out
    assert not [
        request for request in applied.writes
        if request["method"] in ("PATCH", "PUT")
    ]
    assert not any(
        request["body"] and "new_name" in request["body"]
        for request in applied.writes
    )
    names = scenario.mock.label_names()
    assert "type/chore" in names
    assert "type/obsolete" in names
    assert scenario.mock.colour_of("type/obsolete") == obsolete_colour
    # The old label is untouched — only reported, never rewritten.
    assert scenario.mock.description_of("type/obsolete") == obsolete_description
    _assert_no_token(check.text, applied.text)


# ---------------------------------------------------------------------------
# Phase g: idempotency
# ---------------------------------------------------------------------------

def test_phase_g_second_apply_is_idempotent(scenario):
    first = scenario.run(apply=True)
    assert first.code == 0
    writes_after_first = len(first.writes)
    assert writes_after_first == 9

    second = scenario.run(apply=True)

    assert second.code == 0
    assert second.writes == ()
    assert len(first.writes) == writes_after_first
    # 9 unchanged labels plus the foreign-label classification row: every row
    # is a no-op, no create/update/delete reached the tracker.
    table_rows = [
        line for line in second.out.splitlines()
        if line.startswith(
            ("created ", "updated ", "deleted ", "failed ", "no-op "))
    ]
    assert len(table_rows) == 10
    assert all(line.startswith("no-op ") for line in table_rows)
    assert "prune-candidate-unowned type/needs-design" in second.out

    dry = scenario.run()
    assert dry.code == 0
    diff_lines = [
        line for line in dry.out.splitlines()
        if line and not line.startswith("summary:")
    ]
    assert len(diff_lines) == 9
    assert all(line.startswith("no-op ") for line in diff_lines)
    assert "summary: 0 create, 0 update, 9 no-op" in dry.out


# ---------------------------------------------------------------------------
# Phase h: failure modes
# ---------------------------------------------------------------------------

def test_phase_h_partial_failure_third_create_500_exits_1_with_table(scenario):
    scenario.mock.reset_labels([])
    scenario.mock.fail_create_at = 3

    result = scenario.run(apply=True)

    assert result.code == 1
    # Third create in sorted order is ``type/bug``; the run continues.
    assert "failed type/bug: HTTP 500" in result.out
    assert "created area/core" in result.out
    assert "created type/security" in result.out
    # 9 create rows; the safe-default prune hint is a note, not a row.
    assert "summary: 9 row(s), 1 failed" in result.out
    creates = [request for request in result.writes if request["method"] == "POST"]
    assert len(creates) == 9
    assert _manifest_path(scenario).exists()
    _assert_no_token(result.text)


def test_phase_h_auth_abort_stops_after_exactly_one_write(scenario):
    scenario.mock.reset_labels([])
    scenario.mock.auth_writes = True

    result = scenario.run(apply=True)

    assert result.code == 1
    assert len(result.writes) == 1
    assert "failed area/core: HTTP 401" in result.out
    assert "summary: 1 row(s), 1 failed, aborted" in result.out
    assert _assert_one_paginated_list(result.requests) == [1]
    _assert_no_token(result.text)


# ---------------------------------------------------------------------------
# Token hygiene across the whole flow (AC-8)
# ---------------------------------------------------------------------------

def test_no_token_leaks_across_the_whole_flow(scenario):
    applied = scenario.run(apply=True)
    assert applied.code == 0
    clean_check = scenario.run(check=True)
    assert clean_check.code == 0
    scenario.mock.set_color("type/bug", "000000")
    drifted = scenario.run(check=True)
    assert drifted.code == 1

    resolved = resolve_issue_conventions(
        scenario.load_config(), scenario.framework)
    target = scenario.project / ISSUE_LABELS_DOC_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    write_issue_labels_doc(
        scenario.project, resolved, dry_run=False, force=False, log=SyncLog())

    scenario.mock.reset_labels([])
    scenario.mock.fail_create_at = 3
    partial = scenario.run(apply=True)
    assert partial.code == 1

    manifest_text = _manifest_path(scenario).read_text(encoding="utf-8")
    document = target.read_text(encoding="utf-8")
    _assert_no_token(
        applied.text, clean_check.text, drifted.text, partial.text,
        manifest_text, document,
    )
    # Positive control: the token is only ever in the Authorization header.
    assert applied.requests[0]["authorization"] == f"Bearer {TOKEN_VALUE}"
    assert all(
        TOKEN_VALUE not in request["path"]
        for request in applied.requests
    )
