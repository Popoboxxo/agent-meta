"""Contract of the shared Origin/Host decision helper (#1272, AC-1272.1/2/6/7).

The helper ``lib.http_origin.check_origin_host`` is the single place where the
CSRF / DNS-rebinding decision lives; ``admin-server.AuthService.check_origin``
and the viz-logger SSE handler both delegate to it.

Run: python3 -m pytest tests/test_http_origin.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.http_origin import OriginRejected, check_origin_host  # noqa: E402

_ALLOWED = ("127.0.0.1", "localhost")
_BIND = "127.0.0.1"
_PORT = 9090
_WILDCARDS = ("0.0.0.0", "::", "")


def _check(*, origin: str | None, host: str,
           allowed_hosts=_ALLOWED, bind_host: str = _BIND,
           bind_port: int = _PORT, wildcard_hosts=_WILDCARDS) -> None:
    check_origin_host(
        origin=origin,
        host=host,
        allowed_hosts=allowed_hosts,
        bind_host=bind_host,
        bind_port=bind_port,
        wildcard_hosts=wildcard_hosts,
    )


def test_origin_rejected_exposes_reason_and_detail() -> None:
    """AC-1272.1: the exception carries machine-readable attributes, not just
    a formatted message — ``admin-server`` maps ``reason`` to its own text."""
    exc = OriginRejected("origin-not-allowed", "http://evil.example")
    assert exc.reason == "origin-not-allowed"
    assert exc.detail == "http://evil.example"
    assert str(exc) == "origin-not-allowed: http://evil.example"


def test_matching_origin_and_host_pass() -> None:
    """Case (a): loopback origin plus matching Host is the normal browser path."""
    _check(origin="http://127.0.0.1:9090", host="127.0.0.1:9090")


def test_foreign_origin_rejected() -> None:
    """Case (b): a foreign Origin is rejected with the raw offending value."""
    with pytest.raises(OriginRejected) as ctx:
        _check(origin="http://evil.example", host="127.0.0.1:9090")
    assert ctx.value.reason == "origin-not-allowed"
    assert ctx.value.detail == "http://evil.example"


def test_missing_origin_with_foreign_host_rejected() -> None:
    """Case (c): omitting Origin is not a bypass — the Host header still counts."""
    with pytest.raises(OriginRejected) as ctx:
        _check(origin=None, host="attacker.example")
    assert ctx.value.reason == "host-not-allowed"
    assert ctx.value.detail == "attacker.example"


def test_missing_origin_with_matching_host_passes() -> None:
    """Case (d): curl/CLI clients send no Origin and stay usable."""
    _check(origin=None, host="127.0.0.1:9090")


def test_empty_origin_rejected() -> None:
    """Case (e): an explicit but empty Origin is present-but-invalid."""
    with pytest.raises(OriginRejected) as ctx:
        _check(origin="", host="127.0.0.1:9090")
    assert ctx.value.reason == "origin-not-allowed"
    assert ctx.value.detail == ""


def test_localhost_origin_allowed_when_listed() -> None:
    """Case (f): every allowed host name yields its own accepted Origin."""
    _check(origin="http://localhost:9090", host="localhost:9090")


@pytest.mark.parametrize("wildcard_bind", ["0.0.0.0", "::", ""])
def test_wildcard_bind_does_not_allow_literal_wildcard_host(wildcard_bind: str) -> None:
    """A wildcard bind names no reachable address: the literal wildcard host
    must not become an allowed Host value (only explicit allowed_hosts do)."""
    with pytest.raises(OriginRejected) as ctx:
        _check(
            origin=None,
            host=f"{wildcard_bind}:{_PORT}",
            bind_host=wildcard_bind,
        )
    assert ctx.value.reason == "host-not-allowed"
    assert ctx.value.detail == f"{wildcard_bind}:{_PORT}"


def test_concrete_bind_host_is_allowed() -> None:
    """A concrete bind host stays as trustworthy as its Host header (#897)."""
    _check(origin=None, host="172.20.5.120:9090", bind_host="172.20.5.120")
    _check(
        origin="http://172.20.5.120:9090",
        host="172.20.5.120:9090",
        bind_host="172.20.5.120",
    )


def test_wildcard_bind_with_matching_allowed_host_passes() -> None:
    """Wildcard-bind exclusion only drops the bind-host shortcut; allowed_hosts
    keeps working unchanged."""
    _check(origin=None, host="127.0.0.1:9090", bind_host="0.0.0.0")
    _check(origin="http://localhost:9090", host="127.0.0.1:9090", bind_host="::")


def test_wildcard_hosts_is_required_keyword() -> None:
    """AC-1272.1: no default — a default would duplicate the wildcard definition."""
    with pytest.raises(TypeError):
        check_origin_host(
            origin=None,
            host="x:1",
            allowed_hosts=(),
            bind_host="127.0.0.1",
            bind_port=1,
        )


# --------------------------------------------------------------------------
# IPv6 literals (#1594-60): browsers spell an IPv6 host bracketed, so the
# unbracketed ``::1:9090`` never matched and an IPv6 admin UI was unusable.
# --------------------------------------------------------------------------

_IPV6_ALLOWED = ("127.0.0.1", "localhost", "::1")


def test_ipv6_bind_host_is_bracketed_in_host_and_origin() -> None:
    """A concrete ``::1`` bind accepts exactly the browser spelling ``[::1]``."""
    _check(
        origin="http://[::1]:9090",
        host="[::1]:9090",
        allowed_hosts=_IPV6_ALLOWED,
        bind_host="::1",
    )


def test_ipv6_allowed_host_without_origin_passes() -> None:
    """The CLI path (no Origin) checks Host only — same bracketing rule."""
    _check(
        origin=None,
        host="[::1]:9090",
        allowed_hosts=_IPV6_ALLOWED,
        bind_host="127.0.0.1",
    )


def test_unbracketed_ipv6_forms_are_rejected() -> None:
    """``::1:9090`` / ``http://::1:9090`` are not valid host spellings."""
    with pytest.raises(OriginRejected) as ctx:
        _check(
            origin=None,
            host="::1:9090",
            allowed_hosts=_IPV6_ALLOWED,
            bind_host="::1",
        )
    assert ctx.value.reason == "host-not-allowed"

    with pytest.raises(OriginRejected) as ctx:
        _check(
            origin="http://::1:9090",
            host="[::1]:9090",
            allowed_hosts=_IPV6_ALLOWED,
            bind_host="::1",
        )
    assert ctx.value.reason == "origin-not-allowed"


def test_ipv6_wrong_port_is_still_rejected() -> None:
    """Bracketing must not loosen the port check."""
    with pytest.raises(OriginRejected) as ctx:
        _check(
            origin="http://[::1]:9091",
            host="[::1]:9090",
            allowed_hosts=_IPV6_ALLOWED,
            bind_host="::1",
        )
    assert ctx.value.reason == "origin-not-allowed"


def test_ipv6_wildcard_bind_alone_does_not_authorize() -> None:
    """``::`` names no reachable address: no shortcut for ``[::]:9090``."""
    with pytest.raises(OriginRejected) as ctx:
        _check(origin=None, host="[::]:9090", bind_host="::")
    assert ctx.value.reason == "host-not-allowed"
