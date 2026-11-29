"""Unit tests for ``scripts/lib/redaction.py``.

Covers the fleet-spec contract of the redaction module (IC-3, D7) with the
acceptance criteria AC-20 (pattern masking of free text) and AC-34
(allowlist-projected config view).

Every credential literal below is deliberately synthetic: it uses the
``EXAMPLE_NOT_A_*`` convention and no well-known format with a valid checksum,
so nothing can be mistaken for, or copied from, real production data.
"""

from __future__ import annotations

import copy
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:  # pragma: no cover - import-bootstrap
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib import redaction  # noqa: E402
from lib.redaction import (  # noqa: E402
    CONFIG_VIEW_ALLOWLIST,
    REDACTED,
    contains_redaction_marker,
    redact_config,
    redact_text,
)

# --------------------------------------------------------------------------- #
# Synthetic credential fixtures (AC-20 / AC-34)                               #
# --------------------------------------------------------------------------- #

_URL_USER = "fleetuser"
_URL_PASSWORD = "EXAMPLE_NOT_A_URL_PASSWORD"
_BEARER_TOKEN = "EXAMPLE_NOT_A_BEARER_TOKEN"
_LOWERCASE_BEARER_TOKEN = "EXAMPLENOTALOWERCASETOKEN123"
_KV_TOKEN = "EXAMPLE_NOT_A_KV_TOKEN"
_COLON_PASSWORD = "EXAMPLE_NOT_A_COLON_PASSWORD"
_CLI_TOKEN = "EXAMPLE_NOT_A_CLI_TOKEN"
_GITHUB_TOKEN = "ghp_EXAMPLE_NOT_A_GITHUB_TOKEN"
_SLACK_TOKEN = "xoxb-EXAMPLE-NOT-A-SLACK-TOKEN"
_AWS_KEY = "AKIAEXAMPLENOTAKEY16"
_FLEET_TOKEN = "amf_EXAMPLE_NOT_A_FLEET_TOKEN"
_PEM_BODY = "EXAMPLE_NOT_A_PRIVATE_KEY_BODY"

_PEM_BLOCK = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    f"{_PEM_BODY}\n"
    "-----END RSA PRIVATE KEY-----"
)

#: Every original secret value that must not survive ``redact_text``.
_SECRET_VALUES: tuple[str, ...] = (
    _URL_USER,
    _URL_PASSWORD,
    _BEARER_TOKEN,
    _LOWERCASE_BEARER_TOKEN,
    _KV_TOKEN,
    _COLON_PASSWORD,
    _CLI_TOKEN,
    _GITHUB_TOKEN,
    _SLACK_TOKEN,
    _AWS_KEY,
    _FLEET_TOKEN,
    _PEM_BODY,
    "BEGIN RSA PRIVATE KEY",
)


def _text_with_every_pattern() -> str:
    """One text block carrying each IC-3 pattern exactly once."""
    return "\n".join(
        (
            f"GET https://{_URL_USER}:{_URL_PASSWORD}@example.invalid/v1/poll",
            f"Authorization: Bearer {_BEARER_TOKEN}",
            f"upstream said bearer {_LOWERCASE_BEARER_TOKEN}",
            f"token={_KV_TOKEN}",
            f"password: {_COLON_PASSWORD}",
            f"fleet-server.py enroll --token {_CLI_TOKEN}",
            f"remote=git+https://{_GITHUB_TOKEN}@example.invalid/repo.git",
            f"slack webhook {_SLACK_TOKEN} rejected",
            f"aws access key {_AWS_KEY} rejected",
            f"instance token {_FLEET_TOKEN} rejected",
            _PEM_BLOCK,
        )
    )


def _config_fixture() -> dict[str, Any]:
    """``project.yaml``-shaped fixture with allowlisted and non-listed keys."""
    return {
        "agent-meta-version": "2.0.0",
        "project": {"name": "agent-meta", "prefix": "am", "short": "am"},
        "ai-providers": ["claude", "gemini", "opencode"],
        # Not allowlisted at all -> replaced as a whole, no sub-keys.
        "variables": {"PROJECT_ROOT": "/home/example/repo", "NESTED": {"a": "b"}},
        "mcp-servers": {"playwright": {"command": "npx", "args": ["-y", "pkg"]}},
        "hooks": [{"name": "guard", "command": "python hook.py"}],
        # Partially allowlisted: only port/enabled/bind-host may stay visible.
        "admin-ui": {
            "enabled": True,
            "port": 8765,
            "bind-host": "127.0.0.1",
            "token": "EXAMPLE_NOT_A_ADMIN_TOKEN",
            "token-file": "/home/example/.agent-meta-admin.token",
            "session-secret": "EXAMPLE_NOT_A_SESSION_SECRET",
            "theme": "dark",
        },
        "fleet": {
            "enabled": False,
            "url": "https://fleet.example.invalid",
            "cert-fingerprint": "sha256:" + "0" * 64,
            "token-file": "/home/example/.agent-meta-fleet.token",
        },
    }


# --------------------------------------------------------------------------- #
# redact_text (AC-20)                                                         #
# --------------------------------------------------------------------------- #


def test_redact_text_masks_all_patterns() -> None:
    source = _text_with_every_pattern()

    result = redact_text(source)

    for secret in _SECRET_VALUES:
        assert secret not in result, f"secret survived redaction: {secret!r}"

    # Each pattern leaves its documented marker behind (IC-3 order contract).
    assert "https://***:***@example.invalid/v1/poll" in result
    assert "Authorization: Bearer ***" in result
    assert "upstream said Bearer ***" in result
    assert "token=***" in result
    assert "password: ***" in result
    assert "enroll --token ***" in result
    assert "ghp_***" in result
    assert "***SLACK_TOKEN***" in result
    assert "***AWS_KEY***" in result
    assert "amf_***" in result
    assert "[REDACTED PRIVATE KEY]" in result
    assert "-----BEGIN" not in result
    assert "-----END" not in result

    # Plain surrounding text is preserved (no over-redaction of the whole line).
    assert "GET https://" in result
    assert "rejected" in result
    assert "example.invalid" in result


# --------------------------------------------------------------------------- #
# redact_config (AC-34)                                                       #
# --------------------------------------------------------------------------- #


def test_redact_config_allowlist_subtrees() -> None:
    data = _config_fixture()

    result = redact_config(data)

    # Non-allowlisted top-level keys: key visible, value REDACTED, no children.
    for key in ("variables", "mcp-servers", "hooks"):
        assert result[key] == REDACTED
        assert not isinstance(result[key], Mapping)

    # Allowlisted values stay intact.
    assert result["agent-meta-version"] == "2.0.0"
    assert result["project"] == {"name": "agent-meta", "prefix": "am", "short": "am"}
    assert result["ai-providers"] == ["claude", "gemini", "opencode"]
    assert result["admin-ui"]["port"] == 8765
    assert result["admin-ui"]["enabled"] is True
    assert result["fleet"]["url"] == "https://fleet.example.invalid"


def test_redact_config_nested_allowlist_keeps_siblings_redacted() -> None:
    data = _config_fixture()

    result = redact_config(data)

    # A parent with a deeper allowlist hit stays a mapping; unlisted siblings
    # are replaced by REDACTED individually.
    assert isinstance(result["admin-ui"], Mapping)
    assert result["admin-ui"]["port"] == 8765
    assert result["admin-ui"]["token"] == REDACTED
    assert result["admin-ui"]["token-file"] == REDACTED
    assert result["admin-ui"]["session-secret"] == REDACTED
    assert result["admin-ui"]["theme"] == REDACTED
    assert "EXAMPLE_NOT_A_ADMIN_TOKEN" not in repr(result)

    # fleet.token-file is outside the allowlist (secret key backstop too).
    assert result["fleet"]["token-file"] == REDACTED
    assert "/home/example/.agent-meta-fleet.token" not in repr(result)
    assert result["fleet"]["enabled"] is False
    assert result["fleet"]["cert-fingerprint"] == "sha256:" + "0" * 64

    # The documented allowlist itself is exposed unchanged (26 entries, IC-3).
    assert "admin-ui.port" in CONFIG_VIEW_ALLOWLIST
    assert len(CONFIG_VIEW_ALLOWLIST) == 26


def test_redact_config_secret_key_backstop() -> None:
    api_key = "EXAMPLE_NOT_A_API_KEY"
    plain_token = "EXAMPLE_NOT_A_PLAIN_TOKEN"
    password = "EXAMPLE_NOT_A_ROOT_PASSWORD"
    data: dict[str, Any] = {
        "service": {
            "region": "eu-central-1",
            "api-key": api_key,
            "api_key": api_key + "_ALT",
            "token": plain_token,
            "password": password,
            "credential": "EXAMPLE_NOT_A_CREDENTIAL",
        }
    }

    result = redact_config(data, allowlist=("service",))

    # The subtree is allowlisted, so it stays a mapping ...
    assert isinstance(result["service"], Mapping)
    # ... but the SECRET_KEY_RE backstop wins over the allowlist match.
    for key in ("api-key", "api_key", "token", "password", "credential"):
        assert result["service"][key] == REDACTED
    assert result["service"]["region"] == "eu-central-1"
    assert api_key not in repr(result)
    assert plain_token not in repr(result)
    assert password not in repr(result)


def test_redact_config_pattern_in_string_values() -> None:
    data: dict[str, Any] = {
        "project": {"name": _GITHUB_TOKEN, "prefix": "am"},
        "fleet": {"url": f"https://{_URL_USER}:{_URL_PASSWORD}@fleet.example.invalid"},
        "debug-mode": True,
    }

    result = redact_config(data)

    assert _GITHUB_TOKEN not in result["project"]["name"]
    assert result["project"]["name"] == "ghp_***"
    assert result["project"]["prefix"] == "am"
    assert _URL_PASSWORD not in result["fleet"]["url"]
    assert result["fleet"]["url"] == "https://***:***@fleet.example.invalid"
    assert result["debug-mode"] is True


def test_redact_config_does_not_mutate_input() -> None:
    data = _config_fixture()
    snapshot = copy.deepcopy(data)

    result = redact_config(data)

    assert data == snapshot
    assert result is not data
    assert result["admin-ui"] is not data["admin-ui"]
    assert result["project"] is not data["project"]

    # Mutating the projection must not leak back into the input.
    result["admin-ui"]["port"] = 1
    result["project"]["name"] = "changed"
    result["brand"] = "new"
    assert data == snapshot


def test_redact_config_non_mapping_returns_empty() -> None:
    assert redaction.REDACTED == "[REDACTED]"
    for value in (None, "plain text", 42, [1, 2, 3], ("a", "b")):
        assert redact_config(value) == {}  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# contains_redaction_marker                                                   #
# --------------------------------------------------------------------------- #


def test_contains_redaction_marker_recursive() -> None:
    assert contains_redaction_marker(REDACTED) is True
    assert contains_redaction_marker(f"prefix {REDACTED} suffix") is True
    assert contains_redaction_marker("token=***") is True
    assert contains_redaction_marker("Bearer ***") is True

    assert contains_redaction_marker("plain value") is False
    assert contains_redaction_marker("") is False
    assert contains_redaction_marker(0) is False
    assert contains_redaction_marker(None) is False
    assert contains_redaction_marker(True) is False
    assert contains_redaction_marker([1, 2, 3]) is False
    assert contains_redaction_marker({"a": {"b": ["plain", 1]}}) is False

    # Recursion through mappings, sequences, sets and mixed nesting.
    assert contains_redaction_marker({"a": "plain", "b": REDACTED}) is True
    assert contains_redaction_marker(["plain", {"deep": ["x", "***"]}]) is True
    assert contains_redaction_marker({"deep": [{"deeper": REDACTED}]}) is True
    assert contains_redaction_marker({"a", "b"}) is False
    assert contains_redaction_marker(frozenset({REDACTED})) is True

    # A redacted config view always carries a marker (AC-34 composition).
    assert contains_redaction_marker(redact_config(_config_fixture())) is True
    # ... and a view without any redacted key does not, proving the helper is
    # not trivially True.
    clean = redact_config({"project": {"name": "agent-meta"}})
    assert contains_redaction_marker(clean) is False
