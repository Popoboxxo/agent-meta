"""Opt-in MCP ``protocol`` key of the OpenCode v2 server entry (issue #1534).

A catalog ``connection.protocol`` (``auto`` | ``legacy`` | ``2026-07-28``) is
emitted into the v2 ``mcp.servers.<name>`` object only when the provider sets
``opencode-mcp-protocol``. The sibling ``timeout`` object is pre-existing
behaviour and stays unconditional. Default off keeps every entry
byte-identical.

Run: python3 -m pytest tests/test_opencode_mcp_protocol.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.mcp_provider_config import (  # noqa: E402
    _build_connection_entry,
    _build_mcp_entries,
    unknown_connection_keys,
)

_STDIO = {"type": "stdio", "command": "npx", "args": ["-y", "srv"]}
_ON = {"opencode-mcp-protocol": True}


def _entry(conn: dict, caps: dict | None, fmt: str = "opencode-json-v2") -> dict:
    return _build_connection_entry(conn, None, fmt, capabilities=caps)


@pytest.mark.parametrize("protocol", ["auto", "legacy", "2026-07-28"])
def test_protocol_opt_in_emits_the_documented_value(protocol):
    entry = _entry({**_STDIO, "protocol": protocol}, _ON)
    assert entry["protocol"] == protocol


def test_protocol_default_is_byte_identical():
    with_protocol = {**_STDIO, "protocol": "legacy"}
    assert _entry(with_protocol, None) == _entry(_STDIO, None)
    assert "protocol" not in _entry(with_protocol, {})


def test_non_bool_flag_value_never_enables():
    assert "protocol" not in _entry(
        {**_STDIO, "protocol": "legacy"},
        {"opencode-mcp-protocol": "true"},
    )


def test_invalid_protocol_is_never_emitted():
    assert "protocol" not in _entry(
        {**_STDIO, "protocol": "newest"}, _ON,
    )


def test_v1_format_ignores_protocol():
    entry = _entry({**_STDIO, "protocol": "legacy"}, _ON, fmt="opencode-json")
    assert "protocol" not in entry


def test_timeout_stays_unconditional():
    """Pre-existing mechanic: timeout needs no flag (documented boundary)."""
    conn = {**_STDIO, "timeout": {"startup": 1000}}
    assert _entry(conn, None)["timeout"] == {"startup": 1000}


def test_protocol_is_a_known_connection_key():
    assert unknown_connection_keys({"protocol": "legacy"}) == []


def test_build_mcp_entries_forwards_capabilities():
    entries = _build_mcp_entries(
        ["srv"], {"srv": {"connection": {**_STDIO, "protocol": "legacy"}}},
        None, fmt="opencode-json-v2", provider="Opencode", capabilities=_ON,
    )
    assert entries["srv"]["protocol"] == "legacy"
