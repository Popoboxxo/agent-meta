"""Shared Origin/Host decision for loopback HTTP servers (issue #1272).

One pure function, no I/O: given the ``Origin`` and ``Host`` header values of
an incoming request plus the server's allow-list and bind configuration, decide
whether the request may proceed. Both ``scripts/admin-server.py`` (#588, #897)
and ``scripts/viz-logger.py`` (SSE transport) delegate here, so the CSRF /
DNS-rebinding rule exists exactly once.

Contract:

- ``origin`` **present** (including ``""`` and ``"null"``): it must equal
  ``http://<host>:<bind_port>`` for an allowed host name exactly. A browser
  sends the full origin, so anything else is cross-origin.
- ``origin`` **absent** (``None``): only the ``Host`` header is checked, which
  keeps non-browser CLI clients (curl) usable.
- In both cases ``host`` must be ``<host>:<bind_port>`` for an allowed host
  name or the concrete bind host. An IPv6 literal is always bracketed
  (``[::1]:<port>``), matching how browsers spell it (RFC 3986 §3.2.2).

A concrete bind host (``--host 172.20.5.120``) names the server's own address
and is therefore as trustworthy as its ``Host`` header (#897). A wildcard bind
(``0.0.0.0`` / ``::`` / ``""``) names no reachable address, so it never
authorizes an arbitrary origin.
"""
from __future__ import annotations

from collections.abc import Sequence


class OriginRejected(Exception):
    """Origin or Host header not allow-listed."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        #: "origin-not-allowed" or "host-not-allowed"
        self.reason = reason
        #: the rejected value, unformatted (callers apply their own quoting)
        self.detail = detail


def _header_host(host: str) -> str:
    """The ``Host``/``Origin`` spelling of *host* (RFC 3986 §3.2.2).

    An IPv6 literal carries colons and must be bracketed — ``[::1]:9090``, not
    ``::1:9090`` — or no browser request can ever match (#1594-60). An
    already-bracketed value is passed through unchanged.
    """
    if ":" in host and not (host.startswith("[") and host.endswith("]")):
        return f"[{host}]"
    return host


def check_origin_host(
    *,
    origin: str | None,
    host: str,
    allowed_hosts: Sequence[str],
    bind_host: str,
    bind_port: int,
    wildcard_hosts: Sequence[str],
) -> None:
    """Raise :class:`OriginRejected` unless ``origin``/``host`` are allowed.

    ``wildcard_hosts`` is a mandatory keyword: a default value would define the
    wildcard set a second time, and a single definition is the point of this
    module.
    """
    allowed = list(allowed_hosts)
    origin_hosts = allowed + ([bind_host] if bind_host not in wildcard_hosts else [])

    if origin is not None:
        allowed_origins = {
            f"http://{_header_host(h)}:{bind_port}" for h in origin_hosts
        }
        if origin not in allowed_origins:
            raise OriginRejected("origin-not-allowed", origin)

    allowed_host_values = {f"{_header_host(h)}:{bind_port}" for h in origin_hosts}
    if host not in allowed_host_values:
        raise OriginRejected("host-not-allowed", host)
