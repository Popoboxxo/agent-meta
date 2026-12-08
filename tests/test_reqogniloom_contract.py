"""ReqogniLoom activation contract — catalog shape and emitter alias (PR A).

Pins the contract half of SPEC-REQOGNILOOM-ACTIVATION-2026-12-07 (IC-1, IC-9,
AC-1, AC-14): one URL variable, one secret, exactly one credential header
(``X-API-Key``), no identity headers, and an emitter that canonicalises the
deprecated variable name in the *emitted* provider config.

Run: python3 -m pytest tests/test_reqogniloom_contract.py -q
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from scripts.lib.log import SyncLog
from scripts.lib.mcp_health import SEVERITY_ERROR, validate_mcp_health
from scripts.lib.mcp_provider_config import (
    _build_mcp_entries,
    _write_provider_config,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG = REPO_ROOT / "config" / "plugin-catalog.yaml"

CANONICAL_SECRETS = {"MCP_REQOGNILOOM_URL", "REQOGNILOOM_API_KEY"}
DEPRECATED_SECRETS = {"MCP_REQOGNILOOM_API_KEY"}
_IDENTITY_HEADER_RE = re.compile(r"(?i)^x-[a-z0-9]+(?:-[a-z0-9]+)*-id$")


@pytest.fixture(scope="module")
def server() -> dict:
    catalog = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    return catalog["plugins"]["reqogniloom"]


def test_catalog_secrets_are_the_two_canonical_names(server):
    assert set(server["secrets"]) == CANONICAL_SECRETS
    assert list(server["secrets"]).count("MCP_REQOGNILOOM_URL") == 1
    assert list(server["secrets"]).count("REQOGNILOOM_API_KEY") == 1


def test_catalog_declares_the_deprecated_alias(server):
    assert set(server["secrets-deprecated"]) == DEPRECATED_SECRETS


def test_connection_carries_exactly_one_credential_header(server):
    headers = server["connection"]["headers"]
    assert headers == {"X-API-Key": "{{REQOGNILOOM_API_KEY}}"}
    assert "Authorization" not in headers
    assert not [key for key in headers if _IDENTITY_HEADER_RE.match(key)]


def test_connection_url_is_the_sse_endpoint(server):
    assert server["connection"]["type"] == "sse"
    assert server["connection"]["url"].endswith("/mcp/sse/")


def test_legacy_tool_keys_are_gone(server):
    """IC-1/AC-2: the 54-tool allow-list is replaced by domains + blocked_tools."""
    assert "allowed" not in server["tools"]
    assert "blocked" not in server["tools"]
    assert "allowed_domains" not in server["tools"]
    assert server["tools"]["allowed_tools"] == []
    blocked = server["tools"]["blocked_tools"]
    assert len(blocked) == 19
    assert "workspace.llm_system_prompt" in blocked


def test_agent_hint_no_longer_asks_for_both_variable_sets(server):
    hint = server["agent-hint"]
    assert "REQOGNILOOM_MCP_URL" not in hint
    assert "beide Variablen" not in hint
    # IC-1/AC-16 (PR C): the duplicate-binding paragraph moved out of the skill
    # body — the selection is handled technically (mcp.plugin-preferred).
    assert "duplicate-plugin" not in hint


def test_emitter_rewrites_deprecated_placeholder_in_emitted_file(tmp_path):
    """IC-9 / AC-14: alias-only config emits the canonical reference.

    The synthetic server still references the deprecated name (a consumer
    override), and only the alias is configured. The written provider config
    must reference ``${REQOGNILOOM_API_KEY}`` — never the old placeholder and
    never the secret value.
    """
    synthetic = {
        "connection": {
            "type": "sse",
            "url": "{{MCP_REQOGNILOOM_URL}}/mcp/sse/",
            "headers": {"X-API-Key": "{{MCP_REQOGNILOOM_API_KEY}}"},
        },
        "secrets": ["MCP_REQOGNILOOM_URL", "REQOGNILOOM_API_KEY"],
        "secrets-deprecated": ["MCP_REQOGNILOOM_API_KEY"],
    }
    secrets = {
        "MCP_REQOGNILOOM_URL": "http://localhost:8000",
        "MCP_REQOGNILOOM_API_KEY": "reqlo_alias_only_marker",
    }
    entries = _build_mcp_entries(
        ["reqogniloom"], {"reqogniloom": synthetic}, secrets, fmt="claude-settings",
    )
    path = tmp_path / ".mcp.json"
    _write_provider_config(
        path, entries, "claude-settings", SyncLog(), dry_run=False,
        allow_secrets=True,
    )

    emitted = path.read_text(encoding="utf-8")
    assert "${REQOGNILOOM_API_KEY}" in emitted
    assert "MCP_REQOGNILOOM_API_KEY" not in emitted
    assert "reqlo_alias_only_marker" not in emitted


def test_real_catalog_alias_only_emits_canonical_reference(server):
    secrets = {
        "MCP_REQOGNILOOM_URL": "http://localhost:8000",
        "MCP_REQOGNILOOM_API_KEY": "reqlo_alias_only_marker",
    }
    entries = _build_mcp_entries(
        ["reqogniloom"], {"reqogniloom": server}, secrets, fmt="claude-settings",
    )
    header = entries["reqogniloom"]["headers"]["X-API-Key"]
    assert header == "${REQOGNILOOM_API_KEY}"
    assert "reqlo_alias_only_marker" not in header


def test_canonical_secret_wins_when_both_are_set(server):
    secrets = {
        "MCP_REQOGNILOOM_URL": "http://localhost:8000",
        "REQOGNILOOM_API_KEY": "reqlo_canonical",
        "MCP_REQOGNILOOM_API_KEY": "reqlo_alias",
    }
    entries = _build_mcp_entries(
        ["reqogniloom"], {"reqogniloom": server}, secrets, fmt="claude-settings",
    )
    assert entries["reqogniloom"]["headers"]["X-API-Key"] == "reqlo_canonical"


def test_connection_declares_single_credential_auth_contract(server):
    """IC-1/IC-8 opt-in: the header check is data-driven, not server-named."""
    assert server["connection"]["auth-contract"] == "single-credential"


def test_reqogniloom_entry_passes_connection_header_check(tmp_path, server):
    findings = validate_mcp_health(
        tmp_path, tmp_path, {}, env={},
        registry={"reqogniloom": server}, active=["reqogniloom"], formats=[],
    )
    assert [f for f in findings if f[1] == SEVERITY_ERROR] == []


def test_server_without_auth_contract_is_not_flagged(tmp_path):
    """A server that does not opt in keeps its unverified header semantics."""
    registry = {
        "legacy": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp/sse/",
                "headers": {
                    "Authorization": "Bearer ${A}",
                    "X-API-Key": "${B}",
                },
            }
        }
    }
    findings = validate_mcp_health(
        tmp_path, tmp_path, {}, env={"A": "a", "B": "b"},
        registry=registry, active=["legacy"], formats=[],
    )
    assert findings == []


def test_server_with_auth_contract_is_flagged(tmp_path):
    registry = {
        "strict": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp/sse/",
                "auth-contract": "single-credential",
                "headers": {
                    "Authorization": "Bearer ${A}",
                    "X-API-Key": "${B}",
                },
            }
        }
    }
    findings = validate_mcp_health(
        tmp_path, tmp_path, {}, env={"A": "a", "B": "b"},
        registry=registry, active=["strict"], formats=[],
    )
    errors = [f for f in findings if f[1] == SEVERITY_ERROR]
    assert len(errors) == 1
    assert "Authorization" in errors[0][2] and "X-API-Key" in errors[0][2]


def test_auth_contract_key_is_not_emitted(server):
    entries = _build_mcp_entries(
        ["reqogniloom"], {"reqogniloom": server}, None, fmt="claude-settings",
    )
    assert "auth-contract" not in entries["reqogniloom"]
    assert entries["reqogniloom"]["headers"] == {
        "X-API-Key": "${REQOGNILOOM_API_KEY}",
    }
