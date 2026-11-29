"""HTTP executor of the tracker adapters (Issue #1188, T16, AC-8 / IC-6 / §4.12).

Covers the transport seam (``HttpTransport`` / ``UrllibTransport``), the auth
contract (token from environment or ``.env`` only, never echoed), the URL rules
(H-3 relative paths, H-4 per-segment encoding, H-5 no redirects, H-2 host
pinning) and the retry policy (D14/K-17: exactly one retry, only ``429``).

No test opens a socket: every exchange goes through ``FakeTransport``, and the
one test that inspects the real transport only checks its configuration and its
injected ``urlopen`` seam.
"""
from __future__ import annotations

import json
import socket
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_adapters import (  # noqa: E402
    DEFAULT_TIMEOUT_SECONDS,
    RETRY_AFTER_CAP_SECONDS,
    RETRY_AFTER_DEFAULT_SECONDS,
    RepositoryIdentity,
    TransportError,
    UrllibTransport,
    build_headers,
    build_target_url,
    check_request_url,
    iter_pages,
    load_issue_adapters,
    request,
    resolve_id_map,
    resolve_token,
    resolved_adapter_dump,
    retry_delay,
    select_adapter,
)
from lib.issue_conventions import IssueConfigError  # noqa: E402

IDENTITY = RepositoryIdentity(
    owner="owner", repo="repo", project_id="owner%2Frepo", host="github.com"
)
TOKEN = "ghp_testtoken0123456789"
GITEA_HOST = "https://codeberg.example"


# ---------------------------------------------------------------------------
# Fakes: a transport that records the exchange instead of performing it
# ---------------------------------------------------------------------------

class FakeSleep:
    """Records the requested delay; never sleeps."""

    def __init__(self):
        self.waits = []

    def __call__(self, seconds):
        self.waits.append(seconds)


class FakeTransport:
    """In-process transport with an exact response queue.

    A response is either ``(status, payload)``, a mapping with
    ``status``/``payload``/``headers``, or an exception instance to raise.
    Running out of queued responses is a test bug, so it fails loudly instead of
    replaying the last one.
    """

    def __init__(self, *responses, sleep=None):
        self._responses = list(responses)
        self.calls = []
        self.hosts = {}
        self.last_headers = {}
        self.sleep = sleep if sleep is not None else FakeSleep()

    def send(self, method, url, headers, body=None):
        host = urlsplit(url).netloc
        self.hosts[host] = self.hosts.get(host, 0) + 1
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
# Adapters
# ---------------------------------------------------------------------------

@pytest.fixture
def adapters():
    return load_issue_adapters(REPO_ROOT)


@pytest.fixture
def github(adapters):
    return select_adapter(adapters, "github")


@pytest.fixture
def gitlab(adapters):
    return select_adapter(adapters, "gitlab")


@pytest.fixture
def gitea(monkeypatch):
    monkeypatch.setenv("GITEA_URL", GITEA_HOST)
    return select_adapter(load_issue_adapters(REPO_ROOT), "gitea")


def _env(token=TOKEN):
    """Environment mapping used instead of the process environment."""
    return {"GITHUB_TOKEN": token}


def _hits(fake):
    return len(fake.calls)


# ---------------------------------------------------------------------------
# Auth contract: header template, token source, masking (IC-6 / H-6 / H-7)
# ---------------------------------------------------------------------------

def test_header_built_from_template(github, gitlab):
    assert build_headers(github, TOKEN) == {"Authorization": f"Bearer {TOKEN}"}
    assert build_headers(gitlab, TOKEN) == {"PRIVATE-TOKEN": TOKEN}


def test_token_from_env_only(github, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)

    assert resolve_token(github) == TOKEN


def test_dotenv_read_without_echo(github, tmp_path, capsys):
    (tmp_path / ".env").write_text(
        "# comment\nGITHUB_TOKEN=dotenv-token\nOTHER=1\n", encoding="utf-8"
    )

    assert resolve_token(github, env={}, project_root=tmp_path) == "dotenv-token"
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_missing_token_raises_before_request(github, tmp_path):
    fake = FakeTransport((200, []))

    with pytest.raises(IssueConfigError) as excinfo:
        request(
            github,
            IDENTITY,
            "list",
            transport=fake,
            env={},
            project_root=tmp_path,
        )

    assert "GITHUB_TOKEN" in str(excinfo.value)
    assert fake.calls == []  # never a silent anonymous call


def test_no_token_in_error_message(github, tmp_path):
    escaped = replace(github, base_url="https://evil.example")
    build_headers(escaped, TOKEN)  # the token exists in this scope on purpose

    with pytest.raises(IssueConfigError) as excinfo:
        check_request_url(escaped, "https://foreign.example/repos/owner/repo/labels")

    assert TOKEN not in str(excinfo.value)
    assert "evil.example" in str(excinfo.value)
    assert "foreign.example" in str(excinfo.value)

    with pytest.raises(IssueConfigError) as excinfo:
        request(  # a body placeholder without its field names the field only
            github,
            IDENTITY,
            "create",
            transport=FakeTransport((200, {})),
            env=_env(),
            project_root=tmp_path,
            name="type/bug",
        )

    assert TOKEN not in str(excinfo.value)


def test_no_token_in_resolved_dump(github, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)

    dumped = json.dumps(resolved_adapter_dump(github), sort_keys=True)

    assert TOKEN not in dumped
    assert resolved_adapter_dump(github)["auth"] == {"env": "GITHUB_TOKEN"}


# ---------------------------------------------------------------------------
# Transport seam
# ---------------------------------------------------------------------------

def test_transport_is_injected(github, tmp_path, monkeypatch):
    def _no_network(*args, **kwargs):
        raise AssertionError("urlopen must not be called")

    monkeypatch.setattr("urllib.request.urlopen", _no_network)
    fake = FakeTransport((200, [{"name": "type/bug"}]))

    status, payload = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert (status, payload) == (200, [{"name": "type/bug"}])
    assert _hits(fake) == 1


def test_timeout_is_set():
    assert DEFAULT_TIMEOUT_SECONDS == 15.0
    assert UrllibTransport().timeout == 15
    assert UrllibTransport(timeout=3).timeout == 3


def test_urllib_transport_maps_timeout_to_transport_error():
    def _timed_out(request, timeout):
        raise socket.timeout("timed out")

    transport = UrllibTransport(urlopen=_timed_out)

    with pytest.raises(TransportError):
        transport.send("GET", "https://api.example/labels", {}, None)


# ---------------------------------------------------------------------------
# URL rules: per-segment encoding, numeric ids, no redirect, host pinning
# ---------------------------------------------------------------------------

def test_slash_label_is_percent_encoded(github):
    url = build_target_url(github, IDENTITY, "delete", fields={"name": "type/bug"})

    assert url.endswith("/repos/owner/repo/labels/type%2Fbug")
    assert "/labels/type/bug" not in url


def test_nested_slash_label_is_encoded(github):
    url = build_target_url(github, IDENTITY, "update", fields={"name": "area/core"})

    assert url.endswith("/labels/area%2Fcore")
    assert "/labels/area/core" not in url


def test_project_id_is_not_double_encoded(gitlab):
    identity = RepositoryIdentity(
        owner="group", repo="repo", project_id="group%2Fsub%2Frepo", host="gitlab.com"
    )

    url = build_target_url(gitlab, identity, "list", fields={})

    assert "/projects/group%2Fsub%2Frepo/labels" in url
    assert "%252F" not in url


def test_id_placeholder_uses_numeric_id(gitea, tmp_path):
    fake = FakeTransport(
        (200, [{"name": "type/bug", "id": 42, "color": "ff0000"}]),
        (200, {"id": 42}),
        (200, {}),
    )

    status, _ = request(
        gitea,
        IDENTITY,
        "update",
        transport=fake,
        env={"GITEA_TOKEN": TOKEN},
        project_root=tmp_path,
        name="type/bug",
        color="ff0000",
        description="Bug",
    )
    assert status == 200
    assert fake.calls[1]["url"].endswith("/labels/42")
    assert "%2F" not in fake.calls[1]["url"]

    request(
        gitea,
        IDENTITY,
        "delete",
        transport=fake,
        env={"GITEA_TOKEN": TOKEN},
        project_root=tmp_path,
        name="type/bug",
    )
    assert fake.calls[2]["url"].endswith("/labels/42")


def test_id_map_resolved_once_per_run(gitea, tmp_path):
    fake = FakeTransport(
        (
            200,
            [
                {"name": "type/bug", "id": 42},
                {"name": "area/core", "id": 43},
                {"name": "priority/high", "id": 44},
            ],
        ),
        (200, {"id": 42}),
        (200, {"id": 43}),
    )
    env = {"GITEA_TOKEN": TOKEN}

    first = resolve_id_map(gitea, IDENTITY, fake, env=env, project_root=tmp_path)
    second = resolve_id_map(gitea, IDENTITY, fake, env=env, project_root=tmp_path)
    assert first == {"type/bug": "42", "area/core": "43", "priority/high": "44"}
    assert second == first
    assert _hits(fake) == 1  # exactly one list call per run

    for name in ("type/bug", "area/core"):
        request(
            gitea,
            IDENTITY,
            "update",
            transport=fake,
            env=env,
            project_root=tmp_path,
            name=name,
            color="ff0000",
            description="d",
        )
    assert _hits(fake) == 3  # the two updates, still one list call


def test_pagination_reads_all_pages(github, tmp_path):
    first_page = [{"name": f"label-{index}"} for index in range(100)]
    last_page = [{"name": f"tail-{index}"} for index in range(3)]
    fake = FakeTransport((200, first_page), (200, last_page))

    entries = iter_pages(github, IDENTITY, fake, env=_env(), project_root=tmp_path)

    assert len(entries) == 103
    assert _hits(fake) == 2
    assert "page=1" in fake.calls[0]["url"]
    assert "per_page=100" in fake.calls[0]["url"]
    assert "page=2" in fake.calls[1]["url"]


def test_redirect_is_not_followed(github, tmp_path):
    fake = FakeTransport(
        {
            "status": 302,
            "payload": {"message": "moved"},
            "headers": {"Location": "https://evil.example/labels"},
        }
    )

    status, _ = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert status == 302
    assert _hits(fake) == 1
    assert fake.hosts.get("evil.example", 0) == 0
    assert urlsplit(fake.calls[0]["url"]).netloc == "api.github.com"


def test_auth_header_not_sent_to_foreign_host(github, tmp_path):
    fake = FakeTransport((200, []))

    with pytest.raises(IssueConfigError):
        check_request_url(github, "https://evil.example/repos/owner/repo/labels")

    with pytest.raises(IssueConfigError):
        check_request_url(github, "https://api.github.com:8443/repos/owner/repo/labels")

    assert check_request_url(
        github, "https://api.github.com/repos/owner/repo/labels"
    ).startswith("https://api.github.com/")

    request(github, IDENTITY, "list", transport=fake, env=_env(), project_root=tmp_path)
    assert _hits(fake) == 1
    assert urlsplit(fake.calls[0]["url"]).netloc == "api.github.com"
    assert "evil.example" not in fake.hosts


# ---------------------------------------------------------------------------
# Retry policy (D14 / K-17)
# ---------------------------------------------------------------------------

def test_429_retried_exactly_once(github, tmp_path):
    fake = FakeTransport((429, {"message": "slow down"}), (429, {"message": "slow down"}))

    status, _ = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert status == 429
    assert _hits(fake) == 2  # no third attempt


def test_retry_delay_uses_retry_after_seconds(github, tmp_path):
    fake = FakeTransport(
        {"status": 429, "payload": {}, "headers": {"Retry-After": "5"}},
        (200, []),
    )

    status, _ = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert status == 200
    assert retry_delay("5") == 5.0
    assert fake.sleep.waits == [5.0]


def test_retry_delay_parses_http_date():
    when = datetime.now(timezone.utc) + timedelta(seconds=5)

    delay = retry_delay(format_datetime(when, usegmt=True))

    assert delay == pytest.approx(5.0, abs=2.0)


def test_retry_delay_capped_at_30_seconds():
    far_future = datetime.now(timezone.utc) + timedelta(hours=1)

    assert RETRY_AFTER_CAP_SECONDS == 30.0
    assert retry_delay("3600") == 30.0
    assert retry_delay(format_datetime(far_future, usegmt=True)) == 30.0


def test_retry_delay_defaults_to_one_second():
    assert RETRY_AFTER_DEFAULT_SECONDS == 1.0
    assert retry_delay(None) == 1.0
    assert retry_delay("") == 1.0
    assert retry_delay("not-a-delay") == 1.0


def test_500_is_not_retried(github, tmp_path):
    fake = FakeTransport((500, {"message": "boom"}))

    status, _ = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert status == 500
    assert _hits(fake) == 1
    assert fake.sleep.waits == []


def test_timeout_is_not_retried(github, tmp_path):
    fake = FakeTransport(TransportError("timed out"))

    status, payload = request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert status == 0
    assert "error" in payload
    assert _hits(fake) == 1
    assert fake.sleep.waits == []


def test_sleep_is_injected(github, tmp_path, monkeypatch):
    def _no_real_sleep(seconds):
        raise AssertionError("time.sleep must not be used when the transport injects one")

    monkeypatch.setattr("time.sleep", _no_real_sleep)
    fake = FakeTransport(
        {"status": 429, "payload": {}, "headers": {"Retry-After": "3"}},
        (200, []),
    )

    request(
        github,
        IDENTITY,
        "list",
        transport=fake,
        env=_env(),
        project_root=tmp_path,
    )

    assert fake.sleep.waits == [3.0]
