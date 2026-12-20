"""Error-handling batch 2 (issue #1593, WP-C): red-first tests for small findings.

Each test pins one triaged finding in ``scripts/lib/`` to an observable
behaviour instead of a raw exception or a silent shortcut:

* ``issue_adapters``: a raw ``project-id`` override is URL-encoded once; the
  pagination cap raises instead of returning a silent subset; mixed
  ``::``/``/`` label sets cannot bypass the single-axis rule.
* ``fleet_client``: a ``busy`` rejection does not poison the command-id
  dedupe cache; the accepted-ack wait honours ``stop()``.
* ``skill_admin``: a repo URL that derives an unsafe submodule name (path
  segment) is rejected; a registry that is not a mapping fails as ``SyncError``
  instead of ``AttributeError``.
* ``dispatch_depth``: an unreadable provider config is reported as
  ``SyncError``, not as a raw ``OSError``/``UnicodeDecodeError``.
* ``file_affinity``: the hidden-directory filter looks at project-relative
  parts, so a checkout below a dot-directory is still indexed.
* ``external_tools_drift``: ``_dir_is_fully_managed`` never follows symlinks
  (recursion/escape guard), it fails closed as foreign.
"""
from __future__ import annotations

import sys
import threading
import time
import unittest.mock as mock
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import fleet_client, issue_adapters  # noqa: E402
from lib.dispatch_depth import write_dispatch_depth_config  # noqa: E402
from lib.external_tools_drift import _dir_is_fully_managed  # noqa: E402
from lib.file_affinity import _ProjectContext  # noqa: E402
from lib.io import SyncError  # noqa: E402
from lib.issue_adapters import (  # noqa: E402
    AdapterConfig,
    RepositoryIdentity,
    TrackerRequestError,
    build_target_url,
    enforce_single_axis,
    iter_pages,
    resolve_repository,
)
from lib.log import SyncLog  # noqa: E402
from lib.skill_admin import add_skill  # noqa: E402

IDENTITY = RepositoryIdentity(
    owner="owner", repo="repo", project_id="owner%2Frepo", host="github.com"
)


def _adapter(**overrides) -> AdapterConfig:
    """Minimal resolved adapter; only the fields a test exercises differ."""
    values = dict(
        id="fixture",
        kind="http",
        auth_env="FIXTURE_TOKEN",
        auth_header="Authorization: Bearer {token}",
        base_url="https://tracker.example/api/v4",
        defaults={},
        api={"list": {"path": "/projects/{project_id}/labels", "method": "GET"}},
        ids=None,
        pagination={},
        capabilities=frozenset(),
        aliases={},
    )
    values.update(overrides)
    return AdapterConfig(**values)


class _FakeTransport:
    """In-process transport with an exact response queue (no socket)."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.calls: list[dict] = []

    def send(self, method, url, headers, body=None):
        self.calls.append({"method": method, "url": url})
        if not self._responses:
            raise AssertionError("transport queue exhausted")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


# ---------------------------------------------------------------------------
# 1. issue_adapters: project-id override is URL-encoded exactly once
# ---------------------------------------------------------------------------

def test_project_id_override_is_url_quoted():
    config = {"issue-conventions": {"repository": {"project-id": "group/sub/repo"}}}

    identity = resolve_repository(config, None, env={})

    assert identity.project_id == "group%2Fsub%2Frepo"
    assert identity.owner == "group" and identity.repo == "repo"
    url = build_target_url(_adapter(), identity, "list")
    assert "/projects/group%2Fsub%2Frepo/labels" in url


def test_project_id_override_already_encoded_is_not_double_encoded():
    config = {
        "issue-conventions": {"repository": {"project-id": "group%2Fsub%2Frepo"}}
    }

    identity = resolve_repository(config, None, env={})

    assert identity.project_id == "group%2Fsub%2Frepo"
    url = build_target_url(_adapter(), identity, "list")
    assert "%252F" not in url


# ---------------------------------------------------------------------------
# 2. issue_adapters: the pagination cap is reported, never a silent subset
# ---------------------------------------------------------------------------

def test_pagination_cap_raises_instead_of_returning_a_subset(monkeypatch):
    monkeypatch.setattr(issue_adapters, "MAX_PAGES", 1)
    adapter = _adapter(
        pagination={"param": "page", "size-param": "per_page", "size": 2}
    )
    full_page = [{"name": "a"}, {"name": "b"}]  # full page at the cap
    fake = _FakeTransport((200, full_page))

    with pytest.raises(TrackerRequestError, match="pagination cap"):
        iter_pages(adapter, IDENTITY, fake, env={"FIXTURE_TOKEN": "t"})


# ---------------------------------------------------------------------------
# 3. issue_adapters: mixed '::' / '/' labels cannot bypass the single-axis rule
# ---------------------------------------------------------------------------

def test_mixed_separator_labels_refuse_in_error_mode():
    adapter = _adapter()  # no scoped-labels capability

    outcome = enforce_single_axis(
        adapter, ["type::bug", "area/core", "area/ui"], mode="error"
    )

    assert outcome.decision == "refuse"
    assert "area" in outcome.message


def test_mixed_separator_labels_replace_with_scoped_labels():
    adapter = _adapter(capabilities=frozenset({"scoped-labels"}))

    outcome = enforce_single_axis(adapter, ["type::bug", "area/core", "area/ui"])

    assert outcome.decision == "replace"
    assert "area/core" in outcome.labels
    assert "area/ui" not in outcome.labels


# ---------------------------------------------------------------------------
# 5. fleet_client: a busy rejection must not poison the dedupe cache
# ---------------------------------------------------------------------------

_CID_A = "cmd_00000000000000a1"


def _command(command_id: str, kind: str = "trigger-sync") -> dict:
    return {"command_id": command_id, "type": kind, "args": {"mode": "validate"}}


def _fleet_client(root: Path, handlers: dict) -> "fleet_client.FleetClient":
    (root / ".meta-config").mkdir(parents=True, exist_ok=True)
    (root / ".meta-viz").mkdir(parents=True, exist_ok=True, mode=0o700)
    token_path = root / ".meta-viz" / "fleet.token"
    token_path.write_text("synthetic-EXAMPLE_NOT_A_TOKEN\n", encoding="utf-8")
    token_path.chmod(0o600)
    document = {
        "project": {"name": "fixture", "short": "fixture", "prefix": "fx"},
        "fleet": {
            "enabled": True,
            "url": "http://127.0.0.1:7430",
            "allow-remote-write": True,
            "heartbeat-interval": 60,
            "token-file": ".meta-viz/fleet.token",
        },
    }
    (root / ".meta-config" / "project.yaml").write_text(
        yaml.safe_dump(document), encoding="utf-8"
    )
    settings = fleet_client.load_fleet_settings(root)
    assert settings is not None
    return fleet_client.FleetClient(root, settings, write_handlers=dict(handlers))


def _wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_busy_rejection_does_not_poison_command_dedupe(tmp_path):
    calls: list = []

    def handler(args):
        calls.append(args)
        return {"status": "ok", "result": {"exit_code": 0}}

    client = _fleet_client(tmp_path, {"trigger-sync": handler})
    acks: list = []
    client._post_ack = lambda cid, body: (
        acks.append(dict(body)), client._ack_posted(body)
    )
    thread = threading.Thread(target=client._write_loop, daemon=True)
    thread.start()
    gate = fleet_client.FLEET_WRITE_GATE
    assert gate.acquire(blocking=False)
    try:
        first = client.handle_command(_command(_CID_A))
        assert first["status"] == "rejected"
        assert first["error"]["code"] == "busy"
    finally:
        gate.release()

    second = client.handle_command(_command(_CID_A))

    assert second["status"] == "accepted", (
        "a busy rejection marked the command_id as seen; the retry is lost"
    )
    client._post_ack(_CID_A, second)  # the poll loop sends the accepted ack
    assert _wait_until(lambda: any(a.get("status") == "ok" for a in acks))
    assert len(calls) == 1
    client.stop()
    assert _wait_until(lambda: not thread.is_alive())


# ---------------------------------------------------------------------------
# 6. fleet_client: the accepted-ack wait honours stop()
# ---------------------------------------------------------------------------

def test_write_worker_accept_wait_honours_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(fleet_client, "WRITE_ACCEPT_WAIT", 30.0)
    handler = mock.Mock(return_value={"status": "ok", "result": {"exit_code": 0}})
    client = _fleet_client(tmp_path, {"trigger-sync": handler})
    client._post_ack = lambda cid, body: None  # accepted ack never signals the worker
    thread = threading.Thread(target=client._write_loop, daemon=True)
    thread.start()
    ack = client.handle_command(_command(_CID_A))
    assert ack["status"] == "accepted"
    assert _wait_until(lambda: _CID_A in client._jobs), "job never reached the worker"

    client._stop.set()
    thread.join(timeout=3)

    assert not thread.is_alive(), "worker waited the full accepted-ack timeout despite stop"
    handler.assert_not_called()
    assert fleet_client.FLEET_WRITE_GATE.acquire(blocking=False)
    fleet_client.FLEET_WRITE_GATE.release()


# ---------------------------------------------------------------------------
# 7. skill_admin: the derived submodule name must be a plain path segment
# ---------------------------------------------------------------------------

def _add_skill(root: Path, repo_url: str, dry_run: bool = True) -> None:
    add_skill(
        agent_meta_root=root,
        repo_url=repo_url,
        skill_name="some-skill",
        source_path="skills/some-skill",
        role="some-skill-agent",
        entry="SKILL.md",
        log=SyncLog(),
        dry_run=dry_run,
    )


def test_add_skill_rejects_traversal_submodule_name(tmp_path):
    with pytest.raises(SyncError, match="submodule name"):
        _add_skill(tmp_path, "https://example.invalid/org/..")


# ---------------------------------------------------------------------------
# 8. skill_admin: a registry that is not a mapping fails as SyncError
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "content",
    [
        "- just\n- a list\n",
        "repos: []\nskills: {}\n",
    ],
    ids=["top-level-list", "repos-not-a-mapping"],
)
def test_add_skill_rejects_non_mapping_registry(tmp_path, content):
    (tmp_path / "external" / "some-skill").mkdir(parents=True)  # skip the clone
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "skills-registry.yaml").write_text(content, encoding="utf-8")

    with pytest.raises(SyncError, match="mapping"):
        _add_skill(tmp_path, "https://example.invalid/org/some-skill.git")


# ---------------------------------------------------------------------------
# 9. dispatch_depth: unreadable provider config is reported, not raised raw
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("payload", [None, b"\xff\xfe\x00bad"], ids=["directory", "non-utf8"])
def test_dispatch_depth_reports_unreadable_config(tmp_path, payload):
    target = tmp_path / "provider" / "config.toml"
    target.parent.mkdir()
    if payload is None:
        target.mkdir()  # read_text -> IsADirectoryError (OSError)
    else:
        target.write_bytes(payload)  # read_text -> UnicodeDecodeError

    with pytest.raises(SyncError, match="cannot read"):
        write_dispatch_depth_config(
            tmp_path,
            {"mcp-config": {"committed-file": "provider/config.toml"}},
            {"agent_config_format": "toml", "required_depth": 2},
        )


# ---------------------------------------------------------------------------
# 10. file_affinity: hidden filter uses project-relative parts
# ---------------------------------------------------------------------------

def test_symbol_index_scans_project_below_hidden_directory(tmp_path):
    hidden_root = tmp_path / ".hidden-root"
    package = hidden_root / "pkg"
    package.mkdir(parents=True)
    (package / "mod.py").write_text(
        "def zz_unique_hidden_symbol():\n    return 1\n", encoding="utf-8"
    )
    context = _ProjectContext(hidden_root)

    assert context.resolve_symbol_files("zz_unique_hidden_symbol") == ["pkg/mod.py"]


# ---------------------------------------------------------------------------
# 11. external_tools_drift: _dir_is_fully_managed never follows symlinks
# ---------------------------------------------------------------------------

def test_fully_managed_dir_does_not_follow_a_symlinked_directory(tmp_path):
    managed = tmp_path / "managed"
    managed.mkdir()
    (managed / ".agent-meta-managed").write_text("", encoding="utf-8")
    link = tmp_path / "link"
    link.symlink_to(managed, target_is_directory=True)

    assert _dir_is_fully_managed(link) is False


def test_fully_managed_dir_does_not_count_a_symlinked_child(tmp_path):
    managed = tmp_path / "managed"
    managed.mkdir()
    (managed / ".agent-meta-managed").write_text("", encoding="utf-8")
    parent = tmp_path / "parent"
    parent.mkdir()
    (parent / "linkdir").symlink_to(managed, target_is_directory=True)

    assert _dir_is_fully_managed(parent) is False
