"""Origin/Host guard on the viz-logger MCP SSE endpoint (#1272, part 1).

The HTTP/SSE transport in ``scripts/viz-logger.py`` must reject cross-origin
requests (DNS rebinding) on ``GET /sse``, ``POST /message`` and ``OPTIONS``,
and must never answer ``Access-Control-Allow-Origin: *``.

Run: python3 -m pytest tests/test_viz_logger_http_guard.py -q
"""
from __future__ import annotations

import importlib.util
import io
import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_VIZ_LOGGER = _REPO_ROOT / "scripts" / "viz-logger.py"

_SPEC = importlib.util.spec_from_file_location("viz_logger_http_guard", _VIZ_LOGGER)
assert _SPEC is not None and _SPEC.loader is not None
viz_logger = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(viz_logger)

_PORT = 9090


class _Headers(dict):
    """Case-insensitive mapping, like ``http.client.HTTPMessage``."""

    def get(self, key, default=None):  # noqa: D102 - dict subclass
        for existing, value in self.items():
            if existing.lower() == key.lower():
                return value
        return default


class _StopStreamQueue(queue.Queue):
    """Queue whose first ``get`` behaves like a dropped client connection.

    ``_handle_sse`` loops forever otherwise; raising an ``OSError`` subclass is
    the one condition it treats as "client gone" and returns from.
    """

    def get(self, block=True, timeout=None):  # noqa: D102 - queue subclass
        raise ConnectionResetError("client gone")


class _StopStreamQueueModule:
    """Stand-in for the ``queue`` module inside ``viz_logger``.

    Patched as ``viz_logger.queue`` (not the real stdlib module) so the rest of
    the process keeps an untouched ``queue``.
    """

    Empty = queue.Empty

    @staticmethod
    def Queue(*args, **kwargs):
        return _StopStreamQueue(*args, **kwargs)


def _handler(*, headers: dict[str, str], path: str = "/sse",
             port: int = _PORT):
    handler = object.__new__(viz_logger._MCPSSERequestHandler)
    handler.headers = _Headers(headers)
    handler.wfile = io.BytesIO()
    handler.rfile = io.BytesIO(b"")
    handler.server = SimpleNamespace(server_port=port)
    handler.path = path
    # BaseHTTPRequestHandler.send_response()/send_error() touch these.
    handler.requestline = f"GET {path} HTTP/1.1"
    handler.request_version = "HTTP/1.1"
    handler.command = "GET"
    handler.client_address = ("127.0.0.1", 12345)
    return handler


def _response(handler):
    """Split the raw bytes in ``wfile`` into status, headers and body."""
    head, _, body = handler.wfile.getvalue().partition(b"\r\n\r\n")
    lines = head.split(b"\r\n")
    status = int(lines[0].split(b" ")[1])
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, _, value = line.partition(b": ")
        headers.setdefault(name.decode("latin-1").lower(), value.decode("latin-1"))
    return status, headers, body


@pytest.fixture(autouse=True)
def _clean_sessions(monkeypatch):
    """Isolate module state and never let ``_handle_sse`` spin forever.

    ``_handle_sse`` loops on ``queue.Queue.get(timeout=30)`` and writes
    keep-alives on timeout; an accepted request would hang the test run. The
    stub queue raises ``ConnectionResetError`` (the client-gone path) instead.
    """
    viz_logger._sse_sessions.clear()
    monkeypatch.setattr(viz_logger, "queue", _StopStreamQueueModule)
    yield
    viz_logger._sse_sessions.clear()


# --------------------------------------------------------------------------- #
# AC-1272.3 / .4 — rejection paths                                            #
# --------------------------------------------------------------------------- #


def test_sse_foreign_origin_is_rejected():
    """AC-1272.3: a foreign Origin gets 403, not an event stream."""
    handler = _handler(headers={"Origin": "http://evil.example",
                                "Host": f"127.0.0.1:{_PORT}"})
    handler.do_GET()
    status, headers, _ = _response(handler)
    assert status == 403
    assert "access-control-allow-origin" not in headers


def test_message_foreign_origin_is_rejected():
    """AC-1272.4: POST /message never reaches the tool dispatcher."""
    handler = _handler(
        headers={"Origin": "http://evil.example", "Host": f"127.0.0.1:{_PORT}"},
        path=f"/message?sessionId=abc",
    )
    handler.do_POST()
    status, headers, _ = _response(handler)
    assert status == 403
    assert "access-control-allow-origin" not in headers


def test_rejected_sse_writes_no_event_stream_body():
    """AC-1272.3: no SSE frame, no session — the guard runs first."""
    handler = _handler(headers={"Origin": "http://evil.example",
                                "Host": f"127.0.0.1:{_PORT}"})
    handler.do_GET()
    raw = handler.wfile.getvalue()
    assert b"text/event-stream" not in raw
    assert b"event: endpoint" not in raw
    assert viz_logger._sse_sessions == {}


# --------------------------------------------------------------------------- #
# AC-1272.5 / .6 / .7 — allow paths and header-only clients                   #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("origin_host", ["127.0.0.1", "localhost"])
def test_allowed_origin_gets_stream_and_echoed_cors(origin_host):
    """AC-1272.5: loopback origins are accepted and echoed, never ``*``."""
    origin = f"http://{origin_host}:{_PORT}"
    handler = _handler(headers={"Origin": origin, "Host": f"{origin_host}:{_PORT}"})
    handler.do_GET()
    status, headers, body = _response(handler)
    assert status == 200
    assert headers["access-control-allow-origin"] == origin
    assert b"event: endpoint" in body


def test_missing_origin_with_good_host_is_allowed():
    """AC-1272.6: non-browser clients (curl) stay usable on loopback."""
    handler = _handler(headers={"Host": f"127.0.0.1:{_PORT}"})
    handler.do_GET()
    status, _, body = _response(handler)
    assert status == 200
    assert b"event: endpoint" in body


def test_missing_origin_with_foreign_host_is_rejected():
    """AC-1272.6: omitting Origin is not a bypass for the Host check."""
    handler = _handler(headers={"Host": f"attacker.example:{_PORT}"})
    handler.do_GET()
    status, _, _ = _response(handler)
    assert status == 403


def test_null_origin_is_rejected():
    """AC-1272.7: sandboxed iframes / ``file://`` send ``Origin: null``."""
    handler = _handler(headers={"Origin": "null", "Host": f"127.0.0.1:{_PORT}"})
    handler.do_GET()
    status, _, _ = _response(handler)
    assert status == 403


# --------------------------------------------------------------------------- #
# AC-1272.8 — preflight                                                       #
# --------------------------------------------------------------------------- #


def test_options_allowed_origin_is_answered_with_that_origin():
    origin = f"http://127.0.0.1:{_PORT}"
    handler = _handler(headers={"Origin": origin, "Host": f"127.0.0.1:{_PORT}"},
                       path="/sse")
    handler.do_OPTIONS()
    status, headers, _ = _response(handler)
    assert status == 200
    assert headers["access-control-allow-origin"] == origin


def test_options_foreign_origin_is_rejected():
    handler = _handler(headers={"Origin": "http://evil.example",
                                "Host": f"127.0.0.1:{_PORT}"})
    handler.do_OPTIONS()
    status, headers, _ = _response(handler)
    assert status == 403
    assert "access-control-allow-origin" not in headers


def test_source_never_sets_wildcard_cors():
    """AC-1272.8: the header value is never the literal ``*``."""
    source = _VIZ_LOGGER.read_text(encoding="utf-8")
    assert '"Access-Control-Allow-Origin", "*"' not in source


# --------------------------------------------------------------------------- #
# AC-1272.9 — bind / guard / startup message are coupled                      #
# --------------------------------------------------------------------------- #


def test_bind_host_is_accepted_without_growing_the_allowlist(monkeypatch):
    """AC-1272.9: the guard follows ``_BIND_HOST``, the allow-list does not.

    Setting a concrete bind host must make ``Origin: http://<bind>:<port>``
    acceptable via the bind-host branch alone — ``_ALLOWED_ORIGIN_HOSTS``
    stays untouched (that is the observable, not "the allow-list follows").
    """
    allowed_before = viz_logger._ALLOWED_ORIGIN_HOSTS
    monkeypatch.setattr(viz_logger, "_BIND_HOST", "10.0.0.5")

    handler = _handler(headers={"Origin": f"http://10.0.0.5:{_PORT}",
                                "Host": f"10.0.0.5:{_PORT}"})
    handler.do_OPTIONS()

    status, headers, _ = _response(handler)
    assert status == 200
    assert headers["access-control-allow-origin"] == f"http://10.0.0.5:{_PORT}"
    assert viz_logger._ALLOWED_ORIGIN_HOSTS == allowed_before
    assert "10.0.0.5" not in viz_logger._ALLOWED_ORIGIN_HOSTS


def test_run_http_server_binds_and_prints_the_same_host(monkeypatch, capsys):
    """AC-1272.9: bind address and startup message read ``_BIND_HOST``."""
    bound: list[tuple] = []

    class _FakeServer:
        def __init__(self, address, handler_cls):
            bound.append((address, handler_cls))

        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    monkeypatch.setattr(viz_logger.http.server, "ThreadingHTTPServer", _FakeServer)
    viz_logger.run_http_server(port=_PORT)

    assert bound == [(("127.0.0.1", _PORT), viz_logger._MCPSSERequestHandler)]
    assert f"http://{viz_logger._BIND_HOST}:{_PORT}/sse" in capsys.readouterr().out
